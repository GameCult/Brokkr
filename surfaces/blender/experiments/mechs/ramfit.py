"""A ram solver for one-axis joints: seats both ends of a hydraulic ram across a hinge and checks stroke, lever arm
and clearance over the joint's whole range. numpy and the standard library only, no Blender (the shape
brokkr_kitbash/core.py keeps), so it can move into core as it stands; test_ramfit.py runs it under plain Python.

A ram spans a hinge: its base pin (seat a) is fixed to the parent, its rod eye (seat b) to the child, which turns
about `axis` through `pivot` from `lo` to `hi` degrees. Both seats are given in the joint's rest frame (angle 0).

    fit(pivot, axis, a, b, lo, hi, Ram(bore))            one seat pair: a Fit (lengths, barrel, stroke, arm, clearance,
                                                         ok, and `why` when it is not)
    search(pivot, axis, seats_a, seats_b, lo, hi, ram)   the best pair of two candidate lists, or, when none fits, a
                                                         tally of why each pair failed and the nearest miss
    Fit.at(angle)                                        the ram's pose at an angle: base, eye, pin-to-pin length,
                                                         rod extension
    Fit.sweep("a" | "b")                                 the ram's centre lines over the range as seen from the
                                                         parent or the child: what a recess must clear
    Fit.envelope("a" | "b", margin)                      points of the swept ram's surface in that frame; their hull
                                                         or bounding box is the recess

What a ram needs (all lengths in units the caller chose, radii from `bore`):
  stroke     the pin-to-pin length runs L_min..L_max; the rod travels L_max - L_min plus `over` at each end, and
             the barrel must hold that travel plus the piston and gland (`gland`) while fitting, fully closed, in
             L_min: closed = e_a + barrel + e_b <= L_min - over. A `tail` > 0 is a trunnion-mounted ram: the base
             pin sits on the barrel `tail` ahead of its back end, which buys a longer barrel for the same L_min.
  arm        the lever arm about the hinge (axis . ((eye - pivot) x direction)) must keep one sign (no dead centre)
             and stay at or above `min_arm` in magnitude everywhere in the range.
  clearance  barrel and rod, as capsules, must stay `gap` clear of every obstacle: ("capsule", p, q, r) or
             ("box", lo, hi), listed for the parent (obstacles_a, fixed) and the child (obstacles_b, turning).
"""
import math
from dataclasses import dataclass, field

import numpy as np


@dataclass
class Ram:
    """A ram's proportions. Lengths default from the bore radius."""
    bore: float
    rod: float = None          # rod radius
    barrel_r: float = None     # barrel outer radius
    e_a: float = None          # base pin centre to the barrel's back end
    e_b: float = None          # rod eye centre to the rod's shoulder (what stays out of the barrel, closed)
    gland: float = None        # piston and gland: barrel length that is not stroke
    over: float = None         # spare travel at each end of the stroke
    tail: float = 0.0          # trunnion mount: barrel behind the base pin (replaces e_a)
    min_arm: float = None      # least lever arm
    gap: float = None          # least clearance to an obstacle

    def __post_init__(self):
        b = self.bore
        for name, value in (("rod", 0.5 * b), ("barrel_r", 1.25 * b), ("e_a", 1.7 * b), ("e_b", 1.7 * b), ("gland", 1.3 * b), ("over", 0.2 * b),
                            ("min_arm", 1.5 * b), ("gap", 0.15 * b)):
            if getattr(self, name) is None:
                setattr(self, name, value)

    @property
    def back(self):
        """Signed distance from the base pin to the barrel's back end along the ram (negative: behind the pin)."""
        return -self.tail if self.tail > 0 else self.e_a


def rotation(axis, degrees):
    """3x3 rotation about a unit axis (Rodrigues)."""
    x, y, z = axis
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]], dtype=float)
    return np.eye(3) * c + s * k + (1 - c) * np.outer(axis, axis)


def turned(pivot, axis, point, degrees):
    return pivot + rotation(axis, degrees) @ (np.asarray(point, dtype=float) - pivot)


def _segment_segment(p1, q1, p2, q2):
    """Least distance between two segments (Ericson, Real-Time Collision Detection 5.1.9)."""
    d1, d2, r = q1 - p1, q2 - p2, p1 - p2
    a, e, f = d1 @ d1, d2 @ d2, d2 @ r
    if a < 1e-12 and e < 1e-12:
        return float(np.linalg.norm(r))
    if a < 1e-12:
        s, t = 0.0, min(max(f / e, 0.0), 1.0)
    else:
        c = d1 @ r
        if e < 1e-12:
            t, s = 0.0, min(max(-c / a, 0.0), 1.0)
        else:
            b = d1 @ d2
            den = a * e - b * b
            s = min(max((b * f - c * e) / den, 0.0), 1.0) if den > 1e-12 else 0.0
            t = (b * s + f) / e
            if t < 0.0:
                t, s = 0.0, min(max(-c / a, 0.0), 1.0)
            elif t > 1.0:
                t, s = 1.0, min(max((b - c) / a, 0.0), 1.0)
    return float(np.linalg.norm(p1 + d1 * s - p2 - d2 * t))


def _segment_box(p, q, lo, hi, samples=24):
    """Least distance from a segment to an axis-aligned box, by sampling the segment (0 inside)."""
    t = np.linspace(0.0, 1.0, samples)[:, None]
    pts = p + (q - p) * t
    d = np.maximum(np.maximum(lo - pts, pts - hi), 0.0)
    return float(np.sqrt((d * d).sum(axis=1)).min())


def _clear(p, q, r, obstacle):
    """Clearance of a capsule (p, q, r) from an obstacle: negative when they overlap."""
    kind = obstacle[0]
    if kind == "capsule":
        return _segment_segment(p, q, np.asarray(obstacle[1], float), np.asarray(obstacle[2], float)) - r - obstacle[3]
    if kind == "box":
        return _segment_box(p, q, np.asarray(obstacle[1], float), np.asarray(obstacle[2], float)) - r
    raise ValueError(f"unknown obstacle kind {kind!r}")


@dataclass
class Fit:
    ok: bool
    why: list
    ram: Ram
    pivot: np.ndarray
    axis: np.ndarray
    a: np.ndarray
    b: np.ndarray
    lo: float
    hi: float
    l_min: float
    l_max: float
    travel: float              # L_max - L_min
    barrel: float              # barrel length
    stroke: float              # travel the barrel holds
    spare: float               # stroke - (travel + 2 over): negative when the stroke does not fit
    arm_min: float             # least |lever arm| in the range
    arm_sign: int              # 0 when the arm changes sign (a dead centre inside the range)
    clear_min: float           # least clearance to an obstacle minus the asked gap; inf when there are none
    clear_at: tuple            # (angle, which obstacle list, index) of the least clearance
    table: list = field(default_factory=list)   # (angle, length, arm, clearance) per sample

    def at(self, degrees):
        """The ram at an angle: base pin, rod eye, unit direction, pin-to-pin length, rod extension from closed."""
        eye = turned(self.pivot, self.axis, self.b, degrees)
        span = eye - self.a
        length = float(np.linalg.norm(span))
        closed = self.ram.back + self.barrel + self.ram.e_b
        return {"base": self.a, "eye": eye, "dir": span / length, "length": length, "extension": length - closed}

    def sweep(self, frame, steps=13):
        """The ram's centre line (base, eye) at each sample of the range, in the parent's rest frame ("a") or the
        child's ("b")."""
        out = []
        for angle in np.linspace(self.lo, self.hi, steps):
            if frame == "a":
                out.append((self.a.copy(), turned(self.pivot, self.axis, self.b, angle)))
            else:
                out.append((turned(self.pivot, self.axis, self.a, -angle), self.b.copy()))
        return out

    def envelope(self, frame, margin=0.0, steps=13, around=8):
        """Points on the swept ram's surface in a frame, the barrel radius grown by `margin`: the recess to cut
        is their hull or their bounding box. The tail of a trunnion-mounted ram is included."""
        r = self.ram.barrel_r + margin
        pts = []
        for base, eye in self.sweep(frame, steps):
            u = (eye - base) / np.linalg.norm(eye - base)
            side = np.cross(u, self.axis)
            side = side / np.linalg.norm(side)
            start = base + u * min(self.ram.back, 0.0)
            for centre in (start, eye):
                for k in range(around):
                    ang = 2 * math.pi * k / around
                    pts.append(centre + r * (math.cos(ang) * side + math.sin(ang) * self.axis))
        return np.array(pts)

    def report(self):
        """One line for a log or a sheet."""
        state = "OK" if self.ok else "NO (" + "; ".join(self.why) + ")"
        return (f"{state}: L {self.l_min:.3f}..{self.l_max:.3f}, barrel {self.barrel:.3f}, stroke {self.stroke:.3f} for travel {self.travel:.3f} "
                f"(spare {self.spare:+.3f}), arm >= {self.arm_min:.3f}, clear {self.clear_min:+.3f}")


def fit(pivot, axis, a, b, lo, hi, ram, obstacles_a=(), obstacles_b=(), steps=25):
    """Seat a ram between a (on the parent) and b (on the child, at angle 0) and check it from lo to hi degrees."""
    pivot, a, b = (np.asarray(v, dtype=float) for v in (pivot, a, b))
    axis = np.asarray(axis, dtype=float)
    axis = axis / np.linalg.norm(axis)
    angles = np.linspace(lo, hi, steps)
    table, clear_min, clear_at = [], math.inf, None
    lengths, arms = [], []
    for angle in angles:
        eye = turned(pivot, axis, b, angle)
        span = eye - a
        length = float(np.linalg.norm(span))
        u = span / max(length, 1e-9)
        lengths.append(length)
        arms.append(float(axis @ np.cross(eye - pivot, u)))
    l_min, l_max = min(lengths), max(lengths)
    travel = l_max - l_min
    barrel = l_min - ram.over - ram.back - ram.e_b
    stroke = barrel - ram.gland
    spare = stroke - (travel + 2 * ram.over)
    closed = ram.back + barrel + ram.e_b
    for angle, length, arm in zip(angles, lengths, arms):
        eye = turned(pivot, axis, b, angle)
        u = (eye - a) / max(length, 1e-9)
        barrel_seg = (a + u * ram.back, a + u * (ram.back + max(barrel, 1e-6)))
        rod_seg = (barrel_seg[1], eye - u * ram.e_b * 0.4)
        least = math.inf
        for which, obstacles, back_angle in (("a", obstacles_a, 0.0), ("b", obstacles_b, angle)):
            for index, obstacle in enumerate(obstacles):
                for (p, q), r in ((barrel_seg, ram.barrel_r), (rod_seg, ram.rod)):
                    if back_angle:      # a child obstacle is fixed in the child's frame: bring the ram into it
                        p, q = turned(pivot, axis, p, -back_angle), turned(pivot, axis, q, -back_angle)
                    c = _clear(p, q, r, obstacle) - ram.gap
                    least = min(least, c)
                    if c < clear_min:
                        clear_min, clear_at = c, (float(angle), which, index)
        table.append((float(angle), length, arm, least))
    signs = {1 if arm > 0 else -1 for arm in arms if abs(arm) > 1e-9}
    arm_sign = signs.pop() if len(signs) == 1 else 0
    arm_min = min(abs(arm) for arm in arms)
    why = []
    if barrel <= ram.gland or spare < -1e-9:
        why.append(f"stroke: travel {travel:.3f} needs {travel + 2 * ram.over + ram.gland + ram.back + ram.e_b + ram.over:.3f} closed, L_min is {l_min:.3f}")
    if arm_sign == 0:
        why.append("toggle: the lever arm changes sign inside the range")
    elif arm_min < ram.min_arm:
        why.append(f"arm: least lever arm {arm_min:.3f} under {ram.min_arm:.3f}")
    if clear_min < 0:
        why.append(f"clash: {-clear_min:.3f} inside {'parent' if clear_at[1] == 'a' else 'child'} obstacle {clear_at[2]} at {clear_at[0]:.0f} deg")
    return Fit(not why, why, ram, pivot, axis, a, b, float(lo), float(hi), l_min, l_max, travel, barrel, stroke, spare, arm_min, arm_sign, clear_min, clear_at, table)


@dataclass
class Search:
    best: Fit                  # the best fitting pair, or the nearest miss when none fits
    found: bool
    tried: int
    fits: int
    tally: dict                # reason -> pairs that failed for it (a pair can fail for several)
    pair: tuple                # indices into seats_a, seats_b

    def report(self):
        head = f"{self.fits} of {self.tried} seat pairs fit" if self.found else f"no seat pair of {self.tried} fits"
        reasons = ", ".join(f"{k} {v}" for k, v in sorted(self.tally.items()))
        return f"{head}{' (failed: ' + reasons + ')' if reasons else ''}; {'best' if self.found else 'nearest'} a[{self.pair[0]}] b[{self.pair[1]}]: {self.best.report()}"


def search(pivot, axis, seats_a, seats_b, lo, hi, ram, obstacles_a=(), obstacles_b=(), steps=25):
    """Try every pair of candidate seats. The best fit is the one with the largest least lever arm (the ram that
    works least hard), ties going to the larger clearance. When no pair fits, the answer says why: a tally of the
    reasons, and the nearest miss (the pair with the smallest total shortfall), so the caller can move a seat,
    narrow the range or shrink the bore instead of guessing."""
    best, best_key, miss, miss_key = None, None, None, None
    tally, fits, tried = {}, 0, 0
    for i, a in enumerate(seats_a):
        for j, b in enumerate(seats_b):
            tried += 1
            f = fit(pivot, axis, a, b, lo, hi, ram, obstacles_a, obstacles_b, steps)
            if f.ok:
                fits += 1
                key = (round(f.arm_min, 6), min(f.clear_min, 1e6))
                if best is None or key > best_key:
                    best, best_key, pair = f, key, (i, j)
            else:
                for reason in f.why:
                    tally[reason.split(":")[0]] = tally.get(reason.split(":")[0], 0) + 1
                short = max(-f.spare, 0.0) + max(ram.min_arm - f.arm_min, 0.0) + (ram.min_arm if f.arm_sign == 0 else 0.0) + max(-f.clear_min, 0.0)
                if miss is None or short < miss_key:
                    miss, miss_key, miss_pair = f, short, (i, j)
    if best is not None:
        return Search(best, True, tried, fits, tally, pair)
    return Search(miss, False, tried, 0, tally, miss_pair)


def grid(lo, hi, counts):
    """Candidate seats on a box or a face of one: counts per axis (1 keeps the middle of that axis)."""
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    axes = [np.linspace(lo[k], hi[k], n) if n > 1 else np.array([(lo[k] + hi[k]) / 2]) for k, n in enumerate(counts)]
    return [np.array((x, y, z)) for x in axes[0] for y in axes[1] for z in axes[2]]
