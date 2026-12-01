#!/usr/bin/env python3
"""Parameter sweep for causal per-string note activity detection."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from pitch_benchmark import GROUP_DELAY_S, SAMPLE_RATE, STRINGS
from temporal_benchmark import (
    HOP_SIZE,
    _frame_sequence,
    _ground_truth_at,
    generate_sequence,
    sequence_specs,
)

THRESHOLDS = (0.025, 0.035, 0.050, 0.070)
ONSET_CONFIRMATIONS = (1, 2)
RELEASE_CONFIRMATIONS = (1, 2, 3, 4)
BASELINE = {"threshold": 0.035, "onset_confirm_frames": 2, "release_confirm_frames": 3}


def evaluate_gate(
    samples: np.ndarray,
    metadata: dict,
    threshold: float,
    onset_confirm_frames: int,
    release_confirm_frames: int,
) -> dict:
    """Evaluate one gate configuration without changing the production baseline."""
    channel_reports = []
    for channel in range(7):
        events = sorted(
            metadata["events_by_channel"][channel],
            key=lambda event: event["start_s"],
        )
        active = False
        above = below = 0
        frames = []
        for end, frame in _frame_sequence(samples, channel):
            gate = frame[-HOP_SIZE:]
            rms = float(np.sqrt(np.mean(np.square(gate, dtype=np.float64))))
            was_active = active
            if rms >= threshold:
                above += 1
                below = 0
                if not active and above >= onset_confirm_frames:
                    active = True
            else:
                below += 1
                above = 0
                if active and below >= release_confirm_frames:
                    active = False
            available = end / SAMPLE_RATE + GROUP_DELAY_S
            expected = _ground_truth_at(metadata["events_by_channel"][channel], available)
            frames.append({
                "available_time_s": available,
                "rms": rms,
                "active": active,
                "rising_edge": active and not was_active,
                "falling_edge": was_active and not active,
                "expected_active": expected is not None,
            })

        onset_delays = []
        release_delays = []
        event_results = []
        for index, event in enumerate(events):
            next_start = events[index + 1]["start_s"] if index + 1 < len(events) else float("inf")
            onset = next((
                frame for frame in frames
                if frame["rising_edge"]
                and event["start_s"] <= frame["available_time_s"] < next_start
            ), None)
            release = next((
                frame for frame in frames
                if frame["falling_edge"]
                and event["end_s"] <= frame["available_time_s"] < next_start
            ), None)
            onset_ms = (
                (onset["available_time_s"] - event["start_s"]) * 1000.0
                if onset else None
            )
            release_ms = (
                (release["available_time_s"] - event["end_s"]) * 1000.0
                if release else None
            )
            if onset_ms is not None:
                onset_delays.append(onset_ms)
            if release_ms is not None:
                release_delays.append(release_ms)
            event_results.append({
                "label": event["label"],
                "onset_detected": onset is not None,
                "onset_delay_ms": onset_ms,
                "release_detected": release is not None,
                "release_delay_ms": release_ms,
            })

        expected_frames = [frame for frame in frames if frame["expected_active"]]
        unexpected_frames = [frame for frame in frames if not frame["expected_active"]]
        false_edges = [
            frame for frame in frames
            if frame["rising_edge"] and not frame["expected_active"]
        ]
        channel_reports.append({
            "channel": channel,
            "channel_name": STRINGS[channel]["name"],
            "events": event_results,
            "missed_active_frame_rate": (
                sum(not frame["active"] for frame in expected_frames) / len(expected_frames)
                if expected_frames else None
            ),
            "false_active_frame_rate": (
                sum(frame["active"] for frame in unexpected_frames) / len(unexpected_frames)
                if unexpected_frames else None
            ),
            "false_onset_edges": len(false_edges),
            "detected_onset_events": len(onset_delays),
            "missed_onset_events": len(events) - len(onset_delays),
            "detected_release_events": len(release_delays),
            "missed_release_events": len(events) - len(release_delays),
            "median_onset_delay_ms": float(np.median(onset_delays)) if onset_delays else None,
            "median_release_delay_ms": float(np.median(release_delays)) if release_delays else None,
        })
    return {"fixture_id": metadata["id"], "channels": channel_reports}


def run_study(report_path: Path) -> dict:
    fixtures = []
    for spec in sequence_specs():
        samples, metadata = generate_sequence(spec)
        fixtures.append((samples, metadata))

    rows = []
    for threshold in THRESHOLDS:
        for onset_count in ONSET_CONFIRMATIONS:
            for release_count in RELEASE_CONFIRMATIONS:
                config = {
                    "threshold": threshold,
                    "onset_confirm_frames": onset_count,
                    "release_confirm_frames": release_count,
                }
                for samples, metadata in fixtures:
                    result = evaluate_gate(
                        samples, metadata, threshold, onset_count, release_count
                    )
                    rows.append({"config": config, **result})

    report = {
        "status": "completed",
        "evidence_class": "synthetic_parameter_sweep",
        "sample_rate_hz": SAMPLE_RATE,
        "sample_period_us": 1e6 / SAMPLE_RATE,
        "hop_samples": HOP_SIZE,
        "hop_duration_ms": HOP_SIZE / SAMPLE_RATE * 1000.0,
        "adc_group_delay_us": GROUP_DELAY_S * 1e6,
        "baseline": BASELINE,
        "parameter_grid": {
            "thresholds": list(THRESHOLDS),
            "onset_confirmation_frames": list(ONSET_CONFIRMATIONS),
            "release_confirmation_frames": list(RELEASE_CONFIRMATIONS),
            "configurations": len(THRESHOLDS) * len(ONSET_CONFIRMATIONS) * len(RELEASE_CONFIRMATIONS),
            "fixtures": len(fixtures),
            "fixture_config_runs": len(rows),
        },
        "fixtures": rows,
        "limitations": [
            "All signals are deterministic synthetic fixtures; no physical pickup or instrument recordings are used.",
            "The pick transient is a 1 ms damped 3 kHz sinusoid chosen as a controlled detector stressor, not a measured pick waveform.",
            "The quiet-note fixture scales note amplitude while leaving additive noise unchanged; its level is a sensitivity test, not a calibrated DRV5055A2 output.",
            "The 20 ms exponential note-release envelope is a fixture assumption and not a measured string decay constant.",
            "This sweep evaluates a simple RMS gate only. It does not implement a production note classifier, pitch-confidence model, or MIDI event lifecycle.",
            "Host simulation results do not establish Teensy execution timing or physical noise/crosstalk behavior.",
        ],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=Path("artifacts/transient-gate-study.json"))
    args = parser.parse_args()
    report = run_study(args.report)
    print(json.dumps({
        "status": report["status"],
        "parameter_grid": report["parameter_grid"],
        "report": str(args.report),
    }, indent=2))
