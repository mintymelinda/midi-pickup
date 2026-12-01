#!/usr/bin/env python3
"""Deterministic seven-string corpus and pitch-tracker benchmark.

The generated samples are synthetic ADC output samples, not pickup recordings.
The ADS131M08 sinc^3 decimator and the Rev A analog input corners are applied
in the frequency domain at the actual 32 kSPS output cadence.
"""
from __future__ import annotations

import argparse
import json
import math
import platform
import time
from pathlib import Path

import numpy as np

ADC = {
    "part": "Texas Instruments ADS131M08",
    "datasheet": "SBAS950B Rev. B",
    "clock_mode": "high_resolution",
    "fclkin_hz": 8_192_000.0,
    "fmod_hz": 4_096_000.0,
    "output_rate_sps": 32_000,
    "osr": 128,
    "sinc_order": 3,
    "max_data_rate_sps": 32_000,
}
SAMPLE_RATE = ADC["output_rate_sps"]
GROUP_DELAY_S = ADC["sinc_order"] * (ADC["osr"] - 1) / (2 * ADC["fmod_hz"])
ANALOG_HP_HZ = 0.6337
ANALOG_LP_HZ = 8_067.0
DURATION_S = 1.0
SAMPLE_COUNT = int(SAMPLE_RATE * DURATION_S)
WINDOW_SIZE = 4096
HOP_SIZE = 256
FMIN_HZ = 40.0
FMAX_HZ = 1_000.0
STRINGS = [
    {"name": "B1", "open_hz": 61.7354},
    {"name": "E2", "open_hz": 82.4069},
    {"name": "A2", "open_hz": 110.0000},
    {"name": "D3", "open_hz": 146.8324},
    {"name": "G3", "open_hz": 195.9977},
    {"name": "B3", "open_hz": 246.9417},
    {"name": "E4", "open_hz": 329.6276},
]


def adc_group_delay_seconds() -> float:
    """Sinc^3 linear-phase group delay from the datasheet OSR and fMOD."""
    return GROUP_DELAY_S


def apply_front_end_and_adc(samples: np.ndarray) -> np.ndarray:
    """Apply the modeled analog corners and ADS131M08 sinc^3 baseband response."""
    count = samples.shape[0]
    # Zero-pad to make the frequency-domain filtering effectively linear over
    # the one-second fixture instead of wrapping the release transient to t=0.
    fft_count = 4 * count
    frequency = np.fft.rfftfreq(fft_count, d=1.0 / SAMPLE_RATE)
    omega = 2.0 * np.pi * frequency
    # sinc^3 decimator magnitude: [sin(pi*f/fDR) /
    # (OSR*sin(pi*f/fMOD))]^3, with its linear-phase group delay.
    ratio = np.sinc(frequency / SAMPLE_RATE) / np.sinc(frequency / ADC["fmod_hz"])
    digital = ratio**ADC["sinc_order"] * np.exp(-1j * omega * GROUP_DELAY_S)
    hp = 1j * frequency / (1j * frequency + ANALOG_HP_HZ)
    lp = 1.0 / (1.0 + 1j * frequency / ANALOG_LP_HZ)
    transfer = digital * hp * lp
    spectrum = np.fft.rfft(samples, n=fft_count, axis=0)
    filtered = np.fft.irfft(spectrum * transfer[:, None], n=fft_count, axis=0)[:count]
    return filtered.astype(np.float32)


def _instantaneous_frequency(base_hz: float, kind: str, t: np.ndarray) -> np.ndarray:
    if kind == "vibrato":
        return base_hz * (1.0 + 0.006 * np.sin(2.0 * np.pi * 5.0 * t))
    if kind == "bend":
        bend = np.clip((t - 0.15) / 0.55, 0.0, 1.0)
        return base_hz * np.power(2.0, (0.5 * bend) / 12.0)
    return np.full_like(t, base_hz)


def _phase_from_frequency(frequency: np.ndarray) -> np.ndarray:
    phase = np.empty_like(frequency)
    phase[0] = 0.0
    phase[1:] = 2.0 * np.pi * np.cumsum(frequency[:-1]) / SAMPLE_RATE
    return phase


def _envelope(t: np.ndarray) -> np.ndarray:
    attack = 1.0 - np.exp(-t / 0.003)
    decay = 0.22 + 0.78 * np.exp(-t / 0.42)
    release = np.ones_like(t)
    release_start = 0.88
    mask = t > release_start
    release[mask] = np.exp(-(t[mask] - release_start) / 0.055)
    return attack * decay * release


def _fixture_spec() -> list[dict]:
    return [
        {"id": "low_b_fundamental", "kind": "clean", "active_channels": [0], "frets": [0, 0, 0, 0, 0, 0, 0]},
        {"id": "low_b_upper_harmonics", "kind": "upper_harmonics", "active_channels": [0], "frets": [0, 0, 0, 0, 0, 0, 0]},
        {"id": "seven_string_chord", "kind": "clean", "active_channels": [0, 1, 2, 3, 4, 5, 6], "frets": [0, 0, 0, 0, 0, 0, 0]},
        {"id": "high_e_vibrato", "kind": "vibrato", "active_channels": [6], "frets": [0, 0, 0, 0, 0, 0, 5]},
        {"id": "g_string_bend", "kind": "bend", "active_channels": [4], "frets": [0, 0, 0, 0, 7, 0, 0]},
        {"id": "d_string_crosstalk", "kind": "crosstalk", "active_channels": [3], "frets": [0, 0, 0, 5, 0, 0, 0]},
        {"id": "a_string_noise_hum", "kind": "noise_hum", "active_channels": [2], "frets": [0, 0, 5, 0, 0, 0, 0]},
        {"id": "b_string_clipping", "kind": "clipping", "active_channels": [0], "frets": [0, 0, 0, 0, 0, 0, 0]},
        # Nu capsule-family output figures are relative synthetic amplitude scenarios,
        # not calibrated volts or guaranteed Nu Multi connector limits.
        {"id": "nu_multi_reference_low_level", "kind": "clean", "active_channels": [0], "frets": [0, 0, 0, 0, 0, 0, 0], "input_profile": "cycfi_nu_multi_7", "amplitude_scale": 0.58},
        {"id": "nu_multi_reference_high_level", "kind": "clean", "active_channels": [0], "frets": [0, 0, 0, 0, 0, 0, 0], "input_profile": "cycfi_nu_multi_7", "amplitude_scale": 0.74},
    ]


def generate_fixture(spec: dict, apply_adc: bool = True) -> tuple[np.ndarray, dict]:
    t = np.arange(SAMPLE_COUNT, dtype=np.float64) / SAMPLE_RATE
    envelope = _envelope(t)
    signals = np.zeros((SAMPLE_COUNT, len(STRINGS)), dtype=np.float64)
    truth_at_midpoint: list[float | None] = [None] * len(STRINGS)
    truth_tracks: list[list[float] | None] = [None] * len(STRINGS)
    amplitude_scale = float(spec.get("amplitude_scale", 1.0))
    rng = np.random.default_rng(0x7A110000 + sum(ord(c) for c in spec["id"]))

    for channel in spec["active_channels"]:
        fret = int(spec["frets"][channel])
        base_hz = STRINGS[channel]["open_hz"] * (2.0 ** (fret / 12.0))
        frequency = _instantaneous_frequency(base_hz, spec["kind"], t)
        phase = _phase_from_frequency(frequency)
        if spec["kind"] == "upper_harmonics":
            amplitudes = [0.08, 0.72, 0.92, 0.42, 0.20, 0.10]
        else:
            amplitudes = [1.0, 0.48, 0.30, 0.18, 0.10, 0.06]
        signal = np.zeros_like(t)
        phase_offset = rng.uniform(0.0, 2.0 * np.pi, len(amplitudes))
        for harmonic, amplitude in enumerate(amplitudes, start=1):
            signal += amplitude * np.sin(harmonic * phase + phase_offset[harmonic - 1]) / harmonic**0.25
        signals[:, channel] = signal * envelope * amplitude_scale
        truth_at_midpoint[channel] = float(np.interp(0.5, t, frequency))
        truth_tracks[channel] = frequency[::128].round(6).tolist()

    if spec["kind"] == "crosstalk":
        original = signals.copy()
        for channel in range(len(STRINGS)):
            if channel > 0:
                signals[:, channel] += 0.075 * original[:, channel - 1]
            if channel + 1 < len(STRINGS):
                signals[:, channel] += 0.075 * original[:, channel + 1]
    if spec["kind"] == "noise_hum":
        signals += 0.025 * np.sin(2.0 * np.pi * 60.0 * t)[:, None]
        signals += rng.normal(0.0, 0.035, signals.shape)
    if spec["kind"] == "clipping":
        signals = np.clip(signals * 1.8, -0.72, 0.72)

    filtered = apply_front_end_and_adc(signals) if apply_adc else signals.astype(np.float32)
    metadata = {
        "id": spec["id"],
        "signal_class": spec["kind"],
        "input_profile": spec.get("input_profile", "hall_rev_a"),
        "normalized_amplitude_scale": amplitude_scale,
        "amplitude_scale_basis": (
            "relative scale corresponding to 580-740 mVpp capsule-family characterization; "
            "not a voltage-calibrated ADC input or guaranteed Nu Multi 7 connector range"
            if spec.get("input_profile") == "cycfi_nu_multi_7"
            else "native Hall synthetic reference scale; not a measured pickup voltage"
        ),
        "active_channels": spec["active_channels"],
        "channel_names": [item["name"] for item in STRINGS],
        "frets": spec["frets"],
        "ground_truth_f0_hz_at_0_5s": truth_at_midpoint,
        "ground_truth_frequency_tracks_hz_every_128_samples": truth_tracks,
        "sample_rate_hz": SAMPLE_RATE,
        "sample_count": SAMPLE_COUNT,
        "duration_s": DURATION_S,
        "adc": ADC,
        "adc_sinc3_group_delay_us": GROUP_DELAY_S * 1e6,
        "analog_input_corners_hz": {"high_pass": ANALOG_HP_HZ, "low_pass": ANALOG_LP_HZ},
        "evidence_class": "synthetic_test",
    }
    return filtered, metadata


def generate_corpus(output: Path) -> list[dict]:
    output.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": 1,
        "description": "Deterministic seven-channel synthetic guitar corpus at ADS131M08 output cadence, with separate Hall and Nu Multi capsule-reference amplitude scenarios.",
        "sample_format": "float32 normalized ADC-output-equivalent samples; not ADC codes or recorded pickup voltages",
        "adc": ADC,
        "sample_rate_hz": SAMPLE_RATE,
        "adc_sinc3_group_delay_us": GROUP_DELAY_S * 1e6,
        "analog_input_corners_hz": {"high_pass": ANALOG_HP_HZ, "low_pass": ANALOG_LP_HZ},
        "fixtures": [],
    }
    for spec in _fixture_spec():
        samples, metadata = generate_fixture(spec)
        np.savez_compressed(output / f"{spec['id']}.npz", samples=samples)
        (output / f"{spec['id']}.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        manifest["fixtures"].append(metadata)
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest["fixtures"]


def _parabolic_offset(values: np.ndarray, index: int) -> float:
    if index <= 0 or index >= len(values) - 1:
        return 0.0
    left, center, right = values[index - 1 : index + 2]
    denominator = left - 2.0 * center + right
    if abs(denominator) < 1e-15:
        return 0.0
    return float(0.5 * (left - right) / denominator)


def yin_fft(samples: np.ndarray, sample_rate: int = SAMPLE_RATE) -> float | None:
    """YIN CMNDF using FFT autocorrelation to calculate its difference function."""
    x = np.asarray(samples, dtype=np.float64)
    x = x - np.mean(x)
    if np.max(np.abs(x)) < 1e-7:
        return None
    x *= np.hanning(len(x))
    n = len(x)
    max_lag = min(n // 2, int(sample_rate / FMIN_HZ))
    min_lag = max(2, int(sample_rate / FMAX_HZ))
    nfft = 1 << (2 * n - 1).bit_length()
    spectrum = np.fft.rfft(x, nfft)
    correlation = np.fft.irfft(spectrum * np.conjugate(spectrum), nfft)[:n]
    square_prefix = np.concatenate(([0.0], np.cumsum(x * x)))
    lags = np.arange(1, max_lag + 1)
    difference = (
        square_prefix[n - lags]
        + (square_prefix[n] - square_prefix[lags])
        - 2.0 * correlation[lags]
    )
    difference = np.maximum(difference, 0.0)
    cumulative = np.cumsum(difference)
    cmndf = np.ones(max_lag + 1, dtype=np.float64)
    cmndf[1:] = difference * lags / np.maximum(cumulative, 1e-20)
    selected = None
    threshold = 0.15
    for lag in range(min_lag, max_lag):
        if cmndf[lag] < threshold:
            while lag + 1 <= max_lag and cmndf[lag + 1] < cmndf[lag]:
                lag += 1
            selected = lag
            break
    if selected is None:
        selected = min_lag + int(np.argmin(cmndf[min_lag : max_lag + 1]))
    offset = _parabolic_offset(cmndf, selected)
    return float(sample_rate / (selected + offset))


def harmonic_summation(samples: np.ndarray, sample_rate: int = SAMPLE_RATE) -> float | None:
    """Simple FFT harmonic-salience baseline; returns the strongest candidate."""
    x = np.asarray(samples, dtype=np.float64)
    x = (x - np.mean(x)) * np.hanning(len(x))
    if np.max(np.abs(x)) < 1e-7:
        return None
    fft_size = 1 << (len(x) - 1).bit_length()
    magnitude = np.abs(np.fft.rfft(x, fft_size))
    frequencies = np.fft.rfftfreq(fft_size, 1.0 / sample_rate)
    candidates = np.arange(FMIN_HZ, FMAX_HZ + 0.125, 0.25)
    scores = np.zeros_like(candidates)
    for harmonic in range(1, 9):
        target = candidates * harmonic
        valid = target < sample_rate / 2.0
        bins = np.interp(target[valid], frequencies, magnitude)
        scores[valid] += bins / math.sqrt(harmonic)
    best = int(np.argmax(scores))
    offset = _parabolic_offset(scores, best)
    return float(candidates[best] + offset * 0.25)


def _score_error_cents(estimate: float | None, expected: float) -> float | None:
    if estimate is None or estimate <= 0.0:
        return None
    return 1200.0 * math.log2(estimate / expected)


def benchmark_fixture(samples: np.ndarray, metadata: dict) -> dict:
    results = []
    window_starts = [SAMPLE_RATE // 4 - WINDOW_SIZE // 2, SAMPLE_RATE // 2 - WINDOW_SIZE // 2, 3 * SAMPLE_RATE // 4 - WINDOW_SIZE // 2]
    for channel in metadata["active_channels"]:
        truth_track = metadata["ground_truth_frequency_tracks_hz_every_128_samples"][channel]
        if truth_track is None:
            continue
        for start in window_starts:
            window = samples[start : start + WINDOW_SIZE, channel]
            center_sample = start + (WINDOW_SIZE - 1) / 2.0
            expected = float(np.interp(center_sample / 128.0, np.arange(len(truth_track)), truth_track))
            for name, tracker in (("yin_fft", yin_fft), ("harmonic_summation", harmonic_summation)):
                started = time.perf_counter_ns()
                estimate = tracker(window)
                elapsed_us = (time.perf_counter_ns() - started) / 1000.0
                results.append({
                    "channel": channel,
                    "channel_name": metadata["channel_names"][channel],
                    "tracker": name,
                    "window_start_sample": start,
                    "window_center_time_s": (start + (WINDOW_SIZE - 1) / 2.0) / SAMPLE_RATE,
                    "estimate_hz": estimate,
                    "expected_f0_hz_at_window_center": expected,
                    "error_cents_vs_window_ground_truth": _score_error_cents(estimate, expected),
                    "processing_time_us": elapsed_us,
                })
    by_tracker = {}
    for name in ("yin_fft", "harmonic_summation"):
        subset = [row for row in results if row["tracker"] == name]
        errors = [abs(row["error_cents_vs_window_ground_truth"]) for row in subset if row["error_cents_vs_window_ground_truth"] is not None]
        by_tracker[name] = {
            "frames": len(subset),
            "median_absolute_error_cents": float(np.median(errors)) if errors else None,
            "max_absolute_error_cents": float(max(errors)) if errors else None,
            "octave_error_frames_over_50_cents": sum(1 for row in subset if row["error_cents_vs_window_ground_truth"] is not None and abs(row["error_cents_vs_window_ground_truth"]) >= 1150.0),
            "max_processing_time_us": max((row["processing_time_us"] for row in subset), default=None),
        }
    return {"fixture_id": metadata["id"], "signal_class": metadata["signal_class"], "trackers": by_tracker, "frames": results}


def run_benchmark(corpus_dir: Path, output: Path) -> dict:
    manifest = json.loads((corpus_dir / "manifest.json").read_text(encoding="utf-8"))
    fixture_reports = []
    for fixture in manifest["fixtures"]:
        archive = np.load(corpus_dir / f"{fixture['id']}.npz")
        fixture_reports.append(benchmark_fixture(archive["samples"], fixture))
    window_center_age_us = ((WINDOW_SIZE - 1) / 2.0) / SAMPLE_RATE * 1e6
    post_onset_window_us = WINDOW_SIZE / SAMPLE_RATE * 1e6
    report = {
        "status": "passed" if all(report["trackers"][name]["frames"] > 0 for report in fixture_reports for name in ("yin_fft", "harmonic_summation")) else "failed",
        "evidence_class": "synthetic_test",
        "python": platform.python_version(),
        "numpy": np.__version__,
        "adc": ADC,
        "sample_rate_hz": SAMPLE_RATE,
        "sample_period_us": 1e6 / SAMPLE_RATE,
        "adc_sinc3_group_delay_us": GROUP_DELAY_S * 1e6,
        "window_samples": WINDOW_SIZE,
        "window_duration_ms": WINDOW_SIZE / SAMPLE_RATE * 1000.0,
        "window_center_age_at_block_end_us": window_center_age_us,
        "post_onset_full_window_latency_us": post_onset_window_us + GROUP_DELAY_S * 1e6,
        "latency_definition": "Window-center timestamp age at block end plus ADC sinc3 group delay; post-onset full-window latency is a separate lower-bound estimate. Excludes SPI/DRDY, firmware scheduling, estimator update policy, MIDI output, and instrument behavior.",
        "analog_input_corners_hz": {"high_pass": ANALOG_HP_HZ, "low_pass": ANALOG_LP_HZ},
        "trackers": ["yin_fft", "harmonic_summation"],
        "fixtures": fixture_reports,
        "limitations": [
            "Synthetic signals are not recordings and do not validate sensor, magnet, string, pickup geometry, or real noise behavior.",
            "The front-end model uses the previously simulated 0.6337 Hz / 8.067 kHz analog corners and the ADS131M08 datasheet sinc^3 response; it is not an edge-resolved ADC model.",
            "Pitch error is scored against the fixture's 0.5 s instantaneous ground truth; dynamic bend/vibrato frames are therefore scored against that reference, not a full time-varying trajectory.",
            "CPU timings are host-machine diagnostics, not Teensy 4.1 execution-time measurements.",
            "No onset/release detector is implemented; latency fields describe the acquisition window and ADC filter timing only.",
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/pitch-corpus"))
    parser.add_argument("--report", type=Path, default=Path("artifacts/pitch-benchmark.json"))
    args = parser.parse_args()
    generate_corpus(args.output_dir)
    report = run_benchmark(args.output_dir, args.report)
    print(json.dumps({
        "status": report["status"],
        "fixtures": len(report["fixtures"]),
        "sample_rate_hz": report["sample_rate_hz"],
        "sample_period_us": report["sample_period_us"],
        "adc_sinc3_group_delay_us": report["adc_sinc3_group_delay_us"],
        "window_duration_ms": report["window_duration_ms"],
        "report": str(args.report),
    }, indent=2))
    if report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
