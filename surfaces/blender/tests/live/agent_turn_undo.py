"""Live proof, in GUI Blender, that every agent intent is one undo step.
Launch Blender with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories
(Blender 5.3 ignores BLENDER_USER_RESOURCE_PATH); see docs/install.md.

  BROKKR_ADDON=<path to surfaces/blender/brokkr_bridge> \
    blender --factory-startup --python agent_turn_undo.py -- <out>

Writes <out>.result.json beside <out>, then quits Blender. Each step is its own timer tick so the
event loop runs between steps, as it does for Brokkr's 1 s drain (probe_timer_undo.py pattern).
Undo is read only here, by this driver; the add-on never calls ed.undo or ed.redo.
Exit status is not meaningful in a GUI session: read the "ok" fields of the result.
"""
import json
import os
import sys
import tempfile
import traceback
import types
from pathlib import Path

import bmesh
import bpy

ADDON = Path(os.environ["BROKKR_ADDON"]).resolve()
pkg = types.ModuleType("brokkr_bridge"); pkg.__path__ = [str(ADDON)]
sys.modules["brokkr_bridge"] = pkg
from brokkr_bridge import blender_target as bt

OUT = sys.argv[sys.argv.index("--") + 1]
R = {"blender": bpy.app.version_string, "background": bpy.app.background, "checks": [], "steps": []}
target = bt.BrokkrBlenderTarget(bpy)
N = [0]
OUTDIR = tempfile.mkdtemp(prefix="brokkr-live2-")
target.configure_action_dirs("", OUTDIR)


def check(name, ok, detail=None):
    R["checks"].append({"name": name, "ok": bool(ok), "detail": detail})


def win():
    w = bpy.context.window_manager.windows[0]
    return bpy.context.temp_override(window=w)


def intent(**cmd):
    N[0] += 1
    cmd.setdefault("commandId", "%08d-live-agent-turn" % N[0])
    cmd.setdefault("requestedBy", "nibu/hands")
    r = target.run_intent(bpy.context, cmd)
    R["steps"].append({"intent": cmd["action"], "status": r["status"], "undoLabel": r["undoLabel"], "message": r["message"]})
    return r


def undo():
    with win():
        bpy.ops.ed.undo()


def push(msg):
    with win():
        bpy.ops.ed.undo_push(message=msg)


def loc(name):
    o = bpy.data.objects.get(name)
    return None if o is None else [round(v, 3) for v in o.location]


def names():
    return sorted(o.name for o in bpy.data.objects)


S = {}


def vz():
    bm = bmesh.from_edit_mesh(bpy.data.objects["Cube"].data); bm.verts.ensure_lookup_table()
    return round(bm.verts[0].co.z, 3)


def s_baseline():
    push("driver baseline")
    S["objects0"] = names()


def s_create():
    r = intent(action="createObject", objectType="MESH", name="AgentCube", location=[3, 0, 0])
    check("createObject accepted with undoLabel", r["status"] == "accepted" and r["undoLabel"].startswith("Brokkr nibu/hands: createObject "), r["undoLabel"])


def s_transform():
    intent(action="setObjectTransform", targetObjectName="AgentCube", location=[3, 2, 0])
    check("transform applied", loc("AgentCube") == [3.0, 2.0, 0.0], loc("AgentCube"))


def s_undo_transform():
    undo()
    check("one undo reverts only the transform step", "AgentCube" in names() and loc("AgentCube") == [3.0, 0.0, 0.0],
          {"objects": names(), "loc": loc("AgentCube")})


def s_undo_create():
    undo()
    check("one undo reverts createObject (cube_add, rename, location) together", names() == S["objects0"], names())


def s_denied_setup():
    intent(action="createObject", objectType="MESH", name="AgentCube2", location=[0, 5, 0])
    r = intent(action="createObject", objectType="MESH", requestedBy="", name="Intruder")
    check("denied intent: status denied, scene unchanged", r["status"] == "denied" and "Intruder" not in names(), r["status"])
    check("denied intent: no undoLabel", r["undoLabel"] == "", r["undoLabel"])


def s_denied_undo():
    undo()
    check("denied intent pushed nothing: one undo removes the preceding accepted intent", names() == S["objects0"], names())


def s_edit_enter():
    cube = bpy.data.objects["Cube"]
    bpy.context.view_layer.objects.active = cube
    cube.select_set(True)
    with win():
        bpy.ops.object.mode_set(mode="EDIT")
    S["loc0"] = loc("Cube")
    push("driver edit-mode baseline")
    S["z0"] = vz()
    bm = bmesh.from_edit_mesh(cube.data); bm.verts.ensure_lookup_table(); bm.verts[0].co.z += 5.0
    bmesh.update_edit_mesh(cube.data)
    push("her edit-mesh edit")
    R["editMode"] = {"mode_before": bpy.context.mode, "loc_before": S["loc0"]}


def s_edit_agent():
    r = intent(action="setObjectTransform", targetObjectName="Cube", location=[0, 0, 5])
    R["editMode"].update(mode_after_intent=bpy.context.mode, loc_after_intent=loc("Cube"), receipt=r["status"],
                         message=r["message"], undoLabel=r["undoLabel"])
    check("edit mode: object-level intent refused, scene and her mode unchanged",
          r["status"] == "denied" and "Edit Mode" in r["message"] and r["undoLabel"] == ""
          and loc("Cube") == S["loc0"] and bpy.context.mode == "EDIT_MESH", R["editMode"])


def s_edit_others():
    """Anything that writes scene state or changes her mode is refused in Edit Mode; renderStill does neither."""
    world0 = bpy.context.scene.world
    rw = intent(action="setWorld", color=[1, 0, 0], strength=2.0)
    rx = intent(action="exportGltf", filepath="edit.glb")
    rr = intent(action="renderStill", outputPath="edit.png", engine="CYCLES", resolutionX=8, resolutionY=8)
    R["editMode"].update(setWorld=rw["status"], exportGltf=rx["status"], renderStill=rr["status"],
                         mode_after_others=bpy.context.mode)
    check("edit mode: setWorld and exportGltf denied, world untouched, no file written",
          rw["status"] == "denied" and rx["status"] == "denied" and bpy.context.scene.world == world0
          and "edit.glb" not in os.listdir(OUTDIR), R["editMode"])
    check("edit mode: renderStill accepted, pushes nothing, her mode kept",
          rr["status"] == "accepted" and rr["undoLabel"] == "" and bpy.context.mode == "EDIT_MESH", R["editMode"])


def s_edit_undo():
    """One undo must revert her edit-mesh step: a step pushed by the refused intent would have taken it."""
    undo()
    R["editMode"].update(mode_after_undo=bpy.context.mode, loc_after_undo=loc("Cube"), z_before=S["z0"] + 5.0, z_after_undo=vz())
    check("edit mode: undo stack unchanged by the refused intent (one undo reverts her edit-mesh step)",
          vz() == S["z0"] and loc("Cube") == S["loc0"], R["editMode"])


def s_exit():
    if bpy.context.mode != "OBJECT":
        with win():
            bpy.ops.object.mode_set(mode="OBJECT")


def s_noop_setup():
    intent(action="createObject", objectType="MESH", name="AgentCube3", location=[0, -5, 0])
    rx = intent(action="exportGltf", filepath="object.glb")
    rr = intent(action="renderStill", outputPath="object.png", engine="CYCLES", resolutionX=8, resolutionY=8)
    check("exportGltf and renderStill accepted with no undoLabel",
          rx["status"] == "accepted" and rr["status"] == "accepted" and rx["undoLabel"] == "" and rr["undoLabel"] == "",
          [rx["message"], rr["message"]])


def s_noop_undo():
    undo()
    check("no-op actions pushed no step: one undo removes the preceding createObject", "AgentCube3" not in names(), names())


steps = [s_baseline, s_create, s_transform, s_undo_transform, s_undo_create, s_denied_setup, s_denied_undo,
         s_edit_enter, s_edit_agent, s_edit_others, s_edit_undo, s_exit, s_noop_setup, s_noop_undo]
i = 0


def write():
    R["ok"] = bool(R["checks"]) and all(c["ok"] for c in R["checks"]) and not any("error" in s for s in R["steps"])
    with open(OUT + ".result.json", "w") as f:
        json.dump(R, f, indent=1)


def tick():
    global i
    if i < len(steps):
        try:
            steps[i]()
        except Exception:
            R["steps"].append({"step": steps[i].__name__, "error": traceback.format_exc()})
        i += 1
        write()
        return 0.5
    write()
    bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(tick, first_interval=2.0)
