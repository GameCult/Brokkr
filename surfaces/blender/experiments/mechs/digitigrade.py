"""Digitigrade legs: skeleton.py's and mechlib.lay's biped generalised to a leg of THREE links and FOUR joints, hip,
knee, hock and ankle, every one a kit pivot with a joint record. RAPTOR (sheet 38) is the first user; any long-bodied
walker whose leg folds in a Z can lay itself on it.

What the biped tools assume, and what this module does instead:

  skeleton.py   PAIRS has no hock, and solve() takes heights and half-spans from the REAR view and gives no depth.
                A digitigrade leg IS its depth: the Z it folds in lies in the side view. Here the SIDE view's marks
                give each joint (y, z) and the front or rear view gives the half-span.
  mechlib.lay   two links per leg, and a hip that is a flange on a slew ring (kit saddle + thigh): a flange is a
                rigid connection, so the hip's pitch carried no joint record. Here the pelvis is the kit's `axle`
                (gen_kit.py), a beam with a pin at each end, and the leg is three kit `link`s tongue to clevis, so
                hip, knee and hock are revolute connections; the foot's core (feet.Foot) hangs on the last clevis
                and is the ankle.
  one pose      a sheet's views are not one pose (RAPTOR's side view strides left leg back, its hero right leg
                back, its front view stands): a pose here is data, {side: (hip, knee, hock) link angles}, and
                pose() writes it to the kit joints, so one build is photographed in each view's pose.

Plain Python (no Blender):
  CHAIN, SEGMENTS            the joints' and links' names
  chain(hip, lengths, a)     the joints' (y, z) for link angles a (degrees from hanging straight down, positive
                             swinging the link's far end forward)
  fit(hip, marks, lengths)   the angles that lay links of fixed lengths nearest a view's marked joints (the ankle
                             weighs most: the foot must stand where it is drawn)
  lengths(marks)             the links' lengths as marked, per leg: what the sheet says before a choice is made
  world(hip_x, hip, lengths, pose)   {hip_l: (x, y, z), knee_l: ...} of a pose: what a camera solve reads

Inside Blender, over mechlib and the kit:
  build(cfg)                 the axle and both legs at cfg["pose"]; {"pelvis", "legs": {side: {"links", "angles", "foot"}}}
  pose(body, angles)         re-pose the legs (brokkr_kitbash.aim per link, hip outward) and level the feet
  limits(body, poses, rest)  each joint's record (mechanism hip / knee / hock / ankle), its limits the span of the
                             poses the sheet draws
  joint_points(body)         the joints' world positions, named as world() names them
  carry(objects, link)       parent world-authored armour to a link where it stands, so it follows every pose
  report(body)               brokkr_kitbash.joints of the tree: the kit's own account of every joint
"""
import json
import math

import numpy as np

CHAIN = ("hip", "knee", "hock", "ankle")
SEGMENTS = (("thigh", "hip", "knee"), ("shin", "knee", "hock"), ("cannon", "hock", "ankle"))
LIMITS = {"hip": (-50.0, 50.0), "knee": (-55.0, 55.0), "hock": (-60.0, 60.0), "ankle": (-40.0, 40.0)}     # degrees about the rest pose


def chain(hip, lengths, angles):
    p = [np.asarray(hip, float)]
    for length, a in zip(lengths, angles):
        a = math.radians(a)
        p.append(p[-1] + length * np.array([math.sin(a), -math.cos(a)]))
    return np.array(p)


def lengths(marks):
    """A marked leg's link lengths: {"hip": (y, z), "knee": ..., "hock": ..., "ankle": ...} to (thigh, shin, cannon)."""
    return tuple(float(np.linalg.norm(np.subtract(marks[b], marks[a]))) for _, a, b in SEGMENTS)


def fit(hip, marks, links, weights=(1.0, 1.0, 3.0)):
    """The link angles (degrees) at which links of fixed lengths lie nearest the marked knee, hock and ankle.
    Starts from the marked directions; returns (angles, the joints' misses in metres)."""
    import camsolve
    want = np.array([marks[k] for k in CHAIN[1:]], float)
    start = [math.degrees(math.atan2(b[0] - a[0], a[1] - b[1])) for a, b in zip([hip, *want[:-1]], want)]
    w = np.sqrt(np.array(weights))[:, None]
    p, _ = camsolve.lm(lambda a: ((chain(hip, links, a)[1:] - want) * w).ravel(), start)
    miss = np.linalg.norm(chain(hip, links, p)[1:] - want, axis=1)
    return tuple(float(v) for v in p), tuple(float(v) for v in miss)


def world(hip_x, hip, links, pose):
    """{joint_side: (x, y, z)} of a pose {"L": angles, "R": angles}: the legs stand in the planes x = -+hip_x."""
    out = {}
    for side, sx in (("l", -1.0), ("r", 1.0)):
        for name, (y, z) in zip(CHAIN, chain(hip, links, pose[side.upper()])):
            out[f"{name}_{side}"] = (sx * hip_x, float(y), float(z))
    return out


# --- inside Blender ---------------------------------------------------------------------------------------------

def _aim(link, angle):
    import mechlib as M
    a = math.radians(angle)
    return M.aim_roll(link, (0, 0, 1), (0.0, math.sin(a), -math.cos(a)))


def _record(obj, mechanism, limits=None):
    import bpy
    roll = float(obj["kit_roll"])
    lo, hi = limits or LIMITS[mechanism]
    lo, hi = max(roll + lo, -359.0), min(roll + hi, 359.0)
    bpy.ops.brokkr_kitbash.joint(object_name=obj.name, record=json.dumps({"limits": [lo, hi], "mechanism": mechanism}))
    return lo, hi


def build(cfg):
    """cfg: hip (x, y, z) of the right hip; links [(length, width, depth)] thigh, shin, cannon; pin_r; axle {r,
    block, hub}; pose {"L": (hip, knee, hock angles), "R": ...}; limits {joint: (lo, hi)} (default LIMITS); mat."""
    import mechlib as M
    from mathutils import Matrix
    hx, hy, hz = cfg["hip"]
    pin = cfg["pin_r"]
    pelvis = M.place("axle", "Pelvis", mat=cfg.get("mat", "gunmetal"), span=2 * hx, pin_r=pin, **cfg.get("axle", {}))
    pelvis.matrix_world = Matrix.Translation((0.0, hy, hz))
    M.update()
    legs = {}
    for side in ("L", "R"):
        parent, socket, links = pelvis, "hinge_l" if side == "L" else "hinge_r", []
        for (name, _, _), (length, width, depth), angle in zip(SEGMENTS, cfg["links"], cfg["pose"][side]):
            link = M.place("link", f"Leg{side}.{name.capitalize()}", mat=cfg.get("mat", "gunmetal"), length=length, width=width, depth=depth, pin_r=pin)
            M.attach(link, "tongue", parent, socket, 0.0)
            _aim(link, angle)
            links.append(link)
            parent, socket = link, "clevis"
        legs[side] = {"links": links, "angles": tuple(cfg["pose"][side]), "foot": None}
    return {"pelvis": pelvis, "legs": legs}


def pose(body, angles):
    """Write a pose {"L": (hip, knee, hock), "R": ...} to the legs' kit joints, then level each foot's core."""
    import mechlib as M
    for side, leg in body["legs"].items():
        for link, a in zip(leg["links"], angles[side]):
            _aim(link, a)
        leg["angles"] = tuple(angles[side])
        if leg["foot"] is not None:
            M.aim_roll(leg["foot"], (0, 0, 1), (0, 0, -1))
    M.update()


def limits(body, poses, rest, margin=15.0):
    """State every leg joint's record: the legs are walked through `poses` ({name: {"L": angles, "R": angles}}),
    each joint's limits are the span of its rolls over them with `margin` degrees to spare, and the legs are left
    at poses[rest]. A foot core set as a leg's "foot" (seated on the cannon's clevis and levelled) is its ankle.
    Call it once the feet hang: a record refuses a later roll outside it. Returns {object name: (lo, hi)}."""
    import bpy
    seen = {}
    for name in [k for k in poses if k != rest] + [rest]:
        pose(body, poses[name])
        for leg in body["legs"].values():
            for obj, joint in zip([*leg["links"], leg["foot"]], CHAIN):
                if obj is not None:
                    seen.setdefault(obj.name, (obj, joint, []))[2].append(float(obj["kit_roll"]))
    out = {}
    for obj, joint, rolls in seen.values():
        r = rolls[-1]
        near = [r + ((v - r + 180.0) % 360.0 - 180.0) for v in rolls]
        lo, hi = max(min(near) - margin, -359.0), min(max(near) + margin, 359.0)
        bpy.ops.brokkr_kitbash.joint(object_name=obj.name, record=json.dumps({"limits": [lo, hi], "mechanism": joint}))
        out[obj.name] = (lo, hi)
    return out


def joint_points(body):
    import mechlib as M
    M.update()
    out = {}
    for side, leg in body["legs"].items():
        s = side.lower()
        out[f"hip_{s}"] = tuple(leg["links"][0].matrix_world.translation)
        for link, name in zip(leg["links"], CHAIN[1:]):
            out[f"{name}_{s}"] = tuple(M.sockets(link)["clevis"].translation)
    return out


def carry(objects, link):
    """Parent objects authored in the world to a kit part where they stand."""
    import mechlib as M
    M.update()
    inv = link.matrix_world.inverted()
    for o in objects:
        if o is not None and o.parent is None:
            world = o.matrix_world.copy()
            o.parent = link
            o.matrix_parent_inverse = inv
            o.matrix_world = world
    M.update()
    return objects


def report(root):
    """brokkr_kitbash.joints of the tree under a kit part: {"joints": [...]} as the kit states them."""
    import bpy
    import mechlib as M
    bpy.ops.brokkr_kitbash.joints(object_name=root.name)
    return json.loads(getattr(bpy.context.window_manager, M.KB.RESULT))
