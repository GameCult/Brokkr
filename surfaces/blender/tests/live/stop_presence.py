"""Live proof, in GUI Blender with the add-on enabled, of Stop and presence, with real brokkr-ctl sends.

  BROKKR_SCRATCH=<scratch dir for the store>
  BROKKR_CTL=<path to the built brokkr-ctl>
  BROKKR_ADDON_MODULE=<default bl_ext.user_default.brokkr_bridge, the extension install>
  BROKKR_CULTLIB=<CultLib packages dir>
  Private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS are required (refused otherwise).
    blender --factory-startup --python stop_presence.py -- <out>
  Run a second Blender on the same store with BROKKR_PHASE=closed for the sink-off, node-closed answer.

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
import time
import traceback
from pathlib import Path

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


SEND = ["send", "createObject", "--set", 'objectType="EMPTY"']


def send(name, note):
    code, out = ctl(*SEND, "--set", f'name="{name}"', "--note", note, "--no-wait")
    match = re.search(r"commandId:\s*(\S+)", out)
    assert code == 0 and match, (code, out)
    return match.group(1)


def spawn(name, note):
    """A brokkr-ctl send that runs beside Blender's timers: the sender is another process, as an agent is."""
    return subprocess.Popen([CTL, "blender", *SEND, "--set", f'name="{name}"', "--note", note, "--no-wait"],
                            env=ENV, stdout=subprocess.PIPE, text=True)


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
BURST = 20


def s_setup():
    """A default install: no server, no snapshot, Auto Capture off, sink off. An idle session makes no store."""
    check("setup: default install, no node open and no store file", not adapter.node_open and not Path(CACHE).exists(),
          [adapter.node_open, Path(CACHE).exists()])


def s_idle_check():
    check("idle: with the sink off and no store, the timer has still opened no node and made no store",
          not adapter.node_open and not Path(CACHE).exists(), [adapter.node_open, Path(CACHE).exists()])
    prefs.auto_drain_commands = True  # the operator ticks the sink


def node_opened():
    return adapter.node_open


def s_open():
    check("sink on with the node closed: the timer opened the node itself (an empty node writes no file until something is put)", adapter.node_open, None)
    with win():
        bpy.ops.brokkr.capture_snapshot()  # she presses Capture, so brokkr-ctl status has a snapshot to read
    code, out = ctl("status")
    check("the stored snapshot says agentCommandsEnabled: true", code == 0 and "agentCommandsEnabled: true" in out, out)


def s_burst():
    S["procs"] = [spawn(f"B{n:02d}", "burst") for n in range(BURST)]


def started():
    return len(receipts()) >= 2


def s_stop():
    S["at_stop"] = sorted(receipts())
    S["panel_before"] = panel().labels  # what she sees the moment before she presses Stop, mid-burst
    with win():
        S["stop_result"] = bpy.ops.brokkr.stop_agents()
    S["pending_after_stop"] = adapter.pending_count


def finished():
    return all(p.poll() is not None for p in S["procs"]) and pending() == []


def s_after_stop():
    ids = []
    for proc in S["procs"]:
        match = re.search(r"commandId:\s*(\S+)", proc.stdout.read())
        ids.append(match.group(1))
    S["ids"] = ids
    rs = receipts()
    states = {i: (rs.get(i) or {}).get("status") for i in ids}
    accepted = [i for i, st in states.items() if st == "accepted"]
    stopped = [i for i, st in states.items() if st == "stopped"]
    R["notes"]["states"] = states
    check("stop: every one of the 20 intents has a receipt, each accepted or stopped, none missing",
          len(accepted) + len(stopped) == BURST and len(stopped) >= 1 and len(accepted) >= 2, states)
    check("stop: the queue is empty, the sink is off, Pending read 0 the moment Stop returned",
          pending() == [] and prefs.auto_drain_commands is False and S["stop_result"] == {"FINISHED"}
          and S["pending_after_stop"] == 0, [pending(), S["stop_result"], S["pending_after_stop"]])
    check("stop: exactly the accepted intents ran and the stopped ones left no object",
          len(empties("B")) == len(accepted), [len(empties("B")), len(accepted)])
    check("stop: each accepted intent is one labelled undo step the receipt names",
          all(rs[i]["undoLabel"].startswith("Brokkr nibu/hands: createObject ") for i in accepted),
          [rs[i]["undoLabel"] for i in accepted][:3])
    check("stop: stopped receipts say who, what and why, and never carry an undo label",
          all(rs[i]["requestedBy"] == "nibu/hands" and rs[i]["action"] == "createObject" and rs[i]["undoLabel"] == ""
              and ("stopped by the operator" in rs[i]["message"] or "agent commands are off" in rs[i]["message"])
              for i in stopped), sorted({rs[i]["message"][:50] for i in stopped}))
    R["notes"]["stop_reasons"] = sorted({rs[i]["message"][:48] for i in stopped})
    exits = {i: (states[i], ctl("wait", i, "--timeout", "5")[0]) for i in ids}
    R["notes"]["wait_exits"] = exits
    check("stop: brokkr-ctl wait exits 0 for accepted and the distinct 3 for stopped",
          all(code == (0 if st == "accepted" else 3) for st, code in exits.values()), sorted(set(exits.values())))
    code, out = ctl("status")
    check("stop: brokkr-ctl status now reads agentCommandsEnabled: false", "agentCommandsEnabled: false" in out, out)


def s_late():
    """An agent that never saw Stop sends again and waits: the add-on's timer answers at once, nothing queues."""
    S["late_began"] = time.time()
    S["late"] = subprocess.Popen([CTL, "blender", *SEND, "--set", 'name="Late"', "--note", "late", "--timeout", "10"],
                                 env=ENV, stdout=subprocess.PIPE, text=True)


def late_done():
    return S["late"].poll() is not None


def s_late_check():
    took = time.time() - S["late_began"]
    out = S["late"].stdout.read()
    code = S["late"].returncode
    R["notes"]["late"] = {"exit": code, "seconds": round(took, 2), "out": out}
    check("sink off: a send after Stop is answered stopped at once (wait exit 3, 'agent commands are off'), nothing queued",
          code == 3 and took < 5 and "agent commands are off" in out and pending() == [] and not empties("Late"),
          [code, took, out])
    S["receipt_count"] = len(receipts())
    prefs.auto_drain_commands = True  # she turns the sink back on


def s_reenabled():
    check("re-enable: nothing queued fires; the late intent never runs",
          pending() == [] and not empties("Late") and len(receipts()) == S["receipt_count"],
          [pending(), empties("Late"), len(receipts()) - S["receipt_count"]])
    before = len(empties("B"))
    with win():
        bpy.ops.ed.undo()
    check("stop + Ctrl+Z: one undo takes back the last agent step, nothing else", before - len(empties("B")) == 1,
          [before, len(empties("B"))])


def s_panel():
    before = "\n".join(S["panel_before"])
    R["notes"]["panel_before_stop"] = S["panel_before"]
    check("panel mid-burst: Agents is first under Stop, the agent is active, accepted receipts show note and undo label, each once",
          S["panel_before"].index("Agents") < S["panel_before"].index("Provider: brokkr.blender_editor")
          and "Active: nibu/hands" in before and "Agent commands: on" in before
          and "nibu/hands createObject accepted" in before and "burst" in before
          and "Brokkr nibu/hands: createObject" in before
          and before.count("createObject accepted") == len(S["at_stop"]), before)
    prefs.auto_drain_commands = False
    layout = panel()
    text = "\n".join(layout.labels)
    R["notes"]["panel_labels"] = layout.labels
    check("panel after Stop: Stop agents is the first operator drawn", layout.operators[:1] == ["brokkr.stop_agents"], layout.operators[:3])
    check("panel after Stop: commands off, pending 0, the stopped receipts listed with who and what",
          "Agent commands: off" in text and "Pending: 0" in text and "nibu/hands createObject stopped" in text, text)
    prefs.auto_drain_commands = True


def s_server_up():
    with win():
        bpy.ops.brokkr.start_server()


def s_server_stop():
    S["ids2"] = [send(f"S{n}", "server-stop") for n in range(3)]  # the sender blocks Blender's thread: they cannot drain yet
    check("server stop: three intents queued behind a running server, sink on", len(pending()) == 3, len(pending()))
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
# is cut in the middle; sends that arrive after it meet a sink that is off.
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
        if step in ("wait-done", "wait-late", "wait-store", "wait-idle"):
            if step == "wait-idle":
                S["idle"] = S.get("idle", 0) + 1
            if {"wait-done": finished, "wait-late": late_done, "wait-store": node_opened,
                "wait-idle": lambda: S.get("idle", 0) >= 15}[step]():
                i += 1
            return 0.1
        step()
        i += 1
        write()
        return 0.005 if step is s_burst else 0.5
    except Exception:
        R.setdefault("errors", []).append({"step": i, "error": traceback.format_exc()})
        write()
        bpy.ops.wm.quit_blender()
        return None


if os.environ.get("BROKKR_PHASE") == "closed":
    # Phase two, a fresh Blender on the phase-one store: sink off, no node opened, a store on disk. A send must
    # be answered stopped within a tick.
    def s_closed():
        check("phase two: a store on disk from phase one, sink off, no snapshot published this session",
              Path(CACHE).exists() and not prefs.auto_drain_commands and adapter.last_snapshot is None, None)
        S["late_began"] = time.time()
        S["late"] = subprocess.Popen([CTL, "blender", *SEND, "--set", 'name="Closed"', "--note", "closed", "--timeout", "10"],
                                     env=ENV, stdout=subprocess.PIPE, text=True)

    def s_closed_check():
        out, code, took = S["late"].stdout.read(), S["late"].returncode, time.time() - S["late_began"]
        R["notes"]["closed"] = {"exit": code, "seconds": round(took, 2), "out": out}
        check("phase two: a send to a sink-off Blender with a closed node is answered stopped at once (exit 3)",
              code == 3 and took < 5 and "agent commands are off" in out and not empties("Closed"), [code, took, out])
    steps = [s_closed, "wait-late", s_closed_check]
else:
    steps = [s_setup, "wait-idle", s_idle_check, "wait-store", s_open, s_burst, "wait-two", "wait-done", s_after_stop, s_late, "wait-late", s_late_check, s_reenabled, s_panel,
             s_server_up, s_server_stop, s_server_start, s_final]
bpy.app.timers.register(runner, first_interval=3.0)
