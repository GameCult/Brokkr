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
except Exception:  # noqa: BLE001  whatever it was, it is a failed check with a name, printed and written, not a missing result file
    check(f"no uncaught error after: {R['checks'][-1]['name'] if R['checks'] else 'the start'}", False, traceback.format_exc().splitlines()[-6:])

R["ok"] = all(c["ok"] for c in R["checks"])
R["readings"] = {name: float(f"{value:.2g}") for name, value in sorted(R["readings"].items())}
for c in R["checks"]:
    print("CHECK", "ok  " if c["ok"] else "FAIL", c["name"], "" if c["ok"] else c["detail"], flush=True)
Path(OUT + ".result.json").write_text(json.dumps(R, indent=1, default=str), encoding="utf-8")
print("READINGS", R["readings"], flush=True)
sys.exit(0 if R["ok"] else 1)
