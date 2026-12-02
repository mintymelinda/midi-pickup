#!/usr/bin/env python3
"""Run Stage 3 Hall AFE passive/source-resistance sensitivity corners in ngspice.

This is an ideal schematic-level behavioural comparison, not physical validation
or a vendor DRV5055/ADS9324 silicon macromodel.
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

import numpy as np

from hall_afe_design import HallAFEArchitecture
from hall_afe_nine_channel_spice import (
    AC_MAGNITUDE_TOLERANCE_DB,
    AC_PHASE_TOLERANCE_DEG,
    INDEPENDENT_CHANNEL_RIPPLE_TOLERANCE_V,
    MONITOR_DIVIDER_BOTTOM_OHM,
    MONITOR_DIVIDER_TOP_OHM,
    MONITOR_RETURN_OHM,
    OPERATING_POINT_TOLERANCE_V,
    TRANSIENT_AMPLITUDE_RELATIVE_TOLERANCE,
    _run_supply_case,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DECK = REPOSITORY_ROOT / "hardware" / "spice" / "hall_afe_nine_channel.cir"
REFERENCE_SUPPLY_V = 5.0
HALL_SOURCE_RESISTANCE_POINTS_OHM = (0.0, 50.0, 100.0, 150.0, 200.0, 300.0)
RESISTOR_SCALES = (0.99, 1.01)
CAPACITOR_SCALES = (0.95, 1.05)
MONITOR_RESISTOR_SCALES = (0.99, 1.01)


def _component_tolerance_cases() -> list[dict[str, Any]]:
    cases = []
    for r1, r2, c1, c2 in itertools.product(
        RESISTOR_SCALES,
        RESISTOR_SCALES,
        CAPACITOR_SCALES,
        CAPACITOR_SCALES,
    ):
        name = (
            f"filter-r1-{r1:.2f}-r2-{r2:.2f}-"
            f"c1-{c1:.2f}-c2-{c2:.2f}"
        )
        cases.append(
            {
                "name": name,
                "category": "hall_filter_component_tolerance",
                "source_resistance_ohm": 100.0,
                "r1_ohm": 680.0 * r1,
                "r2_ohm": 680.0 * r2,
                "c1_f": 3.3e-9 * c1,
                "c2_f": 3.3e-9 * c2,
            }
        )
    return cases


def _source_resistance_cases() -> list[dict[str, Any]]:
    return [
        {
            "name": f"hall-source-{source_ohm:.0f}-ohm",
            "category": "hall_source_resistance_sensitivity",
            "source_resistance_ohm": source_ohm,
        }
        for source_ohm in HALL_SOURCE_RESISTANCE_POINTS_OHM
    ]


def _monitor_resistor_cases() -> list[dict[str, Any]]:
    cases = []
    for top_scale, bottom_scale, return_scale in itertools.product(
        MONITOR_RESISTOR_SCALES,
        MONITOR_RESISTOR_SCALES,
        MONITOR_RESISTOR_SCALES,
    ):
        cases.append(
            {
                "name": (
                    f"ain10-rdiv-top-{top_scale:.2f}-"
                    f"bottom-{bottom_scale:.2f}-return-{return_scale:.2f}"
                ),
                "category": "ain10_divider_and_return_tolerance",
                "monitor_top_ohm": MONITOR_DIVIDER_TOP_OHM * top_scale,
                "monitor_bottom_ohm": MONITOR_DIVIDER_BOTTOM_OHM * bottom_scale,
                "monitor_return_ohm": MONITOR_RETURN_OHM * return_scale,
            }
        )
    return cases


def build_tolerance_cases() -> list[dict[str, Any]]:
    """Return all independent R/C, Hall source and AIN10 resistor cases."""
    cases = (
        _component_tolerance_cases()
        + _source_resistance_cases()
        + _monitor_resistor_cases()
    )
    if len(cases) != 30:
        raise AssertionError(f"Expected 30 tolerance/sensitivity cases; got {len(cases)}")
    names = [case["name"] for case in cases]
    if len(names) != len(set(names)):
        raise AssertionError("Tolerance case identifiers must be unique")
    return cases


def _case_summary(case: dict[str, Any]) -> dict[str, Any]:
    circuit = case["circuit_parameters"]
    return {
        "name": case["name"],
        "category": circuit["category"],
        "source_resistance_ohm": circuit["source_resistance_ohm"],
        "r1_ohm": circuit["r1_ohm"],
        "r2_ohm": circuit["r2_ohm"],
        "c1_f": circuit["c1_f"],
        "c2_f": circuit["c2_f"],
        "monitor_top_ohm": circuit["monitor_top_ohm"],
        "monitor_bottom_ohm": circuit["monitor_bottom_ohm"],
        "monitor_return_ohm": circuit["monitor_return_ohm"],
        "max_abs_hall_dc_error_v": max(
            abs(channel["adc_error_v"]) for channel in case["channels"]
        ),
        "ain10_error_v": case["ain10_monitor"]["error_v"],
        "signal_return_mismatch_fraction": case["signal_return_mismatch_fraction"],
        "monitor_return_mismatch_fraction": case["monitor_return_mismatch_fraction"],
        "channel1_ac_magnitude_error_db": case["ac_comparison"]["max_abs_magnitude_error_db"],
        "channel1_ac_phase_error_deg": case["ac_comparison"]["max_abs_phase_error_deg"],
        "channel1_transient_amplitude_error_fraction": case["transient_comparison"]["relative_amplitude_error_fraction"],
        "max_unstimulated_channel_ripple_v": case["transient_comparison"]["maximum_unstimulated_channel_or_monitor_peak_to_peak_v"],
        "checks": case["checks"],
    }


def run_hall_afe_tolerance_study(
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
    architecture = HallAFEArchitecture()
    definitions = build_tolerance_cases()

    results = []
    for definition in definitions:
        result = _run_supply_case(
            REFERENCE_SUPPLY_V,
            output_dir=output_dir,
            executable=executable,
            template=template,
            architecture=architecture,
            circuit_case=definition,
            case_name=definition["name"],
        )
        results.append(result)

    summaries = [_case_summary(result) for result in results]
    all_case_checks = all(
        all(summary["checks"].values())
        for summary in summaries
    )
    source_cases = [
        summary
        for summary in summaries
        if summary["category"] == "hall_source_resistance_sensitivity"
    ]
    filter_cases = [
        summary
        for summary in summaries
        if summary["category"] == "hall_filter_component_tolerance"
    ]
    monitor_cases = [
        summary
        for summary in summaries
        if summary["category"] == "ain10_divider_and_return_tolerance"
    ]

    frequency_8khz = 8_000.0
    frequency_nyquist = architecture.nyquist_hz
    transfer_metrics = []
    for result in results:
        circuit = result["circuit_parameters"]
        transfer_args = {
            "source_resistance_ohm": circuit["source_resistance_ohm"],
            "r1_scale": circuit["r1_ohm"] / 680.0,
            "r2_scale": circuit["r2_ohm"] / 680.0,
            "c1_scale": circuit["c1_f"] / 3.3e-9,
            "c2_scale": circuit["c2_f"] / 3.3e-9,
        }
        passband_gain_db = 20.0 * math.log10(
            abs(complex(architecture.transfer(frequency_8khz, **transfer_args)))
        )
        nyquist_gain_db = 20.0 * math.log10(
            abs(complex(architecture.transfer(frequency_nyquist, **transfer_args)))
        )
        transfer_metrics.append(
            {
                "name": result["name"],
                "category": circuit["category"],
                "passband_loss_8khz_db": -passband_gain_db,
                "nyquist_attenuation_db": -nyquist_gain_db,
            }
        )

    all_dc_errors_within_limit = all(
        item["max_abs_hall_dc_error_v"] <= OPERATING_POINT_TOLERANCE_V
        and abs(item["ain10_error_v"]) <= OPERATING_POINT_TOLERANCE_V
        for item in summaries
    )
    checks = {
        "all_30_tolerance_cases_pass_all_hall_and_monitor_dc_checks": (
            len(summaries) == 30 and all_dc_errors_within_limit and all_case_checks
        ),
        "all_16_independent_filter_component_corners_present": len(filter_cases) == 16,
        "all_six_hall_source_resistance_points_present": sorted(
            item["source_resistance_ohm"] for item in source_cases
        ) == list(HALL_SOURCE_RESISTANCE_POINTS_OHM),
        "all_eight_ain10_divider_return_corners_present": len(monitor_cases) == 8,
        "all_ac_comparisons_match_analytical_model": all(
            item["channel1_ac_magnitude_error_db"] <= AC_MAGNITUDE_TOLERANCE_DB
            and item["channel1_ac_phase_error_deg"] <= AC_PHASE_TOLERANCE_DEG
            for item in summaries
        ),
        "all_transient_comparisons_match_analytical_model": all(
            item["channel1_transient_amplitude_error_fraction"]
            <= TRANSIENT_AMPLITUDE_RELATIVE_TOLERANCE
            for item in summaries
        ),
        "all_unstimulated_channels_remain_independent": all(
            item["max_unstimulated_channel_ripple_v"]
            <= INDEPENDENT_CHANNEL_RIPPLE_TOLERANCE_V
            for item in summaries
        ),
    }

    signal_return_sensitivity = [
        {
            "source_resistance_ohm": item["source_resistance_ohm"],
            "signal_positive_thevenin_ohm": (
                item["source_resistance_ohm"] + 2.0 * 680.0
            ),
            "negative_return_ohm": 1_470.0,
            "mismatch_fraction": item["signal_return_mismatch_fraction"],
        }
        for item in source_cases
    ]
    report = {
        "status": "passed" if all(checks.values()) else "failed",
        "evidence_class": "ngspice_behavioural_tolerance_and_source_impedance_sensitivity",
        "design_status": "schematic_level_candidate_not_released",
        "simulator": {
            "name": "ngspice",
            "version_line": version_line,
        },
        "reference_supply_v": REFERENCE_SUPPLY_V,
        "case_count": len(results),
        "case_counts_by_category": {
            "hall_filter_component_tolerance": len(filter_cases),
            "hall_source_resistance_sensitivity": len(source_cases),
            "ain10_divider_and_return_tolerance": len(monitor_cases),
        },
        "acceptance_tolerances": {
            "operating_point_voltage_error_v": OPERATING_POINT_TOLERANCE_V,
            "max_abs_ac_magnitude_error_db": AC_MAGNITUDE_TOLERANCE_DB,
            "max_abs_ac_phase_error_deg": AC_PHASE_TOLERANCE_DEG,
            "max_relative_transient_amplitude_error": TRANSIENT_AMPLITUDE_RELATIVE_TOLERANCE,
            "max_unstimulated_channel_or_monitor_ripple_v": INDEPENDENT_CHANNEL_RIPPLE_TOLERANCE_V,
        },
        "summary": {
            "max_abs_hall_dc_error_v": max(item["max_abs_hall_dc_error_v"] for item in summaries),
            "max_abs_ain10_dc_error_v": max(abs(item["ain10_error_v"]) for item in summaries),
            "max_abs_ac_magnitude_error_db": max(item["channel1_ac_magnitude_error_db"] for item in summaries),
            "max_abs_ac_phase_error_deg": max(item["channel1_ac_phase_error_deg"] for item in summaries),
            "max_relative_transient_amplitude_error_fraction": max(item["channel1_transient_amplitude_error_fraction"] for item in summaries),
            "max_unstimulated_channel_or_monitor_ripple_v": max(item["max_unstimulated_channel_ripple_v"] for item in summaries),
            "max_signal_return_mismatch_fraction_in_source_sweep": max(item["mismatch_fraction"] for item in signal_return_sensitivity),
        },
        "filter_transfer_sensitivity": transfer_metrics,
        "signal_return_impedance_sensitivity": signal_return_sensitivity,
        "monitor_return_mismatch_fraction_range": {
            "minimum": min(item["monitor_return_mismatch_fraction"] for item in summaries),
            "maximum": max(item["monitor_return_mismatch_fraction"] for item in summaries),
        },
        "cases": summaries,
        "acceptance_checks": checks,
        "limitations": [
            "All results are ideal schematic-level behavioural SPICE cross-checks, not bench measurements.",
            "The DRV5055 and ADS9324 are not vendor silicon macromodels; noise, quantization, ADC conversion nonlinearity and clamp currents are not simulated.",
            "The 0–300 ohm Hall source-resistance points are sensitivity inputs, not a sourced TI minimum/typical/maximum specification.",
            "The 1.47 kohm negative return is fixed while source resistance changes; mismatch is reported as a circuit-balance sensitivity, not a CMRR prediction.",
            "The 10 kohm AIN10 divider and 4.99 kohm return receive independent ±1% corners with the ADS9324 typical 1 Mohm / 10 pF load.",
            "The common sensor rail is ideal, so regulator impedance, decoupling parasitics, rail droop and supply-mediated channel coupling remain unmodelled.",
            "No physical crosstalk, magnet field map, displacement calibration, PCB parasitics or physical validation is claimed.",
        ],
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/hall-afe-tolerance-spice"),
    )
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--ngspice", type=str, default=None)
    parser.add_argument("--deck", type=Path, default=DEFAULT_DECK)
    args = parser.parse_args()

    report = run_hall_afe_tolerance_study(
        output_dir=args.output_dir,
        ngspice_executable=args.ngspice,
        deck_path=args.deck,
    )
    report_path = args.report or (args.output_dir / "hall-afe-tolerance-spice-report.json")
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
