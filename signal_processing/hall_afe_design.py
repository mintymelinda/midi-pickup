"""Schematic-level Hall AFE and ADC candidate model.

The circuit is intentionally modeled without footprints, package geometry, or PCB
parasitics. Datasheet values, calculated values, and assumptions are surfaced
separately so that this model cannot silently promote a candidate into a release.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable

import numpy as np

from stage2_model import (
    ADS9324_LOW_BW_RESPONSE_FREQUENCY_HZ,
    Stage2AnalogPath,
)


ADS9324_INPUT_RESISTANCE_MIN_OHM = 800_000.0
ADS9324_INPUT_RESISTANCE_TYPICAL_OHM = 1_000_000.0
ADS9324_INPUT_RESISTANCE_MAX_OHM = 1_200_000.0
ADS9324_INPUT_RESISTANCE_REFERENCE_TEMPERATURE_C = 25.0
ADS9324_OPERATING_TEMPERATURE_MIN_C = -40.0
ADS9324_OPERATING_TEMPERATURE_MAX_C = 125.0
ADS9324_INPUT_RESISTANCE_TEMP_DRIFT_TYPICAL_PPM_PER_C = 10.0
ADS9324_INPUT_RESISTANCE_TEMP_DRIFT_MAX_PPM_PER_C = 30.0


@dataclass(frozen=True)
class HallA2Candidate:
    """DRV5055A2 5 V candidate parameters from TI DRV5055 Rev C."""

    supply_nominal_v: float = 5.0
    supply_tolerance_fraction: float = 0.01
    quiescent_ratio_min: float = 0.486
    quiescent_ratio_max: float = 0.514
    sensitivity_v_per_mt: float = 0.050
    sensitivity_tolerance_fraction: float = 0.05
    linear_field_range_mt: float = 42.0
    design_field_limit_mt: float = 36.0
    output_min_v: float = 0.2
    output_headroom_v: float = 0.2
    bandwidth_hz: float = 20_000.0
    propagation_delay_s: float = 10e-6
    input_noise_density_mt_sqrt_hz: float = 0.000130
    integrated_input_noise_pp_mt: float = 0.12
    source_resistance_ohm_assumption: float = 100.0
    supply_status: str = "candidate 5.0 V regulated rail; ±1% is a design target"

    def __post_init__(self) -> None:
        positive = (
            self.supply_nominal_v,
            self.sensitivity_v_per_mt,
            self.linear_field_range_mt,
            self.design_field_limit_mt,
            self.bandwidth_hz,
            self.propagation_delay_s,
            self.input_noise_density_mt_sqrt_hz,
        )
        if any(value <= 0 or not math.isfinite(value) for value in positive):
            raise ValueError("Hall candidate parameters must be finite and positive")
        if self.design_field_limit_mt > self.linear_field_range_mt:
            raise ValueError("design field limit cannot exceed sensor linear range")
        if not 0 < self.supply_tolerance_fraction < 0.1:
            raise ValueError("supply tolerance must be a fraction between 0 and 0.1")
        if not 0 < self.quiescent_ratio_min < self.quiescent_ratio_max < 1:
            raise ValueError("invalid quiescent ratio bounds")
        if not 0 < self.sensitivity_tolerance_fraction < 0.5:
            raise ValueError("invalid sensitivity tolerance")
        if self.source_resistance_ohm_assumption < 0:
            raise ValueError("source resistance assumption cannot be negative")

    @property
    def supply_min_v(self) -> float:
        return self.supply_nominal_v * (1.0 - self.supply_tolerance_fraction)

    @property
    def supply_max_v(self) -> float:
        return self.supply_nominal_v * (1.0 + self.supply_tolerance_fraction)

    @property
    def sensitivity_min_v_per_mt(self) -> float:
        return self.sensitivity_v_per_mt * (1.0 - self.sensitivity_tolerance_fraction)

    @property
    def sensitivity_max_v_per_mt(self) -> float:
        return self.sensitivity_v_per_mt * (1.0 + self.sensitivity_tolerance_fraction)

    def output_bounds(self, field_limit_mt: float | None = None) -> tuple[float, float]:
        """Worst-case output bounds over rail, quiescent, and sensitivity corners."""
        limit = self.design_field_limit_mt if field_limit_mt is None else field_limit_mt
        if limit < 0 or limit > self.linear_field_range_mt:
            raise ValueError("field limit must be within the sensor's linear range")
        lowest = (
            self.supply_min_v * self.quiescent_ratio_min
            - self.sensitivity_max_v_per_mt * limit
        )
        highest = (
            self.supply_max_v * self.quiescent_ratio_max
            + self.sensitivity_max_v_per_mt * limit
        )
        return lowest, highest

    def convert(self, field_mt: np.ndarray, supply_v: float = 5.0) -> tuple[np.ndarray, np.ndarray]:
        """Ideal ratiometric Hall transfer and linear-range mask."""
        field = np.asarray(field_mt, dtype=np.float64)
        if not self.supply_min_v <= supply_v <= self.supply_max_v:
            raise ValueError("sensor supply is outside the design rail tolerance")
        voltage = 0.5 * supply_v + self.sensitivity_v_per_mt * field
        linear = np.abs(field) <= self.linear_field_range_mt
        voltage = np.clip(voltage, self.output_min_v, supply_v - self.output_headroom_v)
        return voltage, linear


@dataclass(frozen=True)
class ADS9324Candidate:
    """ADS9324 uniform 16-channel simultaneous-sampling ADC candidate."""

    channels: int = 16
    resolution_bits: int = 16
    maximum_sample_rate_hz: int = 1_000_000
    single_ended_range_v: float = 5.0
    input_resistance_ohm: float = 1_000_000.0
    input_capacitance_f: float = 10e-12
    low_bandwidth_hz: float = 25_500.0
    low_bandwidth_phase_delay_s: float = 6.2e-6
    # TI ADS9324 single-ended, low-bandwidth, ±5 V performance table.
    snr_db_typical: float = 87.0
    common_mode_limit_v: float = 2.5
    analog_supply_v: float = 5.0
    core_supply_v: float = 1.8
    io_supply_v: float = 3.3
    # TI SBASB22: 16-bit SAR result is serialized in a 24-bit packet when
    # oversampling is disabled; four-lane output uses D7:D4.
    output_packet_bits: int = 24
    output_data_lanes: int = 4
    maximum_sclk_hz: int = 60_000_000

    def __post_init__(self) -> None:
        if self.channels < 1 or self.resolution_bits < 2:
            raise ValueError("invalid ADC channel count or resolution")
        if self.maximum_sample_rate_hz <= 0 or self.single_ended_range_v <= 0:
            raise ValueError("ADC rate and range must be positive")
        if self.input_resistance_ohm <= 0 or self.low_bandwidth_hz <= 0:
            raise ValueError("ADC input resistance and bandwidth must be positive")

    def input_resistance_with_temperature_drift(
        self,
        temperature_c: float,
        *,
        drift_ppm_per_c: float,
        drift_sign: float,
    ) -> float:
        """Apply the published R_IN thermal drift to the 1 MΩ typical value.

        TI SBASB22 §5.5 lists 0.8/1.0/1.2 MΩ min/typ/max over -40°C to
        +125°C, plus separate 10 ppm/°C typical and 30 ppm/°C maximum
        input-impedance drift. This calculation applies drift only to the
        1 MΩ typical reference at 25°C. It rejects non-typical base values so
        the full min/max envelope cannot be stacked with the drift allowance.
        The table specifies drift magnitude, not direction, so callers model
        both signs.
        """
        if not math.isclose(
            self.input_resistance_ohm,
            ADS9324_INPUT_RESISTANCE_TYPICAL_OHM,
            rel_tol=0.0,
            abs_tol=1e-9,
        ):
            raise ValueError(
                "temperature drift must be applied to the 1 MΩ typical "
                "reference, not stacked on the min/max input-resistance envelope"
            )
        if (
            not math.isfinite(temperature_c)
            or temperature_c < ADS9324_OPERATING_TEMPERATURE_MIN_C
            or temperature_c > ADS9324_OPERATING_TEMPERATURE_MAX_C
        ):
            raise ValueError("ADC temperature must be within -40°C to +125°C")
        if (
            not math.isfinite(drift_ppm_per_c)
            or drift_ppm_per_c < 0.0
            or drift_ppm_per_c > ADS9324_INPUT_RESISTANCE_TEMP_DRIFT_MAX_PPM_PER_C
        ):
            raise ValueError("input-resistance drift must be within 0–30 ppm/°C")
        if drift_sign not in (-1.0, 1.0):
            raise ValueError("drift_sign must be -1 or +1")
        delta_temperature_c = (
            temperature_c - ADS9324_INPUT_RESISTANCE_REFERENCE_TEMPERATURE_C
        )
        return self.input_resistance_ohm * (
            1.0 + drift_sign * drift_ppm_per_c * 1e-6 * delta_temperature_c
        )

    @property
    def lsb_v(self) -> float:
        return (2.0 * self.single_ended_range_v) / (1 << self.resolution_bits)

    @property
    def quantization_noise_rms_v(self) -> float:
        return self.lsb_v / math.sqrt(12.0)

    def noise_rms_v_from_snr(self) -> float:
        """Approximate input noise from typical full-scale-sine SNR."""
        full_scale_sine_rms = self.single_ended_range_v / math.sqrt(2.0)
        return full_scale_sine_rms / (10.0 ** (self.snr_db_typical / 20.0))


@dataclass(frozen=True)
class PassiveChannelFilter:
    """Two-stage passive RC anti-alias filter and matched single-ended return."""

    r1_ohm: float = 680.0
    r2_ohm: float = 680.0
    c1_f: float = 3.3e-9
    c2_f: float = 3.3e-9
    return_match_ohm: float = 1_470.0
    resistor_tolerance_fraction: float = 0.01
    capacitor_tolerance_fraction: float = 0.05

    def __post_init__(self) -> None:
        if min(self.r1_ohm, self.r2_ohm, self.c1_f, self.c2_f) <= 0:
            raise ValueError("filter components must be positive")
        if self.return_match_ohm <= 0:
            raise ValueError("single-ended return matching resistance must be positive")

    def coefficients(
        self,
        source_resistance_ohm: float,
        load_resistance_ohm: float,
        *,
        load_capacitance_f: float = 0.0,
        r1_scale: float = 1.0,
        r2_scale: float = 1.0,
        c1_scale: float = 1.0,
        c2_scale: float = 1.0,
    ) -> tuple[float, float, float, float]:
        """Return D0, D1, D2, K for H(s)=K/(D0+D1*s+D2*s²)."""
        if source_resistance_ohm < 0 or load_resistance_ohm <= 0:
            raise ValueError("invalid source or load resistance")
        if load_capacitance_f < 0 or not math.isfinite(load_capacitance_f):
            raise ValueError("load capacitance must be finite and non-negative")
        r1 = source_resistance_ohm + self.r1_ohm * r1_scale
        r2 = self.r2_ohm * r2_scale
        c1 = self.c1_f * c1_scale
        c2 = self.c2_f * c2_scale + load_capacitance_f
        g1, g2, gl = 1.0 / r1, 1.0 / r2, 1.0 / load_resistance_ohm
        d0 = g1 * g2 + g1 * gl + g2 * gl
        d1 = (g1 + g2) * c2 + c1 * (g2 + gl)
        d2 = c1 * c2
        return d0, d1, d2, g1 * g2

    def transfer(
        self,
        frequency_hz: np.ndarray | float,
        source_resistance_ohm: float = 100.0,
        load_resistance_ohm: float = 1_000_000.0,
        *,
        load_capacitance_f: float = 0.0,
        **scales: float,
    ) -> np.ndarray:
        """Exact small-signal transfer of the two-node passive ladder."""
        frequency = np.asarray(frequency_hz, dtype=np.float64)
        d0, d1, d2, numerator = self.coefficients(
            source_resistance_ohm,
            load_resistance_ohm,
            load_capacitance_f=load_capacitance_f,
            **scales,
        )
        s = 1j * 2.0 * np.pi * frequency
        return numerator / (d0 + d1 * s + d2 * s * s)

    def low_frequency_group_delay_s(
        self,
        source_resistance_ohm: float = 100.0,
        load_resistance_ohm: float = 1_000_000.0,
        *,
        load_capacitance_f: float = 0.0,
    ) -> float:
        d0, d1, _, _ = self.coefficients(
            source_resistance_ohm,
            load_resistance_ohm,
            load_capacitance_f=load_capacitance_f,
        )
        return d1 / d0

    def return_match_error_fraction(self, source_resistance_ohm: float = 100.0) -> float:
        signal_source = source_resistance_ohm + self.r1_ohm + self.r2_ohm
        return abs(self.return_match_ohm - signal_source) / signal_source


@dataclass(frozen=True)
class HallAFEArchitecture:
    sensor: HallA2Candidate = HallA2Candidate()
    adc: ADS9324Candidate = ADS9324Candidate()
    filter: PassiveChannelFilter = PassiveChannelFilter()
    sample_rate_hz: int = 96_000
    string_channels: int = 7
    outer_reference_channels: int = 2
    sensor_supply_monitor_channels: int = 1
    reserved_adc_channels: int = 6
    sensor_supply_divider_top_ohm: float = 10_000.0
    sensor_supply_divider_bottom_ohm: float = 10_000.0
    supply_monitor_return_match_ohm: float = 4_990.0

    def __post_init__(self) -> None:
        if self.sample_rate_hz <= 0 or self.sample_rate_hz > self.adc.maximum_sample_rate_hz:
            raise ValueError("sample rate must be within ADC capability")
        if self.string_channels != 7 or self.outer_reference_channels != 2:
            raise ValueError("architecture requires seven strings and two outer references")
        if self.active_channels > self.adc.channels:
            raise ValueError("active channel count exceeds ADC channel count")

    @property
    def sensor_channels(self) -> int:
        return self.string_channels + self.outer_reference_channels

    @property
    def active_channels(self) -> int:
        return self.sensor_channels + self.sensor_supply_monitor_channels

    @property
    def unused_channels(self) -> int:
        return self.adc.channels - self.active_channels

    @property
    def nyquist_hz(self) -> float:
        return self.sample_rate_hz / 2.0

    @property
    def adc_serial_frame_bits_per_conversion(self) -> int:
        """Full 16-channel serial packet width, including the 24-bit container."""
        return self.adc.channels * self.adc.output_packet_bits

    @property
    def adc_serial_sclk_cycles_per_conversion(self) -> int:
        if self.adc_serial_frame_bits_per_conversion % self.adc.output_data_lanes:
            raise ValueError("serial frame width is not divisible by data-lane count")
        return self.adc_serial_frame_bits_per_conversion // self.adc.output_data_lanes

    @property
    def adc_serial_wire_data_rate_bps(self) -> int:
        return self.adc_serial_frame_bits_per_conversion * self.sample_rate_hz

    @property
    def four_lane_sclk_data_only_lower_bound_hz(self) -> float:
        return self.adc_serial_sclk_cycles_per_conversion * self.sample_rate_hz

    @property
    def adc_serial_transfer_time_at_max_sclk_s(self) -> float:
        return self.adc_serial_sclk_cycles_per_conversion / self.adc.maximum_sclk_hz

    @property
    def raw_data_rate_bps(self) -> int:
        """16-bit conversion-information payload for assigned observations.

        This is not the ADS9324 serial wire rate; each 16-bit result is carried
        in a 24-bit packet when oversampling is disabled.
        """
        return self.active_channels * self.sample_rate_hz * self.adc.resolution_bits

    @property
    def full_adc_data_rate_bps(self) -> int:
        """16-bit conversion-information payload for all ADC channels.

        Use adc_serial_wire_data_rate_bps for actual interface framing.
        """
        return self.adc.channels * self.sample_rate_hz * self.adc.resolution_bits

    @property
    def field_per_lsb_mt(self) -> float:
        return self.adc.lsb_v / self.sensor.sensitivity_v_per_mt

    @property
    def supply_divider_ratio_loaded(self) -> float:
        """Divider ratio including the ADS9324 1 MΩ input load."""
        top = self.sensor_supply_divider_top_ohm
        bottom = self.sensor_supply_divider_bottom_ohm
        loaded_bottom = 1.0 / (1.0 / bottom + 1.0 / self.adc.input_resistance_ohm)
        return loaded_bottom / (top + loaded_bottom)

    def passive_transfer(
        self,
        frequency_hz: np.ndarray | float,
        *,
        source_resistance_ohm: float | None = None,
        **filter_scales: float,
    ) -> np.ndarray:
        """Hall pole × external passive AFE × ADS9324 pin loading.

        This is the network directly represented by the SPICE deck at AINP
        and AINM. It deliberately excludes the ADC's internal low-bandwidth
        response so the measured pin transfer can be checked independently.
        """
        frequency = np.asarray(frequency_hz, dtype=np.float64)
        source_resistance = (
            self.sensor.source_resistance_ohm_assumption
            if source_resistance_ohm is None
            else float(source_resistance_ohm)
        )
        if not math.isfinite(source_resistance) or source_resistance < 0:
            raise ValueError("source resistance must be finite and non-negative")
        hall_pole = 1.0 / (1.0 + 1j * frequency / self.sensor.bandwidth_hz)
        rc = self.filter.transfer(
            frequency,
            source_resistance_ohm=source_resistance,
            load_resistance_ohm=self.adc.input_resistance_ohm,
            load_capacitance_f=self.adc.input_capacitance_f,
            **filter_scales,
        )
        return hall_pole * rc

    def adc_response(self, frequency_hz: np.ndarray | float) -> np.ndarray:
        """TI digitized typical magnitude plus separate 6.2 µs scalar delay.

        TI publishes the typical ±5 V magnitude curve but not a frequency-
        resolved phase curve. The only phase term used here is the separately
        specified typical bulk-delay value; no frequency-dependent phase or
        group-delay curve is inferred.
        """
        frequency = np.asarray(frequency_hz, dtype=np.float64)
        magnitude_reference = Stage2AnalogPath(
            adc_low_bandwidth_hz_typical=self.adc.low_bandwidth_hz,
            adc_low_bandwidth_phase_delay_s_typical=(
                self.adc.low_bandwidth_phase_delay_s
            ),
        )
        magnitude_db = magnitude_reference.adc_low_bandwidth_magnitude_db(
            frequency
        )
        magnitude = 10.0 ** (magnitude_db / 20.0)
        bulk_delay = np.exp(
            -1j * 2.0 * np.pi * frequency
            * self.adc.low_bandwidth_phase_delay_s
        )
        return magnitude * bulk_delay

    def transfer(
        self,
        frequency_hz: np.ndarray | float,
        *,
        source_resistance_ohm: float | None = None,
        **filter_scales: float,
    ) -> np.ndarray:
        """Complete Hall/AFE/ADC magnitude model with separate scalar delay.

        The external passive network is calculated from its exact loaded
        two-node circuit. The ADS9324 magnitude term uses the manually
        digitized TI SBASB22 typical ±5 V response; the 6.2 µs typical phase
        delay is applied separately. No frequency-dependent phase curve is
        claimed because TI does not publish one.
        """
        frequency = np.asarray(frequency_hz, dtype=np.float64)
        return self.passive_transfer(
            frequency,
            source_resistance_ohm=source_resistance_ohm,
            **filter_scales,
        ) * self.adc_response(frequency)

    def attenuation_db(
        self,
        frequency_hz: float,
        *,
        source_resistance_ohm: float | None = None,
        **filter_scales: float,
    ) -> float:
        return 20.0 * math.log10(
            abs(
                self.transfer(
                    frequency_hz,
                    source_resistance_ohm=source_resistance_ohm,
                    **filter_scales,
                )
            )
        )

    def dc_bounds(self) -> dict[str, float]:
        minimum, maximum = self.sensor.output_bounds()
        cm_max = maximum / 2.0
        return {
            "sensor_output_min_v": minimum,
            "sensor_output_max_v": maximum,
            "adc_positive_range_margin_v": self.adc.single_ended_range_v - maximum,
            "adc_common_mode_max_v": cm_max,
            "adc_common_mode_margin_v": self.adc.common_mode_limit_v - cm_max,
            "sensor_low_rail_margin_v": minimum - self.sensor.output_min_v,
            "sensor_high_rail_margin_v": self.sensor.supply_min_v - self.sensor.output_headroom_v - maximum,
        }

    def noise_budget(self) -> dict[str, float]:
        """Integrate sensor noise only over the digitized ADS9324 response range.

        The TI magnitude digitization ends at 500 kHz. Do not extrapolate it
        above the published plot merely to retain the former 2 MHz one-pole
        integration range. The returned ENBW is explicitly band-limited; noise
        above the digitized range and its alias contribution remain unmodelled.
        """
        maximum_digitized_hz = float(ADS9324_LOW_BW_RESPONSE_FREQUENCY_HZ[-1])
        requested_upper_hz = max(2_000_000.0, self.sample_rate_hz * 20.0)
        integration_upper_hz = min(requested_upper_hz, maximum_digitized_hz)
        frequencies = np.geomspace(0.1, integration_upper_hz, 50_000)
        magnitude_squared = np.abs(self.transfer(frequencies)) ** 2
        enbw_hz = float(np.trapezoid(magnitude_squared, frequencies))
        sensor_noise_rms_mt = (
            self.sensor.input_noise_density_mt_sqrt_hz * math.sqrt(enbw_hz)
        )
        sensor_noise_pp_mt = 6.6 * sensor_noise_rms_mt
        adc_noise_rms_v = self.adc.noise_rms_v_from_snr()
        adc_noise_rms_mt = adc_noise_rms_v / self.sensor.sensitivity_v_per_mt
        quant_noise_rms_mt = (
            self.adc.quantization_noise_rms_v / self.sensor.sensitivity_v_per_mt
        )
        total_noise_rms_mt = math.sqrt(
            sensor_noise_rms_mt**2 + adc_noise_rms_mt**2 + quant_noise_rms_mt**2
        )
        return {
            "analog_noise_equivalent_bandwidth_hz": enbw_hz,
            "noise_integration_upper_frequency_hz": integration_upper_hz,
            "noise_above_digitized_adc_response_is_unmodelled": bool(
                requested_upper_hz > maximum_digitized_hz
            ),
            "hall_sensor_noise_rms_mt_estimate": sensor_noise_rms_mt,
            "hall_sensor_noise_pp_mt_estimate": sensor_noise_pp_mt,
            "hall_sensor_noise_pp_mv_estimate": sensor_noise_pp_mt * self.sensor.sensitivity_v_per_mt * 1000.0,
            "adc_snr_noise_rms_v_estimate": adc_noise_rms_v,
            "adc_snr_noise_rms_mt_estimate": adc_noise_rms_mt,
            "quantization_noise_rms_mt": quant_noise_rms_mt,
            "combined_noise_rms_mt_estimate": total_noise_rms_mt,
        }

    def filter_corner_sweep(self) -> dict[str, float]:
        """Evaluate nominal and passive-component tolerance corners."""
        corners = (
            (1.01, 1.01, 1.05, 1.05),
            (0.99, 0.99, 0.95, 0.95),
            (1.01, 0.99, 1.05, 0.95),
            (0.99, 1.01, 0.95, 1.05),
        )
        nyquist = self.nyquist_hz
        at_band = []
        at_nyquist = []
        external_corners = []
        for r1, r2, c1, c2 in corners:
            scale = {"r1_scale": r1, "r2_scale": r2, "c1_scale": c1, "c2_scale": c2}
            at_band.append(self.attenuation_db(8_000.0, **scale))
            at_nyquist.append(self.attenuation_db(nyquist, **scale))
            transfer = self.filter.transfer(
                np.geomspace(1.0, 1_000_000.0, 8_000),
                source_resistance_ohm=self.sensor.source_resistance_ohm_assumption,
                load_resistance_ohm=self.adc.input_resistance_ohm,
                load_capacitance_f=self.adc.input_capacitance_f,
                **scale,
            )
            freqs = np.geomspace(1.0, 1_000_000.0, 8_000)
            external_corners.append(
                float(freqs[np.argmin(np.abs(np.abs(transfer) - 1.0 / math.sqrt(2.0)))])
            )
        return {
            "passband_loss_8khz_worst_db": -min(at_band),
            "nyquist_attenuation_worst_db": -max(at_nyquist),
            "external_filter_corner_min_hz": min(external_corners),
            "external_filter_corner_max_hz": max(external_corners),
        }


def run_hall_afe_study(architecture: HallAFEArchitecture | None = None) -> dict:
    """Return a machine-readable, explicitly non-bench design characterization."""
    design = architecture or HallAFEArchitecture()
    bounds = design.dc_bounds()
    noise = design.noise_budget()
    corners = design.filter_corner_sweep()
    external_delay_us = (
        design.filter.low_frequency_group_delay_s(
            design.sensor.source_resistance_ohm_assumption,
            design.adc.input_resistance_ohm,
            load_capacitance_f=design.adc.input_capacitance_f,
        ) * 1e6
    )
    sensor_filter_delay_us = 1e6 / (2.0 * math.pi * design.sensor.bandwidth_hz)
    raw = design.raw_data_rate_bps
    full = design.full_adc_data_rate_bps
    report = {
        "status": "completed",
        "evidence_class": "datasheet_calculation_and_synthetic_transfer_model",
        "design_status": "candidate_topology_not_released",
        "sensor": {
            "candidate": "DRV5055A2",
            "supply_nominal_v": design.sensor.supply_nominal_v,
            "supply_min_v": design.sensor.supply_min_v,
            "supply_max_v": design.sensor.supply_max_v,
            "sensitivity_v_per_mt_typical": design.sensor.sensitivity_v_per_mt,
            "sensitivity_min_v_per_mt": design.sensor.sensitivity_min_v_per_mt,
            "sensitivity_max_v_per_mt": design.sensor.sensitivity_max_v_per_mt,
            "linear_field_range_mt_minimum_at_25c": design.sensor.linear_field_range_mt,
            "design_field_limit_mt": design.sensor.design_field_limit_mt,
            "bandwidth_hz_typical": design.sensor.bandwidth_hz,
            "propagation_delay_s_typical": design.sensor.propagation_delay_s,
            "input_noise_density_mt_sqrt_hz_typical": design.sensor.input_noise_density_mt_sqrt_hz,
            "integrated_input_noise_pp_mt_typical": design.sensor.integrated_input_noise_pp_mt,
            "source_resistance_ohm_assumption": design.sensor.source_resistance_ohm_assumption,
            "supply_status": design.sensor.supply_status,
        },
        "adc": {
            "candidate": "ADS9324",
            "channels": design.adc.channels,
            "resolution_bits": design.adc.resolution_bits,
            "maximum_sample_rate_hz": design.adc.maximum_sample_rate_hz,
            "sample_rate_hz_candidate": design.sample_rate_hz,
            "input_mode": "single-ended",
            "input_range_v_peak": design.adc.single_ended_range_v,
            "input_impedance_ohm": design.adc.input_resistance_ohm,
            "input_capacitance_f_typical": design.adc.input_capacitance_f,
            "low_bandwidth_filter_hz_typical": design.adc.low_bandwidth_hz,
            "low_bandwidth_magnitude_response_source": "TI SBASB22 manually digitized typical ±5 V curve, 20 points",
            "low_bandwidth_magnitude_digitization_uncertainty_db_estimate": 0.5,
            "low_bandwidth_phase_model": "separate scalar typical bulk delay only; no frequency-resolved phase curve published",
            "low_bandwidth_phase_delay_s_typical": design.adc.low_bandwidth_phase_delay_s,
            "snr_db_typical": design.adc.snr_db_typical,
            "snr_test_condition": "single-ended, low-bandwidth, ±5 V input range",
            "lsb_v": design.adc.lsb_v,
            "field_per_lsb_mt_nominal": design.field_per_lsb_mt,
            "noise_estimates_are_typical_not_guaranteed": True,
        },
        "channel_map": {
            "adc_channels_1_to_7": "seven independent string Hall sensors",
            "adc_channels_8_to_9": "left and right outer Hall reference sensors, independently digitized",
            "adc_channel_10": "5 V sensor rail monitor using a 1:2 divider",
            "adc_channels_11_to_16": "reserved; no active assignment",
            "sensor_channel_count": design.sensor_channels,
            "active_channel_count": design.active_channels,
            "unused_channel_count": design.unused_channels,
            "no_pre_adc_summing": True,
        },
        "passive_filter": {
            "topology": "two-stage series-R / shunt-C passive ladder at each sensor input",
            "r1_ohm": design.filter.r1_ohm,
            "r2_ohm": design.filter.r2_ohm,
            "c1_f": design.filter.c1_f,
            "c2_f": design.filter.c2_f,
            "return_match_ohm": design.filter.return_match_ohm,
            "source_resistance_ohm_assumption": design.sensor.source_resistance_ohm_assumption,
            "adc_input_load_ohm": design.adc.input_resistance_ohm,
            "adc_input_capacitance_f": design.adc.input_capacitance_f,
            "return_match_error_fraction": design.filter.return_match_error_fraction(
                design.sensor.source_resistance_ohm_assumption
            ),
            "low_frequency_group_delay_us": external_delay_us,
            "tolerance_sweep": corners,
        },
        "sampling_and_transport": {
            "sample_rate_hz": design.sample_rate_hz,
            "nyquist_hz": design.nyquist_hz,
            "active_channel_16bit_conversion_payload_rate_bps": raw,
            "all_16_channel_16bit_conversion_payload_rate_bps": full,
            "conversion_payload_rates_exclude_24bit_serial_packet_padding": True,
            "serial_packet_bits_per_channel": design.adc.output_packet_bits,
            "serialized_bits_per_conversion_frame": design.adc_serial_frame_bits_per_conversion,
            "data_lane_count": design.adc.output_data_lanes,
            "data_lanes": ["D7", "D6", "D5", "D4"],
            "sclk_cycles_per_conversion_frame": design.adc_serial_sclk_cycles_per_conversion,
            "serial_wire_data_rate_bps": design.adc_serial_wire_data_rate_bps,
            "four_lane_sclk_data_only_lower_bound_hz": design.four_lane_sclk_data_only_lower_bound_hz,
            "sclk_max_hz": design.adc.maximum_sclk_hz,
            "serial_read_time_at_max_sclk_us": design.adc_serial_transfer_time_at_max_sclk_s * 1e6,
            "serial_framing_source": "TI ADS9324 SBASB22 Section 7.3.14: 16-bit results are MSB-first in 24-bit packets; four-lane mode uses D7:D4",
            "transport_rates_exclude_protocol_overhead": True,
        },
        "dc_and_headroom": bounds,
        "noise_budget": noise,
        "latency_components_us": {
            "hall_datasheet_propagation_delay": design.sensor.propagation_delay_s * 1e6,
            "hall_one_pole_low_frequency_group_delay_model": sensor_filter_delay_us,
            "external_passive_filter_low_frequency_group_delay_model": external_delay_us,
            "adc_datasheet_low_bandwidth_phase_delay": design.adc.low_bandwidth_phase_delay_s * 1e6,
            "note": "The sensor propagation-delay metric may overlap its small-signal phase/group delay; do not add both as a guaranteed measured end-to-end delay.",
        },
        "acceptance_checks": {
            "design_field_stays_inside_sensor_linear_range": design.sensor.design_field_limit_mt < design.sensor.linear_field_range_mt,
            "sensor_output_within_adc_range": bounds["adc_positive_range_margin_v"] > 0,
            "single_ended_common_mode_within_limit": bounds["adc_common_mode_margin_v"] > 0,
            "sensor_output_stays_inside_sensor_linear_output_rails": (
                bounds["sensor_low_rail_margin_v"] > 0
                and bounds["sensor_high_rail_margin_v"] > 0
            ),
            "passband_loss_8khz_worst_corner_le_2db": corners["passband_loss_8khz_worst_db"] <= 2.0,
            "nyquist_attenuation_worst_corner_ge_20db": corners["nyquist_attenuation_worst_db"] >= 20.0,
            "sample_rate_within_adc_maximum": design.sample_rate_hz <= design.adc.maximum_sample_rate_hz,
            "all_nine_sensor_channels_fit": design.sensor_channels <= design.adc.channels,
        },
        "limitations": [
            "DRV5055A2 transfer is treated as ratiometric and linear inside its datasheet field range; real magnet/string field maps are not measured.",
            "Sensor bandwidth is represented by a first-order pole. The ADC low-bandwidth magnitude uses the manually digitized TI typical ±5 V curve with estimated ±0.5 dB digitization uncertainty; the separate typical 6.2 us phase-delay value is a scalar bulk delay only, not a frequency-resolved phase curve.",
            "The passive RC ladder is an exact two-node linear small-signal model, but component parasitics and PCB coupling are excluded.",
            "The 100 ohm Hall output resistance is an explicit modeling assumption and must be swept until the source impedance is characterized.",
            "Sensor-noise ENBW integration is truncated at 500 kHz, the upper edge of the digitized TI typical magnitude curve; noise/alias contributions above that frequency are not extrapolated or included.",
            "ADC SNR-derived noise is a typical full-scale estimate; actual noise at the selected conversion rate and input range requires datasheet-condition reconciliation.",
            "The outer sensors are modeled as independent observations; ambient-field spatial response and magnetic coupling are not yet physically identified.",
            "The 5 V sensor rail monitor includes a 1 MΩ input-loading correction in the reported divider ratio; resistor tolerance and ADC input-resistance uncertainty remain to be swept.",
            "No schematic ERC, SPICE vendor macro-model, physical sensor measurement, magnetic simulation, package selection, footprint, PCB, or firmware timing is included.",
        ],
    }
    return report


def assert_hall_afe_acceptance(report: dict) -> None:
    checks = report["acceptance_checks"]
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise AssertionError("Hall AFE candidate failed: " + ", ".join(failed))
