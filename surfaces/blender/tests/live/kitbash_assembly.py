"""Live proof, in a background Blender, of brokkr_kitbash assembly through run_intent: attach and its refusals,
set_params seating a part and the parts attached to it again, a braced leg closed by close and what set_params,
attach and detach then do, drift and how it is cleared, a roll that is not a number, detach, boolean (one Exact Boolean modifier per operation over a collection of cutters, self-intersection on, above the Bevel), and freeze and thaw: the frozen shape, the round trip, the refusals, and what a frozen part costs. Not part
of the unittest run: it needs Blender.

  blender --background --factory-startup --python-exit-code 1 --python surfaces/blender/tests/live/kitbash_assembly.py -- <out>

Run it with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories (it refuses
without them). <out> is an absolute path; writes <out>.result.json and exits 1 when a check failed. The checks run inside one try: an uncaught error is a failed check that names
the check before it, the checks are printed and the result file written whatever happened, and the exit is 1 with or
without --python-exit-code.

An Exact Boolean costs a few tenths of a second a part and evaluation (docs/kitbash.md), so few parts are cut
here: the tank, a tee and three plates. Bounds follow lodur:ruling:deterministic-bound-margin: each sits at the
geometric mean of the shipped worst reading and the least claimed mutant's, both written beside it; the result file
carries the readings.
"""
import importlib.util
import json
import math
import os
import re
import sys
import time
import traceback
import tempfile
import types
from pathlib import Path

import bmesh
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
WORK = Path(tempfile.mkdtemp(prefix="brokkr-kitbash-assembly-"))
target.configure_action_dirs("", str(WORK))
target.reload_host_actions()
R = {"blender": bpy.app.version_string, "checks": [], "hostErrors": target.host_actions()[1], "readings": {}}
COUNT = [0]
# the rows the add-on's action table names, in its order: what the host must load, whatever rows the table grows
TABLE = [row["name"] for row in json.loads((SURFACE / "brokkr_kitbash" / "brokkr_actions.json").read_text(encoding="utf-8"))["actions"]]
# the operators the add-on registered: each is an action the table must have a row for, so a row lost from the table is seen
OPERATORS = sorted(f"brokkr_kitbash.{name}" for name in dir(bpy.ops.brokkr_kitbash))
kit = core.load_kit("mechanical")
# Metres (or a difference of unit vectors) between where a seated socket is and where its mate puts it, read from
# the two world matrices. Shipped worst 1.5e-07 (float32 matrices, parts a few metres from the origin); least
# claimed mutant 0.22 (A8, a part not seated again after its own extension changed); separation 1.5e6.
SEATED = 1.8e-4
# Metres between how far a part moved and how far the socket that carries it moved. Shipped worst 2.7e-07; least
# claimed mutant 0.84 (A7, attached children not seated again); separation 3.1e6.
CARRIED = 4.8e-4
# Degrees between the roll read from the two world frames and the roll asked for. Shipped worst 6.3e-06; least
# claimed mutant 74 (A2, roll sign reversed, at roll 37); separation 1.2e7.
ROLL = 2.2e-2
# Largest entry of matrix_world after detach minus before. Shipped worst 1.5e-08; least claimed mutant 2.9
# (A10, detach drops the world matrix); separation 1.9e8.
KEPT = 2.1e-4
# Cubic metres left of the 1.8 m tank (its 6 shells as one solid) with a 0.3 m box cut through its lower cradle, the
# pad, a strap and the barrel's wall, where four shells overlap. Shipped 0.2508; least claimed mutant 0.0060 (K15, self-
# intersection off: overlapping shells cancel); separation 6.5 each side. A box through the barrel alone no longer
# tells the two apart: the barrel is one shell.
CUT = 0.039
# Seconds the scene's update takes after an orphan mesh is removed with three cut tanks frozen, over the same with them
# live (medians of three, interleaved; every other Boolean in the scene frozen first). Shipped 0.0022 (0.0023 s over 1.05 s); least
# claimed mutant 1.5 (F1, freeze leaves the modifiers on: the Booleans run again, on the frozen mesh); the
# geometric mean, separation 26 each side. A ratio of two times read in one process: what other work
# on the machine does to it is far under the separation.
FROZEN_COST = 0.057
# Metres an attached child is moved to read holds false. HELD is a rule, 1e-5; least claimed mutant 1e-2 (K12);
# the geometric mean of the two, separation 32 each side.
NUDGE = 3.2e-4


def check(name, ok, detail=None):
    try:
        json.dumps(detail, default=str)
    except TypeError:  # a detail keyed by tuples: the result file takes it as text, so a failed check is written and not a crash
        detail = repr(detail)
    R["checks"].append({"name": name, "ok": bool(ok), "detail": None if ok else detail})  # what was seen, when it was not what was promised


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
    print("SEND", action, receipt["status"], str(receipt["message"])[:300], flush=True)
    return receipt, result


def place(name, part, params="", location=None, rotation=None):
    send("brokkr_kitbash.place_part", part=part, object_name=name, params=params)
    if location is not None:
        send("setObjectTransform", targetObjectName=name, location=location, rotationEuler=rotation or [0.0, 0.0, 0.0])
    return bpy.data.objects[name]


def frame(obj, socket):
    """A socket's world frame, from the object's matrix_world and core's build of its stored params."""
    built = core.build(core.part(kit, obj["kit_part"]), json.loads(obj["kit_params"]))
    return np.array(obj.matrix_world, dtype=np.float64) @ next(s["matrix"] for s in built.sockets if s["name"] == socket)


def seated(child, socket, parent, parent_socket, roll=None):
    """How far a child's socket is from seated on its parent's: origins apart, or normals not opposed. With a roll,
    also records the degrees between it and the roll read from the two frames."""
    a, b = frame(parent, parent_socket), frame(child, socket)
    if roll is not None:
        read = math.degrees(math.atan2(np.cross(a[:3, 1], b[:3, 1]) @ a[:3, 2], a[:3, 1] @ b[:3, 1]))
        reading("roll", abs((read - roll + 180.0) % 360.0 - 180.0))
    return max(float(np.abs(a[:3, 3] - b[:3, 3]).max()), float(np.abs(a[:3, 2] + b[:3, 2]).max()))


def connection(name):
    receipt, report = send("brokkr_kitbash.report", object_name=name)
    return report["parts"][0]["connection"] if report else {"error": receipt["message"]}


def holds(name, parent, socket, parent_socket, roll=0.0):
    found = connection(name) or {}
    return found == {**found, "parent": parent, "socket": socket, "parentSocket": parent_socket, "roll": roll, "holds": True} \
        and found.get("residual", 1.0) <= 1e-5, found


def held(report):
    """An attach or set_params report whose connection holds."""
    return bool(report and report.get("connection") and report["connection"]["holds"] and report["connection"]["residual"] <= 1e-5)


def scene_state():
    return {o.name: (o.parent and o.parent.name, np.round(np.array(o.matrix_basis), 6).tolist(), np.round(np.array(o.matrix_parent_inverse), 6).tolist(),
                     {k: repr(o[k]) for k in sorted(o.keys()) if k.startswith("kit_")}, [(m.name, m.type) for m in o.modifiers],
                     o.data.name if o.type == "MESH" else None, len(o.data.polygons) if o.type == "MESH" else None,
                     [s.material and s.material.name for s in o.material_slots], o.hide_render)
            for o in bpy.data.objects}, sorted(m.name for m in bpy.data.meshes)


def refused(label, action, fields, expected):
    state = scene_state()
    receipt, _ = send(action, **fields)
    check(f"refused, scene unchanged: {label}", receipt["status"] != "accepted" and expected in str(receipt["message"]) and scene_state() == state,
          [receipt["status"], receipt["message"]])


def measure(mesh):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    row = {"faces": len(bm.faces), "volume": round(bm.calc_volume(signed=True), 9), "nonManifoldEdges": sum(1 for e in bm.edges if not e.is_manifold)}
    bm.free()
    return row


def stack(obj):
    return [m.name for m in obj.modifiers]


def evaluated(obj):
    """(faces, volume, non-manifold edges, material slot names) of the object with its modifiers, read here and not through the add-on."""
    shown = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    row = measure(shown.to_mesh())
    shown.to_mesh_clear()
    return row, [m.name if m else None for m in shown.data.materials]


try:
    rows = [row["name"] for row in target.host_actions()[0] if row["name"].startswith("brokkr_kitbash.")]
    check("the kitbash rows load as host actions with no errors", not R["hostErrors"] and rows == TABLE != [] and sorted(TABLE) == OPERATORS, [R["hostErrors"], rows, OPERATORS])

    # --- attach -------------------------------------------------------------------------------------------------------------
    tank = place("Tank", "tank", location=[1.0, 2.0, 3.0], rotation=[0.3, -0.2, 0.5])                 # port size 0.088
    tee = place("Tee", "pipe_fitting", "pipe_r=0.044", location=[-2.0, 0.5, 1.0], rotation=[1.1, 0.4, -0.7])
    nozzle = place("Nozzle", "nozzle", "throat_r=0.044", location=[0.0, 4.0, 0.0])
    spare = place("Spare", "nozzle", "throat_r=0.044", location=[0.0, 6.0, 0.0])
    wide = place("Wide", "nozzle", location=[0.0, 8.0, 0.0])                                          # throat 0.07: flange size 0.14
    radiator = place("Radiator", "radiator_stack", location=[0.0, 10.0, 0.0])
    send("createObject", objectType="MESH", name="Plain", location=[0.0, 12.0, 0.0], size=0.3)
    receipt, report = send("brokkr_kitbash.report", object_name="Tank")
    check("a part nobody attached reports connection null", report and report["parts"][0]["connection"] is None, report)

    receipt, report = send("brokkr_kitbash.attach", object_name="Nozzle", socket="mount", parent_name="Tee", parent_socket="c", roll=37.0)
    check("attach parents the nozzle to the tee under an identity parent inverse and stores the three properties", receipt["status"] == "accepted"
          and nozzle.parent == tee and np.array_equal(np.array(nozzle.matrix_parent_inverse), np.eye(4))
          and (nozzle["kit_socket"], nozzle["kit_parent_socket"], nozzle["kit_roll"]) == ("mount", "c", 37.0)
          and sorted(k for k in nozzle.keys() if k.startswith("kit_")) == ["kit_kit", "kit_params", "kit_parent_socket", "kit_part", "kit_roll", "kit_socket"],
          [receipt["message"], dict(nozzle.items())])
    gap = reading("seated", seated(nozzle, "mount", tee, "c", 37.0))
    check("attach seats the nozzle's mount on the tee's c: origins together, normals opposed, rolled 37 degrees", gap < SEATED and R["readings"]["roll"] < ROLL, dict(R["readings"]))
    check("attach reports the child: its connection holds, and its sockets are the seated world frames", report
          and report["connection"] == {**report["connection"], "parent": "Tee", "socket": "mount", "parentSocket": "c", "roll": 37.0, "holds": True}
          and report["connection"]["residual"] <= 1e-5 and report["object"] == "Nozzle"
          and np.abs(np.array(report["sockets"][0]["matrix"]) - frame(nozzle, "mount")).max() < 2e-6, report)
    check("report shows the same connection", holds("Nozzle", "Tee", "mount", "c", 37.0)[0], connection("Nozzle"))
    receipt, report = send("brokkr_kitbash.attach", object_name="Tee", socket="a", parent_name="Tank", parent_socket="port_b")
    check("attach of the tee to the tank's port carries the nozzle with it", receipt["status"] == "accepted" and held(report) and report["connection"]["roll"] == 0.0 and reading("seated", seated(tee, "a", tank, "port_b", 0.0)) < SEATED
          and reading("seated", seated(nozzle, "mount", tee, "c", 37.0)) < SEATED and R["readings"]["roll"] < ROLL
          and holds("Nozzle", "Tee", "mount", "c", 37.0)[0], [receipt["message"], R["readings"]])

    refused("sockets of different types", "brokkr_kitbash.attach", {"object_name": "Radiator", "socket": "base", "parent_name": "Tee", "parent_socket": "b"},
            "'Radiator' on 'Tee': socket 'base' (mount, size 0.15) and parent socket 'b' (flange, size 0.088) are of different types")
    refused("flanges of different sizes", "brokkr_kitbash.attach", {"object_name": "Wide", "socket": "mount", "parent_name": "Tee", "parent_socket": "b"},
            "mate at equal sizes")
    refused("a parent socket a child is on", "brokkr_kitbash.attach", {"object_name": "Spare", "socket": "mount", "parent_name": "Tee", "parent_socket": "c"},
            "Socket 'c' of 'Tee' is occupied (by 'Nozzle')")
    refused("a parent socket the parent is attached by", "brokkr_kitbash.attach", {"object_name": "Spare", "socket": "mount", "parent_name": "Tee", "parent_socket": "a"},
            "Socket 'a' of 'Tee' is occupied (by 'Tank')")
    refused("a loop through a grandchild", "brokkr_kitbash.attach", {"object_name": "Tank", "socket": "port_a", "parent_name": "Nozzle", "parent_socket": "mount"},
            "'Nozzle' is below 'Tank'")
    refused("a child that has a parent", "brokkr_kitbash.attach", {"object_name": "Nozzle", "socket": "mount", "parent_name": "Tee", "parent_socket": "b"},
            "'Nozzle' has a parent, 'Tee'")
    refused("a part to itself", "brokkr_kitbash.attach", {"object_name": "Tank", "socket": "port_a", "parent_name": "Tank", "parent_socket": "port_b"},
            "cannot be attached to itself")
    refused("a socket the parent does not have", "brokkr_kitbash.attach", {"object_name": "Spare", "socket": "mount", "parent_name": "Tee", "parent_socket": "d"},
            "'Spare' on 'Tee': kit 'mechanical' part 'pipe_fitting' has no socket 'd'; its sockets: a, b, c")
    refused("a socket the child does not have", "brokkr_kitbash.attach", {"object_name": "Spare", "socket": "throat", "parent_name": "Tee", "parent_socket": "b"},
            "part 'nozzle' has no socket 'throat'")
    refused("a child that is not a kit part", "brokkr_kitbash.attach", {"object_name": "Plain", "socket": "a", "parent_name": "Tee", "parent_socket": "b"},
            "'Plain' is not a kit part")
    refused("a parent that is not a kit part", "brokkr_kitbash.attach", {"object_name": "Spare", "socket": "mount", "parent_name": "Plain", "parent_socket": "b"},
            "'Plain' is not a kit part")
    refused("detach of a part that is not attached", "brokkr_kitbash.detach", {"object_name": "Spare"}, "'Spare' is not attached (it has no kit_socket property) and states no closure")
    send("brokkr_kitbash.detach", object_name="Tee")
    send("setObjectTransform", targetObjectName="Tee", location=[-2.0, 0.5, 1.0], rotationEuler=[1.1, 0.4, -0.7])
    refused("a child socket one of its own children is on", "brokkr_kitbash.attach", {"object_name": "Tee", "socket": "c", "parent_name": "Tank", "parent_socket": "port_b"},
            "Socket 'c' of 'Tee' is occupied (by 'Nozzle')")
    send("brokkr_kitbash.attach", object_name="Tee", socket="a", parent_name="Tank", parent_socket="port_b")
    receipt, report = send("brokkr_kitbash.attach", object_name="Spare", socket="mount", parent_name="Tee", parent_socket="b", roll=-90.0)
    check("a second nozzle attaches to the tee's free socket, rolled -90", receipt["status"] == "accepted" and held(report)
          and reading("seated", seated(spare, "mount", tee, "b", -90.0)) < SEATED and R["readings"]["roll"] < ROLL, [receipt["message"], R["readings"]])

    # --- set_params seats what is attached again ----------------------------------------------------------------------------------
    was = {name: np.array(bpy.data.objects[name].matrix_world) for name in ("Tank", "Tee", "Nozzle", "Spare")}
    receipt, report = send("brokkr_kitbash.set_params", object_name="Tank", params="length=1.8")
    moved = {name: np.array(bpy.data.objects[name].matrix_world) - was[name] for name in was}
    port = np.array(tank.matrix_world)[:3, :3] @ [0.0, 0.0, 0.9]  # where port_b went: 0.9 along the tank's own z
    check("set_params doubling the tank's length moves the tee and both nozzles by the port's displacement, and nothing turns",
          receipt["status"] == "accepted" and np.abs(moved["Tank"]).max() == 0.0
          and all(reading("carried", np.abs(moved[n][:3, 3] - port).max()) < CARRIED and np.abs(moved[n][:3, :3]).max() < 1e-6 for n in ("Tee", "Nozzle", "Spare")),
          [receipt["message"], {n: m[:3, 3].tolist() for n, m in moved.items()}, port.tolist()])
    check("after it every connection holds", holds("Tee", "Tank", "a", "port_b")[0] and holds("Nozzle", "Tee", "mount", "c", 37.0)[0]
          and holds("Spare", "Tee", "mount", "b", -90.0)[0] and reading("seated", seated(tee, "a", tank, "port_b")) < SEATED
          and reading("seated", seated(nozzle, "mount", tee, "c")) < SEATED, [connection("Tee"), connection("Nozzle"), connection("Spare")])
    refused("set_params that breaks the part's own connection", "brokkr_kitbash.set_params", {"object_name": "Tee", "params": "pipe_r=0.06"},
            "'Tee' on 'Tank': socket 'a' (flange, size 0.12) and parent socket 'port_b' (flange, size 0.088)")
    refused("set_params that breaks a child's connection", "brokkr_kitbash.set_params", {"object_name": "Tank", "params": "radius=0.3"},
            "'Tee' on 'Tank': socket 'a' (flange, size 0.088) and parent socket 'port_b' (flange, size 0.12)")
    receipt, report = send("brokkr_kitbash.set_params", object_name="Tee", params="branch=0.4; run=0.6")
    check("set_params on the tee keeps its own seat and moves each nozzle with its socket", receipt["status"] == "accepted" and held(report)
          and reading("seated", seated(tee, "a", tank, "port_b")) < SEATED and reading("seated", seated(nozzle, "mount", tee, "c", 37.0)) < SEATED
          and reading("seated", seated(spare, "mount", tee, "b", -90.0)) < SEATED and holds("Nozzle", "Tee", "mount", "c", 37.0)[0]
          and holds("Spare", "Tee", "mount", "b", -90.0)[0] and R["readings"]["roll"] < ROLL, [receipt["message"], R["readings"]])

    # a strut hangs from one actuator's rod, and a second actuator hangs from the strut by its own rod
    lift = place("Lift", "actuator", location=[4.0, 0.0, 0.0], rotation=[0.2, 0.9, -0.4])              # pivot size 0.054
    strut = place("Strut", "strut", "width=0.09")
    ram = place("Ram", "actuator")
    send("brokkr_kitbash.attach", object_name="Strut", socket="end_a", parent_name="Lift", parent_socket="rod_end", roll=90.0)
    send("brokkr_kitbash.attach", object_name="Ram", socket="rod_end", parent_name="Strut", parent_socket="end_b")
    base = frame(ram, "base")
    receipt, report = send("brokkr_kitbash.set_params", object_name="Ram", params="extension=0.5")
    back = frame(ram, "base")[:3, 3] - base[:3, 3]
    check("extending an actuator that hangs by its rod seats it again: the rod end stays, the body backs off by the travel",
          reading("seated", seated(ram, "rod_end", strut, "end_b", 0.0)) < SEATED and receipt["status"] == "accepted" and held(report)
          and reading("carried", np.abs(back + base[:3, 1] * 0.35).max()) < CARRIED, [receipt["message"], connection("Ram"), back.tolist()])  # a pivot's y is the part's axis
    tip = frame(strut, "end_b")
    receipt, report = send("brokkr_kitbash.set_params", object_name="Lift", params="extension=0.6")
    check("extending the actuator above moves the strut on its rod and the ram below with it", receipt["status"] == "accepted"
          and holds("Strut", "Lift", "end_a", "rod_end", 90.0)[0] and holds("Ram", "Strut", "rod_end", "end_b")[0]
          and reading("seated", seated(strut, "end_a", lift, "rod_end", 90.0)) < SEATED
          and reading("carried", np.abs(frame(strut, "end_b")[:3, 3] - tip[:3, 3] - np.array(lift.matrix_world)[:3, 2] * 0.45).max()) < CARRIED,
          [receipt["message"], connection("Strut"), connection("Ram")])

    # --- a closure: a brace from a second bracket closes on the leg's rod pin ------------------------------------------------------------
    hull = place("Hull", "tank", "radius=0.3; length=1.2", location=[6.0, 0.0, 2.0], rotation=[0.0, math.pi, 0.4])   # lug size 0.09
    upper, lower = place("Upper", "bracket"), place("Lower", "bracket")                                 # pin 0.054, plate 0.09
    send("brokkr_kitbash.attach", object_name="Upper", socket="mount", parent_name="Hull", parent_socket="lug_b")
    send("brokkr_kitbash.attach", object_name="Lower", socket="mount", parent_name="Hull", parent_socket="lug_a", roll=180.0)  # turned half: its pin face looks back at Upper's
    leg, brace, tie = place("Leg", "actuator"), place("Brace", "strut", "width=0.09; length=1.1"), place("Tie", "strut", "width=0.09")
    p1, p2 = frame(upper, "pivot"), frame(lower, "pivot")
    check("a bracket turned half on the next lug pins on the first one's plane, facing it", abs((p2[:3, 3] - p1[:3, 3]) @ p1[:3, 2]) < SEATED
          and np.abs(p1[:3, 2] + p2[:3, 2]).max() < SEATED, [p1.tolist(), p2.tolist()])
    span = {name: core.build(kit["parts"][part], given) for name, part, given in (("leg", "actuator", {}), ("brace", "strut", {"width": 0.09, "length": 1.1}))}
    a = next(s for s in span["leg"].sockets if s["name"] == "rod_end")["matrix"][2, 3] - next(s for s in span["leg"].sockets if s["name"] == "base")["matrix"][2, 3]
    b = next(s for s in span["brace"].sockets if s["name"] == "end_b")["matrix"][2, 3] - next(s for s in span["brace"].sockets if s["name"] == "end_a")["matrix"][2, 3]
    d = float(np.linalg.norm(p2[:3, 3] - p1[:3, 3]))
    corner = math.acos((a * a + d * d - b * b) / (2 * a * d))  # the law of cosines: the angle at the upper pin between the hull and the leg
    knee = p1[:3, 3] + a * (math.cos(corner) * (p2[:3, 3] - p1[:3, 3]) / d + math.sin(corner) * frame(hull, "lug_b")[:3, 2])


    def roll_to(pin, toward):
        """The roll that points a pinned member's axis (its socket's y) from this pin toward a point in the pin's plane."""
        toward = (toward - pin[:3, 3]) / np.linalg.norm(toward - pin[:3, 3])
        return math.degrees(math.atan2(np.cross(pin[:3, 1], toward) @ pin[:3, 2], pin[:3, 1] @ toward))


    def closure_of(name):
        receipt, report = send("brokkr_kitbash.report", object_name=name)
        return report["parts"][0]["closure"] if report else {"error": receipt["message"]}


    def closure_row(name):
        return closure_of(name) or {}


    def without_closures(state):
        return {name: (*row[:3], {k: v for k, v in row[3].items() if not k.startswith("kit_close")}, *row[4:]) for name, row in state[0].items()}, state[1]


    CLOSING = {"object_name": "Brace", "socket": "end_b", "other_name": "Leg", "other_socket": "rod_end"}
    send("brokkr_kitbash.attach", object_name="Leg", socket="base", parent_name="Upper", parent_socket="pivot", roll=roll_to(p1, knee))
    send("brokkr_kitbash.attach", object_name="Brace", socket="end_a", parent_name="Lower", parent_socket="pivot", roll=roll_to(p2, knee) + 1.0)
    apart = core.closure_residual(np.array(leg.matrix_world), next(s for s in span["leg"].sockets if s["name"] == "rod_end"),
                                  np.array(brace.matrix_world), next(s for s in span["brace"].sockets if s["name"] == "end_b"))
    state = scene_state()
    receipt, _ = send("brokkr_kitbash.close", **CLOSING)
    named = re.search(r"Socket 'end_b' of 'Brace' and socket 'rod_end' of 'Leg' stand (\S+) m apart: place them so they meet", str(receipt["message"]))
    check("refused, scene unchanged: close of a brace that stands 1 degree off, naming how far apart the two sockets are", receipt["status"] != "accepted"
          and named and abs(float(named.group(1)) - apart) < 1e-5 and 0.01 < apart < 0.02 and scene_state() == state, [receipt["message"], apart])
    send("brokkr_kitbash.detach", object_name="Brace")
    send("brokkr_kitbash.attach", object_name="Brace", socket="end_a", parent_name="Lower", parent_socket="pivot", roll=roll_to(p2, knee))
    # close-tolerance: the brace moved NUDGE (3.2e-4) off its seat. close accepts up to HELD, 1e-5; least claimed mutant 5e-4 (N2, 50 times
    # HELD); NUDGE is 32 times the one and 0.64 of the other, as for the connection's own check below.
    seat_was = np.array(brace.matrix_basis)[:3, 3]
    send("setObjectTransform", targetObjectName="Brace", location=(seat_was + np.array(lower.matrix_world)[:3, :3].T @ [0.0, 0.0, NUDGE]).tolist())
    state = scene_state()
    receipt, _ = send("brokkr_kitbash.close", **CLOSING)
    named = re.search(r"stand (\S+) m apart", str(receipt["message"]))
    check("refused, scene unchanged: close of a brace moved by NUDGE, which a report would read as not held", receipt["status"] != "accepted" and named
          and abs(reading("close nudged", float(named.group(1))) - NUDGE) < 0.1 * NUDGE and scene_state() == state, receipt["message"])
    send("brokkr_kitbash.set_params", object_name="Brace", params="length=1.1")  # seats it again
    state = scene_state()
    receipt, report = send("brokkr_kitbash.close", **CLOSING)
    check("close states the closure on the brace when its end_b meets the leg's rod pin, and moves nothing", receipt["status"] == "accepted"
          and reading("seated", seated(brace, "end_b", leg, "rod_end")) < SEATED and without_closures(scene_state()) == without_closures(state)
          and (brace["kit_close_socket"], brace["kit_close_to"], brace["kit_close_to_socket"]) == ("end_b", leg, "rod_end")
          and sorted(k for k in brace.keys() if k.startswith("kit_close")) == ["kit_close_socket", "kit_close_to", "kit_close_to_socket"]
          and not [k for k in leg.keys() if k.startswith("kit_close")], [receipt["message"], dict(brace.items())])
    check("close reports the part: its closure holds, and its connection still does", report and report["object"] == "Brace"
          and report["closure"] == {**report["closure"], "to": "Leg", "socket": "end_b", "toSocket": "rod_end", "holds": True}
          and reading("closed", report["closure"]["residual"]) <= 1e-5 and report["closure"]["reason"] is None and held(report) and closure_of("Brace") == report["closure"]
          and closure_of("Leg") is None, report)
    refused("a second closure on a part that states one", "brokkr_kitbash.close",
            {"object_name": "Brace", "socket": "end_b_back", "other_name": "Leg", "other_socket": "rod_end_back"}, "'Brace' already states a closure (its socket 'end_b')")
    refused("close on a socket a closure holds", "brokkr_kitbash.close", {"object_name": "Tie", "socket": "end_a", "other_name": "Leg", "other_socket": "rod_end"},
            "Socket 'rod_end' of 'Leg' is occupied (by 'Brace')")
    refused("close on the closing socket itself", "brokkr_kitbash.close", {"object_name": "Tie", "socket": "end_a", "other_name": "Brace", "other_socket": "end_b"},
            "Socket 'end_b' of 'Brace' is occupied (by 'Leg')")
    refused("close on a socket a part is attached by", "brokkr_kitbash.close", {"object_name": "Tie", "socket": "end_a", "other_name": "Leg", "other_socket": "base"},
            "Socket 'base' of 'Leg' is occupied (by 'Upper')")
    refused("close by a socket a part is attached by", "brokkr_kitbash.close", {"object_name": "Leg", "socket": "base", "other_name": "Tie", "other_socket": "end_a"},
            "Socket 'base' of 'Leg' is occupied (by 'Upper')")
    refused("attach onto a socket a closure holds", "brokkr_kitbash.attach", {"object_name": "Tie", "socket": "end_a", "parent_name": "Leg", "parent_socket": "rod_end"},
            "Socket 'rod_end' of 'Leg' is occupied (by 'Brace')")
    refused("attach onto the closing socket", "brokkr_kitbash.attach", {"object_name": "Tie", "socket": "end_a", "parent_name": "Brace", "parent_socket": "end_b"},
            "Socket 'end_b' of 'Brace' is occupied (by 'Leg')")
    refused("close of a part on itself", "brokkr_kitbash.close", {"object_name": "Tie", "socket": "end_a", "other_name": "Tie", "other_socket": "end_b"}, "'Tie' cannot close on itself")
    refused("close of sockets that may not mate", "brokkr_kitbash.close", {"object_name": "Tie", "socket": "end_a", "other_name": "Hull", "other_socket": "lug_a_back"},
            "'Tie' closing on 'Hull': socket 'end_a' (pivot, size 0.054) and parent socket 'lug_a_back' (mount, size 0.09) are of different types")
    refused("close of two sockets that are apart", "brokkr_kitbash.close", {"object_name": "Tie", "socket": "end_a", "other_name": "Leg", "other_socket": "rod_end_back"}, "m apart: place them so they meet")
    refused("close on a mesh that is not a kit part", "brokkr_kitbash.close", {"object_name": "Tie", "socket": "end_a", "other_name": "Plain", "other_socket": "a"}, "'Plain' is not a kit part")
    refused("close of a socket the part does not have", "brokkr_kitbash.close", {"object_name": "Tie", "socket": "end_c", "other_name": "Leg", "other_socket": "rod_end_back"},
            "part 'strut' has no socket 'end_c'")
    was = np.array(brace.matrix_world)
    receipt, report = send("brokkr_kitbash.set_params", object_name="Leg", params="extension=0.3")
    found = closure_row("Brace")
    check("set_params that moves the leg's rod pin is accepted and moves no brace: the closure reads holds false with the rod's travel, here and in the report's closures",
          receipt["status"] == "accepted" and report and report["closures"] == [{"part": "Brace", "to": "Leg", "holds": False}] and report["closure"] is None
          and found["holds"] is False and 0.05 < found["residual"] <= 0.15 + 1e-5 and np.array_equal(np.array(brace.matrix_world), was)
          and holds("Brace", "Lower", "end_a", "pivot", connection("Brace")["roll"])[0], [receipt["message"], report and report.get("closures"), found])
    receipt, report = send("brokkr_kitbash.set_params", object_name="Leg", params="extension=0.15")
    check("and with the rod back the closure holds again: it is read from where the parts stand, not stored", receipt["status"] == "accepted"
          and report["closures"] == [{"part": "Brace", "to": "Leg", "holds": True}] and closure_row("Brace").get("holds") is True, [report and report.get("closures"), closure_of("Brace")])
    # closures-omitted: a second closure, named to sort first, far from the leg; then a receipt with room for one row. Mutant N5 (never
    # omit) lists two rows; rows by name alone would keep Aa_Loose and drop the one this call opened.
    anchor, loose = place("Aa_Anchor", "strut", "width=0.09", location=[0.0, -20.0, 0.0]), place("Aa_Loose", "strut", "width=0.09")
    meet = Matrix((np.array(anchor.matrix_world) @ core.mate(next(s for s in core.build(kit["parts"]["strut"], {"width": 0.09}).sockets if s["name"] == "end_b"),
                                                              next(s for s in core.build(kit["parts"]["strut"], {"width": 0.09}).sockets if s["name"] == "end_a"), 40.0)).tolist())
    send("setObjectTransform", targetObjectName="Aa_Loose", location=list(meet.translation), rotationEuler=list(meet.to_euler("XYZ")))
    receipt, report = send("brokkr_kitbash.close", object_name="Aa_Loose", socket="end_a", other_name="Aa_Anchor", other_socket="end_b")
    check("a loose part placed to meet a socket closes on it", receipt["status"] == "accepted" and report and report["closure"]["holds"] is True, [receipt["message"], report and report["closure"]])
    receipt, report = send("brokkr_kitbash.set_params", object_name="Leg", params="extension=0.3")
    ROWS = [{"part": "Brace", "to": "Leg", "holds": False}, {"part": "Aa_Loose", "to": "Aa_Anchor", "holds": True}]
    check("set_params lists the closures its own part is an end of first, then the rest", receipt["status"] == "accepted" and report["closures"] == ROWS
          and "closuresOmitted" not in report, report and report.get("closures"))
    addon = sys.modules["brokkr_kitbash"]
    limit = addon.REPORT_LIMIT
    addon.REPORT_LIMIT = len(json.dumps({k: v for k, v in report.items() if k != "closures"}, separators=(",", ":"))) + 40 + len(json.dumps(ROWS[0], separators=(",", ":"))) + 1
    receipt, report = send("brokkr_kitbash.set_params", object_name="Leg", params="extension=0.3")
    addon.REPORT_LIMIT = limit
    check("with room for one row in the receipt, set_params keeps the closure it opened and counts the other in closuresOmitted", receipt["status"] == "accepted"
          and report["closures"] == ROWS[:1] and report.get("closuresOmitted") == 1 and np.array_equal(np.array(brace.matrix_world), was), report and [report.get("closures"), report.get("closuresOmitted")])
    receipt, report = send("brokkr_kitbash.set_params", object_name="Aa_Anchor", params="length=0.9")
    check("and a closure another part's set_params opened comes before one that holds", receipt["status"] == "accepted"
          and report["closures"] == [{"part": "Aa_Loose", "to": "Aa_Anchor", "holds": False}, {"part": "Brace", "to": "Leg", "holds": False}], report and report.get("closures"))
    send("brokkr_kitbash.detach", object_name="Aa_Loose")
    send("brokkr_kitbash.set_params", object_name="Leg", params="extension=0.15")
    leg.scale = (1.0001, 1.0, 1.0)
    bpy.context.view_layer.update()
    found = closure_row("Brace")
    leg.scale = (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()
    check("a closure on a part scaled by hand reads broken, naming the part and why, not gone", found.get("to") == "Leg" and found.get("holds") is False and found.get("residual") is None
          and "'Leg' is scaled, mirrored or sheared" in str(found.get("reason")) and closure_row("Brace").get("holds") is True, found)
    twin = brace.copy()  # as Shift-D leaves it: a second part stating the same closure
    twin.data = brace.data.copy()
    twin.name = "Brace_twin"
    bpy.context.scene.collection.objects.link(twin)
    found, other = closure_row("Brace"), closure_row("Brace_twin")
    check("two parts that state a closure on one socket both read not held, each naming the other", found.get("holds") is False and other.get("holds") is False
          and "is also closed on by 'Brace_twin'" in str(found.get("reason")) and "is also closed on by 'Brace'" in str(other.get("reason")), [found, other])
    tie["keeper"] = twin  # something still points at the copy, so Delete leaves it in the file with its closure properties
    with bpy.context.temp_override(selected_objects=[twin], active_object=twin):
        bpy.ops.object.delete()
    check("and with the copy deleted the closure holds again, though the copy is still in the file stating its own", closure_row("Brace").get("holds") is True
          and bpy.data.objects.get("Brace_twin") is not None and "kit_close_to" in bpy.data.objects["Brace_twin"], closure_of("Brace"))
    del tie["keeper"]
    bpy.data.objects.remove(bpy.data.objects["Brace_twin"])
    refused("set_params on the part a closure names, to a size its pin no longer mates", "brokkr_kitbash.set_params", {"object_name": "Leg", "params": "body_r=0.07"},
            "'Brace' closing on 'Leg': socket 'end_b' (pivot, size 0.054) and parent socket 'rod_end' (pivot, size 0.063)")
    refused("set_params on the closing part, to a size its pin no longer mates", "brokkr_kitbash.set_params", {"object_name": "Brace", "params": "width=0.1"},
            "'Brace' closing on 'Leg': socket 'end_b' (pivot, size 0.06) and parent socket 'rod_end' (pivot, size 0.054)")
    receipt, report = send("brokkr_kitbash.set_params", object_name="Brace", params="length=1.0")
    check("set_params on the closing part that keeps its pin size is accepted and lists its own closure: a brace 0.1 shorter stops 0.1 short of the rod pin",
          receipt["status"] == "accepted" and report["closures"] == [{"part": "Brace", "to": "Leg", "holds": False}] and report["closure"]["holds"] is False
          and held(report) and 0.1 / math.sqrt(3) - 1e-5 <= report["closure"]["residual"] <= 0.1 + 1e-5, [receipt["message"], report and report["closure"]])
    send("brokkr_kitbash.set_params", object_name="Brace", params="length=1.1")
    before = np.array(brace.matrix_world)
    receipt, report = send("brokkr_kitbash.detach", object_name="Brace")
    check("detach clears the brace's closure with its connection, and it stays where it stood", receipt["status"] == "accepted" and report and report["closure"] is None
          and report["connection"] is None and not [k for k in brace.keys() if k.startswith(("kit_close", "kit_socket", "kit_parent", "kit_roll"))] and brace.parent is None
          and reading("kept", np.abs(np.array(brace.matrix_world) - before).max()) < KEPT, [receipt["message"], dict(brace.items())])
    receipt, report = send("brokkr_kitbash.close", **CLOSING)
    check("a loose part that meets a socket may state a closure too", receipt["status"] == "accepted" and report and report["closure"]["holds"] is True and report["connection"] is None, receipt["message"])
    leg.name = "Shin"
    found = closure_row("Brace")
    check("a closure follows its other part through a rename", found.get("to") == "Shin" and found.get("holds") is True, found)
    leg.name = "Leg"
    send("brokkr_kitbash.detach", object_name="Leg")
    homes = list(leg.users_collection)
    for home in homes:
        home.objects.unlink(leg)
    found = closure_row("Brace")
    check("a closure on a part unlinked from every collection reads to null, holds false, with the reason", found.get("to", 0) is None and found.get("holds") is False
          and "gone" in str(found.get("reason")) and "Leg" in bpy.data.objects, found)
    for home in homes:
        home.objects.link(leg)
    check("and holds again once the part is linked back", closure_row("Brace").get("holds") is True, closure_of("Brace"))
    with bpy.context.temp_override(selected_objects=[leg], active_object=leg):
        bpy.ops.object.delete()  # the ordinary Delete: the closure's pointer keeps the object in the file as an orphan
    found = closure_row("Brace")
    check("a closure on a part deleted with the Delete operator reads to null, holds false, though the object is still in the file", found.get("to", 0) is None
          and found.get("holds") is False and found.get("residual", 0) is None and bpy.data.objects.get("Leg") is not None and brace.get("kit_close_to") is not None, [found, list(bpy.data.objects.keys())])
    refused("close onto a deleted part that is still in the file", "brokkr_kitbash.close",
            {"object_name": "Tie", "socket": "end_a", "other_name": "Leg", "other_socket": "rod_end_back"}, "'Leg' is in no collection")
    if "Leg" in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects["Leg"])
    found = closure_row("Brace")
    receipt, report = send("brokkr_kitbash.set_params", object_name="Brace", params="length=1.0")
    check("a closure whose other part is gone reads to null and holds false, and set_params on the closing part still works", found and found == {**found, "to": None, "residual": None, "holds": False}
          and found.get("toSocket") == "rod_end" and receipt["status"] == "accepted" and report["closures"] == [{"part": "Brace", "to": None, "holds": False}], [found, receipt["message"]])
    before = np.array(brace.matrix_world)
    receipt, report = send("brokkr_kitbash.detach", object_name="Brace")
    check("detach of a part that states only a closure clears it and leaves the part where it stood", receipt["status"] == "accepted" and report["closure"] is None
          and not [k for k in brace.keys() if k.startswith("kit_close")] and np.array_equal(np.array(brace.matrix_world), before), [receipt["message"], dict(brace.items())])
    receipt, report = send("brokkr_kitbash.attach", object_name="Tie", socket="end_a", parent_name="Brace", parent_socket="end_b")
    check("and the socket the closure held is free again", receipt["status"] == "accepted" and held(report), receipt["message"])

    # --- drift and detach ---------------------------------------------------------------------------------------------------------
    send("setObjectTransform", targetObjectName="Nozzle", location=[0.25, 0.0, 0.0])
    found = connection("Nozzle") or {}
    check("setObjectTransform on an attached child shows in its report: holds false, with the residual", found.get("holds") is False and found["parent"] == "Tee"
          and found["residual"] > 0.1, found)
    refused("attach of a drifted child, which still has its parent", "brokkr_kitbash.attach",
            {"object_name": "Nozzle", "socket": "mount", "parent_name": "Tee", "parent_socket": "c"}, "'Nozzle' has a parent, 'Tee'")
    send("brokkr_kitbash.set_params", object_name="Tee", params="run=0.6")
    check("set_params on its parent seats it again", holds("Nozzle", "Tee", "mount", "c", 37.0)[0] and reading("seated", seated(nozzle, "mount", tee, "c", 37.0)) < SEATED,
          connection("Nozzle"))
    send("setObjectTransform", targetObjectName="Nozzle", rotationEuler=[0.0, 0.5, 0.0])
    drifted = connection("Nozzle") or {}
    send("brokkr_kitbash.set_params", object_name="Nozzle", params="exit_r=0.3")
    check("set_params on the drifted child itself seats it again", drifted.get("holds") is False and holds("Nozzle", "Tee", "mount", "c", 37.0)[0]
          and reading("seated", seated(nozzle, "mount", tee, "c", 37.0)) < SEATED, [drifted, connection("Nozzle")])
    nozzle.matrix_parent_inverse = nozzle.matrix_basis.inverted()  # as parenting by hand in the viewport leaves it; the basis below keeps the nozzle where it is
    nozzle.matrix_basis = nozzle.matrix_basis @ nozzle.matrix_basis
    bpy.context.view_layer.update()
    found = connection("Nozzle") or {}
    check("a parent inverse that is not the identity does not hold, wherever the child stands", found.get("holds") is False and found["residual"] <= 1e-5
          and seated(nozzle, "mount", tee, "c") < SEATED, found)
    send("brokkr_kitbash.set_params", object_name="Tee", params="run=0.6")
    check("and set_params on the parent writes the identity back", holds("Nozzle", "Tee", "mount", "c", 37.0)[0]
          and np.array_equal(np.array(nozzle.matrix_parent_inverse), np.eye(4)), connection("Nozzle"))
    push = np.array(tee.matrix_world)[:3, :3].T @ [NUDGE, 0.0, 0.0]  # NUDGE along the world's x, in the tee's frame
    send("setObjectTransform", targetObjectName="Nozzle", location=(np.array(nozzle.matrix_basis)[:3, 3] + push).tolist())
    found = connection("Nozzle") or {}
    check("a child moved by NUDGE does not hold, and its residual is the move", found.get("holds") is False
          and abs(reading("nudged", found.get("residual") or 0.0) - NUDGE) < 0.1 * NUDGE, found)
    send("brokkr_kitbash.set_params", object_name="Tee", params="run=0.6")
    check("and set_params on its parent seats it again", holds("Nozzle", "Tee", "mount", "c", 37.0)[0], connection("Nozzle"))
    for written in (float("nan"), "x"):  # a kit_roll nobody's attach wrote
        nozzle["kit_roll"] = written
        found = connection("Nozzle") or {}
        check(f"a kit_roll of {written!r} reports roll null and does not hold", found.get("roll", 0.0) is None and found.get("holds") is False
              and found.get("residual", 0.0) is None and found.get("parent") == "Tee", found)
        refused(f"set_params on a child whose kit_roll is {written!r}", "brokkr_kitbash.set_params", {"object_name": "Nozzle", "params": "exit_r=0.3"},
                "'Nozzle' on 'Tee': its kit_roll is not a number: detach it and attach it again")
        refused(f"set_params on the parent of a child whose kit_roll is {written!r}", "brokkr_kitbash.set_params", {"object_name": "Tee", "params": "run=0.6"},
                "'Nozzle' on 'Tee': its kit_roll is not a number")
    receipt, report = send("brokkr_kitbash.detach", object_name="Nozzle")
    check("detach clears a roll that is not a number", receipt["status"] == "accepted" and nozzle.parent is None and report and report["connection"] is None
          and "kit_roll" not in nozzle, [receipt["message"], dict(nozzle.items())])
    receipt, report = send("brokkr_kitbash.attach", object_name="Nozzle", socket="mount", parent_name="Tee", parent_socket="c", roll=37.0)
    check("and the nozzle attaches again", receipt["status"] == "accepted" and held(report) and holds("Nozzle", "Tee", "mount", "c", 37.0)[0], connection("Nozzle"))
    send("setObjectParent", targetObjectName="Spare", parentObjectName="")
    found = connection("Spare")
    check("setObjectParent clearing an attached child's parent shows as a connection with no parent", found and found == {**found, "parent": None, "holds": False, "residual": None}, found)
    refused("set_params on a part whose connection has no parent", "brokkr_kitbash.set_params", {"object_name": "Spare", "params": "exit_r=0.3"},
            "'Spare' states a connection and has no parent")
    send("setObjectParent", targetObjectName="Spare", parentObjectName="Plain")
    found = connection("Spare") or {}
    refused("set_params on a part parented to something that is not a kit part", "brokkr_kitbash.set_params", {"object_name": "Spare", "params": "exit_r=0.3"},
            "'Plain' is not a kit part")
    receipt, report = send("brokkr_kitbash.detach", object_name="Spare")
    check("detach clears what is left of it", found.get("holds") is False and found.get("parent") == "Plain" and receipt["status"] == "accepted" and spare.parent is None
          and report and report["connection"] is None and not [k for k in spare.keys() if k in ("kit_socket", "kit_parent_socket", "kit_roll")], [found, report])

    before = {name: np.array(bpy.data.objects[name].matrix_world) for name in ("Tee", "Nozzle")}
    receipt, report = send("brokkr_kitbash.detach", object_name="Tee")
    check("detach leaves the tee where it stood, with no parent and no connection", receipt["status"] == "accepted" and tee.parent is None
          and report and report["connection"] is None and sorted(k for k in tee.keys() if k.startswith("kit_")) == ["kit_kit", "kit_params", "kit_part"]
          and reading("kept", max(np.abs(np.array(bpy.data.objects[n].matrix_world) - before[n]).max() for n in before)) < KEPT, [receipt["message"], R["readings"]])
    check("and the nozzle stays attached to the tee", nozzle.parent == tee and holds("Nozzle", "Tee", "mount", "c", 37.0)[0], connection("Nozzle"))
    send("brokkr_kitbash.attach", object_name="Tee", socket="b", parent_name="Tank", parent_socket="port_a", roll=180.0)
    check("the freed tee attaches by another socket to the tank's other port", holds("Tee", "Tank", "b", "port_a", 180.0)[0]
          and reading("seated", seated(tee, "b", tank, "port_a", 180.0)) < SEATED and R["readings"]["roll"] < ROLL, connection("Tee"))

    # --- boolean: the tank, with two material slots -----------------------------------------------------------------------------------
    send("assignMaterial", targetObjectName="Tank", materialName="Tank Paint", color=[0.35, 0.35, 0.35])
    send("assignMaterial", targetObjectName="Tank", materialName="Strap Steel", color=[0.2, 0.2, 0.2])
    tank_built = core.build(kit["parts"]["tank"], json.loads(tank["kit_params"]))
    STRAPS = 1  # the tank's second shape: the repeat of two straps
    tank.data.polygons.foreach_set("material_index", np.where(tank_built.shape == STRAPS, 1, 0).astype(np.int32))
    side = np.array(tank.matrix_world) @ [0.0, -0.22, 0.4564, 1.0]  # under the barrel at the lower cradle: cradle, pad, strap and wall
    send("createObject", objectType="MESH", name="Box", location=side[:3].tolist(), size=0.3)
    box = bpy.data.objects["Box"]
    box_was = (box.hide_render, box.hide_viewport, len(box.data.polygons), [m.name for m in box.modifiers], box.parent)
    raw = measure(tank.data)
    receipt, cut = send("brokkr_kitbash.boolean", object_name="Tank", cutter="Box")
    modifier = tank.modifiers.get("Kit Difference")
    check("boolean adds one Boolean modifier above the Bevel: Exact, self-intersection on, difference, over a collection that holds the cutter and is in no scene",
          receipt["status"] == "accepted" and [m.name for m in tank.modifiers] == ["Kit Difference", "Kit Bevel"] and modifier is not None and modifier.type == "BOOLEAN"
          and (modifier.solver, modifier.use_self, modifier.operation, modifier.operand_type, modifier.object) == ("EXACT", True, "DIFFERENCE", "COLLECTION", None)
          and modifier.collection.objects[:] == [box] and modifier.collection.name == "Tank difference"
          and not any(modifier.collection in c.children_recursive for c in [s.collection for s in bpy.data.scenes]),
          [receipt["message"], [m.name for m in tank.modifiers]])
    shown, shown_slots = evaluated(tank)
    check("boolean reports the evaluated mesh, with less volume than the uncut tank and no non-manifold edge", cut and cut["evaluated"] == shown
          and CUT < reading("cut", cut["evaluated"]["volume"]) < raw["volume"] - 0.005 and cut["evaluated"]["nonManifoldEdges"] == 0
          and int(np.count_nonzero(tank_built.shape == STRAPS)) == 2 * 4 * 24
          and cut["booleans"] == [{"cutter": "Box", "operation": "DIFFERENCE"}] and cut["faces"] == len(tank.data.polygons) == raw["faces"],
          [cut and cut["evaluated"], shown, raw])
    R["tank"] = {"raw": raw, "cut": cut and cut["evaluated"]}
    check("the cut tank shows the tank's two material slots and no other", shown_slots == ["Tank Paint", "Strap Steel"] and modifier is not None and modifier.material_mode == "TRANSFER", shown_slots)
    check("boolean leaves the cutter as it was", (box.hide_render, box.hide_viewport, len(box.data.polygons), [m.name for m in box.modifiers], box.parent) == box_was
          and "kit_part" not in box and bpy.context.scene.collection in box.users_collection, box_was)
    refused("a cutter that already cuts the part", "brokkr_kitbash.boolean", {"object_name": "Tank", "cutter": "Box", "operation": "UNION"},
            "'Box' already cuts 'Tank' (its Kit Difference modifier's collection)")
    refused("the part as its own cutter", "brokkr_kitbash.boolean", {"object_name": "Tank", "cutter": "Tank"}, "cannot cut itself")
    refused("a cutter that does not exist", "brokkr_kitbash.boolean", {"object_name": "Tank", "cutter": "Nothing"}, "No mesh object named 'Nothing'")
    send("createObject", objectType="EMPTY", name="Marker")
    refused("a cutter that is not a mesh", "brokkr_kitbash.boolean", {"object_name": "Tank", "cutter": "Marker"}, "No mesh object named 'Marker'")
    receipt, report = send("brokkr_kitbash.set_params", object_name="Tank", params="segments=16")
    resized, _ = evaluated(tank)
    check("set_params on the cut tank rebuilds it under the live Boolean, and the tee stays on its port", receipt["status"] == "accepted"
          and [m.name for m in tank.modifiers] == ["Kit Difference", "Kit Bevel"] and tank.modifiers["Kit Difference"].collection.objects[:] == [box]
          and len(tank.data.polygons) == len(core.build(kit["parts"]["tank"], report["params"]).counts) != raw["faces"]
          and CUT < resized["volume"] < measure(tank.data)["volume"] - 0.005 and holds("Tee", "Tank", "b", "port_a", 180.0)[0], [receipt["message"], resized])

    # --- freeze and thaw ----------------------------------------------------------------------------------------------------------
    THAW = "thaw it first"
    refused("freeze on a mesh with no modifiers", "brokkr_kitbash.freeze", {"object_name": "Plain"}, "'Plain' has no modifiers to freeze")
    refused("thaw on a live part", "brokkr_kitbash.thaw", {"object_name": "Tank"}, "'Tank' is not frozen")
    tank.modifiers["Kit Bevel"].show_render = False
    refused("freeze on a part with a modifier already off names it", "brokkr_kitbash.freeze", {"object_name": "Tank"}, "'Tank' has Kit Bevel off in viewports or renders")
    tank.modifiers["Kit Bevel"].show_render = True
    slots = [s.material and s.material.name for s in tank.material_slots]
    shown, shown_slots = evaluated(tank)
    index = np.zeros(len(tank.data.polygons), dtype=np.int32)
    tank.data.polygons.foreach_get("material_index", index)
    mesh_name, live_faces, meshes, collections = tank.data.name, len(tank.data.polygons), len(bpy.data.meshes), len(bpy.data.collections)
    sockets_before = send("brokkr_kitbash.report", object_name="Tank")[1]["parts"][0]["sockets"]
    receipt, frozen = send("brokkr_kitbash.freeze", object_name="Tank")
    after = np.zeros(len(tank.data.polygons), dtype=np.int32)
    tank.data.polygons.foreach_get("material_index", after)
    facts = frozen and frozen["evaluated"]
    check("freeze makes the evaluated mesh the tank's mesh: the same faces, volume and non-manifold edges, and the tank still evaluates to them",
          receipt["status"] == "accepted" and facts == shown == measure(tank.data) == evaluated(tank)[0] and tank.data.name == "Tank frozen"
          and len(bpy.data.meshes) == meshes + 1, [receipt["message"], facts, shown])
    check("freeze holds the live mesh in kit_frozen and keeps the stack, off, with its collection and cutter", frozen and frozen["frozen"] is True and frozen["faces"] == live_faces
          and tank["kit_frozen"].name == mesh_name and len(tank["kit_frozen"].polygons) == live_faces and stack(tank) == frozen["modifiers"] == ["Kit Difference", "Kit Bevel"]
          and not any(m.show_viewport or m.show_render for m in tank.modifiers) and tank.modifiers["Kit Difference"].collection.objects[:] == [box]
          and frozen["booleans"] == [{"cutter": "Box", "operation": "DIFFERENCE"}] and len(bpy.data.collections) == collections and "Box" in bpy.context.scene.objects,
          [frozen, [(m.name, m.show_viewport, m.show_render) for m in tank.modifiers]])
    check("freeze keeps the material slots exactly, and faces of both materials", slots == shown_slots == ["Tank Paint", "Strap Steel"]
          and [s.material and s.material.name for s in tank.material_slots] == slots and [m and m.name for m in tank.data.materials] == slots
          and index.max() == 1 and sorted(set(after.tolist())) == [0, 1], [slots, [m and m.name for m in tank.data.materials], sorted(set(after.tolist()))])
    check("a frozen part keeps what it is", frozen and tank["kit_part"] == "tank" and json.loads(tank["kit_params"])["segments"] == 16 and frozen["part"] == "tank", dict(tank.items()))
    RAY = {"origin": [0.0, 0.0, 3.0], "direction": [0.0, 0.0, -1.0], "up": [0.0, 1.0, 0.0]}
    refused("set_params on a frozen part", "brokkr_kitbash.set_params", {"object_name": "Tank", "params": "length=1.0"}, THAW)
    refused("boolean on a frozen part", "brokkr_kitbash.boolean", {"object_name": "Tank", "cutter": "Plain"}, THAW)
    refused("cut on a frozen part", "brokkr_kitbash.cut", {"object_name": "Tank", "cutter_name": "Late", "part": "box", "origin_x": 0.0, "origin_y": 0.0, "origin_z": 3.0,
                                                         "direction_x": 0.0, "direction_y": 0.0, "direction_z": -1.0, "up_y": 1.0, "up_z": 0.0}, THAW)
    refused("cut_many on a frozen part", "brokkr_kitbash.cut_many", {"object_name": "Tank", "cuts": json.dumps([{"name": "Late", "part": "box", **RAY}])}, THAW)
    refused("freeze on a frozen part", "brokkr_kitbash.freeze", {"object_name": "Tank"}, THAW)
    receipt, report = send("brokkr_kitbash.report", object_name="Tank")
    check("a frozen part still reports its sockets where its params put them, and what is attached to it still holds", report and report["parts"][0]["frozen"] is True
          and report["parts"][0]["sockets"] == sockets_before and report["parts"][0]["faces"] == live_faces != shown["faces"] and report["parts"][0]["evaluated"] == {"faces": shown["faces"]}
          and "dirty" not in report["parts"][0] and holds("Tee", "Tank", "b", "port_a", 180.0)[0]
          and holds("Nozzle", "Tee", "mount", "c", 37.0)[0], report)
    receipt, report = send("brokkr_kitbash.attach", object_name="Radiator", socket="base", parent_name="Tank", parent_socket="saddle")
    check("a new part attaches to a frozen one", receipt["status"] == "accepted" and held(report)
          and reading("seated", seated(radiator, "base", tank, "saddle", 0.0)) < SEATED, receipt["message"])
    receipt, chilled = send("brokkr_kitbash.freeze", object_name="Tee")
    receipt, report = send("brokkr_kitbash.roll", object_name="Tee", roll=90.0)
    check("a frozen child rolls where it hangs on a frozen parent, and what hangs on it follows", receipt["status"] == "accepted" and chilled and chilled["frozen"] is True
          and holds("Tee", "Tank", "b", "port_a", 90.0)[0] and reading("seated", seated(tee, "b", tank, "port_a", 90.0)) < SEATED
          and holds("Nozzle", "Tee", "mount", "c", 37.0)[0], [receipt["message"], connection("Tee")])
    send("brokkr_kitbash.roll", object_name="Tee", roll=180.0)
    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    check("the held live mesh survives a purge of orphans", bpy.data.meshes.get(mesh_name) is not None and tank["kit_frozen"] == bpy.data.meshes[mesh_name]
          and len(tank["kit_frozen"].polygons) == live_faces, sorted(m.name for m in bpy.data.meshes))
    # kit_* belongs to the kit: the bridge's property setter refuses it, so kit_frozen keeps its one writer
    for name in ("kit_frozen", "customProperties.kit_frozen", "kit_roll", "kit_anything"):
        refused(f"setObjectCustomProperty on {name}", "setObjectCustomProperty", {"targetObjectName": "Tank", "propertyName": name, "value": "oops"}, "is brokkr_kitbash's own state (kit_*)")
    # a modifier shown again by hand on a frozen part: the report says dirty, not frozen, and an export that applies modifiers refuses it
    tank.modifiers["Kit Bevel"].show_viewport = True
    dirty = send("brokkr_kitbash.report", object_name="Tank")[1]["parts"][0]
    check("a frozen part with a modifier shown again reports dirty with the modifier, and not frozen", dirty["frozen"] is False and dirty["dirty"] == ["Kit Bevel"]
          and dirty["faces"] == live_faces, dirty)
    for label, fields in (("the scene", {}), ("the part by name", {"selection": ["Tank"]})):
        refused(f"exportGltf applying modifiers over a dirty frozen part: {label}", "exportGltf", {"filepath": "dirty.glb", "applyModifiers": True, **fields},
                "Tank: frozen (brokkr_kitbash.freeze) with a modifier shown again")
    refused("set_params on a dirty frozen part, named dirty as its report names it", "brokkr_kitbash.set_params", {"object_name": "Tank", "params": "length=1.0"},
            "'Tank' is frozen and dirty (Kit Bevel shown again), and setting params of it needs its live mesh and modifiers: thaw it first")
    tank.modifiers["Kit Bevel"].show_viewport = False
    tank.modifiers["Kit Bevel"].show_render = True  # shown in renders only: dirty by the same rule, in the report and at the export
    check("a frozen part with a modifier shown in renders only reports dirty", send("brokkr_kitbash.report", object_name="Tank")[1]["parts"][0].get("dirty") == ["Kit Bevel"])
    refused("exportGltf applying modifiers over a frozen part dirty in renders only", "exportGltf", {"filepath": "dirty.glb", "applyModifiers": True, "selection": ["Tank"]},
            "Tank: frozen (brokkr_kitbash.freeze) with a modifier shown again")
    tank.modifiers["Kit Bevel"].show_render = False
    check("with the modifier hidden again the part reports frozen; the refused exports wrote nothing", "dirty" not in send("brokkr_kitbash.report", object_name="Tank")[1]["parts"][0]
          and send("brokkr_kitbash.report", object_name="Tank")[1]["parts"][0]["frozen"] is True and not (WORK / "dirty.glb").exists(), sorted(p.name for p in WORK.iterdir()))
    for name in ("Tee", "Tank"):
        receipt, thawed = send("brokkr_kitbash.thaw", object_name=name)
    check("thaw puts the live mesh back, turns every modifier on and removes the frozen mesh", receipt["status"] == "accepted" and tank.data.name == mesh_name and "kit_frozen" not in tank
          and thawed == {"object": "Tank", "frozen": False, "modifiers": ["Kit Difference", "Kit Bevel"], "faces": live_faces} and stack(tank) == ["Kit Difference", "Kit Bevel"]
          and all(m.show_viewport and m.show_render for m in tank.modifiers) and "Tank frozen" not in bpy.data.meshes and "kit_frozen" not in tee
          and len(bpy.data.collections) == collections and not tank.data.use_fake_user and "kit_kept" not in tank.data and tank.data.users == 1,
          [receipt["message"], thawed, sorted(m.name for m in bpy.data.meshes), tank.data.users])
    check("the thawed tank evaluates to what it did before freeze, and reports frozen false", evaluated(tank)[0] == shown
          and send("brokkr_kitbash.report", object_name="Tank")[1]["parts"][0]["frozen"] is False, [evaluated(tank)[0], shown])
    lost = place("Lost", "plate", location=[0.0, -24.0, 0.0])
    lost_mesh = lost.data.name
    send("brokkr_kitbash.freeze", object_name="Lost")
    lost["kit_frozen"] = "oops"  # by hand: no action writes it. The live mesh has lost its one real user
    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    check("a live mesh whose kit_frozen was overwritten by hand survives a purge of orphans", lost_mesh in bpy.data.meshes and bpy.data.meshes[lost_mesh].use_fake_user,
          sorted(m.name for m in bpy.data.meshes))
    refused("thaw on a frozen part whose kit_frozen was overwritten names the kept mesh", "brokkr_kitbash.thaw", {"object_name": "Lost"},
            f"its kit_frozen no longer points at a mesh: freeze kept its live mesh {lost_mesh!r}. Point kit_frozen back at it by hand")
    lost["kit_frozen"] = bpy.data.meshes[lost_mesh]  # the way back, by hand, that the refusal names
    receipt, _ = send("brokkr_kitbash.thaw", object_name="Lost")
    check("and with the kept mesh put back in kit_frozen it thaws", receipt["status"] == "accepted" and lost.data.name == lost_mesh and not lost.data.use_fake_user, receipt["message"])
    send("brokkr_kitbash.freeze", object_name="Lost")
    bpy.data.meshes.remove(lost["kit_frozen"])
    refused("thaw on a frozen part whose held mesh was removed", "brokkr_kitbash.thaw", {"object_name": "Lost"}, "no kept live mesh names the mesh it carries: there is nothing to thaw to")

    # --- the frozen state has one writer, hold: what it does when the holder goes, by an action or by hand, and what an import may not bring ---
    def purge():
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

    def saved_meshes(name):
        """The meshes a save writes, read from the file: a save and reload keeps these and no others."""
        bpy.ops.wm.save_as_mainfile(filepath=str(WORK / name), copy=True)
        with bpy.data.libraries.load(str(WORK / name)) as (source, _):
            return sorted(source.meshes)

    def kept_state(name):
        mesh = bpy.data.meshes.get(name)
        return mesh and [mesh.use_fake_user, getattr(mesh.get("kit_kept"), "name", mesh.get("kit_kept"))]

    target.configure_action_dirs(str(WORK), str(WORK))
    gone = place("Gone", "plate", location=[0.0, -27.0, 0.0])
    gone_mesh = gone.data.name
    send("brokkr_kitbash.freeze", object_name="Gone")
    receipt, _ = send("exportGltf", filepath="gone_applied.glb", applyModifiers=True, selection=["Gone"])
    send("brokkr_kitbash.thaw", object_name="Gone")
    check("thaw after an export that applied modifiers leaves no frozen mesh behind", receipt["status"] == "accepted" and "Gone frozen" not in bpy.data.meshes
          and gone.data.name == gone_mesh, [receipt["message"], sorted(m.name for m in bpy.data.meshes)])
    send("brokkr_kitbash.freeze", object_name="Gone")
    check("freeze gives the live mesh a fake user and kit_kept, a pointer to the frozen mesh; a save writes both", kept_state(gone_mesh) == [True, "Gone frozen"]
          and {gone_mesh, "Gone frozen"} <= set(saved_meshes("held.blend")), kept_state(gone_mesh))
    receipt, _ = send("exportGltf", filepath="gone.glb", applyModifiers=False, extras=True, selection=["Gone"])
    exported = receipt["status"]
    receipt, _ = send("deleteObject", targetObjectName="Gone")
    purge()
    check("deleteObject on a frozen object releases its live mesh: a purge takes it and the frozen mesh", receipt["status"] == "accepted" and exported == "accepted"
          and gone_mesh not in bpy.data.meshes and "Gone frozen" not in bpy.data.meshes, [kept_state(gone_mesh), sorted(m.name for m in bpy.data.meshes)])
    receipt, _ = send("importGltf", filepath="gone.glb")
    back = bpy.data.objects.get("Gone")
    check("importGltf drops the kit_* properties a file's extras carry, and says so: the imported object is not frozen and not a part", receipt["status"] == "accepted"
          and back is not None and not [key for holder in (back, back.data) for key in holder.keys() if key.startswith("kit_")]
          and "Dropped the file's kit_* properties from Gone" in receipt["message"], [receipt["message"], back and dict(back.items())])
    refused("thaw on the imported object", "brokkr_kitbash.thaw", {"object_name": "Gone"}, "'Gone' is not frozen")
    send("deleteObject", targetObjectName="Gone")
    purge()
    plain = place("Plain_gone", "plate", location=[0.0, -30.0, 0.0])
    plain_mesh = plain.data.name
    send("brokkr_kitbash.freeze", object_name="Plain_gone")
    with bpy.context.temp_override(selected_objects=[plain]):
        deleted = bpy.ops.object.delete()
    written = saved_meshes("deleted.blend")
    purge()
    check("a frozen object deleted in Blender, by no action: a save writes neither mesh, and a purge takes both", deleted == {"FINISHED"} and "Plain_gone" not in bpy.data.objects
          and plain_mesh not in written and "Plain_gone frozen" not in written and plain_mesh not in bpy.data.meshes and "Plain_gone frozen" not in bpy.data.meshes,
          [deleted, written, sorted(m.name for m in bpy.data.meshes)])
    hand = place("Hand", "plate", location=[0.0, -33.0, 0.0])
    hand_mesh = hand.data.name
    send("brokkr_kitbash.freeze", object_name="Hand")
    del bpy.data.meshes[hand_mesh]["kit_kept"]  # by hand
    receipt, _ = send("brokkr_kitbash.thaw", object_name="Hand")
    check("a kept mesh whose kit_kept was cleared by hand still gives its fake user back at thaw", receipt["status"] == "accepted" and kept_state(hand_mesh) == [False, None]
          and hand.data.name == hand_mesh, [receipt["message"], kept_state(hand_mesh)])
    send("brokkr_kitbash.freeze", object_name="Hand")
    del hand["kit_frozen"]  # by hand: the object still carries the frozen mesh the kept mesh names
    purge()
    check("a live mesh whose kit_frozen was deleted by hand stays kept through a purge and a save", kept_state(hand_mesh) == [True, "Hand frozen"]
          and hand_mesh in saved_meshes("lost.blend"), kept_state(hand_mesh))
    refused("thaw on a frozen part whose kit_frozen was deleted names the kept mesh", "brokkr_kitbash.thaw", {"object_name": "Hand"},
            f"'Hand' carries a frozen mesh and its kit_frozen is gone: freeze kept its live mesh {hand_mesh!r}. Point kit_frozen back at it by hand")
    hand["kit_frozen"] = bpy.data.meshes[hand_mesh]
    receipt, _ = send("brokkr_kitbash.thaw", object_name="Hand")
    check("and with kit_frozen pointed back it thaws and the mesh is released", receipt["status"] == "accepted" and hand.data.name == hand_mesh
          and kept_state(hand_mesh) == [False, None] and "Hand frozen" not in bpy.data.meshes, [receipt["message"], kept_state(hand_mesh)])
    target.configure_action_dirs("", str(WORK))

    # --- the second target: a plate with no material slot, cut twice ----------------------------------------------------------------------
    plate = place("Plate", "plate", location=[0.0, -3.0, 0.0])
    send("createObject", objectType="MESH", name="Slot", location=[0.1, -3.0, 0.0], size=0.1)
    send("createObject", objectType="MESH", name="Hole", location=[-0.1, -3.0, 0.0], size=0.05)
    receipt, first = send("brokkr_kitbash.boolean", object_name="Plate", cutter="Slot")
    receipt, second = send("brokkr_kitbash.boolean", object_name="Plate", cutter="Hole")
    check("two cutters share one Boolean modifier above the Bevel, in its collection in the order they came", receipt["status"] == "accepted"
          and [m.name for m in plate.modifiers] == ["Kit Difference", "Kit Bevel"]
          and [o.name for o in plate.modifiers["Kit Difference"].collection.objects] == ["Slot", "Hole"]
          and second["booleans"] == [{"cutter": "Slot", "operation": "DIFFERENCE"}, {"cutter": "Hole", "operation": "DIFFERENCE"}]
          and second["evaluated"]["volume"] < first["evaluated"]["volume"] and first["evaluated"]["nonManifoldEdges"] == second["evaluated"]["nonManifoldEdges"] == 0
          and all(m.use_self and m.solver == "EXACT" for m in plate.modifiers if m.type == "BOOLEAN"),
          [[m.name for m in plate.modifiers], first and first["evaluated"], second and second["evaluated"]])
    R["plate"] = {"raw": measure(plate.data), "slot": first and first["evaluated"], "slotAndHole": second and second["evaluated"]}
    twin = plate.copy()  # a linked duplicate: it shares the live mesh, and keeps it
    twin.name = "Plate_twin"
    bpy.context.scene.collection.objects.link(twin)
    shown, shown_slots = evaluated(plate)
    receipt, frozen = send("brokkr_kitbash.freeze", object_name="Plate")
    check("freeze on a part with no material slot leaves the frozen mesh with none (Blender's Boolean shows it with one empty slot); a linked duplicate keeps the live mesh",
          receipt["status"] == "accepted" and shown_slots == [None] and len(plate.data.materials) == 0 and len(plate.material_slots) == 0
          and frozen["booleans"] == second["booleans"] and frozen["evaluated"] == shown
          and twin.data.name == "Plate" and plate["kit_frozen"] == twin.data and all(m.show_viewport for m in twin.modifiers),
          [shown_slots, len(plate.data.materials), len(plate.material_slots), frozen])
    bpy.data.objects.remove(twin)
    send("brokkr_kitbash.thaw", object_name="Plate")
    send("assignMaterial", targetObjectName="Plate", materialName="Plate Paint", color=[0.35, 0.35, 0.35])
    send("createObject", objectType="MESH", name="Boss", location=[0.0, -3.0, 0.1], size=0.06)
    send("assignMaterial", targetObjectName="Boss", materialName="Boss Brass", color=[0.6, 0.5, 0.2])
    send("setObjectTransform", targetObjectName="Boss", location=[0.0, -3.0, 0.02])
    receipt, third = send("brokkr_kitbash.boolean", object_name="Plate", cutter="Boss", operation="UNION")
    shown, shown_slots = evaluated(plate)
    receipt, frozen = send("brokkr_kitbash.freeze", object_name="Plate")
    used = np.zeros(len(plate.data.polygons), dtype=np.int32)
    plate.data.polygons.foreach_get("material_index", used)
    check("a thawed part is cut and frozen again; a cutter that has a material brings it after the part's own slots, on the faces it made",
          receipt["status"] == "accepted" and third["booleans"][-1] == {"cutter": "Boss", "operation": "UNION"} and third["frozen"] is False and frozen["frozen"] is True
          and third["evaluated"]["volume"] > R["plate"]["slotAndHole"]["volume"] and shown_slots == ["Plate Paint", "Boss Brass"]
          and [m and m.name for m in plate.data.materials] == ["Plate Paint", "Boss Brass"] and sorted(set(used.tolist())) == [0, 1]
          and stack(plate) == ["Kit Difference", "Kit Union", "Kit Bevel"], [third and third["evaluated"], shown_slots, [m and m.name for m in plate.data.materials], sorted(set(used.tolist()))])
    vent = place("Vent", "vent", "width=0.2; height=0.15")
    receipt, report = send("brokkr_kitbash.attach", object_name="Vent", socket="back", parent_name="Plate", parent_socket="front")
    check("a vent that fits attaches to the frozen plate's front", receipt["status"] == "accepted" and held(report)
          and reading("seated", seated(vent, "back", plate, "front", 0.0)) < SEATED, receipt["message"])
    refused("a loop of two", "brokkr_kitbash.attach", {"object_name": "Plate", "socket": "back", "parent_name": "Vent", "parent_socket": "back"},
            "'Vent' is below 'Plate'")
    big = place("Big", "vent", "width=0.8; height=0.6")
    refused("a part larger than the seat", "brokkr_kitbash.attach", {"object_name": "Big", "socket": "back", "parent_name": "Plate", "parent_socket": "back"},
            "are mount sockets, where the child fits the parent: it is larger")

    # --- a tee is one solid under the Boolean -----------------------------------------------------------------------------------------
    place("Cross", "pipe_fitting", location=[0.0, -6.0, 0.0])                                         # pipe_r 0.05, the default
    send("createObject", objectType="MESH", name="Bar", location=[0.0, -6.0, 0.0], size=1.0)
    send("setObjectTransform", targetObjectName="Bar", scale=[0.3, 3.0, 0.3])
    receipt, cut = send("brokkr_kitbash.boolean", object_name="Cross", cutter="Bar")
    R["tee"] = cut and cut["evaluated"]
    check("a tee with a box cut from it has no non-manifold edge: its branch hub is narrower than its run hub", receipt["status"] == "accepted" and cut
          and cut["evaluated"]["nonManifoldEdges"] == 0 and 0.004 < cut["evaluated"]["volume"] < 0.008, [receipt["message"], cut and cut["evaluated"]])

    # --- freeze and empty material slots ----------------------------------------------------------------------------------------------
    keeper = place("Keeper", "plate", location=[0.0, -9.0, 0.0])
    send("assignMaterial", targetObjectName="Keeper", materialName="Plate Paint", color=[0.35, 0.35, 0.35])
    keeper.data.materials.append(None)                                                                 # an empty last slot the part was given
    send("createObject", objectType="MESH", name="Bare", location=[0.1, -9.0, 0.0], size=0.1)
    send("brokkr_kitbash.boolean", object_name="Keeper", cutter="Bare")
    receipt, frozen = send("brokkr_kitbash.freeze", object_name="Keeper")
    check("freeze keeps a part's own empty last slot when the cutter has no material", receipt["status"] == "accepted" and keeper.data.name == "Keeper frozen"
          and [m and m.name for m in keeper.data.materials] == ["Plate Paint", None] and len(keeper.material_slots) == 2,
          [receipt["message"], [m and m.name for m in keeper.data.materials]])
    gapped = place("Gapped", "plate", location=[0.0, -12.0, 0.0])
    send("assignMaterial", targetObjectName="Gapped", materialName="Plate Paint", color=[0.35, 0.35, 0.35])
    send("createObject", objectType="MESH", name="Gap", location=[0.1, -12.0, 0.0], size=0.1)
    gap = bpy.data.objects["Gap"]
    gap.data.materials.append(None)                                                                    # the cutter's faces are in an empty first slot
    gap.data.materials.append(bpy.data.materials["Boss Brass"])
    gap.data.polygons[0].material_index = gap.data.polygons[1].material_index = 1                      # two of its faces are brass; the rest stay in the empty slot
    send("brokkr_kitbash.boolean", object_name="Gapped", cutter="Gap")
    receipt, frozen = send("brokkr_kitbash.freeze", object_name="Gapped")
    used = np.zeros(len(gapped.data.polygons), dtype=np.int32)
    gapped.data.polygons.foreach_get("material_index", used)
    check("freeze leaves no face outside the material slots when a cutter's first slot is empty", receipt["status"] == "accepted" and len(used) > 44
          and used.min() >= 0 and used.max() < len(gapped.data.materials) and not gapped.data.validate_material_indices() and not gapped.data.validate(verbose=False),
          [receipt["message"], int(used.min()), int(used.max()), [m and m.name for m in gapped.data.materials]])
    names = [m and m.name for m in gapped.data.materials]
    brass = [p.index for p in gapped.data.polygons if "Boss Brass" in names and p.material_index == names.index("Boss Brass")]
    far = [p.index for p in gapped.data.polygons if (gapped.matrix_world @ p.center).x < -0.05]         # the plate's half the cutter does not reach
    check("and each face keeps its own slot: the cutter's brass faces are brass, the faces from its empty slot and the plate's own are the plate's paint",
          names[0] == "Plate Paint" and 0 < len(brass) < len(used) and far and all(used[i] == 0 for i in far)
          and all(abs((gapped.matrix_world @ gapped.data.polygons[i].center).x - 0.1) < 0.051 for i in brass), [names, len(brass), len(far), sorted(set(used.tolist()))])

    # --- a frozen part is cheap -------------------------------------------------------------------------------------------------------
    # Blender re-evaluates every live collection Boolean in the scene after any datablock is removed (docs/kitbash.md). Every
    # other cut object is frozen first, so the update timed here evaluates the three tanks' Booleans or none.
    for obj in [o for o in bpy.context.scene.objects if o.type == "MESH" and any(m.type == "BOOLEAN" and m.show_viewport for m in o.modifiers)]:
        send("brokkr_kitbash.freeze", object_name=obj.name)
    tanks = []
    for n in range(3):
        tanks.append(place(f"Cold{n}", "tank", location=[6.0, 3.0 * n, 0.0]))
        send("createObject", objectType="MESH", name=f"ColdBox{n}", location=[6.3, 3.0 * n, 0.0], size=0.3)
        send("brokkr_kitbash.boolean", object_name=f"Cold{n}", cutter=f"ColdBox{n}")
    SEEN = []

    def seen(scene, depsgraph):
        SEEN.extend(u.id.original.name for u in depsgraph.updates if isinstance(u.id, bpy.types.Object) and u.is_updated_geometry
                    and u.id.original.type == "MESH" and any(m.type == "BOOLEAN" and m.show_viewport for m in u.id.original.modifiers))

    def orphan_removed():
        """(seconds the scene's update takes after an orphan mesh is removed, the objects with a shown Boolean it re-evaluated)"""
        mesh = bpy.data.meshes.new("Orphan")
        bpy.context.view_layer.update()
        SEEN.clear()
        start = time.perf_counter()
        bpy.data.meshes.remove(mesh)
        bpy.context.view_layer.update()
        return time.perf_counter() - start, sorted(set(SEEN))

    bpy.app.handlers.depsgraph_update_post.append(seen)
    costs = {"live": [], "frozen": []}
    for _ in range(3):
        bpy.context.view_layer.update()
        costs["live"].append(orphan_removed())
        for obj in tanks:
            send("brokkr_kitbash.freeze", object_name=obj.name)
        bpy.context.view_layer.update()
        costs["frozen"].append(orphan_removed())
        for obj in tanks:
            send("brokkr_kitbash.thaw", object_name=obj.name)
    bpy.app.handlers.depsgraph_update_post.remove(seen)
    medians = {state: sorted(seconds for seconds, _ in rows)[1] for state, rows in costs.items()}
    # wall time is this machine's: printed, and kept out of the result file, which carries what was re-evaluated
    SECONDS = {"live": [round(s, 4) for s, _ in costs["live"]], "frozen": [round(s, 5) for s, _ in costs["frozen"]], "frozenOverLive": medians["frozen"] / medians["live"]}
    print("SECONDS", SECONDS, flush=True)
    R["frozenCost"] = {state: [names for _, names in rows] for state, rows in costs.items()}
    check("removing an orphan mesh re-evaluates the three live cut tanks, and none of them frozen", all(names == ["Cold0", "Cold1", "Cold2"] for _, names in costs["live"])
          and all(names == [] for _, names in costs["frozen"]), R["frozenCost"])
    check("and the update with them frozen costs under the bound of what it costs with them live",
          SECONDS["frozenOverLive"] < FROZEN_COST, SECONDS)
except Exception:  # noqa: BLE001  whatever it was, it is a failed check with a name, printed and written, not a missing result file
    check(f"no uncaught error after: {R['checks'][-1]['name'] if R['checks'] else 'the start'}", False, traceback.format_exc().splitlines()[-6:])

R["ok"] = all(c["ok"] for c in R["checks"])
R["readings"] = {name: float(f"{value:.2g}") for name, value in sorted(R["readings"].items())}
for c in R["checks"]:
    print("CHECK", "ok  " if c["ok"] else "FAIL", c["name"], "" if c["ok"] else c["detail"], flush=True)
Path(OUT + ".result.json").write_text(json.dumps(R, indent=1, default=str), encoding="utf-8")
print("READINGS", R["readings"], flush=True)
sys.exit(0 if R["ok"] else 1)
