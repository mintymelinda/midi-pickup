"""Stage 3 ADS9324 calibration and independent thermal-domain model.

The model separates Hall sensor, permanent magnet, ADC core and internal
reference temperatures. It uses the ordinary single-ended ±5 V ADS9324 table,
not the separate single-ended/open-wire-safe or differential tables.
"""
from __future__ import annotations

from dataclasses import dataclass
import itertools
import math
from typing import Any

from magnetic_temperature import (
    MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C,
    OPERATING_TEMPERATURE_MAX_C,
    OPERATING_TEMPERATURE_MIN_C,
    REFERENCE_TEMPERATURE_C,
    SENSOR_COMPENSATION_MAX_PERCENT_PER_C,
    SENSOR_COMPENSATION_MIN_PERCENT_PER_C,
    SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C,
    MagnetThermalScenario,
    evaluate_temperature_response,
)

# TI ADS9324 SBASB22 (December 2025), §5.5, DC PERFORMANCE - SINGLE-ENDED,
# VFSR = ±5 V and full operating temperature range:
# offset thermal drift MIN/MAX = 1/3 ppm/°C; gain drift MIN/MAX = 0.8/2.5.
# The applicable rows do not publish typical values.
ADS9324_SINGLE_ENDED_OFFSET_DRIFT_MIN_PPM_PER_C = 1.0
ADS9324_SINGLE_ENDED_OFFSET_DRIFT_MAX_PPM_PER_C = 3.0
ADS9324_SINGLE_ENDED_GAIN_DRIFT_MIN_PPM_PER_C = 0.8
ADS9324_SINGLE_ENDED_GAIN_DRIFT_MAX_PPM_PER_C = 2.5

# TI SBASB22 §5.5, INTERNAL REFERENCE: 4.096 V typical and
# 15 ppm/°C typical temperature drift; no min/max drift value is listed.
ADS9324_REFERENCE_V_TYPICAL = 4.096
ADS9324_REFERENCE_TEMP_DRIFT_TYP_PPM_PER_C = 15.0

ADS9324_INPUT_RANGE_PEAK_V = 5.0
ADS9324_INPUT_RANGE_SPAN_V = 10.0
ADS9324_RESOLUTION_BITS = 16
ADS9324_REFERENCE_TEMPERATURE_C = 25.0
ADS9324_CALIBRATION_WAIT_CONVERSIONS = 100_000
ADS9324_SINGLE_SHOT_CALIBRATION_WAIT_S = 0.125

# Stage 2 reference fixture: nominal A2 sensor and explicit bias/ambient field.
HALL_SENSOR_SUPPLY_V = 5.0
DRV5055A2_SENSITIVITY_V_PER_MT = 0.050
STAGE2_STATIC_MAGNET_BIAS_MT = 8.0
STAGE2_AMBIENT_FIELD_MT = 0.10
REFERENCE_HALL_OUTPUT_V = (
    HALL_SENSOR_SUPPLY_V / 2.0
    + DRV5055A2_SENSITIVITY_V_PER_MT
    * (STAGE2_STATIC_MAGNET_BIAS_MT + STAGE2_AMBIENT_FIELD_MT)
)

TEMPERATURE_POINTS_C = (
    OPERATING_TEMPERATURE_MIN_C,
    REFERENCE_TEMPERATURE_C,
    85.0,
    OPERATING_TEMPERATURE_MAX_C,
)
OFFSET_DRIFT_MAGNITUDES_PPM_PER_C = (
    ADS9324_SINGLE_ENDED_OFFSET_DRIFT_MIN_PPM_PER_C,
    ADS9324_SINGLE_ENDED_OFFSET_DRIFT_MAX_PPM_PER_C,
)
GAIN_DRIFT_MAGNITUDES_PPM_PER_C = (
    ADS9324_SINGLE_ENDED_GAIN_DRIFT_MIN_PPM_PER_C,
    ADS9324_SINGLE_ENDED_GAIN_DRIFT_MAX_PPM_PER_C,
)
ADC_CALIBRATION_POLICIES = (
    "calibration_held_at_25c",
    "adc_cal_retriggered_at_operating_temperature",
)
DRIFT_POLARITIES = (-1.0, 1.0)
QUIESCENT_DRIFT_CORNERS = (-0.01, 0.0, 0.01)


@dataclass(frozen=True)
class ADS9324TemperatureCalibrationScenario:
    """ADC temperature, selected datasheet drift bounds, and calibration policy."""

    adc_temperature_c: float
    offset_drift_ppm_per_c: float
    gain_drift_ppm_per_c: float
    offset_drift_sign: float = 1.0
    gain_drift_sign: float = 1.0
    reference_drift_sign: float = 1.0
    calibration_policy: str = "calibration_held_at_25c"
    calibration_reference_temperature_c: float = 25.0

    def __post_init__(self) -> None:
        for name, value in (
            ("ADC temperature", self.adc_temperature_c),
            ("calibration reference temperature", self.calibration_reference_temperature_c),
        ):
            if (
                not math.isfinite(value)
                or value < OPERATING_TEMPERATURE_MIN_C
                or value > OPERATING_TEMPERATURE_MAX_C
            ):
                raise ValueError(f"{name} must be within -40°C to +125°C")
        if self.offset_drift_ppm_per_c not in OFFSET_DRIFT_MAGNITUDES_PPM_PER_C:
            raise ValueError("offset drift coefficient must be a published single-ended min/max value")
        if self.gain_drift_ppm_per_c not in GAIN_DRIFT_MAGNITUDES_PPM_PER_C:
            raise ValueError("gain drift coefficient must be a published single-ended min/max value")
        for name, value in (
            ("offset drift sign", self.offset_drift_sign),
            ("gain drift sign", self.gain_drift_sign),
            ("reference drift sign", self.reference_drift_sign),
        ):
            if value not in DRIFT_POLARITIES:
                raise ValueError(f"{name} must be -1 or +1")
        if self.calibration_policy not in ADC_CALIBRATION_POLICIES:
            raise ValueError("unsupported ADS9324 calibration policy")
        if (
            self.calibration_policy == "calibration_held_at_25c"
            and not math.isclose(
                self.calibration_reference_temperature_c,
                ADS9324_REFERENCE_TEMPERATURE_C,
                abs_tol=1e-9,
            )
        ):
            raise ValueError("the held-calibration reference is fixed at 25°C")

    @property
    def adc_core_delta_temperature_c(self) -> float:
        if self.calibration_policy == "adc_cal_retriggered_at_operating_temperature":
            return 0.0
        return self.adc_temperature_c - self.calibration_reference_temperature_c

    @property
    def reference_delta_temperature_c(self) -> float:
        return self.adc_temperature_c - ADS9324_REFERENCE_TEMPERATURE_C


@dataclass(frozen=True)
class ADS9324TemperatureError:
    """Equivalent-input ADC thermal terms before quantization."""

    adc_core_offset_error_v: float
    adc_core_gain_factor: float
    internal_reference_voltage_v: float
    internal_reference_gain_factor: float
    combined_adc_gain_factor: float
    combined_gain_error_ppm: float


@dataclass(frozen=True)
class ADCConversionResult:
    """Equivalent-input voltage, code, reconstruction and clipping state."""

    pre_quantization_voltage_v: float
    adc_code: int
    reconstructed_voltage_v: float
    clipped: bool
    quantization_error_v: float


def evaluate_ads9324_temperature_error(
    scenario: ADS9324TemperatureCalibrationScenario,
) -> ADS9324TemperatureError:
    """Evaluate offset, core gain and internal-reference drift separately.

    Offset drift is converted to equivalent input volts using the 10 V
    full-scale span as an explicit ppm-of-FSR convention. Core gain drift is
    multiplicative. Internal VREF drift changes the conversion scale
    independently because TI explicitly excludes it from the gain-drift row.
    """
    core_delta_c = scenario.adc_core_delta_temperature_c
    reference_delta_c = scenario.reference_delta_temperature_c

    offset_error_v = (
        scenario.offset_drift_sign
        * scenario.offset_drift_ppm_per_c
        * 1e-6
        * core_delta_c
        * ADS9324_INPUT_RANGE_SPAN_V
    )
    core_gain_factor = (
        1.0
        + scenario.gain_drift_sign
        * scenario.gain_drift_ppm_per_c
        * 1e-6
        * core_delta_c
    )
    reference_fractional_drift = (
        scenario.reference_drift_sign
        * ADS9324_REFERENCE_TEMP_DRIFT_TYP_PPM_PER_C
        * 1e-6
        * reference_delta_c
    )
    reference_voltage = ADS9324_REFERENCE_V_TYPICAL * (
        1.0 + reference_fractional_drift
    )
    if reference_voltage <= 0.0 or not math.isfinite(reference_voltage):
        raise ValueError("internal reference model produced an invalid voltage")
    reference_gain_factor = ADS9324_REFERENCE_V_TYPICAL / reference_voltage
    combined_gain_factor = core_gain_factor * reference_gain_factor
    return ADS9324TemperatureError(
        adc_core_offset_error_v=offset_error_v,
        adc_core_gain_factor=core_gain_factor,
        internal_reference_voltage_v=reference_voltage,
        internal_reference_gain_factor=reference_gain_factor,
        combined_adc_gain_factor=combined_gain_factor,
        combined_gain_error_ppm=(combined_gain_factor - 1.0) * 1e6,
    )


def convert_ads9324_with_temperature_error(
    input_voltage_v: float,
    scenario: ADS9324TemperatureCalibrationScenario,
) -> tuple[ADCConversionResult, ADS9324TemperatureError]:
    """Apply equivalent-input thermal errors and the nominal 16-bit quantizer."""
    if not math.isfinite(input_voltage_v):
        raise ValueError("ADC input voltage must be finite")
    error = evaluate_ads9324_temperature_error(scenario)
    pre_quantization = (
        input_voltage_v * error.combined_adc_gain_factor
        + error.adc_core_offset_error_v
    )
    quantizer_scale = 1 << (ADS9324_RESOLUTION_BITS - 1)
    raw_code = int(round(
        pre_quantization
        / ADS9324_INPUT_RANGE_PEAK_V
        * quantizer_scale
    ))
    clipped = abs(pre_quantization) >= ADS9324_INPUT_RANGE_PEAK_V
    code = min(max(raw_code, -quantizer_scale), quantizer_scale - 1)
    reconstructed = (
        code * ADS9324_INPUT_RANGE_PEAK_V / quantizer_scale
    )
    return (
        ADCConversionResult(
            pre_quantization_voltage_v=pre_quantization,
            adc_code=code,
            reconstructed_voltage_v=reconstructed,
            clipped=clipped,
            quantization_error_v=reconstructed - pre_quantization,
        ),
        error,
    )


def evaluate_end_to_end_temperature_case(
    *,
    sensor_temperature_c: float,
    magnet_temperature_c: float,
    adc_temperature_c: float,
    magnet_material: str,
    sensor_compensation_percent_per_c: float,
    quiescent_drift_fraction: float,
    offset_drift_ppm_per_c: float,
    gain_drift_ppm_per_c: float,
    offset_drift_sign: float,
    gain_drift_sign: float,
    reference_drift_sign: float,
    calibration_policy: str,
) -> dict[str, Any]:
    """Compose independent Hall/magnet and ADC temperatures for one DC case."""
    if magnet_material not in MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C:
        raise ValueError("magnet material must be NdFeB or ferrite")
    magnet_coefficient = MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C[
        magnet_material
    ]
    hall_scenario = MagnetThermalScenario(
        sensor_temperature_c=sensor_temperature_c,
        magnet_temperature_c=magnet_temperature_c,
        magnet_field_temperature_coefficient_percent_per_c=magnet_coefficient,
        sensor_sensitivity_compensation_percent_per_c=(
            sensor_compensation_percent_per_c
        ),
        quiescent_drift_fraction=quiescent_drift_fraction,
    )
    hall_response = evaluate_temperature_response(hall_scenario)

    magnet_field_mt = STAGE2_STATIC_MAGNET_BIAS_MT * hall_response.magnet_field_factor
    sensor_input_field_mt = magnet_field_mt + STAGE2_AMBIENT_FIELD_MT
    hall_voltage_v = (
        HALL_SENSOR_SUPPLY_V / 2.0
        + quiescent_drift_fraction * HALL_SENSOR_SUPPLY_V
        + DRV5055A2_SENSITIVITY_V_PER_MT
        * hall_response.sensor_sensitivity_factor
        * sensor_input_field_mt
    )
    adc_scenario = ADS9324TemperatureCalibrationScenario(
        adc_temperature_c=adc_temperature_c,
        offset_drift_ppm_per_c=offset_drift_ppm_per_c,
        gain_drift_ppm_per_c=gain_drift_ppm_per_c,
        offset_drift_sign=offset_drift_sign,
        gain_drift_sign=gain_drift_sign,
        reference_drift_sign=reference_drift_sign,
        calibration_policy=calibration_policy,
    )
    adc_conversion, adc_error = convert_ads9324_with_temperature_error(
        hall_voltage_v,
        adc_scenario,
    )

    hall_delta_v = hall_voltage_v - REFERENCE_HALL_OUTPUT_V
    adc_measurement_error_v = adc_conversion.reconstructed_voltage_v - hall_voltage_v
    total_delta_v = adc_conversion.reconstructed_voltage_v - REFERENCE_HALL_OUTPUT_V
    return {
        "sensor_temperature_c": sensor_temperature_c,
        "magnet_temperature_c": magnet_temperature_c,
        "adc_temperature_c": adc_temperature_c,
        "magnet_material": magnet_material,
        "magnet_field_temperature_coefficient_percent_per_c_typical": magnet_coefficient,
        "sensor_compensation_percent_per_c": sensor_compensation_percent_per_c,
        "quiescent_drift_fraction_of_vcc": quiescent_drift_fraction,
        "magnet_field_factor": hall_response.magnet_field_factor,
        "sensor_sensitivity_factor": hall_response.sensor_sensitivity_factor,
        "combined_hall_magnet_field_to_output_factor": (
            hall_response.combined_field_to_output_factor
        ),
        "magnet_only_field_mt": magnet_field_mt,
        "sensor_input_field_mt_including_ambient": sensor_input_field_mt,
        "hall_analog_output_voltage_v": hall_voltage_v,
        "adc_calibration_policy": calibration_policy,
        "adc_core_calibration_delta_temperature_c": (
            adc_scenario.adc_core_delta_temperature_c
        ),
        "offset_drift_bound_ppm_per_c": offset_drift_ppm_per_c,
        "gain_drift_bound_ppm_per_c": gain_drift_ppm_per_c,
        "adc_core_offset_error_v": adc_error.adc_core_offset_error_v,
        "adc_core_gain_factor": adc_error.adc_core_gain_factor,
        "internal_reference_voltage_v": adc_error.internal_reference_voltage_v,
        "internal_reference_gain_factor": adc_error.internal_reference_gain_factor,
        "combined_adc_gain_error_ppm": adc_error.combined_gain_error_ppm,
        "adc_pre_quantization_voltage_v": adc_conversion.pre_quantization_voltage_v,
        "adc_code": adc_conversion.adc_code,
        "adc_reconstructed_voltage_v": adc_conversion.reconstructed_voltage_v,
        "adc_clipped": adc_conversion.clipped,
        "adc_quantization_error_v": adc_conversion.quantization_error_v,
        "sensor_magnet_output_delta_v_vs_25c_reference": hall_delta_v,
        "adc_measurement_error_v": adc_measurement_error_v,
        "total_output_delta_v_vs_25c_reference": total_delta_v,
        "sensor_magnet_field_equivalent_error_mt": (
            hall_delta_v / DRV5055A2_SENSITIVITY_V_PER_MT
        ),
        "adc_field_equivalent_error_mt": (
            adc_measurement_error_v / DRV5055A2_SENSITIVITY_V_PER_MT
        ),
        "total_field_equivalent_error_mt": (
            total_delta_v / DRV5055A2_SENSITIVITY_V_PER_MT
        ),
    }


def build_end_to_end_temperature_cases() -> list[dict[str, Any]]:
    """Cross three independent temperatures and all sourced/stress corners."""
    cases: list[dict[str, Any]] = []
    axes = itertools.product(
        TEMPERATURE_POINTS_C,
        TEMPERATURE_POINTS_C,
        TEMPERATURE_POINTS_C,
        tuple(MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C),
        (
            SENSOR_COMPENSATION_MIN_PERCENT_PER_C,
            SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C,
            SENSOR_COMPENSATION_MAX_PERCENT_PER_C,
        ),
        QUIESCENT_DRIFT_CORNERS,
        OFFSET_DRIFT_MAGNITUDES_PPM_PER_C,
        GAIN_DRIFT_MAGNITUDES_PPM_PER_C,
        DRIFT_POLARITIES,
        DRIFT_POLARITIES,
        DRIFT_POLARITIES,
        ADC_CALIBRATION_POLICIES,
    )
    for (
        sensor_temp,
        magnet_temp,
        adc_temp,
        material,
        sensor_compensation,
        quiescent_drift,
        offset_drift,
        gain_drift,
        offset_sign,
        gain_sign,
        reference_sign,
        calibration_policy,
    ) in axes:
        case = evaluate_end_to_end_temperature_case(
            sensor_temperature_c=sensor_temp,
            magnet_temperature_c=magnet_temp,
            adc_temperature_c=adc_temp,
            magnet_material=material,
            sensor_compensation_percent_per_c=sensor_compensation,
            quiescent_drift_fraction=quiescent_drift,
            offset_drift_ppm_per_c=offset_drift,
            gain_drift_ppm_per_c=gain_drift,
            offset_drift_sign=offset_sign,
            gain_drift_sign=gain_sign,
            reference_drift_sign=reference_sign,
            calibration_policy=calibration_policy,
        )
        case["offset_drift_sign"] = offset_sign
        case["gain_drift_sign"] = gain_sign
        case["reference_drift_sign"] = reference_sign
        cases.append(case)
    return cases


def build_end_to_end_temperature_report(
    *,
    sample_rate_hz: int = 96_000,
) -> dict[str, Any]:
    """Build the 73,728-case report and calibration-policy summaries."""
    if not isinstance(sample_rate_hz, int) or sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be a positive integer")
    cases = build_end_to_end_temperature_cases()
    by_policy = {
        policy: [
            case for case in cases
            if case["adc_calibration_policy"] == policy
        ]
        for policy in ADC_CALIBRATION_POLICIES
    }
    summaries = {}
    for policy, policy_cases in by_policy.items():
        summaries[policy] = {
            "case_count": len(policy_cases),
            "max_abs_adc_core_offset_error_v": max(
                abs(case["adc_core_offset_error_v"]) for case in policy_cases
            ),
            "max_abs_combined_adc_gain_error_ppm": max(
                abs(case["combined_adc_gain_error_ppm"]) for case in policy_cases
            ),
            "max_abs_sensor_magnet_output_delta_v": max(
                abs(case["sensor_magnet_output_delta_v_vs_25c_reference"])
                for case in policy_cases
            ),
            "max_abs_adc_measurement_error_v": max(
                abs(case["adc_measurement_error_v"]) for case in policy_cases
            ),
            "max_abs_total_output_delta_v": max(
                abs(case["total_output_delta_v_vs_25c_reference"])
                for case in policy_cases
            ),
            "max_abs_total_field_equivalent_error_mt": max(
                abs(case["total_field_equivalent_error_mt"]) for case in policy_cases
            ),
            "clipped_case_count": sum(bool(case["adc_clipped"]) for case in policy_cases),
        }

    reference_case = evaluate_end_to_end_temperature_case(
        sensor_temperature_c=25.0,
        magnet_temperature_c=25.0,
        adc_temperature_c=25.0,
        magnet_material="NdFeB",
        sensor_compensation_percent_per_c=SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C,
        quiescent_drift_fraction=0.0,
        offset_drift_ppm_per_c=ADS9324_SINGLE_ENDED_OFFSET_DRIFT_MAX_PPM_PER_C,
        gain_drift_ppm_per_c=ADS9324_SINGLE_ENDED_GAIN_DRIFT_MAX_PPM_PER_C,
        offset_drift_sign=1.0,
        gain_drift_sign=1.0,
        reference_drift_sign=1.0,
        calibration_policy="calibration_held_at_25c",
    )
    wait_free_running_s = ADS9324_CALIBRATION_WAIT_CONVERSIONS / sample_rate_hz
    checks = {
        "all_73728_cases_present": len(cases) == 73_728,
        "all_sensor_magnet_adc_temperature_points_present": all(
            {case[key] for case in cases} == set(TEMPERATURE_POINTS_C)
            for key in (
                "sensor_temperature_c",
                "magnet_temperature_c",
                "adc_temperature_c",
            )
        ),
        "both_magnet_materials_present": {
            case["magnet_material"] for case in cases
        } == set(MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C),
        "all_drv5055a_compensation_coefficients_present": {
            case["sensor_compensation_percent_per_c"] for case in cases
        } == {
            SENSOR_COMPENSATION_MIN_PERCENT_PER_C,
            SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C,
            SENSOR_COMPENSATION_MAX_PERCENT_PER_C,
        },
        "all_quiescent_drift_corners_present": {
            case["quiescent_drift_fraction_of_vcc"] for case in cases
        } == set(QUIESCENT_DRIFT_CORNERS),
        "both_offset_drift_bounds_present": {
            case["offset_drift_bound_ppm_per_c"] for case in cases
        } == set(OFFSET_DRIFT_MAGNITUDES_PPM_PER_C),
        "both_gain_drift_bounds_present": {
            case["gain_drift_bound_ppm_per_c"] for case in cases
        } == set(GAIN_DRIFT_MAGNITUDES_PPM_PER_C),
        "all_adc_thermal_drift_signs_present": all(
            {case[key] for case in cases} == set(DRIFT_POLARITIES)
            for key in (
                "offset_drift_sign",
                "gain_drift_sign",
                "reference_drift_sign",
            )
        ),
        "both_adc_calibration_policies_present": all(
            len(by_policy[policy]) == len(cases) // 2
            for policy in ADC_CALIBRATION_POLICIES
        ),
        "no_adc_clipping_in_declared_static_fixture": sum(
            bool(case["adc_clipped"]) for case in cases
        ) == 0,
        "reference_temperature_adc_errors_are_zero": (
            reference_case["adc_core_offset_error_v"] == 0.0
            and reference_case["adc_core_gain_factor"] == 1.0
            and reference_case["internal_reference_gain_factor"] == 1.0
            and abs(reference_case["adc_measurement_error_v"])
            <= 5.0 / 32768.0
        ),
        "recalibration_resets_core_offset_and_gain_only": all(
            case["adc_core_offset_error_v"] == 0.0
            and case["adc_core_gain_factor"] == 1.0
            for case in cases
            if case["adc_calibration_policy"]
            == "adc_cal_retriggered_at_operating_temperature"
        ),
        "reference_drift_remains_separate_after_recalibration": any(
            case["adc_core_gain_factor"] == 1.0
            and case["internal_reference_gain_factor"] != 1.0
            and case["adc_calibration_policy"]
            == "adc_cal_retriggered_at_operating_temperature"
            for case in cases
        ),
        "all_errors_are_finite": all(
            math.isfinite(case["total_field_equivalent_error_mt"])
            for case in cases
        ),
    }
    return {
        "status": "passed" if all(checks.values()) else "failed",
        "evidence_class": (
            "single_ended_ads9324_min_max_thermal_coefficients_plus_drv5055"
            "_magnet_first_order_end_to_end_synthetic_calculation"
        ),
        "case_count": len(cases),
        "sample_rate_hz_for_adc_cal_wait_estimate": sample_rate_hz,
        "reference_temperatures_c": {
            "hall_sensor": REFERENCE_TEMPERATURE_C,
            "magnet": REFERENCE_TEMPERATURE_C,
            "adc_calibration": ADS9324_REFERENCE_TEMPERATURE_C,
            "internal_reference": ADS9324_REFERENCE_TEMPERATURE_C,
        },
        "temperature_grid_c": list(TEMPERATURE_POINTS_C),
        "hall_sensor_and_magnet_specification": {
            "sensor": "DRV5055A2, 5 V",
            "sensitivity_v_per_mt_at_25c": DRV5055A2_SENSITIVITY_V_PER_MT,
            "sensor_compensation_percent_per_c_min_typ_max": {
                "minimum": SENSOR_COMPENSATION_MIN_PERCENT_PER_C,
                "typical": SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C,
                "maximum": SENSOR_COMPENSATION_MAX_PERCENT_PER_C,
                "source": "TI DRV5055 Rev C, Table 5-6, June 2026",
            },
            "magnet_coefficients_percent_per_c_typical": (
                MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C
            ),
            "quiescent_voltage_temperature_drift": (
                "±1% × VCC over -40°C to +125°C; modelled as signed independent corners, not a temperature slope"
            ),
            "nominal_fixture": {
                "magnet_bias_mt": STAGE2_STATIC_MAGNET_BIAS_MT,
                "ambient_field_mt": STAGE2_AMBIENT_FIELD_MT,
                "hall_sensor_supply_v": HALL_SENSOR_SUPPLY_V,
                "reference_hall_output_v": REFERENCE_HALL_OUTPUT_V,
            },
        },
        "adc_specification": {
            "configuration": "single-ended ±5 V; internal 4.096 V reference",
            "offset_drift_min_ppm_per_c": ADS9324_SINGLE_ENDED_OFFSET_DRIFT_MIN_PPM_PER_C,
            "offset_drift_max_ppm_per_c": ADS9324_SINGLE_ENDED_OFFSET_DRIFT_MAX_PPM_PER_C,
            "offset_drift_typical": None,
            "gain_drift_min_ppm_per_c": ADS9324_SINGLE_ENDED_GAIN_DRIFT_MIN_PPM_PER_C,
            "gain_drift_max_ppm_per_c": ADS9324_SINGLE_ENDED_GAIN_DRIFT_MAX_PPM_PER_C,
            "gain_drift_typical": None,
            "internal_reference_drift_typical_ppm_per_c": ADS9324_REFERENCE_TEMP_DRIFT_TYP_PPM_PER_C,
            "internal_reference_drift_minimum": None,
            "internal_reference_drift_maximum": None,
            "reference_voltage_typical_v": ADS9324_REFERENCE_V_TYPICAL,
            "input_range_span_v": ADS9324_INPUT_RANGE_SPAN_V,
            "resolution_bits": ADS9324_RESOLUTION_BITS,
            "source": "TI ADS9324 SBASB22, December 2025, §5.5 pp.7 and 10",
            "applicability": (
                "Ordinary DC PERFORMANCE - SINGLE-ENDED, VFSR ±5 V rows are used. "
                "The separate SINGLE-ENDED, OPEN WIRE SAFE and DIFFERENTIAL tables are not substituted."
            ),
            "calibration_basis": (
                "The datasheet says offset/gain drift figures cover full temperature after offset calibration at 25°C. "
                "Gain drift excludes the internal-reference contribution."
            ),
        },
        "adc_calibration_timing": {
            "user_triggered": True,
            "single_shot_wait_s": ADS9324_SINGLE_SHOT_CALIBRATION_WAIT_S,
            "free_running_wait_conversions": ADS9324_CALIBRATION_WAIT_CONVERSIONS,
            "free_running_wait_s_at_sample_rate": wait_free_running_s,
            "external_input_disconnected_while_calibrating": True,
            "note": (
                "ADC_CAL disconnects external inputs for T_WAIT; it is not transparent during MIDI capture."
            ),
        },
        "calibration_policy_summary": summaries,
        "acceptance_checks": checks,
        "limitations": [
            "Offset drift bounds (1–3 ppm/°C) and gain drift bounds (0.8–2.5 ppm/°C) come from the ordinary single-ended ±5 V table; no typical coefficient is listed in those rows.",
            "Both signs are explored as sensitivities because the datasheet reports drift magnitudes, not a direction for this reduced static error model.",
            "Offset drift uses ppm of the 10 V full-scale span as an explicit equivalent-input convention.",
            "Internal reference drift is 15 ppm/°C typical only and is kept separate from ADC-core gain drift; no reference drift min/max is listed.",
            "The idealized ADC_CAL policy resets modeled ADC-core offset/gain terms at the current temperature; calibration residual, convergence and error after retriggering are not simulated.",
            "The 4.096 V internal reference is selected by Stage 1. The reference-drift effect is assumed not to be removed by ADC_CAL in this reduced model.",
            "DRV5055A sensitivity compensation is a datasheet min/typ/max coefficient applied linearly; NdFeB/ferrite magnet coefficients are typical material behaviour.",
            "Sensor and magnet temperatures are independent and not assumed isothermal; thermal gradients and coupling time constants are unknown.",
            "The ±1% × VCC quiescent drift is a full-range limit; its sign is swept independently, not converted into an invented temperature slope.",
            "The fixture is a static nominal field/bias point, not a seven-string waveform or measured magnetic field map.",
            "No ADC calibration algorithm convergence, residual error, hysteresis, temperature-dependent noise, reference noise spectrum, switched-input settling or vendor silicon macromodel is included.",
            "No physical measurement, PCB parasitics, CMRR prediction or bench validation is claimed.",
        ],
        "cases": cases,
    }


def build_temperature_calibration_json(*, sample_rate_hz: int = 96_000) -> str:
    import json

    return json.dumps(
        build_end_to_end_temperature_report(sample_rate_hz=sample_rate_hz),
        indent=2,
        sort_keys=True,
    ) + "\n"
