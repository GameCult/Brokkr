"""STAG's hero camera, solved together with the body's pose (pass 3; follow-up stag-hero-pose-solve). Plain Python and
numpy; no Blender.

Pass 2 solved the hero camera on the elevations' stance and missed by 24 to 28 px rms, every leg joint pulled the
same way: the hero does not stand as the elevations do. Its right leg strides out and forward, the torso turns on
the waist, the arms hang otherwise. A camera fitted to joints the build does not pose where the concept draws them
reconciles them with a wrong view, which is what pass 2 rendered: near-frontal, the arrays splayed sideways.

Here the unknowns are the camera (azimuth, distance, pitch, eye height, roll, the principal point's u; the lens is
scanned and the marked horizon chooses) and the pose, about the elevations' stance (stag_form.J):
  torso   yaw and pitch on the waist pin, carrying shoulders, brow and everything above (pitch held at 0: free,
          it runs to either bound, 20 degrees back or 12 forward at 1 px apart, and the arrays measured off it
          move 0.6 m with it; the marks do not decide it)
  pelvis  a drop (the stance's legs straightened or bent under it)
  legs    a side: hip abduction (about the front axis), hip flexion, knee and hock bends (about the pin axes)
  arms    a side: shoulder flexion and abduction, elbow bend
fitted to the hero's 19 marks (15 joints, the brow's lip corners, the soles) and the horizon by brokkr_reference's
Levenberg-Marquardt, with the soles held to the ground and weak priors (0.4 px a degree) holding each angle near
the stance where the marks do not move it.

  python stag_hero.py arrays   the arrays measured off the hero through the solved camera and pose (arrays())
  python stag_hero.py     prints the lens scan, writes the hero camera into stag_cameras.json with "solved": the
                          pose, the posed joints ("joints", world), the torso's frame, residuals
"""
import importlib.util
import json
import math
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import stag_form as SF  # noqa: E402

SURFACE = Path(os.environ["BROKKR_SURFACE"]) if os.environ.get("BROKKR_SURFACE") else HERE.parents[1]
_spec = importlib.util.spec_from_file_location("reference_core", SURFACE / "brokkr_reference" / "core.py")
RC = importlib.util.module_from_spec(_spec)
sys.modules["reference_core"] = RC
_spec.loader.exec_module(RC)

C = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["stag"]
HERO = C["skeleton"]["views"]["hero"]
BOX = HERO["box"]
MARKS = dict(HERO["joints"])
MARKS.update({k: v for k, v in C["marks"]["hero"].items() if not k.startswith("_")})
HZ = C["marks"]["hero_horizon"]
NAMES = list(MARKS)
J0 = {k: np.asarray(v, float) for k, v in SF.J.items()}
D0 = {k: np.asarray(v, float) for k, v in SF.design_points().items()}
WAIST = J0["waist"]
POSE = ("torso_yaw", "torso_pitch", "drop",
        "hip_abd_r", "hip_flex_r", "knee_r", "hock_r", "hip_abd_l", "hip_flex_l", "knee_l", "hock_l",
        "sh_flex_r", "sh_abd_r", "elbow_r", "sh_flex_l", "sh_abd_l", "elbow_l")
ANGLES = [k for k in POSE if k != "drop"]


def rx(t):
    c, s = math.cos(t), math.sin(t)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def ry(t):
    c, s = math.cos(t), math.sin(t)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rz(t):
    c, s = math.cos(t), math.sin(t)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def torso_frame(q):
    """The torso's rotation and its waist pin, world: yaw about z, then pitch about the torso's x (forward lean
    positive)."""
    p = dict(zip(POSE, q))
    Rt = rz(math.radians(p["torso_yaw"])) @ rx(-math.radians(p["torso_pitch"]))
    return Rt, WAIST + np.array([0, 0, -p["drop"]])


def posed(q):
    """The world points of a pose: the joints of stag_form.J moved, plus brow.r/l, sole.r/l; and the torso frame."""
    p = {k: (math.radians(v) if k != "drop" else v) for k, v in zip(POSE, q)}
    Rt, w = torso_frame(q)
    W = {"waist": w}
    for tag, s in (("r", 1), ("l", -1)):
        # leg: knee and hock bends in the stance's own plane, then the hip's flexion and abduction about the hip pin
        hip = J0[f"hip_{tag}"] + np.array([0, 0, -p["drop"]])
        knee, hock, ankle = (J0[f"{n}_{tag}"] - J0[f"hip_{tag}"] for n in ("knee", "hock", "ankle"))
        Rk = rx(p[f"knee_{tag}"])
        hock2 = knee + Rk @ (hock - knee)
        ankle2 = knee + Rk @ (ankle - knee)
        Rh = rx(p[f"hock_{tag}"])
        ankle2 = hock2 + Rh @ (ankle2 - hock2)
        Rl = ry(-s * p[f"hip_abd_{tag}"]) @ rx(p[f"hip_flex_{tag}"])
        W[f"hip_{tag}"] = hip
        W[f"knee_{tag}"], W[f"hock_{tag}"], W[f"ankle_{tag}"] = (hip + Rl @ v for v in (knee, hock2, ankle2))
        a = W[f"ankle_{tag}"]
        W[f"sole.{tag}"] = np.array([a[0], a[1] + 0.25, a[2] - J0[f"ankle_{tag}"][2]])
        # arm, in the torso's frame: the elbow bend, then the shoulder's flexion and abduction
        sh = J0[f"shoulder_{tag}"] - WAIST
        el, wr = J0[f"elbow_{tag}"] - WAIST - sh, J0[f"wrist_{tag}"] - WAIST - sh
        wr = el + rx(p[f"elbow_{tag}"]) @ (wr - el)
        Ra = ry(-s * p[f"sh_abd_{tag}"]) @ rx(p[f"sh_flex_{tag}"])
        W[f"shoulder_{tag}"] = w + Rt @ sh
        W[f"elbow_{tag}"], W[f"wrist_{tag}"] = (w + Rt @ (sh + Ra @ v) for v in (el, wr))
        W[f"brow.{tag}"] = w + Rt @ (D0[f"brow.{tag}"] - WAIST)
        W[f"n37.{tag}"] = w + Rt @ np.array([s * NUMERAL[0], NUMERAL[1], NUMERAL[2]])
    return W, Rt, w


def cam_of(c, lens):
    az, d, pitch, eye, roll, cx, cy = c
    a = math.radians(az)
    return {"C": [-d * math.sin(a), d * math.cos(a), eye], "R": RC._rotation(a + math.pi, pitch, math.radians(roll)).tolist(), "f": lens * (BOX[2] - BOX[0]) / 36.0,
            "c": [(BOX[0] + BOX[2]) / 2 + cx, (BOX[1] + BOX[3]) / 2 + cy], "box": list(BOX)}


def horizon_v(cam):
    look = -np.asarray(cam["R"], float)[2]
    flat = np.array([look[0], look[1], 0.0]) / max(math.hypot(look[0], look[1]), 1e-9)
    return float(RC.project(cam, [np.asarray(cam["C"], float) + 1e7 * flat])[0][1])


NUMERAL = (0.98, 1.09, 1.28)     # the 37 on each breast shell's front face, the torso's frame (stag_form.NUMERAL on HULL["Breast"]'s front)
PRIOR = 0.4      # px a degree: how hard an angle the marks do not move is held at the stance
NC = 7
LEVEL = 3.0     # px a degree: the hero's verticals (the mast at u 65, the treeline at u 715) stand vertical, so the camera is held level and
                # unrolled, and the low horizon is a shifted frame (the principal point's v), not a camera pitched up
BALANCE = 25.0  # px a metre: the waist over the middle of the two ankles, front to back


def residual(x, lens):
    cam = cam_of(x[:NC], lens)
    W, _, _ = posed(x[NC:])
    r = (RC.project(cam, [W[k] for k in NAMES]) - np.array([MARKS[k] for k in NAMES])).ravel()
    p = dict(zip(POSE, x[NC:]))
    ground = [60.0 * (W[f"ankle_{t}"][2] - J0[f"ankle_{t}"][2]) for t in ("r", "l")]       # 60 px a metre: the soles stay on the ground
    prior = [PRIOR * p[k] for k in ANGLES]
    level = [LEVEL * math.degrees(x[2]), LEVEL * x[4], BALANCE * (W["waist"][1] - 0.5 * (W["ankle_r"][1] + W["ankle_l"][1]) - (WAIST[1] - J0["ankle_r"][1]))]
    return np.concatenate([r, [0.5 * (horizon_v(cam) - HZ)], ground, prior, level])


LO = [-80, 3, -0.8, 0.3, -15, -80, -100] + [-60, -1e-9, -0.5] + [-15, -40, -40, -40] * 2 + [-60, -30, -60] * 2
HI = [80, 60, 0.8, 8.0, 15, 80, 400] + [60, 1e-9, 1.0] + [35, 40, 40, 40] * 2 + [80, 50, 80] * 2


# The camera's azimuth about the pelvis is not decided by the marks: held anywhere from -12 to -40 degrees the solve
# moves under a pixel (15.8 to 16.8 px at 55 mm), the legs' pose and the waist's turn taking it up, and the torso is
# seen 6 to 7 degrees off frontal throughout. Held at -25: the legs then stand three-quarter on, as the hero's feet and
# thighs draw them (the near foot large and outboard), for 0.4 px over the least.
AZIMUTH = -25.0


def solve(lens, azimuth=AZIMUTH):
    best = None
    lo, hi = list(LO), list(HI)
    lo[0], hi[0] = azimuth, azimuth + 1e-9
    for yaw in (-30, -10, 10):
        for tp in (-5, 8):
            x0 = [azimuth, 14 * lens / 35, 0.0, 1.5, 0, 0, 250] + [yaw, 0 * tp, 0] + [0] * 8 + [0] * 6
            x, _ = RC.lm(lambda v: residual(v, lens), x0, lo, hi, rounds=500)
            r = residual(x, lens)[:2 * len(NAMES)].reshape(-1, 2)
            rms = float(np.sqrt((r ** 2).sum(1).mean()))
            if best is None or rms < best[0]:
                best = (rms, x, r)
    return best


def describe(rms, x, lens):
    cam = cam_of(x[:NC], lens)
    p = dict(zip(POSE, x[NC:]))
    return (f"lens {lens}: rms {rms:.1f} px; azimuth {x[0]:.1f}, {x[1]:.1f} m off, pitch {math.degrees(x[2]):.1f}, eye {x[3]:.2f} m, roll {x[4]:.1f}, "
            f"centre v {cam['c'][1]:.0f}, horizon v {horizon_v(cam):.0f} (marked {HZ}); " + ", ".join(f"{k} {v:.1f}" for k, v in p.items()))


def main():
    scan = {}
    for lens in (35, 42, 55, 70):
        rms, x, r = solve(lens)
        scan[lens] = (rms, x, r)
        print(describe(rms, x, lens), flush=True)
    stance = RC.lm(lambda v: residual(np.concatenate([v, np.zeros(len(POSE))]), 35)[: 2 * len(NAMES) + 1], [-15, 14, 0.0, 1.5, 0, 0, 250], LO[:NC], HI[:NC], rounds=400)[0]
    rs = residual(np.concatenate([stance, np.zeros(len(POSE))]), 35)[:2 * len(NAMES)].reshape(-1, 2)
    print(f"the stance unposed, lens 35: rms {float(np.sqrt((rs ** 2).sum(1).mean())):.1f} px", flush=True)
    best = min(v[0] for v in scan.values())
    lens = min(k for k in scan if scan[k][0] <= best + 1.0)      # the shortest lens within 1 px of the best: past it a longer lens buys under a pixel
    rms, x, r = scan[lens]
    cam = cam_of(x[:NC], lens)
    W, Rt, w = posed(x[NC:])
    cam.update(azimuth=float(x[0]), distance=float(x[1]), lens=float(lens), unit=1024, rms=rms, elevation=math.degrees(x[2]), roll=float(x[4]), horizon=horizon_v(cam),
               model="posed", marks=NAMES, residuals={n: [float(a), float(b)] for n, (a, b) in zip(NAMES, r)},
               solved={"pose": {k: float(v) for k, v in zip(POSE, x[NC:])}, "joints": {k: [float(c) for c in v] for k, v in W.items()},
                       "torso": {"R": Rt.tolist(), "waist": [float(c) for c in w]}, "stance_rms": float(np.sqrt((rs ** 2).sum(1).mean())),
                       "scan": {str(k): v[0] for k, v in scan.items()}})
    path = HERE / "stag_cameras.json"
    cams = json.loads(path.read_text(encoding="utf-8"))
    cams["hero"] = json.loads(json.dumps(cam, default=float))
    path.write_text(json.dumps(cams, indent=1), encoding="utf-8")
    print("HERO-SOLVED", describe(rms, x, lens), flush=True)
    print("worst", sorted(((n, round(math.hypot(*v))) for n, v in cam["residuals"].items()), key=lambda q: -q[1])[:6])


def arrays():
    """The arrays' trees measured off the hero, after the pose: each marked point's ray through the solved hero
    camera, taken into the posed torso's frame and met with the arrays' frontal plane through the pylon roots (the
    side and front elevations stand the arrays over the shoulders, in one plane across the mech: the depth is that
    plane's, ours, not a fit). Left and right averaged in the array's frame (x outboard, y forward, z up, origin the
    root). Returns and writes stag_arrays.json: points, spar lengths and their rise from the horizontal."""
    cam = json.loads((HERE / "stag_cameras.json").read_text(encoding="utf-8"))["hero"]
    Rt, w = np.asarray(cam["solved"]["torso"]["R"]), np.asarray(cam["solved"]["torso"]["waist"])
    rx_, ry_, rz_ = SF.ROOT
    A = C["array_hero"]
    local = {}
    for tag, s in (("r", 1), ("l", -1)):
        def lift(px):
            o, d = (np.asarray(v, float) for v in RC.ray(cam, px))
            o, d = Rt.T @ (o - w), Rt.T @ d                       # into the torso's frame (origin the waist pin)
            t = (ry_ - o[1]) / d[1]
            p = o + t * d
            return np.array([s * p[0] - rx_, p[1] - ry_, p[2] - rz_])
        pts = {"root": lift(A[tag]["root"]), "node": lift(A[tag]["node"])}
        for kind, m in A[tag].items():
            if isinstance(m, dict):
                for k, px in m.items():
                    pts[f"{kind}.{k}"] = lift(px)
        local[tag] = pts
    for pts in local.values():              # from the marked root: the hero draws the breast's crown, and the root on it, 0.4 to
        r0 = pts["root"].copy()             # 1.0 m above the skeleton's as the pose moves; the tree over its own root holds
        for k in pts:
            pts[k] = pts[k] - r0
    mean = {k: (local["r"][k] + local["l"][k]) / 2 for k in local["r"]}
    lr = {k: float(np.linalg.norm(local["r"][k] - local["l"][k])) for k in local["r"]}
    spars = {}
    for kind in ("optical", "comms", "radar", "lidar", "ir"):
        v = mean[f"{kind}.base"] - mean[f"{kind}.from"]
        spars[kind] = {"length": float(np.linalg.norm(v)), "rise": float(math.degrees(math.atan2(v[2], math.hypot(v[0], v[1]))))}
    v = mean["node"] - mean["root"]
    spars["trunk"] = {"length": float(np.linalg.norm(v)), "rise": float(math.degrees(math.atan2(v[2], math.hypot(v[0], v[1]))))}
    rec = {"_doc": "Pass 3: the arrays measured off the hero view through the posed hero camera (stag_hero.py arrays): points in the array's frame (origin "
                   "the marked root, where the trunk leaves the breast's crown, x outboard, y forward, z up), the two sides averaged; lr: metres between the sides' lifts (the hero draws the two "
                   "arrays unlike); spars: length (m) and rise above the horizontal (degrees) from where a spar leaves its parent to the housing's base. "
                   "Depth: the frontal plane through the roots, ours.",
           "points": {k: [round(float(c), 3) for c in v] for k, v in mean.items()}, "lr": {k: round(v, 3) for k, v in lr.items()},
           "spars": {k: {kk: round(vv, 3) for kk, vv in v.items()} for k, v in spars.items()}}
    (HERE / "stag_arrays.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    for k, v in rec["spars"].items():
        print(f"SPAR {k:8s} {v['length']:.2f} m rising {v['rise']:.0f} deg")
    for k, v in rec["points"].items():
        print(f"  {k:16s} {v}  lr {rec['lr'][k]}")
    return rec


if __name__ == "__main__":
    arrays() if sys.argv[1:] == ["arrays"] else main()
