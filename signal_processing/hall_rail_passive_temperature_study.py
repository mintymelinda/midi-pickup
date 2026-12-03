#!/usr/bin/env python3
"""Generate Stage 3 Hall-rail and passive-RC thermal sensitivity evidence."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from hall_rail_passive_temperature import build_stage3_rail_passive_temperature_report


def _json_default(value: object) -> object:
    """Convert NumPy scalar values (including ``numpy.bool_``) to JSON types."""
    item = getattr(value, "item", None)
    if callable(item):
        return item()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report",
        type=Path,
        default=Path(
            "artifacts/stage3-hall-rail-passive-temperature/"
            "hall-rail-passive-temperature-report.json"
        ),
    )
    args = parser.parse_args()
    report = build_stage3_rail_passive_temperature_report()
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        json.dumps(report, indent=2, sort_keys=True, default=_json_default) + "\n",
        encoding="utf-8",
    )
    summary = {
        "status": report["status"],
        "acceptance_checks": report["acceptance_checks"],
        "rail_monitor_cases": report["rail_monitor"]["case_count"],
        "passive_rc_cases": report["passive_rc"]["total_case_count"],
        "sensor_ratiometry_cases": report["sensor_ratiometry"]["case_count"],
        "resistor_noise_cases": report["resistor_johnson_noise"]["case_count"],
        "rail_limits_v": [
            report["rail_monitor"]["rail_budget"]["minimum_rail_v"],
            report["rail_monitor"]["rail_budget"]["maximum_rail_v"],
        ],
        "maximum_rail_monitor_error_fraction": (
            report["rail_monitor"]["divider_and_monitor"][
                "maximum_absolute_relative_estimation_error_fraction"
            ]
        ),
        "maximum_hall_field_error_mt": (
            report["rail_monitor"]["ratiometric_hall"][
                "maximum_absolute_field_estimation_error_mt"
            ]
        ),
        "report_path": str(args.report),
    }
    print(json.dumps(summary, indent=2, sort_keys=True, default=_json_default))
    if report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
