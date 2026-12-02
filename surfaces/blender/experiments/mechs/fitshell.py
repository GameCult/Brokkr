"""A shell fitted by reprojection through a solved camera (camsolve). Plain Python, numpy and Pillow; no Blender.

A line traced on a concept view is two numbers a point; a shell's crease is three. With the view's camera solved, the
third comes from what is known of the part:

  pair(cam, frame, a, b)      two traced lines that are one crease and its mirror image on a part symmetric about its
                              frame's x = 0 (the two edges of a chest's centre plate): the crease in the frame's
                              metres. A point of `a` and its mirror on `b` lie on a line through the vanishing point
                              of the frame's x axis; the pair is triangulated as one point seen by the camera and
                              by the camera's mirror image. Each lifted point projects back onto both lines exactly.
                              The lift is as sure as the frame's turn to the camera: seen nearly square-on the two
                              sight lines are nearly parallel, and a degree of turn moves the crease a long way in
                              depth. probe() prints the crease at a spread of turns so the caller can see that.
  on_plane(cam, frame, line, point, normal)   one traced line lifted onto a plane of the frame (an outer face).
  crease_run(points)          where a hard crease of a level-1 subdivision cage actually stands: the run of built
                              edges, which cuts the cage's corners. through(targets) is the cage column whose built
                              run passes through the targets.
  centre_plate(crease, flank) rings of a mirrored shell whose centre panel is edged by a crease: per crease point a
                              ring [centre, crease, step, corner, rear].
  silhouette(...)             ring parameters moved, one at a time, to raise the overlap of the cage's projected
                              outline with a traced outline (intersection over union, rasterised).
  along(line, segments, h)    the flow score from built geometry: how much of a traced line has a built edge
                              (mechlib.built_edges: creases and contours the camera sees, in the sheet's pixels)
                              running along it. {"on": share of the line with an edge within 1% of the figure's
                              height and 20 degrees of its direction, "off": mean distance to such an edge in % of
                              the height, capped at 5, "run": the longest unbroken share that is on}.

  python fitshell.py <mech> chest       fits the chest of <mech>_parts from MECH_OUT/<mech>/<mech>_cameras.json and
                                        _frames.json (seraph.py under MECH_SKELETON_ONLY writes both) and writes
                                        fits.json[<mech>]["chest"] beside this file; the part reads its rings there.
  python fitshell.py <mech> probe       prints the chest crease lifted at a spread of torso turns."""
import json
import math
import os
import sys
from pathlib import Path

import numpy as np

import camsolve

HERE = Path(__file__).resolve().parent
MIRROR = np.diag([-1.0, 1.0, 1.0, 1.0])


def matrix(cam):
    """The camera as a 3 x 4 projection: pixels = (P @ [x, y, z, 1])[:2] / its third."""
    R, C, f, c = np.asarray(cam["R"], float), np.asarray(cam["C"], float), cam["f"], cam["c"]
    K = np.array([[f, 0, -c[0]], [0, -f, -c[1]], [0, 0, -1.0]])
    return K @ np.c_[R, -R @ C]


def resampled(points, n):
    p = np.asarray(points, float)
    d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    t = np.linspace(0, d[-1], n)
    return np.stack([np.interp(t, d, p[:, k]) for k in range(p.shape[1])], 1)


def extended(points, by):
    """A polyline run on straight past both ends by `by` of its length."""
    p = np.asarray(points, float)
    length = np.hypot(*np.diff(p, axis=0).T).sum()
    head, tail = p[0] - p[1], p[-1] - p[-2]
    return np.vstack([p[0] + head / np.linalg.norm(head) * by * length, p, p[-1] + tail / np.linalg.norm(tail) * by * length])


def pair(cam, frame, a, b, n=24, extend=0.2):
    """The crease that lines `a` and `b` (sheet pixels) are the two mirror images of: [[x, y, z], ...] in the
    frame, x >= 0, in the order of `a`, and the side of the frame `a` is on (+1 or -1). `b` is run on past its ends
    by `extend` of its length to find mirrors for the ends of `a`; a point of `a` with no mirror is left out."""
    P = matrix(cam)
    F = np.asarray(frame, float)
    P1, P2 = P @ F, P @ F @ MIRROR
    vp = P1 @ np.array([1.0, 0, 0, 0])
    A, B = resampled(a, n), resampled(extended(b, extend), 600)
    out, side = [], 0
    for q in A:
        d = (vp[:2] - vp[2] * q)                       # toward the vanishing point, wherever it is (at infinity too)
        nrm = np.array([-d[1], d[0]]) / np.linalg.norm(d)
        s = (B - q) @ nrm
        k = np.nonzero(np.sign(s[:-1]) != np.sign(s[1:]))[0]
        if not len(k):
            continue
        k = k[0]
        m = B[k] + s[k] / (s[k] - s[k + 1]) * (B[k + 1] - B[k])
        M = np.array([q[0] * P1[2] - P1[0], q[1] * P1[2] - P1[1], m[0] * P2[2] - P2[0], m[1] * P2[2] - P2[1]])
        X = np.linalg.svd(M)[2][-1]
        X = X[:3] / X[3]
        side += np.sign(X[0])
        out.append([abs(X[0]), X[1], X[2]])
    return out, (1 if side >= 0 else -1)


def on_plane(cam, frame, line, point, normal, n=24):
    """A traced line (sheet pixels) lifted onto the plane of the frame through `point` with `normal`: [[x, y, z]]."""
    F = np.asarray(frame, float)
    inv = np.linalg.inv(F)
    p0, nw = F[:3, :3] @ np.asarray(point, float) + F[:3, 3], F[:3, :3] @ np.asarray(normal, float)
    return [list(inv[:3, :3] @ camsolve.lift(cam, q, p0, nw) + inv[:3, 3]) for q in resampled(line, n)]


def seen(cam, frame, points):
    """Sheet pixels of points of a frame."""
    F = np.asarray(frame, float)
    return camsolve.project(cam, np.asarray(points, float) @ F[:3, :3].T + F[:3, 3])


def crease_run(points):
    """The built edges of a hard crease whose cage column is `points`, after one level of subdivision: each inner
    cage point moves to (1, 6, 1) / 8 of itself and its neighbours, a new point stands at each middle, the ends
    stay. A polyline of 2n - 1 points."""
    p = np.asarray(points, float)
    v = p.copy()
    v[1:-1] = (p[:-2] + 6 * p[1:-1] + p[2:]) / 8
    out = np.empty((2 * len(p) - 1, p.shape[1]))
    out[0::2], out[1::2] = v, (p[:-1] + p[1:]) / 2
    return out


def through(targets, rounds=30):
    """The cage column whose built crease (crease_run) passes through `targets` at its own points."""
    t = np.asarray(targets, float)
    c = t.copy()
    for _ in range(rounds):
        c += t - crease_run(c)[0::2]
    return c


def centre_plate(crease, flank, proud=0.08, step=0.12, rear_out=0.06):
    """Rings for the half x >= 0 of a mirrored shell with a centre panel: `crease` is the panel's edge, [[x, y, z]]
    from the shell's first ring to its last; `flank` gives per ring (corner half-width, how far behind the crease
    the corner stands, how far behind the corner the rear edge stands). A ring is [centre, crease, step, corner, rear]: the panel is flat
    across, the step stands `proud` behind it and `step` outboard (the panel's edge is then a ridge the eye
    follows), the facet beside it runs out and back to the corner, the flank back to the rear edge, `rear_out`
    further out. A corner narrower than the step leaves a 0.1 m facet."""
    rings = []
    for (x, y, z), (hw, back, depth) in zip(crease, flank):
        sx = x + step
        hw, back = max(hw, sx + 0.1), max(back, proud + 0.02)
        rings.append([[0.0, y, z], [x, y, z], [sx, y - proud, z], [hw, y - back, z], [hw + rear_out, y - back - max(depth, 0.1), z]])
    return rings


def polygon_mask(polygons, box, k):
    from PIL import Image, ImageDraw
    img = Image.new("L", (int((box[2] - box[0]) * k), int((box[3] - box[1]) * k)), 0)
    d = ImageDraw.Draw(img)
    for poly in polygons:
        d.polygon([((x - box[0]) * k, (y - box[1]) * k) for x, y in poly], fill=255)
    return np.asarray(img) > 0


def cage_mask(cam, frame, rings, box, k, mirror=True):
    """The outline a cage of rings shows the camera: its quads, and their mirror images, filled."""
    R = np.asarray(rings, float)
    quads = []
    for half in ((1,) if not mirror else (1, -1)):
        p = seen(cam, frame, (R * [half, 1, 1]).reshape(-1, 3)).reshape(R.shape[0], R.shape[1], 2)
        quads += [[p[i, j], p[i, j + 1], p[i + 1, j + 1], p[i + 1, j]] for i in range(R.shape[0] - 1) for j in range(R.shape[1] - 1)]
    return polygon_mask(quads, box, k)


def overlap(a, b):
    return float((a & b).sum() / max((a | b).sum(), 1))


def knotted(knots, n):
    """Rows for n rings from a few knots [[t, a, b, ...]], t from 0 (the first ring) to 1 (the last): each value
    runs straight between knots, so a fit that moves a knot moves a stretch of rings together and the shell stays fair."""
    K = np.asarray(knots, float)
    t = np.linspace(0, 1, n)
    return [[float(np.interp(ti, K[:, 0], K[:, c])) for c in range(1, K.shape[1])] for ti in t]


def silhouette(make, params, moves, cam, frame, polygons, box, k=3.0, rounds=4):
    """Coordinate descent on a list of parameter rows: make(params) gives rings; each `moves` entry (row, index,
    step, least, most) is tried a step up and a step down, and kept if the cage's outline overlaps the traced
    `polygons` more; steps halve each round. Returns (params, overlap before, overlap after)."""
    target = polygon_mask(polygons, box, k)
    score = lambda q: overlap(cage_mask(cam, frame, make(q), box, k), target)  # noqa: E731
    params = [list(row) for row in params]
    first = best = score(params)
    for r in range(rounds):
        for row, index, step, least, most in moves:
            for way in (1, -1):
                trial = [list(q) for q in params]
                trial[row][index] = min(max(trial[row][index] + way * step / 2 ** r, least), most)
                s = score(trial)
                if s > best + 1e-4:
                    params, best = trial, s
                    break
    return params, first, best


def along(line, segments, height, near=0.01, turn=20.0, cap=0.05):
    """How much of a traced line (sheet pixels) the build's edges run along. `segments` are [u0, v0, u1, v1] in the
    same pixels (mechlib.built_edges), `height` the figure's height there. Per point of the line: the distance to
    the nearest edge within `turn` degrees of the line's direction. Returns {"on", "off", "run"} (module doc)."""
    p = resampled(line, 80)
    tan = np.gradient(p, axis=0)
    tan /= np.linalg.norm(tan, axis=1)[:, None]
    S = np.asarray(segments, float).reshape(-1, 4)
    if not len(S):
        return {"on": 0.0, "off": 100 * cap, "run": 0.0}
    a, d = S[:, :2], S[:, 2:] - S[:, :2]
    length = np.maximum(np.linalg.norm(d, axis=1), 1e-9)
    u = d / length[:, None]
    dist = np.empty(len(p))
    for i, (q, t) in enumerate(zip(p, tan)):
        ok = np.abs(u @ t) >= math.cos(math.radians(turn))
        if not ok.any():
            dist[i] = np.inf
            continue
        s = np.clip(((q - a[ok]) * u[ok]).sum(1), 0, length[ok])
        dist[i] = np.linalg.norm(a[ok] + s[:, None] * u[ok] - q, axis=1).min()
    on = dist <= near * height
    run = best = 0
    for flag in on:
        run = run + 1 if flag else 0
        best = max(best, run)
    return {"on": round(float(on.mean()), 3), "off": round(float(100 * np.minimum(dist / height, cap).mean()), 2), "run": round(best / len(on), 3)}


# --- the chest of a biped: its centre plate's two edges traced as flow lines "chest_r" and "chest_l" -------------------

def chest_crease(spec, cam, frame, n=24):
    lines = spec["flow"]["lines"]
    return pair(cam, frame, lines["chest_r"]["points"], lines["chest_l"]["points"], n)


def turned(frame, degrees, pivot):
    """A frame turned about the world's vertical through `pivot` (x, y)."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    T = np.eye(4)
    T[:2, :2] = [[c, -s], [s, c]]
    T[:2, 3] = np.array(pivot) - T[:2, :2] @ np.array(pivot)
    return T @ np.asarray(frame, float)


def load(mech):
    out = Path(os.environ["MECH_OUT"]) / mech
    spec = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))[mech]
    cams = json.loads((out / f"{mech}_cameras.json").read_text(encoding="utf-8"))
    frames = json.loads((out / f"{mech}_frames.json").read_text(encoding="utf-8"))
    world = json.loads((out / f"{mech}_skeleton.json").read_text(encoding="utf-8"))["world"]
    return spec, cams, frames, world


if __name__ == "__main__":
    mech, what = sys.argv[1], sys.argv[2]
    spec, cams, frames, world = load(mech)
    cam, frame = cams["hero"], frames["Chest"]
    if what == "probe":
        for deg in (-15, -10, -5, 0, 5, 10, 15, 20):
            crease, side = chest_crease(spec, cam, turned(frame, deg, world["waist"][:2]), 8)
            print(f"torso turned {deg:+d} from the build's: " + "  ".join(f"({x:.2f} {y:.2f} {z:.2f})" for x, y, z in crease))
    if what == "chest":
        recipe = spec["fit"]["chest"]
        lifted, side = pair(cam, frame, spec["flow"]["lines"]["chest_r"]["points"], spec["flow"]["lines"]["chest_l"]["points"], 32, recipe["extend"])
        lifted = [p for p in lifted if p[2] <= recipe["crown"]]
        n = recipe["stations"]
        targets = resampled(lifted[::-1], n)                                     # sternum first, as the shell's rings run
        column = through(targets)                                                # the built crease passes through the lifted stations
        for step in recipe["close"]:
            targets = np.vstack([targets, targets[n - 1] + np.array(step)])
        column = np.vstack([column, targets[n:]])
        box = [v * spec["skeleton"]["unit"] / spec["masks"]["unit"] for v in spec["masks"]["parts"][recipe["outline"]]["crop"]]
        polygons = spec["masks"]["parts"][recipe["outline"]]["polygons"]
        make = lambda knots: centre_plate(column, knotted(knots, len(column)), proud=recipe.get("proud", 0.08))  # noqa: E731
        moves = [(i, c, step, least, most) for i in range(len(recipe["knots"])) for c, step, least, most in ((1, 0.3, 0.5, 1.9), (3, 0.3, 0.2, 1.6))]   # the corner's width and the flank's depth move; its set-back barely shows in the outline and stays the recipe's
        knots, before, after = silhouette(make, recipe["knots"], moves, cam, frame, polygons, box) if recipe.get("fit_outline", True) else (recipe["knots"], None, None)
        if before is None:
            target = polygon_mask(polygons, box, 3.0)
            before = after = overlap(cage_mask(cam, frame, make(knots), box, 3.0), target)
        rings = make(knots)
        run = crease_run(column)
        lines = spec["flow"]["lines"]
        miss = {}
        for tag, half in (("chest_r", side), ("chest_l", -side)):                 # the built run, predicted, against her line: pixels
            dense = resampled(extended(lines[tag]["points"], 0.01), 400)
            px = seen(cam, frame, run[: 2 * n - 1] * [half, 1, 1])
            miss[tag] = float(np.mean([np.linalg.norm(px - q, axis=1).min() for q in dense]))
        height = spec["skeleton"]["views"]["hero"]["ground"] - spec["skeleton"]["views"]["hero"]["top"]
        out = {"rings": [[[round(float(v), 4) for v in p] for p in ring] for ring in rings], "side": side, "stations": n,
               "crease": [[round(float(v), 4) for v in p] for p in targets], "knots": knots, "outline_overlap": [round(before, 3), round(after, 3)],
               "predicted_miss_px": {k: round(v, 2) for k, v in miss.items()}, "predicted_miss_h": {k: round(v / height, 4) for k, v in miss.items()},
               "camera": {k: cam[k] for k in ("lens", "azimuth", "elevation", "distance", "rms", "twist")}}
        path = HERE / "fits.json"
        doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"_doc": "Written by fitshell.py: shells fitted by reprojection through the solved cameras. Do not edit by hand; change the recipe (concepts.json \"fit\") and run it again."}
        doc.setdefault(mech, {})["chest"] = out
        path.write_text(json.dumps(doc, indent=1), encoding="utf-8")
        print(f"FIT {mech} chest: {len(rings)} rings; outline overlap {before:.3f} to {after:.3f}; her lines miss the built crease, as predicted, by " + ", ".join(f"{k} {v:.1f} px ({100 * v / height:.2f}% H)" for k, v in miss.items()))
        for ring in rings:
            print("   ", " ".join("(%.2f %.2f %.2f)" % tuple(p) for p in ring[1:]))
