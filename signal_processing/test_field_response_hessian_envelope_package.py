from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from build_field_response_hessian_envelope_package import (
    PACKAGE_NAME,
    PACKAGE_SOURCES,
    build_package,
    verify_package,
)


class FieldResponseHessianEnvelopePackageTests(unittest.TestCase):
    def test_package_membership_and_source_manifest_are_verified(self):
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
                "conditional_hessian_remainder_from_unverified_suprema",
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

    def test_package_disclaims_unverified_suprema_and_excludes_physical_data(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "review.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "test-revision"}):
                build_package(output)
            with ZipFile(output, "r") as archive:
                index = archive.read("README-FIRST.md").decode("utf-8")
                names = set(archive.namelist())
            self.assertIn("does not prove that the source suprema are true", index)
            self.assertIn("never promotes the magnetic field-map contract", index)
            self.assertIn("No FEA or physical field data are included", index)
            self.assertNotIn("hessian-measurements.json", names)
            self.assertNotIn("measured-field-dataset.json", names)


if __name__ == "__main__":
    unittest.main()
