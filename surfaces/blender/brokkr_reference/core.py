"""The camera of a reference view, solved from marked points. numpy and the standard library; no Blender.

A reference image (a concept sheet, a render, a photograph) draws a view through some camera nobody wrote down.
Given points whose place in the world is known (a build's joints, sockets or vertices) and the pixel where the
image draws each, solve() finds the pinhole camera that draws them there: where it stands, how it is turned and
its focal length, all at once (PnP with the focal length unknown), by Levenberg-Marquardt from a grid of starts
round the points. docs/reference.md says what the answer is worth; in short, six or more points not all in one
plane decide the camera, and a long or square-on view decides everything but how far off it stands: distance and
focal length trade against each other (a dolly zoom), and "lens_band" says how far.

  world   x right, y forward, z up, metres
  pixels  the image's, in whatever unit the points were marked in; v down
  camera  looks down its own -z, y up (Blender's); "R" turns world to camera; "f" is in pixels; "c" is the
          principal point, at the middle of the view's box unless the model solves it (MODELS)
  misses  are weighed by a pseudo-Huber loss (SOFT pixels): a build poses some points elsewhere than the image
          draws them, and those should not turn the camera
  lens    millimetres on a SENSOR mm sensor across the box's width, held inside LENS_MM

  solve(world, pixels, box, model="auto")      the camera record, a dict that goes to JSON
  project(cam, points)                         pixels of world points
  ray(cam, pixel)                              (origin, unit direction) of a pixel's line of sight, in the world
  lift(cam, pixel, plane_point, plane_normal)  where that line of sight meets a plane: a traced 2D point made 3D
  blender(cam, width)                          what a Blender camera takes to be this one, the frame being the box
  camera_of(params, box)                       the record of a Blender camera: blender() read back
  in_frame(cam, pixels, width)                 image pixels as pixels of the frame blender() renders
  points, numbers, polyline, polylines         the actions' string fields

A traced line is pixels; a part's points are given in its frame, a 4 x 4 frame-to-world matrix.

  seen(cam, frame, points)                     pixels of points of a frame
  crease_run(points)                           where Blender builds the hard crease of a cage column at one level
  along(line, segments, height)                the flow score: how much of a traced line has a seen edge along it

A shell's cage (brokkr_kitbash's sheet) is fitted to traces of its hard runs: the cage points of the traced runs
are moved until the runs, as Blender builds them and the cameras draw them, lie on the traces. The fit is returned
only where the built runs explain every trace; docs/reference.md, "fit_shell", says what the answer is worth.

  fit_runs(views, cage, runs, movable, mirror_of, share, diag, tol)   the moved cage and the report
  fit_sheet(document, cage, frame, traces, cams, share, tol)          the same for a sheet's named runs: the fitted sheet
"""
from __future__ import annotations

import copy
import json
import math

import numpy as np

SOFT = 10.0  # pixels: about the error of a point marked by hand; a point the build poses elsewhere misses by several times that
SENSOR = 36.0  # mm, fitted to the box's width
LENS_MM = (4.0, 4000.0)  # the focal length never leaves this: past 4000 mm a view is orthographic to any marking, and an unbounded solve runs off (docs/reference.md)
BAND = 1.1  # lens_band: the lenses whose refitted rms is within this multiple of the best
STEP = 0.1  # the band is walked in steps of this in log f
FINE = 1.0  # pixels: no mark is placed truer than this, so the band is never judged against a smaller error (exact marks fit every lens of a flat view to 1e-6 px and would call one of them best)
PLANAR = 0.12  # marks thinner than this share of their spread (their planarity) are near a plane: a band of theirs that is open at one end of LENS_MM is reported open at both. The geometric mean of 0.041, a panel with relief whose band does open at one end, and 0.36, marks with depth: separation 2.9 each side (tests/test_reference.py)
DECIDED = 1.57  # a lens is determined when its band is inside LENS_MM and spans no more than this factor. A band's span is a whole number of STEPs: this is the geometric mean of four steps (1.49, the widest that marks with depth 3 px off read) and five (1.65). An exception to lodur:ruling:deterministic-bound-margin: the two readings are one STEP apart, 1.105, and readings quantised in STEPs have no pair 1.2 apart with nothing between; a host that moves a band by a step fails the span assertion in tests/test_reference.py
MODELS = {"upright": (), "rolled": ("roll",), "free": ("roll", "centre"), "square": ("square",)}  # what a model solves beyond place, yaw, pitch and focal length; "square" holds the yaw at a quarter turn instead
QUARTER = math.pi / 2


class ReferenceFitError(ValueError):
    """solve() or a field parser cannot take what it was given; the message names which."""


def _rotation(yaw, pitch, roll):
    """World to camera for a camera whose line of sight is turned `yaw` about the world's z from looking along +y,
    pitched up by `pitch`, and rolled about its line of sight."""
    cy, sy, cp, sp, cr, sr = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch), math.cos(roll), math.sin(roll)
    look = np.array([-sy * cp, cy * cp, sp])
    right = np.array([cy, sy, 0.0])
    up = np.array([sy * sp, -cy * sp, cp])  # right x look
    r, u = cr * right + sr * up, -sr * right + cr * up
    return np.stack([r, u, -look])


def project(cam, points):
    """Pixels (n, 2) of world points (n, 3). A point behind the camera comes back far off the frame."""
    q = (np.asarray(points, float) - np.asarray(cam["C"], float)) @ np.asarray(cam["R"], float).T
    z = np.where(q[:, 2] < -1e-6, -q[:, 2], 1e-6)
    return np.stack([cam["c"][0] + cam["f"] * q[:, 0] / z, cam["c"][1] - cam["f"] * q[:, 1] / z], 1)


def ray(cam, pixel):
    d = np.array([(pixel[0] - cam["c"][0]) / cam["f"], -(pixel[1] - cam["c"][1]) / cam["f"], -1.0]) @ np.asarray(cam["R"], float)
    return np.asarray(cam["C"], float), d / np.linalg.norm(d)


def lift(cam, pixel, plane_point, plane_normal):
    o, d = ray(cam, pixel)
    n = np.asarray(plane_normal, float)
    return o + d * (((np.asarray(plane_point, float) - o) @ n) / (d @ n))


def lm(residual, p, low=None, high=None, rounds=80):
    """Levenberg-Marquardt on a residual function, its Jacobian by differences. `low` and `high` (per parameter,
    infinite where free) are bounds: a step is clipped to them, a difference that would cross one is taken the
    other way, and a parameter held against one is left out of the step. Returns (p, residual)."""
    p = np.array(p, float)
    low = np.full(len(p), -np.inf) if low is None else np.asarray(low, float)
    high = np.full(len(p), np.inf) if high is None else np.asarray(high, float)
    p = np.clip(p, low, high)
    r = residual(p)
    lam = 1e-3
    for _ in range(rounds):
        J = np.empty((len(r), len(p)))
        for k in range(len(p)):
            h = 1e-6 * max(1.0, abs(p[k]))
            if p[k] + h > high[k]:
                h = -h
            q = p.copy()
            q[k] += h
            J[:, k] = (residual(q) - r) / h
        J[:, ((p <= low) & (J.T @ r > 0)) | ((p >= high) & (J.T @ r < 0))] = 0.0  # a parameter at its bound and pulled past it sits this round out, so the others take their own step
        A, g = J.T @ J, J.T @ r
        for _ in range(12):
            try:
                step = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-12), -g)
            except np.linalg.LinAlgError:
                lam *= 10
                continue
            q = np.clip(p + step, low, high)
            r2 = residual(q)
            if r2 @ r2 < r @ r:
                gain = (r @ r - r2 @ r2) / max(r @ r, 1e-30)
                p, r, lam = q, r2, lam / 3
                break
            lam *= 4
        else:
            break
        if gain < 1e-12:
            break
    return p, r


def _turned(W, turned, angle, pivot):
    """W with its `turned` rows turned by `angle` about the vertical through `pivot`."""
    X = W.copy()
    if turned.any():
        c, s = math.cos(angle), math.sin(angle)
        d = W[turned, :2] - np.asarray(pivot, float)
        X[turned, 0], X[turned, 1] = pivot[0] + c * d[:, 0] - s * d[:, 1], pivot[1] + s * d[:, 0] + c * d[:, 1]
    return X


def _fit(W, P, c0, model, logf, f_fixed=None, near=None, turned=None, pivot=(0.0, 0.0), frame=None):
    """The best camera of a model over a grid of starts, or from the one start `near` (the parameter vector of a
    solve of nearly the same points): (rms pixels, parameter vector, camera, the points as solved, the turn).
    `logf` is (low, high), the bounds of log f. `turned` marks the points that turn together about the vertical
    through `pivot` (x, y) by one more unknown angle. The vector is place (3), yaw, pitch, then roll, log f, centre
    (2) and the turn, each only when solved. Place is the camera's offset from the points' middle divided by f over
    the marks' extent in pixels, so that log f alone is a dolly zoom: the camera backs off as the lens grows and
    the picture keeps its size. A long view decides its lens loosely, and with place in metres the solve crawled
    along that trade and stopped short of where the error was least. `frame` is the (middle, extent) a `near`
    vector was solved in, when its points were not quite these."""
    extra = MODELS[model]
    turned = np.zeros(len(W), bool) if turned is None else np.asarray(turned, bool)
    twist = bool(turned.any())
    size = np.ptp(W, axis=0).max()
    centre, px = (W.mean(0), np.ptp(P, axis=0).max()) if frame is None else frame
    at = 5 + ("roll" in extra)  # where log f sits when it is solved

    def split(p):
        p = list(p)
        off, yaw, pitch = np.array(p[:3]), p[3], p[4]
        del p[:5]
        if "square" in extra:
            yaw = QUARTER * round(yaw / QUARTER)  # held: a difference of 1e-6 never crosses to the next quarter, so the yaw's column is zero and it stays at its start
        roll = p.pop(0) if "roll" in extra else 0.0
        f = f_fixed if f_fixed is not None else math.exp(min(max(p.pop(0), logf[0]), logf[1]))
        c = [p.pop(0), p.pop(0)] if "centre" in extra else c0
        return {"C": centre + off * (f / px), "R": _rotation(yaw, pitch, roll), "f": f, "c": np.array(c, float)}, (p.pop(0) if twist else 0.0)

    def residual(p):
        cam, angle = split(p)
        r = project(cam, _turned(W, turned, angle, pivot)) - P
        n = np.maximum(np.hypot(r[:, 0], r[:, 1]), 1e-9)  # pseudo-Huber: a miss far past SOFT pixels pulls as its distance, not its square
        return (r * (np.sqrt(2 * SOFT * SOFT * (np.sqrt(1 + (n / SOFT) ** 2) - 1)) / n)[:, None]).ravel()

    starts = []
    if near is not None:
        starts.append(near)
    else:
        for az in (range(0, 360, 90) if "square" in extra else range(-180, 180, 45)):
            for dist in (1.5, 6.0):
                a = math.radians(az)
                d = dist * size
                starts.append([-size * math.sin(a), size * math.cos(a), 0.0, a + math.pi, 0.0] + [0.0] * ("roll" in extra)
                              + ([] if f_fixed is not None else [math.log(px * d / size)]) + (list(c0) if "centre" in extra else []) + [0.0] * twist)
    low, high = np.full(len(starts[0]), -np.inf), np.full(len(starts[0]), np.inf)
    if f_fixed is None:
        low[at], high[at] = logf
    best = None
    for start in starts:
        p, r = lm(residual, start, low, high)
        if best is None or r @ r < best[0] - 1e-9:
            best = (float(r @ r), p)
    cam, angle = split(best[1])
    X = _turned(W, turned, angle, pivot)
    miss = project(cam, X) - P
    return math.sqrt((miss * miss).sum() / len(W)), best[1], cam, X, angle


def _left_out(W, P, c0, model, logf, f_fixed, near, turned, pivot):
    """Leave-one-out: each point predicted by the camera solved without it; the rms of those misses, pixels."""
    miss, frame = [], (W.mean(0), np.ptp(P, axis=0).max())
    for k in range(len(W)):
        keep = np.arange(len(W)) != k
        start = near if turned[keep].any() or not turned.any() else near[:-1]
        _, _, cam, _, angle = _fit(W[keep], P[keep], c0, model, logf, f_fixed=f_fixed, near=start, turned=turned[keep], pivot=pivot, frame=frame)
        one = _turned(W[k:k + 1], turned[k:k + 1], angle, pivot)
        miss.append(np.linalg.norm(project(cam, one)[0] - P[k]))
    return float(np.sqrt(np.mean(np.square(miss))))


EXACT = 1e-9  # of the marks' extent: under this a set of marks is exactly degenerate (true lines and planes read 1e-16); marks placed by hand are never within 1e-3


def _decidable(names, W, P, model):
    """Refuses marks that cannot decide a camera, by which they are, before anything is solved: the place is solved
    in units of the marks' extent, so marks of no extent have no solve at all (a logarithm of zero, a record of
    NaN). These are exact degeneracies, to EXACT of the marks' extent; points nearly in a line or a plane are
    solved, and what they leave undecided is the band's to say. Returns (the unit normal of the plane the world
    points all lie in, or None; the marks' planarity: their least extent over their greatest, 0 for a plane)."""
    for what, A in (("world point", W), ("pixel", P)):
        first = {}
        twins = [(first[row], k) for k, row in zip(names, map(tuple, A.tolist())) if row in first or first.setdefault(row, k) is None]
        if len(first) < 6:
            raise ReferenceFitError(f"{len(first)} different {what}s are marked; six are needed ({twins[0][0]!r} and {twins[0][1]!r} share one)")
    (_, w, axes), p = np.linalg.svd(W - W.mean(0), full_matrices=False), np.linalg.svd(P - P.mean(0), compute_uv=False)  # the marks' extents along their own axes, widest first
    if p[1] <= EXACT * p[0]:
        raise ReferenceFitError("the pixels lie on one line: marks along a line of the image cannot say how the camera is turned about it")
    if w[1] <= EXACT * w[0]:
        raise ReferenceFitError("the world points lie on one line: the camera could stand anywhere round it")
    if w[2] > EXACT * w[0]:
        return None, float(w[2] / w[0])
    if model == "free":
        raise ReferenceFitError("the world points lie in one plane, which does not decide the centre: mark a point off the plane, or name a model other than free")
    return axes[2], float(w[2] / w[0])


def solve(world, pixels, box, model="auto", lens=None, turned=(), pivot=(0.0, 0.0)):
    """world {name: [x, y, z]}, pixels {name: [u, v]}: the camera that draws the names both hold. `box` is the
    view's box on the image [u0, v0, u1, v1]. `model` is one of MODELS: "upright" holds the camera level and its
    centre at the middle of the box, "rolled" lets it roll, "free" solves the centre too (a view cropped off-axis);
    "auto" takes whichever of those predicts left-out points best, since a freer model always fits the marked ones
    closer. "square" is for a view drawn square-on from far off (a rear or side elevation): there the points lie
    nearly in one plane across the line of sight, a turn of the camera and a narrower figure draw the same picture,
    and the solve would spend the turn on the build's error in width; so the camera looks straight along a world
    axis, whichever quarter turn fits best. `lens` (mm) holds the focal length instead of solving it: for a view
    that must agree with another. `turned` names points that turn as one about the vertical through `pivot` (a
    torso on its waist ring): the angle is solved with the camera, and "twist" is how far they turn from where
    they were given.

    Returns the camera record: {"C", "R", "f", "c", "box", "lens" (mm), "lens_band" [low, high] (walked out from the
    best lens in steps of STEP in log f, about 10%, to the first lens each way whose refit misses BAND of the best
    rms, or of FINE pixels where the marks fit closer than any hand places them: every lens outside it misses,
    and its ends are the first that do, so it is an equal-error band no finer than its step, not a confidence
    interval. Near a plane (planarity under PLANAR) a band that reaches one end of LENS_MM is the whole of
    LENS_MM), "lens_determined" (True when the band is inside LENS_MM and spans no more than DECIDED times;
    False when the marks leave the lens open, and the headline lens is then one of many that fit; None when
    `lens` was held), "planarity" (the marks' least extent over their greatest: 0 for a plane),
    "lens_at_bound" (None, or "short" or "long" when the solve stopped at an end of LENS_MM), "rms", "median"
    (pixels), "worst" [name, pixels], "left_out" (the leave-one-out rms), "model", "tried" {model: rms, left_out,
    lens}, "azimuth", "elevation" (degrees: where the camera stands round the points' middle), "distance", "roll",
    "twist" (degrees), "plane" (None, or when the world points all lie in one plane the degrees between the line
    of sight and square-on to it), "residuals" {name: [du, dv]}}. Every number in it is finite.

    World points in or near one plane may not decide the lens: seen obliquely they do, by the plane's
    foreshortening; the nearer square-on, the less, and "lens_determined" and the band say so (a headline lens
    then sits anywhere in LENS_MM: a tilt of the plane seen through a long lens draws what a short lens draws
    square-on, and the marks' error chooses between them). The centre a plane never decides, so "auto" leaves
    "free" untried.

    Refuses with ReferenceFitError, before solving, what cannot decide a camera: fewer than six shared names, or
    fewer than six different world points or different pixels among them; pixels on one line; world points on one
    line; world points in one plane with the model "free"."""
    if model != "auto" and model not in MODELS:
        raise ReferenceFitError(f"unknown model {model!r}: one of auto, {', '.join(MODELS)}")
    box = [float(v) for v in box]
    if len(box) != 4 or not all(math.isfinite(v) for v in box) or box[2] - box[0] <= 0 or box[3] - box[1] <= 0:
        raise ReferenceFitError(f"box {box} has no {'width' if len(box) != 4 or not box[2] - box[0] > 0 else 'height'}: it is u0, v0, u1, v1 with u1 past u0 and v1 past v0")
    width = box[2] - box[0]
    if lens is not None and not LENS_MM[0] <= lens <= LENS_MM[1]:
        raise ReferenceFitError(f"lens {lens} mm is outside {LENS_MM[0]:g} to {LENS_MM[1]:g} mm")
    names = [k for k in pixels if k in world]
    if len(names) < 6:
        raise ReferenceFitError(f"{len(names)} points are named in both world and pixels; six are needed")
    for k in names:
        if len(world[k]) != 3 or len(pixels[k]) != 2 or not all(math.isfinite(v) for v in (*world[k], *pixels[k])):
            raise ReferenceFitError(f"point {k!r} is not three finite world numbers and two finite pixel numbers: {list(world[k])}, {list(pixels[k])}")
    W, P = np.array([world[k] for k in names], float), np.array([pixels[k] for k in names], float)
    normal, planarity = _decidable(names, W, P, model)
    T = np.array([k in turned for k in names])
    c0 = [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2]
    logf = (math.log(LENS_MM[0] * width / SENSOR), math.log(LENS_MM[1] * width / SENSOR))
    fixed = None if lens is None else lens * width / SENSOR
    tried = {}
    for m in ((("upright", "rolled", "free") if normal is None else ("upright", "rolled")) if model == "auto" else (model,)):
        rms, p, cam, X, angle = _fit(W, P, c0, m, logf, f_fixed=fixed, turned=T, pivot=pivot)
        tried[m] = (rms, p, cam, X, angle, _left_out(W, P, c0, m, logf, fixed, p, T, pivot))
    kind = min(tried, key=lambda k: tried[k][5])
    rms, p, cam, X, angle, left = tried[kind]
    mm = lambda f: min(max(f * SENSOR / width, LENS_MM[0]), LENS_MM[1])  # noqa: E731  an end of the range reads as exactly that end
    walked, best = [(cam["f"], True)], math.log(cam["f"])  # (focal length, whether its refit is within the band)
    for way in ((-1, 1) if fixed is None else ()):  # walk the lens out each way from the best, each solve started at the last
        q, step = np.delete(p, 5 + ("roll" in MODELS[kind])), 1
        while True:
            at = best + STEP * way * step
            f = math.exp(min(max(at, logf[0]), logf[1]))
            r_f, q = _fit(W, P, c0, kind, logf, f_fixed=f, near=q, turned=T, pivot=pivot)[:2]
            walked.append((f, r_f <= BAND * max(rms, FINE) + 1e-9))
            if not walked[-1][1] or not logf[0] < at < logf[1]:  # marks with depth stop at the first miss; near a plane the error can come back under, so the walk runs to the bound
                break
            step += 1
    walked.sort()
    within = [k for k, (_, ok) in enumerate(walked) if ok]
    span = [walked[max(within[0] - 1, 0)][0], walked[min(within[-1] + 1, len(walked) - 1)][0]]  # out to the first miss past each end: the band's end is somewhere in that step, and the band never leaves it out
    if fixed is None and planarity < PLANAR and (math.log(walked[within[0]][0]) <= logf[0] + 1e-9 or math.log(walked[within[-1]][0]) >= logf[1] - 1e-9):
        span = [math.exp(logf[0]), math.exp(logf[1])]  # near a plane, a band open at one end is open at both: what closes the other is a tilt traded for the lens, which the marks' error sets either way
    off = cam["C"] - X.mean(0)
    res = project(cam, X) - P
    if not (math.isfinite(rms) and math.isfinite(left) and np.isfinite(cam["C"]).all() and np.isfinite(res).all()):
        raise ReferenceFitError("the solve did not come to finite numbers: the marks do not decide a camera")
    worst = int(np.argmax(np.linalg.norm(res, axis=1)))
    band = [float(mm(span[0])), float(mm(span[1]))]
    edge = None if fixed is not None else "short" if best <= logf[0] + 1e-9 else "long" if best >= logf[1] - 1e-9 else None
    return {"C": [float(v) for v in cam["C"]], "R": [[float(v) for v in row] for row in cam["R"]], "f": float(cam["f"]), "c": [float(v) for v in cam["c"]],
            "box": box, "lens": float(mm(cam["f"])), "lens_band": band, "lens_at_bound": edge, "lens_determined": None if fixed is not None else bool(LENS_MM[0] < band[0] and band[1] < LENS_MM[1] and band[1] <= DECIDED * band[0]),
            "planarity": planarity,
            "rms": float(rms), "median": float(np.median(np.linalg.norm(res, axis=1))), "worst": [names[worst], float(np.linalg.norm(res[worst]))],
            "left_out": left, "model": kind, "tried": {k: {"rms": float(v[0]), "left_out": v[5], "lens": float(mm(v[2]["f"]))} for k, v in tried.items()},
            "azimuth": float(math.degrees(math.atan2(-off[0], off[1]))), "elevation": float(math.degrees(math.atan2(off[2], math.hypot(off[0], off[1])))),
            "distance": float(np.linalg.norm(off)), "roll": float(math.degrees(p[5])) if "roll" in MODELS[kind] else 0.0, "twist": float(math.degrees(angle)),
            "plane": None if normal is None else float(math.degrees(math.acos(min(1.0, abs(float(cam["R"][2] @ normal)))))),
            "residuals": {k: [float(v) for v in r] for k, r in zip(names, res)}}


def blender(cam, width):
    """What a Blender camera takes to be this one, the frame being the view's box at `width` pixels across:
    {"matrix_world" (rows), "lens" (mm), "shift_x", "shift_y", "sensor_width", "sensor_fit", "resolution" [w, h]}.
    The sensor is SENSOR mm, fitted HORIZONTAL, so both shifts are in widths of the frame."""
    R, C = np.asarray(cam["R"], float), np.asarray(cam["C"], float)
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = R.T, C
    u0, v0, u1, v1 = cam["box"]
    w, h = u1 - u0, v1 - v0
    return {"matrix_world": [[float(v) for v in row] for row in M], "lens": float(cam["f"] * SENSOR / w), "shift_x": float(((u0 + u1) / 2 - cam["c"][0]) / w),
            "shift_y": float((cam["c"][1] - (v0 + v1) / 2) / w), "sensor_width": SENSOR, "sensor_fit": "HORIZONTAL", "resolution": [int(width), int(round(width * h / w))]}


def camera_of(params, box=None, width=None):
    """The camera record of a Blender camera, blender() read back: {"C", "R", "f", "c", "box", "lens"}. `params` is
    what blender() returns (a scene camera's matrix_world rows, lens, shifts, sensor_width and the render's
    resolution; the sensor fit must be HORIZONTAL, which is what AUTO means on a frame wider than tall). `box` is
    the frame in the image's pixels; without one it is the frame itself from (0, 0), `width` pixels across (the
    render's own width when that is not given either)."""
    if params.get("sensor_fit", "HORIZONTAL") != "HORIZONTAL":
        raise ReferenceFitError(f"sensor fit {params['sensor_fit']!r}: camera_of reads a HORIZONTAL fit only")
    M = np.asarray(params["matrix_world"], float)
    if box is None:
        rx, ry = params["resolution"]
        width = rx if width is None else width
        box = [0.0, 0.0, float(width), float(width) * ry / rx]
    u0, v0, u1, v1 = (float(v) for v in box)
    w = u1 - u0
    return {"C": [float(v) for v in M[:3, 3]], "R": [[float(v) for v in row] for row in M[:3, :3].T], "f": float(params["lens"] * w / params.get("sensor_width", SENSOR)),
            "c": [float((u0 + u1) / 2 - params["shift_x"] * w), float((v0 + v1) / 2 + params["shift_y"] * w)], "box": [u0, v0, u1, v1], "lens": float(params["lens"] * SENSOR / params.get("sensor_width", SENSOR))}


def in_frame(cam, pixels, width):
    """Image pixels as pixels of the frame blender() renders at `width`. The frame's height is a whole number of
    pixels, so it stands up to half a pixel taller or shorter than the box about the same middle."""
    u0, v0, u1, v1 = cam["box"]
    k = width / (u1 - u0)
    return (np.asarray(pixels, float) - np.array([u0, v0], float)) * k + np.array([0.0, (round(k * (v1 - v0)) - k * (v1 - v0)) / 2])


# --- traced lines and built edges -------------------------------------------------------------------------------------


def resampled(points, n):
    """A polyline as n points evenly spaced along it."""
    p = np.asarray(points, float)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    t = np.linspace(0, d[-1], n)
    return np.stack([np.interp(t, d, p[:, k]) for k in range(p.shape[1])], 1)


def seen(cam, frame, points):
    """Pixels of points of a frame."""
    F = np.asarray(frame, float)
    return project(cam, np.asarray(points, float) @ F[:3, :3].T + F[:3, 3])


def crease_run(points):
    """The built edges of a hard crease whose cage column is `points`, after one level of Catmull-Clark as Blender's
    Subdivision modifier builds it: each inner cage point moves to (1, 6, 1) / 8 of itself and its neighbours, a
    new point stands at each middle, the ends stay; then every point but the ends is set on the limit curve,
    (1, 4, 1) / 6 of itself and its new neighbours (the modifier's Limit Surface, on by default; with it off the
    crease stands at the first step and this is not it). A polyline of 2n - 1 points; the cage's own points are
    its even ones, each at (1, 4, 1) / 6 of the cage."""
    p = np.asarray(points, float)
    v = p.copy()
    v[1:-1] = (p[:-2] + 6 * p[1:-1] + p[2:]) / 8
    out = np.empty((2 * len(p) - 1, p.shape[1]))
    out[0::2], out[1::2] = v, (p[:-1] + p[1:]) / 2
    out[1:-1] = (out[:-2] + 4 * out[1:-1] + out[2:]) / 6
    return out


def _off(points, line):
    """Per point, its distance to a polyline."""
    p, q = np.asarray(points, float), np.asarray(line, float)
    a, d = q[:-1], q[1:] - q[:-1]
    t = np.clip(((p[:, None] - a) * d).sum(2) / np.maximum((d * d).sum(1), 1e-18), 0, 1)
    return np.linalg.norm(a + t[:, :, None] * d - p[:, None], axis=2).min(1)


def along(line, segments, height, near=0.01, turn=20.0, cap=0.05):
    """The flow score: how much of a traced line (pixels) has a seen edge running along it. `segments` are
    [u0, v0, u1, v1] in the same pixels, `height` the figure's height there. Per point of the line: the distance to
    the nearest segment within `turn` degrees of the line's direction. Returns {"on": the share of the line with
    such an edge within `near` of the height, "off": the mean distance to one in % of the height, capped at `cap`,
    "run": the longest unbroken share that is on}."""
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


# --- a shell's traced runs fitted through cameras --------------------------------------------------------------------

LEVELS = 2  # crease_run applied this many times gives the samples of a built run the fit draws: 4k - 3 for k cage points
HARD = 1.0 - 1e-9  # a crease weight from here up is hard: the edge stays sharp at every level, which is what crease_run builds
ROUNDS = 60
TRIM = 0.05  # of a trace's length, left out at each end where a trace is asked whether its run explains it: a hand trace's tip is where two traces cannot agree
PART = 90  # the percentile of the rest of the trace's distances from its built run that fit_runs reads against tol
TOL = 5.0  # pixels. tests/test_reference.py FitTests states the sets TRIM, PART and TOL were read from, and what they do not separate
RESULT_LIMIT = 16000  # characters of a host result Brokkr copies into a receipt before it truncates (brokkr_bridge's HOST_RESULT_LIMIT; this package imports nothing from Brokkr)


def _drawn(cam, frame, X):
    """Pixels (n, 2) of points of a frame and their derivative (n, 2, 3) by the points' own coordinates; None where
    a point stands behind the camera."""
    F, R, f = np.asarray(frame, float), np.asarray(cam["R"], float), cam["f"]
    A = R @ F[:3, :3]
    q = (X @ F[:3, :3].T + F[:3, 3] - np.asarray(cam["C"], float)) @ R.T
    z = -q[:, 2]
    if z.min() <= 1e-6:
        return None
    u = np.stack([cam["c"][0] + f * q[:, 0] / z, cam["c"][1] - f * q[:, 1] / z], 1)
    du = (f / z)[:, None] * A[0] + (f * q[:, 0] / z ** 2)[:, None] * A[2]
    dv = -((f / z)[:, None] * A[1] + (f * q[:, 1] / z ** 2)[:, None] * A[2])
    return u, np.stack([du, dv], 1)


def _normal(points, line):
    """Per point: its distance to a polyline and the unit direction that distance grows along (the nearest
    segment's normal; from the segment's end where the point is past it)."""
    a, d = line[:-1], line[1:] - line[:-1]
    length = np.maximum((d * d).sum(1), 1e-18)
    t = np.clip(((points[:, None] - a) * d).sum(2) / length, 0, 1)
    off = points[:, None] - (a + t[:, :, None] * d)
    dist = np.linalg.norm(off, axis=2)
    k, i = dist.argmin(1), np.arange(len(points))
    dist, off = dist[i, k], off[i, k]
    on = dist < 1e-9
    n = off / np.maximum(dist, 1e-12)[:, None]
    n[on] = (np.stack([-d[k, 1], d[k, 0]], 1) / np.sqrt(length[k])[:, None])[on]
    return dist, n


def _hard_runs(cage, runs):
    """Refuse a run crease_run does not build. Blender builds crease_run where every edge of the run is hard, every
    point between its ends has those two sharp edges and no other, and each end holds: a hard corner point, three
    or more hard or boundary edges, or, on a cage whose Subdivision preserves corners (a loft's; cage.boundary), a
    boundary point of two edges."""
    weight = {(int(min(a, b)), int(max(a, b))): float(w) for (a, b), w in zip(np.asarray(cage.creases).reshape(-1, 2), cage.weights)}
    pinned = {int(v): float(w) for v, w in zip(cage.corners, cage.corner_weights)}
    loops, sides = np.asarray(cage.faces), []
    for first, size in zip(np.concatenate([[0], np.cumsum(cage.counts)[:-1]]), cage.counts):
        face = loops[first:first + size]
        sides += [np.sort(np.stack([face, np.roll(face, -1)], 1), axis=1)]
    sides = np.concatenate(sides)
    pairs, count = np.unique(sides, axis=0, return_counts=True)
    at = {}  # vertex -> [(weight, on the boundary)] of its edges
    for (a, b), faces in zip(pairs, count):
        w = weight.get((int(a), int(b)), 0.0)
        for v in (int(a), int(b)):
            at.setdefault(v, []).append((w, faces == 1))
    for run in runs:
        name, chain = run["name"], [int(v) for v in run["chain"]]
        if len(chain) < 2 or len(set(chain)) != len(chain):
            raise ReferenceFitError(f"{name}: its run must be two or more cage points, none twice (a closed loop has no end to hold)")
        for m, (a, b) in enumerate(zip(chain, chain[1:])):
            w = weight.get((min(a, b), max(a, b)))
            if w is None or w < HARD:
                raise ReferenceFitError(f"{name}: the edge after point {m} of its run has crease weight {w or 0:g}. Only a hard run (every edge 1) is built where "
                                        "the fit draws it; a semi-sharp or uncreased edge rounds off by an amount the fit does not model. Crease it 1, or leave the run untraced")
        for m, v in enumerate(chain):
            sharp = [w for w, rim in at[v] if w > 0 or rim]
            if 0 < m < len(chain) - 1:
                if len(sharp) != 2 or pinned.get(v, 0.0) > 0:
                    raise ReferenceFitError(f"{name}: point {m} of its run is held or pulled by more than the run (a corner point, or another crease or the rim "
                                            "meeting it there). Trace the run as two, one each side of that point")
            elif not (pinned.get(v, 0.0) >= HARD or sum(1 for w, rim in at[v] if w >= HARD or rim) >= 3 or (len(at[v]) == 2 and cage.boundary == "PRESERVE_CORNERS")):
                raise ReferenceFitError(f"{name}: the {'first' if m == 0 else 'last'} end of its run does not hold: it is a dart (the crease dies out into the surface "
                                        "there) or runs on, on a mirrored sheet across the middle. An end holds at a corner point of weight 1, where three or "
                                        "more hard edges meet, or on the rim")


def fit_runs(views, cage, runs, movable, mirror_of, share, diag, tol=TOL):
    """Move a cage's points until its hard runs, as built and as cameras draw them, lie on their traces.

    views      [(camera record, frame)]: the frame is the 4 x 4 that carries the cage to the world
    cage       the parsed sheet (brokkr_kitbash.core.Sheet's V, faces, counts, creases, weights, corners,
               corner_weights, boundary)
    runs       [{"name", "chain": cage vertices in order, "view": index into views, "line": [[u, v], ...]}]; the
               line is drawn from the chain's first point to its last
    movable    (vertices, 3) of bool: the coordinates that may move. Only authored vertices move
    mirror_of  per vertex, the authored vertex it mirrors across x = 0, or itself: a mirrored half is the same
               parameters seen again, x negated
    share      the prior: a move of share x diag from the cage as given costs what one pixel of miss does
    tol        pixels: of each trace less TRIM of its length at each end, PART in a hundred must lie this near its
               built run as drawn

    The residual per run is the pixel distance from each built point (crease_run LEVELS times, drawn through the
    run's view) to the trace, and the run's two ends against the trace's; no point of the trace is matched to a
    point of the run beyond that. Gauss-Newton with Levenberg-Marquardt damping on the analytic Jacobian. Returns
    (V, report): the cage's vertices as fitted and {"traces": [{"unexplained_px": the reading tol is asked of,
    "worst_px": the whole trace's furthest point from the built run}], "points": [{"vertex", "moved_m", "m_per_px",
    "prior_share"}], "rounds"}. m_per_px is how far the point slides in depth across its run per pixel of error in
    the traces: along the part of its sight line that stands across the run's tangent there (the worst of the
    traces that draw it), sqrt(r' S r) with S the point's block of the inverse of J'J, prior included (Triggs et
    al. 2000, sections 9 and 10). A point's slide along its own run is left out: the traces do not decide it and it
    does not move the built run. prior_share is m_per_px over share x diag: near 1 the traces say nothing about
    the point's depth and it stands where it was blocked.

    Raises ReferenceFitError for a run it cannot model (_hard_runs), and when a trace is not explained: the error
    names the trace, its reading and the span of it that lies further than tol from the built run, and carries the
    rows as .traces. Nothing is returned as a fit then."""
    V0, movable, mirror_of = np.array(cage.V, float), np.asarray(movable, bool), np.asarray(mirror_of, int)
    mirrored = mirror_of != np.arange(len(V0))
    if (movable & mirrored[:, None]).any() or not movable.any():
        raise ReferenceFitError("movable must mark authored vertices, and at least one coordinate")
    _hard_runs(cage, runs)
    index = np.flatnonzero(movable.ravel())
    column = np.full(V0.size, -1)
    column[index] = np.arange(len(index))
    flip, prior = np.where(mirrored, -1.0, 1.0), 1.0 / (share * diag)
    prepared = []
    for run in runs:
        chain, line = np.asarray(run["chain"], int), np.asarray(run["line"], float)
        if not 0 <= run["view"] < len(views):
            raise ReferenceFitError(f"{run['name']}: view {run['view']} is none of the {len(views)} views")
        if line.ndim != 2 or line.shape[1] != 2 or len(line) < 2 or not np.isfinite(line).all() or np.linalg.norm(np.diff(line, axis=0), axis=1).sum() < 1e-9:
            raise ReferenceFitError(f"{run['name']}: its line must be two or more [u, v] points, not all in one place")
        W = np.eye(len(chain))
        for _ in range(LEVELS):
            W = crease_run(W)
        source = mirror_of[chain]
        prepared.append((run["name"], views[run["view"]], line, W, source, np.stack([flip[chain], np.ones(len(chain)), np.ones(len(chain))], 1),
                         column.reshape(-1, 3)[source]))  # the parameter column of each chain point's coordinate, -1 where held
    p0 = V0.ravel()[index]

    def terms(p):
        """(residual, Jacobian, each run's built points as drawn) at parameters p."""
        P = V0.copy()
        P.ravel()[index] = p
        res, rows, drawn = [], [], []
        for name, (cam, frame), line, W, source, sign, cols in prepared:
            seen_ = _drawn(cam, frame, W @ (P[source] * sign))
            if seen_ is None:
                raise ReferenceFitError(f"{name}: its run stands behind the camera")
            u, Ju = seen_
            dist, n = _normal(u, line)
            D = np.concatenate([np.einsum("si,sij->sj", n, Ju), Ju[0], Ju[-1]])  # per residual row, its derivative by its own built point
            who = np.concatenate([np.arange(len(u)), [0, 0, len(u) - 1, len(u) - 1]])
            block = np.zeros((len(D), len(p)))
            for m in range(len(source)):
                for c in range(3):
                    if cols[m, c] >= 0:
                        block[:, cols[m, c]] += W[who, m] * D[:, c] * sign[m, c]
            res += [dist, u[0] - line[0], u[-1] - line[-1]]
            rows.append(block)
            drawn.append((u, dist))
        return np.concatenate(res + [prior * (p - p0)]), np.vstack(rows + [prior * np.eye(len(p))]), drawn

    p, lam, rounds = p0.copy(), 1e-3, 0
    r, J, drawn = terms(p)
    for rounds in range(1, ROUNDS + 1):
        A, g = J.T @ J, J.T @ r
        for _ in range(12):
            step = np.linalg.solve(A + lam * np.diag(np.diag(A)), -g)
            try:
                r2, J2, drawn2 = terms(p + step)
            except ReferenceFitError:
                r2 = None
            if r2 is not None and r2 @ r2 < r @ r:
                p, r, J, drawn, lam = p + step, r2, J2, drawn2, lam / 3
                break
            lam *= 4
        else:
            break
        if np.abs(step).max() < 1e-7:
            break
    V = V0.copy()
    V.ravel()[index] = p
    V = V[mirror_of] * np.stack([flip, np.ones(len(V)), np.ones(len(V))], 1)

    traces, refused = [], None
    for (name, _, line, *_), (u, dist) in zip(prepared, drawn):
        length = np.linalg.norm(np.diff(line, axis=0), axis=1).sum()
        dense = resampled(line, int(min(max(length, len(line)), 4000)) + 1)  # a point each pixel along it
        off = _off(dense, u)
        ends = int(TRIM * len(dense))
        reading = float(np.percentile(off[ends:len(dense) - ends], PART))
        traces.append({"unexplained_px": round(reading, 3), "worst_px": round(float(off.max()), 3)})
        if reading > tol and refused is None:
            out = (ends + np.flatnonzero(off[ends:len(dense) - ends] > tol)) * length / (len(dense) - 1)
            refused = (f"{name} is not explained: {len(out) * length / (len(dense) - 1):.0f} px of the trace, between {out[0]:.0f} and {out[-1]:.0f} px along it, lie "
                       f"more than {tol:g} px from the run as built ({reading:.1f} px at the {PART}th of a hundred, {TRIM:.0%} of the trace left out at each end; up to "
                       f"{off.max():.1f} px). Nothing is returned as a fit. The trace draws something this run does not build (an overdrawn or doubled stroke, another "
                       "edge, a bend the cage has too few points for): redraw it, or give the run more points. A very unsteady hand reads the same as a slight "
                       "overdraw: if the trace is one clean stroke, ask again with tol over this reading")
    if refused is not None:
        error = ReferenceFitError(refused)
        error.traces = traces
        raise error
    S = np.linalg.inv(J.T @ J)
    points = []
    for a in np.flatnonzero(movable.any(1)):
        cols = column.reshape(-1, 3)[a]
        block = np.zeros((3, 3))
        held = cols >= 0
        block[np.ix_(held, held)] = S[np.ix_(cols[held], cols[held])]
        worst = 0.0
        for _, (cam, frame), _, _, source, sign, _ in prepared:
            run = V[source] * sign
            for m in np.flatnonzero(source == a):
                sight = run[m] - (np.linalg.inv(np.asarray(frame, float)) @ np.r_[np.asarray(cam["C"], float), 1.0])[:3]
                along = run[min(m + 1, len(run) - 1)] - run[max(m - 1, 0)]
                sight = sight - (sight @ along) / (along @ along) * along
                if np.linalg.norm(sight) > 1e-9:  # a run seen end on has no depth across itself
                    sight = sight / np.linalg.norm(sight) * sign[m]  # said in the authored point's coordinates
                    worst = max(worst, float(np.sqrt(sight @ block @ sight)))
        points.append({"vertex": int(a), "moved_m": float(np.linalg.norm(V[a] - V0[a])), "m_per_px": worst, "prior_share": worst * prior})
    return V, {"traces": traces, "points": points, "rounds": rounds}


def fit_sheet(document, cage, frame, traces, cams, share=0.1, tol=TOL):
    """fit_runs for a shell's sheet. `document` is the sheet as brokkr_kitbash.shell takes it and `cage` what
    brokkr_kitbash.core.sheet parses it to; `frame` carries the shell to the world. `traces` is a list of
    {"run", "side": 1 or -1, "line": [[u, v], ...]} and `cams` the camera record of each. A loft's run is {"ring":
    i, "from": a, "to": b} or {"column": j, "from": a, "to": b}, a free cage's {"verts": [v, ...]}: authored
    indices, as the sheet's creases name runs. Side -1 is the mirrored half of a mirrored sheet (cage.mirror_of);
    the line is drawn from the run's first point to its last. The points of the traced runs move, one on the
    mirror plane only in it. Returns {"sheet": the document with those points moved, "traces": [{"unexplained_px",
    "worst_px"}], "points": [{"ring", "point" (a loft) or "vertex" (a free cage), "moved_m", "m_per_px",
    "prior_share"}]}; refuses, before fitting, a result that would pass RESULT_LIMIT characters."""
    mirror, closed = document.get("mirror", False) is True, bool(document.get("closed", False))
    R, N, mirror_of = cage.rings, cage.points, np.asarray(cage.mirror_of)
    loft, authored = R is not None, np.flatnonzero(mirror_of == np.arange(len(mirror_of)))
    twin = np.arange(len(mirror_of))  # an authored vertex's reflection: itself on the mirror plane
    twin[mirror_of[mirror_of != twin]] = np.flatnonzero(mirror_of != twin)
    C = ((N + 1) // 2 if mirror else N) if loft else None
    if not isinstance(traces, list) or not traces:
        raise ReferenceFitError("traces must be an array of one or more {camera, box, run, side, line}")
    movable, runs = np.zeros((len(mirror_of), 3), bool), []
    for k, trace in enumerate(traces):
        where = f"traces[{k}]"
        if not isinstance(trace, dict) or not isinstance(trace.get("run"), dict):
            raise ReferenceFitError(f"{where} must be an object with a run")
        if cams[k] is None:
            raise ReferenceFitError(f"{where}.camera {trace.get('camera')!r} is no camera of this fit")
        run, side = trace["run"], trace.get("side", 1)
        if side not in (1, -1) or (side == -1 and not mirror):
            raise ReferenceFitError(f"{where}.side must be 1, or -1 for the mirrored half of a mirrored sheet, not {side!r}")
        if loft:
            ring = "ring" in run
            if ring == ("column" in run) or set(run) != {"ring" if ring else "column", "from", "to"}:
                raise ReferenceFitError(f"{where}.run must be {{ring, from, to}} or {{column, from, to}}: the sheet is a loft")
            across, most = (R, C if closed else C - 1) if ring else (C, R - 1)
            numbers_ = [run["ring" if ring else "column"], run["from"], run["to"]]
            if any(isinstance(v, bool) or not isinstance(v, int) for v in numbers_) or not (0 <= numbers_[0] < across and 0 <= numbers_[1] < numbers_[2] <= most):
                raise ReferenceFitError(f"{where}.run must name a {'ring under ' + str(R) if ring else 'column under ' + str(C)} and from under to, to at most {most}")
            fixed, first, last = numbers_
            chain = [i * N + (C - 1 if mirror else 0) + j for i, j in ((fixed, j % C) if ring else (j, fixed) for j in range(first, last + 1))]
        else:
            chain = run.get("verts")
            if set(run) != {"verts"} or not isinstance(chain, list) or any(isinstance(v, bool) or not isinstance(v, int) or not 0 <= v < len(authored) for v in chain):
                raise ReferenceFitError(f"{where}.run must be {{verts: [v, ...]}}, authored vertices under {len(authored)} in the run's order: the sheet is a free cage")
        for v in chain:
            movable[v] = (twin[v] != v or not mirror, True, True)
        runs.append({"name": where, "chain": chain if side == 1 else [int(twin[v]) for v in chain], "view": k, "line": trace.get("line")})
    moved = [int(v) for v in np.flatnonzero(movable.any(1))]
    size = len(json.dumps(document, separators=(",", ":"))) + 36 * len(moved) + 45 * len(traces) + 95 * len(moved) + 40
    if size > RESULT_LIMIT:
        raise ReferenceFitError(f"the fitted sheet and its report would be about {size} characters, over the {RESULT_LIMIT} a receipt carries: nothing was fitted. "
                                "Fit fewer runs at a time, or a sparser sheet")
    V0 = np.array(cage.V, float)
    V, report = fit_runs([(cam, frame) for cam in cams], cage, runs, movable, mirror_of, share, float(np.linalg.norm(np.ptp(V0, axis=0))), tol)
    out, points = copy.deepcopy(document), []
    for v, row in zip(moved, report["points"]):
        place = {"ring": v // N, "point": v % N - (C - 1 if mirror else 0)} if loft else {"vertex": v}
        point = [round(float(x), 6) + 0.0 for x in V[v]]
        if loft:
            out["rings"][place["ring"]][place["point"]] = point
        else:
            out["verts"][v] = point
        points.append({**place, "moved_m": round(row["moved_m"], 4), "m_per_px": round(row["m_per_px"], 4), "prior_share": round(row["prior_share"], 3)})
    return {"sheet": out, "traces": report["traces"], "points": points}


# --- fields ----------------------------------------------------------------------------------------------------------


def numbers(text, count, what):
    """'1, 2.5, 3' as `count` finite floats; ReferenceFitError names `what`."""
    try:
        values = [float(v) for v in text.split(",")]
    except ValueError:
        values = []
    if len(values) != count or not all(math.isfinite(v) for v in values):
        raise ReferenceFitError(f"{what} {text.strip()!r} is not {count} finite numbers with commas between")
    return values


def points(text, size, what):
    """'a=1,2,3; b=4,5,6' as {name: [numbers]}, each of `size` numbers; ReferenceFitError names `what` and the entry.
    A name given twice is refused: which of the two was meant is not this parser's to choose."""
    out = {}
    for entry in (piece.strip() for piece in text.split(";")):
        if not entry:
            continue
        name, _, values = entry.partition("=")
        name = name.strip()
        if not name:
            raise ReferenceFitError(f"{what} entry {entry!r} has no name")
        if name in out:
            raise ReferenceFitError(f"{what} names {name!r} twice")
        out[name] = numbers(values, size, f"{what} point {name!r}:")
    return out


def polyline(text, what):
    """'u,v u,v ...' as an (n, 2) array of two or more different points; ReferenceFitError names `what`."""
    line = np.array([numbers(piece, 2, f"{what} point") for piece in text.split()], float).reshape(-1, 2)
    if len(line) < 2 or not np.ptp(line, axis=0).max() > 0:
        raise ReferenceFitError(f"{what} is {len(line)} points of no length; a traced line is two or more, 'u,v u,v ...'")
    return line


def polylines(text, what):
    """'tag: u,v u,v ...; tag: ...' as {tag: polyline}; a tag given twice is refused."""
    out = {}
    for entry in (piece.strip() for piece in text.split(";")):
        if not entry:
            continue
        tag, colon, line = entry.partition(":")
        tag = tag.strip()
        if not colon or not tag:
            raise ReferenceFitError(f"{what} entry {entry[:40]!r} has no tag; it is 'tag: u,v u,v ...'")
        if tag in out:
            raise ReferenceFitError(f"{what} names {tag!r} twice")
        out[tag] = polyline(line, f"{what} line {tag!r}")
    if not out:
        raise ReferenceFitError(f"{what} holds no line; it is 'tag: u,v u,v ...; tag: ...'")
    return out
