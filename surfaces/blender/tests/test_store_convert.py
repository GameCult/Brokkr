"""convert_store and the CultLib guard. No Blender, no bpy.

Run: CULTLIB_PACKAGES=<CultLib packages dir> python3 -m unittest discover -s surfaces/blender/tests -v
Needs the msgpack package and CultLib main with cultcache-py's MessagePack payload default.
"""
from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1] / "brokkr_bridge"
package = types.ModuleType("brokkr_bridge")
package.__path__ = [str(ADDON)]
sys.modules.setdefault("brokkr_bridge", package)

from brokkr_bridge import blender_target as bt  # noqa: E402

PACKAGES = os.environ.get("CULTLIB_PACKAGES", "")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@unittest.skipUnless(PACKAGES and Path(PACKAGES).is_dir(), "set CULTLIB_PACKAGES to CultLib's packages directory")
class ConvertStoreTests(unittest.TestCase):
    def setUp(self):
        self.cultmesh, self.cultcache = bt._load_cultmesh(PACKAGES)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.source = self.dir / "blender-editor.ccmp"
        self.records = {}
        old_definitions = [
            self.cultcache.define_document_type(d.type, payload_codec=self.cultcache.JSON_PAYLOAD_CODEC)
            for d in bt.bridge_documents(self.cultcache).values()
        ]
        node = self.cultmesh.CultMesh.start_node(str(self.source), runtime_id="brokkr-test")
        for definition in old_definitions:
            node.database.register_document(definition)
            key = f"test/{definition.type}"
            value = {"schema": definition.type, "id": key, "n": 7, "nested": {"a": [1, 2, "é"]}}
            node.database.put(definition, key, value)
            self.records[(definition.type, key)] = value
        # What the old daemon wrote: a raw JSON receipt envelope.
        receipt = {"schema": bt.SYNC_RECEIPT_SCHEMA, "receiptId": "r1", "status": "ok"}
        store = self.cultcache.SingleFileMessagePackBackingStore(self.source)
        import json
        store.push(self.cultcache.CultCacheEnvelope(
            key="sync/receipts/r1", type=bt.SYNC_RECEIPT_SCHEMA, payload=json.dumps(receipt).encode(),
            stored_at="2026-11-27T00:00:00Z", schema_id=bt.SYNC_RECEIPT_SCHEMA))
        self.records[(bt.SYNC_RECEIPT_SCHEMA, "sync/receipts/r1")] = receipt

    def test_converted_store_opens_under_default(self):
        import msgpack
        before = sha256(self.source)
        destination = self.dir / "blender-editor.mp.ccmp"
        count = bt.convert_store(str(self.source), str(destination), PACKAGES)
        self.assertEqual(count, len(self.records))
        self.assertEqual(sha256(self.source), before)

        node = self.cultmesh.CultMesh.start_node(str(destination), runtime_id="brokkr-test-new")
        documents = bt.bridge_documents(self.cultcache)
        for document in documents.values():
            node.database.register_document(document)
        node.database.pull()
        snapshot = node.database.snapshot()
        for (schema, key), value in self.records.items():
            self.assertEqual(snapshot[schema][key], value, (schema, key))
        for envelope in self.cultcache.SingleFileMessagePackBackingStore(destination).pull_all():
            decoded = msgpack.unpackb(envelope.payload, raw=False)  # raises ExtraData on a trailing byte
            self.assertIsInstance(decoded, dict, envelope.key)

    def test_mixed_store_converts_json_and_carries_messagepack(self):
        import msgpack
        # What the new daemon appends to an old store before the operator converts it.
        appended = {"schema": bt.SYNC_RECEIPT_SCHEMA, "receiptId": "r2", "status": "ok"}
        self.cultcache.SingleFileMessagePackBackingStore(self.source).push(self.cultcache.CultCacheEnvelope(
            key="sync/receipts/r2", type=bt.SYNC_RECEIPT_SCHEMA, payload=msgpack.packb(appended),
            stored_at="2026-11-27T01:00:00Z", schema_id=bt.SYNC_RECEIPT_SCHEMA))
        before = sha256(self.source)
        destination = self.dir / "mixed.mp.ccmp"
        self.assertEqual(bt.convert_store(str(self.source), str(destination), PACKAGES), len(self.records) + 1)
        self.assertEqual(sha256(self.source), before)
        node = self.cultmesh.CultMesh.start_node(str(destination), runtime_id="brokkr-test-mixed")
        for document in bt.bridge_documents(self.cultcache).values():
            node.database.register_document(document)
        node.database.pull()
        snapshot = node.database.snapshot()
        self.assertEqual(snapshot[bt.SYNC_RECEIPT_SCHEMA]["sync/receipts/r2"], appended)
        for (schema, key), value in self.records.items():
            self.assertEqual(snapshot[schema][key], value, (schema, key))

    def test_convert_store_writes_only_a_new_file(self):
        destination = self.dir / "new.ccmp"
        bt.convert_store(str(self.source), str(destination), PACKAGES)
        source_bytes, destination_bytes = self.source.read_bytes(), destination.read_bytes()
        with self.assertRaises(Exception) as caught:
            bt.convert_store(str(self.source), str(destination), PACKAGES)
        self.assertIn("destination_exists", str(caught.exception))
        self.assertEqual(self.source.read_bytes(), source_bytes)
        self.assertEqual(destination.read_bytes(), destination_bytes)


class LoadGuardTests(unittest.TestCase):
    def test_load_cultmesh_refuses_json_default_cultcache(self):
        names = ("cultcache_py", "cultmesh_py")
        saved = {name: sys.modules.get(name) for name in names}
        try:
            sys.modules["cultcache_py"] = types.ModuleType("cultcache_py")  # no convert
            sys.modules["cultmesh_py"] = types.ModuleType("cultmesh_py")
            with self.assertRaises(RuntimeError) as caught:
                bt._load_cultmesh("")
            self.assertIn("MessagePack payload default", str(caught.exception))
        finally:
            for name, module in saved.items():
                if module is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = module


if __name__ == "__main__":
    unittest.main()
