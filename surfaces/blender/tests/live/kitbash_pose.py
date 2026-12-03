"""Live proof, in a background Blender, of brokkr_kitbash posing through run_intent: roll turns an attached part
where it hangs, aim and reach solve the roll (core.aim_roll, core.reach_roll), each reports the closures it opened,
and each refusal changes nothing. Not part of the unittest run: it needs Blender.

  blender --background --factory-startup --python-exit-code 1 --python surfaces/blender/tests/live/kitbash_pose.py -- <out>

Run it with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories (it refuses
without them). <out> is an absolute path; writes <out>.result.json and exits 1 when a check failed. The checks run inside one try: an uncaught error is a failed check that names
the check before it, the checks are printed and the result file written whatever happened, and the exit is 1 with or
without --python-exit-code.

The scene: a tank, a bracket on its lug, a strut pinned in the bracket, an actuator pinned on the strut's far end,
and a loose strut whose closure names the actuator's rod pin. Bounds follow lodur:ruling:deterministic-bound-margin:
each sits at the geometric mean of the shipped worst reading and the least claimed mutant's, both written beside
it; the result file carries the readings.
"""
import importlib.util
import json
import math
import os
import sys
import traceback
import tempfile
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
WORK = Path(tempfile.mkdtemp(prefix="brokkr-kitbash-pose-"))
target.configure_action_dirs("", str(WORK))
target.reload_host_actions()
R = {"blender": bpy.app.version_string, "checks": [], "hostErrors": target.host_actions()[1], "readings": {}}
COUNT = [0]
kit = core.load_kit("mechanical")
# Each mutant's reading below is its least over the cases here that it changes; the shipped reading is the worst.
# Metres (or a difference of unit vectors) between where a posed part's socket is and where its mate puts it, read
# from the two world matrices. Shipped worst 1.1e-06 (float32 matrices); least claimed mutant 0.25 (R9,
# write_connection seats with the two sockets swapped); separation 2.3e5.
SEATED = 5.2e-4
# Degrees between the roll read from the two world frames and the roll stated. Shipped worst 8.4e-06; least claimed
# mutant 15 (R3, roll writes kit_roll without seating, at the smallest turn here); separation 1.8e6.
ROLL = 1.1e-2
# Metres the actuator's pin moves when the strut it hangs from is rolled. Shipped least 0.55 (the 45 degree turn);
# least claimed mutant reads at most 5e-08 (R3: nothing moves); separation 1.1e7.
TURNED = 1.7e-4
# The dot aim reports against the dot read from the scene, and how far a roll on the 1-degree grid passes the dot
# read. Shipped worst 3.3e-07; least claimed mutant 0.0014 (R6, a left-handed roll_terms, at the aim nearest its
# mirror); R1 (atan2(A, B)) reads 0.81 and R8 (the dot without its hypot) 0.86; separation 4.2e3.
AIMED = 2.1e-5
# Metres between the socket reach moved and the plane asked for, read from the scene. Shipped worst 2.1e-07; least
# claimed mutant 0.42 (R6); separation 2.0e6.
REACHED = 3.0e-4
# Degrees the other root stands farther from the roll the part had than the root reach took. A rule, the sign: shipped
# least 74; R2 (the farther root) reads -74.
NEARER = 0.0
# Metres past the top of its circle a reach may ask (core.REACH_EDGE, a rule: HELD). A height typed back from a
# refusal's range overshoots by at most 3.2e-07 here and is taken; PAST is refused. The two sit sqrt(10) either side.
EDGE, PAST = 1e-5, 3.2e-5
# The largest difference between a joints row's axis or origin and the parent socket's z or origin read from the scene
# in the root's frame. Shipped worst 4.9e-07 (rows carry 6 decimals); least claimed mutant 3.1 (J11, the rows in the
# world's frame); separation 6.3e6.
JOINT_FRAME = 1.2e-3
# The joint-record readings below use the bounds above: "slid", metres between the rod's piston and the point its slide
# states along the bore's z, against SEATED (shipped 1.4e-07; least claimed mutant J1, the slide applied after FLIP, reads 0.6);
# "limit roll", degrees between a roll solved inside limits and the one expected, against ROLL (shipped
# 2e-05; its mutants J2, J3 and J4 die in test_kitbash's JointRecordTests, where their readings are).


def check(name, ok, detail=None):
    try:
        json.dumps(detail, default=str)
    except TypeError:  # a detail keyed by tuples: the result file takes it as text, so a failed check is written and not a crash
        detail = repr(detail)
    R["checks"].append({"name": name, "ok": bool(ok), "detail": None if ok else detail})  # what was seen, when it was not what was promised


def reading(name, value):
    R["readings"][name] = max(R["readings"].get(name, 0.0), float(value))
    return float(value)


def least(name, value):
    R["readings"][name] = min(R["readings"].get(name, math.inf), float(value))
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
    print("SEND", action, receipt["status"], str(receipt["message"])[:300], flush=True)
    return receipt, result


def place(name, part, params="", location=None, rotation=None):
    send("brokkr_kitbash.place_part", part=part, object_name=name, params=params)
    if location is not None:
        send("setObjectTransform", targetObjectName=name, location=location, rotationEuler=rotation or [0.0, 0.0, 0.0])
    return bpy.data.objects[name]


def socket(obj, name):
    built = core.build(core.part(kit, obj["kit_part"]), json.loads(obj["kit_params"]))
    return next(s for s in built.sockets if s["name"] == name)


def frame(obj, name):
    """A socket's world frame, from the object's matrix_world and core's build of its stored params."""
    return np.array(obj.matrix_world, dtype=np.float64) @ socket(obj, name)["matrix"]


def seated(child, name, parent, parent_socket, roll=None):
    """How far a child's socket is from seated on its parent's: origins apart, or normals not opposed. With a roll,
    also records the degrees between it and the roll read from the two frames."""
    a, b = frame(parent, parent_socket), frame(child, name)
    if roll is not None:
        read = math.degrees(math.atan2(np.cross(a[:3, 1], b[:3, 1]) @ a[:3, 2], a[:3, 1] @ b[:3, 1]))
        reading("roll", abs((read - roll + 180.0) % 360.0 - 180.0))
    return max(float(np.abs(a[:3, 3] - b[:3, 3]).max()), float(np.abs(a[:3, 2] + b[:3, 2]).max()))


def connection(name):
    receipt, report = send("brokkr_kitbash.report", object_name=name)
    return report["parts"][0]["connection"] if report else {"error": receipt["message"]}


def holds(found, parent, name, parent_socket, roll):
    """A connection row that states this connection and holds."""
    found = found or {}
    return found == {**found, "parent": parent, "socket": name, "parentSocket": parent_socket, "roll": roll, "holds": True} and found.get("residual", 1.0) <= 1e-5


def stated(obj):
    return obj.parent and obj.parent.name, {k: obj[k] for k in sorted(obj.keys()) if k.startswith("kit_") and k != "kit_roll"}, np.array(obj.matrix_parent_inverse).tolist()


def scene_state():
    return {o.name: (o.parent and o.parent.name, np.round(np.array(o.matrix_basis), 6).tolist(), np.round(np.array(o.matrix_parent_inverse), 6).tolist(),
                     {k: repr(o[k]) for k in sorted(o.keys()) if k.startswith("kit_")}) for o in bpy.data.objects}


def refused(label, action, fields, expected):
    state = scene_state()
    receipt, _ = send(action, **fields)
    check(f"refused, scene unchanged: {label}", receipt["status"] != "accepted" and expected in str(receipt["message"]) and scene_state() == state,
          [receipt["status"], receipt["message"]])


try:
    rows = [row["name"] for row in target.host_actions()[0] if row["name"].startswith("brokkr_kitbash.")]
    check("roll, aim and reach load as host actions after detach, with no errors", not R["hostErrors"] and "brokkr_kitbash.detach" in rows
          and rows[rows.index("brokkr_kitbash.detach") + 1:][:3] == ["brokkr_kitbash.roll", "brokkr_kitbash.aim", "brokkr_kitbash.reach"], [R["hostErrors"], rows])

    # --- the scene ----------------------------------------------------------------------------------------------------------
    tank = place("Tank", "tank", "radius=0.3; length=1.2", location=[1.0, 2.0, 3.0], rotation=[0.3, -0.2, 0.5])   # lug size 0.09
    mount = place("Mount", "bracket")                                                                             # pin 0.054, plate 0.09
    strut, ram = place("Strut", "strut", "width=0.09"), place("Ram", "actuator")
    spare, orphan = place("Spare", "strut", "width=0.09", location=[0.0, 6.0, 0.0]), place("Orphan", "bracket")
    send("createObject", objectType="MESH", name="Plain", location=[0.0, 12.0, 0.0], size=0.3)
    send("brokkr_kitbash.attach", object_name="Mount", socket="mount", parent_name="Tank", parent_socket="lug_b")
    send("brokkr_kitbash.attach", object_name="Orphan", socket="mount", parent_name="Tank", parent_socket="lug_a")
    send("brokkr_kitbash.attach", object_name="Strut", socket="end_a", parent_name="Mount", parent_socket="pivot", roll=20.0)
    receipt, report = send("brokkr_kitbash.attach", object_name="Ram", socket="base", parent_name="Strut", parent_socket="end_b", roll=-35.0)
    check("the chain stands: tank, bracket, strut, actuator", receipt["status"] == "accepted" and holds(connection("Strut"), "Mount", "end_a", "pivot", 20.0)
          and holds(report["connection"], "Strut", "base", "end_b", -35.0), [receipt["message"], connection("Strut")])


    def meeting(name, other, other_socket, roll):
        """Place a loose strut so its end_a meets a socket of another part, and close it there."""
        loose = place(name, "strut", "width=0.09")
        meet = Matrix((np.array(other.matrix_world) @ core.mate(socket(other, other_socket), socket(loose, "end_a"), roll)).tolist())
        send("setObjectTransform", targetObjectName=name, location=list(meet.translation), rotationEuler=list(meet.to_euler("XYZ")))
        return send("brokkr_kitbash.close", object_name=name, socket="end_a", other_name=other.name, other_socket=other_socket)


    anchor = place("Aa_Anchor", "strut", "width=0.09", location=[0.0, -20.0, 0.0])
    receipt, report = meeting("Brace", ram, "rod_end", 50.0)
    check("a brace closes on the actuator's rod pin", receipt["status"] == "accepted" and report and report["closure"]["holds"] is True, [receipt["message"], report and report["closure"]])
    receipt, report = meeting("Aa_Loose", anchor, "end_b", 40.0)
    check("and a second closure, named to sort first, holds far from it", receipt["status"] == "accepted" and report and report["closure"]["holds"] is True, [receipt["message"], report and report["closure"]])
    brace = bpy.data.objects["Brace"]
    closing = {k: brace[k] for k in brace.keys() if k.startswith("kit_close")}

    # --- roll: in place -----------------------------------------------------------------------------------------------------
    for turn in (65.0, -160.0, 35.0):  # from the 20 it was attached at
        was, pin, before = stated(strut), frame(ram, "base")[:3, 3].copy(), (stated(ram), ram["kit_roll"], np.array(ram.matrix_basis).tolist())
        sent = COUNT[0]
        receipt, report = send("brokkr_kitbash.roll", object_name="Strut", roll=turn)
        gap, off = reading("seated", seated(strut, "end_a", mount, "pivot", turn)), R["readings"]["roll"]
        check(f"roll {turn:g} turns the strut where it hangs: one intent, its parent, sockets and parent inverse as they were, its roll stated and seated",
              receipt["status"] == "accepted" and COUNT[0] == sent + 1 and stated(strut) == was and strut["kit_roll"] == turn and gap < SEATED and off < ROLL
              and report and report["object"] == "Strut" and holds(report["connection"], "Mount", "end_a", "pivot", turn) and holds(connection("Strut"), "Mount", "end_a", "pivot", turn),
              [receipt["message"], report and report["connection"], gap, off])
        moved, gap = least("turned", float(np.linalg.norm(frame(ram, "base")[:3, 3] - pin))), reading("seated", seated(ram, "base", strut, "end_b", -35.0))
        check(f"and the actuator follows through its own connection, which nothing rewrote (roll {turn:g})",
              (stated(ram), ram["kit_roll"], np.array(ram.matrix_basis).tolist()) == before and moved > TURNED and gap < SEATED and R["readings"]["roll"] < ROLL
              and holds(connection("Ram"), "Strut", "base", "end_b", -35.0), [moved, gap, connection("Ram"), R["readings"]])

    # --- roll: the closures it opens ----------------------------------------------------------------------------------------
    check("the rolls above opened the brace's closure and reported it before the one that holds, whatever its name", (report or {}).get("closures") == [
        {"part": "Brace", "to": "Ram", "holds": False}, {"part": "Aa_Loose", "to": "Aa_Anchor", "holds": True}] and report["closure"] is None, report and report.get("closures"))
    receipt, report = send("brokkr_kitbash.roll", object_name="Strut", roll=20.0)
    check("rolled back to where the brace met it, the closure holds again: read from where the parts stand", receipt["status"] == "accepted" and (report or {}).get("closures") == [
        {"part": "Aa_Loose", "to": "Aa_Anchor", "holds": True}, {"part": "Brace", "to": "Ram", "holds": True}], report and report.get("closures"))
    send("setObjectTransform", targetObjectName="Aa_Loose", location=[0.0, -25.0, 0.0], rotationEuler=[0.0, 0.0, 0.0])
    receipt, report = send("brokkr_kitbash.roll", object_name="Ram", roll=-35.0)
    check("a roll lists the closures its own part is an end of first, before a broken one elsewhere", receipt["status"] == "accepted" and (report or {}).get("closures") == [
        {"part": "Brace", "to": "Ram", "holds": True}, {"part": "Aa_Loose", "to": "Aa_Anchor", "holds": False}], report and report.get("closures"))
    receipt, report = send("brokkr_kitbash.roll", object_name="Ram", roll=-36.0)
    check("and a roll of the part a closure names opens it; no roll seats or rewrites a closure", receipt["status"] == "accepted" and (report or {}).get("closures") == [
        {"part": "Brace", "to": "Ram", "holds": False}, {"part": "Aa_Loose", "to": "Aa_Anchor", "holds": False}]
          and {k: brace[k] for k in brace.keys() if k.startswith("kit_close")} == closing and brace.parent is None, [report and report.get("closures"), dict(brace.items())])

    # --- aim ----------------------------------------------------------------------------------------------------------------
    for axis, direction in (("+z", (1.0, 0.0, 0.0)), ("-x", (0.0, -3.0, 4.0)), ("+z", (0.2, 0.1, -2.0))):
        world, unit = np.array(mount.matrix_world, dtype=np.float64), np.array(direction) / np.linalg.norm(direction)
        receipt, report = send("brokkr_kitbash.aim", object_name="Strut", axis=axis, direction_x=direction[0], direction_y=direction[1], direction_z=direction[2])
        aimed = (report or {}).get("aimed") or {"roll": 1e9, "dot": 1e9}
        read = float(np.array(strut.matrix_world, dtype=np.float64)[:3, :3] @ np.array(core.AXES[axis]) @ unit)
        grid = max(float((world @ core.mate(socket(mount, "pivot"), socket(strut, "end_a"), float(r)))[:3, :3] @ np.array(core.AXES[axis]) @ unit) for r in range(-180, 180))
        apart, short = reading("aimed", abs(aimed["dot"] - read)), reading("aimed short", max(grid - read, 0.0))
        check(f"aim points the strut's {axis} at {direction} as far as its pin lets it: the dot it reports is the dot the scene reads, and no roll on a 1-degree grid passes it",
              receipt["status"] == "accepted" and apart < AIMED and short < AIMED and 0.2 < aimed["dot"] < 0.999, [receipt["message"], aimed, read, grid])
        gap, off = reading("seated", seated(strut, "end_a", mount, "pivot", aimed["roll"])), R["readings"]["roll"]
        check(f"and it is stated and seated as roll's: the connection holds at the aimed roll, the actuator with it, closures reported ({axis})",
              aimed["roll"] == round(strut["kit_roll"], 6) and -180.0 < aimed["roll"] <= 180.0 and holds(report and report["connection"], "Mount", "end_a", "pivot", aimed["roll"])
              and gap < SEATED and off < ROLL and holds(connection("Ram"), "Strut", "base", "end_b", -36.0) and len((report or {}).get("closures", [])) == 2,
              [dict(strut.items()), report and report["connection"], report and report.get("closures"), gap, off])

    # --- reach --------------------------------------------------------------------------------------------------------------
    for direction, part, offset in (((0.0, 0.0, 1.0), 0.5, 40.0), ((0.0, 0.0, 1.0), 0.5, -40.0), ((1.0, 2.0, -0.5), -0.8, 100.0)):
        world, unit = np.array(mount.matrix_world, dtype=np.float64), np.array(direction) / np.linalg.norm(direction)
        A, B, C = core.roll_terms(world, socket(mount, "pivot"), socket(strut, "end_a"), socket(strut, "end_b")["matrix"][:3, 3], 1.0, unit)
        current = float(round(math.degrees(math.atan2(B, A)) + offset))  # the two rolls that reach stand either side of the middle: start nearer one
        send("brokkr_kitbash.roll", object_name="Strut", roll=current)
        height = round(C + part * math.hypot(A, B), 3)
        fields = {"direction_x": direction[0], "direction_y": direction[1], "direction_z": direction[2]} if direction != (0.0, 0.0, 1.0) else {}  # world z is the default
        receipt, report = send("brokkr_kitbash.reach", object_name="Strut", socket="end_b", height=height, **fields)
        reached = (report or {}).get("reached") or {"roll": 1e9, "residual": 1e9}
        apart = lambda roll: abs((roll - current + 180.0) % 360.0 - 180.0)  # noqa: E731
        off_plane = reading("reached", abs(float(frame(strut, "end_b")[:3, 3] @ unit) - height))
        farther = least("reach other root", apart(2.0 * math.degrees(math.atan2(B, A)) - reached["roll"]) - apart(reached["roll"]))  # the other root mirrors it about the middle
        check(f"reach brings the strut's end_b to {height} m along {direction} from roll {current:g}, by the nearer of the two rolls that do",
              receipt["status"] == "accepted" and off_plane < REACHED and reached["residual"] < REACHED and farther > NEARER,
              [receipt["message"], reached, off_plane, farther])
        gap, off = reading("seated", seated(strut, "end_a", mount, "pivot", reached["roll"])), R["readings"]["roll"]
        check(f"and it is stated and seated as roll's ({direction}, from {current:g})", reached["roll"] == round(strut["kit_roll"], 6) and -180.0 < reached["roll"] <= 180.0
              and holds(report and report["connection"], "Mount", "end_a", "pivot", reached["roll"]) and gap < SEATED and off < ROLL
              and holds(connection("Ram"), "Strut", "base", "end_b", -36.0) and len((report or {}).get("closures", [])) == 2,
              [dict(strut.items()), report and report["connection"], gap, off])

    # --- refusals -----------------------------------------------------------------------------------------------------------
    send("setObjectParent", targetObjectName="Orphan", parentObjectName="")
    low, high = C - math.hypot(A, B), C + math.hypot(A, B)
    refused("roll of a part nobody attached", "brokkr_kitbash.roll", {"object_name": "Spare", "roll": 10.0}, "'Spare' is not attached (it has no kit_socket property)")
    refused("aim of a part nobody attached", "brokkr_kitbash.aim", {"object_name": "Spare", "axis": "+z", "direction_x": 1.0, "direction_y": 0.0, "direction_z": 0.0}, "'Spare' is not attached")
    refused("reach of a part nobody attached", "brokkr_kitbash.reach", {"object_name": "Spare", "socket": "end_b", "height": 0.0}, "'Spare' is not attached")
    refused("roll of a part whose parent was cleared", "brokkr_kitbash.roll", {"object_name": "Orphan", "roll": 10.0}, "'Orphan' states a connection and has no parent: detach it")
    refused("roll of a mesh that is not a kit part", "brokkr_kitbash.roll", {"object_name": "Plain", "roll": 10.0}, "'Plain' is not a kit part")
    refused("aim of the axis along the pin", "brokkr_kitbash.aim", {"object_name": "Strut", "axis": "+y", "direction_x": 1.0, "direction_y": 0.0, "direction_z": 0.0},
            "'Strut' on 'Mount': socket 'end_a' on parent socket 'pivot': the axis (0.0, 1.0, 0.0) of the part or the direction (1.0, 0.0, 0.0) lies along the pin")
    refused("aim at no direction", "brokkr_kitbash.aim", {"object_name": "Strut", "axis": "+z", "direction_x": 0.0, "direction_y": 0.0, "direction_z": 0.0}, "The direction is zero")
    refused("reach past the circle the socket turns on, naming what it reaches", "brokkr_kitbash.reach",
            {"object_name": "Strut", "socket": "end_b", "height": 900.0, "direction_x": direction[0], "direction_y": direction[1], "direction_z": direction[2]},
            f"no roll brings the point to 900.000000 m along ({unit[0]:.6f}".rstrip("0"))
    receipt, _ = send("brokkr_kitbash.reach", object_name="Strut", socket="end_b", height=900.0, direction_x=direction[0], direction_y=direction[1], direction_z=direction[2])
    check("and the range it names is the one core solves", f"it reaches {low:.6f} m to {high:.6f} m" in str(receipt["message"]) and high - low > 1.0, [receipt["message"], low, high])
    skew = {"direction_x": direction[0], "direction_y": direction[1], "direction_z": direction[2]}
    refused("reach a little past the top it names", "brokkr_kitbash.reach", {"object_name": "Strut", "socket": "end_b", "height": float(f"{high:.6f}") + PAST, **skew}, "no roll brings the point to")
    receipt, report = send("brokkr_kitbash.reach", object_name="Strut", socket="end_b", height=float(f"{high:.6f}"), **skew)
    reached = (report or {}).get("reached") or {"roll": 1e9, "residual": 1e9}
    over, stands = reading("edge typed past", max(float(np.float32(f"{high:.6f}")) - high, 0.0)), reading("edge reached", abs(float(frame(strut, "end_b")[:3, 3] @ unit) - high))
    check("reach to the top of the circle, typed back from the range the refusal named, is taken: the socket stands at the top", receipt["status"] == "accepted"
          and reached["residual"] <= EDGE and over <= EDGE and stands < REACHED and holds(report["connection"], "Mount", "end_a", "pivot", reached["roll"]),
          [receipt["message"], reached, over, stands, high])
    refused("reach with the socket the part hangs by: it lies on the pin", "brokkr_kitbash.reach", {"object_name": "Strut", "socket": "end_a", "height": 0.0},
            "'Strut' on 'Mount': socket 'end_a' on parent socket 'pivot': no roll moves the point along (0.0, 0.0, 1.0): it lies on the pin")
    pin = np.array(mount.matrix_world, dtype=np.float64) @ socket(mount, "pivot")["matrix"]
    for label, along in (("as the scene holds it", pin[:3, 2]), ("to 6 decimals", np.round(pin[:3, 2], 6)), ("to 4 decimals", np.round(pin[:3, 2], 4)), ("reversed, to 4 decimals", -np.round(pin[:3, 2], 4))):
        refused(f"aim at the pin's own direction {label}", "brokkr_kitbash.aim",
                {"object_name": "Strut", "axis": "+z", "direction_x": float(along[0]), "direction_y": float(along[1]), "direction_z": float(along[2])}, "lies along the pin, so no roll turns one toward the other")
    refused("reach with a socket the part does not have", "brokkr_kitbash.reach", {"object_name": "Strut", "socket": "end_c", "height": 0.0},
            "'Strut' has no socket 'end_c'; its sockets: end_a, end_a_back, end_b, end_b_back")
    refused("reach along no direction", "brokkr_kitbash.reach", {"object_name": "Strut", "socket": "end_b", "height": 0.0, "direction_z": 0.0}, "The direction is zero")
    refused("a roll past a turn, by the action table", "brokkr_kitbash.roll", {"object_name": "Strut", "roll": 361.0}, "roll")
    refused("an axis that is not one of the six, by the action table", "brokkr_kitbash.aim", {"object_name": "Strut", "axis": "x", "direction_x": 1.0, "direction_y": 0.0, "direction_z": 0.0}, "axis")

    # --- joint records ------------------------------------------------------------------------------------------------------
    # Below the strut: a barrel on its other pin with a rod in its bore, and a bracket hung by its own pin that carries a
    # second bracket rigidly, which carries a strut on its pin. Tank > Mount (rigid) > Strut > {Barrel > Rod, Hinge > Foot (rigid) > Toe, Ram}.
    rows = [row["name"] for row in target.host_actions()[0] if row["name"].startswith("brokkr_kitbash.")]
    check("joint, slide and joints load as host actions after reach", rows[rows.index("brokkr_kitbash.reach") + 1:][:3] == ["brokkr_kitbash.joint", "brokkr_kitbash.slide", "brokkr_kitbash.joints"], rows)
    barrel, rod = place("Barrel", "ram_barrel"), place("Rod", "ram_rod")
    hinge, foot, toe = place("Hinge", "bracket"), place("Foot", "bracket"), place("Toe", "strut", "width=0.09")
    send("brokkr_kitbash.attach", object_name="Barrel", socket="base", parent_name="Strut", parent_socket="end_b_back", roll=25.0)
    receipt, report = send("brokkr_kitbash.attach", object_name="Rod", socket="piston", parent_name="Barrel", parent_socket="bore")
    send("brokkr_kitbash.attach", object_name="Hinge", socket="pivot", parent_name="Strut", parent_socket="end_a_back", roll=-15.0)
    send("brokkr_kitbash.attach", object_name="Foot", socket="mount", parent_name="Hinge", parent_socket="mount", roll=90.0)
    send("brokkr_kitbash.attach", object_name="Toe", socket="end_a", parent_name="Foot", parent_socket="pivot", roll=40.0)
    found = report and report["connection"]
    check("a rod attaches in its barrel's bore: a prismatic connection at slide 0 with no joint record, and no record key written",
          receipt["status"] == "accepted" and holds(found, "Barrel", "piston", "bore", 0.0) and found == {**found, "dof": "prismatic", "slide": 0.0, "limits": None, "mechanism": None, "compliance": None, "within": True}
          and sorted(k for k in rod.keys() if k.startswith("kit_")) == ["kit_kit", "kit_params", "kit_parent_socket", "kit_part", "kit_roll", "kit_slide", "kit_socket"]
          and connection("Strut")["dof"] == "revolute" and connection("Mount")["dof"] is None and "kit_slide" not in strut.keys() and "kit_slide" not in mount.keys(),
          [receipt["message"], found, sorted(rod.keys()), connection("Strut"), connection("Mount")])

    def slid(amount):
        """How far the rod's piston stands from the point `amount` along the bore's z, and how far its normal is from opposed."""
        a, b = frame(barrel, "bore"), frame(rod, "piston")
        return max(float(np.linalg.norm(b[:3, 3] - a[:3, 3] - amount * a[:3, 2])), float(np.abs(a[:3, 2] + b[:3, 2]).max()))

    # the record: stated by joint, kept key by key
    spring = {"hertz": 4.0, "damping_ratio": 0.7}
    receipt, report = send("brokkr_kitbash.joint", object_name="Rod", record=json.dumps({"limits": [0.0, 0.3], "mechanism": "shock", "compliance": spring}))
    found = report and report["connection"]
    check("joint states a slide's limits, mechanism and compliance, and moves nothing", receipt["status"] == "accepted" and found == {**found, "dof": "prismatic", "slide": 0.0, "limits": [0.0, 0.3],
          "mechanism": "shock", "compliance": spring, "within": True, "holds": True} and (rod["kit_min"], rod["kit_max"], rod["kit_mechanism"], json.loads(rod["kit_compliance"])) == (0.0, 0.3, "shock", spring)
          and reading("slid", slid(0.0)) < SEATED, [receipt["message"], found, dict(rod.items())])
    receipt, report = send("brokkr_kitbash.joint", object_name="Rod", record=json.dumps({"mechanism": None}))
    found = report and report["connection"]
    check("a key left out keeps what is stated and null clears it", receipt["status"] == "accepted" and found == {**found, "limits": [0.0, 0.3], "mechanism": None, "compliance": spring}
          and "kit_mechanism" not in rod.keys(), [receipt["message"], found])
    send("brokkr_kitbash.joint", object_name="Rod", record=json.dumps({"mechanism": "shock"}))

    # slide
    for amount in (0.12, 0.3, 0.0, 0.12):
        was, pin = stated(rod), frame(rod, "rod_end")[:3, 3].copy()
        receipt, report = send("brokkr_kitbash.slide", object_name="Rod", slide=amount)
        off, moved = reading("slid", slid(amount)), float(np.linalg.norm(frame(rod, "rod_end")[:3, 3] - pin))
        found = report and report["connection"]
        check(f"slide {amount:g} moves the rod along the bore's z where it hangs: its parent, sockets, roll and record as they were, the slide stated and seated",
              receipt["status"] == "accepted" and off < SEATED and abs(rod["kit_slide"] - amount) < 1e-6 and found["holds"] is True and found["slide"] == round(rod["kit_slide"], 6)
              and {k: v for k, v in stated(rod)[1].items() if k != "kit_slide"} == {k: v for k, v in was[1].items() if k != "kit_slide"} and stated(rod)[0] == "Barrel"
              and abs(moved - abs(amount - was[1]["kit_slide"])) < SEATED, [receipt["message"], found, off, moved, dict(rod.items())])
    receipt, report = send("brokkr_kitbash.roll", object_name="Rod", roll=90.0)
    check("a roll on a prismatic connection is a build angle: it turns the rod in the bore and the slide stays", receipt["status"] == "accepted" and rod["kit_roll"] == 90.0
          and abs(rod["kit_slide"] - 0.12) < 1e-6 and reading("slid", slid(0.12)) < SEATED and holds(report["connection"], "Barrel", "piston", "bore", 90.0), [receipt["message"], report and report["connection"]])
    receipt, report = send("brokkr_kitbash.set_params", object_name="Barrel", params="body_len=0.5")
    check("set_params of the barrel moves its bore and reseats the rod at its slide", receipt["status"] == "accepted" and reading("slid", slid(0.12)) < SEATED
          and connection("Rod") == {**connection("Rod"), "holds": True, "slide": 0.12}, [receipt["message"], connection("Rod")])
    refused("a slide past the joint's limits, naming value and limits", "brokkr_kitbash.slide", {"object_name": "Rod", "slide": 0.31}, "'Rod' on 'Barrel': its slide 0.31 is outside the joint's limits 0 to 0.3")
    refused("a slide under them", "brokkr_kitbash.slide", {"object_name": "Rod", "slide": -0.01}, "its slide -0.01 is outside the joint's limits 0 to 0.3")
    refused("a slide of a pin, naming its type", "brokkr_kitbash.slide", {"object_name": "Strut", "slide": 0.1}, "'Strut' on 'Mount': socket type 'pivot' is revolute: slide poses a prismatic connection")
    refused("a slide of a rigid connection, naming its type", "brokkr_kitbash.slide", {"object_name": "Mount", "slide": 0.1}, "'Mount' on 'Tank': socket type 'mount' is rigid: slide poses a prismatic connection")
    refused("a joint record on a rigid connection, naming its type", "brokkr_kitbash.joint", {"object_name": "Mount", "record": '{"limits": [0, 10]}'},
            "'Mount' on 'Tank': socket type 'mount' states no dof: the connection is rigid")
    refused("limits that exclude the slide the joint has", "brokkr_kitbash.joint", {"object_name": "Rod", "record": '{"limits": [0.2, 0.3]}'}, "its slide 0.12 is outside the joint's limits 0.2 to 0.3")
    refused("prismatic limits past 10 m", "brokkr_kitbash.joint", {"object_name": "Rod", "record": '{"limits": [0, 11]}'}, "a prismatic joint's stand within 10 m of 0")
    refused("limits cleared under a compliance", "brokkr_kitbash.joint", {"object_name": "Rod", "record": '{"limits": null}'}, "compliance needs limits")
    refused("a compliance out of range", "brokkr_kitbash.joint", {"object_name": "Rod", "record": '{"compliance": {"hertz": 0, "damping_ratio": 0.7}}'}, "hertz is over 0 and at most 30")
    refused("a compliance on a pin", "brokkr_kitbash.joint", {"object_name": "Strut", "record": '{"limits": [-180, 180], "compliance": {"hertz": 4, "damping_ratio": 0.7}}'},
            "compliance is a prismatic joint's (a slide that settles under load): socket type 'pivot' is revolute")
    refused("revolute limits spanning over a turn", "brokkr_kitbash.joint", {"object_name": "Strut", "record": '{"limits": [-200, 200]}'}, "a revolute joint's span at most 360 degrees")
    refused("a revolute limit past 360", "brokkr_kitbash.joint", {"object_name": "Strut", "record": '{"limits": [300, 400]}'}, "each end within 360 of 0")
    refused("a record that is not the shape", "brokkr_kitbash.joint", {"object_name": "Strut", "record": '{"limits": [10, -10]}'}, "record must be a JSON object of any of limits")
    refused("a record with a key it does not have", "brokkr_kitbash.joint", {"object_name": "Strut", "record": '{"axis": [0, 0, 1]}'}, "record must be a JSON object of any of limits")
    refused("a mechanism that is no label", "brokkr_kitbash.joint", {"object_name": "Strut", "record": '{"mechanism": "Knee Ram"}'}, "record must be a JSON object of any of limits")
    refused("a record that is not JSON", "brokkr_kitbash.joint", {"object_name": "Strut", "record": "{limits}"}, "record must be JSON")
    refused("a joint record on a part nobody attached", "brokkr_kitbash.joint", {"object_name": "Spare", "record": "{}"}, "'Spare' is not attached")

    # limits on a pin: roll, aim and reach stay inside them
    world, z = np.array(mount.matrix_world, dtype=np.float64), np.array([0.0, 0.0, 1.0])
    pointing = lambda roll: (world @ core.mate(socket(mount, "pivot"), socket(strut, "end_a"), roll))[:3, :3] @ z  # noqa: E731  where the strut's z points at a roll
    send("brokkr_kitbash.roll", object_name="Strut", roll=180.0)
    refused("limits that exclude the roll the joint has", "brokkr_kitbash.joint", {"object_name": "Strut", "record": '{"limits": [190, 210]}'}, "'Strut' on 'Mount': its roll 180 is outside the joint's limits 190 to 210")
    receipt, report = send("brokkr_kitbash.joint", object_name="Strut", record='{"limits": [150, 210], "mechanism": "knee"}')
    check("joint states a pin's limits about the roll it has", receipt["status"] == "accepted" and report["connection"] == {**report["connection"], "roll": 180.0, "limits": [150.0, 210.0], "mechanism": "knee", "within": True}
          and (strut["kit_min"], strut["kit_max"]) == (150.0, 210.0) and "kit_slide" not in strut.keys(), [receipt["message"], report and report["connection"]])
    refused("a roll with no turn of itself inside the limits, naming value and limits", "brokkr_kitbash.roll", {"object_name": "Strut", "roll": 100.0}, "'Strut' on 'Mount': its roll 100 is outside the joint's limits 150 to 210")
    receipt, report = send("brokkr_kitbash.roll", object_name="Strut", roll=-170.0)
    check("a roll a turn away from the limits is written as its representative inside them: -170 as 190", receipt["status"] == "accepted" and strut["kit_roll"] == 190.0
          and holds(report["connection"], "Mount", "end_a", "pivot", 190.0) and reading("seated", seated(strut, "end_a", mount, "pivot", 190.0)) < SEATED, [receipt["message"], report and report["connection"]])
    send("brokkr_kitbash.roll", object_name="Strut", roll=160.0)
    d = pointing(-170.0)
    receipt, report = send("brokkr_kitbash.aim", object_name="Strut", axis="+z", direction_x=float(d[0]), direction_y=float(d[1]), direction_z=float(d[2]))
    aimed = (report or {}).get("aimed") or {"roll": 1e9, "dot": 1e9}
    check("aim solving -170 inside limits 150..210 writes 190", receipt["status"] == "accepted" and reading("limit roll", abs(aimed["roll"] - 190.0)) < ROLL and abs(strut["kit_roll"] - 190.0) < ROLL
          and reading("aimed", abs(aimed["dot"] - 1.0)) < AIMED and holds(report["connection"], "Mount", "end_a", "pivot", aimed["roll"]), [receipt["message"], aimed, strut["kit_roll"]])
    for free, end in ((100.0, 150.0), (-110.0, 210.0), (127.0, 150.0)):
        d = pointing(free)
        receipt, report = send("brokkr_kitbash.aim", object_name="Strut", axis="+z", direction_x=float(d[0]), direction_y=float(d[1]), direction_z=float(d[2]))
        aimed = (report or {}).get("aimed") or {"roll": 1e9, "dot": 1e9}
        read = float(np.array(strut.matrix_world, dtype=np.float64)[:3, :3] @ z @ d)
        grid = max(float(pointing(float(r)) @ d) for r in np.arange(150.0, 210.25, 0.25))
        check(f"aim at where roll {free:g} points, outside the limits, takes the end that points nearer ({end:g}): no roll inside the limits passes it",
              receipt["status"] == "accepted" and aimed["roll"] == end and strut["kit_roll"] == end and reading("aimed", abs(aimed["dot"] - read)) < AIMED
              and reading("aimed short", max(grid - read, 0.0)) < AIMED and reading("aimed", abs(read - math.cos(math.radians(free - end)))) < AIMED, [receipt["message"], aimed, read, grid])
    A, B, C = core.roll_terms(world, socket(mount, "pivot"), socket(strut, "end_a"), socket(strut, "end_b")["matrix"][:3, 3], 1.0, z)
    middle, swing = math.degrees(math.atan2(B, A)), math.hypot(A, B)
    near, far, height = middle - 40.0, middle + 40.0, C + math.cos(math.radians(40.0)) * swing  # the two rolls that reach this height
    send("brokkr_kitbash.joint", object_name="Strut", record='{"limits": null}')
    send("brokkr_kitbash.roll", object_name="Strut", roll=round(near + 5.0, 3))
    send("brokkr_kitbash.joint", object_name="Strut", record=json.dumps({"limits": [round(near + 2.0, 3), round(far + 10.0, 3)]}))
    receipt, report = send("brokkr_kitbash.reach", object_name="Strut", socket="end_b", height=height)
    reached = (report or {}).get("reached") or {"roll": 1e9, "residual": 1e9}
    check("reach inside limits that hold only the farther of its two rolls takes that one", receipt["status"] == "accepted" and reading("limit roll", abs(reached["roll"] - far)) < ROLL
          and reading("reached", abs(float(frame(strut, "end_b")[:3, 3] @ z) - height)) < REACHED and report["connection"]["within"] is True, [receipt["message"], reached, near, far])
    send("brokkr_kitbash.roll", object_name="Strut", roll=round(near + 5.0, 3))
    send("brokkr_kitbash.joint", object_name="Strut", record=json.dumps({"limits": [round(near + 2.0, 3), round(far - 2.0, 3)]}))
    refused("reach with neither roll inside the limits, naming both and the limits", "brokkr_kitbash.reach", {"object_name": "Strut", "socket": "end_b", "height": height},
            f"are outside the joint's limits {round(near + 2.0, 3):.6g} to {round(far - 2.0, 3):.6g}")
    rod["kit_slide"] = 0.5  # by hand, past the limits: every report says so and the next pose is refused
    found = connection("Rod")
    check("a slide written by hand outside the limits reads within false and does not hold", found == {**found, "slide": 0.5, "within": False, "holds": False}, found)
    refused("and a roll of it is refused by the limits", "brokkr_kitbash.roll", {"object_name": "Rod", "roll": 0.0}, "its slide 0.5 is outside the joint's limits 0 to 0.3")
    rod["kit_slide"] = 0.12
    check("put back, it holds", connection("Rod") == {**connection("Rod"), "slide": 0.12, "within": True, "holds": True}, connection("Rod"))

    # --- the joints report --------------------------------------------------------------------------------------------------
    send("brokkr_kitbash.joint", object_name="Hinge", record='{"limits": [-90, 20], "mechanism": "ankle"}')
    receipt, joints = send("brokkr_kitbash.joints", object_name="Tank")
    R["joints"] = joints
    table = {row["id"]: row for row in (joints or {}).get("joints", [])}
    check("joints reports the tree under the tank: schema, the root's frame, a row per DOF connection depth first with children by name, parents first, rigid ones counted",
          receipt["status"] == "accepted" and {k: v for k, v in joints.items() if k != "joints"} == {"schema": "brokkr.joints", "version": 2, "root": "Tank", "frame": "the root object's: Blender axes (+Z up), metres", "rigid": 2,
                                                                                                    "unlimited": ["Barrel", "Toe", "Ram"], "manyDrivers": [], "next": None}
          and [row["id"] for row in joints["joints"]] == ["Strut", "Barrel", "Rod", "Hinge", "Toe", "Ram"], [receipt["message"], joints])
    check("a joint's parent is the nearest DOF connection above it, not the object it hangs from: the toe's is the hinge, through the rigid foot; the rod's is the barrel",
          {name: row["parent"] for name, row in table.items()} == {"Strut": None, "Barrel": "Strut", "Rod": "Barrel", "Hinge": "Strut", "Toe": "Hinge", "Ram": "Strut"} and toe.parent == foot,
          {name: row["parent"] for name, row in table.items()})
    check("each row names its part, its parent socket and its kind", {name: (row["part"], row["socket"], row["kind"]) for name, row in table.items()} == {
        "Strut": ("strut", "Mount:pivot", "revolute"), "Barrel": ("ram_barrel", "Strut:end_b_back", "revolute"), "Rod": ("ram_rod", "Barrel:bore", "prismatic"),
        "Hinge": ("bracket", "Strut:end_a_back", "revolute"), "Toe": ("strut", "Foot:pivot", "revolute"), "Ram": ("actuator", "Strut:end_b", "revolute")}, table)
    inverse = np.linalg.inv(np.array(tank.matrix_world, dtype=np.float64))
    for name, row in table.items():
        owner, _, parent_socket = row["socket"].partition(":")
        at = inverse @ frame(bpy.data.objects[owner], parent_socket)
        reading("joint frame", max(float(np.abs(at[:3, 2] - row["axis"]).max()), float(np.abs(at[:3, 3] - row["origin"]).max())))
    check("axis and origin are the parent socket's z and origin in the root's frame, read from the scene", len(table) == 6 and R["readings"]["joint frame"] < JOINT_FRAME, R["readings"])
    value = strut["kit_roll"]
    check("value is the roll or slide now, limits are as stated, and min and max are the limits less the value: the travel either way",
          table["Rod"] == {**table["Rod"], "value": 0.12, "limits": [0.0, 0.3], "min": -0.12, "max": 0.18, "mechanism": "shock", "compliance": spring}
          and table["Hinge"] == {**table["Hinge"], "value": -15.0, "limits": [-90.0, 20.0], "min": -75.0, "max": 35.0, "mechanism": "ankle", "compliance": None}
          and table["Strut"] == {**table["Strut"], "value": round(value, 6), "min": round(round(near + 2.0, 3) - value, 6), "max": round(round(far - 2.0, 3) - value, 6), "mechanism": "knee"}
          and table["Ram"] == {**table["Ram"], "value": -36.0, "limits": None, "min": None, "max": None, "mechanism": None, "compliance": None}, table)
    receipt, below = send("brokkr_kitbash.joints", object_name="Hinge")
    check("under another root the rows are in its frame and begin with the root's own joint, parent null", receipt["status"] == "accepted"
          and [(row["id"], row["parent"]) for row in below["joints"]] == [("Hinge", None), ("Toe", "Hinge")] and below["rigid"] == 1 and below["unlimited"] == ["Toe"]
          and float(np.abs((np.linalg.inv(np.array(hinge.matrix_world, dtype=np.float64)) @ frame(foot, "pivot"))[:3, 3] - below["joints"][1]["origin"]).max()) < JOINT_FRAME, below)
    refused("joints of a mesh that is not a kit part", "brokkr_kitbash.joints", {"object_name": "Plain"}, "'Plain' is not a kit part")

    # --- detach clears the record -------------------------------------------------------------------------------------------
    receipt, report = send("brokkr_kitbash.detach", object_name="Rod")
    check("detach leaves none of the eight connection keys", receipt["status"] == "accepted" and report["connection"] is None and rod.parent is None
          and sorted(k for k in rod.keys() if k.startswith("kit_")) == ["kit_kit", "kit_params", "kit_part"], [receipt["message"], sorted(rod.keys())])
    receipt, report = send("brokkr_kitbash.attach", object_name="Rod", socket="piston", parent_name="Barrel", parent_socket="bore")
    check("and attached again it states no record", receipt["status"] == "accepted" and report["connection"] == {**report["connection"], "slide": 0.0, "limits": None, "mechanism": None, "compliance": None},
          [receipt["message"], report and report["connection"]])
except Exception:  # noqa: BLE001  whatever it was, it is a failed check with a name, printed and written, not a missing result file
    check(f"no uncaught error after: {R['checks'][-1]['name'] if R['checks'] else 'the start'}", False, traceback.format_exc().splitlines()[-6:])

R["ok"] = all(c["ok"] for c in R["checks"])
R["readings"] = {name: float(f"{value:.2g}") for name, value in sorted(R["readings"].items())}
for c in R["checks"]:
    print("CHECK", "ok  " if c["ok"] else "FAIL", c["name"], "" if c["ok"] else c["detail"], flush=True)
Path(OUT + ".result.json").write_text(json.dumps(R, indent=1, default=str), encoding="utf-8")
print("READINGS", R["readings"], flush=True)
sys.exit(0 if R["ok"] else 1)
