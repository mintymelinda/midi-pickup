#!/usr/bin/env python3
"""First-pass Rev A power and ADS131M08 acquisition budget."""
from __future__ import annotations
import json

# Datasheet/schematic inputs. Currents are mA unless noted.
HALL_COUNT, DRV5055_MAX_MA = 7, 4.0
ADC_AVDD_MAX_MA_4KSPS, ADC_DVDD_MAX_MA_4KSPS = 7.7, 0.9
OPA320_MAX_MA, OPA2320_MAX_PER_AMP_MA, OPA2320_AMPS = 1.85, 1.7, 2
TMUX1136_TYPICAL_UA = 0.003  # typical only; not included in max subtotal
TPS7A20_IQ_MAX_MA = 0.015  # input-side ground current
V3 = 3.3
LDO_RATED_MA, LDO_THETA_JA = 300.0, 187.1
LDO_DROPOUT_DBV_V = 0.145
ADC_FCLKIN, ADC_FMOD, ADC_OSR, ADC_SINC_ORDER = 8_192_000.0, 4_096_000.0, 128, 3
ADC_RATE, FRAME_BYTES = 32_000, 30  # ten 24-bit words: command/response, 8 channels, output CRC
ADC_SCLK_MIN_PERIOD = 40e-9
CS_SETUP, CS_HOLD, CS_HIGH = 16e-9, 10e-9, 15e-9
SPI_CLOCKS = (8_000_000, 16_000_000, 25_000_000)
QUEUE_STORAGE_SLOTS = 4  # existing host SampleFrame test fixture
PRODUCTION_QUEUE_STORAGE_SLOTS = 8  # raw DMA frame queue; seven usable slots


def calculate_power_budget():
    hall = HALL_COUNT * DRV5055_MAX_MA
    adc = ADC_AVDD_MAX_MA_4KSPS + ADC_DVDD_MAX_MA_4KSPS
    logic_pullups = 10 * V3 / 10.0
    i2c_pullups = 2 * V3 / 4.7
    vcm_divider = V3 / 20.0
    calibration_outputs = 4 * V3 / 10.0  # four 10k branches at full-rail stress
    tmux_typical_ma = TMUX1136_TYPICAL_UA / 1000.0
    output_ma = (
        hall + adc + OPA320_MAX_MA + OPA2320_MAX_PER_AMP_MA * OPA2320_AMPS
        + logic_pullups + i2c_pullups + vcm_divider + calibration_outputs
    )
    ldo_input_ma = output_ma + TPS7A20_IQ_MAX_MA
    thermal = {}
    for vin in (5.0, 5.25):
        dissipation_mw = (vin - V3) * output_ma + vin * TPS7A20_IQ_MAX_MA
        thermal[str(vin)] = {
            "dissipation_mw": dissipation_mw,
            "theta_ja_rise_c": dissipation_mw * LDO_THETA_JA / 1000.0,
        }
    return {
        "evidence_class": "calculated_datasheet_reference_case",
        "components_ma": {
            "seven_drv5055a2_max": hall,
            "ads131m08_high_resolution_4ksps_avdd_plus_dvdd_max": adc,
            "opa320_max": OPA320_MAX_MA,
            "opa2320_two_amplifiers_max": OPA2320_MAX_PER_AMP_MA * OPA2320_AMPS,
            "ten_10k_logic_pullups_all_low": logic_pullups,
            "two_4k7_i2c_pullups_both_low": i2c_pullups,
            "10k_10k_vcm_divider": vcm_divider,
            "four_10k_calibration_output_branches_rail_to_ground_bound": calibration_outputs,
            "tmux1136_typical_only_ma_not_in_subtotal": tmux_typical_ma,
        },
        "analog_rail_load_reference_ma": output_ma,
        "ldo_input_current_reference_ma_including_iq": ldo_input_ma,
        "teensy_4_0_600mhz_typical_ma": 100.0,
        "usb_5v_total_reference_ma": 100.0 + ldo_input_ma,
        "ldo": {
            "part": "TPS7A2033PDBVR",
            "rated_output_ma": LDO_RATED_MA,
            "dbv_dropout_max_v_at_300ma": LDO_DROPOUT_DBV_V,
            "dbv_theta_ja_c_per_w": LDO_THETA_JA,
            "thermal_cases": thermal,
        },
        "limitations": [
            "ADS131M08 current maxima are specified at 4 kSPS high-resolution test conditions, not the 32 kSPS target.",
            "ADS131M08 current footnote uses SPI idle and internal oscillator disabled; active SPI/clock dynamic current is not included.",
            "Teensy current is PJRC's approximately 100 mA typical at 600 MHz, not a maximum.",
            "External OLED/module current, ESD leakage, and board-specific thermal effects are excluded.",
            "Calibration output current is a deliberately pessimistic four-branch rail-to-ground resistor bound.",
            "LDO theta-JA is a datasheet test metric, not a board-level thermal measurement.",
        ],
    }


def calculate_acquisition_budget():
    bits = FRAME_BYTES * 8
    period = 1.0 / ADC_RATE
    group_delay = ADC_SINC_ORDER * (ADC_OSR - 1) / (2.0 * ADC_FMOD)
    cs_overhead = CS_SETUP + CS_HOLD + CS_HIGH
    cases = []
    for clock in SPI_CLOCKS:
        wire = bits / clock
        transaction = wire + cs_overhead
        cases.append({
            "sclk_hz": clock,
            "wire_time_us": wire * 1e6,
            "cs_allowance_us": cs_overhead * 1e6,
            "idealized_transaction_us": transaction * 1e6,
            "sample_period_occupancy_percent": transaction / period * 100.0,
            "time_before_next_sample_us": (period - transaction) * 1e6,
        })
    return {
        "evidence_class": "calculated_from_datasheet_and_host_frame_contract",
        "adc": {
            "fclkin_hz": ADC_FCLKIN, "fmod_hz": ADC_FMOD, "osr": ADC_OSR,
            "sinc_order": ADC_SINC_ORDER, "output_rate_sps": ADC_RATE,
            "sample_period_us": period * 1e6, "sinc3_group_delay_us": group_delay * 1e6,
            "frame_words": 10, "frame_bytes": FRAME_BYTES, "frame_bits": bits,
            "raw_frame_bytes_per_s": FRAME_BYTES * ADC_RATE,
            "raw_frame_bits_per_s": bits * ADC_RATE,
            "rx_crc_enabled": False, "output_crc_word_present": True,
            "output_crc_validation_enabled": False,
        },
        "spi": {
            "datasheet_max_sclk_hz_at_3v3": 1.0 / ADC_SCLK_MIN_PERIOD,
            "cases": cases,
            "note": "Idealized transfer only; excludes software gaps, DMA setup, ISR latency, and signal-integrity limits.",
        },
        "reset": {
            "minimum_reset_low_clocks": 2048,
            "reset_low_min_us": 2048.0 / ADC_FCLKIN * 1e6,
            "power_on_reset_typical_us": 250.0,
        },
        "host_queue_test_fixture": {
            "storage_slots": QUEUE_STORAGE_SLOTS,
            "usable_frames": QUEUE_STORAGE_SLOTS - 1,
            "consumer_stall_tolerance_us": (QUEUE_STORAGE_SLOTS - 1) * period * 1e6,
            "production_queue_configured": True,
        },
        "production_raw_frame_queue": {
            "storage_slots": PRODUCTION_QUEUE_STORAGE_SLOTS,
            "usable_frames": PRODUCTION_QUEUE_STORAGE_SLOTS - 1,
            "consumer_stall_tolerance_us": (PRODUCTION_QUEUE_STORAGE_SLOTS - 1) * period * 1e6,
            "physical_validation_complete": False,
        },
        "limitations": [
            "The full ADS131M08 frame is ten 24-bit words (30 bytes): command plus input CRC placeholder plus eight zero-fill words on DIN; response plus eight channel words plus an always-present output CRC word on DOUT.",
            "Input CRC is disabled; the output CRC word is captured by the decoder but is not yet validated.",
            "Teensy MCLK1 and SPI0 DMA transport are implemented, but the DRDY hook remains gated until register setup and the live ADC path is not physically measured.",
            "Time remaining before the next sample is not a CPU processing budget.",
            "The seven-frame production queue depth is provisional until physical overrun testing.",
        ],
    }


def build_report():
    return {"schema_version": 1, "power": calculate_power_budget(), "acquisition": calculate_acquisition_budget()}


if __name__ == "__main__":
    print(json.dumps(build_report(), indent=2, sort_keys=True))
