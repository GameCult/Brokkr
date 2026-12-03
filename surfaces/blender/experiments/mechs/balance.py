"""Static balance of a build as it stands: the centre of mass at uniform density against the support polygon under
the feet. Runs inside Blender. RAPTOR's second pass is its first user (ruling concept-divergence-may-be-deliberate:
balance is checked); any walker can call it.

  solids(objects)            [(name, volume m3, centroid)] per mesh object, evaluated, in the world. A closed
                             (manifold) mesh is measured exactly, by signed tetrahedra after its normals are made
                             consistent; an open one by its convex hull, which overstates it: `hulled` says which.
  support(objects, band)     the convex polygon (x, y) round every vertex within `band` of the lowest: the ground
                             contact of the objects named (the feet)
  report(objects, feet)      {"volume_m3", "com", "support", "margin_m", "fore_m", "aft_m", "side_m", "sole",
                             "sole_fore_m", "sole_aft_m", "groups", "hulled_share"}: margin is the centre of
                             mass's distance inside the polygon's nearest edge (negative: outside, it falls); fore
                             and aft are its room along y. `support` is the hard contact (within 3 cm of the lowest
                             point); `sole` everything within 6 cm, what bears once the toes settle.

What it does not know: density (armour, glass, actuators and voids all weigh the same here), and solids that
overlap are counted twice. It is a first cut: it tells a design that stands from one that plainly does not."""
import bmesh
import bpy
import numpy as np


def _measure(bm):
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    vol, mom = 0.0, np.zeros(3)
    for f in bm.faces:
        a, b, c = (np.array(v.co) for v in f.verts)
        v = float(np.dot(a, np.cross(b, c))) / 6.0
        vol += v
        mom += v * (a + b + c) / 4.0
    return (abs(vol), mom / vol) if abs(vol) > 1e-9 else (0.0, np.zeros(3))


def solids(objects):
    deps = bpy.context.evaluated_depsgraph_get()
    out = []
    for o in objects:
        bm = bmesh.new()
        bm.from_object(o, deps)
        bm.transform(o.matrix_world)
        if not bm.faces:
            bm.free()
            continue
        hulled = not all(e.is_manifold for e in bm.edges)
        if hulled:
            pts = [v.co.copy() for v in bm.verts]
            bm.free()
            bm = bmesh.new()
            for p in pts:
                bm.verts.new(p)
            try:
                bmesh.ops.convex_hull(bm, input=bm.verts[:])
            except RuntimeError:
                bm.free()
                continue
        vol, c = _measure(bm)
        bm.free()
        if vol > 0:
            out.append({"name": o.name, "volume": vol, "centroid": [float(v) for v in c], "hulled": hulled})
    return out


def _hull2(points):
    p = sorted(set((round(float(x), 4), round(float(y), 4)) for x, y in points))
    cross = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])      # noqa: E731
    lo, hi = [], []
    for q in p:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], q) <= 0:
            lo.pop()
        lo.append(q)
    for q in reversed(p):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], q) <= 0:
            hi.pop()
        hi.append(q)
    return lo[:-1] + hi[:-1]                       # counter-clockwise


def support(objects, band=0.03):
    deps = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in objects:
        e = o.evaluated_get(deps)
        w = np.array(o.matrix_world)
        v = np.array([tuple(x.co) for x in e.data.vertices])
        if len(v):
            pts.append(v @ w[:3, :3].T + w[:3, 3])
    pts = np.vstack(pts)
    low = pts[pts[:, 2] < pts[:, 2].min() + band]
    return _hull2(low[:, :2])


def report(objects, feet, group=lambda name: name.split(".")[0].rstrip("LR0123456789")):
    parts = solids(objects)
    vol = sum(p["volume"] for p in parts)
    com = sum(p["volume"] * np.array(p["centroid"]) for p in parts) / vol
    poly = np.array(support(feet))
    a, b = poly, np.roll(poly, -1, 0)
    e = b - a
    inside = (e[:, 0] * (com[1] - a[:, 1]) - e[:, 1] * (com[0] - a[:, 0])) / np.linalg.norm(e, axis=1)       # left of each edge of a counter-clockwise polygon
    groups = {}
    for p in parts:
        g = groups.setdefault(group(p["name"]), [0.0, np.zeros(3)])
        g[0] += p["volume"]
        g[1] += p["volume"] * np.array(p["centroid"])
    rows = sorted(({"group": k, "volume": round(v, 3), "share": round(v / vol, 3), "y": round(float(m[1] / v), 2), "z": round(float(m[2] / v), 2)} for k, (v, m) in groups.items()), key=lambda r: -r["volume"])
    sole = np.array(support(feet, 0.06))
    return {"sole": sole.round(3).tolist(), "sole_fore_m": round(float(sole[:, 1].max() - com[1]), 3), "sole_aft_m": round(float(com[1] - sole[:, 1].min()), 3), "volume_m3": round(vol, 2), "com": [round(float(v), 3) for v in com], "support": poly.round(3).tolist(), "margin_m": round(float(inside.min()), 3),
            "fore_m": round(float(poly[:, 1].max() - com[1]), 3), "aft_m": round(float(com[1] - poly[:, 1].min()), 3), "side_m": round(float(poly[:, 0].max() - abs(com[0])), 3),
            "hulled_share": round(sum(p["volume"] for p in parts if p["hulled"]) / vol, 3), "groups": rows[:16]}
