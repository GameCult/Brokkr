"""STAG's posed cameras: the hero's and, from pass 4, the rear three-quarter's (follow-up stag-rear3q-torso-turn), each
solved together with the body's pose (pass 3; follow-up stag-hero-pose-solve). Plain Python and numpy; no Blender.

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
  legs    a side: hip abduction (about the front axis), hip flexion and the knee bend (about the pin axes); the
          hock's bend is not free: it is solved in closed form so the ankle stands at the stance's height (pass 4).
          Pass 3 held the soles to the ground by a 60 px a metre penalty, and the marks pulled the right ankle 0.17 m
          up: the hero's right foot floated 0.2 m over the ground. Contact is now a hard constraint of the pose.
  arms    a side: shoulder flexion and abduction, elbow bend
fitted to a view's marks (the hero's 19: 15 joints, the brow's lip corners, the soles, the 37s, and its horizon; the
rear three-quarter's 14 joints and its two batteries' cell faces) by brokkr_reference's Levenberg-Marquardt, with
weak priors (0.4 px a degree) holding each angle near the stance where the marks do not move it.

  python stag_hero.py arrays   the arrays measured off the hero through the solved camera and pose (arrays())
  python stag_hero.py [view]   view hero (default) or rear3q: prints the lens scan, writes that camera into
                               stag_cameras.json with "solved": the pose, the posed joints ("joints", world), the
                               torso's frame, residuals. stag_cameras.py no longer solves the rear three-quarter.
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
J0 = {k: np.asarray(v, float) for k, v in SF.J.items()}
D0 = {k: np.asarray(v, float) for k, v in SF.design_points().items()}
WAIST = J0["waist"]
POSE = ("torso_yaw", "torso_pitch", "drop",
        "hip_abd_r", "hip_flex_r", "knee_r", "hip_abd_l", "hip_flex_l", "knee_l",
        "sh_flex_r", "sh_abd_r", "elbow_r", "sh_flex_l", "sh_abd_l", "elbow_l")
ANGLES = [k for k in POSE if k != "drop"]
BATTERY = (1.0, -1.3, 2.05)      # each battery's cell face, the torso's frame (stag_form.design_points; stag_body.batteries builds it there)


class View:
    """A view's marks, frame and holds: the hero's or the rear three-quarter's."""

    def __init__(self, tag):
        v = C["skeleton"]["views"][tag]
        self.tag, self.box = tag, v["box"]
        self.marks = dict(v["joints"])
        self.marks.update({k: m for k, m in C["marks"].get(tag, {}).items() if not k.startswith("_")})
        self.names = list(self.marks)
        self.horizon = C["marks"].get(f"{tag}_horizon")


VIEW = View("hero")
BOX, MARKS, NAMES, HZ = VIEW.box, VIEW.marks, VIEW.names, VIEW.horizon


def use(tag):
    """Point the solve at a view."""
    global VIEW, BOX, MARKS, NAMES, HZ
    VIEW = View(tag)
    BOX, MARKS, NAMES, HZ = VIEW.box, VIEW.marks, VIEW.names, VIEW.horizon


def hock_for(hip, Rl, knee, hock2, ankle_k, target_z):
    """The hock bend (radians) that sets the ankle at target_z: ankle = hip + Rl (hock2 + Rx(t) (ankle_k - hock2));
    its height is A cos t + B sin t + const, solved in closed form, the root nearest the stance's (0). Where no bend
    reaches, the nearest one."""
    v = ankle_k - hock2
    r = Rl[2]
    A, B = r[1] * v[1] + r[2] * v[2], r[2] * v[1] - r[1] * v[2]
    D = target_z - hip[2] - r @ hock2 - r[0] * v[0]
    R = math.hypot(A, B)
    phi = math.atan2(B, A)
    c = max(-1.0, min(1.0, D / R)) if R > 1e-9 else 1.0
    roots = [phi + math.acos(c), phi - math.acos(c)]
    roots = [(t + math.pi) % (2 * math.pi) - math.pi for t in roots]
    return min(roots, key=abs)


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
        ankle_k = knee + Rk @ (ankle - knee)
        Rl = ry(-s * p[f"hip_abd_{tag}"]) @ rx(p[f"hip_flex_{tag}"])
        h = hock_for(hip, Rl, knee, hock2, ankle_k, J0[f"ankle_{tag}"][2])
        W[f"_hock_{tag}"] = np.array([math.degrees(h), 0.0, 0.0])
        ankle2 = hock2 + rx(h) @ (ankle_k - hock2)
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
        W[f"battery.{tag}"] = w + Rt @ (np.array([s * BATTERY[0], BATTERY[1], WAIST[2] + BATTERY[2]]) - WAIST)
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


NUMERAL = (0.95, 1.19, 1.2)      # the 37 on each breast shell's front face, the torso's frame (stag_form.NUMERAL on HULL["Breast"]'s front)
PRIOR = 0.4      # px a degree: how hard an angle the marks do not move is held at the stance
NC = 7
LEVEL = 3.0     # px a degree: the hero's verticals (the mast at u 65, the treeline at u 715) stand vertical, so the camera is held level and
                # unrolled, and the low horizon is a shifted frame (the principal point's v), not a camera pitched up
GROUND = 3000.0  # px a metre: where no hock bend sets an ankle on the ground, the pose that cannot reach is pushed out hard (main() asserts contact)
BALANCE = 25.0  # px a metre: the waist over the middle of the two ankles, front to back


def residual(x, lens):
    cam = cam_of(x[:NC], lens)
    W, _, _ = posed(x[NC:])
    r = (RC.project(cam, [W[k] for k in NAMES]) - np.array([MARKS[k] for k in NAMES])).ravel()
    p = dict(zip(POSE, x[NC:]))
    ground = [GROUND * (W[f"ankle_{t}"][2] - J0[f"ankle_{t}"][2]) for t in ("r", "l")]       # zero wherever a hock bend reaches (hock_for); else the miss, steeply
    prior = [PRIOR * p[k] for k in ANGLES]
    level = [LEVEL * math.degrees(x[2]), LEVEL * x[4], BALANCE * (W["waist"][1] - 0.5 * (W["ankle_r"][1] + W["ankle_l"][1]) - (WAIST[1] - J0["ankle_r"][1]))]
    horizon = [0.5 * (horizon_v(cam) - HZ)] if HZ is not None else []
    return np.concatenate([r, horizon, ground, prior, level])


LO = [-180, 3, -0.8, 0.3, -15, -80, -100] + [-60, -1e-9, -0.5] + [-15, -40, -40] * 2 + [-60, -30, -60] * 2
HI = [180, 60, 0.8, 8.0, 15, 80, 400] + [60, 1e-9, 1.0] + [35, 40, 60] * 2 + [80, 50, 80] * 2


# The hero camera's azimuth about the pelvis is not decided by the marks: held anywhere from -12 to -40 degrees the
# solve moves under a pixel, the legs' pose and the waist's turn taking it up. Held at -25: the legs then stand
# three-quarter on, as the hero's feet and thighs draw them (the near foot large and outboard). The rear
# three-quarter's likewise: its marks fix the torso's facing, seen 165 to 168 degrees round from its front, and leave
# the legs' azimuth free (held at 135, 145, 155 and 165 degrees the solve reads 20.7, 20.0, 19.6 and 19.4 px at 55 mm,
# the waist's turn taking up the difference: -30, -21, -12, -3 degrees). Held at 140: the legs stand three-quarter on,
# the near (left) thigh's outer face and both feet side-on as the view draws them, the torso turned on the waist
# to show its back square, the batteries both in view.
AZIMUTH = {"hero": [-25.0], "rear3q": [140.0]}
HOLD = {"hero": True, "rear3q": True}


def solve(lens):
    best = None
    for azimuth in AZIMUTH[VIEW.tag]:
        lo, hi = list(LO), list(HI)
        if HOLD[VIEW.tag]:
            lo[0], hi[0] = azimuth, azimuth + 1e-9
        else:
            lo[0], hi[0] = 90.0, 180.0
        for yaw in (-30, -10, 10):
            for tp in (-5, 8):
                x0 = [azimuth, 14 * lens / 35, 0.0, 1.5, 0, 0, 250 if VIEW.tag == "hero" else 0] + [yaw, 0 * tp, 0] + [0] * 6 + [0] * 6
                x, _ = RC.lm(lambda v: residual(v, lens), x0, lo, hi, rounds=500)
                r = residual(x, lens)[:2 * len(NAMES)].reshape(-1, 2)
                rms = float(np.sqrt((r ** 2).sum(1).mean()))
                if best is None or rms < best[0]:
                    best = (rms, x, r)
    return best


def describe(rms, x, lens):
    cam = cam_of(x[:NC], lens)
    p = dict(zip(POSE, x[NC:]))
    W, _, _ = posed(x[NC:])
    hz = f"horizon v {horizon_v(cam):.0f} (marked {HZ}); " if HZ is not None else ""
    return (f"{VIEW.tag} lens {lens}: rms {rms:.1f} px; azimuth {x[0]:.1f}, {x[1]:.1f} m off, pitch {math.degrees(x[2]):.1f}, eye {x[3]:.2f} m, roll {x[4]:.1f}, "
            f"centre v {cam['c'][1]:.0f}, {hz}" + ", ".join(f"{k} {v:.1f}" for k, v in p.items())
            + f", hock_r {W['_hock_r'][0]:.1f}, hock_l {W['_hock_l'][0]:.1f}; ankles z {W['ankle_r'][2]:.3f} {W['ankle_l'][2]:.3f}")


def main(tag="hero"):
    use(tag)
    scan = {}
    for lens in (35, 42, 55, 70):
        rms, x, r = solve(lens)
        scan[lens] = (rms, x, r)
        print(describe(rms, x, lens), flush=True)
    best = min(v[0] for v in scan.values())
    lens = min(k for k in scan if scan[k][0] <= best + 1.0)      # the shortest lens within 1 px of the best: past it a longer lens buys under a pixel
    rms, x, r = scan[lens]
    cam = cam_of(x[:NC], lens)
    W, Rt, w = posed(x[NC:])
    pose = {k: float(v) for k, v in zip(POSE, x[NC:])}
    pose.update(hock_r=float(W.pop("_hock_r")[0]), hock_l=float(W.pop("_hock_l")[0]))
    miss = {t: float(W[f"ankle_{t}"][2] - J0[f"ankle_{t}"][2]) for t in ("r", "l")}
    assert all(abs(v) < 0.005 for v in miss.values()), f"the soles leave the ground: {miss}"
    cam.update(azimuth=float(x[0]), distance=float(x[1]), lens=float(lens), unit=1024, rms=rms, elevation=math.degrees(x[2]), roll=float(x[4]),
               horizon=horizon_v(cam) if HZ is not None else None, model="posed", marks=NAMES, residuals={n: [float(a), float(b)] for n, (a, b) in zip(NAMES, r)},
               solved={"pose": pose, "joints": {k: [float(c) for c in v] for k, v in W.items()},
                       "torso": {"R": Rt.tolist(), "waist": [float(c) for c in w]}, "scan": {str(k): v[0] for k, v in scan.items()}})
    path = HERE / "stag_cameras.json"
    cams = json.loads(path.read_text(encoding="utf-8"))
    cams[tag] = json.loads(json.dumps(cam, default=float))
    path.write_text(json.dumps(cams, indent=1), encoding="utf-8")
    print("SOLVED", describe(rms, x, lens), flush=True)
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
    arrays() if sys.argv[1:] == ["arrays"] else main(sys.argv[1] if sys.argv[1:] else "hero")
