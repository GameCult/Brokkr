"""A biped whose every joint is a kit pin with a joint record. Runs inside Blender beside mechlib.

mechlib.biped hangs each leg on a slew ring's flange, and a flange is a rigid socket: brokkr_kitbash.joint refuses it,
so that skeleton reports no hip, waist or shoulder. Here every degree of freedom rides a `pivot` socket (the kit's
revolute type), so brokkr_kitbash.joints reports the whole figure and brokkr_kitbash.roll drives it inside limits.
Ruling aetheria-release:ruling:mech-joints-match-concept-mechanically.

The kit (gen_kit.py) holds the two parts this needs beside link, cross and feet.py's foot_core:
  hipbeam   the root: hip_l, hip_r (fore-and-aft pins: splay) and waist (a vertical pin: the torso's yaw)
  trunk     base on the waist pin; shoulder_l, shoulder_r (fore-and-aft pins: abduction)

A limb is cross -> link -> link: the cross swings on the root's fore-and-aft pin (splay or abduction) and carries the
upper link on its own cross pin (pitch); the lower link hinges on the upper's clevis (knee or elbow). An ankle is a
second cross (pitch, then roll) under the shin, carrying a feet.py foot by tongue_roll.

  record(obj, mechanism, lo, hi, toward)   brokkr_kitbash.joint: limits lo..hi degrees about the roll the part stands
                                       at, positive swinging its far end toward a world direction
  limb(tag, parent, socket, points, lengths, girth, pin_r, cross, names, limits)   -> {cross, upper, lower}
  ankle(tag, shin, foot, drop, pin_r, limits)                                      -> the ankle's cross
  frame(part)                          a link's authoring frame in the world: origin on its proximal pin, z up the
                                       link, y forward, x to the mech's right (the kit's own is z down the link)
  adopt(host, objects)                 parent finished world-space objects to a kit part, where they stand
  joints(root)                         the kit's joints report (brokkr.joints version 1) of the tree under root
"""
import json

import bpy
from mathutils import Matrix, Vector

import mechlib as M

TURN = Matrix.Diagonal((-1.0, 1.0, -1.0, 1.0))    # half a turn about y: the kit link's frame to the authoring frame


def record(obj, mechanism, lo, hi, toward=None):
    """Limits lo..hi degrees about the roll the part stands at. With `toward` (a world direction) positive is the
    sense that swings the part's far end (its own +z) that way; without, it is the roll's own sense."""
    roll = float(obj["kit_roll"])
    if toward is not None:
        M.update()
        before = obj.matrix_world.to_3x3() @ Vector((0, 0, 1))
        M.reroll(obj, roll + 2.0)
        after = obj.matrix_world.to_3x3() @ Vector((0, 0, 1))
        M.reroll(obj, roll)
        if (after - before).dot(Vector(toward)) < 0:
            lo, hi = -hi, -lo
        roll = float(obj["kit_roll"])
    a, b = roll + lo, roll + hi
    while b > 360.0:
        a, b = a - 360.0, b - 360.0
    while a < -360.0:
        a, b = a + 360.0, b + 360.0
    if "FINISHED" not in bpy.ops.brokkr_kitbash.joint(object_name=obj.name, record=json.dumps({"limits": [a, b], "mechanism": mechanism})):
        raise SystemExit(f"joint record {obj.name} refused")
    obj["bk_rest"] = roll
    return obj


def limb(tag, parent, socket, points, lengths, girth, pin_r, cross=(0.3, 0.5), names=("hip_splay", "hip_pitch", "knee"),
         limits=((-12, 25), (-60, 40), (-100, 5)), toward=(None, None, None), mat="frame", splay_at=0):
    """points: the world points the cross, the upper link and the lower link each aim their length at (the upper
    pin's side of the mid joint, the mid joint, the end joint). lengths (upper, lower); girth [(width, depth)] * 2. The whole limb lies in one
    plane through the root pin: `splay_at` says which point that plane is turned to pass through (0 the mid joint, 1 the end)."""
    mid, end = (Vector(p) for p in points)
    cr = M.attach(M.place("cross", f"{tag}.Cross", mat="machine", drop=cross[0], width=cross[1], pin_r=pin_r), "tongue", parent, socket)
    M.aim_roll(cr, (0, 0, 1), (mid, end)[splay_at] - cr.matrix_world.translation)      # the limb's plane passes through this point
    record(cr, names[0], *limits[0], toward=toward[0])
    up = M.attach(M.place("link", f"{tag}.Upper", mat=mat, length=lengths[0], width=girth[0][0], depth=girth[0][1], pin_r=pin_r), "tongue", cr, "clevis")
    M.aim_roll(up, (0, 0, 1), mid - up.matrix_world.translation)
    record(up, names[1], *limits[1], toward=toward[1])
    lo = M.attach(M.place("link", f"{tag}.Lower", mat=mat, length=lengths[1], width=girth[1][0], depth=girth[1][1], pin_r=pin_r), "tongue", up, "clevis")
    M.aim_roll(lo, (0, 0, 1), end - lo.matrix_world.translation)
    record(lo, names[2], *limits[2], toward=toward[2])
    return {"cross": cr, "upper": up, "lower": lo}


def ankle(tag, shin, foot_core, drop, pin_r, width, limits=((-35, 35), (-15, 15))):
    cr = M.attach(M.place("cross", f"{tag}.Ankle", mat="machine", drop=drop, width=width, pin_r=pin_r), "tongue", shin, "clevis")
    M.aim_roll(cr, (0, 0, 1), (0, 0, -1))
    record(cr, "ankle_pitch", *limits[0])
    M.attach(foot_core, "tongue_roll", cr, "clevis")
    M.aim_roll(foot_core, (0, 0, 1), (0, 0, -1))
    record(foot_core, "ankle_roll", *limits[1])
    return cr


def frame(part):
    M.update()
    return part.matrix_world @ TURN


def adopt(host, objects):
    M.update()
    inv = host.matrix_world.inverted()
    for o in objects:
        if o.parent is None and o is not host:
            world = o.matrix_world.copy()
            o.parent = host
            o.matrix_parent_inverse = Matrix.Identity(4)
            o.matrix_basis = inv @ world
    M.update()


class Adopt:
    """with Adopt(host): everything made inside, left without a parent, is parented to the kit part where it stands."""

    def __init__(self, host):
        self.host = host

    def __enter__(self):
        self.before = set(bpy.data.objects)
        return self

    def __exit__(self, *exc):
        if exc[0] is None:
            adopt(self.host, [o for o in bpy.data.objects if o not in self.before and not o.get("stage")])


def joints(root):
    bpy.ops.brokkr_kitbash.joints(object_name=root.name)
    return json.loads(getattr(bpy.context.window_manager, "brokkr_mesh_polish_result"))
