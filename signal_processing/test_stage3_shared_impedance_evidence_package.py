from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from build_stage3_shared_impedance_evidence_package import (
    PACKAGE_NAME,
    PACKAGE_SOURCES,
    build_package,
    verify_package,
)


class SharedImpedanceEvidencePackageTests(unittest.TestCase):
    def test_package_membership_and_manifest_are_verified(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "review.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "test-revision"}):
                result = build_package(output)
            manifest = verify_package(output)
            self.assertEqual(result["status"], "passed")
            self.assertEqual(manifest["package"], PACKAGE_NAME)
            self.assertEqual(manifest["package_version"], "1.1.0")
            self.assertIn("signal_processing/stage3_shared_impedance_channel_mismatch.py", PACKAGE_SOURCES)
            self.assertIn("signal_processing/test_stage3_shared_impedance_channel_mismatch.py", PACKAGE_SOURCES)
            self.assertIn("signal_processing/ads9324_channel_mismatch_profiles.py", PACKAGE_SOURCES)
            self.assertIn("signal_processing/test_ads9324_channel_mismatch_profiles.py", PACKAGE_SOURCES)
            self.assertEqual(manifest["revision"], "test-revision")
            self.assertEqual(
                {entry["path"] for entry in manifest["files"]},
                set(PACKAGE_SOURCES) | {"README-FIRST.md"},
            )
            self.assertEqual(result["file_count"], len(PACKAGE_SOURCES) + 2)
            self.assertFalse(manifest["physical_pcb_impedance_claimed"])
            self.assertEqual(manifest["roadmap_shared_impedance_status"], "unchecked")
            self.assertEqual(
                manifest["evidence_status"],
                "intake_contract_only_no_physical_pcb_impedance",
            )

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

    def test_review_package_keeps_real_measurement_and_roadmap_gates_open(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "review.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "test-revision"}):
                build_package(output)
            with ZipFile(output, "r") as archive:
                roadmap = archive.read("docs/synthetic-validation-roadmap.md").decode("utf-8")
                guide = archive.read("docs/stage3-shared-rail-impedance-evidence.md").decode("utf-8")
                mismatch_source = archive.read("signal_processing/stage3_shared_impedance_channel_mismatch.py").decode("utf-8")
                profile_source = archive.read("signal_processing/ads9324_channel_mismatch_profiles.py").decode("utf-8")
                profile_test_source = archive.read("signal_processing/test_ads9324_channel_mismatch_profiles.py").decode("utf-8")
                template = json.loads(
                    archive.read(
                        "hardware/measurements/shared-rail-impedance-evidence-template.json"
                    )
                )
                names = set(archive.namelist())
            self.assertIn(
                "- [ ] Extend the mismatch budget with verified PCB shared-supply/ground impedance only after a schematic-level network is defined.",
                roadmap,
            )
            self.assertIn("No active PCB layout", guide)
            self.assertIn("Frequency-dependent per-channel mismatch propagation", guide)
            self.assertIn("direct_signal_crosstalk_included", mismatch_source)
            self.assertIn("def channel_mismatch_profiles", profile_source)
            self.assertIn("channel_mismatch_profiles", profile_test_source)
            self.assertEqual(template["evidence_class"], "not_supplied")
            self.assertNotIn(
                "hardware/measurements/measured-shared-rail-impedance.json",
                names,
            )

    def test_manifest_cannot_be_changed_to_claim_physical_impedance(self):
        with tempfile.TemporaryDirectory() as temporary:
            original = Path(temporary) / "original.zip"
            damaged = Path(temporary) / "damaged.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "test-revision"}):
                build_package(original)
            with ZipFile(original, "r") as source, ZipFile(damaged, "w", compression=ZIP_DEFLATED) as target:
                for name in source.namelist():
                    data = source.read(name)
                    if name == "source-manifest.json":
                        manifest = json.loads(data)
                        manifest["physical_pcb_impedance_claimed"] = True
                        data = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
                    target.writestr(name, data)
            with self.assertRaisesRegex(ValueError, "must not claim verified physical PCB impedance"):
                verify_package(damaged)


if __name__ == "__main__":
    unittest.main()
