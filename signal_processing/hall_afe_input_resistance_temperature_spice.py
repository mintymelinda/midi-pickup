#!/usr/bin/env python3
"""Sweep ADS9324 R_IN temperature drift through nine Hall channels and AIN10.

This is a first-order input-resistance sensitivity derived from TI SBASB22
typical/max drift coefficients around the 1 Mohm typical value at 25 C. The
separate 0.8/1.0/1.2 Mohm min/typ/max envelope already applies across the
full -40 C to +125 C range and is not stacked with this drift sweep.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
from pathlib import Path
from typing import Any

from hall_afe_design import (
    ADS9324Candidate,
    ADS9324_INPUT_RESISTANCE_MAX_OHM,
    ADS9324_INPUT_RESISTANCE_MIN_OHM,
    ADS9324_INPUT_RESISTANCE_TEMP_DRIFT_MAX_PPM_PER_C,
    ADS9324_INPUT_RESISTANCE_TEMP_DRIFT_TYPICAL_PPM_PER_C,
    ADS9324_INPUT_RESISTANCE_TYPICAL_OHM,
    ADS9324_OPERATING_TEMPERATURE_MAX_C,
    ADS9324_OPERATING_TEMPERATURE_MIN_C,
    HallAFEArchitecture,
)
from hall_afe_nine_channel_spice import (
    MONITOR_DIVIDER_BOTTOM_OHM,
    MONITOR_DIVIDER_TOP_OHM,
    OPERATING_POINT_TOLERANCE_V,
    _run_supply_case,
)
from hall_afe_return_load_spice import (
    HALL_SOURCE_RESISTANCE_POINTS_OHM,
    RETURN_POLICIES,
    _return_values,
    _summarize,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DECK = REPOSITORY_ROOT / "hardware" / "spice" / "hall_afe_nine_channel.cir"
REFERENCE_SUPPLY_V = 5.0

TEMPERATURE_POINTS_C = (
    ADS9324_OPERATING_TEMPERATURE_MIN_C,
    25.0,
    ADS9324_OPERATING_TEMPERATURE_MAX_C,
)
DRIFT_SCENARIOS = (
    ("typical", ADS9324_INPUT_RESISTANCE_TEMP_DRIFT_TYPICAL_PPM_PER_C),
    ("maximum", ADS9324_INPUT_RESISTANCE_TEMP_DRIFT_MAX_PPM_PER_C),
)

MAX_DC_ERROR_V = OPERATING_POINT_TOLERANCE_V
MAX_ADJUSTABLE_HALL_RETURN_MISMATCH_FRACTION = 0.005
MAX_ADJUSTABLE_MONITOR_RETURN_MISMATCH_FRACTION = 0.0015


def build_input_resistance_temperature_scenarios() -> list[dict[str, Any]]:
    """Build nine R_IN scenarios without stacking min/max limits and drift."""
    adc_typical = ADS9324Candidate()
    scenarios: list[dict[str, Any]] = [
        {
            "scenario": "reference-25c-typical",
            "temperature_c": 25.0,
            "drift_class": "reference",
            "drift_ppm_per_c": 0.0,
            "drift_sign": 0.0,
            "delta_temperature_c": 0.0,
            "input_resistance_ohm": ADS9324_INPUT_RESISTANCE_TYPICAL_OHM,
        }
    ]

    for temperature_c in (
        ADS9324_OPERATING_TEMPERATURE_MIN_C,
        ADS9324_OPERATING_TEMPERATURE_MAX_C,
    ):
        for drift_name, drift_ppm_per_c in DRIFT_SCENARIOS:
            for sign_name, drift_sign in (("negative", -1.0), ("positive", 1.0)):
                input_resistance = adc_typical.input_resistance_with_temperature_drift(
                    temperature_c,
                    drift_ppm_per_c=drift_ppm_per_c,
                    drift_sign=drift_sign,
                )
                scenarios.append(
                    {
                        "scenario": (
                            f"{temperature_c:+.0f}c-{drift_name}-{sign_name}"
                        ),
                        "temperature_c": temperature_c,
                        "drift_class": drift_name,
                        "drift_ppm_per_c": drift_ppm_per_c,
                        "drift_sign": drift_sign,
                        "delta_temperature_c": temperature_c - 25.0,
                        "input_resistance_ohm": input_resistance,
                    }
                )

    if len(scenarios) != 9:
        raise AssertionError(
            f"Expected one reference plus eight thermal corners, got {len(scenarios)}"
        )
    names = [item["scenario"] for item in scenarios]
    if len(names) != len(set(names)):
        raise AssertionError("Input-resistance thermal scenario names must be unique")
    values = [item["input_resistance_ohm"] for item in scenarios]
    if len(values) != len(set(values)):
        raise AssertionError("Input-resistance thermal scenario values must be unique")
    if min(values) < ADS9324_INPUT_RESISTANCE_MIN_OHM:
        raise AssertionError("Thermal scenarios escaped the datasheet R_IN minimum")
    if max(values) > ADS9324_INPUT_RESISTANCE_MAX_OHM:
        raise AssertionError("Thermal scenarios escaped the datasheet R_IN maximum")
    return scenarios


def build_temperature_return_cases() -> list[dict[str, Any]]:
    """Build 6 Hall source × 9 R_IN thermal × 3 return-policy cases."""
    cases: list[dict[str, Any]] = []
    for source_ohm in HALL_SOURCE_RESISTANCE_POINTS_OHM:
        for temperature in build_input_resistance_temperature_scenarios():
            adc_ohm = float(temperature["input_resistance_ohm"])
            for policy in RETURN_POLICIES:
                hall_return, monitor_return = _return_values(
                    policy,
                    source_ohm,
                    adc_ohm,
                )
                case_id = (
                    f"src-{source_ohm:.0f}-ohm_"
                    f"rin-{adc_ohm:.0f}-ohm_"
                    f"{temperature['scenario']}_"
                    f"{policy}"
                )
                cases.append(
                    {
                        "name": case_id,
                        "source_resistance_ohm": source_ohm,
                        "adc_input_resistance_ohm": adc_ohm,
                        "temperature_c": temperature["temperature_c"],
                        "drift_class": temperature["drift_class"],
                        "drift_ppm_per_c": temperature["drift_ppm_per_c"],
                        "drift_sign": temperature["drift_sign"],
                        "delta_temperature_c": temperature["delta_temperature_c"],
                        "temperature_scenario": temperature["scenario"],
                        "return_policy": policy,
                        "negative_return_ohm": hall_return,
                        "monitor_return_ohm": monitor_return,
                    }
                )
    if len(cases) != 162:
        raise AssertionError(f"Expected 162 temperature/load cases, got {len(cases)}")
    names = [case["name"] for case in cases]
    if len(names) != len(set(names)):
        raise AssertionError("Temperature/load case identifiers must be unique")
    return cases


def _summarize_temperature_case(case: dict[str, Any]) -> dict[str, Any]:
    summary = _summarize(case)
    circuit = case["circuit_parameters"]
    summary.update(
        {
            "temperature_c": circuit["temperature_c"],
            "temperature_scenario": circuit["temperature_scenario"],
            "temperature_delta_from_25c": circuit["delta_temperature_c"],
            "drift_class": circuit["drift_class"],
            "drift_ppm_per_c": circuit["drift_ppm_per_c"],
            "drift_sign": circuit["drift_sign"],
            "resistance_drift_fraction_from_1m_ohm": (
                circuit["adc_input_resistance_ohm"]
                / ADS9324_INPUT_RESISTANCE_TYPICAL_OHM
                - 1.0
            ),
        }
    )
    return summary


def run_hall_afe_input_resistance_temperature_study(
    *,
    output_dir: Path | str,
    ngspice_executable: str | None = None,
    deck_path: Path | str = DEFAULT_DECK,
) -> dict[str, Any]:
    executable = ngspice_executable or shutil.which("ngspice")
    if not executable:
        raise FileNotFoundError(
            "ngspice was not found on PATH; install the pinned CI simulator "
            "or pass ngspice_executable explicitly"
        )
    executable = str(Path(executable).resolve())
    version_result = subprocess.run(
        [executable, "-v"],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    version_text = (version_result.stdout + "\n" + version_result.stderr).strip()
    if version_result.returncode != 0 or "ngspice" not in version_text.lower():
        raise RuntimeError(f"Unable to identify ngspice version:\n{version_text}")
    version_line = next(
        (
            line.strip()
            for line in version_text.splitlines()
            if "ngspice-" in line.lower()
        ),
        None,
    )
    if version_line is None:
        raise RuntimeError(
            f"ngspice version output did not contain a version identifier:\n{version_text}"
        )

    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    template = Path(deck_path).read_text(encoding="utf-8")
    definitions = build_temperature_return_cases()
    full_results = []

    for definition in definitions:
        adc = ADS9324Candidate(
            input_resistance_ohm=definition["adc_input_resistance_ohm"]
        )
        architecture = HallAFEArchitecture(adc=adc)
        circuit_case = {
            **definition,
            "monitor_top_ohm": MONITOR_DIVIDER_TOP_OHM,
            "monitor_bottom_ohm": MONITOR_DIVIDER_BOTTOM_OHM,
        }
        result = _run_supply_case(
            REFERENCE_SUPPLY_V,
            output_dir=output_dir,
            executable=executable,
            template=template,
            architecture=architecture,
            circuit_case=circuit_case,
            case_name=definition["name"],
        )
        result["circuit_parameters"]["return_policy"] = definition["return_policy"]
        full_results.append(result)

    summaries = [_summarize_temperature_case(item) for item in full_results]
    by_policy = {
        policy: [item for item in summaries if item["return_policy"] == policy]
        for policy in RETURN_POLICIES
    }
    by_temperature = {
        temperature: [
            item for item in summaries if item["temperature_c"] == temperature
        ]
        for temperature in TEMPERATURE_POINTS_C
    }
    selectable_hall = by_policy["selectable_nearest_10_ohm"]
    selectable_monitor = by_policy["selectable_nearest_10_ohm"]

    checks = {
        "all_162_cases_present": len(summaries) == 162,
        "all_six_hall_source_resistance_points_present": sorted(
            {item["source_resistance_ohm"] for item in summaries}
        ) == list(HALL_SOURCE_RESISTANCE_POINTS_OHM),
        "all_three_temperature_points_present": (
            len(by_temperature[-40.0]) == 72
            and len(by_temperature[25.0]) == 18
            and len(by_temperature[125.0]) == 72
        ),
        "both_typical_and_maximum_drift_scenarios_present": all(
            any(
                item["drift_class"] == drift_name
                for item in summaries
            )
            for drift_name, _ in DRIFT_SCENARIOS
        ),
        "both_drift_polarities_present": {-1.0, 0.0, 1.0}.issubset(
            {item["drift_sign"] for item in summaries}
        ),
        "all_three_return_policies_present": all(
            len(by_policy[policy]) == 54 for policy in RETURN_POLICIES
        ),
        "all_rin_values_remain_inside_full_datasheet_min_max_envelope": all(
            ADS9324_INPUT_RESISTANCE_MIN_OHM
            <= item["adc_input_resistance_ohm"]
            <= ADS9324_INPUT_RESISTANCE_MAX_OHM
            for item in summaries
        ),
        "all_162_hall_and_monitor_dc_comparisons_pass": all(
            item["max_abs_hall_dc_error_v"] <= MAX_DC_ERROR_V
            and abs(item["ain10_dc_error_v"]) <= MAX_DC_ERROR_V
            for item in summaries
        ),
        "all_162_channel_and_transfer_checks_pass": all(
            all(item["checks"].values()) for item in summaries
        ),
        "selectable_hall_return_remains_matched": all(
            item["hall_return_mismatch_fraction"]
            <= MAX_ADJUSTABLE_HALL_RETURN_MISMATCH_FRACTION
            for item in selectable_hall
        ),
        "selectable_monitor_return_remains_matched": all(
            item["monitor_return_mismatch_fraction"]
            <= MAX_ADJUSTABLE_MONITOR_RETURN_MISMATCH_FRACTION
            for item in selectable_monitor
        ),
    }

    policy_summary = {}
    for policy, items in by_policy.items():
        policy_summary[policy] = {
            "case_count": len(items),
            "max_hall_return_mismatch_fraction": max(
                item["hall_return_mismatch_fraction"] for item in items
            ),
            "max_monitor_return_mismatch_fraction": max(
                item["monitor_return_mismatch_fraction"] for item in items
            ),
            "max_abs_hall_dc_error_v": max(
                item["max_abs_hall_dc_error_v"] for item in items
            ),
            "max_abs_ain10_dc_error_v": max(
                abs(item["ain10_dc_error_v"]) for item in items
            ),
            "max_transient_error_fraction": max(
                item["channel1_transient_error_fraction"] for item in items
            ),
        }

    temperature_summary = {}
    for temperature, items in by_temperature.items():
        temperature_summary[str(temperature)] = {
            "case_count": len(items),
            "min_input_resistance_ohm": min(
                item["adc_input_resistance_ohm"] for item in items
            ),
            "max_input_resistance_ohm": max(
                item["adc_input_resistance_ohm"] for item in items
            ),
            "max_abs_hall_dc_error_v": max(
                item["max_abs_hall_dc_error_v"] for item in items
            ),
            "max_abs_ain10_dc_error_v": max(
                abs(item["ain10_dc_error_v"]) for item in items
            ),
            "max_transient_error_fraction": max(
                item["channel1_transient_error_fraction"] for item in items
            ),
        }

    report = {
        "status": "passed" if all(checks.values()) else "failed",
        "evidence_class": "ngspice_ads9324_input_resistance_temperature_drift_sensitivity",
        "design_status": "schematic_level_candidate_not_released",
        "simulator": {
            "name": "ngspice",
            "version_line": version_line,
        },
        "reference_supply_v": REFERENCE_SUPPLY_V,
        "case_count": len(summaries),
        "case_counts": {
            "hall_source_resistance_points": len(HALL_SOURCE_RESISTANCE_POINTS_OHM),
            "temperature_scenarios": 9,
            "temperatures_c": list(TEMPERATURE_POINTS_C),
            "return_policies": len(RETURN_POLICIES),
            "total_cases": len(summaries),
        },
        "datasheet_input_resistance_specification": {
            "minimum_ohm": ADS9324_INPUT_RESISTANCE_MIN_OHM,
            "typical_ohm_at_25c": ADS9324_INPUT_RESISTANCE_TYPICAL_OHM,
            "maximum_ohm": ADS9324_INPUT_RESISTANCE_MAX_OHM,
            "minimum_maximum_temperature_range_c": [
                ADS9324_OPERATING_TEMPERATURE_MIN_C,
                ADS9324_OPERATING_TEMPERATURE_MAX_C,
            ],
            "temperature_drift_typical_ppm_per_c": (
                ADS9324_INPUT_RESISTANCE_TEMP_DRIFT_TYPICAL_PPM_PER_C
            ),
            "temperature_drift_maximum_ppm_per_c": (
                ADS9324_INPUT_RESISTANCE_TEMP_DRIFT_MAX_PPM_PER_C
            ),
            "input_capacitance_typical_f": 10e-12,
            "source": "TI ADS9324 SBASB22 December 2025, section 5.5, page 7",
        },
        "acceptance_tolerances": {
            "operating_point_voltage_error_v": MAX_DC_ERROR_V,
            "selectable_hall_return_mismatch_fraction": (
                MAX_ADJUSTABLE_HALL_RETURN_MISMATCH_FRACTION
            ),
            "selectable_monitor_return_mismatch_fraction": (
                MAX_ADJUSTABLE_MONITOR_RETURN_MISMATCH_FRACTION
            ),
        },
        "thermal_model": {
            "reference_resistance_ohm": ADS9324_INPUT_RESISTANCE_TYPICAL_OHM,
            "reference_temperature_c": 25.0,
            "formula": "R_IN(T)=1Mohm*(1+sign*TC_ppm_per_C*1e-6*(T-25C))",
            "drift_polarities": [-1.0, 1.0],
            "temperature_points_c": list(TEMPERATURE_POINTS_C),
            "important_separation": (
                "The 0.8/1.0/1.2 Mohm minimum/typical/maximum R_IN envelope applies "
                "over -40C to +125C. The separate 10/30 ppm/C drift coefficient "
                "is applied only around the 1 Mohm typical value; it is not stacked "
                "on the min/max envelope."
            ),
        },
        "return_policy_definitions": {
            "existing_fixed": {
                "hall_ohm": 1470.0,
                "monitor_ohm": 4990.0,
            },
            "nominal_fixed": {
                "hall_ohm": 1460.0,
                "monitor_ohm": 4980.0,
            },
            "selectable_nearest_10_ohm": {
                "hall_rule": "nearest 10 ohm to Rsource + R1 + R2",
                "monitor_rule": "nearest 10 ohm to the loaded divider Thevenin resistance at the drifted R_IN",
            },
        },
        "model_scope": [
            "The drift calculation starts at the TI 1 Mohm typical R_IN value at 25C and applies both signs of the published thermal-drift magnitude.",
            "The 0.8/1.0/1.2 Mohm min/typ/max envelope is a separate full-temperature specification and is not multiplied by the drift factor.",
            "The drifted R_IN value is applied consistently to each of the nine Hall AINP/AINM input loads and the AIN10 positive/negative input loads.",
            "Hall source resistance remains an independent 0–300 ohm engineering sensitivity input, not a sourced TI sensor guarantee.",
            "Hall/magnet temperature coefficients and external resistor/capacitor temperature coefficients are not changed by this ADC-only thermal input-load sensitivity."
        ],
        "policy_summary": policy_summary,
        "temperature_summary": temperature_summary,
        "cases": summaries,
        "acceptance_checks": checks,
        "limitations": [
            "The datasheet provides an R_IN temperature-drift magnitude; drift direction is not specified here, so both signs are modelled.",
            "The thermal coefficient is applied linearly as a first-order bound around 25C; no curvature or hysteresis is claimed.",
            "The external Hall/AINP/AINM paths and the AIN10 divider remain the same behavioural circuit model used in the preceding return/load study.",
            "This does not model internal switched input acquisition, clamp leakage, ADC gain/offset temperature drift, or converter noise temperature dependence.",
            "The temperature points describe ADC ambient temperature only; Hall-sensor and magnet temperature are not swept in this increment.",
            "The 0.8/1.0/1.2 Mohm R_IN min/typ/max specification remains the separate full-temperature envelope; it is not combined with drift.",
            "No vendor silicon macromodel, physical measurement, PCB parasitics, physical crosstalk or bench validation is claimed."
        ],
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/hall-afe-input-resistance-temperature-spice"),
    )
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--ngspice", type=str, default=None)
    parser.add_argument("--deck", type=Path, default=DEFAULT_DECK)
    args = parser.parse_args()

    report = run_hall_afe_input_resistance_temperature_study(
        output_dir=args.output_dir,
        ngspice_executable=args.ngspice,
        deck_path=args.deck,
    )
    report_path = args.report or (
        args.output_dir / "hall-afe-input-resistance-temperature-report.json"
    )
    report_path = Path(report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    if report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
