#!/usr/bin/env python3
"""Build a deterministic, hash-manifested ADS9324 AC crosstalk review ZIP."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_NAME = "midi-pickup-stage3-ads9324-ac-crosstalk-evidence"
PACKAGE_VERSION = "1.1.0"
PACKAGE_SOURCES = {
    "README.md": "README.md",
    "docs/synthetic-validation-roadmap.md": "docs/synthetic-validation-roadmap.md",
    "docs/stage3-ads9324-channel-mismatch-crosstalk.md": "docs/stage3-ads9324-channel-mismatch-crosstalk.md",
    "docs/stage3-ads9324-ac-crosstalk-measurement.md": "docs/stage3-ads9324-ac-crosstalk-measurement.md",
    "hardware/measurements/ads9324-ac-crosstalk-measurement.schema.json": "hardware/measurements/ads9324-ac-crosstalk-measurement.schema.json",
    "hardware/measurements/ads9324-ac-crosstalk-raw-capture.schema.json": "hardware/measurements/ads9324-ac-crosstalk-raw-capture.schema.json",
    "hardware/schematics/hall-afe-candidate.md": "hardware/schematics/hall-afe-candidate.md",
    "signal_processing/requirements.txt": "signal_processing/requirements.txt",
    "signal_processing/hall_afe_design.py": "signal_processing/hall_afe_design.py",
    "signal_processing/ads9324_channel_mismatch_crosstalk_study.py": "signal_processing/ads9324_channel_mismatch_crosstalk_study.py",
    "signal_processing/test_ads9324_channel_mismatch_crosstalk_study.py": "signal_processing/test_ads9324_channel_mismatch_crosstalk_study.py",
    "signal_processing/ads9324_ac_crosstalk_evidence.py": "signal_processing/ads9324_ac_crosstalk_evidence.py",
    "signal_processing/ads9324_ac_crosstalk_raw_capture.py": "signal_processing/ads9324_ac_crosstalk_raw_capture.py",
    "signal_processing/test_ads9324_ac_crosstalk_raw_capture.py": "signal_processing/test_ads9324_ac_crosstalk_raw_capture.py",
    "signal_processing/test_ads9324_ac_crosstalk_evidence.py": "signal_processing/test_ads9324_ac_crosstalk_evidence.py",
    "signal_processing/build_ads9324_ac_crosstalk_evidence_package.py": "signal_processing/build_ads9324_ac_crosstalk_evidence_package.py",
    "signal_processing/test_ads9324_ac_crosstalk_evidence_package.py": "signal_processing/test_ads9324_ac_crosstalk_evidence_package.py",
}
README_FIRST = """# ADS9324 AC crosstalk evidence review package

## Review order

1. Read docs/stage3-ads9324-ac-crosstalk-measurement.md.
2. Review the TI SBASB22 evidence boundary: -100 dB is specified at DC only.
3. Review the ADS9324EVM capture guidance and the project-normalized CSV format; native EVM CSV layout is not assumed.
4. Inspect both the version 1.0 precomputed-value schema and version 2.0 raw-sample schema.
5. Review the raw analyzer's DC+sine+cosine fit, baseline phasor subtraction, 3-sigma detection floor and 72 directed-pair coverage.
6. Confirm that raw-sample calculations do not establish fixture de-embedding or an AC acceptance threshold.
7. Inspect source-manifest.json for package membership, sizes, and SHA-256 digests.

## Validate locally

python -m pip install -r signal_processing/requirements.txt
python -m unittest discover --start-directory signal_processing --pattern 'test_ads9324_channel_mismatch_crosstalk_study.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_ads9324_ac_crosstalk_evidence.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_ads9324_ac_crosstalk_raw_capture.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_ads9324_ac_crosstalk_evidence_package.py' --verbose
python signal_processing/build_ads9324_ac_crosstalk_evidence_package.py --output artifacts/stage3-ads9324-ac-crosstalk-evidence-review-package.zip

## Evidence status

The package contains no physical crosstalk captures and no vendor AC isolation limit.
Its report/tooling status is an evidence intake path only. Synthetic test fixtures
exercise validation logic only and must not be used as measured evidence.
The roadmap item remains open until traceable real captures or a vendor AC
specification are supplied and reviewed. No acceptance threshold is inferred.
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
            raise ValueError("Package membership does not match reviewed source inventory")
        manifest = json.loads(archive.read("source-manifest.json"))
        if manifest.get("package") != PACKAGE_NAME or manifest.get("package_version") != PACKAGE_VERSION:
            raise ValueError("Unexpected package identity or version")
        entries = manifest.get("files")
        if not isinstance(entries, list):
            raise ValueError("Manifest files must be a list")
        payload_names = expected - {"source-manifest.json"}
        by_path = {entry.get("path"): entry for entry in entries if isinstance(entry, dict)}
        if set(by_path) != payload_names:
            raise ValueError("Manifest membership does not match archive payloads")
        for name in sorted(payload_names):
            data = archive.read(name)
            entry = by_path[name]
            if entry.get("size_bytes") != len(data):
                raise ValueError(f"Size mismatch for {name}")
            if entry.get("sha256") != _sha256(data):
                raise ValueError(f"SHA-256 mismatch for {name}")
        if manifest.get("evidence_status") != "intake_contract_only_no_measured_ac_evidence":
            raise ValueError("Manifest must preserve the AC evidence limitation")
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
        "evidence_status": "intake_contract_only_no_measured_ac_evidence",
        "numeric_acceptance_threshold_db": None,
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
        "evidence_status": verified["evidence_status"],
        "numeric_acceptance_threshold_db": verified["numeric_acceptance_threshold_db"],
    }
    report_path = output.with_name("ads9324-ac-crosstalk-evidence-package-report.json")
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report["report"] = str(report_path)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/stage3-ads9324-ac-crosstalk-evidence-review-package.zip"),
    )
    args = parser.parse_args()
    result = build_package(args.output)
    print(json.dumps(result, indent=2))
    if result["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
