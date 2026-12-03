"""SPECTRE (concept sheet 31, images/31.webp) as numbers: where its masses, joints and long lines stand in the world,
where the sheet's three views draw them, the poses its legs and guns take in each view, and the cameras that follow.
Plain Python (numpy, brokkr_reference.core, splayleg); no Blender.

The sheet: a hero view (the mech from in front and to its own left, a low eye), a rear view (guns hanging: another
pose), a right side view, five insets.

Two places where the sheet disagrees with itself, and the reading built (second pass; the rack's side looked at again
in the third, below):

  the rack's side   The hero draws the missile rack and the drum gun on the mech's own LEFT and the long
                    electromagnetic gun on its RIGHT. The side view, captioned RIGHT SIDE VIEW, also shows the long
                    boxy gun on the right. The rear view and the insets' captions (RIGHT SHOULDER the rack, LEFT ARM
                    WEAPON the gun) say the opposite. Built: the hero's. Two of the three views agree with it; every
                    camera mark, flow line and trace this build is fitted to was taken off the hero; and following
                    the captions would mirror the one view the build is judged in. Given up: the rear view's render
                    shows the rack on the other shoulder than the sheet's rear view, and the captions read crossed.
                    Third pass, asked to reconcile the rear view: the evidence was counted again and stands. For the
                    hero's side: the hero (rack and drum gun on the mech's left, long gun on its right) and the side
                    view, which is captioned RIGHT and is drawn from the right (the nose points to the picture's right)
                    and shows the long boxy gun and a pod with no rack. For the other: the rear view and two inset
                    captions. No one build shows the rack on both: the hero's side is kept, and what the rear view
                    adds is built on that side: the rack's back end standing above its pod's roof with blast ports
                    (spectre_parts.rack_tail). The sheets compare the rear render with the sheet's rear view MIRRORED
                    as well as drawn, so pod meets pod and rack meets rack. Given up: a reader who holds the rear view
                    as drawn sees the rack on the wrong shoulder. Admitted as a question for the desk.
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
  HULLPTS  the hull's corners, lifted off the hero through its camera (third pass); AFT the stations behind the beak
  lift(pixel, view, x=|y=|z=) / hull_check()   a pixel carried onto a plane of the hull's frame; the lifted points' misses
  DIMS     the leg's links (splayleg.chain); POSES {view: {side: (pitch, abduct, knee, hock)}}, GUNS {view: {side: pitch}}
  legs(view) / points(view)   the joints and the marked points in the world, in a view's pose
  MARKS    where each view draws them, the sheet's pixels
  cameras()  brokkr_reference.core.solve per view
  FLOW     the concept's long lines traced on the hero view; "brow" is the character line
  TRACES   the soft plates' edges traced for brokkr_reference.fit_shell (spectre_fit.py), by plate and run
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
# The hull, third pass. Its beak is HARD-FACETED (the hero draws flat lit facets with sharp edges), so its corners are
# not fitted cage points but points LIFTED off the hero, each a pixel of the sheet carried along the hero camera's
# sight line onto a plane of the hull's frame (lift()): the ridge's on x = 0, the others on the plane named. The hero
# camera stands 4 degrees up, so a pixel fixes a point's height within centimetres whatever its depth; the depth of
# the points off the middle comes from the side view's slopes (the brow lip) and from the cheek's plane (below).
# HULLPTS: name -> (hull-frame point on the mech's RIGHT, the hero pixel that draws its LEFT mirror or None).
#   ridge   T the brow's tip, R1 its knee: the pass-2 "far edge" trace lifted on x = 0 agrees with the side view's
#           ridge within 0.03 m at the tip and 0.15 m at the knee, so that trace IS the ridge forward of R2. Behind R2
#           it falls 0.2 to 0.35 m under the side view's ridge and under the hero's own roof edge: there it is not the
#           ridge (R2, R3 stand between the two views' readings).
#   brow    T to A is the lip over the visor, straight, swept 45 degrees in plan (A's depth: the side view's lip
#           slope); A to B to C the roof's edge going aft.
#   visor   F the sill's front end on the stem, S its rear end: the slit is 0.27 m high at the stem and closes to
#           0.14 m at A.
#   jaw     J the jaw's point, 0.3 m ahead of the brow's tip (the hero's underbite; the side view draws 0.05 m).
#   cheek   one PLANE, x = 4.5165 - 0.45 y - 0.4 z on the right: through A and U (U's depth from the side view's
#           shoulder line), leaning out toward the chine by 0.4 a metre of height, since the hero lights it as
#           brightly as the roof (it faces up) and the hull is widest on its chine. A, U, V are on its upper edge
#           (the shoulder line), N, P, Q on its lower (the chine), each the hero's pixel met with that plane.
HULLPTS = {
    "T": ((0.0, 3.33, 6.34), (325, 142)), "R1": ((0.0, 2.82, 6.735), (350, 103)), "R2": ((0.0, 1.76, 7.05), (400, 83.6)), "R3": ((0.0, 1.0, 7.5), None),
    "R4": ((0.0, -0.8, 7.8), None), "R5": ((0.0, -1.9, 7.95), None),
    "A": ((0.77, 2.57, 6.475), (427, 126)), "B": ((0.6, 1.9, 6.83), (443, 92)), "C": ((0.69, 1.0, 7.34), (487, 47)), "D": ((0.64, -0.8, 7.65), None), "E": ((0.62, -1.9, 7.8), None),
    "F": ((0.0, 3.32, 6.1), (326, 165)), "S": ((0.6, 2.6, 6.336), (411, 140)), "J": ((0.0, 3.62, 5.95), (308, 181.4)), "K": ((0.0, 3.42, 5.76), (318, 196)),
    "U": ((0.999, 1.804, 6.765), (480, 98)), "V": ((1.183, 1.288, 6.885), (517, 87)),
    "N": ((0.669, 3.2, 6.02), (389, 171)), "P": ((0.944, 2.68, 5.915), (438, 181)), "Q": ((1.105, 2.23, 6.02), (472, 169)), "Q2": ((1.4, 1.5, 6.1), None),
}
H = {k: v[0] for k, v in HULLPTS.items()}
# aft of the beak the pods and the guns stand over the hull's sides: stations (y, deck's outer edge, chine, belly), each (half width, z)
AFT = [(1.0, (1.286, 6.952), (1.3, 6.3), (0.95, 5.95)), (-0.8, (1.3, 7.1), (1.3, 6.8), (1.0, 5.95)), (-1.9, (1.25, 7.25), (1.25, 6.9), (0.9, 6.05))]
HULL = [dict(y=H[r][1], ridge=H[r][2]) for r in ("R5", "R4", "R3", "R2", "R1", "T")]   # tail to beak: what the tail, the hump and the core read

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
GUNS = {"hero": {"R": 23.9, "L": 17.6}, "side": {"R": 24.0, "L": 24.0}, "rear": {"R": 74.0, "L": 74.0}}   # hero: each muzzle's mark lifted onto its pin's plane (x = -+2.3)
PITCH = {"hero": 3.0, "side": 0.0, "rear": 0.0}   # the hull's nose-down pitch about the waist, degrees beyond the side view's. Scanned against the hero's traced roof edge and chine (work/pitchscan.py): 0 to 4 fit, 8 (the first pass's) does not
# the sheet's paint is a lighter, drier drab than the mcr3 preset, and its feet are not mud-black: the preset's armour with these
PAINT = dict(base_color=(0.074, 0.07, 0.054), mud=0.45, mud_top=0.7, grime=0.8, wet_top=1.2)
GUN_REACH = {"R": 4.76, "L": 3.66}      # pin to muzzle of the guns as built (spectre.py prints them): the muzzles are marks too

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

# the concept's long lines, traced on the hero view. "brow" is the character line: the roof's near edge, falling from
# behind the pods to the visor's rear end and along the slit's top to the beak's tip; "ridge" is the roof's middle
# crease from its knee down to that tip (pass 2 traced it as a "far edge" and built nothing on it); "shoulder" the
# cheek's upper edge; "chine" its lower edge and the jaw's, to the jaw's point; the gun lines run beside them.
FLOW = {"brow": [[487, 47], [443, 92], [427, 126], [400, 128], [360, 135], [325, 142]],
        "ridge": [[400, 83.6], [376, 92], [350, 103], [337, 118], [325, 142]],
        "shoulder": [[517, 87], [480, 98], [427, 126]],
        "chine": [[472, 169], [438, 181], [389, 171], [308, 181.4]],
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


# The hull's three camera marks stay where the second pass solved the cameras from (its beak's tip, jaw and tail): the
# cameras are kept, and the third pass's hull is lifted through them.
CAMERA_HULL = {"nose": [0, 3.38, 5.95], "brow": [0, 3.32, 6.32], "tail": [0, -1.9, 8.0]}


def rot_x(p, deg, pivot):
    a = math.radians(deg)
    y, z = p[1] - pivot[1], p[2] - pivot[2]
    return [p[0], pivot[1] + y * math.cos(a) - z * math.sin(a), pivot[2] + y * math.sin(a) + z * math.cos(a)]


def hull_point(p, view="hero", L=LAYOUT):
    """A point of the hull's frame (the side view's) in the world at a view's pose: pitched nose-down about the waist."""
    return rot_x(p, -PITCH[view], L["waist"])


def lift(pixel, view="hero", x=None, y=None, z=None, cams=None):
    """The hull-frame point a view draws at `pixel`, on the plane x=, y= or z= of the hull's frame."""
    core = _core()
    k, at = next((i, v) for i, v in enumerate((x, y, z)) if v is not None)
    pp, n = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
    pp[k], n[k] = at, 1.0
    o = hull_point([0.0, 0.0, 0.0], view)
    wn = [a - b for a, b in zip(hull_point(n, view), o)]
    w = core.lift((cams or cameras())[view], pixel, hull_point(pp, view), wn)
    return rot_x([float(v) for v in w], PITCH[view], LAYOUT["waist"])


def hull_check(cams=None):
    """Each lifted hull point's miss in the hero, pixels: {name: (du, dv)}."""
    core, cams = _core(), cams or cameras()
    out = {}
    for name, (p, pixel) in HULLPTS.items():
        if pixel:
            u, v = core.project(cams["hero"], [hull_point([-p[0], p[1], p[2]], "hero")])[0]
            out[name] = (float(u - pixel[0]), float(v - pixel[1]))
    return out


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
    out = {"nose": hull_point(CAMERA_HULL["nose"], view, L), "brow": hull_point(CAMERA_HULL["brow"], view, L), "tail": hull_point(CAMERA_HULL["tail"], view, L)}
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
    print("HULL POINTS in the hero, px off their pixels:", "  ".join(f"{k} {du:+.1f},{dv:+.1f}" for k, (du, dv) in hull_check(cams).items()))


# components for the components sheet: the hero's crop, the inset that details it (None where the sheet has none) and
# the built objects (name prefixes) that answer it
COMPONENTS = {"cockpit": {"box": [280, 80, 480, 215], "inset": [8, 722, 208, 925], "objects": ["Hull.", "Visor."], "label": "COCKPIT / OPTICS: beak, brow, glazed aperture"},
              "em_gun": {"box": [20, 190, 330, 430], "inset": [213, 722, 408, 925], "objects": ["GunR", "HangerR"], "label": "LEFT ARM WEAPON (the hero's right): electromagnetic gun"},
              "rack": {"box": [530, 20, 730, 190], "inset": [415, 722, 610, 925], "objects": ["Rack", "PodL"], "label": "RIGHT SHOULDER (the hero's left): recessed rack in its pod"},
              "leg": {"box": [230, 250, 460, 560], "inset": [617, 722, 812, 925], "objects": ["LegR"], "label": "LEG ASSEMBLY: leaf, knee, hock, shank, rams"},
              "foot": {"box": [180, 560, 410, 700], "inset": [818, 722, 1016, 925], "objects": ["FootR", "LegR.Ankle", "LegR.Cannon"], "label": "FOOT DETAIL"},
              "drum_gun": {"box": [440, 190, 690, 370], "inset": None, "objects": ["GunL", "HangerL"], "label": "drum gun (hero view only)"}}
