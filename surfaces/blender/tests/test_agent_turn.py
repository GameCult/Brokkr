"""run_intent: admission, one labelled undo step, receipts. A fake bpy records ops calls."""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

import test_scene_actions as ts

bt = ts.bt
at = ts.at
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
        receipt = self.run_action(action="setObjectTransform", targetObjectName="Cube", location=[0, 0, 5])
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
        label = "Brokkr nibu/hands: createObject 23456789"  # the id's tail: uuid v7 ids lead with a timestamp
        self.assertEqual(self.bpy.undo.pushes, [label])
        self.assertEqual(receipt["undoLabel"], label)
        self.assertEqual(receipt["requestedBy"], "nibu/hands")
        self.assertEqual(len(receipt["note"]), 200)

    def test_two_sends_a_minute_apart_get_distinct_labels(self):
        # brokkr-ctl ids are uuid v7: the first 8 hex are one value per 65 seconds, the tail is random
        self.run_action(action="createObject", objectType="EMPTY", commandId="01a21e88" + "0" * 16 + "aaaa1111")
        self.run_action(action="createObject", objectType="EMPTY", commandId="01a21e88" + "0" * 16 + "bbbb2222")
        self.assertEqual(len(set(self.bpy.undo.pushes)), 2, self.bpy.undo.pushes)

    def test_architecture_page_does_not_call_the_debug_json_an_import_path(self):
        page = (SOURCE.parents[3] / "docs" / "architecture.md").read_text(encoding="utf-8")
        for line in page.splitlines():
            if "debug" in line.lower() and "json" in line.lower():
                self.assertNotRegex(line.lower(), r"import", line)

    def test_refusal_pushes_nothing(self):
        receipt = self.run_action(action="createObject", objectType="BOGUS")
        self.assertEqual(receipt["status"], "denied")
        self.assertEqual(receipt["undoLabel"], "")
        self.assertEqual(self.bpy.undo.pushes, [])
        receipt = self.run_action(action="deleteObject", targetObjectName="Nope")  # a scene refusal: ran, failed, no step
        self.assertEqual(receipt["status"], "failed")
        self.assertEqual(self.bpy.undo.pushes, [])

    def test_read_action_pushes_nothing(self):
        self.assertNotEqual(self.run_action(action="look")["status"], "denied")  # admitted; the fake has no 3D view to capture
        self.assertEqual(self.bpy.undo.pushes, [])

    def test_raise_after_admission_pushes_failed_step(self):
        def boom(*a, **kw):
            raise RuntimeError("half done")
        self.bpy.ops.object.empty_add = boom
        receipt = self.run_action(action="createObject", objectType="EMPTY", commandId="deadbeef99")
        self.assertEqual(receipt["status"], "failed")
        self.assertEqual(self.bpy.undo.pushes, ["Brokkr nibu/hands: createObject adbeef99 (failed)"])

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

    # fix batch s1
    def test_world_and_export_are_refused_in_edit_mode_render_is_not(self):
        self.bpy.mesh.mode = "EDIT"
        for action, fields in (("setWorld", {}), ("exportGltf", {"filepath": "o.glb"})):
            receipt = self.run_action(action=action, **fields)
            self.assertEqual(receipt["status"], "denied", action)
            self.assertIn("Edit Mode", receipt["message"])
        self.assertEqual(self.bpy.exported, [])
        self.assertEqual(self.bpy.undo.pushes, [])
        self.assertEqual(self.run_action(action="renderStill", outputPath="r.png", engine="CYCLES")["status"], "accepted")

    def test_export_and_render_push_no_undo_step(self):
        self.assertEqual(self.run_action(action="exportGltf", filepath="o.glb")["status"], "accepted")
        receipt = self.run_action(action="renderStill", outputPath="r.png", engine="CYCLES")
        self.assertEqual(receipt["status"], "accepted")
        self.assertEqual(receipt["undoLabel"], "")
        self.assertEqual(self.bpy.undo.pushes, [])

    def test_returned_failed_receipt_pushes_nothing(self):
        receipt = self.run_action(action="setObjectTransform", targetObjectName="NoSuchObject", location=[1, 2, 3])
        self.assertEqual(receipt["status"], "failed")
        self.assertEqual(self.bpy.undo.pushes, [])

    def test_denied_id_is_recorded_as_receipted(self):
        self.bpy.mesh.mode = "EDIT"
        self.assertEqual(self.run_action(action="createObject", objectType="EMPTY", commandId="denied-1")["status"], "denied")
        self.bpy.mesh.mode = "OBJECT"
        again = self.run_action(action="createObject", objectType="EMPTY", commandId="denied-1")
        self.assertEqual(again["status"], "denied")
        self.assertIn("single-use", again["message"])
        self.assertEqual(self.bpy.created, [])

    def test_undo_push_runs_under_the_first_window(self):
        self.run_action(action="createObject", objectType="EMPTY")
        self.assertEqual(self.bpy.undo.overrides, [{"window": self.bpy.undo.window}])

    def test_push_failure_is_a_failed_receipt_and_never_reruns(self):
        def broken(message):
            raise RuntimeError("no undo stack")
        self.bpy.ops.ed.undo_push = broken
        receipt = self.run_action(action="createObject", objectType="EMPTY", commandId="push-fail-1")
        self.assertEqual(receipt["status"], "failed")
        self.assertIn("no undo stack", receipt["message"])
        self.assertEqual(receipt["undoLabel"], "")
        again = self.run_action(action="createObject", objectType="EMPTY", commandId="push-fail-1")
        self.assertEqual(again["status"], "denied")
        self.assertEqual(len(self.bpy.created), 1)

    # fix batch s2
    def test_no_scene_change_set_is_exactly_export_and_render(self):
        self.assertEqual([a["name"] for a in at.table()["actions"] if not a["changesScene"]], ["exportGltf", "renderStill", "look"])
        receipt = self.run_action(action="setWorld", color=[0.1, 0.2, 0.3])
        self.assertEqual(receipt["status"], "accepted")
        self.assertEqual(len(self.bpy.undo.pushes), 1)

    def test_malformed_command_ids_are_denied_without_raising(self):
        for bad in (["x"], 7, 1.5, {"a": 1}, "", "a/b", "x.denied", "has space", "a" * 200, None, True):
            receipt = self.run_action(action="createObject", objectType="EMPTY", commandId=bad)
            self.assertEqual(receipt["status"], "denied", repr(bad))
            self.assertIsInstance(receipt["commandId"], str)
            self.assertRegex(receipt["commandId"], bt.COMMAND_ID_SHAPE.pattern, repr(bad))
        self.assertEqual(self.bpy.created, [])
        self.assertEqual(self.bpy.undo.pushes, [])

    def test_trailing_newline_does_not_pass_the_id_shapes(self):
        self.assertFalse(bt._valid_command_id("okid\n"))
        receipt = self.run_action(action="createObject", objectType="EMPTY", commandId="okid\n")
        self.assertEqual(receipt["status"], "denied")
        receipt = self.run_action(action="createObject", objectType="EMPTY", requestedBy="nibu/hands\n")
        self.assertEqual(receipt["status"], "denied")
        self.assertEqual(self.bpy.created, [])

    def test_load_cultmesh_pins_its_own_package_set(self):
        # an unrelated module named like a CultLib package is a missing dependency, not "CultLib is absent"
        self.assertEqual(bt.CULTLIB_PY_PACKAGES, ("cultcache-py", "cultnet-py", "cultmesh-py"))
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        src = root / "cultmesh-py" / "src" / "cultmesh_py"
        src.mkdir(parents=True)
        (src / "__init__.py").write_text("import cultnet_py")  # an own package that is absent here
        saved = {k: sys.modules.pop(k) for k in ("cultmesh_py", "cultcache_py", "cultnet_py") if k in sys.modules}
        saved_path = list(sys.path)
        self.addCleanup(lambda: (sys.modules.update(saved), sys.path.__setitem__(slice(None), saved_path)))
        with self.assertRaises(RuntimeError) as caught:
            bt._load_cultmesh(str(root))
        self.assertIn("requires CultLib's Python packages", str(caught.exception))

    def test_debug_command_file_is_not_executed(self):
        with tempfile.TemporaryDirectory() as tmp:
            commands = Path(tmp) / "blender" / "commands"
            commands.mkdir(parents=True)
            door = commands / "door-1.json"
            door.write_text('{"commandId": "door-1", "requestedBy": "nibu/hands", "action": "createObject", "objectType": "EMPTY"}')
            node = FakeNode({})
            docs = {"command_intent": "i", "command_receipt": "r"}
            with unittest.mock.patch.object(self.target, "_open_node", return_value=(node, docs)):
                receipts = self.target.drain_commands(self.context, "cache", "src", tmp)
            self.assertEqual(receipts, [])
            self.assertEqual(node.puts, [])
            self.assertEqual(self.bpy.created, [])
            self.assertTrue(door.exists())

    def test_load_cultmesh_names_the_missing_module(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        src = root / "cultmesh-py" / "src" / "cultmesh_py"
        src.mkdir(parents=True)
        (src / "__init__.py").write_text("import brokkr_no_such_dependency_xyz")
        saved = {k: sys.modules.pop(k) for k in ("cultmesh_py", "cultcache_py") if k in sys.modules}
        saved_path = list(sys.path)
        self.addCleanup(lambda: (sys.modules.update(saved), sys.path[:] == saved_path or sys.path.__setitem__(slice(None), saved_path)))
        with self.assertRaises(RuntimeError) as caught:
            bt._load_cultmesh(str(root))
        self.assertIn("brokkr_no_such_dependency_xyz", str(caught.exception))
        self.assertNotIn("requires CultLib's Python packages", str(caught.exception))


FIXTURE = Path(__file__).parent / "fixtures" / "brokkr_host_fixture"
HOST = "brokkr_host_fixture"
NS = ts.NS


def types_module(name, file):
    import types
    module = types.ModuleType(name)
    module.__file__ = str(file)
    return module


class HostOp:
    """bpy.ops.<host>.<name>: callable with idname() and get_rna_type(), recording its calls."""

    def __init__(self, name, props, behave):
        self.cls = type(f"BROKKR_HOST_FIXTURE_OT_{name}", (), {"__module__": HOST})
        self.props = props
        self.behave = behave
        self.calls = []
        self.pollable = True

    def poll(self):
        return self.pollable

    def idname(self):
        return self.cls.__name__

    def get_rna_type(self):
        return NS(properties=self.props)

    def __call__(self, mode, undo, **kwargs):
        assert (mode, undo) == ("EXEC_DEFAULT", False)
        self.calls.append(kwargs)
        return self.behave(self, kwargs)


def prop(identifier, kind, lo=0.0, hi=1e30, enum=()):
    return NS(identifier=identifier, type=kind, hard_min=lo, hard_max=hi, enum_items=[NS(identifier=e) for e in enum], is_readonly=False)


def raising(error):
    def behave(op, kwargs):
        raise error
    return behave


class HostActionTests(unittest.TestCase):
    """Host rows from a host add-on's brokkr_actions.json, discovered through a fake bpy, run by run_intent."""

    def setUp(self):
        ts.ActionTests.setUp(self)
        self.dir = Path(self.tmp.name) / HOST
        self.dir.mkdir()
        (self.dir / "brokkr_actions.json").write_bytes((FIXTURE / "brokkr_actions.json").read_bytes())
        patch = unittest.mock.patch.dict(sys.modules, {HOST: types_module(HOST, self.dir / "__init__.py")})
        patch.start()
        self.addCleanup(patch.stop)
        bpy = self.bpy
        self.ops = {
            "add_empty": HostOp("add_empty", [prop("name", "STRING"), prop("size", "FLOAT", 0.0, 100.0)], self.finish),
            "report": HostOp("report", [], self.write_report),
            "refuse": HostOp("refuse", [], raising(RuntimeError("Error: the fixture refuses"))),
            "cancel": HostOp("cancel", [], lambda op, kw: {"CANCELLED"}),
            "apply": HostOp("apply", [], self.finish),
        }
        bpy.ops.brokkr_host_fixture = NS(**self.ops)
        bpy.types = NS(WindowManager=NS(bl_rna=NS(properties={"brokkr_host_fixture_result": NS(type="STRING", is_readonly=False)})),
                       **{op.idname(): op.cls for op in self.ops.values()})
        bpy.context.preferences.addons = {HOST: object(), "brokkr_bridge": object()}
        bpy.context.window_manager.brokkr_host_fixture_result = "stale"
        self.report_text = "objects: 3"
        self.target.reload_host_actions()  # the human's act: the files are read here and nowhere else

    def finish(self, op, kwargs):
        return {"FINISHED"}

    def write_report(self, op, kwargs):
        self.bpy.context.window_manager.brokkr_host_fixture_result = self.report_text
        return {"FINISHED"}

    run_action = ts.ActionTests.run_action

    def send(self, operator, **fields):
        return self.run_action(action=f"{HOST}.{operator}", **fields)

    def test_a_changing_host_operator_runs_with_exactly_its_declared_fields_and_is_one_undo_step(self):
        receipt = self.send("add_empty", name="E", size=2)
        self.assertEqual(receipt["status"], "accepted", receipt)
        self.assertEqual(receipt["message"], f"Operator {HOST}.add_empty finished.")
        self.assertEqual(receipt["hostResult"], "")
        self.assertEqual(self.ops["add_empty"].calls, [{"name": "E", "size": 2}])
        self.assertEqual(len(self.bpy.undo.pushes), 1)
        self.assertTrue(self.bpy.undo.pushes[0].startswith("Brokkr nibu/hands: brokkr_host_fixture.add_empty "))
        self.assertEqual(receipt["undoLabel"], self.bpy.undo.pushes[0])

    def test_the_default_is_filled_and_an_undeclared_field_never_reaches_the_operator(self):
        self.assertEqual(self.send("add_empty", name="E")["status"], "accepted")
        self.assertEqual(self.ops["add_empty"].calls, [{"name": "E", "size": 1}])
        self.ops["add_empty"].calls.clear()
        self.assertEqual(self.send("add_empty", name="E", note="why")["status"], "accepted")
        self.assertEqual(self.ops["add_empty"].calls, [{"name": "E", "size": 1}])  # the envelope never reaches the operator
        self.ops["add_empty"].calls.clear()
        self.ops["add_empty"].calls.append({})
        denied = self.send("add_empty", name="E", location=[1, 2, 3])
        self.assertEqual(denied["status"], "denied")
        self.assertEqual(len(self.ops["add_empty"].calls), 1)  # only the seeded marker: the denied intent ran nothing

    def test_a_non_changing_operator_pushes_no_undo_step_and_returns_its_result(self):
        receipt = self.send("report")
        self.assertEqual((receipt["status"], receipt["hostResult"]), ("accepted", "objects: 3"))
        self.assertEqual(self.bpy.undo.pushes, [])
        self.assertEqual(self.run_action(action="createObject")["hostResult"], "")  # a built-in's receipt carries the field empty

    def test_the_result_is_cleared_before_the_call_and_capped_after(self):
        seen = []
        self.ops["report"].behave = lambda op, kw: (seen.append(self.bpy.context.window_manager.brokkr_host_fixture_result), {"CANCELLED"})[1]
        self.assertEqual(self.send("report")["hostResult"], "")
        self.assertEqual(seen, [""])  # 'stale' was cleared first
        self.ops["report"].behave = self.write_report
        self.report_text = "x" * (bt.HOST_RESULT_LIMIT + 50)
        text = self.send("report")["hostResult"]
        self.assertEqual(text, "x" * bt.HOST_RESULT_LIMIT + " [truncated]")
        self.report_text = "y" * bt.HOST_RESULT_LIMIT
        self.assertEqual(self.send("report")["hostResult"], "y" * bt.HOST_RESULT_LIMIT)

    def test_cancelled_is_failed_with_no_push(self):
        receipt = self.send("cancel")
        self.assertEqual((receipt["status"], receipt["message"]), ("failed", f"Operator {HOST}.cancel cancelled; nothing changed."))
        self.ops["add_empty"].behave = lambda op, kw: {"CANCELLED"}
        self.assertEqual(self.send("add_empty", name="E")["status"], "failed")
        self.assertEqual(self.bpy.undo.pushes, [])

    def test_a_conversion_error_is_failed_and_pushes_nothing(self):
        self.ops["add_empty"].behave = raising(TypeError('keyword "size" could not be converted'))
        receipt = self.send("add_empty", name="E")
        self.assertEqual(receipt["status"], "failed")
        self.assertIn("refused its arguments", receipt["message"])
        self.assertEqual(self.bpy.undo.pushes, [])

    def test_a_runtime_error_is_failed_with_its_first_line_and_pushes_failed_only_for_a_changing_row(self):
        receipt = self.send("refuse")
        self.assertEqual((receipt["status"], receipt["message"]), ("failed", "Error: the fixture refuses"))
        self.assertEqual(self.bpy.undo.pushes, [])
        self.ops["add_empty"].behave = raising(RuntimeError("Traceback...\nboom"))
        receipt = self.send("add_empty", name="E")
        self.assertEqual((receipt["status"], receipt["message"]), ("failed", "boom"))
        self.assertEqual(len(self.bpy.undo.pushes), 1)
        self.assertTrue(self.bpy.undo.pushes[0].endswith("(failed)"))

    def test_an_operator_left_out_of_the_file_and_a_c_operator_are_unsupported_and_leave_no_trace(self):
        for action in (f"{HOST}.apply", "wm.save_mainfile", "brokkr.stop_agents"):
            receipt = self.run_action(action=action)
            self.assertEqual(receipt["status"], "denied", action)
            self.assertIn("Unsupported Blender command action", receipt["message"])
        self.assertEqual(self.ops["apply"].calls, [])
        self.assertEqual(self.bpy.undo.pushes, [])

    def test_a_host_row_is_refused_in_edit_mode_unless_it_is_edit_mode_safe(self):
        self.bpy.mesh.mode = "EDIT"
        self.assertEqual(self.send("add_empty", name="E")["status"], "denied")
        self.assertEqual(self.send("report")["status"], "accepted")

    def test_the_snapshot_lists_the_admitted_rows_with_their_host_and_no_left_out_row(self):
        self.bpy.data = NS(objects=[], scenes=[], collections=[], materials=[], images=[], filepath="")
        self.bpy.app = NS(version=(5, 3, 0), background=False)
        context = NS(selected_objects=[], active_object=None, scene=None, mode="OBJECT")
        snapshot = self.target.capture_snapshot(context, True)
        names = [row["name"] for row in snapshot["hostActions"]]
        self.assertEqual(names, [f"{HOST}.{n}" for n in ("add_empty", "report", "refuse", "cancel")])
        self.assertEqual({row["host"] for row in snapshot["hostActions"]}, {HOST})
        self.assertEqual(snapshot["hostActionErrors"], [])

    def refused(self):
        rows, errors = self.target.host_actions()
        self.assertEqual(rows, [])
        self.assertEqual([e["host"] for e in errors], [HOST])
        self.assertIn("brokkr_actions.json", errors[0]["error"])
        self.assertEqual(self.send("report")["status"], "denied")  # none of its rows is admitted
        return errors[0]["error"]

    def test_a_row_naming_another_add_ons_operator_refuses_the_whole_file(self):
        self.ops["report"].cls.__module__ = "other_addon"
        self.assertIn("not an operator defined by", self.refused())
        self.ops["report"].cls.__module__ = HOST + ".sub"
        self.assertEqual(len(self.target.host_actions()[0]), 4)  # a submodule is its own

    def test_a_c_operator_refuses_the_whole_file(self):
        self.bpy.types = NS(**{**vars(self.bpy.types), self.ops["cancel"].idname(): None})
        self.refused()

    def test_rna_disagreement_refuses_the_whole_file(self):
        self.ops["add_empty"].props = [prop("name", "STRING")]  # size missing
        self.assertIn("size is not a property", self.refused())
        self.ops["add_empty"].props = [prop("name", "STRING"), prop("size", "INT", 0, 100)]
        self.assertIn("is INT in the operator", self.refused())
        self.ops["add_empty"].props = [prop("name", "STRING"), prop("size", "FLOAT", 0.5, 100.0)]  # hard min above the row's 0.1
        self.assertIn("bounds exceed", self.refused())
        self.ops["add_empty"].props = [prop("name", "STRING"), prop("size", "FLOAT", 0.0, 5.0)]  # hard max below the row's 10
        self.assertIn("bounds exceed", self.refused())

    def test_a_result_that_is_not_a_window_manager_string_refuses_the_whole_file(self):
        self.bpy.types.WindowManager.bl_rna.properties["brokkr_host_fixture_result"] = NS(type="INT")
        self.assertIn("not a writable string property", self.refused())
        self.bpy.types.WindowManager.bl_rna.properties.clear()
        self.refused()

    def test_a_malformed_file_refuses_itself_and_a_reload_reads_the_changed_file(self):
        path = self.dir / "brokkr_actions.json"
        good = path.read_text(encoding="utf-8")
        path.write_text(good.replace("host_actions.v0", "host_actions.v9"), encoding="utf-8")
        self.target.reload_host_actions()
        self.assertIn("schema", self.refused())
        path.write_text(good, encoding="utf-8")
        self.target.reload_host_actions()
        self.assertEqual(len(self.target.host_actions()[0]), 4)
        path.write_text("not json", encoding="utf-8")
        self.target.reload_host_actions()
        self.refused()

    def listing_apply(self):
        path = self.dir / "brokkr_actions.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        document["actions"].append({"name": f"{HOST}.apply", "doc": "applies", "changesScene": True, "editModeSafe": False, "fields": []})
        path.write_text(json.dumps(document), encoding="utf-8")

    def test_an_edited_file_admits_nothing_until_a_human_reload(self):
        self.assertEqual(self.send("apply")["status"], "denied")
        self.listing_apply()
        for _ in range(3):  # the file changed; intents and snapshots come and go
            receipt = self.send("apply")
            self.assertEqual(receipt["status"], "denied", receipt)
            self.assertIn("Unsupported Blender command action", receipt["message"])
        self.assertNotIn(f"{HOST}.apply", [r["name"] for r in self.target.host_actions()[0]])
        self.assertEqual(self.ops["apply"].calls, [])
        self.assertEqual(self.bpy.undo.pushes, [])
        self.target.reload_host_actions()  # she presses the button
        self.assertEqual(self.send("apply")["status"], "accepted")
        self.assertEqual(len(self.ops["apply"].calls), 1)

    def test_a_reload_inside_an_agent_turn_is_refused_whatever_asks_for_it(self):
        self.target.agent_turn = True
        try:
            with self.assertRaises(PermissionError):
                self.target.reload_host_actions()
        finally:
            self.target.agent_turn = False
        self.assertEqual(self.send("reload_host_actions")["status"], "denied")  # not an action at all
        self.assertEqual(self.run_action(action="brokkr.reload_host_actions")["status"], "denied")
        self.listing_apply()
        self.ops["add_empty"].behave = lambda op, kw: self.target.reload_host_actions()  # a host operator that tries
        receipt = self.send("add_empty", name="E")
        self.assertEqual(receipt["status"], "failed")
        self.assertIn("human only", receipt["message"])
        self.assertEqual(self.send("apply")["status"], "denied")  # the attempt re-read nothing

    def test_a_reload_drops_what_the_files_no_longer_say(self):
        (self.dir / "brokkr_actions.json").unlink()
        self.assertEqual(len(self.target.host_actions()[0]), 4)  # until she reloads
        self.assertEqual(self.target.reload_host_actions(), 0)
        self.assertEqual(self.target.host_actions(), ([], []))

    def test_disabling_the_add_on_makes_its_action_unsupported_at_the_next_intent(self):
        self.assertEqual(self.send("report")["status"], "accepted")
        self.bpy.context.preferences.addons.pop(HOST)
        receipt = self.send("report")
        self.assertEqual(receipt["status"], "denied")
        self.assertIn("Unsupported Blender command action", receipt["message"])
        self.assertEqual(self.target.host_actions(), ([], []))

    def test_an_add_on_without_the_file_is_not_a_host_and_this_add_on_is_never_read(self):
        (self.dir / "brokkr_actions.json").unlink()
        self.target.reload_host_actions()
        self.assertEqual(self.target.host_actions(), ([], []))
        self.bpy.context.preferences.addons["brokkr_bridge"] = object()
        self.target.reload_host_actions()
        self.assertEqual(self.target.host_actions(), ([], []))
        (self.dir / "brokkr_actions.json").write_bytes((FIXTURE / "brokkr_actions.json").read_bytes())
        with unittest.mock.patch.object(sys.modules["brokkr_bridge"], "__file__", str(self.dir / "__init__.py"), create=True):
            self.bpy.context.preferences.addons.pop(HOST)  # a file sits beside this add-on itself: still not read as a host's
            self.assertEqual(self.target.reload_host_actions(), 0)
            self.assertEqual(self.target.host_actions(), ([], []))

    def test_a_sibling_add_on_whose_name_starts_with_the_hosts_is_not_the_host(self):
        # aetheria_ships' operator is not aetheria's: the ownership guard is module equality or module + '.', never a bare prefix
        self.ops["report"].cls.__module__ = HOST + "_ships"
        self.assertIn("not an operator defined by", self.refused())
        self.ops["report"].cls.__module__ = HOST + "x.sub"
        self.refused()
        self.ops["report"].cls.__module__ = HOST
        self.assertEqual(len(self.target.host_actions()[0]), 4)

    def rewrite_row(self, **changes):
        path = self.dir / "brokkr_actions.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        document["actions"][0].update(changes)
        path.write_text(json.dumps(document), encoding="utf-8")
        self.target.reload_host_actions()

    def test_a_file_with_an_unknown_row_key_or_an_only_is_refused_whole(self):
        self.rewrite_row(unknown=1)
        self.assertIn("no key", self.refused())
        self.rewrite_row(unknown=None)  # restore: a null is still a key
        path = self.dir / "brokkr_actions.json"
        path.write_bytes((FIXTURE / "brokkr_actions.json").read_bytes())
        self.rewrite_row(fields=[{"name": "name", "type": "string"}, {"name": "size", "type": "number", "minimum": 0.1, "maximum": 10,
                                                                      "only": {"field": "name", "in": ["a"]}}])
        self.assertIn("no 'only'", self.refused())

    def test_an_enum_field_must_list_the_operators_identifiers(self):
        field = {"name": "kind", "type": "string", "enum": ["A", "B"]}
        self.ops["add_empty"].props = [prop("name", "STRING"), prop("size", "FLOAT", 0.0, 100.0), prop("kind", "ENUM", enum=("A", "B"))]
        self.rewrite_row(fields=[{"name": "name", "type": "string"}, field])
        self.assertEqual(len(self.target.host_actions()[0]), 4)
        self.ops["add_empty"].props = [prop("name", "STRING"), prop("kind", "ENUM", enum=("A", "C"))]
        self.assertIn("enum differs", self.refused())

    def test_a_refused_file_is_reported_in_the_snapshot(self):
        self.ops["report"].cls.__module__ = "other_addon"
        self.bpy.data = NS(objects=[], scenes=[], collections=[], materials=[], images=[], filepath="")
        self.bpy.app = NS(version=(5, 3, 0), background=False)
        snapshot = self.target.capture_snapshot(NS(selected_objects=[], active_object=None, scene=None, mode="OBJECT"), True)
        self.assertEqual(snapshot["hostActions"], [])
        self.assertEqual([e["host"] for e in snapshot["hostActionErrors"]], [HOST])
        self.assertIn("not an operator defined by", snapshot["hostActionErrors"][0]["error"])

    def test_a_poll_that_fails_refuses_before_the_operator_and_before_any_undo_step(self):
        self.ops["add_empty"].pollable = False
        receipt = self.send("add_empty", name="E")
        self.assertEqual(receipt["status"], "failed")
        self.assertIn("poll failed", receipt["message"])
        self.assertEqual((self.ops["add_empty"].calls, self.bpy.undo.pushes), ([], []))

    def test_a_poll_that_raises_refuses_too(self):
        self.ops["add_empty"].poll = raising(RuntimeError("Operator bpy.ops.x.poll() failed, context is incorrect"))
        receipt = self.send("add_empty", name="E")
        self.assertEqual((receipt["status"], self.ops["add_empty"].calls, self.bpy.undo.pushes), ("failed", [], []))

    def test_a_read_only_result_property_refuses_the_whole_file_at_load(self):
        self.bpy.types.WindowManager.bl_rna.properties["brokkr_host_fixture_result"].is_readonly = True
        self.assertIn("writable string property", self.refused())

    def test_an_operator_that_pushes_undo_itself_may_not_be_a_row_that_changes_nothing(self):
        self.ops["report"].cls.bl_options = {"REGISTER", "UNDO"}  # report says changesScene false
        self.assertIn("bl_options UNDO", self.refused())
        self.ops["report"].cls.bl_options = {"REGISTER"}
        self.ops["add_empty"].cls.bl_options = {"REGISTER", "UNDO"}  # a changing row may
        self.assertEqual(len(self.target.host_actions()[0]), 4)

    def test_a_runtime_error_names_its_cause_not_the_traceback_header(self):
        self.ops["add_empty"].behave = raising(RuntimeError("Error: Python: Traceback (most recent call last):" + chr(10) + "  File x.py, line 1" + chr(10) + "ValueError: boom"))
        self.assertEqual(self.send("add_empty", name="E")["message"], "ValueError: boom")


class FakeNode:
    """The node database drain_commands reads: intents, receipts, and what it puts and deletes."""
    def __init__(self, intents, receipts=()):
        self.docs = {bt.COMMAND_INTENT_SCHEMA: dict(intents), bt.COMMAND_RECEIPT_SCHEMA: dict(receipts)}
        self.initial = sorted(intents)
        self.puts = []
        self.deleted = []
        self.put_failures = 0  # the next n puts raise
        self.delete_failures = 0  # the next n deletes raise
        self.database = self
        self.runtime_id = "fake"

    def pull(self):
        pass

    def snapshot(self):
        return {k: dict(v) for k, v in self.docs.items()}

    def put(self, document, key, value):
        if self.put_failures:
            self.put_failures -= 1
            raise OSError("store write failed")
        self.puts.append((key, value))
        if key.startswith("blender/receipts/"):
            self.docs[bt.COMMAND_RECEIPT_SCHEMA][key] = value

    def delete(self, document, key):
        if self.delete_failures:
            self.delete_failures -= 1
            raise OSError("store delete failed")
        self.deleted.append(key)
        self.docs[bt.COMMAND_INTENT_SCHEMA].pop(key, None)


class DrainTests(unittest.TestCase):
    setUp = ts.ActionTests.setUp
    run_action = ts.ActionTests.run_action

    def drain(self, node):
        docs = {"command_intent": "i", "command_receipt": "r"}
        with unittest.mock.patch.object(self.target, "_open_node", return_value=(node, docs)):
            return self.target.drain_commands(self.context, "cache", "src")

    def intent(self, cid, **fields):
        return {"commandId": cid, "requestedBy": "nibu/hands", "action": "createObject", "objectType": "EMPTY", **fields}

    def test_malformed_ids_in_the_queue_never_wedge_the_drain(self):
        node = FakeNode({
            "blender/commands/a-list": self.intent(["x"]),
            "blender/commands/b-int": self.intent(7),
            "blender/commands/c-good": self.intent("good-1"),
        })
        receipts = self.drain(node)  # must not raise
        self.assertEqual(sorted(node.deleted), node.initial)
        self.assertEqual([r["status"] for r in receipts], ["denied", "denied", "accepted"])
        keys = [k for k, _ in node.puts]
        self.assertTrue(all(isinstance(k, str) and "[" not in k for k in keys), keys)
        self.assertIn("blender/receipts/good-1", keys)
        bad = [v for k, v in node.puts if k != "blender/receipts/good-1"]
        self.assertTrue(all("blender/commands/" in v["message"] for v in bad), [v["message"] for v in bad])

    def test_drain_seeds_receipted_from_persisted_receipts(self):
        old = {"blender/receipts/old-1": {"commandId": "old-1", "status": "accepted"}}
        node = FakeNode({"blender/commands/old-1": self.intent("old-1")}, old)
        receipts = self.drain(node)
        self.assertEqual(receipts[0]["status"], "denied")
        self.assertEqual(self.bpy.created, [])

    def test_reused_id_never_overwrites_the_original_receipt(self):
        node = FakeNode({"blender/commands/a": self.intent("dup-1"), "blender/commands/b": self.intent("dup-1")})
        self.drain(node)
        keys = [k for k, _ in node.puts]
        self.assertEqual(keys.count("blender/receipts/dup-1"), 1)
        self.assertEqual(dict(node.puts)["blender/receipts/dup-1"]["status"], "accepted")
        denial = dict(node.puts)["blender/receipts/dup-1.denied"]
        self.assertEqual(denial["status"], "denied")
        self.assertEqual(sorted(node.deleted), ["blender/commands/a", "blender/commands/b"])

    def test_a_mixed_key_intent_in_the_queue_ends_as_a_denied_receipt(self):
        # a store writer can mix key types; the drain has claimed the intent, so validate must not raise
        node = FakeNode({"blender/commands/a": {"commandId": "mixed-1", "requestedBy": "nibu/hands", "action": "createObject", 1: "a", "zz": "b"}})
        receipts = self.drain(node)
        self.assertEqual([r["status"] for r in receipts], ["denied"])
        self.assertEqual(node.puts[0][0], "blender/receipts/mixed-1")
        self.assertEqual(node.docs[bt.COMMAND_INTENT_SCHEMA], {})

    def test_parenting_an_object_to_itself_or_its_own_child_is_refused_before_any_undo_step(self):
        self.bpy.lamp.parent = self.bpy.mesh
        for target, parent in (("Cube", "Cube"), ("Cube", "Lamp")):  # Lamp is Cube's child
            receipt = self.run_action(action="setObjectParent", targetObjectName=target, parentObjectName=parent)
            self.assertEqual(receipt["status"], "failed", (target, parent))
            self.assertEqual(receipt["undoLabel"], "")
        self.assertEqual(self.bpy.undo.pushes, [])
        self.bpy.lamp.parent = None
        self.assertEqual(self.run_action(action="setObjectParent", targetObjectName="Lamp", parentObjectName="Cube")["status"], "accepted")
        self.assertEqual(len(self.bpy.undo.pushes), 1)

    # claim-first: an intent leaves the queue before it runs, so no failure can run it twice
    def test_the_intent_is_deleted_before_its_handler_runs(self):
        node = FakeNode({"blender/commands/a": self.intent("claim-1")})
        seen = []
        original = self.bpy.ops.object.empty_add
        self.bpy.ops.object.empty_add = lambda *a, **kw: (seen.append(list(node.deleted)), original(*a, **kw))[1]
        self.drain(node)
        self.assertEqual(seen, [["blender/commands/a"]])
        self.assertEqual(node.puts[0][0], "blender/receipts/claim-1")

    def test_a_failed_receipt_write_is_held_and_written_next_drain_and_the_intent_never_reruns(self):
        node = FakeNode({"blender/commands/a": self.intent("held-1")})
        node.put_failures = 1
        with self.assertRaises(OSError):
            self.drain(node)
        self.assertEqual(len(self.bpy.created), 1)
        self.assertEqual(node.docs[bt.COMMAND_INTENT_SCHEMA], {})
        self.assertEqual(node.puts, [])
        self.assertEqual(self.drain(node), [])  # nothing queued: it runs nothing and writes the held receipt
        self.assertEqual([k for k, _ in node.puts], ["blender/receipts/held-1"])  # not '.denied'
        self.assertEqual(node.puts[0][1]["status"], "accepted")
        self.assertEqual(len(self.bpy.created), 1)
        self.assertEqual(self.drain(node), [])
        self.assertEqual(len(node.puts), 1)  # written once

    def test_a_held_receipt_survives_a_second_failed_write(self):
        node = FakeNode({"blender/commands/a": self.intent("held-2")})
        node.put_failures = 2
        with self.assertRaises(OSError):
            self.drain(node)
        with self.assertRaises(OSError):
            self.drain(node)
        self.assertEqual(self.drain(node), [])
        self.assertEqual([k for k, _ in node.puts], ["blender/receipts/held-2"])
        self.assertEqual(len(self.bpy.created), 1)

    def test_a_fresh_target_on_the_same_node_runs_nothing_after_a_failed_write(self):
        node = FakeNode({"blender/commands/a": self.intent("fresh-1")})
        node.put_failures = 1
        with self.assertRaises(OSError):
            self.drain(node)
        fresh = bt.BrokkrBlenderTarget(self.bpy)
        docs = {"command_intent": "i", "command_receipt": "r"}
        with unittest.mock.patch.object(fresh, "_open_node", return_value=(node, docs)):
            self.assertEqual(fresh.drain_commands(self.context, "cache", "src"), [])
        self.assertEqual(len(self.bpy.created), 1)  # the intent is gone from the queue: nothing re-ran it

    def test_a_delete_that_raises_runs_nothing_and_leaves_the_intent_queued(self):
        node = FakeNode({"blender/commands/a": self.intent("keep-1")})
        node.delete_failures = 1
        with self.assertRaises(OSError):
            self.drain(node)
        self.assertEqual(self.bpy.created, [])
        self.assertEqual(node.puts, [])
        self.assertIn("blender/commands/a", node.docs[bt.COMMAND_INTENT_SCHEMA])
        receipts = self.drain(node)  # the retry claims and runs it
        self.assertEqual([r["status"] for r in receipts], ["accepted"])
        self.assertEqual(len(self.bpy.created), 1)


if __name__ == "__main__":
    unittest.main()
