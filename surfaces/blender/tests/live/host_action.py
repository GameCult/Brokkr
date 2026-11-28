"""Live proof, in GUI Blender with the add-on installed as an extension, that a host add-on's brokkr_actions.json adds
rows the agent turn admits, runs and undoes like a built-in, and that an operator left out of the file stays human-only.

  BROKKR_SCRATCH=<scratch dir: the blend file is saved here, so the default '//.brokkr/blender-editor.ccmp' lands here>
  BROKKR_ADDON_MODULE=<default bl_ext.user_default.brokkr_bridge, the extension install>
  BROKKR_CULTLIB=<CultLib packages dir>
    blender --python host_action.py -- <out>

Run it in Blender with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories
(Blender 5.3 ignores BLENDER_USER_RESOURCE_PATH; without them the operator's own extensions folder is used). The script
refuses to run when they are unset. It copies tests/fixtures/brokkr_host_fixture into BLENDER_USER_SCRIPTS/addons and
enables it there; it writes nothing else outside BROKKR_SCRATCH. Every intent is put into the node database as
brokkr-ctl does and answered by the add-on's own 1 s drain (the sink is on). Proves, with wm.undo_stack as the counter:

  * the snapshot lists the fixture's four rows (host, no apply) and no hostActionErrors;
  * add_empty is accepted as exactly one new undo step, undo removes the empty, redo brings it back;
  * report is accepted with hostResult equal to what the operator wrote, no new step, humanEditSeq unchanged;
  * refuse is failed with the operator's text and cancel is failed, each with no new step;
  * apply (registered, left out of the file) and wm.save_mainfile are denied Unsupported with no step, the scene
    unchanged and no 'Applied' object;
  * the file is then rewritten to list apply: apply and the reload operator sent as intents are still denied (no
    re-read on an intent), the operator refuses inside an agent turn, and only the human's reload (this driver
    calling bpy.ops.brokkr.reload_host_actions outside a turn) admits apply, as one undo step.

Writes <out>.result.json, then quits Blender.
"""
import importlib
import json
import os
import shutil
import sys
import traceback
from pathlib import Path

import bpy

for _name in ("BLENDER_USER_CONFIG", "BLENDER_USER_EXTENSIONS", "BLENDER_USER_SCRIPTS"):
    if not os.environ.get(_name):  # this Blender ignores BLENDER_USER_RESOURCE_PATH: without these, her own folders are used
        raise SystemExit(f"{_name} is not set: run this in private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories")
if os.path.normcase(os.path.abspath(bpy.utils.user_resource("EXTENSIONS"))) != os.path.normcase(os.path.abspath(os.environ["BLENDER_USER_EXTENSIONS"])):
    raise SystemExit("Blender's extensions folder is not BLENDER_USER_EXTENSIONS; refusing to touch it")
if os.path.normcase(os.path.abspath(bpy.utils.user_resource("SCRIPTS"))) != os.path.normcase(os.path.abspath(os.environ["BLENDER_USER_SCRIPTS"])):
    raise SystemExit("Blender's scripts folder is not BLENDER_USER_SCRIPTS; refusing to touch it")

SCRATCH = Path(os.environ["BROKKR_SCRATCH"]).resolve()
SCRATCH.mkdir(parents=True, exist_ok=True)
OUT = sys.argv[sys.argv.index("--") + 1]
MODULE = os.environ.get("BROKKR_ADDON_MODULE", "bl_ext.user_default.brokkr_bridge")
HOST = "brokkr_host_fixture"
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / HOST
R = {"blender": bpy.app.version_string, "module": MODULE, "checks": []}

addons_dir = Path(os.environ["BLENDER_USER_SCRIPTS"]) / "addons"
addons_dir.mkdir(parents=True, exist_ok=True)
if (addons_dir / HOST).exists():
    shutil.rmtree(addons_dir / HOST)
shutil.copytree(FIXTURE, addons_dir / HOST, ignore=shutil.ignore_patterns("__pycache__"))
bpy.utils.refresh_script_paths()

bpy.ops.preferences.addon_enable(module=MODULE)
bpy.ops.preferences.addon_enable(module=HOST)
addon = importlib.import_module(MODULE)
bt = importlib.import_module(MODULE + ".blender_target")
prefs = bpy.context.preferences.addons[MODULE].preferences
bpy.ops.wm.save_as_mainfile(filepath=str(SCRATCH / "live.blend"))
CACHE = str(SCRATCH / "queue.ccmp")
prefs.cultmesh_cache_path = CACHE
prefs.debug_mirror_root = ""
prefs.auto_drain_commands = True  # the sink
prefs.cultlib_py_src = os.environ.get("BROKKR_CULTLIB", prefs.cultlib_py_src)
adapter = addon.target()
bpy.ops.brokkr.reload_host_actions()  # the human's button: the host files are read here


def check(name, ok, detail=None):
    R["checks"].append({"name": name, "ok": bool(ok), "detail": detail})


def win():
    return bpy.context.temp_override(window=bpy.context.window_manager.windows[0])


def steps_now():
    return [s.name for s in bpy.context.window_manager.undo_stack.steps]


def undo():
    with win():
        bpy.ops.ed.undo()


def redo():
    with win():
        bpy.ops.ed.redo()


def node():
    return adapter._open_node(CACHE, prefs.cultlib_py_src)


N = [0]


def queue(**cmd):
    N[0] += 1
    cid = "host-%04d" % N[0]
    n, docs = node()
    cmd.update(commandId=cid, schema=bt.COMMAND_INTENT_SCHEMA, requestedBy="nibu/hands")
    n.database.put(docs["command_intent"], f"blender/commands/{cid}", cmd)
    return cid


def receipt(cid):
    n, _ = node()
    return n.database.snapshot().get(bt.COMMAND_RECEIPT_SCHEMA, {}).get(f"blender/receipts/{cid}")


def names():
    return sorted(o.name for o in bpy.data.objects)


S = {}
WAIT = {"ticks": 0}


def until(pred, limit=40):
    def step():
        WAIT["ticks"] += 1
        if pred():
            WAIT["ticks"] = 0
            return True
        if WAIT["ticks"] > limit:
            raise TimeoutError("the drain did not receipt in time")
        return False
    return step


def once(fn):
    def step():
        fn()
        return True
    return step


def send(key, **fields):
    S[key + ":before"] = {"steps": steps_now(), "names": names(), "seq": adapter.human_edit_seq}
    S[key] = queue(**fields)


def done(key):
    return lambda: receipt(S[key]) is not None


def same_world(key):
    before = S[key + ":before"]
    return (steps_now() == before["steps"] and names() == before["names"] and adapter.human_edit_seq == before["seq"])


def snapshot_check():
    snapshot = adapter.capture_snapshot(bpy.context, True)
    rows = snapshot["hostActions"]
    expect = [f"{HOST}.{n}" for n in ("add_empty", "report", "refuse", "cancel")]
    check("the snapshot lists the fixture's four rows with their host and none other (apply is left out)",
          sorted(r["name"] for r in rows) == sorted(expect) and {r["host"] for r in rows} == {HOST}, [r["name"] for r in rows])
    check("the snapshot carries no hostActionErrors", snapshot["hostActionErrors"] == [], snapshot["hostActionErrors"])
    check("the operators are registered by the legacy add-on, apply included",
          all(hasattr(getattr(bpy.ops, HOST), n) for n in ("add_empty", "report", "refuse", "cancel", "apply")))


def add_check():
    r = receipt(S["add"])
    before = S["add:before"]
    after = steps_now()
    check("add_empty is accepted", r["status"] == "accepted", r)
    check("add_empty is exactly one new undo step carrying the receipt's label",
          len(after) == len(before["steps"]) + 1 and after[-1] == r["undoLabel"] and r["undoLabel"].startswith(f"Brokkr nibu/hands: {HOST}.add_empty "),
          {"before": before["steps"][-2:], "after": after[-2:], "label": r["undoLabel"]})
    check("add_empty made the empty with the declared name and size",
          "LiveEmpty" in bpy.data.objects and abs(bpy.data.objects["LiveEmpty"].empty_display_size - 2.0) < 1e-6, names())
    check("add_empty is the agent's write: humanEditSeq did not move", adapter.human_edit_seq == before["seq"])
    S["add:names"] = names()
    undo()
    check("one undo removes the empty", "LiveEmpty" not in bpy.data.objects, names())
    redo()
    check("redo brings it back", names() == S["add:names"], names())


def report_check():
    r = receipt(S["report"])
    expect = f"objects: {len(bpy.data.objects)}\nscenes: {len(bpy.data.scenes)}"
    check("report is accepted with hostResult equal to what the operator wrote", r["status"] == "accepted" and r["hostResult"] == expect, [r["status"], r["hostResult"], expect])
    check("report pushed no undo step, added no object and left humanEditSeq alone", same_world("report"), [steps_now()[-2:], S["report:before"]["steps"][-2:]])


def failure_check(key, text):
    def run():
        r = receipt(S[key])
        check(f"{key} is failed{' with ' + repr(text) if text else ''}", r["status"] == "failed" and text in r["message"], r)
        check(f"{key} pushed no undo step and changed nothing", same_world(key) and r["undoLabel"] == "", r["undoLabel"])
    return run


def denied_check(key, action):
    def run():
        r = receipt(S[key])
        check(f"{action} is denied Unsupported", r["status"] == "denied" and "Unsupported Blender command action" in r["message"], r)
        check(f"{action} ran nothing: no step, no new object, no 'Applied'", same_world(key) and "Applied" not in bpy.data.objects, names())
    return run


def rewrite_listing_apply():
    path = addons_dir / HOST / "brokkr_actions.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["actions"].append({"name": f"{HOST}.apply", "doc": "applies", "changesScene": True, "editModeSafe": False, "fields": []})
    path.write_text(json.dumps(document), encoding="utf-8")


def reload_refused_in_a_turn():
    adapter.agent_turn = True
    try:
        try:
            bpy.ops.brokkr.reload_host_actions()
            refused = False
        except RuntimeError as error:
            refused = "human only" in str(error)
    finally:
        adapter.agent_turn = False
    check("the Reload Host Actions operator refuses inside an agent turn", refused)
    names_now = [r["name"] for r in adapter.host_actions()[0]]
    check("and re-read nothing: the edited file's apply row is still not admitted", f"{HOST}.apply" not in names_now, names_now)


def human_reload_check():
    bpy.ops.brokkr.reload_host_actions()
    names_now = [r["name"] for r in adapter.host_actions()[0]]
    check("the human's reload admits the edited file's apply row", f"{HOST}.apply" in names_now, names_now)


def applied_check():
    r = receipt(S["apply2"])
    after = steps_now()
    before = S["apply2:before"]
    check("apply is accepted after the human's reload as one labelled undo step",
          r["status"] == "accepted" and len(after) == len(before["steps"]) + 1 and after[-1] == r["undoLabel"] and "Applied" in bpy.data.objects, r)


steps = [
    once(snapshot_check),
    once(lambda: send("add", action=f"{HOST}.add_empty", name="LiveEmpty", size=2)), until(done("add")), once(add_check),
    once(lambda: send("report", action=f"{HOST}.report")), until(done("report")), once(report_check),
    once(lambda: send("refuse", action=f"{HOST}.refuse")), until(done("refuse")), once(failure_check("refuse", "the fixture refuses")),
    once(lambda: send("cancel", action=f"{HOST}.cancel")), until(done("cancel")), once(failure_check("cancel", "cancelled; nothing changed")),
    once(lambda: send("apply", action=f"{HOST}.apply")), until(done("apply")), once(denied_check("apply", f"{HOST}.apply")),
    once(lambda: send("save", action="wm.save_mainfile")), until(done("save")), once(denied_check("save", "wm.save_mainfile")),
    once(rewrite_listing_apply),
    once(lambda: send("apply1", action=f"{HOST}.apply")), until(done("apply1")), once(denied_check("apply1", f"{HOST}.apply after the file was edited")),
    once(lambda: send("reload", action="brokkr.reload_host_actions")), until(done("reload")), once(denied_check("reload", "brokkr.reload_host_actions")),
    once(reload_refused_in_a_turn), once(human_reload_check),
    once(lambda: send("apply2", action=f"{HOST}.apply")), until(done("apply2")), once(applied_check),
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
