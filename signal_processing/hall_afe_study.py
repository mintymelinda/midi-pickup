#!/usr/bin/env python3
"""Generate a deterministic Hall AFE / ADS9324 candidate design report."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from hall_afe_design import assert_hall_afe_acceptance, run_hall_afe_study


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("artifacts/hall-afe-design-study.json"),
    )
    args = parser.parse_args()

    report = run_hall_afe_study()
    assert_hall_afe_acceptance(report)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "design_status": report["design_status"],
        "sample_rate_hz": report["sampling_and_transport"]["sample_rate_hz"],
        "sensor_output_bounds_v": [
            report["dc_and_headroom"]["sensor_output_min_v"],
            report["dc_and_headroom"]["sensor_output_max_v"],
        ],
        "passband_loss_8khz_worst_db": report["passive_filter"]["tolerance_sweep"]["passband_loss_8khz_worst_db"],
        "nyquist_attenuation_worst_db": report["passive_filter"]["tolerance_sweep"]["nyquist_attenuation_worst_db"],
        "report": str(args.report),
    }, indent=2))


if __name__ == "__main__":
    main()
