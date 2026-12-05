#!/usr/bin/env python3
"""Build a deterministic Stage 3 Hessian-envelope review ZIP."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_NAME = "midi-pickup-stage3-field-response-hessian-envelope"
PACKAGE_VERSION = "1.0.0"
PACKAGE_SOURCES = {
    "README.md": "README.md",
    "docs/synthetic-validation-roadmap.md": "docs/synthetic-validation-roadmap.md",
    "docs/stage3-magnetic-field-map-contract.md": "docs/stage3-magnetic-field-map-contract.md",
    "docs/stage3-field-map-linearity-audit.md": "docs/stage3-field-map-linearity-audit.md",
    "docs/stage3-field-response-hessian-envelope.md": "docs/stage3-field-response-hessian-envelope.md",
    "hardware/magnetic-model/field-response-input.schema.json": "hardware/magnetic-model/field-response-input.schema.json",
    "hardware/magnetic-model/field-response-validation.schema.json": "hardware/magnetic-model/field-response-validation.schema.json",
    "hardware/magnetic-model/field-response-hessian-bound.schema.json": "hardware/magnetic-model/field-response-hessian-bound.schema.json",
    "signal_processing/magnetic_field_map_contract.py": "signal_processing/magnetic_field_map_contract.py",
    "signal_processing/test_magnetic_field_map_contract.py": "signal_processing/test_magnetic_field_map_contract.py",
    "signal_processing/magnetic_field_map_validation.py": "signal_processing/magnetic_field_map_validation.py",
    "signal_processing/test_magnetic_field_map_validation.py": "signal_processing/test_magnetic_field_map_validation.py",
    "signal_processing/field_response_hessian_envelope.py": "signal_processing/field_response_hessian_envelope.py",
    "signal_processing/test_field_response_hessian_envelope.py": "signal_processing/test_field_response_hessian_envelope.py",
    "signal_processing/build_field_response_hessian_envelope_package.py": "signal_processing/build_field_response_hessian_envelope_package.py",
    "signal_processing/test_field_response_hessian_envelope_package.py": "signal_processing/test_field_response_hessian_envelope_package.py",
}
README_FIRST = """# Stage 3 whole-domain Hessian remainder-envelope review package

This is a conditional calculation from supplied Hessian suprema. The program
does not prove that the source suprema are true or that they cover the entire
displacement box. It never promotes the magnetic field-map contract.

## Review order

1. Read docs/stage3-field-response-hessian-envelope.md.
2. Review the field-map and Hessian-bound schemas.
3. Review the Taylor-remainder equation and all 49 ordered Hessian terms.
4. Review exact dataset/domain hash binding and FEA/analytical provenance checks.
5. Confirm outward-rounded binary64 operations preserve an upper envelope.
6. Inspect source-manifest.json for exact paths, sizes and SHA-256 digests.

## Validate locally

python -m unittest discover --start-directory signal_processing --pattern 'test_magnetic_field_map_validation.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_field_response_hessian_envelope.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_field_response_hessian_envelope_package.py' --verbose
python signal_processing/build_field_response_hessian_envelope_package.py --output artifacts/stage3-field-response-hessian-envelope-review-package.zip

## Evidence boundary

The output is always calculated_from_declared_hessian_suprema_not_independently_verified.
No relative error fraction is calculated without a traceable minimum-string field bound.
No response_model.validation_status or validation_error_fraction is promoted or mutated.
No FEA or physical field data are included. Unit-test fixtures are synthetic only.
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
        "status": "conditional_hessian_remainder_from_unverified_suprema",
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
    report_path = output.with_name("field-response-hessian-envelope-package-report.json")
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
        default=Path("artifacts/stage3-field-response-hessian-envelope-review-package.zip"),
    )
    args = parser.parse_args()
    result = build_package(args.output)
    print(json.dumps(result, indent=2))
    if result["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
