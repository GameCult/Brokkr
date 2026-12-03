"""KESTREL as numbers: the side view's scale and camera, the traced profile, the torso's mass, the curve's own
coordinates and the plates cut in them, the skeleton, the limbs' spines. Plain Python and numpy; no Blender.
kestrel_body.py builds from it; kestrel_sheets.py draws it on the sheet.

World: x to the mech's right, y forward, z up, metres, origin on the ground under the hips' middle. The torso's
frame is the world's.

The character is ONE curve (ruling kestrel-curved-torso-profile): the side view's line from the beak's low tip up
the forehead, over the back along the cooling pods, to the tail. kestrel_trace.py takes it off the sheet's SIDE
view by mask (concepts.json "side"); nothing here redraws it.

  side_camera()            the SIDE view's camera, as camsolve's dict: the sheet draws that view square-on from far
                           off, so it is set, not solved: looking along +x (the mech's left side, its nose to the
                           image's left), K pixels a metre, the hips' middle on (hip_u, ground)
  profile() / MASS_INSET   the closed side profile (y, z): curve, rear block, belly; the mass is that, 0.05 m inside
  torso()                  the mass's cage: vertical sections of the profile, each a superellipse between the
                           profile's top and bottom at that station, as wide as WIDTH says
  Curve                    the character line's own coordinates: s metres along it from the beak's tip, d metres
                           inside it. along(s0, s1, d) is the line d inside the curve (a seam that FOLLOWS it);
                           across(s) is the straight line square to it at s (a seam that CROSSES it). Both are
                           the sheet's pixels: massing.Curtain cuts a plate's edge on them at the side camera.
  plates()                 every torso plate as a cell of those coordinates: [s0, s1] x [d0, d1] and a side of x.
                           No plate edge is drawn any other way, so no plate can break the curve.
  JOINTS, limbs            the skeleton and the legs' and arms' spines (curves through a forward knee)
  tube()                   a closed loft along a curved spine, for the limbs' masses"""
import json
import math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
BOOK = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["kestrel"]
SIDE = BOOK["side"]
K, U0, GROUND = SIDE["k"], SIDE["hip_u"], SIDE["ground"]
MASS_INSET = 0.05
STATIONS = 46


def side_px(yz):
    yz = np.asarray(yz, float)
    return np.stack([U0 - K * yz[..., 0], GROUND - K * yz[..., 1]], -1)


def side_world(px):
    px = np.asarray(px, float)
    return np.stack([(U0 - px[..., 0]) / K, (GROUND - px[..., 1]) / K], -1)


def side_camera(distance=400.0):
    return {"C": [-distance, 0.0, 0.0], "R": [[0.0, -1.0, 0.0], [0.0, 0.0, 1.0], [-1.0, 0.0, 0.0]], "f": K * distance, "c": [U0, GROUND], "box": list(SIDE["box"]), "unit": 1024,
            "azimuth": 90.0, "elevation": 0.0, "distance": distance, "model": "set", "rms": None, "twist": 0.0}


def flat_camera(tag, distance=400.0):
    """The FRONT or REAR view's camera, set as the side's is: square-on from far off, K pixels a metre, the hips'
    middle on the view's centre column, the soles on its ground row."""
    u0, ground, sign = FLAT[tag]
    return {"C": [0.0, sign * distance, 0.0], "R": [[-sign * 1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, sign * 1.0, 0.0]], "f": K * distance, "c": [u0, ground], "box": list(BOOK["flat"][tag]), "unit": 1024,
            "azimuth": 0.0 if sign > 0 else 180.0, "elevation": 0.0, "distance": distance, "model": "set", "rms": None, "twist": 0.0}


FLAT = {"front": (607.0, 320.0, 1), "rear": (780.5, 320.0, -1)}       # the centre column, the ground row, the side of the mech the camera stands on


def cameras():
    """{"hero": solved (camsolve; kestrel_cameras.json), "side", "front", "rear": set}."""
    out = {"hero": json.loads((HERE / "kestrel_cameras.json").read_text(encoding="utf-8"))["hero"]} if (HERE / "kestrel_cameras.json").exists() else {}
    out.update(side=side_camera(), front=flat_camera("front"), rear=flat_camera("rear"))
    return out


def _resample(p, step):
    p = np.asarray(p, float)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    t = np.arange(0, d[-1] + 1e-9, step)
    return np.stack([np.interp(t, d, p[:, k]) for k in range(2)], 1)


def profile(inset=0.0):
    """The closed side profile, (y, z) metres, from the beak's tip: up the curve to the tail, down the rear block,
    back along the belly. `inset` moves it inside itself."""
    p = np.vstack([side_world(SIDE["curve"]), side_world(SIDE["rear"])[1:], side_world(SIDE["belly"])[1:-1]])
    if inset:
        q = _resample(np.vstack([p, p[:1]]), 0.05)[:-1]
        t = np.roll(q, -3, 0) - np.roll(q, 3, 0)
        t /= np.linalg.norm(t, axis=1)[:, None]
        p = q + inset * np.stack([-t[:, 1], t[:, 0]], 1)        # the inside is on the left of the travel
    return p


def span(poly, y):
    """(bottom, top) z of a closed (y, z) polygon at a station y."""
    a, b = poly, np.roll(poly, -1, 0)
    hit = (a[:, 0] - y) * (b[:, 0] - y) <= 0
    hit &= a[:, 0] != b[:, 0]
    z = a[hit, 1] + (b[hit, 1] - a[hit, 1]) * (y - a[hit, 0]) / (b[hit, 0] - a[hit, 0])
    return float(z.min()), float(z.max())


# The mass's sections, by station y: the chine's half-width (the hull's widest), the deck's (the flat back the pods
# lie on; down the forehead it narrows to the ridge), the keel's. Widths from the FRONT and REAR views: the hull
# spans 84 px there (2.8 m) at the shoulders and comes to a blade at the beak.
WIDTH = [(-2.10, 1.00, 0.80, 0.70), (-1.70, 1.22, 1.02, 0.85), (-1.20, 1.36, 1.14, 0.90), (-0.60, 1.42, 1.18, 0.85), (0.00, 1.42, 1.18, 0.75), (0.50, 1.36, 1.10, 0.60),
         (1.00, 1.10, 0.80, 0.42), (1.50, 0.78, 0.56, 0.20), (2.00, 0.44, 0.34, 0.06), (2.45, 0.16, 0.12, 0.03)]
D_DECK, D_KEEL = 0.33, 0.30               # the upper chine lies this far inside the curve, the lower this far inside the belly
PER = 3                                   # points a facet of the section
N = 10 * PER                              # points round a section
_POLY = {}


def _pow(v, p):
    return math.copysign(abs(v) ** (2.0 / p), v)


def inside(extra=0.0):
    """The closed profile `extra` inside the mass's own (cached)."""
    key = round(MASS_INSET + extra, 4)
    if key not in _POLY:
        _POLY[key] = profile(key)
    return _POLY[key]


def _chines(y, extra=0.0, base=0.0):
    """(bottom, lower chine, upper chine, top) z of the mass's section at a station. The upper chine lies D_DECK
    inside the top line, measured square to it (so further below it where the line is steep: down the forehead);
    the lower D_KEEL inside the bottom line. `base` insets the whole section (the core); `extra` moves the chines
    alone (a seam's gap)."""
    poly = inside(base)
    y0, y1 = poly[:, 0].min() + 0.012, poly[:, 0].max() - 0.012
    y = min(max(y, y0), y1)
    zb, zt = span(poly, y)
    (b0, t0), (b1, t1) = span(poly, max(y - 0.12, y0)), span(poly, min(y + 0.12, y1))
    run = max(min(y + 0.12, y1) - max(y - 0.12, y0), 1e-6)
    steep = lambda dz: min(math.hypot(1.0, dz / run), 2.4) if y > -1.2 else 1.0             # behind the tail the top line falls off a step  # noqa: E731
    h = zt - zb
    zu = zt - min((D_DECK + extra) * steep(t1 - t0), 0.36 * h + extra)                       # never more than a share of a thin section: the beak
    zl = zb + min((D_KEEL + extra) * steep(b1 - b0), 0.26 * h + extra)
    return zb, zl, zu, zt


_TABLE = {}


def chines(y, extra=0.0, base=0.0):
    """_chines, its two chines smoothed along the hull (a Hann window of 0.5 m on their shares of the section's
    height): the chines are lines of the hull and must run fair."""
    key = (round(extra, 4), round(base, 4))
    if key not in _TABLE:
        poly = inside(base)
        ys = np.arange(poly[:, 0].min() + 0.012, poly[:, 0].max() - 0.012, 0.02)
        raw = np.array([_chines(v, extra, base) for v in ys])
        h = np.maximum(raw[:, 3] - raw[:, 0], 1e-6)
        w = np.hanning(27)
        fair = lambda f: np.convolve(np.pad(f, 13, mode="edge"), w / w.sum(), "valid")      # noqa: E731
        _TABLE[key] = (ys, raw[:, 0], raw[:, 0] + h * fair((raw[:, 1] - raw[:, 0]) / h), raw[:, 3] - h * fair((raw[:, 3] - raw[:, 2]) / h), raw[:, 3])
    ys, zb, zl, zu, zt = _TABLE[key]
    return tuple(float(np.interp(y, ys, c)) for c in (zb, zl, zu, zt))


def section(y):
    t = np.array(WIDTH)
    return tuple(float(np.interp(y, t[:, 0], t[:, k])) for k in range(1, 4))


def ring(y, base=0.0, narrow=0.0):
    """A section of the mass: a ten-sided figure, flat deck, sloped shoulder, upright wall, sloped bilge, flat
    keel, mirrored. Its corners are the chines: lines that run the hull's length and follow the curve."""
    hw, wd, wk = (max(v - narrow, 0.02) for v in section(y))
    zb, zl, zu, zt = chines(y, base=base)
    corners = [(0.0, zb), (wk, zb), (hw, zl), (hw, zu), (wd, zt), (0.0, zt)]
    half = []
    for (x0, z0), (x1, z1) in zip(corners, corners[1:]):
        half += [(x0 + (x1 - x0) * i / PER, z0 + (z1 - z0) * i / PER) for i in range(PER)]
    half.append(corners[-1])
    return [(x, y, z) for x, z in half] + [(-x, y, z) for x, z in half[-2:0:-1]]


def torso(base=0.0, stations=STATIONS, narrow=0.0):
    """(points, faces) of the torso's mass: the profile MASS_INSET inside the trace, cut into vertical sections
    from the tail's end to the beak's front, closer together toward both ends, closed by a fan at each. `base` and
    `narrow` build it smaller: the core under the plates."""
    poly = inside(base)
    n = N
    y0, y1 = poly[:, 0].min() + 0.012, poly[:, 0].max() - 0.012
    ys = [y0 + (y1 - y0) * 0.5 * (1 - math.cos(math.pi * i / (stations - 1))) for i in range(stations)]
    pts, faces = [], []
    for y in ys:
        pts += ring(y, base, narrow)
    for k in range(stations - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, (k + 1) * n + i, (k + 1) * n + j, k * n + j))
    for k, y in ((0, y0 - 0.012), (stations - 1, y1 + 0.012)):
        zb, zt = span(poly, ys[k])
        pts.append((0.0, y, 0.5 * (zb + zt)))
        c = len(pts) - 1
        for i in range(n):
            j = (i + 1) % n
            faces.append((c, k * n + i, k * n + j) if k == 0 else (c, k * n + j, k * n + i))
    return np.array(pts), faces


def chine_line(which, y0=-1.9, y1=2.3, extra=0.0, step=0.1):
    """A chine as the side view draws it, in the sheet's pixels: "upper" or "lower", from station y0 to y1;
    `extra` moves it further inside the hull (a seam's gap)."""
    k = 2 if which == "upper" else 1
    ys = np.arange(y1, y0 - 1e-9, -step)
    return side_px([(y, chines(y, extra)[k]) for y in ys])


class Curve:
    """The character line and its own coordinates. s: metres along it from the beak's low tip; d: metres inside it,
    square to it. The direction square to it is taken from the line smoothed over SPAN metres, so seams across a
    bend do not fan to a point inside the hull."""
    SPAN = 0.45

    def __init__(self):
        p = _resample(side_world(SIDE["curve"]), 0.02)
        self.p = p
        self.s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
        self.length = float(self.s[-1])
        w = int(self.SPAN / 0.02)
        pad = np.vstack([2 * p[0] - p[w:0:-1], p, 2 * p[-1] - p[-2:-w - 2:-1]])
        ker = np.hanning(2 * w + 1)
        sm = np.stack([np.convolve(pad[:, k], ker / ker.sum(), "valid") for k in range(2)], 1)
        t = np.gradient(sm, axis=0)
        t /= np.linalg.norm(t, axis=1)[:, None]
        self.n = np.stack([-t[:, 1], t[:, 0]], 1)        # inward: on the left of the travel

    def at(self, s, d=0.0):
        """(y, z) of the point s along and d inside. s may run past either end: the line goes on straight."""
        s = np.asarray(s, float)
        sc = np.clip(s, 0, self.length)
        y, z = np.interp(sc, self.s, self.p[:, 0]), np.interp(sc, self.s, self.p[:, 1])
        ny, nz = np.interp(sc, self.s, self.n[:, 0]), np.interp(sc, self.s, self.n[:, 1])
        over = s - sc
        return np.stack([y + d * ny + over * nz, z + d * nz - over * ny], -1)       # the tangent is the normal turned back

    def where(self, px):
        """s of the curve's point nearest a pixel of the sheet."""
        q = side_world(px)
        return float(self.s[np.linalg.norm(self.p - q, axis=1).argmin()])

    def along(self, s0, s1, d, step=0.12):
        """The line d inside the curve from s0 to s1, in the sheet's pixels: a seam that follows the curve."""
        return side_px(self.at(np.arange(s0, s1 + 1e-9, step), d))

    def across(self, s, like=None, d0=-0.4, d1=1.6):
        """The straight line square to the curve at s, in the sheet's pixels: a seam that crosses it. Beside a
        corner of the curve (the beak's end, the fin's tip) "square" is taken `like` metres along instead, where
        the curve runs straight again: the seam stays parallel to its neighbours."""
        a = self.at(s)
        n = self.at(s if like is None else like, 1.0) - self.at(s if like is None else like)
        return side_px(np.stack([a + d0 * n, a + d1 * n]))

    def frame(self, s, d=0.0, x=0.0):
        """4x4 rows of a frame on the curve at (s, d), `x` off the middle: its x the world's, its y along the curve
        toward the beak, its z out of the hull, square to the curve."""
        sc = float(np.clip(s, 0, self.length))
        n = np.array([np.interp(sc, self.s, self.n[:, 0]), np.interp(sc, self.s, self.n[:, 1])])
        n /= np.linalg.norm(n)
        y, z = self.at(s, d)
        return [[1.0, 0.0, 0.0, x], [0.0, -n[1], -n[0], float(y)], [0.0, n[0], -n[1], float(z)], [0.0, 0.0, 0.0, 1.0]]

    def px(self, s, d=0.0):
        return tuple(float(v) for v in side_px(self.at(s, d)))


CURVE = Curve()
GAP = 0.035                 # between neighbours, metres, split evenly


def cell(s0=None, s1=None, d0=None, d1=None):
    """The seams of a cell of the curve's coordinates, as [(line in pixels, a pixel on the kept side)]. A bound left
    None is open: the cell runs to the mass's end that way."""
    c = CURVE
    a, b = (-0.6 if s0 is None else s0), (c.length + 0.9 if s1 is None else s1)
    sm = 0.5 * (max(a, 0.0) + min(b, c.length))
    dm = 0.5 * ((d0 or 0.0) + d1) if d1 is not None else (d0 or 0.0) + 0.25
    ref, lines = c.px(sm, dm), []
    for d in (d0, d1):
        if d:
            lines.append((c.along(a - 0.5, b + 0.5, d).tolist(), ref))
    for s in (s0, s1):
        if s is not None:
            lines.append((c.across(s).tolist(), ref))
    return lines


def band(axis, lo=None, hi=None):
    n = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}[axis]
    out = []
    if hi is not None:
        out.append((n, hi))
    if lo is not None:
        out.append((tuple(-c for c in n), -lo))
    return out


def mirrored(keep):
    return [((-n[0], n[1], n[2]), d) for n, d in keep]


# --- the plates, in the curve's coordinates -------------------------------------------------------------------------
# Landmarks along the curve (s, metres from the beak's low tip): the blunt end's upper corner 0.74, the fin's leading
# tip 2.1, over the shoulder 3.9, the crest 4.86, the tail 5.84.
S_END, S_FIN, S_SHOULDER, S_POD, S_BLOCK, S_COWL = 0.80, 2.10, 2.85, 3.27, 4.20, 4.54
RIDGE = 0.50                                        # the centre strip's half-width over the back
TAPER = 0.33                                        # and how fast it narrows down the forehead, metres a metre of y
Y_POD = float(CURVE.at(S_POD)[0])                   # where the taper begins: the station of the fin's rear seam
SILHOUETTE = MASS_INSET                             # a plate lifted by this stands on the traced line


def ridge(side, taper, gap=0.0):
    """Half-spaces keeping the centre strip (side 0: both edges) or what lies outboard of it on a side (1 the
    mech's right, -1 its left). `taper`: the strip's narrowing edge down the forehead, else its straight edge over
    the back. The strip is |x| <= RIDGE over the back and |x| <= RIDGE - TAPER (y - Y_POD) before Y_POD."""
    n, d = ((1.0, TAPER, 0.0), RIDGE + TAPER * Y_POD) if taper else ((1.0, 0.0, 0.0), RIDGE)
    if side == 0:
        return [(n, d - gap / 2), ((-n[0], n[1], n[2]), d - gap / 2)]
    return [((-side * n[0], -n[1], -n[2]), -(d + gap / 2))]


def seams(*lines, ref):
    """[(line in pixels, a pixel on the kept side)]: ("across", s) crosses the curve square; ("upper", extra) and
    ("lower", extra) are the chines, which follow it. `ref` is a point inside the plate: (s, d) in the curve's
    coordinates, or ("deck" | "wall" | "bilge", y): the middle of that facet of the section at a station."""
    c, out = CURVE, []
    if isinstance(ref[0], str):
        zb, zl, zu, zt = chines(ref[1])
        pixel = tuple(float(v) for v in side_px((ref[1], {"deck": 0.5 * (zu + zt), "wall": 0.5 * (zl + zu), "bilge": 0.5 * (zb + zl)}[ref[0]])))
    else:
        pixel = c.px(*ref)
    for line in lines:
        px = c.along(*line[1:]) if line[0] == "along" else c.across(*line[1:]) if line[0] == "across" else chine_line(line[0], extra=line[1])
        out.append((px.tolist(), pixel))
    return out


def torso_plates():
    """[(name, keep, proud, wall, chamfer, seams)]: the mass's surface split in the curve's coordinates. Every
    seam either follows the curve (a line a fixed depth inside it) or crosses it square; the centre strip's edges
    are lines of constant x over the back, which the side view draws as the curve itself. A plate on the
    silhouette (the pods, the bill, the jaw, the tip, the rear block) is lifted SILHOUETTE and so stands on the
    traced line; the plates between them stand at their own depths.

    Down the middle: Nose (the forehead's strip), Brow, Spine; behind the Spine the back is open to the core (the
    rear view's dark spine between the pods). A side: Bill (the forehead's edge), Cheek (sunk between the Bill and
    the Jaw), Jaw, Temple, the pod in three (Fin, Pod, Cowl), Shoulder (the housing the drum comes out of) and
    Block (the rear block). One Tip closes the beak's blunt end, both sides."""
    g, h, S = GAP, GAP / 2, SILHOUETTE
    top = lambda a, b, d: ("along", a, b, d)                                                  # noqa: E731
    end = lambda sign: ("across", S_END + sign * h, 1.3)             # the beak's end: square to the forehead    # noqa: E731
    fin = lambda sign: ("across", S_FIN + sign * h, 2.75)            # the fin's tip: square to the back         # noqa: E731
    cut = lambda s, sign: ("across", s + sign * h)                                             # noqa: E731
    deck, wall_up, wall_low, bilge = ("upper", -h), ("upper", h), ("lower", h), ("lower", -h)   # each side of the two chines
    out = [("Tip", [], S, 0.14, 0.05, seams(end(-1), ref=(0.3, 0.2))),
           ("Nose", ridge(0, True), -0.01, 0.12, 0.04, seams(end(1), fin(-1), deck, ref=("deck", 2.05))),
           ("Brow", ridge(0, True), -0.10, 0.10, 0.04, seams(fin(1), cut(S_POD, -1), deck, ref=("deck", 1.4))),
           ("Spine", ridge(0, False), -0.20, 0.10, 0.04, seams(cut(S_POD, 1), cut(S_COWL, -1), deck, ref=("deck", 0.4)))]
    sided = [("Bill", ridge(1, True, g), S, 0.13, 0.05, seams(end(1), fin(-1), deck, ref=("deck", 2.05))),
             ("Cheek", band("x", 0.02), -0.03, 0.10, 0.04, seams(end(1), fin(-1), wall_up, wall_low, ref=("wall", 1.9))),
             ("Jaw", band("x", 0.03), S, 0.14, 0.06, seams(end(1), fin(-1), bilge, ref=("bilge", 1.7))),
             ("Fin", ridge(1, True, g), S, 0.09, 0.035, seams(fin(1), cut(S_POD, -1), deck, ref=("deck", 1.4))),
             ("Pod", ridge(1, False, g), S, 0.16, 0.06, seams(cut(S_POD, 1), cut(S_COWL, -1), deck, ref=("deck", 0.4))),
             ("Cowl", ridge(1, False, g), S, 0.20, 0.07, seams(cut(S_COWL, 1), deck, ref=("deck", -0.9))),
             ("Temple", band("x", 0.4), -0.04, 0.10, 0.04, seams(fin(1), cut(S_SHOULDER, -1), wall_up, wall_low, ref=("wall", 1.3))),
             ("Shoulder", band("x", 0.4), 0.10, 0.20, 0.07, seams(cut(S_SHOULDER, 1), cut(S_BLOCK, -1), wall_up, wall_low, ref=("wall", 0.4))),
             ("Keel", band("x", 0.3), 0.0, 0.10, 0.04, seams(fin(1), cut(S_BLOCK, -1), bilge, ref=("bilge", 0.4))),
             ("Block", band("x", 0.62), S, 0.24, 0.09, seams(cut(S_BLOCK, 1), wall_up, ref=("wall", -1.2)))]
    for name, keep, proud, wall, chamfer, lines in sided:
        out.append((name + "R", keep, proud, wall, chamfer, lines))
        out.append((name + "L", mirrored(keep), proud, wall, chamfer, lines))
    return out


# --- the skeleton and the limbs --------------------------------------------------------------------------------------
# Heights and half-spans from the REAR view's marked joints (concepts.json "skeleton"); depths from the SIDE view:
# the shoulder's disc 0.5 m before the hips, the knee forward, the ankle behind the hip, the hand before the thigh.
JOINTS = {"waist": (0.0, -0.15, 6.75),
          "hip_r": (1.0, 0.0, 6.2), "hip_l": (-1.0, 0.0, 6.2),
          "knee_r": (1.29, 0.80, 3.7), "knee_l": (-1.29, 0.62, 3.7),
          "ankle_r": (1.67, -0.25, 0.85), "ankle_l": (-1.67, -0.45, 0.85),
          "shoulder_r": (1.62, 0.5, 8.25), "shoulder_l": (-1.62, 0.5, 8.25),
          "elbow_r": (2.03, 0.45, 6.41), "elbow_l": (-2.03, 0.35, 6.41),
          "wrist_r": (2.05, 1.60, 5.45), "wrist_l": (-2.12, 0.95, 4.72)}
# The hero view draws the hull nodded forward and turned on its neck: the traced ridge of that view (concepts.json
# "flow" "ridge") is met best by the side view's curve pitched 18 degrees nose-down about the shoulders' axis and
# turned 14 to the mech's right (14.8 px mean, kestrel_form.hero_pose()), while the marked shoulders ask for 8 to
# the left (camsolve). The sheet's hero and side views are not one pose of one hull; the build nods the hull by the
# ridge's pitch and leaves the turn between the two answers. The flat views are square.
POSE = {"hero": {"pitch": 18.0, "twist": -3.0, "pivot": (0.0, 0.5, 8.25)}}
ARM_X = 1.98                    # the upper arm's line: the shoulder's drum carries it this far out


def bezier(a, c, b, m=12):
    a, c, b = (np.asarray(v, float) for v in (a, c, b))
    t = np.linspace(0, 1, m)[:, None]
    return (1 - t) ** 2 * a + 2 * t * (1 - t) * c + t * t * b


def bow(a, b, bulge, m=12):
    """A spine from a to b that passes `bulge` (a vector) off the chord's middle: a limb drawn as one long curve."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    return bezier(a, 0.5 * (a + b) + 2 * np.asarray(bulge, float), b, m)


def frames(spine, side=(1.0, 0.0, 0.0)):
    """Per spine point: (x, y, z) axes, z the tangent, x as near `side` as that allows."""
    p = np.asarray(spine, float)
    t = np.gradient(p, axis=0)
    t /= np.linalg.norm(t, axis=1)[:, None]
    x = np.asarray(side, float) - t * (t @ np.asarray(side, float))[:, None]
    x /= np.linalg.norm(x, axis=1)[:, None]
    return x, np.cross(x, t), t


def tube(spine, rows, n=8, side=(1.0, 0.0, 0.0)):
    """(points, faces) of a closed loft along a curved spine. `rows`: [(t in 0..1 along the spine, half-width along
    the frame's x, reach along its +y, reach along its -y, power)], interpolated to every spine point. The frame's
    z is the spine's travel; its y is z cross x turned so that a spine running DOWN has +y to the front."""
    p = np.asarray(spine, float)
    x, y, _ = frames(p, side)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    tt = d / d[-1]
    r = np.array(rows, float)
    pts, faces, m = [], [], len(p)
    for k in range(m):
        hw, f, b, pw = (float(np.interp(tt[k], r[:, 0], r[:, c])) for c in range(1, 5))
        for i in range(n):
            a = 2 * math.pi * (i + 0.5) / n
            c, s = _pow(math.cos(a), pw), _pow(math.sin(a), pw)
            pts.append(p[k] + x[k] * hw * c + y[k] * (f if s > 0 else b) * s)
    for k in range(m - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
    for k in (0, m - 1):
        pts.append(p[k])
        c = len(pts) - 1
        for i in range(n):
            j = (i + 1) % n
            faces.append((c, k * n + j, k * n + i) if k == 0 else (c, k * n + i, k * n + j))
    return np.array(pts), faces


def solve_cameras():
    """The hero and rear cameras, solved (camsolve) from the marked joints against JOINTS; the front view's is set
    like the side's. Writes kestrel_cameras.json."""
    import camsolve
    world = {k: list(v) for k, v in JOINTS.items()}
    cams = camsolve.views("kestrel", world)
    (HERE / "kestrel_cameras.json").write_text(json.dumps(cams, indent=1), encoding="utf-8")
    return cams


def hero_pose():
    """The hull's pitch (nose-down, about the shoulders' axis) and turn (about the waist's) at which the side
    view's curve, drawn by the solved hero camera, lies nearest the hero view's traced ridge: (pixels, pitch, twist)."""
    import camsolve
    cam = cameras()["hero"]
    ridge = np.array(BOOK["flow"]["ridge"], float)
    keep = CURVE.s > 0.7
    P = np.stack([np.zeros(keep.sum()), CURVE.p[keep, 0], CURVE.p[keep, 1]], 1)[::10]
    waist, piv = np.array(JOINTS["waist"]), np.array(POSE["hero"]["pivot"])

    def miss(a, b):
        out = []
        for q in a:
            d = b[1:] - b[:-1]
            t = np.clip(((q - b[:-1]) * d).sum(1) / (d * d).sum(1), 0, 1)
            out.append(np.linalg.norm(q - (b[:-1] + t[:, None] * d), axis=1).min())
        return float(np.mean(out))
    rr = _resample(ridge, 6.0)
    best = None
    for pitch in range(-10, 40, 2):
        for twist in range(-40, 24, 2):
            a, t = math.radians(pitch), math.radians(twist)
            R = np.array([[1, 0, 0], [0, math.cos(a), math.sin(a)], [0, -math.sin(a), math.cos(a)]])
            Rz = np.array([[math.cos(t), -math.sin(t), 0], [math.sin(t), math.cos(t), 0], [0, 0, 1]])
            q = camsolve.project(cam, (((P - piv) @ R.T + piv) - waist) @ Rz.T + waist)
            e = 0.5 * (miss(q, ridge) + miss(rr, q))
            if best is None or e < best[0]:
                best = (e, pitch, twist)
    return best


if __name__ == "__main__":
    import camsolve
    for tag, cam in solve_cameras().items():
        print(*camsolve.report(tag, cam), sep=chr(10))
        for k, (du, dv) in cam["residuals"].items():
            print(f"    {k:11s} {du:+6.1f} {dv:+6.1f}")
    print("HERO POSE (pixels, pitch, twist)", hero_pose())


# --- the limbs' masses: (spine, rows for tube()) ---------------------------------------------------------------------
def leg(side):
    """A leg's two masses for a side (1 the mech's right): the thigh bowed forward from the hip to the knee, the
    shin bowed back from above and behind the knee (its calf plate stands up past the joint, the side view's hock)
    down to the ankle. Together one long S through a forward knee."""
    tag = "r" if side > 0 else "l"
    hip, knee, ankle = (np.array(JOINTS[k + "_" + tag]) for k in ("hip", "knee", "ankle"))
    thigh = (bow(hip + (side * 0.12, 0, -0.1), knee + (0, 0.05, 0.05), (side * 0.05, 0.26, 0.0)),
             [(0.0, 0.36, 0.56, 0.50, 5.0), (0.35, 0.36, 0.56, 0.44, 5.0), (0.8, 0.30, 0.44, 0.34, 5.0), (1.0, 0.26, 0.34, 0.28, 5.0)])
    shin = (bezier(knee + (side * 0.02, -0.52, 0.62), knee + (side * 0.12, -0.42, -1.25), ankle + (0, 0.02, 0.28), 14),
            [(0.0, 0.22, 0.24, 0.22, 5.0), (0.12, 0.30, 0.40, 0.34, 5.0), (0.40, 0.28, 0.40, 0.34, 5.0), (0.75, 0.23, 0.30, 0.26, 5.0), (1.0, 0.19, 0.24, 0.22, 5.0)])
    return {"thigh": thigh, "shin": shin}


def arm(side):
    """An arm's masses for a side: the upper arm from under the shoulder's drum to the elbow, bowed out a little;
    the left forearm (the manipulator's) bowed forward to the wrist. The right forearm is the weapon."""
    tag = "r" if side > 0 else "l"
    sh, el, wr = (np.array(JOINTS[k + "_" + tag]) for k in ("shoulder", "elbow", "wrist"))
    top = np.array([side * ARM_X, sh[1], sh[2] - 0.30])
    out = {"upper": (bow(top, el + (0, 0, 0.15), (side * 0.06, -0.08, 0.0), 9),
                     [(0.0, 0.28, 0.36, 0.34, 5.0), (0.5, 0.28, 0.38, 0.34, 5.0), (1.0, 0.24, 0.30, 0.28, 5.0)])}
    if side < 0:
        out["fore"] = (bow(el + (0, 0.05, -0.12), wr + (0, -0.03, 0.1), (0.0, 0.1, 0.1), 9),
                       [(0.0, 0.23, 0.30, 0.28, 5.0), (0.4, 0.25, 0.34, 0.30, 5.0), (1.0, 0.18, 0.22, 0.2, 5.0)])
    return out
