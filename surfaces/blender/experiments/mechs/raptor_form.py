"""RAPTOR as numbers: the side view's scale and cameras, the traced profile and the hull's mass under it (sidehull.py),
the plates cut in the curve's coordinates, the digitigrade skeleton and its poses (digitigrade.py), the limbs'
spines. Plain Python and numpy; no Blender. raptor_body.py builds from it; raptor_sheets.py draws it on the sheet.

World: x to the mech's right, y forward, z up, metres at the sheet's 6.8 m, origin on the ground under the hips.

The character is ONE curve: the side view's line from the nose's low tip up the canopy, over the back and along the
raised equipment spine to the tail's tip, the long horizontal body of a theropod cantilevered forward over the hips.
raptor_trace.py takes it off the sheet's SIDE view (concepts.json "raptor" "side"); nothing here redraws it.

Second pass (ruling concept-divergence-may-be-deliberate; sheet 38 the turnaround, image 43 the second hero):
  cockpit  the canopy's glazing is the whole front of the torso hull, deck and walls, from the nose cap back to the
           brow hoop (Y_CANOPY), as both concepts draw it: panes under a frame, not a slot.
  arms     as the concepts draw them: compact, hanging forward under the chest, part of the silhouette; 43's
           smaller arms are the guide. Not folded.
  balance  43 stands the hull further back over the hips than 38's side view does. SHIFT moves the hull back by
           that much (estimated off 43: nose about 4.6 m ahead of the hips against 38's 5.76 m); the standing pose
           puts the feet under the centre of mass (balance.py reads it). The hull keeps its own coordinates, the
           sheet's side view with the hips on the sheet's column (SHEET); OFF stands it in the world.
  lasers   under the chest (the prompt, and 43), each hanging in the open from its bearing in a socket collar.
  battery  two low banks in tandem on the rear spine (the prompt).
  legs     the sheet's two side-view legs disagree; LINKS: see there. Heavier than the first pass, to the sheets.
"""
import json
import math
from pathlib import Path

import numpy as np

import digitigrade as DG
import sidehull as SH

HERE = Path(__file__).resolve().parent
BOOK = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["raptor"]
SHEET = SH.Side(BOOK["side"])          # the sheet's SIDE view as drawn: the hull's own coordinates (yh, z), yh = 0 on the sheet's hip column
K = SHEET.k
SHIFT = 1.1                            # metres the hull stands back over the hips against the sheet's side view (image 43)
SIDE = SH.Side({**BOOK["side"], "hip_u": BOOK["side"]["hip_u"] - K * SHIFT})      # the world's side view: the hull on the sheet's pixels, the hips SHIFT ahead
OFF = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, -SHIFT], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]       # the hull's frame in the world

# The mass's sections by station y: (the chine's half-width, the deck's, the keel's). From the FRONT and REAR views:
# the hull spans 77 px (2.7 m) at the shoulders, comes to a blunt wedge at the nose, and the spine is a metre wide.
WIDTH = [(-2.46, 0.30, 0.22, 0.20), (-2.0, 0.48, 0.38, 0.32), (-0.6, 0.55, 0.45, 0.38), (0.15, 0.62, 0.50, 0.42), (0.55, 1.05, 0.80, 0.60), (1.2, 1.35, 0.95, 0.70), (2.4, 1.35, 0.90, 0.70),
         (3.6, 1.22, 0.56, 0.60), (4.6, 0.98, 0.32, 0.45), (5.4, 0.66, 0.20, 0.30), (5.76, 0.36, 0.12, 0.16)]
HULL = SH.Hull(SHEET, WIDTH, inset=0.05, deck=[(-2.5, 0.2), (0.3, 0.22), (1.0, 0.36), (3.0, 0.42), (3.8, 0.62), (5.0, 0.62), (5.8, 0.4)], keel=[(-2.5, 0.2), (0.3, 0.2), (1.0, 0.34), (5.8, 0.3)])
CURVE = SH.Curve(SHEET, BOOK["side"]["curve"])
GAP = 0.035
SIL = HULL.inset                      # a plate lifted by this stands on the traced line


def cameras():
    """{"hero": solved (camsolve; raptor_cameras.json), "side", "front", "rear": set square-on at the sheet's scale}."""
    path = HERE / "raptor_cameras.json"
    out = {"hero": json.loads(path.read_text(encoding="utf-8"))["hero"]} if path.exists() else {}
    if out:                             # solved on the first pass with the hull over the sheet's hips: moved with the hull, so the hull stays on the sheet
        out["hero"]["C"] = [out["hero"]["C"][0], out["hero"]["C"][1] - SHIFT, out["hero"]["C"][2]]
    flat = BOOK["flat"]
    out.update(side=SIDE.camera(), front=SIDE.flat(flat["front"]["u0"], flat["front"]["ground"], 1, flat["front"]["box"]), rear=SIDE.flat(flat["rear"]["u0"], flat["rear"]["ground"], -1, flat["rear"]["box"]))
    return out


# --- the hull's plates: free cages on the mass's surface --------------------------------------------------------------
Y_CANOPY, Y_SPINE = 3.5, 0.42                          # hull stations: the canopy's brow hoop; where the raised spine starts
GLASS, FRAME = 0.0, 0.07                               # lifts: the glazing lies on the mass, 5 cm inside the traced line; its frame stands over it


def corners(yh):
    """The right half of the mass's section at a hull station, keel to deck: six (x, z) corners. A plate's column
    is t in 0..5 along them: 0 the keel's middle, 1 the keel's edge, 2 the lower chine, 3 the upper chine, 4 the
    deck's edge, 5 the deck's middle."""
    hw, wd, wk = HULL.section(yh)
    zb, zl, zu, zt = HULL.chines(yh)
    return np.array([(0.0, zb), (wk, zb), (hw, zl), (hw, zu), (wd, zt), (0.0, zt)])


def surf(yh, t, lift=0.0):
    """(x, yh, z) of the mass's surface at station yh, column t, lifted `lift` square to the section's side there
    (at a chine: along the mitre)."""
    c = corners(yh)
    seg = lambda i: (lambda d: np.array([d[1], -d[0]]) / max(np.linalg.norm(d), 1e-9))(c[i + 1] - c[i])      # noqa: E731
    i = min(int(math.floor(t)), 4)
    f = t - i
    p = c[i] + f * (c[i + 1] - c[i])
    if f < 1e-6 and 0 < i:
        n = seg(i - 1) + seg(i)
        n /= max(np.linalg.norm(n), 1e-9)
        n /= max(float(n @ seg(i)), 0.5)
    else:
        n = seg(i)
    if t <= 0 or t >= 5:
        n = np.array([0.0, n[1] / abs(n[1])])
    return (float(p[0] + lift * n[0]), float(yh), float(p[1] + lift * n[1]))


def P(name, rows, cols, crease=(), mat="khaki", thick=0.06, mirror=False, sided=False):
    return {"name": name, "rows": rows, "cols": cols, "crease": tuple(crease), "mat": mat, "thick": thick, "mirror": mirror, "sided": sided}


def hull_plates():
    """The hull's armour and glazing: each plate a FREE cage, a grid of rows (station yh, lift, rake: metres of
    station per column) by columns t on the mass's surface (surf), creased only down a chine it wraps. Plates lap
    like scales, each one's rear edge lifted over the front edge of the one behind, each at its own depth; the dark
    core shows in the seams. `mirror`: authored on the right, the middle on the seam. `sided`: built right and left.

    The cockpit is the whole front of the hull: GlassTop over the crown, GlassF and GlassA down each side to below
    the upper chine, under a frame (Brow hoop, Bar, a Pillar down each deck edge, a Sill each side) and a NoseCap;
    Jaw and Chin under it. Behind: Cheek (the plate that carries the number), Shoulder standing proud, Flank; a
    Roof each side and the Deck down the middle, in two; Bilge and Keel, the keel open under the chest for the
    lasers' sockets. The raised spine: three stepped hoods."""
    c = Y_CANOPY
    side = [2.4, 3, 4]
    return [
        P("GlassTop", [(c + 0.05, GLASS, 0), (4.42, GLASS, 0), (5.3, GLASS, 0)], [4, 5], mat="glass", thick=0.04, mirror=True),
        P("GlassF", [(4.42, GLASS, 0), (5.3, GLASS, 0)], side, crease=[1], mat="glass", thick=0.04, sided=True),
        P("GlassA", [(c + 0.05, GLASS, 0), (4.42, GLASS, 0)], side, crease=[1], mat="glass", thick=0.04, sided=True),
        P("Brow", [(c - 0.12, 0.11, 0), (c + 0.14, 0.09, 0)], [2.25, 3, 4, 5], crease=[1, 2], mirror=True),
        P("Bar", [(4.35, FRAME, 0), (4.49, FRAME, 0)], [2.4, 3, 4, 5], crease=[1, 2], thick=0.05, mirror=True),
        P("Pillar", [(c + 0.1, FRAME, 0), (5.32, FRAME, 0)], [3.86, 4, 4.14], crease=[1], thick=0.05, sided=True),
        P("Sill", [(c - 0.05, 0.08, 0), (5.32, 0.07, 0)], [2.12, 2.48], thick=0.05, sided=True),
        P("NoseCap", [(5.14, 0.1, 0), (5.71, 0.05, 0)], [1, 2, 3, 4, 5], crease=[1, 2], mirror=True),
        P("Jaw", [(3.3, 0.07, 0), (5.2, 0.04, 0)], [1, 2, 2.16], crease=[1], sided=True),
        P("Chin", [(3.72, 0.06, 0), (5.2, 0.03, 0)], [0, 1], mirror=True),
        P("Cheek", [(2.52, 0.12, -0.22), (c - 0.08, 0.07, 0)], [2, 3], thick=0.07, sided=True),
        P("Shoulder", [(1.22, 0.19, -0.22), (2.72, 0.15, -0.22)], [2, 3, 3.5], crease=[1], thick=0.08, sided=True),
        P("Flank", [(0.3, 0.09, 0), (1.42, 0.06, -0.22)], [2, 3], sided=True),
        P("RoofA", [(1.98, 0.12, 0), (c - 0.08, 0.06, 0)], [3, 4], sided=True),
        P("RoofB", [(0.35, 0.12, 0), (2.14, 0.05, 0)], [3, 4], sided=True),
        P("DeckA", [(2.1, 0.14, 0), (c - 0.08, 0.07, 0)], [4, 5], mirror=True),
        P("DeckB", [(0.3, 0.14, 0), (2.26, 0.06, 0)], [4, 5], mirror=True),
        P("BilgeA", [(1.92, 0.09, 0), (3.42, 0.03, 0)], [1, 2], sided=True),
        P("BilgeB", [(0.38, 0.09, 0), (2.06, 0.02, 0)], [1, 2], sided=True),
        P("Keel", [(2.02, 0.07, 0), (2.5, 0.04, 0)], [0, 1], mirror=True),
        P("Collar", [(2.86, 0.2, 0), (c - 0.2, 0.17, 0)], [2.62, 3, 4, 5], crease=[1, 2], thick=0.07, mirror=True),
        P("Strake", [(0.52, 0.2, 0), (2.42, 0.16, 0.3)], [1.5, 2, 2.34], crease=[1], thick=0.08, sided=True),
        P("TailStrake", [(-2.2, 0.13, 0), (-0.16, 0.11, 0.2)], [1.4, 2, 2.5], crease=[1], thick=0.07, sided=True),
        P("Hood1", [(-0.66, 0.13, 0), (Y_SPINE, 0.06, 0)], [2, 3, 4, 5], crease=[1, 2], thick=0.07, mirror=True),
        P("Hood2", [(-1.56, 0.12, 0), (-0.54, 0.05, 0)], [2, 3, 4, 5], crease=[1, 2], thick=0.07, mirror=True),
        P("Hood3", [(-2.4, 0.09, 0), (-1.44, 0.04, 0)], [2, 3, 4, 5], crease=[1, 2], thick=0.07, mirror=True),
    ]


def plate_cage(spec, side=1):
    """A plate's cage in the hull's coordinates: (verts, faces, creases, corners, inside). Its four grid corners
    are pinned (not one on the mirror seam); its outline is otherwise uncreased."""
    rows, cols = spec["rows"], spec["cols"]
    nr, nc = len(rows), len(cols)
    verts = []
    for yh, lift, rake in rows:
        for t in cols:
            x, y, z = surf(yh + rake * (t - cols[0]), t, lift)
            verts.append((side * x, y, z))
    at = lambda r, k: r * nc + k                                                   # noqa: E731
    faces = [(at(r, k), at(r, k + 1), at(r + 1, k + 1), at(r + 1, k)) for r in range(nr - 1) for k in range(nc - 1)]
    creases = [(at(r, k), at(r + 1, k), 1.0) for k in spec["crease"] for r in range(nr - 1)]
    pins = [(at(r, k), 1.0) for r in (0, nr - 1) for k in (0, nc - 1) if not (spec["mirror"] and abs(verts[at(r, k)][0]) < 1e-6)]
    ym = 0.5 * (rows[0][0] + rows[-1][0])
    zb, _, _, zt = HULL.chines(ym)
    return verts, faces, creases, pins, (0.0, ym, 0.5 * (zb + zt))


# --- the skeleton -----------------------------------------------------------------------------------------------------
SK = BOOK["skeleton"]
HIP = (0.0, float(SHEET.world(SK["side"]["hip"])[1]))                # (y, z) of the hip's axis: the world's origin is under it
HIP_X = 1.6                           # FRONT view: the legs' centre planes stand 82 px (2.86 m) apart; 3.2 m here, the heavier legs clear of the hull that now stands over them
ANKLE_Z = 0.82
MARKS = {side: {k: tuple(float(v) for v in SHEET.world(p)) for k, p in SK["side"][side].items()} for side in ("L", "R")}
for _m in MARKS.values():
    _m["hip"] = HIP
# The links. As marked, the near (left) leg is (1.07, 1.66, 1.72) m and the far (right) leg (1.86, 1.52, 1.81): the
# sheet's two legs are not one leg. Shin and cannon are near the two legs' means; the thigh is 1.3 m, nearer the near
# leg's (the one the view draws whole, and the brief's "short thigh"): the far leg's knee then stands 0.5 m behind
# its mark. The prompt's "exceptionally long" is the whole chain, 4.7 m of links under a 4.2 m hip.
LINKS = (1.3, 1.62, 1.77)


def _pose(marks):
    m = dict(marks)
    m["ankle"] = (m["ankle"][0], ANKLE_Z)
    return DG.fit(HIP, m, LINKS, weights=(1.0, 1.0, 40.0))


_FIT = {side: _pose(MARKS[side]) for side in ("L", "R")}
STAND_Y = -0.15                       # the standing pose's ankles, metres ahead of the hips: under the centre of mass (balance.py; raptor_balance.json)
_STAND = _pose({"knee": (STAND_Y + 0.55, 3.2), "hock": (STAND_Y - 0.75, 2.4), "ankle": (STAND_Y, ANKLE_Z)})
# side: the SIDE view's stride (left leg planted back, right reaching forward). hero: the hero view draws the other
# leg forward. stand: the FRONT and REAR views stand square.
POSES = {"side": {"L": _FIT["L"][0], "R": _FIT["R"][0]}, "hero": {"L": _FIT["R"][0], "R": _FIT["L"][0]}, "stand": {"L": _STAND[0], "R": _STAND[0]}}
VIEW_POSE = {"side": "side", "hero": "hero", "front": "stand", "rear": "stand", "balance": "stand", "v43": "hero"}

SHOULDER_YH = 2.8                     # hull station of the shoulder pins: under the Cheek plate, ahead of the thigh as 43 draws it
SHOULDER = (HULL.section(SHOULDER_YH)[0] + 0.2, SHOULDER_YH - SHIFT, HULL.chines(SHOULDER_YH)[1] + 0.12)          # the right arm's shoulder pin, world
ARM = {"links": (0.75, 0.8), "angles": (24.0, 64.0)}        # as 43 draws them: small, the upper arm hanging forward, the forearm reaching forward under the chest
LASER = {"yh": 3.1, "x": 0.56, "toe": (8.0, -5.0)}            # hull station, under the chest; each emitter's traverse as posed (right, left): independent
BANKS = [{"yh": -0.18, "cols": 4, "rows": 2, "lift": 0.0}, {"yh": -1.5, "cols": 3, "rows": 2, "lift": 0.1}]


def joints(pose="side"):
    """The skeleton's world joints at a pose: the legs' (digitigrade.world), the arms', nose and tail."""
    out = DG.world(HIP_X, HIP, LINKS, POSES[pose])
    sx, sy, sz = SHOULDER
    pts = DG.chain((sy, sz), ARM["links"], ARM["angles"])
    for side, s in (("l", -1.0), ("r", 1.0)):
        for name, (y, z) in zip(("shoulder", "elbow", "wrist"), pts):
            out[f"{name}_{side}"] = (s * sx, float(y), float(z))
    nose, tail = SIDE.world(BOOK["side"]["curve"][0]), SIDE.world(BOOK["side"]["curve"][-1])
    out.update(nose=(0.0, float(nose[0]), float(nose[1])), tail=(0.0, float(tail[0]), float(tail[1])), waist=(0.0, HIP[0], HIP[1]))
    return out


# --- the limbs' masses: (spine, rows for sidehull.tube), in the world at the SIDE pose --------------------------------
def leg_masses(side, pose="side"):
    """Sculpted lower-leg armour and the upper leg's actuator housing, per link: the thigh a deep block bowed forward
    over the hip's and knee's bearings; the shin a calf that swells behind the knee; the cannon slim, its armour a
    long shield down the front."""
    sx = 1.0 if side == "R" else -1.0
    p = DG.chain(HIP, LINKS, POSES[pose][side])
    P3 = lambda q, dx=0.0: np.array([sx * (HIP_X + dx), q[0], q[1]])           # noqa: E731
    hip, knee, hock, ank = (P3(q) for q in p)
    d = lambda a, b: (b - a) / np.linalg.norm(b - a)                           # noqa: E731
    f = lambda a, b: np.cross((sx, 0, 0), d(a, b)) * sx                        # the link's front, square to it  # noqa: E731
    out = {"thigh": (SH.bow(hip - 0.25 * d(hip, knee) + 0.1 * f(hip, knee), knee + 0.05 * d(hip, knee) + 0.1 * f(hip, knee), 0.10 * f(hip, knee), 10),
                     [(0.0, 0.50, 0.62, 0.60, 5.0), (0.3, 0.56, 0.80, 0.66, 5.0), (0.8, 0.48, 0.64, 0.52, 5.0), (1.0, 0.38, 0.46, 0.40, 5.0)]),
           "shin": (SH.bow(knee + 0.12 * d(knee, hock), hock - 0.02 * d(knee, hock), -0.06 * f(knee, hock), 10),
                    [(0.0, 0.34, 0.36, 0.40, 5.0), (0.3, 0.42, 0.46, 0.60, 5.0), (0.75, 0.38, 0.42, 0.52, 5.0), (1.0, 0.30, 0.34, 0.36, 5.0)]),
           "cannon": (SH.bow(hock + 0.2 * d(hock, ank), ank - 0.3 * d(hock, ank), 0.03 * f(hock, ank), 8),
                      [(0.0, 0.28, 0.34, 0.30, 5.0), (0.4, 0.31, 0.40, 0.28, 5.0), (1.0, 0.24, 0.30, 0.22, 5.0)])}
    return out


if __name__ == "__main__":
    import camsolve
    print("K", round(K, 2), "px/m; hip (y, z)", [round(v, 2) for v in HIP], "curve length", round(CURVE.length, 2), "SHIFT", SHIFT, "nose ahead of the hips", round(float(SIDE.world(BOOK["side"]["curve"][0])[0]), 2))
    for side in ("L", "R"):
        print(f"LEG {side}: marked links", [round(v, 2) for v in DG.lengths(MARKS[side])], "fit angles", [round(v, 1) for v in _FIT[side][0]], "misses m (knee, hock, ankle)", [round(v, 2) for v in _FIT[side][1]])
    print("STAND angles", [round(v, 1) for v in _STAND[0]], "misses", [round(v, 2) for v in _STAND[1]])
    print("the hero camera is the first pass's solve (raptor_cameras.json), carried back with the hull by SHIFT; solve_cameras() would solve it anew")
