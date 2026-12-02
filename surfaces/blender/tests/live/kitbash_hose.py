"""Live proof, in a background Blender, of brokkr_kitbash.hose through run_intent: a bundle of three hoses from an actuator
on one strut to an actuator on the next, around an armour plate and through a point on the knee pin's axis; the pin's
roll range measured without posing anything, and a range that swings the hose into the plate refused by roll; a second
hose that keeps clear of the first; a rebuild in place; a hose from a tank's flange over two clamps to an actuator's
port; and the refusals. Not part of the unittest run: it needs Blender.

  blender --background --factory-startup --python-exit-code 1 --python surfaces/blender/tests/live/kitbash_hose.py -- <out> [<blend>]

Run it with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories (it refuses
without them). <out> is an absolute path; writes <out>.result.json and exits 1 when a check failed. With <blend>, an
absolute path, the scene is saved there at the end.

Bounds follow lodur:ruling:deterministic-bound-margin; each is written beside its constant with the shipped reading
and the least claimed mutant's (cut kit-hose's H list). The checks run inside one try: an uncaught error is a failed
check that names its section, and the result file is always written.
"""
import importlib.util
import json
import math
import os
import sys
import tempfile
import traceback
import types
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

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
core = importlib.util.module_from_spec(spec)  # core as the unit tests load it
spec.loader.exec_module(core)

sys.path.append(str(SURFACE))
bpy.ops.wm.read_factory_settings(use_empty=True)
for module in ("brokkr_mesh_polish", "brokkr_kitbash"):
    addon_utils.enable(module, default_set=True)
target = bt.BrokkrBlenderTarget(bpy)
WORK = Path(tempfile.mkdtemp(prefix="brokkr-kitbash-hose-"))
target.configure_action_dirs("", str(WORK))
target.reload_host_actions()
R = {"blender": bpy.app.version_string, "checks": [], "hostErrors": target.host_actions()[1], "readings": {}, "reports": {}, "seconds": {}}
COUNT, SECTION = [0], ["setup"]
kit = core.load_kit("mechanical")
RADIUS, CLEARANCE, COUNT_HOSES = 0.006, 0.005, 3
SPREAD = 2.6 * RADIUS
ENVELOPE = SPREAD + RADIUS                # half the bundle's width
LEAD = 8.0 * RADIUS
FLOOR = 4.0 * 2.0 * RADIUS + SPREAD       # of the centre line: the innermost hose keeps 4 outside diameters
BUNDLE = {"count": COUNT_HOSES, "radius": RADIUS, "clearance": CLEARANCE}
# Metres between a hose's surface and the nearest other mesh, read on the hose's own vertices further than the lead
# from both its ports (the least is the worst), over every hose this suite makes. Shipped worst 0.031. Least claimed
# mutant 0.0089: H4b (route.verify measures and refuses nothing) accepts the hose past the plate beside a port's
# straight, section "verify", and the ring of it nearest the plate reads that; shipped refuses it and makes no hose.
# The geometric mean, separation 1.8 and 1.9.
CLEAR = 0.017
# Metres a clamped hose's ring vertices stand off the radius about its own line over a clamp (the line through the
# clamp point along the socket's y, offset across the bundle), over the 24 nearest; 1 when a hose has no 24 vertices
# there. Shipped worst 4.6e-08 (float32 meshes); least claimed mutant 1 (C2, the straight laid along the socket's x:
# the route is refused, or no ring stands on the line); the geometric mean, separation 4700 each side.
CLAMPED = 2.1e-4
# Metres along a clamped hose's line from a clamp point to the nearest ring of a bend. Shipped 0.028; least claimed
# mutant 0.013 (C1, no straight kept at a clamp); the geometric mean, separation 1.47 each side.
KEPT = 0.019

def check(name, ok, detail=None):
    R["checks"].append({"name": name, "ok": bool(ok), "detail": None if ok else detail})


def reading(name, value, least=False):
    """The worst of a metric: the largest, or with `least` the smallest."""
    R["readings"][name] = (min if least else max)(R["readings"].get(name, float(value)), float(value))
    return float(value)


def section(name):
    SECTION[0] = name


def send(action, **fields):
    COUNT[0] += 1
    receipt = target.run_intent(bpy.context, {"commandId": f"live-{COUNT[0]}", "requestedBy": "test/driver", "action": action, **fields})
    result = None
    if receipt.get("hostResult"):
        try:
            result = json.loads(receipt["hostResult"])
        except ValueError:
            result = None
    print("SEND", action, receipt["status"], str(receipt["message"])[:400], flush=True)
    return receipt, result


def scene_state():
    return {o.name: (o.parent and o.parent.name, np.round(np.array(o.matrix_basis), 6).tolist(), {k: repr(o[k]) for k in sorted(o.keys()) if k.startswith("kit_")},
                     [(m.name, m.type, m.show_viewport) for m in o.modifiers], o.data.name if o.type == "MESH" else None, len(o.data.polygons) if o.type == "MESH" else None,
                     np.round(np.array([v.co for v in o.data.vertices[:8]]), 6).tolist() if o.type == "MESH" else None)
            for o in bpy.data.objects}, sorted(m.name for m in bpy.data.meshes), sorted(c.name for c in bpy.data.collections)


def refused(label, fields, expected):
    state = scene_state()
    receipt, _ = send("brokkr_kitbash.hose", **fields)
    check(f"refused, scene unchanged: {label}", receipt["status"] != "accepted" and expected in str(receipt["message"]) and scene_state() == state,
          [receipt["status"], receipt["message"]])


def place(name, part, params="", location=None, rotation=None, parent=None):
    send("brokkr_kitbash.place_part", part=part, object_name=name, params=params)
    if location is not None:
        send("setObjectTransform", targetObjectName=name, location=location, rotationEuler=rotation or [0.0, 0.0, 0.0])
    made = bpy.data.objects[name]
    if parent is not None:  # carried rigidly: a plain parent, which states no connection
        bpy.context.view_layer.update()
        made.parent = parent
        made.matrix_parent_inverse = parent.matrix_world.inverted()
    return made


def box(name, low, high, parent=None):
    (x0, y0, z0), (x1, y1, z1) = low, high
    made = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    made.data.from_pydata([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], [],
                          [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
    bpy.context.scene.collection.objects.link(made)
    if parent is not None:
        bpy.context.view_layer.update()
        made.parent = parent
        made.matrix_parent_inverse = parent.matrix_world.inverted()
    return made


def frame(obj, name):
    """A socket's world frame, from the object's matrix_world and core's build of its stored params."""
    built = core.build(core.part(kit, obj["kit_part"]), json.loads(obj["kit_params"]))
    return np.array(obj.matrix_world, dtype=np.float64) @ next(s for s in built.sockets if s["name"] == name)["matrix"]


def world_points(obj):
    points = np.zeros(3 * len(obj.data.vertices))
    obj.data.vertices.foreach_get("co", points)
    world = np.array(obj.matrix_world)
    return points.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3]


def others(hose):
    """A tree of every other mesh object's evaluated mesh in the world: this test's own reading of the obstacles."""
    depsgraph, points, faces = bpy.context.evaluated_depsgraph_get(), [], []
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH" or obj == hose:
            continue
        evaluated = obj.evaluated_get(depsgraph)
        mesh, start = evaluated.to_mesh(), sum(len(p) for p in points)
        points.append(np.array([evaluated.matrix_world @ v.co for v in mesh.vertices]).reshape(-1, 3))
        faces += [[start + i for i in polygon.vertices] for polygon in mesh.polygons]
        evaluated.to_mesh_clear()
    return BVHTree.FromPolygons(np.vstack(points).tolist(), faces)


def surface_clearance(hose, ports):
    """The least distance from the hose's vertices to any other mesh, over the vertices further than the lead and the
    bundle's half width from both ports."""
    bpy.context.view_layer.update()
    tree, points = others(hose), world_points(hose)
    far = np.all([np.linalg.norm(points - port, axis=1) > LEAD + ENVELOPE + CLEARANCE for port in ports], axis=0)
    return min(tree.find_nearest(Vector(p))[3] for p in points[far])


def shells(obj):
    """(closed shells, edges that do not join two faces) of a mesh object."""
    edges = {}
    for polygon in obj.data.polygons:
        for a, b in polygon.edge_keys:
            edges[(a, b)] = edges.get((a, b), 0) + 1
    root = list(range(len(obj.data.vertices)))

    def find(i):
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i
    for a, b in edges:
        root[find(a)] = find(b)
    return len({find(i) for i in range(len(root))}), sum(1 for n in edges.values() if n != 2)


def timed(fields):
    """Median wall seconds of three rebuilds of a hose, each after one report action."""
    import time
    taken = []
    for _ in range(3):
        send("brokkr_kitbash.report", object_name="Thigh")
        started = time.perf_counter()
        send("brokkr_kitbash.hose", **fields)
        taken.append(time.perf_counter() - started)
    return sorted(taken)[1]


try:
    section("knee")
    STRUT = "length=0.8;width=0.08;thickness=0.05"
    RAM = "body_r=0.12;body_len=0.2;extension=0"
    thigh = place("Thigh", "strut", STRUT)
    place("Shin", "strut", STRUT)
    send("brokkr_kitbash.attach", object_name="Shin", socket="end_a", parent_name="Thigh", parent_socket="end_b_back", roll=0.0)
    shin = bpy.data.objects["Shin"]
    upper = place("ActT", "actuator", RAM, [-0.674, -0.2, -0.2], parent=thigh)
    lower = place("ActS", "actuator", RAM, [-0.674, -0.2, 0.89], parent=shin)
    plate = box("Armour", (-0.21, -0.45, 0.15), (-0.19, 0.05, 0.7), parent=thigh)
    bpy.context.view_layer.update()
    ports = [frame(upper, "port_cap")[:3, 3], frame(lower, "port_cap")[:3, 3]]
    check("the actuator's ports sit on its boss faces, facing out", np.allclose(ports[0], [-0.5, -0.2, 0.01], atol=1e-6) and np.allclose(frame(upper, "port_cap")[:3, 2], [1, 0, 0], atol=1e-6)
          and others(None).find_nearest(Vector(ports[0]))[3] < 1e-6 and np.allclose(frame(upper, "port_rod")[:3, 3], [-0.5, -0.2, 0.27], atol=1e-6), ports[0].tolist())
    JOINT = {"socket": "Shin:end_a_back", "standoff": 0.08}

    def limits(lo, hi):
        """State the knee's limits: the roll range a hose across it is proven over is the pin's own."""
        receipt, _ = send("brokkr_kitbash.joint", object_name="Shin", record=json.dumps({"limits": None if lo is None else [lo, hi]}))
        return receipt

    refused("hose-range-from-pin: a pin with no limits, naming the action that states them", {"object_name": "Feed", "start": "ActT:port_cap", "end": "ActS:port_cap", **BUNDLE, "joint": json.dumps(JOINT)},
            "'Shin' on 'Thigh': the pin the hose crosses states no limits: brokkr_kitbash.joint gives it the roll range the hose is proven over")
    check("the knee takes its limits", limits(-20, 20)["status"] == "accepted" and (shin["kit_min"], shin["kit_max"]) == (-20.0, 20.0), dict(shin.items()))
    FEED = {"object_name": "Feed", "start": "ActT:port_cap", "end": "ActS:port_cap", **BUNDLE, "joint": json.dumps(JOINT)}
    state = scene_state()
    receipt, report = send("brokkr_kitbash.hose", **FEED)
    R["reports"]["feed"] = report
    check("hose-behind-armour: three hoses route from the thigh's ram to the shin's, round the plate and through the pin point",
          receipt["status"] == "accepted" and report["hoses"] == 3 and not report["rebuilt"] and report["nonManifoldEdges"] == 0 and report["rolls"] >= 9
          and report["clearance"] >= CLEARANCE and report["worstClearance"] >= CLEARANCE and report["radii"]["least"] >= FLOOR * (1 - 1e-6) and len(report["voxels"]) == 2,
          [receipt["status"], receipt["message"], report])
    feed = bpy.data.objects["Feed"]
    check("the hose is one object, the start's child under an identity parent inverse, and carries its request",
          feed.parent == upper and np.allclose(np.array(feed.matrix_parent_inverse), np.eye(4)) and np.allclose(np.array(feed.matrix_basis), np.eye(4))
          and json.loads(feed["kit_hose"])["joint"] == JOINT and len(feed.data.materials) == 0 and len(feed.vertex_groups) == 0, feed.get("kit_hose"))
    check("every hose and collar is a closed shell", shells(feed) == (3 + 3 * 4, 0), shells(feed))
    points = world_points(feed)
    check("each hose starts on the port's face, side by side across it",
          min(np.linalg.norm(points - ports[0], axis=1)) < RADIUS * 1.5 and abs(float(((points - ports[0]) @ [1.0, 0, 0]).min())) < 1e-5, None)
    line_blocked = others(feed).ray_cast(Vector(ports[0] + [0.12, 0, 0]), Vector((np.array([0, -0.2075, 0.764]) - ports[0] - [0.12, 0, 0])))[0] is not None
    check("the straight way from the port to the pin point is through the plate", line_blocked, None)
    check("hose-behind-armour: the hose's surface keeps the clearance from every other mesh outside its leads",
          reading("clear", surface_clearance(feed, ports), least=True) >= CLEAR, R["readings"])
    check("the hose passes the pin's axis: its vertices come within the bundle of the point 0.08 beyond the shin's pin face",
          float(np.linalg.norm(points - [0.0, -0.2075, 0.764], axis=1).min()) < 0.08, float(np.linalg.norm(points - [0.0, -0.2075, 0.764], axis=1).min()))
    check("the report states sag for both legs, no more than the sag asked for", len(report["sag"]) == 2 and all(0.0 <= s <= 2 * RADIUS + 1e-9 for s in report["sag"]) and any(s > 0 for s in report["sag"]), report["sag"])
    _, taut = send("brokkr_kitbash.hose", **{**FEED, "sag": 0.0})
    check("sag 0 routes taut and no longer than the sagged hose", taut["sag"] == [0.0, 0.0] and taut["rebuilt"] and taut["length"] < report["length"], [taut["length"], report["length"]])
    reading("slack", report["length"] - taut["length"])
    section("range")
    _, again = send("brokkr_kitbash.hose", **FEED)
    check("a rebuild at the same pose reports what the first call did", {**again, "rebuilt": False} == report and len(bpy.data.meshes) == len(state[1]) + 1, again)
    check("hose-through-range: the range passes and reports the length's change", report["lengthChange"] is not None and report["lengthChange"] >= 0 and report["worstRoll"] is not None, report)
    limits(-20, 90)
    refused("a range that swings the shin's hose into the thigh's parts, naming the sagged attempt and the taut one", FEED,
            "sagged: roll 48.59: the hose's child's side reads 0.0269 m from the parts about the pin at [-0.2144, -0.2042, 0.7271], counting the 0.0005933 m it can move against the other side's "
            "through the 0.156 degrees either side of it: too near the 0.0266 m the bundle needs to prove it of what stands between two readings; taut: roll 50.78: the hose's child's side reads 0.0264 m")
    receipt, _ = send("brokkr_kitbash.hose", **FEED)
    check("the refusal names both attempts, each by its roll and its side", "sagged: roll " in str(receipt["message"]) and "; taut: roll " in str(receipt["message"])
          and str(receipt["message"]).count("the hose's child's side reads") == 2, receipt["message"])
    limits(-20, 20)
    section("thin plate")
    # A plate 1 mm thick, 4 cm square, on the thigh, where a point of the shin's side of a single hose stands at roll
    # -17.5: between two of the rolls 5 degrees apart. At -20 and at -15 the hose keeps its need from it.
    SINGLE = {**FEED, "object_name": "Single", "start": "ActT:port_rod", "end": "ActS:port_rod", "count": 1, "joint": json.dumps({**JOINT, "standoff": 0.24})}
    _, single = send("brokkr_kitbash.hose", **SINGLE)
    line = world_points(bpy.data.objects["Single"])
    pivot = frame(shin, "end_a_back")
    origin, axis = pivot[:3, 3], pivot[:3, 2]
    beyond = line[(line[:, 2] > origin[2] + 0.1) & (np.linalg.norm(line - frame(lower, "port_rod")[:3, 3], axis=1) > 0.15)]
    far_point = beyond[np.argmax(np.linalg.norm(np.cross(beyond - origin, axis), axis=1))]
    turn = math.radians(-17.5)
    rel = far_point - origin
    at = origin + rel * math.cos(turn) + np.cross(axis, rel) * math.sin(turn) + axis * float(rel @ axis) * (1.0 - math.cos(turn))
    way = np.cross(axis, at - origin)
    way /= np.linalg.norm(way)
    out = np.cross(way, axis)
    corners = [at + axis * a * 0.02 + out * b * 0.02 + way * c * 0.0005 for c in (-1, 1) for a in (-1, 1) for b in (-1, 1)]
    thin = bpy.data.objects.new("Thin", bpy.data.meshes.new("Thin"))
    thin.data.from_pydata([tuple(v) for v in corners], [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (1, 5, 7, 3), (3, 7, 6, 2), (2, 6, 4, 0)])
    bpy.context.scene.collection.objects.link(thin)
    bpy.context.view_layer.update()
    thin.parent = thigh
    thin.matrix_parent_inverse = thigh.matrix_world.inverted()
    bpy.context.view_layer.update()
    check("the plate stands in the single hose's swing, over 0.03 from where it stands now", single is not None and float(np.linalg.norm(line - at, axis=1).min()) > 0.03, float(np.linalg.norm(line - at, axis=1).min()))
    refused("range-sampled-not-swept: a 1 mm plate the hose crosses between two rolls 5 degrees apart", SINGLE, "roll -1")
    receipt, _ = send("brokkr_kitbash.hose", **SINGLE)
    named = [float(part.split(":")[0]) for part in str(receipt["message"]).split("roll ")[1:]]
    check("the refusal names a roll between -20 and -15 for each attempt", len(named) >= 1 and all(-20.0 < roll < -15.0 for roll in named), receipt["message"])
    limits(-10, 20)
    receipt, narrow = send("brokkr_kitbash.hose", **SINGLE)
    check("short of the plate the same hose passes its range", receipt["status"] == "accepted" and narrow["rolls"] >= 7, receipt["message"])
    limits(-20, 20)
    for name in ("Thin", "Single"):
        gone = bpy.data.objects[name]
        mesh = gone.data
        bpy.data.objects.remove(gone)
        bpy.data.meshes.remove(mesh)
    bpy.context.view_layer.update()
    section("coarse step")
    # coarse-step-cuts-thin-plate: no measurement of a hose depends on the search's step. At the coarsest step the
    # single taut hose of the finding and the bundle both keep the clearance from the 2 cm armour plate.
    for label, extra in (("one taut hose", {"count": 1, "sag": 0.0}), ("the bundle", {})):
        receipt, coarse = send("brokkr_kitbash.hose", **{**FEED, "step": 0.2, **extra})
        check(f"at step 0.2 {label} routes and keeps the clearance from every other mesh", receipt["status"] == "accepted" and coarse["rebuilt"] and coarse["clearance"] >= CLEARANCE
              and reading("clear", surface_clearance(feed, ports), least=True) >= CLEAR, [receipt["message"], R["readings"]])
    section("range")
    send("brokkr_kitbash.roll", object_name="Shin", roll=10.0)
    bpy.context.view_layer.update()
    receipt, rolled = send("brokkr_kitbash.hose", **FEED)
    check("after a roll the hose rebuilds in place on its name", receipt["status"] == "accepted" and rolled["rebuilt"] and bpy.data.objects["Feed"] == feed and rolled["rolls"] >= 9, receipt["message"])
    check("the rebuilt hose keeps the clearance at the new pose", reading("clear", surface_clearance(feed, [frame(upper, "port_cap")[:3, 3], frame(lower, "port_cap")[:3, 3]]), least=True) >= CLEAR, R["readings"])
    mesh = feed.data
    bpy.data.objects.remove(feed)
    bpy.data.meshes.remove(mesh)
    bpy.context.view_layer.update()
    receipt, fresh = send("brokkr_kitbash.hose", **FEED)
    feed = bpy.data.objects["Feed"]
    check("hose-through-range: roll then rebuild gives the same report as a fresh hose", receipt["status"] == "accepted" and {**rolled, "rebuilt": False} == fresh, [rolled, fresh])
    R["seconds"]["hose on the knee, median of 3"] = round(timed(FEED), 3)
    section("second hose")
    RETURN = {"object_name": "Return", "start": "ActT:port_rod", "end": "ActS:port_rod", **BUNDLE, "joint": json.dumps({**JOINT, "standoff": 0.24})}  # the pin point further out than the first hose's, at the default step
    receipt, back = send("brokkr_kitbash.hose", **RETURN)
    R["reports"]["return"] = back
    check("second-bundle: a second hose routes through the same knee at the default step, its range measured against the parts and not against where the first hose stood",
          receipt["status"] == "accepted" and back["nonManifoldEdges"] == 0 and back["rolls"] >= 9 and abs(json.loads(bpy.data.objects["Return"]["kit_hose"])["step"] - 0.02) < 1e-6, [receipt["status"], receipt["message"]])
    for step in (0.0125, 0.03, 0.04):  # feasibility does not turn on the step: a leg is searched with room for its bends
        receipt, _ = send("brokkr_kitbash.hose", **{**FEED, "step": step})
        check(f"the first hose's route also stands at step {step}, beside the second", receipt["status"] == "accepted", receipt["message"])
    # bend-room-not-monotone-in-step: a search's polyline is a seed. These are steps whose seeds were refused before
    # seeds were refined and searched on other grid origins (0.1275 of the first bundle, the rest of the second).
    seeds = []
    for base, step in [(FEED, 0.1275)] + [(RETURN, step) for step in (0.0225, 0.04, 0.115, 0.1425, 0.155, 0.2)]:
        receipt, swept = send("brokkr_kitbash.hose", **{**base, "step": step})
        ok = receipt["status"] == "accepted"
        check(f"{base['object_name']} routes at step {step}: no bend under the floor, the clearance kept", ok and swept["radii"]["least"] >= FLOOR * (1 - 1e-6) and swept["clearance"] >= CLEARANCE
              and swept["worstClearance"] >= CLEARANCE and reading("clear", surface_clearance(bpy.data.objects[base["object_name"]], [frame(ram, "port_cap" if base is FEED else "port_rod")[:3, 3] for ram in (upper, lower)]), least=True) >= CLEAR,
              [receipt["message"], swept, R["readings"]])
        seeds.append(swept["seed"] if ok else None)
    R["reports"]["seeds"] = seeds
    check("some of those routes come from a refined seed and some from another grid origin, and the report says which",
          any(seed and seed["refined"] for seed in seeds) and any(seed and seed["offset"] != [0.0, 0.0, 0.0] for seed in seeds), seeds)
    send("brokkr_kitbash.hose", **FEED)
    send("brokkr_kitbash.hose", **RETURN)
    refused("a bend the search finds no route for on the knee, by what its first seed lacked", {**FEED, "bend": 16.0}, "under the floor 0.2076: ")
    rod_ports = [frame(upper, "port_rod")[:3, 3], frame(lower, "port_rod")[:3, 3]]
    check("hose-behind-armour: the second hose keeps the clearance from the first", reading("clear", surface_clearance(bpy.data.objects["Return"], rod_ports), least=True) >= CLEAR, R["readings"])
    refused("a pin point another hose already passes", {**RETURN, "object_name": "Third"}, "from an obstacle")
    section("too stiff")
    # too stiff is said where it is proven: a wall 0.08 above a port leaves the centre line 0.021 beyond its lead to
    # turn aside in, and a curve of the floor radius 0.048 cannot; one of 0.012 can, and routes.
    for name, x in (("Nozzle", 10.0), ("Drain", 10.6)):
        empty = bpy.data.objects.new(name, None)
        empty.location = (x, 0.0, 0.0)
        bpy.context.scene.collection.objects.link(empty)
    box("Lid", (9.0, -1.0, 0.08), (11.6, 1.0, 0.1))
    bpy.context.view_layer.update()
    LOOP = {"object_name": "Loop", "start": "Nozzle", "end": "Drain", "count": 1, "radius": RADIUS, "clearance": CLEARANCE}
    refused("a bundle proven too stiff to leave its port under a wall", LOOP, "the bundle is too stiff to leave its start: from the end of its lead at [10, 0, 0.048] no curve that bends at the floor radius 0.048 m or wider")
    receipt, loop = send("brokkr_kitbash.hose", **{**LOOP, "bend": 1.0})
    check("the same hose at bend 1 routes under the wall", receipt["status"] == "accepted" and loop["radii"]["least"] >= 0.012 * (1 - 1e-6) and loop["clearance"] >= CLEARANCE, [receipt["message"], loop])
    section("clamps")
    tank = place("Tank", "tank", "radius=0.22;length=0.9", [3.0, 0.0, 0.0])
    seats = [place(name, "plate", "width=0.1;height=0.1", [x, 0.0, 1.25], [0.0, 0.0, math.pi / 2]) for name, x in (("SeatA", 3.45), ("SeatB", 4.05))]
    ram = place("Ram", "actuator", RAM, [5.074, 0.0, 1.07], [0.0, 0.0, math.pi])
    bpy.context.view_layer.update()
    LINE = {"object_name": "Line", "start": "Tank:port_b", "end": "Ram:port_cap", **BUNDLE, "clamps": json.dumps([{"socket": "SeatA:front"}, {"socket": "SeatB:front"}])}
    receipt, line = send("brokkr_kitbash.hose", **LINE)
    R["reports"]["line"] = line
    check("hose-clamps-ports: a hose runs from the tank's flange over two clamps to the ram's port", receipt["status"] == "accepted" and line["nonManifoldEdges"] == 0 and len(line["voxels"]) == 3
          and line["rolls"] is None and line["lengthChange"] is None, [receipt["status"], receipt["message"]])
    hose = bpy.data.objects["Line"]
    check("three hoses with four collars each, two straps and two pads", shells(hose) == (3 + 12 + 4, 0), shells(hose))
    points = world_points(hose)
    stand, held = ENVELOPE + CLEARANCE + RADIUS, 4.0 * RADIUS + FLOOR
    for seat in seats:
        at = frame(seat, "front")
        centre, y, x = at[:3, 3] + at[:3, 2] * stand, at[:3, 1], at[:3, 0]
        for k in range(COUNT_HOSES):
            origin = centre + x * (k - 1) * SPREAD
            rel = points - origin
            along = rel @ y
            off = np.abs(np.linalg.norm(rel - np.outer(along, y), axis=1) - RADIUS)
            near = np.sort(off[np.abs(along) <= held + 1e-6])[:24]  # the two rings where the kept straight ends, twelve vertices each
            reading("clamped", near.max() if len(near) == 24 else 1.0)
            reading("kept", np.abs(along[off < 1e-5]).min() if (off < 1e-5).any() else 0.0, least=True)
    check("hose-clamps-ports: each hose passes each clamp point straight along the socket's y", R["readings"]["clamped"] <= CLAMPED, R["readings"])
    check("the bundle runs straight for two outside diameters each side of a clamp point: no ring of a bend stands nearer", R["readings"]["kept"] >= KEPT, R["readings"])
    check("the clamped hose reports the clearance it keeps (its pads stand on their seats)", line["clearance"] >= CLEARANCE and surface_clearance(hose, [frame(tank, "port_b")[:3, 3], frame(ram, "port_cap")[:3, 3]]) < 1e-6,
          line["clearance"])
    refused("a bundle wider than the port", {**LINE, "object_name": "Wide", "count": 5}, "a bundle of 5 hoses is 0.0744 m wide, over socket 'Ram:port_cap' (hose, size 0.048)")
    tip = bpy.data.objects.new("Tip", None)
    bpy.context.scene.collection.objects.link(tip)
    tip.location, tip.rotation_euler = (3.5, 0.0, -1.3), (0.0, -math.pi / 6, 0.0)  # under the tank's lower port, its z up toward it
    bpy.context.view_layer.update()
    receipt, loose = send("brokkr_kitbash.hose", object_name="Loose", start="Tank:port_a", end="Tip", radius=0.02)
    check("a hose runs from a flange to an empty", receipt["status"] == "accepted" and loose["hoses"] == 1 and shells(bpy.data.objects["Loose"]) == (5, 0), [receipt["status"], receipt["message"]])
    section("verify")
    # h4-claimable-live: a straight hose from a ram's port to an empty in line with it has no corner and no pin, and
    # its leg starts beyond the plate that stands 0.008 under its first straight: route.verify is the only thing that
    # measures that straight, and refuses it. With verify refusing nothing (H4b) the hose is made and reads under CLEAR.
    solo = place("Solo", "actuator", RAM, [10.0, 0.0, 0.0])
    bpy.context.view_layer.update()
    mouth = frame(solo, "port_cap")[:3, 3]
    stub = bpy.data.objects.new("Stub", None)
    bpy.context.scene.collection.objects.link(stub)
    stub.location, stub.rotation_euler = (float(mouth[0]) + 0.5, float(mouth[1]), float(mouth[2])), (0.0, -math.pi / 2, 0.0)  # its z back along the line toward the port
    box("Beside", (mouth[0] + 0.06, mouth[1] - 0.05, mouth[2] - 0.06), (mouth[0] + 0.08, mouth[1] + 0.05, mouth[2] - 0.008))
    bpy.context.view_layer.update()
    PAST = {"object_name": "Past", "start": "Solo:port_cap", "end": "Stub", "radius": RADIUS, "clearance": CLEARANCE, "sag": 0.0}
    state = scene_state()
    receipt, _ = send("brokkr_kitbash.hose", **PAST)
    past = bpy.data.objects.get("Past")
    if past is not None:
        reading("clear", surface_clearance(past, [mouth, np.array(stub.location)]), least=True)
    check("h4: the straight past the plate is refused by route.verify, naming the point; nothing changed",
          receipt["status"] != "accepted" and "the hose stands 0.008 m from an obstacle at [" in str(receipt["message"]) and "under the 0.011 m the bundle needs" in str(receipt["message"])
          and scene_state() == state, [receipt["status"], receipt["message"]])
    check("h4: no hose this suite made stands nearer another mesh than CLEAR", R["readings"]["clear"] >= CLEAR, R["readings"])
    bpy.data.objects["Beside"].location = (0.0, 0.0, -0.01)  # 0.018 under the straight: the same call routes
    bpy.context.view_layer.update()
    receipt, past = send("brokkr_kitbash.hose", **PAST)
    check("with the plate 0.018 under it the same straight is made", receipt["status"] == "accepted" and (past["radii"]["least"] is None or past["radii"]["least"] > 1e3) and abs(past["clearance"] - 0.012) < 1e-4, [receipt["message"], past])
    section("refusals")
    refused("a name taken by a mesh that is no hose", {**FEED, "object_name": "Thigh"}, "An object named 'Thigh' exists and is no hose")
    refused("a socket the part does not have", {**FEED, "start": "ActT:nope"}, "start: 'ActT' (a actuator) has no socket 'nope'; its sockets: base, base_back, rod_end, rod_end_back, port_cap, port_rod")
    refused("an object that does not exist", {**FEED, "end": "Nobody:port_cap"}, "end: no object named 'Nobody'")
    refused("a pivot as an end", {**FEED, "start": "Thigh:end_a"}, "start: socket 'end_a' of 'Thigh' is a pivot socket; this takes a hose or flange socket")
    refused("a mesh that is no empty as an end", {**FEED, "end": "Armour"}, "end 'Armour' names no socket")
    refused("a clamp on a pivot", {**FEED, "clamps": json.dumps([{"socket": "Thigh:end_a"}])}, "clamps[0]: socket 'end_a' of 'Thigh' is a pivot socket; this takes a mount socket")
    refused("clamps that are not rows of socket", {**FEED, "clamps": json.dumps([{"at": [0, 0, 0]}])}, "clamps[0] must be an object of socket")
    refused("nine clamps", {**FEED, "clamps": json.dumps([{"socket": "SeatA:front"}] * 9)}, "clamps must be a JSON array of 0 to 8 objects")
    refused("a pin crossed with no joint", {k: v for k, v in FEED.items() if k != "joint"}, "The hose crosses the pin of 'Shin' on 'Thigh' (socket 'end_b_back'): give joint")
    refused("a joint where no pin is crossed", {**LINE, "object_name": "New", "joint": json.dumps(JOINT)}, "joint is given and the hose crosses no pin")
    feed.modifiers.new("Smooth", "SUBSURF")  # by hand: a hose has no modifiers of its own, and freeze takes any mesh that has one
    receipt, chilled = send("brokkr_kitbash.freeze", object_name="Feed")
    check("a hose given a modifier freezes", receipt["status"] == "accepted" and chilled and chilled["frozen"] is True and feed.data.name == "Feed frozen", receipt["message"])
    refused("a rebuild of a frozen hose", FEED, "'Feed' is frozen, and rebuilding it needs its live mesh and modifiers: thaw it first")
    send("brokkr_kitbash.thaw", object_name="Feed")
    feed.modifiers.remove(feed.modifiers["Smooth"])
    receipt, thawed = send("brokkr_kitbash.hose", **FEED)
    check("the thawed hose rebuilds", receipt["status"] == "accepted" and "Feed frozen" not in bpy.data.meshes and thawed["nonManifoldEdges"] == 0, receipt["message"])
    place("Jack", "actuator", "body_r=0.0534;body_len=0.2;extension=0")
    send("brokkr_kitbash.attach", object_name="Jack", socket="base", parent_name="Shin", parent_socket="end_b", roll=90.0)
    bpy.context.view_layer.update()
    refused("two pins crossed", {**FEED, "object_name": "New", "end": "Jack:port_cap", "count": 1, "radius": 0.004}, "The hose crosses 2 pins ('Jack' on 'Shin', 'Shin' on 'Thigh'): a hose crosses one")
    refused("a joint socket off the crossed pin's axis", {**FEED, "joint": json.dumps({**JOINT, "socket": "Shin:end_b_back"})}, "joint.socket 'Shin:end_b_back' is not on the axis of the pin the hose crosses ('Shin' on 'Thigh', socket 'end_b_back')")
    state = scene_state()
    receipt = limits(30, 60)
    check("limits that exclude the roll the knee stands at are the joint action's to refuse", receipt["status"] != "accepted" and "'Shin' on 'Thigh': its roll 10 is outside the joint's limits 30 to 60" in str(receipt["message"])
          and scene_state() == state, receipt["message"])
    receipt = limits(-200, 200)
    check("and limits over a full turn", receipt["status"] != "accepted" and "a revolute joint's span at most 360 degrees" in str(receipt["message"]) and scene_state() == state, receipt["message"])
    shin["kit_min"], shin["kit_max"] = 30.0, 60.0  # by hand: the hose reads the pin's limits and finds the roll outside them
    refused("the current roll outside limits written by hand", FEED, "'Shin' stands at roll 10, outside its joint's limits 30 to 60")
    shin["kit_min"], shin["kit_max"] = -20.0, 20.0
    refused("a joint that states a range of its own", {**FEED, "joint": json.dumps({**JOINT, "range": [-20, 20]})}, "joint must be an object of socket (an 'Object:socket' text) and standoff (0 to 10)")
    place("Barrel", "ram_barrel", "body_r=0.0534")
    place("Rod", "ram_rod", "body_r=0.0534")
    send("brokkr_kitbash.attach", object_name="Barrel", socket="base", parent_name="Shin", parent_socket="end_b_back", roll=90.0)
    send("brokkr_kitbash.attach", object_name="Rod", socket="piston", parent_name="Barrel", parent_socket="bore")
    rod_tip = bpy.data.objects.new("RodTip", None)
    bpy.context.scene.collection.objects.link(rod_tip)
    rod_tip.parent = bpy.data.objects["Rod"]
    bpy.context.view_layer.update()
    refused("hose-range-from-pin: a hose across a slide", {**FEED, "object_name": "New", "start": "Barrel:port_cap", "end": "RodTip", "count": 1, "radius": 0.004, "joint": ""},
            "The hose crosses the slide of 'Rod' on 'Barrel' (socket 'bore'): a hose across a prismatic connection is not routed")
    refused("a grid past the voxel limit", {**FEED, "step": 0.005}, "voxels at step 0.005, over 524288: a step of ")
    lower.scale = (1.0, 1.0, 1.01)
    bpy.context.view_layer.update()
    refused("a scaled part", FEED, "'ActS' is scaled, mirrored or sheared in the world")
    lower.scale = (1.0, 1.0, 1.0)
    tip.hide_viewport = True
    bpy.context.view_layer.update()
    refused("a hidden end", {"object_name": "Loose", "start": "Tank:port_a", "end": "Tip", "radius": 0.02}, "Blender does not evaluate 'Tip' in this view layer")
    tip.hide_viewport = False
    bpy.context.view_layer.update()
    if len(sys.argv) > sys.argv.index("--") + 2:
        bpy.ops.wm.save_as_mainfile(filepath=sys.argv[sys.argv.index("--") + 2])
except Exception:  # noqa: BLE001  whatever it was, it is a failed check with a name, not a missing result file
    check(f"no uncaught error in section: {SECTION[0]}", False, traceback.format_exc().splitlines()[-6:])
finally:
    R["ok"] = all(c["ok"] for c in R["checks"])
    R["readings"] = {name: float(f"{value:.2g}") for name, value in sorted(R["readings"].items())}
    seconds = R.pop("seconds")  # wall time is this machine's: printed, and kept out of the result file
    Path(OUT + ".result.json").write_text(json.dumps(R, indent=1, default=str), encoding="utf-8")
    for c in R["checks"]:
        print("CHECK", "ok  " if c["ok"] else "FAIL", c["name"], "" if c["ok"] else c["detail"], flush=True)
    print("READINGS", R["readings"], flush=True)
    print("SECONDS", seconds, flush=True)
sys.exit(0 if R["ok"] else 1)
