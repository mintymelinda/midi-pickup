from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from build_magnetic_field_map_validation_package import (
    PACKAGE_NAME,
    PACKAGE_SOURCES,
    build_package,
    verify_package,
)


class MagneticFieldMapValidationPackageTests(unittest.TestCase):
    def test_package_contains_review_sources_and_verified_manifest(self):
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
                manifest["status"],
                "finite_point_audit_only_no_continuous_domain_certificate",
            )

    def test_package_rebuild_is_byte_identical(self):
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

    def test_package_disclaims_continuous_certificate_and_physical_data(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "review.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "test-revision"}):
                build_package(output)
            with ZipFile(output, "r") as archive:
                index = archive.read("README-FIRST.md").decode("utf-8")
                names = set(archive.namelist())
            self.assertIn("not a continuous-domain certificate", index)
            self.assertIn("cannot certify a continuous seven-dimensional domain", index)
            self.assertNotIn("measured_field_dataset.json", names)
            self.assertNotIn("validation-results.json", names)


if __name__ == "__main__":
    unittest.main()
