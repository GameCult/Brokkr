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
  silhouette(...)             ring parameters moved, one at a time, to raise the overlap of the cage's projected
                              outline with traced outlines in one or more views (intersection over union,
                              rasterised), less a price on the rings' roughness() and on line_miss() of a traced
                              line against a run of the cage.
  along(line, segments, h)    the flow score from built geometry: how much of a traced line has a built edge
                              (mechlib.built_edges: creases and contours the camera sees, in the sheet's pixels)
                              running along it. {"on": share of the line with an edge within 1% of the figure's
                              height and 20 degrees of its direction, "off": mean distance to such an edge in % of
                              the height, capped at 5, "run": the longest unbroken share that is on}.

No part is fitted with these today: SERAPH's chest, pauldron and battery fits went with its rebuild (seraph_body.py is
built mass first). pair, on_plane, on_cage, through and silhouette are parked for the next shell fitted to a traced line."""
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
