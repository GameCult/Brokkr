"""Read how close one free cage comes to another: an agent's cage against a reference, both in one frame.

  blender --background --factory-startup --python-exit-code 1 --python surfaces/blender/tools/cage_score.py -- <agent.json> <reference.json> <out.json>

Each input is a sheet (either form of brokkr_kitbash.shell's) or a cage_export.py document holding one. Both are
built by brokkr_kitbash.shell through the add-on's own agent turn, at three levels, and read with their Kit
Subsurf alone: the tool measures what the tool builds. <out.json> is an absolute path and the one file written;
no .blend is saved. It refuses to start unless BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and
BLENDER_USER_SCRIPTS are private (tools/private_dirs.py).

The result is a reading with no pass bar:

  agent, reference   each cage's counts as shell reports them: cageVerts, cageFaces, triangles, creases, corners, poles, closed
  extent             the reference surface's largest extent, metres: the unit of every percentage
  distance           between the two level-3 surfaces, each one's vertices to the nearest point of the other, pooled:
                     medianPct, p95Pct, maxPct
  silhouetteIoU      orthographic silhouettes seen along x, y and z, 512 px across the two surfaces' common box:
                     intersection over union
  creaseChamferPct   the creased cage edges (rim included, where its weight is over 0) as they lie on each level-3
                     surface, sampled every 1% of extent: the mean distance from each curve's samples to the
                     other's, averaged both ways; null when either cage has no crease
"""
import importlib.util
import json
import os
import sys
import types
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

SURFACE = Path(__file__).resolve().parents[1]
LEVELS, PIXELS, SPACING = 3, 512, 0.01
COUNTS = ("cageVerts", "cageFaces", "triangles", "creases", "corners", "poles", "closed")


def surface(obj):
    """(V, triangles, creased polylines) of a shell read with its Kit Subsurf alone. A creased cage edge is found on
    the subdivided mesh as Blender lays it out: the cage's vertices keep their indices, then each cage edge's 2^L - 1
    inner vertices follow in edge order; the chain is checked edge by edge against the mesh, not assumed."""
    hidden = [m for m in obj.modifiers if m.name != "Kit Subsurf" and m.show_viewport]
    for m in hidden:
        m.show_viewport = False
    try:
        bpy.context.view_layer.update()
        owner = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = owner.to_mesh()
        V = np.array([v.co[:] for v in mesh.vertices], dtype=np.float64)
        triangles = np.array([[p.vertices[0], p.vertices[k], p.vertices[k + 1]] for p in mesh.polygons for k in range(1, len(p.vertices) - 1)], dtype=np.int64)
        edges = {tuple(sorted(e.vertices)) for e in mesh.edges}
        owner.to_mesh_clear()
    finally:
        for m in hidden:
            m.show_viewport = True
        bpy.context.view_layer.update()
    cage, inner = obj.data, 2 ** obj.modifiers["Kit Subsurf"].levels - 1
    weights = cage.attributes["crease_edge"].data
    curves = []
    for e in cage.edges:
        if weights[e.index].value <= 0:
            continue
        between = [len(cage.vertices) + e.index * inner + k for k in range(inner)]
        for chain in ([e.vertices[0], *between, e.vertices[1]], [e.vertices[0], *between[::-1], e.vertices[1]]):
            if all(tuple(sorted(pair)) in edges for pair in zip(chain, chain[1:])):
                curves.append(V[chain])
                break
        else:
            raise SystemExit(f"cage_score: cage edge {tuple(e.vertices)} of {obj.name!r} is not where the subdivided mesh was expected to carry it; this Blender lays a Subdivision out otherwise")
    return V, triangles, curves


def nearest(points, V, triangles):
    tree = BVHTree.FromPolygons([Vector(v) for v in V], [tuple(int(i) for i in t) for t in triangles])
    return np.array([tree.find_nearest(Vector(p))[3] for p in points])


def silhouette(V, triangles, axis, low, scale):
    """A PIXELS-square mask of the triangles seen along `axis`, in the frame (low, scale) both surfaces share."""
    keep = [k for k in range(3) if k != axis]
    P = (V[:, keep] - low[keep]) * scale
    mask = np.zeros((PIXELS, PIXELS), dtype=bool)
    for a, b, c in P[triangles]:
        x0, y0 = np.floor(np.minimum(np.minimum(a, b), c)).astype(int).clip(0, PIXELS - 1)
        x1, y1 = np.ceil(np.maximum(np.maximum(a, b), c)).astype(int).clip(0, PIXELS - 1)
        area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(area) < 1e-12:
            continue
        X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        u = ((b[0] - X) * (c[1] - Y) - (b[1] - Y) * (c[0] - X)) / area
        v = ((c[0] - X) * (a[1] - Y) - (c[1] - Y) * (a[0] - X)) / area
        mask[y0:y1 + 1, x0:x1 + 1] |= (u >= 0) & (v >= 0) & (u + v <= 1)
    return mask


def sampled(curves, step):
    points = []
    for curve in curves:
        lengths = np.linalg.norm(np.diff(curve, axis=0), axis=1)
        along = np.concatenate([[0.0], np.cumsum(lengths)])
        at = np.linspace(0.0, along[-1], max(2, int(np.ceil(along[-1] / step)) + 1))
        points.append(np.stack([np.interp(at, along, curve[:, k]) for k in range(3)], axis=1))
    return np.concatenate(points) if points else np.zeros((0, 3))


def score(agent: dict, reference: dict, send) -> dict:
    """The reading of two sheets. send(action, **fields) -> (receipt, report) runs an intent; the two shells it
    builds (Cage Score Agent, Cage Score Reference) are removed again."""
    built, reports = {}, {}
    try:
        for role, sheet in (("agent", agent), ("reference", reference)):
            name = f"Cage Score {role.title()}"
            receipt, report = send("brokkr_kitbash.shell", object_name=name, sheet=json.dumps(sheet), levels=LEVELS, thickness=0.001)
            if receipt["status"] != "accepted":
                raise SystemExit(f"cage_score: the {role} cage was refused: {receipt['message']}")
            reports[role] = {key: report[key] for key in COUNTS}
            built[role] = surface(bpy.data.objects[name])
    finally:
        for role in ("agent", "reference"):
            obj = bpy.data.objects.get(f"Cage Score {role.title()}")
            if obj is not None:
                mesh = obj.data
                bpy.data.objects.remove(obj)
                bpy.data.meshes.remove(mesh)
    (VA, TA, CA), (VB, TB, CB) = built["agent"], built["reference"]
    extent = float(np.ptp(VB, axis=0).max())
    d = np.concatenate([nearest(VA, VB, TB), nearest(VB, VA, TA)]) / extent * 100.0
    both = np.concatenate([VA, VB])
    low = both.min(axis=0)
    scale = (PIXELS - 1) / float(np.ptp(both, axis=0).max())
    overlap = {}
    for axis, label in enumerate("xyz"):
        a, b = silhouette(VA, TA, axis, low, scale), silhouette(VB, TB, axis, low, scale)
        overlap[label] = round(float((a & b).sum() / max(1, (a | b).sum())), 4)
    chamfer = None
    if CA and CB:
        SA, SB = sampled(CA, SPACING * extent), sampled(CB, SPACING * extent)
        away = lambda P, Q: float(np.mean([np.linalg.norm(Q - p, axis=1).min() for p in P]))  # noqa: E731
        chamfer = round(0.5 * (away(SA, SB) + away(SB, SA)) / extent * 100.0, 4)
    return {"levels": LEVELS, "agent": reports["agent"], "reference": reports["reference"], "extent": round(extent, 6),
            "distance": {"medianPct": round(float(np.median(d)), 4), "p95Pct": round(float(np.percentile(d, 95)), 4), "maxPct": round(float(d.max()), 4)},
            "silhouetteIoU": overlap, "creaseChamferPct": chamfer}


def main() -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import private_dirs
    refused = private_dirs.refusal(os.environ, os.path.expanduser("~"), lambda kind: bpy.utils.user_resource(kind))
    if refused:
        raise SystemExit(f"cage_score: {refused}")
    arguments = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(arguments) != 3 or not Path(arguments[2]).is_absolute():
        raise SystemExit("usage: blender --background --factory-startup --python cage_score.py -- <agent.json> <reference.json> <absolute out.json>")
    sheets = []
    for path in arguments[:2]:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
        sheets.append(document["sheet"] if "sheet" in document else document)
    package = types.ModuleType("brokkr_bridge")
    package.__path__ = [str(SURFACE / "brokkr_bridge")]
    sys.modules["brokkr_bridge"] = package
    blender_target = importlib.import_module("brokkr_bridge.blender_target")
    import addon_utils
    sys.path.append(str(SURFACE))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for module in ("brokkr_mesh_polish", "brokkr_kitbash"):
        addon_utils.enable(module, default_set=True)
    target = blender_target.BrokkrBlenderTarget(bpy)
    target.configure_action_dirs("", str(Path(arguments[2]).parent))
    target.reload_host_actions()
    count = [0]

    def send(action, **fields):
        count[0] += 1
        receipt = target.run_intent(bpy.context, {"commandId": f"cage-score-{count[0]}", "requestedBy": "tools/cage_score", "action": action, **fields})
        return receipt, json.loads(receipt["hostResult"]) if receipt.get("hostResult") else None

    result = score(sheets[0], sheets[1], send)
    Path(arguments[2]).write_text(json.dumps(result, indent=1), encoding="utf-8")
    print("cage_score:", json.dumps(result), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
