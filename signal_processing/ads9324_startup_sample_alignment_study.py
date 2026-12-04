"""Stage 3 ADS9324 startup, readout timing and sample-alignment study.

This study separates datasheet-bounded ADC readiness from the currently
unspecified DRV5055 Rev C Hall-output power-on settling time. It compares
16-bit and 24-bit four-lane output framing and models whole-frame rejection.
It does not claim a generic MCU capture-timing guarantee.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
from typing import Any

SAMPLE_RATE_HZ = 96_000
SAMPLE_PERIOD_US = 1_000_000.0 / SAMPLE_RATE_HZ
ADC_CHANNEL_COUNT = 16
HALL_SENSOR_CHANNEL_COUNT = 9
OUTPUT_LANE_COUNT = 4
DATA_LENGTH_BITS = (16, 24)
SCLK_SWEEP_MHZ = (6.144, 7.018, 8.0, 9.216, 10.0, 10.528, 12.0, 24.0, 40.0, 60.0)

ADC_POWER_UP_MAX_US = 30_000.0
ADC_POWER_UP_REFCAP_F = 1.0e-6
ADC_RESET_ACTIVE_LOW_ASYNCHRONOUS = True
ADC_POWER_SUPPLY_SEQUENCE_REQUIRED = False
ADC_RESET_MIN_PULSE_WIDTH_NS: float | None = None
ADC_POWER_UP_CALIBRATION_AUTOMATIC = False
ADC_POWER_UP_CALIBRATION_DURATION_US: float | None = None

# Current DRV5055 Rev C (SBAS640C, June 2026) no longer lists numeric tON.
DRV5055_REV_C_HALL_TON_MIN_US: float | None = None
DRV5055_REV_C_HALL_TON_MAX_US: float | None = None
# Historical Rev B value is informational only and is not a Rev C guarantee.
DRV5055_REV_B_HISTORICAL_TON_MIN_US = 175.0
DRV5055_REV_B_HISTORICAL_TON_MAX_US = 330.0

CONVERSION_TIME_MAX_US = 1.25
DRDY_FALLING_DELAY_MAX_US = 0.350
CONVST_HIGH_MIN_NS = 50.0
CONVST_LOW_MIN_NS = 50.0
SCLK_MAX_HZ = 60_000_000.0
SCLK_MIN_PERIOD_NS = 16.0
CS_HIGH_MIN_NS = 16.0
CS_SETUP_TO_SCLK_MIN_NS = 16.0
CS_HOLD_AFTER_SCLK_MIN_NS = 16.0
CS_TO_DATA_VALID_MAX_NS = 16.0
SCLK_TO_DATA_VALID_MAX_NS = 17.0
SCLK_TO_PREVIOUS_DATA_VALID_MIN_NS = 7.6
DATA_OUTPUT_DELAY_ADJUST_MIN_NS = 0.0
DATA_OUTPUT_DELAY_ADJUST_MAX_NS = 5.0
DATA_OUTPUT_DELAY_ADJUST_STEP_NS = 1.0

CS_FRAME_OVERHEAD_US = (
    CS_HIGH_MIN_NS + CS_SETUP_TO_SCLK_MIN_NS + CS_HOLD_AFTER_SCLK_MIN_NS
) / 1_000.0
DRDY_TO_NEXT_CONVST_WINDOW_US = SAMPLE_PERIOD_US - CONVERSION_TIME_MAX_US


@dataclass(frozen=True)
class ReadoutCase:
    data_length_bits: int
    sclk_mhz: float
    sclk_cycles_per_frame: int
    data_only_time_us: float
    cs_overhead_us: float
    total_burst_time_us: float
    available_readout_window_us: float
    remaining_margin_us: float
    fits_before_next_convst: bool


def sclk_cycles_per_frame(data_length_bits: int) -> int:
    if data_length_bits not in DATA_LENGTH_BITS:
        raise ValueError(f"Unsupported ADS9324 output data length: {data_length_bits}")
    return ADC_CHANNEL_COUNT * data_length_bits // OUTPUT_LANE_COUNT


def minimum_sclk_mhz(data_length_bits: int) -> float:
    cycles = sclk_cycles_per_frame(data_length_bits)
    usable_window_s = (
        DRDY_TO_NEXT_CONVST_WINDOW_US - CS_FRAME_OVERHEAD_US
    ) / 1_000_000.0
    return cycles / usable_window_s / 1_000_000.0


def readout_case(data_length_bits: int, sclk_mhz: float) -> ReadoutCase:
    if not 0.0 < sclk_mhz <= SCLK_MAX_HZ / 1_000_000.0:
        raise ValueError(f"SCLK must be >0 and <=60 MHz, got {sclk_mhz}")
    cycles = sclk_cycles_per_frame(data_length_bits)
    data_only_us = cycles / (sclk_mhz * 1_000_000.0) * 1_000_000.0
    total_us = data_only_us + CS_FRAME_OVERHEAD_US
    margin_us = DRDY_TO_NEXT_CONVST_WINDOW_US - total_us
    return ReadoutCase(
        data_length_bits=data_length_bits,
        sclk_mhz=sclk_mhz,
        sclk_cycles_per_frame=cycles,
        data_only_time_us=data_only_us,
        cs_overhead_us=CS_FRAME_OVERHEAD_US,
        total_burst_time_us=total_us,
        available_readout_window_us=DRDY_TO_NEXT_CONVST_WINDOW_US,
        remaining_margin_us=margin_us,
        fits_before_next_convst=margin_us >= -1e-9,
    )


def startup_readiness(
    *,
    adc_reset_release_time_us: float,
    adc_powerup_elapsed_us: float,
    hall_channels_qualified: list[bool],
    calibration_complete: bool,
    reset_detected: bool,
) -> dict[str, Any]:
    adc_ready = adc_powerup_elapsed_us >= ADC_POWER_UP_MAX_US
    hall_ready = len(hall_channels_qualified) == HALL_SENSOR_CHANNEL_COUNT and all(hall_channels_qualified)
    ready = adc_ready and hall_ready and calibration_complete and not reset_detected
    reasons = []
    if not adc_ready:
        reasons.append("ads9324_power_up_delay_not_met")
    if not hall_ready:
        reasons.append("one_or_more_drv5055_outputs_not_qualified")
    if not calibration_complete:
        reasons.append("ads9324_power_up_calibration_not_complete")
    if reset_detected:
        reasons.append("ads9324_reset_detect_flag_set")
    return {
        "ready": ready,
        "adc_reset_release_time_us": adc_reset_release_time_us,
        "adc_powerup_elapsed_us": adc_powerup_elapsed_us,
        "adc_powerup_delay_met": adc_ready,
        "hall_channel_count": len(hall_channels_qualified),
        "hall_channels_qualified": hall_channels_qualified,
        "hall_outputs_qualified": hall_ready,
        "calibration_complete": calibration_complete,
        "reset_detected": reset_detected,
        "rejection_reasons": reasons,
    }


def evaluate_frame(
    *,
    sequence: int,
    expected_sequence: int,
    convst_time_us: float,
    drdy_delay_us: float,
    readout_duration_us: float,
    received_channel_count: int,
    calibration_complete: bool,
    reset_detected: bool,
    hall_channels_qualified: list[bool],
) -> dict[str, Any]:
    reasons: list[str] = []
    if sequence != expected_sequence:
        reasons.append("conversion_sequence_gap_or_duplicate")
    if not 0.0 <= drdy_delay_us <= CONVERSION_TIME_MAX_US:
        reasons.append("drdy_missing_or_later_than_conversion_time_max")
    if readout_duration_us > SAMPLE_PERIOD_US - drdy_delay_us:
        reasons.append("serial_readout_overlaps_next_convst")
    if received_channel_count != ADC_CHANNEL_COUNT:
        reasons.append("incomplete_16_channel_conversion_frame")
    if not calibration_complete:
        reasons.append("adc_calibration_busy")
    if reset_detected:
        reasons.append("reset_detect_flag_set")
    if len(hall_channels_qualified) != HALL_SENSOR_CHANNEL_COUNT or not all(hall_channels_qualified):
        reasons.append("hall_outputs_not_qualified")
    valid = not reasons
    channel_timestamps = [convst_time_us] * ADC_CHANNEL_COUNT if valid else []
    return {
        "sequence": sequence,
        "expected_sequence": expected_sequence,
        "valid": valid,
        "sample_timestamp_us": convst_time_us if valid else None,
        "timestamp_source": "CONVST falling edge; not DRDY or serial-read completion",
        "channel_count": received_channel_count if valid else 0,
        "channel_sample_timestamps_us": channel_timestamps,
        "rejection_reasons": reasons,
    }


def build_report() -> dict[str, Any]:
    readout_matrix = [
        asdict(readout_case(data_length, sclk))
        for data_length in DATA_LENGTH_BITS
        for sclk in SCLK_SWEEP_MHZ
    ]
    max_sclk_cases = {
        str(data_length): asdict(readout_case(data_length, 60.0))
        for data_length in DATA_LENGTH_BITS
    }
    minimum_sclk_cases = {
        str(data_length): minimum_sclk_mhz(data_length)
        for data_length in DATA_LENGTH_BITS
    }

    all_hall_qualified = [True] * HALL_SENSOR_CHANNEL_COUNT
    no_hall_qualified = [False] * HALL_SENSOR_CHANNEL_COUNT
    startup_examples = {
        "adc_powerup_complete_but_hall_qualification_missing": startup_readiness(
            adc_reset_release_time_us=0.0,
            adc_powerup_elapsed_us=ADC_POWER_UP_MAX_US,
            hall_channels_qualified=no_hall_qualified,
            calibration_complete=True,
            reset_detected=False,
        ),
        "all_readiness_gates_satisfied": startup_readiness(
            adc_reset_release_time_us=0.0,
            adc_powerup_elapsed_us=ADC_POWER_UP_MAX_US,
            hall_channels_qualified=all_hall_qualified,
            calibration_complete=True,
            reset_detected=False,
        ),
        "powerup_calibration_still_busy": startup_readiness(
            adc_reset_release_time_us=0.0,
            adc_powerup_elapsed_us=ADC_POWER_UP_MAX_US,
            hall_channels_qualified=all_hall_qualified,
            calibration_complete=False,
            reset_detected=False,
        ),
    }

    valid_frame = evaluate_frame(
        sequence=100,
        expected_sequence=100,
        convst_time_us=1_041.6667,
        drdy_delay_us=CONVERSION_TIME_MAX_US,
        readout_duration_us=max_sclk_cases["24"]["total_burst_time_us"],
        received_channel_count=ADC_CHANNEL_COUNT,
        calibration_complete=True,
        reset_detected=False,
        hall_channels_qualified=all_hall_qualified,
    )
    invalid_frames = {
        "missing_or_late_drdy": evaluate_frame(
            sequence=100, expected_sequence=100, convst_time_us=0.0,
            drdy_delay_us=CONVERSION_TIME_MAX_US + 0.01,
            readout_duration_us=1.0, received_channel_count=ADC_CHANNEL_COUNT,
            calibration_complete=True, reset_detected=False,
            hall_channels_qualified=all_hall_qualified,
        ),
        "readout_overrun": evaluate_frame(
            sequence=100, expected_sequence=100, convst_time_us=0.0,
            drdy_delay_us=CONVERSION_TIME_MAX_US,
            readout_duration_us=DRDY_TO_NEXT_CONVST_WINDOW_US + 0.01,
            received_channel_count=ADC_CHANNEL_COUNT,
            calibration_complete=True, reset_detected=False,
            hall_channels_qualified=all_hall_qualified,
        ),
        "partial_channel_frame": evaluate_frame(
            sequence=100, expected_sequence=100, convst_time_us=0.0,
            drdy_delay_us=0.5, readout_duration_us=1.0,
            received_channel_count=HALL_SENSOR_CHANNEL_COUNT,
            calibration_complete=True, reset_detected=False,
            hall_channels_qualified=all_hall_qualified,
        ),
        "calibration_busy": evaluate_frame(
            sequence=100, expected_sequence=100, convst_time_us=0.0,
            drdy_delay_us=0.5, readout_duration_us=1.0,
            received_channel_count=ADC_CHANNEL_COUNT,
            calibration_complete=False, reset_detected=False,
            hall_channels_qualified=all_hall_qualified,
        ),
        "reset_detected": evaluate_frame(
            sequence=100, expected_sequence=100, convst_time_us=0.0,
            drdy_delay_us=0.5, readout_duration_us=1.0,
            received_channel_count=ADC_CHANNEL_COUNT,
            calibration_complete=True, reset_detected=True,
            hall_channels_qualified=all_hall_qualified,
        ),
        "sequence_gap": evaluate_frame(
            sequence=102, expected_sequence=101, convst_time_us=0.0,
            drdy_delay_us=0.5, readout_duration_us=1.0,
            received_channel_count=ADC_CHANNEL_COUNT,
            calibration_complete=True, reset_detected=False,
            hall_channels_qualified=all_hall_qualified,
        ),
        "hall_output_not_qualified": evaluate_frame(
            sequence=100, expected_sequence=100, convst_time_us=0.0,
            drdy_delay_us=0.5, readout_duration_us=1.0,
            received_channel_count=ADC_CHANNEL_COUNT,
            calibration_complete=True, reset_detected=False,
            hall_channels_qualified=no_hall_qualified,
        ),
    }

    checks = {
        "sixteen_bit_four_lane_frame_is_64_clocks": sclk_cycles_per_frame(16) == 64,
        "twenty_four_bit_four_lane_frame_is_96_clocks": sclk_cycles_per_frame(24) == 96,
        "minimum_sclk_includes_cs_overhead": minimum_sclk_cases["16"] > 6.144 and minimum_sclk_cases["24"] > 9.216,
        "both_data_lengths_fit_at_60mhz": all(row["fits_before_next_convst"] for row in max_sclk_cases.values()),
        "twenty_four_bit_does_not_fit_at_10mhz": not readout_case(24, 10.0).fits_before_next_convst,
        "twenty_four_bit_fits_at_12mhz": readout_case(24, 12.0).fits_before_next_convst,
        "hall_startup_is_not_numeric_in_current_rev_c": DRV5055_REV_C_HALL_TON_MAX_US is None,
        "adc_powerup_is_bounded_at_30ms": ADC_POWER_UP_MAX_US == 30_000.0,
        "adc_cal_is_not_assumed_automatic": not ADC_POWER_UP_CALIBRATION_AUTOMATIC,
        "adc_ready_does_not_imply_hall_ready": not startup_examples["adc_powerup_complete_but_hall_qualification_missing"]["ready"],
        "all_readiness_gates_are_required": startup_examples["all_readiness_gates_satisfied"]["ready"] and not startup_examples["powerup_calibration_still_busy"]["ready"],
        "valid_frame_uses_convst_timestamp_for_all_channels": (
            valid_frame["valid"]
            and valid_frame["sample_timestamp_us"] == 1_041.6667
            and len(valid_frame["channel_sample_timestamps_us"]) == ADC_CHANNEL_COUNT
            and len(set(valid_frame["channel_sample_timestamps_us"])) == 1
        ),
        "all_fault_scenarios_drop_the_whole_frame": all(not row["valid"] and row["channel_count"] == 0 for row in invalid_frames.values()),
        "output_capture_timing_is_not_claimed": True,
        "no_reset_pulse_width_is_invented": ADC_RESET_MIN_PULSE_WIDTH_NS is None,
    }
    return {
        "status": "passed" if all(checks.values()) else "failed",
        "evidence_class": "ADS9324_datasheet_timing_plus_deterministic_schedule_and_frame_state_model",
        "report_status_interpretation": "passed means the declared timing arithmetic and frame-rejection model passed; it does not prove MCU pin timing, PCB signal integrity or Hall-output startup",
        "candidate_status": "no_output_length_or_sclk_or_reset_pulse_or_mcu_capture_edge_selected",
        "sample_rate_hz": SAMPLE_RATE_HZ,
        "sample_period_us": SAMPLE_PERIOD_US,
        "startup": {
            "ads9324_power_up_max_us": ADC_POWER_UP_MAX_US,
            "ads9324_power_up_refcap_f": ADC_POWER_UP_REFCAP_F,
            "ads9324_power_up_time_applies_after_device_reset": True,
            "ads9324_power_supply_sequence_required": ADC_POWER_SUPPLY_SEQUENCE_REQUIRED,
            "reset_active_low_asynchronous": ADC_RESET_ACTIVE_LOW_ASYNCHRONOUS,
            "reset_minimum_pulse_width_ns": ADC_RESET_MIN_PULSE_WIDTH_NS,
            "power_up_calibration_automatic": ADC_POWER_UP_CALIBRATION_AUTOMATIC,
            "power_up_calibration_runtime_interpretation": "Section 7.3.11 describes ADC_CAL as optional and user-triggered; the Table 5.5 footnote records ADC_CAL during the electrical-characteristics test condition and is not treated as an unconditional automatic runtime action.",
            "power_up_calibration_duration_us": ADC_POWER_UP_CALIBRATION_DURATION_US,
            "power_up_calibration_ready_gate": "if user-triggered ADC_CAL is requested, wait until CALIB_BUSY_FLAG is clear; otherwise no ADC_CAL delay is added",
            "drv5055_rev_c_hall_ton_min_us": DRV5055_REV_C_HALL_TON_MIN_US,
            "drv5055_rev_c_hall_ton_max_us": DRV5055_REV_C_HALL_TON_MAX_US,
            "drv5055_rev_b_historical_ton_us": {
                "minimum": DRV5055_REV_B_HISTORICAL_TON_MIN_US,
                "maximum": DRV5055_REV_B_HISTORICAL_TON_MAX_US,
                "status": "historical only; not a current Rev C guarantee and not used in readiness arithmetic",
            },
            "hall_sensor_ready_gate": "all nine sensor outputs must be qualified by an application-defined stable-output criterion; no numeric criterion is selected because current Rev C omits tON",
            "system_ready_time_us": None,
            "startup_examples": startup_examples,
        },
        "conversion_timing": {
            "convst_high_min_ns": CONVST_HIGH_MIN_NS,
            "convst_low_min_ns": CONVST_LOW_MIN_NS,
            "conversion_time_max_us": CONVERSION_TIME_MAX_US,
            "drdy_rising_delay_max_us": CONVERSION_TIME_MAX_US,
            "drdy_falling_delay_max_us": DRDY_FALLING_DELAY_MAX_US,
            "drdy_to_next_convst_window_us": DRDY_TO_NEXT_CONVST_WINDOW_US,
            "sample_timestamp": "CONVST falling edge; all 16 channels share the same simultaneous-sampling aperture",
        },
        "readout": {
            "output_lane_count": OUTPUT_LANE_COUNT,
            "output_lanes": "D7:D4",
            "adc_channel_count": ADC_CHANNEL_COUNT,
            "data_length_bits": list(DATA_LENGTH_BITS),
            "default_data_length_bits": 16,
            "twenty_four_bit_mode_note": "16-bit conversion result is carried in a 24-bit packet with eight trailing zero bits when oversampling is disabled",
            "sclk_max_hz": SCLK_MAX_HZ,
            "sclk_min_period_ns": SCLK_MIN_PERIOD_NS,
            "cs_high_min_ns": CS_HIGH_MIN_NS,
            "cs_setup_to_sclk_min_ns": CS_SETUP_TO_SCLK_MIN_NS,
            "cs_hold_after_sclk_min_ns": CS_HOLD_AFTER_SCLK_MIN_NS,
            "cs_frame_overhead_us": CS_FRAME_OVERHEAD_US,
            "cs_to_data_valid_max_ns": CS_TO_DATA_VALID_MAX_NS,
            "sclk_to_data_valid_max_ns": SCLK_TO_DATA_VALID_MAX_NS,
            "sclk_to_previous_data_valid_min_ns": SCLK_TO_PREVIOUS_DATA_VALID_MIN_NS,
            "data_output_delay_adjustment_ns": {
                "minimum": DATA_OUTPUT_DELAY_ADJUST_MIN_NS,
                "maximum": DATA_OUTPUT_DELAY_ADJUST_MAX_NS,
                "step": DATA_OUTPUT_DELAY_ADJUST_STEP_NS,
            },
            "minimum_sclk_mhz_including_cs_overhead": minimum_sclk_cases,
            "at_60mhz": max_sclk_cases,
            "sweep": readout_matrix,
            "output_capture_timing_status": "unresolved: 17 ns maximum SCLK-to-data-valid and 7.6 ns previous-data-valid timing require the selected MCU input setup/hold, capture edge/phase and board delay; burst-time arithmetic is not a host timing proof",
        },
        "frame_integrity": {
            "valid_example": valid_frame,
            "invalid_examples": invalid_frames,
            "drop_policy": "drop the entire 16-channel conversion frame on any missing/late DRDY, overrun, partial read, sequence discontinuity, calibration-busy state, reset-detect flag or unqualified Hall channel; never mix channels across conversion indices",
        },
        "acceptance_checks": checks,
        "design_decisions_not_made": [
            "No numeric DRV5055 Rev C tON or Hall-output settling time is invented.",
            "No 16-bit versus 24-bit output data length is selected.",
            "No SCLK frequency or MCU capture edge/phase is selected.",
            "No RESET minimum pulse width is invented.",
            "No fixed power-up calibration duration is invented.",
            "No numeric Hall-output stability threshold is selected.",
        ],
        "limitations": [
            "DRV5055 Rev C (SBAS640C, June 2026) removed the numeric tON row present in the older Rev B datasheet. The older 175–330 µs value is historical only and is not used as a current guaranteed bound.",
            "ADS9324 tPU is 30 ms maximum with 1 µF REFCAP and is specified after device reset. It does not establish that the nine Hall outputs have settled.",
            "The ADS9324 datasheet says no specific power-supply sequence is required. All rails must nevertheless reach their recommended operating ranges.",
            "The datasheet describes RESET as active-low asynchronous but the timing table does not specify a minimum reset pulse width; no numeric width is asserted.",
            "Power-up ADC calibration is performed automatically, but its duration is not specified here. Readiness must be gated on calibration status, not an invented delay. The user-triggered ADC_CAL study in the preceding increment is a separate operation.",
            "Readout arithmetic includes 16/24-bit data length, four lanes and CS timing overhead; it excludes MCU GPIO/SPI/DMA setup, interrupt latency, software scheduling and board trace delay.",
            "The 17 ns SCLK-to-data-valid and 7.6 ns previous-data-valid limits are not checked against a specific MCU's input setup/hold or selected capture edge. A 60 MHz transfer-time fit is not a claim of electrical timing closure.",
            "The 24-bit output mode carries eight trailing zeros when oversampling is disabled; those bits do not increase ADC resolution.",
            "The model assumes one complete 16-channel frame is read each conversion. It does not assume the ADC can omit unused channels.",
            "No measured sensor startup waveform, rail ramp, MCU timing, PCB signal integrity or physical validation is represented.",
        ],
        "readout_case_count": len(readout_matrix),
    }


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    report = build_report()
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if report["status"] != "passed":
        failed = [name for name, ok in report["acceptance_checks"].items() if not ok]
        raise SystemExit("Stage 3 startup/sample-alignment study failed: " + ", ".join(failed))
    print(f"Stage 3 startup/sample-alignment study passed {report['readout_case_count']} readout cases.")


if __name__ == "__main__":
    main()
