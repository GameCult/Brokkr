"""Live proof of the live-5 fix batch, in GUI Blender with the add-on installed as an extension, real brokkr-ctl looks.

Same environment as perception.py (BROKKR_SCRATCH, BROKKR_CTL, BROKKR_CULTLIB; private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS; the script refuses to run without them).
    blender --python perception_fixes.py -- <out>
The driver stands in for the operator: it saves the blend, ticks the sink, sets the output directory, minimises and
restores the Blender window (Windows ShowWindow on this process's own window), moves objects, enters Edit Mode.
"""
import ctypes
import importlib
import json
import os
import statistics
import subprocess
import sys
import time
import traceback
from ctypes import wintypes
from pathlib import Path

import bmesh
import bpy

import os as _os

for _name in ("BLENDER_USER_CONFIG", "BLENDER_USER_EXTENSIONS", "BLENDER_USER_SCRIPTS"):
    if not _os.environ.get(_name):  # this Blender ignores BLENDER_USER_RESOURCE_PATH: without these, her own extensions folder is used
        raise SystemExit(f"{_name} is not set: run this in private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories")
if _os.path.normcase(_os.path.abspath(bpy.utils.user_resource("EXTENSIONS"))) != _os.path.normcase(_os.path.abspath(_os.environ["BLENDER_USER_EXTENSIONS"])):
    raise SystemExit("Blender's extensions folder is not BLENDER_USER_EXTENSIONS; refusing to touch it")
import numpy

SCRATCH = Path(os.environ["BROKKR_SCRATCH"]).resolve()
CTL = os.environ["BROKKR_CTL"]
OUT = sys.argv[sys.argv.index("--") + 1]
MODULE = os.environ.get("BROKKR_ADDON_MODULE", "bl_ext.user_default.brokkr_bridge")
R = {"blender": bpy.app.version_string, "checks": [], "notes": {}}
bpy.ops.preferences.addon_enable(module=MODULE)
addon = importlib.import_module(MODULE)
prefs = bpy.context.preferences.addons[MODULE].preferences
prefs.cultlib_py_src = os.environ.get("BROKKR_CULTLIB", prefs.cultlib_py_src)
adapter = addon.target()
STORE = SCRATCH / ".brokkr" / "blender-editor.ccmp"
ENV = dict(os.environ, EUREKA_INSTANCE="nibu", BROKKR_BLENDER_STORE=str(STORE), BROKKR_AGENT="hands")
user32 = ctypes.windll.user32


def check(name, ok, detail=None):
    R["checks"].append({"name": name, "ok": bool(ok), "detail": detail})


def fields(text):
    out = {}
    for line in text.splitlines():
        key, _, value = line.partition(": ")
        try:
            out[key] = json.loads(value) if value[:1] in "[{0123456789tf" else value
        except ValueError:
            out[key] = value
    return out


def ctl(*args):
    proc = subprocess.Popen([CTL, "blender", *args], env=ENV, stdout=subprocess.PIPE, text=True)
    while proc.poll() is None:
        yield
    return proc.returncode, fields(proc.stdout.read())


def blender_windows():
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        name = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, name, 64)
        if owner.value == os.getpid() and name.value == "GHOST_WindowClass" and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(visit, 0)
    return found


def show(cmd):  # 6 minimise, 9 restore
    for hwnd in blender_windows():
        user32.ShowWindow(hwnd, cmd)


def pixels(path):
    image = bpy.data.images.load(str(path))
    try:
        return numpy.array(image.pixels[:], dtype=numpy.float32).reshape(image.size[1], image.size[0], 4)
    finally:
        bpy.data.images.remove(image)


def diff_box(a, b):
    mask = numpy.abs(a - b).max(axis=2) > 0.02
    if not mask.any():
        return None
    ys, xs = numpy.where(mask)
    return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]


def old_scan(obj):
    """The scan this fix replaces: every vertex, edge and face walked in Python."""
    mesh = bmesh.from_edit_mesh(obj.data)
    out = []
    for elements in (mesh.verts, mesh.edges, mesh.faces):
        chosen = [i for i, e in enumerate(elements) if e.select]
        out.append((chosen[:4096], len(chosen)))
    return out


def flow():
    bpy.ops.wm.save_as_mainfile(filepath=str(SCRATCH / "fixes.blend"))
    prefs.output_dir = str(SCRATCH / "out")
    prefs.auto_drain_commands = True
    yield 1.0
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        bpy.ops.brokkr.capture_snapshot()
    cube = bpy.data.objects["Cube"]
    # ---- minimised window: look must show the current scene ----
    code, a0 = yield from ctl("look")
    check("window up: the region capture, source named", code == 0 and a0["captureSource"] == "region", a0)
    show(6)
    yield 1.0
    iconic = [bool(user32.IsIconic(h)) for h in blender_windows()]
    R["notes"]["iconic_after_minimise"] = iconic
    check("the Blender window is minimised (IsIconic)", iconic and all(iconic), iconic)
    code, a = yield from ctl("look")
    cube.location.x = 3.0  # her edit, while minimised
    yield 0.5
    code, b = yield from ctl("look")
    pa = pixels(a["lookPath"]) if a.get("lookPath") else None
    pb = pixels(b["lookPath"]) if b.get("lookPath") else None
    box = diff_box(pa, pb) if pa is not None and pb is not None else None
    R["notes"]["minimised"] = {"a": a, "b": b, "diff_box": box}
    check("minimised: both looks are accepted and say they were rendered offscreen",
          code == 0 and a.get("captureSource") == "offscreen" and b.get("captureSource") == "offscreen", [a.get("captureSource"), b.get("captureSource")])
    check("minimised: the Cube moved by her shows in the next look (the pictures differ, in a box)", box is not None, box)
    check("minimised: sceneUpdateSeq advanced between the two looks", b["sceneUpdateSeq"] > a["sceneUpdateSeq"], [a["sceneUpdateSeq"], b["sceneUpdateSeq"]])
    check("minimised: size equals the 3D region", [pb.shape[1], pb.shape[0]] == [1574, 888] if pb is not None else False,
          None if pb is None else [pb.shape[1], pb.shape[0]])
    # the agent's own move while minimised, then look
    code, m = yield from ctl("send", "setObjectTransform", "--set", 'targetObjectName="Cube"', "--set", "location=[-3,0,0]")
    code, c = yield from ctl("look")
    pc = pixels(c["lookPath"])
    check("minimised: the agent's own move is in its next look", diff_box(pb, pc) is not None and c["sceneUpdateSeq"] > b["sceneUpdateSeq"], diff_box(pb, pc))
    show(9)
    yield 1.5
    code, d = yield from ctl("look")
    check("restored: back to the region capture", code == 0 and d.get("captureSource") == "region", d.get("captureSource"))

    # ---- coarse attribution ----
    code, e0 = yield from ctl("look")
    follower = bpy.data.objects.new("Follower", bpy.data.meshes.new("FM"))
    bpy.context.scene.collection.objects.link(follower)
    yield 0.5
    code, e1 = yield from ctl("look")
    check("after her link of an object: the receipt says the attribution is coarse",
          e1.get("editedSinceLookCoarse") is True and "all objects flagged" in e1.get("editedSinceLookNote", ""), e1)
    code, e2 = yield from ctl("look")
    cube.location.y = 1.0
    yield 0.5
    code, e3 = yield from ctl("look")
    check("after a plain move: not coarse, only the Cube named", e3.get("editedSinceLookCoarse") is False and e3.get("editedSinceLook") == ["Cube"], e3)
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        bpy.ops.ed.undo()
    yield 0.5
    code, e4 = yield from ctl("look")
    check("after her undo: coarse", e4.get("editedSinceLookCoarse") is True, e4)

    # ---- one million vertices in Edit Mode ----
    mesh = bpy.data.meshes.new("Big")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1000, y_segments=1000, size=1.0)
    bm.to_mesh(mesh)
    bm.free()
    big = bpy.data.objects.new("Big", mesh)
    bpy.context.scene.collection.objects.link(big)
    bpy.context.view_layer.objects.active = big
    for o in bpy.context.view_layer.objects:
        o.select_set(o is big)
    yield 0.5
    window = bpy.context.window_manager.windows[0]
    area = next(a for a in window.screen.areas if a.type == "VIEW_3D")
    region = next(r for r in area.regions if r.type == "WINDOW")
    with bpy.context.temp_override(window=window, area=area, region=region, active_object=big, object=big):
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
    yield 0.5
    R["notes"]["verts"] = len(mesh.vertices)
    new_ms, old_ms = [], []
    for _ in range(5):  # paired, interleaved
        t = time.perf_counter()
        new = adapter.edit_selection()
        new_ms.append((time.perf_counter() - t) * 1000)
        t = time.perf_counter()
        old = old_scan(big)
        old_ms.append((time.perf_counter() - t) * 1000)
    entry = new[0]
    parts = {}
    t = time.perf_counter(); bm2 = bmesh.from_edit_mesh(big.data); parts["from_edit_mesh"] = (time.perf_counter() - t) * 1000
    t = time.perf_counter(); totals = (big.data.total_vert_sel, big.data.total_edge_sel, big.data.total_face_sel); parts["totals"] = (time.perf_counter() - t) * 1000
    for name, seq in (("verts", bm2.verts), ("edges", bm2.edges), ("faces", bm2.faces)):
        t = time.perf_counter(); n = 0
        for i, e in enumerate(seq):
            if e.select:
                n += 1
                if n == 4096:
                    break
        parts[name] = (time.perf_counter() - t) * 1000
    R["notes"]["edit_selection_parts_ms"] = {k: round(v, 1) for k, v in parts.items()}
    R["notes"]["edit_selection_ms"] = {"new": [round(x) for x in new_ms], "old": [round(x) for x in old_ms],
                                       "new_median": round(statistics.median(new_ms)), "old_median": round(statistics.median(old_ms))}
    check("1M vertices: the totals are the mesh's own and the lists are capped at 4096",
          entry["verticesTotal"] == 1_002_001 and len(entry["vertices"]) == 4096 and entry["vertices"] == old[0][0]
          and entry["edgesTotal"] == old[1][1] and entry["facesTotal"] == old[2][1], [entry["verticesTotal"], entry["edgesTotal"], entry["facesTotal"]])
    check("1M vertices: the read is several times faster than the full scan (medians in notes)",
          statistics.median(old_ms) > 3 * statistics.median(new_ms), R["notes"]["edit_selection_ms"])
    with bpy.context.temp_override(window=window, area=area, region=region, active_object=big, object=big):
        bpy.ops.object.mode_set(mode="OBJECT")
    check("no add-on drain error", adapter.last_auto_drain_error == "", adapter.last_auto_drain_error)


gen = flow()


def write():
    R["ok"] = bool(R["checks"]) and all(c["ok"] for c in R["checks"]) and not R.get("errors")
    with open(OUT + ".result.json", "w") as f:
        json.dump(R, f, indent=1, default=str)


def runner():
    try:
        delay = next(gen)
        return delay if isinstance(delay, (int, float)) and delay else 0.05
    except StopIteration:
        write()
        bpy.ops.wm.quit_blender()
    except Exception:
        R.setdefault("errors", []).append(traceback.format_exc())
        write()
        bpy.ops.wm.quit_blender()


bpy.app.timers.register(runner, first_interval=3.0)
