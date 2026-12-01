#!/usr/bin/env python3
"""Causal, windowed note-activity and pitch-tracking benchmark."""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np

from pitch_benchmark import (
    ADC,
    GROUP_DELAY_S,
    SAMPLE_RATE,
    STRINGS,
    apply_front_end_and_adc,
    harmonic_summation,
    yin_fft,
    _score_error_cents,
)

DURATION_S = 1.5
SAMPLE_COUNT = int(DURATION_S * SAMPLE_RATE)
WINDOW_SIZE = 2048
HOP_SIZE = 256
ENERGY_THRESHOLD = 0.035
ONSET_CONFIRM_FRAMES = 2
RELEASE_CONFIRM_FRAMES = 3
ATTACK_S = 0.004
RELEASE_S = 0.020
NOTE_AMPLITUDE = 0.24


def _event(channel: int, start_s: float, end_s: float, fret: int = 0,
           label: str = "note", amplitude_scale: float = 1.0) -> dict:
    return {
        "channel": channel,
        "start_s": start_s,
        "end_s": end_s,
        "fret": fret,
        "label": label,
        "amplitude_scale": amplitude_scale,
        "f0_hz": STRINGS[channel]["open_hz"] * 2.0 ** (fret / 12.0),
    }


def sequence_specs() -> list[dict]:
    return [
        {
            "id": "single_low_b_onset_release",
            "events": [_event(0, 0.18, 0.78)],
            "noise_rms": 0.002,
            "crosstalk": 0.0,
        },
        {
            "id": "low_b_to_e2_transition",
            "events": [_event(0, 0.16, 0.62, label="low_b"),
                       _event(1, 0.72, 1.22, label="e2")],
            "noise_rms": 0.002,
            # Controlled adjacent-channel leakage, matching the separate
            # crosstalk fixture's deliberately synthetic 7.5% scenario.
            "crosstalk": 0.075,
        },
        {
            "id": "same_channel_rearticulation",
            "events": [_event(0, 0.16, 0.62, label="low_b_first"),
                       _event(0, 0.72, 1.22, label="low_b_second")],
            "noise_rms": 0.002,
            "crosstalk": 0.0,
        },
        {
            "id": "quiet_low_b_sustain",
            "events": [_event(0, 0.18, 1.28, label="quiet_low_b", amplitude_scale=0.25)],
            "noise_rms": 0.002,
            "crosstalk": 0.0,
        },
        {
            "id": "isolated_pick_transient",
            "events": [],
            "transients": [{"channel": 0, "start_s": 0.50, "duration_s": 0.001,
                            "frequency_hz": 3_000.0, "amplitude": 0.8}],
            "noise_rms": 0.002,
            "crosstalk": 0.0,
        },
        {
            "id": "seven_string_chord",
            "events": [_event(channel, 0.20, 1.05) for channel in range(7)],
            "noise_rms": 0.002,
            "crosstalk": 0.0,
        },
        {
            "id": "adjacent_channel_crosstalk",
            "events": [_event(3, 0.20, 1.05, fret=5)],
            "noise_rms": 0.002,
            "crosstalk": 0.075,
        },
        {
            "id": "noise_only_negative_control",
            "events": [],
            "noise_rms": 0.018,
            "crosstalk": 0.0,
        },
    ]


def generate_sequence(spec: dict, apply_adc: bool = True) -> tuple[np.ndarray, dict]:
    t = np.arange(SAMPLE_COUNT, dtype=np.float64) / SAMPLE_RATE
    signals = np.zeros((SAMPLE_COUNT, 7), dtype=np.float64)
    truth = [[] for _ in range(7)]
    for event in spec["events"]:
        channel = event["channel"]
        start = float(event["start_s"])
        end = float(event["end_s"])
        elapsed = t - start
        active = elapsed >= 0.0
        attack = np.zeros_like(t)
        attack[active] = 1.0 - np.exp(-elapsed[active] / ATTACK_S)
        after_end = np.maximum(t - end, 0.0)
        release = np.exp(-after_end / RELEASE_S)
        envelope = attack * release
        phase = 2.0 * np.pi * event["f0_hz"] * np.maximum(elapsed, 0.0) + float(event.get("phase_offset_rad", 0.0))
        amplitudes = (1.0, 0.48, 0.30, 0.18, 0.10)
        note = np.zeros_like(t)
        for harmonic, amplitude in enumerate(amplitudes, start=1):
            note += amplitude * np.sin(harmonic * phase + 0.17 * harmonic) / harmonic**0.25
        signals[:, channel] += NOTE_AMPLITUDE * float(event.get("amplitude_scale", 1.0)) * note * envelope
        truth[channel].append({
            "start_s": start,
            "end_s": end,
            "f0_hz": float(event["f0_hz"]),
            "label": event["label"],
        })

    # Short damped sinusoidal bursts represent a controlled pick/click
    # transient. They are not modeled as sustained string-note ground truth.
    for transient in spec.get("transients", []):
        channel = int(transient["channel"])
        start = float(transient["start_s"])
        duration = float(transient["duration_s"])
        elapsed = t - start
        phase_position = np.clip(elapsed / duration, 0.0, 1.0)
        envelope = np.where(
            (elapsed >= 0.0) & (elapsed <= duration),
            np.sin(np.pi * phase_position) ** 2,
            0.0,
        )
        signals[:, channel] += (
            float(transient["amplitude"]) * envelope
            * np.sin(2.0 * np.pi * float(transient["frequency_hz"]) * np.maximum(elapsed, 0.0))
        )

    rng = np.random.default_rng(0x51A70000 + sum(ord(c) for c in spec["id"]))
    if spec["noise_rms"]:
        signals += rng.normal(0.0, float(spec["noise_rms"]), signals.shape)
    if spec["crosstalk"]:
        original = signals.copy()
        for channel in range(7):
            if channel:
                signals[:, channel] += float(spec["crosstalk"]) * original[:, channel - 1]
            if channel < 6:
                signals[:, channel] += float(spec["crosstalk"]) * original[:, channel + 1]

    filtered = apply_front_end_and_adc(signals) if apply_adc else signals.astype(np.float32)
    metadata = {
        "id": spec["id"],
        "duration_s": DURATION_S,
        "sample_rate_hz": SAMPLE_RATE,
        "sample_count": SAMPLE_COUNT,
        "window_samples": WINDOW_SIZE,
        "hop_samples": HOP_SIZE,
        "events_by_channel": truth,
        "adc": ADC,
        "adc_sinc3_group_delay_us": GROUP_DELAY_S * 1e6,
        "energy_threshold": ENERGY_THRESHOLD,
        "evidence_class": "synthetic_test",
    }
    return filtered, metadata


def _frame_sequence(samples: np.ndarray, channel: int):
    for end in range(HOP_SIZE, SAMPLE_COUNT + 1, HOP_SIZE):
        start = end - WINDOW_SIZE
        frame = np.zeros(WINDOW_SIZE, dtype=np.float32)
        source_start = max(0, start)
        if source_start < end:
            frame[source_start - start :] = samples[source_start:end, channel]
        yield end, frame


def _ground_truth_at(events: list[dict], time_s: float) -> dict | None:
    for event in events:
        if event["start_s"] <= time_s < event["end_s"]:
            return event
    return None


def _activity_state(rms: float, active: bool, above_count: int, below_count: int) -> tuple[bool, int, int]:
    if rms >= ENERGY_THRESHOLD:
        above_count += 1
        below_count = 0
        if not active and above_count >= ONSET_CONFIRM_FRAMES:
            active = True
    else:
        below_count += 1
        above_count = 0
        if active and below_count >= RELEASE_CONFIRM_FRAMES:
            active = False
    return active, above_count, below_count


def benchmark_sequence(samples: np.ndarray, metadata: dict) -> dict:
    channel_reports = []
    for channel in range(7):
        events = metadata["events_by_channel"][channel]
        active = False
        above_count = below_count = 0
        frames = []
        for end, frame in _frame_sequence(samples, channel):
            # Use only the newest hop for activity decisions. The full pitch
            # window is intentionally longer and must not smear release timing.
            gate_samples = frame[-HOP_SIZE:]
            rms = float(np.sqrt(np.mean(np.square(gate_samples, dtype=np.float64))))
            was_active = active
            active, above_count, below_count = _activity_state(rms, active, above_count, below_count)
            rising_edge = active and not was_active
            falling_edge = was_active and not active
            center_input_time = ((end - (WINDOW_SIZE + 1) / 2.0) / SAMPLE_RATE) - GROUP_DELAY_S
            available_time = end / SAMPLE_RATE + GROUP_DELAY_S
            expected_pitch = _ground_truth_at(events, center_input_time)
            expected_activity = _ground_truth_at(events, available_time)
            row = {
                "end_sample": end,
                "available_time_s": available_time,
                "center_input_time_s": center_input_time,
                "rms": rms,
                "above_threshold_frames": above_count,
                "below_threshold_frames": below_count,
                "detected_active": active,
                "detected_rising_edge": rising_edge,
                "detected_falling_edge": falling_edge,
                "expected_active": expected_activity is not None,
                "expected_event_label": expected_activity["label"] if expected_activity else None,
                "expected_f0_hz": expected_pitch["f0_hz"] if expected_pitch else None,
                "trackers": {},
            }
            if active:
                for name, tracker in (("yin_fft", yin_fft), ("harmonic_summation", harmonic_summation)):
                    started = time.perf_counter_ns()
                    estimate = tracker(frame)
                    elapsed_us = (time.perf_counter_ns() - started) / 1000.0
                    row["trackers"][name] = {
                        "estimate_hz": estimate,
                        "processing_time_us": elapsed_us,
                        "error_cents": _score_error_cents(estimate, expected_pitch["f0_hz"]) if expected_pitch else None,
                    }
            frames.append(row)

        activity_scored = [row for row in frames if row["expected_active"]]
        pitch_scored = [row for row in frames if row["expected_f0_hz"] is not None]
        false = [row for row in frames if not row["expected_active"]]
        active_frames = [row for row in frames if row["detected_active"]]
        onset_delays = []
        release_delays = []
        event_diagnostics = []
        ordered_events = sorted(events, key=lambda event: event["start_s"])
        for event_index, event in enumerate(ordered_events):
            # Match each event only inside its own onset interval. This prevents
            # a later note's rising edge from falsely satisfying a missed
            # earlier onset, and exposes notes merged by a continuously-open gate.
            next_start = (
                ordered_events[event_index + 1]["start_s"]
                if event_index + 1 < len(ordered_events) else float("inf")
            )
            onset = next((
                row for row in frames
                if row["detected_rising_edge"]
                and event["start_s"] <= row["available_time_s"] < next_start
            ), None)
            release = next((
                row for row in frames
                if row["detected_falling_edge"]
                and event["end_s"] <= row["available_time_s"] < next_start
            ), None)
            onset_delay = (
                (onset["available_time_s"] - event["start_s"]) * 1000.0
                if onset else None
            )
            release_delay = (
                (release["available_time_s"] - event["end_s"]) * 1000.0
                if release else None
            )
            if onset_delay is not None:
                onset_delays.append(onset_delay)
            if release_delay is not None:
                release_delays.append(release_delay)
            event_diagnostics.append({
                "label": event["label"],
                "start_s": event["start_s"],
                "end_s": event["end_s"],
                "f0_hz": event["f0_hz"],
                "onset_detected": onset is not None,
                "onset_delay_ms": onset_delay,
                "release_detected": release is not None,
                "release_delay_ms": release_delay,
            })
        false_onset_edges = [
            row for row in frames
            if row["detected_rising_edge"] and not row["expected_active"]
        ]

        tracker_summary = {}
        for name in ("yin_fft", "harmonic_summation"):
            pitch_rows = [row["trackers"][name] for row in pitch_scored if name in row["trackers"] and row["trackers"][name]["estimate_hz"] is not None]
            errors = [abs(row["error_cents"]) for row in pitch_rows if row["error_cents"] is not None]
            times = [row["processing_time_us"] for row in pitch_rows]
            tracker_summary[name] = {
                "pitch_frames": len(pitch_rows),
                "median_absolute_error_cents": float(np.median(errors)) if errors else None,
                "p95_absolute_error_cents": float(np.percentile(errors, 95)) if errors else None,
                "max_processing_time_us": max(times) if times else None,
            }

        expected_active_frames = len(activity_scored)
        missed_frames = sum(1 for row in activity_scored if not row["detected_active"])
        false_positive_frames = sum(1 for row in false if row["detected_active"])
        channel_reports.append({
            "channel": channel,
            "channel_name": STRINGS[channel]["name"],
            "events": events,
            "event_diagnostics": event_diagnostics,
            "expected_active_frames": expected_active_frames,
            "detected_active_frames": len(active_frames),
            "missed_active_frame_rate": missed_frames / expected_active_frames if expected_active_frames else None,
            "false_active_frame_rate": false_positive_frames / len(false) if false else None,
            "detected_onset_events": len(onset_delays),
            "missed_onset_events": len(events) - len(onset_delays),
            "false_onset_edges": len(false_onset_edges),
            "false_onset_edge_times_s": [row["available_time_s"] for row in false_onset_edges],
            "onset_event_detection_rate": len(onset_delays) / len(events) if events else None,
            "detected_release_events": len(release_delays),
            "missed_release_events": len(events) - len(release_delays),
            "release_event_detection_rate": len(release_delays) / len(events) if events else None,
            "median_onset_detection_delay_ms": float(np.median(onset_delays)) if onset_delays else None,
            "median_release_detection_delay_ms": float(np.median(release_delays)) if release_delays else None,
            "trackers": tracker_summary,
            "frames": frames,
        })
    return {"fixture_id": metadata["id"], "channels": channel_reports}


def run_temporal_benchmark(output_dir: Path, report_path: Path) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    reports = []
    for spec in sequence_specs():
        samples, metadata = generate_sequence(spec)
        np.savez_compressed(output_dir / f"{spec['id']}.npz", samples=samples)
        (output_dir / f"{spec['id']}.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        reports.append(benchmark_sequence(samples, metadata))
    report = {
        "status": "passed" if len(reports) == len(sequence_specs()) else "failed",
        "evidence_class": "synthetic_test",
        "sample_rate_hz": SAMPLE_RATE,
        "sample_period_us": 1e6 / SAMPLE_RATE,
        "adc_sinc3_group_delay_us": GROUP_DELAY_S * 1e6,
        "window_samples": WINDOW_SIZE,
        "window_duration_ms": WINDOW_SIZE / SAMPLE_RATE * 1000.0,
        "hop_samples": HOP_SIZE,
        "update_interval_ms": HOP_SIZE / SAMPLE_RATE * 1000.0,
        "energy_threshold": ENERGY_THRESHOLD,
        "onset_confirmation_frames": ONSET_CONFIRM_FRAMES,
        "release_confirmation_frames": RELEASE_CONFIRM_FRAMES,
        "fixtures": reports,
        "limitations": [
            "The RMS gate and hysteresis are baseline logic, not a tuned production detector.",
            "Frame-level false and missed rates are distinct from event-level onset/release detection rates.",
            "Pitch scores are only computed when the channel's window-center ground truth contains an active note; transition-contaminated frames are excluded from pitch-error summaries.",
            "Host processing times are not Teensy 4.1 timing measurements.",
            "Synthetic fixtures do not model the DRV5055A2 magnetic transfer function, string mechanics, ADC noise, or a real instrument.",
        ],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/temporal-corpus"))
    parser.add_argument("--report", type=Path, default=Path("artifacts/temporal-benchmark.json"))
    args = parser.parse_args()
    report = run_temporal_benchmark(args.output_dir, args.report)
    print(json.dumps({
        "status": report["status"],
        "fixtures": len(report["fixtures"]),
        "sample_rate_hz": report["sample_rate_hz"],
        "window_duration_ms": report["window_duration_ms"],
        "update_interval_ms": report["update_interval_ms"],
        "report": str(args.report),
    }, indent=2))
    if report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
