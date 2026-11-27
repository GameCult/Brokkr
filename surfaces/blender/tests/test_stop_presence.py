"""Stop and presence: one human control turns the sink off and receipts every pending intent as stopped;
the panel's agent activity is derived from receipts. A fake bpy and a fake node database; no Blender.
"""
from __future__ import annotations

import re
import tempfile
import types
import unittest
import unittest.mock
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path

import test_agent_turn as tat
import test_scene_actions as ts
import test_addon_ui as ui

bt = ts.bt
NS = types.SimpleNamespace
addon = ui.addon
BRIDGE = Path(bt.__file__).parent
DOCS = {"command_intent": "i", "command_receipt": "r"}


class StopFixture(unittest.TestCase):
    setUp = ts.ActionTests.setUp
    run_action = ts.ActionTests.run_action
    intent = tat.DrainTests.intent

    def patched(self, node):
        patch = unittest.mock.patch.object(self.target, "_open_node", return_value=(node, DOCS))
        patch.start()
        self.addCleanup(patch.stop)


class StopPendingTests(StopFixture):
    def queue(self):
        return tat.FakeNode({f"blender/commands/{n}": self.intent(n, requestedBy=who)
                             for n, who in (("q-1", "nibu/hands"), ("q-2", "nibu/hands"), ("q-3", "nibu/soul"))})

    def test_stop_receipts_every_pending_intent(self):
        node = self.queue()
        self.patched(node)
        stopped = self.target.stop_pending("stopped by the operator", "cache", "src")
        self.assertEqual(stopped, 3)
        receipts = dict(node.puts)
        self.assertEqual(sorted(receipts), [f"blender/receipts/q-{n}" for n in (1, 2, 3)])
        for key, receipt in receipts.items():
            self.assertEqual(receipt["status"], "stopped", key)
            self.assertIn("stopped by the operator", receipt["message"])
            self.assertEqual(receipt["undoLabel"], "")
            self.assertEqual(receipt["action"], "createObject")
        self.assertEqual(receipts["blender/receipts/q-3"]["requestedBy"], "nibu/soul")
        self.assertEqual(sorted(node.deleted), sorted(node.docs[bt.COMMAND_INTENT_SCHEMA]))
        self.assertEqual(self.bpy.created, [])  # none dispatched
        self.assertEqual(self.bpy.undo.pushes, [])

    def test_every_intent_is_receipted_before_it_is_deleted(self):
        node = self.queue()
        events = []
        node.put = lambda document, key, value: events.append(("put", key))
        node.delete = lambda document, key: events.append(("delete", key))
        self.patched(node)
        self.target.stop_pending("stopped by the operator", "cache", "src")
        for n in (1, 2, 3):
            self.assertLess(events.index(("put", f"blender/receipts/q-{n}")),
                            events.index(("delete", f"blender/commands/q-{n}")))

    def test_a_failed_receipt_write_leaves_the_intent_queued(self):
        node = self.queue()

        def put(document, key, value):
            raise OSError("disk full")
        node.put = put
        self.patched(node)
        with self.assertRaises(OSError):
            self.target.stop_pending("stopped by the operator", "cache", "src")
        self.assertEqual(node.deleted, [])  # no silent delete

    def test_a_stopped_id_is_spent_and_a_reused_id_keeps_its_original_receipt(self):
        old = {"blender/receipts/q-1": {"commandId": "q-1", "status": "accepted"}}
        node = tat.FakeNode({"blender/commands/a": self.intent("q-1"), "blender/commands/b": self.intent("q-2")}, old)
        self.patched(node)
        self.target.stop_pending("stopped by the operator", "cache", "src")
        keys = [k for k, _ in node.puts]
        self.assertNotIn("blender/receipts/q-1", keys)  # write-once: the accepted receipt stands
        self.assertIn("blender/receipts/q-1.stopped", keys)
        self.assertIn("blender/receipts/q-2", keys)
        later = self.run_action(action="createObject", objectType="EMPTY", commandId="q-2")
        self.assertEqual(later["status"], "denied")  # the sender resends under a new id
        self.assertEqual(self.bpy.created, [])

    def test_a_malformed_id_is_receipted_under_a_fresh_key_naming_the_queue_key(self):
        node = tat.FakeNode({"blender/commands/odd": self.intent(["x"])})
        self.patched(node)
        self.target.stop_pending("stopped by the operator", "cache", "src")
        ((key, receipt),) = node.puts
        self.assertNotIn("[", key)
        self.assertEqual(receipt["status"], "stopped")
        self.assertIn("blender/commands/odd", receipt["message"])
        self.assertEqual(node.deleted, ["blender/commands/odd"])

    def test_stop_with_nothing_pending_writes_nothing(self):
        node = tat.FakeNode({})
        self.patched(node)
        self.assertEqual(self.target.stop_pending("stopped by the operator", "cache", "src"), 0)
        self.assertEqual((node.puts, node.deleted), ([], []))

    def test_server_stop_and_start_receipt_with_their_own_reasons(self):
        node = self.queue()
        self.target._node, self.target._documents = node, DOCS
        self.target._server = NS(stop=lambda: None)
        self.target.stop_server()
        self.assertEqual({v["status"] for _, v in node.puts}, {"stopped"})
        self.assertTrue(all("server stopped" in v["message"] for _, v in node.puts))
        self.assertEqual(len(node.deleted), 3)

    def test_start_server_receipts_stale_intents(self):
        node = self.queue()
        self.patched(node)
        with unittest.mock.patch.object(bt, "_load_cultmesh", side_effect=RuntimeError("stop here")):
            with self.assertRaises(RuntimeError):
                self.target.start_server("cache", "src", "127.0.0.1", 0, 10, 1 << 20)
        self.assertEqual({v["status"] for _, v in node.puts}, {"stopped"})
        self.assertTrue(all("server started" in v["message"] for _, v in node.puts))
        self.assertEqual(len(node.deleted), 3)


class DrainLimitTests(StopFixture):
    def test_a_limited_drain_runs_that_many_and_leaves_the_rest_queued_for_stop(self):
        node = tat.FakeNode({f"blender/commands/{n}": self.intent(n) for n in ("b-1", "b-2", "b-3")})
        node.delete = lambda document, key: (node.deleted.append(key), node.docs[bt.COMMAND_INTENT_SCHEMA].pop(key))
        self.patched(node)
        receipts = self.target.drain_commands(self.context, "cache", "src", limit=1)
        self.assertEqual([r["commandId"] for r in receipts], ["b-1"])
        self.assertEqual(node.deleted, ["blender/commands/b-1"])
        self.target.stop_pending("stopped by the operator", "cache", "src")
        stopped = {v["commandId"]: v["status"] for _, v in node.puts}
        self.assertEqual(stopped, {"b-1": "accepted", "b-2": "stopped", "b-3": "stopped"})
        self.assertEqual(len(self.bpy.created), 1)


class SnapshotTests(StopFixture):
    def test_the_snapshot_carries_the_sink_toggle(self):
        self.bpy.data = NS(objects=[], scenes=[], materials=[], images=[], collections=[], filepath="")
        self.bpy.app = NS(version=(5, 3, 0))
        context = NS(selected_objects=[], active_object=None, scene=self.bpy.scene, mode="OBJECT")
        for enabled in (True, False):
            self.assertIs(self.target.capture_snapshot(context, enabled)["agentCommandsEnabled"], enabled)


def receipt(agent, action, status, minutes_ago=0, note="", undo="", key="k"):
    when = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    return {"commandId": key, "requestedBy": agent, "action": action, "status": status, "note": note,
            "undoLabel": undo, "observedAt": when.isoformat(), "message": ""}


class PresenceTests(StopFixture):
    def test_active_agents_are_distinct_requesters_in_the_last_five_minutes(self):
        self.target.note_receipt(receipt("nibu/hands", "createObject", "accepted", 1))
        self.target.note_receipt(receipt("nibu/hands", "addNode", "accepted", 2))
        self.target.note_receipt(receipt("nibu/soul", "selectObject", "stopped", 4))
        self.target.note_receipt(receipt("nibu/eyes", "selectObject", "accepted", 6))
        self.assertEqual(self.target.active_agents(), ["nibu/hands", "nibu/soul"])

    def test_recent_receipts_are_the_last_eight_newest_first(self):
        for n in range(12):
            self.target.note_receipt(receipt("nibu/hands", f"a{n}", "accepted", key=f"k{n}"))
        self.assertEqual([r["action"] for r in self.target.recent_receipts()], [f"a{n}" for n in range(11, 3, -1)])

    def test_publish_receipt_and_stop_both_fill_the_display_cache(self):
        node = tat.FakeNode({"blender/commands/s-1": self.intent("s-1")})
        self.patched(node)
        self.target.publish_receipt("cache", "src", receipt("nibu/hands", "createObject", "accepted", key="p-1"))
        self.target.stop_pending("stopped by the operator", "cache", "src")
        self.assertEqual({r["commandId"]: r["status"] for r in self.target.recent_receipts()},
                         {"p-1": "accepted", "s-1": "stopped"})

    def test_first_load_rebuilds_the_cache_from_the_node_once(self):
        stored = {f"blender/receipts/{n}": receipt("nibu/hands", "createObject", "accepted", n, key=f"n{n}")
                  for n in range(1, 4)}
        node = tat.FakeNode({}, stored)
        self.patched(node)
        self.target.load_recent_receipts("cache", "src")
        self.assertEqual([r["commandId"] for r in self.target.recent_receipts()], ["n1", "n2", "n3"])
        node.docs[bt.COMMAND_RECEIPT_SCHEMA]["blender/receipts/x"] = receipt("a/b", "x", "accepted", key="x")
        self.target.load_recent_receipts("cache", "src")
        self.assertEqual(len(self.target.recent_receipts()), 3)  # loaded once

    def test_loading_after_receipts_were_noted_lists_each_receipt_once(self):
        stored = {"blender/receipts/n1": receipt("nibu/hands", "createObject", "accepted", 1, key="n1")}
        node = tat.FakeNode({}, stored)
        self.patched(node)
        self.target.note_receipt(stored["blender/receipts/n1"])  # written by this session before the first draw
        self.target.load_recent_receipts("cache", "src")
        self.assertEqual([r["commandId"] for r in self.target.recent_receipts()], ["n1"])

    def test_many_agents_inside_the_window_are_all_active_beyond_eight_receipts(self):
        for n in range(20):
            self.target.note_receipt(receipt(f"nibu/a{n}", "createObject", "accepted", 1, key=f"m{n}"))
        self.assertEqual(len(self.target.active_agents()), 20)

    def test_a_receipt_time_without_a_zone_is_read_as_utc(self):
        fresh = receipt("nibu/naive", "createObject", "accepted", 1)
        fresh["observedAt"] = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
        self.target.note_receipt(fresh)
        self.assertEqual(self.target.active_agents(), ["nibu/naive"])

    def test_pending_reads_zero_the_moment_stop_returns(self):
        node = tat.FakeNode({"blender/commands/a": self.intent("a-1"), "blender/commands/b": self.intent("b-1")})
        self.patched(node)
        self.assertEqual(self.target.count_pending("cache", "src"), 2)
        self.target.stop_pending("stopped by the operator", "cache", "src")
        self.assertEqual(self.target.pending_count, 0)

    def test_pending_count_comes_from_the_node(self):
        node = tat.FakeNode({"blender/commands/a": self.intent("a"), "blender/commands/b": self.intent("b")})
        self.patched(node)
        self.assertEqual(self.target.count_pending("cache", "src"), 2)


class PanelAndOperatorTests(unittest.TestCase):
    def setUp(self):
        self.target = bt.BrokkrBlenderTarget(NS(path=NS(abspath=lambda p: p)))
        addon._target = self.target
        self.addCleanup(lambda: setattr(addon, "_target", None))
        self.prefs = unittest.mock.MagicMock(auto_drain_commands=True, cultmesh_cache_path="cache",
                                             cultlib_py_src="src", debug_mirror_root="", broker_uri="b")
        self.context = NS(preferences=NS(addons={"brokkr_addon": NS(preferences=self.prefs)}))

    def test_stop_agents_turns_the_sink_off_and_receipts_the_queue(self):
        node = tat.FakeNode({"blender/commands/a": {"commandId": "a-1", "requestedBy": "x/y", "action": "createObject"}})
        with unittest.mock.patch.object(self.target, "_open_node", return_value=(node, DOCS)):
            operator = addon.BROKKR_OT_stop_agents()
            result = operator.execute(self.context)
        self.assertEqual(result, {"FINISHED"})
        self.assertFalse(self.prefs.auto_drain_commands)
        self.assertEqual([v["status"] for _, v in node.puts], ["stopped"])
        self.assertIn("stopped by the operator", node.puts[0][1]["message"])

    def test_stop_agents_is_registered_and_first_in_the_panel(self):
        self.assertIn(addon.BROKKR_OT_stop_agents, addon.classes)
        layout = unittest.mock.MagicMock()
        panel = addon.BROKKR_PT_status()
        panel.layout = layout
        panel.draw(self.context)
        first = [c for c in layout.mock_calls if c[0] == "operator" or c[0].endswith(".operator")][0]
        self.assertEqual(first.args[0], "brokkr.stop_agents")

    def test_the_sink_preference_defaults_off_and_says_only_the_operator_turns_it_on(self):
        prop = addon.BrokkrPreferences.__annotations__["auto_drain_commands"]
        self.assertIs(prop.kwargs["default"], False)
        self.assertIn("operator", prop.kwargs["description"].lower())
        self.assertTrue(callable(prop.kwargs.get("update")))  # the stored snapshot follows the toggle

    def test_toggling_the_sink_republishes_the_stored_snapshot_once_a_node_is_open(self):
        update = addon.BrokkrPreferences.__annotations__["auto_drain_commands"].kwargs["update"]
        addon.bpy.context = NS()
        with unittest.mock.patch.object(self.target, "publish_snapshot") as publish:
            update(self.prefs, None)
            publish.assert_not_called()  # nothing has opened a node: no snapshot to correct
            self.target._node = object()
            self.prefs.auto_drain_commands = False
            update(self.prefs, None)
        self.assertEqual(publish.call_args.args[-1], False)

    def test_the_agents_section_lists_agents_pending_and_receipts(self):
        self.target.note_receipt(receipt("nibu/hands", "createObject", "accepted", 1, note="a cube",
                                         undo="Brokkr nibu/hands: createObject abcd1234"))
        self.target.note_receipt(receipt("nibu/soul", "setLight", "stopped", 2))
        self.target.pending_count = 3
        self.target._receipts_loaded = True
        layout = unittest.mock.MagicMock()
        panel = addon.BROKKR_PT_status()
        panel.layout = layout
        panel.draw(self.context)
        texts = [str(c.kwargs.get("text", "")) for c in layout.mock_calls if c.kwargs]
        joined = "\n".join(texts)
        self.assertIn("Agents", joined)
        agents_at = [i for i, c in enumerate(layout.mock_calls) if c.kwargs.get("text") == "Agents"][0]
        first_sync = [i for i, c in enumerate(layout.mock_calls) if c.args[:1] == ("brokkr.publish_object_sync",)][0]
        first_other = [i for i, c in enumerate(layout.mock_calls) if str(c.kwargs.get("text", "")).startswith("Provider")][0]
        self.assertLess(agents_at, first_other)  # directly under Stop agents, above everything else
        self.assertLess(agents_at, first_sync)
        self.assertIn("nibu/hands", joined)
        self.assertIn("nibu/soul setLight stopped", joined)
        self.assertIn("nibu/hands createObject accepted", joined)
        self.assertIn("a cube", joined)
        self.assertIn("Brokkr nibu/hands: createObject abcd1234", joined)
        self.assertRegex(joined, r"Pending: 3")
        self.assertNotIn("Last receipt", joined)


class TimerTests(unittest.TestCase):
    def setUp(self):
        self.target = bt.BrokkrBlenderTarget(NS(path=NS(abspath=lambda p: p)))
        addon._target = self.target
        self.addCleanup(lambda: setattr(addon, "_target", None))
        self.prefs = NS(auto_drain_commands=True, cultmesh_cache_path="c", cultlib_py_src="s", debug_mirror_root="",
                        import_dir="", output_dir="")
        patch = unittest.mock.patch.object(addon, "_redraw")
        self.redraws = patch.start()
        self.addCleanup(patch.stop)
        addon.bpy.context = NS(preferences=NS(addons=NS(get=lambda name: NS(preferences=self.prefs))))
        self.drains, self.counts, self.stops = [], [], []
        self.ran = 0
        self.target.drain_commands = lambda *a, **k: self.drains.append(k) or [1] * self.ran
        self.target.count_pending = lambda *a: self.counts.append(a) or 0
        self.target.stop_pending = lambda *a: self.stops.append(a) or 0
        self.target.configure_action_dirs = lambda *a: None
        self.target._node = object()

    def test_the_timer_drains_one_intent_per_tick_so_stop_lands_between_them(self):
        self.ran = 1
        interval = addon._auto_drain_commands()
        self.assertEqual(self.drains[0].get("limit"), 1)
        self.assertLess(interval, 0.22)  # more may be queued: come back soon (bound: geometric mean of the 0.05 shipped and the 1.0 idle reading)

    def test_an_empty_tick_goes_back_to_the_idle_interval(self):
        self.ran = 0
        self.assertEqual(addon._auto_drain_commands(), 1.0)

    def test_with_the_sink_on_the_timer_keeps_the_pending_count_moving(self):
        addon._auto_drain_commands()
        self.assertEqual(len(self.counts), 1)

    def test_with_the_sink_off_every_arriving_intent_is_answered_stopped_not_queued(self):
        self.prefs.auto_drain_commands = False
        self.ran = 1
        self.assertEqual(addon._auto_drain_commands(), 1.0)
        self.assertEqual(self.drains, [])
        self.assertEqual([call[0] for call in self.stops], ["agent commands are off"])

    def test_with_the_sink_on_and_no_node_open_the_timer_still_drains(self):
        self.target._node = None
        self.ran = 1
        addon._auto_drain_commands()
        self.assertEqual(len(self.drains), 1)

    def test_with_the_sink_off_and_an_existing_store_a_closed_node_still_answers_stopped(self):
        self.prefs.auto_drain_commands = False
        self.target._node = None
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "node.ccmp"
            store.write_bytes(b"")
            self.prefs.cultmesh_cache_path = str(store)
            addon._auto_drain_commands()
        self.assertEqual([call[0] for call in self.stops], ["agent commands are off"])

    def test_an_idle_session_creates_no_store_and_answers_nothing(self):
        self.prefs.auto_drain_commands = False
        self.target._node = None
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "node.ccmp"
            self.prefs.cultmesh_cache_path = str(store)
            addon._auto_drain_commands()
            self.assertFalse(store.exists())
        self.assertEqual((self.stops, self.drains, self.counts), ([], [], []))


class NoPreferenceWritesTests(unittest.TestCase):
    def test_no_action_writes_preferences(self):
        # the sink toggle is the human's: no intent or action code reaches add-on preferences
        for name in ("scene_actions.py", "node_actions.py", "blender_target.py"):
            source = (BRIDGE / name).read_text(encoding="utf-8")
            self.assertEqual(re.findall(r"[.]preferences\b|\bprefs\b", source), [], name)


if __name__ == "__main__":
    unittest.main()
