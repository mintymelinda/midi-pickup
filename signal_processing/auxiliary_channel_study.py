#!/usr/bin/env python3
"""Deterministic synthetic study for the ADS131M08 auxiliary input.

This is an idealized voltage-domain stimulus/quantization model. It is not a
model of a physical witness coil, analog mux, Hall pickup, or ADC noise floor.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

SAMPLE_RATE_HZ = 32_000
ADC_DIFFERENTIAL_FULL_SCALE_V = 1.2
ADC_BITS = 24
ADC_LSB_V = (2.0 * ADC_DIFFERENTIAL_FULL_SCALE_V) / (2**ADC_BITS)
DURATION_S = 0.5


def tone(frequency_hz: float, peak_volts: float, phase_rad: float = 0.0) -> np.ndarray:
    count = round(SAMPLE_RATE_HZ * DURATION_S)
    time_s = np.arange(count, dtype=np.float64) / SAMPLE_RATE_HZ
    return peak_volts * np.sin(2.0 * np.pi * frequency_hz * time_s + phase_rad)


def adc_quantize(signal: np.ndarray) -> tuple[np.ndarray, int]:
    """Apply ideal signed 24-bit differential quantization and clipping."""
    clipped = np.clip(signal, -ADC_DIFFERENTIAL_FULL_SCALE_V, ADC_DIFFERENTIAL_FULL_SCALE_V - ADC_LSB_V)
    clip_count = int(np.count_nonzero(clipped != signal))
    codes = np.rint(clipped / ADC_LSB_V).astype(np.int64)
    codes = np.clip(codes, -(2 ** (ADC_BITS - 1)), (2 ** (ADC_BITS - 1)) - 1)
    return codes.astype(np.float64) * ADC_LSB_V, clip_count


def rms(signal: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(signal))))


def peak_amplitude(signal: np.ndarray, frequency_hz: float) -> float:
    """Single-bin coherent amplitude estimate for the chosen test frequencies."""
    time_s = np.arange(signal.size, dtype=np.float64) / SAMPLE_RATE_HZ
    phasor = np.sum(signal * np.exp(-2j * np.pi * frequency_hz * time_s))
    return float(2.0 * abs(phasor) / signal.size)


def estimate_frequency(signal: np.ndarray) -> float:
    spectrum = np.abs(np.fft.rfft(signal * np.hanning(signal.size), n=signal.size * 8))
    frequencies = np.fft.rfftfreq(signal.size * 8, d=1.0 / SAMPLE_RATE_HZ)
    index = int(np.argmax(spectrum[1:]) + 1)
    if 0 < index < spectrum.size - 1:
        left, center, right = np.log(spectrum[index - 1:index + 2] + 1e-30)
        denominator = left - 2.0 * center + right
        offset = 0.5 * (left - right) / denominator if denominator else 0.0
    else:
        offset = 0.0
    return float((index + offset) * SAMPLE_RATE_HZ / (signal.size * 8))


def calibration_cases() -> list[dict[str, float | int | str]]:
    cases = []
    for frequency_hz in (110.0, 440.0, 1000.0, 5000.0):
        for peak_volts in (0.05, 0.25, 0.75):
            source = tone(frequency_hz, peak_volts)
            measured, clips = adc_quantize(source)
            measured_peak = peak_amplitude(measured, frequency_hz)
            cases.append({
                "name": f"cal_{int(frequency_hz)}hz_{peak_volts:.2f}vpk",
                "source_frequency_hz": frequency_hz,
                "measured_frequency_hz": estimate_frequency(measured),
                "source_peak_v": peak_volts,
                "measured_peak_v": measured_peak,
                "amplitude_error_percent": 100.0 * (measured_peak - peak_volts) / peak_volts,
                "clip_samples": clips,
                "rms_v": rms(measured),
            })
    return cases


def witness_cases() -> list[dict[str, float | int | str]]:
    count = round(SAMPLE_RATE_HZ * DURATION_S)
    time_s = np.arange(count, dtype=np.float64) / SAMPLE_RATE_HZ
    rng = np.random.default_rng(13108)
    noise = rng.normal(0.0, 0.0005, count)
    scenarios = [
        ("quiet_floor", noise.copy(), None),
        ("mains_50hz", noise + tone(50.0, 0.008), 50.0),
        ("mains_60hz", noise + tone(60.0, 0.008), 60.0),
        ("switching_interference", noise + tone(1200.0, 0.003) + tone(2400.0, 0.001), 1200.0),
        ("string_field_leakage", noise + tone(110.0, 0.010) + tone(60.0, 0.002), 110.0),
    ]
    results = []
    for name, source, dominant_hz in scenarios:
        measured, clips = adc_quantize(source)
        result: dict[str, float | int | str] = {
            "name": name,
            "rms_v": rms(measured),
            "clip_samples": clips,
        }
        if dominant_hz is not None:
            result["dominant_frequency_hz"] = estimate_frequency(measured)
            result["expected_component_hz"] = dominant_hz
            result["expected_component_peak_v"] = peak_amplitude(measured, dominant_hz)
        result["mains_50hz_peak_v"] = peak_amplitude(measured, 50.0)
        result["mains_60hz_peak_v"] = peak_amplitude(measured, 60.0)
        results.append(result)
    return results


def build_report() -> dict:
    return {
        "evidence_class": "synthetic_test",
        "sample_rate_hz": SAMPLE_RATE_HZ,
        "adc_model": {
            "type": "ideal_signed_quantizer",
            "bits": ADC_BITS,
            "differential_full_scale_v": ADC_DIFFERENTIAL_FULL_SCALE_V,
            "lsb_v": ADC_LSB_V,
            "noise_model": "none for calibration; deterministic 0.5 mV RMS source noise for witness scenarios",
        },
        "calibration_cases": calibration_cases(),
        "witness_cases": witness_cases(),
        "limitations": [
            "No physical witness-coil inductance, resistance, core, sensitivity, orientation, or guitar coupling is modeled.",
            "No analog mux, input RC, ESD protection, ADC modulator, sinc3 filter, or real ADC noise is modeled.",
            "The differential full-scale value is a study assumption based on the existing gain-1 internal-reference design and must be confirmed for channel 8.",
            "These scenarios validate software reporting and test determinism, not hardware performance or calibration accuracy.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, default=Path("artifacts/auxiliary-channel-study.json"))
    args = parser.parse_args()
    report = build_report()
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "calibration_cases": len(report["calibration_cases"]),
        "witness_cases": len(report["witness_cases"]),
        "report": str(args.report),
        "evidence_class": report["evidence_class"],
    }, indent=2))


if __name__ == "__main__":
    main()
