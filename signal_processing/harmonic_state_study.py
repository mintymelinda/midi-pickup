#!/usr/bin/env python3
"""Compare short-window harmonic-state fits on the deterministic guitar corpus."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from harmonic_state_model import absolute_cents_error, fit_harmonic_state
from pitch_benchmark import GROUP_DELAY_S, SAMPLE_RATE, STRINGS, _fixture_spec, generate_fixture

WINDOWS_MS = (8, 12, 16, 24, 32, 64)
DYNAMIC_FIXTURE_TIMES_S = (0.30, 0.40, 0.50, 0.60, 0.70)
PRIOR_HALF_WIDTH_CENTS = 100.0


def _fixture_ids() -> tuple[str, ...]:
    return (
        "low_b_fundamental",
        "low_b_upper_harmonics",
        "seven_string_chord",
        "high_e_vibrato",
        "g_string_bend",
    )


def _ground_truth_at(metadata: dict, channel: int, sample_time_s: float) -> float:
    track = metadata["ground_truth_frequency_tracks_hz_every_128_samples"][channel]
    if track is None:
        raise ValueError(f"fixture has no frequency truth for channel {channel}")
    input_sample = max(0.0, (sample_time_s - GROUP_DELAY_S) * SAMPLE_RATE)
    return float(np.interp(input_sample / 128.0, np.arange(len(track)), track))


def run_study(report_path: Path) -> dict:
    specs = {spec["id"]: spec for spec in _fixture_spec()}
    results = []

    for fixture_id in _fixture_ids():
        samples, metadata = generate_fixture(specs[fixture_id])
        channels = metadata["active_channels"]
        frame_times = (
            DYNAMIC_FIXTURE_TIMES_S
            if fixture_id in {"high_e_vibrato", "g_string_bend"}
            else (0.5,)
        )

        for window_ms in WINDOWS_MS:
            width = round(SAMPLE_RATE * window_ms / 1000.0)
            frame_errors = []
            fit_scores = []
            ambiguity_ratios = []
            condition_numbers = []
            ambiguous_count = 0
            ill_conditioned_count = 0

            for channel in channels:
                fret = int(metadata["frets"][channel])
                nominal_hz = STRINGS[channel]["open_hz"] * 2.0 ** (fret / 12.0)
                half_width = 2.0 ** (PRIOR_HALF_WIDTH_CENTS / 1200.0)
                frequency_range = (
                    nominal_hz / half_width,
                    nominal_hz * half_width,
                )

                for center_s in frame_times:
                    end = round(center_s * SAMPLE_RATE)
                    start = end - width
                    if start < 0:
                        continue
                    window = samples[start:end, channel]
                    estimate = fit_harmonic_state(
                        window,
                        SAMPLE_RATE,
                        frequency_range,
                        max_harmonics=8,
                        coarse_step_hz=0.5,
                    )
                    if estimate is None:
                        continue

                    observed_center_s = (start + end - 1) / (2.0 * SAMPLE_RATE)
                    truth_hz = _ground_truth_at(metadata, channel, observed_center_s)
                    frame_errors.append(
                        absolute_cents_error(estimate["frequency_hz"], truth_hz)
                    )
                    fit_scores.append(estimate["explained_energy"])
                    condition_numbers.append(estimate["condition_number"])
                    if estimate["ambiguity_ratio"] is not None:
                        ambiguity_ratios.append(estimate["ambiguity_ratio"])
                    if estimate["frequency_ambiguous"]:
                        ambiguous_count += 1
                    if not estimate["well_conditioned"]:
                        ill_conditioned_count += 1

            results.append(
                {
                    "fixture": fixture_id,
                    "window_ms": window_ms,
                    "frame_count": len(frame_errors),
                    "median_abs_pitch_error_cents": (
                        float(np.median(frame_errors)) if frame_errors else None
                    ),
                    "p95_abs_pitch_error_cents": (
                        float(np.percentile(frame_errors, 95)) if frame_errors else None
                    ),
                    "median_explained_energy": (
                        float(np.median(fit_scores)) if fit_scores else None
                    ),
                    "median_ambiguity_ratio": (
                        float(np.median(ambiguity_ratios)) if ambiguity_ratios else None
                    ),
                    "max_condition_number": (
                        float(max(condition_numbers)) if condition_numbers else None
                    ),
                    "ambiguous_frames": ambiguous_count,
                    "ill_conditioned_frames": ill_conditioned_count,
                    "window_availability_lower_bound_ms": (
                        window_ms + GROUP_DELAY_S * 1000.0
                    ),
                    "frequency_prior_half_width_cents": PRIOR_HALF_WIDTH_CENTS,
                }
            )

    report = {
        "status": "completed",
        "evidence_class": "synthetic_harmonic_state_model_study",
        "sample_rate_hz": SAMPLE_RATE,
        "adc_group_delay_us": GROUP_DELAY_S * 1e6,
        "input_corpus": {
            "source": "signal_processing/pitch_benchmark.py",
            "sample_rate_hz": SAMPLE_RATE,
            "adc_reference": "historical ADS131M08 sinc3 model; not the active ADS9324 candidate",
            "front_end_reference": "legacy benchmark response; not the current DRV5055A2/ADS9324 Hall AFE candidate",
            "current_hall_afe_candidate_applied": False,
            "purpose": "within-note harmonic-fit research diagnostic only",
        },
        "windows_ms": list(WINDOWS_MS),
        "frequency_prior_half_width_cents": PRIOR_HALF_WIDTH_CENTS,
        "results": results,
        "interpretation": [
            "The frequency interval is centered on the known synthetic semitone for each event. This evaluates within-note harmonic-state fitting, not initial fret/note recognition.",
            "A good fit score is not a calibrated probability and must not override condition-number or competing-fit diagnostics.",
            "The window availability lower bound excludes onset confirmation, scheduling, computation, and MIDI transport.",
            "Dynamic fixtures are evaluated at a small set of known times; the report is a research comparison, not a continuous real-time tracking result.",
        ],
        "limitations": [
            "All inputs are deterministic synthetic signals; no physical Hall recordings are used.",
            "The 32 kSPS input corpus uses a historical ADS131M08 sinc3 and legacy front-end benchmark, not the active DRV5055A2/ADS9324 candidate. Retarget this study before using it for current circuit/ADC acceptance claims.",
            "Synthetic harmonic amplitudes, phases, noise, crosstalk, and string envelopes are scenario assumptions rather than measured sensor characteristics.",
            "The model assumes integer-related partials and does not yet estimate inharmonicity.",
            "This is an offline weighted-least-squares observer prototype. It is not the production streaming EKF, PLL, MIDI event state machine, or firmware implementation.",
            "No host execution timing is treated as Teensy target timing.",
        ],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("artifacts/harmonic-state-study.json"),
    )
    arguments = parser.parse_args()
    result = run_study(arguments.report)
    print(
        json.dumps(
            {
                "status": result["status"],
                "result_rows": len(result["results"]),
                "report": str(arguments.report),
            },
            indent=2,
        )
    )
