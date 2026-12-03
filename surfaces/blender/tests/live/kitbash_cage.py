"""Live proof, in a background Blender, of brokkr_kitbash.shell's free cage through run_intent: a cage of triangles
and quads with declared poles becomes a shell whose subdivided face count is the reported one at each level, takes a
wall, counts folds and is cut; a narrow plate's wall throws no needle and a hexagon's thin wall does not fold; a
mirrored cage closes over its seam; a loft shell is rebuilt in place as a free cage
under its cutters; the pole gate refuses without writing; tools/cage_export.py reads a cage back, an open one
included, as its maker's Subdivision draws it; and tools/cage_score.py ranks a near copy, a moved vertex, an
over-creased and a creaseless cage in that order. Not part of the unittest run: it needs Blender.

  blender --background --factory-startup --python-exit-code 1 --python surfaces/blender/tests/live/kitbash_cage.py -- <out>

Run it with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories (it refuses
without them). <out> is an absolute path; writes <out>.result.json and exits 1 when a check failed.

Bounds follow lodur:ruling:deterministic-bound-margin: each sits at the geometric mean of the shipped reading and
its mutant's, both written beside it, and is compared as it stands; an order between two readings asks 1.2
between them; the result file carries the readings. The checks run inside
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
import cage_export  # noqa: E402
import cage_score  # noqa: E402

core = cage_export.load_core()
sys.path.append(str(SURFACE))
bpy.ops.wm.read_factory_settings(use_empty=True)
for module in ("brokkr_mesh_polish", "brokkr_kitbash"):
    addon_utils.enable(module, default_set=True)
target = bt.BrokkrBlenderTarget(bpy)
WORK = Path(tempfile.mkdtemp(prefix="brokkr-kitbash-cage-"))
target.configure_action_dirs("", str(WORK))
target.reload_host_actions()
R = {"blender": bpy.app.version_string, "checks": [], "hostErrors": target.host_actions()[1], "readings": {}}
COUNT, SECTION = [0], ["setup"]
# Degrees: the largest dihedral angle across an edge of the tent's subdivided surface off its boundary; it is on the
# creased ridge. Shipped 71; least claimed mutant 16 (K1, the free form's creases not written to crease_edge: the
# ridge subdivides smooth), read here by clearing the attribute; the geometric mean, separation 2.1 each side.
CRISP = 34.0
# Per cent of the reference's extent: cage_score's Hausdorff distance. Shipped (the tent against itself) 0, read as
# 5e-5 (the reading is rounded to 1e-4); the mutant is one stated move, the apex lifted 5% of the extent, 3.3; the
# geometric mean, separation 260 each side. A smaller move is not claimed.
SAME = 1.3e-2
# Per cent of extent: the worst distance, both ways, between an open plate as Blender's Subdivision at Boundary Smooth
# All draws it and as shell builds cage_export's document of it. Shipped 1.7e-5; mutant B1 (the shell's Kit Subsurf at
# Keep Corners, read here by setting it) 7.7; the geometric mean, separation 670 each side. A closed cage does not tell
# the two apart, and a hand-modelled hull's own round trip is 0.28 (its seam snap): the open plate stands inside that.
OPEN = 1.1e-2
# Wall thicknesses: how far the furthest vertex of a narrow plate, as evaluated, stands beyond its cage's bounds.
# Shipped 0.95; mutant W1 (Kit Solidify at even offset, read here by setting it: a pinned corner's vertex moves the
# thickness over the cosine of its crease's half-angle) 3.28; the geometric mean, separation 1.86 each side.
NEEDLE = 1.77
# Inner faces of a hexagon plate's wall that fold, read as the count + 1. Shipped 0, read 1; W1 20, read 21; the
# geometric mean, separation 4.6 each side.
FOLDS = 4.6


# A tent: four triangles round an apex of valence 4 with two ridges creased, and a quad hung under one edge: 7
# vertices, vertices 1 and 2 boundary poles of valence 4.
TENT = {"verts": [[0.0, 0.0, 0.5], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [1.0, 0.0, -1.0], [0.0, 1.0, -1.0]],
        "faces": [[0, 1, 2], [0, 2, 3], [0, 3, 4], [0, 4, 1], [2, 1, 5, 6]], "creases": [[0, 1, 1.0], [0, 3, 1.0]], "poles": [1, 2], "rim": 0.0}
# Half a lozenge hull, mirrored: seam vertices 0 to 3 (one 4 mm off the plane), a nose and tail triangle each side.
HULL = {"verts": [[0.0, -1.0, 0.0], [0.004, 0.0, 0.3], [0.0, 1.0, 0.0], [0.0, 0.0, -0.3], [0.6, 0.0, 0.0]],
        "faces": [[0, 4, 1], [1, 4, 2], [2, 4, 3], [3, 4, 0]], "creases": [[0, 4, 1.0], [4, 2, 1.0]], "mirror": True}
LOFT = {"rings": [[[0.3 * j - 0.45, 0.02 * j * j, 0.3 * i] for j in range(4)] for i in range(3)], "flip": True}
# Two crowns, each the outline of a plate's raised face in the plane y = 0: a strip 0.13 m wide and 1.2 m long, and a hexagon 1.2 m across.
STRIP = [[-0.06, 0.0, 0.6], [-0.07, 0.0, -0.6], [0.07, 0.0, -0.6], [0.06, 0.0, 0.6]]
HEXAGON = [[-0.5, 0.0, 0.6], [-0.62, 0.0, 0.1], [-0.4, 0.0, -0.7], [0.4, 0.0, -0.7], [0.62, 0.0, 0.1], [0.5, 0.0, 0.6]]
CUTS = [{"name": "TentLine", "part": "slab", "params": "gap=0.02; length=0.4; depth=0.03", "origin": [0.3, -0.35, 3.0], "direction": [0, 0, -1]}]


def check(name, ok, detail=None):
    R["checks"].append({"name": name, "ok": bool(ok), "detail": None if ok else json.loads(json.dumps(detail, default=str))})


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


def evaluated(obj, only=None):
    """An object as Blender evaluates it, as a bmesh; with `only`, with just the modifiers of those names shown."""
    hidden = [m for m in obj.modifiers if only is not None and m.name not in only and m.show_viewport]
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


def sharpest(obj):
    bm = evaluated(obj, only=("Kit Subsurf",))
    worst = max(math.degrees(e.link_faces[0].normal.angle(e.link_faces[1].normal, 0.0)) for e in bm.edges if len(e.link_faces) == 2)
    bm.free()
    return worst


def crown_plate(crown, flare=0.06, drop=0.07, dome=0.03):
    """The cage of a plate as the mech experiments block one, facing -y: the crown ring with its sides creased, a skirt
    ring flared out of it and dropped back, one centre vertex domed, every ring corner pinned: 2N + 1 vertices."""
    P = np.array(crown, dtype=float)
    N = len(P)
    normal = np.cross(P, np.roll(P, -1, axis=0)).sum(axis=0)
    if normal[1] > 0:
        P, normal = P[::-1].copy(), -normal
    normal, centre = normal / np.linalg.norm(normal), P.mean(axis=0)
    out = (P - centre) - np.outer((P - centre) @ normal, normal)
    skirt = P + flare * out / np.linalg.norm(out, axis=1)[:, None] - drop * normal
    return {"verts": np.vstack([P, skirt, centre + dome * normal]).round(5).tolist(),
            "faces": [[i, (i + 1) % N, 2 * N] for i in range(N)] + [[N + i, N + (i + 1) % N, (i + 1) % N, i] for i in range(N)],
            "creases": [[i, (i + 1) % N, 1.0] for i in range(N)], "corners": [[i, 1.0] for i in range(2 * N)], "poles": [] if N == 4 else [2 * N], "rim": 0.0}


def beyond(obj, sheet):
    """Metres: how far the furthest vertex of an object, as evaluated, stands outside its cage's bounds along an axis."""
    bm = evaluated(obj)
    at = np.array([v.co[:] for v in bm.verts])
    bm.free()
    cage = np.array(sheet["verts"])
    return float(max((cage.min(axis=0) - at).max(), (at - cage.max(axis=0)).max(), 0.0))


def state():
    return {o.name: (sorted(k for k in o.keys() if k.startswith("kit_")), len(o.data.vertices) if o.type == "MESH" else None, [m.name for m in o.modifiers]) for o in bpy.data.objects}, sorted(m.name for m in bpy.data.meshes)


try:
    # --- live-free-cage-shell: counts at each level ----------------------------------------------------------------
    section("free-cage-triangle-counts")
    for levels in (1, 2, 3):
        receipt, report = send("brokkr_kitbash.shell", object_name="Tent", sheet=json.dumps(TENT), thickness=0.04, levels=levels, count_folds=True)
        tent = bpy.data.objects.get("Tent")
        expected = 1 * 4 ** levels + 4 * 3 * 4 ** (levels - 1)
        bm = evaluated(tent, only=("Kit Subsurf",))
        faces, sides = len(bm.faces), {len(f.verts) for f in bm.faces}
        bm.free()
        wall = evaluated(tent, only=("Kit Subsurf", "Kit Solidify"))
        closed, walled = all(e.is_manifold for e in wall.edges), len(wall.faces)
        wall.free()
        check(f"a cage of 4 triangles and a quad at {levels} levels: subdividedFaces is 4^L + 4 * 3 * 4^(L-1) and the evaluated surface has that many faces, all quads",
              receipt["status"] == "accepted" and report["subdividedFaces"] == expected == faces and sides == {4}, [receipt["message"], expected, faces, sides])
        check(f"at {levels} levels the wall is closed, twice the surface and a rim, and count_folds counts none folded",
              closed and walled == 2 * expected + 6 * 2 ** levels and report["folded"] == 0, [closed, walled, report and report["folded"]])  # the tent's boundary is 6 cage edges
    built = core.sheet(TENT)
    check("the report carries the cage's facts: 7 vertices, 5 faces of which 4 triangles, 2 creases, two poles of valence 4, open; rings and points null",
          report and {k: report[k] for k in ("rings", "points", "cageVerts", "cageFaces", "triangles", "creases", "corners", "poles", "closed")}
          == {"rings": None, "points": None, "cageVerts": 7, "cageFaces": 5, "triangles": 4, "creases": 2, "corners": 0, "poles": {"4": 2}, "closed": False}, report)
    check("the cage mesh is core.sheet's, face for face, and kit_shell is the request",
          [tuple(p.vertices) for p in tent.data.polygons] == [tuple(f) for f in TENT["faces"]] and np.abs(np.array([v.co[:] for v in tent.data.vertices]) - built.V).max() < 1e-6
          and json.loads(tent["kit_shell"])["sheet"] == TENT, tent["kit_shell"])

    # --- plain-wall: the Solidify's plain offset ---------------------------------------------------------------------------
    section("plain-wall")
    strip, hexagon = crown_plate(STRIP), crown_plate(HEXAGON)
    receipt, report = send("brokkr_kitbash.shell", object_name="Strip", sheet=json.dumps(strip), thickness=0.04, levels=2, bevel=0.01)
    plate = bpy.data.objects.get("Strip")
    needle = beyond(plate, strip) / 0.04
    plate.modifiers["Kit Solidify"].use_even_offset = True  # W1
    R["readings"].update({"needleThicknesses": needle, "needleThicknessesW1": beyond(plate, strip) / 0.04})
    check(f"plain-wall-no-needle: a plate 0.13 m wide with a wall of 0.04 stands under {NEEDLE} thicknesses beyond its cage's bounds, and over that at even offset",
          receipt["status"] == "accepted" and report["cageVerts"] == 9 and needle < NEEDLE < R["readings"]["needleThicknessesW1"], [receipt["message"], R["readings"]])
    receipt, report = send("brokkr_kitbash.shell", object_name="Hexagon", sheet=json.dumps(hexagon), thickness=0.015, levels=2, count_folds=True)
    plate = bpy.data.objects.get("Hexagon")
    plate.modifiers["Kit Solidify"].use_even_offset = True  # W1
    even = sys.modules["brokkr_kitbash"].BROKKR_KITBASH_OT_shell.folded_faces(bpy.context, plate, report["subdividedFaces"])
    R["readings"].update({"foldedPlusOne": report["folded"] + 1, "foldedPlusOneW1": even + 1})
    check(f"plain-wall-folds: a hexagon plate 1.2 m across with a wall of 0.015 folds no inner face of its 168 (the count + 1 under {FOLDS}), and over that at even offset",
          receipt["status"] == "accepted" and (report["cageVerts"], report["subdividedFaces"], report["poles"]) == (13, 168, {"6": 1}) and report["folded"] + 1 < FOLDS < even + 1, [receipt["message"], report, even])
    for name in ("Strip", "Hexagon"):
        mesh = bpy.data.objects[name].data
        bpy.data.objects.remove(bpy.data.objects[name])
        bpy.data.meshes.remove(mesh)

    # --- the creases reach the surface -----------------------------------------------------------------------------------
    section("free-cage-crisp")
    crisp = sharpest(tent)
    attribute = tent.data.attributes["crease_edge"]
    kept = [d.value for d in attribute.data]
    attribute.data.foreach_set("value", [0.0] * len(kept))  # K1: what the surface is when the creases are not written
    tent.data.update()
    soft = sharpest(tent)
    attribute.data.foreach_set("value", kept)
    tent.data.update()
    R["readings"].update({"crispDegrees": crisp, "crispDegreesK1": soft})
    check(f"the creased ridge stays an edge under subdivision: over {CRISP} degrees, and under it with crease_edge cleared", crisp > CRISP and soft < CRISP, [crisp, soft])

    # --- cut -------------------------------------------------------------------------------------------------------------
    section("live-free-cage-shell")
    receipt, cut = send("brokkr_kitbash.cut_many", object_name="Tent", cuts=json.dumps(CUTS))
    plate = evaluated(tent)
    check("cut_many cuts a free-cage shell: the Boolean stands after the wall, the plate has more faces than the wall it was cut from (a Boolean that cut nothing leaves as many) and no non-manifold edge",
          receipt["status"] == "accepted" and [m.name for m in tent.modifiers] == ["Kit Subsurf", "Kit Solidify", "Kit Difference"] and len(plate.faces) > walled
          and sum(1 for e in plate.edges if not e.is_manifold) == 0, [receipt["message"], len(plate.faces), walled, sum(1 for e in plate.edges if not e.is_manifold)])
    plate.free()

    # --- mirror ----------------------------------------------------------------------------------------------------------
    section("free-cage-mirror")
    receipt, report = send("brokkr_kitbash.shell", object_name="Hull", sheet=json.dumps(HULL), thickness=0.01)
    hull = bpy.data.objects.get("Hull")
    bm = evaluated(hull, only=("Kit Subsurf",))
    check("a mirrored cage closes over its seam: 6 vertices from 5, 8 triangles, the vertex 4 mm off the plane snapped onto it, no boundary edge on the cage or its surface, and its poles reported",
          receipt["status"] == "accepted" and (report["cageVerts"], report["cageFaces"], report["triangles"], report["closed"], report["creases"], report["subdividedFaces"]) == (6, 8, 8, True, 4, 8 * 3 * 16)
          and abs(hull.data.vertices[1].co.x) < 1e-9 and all(e.is_manifold for e in bm.edges) and len(bm.faces) == 384 and report["poles"] == {}, report)
    bm.free()

    # --- rebuild a loft as a free cage -------------------------------------------------------------------------------------
    section("free-cage-rebuild")
    receipt, _ = send("brokkr_kitbash.shell", object_name="Plate", sheet=json.dumps(LOFT), thickness=0.03)
    plate_obj = bpy.data.objects["Plate"]
    plate_obj.data.materials.append(bpy.data.materials.new("Khaki"))
    receipt, _ = send("brokkr_kitbash.cut_many", object_name="Plate", cuts=json.dumps([{"name": "PlateLine", "part": "slab", "params": "gap=0.02; length=0.3; depth=0.02", "origin": [0.0, 3.0, 0.3], "direction": [0, -1, 0]}]))
    before = (plate_obj.as_pointer(), plate_obj.data.as_pointer(), sorted(c.name for c in plate_obj.children), sorted(o.name for o in plate_obj.modifiers["Kit Difference"].collection.objects), [s.material.name for s in plate_obj.material_slots])
    loft = core.sheet(LOFT)
    quads = loft.faces.reshape(-1, 4).tolist()
    FREE = {"verts": [[round(c, 6) for c in v] for v in loft.V.tolist()], "faces": quads[:5] + [quads[5][:3], [quads[5][0], quads[5][2], quads[5][3]]], "poles": [7, 10], "creases": [[5, 6, 1.0]]}  # the last quad split along its diagonal: two boundary vertices of valence 4
    receipt, report = send("brokkr_kitbash.shell", object_name="Plate", sheet=json.dumps(FREE), thickness=0.03)
    again = bpy.data.objects.get("Plate")
    after = (again.as_pointer(), again.data.as_pointer(), sorted(c.name for c in again.children), sorted(o.name for o in again.modifiers["Kit Difference"].collection.objects), [s.material.name for s in again.material_slots])
    bm = evaluated(again)
    check("a loft shell rebuilt in place as a free cage keeps its object, mesh datablock, cutter, Boolean and material slot; the report says rebuilt, 2 triangles and the cage's poles; the plate is still cut and closed",
          receipt["status"] == "accepted" and before == after and before[2:] == (["PlateLine"], ["PlateLine"], ["Khaki"]) and report["rebuilt"] is True and (report["triangles"], report["rings"], report["cageFaces"]) == (2, None, 7)
          and report["poles"] == {"4": 2} and report["children"] == ["PlateLine"] and sum(1 for e in bm.edges if not e.is_manifold) == 0 and len(bm.faces) > 2 * report["subdividedFaces"], [receipt["message"], report, before, after])
    bm.free()

    # --- the gate refuses before it writes -------------------------------------------------------------------------------
    section("free-cage-refusals")
    for label, name, sheet, expected in (
            ("an undeclared pole, on a shell", "Plate", {**FREE, "poles": [7]}, "sheet.poles lacks vertex 10 (valence 4, on the boundary)"),
            ("a declared vertex that is no pole, on a new name", "New", {**TENT, "poles": [1, 2, 0]}, "sheet.poles[2] names vertex 0 (valence 4), which is no pole"),
            ("rings with verts", "New", {**TENT, "rings": LOFT["rings"]}, "sheet states both rings and verts"),
            ("a face of five sides", "New", {**TENT, "faces": TENT["faces"][:4] + [[2, 1, 5, 6, 3]]}, "sheet.faces[4] must be 3 or 4 vertex indices, not 5"),
            ("two faces wound against each other", "Plate", {**FREE, "faces": FREE["faces"][:6] + [FREE["faces"][6][::-1]]}, "the two are wound against each other")):
        held = state()
        receipt, _ = send("brokkr_kitbash.shell", object_name=name, sheet=json.dumps(sheet))
        check(f"refused, scene unchanged: {label}", receipt["status"] != "accepted" and expected in str(receipt["message"]) and state() == held, [receipt["status"], receipt["message"]])
    check("no refusal made an object", "New" not in bpy.data.objects, None)

    # --- export-score-roundtrip -----------------------------------------------------------------------------------------
    section("export-score-roundtrip")
    saved = str(WORK / "scratch.blend")
    probe = bpy.data.objects.new("Probe Cage", bpy.data.meshes.new("Probe Cage"))  # a cage as a person leaves one: a mesh, a Mirror, creases on edges; made here, no one's file
    bpy.context.scene.collection.objects.link(probe)
    probe.data.from_pydata(HULL["verts"], [], HULL["faces"])
    probe.data.update(calc_edges=True)
    weights = probe.data.attributes.new("crease_edge", "FLOAT", "EDGE")
    for e in probe.data.edges:
        weights.data[e.index].value = 1.0 if tuple(sorted(e.vertices)) in ((0, 4), (2, 4)) else 0.0
    probe.modifiers.new("Mirror", "MIRROR")
    probe.modifiers.new("Subdivision", "SUBSURF")
    document = cage_export.export(probe, core)
    exported = document["sheet"]
    check("cage_export reads a mirrored, creased mesh as the free cage it is: the vertices as authored and the seam snapped when built, the creases by vertex pair, mirror set, rim 0, the poles computed, and core.sheet takes it",
          exported["verts"][1] == [0.004, 0.0, 0.3] and core.sheet(exported).V[1].tolist() == [0.0, 0.0, 0.3] and exported["faces"] == HULL["faces"] and exported["creases"] == [[0, 4, 1.0], [2, 4, 1.0]] and exported["mirror"] is True
          and exported["rim"] == 0.0 and exported["poles"] == [] and document["modifiers"] == [["MIRROR", "Mirror"], ["SUBSURF", "Subdivision"]]
          and np.array_equal(core.sheet(exported).faces, core.sheet(HULL).faces), document)
    bpy.data.objects.remove(probe)
    # an open plate as a person leaves one: a bulge, one creased ridge, an uncreased outline, Subdivision at Boundary Smooth All
    grid = [[i - 1.5, j - 1.5, 0.4 * math.cos(i - 1.5) * math.cos(j - 1.5)] for i in range(4) for j in range(4)]
    open_plate = bpy.data.objects.new("Open Plate", bpy.data.meshes.new("Open Plate"))
    bpy.context.scene.collection.objects.link(open_plate)
    open_plate.data.from_pydata(grid, [], [[4 * i + j, 4 * i + 4 + j, 4 * i + 5 + j, 4 * i + 1 + j] for i in range(3) for j in range(3)])
    open_plate.data.update(calc_edges=True)
    weights = open_plate.data.attributes.new("crease_edge", "FLOAT", "EDGE")
    for e in open_plate.data.edges:
        weights.data[e.index].value = 1.0 if all(v // 4 == 1 for v in e.vertices) else 0.0
    by_hand = open_plate.modifiers.new("Subdivision", "SUBSURF")
    by_hand.levels, by_hand.boundary_smooth = 3, "ALL"
    bm = evaluated(open_plate)
    VH = np.array([v.co[:] for v in bm.verts])
    TH = np.array([[f.verts[0].index, f.verts[k].index, f.verts[k + 1].index] for f in bm.faces for k in (1, 2)])
    bm.free()
    document = cage_export.export(open_plate, core)
    receipt, report = send("brokkr_kitbash.shell", object_name="Open Shell", sheet=json.dumps(document["sheet"]), levels=3, thickness=0.001)
    shell_obj = bpy.data.objects["Open Shell"]
    worst = {}
    for mode in ("ALL", "PRESERVE_CORNERS"):  # the second is B1
        kept, shell_obj.modifiers["Kit Subsurf"].boundary_smooth = shell_obj.modifiers["Kit Subsurf"].boundary_smooth, mode
        VS, TS, _, _ = cage_score.surface(shell_obj)
        worst[mode] = float(max(cage_score.nearest(VS, VH, TH).max(), cage_score.nearest(VH, VS, TS).max()) / np.ptp(VH, axis=0).max() * 100.0)
        shell_obj.modifiers["Kit Subsurf"].boundary_smooth = kept
    R["readings"].update({"openRoundTripPct": worst["ALL"], "openRoundTripPctB1": worst["PRESERVE_CORNERS"]})
    check(f"an open cage round-trips: shell builds cage_export's document of a plate with an uncreased outline as its Subdivision (Boundary Smooth All) draws it, under {OPEN}% of extent, and over it at Keep Corners",
          receipt["status"] == "accepted" and kept == "ALL" and report["closed"] is False and document["sheet"]["corners"] == [] and worst["ALL"] < OPEN < worst["PRESERVE_CORNERS"], [receipt["message"], worst])
    by_hand.boundary_smooth = "PRESERVE_CORNERS"
    try:
        cage_export.export(open_plate, core)
        said = None
    except core.KitError as error:
        said = str(error)
    check("cage_export refuses a Subdivision at Keep Corners, saying how to state the corners", said is not None and "Boundary Smooth Keep Corners" in said and "vertex crease of 1" in said, said)
    bpy.data.objects.remove(shell_obj)
    bpy.data.objects.remove(open_plate)

    # --- score-ranks ---------------------------------------------------------------------------------------------------
    section("score-ranks")
    tent_document = {**TENT, "rim": 1.0}
    held = state()
    same = cage_score.score(tent_document, tent_document, send)
    check("cage_score of a cage against itself: equal counts, distance 0, every silhouette IoU 1, no sharp feature missed or spurious, the cost its complexity alone, and its two shells removed again",
          same["agent"] == same["reference"] and same["agent"]["cageVerts"] == 7 and same["distance"]["hausdorffPct"] < SAME and set(same["silhouetteIoU"].values()) == {1.0}
          and (same["crease"]["missPct"], same["crease"]["spurPct"]) == (0.0, 0.0) and same["crease"]["agentSharp"] == same["crease"]["referenceSharp"] > 0
          and same["cost"]["complexity"] == round(7 * cage_score.C_REP + 8 * cage_score.C_SHARP, 4) and abs(same["cost"]["total"] - same["cost"]["complexity"]) < SAME and state() == held, same)
    lifted = cage_score.score({**tent_document, "verts": [[0.0, 0.0, 0.5 + 0.05 * 2.0]] + TENT["verts"][1:]}, tent_document, send)  # the apex lifted 5% of the 2 m extent
    R["readings"].update({"scoreSameHausdorffPct": same["distance"]["hausdorffPct"], "scoreLiftedHausdorffPct": lifted["distance"]["hausdorffPct"]})
    check("cage_score of the tent with its apex lifted 5% of the extent: Hausdorff distance above the bound, a silhouette under 1, the counts and the extent still the reference's",
          lifted["distance"]["hausdorffPct"] > SAME and min(lifted["silhouetteIoU"].values()) < 1.0 and lifted["agent"] == lifted["reference"] and abs(lifted["extent"] - same["extent"]) < 1e-9, lifted)

    # A box of 26 vertices and 24 quads, its lid's outline creased: the reference. Four agents against it.
    points = [(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if (x, y, z) != (0, 0, 0)]
    at = {point: k for k, point in enumerate(points)}
    quads = []
    for axis in range(3):
        for side in (-1, 1):
            for a in (-1, 0):
                for b in (-1, 0):
                    quad = []
                    for da, db in ((0, 0), (1, 0), (1, 1), (0, 1)):
                        point = [0, 0, 0]
                        point[axis], point[(axis + 1) % 3], point[(axis + 2) % 3] = side, a + da, b + db
                        quad.append(at[tuple(point)])
                    quads.append(quad if side > 0 else quad[::-1])
    cage_edges = sorted({tuple(sorted((q[k], q[k - 1]))) for q in quads for k in range(4)})
    BOX = {"verts": [[0.6 * x, 1.0 * y, 0.4 * z] for x, y, z in points], "faces": quads,
           "creases": [[a, b, 1.0] for a, b in cage_edges if points[a][2] == points[b][2] == 1 and (0, 0, 1) not in (points[a], points[b])]}
    BOX["poles"] = core.poles(BOX)
    shaken = (np.array(BOX["verts"]) + np.random.default_rng(7).normal(size=(26, 3)) * 0.005 * 2.0 / math.sqrt(3)).round(6).tolist()
    agents = {"Self": BOX, "Near": {**BOX, "verts": shaken},  # every vertex off by 0.5% of the 2 m extent
              "Moved": {**BOX, "verts": [[v[0], v[1] + 0.05 * 2.0, v[2]] if k == at[(1, 1, 1)] else v for k, v in enumerate(BOX["verts"])]},  # one vertex, 5% of the extent
              "Over": {**BOX, "creases": [[a, b, 1.0] for a, b in cage_edges]},  # every edge creased: the box as a polyhedron
              "Bare": {**BOX, "creases": []}}  # no crease: a smooth blob
    read = {label: cage_score.score(agent, BOX, send) for label, agent in agents.items()}
    cost = {label: reading["cost"]["total"] for label, reading in read.items()}
    R["readings"].update({f"cost{label}": value for label, value in cost.items()})
    R["readings"].update({"costMovedHausdorffPct": read["Moved"]["distance"]["hausdorffPct"], "costBareMissPct": read["Bare"]["crease"]["missPct"], "costOverSpurPct": read["Over"]["crease"]["spurPct"]})
    check("the cost ranks: the reference itself is cheapest, and a near copy (every vertex 0.5% off) beats a creaseless cage, each by 1.2 or more",
          len(BOX["creases"]) == 8 and cost["Self"] * 1.2 < cost["Near"] and cost["Near"] * 1.2 < cost["Bare"] and read["Bare"]["crease"]["missPct"] > read["Near"]["crease"]["missPct"], [cost, read["Bare"]["crease"]])
    check("one vertex moved 5% of the extent registers: its Hausdorff distance is over the bound and its cost 1.2 over the reference's own, though the median and the silhouettes barely see it",
          read["Moved"]["distance"]["hausdorffPct"] > SAME and cost["Self"] * 1.2 < cost["Moved"], read["Moved"])
    check("an over-creased cage costs more than the reference, by its spurious sharp features and its sharp edges' price",
          cost["Self"] * 1.2 < cost["Over"] and read["Over"]["crease"]["spurPct"] > 0.0 and read["Over"]["cost"]["complexity"] > read["Self"]["cost"]["complexity"], read["Over"])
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
