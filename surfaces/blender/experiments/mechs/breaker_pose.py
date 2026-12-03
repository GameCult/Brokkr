"""BREAKER's pose at the solved hero camera. Plain Python and numpy; no Blender.

usage: python breaker_pose.py <MECH_OUT>/breaker [write]

The hero camera is solved from the torso's rigid marks (breaker.py, BREAKER_SOLVE). This poses the limbs under it:
the waist's turn and each leg's yaw, hip and knee angles that draw knee, ankle and toe on their marks with the sole
on the ground, and each arm's splay (the shoulder's yaw), shoulder and elbow angles that draw elbow and muzzle on
theirs. A search over whole degrees on the build's own kinematics (breaker_skeleton.json "rig"), since each joint has
one axis and few steps. With `write`, the pose goes to breaker_pose.json beside this file, which breaker.py reads."""
import json, math, sys
from pathlib import Path

import numpy as np

import camsolve

HERE = Path(__file__).resolve().parent


def rx(t):
    c, s = math.cos(math.radians(t)), math.sin(math.radians(t))
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def rz(t):
    c, s = math.cos(math.radians(t)), math.sin(math.radians(t))
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def leg(rig, waist, sx, yaw, hip, knee):
    """Knee, ankle and toe in the torso's world for one leg's angles."""
    d = rig["dims"]
    P = np.array(rig["waist"]) - [0, 0, d["waist_z"] - d["hip_z"]]
    R = rz(-waist) @ rz(yaw)
    h = P + rz(-waist) @ np.array([sx * d["leg_x"], 0, 0])
    R1 = R @ rx(hip)
    k = h + R1 @ np.array([0, 0, -d["thigh"]])
    a = k + R1 @ rx(knee) @ np.array([0, 0, -d["shin"]])
    return k, a, a + R @ np.array(rig["toe"])


def arm(rig, side, sx, splay, shoulder, elbow):
    d = rig["dims"]
    x, y, z = d["shoulder"]
    H = np.array(rig["waist"]) + [sx * x, y, z]
    R1 = rz(-sx * splay) @ rx(shoulder)
    e = H + R1 @ np.array([0, 0, -d["upper"]])
    return e, e + R1 @ rx(elbow) @ np.array([0, 0, -rig["muzzle"][side]])


def fit(out):
    sk = json.loads((Path(out) / "breaker_skeleton.json").read_text(encoding="utf-8"))
    cam = json.loads((HERE / "breaker_cameras.json").read_text(encoding="utf-8"))["hero"]
    view = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["breaker"]["skeleton"]["views"]["hero"]
    rig, marks = sk["rig"], dict(view["marks"], **view["pose_marks"])
    ground = sk["world"]["ankle_l"][2] if abs(sk["world"]["ankle_l"][2] - rig["dims"]["ankle_z"]) < 0.3 else rig["dims"]["ankle_z"]
    pose, lines = {}, []
    miss = lambda p, k: float(np.hypot(*(camsolve.project(cam, [p])[0] - marks[k])))  # noqa: E731
    best = None
    for waist in range(-30, 31, 2):
        total, legs = 0.0, {}
        for side, sx in (("L", -1), ("R", 1)):
            s, one = side.lower(), None
            for yaw in range(-30, 31, 3):
                for hip in range(-21, 25, 3):
                    for knee in range(-36, 1, 3):
                        k, a, t = leg(rig, waist, sx, yaw, hip, knee)
                        m = miss(k, "knee_" + s) + miss(a, "ankle_" + s) + miss(t, "toe_" + s) + 300.0 * abs(a[2] - ground)      # a sole 0.1 m off the ground costs as 30 px
                        if one is None or m < one[0]:
                            one = (m, yaw, hip, knee, miss(k, "knee_" + s), miss(a, "ankle_" + s), miss(t, "toe_" + s))
            legs[side] = one
            total += one[0]
        if best is None or total < best[0]:
            best = (total, waist, legs)
    pose["waist"] = float(best[1])
    for side, one in best[2].items():
        pose[side] = dict(yaw=float(one[1]), hip=float(one[2]), knee=float(one[3]))
        lines.append(f"LEG {side}: waist {best[1]}, yaw {one[1]}, hip {one[2]}, knee {one[3]}: knee {one[4]:.0f} px, ankle {one[5]:.0f} px, toe {one[6]:.0f} px off their marks")
    for side, sx in (("L", -1), ("R", 1)):
        s, one = side.lower(), None
        for splay in range(-10, 41, 2):
            for sh in range(-10, 41, 2):              # the upper arm hangs within what its ram reaches
                for el in range(36, 101, 2):          # the elbow bent as the hero view's are: the forearm's housing rides forward of the shroud
                    e, mz = arm(rig, side, sx, splay, sh, el)
                    m = miss(e, "elbow_" + s) + 2 * miss(mz, "muzzle_" + s)
                    if one is None or m < one[0]:
                        one = (m, splay, sh, el, miss(e, "elbow_" + s), miss(mz, "muzzle_" + s))
        pose[side].update(splay=float(one[1]), shoulder=float(one[2]), elbow=float(one[3]))
        lines.append(f"ARM {side}: splay {one[1]}, shoulder {one[2]}, elbow {one[3]}: elbow {one[4]:.0f} px, muzzle {one[5]:.0f} px off their marks")
    return pose, lines


if __name__ == "__main__":
    pose, lines = fit(sys.argv[1])
    print("\n".join(lines))
    if len(sys.argv) > 2:
        (HERE / "breaker_pose.json").write_text(json.dumps(pose, indent=1), encoding="utf-8")
        print("written", HERE / "breaker_pose.json")
