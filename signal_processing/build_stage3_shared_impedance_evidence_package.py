#!/usr/bin/env python3
"""Build a deterministic review package for shared-rail impedance evidence intake."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_NAME = "midi-pickup-stage3-shared-rail-impedance-evidence"
PACKAGE_VERSION = "1.1.0"
OPEN_ROADMAP_ROW = (
    "- [ ] Extend the mismatch budget with verified PCB shared-supply/ground impedance "
    "only after a schematic-level network is defined."
)
PACKAGE_SOURCES = {
    "README.md": "README.md",
    "docs/synthetic-validation-roadmap.md": "docs/synthetic-validation-roadmap.md",
    "docs/stage3-shared-supply-return-network.md": "docs/stage3-shared-supply-return-network.md",
    "docs/stage3-shared-rail-impedance-evidence.md": "docs/stage3-shared-rail-impedance-evidence.md",
    "hardware/measurements/shared-rail-impedance-evidence.schema.json": "hardware/measurements/shared-rail-impedance-evidence.schema.json",
    "hardware/measurements/shared-rail-impedance-evidence-template.json": "hardware/measurements/shared-rail-impedance-evidence-template.json",
    "signal_processing/requirements.txt": "signal_processing/requirements.txt",
    "signal_processing/stage3_shared_rail_return.py": "signal_processing/stage3_shared_rail_return.py",
    "signal_processing/test_stage3_shared_rail_return.py": "signal_processing/test_stage3_shared_rail_return.py",
    "signal_processing/stage3_shared_impedance_evidence.py": "signal_processing/stage3_shared_impedance_evidence.py",
    "signal_processing/stage3_shared_impedance_channel_mismatch.py": "signal_processing/stage3_shared_impedance_channel_mismatch.py",
    "signal_processing/ads9324_channel_mismatch_profiles.py": "signal_processing/ads9324_channel_mismatch_profiles.py",
    "signal_processing/test_ads9324_channel_mismatch_profiles.py": "signal_processing/test_ads9324_channel_mismatch_profiles.py",
    "signal_processing/test_stage3_shared_impedance_channel_mismatch.py": "signal_processing/test_stage3_shared_impedance_channel_mismatch.py",
    "signal_processing/test_stage3_shared_impedance_evidence.py": "signal_processing/test_stage3_shared_impedance_evidence.py",
    "signal_processing/test_handoff_documentation.py": "signal_processing/test_handoff_documentation.py",
}

README_FIRST = """# Stage 3 shared supply/return impedance evidence intake

## Review order

1. Read docs/stage3-shared-rail-impedance-evidence.md.
2. Read docs/stage3-shared-supply-return-network.md for the established schematic-level DC boundary.
3. Review the 18-port node-to-ADC_AGND convention and the VCC/GND load-current sign mapping.
4. Review the measured/extracted-only schema and the deliberately invalid not_supplied template.
5. Review reciprocity/passivity checks and the 9x9 transfer-impedance propagation.
6. Review the frequency-dependent per-victim AFE mismatch propagation, diagonal self effects, off-diagonal shared-rail effects and explicit direct-signal-crosstalk exclusion.
7. Confirm that no physical/extracted impedance data, PCB layout or acceptance threshold is claimed.
8. Inspect source-manifest.json for package membership, sizes and SHA-256 digests.

## Validate locally

python -m pip install -r signal_processing/requirements.txt
python -m unittest discover --start-directory signal_processing --pattern 'test_stage3_shared_impedance_evidence.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_ads9324_channel_mismatch_profiles.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_stage3_shared_impedance_channel_mismatch.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_stage3_shared_rail_return.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_stage3_shared_rail_return_package.py' --verbose
python -m unittest discover --start-directory signal_processing --pattern 'test_stage3_shared_impedance_evidence_package.py' --verbose
python signal_processing/build_stage3_shared_impedance_evidence_package.py --output artifacts/stage3-shared-rail-impedance-evidence-review.zip

## Evidence status

There is no active PCB layout, no measured 18-port impedance matrix and no validated EM extraction in this repository revision. Unit-test matrices are numerical fixtures only and the public analyzer rejects synthetic evidence classes. The report contract keeps independent review and the shared-impedance roadmap gate open.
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
        if len(by_path) != len(entries) or set(by_path) != payload_names:
            raise ValueError("Manifest membership does not match archive payloads")
        for name in sorted(payload_names):
            data = archive.read(name)
            entry = by_path[name]
            if entry.get("size_bytes") != len(data):
                raise ValueError(f"Size mismatch for {name}")
            if entry.get("sha256") != _sha256(data):
                raise ValueError(f"SHA-256 mismatch for {name}")
        if manifest.get("evidence_status") != "intake_contract_only_no_physical_pcb_impedance":
            raise ValueError("Manifest must preserve the physical-evidence limitation")
        if manifest.get("physical_pcb_impedance_claimed") is not False:
            raise ValueError("Manifest must not claim verified physical PCB impedance")
        if manifest.get("roadmap_shared_impedance_status") != "unchecked":
            raise ValueError("Manifest must keep the shared-impedance roadmap row open")
        return manifest


def build_package(output: Path) -> dict:
    payloads = {"README-FIRST.md": README_FIRST.encode("utf-8")}
    for archive_path, source_path in PACKAGE_SOURCES.items():
        source = ROOT / source_path
        if not source.is_file():
            raise FileNotFoundError(f"Required package source missing: {source_path}")
        payloads[archive_path] = source.read_bytes()

    roadmap = payloads["docs/synthetic-validation-roadmap.md"].decode("utf-8")
    if roadmap.count(OPEN_ROADMAP_ROW) != 1:
        raise ValueError("The shared-impedance checklist row is missing or changed")
    template = json.loads(
        payloads["hardware/measurements/shared-rail-impedance-evidence-template.json"]
    )
    if template.get("evidence_class") != "not_supplied":
        raise ValueError("Evidence template must remain explicitly not_supplied")

    manifest = {
        "package": PACKAGE_NAME,
        "package_version": PACKAGE_VERSION,
        "repository": "https://github.com/mintymelinda/midi-pickup",
        "revision": os.environ.get("GITHUB_SHA", "working-tree"),
        "evidence_status": "intake_contract_only_no_physical_pcb_impedance",
        "physical_pcb_impedance_claimed": False,
        "roadmap_shared_impedance_status": "unchecked",
        "analysis_status": "evidence_schema_with_frequency_dependent_modelled_AFE_mismatch_propagation",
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
        "physical_pcb_impedance_claimed": verified["physical_pcb_impedance_claimed"],
        "roadmap_shared_impedance_status": verified["roadmap_shared_impedance_status"],
    }
    report_path = output.with_name("stage3-shared-rail-impedance-evidence-package-report.json")
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report["report"] = str(report_path)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/stage3-shared-rail-impedance-evidence-review.zip"),
    )
    args = parser.parse_args()
    result = build_package(args.output)
    print(json.dumps(result, indent=2))
    if result["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
