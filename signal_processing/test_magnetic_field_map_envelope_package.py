from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from build_magnetic_field_map_envelope_package import PACKAGE_NAME, PACKAGE_SOURCES, build_package, verify_package


class MagneticFieldMapEnvelopePackageTests(unittest.TestCase):
    def test_package_contains_review_sources_and_verified_manifest(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "review.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "test-revision"}):
                result = build_package(output)
            manifest = verify_package(output)
            self.assertEqual(result["status"], "passed")
            self.assertEqual(manifest["package"], PACKAGE_NAME)
            self.assertEqual(manifest["revision"], "test-revision")
            self.assertEqual({entry["path"] for entry in manifest["files"]}, set(PACKAGE_SOURCES) | {"README-FIRST.md"})
            self.assertEqual(result["file_count"], len(PACKAGE_SOURCES) + 2)

    def test_package_rebuild_is_byte_identical(self):
        with tempfile.TemporaryDirectory() as temporary:
            first, second = Path(temporary) / "first.zip", Path(temporary) / "second.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "stable-revision"}):
                build_package(first)
                build_package(second)
            self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_manifest_detects_payload_tampering(self):
        with tempfile.TemporaryDirectory() as temporary:
            original, damaged = Path(temporary) / "original.zip", Path(temporary) / "damaged.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "test-revision"}):
                build_package(original)
            with ZipFile(original, "r") as source, ZipFile(damaged, "w", compression=ZIP_DEFLATED) as target:
                for name in source.namelist():
                    data = source.read(name)
                    if name == "README-FIRST.md":
                        data = bytes([data[0] ^ 1]) + data[1:]
                    target.writestr(name, data)
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                verify_package(damaged)

    def test_package_disclaims_physical_data_and_keeps_proxy_status(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "review.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "test-revision"}):
                build_package(output)
            with ZipFile(output, "r") as archive:
                index = archive.read("README-FIRST.md").decode("utf-8")
                names = archive.namelist()
            self.assertIn("No magnet geometry", index)
            self.assertIn("Gaussian matrix remains the fallback stress", index)
            self.assertNotIn("measured_field_dataset.json", names)


if __name__ == "__main__":
    unittest.main()
