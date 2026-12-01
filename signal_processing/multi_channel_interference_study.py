#!/usr/bin/env python3
"""Causal seven-channel linear crosstalk calibration and de-mixing study.

The channel model is memoryless (therefore causal): each ADC sample is a
linear mixture of the current seven sensor samples. Calibration uses isolated
single-string captures; chord captures are never used to fit their own model.
This is a controlled synthetic transfer model, not a physical pickup model.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from pitch_benchmark import SAMPLE_RATE, STRINGS
from temporal_benchmark import generate_sequence
from note_validator import estimate_harmonic_candidate, _score_error_cents

CHANNELS = 7
NOTE_START_S = 0.20
NOTE_END_S = 1.05
ANALYSIS_START_S = 0.40
ANALYSIS_WINDOW_S = 0.064
NEIGHBOR_COUPLING = 0.075
SECOND_NEIGHBOR_COUPLING = 0.015


def transfer_matrix(neighbor: float = NEIGHBOR_COUPLING,
                    second_neighbor: float = SECOND_NEIGHBOR_COUPLING) -> np.ndarray:
    """Return a stable, asymmetric nearest/next-nearest sensor mixing matrix."""
    matrix = np.eye(CHANNELS, dtype=np.float64)
    for receiver in range(CHANNELS):
        for source in range(CHANNELS):
            distance = abs(receiver - source)
            if distance == 1:
                # Directional asymmetry prevents the inverse from being a
                # trivial symmetric averaging operation.
                matrix[receiver, source] = neighbor * (1.0 + 0.08 * (receiver - source))
            elif distance == 2:
                matrix[receiver, source] = second_neighbor
    return matrix


def _isolated_spec(channel: int) -> dict:
    return {
        "id": f"isolated_calibration_channel_{channel}",
        "events": [{
            "channel": channel, "start_s": NOTE_START_S, "end_s": NOTE_END_S,
            "fret": 0, "label": f"calibration_{channel}",
            "amplitude_scale": 1.0, "f0_hz": STRINGS[channel]["open_hz"],
        }],
        "noise_rms": 0.0002,
        "crosstalk": 0.0,
    }


def _chord_spec() -> dict:
    return {
        "id": "interference_model_seven_string_chord",
        "events": [{
            "channel": channel, "start_s": NOTE_START_S, "end_s": NOTE_END_S,
            "fret": 0, "label": f"chord_{channel}",
            "amplitude_scale": 1.0, "f0_hz": STRINGS[channel]["open_hz"],
        } for channel in range(CHANNELS)],
        "noise_rms": 0.0002,
        "crosstalk": 0.0,
    }


def calibrate_transfer_matrix(matrix: np.ndarray) -> tuple[np.ndarray, list[dict]]:
    """Estimate each source column from isolated captures, never chord data."""
    estimated = np.eye(CHANNELS, dtype=np.float64)
    diagnostics = []
    start = int(0.30 * SAMPLE_RATE)
    end = int(0.90 * SAMPLE_RATE)
    for source in range(CHANNELS):
        clean, _ = generate_sequence(_isolated_spec(source))
        observed = clean @ matrix.T
        reference = clean[start:end, source].astype(np.float64)
        denom = float(reference @ reference) + 1e-18
        for receiver in range(CHANNELS):
            if receiver == source:
                estimated[receiver, source] = 1.0
                continue
            target = observed[start:end, receiver].astype(np.float64)
            estimated[receiver, source] = float(reference @ target) / denom
        diagnostics.append({
            "source_channel": source,
            "estimated_column": estimated[:, source].tolist(),
        })
    return estimated, diagnostics


def _de_mix(observed: np.ndarray, estimated_matrix: np.ndarray) -> np.ndarray:
    """Causal instantaneous inverse; no future samples or event labels used."""
    return np.linalg.solve(estimated_matrix, observed.T).T


def _channel_evidence(samples: np.ndarray, channel: int) -> dict:
    start = int(ANALYSIS_START_S * SAMPLE_RATE)
    count = int(ANALYSIS_WINDOW_S * SAMPLE_RATE)
    frame = samples[start:start + count, channel]
    result = estimate_harmonic_candidate(frame, channel)
    expected = STRINGS[channel]["open_hz"]
    return {
        "harmonic_score": result["harmonic_score"],
        "periodicity": result["periodicity"],
        "estimate_hz": result["estimate_hz"],
        "pitch_error_cents": (
            _score_error_cents(result["estimate_hz"], expected)
            if result["estimate_hz"] is not None else None
        ),
        "valid": result["valid"],
        "reason": result["reason"],
    }


def run_study() -> dict:
    true_matrix = transfer_matrix()
    estimated_matrix, calibration = calibrate_transfer_matrix(true_matrix)
    clean, _ = generate_sequence(_chord_spec())
    observed = clean @ true_matrix.T
    corrected = _de_mix(observed, estimated_matrix)

    start = int(ANALYSIS_START_S * SAMPLE_RATE)
    count = int(ANALYSIS_WINDOW_S * SAMPLE_RATE)
    channel_rows = []
    for channel in range(CHANNELS):
        clean_frame = clean[start:start + count, channel].astype(np.float64)
        observed_frame = observed[start:start + count, channel].astype(np.float64)
        corrected_frame = corrected[start:start + count, channel].astype(np.float64)
        clean_rms = float(np.sqrt(np.mean(clean_frame ** 2)))
        raw_error = float(np.sqrt(np.mean((observed_frame - clean_frame) ** 2)))
        corrected_error = float(np.sqrt(np.mean((corrected_frame - clean_frame) ** 2)))
        channel_rows.append({
            "channel": channel,
            "string": STRINGS[channel]["name"],
            "clean_rms": clean_rms,
            "raw_mixture_error_rms": raw_error,
            "corrected_error_rms": corrected_error,
            "error_reduction_fraction": (
                1.0 - corrected_error / raw_error if raw_error > 0 else 0.0
            ),
            "clean_evidence": _channel_evidence(clean, channel),
            "mixed_evidence": _channel_evidence(observed, channel),
            "corrected_evidence": _channel_evidence(corrected, channel),
        })

    # Also test a single active source: the six inactive channels must return
    # to the noise floor without creating valid note candidates.
    isolated, _ = generate_sequence(_isolated_spec(3))
    isolated_observed = isolated @ true_matrix.T
    isolated_corrected = _de_mix(isolated_observed, estimated_matrix)
    inactive_rows = []
    for channel in (0, 1, 2, 4, 5, 6):
        inactive_rows.append({
            "channel": channel,
            "raw_rms": float(np.sqrt(np.mean(isolated_observed[start:start + count, channel] ** 2))),
            "corrected_rms": float(np.sqrt(np.mean(isolated_corrected[start:start + count, channel] ** 2))),
            "candidate": _channel_evidence(isolated_corrected, channel),
        })

    relative_matrix_error = float(
        np.linalg.norm(estimated_matrix - true_matrix) / np.linalg.norm(true_matrix)
    )
    return {
        "status": "completed",
        "evidence_class": "synthetic_test",
        "sample_rate_hz": SAMPLE_RATE,
        "hop_ms_context": 8.0,
        "analysis_window_ms": ANALYSIS_WINDOW_S * 1000.0,
        "model": {
            "type": "causal_memoryless_seven_channel_linear_mixture",
            "nearest_neighbor_nominal": NEIGHBOR_COUPLING,
            "second_neighbor_nominal": SECOND_NEIGHBOR_COUPLING,
            "true_matrix": true_matrix.tolist(),
            "estimated_matrix": estimated_matrix.tolist(),
            "relative_calibration_matrix_error": relative_matrix_error,
            "condition_number": float(np.linalg.cond(estimated_matrix)),
            "calibration": calibration,
        },
        "chord_channels": channel_rows,
        "isolated_source_negative_channels": inactive_rows,
        "aggregate": {
            "channels_with_lower_reconstruction_error": sum(
                row["corrected_error_rms"] < row["raw_mixture_error_rms"]
                for row in channel_rows
            ),
            "channels_total": CHANNELS,
            "median_error_reduction_fraction": float(np.median([
                row["error_reduction_fraction"] for row in channel_rows
            ])),
            "inactive_channels_with_valid_corrected_candidate": sum(
                row["candidate"]["valid"] for row in inactive_rows
            ),
        },
        "limitations": [
            "The transfer matrix is instantaneous and linear; real magnetic pickup coupling may be frequency-dependent, phase-dependent, nonlinear, spatially varying, and time-varying.",
            "Calibration uses isolated synthetic open-string captures with known source identity; physical calibration repeatability is untested.",
            "The model has no ADC quantization, clipping, sensor saturation, mechanical string interaction, or measured noise covariance beyond the existing synthetic front-end corpus.",
            "A successful inverse on this model does not establish that a physical seven-sensor array is invertible or well-conditioned.",
            "The inverse is applied independently per sample and is causal, but its compute cost and fixed-point behavior are not measured on the target MCU.",
            "No note-on or note-off decisions are changed by this study.",
        ],
    }


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=Path("artifacts/multichannel-interference-study.json"))
    args = parser.parse_args()
    report = run_study()
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "channels_with_lower_reconstruction_error": report["aggregate"]["channels_with_lower_reconstruction_error"],
        "median_error_reduction_fraction": report["aggregate"]["median_error_reduction_fraction"],
        "inactive_channels_with_valid_corrected_candidate": report["aggregate"]["inactive_channels_with_valid_corrected_candidate"],
        "report": str(args.report),
    }, indent=2))


if __name__ == "__main__":
    main()
