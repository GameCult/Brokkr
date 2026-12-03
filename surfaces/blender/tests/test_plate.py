"""Hard plate tests. No Blender: brokkr_kitbash/plate.py against solids with known corners and against the three mech
tracks' own builders (fixtures/plates_*.json: each a table and the truth its branch's builder made in Blender 5.3).

Run: python3 -m unittest discover -s surfaces/blender/tests -v     (needs numpy; skipped without it)

The truth is float32 (mathutils and Blender meshes) and plate.py is float64; KNOWN lists every fixture plate where
that, a corner the branch's builder lost, or a tie Blender's mesh order decided keeps the two apart, with what it
is held to instead.
"""
from __future__ import annotations

import copy
import hashlib
import importlib
import inspect
import json
import math
import sys
import types
import unittest
from pathlib import Path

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

    def test_no_default_seed(self):
        self.refused(doc(row(slab=SLAB, clad={k: v for k, v in CLAD.items() if k != "seed"})), "plates[0].clad.seed")
        self.refused(doc(row(slab=SLAB, clad=dict(CLAD, seed=1.5))), "plates[0].clad.seed")

    def test_up_along_the_normal(self):
        self.refused(doc(row(slab=dict(SLAB, normal=[0, 0, 1]))), "plates[0].slab.normal")
        plate.check(doc(row(slab=dict(SLAB, normal=[0, 0, 1], up=[0, 1, 0]))))

    def test_unknown_fit_kind(self):
        with self.assertRaises(plate.PlateError) as caught:
            plate.check(doc(row(slab=SLAB, fits=[{"kind": "bolts", "at": [0, 0]}])))
        self.assertIn("plates[0].fits[0].kind", str(caught.exception))
        self.assertIn("mark, hose_port", str(caught.exception))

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
        self.assertEqual(made["report"], {"corners": 8, "facets": 6, "panels": 0, "bolts": 0})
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

    def test_a_pair_of_seeds_draws_each_side_on_its_own_solid(self):
        pair = plate.build(doc(row(sides="both", clad=dict(CLAD, facets="all", seed=[5, 5]))))
        self.assertGreater(apart(across(pair[0]["panels"])[0], pair[1]["panels"][0]), 0.1)
        self.assertEqual(pair[1]["panels"][0].tobytes(), plate.build(doc(row(clad=dict(CLAD, facets="all"))), -1)[0]["panels"][0].tobytes())

    def test_a_split_facet_takes_two_panels_and_a_whole_one_a_panel(self):
        made = plate.build(doc(row(clad=dict(CLAD, facets=[{"n": [0, 0, 1], "cos": 0.9}], split=2.2))))[0]
        self.assertEqual(made["report"], {"corners": 8, "facets": 6, "panels": 2, "bolts": 8})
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
                    made.update(entry["name"].encode())
                    for key in ("solid", "panels", "bolts"):
                        made.update(np.round(entry[key][0] / QUANTUM).astype("<i8").tobytes())
                        made.update(json.dumps(entry[key][1]).encode())
                    for anchor in entry["anchors"]:
                        made.update(json.dumps([anchor["kind"], anchor["name"], anchor["mirrored"], anchor.get("height")]).encode())
                        made.update(np.round(np.array(anchor["matrix"]) / QUANTUM).astype("<i8").tobytes())
        self.assertEqual(made.hexdigest(), HASH)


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
# Panels whose outline crosses itself: the inset passes the two ends of a short edge over each other, as the branches' own inset does.
# Blender fills such a cap by where its loop starts, and a facet's loop starts at plate.py's least vertex but at Blender's own in a
# branch's mesh: that is the whole of Hull.Cheek.R's difference in a render (109 pixels at 1024 from above, vertices 2e-6 m apart).
CROSSED = {("bastion", 1, "Hull.Cheek.R", 4), ("paladin", 1, "Thigh.Outer", 0)}        # (mech, side, plate, panel)
# The three fixtures' builds as one sha256, of coordinates rounded to QUANTUM metres and of every face. Starfire (Windows 11, numpy
# 2.5.4) and Yggdrasil (Debian 13, numpy 2.2.4 on the system LAPACK) give this hash; their coordinates differ in 3,221 of 34,359 by up
# to 2.7e-15 m and in no face. QUANTUM is TIE: 3.7e5 times that, and 1e3 under the least difference KNOWN holds (1.06e-6 m).
QUANTUM = 1e-9
HASH = "ff870b40db0baac928dd6462260e92e8c4e1ebb77f80adc15e1aff551fe41f0e"


@unittest.skipIf(np is None, "numpy is not installed")
class ParityTests(unittest.TestCase):
    """plate.build against each branch's own builder: solid vertices as a set, facet count, panel vertices as a set,
    bolt count. Kills: the miter clamp 0.3 -> 0.5; the cut's share (0.36, 0.64) -> (0.3, 0.7); the lift-order coin
    removed; a slab's gap ignored (raptor); the clad of Hull.Quarter left out; Hull.BellySide.R's panels moved
    0.5 m. The outer test 0.97 -> 0.9 is CladTests' (no fixture facet stands between the two)."""

    def held(self, made, truth, solid, panels):
        self.assertEqual(made["report"]["facets"], truth["facets"])
        self.assertEqual(made["report"]["bolts"], truth["bolts"])
        self.assertEqual(len(made["panels"][0]), len(truth["panels"]))
        self.assertEqual(len(made["solid"][0]), len(truth["solid"]))
        self.assertLessEqual(apart(made["solid"][0], truth["solid"]), solid)
        self.assertLessEqual(apart(made["panels"][0], truth["panels"]), panels)

    def parity(self, mech, plates):
        table, cases, repaired = fixture(mech)["table"], fixture(mech)["cases"], fixture(mech).get("repaired", {"truth": {}})["truth"]
        seen = 0
        self.assertEqual(set(repaired), {name for (m, name), kind in KNOWN.items() if m == mech and kind != "float32"})
        for case in cases:
            built = {e["name"]: e for e in plate.build(table, case["side"])}
            for name, truth in case["truth"].items():
                made, known = built[name], KNOWN.get((mech, name))
                seen += 1
                with self.subTest(plate=name, side=case["side"]):
                    if known == "corner":
                        V, T = made["solid"][0], np.array(truth["solid"])
                        d = np.linalg.norm(V[:, None, :] - T[None, :, :], axis=2)
                        self.assertLess(float(d.min(axis=0).max()), FLOAT32[0])           # every corner of the branch's is one of these
                        self.assertEqual(int((d.min(axis=1) > 1e-3).sum()), 1)               # and one more, which the faces do bound
                        self.held(made, repaired[name], *FLOAT32)
                    elif known == "tie":
                        self.assertGreater(apart(made["panels"][0], truth["panels"]), 0.1)   # the branch cut from the other edge
                        self.held(made, dict(truth, panels=repaired[name]["panels"]), *FLOAT32)
                        self.assertEqual({key: repaired[name][key] for key in ("solid", "facets", "bolts")}, {key: truth[key] for key in ("solid", "facets", "bolts")})
                    else:
                        self.held(made, truth, *(FLOAT32 if known == "float32" else (SOLID, PANELS)))
        self.assertEqual(seen, plates)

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

    def test_the_panels_whose_outline_crosses_itself(self):
        crossed = set()
        for mech in ("bastion", "paladin", "raptor"):
            for case in fixture(mech)["cases"]:
                for entry in plate.build(fixture(mech)["table"], case["side"]):
                    if entry["name"] in case["truth"]:
                        crossed |= {(mech, case["side"], entry["name"], k) for k, three in enumerate(rings(entry["panels"])) if any(plate._crosses(ring) for ring in three)}
        self.assertEqual(crossed, CROSSED)


if __name__ == "__main__":
    unittest.main()
