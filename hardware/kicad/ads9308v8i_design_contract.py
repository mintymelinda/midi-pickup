"""ADS9308V8I single-ADC pickup-side architecture calculation contract."""
from __future__ import annotations

from math import sqrt

CURRENT_SENSE_SNR_DB = {25: 77.4, 50: 83.0, 100: 87.1, 150: 88.9, 200: 90.4}
VOLTAGE_SENSE_LOW_BW_SNR_DB = {2.5: 92.0, 5.0: 95.5, 6.25: 95.5, 10.0: 97.5, 12.5: 97.5, 25.0: 99.0, 50.0: 100.0}
ADC_CHANNELS = {
    "High E": {"kind": "current", "positive_pin": 58, "negative_pin": 57, "hall_net": "HALL_HE"},
    "B": {"kind": "current", "positive_pin": 60, "negative_pin": 59, "hall_net": "HALL_B"},
    "G": {"kind": "current", "positive_pin": 62, "negative_pin": 61, "hall_net": "HALL_G"},
    "D": {"kind": "current", "positive_pin": 64, "negative_pin": 63, "hall_net": "HALL_D"},
    "A": {"kind": "current", "positive_pin": 2, "negative_pin": 1, "hall_net": "HALL_A"},
    "Low E": {"kind": "current", "positive_pin": 4, "negative_pin": 3, "hall_net": "HALL_LE"},
    "Low B": {"kind": "current", "positive_pin": 6, "negative_pin": 5, "hall_net": "HALL_LB"},
    "Ambient L": {"kind": "voltage", "positive_pin": 9, "negative_pin": 10, "hall_net": "HALL_AMB_L"},
    "Ambient R": {"kind": "voltage", "positive_pin": 11, "negative_pin": 12, "hall_net": "HALL_AMB_R"},
    "Witness": {"kind": "voltage", "positive_pin": 13, "negative_pin": 14, "source": "controller TRRS front end"},
}
CONNECTOR_PINOUT = {
    1: "AGND", 2: "+5V_USB", 3: "AGND", 4: "ADC_SDOUT",
    5: "AGND", 6: "ADC_SCLK", 7: "AGND", 8: "ADC_SDI",
    9: "ADC_CS", 10: "ADC_CONVST", 11: "ADC_DRDY", 12: "ADC_RESET_N",
    13: "WITNESS_P", 14: "WITNESS_N", 15: "+3V3_A", 16: "AGND",
}
CONVST_HZ = 512_000
OVERSAMPLING_RATIO = 16
OUTPUT_RATE_HZ = 32_000
CHANNEL_COUNT = 16
OUTPUT_BITS_PER_CHANNEL = 24
STATUS_BITS_BUDGET = 128
DUAL_ADS131M08_FRAME_BITS = 480  # Conservative 8 status bits/channel while TI's exact appended status width is verified.
SPI_CLOCK_CANDIDATES_HZ = (16_000_000, 25_000_000, 40_000_000, 80_000_000)
HALL_SENSITIVITY_MV_PER_MT_AT_3V3 = 30.0
HALL_NOISE_MV_PP_AT_3V3 = 6.0
HALL_SUPPLY_MAX_MA = 4.0
ADC_AVDD_5V_MA = 30.0
ADC_AVDD_1V8_MA = 32.0
ADC_IOVDD_MA = 6.0
ADC_POWER_MAX_MW = 230.0
ADS131M08_NOISE_VRMS = 21.31e-6
ADS9324_MATCHED_MODEL_NOISE_VRMS = 51.7e-6
ADS9308_CURRENT_NOISE_VRMS_AT_200MV = 4.27e-6
ADS9308_VOLTAGE_NOISE_VRMS_AT_2V5 = 44.5e-6
ADS9324_OUTPUT_RATE_HZ = 31_250
ADC_PACKAGE_MM = (8.0, 8.0)
ADC_PACKAGE_MAX_HEIGHT_MM = 1.0
ADC_EXPOSED_PAD_MM = (5.31, 5.31)
SENSOR_BOARD_MM = (95.55, 20.0)
SENSOR_PITCH_MM = 10.2
SENSOR_CENTRES_MM = (6.975, 17.175, 27.375, 37.575, 47.775, 57.975, 68.175, 78.375, 88.575)
ADC_PLACEMENT_MM = (52.875, 14.5)
HALL_AC_COUPLING_UF = 1.0
HALL_BIAS_OHM = 1_000_000
HALL_SERIES_OHM = 1_000
HALL_DIFF_FILTER_NF = 10.0
HEADER_PLACEMENT_MM = (8.0, 15.5)


def output_rate_hz(convst_hz: float = CONVST_HZ, osr: int = OVERSAMPLING_RATIO) -> float:
    return convst_hz / osr


def frame_bits(channels: int = CHANNEL_COUNT, bits_per_channel: int = OUTPUT_BITS_PER_CHANNEL) -> int:
    return channels * bits_per_channel


def payload_bps() -> int:
    return frame_bits() * OUTPUT_RATE_HZ


def conservative_frame_bits() -> int:
    return frame_bits() + STATUS_BITS_BUDGET


def conservative_frame_bps() -> int:
    return conservative_frame_bits() * OUTPUT_RATE_HZ


def dual_ads131m08_occupancy(clock_hz: float, rate_hz: float = OUTPUT_RATE_HZ) -> float:
    return DUAL_ADS131M08_FRAME_BITS * rate_hz / clock_hz


def spi_occupancy(clock_hz: float, rate_hz: float = OUTPUT_RATE_HZ, include_status_budget: bool = True) -> float:
    bits = conservative_frame_bits() if include_status_budget else frame_bits()
    return bits * rate_hz / clock_hz


def spi_wire_time_s(clock_hz: float, include_status_budget: bool = True) -> float:
    bits = conservative_frame_bits() if include_status_budget else frame_bits()
    return bits / clock_hz


def sample_data_available_delay_s(clock_hz: float = 40_000_000, include_status_budget: bool = True) -> float:
    """Ideal time from first CONVST edge until the complete SPI frame is in memory."""
    return block_ready_delay_s() + spi_wire_time_s(clock_hz, include_status_budget)


def sample_data_available_latency_from_group_center_s(clock_hz: float = 40_000_000, include_status_budget: bool = True) -> float:
    """Ideal frame-availability latency relative to the averaged block's centre timestamp."""
    return sample_data_available_delay_s(clock_hz, include_status_budget) - averaging_group_delay_s()


def averaging_group_delay_s(convst_hz: float = CONVST_HZ, osr: int = OVERSAMPLING_RATIO) -> float:
    return (osr - 1) / (2.0 * convst_hz)


def block_ready_delay_s(convst_hz: float = CONVST_HZ, osr: int = OVERSAMPLING_RATIO) -> float:
    # TI switching-characteristics expression for OSR >= 8:
    # tCONV = (N - 1) * tCONVST + 1.25 us.
    return (osr - 1) / convst_hz + 1.25e-6


def current_sense_noise_vrms(range_peak_mv: float) -> float:
    key = int(range_peak_mv)
    if key not in CURRENT_SENSE_SNR_DB:
        raise ValueError("range must be one of 25, 50, 100, 150, or 200 mV")
    fs_sine_rms = (range_peak_mv / 1000.0) / sqrt(2.0)
    return fs_sine_rms / (10.0 ** (CURRENT_SENSE_SNR_DB[key] / 20.0))


def voltage_sense_noise_vrms(range_peak_v: float = 2.5) -> float:
    if range_peak_v not in VOLTAGE_SENSE_LOW_BW_SNR_DB:
        raise ValueError("unsupported voltage-sense full-scale range")
    fs_sine_rms = range_peak_v / sqrt(2.0)
    return fs_sine_rms / (10.0 ** (VOLTAGE_SENSE_LOW_BW_SNR_DB[range_peak_v] / 20.0))


def hall_field_peak_mt(range_peak_mv: float) -> float:
    return range_peak_mv / HALL_SENSITIVITY_MV_PER_MT_AT_3V3


def sensor_rail_current_ma() -> float:
    return 9 * HALL_SUPPLY_MAX_MA + ADC_IOVDD_MA


def ldo_1v8_dissipation_mw(input_v: float = 5.0) -> float:
    return (input_v - 1.8) * ADC_AVDD_1V8_MA


def current_channel_count() -> int:
    return sum(row["kind"] == "current" for row in ADC_CHANNELS.values())


def voltage_channel_count() -> int:
    return sum(row["kind"] == "voltage" for row in ADC_CHANNELS.values())
