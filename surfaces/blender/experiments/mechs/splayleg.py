"""Splayed digitigrade legs: digitigrade.py's three-link leg (hip, knee, hock, ankle) given the two axes a leg that
stands wide of its hip needs, a hip that abducts and an ankle that rolls, every one a kit pivot with a joint record.
SPECTRE (sheet 31) is the first user: its rear view stands the feet 0.6 m wider than the hips and its hero spreads
one leg further than the other, so the splay is a degree of freedom the concept shows, not a cant built into a beam.

What digitigrade.py assumes, and what this module does instead:

  planes x = -+hip_x   every pin of a digitigrade leg runs along x, so the leg cannot leave its plane. Here the hip
                       is two pins: the kit's `axle` carries a `cross` on its end (the hip's pitch), and the thigh
                       hangs in the cross's clevis by the link's `tongue_roll` socket (gen_kit.py), a pin along the
                       cross's y (the abduction). Below it the leg is planar again, in a plane the abduction tips.
  the ankle            a second `cross` under the cannon's clevis: its tongue is the ankle's pitch, and the foot's
                       core (feet.Foot, seated by `tongue_roll`) rolls in its clevis, so the sole lies flat under a
                       tipped leg.
  a pose               {side: (pitch, abduct, knee, hock)} in degrees: the hip's pitch (positive swings the knee
                       forward), the abduction (positive outboard), and the shin's and the cannon's angles in the
                       leg's plane measured from the thigh's line (positive forward). Six kit joints a leg.

Plain Python (no Blender), for skeletons, camera solves and pose fits:
  JOINTS                      the six joints' names, hip to foot
  chain(hip, dims, pose, sx)  {"hip", "abduct", "knee", "hock", "ankle", "roll", "sole"}: the pins' places in the world
  ground(hip, dims, pose, sx) the sole's height: 0 when the leg stands
  fit(hip, dims, sx, residual, start)   the pose that makes residual(chain) least, with the sole on the ground
  to_points(chain_, side)     the chain as {"knee_r": ...}, the names a camera solve reads

Inside Blender, over mechlib and the kit:
  build(cfg)                  the axle, both legs at cfg["pose"]; {"pelvis", "legs": {side: {"hip", "thigh", "shin",
                              "cannon", "ankle", "foot"}}}
  pose(body, poses)           write poses to the kit joints (brokkr_kitbash.aim per part), level the feet
  limits(body, poses, rest)   each joint's record: the span of its rolls over the poses the sheet draws, a margin more
  joint_points(body)          the pins' world places as built, named as to_points names them
  report(root)                digitigrade.report: brokkr_kitbash.joints of the tree
"""
import json
import math

import numpy as np

import digitigrade as DG

JOINTS = ("hip_pitch", "hip_abduct", "knee", "hock", "ankle_pitch", "ankle_roll")
MARGIN = {"hip_pitch": 25.0, "hip_abduct": 10.0, "knee": 25.0, "hock": 25.0, "ankle_pitch": 20.0, "ankle_roll": 10.0}


def _basis(pose, sx):
    p, a = math.radians(pose[0]), math.radians(pose[1])
    x = np.array([1.0, 0.0, 0.0])
    fwd = np.array([0.0, math.cos(p), math.sin(p)])
    down = np.array([0.0, math.sin(p), -math.cos(p)])
    thigh = math.cos(a) * down + sx * math.sin(a) * x
    pin = math.cos(a) * x - sx * math.sin(a) * down
    return down, fwd, thigh, pin


def chain(hip, dims, pose, sx):
    """dims: {"hip_drop", "thigh", "shin", "cannon", "ankle_drop", "foot_drop"} in metres. sx: 1 the right leg."""
    down, fwd, thigh, pin = _basis(pose, sx)
    d = lambda r: math.cos(math.radians(r)) * thigh + math.sin(math.radians(r)) * fwd  # noqa: E731
    hip = np.asarray(hip, float)
    ab = hip + dims["hip_drop"] * down
    knee = ab + dims["thigh"] * thigh
    hock = knee + dims["shin"] * d(pose[2])
    ankle = hock + dims["cannon"] * d(pose[3])
    z = np.array([0.0, 0.0, -1.0])
    c = z - pin * z.dot(pin)
    c /= np.linalg.norm(c)
    roll = ankle + dims["ankle_drop"] * c
    sole = roll + dims["foot_drop"] * z
    return {"hip": hip, "abduct": ab, "knee": knee, "hock": hock, "ankle": ankle, "roll": roll, "sole": sole, "pin": pin}


def ground(hip, dims, pose, sx):
    return float(chain(hip, dims, pose, sx)["sole"][2])


def fit(hip, dims, sx, residual, start, stand=400.0):
    """The pose that makes `residual(chain) -> array` least while the sole stands on the ground (`stand` is the
    weight of a metre off it, in the residual's own unit). Returns (pose, residual at it, the sole's height)."""
    import camsolve

    def f(q):
        c = chain(hip, dims, q, sx)
        return np.concatenate([np.ravel(residual(c)), [stand * c["sole"][2]]])
    q, _ = camsolve.lm(f, list(start))
    c = chain(hip, dims, q, sx)
    return tuple(float(v) for v in q), np.ravel(residual(c)), float(c["sole"][2])


def to_points(c, side):
    s = side.lower()
    return {f"{k}_{s}": [float(v) for v in c[k]] for k in ("hip", "knee", "hock", "ankle")}


# --- inside Blender ---------------------------------------------------------------------------------------------

def _aim(part, direction):
    import mechlib as M
    return M.aim_roll(part, (0, 0, 1), tuple(float(v) for v in direction))


def _pose_leg(leg, hip, dims, pose, sx):
    import mechlib as M
    down, fwd, thigh, pin = _basis(pose, sx)
    d = lambda r: math.cos(math.radians(r)) * thigh + math.sin(math.radians(r)) * fwd  # noqa: E731
    _aim(leg["hip"], down)
    _aim(leg["thigh"], thigh)
    _aim(leg["shin"], d(pose[2]))
    _aim(leg["cannon"], d(pose[3]))
    _aim(leg["ankle"], (0, 0, -1))
    if leg.get("foot") is not None:
        _aim(leg["foot"], (0, 0, -1))
    leg["pose"] = tuple(pose)
    M.update()


def build(cfg):
    """cfg: hip (x, y, z) of the right hip's pitch pin; dims (chain's); widths {"thigh": (width, depth), "shin":
    ..., "cannon": ...}; pin_r; cross (the crosses' width); axle {r, block, hub}; pose {"L": ..., "R": ...}; mat."""
    import mechlib as M
    from mathutils import Matrix
    hx, hy, hz = cfg["hip"]
    pin, dims, mat = cfg["pin_r"], cfg["dims"], cfg.get("mat", "gunmetal")
    pelvis = M.place("axle", "Pelvis", mat=mat, span=2 * hx, pin_r=pin, **cfg.get("axle", {}))
    pelvis.matrix_world = Matrix.Translation((0.0, hy, hz))
    M.update()
    legs = {}
    for side, sx in (("L", -1.0), ("R", 1.0)):
        leg = {"sx": sx}
        leg["hip"] = M.attach(M.place("cross", f"Leg{side}.Hip", mat=mat, drop=dims["hip_drop"], width=cfg["cross"], pin_r=pin), "tongue", pelvis, "hinge_l" if sx < 0 else "hinge_r", 0.0)
        parent, socket = leg["hip"], "clevis"
        for name in ("thigh", "shin", "cannon"):
            w, d = cfg["widths"][name]
            link = M.place("link", f"Leg{side}.{name.capitalize()}", mat=mat, length=dims[name], width=w, depth=d, pin_r=pin)
            M.attach(link, "tongue_roll" if name == "thigh" else "tongue", parent, socket, 0.0)
            leg[name] = link
            parent, socket = link, "clevis"
        leg["ankle"] = M.attach(M.place("cross", f"Leg{side}.Ankle", mat=mat, drop=dims["ankle_drop"], width=cfg["cross"], pin_r=pin), "tongue", leg["cannon"], "clevis", 0.0)
        leg["foot"] = None
        _pose_leg(leg, (sx * hx, hy, hz), dims, cfg["pose"][side], sx)
        legs[side] = leg
    return {"pelvis": pelvis, "legs": legs, "cfg": cfg}


def pose(body, poses):
    hx, hy, hz = body["cfg"]["hip"]
    for side, leg in body["legs"].items():
        _pose_leg(leg, (leg["sx"] * hx, hy, hz), body["cfg"]["dims"], poses[side], leg["sx"])


def limits(body, poses, rest, margin=MARGIN):
    """State every leg joint's record: the legs are walked through `poses` ({name: {"L": pose, "R": pose}}), each
    joint's limits are the span of its rolls over them with the joint's margin to spare, and the legs are left at
    poses[rest]. Call it once the feet hang (leg["foot"] set). Returns {object name: (mechanism, lo, hi)}."""
    import bpy
    seen = {}
    for name in [k for k in poses if k != rest] + [rest]:
        pose(body, poses[name])
        for leg in body["legs"].values():
            for key, joint in zip(("hip", "thigh", "shin", "cannon", "ankle", "foot"), JOINTS):
                obj = leg.get(key)
                if obj is not None:
                    seen.setdefault(obj.name, (obj, joint, []))[2].append(float(obj["kit_roll"]))
    out = {}
    for obj, joint, rolls in seen.values():
        r = rolls[-1]
        near = [r + ((v - r + 180.0) % 360.0 - 180.0) for v in rolls]
        lo, hi = max(min(near) - margin[joint], -359.0), min(max(near) + margin[joint], 359.0)
        if "FINISHED" not in bpy.ops.brokkr_kitbash.joint(object_name=obj.name, record=json.dumps({"limits": [lo, hi], "mechanism": joint})):
            raise SystemExit(f"joint record refused on {obj.name}")
        out[obj.name] = (joint, lo, hi)
    return out


def joint_points(body):
    import mechlib as M
    M.update()
    out = {}
    for side, leg in body["legs"].items():
        s = side.lower()
        out[f"hip_{s}"] = tuple(leg["hip"].matrix_world.translation)
        for key, name in (("thigh", "knee"), ("shin", "hock"), ("cannon", "ankle")):
            out[f"{name}_{s}"] = tuple(M.sockets(leg[key])["clevis"].translation)
    return out


report = DG.report
