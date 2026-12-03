"""WYVERN's hero camera, solved together with the wings' pose. Plain Python and numpy; no Blender.

The first pass could not solve this camera: a standing figure's joints lie near one plane, so the lens and the
azimuth stayed open (30 px flat from -10 to +10 degrees), and its wings, posed by eye, missed their marks by 41 to
207 px. Here the wings decide it. Each wing is one rigid plate hung on a bearing, the two are mirror images, and a
mirrored pair seen in one picture is two views of one thing: the unknowns are the camera (azimuth, distance, pitch,
eye height, the principal point's u) and one wing (the bearing's depth, its droop about the bearing, its sweep at
the spread hinge, the leading edge's length, the tip's chord, how far out the muzzle stands), fitted to 17 marks
(concepts.json, wyvern.hero_solve) and the marked horizon by brokkr_reference's Levenberg-Marquardt. The lens is
held at each of a few values and the horizon chooses: the soldiers' heads put it at v 510, which 35 mm gives.

  python wyvern_hero.py            prints the scan over lenses and bearing toe, writes the hero camera into
                                   wyvern_cameras.json with the solved wing ("solved": pose, sizes, residuals)

What it found: the leading edge runs out, forward and down, (0.58, 0.49, -0.66): the hero's wings are swept
FORWARD, toward the camera, 4 m at the tip, which is why they fill the picture. The front and rear elevations agree
with the hero in x and z (tip 6.4 m out and 4.6 m up against 7.1 and 4.2) and say nothing of y; the side elevation
draws the wing swept 5 m AFT. The sheet disagrees with itself; the hero is favoured (the second pass's brief)."""
import importlib.util
import json
import math
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import camsolve  # noqa: E402

SURFACE = Path(os.environ["BROKKR_SURFACE"]) if os.environ.get("BROKKR_SURFACE") else HERE.parents[1]
_spec = importlib.util.spec_from_file_location("reference_core", SURFACE / "brokkr_reference" / "core.py")
RC = importlib.util.module_from_spec(_spec)
sys.modules["reference_core"] = RC
_spec.loader.exec_module(RC)

SPEC = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["wyvern"]
P, HZ = SPEC["hero_solve"]["marks"], SPEC["hero_solve"]["horizon"]
BOX = SPEC["skeleton"]["views"]["hero"]["box"]
NAMES = list(P)
# what the front elevation fixes, in metres (11 m tall): half-spans and heights of the rigid points
ROOT_X, ROOT_Z = 1.68, 9.75
RIGID = {"hip": (1.06, 0.0, 5.9), "waist": (0.0, 0.0, 6.34), "head_top": (0.0, 0.2, 11.0)}
SHOULDER, PROJECTOR_Z = (1.73, 8.67), 7.86


def wing(w):
    """One wing's marked points, right side, from (bearing depth, tilt, toe, droop, sweep, leading edge, tip chord,
    muzzle, lead_in along and above the root)."""
    ry, tilt, toe, b, s, L, c1, Lg, l0, h0 = w
    a = np.array([math.sin(toe) * math.cos(tilt), -math.cos(toe) * math.cos(tilt), -math.sin(tilt)])
    out = np.array([1.0, 0, 0])
    out = out - a * (out @ a)
    out /= np.linalg.norm(out)
    down = np.cross(a, out)
    down = -down if down[2] > 0 else down
    e = out * math.cos(b) + down * math.sin(b)
    u = e * math.cos(s) + a * math.sin(s)
    pin = np.cross(a, e)
    pin = -pin if pin[2] < 0 else pin
    root = np.array([ROOT_X, ry, ROOT_Z])
    li = root + u * l0 + pin * h0
    lt = li + u * L
    return {"wing_root": root, "lead_in": li, "lead_tip": lt, "trail_tip": lt - pin * c1, "muzzle": li + u * Lg + pin * 0.3}, u, pin


def world(q):
    sy, py = q[0], q[1]
    W = {"shoulder_r": [SHOULDER[0], sy, SHOULDER[1]], "shoulder_l": [-SHOULDER[0], sy, SHOULDER[1]], "hip_r": list(RIGID["hip"]), "hip_l": [-RIGID["hip"][0], 0, RIGID["hip"][2]], "waist": list(RIGID["waist"]),
         "head_top": list(RIGID["head_top"]), "projector": [0, py, PROJECTOR_Z]}
    for k, v in wing(q[2:])[0].items():
        W[k + "_r"], W[k + "_l"] = list(v), [-v[0], v[1], v[2]]
    return W


def cam_of(c, lens):
    az, d, pitch, eye, cx = c
    a = math.radians(az)
    return {"C": [-d * math.sin(a), d * math.cos(a), eye], "R": camsolve._rotation(a + math.pi, pitch, 0.0).tolist(), "f": lens * (BOX[2] - BOX[0]) / 36.0, "c": [(BOX[0] + BOX[2]) / 2 + cx, (BOX[1] + BOX[3]) / 2], "box": list(BOX)}


def residual(p, lens):
    cam, W = cam_of(p[:5], lens), world(p[5:])
    r = (camsolve.project(cam, [W[k] for k in NAMES]) - np.array([P[k] for k in NAMES])).ravel()
    # the horizon, and weak priors (5 px a metre) on the three depths the marks decide least: bearing, shoulder, projector
    return np.concatenate([r, [0.5 * (camsolve.horizon_v(cam) - HZ), 5 * (p[7] + 0.6), 5 * (p[5] - 0.3), 5 * (p[6] - 1.2)]])


def solve(lens, toe=None, tilt=0.0):
    lo = [-80, 3, -1.2, 0.3, -150, -3, -3, -3, -0.2, -0.9, 0.1, -1.4, 4, 0.8, 3, 0, -1]
    hi = [80, 400, 1.2, 12, 150, 3, 3, 1.5, 0.9, 0.9, 1.4, 1.4, 12, 4, 12, 2, 2]
    if toe is not None:
        lo[8], hi[8], lo[9], hi[9] = math.radians(tilt), math.radians(tilt) + 1e-9, math.radians(toe), math.radians(toe) + 1e-9
    best = None
    for az in (0, 15, 30):
        for s0 in (-0.5, 0.3):
            x, _ = RC.lm(lambda p: residual(p, lens), [az, 16 * lens / 35, -0.2, 1.6, 0, 0.3, 1.2, -0.6, 0.0, 0.0, 0.8, s0, 7.5, 1.6, 7.0, 0.8, 0.3], lo, hi, rounds=400)
            r = residual(x, lens)[:2 * len(NAMES)].reshape(-1, 2)
            rms = float(np.sqrt((r ** 2).sum(1).mean()))
            if best is None or rms < best[0]:
                best = (rms, x, r)
    return best


if __name__ == "__main__":
    for lens in (28, 35, 42, 50):
        rms, x, r = solve(lens)
        _, u, _ = wing(x[7:])
        print(f"lens {lens}, toe free: rms {rms:.1f} px; azimuth {x[0]:.1f}, {x[1]:.1f} m off, eye {x[3]:.2f} m, horizon v {camsolve.horizon_v(cam_of(x[:5], lens)):.0f} (marked {HZ}); toe {math.degrees(x[9]):.0f}, "
              f"droop {math.degrees(x[10]):.0f}, sweep {math.degrees(x[11]):.0f}, leading edge {x[12]:.2f} m along {np.round(u, 2)}")
    for toe in (0, 15, 30, 45):
        rms, x, r = solve(35, toe)
        _, u, _ = wing(x[7:])
        print(f"lens 35, toe {toe}: rms {rms:.1f} px; droop {math.degrees(x[10]):.0f}, sweep {math.degrees(x[11]):.0f}, leading edge {x[12]:.2f} m along {np.round(u, 2)}")
    lens, toe = 35, 45       # the horizon's lens; the toe that lets the stowed wings hang as a tent behind the back (wings.TOE) costs 0.8 px of the free solve
    rms, x, r = solve(lens, toe)
    cam = cam_of(x[:5], lens)
    pts, u, pin = wing(x[7:])
    body = [i for i, n in enumerate(NAMES) if not any(t in n for t in ("wing", "tip", "muzzle", "lead"))]
    cam.update(azimuth=float(x[0]), distance=float(x[1]), lens=lens, unit=1024, rms=rms, elevation=-math.degrees(x[2]), horizon=camsolve.horizon_v(cam),
               solved={"body_rms": float(np.sqrt((r[body] ** 2).sum(1).mean())), "wing_rms": float(np.sqrt((np.delete(r, body, 0) ** 2).sum(1).mean())),
                       "residuals": {n: [float(a), float(b)] for n, (a, b) in zip(NAMES, r)},
                       "wing": {"root_y": x[7], "toe": toe, "droop": math.degrees(x[10]), "sweep": math.degrees(x[11]), "lead": x[12], "tip_chord": x[13], "muzzle_at": x[14], "lead_in": [x[15], x[16]], "u": list(map(float, u)),
                                "pin": list(map(float, pin)), "points": {k: list(map(float, v)) for k, v in pts.items()}},
                       "depths": {"shoulder_y": x[5], "projector_y": x[6]}})
    path = HERE / "wyvern_cameras.json"
    cams = json.loads(path.read_text(encoding="utf-8"))
    cams["hero"] = json.loads(json.dumps(cam, default=float))
    path.write_text(json.dumps(cams, indent=1), encoding="utf-8")
    s = cam["solved"]
    print(f"HERO-SOLVED lens {lens}, toe {toe}: {len(NAMES)} marks rms {rms:.1f} px (body {s['body_rms']:.1f}, wings {s['wing_rms']:.1f}); azimuth {x[0]:.1f}, {x[1]:.1f} m off, eye {x[3]:.2f} m, horizon v {cam['horizon']:.0f}; "
          f"wing droop {s['wing']['droop']:.1f}, sweep {s['wing']['sweep']:.1f}, leading edge {x[12]:.2f} m, tip chord {x[13]:.2f} m, tip at {np.round(pts['lead_tip'], 2)}")
