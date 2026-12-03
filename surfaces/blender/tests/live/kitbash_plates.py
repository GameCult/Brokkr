"""Live proof, in a background Blender, of brokkr_kitbash.plates through run_intent: a plate table written onto a
mechanical-kit link under a pin, each plate's mesh, fit children and anchor empties against plate.build's own answer
under the frame, the Kit Bevels, joints unchanged by the plates, a roll of the pin carrying every plate, a hose between
two port empties either side of the pin across its range, a rebuild in place, each refusal leaving the scene as it
was, and a slab with a fit row of every kind written into a child per material. Not part of the unittest run: it needs Blender.

  blender --background --factory-startup --python-exit-code 1 --python surfaces/blender/tests/live/kitbash_plates.py -- <out>

Run it with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories (it refuses
without them). <out> is an absolute path; writes <out>.result.json and exits 1 when a check failed.

Bounds follow lodur:ruling:deterministic-bound-margin: each sits at the geometric mean of the shipped worst reading
and the least claimed mutant's, both written beside it; the result file carries the readings.

The checks run inside one try: an uncaught error is a failed check that names the section it happened in, and the
result file is written and the checks printed whatever happened.
"""
import copy
import importlib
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
from mathutils import Euler, Matrix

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

reference = types.ModuleType("brokkr_kitbash_plates")  # plate.py as the unit tests load it: what every reading here is taken against
reference.__path__ = [str(SURFACE / "brokkr_kitbash")]
sys.modules["brokkr_kitbash_plates"] = reference
plate = importlib.import_module("brokkr_kitbash_plates.plate")

sys.path.append(str(SURFACE))
bpy.ops.wm.read_factory_settings(use_empty=True)
for module in ("brokkr_mesh_polish", "brokkr_kitbash"):
    addon_utils.enable(module, default_set=True)
target = bt.BrokkrBlenderTarget(bpy)
WORK = Path(tempfile.mkdtemp(prefix="brokkr-kitbash-plates-"))
target.configure_action_dirs("", str(WORK))
target.reload_host_actions()
R = {"blender": bpy.app.version_string, "checks": [], "hostErrors": target.host_actions()[1], "readings": {}, "reports": {}}
COUNT, SECTION = [0], ["setup"]
# The mutants of brokkr_kitbash.plates this suite was run against, each failing a check: X1 the frame applied twice (the
# basis host_world @ frame); X2 a rebuild that deletes the plate and makes it again; X3 an anchor left at its plate's
# origin; X4 a plate written with no parent; X5 the host's inverse as the parent inverse; X6 a kept anchor not moved; X7
# the plate's Kit Bevel at shell's 30 degrees; X8 the panels' at 12; X9 a fit child parented to the host; X10 an
# anchor's basis under the frame again; X11 stale children kept; X12 no sharp_face written; X13 no material refusal;
# X14 no refusal of a taken child or anchor name; X15 a row's fittings not written (plan leaves entry["fits"] out); X16 no
# refusal of a fit's missing material.
#
# Metres between a written vertex in the world (the object's matrix_world on its mesh's own coordinates) and the same
# vertex of plate.build's answer under the frame this script holds, over every plate and fit child of the suite; inf
# when a face differs or is smooth. Shipped worst 8.5e-08 (float32 meshes and matrices); least claimed mutant 1.7 (X1);
# the geometric mean, separation 4400 each side.
WRITTEN = 3.8e-4
# Largest entry of an anchor empty's matrix_world minus the frame @ plate.build's anchor matrix. Shipped worst 2.2e-07;
# least claimed mutant 0.041 (X6, on the rebuild that moves a port 0.05 along its face; X3 reads 1.5, X10 1.4);
# separation 430 each side.
ANCHORED = 9.5e-5
# Largest entry of matrix_world after a roll of the pin minus (the shin's own motion @ matrix_world before), over
# every plate, fit child and anchor on the shin. Shipped worst 1.0e-07; least claimed mutant 0.23 (X4: the plate stays
# where it stood); separation 1500 each side.
CARRIED = 1.5e-4
# Largest entry of a kept anchor's basis after a rebuild minus plate.build's matrix for the rebuilt row. Shipped worst
# 2.1e-07; least claimed mutant 0.049 (X6); separation 480 each side.
MOVED = 1.0e-4
# Metres along a port's z between the port, as plate.build places it on the panel's top, and the nearest hose vertex
# within 1.5 hose radii of it; 1 when no vertex stands that near, or no hose was made. Shipped worst 3.9e-08; least
# claimed mutant 1 (X10: the hose is routed from where the empty stands, off the plate; under X1, X3 and X4 hose
# refuses); separation 5000 each side.
PORTED = 2.0e-4
RADIUS, CLEARANCE = 0.006, 0.005


def check(name, ok, detail=None):
    R["checks"].append({"name": name, "ok": bool(ok), "detail": None if ok else detail})  # what was seen, when it was not what was promised


def reading(name, value):
    R["readings"][name] = max(R["readings"].get(name, 0.0), float(value))
    return float(value)


def section(name):
    SECTION[0] = name
    print("SECTION", name, flush=True)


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
    return {o.name: (o.parent and o.parent.name, o.type, o.session_uid, np.round(np.array(o.matrix_basis), 6).tolist(), np.round(np.array(o.matrix_parent_inverse), 6).tolist(),
                     {k: repr(o[k]) for k in sorted(o.keys())}, [(m.name, m.type, m.show_viewport) for m in o.modifiers],
                     o.data.name if o.type == "MESH" else None, len(o.data.polygons) if o.type == "MESH" else None,
                     [s.material and s.material.name for s in o.material_slots],
                     np.round(points(o)[:8], 6).tolist() if o.type == "MESH" else None)
            for o in bpy.data.objects}, sorted(m.name for m in bpy.data.meshes), sorted(c.name for c in bpy.data.collections)


def refused(label, fields, expected):
    state = scene_state()
    receipt, _ = send("brokkr_kitbash.plates", **fields)
    check(f"refused, scene unchanged: {label}", receipt["status"] != "accepted" and expected in str(receipt["message"]) and scene_state() == state,
          [receipt["status"], receipt["message"]])


def place(name, part, params=""):
    send("brokkr_kitbash.place_part", part=part, object_name=name, params=params)
    return bpy.data.objects[name]


def points(obj):
    out = np.zeros(3 * len(obj.data.vertices))
    obj.data.vertices.foreach_get("co", out)
    return out.reshape(-1, 3)


def world(obj):
    return np.array(obj.matrix_world, dtype=np.float64)


def under(matrix, V):
    return np.asarray(V) @ matrix[:3, :3].T + matrix[:3, 3]


def joined(parts):
    """Meshes (V, faces) as one: the vertices in order, and each face's vertex indices."""
    offsets = np.cumsum([0] + [len(V) for V, _ in parts[:-1]])
    return np.vstack([V for V, _ in parts]), [[int(k + offset) for k in face] for (_, faces), offset in zip(parts, offsets) for face in faces]


def written(obj, frame, parts):
    """How far the object's mesh stands, in the world, from the meshes (V, faces) under frame; inf when the vertex
    count, a face or a smooth face differs."""
    V, faces = joined(parts)
    if len(obj.data.vertices) != len(V) or [list(p.vertices) for p in obj.data.polygons] != faces or any(p.use_smooth for p in obj.data.polygons):
        return math.inf
    return float(np.abs(under(world(obj), points(obj)) - under(frame, V)).max())


def off(V, port):
    """Metres along a port's z between the port and the nearest of the vertices within 1.5 hose radii of it; 1 when
    none stands that near."""
    near = V[np.linalg.norm(V - port[:3, 3], axis=1) < 1.5 * RADIUS]
    return abs(float(((near - port[:3, 3]) @ port[:3, 2]).min())) if len(near) else 1.0


def bevel(obj):
    modifier = obj.modifiers.get("Kit Bevel")
    return None if modifier is None else (round(modifier.width, 6), round(math.degrees(modifier.angle_limit), 4), modifier.segments, modifier.limit_method)


def fits_of(entry, row):
    """{material: [meshes]} of what a built entry's fit children hold: panels, bolts, then the row's fittings."""
    held = {}
    if row["clad"]:
        for material, mesh in ((row["clad"]["mat"], entry["panels"]), (row["clad"]["bolt_mat"], entry["bolts"])):
            if len(mesh[1]):
                held.setdefault(material, []).append(mesh)
    for material, mesh in entry["fits"].items():
        held.setdefault(material, []).append(mesh)
    return held


def proven(label, document, side, prefix, host, frame, report):
    """Every object one accepted call wrote, against plate.build of the same document: the plates' meshes, parents,
    bases, bevels and properties, each fit child, each anchor empty, and the report's rows."""
    table = plate.check(document)
    built = plate.build(table, side)
    host_world = world(host) if host else np.eye(4)
    ok, detail, rows = True, [], []
    for entry in built:
        row, name = table["plates"][entry["row"]], prefix + entry["name"]
        obj = bpy.data.objects.get(name)
        if obj is None or obj.type != "MESH":
            ok, detail = False, detail + [f"{name}: not made"]
            continue
        apart = reading("written", written(obj, frame, [entry["solid"]]))
        basis = np.abs(np.array(obj.matrix_basis) - np.linalg.inv(host_world) @ frame).max()
        facts = {"apart": apart < WRITTEN, "parent": obj.parent == host, "inverse": np.array_equal(np.array(obj.matrix_parent_inverse), np.eye(4)), "basis": basis < WRITTEN,
                 "bevel": bevel(obj) == ((round(row["bevel"], 6), 12.0, 2, "ANGLE") if row["bevel"] > 0 else None), "kind": obj.get("plate_kind") == "hard",
                 "record": json.loads(obj.get("kit_plate", "null")) == {**row, "side": entry["side"], "prefix": prefix},
                 "material": obj.material_slots[0].material.name == row["mat"], "noPart": "kit_part" not in obj}
        held = fits_of(entry, row)
        children = sorted(child.name for child in obj.children if child.type == "MESH")
        facts["children"] = children == sorted(f"{name}.fit.{material}" for material in held)
        for material, parts in held.items():
            child = bpy.data.objects.get(f"{name}.fit.{material}")
            if child is None or child.parent != obj:
                facts[f"fit {material}"] = False
                continue
            panels = bool(row["clad"]) and material == row["clad"]["mat"]
            facts[f"fit {material}"] = (reading("written", written(child, frame, parts)) < WRITTEN and np.array_equal(np.array(child.matrix_basis), np.eye(4))
                                        and np.array_equal(np.array(child.matrix_parent_inverse), np.eye(4)) and [s.material.name for s in child.material_slots] == [material]
                                        and bevel(child) == ((round(row["clad"]["bevel"], 6), 20.0, 1, "ANGLE") if panels and row["clad"]["bevel"] > 0 else None))
        empties = sorted(child.name for child in obj.children if child.type == "EMPTY" and "kit_anchor" in child)
        names = []
        for anchor in entry["anchors"]:
            mark = anchor["kind"] == "mark"
            names.append(f"{name}.{'mark' if mark else 'port'}.{anchor['name']}")
            empty = bpy.data.objects.get(names[-1])
            if empty is None or empty.parent != obj or empty.type != "EMPTY":
                facts[names[-1]] = False
                continue
            record = {"kind": "mark", "id": anchor["name"], "height": anchor["height"]} if mark else {"kind": "hose_port", "name": anchor["name"]}
            facts[names[-1]] = (reading("anchored", np.abs(world(empty) - frame @ np.array(anchor["matrix"])).max()) < ANCHORED and json.loads(empty.get("kit_anchor", "null")) == record
                                and np.array_equal(np.array(empty.matrix_parent_inverse), np.eye(4)))
        facts["anchors"] = empties == sorted(names)
        rows.append({"name": name, **entry["report"], "anchors": names})
        if not all(facts.values()):
            ok, detail = False, detail + [f"{name}: {[k for k, v in facts.items() if not v]}"]
    reported = report and [{k: v for k, v in row.items() if k != "rebuilt"} for row in report["plates"]]
    check(f"written-is-built: {label}", ok and reported == rows and report["host"] == (host.name if host else None) and report["side"] == side, detail or [reported, rows])
    return table, built


try:
    section("knee")
    for name in ("khaki", "olive_light", "gunmetal", "steel"):
        bpy.data.materials.new(name)
    STRUT = "length=0.8;width=0.08;thickness=0.05"
    thigh = place("Thigh", "strut", STRUT)
    send("setObjectTransform", targetObjectName="Thigh", location=[0.3, -0.2, 0.1], rotationEuler=[0.2, -0.3, 0.5])  # no frame here is the identity
    shin = place("Shin", "strut", STRUT)
    send("brokkr_kitbash.attach", object_name="Shin", socket="end_a", parent_name="Thigh", parent_socket="end_b_back", roll=0.0)
    send("brokkr_kitbash.joint", object_name="Shin", record=json.dumps({"limits": [-20, 20]}))
    bpy.context.view_layer.update()
    _, joints_before = send("brokkr_kitbash.joints", object_name="Thigh")
    count = len(bpy.data.objects)

    def slab(name, at, port, more=None):
        """A plate facing the link's -y, 0.3 by 0.5, with one panel, a hose port on it and a numeral under it."""
        return {"name": name, "mat": "khaki", "bevel": 0.006,
                "slab": {"at": at, "normal": [0, -1, 0], "up": [0, 0, 1], "outline": {"w": 0.3, "h": 0.5, "clip": 0.04}, "thick": 0.04},
                "clad": {"mat": "olive_light", "min_area": 0.01, "lifts": [0.01, 0.015], "inset": 0.03, "gap": 0.02, "split": 99.0, "seed": 7, "bolt_r": 0.008, **(more or {})},
                "fits": [{"kind": "hose_port", "name": port[0], "at": port[1]}, {"kind": "mark", "id": "num", "at": [0.0, -0.15], "height": 0.08}]}

    def doc(*rows):
        return {"schema": "brokkr.plates.v0", "plates": [copy.deepcopy(r) for r in rows]}

    THIGH = doc(slab("Guard", [0.0, -0.12, 0.35], ("feed", [0.0, 0.1])))
    SHIN = doc(slab("Guard", [0.0, -0.115, 0.45], ("return", [0.0, -0.1]), {"bevel": 0.009}))
    section("on the links")
    receipt, report = send("brokkr_kitbash.plates", host="Thigh", prefix="Thigh.", table=json.dumps(THIGH))
    check("plates on the thigh are accepted and none is a rebuild", receipt["status"] == "accepted" and [row["rebuilt"] for row in report["plates"]] == [False], [receipt["status"], receipt["message"]])
    R["reports"]["thigh"] = report
    bpy.context.view_layer.update()
    _, thigh_built = proven("a plate on the thigh, the frame the host's", THIGH, 1, "Thigh.", thigh, world(thigh), report)
    receipt, report = send("brokkr_kitbash.plates", host="Shin", prefix="Shin.", table=json.dumps(SHIN))
    bpy.context.view_layer.update()
    shin_table, shin_built = proven("a plate on the shin, under the pin", SHIN, 1, "Shin.", shin, world(shin), report)
    guard = bpy.data.objects["Thigh.Guard"]
    check("a plate with a panel and its bolts has two fit children and two anchors, and the panel's child alone a bevel",
          sorted(c.name for c in guard.children) == ["Thigh.Guard.fit.gunmetal", "Thigh.Guard.fit.olive_light", "Thigh.Guard.mark.num", "Thigh.Guard.port.feed"]
          and len(bpy.data.objects["Thigh.Guard.fit.gunmetal"].data.polygons) == len(thigh_built[0]["bolts"][1]) > 0 and bevel(bpy.data.objects["Shin.Guard.fit.olive_light"]) == (0.009, 20.0, 1, "ANGLE")
          and len(bpy.data.objects) == count + 10, [sorted(c.name for c in guard.children), len(bpy.data.objects["Thigh.Guard.fit.gunmetal"].data.polygons), len(bpy.data.objects) - count])
    _, joints_after = send("brokkr_kitbash.joints", object_name="Thigh")
    check("roll-carries: joints lists the same rows with the plates as without", joints_before is not None and joints_after == joints_before, joints_after)
    _, parts = send("brokkr_kitbash.report")
    check("a plate is no kit part: report lists the two struts", parts is not None and [row["object"] for row in parts["parts"]] == ["Shin", "Thigh"], parts and [row.get("object") for row in parts["parts"]])

    section("a frame of its own")
    F = np.array(Matrix.Translation((1.5, 0.4, -0.3)) @ Euler((0.7, 0.2, -1.1)).to_matrix().to_4x4(), dtype=np.float64)
    TWO = doc({"name": "Wing", "mat": "khaki", "bevel": 0.004, "sides": "both",
               "slab": {"at": [0.4, 0.1, 0.0], "normal": [1, 0.2, 0.1], "outline": [[-0.2, 0.3], [0.2, 0.3], [0.3, 0.0], [0.2, -0.3], [-0.2, -0.3]], "thick": 0.05},
               "clad": {"mat": "steel", "bolt_mat": "steel", "min_area": 0.01, "lifts": [0.01, 0.02], "inset": 0.03, "gap": 0.02, "split": 0.1, "seed": [3, 4], "bolt_r": 0.006},
               "fits": [{"kind": "hose_port", "name": "p", "at": [0.0, 0.0], "lift": 0.01}]},
              {"name": "Lump", "mat": "gunmetal", "points": [[0, 0, 0], [0.2, 0, 0], [0, 0.2, 0], [0, 0, 0.2], [0.15, 0.15, 0.15]]})
    for side, prefix in ((1, "F."), (-1, "G.")):
        receipt, report = send("brokkr_kitbash.plates", host="Thigh", prefix=prefix, frame=json.dumps(F.tolist()), side=side, table=json.dumps(TWO))
        bpy.context.view_layer.update()
        check(f"plates under a stated frame are accepted at side {side}", receipt["status"] == "accepted", [receipt["status"], receipt["message"]])
        proven(f"a two-sided row and a bare one under a stated frame, side {side}: panels and bolts of one material are one child", TWO, side, prefix, thigh, F, report)
    check("a bare plate has no child and no bevel; a two-sided row is two plates",
          not bpy.data.objects["F.Lump"].children and bevel(bpy.data.objects["F.Lump"]) is None and all(name in bpy.data.objects for name in ("F.Wing.R", "F.Wing.L", "G.Wing.R", "G.Wing.L")), None)
    receipt, report = send("brokkr_kitbash.plates", prefix="Free.", table=json.dumps(TWO))
    bpy.context.view_layer.update()
    proven("no host and no frame: the table's frame is the world", TWO, 1, "Free.", None, np.eye(4), report)

    section("roll")
    carried = [o for o in bpy.data.objects if o.name.startswith("Shin.")]
    stays = [o for o in bpy.data.objects if o.name.startswith(("Thigh.", "F.", "Free."))]
    before = {o.name: world(o) for o in carried + stays + [shin]}
    receipt, _ = send("brokkr_kitbash.roll", object_name="Shin", roll=15.0)
    bpy.context.view_layer.update()
    motion = world(shin) @ np.linalg.inv(before["Shin"])
    check("the roll moved the shin", receipt["status"] == "accepted" and np.abs(motion - np.eye(4)).max() > 0.05, receipt["message"])
    check("roll-carries: every plate, fit child and anchor on the shin stands at the roll @ where it stood", len(carried) == 5
          and reading("carried", max(np.abs(world(o) - motion @ before[o.name]).max() for o in carried)) < CARRIED, R["readings"])
    check("what stands on the thigh or on nothing stayed", all(np.array_equal(world(o), before[o.name]) for o in stays), None)
    send("brokkr_kitbash.roll", object_name="Shin", roll=0.0)
    bpy.context.view_layer.update()

    section("hose")
    ports = [bpy.data.objects["Thigh.Guard.port.feed"], bpy.data.objects["Shin.Guard.port.return"]]
    HOSE = {"object_name": "Feed", "start": ports[0].name, "end": ports[1].name, "radius": RADIUS, "clearance": CLEARANCE, "joint": json.dumps({"socket": "Shin:end_a_back", "standoff": 0.25})}
    receipt, report = send("brokkr_kitbash.hose", **HOSE)
    R["reports"]["hose"] = report
    check("hose-between-ports: a hose routes between the two plates' port empties through the pin point, clear across the pin's range",
          receipt["status"] == "accepted" and report["hoses"] == 1 and report["nonManifoldEdges"] == 0 and report["rolls"] >= 9 and report["clearance"] >= CLEARANCE
          and report["worstClearance"] >= CLEARANCE, [receipt["status"], receipt["message"], report])
    if receipt["status"] == "accepted":
        feed = bpy.data.objects["Feed"]
        bpy.context.view_layer.update()
        V = under(world(feed), points(feed))
        expected = [world(shin if index else thigh) @ np.array(next(a for a in plate.build(plate.check(SHIN if index else THIGH))[0]["anchors"] if a["kind"] == "hose_port")["matrix"]) for index in (0, 1)]
        check("hose-between-ports: each end stands on its port, as plate.build places it on the panel's top, and leaves along its z",
              all(reading("ported", off(V, port)) < PORTED for port in expected) and feed.parent == ports[0], R["readings"])
    else:
        reading("ported", 1.0)

    section("rebuild")
    wing = bpy.data.objects["F.Wing.R"]
    uid, mesh_uid = wing.session_uid, wing.data.session_uid
    foreign = bpy.data.objects.new("Foreign", None)
    bpy.context.scene.collection.objects.link(foreign)
    foreign.parent = wing
    later = wing.modifiers.new("Hers", "TRIANGULATE")
    wing.data.materials.append(bpy.data.materials["gunmetal"])
    AGAIN = copy.deepcopy(TWO)
    AGAIN["plates"][0]["slab"]["thick"] = 0.08
    AGAIN["plates"][0]["fits"] = [{"kind": "hose_port", "name": "p", "at": [0.05, 0.0], "lift": 0.01}, {"kind": "mark", "id": "n", "at": [0.0, 0.1], "height": 0.05}]
    port_uid = bpy.data.objects["F.Wing.R.port.p"].session_uid
    count = len(bpy.data.objects)
    receipt, report = send("brokkr_kitbash.plates", host="Thigh", prefix="F.", frame=json.dumps(F.tolist()), table=json.dumps(AGAIN))
    bpy.context.view_layer.update()
    check("rebuild-in-place: a second call on the same names reports every plate rebuilt", receipt["status"] == "accepted" and [row["rebuilt"] for row in report["plates"]] == [True, True, True],
          [receipt["status"], receipt["message"]])
    _, again_built = proven("the rebuilt plates are the changed table's", AGAIN, 1, "F.", thigh, F, report)
    check("rebuild-in-place: the plate is the object it was, on the mesh it had, with her child, her modifier after the Kit Bevel and her second material slot",
          bpy.data.objects["F.Wing.R"].session_uid == uid and wing.data.session_uid == mesh_uid and foreign.parent == wing and [m.name for m in wing.modifiers] == ["Kit Bevel", "Hers"]
          and [s.material.name for s in wing.material_slots] == ["khaki", "gunmetal"] and len(bpy.data.objects) == count + 2, [m.name for m in wing.modifiers])
    port = bpy.data.objects["F.Wing.R.port.p"]
    check("rebuild-in-place: a kept anchor is the empty it was, moved to the row's new place", port.session_uid == port_uid
          and reading("moved", np.abs(np.array(port.matrix_basis) - np.array(next(a for a in again_built[0]["anchors"] if a["name"] == "p")["matrix"])).max()) < MOVED, R["readings"])
    BARE = copy.deepcopy(AGAIN)
    del BARE["plates"][0]["clad"]
    BARE["plates"][0]["fits"] = [{"kind": "mark", "id": "n", "at": [0.0, 0.1], "height": 0.05}]
    receipt, report = send("brokkr_kitbash.plates", host="Thigh", prefix="F.", frame=json.dumps(F.tolist()), table=json.dumps(BARE))
    bpy.context.view_layer.update()
    proven("a rebuild without clad removes the fit child, and the anchor the row no longer names", BARE, 1, "F.", thigh, F, report)
    check("rebuild-in-place: the dropped child and anchor are gone, her child stays, and no mesh is left behind",
          "F.Wing.R.fit.steel" not in bpy.data.objects and "F.Wing.R.port.p" not in bpy.data.objects and foreign.parent == wing and "F.Wing.R.fit.steel" not in bpy.data.meshes
          and len(bpy.data.objects) == count + 2 - 4, sorted(o.name for o in bpy.data.objects))
    receipt, report = send("brokkr_kitbash.plates", host="Shin", prefix="F.", table=json.dumps(AGAIN))
    bpy.context.view_layer.update()
    proven("a rebuild onto another host and frame makes the child and anchor again", AGAIN, 1, "F.", shin, world(shin), report)
    check("rebuild-in-place: still the same object", bpy.data.objects["F.Wing.R"].session_uid == uid and wing.parent == shin, None)

    section("refusals")
    ONE = doc({"name": "Lump", "mat": "gunmetal", "points": [[0, 0, 0], [0.2, 0, 0], [0, 0.2, 0], [0, 0, 0.2]]})
    CLAD = slab("Guard", [0.0, -0.12, 0.35], ("feed", [0.0, 0.1]))
    call = lambda document, **more: {"host": "Thigh", "prefix": "N.", "table": json.dumps(document), **more}  # noqa: E731
    refused("a table the format refuses, by its path", call(doc({**ONE["plates"][0], "colour": "red"})), "table: plates[0].colour: unknown key")
    refused("a row that bounds no solid", call(doc({"name": "Flat", "mat": "gunmetal", "points": [[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]]})), "table: plates[0]")
    refused("a table that is not JSON", call(ONE, table="{"), "table is not JSON")
    refused("a row material the file lacks", call(doc({**ONE["plates"][0], "mat": "brass"})), "table.plates[0].mat: no material named 'brass'")
    refused("a clad material the file lacks", call(doc({**CLAD, "clad": {**CLAD["clad"], "mat": "brass"}})), "table.plates[0].clad.mat: no material named 'brass'")
    refused("a bolt material the file lacks", call(doc({**CLAD, "clad": {**CLAD["clad"], "bolt_mat": "brass"}})), "table.plates[0].clad.bolt_mat: no material named 'brass'")
    refused("a second row's missing material, after a first row that would be written", call(doc(ONE["plates"][0], {**ONE["plates"][0], "name": "Other", "mat": "brass"})), "table.plates[1].mat")
    refused("a host that is not there", call(ONE, host="Hip"), "host: no object named 'Hip'")
    scaled = bpy.data.objects.new("Scaled", None)
    bpy.context.scene.collection.objects.link(scaled)
    scaled.scale = (1.0, 2.0, 1.0)
    bpy.context.view_layer.update()
    refused("a host that is scaled", call(ONE, host="Scaled"), "'Scaled' is scaled, mirrored or sheared")
    eye = np.eye(4)
    refused("a frame that is not JSON", call(ONE, frame="[[1, 0"), "frame is not JSON")
    refused("a frame of three rows", call(ONE, frame=json.dumps(eye[:3].tolist())), "frame must be a JSON array of 4 rows of 4 finite numbers")
    refused("a frame with a number that is not finite", call(ONE, frame=json.dumps(eye.tolist()).replace("1.0", "NaN", 1)), "frame must be a JSON array of 4 rows of 4 finite numbers")
    refused("a frame that scales", call(ONE, frame=json.dumps((eye * [2, 1, 1, 1]).tolist())), "frame is not rigid")
    refused("a frame that mirrors", call(ONE, frame=json.dumps((eye * [-1, 1, 1, 1]).tolist())), "frame is not rigid")
    refused("a frame whose last row is no frame's", call(ONE, frame=json.dumps((eye + np.outer([0, 0, 0, 1], [0.5, 0, 0, 0])).tolist())), "frame is not rigid")
    refused("side 0", call(ONE, side=0), "side must be 1 or -1")
    refused("a prefix with a character the names do not take", call(ONE, prefix="a-b"), "prefix 'a-b' must be 0 to 32 characters")
    refused("a plate's name taken by an object plates did not make", call(ONE, prefix="", table=json.dumps(doc({**ONE["plates"][0], "name": "Shin"}))), "an object named 'Shin' exists and is no plate")
    stray = bpy.data.objects.new("N.Guard.fit.olive_light", bpy.data.meshes.new("stray"))
    bpy.context.scene.collection.objects.link(stray)
    refused("a fit child's name taken, the plate new", call(doc(CLAD)), "an object named 'N.Guard.fit.olive_light' exists and is not this plate's")
    stray.name = "Thigh.Guard.port.spare"
    spare = copy.deepcopy(THIGH)
    spare["plates"][0]["fits"].append({"kind": "hose_port", "name": "spare", "at": [0.05, 0.0]})
    refused("an anchor's name taken by an object that is no child of the plate, on a rebuild", call(spare, prefix="Thigh."), "an object named 'Thigh.Guard.port.spare' exists and is not this plate's")
    refused("a row whose name is another row's fit child", call(doc(CLAD, {**ONE["plates"][0], "name": "Guard.fit.gunmetal"})), "the name 'N.Guard.fit.gunmetal' is made twice")
    refused("a made name over 63 bytes", call(doc({**CLAD, "name": "G" * 40}), prefix="P" * 20), "bytes, over the 63 an object's name holds")
    refused("a host that is the plate", call(THIGH, host="Thigh.Guard", prefix="Thigh."), "a plate is no host of itself")
    refused("a host under the plate", call(THIGH, host="Thigh.Guard.port.feed", prefix="Thigh."), "a plate is no host of itself")
    many = doc(*[{"name": f"a{index:03d}", "mat": "gunmetal", "points": [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]]} for index in range(256)])
    refused("a report a receipt does not carry", call(many, table=json.dumps(many, separators=(",", ":"))), "over the 16000 a receipt carries")
    twin = bpy.data.objects.new("Twin", guard.data)
    bpy.context.scene.collection.objects.link(twin)
    refused("a plate that shares its mesh", call(THIGH, prefix="Thigh."), "'Thigh.Guard' shares its mesh")
    bpy.data.objects.remove(twin)
    receipt, _ = send("brokkr_kitbash.freeze", object_name="Thigh.Guard")
    refused("a frozen plate", call(THIGH, prefix="Thigh."), "'Thigh.Guard' is frozen")
    send("brokkr_kitbash.thaw", object_name="Thigh.Guard")
    receipt, report = send("brokkr_kitbash.plates", host="Thigh", prefix="Thigh.", table=json.dumps(THIGH))
    bpy.context.view_layer.update()
    check("thawed, the plate is rebuilt", receipt["status"] == "accepted" and report["plates"][0]["rebuilt"], [receipt["status"], receipt["message"]])
    proven("the thawed plate", THIGH, 1, "Thigh.", thigh, world(thigh), report)

    section("fittings")
    for name in ("pit", "machine"):
        bpy.data.materials.new(name)
    KIT = slab("Kit", [0.0, -0.3, 0.3], ("feed", [0.0, 0.1]))
    KIT["sides"] = "both"
    KIT["fits"] += [{"kind": "bolts", "inset": 0.012, "spacing": 0.08, "params": "r=0.006", "mat": "gunmetal"},
                    {"kind": "part", "part": "slot", "at": [0.0, 0.18], "params": "w=0.08; h=0.02", "mat": "khaki"},
                    {"kind": "part", "part": "pit", "at": [0.0, 0.18], "params": "w=0.08; h=0.02", "mat": "pit"},
                    {"kind": "part", "part": "vents", "at": [-0.06, 0.03], "params": "w=0.06; h=0.012; count=3", "mat": "khaki"},
                    {"kind": "part", "part": "pit", "at": [-0.06, 0.03], "params": "w=0.06; h=0.012; depth=0.01; count=3; pitch=0.0324", "mat": "pit"},
                    {"kind": "part", "part": "access_port", "at": [0.07, -0.1], "params": "r=0.03", "mat": "machine"},
                    {"kind": "part", "part": "port_bolts", "at": [0.07, -0.1], "params": "r=0.03", "mat": "gunmetal"},
                    {"kind": "part", "part": "handle", "at": [-0.07, -0.1], "roll": 90.0, "params": "length=0.1; lift=0.04; r=0.004", "mat": "gunmetal"},
                    {"kind": "part", "part": "eye", "at": [0.08, 0.12], "lift": 0.002, "params": "size=0.03", "mat": "gunmetal"},
                    {"kind": "part", "part": "louvres", "at": [0.0, -0.18], "params": "w=0.1; h=0.1; n=3; depth=0.02; frame=0.02", "mat": "steel"},
                    {"kind": "step", "outline": [[-0.1, -0.06], [0.1, -0.06], [0.1, 0.06], [-0.1, 0.06]], "at": [0.0, 0.0], "lift": 0.012, "mat": "olive_light", "bolt_mat": "steel"}]
    FITS = doc(KIT)
    before = scene_state()
    refused("a fit whose material is not in the file", call(doc({**KIT, "fits": KIT["fits"] + [{"kind": "part", "part": "bolt", "at": [0, 0], "mat": "brass"}]}), prefix="Fit."), "table.plates[0].fits[13].mat: no material named 'brass'")
    refused("a step whose bolts' material is not in the file", call(doc({**KIT, "fits": [{**KIT["fits"][-1], "bolt_mat": "brass"}]}), prefix="Fit."), "table.plates[0].fits[0].bolt_mat: no material named 'brass'")
    refused("a part the fittings kit does not have", call(doc({**KIT, "fits": [{"kind": "part", "part": "rivet", "at": [0, 0], "mat": "steel"}]}), prefix="Fit."), "table: plates[0].fits[0].part: 'rivet' is no part of the fittings kit")
    check("refused, the fittings call left the scene as it was", scene_state() == before)
    receipt, report = send("brokkr_kitbash.plates", host="Thigh", prefix="Fit.", table=json.dumps(FITS))
    bpy.context.view_layer.update()
    check("a slab with a fit row of every kind is accepted", receipt["status"] == "accepted", [receipt["status"], receipt["message"]])
    R["reports"]["fittings"] = report
    _, fit_built = proven("a row of every fit kind, on both sides", FITS, 1, "Fit.", thigh, world(thigh), report)
    mats = ["gunmetal", "khaki", "machine", "olive_light", "pit", "steel"]
    for side in "RL":
        kit_plate = bpy.data.objects.get(f"Fit.Kit.{side}")
        check(f"fits-written: Kit.{side} has a fit child per material, the fittings beside the panels and their bolts",
              kit_plate is not None and sorted(c.name for c in kit_plate.children if c.type == "MESH") == [f"Fit.Kit.{side}.fit.{m}" for m in mats]
              and bevel(bpy.data.objects[f"Fit.Kit.{side}.fit.olive_light"]) == (0.012, 20.0, 1, "ANGLE") and bevel(bpy.data.objects[f"Fit.Kit.{side}.fit.pit"]) is None,
              kit_plate and sorted(c.name for c in kit_plate.children))
    check("the report counts what stands: the rim's bolts, nine parts and a step", report is not None and [row["fits"] for row in report["plates"]] == [fit_built[0]["report"]["fits"]] * 2
          and fit_built[0]["report"]["fits"] > 11, report and [row.get("fits") for row in report["plates"]])
    BARE = doc({**KIT, "fits": KIT["fits"][:3]})
    receipt, report = send("brokkr_kitbash.plates", host="Thigh", prefix="Fit.", table=json.dumps(BARE))
    bpy.context.view_layer.update()
    proven("rebuilt with the rim's bolts alone", BARE, 1, "Fit.", thigh, world(thigh), report)
    check("a rebuild removes the fit children it no longer makes", sorted(c.name for c in bpy.data.objects["Fit.Kit.R"].children if c.type == "MESH") == ["Fit.Kit.R.fit.gunmetal", "Fit.Kit.R.fit.olive_light"]
          and "Fit.Kit.R.fit.pit" not in bpy.data.objects, sorted(c.name for c in bpy.data.objects["Fit.Kit.R"].children))
except Exception:  # noqa: BLE001  whatever it was, it is a failed check with a name, not a missing result file
    check(f"no uncaught error in section: {SECTION[0]}", False, traceback.format_exc().splitlines()[-6:])
finally:
    R["ok"] = all(c["ok"] for c in R["checks"])
    R["readings"] = {name: float(f"{value:.2g}") for name, value in sorted(R["readings"].items())}
    Path(OUT + ".result.json").write_text(json.dumps(R, indent=1, default=str), encoding="utf-8")
    for c in R["checks"]:
        print("CHECK", "ok  " if c["ok"] else "FAIL", c["name"], "" if c["ok"] else c["detail"], flush=True)
    print("READINGS", R["readings"], flush=True)
sys.exit(0 if R["ok"] else 1)
