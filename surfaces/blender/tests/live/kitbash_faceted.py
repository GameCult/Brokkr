"""Live proof, in a background Blender, of brokkr_kitbash.shell through run_intent: a loft of rings becomes a cage whose
crease runs stay crisp under subdivision while the rest stays smooth, a wall of plain offset with a filled rim, a
mirror, a rebuild in place under cutters and ribs, cut_many and ribs on the shell, and the refusals. Not part of the
unittest run: it needs Blender.

  blender --background --factory-startup --python-exit-code 1 --python surfaces/blender/tests/live/kitbash_faceted.py -- <out>

Run it with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories (it refuses
without them). <out> is an absolute path; writes <out>.result.json and exits 1 when a check failed.

Bounds follow lodur:ruling:deterministic-bound-margin: each sits at the geometric mean of the shipped worst reading
and the least claimed mutant's, both written beside it; the result file carries the readings. Costs are wall times
of this run, reported and never bounded. The checks run inside one try: an uncaught error is a failed check that
names its section, and the result file is always written.
"""
import importlib.util
import json
import math
import os
import statistics
import sys
import tempfile
import time
import traceback
import types
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import normal as triangle_normal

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
WORK = Path(tempfile.mkdtemp(prefix="brokkr-kitbash-faceted-"))
target.configure_action_dirs("", str(WORK))
target.reload_host_actions()
R = {"blender": bpy.app.version_string, "checks": [], "hostErrors": target.host_actions()[1], "readings": {}, "costs": {}}
COUNT, SECTION = [0], ["setup"]
WALL = 0.06
# Degrees: the largest dihedral angle anywhere inside the subdivided pauldron (not on its rim), which is on its creased
# column. Shipped 52; least claimed mutant 6.5 (S1, crease_edge not written: the cage subdivides smooth); the geometric
# mean, separation 2.8 each side.
CRISP = 18.0
# Degrees: the largest dihedral angle across a subdivided edge that carries no crease. Shipped 5.8; least claimed
# mutant 25 (W1, the weights written at the creases' own indices, not at the edges found by vertex pair: a crease
# lands on an edge that should have none); the geometric mean, separation 2.07 each side. C1 (a Subdivision that only
# splits, SIMPLE: every cage edge stays an edge) reads 51 here. S1 reads 6.5, 1.13 of shipped: CRISP claims it. W1 is
# also caught by the exact check below, crease_edge edge for edge.
SOFT = 12.0
# Metres from a corner of a sheet whose rim is 0 to the nearest vertex of its subdivided surface: with corners preserved
# the surface keeps the cage's corner. Shipped 0 (read as 1e-7, what a float32 mesh is good to); least claimed mutant
# 0.15 (S5, boundary_smooth ALL: the corner rounds off); the geometric mean, separation 900 each side.
CORNER = 1.6e-4
# The wall's volume over the designed surface's area times the thickness, less 1, as a magnitude. Shipped 0.028 (a wall
# grown inward loses volume inside the crown's curve, and a plain offset is thinner behind the creased shoulder); least
# claimed mutant 0.071 (S6, the Solidify above the Subdivision: the wall's own edges are rounded off); the geometric
# mean, separation 1.58 each side.
SOLID = 0.0447
# Metres between the thickness and the distance from a vertex of the wall's inner face to the designed surface. Shipped
# 0.0061 (a plain offset behind the creased shoulder: the wall is 0.0539 there, the thickness x cos(phi)); least claimed
# mutant 0.024 (S6: the inner face is subdivided again and pulls in); the geometric mean, separation 1.99 each side.
WALL_OFF = 0.0122
# Metres: the thickness at which the wedge of shell-fold folds, (W / 2^levels) / sin(phi) of its narrower facet, as
# measured on flat facets (docs/kitbash.md, Thickness at a crease). The wall is built at FOLD / FOLD_STEP (no inner
# face folded) and at FOLD x FOLD_STEP (some folded); FOLD_STEP is the 1.2 separation the margin rule asks on each
# side of the onset. The counts themselves are exact: count_folds is held to this script's own count, face for face.
FOLD, FOLD_STEP = 0.106, 1.2


def check(name, ok, detail=None):
    try:
        json.dumps(detail, default=str)
    except TypeError:  # a detail keyed by vertex pairs: the result file takes it as text, so a failed check is written and not a crash
        detail = repr(detail)
    R["checks"].append({"name": name, "ok": bool(ok), "detail": None if ok else detail})


def reading(name, value, least=False):
    """The worst of a metric: the largest, or with `least` the smallest."""
    R["readings"][name] = (min if least else max)(R["readings"].get(name, float(value)), float(value))
    return float(value)


def section(name):
    SECTION[0] = name


def send(action, **fields):
    COUNT[0] += 1
    receipt = target.run_intent(bpy.context, {"commandId": f"live-{COUNT[0]}", "requestedBy": "nibu/hands", "action": action, **fields})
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
                     [(m.name, m.type, m.show_viewport) for m in o.modifiers], o.data.name if o.type == "MESH" else None, len(o.data.polygons) if o.type == "MESH" else None,
                     np.round(points(o), 6).tolist() if o.type == "MESH" else None)
            for o in bpy.data.objects}, sorted(m.name for m in bpy.data.meshes), sorted(c.name for c in bpy.data.collections)


def refused(label, fields, expected):
    state = scene_state()
    receipt, _ = send("brokkr_kitbash.shell", **fields)
    check(f"refused, scene unchanged: {label}", receipt["status"] != "accepted" and expected in str(receipt["message"]) and scene_state() == state,
          [receipt["status"], receipt["message"]])


def points(obj):
    V = np.zeros(3 * len(obj.data.vertices))
    obj.data.vertices.foreach_get("co", V)
    return V.reshape(-1, 3)


def evaluated(obj, off=()):
    """This script's own copy of an object evaluated with the modifiers of the named types off, as a bmesh in its frame."""
    hidden = [m for m in obj.modifiers if m.type in off and m.show_viewport]
    for m in hidden:
        m.show_viewport = False
    try:
        bpy.context.view_layer.update()
        owner = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        bm = bmesh.new()
        bm.from_mesh(owner.to_mesh())
        owner.to_mesh_clear()
    finally:
        for m in hidden:
            m.show_viewport = True
        bpy.context.view_layer.update()
    bm.normal_update()
    return bm


def dihedrals(bm):
    """(degrees, crease weight, convex) of every edge between two faces."""
    layer = bm.edges.layers.float.get("crease_edge")
    rows = []
    for e in bm.edges:
        if len(e.link_faces) == 2:
            a, b = e.link_faces
            rows.append((math.degrees(a.normal.angle(b.normal, 0.0)), e[layer] if layer else 0.0, (b.calc_center_median() - a.calc_center_median()).dot(a.normal) < 0))
    return rows


def crease_weights(obj) -> dict:
    """{(low vertex, high vertex): weight} of the cage's crease_edge attribute, weights over 0 only."""
    attribute = obj.data.attributes.get("crease_edge")
    if attribute is None:
        return {}
    return {tuple(sorted(e.vertices)): round(attribute.data[e.index].value, 6) for e in obj.data.edges if attribute.data[e.index].value > 0}


def stack(obj):
    return [m.name for m in obj.modifiers]


def ring(y, s, dip=0.0):
    """One ring of the pauldron: over the crown from inboard (+x) to outboard and down the outer face, at y."""
    return [[x * s, y, z * s] for x, z in ((0.55, 1.2), (-0.2, 1.5), (-0.9, 1.35 - dip), (-1.35, 1.0), (-1.55, 0.3), (-1.65, -0.35))]


# A pauldron-like sheet, the one the cut's probes measured: 6 rings of 6 points running aft to fore, a concave dip in ring
# 2, the shoulder line (column 3) creased. Its rings run toward +y and its points toward -x, so by the winding rule the
# crown would face down: flip turns it up.
RINGS = [ring(-1.35, 0.85), ring(-0.8, 0.97), ring(-0.2, 1.0, dip=0.25), ring(0.4, 1.0), ring(0.9, 0.95), ring(1.2, 0.8)]
PAULDRON = {"rings": RINGS, "flip": True, "creases": [{"column": 3, "from": 0, "to": 5, "weight": 1.0}]}
CUTS = [{"name": f"Line{k}", "part": "slab", "params": "gap=0.02; length=0.8; depth=0.025", "origin": [x, y, 3.0], "direction": [0, 0, -1], **({"roll": 90} if k % 2 else {})}
        for k, (x, y) in enumerate(((-0.3, -0.5), (-0.3, 0.1), (-0.6, 0.6), (0.1, 0.7)))] + [
    {"name": f"Inset{k}", "part": "box", "params": "width=0.25; height=0.2; depth=0.03", "origin": [-3.0, y, 0.5], "direction": [1, 0, 0]} for k, y in enumerate((-0.5, 0.5))]
PLANES = json.dumps([{"origin": [0.0, y, 0.0], "normal": [0.0, 1.0, 0.0]} for y in (-0.6, 0.0, 0.6)])

try:
    # --- shell-crisp ------------------------------------------------------------------------------------------------------------
    section("shell-crisp")
    request = {"object_name": "Pauldron", "sheet": json.dumps(PAULDRON), "thickness": WALL, "bevel": 0.004}
    receipt, report = send("brokkr_kitbash.shell", **request)
    pauldron = bpy.data.objects.get("Pauldron")
    stored = json.loads(pauldron["kit_shell"]) if pauldron is not None and "kit_shell" in pauldron else {}
    built = core.sheet(PAULDRON)
    check("shell makes one mesh object in the scene: the cage as core.sheet builds it, vertex for vertex, and kit_shell the request",
          receipt["status"] == "accepted" and pauldron is not None and pauldron.users_collection == (bpy.context.scene.collection,) and pauldron.parent is None
          and np.abs(points(pauldron) - built.V).max() < 1e-6 and [tuple(p.vertices) for p in pauldron.data.polygons] == [tuple(q) for q in built.faces.reshape(-1, 4).tolist()]
          and sorted(stored) == ["bevel", "levels", "offset", "sheet", "thickness"] and stored["sheet"] == PAULDRON
          and (stored["levels"], stored["offset"]) == (3, -1.0) and abs(stored["thickness"] - WALL) < 1e-7, [receipt["message"], stored])
    check("shell reports cage facts: rings, points, quads, creased edges, the subdivided count, an upward facing, no children",
          report and sorted(report) == ["cageFaces", "cageVerts", "children", "closed", "corners", "creases", "facing", "folded", "levels", "object", "offset", "points", "poles", "rebuilt", "rings", "subdividedFaces", "thickness", "triangles"]
          and (report["cageVerts"], report["triangles"], report["poles"], report["closed"]) == (36, 0, {}, False)
          and (report["object"], report["rebuilt"], report["rings"], report["points"], report["cageFaces"], report["creases"], report["corners"], report["subdividedFaces"], report["levels"],
               report["thickness"], report["offset"], report["children"]) == ("Pauldron", False, 6, 6, 25, 25, 0, 1600, 3, 0.06, -1.0, [])
          and report["facing"][2] > 0.5 and abs(np.linalg.norm(report["facing"]) - 1.0) < 1e-5, report)
    smooth, wall = pauldron.modifiers.get("Kit Subsurf"), pauldron.modifiers.get("Kit Solidify")
    check("the stack is Kit Subsurf, Kit Solidify, Kit Bevel: creases used, corners preserved, a wall of plain offset inward with its rim filled",
          stack(pauldron) == ["Kit Subsurf", "Kit Solidify", "Kit Bevel"] and (smooth.levels, smooth.render_levels, smooth.use_creases, smooth.boundary_smooth) == (3, 3, True, "PRESERVE_CORNERS")
          and (wall.use_even_offset, wall.use_rim, wall.offset) == (False, True, -1.0) and abs(wall.thickness - WALL) < 1e-7 and abs(pauldron.modifiers["Kit Bevel"].width - 0.004) < 1e-7,
          stack(pauldron))
    # W1 dies here: the mesh's edges are not in the order core.sheet lists its creases, so the weights must be looked up by pair
    expected = {tuple(pair): round(weight, 6) for pair, weight in zip(built.creases.tolist(), built.weights.tolist())}
    check("crease_edge on the cage is the sheet's creases, edge for edge, and crease_vert is all zero", crease_weights(pauldron) == expected and len(expected) == 25
          and pauldron.data.attributes.get("crease_vert") is not None and max(d.value for d in pauldron.data.attributes["crease_vert"].data) == 0.0, crease_weights(pauldron))
    designed = evaluated(pauldron, ("SOLIDIFY", "BEVEL", "BOOLEAN"))
    rows = dihedrals(designed)
    reading("crisp", max(angle for angle, _, _ in rows), least=True)
    reading("soft", max([angle for angle, weight, _ in rows if weight == 0.0] or [180.0]))
    concave = sum(1 for angle, _, convex in rows if not convex and angle > 1.0)
    check("shell-crisp: the creased column stays a facet edge under three levels of subdivision, every other edge inside the plate stays smooth, and the dip is concave",
          R["readings"]["crisp"] > CRISP and R["readings"]["soft"] < SOFT and len(designed.faces) == report["subdividedFaces"] and concave > 20,
          [R["readings"], len(designed.faces), concave])

    # a semi-sharp ring, a vertex crease and a soft rim, written edge for edge
    MIXED = {"rings": RINGS, "flip": True, "rim": 0.0, "creases": [{"ring": 2, "from": 1, "to": 4, "weight": 0.6}, {"column": 3, "from": 0, "to": 5, "weight": 1.0},
                                                                   {"point": [4, 1], "weight": 0.8}]}
    receipt, report = send("brokkr_kitbash.shell", object_name="Mixed", sheet=json.dumps(MIXED), thickness=WALL, levels=2)
    mixed, built = bpy.data.objects.get("Mixed"), core.sheet(MIXED)
    expected = {tuple(pair): round(weight, 6) for pair, weight in zip(built.creases.tolist(), built.weights.tolist())}
    corner = [round(d.value, 6) for d in mixed.data.attributes["crease_vert"].data] if mixed is not None else []
    check("a semi-sharp ring run, a column run and a point land on their own edges and vertex; with rim 0 the boundary carries no crease",
          receipt["status"] == "accepted" and crease_weights(mixed) == expected and sorted(set(expected.values())) == [0.6, 1.0] and len(expected) == 8
          and corner == [0.8 if k == 4 * 6 + 1 else 0.0 for k in range(36)] and (report["creases"], report["corners"], report["subdividedFaces"]) == (8, 1, 400) and "Kit Bevel" not in stack(mixed),
          [receipt["message"], crease_weights(mixed)])
    surface = evaluated(mixed, ("SOLIDIFY",))
    for corner_at in (RINGS[0][0], RINGS[0][-1], RINGS[-1][0], RINGS[-1][-1]):
        reading("corner", max(1e-7, min((v.co - Vector(corner_at)).length for v in surface.verts)))
    surface.free()
    check("shell-crisp: a sheet whose rim is soft keeps its four corners", R["readings"]["corner"] < CORNER, R["readings"])

    # --- shell-fold: count_folds, against this script's own count on the evaluated wall -------------------------------------------
    section("shell-fold")
    # a ridge of two flat facets 0.3 and 1.0 wide, each tilted 45 degrees, full crease, levels 2: the narrower facet binds, (0.3 / 4) / sin 45 = 0.106
    wedge = {"rings": [[[-1.0 * math.sqrt(0.5), y, -1.0 * math.sqrt(0.5)], [0.0, y, 0.0], [0.3 * math.sqrt(0.5), y, -0.3 * math.sqrt(0.5)]] for y in (0.0, 0.5, 1.0)],
             "creases": [{"column": 1, "from": 0, "to": 2, "weight": 1.0}]}

    def own_folds(obj):
        """This script's count on its own evaluation: inner faces of the wall (Subsurf and Solidify alone) with a corner
        whose triangle, the corner and its two neighbours, faces with their outer twin's normal (mathutils' normals)."""
        wall_mesh = evaluated(obj, off=("BOOLEAN", "BEVEL"))
        wall_mesh.faces.ensure_lookup_table()
        count = len(obj.data.polygons) * 4 ** obj.modifiers["Kit Subsurf"].levels  # Solidify lists the outer faces, then their inner twins in the same order, then the rim
        found = 0
        for k in range(count):
            at = [v.co for v in wall_mesh.faces[count + k].verts]
            found += any(triangle_normal(at[i - 1], at[i], at[(i + 1) % len(at)]).dot(wall_mesh.faces[k].normal) > 0 for i in range(len(at)))
        wall_mesh.free()
        return found

    def folded(name, sheet, thickness, offset=-1.0, levels=2, **asked):
        """[the report's folded (-1: no report), this script's own count]."""
        _, told = send("brokkr_kitbash.shell", object_name=name, sheet=json.dumps(sheet), thickness=thickness, offset=offset, levels=levels, **asked)
        return [told.get("folded", -1) if told else -1, own_folds(bpy.data.objects[name]) if name in bpy.data.objects else -1]

    under, over = folded("FoldUnder", wedge, FOLD / FOLD_STEP, count_folds=True), folded("FoldOver", wedge, FOLD * FOLD_STEP, count_folds=True)
    reading("foldUnder", under[1])
    reading("foldOver", over[1], least=True)
    check("shell-fold: count_folds counts no folded face on a creased ridge under the thickness its narrower facet holds, and the faces this script counts over it",
          under == [0, 0] and over[0] == over[1] > 0, [under, over])
    unasked, outward = folded("FoldUnasked", wedge, FOLD * FOLD_STEP), folded("FoldOut", wedge, 0.3, offset=1.0, count_folds=True)
    check("shell-fold: folded is null unless count_folds asks, whatever the wall does, and a ridge under a wall grown outward folds nowhere",
          unasked[0] is None and unasked[1] == over[1] and outward == [0, 0], [unasked, outward])
    lofts = json.loads((SURFACE / "tests" / "fixtures" / "fold_lofts.json").read_text(encoding="utf-8"))["lofts"]
    seeded = {f"{loft['seed']} offset {loft['offset']:g}": folded(f"Loft{loft['seed']}", loft["sheet"], loft["thickness"], offset=loft["offset"], levels=loft["levels"], count_folds=True) for loft in lofts}
    held = {f"{loft['seed']} offset {loft['offset']:g}": folded(f"Held{loft['seed']}", loft["sheet"], loft["holds"], offset=loft["offset"], levels=loft["levels"], count_folds=True) for loft in lofts if loft["holds"]}
    R["folds"] = {"seeded": seeded, "held": held}
    check("shell-fold: on seeded lofts, at offsets -1, 0 and 1, count_folds counts the faces this script counts at a thickness the wall folds at, and none at one it holds",
          len(seeded) == 3 and all(told == own > 0 for told, own in seeded.values()) and held and all(pair == [0, 0] for pair in held.values()), [seeded, held])
    for name in ["FoldUnder", "FoldOver", "FoldUnasked", "FoldOut"] + [f"{kind}{loft['seed']}" for loft in lofts for kind in ("Loft", "Held")]:
        if name in bpy.data.objects:
            bpy.data.objects.remove(bpy.data.objects[name])

    # --- shell-solid ------------------------------------------------------------------------------------------------------------
    section("shell-solid")
    pauldron.modifiers["Kit Bevel"].show_viewport = False  # the wall alone: a bevel rounds its edges
    whole = evaluated(pauldron)
    pauldron.modifiers["Kit Bevel"].show_viewport = True
    area = sum(f.calc_area() for f in designed.faces)
    outer = BVHTree.FromBMesh(designed)
    inner = [v.co for v in whole.verts if all(outer.find_nearest(f.calc_center_median())[3] > WALL / 2 for f in v.link_faces)]
    reading("solid", abs(whole.calc_volume(signed=True) / (area * WALL) - 1.0))
    for co in inner:
        reading("wallOff", abs(outer.find_nearest(co)[3] - WALL))
    check("shell-solid: the plate is a closed wall behind the designed surface, its thickness off it but for the creased shoulder's cosine, its rim filled",
          sum(1 for e in whole.edges if not e.is_manifold) == 0 and whole.calc_volume(signed=True) > 0 and len(whole.faces) == 2 * 1600 + 4 * 40 and len(inner) > 0.9 * len(designed.verts)
          and R["readings"]["solid"] < SOLID and R["readings"]["wallOff"] < WALL_OFF, [R["readings"], len(whole.faces), len(inner), len(designed.verts)])
    whole.free()

    # a mirrored breast sheet: symmetric as evaluated
    half = [[[0.0, -0.5 - 0.05 * i, 0.3 * i], [0.3, -0.45 - 0.05 * i, 0.3 * i], [0.6, -0.2, 0.3 * i + 0.05], [0.7, 0.2, 0.3 * i]] for i in range(4)]
    BREAST = {"rings": half, "mirror": True, "creases": [{"column": 1, "from": 0, "to": 3, "weight": 1.0}, {"ring": 2, "from": 0, "to": 1, "weight": 0.7}]}
    receipt, report = send("brokkr_kitbash.shell", object_name="Breast", sheet=json.dumps(BREAST), thickness=0.05, levels=2)
    breast = bpy.data.objects.get("Breast")
    plate = evaluated(breast) if breast is not None else None
    V = np.array([v.co[:] for v in plate.verts]) if plate is not None else np.zeros((1, 3))
    mirrored = {tuple(np.round(v * (-1.0, 1.0, 1.0), 5) + 0.0) for v in V} == {tuple(np.round(v, 5) + 0.0) for v in V}
    check("a mirrored sheet is a plate symmetric in x, facing forward (-y), its creases on both halves", receipt["status"] == "accepted" and mirrored and report["points"] == 7
          and report["facing"][1] < -0.5 and abs(report["facing"][0]) < 1e-6 and report["creases"] == 2 * 6 + 2 * 3 + 2 * 3 + 2
          and sum(1 for e in plate.edges if not e.is_manifold) == 0, [receipt["message"], report])
    if plate is not None:
        plate.free()

    # --- shell-composes ---------------------------------------------------------------------------------------------------------
    section("shell-composes")
    receipt, cut = send("brokkr_kitbash.cut_many", object_name="Pauldron", cuts=json.dumps(CUTS))
    check("shell-composes: cut_many takes four panel lines and two insets on a shell, and its Boolean goes after the wall and above the bevel",
          receipt["status"] == "accepted" and stack(pauldron) == ["Kit Subsurf", "Kit Solidify", "Kit Difference", "Kit Bevel"]
          and sorted(c.name for c in pauldron.children) == sorted(c["name"] for c in CUTS), [receipt["message"], stack(pauldron)])
    receipt, ribbed = send("brokkr_kitbash.ribs", object_name="Pauldron", ribs_name="PauldronRibs", planes=PLANES, standoff=0.01, depth=0.03, thickness=0.014)
    ribs = bpy.data.objects.get("PauldronRibs")
    behind = ribs is not None
    for v in (points(ribs) if ribs is not None else ()):
        on, normal, _, _ = outer.find_nearest(Vector(v))
        behind = behind and (Vector(v) - on).dot(normal) < 0
    check("shell-composes: ribs takes a shell, reads its thickness from Kit Solidify, and stands behind the plate: on the side the cage's normals face away from",
          receipt["status"] == "accepted" and behind and ribs.parent == pauldron and ribbed["thickness"] == 0.06 and ribbed["ribs"] >= 3 and ribbed["nonManifoldEdges"] == 0,
          [receipt["message"], ribbed])
    receipt, deep = send("brokkr_kitbash.ribs", object_name="Pauldron", ribs_name="PauldronDeep", planes=PLANES, standoff=0.03, depth=0.08, thickness=0.014)
    R["readings"]["ribsAcrossTheCrease"] = 1.0 if receipt["status"] == "accepted" else 0.0  # a reading, not a check: deep ribs behind a creased plate are ribs' to clip or refuse
    R["creaseRibs"] = str(receipt["message"])[:300]
    if bpy.data.objects.get("PauldronDeep") is not None:
        bpy.data.objects.remove(bpy.data.objects["PauldronDeep"])
    bpy.context.view_layer.update()

    # --- shell-rebuild ----------------------------------------------------------------------------------------------------------
    section("shell-rebuild")
    before = {"pointer": pauldron.as_pointer(), "mesh": pauldron.data.as_pointer(), "children": {c.name: (c.as_pointer(), np.array(c.matrix_basis).tolist(), c.parent.name) for c in pauldron.children},
              "cutters": sorted(o.name for o in pauldron.modifiers["Kit Difference"].collection.objects), "collection": pauldron.modifiers["Kit Difference"].collection.as_pointer(),
              "ribs": points(ribs).copy(), "slots": len(pauldron.material_slots)}
    MOVED = {**PAULDRON, "rings": [[[x, y, z + 0.1 * (1.0 - abs(y))] for x, y, z in r] for r in RINGS]}  # the crown lifted, most in the middle
    receipt, report = send("brokkr_kitbash.shell", object_name="Pauldron", sheet=json.dumps(MOVED), thickness=0.05, levels=2, bevel=0.004)
    again = bpy.data.objects.get("Pauldron")
    wall = again.modifiers.get("Kit Solidify")
    check("shell-rebuild: the same object and mesh datablock, its cutters and ribs still its children at unchanged matrices, the Boolean's collection untouched, the stack in order",
          receipt["status"] == "accepted" and again is not None and (again.as_pointer(), again.data.as_pointer()) == (before["pointer"], before["mesh"])
          and {c.name: (c.as_pointer(), np.array(c.matrix_basis).tolist(), c.parent.name) for c in again.children} == before["children"] and len(before["children"]) == 7
          and (sorted(o.name for o in again.modifiers["Kit Difference"].collection.objects), again.modifiers["Kit Difference"].collection.as_pointer()) == (before["cutters"], before["collection"])
          and len(before["cutters"]) == 6 and stack(again) == ["Kit Subsurf", "Kit Solidify", "Kit Difference", "Kit Bevel"] and np.array_equal(points(ribs), before["ribs"]),
          [receipt["message"], stack(again), sorted(c.name for c in again.children)])
    check("shell-rebuild: the cage is the new sheet's, the modifiers' settings and kit_shell follow, and the report says rebuilt and names the children",
          report and report["rebuilt"] is True and report["children"] == sorted(before["children"]) and (report["levels"], report["thickness"], report["subdividedFaces"]) == (2, 0.05, 400)
          and np.abs(points(again) - core.sheet(MOVED).V).max() < 1e-6 and abs(points(again)[:, 2].max() - (1.5 + 0.1 * 0.8)) < 1e-6 and (again.modifiers["Kit Subsurf"].levels, again.modifiers["Kit Subsurf"].render_levels) == (2, 2)
          and abs(wall.thickness - 0.05) < 1e-7 and json.loads(again["kit_shell"])["sheet"] == MOVED and json.loads(again["kit_shell"])["levels"] == 2
          and crease_weights(again) == {tuple(pair): round(weight, 6) for pair, weight in zip(core.sheet(MOVED).creases.tolist(), core.sheet(MOVED).weights.tolist())}, report)
    plate = evaluated(again)
    check("shell-rebuild: the rebuilt plate is still cut, and closed", sum(1 for e in plate.edges if not e.is_manifold) == 0 and len(plate.faces) > 2 * 400 + 4 * 20 + 20, len(plate.faces))
    plate.free()
    receipt, report = send("brokkr_kitbash.shell", object_name="Pauldron", sheet=json.dumps(MOVED), thickness=0.05, levels=2, bevel=0.004, count_folds=True)
    check("shell-rebuild: count_folds under cutters counts the wall as this script does and leaves the stack shown, in order",
          receipt["status"] == "accepted" and report and report["folded"] == own_folds(again) and [(m.name, m.show_viewport) for m in again.modifiers]
          == [("Kit Subsurf", True), ("Kit Solidify", True), ("Kit Difference", True), ("Kit Bevel", True)], [receipt["message"], report and report.get("folded"), [(m.name, m.show_viewport) for m in again.modifiers]])

    # --- costs: wall times of this run, never bounded -----------------------------------------------------------------------------
    section("costs")
    times = {"shell": [], "shellCountingFolds": [], "evaluation": [], "rebuildUnderCuts": [], "rebuildCall": [], "rebuildCallCountingFolds": []}
    for k in range(3):
        name = f"Timed{k}"
        start = time.perf_counter()
        bpy.ops.brokkr_kitbash.shell(object_name=name, sheet=json.dumps(PAULDRON), thickness=WALL)
        times["shell"].append(time.perf_counter() - start)
        start = time.perf_counter()
        bpy.ops.brokkr_kitbash.shell(object_name=name + "Counted", sheet=json.dumps(PAULDRON), thickness=WALL, count_folds=True)
        times["shellCountingFolds"].append(time.perf_counter() - start)
        bpy.data.objects[name].update_tag()  # Blender's own update after the action evaluated it already: once more, alone
        start = time.perf_counter()
        faces = len(bpy.data.objects[name].evaluated_get(bpy.context.evaluated_depsgraph_get()).data.polygons)  # one whole evaluation: Subdivision and Solidify
        times["evaluation"].append(time.perf_counter() - start)
        start = time.perf_counter()
        bpy.ops.brokkr_kitbash.shell(object_name="Pauldron", sheet=json.dumps(MOVED if k % 2 else PAULDRON), thickness=WALL, bevel=0.004)
        cut_faces = len(pauldron.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.polygons)  # with its one Boolean of six cutters
        times["rebuildUnderCuts"].append(time.perf_counter() - start)
        for counting in (False, True):  # the call alone: what count_folds adds to a rebuild under six cutters
            start = time.perf_counter()
            bpy.ops.brokkr_kitbash.shell(object_name="Pauldron", sheet=json.dumps(MOVED if k % 2 else PAULDRON), thickness=WALL, bevel=0.004, count_folds=counting)
            times["rebuildCallCountingFolds" if counting else "rebuildCall"].append(time.perf_counter() - start)
    R["costs"] = {name: float(f"{statistics.median(values):.2g}") for name, values in times.items()}
    check("costs: the timed shells evaluated whole", faces == 3360 and cut_faces > 3360, [faces, cut_faces])

    # --- shell-refusals ---------------------------------------------------------------------------------------------------------
    section("shell-refusals")
    SHEET = json.dumps(PAULDRON)
    plain = bpy.data.objects.new("Plain", bpy.data.meshes.new("Plain"))
    plain.data.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
    bpy.context.scene.collection.objects.link(plain)
    empty = bpy.data.objects.new("Empty", None)
    bpy.context.scene.collection.objects.link(empty)
    bpy.context.view_layer.update()
    refused("a mesh of that name that is no shell", {"object_name": "Plain", "sheet": SHEET}, "An object named 'Plain' exists and is no shell")
    refused("an object of that name that is no mesh", {"object_name": "Empty", "sheet": SHEET}, "An object named 'Empty' exists and is no shell")
    refused("a ribs object", {"object_name": "PauldronRibs", "sheet": SHEET}, "An object named 'PauldronRibs' exists and is no shell")
    mixed.scale = (1.0, 1.0, 1.01)
    bpy.context.view_layer.update()
    refused("a scaled shell", {"object_name": "Mixed", "sheet": SHEET}, "'Mixed' is scaled, mirrored or sheared in the world")
    mixed.scale = (1.0, 1.0, 1.0)
    twin = bpy.data.objects.new("Twin", mixed.data)
    bpy.context.scene.collection.objects.link(twin)
    bpy.context.view_layer.update()
    refused("a shell that shares its mesh", {"object_name": "Mixed", "sheet": SHEET}, "'Mixed' shares its mesh 'Mixed' with 1 other user(s)")
    bpy.data.objects.remove(twin)
    bpy.context.view_layer.update()
    uneven = {"rings": [RINGS[0], RINGS[1][:5]]}
    refused("a sheet of unequal rings, on a new name", {"object_name": "New", "sheet": json.dumps(uneven)}, "sheet.rings[1] has 5 points and sheet.rings[0] has 6")
    refused("a sheet of unequal rings, on a shell", {"object_name": "Mixed", "sheet": json.dumps(uneven)}, "sheet.rings[1] has 5 points and sheet.rings[0] has 6")
    refused("a run past the ring", {"object_name": "Mixed", "sheet": json.dumps({**PAULDRON, "creases": [{"ring": 0, "from": 0, "to": 6, "weight": 1}]})},
            "sheet.creases[0].to must be a whole number from 0 to 5, not 6")
    refused("two weights on one edge", {"object_name": "Mixed", "sheet": json.dumps({**PAULDRON, "creases": [{"ring": 1, "from": 0, "to": 2, "weight": 1}, {"ring": 1, "from": 1, "to": 3, "weight": 0.5}]})},
            "sheet.creases[1] gives an edge weight 0.5 that sheet.creases[0] gives 1")
    mixed.modifiers["Kit Solidify"].show_viewport = False
    refused("count_folds on a shell whose Kit Solidify is hidden", {"object_name": "Mixed", "sheet": SHEET, "count_folds": True}, "'Mixed' has its Kit Solidify hidden in viewports")
    mixed.modifiers["Kit Solidify"].show_viewport = True
    refused("a sheet that is not JSON", {"object_name": "Mixed", "sheet": "{rings"}, "sheet is not JSON")
    refused("a sheet with an unknown key", {"object_name": "New", "sheet": json.dumps({**PAULDRON, "inside": [0, 0, 0]})}, "sheet has no key 'inside'")
    dense = {"rings": [[[j / 10, 0, i / 10] for j in range(34)] for i in range(34)]}
    refused("too many faces", {"object_name": "New", "sheet": json.dumps(dense), "levels": 4}, "1089 cage quads at 4 levels subdivide to 278784 faces, over 262144")
    receipt, report = send("brokkr_kitbash.shell", object_name="Dense", sheet=json.dumps(dense), levels=3, thickness=0.01)
    check("the same sheet at three levels is taken", receipt["status"] == "accepted" and report["subdividedFaces"] == 69696, receipt["message"])
    check("no refusal made an object", "New" not in bpy.data.objects, None)
except Exception:  # noqa: BLE001  whatever it was, it is a failed check with a name, not a missing result file
    check(f"no uncaught error in section: {SECTION[0]}", False, traceback.format_exc().splitlines()[-6:])
finally:
    R["ok"] = all(c["ok"] for c in R["checks"])
    R["readings"] = {name: float(f"{value:.2g}") for name, value in sorted(R["readings"].items())}
    costs = R.pop("costs", None)  # wall time is this machine's: printed, and kept out of the result file
    Path(OUT + ".result.json").write_text(json.dumps(R, indent=1, default=str), encoding="utf-8")
    for c in R["checks"]:
        print("CHECK", "ok  " if c["ok"] else "FAIL", c["name"], "" if c["ok"] else c["detail"], flush=True)
    print("READINGS", R["readings"], flush=True)
    print("SECONDS", costs, flush=True)
sys.exit(0 if R["ok"] else 1)
