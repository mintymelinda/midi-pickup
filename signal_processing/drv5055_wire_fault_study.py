#!/usr/bin/env python3
"""Evaluate DRV5055 output-wire fault pull-ups against the Hall AFE/ADC load.

This is a first-order DC source model plus an external resistor-network
ngspice cross-check. TI's wire-break method is described in the application
section (not a warranted component specification); the study does not claim
to model an actual cable fault, silicon output stage or transient fault.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from magnetic_temperature import (
    MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C,
    REFERENCE_TEMPERATURE_C,
    SENSOR_COMPENSATION_MAX_PERCENT_PER_C,
    SENSOR_COMPENSATION_MIN_PERCENT_PER_C,
    SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C,
    TEMPERATURE_SWEEP_POINTS_C,
    evaluate_temperature_response,
    MagnetThermalScenario,
)

REFERENCE_SUPPLY_V = 5.0
SUPPLY_POINTS_V = (4.5, 4.95, 5.0, 5.05, 5.5)
HALL_VARIANT_SENSITIVITY_V_PER_MT = {
    "A2": (0.0475, 0.0525),
    "A3": (0.0238, 0.0262),
}
QUIESCENT_RATIO_25C = (0.486, 0.514)
QUIESCENT_TEMPERATURE_DRIFT_LIMIT_FRACTION = 0.01
FIELD_POINTS_MT = (-42.0, -36.0, 36.0, 42.0)
PULLUP_CANDIDATES_OHM = (20_000.0, 33_000.0, 47_000.0, 68_000.0, 100_000.0)
OUTPUT_SOURCE_RESISTANCE_OHM_ASSUMPTION = 100.0
FILTER_R1_OHM = 680.0
FILTER_R2_OHM = 680.0
ADC_INPUT_RESISTANCE_OHM = 1_000_000.0
ADC_INPUT_CAPACITANCE_F = 10e-12
AINM_RETURN_RESISTANCE_OHM = 1_470.0
SENSOR_OUTPUT_MIN_V = 0.2
SENSOR_OUTPUT_HEADROOM_V = 0.2
WIRE_FAULT_THRESHOLD_V = 0.150
SENSOR_OUTPUT_CURRENT_LIMIT_A = 1e-3
SPICE_ABSOLUTE_TOLERANCE_V = 2e-9

NORMAL_SPICE_CASES = (
    {"name": "a2_low", "variant": "A2", "supply_v": 4.5, "q_ratio": 0.476,
     "sensitivity_v_per_mt": 0.0525, "sensor_temp_c": 125.0,
     "magnet_temp_c": 25.0, "magnet_material": "NdFeB", "stc_percent_per_c": 0.20,
     "field_mt": -36.0},
    {"name": "a2_high", "variant": "A2", "supply_v": 5.5, "q_ratio": 0.524,
     "sensitivity_v_per_mt": 0.0525, "sensor_temp_c": 125.0,
     "magnet_temp_c": 25.0, "magnet_material": "NdFeB", "stc_percent_per_c": 0.20,
     "field_mt": 36.0},
    {"name": "a3_low", "variant": "A3", "supply_v": 4.5, "q_ratio": 0.476,
     "sensitivity_v_per_mt": 0.0262, "sensor_temp_c": 125.0,
     "magnet_temp_c": 25.0, "magnet_material": "NdFeB", "stc_percent_per_c": 0.20,
     "field_mt": -36.0},
    {"name": "a3_high", "variant": "A3", "supply_v": 5.5, "q_ratio": 0.524,
     "sensitivity_v_per_mt": 0.0262, "sensor_temp_c": 125.0,
     "magnet_temp_c": 25.0, "magnet_material": "NdFeB", "stc_percent_per_c": 0.20,
     "field_mt": 36.0},
)


def _pullup_key(pullup_ohm: float | None) -> str:
    return "none" if pullup_ohm is None else str(int(pullup_ohm))


def _parallel_resistance(*resistances_ohm: float) -> float:
    if not resistances_ohm or any(
        not math.isfinite(value) or value <= 0.0 for value in resistances_ohm
    ):
        raise ValueError("resistances must be finite and positive")
    return 1.0 / sum(1.0 / value for value in resistances_ohm)


def _sensor_source_voltage(
    *,
    supply_v: float,
    q_ratio: float,
    sensitivity_v_per_mt: float,
    field_mt: float,
    sensor_temperature_c: float,
    magnet_temperature_c: float,
    magnet_material: str,
    stc_percent_per_c: float,
) -> tuple[float, float, bool]:
    """Return unclamped and bounded DRV5055 output voltages.

    Sensitivity is scaled ratiometrically from the 5 V sensitivity table. The
    sensor STC and magnet coefficient use their own independent temperatures.
    QV25C and the ±1%×VCC temperature drift are applied as separate corners by
    the caller. Magnet coefficients are typical material behaviours.
    """
    magnet_coefficient = MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C[
        magnet_material
    ]
    thermal = evaluate_temperature_response(
        MagnetThermalScenario(
            sensor_temperature_c=sensor_temperature_c,
            magnet_temperature_c=magnet_temperature_c,
            magnet_field_temperature_coefficient_percent_per_c=magnet_coefficient,
            sensor_sensitivity_compensation_percent_per_c=stc_percent_per_c,
            quiescent_drift_fraction=0.0,
        )
    )
    raw = (
        q_ratio * supply_v
        + sensitivity_v_per_mt
        * (supply_v / REFERENCE_SUPPLY_V)
        * field_mt
        * thermal.combined_field_to_output_factor
    )
    bounded = min(
        max(raw, SENSOR_OUTPUT_MIN_V),
        supply_v - SENSOR_OUTPUT_HEADROOM_V,
    )
    return raw, bounded, not math.isclose(raw, bounded, rel_tol=0.0, abs_tol=1e-12)


def _solve_hall_path(
    sensor_source_v: float,
    supply_v: float,
    pullup_ohm: float | None,
) -> dict[str, float]:
    """Solve the loaded sensor OUT node and ADC pin for a DC Hall source."""
    path_ohm = FILTER_R1_OHM + FILTER_R2_OHM + ADC_INPUT_RESISTANCE_OHM
    conductance = (
        1.0 / OUTPUT_SOURCE_RESISTANCE_OHM_ASSUMPTION
        + 1.0 / path_ohm
    )
    numerator = sensor_source_v / OUTPUT_SOURCE_RESISTANCE_OHM_ASSUMPTION
    if pullup_ohm is not None:
        conductance += 1.0 / pullup_ohm
        numerator += supply_v / pullup_ohm
    out_pin_v = numerator / conductance
    adc_pin_v = out_pin_v * ADC_INPUT_RESISTANCE_OHM / path_ohm
    source_current_a = abs(
        (out_pin_v - sensor_source_v) / OUTPUT_SOURCE_RESISTANCE_OHM_ASSUMPTION
    )
    pullup_current_a = (
        0.0 if pullup_ohm is None else (supply_v - out_pin_v) / pullup_ohm
    )
    return {
        "sensor_out_pin_v": out_pin_v,
        "adc_ainp_v": adc_pin_v,
        "sensor_output_current_a": source_current_a,
        "pullup_current_a": pullup_current_a,
    }


def _solve_driver_high_impedance(
    supply_v: float,
    pullup_ohm: float | None,
) -> dict[str, float]:
    """Solve a high-impedance sensor OUT pin with the AFE/ADC load attached."""
    path_ohm = FILTER_R1_OHM + FILTER_R2_OHM + ADC_INPUT_RESISTANCE_OHM
    if pullup_ohm is None:
        out_pin_v = 0.0
    else:
        out_pin_v = supply_v * path_ohm / (pullup_ohm + path_ohm)
    adc_pin_v = out_pin_v * ADC_INPUT_RESISTANCE_OHM / path_ohm
    return {"sensor_out_pin_v": out_pin_v, "adc_ainp_v": adc_pin_v}


def _fault_classification(voltage_v: float, supply_v: float) -> str:
    if voltage_v <= WIRE_FAULT_THRESHOLD_V:
        return "low_fault"
    if voltage_v >= supply_v - WIRE_FAULT_THRESHOLD_V:
        return "high_fault"
    return "normal_or_ambiguous"


def _normal_case_source(case: dict[str, Any]) -> tuple[float, bool]:
    raw, bounded, clipped = _sensor_source_voltage(
        supply_v=float(case["supply_v"]),
        q_ratio=float(case["q_ratio"]),
        sensitivity_v_per_mt=float(case["sensitivity_v_per_mt"]),
        field_mt=float(case["field_mt"]),
        sensor_temperature_c=float(case["sensor_temp_c"]),
        magnet_temperature_c=float(case["magnet_temp_c"]),
        magnet_material=str(case["magnet_material"]),
        stc_percent_per_c=float(case["stc_percent_per_c"]),
    )
    return bounded, clipped


def _expected_spice_cases() -> dict[str, Any]:
    normal: dict[str, dict[str, float]] = {}
    for case in NORMAL_SPICE_CASES:
        source_v, _ = _normal_case_source(case)
        for pullup in (None, *PULLUP_CANDIDATES_OHM):
            key = f'{case["name"]}_{_pullup_key(pullup)}'
            normal[key] = {
                "supply_v": float(case["supply_v"]),
                "source_v": source_v,
                "pullup_ohm": pullup,
                **_solve_hall_path(source_v, float(case["supply_v"]), pullup),
            }

    high_impedance: dict[str, dict[str, float]] = {}
    for supply_v, pullup in itertools.product(
        SUPPLY_POINTS_V, (None, *PULLUP_CANDIDATES_OHM)
    ):
        key = f"{format(supply_v, '.15g').replace('.', '_')}_{_pullup_key(pullup)}"
        high_impedance[key] = {
            "supply_v": supply_v,
            "pullup_ohm": pullup,
            **_solve_driver_high_impedance(supply_v, pullup),
        }

    path_ohm = FILTER_R1_OHM + FILTER_R2_OHM + ADC_INPUT_RESISTANCE_OHM
    pin_faults = {
        "vcc_disconnect": {"sensor_out_pin_v": 0.0, "adc_ainp_v": 0.0},
        "gnd_disconnect": {
            "sensor_out_pin_v": 5.5,
            "adc_ainp_v": 5.5 * ADC_INPUT_RESISTANCE_OHM / path_ohm,
        },
        "vcc_short_to_out": {
            "sensor_out_pin_v": 5.5,
            "adc_ainp_v": 5.5 * ADC_INPUT_RESISTANCE_OHM / path_ohm,
        },
        "gnd_short_to_out": {"sensor_out_pin_v": 0.0, "adc_ainp_v": 0.0},
        # The pull-up is on the sensor side of the connector. An OUT cable
        # break leaves the receiver-side ADS9324 input biased low by R_IN.
        "out_wire_open_at_receiver": {
            "sensor_out_pin_v": 0.0,
            "adc_ainp_v": 0.0,
        },
    }
    return {
        "normal": normal,
        "high_impedance": high_impedance,
        "faults": pin_faults,
    }


def _spice_number(text: str, vector: str) -> float:
    pattern = re.compile(
        rf"v\({re.escape(vector)}\)\s*=\s*"
        r"([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?)",
        re.IGNORECASE,
    )
    match = pattern.search(text)
    if match is None:
        raise RuntimeError(f"ngspice output does not contain v({vector})")
    value = float(match.group(1))
    if not math.isfinite(value):
        raise RuntimeError(f"ngspice returned non-finite v({vector})")
    return value


def run_spice_reference(
    *,
    output_dir: Path | str,
    ngspice_executable: str | None = None,
    deck_path: Path | str,
) -> dict[str, Any]:
    """Run the passive external network deck and capture all operating points."""
    executable = ngspice_executable or shutil.which("ngspice")
    if not executable:
        raise FileNotFoundError("ngspice is required for the wire-fault SPICE reference")
    executable = str(Path(executable).resolve())
    version = subprocess.run(
        [executable, "-v"], capture_output=True, text=True, timeout=15, check=False
    )
    version_text = version.stdout + "\n" + version.stderr
    if version.returncode != 0 or "ngspice" not in version_text.lower():
        raise RuntimeError(f"Unable to identify ngspice version:\n{version_text}")
    version_line = next(
        (line.strip() for line in version_text.splitlines() if "ngspice-" in line.lower()),
        None,
    )
    if version_line is None:
        raise RuntimeError(f"ngspice version output has no version line:\n{version_text}")

    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    deck_path = Path(deck_path).resolve()
    log_path = output_dir / "drv5055-wire-fault-ngspice.log"
    completed = subprocess.run(
        [executable, "-b", str(deck_path)],
        cwd=output_dir,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    log_text = completed.stdout + "\n" + completed.stderr
    log_path.write_text(log_text, encoding="utf-8")
    if completed.returncode != 0:
        raise RuntimeError(
            f"ngspice wire-fault reference failed ({completed.returncode}):\n"
            f"{log_text[-8000:]}"
        )

    expected = _expected_spice_cases()
    measured = {"normal": {}, "high_impedance": {}, "faults": {}}
    for key in expected["normal"]:
        measured["normal"][key] = {
            "sensor_out_pin_v": _spice_number(log_text, f"hout_{key}"),
            "adc_ainp_v": _spice_number(log_text, f"ainp_{key}"),
        }
    for key in expected["high_impedance"]:
        measured["high_impedance"][key] = {
            "sensor_out_pin_v": _spice_number(log_text, f"hiz_{key}"),
            "adc_ainp_v": _spice_number(log_text, f"hiz_ainp_{key}"),
        }
    for key in expected["faults"]:
        measured["faults"][key] = {
            "sensor_out_pin_v": _spice_number(log_text, f"fault_{key}"),
            "adc_ainp_v": _spice_number(log_text, f"fault_ainp_{key}"),
        }
    return {
        "simulator": {"name": "ngspice", "version_line": version_line},
        "deck": str(deck_path),
        "log": str(log_path),
        "measured": measured,
    }


def build_drv5055_wire_fault_report(
    spice_measurements: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Cross independent sensor/magnet/rail corners and pull-up candidates."""
    temperature_points = tuple(TEMPERATURE_SWEEP_POINTS_C)
    stc_coefficients = (
        SENSOR_COMPENSATION_MIN_PERCENT_PER_C,
        SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C,
        SENSOR_COMPENSATION_MAX_PERCENT_PER_C,
    )
    materials = tuple(MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C)
    pullups: tuple[float | None, ...] = (None, *PULLUP_CANDIDATES_OHM)
    headroom: dict[str, Any] = {
        variant: {
            str(field_limit): {
                _pullup_key(pullup): {
                    "case_count": 0,
                    "clipped_case_count": 0,
                    "normal_sensor_out_threshold_violations": 0,
                    "normal_receiver_ainp_threshold_violations": 0,
                    "minimum_sensor_out_v": float("inf"),
                    "maximum_sensor_out_v": float("-inf"),
                    "minimum_sensor_out_threshold_margin_v": float("inf"),
                    "minimum_receiver_ainp_threshold_margin_v": float("inf"),
                    "maximum_sensor_output_current_a": 0.0,
                    "maximum_pullup_current_a": 0.0,
                    "maximum_abs_adc_shift_vs_no_pullup_v": 0.0,
                    "clip_witness": None,
                }
                for pullup in pullups
            }
            for field_limit in (36.0, 42.0)
        }
        for variant in HALL_VARIANT_SENSITIVITY_V_PER_MT
    }
    total_cases = 0
    q_drift_points = (-QUIESCENT_TEMPERATURE_DRIFT_LIMIT_FRACTION,
                     QUIESCENT_TEMPERATURE_DRIFT_LIMIT_FRACTION)

    for (
        variant,
        supply_v,
        q_ratio_25c,
        stc,
        sensor_temp,
        magnet_temp,
        magnet_material,
        field_mt,
    ) in itertools.product(
        tuple(HALL_VARIANT_SENSITIVITY_V_PER_MT),
        SUPPLY_POINTS_V,
        QUIESCENT_RATIO_25C,
        stc_coefficients,
        temperature_points,
        temperature_points,
        materials,
        FIELD_POINTS_MT,
    ):
        # Cross both sensitivity endpoints for the selected sensor variant.
        for sensitivity in HALL_VARIANT_SENSITIVITY_V_PER_MT[variant]:
            drift_points = (0.0,) if sensor_temp == REFERENCE_TEMPERATURE_C else q_drift_points
            for q_drift in drift_points:
                q_ratio = q_ratio_25c + q_drift
                raw, sensor_source_v, clipped = _sensor_source_voltage(
                    supply_v=supply_v,
                    q_ratio=q_ratio,
                    sensitivity_v_per_mt=sensitivity,
                    field_mt=field_mt,
                    sensor_temperature_c=sensor_temp,
                    magnet_temperature_c=magnet_temp,
                    magnet_material=magnet_material,
                    stc_percent_per_c=stc,
                )
                field_limit = abs(field_mt)
                no_pullup = _solve_hall_path(sensor_source_v, supply_v, None)
                for pullup in pullups:
                    row = _solve_hall_path(sensor_source_v, supply_v, pullup)
                    entry = headroom[variant][str(field_limit)][_pullup_key(pullup)]
                    entry["case_count"] += 1
                    entry["clipped_case_count"] += int(clipped)
                    sensor_out_margin = min(
                        row["sensor_out_pin_v"] - WIRE_FAULT_THRESHOLD_V,
                        supply_v - WIRE_FAULT_THRESHOLD_V - row["sensor_out_pin_v"],
                    )
                    receiver_ainp_margin = min(
                        row["adc_ainp_v"] - WIRE_FAULT_THRESHOLD_V,
                        supply_v - WIRE_FAULT_THRESHOLD_V - row["adc_ainp_v"],
                    )
                    entry["minimum_sensor_out_threshold_margin_v"] = min(
                        entry["minimum_sensor_out_threshold_margin_v"],
                        sensor_out_margin,
                    )
                    entry["minimum_receiver_ainp_threshold_margin_v"] = min(
                        entry["minimum_receiver_ainp_threshold_margin_v"],
                        receiver_ainp_margin,
                    )
                    entry["normal_sensor_out_threshold_violations"] += int(
                        sensor_out_margin <= 0.0
                    )
                    entry["normal_receiver_ainp_threshold_violations"] += int(
                        receiver_ainp_margin <= 0.0
                    )
                    entry["minimum_sensor_out_v"] = min(
                        entry["minimum_sensor_out_v"], row["sensor_out_pin_v"]
                    )
                    entry["maximum_sensor_out_v"] = max(
                        entry["maximum_sensor_out_v"], row["sensor_out_pin_v"]
                    )
                    entry["maximum_sensor_output_current_a"] = max(
                        entry["maximum_sensor_output_current_a"],
                        row["sensor_output_current_a"],
                    )
                    entry["maximum_pullup_current_a"] = max(
                        entry["maximum_pullup_current_a"],
                        abs(row["pullup_current_a"]),
                    )
                    entry["maximum_abs_adc_shift_vs_no_pullup_v"] = max(
                        entry["maximum_abs_adc_shift_vs_no_pullup_v"],
                        abs(row["adc_ainp_v"] - no_pullup["adc_ainp_v"]),
                    )
                    if clipped and entry["clip_witness"] is None:
                        entry["clip_witness"] = {
                            "sensor_temperature_c": sensor_temp,
                            "magnet_temperature_c": magnet_temp,
                            "magnet_material": magnet_material,
                            "stc_percent_per_c": stc,
                            "supply_v": supply_v,
                            "q_ratio_25c": q_ratio_25c,
                            "q_temperature_drift_fraction": q_drift,
                            "sensitivity_v_per_mt_at_5v": sensitivity,
                            "field_mt_at_25c_magnet_reference": field_mt,
                            "unclamped_sensor_output_v": raw,
                            "sensor_output_limit_v": [
                                SENSOR_OUTPUT_MIN_V,
                                supply_v - SENSOR_OUTPUT_HEADROOM_V,
                            ],
                        }
                    total_cases += 1

    for variant in headroom:
        for field_limit in headroom[variant]:
            for pullup in headroom[variant][field_limit]:
                entry = headroom[variant][field_limit][pullup]
                for metric in (
                    "minimum_sensor_out_v",
                    "maximum_sensor_out_v",
                    "minimum_sensor_out_threshold_margin_v",
                    "minimum_receiver_ainp_threshold_margin_v",
                ):
                    if not math.isfinite(entry[metric]):
                        raise RuntimeError(f"non-finite headroom metric: {variant}/{field_limit}/{pullup}")

    driver_hiz = {}
    for supply_v in SUPPLY_POINTS_V:
        for pullup in pullups:
            key = f"{supply_v:g}/{_pullup_key(pullup)}"
            row = _solve_driver_high_impedance(supply_v, pullup)
            driver_hiz[key] = {
                **row,
                "high_fault_threshold_v": supply_v - WIRE_FAULT_THRESHOLD_V,
                "sensor_out_high_fault_margin_v": (
                    row["sensor_out_pin_v"] - (supply_v - WIRE_FAULT_THRESHOLD_V)
                ),
                "receiver_ainp_high_fault_margin_v": (
                    row["adc_ainp_v"] - (supply_v - WIRE_FAULT_THRESHOLD_V)
                ),
                "sensor_out_classification": _fault_classification(
                    row["sensor_out_pin_v"], supply_v
                ),
                "receiver_ainp_classification": _fault_classification(
                    row["adc_ainp_v"], supply_v
                ),
            }

    pullup_fault_coverage = {}
    for pullup in pullups:
        rows = [
            driver_hiz[f"{supply_v:g}/{_pullup_key(pullup)}"]
            for supply_v in SUPPLY_POINTS_V
        ]
        pullup_fault_coverage[_pullup_key(pullup)] = {
            "supply_case_count": len(rows),
            "sensor_out_high_fault_at_every_supply": all(
                row["sensor_out_classification"] == "high_fault" for row in rows
            ),
            "high_impedance_detected_at_every_supply": all(
                row["receiver_ainp_classification"] == "high_fault" for row in rows
            ),
            "detected_supply_points_v": [
                supply_v for supply_v in SUPPLY_POINTS_V
                if driver_hiz[f"{supply_v:g}/{_pullup_key(pullup)}"]["receiver_ainp_classification"] == "high_fault"
            ],
            "minimum_high_fault_margin_v": min(
                row["receiver_ainp_high_fault_margin_v"] for row in rows
            ),
            "maximum_high_fault_margin_v": max(
                row["receiver_ainp_high_fault_margin_v"] for row in rows
            ),
            "minimum_sensor_out_high_fault_margin_v": min(
                row["sensor_out_high_fault_margin_v"] for row in rows
            ),
            "maximum_short_to_ground_pullup_current_a": (
                0.0 if pullup is None else max(SUPPLY_POINTS_V) / pullup
            ),
        }

    rail_faults = {
        "vcc_disconnect": 0.0,
        "gnd_disconnect": max(SUPPLY_POINTS_V),
        "vcc_short_to_out": max(SUPPLY_POINTS_V),
        "gnd_short_to_out": 0.0,
    }
    fault_classification = {
        name: _fault_classification(voltage, max(SUPPLY_POINTS_V))
        for name, voltage in rail_faults.items()
    }
    receiver_fault_classification = {
        name: _fault_classification(row["adc_ainp_v"], max(SUPPLY_POINTS_V))
        for name, row in _expected_spice_cases()["faults"].items()
    }

    max_driver_current = max(
        entry["maximum_sensor_output_current_a"]
        for variant in headroom.values()
        for field in variant.values()
        for entry in field.values()
    )
    max_fault_current = max(
        entry["maximum_short_to_ground_pullup_current_a"]
        for entry in pullup_fault_coverage.values()
    )
    a2_36 = headroom["A2"]["36.0"]["none"]
    a3_36 = headroom["A3"]["36.0"]["none"]
    checks = {
        "all_sensor_and_magnet_temperature_axes_are_independent": (
            set(temperature_points) == {-40.0, 25.0, 85.0, 125.0}
            and len(materials) == 2
        ),
        "all_five_datasheet_pullup_candidates_are_present": (
            PULLUP_CANDIDATES_OHM == (20_000.0, 33_000.0, 47_000.0, 68_000.0, 100_000.0)
            and all(20_000.0 <= value <= 100_000.0 for value in PULLUP_CANDIDATES_OHM)
        ),
        "normal_and_fault_output_currents_stay_below_one_milliamp": (
            max_driver_current < SENSOR_OUTPUT_CURRENT_LIMIT_A
            and max_fault_current < SENSOR_OUTPUT_CURRENT_LIMIT_A
        ),
        "drv5055_fault_table_cases_are_classified_at_rails": (
            fault_classification["vcc_disconnect"] == "low_fault"
            and fault_classification["gnd_disconnect"] == "high_fault"
            and fault_classification["vcc_short_to_out"] == "high_fault"
            and fault_classification["gnd_short_to_out"] == "low_fault"
        ),
        "20k_pullup_detects_driver_hiz_across_full_sensor_supply_range": (
            pullup_fault_coverage["20000"]["high_impedance_detected_at_every_supply"]
        ),
        "only_20k_candidate_detects_driver_hiz_at_every_supply_point": (
            [
                key for key, row in pullup_fault_coverage.items()
                if row["high_impedance_detected_at_every_supply"]
            ] == ["20000"]
        ),
        "receiver_side_high_impedance_detection_uses_adc_ainp": (
            all(
                driver_hiz[f"{supply_v:g}/20000"]["receiver_ainp_classification"] == "high_fault"
                for supply_v in SUPPLY_POINTS_V
            )
            and all(
                driver_hiz[f"{supply_v:g}/20000"]["sensor_out_classification"] == "high_fault"
                for supply_v in SUPPLY_POINTS_V
            )
        ),
        "open_output_wire_at_receiver_is_detected_as_low_fault": (
            receiver_fault_classification["out_wire_open_at_receiver"] == "low_fault"
        ),
        "normal_sensor_out_corners_do_not_false_trigger_rail_fault_threshold": all(
            entry["normal_sensor_out_threshold_violations"] == 0
            for variant in headroom.values()
            for field in variant.values()
            for entry in field.values()
        ),
        "normal_receiver_ainp_corners_do_not_false_trigger_rail_fault_threshold": all(
            entry["normal_receiver_ainp_threshold_violations"] == 0
            for variant in headroom.values()
            for field in variant.values()
            for entry in field.values()
        ),
        "both_sensor_variants_and_36mt_42mt_headroom_are_reported": (
            set(headroom) == {"A2", "A3"}
            and set(headroom["A2"]) == {"36.0", "42.0"}
        ),
        "a2_worst_independent_thermal_corner_is_reported_not_hidden": (
            a2_36["clipped_case_count"] > 0
            and a2_36["clip_witness"] is not None
        ),
        "a3_36mt_declared_envelope_has_no_output_clip": (
            a3_36["clipped_case_count"] == 0
        ),
        "all_matrix_metrics_are_finite": all(
            math.isfinite(entry[metric])
            for variant in headroom.values()
            for field in variant.values()
            for entry in field.values()
            for metric in (
                "minimum_sensor_out_v",
                "maximum_sensor_out_v",
                "minimum_sensor_out_threshold_margin_v",
                "minimum_receiver_ainp_threshold_margin_v",
                "maximum_sensor_output_current_a",
                "maximum_pullup_current_a",
                "maximum_abs_adc_shift_vs_no_pullup_v",
            )
        ),
    }

    report: dict[str, Any] = {
        "status": "passed" if all(checks.values()) else "failed",
        "evidence_class": "datasheet_application_guidance_and_first_order_independent_thermal_dc_model_with_ngspice_resistor_network_crosscheck",
        "case_count": total_cases,
        "sensor_variants": list(HALL_VARIANT_SENSITIVITY_V_PER_MT),
        "supply_points_v": list(SUPPLY_POINTS_V),
        "sensor_temperature_points_c": list(temperature_points),
        "magnet_temperature_points_c": list(temperature_points),
        "magnet_material_coefficients_percent_per_c_typical": (
            MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C
        ),
        "stc_coefficients_percent_per_c": list(stc_coefficients),
        "quiescent_ratio_at_25c": list(QUIESCENT_RATIO_25C),
        "quiescent_temperature_drift_fraction_limit": QUIESCENT_TEMPERATURE_DRIFT_LIMIT_FRACTION,
        "field_points_mt_at_25c_magnet_reference": list(FIELD_POINTS_MT),
        "pullup_candidates_ohm": list(PULLUP_CANDIDATES_OHM),
        "architecture": {
            "pullup_location": "DRV5055 OUT to VCC at the sensor-side OUT node before the 680Ω + 680Ω AFE filter",
            "source_resistance_ohm_assumption": OUTPUT_SOURCE_RESISTANCE_OHM_ASSUMPTION,
            "r1_r2_ohm": [FILTER_R1_OHM, FILTER_R2_OHM],
            "adc_input_resistance_ohm": ADC_INPUT_RESISTANCE_OHM,
            "adc_input_capacitance_f_typical": ADC_INPUT_CAPACITANCE_F,
            "ainm_return_ohm": AINM_RETURN_RESISTANCE_OHM,
            "output_limit_v": {
                "minimum": SENSOR_OUTPUT_MIN_V,
                "headroom_below_vcc": SENSOR_OUTPUT_HEADROOM_V,
            },
            "wire_fault_threshold_within_rail_v": WIRE_FAULT_THRESHOLD_V,
            "drv5055_output_continuous_current_limit_a": SENSOR_OUTPUT_CURRENT_LIMIT_A,
        },
        "headroom_by_variant_and_field_envelope": headroom,
        "driver_high_impedance_detection_by_supply_and_pullup": driver_hiz,
        "pullup_fault_coverage_summary": pullup_fault_coverage,
        "fault_table_classification": fault_classification,
        "receiver_fault_classification": receiver_fault_classification,
        "maximum_sensor_output_current_a": max_driver_current,
        "maximum_short_to_ground_pullup_current_a": max_fault_current,
        "engineering_findings": {
            "a2_36mt": {
                "clipped_case_count_no_pullup": a2_36["clipped_case_count"],
                "total_cases": a2_36["case_count"],
                "status": "headroom risk: A2 clips in combined independent sensor/magnet thermal and supply/sensitivity corners at the declared 36 mT field envelope",
                "witness": a2_36["clip_witness"],
            },
            "a3_36mt": {
                "clipped_case_count_no_pullup": a3_36["clipped_case_count"],
                "total_cases": a3_36["case_count"],
                "status": "no output-limit clipping observed in the declared 36 mT synthetic corner matrix",
            },
            "wire_break_pullup": {
                "robust_high_fault_candidate_ohm": 20_000,
                "status": "20 kΩ is the only evaluated TI-recommended pull-up candidate that keeps the receiver-side ADS9324 AINP within 150 mV of VCC at all 4.5–5.5 V supply points after the 1.36 kΩ AFE path and 1 MΩ ADC load; the sensor-side OUT node is also checked separately against TI's application guidance",
                "caveat": "This is a calculated topology-specific candidate, not a component selection or a TI guaranteed fault threshold for this complete system.",
            },
            "startup": {
                "drv5055_ton": "TI defines tON from VCC crossing 3 V until OUT is within 5% of VQ, but the published electrical-characteristics table does not give a min/typ/max tON value.",
                "design_implication": "Do not invent a fixed startup delay from the tON definition. Treat samples as invalid until an independently defined rail-valid and sensor-output-stable policy is satisfied; startup timing remains a separate Stage 3 task.",
            },
        },
        "acceptance_checks": checks,
        "spice": None,
        "decisions_not_made": [
            "No DRV5055 suffix (A2/A3) is selected.",
            "No pull-up value or tolerance/package is selected.",
            "No sensor-to-ADC cable or connector pinout is selected; the pull-up is assumed on the sensor side as in TI Figure 7-1.",
            "No automatic firmware fault threshold or debounce policy is selected.",
            "No sensor-output transient, fault current transient, ESD, reverse-supply, cable inductance or hot-plug model is included.",
        ],
        "limitations": [
            "TI DRV5055 SBAS640C Rev C §7.1.4 is application guidance; the data sheet explicitly says application sections are not part of the component specification and are not warranted by TI.",
            "The 20–100 kΩ pull-up recommendation is evaluated with the existing 1 MΩ ADS9324 input and 1.36 kΩ external series path. The receiver-side loading can materially change the sensor-side fault voltage.",
            "The sensor output is represented by a bounded first-order Thevenin source with an assumed 100 Ω source resistance; TI does not specify that output resistance in this model.",
            "The 0.486–0.514 quiescent ratio comes from the 5 V, 25°C VQ min/max values. The ±1%×VCC quiescent temperature drift is crossed independently for non-reference sensor temperatures; it is not a guaranteed tolerance distribution.",
            "The sensitivity and STC min/typ/max values are crossed independently. Typical NdFeB/ferrite magnet coefficients are applied to independent magnet temperatures; these are first-order synthetic corners, not measured magnet fields.",
            "The 36 mT value is the Stage 1 design-envelope candidate; 42 mT is the DRV5055A2 5 V, 25°C datasheet linear-range typical endpoint and a stress point, not a full-temperature guaranteed field range.",
            "An open OUT wire between the sensor-side pull-up and controller disconnects the pull-up from the receiver. The receiver input is pulled low by the 1 MΩ ADC path, so this fault is detected as low; it does not prove that the sensor-side pull-up alone diagnoses every cable-break location.",
            "The ADC's 1 MΩ input resistance and 10 pF typical capacitance are treated as an external DC load here; the internal ADS9324 PGA, clamp and code behaviour are not modelled.",
            "The DRV5055 tON section defines a timing measurement but the published electrical-characteristics table provides no tON min/typ/max. No deterministic startup deadline is invented.",
        ],
    }

    if spice_measurements is None:
        return report

    expected = _expected_spice_cases()
    checks_with_spice = dict(checks)
    spice_checks: dict[str, bool] = {}
    maximum_error = 0.0
    measured = spice_measurements["measured"]
    for group in ("normal", "high_impedance", "faults"):
        for key, expected_row in expected[group].items():
            measured_row = measured[group][key]
            for metric in ("sensor_out_pin_v", "adc_ainp_v"):
                error = abs(measured_row[metric] - expected_row[metric])
                maximum_error = max(maximum_error, error)
                passed = error <= SPICE_ABSOLUTE_TOLERANCE_V
                spice_checks[f"{group}_{key}_{metric}_matches_analytic"] = passed
    all_checks = {**checks_with_spice, **spice_checks}
    report["acceptance_checks"] = all_checks
    report["spice"] = {
        "simulator": spice_measurements["simulator"],
        "deck": spice_measurements["deck"],
        "log": spice_measurements["log"],
        "maximum_absolute_dc_error_v": maximum_error,
        "absolute_dc_tolerance_v": SPICE_ABSOLUTE_TOLERANCE_V,
        "measurement_count": sum(len(group) for group in measured.values()) * 2,
        "checks": spice_checks,
        "measurements": measured,
        "scope": (
            "external Hall source, pull-up, series filter and ADC input load only; "
            "sensor silicon fault output states are TI application-guidance inputs"
        ),
    }
    report["status"] = "passed" if all(all_checks.values()) else "failed"
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/stage3-drv5055-wire-fault"),
    )
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--ngspice", type=str, default=None)
    parser.add_argument(
        "--deck",
        type=Path,
        default=Path(__file__).resolve().parents[1]
        / "hardware" / "spice" / "drv5055_wire_fault_pullup.cir",
    )
    args = parser.parse_args()
    measurements = run_spice_reference(
        output_dir=args.output_dir,
        ngspice_executable=args.ngspice,
        deck_path=args.deck,
    )
    report = build_drv5055_wire_fault_report(measurements)
    report_path = Path(args.report) if args.report else (
        args.output_dir / "drv5055-wire-fault-report.json"
    )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "status": report["status"],
        "case_count": report["case_count"],
        "acceptance_checks": report["acceptance_checks"],
        "engineering_findings": report["engineering_findings"],
        "maximum_sensor_output_current_a": report["maximum_sensor_output_current_a"],
        "pullup_fault_coverage_summary": report["pullup_fault_coverage_summary"],
        "spice_maximum_absolute_dc_error_v": report.get("spice", {}).get(
            "maximum_absolute_dc_error_v"
        ),
        "report_path": str(report_path),
    }, indent=2, sort_keys=True))
    if report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
