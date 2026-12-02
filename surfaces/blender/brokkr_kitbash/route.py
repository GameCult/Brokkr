"""The path of a hose: from waypoints and a distance oracle to a curve with frames. numpy only, tested without
Blender (tests/test_route.py); brokkr_kitbash.hose is the bpy around it (docs/kitbash.md, Hoses between sockets).

A `distance` is a callable over (N, 3) points that answers how far each stands from the nearest obstacle; the caller
owns what an obstacle is and may cap the answer. `need` is how far a hose's centre line must stay from every
obstacle: the bundle's half width plus its clearance.

A leg between two waypoints is searched on a voxel grid of the box around them (grid, wavefront), then pulled taut
(pull). A voxel is free when it stands need plus half a voxel's diagonal from every obstacle: distance changes by at
most the distance moved, so every point of a step between two neighbouring free voxels keeps need. The legs joined are
one polyline; fillet rounds its corners, each by the largest arc its measured room allows, and verify measures the
curve. sag lowers the middle of a leg by what its room allows. passes turns the part of a polyline beyond a point on
a pin's axis through the pin's rolls and measures each. frames gives the rotation-minimising ups the tubes are swept
with (Wang, Juettler, Zheng and Liu, "Computation of rotation minimizing frames", ACM TOG 27(1), 2008: the double
reflection method).

Every refusal is a RouteError that names the leg, corner, point or roll.
"""
from __future__ import annotations

import math
from typing import NamedTuple

import numpy as np


class RouteError(ValueError):
    """A route that cannot be made, in words that name where."""


NEIGHBOURS = [(i, j, k) for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1) if (i, j, k) != (0, 0, 0)]
REACH = math.sqrt(3.0) / 2.0  # of a voxel: how far a point of a step between two neighbouring voxels can stand from the nearer one
STRAIGHT = 1e-9  # radians: a corner that turns less is no corner
HELD = 1e-9  # metres under need that a reading may stand and hold it
ARC = 24  # arc segments a radian of turn


def spot(point) -> str:
    return "[" + ", ".join(f"{float(v):.4g}" for v in point) + "]"


def bundle(count: int, radius: float, spread: float, clearance: float, bend: float) -> dict:
    """The sizes a bundle of `count` hoses of `radius` routes by. spread is centre to centre (0: 2.6 radii). width is
    across the bundle; envelope its half; need is how far the centre line stays from obstacles; floor the least
    radius of the centre line, bend outside diameters for the innermost hose, which runs half the bundle's spread
    inside it; lead the straight a fitting keeps: a ferrule of 5 radii, then 1.5 outside diameters before any bend."""
    spread = spread if spread > 0.0 else 2.6 * radius
    half = (count - 1) / 2.0 * spread
    return {"spread": spread, "width": 2.0 * half + 2.0 * radius, "envelope": half + radius, "need": half + radius + clearance,
            "floor": bend * 2.0 * radius + half, "lead": 5.0 * radius + 1.5 * 2.0 * radius}


class Grid(NamedTuple):
    """Voxels of a box: free[i, j, k] is the voxel centred at lo + step * (i, j, k)."""
    free: np.ndarray
    lo: np.ndarray
    step: float


def grid(lo, hi, step: float, distance, need: float, limit: int = 2 ** 19) -> Grid:
    """The voxels of the box lo..hi at `step` that stand at least `need` from every obstacle. Refuses a box of more
    than `limit` voxels, naming a step that fits."""
    lo, hi = np.asarray(lo, dtype=np.float64), np.asarray(hi, dtype=np.float64)
    shape = lambda s: np.maximum(1, np.ceil((hi - lo) / s - 1e-9).astype(np.int64) + 1)  # noqa: E731
    n = shape(step)
    if int(n.prod()) > limit:
        fits = step
        while int(shape(fits).prod()) > limit:
            fits *= 1.05
        raise RouteError(f"its search box of {spot(hi - lo)} m is {int(n.prod())} voxels at step {step:g}, over {limit}: a step of {math.ceil(fits * 1e4) / 1e4:g} fits")
    axes = [lo[i] + step * np.arange(n[i]) for i in range(3)]
    points = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1).reshape(-1, 3)
    return Grid(free=(np.asarray(distance(points)) >= need).reshape(n), lo=lo, step=float(step))


def wavefront(free: np.ndarray, start, goal) -> list:
    """The voxels of a shortest 26-connected way from start to goal through free voxels, both ends included: a
    wavefront grown from the goal by array shifts, then walked down from the start, at each step to the neighbour one
    wave nearer that stands nearest the goal. Refuses an end that is not free, and a start no wave reaches."""
    start, goal, n = tuple(int(v) for v in start), tuple(int(v) for v in goal), free.shape
    for name, voxel in (("start", start), ("end", goal)):
        if not free[voxel]:
            raise RouteError(f"its {name} voxel is not free")
    unreached = np.iinfo(np.int32).max
    waves = np.full(n, unreached, dtype=np.int32)
    waves[goal] = 0
    front = np.zeros(n, dtype=bool)
    front[goal] = True
    wave = 0
    while waves[start] == unreached and front.any():
        wave += 1
        padded, grown = np.pad(front, 1), np.zeros(n, dtype=bool)
        for i, j, k in NEIGHBOURS:
            grown |= padded[1 + i:1 + i + n[0], 1 + j:1 + j + n[1], 1 + k:1 + k + n[2]]
        front = grown & free & (waves == unreached)
        waves[front] = wave
    if waves[start] == unreached:
        raise RouteError("no free way joins its ends: obstacles close every way through its search box")
    way, at = [start], start
    while waves[at] > 0:
        nearer = [(math.dist(m, goal), m) for m in ((at[0] + i, at[1] + j, at[2] + k) for i, j, k in NEIGHBOURS)
                  if all(0 <= m[axis] < n[axis] for axis in range(3)) and waves[m] == waves[at] - 1]
        at = min(nearer)[1]
        way.append(at)
    return way


def along(a, b, spacing: float) -> np.ndarray:
    """Points from a to b, both included, no further apart than spacing."""
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    count = max(2, int(math.ceil(float(np.linalg.norm(b - a)) / spacing)) + 1)
    return a[None] + (b - a)[None] * np.linspace(0.0, 1.0, count)[:, None]


def clear(a, b, distance, need: float, spacing: float) -> bool:
    return bool((np.asarray(distance(along(a, b, spacing))) >= need - HELD).all())


def pull(points, distance, need: float, spacing: float) -> np.ndarray:
    """A polyline pulled taut: from each kept point, the farthest later point in clear sight (need kept at samples no
    further apart than spacing); the next point when none is."""
    points = np.asarray(points, dtype=np.float64)
    kept, i = [points[0]], 0
    while i < len(points) - 1:
        j = len(points) - 1
        while j > i + 1 and not clear(points[i], points[j], distance, need, spacing):
            j -= 1
        kept.append(points[j])
        i = j
    return np.array(kept)


def leg(a, b, occupancy, distance, need: float, step: float, margin: float, limit: int, name: str):
    """(the pulled polyline from a to b, the voxels searched): a grid over the two ends' box plus margin, free where
    `occupancy` reads need plus REACH of a voxel, a wavefront between the free voxels beside the ends, pulled at need
    against `distance`. Refuses, naming the leg: an end nearer an obstacle than need, an end with no free voxel in
    sight beside it, a box over the limit, and no way through."""
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    for label, point in (("start", a), ("end", b)):
        reads = float(np.asarray(distance(point[None]))[0])
        if reads < need - HELD:
            raise RouteError(f"{name}: its {label} {spot(point)} stands {reads:.4g} m from an obstacle, under the {need:.4g} m the bundle needs")
    try:
        cells = grid(np.minimum(a, b) - margin, np.maximum(a, b) + margin, step, occupancy, need + REACH * step, limit)
    except RouteError as error:
        raise RouteError(f"{name}: {error}") from None
    ends = []
    for label, point in (("start", a), ("end", b)):
        middle = np.clip(np.round((point - cells.lo) / step).astype(int), 0, np.array(cells.free.shape) - 1)
        beside = [tuple(int(v) for v in middle + np.array(d)) for d in [(0, 0, 0)] + NEIGHBOURS]
        beside = [m for m in beside if all(0 <= m[axis] < cells.free.shape[axis] for axis in range(3)) and cells.free[m]]
        beside.sort(key=lambda m: float(np.linalg.norm(cells.lo + step * np.array(m) - point)))
        seen = [m for m in beside if clear(point, cells.lo + step * np.array(m), distance, need, step / 2.0)]
        if not seen:
            raise RouteError(f"{name}: no free voxel stands in sight of its {label} {spot(point)}: an obstacle is nearer it than {need + REACH * step:.4g} m on every side")
        ends.append(seen[0])
    try:
        way = wavefront(cells.free, ends[0], ends[1])
    except RouteError as error:
        raise RouteError(f"{name}: {error}") from None
    return pull(np.vstack([a[None], cells.lo + step * np.array(way, dtype=np.float64), b[None]]), distance, need, step / 2.0), int(cells.free.size)


def sag(points, depth: float, room, down=(0.0, 0.0, -1.0)):
    """(the polyline, the metres it was lowered): the middle of a leg's longest segment lowered by `depth`, less where
    the segment runs along `down` (a hanging span sags, a vertical one does not) and never by more than half the room
    `room(a, b)` measures along that segment: both halves then stand within that much of the taut segment, so they keep
    need with as much room again for the arc at the middle. A segment shorter than 8 times the drop is left taut."""
    points = np.asarray(points, dtype=np.float64)
    lengths = np.linalg.norm(np.diff(points, axis=0), axis=1)
    i = int(np.argmax(lengths))
    a, b = points[i], points[i + 1]
    across = np.asarray(down, dtype=np.float64) - (b - a) / lengths[i] * float(np.asarray(down) @ (b - a) / lengths[i])
    hang = float(np.linalg.norm(across))
    if depth <= 0.0 or hang < 1e-6:
        return points, 0.0
    drop = min(depth, 0.5 * (math.inf if room is None else float(room(a, b)))) * hang
    if drop <= 1e-6 or lengths[i] < 8.0 * drop:
        return points, 0.0
    return np.vstack([points[:i + 1], ((a + b) / 2.0 + across / hang * drop)[None], points[i + 1:]]), drop


def _turns(points):
    steps = np.diff(points, axis=0)
    lengths = np.linalg.norm(steps, axis=1)
    if (lengths < 1e-9).any():
        raise RouteError(f"point {int(np.argmax(lengths < 1e-9))} {spot(points[int(np.argmax(lengths < 1e-9))])}: the segment from it is shorter than 1e-9")
    unit = steps / lengths[:, None]
    return lengths, unit, np.arccos(np.clip(np.einsum("ij,ij->i", unit[:-1], unit[1:]), -1.0, 1.0))


def _kept(count: int, lead: float, keep) -> np.ndarray:
    keep = np.zeros(count) if keep is None else np.array(keep, dtype=np.float64)
    keep[0] += lead
    keep[-1] += lead
    return keep


def _radius(point, before, after, turn: float, cap: float, room) -> float:
    """The largest radius of the arc at a corner whose tangent lengths stay within cap and whose room allows it: the
    arc stands within radius x (1 - cos(turn / 2)) of its two tangent segments, so with that much room beyond need
    measured along them it keeps need (the triangle inequality). The tangent segments grow with the radius, so the
    room can only shrink: the largest radius is found by bisection."""
    most = max(cap, 0.0) / math.tan(turn / 2.0)
    if room is None:
        return most
    depth = 1.0 - math.cos(turn / 2.0)

    def fits(radius: float) -> bool:
        t = radius * math.tan(turn / 2.0)
        return radius * depth <= min(room(point - before * t, point), room(point, point + after * t))

    if fits(most):
        return most
    low, high = 0.0, most
    for _ in range(24):
        middle = (low + high) / 2.0
        low, high = (middle, high) if fits(middle) else (low, middle)
    return low


def tangents(points, room, lead: float, keep=None, centred=None) -> np.ndarray:
    """The tangent length of the arc at each interior point of a polyline (0 where it runs straight on). Each corner
    first gets the largest radius its room allows (_radius) within the straight its two segments have to give: a
    segment's length less what it keeps straight (`keep` for each segment, and `lead` more on the first and last), or
    half of that at each end of a `centred` segment, whose kept straight stays in its middle. Where two corners'
    tangents overlap on a segment both shrink in proportion until they share it."""
    points = np.asarray(points, dtype=np.float64)
    lengths, unit, turn = _turns(points)
    free = np.maximum(lengths - _kept(len(lengths), lead, keep), 0.0)
    each = np.where(np.zeros(len(lengths), dtype=bool) if centred is None else np.asarray(centred, dtype=bool), free / 2.0, free)
    t = np.zeros(len(turn))
    for c in np.flatnonzero(turn >= STRAIGHT):
        t[c] = _radius(points[c + 1], unit[c], unit[c + 1], float(turn[c]), float(min(each[c], each[c + 1])), room) * math.tan(turn[c] / 2.0)
    share = np.ones(len(lengths))
    both = t[:-1] + t[1:]  # on segment s, between corners s - 1 and s
    share[1:-1] = np.where(both > free[1:-1], free[1:-1] / np.maximum(both, 1e-300), 1.0)
    return t * np.minimum(share[:-1], share[1:])


def arcs(points, t):
    """(curve, owner): the polyline with the arc of tangent length t[c] at each interior point c + 1, as points
    ARC to the radian, and for each curve point the corner whose arc it is on (-1 on the straights' ends). Every arc
    is tangent to both its segments."""
    points = np.asarray(points, dtype=np.float64)
    _, unit, turn = _turns(points)
    curve, owner = [points[0]], [-1]
    for c in range(len(turn)):
        corner, before, after = points[c + 1], unit[c], unit[c + 1]
        if turn[c] < STRAIGHT or t[c] < 1e-9:
            curve.append(corner)
            owner.append(c)
            continue
        radius = t[c] / math.tan(turn[c] / 2.0)
        inward = after - before * float(before @ after)
        inward /= np.linalg.norm(inward)
        centre = corner - before * t[c] + inward * radius
        for angle in np.linspace(0.0, turn[c], max(2, int(math.ceil(turn[c] * ARC))) + 1):
            curve.append(centre + radius * (before * math.sin(angle) - inward * math.cos(angle)))
            owner.append(c)
    curve.append(points[-1])
    owner.append(-1)
    curve, owner = np.array(curve), np.array(owner)
    keep = np.r_[True, np.linalg.norm(np.diff(curve, axis=0), axis=1) > 1e-9]
    return curve[keep], owner[keep]


class Filleted(NamedTuple):
    curve: np.ndarray     # (N, 3)
    owner: np.ndarray     # (N,) the corner a curve point's arc belongs to, -1 off the arcs
    t: np.ndarray         # tangent length at each interior point of the polyline
    radii: np.ndarray     # radius at each interior point, inf where the polyline runs straight on


def fillet(polyline, room, floor: float, lead: float, keep=None, centred=None) -> Filleted:
    """A polyline with its corners rounded (tangents, arcs). `room(a, b)` is the least obstacle distance along the
    segment a..b less need, or None where nothing stands near. Refuses a corner whose radius is under `floor`, naming
    the corner, its point, the radius it got and the floor."""
    polyline = np.asarray(polyline, dtype=np.float64)
    if len(polyline) < 3:
        return Filleted(polyline, np.full(len(polyline), -1), np.zeros(0), np.zeros(0))
    t = tangents(polyline, room, lead, keep, centred)
    turn = _turns(polyline)[2]
    radii = np.where(turn >= STRAIGHT, t / np.tan(np.maximum(turn, STRAIGHT) / 2.0), np.inf)
    under = np.flatnonzero(radii < floor * (1.0 - 1e-9))
    if len(under):
        c = int(under[np.argmin(radii[under])])
        raise RouteError(f"corner {c + 1} at {spot(polyline[c + 1])} turns {math.degrees(turn[c]):.1f} degrees and gets a bend of radius {radii[c]:.4g} m, under the floor {floor:.4g}: "
                         "its segments are too short or an obstacle stands too near it")
    return Filleted(*arcs(polyline, t), t, radii)


def samples(curve, spacing: float):
    """(points, arc length at each) along a polyline, its own points included, no further apart than spacing."""
    curve = np.asarray(curve, dtype=np.float64)
    lengths = np.linalg.norm(np.diff(curve, axis=0), axis=1)
    starts = np.r_[0.0, np.cumsum(lengths)]
    points, s = [curve[:1]], [np.zeros(1)]
    for i, length in enumerate(lengths):
        count = max(1, int(math.ceil(length / spacing)))
        f = np.arange(1, count + 1) / count
        points.append(curve[i][None] + (curve[i + 1] - curve[i])[None] * f[:, None])
        s.append(starts[i] + length * f)
    return np.vstack(points), np.concatenate(s)


def verify(curve, distance, need: float, lead: float, spacing: float, name: str = "the hose") -> float:
    """The least distance the curve stands from an obstacle outside its two leads (the first and last `lead` of its
    length, where it leaves its own ports). Refuses a reading under need, naming the point."""
    points, s = samples(curve, spacing)
    inside = (s >= lead) & (s <= s[-1] - lead)
    if not inside.any():
        return math.inf
    reads = np.asarray(distance(points[inside]))
    worst = int(np.argmin(reads))
    if reads[worst] < need - HELD:
        raise RouteError(f"{name} stands {float(reads[worst]):.4g} m from an obstacle at {spot(points[inside][worst])}, under the {need:.4g} m the bundle needs")
    return float(reads[worst])


def thinned(curve, gap: float) -> np.ndarray:
    """A curve without the points that stand within `gap` of the point kept before them; its two ends stay. Where two
    arcs meet tangent to tangent they can leave a straight far shorter than a tube is wide between them, and a
    section swept over it would fold; with the short straight gone the two arcs meet at one point."""
    curve = np.asarray(curve, dtype=np.float64)
    kept = [0]
    for index in range(1, len(curve)):
        if np.linalg.norm(curve[index] - curve[kept[-1]]) > gap:
            kept.append(index)
    if kept[-1] != len(curve) - 1:
        kept[-1 if len(kept) > 1 else len(kept):] = [len(curve) - 1]
    return curve[kept]


def frames(curve, up0) -> np.ndarray:
    """An up for each point of a curve, rotation minimising: the first is up0 projected off the tangent, each next the
    last reflected twice (Wang et al. 2008), so the ups do not twist about the curve. Tangents are the unit bisectors
    core.sweep stands its sections on. Refuses an up0 along the first tangent."""
    curve, up = np.asarray(curve, dtype=np.float64), np.asarray(up0, dtype=np.float64)
    steps = np.diff(curve, axis=0)
    steps = steps / np.linalg.norm(steps, axis=1)[:, None]
    tangent = np.vstack([steps[:1], steps[:-1] + steps[1:], steps[-1:]])
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    r = up - tangent[0] * float(up @ tangent[0])
    if not np.linalg.norm(r) > 1e-6 * np.linalg.norm(up):
        raise RouteError(f"up {spot(up)} runs along the curve's first tangent (or is zero)")
    r = r / np.linalg.norm(r)
    ups = [r]
    for i in range(len(curve) - 1):
        v1 = curve[i + 1] - curve[i]
        c1 = float(v1 @ v1)
        r_left = r - (2.0 / c1) * float(v1 @ r) * v1
        t_left = tangent[i] - (2.0 / c1) * float(v1 @ tangent[i]) * v1
        v2 = tangent[i + 1] - t_left
        c2 = float(v2 @ v2)
        r = r_left - (2.0 / c2) * float(v2 @ r_left) * v2 if c2 > 1e-18 else r_left
        ups.append(r)
    return np.array(ups)


def turned(points, origin, axis, degrees: float) -> np.ndarray:
    """Points turned `degrees` about the line through origin along axis, right-handed."""
    axis = np.asarray(axis, dtype=np.float64) / np.linalg.norm(axis)
    p = np.asarray(points, dtype=np.float64) - origin
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return origin + p * c + np.cross(axis, p) * s + axis[None] * (p @ axis)[:, None] * (1.0 - c)


def rolls_of(low: float, high: float, step: float) -> list:
    """low, then every step up to high, and high."""
    return [float(v) for v in np.arange(low, high - 1e-9, step)] + [float(high)]


def passes(polyline, t, j: int, origin, axis, rolls, current: float, parent, child, need: float, floor: float, lead: float, spacing: float, keep=None) -> dict:
    """A hose through a pin's rolls. `polyline` runs from the parent's side through point j, which stands on the
    pin's axis (origin, axis), to the child's side; `t` are its tangent lengths at the roll `current`. At each roll
    the points beyond j are turned about the axis by roll - current, as the child's parts are: the straights on each
    side move with their own part, and only the corner at j is rounded again, its neighbours' tangents as they were.
    The parent's side is then measured against the child's obstacles turned (`child` reads the child's parts where
    they stand at `current`, so the samples are turned back), the child's side against the parent's (`parent`), and the
    arc at j against both, all outside the leads. Refuses a roll whose bend at the pin is under the floor or whose
    reading is under need, naming the roll, the side and the reading. {rolls, worstRoll, least, lengthChange, radius}."""
    polyline, origin = np.asarray(polyline, dtype=np.float64), np.asarray(origin, dtype=np.float64)
    c, least, lengths, radius = j - 1, (math.inf, None), [], math.inf
    kept = _kept(len(polyline) - 1, lead, keep)
    for roll in rolls:
        posed = np.vstack([polyline[:j + 1], turned(polyline[j + 1:], origin, axis, roll - current)])
        back = lambda points, roll=roll: turned(points, origin, axis, current - roll)  # noqa: E731
        both = lambda points, back=back: np.minimum(np.asarray(parent(points)), np.asarray(child(back(points))))  # noqa: E731
        lengths_, unit, turn = _turns(posed)
        t_roll = np.array(t, dtype=np.float64)
        t_roll[c] = 0.0
        if turn[c] >= STRAIGHT:
            cap = min(lengths_[c] - kept[c] - (t_roll[c - 1] if c > 0 else 0.0), lengths_[c + 1] - kept[c + 1] - (t_roll[c + 1] if c + 1 < len(t_roll) else 0.0))
            bend = _radius(posed[j], unit[c], unit[c + 1], float(turn[c]), float(cap), lambda a, b, both=both: float(both(along(a, b, spacing)).min()) - need)
            if bend < floor * (1.0 - 1e-9):
                raise RouteError(f"roll {roll:g}: the bend at the pin turns {math.degrees(turn[c]):.1f} degrees and gets radius {bend:.4g} m, under the floor {floor:.4g}")
            t_roll[c], radius = bend * math.tan(turn[c] / 2.0), min(radius, bend)
        curve, owner = arcs(posed, t_roll)
        points, s = samples(curve, spacing)
        at = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))][owner == c]
        inside = (s >= lead) & (s <= s[-1] - lead)
        for side, chosen, reads in (("parent's side", inside & (s < at[0]), lambda p, back=back: np.asarray(child(back(p)))),
                                    ("child's side", inside & (s > at[-1]), parent),
                                    ("bend at the pin", inside & (s >= at[0]) & (s <= at[-1]), both)):
            if chosen.any():
                reading = float(np.asarray(reads(points[chosen])).min())
                if reading < need - HELD:
                    raise RouteError(f"roll {roll:g}: the hose's {side} stands {reading:.4g} m from the parts on the other side of the pin, under the {need:.4g} m the bundle needs")
                least = min(least, (reading, float(roll)))
        lengths.append(float(s[-1]))
    return {"rolls": len(lengths), "worstRoll": least[1], "least": least[0], "lengthChange": max(lengths) - min(lengths), "radius": radius}
