#!/usr/bin/env python3
"""Generate a deterministic synthetic circuit/string-model characterization."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from synthetic_model import (
    ADCModel,
    AnalogFrontEndModel,
    HarmonicMode,
    StringOscillator,
    adjacent_sensor_mixing_matrix,
    simulate_capture,
)

OPEN_STRING_FREQUENCIES_HZ = (61.735, 82.407, 110.0, 146.832, 195.998, 246.942, 329.628)


def run_study(output: Path) -> dict:
    oscillators = [
        StringOscillator(
            frequency_hz=frequency,
            phase_rad=0.17 * index,
            modes=(
                HarmonicMode(1, 0.55, 0.0, 0.35),
                HarmonicMode(2, 0.90, 0.15, 0.55),
                HarmonicMode(3, 0.42, -0.22, 0.85),
                HarmonicMode(4, 0.18, 0.31, 1.2),
            ),
        )
        for index, frequency in enumerate(OPEN_STRING_FREQUENCIES_HZ)
    ]
    # Legacy study corners are intentionally labelled illustrative in the report.
    front_end = AnalogFrontEndModel(highpass_hz=0.64, lowpass_hz=7_960.0, gain=1.0)
    adc = ADCModel(full_scale_v=1.2, resolution_bits=24)
    capture = simulate_capture(
        oscillators,
        sample_rate_hz=32_000,
        sample_count=4_096,
        front_end=front_end,
        adc=adc,
        adjacent_coupling=0.075,
        ambient_field_mt=0.015,
        input_noise_rms_v=2e-6,
        random_seed=20261201,
    )
    mixing = adjacent_sensor_mixing_matrix(0.075)
    quantization_error = capture.adc_voltage_v - capture.conditioned_voltage_v
    unclipped_error = quantization_error[~capture.adc_clipped]
    report = {
        "status": "completed",
        "evidence_class": "synthetic_model_only",
        "model_version": 1,
        "sample_rate_hz": 32_000,
        "sample_count": 4_096,
        "open_string_frequencies_hz_low_b_to_high_e": list(OPEN_STRING_FREQUENCIES_HZ),
        "oscillator": {
            "mode_count_per_string": 4,
            "state_variables": ["phase", "fundamental_frequency", "frequency_rate", "harmonic_amplitude", "harmonic_phase", "modal_decay"],
            "note": "The generator is a known-truth signal model; it is not yet a string-state estimator or a MIDI detector.",
        },
        "sensor_array": {
            "physical_sensor_count": 9,
            "string_sensor_count": 7,
            "outer_reference_sensor_count": 2,
            "matrix_shape": list(mixing.shape),
            "adjacent_coupling_assumption": 0.075,
            "adjacent_coupling_status": "synthetic stress parameter; not measured",
        },
        "hall_sensor_model": {
            "supply_v": 3.3,
            "sensitivity_v_per_mt": 0.030,
            "linear_field_limit_mt": 44.0,
            "in_range_fraction": float(np.mean(capture.hall_in_linear_range)),
        },
        "analog_front_end_model": {
            "highpass_corner_hz": front_end.highpass_hz,
            "lowpass_corner_hz": front_end.lowpass_hz,
            "gain": front_end.gain,
            "model": "cascaded first-order high-pass and low-pass approximations",
        },
        "adc_model": {
            "resolution_bits": adc.resolution_bits,
            "differential_full_scale_v": adc.full_scale_v,
            "clipped_sample_count": int(np.count_nonzero(capture.adc_clipped)),
            "unclipped_quantization_error_rms_v": float(np.sqrt(np.mean(unclipped_error**2))) if unclipped_error.size else None,
            "unclipped_quantization_error_peak_v": float(np.max(np.abs(unclipped_error))) if unclipped_error.size else None,
        },
        "limitations": [
            "No magnetic finite-element model or measured Hall transfer curve is included.",
            "Adjacent-channel coupling is a configurable synthetic stress parameter, not a measured property.",
            "The analog front end is represented by first-order transfer-function corners, not component-level SPICE.",
            "ADC quantization is ideal; noise, reference, modulator, decimation, group delay and startup settling are not fully modeled here.",
            "No pitch estimator, note-event classifier, MIDI generation, physical pickup recording, or Teensy execution timing is included.",
            "The 0.64 Hz / 7.96 kHz corners and ±1.2 V range are illustrative legacy study values only, not active component or schematic selections.",
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, default=Path("artifacts/oscillator-model-study.json"))
    args = parser.parse_args()
    report = run_study(args.report)
    print(json.dumps({
        "status": report["status"],
        "evidence_class": report["evidence_class"],
        "clipped_sample_count": report["adc_model"]["clipped_sample_count"],
        "hall_in_range_fraction": report["hall_sensor_model"]["in_range_fraction"],
        "report": str(args.report),
    }, indent=2))


if __name__ == "__main__":
    main()
