#!/usr/bin/env python3
"""Generate the deterministic Stage 2 plant and Hall-observation report."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from stage2_model import run_stage2_study


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("artifacts/stage2-plant-observation-study.json"),
    )
    args = parser.parse_args()
    report = run_stage2_study()
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "sensor_variants": [item["variant"] for item in report["sensor_variants"]],
        "field_sweep_cases": len(report["field_envelope_sweep"]),
        "spatial_sweep_cases": len(report["spatial_response_proxy_sweep"]),
        "sample_rate_hz": report["sample_rate_hz"],
        "report": str(args.report),
    }, indent=2))


if __name__ == "__main__":
    main()
