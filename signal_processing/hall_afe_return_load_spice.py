#!/usr/bin/env python3
"""Compare Hall/monitor return options across ADC input-load sensitivity.

The 0.8/1.0/1.2 Mohm ADC input-resistance values are engineering sensitivity
points around the 1 Mohm nominal assumption, not claimed guaranteed TI limits.
All results are ideal schematic-level behavioural SPICE comparisons.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import shutil
import subprocess
from pathlib import Path
from typing import Any

from hall_afe_design import ADS9324Candidate, HallAFEArchitecture
from hall_afe_nine_channel_spice import (
    MONITOR_DIVIDER_BOTTOM_OHM,
    MONITOR_DIVIDER_TOP_OHM,
    MONITOR_RETURN_OHM,
    OPERATING_POINT_TOLERANCE_V,
    _run_supply_case,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DECK = REPOSITORY_ROOT / "hardware" / "spice" / "hall_afe_nine_channel.cir"

REFERENCE_SUPPLY_V = 5.0
HALL_SOURCE_RESISTANCE_POINTS_OHM = (0.0, 50.0, 100.0, 150.0, 200.0, 300.0)
ADC_INPUT_RESISTANCE_POINTS_OHM = (800_000.0, 1_000_000.0, 1_200_000.0)

RETURN_POLICIES = (
    "existing_fixed",
    "nominal_fixed",
    "selectable_nearest_10_ohm",
)

HALL_FILTER_R1_OHM = 680.0
HALL_FILTER_R2_OHM = 680.0
HALL_EXISTING_RETURN_OHM = 1_470.0
HALL_NOMINAL_RETURN_OHM = 1_460.0
MONITOR_EXISTING_RETURN_OHM = MONITOR_RETURN_OHM
MONITOR_NOMINAL_RETURN_OHM = 4_980.0

MAX_DC_ERROR_V = OPERATING_POINT_TOLERANCE_V
MAX_ADJUSTABLE_HALL_RETURN_MISMATCH_FRACTION = 0.005
MAX_ADJUSTABLE_MONITOR_RETURN_MISMATCH_FRACTION = 0.0015


def _nearest_10_ohm(value_ohm: float) -> float:
    """Select the nearest 10-ohm setting without banker's-round ambiguity."""
    return float(10 * math.floor(value_ohm / 10.0 + 0.5))


def _monitor_positive_thevenin_ohm(input_resistance_ohm: float) -> float:
    bottom_loaded = 1.0 / (
        1.0 / MONITOR_DIVIDER_BOTTOM_OHM
        + 1.0 / input_resistance_ohm
    )
    return 1.0 / (
        1.0 / MONITOR_DIVIDER_TOP_OHM
        + 1.0 / bottom_loaded
    )


def _return_values(
    policy: str,
    source_resistance_ohm: float,
    adc_input_resistance_ohm: float,
) -> tuple[float, float]:
    """Return Hall and AIN10 negative-return settings for one policy."""
    hall_positive_thevenin = (
        source_resistance_ohm + HALL_FILTER_R1_OHM + HALL_FILTER_R2_OHM
    )
    monitor_positive_thevenin = _monitor_positive_thevenin_ohm(
        adc_input_resistance_ohm
    )

    if policy == "existing_fixed":
        return HALL_EXISTING_RETURN_OHM, MONITOR_EXISTING_RETURN_OHM
    if policy == "nominal_fixed":
        return HALL_NOMINAL_RETURN_OHM, MONITOR_NOMINAL_RETURN_OHM
    if policy == "selectable_nearest_10_ohm":
        return (
            _nearest_10_ohm(hall_positive_thevenin),
            _nearest_10_ohm(monitor_positive_thevenin),
        )
    raise ValueError(f"Unknown return policy: {policy}")


def build_return_load_cases() -> list[dict[str, Any]]:
    """Build six source × three ADC-load × three return-policy cases."""
    cases: list[dict[str, Any]] = []
    for source_ohm, adc_ohm, policy in itertools.product(
        HALL_SOURCE_RESISTANCE_POINTS_OHM,
        ADC_INPUT_RESISTANCE_POINTS_OHM,
        RETURN_POLICIES,
    ):
        hall_return, monitor_return = _return_values(policy, source_ohm, adc_ohm)
        case_id = (
            f"source-{source_ohm:.0f}-ohm_"
            f"adc-input-{adc_ohm / 1e6:.1f}m_"
            f"return-{policy}"
        )
        cases.append(
            {
                "name": case_id,
                "source_resistance_ohm": source_ohm,
                "adc_input_resistance_ohm": adc_ohm,
                "return_policy": policy,
                "negative_return_ohm": hall_return,
                "monitor_return_ohm": monitor_return,
            }
        )
    if len(cases) != 54:
        raise AssertionError(f"Expected 54 return/load cases, got {len(cases)}")
    names = [item["name"] for item in cases]
    if len(names) != len(set(names)):
        raise AssertionError("Return/load case identifiers must be unique")
    return cases


def _summarize(case: dict[str, Any]) -> dict[str, Any]:
    circuit = case["circuit_parameters"]
    channels = case["channels"]
    monitor = case["ain10_monitor"]
    return {
        "name": case["name"],
        "return_policy": circuit["return_policy"],
        "source_resistance_ohm": circuit["source_resistance_ohm"],
        "adc_input_resistance_ohm": circuit["adc_input_resistance_ohm"],
        "hall_negative_return_ohm": circuit["negative_return_ohm"],
        "hall_positive_thevenin_ohm": case["positive_signal_source_thevenin_ohm"],
        "hall_return_mismatch_fraction": case["signal_return_mismatch_fraction"],
        "monitor_negative_return_ohm": monitor["negative_return_ohm"],
        "monitor_positive_thevenin_ohm": monitor["return_thevenin_ohm"],
        "monitor_return_mismatch_fraction": monitor["return_mismatch_fraction"],
        "max_abs_hall_dc_error_v": max(abs(item["adc_error_v"]) for item in channels),
        "ain10_dc_error_v": monitor["error_v"],
        "composite_ads9324_input_to_midi_8khz_magnitude_dbv": case["ac_comparison"]["comparison_points"][2]["composite_ads9324_input_to_midi_magnitude_dbv"],
        "channel1_ac_magnitude_error_db": case["ac_comparison"]["max_abs_magnitude_error_db"],
        "channel1_ac_phase_error_deg": case["ac_comparison"]["max_abs_phase_error_deg"],
        "channel1_transient_error_fraction": case["transient_comparison"]["relative_amplitude_error_fraction"],
        "max_unstimulated_ripple_v": case["transient_comparison"]["maximum_unstimulated_channel_or_monitor_peak_to_peak_v"],
        "checks": case["checks"],
    }


def run_hall_afe_return_load_study(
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
        (line.strip() for line in version_text.splitlines() if "ngspice-" in line.lower()),
        None,
    )
    if version_line is None:
        raise RuntimeError(
            f"ngspice version output did not contain a version identifier:\n{version_text}"
        )

    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    template = Path(deck_path).read_text(encoding="utf-8")
    definitions = build_return_load_cases()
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
        # Carry policy as report metadata; it does not change the netlist.
        result["circuit_parameters"]["return_policy"] = definition["return_policy"]
        full_results.append(result)

    summaries = [_summarize(item) for item in full_results]
    by_policy = {
        policy: [item for item in summaries if item["return_policy"] == policy]
        for policy in RETURN_POLICIES
    }

    adjustable_hall = by_policy["selectable_nearest_10_ohm"]
    adjustable_monitor = by_policy["selectable_nearest_10_ohm"]

    checks = {
        "all_54_cases_present": len(summaries) == 54,
        "all_source_resistance_points_present": sorted({
            item["source_resistance_ohm"] for item in summaries
        }) == list(HALL_SOURCE_RESISTANCE_POINTS_OHM),
        "all_adc_input_resistance_points_present": sorted({
            item["adc_input_resistance_ohm"] for item in summaries
        }) == list(ADC_INPUT_RESISTANCE_POINTS_OHM),
        "all_three_return_policies_present": all(
            len(by_policy[policy]) == 18 for policy in RETURN_POLICIES
        ),
        "all_54_dc_comparisons_pass": all(
            item["max_abs_hall_dc_error_v"] <= MAX_DC_ERROR_V
            and abs(item["ain10_dc_error_v"]) <= MAX_DC_ERROR_V
            for item in summaries
        ),
        "all_54_electrical_and_transfer_checks_pass": all(
            all(item["checks"].values()) for item in summaries
        ),
        "selectable_hall_return_stays_within_half_percent": all(
            item["hall_return_mismatch_fraction"]
            <= MAX_ADJUSTABLE_HALL_RETURN_MISMATCH_FRACTION
            for item in adjustable_hall
        ),
        "selectable_monitor_return_stays_within_015_percent": all(
            item["monitor_return_mismatch_fraction"]
            <= MAX_ADJUSTABLE_MONITOR_RETURN_MISMATCH_FRACTION
            for item in adjustable_monitor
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
            "max_ac_magnitude_error_db": max(
                item["channel1_ac_magnitude_error_db"] for item in items
            ),
            "max_ac_phase_error_deg": max(
                item["channel1_ac_phase_error_deg"] for item in items
            ),
            "max_transient_error_fraction": max(
                item["channel1_transient_error_fraction"] for item in items
            ),
        }

    report = {
        "status": "passed" if all(checks.values()) else "failed",
        "evidence_class": "ngspice_behavioural_return_policy_and_adc_input_load_sensitivity",
        "design_status": "schematic_level_candidate_not_released",
        "simulator": {
            "name": "ngspice",
            "version_line": version_line,
        },
        "reference_supply_v": REFERENCE_SUPPLY_V,
        "case_count": len(summaries),
        "case_counts": {
            "source_resistance_points": len(HALL_SOURCE_RESISTANCE_POINTS_OHM),
            "adc_input_resistance_points": len(ADC_INPUT_RESISTANCE_POINTS_OHM),
            "return_policies": len(RETURN_POLICIES),
        },
        "input_resistance_sensitivity_ohm": {
            "values": list(ADC_INPUT_RESISTANCE_POINTS_OHM),
            "classification": "TI ADS9324 SBASB22 electrical-characteristics R_IN minimum/typical/maximum values",
        },
        "return_policy_definitions": {
            "existing_fixed": {
                "hall_ohm": HALL_EXISTING_RETURN_OHM,
                "monitor_ohm": MONITOR_EXISTING_RETURN_OHM,
            },
            "nominal_fixed": {
                "hall_ohm": HALL_NOMINAL_RETURN_OHM,
                "monitor_ohm": MONITOR_NOMINAL_RETURN_OHM,
            },
            "selectable_nearest_10_ohm": {
                "hall_rule": "nearest 10 ohm to Rsource + R1 + R2 for each per-channel source estimate",
                "monitor_rule": "nearest 10 ohm to the loaded divider's positive Thevenin resistance at the ADC input-resistance case",
            },
        },
        "model_scope": [
            "All nine Hall observations and AIN10 are retained as independent ADC inputs in all 54 circuit cases.",
            "ADS9324 input resistance is varied consistently in each Hall positive/negative input and AIN10 positive/negative input; the 10 pF input capacitance is held at the declared nominal assumption.",
            "Hall and AIN10 return policies are fixed-existing, fixed-nominal, or selectable nearest-10-ohm match.",
            "Selectable return is a schematic-level policy comparison, not a released digitally controlled resistor or trim network.",
            "The input-resistance values are engineering sensitivity points, not verified guaranteed min/typ/max datasheet values.",
            "The 100 ohm source resistance remains an assumption; the 0–300 ohm points are sensitivities, not sourced TI limits.",
        ],
        "acceptance_tolerances": {
            "operating_point_voltage_error_v": MAX_DC_ERROR_V,
            "selectable_hall_return_mismatch_fraction": MAX_ADJUSTABLE_HALL_RETURN_MISMATCH_FRACTION,
            "selectable_monitor_return_mismatch_fraction": MAX_ADJUSTABLE_MONITOR_RETURN_MISMATCH_FRACTION,
        },
        "policy_summary": policy_summary,
        "cases": summaries,
        "acceptance_checks": checks,
        "limitations": [
            "No vendor DRV5055 or ADS9324 silicon macromodel is used.",
            "The positive and negative inputs are represented with resistive/capacitive behavioural loads, not the converter's complete switched input or sampling behaviour.",
            "Input-resistance values are deliberately chosen sensitivity points and must not be presented as ADS9324 guaranteed min/max specifications.",
            "Return mismatch is a passive Thevenin balance metric, not a CMRR, common-mode rejection or ADC gain-error prediction.",
            "The selectable nearest-10-ohm policy is a comparison target, not an assertion that a production trim circuit or resistor array has been selected.",
            "No noise, quantization, input clamps, serial conversion, PCB parasitics, supply impedance, physical crosstalk, field map or bench validation is claimed.",
        ],
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/hall-afe-return-load-spice"),
    )
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--ngspice", type=str, default=None)
    parser.add_argument("--deck", type=Path, default=DEFAULT_DECK)
    args = parser.parse_args()

    report = run_hall_afe_return_load_study(
        output_dir=args.output_dir,
        ngspice_executable=args.ngspice,
        deck_path=args.deck,
    )
    report_path = args.report or (args.output_dir / "hall-afe-return-load-report.json")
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
