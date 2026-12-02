"""Live proof, in a background Blender, of brokkr_kitbash.ribs through run_intent: ribs that stand a standoff behind a
cage's plate along the plate's own normal, however it leans, and in their planes, that follow a crease tighter than they
reach, that stop at a port, run behind a panel break and under a recess, that take their side from the cage's normals, longerons through the ribs of a cage a plane cuts twice, lightening holes through crossing
ribs, and the refusals. Not part of the unittest run: it needs Blender.

  blender --background --factory-startup --python-exit-code 1 --python surfaces/blender/tests/live/kitbash_ribs.py -- <out>

Run it with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories (it refuses
without them). <out> is an absolute path; writes <out>.result.json and exits 1 when a check failed.

Bounds follow lodur:ruling:deterministic-bound-margin: each sits at the geometric mean of the shipped worst reading
and the least claimed mutant's, both written beside it; the result file carries the readings. The checks run inside
one try: an uncaught error is a failed check that names its section, and the result file is always written.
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

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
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
WORK = Path(tempfile.mkdtemp(prefix="brokkr-kitbash-ribs-"))
target.configure_action_dirs("", str(WORK))
target.reload_host_actions()
R = {"blender": bpy.app.version_string, "checks": [], "hostErrors": target.host_actions()[1], "readings": {}}
COUNT, SECTION = [0], ["setup"]
STANDOFF, DEPTH, THICKNESS = 0.04, 0.06, 0.014
SIZES = {"standoff": STANDOFF, "depth": DEPTH, "thickness": THICKNESS}
# Metres between the standoff and how near a rib's outer edge comes to the plate's inner face, at each point of the edge,
# on the pod: a doubly curved wall that leans up to 30 degrees out of a rib's plane. Shipped worst 7.5e-05 (the edge is
# moved in by one distance for the whole rib, what its nearest vertex was short); least claimed mutant 0.00081 (O2, the
# rib's half thickness, which a leaning plate comes nearer, left out of the edge: the measure then moves the whole rib);
# the geometric mean, separation 3.3 each side. U1 reads 0.00017 and M2 0.00013 and die at STOOD and RING; S1 0.025.
FIT = 2.5e-4
# The same on cages of flat facets, where it is exact: cones whose wall leans 0, 30, 45 and 60 degrees out of the plane, a
# cylinder whose Solidify is negative, a hipped box, a crease and a dish. Shipped worst 6.4e-08 (float32 meshes); least
# claimed mutant 0.0003 (O2 at 60 degrees); the geometric mean, separation 68 each side. U1 (every Solidify read as not
# even) reads 0.00051, V1 0.003, S1 (the plate's outer face taken for its inner) 0.032.
STOOD = 4.4e-6
# A cone's rib or a hipped box's, over the ring between the section's two offsets times the thickness, less 1. Shipped worst 2.1e-06;
# least claimed mutant 1.8e-05 (L1, a corner of two distances never mitred); the geometric mean, separation 2.9 each side.
# M2 (the edge's corners left as chords) reads 0.00047, O2 0.0017.
RING = 6.1e-6
# A rib inside a crease, over the true clipped offset's area times the thickness, less 1. Shipped 2.3e-07 (the edge's
# corner is where the offset faces meet); least claimed mutant 0.00051 (M2, a chord across it); the geometric mean,
# separation 47 each side. U2 reads 0.0014, U1 0.031, A2 (an end of the section that finds no offset surface) 0.051, X1
# (nothing left out where the offset surface folded) 0.07. tests/test_kitbash.py CREASED is core.band's own, on the same polyline.
CREASED = 1.1e-5
# Metres between the standoff and how near the rib comes to the plate where a plane tilted 64 degrees cuts a prism of 24
# flat sides. Shipped 2.1e-05 (one move for the whole rib, 0.0006 along the plane); least claimed mutant 5.5e-05 (V1, an
# offset clipped at its own distance); the geometric mean, separation 1.6 each side. U1 reads 0.00014, O2 0.00032, E1
# (the edge never measured against the plate and moved in) 0.00059, G1 0.037. Before cut-kit-ribs.h3 it read 0.007.
TILTED = 3.4e-5
# The same on spheres of radius 1 and 0.6 cut 60 degrees off their middle, standoffs 0.04 and 0.01. Shipped worst 9.7e-08;
# least claimed mutant 5.9e-07 (U2, every Solidify read as even: an icosphere's faces meet at unequal angles); the
# geometric mean, separation 2.5 each side. C1 reads 1.5e-05, U1 5.6e-05, O2 0.00016, E1 0.0014, G1 0.024. Before
# cut-kit-ribs.h3 they read 0.020, and at radius 0.6 and standoff 0.01 the rib stood 0.006 through the inner face.
ROUND = 2.4e-7
# The same on a box whose Solidify is not even (Blender's default). Shipped 8.3e-09; least claimed mutant 0.018 (U2, the
# plate read as its Solidify's thickness behind every face, as before cut-kit-ribs.h3); the geometric mean, separation
# 1500 each side. S1 reads 0.038.
UNEVEN = 1.2e-5
# Metres a rib vertex stands off its plane beyond half the rib's thickness. Shipped worst 1.4e-07 (float32 meshes);
# least claimed mutant 0.007 (KP, a rib twice as thick across its plane); separation 220 each side.
PLANAR = 3.1e-5
# Metres from the port's opening to the nearest vertex of a rib, post or hole, along the section: the least is the
# worst. Shipped 0.031 (the last sample under the plate, the clearance of 0.02 and up to a step); least claimed mutant
# 0.0011 (K6, the clearance ignored); separation 5.3 each side. K4 and K10 put vertices inside the opening: -0.12.
CLEARED = 0.0058
# Metres a longeron's station stands from its half-plane, its plane's height or the rib's mid-depth line. Shipped worst
# 5.2e-07; least claimed mutant 0.0021 (K1, a sweep with no mitre: the rib's mid-depth line stands in from where the
# facets' offsets meet); separation 64 each side. K9 (the station at the chain's first point) reads 1.2.
STATIONED = 3.3e-5
# A wedge's or a gusset's longerons' volume less a T's, over the difference of the two sections' areas along both runs,
# less 1. Shipped 1.1e-06; least claimed mutant 0.235, computed, not run (a wedge built as a gusset; the section ignored
# and a T built reads 1); separation 460 each side.
SECTIONED = 5.1e-4
# What lightening holes removed from five crossing ribs, over the holes' faceted area times the thickness, less 1.
# Shipped 2.7e-08; least claimed mutant 22 (K11, each plane's Manifold Boolean taken over all five ribs' webs, which
# cross, with the action's own check of the cut off); separation 28000 each side.
HOLED = 7.7e-4
# Metres under the plate's outer face that the nearest vertex of a frame stands: the least is the worst, and under 0 a post is
# through the plate. Shipped worst 0.0047 (the rim of a post's end on a cone leaning 60 degrees whose wall is 0.02); least
# claimed mutant 0.0015 (P2, every post started a tenth of the plate under its outer face); the geometric mean,
# separation 1.8 each side. P3 (a leaning post not started deeper) reads 0.00013; S1 and G1 put vertices outside: -0.01.
SUNK = 0.0027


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
    print("SEND", action, receipt["status"], str(receipt["message"])[:300], flush=True)
    return receipt, result


def scene_state():
    return {o.name: (o.parent and o.parent.name, np.round(np.array(o.matrix_basis), 6).tolist(), {k: repr(o[k]) for k in sorted(o.keys()) if k.startswith("kit_")},
                     [(m.name, m.type, m.show_viewport) for m in o.modifiers], o.data.name if o.type == "MESH" else None, len(o.data.polygons) if o.type == "MESH" else None)
            for o in bpy.data.objects}, sorted(m.name for m in bpy.data.meshes), sorted(c.name for c in bpy.data.collections)


def refused(label, fields, expected):
    state = scene_state()
    receipt, _ = send("brokkr_kitbash.ribs", **fields)
    check(f"refused, scene unchanged: {label}", receipt["status"] != "accepted" and expected in str(receipt["message"]) and scene_state() == state,
          [receipt["status"], receipt["message"]])


def mesh_object(name, vertices, faces, world=None, wall=None, levels=0):
    """A mesh object from points and faces, normals as the faces are wound, optionally subdivided and given a wall inward."""
    made = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    made.data.from_pydata(vertices, [], faces)
    bpy.context.scene.collection.objects.link(made)
    if levels:
        made.modifiers.new("Subsurf", "SUBSURF").levels = levels
    if wall:
        solid = made.modifiers.new("Solidify", "SOLIDIFY")
        solid.thickness, solid.offset, solid.use_even_offset = wall, -1.0, True
    if world is not None:
        made.matrix_world = world
    bpy.context.view_layer.update()
    return made


def tree(obj, off=()):
    """This script's own BVH of an object evaluated with the modifiers of the named types off, in its own frame."""
    hidden = [m for m in obj.modifiers if m.type in off and m.show_viewport]
    for m in hidden:
        m.show_viewport = False
    try:
        return BVHTree.FromObject(obj, bpy.context.evaluated_depsgraph_get())
    finally:
        for m in hidden:
            m.show_viewport = True


def points(obj):
    V = np.zeros(3 * len(obj.data.vertices))
    obj.data.vertices.foreach_get("co", V)
    return V.reshape(-1, 3)


def measure(mesh):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    row = {"faces": len(bm.faces), "volume": bm.calc_volume(signed=True), "nonManifoldEdges": sum(1 for e in bm.edges if not e.is_manifold),
           "shells": len({min(v.index for v in island) for island in islands(bm)})}
    bm.free()
    return row


def islands(bm):
    seen, found = set(), []
    for start in bm.verts:
        if start in seen:
            continue
        island, stack = [], [start]
        seen.add(start)
        while stack:
            v = stack.pop()
            island.append(v)
            for e in v.link_edges:
                other = e.other_vert(v)
                if other not in seen:
                    seen.add(other)
                    stack.append(other)
        found.append(island)
    return found


def nearest_by_column(surface, V):
    """The least distance from a BVH to the vertices that share an x and y (to 1e-5), for each such column."""
    found = {}
    for v in V:
        key = (round(float(v[0]), 5), round(float(v[1]), 5))
        found[key] = min(found.get(key, 1.0), surface.find_nearest(Vector(v))[3])
    return found


def child_of(ribs, cage):
    return ribs is not None and ribs.parent == cage and np.array_equal(np.array(ribs.matrix_parent_inverse), np.eye(4)) and np.array_equal(np.array(ribs.matrix_basis), np.eye(4)) \
        and np.abs(np.array(ribs.matrix_world) - np.array(cage.matrix_world)).max() < 1e-6 and len(ribs.modifiers) == 0 and len(ribs.data.materials) == 0


def flat(z_planes):
    return json.dumps([{"origin": [0.0, 0.0, z], "normal": [0.0, 0.0, 1.0]} for z in z_planes])


try:
    # --- a pod: a closed loft of 6 rings of 8, subdivided, with a wall, a port, a panel break and a recess --------------------
    section("a pod")

    def ring(w, d, z, n=8, p=3.0):
        return [(0.5 * w * math.copysign(abs(math.cos(a)) ** (2 / p), math.cos(a)), 0.5 * d * math.copysign(abs(math.sin(a)) ** (2 / p), math.sin(a)), z)
                for a in (2 * math.pi * (k + 0.5) / n for k in range(n))]

    rings = [ring(w, d, z) for z, w, d in ((0, .6, .5), (.3, 1.0, .8), (.7, 1.2, .95), (1.1, 1.1, .9), (1.4, .8, .6), (1.6, .4, .3))]
    pod = mesh_object("Pod", [p for r in rings for p in r], [(i * 8 + j, i * 8 + (j + 1) % 8, (i + 1) * 8 + (j + 1) % 8, (i + 1) * 8 + j) for i in range(5) for j in range(8)],
                      Matrix.Translation((4.0, -1.0, 2.0)) @ Matrix.Rotation(0.6, 4, "Z") @ Matrix.Rotation(-0.3, 4, "X"), wall=0.06, levels=3)
    CUTS = [{"name": "Port", "part": "box", "params": "width=0.25; height=0.2; depth=0.2", "origin": [2, 0, 0.7], "direction": [-1, 0, 0]},
            {"name": "Seam", "part": "slab", "params": "gap=0.02; length=0.6; depth=0.2", "origin": [-2, 0, 0.7], "direction": [1, 0, 0]},
            {"name": "Recess", "part": "box", "params": "width=0.2; height=0.15; depth=0.03", "origin": [0, 2, 0.7], "direction": [0, -1, 0]}]
    receipt, _ = send("brokkr_kitbash.cut_many", object_name="Pod", cuts=json.dumps(CUTS))
    check("the pod is cut by a port, a panel break and a recess", receipt["status"] == "accepted", receipt["message"])
    HEIGHTS = (0.3, 0.5, 0.7, 0.9, 1.15)
    designed = tree(pod, ("SOLIDIFY", "BEVEL", "BOOLEAN"))  # the surface as designed
    cuts = [m for m in pod.modifiers if m.type == "BOOLEAN"]
    for m in cuts:
        m.show_viewport = False
    wall = pod.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()  # the wall before it is cut; its inner face is the faces that stand off the designed surface
    inner = BVHTree.FromPolygons([v.co.copy() for v in wall.vertices], [tuple(p.vertices) for p in wall.polygons if designed.find_nearest(p.center)[3] > 0.045])
    for m in cuts:
        m.show_viewport = True
    bpy.context.view_layer.update()

    # --- ribs-fit-the-plate ----------------------------------------------------------------------------------------------------
    section("ribs-fit-the-plate")
    request = {"object_name": "Pod", "ribs_name": "Fit", "planes": flat(HEIGHTS), **SIZES}
    receipt, report = send("brokkr_kitbash.ribs", **request)
    fit = bpy.data.objects.get("Fit")
    stored = json.loads(fit["kit_ribs"]) if fit is not None and "kit_ribs" in fit else {}
    check("ribs makes one mesh object under the cage: a child under identity matrices, no modifier, no material, and kit_ribs the request", receipt["status"] == "accepted"
          and child_of(fit, pod) and stored.get("planes") == json.loads(request["planes"]) and stored.get("object_name") == "Pod"
          and all(abs(stored[k] - v) < 1e-7 for k, v in SIZES.items()) and sorted(stored) == sorted(
              ["object_name", "planes", "standoff", "depth", "thickness", "step", "holes", "posts", "post_r", "bridge", "clearance", "longerons", "longeron", "longeron_w", "longeron_h", "longeron_t"]),
          [receipt["message"], stored])
    shape = measure(fit.data)
    check("ribs reports the frame: one rib a plane, the plate's thickness read from the Solidify, the port's plane open along it, closed shells",
          report and sorted(report) == ["faces", "holes", "longerons", "nonManifoldEdges", "object", "posts", "ribs", "sections", "thickness", "volume"]
          and (report["object"], report["ribs"], report["thickness"], report["posts"], report["holes"], report["longerons"], report["nonManifoldEdges"]) == ("Fit", 5, 0.06, 0, 0, [], 0)
          and [(s["plane"], s["chains"], s["pieces"]) for s in report["sections"]] == [(k, 1, 1) for k in range(5)]
          and [s["open"] > 0.25 for s in report["sections"]] == [False, False, True, False, False] and all(s["open"] == 0.0 for k, s in enumerate(report["sections"]) if k != 2)
          and (shape["faces"], shape["nonManifoldEdges"], shape["shells"]) == (report["faces"], 0, 5) and abs(shape["volume"] - report["volume"]) < 1e-8
          and 0.5 < report["volume"] / (sum(s["length"] for s in report["sections"]) * DEPTH * THICKNESS) < 1.0, report)  # a rib inside a curve is shorter than the section it follows
    behind, V = True, points(fit)
    for v in V:
        plane = min(HEIGHTS, key=lambda z: abs(v[2] - z))
        reading("planar", abs(abs(v[2] - plane) - THICKNESS / 2))
        on, normal, _, _ = designed.find_nearest(Vector((v[0], v[1], plane)))
        behind = behind and (Vector((v[0], v[1], plane)) - on).dot(normal) < 0
    for least in nearest_by_column(inner, V).values():  # a column: the vertices of one point of an edge, half a thickness either side of the plane
        if least < STANDOFF + 0.4 * DEPTH:  # the outer edge's; the inner edge's stand a depth further in
            reading("fit", abs(least - STANDOFF))
    check("ribs-fit-the-plate: at every point of a rib's outer edge the nearer vertex stands the standoff behind the plate's inner face, along the plate's normal; every vertex in its plane, on the side the normals face away from",
          behind and R["readings"]["fit"] < FIT and R["readings"]["planar"] < PLANAR, R["readings"])

    # --- standoff-oblique-sections: cones, a negative Solidify, and a crease ----------------------------------------------------------
    section("ribs-on-leaning-plates")
    SIDES = 24

    def frustum(name, lean, at):
        """A cone's wall from z = 0.3 to 0.7 that leans `lean` degrees from its axis, radius 0.6 at z = 0.5, normals outward, a wall of 0.06 inward."""
        rows = [[((0.6 + (z - 0.5) * math.tan(math.radians(lean))) * math.cos(a), (0.6 + (z - 0.5) * math.tan(math.radians(lean))) * math.sin(a), z)
                 for a in (2 * math.pi * (k + 0.5) / SIDES for k in range(SIDES))] for z in (0.3, 0.7)]
        return mesh_object(name, rows[0] + rows[1], [(k, (k + 1) % SIDES, SIDES + (k + 1) % SIDES, SIDES + k) for k in range(SIDES)], Matrix.Translation(at), wall=0.06)

    def stood(cage, ribs, standoff=STANDOFF, name="stood"):
        """How near the ribs come to the cage's plate as it is evaluated, less the standoff."""
        plate = tree(cage)
        return reading(name, abs(min(plate.find_nearest(Vector(v))[3] for v in points(ribs)) - standoff))

    def under(cage, ribs):
        """How far under the cage's outer face (its designed surface: every wall here grows inward) the frame's nearest vertex stands: under 0, a vertex is outside the plate."""
        outer, worst = tree(cage, ("SOLIDIFY", "BEVEL", "BOOLEAN")), 1.0
        for v in points(ribs):
            on, normal, _, _ = outer.find_nearest(Vector(v))
            worst = min(worst, -(Vector(v) - on).dot(normal))
        return reading("sunk", worst, least=True)

    leaned = []
    for k, lean in enumerate((0, 30, 45, 60)):
        cone = frustum(f"Cone{lean}", lean, (3.0 * k, 9.0, 0.0))
        receipt, report = send("brokkr_kitbash.ribs", object_name=cone.name, ribs_name=f"ConeRibs{lean}", planes=flat([0.5]), **SIZES)
        ribs = bpy.data.objects.get(f"ConeRibs{lean}")
        slope = math.tan(math.radians(lean)) * math.cos(math.pi / SIDES)  # of a facet: the cone's own lean is its corners'
        back = (0.06 + STANDOFF) * math.hypot(1.0, slope) + THICKNESS / 2 * slope  # along the plane, to the rib's outer edge
        outer = 0.6 * math.cos(math.pi / SIDES) - back  # the inradius of the rib's outer edge, a regular polygon
        ring = SIDES * math.tan(math.pi / SIDES) * (outer ** 2 - (outer - DEPTH) ** 2) * THICKNESS
        readings = (stood(cone, ribs), reading("ring", abs(measure(ribs.data)["volume"] / ring - 1.0))) if ribs is not None else (1.0, 1.0)
        leaned.append(receipt["status"] == "accepted" and child_of(ribs, cone) and (report["ribs"], report["thickness"], report["nonManifoldEdges"]) == (1, 0.06, 0)
                      and readings[0] < STOOD and readings[1] < RING)
    check("standoff-oblique-sections: on cones whose wall leans 0, 30, 45 and 60 degrees out of the rib's plane the rib comes the standoff from the plate's inner face and no nearer, and is the ring between the section's offsets",
          leaned == [True] * 4, [leaned, R["readings"]])
    # A hipped box: walls that lean 45 and 20 degrees meet at its four corners. No Solidify: Blender's even thickness is not even where a
    # vertex's faces meet at unequal angles (a wall of 0.06 here is 0.057 and 0.066 thick), and this check is of the rib, against a plate that is exact.
    hip = mesh_object("Hip", [(sx * (0.6 + (z - 0.5) * math.tan(math.radians(45))), sy * (0.5 + (z - 0.5) * math.tan(math.radians(20))), z) for z in (0.3, 0.7) for sx, sy in ((1, -1), (1, 1), (-1, 1), (-1, -1))],
                      [(k, (k + 1) % 4, 4 + (k + 1) % 4, 4 + k) for k in range(4)], Matrix.Translation((15.0, 9.0, 0.0)))
    receipt, report = send("brokkr_kitbash.ribs", object_name="Hip", ribs_name="HipRibs", planes=flat([0.5]), **SIZES)
    ribs = bpy.data.objects.get("HipRibs")
    wide, deep = (0.6 - STANDOFF * math.hypot(1.0, math.tan(math.radians(lean))) - THICKNESS / 2 * math.tan(math.radians(lean)) for lean in (45, 20))  # the rib's outer edge, from the middle
    ring = 4.0 * (wide * (deep - 0.1) - (wide - DEPTH) * (deep - 0.1 - DEPTH)) * THICKNESS
    check("where walls that lean 45 and 20 degrees meet, the rib stands the standoff off each wall right into the corner: its edges are each wall's own, met in a mitre (mutant V1 runs one wall's edge into the other's standoff)",
          receipt["status"] == "accepted" and (report["ribs"], report["thickness"], report["nonManifoldEdges"]) == (1, 0.0, 0) and stood(hip, ribs) < STOOD
          and reading("ring", abs(measure(ribs.data)["volume"] / ring - 1.0)) < RING, [receipt["message"], report, R["readings"]])
    turned = frustum("Turned", 0, (12.0, 9.0, 0.0))
    turned.modifiers["Solidify"].thickness = -0.06  # the plate grows outward of the designed surface
    bpy.context.view_layer.update()
    grown = max(math.hypot(v.co.x, v.co.y) for v in turned.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices)
    receipt, report = send("brokkr_kitbash.ribs", object_name="Turned", ribs_name="TurnedRibs", planes=flat([0.5]), **SIZES)
    check("negative-solidify-thickness: a wall of -0.06 grows outward, and the rib stands the standoff inside the designed surface, the plate's inner face",
          receipt["status"] == "accepted" and grown > 0.65 and report["thickness"] == 0.06 and stood(turned, bpy.data.objects["TurnedRibs"]) < STOOD, [receipt["message"], report, grown, R["readings"]])
    turn, facet, run = math.radians(49.4), 0.062, 0.3  # tests/test_kitbash.py test_a_band_follows_a_crease_tighter_than_it_reaches: the same section, in x and z
    profile = [(-facet / 2 - run * math.cos(turn), -run * math.sin(turn)), (-facet / 2, 0.0), (facet / 2, 0.0), (facet / 2 + run * math.cos(turn), -run * math.sin(turn))]
    creased = mesh_object("Creased", [(x, y, z) for y in (-0.3, 0.3) for x, z in profile], [(k, k + 1, k + 5, k + 4) for k in range(3)], Matrix.Translation((0.0, 12.0, 0.0)), wall=0.06)
    CREASE = {"object_name": "Creased", "planes": json.dumps([{"origin": [0.0, 0.0, 0.0], "normal": [0.0, 1.0, 0.0]}]), "standoff": 0.03, "depth": 0.08, "thickness": THICKNESS}
    receipt, report = send("brokkr_kitbash.ribs", ribs_name="CreaseRibs", **CREASE)
    ribs = bpy.data.objects.get("CreaseRibs")
    near, far, apex = 0.06 + 0.03, 0.06 + 0.03 + 0.08, facet / 2 / math.cos(turn)
    area = 2.0 * ((run + apex) * (far - near) - math.tan(turn) * (far ** 2 - near ** 2) / 2.0)
    V = points(ribs) if ribs is not None else np.zeros((1, 3))
    off = core.away(V * (1.0, 0.0, 1.0), [(x, 0.0, z) for x, z in profile], False)
    check("ribs-fold-at-crease: behind a crease of 49.4 degrees either side of a facet of 0.062 a rib of standoff 0.03 and depth 0.08 is made, clipped: one closed shell the area of the true offset, no vertex nearer the section than the rib starts or further than it reaches",
          receipt["status"] == "accepted" and child_of(ribs, creased) and (report["ribs"], report["nonManifoldEdges"], report["sections"][0]["pieces"]) == (1, 0, 1)
          and reading("creased", abs(measure(ribs.data)["volume"] / THICKNESS / area - 1.0)) < CREASED and stood(creased, ribs, 0.03) < STOOD
          and float(off.min()) > near - 1e-6 and float(off.max()) < far + 1e-6, [receipt["message"], report, off.min(), off.max(), R["readings"]])
    receipt, report = send("brokkr_kitbash.ribs", ribs_name="CreaseFrame", **CREASE, holes=0.1, posts=0.05)
    _, shallow = send("brokkr_kitbash.ribs", ribs_name="CreaseShallow", **{**CREASE, "depth": 0.02}, posts=0.05)
    check("a post behind the crease's facet that would end outside a shallow rib, short of where the rib's edges meet, is left out: ten of the thirteen stations (mutant P1 posts eleven)",
          shallow is not None and (shallow["posts"], shallow["nonManifoldEdges"]) == (10, 0), shallow)
    check("the creased rib takes holes along its clipped centre line, cut clean, and posts", receipt["status"] == "accepted" and (report["holes"], report["posts"], report["nonManifoldEdges"]) == (3, 11, 0),
          [receipt["message"], report])  # the centre line is 0.3 + 0.048 - 0.13 tan 49.4 = 0.196 a run: 0.39 holds three holes 0.1 apart; the section, 0.662, thirteen post stations, one each side of the facet clipped
    angle = mesh_object("Angle", [(x, y, z) for y in (-0.3, 0.3) for x, z in ((-0.4, 0.0), (0.0, 0.0), (0.0, -0.4))], [(0, 1, 4, 3), (1, 2, 5, 4)], Matrix.Translation((3.0, 12.0, 0.0)), wall=0.05)
    receipt, report = send("brokkr_kitbash.ribs", object_name="Angle", ribs_name="AngleRibs", planes=CREASE["planes"], **SIZES, posts=0.05)
    check("inside a right angle no post stands nearer the corner than the rib's outer edge is set back, 0.09: twelve of the sixteen stations (mutant P1 posts all sixteen, four through the other wall)",
          receipt["status"] == "accepted" and (report["ribs"], report["posts"], report["nonManifoldEdges"]) == (1, 12, 0) and abs(report["sections"][0]["length"] - 0.8) < 1e-6, [receipt["message"], report])

    # --- standoff-curved-and-tilted: the standoff where the plate's lean changes across the rib's reach --------------------------------
    section("standoff-curved-and-tilted")
    prism = mesh_object("Prism", [(0.6 * math.cos(a), 0.6 * math.sin(a), z) for z in (-1.0, 2.0) for a in (2 * math.pi * (k + 0.5) / SIDES for k in range(SIDES))],
                        [(k, (k + 1) % SIDES, SIDES + (k + 1) % SIDES, SIDES + k) for k in range(SIDES)], Matrix.Translation((18.0, 9.0, 0.0)), wall=0.06)
    receipt, report = send("brokkr_kitbash.ribs", object_name="Prism", ribs_name="PrismRibs", planes=json.dumps([{"origin": [0.0, 0.0, 0.5], "normal": [0.0, 0.9, 0.436]}]), **SIZES)
    ribs = bpy.data.objects.get("PrismRibs")
    check("a plane tilted 64 degrees through a prism of 24 flat sides: every facet leans differently out of the plane, and the rib stands the standoff off each (the finding: 0.007 short)",
          receipt["status"] == "accepted" and (report["ribs"], report["nonManifoldEdges"]) == (1, 0) and stood(prism, ribs, STANDOFF, "tilted") < TILTED, [receipt["message"], report, R["readings"]])

    def ball(name, radius, at):
        made = bmesh.new()
        bmesh.ops.create_icosphere(made, subdivisions=5, radius=radius)
        vertices, faces = [tuple(v.co) for v in made.verts], [tuple(v.index for v in f.verts) for f in made.faces]
        made.free()
        return mesh_object(name, vertices, faces, Matrix.Translation(at), wall=0.06)

    rounds = []
    for k, (radius, standoff, depth) in enumerate(((1.0, 0.04, 0.06), (1.0, 0.01, 0.06), (0.6, 0.01, 0.03))):
        sphere = ball(f"Ball{k}", radius, (3.0 * k, 18.0, 0.0))
        ROUND_RIB = {"object_name": sphere.name, "planes": flat([radius * math.sin(math.radians(60))]), "standoff": standoff, "depth": depth, "thickness": THICKNESS}
        receipt, report = send("brokkr_kitbash.ribs", ribs_name=f"BallRibs{k}", **ROUND_RIB)
        _, posted = send("brokkr_kitbash.ribs", ribs_name=f"BallPosts{k}", **ROUND_RIB, posts=0.2)
        ribs, frame = bpy.data.objects.get(f"BallRibs{k}"), bpy.data.objects.get(f"BallPosts{k}")
        rounds.append(receipt["status"] == "accepted" and (report["ribs"], report["nonManifoldEdges"]) == (1, 0) and stood(sphere, ribs, standoff, "round") < ROUND
                      and posted is not None and posted["posts"] > 3 and under(sphere, frame) > SUNK)
    check("spheres of radius 1 and 0.6 cut 60 degrees off the middle, standoffs 0.04 and 0.01: a wall curved both ways, leaning 60 degrees, and the rib and its posts stand the standoff off it "
          "(the finding: 0.020 short, and at radius 0.6 and standoff 0.01 through the inner face)", rounds == [True] * 3, [rounds, R["readings"]])
    ball("Ball3", 0.6, (9.0, 18.0, 0.0))
    refused("at radius 0.6 a standoff of 0.04 has no rib in that plane: 0.1 inside the wall the sphere is 0.5, and the plane passes 0.52 from its middle",
            {"object_name": "Ball3", "ribs_name": "BallRibs3", "planes": flat([0.6 * math.sin(math.radians(60))]), "standoff": 0.04, "depth": 0.03, "thickness": THICKNESS}, "planes[0]: the section leaves a rib no room")
    tight = ball("Tight", 0.15, (15.0, 18.0, 0.0))
    refused("a standoff greater than the plate's inner radius: the offset surface has passed through itself everywhere", {"object_name": "Tight", "ribs_name": "TightRibs", "planes": flat([0.0]), "standoff": 0.12,
                                                                                                                   "depth": 0.02, "thickness": THICKNESS}, "planes[0]: the section leaves a rib no room")
    plain = mesh_object("Plain", [(sx * 0.5, sy * 0.5, z) for z in (0.3, 0.7) for sx, sy in ((1, -1), (1, 1), (-1, 1), (-1, -1))], [(k, (k + 1) % 4, 4 + (k + 1) % 4, 4 + k) for k in range(4)],
                        Matrix.Translation((21.0, 9.0, 0.0)), wall=0.06)
    plain.modifiers["Solidify"].use_even_offset = False  # Blender's default: each vertex 0.06 along its own normal, so the plate is 0.0424 thick beside a right angle
    bpy.context.view_layer.update()
    receipt, report = send("brokkr_kitbash.ribs", object_name="Plain", ribs_name="PlainRibs", planes=flat([0.5]), **SIZES)
    check("solidify-default-unbounded: a box whose Solidify is not even is 0.0424 thick, not its 0.06, and the rib stands the standoff off the inner face it has (read as 0.06: 0.0176 over)",
          receipt["status"] == "accepted" and report["thickness"] == 0.06 and stood(plain, bpy.data.objects["PlainRibs"], STANDOFF, "uneven") < UNEVEN, [receipt["message"], report, R["readings"]])
    late = frustum("Late", 30, (27.0, 9.0, 0.0))
    late.modifiers.new("Subsurf", "SUBSURF").levels = 2  # after the Solidify: the plate is the wall subdivided, and its faces are not the surface's vertices twice
    bpy.context.view_layer.update()
    receipt, report = send("brokkr_kitbash.ribs", object_name="Late", ribs_name="LateRibs", planes=flat([0.5]), **SIZES)
    check("a cage subdivided after its Solidify is taken as that thick behind every face: a rib, clear of the plate",
          receipt["status"] == "accepted" and (report["ribs"], report["thickness"], report["nonManifoldEdges"]) == (1, 0.06, 0)
          and min(tree(late).find_nearest(Vector(v))[3] for v in points(bpy.data.objects["LateRibs"])) > 0.5 * STANDOFF, [receipt["message"], report])

    # --- plate-window-unpinned: how deep the ray that asks "is the plate here" looks ---------------------------------------------------
    section("the-plate-window")
    sunk = mesh_object("Sunk", [(-0.5, -0.2, 0.0), (0.5, -0.2, 0.0), (0.5, 0.2, 0.0), (-0.5, 0.2, 0.0)], [(0, 1, 2, 3)], Matrix.Translation((0.0, 15.0, 0.0)), wall=0.05)
    send("brokkr_kitbash.cut_many", object_name="Sunk", cuts=json.dumps([{"name": "Deep", "part": "box", "params": "width=0.15; height=0.15; depth=0.04", "origin": [0.0, 0.0, 2.0],
                                                                         "direction": [0.0, 0.0, -1.0], "up": [0.0, 1.0, 0.0]}]))
    receipt, report = send("brokkr_kitbash.ribs", object_name="Sunk", ribs_name="SunkRibs", planes=json.dumps([{"origin": [0.0, 0.0, 0.0], "normal": [0.0, 1.0, 0.0]}]), **SIZES)
    check("a recess 0.8 of the plate deep is plate: the rib runs on under it (the ray looks 1.25 of the plate deep; mutant N5 looks 0.5)",
          receipt["status"] == "accepted" and [(s["pieces"], s["open"]) for s in report["sections"]] == [(1, 0.0)] and abs(report["sections"][0]["length"] - 1.0) < 1e-6, [receipt["message"], report])
    tube = [(0.09 * math.cos(a), 0.09 * math.sin(a), z) for z in (0.0, 0.6) for a in (2 * math.pi * (k + 0.5) / 16 for k in range(16))]
    narrow = mesh_object("Narrow", tube, [(k, (k + 1) % 16, 16 + (k + 1) % 16, 16 + k) for k in range(16)], Matrix.Translation((3.0, 15.0, 0.0)), wall=0.04)
    send("brokkr_kitbash.cut_many", object_name="Narrow", cuts=json.dumps([{"name": "Slot", "part": "box", "params": "width=0.06; height=0.2; depth=0.07", "origin": [2.0, 0.0, 0.3], "direction": [-1.0, 0.0, 0.0]}]))
    receipt, report = send("brokkr_kitbash.ribs", object_name="Narrow", ribs_name="NarrowRibs", planes=flat([0.3]), standoff=0.005, depth=0.015, thickness=THICKNESS)
    check("a port in a narrow cage is open though the far wall stands 3.5 plates behind it: the rib stops either side (mutant N13 looks 5 plates deep and finds the far wall)",
          receipt["status"] == "accepted" and [(s["chains"], s["pieces"]) for s in report["sections"]] == [(1, 1)] and 0.06 < report["sections"][0]["open"] < 0.06 + 4 * 0.02 + 2 * 0.01,
          [receipt["message"], report])

    # --- ribs-stop-at-ports: a flat deck with a port, a panel break and a recess along one section ----------------------------------
    section("ribs-stop-at-ports")
    deck = mesh_object("Deck", [(-0.8, -0.5, 0.0), (0.8, -0.5, 0.0), (0.8, 0.5, 0.0), (-0.8, 0.5, 0.0)], [(0, 1, 2, 3)], Matrix.Translation((0.0, 5.0, 0.0)) @ Matrix.Rotation(0.4, 4, "Y"), wall=0.05)
    DOWN = {"direction": [0.0, 0.0, -1.0], "up": [0.0, 1.0, 0.0]}
    DECK_CUTS = [{**DOWN, "name": "DeckPort", "part": "box", "params": "width=0.25; height=0.2; depth=0.2", "origin": [-0.3, 0.0, 2.0]},
                 {**DOWN, "name": "DeckSeam", "part": "slab", "params": "gap=0.02; length=0.6; depth=0.2", "origin": [0.3, 0.0, 2.0]},
                 {**DOWN, "name": "DeckRecess", "part": "box", "params": "width=0.15; height=0.15; depth=0.02", "origin": [0.6, 0.0, 2.0]}]
    send("brokkr_kitbash.cut_many", object_name="Deck", cuts=json.dumps(DECK_CUTS))
    ALONG = json.dumps([{"origin": [0.0, 0.0, 0.0], "normal": [0.0, 1.0, 0.0]}, {"origin": [0.0, 0.25, 0.0], "normal": [0.0, 1.0, 0.0]}])  # through all three cuts; through the break alone
    receipt, report = send("brokkr_kitbash.ribs", object_name="Deck", ribs_name="DeckRibs", planes=ALONG, **SIZES, posts=0.2, holes=0.1)
    ribs = bpy.data.objects.get("DeckRibs")
    V = points(ribs) if ribs is not None else np.zeros((1, 3))
    first = V[np.abs(V[:, 1]) < 0.1]  # the section through the port: everything the frame put there, ribs, posts and holes
    for x in first[:, 0]:
        reading("cleared", abs(x + 0.3) - 0.125, least=True)
    lengths = [s["length"] for s in report["sections"]] if report else []
    check("ribs-stop-at-ports: no rib, post or hole stands within the clearance of the port; behind the panel break the rib is one piece; under the recess it runs on",
          receipt["status"] == "accepted" and child_of(ribs, deck) and [(s["chains"], s["pieces"]) for s in report["sections"]] == [(1, 2), (1, 1)]
          and CLEARED < R["readings"]["cleared"] < 0.02 + 2 * 0.01 and 0.25 + 2 * 0.02 < 1.6 - lengths[0] < 0.25 + 4 * 0.02 and abs(lengths[1] - 1.6) < 1e-6
          and report["sections"][1]["open"] == 0.0 and abs(report["sections"][0]["open"] - (1.6 - lengths[0])) < 1e-5 and first[:, 0].max() > 0.79 and first[:, 0].min() < -0.79
          and (report["posts"], report["holes"], report["nonManifoldEdges"]) == (1 + 4 + 8, 3 + 9 + 16, 0)  # runs of 0.34, 0.94 and 1.6: a post every 0.2 and a hole every 0.1, half a pitch from each end
          and abs(float(V[:, 2].max()) + 0.025) < 1e-6 and abs(float(V[:, 2].min()) + 0.05 + STANDOFF + DEPTH) < 1e-6, [receipt["message"], report, R["readings"]])  # a post starts mid-plate; the ribs end 0.15 down
    seam_free = send("brokkr_kitbash.ribs", object_name="Deck", ribs_name="DeckSplit", planes=ALONG, **SIZES, bridge=0.0)[1]
    check("with no bridge the panel break splits both ribs", seam_free and [s["pieces"] for s in seam_free["sections"]] == [3, 2], seam_free)

    # --- ribs-from-normals: a dish whose normals face its hollow side ------------------------------------------------------------
    section("ribs-from-normals")
    ARC = [math.radians(a) for a in range(-40, 41, 10)]
    dish_points = [(math.sin(a), y, 1.0 - math.cos(a)) for y in (-0.3, 0.3) for a in ARC]  # a trough of radius 1 about the line x = 0, z = 1; its hollow side is up
    dish = mesh_object("Dish", dish_points, [(k, k + 1, k + 10, k + 9) for k in range(8)])
    up_facing = all(p.normal.z > 0 for p in dish.data.polygons)
    receipt, report = send("brokkr_kitbash.ribs", object_name="Dish", ribs_name="DishRibs", planes=json.dumps([{"origin": [0.0, 0.0, 0.0], "normal": [0.0, 1.0, 0.0]}]), **SIZES)
    ribs = bpy.data.objects.get("DishRibs")
    from_axis = np.hypot(points(ribs)[:, 0], points(ribs)[:, 2] - 1.0) if ribs is not None else np.zeros(1)
    check("ribs-from-normals: a dish whose normals face its hollow side gets its rib on the other, the round side, though its section's middle lies in the hollow; a cage with no Solidify has a plate of no thickness",
          receipt["status"] == "accepted" and up_facing and report["thickness"] == 0.0 and report["ribs"] == 1 and report["sections"][0]["open"] == 0.0
          and stood(dish, ribs) < STOOD and float(from_axis.min()) > 1.0 and float(from_axis.max()) > 1.0 + STANDOFF + DEPTH - 1e-6, [receipt["message"], report, from_axis.min(), from_axis.max(), R["readings"]])
    for polygon in list(dish.data.polygons)[:4]:
        polygon.flip()
    dish.data.update()
    bpy.context.view_layer.update()
    refused("a cage with a flipped region, naming the plane", {"object_name": "Dish", "ribs_name": "Flipped", "planes": json.dumps([{"origin": [0.0, 0.0, 0.0], "normal": [0.0, 1.0, 0.0]}]), **SIZES},
            "planes[0]: the normals of 'Dish' change sides along the section")

    # --- longerons-through-ribs: two legs in one cage, so every plane cuts two chains --------------------------------------------
    section("longerons-through-ribs")
    leg_points = [(side * 0.6 + 0.3 * math.cos(2 * math.pi * k / 16), 0.3 * math.sin(2 * math.pi * k / 16), z) for side in (-1, 1) for z in (0.0, 1.0) for k in range(16)]
    legs = mesh_object("Legs", leg_points, [(s * 32 + k, s * 32 + (k + 1) % 16, s * 32 + 16 + (k + 1) % 16, s * 32 + 16 + k) for s in (0, 1) for k in range(16)], wall=0.04)
    TOWARD = [math.cos(math.pi / 16), math.sin(math.pi / 16), 0.0]  # through the middle of a facet
    BEAMS = [{"origin": [0.6, 0.0, 0.0], "axis": [0.0, 0.0, 1.0], "toward": TOWARD}, {"origin": [-0.6, 0.0, 0.0], "axis": [0.0, 0.0, 1.0], "toward": [-TOWARD[0], TOWARD[1], 0.0]}]
    LEVELS = (0.2, 0.5, 0.8)
    receipt, report = send("brokkr_kitbash.ribs", object_name="Legs", ribs_name="LegRibs", planes=flat(LEVELS), **SIZES, longerons=json.dumps(BEAMS), longeron="T", longeron_w=0.05, longeron_h=0.05, longeron_t=0.008)
    ribs = bpy.data.objects.get("LegRibs")
    middle = 0.3 * math.cos(math.pi / 16) - (0.04 + STANDOFF + DEPTH / 2)  # the rib's mid-depth line where the half-plane crosses it, from the leg's axis
    for row in (report or {}).get("longerons", []):
        beam = BEAMS[row["index"]]
        for station, level in zip(row["stations"], LEVELS):
            from_line = np.array(station) - beam["origin"]
            across = np.cross([0.0, 0.0, 1.0], beam["toward"])
            reading("stationed", max(abs(from_line @ across), abs(station[2] - level), abs(math.hypot(from_line[0], from_line[1]) - middle), 0.0 if from_line @ np.array(beam["toward"]) > 0 else 1.0))
    shape = measure(ribs.data) if ribs is not None else {}
    check("longerons-through-ribs: a cage every plane cuts into two chains gets a longeron through each leg's ribs: every station on its half-plane, at its plane's height, on the rib's mid-depth line",
          receipt["status"] == "accepted" and [s["chains"] for s in report["sections"]] == [2, 2, 2] and report["ribs"] == 6 and [(r["index"], len(r["stations"])) for r in report["longerons"]] == [(0, 3), (1, 3)]
          and R["readings"].get("stationed", 1.0) < STATIONED and (shape["shells"], shape["nonManifoldEdges"]) == (8, 0)
          and abs(float(points(ribs)[:, 2].max()) - (0.8 + 0.3 * 0.12)) < 1e-6 and abs(float(points(ribs)[:, 2].min()) - (0.2 - 0.3 * 0.12)) < 1e-6, [receipt["message"], report, R["readings"]])
    # the longeron enum's other sections: a wedge and a gusset through the same ribs. A straight longeron's shells are its
    # section's area times its length, so against the T's ribs each differs by the two sections' areas over two legs.
    t_volume, run = (shape or {}).get("volume", 0.0), LEVELS[-1] - LEVELS[0] + 2 * 0.3 * 0.12
    area = lambda kind: (lambda x, y: float(0.5 * np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y)))(*core.profile(kind, 0.05, 0.05, 0.008).T)  # noqa: E731
    for kind in ("wedge", "gusset"):
        receipt, report = send("brokkr_kitbash.ribs", object_name="Legs", ribs_name=f"LegRibs_{kind}", planes=flat(LEVELS), **SIZES, longerons=json.dumps(BEAMS),
                               longeron=kind, longeron_w=0.05, longeron_h=0.05, longeron_t=0.008)
        made = bpy.data.objects.get(f"LegRibs_{kind}")
        shape = measure(made.data) if made is not None else {}
        check(f"a {kind} longeron through each leg's ribs: the stations a T's has, closed shells, and the {kind}'s area along the run",
              receipt["status"] == "accepted" and [(r["index"], len(r["stations"])) for r in report["longerons"]] == [(0, 3), (1, 3)]
              and (shape["shells"], shape["nonManifoldEdges"]) == (8, 0)
              and reading("sectioned", abs((shape["volume"] - t_volume) / (2 * run * (area(kind) - area("T"))) - 1.0)) < SECTIONED, [receipt["message"], report, R["readings"]])
    LEG = {"object_name": "Legs", "ribs_name": "Bad", "planes": flat(LEVELS), **SIZES}
    refused("a longeron whose half-plane meets no rib", {**LEG, "longerons": json.dumps([{"origin": [0.0, 0.0, 0.0], "axis": [0.0, 0.0, 1.0], "toward": [0.0, 1.0, 0.0]}])},
            "longerons[0] does not meet the ribs of planes[0]")
    refused("a longeron whose half-plane meets two ribs", {**LEG, "longerons": json.dumps([{"origin": [0.0, 0.0, 0.0], "axis": [0.0, 0.0, 1.0], "toward": [1.0, 0.0, 0.0]}])},
            "longerons[0] meets the ribs of planes[0] 2 times")
    refused("a longeron with one plane", {**LEG, "planes": flat([0.5]), "longerons": json.dumps(BEAMS[:1])}, "A longeron runs through the ribs of two or more planes")
    refused("a longeron whose wall leaves no section", {**LEG, "longerons": json.dumps(BEAMS[:1]), "longeron": "I", "longeron_t": 0.03}, "profile 'I' of width")
    refused("a longeron through the pod's port", {"object_name": "Pod", "ribs_name": "Bad", "planes": flat(HEIGHTS), **SIZES,
                                                 "longerons": json.dumps([{"origin": [0.0, 0.0, 0.0], "axis": [0.0, 0.0, 1.0], "toward": [1.0, 0.0, 0.0]}])},
            "longerons[0] crosses planes[2] where the plate is open and there is no rib")
    receipt, report = send("brokkr_kitbash.ribs", object_name="Pod", ribs_name="Frame", planes=flat(HEIGHTS), **SIZES, posts=0.27, holes=0.11,
                           longerons=json.dumps([{"origin": [0.0, 0.0, 0.0], "axis": [0.0, 0.0, 1.0], "toward": [math.cos(a), math.sin(a), 0.0]} for a in (0.8, 2.4, 3.9, 5.5)]))
    check("the pod takes ribs, holes, posts and four longerons clear of its port in one call", receipt["status"] == "accepted" and child_of(bpy.data.objects.get("Frame"), pod)
          and (report["ribs"], len(report["longerons"]), report["nonManifoldEdges"]) == (5, 4, 0) and report["posts"] > 40 and report["holes"] > 80
          and all(len(r["stations"]) == 5 for r in report["longerons"]), [receipt["message"], report])

    # --- posts-under-the-plate ----------------------------------------------------------------------------------------------------------
    section("posts-under-the-plate")
    receipt, report = send("brokkr_kitbash.ribs", object_name="Cone60", ribs_name="ConePosts", planes=flat([0.5]), **SIZES, posts=0.2)
    thin = frustum("Thin", 60, (24.0, 9.0, 0.0))
    thin.modifiers["Solidify"].thickness = 0.02  # thinner than a post's end leans out of its middle, twice over
    bpy.context.view_layer.update()
    _, leaning = send("brokkr_kitbash.ribs", object_name="Thin", ribs_name="ThinPosts", planes=flat([0.5]), **SIZES, posts=0.2)
    depths = [under(cage, bpy.data.objects[name]) for cage, name in ((deck, "DeckRibs"), (creased, "CreaseFrame"), (angle, "AngleRibs"), (pod, "Frame"), (bpy.data.objects["Cone60"], "ConePosts"), (thin, "ThinPosts"))]
    check("posts-under-the-plate: a post starts inside the plate, half its thickness under the outer face where it stands square and deeper where it leans, and no vertex of a frame stands outside the outer face: "
          "a flat deck, a crease, a right angle, the pod, a cone leaning 60 degrees, the same cone with a wall of 0.02 (and the spheres above)", receipt["status"] == "accepted" and report["posts"] > 10 and leaning is not None and leaning["posts"] > 10 and min(depths) > SUNK
          and abs(depths[0] - 0.025) < 1e-6, [receipt["message"], depths, R["readings"]])

    # --- holes-manifold: an egg-crate of five ribs that cross ---------------------------------------------------------------------
    section("holes-manifold")
    crate = mesh_object("Crate", [(-0.5, -0.5, 0.0), (0.5, -0.5, 0.0), (0.5, 0.5, 0.0), (-0.5, 0.5, 0.0)], [(0, 1, 2, 3)], Matrix.Translation((0.0, -5.0, 0.0)), wall=0.05)
    GRID = json.dumps([{"origin": [x, 0.0, 0.0], "normal": [1.0, 0.0, 0.0]} for x in (-0.3, 0.0, 0.3)] + [{"origin": [0.0, y, 0.0], "normal": [0.0, 1.0, 0.0]} for y in (-0.3, 0.3)])
    _, solid = send("brokkr_kitbash.ribs", object_name="Crate", ribs_name="CrateSolid", planes=GRID, **SIZES)
    receipt, report = send("brokkr_kitbash.ribs", object_name="Crate", ribs_name="CrateHoled", planes=GRID, **SIZES, holes=0.09)
    holed = bpy.data.objects.get("CrateHoled")
    one = 0.5 * 16 * (0.3 * DEPTH) ** 2 * math.sin(2 * math.pi / 16) * THICKNESS
    removed = (measure(bpy.data.objects["CrateSolid"].data)["volume"] - measure(holed.data)["volume"]) if holed is not None and solid else 0.0
    shape = measure(holed.data) if holed is not None else {}
    reading("holed", abs(removed / (55 * one) - 1.0))
    check("holes-manifold: five ribs that cross each get their eleven holes, cut a plane at a time: closed shells, and the volume gone is the holes' own",
          receipt["status"] == "accepted" and (report["ribs"], report["holes"], report["nonManifoldEdges"]) == (5, 55, 0) and (shape["shells"], shape["nonManifoldEdges"]) == (5, 0)
          and R["readings"]["holed"] < HOLED and abs(solid["volume"] - 5 * DEPTH * THICKNESS) < 1e-7
          and sorted(o.name for o in bpy.data.objects if o.name.startswith("Crate")) == ["Crate", "CrateHoled", "CrateSolid"], [receipt["message"], report, removed, 55 * one])
    refused("holes that overlap", {"object_name": "Crate", "ribs_name": "Bad", "planes": GRID, **SIZES, "holes": 0.02}, "planes[0]: the lightening holes did not cut cleanly")

    # --- ribs-refusals --------------------------------------------------------------------------------------------------------------
    section("ribs-refusals")
    POD = {"object_name": "Pod", "ribs_name": "New", "planes": flat(HEIGHTS), **SIZES}
    refused("a name an object has", {**POD, "ribs_name": "Fit"}, "ribs_name 'Fit' must be 1 to 63 characters and no object's name")
    refused("a plane that misses the cage", {**POD, "planes": flat([0.5, 9.0])}, "planes[1] misses 'Pod'")
    refused("65 planes", {**POD, "planes": flat([0.3 + 0.01 * k for k in range(65)])}, "planes must be a JSON array of 1 to 64 objects")
    refused("no plane", {**POD, "planes": "[]"}, "planes must be a JSON array of 1 to 64 objects")
    refused("planes that are not JSON", {**POD, "planes": "[{"}, "planes is not JSON")
    refused("a plane with no normal", {**POD, "planes": json.dumps([{"origin": [0.0, 0.0, 0.5]}])}, "planes[0] must be an object of origin and normal, each three numbers")
    refused("a plane whose normal has no length", {**POD, "planes": json.dumps([{"origin": [0.0, 0.0, 0.5], "normal": [0.0, 0.0, 0.0]}])}, "planes[0].normal has no direction")
    refused("17 longerons", {**POD, "longerons": json.dumps([BEAMS[0]] * 17)}, "longerons must be a JSON array of 0 to 16 objects")
    refused("ribs deeper than the pod is wide", {**POD, "planes": flat([0.5, 1.5]), "standoff": 0.15, "depth": 0.3}, "the section leaves a rib no room: it turns or closes in tighter than the rib reaches: lower standoff or depth")
    precise = json.dumps([{"origin": [0.012345678901234567, -0.012345678901234567, 0.3 + 0.012345678901234567 * k], "normal": [1.2345678901234567e-05, -1.2345678901234567e-05, 0.99999999987654321]} for k in range(64)])
    receipt, report = send("brokkr_kitbash.ribs", **{**POD, "ribs_name": "Sixtyfour", "planes": precise})
    check("planes-string-cap-below-64: 64 planes written at full precision, over 9000 characters, are taken", len(precise) > 9000 and receipt["status"] == "accepted" and len(report["sections"]) == 64,
          [len(precise), receipt["message"]])
    refused("a cage that is not a mesh", {**POD, "object_name": "Nothing"}, "No mesh object named 'Nothing'")
    refused("a section too long for its step", {**POD, "planes": flat([0.3 + 0.01 * k for k in range(64)]), "step": 0.002}, "The sections are over 20000 points at step 0.002")
    pod.scale = (1.0, 1.0, 1.01)
    bpy.context.view_layer.update()
    refused("a scaled cage", POD, "'Pod' is scaled, mirrored or sheared in the world")
    pod.scale = (1.0, 1.0, 1.0)
    crate.hide_viewport = True  # nothing depends on the crate's cage but its ribs, and children do not hold a parent out of the depsgraph... they do: so they go first
    for name in ("CrateSolid", "CrateHoled"):
        bpy.data.objects[name].parent = None
    bpy.context.view_layer.update()
    refused("a cage Blender does not evaluate", {"object_name": "Crate", "ribs_name": "New", "planes": GRID, **SIZES}, "Blender does not evaluate 'Crate' in this view layer")
    crate.hide_viewport = False
    extra = crate.modifiers.new("Second", "SOLIDIFY")
    bpy.context.view_layer.update()
    refused("a cage with two Solidifies", {"object_name": "Crate", "ribs_name": "New", "planes": GRID, **SIZES}, "'Crate' has 2 Solidify modifiers (Solidify, Second)")
    crate.modifiers.remove(extra)
    check("every refusal left the cages' modifiers shown", all(m.show_viewport for o in (pod, deck, legs, crate, dish, hip, creased, angle, sunk, narrow) for m in o.modifiers), None)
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
