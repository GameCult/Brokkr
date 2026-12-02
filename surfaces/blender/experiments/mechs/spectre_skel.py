"""SPECTRE (concept sheet 31, images/31.webp) as numbers: where its masses, joints and long lines stand in the world,
where the sheet's three views draw them, and the cameras that follow from the two. Plain Python (numpy and
brokkr_reference.core, Brokkr's camera solve); no Blender.

The sheet: a hero view (the mech from in front and to its own left, a low eye), a rear view (arms hanging: another
pose), a right side view, five insets. The hero draws the missile rack and the drum gun on the side the rear view
and the labels call the other one; this build follows the hero: rack and drum gun on the mech's LEFT (x < 0), the
electromagnetic gun on its RIGHT. The sheet's text says 4.8 m tall; the painting stands it about 8.2 m by the
soldiers at its feet, and the painting is what is built.

  world    x to the mech's right, y forward, z up, metres; the ground is z = 0; the hip axis is over y = 0
  LAYOUT   the layout, read off the side view (heights, fore and aft) and the rear view (widths)
  legs()   {side: {"hip", "knee", "hock", "ankle"}}: a three-link leg, thigh forward, a short link back, shank forward
  points() the marked points' places in the world
  MARKS    where each view draws them, the sheet's pixels
  cameras()  brokkr_reference.core.solve per view
  FLOW     the concept's long lines traced on the hero view; "brow" is the character line
  python spectre_skel.py <out dir>   prints the cameras, writes spectre_cameras.json
"""
import json
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SURFACE = Path(os.environ["BROKKR_SURFACE"]) if os.environ.get("BROKKR_SURFACE") else HERE.parents[1]


def _core():
    """brokkr_reference.core without its package (whose __init__ needs bpy): the arithmetic alone."""
    import importlib.util
    if "brokkr_reference_core" not in sys.modules:
        spec = importlib.util.spec_from_file_location("brokkr_reference_core", SURFACE / "brokkr_reference" / "core.py")
        sys.modules["brokkr_reference_core"] = module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return sys.modules["brokkr_reference_core"]

UNIT = 1024
BOXES = {"hero": [0, 0, 756, 706], "rear": [760, 0, 1024, 355], "side": [760, 358, 1024, 706]}
FIGURE = {"hero": (690, 15), "rear": (328, 25), "side": (671, 376)}      # (ground, top) rows of each view: the figure's height in pixels

LAYOUT = dict(
    height=8.2,
    # the leg, right side, in its own fore-and-aft plane: (x, y, z) of hip, knee, hock, ankle. The legs splay.
    hip=(1.25, 0.0, 4.6), knee=(1.5, 1.34, 3.1), hock=(1.6, 0.0, 2.36), ankle=(1.85, 0.83, 0.74),
    left=dict(hip=(-1.25, 0.0, 4.6), knee=(-2.03, 1.46, 3.43), hock=(-1.93, 0.36, 2.38), ankle=(-2.15, 1.16, 0.74)),   # the hero's left leg (legs())
    # the hull: stations tail to beak, each (y, belly z, belly half width, chine z, chine half width, spine-base z, base half
    # width, ridge z, ridge half width). The ridge (on x = 0) and the chine were lifted from the hero view's traced lines
    # through its camera; the tail and the belly are the side view's. Forward of the pods the hull is thin: under the deck's
    # edge the hero shows a plate's thickness and then machinery.
    sections=[(-1.9, 6.05, 0.9, 7.1, 1.3, 7.38, 0.34, 7.58, 0.12), (-0.8, 5.95, 1.1, 7.05, 1.5, 7.28, 0.34, 7.47, 0.12), (1.2, 6.6, 1.3, 6.95, 1.6, 6.93, 0.34, 7.26, 0.12),
              (2.1, 6.42, 1.15, 6.72, 1.42, 6.66, 0.34, 7.18, 0.1), (2.67, 6.28, 1.0, 6.56, 1.3, 6.6, 0.3, 6.97, 0.08), (3.38, 6.08, 0.5, 6.3, 0.75, 6.56, 0.07, 6.63, 0.03)],
    nose=(3.7, 6.24),                                  # (y, z) of the jaw's tip
    pitch=8.0,                                         # the hull's nose-down pitch about the waist, degrees, beyond the side view's
    waist=(0.0, 0.0, 5.3),
    pod=dict(x=2.27, y0=-0.05, y1=1.65, z=6.78, k=0.72),   # k: the pod against weapons_missile.spectre_pod_face at size M
    shoulder=(2.3, 0.8, 5.55),
    guns={"R": dict(pitch=27.0, toe=0.0), "L": dict(pitch=21.0, toe=0.0)})

# _l is the mech's own left. Hero: its left is the image's right.
MARKS = {
    "hero": {"nose": [312, 182], "brow": [327, 141], "shoulder_l": [662, 205], "shoulder_r": [305, 232], "pod_l": [605, 92], "pod_r": [245, 135],
             "knee_r": [330, 427], "hock_r": [394, 471], "ankle_r": [327, 609], "knee_l": [620, 405], "hock_l": [647, 450], "ankle_l": [647, 640],
             "muzzle_r": [38, 405], "muzzle_l": [485, 332]},
    "rear": {"hip_l": [843, 167], "hip_r": [940, 167], "knee_l": [838, 213], "knee_r": [943, 213], "ankle_l": [828, 300], "ankle_r": [952, 300],
             "tail": [892, 27], "podside_l": [787, 83], "podside_r": [998, 83], "podlow_l": [800, 120], "podlow_r": [985, 120]},
    "side": {"hip_r": [840, 503], "knee_r": [888, 560], "hock_r": [840, 586], "ankle_r": [870, 645], "nose": [960, 454], "tail": [770, 383], "shoulder_r": [870, 466], "podtip_r": [910, 436]},
}

GUN_REACH = {"R": 5.14, "L": 3.45}     # pin to muzzle of the library guns as built (spectre.py): the muzzles are marks too
# The hero's lens is held. Solved free it comes to 54 mm with an equal-error band of 48 to 88 mm: the marks do not
# decide it. At the short end the near pod and the near gun render half again as large as the painting draws them
# (the painting is flat: both pods the same size); the long end of the band draws them as the painting does.
HERO_LENS = 85.0
ELEVATION_LENS = 300.0   # the side view is an elevation: its marks lie nearly in one plane and leave the lens to chance (47 mm at 9 m, then 4000 mm), so it is held long. Held so, the rear view's camera went under the ground; it is left free

# marks the camera is not solved from: the painting draws the near (left) leg's shank a third longer than the far
# one's, more than its nearness explains at any camera the body agrees with, so its lower joints would turn the
# camera off the body. They are projected and reported.
LEFT_OUT = {"hero": ("hock_l", "ankle_l")}

# the concept's long lines, traced on the hero view. "brow" is the character line: the roof plate's edge from the tail,
# down the beak to its tip over the visor; "cheek" the cheek plate's lower edge under it, "jaw" the lip below the
# visor; the two gun lines run the same way beside them.
FLOW = {"brow": [[540, 50], [470, 90], [425, 127], [375, 137], [328, 142]],
        "ridge": [[530, 37], [445, 62], [395, 75], [352, 110], [327, 140]],
        "cheek": [[575, 80], [480, 132], [395, 172], [345, 168]],
        "jaw": [[312, 182], [345, 160], [395, 172]],
        "gun_r": [[250, 240], [180, 285], [110, 330], [45, 390]],
        "gun_l": [[640, 215], [590, 250], [540, 280], [490, 320]]}
CHARACTER = [290, 0, 620, 215]


def rot_x(p, deg, pivot):
    a = math.radians(deg)
    y, z = p[1] - pivot[1], p[2] - pivot[2]
    return [p[0], pivot[1] + y * math.cos(a) - z * math.sin(a), pivot[2] + y * math.sin(a) + z * math.cos(a)]


def hull_point(p, L=LAYOUT):
    """A point of the hull's frame (the side view's) in the world: pitched nose-down about the waist."""
    x, y, z = rot_x(p, -L["pitch"], L["waist"])
    a = math.radians(L.get("yaw", 0.0))          # turned on the waist, positive to the mech's left
    return [x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a), z]


def legs(L=LAYOUT):
    """The legs as posed. The right leg is the side view's. The hero's left leg (`left`) was lifted link by link
    through the hero camera, each joint on its mark's sight line at its link's length from the joint above, then
    set down with its ankle at the layout's height: the same fold as the right leg, splayed 0.5 m wider."""
    out = {}
    for side, sx in (("L", -1), ("R", 1)):
        pose = L["left"] if side == "L" and L.get("left") else L
        out[side] = {k: [sx * L[k][0], L[k][1], L[k][2]] if pose is L else list(pose[k]) for k in ("hip", "knee", "hock", "ankle")}
    return out


def gun(side, L=LAYOUT):
    """(pivot, unit bore direction) of a side's gun: pitched down, toed out."""
    sx = -1 if side == "L" else 1
    g = L["guns"][side]
    p, t = math.radians(g["pitch"]), math.radians(g["toe"])
    s = L["shoulder"]
    return [sx * s[0], s[1], s[2]], [sx * math.sin(t) * math.cos(p), math.cos(t) * math.cos(p), -math.sin(p)]


def points(L=LAYOUT):
    lg, pod, s = legs(L), L["pod"], L["shoulder"]
    tip = L["sections"][-1]
    out = {"nose": hull_point([0, L["nose"][0], L["nose"][1]], L), "brow": hull_point([0, tip[0], tip[5]], L),
           "tail": hull_point([0, L["sections"][0][0], L["sections"][0][7]], L)}
    for side, sx in (("l", -1), ("r", 1)):
        leg = lg[side.upper()]
        out.update({f"hip_{side}": leg["hip"], f"knee_{side}": leg["knee"], f"hock_{side}": leg["hock"], f"ankle_{side}": leg["ankle"],
                    f"shoulder_{side}": hull_point([sx * s[0], s[1], s[2]], L),
                    f"pod_{side}": hull_point([sx * pod["x"], pod["y1"], pod["z"]], L),
                    f"podtip_{side}": hull_point([sx * pod["x"], pod["y1"], pod["z"] - 0.2], L),
                    f"podside_{side}": hull_point([sx * (pod["x"] + 0.88 * pod["k"]), pod["y0"], pod["z"]], L),
                    f"podlow_{side}": hull_point([sx * (pod["x"] + 0.3), pod["y0"], pod["z"] - 0.98 * pod["k"]], L)})
    for side, reach in (("r", GUN_REACH["R"]), ("l", GUN_REACH["L"])):
        pin, bore = gun(side.upper(), L)
        pin = hull_point(pin, L)
        out[f"muzzle_{side}"] = [pin[i] + bore[i] * reach for i in range(3)]
    return out


def cameras(L=LAYOUT):
    core = _core()
    world, out = points(L), {}
    for tag, marks in MARKS.items():
        held = {k: v for k, v in marks.items() if k not in LEFT_OUT.get(tag, ())}
        cam = core.solve(world, held, BOXES[tag], model="upright" if tag == "hero" else "square", lens={"hero": HERO_LENS, "side": ELEVATION_LENS}.get(tag))
        if tag == "hero":
            free = core.solve(world, held, BOXES[tag], model="upright")
            cam["free_lens"] = {"lens": free["lens"], "band": free["lens_band"], "rms": free["rms"]}
        miss = core.project(cam, [world[k] for k in LEFT_OUT[tag]]) if tag in LEFT_OUT else []
        cam["not_solved_from"] = {k: [float(p[0] - marks[k][0]), float(p[1] - marks[k][1])] for k, p in zip(LEFT_OUT.get(tag, ()), miss)}
        cam["height_px"] = FIGURE[tag][0] - FIGURE[tag][1]
        out[tag] = cam
    return out


def report(tag, cam):
    res = cam["residuals"]
    return (f"CAMERA {tag}: {len(cam['residuals'])} points; rms {cam['rms']:.1f} px ({100 * cam['rms'] / cam['height_px']:.2f}% of the figure's height), worst {cam['worst'][0]} {cam['worst'][1]:.1f} px; "
            f"lens {cam['lens']:.0f} mm, azimuth {cam['azimuth']:.1f}, elevation {cam['elevation']:.1f}, {cam['distance']:.1f} m off, eye {cam['C'][2]:.2f} m up, model {cam['model']}\n    "
            + "  ".join(f"{k} {du:+.0f},{dv:+.0f}" for k, (du, dv) in res.items())
            + ("\n    not solved from: " +"  ".join(f"{k} {du:+.0f},{dv:+.0f}" for k, (du, dv) in cam["not_solved_from"].items()) if cam.get("not_solved_from") else ""))


if __name__ == "__main__":
    cams = cameras()
    for tag, cam in cams.items():
        print(report(tag, cam))
    if len(sys.argv) > 1:
        Path(sys.argv[1]).mkdir(parents=True, exist_ok=True)
        (Path(sys.argv[1]) / "spectre_cameras.json").write_text(json.dumps(cams, indent=1), encoding="utf-8")


# components for the components sheet: the hero's crop, the inset that details it (None where the sheet has none) and
# the built objects (name prefixes) that answer it
COMPONENTS = {"cockpit": {"box": [280, 80, 480, 215], "inset": [8, 722, 208, 925], "objects": ["Hull.", "Visor."], "label": "COCKPIT / OPTICS: beak, brow, visor slot"},
              "em_gun": {"box": [20, 190, 330, 430], "inset": [213, 722, 408, 925], "objects": ["GunR", "ShoulderR"], "label": "LEFT ARM WEAPON (the hero's right): electromagnetic gun"},
              "rack": {"box": [530, 20, 730, 190], "inset": [415, 722, 610, 925], "objects": ["Rack", "PodL"], "label": "RIGHT SHOULDER (the hero's left): recessed rack in its pod"},
              "leg": {"box": [230, 250, 460, 560], "inset": [617, 722, 812, 925], "objects": ["ThighR", "KneeR", "HockLinkR", "HockR", "HockShieldR", "ShankR", "HipR", "AnkleR"], "label": "LEG ASSEMBLY: thigh, knee, hock, shank, rams"},
              "foot": {"box": [180, 560, 410, 700], "inset": [818, 722, 1016, 925], "objects": ["FootR", "AnkleR"], "label": "FOOT DETAIL"},
              "drum_gun": {"box": [440, 190, 690, 370], "inset": None, "objects": ["GunL", "ShoulderL"], "label": "drum gun (hero view only)"}}
