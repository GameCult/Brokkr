"""BASTION's numbers (sheet 36), second pass: the hull as hard plates, each authored by its faces. Plain Python.

The first pass built the carapace as one soft cage and it read as a smooth dome. The concept draws an angular,
layered hull: every plate has a faceted silhouette, so every plate here is HARD (KINDS; mech-lessons-2026-12-03) and
is written as the flat faces that bound it (massing.corners finds its corners), not as a cage to be subdivided.
Nothing on this hull is soft: the round forms are turned machinery (the turret ring, the hip bearings).

World metres: x right, y forward, z up, the origin on the ground under the turret ring. Plates are authored on the
mech's right (x >= 0) and mirrored. The numbers are read off the elevations and the plan at their cameras
(bastion_cameras.json: 1.1 to 1.4 px rms, 0.057 to 0.072 m a pixel), by hand, to about 2 px (0.12 m); depth where one
view alone shows a face is my own choice of plane, not a fit.

A face is ("at", point, normal) or ("by", a, b, c, out): three points and the side that is outside. A plate is
{"faces": [...]} or {"points": [...]} (corners given outright), "mirror" for one solid across the centre line,
"mat", "bevel" and "clad": whether the detail plating pass panels its facets."""
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
RING = (0.0, 0.0, 7.86)       # the turret ring's centre on the deck
RING_R = 1.95
P, P2, CORE = "olive", "olive_light", "gunmetal"


def at(point, normal):
    return ("at", tuple(point), tuple(normal))


def by(a, b, c, out):
    return ("by", tuple(a), tuple(b), tuple(c), tuple(out))


def _unit(v):
    k = math.sqrt(sum(c * c for c in v))
    return tuple(c / k for c in v)


LEAN = 0.38      # how far a pod's flank leans in a metre of height (the front view: 5.04 m out at the rim, 4.1 at the shoulder)


def _side_x(y, z, d):
    """x on a face x + 0.07 y + LEAN z = d."""
    return d - 0.07 * y - LEAN * z


# --- the cheek pod: the front quarter of the carapace, over a front leg ----------------------------------------------------
A1, B1, A2 = (2.4, 5.5, 5.25), (4.72, 4.0, 5.25), (2.38, 5.2, 6.2)
C_FRONT = by(A1, B1, A2, (0.5, 1.0, 0.2))
C_SIDE_N = (1.0, 0.07, LEAN)
C_SIDE_AT = (5.03, 0.9, 4.8)
C_SIDE_D = 5.03 + 0.07 * 0.9 + LEAN * 4.8
_U = _unit((0.72, 0.69, 0.0))
_FN = _unit((1.425, 2.204, 0.0))          # the front face's normal, level
_SIDE_IN = lambda by_m: tuple(c - n * by_m for c, n in zip(C_SIDE_AT, _unit(C_SIDE_N)))     # noqa: E731
_FRONT_IN = lambda by_m, z: (A1[0] - _FN[0] * by_m, A1[1] - _FN[1] * by_m, z)              # noqa: E731

CHEEK = {"faces": [C_FRONT, at(_SIDE_IN(0.1), C_SIDE_N), at((4.2, 0.9, 6.95), (0.3, 0.08, 1.0)), at(A2, (0.12, 0.4, 1.0)), at((0, 0, 5.25), (0, 0, -1)),
                   at((0, 0.9, 0), (0, -1, 0)), at((2.38, 0, 0), (-1, 0, 0)), at(tuple(2.85 * c for c in _U), tuple(-c for c in _U))],
         "mat": P, "bevel": 0.04, "clad": True}
CHEEK_TRAY = {"faces": [at(_FRONT_IN(0.28, 5.0), (_FN[0], _FN[1], 0.0)), at(_FRONT_IN(1.3, 5.0), (-_FN[0], -_FN[1], 0.0)), at((0, 0, 4.9), (0, 0, -1)), at((0, 0, 5.3), (0, 0, 1)),
                        at((2.5, 0, 0), (-1, 0, 0)), at(_SIDE_IN(0.3), C_SIDE_N)], "mat": CORE, "bevel": 0.0, "clad": False}
CHEEK_LIP = {"faces": [at(_FRONT_IN(0.0, 5.0), (_FN[0], _FN[1], 0.0)), at(_FRONT_IN(0.16, 5.0), (-_FN[0], -_FN[1], 0.0)), at((0, 0, 4.84), (0, 0, -1)), at((0, 0, 4.99), (0, 0, 1)),
                       at((2.45, 0, 0), (-1, 0, 0)), at(_SIDE_IN(0.1), C_SIDE_N)], "mat": P2, "bevel": 0.02, "clad": False}
LAMP = {"at": ((A1[0] + B1[0]) / 2 - 0.3 * _FN[0], (A1[1] + B1[1]) / 2 - 0.3 * _FN[1], 5.12), "normal": (_FN[0], _FN[1], 0.0)}
# the skirt under the pod's flank: the plate that carries the 03, hanging below the pod, standing 0.1 proud of its side
_SKIRT_YZ = [(4.0, 5.3), (3.62, 4.9), (1.35, 4.35), (0.9, 4.8), (0.9, 6.5), (3.8, 6.2)]
_sn = _unit(C_SIDE_N)
SKIRT = {"points": [(_side_x(y, z, C_SIDE_D), y, z) for y, z in _SKIRT_YZ] + [(_side_x(y, z, C_SIDE_D) - 0.32 * _sn[0], y - 0.32 * _sn[1], z - 0.32 * _sn[2]) for y, z in _SKIRT_YZ],
         "mat": P, "bevel": 0.035, "clad": False}
NUMERAL = {"at": (_side_x(2.15, 5.6, C_SIDE_D), 2.15, 5.6), "normal": _sn, "text": "03", "height": 0.78}

# --- the rear quarter pod, over a rear hip -----------------------------------------------------------------------------------
_V = _unit((0.75, -0.66, 0.0))
QUARTER = {"faces": [at((5.0, -1.4, 5.5), (1.0, -0.1, 0.4)), at((4.45, -3.7, 5.7), (0.904, -0.427, 0.4)), at((3.2, -4.9, 5.85), (0.351, -0.936, 0.35)),
                     at((4.2, -2.6, 6.95), (0.28, -0.1, 1.0)), at((0, -1.35, 5.5), (0, -0.12, -1.0)), at((0, -1.4, 0), (0, 1, 0)), at((1.75, 0, 0), (-1, 0, 0)),
                     at(tuple(2.85 * c for c in _V), tuple(-c for c in _V))], "mat": P, "bevel": 0.04, "clad": True}

# --- the flank between them: the magazine's compartment, its roof and sill ---------------------------------------------------
MAG = dict(y0=-1.2, y1=0.75, z0=5.57, z1=6.74, face=4.95, depth=1.25)
FLANK_ROOF = {"faces": [at((4.3, 0, 7.05), (0.3, 0, 1.0)), at((4.7, 0, 0), (1, 0, 0.25)), at((0, 0, 6.88), (0, 0, -1)), at((0, 0.85, 0), (0, 1, 0)), at((0, -1.3, 0), (0, -1, 0)),
                        at((2.8, 0, 0), (-1, 0, 0))], "mat": P2, "bevel": 0.03, "clad": True}
FLANK_SILL = {"faces": [at((4.98, 0, 0), (1, 0, 0.12)), at((3.9, 0, 0), (-1, 0, 0)), at((0, 0, 5.12), (0, 0, -1)), at((0, 0, 5.45), (0, 0, 1)), at((0, 0.85, 0), (0, 1, 0)),
                        at((0, -1.3, 0), (0, -1, 0))], "mat": P, "bevel": 0.03, "clad": False}

# --- the head: brow over the visor's recess, chin under it ---------------------------------------------------------------------
BROW = {"points": [(0, 6.3, 5.58), (1.05, 6.25, 5.72), (2.0, 5.72, 5.76), (2.28, 4.95, 5.8), (0, 6.14, 6.12), (1.0, 6.1, 6.14), (1.92, 5.6, 6.16), (2.2, 4.95, 6.2),
                   (0, 3.25, 7.0), (2.05, 3.25, 7.0), (0, 3.25, 6.2), (2.28, 3.25, 6.2)], "mirror": True, "mat": P, "bevel": 0.04, "clad": True}
VISOR = dict(z0=5.2, z1=5.78, front=5.45, half=1.0, wing=(2.05, 4.85), back=4.2, glass=(5.3, 5.64))
SILL = {"faces": [at((4.98, 0, 0), (1, 0, 0.12)), at((3.9, 0, 0), (-1, 0, 0)), at((0, 0, 5.12), (0, 0, -1)), at((0, 0, 5.45), (0, 0, 1)), at((0, 0.85, 0), (0, 1, 0)),
                        at((0, -1.3, 0), (0, -1, 0))], "mat": P, "bevel": 0.03, "clad": False}

# --- the head: brow over the visor's recess, chin under it ---------------------------------------------------------------------
BROW = {"points": [(0, 6.3, 5.58), (1.05, 6.25, 5.72), (2.0, 5.72, 5.76), (2.28, 4.95, 5.8), (0, 6.14, 6.12), (1.0, 6.1, 6.14), (1.92, 5.6, 6.16), (2.2, 4.95, 6.2),
                   (0, 3.25, 7.0), (2.05, 3.25, 7.0), (0, 3.25, 6.2), (2.28, 3.25, 6.2)], "mirror": True, "mat": P, "bevel": 0.04, "clad": True}
VISOR = dict(z0=5.2, z1=5.78, front=5.45, half=1.0, wing=(2.05, 4.85), back=4.2, glass=(5.3, 5.64))
CHIN = {"points": [(0, 5.78, 5.2), (1.0, 5.78, 5.2), (2.1, 5.15, 5.2), (2.3, 4.3, 5.2), (0, 5.45, 3.95), (0.85, 5.45, 3.95), (1.75, 4.95, 3.98), (1.95, 4.3, 4.0),
                   (2.3, 3.5, 5.2), (1.95, 3.5, 3.95)], "mirror": True, "mat": P, "bevel": 0.04, "clad": True}
SILL = {"points": [(0, 5.9, 5.2), (1.05, 5.9, 5.2), (2.2, 5.22, 5.2), (0, 5.84, 5.3), (1.02, 5.84, 5.3), (2.14, 5.18, 5.3), (0, 5.3, 5.2), (2.0, 4.9, 5.2), (0, 5.3, 5.3), (2.0, 4.9, 5.3)],
        "mirror": True, "mat": P2, "bevel": 0.02, "clad": False}
JAW = {"points": [(1.2, 5.3, 3.97), (1.2, 3.7, 3.97), (1.0, 5.12, 3.3), (1.0, 3.85, 3.3)], "mirror": True, "mat": P2, "bevel": 0.03, "clad": False}
EMBLEM = {"at": (0.0, 5.45 + (4.72 - 3.95) * 0.33 / 1.25, 4.72), "normal": (0.0, 1.25, -0.33), "height": 0.62}

# --- the deck: a faceted collar round the turret ring, a plate behind it ---------------------------------------------------------
COLLAR = [(2.55, 7.05), (3.78, 7.05), (3.25, 7.6), (2.55, 7.6)]      # (radius, z) turned in eight flats, one facing forward
TAIL = {"points": [(1.72, -2.75, 7.5), (1.72, -5.0, 7.3), (1.72, -2.75, 7.15), (1.72, -5.0, 7.0)], "mirror": True, "mat": P2, "bevel": 0.03, "clad": True}

# --- under the plates: the dark core they stand on, and the belly ---------------------------------------------------------------
CORE_UP = {"points": [(0, 5.3, 5.3), (2.2, 5.0, 5.3), (4.3, 3.6, 5.3), (4.5, 0.9, 5.2), (4.5, -1.4, 5.4), (4.3, -2.8, 5.6), (3.6, -4.4, 5.8), (2.2, -5.0, 5.9), (0, -5.0, 5.9),
                      (0, 3.4, 6.8), (2.2, 3.4, 6.8), (4.0, 3.0, 6.6), (4.2, 0.9, 6.8), (4.2, -1.4, 6.8), (3.9, -2.8, 6.8), (3.2, -4.2, 6.8), (0, -4.6, 6.9),
                      (2.6, 2.6, 7.3), (2.6, -2.6, 7.3), (0, 3.4, 7.0)], "mirror": True, "mat": CORE, "bevel": 0.0, "clad": False}
BELLY = {"points": [(2.3, 4.7, 5.3), (2.3, -4.9, 5.9), (1.7, 4.0, 3.6), (1.8, 2.2, 3.3), (1.8, -2.6, 3.35), (1.5, -4.6, 4.0), (1.2, 4.9, 3.7)], "mirror": True, "mat": CORE, "bevel": 0.03, "clad": False}
BELLY_SIDE = {"points": [(2.1, 2.2, 3.9), (2.1, -2.4, 3.95), (2.45, 2.0, 4.1), (2.45, -2.2, 4.15), (2.45, 2.0, 4.85), (2.45, -2.2, 4.9), (2.25, 2.2, 5.1), (2.25, -2.4, 5.15), (1.8, 2.2, 3.9), (1.8, -2.4, 5.15)],
              "mat": P2, "bevel": 0.03, "clad": True}

# name, plate, one a side? - the order is the build's. Every plate is hard: the concept draws each with a faceted outline.
PLATES = [("Hull.Brow", BROW, False), ("Hull.Chin", CHIN, False), ("Hull.Sill", SILL, False), ("Hull.Jaw", JAW, False), ("Hull.Cheek", CHEEK, True), ("Hull.Skirt", SKIRT, True),
          ("Hull.CheekLip", CHEEK_LIP, True), ("Hull.Quarter", QUARTER, True), ("Hull.FlankRoof", FLANK_ROOF, True), ("Hull.FlankSill", FLANK_SILL, True), ("Hull.Tail", TAIL, False),
          ("Hull.BellySide", BELLY_SIDE, True)]
DARK = [("Core.upper", CORE_UP, False), ("Core.belly", BELLY, False), ("Core.cheek_tray", CHEEK_TRAY, True)]
KINDS = {name: "hard" for name, _, _ in PLATES}
KINDS.update({"Hull.Collar": "hard", "Cooling.hood": "hard", "Thigh.guard": "hard", "Shin.guard": "hard", "Turret.housing": "hard"})
INTERCEPTORS = [(3.55, 4.0), (3.5, 1.7), (3.9, -0.3), (3.6, -3.3)]       # plan places on the right; mirrored: eight round the perimeter (the prompt)


def cameras():
    return json.loads((HERE / "bastion_cameras.json").read_text(encoding="utf-8"))
