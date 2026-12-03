#!/usr/bin/env python3
"""Run nine independent Hall channels and the AIN10 rail monitor in ngspice.

This is a deterministic behavioural reference-cell cross-check, not a vendor
DRV5055/ADS9324 macro-model, physical measurement, or released hardware design.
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

import numpy as np

from ads9324_response import apply_ads9324_typical_response_offline
from hall_afe_design import HallAFEArchitecture


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DECK = REPOSITORY_ROOT / "hardware" / "spice" / "hall_afe_nine_channel.cir"

# The channel map is the Stage 1 contract: seven string sensors, two outer
# references, then AIN10 as the sensor-rail monitor.
CHANNELS = (
    {"adc_channel": 1, "name": "STRING_1", "role": "string", "field_mt": 8.0, "qfrac": 0.500, "sensitivity_v_per_mt": 0.0500},
    {"adc_channel": 2, "name": "STRING_2", "role": "string", "field_mt": -36.0, "qfrac": 0.486, "sensitivity_v_per_mt": 0.0525},
    {"adc_channel": 3, "name": "STRING_3", "role": "string", "field_mt": 36.0, "qfrac": 0.514, "sensitivity_v_per_mt": 0.0525},
    {"adc_channel": 4, "name": "STRING_4", "role": "string", "field_mt": 6.0, "qfrac": 0.486, "sensitivity_v_per_mt": 0.0475},
    {"adc_channel": 5, "name": "STRING_5", "role": "string", "field_mt": -10.0, "qfrac": 0.514, "sensitivity_v_per_mt": 0.0475},
    {"adc_channel": 6, "name": "STRING_6", "role": "string", "field_mt": 0.0, "qfrac": 0.500, "sensitivity_v_per_mt": 0.0500},
    {"adc_channel": 7, "name": "STRING_7", "role": "string", "field_mt": 15.0, "qfrac": 0.500, "sensitivity_v_per_mt": 0.0500},
    {"adc_channel": 8, "name": "OUTER_REFERENCE_LEFT", "role": "outer_reference", "field_mt": 0.10, "qfrac": 0.500, "sensitivity_v_per_mt": 0.0500},
    {"adc_channel": 9, "name": "OUTER_REFERENCE_RIGHT", "role": "outer_reference", "field_mt": -0.10, "qfrac": 0.500, "sensitivity_v_per_mt": 0.0500},
)

SENSOR_SUPPLY_CASES_V = (4.5, 5.0, 5.5)
MONITOR_DIVIDER_TOP_OHM = 10_000.0
MONITOR_DIVIDER_BOTTOM_OHM = 10_000.0
MONITOR_RETURN_OHM = 4_990.0
FIELD_RIPPLE_MT = 0.001
TRANSIENT_FREQUENCY_HZ = 8_000.0

AC_MAGNITUDE_TOLERANCE_DB = 0.02
AC_PHASE_TOLERANCE_DEG = 0.2
TRANSIENT_AMPLITUDE_RELATIVE_TOLERANCE = 0.02
OPERATING_POINT_TOLERANCE_V = 2e-6
INDEPENDENT_CHANNEL_RIPPLE_TOLERANCE_V = 1e-7


def _format_spice_number(value: float) -> str:
    if not math.isfinite(value):
        raise ValueError("SPICE parameter values must be finite")
    return f"{value:.15g}"


def _render_deck(
    template: str,
    supply_v: float,
    circuit_case: dict[str, Any] | None = None,
) -> str:
    """Apply a validated set of supply and passive-network parameters."""
    case = circuit_case or {}
    values = {
        "VCC": supply_v,
        "RSOURCE_OHM": case.get("source_resistance_ohm", 100.0),
        "RAFE1_OHM": case.get("r1_ohm", 680.0),
        "RAFE2_OHM": case.get("r2_ohm", 680.0),
        "CAFE1_F": case.get("c1_f", 3.3e-9),
        "CAFE2_F": case.get("c2_f", 3.3e-9),
        "RRETURN_OHM": case.get("negative_return_ohm", 1_470.0),
        "RMON_TOP_OHM": case.get("monitor_top_ohm", 10_000.0),
        "RMON_BOTTOM_OHM": case.get("monitor_bottom_ohm", 10_000.0),
        "RMON_RETURN_OHM": case.get("monitor_return_ohm", 4_990.0),
        "ADC_INPUT_RESISTANCE_OHM": case.get("adc_input_resistance_ohm", 1_000_000.0),
    }
    rendered = template
    for name, value in values.items():
        rendered, replacements = re.subn(
            rf"(?m)^\.param\s+{name}\s*=.*$",
            f".param {name} = {_format_spice_number(float(value))}",
            rendered,
        )
        if replacements != 1:
            raise ValueError(
                f"Expected exactly one .param {name} in the reference deck; "
                f"found {replacements}"
            )
    return rendered


def _printed_voltage(log_text: str, node_name: str) -> float:
    pattern = re.compile(
        rf"v\({re.escape(node_name)}\)\s*=\s*"
        r"([-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?)",
        re.IGNORECASE,
    )
    match = pattern.search(log_text)
    if match is None:
        raise RuntimeError(
            f"ngspice operating-point log did not contain v({node_name})"
        )
    return float(match.group(1))


def _read_wrdata(path: Path, expected_columns: int) -> np.ndarray:
    if not path.is_file():
        raise RuntimeError(f"ngspice did not create expected output: {path.name}")
    data = np.loadtxt(path, skiprows=1, dtype=np.float64)
    if data.ndim != 2 or data.shape[1] != expected_columns:
        raise RuntimeError(
            f"Unexpected {path.name} shape {data.shape}; "
            f"expected N × {expected_columns}"
        )
    if not np.all(np.isfinite(data)):
        raise RuntimeError(f"Non-finite values in ngspice output {path.name}")
    return data


def _fit_sine_amplitude(time_s: np.ndarray, signal_v: np.ndarray) -> float:
    start = time_s[-1] - 4.0 / TRANSIENT_FREQUENCY_HZ
    selected = time_s >= start
    t = time_s[selected]
    y = signal_v[selected]
    if t.size < 100:
        raise RuntimeError("Transient output contains too few samples for sine fit")
    phase = 2.0 * math.pi * TRANSIENT_FREQUENCY_HZ * t
    design = np.column_stack((np.sin(phase), np.cos(phase), np.ones_like(phase)))
    coefficients, _, _, _ = np.linalg.lstsq(design, y, rcond=None)
    return float(math.hypot(coefficients[0], coefficients[1]))


def _channel_ideal_voltage(channel: dict[str, Any], supply_v: float) -> float:
    ideal = (
        float(channel["qfrac"]) * supply_v
        + float(channel["sensitivity_v_per_mt"]) * float(channel["field_mt"])
    )
    return min(max(ideal, 0.2), supply_v - 0.2)


def _run_supply_case(
    supply_v: float,
    *,
    output_dir: Path,
    executable: str,
    template: str,
    architecture: HallAFEArchitecture,
    circuit_case: dict[str, Any] | None = None,
    case_name: str | None = None,
) -> dict[str, Any]:
    circuit = {
        "source_resistance_ohm": 100.0,
        "r1_ohm": 680.0,
        "r2_ohm": 680.0,
        "c1_f": 3.3e-9,
        "c2_f": 3.3e-9,
        "negative_return_ohm": 1_470.0,
        "monitor_top_ohm": MONITOR_DIVIDER_TOP_OHM,
        "monitor_bottom_ohm": MONITOR_DIVIDER_BOTTOM_OHM,
        "monitor_return_ohm": MONITOR_RETURN_OHM,
        "adc_input_resistance_ohm": architecture.adc.input_resistance_ohm,
        **(circuit_case or {}),
    }
    case_name = case_name or f"sensor-supply-{supply_v:.1f}v"
    case_dir = output_dir / case_name
    case_dir.mkdir(parents=True, exist_ok=True)
    deck_path = case_dir / "hall_afe_nine_channel.cir"
    log_path = case_dir / "ngspice.log"
    deck_path.write_text(_render_deck(template, supply_v, circuit), encoding="utf-8")

    completed = subprocess.run(
        [executable, "-o", str(log_path), deck_path.name],
        cwd=case_dir,
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    if completed.returncode != 0:
        log = (
            log_path.read_text(encoding="utf-8", errors="replace")[-8000:]
            if log_path.exists()
            else ""
        )
        raise RuntimeError(
            f"ngspice failed for {case_name} with exit code "
            f"{completed.returncode}\nstdout:\n{completed.stdout[-2000:]}"
            f"\nstderr:\n{completed.stderr[-2000:]}\nlog:\n{log}"
        )

    log_text = log_path.read_text(encoding="utf-8", errors="replace")
    actual_positive = [
        _printed_voltage(log_text, f"ain{channel['adc_channel']}p")
        for channel in CHANNELS
    ]
    actual_negative = [
        _printed_voltage(log_text, f"ain{channel['adc_channel']}m")
        for channel in CHANNELS
    ]
    actual_monitor_positive = _printed_voltage(log_text, "ain10p")
    actual_monitor_negative = _printed_voltage(log_text, "ain10m")

    loaded_filter_gain = float(
        architecture.filter.transfer(
            0.0,
            source_resistance_ohm=circuit["source_resistance_ohm"],
            load_resistance_ohm=architecture.adc.input_resistance_ohm,
            load_capacitance_f=architecture.adc.input_capacitance_f,
            r1_scale=circuit["r1_ohm"] / 680.0,
            r2_scale=circuit["r2_ohm"] / 680.0,
            c1_scale=circuit["c1_f"] / 3.3e-9,
            c2_scale=circuit["c2_f"] / 3.3e-9,
        ).real
    )
    channel_results = []
    for i, channel in enumerate(CHANNELS):
        hall_raw = _channel_ideal_voltage(channel, supply_v)
        expected_adc = hall_raw * loaded_filter_gain
        actual_adc = actual_positive[i]
        channel_results.append(
            {
                **channel,
                "expected_hall_output_v": hall_raw,
                "expected_adc_input_v": expected_adc,
                "ngspice_adc_input_v": actual_adc,
                "negative_input_v": actual_negative[i],
                "adc_error_v": actual_adc - expected_adc,
                "checks": {
                    "positive_input_matches_analytical_dc": (
                        abs(actual_adc - expected_adc) <= OPERATING_POINT_TOLERANCE_V
                    ),
                    "hall_output_within_modelled_sensor_rails": (
                        0.2 < hall_raw < supply_v - 0.2
                    ),
                    "adc_positive_input_within_plus_minus_5v_range": (
                        -architecture.adc.single_ended_range_v
                        < actual_adc
                        < architecture.adc.single_ended_range_v
                    ),
                    "adc_single_ended_common_mode_within_limit": (
                        abs(actual_adc) / 2.0 < architecture.adc.common_mode_limit_v
                    ),
                    "negative_input_return_at_ground": (
                        abs(actual_negative[i]) <= OPERATING_POINT_TOLERANCE_V
                    ),
                },
            }
        )

    divider_parallel_ohm = 1.0 / (
        1.0 / circuit["monitor_bottom_ohm"]
        + 1.0 / architecture.adc.input_resistance_ohm
    )
    loaded_divider_ratio = divider_parallel_ohm / (
        circuit["monitor_top_ohm"] + divider_parallel_ohm
    )
    expected_monitor_v = supply_v * loaded_divider_ratio
    monitor_thevenin_ohm = 1.0 / (
        1.0 / circuit["monitor_top_ohm"]
        + 1.0 / divider_parallel_ohm
    )
    monitor_return_mismatch_fraction = (
        abs(circuit["monitor_return_ohm"] - monitor_thevenin_ohm)
        / monitor_thevenin_ohm
    )
    monitor_checks = {
        "ain10_loaded_divider_matches_analytical_value": (
            abs(actual_monitor_positive - expected_monitor_v)
            <= OPERATING_POINT_TOLERANCE_V
        ),
        "ain10_positive_input_within_plus_minus_5v_range": (
            -architecture.adc.single_ended_range_v
            < actual_monitor_positive
            < architecture.adc.single_ended_range_v
        ),
        "ain10_single_ended_common_mode_within_limit": (
            abs(actual_monitor_positive) / 2.0
            < architecture.adc.common_mode_limit_v
        ),
        "ain10_negative_return_at_ground": (
            abs(actual_monitor_negative) <= OPERATING_POINT_TOLERANCE_V
        ),
    }

    ac = _read_wrdata(case_dir / "ac-channel1.tsv", 3)
    frequency_hz = ac[:, 0]
    measured_magnitude_db = ac[:, 1]
    # ngspice vp() reports radians; the acceptance tolerance is in degrees.
    measured_phase_deg = np.rad2deg(ac[:, 2])
    transfer_scales = {
        "source_resistance_ohm": circuit["source_resistance_ohm"],
        "r1_scale": circuit["r1_ohm"] / 680.0,
        "r2_scale": circuit["r2_ohm"] / 680.0,
        "c1_scale": circuit["c1_f"] / 3.3e-9,
        "c2_scale": circuit["c2_f"] / 3.3e-9,
    }
    # The ngspice AC response ends at AINP-AINM. Compare only the Hall
    # and external passive network here; the TI ADC magnitude-only response
    # and separate scalar bulk delay are applied to the transient offline.
    passive_transfer = architecture.passive_transfer(
        frequency_hz, **transfer_scales
    )
    expected_magnitude_db = 20.0 * np.log10(
        architecture.sensor.sensitivity_v_per_mt * np.abs(passive_transfer)
    )
    expected_phase_deg = np.angle(passive_transfer, deg=True)
    magnitude_error_db = float(
        np.max(np.abs(measured_magnitude_db - expected_magnitude_db))
    )
    phase_error_deg = (
        measured_phase_deg - expected_phase_deg + 180.0
    ) % 360.0 - 180.0
    maximum_phase_error_deg = float(np.max(np.abs(phase_error_deg)))
    composite_transfer = architecture.transfer(frequency_hz, **transfer_scales)
    composite_magnitude_db = 20.0 * np.log10(
        architecture.sensor.sensitivity_v_per_mt * np.abs(composite_transfer)
    )
    adc_response = architecture.adc_response(frequency_hz)

    transient = _read_wrdata(
        case_dir / "transient-all-channels.tsv",
        expected_columns=11,
    )
    time_s = transient[:, 0]
    if np.any(np.diff(time_s) <= 0.0):
        raise RuntimeError("Transient time vector is not strictly increasing")
    adc_time_s, adc_transient_channel1_v = apply_ads9324_typical_response_offline(
        time_s,
        transient[:, 1],
    )
    measured_transient_amplitude = _fit_sine_amplitude(
        adc_time_s,
        adc_transient_channel1_v,
    )
    expected_transient_amplitude = (
        float(CHANNELS[0]["sensitivity_v_per_mt"])
        * FIELD_RIPPLE_MT
        * abs(
            complex(
                architecture.transfer(
                    TRANSIENT_FREQUENCY_HZ,
                    **transfer_scales,
                )
            )
        )
    )
    transient_error_fraction = (
        abs(measured_transient_amplitude - expected_transient_amplitude)
        / expected_transient_amplitude
    )

    # FIELD1 is the only time-varying input. This checks that no idealised
    # schematic connection accidentally sums that transient into channels 2-9
    # or into the rail-monitor path. It does not model PCB parasitic crosstalk.
    tail_start = time_s[-1] - 4.0 / TRANSIENT_FREQUENCY_HZ
    tail = transient[time_s >= tail_start, 1:]
    cross_channel_peak_to_peak_v = [
        float(np.ptp(tail[:, column]))
        for column in range(1, 10)
    ]
    maximum_unstimulated_ripple_v = max(cross_channel_peak_to_peak_v)

    ac_points = []
    for requested_hz in (100.0, 1_000.0, 8_000.0, 25_500.0, 48_000.0, 100_000.0):
        index = int(np.argmin(np.abs(frequency_hz - requested_hz)))
        ac_points.append(
            {
                "frequency_hz": float(frequency_hz[index]),
                "ngspice_differential_pin_magnitude_dbv": float(measured_magnitude_db[index]),
                "analytical_passive_pin_magnitude_dbv": float(expected_magnitude_db[index]),
                "ngspice_differential_pin_phase_deg": float(measured_phase_deg[index]),
                "analytical_passive_pin_phase_deg": float(expected_phase_deg[index]),
                "composite_ads9324_input_to_midi_magnitude_dbv": float(composite_magnitude_db[index]),
                "ads9324_digitized_magnitude_db": float(20.0 * np.log10(abs(adc_response[index]))),
            }
        )

    channel_checks = {
        name: all(channel["checks"][name] for channel in channel_results)
        for name in channel_results[0]["checks"]
    }
    checks = {
        **channel_checks,
        **monitor_checks,
    }
    checks["nine_independent_observations_present"] = len(channel_results) == 9
    checks["channel1_ac_magnitude_matches_analytical"] = (
        magnitude_error_db <= AC_MAGNITUDE_TOLERANCE_DB
    )
    checks["channel1_ac_phase_matches_analytical"] = (
        maximum_phase_error_deg <= AC_PHASE_TOLERANCE_DEG
    )
    checks["channel1_transient_matches_analytical"] = (
        transient_error_fraction <= TRANSIENT_AMPLITUDE_RELATIVE_TOLERANCE
    )
    checks["unstimulated_channels_and_monitor_remain_independent"] = (
        maximum_unstimulated_ripple_v <= INDEPENDENT_CHANNEL_RIPPLE_TOLERANCE_V
    )

    return {
        "name": case_name,
        "sensor_supply_v": supply_v,
        "circuit_parameters": circuit,
        "positive_signal_source_thevenin_ohm": (
            circuit["source_resistance_ohm"]
            + circuit["r1_ohm"]
            + circuit["r2_ohm"]
        ),
        "negative_signal_return_ohm": circuit["negative_return_ohm"],
        "signal_return_mismatch_fraction": (
            abs(
                circuit["negative_return_ohm"]
                - circuit["source_resistance_ohm"]
                - circuit["r1_ohm"]
                - circuit["r2_ohm"]
            )
            / (
                circuit["source_resistance_ohm"]
                + circuit["r1_ohm"]
                + circuit["r2_ohm"]
            )
        ),
        "monitor_return_thevenin_ohm": monitor_thevenin_ohm,
        "monitor_return_mismatch_fraction": monitor_return_mismatch_fraction,
        "channels": channel_results,
        "ain10_monitor": {
            "divider_top_ohm": circuit["monitor_top_ohm"],
            "divider_bottom_ohm": circuit["monitor_bottom_ohm"],
            "adc_input_resistance_ohm": architecture.adc.input_resistance_ohm,
            "adc_input_capacitance_f": architecture.adc.input_capacitance_f,
            "negative_return_ohm": circuit["monitor_return_ohm"],
            "return_thevenin_ohm": monitor_thevenin_ohm,
            "return_mismatch_fraction": monitor_return_mismatch_fraction,
            "loaded_divider_ratio": loaded_divider_ratio,
            "expected_voltage_v": expected_monitor_v,
            "ngspice_voltage_v": actual_monitor_positive,
            "negative_input_v": actual_monitor_negative,
            "error_v": actual_monitor_positive - expected_monitor_v,
            "checks": monitor_checks,
        },
        "checks": checks,
        "ac_comparison": {
            "comparison_scope": "AINP-AINM differential pin; Hall and external passive AFE only; TI internal ADC phase curve is not published",
            "frequency_points": int(frequency_hz.size),
            "max_abs_magnitude_error_db": magnitude_error_db,
            "max_abs_phase_error_deg": maximum_phase_error_deg,
            "comparison_points": ac_points,
        },
        "transient_comparison": {
            "postprocessing": "shared Stage 2 digitized ADC magnitude-only block response plus separate 6.2 us scalar bulk delay",
            "stimulus_channel": "STRING_1",
            "stimulus_frequency_hz": TRANSIENT_FREQUENCY_HZ,
            "field_ripple_peak_mt": FIELD_RIPPLE_MT,
            "measured_output_peak_v": measured_transient_amplitude,
            "analytical_output_peak_v": expected_transient_amplitude,
            "relative_amplitude_error_fraction": float(transient_error_fraction),
            "maximum_unstimulated_channel_or_monitor_peak_to_peak_v": (
                maximum_unstimulated_ripple_v
            ),
            "unstimulated_channel_peak_to_peak_v": cross_channel_peak_to_peak_v,
        },
        "artifacts": {
            "netlist": str(deck_path.relative_to(output_dir)),
            "log": str(log_path.relative_to(output_dir)),
            "ac_data": str((case_dir / "ac-channel1.tsv").relative_to(output_dir)),
            "transient_data": str(
                (case_dir / "transient-all-channels.tsv").relative_to(output_dir)
            ),
        },
    }


def run_hall_afe_nine_channel_study(
    *,
    output_dir: Path | str,
    ngspice_executable: str | None = None,
    deck_path: Path | str = DEFAULT_DECK,
) -> dict[str, Any]:
    """Run all nine observations plus the rail monitor at 4.5/5/5.5 V."""
    executable = ngspice_executable or shutil.which("ngspice")
    if not executable:
        raise FileNotFoundError(
            "ngspice was not found on PATH; install the pinned CI simulator "
            "or pass ngspice_executable explicitly"
        )
    executable = str(Path(executable).resolve())
    version_result = subprocess.run(
        [executable, "-v"],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    version_text = (version_result.stdout + "\n" + version_result.stderr).strip()
    if version_result.returncode != 0 or "ngspice" not in version_text.lower():
        raise RuntimeError(f"Unable to identify ngspice version:\n{version_text}")
    version_line = next(
        (
            line.strip()
            for line in version_text.splitlines()
            if "ngspice-" in line.lower()
        ),
        None,
    )
    if version_line is None:
        raise RuntimeError(
            f"ngspice version output did not contain a version identifier:\n{version_text}"
        )

    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    template = Path(deck_path).read_text(encoding="utf-8")
    architecture = HallAFEArchitecture()
    cases = [
        _run_supply_case(
            supply_v,
            output_dir=output_dir,
            executable=executable,
            template=template,
            architecture=architecture,
        )
        for supply_v in SENSOR_SUPPLY_CASES_V
    ]

    ac_errors_db = [item["ac_comparison"]["max_abs_magnitude_error_db"] for item in cases]
    phase_errors_deg = [item["ac_comparison"]["max_abs_phase_error_deg"] for item in cases]
    transient_errors = [
        item["transient_comparison"]["relative_amplitude_error_fraction"]
        for item in cases
    ]
    checks = {
        "all_nine_channels_pass_all_three_supply_cases": all(
            all(item["checks"][key] for key in item["checks"] if key not in {
                "channel1_ac_magnitude_matches_analytical",
                "channel1_ac_phase_matches_analytical",
                "channel1_transient_matches_analytical",
                "unstimulated_channels_and_monitor_remain_independent",
            })
            for item in cases
        ),
        "channel1_ac_magnitude_matches_analytical": max(ac_errors_db) <= AC_MAGNITUDE_TOLERANCE_DB,
        "channel1_ac_phase_matches_analytical": max(phase_errors_deg) <= AC_PHASE_TOLERANCE_DEG,
        "channel1_transient_matches_analytical": max(transient_errors) <= TRANSIENT_AMPLITUDE_RELATIVE_TOLERANCE,
        "unstimulated_channels_and_monitor_remain_independent": all(
            item["checks"]["unstimulated_channels_and_monitor_remain_independent"]
            for item in cases
        ),
        "all_three_supply_cases_present": [
            item["sensor_supply_v"] for item in cases
        ] == list(SENSOR_SUPPLY_CASES_V),
    }
    report = {
        "status": "passed" if all(checks.values()) else "failed",
        "evidence_class": "ngspice_differential_pin_nine_channel_with_ti_digitized_adc_magnitude_postprocessing",
        "design_status": "schematic_level_candidate_not_released",
        "simulator": {
            "name": "ngspice",
            "version_line": version_line,
        },
        "architecture": {
            "string_sensor_channels": 7,
            "outer_reference_channels": 2,
            "hall_observation_channels": 9,
            "sensor_supply_monitor_adc_channel": 10,
            "reserved_adc_channels": [11, 12, 13, 14, 15, 16],
            "pre_adc_summing": False,
        },
        "model_scope": [
            "Nine independent behavioural DRV5055A2 / passive AFE / differential AINP-AINM pin paths are simulated with separate field stimuli and preserved ADC channel identities.",
            "The SPICE decks stop at the loaded ADC pins. The TI-digitized typical ±5 V magnitude curve is applied offline through the shared Stage 2 response model; its separate 6.2 us typical phase-delay datum is applied as scalar bulk delay. TI does not publish a frequency-resolved phase curve.",
            "The 100 ohm Hall source resistance is an explicit engineering assumption, not a sourced DRV5055 output impedance.",
            "Each channel includes two 680 ohm / 3.3 nF passive stages and ADS9324 1 Mohm / 10 pF input loading.",
            "Each channel includes a first-order 20 kHz Hall pole. The ADC frequency-dependent magnitude comes from the digitized TI typical curve; its separate 6.2 us typical phase-delay datum is applied as scalar bulk delay.",
            "AIN10 includes a loaded 10 kohm / 10 kohm sensor-supply divider, separate 1 Mohm / 10 pF positive and negative input loads, and a 4.99 kohm negative-input return; the ADC magnitude/delay model is applied separately offline.",
            "Nine channels receive independent field-equivalent signals. Only STRING_1 receives the AC and transient stimulus; the other outputs are checked for unintended coupling in the ideal schematic model.",
        ],
        "acceptance_tolerances": {
            "operating_point_voltage_error_v": OPERATING_POINT_TOLERANCE_V,
            "max_abs_ac_magnitude_error_db": AC_MAGNITUDE_TOLERANCE_DB,
            "max_abs_ac_phase_error_deg": AC_PHASE_TOLERANCE_DEG,
            "max_relative_transient_amplitude_error": TRANSIENT_AMPLITUDE_RELATIVE_TOLERANCE,
            "max_unstimulated_channel_or_monitor_ripple_v": INDEPENDENT_CHANNEL_RIPPLE_TOLERANCE_V,
        },
        "cases": cases,
        "acceptance_checks": checks,
        "limitations": [
            "The Hall element is a bounded behavioural block; the ADS9324 internal response is a digitized typical magnitude curve with scalar bulk delay, not a vendor silicon macromodel.",
            "TI does not publish a frequency-resolved ADS9324 phase/group-delay curve. The 6.2 us typical value is applied as a separate scalar bulk delay and may overlap internal group delay.",
            "Sensor and ADC noise, quantization, reference noise, input clamp behaviour and serial conversion/framing are outside this circuit cross-check.",
            "The common V5_SENSOR rail is an ideal voltage source; regulator/source impedance, rail droop, decoupling ESL/ESR and supply-mediated channel coupling are not represented.",
            "The independent-channel check confirms the declared netlist contains no direct pre-ADC summing or unintended schematic cross-connection; it does not predict PCB parasitic crosstalk.",
            "The per-channel q/s values are deterministic corner stimuli, not production-lot or channel-yield distributions.",
            "The AIN10 divider is checked at 4.5/5.0/5.5 V with the typical ADC input resistance; divider resistor tolerance and ADC input-resistance min/max corners remain a follow-up.",
            "The ±36 mT values are synthetic stress inputs, not measured field maps for the intended instrument.",
            "No physical magnetic field solution, displacement-to-field calibration, PCB parasitics, layout coupling, bench validation or released part selection is claimed.",
        ],
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/hall-afe-nine-channel-spice"),
    )
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--ngspice", type=str, default=None)
    parser.add_argument("--deck", type=Path, default=DEFAULT_DECK)
    args = parser.parse_args()

    report = run_hall_afe_nine_channel_study(
        output_dir=args.output_dir,
        ngspice_executable=args.ngspice,
        deck_path=args.deck,
    )
    report_path = args.report or (args.output_dir / "hall-afe-nine-channel-spice-report.json")
    report_path = Path(report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    if report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
