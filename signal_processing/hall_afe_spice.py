#!/usr/bin/env python3
"""Run the bounded behavioural one-channel Hall AFE reference cell in ngspice.

The result is a deterministic circuit-model cross-check, not a vendor device
macromodel, physical measurement, or released hardware design.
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
DEFAULT_DECK = REPOSITORY_ROOT / "hardware" / "spice" / "hall_afe_one_channel.cir"

CASES = (
    {
        "name": "nominal",
        "vcc": 5.0,
        "quiescent_fraction": 0.5,
        "sensitivity_v_per_mt": 0.050,
        "field_bias_mt": 8.0,
    },
    {
        "name": "negative_field_headroom",
        "vcc": 4.95,
        "quiescent_fraction": 0.486,
        "sensitivity_v_per_mt": 0.0525,
        "field_bias_mt": -36.0,
    },
    {
        "name": "positive_field_headroom",
        "vcc": 5.05,
        "quiescent_fraction": 0.514,
        "sensitivity_v_per_mt": 0.0525,
        "field_bias_mt": 36.0,
    },
)

FIELD_RIPPLE_MT = 0.001
TRANSIENT_FREQUENCY_HZ = 8_000.0
AC_MAGNITUDE_TOLERANCE_DB = 0.02
AC_PHASE_TOLERANCE_DEG = 0.2
TRANSIENT_AMPLITUDE_RELATIVE_TOLERANCE = 0.02
OPERATING_POINT_TOLERANCE_V = 2e-6


def _format_spice_number(value: float) -> str:
    if not math.isfinite(value):
        raise ValueError("SPICE parameter values must be finite")
    return f"{value:.15g}"


def _render_deck(template: str, case: dict[str, Any]) -> str:
    """Override only the four reviewed operating-point parameters."""
    values = {
        "VCC": case["vcc"],
        "QFRAC": case["quiescent_fraction"],
        "SENS": case["sensitivity_v_per_mt"],
        "BIAS": case["field_bias_mt"],
    }
    rendered = template
    for name, value in values.items():
        pattern = rf"(?m)^\.param\s+{name}\s*=.*$"
        rendered, replacements = re.subn(
            pattern,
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


def _run_case(
    case: dict[str, Any],
    *,
    output_dir: Path,
    ngspice_executable: str,
    template: str,
    architecture: HallAFEArchitecture,
) -> dict[str, Any]:
    case_dir = output_dir / case["name"]
    case_dir.mkdir(parents=True, exist_ok=True)
    deck_path = case_dir / "hall_afe_one_channel.cir"
    log_path = case_dir / "ngspice.log"
    deck_path.write_text(_render_deck(template, case), encoding="utf-8")

    completed = subprocess.run(
        [ngspice_executable, "-o", str(log_path), deck_path.name],
        cwd=case_dir,
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    if completed.returncode != 0:
        stdout = completed.stdout[-2000:]
        stderr = completed.stderr[-2000:]
        log = log_path.read_text(encoding="utf-8", errors="replace")[-6000:] if log_path.exists() else ""
        raise RuntimeError(
            f"ngspice failed for {case['name']} with exit code "
            f"{completed.returncode}\nstdout:\n{stdout}\nstderr:\n{stderr}\nlog:\n{log}"
        )

    log_text = log_path.read_text(encoding="utf-8", errors="replace")
    actual_hall_v = _printed_voltage(log_text, "hall_raw")
    actual_afe_input_v = _printed_voltage(log_text, "afe_adc_input")
    actual_adc_v = _printed_voltage(log_text, "ain_diff")

    vcc = float(case["vcc"])
    bias = float(case["field_bias_mt"])
    quiescent = float(case["quiescent_fraction"])
    sensitivity = float(case["sensitivity_v_per_mt"])
    ideal_hall_v = quiescent * vcc + sensitivity * bias
    expected_hall_v = min(max(ideal_hall_v, 0.2), vcc - 0.2)
    dc_filter_gain = complex(
        architecture.filter.transfer(
            0.0,
            source_resistance_ohm=architecture.sensor.source_resistance_ohm_assumption,
            load_resistance_ohm=architecture.adc.input_resistance_ohm,
            load_capacitance_f=architecture.adc.input_capacitance_f,
        )
    ).real
    expected_adc_v = expected_hall_v * dc_filter_gain

    op_checks = {
        "hall_behavioural_transfer_matches_declared_corner": (
            abs(actual_hall_v - expected_hall_v) <= OPERATING_POINT_TOLERANCE_V
        ),
        "afe_input_matches_loaded_passive_network": (
            abs(actual_afe_input_v - expected_adc_v) <= OPERATING_POINT_TOLERANCE_V
        ),
        "differential_pin_matches_loaded_passive_network": (
            abs(actual_adc_v - expected_adc_v) <= OPERATING_POINT_TOLERANCE_V
        ),
        "hall_output_stays_inside_modeled_output_rails": (
            0.2 < actual_hall_v < vcc - 0.2
        ),
        "adc_input_within_single_ended_positive_range": (
            -architecture.adc.single_ended_range_v
            < actual_adc_v
            < architecture.adc.single_ended_range_v
        ),
        "adc_single_ended_common_mode_within_limit": (
            abs(actual_adc_v) / 2.0 < architecture.adc.common_mode_limit_v
        ),
    }

    result: dict[str, Any] = {
        "name": case["name"],
        "parameters": case,
        "operating_point": {
            "hall_raw_v": actual_hall_v,
            "afe_adc_input_v": actual_afe_input_v,
            "ainp_minus_ainm_v": actual_adc_v,
            "expected_hall_raw_v": expected_hall_v,
            "expected_loaded_differential_pin_v": expected_adc_v,
        },
        "operating_point_checks": op_checks,
        "artifacts": {
            "netlist": str(deck_path.relative_to(output_dir)),
            "log": str(log_path.relative_to(output_dir)),
        },
    }

    if case["name"] == "nominal":
        ac = _read_wrdata(case_dir / "ac-response.tsv", 3)
        frequencies = ac[:, 0]
        actual_magnitude_db = ac[:, 1]
        # ngspice vp() emits phase in radians; convert before comparing
        # against numpy.angle(..., deg=True) and the degree-based tolerance.
        actual_phase_deg = np.rad2deg(ac[:, 2])
        if (
            frequencies.size < 100
            or np.any(np.diff(frequencies) <= 0.0)
            or frequencies[0] <= 0.0
        ):
            raise RuntimeError("Invalid frequency axis in ngspice AC response")

        # The SPICE deck stops at AINP-AINM. Compare its raw AC transfer with
        # the Hall plus external passive AFE model; the internal ADC magnitude
        # and scalar bulk delay are applied separately offline.
        predicted_passive_transfer = architecture.passive_transfer(frequencies)
        predicted_magnitude_db = 20.0 * np.log10(
            architecture.sensor.sensitivity_v_per_mt
            * np.abs(predicted_passive_transfer)
        )
        predicted_phase_deg = np.angle(predicted_passive_transfer, deg=True)
        magnitude_error_db = actual_magnitude_db - predicted_magnitude_db
        phase_error_deg = (
            actual_phase_deg - predicted_phase_deg + 180.0
        ) % 360.0 - 180.0

        magnitude_error = float(np.max(np.abs(magnitude_error_db)))
        phase_error = float(np.max(np.abs(phase_error_deg)))
        composite_transfer = architecture.transfer(frequencies)
        composite_magnitude_db = 20.0 * np.log10(
            architecture.sensor.sensitivity_v_per_mt
            * np.abs(composite_transfer)
        )
        adc_response = architecture.adc_response(frequencies)

        transient = _read_wrdata(case_dir / "transient-response.tsv", 2)
        time_s = transient[:, 0]
        transient_voltage_v = transient[:, 1]
        if np.any(np.diff(time_s) <= 0.0):
            raise RuntimeError("Transient time vector is not strictly increasing")
        adc_time_s, adc_transient_voltage_v = apply_ads9324_typical_response_offline(
            time_s,
            transient_voltage_v,
        )
        measured_amplitude_v = _fit_sine_amplitude(
            adc_time_s,
            adc_transient_voltage_v,
        )
        expected_amplitude_v = (
            architecture.sensor.sensitivity_v_per_mt
            * FIELD_RIPPLE_MT
            * abs(complex(architecture.transfer(TRANSIENT_FREQUENCY_HZ)))
        )
        amplitude_error_fraction = (
            abs(measured_amplitude_v - expected_amplitude_v)
            / expected_amplitude_v
        )

        ac_points = []
        for requested_hz in (100.0, 1_000.0, 8_000.0, 25_500.0, 48_000.0, 100_000.0):
            index = int(np.argmin(np.abs(frequencies - requested_hz)))
            ac_points.append(
                {
                    "frequency_hz": float(frequencies[index]),
                    "ngspice_differential_pin_magnitude_dbv": float(actual_magnitude_db[index]),
                    "analytical_passive_pin_magnitude_dbv": float(predicted_magnitude_db[index]),
                    "ngspice_differential_pin_phase_deg": float(actual_phase_deg[index]),
                    "analytical_passive_pin_phase_deg": float(predicted_phase_deg[index]),
                    "composite_ads9324_input_to_midi_magnitude_dbv": float(composite_magnitude_db[index]),
                    "ads9324_digitized_magnitude_db": float(20.0 * np.log10(abs(adc_response[index]))),
                }
            )

        result["ac_comparison"] = {
            "comparison_scope": "AINP-AINM Hall and external passive pin network; ADC magnitude and scalar bulk delay are modeled separately",
            "frequency_points": int(frequencies.size),
            "max_abs_magnitude_error_db": magnitude_error,
            "max_abs_phase_error_deg": phase_error,
            "comparison_points": ac_points,
        }
        result["transient_comparison"] = {
            "stimulus_frequency_hz": TRANSIENT_FREQUENCY_HZ,
            "field_ripple_peak_mt": FIELD_RIPPLE_MT,
            "measured_offline_ads9324_output_peak_v": measured_amplitude_v,
            "analytical_composite_ads9324_output_peak_v": expected_amplitude_v,
            "relative_amplitude_error_fraction": float(amplitude_error_fraction),
        }
        result["ac_artifacts"] = {
            "magnitude_phase_data": str(
                (case_dir / "ac-response.tsv").relative_to(output_dir)
            ),
            "transient_data": str(
                (case_dir / "transient-response.tsv").relative_to(output_dir)
            ),
        }
    return result


def run_hall_afe_spice_study(
    *,
    output_dir: Path | str,
    ngspice_executable: str | None = None,
    deck_path: Path | str = DEFAULT_DECK,
) -> dict[str, Any]:
    """Run nominal and both guarded ±36 mT A2 output-headroom corners."""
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
            f"ngspice version output did not contain a version identifier:\\n{version_text}"
        )

    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    template = Path(deck_path).read_text(encoding="utf-8")
    architecture = HallAFEArchitecture()

    case_results = [
        _run_case(
            case,
            output_dir=output_dir,
            ngspice_executable=executable,
            template=template,
            architecture=architecture,
        )
        for case in CASES
    ]

    ac = case_results[0]["ac_comparison"]
    transient = case_results[0]["transient_comparison"]
    all_op_checks = all(
        all(case["operating_point_checks"].values())
        for case in case_results
    )
    checks = {
        "three_operating_points_pass": all_op_checks,
        "ac_magnitude_matches_analytical_model": (
            ac["max_abs_magnitude_error_db"] <= AC_MAGNITUDE_TOLERANCE_DB
        ),
        "ac_phase_matches_analytical_model": (
            ac["max_abs_phase_error_deg"] <= AC_PHASE_TOLERANCE_DEG
        ),
        "transient_amplitude_matches_analytical_model": (
            transient["relative_amplitude_error_fraction"]
            <= TRANSIENT_AMPLITUDE_RELATIVE_TOLERANCE
        ),
    }
    report = {
        "status": "passed" if all(checks.values()) else "failed",
        "evidence_class": "ngspice_behavioural_reference_cell_and_analytical_cross_check",
        "design_status": "schematic_level_candidate_not_released",
        "simulator": {
            "name": "ngspice",
            "version_line": version_line,
        },
        "model_scope": [
            "The DRV5055A2 is a bounded ratiometric behavioural source with a first-order 20 kHz response; no vendor silicon macromodel is claimed.",
            "The 100 ohm Hall output resistance is an explicit design assumption.",
            "The two 680 ohm / 3.3 nF passive sections include the 1 Mohm / 10 pF ADS9324 input load.",
            "The SPICE deck stops at the loaded AINP-AINM pins. The TI-manually-digitized typical ±5 V magnitude curve is applied offline using the shared Stage 2 response model; its 6.2 us typical phase-delay datum is applied separately as scalar bulk delay. TI does not publish a frequency-resolved phase curve.",
            "The 1.47 kohm negative-input return is present as a single-ended source-matching path.",
            "The Hall sensor 10 us typical propagation delay is not added to this reference cell. The ADC 6.2 us typical phase-delay datum is applied separately as scalar bulk delay; TI does not publish a frequency-resolved phase curve.",
            "Sensor noise, ADC noise, quantization, reference noise, parasitics, device stability, serial framing and physical magnetic behaviour are not simulated by this deck.",
        ],
        "acceptance_tolerances": {
            "max_abs_ac_magnitude_error_db": AC_MAGNITUDE_TOLERANCE_DB,
            "max_abs_ac_phase_error_deg": AC_PHASE_TOLERANCE_DEG,
            "max_relative_transient_amplitude_error": TRANSIENT_AMPLITUDE_RELATIVE_TOLERANCE,
            "operating_point_voltage_error_v": OPERATING_POINT_TOLERANCE_V,
        },
        "cases": case_results,
        "acceptance_checks": checks,
        "limitations": [
            "This is a behavioural reference-cell cross-check against the project's linear analytical model, not a vendor DRV5055 or ADS9324 SPICE macromodel.",
            "The ±36 mT field is a synthetic design stress, not a measured field envelope for the pickup.",
            "The assumed 100 ohm Hall output resistance remains unverified and must stay explicit until characterized.",
            "The ADS9324 internal response is represented by a manually digitized typical magnitude curve plus separate scalar bulk delay, not a vendor macromodel or causal streaming implementation; no frequency-dependent phase curve is available.",
            "No PCB parasitics, coupling between channels, sensor magnetic field solution, device noise, clamp behaviour, ADC conversion nonlinearity or physical validation is represented.",
        ],
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/hall-afe-spice-reference"),
    )
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--ngspice", type=str, default=None)
    parser.add_argument("--deck", type=Path, default=DEFAULT_DECK)
    args = parser.parse_args()

    report = run_hall_afe_spice_study(
        output_dir=args.output_dir,
        ngspice_executable=args.ngspice,
        deck_path=args.deck,
    )
    report_path = args.report or (args.output_dir / "hall-afe-spice-reference-report.json")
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
