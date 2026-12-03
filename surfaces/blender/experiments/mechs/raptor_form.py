"""RAPTOR as numbers: the side view's scale and cameras, the traced profile and the hull's mass under it (sidehull.py),
the plates cut in the curve's coordinates, the digitigrade skeleton and its poses (digitigrade.py), the limbs'
spines. Plain Python and numpy; no Blender. raptor_body.py builds from it; raptor_sheets.py draws it on the sheet.

World: x to the mech's right, y forward, z up, metres at the sheet's 6.8 m, origin on the ground under the hips.

The character is ONE curve: the side view's line from the nose's low tip up the canopy, over the back and along the
raised equipment spine to the tail's tip, the long horizontal body of a theropod cantilevered forward over the hips.
raptor_trace.py takes it off the sheet's SIDE view (concepts.json "raptor" "side"); nothing here redraws it.

Reconciled with the design prompt (ruling concept-prompt-is-design-intent; the sheet's look, the prompt's place):
  lasers   the sheet hangs them under the nose's chin (u 207); the prompt says in armoured sockets beneath the
           chest. LASER puts them under the chest, behind the canopy's foot and ahead of the arms.
  battery  the sheet stands three boxes on the mid deck, over the shoulders; the prompt says a low-profile battery
           of two banks on the rear spine. BANKS puts two low banks in tandem on the spine, over and behind the hips.
  arms     the sheet's side view reaches both hands forward under the chin and its front view hangs them; the
           prompt says compact, folded close against the upper hull, no weapons. ARM folds them along the flank.
  legs     the sheet's two side-view legs disagree (a 1.1 m thigh on the near leg, 2.3 m on the far); the prompt
           says exceptionally long, with massive upper-leg actuators. LINKS: see there.
"""
import json
import math
from pathlib import Path

import numpy as np

import digitigrade as DG
import sidehull as SH

HERE = Path(__file__).resolve().parent
BOOK = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["raptor"]
SIDE = SH.Side(BOOK["side"])
K = SIDE.k

# The mass's sections by station y: (the chine's half-width, the deck's, the keel's). From the FRONT and REAR views:
# the hull spans 77 px (2.7 m) at the shoulders, comes to a blunt wedge at the nose, and the spine is a metre wide.
WIDTH = [(-2.46, 0.30, 0.22, 0.20), (-2.0, 0.48, 0.38, 0.32), (-0.6, 0.55, 0.45, 0.38), (0.15, 0.62, 0.50, 0.42), (0.55, 1.05, 0.80, 0.60), (1.2, 1.35, 0.95, 0.70), (2.4, 1.35, 0.90, 0.70),
         (3.6, 1.22, 0.56, 0.60), (4.6, 0.98, 0.32, 0.45), (5.4, 0.66, 0.20, 0.30), (5.76, 0.36, 0.12, 0.16)]
HULL = SH.Hull(SIDE, WIDTH, inset=0.05, deck=[(-2.5, 0.2), (0.3, 0.22), (1.0, 0.36), (3.0, 0.42), (3.8, 0.62), (5.0, 0.62), (5.8, 0.4)], keel=[(-2.5, 0.2), (0.3, 0.2), (1.0, 0.34), (5.8, 0.3)])
CURVE = SH.Curve(SIDE, BOOK["side"]["curve"])
GAP = 0.035
SIL = HULL.inset                      # a plate lifted by this stands on the traced line


def cameras():
    """{"hero": solved (camsolve; raptor_cameras.json), "side", "front", "rear": set square-on at the sheet's scale}."""
    path = HERE / "raptor_cameras.json"
    out = {"hero": json.loads(path.read_text(encoding="utf-8"))["hero"]} if path.exists() else {}
    flat = BOOK["flat"]
    out.update(side=SIDE.camera(), front=SIDE.flat(flat["front"]["u0"], flat["front"]["ground"], 1, flat["front"]["box"]), rear=SIDE.flat(flat["rear"]["u0"], flat["rear"]["ground"], -1, flat["rear"]["box"]))
    return out


# --- the plates, in the curve's coordinates ---------------------------------------------------------------------------
Y_CANOPY, Y_CHEEK, Y_ARM, Y_SPINE, Y_T1, Y_T2 = 3.55, 2.75, 1.30, 0.42, -0.62, -1.52      # stations where the plates change
S_SNOUT = 0.55                                         # the nose cap's seam, metres along the curve from the tip
S = {k: CURVE.where(y=v) for k, v in (("canopy", Y_CANOPY), ("cheek", Y_CHEEK), ("arm", Y_ARM), ("spine", Y_SPINE), ("t1", Y_T1), ("t2", Y_T2))}
S_BARS = (S_SNOUT + 0.36 * (S["canopy"] - S_SNOUT), S_SNOUT + 0.70 * (S["canopy"] - S_SNOUT))        # the canopy's two cross frames
RIDGE, TAPER = 0.58, 0.19                             # the centre strip's half-width behind the canopy, and its narrowing down the canopy


def ridge(side, taper, gap=0.0, shift=0.0):
    """Half-spaces keeping the centre strip (side 0) or what lies outboard of it on a side (1 the mech's right).
    The strip is |x| <= RIDGE behind Y_CANOPY and narrows by TAPER a metre ahead of it; `shift` widens it."""
    n, d = ((1.0, TAPER, 0.0), RIDGE + TAPER * Y_CANOPY + shift) if taper else ((1.0, 0.0, 0.0), RIDGE + shift)
    if side == 0:
        return [(n, d - gap / 2), ((-n[0], n[1], n[2]), d - gap / 2)]
    return [((-side * n[0], -n[1], -n[2]), -(d + gap / 2))]


def torso_plates():
    """[(name, keep, proud, wall, chamfer, seams, material)]: the mass's surface split in the curve's coordinates.
    Every seam follows the curve (a chine) or crosses it square.

    The nose: a Snout cap; the recessed cockpit is glass sunk 9 cm (GlassC over the crown, GlassR / L down the
    shoulders) under a frame that stands at the hull's own surface: a sill along the upper chine, two bars across,
    a bar down each edge of the crown. Under the sill the Cheek (the big light plate that carries the number) and
    the Jaw. Behind the canopy: the Deck down the middle in two, a Roof each side, the Shoulder standing proud over
    the arm, the Flank, the Keel. The raised equipment spine: three stepped segments, each a Top and two Sides."""
    g, h = GAP, GAP / 2
    seams = lambda *lines, ref: HULL.seams(CURVE, *lines, ref=ref)                 # noqa: E731
    cut = lambda s, sign=0: ("across", s + sign * h)                                # noqa: E731
    above, below, wall_low, bilge = ("upper", -h), ("upper", h), ("lower", h), ("lower", -h)
    sill_top = ("upper", -0.10)
    a, c = S_SNOUT, S["canopy"]
    out = [("Snout", [], SIL, 0.14, 0.05, seams(cut(a, -1), ref=(0.2, 0.2)), "khaki"),
           ("GlassC", ridge(0, True, 0.0, -0.04), -0.09, 0.05, 0.0, seams(cut(a, 1), cut(c, -1), ("upper", -0.10), ref=("deck", 4.6)), "glass"),
           ("DeckA", ridge(0, False), SIL, 0.13, 0.05, seams(cut(c, 1), cut(S["arm"] + 0.5, -1), above, ref=("deck", 3.0)), "khaki"),
           ("DeckB", ridge(0, False), SIL - 0.03, 0.11, 0.045, seams(cut(S["arm"] + 0.5, 1), cut(S["spine"], -1), above, ref=("deck", 1.2)), "khaki")]
    for i, s in enumerate(S_BARS):
        out.append((f"Bar{i}", [], 0.0, 0.10, 0.03, seams(cut(s - 0.07), cut(s + 0.07), above, ref=(s, 0.02)), "khaki"))
    sided = [("GlassR", ridge(1, True, 0.0, -0.04), -0.09, 0.05, 0.0, seams(cut(a, 1), cut(c, -1), ("upper", -0.10), ref=("deck", 4.6)), "glass"),
             ("Rail", ridge(1, True, 0.0, -0.07) + [((n[0], n[1], n[2]), d + 0.07) for n, d in ridge(0, True)[:1]], 0.0, 0.10, 0.03, seams(cut(a, 1), cut(c, -1), above, ref=("deck", 4.6)), "khaki"),
             ("Sill", SH.band("x", 0.02), 0.0, 0.12, 0.04, seams(cut(a, 1), cut(c, -1), above, sill_top, ref=("px", tuple(float(v) for v in SIDE.px((4.6, HULL.chines(4.6, extra=-0.05)[2]))))), "khaki"),
             ("Cheek", SH.band("x", 0.02), SIL, 0.14, 0.055, seams(cut(a, 1), cut(S["cheek"], -1), below, wall_low, ref=("wall", 4.2)), "khaki"),
             ("Jaw", SH.band("x", 0.03), -0.02, 0.11, 0.045, seams(cut(a, 1), cut(S["cheek"], -1), bilge, ref=("bilge", 4.2)), "khaki"),
             ("Roof", ridge(1, False, g), -0.02, 0.10, 0.04, seams(cut(c, 1), cut(S["spine"], -1), above, ref=("deck", 2.2)), "khaki"),
             ("Shoulder", SH.band("x", 0.3), 0.10, 0.20, 0.07, seams(cut(S["cheek"], 1), cut(S["arm"], -1), below, wall_low, ref=("wall", 2.0)), "khaki"),
             ("Flank", SH.band("x", 0.3), 0.0, 0.12, 0.045, seams(cut(S["arm"], 1), cut(S["spine"], -1), below, wall_low, ref=("wall", 0.9)), "khaki"),
             ("Keel", SH.band("x", 0.3), 0.0, 0.10, 0.04, seams(cut(S["cheek"], 1), cut(S["spine"], -1), bilge, ref=("bilge", 1.6)), "khaki")]
    tail = [("T1", S["spine"], S["t1"], SIL, 0.04, 0.0), ("T2", S["t1"], S["t2"], SIL - 0.04, -0.03, -0.8), ("T3", S["t2"], None, SIL, 0.03, -2.0)]
    for name, s0, s1, top, flank, y in tail:
        ends = [cut(s0, 1)] + ([cut(s1, -1)] if s1 is not None else [])
        out.append((name + "Top", [], top, 0.12, 0.045, seams(*ends, above, ref=("deck", y)), "khaki"))
        sided.append((name + "Side", SH.band("x", 0.1), flank, 0.12, 0.045, seams(*ends, below, ref=("wall", y)), "khaki"))
    for name, keep, proud, wall, chamfer, lines, mat in sided:
        tag = name[:-1] if name == "GlassR" else name
        out.append((tag + "R", keep, proud, wall, chamfer, lines, mat))
        out.append((tag + "L", SH.mirrored(keep), proud, wall, chamfer, lines, mat))
    return out


# --- the skeleton -----------------------------------------------------------------------------------------------------
SK = BOOK["skeleton"]
HIP = tuple(float(v) for v in SIDE.world(SK["side"]["hip"]))          # (y, z) of the hip's axis
HIP_X = 1.43                          # FRONT view: the legs' centre planes stand 82 px apart
ANKLE_Z = 0.82
MARKS = {side: {k: tuple(float(v) for v in SIDE.world(p)) for k, p in SK["side"][side].items()} for side in ("L", "R")}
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
_STAND = _pose({"knee": (0.95, 3.25), "hock": (-0.55, 2.45), "ankle": (0.05, ANKLE_Z)})
# side: the SIDE view's stride (left leg planted back, right reaching forward). hero: the hero view draws the other
# leg forward. stand: the FRONT and REAR views stand square.
POSES = {"side": {"L": _FIT["L"][0], "R": _FIT["R"][0]}, "hero": {"L": _FIT["R"][0], "R": _FIT["L"][0]}, "stand": {"L": _STAND[0], "R": _STAND[0]}}
VIEW_POSE = {"side": "side", "hero": "hero", "front": "stand", "rear": "stand"}

SHOULDER = (1.62, 2.0, 5.35)          # the right arm's shoulder pin
ARM = {"links": (0.82, 1.0), "angles": (-25.0, 96.0)}        # folded: the upper arm hangs back, the forearm lies forward along the flank
LASER = {"y": 3.3, "x": 0.56, "toe": (8.0, -5.0)}             # under the chest; each emitter's traverse as posed (right, left): independent
BANKS = [{"y": -0.18, "cols": 4, "rows": 2, "lift": 0.0}, {"y": -1.5, "cols": 3, "rows": 2, "lift": 0.1}]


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


def solve_cameras():
    """The hero camera, solved (camsolve) from the hero view's marks against the hero pose's joints. Writes
    raptor_cameras.json."""
    import camsolve
    view = SK["views"]["hero"]
    cam = camsolve.solve({k: list(v) for k, v in joints("hero").items()}, view["joints"], view["box"], model="auto", unit=1024, height_px=view["ground"] - view["top"])
    (HERE / "raptor_cameras.json").write_text(json.dumps({"hero": cam}, indent=1), encoding="utf-8")
    return {"hero": cam}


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
                     [(0.0, 0.40, 0.50, 0.46, 5.0), (0.3, 0.44, 0.62, 0.50, 5.0), (0.8, 0.38, 0.50, 0.40, 5.0), (1.0, 0.30, 0.36, 0.30, 5.0)]),
           "shin": (SH.bow(knee + 0.12 * d(knee, hock), hock - 0.02 * d(knee, hock), -0.06 * f(knee, hock), 10),
                    [(0.0, 0.26, 0.28, 0.30, 5.0), (0.3, 0.33, 0.36, 0.46, 5.0), (0.75, 0.30, 0.32, 0.40, 5.0), (1.0, 0.24, 0.26, 0.28, 5.0)]),
           "cannon": (SH.bow(hock + 0.2 * d(hock, ank), ank - 0.3 * d(hock, ank), 0.03 * f(hock, ank), 8),
                      [(0.0, 0.22, 0.26, 0.22, 5.0), (0.4, 0.24, 0.30, 0.20, 5.0), (1.0, 0.18, 0.22, 0.16, 5.0)])}
    return out


if __name__ == "__main__":
    import camsolve
    print("K", round(K, 2), "px/m; hip (y, z)", [round(v, 2) for v in HIP], "curve length", round(CURVE.length, 2), "S", {k: round(v, 2) for k, v in S.items()})
    for side in ("L", "R"):
        print(f"LEG {side}: marked links", [round(v, 2) for v in DG.lengths(MARKS[side])], "fit angles", [round(v, 1) for v in _FIT[side][0]], "misses m (knee, hock, ankle)", [round(v, 2) for v in _FIT[side][1]])
    print("STAND angles", [round(v, 1) for v in _STAND[0]], "misses", [round(v, 2) for v in _STAND[1]])
    for tag, cam in solve_cameras().items():
        print(*camsolve.report(tag, cam), sep=chr(10))
        for k, (du, dv) in cam["residuals"].items():
            print(f"    {k:11s} {du:+6.1f} {dv:+6.1f}")
