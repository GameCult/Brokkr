"""CHIMERA's skeleton and cameras from sheet 34's five views. Plain Python and numpy; no Blender.

The sheet draws a front, a rear, a right and a left elevation and a hero view. The four elevations are near enough
orthographic that a joint's place follows from them directly: across and up from the front and rear views, depth
and up from the side views (triangulate()). The cameras are then solved against those places (camsolve.solve, the
elevations square-on), the places are moved to where the four elevation cameras together draw them best (refine()),
and the cameras are solved again. The muzzle is left out of all of that: the cannon turns on its one axis, and
each view draws it at its own elevation (elevation()). The hero camera is solved last, against the refined places,
with the cannon's elevation in that view as one more unknown (hero()): the muzzle stays on its circle about the
shoulder's pivot, in the pivot's fore-and-aft plane, and the elevation that lets the camera fit best is the hero
view's pose. The hero's legs stand wider than the elevations' and camsolve's soft loss lets them miss. The torso is
not allowed a turn: solved with one, it took 27 degrees to bring the muzzle in, which the cannon's own axis does
better (rms 26 px against 33).

World: x to the mech's right, y forward, z up, metres; the origin on the ground under the middle of the hip axis.

  python chimera_cameras.py        writes chimera_cameras.json: {"world": {joint: [x, y, z]}, "views": {tag: camera},
                                   "cannon": {"reach": metres, "elevation": {view: degrees}}} and prints the report
  world() / cameras()              read it back
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

import camsolve

HERE = Path(__file__).resolve().parent
OUT = HERE / "chimera_cameras.json"
LENS = 600.0     # the elevations' lens, held: the sheet draws them orthographically (solved free, they take 40 to 3000 mm at the same error)
ELEVATIONS = ("front", "rear", "right", "left")
# across (x) per pixel to the image's right, depth (y) per pixel to the image's right
SENSE = {"front": (-1, 0), "rear": (1, 0), "right": (0, 1), "left": (0, -1)}


def spec():
    return json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["chimera"]["skeleton"]


def triangulate(sk):
    """{joint: [x, y, z]} from the four elevations taken as orthographic, each scaled by its own figure height."""
    est = {}
    for tag in ELEVATIONS:
        v = sk["views"][tag]
        s = sk["height_m"] / (v["ground"] - v["top"])
        j = v["joints"]
        sx, sy = SENSE[tag]
        if sx:
            u0 = (j["hip_l"][0] + j["hip_r"][0]) / 2
        else:
            u0 = j["hip_r" if tag == "right" else "hip_l"][0]
        for k, (u, w) in j.items():
            e = est.setdefault(k, {"x": [], "y": [], "z": []})
            e["z"].append((v["ground"] - w) * s)
            if sx:
                e["x"].append(sx * (u - u0) * s)
            else:
                e["y"].append(sy * (u - u0) * s)
    out = {}
    for k, e in est.items():
        side = -1.0 if k.endswith("_l") else 1.0
        x = float(np.mean(e["x"])) if e["x"] else None
        y = float(np.mean(e["y"])) if e["y"] else None
        out[k] = [x, y, float(np.mean(e["z"]))]
    # a joint one pair of views does not draw takes its mirror's value (depth), or the middle (across)
    for k, p in out.items():
        twin = out.get(k[:-1] + ("r" if k.endswith("_l") else "l")) if k[-2:] in ("_l", "_r") else None
        if p[1] is None:
            p[1] = twin[1] if twin and twin[1] is not None else 0.0
        if p[0] is None:
            p[0] = -twin[0] if twin and twin[0] is not None else 0.0
    return out


def solve_views(sk, world, tags, model=None):
    out = {}
    for tag in tags:
        v = sk["views"][tag]
        square = tag in ELEVATIONS
        marks = {k: p for k, p in v["joints"].items() if not (square and k == "muzzle")}
        out[tag] = camsolve.solve(world, marks, v["box"], model=model or ("square" if square else "auto"), unit=sk["unit"], height_px=v["ground"] - v["top"],
                                  pivot=world["waist"][:2], horizon=v.get("horizon"), lens=LENS if square else None)
    return out


def aimed(world, reach, degrees):
    """The world with the muzzle at an elevation: on its circle about the right shoulder's pivot."""
    a, s = math.radians(degrees), np.array(world["shoulder_r"], float)
    return {**world, "muzzle": [float(c) for c in s + reach * np.array([0.0, math.cos(a), math.sin(a)])]}


def hero(sk, world, reach):
    """(camera, the cannon's elevation in the hero view): a golden-section search of the elevation, the camera solved
    at each (upright), then solved once more at the best with the model left open."""
    cost = lambda e: solve_views(sk, aimed(world, reach, e), ("hero",), model="upright")["hero"]["rms"]  # noqa: E731
    lo, hi, g = -60.0, -25.0, (math.sqrt(5) - 1) / 2
    a, b = hi - g * (hi - lo), lo + g * (hi - lo)
    fa, fb = cost(a), cost(b)
    while hi - lo > 1.0:
        if fa < fb:
            hi, b, fb = b, a, fa
            a = hi - g * (hi - lo)
            fa = cost(a)
        else:
            lo, a, fa = a, b, fb
            b = lo + g * (hi - lo)
            fb = cost(b)
    e = (lo + hi) / 2
    return solve_views(sk, aimed(world, reach, e), ("hero",))["hero"], e


def refine(sk, world, cams):
    """Each joint moved to where the elevation cameras that draw it agree best (two or more views), held near
    where it was triangulated (0.5 m weighs as 1 px) so a depth one view alone gives does not drift."""
    out = {}
    for k, p0 in world.items():
        seen = [(cams[t], sk["views"][t]["joints"][k]) for t in ELEVATIONS if k in sk["views"][t]["joints"]]
        p0 = np.array(p0, float)

        def residual(p):
            r = [camsolve.project(c, [p])[0] - np.array(q, float) for c, q in seen]
            return np.concatenate(r + [(p - p0) * 2.0])
        p, _ = camsolve.lm(residual, p0)
        out[k] = [float(c) for c in p]
    return out


def elevation(world, pixel, cam, reach=None):
    """The cannon's elevation in a view, degrees, and its reach (pivot to muzzle). A side view gives both: the muzzle
    is where the view's sight line meets the pivot's fore-and-aft plane. A front or rear view sees that plane edge-on
    and gives the muzzle's height alone, so it takes the side view's `reach`."""
    s = np.array(world["shoulder_r"], float)
    if reach is None:
        m = camsolve.lift(cam, pixel, s, (1.0, 0.0, 0.0))
        return float(math.degrees(math.atan2(m[2] - s[2], m[1] - s[1]))), float(np.linalg.norm(m - s))
    e = -30.0
    for _ in range(8):
        m = camsolve.lift(cam, pixel, s + (0.0, reach * math.cos(math.radians(e)), 0.0), (0.0, 1.0, 0.0))
        e = math.degrees(math.asin(max(-1.0, min(1.0, (m[2] - s[2]) / reach))))
    return float(e), float(reach)


def main():
    sk = spec()
    world = triangulate(sk)
    cams = solve_views(sk, world, ELEVATIONS)
    for _ in range(3):
        world = refine(sk, world, cams)
        cams = solve_views(sk, world, ELEVATIONS)
    elev = {"right": elevation(world, sk["views"]["right"]["joints"]["muzzle"], cams["right"])}
    reach = elev["right"][1]
    for t in ("front", "rear"):
        elev[t] = elevation(world, sk["views"][t]["joints"]["muzzle"], cams[t], reach)
    cams["hero"], e = hero(sk, world, reach)
    elev["hero"] = (e, reach)
    world = aimed(world, reach, elev["right"][0])        # the standing pose is the side view's
    OUT.write_text(json.dumps({"world": world, "views": cams, "cannon": {"reach": reach, "elevation": {t: e[0] for t, e in elev.items()}}}, indent=1) + chr(10), encoding="utf-8")
    for k, p in world.items():
        print(f"  {k:13s} x {p[0]:6.2f}  y {p[1]:6.2f}  z {p[2]:6.2f}")
    for tag, cam in cams.items():
        print("\n".join(camsolve.report(tag, cam)))
    print("CANNON elevation, reach:", {t: (round(a, 1), round(r, 2)) for t, (a, r) in elev.items()})


def world():
    return json.loads(OUT.read_text(encoding="utf-8"))["world"]


def cameras():
    return json.loads(OUT.read_text(encoding="utf-8"))["views"]


def cannon():
    return json.loads(OUT.read_text(encoding="utf-8"))["cannon"]


if __name__ == "__main__":
    sys.exit(main())
