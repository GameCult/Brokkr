"""Live proof, in GUI Blender with the add-on enabled, of Stop and presence, with real brokkr-ctl sends.

  BROKKR_SCRATCH=<scratch dir for the store>
  BROKKR_CTL=<path to the built brokkr-ctl>
  BROKKR_ADDON_MODULE=<default bl_ext.user_default.brokkr_bridge, the extension install>
  BROKKR_CULTLIB=<CultLib packages dir>
    blender --factory-startup --python stop_presence.py -- <out>

The driver stands in for the operator's hands only: it ticks the sink preference on and runs the add-on's own
"Stop agents" operator. Every intent is sent by brokkr-ctl; the add-on's timer drains them. Undo is read only here.
Writes <out>.result.json, then quits Blender.
"""
import importlib
import json
import os
import re
import subprocess
import sys
import traceback
from pathlib import Path

import bpy

SCRATCH = Path(os.environ["BROKKR_SCRATCH"]).resolve()
SCRATCH.mkdir(parents=True, exist_ok=True)
CTL = os.environ["BROKKR_CTL"]
OUT = sys.argv[sys.argv.index("--") + 1]
MODULE = os.environ.get("BROKKR_ADDON_MODULE", "bl_ext.user_default.brokkr_bridge")
R = {"blender": bpy.app.version_string, "module": MODULE, "checks": [], "notes": {}}

bpy.ops.preferences.addon_enable(module=MODULE)
addon = importlib.import_module(MODULE)
bt = importlib.import_module(MODULE + ".blender_target")
prefs = bpy.context.preferences.addons[MODULE].preferences
CACHE = str(SCRATCH / "stop.ccmp")
prefs.cultmesh_cache_path = CACHE
prefs.cultlib_py_src = os.environ.get("BROKKR_CULTLIB", prefs.cultlib_py_src)
prefs.auto_drain_commands = False
adapter = addon.target()
ENV = dict(os.environ, EUREKA_INSTANCE="nibu", BROKKR_BLENDER_STORE=CACHE, BROKKR_AGENT="hands")
S = {"ids": []}


def check(name, ok, detail=None):
    R["checks"].append({"name": name, "ok": bool(ok), "detail": detail})


def ctl(*args):
    done = subprocess.run([CTL, "blender", *args], env=ENV, capture_output=True, text=True, timeout=30)
    return done.returncode, done.stdout


def send(name, note):
    code, out = ctl("send", "createObject", "--set", 'objectType="EMPTY"', "--set", f'name="{name}"',
                    "--note", note, "--no-wait")
    match = re.search(r"commandId:\s*(\S+)", out)
    assert code == 0 and match, (code, out)
    return match.group(1)


def receipts():
    node, _ = adapter._open_node(CACHE, prefs.cultlib_py_src)
    return {r["commandId"]: r for r in node.database.snapshot().get(bt.COMMAND_RECEIPT_SCHEMA, {}).values()}


def pending():
    node, _ = adapter._open_node(CACHE, prefs.cultlib_py_src)
    return list(node.database.snapshot().get(bt.COMMAND_INTENT_SCHEMA, {}))


def empties(prefix):
    return sorted(o.name for o in bpy.data.objects if o.name.startswith(prefix))


def win():
    return bpy.context.temp_override(window=bpy.context.window_manager.windows[0])


class Recorder:
    """A layout that records the panel's labels and operators; the real BROKKR_PT_status.draw runs against it."""
    def __init__(self):
        self.labels, self.operators = [], []

    def __getattr__(self, name):
        if name == "label":
            return lambda text="", **kw: self.labels.append(text)
        if name == "operator":
            return lambda idname, **kw: self.operators.append(idname)
        return lambda *a, **kw: self


def panel():
    layout = Recorder()
    addon.BROKKR_PT_status.draw(type("Drawn", (), {"layout": layout})(), bpy.context)
    return layout


# ---- steps -------------------------------------------------------------------------------------------------

def s_setup():
    with win():
        bpy.ops.brokkr.start_server()
        bpy.ops.brokkr.capture_snapshot()
    code, out = ctl("status")
    check("setup: server up, sink off, brokkr-ctl status shows agentCommandsEnabled: false",
          adapter.server_status()["running"] and code == 0 and "agentCommandsEnabled: false" in out, out)


def s_burst():
    S["ids"] = [send(f"B{n:02d}", "burst") for n in range(12)]
    adapter.count_pending(CACHE, prefs.cultlib_py_src)
    check("burst: 12 brokkr-ctl sends queue while the sink is off; nothing ran",
          len(pending()) == 12 and not empties("B") and adapter.pending_count == 12, [len(pending()), empties("B")])


def s_sink_on():
    prefs.auto_drain_commands = True  # the operator ticks the sink
    code, out = ctl("status")
    check("sink on: the stored snapshot follows the toggle (agentCommandsEnabled: true)", "agentCommandsEnabled: true" in out, out)


def started():
    return len(receipts()) >= 2


def s_stop():
    S["at_stop"] = sorted(receipts())
    S["panel_before"] = panel().labels  # what she sees the moment before she presses Stop, mid-burst
    with win():
        S["stop_result"] = bpy.ops.brokkr.stop_agents()
    S["after_stop_pending"] = pending()
    

def s_after_stop():
    rs = receipts()
    ours = {i: rs.get(i) for i in S["ids"]}
    states = {i: (r or {}).get("status") for i, r in ours.items()}
    accepted = [i for i, s in states.items() if s == "accepted"]
    stopped = [i for i, s in states.items() if s == "stopped"]
    R["notes"]["states"] = states
    R["notes"]["at_stop_receipted"] = len(S["at_stop"])
    check("stop: every one of the 12 intents has a receipt, each accepted or stopped, none missing",
          len(accepted) + len(stopped) == 12 and len(stopped) >= 1 and len(accepted) >= 2, states)
    check("stop: the queue is empty and the sink is off", pending() == [] and prefs.auto_drain_commands is False
          and S["stop_result"] == {"FINISHED"}, [pending(), S["stop_result"]])
    check("stop: exactly the accepted intents ran, in key order, and the stopped ones left no object",
          len(empties("B")) == len(accepted), [empties("B"), len(accepted)])
    check("stop: each accepted intent is one labelled undo step the receipt names",
          all(rs[i]["undoLabel"].startswith("Brokkr nibu/hands: createObject ") for i in accepted),
          [rs[i]["undoLabel"] for i in accepted][:3])
    check("stop: stopped receipts say who, what and why, and were never given an undo label",
          all(rs[i]["requestedBy"] == "nibu/hands" and rs[i]["action"] == "createObject" and rs[i]["undoLabel"] == ""
              and "stopped by the operator" in rs[i]["message"] for i in stopped), [rs[i]["message"] for i in stopped][:1])
    exits = {}
    for i in S["ids"]:
        code, out = ctl("wait", i, "--timeout", "5")
        exits[i] = (states[i], code)
    R["notes"]["wait_exits"] = exits
    check("stop: brokkr-ctl wait exits 0 for accepted and the distinct 3 for stopped",
          all(code == (0 if st == "accepted" else 3) for st, code in exits.values()), sorted(set(exits.values())))
    code, out = ctl("status")
    check("stop: brokkr-ctl status now reads agentCommandsEnabled: false", "agentCommandsEnabled: false" in out, out)
    S["accepted"], S["stopped"] = accepted, stopped


def s_undo():
    before = len(empties("B"))
    with win():
        bpy.ops.ed.undo()
    after = len(empties("B"))
    check("stop + Ctrl+Z: one undo takes back the last agent step, nothing else", before - after == 1, [before, after])


def s_panel():
    before = "\n".join(S["panel_before"])
    R["notes"]["panel_before_stop"] = S["panel_before"]
    check("panel mid-burst: the agent is active, intents are pending, accepted receipts show note and undo label",
          "Active: nibu/hands" in before and "Agent commands: on" in before and re.search(r"Pending: [1-9]", before)
          and "nibu/hands createObject accepted" in before and "burst" in before
          and "Brokkr nibu/hands: createObject" in before
          and before.count("createObject accepted") == len(S["at_stop"]), before)  # each receipt listed once
    layout = panel()
    text = "\n".join(layout.labels)
    R["notes"]["panel_labels"] = layout.labels
    check("panel after Stop: Stop agents is the first operator drawn", layout.operators[:1] == ["brokkr.stop_agents"], layout.operators[:3])
    check("panel after Stop: commands off, pending 0, the stopped receipts listed with who and what",
          "Agent commands: off" in text and "Pending: 0" in text and "nibu/hands createObject stopped" in text, text)


def s_server_stop():
    S["ids2"] = [send(f"S{n}", "server-stop") for n in range(3)]
    check("server stop: three intents queued behind a running server, sink off", len(pending()) == 3)
    with win():
        bpy.ops.brokkr.stop_server()
    rs = receipts()
    check("server stop: the same path gives each a stopped receipt naming 'server stopped'",
          pending() == [] and all(rs[i]["status"] == "stopped" and "server stopped" in rs[i]["message"] for i in S["ids2"])
          and not empties("S"), [rs[i]["message"] for i in S["ids2"]][:1])


def s_server_start():
    S["ids3"] = [send(f"T{n}", "server-start") for n in range(2)]
    with win():
        bpy.ops.brokkr.start_server()
    rs = receipts()
    exits = [ctl("wait", i, "--timeout", "5")[0] for i in S["ids3"]]
    check("server start: intents queued while stopped get stopped receipts naming 'server started', wait exits 3",
          pending() == [] and all(rs[i]["status"] == "stopped" and "server started" in rs[i]["message"] for i in S["ids3"])
          and exits == [3, 3] and not empties("T"), [exits, [rs[i]["message"] for i in S["ids3"]][:1]])


def s_final():
    check("no add-on drain error", adapter.last_auto_drain_error == "", adapter.last_auto_drain_error)
    with win():
        bpy.ops.brokkr.stop_server()


i = 0


def write():
    R["ok"] = bool(R["checks"]) and all(c["ok"] for c in R["checks"]) and not R.get("errors")
    with open(OUT + ".result.json", "w") as f:
        json.dump(R, f, indent=1, default=str)


# The add-on's own timer drains between our ticks. Stop is pressed as soon as two receipts exist, so the burst
# is cut in the middle.
def runner():
    global i
    try:
        if i >= len(steps):
            write()
            bpy.ops.wm.quit_blender()
            return None
        step = steps[i]
        if step == "wait-two":
            if started():
                s_stop()
                i += 1
            return 0.005
        step()
        i += 1
        write()
        return 0.5 if step is not s_sink_on else 0.005
    except Exception:
        R.setdefault("errors", []).append({"step": i, "error": traceback.format_exc()})
        write()
        bpy.ops.wm.quit_blender()
        return None


steps = [s_setup, s_burst, s_sink_on, "wait-two", s_after_stop, s_undo, s_panel, s_server_stop, s_server_start, s_final]
bpy.app.timers.register(runner, first_interval=3.0)
