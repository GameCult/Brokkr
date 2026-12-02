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
  on_cage(cam, frame, rings, line)   one traced line lifted onto a cage, with the facet's normal at each point.
  crease_run(points)          where a hard crease of a level-1 subdivision cage actually stands: the run of built
                              edges, which cuts the cage's corners. through(targets) is the cage column whose built
                              run passes through the targets.
  breast_rings / plate_rings / dome_rings   a breast, a centre plate layered over it whose edge is a lifted crease,
                              and a helmet whose centre panel's edge is one.
  silhouette(...)             ring parameters moved, one at a time, to raise the overlap of the cage's projected
                              outline with traced outlines in one or more views (intersection over union,
                              rasterised), less a price on the rings' roughness() and on line_miss() of a traced
                              line against a run of the cage.
  along(line, segments, h)    the flow score from built geometry: how much of a traced line has a built edge
                              (mechlib.built_edges: creases and contours the camera sees, in the sheet's pixels)
                              running along it. {"on": share of the line with an edge within 1% of the figure's
                              height and 20 degrees of its direction, "off": mean distance to such an edge in % of
                              the height, capped at 5, "run": the longest unbroken share that is on}.

  python fitshell.py <mech> chest pauldron battery   fits those parts of <mech>_parts from MECH_OUT/<mech>/
                                        <mech>_cameras.json and _frames.json (seraph.py under MECH_PREVIEW or
                                        MECH_SKELETON_ONLY writes both) and writes fits.json[<mech>] beside this
                                        file; the parts read their rings there.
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


def roughness(rings, datum=None):
    """How unfair a loft is along its length: the squared second difference of every column from ring to ring, over the
    squared first difference. 0 for rings that step evenly; a ring that juts out of line with its neighbours raises it.
    With `datum` (a column's index) each ring is first taken relative to its point of that column: a loft built on a
    given curve (a lifted crease) is then judged by how evenly it stands off that curve, not by the curve's own bend.
    The silhouette fit pays for it (`smooth`), so an outline traced by hand cannot buy a ragged flank."""
    R = np.asarray(rings, float)
    if len(R) < 3:
        return 0.0
    if datum is not None:
        R = R - R[:, datum:datum + 1]
    return float((np.diff(R, 2, axis=0) ** 2).sum() / max((np.diff(R, axis=0) ** 2).sum(), 1e-12))


def line_miss(cam, frame, line, points, height):
    """How far a traced line (sheet pixels) stands from a run of the frame's points as the camera draws it: the mean
    distance from the line's points to the run, as a share of the figure's height."""
    px = seen(cam, frame, resampled(points, 200))
    return float(np.mean([np.linalg.norm(px - q, axis=1).min() for q in resampled(line, 40)]) / height)


def silhouette(make, params, moves, views, smooth=0.0, lines=(), k=3.0, rounds=4, datum=None):
    """Coordinate descent on a list of parameter rows: make(params) gives rings; each `moves` entry (row, index,
    step, least, most) is tried a step up and a step down, and kept if the score rises; steps halve each round.
    `views` are (camera, frame, traced polygons, box, mirrored) or, with a sixth, (..., window): the score's first
    term is the mean, over the views, of the overlap of the cage's outline with the traced one (intersection over
    union, rasterised at `k` a pixel), counted inside the window polygon where one is given (a part its neighbours
    cover is traced only where it shows; the window is where the trace is the part's own edge).
    From it are taken `smooth` times the rings' roughness(datum) and, per entry of `lines` (camera, frame, traced line,
    pick, weight, figure height), weight times line_miss() of the line against pick(rings), a run of points of the
    cage that should carry it. Returns (params, overlaps before, overlaps after, roughness after)."""
    windows = [polygon_mask([view[5]], view[3], k) if len(view) > 5 else True for view in views]
    targets = [polygon_mask(view[2], view[3], k) & window for view, window in zip(views, windows)]

    def overlaps(rings):
        return [overlap(cage_mask(view[0], view[1], rings, view[3], k, view[4]) & window, target) for view, window, target in zip(views, windows, targets)]

    def score(q):
        rings = make(q)
        return (float(np.mean(overlaps(rings))) - smooth * roughness(rings, datum)
                - sum(weight * line_miss(cam, frame, line, pick(rings), height) for cam, frame, line, pick, weight, height in lines))
    params = [list(row) for row in params]
    first, best = overlaps(make(params)), score(params)
    for r in range(rounds):
        for row, index, step, least, most in moves:
            for way in (1, -1):
                trial = [list(q) for q in params]
                trial[row][index] = min(max(trial[row][index] + way * step / 2 ** r, least), most)
                s = score(trial)
                if s > best + 1e-4:
                    params, best = trial, s
                    break
    rings = make(params)
    return params, first, overlaps(rings), roughness(rings, datum)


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


# --- the fits of a biped: recipes in concepts.json "fit", results in fits.json ------------------------------------------

def chest_crease(spec, cam, frame, n=24, extend=0.2):
    lines = spec["flow"]["lines"]
    return pair(cam, frame, lines["chest_r"]["points"], lines["chest_l"]["points"], n, extend)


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


def rounded(rings, places=4):
    return [[[round(float(v), places) for v in p] for p in ring] for ring in rings]


def mask_of(spec, tag, which=None):
    """(polygons, box) of a traced mask (concepts.json masks.parts), in the cameras' pixels."""
    k = spec["skeleton"]["unit"] / spec["masks"]["unit"]
    part = spec["masks"]["parts"][tag]
    polygons = part["polygons"] if which is None else [part["polygons"][i] for i in which]
    return [[[x * k, y * k] for x, y in poly] for poly in polygons], [v * k for v in part["crop"]]


def flow_line(spec, tag):
    k = spec["skeleton"]["unit"] / spec["flow"]["unit"]
    return [[x * k, y * k] for x, y in spec["flow"]["lines"][tag]["points"]]


def breast_rings(column, flank, proud, lip=0.05, rear_out=0.06):
    """The breast under a centre plate whose edge is `column` ([[x, y, z]] per ring): half a mirrored shell, a ring
    [centre, under the plate's edge, corner, rear]. Its middle lies `proud` behind the plate's edge and runs `lip`
    past it, so the plate stands on it as a layer; `flank` gives per ring (corner half-width, the corner's set-back
    behind the plate's edge, the flank's depth behind the corner)."""
    rings = []
    for (x, y, z), (hw, back, depth) in zip(column, flank):
        inner = x + lip
        hw, back = max(hw, inner + 0.12), max(back, proud + 0.04)
        rings.append([[0.0, y - proud, z], [inner, y - proud, z], [hw, y - back, z], [hw + rear_out, y - back - max(depth, 0.1), z]])
    return rings


def plate_rings(column, proud, bulge, lip=0.05, tuck=0.08):
    """The centre plate, a shell of its own layered over the breast: half a mirrored shell, a ring [centre, shoulder,
    edge, foot]. The edge is `column` (the operator's line, as lifted); the face rises `bulge` from the edge to the
    centre, convex; the foot stands `proud` behind the edge and `lip` outboard, inside the breast, so the plate's side
    is a step up from the breast all the way along. A ring at either end turns the plate's end down into the breast."""
    C = np.asarray(column, float)
    rings = [[[0.0, y + bulge, z], [0.55 * x, y + 0.85 * bulge, z], [x, y, z], [x + lip, y - proud - 0.03, z]] for x, y, z in C]
    ends = []
    for k, other in ((0, 1), (len(C) - 1, len(C) - 2)):
        out = C[k] - C[other]
        out = out / np.linalg.norm(out) * tuck
        x, y, z = C[k] + out
        ends.append([[0.0, y - proud - 0.03, z], [0.55 * x, y - proud - 0.03, z], [x, y - proud - 0.03, z], [x + lip, y - proud - 0.05, z]])
    return [ends[0]] + rings + [ends[1]]


def dome_rings(column, sides, bulge=0.1, brow=(0.08, 0.02)):
    """A helmet whose centre panel is edged by `column` ([[x, y, z]], brow first, nape last): half a mirrored shell,
    a ring [centre, panel edge, cheek, rim]. `sides` gives per ring (how far the cheek stands outboard of the panel's
    edge, how far below it, how far the rim hangs below the cheek). The panel rises `bulge` at its middle. Before the
    first ring a brow ring stands `brow` (forward, down) of it: the lip that overhangs the visor."""
    rings = []
    for (x, y, z), (out, drop, hang) in zip(column, sides):
        rings.append([[0.0, y, z + bulge], [x, y, z], [x + out, y, z - drop], [x + out + 0.04, y, z - drop - hang]])
    first = [[p[0], p[1] + brow[0], p[2] - brow[1]] for p in rings[0]]
    return [first] + rings


def fit_chest(spec, cams, frames):
    """The breast, the centre plate over it and the helmet, from the operator's two chest lines (module doc; recipe
    concepts.json fit.chest). The lines are lifted once, as a mirrored pair. Where the hero view draws them below
    `plate_top` (v) they are the centre plate's two edges; above `brow` they are the edges of the helmet's centre
    panel, carried on over the crown by `close`. The breast's flanks and the helmet's cheeks are moved by the
    silhouette fit toward the traced masks, paying `smooth` for roughness."""
    cam, frame, recipe = cams["hero"], frames["Chest"], spec["fit"]["chest"]
    lifted, side = chest_crease(spec, cam, frame, 40, recipe["extend"])
    lifted = [p for p in lifted if p[2] <= recipe["crown"]]
    v = seen(cam, frame, lifted)[:, 1]
    low = [p for p, vi in zip(lifted, v) if vi >= recipe["plate_top"]][::-1]              # sternum first
    high = [p for p, vi in zip(lifted, v) if vi <= recipe["brow"]][::-1]                  # brow first
    n, m = recipe["stations"], recipe["dome_stations"]
    targets = resampled(low, n)
    column = through(targets)
    height = spec["skeleton"]["views"]["hero"]["ground"] - spec["skeleton"]["views"]["hero"]["top"]
    out = {"side": side, "stations": n, "crease": rounded([targets])[0], "camera": {k: cam[k] for k in ("lens", "azimuth", "elevation", "distance", "rms", "twist")}}
    # the breast: its flanks to the traced breast
    polygons, box = mask_of(spec, recipe["outline"], [0])
    make = lambda knots: breast_rings(column, knotted(knots, n), recipe["proud"])  # noqa: E731
    moves = [(i, c, step, least, most) for i in range(len(recipe["knots"])) for c, step, least, most in ((1, 0.3, 0.5, 1.9), (2, 0.2, 0.15, 0.9), (3, 0.3, 0.2, 1.6))]
    knots, before, after, rough = silhouette(make, recipe["knots"], moves, [(cam, frame, polygons, box, True)], smooth=recipe["smooth"], datum=1)
    out["breast"] = {"rings": rounded(make(knots)), "knots": knots, "outline_overlap": [round(before[0], 3), round(after[0], 3)], "roughness": round(rough, 4)}
    plate = plate_rings(column, recipe["proud"], recipe["bulge"])
    out["plate"] = {"rings": rounded(plate)}
    # the helmet: the lifted lines over the brow, closed over the crown; its cheeks to the traced head. It stands on a
    # neck ring: each turn of `head_yaw` (degrees about the vertical through `neck`, in the chest's frame) is tried,
    # the lines lifted afresh in the turned frame, and the turn whose helmet the traced head overlaps most is kept.
    polygons, box = mask_of(spec, recipe["outline"], [1])
    ks = spec["skeleton"]["unit"] / spec["masks"]["unit"]
    window = [[u * ks, w * ks] for u, w in recipe["dome_window"]]
    moves = [(i, c, step, least, most) for i in range(len(recipe["dome_knots"])) for c, step, least, most in ((1, 0.15, 0.04, 0.7), (2, 0.15, -0.05, 0.6), (3, 0.15, 0.02, 0.5))]
    best = None
    for yaw in recipe["head_yaw"]:
        c, sn = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        neck = np.array([[c, -sn, 0, sn * recipe["neck"]], [sn, c, 0, recipe["neck"] * (1 - c)], [0, 0, 1, 0], [0, 0, 0, 1.0]])
        head = np.asarray(frame, float) @ neck
        raised, _ = chest_crease(spec, cam, head, 40, recipe["extend"])
        raised = [p for p in raised if p[2] <= recipe["crown"]]
        vh = seen(cam, head, raised)[:, 1]
        high = [p for p, vi in zip(raised, vh) if vi <= recipe["brow"]][::-1]              # brow first
        if len(high) < 3 or high[0][1] > targets[-1][1]:   # a brow standing forward of the plate's top edge is no head on this chest: the lift has run away in depth, as it does where the turned frame faces the camera square-on
            print(f"  head turned {yaw:+.0f}: the lifted brow stands {high[0][1]:.2f} m forward, the plate's top {targets[-1][1]:.2f}: left out")
            continue
        top = resampled(high, m)
        for narrow, dy, dz in recipe["close"]:
            top = np.vstack([top, top[-1] * [narrow, 1, 1] + [0, dy, dz]])
        top[:, 2] = np.minimum(top[:, 2], recipe["crown"] - recipe["dome_bulge"])
        dome_column = np.vstack([through(top[:m]), top[m:]])
        make_dome = lambda knots, col=dome_column: dome_rings(col, knotted(knots, len(col)), recipe["dome_bulge"])  # noqa: E731
        knots, before, after, rough = silhouette(make_dome, recipe["dome_knots"], moves, [(cam, head, polygons, box, True, window)], smooth=recipe["smooth"], datum=1)
        print(f"  head turned {yaw:+.0f}: overlap {before[0]:.3f} to {after[0]:.3f}, roughness {rough:.3f}")
        if best is None or after[0] > best[0] + 0.01:
            best = (after[0], yaw, neck, head, dome_column, make_dome(knots), knots, before, rough)
    _, yaw, neck, head, dome_column, dome, knots, before, rough = best
    out["dome"] = {"rings": rounded(dome), "knots": knots, "outline_overlap": [round(before[0], 3), round(best[0], 3)], "roughness": round(rough, 4), "yaw": yaw, "seat": neck.tolist()}   # a turn, kept whole: rounded, it is no longer square
    F, inv = np.asarray(frame, float), np.linalg.inv(np.asarray(frame, float))
    rear = cams["rear"]                                 # the sensor box the rear view draws beside the cooling units, on a plane across the torso: square-on, so its place across and up is sure
    box = inv[:3, :3] @ camsolve.lift(rear, recipe["sensor"], F[:3, :3] @ np.array([0, recipe["sensor_y"], 0]) + F[:3, 3], F[:3, 1]) + inv[:3, 3]
    out["sensors"] = [round(abs(float(box[0])), 3), recipe["sensor_y"], round(float(box[2]), 3)]
    miss = {}
    for tag, half in (("chest_r", side), ("chest_l", -side)):                 # the built runs, predicted, against her line: pixels
        dense = [q for q in resampled(flow_line(spec, tag), 400) if q[1] >= recipe["plate_top"] or q[1] <= recipe["brow"]]
        px = np.vstack([seen(cam, frame, crease_run(column) * [half, 1, 1]), seen(cam, head, crease_run(dome_column[:m]) * [half, 1, 1])])
        miss[tag] = float(np.mean([np.linalg.norm(px - q, axis=1).min() for q in dense]))
    out["predicted_miss_px"] = {k: round(val, 2) for k, val in miss.items()}
    out["predicted_miss_h"] = {k: round(val / height, 4) for k, val in miss.items()}
    b, d = out["breast"], out["dome"]
    print(f"FIT chest: breast overlap {b['outline_overlap'][0]:.3f} to {b['outline_overlap'][1]:.3f}, roughness {b['roughness']:.4f}; helmet overlap {d['outline_overlap'][0]:.3f} to {d['outline_overlap'][1]:.3f}, roughness {d['roughness']:.4f}; "
          "her lines miss the built creases, as predicted, by " + ", ".join(f"{k} {val:.1f} px ({100 * val / height:.2f}% H)" for k, val in miss.items()))
    for name in ("breast", "plate", "dome"):
        print("  " + name)
        for ring in out[name]["rings"]:
            print("    " + " ".join("(%.2f %.2f %.2f)" % tuple(p) for p in ring))
    return out


def moved(rings, row):
    """Rings sized along their own axes and moved: row is [sx, sy, sz, dx, dy, dz]."""
    return (np.asarray(rings, float) * np.array(row[:3]) + np.array(row[3:6])).tolist()


def on_cage(cam, frame, rings, line, n=16):
    """A traced line (sheet pixels) lifted onto a cage of rings where the camera sees it: per point of the line, the
    nearest place its line of sight meets one of the cage's quads (as two triangles), with that facet's normal turned
    toward the camera: [[x, y, z, nx, ny, nz]] in the frame. A point whose sight line misses the cage is left out."""
    F = np.asarray(frame, float)
    inv = np.linalg.inv(F)
    R = np.asarray(rings, float)
    tris = [(R[i, j], R[i + a, j + b], R[i + 1, j + 1]) for i in range(R.shape[0] - 1) for j in range(R.shape[1] - 1) for a, b in ((1, 0), (0, 1))]
    out = []
    for q in resampled(line, n):
        o, d = camsolve.ray(cam, q)
        o, d = inv[:3, :3] @ o + inv[:3, 3], inv[:3, :3] @ d
        best = None
        for a, b, c in tris:
            e1, e2 = b - a, c - a
            h = np.cross(d, e2)
            det = e1 @ h
            if abs(det) < 1e-12:
                continue
            u = ((o - a) @ h) / det
            w = np.cross(o - a, e1)
            v, t = (d @ w) / det, (e2 @ w) / det
            if u >= 0 and v >= 0 and u + v <= 1 and t > 0 and (best is None or t < best[0]):
                normal = np.cross(e1, e2)
                normal = normal / np.linalg.norm(normal)
                best = (t, normal if normal @ d < 0 else -normal)
        if best:
            out.append([*(o + best[0] * d), *best[1]])
    return out


def fit_cap(spec, cams, frames, mech):
    """A pauldron's cap by reprojection (recipe concepts.json fit.pauldron). Its cage is fit.arch's, from the two traced
    outlines; that cage is then sized along its axes and moved in the pauldron's frame, where the build's shoulder
    stands, until the hero camera and the rear camera both draw it on the traced masks (`masks`: hero, rear) and the
    ring named by `ring` (a crease from the crown down the outer face) on the operator's line `line`, as far down the
    line as `line_to` (v): below that the line is the arm's. No ring of an arch runs the line's way closely, so the line
    is also lifted onto the fitted cage (on_cage) for the part to raise a lapped edge along."""
    import fit
    recipe = spec["fit"]["pauldron"]
    front, side, az, el = fit.load(mech, "pauldron.cap")
    rear, _, raz, rel = fit.load(mech, "pauldron.cap_rear")
    k = (rear.hi[0] - rear.lo[0]) / (front.hi[0] - front.lo[0])
    front = front.scaled(k)
    cols = [(kind, value * k) for kind, value in recipe["columns"]]
    rings0 = fit.arch(front, side, az, el, cols, recipe["stations"], plan=recipe["plan"], aft=(rear, raz, rel, [tuple(c) for c in recipe["aft"]]))
    frame = frames["PauldronL"]
    height = spec["skeleton"]["views"]["hero"]["ground"] - spec["skeleton"]["views"]["hero"]["top"]
    views = [(cams[view], frame, *mask_of(spec, tag), False) for view, tag in zip(("hero", "rear"), recipe["masks"])]
    line = [q for q in resampled(flow_line(spec, recipe["line"]), 60) if q[1] <= recipe["line_to"]]
    make = lambda rows: moved(rings0, rows[0])  # noqa: E731
    moves = [(0, c, step, least, most) for c, step, least, most in ((3, 0.3, -0.8, 0.8), (5, 0.3, -0.8, 0.8), (4, 0.3, -0.5, 0.5), (0, 0.15, 0.7, 1.5), (2, 0.15, 0.7, 1.5), (1, 0.15, 0.7, 1.4))]
    best = None
    for ring in recipe["ring"]:                      # which of the cap's fore rings carries her line: each is tried, the best kept
        pick = lambda rings, ring=ring: crease_run(rings[ring])  # noqa: E731
        rows, before, after, _ = silhouette(make, [recipe["start"]], moves, views, lines=[(cams["hero"], frame, line, pick, recipe["line_weight"], height)], rounds=5)
        miss = line_miss(cams["hero"], frame, line, pick(make(rows)), height)
        score = float(np.mean(after)) - recipe["line_weight"] * miss
        print(f"  ring {ring}: overlap hero {after[0]:.3f}, rear {after[1]:.3f}, her line off by {100 * miss:.2f}% H")
        if best is None or score > best[0]:
            best = (score, ring, rows, before, after, miss)
    _, ring, rows, before, after, miss = best
    rings = make(rows)
    rib = on_cage(cams["hero"], frame, rings, line)   # her line where it crosses the cap: the lapped plate's edge the part raises there
    for i in range(1, len(rib)):                      # past the cap's rim the sight line falls through to the far wall: the run ends there
        if np.linalg.norm(np.array(rib[i][:3]) - np.array(rib[i - 1][:3])) > 0.4:
            rib = rib[:i]
            break
    print(f"FIT pauldron: sizes {rows[0][0]:.2f} {rows[0][1]:.2f} {rows[0][2]:.2f}, moved {rows[0][3]:+.2f} {rows[0][4]:+.2f} {rows[0][5]:+.2f} m from the build's shoulder; overlap hero {before[0]:.3f} to {after[0]:.3f}, rear {before[1]:.3f} to {after[1]:.3f}; "
          f"ring {ring} misses her line by {100 * miss:.2f}% H; the line lifted onto the cap at {len(rib)} points")
    inv, F = np.linalg.inv(np.asarray(frame, float)), np.asarray(frame, float)
    ku = spec["skeleton"]["unit"] / spec["outlines"]["unit"]
    y_shield = float(np.asarray(rings)[:, :, 1].max()) + recipe["shield_before"]
    shield = [inv[:3, :3] @ camsolve.lift(cams["hero"], [u * ku, v * ku], F[:3, :3] @ np.array([0, y_shield, 0]) + F[:3, 3], F[:3, 1]) + inv[:3, 3] for u, v in recipe["shield_rows"]]   # the emblem plate's twelve traced points, on a plane just before the cap
    return {"rings": rounded(rings), "transform": [round(v, 3) for v in rows[0]], "overlap": {"hero": [round(before[0], 3), round(after[0], 3)], "rear": [round(before[1], 3), round(after[1], 3)]},
            "line_miss_h": round(miss, 4), "line_ring": ring, "line": rounded([rib])[0], "shield": rounded([shield])[0]}


def fit_hood(spec, cams, frames):
    """The missile battery by reprojection (recipe concepts.json fit.battery). The operator's line `line` is the
    hood's front edge: it is lifted through the hero camera onto the mouth's plane, which stands across the torso's
    fore-and-aft axis at the depth where the lifted edge reaches as far outboard as the rear view draws that shoulder
    (the rear outline's outermost point above `rear_above`, lifted onto the shoulders' plane through the rear camera).
    The tubes' centres, the door's corners and the floor's edge, marked on the hero view, are lifted onto the same
    plane. Returns the depth `y` and each as [[x, z]] in the torso's frame; the edge has `points` points: the hood's facets."""
    cam, frame, recipe = cams["hero"], np.asarray(frames["Chest"], float), spec["fit"]["battery"]
    inv = np.linalg.inv(frame)
    k = spec["skeleton"]["unit"] / spec["rear_outline"]["unit"]
    far = max((p for p in spec["rear_outline"]["points"] if p[1] * k < recipe["rear_above"]), key=lambda p: p[0])
    outer = float((inv[:3, :3] @ camsolve.lift(cams["rear"], [far[0] * k, far[1] * k], frame[:3, 3], frame[:3, 1]) + inv[:3, 3])[0])
    line = flow_line(spec, recipe["line"])
    best = None
    for y in np.arange(-0.5, 2.01, 0.02):
        edge = np.asarray(on_plane(cam, frame, line, [0, y, 0], [0, 1, 0], n=recipe["points"]))
        gap = abs(np.abs(edge[:, 0]).max() - outer)
        if best is None or gap < best[0]:
            best = (gap, float(y), edge)
    _, y, edge = best
    flat = lambda pixels: [[round(float(q[0]), 4), round(float(q[2]), 4)] for q in (inv[:3, :3] @ camsolve.lift(cam, px, frame[:3, :3] @ np.array([0, y, 0]) + frame[:3, 3], frame[:3, 1]) + inv[:3, 3] for px in pixels)]  # noqa: E731
    tubes = flat(recipe["tubes"])
    rim = flat([[recipe["tubes"][0][0], recipe["tubes"][0][1] + recipe["tube_r"]]])[0]   # a tube's radius read up the sheet: the mouth's plane is steep to the camera across, not up
    print(f"FIT battery: the rear view draws that shoulder {outer:.2f} m out; the mouth's plane stands {y:.2f} m before the shoulders' axis; the hood's edge runs x {edge[:, 0].min():.2f} to {edge[:, 0].max():.2f}, z {edge[:, 2].min():.2f} to {edge[:, 2].max():.2f} (the torso's frame)")
    return {"y": round(y, 3), "outer": round(outer, 3), "edge": [[round(float(p[0]), 4), round(float(p[2]), 4)] for p in edge], "tubes": tubes,
            "tube_r": round(abs(rim[1] - tubes[0][1]), 4), "door": flat(recipe["door"]), "floor": flat(recipe["floor"])}


if __name__ == "__main__":
    mech, what = sys.argv[1], sys.argv[2:]
    spec, cams, frames, world = load(mech)
    if "probe" in what:
        for deg in (-15, -10, -5, 0, 5, 10, 15, 20):
            crease, side = chest_crease(spec, cams["hero"], turned(frames["Chest"], deg, world["waist"][:2]), 8)
            print(f"torso turned {deg:+d} from the build's: " + "  ".join(f"({x:.2f} {y:.2f} {z:.2f})" for x, y, z in crease))
    path = HERE / "fits.json"
    doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    doc["_doc"] = "Written by fitshell.py: shells fitted by reprojection through the solved cameras. Do not edit by hand; change the recipe (concepts.json \"fit\") and run it again."
    fits = doc.setdefault(mech, {})
    if "chest" in what:
        fits["chest"] = fit_chest(spec, cams, frames)
    if "pauldron" in what:
        fits["pauldron"] = fit_cap(spec, cams, frames, mech)
    if "battery" in what:
        fits["battery"] = fit_hood(spec, cams, frames)
    path.write_text(json.dumps(doc, indent=1), encoding="utf-8")
