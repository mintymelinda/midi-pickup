#!/usr/bin/env python3
"""Build and verify one deterministic Stage 3 magnetic field-map contract ZIP."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_NAME = "midi-pickup-stage3-magnetic-field-map-contract-review"
PACKAGE_VERSION = "1.0.0"

PACKAGE_SOURCES = {
    "README.md": "README.md",
    "docs/synthetic-validation-roadmap.md": "docs/synthetic-validation-roadmap.md",
    "docs/stage3-magnetic-field-map-contract.md": "docs/stage3-magnetic-field-map-contract.md",
    "docs/stage3-ads9324-static-dynamic-field-envelope.md": "docs/stage3-ads9324-static-dynamic-field-envelope.md",
    "docs/stage3-noise-budget.md": "docs/stage3-noise-budget.md",
    "hardware/magnetic-model/field-response-input.schema.json": "hardware/magnetic-model/field-response-input.schema.json",
    "signal_processing/magnetic_field_map_contract.py": "signal_processing/magnetic_field_map_contract.py",
    "signal_processing/test_magnetic_field_map_contract.py": "signal_processing/test_magnetic_field_map_contract.py",
    "signal_processing/build_magnetic_field_map_contract_package.py": "signal_processing/build_magnetic_field_map_contract_package.py",
    "signal_processing/test_magnetic_field_map_contract_package.py": "signal_processing/test_magnetic_field_map_contract_package.py",
    "signal_processing/ads9324_static_dynamic_field_envelope_study.py": "signal_processing/ads9324_static_dynamic_field_envelope_study.py",
    "signal_processing/stage3_noise_budget_study.py": "signal_processing/stage3_noise_budget_study.py",
}

README_FIRST = """# Stage 3 magnetic field-map contract review package

This package defines the input contract for future measured or FEA-derived field data
for a nine-sensor / seven-string Hall pickup. It is a data interchange and provenance
contract, not a magnetic field solver or physical calibration result.

## Review order

1. Read `docs/stage3-magnetic-field-map-contract.md`.
2. Review `hardware/magnetic-model/field-response-input.schema.json`.
3. Review `signal_processing/magnetic_field_map_contract.py` and its tests.
4. Compare the current Gaussian stress proxy and unresolved field assumptions in the
   included field-envelope and Stage 3 noise-budget guides.
5. Inspect `source-manifest.json` for source paths, byte counts and SHA-256 digests.

## Validate locally

From a repository checkout, run:

```sh
python -m unittest discover --start-directory signal_processing --pattern 'test_magnetic_field_map_contract.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_magnetic_field_map_contract_package.py' --verbose
python signal_processing/build_magnetic_field_map_contract_package.py --output artifacts/stage3-magnetic-field-map-contract-review-package.zip
```

## Evidence boundary

No magnet dimensions, sensor coordinates, static field vectors, displacement calibration
or FEA/measurement data are included. Test fixtures are synthetic and test-only. A
structurally valid data file does not establish the accuracy of its local derivative or
multi-string superposition. The Gaussian overlap matrix remains a stress proxy until
traceable measured/FEA evidence is supplied and reviewed. This package does not authorize
a sensor/ADC selection, PCB design or physical implementation.
"""

def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _zip_write_deterministic(archive: ZipFile, archive_path: str, data: bytes) -> None:
    info = ZipInfo(archive_path, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)


def verify_package(package_path: Path) -> dict:
    """Verify ZIP integrity, exact membership, file sizes and SHA-256 manifest."""
    with ZipFile(package_path, "r") as archive:
        damaged = archive.testzip()
        if damaged is not None:
            raise ValueError(f"ZIP CRC failure in {damaged}")
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError("Package contains duplicate archive paths")
        expected_names = set(PACKAGE_SOURCES) | {"README-FIRST.md", "source-manifest.json"}
        if set(names) != expected_names:
            missing = sorted(expected_names - set(names))
            extra = sorted(set(names) - expected_names)
            raise ValueError(f"Package membership mismatch; missing={missing}, extra={extra}")
        manifest = json.loads(archive.read("source-manifest.json"))
        if manifest.get("package") != PACKAGE_NAME:
            raise ValueError("Unexpected package identity")
        if manifest.get("package_version") != PACKAGE_VERSION:
            raise ValueError("Unsupported package version")
        entries = manifest.get("files")
        if not isinstance(entries, list):
            raise ValueError("Manifest files must be a list")
        by_path = {entry.get("path"): entry for entry in entries if isinstance(entry, dict)}
        expected_payloads = expected_names - {"source-manifest.json"}
        if set(by_path) != expected_payloads:
            raise ValueError("Manifest paths do not match archive payload paths")
        for archive_path in sorted(expected_payloads):
            data = archive.read(archive_path)
            entry = by_path[archive_path]
            if entry.get("size_bytes") != len(data):
                raise ValueError(f"Size mismatch for {archive_path}")
            if entry.get("sha256") != _sha256(data):
                raise ValueError(f"SHA-256 mismatch for {archive_path}")
        return manifest


def build_package(output: Path) -> dict:
    """Create a reproducible archive with a source manifest, then verify it."""
    payloads: dict[str, bytes] = {"README-FIRST.md": README_FIRST.encode("utf-8")}
    for archive_path, source_path in PACKAGE_SOURCES.items():
        source = ROOT / source_path
        if not source.is_file():
            raise FileNotFoundError(f"Required review-package source is missing: {source_path}")
        payloads[archive_path] = source.read_bytes()
    revision = os.environ.get("GITHUB_SHA", "working-tree")
    entries = [
        {
            "path": archive_path,
            "source_path": PACKAGE_SOURCES.get(archive_path, "generated review instructions"),
            "size_bytes": len(data),
            "sha256": _sha256(data),
        }
        for archive_path, data in sorted(payloads.items())
    ]
    manifest = {
        "package": PACKAGE_NAME,
        "package_version": PACKAGE_VERSION,
        "repository": "https://github.com/mintymelinda/midi-pickup",
        "revision": revision,
        "status": "review_contract_only_no_physical_field_dataset",
        "files": entries,
    }
    payloads["source-manifest.json"] = (
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for archive_path, data in sorted(payloads.items()):
            _zip_write_deterministic(archive, archive_path, data)
    verified_manifest = verify_package(output)
    package_bytes = output.read_bytes()
    report = {
        "status": "passed",
        "package": str(output),
        "package_sha256": _sha256(package_bytes),
        "size_bytes": len(package_bytes),
        "file_count": len(payloads),
        "revision": verified_manifest["revision"],
        "evidence_status": verified_manifest["status"],
    }
    report_path = output.with_name("magnetic-field-map-contract-package-report.json")
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report["report"] = str(report_path)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/stage3-magnetic-field-map-contract-review-package.zip"),
    )
    args = parser.parse_args()
    result = build_package(args.output)
    print(json.dumps(result, indent=2))
    if result["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
