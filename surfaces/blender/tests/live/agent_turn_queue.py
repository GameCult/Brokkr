"""Live proof, in GUI Blender with the add-on enabled, that intents arriving through the node queue
are drained by the add-on's own 1 s timer as one undo step each, with write-once receipts.

  BROKKR_USER_SCRIPTS=<dir holding addons/brokkr_bridge, a copy of the add-on> (also BLENDER_USER_SCRIPTS)
  BROKKR_SCRATCH=<scratch dir for the queue store and outputs>
  BROKKR_ADDON_MODULE=<module name, default brokkr_bridge; an extension install is
                       bl_ext.user_default.brokkr_bridge, whose manifest wheels supply msgpack>
  BROKKR_CULTLIB=<optional CultLib packages dir, default the add-on preference's F:/Projects/CultLib/packages>
  BROKKR_PYLIBS=<optional dir holding the msgpack package, for an add-on copy without the wheel;
                 leave unset to prove a stock install>
  Private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS are required (refused otherwise).
    blender --factory-startup --python agent_turn_queue.py -- <out>

Intents are put into the node database as brokkr-ctl does; a command JSON dropped under the debug
root is never an intent. Writes
<out>.result.json, then quits Blender. Undo is read only here, by this driver.
"""
import importlib
import json
import os
import sys
import traceback
from pathlib import Path

import bpy

import os as _os

for _name in ("BLENDER_USER_CONFIG", "BLENDER_USER_EXTENSIONS", "BLENDER_USER_SCRIPTS"):
    if not _os.environ.get(_name):  # this Blender ignores BLENDER_USER_RESOURCE_PATH: without these, her own extensions folder is used
        raise SystemExit(f"{_name} is not set: run this in private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories")
if _os.path.normcase(_os.path.abspath(bpy.utils.user_resource("EXTENSIONS"))) != _os.path.normcase(_os.path.abspath(_os.environ["BLENDER_USER_EXTENSIONS"])):
    raise SystemExit("Blender's extensions folder is not BLENDER_USER_EXTENSIONS; refusing to touch it")

if os.environ.get("BROKKR_PYLIBS"):
    sys.path.insert(0, os.environ["BROKKR_PYLIBS"])
SCRATCH = Path(os.environ["BROKKR_SCRATCH"]).resolve()
SCRATCH.mkdir(parents=True, exist_ok=True)
OUT = sys.argv[sys.argv.index("--") + 1]
R = {"blender": bpy.app.version_string, "module": os.environ.get("BROKKR_ADDON_MODULE", "brokkr_bridge"),
     "pylibs": bool(os.environ.get("BROKKR_PYLIBS")), "checks": [], "receipts": {}}

MODULE = os.environ.get("BROKKR_ADDON_MODULE", "brokkr_bridge")
bpy.ops.preferences.addon_enable(module=MODULE)
addon = importlib.import_module(MODULE)
bt = importlib.import_module(MODULE + ".blender_target")

try:
    import msgpack
    R["msgpack"] = msgpack.__file__
    R["msgpack_packer"] = msgpack.Packer.__module__  # msgpack.fallback: the pure-Python codec, no C extension
    R["msgpack_purepython_env"] = os.environ.get("MSGPACK_PUREPYTHON", "")
except ImportError:
    R["msgpack"] = None
prefs = bpy.context.preferences.addons[MODULE].preferences
CACHE = str(SCRATCH / "queue.ccmp")
prefs.cultmesh_cache_path = CACHE
prefs.debug_mirror_root = str(SCRATCH / "debug")   # export only: q1 drops a command file there and it must stay inert
prefs.output_dir = str(SCRATCH / "out")
prefs.import_dir = ""
prefs.auto_drain_commands = True
if os.environ.get("BROKKR_CULTLIB"):
    prefs.cultlib_py_src = os.environ["BROKKR_CULTLIB"]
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


def all_receipts():
    n, _ = node()
    return n.database.snapshot().get(bt.COMMAND_RECEIPT_SCHEMA, {})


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
    door = SCRATCH / "debug" / "blender" / "commands"
    door.mkdir(parents=True, exist_ok=True)
    (door / "door-0001.json").write_text(json.dumps(
        {"commandId": "door-0001", "requestedBy": "nibu/hands", "action": "createObject", "objectType": "MESH", "name": "QDoor"}))
    queue("aaaaaaaa-0001", action="createObject", objectType="MESH", name="QCube", location=[4, 0, 0],
          requestedBy="nibu/hands", note="queue test")


def q1_check():
    r = receipt("aaaaaaaa-0001")
    R["receipts"]["q1"] = r
    S["q1_label"] = r and r.get("undoLabel")
    check("queue: createObject drained by the add-on timer, accepted, labelled, attributed",
          r and r["status"] == "accepted" and r["undoLabel"] == "Brokkr nibu/hands: createObject aaa-0001"  # the id's last 8 characters
          and r["requestedBy"] == "nibu/hands" and r["note"] == "queue test" and "QCube" in names(), r)
    check("queue: a command JSON under the debug root is inert (kept, never run, never receipted); the receipt export still lands",
          (SCRATCH / "debug" / "blender" / "commands" / "door-0001.json").exists() and "QDoor" not in names()
          and receipt("door-0001") is None and (SCRATCH / "debug" / "blender" / "receipts" / "aaaaaaaa-0001.json").exists(),
          names())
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
    queue("aaaaaaaa-0008", action="setObjectTransform", targetObjectName="Cube", location=[0, 0, 9], requestedBy="nibu/hands")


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


def q6():
    queue("bad-list", action="createObject", objectType="MESH", name="QBadList", requestedBy="nibu/hands")
    queue("bad-int", action="createObject", objectType="MESH", name="QBadInt", requestedBy="nibu/hands")
    n, docs = node()
    for key in ("bad-list", "bad-int"):  # overwrite the id with a non-string, as a hand-written put could
        doc = dict(n.database.snapshot()[bt.COMMAND_INTENT_SCHEMA][f"blender/commands/{key}"])
        doc["commandId"] = ["x"] if key == "bad-list" else 7
        n.database.put(docs["command_intent"], f"blender/commands/{key}", doc)
    queue("zzzzzzzz-good", action="createObject", objectType="MESH", name="QAfterBad", requestedBy="nibu/hands")


def q6_check():
    denials = [r for k, r in all_receipts().items() if "queue key blender/commands/bad-" in r.get("message", "")]
    R["receipts"]["q6"] = denials
    check("queue: a list id and an int id are denied under fresh keys, removed from the queue, drain not wedged",
          len(denials) == 2 and all(r["status"] == "denied" and isinstance(r["commandId"], str) for r in denials)
          and not pending() and "QBadList" not in names() and "QBadInt" not in names()
          and receipt("zzzzzzzz-good")["status"] == "accepted" and "QAfterBad" in names()
          and adapter.last_auto_drain_error == "", [adapter.last_auto_drain_error, list(pending())])


steps = [
    once(q1), until(drained("aaaaaaaa-0001")), once(q1_check),
    once(q2), until(lambda: receipt("aaaaaaaa-0001.denied")), once(q2_check),
    once(q3), until(drained("aaaaaaaa-0003")), once(q3_check),
    once(q4), until(drained("aaaaaaaa-0004", "aaaaaaaa-0005")), once(q4_undo_two),
    once(q6), until(drained("zzzzzzzz-good")), once(q6_check),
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
