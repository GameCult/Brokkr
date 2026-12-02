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

A line traced on the view is two numbers a point; a crease in the world is three. The third comes from what is
known of the part, in a frame: a 4 x 4 frame-to-world matrix whose x = 0 is the part's mirror plane.

  pair(cam, frame, a, b)                       two traced lines that are one crease and its mirror image: the crease
  on_plane(cam, frame, line, point, normal)    one traced line lifted onto a plane of the frame
  seen(cam, frame, points)                     pixels of points of a frame
  crease_run(points)                           where Blender builds the hard crease of a cage column at one level
  cage_through(targets)                        the cage column whose built crease passes through the targets
  drawn_off(cam, frame, points, line)          mean distance, pixels, from a drawn polyline of the frame to a line
  along(line, segments, height)                the flow score: how much of a traced line has a seen edge along it
"""
from __future__ import annotations

import math

import numpy as np

SOFT = 10.0  # pixels: about the error of a point marked by hand; a point the build poses elsewhere misses by several times that
SENSOR = 36.0  # mm, fitted to the box's width
LENS_MM = (4.0, 4000.0)  # the focal length never leaves this: past 4000 mm a view is orthographic to any marking, and an unbounded solve runs off (docs/reference.md)
BAND = 1.1  # lens_band: the lenses whose refitted rms is within this multiple of the best
STEP = 0.1  # the band is walked in steps of this in log f
FINE = 1.0  # pixels: no mark is placed truer than this, so the band is never judged against a smaller error (exact marks fit every lens of a flat view to 1e-6 px and would call one of them best)
PLANAR = 0.12  # marks thinner than this share of their spread (their planarity) are near a plane: a band of theirs that is open at one end of LENS_MM is reported open at both. The geometric mean of 0.041, a panel with relief whose band does open at one end, and 0.36, marks with depth: separation 2.9 each side (tests/test_reference.py)
SKIP = 2.8  # pair: a point that met line b more than once may be given no crossing, at the cost of this many times the crease's median turn. On 189 exact doubled-back strokes 1.25 to 7 lift every one exactly with one point skipped in 15; 1.0 and 8 lift some wrong: the geometric mean, 2.8 each side (read with TURN out of the way, tests/test_reference.py)
TURN = 0.061  # radians: the median turn is never read as less than this, so a crease of straight runs (median turn 0) does not skip for nothing. The geometric mean of 0.0496, under which a cornered crease drops the points between two of its corners, and 0.0749, over which a wrong crossing of a gentle crease (median turn 0.025) is cheaper than its skip: separation 1.23 each side
SHARE = 0.24  # pair refuses a lift that skips more than this share of the points that met line b, and never skips more than this share in a row. The geometric mean of 4 of 23, the most skipped on 11340 noisy doubled-back strokes, and 8 of 24, a scribbled line b: separation 1.38 each side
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


# --- traced lines lifted into a frame ---------------------------------------------------------------------------------

MIRROR = np.diag([-1.0, 1.0, 1.0, 1.0])  # a frame's mirror plane is its x = 0


def matrix(cam):
    """The camera as a 3 x 4 projection: pixels = (P @ [x, y, z, 1])[:2] / its third."""
    R, C, f, c = np.asarray(cam["R"], float), np.asarray(cam["C"], float), cam["f"], cam["c"]
    K = np.array([[f, 0, -c[0]], [0, -f, -c[1]], [0, 0, -1.0]])
    return K @ np.c_[R, -R @ C]


def resampled(points, n):
    """A polyline as n points evenly spaced along it."""
    p = np.asarray(points, float)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    t = np.linspace(0, d[-1], n)
    return np.stack([np.interp(t, d, p[:, k]) for k in range(p.shape[1])], 1)


def extended(points, by):
    """A polyline run on straight past both ends by `by` of its length. Refuses one whose first or last point is
    given twice."""
    p = np.asarray(points, float)
    length = np.linalg.norm(np.diff(p, axis=0), axis=1).sum()
    head, tail = p[0] - p[1], p[-1] - p[-2]
    if not (head.any() and tail.any()):
        raise ReferenceFitError(f"a line to run on past its ends repeats its {'last' if head.any() else 'first'} point, so that end has no direction (line b of a pair is run on): drop the repeated point")
    return np.vstack([p[0] + head / np.linalg.norm(head) * by * length, p, p[-1] + tail / np.linalg.norm(tail) * by * length])


def _bend(X0, X1, X2):
    """The turn, in radians, of a crease that runs X0, X1, X2 (three numbers each); a half turn where it stands
    still. Plain arithmetic: _smoothest reads it a million times on a long fold."""
    u, v = (X1[0] - X0[0], X1[1] - X0[1], X1[2] - X0[2]), (X2[0] - X1[0], X2[1] - X1[1], X2[2] - X1[2])
    along = math.sqrt((u[0] * u[0] + u[1] * u[1] + u[2] * u[2]) * (v[0] * v[0] + v[1] * v[1] + v[2] * v[2]))
    return math.acos(max(-1.0, min(1.0, (u[0] * v[0] + u[1] * v[1] + u[2] * v[2]) / along))) if along > 1e-24 else math.pi


def _smoothest(candidates, skip=None, run=0):
    """One candidate per point, chosen together: the choice whose curve turns least in all (the sum of _bend over
    every three taken points in a row), found by dynamic programming over pairs of neighbouring taken points, so
    no point is settled before the points after it are read. With `skip` (radians) a point that has more than one
    candidate may take none, at that cost, up to `run` such points in a row: the turn is then read across the gap,
    over the points that are taken, so a skip cannot hide a turn. Returns the index taken at each point, None where it is skipped; ties go to the
    earlier candidate and to the choice reached first."""
    m = len(candidates)
    C = [[tuple(float(v) for v in X) for X in options] for options in candidates]
    free = [skip is not None and len(options) > 1 for options in C]

    best = {}  # (t, k, the taken point before it, its candidate) -> (cost, the state before)
    for t in range(min(m, run + 1)):
        for k in range(len(C[t])):
            best[t, k, -1, -1] = (skip * t if t else 0.0, None)
        if not free[t]:
            break
    end, least = None, math.inf
    for t in range(m):
        for state in [s for s in best if s[0] == t]:
            cost, _ = best[state]
            _, k, tp, kp = state
            if m - 1 - t <= run and all(free[t + 1:]) and cost + (skip or 0.0) * (m - 1 - t) < least:
                end, least = state, cost + (skip or 0.0) * (m - 1 - t)
            for t2 in range(t + 1, min(m, t + run + 2)):
                for k2, X in enumerate(C[t2]):
                    total = cost + (skip * (t2 - t - 1) if t2 > t + 1 else 0.0) + (_bend(C[tp][kp], C[t][k], X) if tp >= 0 else 0.0)
                    if (t2, k2, t, k) not in best or total < best[t2, k2, t, k][0]:
                        best[t2, k2, t, k] = (total, state)
                if not free[t2]:
                    break
    taken = [None] * m
    while end is not None:
        taken[end[0]] = end[1]
        end = best[end][1]
    return taken


def pair(cam, frame, a, b, n=24, extend=0.2):
    """The crease that traced lines `a` and `b` (pixels) are the two mirror images of, on a part symmetric about its
    frame's x = 0. A point of `a` and its mirror on `b` lie on a line through the vanishing point of the frame's x
    axis; the pair is triangulated as one point seen by the camera and by the camera's mirror image, so each lifted
    point draws back onto both lines exactly. `b` is run on past its ends by `extend` of its length to find mirrors
    for the ends of `a`.

    Returns {"crease": [[x, y, z], ...] in the frame, x >= 0, in the order of `a`; "side": the side of the frame
    `a` is on, +1 or -1; "unmatched": points of `a` whose line to the vanishing point never meets `b`, left out;
    "ambiguous": points whose line meets `b` more than once; "skipped": the points of `a` (their indices among
    its n) that met `b` more than once and were given no crossing, left out}. Every crossing of such a line
    triangulates to a point that draws back onto both lines, so the drawing cannot say which is meant; the crease
    can: the crossings are chosen together, as the choice whose crease turns least in all (_smoothest). That is
    the true crease wherever every point's true crossing is among its crossings. Where one is not (the end of `a`
    mirrors the very end of `b`, and only the doubled strokes are met) every crossing of that point kinks the
    crease, and the point is skipped instead: a skip costs SKIP times the crease's median turn (the median of the
    choice with no skips, never under TURN), and only a point with a choice can be skipped. A lift that skips more
    than SHARE of the points it had crossings for is refused, and the choice never skips more than that in a row.

    The lift is as sure as the frame's turn to the camera: seen nearly along the mirror plane the two sight lines
    are nearly parallel, and a degree of turn moves the crease a long way in depth."""
    P = matrix(cam)
    F = np.asarray(frame, float)
    P1, P2 = P @ F, P @ F @ MIRROR
    vp = P1 @ np.array([1.0, 0, 0, 0])
    A, B = resampled(a, n), extended(b, extend)
    found = []
    for q in A:
        d = vp[:2] - vp[2] * q  # toward the vanishing point, wherever it is (at infinity too)
        s = (B - q) @ (np.array([-d[1], d[0]]) / np.linalg.norm(d))
        lifts = []
        for k in np.nonzero((s[:-1] < 0) != (s[1:] < 0))[0]:
            m = B[k] + s[k] / (s[k] - s[k + 1]) * (B[k + 1] - B[k])
            M = np.array([q[0] * P1[2] - P1[0], q[1] * P1[2] - P1[1], m[0] * P2[2] - P2[0], m[1] * P2[2] - P2[1]])
            X = np.linalg.svd(M)[2][-1]
            lifts.append(X[:3] / X[3])
        found.append(lifts)
    fold = lambda X: np.array([abs(X[0]), X[1], X[2]])  # noqa: E731
    at = [i for i, lifts in enumerate(found) if lifts]
    folded = [[fold(X) for X in found[i]] for i in at]
    taken = _smoothest(folded)
    if any(len(options) > 1 for options in folded) and len(at) > 2:
        whole = [folded[t][k] for t, k in enumerate(taken)]
        usual = float(np.median([_bend(*whole[t - 2:t + 1]) for t in range(2, len(whole))]))
        taken = _smoothest(folded, SKIP * max(usual, TURN), int(SHARE * len(at)))
    skipped = [i for i, k in zip(at, taken) if k is None]
    if len(skipped) > SHARE * len(at):
        raise ReferenceFitError(f"line b doubles back and {len(skipped)} of the {len(at)} points of line a that meet it have no crossing that fits the crease (points {skipped}; over {SHARE:g} of them is refused). Draw line b as one stroke that does not run beside itself")
    lifted = [found[i][k] for i, k in zip(at, taken) if k is not None]
    return {"crease": [[float(v) for v in fold(X)] for X in lifted], "side": 1 if sum(np.sign(X[0]) for X in lifted) >= 0 else -1,
            "ambiguous": sum(1 for lifts in found if len(lifts) > 1), "skipped": skipped, "unmatched": sum(1 for lifts in found if not lifts)}


def on_plane(cam, frame, line, point, normal, n=24):
    """A traced line (pixels) lifted onto the plane of the frame through `point` with `normal`: [[x, y, z], ...] in
    the frame."""
    F = np.asarray(frame, float)
    inv = np.linalg.inv(F)
    p0, nw = F[:3, :3] @ np.asarray(point, float) + F[:3, 3], np.asarray(normal, float) @ inv[:3, :3]
    return [[float(v) for v in inv[:3, :3] @ lift(cam, q, p0, nw) + inv[:3, 3]] for q in resampled(line, n)]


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


def cage_through(targets, rounds=30):
    """The cage column whose built crease (crease_run) passes through `targets` at its own points."""
    t = np.asarray(targets, float)
    c = t.copy()
    for _ in range(rounds):
        c += t - crease_run(c)[0::2]
    return c


def _off(points, line):
    """Per point, its distance to a polyline."""
    p, q = np.asarray(points, float), np.asarray(line, float)
    a, d = q[:-1], q[1:] - q[:-1]
    t = np.clip(((p[:, None] - a) * d).sum(2) / np.maximum((d * d).sum(1), 1e-18), 0, 1)
    return np.linalg.norm(a + t[:, :, None] * d - p[:, None], axis=2).min(1)


def drawn_off(cam, frame, points, line, n=200):
    """Mean distance, pixels, from where the camera draws a polyline of the frame to a traced line."""
    return float(_off(resampled(seen(cam, frame, points), n), line).mean())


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
