"""Stage 3 Hall/AFE/ADS9324 noise-budget estimate.

Uses typical DRV5055 noise density, the ADS9324 OSR8 SNR point, and the
nominal passive AFE transfer. No typical value is promoted to a guaranteed
maximum-noise specification.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from hall_afe_design import HallAFEArchitecture

BOLTZMANN_J_PER_K = 1.380649e-23
TEMPERATURE_K = 300.0
HALL_NOISE_DENSITY_T_PER_SQRT_HZ = 130e-9
HALL_NOISE_CREST_FACTOR = 6.6
HALL_SENSITIVITY_V_PER_T = {
    "A2": 50.0,
    "A3": 25.0,
    "A4": 12.5,
}
HALL_DATASHEET_OUTPUT_NOISE_PP_V_AT_20KHZ = {
    "A2": 6.0e-3,
    "A3": 3.0e-3,
    "A4": 1.5e-3,
}
ADC_FULL_SCALE_PEAK_V = 5.0
ADC_SNR_DB_OSR8 = 92.7
ADC_OSR_REFERENCE = 8
ADC_SAMPLE_RATE_HZ = 96_000.0
ADC_NOISE_CREST_FACTOR = 6.6
BANDWIDTHS_HZ = (1_000.0, 8_000.0, 20_000.0)
AFE_R1_OHM = 680.0
AFE_R2_OHM = 680.0
AFE_SOURCE_RESISTANCE_OHM = 100.0
AFE_LOAD_RESISTANCE_OHM = 1_000_000.0
AFE_NOISE_RESISTANCE_OHM = AFE_R1_OHM + AFE_R2_OHM
INTEGRATION_STEPS = 4000


def _adc_input_noise_rms_v() -> float:
    full_scale_sine_rms = ADC_FULL_SCALE_PEAK_V / math.sqrt(2.0)
    return full_scale_sine_rms / (10.0 ** (ADC_SNR_DB_OSR8 / 20.0))


def _afe_noise_bandwidth_factor(architecture: HallAFEArchitecture, bandwidth_hz: float) -> float:
    # Equivalent white-noise attenuation: sqrt((1/BW) * integral(|H(f)|^2 df)).
    step = bandwidth_hz / INTEGRATION_STEPS
    frequencies = [index * step for index in range(INTEGRATION_STEPS + 1)]
    response = architecture.transfer(
        frequencies,
        source_resistance_ohm=AFE_SOURCE_RESISTANCE_OHM,
    )
    power = [abs(complex(value)) ** 2 for value in response]
    integral = sum(
        0.5 * (power[index] + power[index + 1]) * step
        for index in range(INTEGRATION_STEPS)
    )
    return math.sqrt(integral / bandwidth_hz)


def build_report() -> dict[str, Any]:
    architecture = HallAFEArchitecture()
    adc_noise_rms_v = _adc_input_noise_rms_v()
    rows: list[dict[str, Any]] = []
    for bandwidth_hz in BANDWIDTHS_HZ:
        filter_factor = _afe_noise_bandwidth_factor(architecture, bandwidth_hz)
        edge_response = complex(
            architecture.transfer(
                bandwidth_hz,
                source_resistance_ohm=AFE_SOURCE_RESISTANCE_OHM,
            )
        )
        resistor_noise_upper_bound_v = math.sqrt(
            4.0 * BOLTZMANN_J_PER_K * TEMPERATURE_K
            * AFE_NOISE_RESISTANCE_OHM * bandwidth_hz
        )
        magnetic_noise_rms_t = (
            HALL_NOISE_DENSITY_T_PER_SQRT_HZ
            * math.sqrt(bandwidth_hz)
            * filter_factor
        )
        for variant, sensitivity_v_per_t in HALL_SENSITIVITY_V_PER_T.items():
            hall_noise_rms_v = magnetic_noise_rms_t * sensitivity_v_per_t
            total_noise_rms_v = math.sqrt(
                hall_noise_rms_v**2
                + adc_noise_rms_v**2
                + resistor_noise_upper_bound_v**2
            )
            rows.append({
                "variant": variant,
                "bandwidth_hz": bandwidth_hz,
                "afe_noise_bandwidth_factor": filter_factor,
                "afe_magnitude_at_band_edge": abs(edge_response),
                "afe_magnitude_at_band_edge_db": 20.0 * math.log10(abs(edge_response)),
                "hall_noise_rms_v": hall_noise_rms_v,
                "hall_noise_equivalent_pp_v_6p6x": hall_noise_rms_v * HALL_NOISE_CREST_FACTOR,
                "adc_noise_rms_v": adc_noise_rms_v,
                "adc_noise_equivalent_pp_v_6p6x": adc_noise_rms_v * ADC_NOISE_CREST_FACTOR,
                "external_resistor_noise_rms_upper_bound_v": resistor_noise_upper_bound_v,
                "combined_noise_rms_v": total_noise_rms_v,
                "combined_noise_equivalent_pp_v_6p6x": total_noise_rms_v * HALL_NOISE_CREST_FACTOR,
                "hall_noise_rms_equivalent_field_t": magnetic_noise_rms_t,
                "adc_noise_rms_equivalent_field_t": adc_noise_rms_v / sensitivity_v_per_t,
                "adc_fraction_of_total_noise_power": adc_noise_rms_v**2 / total_noise_rms_v**2,
                "evidence_class": "typical_datasheet_values_plus_idealized_noise_budget",
            })

    at_20khz = {row["variant"]: row for row in rows if row["bandwidth_hz"] == 20_000.0}
    at_1khz_a4 = next(row for row in rows if row["bandwidth_hz"] == 1_000.0 and row["variant"] == "A4")
    at_8khz_a4 = next(row for row in rows if row["bandwidth_hz"] == 8_000.0 and row["variant"] == "A4")
    at_8khz = next(row for row in rows if row["bandwidth_hz"] == 8_000.0 and row["variant"] == "A2")
    at_20khz_row = at_20khz["A2"]
    raw_sensor_pp = {
        variant: HALL_NOISE_DENSITY_T_PER_SQRT_HZ
        * math.sqrt(20_000.0)
        * HALL_NOISE_CREST_FACTOR
        * sensitivity
        for variant, sensitivity in HALL_SENSITIVITY_V_PER_T.items()
    }
    resistor_20khz = math.sqrt(
        4.0 * BOLTZMANN_J_PER_K * TEMPERATURE_K * AFE_NOISE_RESISTANCE_OHM * 20_000.0
    )
    checks = {
        "all_three_sensor_variants_and_three_bandwidths_reported": len(rows) == 9,
        "a2_raw_noise_matches_datasheet_typical_output_noise": abs(
            raw_sensor_pp["A2"] - HALL_DATASHEET_OUTPUT_NOISE_PP_V_AT_20KHZ["A2"]
        ) < 0.2e-3,
        "a3_raw_noise_matches_datasheet_typical_output_noise": abs(
            raw_sensor_pp["A3"] - HALL_DATASHEET_OUTPUT_NOISE_PP_V_AT_20KHZ["A3"]
        ) < 0.2e-3,
        "a4_raw_noise_matches_datasheet_typical_output_noise": abs(
            raw_sensor_pp["A4"] - HALL_DATASHEET_OUTPUT_NOISE_PP_V_AT_20KHZ["A4"]
        ) < 0.2e-3,
        "afe_integrated_noise_factor_reduces_with_wider_band": (
            rows[0]["afe_noise_bandwidth_factor"] > rows[3]["afe_noise_bandwidth_factor"]
            > rows[6]["afe_noise_bandwidth_factor"]
        ),
        "adc_noise_is_below_a2_hall_noise_at_20khz": (
            at_20khz["A2"]["adc_noise_rms_v"] < at_20khz["A2"]["hall_noise_rms_v"]
        ),
        "adc_noise_fraction_increases_as_sensor_sensitivity_falls": (
            at_20khz["A2"]["adc_fraction_of_total_noise_power"]
            < at_20khz["A3"]["adc_fraction_of_total_noise_power"]
            < at_20khz["A4"]["adc_fraction_of_total_noise_power"]
        ),
        "external_resistor_noise_upper_bound_is_below_adc_noise": (
            resistor_20khz < adc_noise_rms_v
        ),
        "afe_edge_at_8khz_is_about_minus_1_18db": abs(at_8khz["afe_magnitude_at_band_edge_db"] + 1.18) < 0.05,
        "afe_edge_at_20khz_is_about_minus_6_60db": abs(at_20khz_row["afe_magnitude_at_band_edge_db"] + 6.60) < 0.05,
        "a4_adc_noise_dominates_at_1khz": at_1khz_a4["adc_fraction_of_total_noise_power"] > 0.70,
        "a4_adc_noise_share_is_lower_at_8khz_than_1khz": at_8khz_a4["adc_fraction_of_total_noise_power"] < at_1khz_a4["adc_fraction_of_total_noise_power"],
    }
    return {
        "status": "passed" if all(checks.values()) else "failed",
        "report_status_interpretation": "passed means the typical-value noise arithmetic and expected relationships passed; it is not a guaranteed maximum-noise or hardware-compliance result",
        "evidence_class": "typical_datasheet_values_plus_idealized_noise_budget",
        "adc": {
            "part": "ADS9324",
            "snr_db": ADC_SNR_DB_OSR8,
            "oversampling_ratio": ADC_OSR_REFERENCE,
            "sample_rate_hz": ADC_SAMPLE_RATE_HZ,
            "full_scale_peak_v": ADC_FULL_SCALE_PEAK_V,
            "full_scale_sine_rms_v": ADC_FULL_SCALE_PEAK_V / math.sqrt(2.0),
            "derived_input_noise_rms_v": adc_noise_rms_v,
            "derived_input_noise_equivalent_pp_v_6p6x": adc_noise_rms_v * ADC_NOISE_CREST_FACTOR,
            "snr_is_typical_not_maximum_noise_guarantee": True,
        },
        "hall_sensor": {
            "noise_density_input_referred_t_per_sqrt_hz": HALL_NOISE_DENSITY_T_PER_SQRT_HZ,
            "noise_density_is_typical_not_maximum_guarantee": True,
            "noise_crest_factor_assumption": HALL_NOISE_CREST_FACTOR,
            "sensitivity_v_per_t": HALL_SENSITIVITY_V_PER_T,
            "datasheet_typical_output_noise_pp_v_at_20khz": HALL_DATASHEET_OUTPUT_NOISE_PP_V_AT_20KHZ,
            "derived_unfiltered_output_noise_pp_v_at_20khz": raw_sensor_pp,
        },
        "afe": {
            "r1_ohm": AFE_R1_OHM,
            "r2_ohm": AFE_R2_OHM,
            "c1_f": 3.3e-9,
            "c2_f": 3.3e-9,
            "source_resistance_ohm": AFE_SOURCE_RESISTANCE_OHM,
            "load_resistance_ohm": AFE_LOAD_RESISTANCE_OHM,
            "resistor_thermal_noise_resistance_upper_bound_ohm": AFE_NOISE_RESISTANCE_OHM,
            "resistor_noise_upper_bound_rms_v_at_20khz": resistor_20khz,
            "transfer_model": "existing exact two-node passive-ladder transfer",
        },
        "noise_budget": rows,
        "acceptance_checks": checks,
        "design_decisions_not_made": [
            "No DRV5055 suffix is selected.",
            "No ADC oversampling ratio or digital filter path is selected by this report.",
            "No maximum-noise acceptance limit is invented from typical datasheet values.",
            "No analog gain, attenuation or noise-shaping stage is selected.",
        ],
        "limitations": [
            "DRV5055 noise density and output noise values are typical datasheet values, not guaranteed maximum noise.",
            "ADS9324 SNR at OSR8 is a typical datasheet point; the derived input noise is not a guaranteed maximum noise specification.",
            "The 6.6× RMS equivalent peak-to-peak span is a statistical comparison convention, not a guaranteed peak-to-peak bound.",
            "The Hall noise density is treated as white over each integration band; the 20 kHz case is checked against the datasheet typical output-noise figure, while 1 kHz and 8 kHz cases are bandwidth sensitivity calculations.",
            "The AFE transfer is nominal and ideal; component tolerance mismatch is covered separately by the channel-mismatch study.",
            "External resistor noise is a conservative unfiltered Johnson-noise upper bound; exact individual resistor-noise transfer functions are not modeled.",
            "Power-supply noise, reference noise, ADC aperture jitter, 1/f noise below the stated density region, RF interference, aliasing, ground coupling and magnetic hysteresis are not included.",
            "The noise budget does not prove a physical board or sensor assembly; bench noise measurements remain required before hardware acceptance.",
        ],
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
        raise SystemExit("ADS9324 noise-budget study failed: " + ", ".join(failed))
    print("ADS9324 Hall/AFE noise-budget study passed for A2/A3/A4 at 1, 8 and 20 kHz.")


if __name__ == "__main__":
    main()
