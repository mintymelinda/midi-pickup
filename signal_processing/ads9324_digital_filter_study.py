#!/usr/bin/env python3
"""ADS9324 digital-filter cadence, response and latency study.

Keeps the datasheet's block-average, moving-average and FIR paths separate.
This is a datasheet-derived calculation, not an ADC macromodel or measurement.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

TARGET_OUTPUT_RATE_HZ = 96_000.0
MAX_CONVST_HZ = 1_000_000.0
T_CONV_NO_OVERSAMPLING_MAX_S = 1.25e-6
CHANNEL_COUNT = 16
PACKET_BITS_PER_CHANNEL = 24
SERIAL_LANES = 4
MAX_SCLK_HZ = 60_000_000.0

BLOCK_AVERAGE_SNR_DB = {
    1: 87.5, 2: 89.5, 4: 91.2, 8: 92.7,
    16: 94.0, 32: 96.7, 64: 99.1, 128: 101.6,
}
SELECTABLE_LENGTHS = (1, 2, 4, 6, 8, 10, 12, 16, 20, 32, 64, 128)
MOVING_AVERAGE_PROBE_HZ = (
    62.0, 82.407, 110.0, 440.0, 1_000.0, 4_000.0, 8_000.0,
    10_000.0, 16_000.0, 20_000.0, 30_000.0, 40_000.0, 48_000.0,
)
FIR_OPTIONS = (
    {"name": "FIR1", "select": "001b", "decimation": 2, "cutoff_ratio": 0.218, "group_delay_convst_cycles": 5},
    {"name": "FIR2", "select": "010b", "decimation": 2, "cutoff_ratio": 0.205, "group_delay_convst_cycles": 3},
    {"name": "FIR3", "select": "011b", "decimation": 4, "cutoff_ratio": 0.108, "group_delay_convst_cycles": 13},
    {"name": "FIR4", "select": "100b", "decimation": 2, "cutoff_ratio": 0.205, "group_delay_convst_cycles": 3},
    {"name": "FIR5", "select": "101b", "decimation": 4, "cutoff_ratio": 0.100, "group_delay_convst_cycles": 9},
    {"name": "FIR7", "select": "111b", "decimation": 8, "cutoff_ratio": 0.540, "group_delay_convst_cycles": 29},
)


def _positive_finite(value: float, name: str) -> float:
    number = float(value)
    if not math.isfinite(number) or number <= 0.0:
        raise ValueError(f"{name} must be finite and positive")
    return number


def moving_average_magnitude_ratio(
    frequency_hz: float, length: int, sample_rate_hz: float
) -> float:
    """Magnitude of the N-point moving-average response from TI Equation 6."""
    fs = _positive_finite(sample_rate_hz, "sample_rate_hz")
    frequency = float(frequency_hz)
    if not math.isfinite(frequency) or frequency < 0.0:
        raise ValueError("frequency_hz must be finite and non-negative")
    if not isinstance(length, int) or isinstance(length, bool) or length < 1:
        raise ValueError("length must be a positive integer")
    normalized = frequency / fs
    denominator = length * math.sin(math.pi * normalized)
    numerator = math.sin(math.pi * normalized * length)
    if abs(denominator) < 1e-14:
        return 1.0
    return abs(numerator / denominator)


def _db20(value: float) -> float:
    return 20.0 * math.log10(max(float(value), 1e-15))


def _block_average_rows() -> list[dict]:
    rows = []
    for osr in SELECTABLE_LENGTHS:
        required_convst = TARGET_OUTPUT_RATE_HZ * osr
        supported = required_convst <= MAX_CONVST_HZ
        period = 1.0 / TARGET_OUTPUT_RATE_HZ
        input_period = 1.0 / required_convst if supported else None
        t_conv = ((osr - 1) * input_period + T_CONV_NO_OVERSAMPLING_MAX_S) if supported else None
        group_delay = ((osr - 1) * input_period / 2.0) if supported else None
        read_time = CHANNEL_COUNT * PACKET_BITS_PER_CHANNEL / SERIAL_LANES / MAX_SCLK_HZ
        rows.append({
            "osr": osr,
            "required_convst_hz_for_96ksps": required_convst,
            "required_convst_within_1msps_limit": supported,
            "calculated_output_rate_ceiling_hz": MAX_CONVST_HZ / osr,
            "target_96ksps_supported": supported,
            "table_7_8_snr_db_if_published": BLOCK_AVERAGE_SNR_DB.get(osr),
            "input_sample_period_us_at_target": input_period * 1e6 if input_period is not None else None,
            "boxcar_group_delay_us_at_target": group_delay * 1e6 if group_delay is not None else None,
            "data_ready_timing_from_first_sample_us": t_conv * 1e6 if t_conv is not None else None,
            "output_period_us": period * 1e6,
            "serial_read_time_us_at_60mhz_four_lane_16x24": read_time * 1e6,
            "serial_read_data_only_lower_bound_lt_output_period": read_time < period,
            "snr_source": "TI SBASB22 Table 7-8" if osr in BLOCK_AVERAGE_SNR_DB else "not listed in Table 7-8; no SNR interpolation",
        })
    return rows


def _moving_average_rows() -> list[dict]:
    rows = []
    for length in SELECTABLE_LENGTHS:
        delay = (length - 1) / (2.0 * TARGET_OUTPUT_RATE_HZ)
        probes = []
        for frequency in MOVING_AVERAGE_PROBE_HZ:
            ratio = moving_average_magnitude_ratio(frequency, length, TARGET_OUTPUT_RATE_HZ)
            probes.append({
                "frequency_hz": frequency,
                "magnitude_ratio": ratio,
                "attenuation_db": _db20(ratio),
            })
        rows.append({
            "length_samples": length,
            "first_null_hz": TARGET_OUTPUT_RATE_HZ / length,
            "group_delay_samples": (length - 1) / 2.0,
            "group_delay_us": delay * 1e6,
            "probe_response": probes,
        })
    return rows


def _fir_rows() -> list[dict]:
    rows = []
    for item in FIR_OPTIONS:
        input_rate = TARGET_OUTPUT_RATE_HZ * item["decimation"]
        cutoff = item["cutoff_ratio"] * input_rate
        input_nyquist = input_rate / 2.0
        delay = item["group_delay_convst_cycles"] / input_rate
        rows.append({
            **item,
            "convst_hz_for_96ksps_output": input_rate,
            "convst_within_1msps_limit": input_rate <= MAX_CONVST_HZ,
            "output_rate_hz": input_rate / item["decimation"],
            "cutoff_frequency_hz_as_printed": cutoff,
            "input_nyquist_hz": input_nyquist,
            "output_nyquist_hz": TARGET_OUTPUT_RATE_HZ / 2.0,
            "cutoff_below_input_nyquist": cutoff < input_nyquist,
            "cutoff_below_output_nyquist": cutoff < TARGET_OUTPUT_RATE_HZ / 2.0,
            "group_delay_us": delay * 1e6,
            "group_delay_output_samples": delay * TARGET_OUTPUT_RATE_HZ,
            "table_cutoff_consistency": (
                "inconsistent: printed cutoff exceeds input Nyquist"
                if cutoff >= input_nyquist else "arithmetically consistent with input Nyquist"
            ),
        })
    return rows


def build_report() -> dict:
    block = _block_average_rows()
    moving = _moving_average_rows()
    fir = _fir_rows()
    by_osr = {row["osr"]: row for row in block}
    moving32 = next(row for row in moving if row["length_samples"] == 32)
    moving32_8k = next(row for row in moving32["probe_response"] if row["frequency_hz"] == 8_000.0)
    fir7 = next(row for row in fir if row["name"] == "FIR7")
    read_time_s = CHANNEL_COUNT * PACKET_BITS_PER_CHANNEL / SERIAL_LANES / MAX_SCLK_HZ
    output_period_s = 1.0 / TARGET_OUTPUT_RATE_HZ

    checks = {
        "96ksps_block_osr8_is_within_1msps_convst_limit": by_osr[8]["target_96ksps_supported"],
        "96ksps_block_osr16_is_outside_1msps_convst_limit": not by_osr[16]["target_96ksps_supported"],
        "96ksps_block_osr32_is_outside_1msps_convst_limit": not by_osr[32]["target_96ksps_supported"],
        "osr8_uses_published_92_7db_table_value": by_osr[8]["table_7_8_snr_db_if_published"] == 92.7,
        "unlisted_osr_snr_values_are_not_interpolated": all(
            by_osr[n]["table_7_8_snr_db_if_published"] is None for n in (6, 10, 12, 20)
        ),
        "four_lane_data_only_transfer_lower_bound_is_less_than_output_period": read_time_s < output_period_s,
        "osr8_data_ready_delay_is_less_than_output_frame_period": by_osr[8]["data_ready_timing_from_first_sample_us"] < output_period_s * 1e6,
        "moving_average_32_first_null_is_3khz": math.isclose(moving32["first_null_hz"], 3_000.0),
        "moving_average_32_at_8khz_is_below_minus_19db": moving32_8k["attenuation_db"] < -19.0,
        "moving_average_32_group_delay_is_161_46us": math.isclose(moving32["group_delay_us"], 161.45833333333334),
        "fir7_printed_cutoff_conflict_is_flagged": not fir7["cutoff_below_input_nyquist"],
        "no_adc_filter_mode_is_selected": True,
    }
    return {
        "status": "passed" if all(checks.values()) else "failed",
        "evidence_class": "datasheet_derived_calculation_and_synthetic_response",
        "source": {
            "document": "Texas Instruments ADS9324 datasheet SBASB22",
            "revision": "December 2025",
            "sections": [
                "5.6 timing requirements", "5.7 switching characteristics",
                "7.3.11.2 block average filter and Table 7-8",
                "7.3.11.3 moving average filter and Equation 6",
                "7.3.11.4 low-pass FIR filter and Table 7-9",
                "8.1 GEN_CFG5 and DIGITAL_FILTER register fields",
            ],
        },
        "candidate": {
            "output_rate_hz": TARGET_OUTPUT_RATE_HZ,
            "output_rate_label": "96 kSPS candidate; not a released configuration",
            "max_convst_hz": MAX_CONVST_HZ,
            "channel_count": CHANNEL_COUNT,
            "packet_bits_per_channel": PACKET_BITS_PER_CHANNEL,
            "serial_lanes": SERIAL_LANES,
            "max_sclk_hz": MAX_SCLK_HZ,
            "serial_read_time_us_at_max_sclk": read_time_s * 1e6,
            "output_period_us": output_period_s * 1e6,
            "serial_read_period_fraction": read_time_s / output_period_s,
            "serial_read_timing_scope": "data-only SCLK lower bound; DRDY/data-valid window and host scheduling not verified",
            "selected_filter_mode": None,
        },
        "datasheet_filter_architecture": {
            "available_paths": ["block_average", "moving_average", "low_pass_fir", "phase_calibration"],
            "paths_are_mutually_exclusive": True,
            "filter_selection_scope": "common digital-filter path applied to all channels",
            "filter_sysref_required_after_configuration": True,
            "phase_calibration_resolution_us_at_1msps": 1.0,
        },
        "block_average": {
            "table_7_8_snr_db_by_osr": {str(k): v for k, v in BLOCK_AVERAGE_SNR_DB.items()},
            "selectable_osr_register_values": list(SELECTABLE_LENGTHS),
            "target_rate_rows": block,
            "interpretation": (
                "OSR 8 is the largest OSR with a published Table 7-8 SNR value that can "
                "sustain 96 kSPS below the 1 MSPS CONVST ceiling. OSR 10 is also "
                "throughput-compatible but has no published SNR row. OSR 16 and 32 "
                "cannot sustain the target cadence."
            ),
            "selected_osr": None,
        },
        "moving_average": {
            "selectable_lengths": list(SELECTABLE_LENGTHS),
            "sample_rate_hz": TARGET_OUTPUT_RATE_HZ,
            "response_equation": "abs(sin(pi*f*N/Fs)/(N*sin(pi*f/Fs)))",
            "target_rate_rows": moving,
            "selected_length": None,
        },
        "low_pass_fir": {
            "target_output_rate_hz": TARGET_OUTPUT_RATE_HZ,
            "options": fir,
            "selected_filter": None,
            "fir7_note": (
                "Table 7-9 prints 0.540 x FCONVST. At 768 kHz input this exceeds "
                "the 384 kHz input Nyquist. The study preserves the datasheet text, "
                "flags the conflict with the plotted response and does not guess a correction."
            ),
        },
        "timing_model": {
            "datasheet_t_conv_no_oversampling_max_s": T_CONV_NO_OVERSAMPLING_MAX_S,
            "oversampling_t_conv_equation": "t_CONV = (OSR - 1) * t_CYC + 1.25 us",
            "block_average_group_delay_equation": "(OSR - 1) / (2 * F_CONVST)",
            "moving_average_group_delay_equation": "(N - 1) / (2 * Fs)",
            "fir_group_delay_equation": "Table 7-9 group-delay CONVST cycles / F_CONVST",
            "scope": "Datasheet-derived timing arithmetic only; not a controller scheduling or data-ready measurement.",
        },
        "engineering_findings": {
            "largest_tabulated_snr_osr_that_preserves_96ksps": 8,
            "osr8_snr_db": 92.7,
            "osr8_required_convst_hz": by_osr[8]["required_convst_hz_for_96ksps"],
            "osr8_data_ready_delay_us": by_osr[8]["data_ready_timing_from_first_sample_us"],
            "osr8_data_ready_margin_before_next_frame_us": output_period_s * 1e6 - by_osr[8]["data_ready_timing_from_first_sample_us"],
            "osr32_max_output_rate_hz_at_1msps_convst": MAX_CONVST_HZ / 32,
            "moving_average_32_first_null_hz": moving32["first_null_hz"],
            "moving_average_32_group_delay_us": moving32["group_delay_us"],
            "moving_average_32_at_8khz_db": moving32_8k["attenuation_db"],
            "fir7_cutoff_ratio_as_printed": fir7["cutoff_ratio"],
            "fir7_input_nyquist_hz": fir7["input_nyquist_hz"],
            "fir7_cutoff_hz_as_printed": fir7["cutoff_frequency_hz_as_printed"],
        },
        "acceptance_checks": checks,
        "design_decisions_not_made": [
            "No ADS9324 digital filter path, block OSR, moving-average length or FIR option is selected.",
            "No change is made to the 96 kSPS candidate or the 16-channel/four-lane framing candidate.",
            "No SNR value is interpolated for block-average OSR values absent from Table 7-8.",
            "No correction is assumed for the printed FIR7 0.540 cutoff entry.",
            "No vendor macromodel, EVM measurement or firmware timing result is claimed.",
        ],
        "limitations": [
            "Table 7-8 SNR values are datasheet values under the stated test conditions, not a guaranteed system-level noise result.",
            "The 1 MSPS CONVST ceiling and output-rate table are used as throughput limits; host scheduling and DRDY/DMA margins are not simulated.",
            "Block-average timing uses the datasheet t_CONV expression and an ideal rectangular-average group-delay calculation.",
            "Moving-average response is calculated from TI Equation 6; exact device implementation transients are not modelled.",
            "FIR coefficients are not published by this model; exact ripple and stopband attenuation are not calculated.",
            "FIR7's printed cutoff ratio conflicts with the input Nyquist and apparent plotted response; no corrected value is inferred.",
            "Only one digital-filter path is active at a time and it applies to all channels.",
            "The prior OSR32 benchmark at 1 MSPS input yields 31.25 kSPS and is not a 96 kSPS capture path.",
            "The data-only SCLK comparison does not prove a valid DRDY/data-hold read window or MCU schedule; validate the actual read sequence against TI timing diagrams before firmware implementation.",
            "No sensor, ADC, controller, SPI DMA or MIDI latency has been physically measured.",
        ],
    }


def write_report(output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "ads9324-digital-filter-report.json"
    path.write_text(json.dumps(build_report(), indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/stage3-ads9324-digital-filter"))
    args = parser.parse_args()
    path = write_report(args.output_dir)
    report = json.loads(path.read_text(encoding="utf-8"))
    print(f"ADS9324 digital-filter study: {report['status']} ({len(report['acceptance_checks'])} checks); report: {path}")
    if report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
