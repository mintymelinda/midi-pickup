from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from build_ads9324_ac_crosstalk_evidence_package import (
    PACKAGE_NAME,
    PACKAGE_SOURCES,
    build_package,
    verify_package,
)


class Ads9324AcCrosstalkEvidencePackageTests(unittest.TestCase):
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
                set(PACKAGE_SOURCES) | {"README-FIRST.md"},
            )
            self.assertEqual(result["file_count"], len(PACKAGE_SOURCES) + 2)
            self.assertEqual(
                manifest["evidence_status"],
                "intake_contract_only_no_measured_ac_evidence",
            )
            self.assertIsNone(manifest["numeric_acceptance_threshold_db"])

    def test_rebuild_is_byte_identical_for_same_revision(self):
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

    def test_measurement_schema_is_valid_json_and_requires_real_measured_evidence(self):
        from build_ads9324_ac_crosstalk_evidence_package import ROOT
        schema = json.loads(
            (ROOT / "hardware/measurements/ads9324-ac-crosstalk-measurement.schema.json")
            .read_text(encoding="utf-8")
        )
        self.assertEqual(schema["properties"]["evidence_class"]["const"], "measured")
        run_required = schema["properties"]["frequency_runs"]["items"]["required"]
        self.assertIn("baseline_capture_path", run_required)
        self.assertIn("baseline_capture_sha256", run_required)
        self.assertIn("baseline_capture_sample_count", run_required)
        self.assertIn("baseline_analysis_window_cycles", run_required)
        self.assertNotIn("numeric_acceptance_threshold_db", schema["properties"])

        raw_schema = json.loads(
            (ROOT / "hardware/measurements/ads9324-ac-crosstalk-raw-capture.schema.json")
            .read_text(encoding="utf-8")
        )
        self.assertEqual(raw_schema["properties"]["schema_version"]["const"], "2.0")
        self.assertEqual(raw_schema["properties"]["evidence_class"]["const"], "measured")
        raw_required = raw_schema["properties"]["frequency_runs"]["items"]["required"]
        self.assertIn("capture_path", raw_required)
        self.assertIn("capture_sha256", raw_required)
        self.assertNotIn("aggressor_fundamental_rms_v", raw_required)
        raw_configuration = raw_schema["properties"]["configuration"]["properties"]
        self.assertEqual(
            raw_configuration["raw_capture_format"]["const"],
            "midi-pickup-nine-channel-csv-v1",
        )
        self.assertIn("capture_sample_rate_hz", raw_configuration)
        self.assertIn("native_capture_format", raw_configuration)
        self.assertIn("normalization_tool", raw_configuration)
        self.assertIn("normalization_tool_version", raw_configuration)
        self.assertIn("normalization_description", raw_configuration)
        self.assertIn("native_baseline_capture_sha256", raw_required)
        self.assertIn("native_capture_sha256", raw_required)

    def test_package_includes_raw_capture_schema_analyzer_and_tests(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "review.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "test-revision"}):
                build_package(output)
            with ZipFile(output, "r") as archive:
                names = set(archive.namelist())
                index = archive.read("README-FIRST.md").decode("utf-8")
            self.assertIn("hardware/measurements/ads9324-ac-crosstalk-raw-capture.schema.json", names)
            self.assertIn("signal_processing/ads9324_ac_crosstalk_raw_capture.py", names)
            self.assertIn("signal_processing/test_ads9324_ac_crosstalk_raw_capture.py", names)
            self.assertIn("raw-sample", index)
            self.assertEqual(verify_package(output)["evidence_status"], "intake_contract_only_no_measured_ac_evidence")

    def test_package_keeps_the_unmet_evidence_gate_open(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "review.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "test-revision"}):
                build_package(output)
            with ZipFile(output, "r") as archive:
                index = archive.read("README-FIRST.md").decode("utf-8")
                docs = archive.read("docs/synthetic-validation-roadmap.md").decode("utf-8")
                names = set(archive.namelist())
            self.assertIn("no physical crosstalk captures", index)
            self.assertIn("no vendor AC isolation limit", index)
            self.assertIn("- [ ] Add measured or vendor-supported AC crosstalk evidence", docs)
            self.assertNotIn("measured-ac-crosstalk-captures.csv", names)


if __name__ == "__main__":
    unittest.main()
