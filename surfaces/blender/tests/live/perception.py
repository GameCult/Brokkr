"""Live proof, in GUI Blender with the add-on installed as an extension, of perception, with real brokkr-ctl sends.

  BROKKR_SCRATCH=<scratch dir: the blend file is saved here, so the default '//.brokkr/blender-editor.ccmp' lands here>
  BROKKR_CTL=<path to the built brokkr-ctl>
  BROKKR_ADDON_MODULE=<default bl_ext.user_default.brokkr_bridge, the extension install>
  BROKKR_CULTLIB=<CultLib packages dir>
    blender --python perception.py -- <out>

Run it in Blender with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories
(Blender 5.3 ignores BLENDER_USER_RESOURCE_PATH; without them the operator's own extensions folder is used). The script
refuses to run when they are unset. The add-on's preferences are then the
defaults. The driver stands in for the operator's hands only: it saves the blend, ticks the sink and sets the render
output directory (the two preferences an operator sets), enters Edit Mode, selects, moves objects and presses undo.
Every intent is sent by brokkr-ctl and answered by the add-on's own timer. Writes <out>.result.json, then quits.
"""
import importlib
import json
import os
import shutil
import struct
import subprocess
import sys
import time
import traceback
from pathlib import Path

import bmesh
import bpy

import os as _os

for _name in ("BLENDER_USER_CONFIG", "BLENDER_USER_EXTENSIONS", "BLENDER_USER_SCRIPTS"):
    if not _os.environ.get(_name):  # this Blender ignores BLENDER_USER_RESOURCE_PATH: without these, her own extensions folder is used
        raise SystemExit(f"{_name} is not set: run this in private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories")
if _os.path.normcase(_os.path.abspath(bpy.utils.user_resource("EXTENSIONS"))) != _os.path.normcase(_os.path.abspath(_os.environ["BLENDER_USER_EXTENSIONS"])):
    raise SystemExit("Blender's extensions folder is not BLENDER_USER_EXTENSIONS; refusing to touch it")

SCRATCH = Path(os.environ["BROKKR_SCRATCH"]).resolve()
SCRATCH.mkdir(parents=True, exist_ok=True)
CTL = os.environ["BROKKR_CTL"]
OUT = sys.argv[sys.argv.index("--") + 1]
MODULE = os.environ.get("BROKKR_ADDON_MODULE", "bl_ext.user_default.brokkr_bridge")
R = {"blender": bpy.app.version_string, "module": MODULE, "checks": [], "notes": {}}

bpy.ops.preferences.addon_enable(module=MODULE)
addon = importlib.import_module(MODULE)
prefs = bpy.context.preferences.addons[MODULE].preferences
prefs.cultlib_py_src = os.environ.get("BROKKR_CULTLIB", prefs.cultlib_py_src)
adapter = addon.target()
STORE = SCRATCH / ".brokkr" / "blender-editor.ccmp"  # what the default blend-relative preference resolves to
ENV = dict(os.environ, EUREKA_INSTANCE="nibu", BROKKR_BLENDER_STORE=str(STORE), BROKKR_AGENT="hands")


def check(name, ok, detail=None):
    R["checks"].append({"name": name, "ok": bool(ok), "detail": detail})


def fields(text):
    out = {}
    for line in text.splitlines():
        key, _, value = line.partition(": ")
        try:
            out[key] = json.loads(value) if value[:1] in "[{0123456789" else value
        except ValueError:
            out[key] = value
    return out


def ctl(*args):
    """A brokkr-ctl run beside Blender's timers (it blocks until the receipt, and the add-on's timer answers it)."""
    proc = subprocess.Popen([CTL, "blender", *args], env=ENV, stdout=subprocess.PIPE, text=True)
    began = time.perf_counter()
    while proc.poll() is None:
        yield
    out = proc.stdout.read()
    return proc.returncode, fields(out), round((time.perf_counter() - began) * 1000)


def png_size(path):
    data = Path(path).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    return struct.unpack(">II", data[16:24])


def view3d():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                return window, area, next(r for r in area.regions if r.type == "WINDOW")


def snapshot():
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        bpy.ops.brokkr.capture_snapshot()
    return adapter.last_snapshot


def objects_named(prefix):
    return sorted(o.name for o in bpy.data.objects if o.name.startswith(prefix))


def mode_edit(on):
    window, area, region = view3d()
    cube = bpy.data.objects["Cube"]
    bpy.context.view_layer.objects.active = cube  # she clicks it first
    cube.select_set(True)
    with bpy.context.temp_override(window=window, area=area, region=region, active_object=cube, object=cube):
        bpy.ops.object.mode_set(mode="EDIT" if on else "OBJECT")


def flow():
    cube = bpy.data.objects["Cube"]
    window, area, region = view3d()
    R["notes"]["window_px"] = [window.width, window.height]
    R["notes"]["region_px"] = [region.width, region.height]
    R["notes"]["area_px"] = [area.width, area.height]

    # ---- a default install: the preferences are untouched except what the operator sets ----
    check("default install: the store preference is the blend-relative default",
          prefs.cultmesh_cache_path == "//.brokkr/blender-editor.ccmp", prefs.cultmesh_cache_path)
    bpy.ops.wm.save_as_mainfile(filepath=str(SCRATCH / "perception.blend"))
    prefs.output_dir = str(SCRATCH / "out")
    prefs.auto_drain_commands = True  # the operator ticks the sink
    yield 1.0
    snap = snapshot()
    check("the default blend-relative store was created beside the saved blend", STORE.is_file(), str(STORE))
    check("the snapshot carries sessionId, humanEditSeq 0, editSelection [] and per-object lastHumanEditSeq",
          snap["sessionId"] == adapter.session_id and snap["humanEditSeq"] == 0 and snap["editSelection"] == []
          and all(o["lastHumanEditSeq"] == 0 for o in snap["objects"]), [snap["sessionId"], snap["humanEditSeq"]])
    session = snap["sessionId"]

    # ---- look: her 3D view, scoped to the viewport ----
    code, r, ms = yield from ctl("look", "--note", "first look")
    R["notes"]["first_look"] = r
    R["notes"]["first_look_round_trip_ms"] = ms
    path = r.get("lookPath", "")
    size = png_size(path) if path and Path(path).is_file() else None
    check("look: exit 0, accepted, a lookPath PNG under <output>/look/<commandId>.png",
          code == 0 and r.get("status") == "accepted" and size is not None
          and Path(path).parent == (SCRATCH / "out" / "look") and Path(path).name == r["commandId"] + ".png", [code, r])
    check("look: the PNG is the 3D view's WINDOW region, not the Blender window and not the desktop",
          list(size) == R["notes"]["region_px"] and list(size) != R["notes"]["window_px"], [size, R["notes"]])
    check("look: no undo step, receipt names the session, edits so far 0, none edited since",
          r.get("undoLabel", "") == "" and r.get("sessionId") == session and r.get("humanEditSeq") == 0
          and r.get("humanEditsSinceLook") == 0 and r.get("editedSinceLook") == [], r)

    # ---- the agent's own edits are not hers ----
    seq_before = adapter.human_edit_seq
    code, r, _ = yield from ctl("send", "createObject", "--set", 'objectType="EMPTY"', "--set", 'name="AgentEmpty"')
    code2, r2, _ = yield from ctl("send", "setObjectTransform", "--set", 'targetObjectName="Cube"', "--set", "location=[0,0,0.5]")
    for _ in range(12):  # a deferred depsgraph update, if the turn left one behind, arrives within a few ticks
        yield 0.1
    check("agent turns (createObject, setObjectTransform) leave humanEditSeq unmoved, also after idle ticks",
          code == 0 and code2 == 0 and adapter.human_edit_seq == seq_before == 0
          and adapter.last_human_edit_seq("AgentEmpty") == 0 and adapter.last_human_edit_seq("Cube") == 0,
          [code, code2, adapter.human_edit_seq, adapter._last_human_edit])

    # ---- Edit Mode selection, read live, without leaving Edit Mode ----
    mode_edit(True)
    yield 0.3
    bm = bmesh.from_edit_mesh(cube.data)
    for v in bm.verts:
        v.select = False
    bm.verts.ensure_lookup_table()
    bm.verts[0].select = True
    bm.verts[3].select = True
    bm.select_flush_mode()
    bmesh.update_edit_mesh(cube.data)
    yield 0.3
    code, r, _ = yield from ctl("look")
    if r.get("lookPath"):
        shutil.copy(r["lookPath"], SCRATCH / "edit-look.png")
    sel = (r.get("editSelection") or [{}])[0]
    check("edit selection: look reads her two selected vertices live; the mode stays Edit Mode",
          code == 0 and sel.get("name") == "Cube" and sel.get("vertices") == [0, 3] and sel.get("verticesTotal") == 2
          and bpy.context.mode == "EDIT_MESH", [r.get("editSelection"), bpy.context.mode])
    code, r2, _ = yield from ctl("send", "setObjectTransform", "--set", 'targetObjectName="Cube"', "--set", "location=[0,0,3]")
    check("an object intent is refused while she is in Edit Mode (ruling in force); look was not", code == 2 and r2.get("status") == "denied",
          r2.get("message"))
    snap = snapshot()
    check("the snapshot's editSelection matches", snap["editSelection"][0]["vertices"] == [0, 3], snap["editSelection"])
    mode_edit(False)
    yield 0.3

    # ---- her edits: counters, and a follower that moves with its target ----
    follower = bpy.data.objects.new("Follower", bpy.data.meshes.new("FollowerMesh"))
    bpy.context.scene.collection.objects.link(follower)
    constraint = follower.constraints.new("COPY_LOCATION")
    constraint.target = cube
    constraint.use_y = False
    yield 0.5
    # Linking an object rebuilds the depsgraph relations and Blender flags other objects in that update: collateral
    # of her adding an object, recorded, not attributed to a move.
    R["notes"]["after_adding_follower"] = dict(adapter._last_human_edit)
    code, r, _ = yield from ctl("look")  # the marker: what she does next is "since this look"
    marker = r["humanEditSeq"]
    cube.location.x = 2.0  # her move
    yield 0.5
    cube.location.x = 4.0
    yield 0.5
    snap = snapshot()
    by = {o["name"]: o["lastHumanEditSeq"] for o in snap["objects"]}
    R["notes"]["after_moving_cube"] = {"marker": marker, "humanEditSeq": snap["humanEditSeq"], "last": by}
    check("her moves bump humanEditSeq; Cube and its constrained Follower carry the same last sequence, the untouched Light and Camera do not",
          snap["humanEditSeq"] > marker and by["Cube"] == by["Follower"] == snap["humanEditSeq"]
          and by["Light"] <= marker and by["Camera"] <= marker, [marker, snap["humanEditSeq"], by])
    code, r, _ = yield from ctl("look")
    check("the next look says what changed since the last one: exactly the moved Cube and its Follower",
          r["humanEditsSinceLook"] >= 2 and r["editedSinceLook"] == ["Cube", "Follower"], r)
    code, r, _ = yield from ctl("look")
    check("and a look right after it says nothing changed since", r["humanEditsSinceLook"] == 0 and r["editedSinceLook"] == [], r)

    # ---- scene-last-writer-wins and act-then-undo ----
    seq = adapter.human_edit_seq
    code, r, _ = yield from ctl("send", "setObjectTransform", "--set", 'targetObjectName="Cube"', "--set", "location=[9,9,9]")
    check("after her edit, the agent's action on the same object is accepted (last writer wins)", code == 0 and r.get("status") == "accepted"
          and tuple(round(c, 3) for c in bpy.data.objects["Cube"].location) == (9.0, 9.0, 9.0), r)
    check("and still did not count as hers", adapter.human_edit_seq == seq, [seq, adapter.human_edit_seq])
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        bpy.ops.ed.undo()  # her Ctrl+Z
    yield 0.5
    check("her Ctrl+Z takes the agent's step back and counts as hers",
          bpy.data.objects["Cube"].location.x != 9.0 and adapter.human_edit_seq > seq,
          [bpy.data.objects["Cube"].location.x, seq, adapter.human_edit_seq])

    # ---- a popup open over the view is in the picture, as she sees it ----
    window, area, region = view3d()
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.wm.call_menu("INVOKE_DEFAULT", name="VIEW3D_MT_add")
    yield 0.8
    code, r, _ = yield from ctl("look", "--note", "with the Add menu open")
    R["notes"]["popup_look"] = r.get("lookPath")
    if r.get("lookPath"):
        shutil.copy(r["lookPath"], SCRATCH / "popup-look.png")  # the look directory is pruned; this copy is for a human to see
    check("look with a popup open: accepted, a PNG of the same region size", code == 0 and r.get("lookPath")
          and list(png_size(r["lookPath"])) == R["notes"]["region_px"], r)

    # ---- prune to twenty ----
    for _ in range(24):
        yield from ctl("look")
    kept = sorted((SCRATCH / "out" / "look").glob("*.png"))
    check("after 30 looks the look directory holds exactly the newest 20 PNGs", len(kept) == 20, len(kept))

    # ---- refusals ----
    area.type = "OUTLINER"
    yield 0.3
    code, r, _ = yield from ctl("look")
    area.type = "VIEW_3D"
    check("no 3D view open: look is refused naming why, with no path", code == 2 and "3D" in r.get("message", "") and r.get("lookPath", "") == "", r)
    prefs.output_dir = ""
    code, r, _ = yield from ctl("look")
    prefs.output_dir = str(SCRATCH / "out")
    check("no output directory set: look is refused naming why", code == 2 and "output" in r.get("message", ""), r)
    code, r, _ = yield from ctl("look")
    check("the next look works again", code == 0, r)
    check("no add-on drain error", adapter.last_auto_drain_error == "", adapter.last_auto_drain_error)


gen = flow()
wait_until = 0.0


def write():
    R["ok"] = bool(R["checks"]) and all(c["ok"] for c in R["checks"]) and not R.get("errors")
    with open(OUT + ".result.json", "w") as f:
        json.dump(R, f, indent=1, default=str)


def runner():
    global wait_until
    try:
        delay = next(gen)
        return delay if isinstance(delay, (int, float)) and delay else 0.05
    except StopIteration:
        write()
        bpy.ops.wm.quit_blender()
        return None
    except Exception:
        R.setdefault("errors", []).append(traceback.format_exc())
        write()
        bpy.ops.wm.quit_blender()
        return None


bpy.app.timers.register(runner, first_interval=3.0)
