"""A hull as ONE mass under a traced side curve: kestrel_form.py's method (KESTREL, second pass) made a module any
long-bodied mech can use. Plain Python and numpy; no Blender. raptor_form.py is its first user.

A sheet's SIDE view is drawn square-on from far off, so it is a scale drawing of the (y, z) plane: World is x to the
mech's right, y forward, z up, metres, origin on the ground under the hips' middle; the nose points to the image's
left. A trace of that view (concepts.json[<mech>]["side"]: curve, belly, k, hip_u, ground, box) gives:

  Side(trace)              the view's scale: px((y, z)) and world((u, v)); camera() is the view's camera as
                           camsolve's dict, set, not solved; flat(u0, ground, sign, box) the FRONT or REAR view's
  Hull(side, width, ...)   the closed side profile (curve, then the belly back to the nose) and the mass under it:
                           ten-sided sections (keel, bilge, wall, shoulder, deck, mirrored) between the profile's
                           top and bottom at each station, as wide as the `width` table says. Its corners are
                           chines, lines that run the hull's length and follow the curve.
                           cage(base, narrow) is (points, faces) for massing.solid; chine_line() a chine in pixels.
  Curve(side, trace)       the character line's own coordinates: s metres along it from the nose, d metres inside
                           it. along(s0, s1, d) is a seam that FOLLOWS the curve; across(s) one that CROSSES it
                           square; frame(s, d, x) a frame on it. All in the sheet's pixels, for massing.Curtain.
  Hull.seams(curve, ...)   a plate's seams from ("along", ...), ("across", s), ("upper" | "lower", extra): no plate
                           edge is drawn any other way, so no plate can break the curve.
  band / mirrored          half-spaces by axis for massing.plate
  bezier / bow / frames / tube   closed lofts on curved spines, for the limbs' masses
"""
import math

import numpy as np


def _resample(p, step):
    p = np.asarray(p, float)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    t = np.arange(0, d[-1] + 1e-9, step)
    return np.stack([np.interp(t, d, p[:, k]) for k in range(2)], 1)


def _pow(v, p):
    return math.copysign(abs(v) ** (2.0 / p), v)


class Side:
    def __init__(self, trace):
        self.trace = trace
        self.k, self.u0, self.ground, self.box = trace["k"], trace["hip_u"], trace["ground"], list(trace["box"])

    def px(self, yz):
        yz = np.asarray(yz, float)
        return np.stack([self.u0 - self.k * yz[..., 0], self.ground - self.k * yz[..., 1]], -1)

    def world(self, px):
        px = np.asarray(px, float)
        return np.stack([(self.u0 - px[..., 0]) / self.k, (self.ground - px[..., 1]) / self.k], -1)

    def camera(self, distance=400.0):
        """The SIDE view's camera: looking along +x at the mech's left side, k pixels a metre, the hips' middle on
        (hip_u, ground)."""
        return {"C": [-distance, 0.0, 0.0], "R": [[0.0, -1.0, 0.0], [0.0, 0.0, 1.0], [-1.0, 0.0, 0.0]], "f": self.k * distance, "c": [self.u0, self.ground], "box": self.box, "unit": 1024,
                "azimuth": 90.0, "elevation": 0.0, "distance": distance, "model": "set", "rms": None, "twist": 0.0}

    def flat(self, u0, ground, sign, box, distance=400.0):
        """A FRONT (sign 1) or REAR (-1) view's camera, set as the side's is: the hips' middle on column u0, the
        soles on row `ground`."""
        return {"C": [0.0, sign * distance, 0.0], "R": [[-sign * 1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, sign * 1.0, 0.0]], "f": self.k * distance, "c": [u0, ground], "box": list(box), "unit": 1024,
                "azimuth": 0.0 if sign > 0 else 180.0, "elevation": 0.0, "distance": distance, "model": "set", "rms": None, "twist": 0.0}


def span(poly, y):
    """(bottom, top) z of a closed (y, z) polygon at a station y."""
    a, b = poly, np.roll(poly, -1, 0)
    hit = (a[:, 0] - y) * (b[:, 0] - y) <= 0
    hit &= a[:, 0] != b[:, 0]
    z = a[hit, 1] + (b[hit, 1] - a[hit, 1]) * (y - a[hit, 0]) / (b[hit, 0] - a[hit, 0])
    return float(z.min()), float(z.max())


class Hull:
    """`width`: [(station y, the chine's half-width, the deck's, the keel's)]. `inset`: the mass stands this far
    inside the trace, so a plate lifted by it stands on the traced line. `deck`, `keel`: how far inside the top and
    bottom lines the upper and lower chines lie, measured square to the line (constants, or tables [(y, d)])."""

    def __init__(self, side, width, inset=0.05, deck=0.33, keel=0.30, per=3, stations=46, end=0.012):
        self.side, self.width, self.inset, self.per, self.stations, self.end = side, np.array(width, float), inset, per, stations, end
        self.deck, self.keel = deck, keel
        self.n = 10 * per
        self._poly, self._table = {}, {}

    def profile(self, inset=0.0):
        """The closed side profile, (y, z) metres, from the nose: over the curve to the tail, back along the belly.
        `inset` moves it inside itself."""
        t = self.side.trace
        p = np.vstack([self.side.world(t["curve"]), self.side.world(t["belly"])[1:-1]])
        if inset:
            q = _resample(np.vstack([p, p[:1]]), 0.05)[:-1]
            d = np.roll(q, -3, 0) - np.roll(q, 3, 0)
            d /= np.linalg.norm(d, axis=1)[:, None]
            p = q + inset * np.stack([-d[:, 1], d[:, 0]], 1)        # the inside is on the left of the travel
        return p

    def inside(self, extra=0.0):
        key = round(self.inset + extra, 4)
        if key not in self._poly:
            self._poly[key] = self.profile(key)
        return self._poly[key]

    def ends(self, base=0.0):
        poly = self.inside(base)
        return poly[:, 0].min() + self.end, poly[:, 0].max() - self.end

    @staticmethod
    def _at(table, y):
        if isinstance(table, (int, float)):
            return float(table)
        t = np.array(table, float)
        return float(np.interp(y, t[:, 0], t[:, 1]))

    def _chines(self, y, extra, base):
        poly = self.inside(base)
        y0, y1 = self.ends(base)
        y = min(max(y, y0), y1)
        zb, zt = span(poly, y)
        (b0, t0), (b1, t1) = span(poly, max(y - 0.12, y0)), span(poly, min(y + 0.12, y1))
        run = max(min(y + 0.12, y1) - max(y - 0.12, y0), 1e-6)
        steep = lambda dz: min(math.hypot(1.0, dz / run), 2.4)              # noqa: E731
        h = zt - zb
        zu = zt - min((self._at(self.deck, y) + extra) * steep(t1 - t0), 0.42 * h + extra)       # never more than a share of a thin section
        zl = zb + min((self._at(self.keel, y) + extra) * steep(b1 - b0), 0.30 * h + extra)
        return zb, zl, zu, zt

    def chines(self, y, extra=0.0, base=0.0):
        """(bottom, lower chine, upper chine, top) z of the mass's section at a station, the two chines smoothed
        along the hull (a Hann window of 0.5 m on their shares of the section's height): they must run fair.
        `base` insets the whole section (the core); `extra` moves the chines alone (a seam's gap)."""
        key = (round(extra, 4), round(base, 4))
        if key not in self._table:
            y0, y1 = self.ends(base)
            ys = np.arange(y0, y1, 0.02)
            raw = np.array([self._chines(v, extra, base) for v in ys])
            h = np.maximum(raw[:, 3] - raw[:, 0], 1e-6)
            w = np.hanning(27)
            fair = lambda f: np.convolve(np.pad(f, 13, mode="edge"), w / w.sum(), "valid")      # noqa: E731
            self._table[key] = (ys, raw[:, 0], raw[:, 0] + h * fair((raw[:, 1] - raw[:, 0]) / h), raw[:, 3] - h * fair((raw[:, 3] - raw[:, 2]) / h), raw[:, 3])
        ys, zb, zl, zu, zt = self._table[key]
        return tuple(float(np.interp(y, ys, c)) for c in (zb, zl, zu, zt))

    def section(self, y):
        t = self.width
        return tuple(float(np.interp(y, t[:, 0], t[:, k])) for k in range(1, 4))

    def ring(self, y, base=0.0, narrow=0.0):
        hw, wd, wk = (max(v - narrow, 0.02) for v in self.section(y))
        zb, zl, zu, zt = self.chines(y, base=base)
        corners = [(0.0, zb), (wk, zb), (hw, zl), (hw, zu), (wd, zt), (0.0, zt)]
        half = []
        for (x0, z0), (x1, z1) in zip(corners, corners[1:]):
            half += [(x0 + (x1 - x0) * i / self.per, z0 + (z1 - z0) * i / self.per) for i in range(self.per)]
        half.append(corners[-1])
        return [(x, y, z) for x, z in half] + [(-x, y, z) for x, z in half[-2:0:-1]]

    def cage(self, base=0.0, narrow=0.0):
        """(points, faces) of the mass: vertical sections from the tail's end to the nose's, closer together toward
        both ends, closed by a fan at each. `base` and `narrow` build it smaller: the core under the plates."""
        poly, n, st = self.inside(base), self.n, self.stations
        y0, y1 = self.ends(base)
        ys = [y0 + (y1 - y0) * 0.5 * (1 - math.cos(math.pi * i / (st - 1))) for i in range(st)]
        pts, faces = [], []
        for y in ys:
            pts += self.ring(y, base, narrow)
        for k in range(st - 1):
            for i in range(n):
                j = (i + 1) % n
                faces.append((k * n + i, (k + 1) * n + i, (k + 1) * n + j, k * n + j))
        for k, y in ((0, y0 - self.end), (st - 1, y1 + self.end)):
            zb, zt = span(poly, ys[k])
            pts.append((0.0, y, 0.5 * (zb + zt)))
            c = len(pts) - 1
            for i in range(n):
                j = (i + 1) % n
                faces.append((c, k * n + i, k * n + j) if k == 0 else (c, k * n + j, k * n + i))
        return np.array(pts), faces

    def chine_line(self, which, y0=None, y1=None, extra=0.0, step=0.1):
        """A chine as the side view draws it, in the sheet's pixels, from the nose's end back."""
        a, b = self.ends()
        k = 2 if which == "upper" else 1
        ys = np.arange(b if y1 is None else y1, (a if y0 is None else y0) - 1e-9, -step)
        return self.side.px([(y, self.chines(y, extra)[k]) for y in ys])

    def facet(self, name, y):
        """(y, z) of the middle of a facet of the section at a station: deck (above the upper chine), wall, bilge."""
        zb, zl, zu, zt = self.chines(y)
        return (y, {"deck": 0.5 * (zu + zt), "wall": 0.5 * (zl + zu), "bilge": 0.5 * (zb + zl)}[name])

    def seams(self, curve, *lines, ref):
        """[(line in pixels, a pixel on the kept side)]. `ref` is a point inside the plate: (s, d) in the curve's
        coordinates, ("deck" | "wall" | "bilge", y), or ("px", a pixel of the sheet)."""
        pixel = tuple(ref[1]) if ref[0] == "px" else tuple(float(v) for v in self.side.px(self.facet(*ref))) if isinstance(ref[0], str) else curve.px(*ref)
        out = []
        for line in lines:
            px = curve.along(*line[1:]) if line[0] == "along" else curve.across(*line[1:]) if line[0] == "across" else self.station(line[1]) if line[0] == "station" else self.chine_line(line[0], extra=line[1])
            out.append((np.asarray(px).tolist(), pixel))
        return out

    def station(self, y, z0=-1.0, z1=12.0):
        """A seam at a station: the vertical line at y, in pixels."""
        return self.side.px([(y, z0), (y, z1)])


class Curve:
    """The character line and its own coordinates. s: metres along it from the nose's low tip; d: metres inside it,
    square to it. The direction square to it is taken from the line smoothed over `reach` metres, so seams across a
    bend do not fan to a point inside the hull."""

    def __init__(self, side, points_px, reach=0.45):
        self.side = side
        p = _resample(side.world(points_px), 0.02)
        self.p = p
        self.s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
        self.length = float(self.s[-1])
        w = int(reach / 0.02)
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
        return np.stack([y + d * ny + over * nz, z + d * nz - over * ny], -1)

    def where(self, px=None, y=None):
        """s of the curve's point nearest a pixel of the sheet, or at a station y."""
        if y is not None:
            return float(self.s[np.abs(self.p[:, 0] - y).argmin()])
        return float(self.s[np.linalg.norm(self.p - self.side.world(px), axis=1).argmin()])

    def along(self, s0, s1, d, step=0.12):
        return self.side.px(self.at(np.arange(s0, s1 + 1e-9, step), d))

    def across(self, s, like=None, d0=-0.4, d1=2.4):
        a = self.at(s)
        n = self.at(s if like is None else like, 1.0) - self.at(s if like is None else like)
        return self.side.px(np.stack([a + d0 * n, a + d1 * n]))

    def frame(self, s, d=0.0, x=0.0):
        """4x4 rows of a frame on the curve at (s, d), `x` off the middle: its x the world's, its y along the curve
        toward the nose, its z out of the hull, square to the curve."""
        sc = float(np.clip(s, 0, self.length))
        n = np.array([np.interp(sc, self.s, self.n[:, 0]), np.interp(sc, self.s, self.n[:, 1])])
        n /= np.linalg.norm(n)
        y, z = self.at(s, d)
        return [[1.0, 0.0, 0.0, x], [0.0, -n[1], -n[0], float(y)], [0.0, n[0], -n[1], float(z)], [0.0, 0.0, 0.0, 1.0]]

    def px(self, s, d=0.0):
        return tuple(float(v) for v in self.side.px(self.at(s, d)))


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
    the frame's x, reach along its +y, reach along its -y, power)], interpolated to every spine point."""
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
