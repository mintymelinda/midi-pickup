#!/usr/bin/env python3
"""Compare ADS9324 single-ended open-wire pull-down candidates.

The analytical model uses the existing Hall AFE DC Thevenin source and the
ADS9324's documented 1 MOhm input load. ngspice checks the external connected,
disconnected and AIN10 divider networks. The ADC's internal clamp/PGA/code
behaviour is not reverse-engineered: Table 7-4 values are datasheet evidence.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DECK = (
    REPOSITORY_ROOT
    / "hardware"
    / "spice"
    / "ads9324_open_wire_pull_down.cir"
)
PULL_DOWN_VALUES_OHM = (2_500.0, 5_000.0, 7_500.0, 10_000.0)
ADC_INPUT_RESISTANCE_OHM = 1_000_000.0
ADC_INPUT_FULL_SCALE_PEAK_V = 5.0
ADC_RESOLUTION_BITS = 16
HALL_SOURCE_RESISTANCE_OHM = 100.0 + 680.0 + 680.0
HALL_RETURN_RESISTANCE_OHM = 1_470.0
HALL_ZERO_FIELD_OUTPUT_V = 2.5
MONITOR_DIVIDER_TOP_OHM = 10_000.0
MONITOR_DIVIDER_BOTTOM_OHM = 10_000.0
MONITOR_SENSOR_RAIL_V = 5.0
SPICE_ABSOLUTE_TOLERANCE_V = 1e-6

# TI ADS9324 SBASB22, Table 7-4, RANGE = ±10 V or ±5 V.
# Values are output-code increments for the open-circuit transition, not
# a model of the ADC's internal analogue front end.
DATASHEET_OPEN_WIRE_TABLE = {
    2_500.0: {"open_wire_safe_lsb16": 2, "single_ended_lsb16": 15},
    5_000.0: {"open_wire_safe_lsb16": 4, "single_ended_lsb16": 30},
    7_500.0: {"open_wire_safe_lsb16": 6, "single_ended_lsb16": 45},
    10_000.0: {"open_wire_safe_lsb16": 8, "single_ended_lsb16": 60},
}


def _parallel_resistance(*values_ohm: float) -> float:
    """Return the parallel combination of finite positive resistances."""
    if not values_ohm or any(
        not math.isfinite(value) or value <= 0.0 for value in values_ohm
    ):
        raise ValueError("parallel resistances must be finite and positive")
    return 1.0 / sum(1.0 / value for value in values_ohm)


def _hall_connected_gain(pull_down_ohm: float | None) -> float:
    """DC gain from Hall output to AINP, including the ADS9324 input load."""
    load = ADC_INPUT_RESISTANCE_OHM
    if pull_down_ohm is not None:
        load = _parallel_resistance(load, pull_down_ohm)
    return load / (HALL_SOURCE_RESISTANCE_OHM + load)


def _monitor_divider_ratio(pull_down_ohm: float | None) -> float:
    """AIN10 ratio including the lower divider, 1 MΩ input and optional RPD."""
    lower_branches = [MONITOR_DIVIDER_BOTTOM_OHM, ADC_INPUT_RESISTANCE_OHM]
    if pull_down_ohm is not None:
        lower_branches.append(pull_down_ohm)
    loaded_bottom = _parallel_resistance(*lower_branches)
    return loaded_bottom / (MONITOR_DIVIDER_TOP_OHM + loaded_bottom)


def _return_mismatch_fraction(pull_down_ohm: float | None) -> float:
    """Compare loaded AINP and AINM Thevenin resistances.

    This is passive source-balance sensitivity only. It is not a CMRR model.
    The ADC's 1 MΩ input resistance is included on both sides.
    """
    positive_branches = [HALL_SOURCE_RESISTANCE_OHM, ADC_INPUT_RESISTANCE_OHM]
    if pull_down_ohm is not None:
        positive_branches.append(pull_down_ohm)
    positive_thevenin = _parallel_resistance(*positive_branches)
    negative_thevenin = _parallel_resistance(
        HALL_RETURN_RESISTANCE_OHM,
        ADC_INPUT_RESISTANCE_OHM,
    )
    return abs(negative_thevenin - positive_thevenin) / HALL_SOURCE_RESISTANCE_OHM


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
        raise RuntimeError(f"ngspice returned a non-finite v({vector})")
    return value


def run_spice_reference(
    *,
    output_dir: Path | str,
    ngspice_executable: str | None = None,
    deck_path: Path | str = DEFAULT_DECK,
) -> dict[str, Any]:
    """Run one operating-point deck covering every Hall and monitor corner."""
    executable = ngspice_executable or shutil.which("ngspice")
    if not executable:
        raise FileNotFoundError(
            "ngspice was not found on PATH; install the pinned CI simulator "
            "or pass ngspice_executable explicitly"
        )
    executable = str(Path(executable).resolve())
    version = subprocess.run(
        [executable, "-v"],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    version_text = (version.stdout + "\n" + version.stderr).strip()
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
    log_path = output_dir / "ads9324-open-wire-ngspice.log"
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
            f"ngspice open-wire reference failed ({completed.returncode}):\n"
            f"{log_text[-6000:]}"
        )

    hall_connected: dict[str, dict[str, float]] = {}
    hall_open: dict[str, float] = {}
    monitor_voltage: dict[str, float] = {}
    cases: tuple[tuple[str, float | None], ...] = (
        ("none", None),
        ("2500", 2_500.0),
        ("5000", 5_000.0),
        ("7500", 7_500.0),
        ("10000", 10_000.0),
    )
    for name, _ in cases:
        hall_connected[name] = {
            "positive_v": _spice_number(log_text, f"p_{name}"),
            "negative_v": _spice_number(log_text, f"m_{name}"),
        }
        monitor_voltage[name] = _spice_number(log_text, f"monitor_{name}")
        if name != "none":
            hall_open[name] = _spice_number(log_text, f"p_open_{name}")

    return {
        "simulator": {"name": "ngspice", "version_line": version_line},
        "deck": str(deck_path),
        "log": str(log_path),
        "hall_connected": hall_connected,
        "hall_open_positive_v": hall_open,
        "monitor_positive_v": monitor_voltage,
    }


def build_ads9324_open_wire_report(
    spice_measurements: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build analytical trade-off evidence and optionally attach SPICE checks."""
    lsb_v = (
        2.0 * ADC_INPUT_FULL_SCALE_PEAK_V
        / (1 << ADC_RESOLUTION_BITS)
    )
    baseline_hall_gain = _hall_connected_gain(None)
    baseline_monitor_ratio = _monitor_divider_ratio(None)
    negative_thevenin = _parallel_resistance(
        HALL_RETURN_RESISTANCE_OHM,
        ADC_INPUT_RESISTANCE_OHM,
    )

    cases: list[dict[str, Any]] = []
    for pull_down_ohm in (None, *PULL_DOWN_VALUES_OHM):
        name = "none" if pull_down_ohm is None else str(int(pull_down_ohm))
        hall_gain = _hall_connected_gain(pull_down_ohm)
        monitor_ratio = _monitor_divider_ratio(pull_down_ohm)
        positive_branches = [
            HALL_SOURCE_RESISTANCE_OHM,
            ADC_INPUT_RESISTANCE_OHM,
        ]
        if pull_down_ohm is not None:
            positive_branches.append(pull_down_ohm)
        positive_thevenin = _parallel_resistance(*positive_branches)
        table = DATASHEET_OPEN_WIRE_TABLE.get(pull_down_ohm)
        cases.append({
            "name": name,
            "pull_down_resistance_ohm": pull_down_ohm,
            "hall_source_resistance_ohm": HALL_SOURCE_RESISTANCE_OHM,
            "hall_connected_dc_gain": hall_gain,
            "hall_gain_relative_to_no_pull_down": hall_gain / baseline_hall_gain,
            "hall_signal_attenuation_relative_to_no_pull_down_fraction": (
                1.0 - hall_gain / baseline_hall_gain
            ),
            "hall_zero_field_adc_positive_v": (
                HALL_ZERO_FIELD_OUTPUT_V * hall_gain
            ),
            "ainp_thevenin_resistance_ohm": positive_thevenin,
            "ainm_thevenin_resistance_ohm": negative_thevenin,
            "ainp_ainm_thevenin_mismatch_fraction": (
                abs(negative_thevenin - positive_thevenin)
                / HALL_SOURCE_RESISTANCE_OHM
            ),
            "ain10_loaded_divider_ratio": monitor_ratio,
            "ain10_ratio_relative_to_no_pull_down": (
                monitor_ratio / baseline_monitor_ratio
            ),
            "ain10_at_five_volt_sensor_rail_v": (
                MONITOR_SENSOR_RAIL_V * monitor_ratio
            ),
            "datasheet_table_7_4": (
                None if table is None else {
                    "input_range": "±5 V or ±10 V",
                    "open_wire_safe_delta_code_lsb16": table["open_wire_safe_lsb16"],
                    "single_ended_delta_code_lsb16": table["single_ended_lsb16"],
                    "open_wire_safe_delta_voltage_v": (
                        table["open_wire_safe_lsb16"] * lsb_v
                    ),
                    "single_ended_delta_voltage_v": (
                        table["single_ended_lsb16"] * lsb_v
                    ),
                }
            ),
        })

    checks = {
        "all_four_datasheet_pull_down_rows_are_present": (
            len(DATASHEET_OPEN_WIRE_TABLE) == 4
            and all(case["datasheet_table_7_4"] is not None for case in cases[1:])
        ),
        "open_wire_safe_table_delta_is_lower_than_single_ended": all(
            case["datasheet_table_7_4"]["open_wire_safe_delta_code_lsb16"]
            < case["datasheet_table_7_4"]["single_ended_delta_code_lsb16"]
            for case in cases[1:]
        ),
        "hall_gain_increases_as_pull_down_resistance_increases": all(
            cases[index]["hall_connected_dc_gain"]
            < cases[index + 1]["hall_connected_dc_gain"]
            for index in range(1, len(cases) - 1)
        ),
        "pull_down_candidates_reduce_hall_gain_vs_no_pull_down": all(
            case["hall_gain_relative_to_no_pull_down"] < 1.0
            for case in cases[1:]
        ),
        "ain10_loading_is_reported_for_every_candidate": all(
            math.isfinite(case["ain10_loaded_divider_ratio"])
            and 0.0 < case["ain10_loaded_divider_ratio"] < baseline_monitor_ratio
            for case in cases[1:]
        ),
        "all_candidate_values_are_finite_and_positive": all(
            math.isfinite(case["hall_connected_dc_gain"])
            and case["hall_connected_dc_gain"] > 0.0
            and case["ainp_thevenin_resistance_ohm"] > 0.0
            for case in cases
        ),
    }

    report: dict[str, Any] = {
        "status": "not_run",
        "evidence_class": "datasheet_register_behaviour_and_calculated_dc_loading_with_ngspice_pin_level_crosscheck",
        "datasheet": {
            "part": "TI ADS9324",
            "document": "SBASB22",
            "revision_date": "December 2025",
            "section": "7.3.7 Open Wire Safe Mode",
            "table": "Table 7-4, RPD and Offset Increment, RANGE = ±10 V or ±5 V",
            "single_ended_mode_cm_range": "101b",
            "single_ended_open_wire_safe_mode_cm_range": "110b",
            "both_inputs_open_circuit_output_code": "within ±16 LSB of the 0 V reference code",
            "rpd_table": [
                {
                    "pull_down_resistance_ohm": resistance,
                    **DATASHEET_OPEN_WIRE_TABLE[resistance],
                }
                for resistance in PULL_DOWN_VALUES_OHM
            ],
            "table_values_are": (
                "datasheet output-code increments for the source-open transition; "
                "they are not generated by this external SPICE circuit"
            ),
        },
        "architecture": {
            "hall_channels": 9,
            "ain10_monitor": "10 kΩ / 10 kΩ V5_SENSOR divider",
            "hall_dc_thevenin_source_ohm": HALL_SOURCE_RESISTANCE_OHM,
            "hall_source_resistance_assumption_ohm": 100.0,
            "hall_filter_r1_r2_ohm": [680.0, 680.0],
            "hall_ainm_return_ohm": HALL_RETURN_RESISTANCE_OHM,
            "ads9324_input_resistance_ohm": ADC_INPUT_RESISTANCE_OHM,
            "ads9324_input_capacitance_f_typical": 10e-12,
            "adc_input_range": "±5 V",
            "sensor_zero_field_output_assumption_v": HALL_ZERO_FIELD_OUTPUT_V,
            "ain10_sensor_rail_assumption_v": MONITOR_SENSOR_RAIL_V,
            "pull_down_connection": "AINnP to analog ground, as in TI Figure 7-7",
        },
        "no_pull_down_baseline": {
            "hall_connected_dc_gain": baseline_hall_gain,
            "ain10_loaded_divider_ratio": baseline_monitor_ratio,
            "ainp_ainm_thevenin_mismatch_fraction": _return_mismatch_fraction(None),
            "datasheet_note": (
                "TI's Table 7-4 'Open (Hi-Z)' row is not used because its "
                "range annotations are ambiguous in the published table."
            ),
        },
        "cases": cases,
        "acceptance_checks": checks,
        "limitations": [
            "The Hall source impedance is the existing 100 Ω engineering assumption plus the two 680 Ω series resistors; the 100 Ω term is not a DRV5055 datasheet specification.",
            "The 1 MΩ ADS9324 input resistance is represented as a constant resistive load. TI does not describe this path as a switched-capacitor input; 10 pF is retained as a typical shunt capacitance but is open at DC.",
            "The model calculates connected-sensor DC attenuation and AIN10 divider loading. It does not model the internal ADS9324 clamp, PGA, converter transfer, or internal open-wire code mechanism.",
            "Table 7-4 is reproduced as datasheet evidence for ±5 V/±10 V ranges. Its single-ended test ties AINnM to ground; the candidate uses a 1.47 kΩ AINM return, so exact silicon offset increments for this source network are not claimed.",
            "The both-inputs-open ±16 LSB statement is a datasheet specification; this deck's zero-volt floating-node result is only an external resistive-network check, not a prediction of ADC output code.",
            "The 2.5/5/7.5/10 kΩ values are comparison points only. No pull-down value or ADC input mode is selected.",
            "The return-resistance comparison is passive Thevenin balance sensitivity only, not a CMRR prediction.",
            "No transient cable fault, clamp current, ESD, reverse-supply, sensor power loss, or physical open-circuit measurement is represented.",
        ],
        "design_decisions_not_made": [
            "Whether the nine Hall inputs should use CM_RANGE_AINn = 101b or 110b remains open.",
            "No RPD value is added to the Hall candidate or AIN10 monitor by this study.",
            "No changes are made to the Stage 1 signal topology, component values, schematic or hardware revision.",
        ],
    }

    if spice_measurements is None:
        return report

    spice_checks: dict[str, bool] = {}
    maximum_error = 0.0
    case_by_name = {case["name"]: case for case in cases}
    for name, expected in case_by_name.items():
        measured = spice_measurements["hall_connected"][name]
        expected_p = HALL_ZERO_FIELD_OUTPUT_V * expected["hall_connected_dc_gain"]
        p_error = abs(measured["positive_v"] - expected_p)
        m_error = abs(measured["negative_v"])
        maximum_error = max(maximum_error, p_error, m_error)
        spice_checks[f"hall_{name}_connected_pin_matches_analytical"] = (
            p_error <= SPICE_ABSOLUTE_TOLERANCE_V
            and m_error <= SPICE_ABSOLUTE_TOLERANCE_V
        )
        measured_monitor = spice_measurements["monitor_positive_v"][name]
        expected_monitor = MONITOR_SENSOR_RAIL_V * expected["ain10_loaded_divider_ratio"]
        monitor_error = abs(measured_monitor - expected_monitor)
        maximum_error = max(maximum_error, monitor_error)
        spice_checks[f"ain10_{name}_matches_analytical"] = (
            monitor_error <= SPICE_ABSOLUTE_TOLERANCE_V
        )
        if name != "none":
            open_pin = spice_measurements["hall_open_positive_v"][name]
            maximum_error = max(maximum_error, abs(open_pin))
            spice_checks[f"hall_{name}_open_pin_is_grounded_by_network"] = (
                abs(open_pin) <= SPICE_ABSOLUTE_TOLERANCE_V
            )

    all_checks = {**checks, **spice_checks}
    report["spice"] = {
        "simulator": spice_measurements["simulator"],
        "deck": spice_measurements["deck"],
        "log": spice_measurements["log"],
        "maximum_absolute_dc_error_v": maximum_error,
        "absolute_dc_tolerance_v": SPICE_ABSOLUTE_TOLERANCE_V,
        "checks": spice_checks,
        "measurements": spice_measurements,
        "scope": (
            "external resistor network only; ADC clamp/PGA/open-wire code behaviour "
            "is represented by the TI datasheet table, not a behavioural macromodel"
        ),
    }
    report["acceptance_checks"] = all_checks
    report["status"] = "passed" if all(all_checks.values()) else "failed"
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/stage3-ads9324-open-wire"),
    )
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--ngspice", type=str, default=None)
    parser.add_argument("--deck", type=Path, default=DEFAULT_DECK)
    args = parser.parse_args()

    measurements = run_spice_reference(
        output_dir=args.output_dir,
        ngspice_executable=args.ngspice,
        deck_path=args.deck,
    )
    report = build_ads9324_open_wire_report(measurements)
    report_path = args.report or (
        args.output_dir / "ads9324-open-wire-report.json"
    )
    report_path = Path(report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "status": report["status"],
        "acceptance_checks": report["acceptance_checks"],
        "hall_attenuation_by_pull_down": {
            case["name"]: case["hall_signal_attenuation_relative_to_no_pull_down_fraction"]
            for case in report["cases"]
        },
        "ain10_ratio_by_pull_down": {
            case["name"]: case["ain10_loaded_divider_ratio"]
            for case in report["cases"]
        },
        "spice_maximum_absolute_dc_error_v": (
            report.get("spice", {}).get("maximum_absolute_dc_error_v")
        ),
        "report_path": str(report_path),
    }, indent=2, sort_keys=True))
    if report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
