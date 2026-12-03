"""PALADIN as numbers (concept sheet images/27.webp): the skeleton's targets, the marks on the sheet's three views,
the solved cameras, the character line, and the plate edges traced on the views. Plain Python and numpy; no Blender,
no Pillow. paladin.py builds from it, paladin_sheets.py scores against it.

Frames. World: x to the mech's right, y forward, z up, metres, origin on the ground under the hips' middle. Torso:
the same axes at WAIST (the waist pin's top). The sheet's pixels are the 1024-wide sheet's own.

The skeleton is kit parts (bipedkit.py): JOINTS are the targets its limbs are aimed at, and the joints the cameras
are solved on are read back from the kit as it stands (solve(points)), not from this table. The targets were posed
on the marks: each limb joint moved, across the line of sight only, to where the hero, rear and side marks' sight
lines pass nearest (work/pose_probe.py); the hips and shoulders, which one rigid body carries, are kept symmetric.

The cameras are solved free of any horizon. The first pass held the hero camera's horizon on the row of the
soldiers' heads, which stood the eye 1.9 m up and drew the figure from under; the marks alone stand it about
5.5 m up, level with the hips, as the sheet draws it (the feet seen from above, the pauldrons' roofs not seen).

The character line (BELT) is the chest's knuckle: the hard edge where the sloped glacis under the turret breaks to
the hull's upright band, a shallow chevron in plan with the amber lamp at its stem.

TRACES are plate edges read off the sheet at 8x under a 10 px grid (work/grid.py), a pixel a corner, to about
2 px; corners another plate hides are guessed and named in HIDDEN.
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
KIT = {"hip_span": 2.9, "hip_z": 6.1, "waist_z": 0.75, "hip_drop": 0.42, "pin_r": 0.11, "thigh": 1.96, "shin": 2.72, "ankle_drop": 0.3, "foot": (1.6, 2.0, 0.7),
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

# --- plate edges traced on the views: {plate: (view, [(u, v) a crown corner, ...])} ------------------------------------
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
HIDDEN = {"ThighR.Shield": "its lower edge runs under the knee guard", "ThighR.Outer": "its lower corners stand behind the shield", "ThighL.Inner": "its upper corner is in the hip's shadow",
          "ShinR.Lower": "its foot is behind the ankle block", "PauldronR.Outer": "its rear edge is the silhouette", "ShinL.Inner": "dark on dark: read to about 4 px"}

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
# The legs' armour, each in a frame along its link (z up the link, y forward, x outboard), lengths in metres.


def world(name):
    return (JOINTS | LANDMARKS)[name]


def cameras():
    return json.loads((HERE / "paladin_cameras.json").read_text(encoding="utf-8"))


def solve(points=None, write=True):
    """The three cameras from the marks and `points` (world, by name: the kit's joints as they stand, the landmarks;
    JOINTS and LANDMARKS where absent). Hero and rear by camsolve with no horizon held (the free model, or the better of upright and
    rolled where the free one stands the eye under the ground); the side view square-on
    along x by brokkr_reference.core. Each camera also carries "shift": per marked name, how far the point as built
    is drawn from its mark (du, dv): what a trace near that joint is moved by before it is fitted."""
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
            cam = camsolve.solve(W, Px, view["box"], model="free")
            if cam["C"][2] < 1.0:           # a free centre can trade the eye's height away: this one stood under the ground
                tried = [camsolve.solve(W, Px, view["box"], model=m) for m in ("upright", "rolled")]
                cam = min([c for c in tried if c["C"][2] >= 1.0] or tried, key=lambda c: c["rms"])
        cam["shift"] = {k: [float(v) for v in r] for k, r in cam["residuals"].items()}
        out[tag] = cam
        print(f"CAMERA {tag}: {cam['model']}, lens {cam['lens']:.0f} mm (range {cam['lens_range'][0]:.0f}..{cam['lens_range'][1]:.0f}), azimuth {cam['azimuth']:.1f}, elevation {cam['elevation']:.1f}, "
              f"distance {cam['distance']:.1f} m, eye {cam['C'][2]:.2f} m up, rms {cam['rms']:.1f} px, left-out {cam['left_out']:.1f} px, worst {cam['worst'][0]} {cam['worst'][1]:.1f}", flush=True)
    if write:
        (HERE / "paladin_cameras.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__" and "solve" in sys.argv:
    solve()
