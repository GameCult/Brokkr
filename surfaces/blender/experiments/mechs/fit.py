"""Loft rings placed from traced outlines, for brokkr_kitbash.shell sheets. Plain Python; no Blender, no Pillow.

A plate's two outlines live in concepts.json[<mech>]["outlines"][<plate>]:
  "front"   the plate's outline traced on the concept sheet, in the sheet's pixels at "unit" width
  "origin"  the pixel where the plate's own origin stands in that crop
  "view"    [azimuth, elevation] of the crop's camera in the plate's frame, degrees, as part_bench's VIEWS give them
            (azimuth positive: the camera stands round to the mech's left; elevation negative: it looks up)
  "side"    the plate's outline from its side, [[y, z], ...] in metres in the plate's frame. No sheet draws a side
            view: it is read off the three-quarter and rear views, and says so here. It carries the depth the front
            outline cannot.
Pixels become metres by the figure's height in the hero view (concepts.json "skeleton"): one scale for the sheet.

A view point (u to the image's right, v up, metres from the origin) and a depth y give back a point of the plate:
back(). Two fitters use it:
  wrap()  a plate round the front of a limb or a trunk: a ring per height; the outline's width there, less what of
          the flank the camera's azimuth shows, is the plate's width; the side outline gives its front and its back
  arch()  a cap over a joint: a ring per station fore and aft; the outline's upper and outer edge, sampled where the
          caller names its corners, is the cap's section at its middle; the side outline lowers and shortens that
          section toward the cap's two ends. With a second outline traced on the rear view (`aft`, its own camera)
          the cap's rear half takes that view's section, and Outline.scaled() brings the hero outline, drawn large
          where the hero camera stands close, to the rear view's size
  band()  two of the operator's flow lines as the half-width of a plate's centre panel at a view height: where the
          plate's two crease columns stand
Each returns rings of [x, y, z] for a sheet. The match score (compare.py) judges the result at the same camera.

  python fit.py <mech> <plate>    prints the outline's extent in metres and its width at ten heights
"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _cuts(polygon, axis, at):
    """Where a closed polygon crosses the line (coordinate `axis` = at): the other coordinate at each crossing, sorted."""
    out = []
    for p, q in zip(polygon, polygon[1:] + polygon[:1]):
        a, b = p[axis], q[axis]
        if (a - at) * (b - at) < 0 or (a == at and b != at):
            t = (at - a) / (b - a)
            out.append(p[1 - axis] + t * (q[1 - axis] - p[1 - axis]))
    return sorted(out)


class Outline:
    """A closed polygon in two coordinates (u, v): its extent across a line, clamped to its own bounds so a station
    a hair past an end still reads the end."""

    def __init__(self, points):
        self.points = [tuple(p) for p in points]
        self.lo = (min(p[0] for p in points), min(p[1] for p in points))
        self.hi = (max(p[0] for p in points), max(p[1] for p in points))

    def span(self, axis, at):
        """(least, greatest) of the other coordinate where coordinate `axis` is `at`."""
        eps = 1e-4 * (self.hi[axis] - self.lo[axis])
        at = min(max(at, self.lo[axis] + eps), self.hi[axis] - eps)
        cuts = _cuts(self.points, axis, at)
        return cuts[0], cuts[-1]

    def scaled(self, k):
        """The outline k times as large about its origin: a part the hero view draws nearer than the figure's middle
        is drawn larger than the figure's scale gives; a second, farther view of it says by how much."""
        return Outline([(u * k, v * k) for u, v in self.points])

    def left(self, v):
        return self.span(1, v)[0]

    def right(self, v):
        return self.span(1, v)[1]

    def bottom(self, u):
        return self.span(0, u)[0]

    def top(self, u):
        return self.span(0, u)[1]


def load(mech, plate):
    """(front Outline in view metres, side Outline in (y, z) metres, azimuth, elevation) of a plate."""
    spec = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))[mech]
    hero = spec["skeleton"]["views"]["hero"]
    doc = spec["outlines"]
    o = doc["plates"][plate]
    hero = spec["skeleton"]["views"][o.get("sheet_view", "hero")]     # an outline traced on the rear view takes the rear view's scale
    scale = spec["skeleton"]["height_m"] / (hero["ground"] - hero["top"]) * spec["skeleton"]["unit"] / doc["unit"]
    ox, oy = o["origin"]
    front = Outline([((x - ox) * scale, (oy - y) * scale) for x, y in o["front"]])
    return front, Outline(o["side"]), o["view"][0], o["view"][1]


def band(mech, a, b, plate):
    """Two flow lines (concepts.json "flow": the operator's strokes on the hero view) as a band on a plate: a function
    of t, the fraction of the lines' height from their lower end (0) to their upper (1), giving half the distance
    between the lines there, in metres across the plate (the view's width over the cosine of the plate's azimuth).
    A plate whose two crease columns stand this far either side of its middle, t taken along the plate's own height
    in the view, carries the two lines. The hero view is close and wide, so heights are matched by fraction."""
    spec = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))[mech]
    hero = spec["skeleton"]["views"]["hero"]
    flow, o = spec["flow"], spec["outlines"]["plates"][plate]
    scale = spec["skeleton"]["height_m"] / (hero["ground"] - hero["top"]) * spec["skeleton"]["unit"] / flow["unit"]

    def x_at(points, y):
        points = sorted(points, key=lambda p: p[1])
        y = min(max(y, points[0][1]), points[-1][1])
        for p, q in zip(points, points[1:]):
            if p[1] <= y <= q[1]:
                return p[0] + (y - p[1]) / max(q[1] - p[1], 1e-9) * (q[0] - p[0])
    pa, pb = flow["lines"][a]["points"], flow["lines"][b]["points"]
    lo, hi = max(min(p[1] for p in pa), min(p[1] for p in pb)), min(max(p[1] for p in pa), max(p[1] for p in pb))
    cos = math.cos(math.radians(o["view"][0]))

    def half(t):
        y = hi + min(max(t, 0.0), 1.0) * (lo - hi)
        return abs(x_at(pb, y) - x_at(pa, y)) * scale / 2 / cos
    return half


def seen(p, az, el):
    """A point of the plate in the view: (u, v)."""
    a, e = math.radians(az), math.radians(el)
    x, y, z = p
    return -x * math.cos(a) - y * math.sin(a), x * math.sin(a) * math.sin(e) - y * math.cos(a) * math.sin(e) + z * math.cos(e)


def back(u, v, y, az, el):
    """The plate's point at depth y that the view shows at (u, v)."""
    a, e = math.radians(az), math.radians(el)
    x = -(u + y * math.sin(a)) / math.cos(a)
    z = (v - x * math.sin(a) * math.sin(e) + y * math.cos(a) * math.sin(e)) / math.cos(e)
    return [x, y, z]


def wrap(front, side, az, el, stations, flat=0.55, chamfer=0.25, flare=0.0, least=0.2):
    """Rings for half of a plate that wraps a front, to be mirrored about x = 0: per station z, four points: the
    middle, the end of the flat front (`flat` of the half-width), the corner (back by `chamfer` of the depth), the
    flank's rear edge (out by `flare`). The half-width is the outline's width at that height as the camera sees it,
    less the flank the azimuth shows, halved. A station is a height, or (height, a factor on the fitted width), or
    (height, factor, the height to read the outline at): an end ring reads a little inside the outline's end, where
    a traced outline still has its width."""
    a, e = math.radians(az), math.radians(el)
    rings = []
    for station in stations:
        z, k, read = (tuple(station) + (None,))[:3] if isinstance(station, (tuple, list)) else (station, 1.0, None)
        yb, yf = side.span(1, z)
        depth = yf - yb
        v = -yf * math.cos(a) * math.sin(e) + (z if read is None else read) * math.cos(e)
        uL, uR = front.span(1, v)
        hw = max(least, k * ((uR - uL) - depth * abs(math.sin(a))) / (2 * math.cos(a)))
        rings.append([[0.0, yf, z], [flat * hw, yf, z], [hw, yf - chamfer * depth, z], [hw + flare, yb, z]])
    return rings


def section(front, az, el, columns, y_section=0.0):
    """A cap's section from one traced outline: `columns` as arch() names them, each carried back to depth y_section."""
    outboard_right = seen((-1, 0, 0), az, el)[0] > 0
    out = []
    for column in columns:
        kind = column[0]
        if kind == "top":
            u, v = column[1], front.top(column[1])
        elif kind == "at":
            u, v = column[1], column[2]
        else:
            v = column[1]
            u = front.right(v) if (kind == "out") == outboard_right else front.left(v)
        out.append(back(u, v, y_section, az, el))
    return out


def arch(front, side, az, el, columns, stations, y_section=0.0, plan=None, aft=None):
    """Rings for a cap, one per station y (fore to aft or aft to fore, as given). `columns` name the section's
    points on the front outline, inboard to outboard and down: ("top", u) the outline's upper edge at u, ("out", v)
    its outboard edge at height v, ("in", v) its inboard edge, or ("at", u, v) a point of the view. The section
    stands at y_section; at each station it is carried between the side outline's bottom and top there, and its
    widths taken by plan[k] (default 1). `aft` is a second view of the cap, from behind: (outline, azimuth,
    elevation, columns), the same number of columns. A view from below shows the half of a cap nearer its camera, so
    the front outline's section is the cap's fore half and the aft outline's its rear half: a station behind the
    middle takes the aft section, one before it the front section, the middle station their mean."""
    fore = section(front, az, el, columns, y_section)
    rear = section(aft[0], aft[1], aft[2], aft[3], y_section) if aft else fore
    s_lo, s_hi = side.span(0, y_section)
    rings = []
    for k, y in enumerate(stations):
        w = 0.5 if abs(y - y_section) < 1e-6 else (0.0 if y > y_section else 1.0)
        sec = [[a + w * (b - a) for a, b in zip(p, q)] for p, q in zip(fore, rear)]
        z_lo, z_hi = min(p[2] for p in sec), max(p[2] for p in sec)
        lo, hi = side.span(0, y)
        lo, hi = z_lo + (lo - s_lo), z_hi + (hi - s_hi)   # the side outline moves the section's foot and its crown
        sx = plan[k] if plan else 1.0
        rings.append([[p[0] * sx, y, lo + (p[2] - z_lo) * (hi - lo) / (z_hi - z_lo)] for p in sec])
    return rings


def creased(rings, soft_rim=0.5, hard=1.0, skip_columns=(), skip_rings=()):
    """Crease runs that make every facet of a loft planar: each inner ring and each inner column a hard edge, the
    run of a column between the last two rings at either end softer (`soft_rim`), since a hard crease beside the rim
    is where a thick wall folds first."""
    n, m = len(rings), len(rings[0])
    runs = [{"ring": i, "from": 0, "to": m - 1, "weight": hard} for i in range(1, n - 1) if i not in skip_rings]
    for j in range(1, m - 1):
        if j in skip_columns:
            continue
        if n > 3 and soft_rim != hard:
            runs += [{"column": j, "from": 0, "to": 1, "weight": soft_rim}, {"column": j, "from": 1, "to": n - 2, "weight": hard}, {"column": j, "from": n - 2, "to": n - 1, "weight": soft_rim}]
        else:
            runs.append({"column": j, "from": 0, "to": n - 1, "weight": hard})
    return runs


if __name__ == "__main__":
    front, side, az, el = load(sys.argv[1], sys.argv[2])
    print(f"{sys.argv[2]}: view az {az} el {el}; front u {front.lo[0]:.2f} to {front.hi[0]:.2f}, v {front.lo[1]:.2f} to {front.hi[1]:.2f}; side y {side.lo[0]:.2f} to {side.hi[0]:.2f}, z {side.lo[1]:.2f} to {side.hi[1]:.2f}")
    for k in range(10):
        v = front.lo[1] + (k + 0.5) * (front.hi[1] - front.lo[1]) / 10
        print(f"  v {v:6.2f}: u {front.left(v):6.2f} to {front.right(v):6.2f}, width {front.right(v) - front.left(v):.2f}")
