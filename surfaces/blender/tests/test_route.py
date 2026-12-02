"""Route tests. No Blender: brokkr_kitbash/route.py against analytic distance fields.

Run: python3 -m unittest discover -s surfaces/blender/tests -v     (needs numpy; skipped without it)
The hose action is exercised in a real Blender by tests/live/kitbash_hose.py.

Bounds follow lodur:ruling:deterministic-bound-margin: a deterministic reading is exact here, so each assertion is the
rule itself, and each names the mutant it kills (cut kit-hose's H list).
"""
from __future__ import annotations

import importlib.util
import math
import unittest
from pathlib import Path

SURFACE = Path(__file__).resolve().parents[1]

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

if np is not None:
    spec = importlib.util.spec_from_file_location("brokkr_kitbash_route", SURFACE / "brokkr_kitbash" / "route.py")
    route = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(route)

NEED = 0.04


def wall(hole: float):
    """A wall 0.04 thick across x = 1 with a round hole of radius `hole` about the line y = z = 0.2."""
    def distance(points):
        points = np.asarray(points, dtype=np.float64)
        out = np.maximum(np.abs(points[:, 0] - 1.0) - 0.02, 0.0)
        inside = hole - np.hypot(points[:, 1] - 0.2, points[:, 2] - 0.2)
        return np.where(inside > 0.0, np.hypot(out, inside), out)
    return distance


def ball(centre, radius: float):
    return lambda points: np.linalg.norm(np.asarray(points, dtype=np.float64) - np.asarray(centre), axis=1) - radius


def nothing(points):
    return np.full(len(points), 10.0)


def room_of(distance, need: float, spacing: float = 0.002):
    return lambda a, b: float(np.asarray(distance(route.along(a, b, spacing))).min()) - need


def length(points) -> float:
    return float(np.linalg.norm(np.diff(np.asarray(points), axis=0), axis=1).sum())


@unittest.skipIf(np is None, "numpy is not installed")
class SearchTests(unittest.TestCase):
    def test_a_leg_passes_the_hole_and_every_sight_line_keeps_need(self):
        """wavefront-and-pull. Mutant H12 (occupancy at need less a voxel): a kept point stands under need."""
        distance = wall(0.12)
        a, b = np.array([0.0, 0.0, 0.0]), np.array([2.0, 0.0, 0.0])
        pulled, voxels = route.leg(a, b, distance, distance, NEED, 0.02, 0.3, 2 ** 19, "leg 1")
        self.assertEqual(voxels, 131 * 31 * 31)
        self.assertTrue(np.allclose(pulled[0], a) and np.allclose(pulled[-1], b))
        dense = np.vstack([route.along(p, q, 0.0025) for p, q in zip(pulled[:-1], pulled[1:])])  # a quarter of the spacing pull samples at
        self.assertGreaterEqual(float(distance(dense).min()), NEED - 1e-9)
        through = dense[np.abs(dense[:, 0] - 1.0) < 0.02]
        self.assertTrue(len(through) and (np.hypot(through[:, 1] - 0.2, through[:, 2] - 0.2) < 0.12 - NEED + 1e-9).all())
        self.assertLess(length(pulled), 2.0 * math.hypot(1.0, 0.2 * math.sqrt(2.0)) + 0.05)  # taut: near the two straights through the hole's middle

    def test_two_neighbouring_free_voxels_keep_need_between_them(self):
        """The half diagonal a free voxel stands beyond need is what a step between two of them can lose: beside an
        edge (a thin rod) every step between neighbouring free voxels keeps need, and without it some do not."""
        rod = lambda points: np.hypot(np.asarray(points)[:, 0], np.asarray(points)[:, 1])  # noqa: E731
        for reach, holds in ((route.REACH, True), (0.0, False)):
            cells = route.grid([-0.1, -0.1, 0.0], [0.1, 0.1, 0.0], 0.02, rod, 0.043 + reach * 0.02)
            free = [np.array(m) for m in zip(*np.nonzero(cells.free))]
            least = min(float(rod(route.along(cells.lo + 0.02 * p, cells.lo + 0.02 * q, 0.001)).min())
                        for p in free for q in free if 0 < np.abs(p - q).max() <= 1)
            self.assertEqual(least >= 0.043, holds, least)

    def test_a_closed_way_a_buried_end_and_a_box_too_fine_are_refused_by_name(self):
        distance = wall(0.03)  # a hole narrower than the bundle
        ends = (np.array([0.0, 0.0, 0.0]), np.array([2.0, 0.0, 0.0]))
        with self.assertRaisesRegex(route.RouteError, r"^leg 2: no free way joins its ends"):
            route.leg(*ends, distance, distance, NEED, 0.02, 0.3, 2 ** 19, "leg 2")
        with self.assertRaisesRegex(route.RouteError, r"^leg 3: its end \[1, 0, 0\] stands 0 m from an obstacle, under the 0\.04 m"):
            route.leg(ends[0], np.array([1.0, 0.0, 0.0]), distance, distance, NEED, 0.02, 0.3, 2 ** 19, "leg 3")
        with self.assertRaisesRegex(route.RouteError, r"^leg 4: its search box of \[2\.6, 0\.6, 0\.6\] m is \d+ voxels at step 0\.005, over 524288: a step of 0\.0\d+ fits"):
            route.leg(*ends, distance, distance, NEED, 0.005, 0.3, 2 ** 19, "leg 4")
        try:
            route.leg(*ends, distance, distance, NEED, 0.005, 0.3, 2 ** 19, "leg 4")
        except route.RouteError as error:
            fits = float(str(error).split("a step of ")[1].split(" ")[0])
        self.assertLessEqual(int(np.prod(np.ceil(np.array([2.6, 0.6, 0.6]) / fits - 1e-9) + 1)), 2 ** 19)
        with self.assertRaisesRegex(route.RouteError, "its start voxel is not free"):
            route.wavefront(np.zeros((2, 2, 2), dtype=bool), (0, 0, 0), (1, 1, 1))

    def test_a_wavefront_way_is_a_shortest_one(self):
        free = np.ones((9, 9, 1), dtype=bool)
        free[4, 1:, 0] = False  # a wall with a gap at j = 0
        way = route.wavefront(free, (0, 8, 0), (8, 8, 0))
        self.assertEqual((way[0], way[-1], len(way)), ((0, 8, 0), (8, 8, 0), 17))
        self.assertIn((4, 0, 0), way)
        self.assertTrue(all(max(abs(p[i] - q[i]) for i in range(3)) == 1 for p, q in zip(way[:-1], way[1:])))


@unittest.skipIf(np is None, "numpy is not installed")
class FilletTests(unittest.TestCase):
    ZIGZAG = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.3, 0.0], [2.0, 0.3, 0.4], [2.0, 1.5, 0.4]])

    def test_every_arc_is_tangent_and_two_corners_share_a_segment(self):
        """fillet-rule. Mutant H2 (arcs not tangent): the first chord of an arc leaves its segment at more than half a
        step of the arc. Two corners on the 0.3 segment shrink until their tangents share it."""
        made = route.fillet(self.ZIGZAG, None, 0.01, 0.2)
        lengths, unit, turn = route._turns(self.ZIGZAG)
        self.assertTrue((made.t[:-1] + made.t[1:] <= lengths[1:-1] + 1e-12).all())
        self.assertAlmostEqual(float(made.t[0] + made.t[1]), 0.3, places=12)
        self.assertAlmostEqual(float(made.t[0] / made.t[1]), min(0.8, 0.3) / min(0.3, float(lengths[2])), places=12)  # in proportion to what each had alone
        for c in range(3):
            arc = made.curve[made.owner == c]
            steps = max(2, math.ceil(turn[c] * route.ARC))
            self.assertEqual(len(arc), steps + (c != 1))  # arcs 0 and 1 meet on the shared segment: the point where they meet is listed once, as arc 0's
            for chord, tangent in ((arc[1] - arc[0], unit[c]), (arc[-1] - arc[-2], unit[c + 1]))[c == 1:]:
                self.assertAlmostEqual(math.acos(min(1.0, float(chord @ tangent) / float(np.linalg.norm(chord)))), turn[c] / steps / 2.0, places=9)
            self.assertAlmostEqual(float(np.linalg.norm(arc[-1] - self.ZIGZAG[c + 1])), float(made.t[c]), places=12)
            self.assertAlmostEqual(float(made.radii[c]), float(made.t[c] / math.tan(turn[c] / 2.0)), places=12)

    def test_the_leads_stay_straight(self):
        """Mutant H1 (lead ignored): the first corner's tangent takes the whole first segment and the bend starts at
        the ferrule."""
        made = route.fillet(np.array([[0.0, 0.0, 0.0], [0.3, 0.0, 0.0], [0.3, 2.0, 0.0], [0.3, 2.0, 0.5]]), None, 0.01, 0.2)
        self.assertAlmostEqual(float(made.t[0]), 0.1, places=12)
        self.assertAlmostEqual(float(made.t[1]), 0.3, places=12)
        self.assertAlmostEqual(float(np.linalg.norm(made.curve[1] - made.curve[0])), 0.2, places=12)
        self.assertAlmostEqual(float(np.linalg.norm(made.curve[-1] - made.curve[-2])), 0.2, places=12)

    def test_a_kept_straight_stays_in_the_middle_of_a_centred_segment(self):
        points = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.5, 0.0], [3.0, 0.5, 1.0]])
        made = route.fillet(points, None, 0.01, 0.0, keep=[0.0, 0.1, 0.0], centred=[False, True, False])
        self.assertAlmostEqual(float(made.t[0]), 0.2, places=12)
        self.assertAlmostEqual(float(made.t[1]), 0.2, places=12)

    def test_a_corner_that_wraps_an_obstacle_gets_the_radius_its_room_allows(self):
        """Mutant H3 (the room cap off: radius by segments only): the arc cuts through the ball."""
        distance = ball([-0.25, 0.25, 0.0], 0.17)
        points = np.array([[-1.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
        room = room_of(distance, 0.05)
        made = route.fillet(points, room, 0.05, 0.0)
        radius, t = float(made.radii[0]), float(made.t[0])
        depth = 1.0 - math.cos(math.pi / 4.0)
        measured = min(room(points[1] - np.array([1.0, 0.0, 0.0]) * t, points[1]), room(points[1], points[1] + np.array([0.0, 1.0, 0.0]) * t))
        self.assertLessEqual(radius * depth, measured + 1e-12)
        self.assertGreater(radius, 0.03 / depth)  # more than the room at the segments' nearest points allows: the room is measured along the tangent segments only
        self.assertLess(radius, 0.25)
        arc = made.curve[made.owner == 0]
        self.assertGreaterEqual(float(distance(np.vstack([route.along(p, q, 0.001) for p, q in zip(arc[:-1], arc[1:])])).min()), 0.05)
        grown = route.arcs(points, np.array([t * 1.05]))[0]  # the largest: 5 percent more breaks the rule
        t2 = t * 1.05
        self.assertGreater(t2 / math.tan(math.pi / 4.0) * depth, min(room(points[1] - np.array([1.0, 0.0, 0.0]) * t2, points[1]), room(points[1], points[1] + np.array([0.0, 1.0, 0.0]) * t2)))
        self.assertEqual(len(grown), len(made.curve))
        free = route.fillet(points, None, 0.05, 0.0)
        self.assertAlmostEqual(float(free.radii[0]), 1.0, places=12)
        self.assertLess(float(distance(free.curve).min()), 0.0)
        self.assertGreaterEqual(route.verify(made.curve, distance, 0.05, 0.0, 0.002), 0.05)
        with self.assertRaisesRegex(route.RouteError, r"^the hose stands -0\.\d+ m from an obstacle at \[-0\.\d+, 0\.\d+, 0\], under the 0\.05 m"):
            route.verify(free.curve, distance, 0.05, 0.0, 0.002)

    def test_a_corner_under_the_floor_is_refused_by_name(self):
        with self.assertRaisesRegex(route.RouteError, r"^corner 1 at \[1, 0, 0\] turns 90\.0 degrees and gets a bend of radius 0\.15 m, under the floor 0\.5"):
            route.fillet(self.ZIGZAG, None, 0.5, 0.2)
        with self.assertRaisesRegex(route.RouteError, r"^corner 1 at \[0, 0, 0\] turns 90\.0 degrees and gets a bend of radius 0\.00\d+ m, under the floor 0\.05"):
            route.fillet(np.array([[-1.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 1.0, 0.0]]), room_of(ball([-0.05, 0.05, 0.0], 0.02), 0.05), 0.05, 0.0)  # a ball in the corner

    def test_the_floor_is_the_innermost_hose_s(self):
        """Mutant H8 (the floor taken at the centre line): the innermost of three hoses bends tighter than bend
        outside diameters."""
        sizes = route.bundle(3, 0.014, 0.0, 0.01, 4.0)
        self.assertAlmostEqual(sizes["spread"], 0.0364, places=12)
        self.assertAlmostEqual(sizes["floor"] - sizes["spread"], 4.0 * 0.028, places=12)
        self.assertAlmostEqual(sizes["need"], 0.0364 + 0.014 + 0.01, places=12)
        self.assertAlmostEqual(sizes["width"], 2 * 0.0364 + 0.028, places=12)
        self.assertAlmostEqual(sizes["lead"], 5 * 0.014 + 1.5 * 0.028, places=12)
        self.assertEqual(route.bundle(1, 0.01, 0.0, 0.0, 4.0)["floor"], 0.08)

    def test_a_span_sags_by_no_more_than_half_its_room(self):
        """ruling hose-slack-and-skinned. Mutant S1 (the sag not bounded by the room): the span hangs into the floor
        under it."""
        ground = lambda points: np.asarray(points, dtype=np.float64)[:, 2]  # noqa: E731
        span = np.array([[0.0, 0.0, 0.1], [1.0, 0.0, 0.1]])
        hung, drop = route.sag(span, 0.1, room_of(ground, 0.05))
        self.assertAlmostEqual(drop, 0.025, places=12)
        self.assertTrue(np.allclose(hung[1], [0.5, 0.0, 0.075]))
        made = route.fillet(np.vstack([[[0.0, 0.0, 0.5]], hung, [[1.0, 0.0, 0.5]]]), room_of(ground, 0.05), 0.01, 0.1)
        self.assertGreaterEqual(route.verify(made.curve, ground, 0.05, 0.1, 0.002), 0.05)
        self.assertGreater(float(made.radii[1]), 1.0)  # a gentle arc, not a kink
        high, drop = route.sag(span + [0.0, 0.0, 1.0], 0.1, room_of(ground, 0.05))
        self.assertEqual((drop, len(high)), (0.1, 3))
        self.assertEqual(route.sag(np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 1.0]]), 0.1, None)[1], 0.0)  # a vertical span does not sag
        self.assertEqual(route.sag(span, 0.0, None)[1], 0.0)
        leaning, drop = route.sag(np.array([[0.0, 0.0, 1.0], [1.0, 0.0, 2.0]]), 0.1, None)  # across the span, by how far it runs from vertical
        self.assertAlmostEqual(drop, 0.1 * math.sqrt(0.5), places=12)
        self.assertAlmostEqual(float((leaning[1] - [0.5, 0.0, 1.5]) @ [1.0, 0.0, 1.0]), 0.0, places=12)
        self.assertEqual(route.sag(np.array([[0.0, 0.0, 1.0], [0.5, 0.0, 1.0]]), 0.1, None)[1], 0.0)  # too short for the drop


@unittest.skipIf(np is None, "numpy is not installed")
class FrameTests(unittest.TestCase):
    @staticmethod
    def reference(curve, tangent, up):
        """The double reflection method as Wang et al. 2008 state it, a point at a time."""
        ups = [up]
        for i in range(len(curve) - 1):
            v1 = [curve[i + 1][k] - curve[i][k] for k in range(3)]
            c1 = sum(v * v for v in v1)
            dot = lambda a, b: sum(x * y for x, y in zip(a, b))  # noqa: E731
            r_left = [ups[-1][k] - 2.0 / c1 * dot(v1, ups[-1]) * v1[k] for k in range(3)]
            t_left = [tangent[i][k] - 2.0 / c1 * dot(v1, tangent[i]) * v1[k] for k in range(3)]
            v2 = [tangent[i + 1][k] - t_left[k] for k in range(3)]
            c2 = dot(v2, v2)
            ups.append([r_left[k] - 2.0 / c2 * dot(v2, r_left) * v2[k] for k in range(3)])
        return np.array(ups)

    @staticmethod
    def tangents(curve):
        steps = np.diff(curve, axis=0)
        steps /= np.linalg.norm(steps, axis=1)[:, None]
        tangent = np.vstack([steps[:1], steps[:-1] + steps[1:], steps[-1:]])
        return tangent / np.linalg.norm(tangent, axis=1)[:, None]

    def test_ups_are_rotation_minimising(self):
        """frames-rmf. Mutant H7 (Frenet frames for ups): on a planar S the up leaves the plane's normal."""
        s = np.linspace(0.0, 2.0 * math.pi, 200)
        planar = np.stack([s, np.sin(s), np.zeros_like(s)], axis=1)
        ups = route.frames(planar, [0.0, 0.0, 1.0])
        self.assertLess(float(np.abs(ups - [0.0, 0.0, 1.0]).max()), 1e-12)
        helix = np.stack([np.cos(s * 2.0), np.sin(s * 2.0), 0.3 * s], axis=1)
        ups, tangent = route.frames(helix, [0.0, 0.0, 1.0]), self.tangents(helix)
        self.assertLess(float(np.abs(np.einsum("ij,ij->i", ups, tangent)).max()), 1e-12)
        self.assertLess(float(np.abs(np.linalg.norm(ups, axis=1) - 1.0).max()), 1e-12)
        first = np.array([0.0, 0.0, 1.0]) - tangent[0] * tangent[0][2]
        self.assertLess(float(np.abs(ups - self.reference(helix.tolist(), tangent.tolist(), (first / np.linalg.norm(first)).tolist())).max()), 1e-9)
        with self.assertRaisesRegex(route.RouteError, "runs along the curve's first tangent"):
            route.frames(planar, planar[1] - planar[0])


    def test_a_short_straight_between_two_arcs_is_dropped(self):
        curve = np.array([[0.0, 0, 0], [1.0, 0, 0], [1.0 + 1e-6, 0, 0], [2.0, 1, 0], [2.0, 1 + 1e-6, 0]])
        self.assertEqual(route.thinned(curve, 1e-3).tolist(), curve[[0, 1, 4]].tolist())  # the ends stay, the last in place of a point beside it
        self.assertEqual(route.thinned(curve, 1e-9).tolist(), curve.tolist())
        self.assertEqual(route.thinned(curve[:2], 10.0).tolist(), curve[:2].tolist())


@unittest.skipIf(np is None, "numpy is not installed")
class JointTests(unittest.TestCase):
    P = np.array([[0.5, 0.0, 1.0], [0.2, 0.0, 0.0], [0.5, 0.0, -1.0]])  # through a point on the x axis
    AXIS = (np.zeros(3), np.array([1.0, 0.0, 0.0]))
    SIZES = {"need": 0.05, "floor": 0.05, "lead": 0.1, "spacing": 0.01}

    def test_a_polyline_through_the_axis_keeps_its_length_at_every_roll(self):
        """joint-passage."""
        rolls = route.rolls_of(-120.0, 10.0, 5.0)
        self.assertEqual((len(rolls), rolls[0], rolls[-2], rolls[-1]), (27, -120.0, 5.0, 10.0))
        self.assertEqual(route.rolls_of(0.0, 12.0, 5.0), [0.0, 5.0, 10.0, 12.0])
        for roll in rolls:
            posed = np.vstack([self.P[:2], route.turned(self.P[2:], *self.AXIS, roll)])
            self.assertAlmostEqual(length(posed), length(self.P), places=12)
        self.assertTrue(np.allclose(route.turned(np.array([[0.3, 1.0, 0.0]]), *self.AXIS, 90.0), [[0.3, 0.0, 1.0]]))  # right-handed about +x
        t = route.fillet(self.P, None, 0.05, 0.1).t
        found = route.passes(self.P, t, 1, *self.AXIS, rolls, 0.0, nothing, nothing, **self.SIZES)
        self.assertEqual((found["rolls"], found["least"]), (27, 10.0))
        self.assertGreater(found["lengthChange"], 0.01)  # the bend at the pin is what changes: each roll's is the largest arc its segments give
        self.assertLess(found["lengthChange"], length(self.P) * (1.0 - math.pi / 4.0) * 2.0)  # no more than every corner's shortcut

    def test_a_hairpin_roll_is_refused_by_name(self):
        t = route.fillet(self.P, None, 0.05, 0.1).t
        with self.assertRaisesRegex(route.RouteError, r"^roll 180: the bend at the pin turns 180\.0 degrees and gets radius \S+e-\d+ m, under the floor 0\.05"):
            route.passes(self.P, t, 1, *self.AXIS, [0.0, 90.0, 180.0], 0.0, nothing, nothing, **self.SIZES)

    def test_each_side_is_measured_against_the_other_where_the_roll_puts_it(self):
        """Mutants H5 (the child's obstacles not turned with the roll) and H6 (the range checked at its ends only): a
        part of the child that the roll carries into the parent's side of the hose, between the ends of the range."""
        middle = (self.P[0] + self.P[1]) / 2.0
        child = ball(route.turned(middle[None], *self.AXIS, -45.0)[0], 0.05)  # where it stands at roll 0
        t = route.fillet(self.P, None, 0.05, 0.1).t
        for ends in ([-90.0, 90.0], [0.0]):
            self.assertEqual(route.passes(self.P, t, 1, *self.AXIS, ends, 0.0, nothing, child, **self.SIZES)["rolls"], len(ends))
        with self.assertRaisesRegex(route.RouteError, r"^roll 35: the hose's parent's side stands 0\.0\d+ m from the parts on the other side of the pin, under the 0\.05 m"):
            route.passes(self.P, t, 1, *self.AXIS, route.rolls_of(-90.0, 90.0, 5.0), 0.0, nothing, child, **self.SIZES)
        seen = []
        route.passes(self.P, t, 1, *self.AXIS, [30.0], 10.0, nothing, lambda points: seen.append(np.array(points)) or nothing(points), **self.SIZES)
        line = (self.P[1] - self.P[0]) / np.linalg.norm(self.P[1] - self.P[0])
        on = [points for points in seen if len(points) > 3 and np.abs(np.cross(route.turned(points, *self.AXIS, 20.0) - self.P[0], line)).max() < 1e-12]
        self.assertTrue(on)  # the parent's side was read turned back by roll - current: turned forward again it lies on its own segment
        self.assertTrue(all(np.abs(np.cross(points - self.P[0], line)).max() > 0.01 for points in on))
        parent = ball(route.turned(((self.P[1] + self.P[2]) / 2.0)[None], *self.AXIS, 45.0)[0], 0.05)  # a part of the parent the child's side swings into
        with self.assertRaisesRegex(route.RouteError, r"^roll 35: the hose's child's side stands"):
            route.passes(self.P, t, 1, *self.AXIS, route.rolls_of(-90.0, 90.0, 5.0), 0.0, parent, nothing, **self.SIZES)


if __name__ == "__main__":
    unittest.main()
