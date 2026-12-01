#!/usr/bin/env python3
"""Build one self-contained Stage 1 electrical-interface review ZIP."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from hall_afe_design import assert_hall_afe_acceptance, run_hall_afe_study
from stage1_electrical_contract import (
    assert_stage1_contract,
    load_stage1_contract,
    validate_stage1_contract,
)

ROOT = Path(__file__).resolve().parents[1]

PACKAGE_SOURCES = {
    "README-FIRST.md": "docs/stage1-review-package-index.md",
    "docs/stage1-electrical-interface-contract.md": "docs/stage1-electrical-interface-contract.md",
    "docs/synthetic-validation-roadmap.md": "docs/synthetic-validation-roadmap.md",
    "docs/dsp-aligned-parts-audit.md": "docs/dsp-aligned-parts-audit.md",
    "hardware/schematics/synthetic-circuit-contract.md": "hardware/schematics/synthetic-circuit-contract.md",
    "hardware/schematics/hall-afe-candidate.md": "hardware/schematics/hall-afe-candidate.md",
    "interface/stage1-electrical-interface.json": "hardware/schematics/stage1-electrical-interface.json",
}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_package(output: Path) -> dict:
    """Validate current contract, then write the single review archive."""
    contract = load_stage1_contract()
    stage1_report = validate_stage1_contract(contract)
    assert_stage1_contract(stage1_report)

    hall_report = run_hall_afe_study()
    assert_hall_afe_acceptance(hall_report)

    validation = {
        "package_version": "1.0.0",
        "evidence_class": "logical_contract_invariants_and_synthetic_candidate_model",
        "status": "passed",
        "stage1_contract": stage1_report,
        "hall_afe_candidate": hall_report,
        "limitations": [
            "This package verifies logical contract consistency and current model calculations only.",
            "It is not schematic ERC, component-level SPICE, MCU throughput proof, physical measurement, bench validation, or hardware release.",
            "DRV5055A2/A3 selection, Hall output impedance, supply-current discrepancy, regulator selection and external protection remain open.",
            "The 96 kSPS ADC serial interface must be proven on the actual controller with timing margin."
        ],
    }

    files: dict[str, bytes] = {}
    source_hashes: list[dict] = []
    for archive_path, source_path in PACKAGE_SOURCES.items():
        path = ROOT / source_path
        if not path.is_file():
            raise FileNotFoundError(f"Required Stage 1 package source is missing: {source_path}")
        data = path.read_bytes()
        files[archive_path] = data
        source_hashes.append({
            "path": archive_path,
            "source_path": source_path,
            "size_bytes": len(data),
            "sha256": _sha256(data),
        })

    validation_bytes = (json.dumps(validation, indent=2, sort_keys=True) + "\n").encode("utf-8")
    files["validation/stage1-validation-report.json"] = validation_bytes
    source_hashes.append({
        "path": "validation/stage1-validation-report.json",
        "source_path": "generated from stage1_electrical_contract.py and hall_afe_design.py",
        "size_bytes": len(validation_bytes),
        "sha256": _sha256(validation_bytes),
    })

    manifest = {
        "package": "midi-pickup-stage1-electrical-interface-review",
        "package_version": "1.0.0",
        "repository": "https://github.com/mintymelinda/midi-pickup",
        "revision": os.environ.get("GITHUB_SHA", "working-tree"),
        "status": "candidate_logical_contract_not_hardware_release",
        "files": sorted(source_hashes, key=lambda item: item["path"]),
    }
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    files["source-manifest.json"] = manifest_bytes

    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for archive_path, data in sorted(files.items()):
            archive.writestr(archive_path, data)

    report_path = output.with_name("stage1-validation-report.json")
    report_path.write_bytes(validation_bytes)
    return {
        "status": "passed",
        "package": str(output),
        "size_bytes": output.stat().st_size,
        "file_count": len(files),
        "stage1_checks_passed": sum(stage1_report["checks"].values()),
        "stage1_checks_total": len(stage1_report["checks"]),
        "hall_afe_checks_passed": sum(hall_report["acceptance_checks"].values()),
        "hall_afe_checks_total": len(hall_report["acceptance_checks"]),
        "serial_wire_data_rate_bps": stage1_report["derived"]["serial_wire_data_rate_bps"],
        "four_lane_sclk_data_only_lower_bound_hz": stage1_report["derived"]["four_lane_sclk_data_only_lower_bound_hz"],
        "validation_report": str(report_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/stage1-electrical-interface-review-package.zip"),
    )
    args = parser.parse_args()
    result = build_package(args.output)
    print(json.dumps(result, indent=2))
    if result["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
