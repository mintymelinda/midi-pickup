#!/usr/bin/env python3
"""Paired ADS131M08 / ADS9324 seven-string synthetic signal-path benchmark.

ADS9324 inputs are quantized at 1 MSPS to signed 16-bit SAR codes, then
processed in integer OSR32 blocks. Both 16-bit and 24-bit output words are
compared. Because TI's OSR SNR table does not identify DOUT_LENGTH, the
comparison crosses both output widths with both plausible table-width noise
calibrations. The source corpus remains band-limited to 32 kS/s; interpolation
to 1 MSPS does not invent content above its 16 kHz Nyquist limit.

This is a comparative synthetic model, not a device macromodel or measurement.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from ads9324_quantization import (
    ADS9324_RANGE_V, ADS9324_SAR_BITS, block_average_codes,
    block_average_noise_budget, decode_twos_complement, quantize_twos_complement,
)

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
ADS9324_BOXCAR_DELAY_S = (ADS9324_OSR - 1) / (2 * ADS9324_INPUT_RATE)
ADS9324_ANALOG_PHASE_DELAY_S = 6.2e-6  # TI typical low-bandwidth analog-filter phase delay
ADS9324_DELAY_S = ADS9324_BOXCAR_DELAY_S + ADS9324_ANALOG_PHASE_DELAY_S
ADS131_NOISE_VRMS = 21.31e-6
ADS9324_NOISE_BUDGETS = {
    bits: block_average_noise_budget(
        ADS9324_RANGE_V, ADS9324_OSR, 96.7, 87.5, table_output_bits=bits
    )
    for bits in (16, 24)
}
SIGNAL_PEAK_VOLTS = 1.2
HOP_MS = 8.0


def ads9324_path(raw: np.ndarray, seed: int, output_bits: int = 24,
                 snr_table_output_bits: int = 24) -> np.ndarray:
    """Simulate 1 MSPS SAR codes followed by integer OSR32 block averaging.

    The source is band-limited to 32 kS/s. Rev A and the first-order 25.5 kHz
    analog responses are applied at source bandwidth, then the waveform is
    interpolated onto the ADC's 1 MSPS conversion grid. Each conversion gets
    independent analog noise and is quantized to signed 16-bit SAR code.
    Groups of 32 integer codes are accumulated and encoded as 16- or 24-bit
    output words. The noise calibration is selected independently so both
    possible DOUT_LENGTH interpretations of TI's SNR table can be compared.
    """
    if output_bits not in (16, 24) or snr_table_output_bits not in (16, 24):
        raise ValueError("ADS9324 output_bits and snr_table_output_bits must be 16 or 24")
    noise_budget = ADS9324_NOISE_BUDGETS[snr_table_output_bits]
    sample_noise_vrms = noise_budget["independent_analog_noise_per_conversion_vrms"]
    correlated_noise_vrms = noise_budget["correlated_noise_per_block_vrms"]
    count = len(raw)
    fft_count = 4 * count
    frequency = np.fft.rfftfreq(fft_count, d=1.0 / SOURCE_RATE)
    hp = 1j * frequency / (1j * frequency + 0.6337)
    external_lp = 1.0 / (1.0 + 1j * frequency / 8067.0)
    internal_lp = 1.0 / (1.0 + 1j * frequency / 25_500.0)
    transfer = hp * external_lp * internal_lp
    spectrum = np.fft.rfft(raw, n=fft_count, axis=0)
    filtered = np.fft.irfft(spectrum * transfer[:, None], n=fft_count, axis=0)[:count]

    conversion_count = int(round(count * ADS9324_INPUT_RATE / SOURCE_RATE))
    conversion_count -= conversion_count % ADS9324_OSR
    input_t = np.arange(conversion_count, dtype=np.float64) / ADS9324_INPUT_RATE
    source_t = np.arange(count, dtype=np.float64) / SOURCE_RATE
    rng = np.random.default_rng(seed)
    output = np.empty((conversion_count // ADS9324_OSR, raw.shape[1]), dtype=np.float32)
    for channel in range(raw.shape[1]):
        source_volts = filtered[:, channel] * SIGNAL_PEAK_VOLTS
        conversions_v = np.interp(input_t, source_t, source_volts)
        white_noise = rng.normal(0.0, sample_noise_vrms, conversion_count)
        block_noise = rng.normal(
            0.0, correlated_noise_vrms, conversion_count // ADS9324_OSR
        )
        conversions_v += white_noise + np.repeat(block_noise, ADS9324_OSR)
        sar_codes = quantize_twos_complement(conversions_v, ADS9324_RANGE_V, ADS9324_SAR_BITS)
        averaged_codes = block_average_codes(sar_codes, osr=ADS9324_OSR, output_bits=output_bits)
        output_volts = decode_twos_complement(averaged_codes, ADS9324_RANGE_V, output_bits)
        output[:, channel] = (output_volts / SIGNAL_PEAK_VOLTS).astype(np.float32)
    return output


def ads131_path(raw: np.ndarray, seed: int) -> np.ndarray:
    """Rev A + sinc^3 response with explicit signed 24-bit output quantization."""
    from pitch_benchmark import apply_front_end_and_adc
    filtered = apply_front_end_and_adc(raw).astype(np.float64)
    rng = np.random.default_rng(seed)
    volts = filtered * SIGNAL_PEAK_VOLTS
    volts += rng.normal(0.0, ADS131_NOISE_VRMS, filtered.shape)
    codes = quantize_twos_complement(volts, SIGNAL_PEAK_VOLTS, 24)
    decoded = decode_twos_complement(codes, SIGNAL_PEAK_VOLTS, 24)
    return (decoded / SIGNAL_PEAK_VOLTS).astype(np.float32)


def _paths(raw: np.ndarray, seed: int) -> dict:
    common_ads9324 = {
        "rate": ADS9324_RATE, "delay": ADS9324_DELAY_S,
        "window": ADS9324_WINDOW, "temporal_window": ADS9324_TEMPORAL_WINDOW,
        "hop": 250,
    }
    paths = {
        "ADS131M08": {
            "samples": ads131_path(raw, seed), "rate": ADS131_RATE,
            "delay": ADS131_DELAY_S, "window": ADS131_WINDOW,
            "temporal_window": ADS131_TEMPORAL_WINDOW, "hop": 256,
        },
    }
    for table_bits in (16, 24):
        for output_bits in (16, 24):
            candidate = f"ADS9324-{output_bits}bit-output-SNR{table_bits}bit-assumption"
            paths[candidate] = {
                "samples": ads9324_path(
                    raw, seed + 1, output_bits=output_bits,
                    snr_table_output_bits=table_bits,
                ),
                **common_ads9324,
            }
    return paths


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
            was_active = active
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
            rising_edge = active and not was_active
            falling_edge = was_active and not active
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
                           "rising_edge": rising_edge, "falling_edge": falling_edge,
                           "expected_active": truth_activity is not None,
                           "pitch_truth": truth_pitch is not None, "trackers": trackers})
        scored = [f for f in frames if f["expected_active"]]
        false = [f for f in frames if not f["expected_active"]]
        onset_delays, release_delays = [], []
        ordered_events = sorted(events, key=lambda event: event["start_s"])
        for event_index, event in enumerate(ordered_events):
            next_start = (
                ordered_events[event_index + 1]["start_s"]
                if event_index + 1 < len(ordered_events) else float("inf")
            )
            detected_onset = next((
                f for f in frames if f["rising_edge"]
                and event["start_s"] <= f["available_time_s"] < next_start
            ), None)
            detected_release = next((
                f for f in frames if f["falling_edge"]
                and event["end_s"] <= f["available_time_s"] < next_start
            ), None)
            if detected_onset:
                onset_delays.append((detected_onset["available_time_s"] - event["start_s"]) * 1000)
            if detected_release:
                release_delays.append((detected_release["available_time_s"] - event["end_s"]) * 1000)
        false_onset_edges = [
            f for f in frames if f["rising_edge"] and not f["expected_active"]
        ]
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
            "detected_onset_events": len(onset_delays),
            "missed_onset_events": len(events) - len(onset_delays),
            "false_onset_edges": len(false_onset_edges),
            "detected_release_events": len(release_delays),
            "missed_release_events": len(events) - len(release_delays),
            "median_onset_delay_ms": float(np.median(onset_delays)) if onset_delays else None,
            "median_release_delay_ms": float(np.median(release_delays)) if release_delays else None,
            "pitch": pitch,
        })
    return {"channels": channels}


def run(output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    results = {"schema_version": 3, "evidence_class": "synthetic_comparative_model",
               "source_rate_hz": SOURCE_RATE, "paths": {}, "fixtures": [], "temporal": [],
               "model": {
                   "ADS131M08": {
                       "rate_hz": ADS131_RATE, "group_delay_us": ADS131_DELAY_S * 1e6,
                       "noise_vrms": ADS131_NOISE_VRMS, "output_bits": 24,
                       "full_scale_v": SIGNAL_PEAK_VOLTS,
                       "filter": "existing Rev A + sinc^3 OSR128",
                       "quantization": "signed 24-bit two's-complement, nearest-even, saturating",
                   },
                   "ADS9324": {
                       "sar_bits": ADS9324_SAR_BITS, "input_range_v_peak": ADS9324_RANGE_V,
                       "input_rate_hz": ADS9324_INPUT_RATE, "OSR": ADS9324_OSR,
                       "rate_hz": ADS9324_RATE,
                       "boxcar_delay_us": ADS9324_BOXCAR_DELAY_S * 1e6,
                       "analog_filter_phase_delay_us": ADS9324_ANALOG_PHASE_DELAY_S * 1e6,
                       "modeled_total_signal_delay_us": ADS9324_DELAY_S * 1e6,
                       "datasheet_typical_no_average_snr_db_at_plus_minus_5v": 87.5,
                       "datasheet_typical_osr32_snr_db_at_plus_minus_5v": 96.7,
                       "datasheet_snr_output_word_assumption": "unknown; both 16-bit and 24-bit table-output interpretations are modeled",
                       "noise_calibration_scenarios": {
                           f"table_{bits}bit_output_assumption": {
                               "table_output_bits_assumption": bits,
                               "independent_analog_noise_per_conversion_vrms": ADS9324_NOISE_BUDGETS[bits]["independent_analog_noise_per_conversion_vrms"],
                               "correlated_noise_per_block_vrms": ADS9324_NOISE_BUDGETS[bits]["correlated_noise_per_block_vrms"],
                               "modeled_output_noise_by_bits_vrms": ADS9324_NOISE_BUDGETS[bits]["modeled_output_noise_by_bits_vrms"],
                           }
                           for bits in (16, 24)
                       },
                       "output_modes": {
                           "16": "most-significant 16 bits of averaged fixed-point result; fractional average bits discarded",
                           "24": "signed 24-bit word; OSR32 average retains five fractional SAR-code bits",
                       },
                       "filter": "Rev A HP/LP + first-order 25.5 kHz LPF + integer 32-code block average",
                       "noise_assumption": "the SNR table does not specify DOUT_LENGTH; independent per-conversion noise plus a fully correlated per-block residual are fitted under both 16-bit and 24-bit output-width interpretations; neither is guaranteed across devices",
                       "fractional_word_alignment_assumption": "24-bit result is scaled by 256/OSR relative to the 16-bit SAR code; for OSR32 this is sum(codes)*8. TI documents 16-/24-bit output and zero padding without oversampling, but this fractional alignment must be confirmed against EVM data or TI.",
                   }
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
        "The shared source corpus is generated at 32 kS/s then interpolated onto the ADS9324 1 MSPS conversion grid; it cannot represent source content above the original 16 kHz Nyquist limit.",
        "ADS9324 analog LPF is approximated as a first-order 25.5 kHz pole; TI does not provide a public analog converter macromodel here.",
        "ADS9324 noise uses TI's typical 87.5 dB OSR1 and 96.7 dB OSR32 SNR points at ±5 V. Because Table 7-8 does not state DOUT_LENGTH, both 16-bit and 24-bit output-width assumptions are fitted and run as separate scenarios. The independent-plus-block-correlated noise decomposition is a compact fit, not a claim about silicon's internal noise mechanisms or a guaranteed per-device specification.",
        "The ADS9324 16-bit SAR quantizer is explicit. The 24-bit output mode preserves five fractional SAR-code bits for OSR32 in this model; exact fractional-word alignment is inferred from the documented 16-/24-bit interface and must be confirmed against EVM data or TI.",
        "The 16-bit output high-word extraction and 24-bit output fractional alignment are explicit model assumptions; the 24-bit data word does not make the converter a 24-bit SAR ADC.",
        "ADS131M08 uses the existing frequency-domain sinc^3 response, 21.31 uV RMS noise estimate, and explicit signed 24-bit output quantization.",
        "The same normalized source amplitude is mapped to a 1.2 V-peak signal; ADS9324 is evaluated in its ±5 V range to use TI's published OSR32 SNR table. Actual DRV5055A levels and range utilization are not measured.",
        "The ADS9324 1 MΩ input loading was studied separately in ngspice; source-loading effects are not folded into this waveform comparison.",
        "Pitch windows are approximately 128 ms for stable pitch and 64 ms for causal temporal frames; sample counts differ to preserve duration.",
        "The RMS gate is unchanged baseline logic, not a production-tuned onset detector.",
        "Host execution time is not a Teensy measurement; ADC serial transport, firmware scheduling, and MIDI output are excluded.",
    ]
    expected_temporal_runs = len(sequence_specs()) * len(_paths(np.zeros((1, 7), dtype=np.float32), 0))
    results["status"] = "passed" if len(results["fixtures"]) == 50 and len(results["temporal"]) == expected_temporal_runs else "failed"
    (output / "ads9324-comparison.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/ads9324-comparison"))
    args = parser.parse_args()
    report = run(args.output_dir)
    print(json.dumps({"status": report["status"], "pitch_fixture_runs": len(report["fixtures"]),
                      "temporal_fixture_runs": len(report["temporal"]),
                      "candidates": sorted({row["candidate"] for row in report["fixtures"]}),
                      "report": str(args.output_dir / "ads9324-comparison.json")}, indent=2))
    if report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
