"""The path of a hose: from waypoints and a distance oracle to a curve with frames. numpy only, tested without
Blender (tests/test_route.py); brokkr_kitbash.hose is the bpy around it (docs/kitbash.md, Hoses between sockets).

A `distance` is a callable over (N, 3) points that answers how far each stands from the nearest obstacle; the caller
owns what an obstacle is and may cap the answer. `need` is how far a hose's centre line must stay from every
obstacle: the bundle's half width plus its clearance.

A leg between two waypoints is searched on a voxel grid of the box around them (grid, wavefront), then pulled taut
(pull). That polyline is a seed and no more: where its vertices stand follows the grid's lattice, so whether its
corners have straight enough for their bends does too. relax then moves, drops and adds vertices in continuous
space until every segment has the straight its corners' tangents take at the floor radius (strain), each move kept
only if the oracle proves its segments clear; tangents gives every corner its floor's tangent before any corner gets
more. leaves is the one proof of a bundle too stiff: a curve that bends no tighter than the floor cannot get out of
what stands about the end of a fitting's lead. A voxel is free when it stands need plus half a voxel's diagonal from every obstacle: distance changes by at
most the distance moved, so every point of a step between two neighbouring free voxels keeps need. The same bound is
what every measurement of a line rests on (measure): a reading answers for the piece around it, less half the piece's
length, and pieces are halved until that proves need, so nothing thinner than the spacing of some samples can stand
unseen between them; no measurement depends on the search's step. The legs joined are one polyline; fillet rounds its
corners, each by the largest arc its measured room allows, and verify measures the curve. sag lowers the middle of a leg
by what its room allows. passes turns the part of a polyline beyond a point on a pin's axis through the pin's rolls,
each roll answering for the rolls about it by what a point can move within them. frames gives the rotation-minimising ups the tubes are swept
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


class Blocked(RouteError):
    """A refusal that rests on where a waypoint stands, not on a search: no other grid lifts it."""


NEIGHBOURS = [(i, j, k) for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1) if (i, j, k) != (0, 0, 0)]
REACH = math.sqrt(3.0) / 2.0  # of a voxel: how far a point of a step between two neighbouring voxels can stand from the nearer one
STRAIGHT = 1e-9  # radians: a corner that turns less is no corner
HELD = 1e-9  # metres under need that a reading may stand and hold it
FINE = 1e-3  # metres: the shortest piece measure halves to; a line must keep need by half of this to be proven
BEND = 1.0 - math.cos(math.pi / 4.0)  # of a radius: how far the arc of a quarter turn stands from its tangent segments
ARC = 24  # arc segments a radian of turn
STIFF = math.radians(170.0)  # a turn past this is priced as this one: its tangent at the floor is already 11 floors long
AXES = [np.array(v, dtype=np.float64) for v in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]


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


def _grow(front: np.ndarray) -> np.ndarray:
    """The 26 neighbours of a front's voxels, by array shifts."""
    n, padded, grown = front.shape, np.pad(front, 1), np.zeros(front.shape, dtype=bool)
    for i, j, k in NEIGHBOURS:
        grown |= padded[1 + i:1 + i + n[0], 1 + j:1 + j + n[1], 1 + k:1 + k + n[2]]
    return grown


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
        front = _grow(front) & free & (waves == unreached)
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


class Measured(NamedTuple):
    least: float       # the least reading taken; of a measure that fell short, the reading that fell short
    where: np.ndarray  # the point it was taken at
    short: bool        # a piece is not proven to keep need


def measure(a, b, distance, need: float, rate: float = 1.0, within: float | None = None) -> Measured:
    """The segments a[i]..b[i] measured so that what stands between two readings is bounded, not sampled. A piece's
    middle reads d, and a reading changes by at most `rate` times the distance moved (1 for a distance to obstacles),
    so every point of a piece of length L reads at least d - rate x L / 2. A piece whose bound holds need is proven;
    one whose middle reads under need falls short; any other is halved, down to FINE, where a piece still unproven
    falls short too: a measure that is not short has proven need of every point, and a line that keeps need by under
    rate x FINE / 2 is refused with the ones that do not keep it. With `within`, pieces are halved further until each
    one's bound is within that much of the least reading (or the piece is FINE long): least less `within` then bounds
    every point from below."""
    a, b = np.atleast_2d(np.asarray(a, dtype=np.float64)), np.atleast_2d(np.asarray(b, dtype=np.float64))
    least, where = math.inf, None
    while len(a):
        middle, length = (a + b) / 2.0, np.linalg.norm(b - a, axis=1)
        reads = np.asarray(distance(middle), dtype=np.float64)
        bound = reads - rate * length / 2.0
        unproven = bound < need - HELD
        short = np.flatnonzero(unproven & ((reads < need - HELD) | (length <= FINE)))
        if len(short):
            worst = int(short[np.argmin(reads[short])])
            return Measured(float(reads[worst]), middle[worst], True)
        if reads.min() < least:
            least, where = float(reads.min()), middle[int(np.argmin(reads))]
        again = unproven if within is None else unproven | ((bound < least - within) & (length > FINE))
        a, b = np.concatenate([a[again], middle[again]]), np.concatenate([middle[again], b[again]])
    return Measured(least, where, False)


def falls(reading: float, need: float) -> str:
    """How a reading that fell short of need reads in a refusal."""
    return (f"under the {need:.4g} m the bundle needs" if reading < need - HELD else
            f"too near the {need:.4g} m the bundle needs to prove it of what stands between two readings")


def clear(a, b, distance, need: float, rate: float = 1.0) -> bool:
    return not measure(a, b, distance, need, rate).short


def room(a, b, distance, need: float) -> float:
    """What every point of the segment a..b stands beyond need, less what verify needs to prove an arc that uses it
    all: the least reading of a measure within FINE, less FINE for its bound and half of FINE more."""
    return measure(a, b, distance, -math.inf, within=FINE).least - need - 1.5 * FINE


def span(curve, low: float, high: float) -> np.ndarray:
    """The part of a polyline between two lengths along it; no point when low is not under high."""
    curve = np.asarray(curve, dtype=np.float64)
    s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))]
    low, high = max(low, 0.0), min(high, float(s[-1]))
    if not low < high:
        return curve[:0]
    ends = np.stack([np.interp((low, high), s, curve[:, axis]) for axis in range(3)], axis=1)
    return np.vstack([ends[:1], curve[(s > low) & (s < high)], ends[1:]])


def pull(points, distance, need: float, rate: float = 1.0) -> np.ndarray:
    """A polyline pulled taut: from each kept point, the farthest later point in clear sight (the line between them
    swept at need); the next point when none is."""
    points = np.asarray(points, dtype=np.float64)
    kept, i = [points[0]], 0
    while i < len(points) - 1:
        j = len(points) - 1
        while j > i + 1 and not clear(points[i], points[j], distance, need, rate):
            j -= 1
        kept.append(points[j])
        i = j
    return np.array(kept)


def leg(a, b, occupancy, distance, need: float, step: float, margin: float, limit: int, name: str, pad: float = 0.0, offset=(0.0, 0.0, 0.0)):
    """(the pulled polyline from a to b, the voxels searched): a grid over the two ends' box plus margin, free where
    `occupancy` reads need plus pad plus REACH of a voxel, a wavefront between the free voxels beside the ends, pulled
    against `distance`. `pad` is room kept beyond need for the bends the leg's corners will get: a line pulled at
    need alone grazes what it wraps, and the corner there has no room for an arc. Within twice pad of an end the pull
    asks for half the distance from that end instead, since an end stands where it is given. `offset`, in steps along
    each axis, moves the lattice's origin: the polyline is a seed whose vertices follow the lattice, and another origin
    gives another seed. Refuses, naming the leg: an end nearer an obstacle than need (Blocked: no grid lifts that), an
    end with no free voxel in sight beside it, a box over the limit, and no way through."""
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    for label, point in (("start", a), ("end", b)):
        reads = float(np.asarray(distance(point[None]))[0])
        if reads < need - HELD:
            raise Blocked(f"{name}: its {label} {spot(point)} stands {reads:.4g} m from an obstacle, under the {need:.4g} m the bundle needs")
    try:
        cells = grid(np.minimum(a, b) - margin - step * np.asarray(offset, dtype=np.float64), np.maximum(a, b) + margin, step, occupancy, need + pad + REACH * step, limit)
    except RouteError as error:
        raise RouteError(f"{name}: {error}") from None
    ends = []
    for label, point in (("start", a), ("end", b)):
        middle = np.clip(np.round((point - cells.lo) / step).astype(int), 0, np.array(cells.free.shape) - 1)
        beside = [tuple(int(v) for v in middle + np.array(d)) for d in [(0, 0, 0)] + NEIGHBOURS]
        beside = [m for m in beside if all(0 <= m[axis] < cells.free.shape[axis] for axis in range(3)) and cells.free[m]]
        beside.sort(key=lambda m: float(np.linalg.norm(cells.lo + step * np.array(m) - point)))
        seen = [m for m in beside if clear(point, cells.lo + step * np.array(m), distance, need)]
        if not seen:
            raise RouteError(f"{name}: no free voxel stands in sight of its {label} {spot(point)}: an obstacle is nearer it than {need + pad + REACH * step:.4g} m on every side")
        ends.append(seen[0])
    try:
        way = wavefront(cells.free, ends[0], ends[1])
    except RouteError as error:
        raise RouteError(f"{name}: {error}") from None
    padded = distance if pad <= 0.0 else lambda p: np.asarray(distance(p)) - np.minimum(pad, 0.5 * np.minimum(np.linalg.norm(p - a, axis=1), np.linalg.norm(p - b, axis=1)))
    return pull(np.vstack([a[None], cells.lo + step * np.array(way, dtype=np.float64), b[None]]), padded, need, 1.0 if pad <= 0.0 else 1.5), int(cells.free.size)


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


def _straights(lengths, lead: float, keep, centred):
    """(free, each, centred) of a polyline's segments: the straight a segment has to give its corners' tangents (its
    length less what it keeps: `keep`, and `lead` more on the first and last), and what one end of it may take: all of
    it, or half on a centred segment, whose kept straight stays in its middle."""
    free = np.maximum(lengths - _kept(len(lengths), lead, keep), 0.0)
    centred = np.zeros(len(lengths), dtype=bool) if centred is None else np.asarray(centred, dtype=bool)
    return free, np.where(centred, free / 2.0, free), centred


def _floors(turn, floor: float, least) -> np.ndarray:
    """The tangent length each corner needs: its turn's at the floor radius, and `least` where that is more (a corner
    that will turn further than it does here: the one at a pin)."""
    need = floor * np.tan(np.minimum(turn, STIFF) / 2.0)
    return need if least is None else np.maximum(need, np.asarray(least, dtype=np.float64))


def tangents(points, room, lead: float, keep=None, centred=None, floor: float = 0.0, least=None) -> np.ndarray:
    """The tangent length of the arc at each interior point of a polyline (0 where it runs straight on). Each corner
    first gets the largest radius its room allows (_radius) within the straight its two segments have to give
    (_straights). Where two corners' tangents overlap on a segment, each keeps what it needs (_floors: its tangent at
    `floor`, or `least`) and what the segment has beyond that is shared in proportion to what each asked beyond its
    need; a corner holds its `least` of a segment even where its arc here is shorter. Where the two needs do not fit
    the segment both shrink in proportion, and fillet refuses the corner."""
    points = np.asarray(points, dtype=np.float64)
    lengths, unit, turn = _turns(points)
    free, each, _ = _straights(lengths, lead, keep, centred)
    t = np.zeros(len(turn))
    for c in np.flatnonzero(turn >= STRAIGHT):
        t[c] = _radius(points[c + 1], unit[c], unit[c + 1], float(turn[c]), float(min(each[c], each[c + 1])), room) * math.tan(turn[c] / 2.0)
    need = _floors(turn, floor, least)
    claim = np.maximum(t, need)
    held = claim.copy()
    for s in range(1, len(lengths) - 1):  # segment s, between corners s - 1 and s
        both, needs = claim[s - 1] + claim[s], need[s - 1] + need[s]
        if both > free[s]:
            for c in (s - 1, s):
                held[c] = min(held[c], need[c] + (claim[c] - need[c]) * (free[s] - needs) / (both - needs) if needs <= free[s] else claim[c] * free[s] / both)
    return np.minimum(t, held)


def strain(points, floor: float, lead: float, keep=None, centred=None, least=None) -> np.ndarray:
    """For each segment of a polyline, the straight its corners' tangents take at the floor radius beyond what the
    segment has to give (_straights, _floors); all 0 where every corner has the straight for its bend. What fillet
    refuses for want of straight, as lengths relax can lower."""
    lengths, _, turn = _turns(np.asarray(points, dtype=np.float64))
    free, each, centred = _straights(lengths, lead, keep, centred)
    need = _floors(turn, floor, least)
    first, last = np.r_[0.0, need], np.r_[need, 0.0]  # of the corner a segment starts at, and the one it ends at
    return np.where(centred, np.maximum(first - each, 0.0) + np.maximum(last - each, 0.0), np.maximum(first + last - free, 0.0))


def relax(points, tags, cost, clear, reach: float, rounds: int = 64):
    """(points, tags) of a polyline refined in continuous space until `cost(points, tags)`, an amount for each
    segment, is all 0 or nothing tried lowers its sum. A vertex whose tag is None is free; the others stay. Each round
    tries, about the segments that cost: a free vertex dropped; a free vertex moved by a length (first `reach`) along
    each axis and along its two segments; and a vertex added at a segment's middle, moved that length along an axis.
    The try that lowers the sum most among those whose changed segments `clear(a, b)` proves is kept; with none, the
    length is halved, down to FINE. The oracle alone says what is clear: no lattice is read."""
    points, tags = np.asarray(points, dtype=np.float64), list(tags)

    def price(p, g):
        try:
            return float(np.sum(cost(p, g)))
        except RouteError:  # two vertices on one point
            return math.inf

    now, delta, most = price(points, tags), float(reach), len(points) + 4
    for _ in range(rounds):
        if not 0.0 < now < math.inf or delta < FINE:
            break
        strained = np.flatnonzero(np.asarray(cost(points, tags)) > 0.0)
        tries = []
        for v in sorted({v for s in strained for v in range(s - 1, s + 3) if 0 < v < len(points) - 1 and tags[v] is None}):
            tries.append((np.delete(points, v, axis=0), tags[:v] + tags[v + 1:], (v - 1,)))
            along = [(points[v + side] - points[v]) / max(float(np.linalg.norm(points[v + side] - points[v])), 1e-12) for side in (-1, 1)]
            for way in AXES + along + [-d for d in along]:
                moved = points.copy()
                moved[v] += delta * way
                tries.append((moved, tags, (v - 1, v)))
        if len(points) < most:
            for s in sorted({q for s in strained for q in (s - 1, s, s + 1) if 0 <= q < len(points) - 1}):
                for way in AXES:
                    tries.append((np.insert(points, s + 1, (points[s] + points[s + 1]) / 2.0 + delta * way, axis=0), tags[:s + 1] + [None] + tags[s + 1:], (s, s + 1)))
        priced = sorted(((price(p, g), index) for index, (p, g, _) in enumerate(tries)), key=lambda row: row[0])
        for value, index in priced:
            if not value < now - 1e-12:
                delta /= 2.0
                break
            p, g, changed = tries[index]
            if all(clear(p[q], p[q + 1]) for q in changed):
                now, points, tags = value, p, g
                break
        else:
            delta /= 2.0
    return points, tags


def leaves(point, heading, floor: float, distance, need: float, cells: int = 6) -> bool:
    """Whether a curve that bends no tighter than `floor` and keeps need can get 2 floors away from `point`, which it
    leaves along `heading`. False is a proof that none can: the bundle is too stiff for the room there.

    Until such a curve is pi floors long it stays out of every ball of radius floor that touches its line at the
    point and never falls behind the point (it has gone floor x sin(length / floor) along its heading), and by then
    it stands at least 2 floors from the point (Schwarz's bound on a curve's chord; Dubins, "On curves of minimal
    length with a constraint on average curvature", Amer. J. Math. 79, 1957). So it reaches the sphere of 2 floors
    through points that keep need, stand outside those balls and are not behind the point. On voxels of floor / cells
    a voxel is open unless its centre reads under need less REACH of a voxel, or stands more than that inside the
    balls or behind the point: every point of such a curve then lies in an open voxel, and neighbouring points in neighbouring voxels.
    When no open voxel on the sphere is joined to the point's, no curve exists; the grid sets how often the proof is
    found, never whether it is true."""
    point, heading = np.asarray(point, dtype=np.float64), np.asarray(heading, dtype=np.float64) / np.linalg.norm(heading)
    step, n = floor / cells, 4 * cells + 3  # 2 floors and a voxel each way
    axis = step * (np.arange(n) - (n - 1) / 2.0)
    offsets = np.stack(np.meshgrid(axis, axis, axis, indexing="ij"), axis=-1).reshape(-1, 3)
    along = offsets @ heading
    inside = floor - np.sqrt((np.linalg.norm(offsets - along[:, None] * heading, axis=1) - floor) ** 2 + along ** 2)
    opened = ((np.asarray(distance(point + offsets)) >= need - REACH * step) & (inside <= REACH * step) & (along >= -REACH * step)).reshape(n, n, n)
    reached = np.zeros((n, n, n), dtype=bool)
    reached[(n - 1) // 2, (n - 1) // 2, (n - 1) // 2] = True
    while True:
        front = _grow(reached) & opened & ~reached
        if not front.any():
            break
        reached |= front
    return bool((reached.reshape(-1) & (np.linalg.norm(offsets, axis=1) >= 2.0 * floor - REACH * step)).any())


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


def fillet(polyline, room, floor: float, lead: float, keep=None, centred=None, least=None) -> Filleted:
    """A polyline with its corners rounded (tangents, arcs). `room(a, b)` is the least obstacle distance along the
    segment a..b less need, or None where nothing stands near. `least` is the tangent length a corner holds of its
    segments whatever it turns here. Refuses a corner whose radius is under `floor`, naming the corner, its point, the
    radius it got, the floor and what this polyline lacks there: it speaks of this polyline, not of every route."""
    polyline = np.asarray(polyline, dtype=np.float64)
    if len(polyline) < 3:
        return Filleted(polyline, np.full(len(polyline), -1), np.zeros(0), np.zeros(0))
    t = tangents(polyline, room, lead, keep, centred, floor, least)
    turn = _turns(polyline)[2]
    radii = np.where(turn >= STRAIGHT, t / np.tan(np.maximum(turn, STRAIGHT) / 2.0), np.inf)
    under = np.flatnonzero(radii < floor * (1.0 - 1e-9))
    if len(under):
        c = int(under[np.argmin(radii[under])])
        lengths, unit, _ = _turns(polyline)
        each = _straights(lengths, lead, keep, centred)[1]
        straight, tangent, depth = float(min(each[c], each[c + 1])), floor * math.tan(turn[c] / 2.0), floor * (1.0 - math.cos(turn[c] / 2.0))
        if straight < tangent:
            why = (f"the corner's segments leave {straight:.4g} m of straight for the {tangent:.4g} m its tangent takes at the floor "
                   "(a lower bend, thinner hoses, or ends, clamps and the pin point further apart)")
        elif room is not None and _radius(polyline[c + 1], unit[c], unit[c + 1], float(turn[c]), straight, room) < floor * (1.0 - 1e-9):
            stands = min(room(polyline[c + 1] - unit[c] * tangent, polyline[c + 1]), room(polyline[c + 1], polyline[c + 1] + unit[c + 1] * tangent))
            why = (f"the route passes too near an obstacle to bend here: its segments stand {max(stands, 0.0):.4g} m clear beyond what the bundle needs and the arc at the floor takes {depth:.4g} "
                   "(a lower bend, more room about the obstacle, or a clamp that leads the hose wide of it)")
        else:
            why = "it shares a segment with the corner beside it and their tangents do not both fit on it (a lower bend, or the two further apart)"
        raise RouteError(f"corner {c + 1} at {spot(polyline[c + 1])} turns {math.degrees(turn[c]):.1f} degrees and gets a bend of radius {radii[c]:.4g} m, under the floor {floor:.4g}: {why}")
    return Filleted(*arcs(polyline, t), t, radii)


def verify(curve, distance, need: float, lead: float, name: str = "the hose") -> float:
    """The least distance the curve stands from an obstacle outside its two leads (the first and last `lead` of its
    length, where it leaves its own ports), within half of FINE (measure). Refuses a curve not proven to keep need at
    every point, naming the point."""
    curve = np.asarray(curve, dtype=np.float64)
    inside = span(curve, lead, float(np.linalg.norm(np.diff(curve, axis=0), axis=1).sum()) - lead)
    if len(inside) < 2:
        return math.inf
    swept = measure(inside[:-1], inside[1:], distance, need, within=FINE / 2.0)
    if swept.short:
        raise RouteError(f"{name} stands {swept.least:.4g} m from an obstacle at {spot(swept.where)}, {falls(swept.least, need)}")
    return swept.least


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


def sharpest_turn(before, after, axis, low: float, high: float) -> float:
    """The largest turn, in radians, from the unit `before` to the unit `after` turned about `axis` by any angle of
    low..high degrees. The turn's cosine is a + b cos + c sin of the angle, least at one angle of a full turn: the
    largest turn is there where the range holds that angle, and at an end of the range where it does not."""
    axis = np.asarray(axis, dtype=np.float64) / np.linalg.norm(axis)
    along = axis * float(after @ axis)
    a, b, c = float(before @ along), float(before @ (after - along)), float(before @ np.cross(axis, after))
    worst = math.degrees(math.atan2(-c, -b))
    angles = [low, high] + [worst + 360.0 * k for k in range(-2, 3) if low < worst + 360.0 * k < high]
    return max(math.acos(max(-1.0, min(1.0, a + b * math.cos(math.radians(v)) + c * math.sin(math.radians(v))))) for v in angles)


def rolls_of(low: float, high: float, step: float) -> list:
    """low, then every step up to high, and high."""
    return [float(v) for v in np.arange(low, high - 1e-9, step)] + [float(high)]


def passes(polyline, t, j: int, origin, axis, rolls, finest: float, current: float, parent, child, need: float, floor: float, lead: float, keep=None) -> dict:
    """A hose through a pin's rolls, every roll between the first and last of `rolls` and not those alone. `polyline`
    runs from the parent's side through point j, which stands on the pin's axis (origin, axis), to the child's side;
    `t` are its tangent lengths at the roll `current`. The points beyond j turn about the axis with the child's parts
    and the straights and bends on each side move with their own part; only the corner at j is rounded again.

    Each roll of `rolls` answers for a bin: the rolls nearer it than any other. Within a bin of half width w a point
    that stands rho from the axis moves at most rho x w against the other side's parts, so its reading against them
    counts for that much less (`parent` and `child` read each side's parts where they stand at `current`; samples are
    turned back for the child's). The bend at the pin has one radius through a bin, the largest that fits at the bin's
    sharpest turn (sharpest_turn, over the bin's rolls): its arc then stands within radius x (1 - cos(turn / 2)) of its two tangent segments, which are swept
    for need and that much more. Everything else outside the leads is swept for need (measure). A bin that falls short
    is halved and measured at each half's middle, down to `finest` degrees of half width, where it is refused, naming
    the roll, the side, the point and the reading; so is a bin whose bend at the pin has no room for the floor.
    {rolls: how many were measured, worstRoll, least: the least reading, each less what its point moves within its
    bin, lengthChange, radius}."""
    polyline, origin = np.asarray(polyline, dtype=np.float64), np.asarray(origin, dtype=np.float64)
    axis = np.asarray(axis, dtype=np.float64) / np.linalg.norm(axis)
    c, least, lengths, radius = j - 1, (math.inf, None), [], math.inf
    off = float(np.linalg.norm(np.cross(polyline[j] - origin, axis)))
    if off > 1e-6:  # a point counted wrong (a sag's point before it, say) would turn the hose about a point it does not pass
        raise RouteError(f"point {j} {spot(polyline[j])} of the hose stands {off:.4g} m off the pin's axis: the hose passes the pin at a point on it")
    kept, sharp = _kept(len(polyline) - 1, lead, keep), np.array(t, dtype=np.float64)
    sharp[c] = 0.0
    rolls = [float(v) for v in rolls]
    edges = [rolls[0]] + [(u + v) / 2.0 for u, v in zip(rolls, rolls[1:])] + [rolls[-1]]
    bins = [(edges[k + 1], edges[k], roll) for k, roll in reversed(list(enumerate(rolls)))]  # a stack: the lowest roll is measured first
    while bins:
        high, low, roll = bins.pop()
        half = max(high - roll, roll - low)
        width = math.radians(half)
        posed = np.vstack([polyline[:j + 1], turned(polyline[j + 1:], origin, axis, roll - current)])
        back = lambda points, roll=roll: turned(points, origin, axis, current - roll)  # noqa: E731
        moves = lambda points: np.linalg.norm(np.cross(points - origin, axis), axis=1) * width  # noqa: E731
        sides = {"parent's side": lambda p: np.minimum(np.asarray(parent(p)), np.asarray(child(back(p))) - moves(p)),
                 "child's side": lambda p: np.minimum(np.asarray(child(back(p))), np.asarray(parent(p)) - moves(p))}
        lengths_, unit, turn = _turns(posed)
        corner, sharpest = posed[j], min(sharpest_turn(unit[c], unit[c + 1], axis, low - roll, high - roll), math.pi - 1e-6)
        cap = min(lengths_[c] - kept[c] - (sharp[c - 1] if c > 0 else 0.0), lengths_[c + 1] - kept[c + 1] - (sharp[c + 1] if c + 1 < len(sharp) else 0.0))

        def fits(bend: float):
            """None, or (side, the measure that fell short, the dip) of the bend's two tangent segments at the bin's sharpest turn."""
            reach, depth = bend * math.tan(sharpest / 2.0), bend * (1.0 - math.cos(sharpest / 2.0))
            for side, a, b in (("parent's side", corner - unit[c] * reach, corner), ("child's side", corner, corner + unit[c + 1] * reach)):
                swept = measure(a, b, sides[side], need + depth, 1.0 + width)
                if swept.short:
                    return side, swept, depth
            return None

        failed, bend, reach = None, math.inf, 0.0
        if sharpest >= STRAIGHT:
            most = max(cap, 0.0) / math.tan(sharpest / 2.0)
            if most < floor * (1.0 - 1e-9):
                failed = (f"the bend at the pin turns up to {math.degrees(sharpest):.1f} degrees and its segments leave room for a radius of {most:.4g} m, under the floor {floor:.4g}", None)
            else:
                short = fits(floor)
                if short is not None:
                    failed = (f"the bend at the pin turns up to {math.degrees(sharpest):.1f} degrees and at the floor radius {floor:.4g} its arc can dip {short[2]:.4g} m; "
                              f"the hose's {short[0]} beside it", short[1], need + short[2])
                else:
                    bend, high_ = floor, most
                    for _ in range(12 if fits(most) is not None else 0):
                        middle = (bend + high_) / 2.0
                        bend, high_ = (middle, high_) if fits(middle) is None else (bend, middle)
                    bend = bend if high_ < most else most
                    reach = bend * math.tan(sharpest / 2.0)
        curve, owner = arcs(posed, sharp)
        s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))]
        at = float(s[np.flatnonzero(owner == c)[0]])
        for side, part in (("parent's side", span(curve, lead, at - reach)), ("child's side", span(curve, at + reach, float(s[-1]) - lead))):
            if failed is None and len(part) >= 2:
                swept = measure(part[:-1], part[1:], sides[side], need, 1.0 + width)
                if swept.short:
                    failed = (f"the hose's {side}", swept, need)
                else:
                    least = min(least, (swept.least, float(roll)))
        if failed is None:
            radius = min(radius, bend)
            lengths.append(float(s[-1]) + (0.0 if not math.isfinite(bend) else bend * (float(turn[c]) - 2.0 * math.tan(float(turn[c]) / 2.0))))
            continue
        if half > finest and high > low:
            bins += [(high, (low + high) / 2.0, (low + 3.0 * high) / 4.0), ((low + high) / 2.0, low, (3.0 * low + high) / 4.0)]
            continue
        through = f" through the {half:.3g} degrees either side of it" if half > 0.0 else ""
        if failed[1] is None:
            raise RouteError(f"roll {roll:.4g}: {failed[0]}{through}")
        swept, bar = failed[1], failed[2]
        raise RouteError(f"roll {roll:.4g}: {failed[0]} reads {swept.least:.4g} m from the parts about the pin at {spot(swept.where)}, counting the {float(moves(swept.where[None])[0]):.4g} m it can move against the other side's{through}: "
                         f"{falls(swept.least, bar)}")
    return {"rolls": len(lengths), "worstRoll": least[1], "least": least[0], "lengthChange": max(lengths) - min(lengths), "radius": radius}
