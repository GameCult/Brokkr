"""A skeleton in three dimensions from a concept sheet's elevations, and a pose lifted from a perspective view.
Plain Python and numpy; no Blender. skeleton.py reads one rear view and gives no depth; this reads front, rear and
side together, so every joint has a depth, and the spine's stoop and the knees' set are the concept's, not a guess.

  three_view(name)                 {joint: [x, y, z]} metres, the standing pose: x to the mech's right, y forward, z
                                   up, origin on the ground under the middle of the hip axis. Heights are the mean
                                   of the views that mark the joint; x is from front and rear; y from the side
                                   view, which marks one side (the other side takes the same depth).
  spread(name)                     how far the views disagree on each joint's height, metres: the sheet's own error
  posed(stand, cam, pixels, near)  the standing pose with its arms moved onto a perspective view's marks: the trunk
                                   and legs stay, each arm joint goes to the point of its mark's line of sight
                                   that keeps its segment's length (a ray and a sphere; `near` picks the crossing
                                   toward the camera or away).
  hero_camera(stand, view, trunk)  the camera of a view whose figure is posed apart: solved on the trunk's joints,
                                   which a pose does not move, at the lens where posed() falls nearest every
                                   mark (a trunk alone leaves lens and distance trading)
  python skel3d.py <name>          prints the standing pose and the spread

Joints are marked by hand (concepts.json "skeleton"), to about 3 px on an elevation 370 px tall: 35 mm on R-3."""
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CHAINS = {"knee": "hip", "ankle": "knee", "toe": "ankle", "elbow": "shoulder", "wrist": "elbow"}


def spec(name):
    return json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))[name]["skeleton"]


def _elevations(name):
    s = spec(name)
    H, V = s["height_m"], s["views"]
    k = {tag: H / (V[tag]["ground"] - V[tag]["top"]) for tag in ("front", "rear", "side")}
    xs, ys, zs = {}, {}, {}
    for tag, sign in (("front", -1.0), ("rear", 1.0)):                 # a front view draws the mech's right on the image's left
        J = V[tag]["joints"]
        u0 = (J["hip_l"][0] + J["hip_r"][0]) / 2
        for name_, (u, v) in J.items():
            xs.setdefault(name_, []).append(sign * (u - u0) * k[tag])
            zs.setdefault(name_, []).append((V[tag]["ground"] - v) * k[tag])
    J = V["side"]["joints"]
    for name_, (u, v) in J.items():                                    # the side view faces the image's right
        ys[name_] = (u - J["hip_r"][0]) * k["side"]
        zs.setdefault(name_, []).append((V["side"]["ground"] - v) * k["side"])
    return xs, ys, zs


def three_view(name):
    xs, ys, zs = _elevations(name)
    out = {}
    for j in xs:
        base, side = (j[:-2], j[-2:]) if j[-2:] in ("_l", "_r") else (j, "")
        twin = base + ("_l" if side == "_r" else "_r") if side else None
        x = float(np.mean(xs[j]))
        z = float(np.mean(zs[j] + (zs.get(twin, []) if twin else [])))            # a standing figure's two sides share a height
        if twin:
            x = math.copysign((abs(x) + abs(float(np.mean(xs[twin])))) / 2, x)   # and a half-span
        y = ys.get(j, ys.get(base + "_r", ys.get(base + "_l", 0.0)))
        out[j] = [0.0 if not side else x, float(y), z]
    return out


def spread(name):
    _, _, zs = _elevations(name)
    return {j: float(max(v) - min(v)) for j, v in zs.items() if len(v) > 1}


def _ray(cam, pixel):
    d = np.array([(pixel[0] - cam["c"][0]) / cam["f"], -(pixel[1] - cam["c"][1]) / cam["f"], -1.0]) @ np.asarray(cam["R"], float)
    return np.asarray(cam["C"], float), d / np.linalg.norm(d)


def posed(stand, cam, pixels, near):
    """The standing pose with its arms moved onto a view's marks: an elbow or wrist goes to the point of its mark's
    line of sight that keeps its segment's length; `near` is {joint: True for the crossing nearer the camera}. The
    legs stand as they stood. (Lifting R-3's hero legs was tried two ways and removed: free, the left foot crossed
    the centre line; held to a fore-and-aft swing with the feet down, both feet went 0.3 m behind the hips. The
    hero view draws the legs about 15 px longer than the elevations do, and a rigid pose cannot follow that.)"""
    out = {k: np.array(v, float) for k, v in stand.items()}
    L = {j: np.linalg.norm(out[j] - out[CHAINS[j[:-2]] + j[-2:]]) for j in out if j[:-2] in CHAINS}

    def on_sphere(j, parent):
        o, d = _ray(cam, pixels[j])
        b = d @ (o - parent)
        disc = b * b - ((o - parent) @ (o - parent) - L[j] ** 2)
        t = -b + (-1 if near.get(j, True) else 1) * math.sqrt(max(disc, 0.0))
        p = o + t * d
        return parent + (p - parent) * (L[j] / max(np.linalg.norm(p - parent), 1e-9))

    for side in ("_l", "_r"):
        for base in ("elbow", "wrist"):
            j, parent = base + side, CHAINS[base] + side
            if j not in out:
                continue
            was = np.array(stand[j], float) - np.array(stand[parent], float)
            out[j] = on_sphere(j, out[parent]) if j in pixels else out[parent] + was
    return {k: [float(c) for c in v] for k, v in out.items()}


TRUNK = ("head", "neck", "shoulder_l", "shoulder_r", "waist", "hip_l", "hip_r")
NEAR = {"elbow_l": False, "elbow_r": False, "wrist_l": True, "wrist_r": True}


def miss(cam, pose, pixels):
    """The rms distance, pixels, between a pose's joints as the camera draws them and their marks."""
    import camsolve
    names = [k for k in pixels if k in pose]
    d = camsolve.project(cam, [pose[k] for k in names]) - np.array([pixels[k] for k in names], float)
    return float(np.sqrt((d ** 2).sum(1).mean())), {k: [float(c) for c in v] for k, v in zip(names, d)}


def hero_camera(stand, view, unit, trunk=TRUNK, near=NEAR, model="upright", lenses=None):
    """(camera, pose, [(lens mm, trunk rms px, whole-figure rms px)]) of a perspective view of the figure posed
    apart: the trunk's camera at the lens where the posed figure falls nearest every mark."""
    import camsolve
    width = view["box"][2] - view["box"][0]
    world = {k: stand[k] for k in trunk}
    best, scan = None, []
    for lens in (lenses or [28 * 1.15 ** i for i in range(22)]):
        cam = camsolve.solve(world, view["joints"], view["box"], model=model, unit=unit, height_px=view["ground"] - view["top"], focal=lens * width / 36.0)
        pose = posed(stand, cam, view["joints"], near)
        rms = miss(cam, pose, view["joints"])[0]
        scan.append((lens, cam["rms"], rms))
        if best is None or rms < best[0]:
            best = (rms, cam, pose)
    cam = dict(best[1], rms=best[0], names=list(view["joints"]), residuals=miss(best[1], best[2], view["joints"])[1], trunk_rms=best[1]["rms"])
    return cam, best[2], scan


if __name__ == "__main__":
    J, S = three_view(sys.argv[1]), spread(sys.argv[1])
    for k, (x, y, z) in J.items():
        print(f"  {k:11s} x {x:6.2f}  y {y:6.2f}  z {z:5.2f}   views disagree on height by {S.get(k, 0.0):.2f} m")
    for j in J:
        if j[:-2] in CHAINS and j.endswith("_r"):
            print(f"  {CHAINS[j[:-2]]}-{j[:-2]}: {math.dist(J[j], J[CHAINS[j[:-2]] + '_r']):.2f} m")
