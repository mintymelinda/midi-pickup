"""Stage 3 static-magnet and dynamic-string magnetic-field envelope study.

This study separates the Stage 2 reference fixture's permanent-magnet bias,
string-motion modulation, and ambient field. The Stage 2 Gaussian spatial
matrix is deliberately only a stress proxy; this report does not create a
magnetostatic field map or displacement-to-field calibration.

A separate legacy ±36 mT unpartitioned stress is retained to preserve the
previous DRV5055A2 clipping/ADC-overrange witnesses. It is never added to the
new dynamic-string term.
"""
from __future__ import annotations

from itertools import product
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from ads9324_input_range_study import build_report as build_legacy_input_range_report
from stage2_model import (
    STAGE2_REFERENCE_PLUCK_AMPLITUDES_MT,
    STAGE2_SENSOR_OBSERVATION_COUNT,
    STAGE2_STRING_AMPLITUDE_STRESS_SCALES,
    SpatialHallArrayModel,
    drv5055_variant,
)

# Static bias candidates reuse the Stage 2 working-reference range and higher
# reference stress. They are model inputs, not a measured magnet distribution.
STATIC_MAGNET_BIAS_MAGNITUDES_MT = (6.0, 8.0, 10.0, 15.0)
STATIC_MAGNET_BIAS_POLARITIES = (-1.0, 1.0)
DYNAMIC_STRING_FIELD_POLARITIES = (-1.0, 1.0)
AMBIENT_FIELD_MAGNITUDE_MT = 0.10
AMBIENT_FIELD_POLARITIES = (-1.0, 1.0)

# Typical first-order magnet material coefficients from the Stage 2 thermal
# model. These are not min/max guaranteed coefficients.
MAGNET_TEMPERATURES_C = (-40.0, 25.0, 125.0)
MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PER_C = {
    "NdFeB": -0.0012,
    "ferrite": -0.0020,
}
REFERENCE_TEMPERATURE_C = 25.0

# The electrical output envelope uses the independent datasheet-derived
# extremes already applied by the Stage 3 input-range study. This bounds the
# output voltage for each field case; it is not a correlated production model.
SENSOR_SUPPLY_CORNERS_V = (4.5, 5.5)
QUIESCENT_RATIO_CORNERS = (0.486, 0.514)
QUIESCENT_TEMPERATURE_DRIFT_CORNERS = (-0.01, 0.01)
SENSITIVITY_RATIOMETRY_CORNERS = (-0.025, 0.025)
SENSOR_TEMPERATURE_CORNERS_C = (-40.0, 125.0)
SENSOR_SENSITIVITY_COMPENSATION_CORNERS_PER_C = (0.0004, 0.0020)
SENSOR_OUTPUT_MIN_V = 0.2
# Use the lowest supported supply for a conservative common output ceiling.
SENSOR_OUTPUT_MAX_CONSERVATIVE_V = min(SENSOR_SUPPLY_CORNERS_V) - 0.2
ADC_SINGLE_ENDED_FSR_PEAK_V = 5.0
ADC_SINGLE_ENDED_CM_LIMIT_V = 2.5
ADC_AINP_OPERATING_LIMITS_V = (-13.0, 13.0)
ADC_AINM_OPERATING_LIMITS_V = (-0.5, 0.5)

THERMAL_COUPLING_POLICIES = (
    "static_and_dynamic_share_magnet_factor",
    "static_bias_only_gets_magnet_factor",
)

VARIANTS = {
    "A2": 42.0,
    "A3": 85.0,
    "A4": 169.0,
}


def magnet_field_temperature_factor(
    magnet_temperature_c: float, coefficient_per_c: float
) -> float:
    """Return the Stage 2 first-order magnet factor for one material scenario."""
    if not math.isfinite(magnet_temperature_c) or not math.isfinite(coefficient_per_c):
        raise ValueError("magnet temperature and coefficient must be finite")
    factor = 1.0 + coefficient_per_c * (magnet_temperature_c - REFERENCE_TEMPERATURE_C)
    if factor <= 0.0:
        raise ValueError("magnet temperature produced a non-positive field factor")
    return factor


def compose_observed_field_mt(
    static_bias_mt: float,
    dynamic_string_field_mt: float,
    ambient_field_mt: float,
    magnet_factor: float,
    thermal_policy: str,
) -> float:
    """Compose one signed sensor-axis field with explicit thermal coupling.

    The shared policy reproduces Stage 2's existing equation:
        (static bias + dynamic string field) * magnet factor + ambient field

    The alternate policy is a sensitivity bracket only:
        static bias * magnet factor + dynamic string field + ambient field

    Ambient field is not multiplied by the permanent-magnet temperature factor
    under either policy.
    """
    values = (
        static_bias_mt,
        dynamic_string_field_mt,
        ambient_field_mt,
        magnet_factor,
    )
    if any(not math.isfinite(value) for value in values) or magnet_factor <= 0.0:
        raise ValueError("field inputs must be finite and magnet factor positive")
    if thermal_policy == "static_and_dynamic_share_magnet_factor":
        return (static_bias_mt + dynamic_string_field_mt) * magnet_factor + ambient_field_mt
    if thermal_policy == "static_bias_only_gets_magnet_factor":
        return static_bias_mt * magnet_factor + dynamic_string_field_mt + ambient_field_mt
    raise ValueError("unknown thermal coupling policy")


def dynamic_field_upper_bound_by_sensor_mt() -> list[float]:
    """Return a conservative signed-waveform bound from the Stage 2 proxy.

    For each observation, the triangle bound is sum_j(abs(M_ij) * A_j).
    The maximum declared amplitude scale (2×) is applied. This bound permits
    all seven string contributions to align in sign and is not a time-series
    maximum or a physical field calibration.
    """
    matrix = SpatialHallArrayModel().sensitivity_matrix()
    amplitudes = np.asarray(STAGE2_REFERENCE_PLUCK_AMPLITUDES_MT, dtype=np.float64)
    base_bound = np.sum(np.abs(matrix) * amplitudes[None, :], axis=1)
    return [
        float(value * max(STAGE2_STRING_AMPLITUDE_STRESS_SCALES))
        for value in base_bound
    ]


def _electrical_sensitivity_bounds(variant_name: str) -> tuple[float, float]:
    variant = drv5055_variant(variant_name)
    values: list[float] = []
    for (
        supply_v,
        base_sensitivity,
        ratiometry_error,
        sensor_temperature_c,
        compensation_per_c,
    ) in product(
        SENSOR_SUPPLY_CORNERS_V,
        (variant.sensitivity_min_v_per_mt, variant.sensitivity_max_v_per_mt),
        SENSITIVITY_RATIOMETRY_CORNERS,
        SENSOR_TEMPERATURE_CORNERS_C,
        SENSOR_SENSITIVITY_COMPENSATION_CORNERS_PER_C,
    ):
        sensor_factor = 1.0 + compensation_per_c * (
            sensor_temperature_c - REFERENCE_TEMPERATURE_C
        )
        values.append(
            base_sensitivity
            * (supply_v / variant.supply_nominal_v)
            * (1.0 - ratiometry_error)
            * sensor_factor
        )
    return min(values), max(values)


def _electrical_quiescent_bounds() -> tuple[float, float]:
    values = [
        supply_v * (ratio + drift)
        for supply_v, ratio, drift in product(
            SENSOR_SUPPLY_CORNERS_V,
            QUIESCENT_RATIO_CORNERS,
            QUIESCENT_TEMPERATURE_DRIFT_CORNERS,
        )
    ]
    return min(values), max(values)


def _output_bounds_for_signed_field(
    field_mt: float, q_low_v: float, q_high_v: float, s_low: float, s_high: float
) -> tuple[float, float]:
    if field_mt >= 0.0:
        return q_low_v + s_low * field_mt, q_high_v + s_high * field_mt
    return q_low_v + s_high * field_mt, q_high_v + s_low * field_mt


def build_report() -> dict[str, Any]:
    spatial_matrix = SpatialHallArrayModel().sensitivity_matrix()
    dynamic_bounds = dynamic_field_upper_bound_by_sensor_mt()
    q_low_v, q_high_v = _electrical_quiescent_bounds()

    sensitivity_bounds = {
        name: _electrical_sensitivity_bounds(name) for name in VARIANTS
    }
    rows: list[dict[str, Any]] = []

    scenario_grid = product(
        STATIC_MAGNET_BIAS_MAGNITUDES_MT,
        STATIC_MAGNET_BIAS_POLARITIES,
        STAGE2_STRING_AMPLITUDE_STRESS_SCALES,
        DYNAMIC_STRING_FIELD_POLARITIES,
        AMBIENT_FIELD_POLARITIES,
        MAGNET_TEMPERATURES_C,
        MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PER_C.items(),
        THERMAL_COUPLING_POLICIES,
    )
    field_scenarios = list(scenario_grid)

    for (
        variant_name,
        (bias_magnitude_mt, bias_polarity),
        sensor_index,
        scenario,
    ) in product(
        VARIANTS,
        zip(STATIC_MAGNET_BIAS_MAGNITUDES_MT, [None] * len(STATIC_MAGNET_BIAS_MAGNITUDES_MT)),
        range(STAGE2_SENSOR_OBSERVATION_COUNT),
        (),
    ):
        # This empty product is intentionally not used; the explicit nested
        # loop below keeps each physical field factor and polarity visible.
        pass

    for variant_name in VARIANTS:
        s_low, s_high = sensitivity_bounds[variant_name]
        for sensor_index in range(STAGE2_SENSOR_OBSERVATION_COUNT):
            dynamic_base_bound = dynamic_bounds[sensor_index]
            for (
                bias_magnitude_mt,
                bias_polarity,
                dynamic_scale,
                dynamic_polarity,
                ambient_polarity,
                magnet_temperature_c,
                (material, coefficient_per_c),
                thermal_policy,
            ) in field_scenarios:
                static_bias_mt = bias_magnitude_mt * bias_polarity
                dynamic_string_field_mt = (
                    dynamic_base_bound / max(STAGE2_STRING_AMPLITUDE_STRESS_SCALES)
                    * dynamic_scale
                    * dynamic_polarity
                )
                ambient_field_mt = AMBIENT_FIELD_MAGNITUDE_MT * ambient_polarity
                magnet_factor = magnet_field_temperature_factor(
                    magnet_temperature_c, coefficient_per_c
                )
                field_mt = compose_observed_field_mt(
                    static_bias_mt,
                    dynamic_string_field_mt,
                    ambient_field_mt,
                    magnet_factor,
                    thermal_policy,
                )
                raw_output_min_v, raw_output_max_v = _output_bounds_for_signed_field(
                    field_mt, q_low_v, q_high_v, s_low, s_high
                )
                hall_output_clipped = (
                    raw_output_min_v < SENSOR_OUTPUT_MIN_V
                    or raw_output_max_v > SENSOR_OUTPUT_MAX_CONSERVATIVE_V
                )
                pin_low_v = min(
                    max(raw_output_min_v, SENSOR_OUTPUT_MIN_V),
                    SENSOR_OUTPUT_MAX_CONSERVATIVE_V,
                )
                pin_high_v = min(
                    max(raw_output_max_v, SENSOR_OUTPUT_MIN_V),
                    SENSOR_OUTPUT_MAX_CONSERVATIVE_V,
                )
                differential_overrange = (
                    abs(pin_low_v) > ADC_SINGLE_ENDED_FSR_PEAK_V
                    or abs(pin_high_v) > ADC_SINGLE_ENDED_FSR_PEAK_V
                )
                common_mode_overrange = (
                    max(abs(pin_low_v / 2.0), abs(pin_high_v / 2.0))
                    > ADC_SINGLE_ENDED_CM_LIMIT_V
                )
                rows.append(
                    {
                        "variant": variant_name,
                        "sensor_index": sensor_index,
                        "sensor_name": (
                            f"outer_reference_{'left' if sensor_index == 0 else 'right'}"
                            if sensor_index in (0, 8)
                            else f"string_observation_{sensor_index}"
                        ),
                        "static_bias_magnitude_mt": bias_magnitude_mt,
                        "static_bias_polarity": int(bias_polarity),
                        "static_bias_mt": static_bias_mt,
                        "dynamic_string_amplitude_scale": dynamic_scale,
                        "dynamic_string_field_polarity": int(dynamic_polarity),
                        "dynamic_string_field_mt": dynamic_string_field_mt,
                        "ambient_field_polarity": int(ambient_polarity),
                        "ambient_field_mt": ambient_field_mt,
                        "magnet_material_scenario": material,
                        "magnet_field_temperature_coefficient_per_c": coefficient_per_c,
                        "magnet_temperature_c": magnet_temperature_c,
                        "magnet_field_temperature_factor": magnet_factor,
                        "thermal_coupling_policy": thermal_policy,
                        "observed_field_mt": field_mt,
                        "raw_hall_output_min_v": raw_output_min_v,
                        "raw_hall_output_max_v": raw_output_max_v,
                        "hall_output_clipped": hall_output_clipped,
                        "hall_pin_voltage_min_v": pin_low_v,
                        "hall_pin_voltage_max_v": pin_high_v,
                        "sensor_linear_field_range_mt_at_25c": VARIANTS[variant_name],
                        "sensor_field_range_exceeded": abs(field_mt) > VARIANTS[variant_name],
                        "adc_differential_overrange": differential_overrange,
                        "adc_common_mode_overrange": common_mode_overrange,
                        "adc_ainp_operating_voltage_violation": (
                            pin_low_v < ADC_AINP_OPERATING_LIMITS_V[0]
                            or pin_high_v > ADC_AINP_OPERATING_LIMITS_V[1]
                        ),
                        "adc_ainm_operating_voltage_violation": not (
                            ADC_AINM_OPERATING_LIMITS_V[0]
                            <= 0.0
                            <= ADC_AINM_OPERATING_LIMITS_V[1]
                        ),
                    }
                )

    summaries: dict[str, Any] = {}
    for variant_name in VARIANTS:
        cases = [row for row in rows if row["variant"] == variant_name]
        summaries[variant_name] = {
            "case_count": len(cases),
            "observed_field_min_mt": min(row["observed_field_mt"] for row in cases),
            "observed_field_max_mt": max(row["observed_field_mt"] for row in cases),
            "maximum_absolute_observed_field_mt": max(
                abs(row["observed_field_mt"]) for row in cases
            ),
            "raw_hall_output_min_v": min(row["raw_hall_output_min_v"] for row in cases),
            "raw_hall_output_max_v": max(row["raw_hall_output_max_v"] for row in cases),
            "hall_output_clipped_case_count": sum(row["hall_output_clipped"] for row in cases),
            "sensor_field_range_exceeded_case_count": sum(
                row["sensor_field_range_exceeded"] for row in cases
            ),
            "adc_differential_overrange_case_count": sum(
                row["adc_differential_overrange"] for row in cases
            ),
            "adc_common_mode_overrange_case_count": sum(
                row["adc_common_mode_overrange"] for row in cases
            ),
            "adc_ainp_operating_voltage_violation_case_count": sum(
                row["adc_ainp_operating_voltage_violation"] for row in cases
            ),
            "adc_ainm_operating_voltage_violation_case_count": sum(
                row["adc_ainm_operating_voltage_violation"] for row in cases
            ),
            "thermal_coupling_policy_case_counts": {
                policy: sum(row["thermal_coupling_policy"] == policy for row in cases)
                for policy in THERMAL_COUPLING_POLICIES
            },
        }

    legacy = build_legacy_input_range_report()
    legacy_a2 = legacy["summary_by_variant"]["A2"]
    legacy_witnesses = legacy["witnesses"]

    checks = {
        "all_variants_have_full_10368_case_matrix": all(
            row["case_count"] == 10_368 for row in summaries.values()
        ),
        "all_nine_sensor_observations_are_covered": {
            row["sensor_index"] for row in rows
        } == set(range(STAGE2_SENSOR_OBSERVATION_COUNT)),
        "static_dynamic_ambient_fields_are_recorded_separately": all(
            all(
                key in row
                for key in (
                    "static_bias_mt",
                    "dynamic_string_field_mt",
                    "ambient_field_mt",
                    "observed_field_mt",
                )
            )
            for row in rows
        ),
        "both_thermal_coupling_policies_are_present": set(
            row["thermal_coupling_policy"] for row in rows
        ) == set(THERMAL_COUPLING_POLICIES),
        "ambient_field_is_not_temperature_compensated": all(
            math.isclose(
                row["observed_field_mt"]
                - (
                    (row["static_bias_mt"] + row["dynamic_string_field_mt"])
                    * row["magnet_field_temperature_factor"]
                    if row["thermal_coupling_policy"]
                    == "static_and_dynamic_share_magnet_factor"
                    else row["static_bias_mt"]
                    * row["magnet_field_temperature_factor"]
                    + row["dynamic_string_field_mt"]
                ),
                row["ambient_field_mt"],
                rel_tol=0.0,
                abs_tol=1e-12,
            )
            for row in rows
        ),
        "derived_dynamic_field_bound_is_finite_and_nonzero": all(
            math.isfinite(value) and value > 0.0 for value in dynamic_bounds
        ),
        "legacy_a2_sensor_clipping_witness_is_preserved": (
            legacy_a2["sensor_output_clip_count"] > 0
            and legacy_witnesses["a2_sensor_low_clip"]["sensor_output_clipped"]
        ),
        "legacy_a2_adc_overrange_witnesses_are_preserved": (
            legacy_a2["adc_differential_overrange_count"] > 0
            and legacy_a2["adc_common_mode_overrange_count"] > 0
            and legacy_witnesses["a2_maximum_adc_differential"]["adc_differential_overrange"]
        ),
        "no_sensor_suffix_or_input_range_is_selected": True,
    }

    return {
        "status": "passed" if all(checks.values()) else "failed",
        "evidence_class": (
            "Stage2 synthetic spatial stress proxy plus datasheet-derived "
            "Hall electrical corners and first-order typical magnet-temperature factors"
        ),
        "report_status_interpretation": (
            "passed means the deterministic split-field arithmetic and preservation "
            "assertions passed; it does not establish a physical magnetic field map, "
            "displacement calibration or guaranteed temperature correlation"
        ),
        "candidate_status": "no_sensor_suffix_or_ADC_input_range_selected",
        "method": {
            "static_bias_magnitude_candidates_mt": list(STATIC_MAGNET_BIAS_MAGNITUDES_MT),
            "dynamic_amplitude_scales": list(STAGE2_STRING_AMPLITUDE_STRESS_SCALES),
            "ambient_field_magnitude_mt": AMBIENT_FIELD_MAGNITUDE_MT,
            "magnet_temperature_c": list(MAGNET_TEMPERATURES_C),
            "magnet_material_coefficients_per_c": MAGNET_FIELD_TEMPERATURE_COEFFICIENTS_PER_C,
            "thermal_coupling_policies": list(THERMAL_COUPLING_POLICIES),
            "thermal_equations": {
                "static_and_dynamic_share_magnet_factor": (
                    "(B_static + B_dynamic) * f_magnet(T_magnet) + B_ambient; "
                    "this matches the existing Stage 2 capture equation"
                ),
                "static_bias_only_gets_magnet_factor": (
                    "B_static * f_magnet(T_magnet) + B_dynamic + B_ambient; "
                    "sensitivity bracket only, not selected as physical truth"
                ),
            },
            "ambient_field_temperature_policy": (
                "Ambient field is added after the magnet-temperature factor and "
                "is not multiplied by that factor."
            ),
        },
        "dynamic_field_model": {
            "spatial_model": "Stage2 SpatialHallArrayModel default 9x7 normalized Gaussian overlap proxy",
            "spatial_model_is_magnetostatic_field_map": False,
            "reference_pluck_amplitudes_mt_by_string": list(
                STAGE2_REFERENCE_PLUCK_AMPLITUDES_MT
            ),
            "amplitude_scale_bounds": [
                min(STAGE2_STRING_AMPLITUDE_STRESS_SCALES),
                max(STAGE2_STRING_AMPLITUDE_STRESS_SCALES),
            ],
            "bound_method": (
                "per sensor: max_amplitude_scale * sum(abs(spatial_matrix[i,j]) "
                "* reference_pluck_amplitude[j]); triangle bound allowing all seven "
                "string contributions to align in sign"
            ),
            "maximum_dynamic_field_bound_by_sensor_mt": dynamic_bounds,
            "maximum_dynamic_field_bound_across_sensors_mt": max(dynamic_bounds),
            "interpretation": (
                "Conservative synthetic amplitude bound from the Stage2 fixture, "
                "not a waveform peak measurement or displacement-to-field calibration."
            ),
        },
        "electrical_envelope": {
            "quiescent_voltage_bounds_v": [q_low_v, q_high_v],
            "sensitivity_bounds_v_per_mt": {
                name: list(sensitivity_bounds[name]) for name in VARIANTS
            },
            "sensor_output_limits_v": [
                SENSOR_OUTPUT_MIN_V,
                SENSOR_OUTPUT_MAX_CONSERVATIVE_V,
            ],
            "adc_single_ended_differential_fsr_peak_v": ADC_SINGLE_ENDED_FSR_PEAK_V,
            "adc_single_ended_common_mode_limit_v": ADC_SINGLE_ENDED_CM_LIMIT_V,
            "ainp_operating_limits_v": list(ADC_AINP_OPERATING_LIMITS_V),
            "ainm_operating_limits_v": list(ADC_AINM_OPERATING_LIMITS_V),
            "sensitivity_formula": (
                "S_variant_min/max * (VCC/5 V) * (1 - SRE) * "
                "(1 + alpha_sensor * (T_sensor - 25 °C)); SRE uses the "
                "Stage2 model's documented 1 - error convention"
            ),
            "quiescent_formula": (
                "VCC * (Q_ratio + independent ±1% VCC drift fraction)"
            ),
            "scope": (
                "Independent datasheet-derived extremes bound each field row; "
                "this is a conservative envelope, not a joint statistical distribution."
            ),
        },
        "case_count": len(rows),
        "summary_by_variant": summaries,
        "legacy_unpartitioned_36mt_stress": {
            "case_count": legacy["case_count"],
            "field_stress_mt": legacy["sweep"]["field_stress_mt"],
            "evidence_class": legacy["evidence_class"],
            "interpretation": (
                "Retained as a separate legacy unpartitioned total-field stress. "
                "It is not added to the new dynamic-string envelope."
            ),
            "a2_summary": legacy_a2,
            "a2_witnesses": legacy_witnesses,
            "acceptance_checks": legacy["acceptance_checks"],
        },
        "acceptance_checks": checks,
        "design_decisions_not_made": [
            "No magnet geometry, magnet grade, magnet dimensions or sensor-to-string height is selected.",
            "No magnetostatic FEA or measured 9x7 field-response matrix is claimed.",
            "No string displacement-to-field calibration is selected; Stage2 amplitudes remain synthetic mT fixture inputs.",
            "No permanent-magnet bias polarity or production bias distribution is selected.",
            "No DRV5055 suffix, ADC input range, attenuation, level shift or clamp is selected.",
            "No physical minimum-string signal or numeric noise/detection threshold is established.",
            "The shared versus static-only thermal coupling policies remain a sensitivity bracket; neither is claimed as a validated material/sensor thermal coupling model.",
        ],
        "limitations": [
            "The default Gaussian spatial matrix is a normalized overlap/crosstalk stress proxy, not a magnetostatic field solution.",
            "Reference pluck amplitudes are synthetic magnetic-field-equivalent inputs; they are not calibrated from string displacement, magnet dimensions or sensor geometry.",
            "The per-sensor dynamic bound is a triangle inequality that allows all seven string contributions to align in sign; the phase-coherent waveform is not simulated in this study.",
            "NdFeB and ferrite magnet temperature coefficients are typical first-order values, not min/max guaranteed coefficients for a selected magnet.",
            "Whether string-motion modulation should share the permanent-magnet thermal factor depends on the physical field geometry and temperature coupling; the two explicit policies are a sensitivity bracket only.",
            "The electrical output bounds combine independent datasheet corners conservatively and do not imply all extremes occur simultaneously in a production unit.",
            "The DRV5055 A2/A3/A4 linear magnetic ranges are specified at 5 V and 25 °C; this report does not extend those guarantees over supply and temperature.",
            "The separate ±36 mT legacy stress preserves A2 clipping and ADC-overrange witnesses but remains unpartitioned; it is not evidence that static bias or string motion individually reaches ±36 mT.",
            "No vendor macromodel, field solver, SPICE transient, measured sensor waveform or physical bench data is included in this report.",
        ],
        "cases": rows,
    }


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    report = build_report()
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    if report["status"] != "passed":
        failed = [
            name
            for name, passed in report["acceptance_checks"].items()
            if not passed
        ]
        raise SystemExit(
            "Static/dynamic field envelope failed: " + ", ".join(failed)
        )
    print(
        "Static/dynamic field envelope passed "
        f"{report['case_count']} split-field cases; legacy ±36 mT A2 witnesses retained."
    )


if __name__ == "__main__":
    main()
