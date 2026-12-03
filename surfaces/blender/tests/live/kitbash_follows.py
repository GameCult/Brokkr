"""Live proof, in a background Blender, of brokkr_kitbash followers through run_intent: brokkr_kitbash.follow states a
ratio or a loop, posing a driver derives every follower in the same action (core.close_loop for a loop), a follower
refuses to be posed, brokkr.joints version 2 marks driven rows and pages, and each refusal changes nothing. Not part of
the unittest run: it needs Blender.

  blender --background --factory-startup --python-exit-code 1 --python surfaces/blender/tests/live/kitbash_follows.py -- <out>

Run it with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories (it refuses
without them). <out> is an absolute path; writes <out>.result.json and exits 1 when a check failed. The checks run
inside one try: an uncaught error is a failed check that names the check before it.

The scene, every strut 0.09 wide so its pins take a ram's: a four-bar (Crank on the root Ground, Rocker on the root
Base, Coupler closing on the crank); a ram (A_Barrel on the root Pad, A_Rod in its bore, closing on the rocker), named
to sort before the four-bar it waits on; ratio followers of the crank (Cap, Pinion, and X_Rod's slide in X_Barrel); a
torque link (T_Rod sliding in the root T_Barrel, T_Upper and T_Lower closing on T_Lug, a strut on the rod's
rod_end_back held at 90 degrees by limits of that one value. A real torque link exists to stop the rod rolling in its
barrel, so a lug with no travel is the mechanism and not a way around the kit; and a strut's two pins face one way, so
two arms from the barrel's pin cannot face the rod's own); a second crank (Crank2 on the root Ground2)
whose ram closes on the rocker, and a loop hung from its own driver (K3, B3, Rk3, Cp3 on the root G3), for the
one-driver refusals at the statement, and after it an attach, a clear, widened limits, a pose over limits written by hand and a
detach that would each give a stated loop a second driver, and the reads that tell of one made by hand (follows.holds, the joints report's manyDrivers); Idle and Tip for the refusals and for the writes a two-driver loop does not refuse; a tree of 264 struts with 62-character names for a joints
report over several receipts. Bounds follow lodur:ruling:deterministic-bound-margin, both readings beside each; the
result file carries the readings.
"""
import importlib.util
import json
import math
import os
import sys
import tempfile
import time
import traceback
import types
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix

SURFACE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SURFACE / "tools"))
import private_dirs  # noqa: E402

_refused = private_dirs.refusal(os.environ, os.path.expanduser("~"), lambda kind: bpy.utils.user_resource(kind))
if _refused:
    raise SystemExit(_refused)
OUT = sys.argv[sys.argv.index("--") + 1]
if not Path(OUT).is_absolute():
    raise SystemExit(f"{OUT!r} is not an absolute path")
package = types.ModuleType("brokkr_bridge")
package.__path__ = [str(SURFACE / "brokkr_bridge")]
sys.modules["brokkr_bridge"] = package
from brokkr_bridge import blender_target as bt  # noqa: E402

import addon_utils  # noqa: E402

spec = importlib.util.spec_from_file_location("brokkr_kitbash_core_reference", SURFACE / "brokkr_kitbash" / "core.py")
core = importlib.util.module_from_spec(spec)  # core as the unit tests load it: the frames every reading here is taken against
spec.loader.exec_module(core)

sys.path.append(str(SURFACE))
bpy.ops.wm.read_factory_settings(use_empty=True)
for module in ("brokkr_mesh_polish", "brokkr_kitbash"):
    addon_utils.enable(module, default_set=True)
target = bt.BrokkrBlenderTarget(bpy)
WORK = Path(tempfile.mkdtemp(prefix="brokkr-kitbash-follows-"))
target.configure_action_dirs("", str(WORK))
target.reload_host_actions()
R = {"blender": bpy.app.version_string, "checks": [], "hostErrors": target.host_actions()[1], "readings": {}}
COUNT = [0]
kit = core.load_kit("mechanical")
# Each mutant's reading below is its least over the cases here that it changes; the shipped reading is the worst.
# Metres (or a difference of unit vectors) between a loop's closing socket and the socket it closes on, read from the two
# world matrices after a driver was posed; a rod's slide against this file's own solve reads against it too. Shipped
# worst 6.4e-07 (float32 matrices); least claimed mutant 0.041 (F11, the ram solved before the four-bar whose rocker it
# closes on, at the smallest turn here); separation 250 each side.
CLOSED = 1.6e-4
# Degrees between a loop follower's roll and the one this file solves by its own steps of core.close_loop from the rest
# pose. Shipped worst 3.3e-05 (an action's roll is a float32 field); least claimed mutant 2.7 (F11 again: the barrel
# aimed at where the rocker was); separation 290 each side.
SOLVED = 9.4e-3
# A ratio follower's roll in degrees or slide in metres against k x the driver's value + offset, read from the stored
# values. Shipped 0: the same doubles. A rule, a double's rounding at these sizes (6e-14 at 360) with room; mutant R1
# (the ratio taken from the driver's value before the pose) reads 0.09 on the crosshead's slide and 45 on the kneecap.
RATIO = 1e-9
ROT = [0.3, -0.2, 0.5]  # the roots' rotation: no axis of the scene lines up with the world's
D0, REST = 30.0, (-40.0, 70.0)  # the four-bar at rest: the crank's roll, and the rocker's and coupler's
RAM_REST = (200.0, 0.1)         # the ram at rest: the barrel's roll and the rod's slide


def check(name, ok, detail=None):
    try:
        json.dumps(detail, default=str)
    except TypeError:
        detail = repr(detail)
    R["checks"].append({"name": name, "ok": bool(ok), "detail": None if ok else detail})


def reading(name, value):
    R["readings"][name] = max(R["readings"].get(name, 0.0), float(value))
    return float(value)


def send(action, **fields):
    COUNT[0] += 1
    receipt = target.run_intent(bpy.context, {"commandId": f"live-{COUNT[0]}", "requestedBy": "test/driver", "action": action, **fields})
    result = None
    if receipt.get("hostResult"):
        try:
            result = json.loads(receipt["hostResult"])
        except ValueError:
            result = None
    if not action.endswith(("place_part", "attach")) or receipt["status"] != "accepted":
        print("SEND", action, receipt["status"], str(receipt["message"])[:300], flush=True)
    return receipt, result


def place(name, part, params="", world=None):
    send("brokkr_kitbash.place_part", part=part, object_name=name, params=params)
    if world is not None:
        world = Matrix(np.asarray(world).tolist())
        send("setObjectTransform", targetObjectName=name, location=list(world.translation), rotationEuler=list(world.to_euler("XYZ")))
    return bpy.data.objects[name]


def attach(name, socket_name, parent, parent_socket, roll=0.0):
    receipt, _ = send("brokkr_kitbash.attach", object_name=name, socket=socket_name, parent_name=parent, parent_socket=parent_socket, roll=roll)
    return receipt["status"] == "accepted"


def socket(obj, name):
    built = core.build(core.part(kit, obj["kit_part"]), json.loads(obj["kit_params"]))
    return next(s for s in built.sockets if s["name"] == name)


def world(obj):
    return np.array(obj.matrix_world, dtype=np.float64)


def frame(obj, name):
    """A socket's world frame, from the object's matrix_world and core's build of its stored params."""
    return world(obj) @ socket(obj, name)["matrix"]


def apart(obj, name, other, other_name):
    """How far two sockets stand from meeting as a pin, read from the scene: origins apart, or normals not opposed."""
    a, b = frame(obj, name), frame(other, other_name)
    return max(float(np.abs(a[:3, 3] - b[:3, 3]).max()), float(np.abs(a[:3, 2] + b[:3, 2]).max()))


def connection(name):
    receipt, report = send("brokkr_kitbash.report", object_name=name)
    return report["parts"][0]["connection"] if report else {"error": receipt["message"]}


def scene_state():
    return {o.name: (o.parent and o.parent.name, np.round(np.array(o.matrix_basis), 6).tolist(), np.round(np.array(o.matrix_parent_inverse), 6).tolist(), len(o.data.vertices),
                     {k: repr(o[k]) for k in sorted(o.keys()) if k.startswith("kit_")}) for o in bpy.data.objects}


def refused(label, action, fields, *expected):
    state = scene_state()
    receipt, _ = send(action, **fields)
    check(f"refused, scene unchanged: {label}", receipt["status"] != "accepted" and all(text in str(receipt["message"]) for text in expected) and scene_state() == state,
          [receipt["status"], receipt["message"], expected])


def stepped(solve, seed, start, end, step):
    """This file's own derivation: the loop's two values after the input goes from start to end in steps of at most `step`."""
    count = max(1, math.ceil(abs(end - start) / step))
    for index in range(1, count + 1):
        seed, _ = solve(start + (end - start) * index / count, seed)
    return seed


def turned(a, b):
    return abs((a - b + 180.0) % 360.0 - 180.0)


try:
    rows = [row["name"] for row in target.host_actions()[0] if row["name"].startswith("brokkr_kitbash.")]
    check("follow loads as a host action after joints, with no errors", not R["hostErrors"] and "brokkr_kitbash.joints" in rows
          and rows[rows.index("brokkr_kitbash.joints") + 1] == "brokkr_kitbash.follow", [R["hostErrors"], rows])

    # --- the four-bar -----------------------------------------------------------------------------------------------------
    turn = np.eye(4)
    turn[:3, :3] = core._rotation([math.degrees(v) for v in ROT])
    turn[:3, 3] = [1.0, 2.0, 3.0]
    W = "width=0.09; "
    ground = place("Ground", "strut", W + "length=0.8", turn)
    crank, rocker, coupler = place("Crank", "strut", W + "length=0.5"), place("Rocker", "strut", W + "length=0.9"), place("Coupler", "strut", W + "length=0.7")
    attach("Crank", "end_a", "Ground", "end_a", D0)

    def crank_pin(roll, name="end_b"):
        return world(ground) @ core.mate(socket(ground, "end_a"), socket(crank, "end_a"), roll) @ socket(crank, name)["matrix"]

    def rocker_world(base_world, roll):
        return base_world @ core.mate(socket(ground, "end_a"), socket(rocker, "end_a"), roll)

    end = rocker_world(turn, REST[0]) @ core.mate(socket(rocker, "end_b"), socket(coupler, "end_a"), REST[1]) @ socket(coupler, "end_b")["matrix"]
    shift = np.eye(4)
    shift[:3, 3] = crank_pin(D0)[:3, 3] - end[:3, 3]
    base = place("Base", "strut", W + "length=0.8", shift @ turn)  # where the loop closes at rest
    attach("Rocker", "end_a", "Base", "end_a", REST[0])
    attach("Coupler", "end_a", "Rocker", "end_b", REST[1])
    receipt, report = send("brokkr_kitbash.close", object_name="Coupler", socket="end_b", other_name="Crank", other_socket="end_b")
    check("the four-bar stands closed at rest: crank on Ground, rocker on Base, the coupler's end closing on the crank's", receipt["status"] == "accepted"
          and report["closure"]["holds"] is True, [receipt["message"], report and report["closure"]])
    four_bar = [(socket(base, "end_a"), socket(rocker, "end_a"), "revolute"), (socket(rocker, "end_b"), socket(coupler, "end_a"), "revolute")]

    def solve_four_bar(roll, seed):
        return core.close_loop(world(base), four_bar, socket(coupler, "end_b"), crank_pin(roll), seed)

    # --- parts for the refusals ---------------------------------------------------------------------------------------------
    far = np.eye(4)
    far[:3, 3] = [0.0, -8.0, 0.0]
    place("Idle", "strut", W), place("Tip", "strut", W), place("Loose", "strut", W)
    attach("Idle", "end_a", "Ground", "end_b", 15.0)
    attach("Tip", "end_a", "Idle", "end_b", 0.0)
    tank = place("Tank", "tank", "radius=0.3; length=1.2")
    place("Brk", "bracket")
    attach("Brk", "mount", "Tank", "lug_b")
    loop = '{"driver": "Crank", "kind": "loop"}'
    refused("a loop whose two ends both stand still when the driver moves (F7)", "brokkr_kitbash.follow", {"object_name": "Coupler", "record": '{"driver": "Idle", "kind": "loop"}'},
            "'Base' (the base) and 'Crank' (closed on), neither moves with 'Idle'")
    place("G3", "strut", W + "length=0.8", far @ far @ far @ turn)
    k3, b3, rk3, cp3 = place("K3", "strut", W + "length=0.5"), place("B3", "strut", W + "length=0.8"), place("Rk3", "strut", W + "length=0.9"), place("Cp3", "strut", W + "length=0.7")
    attach("K3", "end_a", "G3", "end_a", 10.0)
    attach("B3", "end_a", "K3", "end_a_back", 0.0)
    hung = None
    for guess in ((g0, g1) for g0 in range(-180, 180, 45) for g1 in range(-180, 180, 45)):  # a pose at which a rocker and coupler on B3 close on K3
        try:
            hung, _ = core.close_loop(world(b3), [(socket(b3, "end_b"), socket(rk3, "end_a"), "revolute"), (socket(rk3, "end_b_back"), socket(cp3, "end_a"), "revolute")],
                                      socket(cp3, "end_b"), frame(k3, "end_b"), (float(guess[0]), float(guess[1])))
            break
        except core.KitError:
            continue
    attach("Rk3", "end_a", "B3", "end_b", core._wrapped(hung[0]) if hung else 0.0)
    attach("Cp3", "end_a", "Rk3", "end_b_back", core._wrapped(hung[1]) if hung else 0.0)
    receipt, report = send("brokkr_kitbash.close", object_name="Cp3", socket="end_b", other_name="K3", other_socket="end_b")
    check("a loop whose base hangs from the part it closes on stands closed", hung is not None and receipt["status"] == "accepted" and report["closure"]["holds"] is True, [hung, receipt["message"]])
    refused("a loop whose two ends both move with the driver (F7, the other half)", "brokkr_kitbash.follow", {"object_name": "Cp3", "record": '{"driver": "K3", "kind": "loop"}'},
            "'B3' (the base) and 'K3' (closed on), both move with 'K3'")
    refused("a loop follower that states no closure", "brokkr_kitbash.follow", {"object_name": "Rocker", "record": loop}, "'Rocker' states no closure that holds")
    refused("a follower on a rigid connection", "brokkr_kitbash.follow", {"object_name": "Brk", "record": '{"driver": "Crank", "kind": "ratio", "k": 1, "offset": 0}'},
            "socket type 'mount' states no dof")
    refused("a follower that is not attached", "brokkr_kitbash.follow", {"object_name": "Loose", "record": loop}, "'Loose' (the follower) is not attached")
    refused("a part that follows itself", "brokkr_kitbash.follow", {"object_name": "Idle", "record": '{"driver": "Idle", "kind": "ratio", "k": 1, "offset": 0}'}, "'Idle' is the follower itself")
    refused("a driver below its follower", "brokkr_kitbash.follow", {"object_name": "Idle", "record": '{"driver": "Tip", "kind": "ratio", "k": 1, "offset": 0}'}, "'Tip' is below 'Idle'")
    for bad in ('{"driver": "Crank", "kind": "ratio", "k": 0, "offset": 0}', '{"driver": "Crank", "kind": "ratio", "k": 1}', '{"driver": "Crank", "kind": "gear"}',
                '{"driver": "Crank", "kind": "loop", "k": 1}', "[1, 2]", '{"a"'):
        refused(f"a record that is not one of the three shapes: {bad}", "brokkr_kitbash.follow", {"object_name": "Idle", "record": bad}, "record must be")
    refused("clearing a part that follows nothing", "brokkr_kitbash.follow", {"object_name": "Idle", "record": "null"}, "'Idle' follows nothing")

    # --- a loop follows -----------------------------------------------------------------------------------------------------
    receipt, report = send("brokkr_kitbash.follow", object_name="Coupler", record=loop)
    rocker_row, coupler_row = connection("Rocker"), report["connection"] if report else None
    check("follow states the loop on the closing part and its parent, both following the crank, and the report lists them as written",
          receipt["status"] == "accepted" and [f["part"] for f in report["followers"]] == ["Rocker", "Coupler"]
          and coupler_row["follows"] == {"driver": "Crank", "kind": "loop", "k": None, "offset": None, "holds": True, "reason": None} == rocker_row["follows"]
          and json.loads(rocker["kit_follows"]) == {"kind": "loop"} == json.loads(coupler["kit_follows"]) and rocker["kit_follows_driver"] == crank == coupler["kit_follows_driver"],
          [receipt["message"], report and report.get("followers"), rocker_row, coupler_row])
    seed = REST
    for roll, label in ((75.0, "a 45 degree turn"), (150.0, "to 120 past rest"), (D0, "and back to rest"), (0.0, "30 the other way")):
        was = crank["kit_roll"]
        receipt, report = send("brokkr_kitbash.roll", object_name="Crank", roll=roll)
        seed = stepped(solve_four_bar, seed, was, roll, 5.0)
        ok = receipt["status"] == "accepted" and reading("closed", apart(coupler, "end_b", crank, "end_b")) < CLOSED
        ok = ok and max(reading("solved", turned(rocker["kit_roll"], seed[0])), reading("solved", turned(coupler["kit_roll"], seed[1]))) < SOLVED
        check(f"rolling the crank {label} moves rocker and coupler with it: the closure holds in the scene and the rolls are this file's own stepped solve",
              ok and [f["part"] for f in report["followers"]] == ["Rocker", "Coupler"] and report["closures"][0] == {"part": "Coupler", "to": "Crank", "holds": True}
              and connection("Rocker")["holds"] and connection("Coupler")["holds"], [receipt["message"], R["readings"], report and report.get("followers"), seed])
    refused("the crank driven past the loop's dead centre, naming the driver's value and the closing part", "brokkr_kitbash.roll", {"object_name": "Crank", "roll": -5.0},
            "'Crank' at -5: the loop 'Coupler' closes on 'Crank' ('Rocker' and 'Coupler' follow): the loop is at a dead centre", "nothing changed")
    send("brokkr_kitbash.roll", object_name="Crank", roll=-2.0)  # beside the toggle: 32 back from rest
    seed = stepped(solve_four_bar, seed, 0.0, -2.0, 5.0)
    jump = None
    for roll in range(10, 151):  # the nearest jump from here that one solve from the stated rolls does not survive: refused in the dead centre, or on the other branch
        direct = stepped(solve_four_bar, seed, -2.0, float(roll), 5.0)
        try:
            once, _ = solve_four_bar(float(roll), seed)
        except core.KitError:
            once = None
        if once is None or turned(once[0], direct[0]) > 1.0:
            jump = float(roll)
            break
    R["readings"]["jump"] = jump or 0.0
    receipt, report = send("brokkr_kitbash.roll", object_name="Crank", roll=jump or 47.0)
    seed = stepped(solve_four_bar, seed, -2.0, jump or 47.0, 5.0)
    check("a jump from beside the toggle that one solve from the stated rolls does not survive ends on the stepped answer, the branch the linkage is on (F2)",
          jump is not None and receipt["status"] == "accepted" and reading("solved", turned(rocker["kit_roll"], seed[0])) < SOLVED and reading("solved", turned(coupler["kit_roll"], seed[1])) < SOLVED
          and reading("closed", apart(coupler, "end_b", crank, "end_b")) < CLOSED, [jump, receipt["message"], rocker["kit_roll"], coupler["kit_roll"], seed])
    send("brokkr_kitbash.roll", object_name="Crank", roll=D0)
    seed = stepped(solve_four_bar, seed, jump or 47.0, D0, 5.0)

    # --- followers are derived only ---------------------------------------------------------------------------------------
    for name in ("Rocker", "Coupler"):
        refused(f"roll on the follower {name}, naming its driver (F4)", "brokkr_kitbash.roll", {"object_name": name, "roll": 10.0}, f"{name!r} follows 'Crank' (loop): its value is derived")
    refused("aim on a follower", "brokkr_kitbash.aim", {"object_name": "Rocker", "axis": "+z", "direction_x": 1.0, "direction_y": 0.0, "direction_z": 0.0}, "'Rocker' follows 'Crank'")
    refused("reach on a follower", "brokkr_kitbash.reach", {"object_name": "Rocker", "socket": "end_b", "direction_x": 0.0, "direction_y": 0.0, "direction_z": 1.0, "height": 3.0}, "'Rocker' follows 'Crank'")
    was = rocker["kit_roll"]
    receipt, report = send("brokkr_kitbash.joint", object_name="Rocker", record='{"limits": [-100, 20], "mechanism": "rocker"}')
    check("joint on a follower states limits and a mechanism and keeps its derived value and its statement", receipt["status"] == "accepted" and rocker["kit_roll"] == was
          and report["connection"]["limits"] == [-100.0, 20.0] and report["connection"]["mechanism"] == "rocker" and report["connection"]["follows"]["holds"] is True,
          [receipt["message"], report and report["connection"]])
    refused("joint limits on a follower that do not hold its derived value", "brokkr_kitbash.joint", {"object_name": "Rocker", "record": '{"limits": [0, 20]}'}, "is outside the joint's limits")
    refused("a driver that is itself a follower", "brokkr_kitbash.follow", {"object_name": "Idle", "record": '{"driver": "Rocker", "kind": "ratio", "k": 1, "offset": 0}'},
            "'Rocker' is itself a follower")
    refused("a follower that drives another", "brokkr_kitbash.follow", {"object_name": "Crank", "record": '{"driver": "Idle", "kind": "ratio", "k": 1, "offset": 0}'},
            "'Crank' drives 'Coupler': a driver is never a follower")
    refused("a follower that already follows", "brokkr_kitbash.follow", {"object_name": "Coupler", "record": loop}, "'Rocker' already follows")
    refused("a closure stated by a loop's parent follower", "brokkr_kitbash.close", {"object_name": "Rocker", "socket": "end_a_back", "other_name": "Loose", "other_socket": "end_a"},
            "'Rocker' follows as the parent of a loop")

    # --- ratios -----------------------------------------------------------------------------------------------------------------
    place("Cap", "strut", W), place("Pinion", "strut", W), place("X_Barrel", "ram_barrel"), place("X_Rod", "ram_rod")
    attach("Cap", "end_a", "Crank", "end_a_back", 0.0)
    attach("Pinion", "end_a", "Ground", "end_b_back", 0.0)
    attach("X_Barrel", "base", "Ground", "end_a_back", 90.0)
    attach("X_Rod", "piston", "X_Barrel", "bore", 0.0)
    cap, pinion, x_rod = (bpy.data.objects[name] for name in ("Cap", "Pinion", "X_Rod"))
    half = '{"driver": "Crank", "kind": "ratio", "k": 0.5, "offset": 0}'
    refused("a ratio whose driver states no limits (F3)", "brokkr_kitbash.follow", {"object_name": "Cap", "record": half}, "'Cap' follows it by ratio, and a ratio's driver states limits")
    send("brokkr_kitbash.joint", object_name="Crank", record='{"limits": [-2, 160], "mechanism": "crank"}')
    receipts = [send("brokkr_kitbash.follow", object_name="Cap", record=half), send("brokkr_kitbash.follow", object_name="Pinion", record='{"driver": "Crank", "kind": "ratio", "k": -3, "offset": 10}'),
                send("brokkr_kitbash.follow", object_name="X_Rod", record='{"driver": "Crank", "kind": "ratio", "k": 0.001, "offset": 0.02}')]

    def ratios():
        at = crank["kit_roll"]
        return max(reading("ratio", turned(cap["kit_roll"], 0.5 * at)), reading("ratio", turned(pinion["kit_roll"], -3.0 * at + 10.0)), reading("ratio", abs(x_rod["kit_slide"] - (0.001 * at + 0.02))))

    check("a kneecap at k 0.5, a pinion at k -3 and a crosshead's slide at 0.001 m a degree follow the crank at once: each is k x its roll + offset",
          all(receipt["status"] == "accepted" for receipt, _ in receipts) and ratios() < RATIO and abs(cap["kit_roll"] - 15.0) < RATIO and abs(x_rod["kit_slide"] - 0.05) < RATIO
          and [f["part"] for f in receipts[2][1]["followers"]] == ["Cap", "Pinion", "X_Rod", "Rocker", "Coupler"]
          and receipts[2][1]["connection"]["follows"] == {"driver": "Crank", "kind": "ratio", "k": 0.001, "offset": 0.02, "holds": True, "reason": None}
          and connection("X_Rod")["holds"] and connection("Cap")["holds"], [[r["message"] for r, _ in receipts], R["readings"], receipts[2][1] and receipts[2][1].get("followers")])
    receipt, report = send("brokkr_kitbash.roll", object_name="Crank", roll=120.0)
    seed = stepped(solve_four_bar, seed, D0, 120.0, 5.0)
    check("rolling the crank moves ratio followers and the loop in one action: ratios first in the report, the pinion's roll brought inside a turn",
          receipt["status"] == "accepted" and ratios() < RATIO and abs(pinion["kit_roll"] - 10.0) < RATIO and abs(x_rod["kit_slide"] - 0.14) < RATIO
          and reading("closed", apart(coupler, "end_b", crank, "end_b")) < CLOSED and reading("solved", turned(rocker["kit_roll"], seed[0])) < SOLVED
          and reading("slid", float(np.linalg.norm(frame(x_rod, "piston")[:3, 3] - frame(x_rod.parent, "bore")[:3, 3] - 0.14 * frame(x_rod.parent, "bore")[:3, 2]))) < CLOSED
          and [f["part"] for f in report["followers"]] == ["Cap", "Pinion", "X_Rod", "Rocker", "Coupler"], [receipt["message"], R["readings"], pinion["kit_roll"], x_rod["kit_slide"]])
    refused("slide on a follower", "brokkr_kitbash.slide", {"object_name": "X_Rod", "slide": 0.1}, "'X_Rod' follows 'Crank' (ratio): its value is derived")
    send("brokkr_kitbash.joint", object_name="Cap", record='{"limits": [0, 70]}')
    refused("a pose of the driver that takes a follower outside its own limits: the driver is not written either (F5)", "brokkr_kitbash.roll", {"object_name": "Crank", "roll": 150.0},
            "'Cap' on 'Crank': its roll 75 is outside the joint's limits 0 to 70")
    refused("clearing the limits of a driver a ratio follows", "brokkr_kitbash.joint", {"object_name": "Crank", "record": '{"limits": null}'}, "'Cap' follows it by ratio, and a ratio's driver states limits")
    receipt, report = send("brokkr_kitbash.follow", object_name="Pinion", record="null")
    cleared = receipt["status"] == "accepted" and report["cleared"] == ["Pinion"] and report["connection"]["follows"] is None and "kit_follows" not in pinion and "kit_follows_driver" not in pinion
    receipt, report = send("brokkr_kitbash.roll", object_name="Pinion", roll=33.0)
    check("follow with null clears the statement, and the part is posed by hand again", cleared and receipt["status"] == "accepted" and abs(pinion["kit_roll"] - 33.0) < RATIO, [receipt["message"]])

    # --- two loops: a ram closing on the rocker, solved after the four-bar ---------------------------------------------------
    send("brokkr_kitbash.roll", object_name="Crank", roll=D0)
    seed = stepped(solve_four_bar, seed, 120.0, D0, 5.0)
    a_barrel, a_rod = place("A_Barrel", "ram_barrel"), place("A_Rod", "ram_rod")

    def rod_end(pad_world, values, pin=None):
        return (pad_world @ core.mate(pin or socket(ground, "end_a"), socket(a_barrel, "base"), values[0]) @ core.mate(socket(a_barrel, "bore"), socket(a_rod, "piston"), 0.0, values[1])
                @ socket(a_rod, "rod_end")["matrix"])

    # one driver: a ram on a second crank closes on the rocker, which follows the first (the probe of finding second-driver-loop-opens)
    place("S_Barrel", "ram_barrel"), place("S_Rod", "ram_rod")
    crank2 = place("Crank2", "strut", W + "length=0.4")
    shift = np.eye(4)
    shift[:3, 3] = frame(rocker, "end_b_back")[:3, 3] - rod_end(turn, RAM_REST, socket(crank2, "end_b"))[:3, 3]
    place("Ground2", "strut", W + "length=0.8", shift @ turn @ np.linalg.inv(core.mate(socket(ground, "end_a"), socket(crank2, "end_a"), 20.0)))
    attach("Crank2", "end_a", "Ground2", "end_a", 20.0)
    attach("S_Barrel", "base", "Crank2", "end_b", RAM_REST[0])
    attach("S_Rod", "piston", "S_Barrel", "bore", 0.0)
    send("brokkr_kitbash.slide", object_name="S_Rod", slide=RAM_REST[1])
    receipt, report = send("brokkr_kitbash.close", object_name="S_Rod", socket="rod_end", other_name="Rocker", other_socket="end_b_back")
    check("a ram on a second crank stands closed on the rocker", receipt["status"] == "accepted" and report["closure"]["holds"] is True, [receipt["message"], report and report["closure"]])
    refused("a loop whose ends depend on two drivers: its base is its own driver and the part it closes on follows another", "brokkr_kitbash.follow",
            {"object_name": "S_Rod", "record": '{"driver": "Crank2", "kind": "loop"}'},
            "'Crank2' (the base) and 'Rocker' (closed on), depend on more than one driver: 'Crank2' and 'Crank' ('Rocker' follows it)", "A follower takes its value from one driver")
    refused("and with the crank as the driver: the ram's base hangs from the second crank, which is posed by hand", "brokkr_kitbash.follow", {"object_name": "S_Rod", "record": loop},
            "depend on more than one driver: 'Crank' and 'Crank2' (it follows nothing and its joint has travel, so it is posed by hand)")
    receipt, _ = send("brokkr_kitbash.detach", object_name="S_Rod")
    check("the refused ram is detached, and the rocker's pin is free again", receipt["status"] == "accepted" and "kit_close" not in bpy.data.objects["S_Rod"], receipt["message"])

    shift = np.eye(4)
    shift[:3, 3] = frame(rocker, "end_b_back")[:3, 3] - rod_end(turn, RAM_REST)[:3, 3]
    pad = place("Pad", "strut", W + "length=0.8", shift @ turn)
    attach("A_Barrel", "base", "Pad", "end_a", RAM_REST[0])
    attach("A_Rod", "piston", "A_Barrel", "bore", 0.0)
    send("brokkr_kitbash.slide", object_name="A_Rod", slide=RAM_REST[1])
    send("brokkr_kitbash.close", object_name="A_Rod", socket="rod_end", other_name="Rocker", other_socket="end_b_back")
    receipt, report = send("brokkr_kitbash.follow", object_name="A_Rod", record=loop)
    check("a ram on its own ground pin closes on the rocker and follows the crank: the end it closes on follows the driver",
          receipt["status"] == "accepted" and [f["part"] for f in report["followers"]] == ["Cap", "X_Rod", "Rocker", "Coupler", "A_Barrel", "A_Rod"]
          and report["connection"]["follows"]["holds"] is True, [receipt["message"], report and report.get("followers")])
    ram_loop = [(socket(pad, "end_a"), socket(a_barrel, "base"), "revolute"), (socket(a_barrel, "bore"), socket(a_rod, "piston"), "prismatic")]
    ram_seed = RAM_REST
    for roll in (60.0, 110.0, 45.0):
        was = crank["kit_roll"]
        receipt, report = send("brokkr_kitbash.roll", object_name="Crank", roll=roll)
        count = max(1, math.ceil(abs(roll - was) / 5.0))
        for index in range(1, count + 1):  # this file's own derivation: at each step the four-bar, then the ram against the rocker where that step put it
            seed, _ = solve_four_bar(was + (roll - was) * index / count, seed)
            pin = rocker_world(world(base), seed[0]) @ socket(rocker, "end_b_back")["matrix"]
            ram_seed, _ = core.close_loop(world(pad), ram_loop, socket(a_rod, "rod_end"), pin, ram_seed)
        R["readings"][f"ram closed at {roll:g}"], R["readings"][f"ram solved at {roll:g}"] = apart(a_rod, "rod_end", rocker, "end_b_back"), turned(a_barrel["kit_roll"], ram_seed[0])
        check(f"rolling the crank to {roll:g} solves the four-bar and then the ram that closes on its rocker (F11): both closures hold and the barrel's roll and rod's slide are this file's own",
              receipt["status"] == "accepted" and reading("closed", apart(a_rod, "rod_end", rocker, "end_b_back")) < CLOSED and reading("closed", apart(coupler, "end_b", crank, "end_b")) < CLOSED
              and reading("solved", turned(a_barrel["kit_roll"], ram_seed[0])) < SOLVED and reading("closed", abs(a_rod["kit_slide"] - ram_seed[1])) < CLOSED
              and [f["part"] for f in report["followers"]][-4:] == ["Rocker", "Coupler", "A_Barrel", "A_Rod"]
              and [row for row in report["closures"] if not row["holds"]] == [], [receipt["message"], R["readings"], a_barrel["kit_roll"], a_rod["kit_slide"], ram_seed])

    # --- one driver, after the loop is stated: each action that could give a loop a second one refuses it -------------------------
    place("P_Mount", "strut", W + "length=0.8", far @ far @ far @ far @ far @ turn)
    refused("attach after the loop is stated: the ram's pad hung on a free pin is a second driver between the loop's ends", "brokkr_kitbash.attach",
            {"object_name": "Pad", "socket": "end_b", "parent_name": "P_Mount", "parent_socket": "end_a", "roll": 0.0},
            "the two ends of the loop 'A_Rod' closes, 'Pad' (the base) and 'Rocker' (closed on), depend on more than one driver: 'Crank' and 'Pad' (it follows nothing and its joint has travel",
            "clear the loop (brokkr_kitbash.follow on 'A_Rod' with record null)")
    refused("clear after the loop is stated: the four-bar's rocker, no longer a follower, is a second driver of the ram that closes on it", "brokkr_kitbash.follow",
            {"object_name": "Coupler", "record": "null"},
            "the two ends of the loop 'A_Rod' closes, 'Pad' (the base) and 'Rocker' (closed on), depend on more than one driver: 'Crank' and 'Rocker' (it follows nothing and its joint has travel")

    # --- a torque link: a slide drives two arms ---------------------------------------------------------------------------------
    t_barrel, t_rod = place("T_Barrel", "ram_barrel", "", far @ turn), place("T_Rod", "ram_rod")
    t_upper, t_lower, t_lug = place("T_Upper", "strut", W + "length=0.5"), place("T_Lower", "strut", W + "length=0.5"), place("T_Lug", "strut", W + "length=0.3")
    attach("T_Rod", "piston", "T_Barrel", "bore", 0.0)
    send("brokkr_kitbash.joint", object_name="T_Rod", record='{"limits": [0, 0.3], "mechanism": "oleo", "compliance": {"hertz": 3, "damping_ratio": 0.6}}')
    send("brokkr_kitbash.slide", object_name="T_Rod", slide=0.05)
    attach("T_Lug", "end_a", "T_Rod", "rod_end_back", 90.0)
    link = [(socket(t_barrel, "base_back"), socket(t_upper, "end_a"), "revolute"), (socket(t_upper, "end_b"), socket(t_lower, "end_a"), "revolute")]

    def lug_pin(slide):
        return (world(t_barrel) @ core.mate(socket(t_barrel, "bore"), socket(t_rod, "piston"), 0.0, slide) @ core.mate(socket(t_rod, "rod_end_back"), socket(t_lug, "end_a"), 90.0)
                @ socket(t_lug, "end_b")["matrix"])

    def solve_link(slide, values):
        return core.close_loop(world(t_barrel), link, socket(t_lower, "end_b"), lug_pin(slide), values)

    arms = None
    for guess in ((40.0, 100.0), (-40.0, -100.0), (140.0, 100.0), (-140.0, -100.0), (90.0, 90.0), (-90.0, -90.0), (10.0, 150.0), (-10.0, -150.0)):
        try:
            arms, _ = solve_link(0.05, guess)
            break
        except core.KitError:
            continue
    check("the torque link's rest pose is found: two arms from the barrel's pin to the lug on the rod", arms is not None, "no guess closed the loop")
    arms = tuple(core._wrapped(v) for v in arms)
    attach("T_Upper", "end_a", "T_Barrel", "base_back", arms[0])
    attach("T_Lower", "end_a", "T_Upper", "end_b", arms[1])
    send("brokkr_kitbash.close", object_name="T_Lower", socket="end_b", other_name="T_Lug", other_socket="end_b")
    refused("a loop that closes on a part hung from the driver by a free pin: the lug's roll is a second input (the probe of finding torque-link-lug-is-a-free-dof)", "brokkr_kitbash.follow",
            {"object_name": "T_Lower", "record": '{"driver": "T_Rod", "kind": "loop"}'},
            "'T_Barrel' (the base) and 'T_Lug' (closed on), depend on more than one driver: 'T_Rod' and 'T_Lug' (it follows nothing and its joint has travel, so it is posed by hand)")
    receipt, report = send("brokkr_kitbash.joint", object_name="T_Lug", record='{"limits": [90, 90], "mechanism": "lug"}')
    check("limits of one value hold the lug on the rod: a pin with no travel", receipt["status"] == "accepted" and report["connection"]["limits"] == [90.0, 90.0], receipt["message"])
    receipt, report = send("brokkr_kitbash.follow", object_name="T_Lower", record='{"driver": "T_Rod", "kind": "loop"}')
    check("the arms follow the rod's slide as a loop: its base is the barrel, above the driver, and it closes on a part that hangs from the driver",
          receipt["status"] == "accepted" and [f["part"] for f in report["followers"]] == ["T_Upper", "T_Lower"], [receipt["message"], report and report.get("followers")])
    for slide in (0.15, 0.0, 0.11):
        was = t_rod["kit_slide"]
        receipt, report = send("brokkr_kitbash.slide", object_name="T_Rod", slide=slide)
        arms = stepped(solve_link, arms, was, slide, 0.02)
        check(f"sliding the rod to {slide:g} folds the arms: the closure holds in the scene and the rolls are this file's own stepped solve",
              receipt["status"] == "accepted" and reading("closed", apart(t_lower, "end_b", t_lug, "end_b")) < CLOSED
              and max(reading("solved", turned(t_upper["kit_roll"], arms[0])), reading("solved", turned(t_lower["kit_roll"], arms[1]))) < SOLVED
              and report["closures"][0]["holds"] is True, [receipt["message"], R["readings"], t_upper["kit_roll"], t_lower["kit_roll"], arms])
    refused("a slide outside the driver's limits", "brokkr_kitbash.slide", {"object_name": "T_Rod", "slide": 0.4}, "its slide 0.4 is outside the joint's limits 0 to 0.3")
    refused("a roll of the held lug: no pose opens the torque link", "brokkr_kitbash.roll", {"object_name": "T_Lug", "roll": 100.0}, "'T_Lug' on 'T_Rod': its roll 100 is outside the joint's limits 90 to 90")
    for label, limits in (("widened", "[80, 100]"), ("cleared", "null")):
        refused(f"limits {label} after the loop is stated: the lug, given travel, is a second driver of the torque link", "brokkr_kitbash.joint",
                {"object_name": "T_Lug", "record": '{"limits": %s}' % limits},
                "the two ends of the loop 'T_Lower' closes, 'T_Barrel' (the base) and 'T_Lug' (closed on), depend on more than one driver: 'T_Rod' and 'T_Lug' (it follows nothing and its joint has travel")
    t_lug["kit_min"], t_lug["kit_max"] = 80.0, 100.0  # by hand, past every action: the next write of any pose reads the rule
    refused("a pose of the driver after the lug's limits were widened by hand: the writer reads the rule before it writes", "brokkr_kitbash.slide", {"object_name": "T_Rod", "slide": 0.1},
            "depend on more than one driver: 'T_Rod' and 'T_Lug' (it follows nothing and its joint has travel")
    refused("and a pose of the lug itself", "brokkr_kitbash.roll", {"object_name": "T_Lug", "roll": 95.0}, "depend on more than one driver: 'T_Rod' and 'T_Lug'")
    # a second driver no write made is told by every read of the loop, while its closure still stands closed (finding two-driver-loop-reported-nowhere):
    # each follower's follows row reads holds false and names both drivers, and the joints report of a tree the loop is in lists the loop by its closing part
    told = "the loop 'T_Lower' closes has more than one driver: 'T_Rod' and 'T_Lug' (it follows nothing and its joint has travel, so it is posed by hand)"
    rows = {name: send("brokkr_kitbash.report", object_name=name)[1]["parts"][0] for name in ("T_Upper", "T_Lower")}
    check("a loop given a second driver by hand reads follows.holds false on both followers, naming both drivers, while its closure holds",
          all(row["connection"]["follows"]["holds"] is False and row["connection"]["follows"]["reason"].startswith(told) for row in rows.values())
          and rows["T_Lower"]["closure"]["holds"] is True, [{name: row["connection"] for name, row in rows.items()}, rows["T_Lower"]["closure"]])
    receipt, joints = send("brokkr_kitbash.joints", object_name="T_Barrel")
    receipt2, joints2 = send("brokkr_kitbash.joints", object_name="T_Lug")
    receipt3, joints3 = send("brokkr_kitbash.joints", object_name="Ground")
    check("the joints report lists a loop with a second driver in manyDrivers, by its closing part and with both drivers: in a report of the whole mechanism, "
          "in one of the second driver's own sub-tree, and not in one of a tree the loop is no part of",
          all(r["status"] == "accepted" for r in (receipt, receipt2, receipt3)) and joints["manyDrivers"] == [{"loop": "T_Lower", "drivers": ["T_Rod", "T_Lug"]}] == joints2["manyDrivers"]
          and joints3["manyDrivers"] == [], [receipt["message"], joints and joints.get("manyDrivers"), joints2 and joints2.get("manyDrivers"), joints3 and joints3.get("manyDrivers")])
    # the rule judges the write, not the scene: with the torque link holding a second driver, a write is refused when it touches that loop (a part of it,
    # or one it hangs from) or would give another loop a second driver, and every other write is made (finding parent-hook-gates-on-scene-not-change)
    shape = lambda *names: {name: np.array([v.co[:] for v in bpy.data.objects[name].data.vertices]).tobytes() for name in names}  # noqa: E731
    was = shape("T_Lug", "T_Lower")
    refused("set_params of the part a two-driver loop closes on (finding set-params-writes-before-the-guard): the rule is read before the mesh is rebuilt",
            "brokkr_kitbash.set_params", {"object_name": "T_Lug", "params": "length=0.31"},
            "the two ends of the loop 'T_Lower' closes, 'T_Barrel' (the base) and 'T_Lug' (closed on), depend on more than one driver: 'T_Rod' and 'T_Lug' (it follows nothing and its joint has travel", "nothing changed")
    check("and nothing moved: the part's vertices read as before the refusal", shape("T_Lug", "T_Lower") == was)
    refused("setObjectParent of the root a two-driver loop hangs from: the write touches the loop", "setObjectParent", {"targetObjectName": "T_Barrel", "parentObjectName": "Loose"},
            "the two ends of the loop 'T_Lower' closes, 'T_Barrel' (the base) and 'T_Lug' (closed on), depend on more than one driver: 'T_Rod' and 'T_Lug'", "nothing changed")
    refused("setObjectParent that gives another loop a second driver, in a scene that already holds one: the four-bar's base under Idle", "setObjectParent",
            {"targetObjectName": "Base", "parentObjectName": "Idle"},
            "the two ends of the loop 'A_Rod' closes, 'Pad' (the base) and 'Rocker' (closed on), depend on more than one driver: 'Crank' and 'Idle' (it follows nothing and its joint has travel", "nothing changed")
    idle, tip_was = bpy.data.objects["Idle"], connection("Tip")
    length, was = json.loads(idle["kit_params"])["length"], shape("Idle")
    receipt, _ = send("brokkr_kitbash.set_params", object_name="Idle", params="length=0.6")
    grown = receipt["status"] == "accepted" and shape("Idle") != was and connection("Tip")["holds"] is True
    receipt2, _ = send("brokkr_kitbash.set_params", object_name="Idle", params=f"length={length!r}")
    check("set_params of a part no loop hangs from is written in a scene that holds a second driver, and set back",
          grown and receipt2["status"] == "accepted" and shape("Idle") == was and connection("Tip") == tip_was and tip_was["holds"] is True, [receipt["message"], receipt2["message"], tip_was, connection("Tip")])
    rolled = idle["kit_roll"]
    receipt, _ = send("brokkr_kitbash.roll", object_name="Idle", roll=rolled + 5.0)
    receipt2, _ = send("brokkr_kitbash.roll", object_name="Idle", roll=rolled)
    check("a pose of a joint no loop hangs from is written in a scene that holds a second driver", receipt["status"] == "accepted" and receipt2["status"] == "accepted", [receipt["message"], receipt2["message"]])
    plain, cam = bpy.data.objects.new("PlainEmpty", None), bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))  # Soul's probe P2a, P2b: neither is a kit part
    for made in (plain, cam):
        bpy.context.scene.collection.objects.link(made)
    asked = []
    for name, parent in (("Cam", "PlainEmpty"), ("PlainEmpty", "Ground"), ("PlainEmpty", "T_Lug"), ("Cam", "")):
        receipt, _ = send("setObjectParent", targetObjectName=name, parentObjectName=parent)
        asked.append((receipt["status"], bpy.data.objects[name].parent and bpy.data.objects[name].parent.name, str(receipt["message"])[:200]))
    check("setObjectParent of a camera under an empty, of the empty under a kit part and under a part of the two-driver loop itself, and clearing the camera's, "
          "are written in a scene that holds a second driver: nothing of a loop hangs from them",
          [row[:2] for row in asked] == [("accepted", "PlainEmpty"), ("accepted", "Ground"), ("accepted", "T_Lug"), ("accepted", None)], asked)
    receipt, _ = send("setObjectParent", targetObjectName="T_Barrel", parentObjectName="Cam")
    check("and the loop's root under that camera is refused: the camera is no kit part, the root is what the loop hangs from",
          receipt["status"] != "accepted" and "depend on more than one driver: 'T_Rod' and 'T_Lug'" in str(receipt["message"]) and t_barrel.parent is None, [receipt["status"], receipt["message"]])
    for made in (cam, plain):
        bpy.data.objects.remove(made)
    # a loop whose driver neither end hangs from, stated by hand on Loose and closing on Tip, whose two free pins are second drivers: a write of the
    # driver that poses nothing (its followers are not written) still touches the loop
    place("H_Upper", "strut", W), place("H_Lower", "strut", W)
    attach("H_Upper", "end_a", "Loose", "end_a", 30.0), attach("H_Lower", "end_a", "H_Upper", "end_b", 40.0)
    h_upper, h_lower = bpy.data.objects["H_Upper"], bpy.data.objects["H_Lower"]
    h_lower["kit_close_socket"], h_lower["kit_close_to"], h_lower["kit_close_to_socket"] = "end_b", bpy.data.objects["Tip"], "end_b"
    for made in (h_upper, h_lower):
        made["kit_follows"], made["kit_follows_driver"] = '{"kind": "loop"}', crank
    refused("set_params of the driver of a two-driver loop that neither end hangs from: the write touches the loop", "brokkr_kitbash.set_params",
            {"object_name": "Crank", "params": f"length={json.loads(crank['kit_params'])['length']!r}"},
            "the two ends of the loop 'H_Lower' closes, 'Loose' (the base) and 'Tip' (closed on), depend on more than one driver: 'Crank' and 'Idle' (it follows nothing and its joint has travel", "nothing changed")
    for made in (h_lower, h_upper):
        bpy.data.objects.remove(made)
    t_lug["kit_min"], t_lug["kit_max"] = 90.0, 90.0
    receipt, report = send("brokkr_kitbash.slide", object_name="T_Rod", slide=0.11)
    check("with the lug held again the driver is posed", receipt["status"] == "accepted" and report["closures"][0]["holds"] is True, receipt["message"])
    receipt, report = send("brokkr_kitbash.report", object_name="T_Lower")
    receipt2, joints = send("brokkr_kitbash.joints", object_name="T_Barrel")
    check("and with one driver again the follower's follows row holds and the joints report lists no loop",
          receipt["status"] == "accepted" and receipt2["status"] == "accepted" and report["parts"][0]["connection"]["follows"] == {"driver": "T_Rod", "kind": "loop", "k": None, "offset": None, "holds": True, "reason": None}
          and joints["manyDrivers"] == [], [receipt["message"], report and report["parts"][0]["connection"], joints and joints.get("manyDrivers")])
    receipt, joints = send("brokkr_kitbash.joints", object_name="T_Barrel")
    check("the torque link has one degree of freedom: the rod's slide is its one row with travel that nothing drives, the lug is its one held row, the arms are driven, and no row is unlimited",
          receipt["status"] == "accepted" and [(row["id"], row["kind"], row["driven"] and row["driven"]["by"], row["min"], row["max"], row["held"]) for row in joints["joints"]] == [
              ("T_Rod", "prismatic", None, -0.11, 0.19, False), ("T_Lug", "revolute", None, 0.0, 0.0, True), ("T_Upper", "revolute", "T_Rod", None, None, False), ("T_Lower", "revolute", "T_Rod", None, None, False)]
          and joints["unlimited"] == [] and reading("closed", apart(t_lower, "end_b", t_lug, "end_b")) < CLOSED, [receipt["message"], joints])
    place("T_Mount", "strut", W, far @ far @ far @ far @ turn)
    hinged = attach("T_Barrel", "base", "T_Mount", "end_a", 25.0)
    receipt, report = send("brokkr_kitbash.follow", object_name="T_Lower", record="null")
    cleared = receipt["status"] == "accepted" and report["cleared"] == ["T_Upper", "T_Lower"]
    receipt, report = send("brokkr_kitbash.follow", object_name="T_Lower", record='{"driver": "T_Rod", "kind": "loop"}')
    check("a joint both ends of a loop hang from is not one the loop depends on: the barrel hung on a free hinge, the arms follow the rod again",
          hinged and cleared and receipt["status"] == "accepted" and [f["part"] for f in report["followers"]] == ["T_Upper", "T_Lower"]
          and reading("closed", apart(t_lower, "end_b", t_lug, "end_b")) < CLOSED, [hinged, cleared, receipt["message"]])

    refused("detach after the loop is stated: the lug cut from the rod no longer hangs from the barrel, so the barrel's free hinge is a second driver", "brokkr_kitbash.detach",
            {"object_name": "T_Lug"},
            "the two ends of the loop 'T_Lower' closes, 'T_Barrel' (the base) and 'T_Lug' (closed on), depend on more than one driver: 'T_Rod' and 'T_Barrel' (it follows nothing and its joint has travel")

    refused("setObjectParent clearing the lug's parent (finding bridge-reparent-bypasses-the-guard): Brokkr's own row asks the same rule before it writes a parent", "setObjectParent",
            {"targetObjectName": "T_Lug", "parentObjectName": ""},
            "the two ends of the loop 'T_Lower' closes, 'T_Barrel' (the base) and 'T_Lug' (closed on), depend on more than one driver: 'T_Rod' and 'T_Barrel' (it follows nothing and its joint has travel", "nothing changed")
    refused("setObjectParent of a root onto a part on a free pin: with the four-bar's base under Idle, the rocker the ram closes on depends on Idle's roll", "setObjectParent",
            {"targetObjectName": "Base", "parentObjectName": "Idle"},
            "the two ends of the loop 'A_Rod' closes, 'Pad' (the base) and 'Rocker' (closed on), depend on more than one driver: 'Crank' and 'Idle' (it follows nothing and its joint has travel", "nothing changed")
    receipt, _ = send("setObjectParent", targetObjectName="Loose", parentObjectName="Idle")
    under = bpy.data.objects["Loose"].parent
    receipt2, _ = send("setObjectParent", targetObjectName="Loose", parentObjectName="")
    check("setObjectParent of a part no loop depends on is written as before, and cleared again", receipt["status"] == "accepted" and under == bpy.data.objects["Idle"]
          and receipt2["status"] == "accepted" and bpy.data.objects["Loose"].parent is None, [receipt["message"], receipt2["message"]])

    # --- joints, version 2 ----------------------------------------------------------------------------------------------------------
    receipt, joints = send("brokkr_kitbash.joints", object_name="Ground")
    table = {row["id"]: row for row in (joints or {}).get("joints", [])}
    check("joints is version 2: a driven row names what drives it (F6), and unlimited lists the rows that are not driven and state no limits",
          receipt["status"] == "accepted" and joints["version"] == 2 and [row["id"] for row in joints["joints"]] == ["Crank", "Cap", "Idle", "Tip", "Pinion", "X_Barrel", "X_Rod"]
          and table["Crank"]["driven"] is None and table["Cap"]["driven"] == {"by": "Crank", "kind": "ratio", "k": 0.5, "offset": 0.0}
          and table["X_Rod"]["driven"] == {"by": "Crank", "kind": "ratio", "k": 0.001, "offset": 0.02} and table["X_Rod"]["kind"] == "prismatic"
          and joints["unlimited"] == ["Idle", "Tip", "Pinion", "X_Barrel"] and joints["next"] is None and "jointsOmitted" not in joints, [receipt["message"], joints])
    receipt, joints = send("brokkr_kitbash.joints", object_name="Base")
    check("a loop's two followers are driven rows, kind loop", receipt["status"] == "accepted" and [(row["id"], row["driven"]) for row in joints["joints"]] == [
        ("Rocker", {"by": "Crank", "kind": "loop", "k": None, "offset": None}), ("Coupler", {"by": "Crank", "kind": "loop", "k": None, "offset": None})] and joints["unlimited"] == [], joints)
    receipt, joints = send("brokkr_kitbash.joints", object_name="T_Rod")
    check("a root that states a DOF connection has its own row first, parent null", receipt["status"] == "accepted"
          and [(row["id"], row["parent"], row["kind"]) for row in joints["joints"]] == [("T_Rod", None, "prismatic"), ("T_Lug", "T_Rod", "revolute")]
          and joints["joints"][0]["compliance"] == {"damping_ratio": 0.6, "hertz": 3.0} and joints["rigid"] == 0, joints)
    receipt, joints = send("brokkr_kitbash.joints", object_name="Ground", after="Idle")
    check("after carries the rows after an id (F12)", receipt["status"] == "accepted" and [row["id"] for row in joints["joints"]] == ["Tip", "Pinion", "X_Barrel", "X_Rod"]
          and joints["joints"][0]["parent"] == "Idle" and joints["unlimited"] == ["Tip", "Pinion", "X_Barrel"], joints)
    refused("after an id that is no row's", "brokkr_kitbash.joints", {"object_name": "Ground", "after": "Base"}, "after 'Base' is not the id of a joint under 'Ground'")
    long = [f"Actuator_joint_name_that_is_long_but_legal_in_blender_{index:04d}_x" for index in range(265)]  # 62 characters, of the 63 Blender takes
    place(long[0], "strut", W + "length=0.3", far @ far @ turn)
    place(long[1], "strut", W + "length=0.3")
    attach(long[1], "end_a", long[0], "end_a", 7.0)
    for chain, on in enumerate(("end_a", "end_a_back", "end_b", "end_b_back")):  # four chains of 66 on the root's four pins: 264 joints, none limited
        for index in range(max(2, chain * 66 + 1), chain * 66 + 67):  # copies of the one attached by the actions, each stating its own connection: the report reads what is stated
            copy = bpy.data.objects[long[1]].copy()
            copy.name, copy.parent = long[index], bpy.data.objects[long[0] if index == chain * 66 + 1 else long[index - 1]]
            copy["kit_parent_socket"] = on if index == chain * 66 + 1 else "end_b"
            bpy.context.scene.collection.objects.link(copy)
    pages, after = [], ""
    for _ in range(2):  # the first two reports; each costs a pass over the 264 parts
        receipt, page = send("brokkr_kitbash.joints", object_name=long[0], after=after)
        pages.append((receipt["status"], len(receipt.get("hostResult") or ""), page or {}))
        after = (page or {}).get("next") or ""
    carried = [[row["id"] for row in page.get("joints", [])] for _, _, page in pages]
    R["readings"]["rows in the first receipt"], R["readings"]["longest receipt"] = len(carried[0]), max(size for _, size, _ in pages)
    check("a tree of 264 unlimited joints with long names, whose ids alone are over a receipt, is many reports and none over a receipt: each carries rows, the ids of its own "
          "rows as unlimited, a count of what it omits and the last id it carries as next, and after it the next carries on",
          all(status == "accepted" and size <= 16000 and page.get("joints") and page["unlimited"] == ids and page["next"] == ids[-1] for (status, size, page), ids in zip(pages, carried))
          and sum(len(json.dumps(name)) + 1 for name in long[1:]) > 16000 and [name for ids in carried for name in ids] == long[1:len(carried[0]) + len(carried[1]) + 1]
          and [page["jointsOmitted"] for _, _, page in pages] == [264 - len(carried[0]), 264 - len(carried[0]) - len(carried[1])],
          [[(status, size, len(ids), page.get("jointsOmitted"), page.get("next")) for (status, size, page), ids in zip(pages, carried)]])

    # --- the joint-records Lows -------------------------------------------------------------------------------------------------
    send("brokkr_kitbash.joint", object_name="Idle", record='{"limits": [0, 30]}')
    idle = bpy.data.objects["Idle"]
    idle["kit_roll"] = 50.0  # by hand: no action writes a roll outside its limits
    refused("set_params of a part whose roll was written by hand outside its limits (F9): the mesh is not rebuilt", "brokkr_kitbash.set_params", {"object_name": "Idle", "params": "length=0.6"},
            "'Idle' on 'Ground': its roll 50 is outside the joint's limits 0 to 30")
    refused("and of its parent", "brokkr_kitbash.set_params", {"object_name": "Ground", "params": "length=0.9"}, "'Idle' on 'Ground': its roll 50 is outside the joint's limits 0 to 30")
    idle["kit_roll"], idle["kit_slide"] = 15.0, 0.1
    refused("set_params of a part with a slide written by hand on a revolute connection", "brokkr_kitbash.set_params", {"object_name": "Idle", "params": "length=0.6"},
            "socket type 'pivot' is revolute: only a prismatic connection slides")
    del idle["kit_slide"]
    idle["kit_compliance"] = '{"damping_ratio": 0.7, "hertz": 4.0}'  # by hand: a compliance is a prismatic joint's
    receipt, joints = send("brokkr_kitbash.joints", object_name="Idle")
    row = connection("Idle")
    check("a compliance written by hand on a revolute joint reads null in the report and the joints report (F10), and the limits beside it still read",
          receipt["status"] == "accepted" and row["compliance"] is None and row["limits"] == [0.0, 30.0] and joints["joints"][0]["id"] == "Idle" and joints["joints"][0]["compliance"] is None, [row, joints])
    receipt, report = send("brokkr_kitbash.set_params", object_name="Idle", params="length=0.6")
    check("set_params seats through the one writer: the part is rebuilt, its child seated on the moved socket, and the hand-written compliance is gone",
          receipt["status"] == "accepted" and "kit_compliance" not in idle and connection("Tip")["holds"] and reading("closed", apart(bpy.data.objects["Tip"], "end_a", idle, "end_b")) < CLOSED,
          [receipt["message"], sorted(idle.keys())])

    # --- detach ---------------------------------------------------------------------------------------------------------------------
    receipt, report = send("brokkr_kitbash.detach", object_name="T_Lower")
    upper_row = connection("T_Upper")
    check("detaching a loop's closing follower clears its partner's statement too", receipt["status"] == "accepted" and upper_row["follows"] is None
          and not [k for o in (t_upper, t_lower) for k in o.keys() if k.startswith("kit_follows")], [receipt["message"], upper_row, sorted(t_upper.keys())])
    receipt, report = send("brokkr_kitbash.roll", object_name="T_Upper", roll=12.0)
    check("and the partner is posed by hand again", receipt["status"] == "accepted", receipt["message"])
    receipt, report = send("brokkr_kitbash.detach", object_name="Crank")
    cap_row, coupler_row = connection("Cap"), connection("Coupler")
    check("detaching a driver leaves its followers' statements, which report that the driver states no DOF connection",
          receipt["status"] == "accepted" and cap_row["follows"] == {"driver": "Crank", "kind": "ratio", "k": 0.5, "offset": 0.0, "holds": False, "reason": "the driver states no DOF connection"}
          and coupler_row["follows"]["holds"] is False and coupler_row["follows"]["reason"] == "the driver states no DOF connection", [receipt["message"], cap_row, coupler_row])
    bpy.data.objects.remove(crank)
    coupler_row = connection("Coupler")
    check("and once the driver is deleted, that it is gone", coupler_row["follows"]["driver"] is None and coupler_row["follows"]["reason"] == "the driver is gone: deleted, or in no collection", coupler_row)
    constrained = [o.name for o in bpy.data.objects if o.constraints or (o.animation_data and o.animation_data.drivers)]
    check("no Blender driver or constraint was made", constrained == [], constrained)
except Exception:  # noqa: BLE001  whatever it was, it is a failed check with a name, printed and written, not a missing result file
    check(f"no uncaught error after: {R['checks'][-1]['name'] if R['checks'] else 'the start'}", False, traceback.format_exc().splitlines()[-8:])

R["ok"] = all(c["ok"] for c in R["checks"])
R["readings"] = {name: float(f"{value:.2g}") for name, value in sorted(R["readings"].items())}
for c in R["checks"]:
    print("CHECK", "ok  " if c["ok"] else "FAIL", c["name"], "" if c["ok"] else c["detail"], flush=True)
Path(OUT + ".result.json").write_text(json.dumps(R, indent=1, default=str), encoding="utf-8")
print("READINGS", R["readings"], flush=True)
sys.exit(0 if R["ok"] else 1)
