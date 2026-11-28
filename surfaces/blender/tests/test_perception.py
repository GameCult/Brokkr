"""Perception: look captures her 3D view, the snapshot carries her Edit Mode selection, a session id and
human-edit sequences. A fake bpy, a fake bmesh and fake depsgraphs; no Blender.
"""
from __future__ import annotations

import contextlib
import inspect
import os
import re
import sys
import types
import unittest
import unittest.mock
from pathlib import Path

import test_scene_actions as ts
import test_addon_ui as ui

bt = ts.bt
NS = types.SimpleNamespace
addon = ui.addon
BRIDGE = Path(bt.__file__).parent
PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 32


def area(kind, width, height, name=None):
    return NS(type=kind, width=width, height=height, name=name or kind,
              regions=[NS(type="HEADER"), NS(type="WINDOW", width=width, height=height)])


def window(*areas):
    return NS(screen=NS(areas=list(areas)))


class Element:
    def __init__(self, selected, fake):
        self._select, self._fake = selected, fake

    @property
    def select(self):
        self._fake.touched += 1  # every look at an element's flag costs a Python call in the real thing
        return self._select


class Elements:
    """A lazy sequence: a million of them without a million objects."""
    def __init__(self, fake, flags):
        self.fake, self.flags = fake, flags

    def __iter__(self):
        for flag in self.flags:
            yield Element(flag, self.fake)


class FakeBmesh:
    """bmesh.from_edit_mesh(mesh) -> verts, edges, faces that carry .select. The mesh carries
    total_vert_sel and friends, as Mesh does in Edit Mode; a test may set them apart from the flags."""
    def __init__(self, meshes):
        self.meshes = meshes
        self.reads = 0
        self.touched = 0
        self.totals = None  # override: (verts, edges, faces) the mesh claims

    def from_edit_mesh(self, mesh):
        self.reads += 1
        verts, edges, faces = self.meshes[id(mesh)]
        counts = self.totals or tuple(sum(1 for f in kind if f) for kind in (verts, edges, faces))
        mesh.total_vert_sel, mesh.total_edge_sel, mesh.total_face_sel = counts
        return NS(verts=Elements(self, verts), edges=Elements(self, edges), faces=Elements(self, faces))


class PerceptionFixture(unittest.TestCase):
    """The scene fixture plus a window with a 3D view, a screenshot operator and a bmesh."""
    run_action = ts.ActionTests.run_action

    def setUp(self):
        ts.ActionTests.setUp(self)
        self.view = area("VIEW_3D", 1574, 888)
        self.windows = [window(area("PROPERTIES", 300, 900), self.view, area("TIMELINE", 1600, 100))]
        self.stack, self.shots, self.shot_result, self.shot_writes = [], [], {"FINISHED"}, True
        bpy = self.bpy
        bpy.context.window_manager.windows = self.windows
        bpy.context.temp_override = self.override
        bpy.ops.screen = NS(screenshot_area=self.screenshot)
        bpy.mesh_data = NS(name="CubeMesh", vertices=[], edges=[], polygons=[], uv_layers=[], shape_keys=None)
        bpy.mesh.data = bpy.mesh_data
        bpy.mesh.mode = "OBJECT"
        self.bmesh = FakeBmesh({id(bpy.mesh_data): ([True, False, True], [False, True], [False])})
        patch = unittest.mock.patch.dict(sys.modules, {"bmesh": self.bmesh})
        patch.start()
        self.addCleanup(patch.stop)
        bpy.data.scenes = [bpy.scene]

    @contextlib.contextmanager
    def override(self, **kw):
        self.stack.append(kw)
        try:
            yield
        finally:
            self.stack.pop()

    def screenshot(self, mode, undo, filepath):
        assert (mode, undo) == ("EXEC_DEFAULT", False)  # operators run with undo off
        self.shots.append((dict(self.stack[-1]) if self.stack else None, filepath))
        if self.shot_writes:
            Path(filepath).write_bytes(PNG)
        return self.shot_result

    def look(self, **command):
        return self.run_action(action="look", **command)

    def look_dir(self):
        return self.root / "out" / "look"


class LookTests(PerceptionFixture):
    def test_look_is_a_read_action(self):
        receipt = self.look(commandId="look-0001")
        self.assertEqual(receipt["status"], "accepted", receipt["message"])
        self.assertEqual(self.bpy.undo.pushes, [])  # reads push no undo step
        self.assertEqual(receipt["undoLabel"], "")
        self.assertEqual(Path(receipt["lookPath"]), self.look_dir() / "look-0001.png")
        self.assertEqual((self.look_dir() / "look-0001.png").read_bytes(), PNG)
        self.assertEqual(self.bpy.created, [])

    def test_other_receipts_carry_an_empty_look_path(self):
        self.assertEqual(self.run_action(action="createObject", objectType="EMPTY")["lookPath"], "")

    def test_look_captures_only_the_largest_3d_view_and_its_window_region(self):
        # the capture is scoped to one area's WINDOW region: that is what keeps the desktop and every
        # other Blender area out of the picture
        small = area("VIEW_3D", 400, 300)
        big = area("VIEW_3D", 1600, 900)
        second = window(area("OUTLINER", 3000, 3000), small)
        self.windows.append(second)
        self.windows[0].screen.areas.append(big)
        self.look()
        override, path = self.shots[0]
        self.assertIs(override["area"], big)
        self.assertIs(override["window"], self.windows[0])
        self.assertEqual((override["region"].type, override["region"].width), ("WINDOW", 1600))
        self.assertEqual(len(self.shots), 1)

    def test_look_in_a_second_window_uses_that_window(self):
        only = area("VIEW_3D", 800, 600)
        self.windows[0].screen.areas.remove(self.view)
        self.windows.append(window(only))
        self.look()
        self.assertIs(self.shots[0][0]["window"], self.windows[1])
        self.assertIs(self.shots[0][0]["area"], only)

    def test_look_without_a_3d_view_is_refused_and_captures_nothing(self):
        self.windows[0].screen.areas.remove(self.view)
        receipt = self.look()
        self.assertEqual(receipt["status"], "failed")
        self.assertIn("3D", receipt["message"])
        self.assertEqual((self.shots, receipt["lookPath"]), ([], ""))
        self.assertFalse(self.look_dir().exists())
        self.assertEqual(self.bpy.undo.pushes, [])

    def test_look_without_an_output_directory_is_refused(self):
        self.target.configure_action_dirs(str(self.root / "in"), "")
        receipt = self.look()
        self.assertEqual(receipt["status"], "failed")
        self.assertIn("output", receipt["message"])
        self.assertEqual(self.shots, [])

    def test_a_cancelled_or_unwritten_capture_is_a_failed_receipt_with_no_path(self):
        self.shot_result = {"CANCELLED"}
        receipt = self.look(commandId="look-c1")
        self.assertEqual((receipt["status"], receipt["lookPath"]), ("failed", ""))
        self.shot_result, self.shot_writes = {"FINISHED"}, False
        receipt = self.look(commandId="look-c2")
        self.assertEqual((receipt["status"], receipt["lookPath"]), ("failed", ""))

    def test_look_works_in_edit_mode_and_leaves_her_mode_alone(self):
        self.bpy.mesh.mode = "EDIT"
        receipt = self.look()
        self.assertEqual(receipt["status"], "accepted", receipt["message"])
        self.assertEqual(self.bpy.mesh.mode, "EDIT")
        self.assertEqual(self.run_action(action="createObject", objectType="EMPTY")["status"], "denied")

    def test_look_prunes_to_twenty(self):
        # look-files-are-scratch: the newest twenty files stay, the capture just taken among them
        self.look_dir().mkdir(parents=True)
        for n in range(30):
            old = self.look_dir() / f"old-{n:02d}.png"
            old.write_bytes(PNG)
            os.utime(old, (1_000_000 + n, 1_000_000 + n))
        receipt = self.look(commandId="look-new")
        kept = sorted(p.name for p in self.look_dir().iterdir())
        self.assertEqual(len(kept), 20, kept)
        self.assertIn("look-new.png", kept)
        self.assertEqual([k for k in kept if k != "look-new.png"], [f"old-{n:02d}.png" for n in range(11, 30)])  # the newest 19 of the old
        self.assertTrue(Path(receipt["lookPath"]).is_file())

    def test_the_pruning_below_the_cap_removes_nothing(self):
        for n in range(19):
            self.look(commandId=f"look-{n:03d}")
        self.assertEqual(len(list(self.look_dir().iterdir())), 19)
        self.look(commandId="look-last")
        self.assertEqual(len(list(self.look_dir().iterdir())), 20)

    def test_pruning_touches_only_png_files_directly_inside_look(self):
        self.look_dir().mkdir(parents=True)
        (self.root / "out" / "keep.png").write_bytes(PNG)
        (self.look_dir() / "notes.txt").write_text("x")
        (self.look_dir() / "dir.png").mkdir()
        for n in range(25):
            f = self.look_dir() / f"old-{n:02d}.png"
            f.write_bytes(PNG)
            os.utime(f, (1_000_000 + n, 1_000_000 + n))
        self.look()
        self.assertTrue((self.root / "out" / "keep.png").exists())
        self.assertTrue((self.look_dir() / "notes.txt").exists())
        self.assertTrue((self.look_dir() / "dir.png").is_dir())
        self.assertEqual(len([p for p in self.look_dir().iterdir() if p.suffix == ".png" and p.is_file()]), 20)

    def test_a_refused_look_prunes_nothing(self):
        self.look_dir().mkdir(parents=True)
        for n in range(30):
            (self.look_dir() / f"old-{n:02d}.png").write_bytes(PNG)
        self.windows[0].screen.areas.remove(self.view)
        self.look()
        self.assertEqual(len(list(self.look_dir().iterdir())), 30)

    def test_a_refusal_does_not_echo_the_output_path(self):
        self.windows[0].screen.areas.remove(self.view)
        self.assertNotIn(str(self.root), self.look()["message"])


def rich(obj):
    """What the real _object_snapshot reads of an object."""
    for key, value in dict(library=None, location=(0.0, 0.0, 0.0), rotation_euler=(0.0, 0.0, 0.0), scale=(1.0, 1.0, 1.0),
                           parent=None, users_collection=[], material_slots=[], modifiers=[], constraints=[]).items():
        setattr(obj, key, value)
    obj.visible_get = lambda: True
    obj.items = lambda: []
    obj.mode = getattr(obj, "mode", "OBJECT")
    return obj


class _All:
    """Endless selected flags: a scan that does not stop at the cap would never return."""
    def __iter__(self):
        return iter([True] * 5_000_000)


class _First:
    """A huge mesh whose first n elements are selected: reading past them would show in the touches."""
    def __init__(self, n):
        self.n = n

    def __iter__(self):
        for i in range(10_000_000):
            yield i < self.n


class LookFreshnessTests(PerceptionFixture):
    """A minimised Blender stops redrawing, so a region capture is a stale frame. Then the view is drawn offscreen."""

    def setUp(self):
        super().setUp()
        self.drawn = True
        self.target._windows_drawn = lambda: self.drawn
        self.offscreen_calls = []
        self.pixels = bytes([10, 20, 30, 255, 40, 50, 60, 255,  # bottom row first, as GL reads it
                             70, 80, 90, 255, 100, 110, 120, 255])

        def render(window, area, region):
            self.offscreen_calls.append((window, area, region))
            return 2, 2, self.pixels

        self.target._render_view_offscreen = render

    def test_a_drawn_window_is_captured_from_the_region_and_says_so(self):
        receipt = self.look()
        self.assertEqual((receipt["captureSource"], len(self.shots), self.offscreen_calls), ("region", 1, []))

    def test_a_window_that_is_not_drawn_is_rendered_offscreen_and_says_so(self):
        self.drawn = False
        receipt = self.look(commandId="look-off")
        self.assertEqual(receipt["status"], "accepted", receipt["message"])
        self.assertEqual(receipt["captureSource"], "offscreen")
        self.assertEqual(self.shots, [])  # the stale framebuffer is never read
        window, area, region = self.offscreen_calls[0]
        self.assertIs(window, self.windows[0])
        self.assertIs(area, self.view)
        self.assertEqual(region.type, "WINDOW")
        self.assertEqual(Path(receipt["lookPath"]), self.look_dir() / "look-off.png")

    def test_the_offscreen_file_is_a_png_of_the_pixels_top_row_first(self):
        import struct
        import zlib
        self.drawn = False
        data = Path(self.look()["lookPath"]).read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        chunks, at = {}, 8
        while at < len(data):
            size, kind = struct.unpack(">I4s", data[at:at + 8])
            chunks[kind] = data[at + 8:at + 8 + size]
            at += 12 + size
        self.assertEqual(struct.unpack(">IIBBBBB", chunks[b"IHDR"]), (2, 2, 8, 6, 0, 0, 0))
        raw = zlib.decompress(chunks[b"IDAT"])
        rows = [raw[i:i + 9] for i in range(0, len(raw), 9)]  # a filter byte, then 2 RGBA pixels
        self.assertEqual([r[0] for r in rows], [0, 0])
        self.assertEqual(rows[0][1:], self.pixels[8:])  # the top of the picture is the last row GL read
        self.assertEqual(rows[1][1:], self.pixels[:8])

    def test_an_offscreen_failure_is_a_refusal_never_a_stale_picture(self):
        self.drawn = False

        def boom(*a):
            raise RuntimeError("no gpu")

        self.target._render_view_offscreen = boom
        receipt = self.look()
        self.assertEqual((receipt["status"], receipt["lookPath"]), ("failed", ""))
        self.assertEqual(self.shots, [])
        self.assertEqual(list(self.look_dir().glob("*.png")) if self.look_dir().exists() else [], [])

    def test_the_receipt_names_the_scene_update_the_picture_reflects(self):
        first = self.look()["sceneUpdateSeq"]
        self.target.track_human_edits(depsgraph(update("Cube", transform=True)))
        self.assertEqual(self.look()["sceneUpdateSeq"], first + 1)

    def test_agent_turn_updates_move_the_scene_update_sequence_too(self):
        # it counts every update, hers or the agent's: what the capture reflects is the whole scene
        before = self.target.scene_update_seq
        self.target.agent_turn = True
        self.target.track_human_edits(depsgraph(update("Cube", transform=True)))
        self.target.agent_turn = False
        self.assertEqual((self.target.scene_update_seq, self.target.human_edit_seq), (before + 1, 0))

    def test_an_update_without_flags_still_counts_as_a_scene_update(self):
        before = self.target.scene_update_seq
        self.target.track_human_edits(depsgraph(update("Cube")))
        self.assertEqual(self.target.scene_update_seq, before + 1)

    def test_a_new_session_restarts_the_scene_update_sequence(self):
        self.target.track_human_edits(depsgraph(update("Cube")))
        self.target.renew_session()
        self.assertEqual(self.target.scene_update_seq, 0)

    def test_the_default_window_check_assumes_drawn_off_windows(self):
        target = bt.BrokkrBlenderTarget(self.bpy)
        with unittest.mock.patch.object(bt.sys, "platform", "linux"):
            self.assertTrue(target._windows_drawn())


class LookPathTests(PerceptionFixture):
    def test_a_path_that_changes_after_the_directory_is_made_is_refused_and_nothing_is_captured(self):
        # the second check is the guard for the gap between the first check and the capture
        real = bt.sa.resolve_inside
        calls = []

        def swapped(root, candidate, label, **kw):
            path = real(root, candidate, label, **kw)
            calls.append(path)
            return path if len(calls) == 1 else path.with_name("elsewhere.png")

        with unittest.mock.patch.object(bt.sa, "resolve_inside", swapped):
            receipt = self.look()
        self.assertEqual((receipt["status"], len(calls)), ("failed", 2))
        self.assertIn("changed", receipt["message"])
        self.assertEqual((self.shots, receipt["lookPath"]), ([], ""))

    def test_the_prune_does_not_follow_a_link_to_a_file(self):
        # a link named *.png is not a plain file: it is never counted or removed through
        removed = []

        class Entry:
            def __init__(self, name, mtime, link):
                self.name, self.path, self._mtime, self._link = name, "dir/" + name, mtime, link

            def is_file(self, follow_symlinks=True):
                return follow_symlinks or not self._link  # a link is a file only when followed

            def stat(self, follow_symlinks=True):
                return NS(st_mtime_ns=self._mtime)

        entries = [Entry(f"f{n:02d}.png", n, False) for n in range(21)] + [Entry("link.png", 0, True)]

        class Scan:
            def __enter__(self):
                return iter(entries)

            def __exit__(self, *a):
                return False

        with unittest.mock.patch.object(bt.os, "scandir", lambda d: Scan()), \
                unittest.mock.patch.object(bt.os, "unlink", removed.append):
            bt.BrokkrBlenderTarget._prune_looks(Path("dir"))
        self.assertEqual(removed, ["dir/f00.png"])


class CoarseAttributionTests(PerceptionFixture):
    NOTE_WORDS = ("all objects flagged",)

    def edits(self, since_look="nibu/hands"):
        return self.look(requestedBy=since_look)

    def test_a_precise_edit_is_not_marked_coarse(self):
        self.edits()
        self.target.track_human_edits(depsgraph(update("Cube", transform=True)))
        receipt = self.edits()
        self.assertEqual((receipt["editedSinceLookCoarse"], receipt["editedSinceLookNote"]), (False, ""))

    def test_an_update_that_flags_every_object_is_marked_coarse_and_says_why(self):
        self.edits()
        self.target.track_human_edits(depsgraph(*[update(n, transform=True, geometry=True) for n in ("Cube", "Lamp", "Cam")]))
        receipt = self.edits()
        self.assertTrue(receipt["editedSinceLookCoarse"])
        self.assertIn("all objects flagged", receipt["editedSinceLookNote"])
        self.assertEqual(receipt["editedSinceLook"], ["Cam", "Cube", "Lamp"])  # the semantics are unchanged

    def test_an_undo_or_redo_is_coarse(self):
        self.edits()
        self.target.note_undo_redo()
        receipt = self.edits()
        self.assertTrue(receipt["editedSinceLookCoarse"])
        self.assertIn("undo", receipt["editedSinceLookNote"])

    def test_coarse_clears_with_the_next_look_and_comes_back_only_for_a_new_coarse_edit(self):
        self.edits()
        self.target.note_undo_redo()
        self.assertTrue(self.edits()["editedSinceLookCoarse"])
        self.assertFalse(self.edits()["editedSinceLookCoarse"])
        self.target.track_human_edits(depsgraph(update("Cube", transform=True)))
        self.assertFalse(self.edits()["editedSinceLookCoarse"])

    def test_each_agent_has_its_own_coarse_since_its_last_look(self):
        self.edits("nibu/hands")
        self.target.note_undo_redo()
        self.edits("nibu/hands")
        self.assertTrue(self.edits("nibu/soul")["editedSinceLookCoarse"])  # soul has not looked since

    def test_a_new_session_forgets_coarse(self):
        self.target.note_undo_redo()
        self.target.renew_session()
        self.assertFalse(self.edits()["editedSinceLookCoarse"])

    def test_one_object_in_a_scene_of_one_is_not_coarse(self):
        # nothing to over-attribute when there is only one object to name
        for name in ("Cam", "Lamp"):
            del self.bpy.data.objects[name]
        self.edits()
        self.target.track_human_edits(depsgraph(update("Cube", transform=True)))
        self.assertFalse(self.edits()["editedSinceLookCoarse"])


class EditSelectionTests(PerceptionFixture):
    def snapshot(self):
        for obj in self.bpy.data.objects:
            rich(obj)
        self.bpy.camera_data.name, self.bpy.light_data.name, self.bpy.camera_data.angle = "CamData", "LightData", 0.6
        self.bpy.app.version = (5, 3, 0)
        self.bpy.data.filepath = ""
        for name in ("collections", "materials", "images"):
            setattr(self.bpy.data, name, [])
        self.bpy.scene.frame_current = self.bpy.scene.frame_start = self.bpy.scene.frame_end = 1
        self.bpy.scene.collection = None
        context = NS(selected_objects=[], active_object=None, scene=self.bpy.scene, mode="EDIT_MESH")
        with unittest.mock.patch.object(self.target, "_evaluated_snapshot", return_value=None):
            return self.target.capture_snapshot(context, False)

    def test_selection_is_read_from_the_edit_mesh_without_leaving_edit_mode(self):
        self.bpy.mesh.mode = "EDIT"
        selection = self.target.edit_selection()
        self.assertEqual(selection, [{"name": "Cube", "type": "MESH",
                                      "vertices": [0, 2], "verticesTotal": 2,
                                      "edges": [1], "edgesTotal": 1,
                                      "faces": [], "facesTotal": 0}])
        self.assertEqual(self.bpy.mesh.mode, "EDIT")
        self.assertEqual(self.bmesh.reads, 1)

    def test_nothing_in_edit_mode_is_an_empty_list_and_reads_no_mesh(self):
        self.assertEqual(self.target.edit_selection(), [])
        self.assertEqual(self.bmesh.reads, 0)

    def test_each_list_is_capped_at_4096_with_the_true_total_beside_it(self):
        self.bpy.mesh.mode = "EDIT"
        self.bmesh.meshes[id(self.bpy.mesh_data)] = ([True] * 5000, [False] * 5000 + [True], [True] * 4096)
        entry = self.target.edit_selection()[0]
        self.assertEqual((len(entry["vertices"]), entry["verticesTotal"]), (4096, 5000))
        self.assertEqual(entry["vertices"][:3], [0, 1, 2])
        self.assertEqual((entry["edges"], entry["edgesTotal"]), ([5000], 1))
        self.assertEqual((len(entry["faces"]), entry["facesTotal"]), (4096, 4096))

    def test_totals_come_from_the_mesh_and_the_scan_stops_at_the_cap(self):
        # a million selected of each kind: the totals are the mesh's own counts, and each kind is read only up to the cap
        self.bpy.mesh.mode = "EDIT"
        self.bmesh.meshes[id(self.bpy.mesh_data)] = (_All(), _All(), _All())
        self.bmesh.totals = (1_000_000, 2_000_000, 3_000_000)
        entry = self.target.edit_selection()[0]
        self.assertEqual((entry["verticesTotal"], entry["edgesTotal"], entry["facesTotal"]), (1_000_000, 2_000_000, 3_000_000))
        self.assertEqual([len(entry[k]) for k in ("vertices", "edges", "faces")], [4096] * 3)
        self.assertEqual(self.bmesh.touched, 3 * 4096)

    def test_a_small_selection_in_a_big_mesh_stops_when_every_selected_element_is_found(self):
        self.bpy.mesh.mode = "EDIT"
        self.bmesh.meshes[id(self.bpy.mesh_data)] = (_First(3), _First(2), _First(0))
        entry = self.target.edit_selection()[0]
        self.assertEqual((entry["vertices"], entry["edges"], entry["faces"]), ([0, 1, 2], [0, 1], []))
        self.assertEqual(self.bmesh.touched, 3 + 2)  # no scan past the last selected one, none at all when the total is zero

    def test_every_object_in_edit_mode_is_listed_and_a_non_mesh_says_unsupported(self):
        self.bpy.mesh.mode = "EDIT"
        self.bpy.cam.mode = "EDIT"
        names = {e["name"]: e for e in self.target.edit_selection()}
        self.assertEqual(sorted(names), ["Cam", "Cube"])
        self.assertEqual(names["Cam"], {"name": "Cam", "type": "CAMERA", "unsupported": True})

    def test_the_snapshot_carries_selection_session_and_sequences(self):
        self.bpy.mesh.mode = "EDIT"
        snap = self.snapshot()
        self.assertEqual(snap["editSelection"][0]["vertices"], [0, 2])
        self.assertEqual(snap["sessionId"], self.target.session_id)
        self.assertEqual(snap["humanEditSeq"], 0)
        self.assertTrue(all(o["lastHumanEditSeq"] == 0 for o in snap["objects"]))
        self.assertEqual(self.snapshot()["sessionId"], snap["sessionId"])

    def test_the_object_snapshot_carries_the_last_human_edit_sequence(self):
        self.target._last_human_edit["Cube"] = 7
        objects = {o["name"]: o["lastHumanEditSeq"] for o in self.snapshot()["objects"]}
        self.assertEqual(objects, {"Cam": 0, "Lamp": 0, "Cube": 7})


def update(name, *, kind="OBJECT", transform=False, geometry=False, shading=False):
    return NS(id=NS(name=name, id_type=kind), is_updated_transform=transform, is_updated_geometry=geometry,
              is_updated_shading=shading)


def depsgraph(*updates):
    return NS(updates=list(updates))


class HumanEditTests(PerceptionFixture):
    def test_an_update_outside_an_agent_turn_bumps_the_sequence_and_stamps_the_object(self):
        self.target.track_human_edits(depsgraph(update("Cube", transform=True)))
        self.assertEqual(self.target.human_edit_seq, 1)
        self.assertEqual(self.target.last_human_edit_seq("Cube"), 1)
        self.target.track_human_edits(depsgraph(update("Lamp", geometry=True)))
        self.assertEqual((self.target.human_edit_seq, self.target.last_human_edit_seq("Lamp")), (2, 2))
        self.assertEqual(self.target.last_human_edit_seq("Cube"), 1)

    def test_a_constrained_follower_moves_with_its_target(self):
        # the update names both objects, the follower's carrying the transform flag only because of its constraint
        self.target.track_human_edits(depsgraph(update("Cube", transform=True), update("Follower", transform=True)))
        self.assertEqual(self.target.last_human_edit_seq("Follower"), self.target.last_human_edit_seq("Cube"))
        self.assertEqual(self.target.human_edit_seq, 1)

    def test_geometry_and_shading_count_and_an_unflagged_presence_does_not(self):
        self.target.track_human_edits(depsgraph(update("Cube", shading=True)))
        self.assertEqual(self.target.last_human_edit_seq("Cube"), 1)
        self.target.track_human_edits(depsgraph(update("Lamp"), update("Cam")))  # named, not changed
        self.assertEqual((self.target.human_edit_seq, self.target.last_human_edit_seq("Lamp")), (1, 0))

    def test_only_objects_are_stamped(self):
        self.target.track_human_edits(depsgraph(update("Mesh", kind="MESH", geometry=True)))
        self.assertEqual(self.target.human_edit_seq, 0)

    def test_agent_turn_updates_do_not_count_as_human(self):
        # the update arrives inside the turn (probe depsgraph-timing), so the in-turn flag attributes it
        original = self.bpy.ops.object.empty_add

        def add_and_update(*a, **kw):
            original(*a, **kw)
            self.target.track_human_edits(depsgraph(update("Empty", transform=True, geometry=True)))

        self.bpy.ops.object.empty_add = add_and_update
        self.assertEqual(self.run_action(action="createObject", objectType="EMPTY")["status"], "accepted")
        self.assertEqual(self.target.human_edit_seq, 0)
        self.assertEqual(self.target.last_human_edit_seq("Empty"), 0)
        self.target.track_human_edits(depsgraph(update("Empty", transform=True)))  # after the turn: hers
        self.assertEqual(self.target.human_edit_seq, 1)

    def test_a_failed_turn_still_ends_the_turn_for_attribution(self):
        def boom(*a, **kw):
            raise RuntimeError("half done")
        self.bpy.ops.object.empty_add = boom
        self.run_action(action="createObject", objectType="EMPTY")
        self.target.track_human_edits(depsgraph(update("Cube", transform=True)))
        self.assertEqual(self.target.human_edit_seq, 1)

    def test_undo_and_redo_bump_the_sequence_without_naming_an_object(self):
        self.target.note_undo_redo()
        self.target.note_undo_redo()
        self.assertEqual(self.target.human_edit_seq, 2)
        self.assertEqual(self.target._last_human_edit, {})

    def test_human_edit_seq_never_refuses(self):
        # scene-last-writer-wins: an intent after her edit is accepted, and so is one that targets what she edited
        rich(self.bpy.mesh)
        self.target.track_human_edits(depsgraph(update("Cube", transform=True)))
        receipt = self.run_action(action="setObjectTransform", targetObjectName="Cube", location=[0, 0, 5])
        self.assertEqual(receipt["status"], "accepted", receipt["message"])
        self.assertEqual(self.run_action(action="createObject", objectType="EMPTY")["status"], "accepted")
        self.assertEqual(len(self.bpy.undo.pushes), 2)

    def test_the_admission_code_never_reads_the_sequences(self):
        source = inspect.getsource(bt.BrokkrBlenderTarget.run_intent)
        self.assertEqual(re.findall(r"humanEditSeq|lastHumanEditSeq|human_edit", source), [])
        self.assertEqual(re.findall(r"human_edit|session_id", inspect.getsource(bt.BrokkrBlenderTarget._dispatch)), [])

    def test_a_new_session_resets_the_counters_and_mints_a_new_id(self):
        self.target.track_human_edits(depsgraph(update("Cube", transform=True)))
        before = self.target.session_id
        self.target.renew_session()
        self.assertNotEqual(self.target.session_id, before)
        self.assertEqual((self.target.human_edit_seq, self.target.last_human_edit_seq("Cube")), (0, 0))

    def test_two_targets_mint_different_session_ids(self):
        self.assertNotEqual(bt.BrokkrBlenderTarget(self.bpy).session_id, self.target.session_id)


class LookReportsHerEditsTests(PerceptionFixture):
    def test_the_receipt_carries_the_session_the_selection_and_the_edits_since_the_last_look(self):
        self.bpy.mesh.mode = "EDIT"
        first = self.look(requestedBy="nibu/hands")
        self.assertEqual(first["sessionId"], self.target.session_id)
        self.assertEqual((first["humanEditSeq"], first["humanEditsSinceLook"], first["editedSinceLook"]), (0, 0, []))
        self.assertEqual(first["editSelection"][0]["vertices"], [0, 2])
        self.target.track_human_edits(depsgraph(update("Cube", transform=True)))
        self.target.track_human_edits(depsgraph(update("Lamp", geometry=True)))
        second = self.look(requestedBy="nibu/hands")
        self.assertEqual((second["humanEditSeq"], second["humanEditsSinceLook"]), (2, 2))
        self.assertEqual(second["editedSinceLook"], ["Cube", "Lamp"])
        third = self.look(requestedBy="nibu/hands")
        self.assertEqual((third["humanEditsSinceLook"], third["editedSinceLook"]), (0, []))

    def test_each_agent_has_its_own_last_look(self):
        self.look(requestedBy="nibu/hands")
        self.target.track_human_edits(depsgraph(update("Cube", transform=True)))
        self.assertEqual(self.look(requestedBy="nibu/hands")["humanEditsSinceLook"], 1)
        self.assertEqual(self.look(requestedBy="nibu/soul")["humanEditsSinceLook"], 1)  # soul's first look: all of it

    def test_a_new_session_forgets_the_last_look(self):
        self.target.track_human_edits(depsgraph(update("Cube", transform=True)))
        self.look(requestedBy="nibu/hands")  # her edit number 1 is now seen
        self.target.renew_session()
        self.target.track_human_edits(depsgraph(update("Cube", transform=True)))  # number 1 again, in the new session
        receipt = self.look(requestedBy="nibu/hands")
        self.assertEqual((receipt["humanEditSeq"], receipt["humanEditsSinceLook"], receipt["editedSinceLook"]), (1, 1, ["Cube"]))

    def test_a_refused_look_does_not_move_the_last_look(self):
        self.look(requestedBy="nibu/hands")
        self.target.track_human_edits(depsgraph(update("Cube", transform=True)))
        self.windows[0].screen.areas.remove(self.view)
        self.look(requestedBy="nibu/hands")
        self.windows[0].screen.areas.append(self.view)
        self.assertEqual(self.look(requestedBy="nibu/hands")["humanEditsSinceLook"], 1)


class StorePathTests(unittest.TestCase):
    def test_the_default_blend_relative_store_is_found_where_the_blend_file_is(self):
        # live-3 Low: store_exists must resolve the default '//.brokkr/...' against the blend file, as the add-on does
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            blend = Path(tmp).resolve()
            (blend / ".brokkr").mkdir()
            (blend / ".brokkr" / "blender-editor.ccmp").write_bytes(b"")

            def abspath(p):
                return str(blend / p[2:]) if p.startswith("//") else p

            target = bt.BrokkrBlenderTarget(NS(path=NS(abspath=abspath)))
            self.assertTrue(target.store_exists(bt.DEFAULT_CULTMESH_CACHE_PATH))
            self.assertTrue(target.store_exists(""))  # an empty preference means the default
            self.assertEqual(Path(target.resolve_cache_path(bt.DEFAULT_CULTMESH_CACHE_PATH)),
                             blend / ".brokkr" / "blender-editor.ccmp")
            (blend / ".brokkr" / "blender-editor.ccmp").unlink()
            self.assertFalse(target.store_exists(bt.DEFAULT_CULTMESH_CACHE_PATH))

    def test_the_preference_default_is_the_blend_relative_path_the_target_resolves(self):
        prop = addon.BrokkrPreferences.__annotations__["cultmesh_cache_path"]
        self.assertEqual(prop.kwargs["default"], "//.brokkr/blender-editor.ccmp")
        self.assertEqual(bt.DEFAULT_CULTMESH_CACHE_PATH, prop.kwargs["default"])


class HandlerWiringTests(unittest.TestCase):
    def setUp(self):
        self.lists = {name: [] for name in ("depsgraph_update_post", "undo_post", "redo_post", "load_post")}
        handlers = NS(persistent=lambda f: setattr(f, "persistent", True) or f, **self.lists)
        self.fake = NS(app=NS(handlers=handlers, timers=NS(is_registered=lambda f: False, register=lambda *a, **k: None,
                                                          unregister=lambda f: None)),
                       utils=NS(register_class=lambda c: None, unregister_class=lambda c: None))
        patch = unittest.mock.patch.multiple(addon.bpy, app=self.fake.app, utils=self.fake.utils)
        patch.start()
        self.addCleanup(patch.stop)
        self.target = bt.BrokkrBlenderTarget(NS(path=NS(abspath=lambda p: p)))
        addon._target = self.target
        self.addCleanup(lambda: setattr(addon, "_target", None))

    def test_register_adds_persistent_human_edit_handlers_and_unregister_removes_them(self):
        addon.register()
        for name in ("depsgraph_update_post", "undo_post", "redo_post", "load_post"):
            ours = [h for h in self.lists[name] if getattr(h, "persistent", False)]
            self.assertEqual(len(ours), 1, name)
        self.assertIn(addon._auto_capture, self.lists["depsgraph_update_post"])  # the snapshot handler stays
        self.assertEqual(len(self.lists["depsgraph_update_post"]), 2)
        addon.register()  # twice adds nothing
        self.assertEqual(len(self.lists["depsgraph_update_post"]), 2)
        addon.unregister()
        self.assertEqual([len(v) for v in self.lists.values()], [0, 0, 0, 0])

    def test_the_handlers_feed_the_target(self):
        addon.register()
        addon._target = self.target
        track = next(h for h in self.lists["depsgraph_update_post"] if getattr(h, "persistent", False))
        track(None, depsgraph(update("Cube", transform=True)))
        self.assertEqual(self.target.human_edit_seq, 1)
        self.lists["undo_post"][0](None)
        self.lists["redo_post"][0](None)
        self.assertEqual(self.target.human_edit_seq, 3)
        before = self.target.session_id
        self.lists["load_post"][0](None)
        self.assertNotEqual(self.target.session_id, before)
        self.assertEqual(self.target.human_edit_seq, 0)

    def test_the_human_edit_tracker_does_not_depend_on_auto_capture(self):
        # always on: it reads no preference at all
        source = inspect.getsource(addon._track_human_edits)
        self.assertNotRegex(source, r"auto_capture|preferences")


if __name__ == "__main__":
    unittest.main()
