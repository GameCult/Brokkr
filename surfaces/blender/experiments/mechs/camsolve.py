"""The camera of a concept view, solved from marked points. Plain Python and numpy; no Blender, no Pillow.

A concept sheet draws a view through some camera nobody wrote down. Given points whose place in the world is known
(a build's joints, mechlib.joint_points) and where the sheet draws each (concepts.json "skeleton": the marked
joints), solve() finds the pinhole camera that draws them there: where it stands, how it is turned, and its focal
length, all at once (PnP with the focal length unknown), by Levenberg-Marquardt from a grid of starts round the
figure. With six or more points that are not all in one plane the answer is determined; in a view that is square-on
to a flat set of points (a rear view of a standing figure) distance and focal length trade against each other, and
solve() says so: "lens_range" is the span of lenses whose error is within a tenth of the best.

  world   x to the mech's right, y forward, z up, metres
  pixels  the sheet's, at the "unit" width the points were marked in; v down
  camera  looks down its own -z, y up (Blender's); "R" turns world to camera; "f" is in pixels; "c" is the
          principal point, at the middle of the view's box unless the model solves it (MODELS).
  misses  are weighed by a pseudo-Huber loss (SOFT pixels): a build poses some joints elsewhere than the concept
          does, and those should not turn the camera.

  solve(world, pixels, box, model="auto")    the camera, as a dict that goes to JSON
  project(cam, points)                       pixels of world points
  ray(cam, pixel)                            (origin, unit direction) of a pixel's line of sight, in the world
  lift(cam, pixel, plane_point, plane_normal)  where that line of sight meets a plane: a traced 2D point made 3D
  station(world, pixels, box, azimuth, eye, distance)   pan, tilt and focal length only, the camera's place given
  blender(cam, width)                        (matrix_world rows, lens, shift_x, shift_y, resolution) for a 36 mm
                                             sensor fitted to the frame's width, the frame being the view's box
  python camsolve.py <mech> <MECH_OUT>/<mech>/<mech>_skeleton.json   solves the hero and rear views, prints them

Used by seraph.py (the hero and rear renders stand at the solved cameras, so a pixel of the concept is the same
pixel of ours), fitshell.py (traced lines lifted and built creases projected) and compare.py (the scores)."""
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TORSO = tuple(k + s for k in ("shoulder", "elbow", "wrist") for s in ("_l", "_r"))   # a biped's joints that turn with its torso on the waist ring


def _rotation(yaw, pitch, roll):
    """World to camera for a camera whose line of sight is turned `yaw` about the world's z from looking along +y,
    pitched up by `pitch`, and rolled about its line of sight."""
    cy, sy, cp, sp, cr, sr = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch), math.cos(roll), math.sin(roll)
    look = np.array([-sy * cp, cy * cp, sp])
    right = np.array([cy, sy, 0.0])
    up = np.cross(right, look)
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


def lm(residual, p, rounds=80):
    """Levenberg-Marquardt on a residual function, its Jacobian by differences. Returns (p, residual)."""
    p = np.array(p, float)
    r = residual(p)
    lam = 1e-3
    for _ in range(rounds):
        J = np.empty((len(r), len(p)))
        for k in range(len(p)):
            h = 1e-6 * max(1.0, abs(p[k]))
            q = p.copy()
            q[k] += h
            J[:, k] = (residual(q) - r) / h
        A, g = J.T @ J, J.T @ r
        for _ in range(12):
            try:
                step = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-12), -g)
            except np.linalg.LinAlgError:
                lam *= 10
                continue
            r2 = residual(p + step)
            if r2 @ r2 < r @ r:
                gain = (r @ r - r2 @ r2) / max(r @ r, 1e-30)
                p, r, lam = p + step, r2, lam / 3
                break
            lam *= 4
        else:
            break
        if gain < 1e-12:
            break
    return p, r


SOFT = 10.0   # pixels at the marked unit: about the error of a joint marked by hand; a joint the build poses elsewhere than the concept misses by several times that
MODELS = {"upright": (), "rolled": ("roll",), "free": ("roll", "centre"), "square": ("square",)}   # what a model solves beyond place, yaw, pitch and focal length; "square" holds the yaw instead, looking along the world's y


def _fit(W, P, c0, model, f_fixed=None, near=None, turned=None, pivot=(0.0, 0.0)):
    """The best camera of a model over a grid of starts, or from the one start `near` (the parameter vector of a
    solve of nearly the same points): (rms pixels, parameter vector, camera, the points as solved). `turned` marks
    the points that turn together about the vertical through `pivot` (x, y) by one more unknown angle."""
    extra = MODELS[model]
    turned = np.zeros(len(W), bool) if turned is None else np.asarray(turned, bool)
    twist = bool(turned.any())
    centre, size = W.mean(0), np.ptp(W, axis=0).max()
    px = np.ptp(P, axis=0).max()

    def split(p):
        p = list(p)
        C, yaw, pitch = p[:3], p[3], p[4]
        del p[:5]
        if "square" in extra:
            yaw = math.pi * round(yaw0 / math.pi)
        roll = p.pop(0) if "roll" in extra else 0.0
        f = f_fixed if f_fixed is not None else math.exp(max(-30.0, min(30.0, p.pop(0))))   # a trial step can run the lens off to infinity: clamp it, the step is then refused
        c = [p.pop(0), p.pop(0)] if "centre" in extra else c0
        return {"C": np.array(C), "R": _rotation(yaw, pitch, roll), "f": f, "c": np.array(c, float)}, (p.pop(0) if twist else 0.0)

    yaw0 = math.pi if near is None else near[3]

    def moved(angle):
        X = W.copy()
        if twist:
            c, s = math.cos(angle), math.sin(angle)
            d = W[turned, :2] - np.array(pivot)
            X[turned, 0], X[turned, 1] = pivot[0] + c * d[:, 0] - s * d[:, 1], pivot[1] + s * d[:, 0] + c * d[:, 1]
        return X

    def residual(p):
        cam, angle = split(p)
        r = project(cam, moved(angle)) - P
        n = np.maximum(np.hypot(r[:, 0], r[:, 1]), 1e-9)                       # pseudo-Huber: a miss far past SOFT pixels pulls as its distance, not its square
        return (r * (np.sqrt(2 * SOFT * SOFT * (np.sqrt(1 + (n / SOFT) ** 2) - 1)) / n)[:, None]).ravel()
    starts = []
    if near is not None:
        starts.append(near)
    else:
        for az in ((0, 180) if "square" in extra else range(-180, 180, 45)):
            for dist in (1.5, 6.0):
                a = math.radians(az)
                d = dist * size
                starts.append([centre[0] - d * math.sin(a), centre[1] + d * math.cos(a), centre[2], a + math.pi, 0.0] + [0.0] * ("roll" in extra) + ([] if f_fixed is not None else [math.log(px * d / size)])
                              + (list(c0) if "centre" in extra else []) + [0.0] * twist)
    best = None
    for start in starts:
        yaw0 = start[3]
        p, r = lm(residual, start)
        p[3] = yaw0 if "square" in extra else p[3]
        if best is None or r @ r < best[0] - 1e-9:
            best = (float(r @ r), p)
    cam, angle = split(best[1])
    miss = project(cam, moved(angle)) - P
    return math.sqrt((miss * miss).sum() / len(W)), best[1], cam, moved(angle), angle


def _left_out(W, P, c0, model, near, turned, pivot):
    """Leave-one-out: each point predicted by the camera solved without it; the rms of those misses, pixels."""
    miss = []
    for k in range(len(W)):
        keep = np.arange(len(W)) != k
        start = near if turned[keep].any() or not turned.any() else near[:-1]
        _, _, cam, _, angle = _fit(W[keep], P[keep], c0, model, near=start, turned=turned[keep], pivot=pivot)
        one = _turn(W[k], angle, pivot) if turned[k] else W[k]
        miss.append(np.linalg.norm(project(cam, one[None])[0] - P[k]))
    return float(np.sqrt(np.mean(np.square(miss))))


def _turn(point, angle, pivot):
    c, s = math.cos(angle), math.sin(angle)
    x, y = point[0] - pivot[0], point[1] - pivot[1]
    return np.array([pivot[0] + c * x - s * y, pivot[1] + s * x + c * y, point[2]])


def solve(world, pixels, box, model="auto", unit=None, height_px=None, turned=(), pivot=(0.0, 0.0)):
    """world {name: [x, y, z]}, pixels {name: [u, v]}: the camera that draws the names both hold. `box` is the
    view's box on the sheet [u0, v0, u1, v1]. `model` is one of MODELS: "upright" holds the camera level and its
    centre at the middle of the box, "rolled" lets it roll, "free" solves the centre too (a view cropped off-axis);
    "auto" takes whichever of those predicts left-out points best, since a freer model always fits the marked ones
    closer. "square" is for a view the sheet draws square-on from far off (a rear elevation): there the points lie
    nearly in one plane across the line of sight, a turn of the camera and a narrower figure draw the same picture,
    and the solve would spend the turn on the build's error in width; so the camera looks straight along y.
    `turned` names points that turn as one about the vertical through `pivot` (a torso on its waist ring): the
    angle is solved with the camera, and "twist" is how far they turn from where they were given.
    Returns {"C", "R", "f", "c", "box", "unit", "names", "rms" (pixels, per point), "rms_h" (of `height_px`, the
    figure's height in the view), "worst" (name, pixels), "left_out" (the leave-one-out rms), "model", "tried",
    "lens" (mm, on a 36 mm sensor across the box's width), "lens_range" (the lenses whose error is within a tenth of
    the best), "azimuth", "elevation" (degrees: where the camera stands round the points' middle, as mechlib.shot
    counts them), "distance", "roll", "twist" (degrees), "residuals" {name: [du, dv]}}."""
    names = [k for k in pixels if k in world]
    if len(names) < 6:
        raise ValueError(f"camsolve: {len(names)} points; six are needed")
    W, P = np.array([world[k] for k in names], float), np.array([pixels[k] for k in names], float)
    T = np.array([k in turned for k in names])
    c0 = [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2]
    tried = {}
    for m in (("upright", "rolled", "free") if model == "auto" else (model,)):
        rms, p, cam, X, angle = _fit(W, P, c0, m, turned=T, pivot=pivot)
        tried[m] = (rms, p, cam, X, angle, _left_out(W, P, c0, m, p, T, pivot))
    kind = min(tried, key=lambda k: tried[k][5])
    rms, p, cam, X, angle, left = tried[kind]
    width = box[2] - box[0]
    lens = lambda f: f * 36.0 / width  # noqa: E731
    span, at = [cam["f"]], 5 + ("roll" in MODELS[kind])
    for way in (-1, 1):                             # walk the lens out each way from the best, each solve started at the last
        q = np.delete(p, at)
        for step in range(1, 21):
            f = cam["f"] * math.exp(0.1 * way * step)
            r_f, q = _fit(W, P, c0, kind, f_fixed=f, near=q, turned=T, pivot=pivot)[:2]
            if r_f > 1.1 * rms + 1e-9:
                break
            span.append(f)
    off = cam["C"] - X.mean(0)
    res = project(cam, X) - P
    worst = int(np.argmax(np.linalg.norm(res, axis=1)))
    return {"C": [float(v) for v in cam["C"]], "R": [[float(v) for v in row] for row in cam["R"]], "f": float(cam["f"]), "c": [float(v) for v in cam["c"]],
            "box": list(box), "unit": unit, "names": names, "rms": float(rms), "rms_h": float(rms / height_px) if height_px else None,
            "median": float(np.median(np.linalg.norm(res, axis=1))), "worst": [names[worst], float(np.linalg.norm(res[worst]))], "left_out": left, "model": kind,
            "tried": {k: {"rms": float(v[0]), "left_out": v[5], "lens": float(lens(v[2]["f"]))} for k, v in tried.items()},
            "lens": float(lens(cam["f"])), "lens_range": [float(lens(min(span))), float(lens(max(span)))],
            "azimuth": float(math.degrees(math.atan2(-off[0], off[1]))), "elevation": float(math.degrees(math.atan2(off[2], math.hypot(off[0], off[1])))),
            "distance": float(np.linalg.norm(off)), "roll": float(math.degrees(p[5])) if "roll" in MODELS[kind] else 0.0, "twist": float(math.degrees(angle)),
            "residuals": {k: [float(v) for v in r] for k, r in zip(names, res)}, "solved": {k: [float(v) for v in x] for k, x in zip(names, X)}}


def station(world, pixels, box, azimuth, eye, distance, unit=None, height_px=None, about=(0.0, 0.0)):
    """The camera of a view whose marked points cannot place it: a biped's joints seen from in front lie nearly in
    one plane and are the same either side of the middle, so neither how far round the camera stands nor how near
    moves them much, and solve() wanders (BREAKER's hero: 90 m off and under the ground). Here the caller gives the
    station (degrees round to the mech's left of straight ahead, eye height, distance from the vertical through
    `about`), read from the view's perspective cues, and only pan, tilt and focal length are solved from the
    points. Returns solve()'s dict, model "station"."""
    names = [k for k in pixels if k in world]
    W, P = np.array([world[k] for k in names], float), np.array([pixels[k] for k in names], float)
    a = math.radians(azimuth)
    C = np.array([about[0] - distance * math.sin(a), about[1] + distance * math.cos(a), eye])
    c0 = np.array([(box[0] + box[2]) / 2, (box[1] + box[3]) / 2])

    def cam_of(p):
        return {"C": C, "R": _rotation(p[0], p[1], 0.0), "f": math.exp(p[2]), "c": c0}
    mid = W.mean(0)
    start = [a + math.pi, math.atan2(mid[2] - eye, distance), math.log(np.ptp(P, axis=0).max() * distance / np.ptp(W, axis=0).max())]
    p, _ = lm(lambda q: (project(cam_of(q), W) - P).ravel(), start, rounds=200)
    cam = cam_of(p)
    res = project(cam, W) - P
    rms = math.sqrt((res * res).sum() / len(W))
    worst = int(np.argmax(np.linalg.norm(res, axis=1)))
    off = C - mid
    lens = cam["f"] * 36.0 / (box[2] - box[0])
    return {"C": [float(v) for v in C], "R": [[float(v) for v in row] for row in cam["R"]], "f": float(cam["f"]), "c": [float(v) for v in c0], "box": list(box), "unit": unit, "names": names,
            "rms": float(rms), "rms_h": float(rms / height_px) if height_px else None, "median": float(np.median(np.linalg.norm(res, axis=1))), "worst": [names[worst], float(np.linalg.norm(res[worst]))],
            "left_out": float("nan"), "model": "station", "tried": {"station": {"rms": float(rms), "left_out": float("nan"), "lens": float(lens)}}, "lens": float(lens), "lens_range": [float(lens), float(lens)],
            "azimuth": float(math.degrees(math.atan2(-off[0], off[1]))), "elevation": float(math.degrees(math.atan2(off[2], math.hypot(off[0], off[1])))), "distance": float(np.linalg.norm(off)),
            "roll": 0.0, "twist": 0.0, "pitch": float(math.degrees(p[1])), "residuals": {k: [float(v) for v in r] for k, r in zip(names, res)}, "solved": {k: [float(v) for v in x] for k, x in zip(names, W)}}


def blender(cam, width):
    """What a Blender camera takes to be this one, the frame being the view's box at `width` pixels across:
    (matrix_world as rows, lens mm, shift_x, shift_y, (width, height)); the sensor is 36 mm, fitted HORIZONTAL."""
    R, C = np.asarray(cam["R"], float), np.asarray(cam["C"], float)
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = R.T, C
    u0, v0, u1, v1 = cam["box"]
    w, h = u1 - u0, v1 - v0
    return ([[float(v) for v in row] for row in M], cam["f"] * 36.0 / w, ((u0 + u1) / 2 - cam["c"][0]) / w, (cam["c"][1] - (v0 + v1) / 2) / w, (int(width), int(round(width * h / w))))


def in_frame(cam, pixels, width):
    """Sheet pixels as pixels of the frame blender() renders at `width`."""
    k = width / (cam["box"][2] - cam["box"][0])
    return (np.asarray(pixels, float) - np.array(cam["box"][:2], float)) * k


def views(mech, built, turned=TORSO):
    """The hero and rear cameras of concepts.json[mech] against a build's joints (`built`: <mech>_skeleton.json's
    "world"). {"hero": camera, "rear": camera}."""
    sk = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))[mech]["skeleton"]
    out = {}
    for tag, view in sk["views"].items():
        square = tag in ("rear", "front")
        out[tag] = solve(built, view["joints"], view["box"], model="square" if square else "auto", unit=sk["unit"], height_px=view["ground"] - view["top"], turned=() if square else turned, pivot=built["waist"][:2])
    return out


def report(tag, cam):
    lines = [f"CAMERA {tag}: {len(cam['names'])} points; rms {cam['rms']:.1f} px ({100 * cam['rms_h']:.2f}% of the figure's height), median {cam['median']:.1f} px, worst {cam['worst'][0]} {cam['worst'][1]:.1f} px; left-out rms {cam['left_out']:.1f} px",
             f"  lens {cam['lens']:.0f} mm (within a tenth of the best error: {cam['lens_range'][0]:.0f} to {cam['lens_range'][1]:.0f} mm); azimuth {cam['azimuth']:.1f}, elevation {cam['elevation']:.1f}, {cam['distance']:.1f} m off; eye {cam['C'][2]:.2f} m up; model {cam['model']}: roll {cam['roll']:.1f}, centre ({cam['c'][0]:.0f}, {cam['c'][1]:.0f}); the torso turned {cam['twist']:+.1f} degrees from the build's",
             "  " + "; ".join(f"{k}: rms {v['rms']:.1f}, left-out {v['left_out']:.1f}, lens {v['lens']:.0f}" for k, v in cam["tried"].items())]
    return lines


if __name__ == "__main__":
    cams = views(sys.argv[1], json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))["world"])
    for tag, cam in cams.items():
        print("\n".join(report(tag, cam)))
        for k, (du, dv) in cam["residuals"].items():
            print(f"    {k:11s} {du:+6.1f} {dv:+6.1f}")
