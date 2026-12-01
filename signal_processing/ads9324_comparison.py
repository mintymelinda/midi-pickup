#!/usr/bin/env python3
"""Paired ADS131M08 / ADS9324 seven-string synthetic signal-path benchmark.

The common source fixtures are generated at 32 kS/s, then linearly interpolated
to 1 MS/s for the ADS9324 candidate. This preserves the existing corpus' source
bandwidth (it does not invent >16 kHz source content). ADS131M08 uses the
project's existing Rev A + sinc^3 response model. ADS9324 uses the same Rev A
HP/LP corners, a first-order 25.5 kHz internal LPF approximation, and 32-sample
non-overlapping block averaging. Converter noise is added as independent
output-referred Gaussian noise using the current datasheet-bounded estimates.

This is a comparative synthetic model, not a device macromodel or measurement.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from pitch_benchmark import (
    SAMPLE_RATE as SOURCE_RATE,
    STRINGS,
    WINDOW_SIZE as ADS131_WINDOW,
    generate_fixture,
    generate_corpus,
    yin_fft,
    harmonic_summation,
    _score_error_cents,
)
from temporal_benchmark import (
    sequence_specs,
    generate_sequence,
    ENERGY_THRESHOLD,
    ONSET_CONFIRM_FRAMES,
    RELEASE_CONFIRM_FRAMES,
)

ADS9324_INPUT_RATE = 1_000_000
ADS9324_OSR = 32
ADS9324_RATE = ADS9324_INPUT_RATE // ADS9324_OSR
ADS9324_WINDOW = 4_000  # 128 ms, matching the existing stable-pitch window
ADS131_TEMPORAL_WINDOW = 2_048  # 64 ms causal activity/pitch window
ADS9324_TEMPORAL_WINDOW = 2_000  # 64 ms at 31.25 kS/s
ADS131_RATE = 32_000
ADS131_DELAY_S = 3 * (128 - 1) / (2 * 4_096_000)
ADS9324_DELAY_S = (ADS9324_OSR - 1) / (2 * ADS9324_INPUT_RATE)
ADS131_NOISE_VRMS = 21.31e-6
ADS9324_NOISE_VRMS = 24.82e-6  # ideal OSR32 white-noise estimate, not guaranteed
SIGNAL_PEAK_VOLTS = 1.2
ADS131_NOISE_NORM = ADS131_NOISE_VRMS / SIGNAL_PEAK_VOLTS
ADS9324_NOISE_NORM = ADS9324_NOISE_VRMS / SIGNAL_PEAK_VOLTS
HOP_MS = 8.0


def ads9324_path(raw: np.ndarray, seed: int) -> np.ndarray:
    """Equivalent sampled response of 1 MSPS / 32 block averaging.

    The shared source is band-limited to the existing 32 kS/s corpus. Applying
    the exact boxcar magnitude/linear phase in the frequency domain avoids
    pretending that interpolation creates new 1 MSPS source information.
    The output is then resampled to the candidate's exact 31.25 kS/s cadence.
    """
    count = len(raw)
    fft_count = 4 * count
    frequency = np.fft.rfftfreq(fft_count, d=1.0 / SOURCE_RATE)
    omega = 2.0 * np.pi * frequency
    hp = 1j * frequency / (1j * frequency + 0.6337)
    external_lp = 1.0 / (1.0 + 1j * frequency / 8067.0)
    internal_lp = 1.0 / (1.0 + 1j * frequency / 25_500.0)
    boxcar = np.sinc(ADS9324_OSR * frequency / ADS9324_INPUT_RATE) / np.sinc(
        frequency / ADS9324_INPUT_RATE
    )
    delay = np.exp(-1j * omega * ADS9324_DELAY_S)
    transfer = hp * external_lp * internal_lp * boxcar * delay
    spectrum = np.fft.rfft(raw, n=fft_count, axis=0)
    filtered = np.fft.irfft(spectrum * transfer[:, None], n=fft_count, axis=0)[:count]
    output_count = int(round(count * ADS9324_RATE / SOURCE_RATE))
    old_t = np.arange(count, dtype=np.float64) / SOURCE_RATE
    new_t = np.arange(output_count, dtype=np.float64) / ADS9324_RATE
    sampled = np.empty((output_count, raw.shape[1]), dtype=np.float64)
    for channel in range(raw.shape[1]):
        sampled[:, channel] = np.interp(new_t, old_t, filtered[:, channel])
    rng = np.random.default_rng(seed)
    sampled += rng.normal(0.0, ADS9324_NOISE_NORM, sampled.shape)
    return sampled.astype(np.float32)

def ads131_path(raw: np.ndarray, seed: int) -> np.ndarray:
    """Existing Rev A + ADS131M08 sinc^3 path, with datasheet noise estimate."""
    from pitch_benchmark import apply_front_end_and_adc
    filtered = apply_front_end_and_adc(raw)
    rng = np.random.default_rng(seed)
    filtered = filtered.astype(np.float64)
    filtered += rng.normal(0.0, ADS131_NOISE_NORM, filtered.shape)
    return filtered.astype(np.float32)


def _paths(raw: np.ndarray, seed: int) -> dict:
    return {
        "ADS131M08": {
            "samples": ads131_path(raw, seed),
            "rate": ADS131_RATE,
            "delay": ADS131_DELAY_S,
            "window": ADS131_WINDOW,
            "temporal_window": ADS131_TEMPORAL_WINDOW,
            "hop": 256,
        },
        "ADS9324": {
            "samples": ads9324_path(raw, seed + 1),
            "rate": ADS9324_RATE,
            "delay": ADS9324_DELAY_S,
            "window": ADS9324_WINDOW,
            "temporal_window": ADS9324_TEMPORAL_WINDOW,
            "hop": 250,
        },
    }


def _pitch_report(samples: np.ndarray, metadata: dict, rate: int, window: int) -> dict:
    rows = []
    starts = [rate // 4 - window // 2, rate // 2 - window // 2, 3 * rate // 4 - window // 2]
    for channel in metadata["active_channels"]:
        track = metadata["ground_truth_frequency_tracks_hz_every_128_samples"][channel]
        if track is None:
            continue
        for start in starts:
            frame = samples[start:start + window, channel]
            center_time = (start + (window - 1) / 2.0) / rate
            expected = float(np.interp(center_time * SOURCE_RATE / 128.0,
                                       np.arange(len(track)), track))
            for name, tracker in (("yin_fft", yin_fft), ("harmonic_summation", harmonic_summation)):
                estimate = tracker(frame, sample_rate=rate)
                error = _score_error_cents(estimate, expected)
                rows.append({"channel": channel, "tracker": name, "time_s": center_time,
                             "estimate_hz": estimate, "expected_hz": expected,
                             "error_cents": error})
    summary = {}
    for name in ("yin_fft", "harmonic_summation"):
        errors = [abs(r["error_cents"]) for r in rows
                  if r["tracker"] == name and r["error_cents"] is not None]
        summary[name] = {
            "frames": len(errors),
            "median_absolute_error_cents": float(np.median(errors)) if errors else None,
            "p95_absolute_error_cents": float(np.percentile(errors, 95)) if errors else None,
            "max_absolute_error_cents": float(max(errors)) if errors else None,
            "octave_error_frames": sum(v >= 1150.0 for v in errors),
        }
    return {"summary": summary, "frames": rows}


def _truth_at(events: list[dict], t: float) -> dict | None:
    return next((e for e in events if e["start_s"] <= t < e["end_s"]), None)


def _temporal_report(samples: np.ndarray, metadata: dict, rate: int,
                     delay: float, window: int, hop: int) -> dict:
    channels = []
    for channel in range(7):
        events = metadata["events_by_channel"][channel]
        active = False
        above = below = 0
        frames = []
        for end in range(hop, len(samples) + 1, hop):
            start = end - window
            frame = np.zeros(window, dtype=np.float32)
            src = max(0, start)
            if src < end:
                frame[src - start:] = samples[src:end, channel]
            rms = float(np.sqrt(np.mean(np.square(frame[-hop:].astype(np.float64)))))
            if rms >= ENERGY_THRESHOLD:
                above += 1
                below = 0
                if not active and above >= ONSET_CONFIRM_FRAMES:
                    active = True
            else:
                below += 1
                above = 0
                if active and below >= RELEASE_CONFIRM_FRAMES:
                    active = False
            center_time = ((end - (window + 1) / 2.0) / rate) - delay
            available = end / rate + delay
            truth_pitch = _truth_at(events, center_time)
            truth_activity = _truth_at(events, available)
            trackers = {}
            if active and truth_pitch:
                for name, tracker in (("yin_fft", yin_fft), ("harmonic_summation", harmonic_summation)):
                    estimate = tracker(frame, sample_rate=rate)
                    trackers[name] = {
                        "estimate_hz": estimate,
                        "error_cents": _score_error_cents(estimate, truth_pitch["f0_hz"]),
                    }
            frames.append({"available_time_s": available, "active": active,
                           "expected_active": truth_activity is not None,
                           "pitch_truth": truth_pitch is not None, "trackers": trackers})
        scored = [f for f in frames if f["expected_active"]]
        false = [f for f in frames if not f["expected_active"]]
        onset_delays, release_delays = [], []
        for event in events:
            detected_onset = next((f for f in frames if f["active"] and
                                   f["available_time_s"] >= event["start_s"]), None)
            detected_release = next((f for f in frames if not f["active"] and
                                     f["available_time_s"] >= event["end_s"]), None)
            if detected_onset:
                onset_delays.append((detected_onset["available_time_s"] - event["start_s"]) * 1000)
            if detected_release:
                release_delays.append((detected_release["available_time_s"] - event["end_s"]) * 1000)
        pitch = {}
        for name in ("yin_fft", "harmonic_summation"):
            errors = [abs(f["trackers"][name]["error_cents"]) for f in frames
                      if name in f["trackers"] and f["trackers"][name]["error_cents"] is not None]
            pitch[name] = {"frames": len(errors),
                           "median_absolute_error_cents": float(np.median(errors)) if errors else None,
                           "p95_absolute_error_cents": float(np.percentile(errors, 95)) if errors else None}
        expected_count = len(scored)
        channels.append({
            "channel": channel, "name": STRINGS[channel]["name"], "events": events,
            "missed_active_frame_rate": (sum(not f["active"] for f in scored) / expected_count
                                         if expected_count else None),
            "false_active_frame_rate": (sum(f["active"] for f in false) / len(false) if false else None),
            "median_onset_delay_ms": float(np.median(onset_delays)) if onset_delays else None,
            "median_release_delay_ms": float(np.median(release_delays)) if release_delays else None,
            "pitch": pitch,
        })
    return {"channels": channels}


def run(output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    results = {"schema_version": 1, "evidence_class": "synthetic_comparative_model",
               "source_rate_hz": SOURCE_RATE, "paths": {}, "fixtures": [], "temporal": [],
               "model": {
                   "ADS131M08": {"rate_hz": ADS131_RATE, "group_delay_us": ADS131_DELAY_S * 1e6,
                                 "noise_vrms": ADS131_NOISE_VRMS, "filter": "existing Rev A + sinc^3 OSR128"},
                   "ADS9324": {"input_rate_hz": ADS9324_INPUT_RATE, "OSR": ADS9324_OSR,
                               "rate_hz": ADS9324_RATE, "group_delay_us": ADS9324_DELAY_S * 1e6,
                               "noise_vrms": ADS9324_NOISE_VRMS, "filter": "Rev A HP/LP + first-order 25.5 kHz LPF + OSR32 boxcar",
                               "noise_assumption": "ideal independent-white-noise OSR32 estimate; not guaranteed"},
               }}
    pitch_specs = [
        {"id": "low_b_fundamental", "kind": "clean", "active_channels": [0], "frets": [0]*7},
        {"id": "low_b_upper_harmonics", "kind": "upper_harmonics", "active_channels": [0], "frets": [0]*7},
        {"id": "seven_string_chord", "kind": "clean", "active_channels": list(range(7)), "frets": [0]*7},
        {"id": "high_e_vibrato", "kind": "vibrato", "active_channels": [6], "frets": [0,0,0,0,0,0,5]},
        {"id": "g_string_bend", "kind": "bend", "active_channels": [4], "frets": [0,0,0,0,7,0,0]},
        {"id": "d_string_crosstalk", "kind": "crosstalk", "active_channels": [3], "frets": [0,0,0,5,0,0,0]},
        {"id": "a_string_noise_hum", "kind": "noise_hum", "active_channels": [2], "frets": [0,0,5,0,0,0,0]},
        {"id": "b_string_clipping", "kind": "clipping", "active_channels": [0], "frets": [0]*7},
        {"id": "nu_multi_reference_low_level", "kind": "clean", "active_channels": [0], "frets": [0]*7, "input_profile": "cycfi_nu_multi_7", "amplitude_scale": 0.58},
        {"id": "nu_multi_reference_high_level", "kind": "clean", "active_channels": [0], "frets": [0]*7, "input_profile": "cycfi_nu_multi_7", "amplitude_scale": 0.74},
    ]
    for index, spec in enumerate(pitch_specs):
        raw, metadata = generate_fixture(spec, apply_adc=False)
        for candidate, path in _paths(raw, 1000 + index).items():
            report = _pitch_report(path["samples"], metadata, path["rate"], path["window"])
            results["fixtures"].append({"fixture": spec["id"], "candidate": candidate, **report})
    for index, spec in enumerate(sequence_specs()):
        raw, metadata = generate_sequence(spec, apply_adc=False)
        for candidate, path in _paths(raw, 2000 + index).items():
            report = _temporal_report(path["samples"], metadata, path["rate"], path["delay"],
                                      path["temporal_window"], path["hop"])
            results["temporal"].append({"fixture": spec["id"], "candidate": candidate, **report})
    results["limitations"] = [
        "All inputs are synthetic; there are no pickup recordings or physical sensor measurements.",
        "The shared source corpus is generated at 32 kS/s then linearly interpolated to 1 MSPS for the ADS9324 model; it cannot represent source content above the original 16 kHz Nyquist limit.",
        "ADS9324 analog LPF is approximated as a first-order 25.5 kHz pole; TI does not provide a public analog macromodel here.",
        "ADS9324 converter noise uses the optimistic 24.82 uV RMS ideal OSR32 estimate; correlated noise and actual device noise may be higher.",
        "ADS131M08 uses the existing frequency-domain sinc^3 model and 21.31 uV RMS datasheet noise figure.",
        "The same normalized source amplitude is mapped to a 1.2 V-peak comparison scale for noise injection; actual DRV5055A2 amplitudes are not measured.",
        "Pitch windows are approximately 64 ms for both paths; sample counts differ to preserve duration.",
        "The RMS gate is unchanged baseline logic, not a production-tuned onset detector.",
        "Host execution time is not a Teensy measurement; ADC serial transport, firmware scheduling, and MIDI output are excluded.",
    ]
    results["status"] = "passed" if len(results["fixtures"]) == 20 and len(results["temporal"]) == 10 else "failed"
    (output / "ads9324-comparison.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/ads9324-comparison"))
    args = parser.parse_args()
    report = run(args.output_dir)
    print(json.dumps({"status": report["status"], "pitch_fixture_runs": len(report["fixtures"]),
                      "temporal_fixture_runs": len(report["temporal"]),
                      "report": str(args.output_dir / "ads9324-comparison.json")}, indent=2))
    if report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
