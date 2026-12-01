#!/usr/bin/env python3
"""Synthetic Standard MIDI File -> seven-string pickup -> captured MIDI round trip.

This exercises the current Python note-validator model. It is not a firmware
MIDI test: firmware currently stops after ADC frame acquisition/decoding.
"""
from __future__ import annotations

import argparse
import json
import math
import struct
from collections import defaultdict, deque
from pathlib import Path

import numpy as np

from note_validator import _evaluate_fixture
from pitch_benchmark import GROUP_DELAY_S, SAMPLE_RATE, STRINGS
from temporal_benchmark import generate_sequence

PPQ = 480
DEFAULT_TEMPO_US = 500_000
MAX_FRET = 24
NOTE_ON_MATCH_WINDOW_S = 0.250


def _read_vlq(data: bytes, offset: int) -> tuple[int, int]:
    value = 0
    for _ in range(4):
        if offset >= len(data):
            raise ValueError("truncated MIDI variable-length quantity")
        byte = data[offset]
        offset += 1
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            return value, offset
    raise ValueError("invalid MIDI variable-length quantity")


def _write_vlq(value: int) -> bytes:
    if value < 0:
        raise ValueError("MIDI delta time cannot be negative")
    buffer = value & 0x7F
    value >>= 7
    while value:
        buffer <<= 8
        buffer |= ((value & 0x7F) | 0x80)
        value >>= 7
    result = bytearray()
    while True:
        result.append(buffer & 0xFF)
        if buffer & 0x80:
            buffer >>= 8
        else:
            break
    return bytes(result)


def parse_smf(data: bytes) -> list[dict]:
    """Parse format-0/1 PPQ MIDI note events and tempo changes."""
    if len(data) < 14 or data[:4] != b"MThd":
        raise ValueError("input is not a Standard MIDI File")
    header_length = struct.unpack_from(">I", data, 4)[0]
    if header_length < 6 or len(data) < 8 + header_length:
        raise ValueError("invalid MIDI header")
    fmt, track_count, division = struct.unpack_from(">HHH", data, 8)
    if fmt not in (0, 1):
        raise ValueError("only MIDI format 0 and 1 are supported")
    if division & 0x8000 or division == 0:
        raise ValueError("SMPTE or zero MIDI time division is not supported")
    ppq = division
    offset = 8 + header_length
    raw_events: list[tuple[int, int, int, dict]] = []
    sequence = 0
    for track_index in range(track_count):
        if data[offset:offset + 4] != b"MTrk" or offset + 8 > len(data):
            raise ValueError("missing or truncated MIDI track chunk")
        length = struct.unpack_from(">I", data, offset + 4)[0]
        track = data[offset + 8:offset + 8 + length]
        if len(track) != length:
            raise ValueError("truncated MIDI track data")
        offset += 8 + length
        pos = tick = 0
        running_status = None
        while pos < len(track):
            delta, pos = _read_vlq(track, pos)
            tick += delta
            if pos >= len(track):
                raise ValueError("truncated MIDI event")
            status = track[pos]
            if status & 0x80:
                pos += 1
                if status < 0xF0:
                    running_status = status
            else:
                if running_status is None:
                    raise ValueError("running-status event without prior channel status")
                status = running_status
            if status == 0xFF:
                if pos >= len(track):
                    raise ValueError("truncated MIDI meta event")
                meta_type = track[pos]
                pos += 1
                size, pos = _read_vlq(track, pos)
                payload = track[pos:pos + size]
                if len(payload) != size:
                    raise ValueError("truncated MIDI meta payload")
                pos += size
                if meta_type == 0x51 and size == 3:
                    tempo = int.from_bytes(payload, "big")
                    if tempo:
                        raw_events.append((tick, 0, sequence, {"type": "tempo", "tempo": tempo}))
                        sequence += 1
                if meta_type == 0x2F:
                    break
                continue
            if status in (0xF0, 0xF7):
                size, pos = _read_vlq(track, pos)
                pos += size
                running_status = None
                continue
            if status >= 0xF0:
                raise ValueError(f"unsupported system event 0x{status:02x}")
            kind = status & 0xF0
            channel = status & 0x0F
            size = 1 if kind in (0xC0, 0xD0) else 2
            if pos + size > len(track):
                raise ValueError("truncated MIDI channel event")
            first = track[pos]
            second = track[pos + 1] if size == 2 else 0
            pos += size
            if kind == 0x90 and second > 0:
                event = {"type": "on", "channel": channel, "pitch": first, "velocity": second}
            elif kind == 0x80 or (kind == 0x90 and second == 0):
                event = {"type": "off", "channel": channel, "pitch": first, "velocity": second}
            else:
                continue
            raw_events.append((tick, 1, sequence, event))
            sequence += 1

    # Tempo events at a tick take effect at that tick. Integrate the global
    # tempo map once, then convert all track events onto the same time axis.
    raw_events.sort(key=lambda row: (row[0], row[1], row[2]))
    tempo_segments = [(0, DEFAULT_TEMPO_US, 0.0)]
    current_tick = 0
    current_tempo = DEFAULT_TEMPO_US
    current_seconds = 0.0
    for tick, _, _, event in raw_events:
        if event["type"] != "tempo" or tick == current_tick and current_tempo == event["tempo"]:
            continue
        current_seconds += (tick - current_tick) * current_tempo / (ppq * 1_000_000.0)
        current_tick = tick
        current_tempo = event["tempo"]
        tempo_segments.append((current_tick, current_tempo, current_seconds))

    def tick_to_seconds(tick: int) -> float:
        segment = tempo_segments[0]
        for candidate in tempo_segments[1:]:
            if candidate[0] > tick:
                break
            segment = candidate
        start_tick, tempo, start_seconds = segment
        return start_seconds + (tick - start_tick) * tempo / (ppq * 1_000_000.0)

    active: dict[tuple[int, int], deque] = defaultdict(deque)
    notes = []
    for tick, _, _, event in raw_events:
        if event["type"] == "tempo":
            continue
        key = (event["channel"], event["pitch"])
        seconds = tick_to_seconds(tick)
        if event["type"] == "on":
            active[key].append((seconds, event["velocity"]))
        elif active[key]:
            start, velocity = active[key].popleft()
            notes.append({
                "channel": key[0], "pitch": key[1], "velocity": velocity,
                "start_s": start, "end_s": seconds,
            })
        else:
            raise ValueError(f"note-off without note-on: channel {key[0]}, pitch {key[1]}")
    dangling = [key for key, queue in active.items() if queue]
    if dangling:
        raise ValueError(f"unclosed MIDI notes: {dangling}")
    return sorted(notes, key=lambda row: (row["start_s"], row["channel"], row["pitch"]))


def encode_smf(notes: list[dict], *, ppq: int = PPQ) -> bytes:
    """Serialize note events as a format-0 SMF with a fixed 120 BPM tempo."""
    events = [(0, 0, b"\xff\x51\x03" + DEFAULT_TEMPO_US.to_bytes(3, "big"))]
    order = 1
    for note in notes:
        channel = int(note["channel"])
        pitch = int(note["pitch"])
        velocity = int(note["velocity"])
        if not 0 <= channel <= 15 or not 0 <= pitch <= 127 or not 1 <= velocity <= 127:
            raise ValueError("MIDI channel, pitch, or velocity out of range")
        start_tick = max(0, round(float(note["start_s"]) * ppq * 2.0))
        end_tick = max(start_tick + 1, round(float(note["end_s"]) * ppq * 2.0))
        events.append((start_tick, 2, bytes((0x90 | channel, pitch, velocity)))
        events.append((end_tick, 1, bytes((0x80 | channel, pitch, 0))))
        order += 1
    events.sort(key=lambda row: (row[0], row[1]))
    track = bytearray()
    previous_tick = 0
    for tick, _, payload in events:
        track.extend(_write_vlq(tick - previous_tick))
        track.extend(payload)
        previous_tick = tick
    track.extend(b"\x00\xff\x2f\x00")
    header = b"MThd" + struct.pack(">IHHH", 6, 0, 1, ppq)
    return header + b"MTrk" + struct.pack(">I", len(track)) + bytes(track)


def _midi_pitch_to_string(pitch: int, channel: int) -> tuple[int, float]:
    if not 0 <= channel < 7:
        raise ValueError(
            f"MIDI channel {channel + 1} has no string mapping; use channels 1-7"
        )
    open_pitch = int(round(69.0 + 12.0 * math.log2(STRINGS[channel]["open_hz"] / 440.0)))
    fret = pitch - open_pitch
    if not 0 <= fret <= MAX_FRET:
        raise ValueError(
            f"pitch {pitch} is outside {STRINGS[channel]['name']} open-to-{MAX_FRET}-fret range"
        )
    frequency = 440.0 * (2.0 ** ((pitch - 69.0) / 12.0))
    return fret, frequency


def midi_to_signal(notes: list[dict]) -> tuple[np.ndarray, dict]:
    """Render mapped MIDI notes through the existing 32 kSPS ADC/front-end model."""
    if not notes:
        raise ValueError("MIDI input contains no paired note events")
    events = []
    occupied: dict[int, list[tuple[float, float]]] = defaultdict(list)
    for index, note in enumerate(notes):
        channel = int(note["channel"])
        pitch = int(note["pitch"])
        fret, frequency = _midi_pitch_to_string(pitch, channel)
        start, end = float(note["start_s"]), float(note["end_s"])
        if start < 0 or end <= start:
            raise ValueError("MIDI note duration must be positive")
        if end > 1.42:
            raise ValueError("MIDI fixture exceeds the 1.5 s synthetic capture duration")
        if any(start < other_end and end > other_start for other_start, other_end in occupied[channel]):
            raise ValueError(f"overlapping notes on monophonic string channel {channel + 1}")
        occupied[channel].append((start, end))
        events.append({
            "channel": channel, "start_s": start, "end_s": end,
            "fret": fret, "label": f"midi_{index}",
            "amplitude_scale": float(note["velocity"]) / 100.0,
            "f0_hz": frequency,
        })
    spec = {"id": "midi_round_trip_input", "events": events, "noise_rms": 0.002, "crosstalk": 0.0}
    return generate_sequence(spec)


def _velocity_from_samples(samples: np.ndarray, channel: int, start_s: float, end_s: float) -> int:
    first = max(0, int(start_s * SAMPLE_RATE))
    last = min(len(samples), int(end_s * SAMPLE_RATE))
    width = int(0.008 * SAMPLE_RATE)
    if last <= first:
        return 80
    rms_values = [
        float(np.sqrt(np.mean(np.square(samples[pos:min(pos + width, last), channel], dtype=np.float64))))
        for pos in range(first, last, width)
        if min(pos + width, last) - pos >= width // 2
    ]
    peak = max(rms_values, default=0.0)
    # Synthetic calibration: the reference renderer's full-scale sustained
    # harmonic stack is approximately 0.13 RMS at velocity 100.
    return int(np.clip(round(peak / 0.13 * 100.0), 1, 127))


def detect_and_capture_midi(samples: np.ndarray, metadata: dict) -> tuple[list[dict], dict]:
    """Run the existing validator and serialize its detected note edges."""
    report = _evaluate_fixture(samples, metadata)
    captured = []
    for channel_row in report["channels"]:
        channel = channel_row["channel"]
        detections = []
        for detection in channel_row["note_on_detections"]:
            detections.append((detection["available_time_s"], "on", detection["pitch_hz"]))
        for detection in channel_row["note_off_detections"]:
            detections.append((detection["available_time_s"], "off", None))
        detections.sort(key=lambda row: (row[0], 0 if row[1] == "off" else 1))
        active = deque()
        for time_s, kind, frequency in detections:
            if kind == "on":
                midi_pitch = int(round(69.0 + 12.0 * math.log2(frequency / 440.0)))
                active.append((time_s, midi_pitch))
            elif active:
                start_s, midi_pitch = active.popleft()
                captured.append({
                    "channel": channel, "pitch": midi_pitch,
                    "start_s": start_s, "end_s": max(start_s + 0.001, time_s),
                    "velocity": _velocity_from_samples(samples, channel, start_s, time_s),
                })
        # Do not fabricate note-off events for notes that never released.
        # Such detections are recorded as incomplete rather than serialized.
    captured.sort(key=lambda row: (row["start_s"], row["channel"], row["pitch"]))
    diagnostics = {
        "validator": report,
        "unclosed_detected_notes": sum(
            len(row["note_on_detections"]) - min(len(row["note_on_detections"]), len(row["note_off_detections"]))
            for row in report["channels"]
        ),
    }
    return captured, diagnostics


def _match_notes(reference: list[dict], captured: list[dict]) -> dict:
    unmatched = set(range(len(reference)))
    matches = []
    false_positive = 0
    for detected_index, detected in enumerate(captured):
        candidates = []
        for reference_index in unmatched:
            expected = reference[reference_index]
            if expected["channel"] != detected["channel"]:
                continue
            pitch_error = 1200.0 * math.log2(
                (440.0 * 2.0 ** ((detected["pitch"] - 69) / 12.0))
                / (440.0 * 2.0 ** ((expected["pitch"] - 69) / 12.0))
            )
            onset_delta = detected["start_s"] - expected["start_s"]
            if abs(pitch_error) <= 100.0 and -0.050 <= onset_delta <= NOTE_ON_MATCH_WINDOW_S:
                candidates.append((abs(onset_delta), reference_index, pitch_error))
        if not candidates:
            false_positive += 1
            continue
        _, reference_index, pitch_error = min(candidates)
        unmatched.remove(reference_index)
        expected = reference[reference_index]
        matches.append({
            "reference_index": reference_index,
            "captured_index": detected_index,
            "channel": detected["channel"],
            "pitch_error_cents": pitch_error,
            "note_on_latency_ms": (detected["start_s"] - expected["start_s"]) * 1000.0,
            "note_off_latency_ms": (detected["end_s"] - expected["end_s"]) * 1000.0,
            "velocity_error": detected["velocity"] - expected["velocity"],
        })
    tp = len(matches)
    fn = len(unmatched)
    on_latencies = [row["note_on_latency_ms"] for row in matches]
    off_latencies = [row["note_off_latency_ms"] for row in matches]
    pitch_errors = [abs(row["pitch_error_cents"]) for row in matches]
    velocity_errors = [abs(row["velocity_error"]) for row in matches]
    return {
        "reference_note_count": len(reference),
        "captured_note_count": len(captured),
        "true_positives": tp,
        "false_positives": false_positive,
        "false_negatives": fn,
        "precision": tp / (tp + false_positive) if tp + false_positive else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "matches": matches,
        "pitch_error_abs_median_cents": float(np.median(pitch_errors)) if pitch_errors else None,
        "pitch_error_abs_p95_cents": float(np.percentile(pitch_errors, 95)) if pitch_errors else None,
        "note_on_latency_median_ms": float(np.median(on_latencies)) if on_latencies else None,
        "note_on_latency_p95_ms": float(np.percentile(on_latencies, 95)) if on_latencies else None,
        "note_off_latency_median_ms": float(np.median(off_latencies)) if off_latencies else None,
        "note_off_latency_p95_ms": float(np.percentile(off_latencies, 95)) if off_latencies else None,
        "velocity_error_abs_median": float(np.median(velocity_errors)) if velocity_errors else None,
    }


def run_round_trip(input_midi: Path, output_midi: Path, report_path: Path) -> dict:
    reference = parse_smf(input_midi.read_bytes())
    samples, metadata = midi_to_signal(reference)
    captured, diagnostics = detect_and_capture_midi(samples, metadata)
    # The capture is serialized, then parsed again before scoring. This tests
    # the actual SMF writer/reader boundary rather than comparing Python lists.
    output_midi.parent.mkdir(parents=True, exist_ok=True)
    output_midi.write_bytes(encode_smf(captured))
    decoded_capture = parse_smf(output_midi.read_bytes())
    metrics = _match_notes(reference, decoded_capture)
    report = {
        "status": "completed",
        "evidence_class": "synthetic_host_validator_round_trip",
        "input_midi": str(input_midi),
        "output_midi": str(output_midi),
        "sample_rate_hz": SAMPLE_RATE,
        "adc_group_delay_us": GROUP_DELAY_S * 1e6,
        "string_channel_mapping": "MIDI channels 1-7 map to strings B1, E2, A2, D3, G3, B3, E4",
        "reference_notes": reference,
        "captured_notes": decoded_capture,
        "metrics": metrics,
        "validator_unclosed_notes": diagnostics["unclosed_detected_notes"],
        "limitations": [
            "This is a host-side synthetic round trip through the current Python note validator, not a firmware MIDI integration test.",
            "Firmware currently acquires and decodes ADS131M08 frames; pitch tracking and MIDI output are not implemented in firmware.",
            "Input MIDI channels 1-7 explicitly identify the seven physical strings; arbitrary guitar-string assignment is not inferred.",
            "Each physical string is monophonic; overlapping notes on one input channel are rejected.",
            "The signal renderer is a controlled harmonic-string approximation, not a measured string, pickup, sensor, or amplifier model.",
            "Velocity is estimated from synthetic channel RMS using a documented linear calibration; this is not a validated playing-dynamics model.",
            "The current validator's misses and false candidates are retained in precision/recall; the harness does not force a passing score.",
        ],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_midi", type=Path, help="SMF input; MIDI channels 1-7 identify strings")
    parser.add_argument("--output-midi", type=Path, default=Path("artifacts/midi-round-trip/captured.mid"))
    parser.add_argument("--report", type=Path, default=Path("artifacts/midi-round-trip/report.json"))
    args = parser.parse_args()
    report = run_round_trip(args.input_midi, args.output_midi, args.report)
    print(json.dumps({
        "status": report["status"],
        "metrics": report["metrics"],
        "report": str(args.report),
        "captured_midi": str(args.output_midi),
    }, indent=2))


if __name__ == "__main__":
    main()
