"""The walker of concept sheet 23 as numbers: where its masses, joints and long lines stand in the world, where the
sheet draws them, and the camera that follows from the two. Plain Python (numpy, camsolve); no Blender.

The sheet is one painted view with no insets and no rear view, so nothing here is measured square-on: the layout
(LAYOUT) was read off the painting through a first guess of the camera (the mech's two guns give the image of its
lateral axis, the legs' planes the forward one), then the camera was solved from the layout's marked points
(MARKS) and the layout corrected against its residuals. The camera's rms is therefore how well one rigid layout
explains the painting, not an error against a known truth.

  world    x to the mech's right, y forward, z up, metres; the ground is z = 0; the sheet shows the mech's LEFT side
  points() the marked points' places in the world, from LAYOUT
  camera() camsolve.solve of points() against MARKS
  FLOW     the concept's long lines, traced on the sheet, in its pixels
  python walker_skel.py <out dir>   prints the camera, writes walker_camera.json
"""
import json
import math
import sys
from pathlib import Path

import camsolve

UNIT = 1024
BOX = [0, 0, 1024, 1024]
GROUND, TOP = 905, 18            # the sheet's rows of the near sole and of the stack's top: the figure's height in pixels

LAYOUT = dict(
    hip_z=6.8, leg_x=1.9, thigh=3.55, shin=3.45, ankle_z=1.0,
    # hull, in metres from the middle of the hip axis. SECTIONS are stations down the prow, each (y, belly z, belly half
    # width, flank-top z, flank-top half width, roof z, roof half width): the flank-top run is the prow crease
    rear_y=-2.0, block_y=1.6, nose_y=6.1, block_hw=1.6, block_z=(0.3, 2.95), stack_z=3.92,
    sections=[(1.6, 0.5, 1.3, 2.54, 1.32, 2.9, 0.9), (4.0, 0.85, 1.05, 2.17, 1.08, 2.38, 0.7), (5.3, 0.42, 0.85, 1.97, 0.88, 2.05, 0.55), (6.1, 0.18, 0.62, 1.14, 0.66, 1.17, 0.45)],
    # guns: the trunnion pin behind the receiver, the bore pitched nose-down
    gun_x=3.47, gun_y=1.05, gun_z=0.2, gun_pitch=19.0, gun_len=7.3,
    # where each foot stands (its ankle, fore and aft of the hip): the left leg trails, the right leads
    ankle_l=-2.8, ankle_r=1.5)

# what the sheet draws, in its own pixels. _l is the mech's left, the side toward the camera.
MARKS = {"nose": [350, 283], "muzzle_l": [470, 488], "muzzle_r": [25, 502], "trunnion_l": [815, 318], "panel_l": [735, 142], "top": [668, 36],
         "sponson_l": [525, 210], "sole_l": [860, 880], "sole_r": [420, 805], "knee_l": [742, 572], "knee_r": [432, 568], "ankle_l": [865, 790], "ankle_r": [462, 765]}

# the long lines, traced on the sheet. "prow" is the character line: the crease between the roof and the near flank,
# falling from the turret block's shoulder to the lens nose.
FLOW = {"prow": [[647, 132], [583, 137], [497, 157], [443, 177], [415, 210], [387, 242]],
        "roof_far": [[573, 93], [510, 115], [450, 138], [373, 170], [357, 187]],
        "cheek": [[663, 140], [590, 160], [550, 170], [507, 200]],
        "sill": [[513, 267], [458, 283], [403, 300]],
        "gun_l": [[700, 292], [645, 318], [590, 347], [540, 378], [490, 408], [455, 430]],
        "gun_r": [[330, 372], [250, 400], [170, 432], [90, 462], [22, 488]]}


CHARACTER = [230, 50, 870, 370]   # the prow, in the sheet's pixels: the close-up's box
# components for the components sheet: the sheet's crop and the built objects (name prefixes) that answer it
COMPONENTS = {"prow": {"box": [230, 60, 700, 360], "objects": ["Prow.", "Nose.", "Chin.", "CheekL", "CheekLensL"], "label": "prow, lens nose, cheek strake"},
              "block": {"box": [540, 0, 870, 250], "objects": ["Block.", "Stack.", "Number"], "label": "turret block and stack"},
              "gun": {"box": [420, 230, 860, 540], "objects": ["GunL.", "TrunnionL.", "ArmL."], "label": "left gun: arm, trunnion cradle, autocannon"},
              "leg": {"box": [640, 380, 960, 800], "objects": ["ThighL.", "KneeL.", "ShinL.", "Pelvis."], "label": "left leg: thigh, knee rams, shin"},
              "foot": {"box": [680, 740, 1010, 950], "objects": ["FootL."], "label": "left foot"}}


def knee(hip, ankle, a, b):
    """The knee of a two-link leg in its own plane ((y, z) pairs), bent forward."""
    dy, dz = ankle[0] - hip[0], ankle[1] - hip[1]
    d = min(math.hypot(dy, dz), a + b - 1e-6)
    along = (a * a - b * b + d * d) / (2 * d)
    off = math.sqrt(max(a * a - along * along, 0.0))
    uy, uz = dy / d, dz / d
    one, two = (hip[0] + along * uy - off * uz, hip[1] + along * uz + off * uy), (hip[0] + along * uy + off * uz, hip[1] + along * uz - off * uy)
    return one if one[0] > two[0] else two


def legs(L=LAYOUT):
    """{side: {"hip", "knee", "ankle"}} in the world; side "L" is x < 0."""
    out = {}
    for side, sx in (("L", -1), ("R", 1)):
        hip, ankle = (0.0, L["hip_z"]), (L["ankle_" + side.lower()], L["ankle_z"])
        k = knee(hip, ankle, L["thigh"], L["shin"])
        out[side] = {"hip": (sx * L["leg_x"], hip[0], hip[1]), "knee": (sx * L["leg_x"], k[0], k[1]), "ankle": (sx * L["leg_x"], ankle[0], ankle[1])}
    return out


def gun(L=LAYOUT):
    """(trunnion, muzzle, unit bore direction) of the right gun; mirror x for the left."""
    p = math.radians(L["gun_pitch"])
    d = (0.0, math.cos(p), -math.sin(p))
    t = (L["gun_x"], L["gun_y"], L["hip_z"] + L["gun_z"])
    return t, tuple(t[i] + L["gun_len"] * d[i] for i in range(3)), d


def points(L=LAYOUT):
    H, lg = L["hip_z"], legs(L)
    t, m, _ = gun(L)
    return {"nose": [0, L["nose_y"], H + 0.66], "muzzle_l": [-m[0], m[1], m[2]], "muzzle_r": list(m), "trunnion_l": [-t[0], t[1], t[2]],
            "panel_l": [-L["block_hw"], 0.2, H + 2.4], "top": [0, -0.5, H + L["stack_z"]], "sponson_l": [-1.15, 3.9, H + 1.55],
            "sole_l": [-L["leg_x"], L["ankle_l"] + 0.6, 0.0], "sole_r": [L["leg_x"], L["ankle_r"] + 0.6, 0.0],
            "knee_l": list(lg["L"]["knee"]), "knee_r": list(lg["R"]["knee"]), "ankle_l": list(lg["L"]["ankle"]), "ankle_r": list(lg["R"]["ankle"])}


def camera(L=LAYOUT, model="upright"):
    return camsolve.solve(points(L), MARKS, BOX, model=model, unit=UNIT, height_px=GROUND - TOP)


if __name__ == "__main__":
    cam = camera()
    print("\n".join(camsolve.report("walker", cam)))
    for k, (du, dv) in cam["residuals"].items():
        print(f"    {k:11s} {du:+6.1f} {dv:+6.1f}")
    if len(sys.argv) > 1:
        Path(sys.argv[1]).mkdir(parents=True, exist_ok=True)
        (Path(sys.argv[1]) / "walker_camera.json").write_text(json.dumps(cam, indent=1), encoding="utf-8")
