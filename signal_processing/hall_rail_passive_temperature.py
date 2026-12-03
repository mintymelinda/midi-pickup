"""Stage 3 Hall-rail monitor and passive-RC thermal sensitivity study.

The study keeps sensor, magnet, rail, divider, ADC input and each passive
component temperature as independent axes. Regulator behaviour and passive
part selections are not yet defined, so vendor values are used only as
representative component benchmarks; the rail coefficient is an explicit
engineering budget allocation, not a sourced regulator specification.
"""
from __future__ import annotations

from dataclasses import dataclass
import itertools
import math
from typing import Any

import numpy as np

from magnetic_temperature import (
    MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C,
    OPERATING_TEMPERATURE_MAX_C,
    OPERATING_TEMPERATURE_MIN_C,
    REFERENCE_TEMPERATURE_C,
    SENSOR_COMPENSATION_MAX_PERCENT_PER_C,
    SENSOR_COMPENSATION_MIN_PERCENT_PER_C,
    SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C,
)
from stage2_model import (
    ADS9324_INPUT_CAPACITANCE_TYP_F,
    ADS9324_INPUT_RESISTANCE_DRIFT_MAX_PPM_PER_C,
    ADS9324_INPUT_RESISTANCE_DRIFT_TYP_PPM_PER_C,
    ADS9324_INPUT_RESISTANCE_TYP_OHM,
    ADS9324_LOW_BW_PHASE_DELAY_TYPICAL_S,
    ADS9324_QUANTIZER_FULL_SCALE_PEAK_V,
    ADS9324_QUANTIZER_RESOLUTION_BITS,
    BOLTZMANN_CONSTANT_J_PER_K,
    DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL,
    DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MAX,
    DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MIN,
    DRV5055_SUPPLY_MAX_V,
    DRV5055_SUPPLY_MIN_V,
    STAGE2_AIN10_DIVIDER_BOTTOM_RESISTANCE_OHM,
    STAGE2_AIN10_DIVIDER_TOP_RESISTANCE_OHM,
    Stage2AnalogPath,
    compensate_ratiometric_hall_field,
    estimate_sensor_supply_from_monitor_voltage,
)

REFERENCE_SUPPLY_V = 5.0
REFERENCE_TEMPERATURE_C = 25.0
HALL_A2_SENSITIVITY_V_PER_MT = 0.050
HALL_STATIC_MAGNET_BIAS_MT = 8.0
HALL_AMBIENT_FIELD_MT = 0.10

# Stage 1 target is V5_SENSOR = 5.0 V ±1%. The regulator is not selected.
# This is a candidate error-budget split: ±0.5% initial set-point error plus
# a signed 49 ppm/°C thermal allocation over the 100°C 25→125°C excursion.
# It is an explicit design assumption, not a regulator datasheet guarantee.
RAIL_SETPOINT_ERROR_BUDGET_FRACTION = 0.005
RAIL_TEMPERATURE_COEFFICIENT_BUDGET_PPM_PER_C = 49.0
RAIL_TARGET_TOLERANCE_FRACTION = 0.01

# Representative benchmark parts, not selected BOM line items:
# Yageo RC0805FR-07680RL: 680 Ω, 1%, ±100 ppm/°C, -55..155°C.
RESISTOR_TCR_ABS_MAX_PPM_PER_C = 100.0
RESISTOR_TOLERANCE_FRACTION = 0.01
# Murata GRM188R71H332KA01_: 3.3 nF, ±10%, X7R, ±15% over -55..125°C.
X7R_CAPACITOR_TOLERANCE_FRACTION = 0.10
X7R_CAPACITANCE_CHANGE_FRACTION = 0.15
# Murata GRM1885C1H332JA01_: 3.3 nF, ±5%, C0G, 0±30 ppm/°C, -55..125°C.
C0G_CAPACITOR_TOLERANCE_FRACTION = 0.05
C0G_TCR_ABS_MAX_PPM_PER_C = 30.0

TEMPERATURE_POINTS_C = (
    OPERATING_TEMPERATURE_MIN_C,
    REFERENCE_TEMPERATURE_C,
    85.0,
    OPERATING_TEMPERATURE_MAX_C,
)
PASSIVE_RESPONSE_FREQUENCIES_HZ = (100.0, 1_000.0, 5_000.0, 10_000.0, 20_000.0, 40_000.0)
RAIL_MONITOR_TEMPERATURE_AXES = (
    "hall_sensor",
    "magnet",
    "sensor_rail",
    "divider_top",
    "divider_bottom",
    "adc_input",
)
PASSIVE_TEMPERATURE_AXES = (
    "r1",
    "r2",
    "return_resistor",
    "c1",
    "c2",
    "adc_input",
)


@dataclass(frozen=True)
class RailBudgetScenario:
    """A rail set-point and signed thermal allocation."""

    setpoint_error_fraction: float
    temperature_coefficient_sign: float
    temperature_coefficient_abs_ppm_per_c: float = (
        RAIL_TEMPERATURE_COEFFICIENT_BUDGET_PPM_PER_C
    )

    def __post_init__(self) -> None:
        if (
            not math.isfinite(self.setpoint_error_fraction)
            or abs(self.setpoint_error_fraction) > RAIL_SETPOINT_ERROR_BUDGET_FRACTION
        ):
            raise ValueError("rail set-point error must stay within the ±0.5% budget")
        if self.temperature_coefficient_sign not in (-1.0, 1.0):
            raise ValueError("rail temperature-coefficient sign must be -1 or +1")
        if (
            not math.isfinite(self.temperature_coefficient_abs_ppm_per_c)
            or not 0.0 <= self.temperature_coefficient_abs_ppm_per_c
            <= RAIL_TEMPERATURE_COEFFICIENT_BUDGET_PPM_PER_C
        ):
            raise ValueError("rail TCR magnitude must be within the allocated 0–49 ppm/°C")

    def voltage_at(self, temperature_c: np.ndarray | float) -> np.ndarray:
        temperature = np.asarray(temperature_c, dtype=np.float64)
        if not np.all(np.isfinite(temperature)):
            raise ValueError("rail temperature must be finite")
        delta_c = temperature - REFERENCE_TEMPERATURE_C
        return (
            REFERENCE_SUPPLY_V
            * (1.0 + self.setpoint_error_fraction)
            * (
                1.0
                + self.temperature_coefficient_sign
                * self.temperature_coefficient_abs_ppm_per_c
                * 1e-6
                * delta_c
            )
        )


def _loaded_divider_ratio(
    top_ohm: np.ndarray | float,
    bottom_ohm: np.ndarray | float,
    adc_input_resistance_ohm: np.ndarray | float,
) -> np.ndarray:
    top, bottom, adc = np.broadcast_arrays(
        np.asarray(top_ohm, dtype=np.float64),
        np.asarray(bottom_ohm, dtype=np.float64),
        np.asarray(adc_input_resistance_ohm, dtype=np.float64),
    )
    if (
        not all(np.all(np.isfinite(value)) for value in (top, bottom, adc))
        or np.any(top <= 0.0)
        or np.any(bottom <= 0.0)
        or np.any(adc <= 0.0)
    ):
        raise ValueError("divider resistances must be finite and positive")
    loaded_bottom = 1.0 / (1.0 / bottom + 1.0 / adc)
    return loaded_bottom / (top + loaded_bottom)


def _quantize_positive_ads9324(voltage_v: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Use the Stage 2 16-bit ±5 V code convention for the AIN10 monitor."""
    voltage = np.asarray(voltage_v, dtype=np.float64)
    if not np.all(np.isfinite(voltage)):
        raise ValueError("monitor voltage must be finite")
    scale = 1 << (ADS9324_QUANTIZER_RESOLUTION_BITS - 1)
    full_scale = ADS9324_QUANTIZER_FULL_SCALE_PEAK_V
    clipped = np.abs(voltage) >= full_scale
    raw = np.rint(voltage / full_scale * scale)
    codes = np.clip(raw, -scale, scale - 1).astype(np.int64)
    reconstructed = codes.astype(np.float64) * full_scale / scale
    return codes, reconstructed, clipped


def build_rail_monitor_temperature_report() -> dict[str, Any]:
    """Cross independent sensor/magnet/rail/divider/ADC temperatures.

    4^6 independent temperatures are crossed with rail set-point/TCR signs,
    independent divider-resistor TCR signs, two ADS9324 R_IN drift magnitudes,
    both R_IN drift signs and both typical magnet materials.
    """
    temperature_grid = np.asarray(
        list(itertools.product(TEMPERATURE_POINTS_C, repeat=6)),
        dtype=np.float64,
    )
    sensor_t, magnet_t, rail_t, top_t, bottom_t, adc_t = temperature_grid.T
    nominal_ratio = float(
        _loaded_divider_ratio(
            STAGE2_AIN10_DIVIDER_TOP_RESISTANCE_OHM,
            STAGE2_AIN10_DIVIDER_BOTTOM_RESISTANCE_OHM,
            ADS9324_INPUT_RESISTANCE_TYP_OHM,
        )
    )

    maximum_abs_monitor_error_fraction = 0.0
    maximum_abs_field_error_mt = 0.0
    rail_min_v = float("inf")
    rail_max_v = float("-inf")
    monitor_estimate_min_v = float("inf")
    monitor_estimate_max_v = float("-inf")
    sensor_field_min_mt = float("inf")
    sensor_field_max_mt = float("-inf")
    adc_monitor_clip_count = 0
    supply_target_failure_count = 0
    sensor_operating_range_failure_count = 0
    case_count = 0
    max_monitor_witness: dict[str, float] = {}
    max_field_witness: dict[str, float] = {}

    for setpoint_error, rail_tcr_sign, top_tcr_sign, bottom_tcr_sign, rin_tcr, rin_sign, material in itertools.product(
        (-RAIL_SETPOINT_ERROR_BUDGET_FRACTION, RAIL_SETPOINT_ERROR_BUDGET_FRACTION),
        (-1.0, 1.0),
        (-1.0, 1.0),
        (-1.0, 1.0),
        (
            ADS9324_INPUT_RESISTANCE_DRIFT_TYP_PPM_PER_C,
            ADS9324_INPUT_RESISTANCE_DRIFT_MAX_PPM_PER_C,
        ),
        (-1.0, 1.0),
        tuple(MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C),
    ):
        rail_v = (
            REFERENCE_SUPPLY_V
            * (1.0 + setpoint_error)
            * (
                1.0
                + rail_tcr_sign
                * RAIL_TEMPERATURE_COEFFICIENT_BUDGET_PPM_PER_C
                * 1e-6
                * (rail_t - REFERENCE_TEMPERATURE_C)
            )
        )
        top = STAGE2_AIN10_DIVIDER_TOP_RESISTANCE_OHM * (
            1.0
            + top_tcr_sign
            * RESISTOR_TCR_ABS_MAX_PPM_PER_C
            * 1e-6
            * (top_t - REFERENCE_TEMPERATURE_C)
        )
        bottom = STAGE2_AIN10_DIVIDER_BOTTOM_RESISTANCE_OHM * (
            1.0
            + bottom_tcr_sign
            * RESISTOR_TCR_ABS_MAX_PPM_PER_C
            * 1e-6
            * (bottom_t - REFERENCE_TEMPERATURE_C)
        )
        adc_rin = ADS9324_INPUT_RESISTANCE_TYP_OHM * (
            1.0
            + rin_sign
            * rin_tcr
            * 1e-6
            * (adc_t - REFERENCE_TEMPERATURE_C)
        )
        actual_ratio = _loaded_divider_ratio(top, bottom, adc_rin)
        monitor_actual_v = rail_v * actual_ratio
        _, monitor_reconstructed_v, clipped = _quantize_positive_ads9324(
            monitor_actual_v
        )
        estimated_rail_v = estimate_sensor_supply_from_monitor_voltage(
            monitor_reconstructed_v,
            nominal_ratio,
        )
        monitor_error = (estimated_rail_v - rail_v) / rail_v

        magnet_coefficient = (
            MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C[material]
        )
        magnet_factor = (
            1.0
            + magnet_coefficient
            * (magnet_t - REFERENCE_TEMPERATURE_C)
            / 100.0
        )
        sensor_factor = (
            1.0
            + SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C
            * (sensor_t - REFERENCE_TEMPERATURE_C)
            / 100.0
        )
        permanent_magnet_field_mt = HALL_STATIC_MAGNET_BIAS_MT * magnet_factor
        true_field_mt = permanent_magnet_field_mt + HALL_AMBIENT_FIELD_MT
        actual_hall_v = (
            0.5 * rail_v
            + HALL_A2_SENSITIVITY_V_PER_MT
            * (rail_v / REFERENCE_SUPPLY_V)
            * sensor_factor
            * true_field_mt
        )
        compensated_field_mt = compensate_ratiometric_hall_field(
            actual_hall_v,
            estimated_rail_v,
            0.5 * REFERENCE_SUPPLY_V,
            HALL_A2_SENSITIVITY_V_PER_MT,
            reference_supply_v=REFERENCE_SUPPLY_V,
        )
        field_error = compensated_field_mt - true_field_mt

        abs_monitor = np.abs(monitor_error)
        abs_field = np.abs(field_error)
        monitor_idx = int(np.argmax(abs_monitor))
        field_idx = int(np.argmax(abs_field))
        if float(abs_monitor[monitor_idx]) > maximum_abs_monitor_error_fraction:
            maximum_abs_monitor_error_fraction = float(abs_monitor[monitor_idx])
            max_monitor_witness = {
                "setpoint_error_fraction": setpoint_error,
                "rail_tcr_sign": rail_tcr_sign,
                "divider_top_tcr_sign": top_tcr_sign,
                "divider_bottom_tcr_sign": bottom_tcr_sign,
                "adc_rin_drift_ppm_per_c": rin_tcr,
                "adc_rin_drift_sign": rin_sign,
                "magnet_material": material,
                "hall_sensor_temperature_c": float(sensor_t[monitor_idx]),
                "magnet_temperature_c": float(magnet_t[monitor_idx]),
                "rail_temperature_c": float(rail_t[monitor_idx]),
                "divider_top_temperature_c": float(top_t[monitor_idx]),
                "divider_bottom_temperature_c": float(bottom_t[monitor_idx]),
                "adc_temperature_c": float(adc_t[monitor_idx]),
                "actual_rail_v": float(rail_v[monitor_idx]),
                "estimated_rail_v": float(estimated_rail_v[monitor_idx]),
            }
        if float(abs_field[field_idx]) > maximum_abs_field_error_mt:
            maximum_abs_field_error_mt = float(abs_field[field_idx])
            max_field_witness = {
                "setpoint_error_fraction": setpoint_error,
                "rail_tcr_sign": rail_tcr_sign,
                "divider_top_tcr_sign": top_tcr_sign,
                "divider_bottom_tcr_sign": bottom_tcr_sign,
                "adc_rin_drift_ppm_per_c": rin_tcr,
                "adc_rin_drift_sign": rin_sign,
                "magnet_material": material,
                "hall_sensor_temperature_c": float(sensor_t[field_idx]),
                "magnet_temperature_c": float(magnet_t[field_idx]),
                "rail_temperature_c": float(rail_t[field_idx]),
                "divider_top_temperature_c": float(top_t[field_idx]),
                "divider_bottom_temperature_c": float(bottom_t[field_idx]),
                "adc_temperature_c": float(adc_t[field_idx]),
                "actual_rail_v": float(rail_v[field_idx]),
                "estimated_rail_v": float(estimated_rail_v[field_idx]),
                "true_field_mt": float(true_field_mt[field_idx]),
                "compensated_field_mt": float(compensated_field_mt[field_idx]),
            }

        rail_min_v = min(rail_min_v, float(np.min(rail_v)))
        rail_max_v = max(rail_max_v, float(np.max(rail_v)))
        monitor_estimate_min_v = min(monitor_estimate_min_v, float(np.min(estimated_rail_v)))
        monitor_estimate_max_v = max(monitor_estimate_max_v, float(np.max(estimated_rail_v)))
        sensor_field_min_mt = min(sensor_field_min_mt, float(np.min(compensated_field_mt)))
        sensor_field_max_mt = max(sensor_field_max_mt, float(np.max(compensated_field_mt)))
        adc_monitor_clip_count += int(np.count_nonzero(clipped))
        supply_target_failure_count += int(
            np.count_nonzero(
                np.abs(rail_v / REFERENCE_SUPPLY_V - 1.0)
                > RAIL_TARGET_TOLERANCE_FRACTION
            )
        )
        sensor_operating_range_failure_count += int(
            np.count_nonzero(
                (rail_v < DRV5055_SUPPLY_MIN_V)
                | (rail_v > DRV5055_SUPPLY_MAX_V)
            )
        )
        case_count += int(temperature_grid.shape[0])

    return {
        "status": "passed" if (
            case_count == 524_288
            and supply_target_failure_count == 0
            and sensor_operating_range_failure_count == 0
            and adc_monitor_clip_count == 0
        ) else "failed",
        "case_count": case_count,
        "temperature_axes": list(RAIL_MONITOR_TEMPERATURE_AXES),
        "temperature_grid_c": list(TEMPERATURE_POINTS_C),
        "nominal_loaded_ain10_divider_ratio": nominal_ratio,
        "rail_budget": {
            "nominal_v": REFERENCE_SUPPLY_V,
            "target_tolerance_fraction": RAIL_TARGET_TOLERANCE_FRACTION,
            "setpoint_error_allocation_fraction": RAIL_SETPOINT_ERROR_BUDGET_FRACTION,
            "temperature_coefficient_allocation_ppm_per_c": (
                RAIL_TEMPERATURE_COEFFICIENT_BUDGET_PPM_PER_C
            ),
            "allocation_status": "explicit engineering budget split; regulator unselected and no vendor TCR is claimed",
            "minimum_rail_v": rail_min_v,
            "maximum_rail_v": rail_max_v,
            "target_failure_count": supply_target_failure_count,
            "drv5055_operating_range_failure_count": sensor_operating_range_failure_count,
        },
        "divider_and_monitor": {
            "top_resistance_ohm_at_25c": STAGE2_AIN10_DIVIDER_TOP_RESISTANCE_OHM,
            "bottom_resistance_ohm_at_25c": STAGE2_AIN10_DIVIDER_BOTTOM_RESISTANCE_OHM,
            "divider_resistor_tcr_abs_max_ppm_per_c": RESISTOR_TCR_ABS_MAX_PPM_PER_C,
            "resistor_benchmark": "Yageo RC0805FR-07680RL, representative 680 Ω 1% thick-film resistor; not a selected divider BOM",
            "adc_rin_drift_scenarios_ppm_per_c": [
                ADS9324_INPUT_RESISTANCE_DRIFT_TYP_PPM_PER_C,
                ADS9324_INPUT_RESISTANCE_DRIFT_MAX_PPM_PER_C,
            ],
            "monitor_estimate_min_v": monitor_estimate_min_v,
            "monitor_estimate_max_v": monitor_estimate_max_v,
            "maximum_absolute_relative_estimation_error_fraction": maximum_abs_monitor_error_fraction,
            "maximum_error_witness": max_monitor_witness,
            "adc_monitor_clip_count": adc_monitor_clip_count,
        },
        "ratiometric_hall": {
            "sensor_sensitivity_compensation_percent_per_c": (
                SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C
            ),
            "magnet_material_coefficients_percent_per_c_typical": (
                MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C
            ),
            "maximum_absolute_field_estimation_error_mt": maximum_abs_field_error_mt,
            "minimum_compensated_field_mt": sensor_field_min_mt,
            "maximum_compensated_field_mt": sensor_field_max_mt,
            "maximum_error_witness": max_field_witness,
            "calibration": "zero-field 2.5 V and sensitivity 50 mV/mT at 5 V, 25°C; live AIN10 rail estimate applied",
            "scope": "Hall/magnet first-order behavior from Stage 2; this sweep isolates rail/divider/ADC-RIN measurement residual with SRE/QRE and Hall VQ drift set to zero",
        },
        "acceptance_checks": {
            "all_six_temperature_axes_are_independent_and_complete": all(
                set(temperature_grid[:, index]) == set(TEMPERATURE_POINTS_C)
                for index in range(6)
            ),
            "all_524288_cases_present": case_count == 524_288,
            "rail_stays_within_allocated_five_volt_plus_minus_one_percent": (
                supply_target_failure_count == 0
            ),
            "rail_stays_in_drv5055_recommended_range": (
                sensor_operating_range_failure_count == 0
            ),
            "ain10_monitor_never_clips": adc_monitor_clip_count == 0,
            "all_monitor_estimates_are_finite": (
                math.isfinite(monitor_estimate_min_v)
                and math.isfinite(monitor_estimate_max_v)
            ),
            "all_field_estimates_are_finite": (
                math.isfinite(sensor_field_min_mt)
                and math.isfinite(sensor_field_max_mt)
            ),
            "divider_nominal_ratio_includes_adc_loading": (
                0.49 < nominal_ratio < 0.50
            ),
        },
        "limitations": [
            "The regulator is unselected. ±0.5% set-point and 49 ppm/°C are budget allocations that mathematically fit the 5 V ±1% target over the modeled temperature range; they are not a regulator guarantee.",
            "AIN10 uses nominal 10 kΩ top/bottom values and a 25°C nominal-ratio calibration. Initial resistor tolerance is not re-applied after this calibration; the thermal resistor benchmark is ±100 ppm/°C.",
            "ADS9324 R_IN is 1 MΩ typical at 25°C with 10/30 ppm/°C typical/maximum drift magnitude. Both drift signs are tested, independently of ADC temperature.",
            "The ADC input capacitance is held at its 10 pF typical value; no capacitance thermal coefficient is published or assumed.",
            "Monitor quantization is represented by the nominal 16-bit ±5 V code quantizer. ADC core offset, gain and internal-reference thermal terms are covered by the separate Stage 3 calibration model, not duplicated here.",
            "SRE and QRE residuals and the ±1%×VCC Hall quiescent temperature drift are excluded from this isolation sweep and have separate sensitivity checks in this package.",
            "The Hall/magnet model remains first-order. No physical magnetic map, sensor-source impedance, thermal coupling time constant or bench measurement is claimed.",
        ],
    }


def build_sensor_ratiometry_temperature_report() -> dict[str, Any]:
    """Evaluate STC/magnet/QV-temperature effects plus 25°C SRE/QRE corners."""
    cases = []
    for (
        sensor_t,
        magnet_t,
        material,
        sensor_coefficient,
        quiescent_drift,
    ) in itertools.product(
        TEMPERATURE_POINTS_C,
        TEMPERATURE_POINTS_C,
        tuple(MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C),
        (
            SENSOR_COMPENSATION_MIN_PERCENT_PER_C,
            SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C,
            SENSOR_COMPENSATION_MAX_PERCENT_PER_C,
        ),
        (-0.01, 0.0, 0.01),
    ):
        magnet_factor = (
            1.0
            + MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C[material]
            * (magnet_t - REFERENCE_TEMPERATURE_C)
            / 100.0
        )
        sensor_factor = (
            1.0
            + sensor_coefficient * (sensor_t - REFERENCE_TEMPERATURE_C) / 100.0
        )
        true_field = HALL_STATIC_MAGNET_BIAS_MT * magnet_factor + HALL_AMBIENT_FIELD_MT
        hall_voltage = (
            0.5 * REFERENCE_SUPPLY_V
            + quiescent_drift * REFERENCE_SUPPLY_V
            + HALL_A2_SENSITIVITY_V_PER_MT * sensor_factor * true_field
        )
        estimated = compensate_ratiometric_hall_field(
            hall_voltage,
            REFERENCE_SUPPLY_V,
            0.5 * REFERENCE_SUPPLY_V,
            HALL_A2_SENSITIVITY_V_PER_MT,
        )
        cases.append({
            "sensor_temperature_c": sensor_t,
            "magnet_temperature_c": magnet_t,
            "magnet_material": material,
            "sensor_compensation_percent_per_c": sensor_coefficient,
            "quiescent_drift_fraction_of_vcc": quiescent_drift,
            "true_field_mt": true_field,
            "hall_voltage_v": hall_voltage,
            "estimated_field_mt": float(estimated),
            "field_error_mt": float(estimated - true_field),
        })

    sre_qre_cases = []
    # These errors are specified at TA=25°C; do not extend them over the full
    # temperature range without a corresponding guarantee.
    for sre, qre in itertools.product(
        (DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MIN, DRV5055_SENSITIVITY_RATIOMETRY_ERROR_MAX),
        (-DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL, DRV5055_QUIESCENT_RATIOMETRY_ERROR_TYPICAL),
    ):
        true_field = HALL_AMBIENT_FIELD_MT
        hall_voltage = (
            0.5 * REFERENCE_SUPPLY_V * (1.0 - qre)
            + HALL_A2_SENSITIVITY_V_PER_MT * (1.0 - sre) * true_field
        )
        estimated = compensate_ratiometric_hall_field(
            hall_voltage,
            REFERENCE_SUPPLY_V,
            0.5 * REFERENCE_SUPPLY_V,
            HALL_A2_SENSITIVITY_V_PER_MT,
        )
        sre_qre_cases.append({
            "sensor_temperature_c": REFERENCE_TEMPERATURE_C,
            "sensitivity_ratiometry_error_fraction_at_25c": sre,
            "quiescent_ratiometry_error_fraction": qre,
            "true_field_mt": true_field,
            "estimated_field_mt": float(estimated),
            "field_error_mt": float(estimated - true_field),
        })

    max_abs = max(abs(case["field_error_mt"]) for case in cases)
    max_abs_25c_ratiometry = max(abs(case["field_error_mt"]) for case in sre_qre_cases)
    checks = {
        "all_288_sensor_magnet_temperature_cases_present": len(cases) == 288,
        "all_sensor_temperature_points_present": {
            case["sensor_temperature_c"] for case in cases
        } == set(TEMPERATURE_POINTS_C),
        "all_magnet_temperature_points_present": {
            case["magnet_temperature_c"] for case in cases
        } == set(TEMPERATURE_POINTS_C),
        "all_stc_coefficients_present": {
            case["sensor_compensation_percent_per_c"] for case in cases
        } == {
            SENSOR_COMPENSATION_MIN_PERCENT_PER_C,
            SENSOR_COMPENSATION_TYPICAL_PERCENT_PER_C,
            SENSOR_COMPENSATION_MAX_PERCENT_PER_C,
        },
        "all_magnet_materials_present": {
            case["magnet_material"] for case in cases
        } == set(MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PERCENT_PER_C),
        "all_quiescent_temperature_corners_present": {
            case["quiescent_drift_fraction_of_vcc"] for case in cases
        } == {-0.01, 0.0, 0.01},
        "25c_sre_qre_corners_present": len(sre_qre_cases) == 4,
        "all_estimates_are_finite": all(
            math.isfinite(case["field_error_mt"])
            for case in cases + sre_qre_cases
        ),
    }
    return {
        "status": "passed" if all(checks.values()) else "failed",
        "case_count": len(cases),
        "cases": cases,
        "25c_sre_qre_case_count": len(sre_qre_cases),
        "25c_sre_qre_cases": sre_qre_cases,
        "maximum_abs_field_error_mt_from_sensor_magnet_and_vq_temp": max_abs,
        "maximum_abs_field_error_mt_from_25c_sre_qre": max_abs_25c_ratiometry,
        "sre_qre_scope": "SRE is specified at TA=25°C; QRE ±0.2% is typical. These four signed corners are not extrapolated as full-temperature guarantees.",
        "acceptance_checks": checks,
        "limitations": [
            "The ±1%×VCC quiescent-temperature drift is a full-range limit and is crossed as independent signed corners, not represented as a linear T coefficient.",
            "SRE ±2.5% is specified at TA=25°C and QRE ±0.2% is typical; the separate ratiometry-error report is deliberately 25°C-only.",
            "The magnet-temperature coefficients and Hall STC terms are the existing Stage 2 first-order model, not measured sensor/magnet behaviour.",
            "The live rail estimate is ideal in this sensor-only corner study; monitor error is isolated in the separate 524,288-case rail/divider report.",
        ],
    }


def build_passive_rc_temperature_report() -> dict[str, Any]:
    """Sweep independent R1/R2/return/C1/C2/ADC temperatures and TCR signs.

    4^6 temperature combinations are crossed with independent resistor TCR
    signs, independent capacitor thermal corners and both published ADS9324
    input-resistance drift magnitudes/signs. X7R uses its full-range ±15%
    envelope rather than an invented linear T coefficient.
    """
    temperature_grid = np.asarray(
        list(itertools.product(TEMPERATURE_POINTS_C, repeat=6)),
        dtype=np.float64,
    )
    r1_t, r2_t, return_t, c1_t, c2_t, adc_t = temperature_grid.T
    frequencies = np.asarray(PASSIVE_RESPONSE_FREQUENCIES_HZ, dtype=np.float64)
    angular = 1j * 2.0 * np.pi * frequencies
    nominal_path = Stage2AnalogPath()
    nominal_response = nominal_path.frequency_response(frequencies)
    gain_max = np.zeros(frequencies.size, dtype=np.float64)
    phase_max = np.zeros(frequencies.size, dtype=np.float64)
    maximum_return_mismatch = 0.0
    minimum_r1 = float("inf")
    maximum_r1 = float("-inf")
    minimum_r2 = float("inf")
    maximum_r2 = float("-inf")
    minimum_c1 = float("inf")
    maximum_c1 = float("-inf")
    minimum_c2 = float("inf")
    maximum_c2 = float("-inf")
    maximum_adc_rin = float("-inf")
    minimum_adc_rin = float("inf")
    scenario_count = 0
    tcr_sign_grid = tuple(itertools.product((-1.0, 1.0), repeat=3))
    capacitor_sign_grid = tuple(itertools.product((-1.0, 1.0), repeat=2))
    rin_grid = tuple(itertools.product(
        (
            ADS9324_INPUT_RESISTANCE_DRIFT_TYP_PPM_PER_C,
            ADS9324_INPUT_RESISTANCE_DRIFT_MAX_PPM_PER_C,
        ),
        (-1.0, 1.0),
    ))

    for dielectric in ("X7R", "C0G"):
        for r1_sign, r2_sign, return_sign in tcr_sign_grid:
            r1 = 680.0 * (
                1.0
                + r1_sign * RESISTOR_TCR_ABS_MAX_PPM_PER_C * 1e-6
                * (r1_t - REFERENCE_TEMPERATURE_C)
            )
            r2 = 680.0 * (
                1.0
                + r2_sign * RESISTOR_TCR_ABS_MAX_PPM_PER_C * 1e-6
                * (r2_t - REFERENCE_TEMPERATURE_C)
            )
            return_r = 1_470.0 * (
                1.0
                + return_sign * RESISTOR_TCR_ABS_MAX_PPM_PER_C * 1e-6
                * (return_t - REFERENCE_TEMPERATURE_C)
            )
            for c1_sign, c2_sign in capacitor_sign_grid:
                if dielectric == "X7R":
                    # X7R is a full-range capacitance-change envelope, not a
                    # linear coefficient. At 25°C the calibrated base value
                    # is used; other temperature points use signed ±15% bounds.
                    c1_factor = np.where(c1_t == REFERENCE_TEMPERATURE_C, 1.0, 1.0 + c1_sign * X7R_CAPACITANCE_CHANGE_FRACTION)
                    c2_factor = np.where(c2_t == REFERENCE_TEMPERATURE_C, 1.0, 1.0 + c2_sign * X7R_CAPACITANCE_CHANGE_FRACTION)
                else:
                    c1_factor = 1.0 + c1_sign * C0G_TCR_ABS_MAX_PPM_PER_C * 1e-6 * (c1_t - REFERENCE_TEMPERATURE_C)
                    c2_factor = 1.0 + c2_sign * C0G_TCR_ABS_MAX_PPM_PER_C * 1e-6 * (c2_t - REFERENCE_TEMPERATURE_C)
                c1 = 3.3e-9 * c1_factor
                c2 = 3.3e-9 * c2_factor
                for rin_tcr, rin_sign in rin_grid:
                    rin = ADS9324_INPUT_RESISTANCE_TYP_OHM * (
                        1.0
                        + rin_sign * rin_tcr * 1e-6
                        * (adc_t - REFERENCE_TEMPERATURE_C)
                    )
                    g1 = 1.0 / (100.0 + r1)
                    g2 = 1.0 / r2
                    gl = 1.0 / rin
                    loaded_c2 = c2 + ADS9324_INPUT_CAPACITANCE_TYP_F
                    d0 = g1 * g2 + g1 * gl + g2 * gl
                    d1 = (g1 + g2) * loaded_c2 + c1 * (g2 + gl)
                    d2 = c1 * loaded_c2
                    transfer = (
                        (g1 * g2)[:, None]
                        / (
                            d0[:, None]
                            + d1[:, None] * angular[None, :]
                            + d2[:, None] * (angular[None, :] ** 2)
                        )
                    )
                    # Stage 2's digitized ADC magnitude and 6.2 µs scalar
                    # bulk delay multiply both actual and nominal responses;
                    # their ratio therefore preserves the passive thermal
                    # delta without inventing a frequency-resolved ADC phase.
                    ratio = transfer / (
                        (nominal_response / (
                            10.0 ** (nominal_path.adc_low_bandwidth_magnitude_db(frequencies) / 20.0)
                            * np.exp(-1j * 2.0 * np.pi * frequencies * ADS9324_LOW_BW_PHASE_DELAY_TYPICAL_S)
                        ))[None, :]
                    )
                    gain_db = 20.0 * np.log10(np.maximum(np.abs(ratio), 1e-300))
                    phase_deg = np.angle(ratio, deg=True)
                    gain_max = np.maximum(gain_max, np.max(np.abs(gain_db), axis=0))
                    phase_max = np.maximum(phase_max, np.max(np.abs(phase_deg), axis=0))
                    signal_source_ohm = 100.0 + r1 + r2
                    return_mismatch = np.abs(return_r - signal_source_ohm) / signal_source_ohm
                    maximum_return_mismatch = max(
                        maximum_return_mismatch,
                        float(np.max(return_mismatch)),
                    )
                    minimum_r1 = min(minimum_r1, float(np.min(r1)))
                    maximum_r1 = max(maximum_r1, float(np.max(r1)))
                    minimum_r2 = min(minimum_r2, float(np.min(r2)))
                    maximum_r2 = max(maximum_r2, float(np.max(r2)))
                    minimum_c1 = min(minimum_c1, float(np.min(c1)))
                    maximum_c1 = max(maximum_c1, float(np.max(c1)))
                    minimum_c2 = min(minimum_c2, float(np.min(c2)))
                    maximum_c2 = max(maximum_c2, float(np.max(c2)))
                    maximum_adc_rin = max(maximum_adc_rin, float(np.max(rin)))
                    minimum_adc_rin = min(minimum_adc_rin, float(np.min(rin)))
                    scenario_count += int(temperature_grid.shape[0])

    expected_per_dielectric = 524_288
    checks = {
        "all_six_component_temperature_axes_are_independent": all(
            set(temperature_grid[:, index]) == set(TEMPERATURE_POINTS_C)
            for index in range(6)
        ),
        "x7r_full_independent_corner_matrix_present": scenario_count // 2 == expected_per_dielectric,
        "both_x7r_and_c0g_benchmarks_present": scenario_count == 2 * expected_per_dielectric,
        "all_response_frequencies_present": len(frequencies) == 6,
        "all_gain_and_phase_sensitivities_are_finite": bool(
            np.all(np.isfinite(gain_max)) and np.all(np.isfinite(phase_max))
        ),
        "all_resistances_and_capacitances_remain_positive": (
            minimum_r1 > 0.0 and minimum_r2 > 0.0
            and minimum_c1 > 0.0 and minimum_c2 > 0.0
            and minimum_adc_rin > 0.0
        ),
        "both_adc_rin_drift_magnitudes_and_signs_are_included": len(rin_grid) == 4,
    }
    return {
        "status": "passed" if all(checks.values()) else "failed",
        "total_case_count": scenario_count,
        "case_count_per_dielectric": expected_per_dielectric,
        "temperature_axes": list(PASSIVE_TEMPERATURE_AXES),
        "temperature_grid_c": list(TEMPERATURE_POINTS_C),
        "component_benchmarks": {
            "resistors": {
                "nominal_r1_r2_ohm": 680.0,
                "return_match_ohm": 1_470.0,
                "tcr_abs_max_ppm_per_c": RESISTOR_TCR_ABS_MAX_PPM_PER_C,
                "initial_tolerance_fraction": RESISTOR_TOLERANCE_FRACTION,
                "representative_part": "Yageo RC0805FR-07680RL",
                "selection_status": "benchmark only; no resistor BOM/package selection is implied",
            },
            "X7R": {
                "nominal_capacitance_f": 3.3e-9,
                "initial_tolerance_fraction": X7R_CAPACITOR_TOLERANCE_FRACTION,
                "temperature_change_fraction": X7R_CAPACITANCE_CHANGE_FRACTION,
                "temperature_range_c": [-55.0, 125.0],
                "representative_part": "Murata GRM188R71H332KA01_",
                "model": "signed ±15% full-range envelope; not a linear TCR",
                "selection_status": "benchmark only; X7R is not selected",
            },
            "C0G": {
                "nominal_capacitance_f": 3.3e-9,
                "initial_tolerance_fraction": C0G_CAPACITOR_TOLERANCE_FRACTION,
                "tcr_abs_max_ppm_per_c": C0G_TCR_ABS_MAX_PPM_PER_C,
                "temperature_range_c": [-55.0, 125.0],
                "representative_part": "Murata GRM1885C1H332JA01_",
                "model": "signed ±30 ppm/°C coefficient about 25°C",
                "selection_status": "benchmark only; C0G is not selected",
            },
            "existing_candidate_tolerance_note": "The earlier RC analysis uses ±1% resistors and ±5% capacitors. A representative X7R 3.3 nF part has ±10% initial tolerance, whereas the C0G benchmark is ±5%; this study isolates temperature and does not silently retain the ±5% assumption for X7R.",
        },
        "temperature_model": {
            "source_resistance_ohm_assumption": 100.0,
            "adc_input_resistance_nominal_ohm": ADS9324_INPUT_RESISTANCE_TYP_OHM,
            "adc_input_resistance_drift_scenarios_ppm_per_c": [
                ADS9324_INPUT_RESISTANCE_DRIFT_TYP_PPM_PER_C,
                ADS9324_INPUT_RESISTANCE_DRIFT_MAX_PPM_PER_C,
            ],
            "adc_input_resistance_drift_signs": [-1.0, 1.0],
            "adc_input_capacitance_f_typical": ADS9324_INPUT_CAPACITANCE_TYP_F,
            "input_capacitance_temperature_coefficient": "not modelled; no part selection or sourced coefficient",
        },
        "response_frequencies_hz": frequencies.tolist(),
        "maximum_absolute_gain_change_db_by_frequency": gain_max.tolist(),
        "maximum_absolute_phase_change_deg_by_frequency": phase_max.tolist(),
        "maximum_absolute_return_thevenin_mismatch_fraction": maximum_return_mismatch,
        "r1_range_ohm": [minimum_r1, maximum_r1],
        "r2_range_ohm": [minimum_r2, maximum_r2],
        "c1_range_f": [minimum_c1, maximum_c1],
        "c2_range_f": [minimum_c2, maximum_c2],
        "ads9324_rin_range_ohm": [minimum_adc_rin, maximum_adc_rin],
        "acceptance_checks": checks,
        "limitations": [
            "All five passive component temperatures and ADC input temperature are independent; no sensor/board/magnet isothermal model is assumed.",
            "The resistor TCR is the ±100 ppm/°C maximum from a representative Yageo 680 Ω 1% thick-film part, not a selected resistor requirement.",
            "The X7R capacitance change is a full-range ±15% envelope, not a linear coefficient. The C0G coefficient is a ±30 ppm/°C specification; each dielectric remains a candidate comparison only.",
            "The manufacturer references identify representative 3.3 nF 0603 values, but do not select capacitor package/voltage/derating for this design.",
            "Initial part tolerance is separated from thermal sensitivity. Existing component-tolerance studies cover their stated assumptions; the representative X7R example has ±10% tolerance and is not covered by the earlier generic ±5% capacitor corner.",
            "The ADS9324 input capacitance remains at 10 pF typical; no temperature coefficient or switched-input model is introduced.",
            "The ADC magnitude-only typical curve and scalar 6.2 µs bulk delay are retained. No frequency-resolved ADC phase or group-delay curve is inferred.",
            "Return Thevenin mismatch is passive balance sensitivity only, not CMRR or a prediction of common-mode rejection.",
            "The transfer sensitivity is a linear passive network calculation. It does not model layout parasitics, resistor self-heating, capacitor voltage coefficient, ageing, dielectric absorption, or a SPICE transient.",
        ],
    }


def build_resistor_johnson_temperature_report() -> dict[str, Any]:
    """Integrate R1 and R2 noise with their own independent temperatures."""
    sample_rate_hz = 96_000
    frequencies = np.linspace(0.0, sample_rate_hz / 2.0, 16_385)
    rows = []
    for t1, t2, sign1, sign2 in itertools.product(
        TEMPERATURE_POINTS_C,
        TEMPERATURE_POINTS_C,
        (-1.0, 1.0),
        (-1.0, 1.0),
    ):
        r1 = 680.0 * (
            1.0 + sign1 * RESISTOR_TCR_ABS_MAX_PPM_PER_C * 1e-6
            * (t1 - REFERENCE_TEMPERATURE_C)
        )
        r2 = 680.0 * (
            1.0 + sign2 * RESISTOR_TCR_ABS_MAX_PPM_PER_C * 1e-6
            * (t2 - REFERENCE_TEMPERATURE_C)
        )
        path = Stage2AnalogPath(r1_ohm=r1, r2_ohm=r2)
        h1, h2 = path.resistor_noise_transfer_responses(frequencies)
        alias1, alias2 = path.resistor_noise_alias_power_spectra(
            frequencies, sample_rate_hz
        )
        t1_k = t1 + 273.15
        t2_k = t2 + 273.15
        psd1 = 4.0 * BOLTZMANN_CONSTANT_J_PER_K * t1_k * r1
        psd2 = 4.0 * BOLTZMANN_CONSTANT_J_PER_K * t2_k * r2
        variance1 = float(np.trapezoid((np.abs(h1) ** 2 + alias1) * psd1, frequencies))
        variance2 = float(np.trapezoid((np.abs(h2) ** 2 + alias2) * psd2, frequencies))
        rows.append({
            "r1_temperature_c": t1,
            "r2_temperature_c": t2,
            "r1_tcr_sign": sign1,
            "r2_tcr_sign": sign2,
            "r1_resistance_ohm": r1,
            "r2_resistance_ohm": r2,
            "r1_output_noise_rms_v": math.sqrt(max(variance1, 0.0)),
            "r2_output_noise_rms_v": math.sqrt(max(variance2, 0.0)),
            "combined_output_noise_rms_v": math.sqrt(max(variance1 + variance2, 0.0)),
        })
    checks = {
        "all_64_independent_resistor_temperature_cases_present": len(rows) == 64,
        "r1_and_r2_temperatures_are_independent": all(
            {row[key] for row in rows} == set(TEMPERATURE_POINTS_C)
            for key in ("r1_temperature_c", "r2_temperature_c")
        ),
        "all_noise_results_are_finite": all(
            math.isfinite(row["combined_output_noise_rms_v"]) for row in rows
        ),
        "noise_increases_with_each_resistor_temperature_at_fixed_transfer": (
            min(row["combined_output_noise_rms_v"] for row in rows if row["r1_temperature_c"] == 125.0 and row["r2_temperature_c"] == 25.0)
            > min(row["combined_output_noise_rms_v"] for row in rows if row["r1_temperature_c"] == 25.0 and row["r2_temperature_c"] == 25.0)
            and min(row["combined_output_noise_rms_v"] for row in rows if row["r1_temperature_c"] == 25.0 and row["r2_temperature_c"] == 125.0)
            > min(row["combined_output_noise_rms_v"] for row in rows if row["r1_temperature_c"] == 25.0 and row["r2_temperature_c"] == 25.0)
        ),
    }
    return {
        "status": "passed" if all(checks.values()) else "failed",
        "case_count": len(rows),
        "sample_rate_hz": sample_rate_hz,
        "integration_band_hz": [0.0, sample_rate_hz / 2.0],
        "response_model": "Stage2AnalogPath R1/R2 transfer including ADS9324 typical magnitude and scalar 6.2 µs delay; R1/R2 Johnson PSDs use their own temperatures",
        "cases": rows,
        "maximum_combined_output_noise_rms_v": max(
            row["combined_output_noise_rms_v"] for row in rows
        ),
        "reference_combined_output_noise_rms_v": next(
            row["combined_output_noise_rms_v"]
            for row in rows
            if row["r1_temperature_c"] == 25.0
            and row["r2_temperature_c"] == 25.0
            and row["r1_tcr_sign"] == 1.0
            and row["r2_tcr_sign"] == 1.0
        ),
        "acceptance_checks": checks,
        "limitations": [
            "R1 and R2 temperatures are independent; the two resistors are not assigned one common temperature.",
            "The resistor TCR is representative maximum ±100 ppm/°C, not a selected component requirement.",
            "Johnson noise is integrated through the fixed nominal passive transfer and the digitized ADS9324 typical response; this report isolates noise temperature from the simultaneous RC-value sweep.",
            "No excess noise, 1/f noise, voltage coefficient, self-heating or resistor ageing is modeled.",
        ],
    }


def build_stage3_rail_passive_temperature_report() -> dict[str, Any]:
    """Build the compact top-level report and require every sub-study to pass."""
    rail = build_rail_monitor_temperature_report()
    sensor = build_sensor_ratiometry_temperature_report()
    passive = build_passive_rc_temperature_report()
    noise = build_resistor_johnson_temperature_report()
    checks = {
        "rail_monitor_substudy_passed": rail["status"] == "passed"
        and all(rail["acceptance_checks"].values()),
        "sensor_temperature_substudy_passed": sensor["status"] == "passed"
        and all(sensor["acceptance_checks"].values()),
        "passive_rc_substudy_passed": passive["status"] == "passed"
        and all(passive["acceptance_checks"].values()),
        "independent_resistor_noise_substudy_passed": noise["status"] == "passed"
        and all(noise["acceptance_checks"].values()),
        "all_component_temperature_axes_are_reported": (
            set(rail["temperature_axes"]) == set(RAIL_MONITOR_TEMPERATURE_AXES)
            and set(passive["temperature_axes"]) == set(PASSIVE_TEMPERATURE_AXES)
        ),
    }
    return {
        "status": "passed" if all(checks.values()) else "failed",
        "evidence_class": "datasheet_component_benchmark_and_first_order_independent_thermal_sensitivity",
        "rail_monitor": rail,
        "sensor_ratiometry": sensor,
        "passive_rc": passive,
        "resistor_johnson_noise": noise,
        "acceptance_checks": checks,
        "source_register": {
            "hall_sensor": "TI DRV5055 SBAS640C Rev C, June 2026, §§5.3, 5.5, 5.6, 6.3.4, 6.3.6 and 7.1.2",
            "ads9324_input_resistance": "TI ADS9324 SBASB22 Dec 2025, §5.5; 1 MΩ typical and 10/30 ppm/°C drift",
            "resistor_benchmark": "Yageo RC0805FR-07680RL: 680 Ω 1%, ±100 ppm/°C, -55..155°C",
            "x7r_benchmark": "Murata GRM188R71H332KA01_: 3.3 nF ±10%, 50 V X7R, ±15% over -55..125°C",
            "c0g_benchmark": "Murata GRM1885C1H332JA01_: 3.3 nF ±5%, 50 V C0G, 0±30 ppm/°C, -55..125°C",
        },
        "design_decisions_not_made": [
            "V5_SENSOR regulator and upstream supply source remain unselected; the 49 ppm/°C rail coefficient is a budget allocation only.",
            "No filter capacitor dielectric (X7R or C0G) is selected.",
            "No resistor manufacturer, package, power rating, or BOM value is selected by this study.",
            "No Hall sensor rail thermal coupling to magnet or ADC temperature is assumed.",
        ],
    }
