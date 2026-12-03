#!/usr/bin/env python3
"""Generate the Stage 3 ADS9324 and Hall/magnet temperature report."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from temperature_calibration_model import build_end_to_end_temperature_report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report",
        type=Path,
        default=Path(
            "artifacts/stage3-temperature-calibration/"
            "temperature-calibration-report.json"
        ),
    )
    parser.add_argument("--sample-rate", type=int, default=96_000)
    args = parser.parse_args()

    report = build_end_to_end_temperature_report(
        sample_rate_hz=args.sample_rate
    )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "case_count": report["case_count"],
                "calibration_policy_summary": report[
                    "calibration_policy_summary"
                ],
                "acceptance_checks": report["acceptance_checks"],
                "report_path": str(args.report),
            },
            indent=2,
            sort_keys=True,
        )
    )
    if report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
