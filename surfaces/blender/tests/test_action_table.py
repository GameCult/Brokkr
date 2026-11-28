"""The action table: the parity fixture, handler coverage, and the table's own load checks. No Blender."""
from __future__ import annotations

import copy
import json
import re
import unittest
from pathlib import Path
from unittest import mock

import test_scene_actions as ts

at = ts.at
bt = ts.bt
na = ts.bt.na
CASES = json.loads((Path(__file__).with_name("action_cases.json")).read_text(encoding="utf-8"))
HOST_FILE = json.loads((Path(__file__).parent / "fixtures" / "brokkr_host_fixture" / "brokkr_actions.json").read_text(encoding="utf-8"))
HOST_CASES = json.loads((Path(__file__).with_name("host_action_cases.json")).read_text(encoding="utf-8"))


def validate(action, fields):
    try:
        at.validate({"action": action, **fields})
    except at.IntentInvalid as error:
        return str(error)
    return "ok"


class HostTableTests(unittest.TestCase):
    """A host add-on's brokkr_actions.json adds rows; the same messages as for built-ins."""

    def charsets(self):
        return at.table()["charsets"]

    def host_file(self, **row):
        base = copy.deepcopy(HOST_FILE)
        base["actions"][0].update(row)
        return base

    def test_the_fixture_file_is_admitted(self):
        at.check_host(HOST_FILE, self.charsets())

    def wrong_cases(self):
        wrong = []
        for case in HOST_CASES:
            try:
                at.validate({"action": case["action"], **case["fields"]}, HOST_FILE["actions"])
                got = "ok"
            except at.IntentInvalid as error:
                got = str(error)
            if got != case["expect"]:
                wrong.append((case["action"], case["fields"], case["expect"], got))
        return wrong

    def test_every_host_case_yields_exactly_its_expected_message_or_ok(self):
        self.assertEqual(self.wrong_cases(), [])

    def test_a_mutant_that_skips_host_rows_or_lets_an_undeclared_field_through_fails_a_case(self):
        original = at.entry
        with mock.patch.object(at, "entry", lambda action, host=(): original(action)):
            self.assertTrue(self.wrong_cases())
        with mock.patch.object(at, "_fields", lambda *args: None):
            self.assertTrue(self.wrong_cases())

    def test_check_host_refuses_non_scalar_fields_bad_names_and_foreign_keys(self):
        field = {"name": "f", "type": "array", "items": {"type": "number", "minimum": 0, "maximum": 1}}
        for bad, why in (
            (self.host_file(fields=[field]), "array"),
            (self.host_file(fields=[{"name": "f", "type": "object"}]), "object"),
            (self.host_file(fields=[{"name": "f", "type": "any"}]), "any"),
            (self.host_file(name="undotted"), "undotted"),
            (self.host_file(name="Upper.case"), "uppercase"),
            (self.host_file(fields=[{"name": "f", "type": "string", "chars": "nope"}]), "charset"),
            (self.host_file(result="not an identifier"), "result"),
            (self.host_file(fields=[{"name": "f", "type": "number"}]), "unbounded"),
            ({**HOST_FILE, "envelope": []}, "envelope key"),
            ({**HOST_FILE, "charsets": {}}, "charsets key"),
            ({**HOST_FILE, "schema": at.SCHEMA}, "schema"),
        ):
            with self.assertRaises(at.TableInvalid, msg=why):
                at.check_host(bad, self.charsets())
        for key in ("note", "action", "commandId", "requestedBy", "schema"):  # Brokkr writes these: the operator would never receive the agent's value
            with self.assertRaises(at.TableInvalid, msg=key):
                at.check_host(self.host_file(fields=[{"name": key, "type": "string"}]), self.charsets())
        with self.assertRaises(at.TableInvalid):
            at.check_host(self.host_file(unknown=1), self.charsets())
        with self.assertRaises(at.TableInvalid):
            at.check_host(self.host_file(fields=[{"name": "a", "type": "string"}, {"name": "b", "type": "string", "only": {"field": "a", "in": ["x"]}}]), self.charsets())
        twice = copy.deepcopy(HOST_FILE)
        twice["actions"].append(copy.deepcopy(twice["actions"][0]))
        with self.assertRaises(at.TableInvalid):
            at.check_host(twice, self.charsets())

    def test_a_host_row_never_shadows_a_built_in(self):
        shadow = [{"name": "createObject", "doc": "", "changesScene": True, "editModeSafe": True, "fields": []}]
        self.assertIs(at.entry("createObject", shadow), at.entry("createObject"))
        self.assertEqual(at.entry("brokkr_host_fixture.report", HOST_FILE["actions"])["name"], "brokkr_host_fixture.report")
        self.assertIsNone(at.entry("brokkr_host_fixture.report"))
        self.assertTrue(all("." not in a["name"] for a in at.table()["actions"]))


class ParityFixtureTests(unittest.TestCase):
    """action_cases.json is also run by brokkr-ctl's actions.rs: one table, two interpreters, one set of messages."""

    def test_every_case_yields_exactly_its_expected_message_or_ok(self):
        wrong = [(c["action"], c["fields"], c["expect"], validate(c["action"], c["fields"]))
                 for c in CASES if validate(c["action"], c["fields"]) != c["expect"]]
        self.assertEqual(wrong, [])

    def test_the_fixture_covers_every_rule_kind_and_every_number_field(self):
        text = json.dumps(CASES)
        for needle in ("is required.", "has no field", "must be one of", "must be between", "must have at least", "must have at most",
                       "may contain only", "must start with one of", "may not contain", "applies only when", "Unsupported Blender"):
            self.assertIn(needle, text)
        for action in at.table()["actions"]:
            for field in action["fields"]:
                if field["type"] in ("number", "integer") or field.get("items", {}).get("type") == "number":
                    pins = [c for c in CASES if c["action"] == action["name"] and field["name"] in c["fields"]
                            and c["expect"].startswith(f"{field['name']}") and "must be between" in c["expect"]]
                    self.assertGreaterEqual(len(pins), 2, f"{action['name']}.{field['name']}: both bounds")
            self.assertTrue(any(c["action"] == action["name"] and c["expect"] == "ok" for c in CASES), action["name"])

    def test_validate_normalizes_null_to_absent_and_fills_defaults(self):
        normal = at.validate({"action": "createObject", "objectType": None, "location": None, "note": "n"})
        self.assertEqual(normal["objectType"], "EMPTY")
        self.assertEqual((normal["size"], normal["lightType"], normal["emptyDisplayType"]), (1, "POINT", "PLAIN_AXES"))
        self.assertNotIn("location", normal)
        self.assertEqual(normal["note"], "n")
        self.assertEqual(at.validate({"action": "setLight", "targetObjectName": "L"}).get("lightType"), None)  # no default: absent stays absent

    def test_a_mutant_validator_fails_the_fixture(self):
        """The fixture pins the rules: casefolding enums, widening a bound or letting bool pass as a number each break cases."""
        original = at._value

        def casefolded(spec, value, path):
            if "enum" in spec and isinstance(value, str):
                value = next((e for e in spec["enum"] if e.lower() == value.lower()), value)
            return original(spec, value, path)

        for mutant in (casefolded,):
            with mock.patch.object(at, "_value", mutant):
                self.assertNotEqual([c for c in CASES if validate(c["action"], c["fields"]) != c["expect"]], [])
        number = at._number

        def widened(spec, value, path):
            return number({**spec, "maximum": spec["maximum"] * 10 + 10}, value, path)

        def boolish(spec, value, path):
            return number(spec, int(value) if isinstance(value, bool) else value, path)

        for mutant in (widened, boolish):
            with mock.patch.object(at, "_number", mutant):
                self.assertNotEqual([c for c in CASES if validate(c["action"], c["fields"]) != c["expect"]], [], mutant.__name__)


class NormalizationTests(unittest.TestCase):
    def test_a_whole_float_for_an_integer_field_reaches_the_handler_as_an_int(self):
        normal = at.validate({"action": "renderStill", "outputPath": "a.png", "resolutionX": 1920.0, "resolutionY": 4.0})
        self.assertEqual((normal["resolutionX"], normal["resolutionY"]), (1920, 4))
        self.assertIs(type(normal["resolutionX"]), int)

    def test_validate_never_raises_whatever_the_document_holds(self):
        """A store writer outside brokkr-ctl can put anything in an intent; the drain has already claimed it, so a raise
        here would lose the intent without a receipt. Every hostile shape ends as ok or IntentInvalid."""
        hostile = [
            {"action": "createObject", 1: "a", "zz": "b"},
            {"action": "createObject", (1, 2): 1, None: 2, "zz": 3},
            {"action": "createNodeGroup", "treeKey": "G", "interface": [{1: "a", "name": "x", "inOut": "INPUT", "type": "Int"}]},
            {"action": "createNodeGroup", "treeKey": "G", "interface": [{"inOut": "INPUT", "name": "x", "type": "Int", 5: 6, None: 7}]},
            {"action": ["createObject"]}, {"action": {"a": 1}}, {"action": None}, {"action": 7}, {},
            {"action": "createObject", "location": [10 ** 400, float("nan"), float("inf")]},
            {"action": "renderStill", "outputPath": b"bytes", "resolutionX": 10 ** 400},
            {"action": "renderStill", "outputPath": "a.png", "resolutionX": float("inf")},
            {"action": "addNode", "treeKey": "G", "id": "a", "blIdname": "ShaderNodeMath", "properties": {1: 2, (3,): 4}},
            {"action": "createObject", "objectType": ["MESH"]}, {"action": "createObject", "objectType": {"a": 1}},
            {"action": "setObjectCustomProperty", "targetObjectName": "c", "value": object()},
        ]
        for command in hostile:
            try:
                at.validate(command)
            except at.IntentInvalid:
                pass
            except Exception as error:  # noqa: BLE001
                self.fail(f"{command!r} raised {error!r}")


class HandlerCoverageTests(unittest.TestCase):
    def test_each_table_action_resolves_to_exactly_one_handler_and_each_handler_has_an_entry(self):
        names = [a["name"] for a in at.table()["actions"]]
        self.assertEqual(len(names), len(set(names)))
        target = bt.BrokkrBlenderTarget
        for name in names:
            owners = [owner for owner in (target, na.NodeActions) if hasattr(owner, "_" + name)]
            self.assertEqual(len(owners), 1, f"{name}: handlers {owners}")
        camel = re.compile(r"_[a-z]+[A-Z][A-Za-z0-9]*")  # every other private name of both classes is snake_case
        handlers = {n[1:] for owner in (target, na.NodeActions) for n in vars(owner) if camel.fullmatch(n)} | {"look"}
        self.assertEqual(sorted(handlers - set(names)), [], "a handler without a table entry")
        self.assertEqual(sorted(set(names) - handlers), [], "a table entry without a handler")

    def test_node_socket_types_are_the_tables(self):
        spec = next(a for a in at.table()["actions"] if a["name"] == "createNodeGroup")
        interface = next(f for f in spec["fields"] if f["name"] == "interface")
        kinds = next(p for p in interface["items"]["properties"] if p["name"] == "type")["enum"]
        self.assertEqual(sorted(kinds), sorted(na.SOCKET_TYPES))

    def test_removing_an_entry_makes_the_action_unsupported(self):
        trimmed = copy.deepcopy(at.table())
        trimmed["actions"] = [a for a in trimmed["actions"] if a["name"] != "deleteObject"]
        with mock.patch.object(at, "table", return_value=trimmed), mock.patch.object(at, "_by_name", return_value={a["name"]: a for a in trimmed["actions"]}):
            self.assertEqual(validate("deleteObject", {"targetObjectName": "c"}), "Unsupported Blender command action: deleteObject")

    def test_undo_and_edit_mode_classes_are_the_tables(self):
        rows = {a["name"]: a for a in at.table()["actions"]}
        self.assertEqual(sorted(n for n, a in rows.items() if not a["changesScene"]), ["exportGltf", "look", "renderStill"])
        self.assertEqual(sorted(n for n, a in rows.items() if a["editModeSafe"]), ["look", "renderStill"])


class TableCheckTests(unittest.TestCase):
    def table(self):
        return copy.deepcopy(at.table())

    def test_an_unbounded_number_field_is_refused_at_load(self):
        broken = self.table()
        del next(f for a in broken["actions"] for f in a["fields"] if f["name"] == "lens")["maximum"]
        with self.assertRaisesRegex(at.TableInvalid, "lens.*maximum"):
            at.check_table(broken)
        broken = self.table()
        del next(f for a in broken["actions"] if a["name"] == "createObject" for f in a["fields"] if f["name"] == "location")["items"]["minimum"]
        with self.assertRaisesRegex(at.TableInvalid, "minimum"):
            at.check_table(broken)

    def test_an_only_naming_a_missing_field_is_refused(self):
        broken = self.table()
        next(f for a in broken["actions"] for f in a["fields"] if f["name"] == "lightType" and "only" in f)["only"]["field"] = "nope"
        with self.assertRaisesRegex(at.TableInvalid, "only"):
            at.check_table(broken)

    def test_an_unknown_charset_is_refused(self):
        broken = self.table()
        next(f for a in broken["actions"] for f in a["fields"] if f.get("chars") == "key")["chars"] = "nope"
        with self.assertRaisesRegex(at.TableInvalid, "charset"):
            at.check_table(broken)

    def test_a_default_that_breaks_its_own_field_is_refused(self):
        broken = self.table()
        next(f for a in broken["actions"] for f in a["fields"] if f["name"] == "objectType")["default"] = "TEXT"
        with self.assertRaisesRegex(at.TableInvalid, "default"):
            at.check_table(broken)

    def test_a_bound_that_prints_differently_in_python_and_rust_is_refused(self):
        broken = self.table()
        next(f for a in broken["actions"] for f in a["fields"] if f["name"] == "clipStart")["minimum"] = 1e-7
        with self.assertRaisesRegex(at.TableInvalid, "plain digits"):
            at.check_table(broken)


class AdmissionTests(unittest.TestCase):
    setUp = ts.ActionTests.setUp
    run_action = ts.ActionTests.run_action

    def test_a_table_refusal_is_denied_pushes_no_undo_step_and_calls_no_operator(self):
        for fields in ({"action": "createObject", "bogus": 1}, {"action": "createObject", "objectType": "mesh"},
                       {"action": "renderStill", "outputPath": "a.png", "resolutionX": 2},
                       {"action": "setObjectTransform", "objectName": "Cube", "location": [0, 0, 1]}):
            receipt = self.run_action(**fields)
            self.assertEqual(receipt["status"], "denied", fields)
            self.assertEqual(receipt["undoLabel"], "")
        self.assertEqual((self.bpy.created, self.bpy.undo.pushes, self.bpy.rendered), ([], [], []))
        self.assertEqual(self.bpy.mesh.__dict__.get("location"), None)

    def test_the_unknown_action_message_and_the_order_of_admission(self):
        self.assertEqual(self.run_action(action="runPython")["message"], "Unsupported Blender command action: runPython")
        self.bpy.mesh.mode = "EDIT"
        receipt = self.run_action(action="createObject", objectType="mesh")  # invalid fields are named before the mode
        self.assertNotIn("Edit Mode", receipt["message"])
        receipt = self.run_action(action="createObject", objectType="EMPTY")
        self.assertIn("Edit Mode", receipt["message"])

    def test_defaults_reach_the_handler(self):
        self.assertEqual(self.run_action(action="createObject", objectType="MESH")["status"], "accepted")
        self.assertEqual(self.bpy.created[-1][1]["size"], 1.0)
        self.assertEqual(self.run_action(action="createObject", objectType="LIGHT")["status"], "accepted")
        self.assertEqual(self.bpy.created[-1][1]["type"], "POINT")


if __name__ == "__main__":
    unittest.main()
