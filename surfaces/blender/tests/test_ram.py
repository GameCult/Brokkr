"""brokkr_kitbash/ram.py under plain Python: each case is a mechanism whose answer is known by hand, by a second
method (central differences, loop closure) or from the R-3 knee probes the docs cite. Bodies are analytic signed
distance oracles: boxes, capsules and cylinders across x, each a named part of a body. They defend the gate's rule;
the R-3 knee's clearance on meshes is tests/live/ram_knee.py's, in a Blender, not these stand-ins.

Bounds follow lodur:ruling:deterministic-bound-margin: the geometric mean of the shipped reading and the least
mutant's, both written beside the constant."""
import importlib.util
import json
import math
import sys
import types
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
    """The mechanism with the bodies' parts in its record, and each member's zones (part, pin, radius, depth)."""
    return replace(m, parts=bodies.parts, touch=touch or {})


def yz(p, x=0.0):
    return (x, float(p[0]), float(p[1]))


def block(lo, hi):
    """A box as a mesh: 8 vertices and 12 triangles wound counterclockwise seen from outside."""
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    verts = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    quads = ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))
    return verts, np.array([t for a, b, c, d in quads for t in ((a, b, c), (a, c, d))])


def joined(first, second, weld):
    """Two meshes as one; with `weld`, vertices of the second that stand on one of the first take its index."""
    (v1, t1), (v2, t2) = first, second
    verts, index = [tuple(p) for p in v1], []
    for p in map(tuple, v2):
        if weld and p in verts:
            index.append(verts.index(p))
        else:
            index.append(len(verts))
            verts.append(p)
    return np.array(verts), np.concatenate([t1, np.array(index)[t2]])


def staircase():
    """A prism of three steps along y from 0 to 1: under z = 1 for x in 0..1, z = 2 for 1..2, z = 3 for 2..3."""
    profile = ((0, 0), (3, 0), (3, 3), (2, 3), (2, 2), (1, 2), (1, 1), (0, 1))                  # (x, z)
    verts = np.array([(x, y, z) for y in (0.0, 1.0) for x, z in profile], float)
    tris = []
    for k in range(8):
        n = (k + 1) % 8
        tris += [(k, n + 8, n), (k, k + 8, n + 8)]
    for a, b, c in ((0, 1, 6), (0, 6, 7), (1, 4, 5), (1, 5, 6), (1, 2, 3), (1, 3, 4)):        # the cap at y = 0, and at y = 1 turned over
        tris += [(a, b, c), (a + 8, c + 8, b + 8)]
    return verts, np.array(tris)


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
AXLE, PIN = 0.028, 0.026          # the rocker's axle and a link pin, radius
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


def r3_parts(m, ram, cap=None):
    """Bodies of an R-3 linkage: the thigh and shin, the bracket the rocker's pivot stands in (a boss on the thigh,
    x 0.13..0.35) and the horn c stands in (on the shin, 0.18..0.31), and the mechanism's own links as parts: twin
    plates of link_r, the rocker's axle through the knee's width, and the pins at p, c and (a bell crank) d."""
    def twin(p, q, x):
        return [("capsule", (s * x, p[1], p[2]), (s * x, q[1], q[2]), ram.link_r) for s in (-1.0, 1.0)]

    def across(at, r):
        return [("capsule", (-X_ROCKER, at[1], at[2]), (X_ROCKER, at[1], at[2]), r)]

    def boss(at, r, x0, x1):
        return [("cyl", (s * 0.5 * (x0 + x1), at[1], at[2]), r, 0.5 * (x1 - x0)) for s in (-1.0, 1.0)]
    crank = m.kind == "bell_crank"
    parts = {"thigh": ("parent", R3_THIGH), "shin": ("child", R3_SHIN), "bracket": ("parent", boss(m.rocker, 0.055, 0.13, 0.35)),
             "horn": ("child", boss(m.c, 0.05, 0.18, 0.31)),
             "rocker plates": ("rocker", twin(m.rocker, m.p, X_ROCKER) + (twin(m.rocker, m.d, X_ROCKER) if crank else [])),
             "rocker axle": ("rocker", across(m.rocker, AXLE)), "pin p": ("rocker", across(m.p, PIN)),
             "coupler plates": ("coupler", twin(m.p, m.c, X_COUPLER)), "pin c": ("coupler", across(m.c, PIN))}
    if crank:
        parts["pin d"] = ("rocker", across(m.d, PIN))
    return Bodies(parts, cap)


def near(ram, member, spacing=None):
    """What a member's sample keeps from a part outside a zone: its radius, the gap and half the spacing."""
    radius = {"barrel": ram.barrel_r, "rod": ram.rod}.get(member, ram.link_r)
    return radius + ram.gap + ram.spacing(spacing) / 2


def scissor(m, ram):
    """How far from p a link and the plates beside it on p part: they cross at the transmission angle, their
    centres X_ROCKER - X_COUPLER apart along the axis, and part where the bars' axes are link_r + near apart."""
    mu = math.radians(float(R.pose(m, np.linspace(m.lo, m.hi, 49)).mu_p.min()))
    return math.sqrt((ram.link_r + near(ram, "rocker")) ** 2 - (X_ROCKER - X_COUPLER) ** 2) / math.sin(mu)


def r3_bodies(m, ram, cap=None):
    """(Bodies, touch) of an R-3 linkage. A zone about a pin is the eye's radius plus what the member keeps: the
    pin's or boss's radius plus near(member). Its depth is the pin's radius where the pin runs through the member's
    eye, 0 for the boss or plate the member stands beside, link_r over a link's own plates, which are zoned about
    both of the link's pins, each a little over half its length (a zone is no wider than its member). The plates
    beside a link on p are let as far as the two part (scissor)."""
    bodies, crank = r3_parts(m, ram, cap), m.kind == "bell_crank"
    link, eye, cross = near(ram, "rocker"), "pin d" if crank else "pin p", scissor(m, ram)
    arm = float(np.linalg.norm(R._flat(m.d - m.rocker, m.axis)))

    def own(part, a, b, span):
        return [(part, a, 0.51 * span, ram.link_r), (part, b, 0.51 * span, ram.link_r)]
    touch = {"barrel": [(eye, "d", PIN + near(ram, "barrel"), 0.0)], "rod": [(eye, "d", PIN + near(ram, "rod"), PIN)],
             "rocker": [("bracket", "rocker", 0.055 + link, 0.0), ("rocker axle", "rocker", AXLE + link, AXLE), ("pin p", "p", PIN + link, PIN),
                        *own("rocker plates", "rocker", "p", m.lr), ("coupler plates", "p", cross, 0.0)],
             "coupler": [("horn", "c", 0.05 + link, 0.0), ("pin c", "c", PIN + link, PIN), ("pin p", "p", PIN + link, PIN),
                         *own("coupler plates", "p", "c", m.lc), ("rocker plates", "p", cross, 0.0)]}
    if crank:
        touch["rocker arm"] = [("bracket", "rocker", 0.055 + link, 0.0), ("rocker axle", "rocker", AXLE + link, AXLE), ("pin d", "d", PIN + link, PIN),
                               *own("rocker plates", "rocker", "d", arm)]
    return bodies, touch


def let(touch):
    """(member, part) of every zone."""
    return {(member, zone[0]) for member, zones in touch.items() for zone in zones}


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

    def test_the_barrel_runs_from_its_back_end(self):
        # a ball beside the barrel's last 0.03, 0.005 inside what the barrel keeps: refused naming the barrel, and
        # clear of the rod by 0.0265. S1 (the barrel's front taken from the base pin, e_a = 0.085 short) reads the
        # barrel +0.007 clear and fits
        m, ram, spacing = self.direct(-60, 0), R.Ram(0.05), 0.005
        p = R.pose(m, 0.0)
        side = np.cross(p.u[0], X)
        front = p.base[0] + p.u[0] * (ram.back + R.barrel_length(m, ram))
        centre = front - 0.03 * p.u[0] + side * (near(ram, "barrel", spacing) + 0.01 - 0.005)
        ball = two(parent=[("capsule", centre, centre, 0.01)])
        c = R.clearance(dressed(m, ball), ram, 0.0, ball, spacing)
        self.assertAlmostEqual(c.pairs[("barrel[0]", "parent")][0], -0.005, places=6)     # the nearest sample stands up to 0.0025 along
        self.assertEqual(c.where[:3], (0.0, "barrel[0]", "parent"))
        self.assertGreater(c.pairs[("rod[0]", "parent")][0], 0.02)
        # and the rod from there: a ball beside the rod just past the front keeps the rod's need, not the barrel's
        centre = front + 0.03 * p.u[0] + side * (near(ram, "rod", spacing) + 0.01 + 0.005)
        ball = two(parent=[("capsule", centre, centre, 0.01)])
        c = R.clearance(dressed(m, ball), ram, 0.0, ball, spacing)
        self.assertAlmostEqual(c.pairs[("rod[0]", "parent")][0], 0.005, places=6)

    def test_reach_is_the_widest_members(self):
        fat = R.Ram(0.05, link_r=0.1)       # S9: a link wider than the barrel
        self.assertAlmostEqual(fat.reach(0.02), 0.1 + fat.gap + 0.01, places=15)
        self.assertAlmostEqual(R.Ram(0.05).reach(), 0.0625 + 0.0075 + 0.03125, places=15)

    def test_search_tally_and_nearest_miss(self):
        ram, hinge = R.Ram(0.05), {"pivot": O, "axis": X, "lo": -70, "hi": 0}
        seats = {"a": grid((0, -0.5, 0.4), (0, -0.2, 1.2), (1, 3, 5)), "b": grid((0, -0.5, -1.2), (0, -0.2, -0.4), (1, 3, 5))}
        pin = two(parent=[("capsule", (-0.5, 0, 0), (0.5, 0, 0), 0.18)])
        s = R.search("direct", hinge, ram, seats, world=lambda m: (pin.parts, {}, pin))
        self.assertTrue(s.found and s.best.ok and s.fits < s.tried == 225 and s.tally, s.report())
        for a in seats["a"]:        # no fitting pair has a larger least arm
            for b in seats["b"]:
                f = R._fit(dressed(R.Mechanism("direct", O, X, -70, 0, a=a, b=b), pin), ram, distance=pin)
                self.assertTrue(not f.ok or f.arm_min <= s.best.arm_min)       # the same arithmetic on the same pins: no tolerance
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
            self.assertTrue((inside >= lo).all() and (inside <= hi).all(), body)      # each end of the line is its ring's centre, to the bit
        # seen from the child the eye stands still
        self.assertLess(float(np.abs(R._into(f.m, p, "child", p.eye[:, None, :]) - np.array(self.B)).max()), EYE_STILL)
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


# Frames, each bound the geometric mean of the shipped reading and its mutant's (scratch readings.py, h3).
EYE_STILL = 2.0e-8      # the eye seen from the child: shipped 2.2e-16, S4 (the child's frame turned the other way) 1.76, separation 9e7
REST_BOUND = 9.6e-9     # the rest pose against the record: shipped 1.1e-16, the loop closed on the other branch 0.835, separation 9e7
OWN_FRAME = 1.6e-8      # a member seen from its own body: shipped 3.3e-16, S3 (the coupler's frame turned by the rocker's angle) 0.742, S4 0.728, separation 5e7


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
            self.assertLess(float(np.abs(p.P[-1] - m.p).max()), REST_BOUND)
            self.assertLess(float(np.abs(p.eye[-1] - m.d).max()), REST_BOUND)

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


# The clearance gate's zones on the R-3 bell crank. A reading a hand value states is bounded by its deviation from it;
# a shipped deviation of 0 counts as half an ulp of the value (lodur:ruling:deterministic-bound-zero-reading).
ZONED = 2.2e-10         # a rocker sample against its own plates: shipped 0 (half an ulp of link_r, 1.7e-18), W1..W3 (a zone's edge strict, the first zone only, the last zone overriding) 0.0294 and 0.0914 off, separation 1.3e8 each side
BESIDE = 1.2e-10        # a wall 0.02 beside the coupler, read at the nearest sample: shipped 0 (half an ulp of 0.0242, 1.7e-18), B1 (the proof by the nearer end's reading less the span, which halves and reads beside the wall) 0.00423 off, separation 4.9e7 each side
FLOOR_UNDER = 0.319     # how near the axis a wall held outside reads as touched, in spacing / 64: shipped under 0.451, FINE 128 under 0.2255, separation 1.41 each side
FLOOR_OVER = 0.638      # shipped under 0.451, FINE 32 under 0.902, separation 1.41 each side
WHOLE = 3.8e-4          # a winding number against the count or share a hand value states: shipped 6.3e-6 at most (the plates; the angles are single precision), W1 (the denominator's a.b term without the third length) 0.0224 off on the open cube's axis, separation 60 each side
SPAN_RAM = 0.848        # the ram's span with its base 0.1 from the rocker's pivot: shipped 0.5390 (about that pivot), the span about the knee's pivot 1.3347, separation 1.57 each side


SMALL = (0.009, 0.015)  # the sides of a turned-over bar welded along a unit cube's edge whose regions hold 6.75e-5 and 1.93e-4 of the extent cubed: THIN, 1.1e-4, is 1.63 and 1.75 from them
MECH_SAMPLE = (17, 4, 3, 89, 12)    # the mech sample's rows: inside out, crossing, open, pass; and the mirrored among them
KIT_VARIANTS = 316      # kit parts built over the corners of their params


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
        # a lug on the rocker, then on the coupler, on the rod's axis 0.12 from the eye at -60: refused naming the part
        # and its body. A zone about the eye lets the rod and the barrel by the rocker's only if it reaches the lug and
        # is as deep as the lug; a zone of another member's changes nothing. The coupler's lug is let by no zone of
        # the ram's: the eye's pin does not join the coupler
        m, ram = r3("bell_crank", CRANK), R.Ram(BORE)
        at = R.pose(m, -60.0)
        on_rod = (at.eye - 0.12 * at.u)[:, None, :]
        for body in ("rocker", "coupler"):
            bodies, touch = r3_bodies(m, ram)
            spot = R._into(m, at, body, on_rod)[0, 0]
            bodies.parts["lug"], bodies.shapes["lug"] = body, [("capsule", spot - (0.1, 0, 0), spot + (0.1, 0, 0), 0.02)]

            def zones(radius, depth, members=("rod", "barrel")):
                return {**touch, **{member: touch[member] + [("lug", "d" if member != "coupler" else "p", radius, depth)] for member in members}}
            if body == "coupler":       # d joins the rocker alone: no zone of the ram's names a part of the coupler
                with self.assertRaises(R.RamError) as caught:
                    dressed(m, bodies, zones(0.4, 0.02))
                self.assertEqual((caught.exception.gate, caught.exception.pin), ("record", "barrel lug pin"))
                self.assertIn("a body the pin joins (rocker); 'lug' turns with coupler", str(caught.exception))
            for label, given in (("nothing let", touch), ("the coupler's zone", zones(0.4, 0.02, ("coupler",))),
                                 *((("a zone short of the lug", zones(0.1, 0.02)), ("a zone too shallow", zones(0.4, 0.01))) if body == "rocker" else ())):
                with self.assertRaises(R.RamError) as caught:
                    R.fit(dressed(m, bodies, given), ram, steps=49, distance=bodies)
                self.assertEqual((caught.exception.gate, caught.exception.fit.clear_at[2]), ("clash", "lug"), (body, label))
                self.assertIn(caught.exception.fit.clear_at[1], ("rod[0]", "barrel[0]"))
                self.assertIn(f"part 'lug' ({body})", str(caught.exception))
            if body == "coupler":
                continue
            f = R.fit(dressed(m, bodies, zones(0.4, 0.02)), ram, steps=49, distance=bodies)
            self.assertIn(("rod[0]", "lug"), f.allowed)
            self.assertNotIn(("rocker arm", "lug"), f.allowed)
            self.assertIn(("rocker arm", "lug"), f.pairs)

    def test_bell_crank_clears_every_part_but_near_its_pins(self):
        # the bell crank stands in front of the knee, its plates at the probe's stack: over 0..-125 the gate meets
        # every member with every part, on either side, and all are clear: beside its pins by the record's zones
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
            members = {"barrel[0]": "barrel", "rod[0]": "rod", "rocker": "rocker", "coupler": "coupler", "rocker arm": "rocker arm"}
            zoned = {(label, part) for label, member in members.items() for part in bodies.parts if (member, part) in let(touch)}
            self.assertEqual(set(f.allowed), zoned)
            self.assertEqual(len(zoned), 1 + 1 + 5 + 5 + 4)      # the ram its eye's pin; rocker, coupler and arm theirs
            self.assertEqual(set(f.pairs), {(label, part) for label in members for part in bodies.parts})
            self.assertEqual(len(f.pairs), 5 * 10)
            self.assertGreaterEqual(min(v[0] for v in f.pairs.values()), 0.0)
            self.assertGreaterEqual(float(R.clearance(m, ram, np.linspace(-125, 0, 251), bodies).margin.min()), 0.0)
            # asked for the fit's own angles, clearance reads what the fit read
            same = R.clearance(m, ram, f.degrees, bodies)
            self.assertEqual((same.pairs, same.where, sorted(same.allowed)), (f.pairs, f.clear_at, sorted(f.allowed)))
            # with nothing let, the gate refuses, and only pairs the record zones: the pins a member rides
            bare = R._fit(replace(m, touch={}), ram, steps=49, distance=bodies)
            refused = {pair for pair, reading in bare.pairs.items() if reading[0] < 0.0}
            self.assertEqual(refused, zoned)
            self.assertEqual((len(bare.pairs), bare.allowed), (50, []))

    def test_a_zone_ends_at_its_radius(self):
        # each zone cut to half its radius: the pair is met beyond it like any other, and refused there. Soul's
        # let_hide: the whole pair was skipped, whatever lay along the member
        m, ram = r3("bell_crank", CRANK), R.Ram(BORE)
        bodies, touch = r3_bodies(m, ram)
        for member, zones in touch.items():
            for k, (part, pin, radius, depth) in enumerate(zones):
                short = {**touch, member: zones[:k] + [(part, pin, 0.5 * radius, depth)] + zones[k + 1:]}
                f = R._fit(dressed(m, bodies, short), ram, steps=49, distance=bodies)
                label = member + "[0]" if member in ("barrel", "rod") else member
                self.assertEqual([pair for pair, reading in f.pairs.items() if reading[0] < 0.0], [(label, part)], (member, part))
        # a rail on the thigh the rocker runs into 0.25 from its pivot, at rest: a zone on the pivot that takes in the
        # thigh's boss does not take in the rail, however deep it is stated
        spot = m.rocker + 0.25 * R._flat(m.p - m.rocker, np.array(X)) / m.lr
        bodies.parts["rail"], bodies.shapes["rail"] = "parent", [("capsule", spot - (0.05, 0, 0), spot + (0.05, 0, 0), 0.02)]
        for radius, clear in ((0.117, False), (0.26, False), (0.34, True)):       # the rail's 0.02 and what the rocker keeps past 0.25
            f = R._fit(dressed(m, bodies, {**touch, "rocker": touch["rocker"] + [("rail", "rocker", radius, ram.link_r)]}), ram, steps=49, distance=bodies)
            self.assertEqual(f.pairs[("rocker", "rail")][0] >= 0.0, clear, radius)

    def test_a_zone_is_no_wider_or_deeper_than_its_member(self):
        # Soul's absurd zones (radius 1e9, depth 1e9: every member read +1e9 clear inside a block). A radius or a
        # depth past the member's length is refused by the record's pins alone; a depth past the member's eye on
        # that pin by the gate and by from_record, which hold the ram
        m, ram = r3("bell_crank", CRANK), R.Ram(BORE)
        bodies, _ = r3_bodies(m, ram)
        self.assertEqual((R._span(m, "rocker"), R._span(m, "coupler")), (m.lr, m.lc))
        self.assertAlmostEqual(R._span(m, "rocker arm"), 0.24, places=9)
        self.assertGreaterEqual(R._span(m, "rod"), float(R.pose(m, np.linspace(-125.0, 0.0, 126)).L.max()))
        self.assertEqual([ram.eye(*of) for of in (("barrel", "a"), ("rod", "a"), ("rod", "d"), ("coupler", "c"))], [ram.e_a, ram.e_a, ram.e_b, ram.link_r])
        # a linkage's ram spans from the rocker's pivot, which its eye turns about, not the knee's: a base seated 0.1
        # from the rocker's pivot makes a ram of 0.539 at the most, and a zone between that and the 1.335 the knee's
        # pivot would give is refused
        seated = replace(m, a=m.rocker + (0.0, 0.0, 0.1), parts=bodies.parts)
        self.assertAlmostEqual(R._span(seated, "rod"), 0.1 + math.hypot(X_ROCKER, 0.24), places=12)
        for member in ("barrel", "rod"):
            replace(seated, touch={member: [("thigh", "a", 0.53, 0.0)]})
            with self.assertRaises(R.RamError) as caught:
                replace(seated, touch={member: [("thigh", "a", SPAN_RAM, 0.0)]})
            self.assertEqual((caught.exception.gate, caught.exception.pin), ("record", f"{member} thigh radius"))
        for member, pin, part in (("barrel", "a", "thigh"), ("rod", "d", "pin d"), ("rocker", "p", "coupler plates"), ("coupler", "c", "horn"), ("rocker arm", "rocker", "bracket")):
            span, eye = R._span(m, member), ram.eye(member, pin)

            def zoned(radius, depth):
                return dressed(m, bodies, {member: [(part, pin, radius, depth)]})
            zoned(span, 0.0)
            for radius, depth, field in ((1.2 * span, 0.0, "radius"), (1e308, 0.0, "radius"), (1e9, 1e9, "radius"), (0.1, 1.2 * span, "depth"), (0.1, 1e308, "depth")):
                with self.assertRaises(R.RamError) as caught:
                    zoned(radius, depth)
                self.assertEqual((caught.exception.gate, caught.exception.pin), ("record", f"{member} {part} {field}"))
                self.assertIn(f"{member} is at most {span:.4f} from pin to pin", str(caught.exception))
            R.clearance(zoned(0.1, eye), ram, [-60.0], bodies)
            wrote = R.record(zoned(0.1, eye), ram)
            R.from_record(wrote)
            wrote["touch"][member][0]["depth"] = 1.2 * eye
            for read in (lambda: R.clearance(zoned(0.1, 1.2 * eye), ram, [-60.0], bodies), lambda: R.fit(zoned(0.1, 1.2 * eye), ram, steps=49, distance=bodies),
                         lambda: R.from_record(wrote)):
                with self.assertRaises(R.RamError) as caught:
                    read()
                self.assertEqual((caught.exception.gate, caught.exception.pin), ("record", f"{member} {part} depth"))
                self.assertIn(f"{member}'s on {pin} is {eye:.4f}", str(caught.exception))

    def test_a_zone_names_a_part_of_a_body_its_pin_joins(self):
        # Soul's whole-member zones: two of 0.51 of its length about p and c covered the coupler and let its axis
        # 0.0294 into a capsule of the thigh. No bound on a radius stops that; the record says which bodies a pin
        # joins, and a part of any other is zoned about it by no member, whatever the radius and depth
        joins = {"a": ("parent",), "b": ("child",), "rocker": ("parent", "rocker"), "p": ("rocker", "coupler"), "c": ("coupler", "child"), "d": ("rocker",)}
        for m in (R.Mechanism("direct", O, X, -62, 0, a=(0.05, -0.3, 0.8), b=(0.05, -0.3, -0.6)), r3("four_bar", DEEP), r3("bell_crank", CRANK)):
            parts = {"of " + body: body for body in R.BODIES[m.kind]}
            for member in R.MEMBERS[m.kind]:
                for pin in R.RIDES[m.kind][member]:
                    for part, body in parts.items():
                        zone = {member: [(part, pin, 0.01, 0.0)]}
                        if body in joins[pin]:
                            self.assertEqual(replace(m, parts=parts, touch=zone).touch[member], ((part, pin, 0.01, 0.0),))
                            continue
                        with self.assertRaises(R.RamError) as caught:
                            replace(m, parts=parts, touch=zone)
                        self.assertEqual((caught.exception.gate, caught.exception.pin), ("record", f"{member} {part} pin"), (m.kind, member, pin, body))
                        self.assertIn(f"{member} may touch about {pin} a part of a body the pin joins ({', '.join(joins[pin])}); "
                                      f"'{part}' turns with {body}", str(caught.exception))
        # Soul's capsule of the parent under the coupler, zoned as the probe zoned it: refused by the record, by
        # from_record and as a world's answer; the shipped zones, each a part of a body its pin joins, are read
        m, ram = r3("bell_crank", CRANK), R.Ram(BORE)
        bodies, touch = r3_bodies(m, ram)
        wire = json.loads(json.dumps(R.record(dressed(m, bodies, touch), ram)))
        self.assertEqual(R.from_record(wire)[0].touch, dressed(m, bodies, touch).touch)
        bodies.parts["under"], bodies.shapes["under"] = "parent", [("capsule", (X_COUPLER, 0.5, 0.2), (X_COUPLER, 0.6, 0.3), 0.08)]
        halves = [("under", "p", 0.51 * m.lc, ram.link_r), ("under", "c", 0.51 * m.lc, ram.link_r)]
        wire["parts"]["under"] = "parent"
        for k, zone in enumerate(halves):
            given = {**touch, "coupler": touch["coupler"] + halves[k:]}
            wrote = {**wire, "touch": {**wire["touch"], "coupler": wire["touch"]["coupler"] + [dict(zip(R.ZONE, zone))]}}
            hinge, seat = {"pivot": O, "axis": X, "lo": -125, "hi": 0}, {name: [getattr(m, name)] for name in ("a", "rocker", "c")}
            for read in (lambda: dressed(m, bodies, given), lambda: R.from_record(wrote),
                         lambda: R.search("bell_crank", hinge, ram, {**seat, "link": (m.lr, m.lr, 1), "d": (0.24, 0.24, 1)}, world=lambda made: (bodies.parts, given, bodies))):
                with self.assertRaises(R.RamError) as caught:
                    read()
                self.assertEqual((caught.exception.gate, caught.exception.pin), ("record", "coupler under pin"))
                self.assertIn(f"about {zone[1]} a part of a body the pin joins", str(caught.exception))
        # the body is refused before the zone is measured: a zone both foreign and wider than its member names the pin
        with self.assertRaises(R.RamError) as caught:
            dressed(m, bodies, {"coupler": [("under", "p", 1e9, 0.0)]})
        self.assertEqual(caught.exception.pin, "coupler under pin")

    def test_a_wall_the_axis_crosses_in_a_zone_is_read_whatever_its_thickness(self):
        # Soul's tunnel: a wall of the rocker across the coupler, midway between two of its samples, inside a zone
        # about p of depth 0. Every sample stands outside it; the segment between them is what crosses. The wall is
        # the rocker's, which p joins, and stands in the rocker's frame, where the coupler's samples at -60 are `samples`
        m, ram = r3("bell_crank", CRANK), R.Ram(BORE)
        at = R.pose(m, -60.0)
        start = at.P[0] - np.array(X) * ((at.P[0] - at.C[0]) @ np.array(X))
        count = int(math.ceil(m.lc / ram.spacing())) + 1

        def seen(n, body="rocker"):
            return R._into(m, at, body, (start + (at.C[0] - start) * np.linspace(0.0, 1.0, n)[:, None])[None])[0]
        samples = seen(count)
        spot = 0.5 * (samples[2] + samples[3])
        along = (samples[-1] - samples[0]) / m.lc
        k = 1 if abs(along[1]) > abs(along[2]) else 2

        def reading(half, shift=0.0):
            lo, hi = spot - 0.08, spot + 0.08
            lo[k], hi[k] = spot[k] - half, spot[k] + half
            lo[0], hi[0] = X_COUPLER - 0.05 + shift, X_COUPLER + 0.05 + shift
            bodies = r3_parts(m, ram)
            bodies.parts["wall"], bodies.shapes["wall"] = "rocker", [("box", lo, hi)]
            reading.sampled = float(bodies("wall", samples).min())
            self.assertGreater(reading.sampled, 0.0)
            return R.clearance(dressed(m, bodies, {"coupler": [("wall", "p", 0.28, 0.0)]}), ram, [-60.0], bodies).pairs[("coupler", "wall")][0]
        for half in (0.01, 0.003, 1e-4, 1e-7, 1e-10):
            self.assertLess(reading(half), 0.0, half)
        # the same walls beside the axis, 0.02 off along the hinge axis: held outside, and let. The samples either
        # side prove the segment, so the reading is the nearer sample's (0.0242: 0.02 across, 0.0137 along), not the
        # 0.02 a point between them would read
        for half in (0.01, 1e-7):
            self.assertLess(abs(reading(half, 0.07) - reading.sampled), BESIDE, half)
            self.assertGreater(reading.sampled, 0.024)
        # nearer the axis than the floor of the halving, a part the axis is held outside reads as touched. The floor is
        # the spacing over 64, written here as the number: the doc's, and what the gate's cost was measured at
        self.assertEqual(R.FINE, 64)
        self.assertLess(reading(0.01, 0.05 + FLOOR_UNDER * ram.spacing() / 64), 0.0)
        self.assertGreaterEqual(reading(0.01, 0.05 + FLOOR_OVER * ram.spacing() / 64), 0.0)
        # a segment with one end in the zone is proved as well. Sampled 0.3 apart, the sample beyond the zone keeps its
        # 0.186 from a bead on the axis 0.008 past the last sample in the zone; the bead is read all the same
        wide = seen(3)
        bodies, spot = r3_parts(m, ram), wide[1] + 0.012 * along
        bodies.parts["bead"], bodies.shapes["bead"] = "rocker", [("capsule", spot, spot, 0.004)]
        self.assertGreater(float(bodies("bead", wide[:2]).min()), 0.0)
        self.assertGreaterEqual(float(bodies("bead", wide[2:])[0]), near(ram, "coupler", 0.3))
        got = R.clearance(dressed(m, bodies, {"coupler": [("bead", "p", 0.25, 0.0)]}), ram, [-60.0], bodies, spacing=0.3)
        self.assertLess(got.pairs[("coupler", "bead")][0], 0.0)
        # and so is the segment whose far end alone is in the zone: a bead of the shin 0.008 short of the first sample
        # in a zone about c, the sample before it out of the zone and keeping its 0.186
        wide = seen(3, "child")
        bodies, spot = r3_parts(m, ram), wide[1] - 0.012 * (wide[2] - wide[0]) / m.lc
        bodies.parts["bead"], bodies.shapes["bead"] = "child", [("capsule", spot, spot, 0.004)]
        self.assertGreater(float(bodies("bead", wide[1:]).min()), 0.0)
        self.assertGreaterEqual(float(bodies("bead", wide[:1])[0]), near(ram, "coupler", 0.3))
        got = R.clearance(dressed(m, bodies, {"coupler": [("bead", "c", 0.25, 0.0)]}), ram, [-60.0], bodies, spacing=0.3)
        self.assertLess(got.pairs[("coupler", "bead")][0], 0.0)

    def test_two_zones_of_one_pair_and_a_sample_at_a_zones_radius(self):
        # Soul's W1..W3. A pair zoned twice: a sample both reach is let the deeper, in either order, and each zone
        # still ends at its own radius. A sample exactly at a zone's radius is in it
        m, ram = r3("bell_crank", CRANK), R.Ram(BORE)
        bodies, touch = r3_bodies(m, ram)
        rest = [zone for zone in touch["rocker"] if zone[0] != "rocker plates"]

        def reading(*zones, degrees=np.linspace(-125.0, 0.0, 49)):
            return R.clearance(dressed(m, bodies, {**touch, "rocker": rest + list(zones)}), ram, degrees, bodies).pairs[("rocker", "rocker plates")][0]
        deep, beside, far = ("rocker plates", "rocker", 0.6 * m.lr, ram.link_r), ("rocker plates", "rocker", 0.6 * m.lr, 0.0), ("rocker plates", "p", 0.51 * m.lr, ram.link_r)
        self.assertAlmostEqual(reading(deep, beside, far), 0.0, places=12)
        self.assertAlmostEqual(reading(beside, deep, far), 0.0, places=12)
        self.assertAlmostEqual(reading(far, beside, deep), 0.0, places=12)
        # short of that the sample reads what it is: link_r inside its own plate where the zone holds it outside, and
        # where no zone reaches it link_r inside and all it keeps short
        own = ram.link_r + near(ram, "rocker")
        for short, reads in (((beside, beside, far), -ram.link_r), ((deep, beside), -own), ((far, deep[:2] + (0.3 * m.lr, ram.link_r)), -own)):
            self.assertLess(abs(reading(*short) - reads), ZONED, short)
        at = R.pose(m, [-60.0])
        end = at.P - np.array(X) * ((at.P - m.rocker) @ np.array(X))[:, None]
        count = int(math.ceil(m.lr / ram.spacing())) + 1
        pts = m.rocker + (end - m.rocker)[:, None, :] * np.linspace(0.0, 1.0, count)[None, :, None]
        across = np.linalg.norm(R._flat(pts - m.rocker, np.array(X)), axis=2)[0]
        edge, beyond = float(across[3]), m.lr - 0.5 * float(across[3] + across[4])
        self.assertAlmostEqual(reading(("rocker plates", "rocker", edge, ram.link_r), ("rocker plates", "p", beyond, ram.link_r), degrees=[-60.0]), 0.0, places=12)
        self.assertLess(abs(reading(("rocker plates", "rocker", float(np.nextafter(edge, 0.0)), ram.link_r), ("rocker plates", "p", beyond, ram.link_r), degrees=[-60.0]) + own), ZONED)

    def test_a_pin_stood_inside_what_it_stands_beside_is_refused(self):
        # Soul's moved-x probes: the rocker's x moved from its plate's place (0.3675) into the bracket's 0.13..0.35,
        # the coupler's (0.3275) into the horn's 0.18..0.31. The zones are the shipped ones and take in the whole of
        # each boss; the member's axis is inside the boss by its radius (0.055, 0.05), and a zone of depth 0 keeps it out
        ram = R.Ram(BORE)
        bodies, touch = r3_bodies(r3("bell_crank", CRANK), ram)
        for moved, member, part, depth, pin in (("rocker", "rocker", "bracket", 0.055, "rocker"), ("c", "coupler", "horn", 0.05, "c")):
            pins = {name: yz(CRANK[name], {"rocker": X_ROCKER, "c": X_COUPLER}.get(name, 0.0)) for name in CRANK}
            pins[moved] = yz(CRANK[moved], 0.25)
            m = R.Mechanism("bell_crank", O, X, -125.0, 0.0, **pins, parts=bodies.parts, touch=touch)
            with self.assertRaises(R.RamError) as caught:
                R.fit(m, ram, steps=49, distance=bodies)
            refusal = caught.exception
            self.assertEqual((refusal.gate, refusal.pin), ("clash", pin))
            self.assertEqual(refusal.fit.clear_at[1:3], (member, part))
            self.assertAlmostEqual(refusal.fit.pairs[(member, part)][0], -depth, places=9)
            # stated as deep as the boss, the zone is refused: a bar's eye is link_r, and no zone lets its axis deeper
            deep = {**touch, member: [(part, pin, zone[2], depth) if zone[0] == part else zone for zone in touch[member]]}
            with self.assertRaises(R.RamError) as caught:
                R._fit(replace(m, touch=deep), ram, steps=49, distance=bodies)
            self.assertEqual((caught.exception.gate, caught.exception.pin), ("record", f"{member} {part} depth"))

    def test_a_member_stands_still_in_its_own_bodys_frame(self):
        # what the oracle is asked: the coupler's samples in the coupler's frame, the rocker's and the arm's in the
        # rocker's, the coupler's end at c in the child's and the rod's eye in the rocker's are the rest pose's at
        # every angle
        ram = R.Ram(BORE)
        for kind, pins in (("four_bar", DEEP), ("bell_crank", CRANK)):
            m = r3(kind, pins)
            bodies, asked = r3_parts(m, ram), []

            def spy(part, pts):
                asked.append((part, np.array(pts)))
                return bodies(part, pts)
            angles = np.linspace(-125, 0, 26)
            R.clearance(dressed(m, bodies), ram, angles, spy)
            labels = [label for _, label, *_ in R._members(m, ram, R.barrel_length(m, ram), R.pose(m, angles))]
            seen = {(labels[k // len(bodies.parts)], part): pts.reshape(len(angles), -1, 3) for k, (part, pts) in enumerate(asked)}
            still = [seen[("coupler", "coupler plates")], seen[("rocker", "rocker plates")], seen[("coupler", "shin")][:, -1:], seen[("rod[0]", "pin p")][:, -1:]]
            if kind == "bell_crank":
                still.append(seen[("rocker arm", "pin d")])
            for pts in still:
                self.assertLess(float(np.abs(pts - pts[-1]).max()), OWN_FRAME, kind)
            self.assertLess(float(np.abs(seen[("coupler", "coupler plates")][-1, 0] - (X_COUPLER, m.p[1], m.p[2])).max()), OWN_FRAME)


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

    def test_a_zone_is_the_only_allowance(self):
        # a clevis on the base pin and one on the eye, each a part (a ball of 0.03): with nothing let they refuse the
        # ram at its own pins. A zone about the pin lets the member by: of the ball's radius plus what the member
        # keeps, and for the rod, whose last sample is the pin's centre, as deep as the ball
        ram, m = self.ram, self.m
        seats = two(a=("parent", [("capsule", m.a, m.a, 0.03)]), b=("child", [("capsule", m.b, m.b, 0.03)]))
        bare = R.clearance(dressed(m, seats), ram, 0.0, seats)
        self.assertAlmostEqual(bare.pairs[("barrel[0]", "a")][0], ram.e_a - 0.03 - near(ram, "barrel"), places=12)     # the barrel starts e_a from a
        self.assertAlmostEqual(bare.pairs[("rod[0]", "b")][0], -0.03 - near(ram, "rod"), places=12)
        self.assertEqual(bare.where, (0.0, "rod[0]", "b", "b"))        # the least, and the pin at the rod's far end
        self.assertEqual(bare.allowed, [])
        zones = {"barrel": [("a", "a", 0.03 + near(ram, "barrel"), 0.0)], "rod": [("b", "b", 0.03 + near(ram, "rod"), 0.03)]}
        let_ = R.clearance(dressed(m, seats, zones), ram, 0.0, seats)
        self.assertGreaterEqual(float(let_.margin[0]), 0.0)
        self.assertEqual(sorted(let_.allowed), [("barrel[0]", "a"), ("rod[0]", "b")])
        self.assertEqual(len(let_.pairs), 2 * 4)
        self.assertAlmostEqual(let_.pairs[("rod[0]", "b")][0], 0.0, places=12)      # at the pin's centre: the ball's depth, and the zone's
        # a micron shallower and the rod is a micron inside; a zone that stops short of what the member keeps is refused
        # beyond it; the other member's zone, or a zone about the member's other pin, lets nothing
        shallow = R.clearance(dressed(m, seats, {**zones, "rod": [("b", "b", 0.03 + near(ram, "rod"), 0.03 - 1e-6)]}), ram, 0.0, seats)
        self.assertAlmostEqual(shallow.pairs[("rod[0]", "b")][0], -1e-6, places=12)
        self.assertEqual(shallow.where, (0.0, "rod[0]", "b", "b"))
        short = R.clearance(dressed(m, seats, {**zones, "rod": [("b", "b", 0.02, 0.03)]}), ram, 0.0, seats, spacing=0.01)
        rod = float(np.linalg.norm(m.b - m.a)) - ram.back - self.barrel
        step = rod / math.ceil(rod / 0.01)
        first = step * (math.floor(0.02 / step) + 1)        # the first sample past the zone, from the eye
        self.assertAlmostEqual(short.pairs[("rod[0]", "b")][0], first - 0.03 - near(ram, "rod", 0.01), places=12)
        self.assertLess(first, 0.03)
        # a zone names its part whole: a lug at the eye named for the pin's part is no part of the zone (S20)
        lugged = two(a=seats.shapes["a"] and ("parent", seats.shapes["a"]), b=("child", seats.shapes["b"]), **{"b.lug": ("child", seats.shapes["b"])})
        got = R.clearance(dressed(m, lugged, zones), ram, 0.0, lugged)
        self.assertEqual({pair: round(reading[0], 9) for pair, reading in got.pairs.items() if reading[0] < 0.0}, {("rod[0]", "b.lug"): round(-0.03 - near(ram, "rod"), 9)})
        crossed = {"barrel": [("b", "b", 0.2, 0.03)], "rod": [("a", "a", 0.2, 0.03)]}
        self.assertLess(float(R.clearance(dressed(m, seats, crossed), ram, 0.0, seats).margin[0]), 0.0)
        # and a part zoned about the pin at the member's other end, which does not join its body, is no zone at all
        for crossed, pin in (({"barrel": [("a", "b", 0.2, 0.03)]}, "barrel a pin"), ({"rod": [("b", "a", 0.2, 0.03)]}, "rod b pin")):
            with self.assertRaises(R.RamError) as caught:
                dressed(m, seats, crossed)
            self.assertEqual((caught.exception.gate, caught.exception.pin), ("record", pin))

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
            self.assertTrue(np.array_equal(np.minimum(free, 0.0), np.minimum(capped, 0.0)))      # a cap changes no reading under it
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
        # the caller's spacing is the winner's gate's (S12): its reading is the fit's at that spacing, not the default's
        fine = R.search("direct", self.HINGE, ram, seats, world=lambda m: (block.parts, {}, block), spacing=0.01)
        finely = [a for _, a in arms if R._fit(dressed(R.Mechanism("direct", O, X, -60, 0, a=a, b=seats["b"][0]), block), ram, distance=block, spacing=0.01).ok]
        self.assertEqual(tuple(fine.seat["a"]), finely[-1])
        self.assertEqual(fine.best.clear_min, R._fit(dressed(fine.best.m, block), ram, distance=block, spacing=0.01).clear_min)
        self.assertNotEqual((finely[-1], fine.best.clear_min), (clear[-1], found.best.clear_min))

    def test_the_nearest_miss_counts_the_clash(self):
        # a bar every seat's ram runs into, deepest for the best arm: the nearest miss is the shallowest clash, not
        # the first met (S5: the shortfall without the clearance)
        ram = R.Ram(0.05)
        seats = {"a": [(0, -0.2, 1.0), (0, -0.3, 1.0), (0, -0.4, 1.0)], "b": [(0, -0.3, -1.0)]}
        bar = two(parent=[("capsule", (-0.5, -0.7, 0.9), (0.5, -0.7, 0.9), 0.42)])
        fits = [R._fit(dressed(R.Mechanism("direct", O, X, -60, 0, a=a, b=seats["b"][0]), bar), ram, distance=bar) for a in seats["a"]]
        self.assertTrue(all(f.why and f.why[0][0] == "clash" for f in fits), [f.report() for f in fits])
        first = max(range(3), key=lambda k: fits[k].arm_min)
        nearest = max(range(3), key=lambda k: fits[k].clear_min)
        self.assertNotEqual(first, nearest)
        missed = R.search("direct", self.HINGE, ram, seats, world=lambda m: (bar.parts, {}, bar))
        self.assertFalse(missed.found)
        self.assertEqual(missed.tally, {"clash": 3})
        self.assertEqual(tuple(missed.seat["a"]), seats["a"][nearest])
        self.assertEqual(missed.best.clear_min, fits[nearest].clear_min)

    def test_what_a_world_returns_is_read_as_a_record(self):
        ram = R.Ram(0.05)
        seats = {"a": [(0, -0.3, 1.0)], "b": [(0, -0.3, -1.0)]}
        ball = two(parent=[("capsule", (0, 0.5, 0), (0, 0.5, 0), 0.05)])
        for made, gate, said in (((ball.parts, ball), "search", "world(m) returns (parts, touch, distance), got tuple"), (None, "search", "got NoneType"),
                                 ((ball.parts, {}, None), "search", "world(m) returns"), ((ball.parts, {"rod": ["parent"]}, ball), "record", "zone is (part, pin, radius, depth)"),
                                 ((ball.parts, {"rod": [("parent", "c", 1.0, 0.0)]}, ball), "record", "a pin it rides (a, b)"),
                                 ((ball.parts, {"rod": [("thigh", "b", 1.0, 0.0)]}, ball), "record", "no part of the record"),
                                 ((ball.parts, {"rod": [("child", "b", 1e308, 0.0)]}, ball), "record", "rod is at most"),
                                 ((ball.parts, {"rod": [("parent", "b", 0.5, 0.0)]}, ball), "record", "a body the pin joins (child); 'parent' turns with parent"),
                                 ((ball.parts, {"rod": [("child", "b", 0.5, 1e308)]}, ball), "record", "rod is at most"),
                                 ((ball.parts, {"rod": [("child", "b", 1e9, 1e9)]}, ball), "record", "rod is at most"),
                                 ((ball.parts, {"rod": [("child", "b", float("inf"), 0.0)]}, ball), "record", "a finite number"),
                                 ((ball.parts, {"rod": [("child", "b", 0.5, float("nan"))]}, ball), "record", "a finite number"),
                                 ((ball.parts, {"rod": [("child", "b", 0.5, 1.2 * ram.e_b)]}, ball), "record", "rod's on b is 0.0850"),
                                 (({"ball": "rocker"}, {}, ball), "record", "turns with 'rocker'"), (({"ball": "parent"}, {}, ball), "record", "no part turns with body child")):
            with self.assertRaises(R.RamError) as caught:
                R.search("direct", self.HINGE, ram, seats, world=lambda m: made)
            self.assertEqual(caught.exception.gate, gate, said)
            self.assertIn(said, str(caught.exception))
        self.assertTrue(R.search("direct", self.HINGE, ram, seats, world=lambda m: (ball.parts, {}, ball)).found)
        self.assertTrue(R.search("direct", self.HINGE, ram, seats, world=lambda m: (ball.parts, {"rod": [("child", "b", 0.5, ram.e_b)]}, ball)).found)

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
        # with the links' plates at the probe's stack the ram still runs across the axis: a four-bar's eye is p, and
        # both stand at a's place (S18: p left at the rocker's is a record no four-bar reads)
        stacked = {**seats, "rocker": [yz(DEEP["rocker"], X_ROCKER)], "c": [yz(DEEP["c"], X_COUPLER)]}
        self.assertTrue(all(seat["p"][0] == seat["a"][0] == 0.0 and np.array_equal(seat["p"], seat["d"]) for seat in R.candidates("four_bar", hinge, stacked)))
        beside = R.search("four_bar", hinge, ram, stacked, steps=49)
        self.assertTrue(beside.found and "record" not in beside.tally, beside.report())
        self.assertEqual((beside.tally, beside.fits, beside.best.arm_min), (found.tally, found.fits, found.best.arm_min))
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
            self.assertEqual(sorted(data), ["hinge", "kind", "offsets", "parts", "pins", "ram", "schema", "touch", "version"])
            self.assertEqual((data["schema"], data["version"]), ("brokkr.ram", 2))
            again, ram2 = R.from_record(wire)
            self.assertEqual(R.record(again, ram2), data)
            self.assertEqual((again.parts, again.touch), (m.parts, m.touch))
            self.assertEqual([sorted(zone) for zones in wire["touch"].values() for zone in zones], [sorted(R.ZONE)] * sum(len(z) for z in m.touch.values()))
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
        ram = dict(data["ram"], stiffness=2.0e6)
        short = {k: v for k, v in data.items() if k != "touch"}
        for change, said in (({"version": 1}, "reads brokkr.ram version 2; the record is brokkr.ram version 1"), ({"version": 3}, "version 3"), ({"version": 1, "settle": settle}, "version 1"),
                             ({"schema": "brokkr.kit"}, "brokkr.kit"), ({"settle": settle}, "unknown ['settle']"), ({"ram": ram}, "unknown ['stiffness']"),
                             ({"hinge": dict(data["hinge"], rate=1.0)}, "unknown ['rate']"),
                             # a key the record does not know is refused whatever it holds, null and falsy included (S23): a ram
                             # record carries no settle. The version is the integer 2
                             ({"settle": None}, "unknown ['settle']"), ({"settle": {}}, "unknown ['settle']"), ({"settle": False}, "unknown ['settle']"),
                             ({"version": 2.0}, "version 2.0"), ({"version": True}, "version True"), ({"version": "2"}, "version '2'"),
                             ({"kind": "scissor"}, "kind is one of"),
                             # a pin this kind has not, or a key that is no pin, is refused by name; so is one missing
                             ({"pins": dict(data["pins"], q=[0.0, 0.0, 0.0])}, "the pins's keys are not version 2's: unknown ['q']"),
                             ({"pins": dict(data["pins"], parts={})}, "unknown ['parts']"), ({"pins": {"a": data["pins"]["a"]}}, "missing ['b']"),
                             ({"pins": [1, 2]}, "(pin pins): an object, got list"), ({"ram": None}, "(pin ram): an object, got NoneType"),
                             # every number is a finite number, the bore over 0; three of them make a point
                             ({"ram": dict(data["ram"], bore=None)}, "(pin bore): a finite number, got None"), ({"ram": dict(data["ram"], bore=-1.0)}, "(pin bore): a number greater than 0, got -1.0"),
                             ({"ram": dict(data["ram"], bore=0)}, "(pin bore)"), ({"ram": dict(data["ram"], min_arm=float("nan"))}, "(pin min_arm): a finite number, got nan"),
                             ({"ram": dict(data["ram"], gap=float("inf"))}, "(pin gap)"), ({"ram": dict(data["ram"], rod=True)}, "(pin rod): a finite number, got True"),
                             ({"ram": dict(data["ram"], rod=None)}, "direct ram: record (pin rod): a finite number, got None"),      # a record's ram holds every proportion: none defaults
                             ({"ram": dict(data["ram"], tail="0.2")}, "(pin tail): a finite number, got '0.2'"),
                             ({"hinge": dict(data["hinge"], lo="a")}, "(pin lo): a finite number, got 'a'"), ({"hinge": dict(data["hinge"], hi=None)}, "(pin hi)"),
                             ({"hinge": dict(data["hinge"], pivot=[0.0, 0.0])}, "(pin pivot): three finite numbers"), ({"hinge": dict(data["hinge"], axis="xyz")}, "(pin axis): three finite numbers"),
                             ({"pins": dict(data["pins"], a=["0", "1", "2"])}, "(pin a): a finite number, got '0'"), ({"pins": dict(data["pins"], b=[0.0, 1.0, float("inf")])}, "(pin b)"),
                             ({"offsets": "0"}, "(pin offsets)"), ({"offsets": [None]}, "(pin offsets): a finite number"), ({"offsets": []}, "at least one offset"),
                             ({"parts": ["knee"]}, "(pin parts)"), ({"parts": {"knee": 1}}, "(pin parts)"), ({"touch": []}, "(pin touch)"),
                             ({"parts": {"knee": "parent"}, "touch": {"rod": ["knee"]}}, "(pin rod zone): an object, got str"),
                             ({"parts": {"knee": "parent"}, "touch": {"rod": "knee"}}, "rod's zones are a list"),
                             ({"parts": {"knee": "parent"}, "touch": {"rod": [{"part": "knee", "pin": "b", "radius": 0.1}]}}, "missing ['depth']"),
                             ({"parts": {"knee": "parent"}, "touch": {"rod": [{"part": "knee", "pin": "b", "radius": 0.1, "depth": 0.0, "whole": True}]}}, "unknown ['whole']"),
                             ({"parts": {"knee": "parent"}, "touch": {"rod": [{"part": "knee", "pin": "b", "radius": None, "depth": 0.0}]}}, "(pin rod knee radius)"),
                             ({"parts": {"knee": "parent"}, "touch": {"rod": [{"part": "knee", "pin": "b", "radius": 0.1, "depth": 0.0}]}}, "(pin rod knee pin): rod may touch about b a part of a body the pin joins (child)")):
            with self.assertRaises(R.RamError) as caught:
                R.from_record({**data, **change})
            self.assertEqual(caught.exception.gate, "record", change)
            self.assertIn(said, str(caught.exception))
        with self.assertRaises(R.RamError) as caught:
            R.from_record([data])
        self.assertIn("a record is an object, got list", str(caught.exception))
        zoned = R.from_record({**data, "parts": {"knee": "child"}, "touch": {"rod": [{"part": "knee", "pin": "b", "radius": 0.1, "depth": 0}]}})[0]
        self.assertEqual(zoned.touch, {"rod": (("knee", "b", 0.1, 0.0),)})
        # a ram refuses the same numbers when built by hand
        for bad in ({"bore": -0.05}, {"bore": 0.0}, {"bore": None}, {"bore": True}, {"bore": 0.05, "gap": float("nan")}, {"bore": 0.05, "tail": float("inf")}, {"bore": 0.05, "rod": "0.02"}):
            with self.assertRaises(R.RamError) as caught:
                R.Ram(**bad)
            self.assertEqual((caught.exception.gate, caught.exception.pin), ("record", list(bad)[-1]))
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
        self.assertIn("touch names 'piston'", str(self.refused("record", parts={"knee": "parent"}, touch={"piston": [("knee", "d", 0.1, 0.0)]})))
        self.assertIn("rod may touch 'hip'", str(self.refused("record", parts={"knee": "parent"}, touch={"rod": [("hip", "d", 0.1, 0.0)]})))
        # a zone is (part, a pin the member rides, radius over 0, depth of 0 or more): a bare part name lets nothing
        knee = {"parts": {"knee": "parent"}}
        self.assertIn("zone is (part, pin, radius, depth), got 'knee'", str(self.refused("record", **knee, touch={"rod": ["knee"]})))
        self.assertIn("zone is (part, pin, radius, depth)", str(self.refused("record", **knee, touch={"rod": [("knee", "d", 0.1)]})))
        self.assertIn("a pin it rides (a, d), not 'c'", str(self.refused("record", "c", **knee, touch={"rod": [("knee", "c", 0.1, 0.0)]})))
        self.assertIn("a pin it rides (p, c), not 'rocker'", str(self.refused("record", "rocker", **knee, touch={"coupler": [("knee", "rocker", 0.1, 0.0)]})))
        self.refused("record", "rod knee radius", **knee, touch={"rod": [("knee", "d", 0.0, 0.0)]})
        self.refused("record", "rod knee radius", **knee, touch={"rod": [("knee", "d", float("inf"), 0.0)]})
        self.refused("record", "rod knee radius", **knee, touch={"rod": [("knee", "d", "0.1", 0.0)]})
        self.refused("record", "rod knee depth", **knee, touch={"rod": [("knee", "d", 0.1, -0.01)]})
        self.refused("record", "rod knee depth", **knee, touch={"rod": [("knee", "d", 0.1, float("nan"))]})
        self.assertIn("a body the pin joins (rocker); 'knee' turns with parent", str(self.refused("record", "rod knee pin", **knee, touch={"rod": [("knee", "d", 0.1, 0.0)]})))
        self.assertEqual(R.Mechanism("four_bar", O, X, -125, 0, **{name: yz(DEEP[name]) for name in DEEP}, **knee, touch={"rod": [("knee", "a", 0.1, 0.0)]}).touch["rod"], (("knee", "a", 0.1, 0.0),))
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

    def test_overlapping_solids_wind_by_their_count(self):
        # two boxes that cut through one another in one mesh, each with its own vertices, then sharing the one index
        # at the corner they have in common (all a merge by distance welds): the winding number is the count of
        # boxes about the point, 2 in the overlap, where crossing parity read outside
        big, small = block((0, 0, 0), (1, 1, 1)), block((0, 0, 0), (2, 0.5, 0.5))
        pts = np.random.default_rng(1).uniform(-0.2, 2.2, (6000, 3))
        count = sum(((pts >= lo) & (pts <= hi)).all(axis=1).astype(int) for lo, hi in (((0, 0, 0), (1, 1, 1)), ((0, 0, 0), (2, 0.5, 0.5))))
        self.assertGreater(int((count == 2).sum()), 50)
        for weld in (False, True):
            verts, tris = joined(big, small, weld)
            self.assertEqual(len(verts), 15 if weld else 16)
            self.assertLess(float(np.abs(R.winding(verts, tris, pts) - count).max()), WHOLE, weld)

    def test_the_plates_overlapping_bars_wind_by_their_count(self):
        # the jointlib rocker plates: four closed bars in one mesh, a side's two overlapping. Every inside point of
        # the fixture winds 1, or 2 where two bars overlap
        fixture = json.loads((SURFACE / "tests" / "fixtures" / "ram_plates.json").read_text(encoding="utf-8"))
        w = R.winding(fixture["verts"], fixture["faces"], fixture["inside"])
        self.assertLess(float(np.abs(w - np.round(w)).max()), WHOLE)
        self.assertEqual((int((np.round(w) == 1).sum()), int((np.round(w) == 2).sum())), (16, 13))

    def test_a_staircase_winds_whole(self):
        # a nonconvex prism of three steps, which a line crosses up to six times: 1 inside, 0 outside
        verts, tris = staircase()
        g = np.arange(-0.375, 3.5, 0.25)
        pts = np.array([(x, y, z) for x in g for y in (-0.25, 0.125, 0.5, 0.875, 1.25) for z in g])
        truth = (pts[:, 1] > 0) & (pts[:, 1] < 1) & (pts[:, 0] > 0) & (pts[:, 0] < 3) & (pts[:, 2] > 0) & (pts[:, 2] < np.ceil(pts[:, 0]))
        self.assertGreater(min(int(truth.sum()), int((~truth).sum())), 200)
        self.assertLess(float(np.abs(R.winding(verts, tris, pts) - truth).max()), WHOLE)

    def test_an_open_cube_winds_by_what_its_hole_takes(self):
        # a unit cube less its top face: about a point on the hole's axis the winding number is 1 less the hole's
        # share of the sphere inside, and that share outside, 4 asin(a^2 / (a^2 + h^2)) of 4 pi for a square of half
        # side a seen from h off its centre. So it is over 0.5 everywhere inside and under 0.5 over the hole, and
        # passes through 0.5 on the hole's plane, where no face is. Less one triangle of the top it is the same
        verts, tris = block((0, 0, 0), (1, 1, 1))
        top = [k for k, t in enumerate(tris) if (verts[t][:, 2] == 1.0).all()]
        self.assertEqual(len(top), 2)
        z = np.array((0.5, 0.9, 0.999, 1.001, 1.1, 1.5))
        share = np.arcsin(0.25 / (0.25 + (1.0 - z) ** 2)) / math.pi
        w = R.winding(verts, np.delete(tris, top, axis=0), np.stack([np.full(6, 0.5), np.full(6, 0.5), z], axis=1))
        self.assertLess(float(np.abs(w - np.where(z < 1, 1.0 - share, share)).max()), WHOLE)
        self.assertTrue((w[:3] > 0.5).all() and (w[3:] < 0.5).all(), w.tolist())                # 0.001 under the plane 0.5009, 0.001 over it 0.4991
        # no point inside either open cube, down to 0.001 from its faces and its hole, winds under 0.5: a count
        inner = np.random.default_rng(3).uniform(0.001, 0.999, (4000, 3))
        for gone in (top, top[:1]):
            self.assertEqual(int((R.winding(verts, np.delete(tris, gone, axis=0), inner) < 0.5).sum()), 0)

    def test_inside_is_half_a_winding_or_more(self):
        # the bound, on a mesh only a test may read: a unit cube less its top winds 0.527 on the hole's axis 0.03
        # under the hole's plane and 0.473 as far over it (1 less, and plainly, asin(0.25 / 0.2509) / pi). A bound
        # of 0.45 reads the point over the hole inside and one of 0.55 the point under it outside: 0.473 and 0.527
        # stand at the geometric means of 0.5 and those two, 1.06 from each, all the room there is between them
        verts, tris = block((0, 0, 0), (1, 1, 1))
        opened = np.delete(tris, [k for k, t in enumerate(tris) if (verts[t][:, 2] == 1.0).all()], axis=0)
        pts = np.array([(0.5, 0.5, 0.97), (0.5, 0.5, 1.03)])
        w = R.winding(verts, opened, pts)
        self.assertLess(float(np.abs(w - (0.5270, 0.4730)).max()), 1e-4)
        self.assertEqual(R.inside(verts, opened, pts).tolist(), [True, False])
        # about closed solids the number is whole, so there the bound reads as any over 0 and up to 1 would
        cloud = np.random.default_rng(5).uniform(-0.2, 1.2, (500, 3))
        self.assertEqual(R.inside(verts, tris, cloud).tolist(), ((cloud > 0) & (cloud < 1)).all(axis=1).tolist())

    def test_solids_are_the_closed_pieces_of_a_part(self):
        # the jointlib rocker plates are four closed bars, each wound outward: none is refused. Two boxes that cut
        # through one another are two solids, sharing a corner's index or not
        fixture = json.loads((SURFACE / "tests" / "fixtures" / "ram_plates.json").read_text(encoding="utf-8"))
        self.assertEqual(np.bincount(R.solids("plates", fixture["verts"], fixture["faces"])).tolist(), [84, 84, 84, 84])
        for weld in (False, True):
            verts, tris = joined(block((0, 0, 0), (1, 1, 1)), block((0, 0, 0), (2, 0.5, 0.5)), weld)
            self.assertEqual(R.solids("boxes", verts, tris).tolist(), [0] * 12 + [1] * 12)
        self.assertEqual(R.solids("stairs", *staircase()).tolist(), [0] * 28)

    def test_an_open_part_is_refused_by_its_edge_count(self):
        # a cube less a triangle has 3 edges no face runs back along, less its top 4, less two adjacent faces 6
        # (the edge between them is gone with both); one triangle turned over leaves its 3 edges run twice one way
        verts, tris = block((0, 0, 0), (1, 1, 1))
        top = [k for k, t in enumerate(tris) if (verts[t][:, 2] == 1.0).all()]
        side = [k for k, t in enumerate(tris) if (verts[t][:, 1] == 1.0).all()]
        turned_over = tris.copy()
        turned_over[0] = tris[0][::-1]
        less = lambda gone: (verts, np.delete(tris, gone, axis=0))
        for name, mesh, count, solid in (("a triangle off", less(top[:1]), 3, "solid 0 of 1"), ("the top off", less(top), 4, "solid 0 of 1"), ("two faces off", less(top + side), 6, "solid 0 of 1"),
                                         ("a triangle turned over", (verts, turned_over), 3, "solid 0 of 1"), ("the second of two open", joined(block((2, 0, 0), (3, 1, 1)), less(top), False), 4, "solid 1 of 2")):
            with self.assertRaises(R.RamError, msg=name) as caught:
                R.solids("cube", *mesh)
            self.assertEqual(caught.exception.gate, "signed", name)
            self.assertIn(f"part 'cube' is open: {solid} has {count} edges no face runs the other way", str(caught.exception), name)

    def test_a_seam_of_coincident_vertices_is_no_hole(self):
        # a cube whose every triangle has its own three vertices is closed to the eye and to the winding number, and
        # is one solid. Its top stood off by a third of WELD of the extent is a seam and closes; by 3.4 times WELD
        # it is a hole of 4 edges on the box and 4 on the lid
        verts, tris = block((0, 0, 0), (1, 1, 1))
        soup = verts[tris].reshape(-1, 3)
        self.assertEqual(R.solids("soup", soup, np.arange(36).reshape(-1, 3)).tolist(), [0] * 12)
        top = np.flatnonzero((verts[tris][:, :, 2] == 1.0).all(axis=1))
        for gap, closes in ((R.WELD / 3.0, True), (R.WELD * 3.4, False)):
            lifted = soup.copy()
            lifted[(3 * top[:, None] + np.arange(3)).ravel(), 2] += gap * math.sqrt(3.0)
            if closes:
                self.assertEqual(R.solids("lid", lifted, np.arange(36).reshape(-1, 3)).tolist(), [0] * 12)
            else:
                with self.assertRaises(R.RamError) as caught:
                    R.solids("lid", lifted, np.arange(36).reshape(-1, 3))
                self.assertIn("part 'lid' is open: solid 0 of 2 has 4 edges no face runs the other way", str(caught.exception))
        # weld alone: the nearest are one, a chain is one, and nothing is joined at no tolerance
        row = np.array([(0, 0, 0), (0.5, 0, 0), (9, 0, 0), (9, 0.9, 0), (9, 1.8, 0), (20, 0, 0)], float) * 1e-3
        self.assertEqual(R.weld(row, 1e-3).tolist(), [0, 0, 2, 2, 2, 5])
        self.assertEqual(R.weld(row, 0.0).tolist(), [0, 1, 2, 3, 4, 5])

    def test_weld_joins_within_the_tolerance_and_no_farther_wherever_it_stands(self):
        # a pair 0.99 of the tolerance apart is one vertex and a pair 1.01 apart is two, at 100 places beside a
        # vertex that stands still (so the pair falls anywhere in a cell), along each axis and along all three: the
        # tolerance is along every axis, and a pair 0.99 apart on all three (1.71 in all) is one
        tolerance, still = 1e-3, (-7.0, -7.0, -7.0)
        places = np.random.default_rng(11).uniform(-5.0, 5.0, (100, 3))
        for step in ((1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 1), (-1, 1, -1)):
            for at in places:
                for share, reads in ((0.99, [0, 1, 1]), (1.01, [0, 1, 2])):
                    self.assertEqual(R.weld([still, at, at + share * tolerance * np.array(step)], tolerance).tolist(), reads, (step, at.tolist(), share))
        # one axis past the tolerance parts a pair the other two hold together
        for at in places:
            self.assertEqual(R.weld([still, at, at + tolerance * np.array((0.99, 1.01, 0.99))], tolerance).tolist(), [0, 1, 2])

    def test_an_inside_out_solid_is_refused_by_its_volume(self):
        # a cube with every face turned over, or mirrored with its winding kept, holds a negative volume (-1 of an
        # extent cubed of 3 sqrt 3) and winds -1 inside: every face stands before that region
        verts, tris = block((0, 0, 0), (1, 1, 1))
        for name, v, t in (("turned over", verts, tris[:, ::-1]), ("mirrored", verts * (-1, 1, 1), tris)):
            with self.assertRaises(R.RamError, msg=name) as caught:
                R.solids("cube", v, t)
            self.assertEqual(caught.exception.gate, "signed", name)
            self.assertIn("part 'cube' is wound inside out: solid 0 of 1 has a volume of -0.192 of the part's extent cubed, and 12 of its faces, from face 0, stand before a region that winds -1", str(caught.exception), name)
        # a bar turned over beside the cube is a solid of its own, of negative volume, and the same bar wound outward
        # passes
        bar = block((2, 0, 0), (3, 1, 0.5))
        with self.assertRaises(R.RamError) as caught:
            R.solids("pair", *joined((verts, tris), (bar[0], bar[1][:, ::-1]), False))
        self.assertIn("part 'pair' is wound inside out: solid 1 of 2 has a volume of -0.0137 of the part's extent cubed, and 12 of its faces, from face 12, stand before a region that winds -1", str(caught.exception))
        self.assertEqual(len(R.solids("pair", *joined((verts, tris), bar, False))), 24)

    def test_the_least_turned_solid_is_refused(self):
        # the bound on a turned solid's volume is zero (verdict cut-kit-ram-lows.s4, thin-hides-small-inversions): a
        # cube of side 0.2 turned over beside a whole bar 6 by 0.3 by 0.3 holds 2.1e-5 of the extent cubed, a plate 1
        # by 1 by 1e-5 turned over holds 3.5e-6, and a cube of side 0.01 by the bar 2.9e-9: each is under THIN and
        # each is wound inside out. The same wound outward pass
        bar = block((0, 0, 0), (6, 0.3, 0.3))
        over = lambda mesh: (mesh[0], mesh[1][:, ::-1])
        for name, whole, turned, said, first in (("a cube by a bar", joined(bar, block((7, 0, 0), (7.2, 0.2, 0.2)), False), joined(bar, over(block((7, 0, 0), (7.2, 0.2, 0.2))), False), "solid 1 of 2 has a volume of -2.13e-05", 12),
                                          ("a plate", block((0, 0, 0), (1, 1, 1e-5)), over(block((0, 0, 0), (1, 1, 1e-5))), "solid 0 of 1 has a volume of -3.54e-06", 0),
                                          ("a speck by a bar", joined(bar, block((7, 0, 0), (7.01, 0.01, 0.01)), False), joined(bar, over(block((7, 0, 0), (7.01, 0.01, 0.01))), False), "solid 1 of 2 has a volume of -2.89e-09", 12)):
            self.assertEqual(len(R.solids("least", *whole)), len(whole[1]), name)
            with self.assertRaises(R.RamError, msg=name) as caught:
                R.solids("least", *turned)
            self.assertIn(f"part 'least' is wound inside out: {said} of the part's extent cubed, and 12 of its faces, from face {first}, stand before a region that winds -1", str(caught.exception), name)

    def test_a_part_that_crosses_itself_is_refused_by_its_region_and_where(self):
        # a bar turned over and welded to the cube along an edge or on a face is one solid with it, of positive
        # volume (0.96 and 0.8): no solid is inside out, and the faces before the region that winds -1 are named as
        # the part crossing itself, with the region's centre and reach. On the face the cube's own face lies on the
        # bar's and stands before the bar with it: 14 faces, the cube's two first. The same bars wound outward pass
        verts, tris = block((0, 0, 0), (1, 1, 1))
        for name, bar, said, about in (("on an edge", block((1, 0, -0.2), (1.2, 1, 0)), "12 faces, from face 12 of solid 0 of 1", (1.1, 0.5, -0.1)), ("on a face", block((1, 0, 0), (1.2, 1, 1)), "14 faces, from face 2 of solid 0 of 1", None)):
            with self.assertRaises(R.RamError, msg=name) as caught:
                R.solids("pair", *joined((verts, tris), (bar[0], bar[1][:, ::-1]), True))
            self.assertEqual(caught.exception.gate, "signed", name)
            self.assertIn(f"part 'pair' crosses itself: {said}, stand before a region that winds -1 and holds ", str(caught.exception), name)
            self.assertIn("and no solid there has a negative volume", str(caught.exception), name)
            self.assertNotIn("inside out", str(caught.exception), name)
            centre = [float(x) for x in str(caught.exception).split("about (")[1].split(")")[0].split(", ")]
            reach = float(str(caught.exception).split("and within ")[1].split(" of it")[0])
            inside_bar = all(lo - 1e-9 <= x <= hi + 1e-9 for x, lo, hi in zip(centre, bar[0].min(axis=0), bar[0].max(axis=0)))
            self.assertTrue(inside_bar and 0.5 <= reach <= 0.55, (name, centre, reach))             # the bar is 1 long: its end faces' centres are 0.5 from the middle
            if about:
                self.assertLess(max(abs(a - b) for a, b in zip(centre, about)), 1e-3, name)
            self.assertEqual(len(R.solids("pair", *joined((verts, tris), bar, True))), 24, name)

    def test_a_cavity_and_a_sliver_are_not_turned_over(self):
        # a cube of half side 1 with a cube of half side 0.5 turned over in it is a hollow mass: the winding number
        # is 0 in the cavity, 1 in the wall and 0 outside, before every face of the inner shell is the cavity, and
        # the part passes as two solids
        hollow = joined(block((-1, -1, -1), (1, 1, 1)), (lambda v, t: (v, t[:, ::-1]))(*block((-0.5, -0.5, -0.5), (0.5, 0.5, 0.5))), False)
        self.assertEqual(R.solids("hollow", *hollow).tolist(), [0] * 12 + [1] * 12)
        self.assertLess(float(np.abs(R.winding(*hollow, [(0, 0, 0), (0.75, 0, 0), (0, 0.75, 0.75), (1.5, 0, 0)]) - (0, 1, 1, 0)).max()), WHOLE)
        # the inner shell's volume is negative and none of its faces is turned. With a crossing the part is let (a bar
        # of side SMALL[0] turned over and welded along the outer cube's edge) it is a cavity still, and passes
        bar = block((1, -1, -1 - SMALL[0]), (1 + SMALL[0], 1, -1))
        self.assertEqual(R.solids("hollow", *joined(hollow, (bar[0], bar[1][:, ::-1]), True)).tolist(), [0] * 12 + [1] * 12 + [0] * 12)
        # a sliver is two sheets back to back, a closed solid of no volume: before either sheet is the outside, and
        # it passes alone, beside a cube and sharing a corner of one
        sheet = np.array([(0, 0, 0), (1, 0, 0), (0, 1, 0)], float), np.array([(0, 1, 2), (0, 2, 1)])
        self.assertEqual(R.solids("sliver", *sheet).tolist(), [0, 0])
        self.assertEqual(R.solids("beside", *joined(block((2, 0, 0), (3, 1, 1)), sheet, False)).tolist(), [0] * 12 + [1] * 2)
        self.assertEqual(R.solids("welded", *joined(block((-1, -1, -1), (0, 0, 0)), sheet, True)).tolist(), [0] * 12 + [1] * 2)

    def test_a_crossing_is_read_by_what_its_region_holds(self):
        # THIN, by a bar of side s and length 1 turned over and welded along a unit cube's edge (one solid of positive
        # volume, extent about 1.74): its faces stand before a region measured by the rungs their normals reach. Side
        # 0.009 holds 6.75e-5 and passes; side 0.015 holds 1.93e-4 and is refused. So a bound of 6.75e-5 or of
        # 1.93e-4 is seen, as near THIN as the mech parts either side of it
        verts, tris = block((0, 0, 0), (1, 1, 1))
        small = lambda s: joined((verts, tris), (lambda v, t: (v, t[:, ::-1]))(*block((1, 0, -s), (1 + s, 1, 0))), True)
        self.assertEqual(len(R.solids("small", *small(SMALL[0]))), 24)
        with self.assertRaises(R.RamError) as caught:
            R.solids("small", *small(SMALL[1]))
        self.assertIn("part 'small' crosses itself: 12 faces, from face 12 of solid 0 of 1, stand before a region that winds -1 and holds ", str(caught.exception))
        held = float(str(caught.exception).split("holds ")[1].split(" of")[0])
        self.assertTrue(1.83e-4 < held < 2.03e-4, held)
        # the nudge, from below: a cube turned over and turned 0.3, 0.5 and 0.7 radians about x, y and z has no face
        # along an axis. Its sides are held at 1e-6 of the extent and to 1e-8; at 1e-9 they are not and it would pass
        (ca, sa), (cb, sb), (cc, sc) = ((math.cos(t), math.sin(t)) for t in (0.3, 0.5, 0.7))
        spin = np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]]) @ np.array([[cb, 0, sb], [0, 1, 0], [-sb, 0, cb]]) @ np.array([[cc, -sc, 0], [sc, cc, 0], [0, 0, 1]])
        with self.assertRaises(R.RamError):
            R.solids("spun", (verts - 0.5) @ spin.T, tris[:, ::-1])

    def test_a_mirrored_mesh_is_placed_turned_back(self):
        # a part mirrored by a negative scale is wound as its own mesh is: placed by its matrix the faces are turned
        # back and it passes; carried with its winding kept it is the mirrored cube above. A matrix that does not
        # mirror keeps every face, and the vertices are carried either way
        verts, tris = block((0, 0, 0), (1, 1, 1))
        faces = [tuple(int(i) for i in t) for t in tris]
        mirror, shift = np.diag((-1.0, 1.0, 1.0, 1.0)), np.eye(4)
        mirror[:3, 3] = shift[:3, 3] = (3.0, 0.0, 0.5)
        v, f = R.placed(verts, faces, mirror)
        self.assertEqual(np.abs(v - (verts * (-1, 1, 1) + (3.0, 0.0, 0.5))).max(), 0.0)
        self.assertEqual(f, [face[::-1] for face in faces])
        self.assertEqual(R.solids("left", v, f).tolist(), [0] * 12)
        with self.assertRaises(R.RamError):
            R.solids("left", v, faces)
        v, f = R.placed(verts, faces, shift)
        self.assertEqual((np.abs(v - (verts + (3.0, 0.0, 0.5))).max(), f), (0.0, faces))

    def test_no_blender(self):
        source = (SURFACE / "brokkr_kitbash" / "ram.py").read_text(encoding="utf-8")
        for word in ("bpy", "np.gradient"):
            self.assertNotIn(word, source)
        # the mesh oracle asks for mathutils when one is made: nothing above it does, and this file loaded without it
        self.assertNotIn("mathutils", source.split("\nclass Signed:")[0])
        self.assertEqual(source.count("\nclass Signed:"), 1)


class Tree:
    """Blender's BVHTree as Signed makes it, keeping only the faces it was given."""
    made = []

    @classmethod
    def FromPolygons(cls, verts, faces, epsilon=0.0):
        cls.made.append([tuple(face) for face in faces])
        return cls()


@unittest.skipIf(np is None, "numpy is not installed")
class Exposed(unittest.TestCase):
    """What Signed hands its trees, under a stand-in mathutils that records the polygons: the faces of all, then the
    exposed ones (verdict cut-kit-ram-lows.s4, survivors-killable-by-stub). The distances are the live suite's."""

    def setUp(self):
        mathutils, bvhtree = types.ModuleType("mathutils"), types.ModuleType("mathutils.bvhtree")
        mathutils.Vector, bvhtree.BVHTree, Tree.made = tuple, Tree, []
        self.kept = {name: sys.modules.get(name) for name in ("mathutils", "mathutils.bvhtree")}
        sys.modules.update({"mathutils": mathutils, "mathutils.bvhtree": bvhtree})

    def tearDown(self):
        for name, module in self.kept.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module

    # two triangles of no area on one line, wound both ways: closed, and with no side to be read on
    LINE = [(5.0, 0.0, 0.0), (6.0, 0.0, 0.0), (7.0, 0.0, 0.0)], [(0, 1, 2), (0, 2, 1)]

    def test_a_part_with_no_exposed_face_is_refused(self):
        with self.assertRaises(R.RamError) as caught:
            R.Signed({"line": [self.LINE]})
        self.assertEqual((caught.exception.gate, str(caught.exception)), ("signed", "mesh ram: signed: part 'line' has no exposed face"))
        self.assertEqual(Tree.made, [])

    def test_a_face_of_no_area_is_not_exposed(self):
        verts, tris = block((0, 0, 0), (1, 1, 1))
        cube = [tuple(int(i) for i in t) for t in tris]
        R.Signed({"p": [(verts, cube), self.LINE]})
        every, exposed = Tree.made
        self.assertEqual((len(every), exposed), (14, cube))             # the cube's twelve are its surface; the two of no area are not


@unittest.skipIf(np is None, "numpy is not installed")
class Corpus(unittest.TestCase):
    """The refusals against meshes nobody made for them: every part the kits build, and a sample of the 1,832 mesh
    objects the mech experiments make (r3, mcr3, seraph, spectre, walker, chimera, paladin, kestrel, as Blender
    evaluates them, each in its own frame with its world matrix). Of the 1,832, solids refuses 42: 21 open (marks,
    recesses, plates with a hole), 17 wound inside out (lathe and ball bodies, each with a solid of negative volume,
    -1.4e-3 of the extent cubed at the least) and 4 that cross themselves, every solid of positive volume: walker's
    two guns, a box whose bore and cross slots were cut and never joined, and seraph's two Torso.LowerIn plates,
    folded at a corner by a bevel over a boolean. The sample is those 21, three open, the passing parts nearest
    each bound, three mirrored parts, and ten passing parts of each mech drawn by a seeded generator from those of
    400 faces or fewer: 89 pass, so a change that refuses one passing part in twenty fails here 99 times in 100.

        WELD 3e-4   seams close up to 3.7e-5 of the extent (seraph Torso.SideBlockR; r3 Prow.Upper 2.3e-6, chimera
                    Pauldron.Band 4.1e-7); the least hole closes at 2.2e-3 (seraph PauldronR.Outer): 8 and 7 apart
        THIN 1.1e-4 the least crossing refused holds 1.88e-4 (seraph Torso.LowerInL; by 60,000 sampled points 2.4e-4
                    of its extent cubed winds -1, as 2.7e-4 of walker's gun does); the greatest let be holds 6.7e-5
                    (chimera CannonBody.gunmetal, 178 faces at a bevel's crossings, 1.2e-5 sampled): 1.68 each side"""

    def test_every_kit_part_is_accepted(self):
        # every part of every kit, at its defaults, all params at min, all at max, and each param at min and at max
        spec = importlib.util.spec_from_file_location("brokkr_kitbash_core_ram", SURFACE / "brokkr_kitbash" / "core.py")
        core = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = core
        spec.loader.exec_module(core)
        built, refused = 0, []
        for name in core.kit_names():
            for part_name, part in core.load_kit(name)["parts"].items():
                params = part["params"]
                variants = {"default": {}, "min": {p["name"]: p["min"] for p in params}, "max": {p["name"]: p["max"] for p in params}}
                for p in params:
                    variants.update({p["name"] + " min": {p["name"]: p["min"]}, p["name"] + " max": {p["name"]: p["max"]}})
                for variant, given in variants.items():
                    try:
                        made = core.build(part, given)
                    except core.KitError:
                        continue                                                        # a corner of the params the kit itself refuses
                    ends = np.cumsum(made.counts)
                    built += 1
                    try:
                        R.solids(f"{name}.{part_name}", made.V, [tuple(int(i) for i in made.faces[a:b]) for a, b in zip(ends - made.counts, ends)])
                    except R.RamError as error:
                        refused.append((name, part_name, variant, str(error)))
        self.assertEqual(refused, [])
        self.assertEqual(built, KIT_VARIANTS)

    def test_the_mech_sample_reads_as_recorded(self):
        # each mesh in its own frame, and placed by its world matrix: the twelve mirrored ones read the same both
        # ways, pass or inside out (r3's Hand.palm)
        sample = np.load(SURFACE / "tests" / "fixtures" / "ram_meshes.npz")
        rows = json.loads(str(sample["rows"]))
        got = {}
        for n, row in enumerate(rows):
            ends = np.cumsum(sample[f"counts{n}"])
            faces = [tuple(int(i) for i in sample[f"loops{n}"][a:b]) for a, b in zip(ends - sample[f"counts{n}"], ends)]
            for frame, mesh in (("own", (sample[f"v{n}"], faces)), ("placed", R.placed(sample[f"v{n}"], faces, sample[f"matrix{n}"]))):
                try:
                    R.solids(row["name"], *mesh)
                    got[row["name"], frame] = "pass"
                except R.RamError as error:
                    got[row["name"], frame] = "open" if " is open: " in str(error) else "inside out" if " is wound inside out: " in str(error) else "crossing" if " crosses itself: " in str(error) else str(error)
        self.assertEqual(got, {(row["name"], frame): row["reads"] for row in rows for frame in ("own", "placed")})
        reads = [row["reads"] for row in rows]
        self.assertEqual(tuple(reads.count(kind) for kind in ("inside out", "crossing", "open", "pass")) + (sum(row["mirrored"] for row in rows),), MECH_SAMPLE)
        self.assertEqual(sorted(row["name"] for row in rows if row["reads"] == "crossing"), ["seraph:Torso.LowerInL", "seraph:Torso.LowerInR", "walker:GunL.gunmetal", "walker:GunR.gunmetal"])


if __name__ == "__main__":
    unittest.main()
