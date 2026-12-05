"""Stage 3 nine-channel mismatch and ADS9324 crosstalk/calibration study.

This report separates Hall sensor offset/gain spread, passive RC mismatch,
ADS9324 internal offset calibration, per-channel system calibration, and
ADC isolation crosstalk. Datasheet typical figure observations are not promoted
to guaranteed min/max limits.
"""
from __future__ import annotations

import cmath
import json
import math
from pathlib import Path
from typing import Any

from hall_afe_design import HallAFEArchitecture

CHANNEL_COUNT = 9
ADC_RANGE_PEAK_V = 5.0
ADC_RESOLUTION_BITS = 16
ADC_LSB_V = 2.0 * ADC_RANGE_PEAK_V / (2**ADC_RESOLUTION_BITS)
HALL_SUPPLY_V = 5.0
HALL_QUIESCENT_RATIO = (0.486, 0.514)
HALL_A2_SENSITIVITY_V_PER_MT = (0.0475, 0.0525)
HALL_A2_SENSITIVITY_TYPICAL_V_PER_MT = 0.050
HALL_A2_SENSITIVITY_TOLERANCE_FRACTION = 0.05
SYSTEM_OFFSET_CAL_RANGE_LSB = (-128.0, 127.75)
SYSTEM_OFFSET_CAL_STEP_LSB = 0.25
SYSTEM_GAIN_CAL_RANGE_FRACTION = (-0.125, 0.124985)
ADC_CAL_FIGURE_BEFORE = {"channel_to_channel_mismatch_lsb": 40.0, "offset_error_abs_lsb": 30.0}
ADC_CAL_FIGURE_AFTER = {"channel_to_channel_mismatch_lsb": 15.0, "offset_error_abs_lsb": 8.0}
ADC_CROSSTALK_DC_MIN_DB = -100.0
ADC_CAL_SINGLE_SHOT_WAIT_S = 0.125
ADC_CAL_FREE_RUNNING_CONVST_COUNT = 100_000
CONVST_RATE_HZ = 96_000.0
HALL_AFE_R1_OHM = 680.0
HALL_AFE_R2_OHM = 680.0
HALL_AFE_C1_F = 3.3e-9
HALL_AFE_C2_F = 3.3e-9
HALL_AFE_RESISTOR_TOLERANCE = 0.01
HALL_AFE_CAPACITOR_TOLERANCE = 0.05
CROSSTALK_AC_SCENARIOS_DB = (-80.0, -60.0, -40.0)
AGGRESSOR_SIGNAL_V = 4.1


def _db20(value: float) -> float:
    return 20.0 * math.log10(value)


def channel_mismatch_profiles() -> list[dict[str, float | int | str]]:
    """Return the deterministic R/C corner pattern assigned to each victim channel."""
    # Deterministic tolerance patterns chosen to span independent component corners.
    patterns = [
        ("nominal", 1.00, 1.00, 1.00, 1.00),
        ("all_low", 0.99, 0.99, 0.95, 0.95),
        ("all_high", 1.01, 1.01, 1.05, 1.05),
        ("r1_low_c1_high", 0.99, 1.00, 1.05, 1.00),
        ("r1_high_c1_low", 1.01, 1.00, 0.95, 1.00),
        ("r2_low_c2_high", 1.00, 0.99, 1.00, 1.05),
        ("r2_high_c2_low", 1.00, 1.01, 1.00, 0.95),
        ("resistors_low_caps_high", 0.99, 0.99, 1.05, 1.05),
        ("resistors_high_caps_low", 1.01, 1.01, 0.95, 0.95),
    ]
    return [
        {
            "channel": index + 1,
            "scenario": name,
            "r1_scale": r1,
            "r2_scale": r2,
            "c1_scale": c1,
            "c2_scale": c2,
        }
        for index, (name, r1, r2, c1, c2) in enumerate(patterns)
    ]


def _rc_channel_scenarios() -> list[dict[str, float | str]]:
    """Backward-compatible alias; keep the existing report profile unchanged."""
    return channel_mismatch_profiles()


def _crosstalk_scenario(db: float, aggressors: int) -> dict[str, float | int]:
    ratio = 10.0 ** (db / 20.0)
    single_v = AGGRESSOR_SIGNAL_V * ratio
    summed_v = single_v * aggressors
    return {
        "isolation_db": db,
        "aggressor_count": aggressors,
        "single_aggressor_victim_error_v": single_v,
        "coherent_sum_victim_error_v": summed_v,
        "single_aggressor_error_lsb": single_v / ADC_LSB_V,
        "coherent_sum_error_lsb": summed_v / ADC_LSB_V,
    }


def build_report() -> dict[str, Any]:
    architecture = HallAFEArchitecture()
    frequency_hz = 8_000.0
    channels = _rc_channel_scenarios()
    for row in channels:
        response = architecture.transfer(
            frequency_hz,
            source_resistance_ohm=100.0,
            r1_scale=row["r1_scale"],
            r2_scale=row["r2_scale"],
            c1_scale=row["c1_scale"],
            c2_scale=row["c2_scale"],
        )
        response = complex(response)
        row["magnitude"] = abs(response)
        row["magnitude_db"] = _db20(abs(response))
        row["phase_deg"] = math.degrees(cmath.phase(response))

    magnitudes_db = [float(row["magnitude_db"]) for row in channels]
    phases = [float(row["phase_deg"]) for row in channels]
    q_min_v = HALL_SUPPLY_V * HALL_QUIESCENT_RATIO[0]
    q_max_v = HALL_SUPPLY_V * HALL_QUIESCENT_RATIO[1]
    q_peak_deviation_v = max(
        HALL_SUPPLY_V * 0.5 - q_min_v,
        q_max_v - HALL_SUPPLY_V * 0.5,
    )
    q_peak_deviation_lsb = q_peak_deviation_v / ADC_LSB_V
    q_peak_to_peak_lsb = (q_max_v - q_min_v) / ADC_LSB_V
    system_offset_min_v = SYSTEM_OFFSET_CAL_RANGE_LSB[0] * ADC_LSB_V
    system_offset_max_v = SYSTEM_OFFSET_CAL_RANGE_LSB[1] * ADC_LSB_V
    system_offset_abs_range_v = max(abs(system_offset_min_v), abs(system_offset_max_v))
    system_offset_coverage_fraction = system_offset_abs_range_v / q_peak_deviation_v

    before = ADC_CAL_FIGURE_BEFORE
    after = ADC_CAL_FIGURE_AFTER
    dc_crosstalk_single = _crosstalk_scenario(ADC_CROSSTALK_DC_MIN_DB, 1)
    dc_crosstalk_eight = _crosstalk_scenario(ADC_CROSSTALK_DC_MIN_DB, 8)
    ac_scenarios = [
        _crosstalk_scenario(db, 1) | {"evidence_class": "hypothetical_AC_sensitivity_scenario_not_datasheet_limit"}
        for db in CROSSTALK_AC_SCENARIOS_DB
    ]
    ac_coherent = [
        _crosstalk_scenario(db, 8) | {"evidence_class": "hypothetical_AC_sensitivity_scenario_not_datasheet_limit"}
        for db in CROSSTALK_AC_SCENARIOS_DB
    ]

    single_shot_lost_frames = int(round(ADC_CAL_SINGLE_SHOT_WAIT_S * CONVST_RATE_HZ))
    free_running_wait_s = ADC_CAL_FREE_RUNNING_CONVST_COUNT / CONVST_RATE_HZ
    checks = {
        "nine_independent_channel_tolerance_patterns_present": len(channels) == CHANNEL_COUNT,
        "hall_quiescent_spread_exceeds_adc_system_offset_trim_range": q_peak_deviation_v > system_offset_abs_range_v,
        "system_offset_cal_step_is_quarter_lsb": SYSTEM_OFFSET_CAL_STEP_LSB == 0.25,
        "adc_internal_calibration_figure_shows_reduced_offset_mismatch": after["channel_to_channel_mismatch_lsb"] < before["channel_to_channel_mismatch_lsb"],
        "adc_internal_calibration_figure_shows_reduced_absolute_offset": after["offset_error_abs_lsb"] < before["offset_error_abs_lsb"],
        "dc_single_aggressor_crosstalk_below_one_lsb": dc_crosstalk_single["single_aggressor_error_lsb"] < 1.0,
        "dc_eight_aggressor_coherent_sum_is_reported": dc_crosstalk_eight["coherent_sum_error_lsb"] > 1.0,
        "ac_crosstalk_scenarios_are_not_claimed_as_datasheet_limits": all(row["evidence_class"].startswith("hypothetical") for row in ac_scenarios + ac_coherent),
        "single_shot_calibration_gap_is_explicit": single_shot_lost_frames == 12_000,
        "free_running_calibration_gap_is_explicit": math.isclose(free_running_wait_s, 100_000.0 / 96_000.0, rel_tol=0.0, abs_tol=1e-12),
    }
    return {
        "status": "passed" if all(checks.values()) else "failed",
        "report_status_interpretation": "passed means study assertions passed; it does not mean the circuit has no channel mismatch or crosstalk",
        "evidence_class": "datasheet_limits_plus_typical_figure_observations_plus_parameterized_sensitivity",
        "channel_count": CHANNEL_COUNT,
        "adc": {
            "part": "ADS9324",
            "datasheet": "TI SBASB22, December 2025",
            "single_ended_range_peak_v": ADC_RANGE_PEAK_V,
            "resolution_bits": ADC_RESOLUTION_BITS,
            "lsb_v": ADC_LSB_V,
            "isolation_crosstalk_at_dc_min_db": ADC_CROSSTALK_DC_MIN_DB,
            "system_offset_cal_range_lsb": list(SYSTEM_OFFSET_CAL_RANGE_LSB),
            "system_offset_cal_step_lsb": SYSTEM_OFFSET_CAL_STEP_LSB,
            "system_gain_cal_range_fraction": list(SYSTEM_GAIN_CAL_RANGE_FRACTION),
            "adc_cal_single_shot_wait_s": ADC_CAL_SINGLE_SHOT_WAIT_S,
            "adc_cal_free_running_convst_count": ADC_CAL_FREE_RUNNING_CONVST_COUNT,
            "adc_cal_free_running_wait_s_at_96ksps": free_running_wait_s,
            "adc_cal_disconnects_external_adc_inputs_during_calibration": True,
        },
        "hall_sensor": {
            "part": "DRV5055A2",
            "supply_v": HALL_SUPPLY_V,
            "quiescent_ratio_min_max": list(HALL_QUIESCENT_RATIO),
            "quiescent_voltage_min_max_v": [q_min_v, q_max_v],
            "quiescent_peak_deviation_from_midpoint_v": q_peak_deviation_v,
            "quiescent_peak_deviation_from_midpoint_lsb": q_peak_deviation_lsb,
            "quiescent_channel_spread_peak_to_peak_v": q_max_v - q_min_v,
            "quiescent_channel_spread_peak_to_peak_lsb": q_peak_to_peak_lsb,
            "sensitivity_min_max_v_per_mt": list(HALL_A2_SENSITIVITY_V_PER_MT),
            "sensitivity_typical_v_per_mt": HALL_A2_SENSITIVITY_TYPICAL_V_PER_MT,
            "sensitivity_tolerance_fraction": HALL_A2_SENSITIVITY_TOLERANCE_FRACTION,
        },
        "system_offset_calibration_assessment": {
            "maximum_absolute_correction_v": system_offset_abs_range_v,
            "fraction_of_hall_quiescent_peak_deviation_coverable": system_offset_coverage_fraction,
            "conclusion": "ADS9324 system offset trim alone cannot remove the full DRV5055A2 quiescent spread; per-channel host baseline calibration remains necessary.",
            "hall_quiescent_offset_is_external_sensor_offset_not_adc_internal_offset": True,
        },
        "adc_internal_offset_calibration": {
            "before": before | {"evidence_class": "datasheet_figure_observation_not_min_max_guarantee"},
            "after": after | {"evidence_class": "datasheet_figure_observation_not_min_max_guarantee"},
            "single_shot_lost_frames_per_channel_at_96ksps": single_shot_lost_frames,
            "single_shot_lost_channel_samples_across_nine_channels": single_shot_lost_frames * CHANNEL_COUNT,
            "free_running_lost_frames_per_channel": ADC_CAL_FREE_RUNNING_CONVST_COUNT,
            "calibration_module_disconnects_input_from_adc": True,
        },
        "passive_rc_channel_mismatch": {
            "frequency_hz": frequency_hz,
            "source_resistance_ohm_assumption": 100.0,
            "resistor_tolerance_fraction": HALL_AFE_RESISTOR_TOLERANCE,
            "capacitor_tolerance_fraction": HALL_AFE_CAPACITOR_TOLERANCE,
            "magnitude_spread_db": max(magnitudes_db) - min(magnitudes_db),
            "phase_spread_deg": max(phases) - min(phases),
            "channels": channels,
            "evidence_class": "deterministic_independent_component_corner_pattern_not_monte_carlo",
        },
        "crosstalk": {
            "datasheet_dc_single_aggressor": dc_crosstalk_single,
            "datasheet_dc_eight_aggressor_coherent_sum_sensitivity": dc_crosstalk_eight,
            "ac_sensitivity_scenarios_single_aggressor": ac_scenarios,
            "ac_sensitivity_scenarios_eight_coherent_aggressors": ac_coherent,
            "ac_crosstalk_spec_available": False,
            "ac_scenarios_note": "The ADS9324 datasheet's -100 dB isolation crosstalk value is specified at DC. AC values are sensitivity examples only and must not be treated as datasheet limits.",
        },
        "acceptance_checks": checks,
        "design_decisions_not_made": [
            "No Hall sensor suffix is selected.",
            "No automatic calibration schedule or runtime interruption policy is selected.",
            "No host baseline calibration algorithm or stored calibration format is selected.",
            "No AC crosstalk performance is inferred from the DC datasheet specification.",
            "No PCB layout, shared-impedance coupling or physical magnetic crosstalk is claimed.",
        ],
        "limitations": [
            "The ADS9324 pre/post ADC_CAL channel mismatch and offset values are observations from datasheet figures, not guaranteed min/max specifications.",
            "The system offset/gain calibration register examples and ADC_CAL block are distinct mechanisms; ADC_CAL corrects internal ADC errors, while system calibration can compensate external chain errors within its code range.",
            "The DRV5055 quiescent voltage spread is an external sensor offset; the ADS9324 system offset register's ±128 LSB range is insufficient to correct the full A2 ±70 mV deviation from midpoint.",
            "The Hall quiescent ratio spread is evaluated at 5 V and 25°C only; the separate temperature/supply effects are covered by the input-range study.",
            "The RC patterns span selected independent tolerance corners, not all 2^4 combinations and not a statistical production distribution.",
            "The ADS9324 -100 dB isolation crosstalk specification is at DC; no AC crosstalk guarantee is inferred.",
            "The coherent sum of eight aggressors is a mathematical sensitivity bound, not a guaranteed simultaneous-channel crosstalk result.",
            "No shared supply impedance, ground impedance, PCB parasitics, sensor-to-sensor magnetic coupling, or analog layout coupling is modeled.",
            "ADC_CAL disconnects the analog inputs during calibration; this study calculates the specified wait but does not select when to interrupt acquisition.",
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
        raise SystemExit("ADS9324 channel mismatch/crosstalk study failed: " + ", ".join(failed))
    print(f"ADS9324 channel mismatch/crosstalk study passed {CHANNEL_COUNT} channels.")


if __name__ == "__main__":
    main()
