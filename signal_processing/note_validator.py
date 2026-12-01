#!/usr/bin/env python3
"""Early per-string note validation against transient and crosstalk fixtures."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from pitch_benchmark import (
    FMIN_HZ,
    FMAX_HZ,
    GROUP_DELAY_S,
    SAMPLE_RATE,
    STRINGS,
    yin_fft,
    _score_error_cents,
)
from temporal_benchmark import (
    HOP_SIZE,
    RELEASE_CONFIRM_FRAMES,
    RELEASE_S,
    SAMPLE_COUNT,
    _ground_truth_at,
    generate_sequence,
    sequence_specs,
)

# A 24-semitone search span is an explicit study bound, not a confirmed fretboard
# or mechanical limit. Keep it configurable until the target instrument is fixed.
MAX_FRET_SEMITONES = 24.0
CANDIDATE_RMS_THRESHOLD = 0.004
PROVISIONAL_MAX_WAIT_S = 0.064
RELEASE_RMS_FLOOR = 0.004
RELEASE_FRACTION = 0.30
HARMONIC_COUNT = 8
WINDOW_MS = (8, 16, 24, 32, 64)
PERIODICITY_MIN = 0.35
HARMONIC_SCORE_MIN = 0.008
ONSET_RISE_RATIO = 1.50
PERIODICITY_MIN_CYCLES = 1.5
GLOBAL_RANGE_MIN_CYCLES = 1.5
PITCH_RANGE_TOLERANCE_CENTS = 20.0


def channel_pitch_range(channel: int, max_fret_semitones: float = MAX_FRET_SEMITONES) -> tuple[float, float]:
    """Return the configured open-string-to-upper-fret search interval."""
    if not 0 <= channel < len(STRINGS):
        raise ValueError("channel must be in [0, 6]")
    if max_fret_semitones <= 0:
        raise ValueError("max_fret_semitones must be positive")
    low = float(STRINGS[channel]["open_hz"])
    return low, low * 2.0 ** (max_fret_semitones / 12.0)


def estimate_harmonic_candidate(
    samples: np.ndarray,
    channel: int,
    sample_rate: int = SAMPLE_RATE,
    max_fret_semitones: float = MAX_FRET_SEMITONES,
) -> dict:
    """Estimate a channel-constrained f0 and independent harmonic/periodicity evidence."""
    x = np.asarray(samples, dtype=np.float64)
    x = x - np.mean(x) if x.size else x
    if x.size < 128 or not np.all(np.isfinite(x)) or np.max(np.abs(x), initial=0.0) < 1e-8:
        return {"estimate_hz": None, "harmonic_score": 0.0, "periodicity": None,
                "in_range": False, "valid": False, "reason": "insufficient_signal"}
    low_hz, high_hz = channel_pitch_range(channel, max_fret_semitones)

    # A trailing window can contain pre-onset silence. Estimate the
    # signal-bearing portion before deciding whether an unrestricted pitch
    # estimate has enough cycles to be meaningful.
    envelope_window = max(16, int(sample_rate * 0.001))
    local_power = np.convolve(x * x, np.ones(envelope_window) / envelope_window, mode="same")
    local_rms = np.sqrt(local_power)
    envelope_threshold = max(CANDIDATE_RMS_THRESHOLD * 0.5, float(np.max(local_rms)) * 0.20)
    active_indices = np.flatnonzero(local_rms >= envelope_threshold)
    active_samples = len(x) - int(active_indices[0]) if active_indices.size else 0
    range_check_available = active_samples >= GLOBAL_RANGE_MIN_CYCLES * sample_rate / FMIN_HZ

    # Do not taper a long pre-onset padded window together with the note:
    # the Hann window would down-weight the newest, signal-bearing samples.
    # Analyze only the signal-bearing tail, while retaining its true duration
    # for the cycle-availability checks above.
    signal_x = x[int(active_indices[0]):] if active_indices.size else x
    windowed = signal_x * np.hanning(len(signal_x))
    nfft = max(8192, 1 << (len(signal_x) * 4 - 1).bit_length())
    magnitude = np.abs(np.fft.rfft(windowed, nfft))
    frequencies = np.fft.rfftfreq(nfft, 1.0 / sample_rate)
    total = float(np.sum(magnitude)) + 1e-12

    # Early windows use the receiving channel as a pitch prior because they
    # cannot yet distinguish low fundamentals from their upper harmonics.
    # Once 1.5 cycles at the instrument's lowest supported pitch are present,
    # search globally and apply an independent channel-range plausibility gate.
    search_low_hz, search_high_hz = (
        (FMIN_HZ, FMAX_HZ) if range_check_available else (low_hz, high_hz)
    )
    candidates = np.arange(search_low_hz, search_high_hz + 0.5, 0.5)
    scores = np.zeros_like(candidates)
    weights = 0.0
    for harmonic in range(1, HARMONIC_COUNT + 1):
        target = candidates * harmonic
        valid = target < sample_rate / 2
        weight = 1.0 / math.sqrt(harmonic)
        scores[valid] += np.interp(target[valid], frequencies, magnitude) * weight
        weights += weight
    normalized_scores = scores / (weights * total)
    best_index = int(np.argmax(normalized_scores))
    best_score = float(normalized_scores[best_index])
    best_hz = float(candidates[best_index])
    range_tolerance = 2.0 ** (PITCH_RANGE_TOLERANCE_CENTS / 1200.0)
    in_range = (
        low_hz / range_tolerance <= best_hz <= high_hz * range_tolerance
        if range_check_available else True
    )

    periodicity = None
    if best_hz is not None:
        lag = sample_rate / best_hz
        # Require 1.5 cycles of signal-bearing data, not merely 1.5 periods
        # of a padded frame. This is especially important for low B.
        if active_samples >= PERIODICITY_MIN_CYCLES * lag:
            integer_lag = int(round(lag))
            offsets = range(max(1, integer_lag - 1), min(len(signal_x) - 2, integer_lag + 1) + 1)
            centered = signal_x - np.mean(signal_x)
            best_corr = -1.0
            for offset in offsets:
                left = centered[:-offset]
                right = centered[offset:]
                denominator = math.sqrt(float(np.dot(left, left) * np.dot(right, right))) + 1e-12
                best_corr = max(best_corr, float(np.dot(left, right)) / denominator)
            periodicity = max(0.0, best_corr)

    valid_periodicity = periodicity is not None and periodicity >= PERIODICITY_MIN
    valid_harmonics = best_score >= HARMONIC_SCORE_MIN
    return {
        "estimate_hz": best_hz,
        "harmonic_score": float(best_score),
        "periodicity": periodicity,
        "in_range": bool(in_range),
        "range_check_available": bool(range_check_available),
        "harmonic_valid": bool(valid_harmonics),
        "periodicity_valid": bool(valid_periodicity),
        "active_samples": active_samples,
        "valid": bool(in_range and valid_periodicity and valid_harmonics),
        "reason": "accepted" if in_range and valid_periodicity and valid_harmonics else (
            "outside_channel_pitch_range" if range_check_available and not in_range else
            "periodicity_unavailable_or_weak" if not valid_periodicity else "weak_harmonic_evidence"
        ),
        "range_hz": [low_hz, high_hz],
    }


def _make_ambiguous_crosstalk_fixture() -> tuple[np.ndarray, dict]:
    """D3 fret 5 leaks into G3, where the leaked pitch is also in-range."""
    spec = {
        "id": "ambiguous_d3_to_g3_crosstalk",
        "events": [{
            "channel": 3, "start_s": 0.20, "end_s": 1.05, "fret": 5,
            "label": "d3_fret5", "amplitude_scale": 1.0,
            "f0_hz": STRINGS[3]["open_hz"] * 2.0 ** (5.0 / 12.0),
        }],
        "noise_rms": 0.002,
        "crosstalk": 0.075,
    }
    return generate_sequence(spec)


def _fixtures() -> list[tuple[np.ndarray, dict]]:
    specs = sequence_specs()
    selected = [
        "single_low_b_onset_release",
        "low_b_to_e2_transition",
        "isolated_pick_transient",
        "adjacent_channel_crosstalk",
        "quiet_low_b_sustain",
        "same_channel_rearticulation",
        "seven_string_chord",
        "noise_only_negative_control",
    ]
    fixtures = []
    for fixture_id in selected:
        spec = next(item for item in specs if item["id"] == fixture_id)
        fixtures.append(generate_sequence(spec))
    fixtures.append(_make_ambiguous_crosstalk_fixture())
    return fixtures


def _evaluate_oracle_note_off(samples: np.ndarray, events: list[dict], channel: int) -> dict:
    """Measure the release state machine with note-on timing supplied independently."""
    event_rows = []
    for event in sorted(events, key=lambda row: row["start_s"]):
        active_at = event["start_s"] + 0.024  # three 8 ms frames after the known onset
        peak_rms = 0.0
        below = 0
        detected_at = None
        for end in range(HOP_SIZE, SAMPLE_COUNT + 1, HOP_SIZE):
            available = end / SAMPLE_RATE + GROUP_DELAY_S
            if available < active_at:
                continue
            if available > event["end_s"] + 0.20:
                break
            frame = samples[max(0, end - HOP_SIZE):end, channel].astype(np.float64)
            rms = float(np.sqrt(np.mean(frame * frame)))
            peak_rms = max(peak_rms, rms)
            release_threshold = max(RELEASE_RMS_FLOOR, peak_rms * RELEASE_FRACTION)
            below = below + 1 if rms < release_threshold else 0
            if below >= RELEASE_CONFIRM_FRAMES:
                detected_at = available
                break
        premature = detected_at is not None and detected_at < event["end_s"]
        matched = detected_at is not None and not premature
        event_rows.append({
            "label": event["label"],
            "detected": detected_at is not None,
            "matched": matched,
            "premature": premature,
            "available_time_s": detected_at,
            "latency_ms": (
                (detected_at - event["end_s"]) * 1000.0 if matched else None
            ),
        })
    tp = sum(row["matched"] for row in event_rows)
    fp = sum(row["premature"] for row in event_rows)
    fn = len(event_rows) - tp
    latencies = [row["latency_ms"] for row in event_rows if row["latency_ms"] is not None]
    return {
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "premature_release_count": fp,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "median_latency_ms": float(np.median(latencies)) if latencies else None,
        "p95_latency_ms": float(np.percentile(latencies, 95)) if latencies else None,
        "events": event_rows,
    }


def _evaluate_fixture(samples: np.ndarray, metadata: dict) -> dict:
    channel_rows = []
    for channel in range(7):
        events = metadata["events_by_channel"][channel]
        active = False
        below = 0
        frames = []
        activity_rows = []
        note_on_detections = []
        provisional_note_on_detections = []
        provisional_pending = False
        provisional_start_s = None
        below_candidate = 0
        previous_rms = 0.0
        peak_rms = 0.0
        note_off_detections = []
        candidate_trigger_count = 0
        truth_rms_values = []
        truth_frames_above_candidate_threshold = 0
        for end in range(HOP_SIZE, SAMPLE_COUNT + 1, HOP_SIZE):
            available = end / SAMPLE_RATE + GROUP_DELAY_S
            start_candidate = max(0, end - int(SAMPLE_RATE * 0.064))
            latest = samples[start_candidate:end, channel]
            rms = float(np.sqrt(np.mean(np.square(latest[-HOP_SIZE:].astype(np.float64)))))
            truth_active_now = _ground_truth_at(events, available) is not None
            if truth_active_now:
                truth_rms_values.append(rms)
                truth_frames_above_candidate_threshold += int(rms >= CANDIDATE_RMS_THRESHOLD)
            was_active = active
            if active:
                peak_rms = max(peak_rms, rms)
                release_threshold = max(RELEASE_RMS_FLOOR, peak_rms * RELEASE_FRACTION)
                below = below + 1 if rms < release_threshold else 0
            else:
                below = 0
            # Candidate validation is independent of the note-off state machine.
            if not active:
                below_candidate = below_candidate + 1 if rms < CANDIDATE_RMS_THRESHOLD else 0
                if provisional_pending and (
                    available - provisional_start_s > PROVISIONAL_MAX_WAIT_S or below_candidate >= 2
                ):
                    provisional_pending = False
                    provisional_start_s = None
            candidate_trigger = (
                not active
                and rms >= CANDIDATE_RMS_THRESHOLD
                and (
                    provisional_pending
                    or previous_rms <= 1e-9
                    or rms >= previous_rms * ONSET_RISE_RATIO
                )
            )
            if candidate_trigger:
                candidate_trigger_count += 1
                active = False
                for window_ms in WINDOW_MS:
                    count = int(SAMPLE_RATE * window_ms / 1000.0)
                    if end < count:
                        continue
                    segment = samples[end - count:end, channel]
                    evidence = estimate_harmonic_candidate(segment, channel)
                    frames.append({
                        "available_time_s": available,
                        "window_ms": window_ms,
                        "rms": rms,
                        "candidate": evidence,
                        "truth": _ground_truth_at(events, available),
                        "yin64_hz": yin_fft(samples[max(0, end - 2048):end, channel])
                            if end >= 2048 else None,
                    })
                    if evidence["harmonic_valid"] and evidence["in_range"] and not provisional_pending:
                        provisional_pending = True
                        provisional_start_s = available
                        provisional_note_on_detections.append({
                            "available_time_s": available,
                            "pitch_hz": evidence["estimate_hz"],
                            "window_ms": window_ms,
                            "harmonic_score": evidence["harmonic_score"],
                            "periodicity": evidence["periodicity"],
                        })
                    if evidence["valid"]:
                        active = True
                        provisional_pending = False
                        provisional_start_s = None
                        peak_rms = rms
                        note_on_detections.append({
                            "available_time_s": available,
                            "pitch_hz": evidence["estimate_hz"],
                            "window_ms": window_ms,
                            "harmonic_score": evidence["harmonic_score"],
                            "periodicity": evidence["periodicity"],
                        })
                        break
            elif active:
                frames.append({
                    "available_time_s": available,
                    "window_ms": None,
                    "rms": rms,
                    "candidate": None,
                    "truth": _ground_truth_at(events, available),
                    "yin64_hz": yin_fft(samples[max(0, end - 2048):end, channel])
                        if end >= 2048 else None,
                })
                if below >= RELEASE_CONFIRM_FRAMES:
                    active = False
                    note_off_detections.append({"available_time_s": available})
                    below = 0
                    peak_rms = 0.0
                    provisional_pending = False
                    provisional_start_s = None
                    below_candidate = 0

            if active and not was_active:
                # Record the exact accepted validator evidence on the rising edge.
                if not frames or frames[-1]["available_time_s"] != available:
                    frames.append({
                        "available_time_s": available, "window_ms": None, "rms": rms,
                        "candidate": None, "truth": _ground_truth_at(events, available),
                        "yin64_hz": yin_fft(samples[max(0, end - 2048):end, channel])
                            if end >= 2048 else None,
                    })
            activity_rows.append({
                "expected_active": _ground_truth_at(events, available) is not None,
                "detected_active": active,
            })
            previous_rms = rms

        event_rows = []
        ordered_events = sorted(events, key=lambda event: event["start_s"])
        matched_onsets = set()
        matched_provisionals = set()
        matched_releases = set()
        for index, event in enumerate(ordered_events):
            next_start = ordered_events[index + 1]["start_s"] if index + 1 < len(ordered_events) else float("inf")
            onset_candidates = [
                (detection_index, detection)
                for detection_index, detection in enumerate(note_on_detections)
                if detection_index not in matched_onsets
                and event["start_s"] <= detection["available_time_s"] < min(event["end_s"], next_start)
            ]
            matched_onset = None
            if onset_candidates:
                detection_index, matched_onset = onset_candidates[0]
                matched_onsets.add(detection_index)
            provisional_candidates = [
                (detection_index, detection)
                for detection_index, detection in enumerate(provisional_note_on_detections)
                if detection_index not in matched_provisionals
                and event["start_s"] <= detection["available_time_s"] < min(event["end_s"], next_start)
            ]
            matched_provisional = None
            if provisional_candidates:
                provisional_index, matched_provisional = provisional_candidates[0]
                matched_provisionals.add(provisional_index)
            release_candidates = [
                (detection_index, detection)
                for detection_index, detection in enumerate(note_off_detections)
                if detection_index not in matched_releases
                and event["end_s"] <= detection["available_time_s"] < next_start
            ]
            matched_release = release_candidates[0] if release_candidates else None
            if matched_release:
                matched_releases.add(matched_release[0])
            reference = next((
                row for row in frames
                if row["yin64_hz"] is not None
                and row["available_time_s"] >= event["start_s"] + 0.064
                and row["available_time_s"] < next_start
            ), None)
            event_rows.append({
                "label": event["label"],
                "provisional_onset_detected": matched_provisional is not None,
                "provisional_onset_delay_ms": (
                    (matched_provisional["available_time_s"] - event["start_s"]) * 1000.0
                    if matched_provisional else None
                ),
                "provisional_window_ms": matched_provisional["window_ms"] if matched_provisional else None,
                "provisional_pitch_hz": matched_provisional["pitch_hz"] if matched_provisional else None,
                "provisional_pitch_error_cents": (
                    _score_error_cents(matched_provisional["pitch_hz"], event["f0_hz"])
                    if matched_provisional else None
                ),
                "onset_detected": matched_onset is not None,
                "onset_delay_ms": (
                    (matched_onset["available_time_s"] - event["start_s"]) * 1000.0
                    if matched_onset else None
                ),
                "early_window_ms": matched_onset["window_ms"] if matched_onset else None,
                "early_pitch_hz": matched_onset["pitch_hz"] if matched_onset else None,
                "early_pitch_error_cents": (
                    _score_error_cents(matched_onset["pitch_hz"], event["f0_hz"])
                    if matched_onset else None
                ),
                "early_pitch_within_50_cents": (
                    abs(_score_error_cents(matched_onset["pitch_hz"], event["f0_hz"])) <= 50.0
                    if matched_onset else None
                ),
                "yin64_reference_hz": reference["yin64_hz"] if reference else None,
                "yin64_reference_time_s": reference["available_time_s"] if reference else None,
                "provisional_vs_yin64_cents": (
                    _score_error_cents(matched_provisional["pitch_hz"], reference["yin64_hz"])
                    if matched_provisional and reference else None
                ),
                "early_vs_yin64_cents": (
                    _score_error_cents(matched_onset["pitch_hz"], reference["yin64_hz"])
                    if matched_onset and reference else None
                ),
                "note_off_detected": matched_release is not None,
                "note_off_delay_ms": (
                    (matched_release[1]["available_time_s"] - event["end_s"]) * 1000.0
                    if matched_release else None
                ),
            })
        true_positive_provisionals = len(matched_provisionals)
        false_positive_provisionals = len(provisional_note_on_detections) - true_positive_provisionals
        false_negative_provisionals = len(ordered_events) - true_positive_provisionals
        true_positive_onsets = len(matched_onsets)
        false_positive_onsets = len(note_on_detections) - true_positive_onsets
        false_negative_onsets = len(ordered_events) - true_positive_onsets
        true_positive_releases = len(matched_releases)
        false_positive_releases = len(note_off_detections) - true_positive_releases
        false_negative_releases = len(ordered_events) - true_positive_releases
        channel_rows.append({
            "channel": channel,
            "channel_name": STRINGS[channel]["name"],
            "pitch_range_hz": list(channel_pitch_range(channel)),
            "events": event_rows,
            "note_on_detections": note_on_detections,
            "provisional_note_on_detections": provisional_note_on_detections,
            "note_off_detections": note_off_detections,
            "provisional_note_on": {
                "true_positives": true_positive_provisionals,
                "false_positives": false_positive_provisionals,
                "false_negatives": false_negative_provisionals,
                "precision": true_positive_provisionals / (true_positive_provisionals + false_positive_provisionals)
                    if true_positive_provisionals + false_positive_provisionals else None,
                "recall": true_positive_provisionals / (true_positive_provisionals + false_negative_provisionals)
                    if true_positive_provisionals + false_negative_provisionals else None,
                "median_latency_ms": float(np.median([
                    row["provisional_onset_delay_ms"] for row in event_rows
                    if row["provisional_onset_delay_ms"] is not None
                ])) if any(row["provisional_onset_delay_ms"] is not None for row in event_rows) else None,
                "p95_latency_ms": float(np.percentile([
                    row["provisional_onset_delay_ms"] for row in event_rows
                    if row["provisional_onset_delay_ms"] is not None
                ], 95)) if any(row["provisional_onset_delay_ms"] is not None for row in event_rows) else None,
            },
            "note_on": {
                "true_positives": true_positive_onsets,
                "false_positives": false_positive_onsets,
                "false_negatives": false_negative_onsets,
                "precision": true_positive_onsets / (true_positive_onsets + false_positive_onsets)
                    if true_positive_onsets + false_positive_onsets else None,
                "recall": true_positive_onsets / (true_positive_onsets + false_negative_onsets)
                    if true_positive_onsets + false_negative_onsets else None,
                "median_latency_ms": float(np.median([
                    row["onset_delay_ms"] for row in event_rows if row["onset_delay_ms"] is not None
                ])) if any(row["onset_delay_ms"] is not None for row in event_rows) else None,
                "p95_latency_ms": float(np.percentile([
                    row["onset_delay_ms"] for row in event_rows if row["onset_delay_ms"] is not None
                ], 95)) if any(row["onset_delay_ms"] is not None for row in event_rows) else None,
            },
            "note_off_oracle": _evaluate_oracle_note_off(samples, events, channel),
            "note_off": {
                "true_positives": true_positive_releases,
                "false_positives": false_positive_releases,
                "false_negatives": false_negative_releases,
                "precision": true_positive_releases / (true_positive_releases + false_positive_releases)
                    if true_positive_releases + false_positive_releases else None,
                "recall": true_positive_releases / (true_positive_releases + false_negative_releases)
                    if true_positive_releases + false_negative_releases else None,
                "median_latency_ms": float(np.median([
                    row["note_off_delay_ms"] for row in event_rows if row["note_off_delay_ms"] is not None
                ])) if any(row["note_off_delay_ms"] is not None for row in event_rows) else None,
                "p95_latency_ms": float(np.percentile([
                    row["note_off_delay_ms"] for row in event_rows if row["note_off_delay_ms"] is not None
                ], 95)) if any(row["note_off_delay_ms"] is not None for row in event_rows) else None,
            },
            "accepted_candidates": len(note_on_detections),
            "candidate_trigger_count": candidate_trigger_count,
            "ground_truth_active_frames": len(truth_rms_values),
            "ground_truth_frames_above_candidate_threshold": truth_frames_above_candidate_threshold,
            "ground_truth_candidate_threshold_coverage": (
                truth_frames_above_candidate_threshold / len(truth_rms_values)
                if truth_rms_values else None
            ),
            "ground_truth_median_frame_rms": (
                float(np.median(truth_rms_values)) if truth_rms_values else None
            ),
            "ground_truth_p95_frame_rms": (
                float(np.percentile(truth_rms_values, 95)) if truth_rms_values else None
            ),
            "ground_truth_peak_frame_rms": (
                float(np.max(truth_rms_values)) if truth_rms_values else None
            ),
            "harmonic_evidence_passes": sum(
                1 for row in frames if row["candidate"] is not None and row["candidate"].get("harmonic_valid", False)
            ),
            "periodicity_evidence_passes": sum(
                1 for row in frames if row["candidate"] is not None and row["candidate"].get("periodicity_valid", False)
            ),
            "joint_validator_passes": sum(
                1 for row in frames if row["candidate"] is not None and row["candidate"]["valid"]
            ),
            "rejected_candidates": sum(
                1 for row in frames if row["candidate"] is not None and not row["candidate"]["valid"]
            ),
            "missed_active_frame_rate": (
                sum(row["expected_active"] and not row["detected_active"] for row in activity_rows)
                / sum(row["expected_active"] for row in activity_rows)
                if any(row["expected_active"] for row in activity_rows) else None
            ),
            "false_active_frame_rate": (
                sum(not row["expected_active"] and row["detected_active"] for row in activity_rows)
                / sum(not row["expected_active"] for row in activity_rows)
                if any(not row["expected_active"] for row in activity_rows) else None
            ),
            "candidate_trace": frames,
        })
    return {"fixture_id": metadata["id"], "channels": channel_rows}


def _per_string_harmonic_reference() -> list[dict]:
    """Measure each string's clean isolated harmonic score as a normalization reference."""
    references = []
    for channel, string in enumerate(STRINGS):
        spec = {
            "id": f"harmonic_reference_string_{channel}",
            "events": [{
                "channel": channel, "start_s": 0.20, "end_s": 1.05,
                "fret": 0, "label": f"string_{channel}_open",
                "f0_hz": float(string["open_hz"]),
            }],
            "noise_rms": 0.002,
            "crosstalk": 0.0,
        }
        samples, _ = generate_sequence(spec)
        start = int(0.45 * SAMPLE_RATE)
        segment = samples[start:start + int(0.064 * SAMPLE_RATE), channel]
        evidence = estimate_harmonic_candidate(segment, channel)
        references.append({
            "channel": channel,
            "open_hz": float(string["open_hz"]),
            "reference_harmonic_score": evidence["harmonic_score"],
            "reference_pitch_hz": evidence["estimate_hz"],
            "reference_valid": evidence["valid"],
        })
    return references


def _per_string_normalization_sweep(rows: list[dict]) -> dict:
    """Compare absolute and solo-reference-normalized harmonic evidence gates."""
    references = _per_string_harmonic_reference()
    reference_by_channel = {
        row["channel"]: max(row["reference_harmonic_score"], 1e-9)
        for row in references
    }
    observations = []
    for fixture in rows:
        for channel in fixture["channels"]:
            trace = [
                frame for frame in channel["candidate_trace"]
                if frame["candidate"] is not None
                and frame["candidate"].get("periodicity_valid", False)
                and frame["candidate"].get("in_range", False)
            ]
            for event in channel["events"]:
                scores = [
                    frame["candidate"]["harmonic_score"] / reference_by_channel[channel["channel"]]
                    for frame in trace
                    if frame["truth"] is not None
                    and frame["truth"].get("label") == event["label"]
                ]
                observations.append({
                    "kind": "event", "channel": channel["channel"],
                    "fixture_id": fixture["fixture_id"], "label": event["label"],
                    "max_raw_score": max(
                        (frame["candidate"]["harmonic_score"] for frame in trace
                         if frame["truth"] is not None and frame["truth"].get("label") == event["label"]),
                        default=0.0,
                    ),
                    "max_normalized_score": max(scores, default=0.0),
                })
            negative = [
                frame for frame in trace if frame["truth"] is None
            ]
            if negative:
                observations.append({
                    "kind": "negative", "channel": channel["channel"],
                    "fixture_id": fixture["fixture_id"], "label": None,
                    "max_raw_score": max(frame["candidate"]["harmonic_score"] for frame in negative),
                    "max_normalized_score": max(
                        frame["candidate"]["harmonic_score"] / reference_by_channel[channel]
                        for frame in negative
                    ),
                })
    sweeps = []
    positives = [row for row in observations if row["kind"] == "event"]
    negatives = [row for row in observations if row["kind"] == "negative"]
    for threshold in (0.05, 0.075, 0.10, 0.15, 0.20, 0.30, 0.40):
        tp = sum(row["max_normalized_score"] >= threshold for row in positives)
        fp = sum(row["max_normalized_score"] >= threshold for row in negatives)
        sweeps.append({
            "normalized_threshold": threshold,
            "event_recall": tp / len(positives) if positives else None,
            "event_true_positives": tp,
            "event_count": len(positives),
            "negative_false_candidate_rate": fp / len(negatives) if negatives else None,
            "negative_false_candidates": fp,
            "negative_observations": len(negatives),
        })
    return {
        "reference_profile": references,
        "normalization_policy": "observed harmonic score divided by same-channel isolated open-string reference score",
        "observations": observations,
        "threshold_sweep": sweeps,
    }


def _candidate_persistence_sweep(rows: list[dict], references: list[dict]) -> list[dict]:
    """Compare 1/2/3 consecutive 8 ms harmonic-evidence hops on normalized traces."""
    reference_by_channel = {
        row["channel"]: max(row["reference_harmonic_score"], 1e-9)
        for row in references
    }
    observations = []
    hop_s = HOP_SIZE / SAMPLE_RATE
    for fixture in rows:
        for channel in fixture["channels"]:
            channel_index = channel["channel"]
            by_time = {}
            truth_by_time = {}
            for frame in channel["candidate_trace"]:
                candidate = frame["candidate"]
                if candidate is None or not candidate.get("in_range", False):
                    continue
                time_s = frame["available_time_s"]
                normalized = candidate["harmonic_score"] / reference_by_channel[channel_index]
                key_time = round(time_s, 6)
                by_time[key_time] = max(by_time.get(key_time, 0.0), normalized)
                truth_by_time[key_time] = frame["truth"]
            times = sorted(by_time)
            for event in channel["events"]:
                values = [
                    by_time[time_s] for time_s in times
                    if event["start_s"] <= time_s < event["end_s"]
                ]
                observations.append({
                    "kind": "event", "fixture_id": fixture["fixture_id"],
                    "channel": channel_index, "label": event["label"],
                    "times_s": [
                        time_s for time_s in times
                        if event["start_s"] <= time_s < event["end_s"]
                    ],
                    "scores": values,
                })
            negative_times = [
                time_s for time_s in times if truth_by_time[time_s] is None
            ]
            if negative_times:
                observations.append({
                    "kind": "negative", "fixture_id": fixture["fixture_id"],
                    "channel": channel_index, "label": None,
                    "times_s": negative_times,
                    "scores": [by_time[time_s] for time_s in negative_times],
                })

    results = []
    for threshold in (0.05, 0.10, 0.15, 0.20, 0.30):
        for required_hops in (1, 2, 3):
            event_hits = 0
            negative_hits = 0
            event_count = 0
            negative_count = 0
            for row in observations:
                run = 0
                hit = False
                previous_time = None
                for time_s, score in zip(row["times_s"], row["scores"]):
                    if score >= threshold and (
                        previous_time is None or abs(time_s - previous_time - hop_s) < 1e-5
                    ):
                        run += 1
                    elif score >= threshold:
                        run = 1
                    else:
                        run = 0
                    if run >= required_hops:
                        hit = True
                        break
                    previous_time = time_s
                if row["kind"] == "event":
                    event_count += 1
                    event_hits += int(hit)
                else:
                    negative_count += 1
                    negative_hits += int(hit)
            results.append({
                "normalized_harmonic_threshold": threshold,
                "required_consecutive_hops": required_hops,
                "event_recall": event_hits / event_count if event_count else None,
                "event_true_positives": event_hits,
                "event_count": event_count,
                "negative_false_candidate_rate": negative_hits / negative_count if negative_count else None,
                "negative_false_candidates": negative_hits,
                "negative_observations": negative_count,
            })
    return results


def _crosstalk_discriminator_sweep() -> list[dict]:
    """Stress amplitude/coherence leakage rule against quiet independent same-pitch notes."""
    rows = []
    source_channel, receiving_channel = 3, 4
    coupling = 0.075
    for independent_scale in (0.0, 0.05, 0.10, 0.20, 0.35, 0.50, 1.0):
        for phase_offset in (0.0, 0.5235987756, 1.0471975512, 1.5707963268, 2.0943951024):
            events = [{
                "channel": source_channel, "start_s": 0.20, "end_s": 1.05,
                "fret": 5, "label": "d3_fret5",
                "f0_hz": STRINGS[source_channel]["open_hz"] * 2.0 ** (5.0 / 12.0),
            }]
            if independent_scale > 0.0:
                events.append({
                    "channel": receiving_channel, "start_s": 0.20, "end_s": 1.05,
                    "fret": 0, "label": "independent_g3_open",
                    "f0_hz": STRINGS[receiving_channel]["open_hz"],
                    "phase_offset_rad": phase_offset,
                    "amplitude_scale": independent_scale,
                })
            spec = {
                "id": f"crosstalk_classifier_{int(independent_scale * 100):03d}_{int(phase_offset * 1000):04d}",
                "events": events, "noise_rms": 0.002, "crosstalk": coupling,
            }
            samples, _ = generate_sequence(spec)
            start, end = int(0.40 * SAMPLE_RATE), int(0.60 * SAMPLE_RATE)
            source = samples[start:end, source_channel].astype(np.float64)
            receiver = samples[start:end, receiving_channel].astype(np.float64)
            source_rms = float(np.sqrt(np.mean(source * source)))
            receiver_rms = float(np.sqrt(np.mean(receiver * receiver)))
            ratio = receiver_rms / (source_rms + 1e-12)
            correlation = float(np.corrcoef(source, receiver)[0, 1])
            rows.append({
                "independent_note_amplitude_scale": independent_scale,
                "independent_note_phase_offset_rad": phase_offset if independent_scale else None,
                "receiving_to_source_rms_ratio": ratio,
                "waveform_correlation": correlation,
                "would_reject_as_leak_at_ratio_15pct_corr_95pct": ratio <= 0.15 and correlation >= 0.95,
                "ground_truth_independent_note_present": independent_scale > 0.0,
            })
    return rows


def _evaluate_crosstalk_sweep() -> list[dict]:
    """Measure amplitude ratio and waveform coherence for in-range adjacent leakage."""
    rows = []
    source_channel = 3  # D3, fretted to the G3 open-string frequency.
    receiving_channel = 4  # G3.
    for coupling in (0.025, 0.05, 0.075, 0.10, 0.15, 0.25, 0.50):
        spec = {
            "id": f"d3_to_g3_coupling_{int(coupling * 1000):03d}",
            "events": [{
                "channel": source_channel, "start_s": 0.20, "end_s": 1.05,
                "fret": 5, "label": "d3_fret5",
                "f0_hz": STRINGS[source_channel]["open_hz"] * 2.0 ** (5.0 / 12.0),
            }],
            "noise_rms": 0.002,
            "crosstalk": coupling,
        }
        samples, _ = generate_sequence(spec)
        start = int(0.40 * SAMPLE_RATE)
        end = int(0.60 * SAMPLE_RATE)
        source = samples[start:end, source_channel].astype(np.float64)
        receiver = samples[start:end, receiving_channel].astype(np.float64)
        source_rms = float(np.sqrt(np.mean(source * source)))
        receiver_rms = float(np.sqrt(np.mean(receiver * receiver)))
        correlation = float(np.corrcoef(source, receiver)[0, 1])
        frame_count = HOP_SIZE
        frame_rms = [
            float(np.sqrt(np.mean(receiver[offset:offset + frame_count] ** 2)))
            for offset in range(0, len(receiver) - frame_count + 1, frame_count)
        ]
        peak_frame_rms = max(frame_rms, default=0.0)
        candidate = estimate_harmonic_candidate(
            samples[int(0.45 * SAMPLE_RATE):int(0.45 * SAMPLE_RATE) + int(0.064 * SAMPLE_RATE), receiving_channel],
            receiving_channel,
        )
        rows.append({
            "coupling_fraction": coupling,
            "source_channel": source_channel,
            "receiving_channel": receiving_channel,
            "source_rms": source_rms,
            "receiving_rms": receiver_rms,
            "receiving_to_source_rms_ratio": receiver_rms / (source_rms + 1e-12),
            "waveform_correlation": correlation,
            "peak_8ms_receiving_rms": peak_frame_rms,
            "crosses_candidate_rms_gate": peak_frame_rms >= CANDIDATE_RMS_THRESHOLD,
            "pitch_estimator_accepts_leak": bool(candidate.get("valid", False)),
            "harmonic_score": candidate.get("harmonic_score"),
            "periodicity": candidate.get("periodicity"),
            "estimated_pitch_hz": candidate.get("estimate_hz"),
            "pitch_in_receiving_channel_range": candidate.get("in_range", False),
        })
    # Independent same-pitch control: add a real G3-open signal with a
    # deliberately independent phase while the D3-fret-5 source also leaks
    # into G3. This tests whether correlation alone separates coupling from
    # a simultaneous legitimate note at the same pitch.
    independent_spec = {
        "id": "d3_to_g3_plus_independent_g3",
        "events": [
            {
                "channel": source_channel, "start_s": 0.20, "end_s": 1.05,
                "fret": 5, "label": "d3_fret5",
                "f0_hz": STRINGS[source_channel]["open_hz"] * 2.0 ** (5.0 / 12.0),
            },
            {
                "channel": receiving_channel, "start_s": 0.20, "end_s": 1.05,
                "fret": 0, "label": "independent_g3_open",
                "f0_hz": STRINGS[receiving_channel]["open_hz"],
                "phase_offset_rad": 1.0471975512,
            },
        ],
        "noise_rms": 0.002,
        "crosstalk": 0.075,
    }
    samples, _ = generate_sequence(independent_spec)
    start = int(0.40 * SAMPLE_RATE)
    end = int(0.60 * SAMPLE_RATE)
    source = samples[start:end, source_channel].astype(np.float64)
    receiver = samples[start:end, receiving_channel].astype(np.float64)
    source_rms = float(np.sqrt(np.mean(source * source)))
    receiver_rms = float(np.sqrt(np.mean(receiver * receiver)))
    correlation = float(np.corrcoef(source, receiver)[0, 1])
    frame_rms = [
        float(np.sqrt(np.mean(receiver[offset:offset + HOP_SIZE] ** 2)))
        for offset in range(0, len(receiver) - HOP_SIZE + 1, HOP_SIZE)
    ]
    candidate = estimate_harmonic_candidate(
        samples[int(0.45 * SAMPLE_RATE):int(0.45 * SAMPLE_RATE) + int(0.064 * SAMPLE_RATE), receiving_channel],
        receiving_channel,
    )
    rows.append({
        "case": "independent_same_pitch_note_control",
        "coupling_fraction": 0.075,
        "source_channel": source_channel,
        "receiving_channel": receiving_channel,
        "source_rms": source_rms,
        "receiving_rms": receiver_rms,
        "receiving_to_source_rms_ratio": receiver_rms / (source_rms + 1e-12),
        "waveform_correlation": correlation,
        "peak_8ms_receiving_rms": max(frame_rms, default=0.0),
        "crosses_candidate_rms_gate": max(frame_rms, default=0.0) >= CANDIDATE_RMS_THRESHOLD,
        "pitch_estimator_accepts_leak": bool(candidate.get("valid", False)),
        "harmonic_score": candidate.get("harmonic_score"),
        "periodicity": candidate.get("periodicity"),
        "estimated_pitch_hz": candidate.get("estimate_hz"),
        "pitch_in_receiving_channel_range": candidate.get("in_range", False),
    })
    return rows


def _harmonic_threshold_sweep(rows: list[dict]) -> list[dict]:
    """Compare confirmed-evidence coverage and negative-channel triggers by score threshold."""
    observations = []
    for fixture in rows:
        for channel in fixture["channels"]:
            traces = [
                frame for frame in channel["candidate_trace"]
                if frame["candidate"] is not None
                and frame["candidate"].get("periodicity_valid", False)
                and frame["candidate"].get("in_range", False)
            ]
            for event in channel["events"]:
                matching = [
                    frame["candidate"]["harmonic_score"] for frame in traces
                    if frame["truth"] is not None
                    and frame["truth"].get("label") == event["label"]
                ]
                observations.append({
                    "kind": "event",
                    "fixture_id": fixture["fixture_id"],
                    "channel": channel["channel"],
                    "label": event["label"],
                    "max_score": max(matching, default=0.0),
                })
            negative_scores = [
                frame["candidate"]["harmonic_score"] for frame in traces
                if frame["truth"] is None
            ]
            if negative_scores:
                observations.append({
                    "kind": "negative",
                    "fixture_id": fixture["fixture_id"],
                    "channel": channel["channel"],
                    "label": None,
                    "max_score": max(negative_scores),
                })
    thresholds = []
    for threshold in (0.002, 0.003, 0.004, 0.005, 0.006, 0.008, 0.010):
        positives = [row for row in observations if row["kind"] == "event"]
        negatives = [row for row in observations if row["kind"] == "negative"]
        tp = sum(row["max_score"] >= threshold for row in positives)
        fn = len(positives) - tp
        fp = sum(row["max_score"] >= threshold for row in negatives)
        thresholds.append({
            "harmonic_score_threshold": threshold,
            "event_true_positives": tp,
            "event_false_negatives": fn,
            "event_recall": tp / len(positives) if positives else None,
            "negative_channel_false_candidates": fp,
            "negative_channel_observations": len(negatives),
            "negative_channel_false_candidate_rate": fp / len(negatives) if negatives else None,
        })
    return thresholds


def _aggregate_event_metrics(rows: list[dict], event_type: str) -> dict:
    channels = [channel for fixture in rows for channel in fixture["channels"]]
    tp = sum(channel[event_type]["true_positives"] for channel in channels)
    fp = sum(channel[event_type]["false_positives"] for channel in channels)
    fn = sum(channel[event_type]["false_negatives"] for channel in channels)
    latency_key = (
        "provisional_onset_delay_ms" if event_type == "provisional_note_on"
        else "onset_delay_ms" if event_type == "note_on"
        else "note_off_delay_ms"
    )
    latencies = [
        event[latency_key]
        for channel in channels
        for event in channel["events"]
        if event[latency_key] is not None
    ]
    return {
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "median_latency_ms": float(np.median(latencies)) if latencies else None,
        "p95_latency_ms": float(np.percentile(latencies, 95)) if latencies else None,
    }


def _aggregate_oracle_note_off(rows: list[dict]) -> dict:
    channels = [channel for fixture in rows for channel in fixture["channels"]]
    metrics = [channel["note_off_oracle"] for channel in channels]
    tp = sum(row["true_positives"] for row in metrics)
    fp = sum(row["false_positives"] for row in metrics)
    fn = sum(row["false_negatives"] for row in metrics)
    latencies = [
        event["latency_ms"]
        for row in metrics for event in row["events"]
        if event["latency_ms"] is not None
    ]
    return {
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "premature_release_count": sum(row["premature_release_count"] for row in metrics),
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "median_latency_ms": float(np.median(latencies)) if latencies else None,
        "p95_latency_ms": float(np.percentile(latencies, 95)) if latencies else None,
    }


def _aggregate_pitch_metrics(rows: list[dict]) -> dict:
    events = [
        event
        for fixture in rows
        for channel in fixture["channels"]
        for event in channel["events"]
    ]
    provisional = [event for event in events if event["provisional_onset_detected"]]
    confirmed = [event for event in events if event["onset_detected"]]
    provisional_errors = [
        abs(event["provisional_pitch_error_cents"])
        for event in provisional if event["provisional_pitch_error_cents"] is not None
    ]
    provisional_yin = [
        abs(event["provisional_vs_yin64_cents"])
        for event in provisional if event["provisional_vs_yin64_cents"] is not None
    ]
    confirmed_errors = [
        abs(event["early_pitch_error_cents"])
        for event in confirmed if event["early_pitch_error_cents"] is not None
    ]
    confirmed_yin = [
        abs(event["early_vs_yin64_cents"])
        for event in confirmed if event["early_vs_yin64_cents"] is not None
    ]
    windows = [
        event["provisional_window_ms"] for event in provisional
        if event["provisional_window_ms"] is not None
    ]
    return {
        "provisional_events": len(provisional),
        "provisional_pitch_median_absolute_error_cents": (
            float(np.median(provisional_errors)) if provisional_errors else None
        ),
        "provisional_pitch_p95_absolute_error_cents": (
            float(np.percentile(provisional_errors, 95)) if provisional_errors else None
        ),
        "provisional_pitch_within_50_cents_rate": (
            sum(event["provisional_pitch_error_cents"] is not None
                and abs(event["provisional_pitch_error_cents"]) <= 50.0
                for event in provisional) / len(provisional) if provisional else None
        ),
        "provisional_vs_yin64_median_absolute_difference_cents": (
            float(np.median(provisional_yin)) if provisional_yin else None
        ),
        "provisional_vs_yin64_comparisons": len(provisional_yin),
        "confirmed_events": len(confirmed),
        "confirmed_pitch_median_absolute_error_cents": (
            float(np.median(confirmed_errors)) if confirmed_errors else None
        ),
        "confirmed_pitch_p95_absolute_error_cents": (
            float(np.percentile(confirmed_errors, 95)) if confirmed_errors else None
        ),
        "confirmed_vs_yin64_median_absolute_difference_cents": (
            float(np.median(confirmed_yin)) if confirmed_yin else None
        ),
        "confirmed_vs_yin64_comparisons": len(confirmed_yin),
        "median_provisional_analysis_window_ms": float(np.median(windows)) if windows else None,
    }

def _evaluate_acceptance(report: dict) -> dict:
    aggregate = report["aggregate"]
    quiet_fixture = next(row for row in report["fixtures"] if row["fixture_id"] == "quiet_low_b_sustain")
    quiet_channel = quiet_fixture["channels"][0]
    transient_fixture = next(row for row in report["fixtures"] if row["fixture_id"] == "isolated_pick_transient")
    transient_false_ons = sum(
        channel["provisional_note_on"]["false_positives"]
        for channel in transient_fixture["channels"]
    )
    measurements = {
        "provisional_note_on_precision": aggregate["provisional_note_on"]["precision"],
        "provisional_note_on_recall": aggregate["provisional_note_on"]["recall"],
        "provisional_note_on_p95_latency_ms": aggregate["provisional_note_on"]["p95_latency_ms"],
        "confirmed_pitch_error_abs_p95_cents": aggregate["early_pitch"]["confirmed_pitch_p95_absolute_error_cents"],
        "note_on_precision": aggregate["note_on_confirmed"]["precision"],
        "note_on_recall": aggregate["note_on_confirmed"]["recall"],
        "note_off_precision": aggregate["note_off_oracle"]["precision"],
        "note_off_recall": aggregate["note_off_oracle"]["recall"],
        "note_off_p95_latency_ms": aggregate["note_off_oracle"]["p95_latency_ms"],
        "end_to_end_note_off_precision": aggregate["note_off"]["precision"],
        "end_to_end_note_off_recall": aggregate["note_off"]["recall"],
        "quiet_note_missed_active_frame_rate": quiet_channel["missed_active_frame_rate"],
        "false_note_ons_on_isolated_transient": transient_false_ons,
    }
    targets = report["acceptance_targets"]
    checks = {
        "provisional_note_on_precision": measurements["provisional_note_on_precision"] is not None and measurements["provisional_note_on_precision"] >= targets["provisional_note_on_precision_min"],
        "provisional_note_on_recall": measurements["provisional_note_on_recall"] is not None and measurements["provisional_note_on_recall"] >= targets["provisional_note_on_recall_min"],
        "provisional_note_on_p95_latency": measurements["provisional_note_on_p95_latency_ms"] is not None and measurements["provisional_note_on_p95_latency_ms"] <= targets["provisional_note_on_p95_latency_ms_max"],
        "confirmed_pitch_error_p95": measurements["confirmed_pitch_error_abs_p95_cents"] is not None and measurements["confirmed_pitch_error_abs_p95_cents"] <= targets["confirmed_pitch_error_abs_p95_cents_max"],
        "note_on_precision": measurements["note_on_precision"] is not None and measurements["note_on_precision"] >= targets["note_on_precision_min"],
        "note_on_recall": measurements["note_on_recall"] is not None and measurements["note_on_recall"] >= targets["note_on_recall_min"],
        "note_off_precision": measurements["note_off_precision"] is not None and measurements["note_off_precision"] >= targets["note_off_precision_min"],
        "note_off_recall": measurements["note_off_recall"] is not None and measurements["note_off_recall"] >= targets["note_off_recall_min"],
        "note_off_p95_latency": measurements["note_off_p95_latency_ms"] is not None and measurements["note_off_p95_latency_ms"] <= targets["note_off_p95_latency_ms_max"],
        "quiet_note_missed_active_frames": measurements["quiet_note_missed_active_frame_rate"] is not None and measurements["quiet_note_missed_active_frame_rate"] <= targets["quiet_note_missed_active_frame_rate_max"],
        "isolated_transient_false_note_ons": measurements["false_note_ons_on_isolated_transient"] == targets["false_note_ons_on_isolated_transient"],
    }
    return {
        "status": "passed" if all(checks.values()) else "not_met",
        "checks": checks,
        "measurements": measurements,
    }


def run_study(report_path: Path) -> dict:
    rows = [_evaluate_fixture(samples, metadata) for samples, metadata in _fixtures()]
    report = {
        "status": "completed",
        "aggregate": {
            "early_pitch": _aggregate_pitch_metrics(rows),
            "provisional_note_on": _aggregate_event_metrics(rows, "provisional_note_on"),
            "note_on_confirmed": _aggregate_event_metrics(rows, "note_on"),
            "note_off": _aggregate_event_metrics(rows, "note_off"),
            "note_off_oracle": _aggregate_oracle_note_off(rows),
        },
        "evidence_class": "synthetic_note_validator_study",
        "sample_rate_hz": SAMPLE_RATE,
        "hop_samples": HOP_SIZE,
        "hop_ms": HOP_SIZE / SAMPLE_RATE * 1000.0,
        "adc_group_delay_us": GROUP_DELAY_S * 1e6,
        "window_ms": list(WINDOW_MS),
        "channel_pitch_range": {
            "policy": "open string through configured 24-semitone study span",
            "max_fret_semitones": MAX_FRET_SEMITONES,
        },
        "acceptance_targets": {
            "provisional_note_on_precision_min": 0.99,
            "provisional_note_on_recall_min": 0.99,
            "provisional_note_on_p95_latency_ms_max": 15.0,
            "confirmed_note_on_pitch_refinement_window_ms_max": 64.0,
            "confirmed_pitch_error_abs_p95_cents_max": 50.0,
            "note_on_precision_min": 0.99,
            "note_on_recall_min": 0.99,
            "note_off_precision_min": 0.99,
            "note_off_recall_min": 0.99,
            "note_off_p95_latency_ms_max": 50.0,
            "quiet_note_missed_active_frame_rate_max": 0.02,
            "false_note_ons_on_isolated_transient": 0,
            "status": "proposed_not_yet_met_or_physically_validated",
        },
        "validator": {
            "candidate_rms_threshold": CANDIDATE_RMS_THRESHOLD,
            "periodicity_min": PERIODICITY_MIN,
            "harmonic_score_min": HARMONIC_SCORE_MIN,
            "onset_rise_ratio": ONSET_RISE_RATIO,
            "periodicity_min_cycles": PERIODICITY_MIN_CYCLES,
            "note_off_rms_floor": RELEASE_RMS_FLOOR,
            "note_off_peak_fraction": RELEASE_FRACTION,
            "note_off_confirmation_frames": RELEASE_CONFIRM_FRAMES,
        },
        "fixtures": rows,
        "in_range_crosstalk_sweep": _evaluate_crosstalk_sweep(),
        "crosstalk_discriminator_sweep": _crosstalk_discriminator_sweep(),
        "per_string_harmonic_normalization": _per_string_normalization_sweep(rows),
        "candidate_persistence_sweep": _candidate_persistence_sweep(
            rows, _per_string_harmonic_reference()
        ),
        "harmonic_threshold_sweep": _harmonic_threshold_sweep(rows),
        "limitations": [
            "All signals are deterministic synthetic fixtures; no physical pickup recordings are used.",
            "The 24-semitone channel range is a study bound, not a confirmed playable fret range.",
            "The 1 ms 3 kHz transient is a controlled stressor, not a measured pick waveform.",
            "Pitch plausibility rejects out-of-range leakage but cannot reject leakage whose pitch is also valid on the receiving string.",
            "The in-range crosstalk sweep is a synthetic coupling/amplitude/coherence diagnostic, not a selected production discriminator or calibrated threshold.",
            "The 64 ms YIN estimate is a comparison reference, not ground truth; both estimates are separately scored against the synthetic event frequency.",
            "Note-off uses a separate RMS state machine and is measured independently from candidate validation.",
            "Host execution does not establish Teensy execution time or physical sensor/crosstalk behavior.",
        ],
    }
    report["acceptance_evaluation"] = _evaluate_acceptance(report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=Path("artifacts/note-validator-study.json"))
    args = parser.parse_args()
    report = run_study(args.report)
    summary = {
        "status": report["status"],
        "fixtures": len(report["fixtures"]),
        "window_ms": report["window_ms"],
        "report": str(args.report),
    }
    print(json.dumps(summary, indent=2))
