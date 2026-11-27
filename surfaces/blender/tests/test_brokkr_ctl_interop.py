"""brokkr-ctl writes an intent a cultmesh-py node pulls as the same dict, and reads a node's receipt.

No Blender. Needs CultLib's Python packages (CULTLIB_PACKAGES, the packages directory) and the built
binary (BROKKR_CTL, the path to brokkr-ctl or brokkr-ctl.exe); skipped when either is missing.
"""
from __future__ import annotations

import os
import subprocess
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
CTL = os.environ.get("BROKKR_CTL", "")


@unittest.skipUnless(PACKAGES and Path(PACKAGES).is_dir(), "set CULTLIB_PACKAGES to CultLib's packages directory")
@unittest.skipUnless(CTL and Path(CTL).is_file(), "set BROKKR_CTL to the built brokkr-ctl binary")
class BrokkrCtlInterop(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = str(Path(self.tmp.name) / "blender-editor.ccmp")
        self.cultmesh, self.cultcache = bt._load_cultmesh(PACKAGES)
        self.node = self.cultmesh.CultMesh.start_node(self.store, runtime_id="addon")
        self.intent = self.cultcache.define_document_type(bt.COMMAND_INTENT_SCHEMA)
        self.receipt = self.cultcache.define_document_type(bt.COMMAND_RECEIPT_SCHEMA)
        self.node.database.register_document(self.intent)
        self.node.database.register_document(self.receipt)
        # The add-on's own first write is what creates its store file.
        self.node.database.put(self.receipt, "blender/receipts/seed", {
            "schema": bt.COMMAND_RECEIPT_SCHEMA, "commandId": "seed", "status": "accepted"})

    def ctl(self, *args):
        env = dict(os.environ, EUREKA_INSTANCE="nibu")
        env.pop("BROKKR_AGENT", None)
        return subprocess.run([CTL, "blender", *args, "--store", self.store], env=env,
                              capture_output=True, text=True, timeout=60)

    def test_a_node_pulls_the_intent_as_the_dict_ctl_wrote(self):
        sent = self.ctl("send", "createObject", "--set", 'objectType="MESH"', "--set", "location=[0,0,1]",
                        "--note", "a cube", "--agent", "hands", "--no-wait")
        self.assertEqual(sent.returncode, 0, sent.stderr)
        command_id = sent.stdout.split("commandId:")[1].split()[0]
        self.node.database.pull()
        got = self.node.database.snapshot()[bt.COMMAND_INTENT_SCHEMA][f"blender/commands/{command_id}"]
        self.assertEqual(got, {
            "schema": bt.COMMAND_INTENT_SCHEMA, "commandId": command_id, "action": "createObject",
            "requestedBy": "nibu/hands", "note": "a cube", "objectType": "MESH", "location": [0, 0, 1]})
        # The node's own earlier record is still there after the Rust whole-store write.
        self.assertIn("blender/receipts/seed", self.node.database.snapshot()[bt.COMMAND_RECEIPT_SCHEMA])

    def test_ctl_reads_a_receipt_the_node_wrote(self):
        self.node.database.put(self.receipt, "blender/receipts/r1", {
            "schema": bt.COMMAND_RECEIPT_SCHEMA, "commandId": "r1", "action": "createObject",
            "status": "failed", "message": "refused"})
        waited = self.ctl("wait", "r1", "--timeout", "5")
        self.assertEqual(waited.returncode, 2, waited.stderr)
        self.assertIn("message: refused", waited.stdout)


if __name__ == "__main__":
    unittest.main()
