"""R-3's skeleton as kit parts with joint records: the pose is the joints' values, set by brokkr_kitbash.roll.

The skeleton skel3d reads off the sheet is points. Here it becomes a tree of kit parts hung socket to socket on
revolute sockets, one axis a connection, so every degree of freedom of the machine is a Brokkr joint record with
stated limits and a mechanism label (brokkr_kitbash.joint), and a pose is a set of rolls (brokkr_kitbash.roll):
r3.py stands the tree as the elevations have it, then rolls it onto the hero view's stride (r3_pose.py, solved at
the kept hero camera). brokkr_kitbash.joints reports the tree as brokkr.joints version 1.

The kit is kits/r3bones.v0.json, written by write_kit() into the Brokkr surface the build loads (an experiment's
kit, as gen_kit.py's mech kit is). Three parts, every socket a `pivot` (revolute) of one size:

  pelvis   the root, at the middle of the hip axis: hip_l, hip_r (axis x), waist (axis z)
  trunk    waist to shoulders and neck: in_z; shoulder_l, shoulder_r (axis x), neck (axis z)
  bone     a limb segment hanging from its origin down -z to `length`: in_x, in_y, in_z at the origin, out_x,
           out_y, out_z at the tip. A bone of length 0 is one axis of a joint with more than one.

A bone's frame at roll 0 is its parent's (FLIP is built into the in_ sockets), so a joint with three axes is
X then Y then Z: R = Rx(a) Ry(b) Rz(c). Chains: hip pitch (x), hip roll (y), thigh = hip yaw (z), shin = knee (x),
ankle pitch (x), ankle roll (y), foot = ankle yaw (z); shoulder pitch (x), shoulder roll (y), upper arm = yaw (z),
forearm = elbow (x); head = neck pan (z). The foot's bone is level by construction of its three angles.

  build(pose)             -> {name: object}: the tree, stood at `pose` ({joint: [x, y, z]}, skel3d's names)
  pose(bones, pose)       roll the standing tree onto another pose; returns the worst miss of a joint, metres
  report(bones)           the brokkr.joints report (a dict)
"""
import json
import math

import bpy
from mathutils import Matrix, Vector

import mechlib as M

KIT = "r3bones"
PIN = 0.05
# joint: (limits in degrees, mechanism label). The legs' are r3_pose.LIMITS: the solve and the record agree.
RECORDS = {"hip_pitch": ((-35.0, 70.0), "hip_pitch"), "hip_roll": ((-22.0, 22.0), "hip_roll"), "hip_yaw": ((-35.0, 35.0), "hip_yaw"), "knee": ((-125.0, 0.0), "knee"),
           "ankle_pitch": ((-45.0, 45.0), "ankle_pitch"), "ankle_roll": ((-25.0, 25.0), "ankle_roll"), "ankle_yaw": ((-45.0, 45.0), "ankle_yaw"),
           "shoulder_pitch": ((-170.0, 170.0), "shoulder_pitch"), "shoulder_roll": ((-80.0, 80.0), "shoulder_roll"), "shoulder_yaw": ((-170.0, 170.0), "shoulder_yaw"), "elbow": ((-5.0, 150.0), "elbow"),
           "neck": ((-120.0, 120.0), "neck_pan"), "waist": ((-60.0, 60.0), "waist")}


def write_kit():
    def P(name, lo, hi, default):
        return {"name": name, "type": "number", "min": lo, "max": hi, "default": default, "doc": name}

    def S(name, at, z, y):
        return {"name": name, "type": "pivot", "size": PIN, "at": at, "z": z, "y": y}

    stub = {"shape": "box", "size": [0.02, 0.02, 0.02], "at": [0, 0, 0]}
    kit = {"schema": "brokkr.kit.v0", "kit": KIT, "doc": "R-3's skeleton: a revolute socket an axis, metres. An armature, not machinery: hidden from renders.",
           "socketTypes": {"pivot": {"match": "equal", "dof": "revolute", "doc": "pin joint; size is the pin diameter"}},
           "parts": [
               {"name": "pelvis", "doc": "The root at the middle of the hip axis (x): a hip socket each side, the waist above.",
                "params": [P("half", 0.05, 3.0, 0.4), P("waist_y", -2.0, 2.0, 0.0), P("waist_z", 0.0, 3.0, 0.3)], "shapes": [stub],
                "sockets": [S("hip_l", ["-half", 0, 0], "+x", "+y"), S("hip_r", ["half", 0, 0], "+x", "+y"), S("waist", [0, "waist_y", "waist_z"], "+z", "+y")]},
               {"name": "trunk", "doc": "Waist (origin) to the shoulders' axis and the neck.",
                "params": [P("sx", 0.05, 3.0, 0.6), P("sy", -2.0, 2.0, 0.0), P("sz", 0.0, 4.0, 0.9), P("ny", -2.0, 2.0, 0.0), P("nz", 0.0, 4.0, 1.1)], "shapes": [stub],
                "sockets": [S("in_z", [0, 0, 0], "-z", "+y"), S("shoulder_l", ["-sx", "sy", "sz"], "+x", "+y"), S("shoulder_r", ["sx", "sy", "sz"], "+x", "+y"), S("neck", [0, "ny", "nz"], "+z", "+y")]},
               {"name": "bone", "doc": "A limb segment from its origin down -z to `length`; 0 for one axis of a joint with several.",
                "params": [P("length", 0.0, 6.0, 1.0)], "shapes": [{"shape": "box", "size": [0.02, 0.02, "length+0.02"], "at": [0, 0, "-0.5*length"]}],
                "sockets": [S("in_x", [0, 0, 0], "-x", "+y"), S("in_y", [0, 0, 0], "-y", "+z"), S("in_z", [0, 0, 0], "-z", "+y"),
                            S("out_x", [0, 0, "-length"], "+x", "+y"), S("out_y", [0, 0, "-length"], "+y", "+z"), S("out_z", [0, 0, "-length"], "+z", "+y")]}]}
    path = M.SURFACE / "brokkr_kitbash" / "kits" / f"{KIT}.v0.json"
    text = json.dumps(kit, indent=1)
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8")
    return path


def _xyz(R):
    """(a, b, c) degrees with R = Rx(a) Ry(b) Rz(c)."""
    b = math.asin(max(-1.0, min(1.0, R[0][2])))
    return math.degrees(math.atan2(-R[1][2], R[2][2])), math.degrees(b), math.degrees(math.atan2(-R[0][1], R[0][0]))


def _frame(top, mid, low, right=(1, 0, 0), was=None):
    """The rotation of a segment hanging from `top` to `mid`, whose hinge at `mid` carries the next on to `low`:
    z from mid up to top, x the hinge's axis (the bend's own where the limb is bent 3 degrees or more, else `was`
    or the mech's right squared off), y = z cross x."""
    z = (Vector(top) - Vector(mid)).normalized()
    s = (Vector(low) - Vector(mid)).normalized()
    x = (-z).cross(s)
    if x.length < math.sin(math.radians(3.0)):
        x = Vector(was if was is not None else right)
    if x.dot(Vector(right)) < 0:
        x = -x
    x = (x - z * x.dot(z)).normalized()
    return Matrix((x, z.cross(x), z)).transposed()


def angles(pose):
    """{joint: degrees} of a pose, skel3d's joint names: the values of every revolute connection of the tree."""
    V = {k: Vector(v) for k, v in pose.items()}
    out = {"waist": 0.0, "neck": math.degrees(math.atan2(-(V["head"] - V["neck"]).x, 1.0)) * 0.0}
    I = Matrix.Identity(3)
    for s, sx in (("_l", -1), ("_r", 1)):
        thigh = _frame(V["hip" + s], V["knee" + s], V["ankle" + s])
        a, b, c = _xyz(I.inverted() @ thigh)
        shin_z = (V["knee" + s] - V["ankle" + s]).normalized()
        knee = math.degrees(math.atan2((thigh.inverted() @ shin_z).y * -1.0, (thigh.inverted() @ shin_z).z))
        shin = thigh @ Matrix.Rotation(math.radians(knee), 3, "X")
        toe = V["toe" + s] - V["ankle" + s]
        y = Vector((toe.x, toe.y, 0)).normalized()
        foot = Matrix((y.cross(Vector((0, 0, 1))), y, Vector((0, 0, 1)))).transposed()
        fa, fb, fc = _xyz(shin.inverted() @ foot)
        out.update({"hip_pitch" + s: a, "hip_roll" + s: b, "hip_yaw" + s: c, "knee" + s: knee, "ankle_pitch" + s: fa, "ankle_roll" + s: fb, "ankle_yaw" + s: fc})
        upper = _frame(V["shoulder" + s], V["elbow" + s], V["wrist" + s])
        a, b, c = _xyz(upper)
        fore_z = (V["elbow" + s] - V["wrist" + s]).normalized()
        elbow = math.degrees(math.atan2(-(upper.inverted() @ fore_z).y, (upper.inverted() @ fore_z).z))
        out.update({"shoulder_pitch" + s: a, "shoulder_roll" + s: b, "shoulder_yaw" + s: c, "elbow" + s: elbow})
    return out


CHAINS = (("hip_pitch", "in_x", None, 0.0), ("hip_roll", "in_y", "out_y", 0.0), ("hip_yaw", "in_z", "out_z", "thigh"), ("knee", "in_x", "out_x", "shin"),
          ("ankle_pitch", "in_x", "out_x", 0.0), ("ankle_roll", "in_y", "out_y", 0.0), ("ankle_yaw", "in_z", "out_z", "foot"))
ARM = (("shoulder_pitch", "in_x", None, 0.0), ("shoulder_roll", "in_y", "out_y", 0.0), ("shoulder_yaw", "in_z", "out_z", "upper"), ("elbow", "in_x", "out_x", "fore"))
NAMES = {"hip_yaw": "Thigh", "knee": "Shin", "ankle_yaw": "Foot", "shoulder_yaw": "UpperArm", "elbow": "Forearm"}


def _record(obj, key):
    limits, label = RECORDS[key]
    result = bpy.ops.brokkr_kitbash.joint(object_name=obj.name, record=json.dumps({"limits": list(limits), "mechanism": label}))
    if "FINISHED" not in result:
        raise SystemExit(f"joint record on {obj.name}: {result}")


def build(pose):
    """The tree stood at `pose`. Returns {name: object}: Pelvis, Trunk, Head, and a side's ThighL, ShinL, FootL,
    UpperArmL, ForearmL (and R) are the hosts a part is built on; the single-axis bones between are Bone.<joint>."""
    write_kit()
    V = {k: Vector(v) for k, v in pose.items()}
    A = angles(pose)
    mid = (V["hip_l"] + V["hip_r"]) / 2
    waist, sh, neck = V["waist"] - mid, V["shoulder_r"] - V["waist"], V["neck"] - V["waist"]
    bones = {}

    def place(part, name, **params):
        obj = M.place(part, name, kit=KIT, mat="frame", **params)
        obj.hide_render = True
        obj["armature"] = 1
        bones[name] = obj
        return obj

    pel = place("pelvis", "Pelvis", half=V["hip_r"].x, waist_y=waist.y, waist_z=waist.z)
    pel.matrix_world = Matrix.Translation(mid)
    M.update()
    trunk = M.attach(place("trunk", "Trunk", sx=sh.x, sy=sh.y, sz=sh.z, ny=neck.y, nz=neck.z), "in_z", pel, "waist", A["waist"])
    _record(trunk, "waist")
    head = M.attach(place("bone", "Head", length=0.0), "in_z", trunk, "neck", 0.0)
    _record(head, "neck")
    for s, sx in (("_l", -1), ("_r", 1)):
        tag = s[1:].upper()
        lengths = {"thigh": (V["knee" + s] - V["hip" + s]).length, "shin": (V["ankle" + s] - V["knee" + s]).length, "foot": 0.0,
                   "upper": (V["elbow" + s] - V["shoulder" + s]).length, "fore": (V["wrist" + s] - V["elbow" + s]).length}
        for chain, root, socket in ((CHAINS, pel, "hip" + s), (ARM, trunk, "shoulder" + s)):
            parent, parent_socket = root, socket
            for key, child_socket, out_socket, length in chain:
                name = NAMES[key] + tag if key in NAMES else f"Bone.{key}{s}"
                obj = place("bone", name, length=lengths[length] if isinstance(length, str) else 0.0)
                M.attach(obj, child_socket, parent, out_socket or parent_socket, A[key + s])
                _record(obj, key)
                obj["joint"] = key + s
                parent = obj
    M.update()
    return bones


def miss(bones, pose):
    """The worst distance, metres, between the tree's joints and a pose's."""
    M.update()
    worst = 0.0
    for s in ("_l", "_r"):
        tag = s[1:].upper()
        for name, joint in (("Thigh", "hip"), ("Shin", "knee"), ("Foot", "ankle"), ("UpperArm", "shoulder"), ("Forearm", "elbow")):
            worst = max(worst, (bones[name + tag].matrix_world.translation - Vector(pose[joint + s])).length)
    return worst


def pose(bones, to):
    """Roll the tree onto pose `to` (brokkr_kitbash.roll, a joint at a time; a value outside its record's limits is
    refused by the kit, and that refusal stops the build). Returns miss()."""
    A = angles(to)
    for obj in bones.values():
        key = obj.get("joint")
        if key:
            result = bpy.ops.brokkr_kitbash.roll(object_name=obj.name, roll=A[key])
            if "FINISHED" not in result:
                raise SystemExit(f"roll {obj.name} to {A[key]:.1f}: {result}")
    return miss(bones, to)


def report(bones):
    result = bpy.ops.brokkr_kitbash.joints(object_name=bones["Pelvis"].name)
    if "FINISHED" not in result:
        raise SystemExit(f"joints report: {result}")
    return json.loads(getattr(bpy.context.window_manager, M.KB.RESULT))
