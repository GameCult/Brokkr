"""STAG's limb armour, pass 4 (images/37.webp): the thighs, shins, metatarsi, upper arms and the left forearm as hard
plates authored by their faces (hardplate.py, Paladin pass 3's method), over dark housings, with stepped, bolted
panels and fits on top. Pass 3 dressed each link with one octagonal block and a thin cage shell: at figure scale
the limbs read as bare tubes. The concept's thighs carry a tall shield with the stag's emblem over a plated
housing; its shins a knee guard and a greave; its lower legs a long front plate over exposed rams; its upper arms
plated shells. Runs inside Blender.

Where the numbers come from, said plainly: read by hand off the hero (the right thigh's shield about 75 px wide by
150 tall near 85 px a metre at the hips) and the rear three-quarter (the left thigh's shield 80 by 110 px at about
72 px a metre), and checked against the hero at its posed camera (stag_sheets: a first cut 1.04 m across the
shield drew the thighs a third wider than the sheet; built 0.8), the left elevation for depths. Nothing here is a fit: no plate was moved by a solver.

Frames: each table is in its link's frame (link_frame): origin on the link's upper pin, z up the link (the lower
pin at z = -length), y forward, x the mech's right; the left side is the right's mirror (hardplate.part's sx).
Every plate is hard (KINDS): the sheet draws each with a faceted outline. Tables are functions of the link's
length, so the hero's and the stance's builds carry the same plates.
"""
import math

from mathutils import Matrix, Vector

import hardplate as HP
import mechlib as M
from hardplate import CORE, FWD, P, P2, hexa, house, octa, slab

BOLTS = ("bolts", 0.07, 0.3)


def thigh(L):
    """Hero: the shield on the front and outer face, a tall elongated octagon from 0.3 m over the hip pin to just
    above the knee, the stag's emblem on it; rear three-quarter: the outer and rear plates, stepped. About 0.8 m
    across the shield (the hero's 75 px near 85 px a metre, turned), 0.95 m deep."""
    return [
        ("core", house([(0.0, 0.5, -0.3, 0.32, 0.1), (-0.45, 0.7, -0.42, 0.44, 0.14), (-L + 0.5, 0.64, -0.39, 0.41, 0.13), (-L + 0.2, 0.46, -0.29, 0.31, 0.08)])),
        ("Shield", slab((0.08, 0.54, -0.66), (0.32, 1, 0.04), octa(0.8, 1.92, 0.24, 0.2), 0.2, fit=[("mark", 0.0, 0.08), BOLTS])),
        ("ShieldStep", slab((0.1, 0.6, 0.04), (0.32, 1, 0.1), hexa(0.4, 0.26, 0.06), 0.1, mat=P2, clad=False, fit=[("slot", 0.0, 0.0, 0.24, 0.08)])),
        ("Outer", slab((0.39, -0.05, -0.78), (1, 0.05, 0.03), [(-0.42, 0.72), (0.26, 0.76), (0.42, 0.46), (0.42, -0.56), (0.26, -0.82), (-0.38, -0.72), (-0.47, -0.2)], 0.16,
                       right=FWD, fit=[BOLTS])),
        ("OuterStep", slab((0.46, -0.1, -0.66), (1, 0.05, 0.03), hexa(0.44, 0.5, 0.1), 0.09, right=FWD, mat=P2, clad=False,
                           fit=[("port", 0.0, 0.1, 0.09), ("vents", 0.0, -0.14, 0.26, 0.03, 2)])),
        ("Inner", slab((-0.36, 0.0, -0.92), (-1, 0.05, 0), hexa(0.64, 1.1, 0.14), 0.12, right=FWD, mat=P2, fit=[BOLTS])),
        ("Rear", slab((0.0, -0.44, -0.82), (0, -1, 0.05), hexa(0.54, 1.2, 0.14), 0.16, fit=[BOLTS, ("handle", 0.0, 0.42, 0.26)])),
        ("RearStep", slab((0.0, -0.5, -1.12), (0, -1, 0.05), hexa(0.4, 0.32, 0.07), 0.09, mat=P2, clad=False, fit=[("vents", 0.0, 0.0, 0.26, 0.03, 3)])),
        ("Lame", slab((0.05, 0.45, -1.72), (0.2, 1, -0.2), [(-0.3, 0.13), (0.3, 0.13), (0.35, 0.0), (0.24, -0.15), (-0.24, -0.15), (-0.35, 0.0)], 0.11, mat=P2, clad=False)),
    ]


def shin(L):
    """Hero: the knee guard, a stepped block over the knee's front, and the greave down the shin; the side plates
    either side of the knee's drums; rear three-quarter: the calf plate. About 0.55 m across."""
    return [
        ("core", house([(-0.22, 0.46, -0.29, 0.32, 0.1), (-0.55, 0.54, -0.34, 0.37, 0.12), (-L + 0.35, 0.48, -0.29, 0.32, 0.1), (-L + 0.14, 0.36, -0.22, 0.24, 0.07)])),
        ("Knee", slab((0.0, 0.44, 0.06), (0, 1, 0.35), hexa(0.58, 0.56, 0.12), 0.22, fit=[BOLTS, ("step", hexa(0.38, 0.24, 0.07), 0.0, 0.02, 0.045)])),
        ("Greave", slab((0.0, 0.4, -0.74), (0, 1, 0.0), octa(0.52, 0.9, 0.11, 0.14), 0.18, fit=[("mark2", 0.0, 0.12), BOLTS])),
        ("GreaveStep", slab((0.0, 0.46, -1.05), (0, 1, 0.0), hexa(0.32, 0.2, 0.05), 0.07, mat=P2, clad=False, fit=[("slot", 0.0, 0.0, 0.2, 0.07)])),
        ("Outer", slab((0.3, 0.02, -0.56), (1, 0.05, 0.0), [(-0.32, 0.44), (0.26, 0.48), (0.37, 0.2), (0.33, -0.4), (-0.26, -0.44), (-0.37, 0.0)], 0.14, right=FWD,
                       fit=[BOLTS, ("port", 0.0, 0.05, 0.08)])),
        ("Inner", slab((-0.28, 0.04, -0.62), (-1, 0.05, 0.0), hexa(0.52, 0.66, 0.11), 0.1, right=FWD, mat=P2)),
        ("Calf", slab((0.0, -0.36, -0.58), (0, -1, 0.06), hexa(0.44, 0.7, 0.1), 0.14, fit=[("vents", 0.0, 0.0, 0.24, 0.03, 3)])),
    ]


def meta(L):
    """Hero: the long lower leg, a tapering front plate stepped over a narrow housing, the rams bare behind it
    (stag_body.lower_rams); a cap over the hock's back; a plate on the outer face. About 0.45 m across."""
    return [
        ("core", house([(-0.18, 0.4, -0.25, 0.29, 0.09), (-L + 0.32, 0.36, -0.23, 0.26, 0.07)])),
        ("Front", slab((0.0, 0.33, -0.64), (0, 1, 0.0), [(-0.24, 0.52), (0.24, 0.52), (0.29, 0.28), (0.24, -0.46), (0.13, -0.62), (-0.13, -0.62), (-0.24, -0.46), (-0.29, 0.28)],
                       0.16, fit=[BOLTS, ("handle", 0.0, -0.3, 0.16)])),
        ("FrontStep", slab((0.0, 0.39, -0.38), (0, 1, 0.0), hexa(0.32, 0.26, 0.05), 0.07, mat=P2, clad=False, fit=[("slot", 0.0, 0.0, 0.2, 0.08)])),
        ("Outer", slab((0.24, 0.0, -0.52), (1, 0.05, 0.0), hexa(0.42, 0.6, 0.09), 0.1, right=FWD, mat=P2, fit=[BOLTS])),
        ("HockCap", slab((0.0, -0.27, 0.06), (0, -1, 0.55), hexa(0.4, 0.38, 0.09), 0.16, fit=[BOLTS])),
    ]


def upper_arm(L):
    """Hero: the short upper arm under the breast shell, plated on its outer, front and rear faces."""
    return [
        ("core", house([(-0.12, 0.42, -0.24, 0.24, 0.08), (-L + 0.24, 0.4, -0.22, 0.22, 0.08)])),
        ("Outer", slab((0.27, 0.0, -0.56), (1, 0, 0.03), [(-0.3, 0.42), (0.3, 0.42), (0.36, 0.1), (0.28, -0.44), (-0.28, -0.44), (-0.36, 0.1)], 0.14, right=FWD,
                       fit=[BOLTS, ("port", 0.0, 0.16, 0.08)])),
        ("Front", slab((0.0, 0.27, -0.6), (0, 1, 0.0), hexa(0.42, 0.82, 0.1), 0.12, fit=[BOLTS])),
        ("Rear", slab((0.0, -0.27, -0.6), (0, -1, 0.0), hexa(0.4, 0.72, 0.1), 0.1, mat=P2, fit=[("vents", 0.0, 0.0, 0.24, 0.03, 3)])),
    ]


def forearm(L):
    """ARM DETAIL (MANIPULATOR) and the hero's left forearm: a faceted housing from the elbow to the wrist, plated
    on its front and outer faces."""
    return [
        ("house", house([(-0.12, 0.42, -0.24, 0.22, 0.08), (-0.35, 0.52, -0.3, 0.28, 0.1), (-L + 0.25, 0.48, -0.28, 0.26, 0.1), (-L + 0.08, 0.38, -0.22, 0.2, 0.07)])),
        ("Front", slab((0.0, 0.3, -0.6), (0, 1, 0.03), hexa(0.44, 0.72, 0.1), 0.12, fit=[BOLTS])),
        ("Outer", slab((0.28, 0.0, -0.62), (1, 0, 0.0), hexa(0.5, 0.8, 0.12), 0.12, right=FWD, fit=[BOLTS, ("vents", 0.0, 0.22, 0.26, 0.03, 2)])),
        ("Rear", slab((0.0, -0.3, -0.6), (0, -1, 0.0), hexa(0.4, 0.66, 0.1), 0.1, mat=P2)),
    ]


# the stag's emblem on each thigh's shield (hero: on both), the unit number on each greave
MARKS = {("Thigh", "R", "mark"): ("emblem:stag", 0.5), ("Thigh", "L", "mark"): ("emblem:stag", 0.5),
         ("Shin", "R", "mark2"): ("37", 0.2), ("Shin", "L", "mark2"): ("37", 0.2)}
TABLES = {"Thigh": thigh, "Shin": shin, "Meta": meta, "UpperArm": upper_arm, "Forearm": forearm}
KINDS = {f"{part}.{row[0]}": "hard" for part, fn in TABLES.items() for row in fn(1.5)}


def link_frame(link):
    """The table frame of a kit link, in the world: origin on its upper pin, z up the link, y forward, x the mech's
    right (mechlib.seat at the link's origin, unmirrored)."""
    M.update()
    return link.matrix_world @ M.seat(link, (0, 0, 0))


def dress(prefix, link, length, side, seed=0):
    """One limb segment's plates on its link: the table TABLES[prefix](length), mirrored for the left."""
    tag = "R" if side > 0 else "L"
    return HP.part(prefix, tag, TABLES[prefix](length), link_frame(link), link, side, seed=seed, marks=MARKS, kinds=KINDS)


def hoses(tag, side, thigh_link, shin_link):
    """Hero and rear three-quarter: the hose loops behind each knee, from the thigh's rear housing to the shin's."""
    Ft, Fs = link_frame(thigh_link), link_frame(shin_link)
    s = side
    for i, (x, r) in enumerate(((s * 0.3, 0.045), (-s * 0.2, 0.038))):
        HP.hose(f"Knee{tag}.hose{i}", thigh_link, Ft @ Vector((x, -0.42, -1.25 - 0.1 * i)), Ft.to_3x3() @ Vector((0.6 * (1 if x > 0 else -1), -1, -0.3)),
                Fs @ Vector((x, -0.36, -0.42 - 0.08 * i)), Fs.to_3x3() @ Vector((0.4 * (1 if x > 0 else -1), -1, 0.5)), r, stiffness=0.6)
