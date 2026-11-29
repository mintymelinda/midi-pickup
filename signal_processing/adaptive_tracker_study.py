#!/usr/bin/env python3
"""Study confidence-gated tracker selection and per-channel window refinement."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from pitch_benchmark import (
    SAMPLE_RATE, generate_fixture, _fixture_spec, _score_error_cents,
    harmonic_summation,
)
from tracker_study import WINDOWS, yin_confident

CONFIDENCE_THRESHOLD = 0.80
REFINEMENT_WINDOWS = ("96ms", "128ms")
HOP_SIZE = 256


def estimate(samples: np.ndarray) -> dict:
    """Run YIN first; use harmonic summation only when YIN is uncertain."""
    yin = yin_confident(samples)
    if yin["frequency_hz"] is not None and yin["confidence"] >= CONFIDENCE_THRESHOLD:
        return {
            "frequency_hz": yin["frequency_hz"],
            "tracker": "yin",
            "confidence": yin["confidence"],
            "yin_confidence": yin["confidence"],
            "octave_corrected": yin["octave_corrected"],
        }
    fallback = harmonic_summation(samples)
    return {
        "frequency_hz": fallback,
        "tracker": "harmonic_summation" if fallback is not None else "none",
        "confidence": yin["confidence"],
        "yin_confidence": yin["confidence"],
        "octave_corrected": yin["octave_corrected"],
    }


def analyze_frame(samples: np.ndarray, end_sample: int, channel: int) -> dict:
    """Return a 64 ms provisional result plus optional later refinements.

    The initial estimate is always available after the 64 ms window. Longer
    windows are independent, later refinement opportunities; they must never
    delay the provisional note/pitch event or another string's tracker.
    """
    initial_size = WINDOWS["64ms"]
    initial = estimate(samples[end_sample - initial_size:end_sample, channel])
    refinements = []
    selected = initial
    selected_window = "64ms"
    if initial["confidence"] < CONFIDENCE_THRESHOLD:
        for label in REFINEMENT_WINDOWS:
            size = WINDOWS[label]
            result = estimate(samples[end_sample - size:end_sample, channel])
            refinements.append({"window": label, **result})
            if (result["frequency_hz"] is not None
                    and result["confidence"] > selected["confidence"]):
                selected = result
                selected_window = label
            if result["confidence"] >= CONFIDENCE_THRESHOLD:
                break
    return {
        "provisional": initial,
        "selected": selected,
        "selected_window": selected_window,
        "refinements": refinements,
        "provisional_window_ms": initial_size / SAMPLE_RATE * 1000.0,
        "selected_window_ms": WINDOWS[selected_window] / SAMPLE_RATE * 1000.0,
    }


def run_study(output: Path) -> dict:
    specs = {s["id"]: s for s in _fixture_spec()}
    selected_ids = (
        "low_b_fundamental", "low_b_upper_harmonics",
        "g_string_bend", "high_e_vibrato",
    )
    fixtures = {key: generate_fixture(specs[key]) for key in selected_ids}
    rows = []
    for fixture_id, (samples, metadata) in fixtures.items():
        for channel in metadata["active_channels"]:
            truth = metadata["ground_truth_frequency_tracks_hz_every_128_samples"][channel]
            dynamic = "bend" in fixture_id or "vibrato" in fixture_id
            ends = (
                range(max(WINDOWS["128ms"], SAMPLE_RATE // 3),
                      min(len(samples), 2 * SAMPLE_RATE // 3), HOP_SIZE)
                if dynamic else [SAMPLE_RATE // 2]
            )
            for end in ends:
                result = analyze_frame(samples, end, channel)
                center = (end - WINDOWS["64ms"] / 2) / SAMPLE_RATE
                truth_hz = float(np.interp(
                    center * SAMPLE_RATE / 128.0,
                    np.arange(len(truth)), truth,
                ))
                provisional_error = _score_error_cents(
                    result["provisional"]["frequency_hz"], truth_hz
                )
                selected_center = (
                    end - WINDOWS[result["selected_window"]] / 2
                ) / SAMPLE_RATE
                selected_truth_hz = float(np.interp(
                    selected_center * SAMPLE_RATE / 128.0,
                    np.arange(len(truth)), truth,
                ))
                selected_error = _score_error_cents(
                    result["selected"]["frequency_hz"], selected_truth_hz
                )
                rows.append({
                    "fixture": fixture_id,
                    "channel": channel,
                    "end_sample": end,
                    "provisional_truth_hz": truth_hz,
                    "selected_truth_hz": selected_truth_hz,
                    "provisional_tracker": result["provisional"]["tracker"],
                    "provisional_confidence": result["provisional"]["confidence"],
                    "provisional_error_cents": provisional_error,
                    "selected_tracker": result["selected"]["tracker"],
                    "selected_window": result["selected_window"],
                    "selected_confidence": result["selected"]["confidence"],
                    "selected_error_cents": selected_error,
                    "refinements": result["refinements"],
                })

    def metrics_for_rows(source_rows, key):
        values = [abs(row[key]) for row in source_rows if row[key] is not None]
        return {
            "frames": len(values),
            "median_abs_error_cents": float(np.median(values)) if values else None,
            "p95_abs_error_cents": float(np.percentile(values, 95)) if values else None,
            "octave_error_rate": (
                sum(value >= 1150 for value in values) / len(values) if values else None
            ),
        }

    def metrics(key):
        values = [abs(row[key]) for row in rows if row[key] is not None]
        return {
            "frames": len(values),
            "median_abs_error_cents": float(np.median(values)) if values else None,
            "p95_abs_error_cents": float(np.percentile(values, 95)) if values else None,
            "octave_error_rate": (
                sum(value >= 1150 for value in values) / len(values) if values else None
            ),
        }

    requested = [row for row in rows if row["provisional_confidence"] < CONFIDENCE_THRESHOLD]
    by_fixture = {}
    for fixture_id in selected_ids:
        subset = [row for row in rows if row["fixture"] == fixture_id]
        by_fixture[fixture_id] = {
            "frames": len(subset),
            "provisional": metrics_for_rows(subset, "provisional_error_cents"),
            "selected_after_optional_refinement": metrics_for_rows(subset, "selected_error_cents"),
            "refinement_frames": sum(row["selected_window"] != "64ms" for row in subset),
            "fallback_tracker_frames": sum(
                row["provisional_tracker"] == "harmonic_summation" for row in subset
            ),
            "selected_window_counts": {
                label: sum(row["selected_window"] == label for row in subset)
                for label in WINDOWS
            },
        }
    report = {
        "status": "completed",
        "evidence_class": "synthetic_test",
        "sample_rate_hz": SAMPLE_RATE,
        "sample_period_us": 1e6 / SAMPLE_RATE,
        "hop_samples": HOP_SIZE,
        "hop_duration_ms": HOP_SIZE / SAMPLE_RATE * 1000.0,
        "confidence_threshold": CONFIDENCE_THRESHOLD,
        "initial_window": "64ms",
        "refinement_windows": list(REFINEMENT_WINDOWS),
        "initial_decision_latency_lower_bound_ms": (
            WINDOWS["64ms"] / SAMPLE_RATE * 1000.0
            + 46.5088 / 1000.0
        ),
        "refinement_policy": (
            "Each string emits a provisional 64 ms estimate independently. "
            "Only low-confidence strings request 96/128 ms refinement; a "
            "refinement may improve later pitch updates but cannot delay the "
            "initial note/pitch event or other strings."
        ),
        "provisional": metrics("provisional_error_cents"),
        "selected_after_optional_refinement": metrics("selected_error_cents"),
        "frames_requesting_refinement": len(requested),
        "refinement_request_rate": len(requested) / len(rows) if rows else 0.0,
        "selected_window_counts": {
            label: sum(row["selected_window"] == label for row in rows)
            for label in WINDOWS
        },
        "fallback_tracker_frames": sum(
            row["provisional_tracker"] == "harmonic_summation" for row in rows
        ),
        "by_fixture": by_fixture,
        "frames": rows,
        "limitations": [
            "Deterministic synthetic fixtures only; no recorded pickup validation.",
            "Confidence is the uncalibrated YIN CMNDF quality score, not a probability.",
            "The harmonic-summation fallback is a candidate tracker, not yet validated against real pickup noise and crosstalk.",
            "Long-window refinements are retrospective analysis opportunities; this study does not implement real-time scheduling or prove Teensy execution budgets.",
            "The initial 64 ms result remains the first available result; refined pitch estimates have later window availability.",
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=Path("artifacts/adaptive-tracker-study.json"))
    args = parser.parse_args()
    report = run_study(args.report)
    print(json.dumps({key: report[key] for key in (
        "status", "provisional", "selected_after_optional_refinement",
        "frames_requesting_refinement", "refinement_request_rate",
        "selected_window_counts",
    )}, indent=2))
