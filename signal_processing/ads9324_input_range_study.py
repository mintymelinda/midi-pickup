"""Stage 3 ADS9324 single-ended range/common-mode compliance study.

Crosses DRV5055 A2/A3/A4 sensor corners with the declared 4.5–5.5 V
sensor-supply range, quiescent and sensitivity bounds, independent sensor and
magnet temperatures, and ±36 mT field stress. Hall output clipping is kept
separate from ADC full-scale and common-mode compliance.

Evidence is datasheet-derived arithmetic, not a vendor macromodel or bench test.
"""
from __future__ import annotations

from itertools import product
import json
from pathlib import Path
from typing import Any

SUPPLIES_V = (4.5, 5.0, 5.5)
QUIESCENT_RATIOS = (0.486, 0.514)
QUIESCENT_TEMP_DRIFT_FRACTIONS = (-0.01, 0.01)
SENSITIVITY_RATIOMETRY_ERRORS = (-0.025, 0.025)
SENSOR_TEMPERATURES_C = (-40.0, 25.0, 125.0)
MAGNET_TEMPERATURES_C = (-40.0, 25.0, 125.0)
SENSOR_COMPENSATION_COEFFICIENTS = (0.0004, 0.0020)
MAGNET_COEFFICIENTS = {"NdFeB": -0.0012, "ferrite": -0.0020}
FIELD_POLARITIES = (-1.0, 1.0)
FIELD_STRESS_MT = 36.0
REFERENCE_TEMPERATURE_C = 25.0
SENSOR_OUTPUT_MIN_V = 0.2
ADC_SINGLE_ENDED_FSR_PEAK_V = 5.0
ADC_SINGLE_ENDED_CM_LIMIT_V = 2.5
ADC_AINP_OPERATING_LIMITS_V = (-13.0, 13.0)
ADC_AINM_OPERATING_LIMITS_V = (-0.5, 0.5)

VARIANTS = {
    "A2": {"sensitivity_min_v_per_mt": 0.0475, "sensitivity_max_v_per_mt": 0.0525, "linear_field_range_mt": 42.0},
    "A3": {"sensitivity_min_v_per_mt": 0.0238, "sensitivity_max_v_per_mt": 0.0262, "linear_field_range_mt": 85.0},
    "A4": {"sensitivity_min_v_per_mt": 0.0119, "sensitivity_max_v_per_mt": 0.0132, "linear_field_range_mt": 169.0},
}


def build_report() -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for variant, spec in VARIANTS.items():
        for (supply, q_ratio, q_temp, sens_ratio, sens_base, stc,
             sensor_temp, magnet_temp, (material, magnet_coefficient),
             polarity) in product(
            SUPPLIES_V,
            QUIESCENT_RATIOS,
            QUIESCENT_TEMP_DRIFT_FRACTIONS,
            SENSITIVITY_RATIOMETRY_ERRORS,
            (spec["sensitivity_min_v_per_mt"], spec["sensitivity_max_v_per_mt"]),
            SENSOR_COMPENSATION_COEFFICIENTS,
            SENSOR_TEMPERATURES_C,
            MAGNET_TEMPERATURES_C,
            MAGNET_COEFFICIENTS.items(),
            FIELD_POLARITIES,
        ):
            sensor_factor = 1.0 + stc * (sensor_temp - REFERENCE_TEMPERATURE_C)
            magnet_factor = 1.0 + magnet_coefficient * (magnet_temp - REFERENCE_TEMPERATURE_C)
            field_mt = polarity * FIELD_STRESS_MT * magnet_factor
            quiescent_v = supply * (q_ratio + q_temp)
            sensitivity = sens_base * (1.0 + sens_ratio) * sensor_factor
            ideal_output_v = quiescent_v + sensitivity * field_mt
            sensor_high_rail_v = supply - SENSOR_OUTPUT_MIN_V
            sensor_clipped = ideal_output_v < SENSOR_OUTPUT_MIN_V or ideal_output_v > sensor_high_rail_v
            pin_v = min(max(ideal_output_v, SENSOR_OUTPUT_MIN_V), sensor_high_rail_v)
            ainm_v = 0.0  # Grounded matched-return ideal DC assumption; bias current is not specified.
            differential_v = pin_v - ainm_v
            common_mode_v = (pin_v + ainm_v) / 2.0
            rows.append({
                "variant": variant,
                "supply_v": supply,
                "sensor_temperature_c": sensor_temp,
                "magnet_temperature_c": magnet_temp,
                "magnet_material_scenario": material,
                "magnet_field_coefficient_per_c": magnet_coefficient,
                "field_polarity": int(polarity),
                "field_magnitude_mt_after_magnet_temperature_factor": abs(field_mt),
                "quiescent_ratio_corner": q_ratio,
                "quiescent_temperature_drift_fraction": q_temp,
                "sensitivity_base_v_per_mt": sens_base,
                "sensitivity_ratiometry_error_fraction": sens_ratio,
                "sensor_compensation_fraction_per_c": stc,
                "ideal_hall_output_v": ideal_output_v,
                "sensor_output_clipped": sensor_clipped,
                "sensor_output_pin_v": pin_v,
                "ainm_pin_v_assumed": ainm_v,
                "adc_differential_input_v": differential_v,
                "adc_common_mode_v": common_mode_v,
                "sensor_linear_field_range_mt_at_25c": spec["linear_field_range_mt"],
                "sensor_field_range_exceeded": abs(field_mt) > spec["linear_field_range_mt"],
                "adc_differential_overrange": abs(differential_v) > ADC_SINGLE_ENDED_FSR_PEAK_V,
                "adc_common_mode_overrange": abs(common_mode_v) > ADC_SINGLE_ENDED_CM_LIMIT_V,
                "ainp_operating_voltage_violation": not (ADC_AINP_OPERATING_LIMITS_V[0] <= pin_v <= ADC_AINP_OPERATING_LIMITS_V[1]),
                "ainm_operating_voltage_violation": not (ADC_AINM_OPERATING_LIMITS_V[0] <= ainm_v <= ADC_AINM_OPERATING_LIMITS_V[1]),
            })

    summaries = {}
    for variant in VARIANTS:
        cases = [row for row in rows if row["variant"] == variant]
        summaries[variant] = {
            "case_count": len(cases),
            "ideal_hall_output_min_v": min(row["ideal_hall_output_v"] for row in cases),
            "ideal_hall_output_max_v": max(row["ideal_hall_output_v"] for row in cases),
            "sensor_output_clip_count": sum(row["sensor_output_clipped"] for row in cases),
            "sensor_field_range_exceedance_count": sum(row["sensor_field_range_exceeded"] for row in cases),
            "adc_differential_min_v": min(row["adc_differential_input_v"] for row in cases),
            "adc_differential_max_v": max(row["adc_differential_input_v"] for row in cases),
            "adc_common_mode_min_v": min(row["adc_common_mode_v"] for row in cases),
            "adc_common_mode_max_v": max(row["adc_common_mode_v"] for row in cases),
            "adc_differential_overrange_count": sum(row["adc_differential_overrange"] for row in cases),
            "adc_common_mode_overrange_count": sum(row["adc_common_mode_overrange"] for row in cases),
            "ainp_operating_voltage_violation_count": sum(row["ainp_operating_voltage_violation"] for row in cases),
            "ainm_operating_voltage_violation_count": sum(row["ainm_operating_voltage_violation"] for row in cases),
        }

    compliance_status = {
        variant: (
            "fails_sensor_output_and_or_ADC_DC_compliance"
            if (
                summary["sensor_output_clip_count"] > 0
                or summary["sensor_field_range_exceedance_count"] > 0
                or summary["adc_differential_overrange_count"] > 0
                or summary["adc_common_mode_overrange_count"] > 0
                or summary["ainp_operating_voltage_violation_count"] > 0
                or summary["ainm_operating_voltage_violation_count"] > 0
            )
            else "passes_declared_modelled_DC_limits"
        )
        for variant, summary in summaries.items()
    }

    checks = {
        "all_variants_have_full_corner_matrix": all(value["case_count"] == 3456 for value in summaries.values()),
        "a2_36mt_sensor_clipping_witnesses_preserved": summaries["A2"]["sensor_output_clip_count"] > 0,
        "a2_adc_overrange_is_explicitly_reported": summaries["A2"]["adc_differential_overrange_count"] > 0,
        "a2_common_mode_overrange_is_explicitly_reported": summaries["A2"]["adc_common_mode_overrange_count"] > 0,
        "a3_adc_differential_range_passes": summaries["A3"]["adc_differential_overrange_count"] == 0,
        "a3_adc_common_mode_passes": summaries["A3"]["adc_common_mode_overrange_count"] == 0,
        "a4_adc_differential_range_passes": summaries["A4"]["adc_differential_overrange_count"] == 0,
        "a4_adc_common_mode_passes": summaries["A4"]["adc_common_mode_overrange_count"] == 0,
        "all_ain_pin_operating_voltage_limits_pass": all(
            value["ainp_operating_voltage_violation_count"] == 0
            and value["ainm_operating_voltage_violation_count"] == 0
            for value in summaries.values()
        ),
    }
    witnesses = {}
    for key, predicate in (
        ("a2_maximum_adc_differential", lambda row: row["variant"] == "A2" and row["ideal_hall_output_v"] == summaries["A2"]["ideal_hall_output_max_v"]),
        ("a2_maximum_adc_common_mode", lambda row: row["variant"] == "A2" and row["adc_common_mode_v"] == summaries["A2"]["adc_common_mode_max_v"]),
        ("a2_sensor_low_clip", lambda row: row["variant"] == "A2" and row["sensor_output_clipped"] and row["field_polarity"] == -1),
    ):
        witnesses[key] = next(row for row in rows if predicate(row))
    return {
        "status": "passed" if all(checks.values()) else "failed",
        "evidence_class": "TI_datasheet_limits_plus_deterministic_corner_arithmetic",
        "candidate_status": "no_sensor_suffix_or_ADC_range_selected",
        "report_status_interpretation": "passed means deterministic study assertions passed; consult compliance_status_by_variant for actual circuit compliance",
        "datasheet": {
            "drv5055_revision": "Rev C, June 2026",
            "drv5055_supply_operating_range_v": [4.5, 5.5],
            "drv5055_quiescent_ratio_at_5v_25c": [0.486, 0.514],
            "drv5055_quiescent_temperature_drift": "±1% × VCC over -40°C to +125°C",
            "drv5055_quiescent_ratiometry_error_typical_percent": 0.2,
            "drv5055_a_variant_sensitivity_temperature_compensation_percent_per_c": [0.04, 0.12, 0.20],
            "ads9324_revision": "SBASB22, December 2025",
            "ads9324_single_ended_fsr_peak_v": 5.0,
            "ads9324_single_ended_common_mode_limit_v": 2.5,
            "ads9324_single_ended_ainp_operating_voltage_v": [-13.0, 13.0],
            "ads9324_single_ended_ainm_operating_voltage_v": [-0.5, 0.5],
            "ads9324_input_range_register": "RANGE_AINn[2:0] = 000b for ±5 V; CM_RANGE_AINn = 5",
        },
        "sweep": {
            "sensor_supply_v": list(SUPPLIES_V),
            "sensor_and_magnet_temperatures_c": list(SENSOR_TEMPERATURES_C),
            "quiescent_ratio_corners": list(QUIESCENT_RATIOS),
            "quiescent_temperature_drift_fraction_corners": list(QUIESCENT_TEMP_DRIFT_FRACTIONS),
            "sensitivity_ratiometry_error_fraction_corners": list(SENSITIVITY_RATIOMETRY_ERRORS),
            "sensor_sensitivity_temperature_compensation_fraction_per_c": list(SENSOR_COMPENSATION_COEFFICIENTS),
            "magnet_temperature_coefficients_per_c": MAGNET_COEFFICIENTS,
            "field_stress_mt": FIELD_STRESS_MT,
            "variants": list(VARIANTS),
        },
        "case_count": len(rows),
        "summary_by_variant": summaries,\n        "compliance_status_by_variant": compliance_status,
        "witnesses": witnesses,
        "acceptance_checks": checks,
        "design_decisions_not_made": [
            "No DRV5055 suffix is selected; A2, A3 and A4 remain comparison candidates.",
            "No ADS9324 input range is changed from the ±5 V candidate in this study.",
            "No external attenuation, level shift, buffer or clamp is selected.",
            "No magnet field map, production sensor distribution, or physical operating envelope is claimed.",
        ],
        "limitations": [
            "The ±36 mT input is a stress envelope applied to the magnet-temperature factor; actual static magnet bias and string-motion field must be separated by a measured or validated field map.",
            "DRV5055 sensitivity and quiescent limits are specified at 5 V and 25°C with separate temperature/ratiometry terms; the independent corner combination is conservative arithmetic, not a guaranteed correlated distribution.",
            "The datasheet ±0.2% quiescent-ratiometry and ±1% sensitivity-linearity/symmetry entries are typical-only, not min/max guarantees, and are not used as hard acceptance corners.",
            "The A2/A3/A4 magnetic linear ranges are stated at 5 V and 25°C; the study reports field excursions but does not claim guaranteed linear range across supply and temperature.",
            "AINM is treated as 0 V for DC compliance through the grounded matched-return; input bias current and pin-dependent common-mode loading are not specified in this arithmetic model.",
            "The ADS9324 pin operating-voltage limits, differential full-scale range and common-mode limit are distinct checks; passing one does not imply the others.",
            "Sensor output clipping is kept distinct from ADC differential/common-mode overrange; a clipped Hall output is never counted as a passing sensor case.",
            "No vendor macromodel, dynamic input settling, SPICE clamp current, ADC startup state or physical measurement is included.",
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
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if report["status"] != "passed":
        raise SystemExit("ADS9324 input-range study failed: " + ", ".join(
            name for name, passed in report["acceptance_checks"].items() if not passed
        ))
    print(f"ADS9324 input-range study passed {report['case_count']} cases.")
    

if __name__ == "__main__":
    main()
