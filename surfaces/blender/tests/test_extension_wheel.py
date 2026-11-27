"""The extension's one bundled wheel is pure Python, matches its recorded hash, and the manifest does not pin a platform."""
from __future__ import annotations

import base64
import hashlib
import importlib.metadata
import re
import tomllib
import unittest
import zipfile
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1] / "brokkr_bridge"
INSTALL = Path(__file__).resolve().parents[1] / "docs" / "install.md"


class ExtensionWheelTests(unittest.TestCase):
    def setUp(self):
        self.manifest = tomllib.loads((ADDON / "blender_manifest.toml").read_text(encoding="utf-8"))

    def test_one_pure_python_wheel_and_no_platform_restriction(self):
        self.assertEqual(len(self.manifest["wheels"]), 1)
        wheel = ADDON / self.manifest["wheels"][0]
        self.assertTrue(wheel.name.endswith("-py3-none-any.whl"), wheel.name)
        self.assertNotIn("platforms", self.manifest)
        with zipfile.ZipFile(wheel) as z:
            names = z.namelist()
            self.assertEqual([n for n in names if n.endswith((".pyd", ".so", ".dylib"))], [])
            self.assertIn("Root-Is-Purelib: true", z.read("msgpack-1.2.2.dist-info/WHEEL").decode())
            for line in z.read("msgpack-1.2.2.dist-info/RECORD").decode().splitlines():
                name, digest, size = line.split(",")
                if digest:
                    data = z.read(name)
                    self.assertEqual(digest, "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode(), name)
                    self.assertEqual(int(size), len(data), name)

    def test_wheel_metadata_is_the_published_files_bytes(self):
        """RECORD in the installed (PyPI) msgpack hashes its METADATA byte for byte; the wheel must carry the same bytes."""
        try:
            dist = importlib.metadata.distribution("msgpack")
        except importlib.metadata.PackageNotFoundError:
            self.skipTest("msgpack is not installed here")
        wheel = ADDON / self.manifest["wheels"][0]
        if dist.version != "1.2.2":
            self.skipTest(f"installed msgpack is {dist.version}")
        expected = next(f for f in dist.files if f.name == "METADATA" and f.parent.name.endswith(".dist-info")).hash
        with zipfile.ZipFile(wheel) as z:
            data = z.read("msgpack-1.2.2.dist-info/METADATA")
        digest = "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        self.assertEqual(digest, f"{expected.mode}={expected.value}")

    def test_install_doc_records_the_wheel_hash(self):
        wheel = ADDON / self.manifest["wheels"][0]
        recorded = re.findall(r"\b[0-9a-f]{64}\b", INSTALL.read_text(encoding="utf-8"))
        self.assertIn(hashlib.sha256(wheel.read_bytes()).hexdigest(), recorded)


if __name__ == "__main__":
    unittest.main()
