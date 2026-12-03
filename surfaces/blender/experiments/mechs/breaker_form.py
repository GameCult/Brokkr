"""BREAKER's armour, pass 3 (images/24.webp): every plate a hard solid authored by its faces (hardplate.py), on the
walking skeleton's kit parts (mechlib.biped, walk4's cfg). Runs inside Blender.

Pass 2 read wrong at figure scale: legs as columns of near-equal strips with no knee and no shin, a narrow nose with
two bolted-on eye boxes where the sheet draws one broad faceted chest, thin forearms, a flat pelvis, pale clean
paint. Here each mass is the sheet's: a broad prow with the eye ports in its upper corners and a low hood behind a
glacis; shoulder blocks standing on the hull, fixed, the arms hanging out from under them; faceted forearm housings
round the cannons' roots; a codpiece and tassets; a cuisse over each thigh, the knee's bearing bare, a shin that is
one greave.

THE SHIN OVER ITS STRUT (follow-up mech-breaker-shin-reads-cut-in-two-over-its-strut). Walk4 split the shin box in
two masses across the piston, so the leg read cut in two. Here the greave is one unbroken plate down the shin's
front, carried by the shin above the gland and reaching 0.24 m short of the ankle pin; the fork's ankle guard and
boots are narrower and stand inside it, so the strut's 0.2 m stroke telescopes the guard up into the greave and no
band opens. The strut shows through a framed window in each cheek (the piston, the fork's head and the torque
links, which stand inside the greave ahead of the piston) and up the open channel behind, between the calf blocks,
where the sheet's LOWER LEG (REAR) inset draws the actuators bare.

Where the numbers come from, said plainly: read by hand off the rear view (about 75 px a metre: the radiator blocks
0.98 to 1.95 m out and 4.57 to 5.89 m up, the hull's top near 5.67 m) and the hero (the prow about 2 m across at
the eye ports, the hood about 1 m). Nothing here is a fit: no plate was moved by a solver.

Frames. Torso and Block tables are in the chassis's frame (x the mech's right, y forward, z up from the waist
ring's top; the shoulders' axis at z 1.16); Pelvis in the pelvis's (origin on the hip axis); limb tables in
hardplate.link_frame of their link (origin on its upper pin, z back up the link, y forward, x outboard; the
forearm's y is its upper side). Every plate is hard (KINDS): the sheet draws no curved plate on this mech.

  oleo(cfg)          the strut's record and its torque links' pins, for mechlib.biped's cfg["oleo"]
  dress(body, cfg)   every table on its kit part, the joints' machinery, the hoses; returns the report
"""
import math
import os

import bpy
from mathutils import Matrix, Vector

import hardplate as HP
import massing as MS
import mechlib as M
from hardplate import CORE, FWD, OUT, P, P2, UP, faces, hexa, house, octa, slab, solid

T = Matrix.Translation
BOLTS = ("bolts", 0.07, 0.3)
BACK = (0, -1, 0)

# the strut (walk4's record: travel, hertz, damping ratio, the fork's drop) and what the armour is cut to
TRAVEL, DROP = 0.2, 0.3
GREAVE_END = 0.236          # the greave's lower edge above the ankle pin, strut extended: 36 mm left with it closed
GREAVE_Y = (0.62, 0.78)
EYE = (0.765, 1.74, 0.735)  # an eye port's middle on the prow's front, in the chassis's frame
BLOCK = (1.5, -0.03)        # a shoulder block's middle off the centre line, and its frame's set back: its front plate stands 0.95 m ahead of the waist's axis     # the greave's back and front faces ahead of the shin's axis: the torque links fold inside


def oleo(cfg):
    """mechlib.oleo_shin's record for each leg. The torque links' pins stand 0.3 m ahead of the piston's axis on the
    gland and on the fork's head, inside the greave: extended their apex is 0.49 m ahead, closed 0.58 m, behind
    the greave's back face at 0.62 m. They are drawn at 1.4 bores and show through the cheeks' windows."""
    l2, w2, d2 = cfg["links"][1]
    bore = 0.2 * min(w2, d2)
    gland = l2 - (TRAVEL + 0.9 * bore + DROP)
    return dict(travel=TRAVEL, hertz=1.6, damping_ratio=0.45, drop=DROP, bore_r=bore, link=dict(a=(0.3, gland - 0.1), b=(0.3, 0.09), size=1.4, arm=0.62))


# --- torso -------------------------------------------------------------------------------------------------------------------

def torso():
    """Hero and CHEST WEAPONS: one broad prow slung low between the shoulder blocks and 0.7 m ahead of them, its
    front face 1.8 m across between cut corners with the eye ports in its upper corners, a long glacis rising back
    to the hood with a slope each side of it, a jaw cut under to the waist, its plan narrowing rearward to pass
    between the blocks; COCKPIT DETAIL: a low faceted hood, its visor a dark slit under a brow; rear and BACK
    DETAIL: the hull's back between the radiator blocks, two tall boxes either side of the spine. Where the eye
    ports, the prow's corners and the hood's brow stand is the second pass's solved hero camera's reading of the
    sheet's marks (eyes 0.76 m off the centre line, 1.7 m ahead of the waist's axis, 0.74 m over the waist ring)."""
    prow = faces([((0, 1.66, 0.7), (0, 1, 0.08)), ((0, 1.66, 0.98), (0, 0.59, 1)), ((0, 0, 1.6), UP), ((0, 1.66, 0.42), (0, 0.55, -1)), ((0, 0, -0.1), (0, 0, -1)),
                  ((1.2, 1.3, 0), (1, -0.35, 0)), ((-1.2, 1.3, 0), (-1, -0.35, 0)), ((0.92, 1.66, 0), (1, 1, 0)), ((-0.92, 1.66, 0), (-1, 1, 0)), ((0, 0.2, 0), BACK),
                  ((1.2, 1.3, 0.92), (1, 0, 0.8)), ((-1.2, 1.3, 0.92), (-1, 0, 0.8)), ((1.2, 1.3, 0.1), (1, 0, -0.9)), ((-1.2, 1.3, 0.1), (-1, 0, -0.9))])
    hood = faces([((0, 0.9, 1.68), (0, 1, 0.4)), ((0, 0, 1.87), UP), ((0, 0, 1.2), (0, 0, -1)), ((0.62, 0, 1.68), (1, 0, 0.35)), ((-0.62, 0, 1.68), (-1, 0, 0.35)),
                  ((0, -0.2, 1.78), (0, -1, 0.6)), ((0.5, 0.88, 1.68), (1, 1, 0.5)), ((-0.5, 0.88, 1.68), (-1, 1, 0.5))])
    rows = [
        ("Hull", house([(0.18, 1.86, -0.92, 0.3, 0.14), (1.66, 1.86, -0.92, 0.3, 0.14), (1.76, 1.5, -0.8, 0.2, 0.1)], mat=P, clad=True, clad_min=0.5)),
        ("Prow", solid(prow, mat=P, clad=True, bevel=0.03, clad_min=0.2, clad_split=0.7)),
        ("Hood", solid(hood, mat=P, clad=True, bevel=0.025, clad_min=0.2, clad_split=9.0)),
        ("Nose", slab((0, 1.74, 0.7), (0, 1, 0.08), hexa(0.9, 0.4, 0.1), 0.09, mat=P2, clad=False, fit=[BOLTS, ("slot", 0.0, -0.02, 0.44, 0.08)])),
        ("Chin", slab((0, 1.72, 0.46), (0, 1, -0.2), hexa(1.3, 0.16, 0.05), 0.08, clad=False)),
        ("Glacis03", slab((-0.4, 1.28, 1.26), (0, 0.59, 1), hexa(0.6, 0.5, 0.08), 0.07, fit=[("num", 0.0, 0.0), BOLTS])),
        ("GlacisR", slab((0.4, 1.28, 1.26), (0, 0.59, 1), hexa(0.6, 0.5, 0.08), 0.07, up=FWD, mat=P2, fit=[BOLTS, ("handle", 0.0, 0.0, 0.26)])),
        ("Jaw", slab((0, 1.2, 0.13), (0, 0.55, -1), hexa(1.1, 0.6, 0.1), 0.09, up=FWD, mat=P2, clad=False, fit=[("vents", 0.0, 0.0, 0.6, 0.035, 3), BOLTS])),
        ("Brow", slab((0, 0.86, 1.81), (0, 1, 0.4), [(-0.46, 0.05), (0.46, 0.05), (0.52, -0.05), (-0.52, -0.05)], 0.14, clad=False, taper=0.02)),
        ("Sill", slab((0, 1.01, 1.5), (0, 1, 0.4), [(-0.5, 0.045), (0.5, 0.045), (0.55, -0.045), (-0.55, -0.045)], 0.12, mat=P2, clad=False, taper=0.02)),
        ("HoodHatch", slab((0, 0.25, 1.93), UP, hexa(0.62, 0.5, 0.08), 0.06, up=FWD, mat=P2, clad=False, fit=[("handle", 0.0, 0.1, 0.24), BOLTS])),
        ("Hump", house([(1.68, 1.3, -0.86, -0.26, 0.12), (1.86, 1.1, -0.78, -0.34, 0.1)], mat=P, clad=True, clad_min=0.25)),
        ("BackPlate", slab((0, -1.0, 0.62), (0, -1, -0.12), hexa(1.1, 0.7, 0.14), 0.1, fit=[BOLTS, ("vents", 0.0, -0.05, 0.5, 0.035, 3)])),
    ]
    for s, tag in ((1, "R"), (-1, "L")):
        box = MS.section_points([(0.95, 0.46, -1.2, -0.9, 0.07), (1.7, 0.46, -1.2, -0.9, 0.07), (1.8, 0.36, -1.14, -0.9, 0.05)])
        rows += [
            (f"BackBox{tag}", solid([(x + s * 0.52, y, z) for x, y, z in box], mat=P, clad=True, clad_min=0.2, clad_split=0.2)),
            (f"Cheek{tag}", slab((s * 1.24, 1.2, 0.52), (s, -0.35, 0), hexa(0.5, 0.5, 0.08), 0.07, right=FWD, mat=P2, clad=False, fit=[BOLTS, ("port", 0.0, 0.0, 0.08)])),
            (f"Slope{tag}", slab((s * 0.84, 1.2, 1.4), (s, 0, 0.8), hexa(0.56, 0.3, 0.06), 0.06, up=FWD, right=FWD, mat=P2, clad=False, fit=[("eye", 0.0, 0.0)])),
        ]
    return rows


def block():
    """Hero and rear: a shoulder block, a metre across, 1.3 m tall and 1.8 m deep, standing on the hull's side over
    the shoulder (it does not swing with the arm); the hero's left one carries the large 03 on its front plate. A
    thick side plate hangs off its outer face past its lower edge; the rear face is a radiator in a deep frame (BACK
    DETAIL); stowage boxes and lifting eyes on the top. In the block's frame: x outboard from its middle, 1.45 m
    off the centre line."""
    return [
        ("Box", house([(0.74, 0.9, -0.84, 0.8, 0.1), (0.9, 1.02, -0.92, 0.88, 0.12), (1.92, 1.02, -0.92, 0.88, 0.12), (2.06, 0.9, -0.84, 0.8, 0.1)], mat=P, clad=True, clad_min=0.3, bevel=0.03)),
        ("Front", slab((0.0, 0.98, 1.25), FWD, hexa(0.94, 0.72, 0.1), 0.1, fit=[("num", 0.0, 0.0), BOLTS])),
        ("FrontTop", slab((0.0, 0.96, 1.8), (0, 1, 0.12), hexa(0.8, 0.24, 0.06), 0.08, mat=P2, clad=False, fit=[("slot", 0.0, 0.0, 0.44, 0.06)])),
        ("FrontLow", slab((0.0, 0.94, 0.8), (0, 1, -0.25), hexa(0.74, 0.14, 0.04), 0.08, mat=P2, clad=False)),
        ("Side", slab((0.72, -0.02, 1.26), OUT, [(-0.72, 0.62), (0.6, 0.62), (0.76, 0.42), (0.76, -0.5), (0.5, -0.72), (-0.52, -0.72), (-0.8, -0.44), (-0.8, 0.5)], 0.15, right=FWD,
                      fit=[BOLTS, ("step", hexa(0.7, 0.5, 0.08), -0.05, 0.12, 0.05), ("handle", 0.3, -0.42, 0.26)])),
        ("SideLow", slab((0.78, 0.02, 0.68), (1, 0, -0.2), hexa(0.74, 0.3, 0.08), 0.09, right=FWD, mat=P2, clad=False, fit=[("vents", 0.0, 0.0, 0.4, 0.03, 2)])),
        ("Top", slab((0.0, 0.1, 2.12), UP, hexa(0.74, 1.0, 0.1), 0.06, up=FWD, mat=P2, fit=[("eye", 0.22, 0.3), ("eye", -0.22, 0.3), ("handle", 0.0, -0.2, 0.3)])),
        ("Stow", house([(2.06, 0.6, -0.8, -0.42, 0.05), (2.24, 0.54, -0.77, -0.45, 0.05)], mat=P2, clad=False)),
        ("RadFrame", slab((0.0, -1.04, 1.4), BACK, hexa(0.92, 1.26, 0.09), 0.12, clad=False, fit=[("vents", 0.0, 0.0, 0.64, 0.04, 10)])),
        ("RadCap", slab((0.0, -1.0, 2.08), (0, -1, 0.9), hexa(0.7, 0.16, 0.04), 0.06, mat=P2, clad=False)),
    ]


# --- arms --------------------------------------------------------------------------------------------------------------------

def upper_arm(L):
    """Hero and ELBOW ASSEMBLY: the upper arm a plated box hanging out from under the block."""
    return [
        ("core", house([(-0.02, 0.56, -0.32, 0.32, 0.1), (-L - 0.04, 0.56, -0.32, 0.32, 0.1)])),
        ("Outer", slab((0.36, 0.0, -0.46), OUT, octa(0.62, 0.78, 0.12, 0.1), 0.12, right=FWD, fit=[BOLTS, ("port", 0.0, 0.14, 0.08)])),
        ("Front", slab((0.0, 0.38, -0.46), (0, 1, 0.05), hexa(0.54, 0.74, 0.1), 0.1, fit=[BOLTS, ("slot", 0.0, -0.16, 0.26, 0.07)])),
        ("Rear", slab((0.0, -0.37, -0.46), BACK, hexa(0.5, 0.68, 0.1), 0.09, mat=P2, fit=[("vents", 0.0, 0.0, 0.26, 0.03, 3)])),
        ("Inner", slab((-0.33, 0.0, -0.46), (-1, 0, 0), hexa(0.5, 0.6, 0.09), 0.08, right=FWD, mat=P2, clad=False)),
    ]


def elbow_guard():
    """ELBOW ASSEMBLY (protected actuation): plates lapped over the elbow's sleeve, on the elbow's yoke."""
    return [
        ("Cowl", slab((0.0, 0.36, -0.2), (0, 1, -0.25), hexa(0.56, 0.5, 0.1), 0.1, fit=[BOLTS])),
        ("Outer", slab((0.34, 0.0, -0.22), (1, 0, -0.15), hexa(0.52, 0.46, 0.1), 0.1, right=FWD, mat=P2, fit=[("port", 0.0, 0.0, 0.07)])),
        ("Rear", slab((0.0, -0.34, -0.2), (0, -1, -0.2), hexa(0.48, 0.42, 0.09), 0.09, mat=P2, clad=False)),
    ]


def forearm(L):
    """FOREARM CANNON (integrated ballistic weapon): a faceted housing a metre across round the cannon's root, from
    behind the elbow to past the forearm's face, plated on its four sides with stepped panels, a stepped collar
    where the barrel leaves it. y is the housing's upper side."""
    a, b = 0.3, -L - 0.42
    return [
        ("House", house([(a, 0.66, -0.36, 0.36, 0.14), (a - 0.18, 0.94, -0.5, 0.5, 0.24), (b + 0.2, 0.94, -0.5, 0.5, 0.24), (b, 0.72, -0.38, 0.38, 0.18)], mat=P, clad=True, clad_min=0.16, clad_split=9.0)),
        ("Top", slab((0.0, 0.57, -0.42), FWD, hexa(0.52, 0.86, 0.1), 0.08, mat=P2, fit=[BOLTS, ("slot", 0.0, 0.2, 0.26, 0.07)])),
        ("TopStep", slab((0.0, 0.63, -0.78), FWD, hexa(0.36, 0.3, 0.06), 0.07, clad=False, fit=[("handle", 0.0, 0.0, 0.2)])),
        ("Outer", slab((0.555, 0.0, -0.42), OUT, octa(0.56, 0.9, 0.1, 0.1), 0.09, right=FWD, fit=[BOLTS, ("vents", 0.0, 0.22, 0.3, 0.03, 2), ("port", 0.0, -0.18, 0.08)])),
        ("Inner", slab((-0.545, 0.0, -0.42), (-1, 0, 0), hexa(0.5, 0.8, 0.1), 0.08, right=FWD, mat=P2, fit=[BOLTS])),
        ("Under", slab((0.0, -0.57, -0.42), BACK, hexa(0.5, 0.8, 0.1), 0.08, mat=P2, clad=False, fit=[("vents", 0.0, 0.0, 0.28, 0.03, 3)])),
        ("Collar", house([(b + 0.02, 0.6, -0.3, 0.3, 0.14), (b - 0.2, 0.56, -0.28, 0.28, 0.13), (b - 0.2, 0.46, -0.23, 0.23, 0.11), (b - 0.36, 0.44, -0.22, 0.22, 0.1)], mat=CORE)),
    ]


# --- pelvis and legs ---------------------------------------------------------------------------------------------------------

def pelvis():
    """Hero: a codpiece block hanging between the legs under the waist, a tasset over each hip's front; rear: a
    skirt plate between the legs, a hood over each hip drum."""
    cod = faces([((0, 0.98, -0.3), (0, 1, -0.12)), ((0, 0, 0.3), UP), ((0, 0, -1.0), (0, 0, -1)), ((0, 0.98, -0.78), (0, 0.7, -1)), ((0.47, 0, 0), OUT), ((-0.47, 0, 0), (-1, 0, 0)),
                 ((0.47, 0.8, 0), (1, 0.7, 0)), ((-0.47, 0.8, 0), (-1, 0.7, 0)), ((0, 0.3, 0), BACK), ((0, 0.98, 0.14), (0, 0.5, 1))])
    rows = [
        ("Cod", solid(cod, mat=P, clad=True, bevel=0.03, clad_min=0.2, clad_split=0.7)),
        ("CodStep", slab((0, 1.05, -0.22), (0, 1, -0.12), hexa(0.6, 0.4, 0.08), 0.08, mat=P2, clad=False, fit=[("slot", 0.0, 0.0, 0.3, 0.07), BOLTS])),
        ("Keel", house([(-1.0, 0.66, -0.5, 0.36, 0.12), (-0.36, 0.84, -0.56, 0.4, 0.12)], mat=P2, clad=True, clad_min=0.2)),
        ("Skirt", slab((0, -0.7, -0.26), (0, -1, -0.1), hexa(0.98, 1.0, 0.14), 0.14, fit=[BOLTS, ("vents", 0.0, 0.2, 0.44, 0.035, 3)])),
        ("SkirtStep", slab((0, -0.76, -0.56), (0, -1, -0.1), hexa(0.56, 0.3, 0.06), 0.07, mat=P2, clad=False, fit=[("handle", 0.0, 0.0, 0.24)])),
    ]
    for s, tag in ((1, "R"), (-1, "L")):
        rows += [
            (f"Tasset{tag}", slab((s * 1.02, 0.84, 0.16), (s * 0.22, 1, 0.12), [(-0.43, 0.36), (0.43, 0.36), (0.43, -0.12), (0.2, -0.4), (-0.3, -0.4), (-0.43, -0.2)], 0.13, fit=[BOLTS, ("step", hexa(0.46, 0.26, 0.06), 0.0, 0.1, 0.045)])),
            (f"Hood{tag}", slab((s * 1.12, 0.0, 0.6), (s * 0.3, 0, 1), hexa(0.8, 1.2, 0.14), 0.12, up=FWD, fit=[BOLTS, ("eye", 0.0, 0.3)])),
            (f"Seat{tag}", slab((s * 1.02, -0.8, 0.14), (s * 0.22, -1, 0.1), octa(0.84, 0.66, 0.14, 0.1), 0.12, mat=P2, fit=[BOLTS])),
        ]
    return rows


def thigh(L):
    """Hero: a cuisse, a broad sloped plate over the thigh's front from under the tasset to the knee, stepped; the
    outer plate with its port; rear: the thigh's back plate. The knee's bearing stands bare below them (HIP JOINT's
    large-diameter bearing, which the full views put at the knee)."""
    return [
        ("core", house([(-0.5, 0.82, -0.42, 0.42, 0.14), (-L + 0.3, 0.86, -0.44, 0.44, 0.14)])),
        ("Cuisse", slab((0.02, 0.6, -0.86), (0, 1, 0.1), [(-0.5, 0.43), (0.34, 0.43), (0.5, 0.2), (0.5, -0.2), (0.3, -0.43), (-0.36, -0.43), (-0.5, -0.26)], 0.18, fit=[BOLTS, ("step", hexa(0.52, 0.3, 0.06), 0.0, 0.16, 0.05), ("slot", 0.0, -0.22, 0.3, 0.07)])),
        ("Outer", slab((0.55, 0.0, -0.84), (1, 0.05, 0.03), [(-0.44, 0.4), (0.3, 0.44), (0.46, 0.2), (0.46, -0.3), (0.28, -0.46), (-0.4, -0.42), (-0.5, -0.1)], 0.14, right=FWD,
                       fit=[BOLTS, ("port", 0.0, 0.08, 0.1)])),
        ("OuterStep", slab((0.6, -0.06, -1.02), (1, 0.05, 0.03), hexa(0.46, 0.2, 0.05), 0.07, right=FWD, mat=P2, clad=False, fit=[("vents", 0.0, 0.0, 0.26, 0.03, 2)])),
        ("Inner", slab((-0.52, 0.0, -0.86), (-1, 0.05, 0), hexa(0.7, 0.7, 0.14), 0.11, right=FWD, mat=P2, fit=[BOLTS])),
        ("Rear", slab((0.0, -0.56, -0.84), (0, -1, 0.05), hexa(0.84, 0.76, 0.14), 0.13, fit=[BOLTS, ("handle", 0.0, 0.22, 0.26)])),
        ("RearStep", slab((0.0, -0.62, -1.0), (0, -1, 0.05), hexa(0.46, 0.26, 0.06), 0.08, mat=P2, clad=False, fit=[("vents", 0.0, 0.0, 0.26, 0.03, 3)])),
        ("Lame", slab((0.0, 0.6, -L + 0.06), (0, 1, -0.3), hexa(0.74, 0.3, 0.08), 0.1, mat=P2, clad=False)),
    ]


def shin(L, gland):
    """Hero, both legs, and LOWER LEG (REAR). One greave down the shin's front, unbroken from under the knee guard to
    GREAVE_END above the ankle pin; a cheek each side down to the gland, a rail under the window and a stile behind
    it, so the strut shows through a framed opening (window: the rim); two calf blocks behind with the rams bare
    between them. `gland` is the gland's distance below the knee pin."""
    y0, y1 = GREAVE_Y
    top, end = -0.14, -(L - GREAVE_END)
    mid, tall = (top + end) / 2, top - end
    w = 1.24
    x = w / 2
    win = (-gland + 0.06, end + 0.085)           # the window's top and bottom: from just over the gland to the rail
    rows = [
        ("core", house([(-0.2, 0.74, -0.38, 0.42, 0.12), (-gland + 0.06, 0.78, -0.4, 0.44, 0.12)])),
        ("KneeGuard", slab((0.0, 0.7, 0.02), (0, 1, 0.35), hexa(0.7, 0.44, 0.12), 0.24, mat=P2, fit=[BOLTS, ("step", hexa(0.4, 0.2, 0.05), 0.0, 0.0, 0.05)])),
        ("Greave", slab((0.0, y1, mid), FWD, octa(w, tall, 0.3, 0.16), y1 - y0, fit=[BOLTS, ("step", hexa(0.56, 0.5 * tall, 0.1), 0.0, 0.1, 0.05), ("handle", 0.0, -0.4 * tall, 0.24)])),
        ("GreaveToe", slab((0.0, y1 + 0.05, end + 0.16), (0, 1, -0.1), hexa(0.7, 0.2, 0.05), 0.07, mat=P2, clad=False, fit=[("slot", 0.0, 0.0, 0.36, 0.06)])),
        ("CalfHead", slab((0.0, -0.5, -0.2), (0, -1, 0.35), hexa(0.8, 0.4, 0.09), 0.12, mat=P2, clad=False)),
    ]
    for s, tag in ((1, "o"), (-1, "i")):          # outer and inner: the leg's two faces carry the same opening
        up = [(-0.5, 0.36), (0.3, 0.36), (0.5, 0.18), (0.5, win[0] + 0.5), (-0.5, win[0] + 0.5)]
        rows += [
            (f"Cheek{tag}", slab((s * x, 0.12, -0.5), (s, 0, 0), up, 0.1, right=FWD, fit=[BOLTS, ("port", -0.08, 0.02, 0.09)])),
            (f"Rail{tag}", slab((s * x, 0.12, (win[1] + end - 0.03) / 2), (s, 0, 0), [(-0.5, 0.058), (0.5, 0.058), (0.5, -0.058), (-0.42, -0.058)], 0.1, right=FWD, clad=False, taper=0.02)),
            (f"Stile{tag}", slab((s * x, -0.3, (win[0] + win[1]) / 2), (s, 0, 0), [(-0.08, (win[0] - win[1]) / 2 + 0.01), (0.08, (win[0] - win[1]) / 2 + 0.01), (0.08, -(win[0] - win[1]) / 2 - 0.01), (-0.08, -(win[0] - win[1]) / 2 - 0.01)], 0.1, right=FWD, clad=False, taper=0.02)),
            (f"Calf{tag}", slab((s * 0.45, -0.52, -0.56), (s * 0.1, -1, 0), hexa(0.3, 0.74, 0.06), 0.12, mat=P2, clad=False, fit=[("vents", 0.0, 0.1, 0.16, 0.03, 2)])),
        ]
    return rows


def window(g, frame, L, gland, sx):
    """The rim round each cheek's opening: four bars proud of the cheek's face, so the opening reads as made."""
    end = -(L - GREAVE_END)
    z0, z1 = end + 0.085, -gland + 0.06
    ya, yb = -0.22, GREAVE_Y[0]
    for s in (-1, 1):
        x = s * 0.63
        for y, z, sy, sz in (((ya + yb) / 2, z1 + 0.02, yb - ya + 0.08, 0.04), ((ya + yb) / 2, z0 - 0.02, yb - ya + 0.08, 0.04), (ya - 0.02, (z0 + z1) / 2, 0.04, z1 - z0), (yb + 0.02, (z0 + z1) / 2, 0.04, z1 - z0)):
            g.box(frame @ T((sx * x, y, z)), (0.03, sy, sz))


def spat():
    """The fork's armour, inside the greave: an ankle guard across the front below the torque links' lower pin and
    a boot each side, 1.0 m across where the greave is 1.04 m inside. In the fork's frame: origin on the fork's
    head, the ankle pin at z -DROP."""
    return [
        ("Guard", slab((0.0, 0.57, -0.25), (0, 1, 0.08), hexa(0.9, 0.3, 0.07), 0.1, mat=P2, clad=False, fit=[("slot", 0.0, 0.0, 0.4, 0.06)])),
        ("BootO", slab((0.5, 0.08, -0.2), OUT, hexa(0.72, 0.36, 0.08), 0.1, right=FWD, mat=P2, clad=False, fit=[("port", 0.0, -0.02, 0.07)])),
        ("BootI", slab((-0.5, 0.08, -0.2), (-1, 0, 0), hexa(0.72, 0.36, 0.08), 0.1, right=FWD, mat=P2, clad=False)),
    ]


MARKS = {("Block", "L", "num"): ("03", 0.46), ("Torso", "", "num"): ("03", 0.24)}
TABLES = {"Torso": torso, "Block": block, "UpperArm": lambda: upper_arm(0.78), "ElbowGuard": elbow_guard, "Forearm": lambda: forearm(0.7), "Pelvis": pelvis,
          "Thigh": lambda: thigh(1.32), "Shin": lambda: shin(1.5, 0.9), "Spat": spat}
KINDS = {f"{part}.{row[0]}": "hard" for part, fn in TABLES.items() for row in fn()}


# --- machinery between the plates --------------------------------------------------------------------------------------------

def eye_ports(core):
    """CHEST WEAPONS (short-range energy cannons): a boxed port in each upper corner of the prow, a hooded frame
    round a dark recess, the emitter's lens lit amber inside."""
    W = core.matrix_world.copy()
    if "eye_amber" not in bpy.data.materials:
        M.material("eye_amber", (0.02, 0.012, 0.004), 0.0, 0.2, emission=((1.0, 0.55, 0.16), 7.0))
    for s, tag in ((1, "R"), (-1, "L")):
        HP.part("Eye", tag, [
            ("Frame", solid([(x, y, z) for x in (0.5, 1.03) for y in (1.3, 1.74) for z in (0.52, 0.96)], mat=P, bevel=0.03)),
            ("Lid", slab((0.765, 1.78, 0.99), (0, 0.3, 1), hexa(0.6, 0.16, 0.03), 0.07, up=FWD, mat=P2, clad=False)),
        ], W, core, s, kinds=KINDS)
        def port(g, s=s):
            for dx, dz, sx_, sz in ((0, 0.19, 0.44, 0.04), (0, -0.17, 0.44, 0.04), (0.2, 0.01, 0.04, 0.34), (-0.2, 0.01, 0.04, 0.34)):
                g.box(W @ T((s * (EYE[0] + dx), EYE[1] + 0.01, EYE[2] + dz)), (sx_, 0.05, sz))
            g.lathe(W @ M.frame_at((s * EYE[0], EYE[1] - 0.03, EYE[2]), FWD, UP), [(0.13, 0), (0.13, 0.04), (0.1, 0.05), (0.1, 0.02), (0, 0.02)], 28)
        HP.machine(f"Eye{tag}.port", core, port, "gunmetal")
        HP.machine(f"Eye{tag}.pit", core, lambda g, s=s: g.box(W @ T((s * EYE[0], EYE[1] - 0.005, EYE[2] + 0.01)), (0.38, 0.02, 0.32)), "pit")
        HP.machine(f"Eye{tag}.lamp", core, lambda g, s=s: g.cylinder(W @ M.frame_at((s * EYE[0], EYE[1], EYE[2]), FWD, UP), 0.055, 0.03, 24), "eye_amber")


def torso_machinery(core):
    """COCKPIT DETAIL's visor; BACK DETAIL's spine (a ribbed column between the back boxes, cable trunks beside it),
    the antennas on the hump, the waist's bellows under the belly."""
    W = core.matrix_world.copy()
    visor = M.frame_at((0, 0.93, 1.655), (0, 1, 0.4), UP)
    HP.machine("Cockpit.glass", core, lambda g: g.box(W @ visor, (0.96, 0.17, 0.05)), "glass", 1.0)
    def spine(g):
        HP.drum(g, W @ M.frame_at((0, -1.02, 0.3), UP, FWD), 0.17, 1.4, ribs=9, depth=0.05)
        for s in (-1, 1):
            g.box(W @ T((s * 0.24, -0.96, 1.0)), (0.06, 0.12, 1.4))
            for k in range(6):
                g.box(W @ T((0, -1.1, 0.42 + 0.23 * k)), (0.5, 0.05, 0.05))
    HP.machine("Core.spine", core, spine, "gunmetal")
    def masts(g):
        for x, y, h in ((0.42, -0.6, 0.5), (-0.5, -0.68, 0.36), (0.2, -0.74, 0.24)):
            g.cylinder(W @ T((x, y, 1.86 + h / 2)), 0.012, h, 8)
            g.cylinder(W @ T((x, y, 1.89)), 0.035, 0.06, 10)
    HP.machine("Core.masts", core, masts, "gunmetal")
    HP.machine("Core.bellows", core, lambda g: HP.drum(g, W @ M.frame_at((0, 0, -0.1), UP, FWD), 0.6, 0.3, ribs=3, depth=0.07), "rubber")
    for s in (-1, 1):                                                   # cable trunks from the spine's foot to each radiator block's underside
        HP.hose(f"Core.trunk{s}", core, W @ Vector((s * 0.2, -1.0, 0.5)), W.to_3x3() @ Vector((s, -0.6, 0.2)), W @ Vector((s * 1.2, -0.7, 0.72)), W.to_3x3() @ Vector((0.2 * s, 0.2, 1)), 0.05, stiffness=0.6)


def muzzle(arm, length, r):
    """FOREARM CANNON: the barrel's muzzle brake (a stepped sleeve with two rows of ports) and the thick sleeve over
    its root, on the kit barrel, so both recoil with it."""
    cannon = arm["cannon"]
    W = cannon.matrix_world.copy()
    def build(g):
        g.lathe(W @ T((0, 0, length - 0.5)), [(r * 0.8, 0), (1.3 * r, 0), (1.3 * r, 0.05), (1.2 * r, 0.08), (1.2 * r, 0.42), (1.3 * r, 0.45), (1.3 * r, 0.52), (0.62 * r, 0.52), (0.62 * r, 0.3)], 32)
        g.lathe(W @ T((0, 0, 0.42)), [(r, 0), (1.5 * r, 0), (1.5 * r, 0.4), (1.3 * r, 0.46), (1.3 * r, 0.7), (1.02 * r, 0.74), (1.02 * r, length - 0.92), (0.8 * r, length - 0.92)], 32)
    HP.machine(f"{cannon.name}.brake", cannon, build, "gunmetal")
    def ports(g):
        for k in range(8):
            for z in (0.16, 0.3):
                g.cylinder(W @ T((0, 0, length - 0.5 + z)) @ Matrix.Rotation(math.tau * k / 8, 4, "Z") @ T((1.21 * r, 0, 0)) @ Matrix.Rotation(math.pi / 2, 4, "Y"), 0.04, 0.02, 10)
    HP.machine(f"{cannon.name}.ports", cannon, ports, "pit")


def dress(body, cfg):
    """Every table on its kit part. Returns {"plates": hardplate.HARD, "count": hardplate.COUNT}."""
    only = [n for n in os.environ.get("MECH_ONLY", "").split(",") if n]
    want = lambda name: not only or name in only                                       # noqa: E731
    pel, legs, core, arms = body["pelvis"], body["legs"], body["core"], body["arms"]
    (L1, w1, d1), (L2, w2, d2) = cfg["links"]
    ol = cfg["oleo"]
    gland = L2 - (ol["travel"] + 0.9 * ol["bore_r"] + ol["drop"])
    M.update()
    if want("Torso"):
        HP.part("Torso", "", torso(), core.matrix_world.copy(), core, 1, seed=1, marks=MARKS, kinds=KINDS)
        eye_ports(core)
        torso_machinery(core)
    if want("Block"):
        for side, sx in (("R", 1), ("L", -1)):
            HP.part("Block", side, block(), core.matrix_world @ T((sx * BLOCK[0], BLOCK[1], 0)), core, sx, seed=3, marks=MARKS, kinds=KINDS)
    if want("Pelvis"):
        HP.part("Pelvis", "", pelvis(), pel.matrix_world.copy(), pel, 1, seed=5, marks=MARKS, kinds=KINDS)
    for side, arm in arms.items():
        sx = arm["sx"]
        if want("UpperArm"):
            HP.part("UpperArm", side, upper_arm(cfg["arm"]["upper"]), HP.link_frame(arm["upper"]), arm["upper"], sx, seed=7, kinds=KINDS)
        if want("ElbowGuard"):
            HP.part("ElbowGuard", side, elbow_guard(), HP.link_frame(arm["elbow"]), arm["elbow"], sx, seed=8, kinds=KINDS)
            M.sleeve_hinge(f"Elbow{side}", arm["elbow"], 0.17, sleeve=(0.56, 0.56))
        if want("Forearm"):
            HP.part("Forearm", side, forearm(cfg["arm"]["fore"]), HP.link_frame(arm["fore"], top=True), arm["fore"], sx, seed=9, kinds=KINDS)
            muzzle(arm, cfg["guns"][side][1], cfg["guns"][side][0])
    for side, leg in legs.items():
        sx = -1 if side == "L" else 1
        th, sh = leg["links"]
        fork = leg["oleo"]
        M.slew_bearing(f"Leg{side}.HipBearing", leg["hip"], M.local_sockets(leg["hip"])["hip_r" if sx < 0 else "hip_l"], 0.54, 0.24)     # on the hip drum's outer face: the thigh swivels under it
        M.clevis_knee(f"Leg{side}.Knee", th, 0.36, cheek=0.1, strap=0.7)
        if want("Thigh"):
            HP.part("Thigh", side, thigh(L1), HP.link_frame(th), th, sx, seed=11, kinds=KINDS)
        if want("Shin"):
            F = HP.link_frame(sh)
            HP.part("Shin", side, shin(L2, gland), F, sh, sx, seed=13, kinds=KINDS)
            HP.machine(f"Leg{side}.WindowRim", sh, lambda g, F=F, sx=sx: window(g, F, L2, gland, sx), "gunmetal")
        if want("Spat"):
            HP.part("Spat", side, spat(), HP.link_frame(fork), fork, sx, seed=15, kinds=KINDS)
        leg["rams"] = M.recessed_rams(f"Leg{side}", sh, leg["foot"], 0.09, 0.17, 0.1, (0.24, 0.1))     # walk4's: seated high, they span the strut's slide too
    return {"plates": HP.HARD, "count": HP.COUNT}


def marks(body, cfg):
    """The build's marked points in the world, named as concepts.json names them (the second pass's marks): the
    joints (the legs' middle at knee and ankle, the elbows, the waist; "shoulder" is the block's middle, which is
    what the rear view's mark is on) and the points off their plane (the eye ports, the hood's brow, the prow's
    corners under the ports, the 03, the blocks' corners, the radiators' corners, the toes, the muzzles)."""
    M.update()
    core, legs, arms = body["core"], body["legs"], body["arms"]
    tw = core.matrix_world
    bx, by = BLOCK
    out = {"waist": tw @ Vector((0, 0, -0.1)), "hood_fr": tw @ Vector((0.5, 0.84, 1.85)), "hood_fl": tw @ Vector((-0.5, 0.84, 1.85)),
           "nose_br": tw @ Vector((1.06, 1.52, 0.45)), "nose_bl": tw @ Vector((-1.06, 1.52, 0.45)), "p03": tw @ Vector((-bx, by + 0.98, 1.27))}
    for s, tag in ((1, "r"), (-1, "l")):
        f = by + 0.98
        out.update({f"eye_{tag}": tw @ Vector((s * EYE[0], EYE[1], EYE[2])),
                    f"blk_{tag}_fti": tw @ Vector((s * (bx - 0.47), f, 1.61)), f"blk_{tag}_fto": tw @ Vector((s * (bx + 0.47), f, 1.61)),
                    f"blk_{tag}_fbo": tw @ Vector((s * (bx + 0.47), f, 0.89)), f"blk_{tag}_fbi": tw @ Vector((s * (bx - 0.47), f, 0.89)),
                    f"blk_{tag}_oft": tw @ Vector((s * (bx + 0.72), by + 0.74, 1.88)), f"blk_{tag}_ofb": tw @ Vector((s * (bx + 0.72), by + 0.74, 0.82)),
                    f"blk_{tag}_ort": tw @ Vector((s * (bx + 0.72), by - 0.8, 1.88)), f"blk_{tag}_orb": tw @ Vector((s * (bx + 0.72), by - 0.8, 0.82)),
                    f"shoulder_{tag}": tw @ Vector((s * bx, by, 1.4)),
                    f"rad_{tag}_to": tw @ Vector((s * (bx + 0.46), by - 1.04, 2.03)), f"rad_{tag}_ti": tw @ Vector((s * (bx - 0.46), by - 1.04, 2.03)),
                    f"rad_{tag}_bo": tw @ Vector((s * (bx + 0.46), by - 1.04, 0.77))})
    for side, leg in legs.items():
        s = side.lower()
        ft = leg["foot"]
        out[f"hip_{s}"], out[f"knee_{s}"], out[f"ankle_{s}"] = leg["hip"].matrix_world.translation.copy(), leg["links"][1].matrix_world.translation.copy(), ft.matrix_world.translation.copy()
        inv, ys = ft.matrix_world.inverted(), []
        for o in [ft] + list(ft.children_recursive):
            if o.type == "MESH":
                ys += [(inv @ (o.matrix_world @ Vector(c))).y for c in o.bound_box]
        out[f"toe_{s}"] = ft.matrix_world @ Vector((0, max(ys), cfg["foot"][2] - 0.2))
    for side, arm in arms.items():
        s = side.lower()
        out[f"elbow_{s}"] = arm["fore"].matrix_world.translation.copy()
        out[f"muzzle_{s}"] = arm["cannon"].matrix_world @ Vector((0, 0, cfg["guns"][side][1]))
    return out


RIGID = ("eye", "hood", "nose", "p03", "blk")
