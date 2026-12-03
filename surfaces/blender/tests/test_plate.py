"""Hard plate tests. No Blender: brokkr_kitbash/plate.py against solids with known corners and against the three mech
tracks' own builders (fixtures/plates_*.json: each a table and the truth its branch's builder made in Blender 5.3).

Run: python3 -m unittest discover -s surfaces/blender/tests -v     (needs numpy; skipped without it)

The truth is float32 (mathutils and Blender meshes) and plate.py is float64; KNOWN lists every fixture plate where
that, a corner the branch's builder lost, or a tie Blender's mesh order decided keeps the two apart, with what it
is held to instead, and EVENT every one whose bolts or panel corners the inset's edge event changes.
"""
from __future__ import annotations

import copy
import hashlib
import importlib
import inspect
import json
import math
import random
import sys
import types
import unittest
import warnings
from pathlib import Path
from unittest import mock

SURFACE = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

if np is not None:
    package = types.ModuleType("brokkr_kitbash_plates")       # the package's own __init__ wants bpy
    package.__path__ = [str(SURFACE / "brokkr_kitbash")]
    sys.modules["brokkr_kitbash_plates"] = package
    plate = importlib.import_module("brokkr_kitbash_plates.plate")
    core = importlib.import_module("brokkr_kitbash_plates.core")

BOX = [{"at": [1, 0, 0], "normal": [1, 0, 0]}, {"at": [-1, 0, 0], "normal": [-1, 0, 0]}, {"at": [0, 1, 0], "normal": [0, 1, 0]},
       {"at": [0, -1, 0], "normal": [0, -1, 0]}, {"at": [0, 0, 1], "normal": [0, 0, 1]}, {"through": [[0, 0, -1], [1, 0, -1], [0, 1, -1]], "out": [0, 0, -1]}]
CLAD = {"mat": "olive_light", "min_area": 0.2, "lifts": [0.04, 0.07], "inset": 0.075, "gap": 0.045, "split": 0.8, "seed": 5}
SLAB = {"at": [0.5, 1.0, 0.0], "normal": [0.06, 1, 0.05], "outline": {"w": 0.8, "h": 1.2, "clip": 0.1}, "thick": 0.2}


def doc(*rows):
    return {"schema": "brokkr.plates.v0", "plates": [copy.deepcopy(r) for r in rows]}


def row(name="p", **more):
    out = {"name": name, "mat": "olive"}
    out.update(copy.deepcopy(more))
    if not any(k in out for k in ("faces", "slab", "sections", "points")):
        out["faces"] = copy.deepcopy(BOX)
    return out


def volume(mesh):
    V, faces = mesh
    return sum(float(np.dot(V[f[0]], np.cross(V[f[i]], V[f[i + 1]]))) for f in faces for i in range(1, len(f) - 1)) / 6


def apart(a, b):
    """How far two point sets stand from each other: the farthest any point of one is from the other's nearest."""
    a, b = np.asarray(a, dtype=float).reshape(-1, 3), np.asarray(b, dtype=float).reshape(-1, 3)
    if not len(a) or not len(b):
        return 0.0 if len(a) == len(b) else math.inf
    d = np.linalg.norm(a[:, None, :] - b[None, :, :], axis=2)
    return float(max(d.min(axis=1).max(), d.min(axis=0).max()))


def fixture(mech):
    return json.loads((FIXTURES / f"plates_{mech}.json").read_text(encoding="utf-8"))


def across(mesh):
    """A mesh mirrored across x = 0, each face wound the other way from where it started."""
    return mesh[0] * (-1, 1, 1), [face[:1] + face[:0:-1] for face in mesh[1]]


def rings(panels):
    """Every panel's three rings (under the facet, under the rim, the rim), each flat in its own plane as (n, 2)."""
    V, faces = panels
    at = 0
    while at < len(faces):
        n = len(faces[at])
        cap = V[faces[at + 1]]
        normal = np.cross(cap - cap.mean(axis=0), np.roll(cap, -1, axis=0) - cap.mean(axis=0)).sum(axis=0)
        x, y = plate._stand(normal / np.linalg.norm(normal))
        low = min(faces[at])
        yield [np.column_stack((V[low + k * n:low + (k + 1) * n] @ x, V[low + k * n:low + (k + 1) * n] @ y)) for k in range(3)]
        at += 2 + 2 * n


def corner_move(ring, c):
    """(ring, clamped): every corner moved along its miter by c, at most c / MITER, and whether any met that limit:
    the inset before any edge is dropped."""
    ring = np.asarray(ring, dtype=np.float64)
    out, clamped = np.empty_like(ring), False
    for i in range(len(ring)):
        p0, p1, p2 = ring[i - 1], ring[i], ring[(i + 1) % len(ring)]
        e0, e1 = (p1 - p0) / np.linalg.norm(p1 - p0), (p2 - p1) / np.linalg.norm(p2 - p1)
        n0, n1 = np.array([-e0[1], e0[0]]), np.array([-e1[1], e1[0]])
        miter = (n0 + n1) / np.linalg.norm(n0 + n1)
        clamped = clamped or float(miter @ n0) < plate.MITER
        out[i] = p1 + miter * (c / max(float(miter @ n0), plate.MITER))
    return out, clamped


def depths(points, ring):
    """How far each point stands inside each edge's line of a counter-clockwise ring: (points, edges)."""
    ring = np.asarray(ring, dtype=np.float64)
    edges = np.roll(ring, -1, axis=0) - ring
    lefts = np.column_stack((-edges[:, 1], edges[:, 0])) / np.linalg.norm(edges, axis=1)[:, None]
    return np.einsum("pek,ek->pe", np.asarray(points, dtype=np.float64)[:, None, :] - ring[None, :, :], lefts)


def half_planes(ring, c):
    """What is left of a convex counter-clockwise ring c inside every edge's line: a square around the ring clipped
    by each edge's half-plane moved in by c. Empty, shape (0, 2), where nothing is."""
    ring = np.asarray(ring, dtype=np.float64)
    (x0, y0), (x1, y1) = ring.min(axis=0) - 1, ring.max(axis=0) + 1
    poly = [np.array(p) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    for k in range(len(ring)):
        edge = ring[(k + 1) % len(ring)] - ring[k]
        left = np.array([-edge[1], edge[0]]) / np.linalg.norm(edge)
        deep = [float((p - ring[k]) @ left) - c for p in poly]
        kept = []
        for i, p in enumerate(poly):
            j = (i + 1) % len(poly)
            if deep[i] >= 0:
                kept.append(p)
            if (deep[i] > 0) != (deep[j] > 0) and deep[i] != deep[j]:
                kept.append(p + (poly[j] - p) * (deep[i] / (deep[i] - deep[j])))
        poly = kept
        if len(poly) < 3:
            return np.zeros((0, 2))
    return np.array(poly)


def clear(points, ring):
    """How far the nearest edge of a ring (the segment, not its line) stands from each point."""
    ring, points = np.asarray(ring, dtype=np.float64), np.asarray(points, dtype=np.float64)
    a, edge = ring[None, :, :], (np.roll(ring, -1, axis=0) - ring)[None, :, :]
    along = np.clip(((points[:, None, :] - a) * edge).sum(axis=2) / (edge * edge).sum(axis=2), 0, 1)
    return np.linalg.norm(points[:, None, :] - a - edge * along[:, :, None], axis=2).min(axis=1)


def within(point, ring):
    """Whether a point stands inside a ring, convex or not: a ray to +x crosses its edges an odd number of times."""
    a, b = np.asarray(ring, dtype=np.float64), np.roll(np.asarray(ring, dtype=np.float64), -1, axis=0)
    over = (a[:, 1] > point[1]) != (b[:, 1] > point[1])
    return bool(np.sum(a[over, 0] + (point[1] - a[over, 1]) * (b[over, 0] - a[over, 0]) / (b[over, 1] - a[over, 1]) > point[0]) % 2)


def blade_top(tip, length, rear):
    """A blade's outline: its tip at the origin `tip` degrees wide, widest at 0.7 of its length, `rear` across its far end."""
    half = math.tan(math.radians(tip / 2)) * 0.7 * length
    return [(0, 0), (0.7 * length, -half), (length, -rear / 2), (length, rear / 2), (0.7 * length, half)]


def blade(tip, length, rear, inset=0.11, bolt_r=0.03):
    """A blade plate 0.4 thick on blade_top, clad on top."""
    clad = {"mat": "c", "facets": [{"n": [0, 0, 1], "cos": 0.6}], "min_area": 0.01, "lifts": [0.045, 0.075], "inset": inset, "gap": 0.05, "split": 99, "seed": 1, "bolt_r": bolt_r}
    return doc(row("Fin", clad=clad, points=[[x, y, z] for z in (0, 0.4) for x, y in blade_top(tip, length, rear)]))


def followed(made, ring, c):
    """Whether a ring is its outline moved in by c, edges dropped or not: it stands inside the outline and does not
    cross, c clear of every edge of it, and each of its edges runs along one of the outline's, c inside that edge's
    line, in the outline's order."""
    made, ring = np.asarray(made, dtype=np.float64), np.asarray(ring, dtype=np.float64)
    if not all(within(p, ring) for p in made) or plate._crosses(made) or float(clear(made, ring).min()) < c - 1e-9:
        return False
    ways = [(np.roll(r, -1, axis=0) - r) / np.linalg.norm(np.roll(r, -1, axis=0) - r, axis=1)[:, None] for r in (made, ring)]
    along = [[j for j in range(len(ring)) if ways[0][i] @ ways[1][j] > 1 - 1e-9 and abs(float((made[i] - ring[j]) @ (-ways[1][j][1], ways[1][j][0])) - c) < 1e-9]
             for i in range(len(made))]
    took = []
    for found in along:                                           # of two outline edges on one line, the next one round
        if not found:
            return False
        took.append(next((j for j in found if took and j > took[-1]), found[0]))
    return sum(took[i] < took[i - 1] for i in range(len(took))) == 1


def sheet(top, inset=0.11, bolt_r=0.03):
    """A sheet 0.3 thick under `top`, its top facets clad: points that stand a little off one plane make top facets
    within MERGE of each other, which the hull makes one facet that need not be convex."""
    clad = {"mat": "c", "facets": [{"n": [0, 0, 1], "cos": 0.6}], "min_area": 0.01, "lifts": [0.045, 0.075], "inset": inset, "gap": 0.05, "split": 99, "seed": 1, "bolt_r": bolt_r}
    return doc(row("Fin", clad=clad, points=[list(p) for p in top] + [[x, y, z - 0.3] for x, y, z in top]))


def turns(ring):
    """Each corner's turn (the cross product of the unit edges into and out of it): over 0 is a left turn."""
    ring = np.asarray(ring, dtype=np.float64)
    edges = np.roll(ring, -1, axis=0) - ring
    edges = edges / np.linalg.norm(edges, axis=1)[:, None]
    before = np.roll(edges, 1, axis=0)
    return before[:, 0] * edges[:, 1] - before[:, 1] * edges[:, 0]


def apart2(a, b):
    """apart, for rings in a plane; an empty ring stands nowhere near one that is not."""
    return apart(np.column_stack((a, np.zeros(len(a)))), np.column_stack((b, np.zeros(len(b)))))


def sides(mech):
    """Every row of a fixture as a one-sided row alone, at each side, with the seed build draws that side from:
    (side, row name, table of that one row)."""
    for one in fixture(mech)["table"]["plates"]:
        for side in (1, -1):
            alone = dict(one, sides="one")
            if one.get("clad") and isinstance(one["clad"]["seed"], list):
                alone["clad"] = dict(one["clad"], seed=one["clad"]["seed"][0 if side > 0 else 1])
            yield side, one["name"], {"schema": "brokkr.plates.v0", "plates": [alone]}


@unittest.skipIf(np is None, "numpy is not installed")
class InsetTests(unittest.TestCase):
    """plate.inset2d, the one inset of every ring. Kills: the half-planes left out (the corner move returned whatever
    its edges do); the forwards test read off the corners held at MITER and not off where the lines cross; the turn
    test of the held corners removed; a ring that is not convex given to the half-planes; a right turn of a rounding
    read as not convex; a half-plane left out; the ring of under three corners or of corners TIE apart returned."""

    def test_a_short_edge_is_dropped_and_its_neighbours_meet(self):
        ring = [[0, 0], [4, 0], [4, 3], [2.1, 4], [1.9, 4]]            # the top edge is 0.2 long
        made = plate.inset2d(ring, 0.5)
        self.assertEqual(len(made), 4)
        self.assertLess(apart2(made, half_planes(ring, 0.5)), 1e-12)
        self.assertGreater(float(depths(made, ring).min()), 0.5 - 1e-12)
        self.assertEqual(len(plate.inset2d(ring, 0.05)), 5)

    def test_nothing_left_is_an_empty_ring(self):
        cases = (([[0, 0], [3, 0], [3, 1], [0, 1]], 0.5), ([[0, 0], [3, 0], [3, 1], [0, 1]], 0.6), ([[0, 0], [4, 0], [0, 3]], 1.01), ([[0, 0], [1, 0], [1, 1], [0, 1]], 0.7),
                 ([[2, 0], [0, 1], [0, 0]], 0.5))                       # its sharp corner is clamped: two edges are left that run forwards
        with warnings.catch_warnings():
            warnings.simplefilter("error")                             # the long sides of the rectangle never meet
            for ring, c in cases:
                self.assertEqual(plate.inset2d(ring, c).shape, (0, 2))
                self.assertEqual(half_planes(ring, c + 1e-9).shape, (0, 2))
        self.assertEqual(len(plate.inset2d([[0, 0], [4, 0], [0, 3]], 0.99)), 3)             # the triangle's inradius is 1

    def test_a_ring_with_room_is_the_corner_move_to_the_byte(self):
        hexagon = [[math.cos(k * math.pi / 3), math.sin(k * math.pi / 3)] for k in range(6)]
        for ring, c in ((hexagon, 0.2), ([[0, 0], [4, 0], [4, 3], [2.1, 4], [1.9, 4]], 0.05), ([[0, 0], [5, 0], [0, 1]], 0.1)):
            self.assertEqual(plate.inset2d(ring, c).tobytes(), corner_move(ring, c)[0].tobytes())
        self.assertTrue(corner_move([[0, 0], [5, 0], [0, 1]], 0.1)[1])                        # its sharp corner is clamped

    def test_a_sharp_corner_held_back_is_no_way_out_of_the_outline(self):
        sliver = [[11, 1], [12, 1], [6, 3], [4, 3], [6, 2]]            # two corners sharp: an edge goes at 0.3, all of it at 0.5
        kite = [[4, 1], [7, 0], [3, 2], [0, 3]]                        # held at MITER every edge runs forwards, and two corners stand outside
        wedge = [[0, 1], [6, 1], [7, 3], [3, 2]]                       # every edge runs forwards where the lines cross; held, the ring turns right
        for ring, c, corners in ((sliver, 0.3, 4), (sliver, 0.5, 0), (kite, 0.5, 0), (wedge, 0.5, 4)):
            made = plate.inset2d(ring, c)
            self.assertEqual(len(made), corners)
            self.assertLess(apart2(made, half_planes(ring, c)), 1e-12)
        self.assertLess(float(depths(corner_move(kite, 0.5)[0], kite).min()), -0.05)
        self.assertLess(float(turns(corner_move(wedge, 0.5)[0]).min()), 0)

    def test_every_inset_of_a_convex_ring_stands_inside_it(self):
        draw, rings_, held, dropped, empty = random.Random(7), 0, 0, 0, 0
        while rings_ < 3000:
            at = sorted(draw.uniform(0, 2 * math.pi) for _ in range(draw.choice((3, 4, 5, 6, 7))))
            wide, tall = draw.uniform(0.15, 2.0), draw.uniform(0.02, 0.5)
            ring = np.array([[wide * math.cos(u), tall * math.sin(u)] for u in at])
            if float(np.linalg.norm(np.roll(ring, -1, axis=0) - ring, axis=1).min()) < 0.005 or float(turns(ring).min()) < 1e-4:
                continue
            c, rings_ = draw.choice((0.01, 0.03, 0.1, 0.25)), rings_ + 1
            made, (moved, clamped) = plate.inset2d(ring, c), corner_move(ring, c)
            if made.tobytes() == moved.tobytes():
                held += clamped
                self.assertGreater(float(depths(made, ring).min()), 0)
                self.assertGreater(float(turns(made).min()), 0)
                self.assertLess(apart2(made, half_planes(ring, c)), 1e-12 if not clamped else math.inf)
            else:
                dropped, empty = dropped + (len(made) > 0), empty + (not len(made))
                self.assertLess(apart2(made, half_planes(ring, c)), 1e-12)
        self.assertEqual((held, dropped, empty), HELD)

    def test_an_outline_that_is_not_convex_is_followed_in(self):
        tab = [[0, 0], [4, 0], [4, 2], [2.2, 2], [2.2, 2.8], [1.8, 2.8], [1.8, 2], [0, 2]]   # a tab 0.4 wide on a 4 by 2 body
        for c in (0.05, 0.15, 0.1999):
            made = plate.inset2d(tab, c)
            self.assertEqual(made.tobytes(), corner_move(tab, c)[0].tobytes())
            self.assertTrue(followed(made, tab, c))
        arm = [[0, 0], [4, 0], [4, 2], [0.4, 2], [0.4, 5], [0, 5]]                           # an arm 0.4 wide up the body's left side
        self.assertEqual(len(plate.inset2d(arm, 0.1999)), 6)
        for outline in (tab, arm):                              # the tab's end runs out at 0.2: its sides face each other and go, the body's top is one edge again
            for c in (0.2001, 0.25, 0.9):
                made = plate.inset2d(outline, c)
                self.assertLess(apart2(made, [[c, c], [4 - c, c], [4 - c, 2 - c], [c, 2 - c]]), 1e-12)
                self.assertTrue(len(made) == 4 and followed(made, outline, c))
            self.assertEqual(plate.inset2d(outline, 1.0001).shape, (0, 2))
        barb = [[0, 0], [6, 0], [2, 0.5], [0, 2]]              # a sharp tip whose upper edge ends at a corner turning right
        self.assertEqual(plate.inset2d(barb, 0.2).tobytes(), corner_move(barb, 0.2)[0].tobytes())
        made = plate.inset2d(barb, 0.3)                         # that edge has run out: its two neighbours bound a triangle
        self.assertLess(apart2(made, half_planes([[0, 0], [8 / 3, 0], [0, 2]], 0.3)), 1e-12)
        self.assertTrue(len(made) == 3 and followed(made, barb, 0.3))
        straight = [[0, 0], [3 * 0.3, 3 * 0.3 * 0.3], [3, 3 * 0.3], [3, 3 * 0.3 + 0.2], [0, 1]]   # its second point is on a straight run
        self.assertTrue(-1e-12 < float(turns(straight)[1]) < 0)                 # and turns right by a rounding: no corner that can reach an edge
        made = plate.inset2d(straight, 0.15)                    # its short edge runs out; the point on the run stays a point on the run
        self.assertTrue(len(made) == 4 and followed(made, straight, 0.15))
        self.assertLess(apart2(made[[0, 2, 3]], half_planes(straight, 0.15)), 1e-12)

    def test_an_outline_that_would_meet_itself_is_refused_at_half_its_neck(self):
        neck = [[0, 0], [2, 0], [2, 0.9], [4, 0.9], [4, 0], [6, 0], [6, 2], [4, 2], [4, 1.1], [2, 1.1], [2, 2], [0, 2]]   # two lobes, a neck 0.2 wide
        for c in (0.05, 0.0999):
            made = plate.inset2d(neck, c)
            self.assertEqual(made.tobytes(), corner_move(neck, c)[0].tobytes())
            self.assertTrue(followed(made, neck, c))
        for c in (0.1001, 0.15, 0.3):
            with self.assertRaises(plate.NotSimple) as caught:
                plate.inset2d(neck, c)
            self.assertEqual(str(caught.exception), f"moved in {c}, the outline meets itself: the corner of the edges from points 1 and 2 reaches the edge from point 8")
        hook = [[0, -2], [3, -2], [3, 5], [0, 5], [0, 2.2], [2, 1.5], [0, 0.8]]             # a corner turning right, 1 from the far side
        reach = 1 / (1 + math.hypot(2, 0.7) / 0.7)                                         # it moves in 3.03 for the far side's 1: they meet at 0.2483
        self.assertTrue(followed(plate.inset2d(hook, reach - 1e-4), hook, reach - 1e-4))
        self.assertRaises(plate.NotSimple, plate.inset2d, hook, reach + 1e-4)

    def test_a_held_corner_steps_to_the_crossing_where_the_ring_first_loses_an_edge(self):
        """The step kitbash.md states: c / MITER from the outline's corner while every edge has length, c over the sine
        of half the corner from there on, and never out of the outline."""
        top, sine = blade_top(10.5, 2.43, 0.2), math.sin(math.radians(10.5 / 2))
        for c, corners, tip in ((0.05, 5, 0.05 / plate.MITER), (0.108, 5, 0.108 / plate.MITER), (0.109, 4, 0.109 / sine), (0.15, 4, 0.15 / sine)):
            made = plate.inset2d(top, c)
            self.assertEqual(len(made), corners)
            self.assertLess(abs(float(np.linalg.norm(made, axis=1).min()) - tip), 1e-12)
            self.assertGreater(float(depths(made, top).min()), 0)

    def test_every_inset_of_the_fixtures_is_what_the_half_planes_leave(self):
        inset, calls = plate.inset2d, []

        def spy(ring, c):
            calls.append((np.array(ring, dtype=np.float64), c, inset(ring, c)))
            return calls[-1][2]
        with mock.patch.object(plate, "inset2d", spy):
            for mech in ("bastion", "paladin", "raptor"):
                for side in (1, -1):
                    plate.build(fixture(mech)["table"], side)
        reflex = held = dropped = empty = 0
        for ring, c, made in calls:
            moved, clamped = corner_move(ring, c)
            if float(turns(ring).min()) <= 0:                         # a slab's outline need not be convex: every corner moved, c clear of every edge
                reflex += 1
                self.assertEqual(made.tobytes(), moved.tobytes())
                self.assertFalse(clamped)
                self.assertGreater(float(clear(made, ring).min()), c - 1e-12)
                self.assertTrue(all(within(p, ring) for p in made) and not plate._crosses(made))
                self.assertGreater(float((turns(made) * turns(ring)).min()), 0)
                continue
            if len(made):
                self.assertGreater(float(depths(made, ring).min()), 0)          # it stands inside its outline
                self.assertGreater(float(turns(made).min()), 0)
            if clamped and made.tobytes() == moved.tobytes():
                held += 1                                                       # a sharp corner held at MITER: inside, turning left, not the half-planes
                continue
            self.assertLess(apart2(made, half_planes(ring, c)), 1e-12)
            dropped, empty = dropped + (0 < len(made) < len(ring)), empty + (not len(made))
        self.assertEqual((len(calls), reflex, held, dropped, empty), (812, 6, 24, 37, 22))


@unittest.skipIf(np is None, "numpy is not installed")
class CheckTests(unittest.TestCase):
    def refused(self, document, path):
        with self.assertRaises(plate.PlateError) as caught:
            plate.check(document)
        self.assertIn(path, str(caught.exception))

    def test_defaults_are_written_in_and_check_takes_its_own_answer(self):
        table = plate.check(doc(row(slab=SLAB, clad=CLAD)))
        slab = table["plates"][0]["slab"]
        self.assertEqual((slab["taper"], slab["back"], slab["gap"], slab["up"]), (0.04, 1.0, 0.0, [0.0, 0.0, 1.0]))
        self.assertEqual((table["plates"][0]["sides"], table["plates"][0]["mirror"], table["plates"][0]["clad"]["facets"], table["plates"][0]["clad"]["bolt_r"]), ("one", False, "outer", 0.028))
        self.assertEqual((table["plates"][0]["clad"]["bolt_mat"], table["plates"][0]["clad"]["bevel"]), ("gunmetal", 0.012))
        self.assertEqual(plate.check(table), table)

    def test_clad_carries_its_bolt_material_and_panel_bevel(self):
        """Carried and never drawn from: a table that states them builds what one that leaves them out builds."""
        stated = plate.check(doc(row(slab=SLAB, clad=dict(CLAD, bolt_mat="steel", bevel=0.009))))
        self.assertEqual((stated["plates"][0]["clad"]["bolt_mat"], stated["plates"][0]["clad"]["bevel"]), ("steel", 0.009))
        ours, theirs = plate.build(stated)[0], plate.build(doc(row(slab=SLAB, clad=CLAD)))[0]
        for key in ("solid", "panels", "bolts"):
            self.assertTrue(np.array_equal(ours[key][0], theirs[key][0]) and ours[key][1] == theirs[key][1], key)
        for value in (0.0, 0.05):
            plate.check(doc(row(slab=SLAB, clad=dict(CLAD, bevel=value))))
        plate.check(doc(row(slab=SLAB, clad=dict(CLAD, bolt_mat="m" * 63))))
        for bad in (-0.001, 0.0501, "0.01", None, True):
            self.refused(doc(row(slab=SLAB, clad=dict(CLAD, bevel=bad))), "plates[0].clad.bevel")
        for bad in ("", "m" * 64, 3, None):
            self.refused(doc(row(slab=SLAB, clad=dict(CLAD, bolt_mat=bad))), "plates[0].clad.bolt_mat")

    def test_schema(self):
        self.refused({"schema": "brokkr.plates.v1", "plates": [row()]}, "document.schema")

    def test_unknown_key(self):
        self.refused(doc(row(colour="red")), "plates[0].colour")
        self.refused(doc(row(slab=dict(SLAB, depth=1))), "plates[0].slab.depth")
        self.refused(doc(row(slab=SLAB, clad=dict(CLAD, lift=0.1))), "plates[0].clad.lift")
        self.refused(dict(doc(row()), units="m"), "document.units")

    def test_no_solid_form_and_two(self):
        bare = {"name": "p", "mat": "olive"}
        self.refused(doc(bare), "plates[0]: wants exactly one solid form")
        self.refused(doc(row(points=[[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], faces=BOX)), "plates[0]: wants exactly one solid form")

    def test_duplicate_name(self):
        self.refused(doc(row("a"), row("a")), "plates[1].name")
        self.refused(doc(row("a", sides="both"), row("a.L")), "plates[1].name")

    def test_name(self):
        self.refused(doc(row("a b")), "plates[0].name")
        self.refused(doc(row("a" * 49)), "plates[0].name")

    def test_non_finite_number(self):
        self.refused(doc(row(slab=dict(SLAB, at=[0, math.nan, 0]))), "plates[0].slab.at[1]")
        self.refused(doc(row(points=[[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, math.inf]])), "plates[0].points[3][2]")
        self.refused(doc(row(slab=dict(SLAB, thick=True))), "plates[0].slab.thick")

    def test_outline_under_three_points(self):
        self.refused(doc(row(slab=dict(SLAB, outline=[[0, 0], [1, 0]]))), "plates[0].slab.outline")

    def test_outline_of_sixty_five_points(self):
        ring = [[math.cos(2 * math.pi * k / 65), math.sin(2 * math.pi * k / 65)] for k in range(65)]
        self.refused(doc(row(slab=dict(SLAB, outline=ring))), "plates[0].slab.outline")
        plate.check(doc(row(slab=dict(SLAB, outline=ring[:64]))))

    def test_outline_crossing_itself(self):
        self.refused(doc(row(slab=dict(SLAB, outline=[[0, 0], [2, 2], [2, 0], [0, 1]]))), "plates[0].slab.outline: the outline crosses itself")

    def test_outline_of_zero_area(self):
        self.refused(doc(row(slab=dict(SLAB, outline=[[0, 0], [1, 0], [2, 0]]))), "plates[0].slab.outline: the outline has zero area")

    def test_an_outline_not_convex_is_refused_where_the_gap_or_the_taper_makes_it_meet_itself(self):
        tab = [[0, 0], [4, 0], [4, 2], [2.2, 2], [2.2, 2.8], [1.8, 2.8], [1.8, 2], [0, 2]]
        neck = [[0, 0], [2, 0], [2, 0.9], [4, 0.9], [4, 0], [6, 0], [6, 2], [4, 2], [4, 1.1], [2, 1.1], [2, 2], [0, 2]]
        meets = "the outline meets itself: the corner of the edges from points 1 and 2 reaches the edge from point 8"
        for document, message in ((doc(row(slab=dict(SLAB, outline=neck, gap=0.15))), f"plates[0].slab.outline: moved in 0.15, {meets}"),
                                  (doc(row(slab=dict(SLAB, outline=neck, gap=0.05, taper=0.06))), f"plates[0].slab.outline: moved in 0.06, {meets}")):
            self.refused(document, message)
            with self.assertRaises(plate.PlateError) as caught:                 # build refuses what check does, in the same words
                plate.build(document)
            self.assertEqual(str(caught.exception), message)
        plate.check(doc(row(slab=dict(SLAB, outline=neck, gap=0.0999, taper=0.0))))
        for gap in (0.15, 0.25):                                # the tab is gone at 0.2: the slab is the body's
            (entry,) = plate.build(plate.check(doc(row(slab=dict(SLAB, outline=tab, gap=gap, taper=0.0)))))
            self.assertEqual(entry["report"]["corners"], 12 if gap < 0.2 else 8)

    def test_slab_ranges(self):
        for key, low, high in (("thick", 0.0005, 2.5), ("taper", -0.01, 0.6), ("back", 0.05, 1.6), ("gap", -0.01, 0.6)):
            for value in (low, high):
                self.refused(doc(row(slab=dict(SLAB, **{key: value}))), f"plates[0].slab.{key}")

    def test_taper_half_the_least_width(self):
        self.refused(doc(row(slab=dict(SLAB, outline=[[0, 0], [1, 0], [1, 0.2], [0, 0.2]], taper=0.1))), "plates[0].slab.taper")
        plate.check(doc(row(slab=dict(SLAB, outline=[[0, 0], [1, 0], [1, 0.2], [0, 0.2]], taper=0.09))))

    def test_corners_off_their_plane(self):
        slab = {"corners": [[0, 0, 0], [1, 0, 0], [1, 1, 0.5], [0, 1, 0]], "inside": [0.5, 0.5, -1], "thick": 0.1}
        self.refused(doc(row(slab=slab)), "plates[0].slab.corners")
        plate.check(doc(row(slab=dict(slab, corners=[[0, 0, 0], [1, 0, 0], [1, 1, 0.1], [0, 1, 0]]))))

    def test_faces_that_bound_nothing(self):
        self.refused(doc(row(faces=BOX[:4])), "plates[0].faces")
        self.refused(doc(row(faces=BOX[:5] + [{"at": [0, 0, 2], "normal": [0, 0, -1]}])), "plates[0].faces")
        open_box = BOX[:5] + [{"at": [0, 0, -5000], "normal": [0, 0, -1]}]
        self.refused(doc(row(faces=open_box)), "plates[0].faces")

    def test_coplanar_points(self):
        self.refused(doc(row(points=[[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0], [0.3, 0.2, 0]])), "plates[0]: the points lie in one plane")

    def test_seed_pair_on_a_one_sided_row(self):
        self.refused(doc(row(slab=SLAB, clad=dict(CLAD, seed=[1, 2]))), "plates[0].clad.seed")
        plate.check(doc(row(slab=SLAB, sides="both", clad=dict(CLAD, seed=[1, 2]))))

    def test_an_equal_seed_pair(self):
        self.refused(doc(row(slab=SLAB, sides="both", clad=dict(CLAD, seed=[5, 5]))), "plates[0].clad.seed: an equal pair")

    def test_no_default_seed(self):
        self.refused(doc(row(slab=SLAB, clad={k: v for k, v in CLAD.items() if k != "seed"})), "plates[0].clad.seed")
        self.refused(doc(row(slab=SLAB, clad=dict(CLAD, seed=1.5))), "plates[0].clad.seed")

    def test_up_along_the_normal(self):
        self.refused(doc(row(slab=dict(SLAB, normal=[0, 0, 1]))), "plates[0].slab.normal")
        plate.check(doc(row(slab=dict(SLAB, normal=[0, 0, 1], up=[0, 1, 0]))))

    def test_unknown_fit_kind(self):
        with self.assertRaises(plate.PlateError) as caught:
            plate.check(doc(row(slab=SLAB, fits=[{"kind": "rivets", "at": [0, 0]}])))
        self.assertIn("plates[0].fits[0].kind", str(caught.exception))
        self.assertIn("mark, hose_port, part, bolts, step", str(caught.exception))

    def test_duplicate_anchor_name(self):
        fits = [{"kind": "mark", "id": "a", "at": [0, 0], "height": 0.3}, {"kind": "hose_port", "name": "a", "at": [0.1, 0]}]
        self.refused(doc(row(slab=SLAB, fits=fits)), "plates[0].fits[1]")

    def test_fit_without_a_face(self):
        self.refused(doc(row(fits=[{"kind": "hose_port", "name": "a", "at": [0, 0]}])), "plates[0].fits[0]")
        self.refused(doc(row(slab=SLAB, face={"at": [0, 0, 0], "normal": [0, 1, 0]})), "plates[0].face")

    def test_outer_wants_a_face(self):
        self.refused(doc(row(clad=dict(CLAD, facets="outer"))), "plates[0].clad.facets")
        self.refused(doc(row(clad=CLAD)), "plates[0].clad.facets")

    def test_rows(self):
        self.refused({"schema": "brokkr.plates.v0", "plates": [row(f"p{k}") for k in range(257)]}, "plates: wants 1 to 256")
        self.refused({"schema": "brokkr.plates.v0", "plates": []}, "plates: wants 1 to 256")

    def test_side(self):
        with self.assertRaises(plate.PlateError):
            plate.build(doc(row()), 0)


@unittest.skipIf(np is None, "numpy is not installed")
class SolidTests(unittest.TestCase):
    def test_a_cube_from_six_faces(self):
        made = plate.build(doc(row()))[0]
        self.assertEqual(made["report"], {"corners": 8, "facets": 6, "panels": 0, "bolts": 0, "fits": 0})
        self.assertEqual(sorted(map(tuple, np.round(made["solid"][0]).astype(int).tolist())), sorted((x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)))
        self.assertAlmostEqual(volume(made["solid"]), 8.0, places=12)

    def test_a_slab_has_a_flat_outer_face_and_its_taper_ring(self):
        made = plate.build(doc(row(slab=dict(SLAB, back=0.9))))[0]
        V, faces = made["solid"]
        n = np.array(SLAB["normal"]) / np.linalg.norm(SLAB["normal"])
        depth = np.round((V - np.array(SLAB["at"])) @ n, 9)
        self.assertEqual(sorted(set(depth.tolist())), [-0.2, -0.04, 0.0])
        self.assertEqual([int((depth == d).sum()) for d in (0.0, -0.04, -0.2)], [8, 8, 8])
        outer = [f for f, facet in zip(faces, made["facets"]) if facet["normal"] @ n > 0.999]
        self.assertEqual(len(outer), 1)
        self.assertEqual(len(outer[0]), 8)
        self.assertAlmostEqual(made["facets"][faces.index(outer[0])]["area"], (0.8 - 0.08) * (1.2 - 0.08) - 2 * (0.1 - 0.04 * (2 - math.sqrt(2))) ** 2, places=9)
        ring, rear = V[depth == -0.04], V[depth == -0.2]
        middle = ring.mean(axis=0) - n * 0.16
        self.assertLess(apart(rear, middle + (ring - n * 0.16 - middle) * 0.9), 1e-12)

    def test_an_outline_as_a_clipped_rectangle_is_its_eight_points(self):
        ring = [[-0.3, 0.6], [0.3, 0.6], [0.4, 0.5], [0.4, -0.5], [0.3, -0.6], [-0.3, -0.6], [-0.4, -0.5], [-0.4, 0.5]]
        a, b = plate.build(doc(row(slab=SLAB)))[0], plate.build(doc(row(slab=dict(SLAB, outline=ring[::-1]))))[0]
        self.assertLess(apart(a["solid"][0], b["solid"][0]), 1e-12)
        self.assertEqual(len(plate.build(doc(row(slab=dict(SLAB, outline={"w": 0.8, "h": 1.2, "clip": 0}))))[0]["solid"][0]), 12)

    def test_a_gap_draws_the_outline_in(self):
        wide, drawn = (plate.build(doc(row(slab=dict(SLAB, outline=[[0, 0], [1, 0], [1, 1], [0, 1]], taper=0.0, gap=g))))[0] for g in (0.0, 0.1))
        self.assertAlmostEqual(wide["facets"][0]["area"], 1.0, places=12)
        self.assertAlmostEqual(drawn["facets"][0]["area"], 0.64, places=12)

    def test_a_corners_slab_stands_its_lift_off_coplanar_corners(self):
        corners = [[1, 0, 0], [0, 1, 0], [0, 1, 1], [1, 0, 1]]          # all on x + y = 1
        made = plate.build(doc(row(slab={"corners": corners, "names": ["a", "b", "c", "d"], "inside": [0, 0, 0.5], "lift": 0.06, "thick": 0.1, "taper": 0.03})))[0]
        n = np.array([1.0, 1.0, 0.0]) / math.sqrt(2)
        off = np.round(made["solid"][0] @ n - 1 / math.sqrt(2), 12)
        self.assertEqual(sorted(set(off.tolist())), [-0.04, 0.03, 0.06])
        flipped = plate.build(doc(row(slab={"corners": corners, "inside": [2, 2, 0.5], "thick": 0.1, "taper": 0.03})))[0]
        self.assertEqual(sorted(set(np.round(flipped["solid"][0] @ -n + 1 / math.sqrt(2), 12).tolist())), [-0.04, 0.03, 0.06])

    def test_sections(self):
        made = plate.build(doc(row(sections=[[0.4, 0.9, -0.3, 0.5, 0.12], [-1.8, 0.95, -0.3, 0.5, 0.14]])))[0]
        self.assertEqual(made["report"]["corners"], 16)
        self.assertEqual(made["report"]["facets"], 10)
        self.assertEqual(sorted(set(np.round(made["solid"][0][:, 2], 12).tolist())), [-1.8, 0.4])

    def test_mirror_is_one_solid_across_the_centre(self):
        half = [[0.5, 0, 0], [0.5, 1, 0], [0.5, 0, 1], [0.5, 1, 1], [0, 0, 0], [0, 1, 0], [0, 0, 1], [0, 1, 1]]
        made = plate.build(doc(row(points=half, mirror=True)))[0]
        self.assertEqual(made["report"]["corners"], 8)
        self.assertAlmostEqual(volume(made["solid"]), 1.0, places=12)
        self.assertEqual(sorted(set(made["solid"][0][:, 0].tolist())), [-0.5, 0.5])

    def test_side_minus_one_is_the_mirror_and_both_sides_are_named(self):
        right, left = plate.build(doc(row(slab=SLAB, sides="both")))
        self.assertEqual((right["name"], right["side"], left["name"], left["side"]), ("p.R", 1, "p.L", -1))
        self.assertLess(apart(right["solid"][0] * (-1, 1, 1), left["solid"][0]), 1e-12)
        self.assertAlmostEqual(volume(left["solid"]), volume(right["solid"]), places=12)
        self.assertEqual([e["name"] for e in plate.build(doc(row(slab=SLAB, sides="both")), -1)], ["p.L", "p.R"])
        self.assertLess(apart(plate.build(doc(row(slab=SLAB)), -1)[0]["solid"][0], left["solid"][0]), 1e-12)


@unittest.skipIf(np is None, "numpy is not installed")
class HullTests(unittest.TestCase):
    def roof(self, degrees):
        """A box whose top is two facets meeting on a ridge, their normals `degrees` apart."""
        h = math.tan(math.radians(degrees / 2))
        return [[x, y, 0] for x in (-1, 1) for y in (-1, 1)] + [[x, y, 1] for x in (-1, 1) for y in (-1, 1)] + [[0, -1, 1 + h], [0, 1, 1 + h]]

    def test_facets_are_flat_closed_and_face_out(self):
        for case in (row(), row(slab=SLAB), row(sections=[[0.4, 0.9, -0.3, 0.5, 0.12], [-1.8, 0.95, -0.3, 0.5, 0.14]])):
            made = plate.build(doc(case))[0]
            V, faces = made["solid"]
            edges = {}
            for face, facet in zip(faces, made["facets"]):
                self.assertLess(float(np.abs((V[face] - V[face[0]]) @ facet["normal"]).max()), 1e-9)
                self.assertGreater(float((facet["centre"] - V.mean(axis=0)) @ facet["normal"]), 0)
                for a, b in zip(face, face[1:] + face[:1]):
                    edges[(a, b)] = edges.get((a, b), 0) + 1
            self.assertTrue(all(count == 1 and edges.get((b, a)) == 1 for (a, b), count in edges.items()))
            self.assertGreater(volume(made["solid"]), 0)

    def test_facets_within_half_a_degree_are_one(self):
        V, faces, facets = plate.hull(self.roof(0.4))
        self.assertEqual((len(V), len(faces)), (8, 6))        # the ridge's ends turn 0.4 degrees on the gables: dropped

    def test_facets_over_half_a_degree_stay_two(self):
        V, faces, facets = plate.hull(self.roof(0.6))
        self.assertEqual((len(V), len(faces)), (10, 7))

    def test_a_vertex_on_a_straight_run_is_dropped(self):
        V, faces, facets = plate.hull(self.roof(0.3))
        self.assertEqual(sorted(len(f) for f in faces), [4] * 6)

    def test_points_inside_and_on_edges_are_no_corners(self):
        cube = [[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)]
        V, faces, facets = plate.hull(cube + [[0.5, 0.5, 0.5], [0.5, 0, 0], [0.5, 0.5, 0], [1, 1, 1]])
        self.assertEqual((len(V), len(faces)), (8, 6))

    def test_order_is_area_then_the_greater_centre(self):
        V, faces, facets = plate.hull([[x, y, z] for x in (-1, 1) for y in (-2, 2) for z in (-3, 3)])
        self.assertEqual([round(f["area"]) for f in facets], [24, 24, 12, 12, 8, 8])
        self.assertEqual([f["normal"].round().astype(int).tolist() for f in facets], [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]])
        self.assertTrue(all(tuple(V[face[0]]) == min(tuple(V[k]) for k in face) for face in faces))


@unittest.skipIf(np is None, "numpy is not installed")
class CladTests(unittest.TestCase):
    def test_same_seed_same_bytes(self):
        table = doc(row("a", slab=SLAB, clad=CLAD), row("b", clad=dict(CLAD, facets="all", seed=9)))
        one, two = plate.build(table), plate.build(copy.deepcopy(table))
        for a, b in zip(one, two):
            for key in ("solid", "panels", "bolts"):
                self.assertEqual(a[key][0].tobytes(), b[key][0].tobytes())
                self.assertEqual(a[key][1], b[key][1])
            self.assertEqual(json.dumps(a["anchors"]), json.dumps(b["anchors"]))

    def test_seed_plus_one_changes_that_plate_and_no_other(self):
        table = doc(row("a", clad=dict(CLAD, facets="all", seed=9)), row("b", clad=dict(CLAD, facets="all", seed=9)))
        base = plate.build(table)
        table["plates"][0]["clad"]["seed"] = 10
        moved = plate.build(table)
        self.assertNotEqual(base[0]["panels"][0].tobytes(), moved[0]["panels"][0].tobytes())
        self.assertEqual(base[1]["panels"][0].tobytes(), moved[1]["panels"][0].tobytes())
        self.assertEqual(base[0]["panels"][0].tobytes(), base[1]["panels"][0].tobytes())

    def test_a_seed_pair_is_right_then_left(self):
        pair = plate.build(doc(row(sides="both", clad=dict(CLAD, facets="all", seed=[9, 10]))))
        nine, ten = (plate.build(doc(row(clad=dict(CLAD, facets="all", seed=s))), side)[0] for s, side in ((9, 1), (10, -1)))
        self.assertEqual(pair[0]["panels"][0].tobytes(), nine["panels"][0].tobytes())
        self.assertEqual(pair[1]["panels"][0].tobytes(), ten["panels"][0].tobytes())
        self.assertNotEqual(pair[1]["panels"][0].tobytes(), plate.build(doc(row(clad=dict(CLAD, facets="all", seed=9))), -1)[0]["panels"][0].tobytes())

    def test_a_two_sided_row_with_one_seed_is_a_mirrored_pair(self):
        cube = row(sides="both", clad=dict(CLAD, facets="all"))                # every facet ties with another, every edge with three
        skew = [[x + s, y, z] for x, y, s in ((1, 0, 0), (3, 0, 0), (4, 1, 0), (2, 1, 0)) for z in (0, 1)]      # its top's two longest edges tie
        for case in (cube, row(points=skew, sides="both", clad=dict(CLAD, facets="all"))):
            right, left = plate.build(doc(case))
            self.assertGreater(right["report"]["panels"], 6)                   # facets were split: the cuts are mirrored too
            self.assertEqual(left["report"], right["report"])
            for key in ("solid", "panels", "bolts"):
                self.assertTrue(np.array_equal(across(right[key])[0], left[key][0]))
                self.assertEqual(across(right[key])[1], left[key][1])
            self.assertAlmostEqual(volume(left["panels"]), volume(right["panels"]), places=12)
            for a, b in zip(right["facets"], left["facets"]):
                self.assertTrue(np.array_equal(a["normal"] * (-1, 1, 1), b["normal"]) and np.array_equal(a["centre"] * (-1, 1, 1), b["centre"]) and a["area"] == b["area"])
            back = plate.build(doc(case), -1)
            self.assertEqual([e["name"] for e in back], ["p.L", "p.R"])
            self.assertEqual(back[0]["panels"][0].tobytes(), left["panels"][0].tobytes())
            self.assertEqual(back[1]["panels"][0].tobytes(), right["panels"][0].tobytes())

    def test_every_fixture_pair_row_on_one_seed_is_a_mirrored_pair(self):
        pairs = mirrored = 0
        for mech in ("bastion", "paladin", "raptor"):
            table = fixture(mech)["table"]
            for one in table["plates"]:
                if one.get("clad") and isinstance(one["clad"]["seed"], list):
                    one["clad"]["seed"] = one["clad"]["seed"][0]
                    pairs += 1
            built = plate.build(table)
            for right, left in zip(built, built[1:]):
                if right["name"].endswith(".R") and right["row"] == left["row"]:
                    mirrored += 1
                    with self.subTest(plate=right["name"]):
                        self.assertEqual(left["report"], right["report"])
                        for key in ("solid", "panels", "bolts"):
                            self.assertTrue(np.array_equal(across(right[key])[0], left[key][0]))
                            self.assertEqual(across(right[key])[1], left[key][1])
        self.assertEqual((pairs, mirrored), (23, 38))                     # every two-sided row of the three, 23 of them rewritten

    def test_bolt_heads_too_close_are_one_at_their_middle(self):
        strip = [np.array(p, dtype=float) for p in ([-0.5, -0.1, 0], [0.5, -0.1, 0], [0.5, 0.1, 0], [-0.5, 0.1, 0])]
        panels, bolts = plate._Mesh(), plate._Mesh()
        self.assertTrue(plate.panel(panels, bolts, strip, np.array([0.0, 0.0, 1.0]), 0.04, 0.0, 0.028))
        heads = bolts.done()[0].reshape(-1, 12, 3).mean(axis=1)                # the bolt ring is 0.8208 by 0.0208: its ends are 0.0208 apart
        self.assertLess(apart(heads, [[-0.4104, 0, 0.0484], [0.4104, 0, 0.0484]]), 1e-12)
        self.assertEqual(len(heads), 2)
        wide = [p * (1, 1.5, 1) for p in strip]                                 # 0.1208 apart: four bolts
        bolts = plate._Mesh()
        plate.panel(plate._Mesh(), bolts, wide, np.array([0.0, 0.0, 1.0]), 0.04, 0.0, 0.028)
        self.assertEqual(len(bolts.done()[0]) // 12, 4)
        thin = [p * (1, 0.85, 1) for p in strip]                                # 0.17 wide: no bolt ring, a bare panel
        panels, bolts = plate._Mesh(), plate._Mesh()
        self.assertTrue(plate.panel(panels, bolts, thin, np.array([0.0, 0.0, 1.0]), 0.04, 0.0, 0.028))
        self.assertEqual((len(panels.done()[0]), len(bolts.done()[0])), (12, 0))

    def test_three_near_heads_across_the_ring_start_are_one(self):
        """Kills: the merge going on from the pair before in place of the first pair (it leaves two heads 1.9 r apart)."""
        r = 0.03
        heads = np.array([[1.9, 0.9], [1.5, 40], [-18, 40], [-18, 9], [0, 0], [1.9, -0.9]]) * r    # the last and the first 1.8 r apart, their middle 1.9 r from the one before
        outline = corner_move(heads, -(0.05 + 3.2 * r))[0]
        self.assertLess(apart2(plate.inset2d(plate.inset2d(outline, 0.05), 3.2 * r), heads), 1e-12)
        bolts = plate._Mesh()
        self.assertTrue(plate.panel(plate._Mesh(), bolts, [np.array([x, y, 0.0]) for x, y in outline], np.array([0.0, 0.0, 1.0]), 0.04, 0.05, r))
        made = bolts.done()[0].reshape(-1, 12, 3).mean(axis=1)[:, :2]
        self.assertLess(apart2(made, np.array([[1.5, 40], [-18, 40], [-18, 9], [0.95, 0]]) * r), 1e-12)

    def test_two_near_heads_that_are_not_neighbours_are_one(self):
        """Kills: the merge reading neighbours in ring order only (it leaves the second and the fourth 1.8 r apart)."""
        r = 0.06
        heads = np.array([[2.2, 0], [0, 0.9], [-2.2, 0], [0, -0.9]]) * r        # neighbours 2.38 r apart, the second and the fourth 1.8 r
        outline = corner_move(heads, -(0.05 + 3.2 * r))[0]
        self.assertLess(apart2(plate.inset2d(plate.inset2d(outline, 0.05), 3.2 * r), heads), 1e-12)
        bolts = plate._Mesh()
        self.assertTrue(plate.panel(plate._Mesh(), bolts, [np.array([x, y, 0.0]) for x, y in outline], np.array([0.0, 0.0, 1.0]), 0.04, 0.05, r))
        made = bolts.done()[0].reshape(-1, 12, 3).mean(axis=1)[:, :2]
        self.assertLess(apart2(made, np.array([[2.2, 0], [0, 0], [-2.2, 0]]) * r), 1e-12)
        self.assertLess(float(np.abs(made[1]).max()), 1e-12)                   # the one made of two stands where the first of them stood in the ring

    def test_every_bolt_of_a_blade_plate_stands_on_it(self):
        """Kills: the half-planes left out (10 of these blades then put a bolt off the plate, the worst 3.3 m)."""
        entry = plate.build(blade(20, 1.5, 0.3), 1)[0]                          # its bolt ring is narrower than the bolts stand in: no ring, no bolts
        self.assertEqual((entry["report"]["panels"], entry["report"]["bolts"]), (1, 0))
        bolted, least = 0, math.inf
        for tip in (14, 16, 18, 20, 22, 25, 28, 32):
            for length in (0.8, 1.2, 1.5, 2.0, 3.0):
                for rear in (0.1, 0.2, 0.3, 0.4, 0.6):
                    entry = plate.build(blade(tip, length, rear), 1)[0]
                    V, faces = entry["solid"]
                    (top,) = [face for face in faces if all(V[k][2] > 0.3 for k in face)]
                    if entry["report"]["bolts"]:
                        bolted += 1
                        least = min(least, float(depths(entry["bolts"][0].reshape(-1, 12, 3).mean(axis=1)[:, :2], V[top][:, :2]).min()))
        self.assertEqual(bolted, 104)
        self.assertGreater(least, 0.03)                                          # a head's corners reach bolt_r: every head whole on its facet

    def test_no_two_bolt_heads_of_a_blade_plate_overlap(self):
        """3,591 blades, tips of 8 to 44 degrees. Kills: the merge reading neighbours in ring order only (50 of them
        then keep two heads under 2 bolt_r apart, the nearest 0.27)."""
        bolted, heads, nearest = 0, 0, math.inf
        for tip in range(8, 46, 2):
            for length in (0.5, 0.8, 1.0, 1.5, 2.0, 3.0, 4.0):
                for rear in (0.03, 0.06, 0.1, 0.15, 0.2, 0.3, 0.4, 0.6, 0.8):
                    for inset in (0.05, 0.11, 0.2):
                        at = plate.build(blade(tip, length, rear, inset), 1)[0]["bolts"][0].reshape(-1, 12, 3).mean(axis=1)
                        bolted, heads = bolted + (len(at) > 0), heads + len(at)
                        if len(at) > 1:
                            nearest = min(nearest, float((np.linalg.norm(at[:, None] - at[None], axis=2) + 9 * np.eye(len(at))).min()))
        self.assertEqual((bolted, heads), (1857, 7446))
        self.assertGreaterEqual(nearest, 2 * 0.03)

    def test_a_facet_that_is_not_convex_is_built_as_check_says(self):
        """Top facets within MERGE of each other are one facet, and that one need not be convex. Soul's table, then
        1,500 drawn like it. Kills: an inset that refuses such a facet (build then raises on 77 sheets check passed);
        panel taking that refusal for the table's (the 3 rings that would meet themselves raise)."""
        soul = [[0.46231115288947655, -0.7464122608740515, 0.005076090953713479], [0.48625943944459826, -0.5771679834143375, 0.006610213759068515],
                [0.7933326463565815, 0.3201403232773634, 0.009341146944706617], [-0.06168868858561849, 0.6415607593647952, 0.006680572413020032],
                [-0.5231073349097417, 0.9203597671588255, 0.00622360127002797], [0.8223018952005992, -0.9577282429612575, 0.0028711637754610976],
                [0.7686109712617415, -0.6216304824437804, 0.007801596935861264]]
        (entry,) = plate.build(plate.check(sheet(soul)), 1)
        self.assertEqual(entry["report"], {"corners": 9, "facets": 8, "panels": 1, "bolts": 3, "fits": 0})
        inset, calls = plate.inset2d, []

        def spy(ring, c):
            calls.append([np.array(ring, dtype=np.float64), c, None])
            calls[-1][2] = inset(ring, c)
            return calls[-1][2]
        draw, tally = random.Random(5), {"reflex": 0, "short": 0, "met": 0, "panels": 0, "bolts": 0}
        with mock.patch.object(plate, "inset2d", spy):
            for _ in range(1500):
                top = [[draw.uniform(-1, 1), draw.uniform(-1, 1), draw.uniform(0, 0.012)] for _ in range(draw.randint(5, 9))]
                del calls[:]
                (entry,) = plate.build(plate.check(sheet(top, draw.choice((0.05, 0.11, 0.2)))), 1)
                tally["panels"], tally["bolts"] = tally["panels"] + entry["report"]["panels"], tally["bolts"] + entry["report"]["bolts"]
                at = entry["bolts"][0].reshape(-1, 12, 3).mean(axis=1)
                self.assertTrue(len(at) < 2 or float((np.linalg.norm(at[:, None] - at[None], axis=2) + 9 * np.eye(len(at))).min()) >= 2 * 0.03)
                for ring, c, made in calls:
                    if float(turns(ring).min()) < -plate.REFLEX:
                        tally["reflex"], tally["met"] = tally["reflex"] + 1, tally["met"] + (made is None)
                        if made is not None and len(made) != len(ring):
                            tally["short"] += 1
                            self.assertTrue(not len(made) or followed(made, ring, c))
        self.assertEqual(tally, {"reflex": 519, "short": 84, "met": 2, "panels": 1991, "bolts": 5946})

    def test_a_ring_that_would_meet_itself_is_left_out_and_not_refused(self):
        """Kills: panel or prism letting NotSimple through (build would refuse what check passed)."""
        neck = [[0, 0], [2, 0], [2, 0.9], [4, 0.9], [4, 0], [6, 0], [6, 2], [4, 2], [4, 1.1], [2, 1.1], [2, 2], [0, 2]]   # two lobes, a neck 0.2 wide
        facet, up = [np.array([x, y, 0.0]) for x, y in neck], np.array([0.0, 0.0, 1.0])
        self.assertRaises(plate.NotSimple, plate.inset2d, neck, 0.15)
        panels, bolts = plate._Mesh(), plate._Mesh()
        self.assertFalse(plate.panel(panels, bolts, facet, up, 0.04, 0.15, 0.03))            # the panel's outline would: no panel
        self.assertEqual((len(panels.verts), len(bolts.verts)), (0, 0))
        self.assertTrue(plate.panel(panels, bolts, facet, up, 0.04, 0.05, 0.03))             # its neck is 0.1 wide and the bolts stand 0.096 in: a bare panel
        self.assertEqual((len(panels.verts), len(bolts.verts)), (36, 0))
        self.assertTrue(plate.panel(plate._Mesh(), bolts, facet, up, 0.04, 0.001, 0.03))     # a neck 0.198 wide: the bolts' ring keeps 0.006 of it,
        self.assertEqual(len(bolts.verts), 12 * 10)                                          # and its heads across each end of the neck are one: 10 of 12
        thin = np.array([[x, y if y in (0, 2) else 1 + (y - 1) * 0.15] for x, y in neck])   # a neck 0.03 wide: the rim, 0.02 in, would
        mesh = plate._Mesh()
        plate.prism(mesh, np.zeros(3), *np.eye(3), thin, 0.1, 0.02)
        V = mesh.done()[0]
        self.assertTrue(np.array_equal(V[24:, :2], thin) and np.array_equal(V[12:24, :2], thin))

    def test_a_rim_the_chamfer_leaves_fewer_corners_is_the_outline(self):
        mesh, axes = plate._Mesh(), np.eye(3)
        plate.prism(mesh, np.zeros(3), *axes, np.array([[0, 0], [1, 0], [1, 1], [0.502, 1.2], [0.498, 1.2], [0, 1]], dtype=float), 0.1, 0.02)
        V = mesh.done()[0]
        self.assertEqual(len(V), 18)
        self.assertTrue(np.array_equal(V[12:, :2], V[:6, :2]))                 # the edge 0.004 long has no room for a chamfer of 0.02
        plate.prism(mesh, np.zeros(3), *axes, np.array([[0, 0], [1, 0], [1, 1], [0, 1]], dtype=float), 0.1, 0.02)
        self.assertTrue(np.allclose(mesh.done()[0][26:, :2], [[0.02, 0.02], [0.98, 0.02], [0.98, 0.98], [0.02, 0.98]], atol=1e-12))

    def test_no_panel_where_the_inset_leaves_nothing(self):
        strip = [np.array(p, dtype=float) for p in ([-0.5, -0.1, 0], [0.5, -0.1, 0], [0.5, 0.1, 0], [-0.5, 0.1, 0])]
        panels, bolts = plate._Mesh(), plate._Mesh()
        self.assertFalse(plate.panel(panels, bolts, strip, np.array([0.0, 0.0, 1.0]), 0.04, 0.1, 0.028))
        self.assertEqual((len(panels.verts), len(bolts.verts)), (0, 0))

    def test_a_split_facet_takes_two_panels_and_a_whole_one_a_panel(self):
        made = plate.build(doc(row(clad=dict(CLAD, facets=[{"n": [0, 0, 1], "cos": 0.9}], split=2.2))))[0]
        self.assertEqual(made["report"], {"corners": 8, "facets": 6, "panels": 2, "bolts": 8, "fits": 0})
        self.assertEqual((len(made["panels"][0]), len(made["bolts"][0])), (24, 96))
        self.assertGreater(volume(made["panels"]), 0)
        self.assertAlmostEqual(volume(made["bolts"]), 8 * 1.5 * math.sqrt(3) * 0.028 ** 2 * 0.6 * 0.028, places=12)
        tops = sorted(set(np.round(made["panels"][0][:, 2] - 1, 9).tolist()))
        self.assertEqual(tops, [-0.02, 0.02, 0.04, 0.05, 0.07])           # sunk 0.02; rims at lift less 0.02; lifts 0.04 and 0.07
        whole = plate.build(doc(row(clad=dict(CLAD, facets=[{"n": [0, 0, 1], "cos": 0.9}], split=4.0))))[0]
        self.assertEqual(whole["report"]["panels"], 1)

    def test_outer_is_the_face_and_not_its_neighbour(self):
        lean = math.radians(18)                                             # the neighbour's normal is cos 0.951 on the face's
        faces = BOX[:4] + [{"at": [0, 0, 1], "normal": [0, 0, 1]}, {"at": [0, 0, -1], "normal": [0, 0, -1]}, {"at": [0.2, 0, 1], "normal": [math.sin(lean), 0, math.cos(lean)]}]
        made = plate.build(doc(row(faces=faces, face={"at": [0, 0, 1], "normal": [0, 0, 1], "up": [0, 1, 0]}, clad=dict(CLAD, facets="outer", min_area=0.5, split=99))))[0]
        big = [f for f in made["facets"] if f["normal"][2] > 0.9]
        self.assertEqual(len(big), 2)
        self.assertTrue(all(f["area"] > 0.5 for f in big))
        self.assertEqual(made["report"]["panels"], 1)

    def test_selectors_and_the_floor(self):
        count = lambda **clad: plate.build(doc(row(clad=dict(CLAD, split=99, **clad))))[0]["report"]["panels"]      # noqa: E731
        self.assertEqual(count(facets="all"), 6)
        self.assertEqual(count(facets="all", floor=-0.35), 5)
        self.assertEqual(count(facets=[{"n": [0, 0, 1], "cos": 0.6}]), 1)
        self.assertEqual(count(facets=[{"radial": [0, 0, 1], "min_r": 0.5, "cos": 0.25}]), 4)
        self.assertEqual(count(facets=[{"radial": [0, 0, 1], "min_r": 1.5, "cos": 0.25}]), 0)
        self.assertEqual(count(facets=[{"n": [0, 0, 1], "cos": 0.6}, {"radial": [0, 0, 1], "min_r": 0.5, "cos": 0.25}]), 5)
        self.assertEqual(count(facets="all", min_area=4.5), 0)

    def test_a_selector_is_mirrored_with_the_side(self):
        table = doc(row(clad=dict(CLAD, split=99, facets=[{"n": [1, 0, 0], "cos": 0.9}])))
        right, left = plate.build(table, 1)[0], plate.build(table, -1)[0]
        self.assertGreater(float(right["panels"][0][:, 0].min()), 0.9)
        self.assertLess(float(left["panels"][0][:, 0].max()), -0.9)

    def test_a_tied_longest_edge_goes_to_the_greater_middle(self):
        made = plate.build(doc(row(points=[[x, y, z] for x in (-2, 2) for y in (-1, 1) for z in (0, 1)], clad=dict(CLAD, split=1.0, facets=[{"n": [0, 0, 1], "cos": 0.9}]))))[0]
        self.assertEqual(plate._longest([np.array(p, dtype=float) for p in ([-2, -1, 1], [2, -1, 1], [2, 1, 1], [-2, 1, 1])]), 2)
        self.assertEqual(made["report"]["panels"], 2)


@unittest.skipIf(np is None, "numpy is not installed")
class AnchorTests(unittest.TestCase):
    FITS = [{"kind": "mark", "id": "07", "at": [0.1, -0.05], "height": 0.42}, {"kind": "hose_port", "name": "feed", "at": [-0.2, 0.3], "lift": 0.01}]

    def test_frames_stand_on_the_face(self):
        mark, port = plate.build(doc(row(slab=dict(SLAB, right=[1, 0, 0]), fits=self.FITS)))[0]["anchors"]
        a, b, n = plate.plane_basis(SLAB["normal"], (0, 0, 1), (1, 0, 0))
        self.assertGreater(a[0], 0)
        m, p = np.array(mark["matrix"]), np.array(port["matrix"])
        self.assertEqual((mark["kind"], mark["name"], mark["height"], mark["mirrored"]), ("mark", "07", 0.42, False))
        self.assertEqual((port["kind"], port["name"], port["mirrored"], "height" in port), ("hose_port", "feed", False, False))
        self.assertLess(float(np.abs(m[:3, 3] - (np.array(SLAB["at"]) + a * 0.1 - b * 0.05)).max()), 1e-12)
        self.assertLess(float(np.abs(p[:3, 3] - (np.array(SLAB["at"]) - a * 0.2 + b * 0.3 + n * 0.01)).max()), 1e-12)
        for frame in (m, p):
            self.assertLess(float(np.abs(frame[:3, 2] - n).max()), 1e-12)
            self.assertAlmostEqual(float(np.linalg.det(frame[:3, :3])), 1.0, places=12)
        upright = np.array([0.0, 0.0, 1.0]) - n * n[2]                          # a mark's y is the table's +z off the normal
        self.assertLess(float(np.abs(m[:3, 1] - upright / np.linalg.norm(upright)).max()), 1e-12)
        self.assertGreater(float(m[2, 1]), 0.99)
        self.assertLess(float(np.abs(p[:3, 1] - b).max()), 1e-12)             # a port's y is the face's up

    def test_right_handed_at_side_minus_one(self):
        table = doc(row(slab=dict(SLAB, right=[1, 0, 0]), fits=self.FITS))
        for right, left in zip(plate.build(table, 1)[0]["anchors"], plate.build(table, -1)[0]["anchors"]):
            r, m = np.array(right["matrix"]), np.array(left["matrix"])
            self.assertTrue(left["mirrored"])
            self.assertAlmostEqual(float(np.linalg.det(m[:3, :3])), 1.0, places=12)
            self.assertLess(float(np.abs(m[:3, 3] - r[:3, 3] * (-1, 1, 1)).max()), 1e-12)
            self.assertLess(float(np.abs(m[:3, 2] - r[:3, 2] * (-1, 1, 1)).max()), 1e-12)
            self.assertLess(float(np.abs(m[:3, 1] - r[:3, 1] * (-1, 1, 1)).max()), 1e-12)

    def test_anchors_stand_on_the_clad_face(self):
        bare = plate.build(doc(row(slab=SLAB, fits=self.FITS)))[0]["anchors"][0]
        clad = plate.build(doc(row(slab=SLAB, fits=self.FITS, clad=dict(CLAD, lifts=[0.05, 0.05], split=99))))[0]["anchors"][0]
        n = np.array(SLAB["normal"]) / np.linalg.norm(SLAB["normal"])
        self.assertLess(float(np.abs(np.array(clad["matrix"])[:3, 3] - np.array(bare["matrix"])[:3, 3] - n * 0.05).max()), 1e-12)

    def test_a_face_on_a_row_that_is_no_slab(self):
        made = plate.build(doc(row(face={"at": [0, 1, 0], "normal": [0, 1, 0]}, fits=[self.FITS[1]])))[0]
        self.assertLess(float(np.abs(np.array(made["anchors"][0]["matrix"])[:3, 3] - np.array([0.2, 1.01, 0.3])).max()), 1e-12)


def placed(part, params, frame):
    """A fittings part's vertices at params, placed by a 4x4 frame."""
    V = core.build(core.load_kit("fittings")["parts"][part], core.parse_params(params)).V
    return V @ frame[:3, :3].T + frame[:3, 3]


RIM = {"at": [0.5, 1.0, 0.2], "normal": [0.06, 1, 0.05], "right": [1, 0, 0], "outline": {"w": 1.0, "h": 0.6, "clip": 0.0}, "thick": 0.2, "taper": 0.04}
PIT = {"kind": "part", "part": "pit", "at": [0.1, -0.05], "roll": 30, "lift": 0.01, "params": "w=0.2; h=0.05", "mat": "pit"}
STEP = {"kind": "step", "outline": [[-0.15, -0.1], [0.15, -0.1], [0.2, 0.1], [-0.15, 0.1]], "at": [0.05, 0.02], "lift": 0.03, "mat": "olive_light"}
# One row of each fit kind, on a clad slab built on both sides: what the hash holds of fits.
FITTED = {"name": "Fitted", "mat": "olive", "sides": "both", "slab": RIM, "clad": dict(CLAD, split=99), "fits": [
    {"kind": "bolts", "inset": 0.04, "spacing": 0.2, "mat": "gunmetal"}, PIT, STEP,
    {"kind": "part", "part": "slot", "at": [0.1, -0.05], "roll": 30, "lift": 0.01, "params": "w=0.2; h=0.05", "mat": "olive"},
    {"kind": "part", "part": "vents", "at": [-0.25, 0.0], "mat": "olive"}, {"kind": "part", "part": "access_port", "at": [0.3, 0.12], "params": "r=0.08", "mat": "machine"},
    {"kind": "part", "part": "port_bolts", "at": [0.3, 0.12], "params": "r=0.08", "mat": "gunmetal"}, {"kind": "part", "part": "handle", "at": [0.0, 0.2], "roll": 90, "mat": "gunmetal"},
    {"kind": "part", "part": "eye", "at": [-0.3, -0.18], "mat": "gunmetal"}, {"kind": "part", "part": "louvres", "at": [0.0, 0.0], "params": "w=0.2; h=0.2; n=3", "mat": "olive"}]}


@unittest.skipIf(np is None, "numpy is not installed")
class FitTests(unittest.TestCase):
    """Fit rows that are geometry. A reading is how far the built points stand from the stated ones (apart, metres);
    each bound is the geometric mean of the shipped reading and the mutant's (lodur:ruling:deterministic-bound-margin)."""
    # fit-frames: shipped 0.0 here, held as 2.2e-16 (a float's spacing at 1 m); the roll not negated at side -1 reads 0.10, the clad top
    # left out 0.05: the bound is 3e-9, 1e7 each side of both
    HELD = 3e-9

    def frame(self, at, lift, roll, side=1, slab=RIM):
        a, b, n = plate.plane_basis(slab["normal"], (0, 0, 1), slab.get("right"))
        flip = np.array([side, 1.0, 1.0])
        return core.surface_frame((np.array(slab["at"]) + a * at[0] + b * at[1] + n * lift) * flip, n * flip, b * flip, -roll if side < 0 else roll)

    def test_a_part_stands_in_the_fits_frame(self):
        made = plate.build(doc(row(slab=RIM, fits=[PIT])))[0]
        self.assertEqual((list(made["fits"]), made["report"]["fits"]), (["pit"], 1))
        V, faces = made["fits"]["pit"]
        self.assertLess(apart(V, placed("pit", PIT["params"], self.frame(PIT["at"], 0.01, 30))), self.HELD)
        self.assertEqual([len(f) for f in faces], [4] * 6)
        self.assertGreater(volume((V, faces)), 0)

    def test_right_handed_at_side_minus_one_with_the_roll_negated(self):
        """fit-frames. Mutant: roll not negated at side -1."""
        made = plate.build(doc(row(slab=RIM, fits=[PIT])), -1)[0]
        frame = self.frame(PIT["at"], 0.01, 30, -1)
        a, b, n = plate.plane_basis(RIM["normal"], (0, 0, 1), RIM["right"])
        self.assertAlmostEqual(float(np.linalg.det(frame[:3, :3])), 1.0, places=12)
        self.assertLess(float(np.abs(frame[:3, 2] - n * (-1, 1, 1)).max()), 1e-12)
        self.assertLess(apart(made["fits"]["pit"][0], placed("pit", PIT["params"], frame)), self.HELD)
        self.assertGreater(volume(made["fits"]["pit"]), 0)                      # wound outward still
        mirror = plate.build(doc(row(slab=RIM, fits=[PIT])), 1)[0]["fits"]["pit"][0] * (-1, 1, 1)
        self.assertLess(apart(made["fits"]["pit"][0], mirror), self.HELD)      # a part the same across its x: side -1 is the mirror

    def test_a_part_and_a_step_stand_on_the_clad_top_and_bolts_on_the_bare_face(self):
        fits = [{"kind": "bolts", "inset": 0.04, "spacing": 0.2, "lift": 0.002, "mat": "gunmetal"}, PIT, STEP]
        bare = plate.build(doc(row(slab=RIM, fits=fits)))[0]["fits"]
        clad = plate.build(doc(row(slab=RIM, fits=fits, clad=dict(CLAD, mat="clad", lifts=[0.05, 0.05], split=99))))[0]["fits"]
        n = plate.plane_basis(RIM["normal"])[2]
        for mat in ("pit", "olive_light"):
            self.assertLess(apart(clad[mat][0], bare[mat][0] + n * 0.05), self.HELD, mat)
        self.assertLess(apart(clad["pit"][0], placed("pit", PIT["params"], self.frame(PIT["at"], 0.06, 30))), self.HELD)
        bolts, step = len(placed("bolt", "", np.eye(4))) * 12, 12 * 2
        self.assertEqual(len(bare["gunmetal"][0]), bolts + step)
        self.assertEqual(float(np.abs(clad["gunmetal"][0][:bolts] - bare["gunmetal"][0][:bolts]).max()), 0.0)   # the rim's bolts fasten the plate, under its cladding
        self.assertLess(apart(bare["gunmetal"][0][:40], placed("bolt", "", self.frame([-0.42 + 0.105, -0.22], 0.002, 0))), self.HELD)

    def bolts_by_edge(self, spacing, counts):
        made = plate.build(doc(row(slab=RIM, fits=[{"kind": "bolts", "inset": 0.04, "spacing": spacing, "mat": "gunmetal"}])))[0]
        a, b, n = plate.plane_basis(RIM["normal"], (0, 0, 1), RIM["right"])
        each = len(placed("bolt", "", np.eye(4)))
        V = made["fits"]["gunmetal"][0].reshape(-1, each, 3)
        self.assertEqual((len(V), made["report"]["fits"]), (sum(counts), sum(counts)))
        ring = np.array([[-0.42, -0.22], [0.42, -0.22], [0.42, 0.22], [-0.42, 0.22]])      # the outline in 0.04 + the taper 0.04, counter-clockwise from where the row's runs
        want = [ring[k] + (ring[(k + 1) % 4] - ring[k]) * (j + 0.5) / count for k, count in enumerate(counts) for j in range(count)]
        # a bolt's own points: its washer's 28 and its head's 12 are each centred on its axis
        got = [[float((bolt[:28].mean(axis=0) - RIM["at"]) @ a), float((bolt[:28].mean(axis=0) - RIM["at"]) @ b)] for bolt in V]
        return float(np.abs(np.array(got) - np.array(want)).max())

    def test_bolts_stand_along_the_outline_moved_in(self):
        """bolt-rim: 0.84 and 0.44 edges. At spacing 0.2, 4, 2, 4, 2; at 0.15 (5.6 and 2.9 to an edge), 5, 2, 5, 2.
        Mutant int -> round: 6, 3, 6, 3 at 0.15 (the count differs; at 0.2 it gives the same 4, 2, 4, 2)."""
        self.assertLess(self.bolts_by_edge(0.2, [4, 2, 4, 2]), 1e-12)
        self.assertLess(self.bolts_by_edge(0.15, [5, 2, 5, 2]), 1e-12)
        self.assertLess(self.bolts_by_edge(5.0, [1, 1, 1, 1]), 1e-12)

    def test_bolts_follow_a_gapped_outline_of_either_winding(self):
        slab = dict(RIM, outline=[[-0.5, -0.3], [-0.5, 0.3], [0.5, 0.3], [0.5, -0.3]], gap=0.05)
        made = plate.build(doc(row(slab=slab, fits=[{"kind": "bolts", "inset": 0.04, "spacing": 5.0, "mat": "gunmetal"}])))[0]
        a, b, n = plate.plane_basis(RIM["normal"], (0, 0, 1), RIM["right"])
        V = made["fits"]["gunmetal"][0].reshape(4, -1, 3)
        got = sorted([round(float((bolt[:28].mean(axis=0) - RIM["at"]) @ a), 9), round(float((bolt[:28].mean(axis=0) - RIM["at"]) @ b), 9)] for bolt in V)
        self.assertEqual(got, [[-0.37, 0.0], [0.0, -0.17], [0.0, 0.17], [0.37, 0.0]])
        self.assertGreater(volume(made["fits"]["gunmetal"]), 0)

    def test_a_vanished_ring_stands_no_bolts(self):
        """Ruling plate-bolts-follow-edge-event: a bolts row whose outline, moved in by its inset and the taper, leaves
        no ring stands no bolts, and the table checks and builds. Thin: 0.1 wide, in 0.06 + 0.04 across it. Both ways:
        a 0.2 square in 0.07 + 0.04 and 0.12 + 0.04 turns half round with its area positive. Mutant: the guard a sign
        of the area, the shipped state at 9dd543f (the square stands 4 crossed bolts)."""
        bolts = {"kind": "bolts", "inset": 0.06, "spacing": 5.0, "mat": "gunmetal"}
        for outline, inset, count in (([0.1, 0.6], 0.06, 0), ([0.2, 0.2], 0.07, 0), ([0.2, 0.2], 0.12, 0), ([0.2, 0.2], 0.05, 4), ([0.1, 0.6], 0.005, 4)):
            table = doc(row(slab=dict(RIM, outline={"w": outline[0], "h": outline[1], "clip": 0.0}), fits=[dict(bolts, inset=inset), PIT]))
            plate.check(table)
            made = plate.build(table)[0]
            self.assertEqual((made["report"]["fits"], "gunmetal" in made["fits"]), (count + 1, count > 0), (outline, inset))
            self.assertLess(apart(made["fits"]["pit"][0], placed("pit", PIT["params"], self.frame(PIT["at"], 0.01, 30))), self.HELD)

    def test_a_ring_that_stands_or_would_meet_itself(self):
        """A bolt ring inset2d returns with a corner less still stands its bolts: a 0.4 square clipped 0.05, in 0.11 +
        0.04, loses its clipped edges and stands 4 (mutant: an edge-direction guard against the drawn outline, 34da146,
        stands none). A ring that would meet itself stands no bolts, and the table checks and builds: a unit square
        notched 0.1 wide and 0.8 deep, in 0.1, 0.15 and 0.25 + 0.02 (mutant: NotSimple not caught, check refuses)."""
        bolts = {"kind": "bolts", "inset": 0.11, "spacing": 5.0, "mat": "gunmetal"}
        made = plate.build(doc(row(slab=dict(RIM, outline={"w": 0.4, "h": 0.4, "clip": 0.05}), fits=[bolts])))[0]
        self.assertEqual(made["report"]["fits"], 4)
        notched = [[-0.5, -0.5], [0.5, -0.5], [0.5, 0.5], [0.05, 0.5], [0.05, -0.3], [-0.05, -0.3], [-0.05, 0.5], [-0.5, 0.5]]
        for inset, count in ((0.1, 0), (0.15, 0), (0.25, 0), (0.03, 23)):
            table = doc(row(slab=dict(RIM, taper=0.02, outline=notched), fits=[dict(bolts, inset=inset, spacing=0.2), PIT]))
            plate.check(table)
            made = plate.build(table)[0]
            self.assertEqual((made["report"]["fits"], "gunmetal" in made["fits"]), (count + 1, count > 0), inset)

    def test_a_step_is_a_panel_on_its_outline(self):
        made = plate.build(doc(row(slab=RIM, fits=[STEP])))[0]
        a, b, n = plate.plane_basis(RIM["normal"], (0, 0, 1), RIM["right"])
        panels, bolts = plate._Mesh(), plate._Mesh()
        polygon = [np.array(RIM["at"]) + a * (0.05 + x) + b * (0.02 + y) for x, y in STEP["outline"]]
        self.assertTrue(plate.panel(panels, bolts, polygon, n, 0.03, 0.0, plate.BOLT))
        self.assertEqual(list(made["fits"]), ["olive_light", "gunmetal"])
        for mat, mesh in (("olive_light", panels), ("gunmetal", bolts)):
            self.assertEqual(float(np.abs(made["fits"][mat][0] - mesh.done()[0]).max()), 0.0)
            self.assertEqual(made["fits"][mat][1], mesh.done()[1])
        named = plate.build(doc(row(slab=RIM, fits=[dict(STEP, bolt_mat="steel")])))[0]
        self.assertEqual(list(named["fits"]), ["olive_light", "steel"])

    def test_the_left_of_a_one_seed_row_is_the_right_mirrored(self):
        """mirror. Mutant: the .L's fits drawn at side -1 (right-handed frames) and not mirrored."""
        for clad in (None, dict(CLAD, split=99)):
            right, left = plate.build(doc(dict(FITTED, clad=clad)))
            self.assertEqual((right["name"], left["name"], left["report"]["fits"]), ("Fitted.R", "Fitted.L", right["report"]["fits"]))
            self.assertEqual(list(left["fits"]), list(right["fits"]))
            for mat in right["fits"]:
                V, faces = across(right["fits"][mat])
                self.assertEqual(float(np.abs(left["fits"][mat][0] - V).max()), 0.0, mat)
                self.assertEqual(left["fits"][mat][1], faces)
                self.assertGreater(volume(left["fits"][mat]), 0, mat)
        pair = plate.build(doc(dict(FITTED, clad=dict(CLAD, split=99, seed=[5, 9]))))[1]      # a pair of seeds: the left is drawn at side -1
        slot = [f for f in FITTED["fits"] if f.get("part") == "slot"][0]
        self.assertLess(apart(pair["fits"]["olive"][0][:32], placed("slot", slot["params"], self.frame(slot["at"], CLAD["lifts"][0] + 0.01, 30, -1))), self.HELD)

    def test_fits_of_one_material_merge_in_row_order(self):
        made = plate.build(doc(row(slab=RIM, fits=[PIT, {"kind": "mark", "id": "m", "at": [0, 0], "height": 0.1}, dict(PIT, at=[-0.2, 0.1], roll=0, lift=0)])))[0]
        self.assertEqual((made["report"]["fits"], len(made["anchors"]), len(made["fits"]["pit"][0]), made["fits"]["pit"][1][6]), (2, 1, 16, [8, 11, 10, 9]))
        self.assertLess(apart(made["fits"]["pit"][0][8:], placed("pit", PIT["params"], self.frame([-0.2, 0.1], 0.0, 0))), self.HELD)

    def test_every_part_stands_on_a_face_at_its_defaults(self):
        for name in core.load_kit("fittings")["parts"]:
            made = plate.build(doc(row(face={"at": [0, 1, 0], "normal": [0, 1, 0]}, fits=[{"kind": "part", "part": name, "at": [0.1, 0.2], "mat": "m"}])))[0]
            V = made["fits"]["m"][0]
            self.assertLess(apart(V, placed(name, "", core.surface_frame([-0.1, 1.0, 0.2], [0, 1, 0], [0, 0, 1]))), self.HELD, name)   # a is b cross n: -x here
            self.assertGreater(float(V[:, 1].max()), 1.01, name)
            self.assertGreater(float(V[:, 1].min()), 0.99, name)

    def refused(self, fit, *wants, slab=RIM, **more):
        with self.assertRaises(plate.PlateError) as caught:
            plate.check(doc(row(fits=[fit], **({"slab": slab} if slab else {}), **more)))
        for want in wants:
            self.assertIn(want, str(caught.exception))

    def test_refusals_name_the_path(self):
        part = {"kind": "part", "part": "pit", "at": [0, 0], "mat": "pit"}
        self.refused(dict(part, part="rivet"), "plates[0].fits[0].part: 'rivet' is no part of the fittings kit", "bolt, slot, pit, vents, access_port, port_bolts, handle, eye, louvres")
        self.refused(dict(part, part=["pit"]), "plates[0].fits[0].part")
        self.refused(dict(part, params="w=9"), "plates[0].fits[0].params: kit 'fittings' part 'pit' param 'w' = 9.0 is outside [0.005, 2]")
        self.refused(dict(part, params="wide=1"), "plates[0].fits[0].params", "has no param 'wide'")
        self.refused(dict(part, params="w"), "plates[0].fits[0].params", "is not name=value")
        self.refused(dict(part, params="w=0.1;" + " " * 256), "plates[0].fits[0].params: wants")
        self.refused(dict(part, params=3), "plates[0].fits[0].params: wants")
        self.refused(dict(part, mat="m" * 64), "plates[0].fits[0].mat")
        self.refused({k: v for k, v in part.items() if k != "mat"}, "plates[0].fits[0].mat: missing")
        self.refused(dict(part, roll=361), "plates[0].fits[0].roll")
        self.refused(dict(part, height=1), "plates[0].fits[0].height: unknown key")
        self.refused(part, "plates[0].fits[0]: a fit stands on a face", slab=None)
        self.refused(dict(part, part="louvres", params="w=0.1; frame=0.3"), "plates[0].fits[0]: kit 'fittings' part 'louvres'", "every size must be above 0")
        bolts = {"kind": "bolts", "inset": 0.04, "spacing": 0.2, "mat": "gunmetal"}
        self.refused(bolts, "plates[0].fits[0]: a bolts row stands along a slab's outline; this row is no slab", slab=None, face={"at": [0, 1, 0], "normal": [0, 1, 0]})
        self.refused(dict(bolts, mat="m" * 64), "plates[0].fits[0].mat")
        self.refused(dict(bolts, spacing=0), "plates[0].fits[0].spacing")
        self.refused(dict(bolts, params="r=1"), "plates[0].fits[0].params: kit 'fittings' part 'bolt' param 'r'")
        self.refused(dict(STEP, mat="m" * 64), "plates[0].fits[0].mat")
        self.refused(dict(STEP, bolt_mat=""), "plates[0].fits[0].bolt_mat")
        self.refused(dict(STEP, outline=STEP["outline"][:2]), "plates[0].fits[0].outline: wants 3 to 64 entries")
        self.refused(dict(STEP, outline=[[0, 0], [0.3, 0.3], [0.3, 0], [0, 0.2]]), "plates[0].fits[0].outline: the outline crosses itself")
        self.refused(dict(STEP, outline=[[0, 0], [0.1, 0], [0.1, 0.1]]), "plates[0].fits[0].outline: under 0.02 m2")
        self.refused({k: v for k, v in STEP.items() if k != "lift"}, "plates[0].fits[0].lift: missing")
        plate.check(doc(row(slab=RIM, fits=[part, dict(part), bolts, STEP])))            # geometry fits carry no name: two alike are two fits

    def test_check_writes_a_fit_s_defaults_in(self):
        fits = plate.check(doc(row(slab=RIM, fits=[{"kind": "part", "part": "eye", "at": [0, 0], "mat": "g"}, {"kind": "bolts", "inset": 0.04, "spacing": 0.2, "mat": "g"}, STEP])))["plates"][0]["fits"]
        self.assertEqual(fits[0], {"kind": "part", "part": "eye", "at": [0.0, 0.0], "roll": 0.0, "lift": 0.0, "params": "", "mat": "g"})
        self.assertEqual(fits[1], {"kind": "bolts", "inset": 0.04, "spacing": 0.2, "lift": 0.0, "params": "", "mat": "g"})
        self.assertEqual(fits[2], dict(STEP, outline=[[float(v) for v in p] for p in STEP["outline"]], bolt_mat="gunmetal"))
        self.assertEqual(plate.check({"schema": plate.SCHEMA, "plates": [dict(row(slab=RIM), fits=fits)]})["plates"][0]["fits"], fits)


@unittest.skipIf(np is None, "numpy is not installed")
class DeterminismTests(unittest.TestCase):
    def test_the_table_and_the_side_are_the_only_inputs(self):
        self.assertEqual(list(inspect.signature(plate.build).parameters), ["table", "side"])
        self.assertEqual(list(inspect.signature(plate.check).parameters), ["document"])

    def test_build_leaves_the_table_as_given(self):
        table = doc(row(slab=SLAB, clad=CLAD))
        kept = copy.deepcopy(table)
        plate.build(table)
        self.assertEqual(table, kept)

    def test_the_fixtures_build_to_one_hash_on_every_platform(self):
        made = hashlib.sha256()
        for mech in ("bastion", "paladin", "raptor"):
            for case in fixture(mech)["cases"]:
                for entry in plate.build(fixture(mech)["table"], case["side"]):
                    self.take(made, entry)
        for side in (1, -1):
            for entry in plate.build(doc(FITTED, dict(FITTED, name="Paired", clad=dict(CLAD, seed=[5, 9]))), side):
                self.take(made, entry)
        self.assertEqual(made.hexdigest(), HASH)

    @staticmethod
    def take(made, entry):
        made.update(entry["name"].encode())
        for name, mesh in [(key, entry[key]) for key in ("solid", "panels", "bolts")] + list(entry["fits"].items()):
            made.update(name.encode() if name in entry["fits"] else b"")
            made.update(np.round(mesh[0] / QUANTUM).astype("<i8").tobytes())
            made.update(json.dumps(mesh[1]).encode())
        for anchor in entry["anchors"]:
            made.update(json.dumps([anchor["kind"], anchor["name"], anchor["mirrored"], anchor.get("height")]).encode())
            made.update(np.round(np.array(anchor["matrix"]) / QUANTUM).astype("<i8").tobytes())


# Fixture plates the branch's truth cannot be met on, each with what it is held to instead:
#   float32  the branch solved the plate in float32 (mathutils); it stands up to 2e-6 m (solid) or 3e-5 m (panels) from the float64 solid:
#            held to the truth at FLOAT32
#   corner   the branch's massing.corners lost a true corner to its float32 inside test, so its solid lacks one corner plate.py has and its
#            clad is another solid's: held to the fixture's repaired truth (the branch's builder with that test at 1e-5 m), solid, facets,
#            panels and bolts, and its corners to the branch's plus that one
#   tie      two edges of the split facet are equally long and the branch's choice followed Blender's loop order, which differs between
#            the two sides of this row: solid, facets and counts held to the branch's truth, panels to the fixture's repaired truth (the
#            branch's clad cutting from the other of the two edges)
KNOWN = {("bastion", "Hull.Cheek.R"): "float32", ("bastion", "Hull.Cheek.L"): "float32", ("bastion", "Hull.BellySide.L"): "float32",
         ("bastion", "Hull.Quarter.R"): "corner", ("bastion", "Hull.Quarter.L"): "corner", ("bastion", "Hull.BellySide.R"): "tie",
         ("raptor", "Torso.Jaw1.L"): "float32", ("raptor", "Torso.Cheek.R"): "float32", ("raptor", "Torso.Cheek.L"): "float32",
         ("raptor", "Torso.Belt3.R"): "float32", ("raptor", "Torso.Belt3.L"): "float32"}
SOLID, PANELS = 1e-6, 1e-5                  # the cut's tolerances, metres
FLOAT32 = (4e-6, 4e-5)                      # for a KNOWN plate: a few float32 steps at 8 m, and the same through an inset
# Fixture plates the inset's edge event changes from the branch's truth, which has no such event: (mech, side, plate) to (bolts,
# panel corners dropped). A bolt ring with no room is no bolts, an edge of it that ran backwards is one bolt less, and heads under two
# radii apart are one. Each is held to this bolt count in place of the truth's; one whose panel outline dropped a corner (three
# vertices, one in each ring of the prism) is held to that vertex count and to no panel vertex of the truth. A plate may be KNOWN too.
EVENT = {("bastion", 1, "Hull.Cheek.R"): (32, 1), ("bastion", 1, "Hull.Cheek.L"): (32, 0), ("bastion", 1, "Hull.Quarter.R"): (29, 0),
         ("bastion", 1, "Hull.BellySide.R"): (10, 0), ("bastion", 1, "Hull.BellySide.L"): (10, 0),
         ("paladin", 1, "Thigh.Outer"): (11, 1), ("paladin", 1, "Thigh.Inner"): (9, 0), ("paladin", 1, "Shin.Greave"): (11, 0),
         ("paladin", 1, "Shin.Ankle"): (4, 0), ("paladin", 1, "Pelvis.Wing.R"): (3, 0), ("paladin", 1, "Pelvis.Wing.L"): (3, 0),
         ("paladin", 1, "Pelvis.Tail"): (0, 0), ("paladin", -1, "Thigh.Outer"): (11, 0), ("paladin", -1, "Thigh.Inner"): (8, 0),
         ("raptor", 1, "Torso.Jaw2.R"): (2, 0), ("raptor", 1, "Torso.Jaw2.L"): (2, 0), ("raptor", 1, "Torso.Jaw3.R"): (2, 0),
         ("raptor", 1, "Torso.Jaw3.L"): (2, 0), ("raptor", 1, "Torso.JawLip2.R"): (0, 0), ("raptor", 1, "Torso.JawLip2.L"): (0, 0),
         ("raptor", 1, "Torso.ShoulderDeck.R"): (3, 0), ("raptor", 1, "Torso.ShoulderDeck.L"): (3, 0), ("raptor", 1, "Torso.Belt1.R"): (0, 0),
         ("raptor", 1, "Torso.Belt1.L"): (0, 0), ("raptor", 1, "Torso.Belt2.R"): (0, 0), ("raptor", 1, "Torso.Belt2.L"): (0, 0),
         ("raptor", 1, "Torso.Lip2.R"): (0, 0), ("raptor", 1, "Torso.Lip2.L"): (0, 0), ("raptor", 1, "Torso.Hood1D.R"): (0, 0),
         ("raptor", 1, "Torso.Hood1D.L"): (0, 0), ("raptor", 1, "Torso.Hood1F.R"): (7, 0)}
# The three fixtures' builds as one sha256, of coordinates rounded to QUANTUM metres and of every face. Starfire (Windows 11, numpy
# 2.5.4) and Yggdrasil (Debian 13, numpy 2.2.4 on the system LAPACK) give this hash; their numbers (every coordinate and anchor
# matrix entry) differ in 3,318 of 61,965 by up to 2.7e-15 m and in no face. The hash also holds FITTED, a row of every fit kind,
# with one seed and with a pair, at both sides.
# QUANTUM is TIE: 3.7e5 times that, and 1e3 under the least difference KNOWN holds (1.06e-6 m).
QUANTUM = 1e-9
HELD = (816, 585, 1022)         # of 3,000 drawn convex rings: sharp corners held at MITER, rings that lost an edge, rings left empty
HASH = "3c06edcd530e41a4e7a3b6c089ebe52cc78bfa0b08458846993ad7822e37533d"


@unittest.skipIf(np is None, "numpy is not installed")
class ParityTests(unittest.TestCase):
    """plate.build against each branch's own builder: solid vertices as a set, facet count, panel vertices as a set,
    bolt count; a plate of EVENT to its bolt count there. Kills: an EVENT bolt count one off; the miter clamp 0.3 -> 0.5; the cut's share (0.36, 0.64) -> (0.3, 0.7); the lift-order coin
    removed; a slab's gap ignored (raptor); the clad of Hull.Quarter left out; Hull.BellySide.R's panels moved
    0.5 m. The outer test 0.97 -> 0.9 is CladTests' (no fixture facet stands between the two)."""

    def held(self, made, truth, solid, panels, event=None):
        bolts, dropped = event or (truth["bolts"], 0)
        self.assertEqual(made["report"]["facets"], truth["facets"])
        self.assertEqual(made["report"]["bolts"], bolts)
        self.assertEqual(len(made["panels"][0]), len(truth["panels"]) - 3 * dropped)
        self.assertEqual(len(made["solid"][0]), len(truth["solid"]))
        self.assertLessEqual(apart(made["solid"][0], truth["solid"]), solid)
        if not dropped:
            self.assertLessEqual(apart(made["panels"][0], truth["panels"]), panels)

    def parity(self, mech, plates):
        table, cases, repaired = fixture(mech)["table"], fixture(mech)["cases"], fixture(mech).get("repaired", {"truth": {}})["truth"]
        seen, events = 0, set()
        self.assertEqual(set(repaired), {name for (m, name), kind in KNOWN.items() if m == mech and kind != "float32"})
        for case in cases:
            built = {e["name"]: e for e in plate.build(table, case["side"])}
            for name, truth in case["truth"].items():
                made, known, event = built[name], KNOWN.get((mech, name)), EVENT.get((mech, case["side"], name))
                seen += 1
                branch = repaired[name] if known == "corner" else truth
                if made["report"]["bolts"] != branch["bolts"] or len(made["panels"][0]) != len(branch["panels"]):
                    events.add((mech, case["side"], name))
                with self.subTest(plate=name, side=case["side"]):
                    if known == "corner":
                        V, T = made["solid"][0], np.array(truth["solid"])
                        d = np.linalg.norm(V[:, None, :] - T[None, :, :], axis=2)
                        self.assertLess(float(d.min(axis=0).max()), FLOAT32[0])           # every corner of the branch's is one of these
                        self.assertEqual(int((d.min(axis=1) > 1e-3).sum()), 1)               # and one more, which the faces do bound
                        self.held(made, repaired[name], *FLOAT32, event)
                    elif known == "tie":
                        self.assertGreater(apart(made["panels"][0], truth["panels"]), 0.1)   # the branch cut from the other edge
                        self.held(made, dict(truth, panels=repaired[name]["panels"]), *FLOAT32, event)
                        self.assertEqual({key: repaired[name][key] for key in ("solid", "facets", "bolts")}, {key: truth[key] for key in ("solid", "facets", "bolts")})
                    else:
                        self.held(made, truth, *(FLOAT32 if known == "float32" else (SOLID, PANELS)), event)
        self.assertEqual(seen, plates)
        self.assertEqual(events, {key for key in EVENT if key[0] == mech})

    def test_bastion(self):
        self.parity("bastion", 23)

    def test_paladin(self):
        self.parity("paladin", 53)

    def test_raptor(self):
        self.parity("raptor", 50)

    def test_the_lost_corner_is_a_corner(self):
        table = plate.check(fixture("bastion")["table"])
        quarter = next(r for r in table["plates"] if r["name"] == "Hull.Quarter")
        points, _ = plate._row_points(quarter, "plates")
        planes = [(np.array(f["normal"]) / np.linalg.norm(f["normal"]), np.array(f["at"])) for f in quarter["faces"]]
        slack = np.array([[float(n @ (p - at)) for n, at in planes] for p in points])
        self.assertTrue((slack < 1e-9).all())                        # every corner is inside every face
        self.assertTrue(((np.abs(slack) < 1e-9).sum(axis=1) >= 3).all())    # and on three of them

    def test_no_ring_runs_backwards(self):
        """Every panel of every fixture plate, at both sides: its three rings and its bolts' ring turn left at every
        corner and do not cross, the rim's edges run the way the outline's do, and no two of its bolts' heads overlap.
        Kills: the edge event removed (bastion's Hull.Cheek first); the merge of near heads removed."""
        prism, bolt, heads, panels = plate.prism, plate.hex_bolt, [], 0

        def spy_prism(*args):
            heads.append([])
            return prism(*args)

        def spy_bolt(mesh, origin, x, y, z, r, depth):
            heads[-1].append((float(origin @ x), float(origin @ y), r))
            return bolt(mesh, origin, x, y, z, r, depth)
        with mock.patch.object(plate, "prism", spy_prism), mock.patch.object(plate, "hex_bolt", spy_bolt):
            for mech in ("bastion", "paladin", "raptor"):
                for side, name, table in sides(mech):
                    del heads[:]
                    drawn = list(rings(plate.build(table, side)[0]["panels"]))
                    self.assertEqual(len(drawn), len(heads))
                    for k, (three, ring) in enumerate(zip(drawn, heads)):
                        panels += 1
                        with self.subTest(mech=mech, side=side, plate=name, panel=k):
                            for one in three:
                                self.assertGreater(float(turns(one).min()), 0)
                                self.assertFalse(plate._crosses(one))
                            self.assertGreater(float(((np.roll(three[2], -1, axis=0) - three[2]) * (np.roll(three[0], -1, axis=0) - three[0])).sum(axis=1).min()), 0)
                            at = np.array([h[:2] for h in ring]).reshape(-1, 2)
                            if len(at) > 2:
                                self.assertGreater(float(turns(at).min()), 0)
                                self.assertFalse(plate._crosses(at))
                            for i in range(len(at)):
                                for j in range(i):
                                    self.assertGreaterEqual(float(np.linalg.norm(at[i] - at[j])), 2 * ring[0][2])
        self.assertEqual(panels, 128)


if __name__ == "__main__":
    unittest.main()
