"""run_intent: admission, one labelled undo step, receipts. A fake bpy records ops calls."""
from __future__ import annotations

import re
import unittest
import unittest.mock
from pathlib import Path

import test_scene_actions as ts

bt = ts.bt
SOURCE = Path(bt.__file__)


class AgentTurnTests(unittest.TestCase):
    """Reuses the scene fixture (fake bpy, temp import/output dirs)."""
    setUp = ts.ActionTests.setUp
    run_action = ts.ActionTests.run_action

    def test_intent_without_requested_by_is_denied(self):
        receipt = self.run_action(action="createObject", objectType="EMPTY", requestedBy="")
        self.assertEqual(receipt["status"], "denied")
        self.assertEqual(self.bpy.created, [])
        self.assertEqual(self.bpy.undo.pushes, [])
        receipt = self.run_action(action="createObject", objectType="EMPTY", requestedBy="nibu")
        self.assertEqual(receipt["status"], "denied")
        self.assertEqual(self.bpy.created, [])

    def test_object_intent_is_refused_while_an_object_is_in_edit_mode(self):
        self.bpy.mesh.mode = "EDIT"
        receipt = self.run_action(action="setObjectTransform", objectName="Cube", location=[0, 0, 5])
        self.assertEqual(receipt["status"], "denied")
        self.assertIn("Edit Mode", receipt["message"])
        self.assertEqual(receipt["undoLabel"], "")
        self.assertEqual(self.bpy.undo.pushes, [])
        self.assertEqual(self.bpy.created, [])
        self.assertEqual(self.bpy.mesh.mode, "EDIT")  # the agent never changes her mode
        self.assertEqual(self.run_action(action="renderStill", outputPath="r.png", engine="CYCLES")["status"], "accepted")
        self.bpy.mesh.mode = "OBJECT"
        self.assertEqual(self.run_action(action="createObject", objectType="EMPTY")["status"], "accepted")

    def test_unknown_action_is_denied(self):
        self.assertEqual(self.run_action(action="runPython")["status"], "denied")
        self.assertEqual(self.bpy.undo.pushes, [])

    def test_reused_command_id_is_denied(self):
        first = self.run_action(action="createObject", objectType="EMPTY", commandId="same-id-1")
        self.assertEqual(first["status"], "accepted")
        second = self.run_action(action="createObject", objectType="EMPTY", commandId="same-id-1")
        self.assertEqual(second["status"], "denied")
        self.assertEqual(len(self.bpy.created), 1)
        self.assertEqual(len(self.bpy.undo.pushes), 1)

    def test_accepted_receipt_carries_undo_label(self):
        receipt = self.run_action(action="createObject", objectType="EMPTY",
                                  commandId="abcdef0123456789", requestedBy="nibu/hands", note="x" * 300)
        label = "Brokkr nibu/hands: createObject abcdef01"
        self.assertEqual(self.bpy.undo.pushes, [label])
        self.assertEqual(receipt["undoLabel"], label)
        self.assertEqual(receipt["requestedBy"], "nibu/hands")
        self.assertEqual(len(receipt["note"]), 200)

    def test_refusal_pushes_nothing(self):
        receipt = self.run_action(action="createObject", objectType="BOGUS")
        self.assertEqual(receipt["status"], "failed")
        self.assertEqual(receipt["undoLabel"], "")
        self.assertEqual(self.bpy.undo.pushes, [])

    def test_read_action_pushes_nothing(self):
        with unittest.mock.patch.object(bt, "READ_ACTIONS", ("createObject",)):
            self.run_action(action="createObject", objectType="EMPTY")
        self.assertEqual(self.bpy.undo.pushes, [])

    def test_raise_after_admission_pushes_failed_step(self):
        def boom(*a, **kw):
            raise RuntimeError("half done")
        self.bpy.ops.object.empty_add = boom
        receipt = self.run_action(action="createObject", objectType="EMPTY", commandId="deadbeef99")
        self.assertEqual(receipt["status"], "failed")
        self.assertEqual(self.bpy.undo.pushes, ["Brokkr nibu/hands: createObject deadbeef (failed)"])

    def test_agent_turn_flag_is_scoped(self):
        seen = []
        original = self.bpy.ops.object.empty_add
        self.bpy.ops.object.empty_add = lambda *a, **kw: (seen.append(self.target.agent_turn), original(*a, **kw))[1]
        self.run_action(action="createObject", objectType="EMPTY")
        self.assertEqual(seen, [True])
        self.assertFalse(self.target.agent_turn)

    def test_operators_called_with_undo_false(self):
        self.assertEqual(self.run_action(action="exportGltf", filepath="o.glb")["status"], "accepted")
        self.assertEqual(self.run_action(action="importGltf", filepath="model.glb")["status"], "accepted")
        self.assertEqual(self.run_action(action="renderStill", outputPath="r.png", engine="CYCLES")["status"], "accepted")
        for kind in ("MESH", "LIGHT", "CAMERA", "EMPTY"):
            self.assertEqual(self.run_action(action="createObject", objectType=kind)["status"], "accepted")
        # the fake ops assert ("EXEC_DEFAULT", False); the source pattern pins the spelling too
        bad = re.findall(r'bpy\.ops\.(?:mesh|object|import_scene|export_scene|render)\.[a-z_]+\((?!"EXEC_DEFAULT", False)',
                         SOURCE.read_text(encoding="utf-8"))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
