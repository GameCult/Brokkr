"""A hand whose every knuckle is a kit pin with a joint record. Runs inside Blender beside mechlib and bipedkit.

hands.py draws a hand as jointlib geometry: it closes by a curl, but brokkr_kitbash.joints reports none of it. Here
the palm is a kit part (gen_kit.py: palm, a tongue on the wrist's pin, four finger clevises and a thumb clevis) and
every phalanx a kit link (the last a toe) on a pivot, each with limits, so the report carries the wrist, twelve finger
joints and two thumb joints, and brokkr_kitbash.roll closes a finger inside its limits.
Ruling aetheria-release:ruling:mech-joints-match-concept-mechanically.

  hand(name, forearm, ...)   -> {"palm", "fingers" [[seg, seg, seg] * 4], "thumb" [seg, seg], "face" (world, where the
                             palm's face looks), "objects" (the armour plates, each parented to its segment)}
"""
import math

from mathutils import Matrix, Vector

import bipedkit as BK
import mechlib as M

T = Matrix.Translation


def _aim(seg, direction):
    M.aim_roll(seg, (0, 0, 1), Vector(direction))
    M.update()


def hand(name, forearm, socket="clevis", width=0.72, drop=0.5, depth=0.24, pin_r=0.09, finger=(0.34, 0.26, 0.2), finger_w=0.15, curl=(18.0, 24.0, 20.0), wrist=0.0,
         thumb=(0.3, 0.24), thumb_out=40.0, plate="khaki", plate2="olive_light"):
    """LEFT FOREARM - MANIPULATOR & ENERGY inset (PALADIN, 27.webp): a broad armoured palm under the forearm's end,
    four fingers of three phalanges, a thumb of two on the inboard edge. `curl` is each phalanx's bend as it stands,
    `wrist` the palm's swing forward. The palm's face is its side to the mech's rear, as a hanging hand's is."""
    fp = 0.42 * pin_r
    palm = M.place("palm", f"{name}.Palm", mat="gunmetal", width=width, drop=drop, depth=depth, pin_r=pin_r, finger_pin_r=fp)
    M.attach(palm, "tongue", forearm, socket, 0.0)
    M.update()
    along = (forearm.matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized()       # a kit link runs along its own +z
    fore = Vector((0, 1, 0)) - along * along.y
    fore.normalize()
    _aim(palm, along * math.cos(math.radians(wrist)) + fore * math.sin(math.radians(wrist)))
    BK.record(palm, "wrist_pitch", -40, 40, toward=fore)
    R = palm.matrix_world.to_3x3()
    down, face = (R @ Vector((0, 0, 1))).normalized(), (R @ Vector((0, -1, 0))).normalized()
    if face.y > 0:                  # the palm's face is whichever of its broad sides looks to the mech's rear
        face = -face
    side = (R @ Vector((1, 0, 0))).normalized()
    fingers, objects = [], []

    def armour(seg, length, w, d, last=False):
        """A plate on the segment's back (the side away from the palm's face), a knuckle cap over its pin."""
        back = -1.0 if (seg.matrix_world.to_3x3() @ Vector((0, 1, 0))).dot(face) > 0 else 1.0
        g = M.Geo()
        g.prism(M.frame_at((0, back * (0.5 * d + 0.004), 0.52 * length), (0, back, 0), (0, 0, 1)), M.rect(1.08 * w, 0.74 * length, 0.18 * w), 0.05, 0.02)
        g.prism(M.frame_at((0, back * (0.5 * d + 0.03), 0.02), (0, back, 0.5), (0, 0, 1)), M.rect(1.12 * w, 0.4 * w + 0.2 * length, 0.2 * w), 0.045, 0.018)
        if last:
            g.prism(M.frame_at((0, 0, 0.98 * length), (0, 0, 1), (0, 1, 0)), M.rect(0.9 * w, 0.8 * d, 0.2 * w), 0.05, 0.03)
        o = g.to_object(seg.name + ".plate", plate, seg, 1.0)
        for p in o.data.polygons:
            p.use_smooth = False
        objects.append(o)

    for k, key in enumerate("abcd"):
        parent, sock, bend, segs = palm, f"finger_{key}", 0.0, []
        w = finger_w * (0.94 if k in (0, 3) else 1.0)
        for j, length in enumerate(finger):
            length = length * (0.9 if k == 3 else 1.0)
            seg = M.place("toe" if j == len(finger) - 1 else "link", f"{name}.F{k}.{j}", mat="gunmetal", length=length, width=w, depth=0.9 * w, pin_r=fp)
            M.attach(seg, "tongue", parent, sock, 0.0)
            bend += curl[j]
            a = math.radians(bend)
            _aim(seg, down * math.cos(a) + face * math.sin(a))
            BK.record(seg, "finger_curl", -curl[j] - 4.0, 92.0 - curl[j], toward=face)
            armour(seg, length, w, 0.9 * w, last=j == len(finger) - 1)
            segs.append(seg)
            parent, sock = seg, "clevis"
        fingers.append(segs)
    segs, parent, sock, lean = [], palm, "thumb", thumb_out
    for j, length in enumerate(thumb):
        seg = M.place("toe" if j == len(thumb) - 1 else "link", f"{name}.Thumb.{j}", mat="gunmetal", length=length, width=1.1 * finger_w, depth=finger_w, pin_r=fp)
        M.attach(seg, "tongue", parent, sock, 0.0)
        a = math.radians(lean)
        _aim(seg, down * math.cos(a) + side * math.sin(a))
        BK.record(seg, "thumb_swing" if j == 0 else "thumb_curl", -lean - 5.0 if j == 0 else -20.0, 50.0 if j == 0 else 60.0, toward=-side if j == 0 else face)
        armour(seg, length, 1.1 * finger_w, finger_w, last=j == len(thumb) - 1)
        segs.append(seg)
        parent, sock, lean = seg, "clevis", lean - 25.0
    g = M.Geo()                                                 # the palm's back plate and its knuckle guard
    g.prism(M.frame_at((0, 0.5 * depth + 0.004, 0.52 * drop), (0, 1, 0), (0, 0, 1)), M.rect(1.06 * width, 0.8 * drop, 0.12 * width), 0.07, 0.03)
    g.prism(M.frame_at((0, 0.5 * depth + 0.03, 0.96 * drop), (0, 1, -0.45), (0, 0, 1)), M.rect(1.1 * width, 0.3 * drop, 0.06 * width), 0.06, 0.025)
    back = g.to_object(f"{name}.Palm.plate", plate, palm, 1.0)
    g = M.Geo()
    g.prism(M.frame_at((0, 0.5 * depth + 0.07, 0.5 * drop), (0, 1, 0), (0, 0, 1)), M.rect(0.62 * width, 0.42 * drop, 0.08 * width), 0.04, 0.015)
    step = g.to_object(f"{name}.Palm.step", plate2, palm, 1.0)
    for o in (back, step):
        if face.dot(palm.matrix_world.to_3x3() @ Vector((0, 1, 0))) > 0:      # the plate on the back, whichever way the palm was turned
            o.matrix_basis = Matrix.Diagonal((1.0, -1.0, 1.0, 1.0))
        for p in o.data.polygons:
            p.use_smooth = False
        objects.append(o)
    M.update()
    return {"palm": palm, "fingers": fingers, "thumb": segs, "face": face, "objects": objects}
