"""brokkr_kitbash/ram.py under plain Python: each case is a mechanism whose answer is known by hand, by a second
method (central differences, loop closure) or from the R-3 knee probes the docs cite. Bodies are analytic signed
distance oracles: boxes, capsules and cylinders across x, each a named part of a body. They defend the gate's rule;
the R-3 knee's clearance on meshes is the Blender reading docs/kitbash.md states, not these stand-ins.

Bounds follow lodur:ruling:deterministic-bound-margin: the geometric mean of the shipped reading and the least
mutant's, both written beside the constant."""
import importlib.util
import json
import math
import sys
import unittest
from dataclasses import replace
from pathlib import Path

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

SURFACE = Path(__file__).resolve().parents[1]
if np is not None:
    spec = importlib.util.spec_from_file_location("brokkr_kitbash_ram", SURFACE / "brokkr_kitbash" / "ram.py")
    R = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = R
    spec.loader.exec_module(R)

X, O = (1.0, 0.0, 0.0), (0.0, 0.0, 0.0)


def turned(point, degrees, pivot=O, axis=X):
    """A point turned about an axis: Rodrigues by matrix, a second route to ram._rot."""
    x, y, z = axis
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]], dtype=float)
    m = np.eye(3) * c + s * k + (1 - c) * np.outer(axis, axis)
    return np.asarray(pivot, float) + m @ (np.asarray(point, float) - np.asarray(pivot, float))


class Bodies:
    """A signed distance oracle over analytic shapes. parts: name -> (body, shapes), a shape ("capsule", p, q, r),
    ("box", lo, hi) or ("cyl", centre, r, half): a cylinder across x. Inside a shape the distance is negative, its
    depth. `cap` caps what it returns outside. A part it was not given raises."""

    def __init__(self, parts, cap=None):
        self.parts = {name: body for name, (body, _) in parts.items()}
        self.shapes = {name: list(shapes) for name, (_, shapes) in parts.items()}
        self.cap, self.asked = cap, 0

    @staticmethod
    def one(shape, pts):
        if shape[0] == "capsule":
            p, q = np.asarray(shape[1], float), np.asarray(shape[2], float)
            along = q - p
            t = np.clip(((pts - p) @ along) / max(along @ along, 1e-18), 0.0, 1.0)
            return np.linalg.norm(pts - p - t[:, None] * along, axis=1) - shape[3]
        if shape[0] == "box":
            out = np.maximum(np.asarray(shape[1], float) - pts, pts - np.asarray(shape[2], float))
            return np.linalg.norm(np.maximum(out, 0.0), axis=1) + np.minimum(out.max(axis=1), 0.0)
        rel = pts - np.asarray(shape[1], float)
        round_, flat = np.hypot(rel[:, 1], rel[:, 2]) - shape[2], np.abs(rel[:, 0]) - shape[3]
        return np.hypot(np.maximum(round_, 0.0), np.maximum(flat, 0.0)) + np.minimum(np.maximum(round_, flat), 0.0)

    def __call__(self, part, pts):
        self.asked += len(pts)
        out = np.full(len(pts), math.inf)
        for shape in self.shapes[part]:
            out = np.minimum(out, self.one(shape, pts))
        return out if self.cap is None else np.minimum(out, self.cap)


def two(parent=(), child=(), cap=None, **more):
    """Bodies of a direct ram: one part a body, named for it, and any more parts given as name=(body, shapes)."""
    return Bodies({"parent": ("parent", parent), "child": ("child", child), **more}, cap)


def dressed(m, bodies, touch=None):
    """The mechanism with the bodies' parts in its record, and what each member may touch."""
    return replace(m, parts=bodies.parts, touch=touch or {})


def yz(p, x=0.0):
    return (x, float(p[0]), float(p[1]))


def grid(lo, hi, counts):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    axes = [np.linspace(lo[k], hi[k], n) if n > 1 else np.array([(lo[k] + hi[k]) / 2]) for k, n in enumerate(counts)]
    return [np.array((x, y, z)) for x in axes[0] for y in axes[1] for z in axes[2]]


# The R-3 knee (pivot at the origin, hinge x, shin hanging -z, flexing negative), bore 0.042: the bodies of the
# clevis knee as the joint library draws them, without its ram.
BORE = 0.042
R3_THIGH = [("box", (-0.13, -0.14, 0.3), (0.13, 0.14, 1.15)), ("box", (-0.095, -0.12, 0.0), (0.095, 0.12, 0.4)), ("cyl", O, 0.225, 0.095)]
R3_SHIN = ([("cyl", O, 0.25, 0.18), ("cyl", O, 0.19, 0.205), ("box", (-0.11, -0.11, -0.95), (0.11, 0.11, -0.49)),
            ("box", (-0.21, 0.12, -0.91), (0.21, 0.18, -0.33)), ("box", (-0.2325, -0.1, -0.87), (-0.1875, 0.1, -0.37)),
            ("box", (0.1875, -0.1, -0.87), (0.2325, 0.1, -0.37))]
           # the cheeks taper from the hub's 0.25 to 0.12 at the foot: five steps outside the taper
           + [("box", (-0.18, -(0.25 - 0.026 * k), -0.19 * (k + 1)), (0.18, 0.25 - 0.026 * k, -0.19 * k)) for k in range(5)])
X_COUPLER, X_ROCKER = 0.3275, 0.3675     # the twin link plates' centres as the R-3 probe stacks them (0.31..0.345, 0.35..0.385)

# P2's deep knee: a four-bar behind the knee (y < 0), where the shin folds to.
DEEP = {"a": (-0.45, 1.15), "rocker": (-0.2320142211320173, 0.4604939911625098), "p": (-0.43650046730511183, -0.017951928782268284),
        "c": (0.06881023105761902, -0.3143743967236484), "d": (-0.43650046730511183, -0.017951928782268284)}
# P2's bell crank: in front of the knee (y > 0), which the shin leaves as it folds.
CRANK = {"a": (0.45, 1.15), "rocker": (0.3171126791600819, 0.3216537818398838), "p": (0.7282866960904424, 0.43261578669776135),
         "c": (0.34929485118682846, 0.14862538079826304), "d": (0.48651463351122515, 0.49166254003196397)}


def r3(kind, pins, side=1.0, lo=-125.0, hi=0.0):
    """An R-3 linkage with its links' plates on one side of the knee: the ram on the centre plane."""
    at = {"a": 0.0, "p": 0.0, "d": 0.0, "rocker": side * X_ROCKER, "c": side * X_COUPLER}
    return R.Mechanism(kind, O, X, lo, hi, **{name: yz(pins[name], at[name]) for name in pins})


def r3_bodies(m, ram, cap=None):
    """(Bodies, touch) of an R-3 linkage: the thigh and shin, and the mechanism's own links as parts: twin plates
    of link_r, the rocker's axle through the knee's width, and the pins at p, c and (a bell crank) d. Each member
    may touch its own plates and pins and the plates stacked beside it on a pin it rides; the ram, its eye's pin."""
    def twin(p, q, x):
        return [("capsule", (s * x, p[1], p[2]), (s * x, q[1], q[2]), ram.link_r) for s in (-1.0, 1.0)]

    def across(at, r):
        return [("capsule", (-X_ROCKER, at[1], at[2]), (X_ROCKER, at[1], at[2]), r)]
    crank = m.kind == "bell_crank"
    parts = {"thigh": ("parent", R3_THIGH), "shin": ("child", R3_SHIN),
             "rocker plates": ("rocker", twin(m.rocker, m.p, X_ROCKER) + (twin(m.rocker, m.d, X_ROCKER) if crank else [])),
             "rocker axle": ("rocker", across(m.rocker, 0.028)), "pin p": ("rocker", across(m.p, 0.026)),
             "coupler plates": ("coupler", twin(m.p, m.c, X_COUPLER)), "pin c": ("coupler", across(m.c, 0.026))}
    own = ["rocker plates", "rocker axle", "pin p"] + (["pin d"] if crank else [])
    touch = {"barrel": ["pin p"], "rod": ["pin p"], "rocker": own + ["coupler plates"], "coupler": ["coupler plates", "pin c", "rocker plates", "pin p"]}
    if crank:
        parts["pin d"] = ("rocker", across(m.d, 0.026))
        touch.update({"barrel": ["pin d"], "rod": ["pin d"], "rocker arm": own})
    return Bodies(parts, cap), touch


@unittest.skipIf(np is None, "numpy is not installed")
class HandCases(unittest.TestCase):
    """The six hand cases of the solver this one replaces, on a direct ram."""
    A, B = (0, -0.3, 1.0), (0, -0.3, -1.0)

    def direct(self, lo, hi, a=None, b=None):
        return R.Mechanism("direct", O, X, lo, hi, a=self.A if a is None else a, b=self.B if b is None else b)

    def test_lengths_by_hand(self):
        m = self.direct(-60, 0)
        rest = R.pose(m, 0.0)
        self.assertAlmostEqual(float(rest.L[0]), 2.0, places=12)
        # at rest the ram runs along z at y = -0.3: its arm about x is 0.3
        self.assertAlmostEqual(abs(float(rest.dL[0])), 0.3, places=12)
        f = R.fit(m, R.Ram(0.05))
        eye = turned(self.B, -60)
        self.assertAlmostEqual(f.l_min, float(np.linalg.norm(eye - np.array(self.A))), places=12)
        self.assertAlmostEqual(f.barrel + f.ram.e_a + f.ram.e_b + f.ram.over, f.l_min, places=12)
        self.assertAlmostEqual(float(R.extension(m, f.ram, 0.0)[0]), f.travel + f.ram.over, places=12)
        self.assertAlmostEqual(float(R.extension(m, f.ram, -60.0)[0]), f.ram.over, places=12)
        self.assertEqual(f.barrel, R.barrel_length(m, f.ram))

    def test_stroke_refused_and_a_trunnion_holds_more(self):
        m = self.direct(-120, 0, (0, -0.25, 0.3), (0, -0.25, -0.3))
        with self.assertRaises(R.RamError) as caught:
            R.fit(m, R.Ram(0.05))
        self.assertEqual((caught.exception.kind, caught.exception.gate), ("direct", "stroke"))
        # the refusal names the angle of the shortest length and the eye's pin
        angles = np.linspace(-120, 0, 25)
        shortest = float(angles[int(np.argmin(R.length(m, angles)))])
        self.assertEqual((caught.exception.angle, caught.exception.pin), (shortest, "b"))
        self.assertIn(f"direct ram: stroke at {shortest:g} deg (pin b)", str(caught.exception))
        trunnion = R._fit(m, R.Ram(0.05, tail=0.25))
        self.assertGreater(trunnion.barrel, caught.exception.fit.barrel + 0.3)

    def test_spare_counts_the_overtravel_at_both_ends(self):
        # barrel = L_min - over - e_a - e_b and spare = barrel - gland - travel - 2 over, by hand
        m, ram = self.direct(-60, 0), R.Ram(0.05)
        f = R.fit(m, ram)
        self.assertAlmostEqual(f.spare, f.l_min - 3 * ram.over - ram.e_a - ram.e_b - ram.gland - f.travel, places=12)
        # a ram whose stroke fits only without the overtravel is refused
        tight = R.Ram(0.05, over=(f.l_min - ram.e_a - ram.e_b - ram.gland - f.travel) / 3 + 1e-6)
        with self.assertRaises(R.RamError) as caught:
            R.fit(m, tight)
        self.assertEqual(caught.exception.gate, "stroke")

    def test_toggle_refused(self):
        # a ram whose line crosses the hinge axis inside the range has a dead centre; its arm is not small at
        # either end, so only the sign tells
        m = self.direct(-40, 40, (0, 0.0, 1.0), (0, 0.2, -1.0))
        with self.assertRaises(R.RamError) as caught:
            R.fit(m, R.Ram(0.04, min_arm=0.0))
        refusal = caught.exception
        self.assertEqual(refusal.gate, "toggle")
        self.assertEqual(refusal.fit.arm_sign, 0)
        self.assertTrue(-40 < refusal.angle < 40, refusal.angle)
        self.assertEqual(refusal.pin, "b")
        self.assertIn(f"toggle at {refusal.angle:g} deg (pin b)", str(refusal))
        # the dead centre 1.7 degrees inside one end: past it the arm is 0.015 at most, and its sign still tells
        edge = R._fit(self.direct(-13, 40, (0, 0.0, 1.0), (0, 0.2, -1.0)), R.Ram(0.04, min_arm=0.0))
        self.assertEqual([w[0] for w in edge.why], ["toggle"])
        self.assertLess(max(row[2] for row in edge.table), TOGGLE_ARM)

    def test_clash_and_which(self):
        m, ram = self.direct(-60, 0), R.Ram(0.05)
        thin = two(parent=[("capsule", (-0.5, 0, 0), (0.5, 0, 0), 0.2)])
        f = R.fit(dressed(m, thin), ram, distance=thin, spacing=0.02)
        self.assertGreater(f.clear_min, 0.0)
        thick = two(parent=[("capsule", (-0.5, 0, 0), (0.5, 0, 0), 0.3)])
        with self.assertRaises(R.RamError) as caught:
            R.fit(dressed(m, thick), ram, distance=thick, spacing=0.02)
        refusal = caught.exception
        self.assertEqual(refusal.gate, "clash")
        self.assertIn("part 'parent' (parent)", str(refusal))
        self.assertEqual(refusal.fit.clear_at[2], "parent")
        # the refusal names the angle and the nearer pin of the member
        self.assertEqual(refusal.pin, refusal.fit.clear_at[3])
        self.assertIn(refusal.pin, ("a", "b"))
        self.assertIn(f"clash at {refusal.angle:g} deg (pin {refusal.pin})", str(refusal))
        # an obstacle that turns with the child is the same obstacle, turned, on the parent
        p, q = np.array((-0.2, -0.6, -0.9)), np.array((0.2, -0.6, -0.5))
        wide = self.direct(-50, 35)
        for angle in (-50.0, 0.0, 35.0):
            on_child, on_parent = two(child=[("capsule", p, q, 0.1)]), two(parent=[("capsule", turned(p, angle), turned(q, angle), 0.1)])
            mine, theirs = R.clearance(dressed(wide, on_child), ram, angle, on_child), R.clearance(dressed(wide, on_parent), ram, angle, on_parent)
            self.assertAlmostEqual(float(mine.margin[0]), float(theirs.margin[0]), places=9)
            self.assertEqual(mine.where[2], "child")
        box = two(parent=[("box", (-0.2, -0.36, -0.2), (0.2, -0.2, 0.2))])
        self.assertLess(R._fit(dressed(self.direct(-10, 0), box), ram, distance=box).clear_min, 0.0)

    def test_search_tally_and_nearest_miss(self):
        ram, hinge = R.Ram(0.05), {"pivot": O, "axis": X, "lo": -70, "hi": 0}
        seats = {"a": grid((0, -0.5, 0.4), (0, -0.2, 1.2), (1, 3, 5)), "b": grid((0, -0.5, -1.2), (0, -0.2, -0.4), (1, 3, 5))}
        pin = two(parent=[("capsule", (-0.5, 0, 0), (0.5, 0, 0), 0.18)])
        s = R.search("direct", hinge, ram, seats, world=lambda m: (pin.parts, {}, pin))
        self.assertTrue(s.found and s.best.ok and s.fits < s.tried == 225 and s.tally, s.report())
        for a in seats["a"]:        # no fitting pair has a larger least arm
            for b in seats["b"]:
                f = R._fit(dressed(R.Mechanism("direct", O, X, -70, 0, a=a, b=b), pin), ram, distance=pin)
                self.assertTrue(not f.ok or f.arm_min <= s.best.arm_min + 1e-9)
        none = R.search("direct", {**hinge, "lo": -100}, ram, {"a": [(0, -0.1, 0.2)], "b": [(0, -0.1, -0.2)]})
        self.assertFalse(none.found)
        self.assertIn("stroke", none.tally)
        self.assertIn("no candidate of 1 fits", none.report())
        self.assertFalse(none.best.ok)
        self.assertEqual(tuple(none.seat["a"]), (0, -0.1, 0.2))

    def test_swept_holds_the_ram(self):
        f = R.fit(self.direct(-60, 0), R.Ram(0.05))
        for body in ("parent", "child"):
            pts = R.swept(f, body, margin=0.02)
            lo, hi = pts.min(axis=0), pts.max(axis=0)
            p = R.pose(f.m, np.linspace(-60, 0, 31))
            line = p.base[:, None, :] + (p.eye - p.base)[:, None, :] * np.linspace(0, 1, 9)[None, :, None]
            inside = R._into(f.m, p, body, line).reshape(-1, 3)
            self.assertTrue((inside >= lo - 1e-9).all() and (inside <= hi + 1e-9).all(), body)
        # seen from the child the eye stands still
        self.assertLess(float(np.abs(R._into(f.m, p, "child", p.eye[:, None, :]) - np.array(self.B)).max()), 1e-12)
        with self.assertRaises(R.RamError):
            R.swept(f, "rocker")

    def test_swept_grows_by_the_margin_and_holds_a_trunnions_tail(self):
        m = self.direct(-60, 0)
        f = R.fit(m, R.Ram(0.05))
        bare, grown = R.swept(f, "parent"), R.swept(f, "parent", margin=0.02)
        self.assertAlmostEqual(float(grown[:, 0].max() - bare[:, 0].max()), 0.02, places=12)       # across the ram, along the axis
        # a trunnion's barrel runs `tail` behind the base pin, here upward: the sweep reaches there
        tail = R.swept(R._fit(m, R.Ram(0.05, tail=0.25)), "parent")
        self.assertTrue(0.2 < float(tail[:, 2].max() - bare[:, 2].max()) <= 0.25)


@unittest.skipIf(np is None, "numpy is not installed")
class Loop(unittest.TestCase):
    def test_loop_closes(self):
        for kind, pins in (("four_bar", DEEP), ("bell_crank", CRANK)):
            m = r3(kind, pins)
            p = R.pose(m, np.linspace(-125, 0, 49))
            n = np.array(X)
            # the coupler keeps its length, the rocker its own
            self.assertLess(float(np.abs(np.linalg.norm(R._flat(p.P - p.C, n), axis=1) - m.lc).max()), LOOP_BOUND, kind)
            self.assertLess(float(np.abs(np.linalg.norm(R._flat(p.P - m.rocker, n), axis=1) - m.lr).max()), LOOP_BOUND, kind)
            # the coupler body, carried by its angle from the rocker's pin, lands its c on the child's c
            for i, angle in enumerate(p.degrees):
                c_on_coupler = p.P[i] + R._flat(turned(m.c - m.p, math.degrees(p.psi[i]), O), n)
                self.assertLess(float(np.linalg.norm(R._flat(c_on_coupler - turned(m.c, angle), n))), LOOP_BOUND, (kind, angle))
            # and the rest pose is the record's
            self.assertLess(float(np.abs(p.P[-1] - m.p).max()), 1e-12)
            self.assertLess(float(np.abs(p.eye[-1] - m.d).max()), 1e-12)

    def test_the_branch_is_the_rest_poses_at_every_angle(self):
        # the pin p keeps its side of R -> c from rest: an angle alone gives the pose, in any order, and a mirror
        # solution (the other circle crossing) is never taken, however close it comes
        m = r3("four_bar", DEEP)
        n = np.array(X)
        angles = np.linspace(-125, 0, 49)
        shuffled = np.random.default_rng(5).permutation(angles)
        whole = R.pose(m, shuffled)
        for i in (0, 17, 48):
            alone = R.pose(m, float(shuffled[i]))
            self.assertEqual(alone.P[0].tolist(), whole.P[i].tolist())
        side = np.cross(R._flat(whole.C - m.rocker, n), R._flat(whole.P - m.rocker, n)) @ n
        self.assertTrue((np.sign(side) == m.branch).all())
        # a loop that all but reaches its dead centre (the two crossings 1 mm apart there) and leaves again: asked
        # in any order, p keeps its side
        near = near_dead_centre()
        p = R.pose(near, np.random.default_rng(6).permutation(np.linspace(-60, 60, 241)))
        side = np.cross(R._flat(p.C - near.rocker, n), R._flat(p.P - near.rocker, n)) @ n
        self.assertTrue((np.sign(side) == near.branch).all())
        self.assertLess(float(np.abs(side).min()), NEAR_BOUND)

    def test_swing_counts_a_rocker_past_half_a_turn(self):
        # a drag link (ground 0.2, crank 0.6, rocker 0.7, coupler 0.55) turns its rocker with the crank, past 180
        # degrees from rest: the swing is the travel, the integral of dphi/dtheta, not the spread of wrapped angles
        Rk, c, lr, lc, n = np.array((0, 0.2, 0.0)), np.array((0, 0.0, -0.6)), 0.7, 0.55, np.array(X)
        span = np.linalg.norm(c - Rk)
        x = (lr * lr - lc * lc + span * span) / (2 * span)
        p = Rk + (c - Rk) / span * x + np.cross(n, (c - Rk) / span) * math.sqrt(lr * lr - x * x)
        m = R.Mechanism("four_bar", O, X, -300, 0, a=(0, -1.5, 1.0), rocker=Rk, p=p, c=c, d=p)
        f = R._fit(m, R.Ram(0.03), steps=121)
        at = R.pose(m, np.linspace(-300, 0, 121))
        travel = abs(math.degrees(float(((at.dphi[1:] + at.dphi[:-1]) / 2 * np.diff(np.radians(at.degrees))).sum())))
        self.assertAlmostEqual(travel, 291.40, places=1)
        self.assertLess(abs(f.swing - travel), SWING_BOUND)

    def test_assembly_refused_naming_the_angle(self):
        # the same loop with the child's pin 1 mm farther out: past 19 degrees the rocker and coupler cannot reach
        with self.assertRaises(R.RamError) as caught:
            R.pose(near_dead_centre(reach=-1e-3), np.linspace(-60, 60, 241))
        refusal = caught.exception
        self.assertEqual((refusal.kind, refusal.gate), ("four_bar", "assembly"))
        self.assertTrue(10.0 < refusal.angle < 20.0, refusal.angle)
        self.assertEqual(refusal.pin, "c")
        self.assertIn(f"assembly at {refusal.angle:g} deg (pin c)", str(refusal))
        # a range that does not hold the rest pose is reached from rest: a dead centre on the way is refused,
        # though every angle of the range itself assembles
        far = near_dead_centre(reach=-1e-3, lo=30, hi=60)
        self.assertEqual(len(R.pose(far, [30.0, 60.0]).L), 2)
        with self.assertRaises(R.RamError) as caught:
            R.fit(far, R.Ram(0.03))
        self.assertEqual(caught.exception.gate, "assembly")
        self.assertTrue(0.0 < caught.exception.angle < 30.0)


def near_dead_centre(reach=1e-6, lo=-60.0, hi=60.0):
    """A four-bar whose rocker (0.6) and coupler (0.5 + reach) lie all but in line at +20 degrees, where the child's
    pin is farthest from R (1.1): with a negative reach they cannot span it."""
    Rk, lr, lc = np.array((0.0, -0.6, 0.0)), 0.6, 0.5 + reach
    c = np.array((0.0, 0.5 * math.cos(math.radians(-20)), 0.5 * math.sin(math.radians(-20))))
    span = np.linalg.norm(c - Rk)
    x = (lr * lr - lc * lc + span * span) / (2 * span)
    across = (c - Rk) / span
    p = Rk + across * x + np.cross(np.array(X), across) * math.sqrt(lr * lr - x * x)
    return R.Mechanism("four_bar", O, X, lo, hi, a=(0, -0.9, 1.0), rocker=Rk, p=p, c=c, d=p)


@unittest.skipIf(np is None, "numpy is not installed")
class Rates(unittest.TestCase):
    H = 1e-4     # degrees

    def central(self, m, angles, what):
        up, down = R.pose(m, angles + self.H), R.pose(m, angles - self.H)
        if what == "phi":
            return (up.phi - down.phi) / math.radians(2 * self.H)
        return (up.L - down.L) / math.radians(2 * self.H)

    def test_rates_equal_central_differences(self):
        angles = np.linspace(-124.9, -0.1, 49)
        worst = 0.0
        for kind, pins in (("four_bar", DEEP), ("bell_crank", CRANK)):
            m = r3(kind, pins)
            p = R.pose(m, angles)
            worst = max(worst, float(np.abs(p.dphi - self.central(m, angles, "phi")).max()), float(np.abs(p.dL - self.central(m, angles, "L")).max()))
        self.assertLess(worst, RATE_BOUND)

    def test_direct_rate_is_the_lever_arm(self):
        m = R.Mechanism("direct", O, X, -60, 20, a=(0.1, -0.3, 1.0), b=(-0.05, -0.35, -0.8))
        angles = np.linspace(-59.9, 19.9, 33)
        p = R.pose(m, angles)
        arm = np.array([np.array(X) @ np.cross(turned(m.b, t), (turned(m.b, t) - m.a) / np.linalg.norm(turned(m.b, t) - m.a)) for t in angles])
        self.assertLess(float(np.abs(p.dL - arm).max()), LEVER_BOUND)
        self.assertLess(float(np.abs(p.dL - self.central(m, angles, "L")).max()), RATE_BOUND)

    def test_load_is_the_coupler_force(self):
        # virtual work: the ram's force F over dL is the coupler's force over the child pin's travel along the coupler
        m = r3("bell_crank", CRANK)
        angles = np.linspace(-124.9, -0.1, 25)
        p = R.pose(m, angles)
        up, down = R.pose(m, angles + self.H), R.pose(m, angles - self.H)
        k = R._flat(p.P - p.C, np.array(X))
        k = k / np.linalg.norm(k, axis=1)[:, None]
        along = ((up.C - down.C) * k).sum(axis=1) / math.radians(2 * self.H)
        self.assertLess(float(np.abs(p.load - np.abs(self.central(m, angles, "L") / along)).max()), LOAD_WORK_BOUND)

    def test_transmission_at_p_is_the_angle_between_coupler_and_rocker(self):
        m = r3("bell_crank", CRANK)
        p = R.pose(m, np.linspace(-125, 0, 49))
        n = np.array(X)
        k, link = R._flat(p.P - p.C, n), R._flat(p.P - m.rocker, n)
        cos = np.abs((k * link).sum(axis=1)) / np.linalg.norm(k, axis=1) / np.linalg.norm(link, axis=1)
        self.assertLess(float(np.abs(np.degrees(np.arccos(cos)) - p.mu_p).max()), MU_BOUND)
        self.assertAlmostEqual(R._fit(m, R.Ram(BORE), steps=49).mu_p, 21.743, places=2)


# Each bound is the geometric mean of the shipped reading and the least mutant's (lodur:ruling:deterministic-bound-margin).
# The greatest gap between a closed-form rate and its central difference (h 1e-4 deg), per radian.
# Shipped 2.44e-10; M2 (the direct arm formula on a linkage, dphi/dtheta dropped) 0.741; separation 3.0e9.
RATE_BOUND = 1.34e-5
# Loop closure, the links' lengths and the coupler's far end: shipped 2.2e-16; the rocker and coupler lengths
# swapped in the circle crossing 0.141; separation 6.4e14.
LOOP_BOUND = 5.6e-9
# The direct ram's dL/dtheta against the lever arm by hand: shipped 0 (the same arithmetic by a second route; 1e-16,
# one rounding, stands for it); the arm taken at the rest eye 0.776; separation 7.8e15.
LEVER_BOUND = 8.8e-9
# Pin load against virtual work by central differences: shipped 3.19e-10; X5 (the moment arm taken as the crank's
# length) 0.857; separation 2.7e9.
LOAD_WORK_BOUND = 1.65e-5
# The transmission angle at p against the angle by hand, degrees: shipped 2.0e-13; X14 (mu_p read from the crank's)
# 11.3; separation 5.7e13.
MU_BOUND = 1.5e-6
# How near its dead centre the fixture loop comes (|side|, a fixture guard): reach 1e-6 reads 8.12e-4; the next
# coarser fixture, reach 1e-5, 2.57e-3; separation 3.2.
NEAR_BOUND = 1.44e-3
# The drag link's swing against its travel, degrees: shipped 0.00 (to the 0.01 the test reads); X2 (no unwrap) 65.9;
# 0.01 stands for the shipped reading; separation 6.6e3.
SWING_BOUND = 0.81
# The greatest arm past the dead centre of the edge toggle case: shipped 0.0149; X12's threshold 0.1; separation 6.7.
TOGGLE_ARM = 0.0386


@unittest.skipIf(np is None, "numpy is not installed")
class DeepKnee(unittest.TestCase):
    """The R-3 knee over 0..-125 (probes P1 to P3)."""

    def test_four_bar_fits_and_reproduces_the_probe(self):
        f = R.fit(r3("four_bar", DEEP), R.Ram(BORE), steps=49)
        self.assertAlmostEqual(f.swing, 70.537, places=2)
        self.assertAlmostEqual(f.l_min, 0.7220, places=3)
        self.assertAlmostEqual(f.l_max, 1.1680, places=3)
        self.assertAlmostEqual(f.spare, 0.0533, places=3)
        self.assertAlmostEqual(f.mu_c, 16.50, places=1)
        greatest = max(abs(row[2]) for row in f.table)
        # the least and greatest knee arm and the greatest pin load, each under a bound the direct-arm mutant passes
        self.assertAlmostEqual(f.arm_min, 0.0962, places=3)
        self.assertLess(f.arm_min, ARM_LEAST)
        self.assertLess(greatest, ARM_GREATEST)
        self.assertLess(f.load_max, LOAD)

    def test_load_gate(self):
        m = r3("four_bar", DEEP)
        with self.assertRaises(R.RamError) as caught:
            R.fit(m, R.Ram(BORE, max_load=LOAD_GATE), steps=49)
        refusal = caught.exception
        self.assertEqual((refusal.kind, refusal.gate, refusal.pin), ("four_bar", "load", "c"))
        self.assertIn(f"load at {refusal.angle:g} deg (pin c)", str(refusal))
        self.assertTrue(R.fit(m, R.Ram(BORE), steps=49).ok)

    def test_the_same_seats_as_a_direct_ram_are_refused(self):
        # the ram's own seats with no linkage, a on the thigh and the eye on the shin's pin: refused
        direct = R.Mechanism("direct", O, X, -125, 0, a=yz(DEEP["a"]), b=yz(DEEP["c"]))
        with self.assertRaises(R.RamError) as caught:
            R.fit(direct, R.Ram(BORE), steps=49)
        self.assertEqual(caught.exception.gate, "arm")
        # and no direct seat of a wide grid behind the knee fits 0..-125 (P1), while the joint library's fits 0..-62
        ram = R.Ram(BORE)
        bodies = two(R3_THIGH, R3_SHIN)
        world = lambda m: (bodies.parts, {}, bodies)
        wide = {"a": grid((0, -0.40, 0.35), (0, -0.16, 1.3), (1, 5, 10)), "b": grid((0, -0.40, -0.85), (0, -0.14, -0.25), (1, 5, 8))}
        self.assertFalse(R.search("direct", {"pivot": O, "axis": X, "lo": -125, "hi": 0}, ram, wide, world=world).found)
        seats = {"a": grid((0, -0.36, 0.45), (0, -0.24, 1.05), (1, 3, 6)), "b": grid((0, -0.34, -0.85), (0, -0.2, -0.35), (1, 3, 6))}
        found = R.search("direct", {"pivot": O, "axis": X, "lo": -62, "hi": 0}, ram, seats, world=world)
        self.assertTrue(found.found and found.best.clear_min >= 0.0, found.report())

    def test_third_body(self):
        # the four-bar's ram spans the thigh and the rocker; at -125 the shin has folded into it (P3's mesh check)
        m, ram = r3("four_bar", DEEP), R.Ram(BORE)
        bodies, touch = r3_bodies(m, ram)
        with self.assertRaises(R.RamError) as caught:
            R.fit(dressed(m, bodies, touch), ram, steps=49, distance=bodies)
        refusal = caught.exception
        self.assertEqual((refusal.kind, refusal.gate), ("four_bar", "clash"))
        self.assertEqual(refusal.fit.clear_at[2], "shin")
        self.assertIn(refusal.fit.clear_at[1], ("barrel[0]", "rod[0]"))
        self.assertIn("part 'shin' (child)", str(refusal))
        self.assertLess(refusal.angle, -100.0)
        self.assertLess(refusal.fit.pairs[("barrel[0]", "shin")][0], 0.0)
        # with the shin and the coupler's parts emptied, the thigh and the rocker the ram spans leave it clear
        for part in ("shin", "coupler plates", "pin c"):
            bodies.shapes[part] = []
        self.assertGreaterEqual(float(R.clearance(dressed(m, bodies, touch), ram, np.linspace(-125, 0, 49), bodies).margin.min()), 0.0)

    def test_a_part_in_the_rams_way_on_each_link(self):
        # a lug on the rocker, then on the coupler, where the rod runs at -60: refused naming the part and its
        # body, unless the record lets the rod and the barrel touch it; letting another member touch it changes nothing
        m, ram = r3("bell_crank", CRANK), R.Ram(BORE)
        at = R.pose(m, -60.0)
        on_rod = (at.eye - 0.12 * at.u)[:, None, :]
        for body in ("rocker", "coupler"):
            bodies, touch = r3_bodies(m, ram)
            spot = R._into(m, at, body, on_rod)[0, 0]
            bodies.parts["lug"], bodies.shapes["lug"] = body, [("capsule", spot - (0.1, 0, 0), spot + (0.1, 0, 0), 0.02)]
            for allowed in ({}, {"coupler": touch["coupler"] + ["lug"]}):
                with self.assertRaises(R.RamError) as caught:
                    R.fit(dressed(m, bodies, {**touch, **allowed}), ram, steps=49, distance=bodies)
                self.assertEqual((caught.exception.gate, caught.exception.fit.clear_at[2]), ("clash", "lug"), body)
                self.assertIn(caught.exception.fit.clear_at[1], ("rod[0]", "barrel[0]"))
                self.assertIn(f"part 'lug' ({body})", str(caught.exception))
            free = {**touch, "rod": touch["rod"] + ["lug"], "barrel": touch["barrel"] + ["lug"]}
            f = R.fit(dressed(m, bodies, free), ram, steps=49, distance=bodies)
            self.assertIn(("rod[0]", "lug"), f.allowed)
            self.assertIn(("rocker arm", "lug"), f.pairs)

    def test_bell_crank_clears_every_part_it_may_not_touch(self):
        # the bell crank stands in front of the knee, its plates at the probe's stack: over 0..-125 the gate meets
        # every member with every part but those the record lets it touch, on either side, and all are clear
        ram = R.Ram(BORE)
        for side in (1.0, -1.0):
            m = r3("bell_crank", CRANK, side)
            bodies, touch = r3_bodies(m, ram)
            m = dressed(m, bodies, touch)
            f = R.fit(m, ram, steps=49, distance=bodies)
            self.assertGreaterEqual(f.clear_min, 0.0)
            self.assertAlmostEqual(f.swing, 105.732, places=2)
            self.assertAlmostEqual(f.l_min, 0.6593, places=3)
            self.assertAlmostEqual(f.l_max, 1.0376, places=3)
            members = ("barrel[0]", "rod[0]", "rocker", "coupler", "rocker arm")
            let = {(label, part) for label in members for part in touch[label.split("[")[0]]}
            self.assertEqual(set(f.allowed), let)
            self.assertEqual(len(let), 1 + 1 + 5 + 4 + 4)      # the ram its eye's pin; rocker, coupler and arm theirs
            self.assertEqual(set(f.pairs), {(label, part) for label in members for part in bodies.parts} - let)
            self.assertEqual(len(f.pairs), 5 * 8 - 15)
            self.assertEqual(sum(1 for _, part in f.pairs if part == "shin"), 5)
            self.assertEqual(sum(1 for _, part in f.pairs if bodies.parts[part] == "coupler"), 2 * 2 + 1 + 2)       # the rocker may touch the plates beside it on p
            self.assertGreaterEqual(min(v[0] for v in f.pairs.values()), 0.0)
            self.assertGreaterEqual(float(R.clearance(m, ram, np.linspace(-125, 0, 251), bodies).margin.min()), 0.0)
            # asked for the fit's own angles, clearance reads what the fit read
            same = R.clearance(m, ram, f.degrees, bodies)
            self.assertEqual((same.pairs, same.where, sorted(same.allowed)), (f.pairs, f.clear_at, sorted(f.allowed)))
            # with nothing let, the gate refuses, and only pairs the record lets: the pins a member rides
            bare = R._fit(replace(m, touch={}), ram, steps=49, distance=bodies)
            refused = {pair for pair, reading in bare.pairs.items() if reading[0] < 0.0}
            self.assertTrue(refused and refused <= let, refused - let)
            self.assertEqual(len(bare.pairs), 40)


# The R-3 four-bar's readings over 0..-125 at 49 steps, each bound the geometric mean of the shipped reading and
# M2's (the direct arm formula on a linkage).
ARM_LEAST = 0.205         # least knee arm: shipped 0.0962, M2 0.4367, separation 4.5
ARM_GREATEST = 0.485      # greatest knee arm: shipped 0.2648, M2 0.8888, separation 3.4
LOAD = 3.95               # greatest coupler pin load per unit ram force: shipped 1.609, M2 9.722, separation 6.0
LOAD_GATE = 1.34          # a max_load the shipped four-bar's 1.609 exceeds by 1.2: with the gate off (M8) it fits


@unittest.skipIf(np is None, "numpy is not installed")
class OracleRule(unittest.TestCase):
    def setUp(self):
        self.m = R.Mechanism("direct", O, X, -30, 0, a=(0, -0.3, 1.0), b=(0, -0.3, -1.0))
        self.ram = R.Ram(0.05)
        self.barrel = R._fit(self.m, self.ram).barrel

    def ball(self, at, r, cap=None):
        return two(parent=[("capsule", at, at, r)], cap=cap)

    def test_need_is_radius_gap_and_half_the_spacing(self):
        # a ball beside a sample of the barrel at rest, its surface at the need less or more a micron
        ram, spacing = self.ram, 0.05
        p = R.pose(self.m, 0.0)
        members = {label: (start, end, radius) for _, label, start, end, radius, _ in R._members(self.m, ram, self.barrel, p)}
        start, end, radius = members["barrel[0]"]
        count = int(math.ceil(float(np.linalg.norm(end - start)) / spacing)) + 1
        sample = (start + (end - start) * (3 / (count - 1)))[0]
        need = radius + ram.gap + spacing / 2
        for slip, clear in ((-1e-6, False), (1e-6, True)):
            centre = sample + np.array((0.0, -(need + slip + 0.2), 0.0))
            ball = self.ball(centre, 0.2)
            c = R.clearance(dressed(self.m, ball), ram, 0.0, ball, spacing)
            self.assertEqual(bool(c.margin[0] >= 0.0), clear, (slip, c.margin))
            self.assertAlmostEqual(float(c.margin[0]), slip, places=9)
            self.assertEqual(c.where, (0.0, "barrel[0]", "parent", "a"))      # sample 3 of the barrel: nearer the base
        self.assertAlmostEqual(ram.reach(spacing), need, places=15)

    def test_touch_is_the_only_exemption(self):
        # a clevis on the base pin and one on the eye, each a part: with nothing let they refuse the ram at its own
        # pins; let to the member that rides the pin they are skipped; let to the other member they still refuse
        ram = self.ram
        seats = two(a=("parent", [("capsule", self.m.a, self.m.a, 0.03)]), b=("child", [("capsule", self.m.b, self.m.b, 0.03)]))
        bare = R.clearance(dressed(self.m, seats), ram, 0.0, seats)
        self.assertLess(bare.pairs[("barrel[0]", "a")][0], 0.0)
        # the rod runs to the eye: its last sample is the pin's centre, the ball's depth inside it
        self.assertAlmostEqual(bare.pairs[("rod[0]", "b")][0], -0.03 - (ram.rod + ram.gap + ram.barrel_r / 2), places=12)
        self.assertEqual(bare.allowed, [])
        let = R.clearance(dressed(self.m, seats, {"barrel": ["a"], "rod": ["b"]}), ram, 0.0, seats)
        self.assertGreaterEqual(float(let.margin[0]), 0.0)
        self.assertEqual(sorted(let.allowed), [("barrel[0]", "a"), ("rod[0]", "b")])
        self.assertEqual(len(let.pairs), 2 * 4 - 2)
        crossed = R.clearance(dressed(self.m, seats, {"barrel": ["b"], "rod": ["a"]}), ram, 0.0, seats)
        self.assertLess(float(crossed.margin[0]), 0.0)

    def test_every_body_owns_a_part(self):
        ball = Bodies({"ball": ("parent", [("capsule", (0, 0, 0), (0, 0, 0), 0.1)])})
        with self.assertRaises(R.RamError) as caught:
            R.fit(dressed(self.m, ball), self.ram, distance=ball)
        self.assertEqual(caught.exception.gate, "record")
        self.assertIn("no part turns with body child", str(caught.exception))

    def test_inside_a_part_is_negative_however_deep(self):
        # a ram down the core of a thick box (Soul's buried ram): every sample is deeper inside than the oracle's
        # cap, and reads its depth, negative; the cap changes nothing inside
        m = R.Mechanism("direct", O, X, -10, 0, a=(0, 0.0, 1.1), b=(0, 0.0, -0.5))
        ram = R.Ram(BORE)
        core = [("box", (-0.13, -0.14, 0.3), (0.13, 0.14, 1.15))]
        self.assertGreater(0.13, ram.reach())
        for cap in (None, ram.reach()):
            thigh = two(core, cap=cap)
            self.assertAlmostEqual(float(thigh("parent", np.array([(0.0, 0.0, 0.7)]))[0]), -0.13, places=12)
            self.assertAlmostEqual(float(thigh("parent", np.array([(0.11, 0.0, 0.7)]))[0]), -0.02, places=12)
            c = R.clearance(dressed(m, thigh), ram, 0.0, thigh)
            self.assertAlmostEqual(c.pairs[("barrel[0]", "parent")][0], -0.13 - (ram.barrel_r + ram.gap + ram.barrel_r / 2), places=9)
        # an oracle that answers nan is refused
        with self.assertRaises(R.RamError) as caught:
            R.clearance(dressed(m, thigh), ram, 0.0, lambda part, pts: np.full(len(pts), math.nan))
        self.assertEqual(caught.exception.gate, "oracle")

    def test_a_capped_oracle_gives_the_same_verdicts(self):
        ram = R.Ram(BORE)
        asked = []
        for kind, pins in (("four_bar", DEEP), ("bell_crank", CRANK)):
            m = r3(kind, pins)
            angles = np.linspace(-125, 0, 49)
            bodies, touch = r3_bodies(m, ram)
            free = R.clearance(dressed(m, bodies, touch), ram, angles, bodies).margin
            capped = R.clearance(dressed(m, bodies, touch), ram, angles, r3_bodies(m, ram, cap=ram.reach())[0]).margin
            self.assertEqual((free >= 0.0).tolist(), (capped >= 0.0).tolist(), kind)
            self.assertTrue(np.allclose(np.minimum(free, 0.0), np.minimum(capped, 0.0), atol=1e-12))
            asked.append(bool((free < 0.0).any()))
        self.assertEqual(asked, [True, False])      # one of each verdict was compared


@unittest.skipIf(np is None, "numpy is not installed")
class SearchBestFirst(unittest.TestCase):
    HINGE = {"pivot": O, "axis": X, "lo": -60, "hi": 0}

    def test_the_best_arm_that_clashes_is_passed_over(self):
        ram = R.Ram(0.05)
        seats = {"a": [(0, -0.2, 1.0), (0, -0.3, 1.0), (0, -0.4, 1.0)], "b": [(0, -0.3, -1.0)]}
        free = R.search("direct", self.HINGE, ram, seats)
        arms = sorted((R._fit(R.Mechanism("direct", O, X, -60, 0, a=a, b=seats["b"][0]), ram).arm_min, a) for a in seats["a"])
        self.assertEqual(tuple(free.seat["a"]), arms[-1][1])
        # a ball in the way of the best seat's ram only
        best = R.Mechanism("direct", O, X, -60, 0, a=arms[-1][1], b=seats["b"][0])
        mid = R.pose(best, 0.0)
        away = math.copysign(0.14, arms[-1][1][1] - arms[-2][1][1])
        centre = mid.base[0] + 0.05 * (mid.eye[0] - mid.base[0]) + np.array((0.0, away, 0.0))
        block = two(parent=[("capsule", centre, centre, 0.07)])
        found = R.search("direct", self.HINGE, ram, seats, world=lambda m: (block.parts, {}, block))
        clear = [a for _, a in arms if R._fit(dressed(R.Mechanism("direct", O, X, -60, 0, a=a, b=seats["b"][0]), block), ram, distance=block).ok]
        self.assertTrue(clear and arms[-1][1] not in clear, clear)
        self.assertTrue(found.found)
        self.assertEqual(tuple(found.seat["a"]), clear[-1])        # the best arm of those that are clear
        self.assertGreaterEqual(found.best.clear_min, 0.0)
        self.assertEqual(found.tally, {"clash": 3 - len(clear)})
        self.assertEqual(found.fits, 3)

    def test_the_limit_is_refused_naming_the_count(self):
        seats = {"a": grid((0, -0.5, 0.4), (0, -0.2, 1.2), (1, 3, 5)), "b": grid((0, -0.5, -1.2), (0, -0.2, -0.4), (1, 3, 5))}
        with self.assertRaises(R.RamError) as caught:
            R.search("direct", self.HINGE, R.Ram(0.05), seats, limit=224)
        self.assertIn("225 candidates", str(caught.exception))

    def test_a_linkage_grid(self):
        # a small grid about the probe's four-bar holds it: the search seats a linkage over 0..-125
        ram = R.Ram(BORE)
        hinge = {"pivot": O, "axis": X, "lo": -125, "hi": 0}
        seats = {"rocker": [yz(DEEP["rocker"])], "c": [yz(DEEP["c"])], "a": [yz(DEEP["a"]), yz((-0.3, 1.0))], "link": (0.4, 0.6, 5)}
        self.assertEqual(len(R.candidates("four_bar", hinge, seats)), 2 * 5 * 24)
        found = R.search("four_bar", hinge, ram, seats, steps=49)
        self.assertTrue(found.found, found.report())
        self.assertIn("assembly", found.tally)
        crank = R.candidates("bell_crank", hinge, {**seats, "d": (0.12, 0.24, 3)})
        self.assertEqual(len(crank), 2 * 5 * 24 * 3 * 12)

    def test_a_candidates_own_links_are_its_bodies(self):
        # a bell-crank grid about the probe's, each candidate met with the parts its own pins place: its plates,
        # axle and pins. The winner has met them; a world that leaves a link without a part is refused
        ram = R.Ram(BORE)
        hinge = {"pivot": O, "axis": X, "lo": -125, "hi": 0}
        seats = {"rocker": [yz(CRANK["rocker"], X_ROCKER)], "c": [yz(CRANK["c"], X_COUPLER)], "a": [yz(CRANK["a"])], "link": (0.5, 0.5, 1), "d": (0.2, 0.26, 2)}
        pins = R.candidates("bell_crank", hinge, seats)
        self.assertEqual(len(pins), 24 * 2 * 12)
        self.assertTrue(all(seat["d"][0] == seat["a"][0] and seat["p"][0] == X_ROCKER for seat in pins))     # the ram runs across the axis
        seen = []

        def world(m):
            bodies, touch = r3_bodies(m, ram)
            seen.append(m)
            return bodies.parts, touch, bodies
        found = R.search("bell_crank", hinge, ram, seats, world=world, steps=49)
        self.assertTrue(found.found and found.best.ok, found.report())
        self.assertEqual(len(seen), found.tally.get("clash", 0) + 1)        # a world for each candidate the gate met
        self.assertTrue(np.array_equal(seen[-1].p, found.best.m.p) and np.array_equal(seen[-1].d, found.best.m.d))
        for pair in (("rod[0]", "rocker plates"), ("barrel[0]", "pin p"), ("rocker arm", "coupler plates"), ("coupler", "pin d"), ("rocker", "shin")):
            self.assertGreaterEqual(found.best.pairs[pair][0], 0.0, pair)
        bodies, touch = r3_bodies(found.best.m, ram)
        self.assertTrue(R.fit(dressed(found.best.m, bodies, touch), ram, steps=49, distance=bodies).ok)
        thigh_and_shin = two(R3_THIGH, R3_SHIN)
        with self.assertRaises(R.RamError) as caught:
            R.search("bell_crank", hinge, ram, seats, world=lambda m: (thigh_and_shin.parts, {}, thigh_and_shin), steps=49)
        self.assertIn("no part turns with body rocker", str(caught.exception))


@unittest.skipIf(np is None, "numpy is not installed")
class RecordDrives(unittest.TestCase):
    def test_round_trip_and_drive(self):
        ram = R.Ram(BORE)
        crank = r3("bell_crank", CRANK)
        bodies, touch = r3_bodies(crank, ram)
        for m in (r3("four_bar", DEEP), dressed(crank, bodies, touch), R.Mechanism("direct", O, X, -62, 0, a=(0.05, -0.3, 0.8), b=(0.05, -0.3, -0.6), offsets=(-0.1, 0.1))):
            f = R.fit(m, ram, steps=49)
            data = R.record(m, ram)
            wire = json.loads(json.dumps(data))
            self.assertEqual(wire, data)
            self.assertEqual(sorted(data), ["compliance", "hinge", "kind", "offsets", "parts", "pins", "ram", "schema", "touch", "version"])
            self.assertEqual((data["schema"], data["version"], data["compliance"]), ("brokkr.ram", 1, None))
            again, ram2 = R.from_record(wire)
            self.assertEqual(R.record(again, ram2), data)
            self.assertEqual((again.parts, again.touch), (m.parts, {k: tuple(v) for k, v in m.touch.items()}))
            angles = np.linspace(m.lo, m.hi, 49)
            self.assertEqual(R.length(again, angles).tolist(), R.length(m, angles).tolist())
            ext = R.extension(again, ram2, angles)
            self.assertEqual(ext.tolist(), (R.length(m, angles) - f.closed).tolist())
            # the extension follows the angle: home plus the overtravel at the short end, travel more at the long
            self.assertAlmostEqual(float(ext.min()), ram.over, places=12)
            self.assertAlmostEqual(float(ext.max()), ram.over + f.travel, places=12)
            self.assertGreater(abs(float(ext[0] - ext[-1])), 0.3)
            self.assertEqual(R.barrel_length(again, ram2), f.barrel)

    def test_nothing_derived_is_stored(self):
        # the barrel comes from the pins and the ram: a record whose overtravel is edited drives a rod that keeps
        # the new overtravel, and a trunnion's tail rides the record
        m = R.Mechanism("direct", O, X, -62, 0, a=(0.05, -0.3, 0.8), b=(0.05, -0.3, -0.6))
        data = R.record(m, R.Ram(BORE, tail=0.2))
        self.assertEqual(data["ram"]["tail"], 0.2)
        again, ram = R.from_record(data)
        self.assertEqual((ram.tail, ram.back), (0.2, -0.2))
        self.assertAlmostEqual(R.barrel_length(again, ram) - R.barrel_length(m, R.Ram(BORE)), 0.2 + R.Ram(BORE).e_a, places=12)
        data["ram"]["over"] = 2.0 * data["ram"]["over"]
        again, ram = R.from_record(data)
        self.assertAlmostEqual(float(R.extension(again, ram, np.linspace(-62, 0, 49)).min()), data["ram"]["over"], places=12)

    def test_a_record_this_version_cannot_read_is_refused_whole(self):
        data = R.record(R.Mechanism("direct", O, X, -62, 0, a=(0.05, -0.3, 0.8), b=(0.05, -0.3, -0.6)), R.Ram(BORE))
        settle = {"stiffness": 2.0e6, "damping": 4.0e3, "travel": 0.02}
        self.assertEqual(tuple(settle), R.COMPLIANCE)
        ram = dict(data["ram"], stiffness=2.0e6)
        short = {k: v for k, v in data.items() if k != "touch"}
        for change, said in (({"version": 2}, "version 2"), ({"version": 2, "compliance": settle}, "version 2"), ({"compliance": settle}, "compliance block"),
                             ({"schema": "brokkr.kit"}, "brokkr.kit"), ({"settle": settle}, "unknown ['settle']"), ({"ram": ram}, "unknown ['stiffness']"),
                             ({"hinge": dict(data["hinge"], rate=1.0)}, "unknown ['rate']")):
            with self.assertRaises(R.RamError) as caught:
                R.from_record({**data, **change})
            self.assertEqual(caught.exception.gate, "record", change)
            self.assertIn(said, str(caught.exception))
        with self.assertRaises(R.RamError) as caught:
            R.from_record(short)
        self.assertIn("missing ['touch']", str(caught.exception))
        self.assertEqual(R.from_record(data)[0].kind, "direct")

    def test_offsets_stand_the_ram_along_the_axis(self):
        m = R.Mechanism("direct", O, X, -60, 0, a=(0, -0.3, 1.0), b=(0, -0.3, -1.0), offsets=(-0.2, 0.2))
        ram = R.Ram(0.05)
        # a ball beside the twin at +0.2 only
        ball = two(parent=[("capsule", (0.2, -0.45, 0.5), (0.2, -0.45, 0.5), 0.06)])
        c = R.clearance(dressed(m, ball), ram, 0.0, ball)
        self.assertLess(float(c.margin[0]), 0.0)
        self.assertEqual(c.where[1], "barrel[0.2]")
        self.assertGreaterEqual(c.pairs[("barrel[-0.2]", "parent")][0], 0.0)


@unittest.skipIf(np is None, "numpy is not installed")
class Refusals(unittest.TestCase):
    def refused(self, gate, pin=None, **changes):
        base = {"kind": "four_bar", "pivot": O, "axis": X, "lo": -125, "hi": 0, **{name: yz(DEEP[name]) for name in DEEP}}
        base.update(changes)
        with self.assertRaises(R.RamError) as caught:
            R.Mechanism(**base)
        self.assertEqual((caught.exception.gate, caught.exception.pin), (gate, pin), str(caught.exception))
        self.assertIn(str(base["kind"]), str(caught.exception))
        return caught.exception

    def test_every_record_refusal(self):
        self.refused("record", kind="scissor")
        self.refused("record", "axis", axis=(1.0, 0.1, 0.0))
        self.assertEqual(self.refused("record", lo=0, hi=0).angle, 0.0)          # a range's refusal names its lo
        self.assertEqual(self.refused("record", lo=-200, hi=200).angle, -200.0)
        self.refused("record", "a", offsets=())                             # the ram stands along the axis from a
        self.assertIn("'knee' turns with 'foot'", str(self.refused("record", parts={"knee": "foot"})))
        self.assertIn("touch names 'piston'", str(self.refused("record", parts={"knee": "parent"}, touch={"piston": ["knee"]})))
        self.assertIn("rod may touch 'hip'", str(self.refused("record", parts={"knee": "parent"}, touch={"rod": ["hip"]})))
        self.refused("record", "a", a=(0, 1))
        self.refused("record", "c", c=(0, float("nan"), 1))
        self.refused("record", "b", b=(0, 0, -1))                           # a four-bar has no b
        self.refused("record", "rocker", rocker=None)
        self.refused("record", "b", kind="direct", rocker=None, p=None, c=None, d=None)     # a direct ram needs b
        self.refused("record", "d", d=(0, -0.4, 0.0))                       # a four-bar's eye is p
        self.refused("record", "d", kind="bell_crank")                      # a bell crank's is not
        self.refused("assembly", "p", p=yz((0.5 * (DEEP["rocker"][0] + DEEP["c"][0]), 0.5 * (DEEP["rocker"][1] + DEEP["c"][1]))),
                     d=yz((0.5 * (DEEP["rocker"][0] + DEEP["c"][0]), 0.5 * (DEEP["rocker"][1] + DEEP["c"][1]))))

    def test_a_bell_cranks_eye_stands_off_its_pin(self):
        near = dict(CRANK, d=(CRANK["p"][0] + 2 * BORE - 1e-6, CRANK["p"][1]))
        with self.assertRaises(R.RamError) as caught:
            R.fit(r3("bell_crank", near), R.Ram(BORE))
        self.assertEqual((caught.exception.gate, caught.exception.pin), ("pins", "d"))

    def test_arm_refused(self):
        m = R.Mechanism("direct", O, X, -30, 0, a=(0, -0.05, 1.0), b=(0, -0.05, -1.0))
        with self.assertRaises(R.RamError) as caught:
            R.fit(m, R.Ram(0.05))
        self.assertEqual((caught.exception.gate, caught.exception.pin), ("arm", "b"))
        self.assertIn(f"arm at {caught.exception.angle:g} deg (pin b)", str(caught.exception))

    def test_no_blender(self):
        source = (SURFACE / "brokkr_kitbash" / "ram.py").read_text(encoding="utf-8")
        for word in ("bpy", "mathutils", "np.gradient"):
            self.assertNotIn(word, source)


if __name__ == "__main__":
    unittest.main()
