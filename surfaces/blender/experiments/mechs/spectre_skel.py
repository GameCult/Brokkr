"""SPECTRE (concept sheet 31, images/31.webp) as numbers: where its masses, joints and long lines stand in the world,
where the sheet's three views draw them, the poses its legs and guns take in each view, and the cameras that follow.
Plain Python (numpy, brokkr_reference.core, splayleg); no Blender.

The sheet: a hero view (the mech from in front and to its own left, a low eye), a rear view (guns hanging: another
pose), a right side view, five insets.

Two places where the sheet disagrees with itself, and the reading built (second pass):

  the rack's side   The hero draws the missile rack and the drum gun on the mech's own LEFT and the long
                    electromagnetic gun on its RIGHT. The side view, captioned RIGHT SIDE VIEW, also shows the long
                    boxy gun on the right. The rear view and the insets' captions (RIGHT SHOULDER the rack, LEFT ARM
                    WEAPON the gun) say the opposite. Built: the hero's. Two of the three views agree with it; every
                    camera mark, flow line and trace this build is fitted to was taken off the hero; and following
                    the captions would mirror the one view the build is judged in. Given up: the rear view's render
                    shows the rack on the other shoulder than the sheet's rear view, and the captions read crossed.
  the height        The text says 4.8 m. The hero stands soldiers at the feet, at the feet's depth, a fifth of the
                    figure's height (1.8 m against about 8.2 m), and the side view parks a truck behind it that the
                    hull overtops by half. Built: 8.2 m. Two independent cues in two views agree; the cockpit
                    ('1, encapsulated') has 1.0 m of hull depth for a pilot at 8.2 m and 0.6 m at 4.8; the captioned
                    130 mm gun still holds (the hero's muzzle sleeve is 0.31 m across at 8.2 m: a 130 mm bore in a
                    90 mm wall); and the kit's pins, the feet and the weapons library's class M are sized for a mech of
                    8 to 10 m beside SERAPH's 9.8. Given up: the text's 4.8 m, 6.1 m and 2.9 m; they keep their
                    proportions to each other within a tenth (the build is 8.2 tall and 5.9 wide over the pods).

  world    x to the mech's right, y forward, z up, metres; the ground is z = 0; the hip axis is over y = 0
  LAYOUT   the layout, read off the side view (heights, fore and aft) and the rear view (widths)
  HULL     the hull's stations, tail to beak (hull frame: the side view's; spectre.py pitches it about the waist)
  DIMS     the leg's links (splayleg.chain); POSES {view: {side: (pitch, abduct, knee, hock)}}, GUNS {view: {side: pitch}}
  legs(view) / points(view)   the joints and the marked points in the world, in a view's pose
  MARKS    where each view draws them, the sheet's pixels
  cameras()  brokkr_reference.core.solve per view
  FLOW     the concept's long lines traced on the hero view; "brow" is the character line
  TRACES   the plate edges traced for brokkr_reference.fit_shell (spectre_fit.py), by plate and run
  python spectre_skel.py <out dir>   prints the cameras, writes spectre_cameras.json
"""
import json
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SURFACE = Path(os.environ["BROKKR_SURFACE"]) if os.environ.get("BROKKR_SURFACE") else HERE.parents[1]
sys.path.insert(0, str(HERE))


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

HEIGHT = 8.2
# The hull, hull frame, tail to beak: y; the ridge's z (on x = 0); the roof slab's edge (half width, z), which from
# station 3 forward is the brow over the visor; the chine (half width, z), the cheek's lower edge; the belly (half
# width, z). The profile is the side view's, read at the hull's own pitch (PITCH): the roof is a SLAB, 1.3 m wide
# and crowned 0.15 m (the side elevation shows 0.2 m of its edge, not a pitched roof's wall), from the tail's top
# down to a point over the visor; under its edge the cheek stands steep (the hero's large lit facet) to the chine.
HULL = [dict(y=-1.9, ridge=7.95, brow=(0.62, 7.8), chine=(1.25, 6.9), belly=(0.9, 6.05)),
        dict(y=-0.8, ridge=7.8, brow=(0.64, 7.65), chine=(1.3, 6.8), belly=(1.0, 5.95)),
        dict(y=1.2, ridge=7.56, brow=(0.66, 7.4), chine=(1.2, 6.5), belly=(0.9, 6.1)),
        dict(y=2.1, ridge=7.08, brow=(0.62, 6.93), chine=(1.02, 6.2), belly=(0.75, 5.9)),
        dict(y=2.67, ridge=6.77, brow=(0.5, 6.63), chine=(0.85, 6.0), belly=(0.6, 5.78)),
        dict(y=3.1, ridge=6.5, brow=(0.22, 6.4), chine=(0.42, 5.95), belly=(0.3, 5.76))]
BEAK = dict(tip=(3.32, 6.32), jaw=(3.38, 5.95), chin=(3.25, 5.76))    # (y, z) on x = 0: the roof's tip, the cheeks' meeting point, the chin under it
VISOR = dict(y0=2.2, drop=0.28)   # the aperture: from y0 to the beak the cheek's upper lip stands `drop` under the brow
# Behind the aperture the gap goes on as a wall band under the roof's edge (the hero's row of vents and ports), taller
# toward the tail: (y, how far the cheek's upper edge, the shoulder line, stands under the roof's edge)
WALL = [(-1.9, 0.5), (-0.8, 0.55), (1.2, 0.6), (2.17, 0.3)]

LAYOUT = dict(
    height=HEIGHT,
    hip=(1.25, 0.0, 4.6),                              # the right hip's pitch pin
    # the right leg's joints as the side view draws them (heights, fore and aft) and the rear view (spans): what POSES["side"] was fitted to
    knee=(1.5, 1.34, 3.1), hock=(1.6, 0.0, 2.36), ankle=(1.85, 0.83, 0.74),
    waist=(0.0, 0.0, 5.3),                             # the waist's pitch pin (PITCH: the hull's nose-down pitch about it, by view)
    # the pods, hull frame, sized to the REAR view (1.6 m wide, hooded down over the shoulder) and the side view (3 m long): x the
    # centre, y the rear end, the body's front and the prow's tip, the top and the mid height at the rear, the drop of the top to the front
    pod=dict(x=2.13, half=0.8, y0=-0.85, y1=0.95, tip=1.4, top=7.72, fall=0.2),
    shoulder=(2.3, 0.8, 5.48))

# the leg: splayleg.chain's links. The thigh is 0.3 m of hip cross and 1.73 m of link; the ankle's pitch pin stands 0.74 m up.
DIMS = dict(hip_drop=0.3, thigh=1.73, shin=1.534, cannon=1.837, ankle_drop=0.2, foot_drop=0.54)
# poses, by view: (hip pitch, abduction, knee, hock) a leg, degrees (splayleg). The right leg is the side view's, fitted to
# LAYOUT's joints (within 0.09 m); the rear view stands both legs so. The hero's left leg was fitted through the hero
# camera to its three marks with the sole on the ground (work/fitpose2.py, camera and pose in turn until they hold): the
# same links, spread 8 degrees wider and its cannon swung 20 degrees back, each joint marked on the end of its pin the
# hero sees (SEEN). The painting still draws that leg longer than its links: its marks miss by 9 to 20 px (0.25 m),
# which no pose of equal legs closes; the camera is solved with them in, under its robust loss.
_R = (41.71, 10.79, -102.01, -14.15)
POSES = {"hero": {"R": _R, "L": (47.94, 18.71, -105.89, -34.22)}, "side": {"R": _R, "L": _R}, "rear": {"R": _R, "L": _R}}
# the guns' pitch below level, degrees: the hero's and the side view's aim; the rear view hangs them
GUNS = {"hero": {"R": 23.0, "L": 21.5}, "side": {"R": 24.0, "L": 24.0}, "rear": {"R": 74.0, "L": 74.0}}
PITCH = {"hero": 3.0, "side": 0.0, "rear": 0.0}   # the hull's nose-down pitch about the waist, degrees beyond the side view's. Scanned against the hero's traced roof edge and chine (work/pitchscan.py): 0 to 4 fit, 8 (the first pass's) does not
GUN_REACH = {"R": 5.04, "L": 3.4}      # pin to muzzle of the guns as built (spectre.py prints them): the muzzles are marks too

# _l is the mech's own left. Hero: its left is the image's right.
MARKS = {
    "hero": {"nose": [312, 182], "brow": [327, 141], "shoulder_l": [662, 205], "shoulder_r": [305, 232], "pod_l": [605, 92],
             "knee_r": [330, 427], "hock_r": [394, 471], "ankle_r": [327, 609], "knee_l": [620, 405], "hock_l": [647, 450], "ankle_l": [647, 640],
             "muzzle_r": [38, 405], "muzzle_l": [485, 332]},
    "rear": {"hip_l": [843, 167], "hip_r": [940, 167], "knee_l": [838, 213], "knee_r": [943, 213], "ankle_l": [828, 300], "ankle_r": [952, 300],
             "tail": [892, 27], "podside_l": [787, 83], "podside_r": [998, 83]},
    "side": {"hip_r": [840, 503], "knee_r": [888, 560], "hock_r": [840, 586], "ankle_r": [870, 645], "nose": [960, 454], "tail": [770, 383], "shoulder_r": [870, 466], "podtip_r": [887, 412]},
}

# The hero's lens is held. Solved free it comes to 82 mm with an equal-error band of 55 to 203 mm: the marks do not
# decide it, and the first pass's 85 mm stands inside the band.
HERO_LENS = 85.0
ELEVATION_LENS = 300.0   # the side view is an elevation: its marks lie nearly in one plane and leave the lens to chance, so it is held long. Held so, the rear view's camera went under the ground; it is left free

# the concept's long lines, traced on the hero view. "brow" is the character line: the roof slab's near edge, falling
# from behind the pods to the visor's rear end and along the aperture's top to the beak's tip; "far_edge" is the same
# edge of the slab's other side, the hull's top outline; "shoulder" the cheek's upper edge behind the visor, under the
# wall band; "chine" the cheek's lower edge to the jaw; the two gun lines run the same way beside them.
FLOW = {"brow": [[487, 47], [443, 92], [427, 126], [400, 128], [360, 135], [325, 142]],
        "far_edge": [[482, 45], [423, 68], [376, 86], [357, 98], [325, 142]],
        "shoulder": [[517, 87], [480, 98], [417, 130]],
        "chine": [[472, 169], [438, 180], [390, 170], [312, 182]],
        "gun_r": [[250, 240], [180, 285], [110, 330], [45, 390]],
        "gun_l": [[640, 215], [590, 250], [540, 280], [490, 320]]}
CHARACTER = [290, 0, 620, 215]

# Plate edges traced on the sheet for brokkr_reference.fit_shell (spectre_fit.py): by plate, each {run (a named vertex
# run of spectre_cages.RUNS), view, side (1: the half the cage is written for, the mech's right; -1 its mirror), line
# (the sheet's pixels, from the run's first vertex to its last)}. A hull run traced on the mech's left in the hero and
# on its right in the side view is a mirrored pair seen twice: that is where its depth comes from. `mirrored`: a rear-view
# line traced on the image's left pod and written here already mirrored about the mech's middle (u = 892): the right
# pod's own rear is behind the rack's box.
TRACES = {
    "roof": [dict(run="brow", view="hero", side=-1, line=[[487, 47], [443, 92], [427, 126], [400, 128], [360, 135], [325, 142]]),
             dict(run="brow", view="side", side=1, line=[[883, 404], [900.7, 413.6], [919, 423.6], [938.6, 436.4], [958.6, 443]]),
             dict(run="ridge", view="side", side=1, line=[[883, 400], [898, 408], [930, 426], [958, 441]])],
    "cheek": [dict(run="chine", view="hero", side=-1, line=[[472, 169], [438, 180], [390, 170], [312, 182]]),
              dict(run="chine", view="side", side=1, line=[[919, 447], [945, 456.5], [961, 459]])],
    "pod_prow": [dict(run="top", view="side", side=1, line=[[813, 393], [845, 395], [870, 397]]),
                 dict(run="prow", view="side", side=1, line=[[870, 397], [887, 410]]),
                 dict(run="rear_top", view="rear", side=1, line=[[984, 50], [1000.5, 78]], mirrored=True),
                 dict(run="rear_wall", view="rear", side=1, line=[[1000.5, 78], [1000.5, 103]], mirrored=True),
                 dict(run="rear_hood", view="rear", side=1, line=[[1000.5, 103], [990, 122]], mirrored=True)],
    "thigh": [dict(run="corner", view="hero", side=1, line=[[392, 250], [355, 262], [302, 302], [267, 357], [257, 397]]),
              dict(run="corner", view="side", side=1, line=[[834, 480], [867, 496], [893, 527], [913, 540], [916, 556]]),
              dict(run="front", view="hero", side=1, line=[[340, 400], [372, 322], [392, 267], [398, 255], [392, 250]]),
              dict(run="rear", view="side", side=1, line=[[834, 480], [824, 483], [820, 494], [830, 524], [858, 552], [888, 570]])],
}


def rot_x(p, deg, pivot):
    a = math.radians(deg)
    y, z = p[1] - pivot[1], p[2] - pivot[2]
    return [p[0], pivot[1] + y * math.cos(a) - z * math.sin(a), pivot[2] + y * math.sin(a) + z * math.cos(a)]


def hull_point(p, view="hero", L=LAYOUT):
    """A point of the hull's frame (the side view's) in the world at a view's pose: pitched nose-down about the waist."""
    return rot_x(p, -PITCH[view], L["waist"])


def legs(view="hero", L=LAYOUT):
    """{side: splayleg.chain} at a view's pose: the pins' places in the world."""
    import splayleg
    return {side: splayleg.chain((sx * L["hip"][0], L["hip"][1], L["hip"][2]), DIMS, POSES[view][side], sx) for side, sx in (("L", -1.0), ("R", 1.0))}


def gun(side, view="hero", L=LAYOUT):
    """(pin in the hull's frame, unit bore direction in the world) of a side's gun at a view's pose."""
    sx = -1 if side == "L" else 1
    p = math.radians(GUNS[view][side])
    s = L["shoulder"]
    return [sx * s[0], s[1], s[2]], [0.0, math.cos(p), -math.sin(p)]


def pod_points(L=LAYOUT):
    """The pods' marked points, hull frame, right side: the front face's middle (the prow's tip; on the left the
    rack's mouth), the outer wall's middle at the rear."""
    pod = L["pod"]
    return {"pod": [pod["x"], pod["tip"] - 0.2, pod["top"] - pod["fall"] - 0.6], "podtip": [pod["x"] + 0.1, pod["tip"], pod["top"] - pod["fall"] - 0.5],
            "podside": [pod["x"] + pod["half"], pod["y0"], pod["top"] - 0.8]}


SEEN = {"hero": -0.42, "side": 0.42, "rear": 0.0}   # where along its pin a view marks a leg joint: the hero sees both legs from the mech's left, so it marks the pins' left ends (the far leg's inboard discs), the side view the right leg's outboard ends


def seen(chain, side, view):
    """A leg's joints as a view marks them: the knee, hock and ankle on the end of the pin the view sees."""
    import splayleg
    pts = splayleg.to_points(chain, side)
    for k in ("knee", "hock", "ankle"):
        pts[f"{k}_{side.lower()}"] = [float(chain[k][i] + SEEN[view] * chain["pin"][i]) for i in range(3)]
    return pts


def points(view="hero", L=LAYOUT):
    import splayleg
    out = {"nose": hull_point([0, BEAK["jaw"][0], BEAK["jaw"][1]], view, L), "brow": hull_point([0, BEAK["tip"][0], BEAK["tip"][1]], view, L),
           "tail": hull_point([0, HULL[0]["y"], HULL[0]["ridge"] + 0.05], view, L)}
    for side, chain in legs(view, L).items():
        out.update(seen(chain, side, view))
    s = L["shoulder"]
    for side, sx in (("l", -1), ("r", 1)):
        out[f"shoulder_{side}"] = hull_point([sx * s[0] + 0.7 * SEEN[view], s[1], s[2]], view, L)
        for name, p in pod_points(L).items():
            out[f"{name}_{side}"] = hull_point([sx * p[0], p[1], p[2]], view, L)
        pin, bore = gun(side.upper(), view, L)
        pin = hull_point(pin, view, L)
        out[f"muzzle_{side}"] = [pin[i] + bore[i] * GUN_REACH[side.upper()] for i in range(3)]
    return out


def cameras(L=LAYOUT):
    core = _core()
    out = {}
    for tag, marks in MARKS.items():
        world = points(tag, L)
        marks = {k: v for k, v in marks.items() if not k.startswith("muzzle")}   # the guns' aim is pose, fitted to the muzzles' marks after the camera (work/gunfit.py), not a thing the camera is solved from
        cam = core.solve(world, marks, BOXES[tag], model="upright" if tag == "hero" else "square", lens={"hero": HERO_LENS, "side": ELEVATION_LENS}.get(tag))
        if tag == "hero":
            free = core.solve(world, marks, BOXES[tag], model="upright")
            cam["muzzles"] = {k: [float(a - b) for a, b in zip(core.project(cam, [world[k]])[0], MARKS[tag][k])] for k in ("muzzle_r", "muzzle_l")}
            cam["free_lens"] = {"lens": free["lens"], "band": free["lens_band"], "rms": free["rms"]}
        cam["height_px"] = FIGURE[tag][0] - FIGURE[tag][1]
        out[tag] = cam
    return out


def report(tag, cam):
    res = cam["residuals"]
    return (f"CAMERA {tag}: {len(cam['residuals'])} points; rms {cam['rms']:.1f} px ({100 * cam['rms'] / cam['height_px']:.2f}% of the figure's height), worst {cam['worst'][0]} {cam['worst'][1]:.1f} px; "
            f"lens {cam['lens']:.0f} mm, azimuth {cam['azimuth']:.1f}, elevation {cam['elevation']:.1f}, {cam['distance']:.1f} m off, eye {cam['C'][2]:.2f} m up, model {cam['model']}\n    "
            + "  ".join(f"{k} {du:+.0f},{dv:+.0f}" for k, (du, dv) in res.items())
)


if __name__ == "__main__":
    cams = cameras()
    for tag, cam in cams.items():
        print(report(tag, cam))
    if len(sys.argv) > 1:
        Path(sys.argv[1]).mkdir(parents=True, exist_ok=True)
        (Path(sys.argv[1]) / "spectre_cameras.json").write_text(json.dumps(cams, indent=1), encoding="utf-8")


# components for the components sheet: the hero's crop, the inset that details it (None where the sheet has none) and
# the built objects (name prefixes) that answer it
COMPONENTS = {"cockpit": {"box": [280, 80, 480, 215], "inset": [8, 722, 208, 925], "objects": ["Hull.", "Visor."], "label": "COCKPIT / OPTICS: beak, brow, glazed aperture"},
              "em_gun": {"box": [20, 190, 330, 430], "inset": [213, 722, 408, 925], "objects": ["GunR", "HangerR"], "label": "LEFT ARM WEAPON (the hero's right): electromagnetic gun"},
              "rack": {"box": [530, 20, 730, 190], "inset": [415, 722, 610, 925], "objects": ["Rack", "PodL"], "label": "RIGHT SHOULDER (the hero's left): recessed rack in its pod"},
              "leg": {"box": [230, 250, 460, 560], "inset": [617, 722, 812, 925], "objects": ["LegR"], "label": "LEG ASSEMBLY: leaf, knee, hock, shank, rams"},
              "foot": {"box": [180, 560, 410, 700], "inset": [818, 722, 1016, 925], "objects": ["FootR", "LegR.Ankle", "LegR.Cannon"], "label": "FOOT DETAIL"},
              "drum_gun": {"box": [440, 190, 690, 370], "inset": None, "objects": ["GunL", "HangerL"], "label": "drum gun (hero view only)"}}
