"""RAPTOR as numbers: the side view's scale, the traced profile, the hull's wedge under it (sections; hard
plates in the wedge's own coordinates),
the digitigrade skeleton and its poses (digitigrade.py). Plain Python and numpy; no Blender.

World: x to the mech's right, y forward, z up, metres at the sheet's 6.8 m, origin on the ground under the hips.
The hull keeps its own coordinates (yh, z): the sheet's side view, yh = 0 on the trace's hip column; OFF stands it
in the world, SHIFT back.

Fourth pass (sheet 38 the turnaround, image 43 the second hero):
  hull     a slim faceted WEDGE of hard plates over a dark core (section, surf, hull_plates): a deck, a flank that
           leans in to it, an upright jaw band down to the chine and a lip tucked under it. The armour ends at the
           lip; below it the hull is an open keel with its machinery. The third pass built one soft mass down to the
           belly's traced line and it read as a pod with a deep round belly: that trace is the bottom of the lasers
           and the machinery, not of the armour.
  hips     the hip is where the far leg's thigh runs up to under the chine (sheet (338, 716), 4.67 m), and the legs'
           planes stand 2.8 m apart (FRONT view), outside the hull's 2.14 m: the thigh's housing stands under the
           chine's overhang, clear of the tucked underside. Nothing spreads the hips.
  legs     LINKS: the far leg, the one the side view draws whole, is (2.0, 1.51, 1.81) m; the near one (1.54, 1.66,
           1.72). (1.9, 1.6, 1.76) here: thigh to shin to cannon 1.19 : 1 : 1.10, 5.26 m of links under a 4.67 m hip.
  balance  BACK: metres the hull stands back over the hips against the sheet's side view (image 43); the standing
           pose puts the ankles STAND_Y ahead of the hips, under the centre of mass (balance.py).
"""
import json
import math
from pathlib import Path

import numpy as np

import digitigrade as DG
import sidehull as SH

HERE = Path(__file__).resolve().parent
BOOK = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["raptor"]
SHEET = SH.Side(BOOK["side"])          # the hull's own coordinates (yh, z)
K = SHEET.k
SK = BOOK["skeleton"]
HIP_PX = SK["side"]["hip"]
BACK = 0.9
SHIFT = (BOOK["side"]["hip_u"] - HIP_PX[0]) / K + BACK       # the hull station that stands over the hips: world y = yh - SHIFT
SIDE = SH.Side({**BOOK["side"], "hip_u": BOOK["side"]["hip_u"] - K * SHIFT})      # the world's side view: the hull on the sheet's pixels
LEGS = SH.Side({**BOOK["side"], "hip_u": HIP_PX[0]})                               # the sheet's legs about the sheet's hips
OFF = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, -SHIFT], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]
CURVE = SH.Curve(SHEET, BOOK["side"]["curve"])


def _table(px):
    p = SHEET.world(px)
    p = p[np.argsort(p[:, 0])]
    return p[:, 0], p[:, 1]


_TOP, _BOT, _CHINE = _table(BOOK["side"]["curve"]), _table(BOOK["side"]["belly"]), _table(BOOK["side"]["chine"])
top = lambda yh: float(np.interp(yh, *_TOP))              # noqa: E731  the traced dorsal line
bot = lambda yh: float(np.interp(yh, *_BOT))              # noqa: E731  the belly, marked by hand where it shows
chine = lambda yh: float(np.interp(yh, *_CHINE))          # noqa: E731  the chine, marked by hand on the side view
NOSE = tuple(float(v) for v in SHEET.world(BOOK["side"]["curve"][0]))
TAIL = tuple(float(v) for v in SHEET.world(BOOK["side"]["curve"][-1]))

# --- the hull: a slim faceted wedge of hard plates over a dark core ------------------------------------------------------
# A section, nose to tail: (station yh, half-widths of the deck edge, the belt, the chine, the lip). FRONT view: deck
# 1.2 m, chine 2.14 m at v 705. The armour ends at the lip, 0.16 m under the chine: nothing is plated below it. Under
# the lip the hull is the open keel and its machinery (raptor_body.underbody), down to the belly's traced line.
STATIONS = [(5.45, 0.14, 0.27, 0.25, 0.14), (5.0, 0.24, 0.50, 0.49, 0.30), (4.4, 0.38, 0.77, 0.76, 0.48), (3.6, 0.52, 0.99, 0.98, 0.62), (2.8, 0.60, 1.08, 1.07, 0.66), (2.0, 0.62, 1.08, 1.07, 0.66),
            (1.2, 0.60, 1.03, 1.02, 0.62), (0.5, 0.54, 0.91, 0.90, 0.56), (-0.1, 0.42, 0.62, 0.60, 0.42), (-0.7, 0.36, 0.50, 0.48, 0.34), (-1.5, 0.32, 0.43, 0.41, 0.30), (-2.3, 0.26, 0.34, 0.32, 0.24)]
COLS = 5                               # a section's points: ridge, deck edge, belt, chine, lip (column t = 0..4)
CROWN, LIP = 0.07, 0.16


def section(yh):
    """The hull's section at station yh: five points (x, yh, z), ridge to lip. Widths run straight between the
    stations (the wedge's facets); heights are the traced dorsal line and chine. The belt is the upper edge of the
    jaw band: the flank above it leans in to the deck, the band below it stands upright."""
    ys = [r[0] for r in STATIONS]
    yq = min(max(yh, ys[-1]), ys[0])
    w = [float(np.interp(-yq, [-y for y in ys], [r[k] for r in STATIONS])) for k in (1, 2, 3, 4)]
    zt, zc = top(yh), chine(yh)
    belt = zc + min(0.42, 0.46 * (zt - zc))
    return [(0.0, yh, zt), (w[0], yh, zt - CROWN), (w[1], yh, belt), (w[2], yh, zc), (w[3], yh, zc - LIP)]


def surf(yh, t):
    """(x, yh, z) on the wedge at station yh, column t (0 ridge, 1 deck edge, 2 belt, 3 chine, 4 lip)."""
    s = section(yh)
    j = min(int(math.floor(t)), COLS - 2)
    f = t - j
    return tuple(a + f * (b - a) for a, b in zip(s[j], s[j + 1]))


def cameras():
    """{"side", "front", "rear": set square-on at the sheet's scale; "hero", "v43": solved (raptor_cameras.json, by
    raptor_solve.py), present once solved}."""
    flat = BOOK["flat"]
    out = dict(side=SIDE.camera(), front=SIDE.flat(flat["front"]["u0"], flat["front"]["ground"], 1, flat["front"]["box"]), rear=SIDE.flat(flat["rear"]["u0"], flat["rear"]["ground"], -1, flat["rear"]["box"]))
    path = HERE / "raptor_cameras.json"
    if path.exists():
        book = json.loads(path.read_text(encoding="utf-8"))
        out.update({k: book[k] for k in ("hero", "v43", "side_solved") if k in book})
    return out


# --- the hull's plates: every one HARD (mech-lessons-2026-12-03) --------------------------------------------------------
Y_CANOPY = 3.5                         # hull station of the canopy's brow hoop
P1, P2, DARK = "khaki", "olive_light", "gunmetal"


def H(name, outline, lift=0.06, thick=0.10, mat=P1, clad=True, split=0.9, fit=(), gap=0.025, back=0.94):
    """A hard plate on the wedge: `outline` [(yh, t)] its corners in the wedge's own coordinates, counter-clockwise or
    not; built as a slab whose outer face is the plane through them, standing `lift` off the wedge, `thick` deep,
    drawn in `gap` on every edge so a seam shows; `clad` panels its face, splitting it where it is over `split` m2;
    `fit` is what stands on it: ("num", text, height), ("bolts", spacing), ("handle", u, v, length), ("eye", u, v),
    ("louvres", u, v, w, h, n[, roll]), ("port", u, v, r), in the face's own metres from its middle (u aft to fore, v up)."""
    return {"name": name, "outline": outline, "lift": lift, "thick": thick, "mat": mat, "clad": clad, "split": split, "fit": tuple(fit), "gap": gap, "back": back}


def hull_plates():
    """The wedge's armour, one side (all are built a side): hero views of sheet 38 and image 43, the SIDE view for
    the stations. Every plate is hard: both concepts draw the hull as flat facets with straight, chamfered edges,
    lapped and stepped; nothing on it curves but the dorsal line's sweep, which the facets' stations carry.

    Fore to aft: the Jaw band, three thick slabs from the beak back along the chine under the canopy (sheet 38's
    hero: the heavy strake under the glass); the Collar, a proud hoop behind the canopy; the Cheek, the five-sided
    plate that carries the number; a Gill of upright louvres between Cheek and Shoulder (sheet 38's hero); the Shoulder, standing proudest, over
    the hip; decks either side of the dorsal spine; the belt band under them in short plates; three lapped hoods
    down the boom; the Lip under the chine, tucked in, in short dark plates."""
    c = Y_CANOPY
    return [
        H("Jaw1", [(5.5, 2), (5.5, 3), (4.75, 3), (4.75, 2)], 0.10, 0.14, split=9, fit=[("bolts", 0.22)]),
        H("Jaw2", [(4.72, 1.96), (4.72, 3), (3.95, 3), (3.95, 1.9)], 0.13, 0.16, P2, fit=[("bolts", 0.24), ("handle", 0.0, 0.02, 0.3)]),
        H("Jaw3", [(3.92, 1.9), (3.92, 3), (3.05, 3), (3.25, 2)], 0.10, 0.14, fit=[("bolts", 0.24), ("port", -0.05, 0.0, 0.09)]),
        H("JawLip1", [(5.4, 3), (5.4, 4), (4.5, 4), (4.5, 3)], 0.04, 0.08, DARK, clad=False),
        H("JawLip2", [(4.46, 3), (4.46, 4), (3.4, 4), (3.4, 3)], 0.05, 0.08, P1, split=9),
        H("CollarU", [(c, 0.12), (c, 1), (c - 0.36, 1), (c - 0.42, 0.12)], 0.17, 0.16, P2, split=9, fit=[("bolts", 0.2)]),
        H("CollarF", [(c, 1), (c, 2), (c - 0.2, 2), (c - 0.36, 1)], 0.16, 0.16, P2, split=9, fit=[("bolts", 0.2)]),
        H("Cheek", [(3.08, 1.04), (3.24, 1.96), (2.5, 1.96), (2.32, 1.7), (2.32, 1.04)], 0.11, 0.13, clad=False, fit=[("num", "27", 0.5), ("bolts", 0.26)]),
        H("CheekDeck", [(3.04, 0.12), (3.04, 0.98), (2.0, 0.98), (2.0, 0.12)], 0.07, 0.10, fit=[("handle", 0.2, 0.0, 0.34), ("eye", -0.3, 0.1)]),
        H("Gill", [(2.28, 1.04), (2.28, 1.96), (1.98, 1.96), (1.98, 1.04)], 0.05, 0.09, DARK, clad=False, fit=[("louvres", 0.0, 0.0, 0.56, 0.2, 4, 90.0)]),
        H("Shoulder", [(1.94, 1.04), (1.94, 2.0), (0.62, 2.0), (0.42, 1.04)], 0.2, 0.16, P2, split=0.7, fit=[("bolts", 0.24), ("eye", 0.3, 0.2)]),
        H("ShoulderDeck", [(1.96, 0.12), (1.96, 0.98), (0.44, 0.98), (0.44, 0.12)], 0.09, 0.10, split=0.6, fit=[("handle", -0.4, 0.0, 0.34)]),
        H("Belt1", [(3.0, 2.04), (3.02, 3), (2.36, 3), (2.36, 2.04)], 0.07, 0.11, fit=[("port", 0.0, 0.0, 0.08)]),
        H("Belt2", [(2.33, 2.04), (2.33, 3), (1.5, 3), (1.5, 2.04)], 0.11, 0.12, P2, split=9, fit=[("bolts", 0.22)]),
        H("Belt3", [(1.47, 2.04), (1.47, 3), (0.78, 3), (0.62, 2.04)], 0.08, 0.11, fit=[("louvres", 0.0, 0.0, 0.42, 0.2, 4)], clad=False),
        H("Lip1", [(3.36, 3), (3.36, 4), (2.4, 4), (2.4, 3)], 0.03, 0.08, DARK, clad=False),
        H("Lip2", [(2.36, 3), (2.36, 4), (1.3, 4), (1.3, 3)], 0.05, 0.08, P1, split=9),
        H("Lip3", [(1.26, 3), (1.26, 4), (0.5, 4), (0.5, 3)], 0.03, 0.08, DARK, clad=False),
        H("Hood1D", [(0.4, 0.12), (0.4, 1), (-0.66, 1), (-0.66, 0.12)], 0.14, 0.11, split=9, fit=[("bolts", 0.22)]),
        H("Hood1F", [(0.56, 1.04), (0.74, 3), (-0.1, 3), (-0.66, 3), (-0.66, 1.04)], 0.13, 0.12, split=0.5, fit=[("bolts", 0.24)]),
        H("Hood2D", [(-0.6, 0.12), (-0.6, 1), (-1.5, 1), (-1.5, 0.12)], 0.10, 0.10, P2, split=9),
        H("Hood2F", [(-0.62, 1.04), (-0.62, 3), (-1.5, 3), (-1.5, 1.04)], 0.09, 0.11, P2, fit=[("louvres", 0.0, 0.0, 0.4, 0.2, 4)], clad=False),
        H("Hood3D", [(-1.46, 0.12), (-1.46, 1), (-2.3, 1), (-2.3, 0.12)], 0.06, 0.09, split=9, fit=[("bolts", 0.2)]),
        H("Hood3F", [(-1.46, 1.04), (-1.46, 3), (-2.3, 3), (-2.3, 1.04)], 0.05, 0.10, split=9, fit=[("bolts", 0.22)]),
        H("HoodLip", [(0.4, 3), (0.4, 4), (-2.2, 4), (-2.2, 3)], 0.03, 0.07, DARK, clad=False),
    ]


# The canopy (RECESSED COCKPIT inset; both heroes): the whole front of the wedge above the jaw band. Its lattice's
# nodes are (station, column): hoops at the stations, rails down the ridge, the deck edge and the belt, and a
# diagonal across each flank pane, as the inset draws its triangulated panes.
CANOPY_Y = [Y_CANOPY, 4.0, 4.5, 4.95, 5.36]
CANOPY_T = [0.0, 1.0, 2.0]
KINDS = {f"Torso.{p['name']}": "hard" for p in hull_plates()}
KINDS.update({"Torso.core": "hard", "Torso.Beak": "hard", "Torso.Canopy.glass": "hard", "Torso.Canopy.frame": "hard", "Torso.Roof": "hard", "Torso.Spine": "hard", "Thigh.house": "hard", "Thigh.shield": "hard",
              "Shin.house": "hard", "Shin.shield": "hard", "Cannon.house": "hard", "Cannon.shield": "hard", "Pauldron": "hard", "Pack": "hard"})        # nothing on this mech is soft: the round forms are turned machinery


# --- the skeleton -----------------------------------------------------------------------------------------------------
HIP = (0.0, float(LEGS.world(HIP_PX)[1]))                 # (y, z) of the hip's axis: the world's origin is under it
HIP_X = 1.4                           # FRONT view: the legs' centre planes stand 80 px (2.8 m) apart
ANKLE_Z = 0.82
MARKS = {side: {k: tuple(float(v) for v in LEGS.world(p)) for k, p in SK["side"][side].items()} for side in ("L", "R")}
for _m in MARKS.values():
    _m["hip"] = HIP
LINKS = (1.9, 1.6, 1.76)


def _pose(marks, weights=(1.0, 1.0, 40.0)):
    m = dict(marks)
    m["ankle"] = (m["ankle"][0], ANKLE_Z)
    return DG.fit(HIP, m, LINKS, weights=weights)


_FIT = {side: _pose(MARKS[side]) for side in ("L", "R")}
STAND_Y = -0.75                        # the standing pose's ankles, metres ahead of the hips: under the centre of mass (balance.py; raptor_balance.json)
_STAND = _pose({"knee": (STAND_Y + 0.5, 3.36), "hock": (STAND_Y - 0.83, 2.37), "ankle": (STAND_Y, ANKLE_Z)})
POSES = {"side": {"L": _FIT["L"][0], "R": _FIT["R"][0]}, "hero": {"L": _FIT["R"][0], "R": _FIT["L"][0]}, "stand": {"L": _STAND[0], "R": _STAND[0]}}
_path = HERE / "raptor_cameras.json"
if _path.exists():                    # the hero views' own poses, read off their marks through their solved cameras (raptor_solve.py)
    for _k, _v in json.loads(_path.read_text(encoding="utf-8")).get("poses", {}).items():
        POSES[_k] = {s: tuple(a) for s, a in _v.items()}
VIEW_POSE = {"side": "side", "hero": "hero", "front": "stand", "rear": "stand", "balance": "stand", "v43": "v43" if "v43" in POSES else "hero"}

SHOULDER_YH = 2.8                     # hull station of the shoulder pins: under the Cheek plate, ahead of the thigh as 43 draws it
SHOULDER = (STATIONS[4][3] + 0.14, SHOULDER_YH - SHIFT, chine(SHOULDER_YH) - 0.2)          # the right arm's shoulder pin, world
ARM = {"links": (0.75, 0.8), "angles": (24.0, 64.0)}        # as 43 draws them: small, the upper arm hanging forward, the forearm reaching forward under the chest
LASER = {"yh": 3.1, "x": 0.5, "toe": (8.0, -5.0)}             # hull station, under the chest; each emitter's traverse as posed (right, left): independent
BANKS = [{"yh": 1.75, "x": -0.52, "cols": 3, "rows": 2}, {"yh": 1.75, "x": 0.52, "cols": 3, "rows": 2}]      # two banks abreast on the deck over the hips (hero views)


def joints(pose="side"):
    """The skeleton's world joints at a pose: the legs' (digitigrade.world), the arms', and the hull's own marks
    (nose, tail, brow, the chine's widest point a side, the lasers' lenses)."""
    out = DG.world(HIP_X, HIP, LINKS, POSES[pose])
    sx, sy, sz = SHOULDER
    pts = DG.chain((sy, sz), ARM["links"], ARM["angles"])
    for side, s in (("l", -1.0), ("r", 1.0)):
        for name, (y, z) in zip(("shoulder", "elbow", "wrist"), pts):
            out[f"{name}_{side}"] = (s * sx, float(y), float(z))
        out[f"chine_{side}"] = (s * STATIONS[4][3], 2.8 - SHIFT, chine(2.8))
        out[f"laser_{side}"] = (s * LASER["x"], LASER["yh"] - SHIFT + 0.45, bot(LASER["yh"]) - 0.55)
    out.update(nose=(0.0, NOSE[0] - SHIFT, NOSE[1]), tail=(0.0, TAIL[0] - SHIFT, TAIL[1]), waist=(0.0, HIP[0], HIP[1]), brow=(0.0, Y_CANOPY - SHIFT, top(Y_CANOPY)), deck=(0.0, 0.3 - SHIFT, top(0.3)))
    return out


if __name__ == "__main__":
    print("K", round(K, 2), "px/m; hip (y, z)", [round(v, 2) for v in HIP], "SHIFT", round(SHIFT, 3), "nose ahead of the hips", round(NOSE[0] - SHIFT, 2), "tail behind", round(TAIL[0] - SHIFT, 2))
    for side in ("L", "R"):
        print(f"LEG {side}: marked links", [round(v, 2) for v in DG.lengths(MARKS[side])], "fit angles", [round(v, 1) for v in _FIT[side][0]], "misses m (knee, hock, ankle)", [round(v, 2) for v in _FIT[side][1]])
    print("STAND angles", [round(v, 1) for v in _STAND[0]], "misses", [round(v, 2) for v in _STAND[1]])
    for row in STATIONS:
        print("SECTION", row[0], [tuple(round(v, 2) for v in (p[0], p[2])) for p in section(row[0])])
    print(len(hull_plates()), "hull plates a side")
