from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from build_magnetic_field_map_contract_package import (
    PACKAGE_NAME,
    PACKAGE_SOURCES,
    build_package,
    verify_package,
)


class MagneticFieldMapContractPackageTests(unittest.TestCase):
    def test_package_builds_with_complete_hash_manifest(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "review.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "test-revision"}):
                result = build_package(output)
            self.assertEqual(result["status"], "passed")
            manifest = verify_package(output)
            self.assertEqual(manifest["package"], PACKAGE_NAME)
            self.assertEqual(manifest["revision"], "test-revision")
            self.assertEqual(
                {entry["path"] for entry in manifest["files"]},
                set(PACKAGE_SOURCES) | {"README-FIRST.md"},
            )
            self.assertEqual(result["file_count"], len(PACKAGE_SOURCES) + 2)

    def test_package_rebuild_is_byte_for_byte_deterministic(self):
        with tempfile.TemporaryDirectory() as temporary:
            first = Path(temporary) / "first.zip"
            second = Path(temporary) / "second.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "stable-test-revision"}):
                build_package(first)
                build_package(second)
            self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_manifest_detects_modified_payload(self):
        with tempfile.TemporaryDirectory() as temporary:
            original = Path(temporary) / "original.zip"
            corrupted = Path(temporary) / "corrupted.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "test-revision"}):
                build_package(original)
            with ZipFile(original, "r") as source, ZipFile(
                corrupted, "w", compression=ZIP_DEFLATED
            ) as destination:
                for name in source.namelist():
                    data = source.read(name)
                    if name == "README-FIRST.md":
                        data = bytes([data[0] ^ 0x01]) + data[1:]
                    destination.writestr(name, data)
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                verify_package(corrupted)

    def test_package_explicitly_disclaims_physical_field_data(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "review.zip"
            with patch.dict(os.environ, {"GITHUB_SHA": "test-revision"}):
                build_package(output)
            with ZipFile(output, "r") as archive:
                index = archive.read("README-FIRST.md").decode("utf-8")
                names = archive.namelist()
            self.assertIn("No magnet dimensions", index)
            self.assertIn("Gaussian overlap matrix remains a stress proxy", index)
            self.assertNotIn("measured_field_dataset.json", names)


if __name__ == "__main__":
    unittest.main()
