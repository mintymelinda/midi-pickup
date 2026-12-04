#!/usr/bin/env python3
"""Build a deterministic Stage 3 finite-point field linearity review ZIP."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_NAME = "midi-pickup-stage3-field-map-linearity-audit-review"
PACKAGE_VERSION = "1.0.0"
PACKAGE_SOURCES = {
    "README.md": "README.md",
    "docs/synthetic-validation-roadmap.md": "docs/synthetic-validation-roadmap.md",
    "docs/stage3-magnetic-field-map-contract.md": "docs/stage3-magnetic-field-map-contract.md",
    "docs/stage3-field-map-envelope-integration.md": "docs/stage3-field-map-envelope-integration.md",
    "docs/stage3-field-map-linearity-audit.md": "docs/stage3-field-map-linearity-audit.md",
    "hardware/magnetic-model/field-response-input.schema.json": "hardware/magnetic-model/field-response-input.schema.json",
    "hardware/magnetic-model/field-response-validation.schema.json": "hardware/magnetic-model/field-response-validation.schema.json",
    "signal_processing/magnetic_field_map_contract.py": "signal_processing/magnetic_field_map_contract.py",
    "signal_processing/test_magnetic_field_map_contract.py": "signal_processing/test_magnetic_field_map_contract.py",
    "signal_processing/magnetic_field_map_envelope.py": "signal_processing/magnetic_field_map_envelope.py",
    "signal_processing/test_magnetic_field_map_envelope.py": "signal_processing/test_magnetic_field_map_envelope.py",
    "signal_processing/magnetic_field_map_validation.py": "signal_processing/magnetic_field_map_validation.py",
    "signal_processing/test_magnetic_field_map_validation.py": "signal_processing/test_magnetic_field_map_validation.py",
    "signal_processing/build_magnetic_field_map_validation_package.py": "signal_processing/build_magnetic_field_map_validation_package.py",
    "signal_processing/test_magnetic_field_map_validation_package.py": "signal_processing/test_magnetic_field_map_validation_package.py",
}
README_FIRST = """# Stage 3 finite-point magnetic field linearity audit review package

This package audits sampled full-field observations against the 9x7 first-order field-response model.
It is a finite-point software audit; it is not a continuous-domain certificate and not a physical field dataset.

## Review order

1. Read docs/stage3-field-map-linearity-audit.md.
2. Review both JSON schemas and the existing contract validator.
3. Review the deterministic 99-point sampling plan and residual calculations.
4. Review the explicit non-promotion / no-continuous-certificate guard.
5. Inspect source-manifest.json for exact paths, sizes and SHA-256 digests.

## Validate locally

python -m unittest discover --start-directory signal_processing --pattern 'test_magnetic_field_map_contract.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_magnetic_field_map_envelope.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_magnetic_field_map_validation.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_magnetic_field_map_validation_package.py' --verbose
python signal_processing/build_magnetic_field_map_validation_package.py --output artifacts/stage3-field-map-linearity-review-package.zip
python signal_processing/magnetic_field_map_validation.py --field-map path/to/reviewed-field-map.json --plan-output artifacts/stage3-field-map-linearity/sample-plan.json

The plan scaffold contains null placeholders for evidence_class, provenance and every sensor_field_vector_t. Replace them with traceable source metadata and nine full-field vectors per planned state before running the audit.

## Evidence boundary

No magnet geometry, measured field vectors, displacement calibration, or FEA/measurement
dataset is included. Unit-test fixtures are synthetic only. Residuals are not evaluated
against invented thresholds. A finite sample grid never promotes a response model to
verified_with_error_bound and cannot certify a continuous seven-dimensional domain.
"""

def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_deterministic(archive: ZipFile, name: str, data: bytes) -> None:
    info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)


def verify_package(path: Path) -> dict:
    with ZipFile(path, "r") as archive:
        damaged = archive.testzip()
        if damaged is not None:
            raise ValueError(f"ZIP CRC failure in {damaged}")
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError("Package contains duplicate paths")
        expected = set(PACKAGE_SOURCES) | {"README-FIRST.md", "source-manifest.json"}
        if set(names) != expected:
            raise ValueError("Package membership does not match the reviewed source inventory")
        manifest = json.loads(archive.read("source-manifest.json"))
        if manifest.get("package") != PACKAGE_NAME or manifest.get("package_version") != PACKAGE_VERSION:
            raise ValueError("Unexpected package identity or version")
        entries = manifest.get("files")
        if not isinstance(entries, list):
            raise ValueError("Manifest files must be a list")
        by_path = {entry.get("path"): entry for entry in entries if isinstance(entry, dict)}
        payload_names = expected - {"source-manifest.json"}
        if set(by_path) != payload_names:
            raise ValueError("Manifest membership does not match archive payloads")
        for name in sorted(payload_names):
            data = archive.read(name)
            entry = by_path[name]
            if entry.get("size_bytes") != len(data):
                raise ValueError(f"Size mismatch for {name}")
            if entry.get("sha256") != _sha256(data):
                raise ValueError(f"SHA-256 mismatch for {name}")
        return manifest


def build_package(output: Path) -> dict:
    payloads = {"README-FIRST.md": README_FIRST.encode("utf-8")}
    for archive_path, source_path in PACKAGE_SOURCES.items():
        source = ROOT / source_path
        if not source.is_file():
            raise FileNotFoundError(f"Required package source missing: {source_path}")
        payloads[archive_path] = source.read_bytes()
    manifest = {
        "package": PACKAGE_NAME,
        "package_version": PACKAGE_VERSION,
        "repository": "https://github.com/mintymelinda/midi-pickup",
        "revision": os.environ.get("GITHUB_SHA", "working-tree"),
        "status": "finite_point_audit_only_no_continuous_domain_certificate",
        "files": [
            {
                "path": name,
                "source_path": PACKAGE_SOURCES.get(name, "generated review instructions"),
                "size_bytes": len(data),
                "sha256": _sha256(data),
            }
            for name, data in sorted(payloads.items())
        ],
    }
    payloads["source-manifest.json"] = (
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in sorted(payloads.items()):
            _write_deterministic(archive, name, data)
    verified = verify_package(output)
    report = {
        "status": "passed",
        "package": str(output),
        "package_sha256": _sha256(output.read_bytes()),
        "size_bytes": output.stat().st_size,
        "file_count": len(payloads),
        "revision": verified["revision"],
        "evidence_status": verified["status"],
    }
    report_path = output.with_name("field-map-linearity-package-report.json")
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    report["report"] = str(report_path)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/stage3-field-map-linearity-review-package.zip"),
    )
    args = parser.parse_args()
    result = build_package(args.output)
    print(json.dumps(result, indent=2))
    if result["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
