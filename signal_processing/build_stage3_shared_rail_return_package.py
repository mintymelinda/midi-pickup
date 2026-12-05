"""Build a deterministic review package for the schematic shared-rail study."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from stage3_shared_rail_return import SharedRailNetwork, render_spice_netlist

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_NAME = "stage3-shared-supply-return-network-review"
PACKAGE_VERSION = "1.0"
PACKAGE_SOURCES = {
    "README.md": "README.md",
    "docs/synthetic-validation-roadmap.md": "docs/synthetic-validation-roadmap.md",
    "docs/stage3-shared-supply-return-network.md": "docs/stage3-shared-supply-return-network.md",
    "docs/stage3-drv5055-supply-current.md": "docs/stage3-drv5055-supply-current.md",
    "hardware/schematics/hall-afe-candidate.md": "hardware/schematics/hall-afe-candidate.md",
    "hardware/spice/hall_afe_nine_channel.cir": "hardware/spice/hall_afe_nine_channel.cir",
    "signal_processing/drv5055_supply_current_study.py": "signal_processing/drv5055_supply_current_study.py",
    "signal_processing/stage3_shared_rail_return.py": "signal_processing/stage3_shared_rail_return.py",
    "signal_processing/test_stage3_shared_rail_return.py": "signal_processing/test_stage3_shared_rail_return.py",
    "signal_processing/test_handoff_documentation.py": "signal_processing/test_handoff_documentation.py",
}

README_FIRST = """# Stage 3 shared Hall supply/return network review

This package defines a schematic-level DC resistive network for the nine
Hall sensor supply branches and their shared return. It includes the analytical
model, ngspice reference implementation, tests, current-source provenance,
and current project roadmap.

Important boundaries:

- Shared and branch resistances are explicit inputs, not guessed PCB values.
- The default netlist is an ideal-reference case; zero ohms is rendered as a
  1 pΩ numerical short for ngspice only.
- TI Table 5-5 typical/maximum currents and the Figure 5-13 approximate typical
  graph reading remain separate scenarios.
- No physical PCB impedance, dynamic supply response, or hardware acceptance
  result is claimed.
- The roadmap's shared-impedance item remains unchecked.

Start with docs/stage3-shared-supply-return-network.md.

After installing ngspice and the repository's Python requirements, run:

```sh
python signal_processing/stage3_shared_rail_return.py --output-dir artifacts/stage3-shared-rail-return
python signal_processing/build_stage3_shared_rail_return_package.py --output artifacts/stage3-shared-supply-return-network-review-package.zip
```
"""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_deterministic(archive: ZipFile, name: str, data: bytes) -> None:
    info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = ZIP_DEFLATED
    info.external_attr = 0o100644 << 16
    archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)


def verify_package(path: Path) -> dict:
    with ZipFile(path, "r") as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError("Archive contains duplicate member names")
        if "source-manifest.json" not in names:
            raise ValueError("Archive is missing source-manifest.json")
        manifest = json.loads(archive.read("source-manifest.json"))
        payload_names = set(names) - {"source-manifest.json"}
        entries = manifest.get("files")
        if not isinstance(entries, list):
            raise ValueError("Manifest files entry must be a list")
        by_path = {entry.get("path"): entry for entry in entries}
        if len(by_path) != len(entries) or set(by_path) != payload_names:
            raise ValueError("Manifest membership does not match archive payloads")
        for name in sorted(payload_names):
            data = archive.read(name)
            entry = by_path[name]
            if entry.get("size_bytes") != len(data):
                raise ValueError(f"Size mismatch for {name}")
            if entry.get("sha256") != _sha256(data):
                raise ValueError(f"SHA-256 mismatch for {name}")
        if manifest.get("physical_pcb_impedance_claimed") is not False:
            raise ValueError("Manifest must not claim physical PCB impedance")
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
    reference_netlist = render_spice_netlist(SharedRailNetwork())
    payloads["reference-netlist/shared-rail-return-reference.cir"] = reference_netlist.encode("utf-8")

    roadmap = payloads["docs/synthetic-validation-roadmap.md"].decode("utf-8")
    open_item = "- [ ] Extend the mismatch budget with verified PCB shared-supply/ground impedance only after a schematic-level network is defined."
    if open_item not in roadmap:
        raise ValueError("The shared-impedance checklist row is missing or has changed unexpectedly")

    manifest = {
        "package": PACKAGE_NAME,
        "package_version": PACKAGE_VERSION,
        "repository": "https://github.com/mintymelinda/midi-pickup",
        "revision": os.environ.get("GITHUB_SHA", "working-tree"),
        "physical_pcb_impedance_claimed": False,
        "roadmap_shared_impedance_status": "unchecked",
        "network_status": "schematic_dc_topology_defined_no_physical_impedance",
        "files": [
            {
                "path": name,
                "source_path": PACKAGE_SOURCES.get(name, "generated from model defaults"),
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
        "network_status": verified["network_status"],
        "physical_pcb_impedance_claimed": verified["physical_pcb_impedance_claimed"],
        "roadmap_shared_impedance_status": verified["roadmap_shared_impedance_status"],
    }
    report_path = output.with_name("stage3-shared-supply-return-package-report.json")
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report["report"] = str(report_path)
    return report


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/stage3-shared-supply-return-review-package.zip"),
    )
    args = parser.parse_args()
    result = build_package(args.output)
    print(json.dumps(result, indent=2))
    if result["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
