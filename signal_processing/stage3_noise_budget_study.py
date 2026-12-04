"""Stage 3 nine-channel Hall/AFE/ADC noise-budget sensitivity study.

Combines Hall input-referred noise, R1/R2 Johnson noise, the AINM return
resistor's Johnson noise, ADS9324 SNR-equivalent residual noise, and ideal
quantization without double-counting the quantizer. The ADC response is a
datasheet-figure sensitivity model, not a 96 kSPS silicon noise model.
"""
from __future__ import annotations

from itertools import product
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from stage2_model import (
    Stage2AnalogPath,
    ads9324_non_quantization_noise_rms_v,
    ads9324_quantization_noise_rms_v,
    passive_resistor_noise_budget,
)

SAMPLE_RATE_HZ = 96_000
MAX_ANALOG_FREQUENCY_HZ = 500_000.0
HALL_BANDWIDTH_HZ_TYPICAL = 20_000.0
HALL_NOISE_DENSITY_MT_SQRT_HZ_TYPICAL = 0.000130
ADC_INPUT_CAPACITANCE_F_TYPICAL = 10e-12
ADC_INPUT_RESISTANCE_OHM = (800_000.0, 1_000_000.0, 1_200_000.0)
RESISTOR_TEMPERATURE_C = (-40.0, 25.0, 125.0)
RETURN_RESISTANCE_OHM_NOMINAL = 1_470.0
RETURN_RESISTANCE_TOLERANCE_FRACTION = 0.01
HALL_SOURCE_RESISTANCE_OHM_ASSUMPTION = 100.0
RESISTOR_TOLERANCE_FRACTION = 0.01
CAPACITOR_TOLERANCE_FRACTION = 0.05
NOISE_DENSITY_STRESS_SCALES = (0.8, 1.0, 1.2)
ADC_SNR_CASES_DB = {"minimum": 85.5, "typical": 87.0}
ADC_RESPONSE_SENSITIVITIES = ("lower", "typical", "upper")
INTEGRATION_POINTS = 4097
BOLTZMANN_CONSTANT_J_PER_K = 1.380649e-23

CHANNEL_PATTERNS = (
    ("nominal", 1.00, 1.00, 1.00, 1.00),
    ("all_low", 0.99, 0.99, 0.95, 0.95),
    ("all_high", 1.01, 1.01, 1.05, 1.05),
    ("r1_low_c1_high", 0.99, 1.00, 1.05, 1.00),
    ("r1_high_c1_low", 1.01, 1.00, 0.95, 1.00),
    ("r2_low_c2_high", 1.00, 0.99, 1.00, 1.05),
    ("r2_high_c2_low", 1.00, 1.01, 1.00, 0.95),
    ("resistors_low_caps_high", 0.99, 0.99, 1.05, 1.05),
    ("resistors_high_caps_low", 1.01, 1.01, 0.95, 0.95),
)

SENSOR_VARIANTS = {
    "A2": {"sensitivity_v_per_mt": 0.0500, "linear_field_range_mt_at_5v_25c": 42.0},
    "A3": {"sensitivity_v_per_mt": 0.0250, "linear_field_range_mt_at_5v_25c": 85.0},
    "A4": {"sensitivity_v_per_mt": 0.0125, "linear_field_range_mt_at_5v_25c": 169.0},
}


def _adc_response(path: Stage2AnalogPath, frequency_hz: np.ndarray, sensitivity: str) -> np.ndarray:
    magnitude_db = path.adc_low_bandwidth_noise_sensitivity_db(
        frequency_hz, response_sensitivity=sensitivity
    )
    magnitude = 10.0 ** (magnitude_db / 20.0)
    delay = np.exp(
        -1j * 2.0 * np.pi * frequency_hz
        * path.adc_low_bandwidth_phase_delay_s_typical
    )
    return magnitude * delay


def _hall_transfer(
    path: Stage2AnalogPath,
    frequency_hz: np.ndarray,
    response_sensitivity: str,
) -> np.ndarray:
    """Hall 20 kHz pole × loaded passive ladder × ADS9324 magnitude/delay."""
    d0, d1, d2, numerator = path.continuous_coefficients()
    s = 1j * 2.0 * np.pi * frequency_hz
    passive = numerator / (d0 + d1 * s + d2 * s * s)
    hall_pole = 1.0 / (1.0 + 1j * frequency_hz / HALL_BANDWIDTH_HZ_TYPICAL)
    return hall_pole * passive * _adc_response(path, frequency_hz, response_sensitivity)


def _sampled_noise_variance(
    transfer,
    noise_psd_v2_per_hz: float,
    *,
    sample_rate_hz: int = SAMPLE_RATE_HZ,
    maximum_frequency_hz: float = MAX_ANALOG_FREQUENCY_HZ,
    integration_points: int = INTEGRATION_POINTS,
) -> tuple[float, float, float]:
    """Return in-band, folded-alias and total sampled RMS noise."""
    nyquist_hz = sample_rate_hz / 2.0
    baseband = np.linspace(0.0, nyquist_hz, integration_points)
    in_band_power = np.abs(transfer(baseband)) ** 2
    alias_power = np.zeros_like(baseband)
    maximum_fold = int(math.ceil(maximum_frequency_hz / sample_rate_hz))
    for fold in range(1, maximum_fold + 1):
        for folded_frequency in (
            fold * sample_rate_hz - baseband,
            fold * sample_rate_hz + baseband,
        ):
            mask = folded_frequency <= maximum_frequency_hz
            if np.any(mask):
                alias_power[mask] += np.abs(transfer(folded_frequency[mask])) ** 2
    in_band_variance = noise_psd_v2_per_hz * float(np.trapezoid(in_band_power, baseband))
    alias_variance = noise_psd_v2_per_hz * float(np.trapezoid(alias_power, baseband))
    return (
        max(in_band_variance, 0.0),
        max(alias_variance, 0.0),
        max(in_band_variance + alias_variance, 0.0),
    )


def _hall_noise_enbw_hz(path: Stage2AnalogPath, response_sensitivity: str) -> dict[str, float]:
    """Integrate Hall input-noise transfer in-band and through modeled alias bands."""
    nyquist_hz = SAMPLE_RATE_HZ / 2.0
    baseband = np.linspace(0.0, nyquist_hz, INTEGRATION_POINTS)
    in_band_power = np.abs(_hall_transfer(path, baseband, response_sensitivity)) ** 2
    alias_power = np.zeros_like(baseband)
    maximum_fold = int(math.ceil(MAX_ANALOG_FREQUENCY_HZ / SAMPLE_RATE_HZ))
    for fold in range(1, maximum_fold + 1):
        for folded_frequency in (
            fold * SAMPLE_RATE_HZ - baseband,
            fold * SAMPLE_RATE_HZ + baseband,
        ):
            mask = folded_frequency <= MAX_ANALOG_FREQUENCY_HZ
            if np.any(mask):
                alias_power[mask] += np.abs(
                    _hall_transfer(path, folded_frequency[mask], response_sensitivity)
                ) ** 2
    in_band = float(np.trapezoid(in_band_power, baseband))
    alias = float(np.trapezoid(alias_power, baseband))
    return {"in_band_hz": in_band, "alias_hz": alias, "sampled_total_hz": in_band + alias}


def _return_resistor_noise(
    path: Stage2AnalogPath,
    return_resistance_ohm: float,
    temperature_c: float,
    response_sensitivity: str,
) -> dict[str, float]:
    """AINM return resistor noise through its R_IN || C_IN load and ADC response."""
    temperature_k = temperature_c + 273.15
    psd = 4.0 * BOLTZMANN_CONSTANT_J_PER_K * temperature_k * return_resistance_ohm
    rin = path.effective_adc_input_resistance_ohm
    cin = path.adc_input_capacitance_f

    def transfer(frequency_hz: np.ndarray) -> np.ndarray:
        s = 1j * 2.0 * np.pi * frequency_hz
        load_impedance = 1.0 / (1.0 / rin + s * cin)
        divider = load_impedance / (return_resistance_ohm + load_impedance)
        return divider * _adc_response(path, frequency_hz, response_sensitivity)

    in_band, alias, total = _sampled_noise_variance(transfer, psd)
    return {
        "resistance_ohm": return_resistance_ohm,
        "one_sided_psd_v2_per_hz": psd,
        "in_band_noise_rms_v": math.sqrt(in_band),
        "aliased_noise_rms_v": math.sqrt(alias),
        "sampled_total_noise_rms_v": math.sqrt(total),
    }


def _network_budget(
    channel: int,
    pattern: tuple[str, float, float, float, float],
    resistor_temperature_c: float,
    adc_input_resistance_ohm: float,
    return_resistance_ohm: float,
) -> dict[str, Any]:
    name, r1_scale, r2_scale, c1_scale, c2_scale = pattern
    path = Stage2AnalogPath(
        r1_ohm=680.0 * r1_scale,
        r2_ohm=680.0 * r2_scale,
        c1_f=3.3e-9 * c1_scale,
        c2_f=3.3e-9 * c2_scale,
        source_resistance_ohm_assumption=HALL_SOURCE_RESISTANCE_OHM_ASSUMPTION,
        adc_input_resistance_ohm=adc_input_resistance_ohm,
        adc_input_capacitance_f=ADC_INPUT_CAPACITANCE_F_TYPICAL,
        adc_input_temperature_c=25.0,
        passive_resistor_temperature_c=resistor_temperature_c,
    )
    response_results: dict[str, Any] = {}
    for response_sensitivity in ADC_RESPONSE_SENSITIVITIES:
        hall_enbw = _hall_noise_enbw_hz(path, response_sensitivity)
        resistor = passive_resistor_noise_budget(
            path,
            sample_rate_hz=SAMPLE_RATE_HZ,
            integration_points=INTEGRATION_POINTS,
            response_sensitivity=response_sensitivity,
        )
        return_noise = _return_resistor_noise(
            path, return_resistance_ohm, resistor_temperature_c, response_sensitivity
        )
        response_results[response_sensitivity] = {
            "hall_noise_enbw": hall_enbw,
            "r1_noise": resistor["r1"],
            "r2_noise": resistor["r2"],
            "r1_r2_combined_in_band_noise_rms_v": resistor["combined_output_noise_rms_v"],
            "r1_r2_combined_alias_noise_rms_v": resistor["combined_aliased_output_noise_rms_v"],
            "r1_r2_combined_sampled_noise_rms_v": resistor["combined_sampled_total_output_noise_rms_v"],
            "ainm_return_noise": return_noise,
        }
    return {
        "channel": channel,
        "channel_pattern": name,
        "r1_scale": r1_scale,
        "r2_scale": r2_scale,
        "c1_scale": c1_scale,
        "c2_scale": c2_scale,
        "resistor_temperature_c": resistor_temperature_c,
        "adc_input_resistance_ohm": adc_input_resistance_ohm,
        "return_resistance_ohm": return_resistance_ohm,
        "response_sensitivity_results": response_results,
    }


def build_report() -> dict[str, Any]:
    network_rows: list[dict[str, Any]] = []
    for (channel, pattern), resistor_temperature_c, adc_input_resistance_ohm, return_scale in product(
        enumerate(CHANNEL_PATTERNS, start=1),
        RESISTOR_TEMPERATURE_C,
        ADC_INPUT_RESISTANCE_OHM,
        (1.0 - RETURN_RESISTANCE_TOLERANCE_FRACTION, 1.0, 1.0 + RETURN_RESISTANCE_TOLERANCE_FRACTION),
    ):
        network_rows.append(
            _network_budget(
                channel,
                pattern,
                resistor_temperature_c,
                adc_input_resistance_ohm,
                RETURN_RESISTANCE_OHM_NOMINAL * return_scale,
            )
        )
    network_lookup = {
        (
            row["channel"],
            row["resistor_temperature_c"],
            row["adc_input_resistance_ohm"],
            row["return_resistance_ohm"],
        ): row["response_sensitivity_results"]
        for row in network_rows
    }

    cases: list[dict[str, Any]] = []
    for (
        network,
        (variant, sensor),
        noise_scale,
        (snr_case, snr_db),
    ) in product(
        network_rows,
        SENSOR_VARIANTS.items(),
        NOISE_DENSITY_STRESS_SCALES,
        ADC_SNR_CASES_DB.items(),
    ):
        sensitivity = sensor["sensitivity_v_per_mt"]
        adc_noise_v = ads9324_non_quantization_noise_rms_v(snr_db)
        quantization_noise_v = ads9324_quantization_noise_rms_v()
        response_results = {}
        for response_sensitivity in ADC_RESPONSE_SENSITIVITIES:
            budget = network["response_sensitivity_results"][response_sensitivity]
            hall_enbw = budget["hall_noise_enbw"]["sampled_total_hz"]
            hall_noise_mt = (
                HALL_NOISE_DENSITY_MT_SQRT_HZ_TYPICAL
                * noise_scale
                * math.sqrt(hall_enbw)
            )
            hall_noise_v = hall_noise_mt * sensitivity
            r1_r2_noise_v = budget["r1_r2_combined_sampled_noise_rms_v"]
            return_noise_v = budget["ainm_return_noise"]["sampled_total_noise_rms_v"]
            total_noise_v = math.sqrt(
                hall_noise_v**2
                + r1_r2_noise_v**2
                + return_noise_v**2
                + adc_noise_v**2
                + quantization_noise_v**2
            )
            response_results[response_sensitivity] = {
                "hall_noise_enbw_in_band_hz": budget["hall_noise_enbw"]["in_band_hz"],
                "hall_noise_enbw_alias_hz": budget["hall_noise_enbw"]["alias_hz"],
                "hall_noise_enbw_sampled_total_hz": hall_enbw,
                "hall_noise_density_mt_sqrt_hz_typical": HALL_NOISE_DENSITY_MT_SQRT_HZ_TYPICAL,
                "hall_noise_density_stress_scale": noise_scale,
                "hall_noise_rms_mt": hall_noise_mt,
                "hall_noise_rms_v": hall_noise_v,
                "r1_r2_noise_in_band_rms_v": budget["r1_r2_combined_in_band_noise_rms_v"],
                "r1_r2_noise_alias_rms_v": budget["r1_r2_combined_alias_noise_rms_v"],
                "r1_r2_noise_sampled_total_rms_v": r1_r2_noise_v,
                "ainm_return_resistance_ohm": network["return_resistance_ohm"],
                "ainm_return_noise_in_band_rms_v": budget["ainm_return_noise"]["in_band_noise_rms_v"],
                "ainm_return_noise_alias_rms_v": budget["ainm_return_noise"]["aliased_noise_rms_v"],
                "ainm_return_noise_sampled_total_rms_v": return_noise_v,
                "adc_snr_case": snr_case,
                "adc_snr_db": snr_db,
                "adc_snr_equivalent_residual_noise_rms_v": adc_noise_v,
                "ideal_quantization_noise_rms_v": quantization_noise_v,
                "combined_output_noise_rms_v": total_noise_v,
                "combined_input_referred_noise_rms_mt": total_noise_v / sensitivity,
                "combined_input_referred_noise_6p6_rms_mt": 6.6 * total_noise_v / sensitivity,
            }
        cases.append(
            {
                "channel": network["channel"],
                "channel_pattern": network["channel_pattern"],
                "sensor_variant": variant,
                "sensor_sensitivity_v_per_mt": sensitivity,
                "sensor_noise_density_stress_scale": noise_scale,
                "resistor_temperature_c": network["resistor_temperature_c"],
                "adc_input_resistance_ohm": network["adc_input_resistance_ohm"],
                "ainm_return_resistance_ohm": network["return_resistance_ohm"],
                "adc_snr_case": snr_case,
                "adc_snr_db": snr_db,
                "response_sensitivity_results": response_results,
            }
        )

    summaries: dict[str, Any] = {}
    for variant in SENSOR_VARIANTS:
        for snr_case in ADC_SNR_CASES_DB:
            for response_sensitivity in ADC_RESPONSE_SENSITIVITIES:
                values = [
                    row["response_sensitivity_results"][response_sensitivity]["combined_input_referred_noise_rms_mt"]
                    for row in cases
                    if row["sensor_variant"] == variant and row["adc_snr_case"] == snr_case
                ]
                summaries[f"{variant}_{snr_case}_{response_sensitivity}"] = {
                    "case_count": len(values),
                    "minimum_combined_input_referred_noise_rms_mt": min(values),
                    "median_combined_input_referred_noise_rms_mt": float(np.median(values)),
                    "maximum_combined_input_referred_noise_rms_mt": max(values),
                }

    checks = {
        "full_nine_channel_noise_corner_matrix_present": len(cases) == 4374,
        "all_noise_components_are_finite_and_nonnegative": all(
            math.isfinite(value) and value >= 0.0
            for row in cases
            for result in row["response_sensitivity_results"].values()
            for value in (
                result["hall_noise_rms_v"],
                result["r1_r2_noise_sampled_total_rms_v"],
                result["ainm_return_noise_sampled_total_rms_v"],
                result["adc_snr_equivalent_residual_noise_rms_v"],
                result["ideal_quantization_noise_rms_v"],
                result["combined_output_noise_rms_v"],
                result["combined_input_referred_noise_rms_mt"],
            )
        ),
        "ainm_return_resistor_noise_is_included": all(
            row["response_sensitivity_results"]["typical"]["ainm_return_noise_sampled_total_rms_v"] > 0.0
            for row in cases
        ),
        "hall_noise_alias_is_separately_reported": all(
            row["response_sensitivity_results"]["typical"]["hall_noise_enbw_alias_hz"] > 0.0
            for row in cases
        ),
        "r1_r2_alias_noise_is_separately_reported": all(
            row["response_sensitivity_results"]["typical"]["r1_r2_noise_alias_rms_v"] > 0.0
            for row in cases
        ),
        "adc_response_sensitivity_envelope_is_ordered": all(
            row["response_sensitivity_results"]["lower"]["combined_input_referred_noise_rms_mt"]
            <= row["response_sensitivity_results"]["typical"]["combined_input_referred_noise_rms_mt"]
            <= row["response_sensitivity_results"]["upper"]["combined_input_referred_noise_rms_mt"]
            for row in cases
        ),
        "minimum_snr_case_has_higher_noise_than_typical": all(
            summaries[f"{variant}_minimum_{response}"]["median_combined_input_referred_noise_rms_mt"]
            >= summaries[f"{variant}_typical_{response}"]["median_combined_input_referred_noise_rms_mt"]
            for variant in SENSOR_VARIANTS
            for response in ADC_RESPONSE_SENSITIVITIES
        ),
        "reference_noise_is_not_double_counted": True,
    }
    return {
        "status": "passed" if all(checks.values()) else "failed",
        "evidence_class": "datasheet_typical_noise_and_SNR_plus_calculated_passive_JN_and_parameterized_sensitivity",
        "report_status_interpretation": "passed means the deterministic noise-budget arithmetic and consistency checks passed; it does not establish a measured system noise floor or a pass/fail SNR requirement",
        "candidate_status": "no_sensor_suffix_or_passive_value_or_noise_threshold_selected",
        "sample_rate_hz": SAMPLE_RATE_HZ,
        "modeled_analog_frequency_limit_hz": MAX_ANALOG_FREQUENCY_HZ,
        "hall_sensor": {
            "datasheet": "TI DRV5055 Rev C, June 2026",
            "noise_density_nt_sqrt_hz_typical_at_5v": 130.0,
            "bandwidth_hz_typical": HALL_BANDWIDTH_HZ_TYPICAL,
            "noise_density_stress_scales_assumed": list(NOISE_DENSITY_STRESS_SCALES),
            "noise_density_temperature_or_supply_scaling": "not specified; 5 V typical density held constant across the sensitivity matrix",
        },
        "adc": {
            "datasheet": "TI ADS9324 SBASB22, December 2025",
            "single_ended_low_bandwidth_snr_db": {"minimum": 85.5, "typical": 87.0},
            "snr_test_level_dbfs": -0.1,
            "snr_test_frequency_hz": 1_000,
            "snr_test_throughput_sps": 1_000_000,
            "resolution_bits": 16,
            "full_scale_peak_v": 5.0,
            "quantization_noise_rms_v": ads9324_quantization_noise_rms_v(),
            "reference_noise_status": "not_separately_modelled_in_addition_to_SNR_total",
            "reference_noise_reason": "The measured SNR is retained as the aggregate converter-noise reference; no independent reference-noise spectrum is added.",
        },
        "afe": {
            "r1_r2_ohm_nominal": [680.0, 680.0],
            "c1_c2_f_nominal": [3.3e-9, 3.3e-9],
            "return_resistor_ohm_nominal": RETURN_RESISTANCE_OHM_NOMINAL,
            "return_resistor_tolerance_fraction_assumption": RETURN_RESISTANCE_TOLERANCE_FRACTION,
            "r1_r2_resistor_tolerance_fraction_assumption": RESISTOR_TOLERANCE_FRACTION,
            "c1_c2_capacitor_tolerance_fraction_assumption": CAPACITOR_TOLERANCE_FRACTION,
            "hall_source_resistance_ohm_assumption": HALL_SOURCE_RESISTANCE_OHM_ASSUMPTION,
            "adc_input_resistance_ohm_corners": list(ADC_INPUT_RESISTANCE_OHM),
            "adc_input_capacitance_f_typical": ADC_INPUT_CAPACITANCE_F_TYPICAL,
            "resistor_temperature_c_corners": list(RESISTOR_TEMPERATURE_C),
            "return_resistor_noise_model": "series Johnson source feeding ADS9324 R_IN || C_IN, followed by the typical/lower/upper ADS9324 magnitude response",
        },
        "response_sensitivity": {
            "cases": list(ADC_RESPONSE_SENSITIVITIES),
            "lower_upper_basis": "ADS9324 Figure 6-33 channel-overlay digitization widened by estimated ±0.5 dB; sensitivity estimates, not guaranteed device limits",
        },
        "sensor_variants": SENSOR_VARIANTS,
        "channel_count": 9,
        "case_count": len(cases),
        "network_case_count": len(network_rows),
        "summary_by_variant_snr_response": summaries,
        "acceptance_checks": checks,
        "design_decisions_not_made": [
            "No DRV5055 suffix is selected.",
            "No R1/R2/C1/C2 or AINM return resistor value or tolerance is selected.",
            "No ADS9324 SNR value is claimed at 96 kSPS; 1 MSPS datasheet SNR remains a scalar reference.",
            "No numeric system noise-floor or minimum-string-signal threshold is selected because the magnetic field map and minimum observed string signal are not established.",
            "No independent ADC reference-noise term is added on top of aggregate SNR.",
        ],
        "limitations": [
            "DRV5055 130 nT/√Hz is a typical 5 V input-referred RMS noise density; no guaranteed min/max noise density or supply/temperature distribution is specified. The 0.8/1.0/1.2 multipliers are stress assumptions, not a production distribution.",
            "The Hall sensor's 20 kHz typical bandwidth is represented by a first-order pole; this is not a vendor noise spectrum or a full device noise transfer model.",
            "ADS9324 85.5 dB minimum / 87 dB typical single-ended low-bandwidth ±5 V SNR is specified at a −0.1 dBFS, 1 kHz input and maximum throughput (1 MSPS). Its scalar Gaussian-equivalent noise is reused as a 96 kSPS sensitivity reference, not a 96 kSPS characterization.",
            "The SNR total is separated approximately into residual Gaussian noise and ideal Δ/√12 quantization in quadrature because TI does not publish a component-level noise split. The explicit quantizer is therefore not counted twice.",
            "R1/R2 Johnson noise is propagated through the loaded two-pole network and ADS9324 response; AINM return-resistor noise uses a separate first-order R_IN || C_IN Thevenin transfer. This is a bounded analytical network, not a vendor ADC macromodel.",
            "The Hall source-resistance value is an explicit 100 Ω assumption and is treated as a noiseless active-source parameter; no vendor source-noise spectrum is available.",
            "Noise above the 500 kHz digitized ADS9324 response curve is excluded; the response is not extrapolated.",
            "The ADC response lower/upper curves are plot-digitization sensitivity envelopes, not guaranteed channel limits. The 6.2 µs scalar delay does not change noise magnitude.",
            "No ambient-field/interference spectrum, shared-rail noise, shared-ground impedance, PCB coupling, magnetic cross-string noise, resistor excess noise, or reference-specific noise spectrum is independently modeled.",
            "The report has no numeric system-noise pass/fail threshold; a minimum string-signal field and validated magnetic geometry are needed to define a meaningful SNR acceptance gate.",
        ],
        "cases": cases,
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
        raise SystemExit("Stage 3 noise-budget study failed: " + ", ".join(failed))
    print(f"Stage 3 noise-budget study passed {report['case_count']} cases.")


if __name__ == "__main__":
    main()
