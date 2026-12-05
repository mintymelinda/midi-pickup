from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from build_stage3_shared_rail_return_package import (
    PACKAGE_NAME,
    PACKAGE_SOURCES,
    build_package,
    verify_package,
)


class SharedRailReturnPackageTests(unittest.TestCase):
    def test_package_membership_and_manifest_are_verified(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "review.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "test-revision"}):
                result = build_package(output)
            manifest = verify_package(output)
            self.assertEqual(result["status"], "passed")
            self.assertEqual(manifest["package"], PACKAGE_NAME)
            self.assertEqual(manifest["revision"], "test-revision")
            self.assertEqual(
                {entry["path"] for entry in manifest["files"]},
                set(PACKAGE_SOURCES)
                | {"README-FIRST.md", "reference-netlist/shared-rail-return-reference.cir"},
            )
            self.assertFalse(manifest["physical_pcb_impedance_claimed"])
            self.assertEqual(manifest["roadmap_shared_impedance_status"], "unchecked")
            self.assertEqual(result["file_count"], len(PACKAGE_SOURCES) + 3)

    def test_rebuild_is_byte_identical_for_the_same_revision(self):
        with tempfile.TemporaryDirectory() as temporary:
            first = Path(temporary) / "first.zip"
            second = Path(temporary) / "second.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "stable-revision"}):
                build_package(first)
                build_package(second)
            self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_manifest_detects_payload_tampering(self):
        with tempfile.TemporaryDirectory() as temporary:
            original = Path(temporary) / "original.zip"
            damaged = Path(temporary) / "damaged.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "test-revision"}):
                build_package(original)
            with (
                ZipFile(original, "r") as source,
                ZipFile(damaged, "w", compression=ZIP_DEFLATED) as target,
            ):
                for name in source.namelist():
                    data = source.read(name)
                    if name == "README-FIRST.md":
                        data = bytes([data[0] ^ 1]) + data[1:]
                    target.writestr(name, data)
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                verify_package(damaged)

    def test_package_preserves_open_roadmap_row_and_physical_evidence_boundary(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "review.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "test-revision"}):
                build_package(output)
            with ZipFile(output, "r") as archive:
                roadmap = archive.read("docs/synthetic-validation-roadmap.md").decode("utf-8")
                guide = archive.read("docs/stage3-shared-supply-return-network.md").decode("utf-8")
                reference = archive.read("reference-netlist/shared-rail-return-reference.cir").decode("utf-8")
            self.assertIn(
                "- [ ] Extend the mismatch budget with verified PCB shared-supply/ground impedance only after a schematic-level network is defined.",
                roadmap,
            )
            self.assertIn("No physical shared-supply or ground-return impedance has been measured or extracted", guide)
            self.assertIn("1e-12", reference)
            self.assertIn("I_SENSOR9", reference)


if __name__ == "__main__":
    unittest.main()
