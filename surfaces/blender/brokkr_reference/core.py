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
  points(text, size), numbers(text, count)     the action's string fields
"""
from __future__ import annotations

import math

import numpy as np

SOFT = 10.0  # pixels: about the error of a point marked by hand; a point the build poses elsewhere misses by several times that
SENSOR = 36.0  # mm, fitted to the box's width
LENS_MM = (4.0, 4000.0)  # the focal length never leaves this: past 4000 mm a view is orthographic to any marking, and an unbounded solve runs off (docs/reference.md)
BAND = 1.1  # lens_band: the lenses whose refitted rms is within this multiple of the best
STEP = 0.1  # the band is walked in steps of this in log f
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


def _decidable(names, W, P, plane_will_do):
    """Refuses marks that cannot decide a camera, by which they are, before anything is solved: the place is solved
    in units of the marks' extent, so marks of no extent have no solve at all (a logarithm of zero, a record of
    NaN). These are exact degeneracies, to nine digits of the marks' extent; points nearly in a line or a plane are
    solved, and what they leave undecided is the band's to say."""
    for what, A in (("world point", W), ("pixel", P)):
        first = {}
        twins = [(first[row], k) for k, row in zip(names, map(tuple, A.tolist())) if row in first or first.setdefault(row, k) is None]
        if len(first) < 6:
            raise ReferenceFitError(f"{len(first)} different {what}s are marked; six are needed ({twins[0][0]!r} and {twins[0][1]!r} share one)")
    flat = lambda A: np.linalg.svd(A - A.mean(0), compute_uv=False)  # noqa: E731  the marks' extents along their own axes, widest first
    w, p = flat(W), flat(P)
    if p[1] <= 1e-9 * p[0]:
        raise ReferenceFitError("the pixels lie on one line: marks along a line of the image cannot say how the camera is turned about it")
    if w[1] <= 1e-9 * w[0]:
        raise ReferenceFitError("the world points lie on one line: the camera could stand anywhere round it")
    if w[2] <= 1e-9 * w[0] and not plane_will_do:
        raise ReferenceFitError("the world points lie in one plane, which does not decide the lens or the centre: mark a point off the plane, or hold `lens` and name a model other than free")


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

    Returns the camera record: {"C", "R", "f", "c", "box", "lens" (mm), "lens_band" [low, high] (the lenses that
    refit within BAND of the best rms, walked out from the best in steps of STEP in log f, about 10%, to the first
    that misses: an equal-error band, not a confidence interval, and no finer than its step, so [x, x] says the
    band is narrower than one step each way, not that the lens is exact),
    "lens_at_bound" (None, or "short" or "long" when the solve stopped at an end of LENS_MM), "rms", "median"
    (pixels), "worst" [name, pixels], "left_out" (the leave-one-out rms), "model", "tried" {model: rms, left_out,
    lens}, "azimuth", "elevation" (degrees: where the camera stands round the points' middle), "distance", "roll",
    "twist" (degrees), "residuals" {name: [du, dv]}}. Every number in it is finite.

    Refuses with ReferenceFitError, before solving, what cannot decide a camera: fewer than six shared names, or
    fewer than six different world points or different pixels among them; pixels on one line; world points on one
    line; world points in one plane, unless `lens` is held and the model is upright, rolled or square."""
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
    _decidable(names, W, P, lens is not None and model not in ("auto", "free"))
    T = np.array([k in turned for k in names])
    c0 = [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2]
    logf = (math.log(LENS_MM[0] * width / SENSOR), math.log(LENS_MM[1] * width / SENSOR))
    fixed = None if lens is None else lens * width / SENSOR
    tried = {}
    for m in (("upright", "rolled", "free") if model == "auto" else (model,)):
        rms, p, cam, X, angle = _fit(W, P, c0, m, logf, f_fixed=fixed, turned=T, pivot=pivot)
        tried[m] = (rms, p, cam, X, angle, _left_out(W, P, c0, m, logf, fixed, p, T, pivot))
    kind = min(tried, key=lambda k: tried[k][5])
    rms, p, cam, X, angle, left = tried[kind]
    mm = lambda f: min(max(f * SENSOR / width, LENS_MM[0]), LENS_MM[1])  # noqa: E731  an end of the range reads as exactly that end
    span, best = [cam["f"]], math.log(cam["f"])
    for way in ((-1, 1) if fixed is None else ()):  # walk the lens out each way from the best, each solve started at the last, to the first that misses or to the bound
        q, step = np.delete(p, 5 + ("roll" in MODELS[kind])), 1
        while True:
            at = best + STEP * way * step
            f = math.exp(min(max(at, logf[0]), logf[1]))
            r_f, q = _fit(W, P, c0, kind, logf, f_fixed=f, near=q, turned=T, pivot=pivot)[:2]
            if r_f > BAND * rms + 1e-9:
                break
            span.append(f)
            if not logf[0] < at < logf[1]:
                break
            step += 1
    off = cam["C"] - X.mean(0)
    res = project(cam, X) - P
    if not (math.isfinite(rms) and math.isfinite(left) and np.isfinite(cam["C"]).all() and np.isfinite(res).all()):
        raise ReferenceFitError("the solve did not come to finite numbers: the marks do not decide a camera")
    worst = int(np.argmax(np.linalg.norm(res, axis=1)))
    edge = None if fixed is not None else "short" if best <= logf[0] + 1e-9 else "long" if best >= logf[1] - 1e-9 else None
    return {"C": [float(v) for v in cam["C"]], "R": [[float(v) for v in row] for row in cam["R"]], "f": float(cam["f"]), "c": [float(v) for v in cam["c"]],
            "box": box, "lens": float(mm(cam["f"])), "lens_band": [float(mm(min(span))), float(mm(max(span)))], "lens_at_bound": edge,
            "rms": float(rms), "median": float(np.median(np.linalg.norm(res, axis=1))), "worst": [names[worst], float(np.linalg.norm(res[worst]))],
            "left_out": left, "model": kind, "tried": {k: {"rms": float(v[0]), "left_out": v[5], "lens": float(mm(v[2]["f"]))} for k, v in tried.items()},
            "azimuth": float(math.degrees(math.atan2(-off[0], off[1]))), "elevation": float(math.degrees(math.atan2(off[2], math.hypot(off[0], off[1])))),
            "distance": float(np.linalg.norm(off)), "roll": float(math.degrees(p[5])) if "roll" in MODELS[kind] else 0.0, "twist": float(math.degrees(angle)),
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
