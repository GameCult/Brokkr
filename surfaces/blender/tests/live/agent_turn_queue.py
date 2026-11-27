"""Live proof, in GUI Blender with the add-on enabled, that intents arriving through the node queue
are drained by the add-on's own 1 s timer as one undo step each, with write-once receipts.

  BROKKR_USER_SCRIPTS=<dir holding addons/brokkr_bridge, a copy of the add-on> (also BLENDER_USER_SCRIPTS)
  BROKKR_SCRATCH=<scratch dir for the queue store and outputs>
  BROKKR_PYLIBS=<optional dir holding the msgpack package: CultLib main's cultnet-py imports it and
                 Blender's bundled Python does not ship it>
    blender --factory-startup --python agent_turn_queue.py -- <out>

Intents are put into the node database as brokkr-ctl does (no debug-mirror files). Writes
<out>.result.json, then quits Blender. Undo is read only here, by this driver.
"""
import json
import os
import sys
import traceback
from pathlib import Path

import bpy

if os.environ.get("BROKKR_PYLIBS"):
    sys.path.insert(0, os.environ["BROKKR_PYLIBS"])
SCRATCH = Path(os.environ["BROKKR_SCRATCH"]).resolve()
SCRATCH.mkdir(parents=True, exist_ok=True)
OUT = sys.argv[sys.argv.index("--") + 1]
R = {"blender": bpy.app.version_string, "checks": [], "receipts": {}}

bpy.ops.preferences.addon_enable(module="brokkr_bridge")
import brokkr_bridge as addon  # noqa: E402
from brokkr_bridge import blender_target as bt  # noqa: E402

prefs = bpy.context.preferences.addons["brokkr_bridge"].preferences
CACHE = str(SCRATCH / "queue.ccmp")
prefs.cultmesh_cache_path = CACHE
prefs.debug_mirror_root = ""          # the debug-mirror door is not used here
prefs.output_dir = str(SCRATCH / "out")
prefs.import_dir = ""
prefs.auto_drain_commands = True
(SCRATCH / "out").mkdir(exist_ok=True)
adapter = addon.target()


def check(name, ok, detail=None):
    R["checks"].append({"name": name, "ok": bool(ok), "detail": detail})


def win():
    return bpy.context.temp_override(window=bpy.context.window_manager.windows[0])


def undo():
    with win():
        bpy.ops.ed.undo()


def push(msg):
    with win():
        bpy.ops.ed.undo_push(message=msg)


def node():
    return adapter._open_node(CACHE, prefs.cultlib_py_src)


def queue(cid, **cmd):
    n, docs = node()
    cmd.update(commandId=cid, schema=bt.COMMAND_INTENT_SCHEMA)
    n.database.put(docs["command_intent"], f"blender/commands/{cid}", cmd)


def receipt(key):
    n, _ = node()
    return n.database.snapshot().get(bt.COMMAND_RECEIPT_SCHEMA, {}).get(f"blender/receipts/{key}")


def pending():
    n, _ = node()
    return n.database.snapshot().get(bt.COMMAND_INTENT_SCHEMA, {})


def names():
    return sorted(o.name for o in bpy.data.objects)


S = {}
WAIT = {"ticks": 0}


def until(pred, limit=24):
    """A step that repeats each tick until pred() holds (the add-on's timer drains meanwhile)."""
    def step():
        WAIT["ticks"] += 1
        if pred():
            WAIT["ticks"] = 0
            return True
        if WAIT["ticks"] > limit:
            raise TimeoutError("drain did not receipt in time")
        return False
    return step


def once(fn):
    def step():
        fn()
        return True
    return step


def drained(*ids):
    return lambda: all(receipt(i) for i in ids)


def q1():
    push("driver baseline")
    queue("aaaaaaaa-0001", action="createObject", objectType="MESH", name="QCube", location=[4, 0, 0],
          requestedBy="nibu/hands", note="queue test")


def q1_check():
    r = receipt("aaaaaaaa-0001")
    R["receipts"]["q1"] = r
    S["q1_label"] = r and r.get("undoLabel")
    check("queue: createObject drained by the add-on timer, accepted, labelled, attributed",
          r and r["status"] == "accepted" and r["undoLabel"] == "Brokkr nibu/hands: createObject aaaaaaaa"
          and r["requestedBy"] == "nibu/hands" and r["note"] == "queue test" and "QCube" in names(), r)
    check("queue: intent removed from the queue after the drain", "blender/commands/aaaaaaaa-0001" not in pending(), list(pending()))


def q2():
    queue("aaaaaaaa-0001", action="createObject", objectType="MESH", name="QReuse", requestedBy="nibu/hands")


def q2_check():
    orig = receipt("aaaaaaaa-0001")
    denial = receipt("aaaaaaaa-0001.denied")
    R["receipts"]["q2_original"], R["receipts"]["q2_denial"] = orig, denial
    check("queue: reused id leaves the original receipt untouched (write-once)",
          orig["status"] == "accepted" and orig["undoLabel"] == S["q1_label"], orig)
    check("queue: reused id reported under <id>.denied, nothing created",
          denial and denial["status"] == "denied" and "QReuse" not in names(), denial)


def q3():
    queue("aaaaaaaa-0003", action="createObject", objectType="MESH", name="QNoOwner")


def q3_check():
    r = receipt("aaaaaaaa-0003")
    R["receipts"]["q3"] = r
    check("queue: intent without requestedBy denied, scene unchanged", r["status"] == "denied" and "QNoOwner" not in names(), r)


def q4():
    queue("aaaaaaaa-0004", action="createObject", objectType="MESH", name="QOne", location=[0, 6, 0], requestedBy="nibu/hands")
    queue("aaaaaaaa-0005", action="createObject", objectType="MESH", name="QTwo", location=[0, 8, 0], requestedBy="nibu/imagination")


def q4_undo_two():
    undo()
    after_one = names()
    undo()
    after_two = names()
    check("queue: two intents drained together are two undo steps, last first",
          "QTwo" not in after_one and "QOne" in after_one and "QOne" not in after_two, [after_one, after_two])


def q5_edit():
    cube = bpy.data.objects["Cube"]
    bpy.context.view_layer.objects.active = cube
    cube.select_set(True)
    with win():
        bpy.ops.object.mode_set(mode="EDIT")
    push("driver edit baseline")
    queue("aaaaaaaa-0006", action="setWorld", color=[1, 0, 0], requestedBy="nibu/hands")
    queue("aaaaaaaa-0007", action="exportGltf", filepath="edit.glb", requestedBy="nibu/hands")
    queue("aaaaaaaa-0008", action="setObjectTransform", objectName="Cube", location=[0, 0, 9], requestedBy="nibu/hands")


def q5_check():
    rs = [receipt(k) for k in ("aaaaaaaa-0006", "aaaaaaaa-0007", "aaaaaaaa-0008")]
    R["receipts"]["q5"] = rs
    check("queue: in Edit Mode setWorld, exportGltf and an object write are all denied, her mode kept",
          all(r["status"] == "denied" and r["undoLabel"] == "" for r in rs) and bpy.context.mode == "EDIT_MESH"
          and not (SCRATCH / "out" / "edit.glb").exists(), [r["message"] for r in rs])


def q5_exit():
    with win():
        bpy.ops.object.mode_set(mode="OBJECT")
    check("queue: add-on drain reports no error", adapter.last_auto_drain_error == "", adapter.last_auto_drain_error)


steps = [
    once(q1), until(drained("aaaaaaaa-0001")), once(q1_check),
    once(q2), until(lambda: receipt("aaaaaaaa-0001.denied")), once(q2_check),
    once(q3), until(drained("aaaaaaaa-0003")), once(q3_check),
    once(q4), until(drained("aaaaaaaa-0004", "aaaaaaaa-0005")), once(q4_undo_two),
    once(q5_edit), until(drained("aaaaaaaa-0006", "aaaaaaaa-0007", "aaaaaaaa-0008")), once(q5_check), once(q5_exit),
]
i = 0


def write():
    R["ok"] = bool(R["checks"]) and all(c["ok"] for c in R["checks"]) and not R.get("errors")
    with open(OUT + ".result.json", "w") as f:
        json.dump(R, f, indent=1, default=str)


def tick():
    global i
    if i < len(steps):
        try:
            if steps[i]():
                i += 1
        except Exception:
            R.setdefault("errors", []).append({"step": i, "error": traceback.format_exc()})
            i = len(steps)
        write()
        return 0.5
    write()
    bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(tick, first_interval=3.0)
