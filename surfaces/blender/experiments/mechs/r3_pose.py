"""R-3's hero pose: the stride, solved as joint angles at the kept hero camera. Plain Python and numpy; no Blender.

The sheet's three elevations give the standing skeleton (skel3d.three_view); the hero view draws the same machine
mid-stride. The first pass left the legs standing (a free lift of each joint crossed the left foot over the centre
line). Here a leg is what its joints allow and nothing else: rigid segments of the standing lengths, a hip that
pitches, rolls (abducts) and yaws, a knee that only flexes, a foot that stays level and turns about the vertical;
each within its joint record's limits (LIMITS: the ranges r3.py states on the built joints). The angles are solved
so the thigh, shin and foot run the way their hero marks run as the kept hero camera draws them (a segment's direction
on the sheet is the pose; the hero view draws the legs some 15 px longer than the elevations do, so the joints' own
places are weighed PLACE as much: a rigid leg cannot reach them and would straighten trying), with the ankle held
near its standing height (GROUND px per metre: the concept's ground is broken rock, so a foot may stand a little high or low).

  stride(stand, cam, marks)   -> (pose {joint: [x, y, z]}, {side: {hip_pitch, hip_roll, hip_yaw, knee, toe_yaw,
                                 ankle_dz, rms}}): the standing pose with its legs moved; arms and trunk untouched
  hero()                      -> (pose, report): the standing pose with skel3d.posed's arms and stride's legs, at
                                 r3_cameras.json's hero camera
  python r3_pose.py           prints the angles and the misses
"""
import json
import math
from pathlib import Path

import numpy as np

import camsolve
import skel3d

HERE = Path(__file__).resolve().parent
LIMITS = {"hip_pitch": (-35.0, 70.0), "hip_roll": (-6.0, 22.0), "hip_yaw": (-25.0, 35.0), "knee": (-125.0, 0.0), "toe_yaw": (-20.0, 45.0)}
GROUND = 250.0     # pixels of miss a metre of ankle height off the standing one costs
PLACE = 0.35      # what a joint's own miss weighs beside its segment's direction
EDGE = 4.0         # pixels a degree past a limit costs


def cameras():
    out = {}
    for tag, c in json.loads((HERE / "r3_cameras.json").read_text(encoding="utf-8")).items():
        if tag.startswith("_"):
            continue
        out[tag] = {**c, "C": np.array(c["C"], float), "R": np.array(c["R"], float), "c": np.array(c["c"], float)}
    return out


def _rot(axis, degrees):
    a = np.asarray(axis, float) / np.linalg.norm(axis)
    t = math.radians(degrees)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K


def leg(hip, sx, l1, l2, toe, angles):
    """(knee, ankle, toe) of a leg: `angles` = (hip pitch, hip roll, hip yaw, knee, toe yaw), degrees; `toe` is the
    standing ankle-to-toe vector's (horizontal length, drop). Roll and the yaws are outboard-positive on either side."""
    pitch, roll, yaw, knee, toe_yaw = angles
    x = np.array([1.0, 0, 0])
    t = _rot(x, pitch) @ np.array([0, 0, -1.0])                       # forward swing
    t = _rot([0, 1, 0], -sx * roll) @ t                                # abduction: the knee goes outboard
    ax = x - t * (x @ t)
    ax = _rot(t, -sx * yaw) @ (ax / np.linalg.norm(ax))                # the knee's axis, turned so the knee points outboard
    s = _rot(ax, knee) @ t
    k = np.asarray(hip, float) + l1 * t
    a = k + l2 * s
    fwd = np.cross([0, 0, 1.0], ax)
    fwd[2] = 0
    fwd = _rot([0, 0, 1], -sx * toe_yaw) @ (fwd / np.linalg.norm(fwd))
    return k, a, a + toe[0] * fwd + np.array([0, 0, -toe[1]])


def standing_angles(stand, s):
    hip, knee, ankle = (np.array(stand[j + s], float) for j in ("hip", "knee", "ankle"))
    pitch = lambda v: math.degrees(math.atan2(v[1], -v[2]))  # noqa: E731
    return [pitch(knee - hip), 0.0, 0.0, pitch(ankle - knee) - pitch(knee - hip), 0.0]


def stride(stand, cam, marks):
    out = {k: list(v) for k, v in stand.items()}
    report = {}
    for s, sx in (("_l", -1), ("_r", 1)):
        hip, knee, ankle, toe = (np.array(stand[j + s], float) for j in ("hip", "knee", "ankle", "toe"))
        l1, l2 = np.linalg.norm(knee - hip), np.linalg.norm(ankle - knee)
        tv = (float(np.hypot(*(toe - ankle)[:2])), float(ankle[2] - toe[2]))
        target = np.array([marks[j + s] for j in ("knee", "ankle", "toe")], float)
        keys = list(LIMITS)

        hip_px = camsolve.project(cam, np.array([hip]))[0]
        marked = np.vstack([marks["hip" + s], target])
        seg = np.diff(marked, axis=0)                                      # the marked thigh, shin and foot as the sheet draws them
        seg_len = np.linalg.norm(seg, axis=1)

        def residual(p):
            pts = leg(hip, sx, l1, l2, tv, p)
            q = camsolve.project(cam, np.array(pts))
            d = np.diff(np.vstack([hip_px, q]), axis=0)
            turn = (d / np.linalg.norm(d, axis=1)[:, None] - seg / seg_len[:, None]) * seg_len[:, None]     # a segment's direction off its mark's, as pixels at its far end
            over = [EDGE * max(LIMITS[k][0] - v, 0.0, v - LIMITS[k][1]) for k, v in zip(keys, p)]
            return np.concatenate([turn.ravel(), PLACE * (q - target).ravel(), [GROUND * (pts[1][2] - ankle[2])], over])

        best = None
        for start in (standing_angles(stand, s), [25, 5, 10, -40, 10], [5, 8, 0, -15, 20]):
            p, r = camsolve.lm(residual, np.array(start, float))
            if best is None or r @ r < best[1] @ best[1]:
                best = (p, r)
        p = best[0]
        k, a, t = leg(hip, sx, l1, l2, tv, p)
        out["knee" + s], out["ankle" + s], out["toe" + s] = (list(map(float, v)) for v in (k, a, t))
        miss = camsolve.project(cam, np.array([k, a, t])) - target
        report[s[1:]] = {**{key: float(v) for key, v in zip(keys, p)}, "ankle_dz": float(a[2] - ankle[2]), "rms": float(np.sqrt((miss ** 2).sum(1).mean())),
                         "standing": [float(v) for v in standing_angles(stand, s)]}
    return out, report


def hero():
    stand = skel3d.three_view("r3")
    cam = cameras()["hero"]
    marks = skel3d.spec("r3")["views"]["hero"]["joints"]
    pose = skel3d.posed(stand, cam, marks, skel3d.NEAR)
    pose, report = stride(pose, cam, marks)
    report["rms_all"] = skel3d.miss(cam, pose, marks)[0]
    report["rms_standing"] = skel3d.miss(cam, skel3d.posed(stand, cam, marks, skel3d.NEAR), marks)[0]
    return pose, report


if __name__ == "__main__":
    pose, report = hero()
    for side in ("l", "r"):
        r = report[side]
        print(f"leg {side}: hip pitch {r['hip_pitch']:.1f} (stood {r['standing'][0]:.1f}), roll {r['hip_roll']:.1f}, yaw {r['hip_yaw']:.1f}; knee {r['knee']:.1f} (stood {r['standing'][3]:.1f}); toe yaw {r['toe_yaw']:.1f}; "
              f"ankle {1000 * r['ankle_dz']:+.0f} mm off its standing height; knee, ankle and toe miss their marks by {r['rms']:.1f} px rms")
    print(f"all 17 joints against the hero marks: {report['rms_all']:.1f} px rms posed, {report['rms_standing']:.1f} px with the legs standing")
    for k in ("knee_l", "ankle_l", "toe_l", "knee_r", "ankle_r", "toe_r"):
        print(f"  {k:8s}", [round(v, 2) for v in pose[k]])
