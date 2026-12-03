"""Rams and linkages across a one-axis hinge: numpy and the standard library only, and nothing from the package, so
a rig, a runtime or a test loads this file alone. Signed, the mesh oracle, asks for Blender's BVH tree when one is
made and not before.

A Mechanism is the record of one hinge's drive: the hinge (pivot, unit axis, lo and hi in degrees, positive
right-handed about the axis), a kind, and pins, each in its own body's rest frame (the pose at angle 0, where
every body's frame is the parent's).

    direct      the ram runs from a on the parent to b on the child.
    four_bar    a rocker pinned on the parent at `rocker` (R) carries the pin p; a coupler joins p to c on the child;
                the ram runs from a on the parent to d on the rocker, and d is p (the excavator bucket linkage).
    bell_crank  the same loop with d elsewhere on the rocker.

Every pose quantity is a pure function of (record, angle): pose() holds no solve state. The loop is solved in the
plane across the axis; a pin's coordinate along the axis only says where its member stands: the rocker bars at R's,
the coupler bar at c's, the ram at a's plus each of `offsets`.

    pose(m, degrees)                      every body's rotation, the ram's base and eye, L, dL/dtheta, per angle
    length(m, degrees)                    pin-to-pin ram length
    barrel_length(m, ram)                 the barrel the range's shorter end leaves room for
    extension(m, ram, degrees)            rod extension from closed
    fit(m, ram, ...)                      the gates over the range: assembly, stroke, arm, load, clearance
    clearance(m, ram, degrees, distance)  the clearance gate's reading at any angles, per member and part
    search(kind, hinge, ram, seats, ...)  the best of a seat grid, or the tally and the nearest miss
    record(m, ram), from_record           the JSON record a rig or runtime drives from
    swept(fit, body, ...)                 points of the swept ram's surface in a body's rest frame
    winding(vertices, triangles, points)  the generalized winding number of a triangle soup about points
    inside(vertices, triangles, points)   whether points are inside it: the number is 0.5 or more
    weld(vertices, tolerance)             the vertex each vertex is read as: those within the tolerance are one
    solids(part, vertices, faces)         the closed, outward wound solids of a part, or the refusal
    placed(vertices, faces, matrix)       a local mesh carried by a matrix, turned back where it mirrors
    Signed(shells, cap)                   the distance oracle over meshes, signed by the winding number

Clearance. The record names the mechanism's `parts`, each a piece of one body (part -> the body whose rest frame
it turns with: a thigh's core, the bracket that carries the rocker's pivot, a link's plates, a pin), and `touch`:
for each member of MEMBERS[kind], zones (part, pin, radius, depth). Every member meets every part. A zone lowers
what the member's samples keep from one part, and only within `radius` of the axis of `pin`, one of the member's
own (RIDES), measured across the hinge axis: there a sample may come as near the part as -depth and no nearer.
The part is one of a body that pin joins (JOINS: a the parent; the rocker's pivot the parent and the rocker; p the
rocker and the coupler; c the coupler and the child; b the child; d the rocker), or the record is refused: what a
member meets at a pin is of the bodies pinned there, and a part of any other body is never let near it.
depth is 0 for what is stacked beside the member on the pin (a plate, the bracket or horn the pin stands in: the
member's axis stays outside it, so a pin whose place along the axis is inside the part it claims to stand beside
is refused), the pin's radius for the pin through the member's eye, half the thickness for the member's own plate
or clevis. Beyond the radius the pair is checked like any other; nothing is exempt by a name, a length or the
member's own body. Every body of the kind owns at least one part, or the gate refuses.

A zone is bounded by its member. Its radius and its depth are finite and no more than the member's length from pin
to pin (a bar's between its pins; the ram's at the most its pins allow), which the record refuses by its pins
alone; its depth is no more than the member's eye on that pin (Ram.eye: e_a at the base, e_b at the rod's eye,
link_r on a bar), which from_record and the gate refuse, a world's answer included. Between two samples of which
either is in a zone, the gate does not trust the spacing: it halves the segment until the readings at its ends
prove it holds -depth throughout (see _between), so a part of any thickness that the axis crosses there is read.

The oracle is distance(part, points) -> distances, points (N, 3) in the rest frame of the part's body. A distance
is signed: negative inside the part, by any depth. The oracle may cap what it returns at Ram.reach(spacing),
outside a part only: a point inside reads negative however deep it lies. An oracle that cannot tell inside from
outside (a nearest-surface query on an open mesh) raises instead of answering; nan is refused here. It never reads
more than the true distance: the gate's proof between samples is that a distance changes by no more than the way
between two points.

A RamError of a gate (assembly, stroke, toggle, arm, load, clash) names the angle and the pin; one of the record
or of a call (an unknown kind, a range, a grid over the limit, a version) names the pin or the field it refuses.
"""
import itertools
import math
from dataclasses import dataclass, field, fields, replace

import numpy as np

KINDS = ("direct", "four_bar", "bell_crank")
BODIES = {"direct": ("parent", "child"), "four_bar": ("parent", "child", "rocker", "coupler"),
          "bell_crank": ("parent", "child", "rocker", "coupler")}
PINS = {"direct": ("a", "b"), "four_bar": ("a", "rocker", "p", "c", "d"), "bell_crank": ("a", "rocker", "p", "c", "d")}
MEMBERS = {"direct": ("barrel", "rod"), "four_bar": ("barrel", "rod", "rocker", "coupler"),
           "bell_crank": ("barrel", "rod", "rocker", "coupler", "rocker arm")}
EYE = {"direct": "b", "four_bar": "d", "bell_crank": "d"}        # the pin the rod's eye rides
RIDES = {kind: {"barrel": ("a", EYE[kind]), "rod": ("a", EYE[kind]), "rocker": ("rocker", "p"), "coupler": ("p", "c"), "rocker arm": ("rocker", "d")}
         for kind in KINDS}                                        # member -> the pins at its start and its end
JOINS = {kind: {"a": ("parent",), "b": ("child",)} if kind == "direct" else
         {"a": ("parent",), "rocker": ("parent", "rocker"), "p": ("rocker", "coupler"), "c": ("coupler", "child"), "d": ("rocker",)}
         for kind in KINDS}                                        # pin -> the bodies it joins: only their parts are zoned about it
GATES = ("assembly", "stroke", "toggle", "arm", "load", "clash")
SCHEMA, VERSION = "brokkr.ram", 2
ZONE = ("part", "pin", "radius", "depth")           # a zone of `touch`, as the record writes it
BAND = 1e-9        # the loop is refused within this of a dead centre of the rocker and coupler
WELD = 3e-4        # of a part's extent: vertices no farther apart than this along every axis are one vertex to `solids`
NUDGE = 1e-6       # of a part's extent: how far off a face's centroid its two sides are read
THIN = 1.1e-4      # of a part's extent cubed: a region winding -1 where no solid's volume is negative is let be when it holds less
FINE = 64          # in a zone a segment between samples is halved down to spacing / FINE


class RamError(ValueError):
    """A refusal: the mechanism kind, the gate, the angle and the pin it failed at. `fit` holds the readings when
    the gates got far enough to take them."""

    def __init__(self, kind, gate, message, angle=None, pin=None, fit=None):
        where = (f" at {angle:g} deg" if angle is not None else "") + (f" (pin {pin})" if pin else "")
        super().__init__(f"{kind} ram: {gate}{where}: {message}")
        self.kind, self.gate, self.angle, self.pin, self.fit = kind, gate, angle, pin, fit


def _number(kind, name, value, least=None):
    """A record's number: an int or a float, finite, never a bool, a string or null; above `least` when given."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise RamError(kind, "record", f"a finite number, got {value!r}", pin=name)
    if least is not None and not value > least:
        raise RamError(kind, "record", f"a number greater than {least:g}, got {value!r}", pin=name)
    return float(value)


@dataclass
class Ram:
    """A ram's proportions. Lengths default from the bore radius. Every one is a finite number and the bore is
    greater than 0, or the ram is refused naming the field (as the ram of `any` kind: a ram knows none)."""
    bore: float
    rod: float = None          # rod radius
    barrel_r: float = None     # barrel outer radius
    e_a: float = None          # base pin centre to the barrel's back end
    e_b: float = None          # rod eye centre to the rod's shoulder (what stays out of the barrel, closed)
    gland: float = None        # piston and gland: barrel length that is not stroke
    over: float = None         # spare travel at each end of the stroke
    tail: float = 0.0          # trunnion mount: barrel behind the base pin (replaces e_a)
    min_arm: float = None      # least effective arm |dL/dtheta|, length per radian
    gap: float = None          # least clearance to a body
    link_r: float = None       # half thickness of a rocker or coupler bar
    max_load: float = 3.0      # greatest coupler pin load per unit ram force

    def __post_init__(self):
        b = self.bore = _number("any", "bore", self.bore, 0.0)
        for name, value in (("rod", 0.5 * b), ("barrel_r", 1.25 * b), ("e_a", 1.7 * b), ("e_b", 1.7 * b), ("gland", 1.3 * b),
                            ("over", 0.2 * b), ("min_arm", 1.5 * b), ("gap", 0.15 * b), ("link_r", 0.7 * b)):
            if getattr(self, name) is None:
                setattr(self, name, value)
        for f in fields(self):
            setattr(self, f.name, _number("any", f.name, getattr(self, f.name)))

    @property
    def back(self):
        """Signed distance from the base pin to the barrel's back end along the ram (negative: behind the pin)."""
        return -self.tail if self.tail > 0 else self.e_a

    def spacing(self, spacing=None):
        return self.barrel_r if spacing is None else float(spacing)

    def eye(self, member, pin):
        """The radius of a member's eye on one of its pins: the most a zone's depth lets its axis into a part."""
        if member in ("barrel", "rod"):
            return self.e_a if pin == "a" else self.e_b
        return self.link_r

    def reach(self, spacing=None):
        """The greatest distance the clearance gate asks of any member: what a distance oracle may cap at."""
        return max(self.barrel_r, self.rod, self.link_r) + self.gap + self.spacing(spacing) / 2


def _flat(v, n):
    """v without its part along the unit axis n."""
    return v - n * (v @ n)[..., None]


def _rot(v, n, t):
    """v (..., 3) turned about the unit axis n by t radians (Rodrigues); t broadcasts over v's leading shape."""
    t = np.asarray(t, dtype=float)[..., None]
    return v * np.cos(t) + np.cross(n, v) * np.sin(t) + n * (v @ n)[..., None] * (1.0 - np.cos(t))


def _angle(v0, v, n):
    """Signed angle about n from v0 to v, both across n."""
    return np.arctan2(np.cross(v0, v) @ n, v @ v0)


@dataclass
class Mechanism:
    kind: str
    pivot: np.ndarray
    axis: np.ndarray
    lo: float
    hi: float
    a: np.ndarray
    b: np.ndarray = None
    rocker: np.ndarray = None
    p: np.ndarray = None
    c: np.ndarray = None
    d: np.ndarray = None
    offsets: tuple = (0.0,)
    parts: dict = field(default_factory=dict)     # part -> the body it turns with
    touch: dict = field(default_factory=dict)     # member -> zones (part, pin, radius, depth)

    def __post_init__(self):
        if self.kind not in KINDS:
            raise RamError(str(self.kind), "record", f"kind is one of {', '.join(KINDS)}")
        for name in ("pivot", "axis", "a", "b", "rocker", "p", "c", "d"):
            value = getattr(self, name)
            if value is not None:
                value = np.array(value, dtype=float)
                if value.shape != (3,) or not np.isfinite(value).all():
                    raise RamError(self.kind, "record", "three finite numbers", pin=name)
                setattr(self, name, value)
        if abs(np.linalg.norm(self.axis) - 1.0) > 1e-6:
            raise RamError(self.kind, "record", f"the axis is a unit vector, length {np.linalg.norm(self.axis):.6f}", pin="axis")
        self.lo, self.hi = float(self.lo), float(self.hi)
        if not self.lo < self.hi or self.hi - self.lo > 360.0:
            raise RamError(self.kind, "record", f"lo < hi and hi - lo <= 360, got {self.lo:g}..{self.hi:g}", angle=self.lo)
        self.offsets = tuple(float(o) for o in self.offsets)
        if not self.offsets:
            raise RamError(self.kind, "record", "at least one offset: where the ram stands along the axis from a", pin="a")
        self.parts = {str(part): body for part, body in dict(self.parts).items()}
        for part, body in self.parts.items():
            if body not in BODIES[self.kind]:
                raise RamError(self.kind, "record", f"part {part!r} turns with {body!r}; this kind has {', '.join(BODIES[self.kind])}")
        for name in ("a", "b", "rocker", "p", "c", "d"):
            needed, given = name in PINS[self.kind], getattr(self, name) is not None
            if needed != given:
                raise RamError(self.kind, "record", "this kind needs the pin" if needed else "this kind has no such pin", pin=name)
        touch = {}
        for member, zones in dict(self.touch).items():
            if member not in MEMBERS[self.kind]:
                raise RamError(self.kind, "record", f"touch names {member!r}; this kind's members are {', '.join(MEMBERS[self.kind])}")
            touch[member] = []
            for zone in zones:
                if isinstance(zone, (str, dict)) or len(zone) != 4:
                    raise RamError(self.kind, "record", f"{member}'s zone is (part, pin, radius, depth), got {zone!r}")
                part, pin, radius, depth = zone
                if part not in self.parts:
                    raise RamError(self.kind, "record", f"{member} may touch {part!r}, which is no part of the record")
                if pin not in RIDES[self.kind][member]:
                    raise RamError(self.kind, "record", f"{member} may touch {part!r} about a pin it rides ({', '.join(RIDES[self.kind][member])}), not {pin!r}", pin=str(pin))
                radius, depth = _number(self.kind, f"{member} {part} radius", radius, 0.0), _number(self.kind, f"{member} {part} depth", depth)
                if depth < 0.0:
                    raise RamError(self.kind, "record", f"a depth of 0 or more, got {depth!r}", pin=f"{member} {part} depth")
                if self.parts[part] not in JOINS[self.kind][pin]:
                    raise RamError(self.kind, "record", f"{member} may touch about {pin} a part of a body the pin joins ({', '.join(JOINS[self.kind][pin])}); "
                                                        f"{part!r} turns with {self.parts[part]}", pin=f"{member} {part} pin")
                span = _span(self, member)
                for name, value in (("radius", radius), ("depth", depth)):
                    if value > span:
                        raise RamError(self.kind, "record", f"a zone no wider or deeper than its member: {member} is at most {span:.4f} from pin to pin, got {value!r}",
                                       pin=f"{member} {part} {name}")
                touch[member].append((part, pin, radius, depth))
            touch[member] = tuple(touch[member])
        self.touch = touch
        if self.kind == "direct":
            return
        n = self.axis
        apart = float(np.linalg.norm(self.d - self.p))
        if self.kind == "four_bar" and apart > 0.0:
            raise RamError(self.kind, "record", f"a four-bar's ram eye is the rocker's coupler pin; d is {apart:.4f} from p", pin="d")
        if self.kind == "bell_crank" and apart == 0.0:
            raise RamError(self.kind, "record", "a bell crank's ram eye stands off the coupler pin; d on p is a four_bar", pin="d")
        self.lr = float(np.linalg.norm(_flat(self.p - self.rocker, n)))
        self.lc = float(np.linalg.norm(_flat(self.p - self.c, n)))
        side = float(n @ np.cross(_flat(self.c - self.rocker, n), _flat(self.p - self.rocker, n)))
        if min(self.lr, self.lc) < BAND or abs(side) < BAND:
            raise RamError(self.kind, "assembly", "the rest pose is a dead centre: R, p and c are in line", pin="p")
        self.branch = 1.0 if side > 0 else -1.0     # which side of R -> c the pin p keeps, through the whole range


def _span(m, member):
    """The most a member measures from pin to pin, by the pins alone: a bar's length across the axis; for the ram's
    two, the base's and the eye's distances from the centre the eye turns about, added."""
    if member in ("barrel", "rod"):
        centre, eye = m.pivot if m.kind == "direct" else m.rocker, getattr(m, EYE[m.kind])
        return float(np.linalg.norm(m.a - centre) + np.linalg.norm(eye - centre))
    start, end = RIDES[m.kind][member]
    return float(np.linalg.norm(_flat(getattr(m, end) - getattr(m, start), m.axis)))


def _eyes(m, ram):
    """Refuse a zone deeper than its member's eye on its pin."""
    for member, zones in m.touch.items():
        for part, pin, _, depth in zones:
            if depth > ram.eye(member, pin):
                raise RamError(m.kind, "record", f"a zone no deeper than its member's eye: {member}'s on {pin} is {ram.eye(member, pin):.4f}, got {depth!r}",
                               pin=f"{member} {part} depth")


@dataclass
class Pose:
    degrees: np.ndarray        # (S,)
    base: np.ndarray           # (S, 3) ram base pin, parent frame, at offset 0
    eye: np.ndarray            # (S, 3) ram eye
    u: np.ndarray              # (S, 3) unit vector base -> eye
    L: np.ndarray              # (S,) pin to pin
    dL: np.ndarray             # (S,) dL/dtheta, length per radian: the effective arm, signed
    phi: np.ndarray = None     # (S,) rocker angle from rest, radians, in (-pi, pi]
    psi: np.ndarray = None     # (S,) coupler angle from rest
    dphi: np.ndarray = None    # (S,) dphi/dtheta
    P: np.ndarray = None       # (S, 3) the rocker's coupler pin
    C: np.ndarray = None       # (S, 3) the child's coupler pin
    load: np.ndarray = None    # (S,) coupler pin load per unit ram force
    mu_c: np.ndarray = None    # (S,) transmission angle at c, degrees, folded to 0..90
    mu_p: np.ndarray = None    # (S,) transmission angle at p


def pose(m, degrees):
    """The mechanism at each of `degrees` (a number or an array): a pure function of the record and the angle."""
    deg = np.atleast_1d(np.asarray(degrees, dtype=float))
    t, n, O = np.radians(deg), m.axis, m.pivot
    if m.kind == "direct":
        eye = O + _rot(m.b - O, n, t)
        base = np.broadcast_to(m.a, eye.shape)
        L = np.linalg.norm(eye - base, axis=1)
        u = (eye - base) / np.maximum(L, 1e-12)[:, None]
        return Pose(deg, base, eye, u, L, (np.cross(n, eye - O) * u).sum(axis=1))
    R = m.rocker
    C = O + _rot(m.c - O, n, t)
    g = _flat(C - R, n)
    dist = np.linalg.norm(g, axis=1)
    lo, hi = abs(m.lr - m.lc) + BAND, m.lr + m.lc - BAND
    bad = (dist <= lo) | (dist >= hi)
    if bad.any():
        i = int(np.argmax(bad))
        raise RamError(m.kind, "assembly", f"|c - R| is {dist[i]:.4f}, outside ({lo:.4f}, {hi:.4f}): the rocker ({m.lr:.4f}) and coupler "
                                           f"({m.lc:.4f}) cannot close the loop, or reach a dead centre where the branch would change", angle=float(deg[i]), pin="c")
    x = (m.lr * m.lr - m.lc * m.lc + dist * dist) / (2.0 * dist)
    h = np.sqrt(np.maximum(m.lr * m.lr - x * x, 0.0))
    across = g / dist[:, None]
    v = across * x[:, None] + m.branch * np.cross(n, across) * h[:, None]          # p - R across the axis
    phi = _angle(_flat(m.p - R, n), v, n)
    P = R + _rot(m.p - R, n, phi)
    eye = R + _rot(m.d - R, n, phi)
    w = _flat(P - C, n)                                                            # the coupler, c -> p
    k = w / np.linalg.norm(w, axis=1)[:, None]
    psi = _angle(_flat(m.p - m.c, n), w, n)
    # the coupler's two ends move equally along it
    dphi = (np.cross(n, C - O) * k).sum(axis=1) / (np.cross(n, P - R) * k).sum(axis=1)
    base = np.broadcast_to(m.a, eye.shape)
    L = np.linalg.norm(eye - base, axis=1)
    u = (eye - base) / np.maximum(L, 1e-12)[:, None]
    dL = (np.cross(n, eye - R) * u).sum(axis=1) * dphi
    crank, link = _flat(O - C, n), _flat(R - P, n)
    moment = np.abs(np.cross(-crank, k) @ n)
    load = np.abs(dL) / np.maximum(moment, 1e-12)
    mu_c = np.degrees(np.arcsin(np.clip(moment / np.linalg.norm(crank, axis=1), 0.0, 1.0)))
    mu_p = np.degrees(np.arcsin(np.clip(np.abs(np.cross(link, k) @ n) / np.linalg.norm(link, axis=1), 0.0, 1.0)))
    return Pose(deg, base, eye, u, L, dL, phi, psi, dphi, P, C, load, mu_c, mu_p)


def length(m, degrees):
    """Pin-to-pin ram length at each angle."""
    return pose(m, degrees).L


def barrel_length(m, ram):
    """The barrel the mechanism leaves room for: the ram's length at the shorter end of the range, less the
    overtravel, the base clevis (or nothing, on a trunnion) and the eye. L runs one way over a range that fits
    (the toggle gate), so that end is the least. Derived, never stored: a record holds the pins and the ram."""
    return _barrel(ram, pose(m, (m.lo, m.hi)).L)


def _barrel(ram, ends):
    return float(min(ends[0], ends[-1])) - ram.over - ram.back - ram.e_b


def extension(m, ram, degrees):
    """Rod extension from closed at each angle: L - (back + barrel + e_b)."""
    return pose(m, degrees).L - (ram.back + barrel_length(m, ram) + ram.e_b)


def _members(m, ram, barrel, p):
    """(member, label, start (S, 3), end (S, 3), radius, (pin at start, pin at end)) of every member in the parent
    frame, each from pin to pin: the barrel from its back end, the rod to the eye, a bar between its pins."""
    n, rides = m.axis, RIDES[m.kind]
    for off in m.offsets:
        base, tip = p.base + off * n, p.eye + off * n
        front = base + p.u * (ram.back + max(barrel, 1e-6))
        yield "barrel", f"barrel[{off:g}]", base + p.u * ram.back, front, ram.barrel_r, rides["barrel"]
        yield "rod", f"rod[{off:g}]", front, tip, ram.rod, rides["rod"]
    if m.kind == "direct":
        return
    R = np.broadcast_to(m.rocker, p.P.shape)
    yield "rocker", "rocker", R, p.P - n * ((p.P - R) @ n)[:, None], ram.link_r, rides["rocker"]
    yield "coupler", "coupler", p.P - n * ((p.P - p.C) @ n)[:, None], p.C, ram.link_r, rides["coupler"]
    if m.kind == "bell_crank":
        yield "rocker arm", "rocker arm", R, p.eye - n * ((p.eye - R) @ n)[:, None], ram.link_r, rides["rocker arm"]


def _into(m, p, body, pts):
    """Parent-frame points (S, N, 3) carried into a body's rest frame at each angle."""
    n = m.axis
    if body == "parent":
        return pts
    if body == "child":
        return m.pivot + _rot(pts - m.pivot, n, -np.radians(p.degrees)[:, None])
    if body == "rocker":
        return m.rocker + _rot(pts - m.rocker, n, -p.phi[:, None])
    return m.p + _rot(pts - p.P[:, None, :], n, -p.psi[:, None])


@dataclass
class Clearance:
    margin: np.ndarray         # (S,) the least margin of any checked pair at each angle
    where: tuple               # (angle, member label, part, pin) of the least: the pin is the member's nearer one
    pairs: dict                # (member label, part) -> (least margin, angle) of every pair: every member, every part
    allowed: list              # (member label, part) of every pair a zone of the record's `touch` lets near a pin


def clearance(m, ram, degrees, distance, spacing=None):
    """The clearance gate's reading. A member is clear where margin >= 0: each sample of its axis, taken at most
    `spacing` apart (default barrel_r), is at least radius + gap + spacing / 2 from every part, measured in the
    rest frame of the part's body at that angle. A sample is at most spacing / 2 from any point of the axis, so
    the member's surface keeps the gap. Every member meets every part of the record. Inside a zone of `touch`
    (within its radius of its pin's axis, across the hinge axis) a sample keeps -depth from the zone's part
    instead: the margin there is the distance plus the depth, and the segment to the next sample is proved to
    hold -depth throughout (_between). Two zones of one pair that both reach a sample let it the deeper."""
    return _clearance(m, ram, barrel_length(m, ram), pose(m, degrees), distance, spacing)


def _between(kind, distance, part, pts, got, keep, zoned, floor):
    """(S,) the least margin found between samples, inf where none is: for each segment between consecutive samples
    of which either is in a zone, whether the axis holds -depth (the deeper of its ends') all along it. A distance
    changes by no more than the way between two points, so along a segment it is at least (g(a) + g(b) - |ab|) / 2;
    where that does not prove the segment it is halved, the midpoint read (its margin is counted), down to `floor`.
    A segment still unproved at the floor against a part the axis is held outside (depth 0) reads that bound, so
    it is refused: the part is within floor / 2 of the axis there, crossed or touched. Against a part the axis may
    enter, the samples' readings stand: a burial is read to floor / 2."""
    out = np.full(len(pts), math.inf)
    pair = zoned[:, :-1] | zoned[:, 1:]
    row = np.nonzero(pair)[0]
    a, b, ga, gb = pts[:, :-1][pair], pts[:, 1:][pair], got[:, :-1][pair], got[:, 1:][pair]
    hold = np.minimum(keep[:, :-1], keep[:, 1:])[pair]
    while len(row):
        span = np.linalg.norm(b - a, axis=1)
        bound = (ga + gb - span) / 2.0
        unproved = (bound < hold) & (np.minimum(ga, gb) >= hold)       # an end under its hold is already refused
        touched = unproved & (span <= floor) & (hold == 0.0)
        np.minimum.at(out, row[touched], bound[touched])
        go = unproved & (span > floor)
        if not go.any():
            break
        a, b, ga, gb, hold, row = (x[go] for x in (a, b, ga, gb, hold, row))
        mid = (a + b) / 2.0
        gm = np.asarray(distance(part, mid), dtype=float)
        if np.isnan(gm).any():
            raise RamError(kind, "oracle", f"the distance oracle answered nan for part {part!r}")
        np.minimum.at(out, row, gm - hold)
        a, b, ga, gb = np.concatenate([a, mid]), np.concatenate([mid, b]), np.concatenate([ga, gm]), np.concatenate([gm, gb])
        hold, row = np.concatenate([hold, hold]), np.concatenate([row, row])
    return out


def _clearance(m, ram, barrel, p, distance, spacing):
    _eyes(m, ram)
    for body in BODIES[m.kind]:
        if body not in m.parts.values():
            raise RamError(m.kind, "record", f"no part turns with body {body}: the clearance gate would pass it unseen")
    step = ram.spacing(spacing)
    out = Clearance(np.full(len(p.degrees), math.inf), None, {}, [])
    least = math.inf
    at = {"a": p.base, EYE[m.kind]: p.eye, "rocker": m.rocker, "p": p.P, "c": p.C}      # each pin over the angles, parent frame
    for member, label, start, end, radius, pins in _members(m, ram, barrel, p):
        count = max(int(math.ceil(float(np.linalg.norm(end - start, axis=1).max()) / step)) + 1, 2)
        pts = start[:, None, :] + (end - start)[:, None, :] * np.linspace(0.0, 1.0, count)[None, :, None]
        need = radius + ram.gap + step / 2.0
        seen = {}
        for part, body in m.parts.items():
            if body not in seen:
                seen[body] = _into(m, p, body, pts).reshape(-1, 3)
            got = np.asarray(distance(part, seen[body]), dtype=float).reshape(len(p.degrees), count)
            if np.isnan(got).any():
                raise RamError(m.kind, "oracle", f"the distance oracle answered nan for part {part!r}")
            keep = np.full(got.shape, need)         # what each sample keeps from the part
            zoned = np.zeros(got.shape, dtype=bool)
            zones = [zone for zone in m.touch.get(member, ()) if zone[0] == part]
            for _, pin, reach, depth in zones:
                across = np.linalg.norm(_flat(pts - np.broadcast_to(at[pin], start.shape)[:, None, :], m.axis), axis=2)
                keep = np.where(across <= reach, np.minimum(keep, -depth), keep)
                zoned |= across <= reach
            over = got - keep
            row = over.min(axis=1)
            if zones:
                out.allowed.append((label, part))
                row = np.minimum(row, _between(m.kind, distance, part, seen[body].reshape(len(p.degrees), count, 3), got, keep, zoned, step / FINE))
            out.margin = np.minimum(out.margin, row)
            i = int(np.argmin(row))
            out.pairs[(label, part)] = (float(row[i]), float(p.degrees[i]))
            if row[i] < least:
                least = float(row[i])
                out.where = (float(p.degrees[i]), label, part, pins[int(np.argmin(over[i])) * 2 >= count])
    return out


@dataclass
class Fit:
    m: Mechanism
    ram: Ram
    why: list                  # (gate, angle, pin, message) of every gate that failed; empty when it fits
    degrees: np.ndarray
    l_min: float
    l_max: float
    travel: float              # L_max - L_min
    barrel: float              # barrel length: barrel_length(m, ram)
    closed: float              # pin to pin with the rod home: back + barrel + e_b
    stroke: float              # travel the barrel holds
    spare: float               # stroke - (travel + 2 over): negative when the stroke does not fit
    arm_min: float             # least |dL/dtheta|
    arm_at: float              # the angle of it
    arm_sign: int              # 0 when dL/dtheta changes sign (a dead centre inside the range)
    swing: float = 0.0         # the rocker's travel, degrees
    load_max: float = 0.0      # greatest coupler pin load per unit ram force
    mu_c: float = None         # least transmission angle at c, degrees: reported, never gated
    mu_p: float = None         # least transmission angle at p
    clear_min: float = math.inf   # least clearance beyond what the gate asks; inf with no oracle
    clear_at: tuple = None     # (angle, member, part, pin) of it
    pairs: dict = field(default_factory=dict)     # (member, part) -> (least margin, angle) of every pair
    allowed: list = field(default_factory=list)   # (member, part) of every pair a zone of `touch` lets near a pin
    table: list = field(default_factory=list)   # (angle, L, dL/dtheta, clearance margin) per step

    @property
    def ok(self):
        return not self.why

    def error(self):
        gate, angle, pin, message = self.why[0]
        return RamError(self.m.kind, gate, message, angle=angle, pin=pin, fit=self)

    def report(self):
        """One line for a log or a sheet."""
        state = "OK" if self.ok else "NO (" + "; ".join(f"{g}: {msg}" for g, _, _, msg in self.why) + ")"
        links = "" if self.m.kind == "direct" else f", rocker swing {self.swing:.1f}, pin load <= {self.load_max:.2f}, transmission >= {min(self.mu_c, self.mu_p):.1f} deg"
        return (f"{state}: L {self.l_min:.3f}..{self.l_max:.3f}, barrel {self.barrel:.3f}, stroke {self.stroke:.3f} for travel {self.travel:.3f} "
                f"(spare {self.spare:+.3f}), arm >= {self.arm_min:.3f}{links}, clear {self.clear_min:+.3f}")


def _fit(m, ram, steps=25, distance=None, spacing=None, clear=True):
    """Every gate's reading; raises only where the loop does not assemble or a bell crank's eye crowds its pin."""
    if m.kind == "bell_crank" and np.linalg.norm(m.d - m.p) < 2.0 * ram.bore:
        raise RamError(m.kind, "pins", f"the ram eye stands at least 2 bore ({2.0 * ram.bore:.4f}) from the coupler pin; d is {np.linalg.norm(m.d - m.p):.4f} from p", pin="d")
    if (m.kind != "direct") and not (m.lo <= 0.0 <= m.hi):
        pose(m, np.linspace(0.0, m.lo if m.lo > 0.0 else m.hi, steps))     # the branch is carried from rest: no dead centre on the way
    p = pose(m, np.linspace(m.lo, m.hi, steps))
    l_min, l_max = float(p.L.min()), float(p.L.max())
    eye = EYE[m.kind]
    travel = l_max - l_min
    barrel = _barrel(ram, p.L)        # the samples' ends are lo and hi: barrel_length's own two angles
    stroke = barrel - ram.gland
    spare = stroke - (travel + 2.0 * ram.over)
    i = int(np.argmin(np.abs(p.dL)))
    arm_min, arm_at = float(abs(p.dL[i])), float(p.degrees[i])
    signs = set(np.sign(p.dL[np.abs(p.dL) > 1e-9]).tolist())
    arm_sign = int(signs.pop()) if len(signs) == 1 else 0
    f = Fit(m, ram, [], p.degrees, l_min, l_max, travel, barrel, ram.back + barrel + ram.e_b, stroke, spare, arm_min, arm_at, arm_sign)
    if barrel <= ram.gland or spare < -1e-9:
        f.why.append(("stroke", float(p.degrees[int(np.argmin(p.L))]), eye, f"travel {travel:.3f} needs {travel + 3.0 * ram.over + ram.gland + ram.back + ram.e_b:.3f} closed, L_min is {l_min:.3f}"))
    if arm_sign == 0:
        flip = np.nonzero(np.sign(p.dL[1:]) != np.sign(p.dL[:-1]))[0]
        f.why.append(("toggle", float(p.degrees[flip[0] + 1]) if len(flip) else arm_at, eye, "dL/dtheta changes sign: a dead centre inside the range"))
    elif arm_min < ram.min_arm:
        f.why.append(("arm", arm_at, eye, f"least effective arm {arm_min:.3f} under {ram.min_arm:.3f}"))
    if m.kind != "direct":
        phi = np.degrees(np.unwrap(p.phi))
        j = int(np.argmax(p.load))
        f.swing, f.load_max = float(phi.max() - phi.min()), float(p.load[j])
        f.mu_c, f.mu_p = float(p.mu_c.min()), float(p.mu_p.min())
        if f.load_max > ram.max_load:
            f.why.append(("load", float(p.degrees[j]), "c", f"coupler pin load {f.load_max:.2f} x the ram force, over {ram.max_load:.2f}"))
    margin = np.full(steps, math.inf)
    if distance is not None and clear:
        c = _clearance(m, ram, barrel, p, distance, spacing)
        margin, f.clear_at, f.pairs, f.allowed = c.margin, c.where, c.pairs, c.allowed
        f.clear_min = float(margin.min())
        if f.clear_min < 0.0:
            angle, member, part, pin = f.clear_at
            f.why.append(("clash", angle, pin, f"{member} is {-f.clear_min:.3f} inside the clearance of part {part!r} ({m.parts[part]})"))
    f.table = [tuple(row) for row in np.stack([p.degrees, p.L, p.dL, margin], axis=1).tolist()]
    return f


def fit(m, ram, steps=25, distance=None, spacing=None):
    """Check one mechanism from lo to hi. Gates, in order, each over all steps at once: assembly; stroke; effective
    arm (one sign, and at least min_arm); coupler pin load (linkages); clearance, when a distance oracle is given
    (see clearance: the record's parts say what it meets, its touch how near a pin).
    Returns the Fit; a failed gate raises RamError, its `fit` holding the readings."""
    f = _fit(m, ram, steps, distance, spacing)
    if not f.ok:
        raise f.error()
    return f


@dataclass
class Search:
    best: Fit                  # the winner, or the nearest miss when none fits
    found: bool
    tried: int
    fits: int                  # candidates that pass every gate but clearance
    tally: dict                # gate -> candidates it failed (a candidate can fail several)
    seat: dict                 # the winner's or nearest miss's pins

    def report(self):
        head = f"{self.fits} of {self.tried} candidates pass the gates before clearance" if self.found else f"no candidate of {self.tried} fits"
        reasons = ", ".join(f"{k} {v}" for k, v in sorted(self.tally.items()))
        return f"{head}{' (failed: ' + reasons + ')' if reasons else ''}; {'best' if self.found else 'nearest'}: {self.best.report() if self.best else 'none assembles'}"


def _polar(n, centre, toward, radii, step):
    """Points about `centre` across the axis n: each radius, every `step` degrees from the direction `toward`."""
    e = _flat(np.asarray(toward, dtype=float) - centre, n)
    if np.linalg.norm(e) < 1e-9:
        e = _flat(np.array([0.0, 0.0, 1.0]) if abs(n[2]) < 0.9 else np.array([1.0, 0.0, 0.0]), n)
    e = e / np.linalg.norm(e)
    return [centre + r * _rot(e, n, math.radians(turn)) for r in radii for turn in range(0, 360, step)]


def candidates(kind, hinge, seats):
    """The pins of every candidate of a seat grid. direct: seats['a'] x seats['b']. Linkages: seats['rocker'] x
    seats['c'] x p on a polar grid about R (lengths seats['link'] = (lo, hi, n), every 15 degrees) x seats['a'],
    and for a bell crank x d on a polar grid about R (seats['d'] = (lo, hi, n), every 30 degrees). The ram's eye
    (d, and a four-bar's p) stands at a's place along the axis, so the ram runs across it."""
    n = np.asarray(hinge["axis"], dtype=float)
    if kind == "direct":
        return [{"a": a, "b": b} for a in seats["a"] for b in seats["b"]]
    out = []
    for R in seats["rocker"]:
        R = np.asarray(R, dtype=float)
        for c in seats["c"]:
            for p in _polar(n, R, c, np.linspace(*seats["link"]), 15):
                eyes = [p] if kind == "four_bar" else _polar(n, R, p, np.linspace(*seats["d"]), 30)
                for a in seats["a"]:
                    a = np.asarray(a, dtype=float)
                    for d in eyes:
                        d = d - n * ((d - a) @ n)
                        out.append({"a": a, "rocker": R, "p": d if kind == "four_bar" else p, "c": c, "d": d})
    return out


def search(kind, hinge, ram, seats, world=None, limit=20000, steps=25, spacing=None):
    """Seat a mechanism from a grid (see candidates). hinge = {pivot, axis, lo, hi, offsets (optional)}. Best
    first: every gate but clearance over all candidates, then clearance in order of least arm, greatest first;
    the first clear one wins. world(m) -> (parts, touch, distance) builds a candidate's own parts, the brackets
    and links its pins place among them, and the oracle that answers for them: a linkage's links are the
    candidate's, so no one oracle serves a grid. What it returns is read as a record's: anything but the three,
    a part on no body of the kind, a zone that is not (part, pin the member rides, radius, depth) or one wider or
    deeper than its member is refused. A grid past `limit` candidates is refused naming the count. A
    miss returns the tally and the nearest miss (the least total shortfall: stroke, arm, load excess,
    clearance)."""
    pins = candidates(kind, hinge, seats)
    if len(pins) > limit:
        raise RamError(kind, "search", f"{len(pins)} candidates, over the limit of {limit}: thin the seat grid")
    tally, passed, miss = {}, [], None

    def missed(f, seat):
        nonlocal miss
        for gate in {g for g, _, _, _ in f.why}:
            tally[gate] = tally.get(gate, 0) + 1
        short = (max(-f.spare, 0.0) + max(ram.min_arm - f.arm_min, 0.0) + (ram.min_arm if f.arm_sign == 0 else 0.0)
                 + max(f.load_max - ram.max_load, 0.0) + (max(-f.clear_min, 0.0) if f.clear_min < math.inf else 0.0))
        if miss is None or short < miss[0]:
            miss = (short, f, seat)

    for seat in pins:
        try:
            m = Mechanism(kind, hinge["pivot"], hinge["axis"], hinge["lo"], hinge["hi"], offsets=hinge.get("offsets", (0.0,)), **seat)
            f = _fit(m, ram, steps, clear=False)
        except RamError as refusal:
            tally[refusal.gate] = tally.get(refusal.gate, 0) + 1
            continue
        if f.ok:
            passed.append((f, seat))
        else:
            missed(f, seat)
    passed.sort(key=lambda entry: -entry[0].arm_min)
    for f, seat in passed:
        if world is None:
            return Search(f, True, len(pins), len(passed), tally, seat)
        made = world(f.m)
        if not isinstance(made, tuple) or len(made) != 3 or not callable(made[2]):
            raise RamError(kind, "search", f"world(m) returns (parts, touch, distance), got {type(made).__name__}")
        parts, touch, distance = made
        f = _fit(replace(f.m, parts=parts, touch=touch), ram, steps, distance, spacing)
        if f.ok:
            return Search(f, True, len(pins), len(passed), tally, seat)
        missed(f, seat)
    return Search(miss[1] if miss else None, False, len(pins), len(passed), tally, miss[2] if miss else None)


def record(m, ram):
    """The mechanism record: plain JSON types, everything a rig or runtime needs to drive the ram from the hinge
    angle (from_record, then length or extension). It holds what is authored and nothing derived from it: barrel,
    closed length and link lengths come from the pins and the ram."""
    return {"schema": SCHEMA, "version": VERSION, "kind": m.kind,
            "hinge": {"pivot": m.pivot.tolist(), "axis": m.axis.tolist(), "lo": m.lo, "hi": m.hi},
            "pins": {name: getattr(m, name).tolist() for name in PINS[m.kind]}, "offsets": list(m.offsets),
            "ram": {f.name: getattr(ram, f.name) for f in fields(Ram)},
            "parts": dict(m.parts),
            "touch": {member: [dict(zip(ZONE, zone)) for zone in zones] for member, zones in m.touch.items()}}


def from_record(data):
    """(Mechanism, Ram) of a record. A record of another schema or version (the integer 2: not 2.0, not true), with
    a key this version does not know or without one it does, or with a value that is not its field's type (a finite
    number, three of them, a name), or with a zone of a body its pin does not join, or wider or deeper than its
    member, is refused whole, as a RamError naming the field: nothing is read past and dropped."""
    if not isinstance(data, dict):
        raise RamError("None", "record", f"a record is an object, got {type(data).__name__}")
    kind, version = str(data.get("kind")), data.get("version")
    if data.get("schema") != SCHEMA or type(version) is not int or version != VERSION:
        raise RamError(kind, "record", f"this reader reads {SCHEMA} version {VERSION}; the record is {data.get('schema')} version {version!r}")
    if kind not in KINDS:
        raise RamError(kind, "record", f"kind is one of {', '.join(KINDS)}")

    def keys(name, given, known):
        if not isinstance(given, dict):
            raise RamError(kind, "record", f"an object, got {type(given).__name__}", pin=name)
        if set(given) != set(known):
            raise RamError(kind, "record", f"the {name}'s keys are not version {VERSION}'s: unknown {sorted(set(given) - set(known), key=str)}, missing {sorted(set(known) - set(given))}")

    def point(name, value):
        if not isinstance(value, list) or len(value) != 3:
            raise RamError(kind, "record", f"three finite numbers, got {value!r}", pin=name)
        return [_number(kind, name, x) for x in value]

    keys("record", data, ("schema", "version", "kind", "hinge", "pins", "offsets", "ram", "parts", "touch"))
    hinge, pins, ram = data["hinge"], data["pins"], data["ram"]
    keys("hinge", hinge, ("pivot", "axis", "lo", "hi"))
    keys("pins", pins, PINS[kind])
    keys("ram", ram, [f.name for f in fields(Ram)])
    for name, value in ram.items():
        _number(kind, name, value, 0.0 if name == "bore" else None)
    if not isinstance(data["offsets"], list):
        raise RamError(kind, "record", f"a list of numbers, got {data['offsets']!r}", pin="offsets")
    if not isinstance(data["parts"], dict) or not all(isinstance(body, str) for body in data["parts"].values()):
        raise RamError(kind, "record", "an object of part: body", pin="parts")
    if not isinstance(data["touch"], dict):
        raise RamError(kind, "record", "an object of member: zones", pin="touch")
    touch = {}
    for member, zones in data["touch"].items():
        if not isinstance(zones, list):
            raise RamError(kind, "record", f"{member}'s zones are a list, got {zones!r}", pin="touch")
        for zone in zones:
            keys(f"{member} zone", zone, ZONE)
        touch[member] = [tuple(zone[key] for key in ZONE) for zone in zones]
    m = Mechanism(kind, point("pivot", hinge["pivot"]), point("axis", hinge["axis"]), _number(kind, "lo", hinge["lo"]), _number(kind, "hi", hinge["hi"]),
                  offsets=tuple(_number(kind, "offsets", o) for o in data["offsets"]), parts=data["parts"], touch=touch,
                  **{name: point(name, value) for name, value in pins.items()})
    ram = Ram(**ram)
    _eyes(m, ram)
    return m, ram


def swept(f, body, margin=0.0, steps=13, around=8):
    """Points on the swept ram's surface in a body's rest frame, the barrel radius grown by `margin`, a trunnion's
    tail included: what a recess in that body must clear (their hull or bounding box)."""
    m, ram = f.m, f.ram
    if body not in BODIES[m.kind]:
        raise RamError(m.kind, "swept", f"no body {body!r}; this kind has {', '.join(BODIES[m.kind])}")
    p = pose(m, np.linspace(m.lo, m.hi, steps))
    side = np.cross(p.u, m.axis)
    side = side / np.linalg.norm(side, axis=1)[:, None]
    up = np.cross(side, p.u)
    turn = np.linspace(0.0, 2.0 * math.pi, around, endpoint=False)
    ring = (ram.barrel_r + margin) * (np.cos(turn)[None, :, None] * side[:, None, :] + np.sin(turn)[None, :, None] * up[:, None, :])
    pts = []
    for off in m.offsets:
        for centre in (p.base + off * m.axis + p.u * min(ram.back, 0.0), p.eye + off * m.axis):
            pts.append(centre[:, None, :] + ring)
    return _into(m, p, body, np.concatenate(pts, axis=1)).reshape(-1, 3)


def winding(vertices, triangles, points):
    """The generalized winding number of a triangle soup about each of `points` (Jacobson, Kavan and Sorkine-Hornung
    2013): the triangles' signed solid angles, summed, over 4 pi. A triangle counts positive from the side its normal
    points away from (counterclockwise seen from outside). About a closed mesh it is the whole number of times the
    surface wraps the point: 0 outside, 1 inside, 2 where two solids of one mesh overlap, whether they share vertices
    or cut through one another. About an open mesh it is a fraction that falls off toward the hole (the closed
    mesh's number less the missing faces' share of the sphere about the point), and about a mesh wound inside out
    it is the negative: neither has an inside to read, and Signed refuses both. The plain sum: a point costs every
    triangle. The corners' offsets from the point are taken in double precision and the angles in single (2.4 times
    the pace): the number is good to 1e-5 a millimetre off a face and to 1e-2 at 1e-7 off it, and nearer than that
    its side of the face is not held."""
    v, t, pts = np.asarray(vertices, dtype=float).reshape(-1, 3), np.asarray(triangles, dtype=int).reshape(-1, 3), np.asarray(points, dtype=float).reshape(-1, 3)
    A, B, C = (np.ascontiguousarray(v[t[:, k]].T) for k in range(3))                # each (3, F): a corner of every triangle
    out, step = np.zeros(len(pts)), max(1, 32768 // max(len(t), 1))                 # a block of pairs that stays in cache: 3.1 times the pace of 400,000
    for k in range(0, len(pts), step):
        p = pts[k:k + step].T[:, :, None]
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = ((corner[:, None, :] - p).astype(np.float32) for corner in (A, B, C))
        la, lb, lc = np.sqrt(ax * ax + ay * ay + az * az), np.sqrt(bx * bx + by * by + bz * bz), np.sqrt(cx * cx + cy * cy + cz * cz)
        volume = ax * (by * cz - bz * cy) + ay * (bz * cx - bx * cz) + az * (bx * cy - by * cx)
        out[k:k + step] = np.arctan2(volume, la * lb * lc + (ax * bx + ay * by + az * bz) * lc + (bx * cx + by * cy + bz * cz) * la + (cx * ax + cy * ay + cz * az) * lb).sum(axis=1, dtype=float)
    return out / (2.0 * math.pi)


def inside(vertices, triangles, points):
    """Whether each of `points` is inside the triangle soup: its winding number is 0.5 or more. About the closed,
    outward wound solids `solids` passes the number is whole and any bound over 0 and up to 1 reads the same; 0.5
    is the bound because it is the middle, the farthest from both whole numbers the single-precision sum rounds
    about."""
    return winding(vertices, triangles, points) >= 0.5


def weld(vertices, tolerance):
    """The vertex each of `vertices` is read as: one index, the least, for all that stand within `tolerance` of one
    another along every axis, and for a chain of such. Two vertices are joined where no coordinate of theirs differs
    by more than the tolerance, and only there, wherever the mesh stands: each vertex is compared with those of its
    own cell and of the cells about it on one grid of the tolerance, and the grid only finds the pairs."""
    v = np.asarray(vertices, dtype=float).reshape(-1, 3)
    label = np.arange(len(v))
    if not len(v) or not tolerance > 0.0:
        return label
    cell = np.floor((v - v.min(axis=0)) / (tolerance * (1.0 + 1e-9))).astype(np.int64)      # two within the tolerance are in one cell or in two that touch
    about = [step for step in itertools.product((-1, 0, 1), repeat=3) if step >= (0, 0, 0)]  # a cell and half the 26 about it: each pair of cells once
    at = np.unique(np.concatenate([cell + step for step in about]), axis=0, return_inverse=True)[1].reshape(len(about), len(v))
    order, count = np.argsort(at[0], kind="stable"), np.bincount(at[0], minlength=int(at.max()) + 1)
    start, first, second = np.cumsum(count) - count, [], []
    for there in at:
        n = count[there]
        i = np.repeat(label, n)
        j = order[np.repeat(start[there], n) + np.arange(int(n.sum())) - np.repeat(np.cumsum(n) - n, n)]
        near = (np.abs(v[i] - v[j]) <= tolerance).all(axis=1)
        first.append(i[near])
        second.append(j[near])
    first, second = np.concatenate(first), np.concatenate(second)
    while True:
        before, least = label, label.copy()
        low = np.minimum(label[first], label[second])
        np.minimum.at(least, first, low)
        np.minimum.at(least, second, low)
        label = least[least]
        if (label == before).all():
            return label


def _read(part, vertices, faces):
    """`solids`, and with each face's solid the fan of triangles, the faces of some area and the winding number
    before each of those: what Signed keeps."""
    v = np.asarray(vertices, dtype=float).reshape(-1, 3)
    face_of = np.repeat(np.arange(len(faces)), [len(face) - 2 for face in faces])
    fan = np.array([(face[0], face[k], face[k + 1]) for face in faces for k in range(1, len(face) - 1)], dtype=int).reshape(-1, 3)
    extent = float(np.linalg.norm(np.ptp(v, axis=0))) if len(v) else 0.0
    one = weld(v, WELD * extent)
    owner, edges, seam = list(range(len(faces))), {}, np.zeros(len(faces), dtype=bool)

    def root(k):
        while owner[k] != k:
            owner[k] = k = owner[owner[k]]
        return k

    for k, face in enumerate(faces):
        face = [int(one[i]) for i in face]
        seam[k] = len(set(face)) < 3                                                # the weld leaves it a point or a line
        for i, j in zip(face, face[1:] + face[:1]):
            if i != j:
                there = edges.setdefault((min(i, j), max(i, j)), [k, 0])
                there[1] += 1 if i < j else -1
                owner[root(k)] = root(there[0])
    of = np.array([root(k) for k in range(len(faces))], dtype=int)
    names = {r: n for n, r in enumerate(dict.fromkeys(of.tolist()))}                # solids numbered in the order of their first faces
    unmatched = {}
    for first, balance in edges.values():
        if balance:
            unmatched[names[of[first]]] = unmatched.get(names[of[first]], 0) + 1
    for n, count in sorted(unmatched.items()):
        raise RamError("mesh", "signed", f"part {part!r} is open: solid {n} of {len(names)} has {count} edge{'s' if count > 1 else ''} no face runs the other way")
    of = np.array([names[r] for r in of.tolist()], dtype=int)
    normal = np.zeros((len(faces), 3))
    np.add.at(normal, face_of, np.cross(v[fan[:, 1]] - v[fan[:, 0]], v[fan[:, 2]] - v[fan[:, 0]]))
    size = np.linalg.norm(normal, axis=1)
    flat = np.flatnonzero(size > 0.0)                                               # a face of no area has no side to be read on
    centre = np.array([v[list(faces[k])].mean(axis=0) for k in flat]).reshape(-1, 3)
    before = winding(v, fan, centre + NUDGE * extent * normal[flat] / size[flat, None])
    turned = np.flatnonzero(before < -0.5)
    if len(turned):
        mid = v.mean(axis=0)
        cone = np.einsum("ij,ij->i", v[fan[:, 0]] - mid, np.cross(v[fan[:, 1]] - mid, v[fan[:, 2]] - mid)) / 6.0
        for n in dict.fromkeys(of[flat[turned]].tolist()):                          # the solids with a turned face, in the order of those faces
            volume = math.fsum(cone[of[face_of] == n].tolist())
            if volume < 0.0 and not seam[of == n].all():                            # faces the weld closes up alone hold nothing: their sum is no volume
                mine = flat[turned[of[flat[turned]] == n]]
                raise RamError("mesh", "signed", f"part {part!r} is wound inside out: solid {n} of {len(names)} has a volume of {volume / extent ** 3:.3g} of the part's extent cubed, and {len(mine)} of its faces, from face {int(mine[0])}, stand before a region that winds {float(before[turned[of[flat[turned]] == n][0]]):.3g}")
        unit, rungs = normal[flat[turned]] / size[flat[turned], None], NUDGE * 10.0 ** (np.arange(25) / 4.0)      # the nudge to the whole extent, four to a decade
        still = winding(v, fan, (centre[turned][:, None, :] + (rungs[1:] * extent)[None, :, None] * unit[:, None, :]).reshape(-1, 3)).reshape(len(turned), -1) < -0.5
        held = float((0.5 * size[flat[turned]] * rungs[np.cumprod(still, axis=1).sum(axis=1)]).sum()) / extent ** 2
        if held >= THIN:
            k, area = int(flat[turned[0]]), size[flat[turned]]
            about = (centre[turned] * area[:, None]).sum(axis=0) / area.sum()
            reach = float(np.linalg.norm(centre[turned] - about, axis=1).max())
            raise RamError("mesh", "signed", f"part {part!r} crosses itself: {len(turned)} faces, from face {k} of solid {int(of[k])} of {len(names)}, stand before a region that winds {float(before[turned[0]]):.3g} and holds {held:.3g} of the part's extent cubed, "
                                             f"about ({about[0]:.4g}, {about[1]:.4g}, {about[2]:.4g}) and within {reach:.3g} of it, and no solid there has a negative volume: its surfaces cut through one another (cutters never joined, a fold), or a turned piece is welded into a whole one")
    return of, fan, flat, before


def solids(part, vertices, faces):
    """The solid each face of a part belongs to (faces joined across an edge are one solid), or a RamError where
    the part has no inside to sign. Nothing is repaired.

    Open. Vertices within WELD of the part's extent (its box's diagonal) of one another along every axis are read
    as one (`weld`), so a seam of coincident vertices is no hole. A solid with an edge no face runs the other way (a
    boundary edge, or two faces wound against each other across it) is open.

    A face is read NUDGE of the extent before its centroid, along its normal. Before a face of a whole solid the
    winding number is 0, or more where another solid covers it. A face is turned where the number there is under
    -0.5: it stands before a region that winds -1.

    Inside out. A solid with a turned face whose signed volume (the sum of a . (b x c) / 6 over its triangles, summed
    exactly) is negative is wound inside out, however little it holds: the bound is zero. A solid whose every face
    the weld closes up to a point or a line is a seam's leftover and has no volume to read. The turned face tells it
    from a cavity cut as its own inward shell, whose volume is negative too but whose faces have the cavity before
    them, which winds 0: that passes. So does a sliver, two sheets back to back, with no volume and nothing between
    the sheets to wind.

    Crossing. Turned faces where no solid's volume is negative stand before a region where the part's surfaces cut
    through one another: two cutters taken out of one solid and never joined, a bevel folded over a corner, a
    lathe's profile crossing itself, or a turned piece welded into a whole one, which the volume of the one solid
    hides. The region is measured: each turned face's area by how far out along its normal the number stays under
    -0.5 (the nudge, then four rungs to a decade up to the extent), summed. A part whose region holds THIN of its
    extent cubed or more is refused as crossing itself, with the faces, the region and where it lies (the turned
    faces' centre by area, in the frame the vertices are given in, and how far the farthest is from it). Less is
    let be: there the part reads outside in what its author took for inside."""
    return _read(part, vertices, faces)[0]


def placed(vertices, faces, matrix):
    """A local mesh in the frame a 4 by 4 `matrix` carries it to: the vertices carried, and each face turned back
    where the matrix mirrors (its determinant is negative), so a part mirrored by a negative scale is wound as its
    own mesh is."""
    m = np.asarray(matrix, dtype=float).reshape(4, 4)
    v = np.asarray(vertices, dtype=float).reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
    return v, [tuple(face)[::-1] if np.linalg.det(m[:3, :3]) < 0.0 else tuple(face) for face in faces]


class Signed:
    """The distance oracle over meshes: distance(part, points) is the distance to the part's surface, negative
    where the point is inside the part (its depth), capped at `cap` outside only. shells: part -> [(vertices
    (N, 3), faces)], in the rest frame of the part's body. Every solid of a part (`solids`) is closed and wound
    counterclockwise seen from outside: a part that is open, wound inside out or crossing itself is refused when
    the oracle is made, by a RamError that names the part and the solid with its edge count or its negative volume,
    or the turned faces, their region and where it lies. A
    shell may be (vertices, faces, matrix), a local mesh and the 4 by 4 that carries it to the body's rest frame:
    it is read as `placed` gives it, the faces of a mirrored one (a negative scale) turned back, so a caller hands
    a mirrored object's own mesh and its matrix and never a mesh it carried itself. Inside is where `inside`
    says, by the winding number of all the part's faces (a face of more than three corners as a fan): solids that
    overlap, in one mesh or several, welded or not, read inside wherever any is. The depth is to the nearest
    exposed face: one whose centroid, set NUDGE of the part's extent off the face along its normal, is not inside
    the part. A face buried in another solid is not the part's surface and is left out. A face that crosses
    another solid is taken whole by where its centroid is: left out, the depth by it reads greater than it is;
    kept, a point by its buried stretch reads shallower than the part's surface is. Outside, the distance is to
    the nearest face of all. An unknown part raises. Needs Blender's mathutils (BVHTree) for the nearest face."""

    def __init__(self, shells, cap=None):
        from mathutils import Vector
        from mathutils.bvhtree import BVHTree
        self.cap, self.asked, self.vector, self.parts = cap, 0, Vector, {}
        for part, made in shells.items():
            verts, faces, at = [], [], 0
            for v, f, *matrix in made:
                v, f = placed(v, f, *matrix) if matrix else (np.asarray(v, dtype=float).reshape(-1, 3), f)
                verts.append(v)
                faces += [tuple(at + int(i) for i in face) for face in f]
                at += len(v)
            verts = np.concatenate(verts)
            _, fan, flat, before = _read(part, verts, faces)
            exposed = [faces[k] for k in flat[before < 0.5]]
            if not exposed:
                raise RamError("mesh", "signed", f"part {part!r} has no exposed face")
            self.parts[part] = (BVHTree.FromPolygons(verts.tolist(), faces, epsilon=0.0), BVHTree.FromPolygons(verts.tolist(), exposed, epsilon=0.0), verts, fan)

    def __call__(self, part, pts):
        pts = np.asarray(pts, dtype=float).reshape(-1, 3)
        self.asked += len(pts)
        tree, surface, verts, fan = self.parts[part]
        out = np.full(len(pts), math.inf if self.cap is None else self.cap)
        for i in np.flatnonzero(inside(verts, fan, pts)):
            out[i] = -surface.find_nearest(self.vector(pts[i]))[3]
        for i in np.flatnonzero(out >= 0):
            hit = tree.find_nearest(self.vector(pts[i]), self.cap) if self.cap else tree.find_nearest(self.vector(pts[i]))
            if hit[0] is not None:
                out[i] = hit[3]
        return out
