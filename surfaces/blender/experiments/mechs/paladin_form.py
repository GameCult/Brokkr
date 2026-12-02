"""PALADIN as numbers (concept sheet images/27.webp): the skeleton, the marks on the sheet's three views, the solved
cameras, the masses and where they split into plates. Plain Python and numpy; no Blender, no Pillow. paladin.py
builds from it, paladin_sheets.py scores against it.

  python paladin_form.py solve     solves the hero, rear and side cameras from JOINTS, LANDMARKS and VIEWS' marks
                                   (camsolve, the horizon held) and writes paladin_cameras.json beside this file

Frames. World: x to the mech's right, y forward, z up, metres, origin on the ground under the hips' middle. Torso:
the same axes at WAIST (the slew ring's top). The sheet's pixels are the 1024-wide sheet's own.

The character line (BELT) is the chest's knuckle: the hard edge where the sloped glacis under the turret breaks to
the hull's upright band, a shallow chevron in plan with the amber lamp at its stem, carried outboard by the
pauldrons' own knuckles at the same height and repeated above by the turret's visor band. It was built first, and
every mass above the waist is fitted round it.
"""
import json
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEIGHT = 11.0                              # to the battery's top; the antennas stand above it
WAIST = (0.0, 0.25, 6.65)                   # the torso stands a little forward of the hips (side view: the battery's middle between knee and ankle)

# The skeleton, world. hip is the thigh's head on the hip drum's axis; muzzle_r the gatling's muzzle.
JOINTS = {
    "waist": (0.0, 0.25, 6.65),
    "hip_r": (1.55, 0.05, 5.55), "hip_l": (-1.55, 0.05, 5.55),
    "knee_r": (1.75, 0.80, 3.70), "knee_l": (-1.75, 0.80, 3.70),
    "ankle_r": (1.85, 0.05, 1.15), "ankle_l": (-1.85, 0.05, 1.15),
    "shoulder_r": (2.95, 0.5, 8.55), "shoulder_l": (-2.95, 0.5, 8.55),
    "elbow_r": (3.20, 0.6, 6.95), "elbow_l": (-3.0, 0.45, 7.05),
    "muzzle_r": (3.35, 3.4, 4.15), "wrist_l": (-3.3, 1.1, 5.1),
}
# Landmarks that are not joints, world: they hold the cameras where the joints are nearly in one plane.
LANDMARKS = {
    "lamp": (0.0, 0.25 + 2.3, 6.65 + 1.25),             # the amber lamp on the belt's stem
    "visor": (0.0, 0.25 + 1.5, 6.65 + 2.81),            # the middle of the turret's visor band
    "battery": (3.1, 0.25 + 1.3, 10.45),              # the middle of the battery's face
    "ew": (-3.1, 0.25 + 1.96, 6.65 + 2.25),            # the middle of the EW module's lower face
    "exch_l": (-1.15, 0.25 - 1.5, 8.7), "exch_r": (1.15, 0.25 - 1.5, 8.7),   # the middles of the heat exchangers' grilles
}
HORIZON = 396                               # the sheet row the soldiers' heads stand on, in all three views: the cameras' eye is a soldier's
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
PAULDRON_TRACE = {"r": [(48, 56), (38, 88), (62, 122), (108, 98)],      # the right pauldron's knuckle: outer top, outer corner, lower tip, inner
                  "l": [(268, 70), (318, 74), (338, 140), (296, 124)]}
THIGH_TRACE = {"r": [(128, 196), (166, 215), (172, 262), (150, 290), (100, 276), (96, 215)]}   # the right thigh shield's outline

# --- masses --------------------------------------------------------------------------------------------------------
# The turret: a low cap of clipped corners on the deck, the visor band across its brow. Torso frame.
TURRET = {"at": (0.0, 0.25, 2.56), "half": 1.3, "front": 1.3, "rear": 0.85, "height": 0.62, "clip": 0.45, "crown": 0.78}
# The left pauldron, in its own frame at PAULDRON_AT (torso frame; outboard is -x), mirrored for the right: a slab
# whose roof falls outboard from the crown to a knuckle at the belt's height, undercut below it.
PAULDRON_AT = (-3.1, 0.3, 1.85)
PAULDRON = {"half_y": 1.35, "crown": (0.95, 1.25), "knuckle": (-1.0, -0.15), "foot": (-0.55, -1.05), "inner_foot": (0.75, -0.9), "nose": 0.3}
EXCHANGER = {"x": 1.15, "y": -1.15, "z": (0.75, 3.3), "width": 1.25, "depth": 0.7}
# The legs' armour, each in a frame along its link (z up the link, y forward, x outboard), lengths in metres.
THIGH_SHIELD = {"width": 1.75, "top": 0.7, "bottom": -2.0, "t": 0.4}      # rises above the hip's axis, as the hero view has it
SHIN = {"width": 1.45, "depth": 1.5}
FOOT = {"toes": 3, "toe": (0.62, 1.15, 0.62), "heel": (0.55, 0.8, 0.5)}


def world(name):
    return (JOINTS | LANDMARKS)[name]


def cameras():
    return json.loads((HERE / "paladin_cameras.json").read_text(encoding="utf-8"))


def solve():
    """The three cameras, by camsolve (this branch's solver) and not brokkr_reference.core: every view holds soldiers
    standing at different depths whose heads lie on one row of the sheet (HORIZON), so the camera stands at a
    soldier's eye height, and only camsolve can hold a horizon. Without it the hero camera came out 5.5 m up and
    drew the feet from above."""
    import camsolve
    out = {}
    for tag, view in VIEWS.items():
        names = list(view["marks"])
        W, Px = {k: list(world(k)) for k in names}, {k: list(view["marks"][k]) for k in names}
        if tag == "side":       # square-on along x: camsolve's square looks along y only, brokkr_reference's along any axis
            surface = Path(os.environ["BROKKR_SURFACE"]) if os.environ.get("BROKKR_SURFACE") else HERE.parents[1]
            sys.path.insert(0, str(surface / "brokkr_reference"))      # core.py alone: the package's __init__ wants bpy
            import core
            cam = core.solve(W, Px, view["box"], model="square")
            cam["lens_range"] = cam["lens_band"]
        else:
            cam = camsolve.solve(W, Px, view["box"], horizon=HORIZON)
        out[tag] = cam
        print(f"CAMERA {tag}: {cam['model']}, lens {cam['lens']:.0f} mm (range {cam['lens_range'][0]:.0f}..{cam['lens_range'][1]:.0f}), azimuth {cam['azimuth']:.1f}, elevation {cam['elevation']:.1f}, "
              f"distance {cam['distance']:.1f} m, eye {cam['C'][2]:.2f} m up, rms {cam['rms']:.1f} px, left-out {cam['left_out']:.1f} px, worst {cam['worst'][0]} {cam['worst'][1]:.1f}")
        print("   " + ", ".join(f"{k} {r[0]:+.0f},{r[1]:+.0f}" for k, r in cam["residuals"].items()))
    (HERE / "paladin_cameras.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__" and "solve" in sys.argv:
    solve()
