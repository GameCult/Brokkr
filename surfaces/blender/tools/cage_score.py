"""Read how close one free cage comes to another, and what it spends to get there: an agent's cage against a
reference, both in one frame.

  blender --background --factory-startup --python-exit-code 1 --python surfaces/blender/tools/cage_score.py -- <agent.json> <reference.json> <out.json>

Each input is a sheet (either form of brokkr_kitbash.shell's) or a cage_export.py document holding one. Both are
built by brokkr_kitbash.shell through the add-on's own agent turn, at three levels, and read with their Kit
Subsurf alone: the tool measures what the tool builds. <out.json> is an absolute path and the one file written;
no .blend is saved. It refuses to start unless BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and
BLENDER_USER_SCRIPTS are private (tools/private_dirs.py).

The result is a reading with no pass bar. Every percentage is of the reference surface's largest extent.

  agent, reference   each cage's counts as shell reports them: cageVerts, cageFaces, triangles, creases, corners, poles, closed
  extent             the reference surface's largest extent, metres
  distance           between the two level-3 surfaces, whose vertices lie on the limit surface. Each one's vertices
                     to the nearest point of the other: agentToReference and referenceToAgent {meanPct, maxPct},
                     the mean weighted by each vertex's share of its surface's area. meanPct is the mean of the two
                     means, hausdorffPct the larger of the two maxima (one moved vertex shows here), medianPct and
                     p95Pct the pooled centiles.
  silhouetteIoU      orthographic silhouettes seen along x, y and z, 512 px across the two surfaces' common box:
                     intersection over union
  crease             where each surface is sharp, read off the surface and not off the cage's crease weights: the
                     level-3 edges between two faces that turn SHARP degrees or more, sampled every 1% of extent.
                     missPct is the mean distance from the reference's sharp samples to the agent's (a feature the
                     agent lacks), spurPct the reverse (a feature the reference lacks). A side with sharp samples
                     against one with none reads 100; two with none read 0. agentSharp and referenceSharp count the
                     sharp edges.
  cost               the headline, lower is better, after the energy of Hoppe et al., "Piecewise Smooth Surface
                     Reconstruction" (SIGGRAPH 1994), E = E_dist + c_rep * vertices + c_sharp * sharp edges: fit is
                     distance.meanPct + distance.hausdorffPct + the mean of crease.missPct and crease.spurPct;
                     complexity is C_REP per cage vertex and C_SHARP per creased cage edge of the agent, a sharp
                     edge a fifth of a vertex as in that paper; total is their sum. C_REP is the fit, in per cent
                     of extent, that one more cage vertex must buy.
"""
import importlib.util
import json
import math
import os
import sys
import types
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

SURFACE = Path(__file__).resolve().parents[1]
LEVELS, PIXELS, SPACING = 3, 512, 0.01
SHARP = 30.0  # degrees between two level-3 faces at which their edge is a sharp feature
C_REP, C_SHARP = 0.01, 0.002  # per cent of extent: the price of a cage vertex, and of a creased cage edge
COUNTS = ("cageVerts", "cageFaces", "triangles", "creases", "corners", "poles", "closed")


def surface(obj):
    """(V, triangles, area, sharp) of a shell read with its Kit Subsurf alone: area (len(V),) is each vertex's share
    of the surface, sharp the (S, 2, 3) end points of the edges between two faces that turn SHARP degrees or more."""
    hidden = [m for m in obj.modifiers if m.name != "Kit Subsurf" and m.show_viewport]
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
    V = np.array([v.co[:] for v in bm.verts], dtype=np.float64)
    triangles = np.array([[f.verts[0].index, f.verts[k].index, f.verts[k + 1].index] for f in bm.faces for k in range(1, len(f.verts) - 1)], dtype=np.int64)
    area = np.zeros(len(V))
    for f in bm.faces:
        for v in f.verts:
            area[v.index] += f.calc_area() / len(f.verts)
    sharp = np.array([[e.verts[0].co[:], e.verts[1].co[:]] for e in bm.edges if len(e.link_faces) == 2 and math.degrees(e.calc_face_angle()) >= SHARP], dtype=np.float64).reshape(-1, 2, 3)
    bm.free()
    return V, triangles, area, sharp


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


def sampled(segments, step):
    """Points along each segment, its ends included, no further apart than step."""
    points = [a + (b - a) * np.linspace(0.0, 1.0, max(2, int(np.ceil(np.linalg.norm(b - a) / step)) + 1))[:, None] for a, b in segments]
    return np.concatenate(points) if points else np.zeros((0, 3))


def apart(P, Q, extent):
    """The mean distance from P's points to the nearest of Q's, per cent of extent: 0 for no P, 100 for a P against no Q."""
    if not len(P) or not len(Q):
        return 100.0 if len(P) else 0.0
    tree = KDTree(len(Q))
    for k, q in enumerate(Q):
        tree.insert(q, k)
    tree.balance()
    return float(np.mean([tree.find(p)[2] for p in P])) / extent * 100.0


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
    (VA, TA, WA, SA), (VB, TB, WB, SB) = built["agent"], built["reference"]
    extent = float(np.ptp(VB, axis=0).max())
    to_reference, to_agent = nearest(VA, VB, TB) / extent * 100.0, nearest(VB, VA, TA) / extent * 100.0
    pooled = np.concatenate([to_reference, to_agent])
    means = float(np.average(to_reference, weights=WA)), float(np.average(to_agent, weights=WB))
    mean, hausdorff = 0.5 * (means[0] + means[1]), float(pooled.max())
    both = np.concatenate([VA, VB])
    low = both.min(axis=0)
    scale = (PIXELS - 1) / float(np.ptp(both, axis=0).max())
    overlap = {}
    for axis, label in enumerate("xyz"):
        a, b = silhouette(VA, TA, axis, low, scale), silhouette(VB, TB, axis, low, scale)
        overlap[label] = round(float((a & b).sum() / max(1, (a | b).sum())), 4)
    PA, PB = sampled(SA, SPACING * extent), sampled(SB, SPACING * extent)
    miss, spur = apart(PB, PA, extent), apart(PA, PB, extent)
    fit = mean + hausdorff + 0.5 * (miss + spur)
    complexity = C_REP * reports["agent"]["cageVerts"] + C_SHARP * reports["agent"]["creases"]
    return {"levels": LEVELS, "agent": reports["agent"], "reference": reports["reference"], "extent": round(extent, 6),
            "distance": {"meanPct": round(mean, 4), "hausdorffPct": round(hausdorff, 4), "medianPct": round(float(np.median(pooled)), 4), "p95Pct": round(float(np.percentile(pooled, 95)), 4),
                         "agentToReference": {"meanPct": round(means[0], 4), "maxPct": round(float(to_reference.max()), 4)},
                         "referenceToAgent": {"meanPct": round(means[1], 4), "maxPct": round(float(to_agent.max()), 4)}},
            "silhouetteIoU": overlap,
            "crease": {"sharpDegrees": SHARP, "missPct": round(miss, 4), "spurPct": round(spur, 4), "agentSharp": len(SA), "referenceSharp": len(SB)},
            "cost": {"fit": round(fit, 4), "complexity": round(complexity, 4), "total": round(fit + complexity, 4), "cRep": C_REP, "cSharp": C_SHARP}}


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
