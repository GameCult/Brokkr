"""RAPTOR as numbers: the side view's scale, the traced profile, the hull's cage blocked under it (one mirrored free
cage, fitted to the trace by brokkr_reference in raptor_body.hull_mass), the plates' map in the cage's coordinates,
the digitigrade skeleton and its poses (digitigrade.py). Plain Python and numpy; no Blender.

World: x to the mech's right, y forward, z up, metres at the sheet's 6.8 m, origin on the ground under the hips.
The hull keeps its own coordinates (yh, z): the sheet's side view, yh = 0 on the trace's hip column; OFF stands it
in the world, SHIFT back.

Third pass (sheet 38 the turnaround, image 43 the second hero):
  hull     ONE sculpted mass: a mirrored free cage of 12 six-point sections between a nose and a tail vertex, creased
           down the dorsal line and along one chine a side, nothing else. Its section is the FRONT view's: a narrow
           deck (1.1 m), flanks flaring to the chine low on the side (2.14 m), the underside tucked to a keel. The
           second pass read the shoulder pods as hull (2.7 m) and stood a ten-sided box under the curve.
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

# The hull's sections, nose to tail: (station yh, half-widths of the deck edge, the shoulder, the chine, the bilge).
# FRONT view: deck 32 px (1.1 m), chine 61 px (2.14 m) at v 705, the underside back in to 1.1 m. REAR view: the spine
# 40 px. The bilge is tucked under the chine all the way: at the hips' station it stands 0.5 m inside the thighs.
STATIONS = [(5.45, 0.10, 0.20, 0.24, 0.13), (5.0, 0.20, 0.42, 0.50, 0.26), (4.4, 0.34, 0.66, 0.78, 0.40), (3.6, 0.48, 0.88, 1.00, 0.52), (2.8, 0.55, 0.98, 1.07, 0.56), (2.0, 0.57, 1.00, 1.07, 0.56),
            (1.2, 0.56, 0.96, 1.02, 0.52), (0.5, 0.50, 0.84, 0.90, 0.46), (-0.1, 0.38, 0.56, 0.60, 0.36), (-0.7, 0.32, 0.46, 0.50, 0.30), (-1.5, 0.28, 0.40, 0.43, 0.26), (-2.2, 0.22, 0.30, 0.32, 0.20)]
PER = 6                                # a section's points: dorsal, deck edge, shoulder, chine, bilge, keel
RIDGE, CROWN, FS, FB = 0.05, 0.08, 0.52, 0.34


def ring(row):
    """One section's six cage points (x, yh, z), dorsal to keel. The dorsal point stands RIDGE over the trace (the
    cage stands outside its limit curve) and the deck's edge CROWN under it: the raised dorsal line."""
    yh, wd, ws, wc, wb = row
    zt, zb = top(yh), bot(yh)
    zc = min(max(chine(yh), zb + 0.3 * (zt - zb)), zt - 0.3 * (zt - zb))
    return [(0.0, yh, zt + RIDGE), (wd, yh, zt - CROWN), (ws, yh, zc + FS * (zt - zc)), (wc, yh, zc), (wb, yh, zb + FB * (zc - zb)), (0.0, yh, zb - 0.03)]


def hull_cage():
    """The hull's mass as a mirrored free cage, authored on the right: {"verts", "faces" (wound outward), "creases",
    "dorsal", "chine" (the two hard runs, nose to tail, by vertex)}. Vertex 0 is the nose's tip, the last the
    tail's; ring i, point j is 1 + 6 i + j. 74 vertices."""
    R = len(STATIONS)
    verts = [(0.0, NOSE[0], NOSE[1])] + [p for row in STATIONS for p in ring(row)] + [(0.0, TAIL[0], TAIL[1] - 0.04)]
    at = lambda i, j: 1 + PER * i + j                     # noqa: E731
    N, T = 0, len(verts) - 1
    faces = [(N, at(0, j), at(0, j + 1)) for j in range(PER - 1)]
    faces += [(at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)) for i in range(R - 1) for j in range(PER - 1)]
    faces += [(at(R - 1, j), T, at(R - 1, j + 1)) for j in range(PER - 1)]
    run = lambda j: [N] + [at(i, j) for i in range(R)] + [T]          # noqa: E731
    dorsal, ch = run(0), run(3)
    creases = [(a, b, 1.0) for r in (dorsal, ch) for a, b in zip(r, r[1:])]
    return {"verts": verts, "faces": faces, "creases": creases, "dorsal": dorsal, "chine": ch}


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


# --- the hull's plates: free cages on the mass's surface --------------------------------------------------------------
Y_CANOPY = 3.55                        # hull station of the canopy's brow hoop
GLASS, FRAME = 0.035, 0.1            # lifts: the glazing lies on the mass; its frame stands over it


def P(name, rows, cols, crease=(), mat="khaki", thick=0.06, mirror=False, sided=False):
    return {"name": name, "rows": rows, "cols": cols, "crease": tuple(crease), "mat": mat, "thick": thick, "mirror": mirror, "sided": sided}


def hull_plates():
    """The hull's armour and glazing: each plate a FREE cage, a grid of rows (station yh, lift, rake: metres of
    station per column) by columns t on the fitted mass's surface (raptor_body.surf), where t is 0 on the dorsal
    line, 1 the deck's edge, 2 the shoulder, 3 the chine, 4 the bilge, 5 the keel.

    The concepts' armour is flat facets lapped over a swept body, so most plates are FOUR vertices: one facet,
    pinned at its corners, standing off the mass's curve by its own lift; the mass's sweep is carried by where the
    facets stand, not by bending them. A plate has a third column, creased, only where it wraps the chine or the
    dorsal line. Rows run aft to fore; the rear edge is lifted over the front edge of the plate behind.

    The cockpit is the whole front: glazing over the crown (GlassTop) and down each flank to above the chine
    (GlassA, GlassF; these follow the mass's curve, three rows), under a Brow hoop, a Bar and a Pillar a side, over a Sill rail; the NoseCap is the beak,
    faceted. The Jaw is the long strake that carries the chine from under the canopy to the beak. Behind: Cheek
    (upper, and the lower that carries the number), Shoulder standing proud over the hip (upper, and the lower
    round the chine), Flank; the Deck in two either side of the dorsal ridge and a Collar hoop; Bilge and Keel
    under, the keel open under the chest for the lasers. The boom: three lapped hoods and a tail keel."""
    c = Y_CANOPY
    hoop = dict(crease=[0, 1, 2], mirror=True)
    return [
        P("GlassTop", [(c + 0.05, GLASS, 0), (4.05, GLASS, 0), (4.6, GLASS, 0), (5.2, GLASS, 0)], [0, 1], mat="glass", thick=0.04, mirror=True),
        P("GlassA", [(c + 0.05, GLASS, 0), (4.0, GLASS, 0), (4.45, GLASS, 0)], [1, 1.5, 2, 2.7], mat="glass", thick=0.04, sided=True),
        P("GlassF", [(4.45, GLASS, 0), (4.85, GLASS, 0), (5.2, GLASS, 0)], [1, 1.5, 2, 2.7], mat="glass", thick=0.04, sided=True),
        P("Brow", [(c - 0.18, 0.15, 0), (c + 0.13, 0.12, 0)], [0, 1, 2, 2.9], **hoop),
        P("Bar", [(4.38, FRAME, 0), (4.52, FRAME, 0)], [0, 1, 2, 2.72], thick=0.05, **hoop),
        P("Pillar", [(c + 0.1, FRAME, 0), (4.45, FRAME, 0), (5.22, FRAME, 0)], [0.86, 1.0, 1.14], crease=[1], thick=0.05, sided=True),
        P("Sill", [(c - 0.02, 0.10, 0), (4.45, 0.10, 0), (5.24, 0.09, 0)], [2.62, 2.84], thick=0.06, sided=True),
        P("NoseCap", [(5.14, 0.12, 0), (5.45, 0.08, 0), (5.7, 0.05, 0)], [0, 1, 2, 3, 3.7], crease=[0, 1, 2, 3], mirror=True),
        P("Jaw", [(3.15, 0.13, 0), (4.3, 0.11, 0), (5.2, 0.08, 0)], [2.78, 3, 3.34], crease=[1], thick=0.07, sided=True),
        P("Chin", [(3.8, 0.07, 0), (4.5, 0.06, 0), (5.18, 0.05, 0)], [3.4, 4.3, 5], sided=True, mat="gunmetal"),
        P("CheekU", [(2.3, 0.14, -0.35), (c - 0.12, 0.09, 0)], [1.14, 2.06], thick=0.07, sided=True),
        P("CheekL", [(2.15, 0.12, -0.35), (c - 0.14, 0.08, 0)], [1.98, 2.97], thick=0.07, sided=True),
        P("ShoulderU", [(0.7, 0.24, -0.4), (2.45, 0.19, -0.4)], [1.08, 2.08], thick=0.08, mat="olive_light", sided=True),
        P("ShoulderL", [(0.85, 0.22, -0.4), (2.4, 0.17, -0.4)], [1.98, 3, 3.14], crease=[1], thick=0.08, mat="olive_light", sided=True),
        P("Flank", [(0.08, 0.11, 0), (0.95, 0.07, -0.2)], [1.2, 2, 3], crease=[1], sided=True),
        P("DeckA", [(1.95, 0.14, 0), (c - 0.1, 0.08, 0)], [0, 1, 1.2], crease=[0, 1], mirror=True),
        P("DeckB", [(0.3, 0.14, 0), (2.12, 0.07, 0)], [0, 1, 1.2], crease=[0, 1], mirror=True),
        P("Collar", [(2.98, 0.22, 0), (c - 0.26, 0.19, 0)], [0, 1, 2, 2.6], thick=0.07, mat="olive_light", **hoop),
        P("BilgeA", [(2.05, 0.09, 0), (3.4, 0.04, 0)], [3.14, 4, 4.6], crease=[1], sided=True, mat="gunmetal"),
        P("BilgeB", [(0.2, 0.09, 0), (2.15, 0.04, 0)], [3.2, 4, 4.6], crease=[1], sided=True, mat="gunmetal"),
        P("Keel", [(0.2, 0.07, 0), (2.0, 0.03, 0)], [4.64, 5], crease=[1], mirror=True, mat="gunmetal"),
        P("Hood1", [(-0.75, 0.15, 0), (0.36, 0.07, 0)], [0, 1, 2, 3, 3.5], crease=[0, 1, 3], thick=0.07, mirror=True),
        P("Hood2", [(-1.6, 0.13, 0), (-0.62, 0.06, 0)], [0, 1, 2, 3, 3.5], crease=[0, 1, 3], thick=0.07, mirror=True),
        P("Hood3", [(-2.36, 0.10, 0), (-1.48, 0.05, 0)], [0, 1, 2, 3, 3.5], crease=[0, 1, 3], thick=0.07, mirror=True),
        P("TailKeel", [(-2.3, 0.06, 0), (-0.3, 0.05, 0)], [3.6, 4.3, 5], crease=[1], mirror=True, mat="gunmetal"),
    ]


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
STAND_Y = -0.45                        # the standing pose's ankles, metres ahead of the hips: under the centre of mass (balance.py; raptor_balance.json)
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
        print("RING", row[0], [tuple(round(v, 2) for v in (p[0], p[2])) for p in ring(row)])
    print("cage", len(hull_cage()["verts"]), "verts")
