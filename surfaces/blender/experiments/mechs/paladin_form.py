"""PALADIN as numbers (concept sheet images/27.webp): the skeleton's targets, the marks on the sheet's three views,
the solved cameras, the character line, and every hard plate as the faces that bound it. Plain Python and numpy; no
Blender, no Pillow. paladin.py builds from it, paladin_sheets.py scores against it.

Frames. World: x to the mech's right, y forward, z up, metres, origin on the ground under the hips' middle. Torso:
the same axes at WAIST (the waist pin's top). The sheet's pixels are the 1024-wide sheet's own.

The skeleton is kit parts (bipedkit.py): JOINTS are the targets its limbs are aimed at, and the joints the cameras
are solved on are read back from the kit as it stands (solve(points)), not from this table.

The cameras and the horizon (follow-up paladin-hero-horizon-reading). The sheet draws its horizon, the ridge line
and the apron's far edge, at v 393 of the hero's 510: 77% down the frame, a soldier's eye. The first pass held it
(eye 1.9 m) and its render's horizon matched the sheet's; the second solved free, stood the eye 6 m up and drew the
horizon 38% down, with the feet seen from above. The marks do not decide the eye (the lens band ran 41 to 137 mm),
the horizon does, so this pass holds it again: HORIZON, in solve().

The character line (BELT) is the chest's knuckle: the hard edge where the sloped glacis under the turret breaks to
the hull's upright band, a shallow chevron in plan with the amber lamp at its stem.
"""
import json
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEIGHT = 11.0                              # to the battery's top; the antennas stand above it
WAIST = (0.0, 0.25, 6.65)

# Targets, world. hip: the thigh's pitch pin; muzzle_r the gatling's muzzle.
JOINTS = {
    "waist": (0.0, 0.25, 6.65),
    "hip_r": (1.5, 0.05, 5.5), "hip_l": (-1.5, 0.05, 5.5),
    "knee_r": (1.6, 0.95, 3.7), "knee_l": (-1.68, 0.95, 3.7),
    "ankle_r": (2.12, 0.0, 1.0), "ankle_l": (-1.88, -0.05, 1.0),
    "shoulder_r": (2.9, 0.5, 8.65), "shoulder_l": (-2.9, 0.5, 8.65),
    "elbow_r": (3.12, 0.64, 6.8), "elbow_l": (-2.85, 0.42, 6.82),
    "muzzle_r": (3.4, 3.32, 4.05), "wrist_l": (-3.25, 1.1, 5.04),
}
# The kit skeleton (bipedkit): where the root's pins stand and how long the links are; both sides alike. hip_z is
# where the root is first stood: skeleton() sets it down until the soles stand on the ground.
KIT = {"hip_span": 2.9, "hip_z": 6.1, "waist_z": 0.75, "hip_drop": 0.42, "pin_r": 0.11, "thigh": 1.96, "shin": 2.72, "ankle_drop": 0.3, "foot": (2.0, 2.6, 0.78),
       "shoulder_sx": 2.8, "shoulder_sz": 2.35, "shoulder_sy": 0.25, "shoulder_drop": 0.42, "arm_pin_r": 0.09, "upper_arm": 1.85, "forearm_l": 1.95, "forearm_r": 1.3}
# Landmarks that are not joints, world: they hold the cameras where the joints are nearly in one plane.
LANDMARKS = {
    "lamp": (0.0, 0.25 + 2.3, 6.65 + 1.25),             # the amber lamp on the belt's stem
    "visor": (0.0, 0.25 + 1.5, 6.65 + 2.81),            # the middle of the turret's visor band
    "battery": (3.1, 0.25 + 1.3, 10.45),              # the middle of the battery's face
    "ew": (-3.1, 0.25 + 1.96, 6.65 + 2.25),            # the middle of the EW module's lower face
    "exch_l": (-1.15, 0.25 - 1.5, 8.7), "exch_r": (1.15, 0.25 - 1.5, 8.7),   # the middles of the heat exchangers' grilles
}
VIEWS = {
    "hero": {"box": [0, 0, 352, 510], "label": "FRONT 3/4",
             "marks": {"waist": (197, 181), "hip_r": (146, 230), "hip_l": (262, 233), "knee_r": (132, 312), "knee_l": (256, 320),
                       "ankle_r": (96, 425), "ankle_l": (262, 430), "shoulder_r": (80, 110), "shoulder_l": (297, 110),
                       "elbow_r": (72, 173), "elbow_l": (284, 191), "muzzle_r": (46, 300), "wrist_l": (330, 262),
                       "lamp": (216, 128), "visor": (209, 76), "battery": (90, 30), "ew": (336, 92)}},
    "rear": {"box": [352, 0, 690, 510], "label": "REAR 3/4",
             "marks": {"waist": (549, 187), "hip_l": (482, 233), "hip_r": (598, 233), "knee_l": (441, 317), "knee_r": (586, 317),
                       "ankle_l": (446, 433), "ankle_r": (606, 433), "shoulder_l": (440, 110), "shoulder_r": (648, 112),
                       "elbow_l": (419, 173), "elbow_r": (635, 205), "wrist_l": (389, 262), "exch_l": (530, 85), "exch_r": (615, 95)}},
    "side": {"box": [690, 0, 885, 510], "label": "RIGHT SIDE",
             "marks": {"shoulder_r": (767, 110), "elbow_r": (758, 167), "muzzle_r": (870, 306), "knee_r": (785, 310), "ankle_r": (753, 430),
                       "battery": (800, 38), "waist": (765, 215), "lamp": (835, 135)}},
}

# --- plate edges traced on the views (the second pass's, read at 8x under a 10 px grid to about 2 px) -------------------
# They are NOT fitted to: the second pass lifted them onto its own planes and called that a fit. Here they only score
# the hard plates, whose numbers were read separately: paladin_sheets.py draws them over the built edges.
TRACES = {
    "ThighR.Shield": ("hero", [(130, 219), (159, 222), (170, 240), (170, 274), (160, 292), (122, 281), (123, 248)]),
    "ThighR.Outer": ("hero", [(120, 189), (133, 187), (129, 218), (108, 262), (96, 262), (104, 225)]),
    "ThighL.Shield": ("hero", [(255, 243), (263, 236), (276, 238), (298, 288), (294, 296), (268, 292), (256, 262)]),
    "ThighL.Inner": ("hero", [(246, 250), (256, 262), (266, 292), (250, 300), (236, 268)]),
    "ShinR.Upper": ("hero", [(119, 289), (150, 293), (151, 322), (128, 327), (113, 313)]),
    "ShinR.Lower": ("hero", [(113, 328), (150, 326), (147, 360), (139, 397), (111, 400)]),
    "ShinR.Outer": ("hero", [(72, 330), (88, 318), (100, 330), (100, 385), (80, 388)]),
    "ShinL.Upper": ("hero", [(281, 301), (298, 300), (305, 331), (284, 336)]),
    "ShinL.Lower": ("hero", [(284, 338), (305, 333), (296, 356), (272, 350)]),
    "ShinL.Inner": ("hero", [(262, 318), (280, 305), (283, 336), (270, 348)]),
    "PauldronR.Front": ("hero", [(85, 71), (101, 58), (120, 59), (121, 112), (108, 126), (87, 108)]),
    "PauldronR.Outer": ("hero", [(84, 73), (87, 108), (72, 123), (47, 110), (45, 103)]),
    "PauldronL.Front": ("hero", [(286, 73), (301, 76), (326, 116), (331, 130), (318, 146), (291, 134)]),
    "PauldronL.Rear": ("rear", [(451, 63), (478, 38), (491, 46), (493, 118), (478, 133), (452, 104)]),
    "ForearmL.Front": ("hero", [(297, 206), (315, 203), (338, 244), (323, 253)]),
    "ForearmL.Outer": ("hero", [(314, 185), (324, 186), (348, 240), (340, 247)]),
}
# Which built plate each trace is scored against.
TRACE_OWNER = {"ThighR.Shield": "ThighR.Shield", "ThighR.Outer": "ThighR.Outer", "ThighL.Shield": "ThighL.Shield", "ThighL.Inner": "ThighL.Inner", "ShinR.Upper": "ShinR.Knee", "ShinR.Lower": "ShinR.Greave",
               "ShinR.Outer": "ShinR.Outer", "ShinL.Upper": "ShinL.Knee", "ShinL.Lower": "ShinL.Greave", "ShinL.Inner": "ShinL.Inner", "PauldronR.Front": "PauldronR.Front", "PauldronR.Outer": "PauldronR.Outer",
               "PauldronL.Front": "PauldronL.Front", "PauldronL.Rear": "PauldronL.Rear", "ForearmL.Front": "ForearmL.Front", "ForearmL.Outer": "ForearmL.Outer"}

# --- the character line ------------------------------------------------------------------------------------------
# The belt, torso frame: (x, y) of the knuckle's right half from the stem outboard and round the flank, and its z.
# The belt, torso frame: the knuckle's right half from the stem outboard and round the flank. It is not level: it
# falls from the shoulders to the stem (the hero camera, a soldier's eye, draws the stem lowest though it is nearest;
# the side view draws the prow as a beak).
BELT = [(0.0, 2.2, 1.45), (0.42, 2.12, 1.5), (1.75, 0.95, 2.38), (1.92, 0.25, 2.42), (1.92, -0.55, 2.42), (1.3, -0.95, 2.42), (0.0, -1.0, 2.42)]
# The band's foot under it: the band is shallow at the stem and deep at the shoulders, and leans out to the knuckle.
FOOT_RING = [(0.0, 2.0, 1.0), (0.4, 1.92, 1.02), (1.6, 0.85, 1.4), (1.75, 0.2, 1.42), (1.75, -0.5, 1.42), (1.2, -0.85, 1.42), (0.0, -0.9, 1.42)]
# The glacis rises from the belt to the turret ring's deck: steep down the middle, nearly flat over the shoulders.
DECK_Z = 2.56
DECK = [(0.0, 0.95), (0.95, 0.85), (1.45, 0.25), (1.45, -0.5), (0.9, -0.85), (0.0, -0.85)]
# The hull under the band: a keel tapering to the waist.
KEEL = [(0.8, [(0.0, 1.3), (1.0, 0.9), (1.2, 0.0), (1.0, -0.6), (0.0, -0.8)])]
# The belt as the sheet's hero view draws it (the sheet's pixels), right end to stem to left end: the traced line.
BELT_TRACE = [(122, 75), (183, 101), (216, 129), (270, 106)]
VISOR_TRACE = [(169, 73), (205, 80), (250, 76)]            # the visor band's lower lip
# --- masses --------------------------------------------------------------------------------------------------------
# The turret: a low cap of clipped corners on the deck, the visor band across its brow. Torso frame.
TURRET = {"at": (0.0, 0.25, 2.56), "half": 1.3, "front": 1.3, "rear": 0.85, "height": 0.62, "clip": 0.45, "crown": 0.78}
# The left pauldron, in its own frame at PAULDRON_AT (torso frame; outboard is -x), mirrored for the right: a slab
# whose roof falls outboard from the crown to a knuckle at the belt's height, undercut below it.
PAULDRON_AT = (-3.1, 0.3, 1.85)
PAULDRON = {"half_y": 1.35, "crown": (0.95, 1.25), "knuckle": (-1.0, -0.15), "foot": (-0.55, -1.05), "inner_foot": (0.75, -0.9), "nose": 0.3}
EXCHANGER = {"x": 1.15, "y": -1.15, "z": (0.75, 3.3), "width": 1.25, "depth": 0.7}

# --- hard plates (third pass) ----------------------------------------------------------------------------------------
# Every plate of this mech is HARD: the sheet draws each with a faceted outline and none of them curves (KINDS). A
# plate is authored by its faces, the way nibu/fable-bastion-2 does it: slab() is an outline drawn on the plate's
# outer face (a plane through `at` facing `n`), a thickness and a chamfer; house() is a housing of chamfered sections
# down a limb; either becomes a faceted convex solid (massing.hard). On a slab's face `fit` lists what stands on it,
# in the face's own (a, b): a toward `right` (outboard on a front or rear plate, forward on a side plate), b up.
#
# Where the numbers come from, said plainly: they are read by hand off the sheet under a 20 px grid (work/g_*.png),
# to about 3 px, and scaled by the figure's own height in each view (0.0245 m a pixel in the side view, the same
# near the hips in the hero). The hero view gives every width and height; the side view gives the depths of the
# right leg (thigh 1.9 m, the calf block behind the knee); the rear view gives the rear plates. Nothing here is a
# fit: no plate was moved by a solver. The views disagree and the hero wins (mech-lessons-2026-12-03):
#   - the side view draws the shin's armour 3.3 m deep (x 708..843); at the hero's turn that would draw 133 px wide
#     and the hero draws 83 px (x 67..150). Built 2.15 m deep, which the hero and rear both allow.
#   - the hollow triangle is on the right thigh's shield in the hero and on the calf's side block in the side view.
#     Built on both.
#   - the hero and rear draw the thighs' tops 0.6 m above the hip's pin; the side view hides the thigh behind the gun.
# Limb frames: z up the link from its upper pin, y forward, x outboard (the left side is the right's mirror).
UP, FWD, OUT = (0, 0, 1), (0, 1, 0), (1, 0, 0)
P, P2, CORE = "khaki", "olive_light", "gunmetal"


def slab(at, n, outline, thick, up=UP, right=OUT, taper=0.04, mat=P, clad=True, fit=(), back=1.0, bevel=0.022):
    return {"kind": "slab", "at": at, "n": n, "outline": outline, "thick": thick, "up": up, "right": right, "taper": taper, "mat": mat, "clad": clad, "fit": list(fit), "back": back, "bevel": bevel}


def house(sections, mat=CORE, clad=False, bevel=0.02):
    return {"kind": "house", "sections": sections, "mat": mat, "clad": clad, "bevel": bevel, "fit": []}


def solid(points, mat=CORE, clad=False, bevel=0.02, mirror=False):
    return {"kind": "points", "points": points, "mat": mat, "clad": clad, "bevel": bevel, "fit": [], "mirror": mirror}


def hexa(w, h, c):
    """A rectangle w by h with its four corners cut c: the sheet's commonest plate."""
    return [(-w / 2 + c, h / 2), (w / 2 - c, h / 2), (w / 2, h / 2 - c), (w / 2, -h / 2 + c), (w / 2 - c, -h / 2), (-w / 2 + c, -h / 2), (-w / 2, -h / 2 + c), (-w / 2, h / 2 - c)]


# The thigh (hero: the right thigh's shield x 122..175, y 205..292, its outer plate x 92..122; rear: the left thigh's
# rear-outer plate x 432..525, y 195..300). Hip pin at z 0, knee at z -1.96.
THIGH = [
    ("core", house([(0.4, 0.9, -0.3, 0.5, 0.12), (0.05, 1.2, -0.34, 0.64, 0.18), (-1.45, 1.2, -0.34, 0.64, 0.18), (-1.8, 0.95, -0.3, 0.5, 0.14)])),
    ("Shield", slab((0.02, 0.90, -0.5), (0.06, 1, 0.05), [(-0.42, 0.98), (0.42, 0.98), (0.66, 0.5), (0.66, -0.52), (0.42, -1.0), (-0.42, -1.0), (-0.66, -0.52), (-0.66, 0.5)], 0.26,
                    fit=[("mark", 0.0, -0.05), ("bolts", 0.09, 0.3)])),
    ("Block", slab((0.02, 1.0, 0.12), (0.06, 1, 0.05), hexa(0.56, 0.44, 0.08), 0.16, mat=P2, clad=False, fit=[("slot", 0.0, 0.0, 0.3, 0.16)])),
    ("Lame", slab((0.02, 0.985, -1.17), (0.06, 1, 0.02), [(-0.52, 0.2), (0.52, 0.2), (0.58, 0.0), (0.4, -0.26), (-0.4, -0.26), (-0.58, 0.0)], 0.14, mat=P2, clad=False,
                  fit=[("slot", 0.0, -0.02, 0.44, 0.1), ("handle", 0.0, -0.02, 0.4)])),
    ("Outer", slab((0.86, 0.0, -0.45), (1, 0.08, 0.04), [(-0.5, 1.0), (0.36, 1.05), (0.68, 0.5), (0.68, -0.6), (0.3, -1.02), (-0.5, -0.86), (-0.74, -0.2), (-0.74, 0.5)], 0.24, right=FWD,
                   fit=[("bolts", 0.09, 0.34)])),
    ("OuterStep", slab((0.95, -0.02, -0.25), (1, 0.08, 0.04), hexa(0.8, 0.9, 0.2), 0.13, right=FWD, mat=P2, clad=False, fit=[("port", -0.05, 0.12, 0.13), ("vents", 0.0, -0.27, 0.4, 0.035, 2)])),
    ("Inner", slab((-0.82, 0.05, -0.75), (-1, 0.1, 0), [(-0.55, 0.55), (0.5, 0.55), (0.62, 0.15), (0.5, -0.7), (-0.45, -0.7), (-0.62, -0.15)], 0.2, right=FWD, fit=[("bolts", 0.08, 0.34)])),
    ("Rear", slab((0, -0.98, -0.25), (0, -1, 0.05), [(-0.46, 0.72), (0.46, 0.72), (0.64, 0.3), (0.64, -0.4), (0.42, -0.72), (-0.42, -0.72), (-0.64, -0.4), (-0.64, 0.3)], 0.22,
                  fit=[("bolts", 0.09, 0.34), ("handle", 0.0, 0.42, 0.4)])),
    ("RearStep", slab((0, -1.06, -0.3), (0, -1, 0.05), hexa(0.7, 0.5, 0.1), 0.12, mat=P2, clad=False, fit=[("vents", 0.0, 0.0, 0.42, 0.035, 3)])),
    ("CornerOut", slab((0.7, 0.7, -0.45), (0.72, 0.7, 0.04), hexa(0.3, 1.5, 0.08), 0.2, clad=False, fit=[("bolts", 0.06, 0.3)])),
    ("CornerIn", slab((-0.67, 0.7, -0.6), (-0.72, 0.7, 0.03), hexa(0.26, 1.1, 0.07), 0.18, clad=False)),
    ("Cap", slab((0.0, 0.12, 0.66), (0, 0.3, 1), [(-0.5, -0.5), (0.5, -0.5), (0.6, 0.1), (0.36, 0.44), (-0.36, 0.44), (-0.6, 0.1)], 0.18, up=FWD, fit=[("bolts", 0.08, 0.3), ("eye", 0.0, -0.2)])),
]
# The shin (hero: the knee guard x 104..151, y 285..330, the greave x 100..150, y 320..400, the outer blocks
# x 67..100; side: the calf's side block x 708..800, y 312..398; rear: the calf plate x 440..560, y 320..385).
# Knee pin at z 0, ankle pin at z -2.72.
SHIN = [
    ("core", house([(-0.3, 0.9, -0.3, 0.5, 0.12), (-0.65, 1.14, -0.34, 0.6, 0.18), (-1.9, 1.06, -0.34, 0.56, 0.18), (-2.5, 0.8, -0.3, 0.4, 0.12)])),
    ("Knee", slab((0, 1.0, 0.02), (0, 1, 0.22), [(-0.4, 0.56), (0.4, 0.56), (0.62, 0.22), (0.62, -0.3), (0.42, -0.56), (-0.42, -0.56), (-0.62, -0.3), (-0.62, 0.22)], 0.28,
                  fit=[("bolts", 0.08, 0.3), ("step", hexa(0.6, 0.4, 0.1), 0.0, 0.08, 0.06)])),
    ("KneeSide", slab((0.7, 0.72, 0.0), (0.75, 0.66, 0.1), hexa(0.34, 0.9, 0.1), 0.2, clad=False, fit=[("bolts", 0.06, 0.3)])),
    ("KneeSideIn", slab((-0.7, 0.72, 0.0), (-0.75, 0.66, 0.1), hexa(0.34, 0.9, 0.1), 0.2, clad=False)),
    ("Greave", slab((0, 0.88, -1.3), (0, 1, -0.07), [(-0.5, 0.72), (0.5, 0.72), (0.66, 0.4), (0.6, -0.5), (0.36, -0.95), (-0.36, -0.95), (-0.6, -0.5), (-0.66, 0.4)], 0.28,
                    fit=[("bolts", 0.09, 0.32)])),
    ("GreaveStep", slab((0, 0.97, -1.2), (0, 1, -0.07), hexa(0.62, 0.84, 0.12), 0.15, mat=P2, clad=False, fit=[("slot", 0.0, 0.08, 0.3, 0.44), ("handle", 0.0, -0.3, 0.3)])),
    ("Outer", slab((0.82, -0.2, -1.05), (1, 0.04, 0), [(-0.75, 0.62), (0.34, 0.74), (0.74, 0.36), (0.7, -0.55), (0.28, -0.96), (-0.6, -0.82), (-0.95, -0.1)], 0.26, right=FWD,
                   fit=[("bolts", 0.09, 0.36)])),
    ("OuterStep", slab((0.92, -0.2, -1.0), (1, 0.04, 0), [(-0.42, 0.42), (0.2, 0.46), (0.46, 0.2), (0.44, -0.3), (0.16, -0.5), (-0.36, -0.44), (-0.56, -0.05)], 0.13, right=FWD, mat=P2, clad=False,
                       fit=[("mark2", -0.03, -0.02)])),
    ("Inner", slab((-0.78, -0.12, -1.1), (-1, 0.04, 0), [(-0.7, 0.55), (0.3, 0.66), (0.66, 0.3), (0.62, -0.5), (0.25, -0.86), (-0.55, -0.74), (-0.85, -0.1)], 0.22, right=FWD,
                   fit=[("bolts", 0.09, 0.36), ("port", -0.1, 0.0, 0.14)])),
    ("Calf", slab((0, -1.12, -0.95), (0, -1, 0.1), [(-0.5, 0.62), (0.5, 0.62), (0.68, 0.1), (0.5, -0.62), (-0.5, -0.62), (-0.68, 0.1)], 0.22,
                  fit=[("bolts", 0.09, 0.34), ("handle", -0.24, 0.3, 0.26), ("handle", 0.24, 0.3, 0.26)])),
    ("CalfStep", slab((0, -1.2, -1.05), (0, -1, 0.1), hexa(0.72, 0.46, 0.1), 0.12, mat=P2, clad=False, fit=[("vents", 0.0, 0.0, 0.44, 0.035, 3)])),
    ("Ankle", slab((0, 0.66, -2.42), (0, 1, -0.2), hexa(0.8, 0.52, 0.12), 0.2, mat=P2, fit=[("bolts", 0.07, 0.3)])),
    ("AnkleSide", slab((0.6, 0.1, -2.35), (1, 0.1, -0.1), hexa(0.7, 0.5, 0.12), 0.16, right=FWD, clad=False, fit=[("bolts", 0.06, 0.3)])),
]
# The pelvis (PELVIS & HIP ASSEMBLY inset, x 400..630, y 745..915: the crown block, a wing a side rising outboard, the
# long codpiece with a stepped lame, the black ribbed hip drums; rear view: a pentagonal seat plate a side, x 530..600,
# y 195..275). The hip beam's frame: origin on the hip axis' middle, x right, y forward, z up. `sided` plates are
# authored on the right.
PELVIS = [
    ("core", solid([(0.62, 0.62, 0.5), (0.62, -0.6, 0.5), (0.72, 0.7, -0.3), (0.72, -0.62, -0.3), (0.45, 0.7, 0.62), (0.45, -0.66, 0.62), (0.4, 0.55, -0.8), (0.4, -0.45, -0.8)], mirror=True), False),
    ("Crown", slab((0, 1.0, 0.42), (0, 1, 0.16), [(-0.32, 0.3), (0.32, 0.3), (0.48, 0.04), (0.3, -0.3), (-0.3, -0.3), (-0.48, 0.04)], 0.3, fit=[("bolts", 0.07, 0.3), ("slot", 0.0, 0.02, 0.26, 0.1)]), False),
    ("Cod", slab((0, 1.06, -0.62), (0, 1, -0.1), [(-0.36, 0.7), (0.36, 0.7), (0.44, 0.3), (0.3, -0.78), (-0.3, -0.78), (-0.44, 0.3)], 0.34, fit=[("bolts", 0.08, 0.3)]), False),
    ("CodStep", slab((0, 1.17, -0.3), (0, 1, -0.1), hexa(0.5, 0.42, 0.1), 0.14, mat=P2, clad=False, fit=[("slot", 0.0, 0.0, 0.26, 0.2)]), False),
    ("CodLame", slab((0, 1.15, -1.02), (0, 1, -0.1), hexa(0.42, 0.4, 0.08), 0.13, mat=P2, clad=False, fit=[("handle", 0.0, 0.0, 0.24)]), False),
    ("Wing", slab((0.92, 0.84, 0.5), (0.3, 1, 0.2), [(-0.46, -0.02), (0.44, 0.36), (0.54, 0.1), (0.44, -0.26), (-0.46, -0.36)], 0.22, fit=[("bolts", 0.07, 0.3)]), True),
    ("HipGuard", slab((0.62, 0.92, -0.05), (0.2, 1, -0.05), hexa(0.34, 0.5, 0.08), 0.16, mat=P2, clad=False, fit=[("bolts", 0.05, 0.3)]), True),
    ("Seat", slab((0.56, -0.86, 0.02), (0.22, -1, 0.1), [(-0.5, 0.66), (0.5, 0.72), (0.6, -0.2), (0.2, -0.86), (-0.5, -0.6)], 0.24, fit=[("bolts", 0.09, 0.34), ("handle", 0.0, 0.4, 0.34)]), True),
    ("SeatStep", slab((0.6, -0.95, 0.1), (0.22, -1, 0.1), hexa(0.56, 0.6, 0.12), 0.12, mat=P2, clad=False, fit=[("vents", 0.0, 0.0, 0.34, 0.035, 3)]), True),
    ("Tail", slab((0, -0.92, -0.2), (0, -1, -0.05), hexa(0.36, 1.3, 0.1), 0.22, mat=P2, fit=[("bolts", 0.06, 0.3)]), False),
    ("Roof", slab((0.62, 0.0, 0.7), (0.25, 0, 1), hexa(0.6, 1.1, 0.14), 0.14, up=FWD, clad=False, fit=[("bolts", 0.07, 0.3)]), True),
]
# The abdomen (hero, x 165..245, y 140..200): a ribbed column on the waist ring, an armoured pod a side with a round
# port, a keel plate between them, hose loops outboard. Torso frame (origin at the waist pin's top).
ABDOMEN = [
    ("Pod", slab((0.82, 1.02, 0.42), (0.45, 1, 0.12), [(-0.34, 0.34), (0.3, 0.4), (0.44, 0.1), (0.36, -0.36), (-0.2, -0.42), (-0.42, -0.1)], 0.3, fit=[("port", 0.0, 0.03, 0.15), ("bolts", 0.06, 0.3)]), True),
    ("PodSide", slab((1.2, 0.5, 0.42), (1, 0.25, 0.05), hexa(0.7, 0.66, 0.14), 0.22, right=FWD, mat=P2, fit=[("bolts", 0.06, 0.3)]), True),
    ("Keel", slab((0, 1.18, 0.5), (0, 1, 0.1), [(-0.3, 0.36), (0.3, 0.36), (0.36, 0.1), (0.22, -0.4), (-0.22, -0.4), (-0.36, 0.1)], 0.24, mat=P2, fit=[("vents", 0.0, 0.08, 0.3, 0.035, 3)]), False),
    ("Back", slab((0, -0.8, 0.5), (0, -1, 0.05), hexa(1.3, 0.8, 0.16), 0.2, fit=[("bolts", 0.08, 0.34)]), False),
]
# A pauldron (hero: the right's front face x 85..121, y 58..126 with the 07, its front-outboard facet x 45..87,
# y 73..123, a lip block under it; rear: the left's rear face x 451..493, y 38..133; side: x 715..790, y 85..150).
# Its own frame at PAULDRON_AT (x outboard).
PAULDRON = [
    ("core", solid([(-0.9, 1.0, 1.15), (-0.9, -1.0, 1.15), (0.45, 0.95, 0.72), (0.45, -0.95, 0.72), (0.86, 1.0, -0.1), (0.86, -1.0, -0.1), (0.5, 0.8, -0.95), (0.5, -0.8, -0.95),
                    (-0.8, 0.85, -0.85), (-0.8, -0.85, -0.85), (0.0, 1.22, 0.1), (0.0, -1.22, 0.1), (-0.9, 1.1, 0.2), (-0.9, -1.1, 0.2)])),
    ("Front", slab((-0.12, 1.36, 0.12), (0.12, 1, 0.24), [(-0.72, 0.98), (0.3, 1.0), (0.62, 0.5), (0.62, -0.5), (0.3, -0.98), (-0.72, -0.7)], 0.28, fit=[("num", 0.0, 0.18), ("bolts", 0.09, 0.34)])),
    ("FrontLip", slab((-0.1, 1.42, -0.5), (0.12, 1, 0.1), hexa(0.56, 0.4, 0.08), 0.16, mat=P2, clad=False, fit=[("slot", 0.0, 0.0, 0.34, 0.16)])),
    ("Outer", slab((0.82, 0.86, 0.05), (0.72, 0.62, 0.3), [(-0.36, 0.86), (0.4, 0.62), (0.5, -0.5), (0.1, -0.9), (-0.36, -0.86)], 0.26, fit=[("bolts", 0.08, 0.34), ("mark3", 0.02, -0.1)])),
    ("Side", slab((1.02, -0.2, 0.08), (1, -0.03, 0.34), [(-0.9, 0.76), (0.62, 0.76), (0.62, -0.5), (0.3, -0.98), (-0.5, -0.98), (-0.98, -0.3)], 0.26, right=FWD,
                  fit=[("bolts", 0.09, 0.36), ("vents", -0.2, 0.3, 0.44, 0.04, 3), ("port", -0.2, -0.35, 0.14)])),
    ("SideLame", slab((1.0, -0.2, -0.98), (1, -0.03, 0.12), hexa(1.1, 0.36, 0.1), 0.16, right=FWD, mat=P2, clad=False, fit=[("bolts", 0.05, 0.3)])),
    ("SideLame2", slab((0.9, -0.2, -1.26), (1, -0.03, 0.05), hexa(0.86, 0.3, 0.08), 0.14, right=FWD, clad=False, fit=[("bolts", 0.05, 0.3)])),
    ("Rear", slab((-0.12, -1.36, 0.12), (0.12, -1, 0.24), [(-0.72, 0.98), (0.3, 1.0), (0.62, 0.5), (0.62, -0.5), (0.3, -0.98), (-0.72, -0.7)], 0.28, fit=[("bolts", 0.09, 0.34), ("handle", -0.1, 0.5, 0.4)])),
    ("RearStep", slab((-0.1, -1.44, -0.1), (0.12, -1, 0.24), hexa(0.7, 0.6, 0.12), 0.13, mat=P2, clad=False, fit=[("vents", 0.0, 0.0, 0.4, 0.04, 3)])),
    ("Roof", slab((-0.2, 0.0, 1.3), (0.3, 0, 1), hexa(1.4, 2.1, 0.2), 0.2, up=FWD, fit=[("bolts", 0.09, 0.4)])),
]
# An upper arm (hero: the right's x 62..100, y 130..175; short, dark and ribbed under the pauldron, an outer plate
# and a front plate). Frame: shoulder pin at z 0, elbow at z -1.85.
UPPER_ARM = [
    ("Outer", slab((0.52, 0.0, -0.9), (1, 0, 0.04), [(-0.42, 0.52), (0.42, 0.52), (0.5, -0.1), (0.32, -0.6), (-0.32, -0.6), (-0.5, -0.1)], 0.18, right=FWD, fit=[("bolts", 0.07, 0.3), ("port", 0.0, 0.14, 0.1)])),
    ("OuterLame", slab((0.58, 0.0, -1.2), (1, 0, 0.04), hexa(0.6, 0.28, 0.08), 0.1, right=FWD, mat=P2, clad=False)),
    ("Front", slab((0, 0.54, -0.9), (0, 1, 0), hexa(0.66, 1.0, 0.12), 0.16, fit=[("bolts", 0.06, 0.3)])),
    ("Rear", slab((0, -0.54, -0.9), (0, -1, 0), hexa(0.66, 0.9, 0.12), 0.14, mat=P2, fit=[("vents", 0.0, 0.0, 0.34, 0.035, 3)])),
]
# The left forearm (LEFT FOREARM inset and hero x 285..345, y 185..255): a faceted housing from the elbow to the
# wrist, stepped plates down its front and outer faces. Frame: elbow pin at z 0, wrist pin at z -1.95.
FOREARM = [
    ("house", house([(-0.15, 0.6, -0.34, 0.3, 0.1), (-0.5, 0.84, -0.44, 0.42, 0.14), (-1.75, 0.84, -0.44, 0.42, 0.14), (-2.0, 0.64, -0.34, 0.32, 0.1)])),
    ("Front", slab((0, 0.56, -1.05), (0, 1, 0.03), hexa(0.74, 1.4, 0.14), 0.16, fit=[("bolts", 0.06, 0.3)])),
    ("Step0", slab((0, 0.62, -0.62), (0, 1, 0.03), hexa(0.56, 0.34, 0.08), 0.1, mat=P2, clad=False)),
    ("Step1", slab((0, 0.62, -1.05), (0, 1, 0.03), hexa(0.56, 0.34, 0.08), 0.1, mat=P2, clad=False, fit=[("slot", 0.0, 0.0, 0.3, 0.1)])),
    ("Step2", slab((0, 0.62, -1.48), (0, 1, 0.03), hexa(0.56, 0.34, 0.08), 0.1, mat=P2, clad=False)),
    ("Outer", slab((0.56, 0.0, -1.05), (1, 0, 0), hexa(0.8, 1.5, 0.16), 0.16, right=FWD, fit=[("bolts", 0.06, 0.3), ("vents", 0.0, 0.3, 0.3, 0.035, 3), ("num", 0.0, -0.3)])),
    ("Inner", slab((-0.54, 0.0, -1.05), (-1, 0, 0), hexa(0.74, 1.3, 0.14), 0.14, right=FWD, mat=P2, fit=[("port", 0.0, 0.2, 0.09)])),
    ("Rear", slab((0, -0.58, -1.05), (0, -1, 0), hexa(0.7, 1.3, 0.14), 0.14, fit=[("bolts", 0.06, 0.3)])),
]
# What the plates' "mark" entries carry, by side: the hero's hollow triangle on the right thigh and the 07 on the left;
# the side view's triangle on the right calf block; the 07 on the right pauldron's front.
MARKS = {("Thigh", "R", "mark"): ("tri", 0.5), ("Thigh", "L", "mark"): ("07", 0.42), ("Shin", "R", "mark2"): ("tri", 0.4), ("Pauldron", "R", "num"): ("07", 0.4),
         ("Pauldron", "L", "mark3"): ("tri", 0.34), ("Forearm", "L", "num"): ("07", 0.3)}
# Hard or soft, a plate (mech-lessons-2026-12-03): every one is hard. The round forms are turned machinery.
KINDS = {f"{part}.{name}": "hard" for part, table in (("Thigh", THIGH), ("Shin", SHIN), ("Pelvis", PELVIS), ("Abdomen", ABDOMEN), ("Pauldron", PAULDRON), ("UpperArm", UPPER_ARM), ("Forearm", FOREARM))
         for name, *_ in table}
# The paint over paint.py's "paladin" preset: the sheet's armour is a grey khaki under an overcast sky, lighter than the preset's olive.
PAINT = {"base_color": (0.088, 0.083, 0.062)}
# The horizon the sheet draws behind the figure (the ridge line and the apron's far edge): the sheet's v, per view.
HORIZON = {"hero": 393.0, "rear": 395.0}


def world(name):
    return (JOINTS | LANDMARKS)[name]


def cameras():
    return json.loads((HERE / "paladin_cameras.json").read_text(encoding="utf-8"))


def solve(points=None, write=True):
    """The three cameras from the marks and `points` (world, by name: the kit's joints as they stand, the landmarks;
    JOINTS and LANDMARKS where absent). Hero and rear by camsolve with the sheet's horizon held (HORIZON), the model
    that predicts left-out marks best; the side view square-on along x by brokkr_reference.core. Each camera carries
    "shift": per marked name, how far the point as built is drawn from its mark (du, dv)."""
    import camsolve
    W_all = {k: list(v) for k, v in (JOINTS | LANDMARKS).items()}
    W_all.update({k: [float(c) for c in v] for k, v in (points or {}).items()})
    out = {}
    for tag, view in VIEWS.items():
        names = list(view["marks"])
        W, Px = {k: W_all[k] for k in names}, {k: list(view["marks"][k]) for k in names}
        if tag == "side":
            surface = Path(os.environ["BROKKR_SURFACE"]) if os.environ.get("BROKKR_SURFACE") else HERE.parents[1]
            sys.path.insert(0, str(surface / "brokkr_reference"))      # core.py alone: the package's __init__ wants bpy
            import core
            cam = core.solve(W, Px, view["box"], model="square")
            cam["lens_range"] = cam["lens_band"]
        else:
            cam = camsolve.solve(W, Px, view["box"], horizon=HORIZON[tag])
        cam["shift"] = {k: [float(v) for v in r] for k, r in cam["residuals"].items()}
        out[tag] = cam
        if cam.get("horizon"):
            print(f"CAMERA {tag}: horizon marked at v {cam['horizon'][0]:.0f} ({(cam['horizon'][0] - view['box'][1]) / (view['box'][3] - view['box'][1]):.0%} of the frame), the camera's at {cam['horizon'][1]:.0f}", flush=True)
        print(f"CAMERA {tag}: {cam['model']}, lens {cam['lens']:.0f} mm (range {cam['lens_range'][0]:.0f}..{cam['lens_range'][1]:.0f}), azimuth {cam['azimuth']:.1f}, elevation {cam['elevation']:.1f}, "
              f"distance {cam['distance']:.1f} m, eye {cam['C'][2]:.2f} m up, rms {cam['rms']:.1f} px, left-out {cam['left_out']:.1f} px, worst {cam['worst'][0]} {cam['worst'][1]:.1f}", flush=True)
    if write:
        (HERE / "paladin_cameras.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__" and "solve" in sys.argv:
    solve()
