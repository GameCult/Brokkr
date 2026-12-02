"""Scene command action tests. No Blender: a fake bpy records what the target does to it.

Run: python3 -m unittest discover -s surfaces/blender/tests -v
"""
from __future__ import annotations

import contextlib
import json
import os
import struct
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ADDON = Path(__file__).resolve().parents[1] / "brokkr_bridge"
package = types.ModuleType("brokkr_bridge")
package.__path__ = [str(ADDON)]
sys.modules.setdefault("brokkr_bridge", package)

from brokkr_bridge import action_table as at  # noqa: E402
from brokkr_bridge import blender_target as bt  # noqa: E402
from brokkr_bridge import scene_actions as sa  # noqa: E402

NS = types.SimpleNamespace


def glb_bytes(document=None):
    document = document or {"asset": {"version": "2.0"}}
    raw = json.dumps(document).encode()
    raw += b" " * (-len(raw) % 4)
    return struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(raw)) + struct.pack("<I4s", len(raw), b"JSON") + raw


class Enum:
    def __init__(self, *names):
        self.enum_items = [NS(identifier=n) for n in names]


class FakeRender:
    """Assigning an engine Blender does not have raises TypeError, as RNA enums do. The enum's
    bl_rna lists only the static default, as a real dynamic enum does (Blender 5.2.3 reports
    only BLENDER_EEVEE there while Cycles is installed)."""

    ENGINES = ("BLENDER_EEVEE", "CYCLES", "BLENDER_WORKBENCH")

    def __init__(self):
        self._engine = "BLENDER_EEVEE"
        self.resolution_x, self.resolution_y, self.filepath = 1920, 1080, "//old"
        self.image_settings = NS(file_format="PNG")
        self.bl_rna = NS(properties={"engine": Enum("BLENDER_EEVEE")})

    @property
    def engine(self):
        return self._engine

    @engine.setter
    def engine(self, value):
        if value not in self.ENGINES:
            raise TypeError(f"enum {value!r} not found")
        self._engine = value


def fake_render():
    return FakeRender()


class Extras(dict):
    """An ID with custom properties: a mapping, and the attributes it is given."""
    def __init__(self, properties=(), **attributes):
        super().__init__(properties)
        self.__dict__.update(attributes)

    __hash__ = object.__hash__


class Objects(dict):
    """bpy.data.objects: a mapping with keys() and get(); like bpy_prop_collection, iterating it yields the objects."""

    def __iter__(self):
        return iter(self.values())


class FakeUndo:
    """What run_intent needs of bpy: a window to override and ed.undo_push, recorded."""
    def __init__(self, bpy):
        self.pushes = []
        self.overrides = []
        self.window = object()
        bpy.context = NS(window_manager=NS(windows=[self.window]), preferences=NS(addons={}),
                         temp_override=lambda **kw: (self.overrides.append(kw), contextlib.nullcontext())[1])
        ops = getattr(bpy, "ops", None) or NS()
        ops.ed = NS(undo_push=lambda message: self.pushes.append(message))
        bpy.ops = ops


class FakeBpy:
    def __init__(self):
        self.imported, self.import_extras, self.import_mesh_extras = [], {}, {}
        self.rendered = []
        self.scene = NS(name="Scene", camera=None, world=None, render=fake_render())
        self.camera_data = NS(lens=50.0, type="PERSP", ortho_scale=6.0, clip_start=0.1, clip_end=100.0,
                              panorama_type="FISHEYE_EQUISOLID",
                              bl_rna=NS(properties={"panorama_type": Enum("EQUIRECTANGULAR", "FISHEYE_EQUISOLID")}))
        self.light_data = NS(energy=1000.0, color=(1.0, 1.0, 1.0), type="POINT")
        self.cam = NS(name="Cam", type="CAMERA", data=self.camera_data)
        self.lamp = NS(name="Lamp", type="LIGHT", data=self.light_data)
        self.mesh = NS(name="Cube", type="MESH", data=None)
        self.data = NS(
            objects=Objects({o.name: o for o in (self.cam, self.lamp, self.mesh)}),
            worlds=NS(get=lambda name: None, new=self.new_world),
        )
        self.path = NS(abspath=lambda p: p)
        self.created = []
        self.app = NS(background=False)
        self.exported = []
        self.export_result = {"FINISHED"}
        self.export_writes = True
        self.export_siblings = []  # extra files the exporter writes beside the target (textures)
        self.export_raises_after_writing = None
        for o in self.data.objects.values():
            o.selected = o is self.mesh
            o.select_get = (lambda o=o: o.selected)
            o.modifiers, o.get = [], (lambda key, default=None: default)  # no modifier, no custom property
            o.select_set = (lambda state, o=o: setattr(o, "selected", state))
        add = lambda kind: (lambda mode, undo, **kw: self.add_object(kind, kw, (mode, undo)))
        self.ops = NS(import_scene=NS(gltf=self.import_gltf), render=NS(render=self.render_still),
                      export_scene=NS(gltf=self.export_gltf),
                      mesh=NS(primitive_cube_add=add("MESH")), object=NS(light_add=add("LIGHT"),
                      camera_add=add("CAMERA"), empty_add=add("EMPTY")))
        self.on_add = lambda obj: None
        self.undo = FakeUndo(self)

    def add_object(self, kind, kwargs, call=("EXEC_DEFAULT", False)):
        assert call == ("EXEC_DEFAULT", False), call  # operators run with undo off
        self.created.append((kind, kwargs))
        obj = NS(name=kind.title(), type=kind)
        self.data.objects[obj.name] = obj
        self.on_add(obj)

    def new_world(self, name):
        background = NS(inputs={"Color": NS(default_value=None), "Strength": NS(default_value=None)})
        world = NS(name=name, use_nodes=False,
                   node_tree=NS(nodes=NS(get=lambda n: background if n == "Background" else None)))
        world.background = background
        return world

    def import_gltf(self, mode, undo, filepath):
        assert (mode, undo) == ("EXEC_DEFAULT", False)
        self.imported.append(filepath)
        self.data.objects["Imported"] = Extras(self.import_extras, name="Imported", type="MESH", data=Extras(self.import_mesh_extras))

    def export_gltf(self, mode, undo, **kwargs):
        assert (mode, undo) == ("EXEC_DEFAULT", False)
        kwargs["selected_at_call"] = sorted(o.name for o in self.data.objects.values() if o.selected)
        self.exported.append(kwargs)
        target = Path(kwargs["filepath"])
        if self.export_writes:
            target.write_bytes(b"x" * 10)
            if target.suffix == ".gltf":
                target.with_suffix(".bin").write_bytes(b"b" * 4)
            for name in self.export_siblings:
                (target.parent / name).write_bytes(b"t" * 3)
        if self.export_raises_after_writing:
            raise RuntimeError(self.export_raises_after_writing)
        return self.export_result

    def render_still(self, mode, undo, write_still):
        assert (mode, undo) == ("EXEC_DEFAULT", False)
        r = self.scene.render
        self.rendered.append((r.engine, r.resolution_x, r.resolution_y, r.filepath,
                              r.image_settings.file_format, self.scene.camera))


class ActionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        (self.root / "in").mkdir()
        (self.root / "out").mkdir()
        (self.root / "in" / "model.glb").write_bytes(glb_bytes())
        (self.root / "secret.glb").write_bytes(glb_bytes())
        self.bpy = FakeBpy()
        self.target = bt.BrokkrBlenderTarget(self.bpy)
        self.target.configure_action_dirs(str(self.root / "in"), str(self.root / "out"))
        self.context = NS(scene=self.bpy.scene, object=None,
                          view_layer=NS(objects=Objects(dict(self.bpy.data.objects.items()))))
        self.bpy.on_add = lambda obj: setattr(self.context, "object", obj)

    def run_action(self, **command):
        self.n = getattr(self, "n", 0) + 1
        command.setdefault("commandId", f"c{self.n:07d}")
        command.setdefault("requestedBy", "nibu/hands")
        return self.target.run_intent(self.context, command)

    # importGltf
    def test_import_inside_the_import_dir_runs(self):
        receipt = self.run_action(action="importGltf", filepath="model.glb")
        self.assertEqual(receipt["status"], "accepted")
        self.assertEqual(self.bpy.imported, [str(self.root / "in" / "model.glb")])
        self.assertEqual(receipt["objectName"], "Imported")
        self.assertEqual(receipt["message"], "Imported 1 object(s) from model.glb.")

    def test_import_drops_the_kit_properties_a_file_carries(self):
        """kit_* is brokkr_kitbash's own state: what setObjectCustomProperty refuses, importGltf does not bring in from extras."""
        self.bpy.import_extras = {"kit_frozen": None, "kit_part": "tank", "kit_params": "{}", "note": "kept", "kitchen": 1}
        self.bpy.import_mesh_extras = {"kit_kept": True, "source": "scan"}
        receipt = self.run_action(action="importGltf", filepath="model.glb")
        imported = self.bpy.data.objects["Imported"]
        self.assertEqual((receipt["status"], dict(imported), dict(imported.data)), ("accepted", {"note": "kept", "kitchen": 1}, {"source": "scan"}))
        self.assertIn("Dropped the file's kit_* properties from Imported", receipt["message"])
        self.assertEqual(bt.kit_owned("kit_frozen") and bt.kit_owned("kit_anything"), True)
        self.assertEqual(bt.kit_owned("kitchen") or bt.kit_owned("akit_x"), False)

    def test_import_outside_the_import_dir_is_refused_before_bpy(self):
        for path in ("../secret.glb", str(self.root / "secret.glb"), "/etc/passwd.glb", "sub/../../secret.glb"):
            receipt = self.run_action(action="importGltf", filepath=path)
            self.assertEqual(receipt["status"], "failed", path)
        self.assertEqual(self.bpy.imported, [])

    def test_import_through_a_symlink_that_escapes_is_refused(self):
        link = self.root / "in" / "link.glb"
        try:
            os.symlink(self.root / "secret.glb", link)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertEqual(self.run_action(action="importGltf", filepath="link.glb")["status"], "failed")
        self.assertEqual(self.bpy.imported, [])

    def test_import_needs_a_configured_dir_a_gltf_extension_and_an_existing_file(self):
        self.target.configure_action_dirs("", "")
        self.assertEqual(self.run_action(action="importGltf", filepath="model.glb")["status"], "failed")
        self.target.configure_action_dirs(str(self.root / "in"), "")
        (self.root / "in" / "x.obj").write_text("x")
        for path in ("x.obj", "missing.glb", ""):
            self.assertEqual(self.run_action(action="importGltf", filepath=path)["status"], "failed", path)
        self.assertEqual(self.bpy.imported, [])

    # setCamera
    def test_set_camera_sets_lens_type_panorama_and_active(self):
        receipt = self.run_action(action="setCamera", targetObjectName="Cam", lens=35, cameraType="PANO",
                                  panoramaType="EQUIRECTANGULAR", active=True, clipEnd=500)
        self.assertEqual(receipt["status"], "accepted")
        d = self.bpy.camera_data
        self.assertEqual((d.lens, d.type, d.panorama_type, d.clip_end), (35.0, "PANO", "EQUIRECTANGULAR", 500.0))
        self.assertIs(self.bpy.scene.camera, self.bpy.cam)

    def test_set_camera_refused_input_changes_nothing(self):
        for bad in ({"lens": -1}, {"lens": "wide"}, {"lens": float("nan")}, {"cameraType": "FISHEYE"},
                    {"panoramaType": "NOPE"}, {"lens": True}):
            receipt = self.run_action(action="setCamera", targetObjectName="Cam", clipEnd=9, **bad)
            self.assertEqual(receipt["status"], "denied", bad)  # the table's refusal: admission, nothing ran
        self.assertEqual(self.bpy.camera_data.clip_end, 100.0)
        self.assertEqual(self.run_action(action="setCamera", targetObjectName="Lamp", lens=35)["status"], "failed")
        self.assertEqual(self.run_action(action="setCamera", targetObjectName="Nope", lens=35)["status"], "failed")

    # setLight
    def test_set_light_energy_and_colour(self):
        receipt = self.run_action(action="setLight", targetObjectName="Lamp", energy=250, color=[1, 0.5, 0])
        self.assertEqual(receipt["status"], "accepted")
        self.assertEqual((self.bpy.light_data.energy, self.bpy.light_data.color), (250.0, (1.0, 0.5, 0.0)))

    def test_set_light_rejects_bad_values_whole(self):
        for bad in ({"energy": -5}, {"color": [2, 0, 0]}, {"color": [1, 0]}, {"color": "red"}, {"lightType": "LASER"}):
            self.assertEqual(self.run_action(action="setLight", targetObjectName="Lamp", **bad)["status"], "denied", bad)
        self.assertEqual(self.bpy.light_data.energy, 1000.0)
        self.assertEqual(self.run_action(action="setLight", targetObjectName="Cam", energy=1)["status"], "failed")

    # setWorld
    def test_set_world_creates_and_assigns_a_world_with_colour_and_strength(self):
        receipt = self.run_action(action="setWorld", color=[0.1, 0.2, 0.3], strength=2)
        self.assertEqual(receipt["status"], "accepted")
        world = self.bpy.scene.world
        self.assertTrue(world.use_nodes)
        self.assertEqual(world.background.inputs["Color"].default_value, (0.1, 0.2, 0.3, 1.0))
        self.assertEqual(world.background.inputs["Strength"].default_value, 2.0)

    def test_set_world_refuses_bad_colour_before_creating_a_world(self):
        self.assertEqual(self.run_action(action="setWorld", color=[9, 0, 0])["status"], "denied")
        self.assertIsNone(self.bpy.scene.world)

    # exportGltf
    def test_export_glb_defaults(self):
        receipt = self.run_action(action="exportGltf", filepath="ship/a.glb")
        self.assertEqual(receipt["status"], "accepted", receipt)
        path = str(self.root / "out" / "ship" / "a.glb")
        self.assertIn(path, receipt["message"])
        self.assertIn("10 bytes", receipt["message"])
        call = self.bpy.exported[0]
        staged = Path(call["filepath"])  # the exporter writes into a staging folder, then Brokkr moves the file
        self.assertEqual((staged.name, staged.parent.parent, staged.parent.name.startswith(".brokkr-export-")),
                         ("a.glb", self.root / "out" / "ship", True))
        self.assertEqual({k: v for k, v in call.items() if k not in ("selected_at_call", "filepath")},
                         {"export_format": "GLB", "export_extras": True,
                          "export_yup": True, "export_apply": True, "use_selection": False})

    def test_export_gltf_suffix_is_separate_and_options_pass_through(self):
        receipt = self.run_action(action="exportGltf", filepath="a.GLTF", extras=False, yUp=False,
                                  applyModifiers=False)
        self.assertEqual(receipt["status"], "accepted", receipt)
        call = self.bpy.exported[0]
        self.assertEqual((call["export_format"], call["export_extras"], call["export_yup"], call["export_apply"]),
                         ("GLTF_SEPARATE", False, False, False))

    def test_export_selection_selects_exactly_those_then_restores(self):
        receipt = self.run_action(action="exportGltf", filepath="a.glb", selection=["Cam", "Lamp"])
        self.assertEqual(receipt["status"], "accepted", receipt)
        call = self.bpy.exported[0]
        self.assertTrue(call["use_selection"])
        self.assertEqual(call["selected_at_call"], ["Cam", "Lamp"])
        self.assertEqual([o.name for o in self.bpy.data.objects.values() if o.selected], ["Cube"])

    def test_export_applying_modifiers_refuses_a_frozen_object_with_a_modifier_shown(self):
        mesh = self.bpy.data.objects["Cube"]
        mesh.get = lambda key, default=None: "live mesh" if key == "kit_frozen" else default
        mesh.modifiers = [NS(show_viewport=False, show_render=False), NS(show_viewport=True, show_render=False)]
        for fields in ({}, {"selection": ["Cube"]}):
            receipt = self.run_action(action="exportGltf", filepath="dirty.glb", **fields)
            self.assertEqual(receipt["status"], "failed", receipt)
            self.assertIn("Cube: frozen (brokkr_kitbash.freeze) with a modifier shown again", receipt["message"])
        self.assertEqual((self.bpy.exported, list((self.root / "out").iterdir())), ([], []))
        for fields in ({"applyModifiers": False}, {"selection": ["Cam"]}):  # nothing applied, or the object not exported
            receipt = self.run_action(action="exportGltf", filepath=f"ok{len(self.bpy.exported)}.glb", **fields)
            self.assertEqual(receipt["status"], "accepted", receipt)
        mesh.modifiers[1].show_viewport = False
        mesh.modifiers[0].show_render = True  # shown in renders only: dirty by the rule brokkr_kitbash's report uses
        self.assertIn("with a modifier shown again", self.run_action(action="exportGltf", filepath="render.glb")["message"])
        mesh.modifiers[0].show_render = False
        self.assertEqual(self.run_action(action="exportGltf", filepath="frozen.glb")["status"], "accepted")

    def test_export_without_a_selection_never_touches_selection(self):
        def explode(*a, **k):
            raise AssertionError("selection touched")
        for o in self.bpy.data.objects.values():
            o.select_set = explode
            o.select_get = explode
        receipt = self.run_action(action="exportGltf", filepath="a.glb")
        self.assertEqual(receipt["status"], "accepted", receipt)
        self.assertFalse(self.bpy.exported[0]["use_selection"])

    def test_export_selection_ignores_objects_outside_the_view_layer_and_refuses_naming_one(self):
        def not_in_layer(state):
            raise RuntimeError("Object can't be selected because it is not in View Layer")
        other = NS(name="Other", type="MESH", data=None, selected=False, select_get=lambda: False, select_set=not_in_layer)
        self.bpy.data.objects["Other"] = other
        ok = self.run_action(action="exportGltf", filepath="a.glb", selection=["Cam"])
        self.assertEqual(ok["status"], "accepted", ok)
        self.assertEqual(self.bpy.exported[0]["selected_at_call"], ["Cam"])
        refused = self.run_action(action="exportGltf", filepath="b.glb", selection=["Cam", "Other"])
        self.assertEqual(refused["status"], "failed")
        self.assertIn("Other", refused["message"])
        self.assertIn("view layer", refused["message"])
        self.assertEqual(len(self.bpy.exported), 1)
        self.assertFalse((self.root / "out" / "b.glb").exists())

    def test_export_selection_restored_when_the_exporter_raises(self):
        def boom(*a, **kw):
            raise RuntimeError("exporter blew up")
        self.bpy.ops.export_scene.gltf = boom
        receipt = self.run_action(action="exportGltf", filepath="a.glb", selection=["Cam"])
        self.assertEqual(receipt["status"], "failed")
        self.assertIn("exporter blew up", receipt["message"])
        self.assertEqual([o.name for o in self.bpy.data.objects.values() if o.selected], ["Cube"])

    def test_export_refusals_never_reach_bpy_or_disk(self):
        (self.root / "out" / "taken.glb").write_bytes(b"old")
        denied = [{"filepath": 5}, {"filepath": "a.glb", "selection": []}, {"filepath": "a.glb", "selection": "Cube"},
                  {"filepath": "a.glb", "selection": [3]}, {"filepath": "a.glb", "extras": "yes"}, {"filepath": "a.glb", "yUp": 1}]
        for case in denied:  # the table refuses these at admission
            self.assertEqual(self.run_action(action="exportGltf", **case)["status"], "denied", case)
        cases = [
            {"filepath": "a.obj"}, {"filepath": "a"}, {"filepath": ""},
            {"filepath": "../a.glb"}, {"filepath": str(self.root / "a.glb")},
            {"filepath": "taken.glb"},
            {"filepath": "a.glb", "selection": ["Nope"]},
            {"filepath": "a.glb", "selection": ["Cube", "Nope"]},
        ]
        for case in cases:
            self.assertEqual(self.run_action(action="exportGltf", **case)["status"], "failed", case)
        self.assertEqual(self.bpy.exported, [])
        self.assertEqual((self.root / "out" / "taken.glb").read_bytes(), b"old")
        self.assertEqual(sorted(p.name for p in (self.root / "out").iterdir()), ["taken.glb"])
        self.assertIn("already exists", self.run_action(action="exportGltf", filepath="taken.glb")["message"])

    def test_export_gltf_writes_its_bin_and_textures_beside_it_and_nothing_else(self):
        self.bpy.export_siblings = ["tex.png"]
        receipt = self.run_action(action="exportGltf", filepath="sub/a.gltf")
        self.assertEqual(receipt["status"], "accepted", receipt)
        self.assertEqual(sorted(p.name for p in (self.root / "out" / "sub").iterdir()), ["a.bin", "a.gltf", "tex.png"])
        self.assertEqual(sorted(p.name for p in (self.root / "out").iterdir()), ["sub"])  # no staging folder left

    def test_export_gltf_refuses_an_existing_bin_sibling_and_keeps_it(self):
        (self.root / "out" / "a.bin").write_bytes(b"old")
        receipt = self.run_action(action="exportGltf", filepath="a.gltf")
        self.assertEqual(receipt["status"], "failed")
        self.assertIn("a.bin", receipt["message"])
        self.assertEqual((self.root / "out" / "a.bin").read_bytes(), b"old")
        self.assertEqual(sorted(p.name for p in (self.root / "out").iterdir()), ["a.bin"])

    def test_export_gltf_never_overwrites_a_texture_the_exporter_writes(self):
        (self.root / "out" / "tex.png").write_bytes(b"old")
        self.bpy.export_siblings = ["tex.png"]
        receipt = self.run_action(action="exportGltf", filepath="a.gltf")
        self.assertEqual(receipt["status"], "failed")
        self.assertIn("tex.png", receipt["message"])
        self.assertEqual((self.root / "out" / "tex.png").read_bytes(), b"old")
        self.assertEqual(sorted(p.name for p in (self.root / "out").iterdir()), ["tex.png"])  # no a.gltf, no a.bin

    def test_a_failed_export_leaves_no_file_no_folder_and_the_name_can_be_retried(self):
        self.bpy.export_raises_after_writing = "exporter died midway"
        receipt = self.run_action(action="exportGltf", filepath="new/deep/a.glb")
        self.assertEqual(receipt["status"], "failed")
        self.assertEqual(list((self.root / "out").iterdir()), [])
        self.bpy.export_raises_after_writing = None
        retry = self.run_action(action="exportGltf", filepath="new/deep/a.glb")
        self.assertEqual(retry["status"], "accepted", retry)
        self.assertTrue((self.root / "out" / "new" / "deep" / "a.glb").is_file())

    def test_a_move_that_fails_partway_rolls_back_so_the_target_is_untouched_and_retry_works(self):
        self.bpy.export_siblings = ["tex1.png", "tex2.png"]
        real_rename = os.rename
        calls = []

        def fail_on_third(src, dst):
            calls.append(dst)
            if len(calls) == 3:
                raise OSError("disk full")
            return real_rename(src, dst)

        with mock.patch.object(bt.os, "rename", fail_on_third):
            receipt = self.run_action(action="exportGltf", filepath="sub/a.gltf")
        self.assertEqual(receipt["status"], "failed")
        self.assertGreaterEqual(len(calls), 3)
        self.assertEqual(list((self.root / "out").iterdir()), [])  # nothing moved stays; no staging, no new folder
        retry = self.run_action(action="exportGltf", filepath="sub/a.gltf")
        self.assertEqual(retry["status"], "accepted", retry)
        self.assertEqual(sorted(p.name for p in (self.root / "out" / "sub").iterdir()),
                         ["a.bin", "a.gltf", "tex1.png", "tex2.png"])

    HOLD_STAGE = (
        "import sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import types\n"
        "pkg = types.ModuleType('brokkr_bridge'); pkg.__path__ = [sys.argv[1] + '/brokkr_bridge']\n"
        "sys.modules['brokkr_bridge'] = pkg\n"
        "from brokkr_bridge import blender_target as bt\n"
        "from pathlib import Path\n"
        "stage, fd = bt._open_stage(Path(sys.argv[2]))\n"
        "print(stage, flush=True)\n"
        "sys.stdin.read()\n")

    def start_export_holding_a_stage(self):
        import subprocess
        child = subprocess.Popen([sys.executable, "-c", self.HOLD_STAGE, str(ADDON.parent), str(self.root / "out")],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(child.kill)
        self.addCleanup(child.wait)
        self.addCleanup(child.stdout.close)
        self.addCleanup(child.stdin.close)
        return child, Path(child.stdout.readline().strip())

    def test_a_sweep_spares_another_processs_live_stage_and_removes_a_killed_ones(self):
        child, stage = self.start_export_holding_a_stage()
        (stage / "a.glb").write_bytes(b"in flight")
        os.utime(stage, (0, 0))  # old by any clock: only the lock decides
        bt._sweep_stale_stages(self.root / "out")
        self.assertTrue((stage / "a.glb").exists())
        self.assertEqual(self.run_action(action="exportGltf", filepath="b.glb")["status"], "accepted")
        self.assertTrue((stage / "a.glb").exists())  # an export in this process swept too
        child.kill()
        child.wait()
        bt._sweep_stale_stages(self.root / "out")
        self.assertFalse(stage.exists())

    def test_a_stage_killed_at_each_step_is_swept_by_the_next_export(self):
        out = self.root / "out"
        lock_only = out / ".brokkr-export-1.lock"  # killed after taking the lock, before making the folder
        lock_only.write_bytes(b"")
        empty = out / ".brokkr-export-2"  # killed after making the folder, before staging anything
        empty.mkdir()
        (out / ".brokkr-export-2.lock").write_bytes(b"")
        mid = out / ".brokkr-export-3"  # killed mid-export with files staged
        mid.mkdir()
        (mid / "a.glb").write_bytes(b"half")
        (out / ".brokkr-export-3.lock").write_bytes(b"")
        self.assertEqual(self.run_action(action="exportGltf", filepath="b.glb")["status"], "accepted")
        self.assertEqual([p.name for p in out.iterdir()], ["b.glb"])

    def test_a_stage_made_the_old_way_is_swept_with_its_journal_so_the_export_can_retry(self):
        out = self.root / "out"
        out.mkdir(exist_ok=True)
        (out / "a.glb").write_bytes(b"left by a failed rollback")
        old = out / ".brokkr-export-old"
        old.mkdir()
        (old / ".brokkr-lock").write_bytes(b"")
        (old / ".brokkr-journal").write_text("a.glb", encoding="utf-8")
        unlocked = out / ".brokkr-export-nolock"
        unlocked.mkdir()
        self.assertEqual(self.run_action(action="exportGltf", filepath="a.glb")["status"], "accepted")
        self.assertEqual([p.name for p in out.iterdir()], ["a.glb"])
        self.assertNotEqual((out / "a.glb").read_bytes(), b"left by a failed rollback")

    def test_a_stage_whose_lock_a_sweep_briefly_holds_is_locked_after_a_short_wait(self):
        calls = []
        real = bt._try_lock

        def busy_twice(fd):
            calls.append(fd)
            return len(calls) > 2 and real(fd)

        with mock.patch.object(bt, "_try_lock", busy_twice):
            stage, fd = bt._open_stage(self.root / "out")
        os.close(fd)
        self.assertEqual(len(calls), 3)

    def test_a_lock_file_the_os_will_not_unlink_is_left_for_the_next_sweep(self):
        stage, fd = bt._open_stage(self.root / "out")
        with mock.patch.object(Path, "unlink", side_effect=PermissionError("held")):
            bt._close_stage(stage, fd)  # no error
        self.assertTrue(bt._stage_lock_path(stage).exists())
        bt._sweep_stale_stages(self.root / "out")
        self.assertEqual(list((self.root / "out").iterdir()), [])

    def test_every_stage_is_locked_before_its_folder_exists(self):
        real_mkdir = Path.mkdir
        seen = []

        def watch(path, *args, **kw):
            if path.name.startswith(bt.EXPORT_STAGE_PREFIX):
                seen.append(bt._stage_lock_path(path).exists())
            return real_mkdir(path, *args, **kw)

        with mock.patch.object(Path, "mkdir", watch):
            stage, fd = bt._open_stage(self.root / "out")
        os.close(fd)
        self.assertEqual(seen, [True])

    def test_a_concurrent_sweep_during_a_failed_move_never_loses_the_journal(self):
        self.bpy.export_siblings = ["tex1.png"]
        real_rename = os.rename
        real_write = Path.write_text
        calls = []

        def fail_forever_from_third(src, dst):
            calls.append(dst)
            if len(calls) >= 3:
                raise OSError("disk gone")
            return real_rename(src, dst)

        def sweep_then_write(path, *args, **kw):
            if path.name == bt.STAGE_JOURNAL:
                bt._sweep_stale_stages(self.root / "out")  # another export's sweep, mid-failure
                self.assertTrue(path.parent.is_dir())
            return real_write(path, *args, **kw)

        with mock.patch.object(bt.os, "rename", fail_forever_from_third),                 mock.patch.object(Path, "write_text", sweep_then_write):
            receipt = self.run_action(action="exportGltf", filepath="sub/a.gltf")
        self.assertIn("could not be rolled back", receipt["message"])
        journals = list((self.root / "out").glob("**/" + bt.STAGE_JOURNAL))
        self.assertEqual(len(journals), 1)
        self.assertIn("a.bin", journals[0].read_text(encoding="utf-8"))

    def test_a_failed_rollback_is_refused_loudly_naming_the_files_and_the_next_export_recovers(self):
        self.bpy.export_siblings = ["tex1.png"]
        real_rename = os.rename
        calls = []

        def fail_forever_from_third(src, dst):
            calls.append(dst)
            if len(calls) >= 3:
                raise OSError("disk gone")
            return real_rename(src, dst)

        with mock.patch.object(bt.os, "rename", fail_forever_from_third):
            receipt = self.run_action(action="exportGltf", filepath="sub/a.gltf")
        self.assertEqual(receipt["status"], "failed")
        self.assertIn("could not be rolled back", receipt["message"])
        self.assertIn("sub/a.bin", receipt["message"])
        self.assertIn("sub/a.gltf", receipt["message"])
        self.assertTrue((self.root / "out" / "sub" / "a.bin").exists())
        retry = self.run_action(action="exportGltf", filepath="sub/a.gltf")
        self.assertEqual(retry["status"], "accepted", retry)
        self.assertEqual(sorted(p.name for p in (self.root / "out").rglob("*") if p.is_file()),
                         ["a.bin", "a.gltf", "tex1.png"])
        self.assertEqual([p.name for p in (self.root / "out").iterdir()], ["sub"])  # no stage left

    def test_a_failed_texture_subfolder_move_leaves_no_empty_folder(self):
        self.bpy.export_siblings = []
        real_rename = os.rename

        def fail_the_texture(src, dst):
            if "textures" in str(dst):
                raise OSError("no")
            return real_rename(src, dst)

        orig = self.bpy.export_gltf

        def with_subfolder(mode, undo, **kw):
            result = orig(mode, undo, **kw)
            target = Path(kw["filepath"])
            (target.parent / "textures").mkdir()
            (target.parent / "textures" / "t.png").write_bytes(b"t")
            return result

        self.bpy.ops.export_scene.gltf = with_subfolder
        with mock.patch.object(bt.os, "rename", fail_the_texture):
            receipt = self.run_action(action="exportGltf", filepath="a.gltf")
        self.assertEqual(receipt["status"], "failed")
        self.assertEqual(list((self.root / "out").iterdir()), [])

    def test_export_refuses_a_symlinked_folder(self):
        try:
            os.symlink(self.root, self.root / "out" / "link")
        except OSError:
            self.skipTest("the OS denies symlink creation to this user")
        self.assertEqual(self.run_action(action="exportGltf", filepath="link/a.glb")["status"], "failed")
        self.assertEqual(self.bpy.exported, [])

    def test_export_disabled_without_output_dir(self):
        self.target.configure_action_dirs(str(self.root / "in"), "")
        self.assertEqual(self.run_action(action="exportGltf", filepath="a.glb")["status"], "failed")

    def test_export_cancelled_or_no_file_is_failed(self):
        self.bpy.export_result = {"CANCELLED"}
        self.assertEqual(self.run_action(action="exportGltf", filepath="a.glb")["status"], "failed")
        self.bpy.export_result, self.bpy.export_writes = {"FINISHED"}, False
        receipt = self.run_action(action="exportGltf", filepath="b.glb")
        self.assertEqual((receipt["status"], receipt["message"]), ("failed", "glTF export wrote no file."))

    def test_export_names_the_missing_selection_object(self):
        receipt = self.run_action(action="exportGltf", filepath="a.glb", selection=["Cube", "Nope"])
        self.assertEqual(receipt["message"], "Selection object was not found: Nope")

    def test_export_is_advertised(self):
        self.assertIn("asset.export.gltf", bt.CAPABILITIES)

    # renderStill
    def test_render_still_writes_inside_output_dir_and_restores_settings(self):
        receipt = self.run_action(action="renderStill", outputPath="shots/a.png", engine="CYCLES",
                                  resolutionX=640, resolutionY=360, cameraName="Cam")
        self.assertEqual(receipt["status"], "accepted")
        engine, x, y, filepath, fmt, camera = self.bpy.rendered[0]
        self.assertEqual((engine, x, y, fmt), ("CYCLES", 640, 360, "PNG"))
        self.assertEqual(filepath, str(self.root / "out" / "shots" / "a.png"))
        self.assertIs(camera, self.bpy.cam)
        render = self.bpy.scene.render
        self.assertEqual((render.engine, render.resolution_x, render.resolution_y, render.filepath),
                         ("BLENDER_EEVEE", 1920, 1080, "//old"))
        self.assertIsNone(self.bpy.scene.camera)

    def test_render_still_restores_settings_when_the_render_fails(self):
        def boom(*a, **kw):
            raise RuntimeError("render failed")
        self.bpy.ops.render.render = boom
        self.assertEqual(self.run_action(action="renderStill", outputPath="a.png", engine="CYCLES")["status"], "failed")
        self.assertEqual(self.bpy.scene.render.engine, "BLENDER_EEVEE")

    def test_render_still_outside_the_output_dir_or_with_bad_input_never_renders(self):
        for case in ({"outputPath": "a.png", "resolutionX": 0}, {"outputPath": "a.png", "resolutionX": 3},
                     {"outputPath": "a.png", "resolutionX": 99999}, {"outputPath": "a.png", "resolutionX": 10.5},
                     {"outputPath": "a.png", "engine": ""}, {"outputPath": "a.png", "resolutionY": "x"}):
            self.assertEqual(self.run_action(action="renderStill", **case)["status"], "denied", case)
        cases = [{"outputPath": "../a.png"}, {"outputPath": str(self.root / "a.png")}, {"outputPath": "a.txt"},
                 {"outputPath": ""}, {"outputPath": "a.png", "engine": "NOPE"}, {"outputPath": "a.png", "engine": "cycles"},
                 {"outputPath": "a.png", "cameraName": "Lamp"}]
        for case in cases:
            self.assertEqual(self.run_action(action="renderStill", **case)["status"], "failed", case)
        self.assertEqual(self.bpy.rendered, [])
        self.target.configure_action_dirs(str(self.root / "in"), "")
        self.assertEqual(self.run_action(action="renderStill", outputPath="a.png")["status"], "failed")

    # createObject
    def test_create_object_makes_the_four_admitted_types(self):
        for kind in ("MESH", "LIGHT", "CAMERA", "EMPTY"):
            receipt = self.run_action(action="createObject", objectType=kind, name="N")
            self.assertEqual(receipt["status"], "accepted", kind)
            self.assertEqual(self.bpy.created[-1][0], kind)
        self.assertEqual(self.run_action(action="createObject", objectType="MESH", meshType="CUBE")["status"], "accepted")

    def test_create_object_refuses_other_types_naming_the_field_and_the_allowed_set(self):
        for kind in ("TEXT", "CURVE", "mesh", ""):
            receipt = self.run_action(action="createObject", objectType=kind)
            self.assertEqual(receipt["status"], "denied", kind)
            self.assertEqual(receipt["message"], "objectType must be one of MESH, LIGHT, CAMERA, EMPTY.")
        receipt = self.run_action(action="createObject", objectType=3)
        self.assertEqual((receipt["status"], receipt["message"]), ("denied", "objectType must be a string."))
        self.assertEqual(self.bpy.created, [])
        self.assertEqual(self.run_action(action="createObject", objectType=None)["status"], "accepted")  # null is absent: EMPTY
        self.assertEqual(self.bpy.created[-1][0], "EMPTY")

    def test_create_object_refuses_a_mesh_type_other_than_cube(self):
        for mesh_type in ("CYLINDER", "", 1, " CUBE", "CUBE ", "cube"):
            receipt = self.run_action(action="createObject", objectType="MESH", meshType=mesh_type)
            self.assertEqual(receipt["status"], "denied", mesh_type)
            self.assertIn("meshType must be", receipt["message"])
        self.assertEqual(self.bpy.created, [])

    def test_mesh_type_on_a_non_mesh_object_is_refused_not_ignored(self):
        for object_type in ("LIGHT", "EMPTY", "CAMERA"):
            receipt = self.run_action(action="createObject", objectType=object_type, meshType="CUBE")
            self.assertEqual(receipt["status"], "denied", object_type)
            self.assertEqual(receipt["message"], "meshType applies only when objectType is one of MESH.")
        self.assertEqual(self.run_action(action="createObject", meshType="CUBE")["status"], "denied")  # objectType absent is EMPTY
        self.assertEqual(self.bpy.created, [])

    # renderStill: GPU engines that would abort a headless Blender
    def test_render_still_refuses_gpu_engines_headless_when_a_test_render_fails(self):
        self.bpy.app.background = True
        for engine in ("BLENDER_WORKBENCH", "BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
            self.bpy.scene.render.ENGINES = FakeRender.ENGINES + ("BLENDER_EEVEE_NEXT",)
            with mock.patch.object(bt, "gl_render_failure", return_value="a one-pixel test render exited with status 134"):
                receipt = self.run_action(action="renderStill", outputPath="a.png", engine=engine)
            self.assertEqual(receipt["status"], "failed", engine)
            self.assertIn("one-pixel test render", receipt["message"])
            self.assertIn("CYCLES", receipt["message"])
        self.assertEqual(self.bpy.rendered, [])
        self.assertEqual(self.bpy.scene.render.engine, "BLENDER_EEVEE")

    def test_render_still_refuses_the_scene_engine_too_and_leaves_no_folder(self):
        self.bpy.app.background = True  # scene engine is BLENDER_EEVEE
        with mock.patch.object(bt, "gl_render_failure", return_value="a one-pixel test render exited with status 134"):
            receipt = self.run_action(action="renderStill", outputPath="shots/a.png")
        self.assertEqual(receipt["status"], "failed")
        self.assertFalse((self.root / "out" / "shots").exists())

    def test_render_still_gl_check_spares_cycles_foreground_and_a_working_test_render(self):
        probe = mock.Mock(return_value="a one-pixel test render exited with status 134")
        with mock.patch.object(bt, "gl_render_failure", probe):
            self.bpy.app.background = True
            self.assertEqual(self.run_action(action="renderStill", outputPath="a.png", engine="CYCLES")["status"], "accepted")
            probe.assert_not_called()
            self.bpy.app.background = False
            self.assertEqual(self.run_action(action="renderStill", outputPath="b.png", engine="BLENDER_WORKBENCH")["status"], "accepted")
            probe.assert_not_called()
            self.bpy.app.background = True
            probe.return_value = None
            self.assertEqual(self.run_action(action="renderStill", outputPath="c.png", engine="BLENDER_WORKBENCH")["status"], "accepted")

    def fake_blender(self, status, marker=True):
        """A stand-in Blender binary: a script that ignores its arguments, prints the probe's completion
        marker (or not) and exits with status."""
        if os.name == "nt":
            path = self.root / "fake_blender.cmd"
            path.write_text("@echo off\r\n" + ("echo BROKKR_GL_PROBE_OK\r\n" if marker else "") + f"exit /b {status}\r\n")
        else:
            path = self.root / "fake_blender.sh"
            path.write_text("#!/bin/sh\n" + ("echo BROKKR_GL_PROBE_OK\n" if marker else "") + f"exit {status}\n")
            path.chmod(0o755)
        return str(path)

    def test_gl_probe_passes_when_the_test_render_finishes_and_says_so(self):
        bt.gl_render_failure.cache_clear()
        self.addCleanup(bt.gl_render_failure.cache_clear)
        self.assertIsNone(bt.gl_render_failure(self.fake_blender(0), "BLENDER_EEVEE"))

    def test_gl_probe_fails_on_an_abort_a_missing_marker_a_hang_and_an_unknown_binary(self):
        bt.gl_render_failure.cache_clear()
        self.addCleanup(bt.gl_render_failure.cache_clear)
        self.assertIn("status 3", bt.gl_render_failure(self.fake_blender(3), "BLENDER_EEVEE"))
        self.assertIn("status 0", bt.gl_render_failure(self.fake_blender(0, marker=False), "BLENDER_WORKBENCH"))
        with mock.patch.object(bt, "GL_PROBE_TIMEOUT_SECONDS", 0.001):
            self.assertIn("did not finish", bt.gl_render_failure(self.fake_blender(0), "BLENDER_EEVEE_NEXT"))
        self.assertIn("unknown", bt.gl_render_failure("", "BLENDER_EEVEE"))
        self.assertIn("unknown", bt.gl_render_failure(str(self.root / "missing"), "BLENDER_EEVEE"))

    def slow_blender(self):
        """A stand-in that starts a child which holds the output pipe for 30 s."""
        if os.name == "nt":
            path = self.root / "slow_blender.cmd"
            path.write_text("@echo off\r\nping -n 30 127.0.0.1 >nul\r\n")
        else:
            path = self.root / "slow_blender.sh"
            path.write_text("#!/bin/sh\nsleep 30\necho BROKKR_GL_PROBE_OK\n")
            path.chmod(0o755)
        return path

    def test_gl_probe_timeout_returns_on_time_killing_the_childs_children_and_is_not_cached(self):
        import time
        bt.gl_render_failure.cache_clear()
        self.addCleanup(bt.gl_render_failure.cache_clear)
        slow = self.slow_blender()
        with mock.patch.object(bt, "GL_PROBE_TIMEOUT_SECONDS", 1):
            started = time.monotonic()
            failure = bt.gl_render_failure(str(slow), "BLENDER_EEVEE")
            took = time.monotonic() - started
        self.assertIn("did not finish", failure)
        self.assertLess(took, 10)
        # the same binary and engine, now fast: a timeout was not remembered
        slow.unlink()
        fast = self.fake_blender(0)
        os.replace(fast, str(slow.with_suffix(Path(fast).suffix)))
        self.assertIsNone(bt.gl_render_failure(str(slow.with_suffix(Path(fast).suffix)), "BLENDER_EEVEE"))

    def test_gl_probe_caches_a_definite_abort_and_forgets_an_unstartable_binary(self):
        bt.gl_render_failure.cache_clear()
        self.addCleanup(bt.gl_render_failure.cache_clear)
        binary = self.fake_blender(3)
        self.assertIn("status 3", bt.gl_render_failure(binary, "BLENDER_EEVEE"))
        self.fake_blender(0)  # same path, now a working binary: the abort is still the answer
        self.assertIn("status 3", bt.gl_render_failure(binary, "BLENDER_EEVEE"))
        with mock.patch.object(bt.subprocess, "Popen", side_effect=OSError("denied")):
            self.assertIn("could not start", bt.gl_render_failure(binary, "BLENDER_WORKBENCH"))
        self.assertIsNone(bt.gl_render_failure(binary, "BLENDER_WORKBENCH"))

    def test_gl_probe_runs_once_per_binary_and_engine(self):
        bt.gl_render_failure.cache_clear()
        self.addCleanup(bt.gl_render_failure.cache_clear)
        binary = self.fake_blender(0)
        with mock.patch.object(bt.subprocess, "Popen", wraps=bt.subprocess.Popen) as run:
            bt.gl_render_failure(binary, "BLENDER_EEVEE")
            bt.gl_render_failure(binary, "BLENDER_EEVEE")
            bt.gl_render_failure(binary, "BLENDER_WORKBENCH")
        self.assertEqual(run.call_count, 2)

    def test_render_still_end_to_end_with_a_binary_that_aborts_and_one_that_renders(self):
        bt.gl_render_failure.cache_clear()
        self.addCleanup(bt.gl_render_failure.cache_clear)
        self.bpy.app.background = True
        self.bpy.app.binary_path = self.fake_blender(134)
        refused = self.run_action(action="renderStill", outputPath="a.png")
        self.assertEqual(refused["status"], "failed")
        self.assertIn("status 134", refused["message"])
        self.assertEqual(self.bpy.rendered, [])
        bt.gl_render_failure.cache_clear()
        self.bpy.app.binary_path = self.fake_blender(0)
        self.assertEqual(self.run_action(action="renderStill", outputPath="a.png")["status"], "accepted")

    # importGltf: names
    def test_import_refuses_drive_unc_extended_stream_and_device_names(self):
        for name in ("C:foo.glb", "C:\\x\\model.glb", "\\\\host\\share\\model.glb", "\\\\?\\C:\\model.glb",
                     "model.glb:stream", "/model.glb", "\\model.glb", "CON.glb", "sub/nul.glb", "model.glb.",
                     "model.glb ", "a\x00.glb", "..\\secret.glb"):
            self.assertEqual(self.run_action(action="importGltf", filepath=name)["status"], "failed", name)
        self.assertEqual(self.bpy.imported, [])

    def test_import_refuses_a_symlinked_folder_even_when_it_points_elsewhere_inside_the_root(self):
        (self.root / "in" / "real").mkdir()
        (self.root / "in" / "real" / "m.glb").write_bytes(glb_bytes())
        try:
            os.symlink(self.root / "in" / "real", self.root / "in" / "alias", target_is_directory=True)
            os.symlink(self.root, self.root / "in" / "up", target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        for name in ("alias/m.glb", "up/secret.glb"):
            self.assertEqual(self.run_action(action="importGltf", filepath=name)["status"], "failed", name)
        self.assertEqual(self.run_action(action="importGltf", filepath="real/m.glb")["status"], "accepted")

    # importGltf: references inside the glTF
    def write_gltf(self, name, document, glb=False):
        path = self.root / "in" / name
        if glb:
            path.write_bytes(glb_bytes(document))
        else:
            path.write_text(json.dumps(document))
        return path

    def test_gltf_with_references_inside_the_root_and_data_uris_is_imported(self):
        (self.root / "in" / "tex").mkdir()
        (self.root / "in" / "tex" / "a.png").write_bytes(b"png")
        (self.root / "in" / "m.bin").write_bytes(b"bin")
        for glb, name in ((False, "ok.gltf"), (True, "ok.glb")):
            self.write_gltf(name, {"asset": {"version": "2.0"},
                                   "buffers": [{"uri": "m.bin", "byteLength": 3},
                                               {"uri": "data:application/octet-stream;base64,AAAA", "byteLength": 3}],
                                   "images": [{"uri": "tex/a%2Epng"}]}, glb=glb)
            self.assertEqual(self.run_action(action="importGltf", filepath=name)["status"], "accepted", name)
        self.assertEqual(len(self.bpy.imported), 2)

    def test_gltf_references_that_leave_the_root_or_name_a_scheme_are_refused(self):
        bad = ["../secret.glb", "..\\secret.glb", "%2e%2e/secret.glb", "/etc/passwd", "\\\\host\\share\\x.bin",
               "C:\\Windows\\x.bin", "C:x.bin", "file:///etc/passwd", "http://example.com/x.bin",
               "x.bin:stream", "sub/../../secret.glb", "CON", "x.bin."]
        for kind in ("buffers", "images"):
            for uri in bad:
                for glb in (False, True):
                    name = f"bad{glb}.{'glb' if glb else 'gltf'}"
                    self.write_gltf(name, {"asset": {"version": "2.0"}, kind: [{"uri": uri}]}, glb=glb)
                    receipt = self.run_action(action="importGltf", filepath=name)
                    self.assertEqual(receipt["status"], "failed", (kind, uri, glb))
        self.assertEqual(self.bpy.imported, [])

    def test_gltf_reference_through_a_symlink_that_escapes_is_refused(self):
        try:
            os.symlink(self.root / "secret.glb", self.root / "in" / "buf.bin")
        except OSError:
            self.skipTest("symlinks unavailable")
        self.write_gltf("link.gltf", {"asset": {"version": "2.0"}, "buffers": [{"uri": "buf.bin"}]})
        receipt = self.run_action(action="importGltf", filepath="link.gltf")
        self.assertEqual(receipt["status"], "failed")
        self.assertIn("link", receipt["message"])  # the rule that fired, not a generic "outside"
        self.assertEqual(self.bpy.imported, [])

    def test_gltf_reference_to_a_missing_file_is_refused(self):
        try:
            os.symlink(self.root / "nowhere.bin", self.root / "in" / "dangling.bin")
            dangling = True
        except OSError:
            dangling = False
        for kind in ("buffers", "images"):
            for uri in ["absent.bin", "sub/absent.png"] + (["dangling.bin"] if dangling else []):
                self.write_gltf("miss.gltf", {"asset": {"version": "2.0"}, kind: [{"uri": uri}]})
                receipt = self.run_action(action="importGltf", filepath="miss.gltf")
                self.assertEqual(receipt["status"], "failed", (kind, uri))
                self.assertRegex(receipt["message"], "does not exist|link", (kind, uri))
        self.assertEqual(self.bpy.imported, [])

    def test_malformed_gltf_is_refused(self):
        (self.root / "in" / "junk.gltf").write_text("{not json")
        (self.root / "in" / "list.gltf").write_text("[]")
        (self.root / "in" / "trunc.glb").write_bytes(glb_bytes()[:21])
        (self.root / "in" / "notglb.glb").write_bytes(b"GLTF" + bytes(30))
        (self.root / "in" / "uri.gltf").write_text(json.dumps({"buffers": [{"uri": 5}]}))
        for name in ("junk.gltf", "list.gltf", "trunc.glb", "notglb.glb", "uri.gltf"):
            self.assertEqual(self.run_action(action="importGltf", filepath=name)["status"], "failed", name)
        self.assertEqual(self.bpy.imported, [])

    def test_import_is_refused_when_the_file_changes_between_check_and_use(self):
        target_file = self.root / "in" / "model.glb"
        original = sa.gltf_references

        def swap_after_check(path):
            result = original(path)
            target_file.write_bytes(glb_bytes({"asset": {"version": "2.0"}, "extras": "x" * 50}))
            return result
        with mock.patch.object(sa, "gltf_references", swap_after_check):
            receipt = self.run_action(action="importGltf", filepath="model.glb")
        self.assertEqual(receipt["status"], "failed")
        self.assertIn("changed", receipt["message"])
        self.assertEqual(self.bpy.imported, [])

    # renderStill: existing names and links
    def test_render_refuses_an_existing_file_symlink_dangling_symlink_or_hardlink(self):
        out = self.root / "out"
        (out / "taken.png").write_bytes(b"old")
        cases = ["taken.png"]
        try:
            os.symlink(self.root / "secret.glb", out / "sym.png")
            os.symlink(self.root / "nowhere.png", out / "dangling.png")
            os.link(self.root / "secret.glb", out / "hard.png")
            cases += ["sym.png", "dangling.png", "hard.png"]
        except OSError:
            pass
        for name in cases:
            self.assertEqual(self.run_action(action="renderStill", outputPath=name)["status"], "failed", name)
        self.assertEqual(self.bpy.rendered, [])
        self.assertEqual((out / "taken.png").read_bytes(), b"old")

    def test_render_refuses_a_symlinked_output_folder(self):
        outside = self.root / "outside"
        outside.mkdir()
        try:
            os.symlink(outside, self.root / "out" / "dir", target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertEqual(self.run_action(action="renderStill", outputPath="dir/a.png")["status"], "failed")
        self.assertEqual(self.bpy.rendered, [])
        self.assertEqual(list(outside.iterdir()), [])

    def test_a_refused_render_leaves_no_folders_behind(self):
        (self.root / "out" / "taken").mkdir()
        (self.root / "out" / "taken" / "a.png").write_bytes(b"x")
        for case in ({"outputPath": "new/deep/a.png", "engine": "NOPE"},
                     {"outputPath": "new/deep/a.png", "cameraName": "Nope"}, {"outputPath": "new/deep/a.txt"},
                     {"outputPath": "taken/a.png"}):
            self.assertEqual(self.run_action(action="renderStill", **case)["status"], "failed", case)
        for case in ({"outputPath": "new/deep/a.png", "resolutionX": 0}, {"outputPath": "new/deep/a.png", "engine": ""}):
            self.assertEqual(self.run_action(action="renderStill", **case)["status"], "denied", case)
        self.assertIn("already exists", self.run_action(action="renderStill", outputPath="taken/a.png")["message"])
        self.assertEqual(sorted(p.name for p in (self.root / "out").iterdir()), ["taken"])
        self.assertEqual(self.bpy.rendered, [])

    def test_render_refuses_drive_unc_extended_stream_and_device_names(self):
        for name in ("C:a.png", "C:\\a.png", "\\\\host\\share\\a.png", "\\\\?\\C:\\a.png", "a.png:stream",
                     "/a.png", "NUL.png", "a.png.", "x/../a.png"):
            self.assertEqual(self.run_action(action="renderStill", outputPath=name)["status"], "failed", name)
        self.assertEqual(self.bpy.rendered, [])

    def test_render_is_refused_when_a_link_appears_after_the_check(self):
        outside = self.root / "outside"
        outside.mkdir()
        real_mkdir = Path.mkdir

        def swap(self_path, *args, **kwargs):
            real_mkdir(self_path, *args, **kwargs)
            if self_path.name == "late":
                self_path.rmdir()
                os.symlink(outside, self_path, target_is_directory=True)
        try:
            with mock.patch.object(Path, "mkdir", swap):
                receipt = self.run_action(action="renderStill", outputPath="late/a.png")
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertEqual(receipt["status"], "failed")
        self.assertEqual(self.bpy.rendered, [])

    def test_capabilities_advertise_the_new_actions(self):
        for capability in ("asset.import.gltf", "camera.write", "light.write", "world.write", "render.still"):
            self.assertIn(capability, bt.CAPABILITIES)


class PathTests(unittest.TestCase):
    def test_resolve_inside_takes_plain_relative_paths_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self.assertEqual(sa.resolve_inside(tmp, "a/./b.png", "output"), root / "a" / "b.png")
            for name in ("a/../b.png", "a/../../b.png", "..", "", "."):
                with self.assertRaises(sa.ActionRefused, msg=name):
                    sa.resolve_inside(tmp, name, "output")

    def test_check_relative_refuses_device_names_however_windows_spells_them(self):
        # Windows drops spaces before the first dot (CON .txt is CON) and reads superscript digits as COM/LPT digits.
        for name in ("CON", "con", "CON .txt", "NUL .png", "sub/NUL  .png", "COM1", "COM\u00b9", "LPT\u00b2.txt", "LPT\u00b3",
                     "CONIN$", "a/PRN.tar.gz"):
            with self.assertRaisesRegex(sa.ActionRefused, "device", msg=name):
                sa.check_relative(name, "output")
        for name in ("CONSOLE.png", "COM10.png", "com.png", "a.CON.png", "NULL"):
            sa.check_relative(name, "output")

    def test_check_relative_itself_refuses_dotdot_and_nul(self):
        # Each rule on its own: resolve_inside's link walk also trips on '..', so only a
        # direct call proves the text rule.
        for name in ("a/../b", "..", "a\\..\\b", "a\x00b"):
            with self.assertRaises(sa.ActionRefused, msg=repr(name)):
                sa.check_relative(name, "output")
        self.assertEqual(sa.check_relative("a\\b/./c", "output"), ["a", "b", "c"])

    def test_a_component_the_os_refuses_to_resolve_counts_as_a_link(self):
        # Windows raises WinError 448 resolving some junctions; that is a link refusal, not a crash.
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "j").mkdir()
            real = Path.resolve

            def resolve(self, *args, **kwargs):
                if self.name == "j":
                    raise OSError(448, "untrusted mount point")
                return real(self, *args, **kwargs)

            with mock.patch.object(Path, "resolve", resolve):
                with self.assertRaisesRegex(sa.ActionRefused, "link"):
                    sa.resolve_inside(tmp, "j/x.png", "output")


if __name__ == "__main__":
    unittest.main()
