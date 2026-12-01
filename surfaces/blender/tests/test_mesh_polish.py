"""Mesh polish tests. No Blender: the arithmetic in brokkr_mesh_polish/core.py on small hand-built meshes and
textures, the host action file against Brokkr's own checker, and the turntable recipe against the action table.

Run: python3 -m unittest discover -s surfaces/blender/tests -v     (needs numpy; skipped without it)
The operators around this arithmetic are exercised in a real Blender by tests/live/mesh_polish.py.

Bounds follow lodur:ruling:deterministic-bound-margin: each sits at the geometric mean of the shipped reading
and the reading of the nearest mutant named beside it, and both are at least 1.2 away.
"""
from __future__ import annotations

import importlib.util
import json
import math
import sys
import types
import unittest
from pathlib import Path

SURFACE = Path(__file__).resolve().parents[1]
package = types.ModuleType("brokkr_bridge")
package.__path__ = [str(SURFACE / "brokkr_bridge")]
sys.modules.setdefault("brokkr_bridge", package)
from brokkr_bridge import action_table as at  # noqa: E402

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


turntable = load("turntable_recipe", SURFACE / "tools" / "turntable_recipe.py")
private_dirs = load("private_dirs", SURFACE / "tools" / "private_dirs.py")
core = load("brokkr_mesh_polish_core", SURFACE / "brokkr_mesh_polish" / "core.py") if np is not None else None


def quad_strip(count: int, fold_after: int | None = None):
    """count unit quads along x as 2 * count triangles, every triangle with its own three vertices (as a glTF
    import leaves a seamed mesh). After fold_after quads the strip turns straight up: a 90 degree concave fold
    seen from above."""
    V, T = [], []
    for i in range(count):
        def at_station(s):
            if fold_after is None or s <= fold_after:
                return (float(s), 0.0)
            return (float(fold_after), float(s - fold_after))
        (x0, z0), (x1, z1) = at_station(i), at_station(i + 1)
        corners = [(x0, 0.0, z0), (x1, 0.0, z1), (x1, 1.0, z1), (x0, 1.0, z0)]
        for tri in ((0, 1, 2), (0, 2, 3)):
            T.append([len(V), len(V) + 1, len(V) + 2])
            V.extend(corners[k] for k in tri)
    return np.array(V, dtype=float), np.array(T, dtype=np.int64)


@unittest.skipIf(np is None, "numpy is not installed")
class TopologyTests(unittest.TestCase):
    def test_weld_joins_split_vertices_so_only_the_rim_is_open(self):
        V, T = quad_strip(3)
        _, TW = core.weld(V, T, 1e-6)
        census = core.edge_census(TW)
        self.assertEqual(census["boundaryEdges"], 8)  # the rim of a 3 x 1 strip; unwelded, all 18 edges are open
        self.assertEqual(census["nonManifoldEdges"], 0)
        self.assertEqual(len(np.unique(core.triangle_components(TW))), 1)

    def test_three_triangles_on_one_edge_are_non_manifold(self):
        V = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1]], dtype=float)
        T = np.array([[0, 1, 2], [0, 1, 3], [0, 1, 4]])
        self.assertEqual(core.edge_census(T)["nonManifoldEdges"], 1)
        report = core.audit(V, T, None)
        self.assertEqual((report["nonManifoldEdges"], report["shells"], report["triangles"]), (1, 1, 3))

    def test_separate_pieces_are_separate_shells(self):
        V, T = quad_strip(2)
        V2 = np.concatenate([V, V + [0, 5, 0]])
        T2 = np.concatenate([T, T + len(V)])
        report = core.audit(V2, T2, None)
        self.assertEqual(report["shells"], 2)
        self.assertEqual(report["shellTriangles"], [4, 4])

    def test_a_triangle_the_weld_collapses_adds_no_edges(self):
        V, T = quad_strip(3)
        sliver = np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [1.0, 1.0, 0.0]])  # two corners weld into one
        _, TW = core.weld(np.concatenate([V, sliver]), np.concatenate([T, [[len(V), len(V) + 1, len(V) + 2]]]), 1e-6)
        census = core.edge_census(TW)
        self.assertEqual((census["collapsedTriangles"], census["boundaryEdges"], census["nonManifoldEdges"]), (1, 8, 0))

    def test_winding_against_shading_normals_is_counted_per_triangle(self):
        V, T = quad_strip(3)  # every triangle faces +z
        up = np.tile([0.0, 0.0, 1.0], (len(T), 3, 1))
        self.assertEqual(int(core.winding_against(V, T, up).sum()), 0)
        mixed = T.copy()
        mixed[:2] = mixed[:2, ::-1]  # two triangles wound the other way, their shading normals still up
        self.assertEqual(core.winding_against(V, mixed, up).tolist(), [True, True, False, False, False, False])
        self.assertEqual(core.audit(V, mixed, None, CN=up)["windingAgainstNormals"], 2)
        self.assertNotIn("windingAgainstNormals", core.audit(V, mixed, None))

    def test_components_follow_long_chains(self):
        pairs = np.array([[i, i + 1] for i in range(999)])
        self.assertEqual(len(np.unique(core.components(1000, pairs[::-1]))), 1)
        self.assertEqual(len(np.unique(core.components(1000, pairs[:500]))), 500)


@unittest.skipIf(np is None, "numpy is not installed")
class UvTests(unittest.TestCase):
    SQUARE_V = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], dtype=float)
    SQUARE_T = np.array([[0, 1, 2], [0, 2, 3]])
    SQUARE_UV = np.array([[[0, 0], [1, 0], [1, 1]], [[0, 0], [1, 1], [0, 1]]], dtype=float)

    def test_a_square_filling_the_texture_has_full_coverage_no_overlap_and_density_of_the_texture_size(self):
        report = core.audit(self.SQUARE_V, self.SQUARE_T, self.SQUARE_UV, texture_size=1024, raster=128)
        self.assertAlmostEqual(report["uvCoverage"], 1.0, places=2)
        self.assertLess(report["uvOverlap"], 0.02)  # only texel centres exactly on the shared diagonal
        self.assertAlmostEqual(report["texelDensityMedian"], 1024.0, places=3)
        self.assertAlmostEqual(report["texelDensitySpread"], 1.0, places=6)
        self.assertEqual((report["uvIslands"], report["uvMirroredTriangles"]), (1, 0))

    def test_a_seam_in_uv_space_makes_two_islands_of_one_surface(self):
        apart = self.SQUARE_UV * 0.4
        apart[1] += 0.5  # the second triangle's UVs moved away: the 3D edge is shared, the UV edge is not
        self.assertEqual(core.audit(self.SQUARE_V, self.SQUARE_T, apart, 1024, raster=64)["uvIslands"], 2)
        self.assertEqual(core.audit(self.SQUARE_V, self.SQUARE_T, self.SQUARE_UV * 0.4, 1024, raster=64)["uvIslands"], 1)

    def test_texel_density_is_weighted_by_surface_area(self):
        # one large triangle at 1024 texels per unit and four tiny ones at 4096: by count the median is 4096, by area 1024
        tiny = np.array([[0, 0, 0], [0.01, 0, 0], [0, 0.01, 0]], dtype=float)
        V = np.concatenate([self.SQUARE_V[[0, 1, 2]] * 0.5] + [tiny + [2 + i, 0, 0] for i in range(4)])
        T = np.arange(15).reshape(5, 3)
        UV = np.concatenate([self.SQUARE_UV[:1] * 0.5] + [tiny[None, :, :2] * 4 + [0.6 + 0.05 * i, 0.6] for i in range(4)])
        report = core.audit(V, T, UV, texture_size=1024, raster=64)
        self.assertAlmostEqual(report["texelDensityMedian"], 1024.0, places=3)
        self.assertAlmostEqual(report["texelDensityP95"], 1024.0, places=3)

    def test_mirrored_texture_is_judged_against_the_shading_normals_not_the_winding(self):
        up = np.tile([0.0, 0.0, 1.0], (2, 3, 1))
        wound_back = self.SQUARE_T[:, ::-1]
        uv_back = self.SQUARE_UV[:, ::-1]  # the same texel at each vertex, listed in the reversed corner order
        report = core.audit(self.SQUARE_V, wound_back, uv_back, 1024, raster=64, CN=up)
        self.assertEqual((report["windingAgainstNormals"], report["uvMirroredTriangles"]), (2, 0))  # culled, but not mirrored
        mirrored = self.SQUARE_UV.copy()
        mirrored[..., 0] = 1 - mirrored[..., 0]
        report = core.audit(self.SQUARE_V, self.SQUARE_T, mirrored, 1024, raster=64, CN=up)
        self.assertEqual((report["windingAgainstNormals"], report["uvMirroredTriangles"]), (0, 2))  # drawn, and mirrored

    def test_two_triangles_on_the_same_texels_overlap(self):
        stacked = np.array([self.SQUARE_UV[0], self.SQUARE_UV[0]])
        report = core.audit(self.SQUARE_V, self.SQUARE_T, stacked, texture_size=1024, raster=128)
        self.assertGreater(report["uvOverlap"], 0.98)

    def test_a_mirrored_island_counts_as_flipped_and_half_the_area_doubles_nothing_but_density(self):
        mirrored = self.SQUARE_UV.copy()
        mirrored[..., 0] = 1 - mirrored[..., 0]
        self.assertEqual(core.audit(self.SQUARE_V, self.SQUARE_T, mirrored, 1024, raster=64)["uvMirroredTriangles"], 2)
        half = core.audit(self.SQUARE_V, self.SQUARE_T, self.SQUARE_UV * 0.5, 1024, raster=64)
        self.assertAlmostEqual(half["texelDensityMedian"], 512.0, places=3)
        self.assertAlmostEqual(half["uvCoverage"], 0.25, places=2)

    def test_rasterize_gives_each_texel_its_triangle_and_weights(self):
        owner, bary, cover = core.rasterize(self.SQUARE_UV, 8)
        self.assertEqual(owner[0, 7], 0)  # low v, high u: the first triangle
        self.assertEqual(owner[7, 0], 1)
        self.assertTrue(np.allclose(bary.sum(axis=2)[owner >= 0], 1.0, atol=1e-5))
        position = core.interpolate(owner, bary, self.SQUARE_V[self.SQUARE_T])
        self.assertTrue(np.allclose(position[2, 5, :2], [(5 + 0.5) / 8, (2 + 0.5) / 8], atol=1e-5))


@unittest.skipIf(np is None, "numpy is not installed")
class OrientTests(unittest.TestCase):
    def test_principal_frame_puts_the_long_side_on_x_and_the_thin_side_on_z(self):
        V, T = quad_strip(6)  # 6 x 1 x 0
        turn = np.array([[0.36, 0.48, -0.8], [-0.8, 0.6, 0.0], [0.48, 0.64, 0.6]])  # a rotation
        centre, R = core.principal_frame(V @ turn.T + [3, -2, 5], T)
        local = (V @ turn.T + [3, -2, 5] - centre) @ R.T
        extent = local.max(axis=0) - local.min(axis=0)
        # the diagonal split of each quad skews the area-weighted axes by under a degree
        self.assertTrue(np.allclose(extent, [6, 1, 0], atol=0.08))
        self.assertLess(extent[2], 1e-9)
        self.assertAlmostEqual(float(np.linalg.det(R)), 1.0, places=9)

    def test_principal_frame_is_a_rotation_for_a_shape_and_for_its_mirror_image(self):
        rng = np.random.default_rng(4)
        V = rng.random((60, 3)) * [5.0, 2.0, 1.0]
        T = rng.integers(0, 60, size=(40, 3))
        T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]
        determinants = [float(np.linalg.det(core.principal_frame(V * flip, T)[1])) for flip in ([1, 1, 1], [-1, 1, 1], [1, -1, 1], [1, 1, -1])]
        self.assertTrue(np.allclose(determinants, 1.0), determinants)  # never a reflection: it would turn the mesh inside out

    def test_mirror_error_is_about_the_axis_asked(self):
        rng = np.random.default_rng(1)
        half = rng.random((400, 3))
        about_y = np.concatenate([half, half * [1, -1, 1]]) + [0.7, 0.0, 0.3]  # a mirror across y = 0 only
        self.assertEqual(core.mirror_error(about_y, 1), 0.0)
        self.assertGreater(core.mirror_error(about_y, 0), 0.05)
        self.assertGreater(core.mirror_error(about_y, 2), 0.05)

    def test_mirror_error_tells_a_symmetric_cloud_from_a_lopsided_one(self):
        rng = np.random.default_rng(1)
        half = rng.random((400, 3))
        symmetric = np.concatenate([half, half * [-1, 1, 1]])
        lopsided = np.concatenate([half, half * [-0.3, 1, 1] - [0.4, 0, 0]])
        shipped, mutant = core.mirror_error(symmetric, 0), core.mirror_error(lopsided, 0)
        # shipped 0.0 exactly (every mirrored sample is itself a point); the lopsided cloud reads 0.0426
        self.assertEqual(shipped, 0.0)
        self.assertGreater(mutant, 0.0426 / 1.2)


@unittest.skipIf(np is None, "numpy is not installed")
class PartTests(unittest.TestCase):
    def grown(self, crease_cost: float):
        V, T = quad_strip(10, fold_after=7)
        _, TW = core.weld(V, T, 1e-6)
        pairs = core.face_adjacency(TW)
        costs = core.crease_costs(V, T, pairs, crease_cost)
        part, cost = core.grow_parts(len(T), pairs, costs, [(0, 0), (len(T) - 1, 1)])
        return part, cost

    def test_parts_stop_at_a_sharp_concave_crease(self):
        part, _ = self.grown(40.0)
        self.assertEqual(part.tolist(), [0] * 14 + [1] * 6)  # the fold is after quad 7: 14 triangles before it

    def test_without_crease_cost_parts_split_by_distance_alone(self):
        part, _ = self.grown(0.0)
        self.assertEqual(part.tolist(), [0] * 10 + [1] * 10)

    def test_a_convex_fold_costs_nothing(self):
        V, T = quad_strip(10, fold_after=7)
        V[:, 2] *= -1  # the same strip folded down, normals unchanged: convex seen from the side they face
        _, TW = core.weld(V, T, 1e-6)
        pairs = core.face_adjacency(TW)
        part, _ = core.grow_parts(len(T), pairs, core.crease_costs(V, T, pairs, 40.0), [(0, 0), (len(T) - 1, 1)])
        self.assertEqual(int((part == 0).sum()), 10)

    def test_a_bowl_of_gentle_folds_costs_far_less_than_one_sharp_crease_of_the_same_turn(self):
        def crease_total(turns):  # a strip of quads that turns upward by these degrees after each quad
            V, T, x, z, heading = [], [], 0.0, 0.0, 0.0
            for turn in [0.0] + turns:
                heading += math.radians(turn)
                x1, z1 = x + math.cos(heading), z + math.sin(heading)
                corners = [(x, 0.0, z), (x1, 0.0, z1), (x1, 1.0, z1), (x, 1.0, z)]
                for tri in ((0, 1, 2), (0, 2, 3)):
                    T.append([len(V), len(V) + 1, len(V) + 2])
                    V.extend(corners[k] for k in tri)
                x, z = x1, z1
            V, T = np.array(V), np.array(T, dtype=np.int64)
            _, TW = core.weld(V, T, 1e-6)
            pairs = core.face_adjacency(TW)
            return float((core.crease_costs(V, T, pairs, 1.0) - core.crease_costs(V, T, pairs, 0.0)).sum())

        sharp, gentle = crease_total([90.0]), crease_total([10.0] * 9)
        # shipped ratio 9.0 (the square: 0.5 ** 2 against 9 * (1 / 18) ** 2); a cost linear in the fold reads 1.0. Bound 3.
        self.assertGreater(sharp / gentle, 3.0 * 1.2)
        self.assertAlmostEqual(sharp, 0.25, places=9)

    def test_unseeded_shells_are_unreached_and_several_seeds_may_name_one_part(self):
        V, T = quad_strip(2)
        V2, T2 = np.concatenate([V, V + [0, 5, 0]]), np.concatenate([T, T + len(V)])
        _, TW = core.weld(V2, T2, 1e-6)
        pairs = core.face_adjacency(TW)
        part, cost = core.grow_parts(len(T2), pairs, core.crease_costs(V2, T2, pairs, 1.0), [(0, 0), (3, 0)])
        self.assertEqual(part.tolist(), [0, 0, 0, 0, -1, -1, -1, -1])
        self.assertTrue(np.isinf(cost[4:]).all())

    def test_seed_text(self):
        self.assertEqual(core.parse_seeds("hull=0,0,0; pod 1=1,-2.5,3e-1;"), [("hull", (0.0, 0.0, 0.0)), ("pod 1", (1.0, -2.5, 0.3))])
        for bad in ("", "hull", "hull=1,2", "=1,2,3", "hull=a,b,c"):
            with self.assertRaises(ValueError):
                core.parse_seeds(bad)


@unittest.skipIf(np is None, "numpy is not installed")
class DelightTests(unittest.TestCase):
    """A synthetic bake: 40000 surface samples, pale paint with a tenth of it dark machinery (same hue), lit by
    a sky brighter above than below and dimmed by occlusion."""

    def setUp(self):
        rng = np.random.default_rng(7)
        count = 40000
        normals = rng.normal(size=(count, 3))
        self.normals = normals / np.linalg.norm(normals, axis=1, keepdims=True)
        self.occlusion = rng.uniform(0.1, 1.0, count)
        self.light = (0.55 + 0.45 * self.normals[:, 2]) * self.occlusion ** 0.7 + 0.05
        self.paint = np.where(rng.random(count) < 0.1, 0.08, 0.8)
        self.rgb = (self.paint * self.light)[:, None] * np.array([1.0, 0.97, 0.9])
        self.basis = core.shading_basis(self.normals, self.occlusion)
        self.log_l = np.log(core.luminance(self.rgb) + 1e-4)
        self.clusters = core.chroma_clusters(self.rgb, 1)

    def delit(self, weights):
        gain = core.delight_gain(self.basis, weights, 1.0, 8.0)
        return np.log(core.luminance(self.rgb * gain[:, None]) + 1e-4)

    def test_the_fit_finds_the_light_and_dividing_it_out_levels_up_and_down(self):
        weights, explained = core.fit_shading(self.log_l, self.basis, self.clusters)
        before = core.lighting_signature(self.log_l, self.normals, self.occlusion)
        after = core.lighting_signature(self.delit(weights), self.normals, self.occlusion)
        self.assertGreater(explained, 0.2)
        # up/down ratio: shipped 1.029; with no correction (a gain of 1) 3.323. Bound sqrt(1.029 * 3.323) = 1.849.
        self.assertGreater(before["upDownLuminanceRatio"], 1.849 * 1.2)
        self.assertLess(after["upDownLuminanceRatio"], 1.849 / 1.2)
        # occlusion correlation: shipped 0.0032; uncorrected 0.356. Bound sqrt(0.0032 * 0.356) = 0.0337.
        self.assertGreater(before["occlusionCorrelation"], 0.0337 * 1.2)
        self.assertLess(abs(after["occlusionCorrelation"]), 0.0337 / 1.2)

    def test_dark_paint_in_crevices_is_not_read_as_shadow(self):
        # All the dark machinery sits in the occluded third. A mean fit (expectile 0.5) reads it as shadow and
        # overstates the occlusion weight; the envelope fit follows the pale paint.
        crevice = self.occlusion < 0.4
        paint = np.where(crevice & (np.random.default_rng(3).random(len(crevice)) < 0.6), 0.08, 0.8)
        rgb = (paint * self.light)[:, None] * np.array([1.0, 0.97, 0.9])
        log_l = np.log(core.luminance(rgb) + 1e-4)
        true_weight = 0.7  # light ~ occlusion ** 0.7, up to the small ambient floor
        envelope, _ = core.fit_shading(log_l, self.basis, self.clusters)
        mean, _ = core.fit_shading(log_l, self.basis, self.clusters, expectile=0.5)
        # occlusion weight: shipped 0.921, mean-fit mutant 1.502. Bound sqrt(0.921 * 1.502) = 1.176.
        self.assertLess(envelope[-1], 1.176 / 1.2)
        self.assertGreater(mean[-1], 1.176 * 1.2)
        self.assertGreater(envelope[-1], true_weight * 0.8)

    def test_gain_leaves_the_lit_side_alone_and_respects_the_limit(self):
        weights, _ = core.fit_shading(self.log_l, self.basis, self.clusters)
        gain = core.delight_gain(self.basis, weights, 1.0, 3.0)
        self.assertLessEqual(float(gain.max()), 3.0)
        self.assertGreaterEqual(float(gain.min()), 1 / 3.0 - 1e-12)
        light = self.basis @ weights
        reference = np.abs(light - np.percentile(light, 90)) < 0.01  # the surface the light favoured
        self.assertTrue(np.allclose(gain[reference], 1.0, atol=0.011))
        self.assertGreater(float(np.median(gain[self.occlusion < 0.3])), 1.5)  # shaded surface is raised
        self.assertTrue(np.allclose(core.delight_gain(self.basis, weights, 0.0, 3.0), 1.0))

    def test_flat_paint_shows_no_light(self):
        flat = np.tile([0.5, 0.4, 0.3], (len(self.normals), 1)) * np.random.default_rng(5).uniform(0.9, 1.1, (len(self.normals), 1))
        _, explained = core.fit_shading(np.log(core.luminance(flat)), self.basis, core.chroma_clusters(flat, 1))
        self.assertLess(explained, 0.01)

    def test_chroma_clusters_ignore_brightness(self):
        teal, yellow = np.array([0.1, 0.4, 0.45]), np.array([0.8, 0.7, 0.1])
        shade = np.random.default_rng(2).uniform(0.1, 1.0, (200, 1))
        labels = core.chroma_clusters(np.concatenate([teal * shade, yellow * shade]), 2)
        self.assertEqual(len(set(labels[:200])), 1)
        self.assertEqual(len(set(labels[200:])), 1)
        self.assertNotEqual(labels[0], labels[200])

    def test_srgb_round_trip(self):
        values = np.linspace(0, 1, 101)
        self.assertTrue(np.allclose(core.linear_to_srgb(core.srgb_to_linear(values)), values, atol=1e-6))


@unittest.skipIf(np is None, "numpy is not installed")
class TextureFillTests(unittest.TestCase):
    def test_push_pull_fills_a_hole_from_its_surroundings_and_keeps_known_texels(self):
        image = np.zeros((32, 32, 3), dtype=np.float32)
        image[:, :16] = [0.2, 0.4, 0.6]
        image[:, 16:] = [0.6, 0.4, 0.2]
        known = np.ones((32, 32), dtype=bool)
        known[10:20, 2:10] = False
        holed = image.copy()
        holed[~known] = 9.0
        filled = core.push_pull(holed, known)
        self.assertTrue(np.array_equal(filled[known], image[known]))
        self.assertTrue(np.allclose(filled[12:18, 3:8], [0.2, 0.4, 0.6], atol=0.05))

    def test_push_pull_without_a_hole_or_without_anything_known_returns_the_image(self):
        image = np.random.default_rng(0).random((8, 8, 3)).astype(np.float32)
        self.assertTrue(np.array_equal(core.push_pull(image, np.ones((8, 8), dtype=bool)), image))
        self.assertTrue(np.array_equal(core.push_pull(image, np.zeros((8, 8), dtype=bool)), image))

    def test_marking_mask_takes_the_ink_and_leaves_the_panel(self):
        panel = np.full((40, 40, 3), [0.1, 0.35, 0.4], dtype=np.float32)
        panel += np.random.default_rng(0).normal(0, 0.01, panel.shape).astype(np.float32)
        panel[18:22, 8:30] = [0.85, 0.75, 0.2]  # a stroke of yellow lettering
        region = np.zeros((40, 40), dtype=bool)
        region[5:35, 5:35] = True
        mask = core.marking_mask(panel, region, 0.25, 1)
        self.assertTrue(mask[18:22, 8:30].all())
        self.assertEqual(int(mask.sum()), 4 * 22 + 2 * 22 + 2 * 4)  # the stroke grown by one texel edgewise, nothing else
        outside = np.zeros((40, 40), dtype=bool)
        self.assertFalse(core.marking_mask(panel, outside, 0.25, 1).any())

    def test_marking_mask_judges_against_the_median_so_heavy_lettering_does_not_move_the_panel_colour(self):
        panel = np.full((40, 40, 3), [0.1, 0.35, 0.4], dtype=np.float32)
        panel[:, ::3] = [0.95, 0.9, 0.3]  # a third of the region is lettering: the mean colour is 0.3 from the panel
        region = np.ones((40, 40), dtype=bool)
        mask = core.marking_mask(panel, region, 0.25, 0)
        self.assertTrue(np.array_equal(mask, np.repeat((np.arange(40) % 3 == 0)[None, :], 40, axis=0)))

    def test_srgb_known_values(self):
        self.assertTrue(np.allclose(core.srgb_to_linear(np.array([0.0, 0.04045, 0.5, 1.0])), [0.0, 0.0031308, 0.21404, 1.0], atol=2e-5))

    def test_box_blur_keeps_a_flat_field_and_spreads_a_point(self):
        flat = np.full((9, 9), 0.5)
        self.assertTrue(np.allclose(core.box_blur(flat, 2), 0.5))
        point = np.zeros((9, 9))
        point[4, 4] = 1.0
        blurred = core.box_blur(point, 1)
        self.assertTrue(np.allclose(blurred[3:6, 3:6], 1 / 9))
        self.assertAlmostEqual(float(blurred.sum()), 1.0, places=9)


class HostFileTests(unittest.TestCase):
    """brokkr_actions.json is the add-on's whole contract with Brokkr: it must pass Brokkr's own checker."""

    def setUp(self):
        self.document = json.loads((SURFACE / "brokkr_mesh_polish" / "brokkr_actions.json").read_text(encoding="utf-8"))

    def test_brokkr_admits_the_file(self):
        at.check_host(self.document, at.table()["charsets"])

    def test_every_row_names_an_operator_and_property_the_add_on_defines(self):
        source = (SURFACE / "brokkr_mesh_polish" / "__init__.py").read_text(encoding="utf-8")
        for row in self.document["actions"]:
            self.assertIn(f'bl_idname = "{row["name"]}"', source)
            self.assertEqual(row.get("result"), "brokkr_mesh_polish_result")
            body = source.split(f'bl_idname = "{row["name"]}"')[1].split("def work")[0]
            for field in row["fields"]:
                self.assertIn(f"    {field['name']}: bpy.props.", body, f"{row['name']}.{field['name']}")

    def test_a_valid_intent_is_admitted_and_a_bound_miss_is_refused(self):
        host = [{**row, "host": "brokkr_mesh_polish"} for row in self.document["actions"]]
        envelope = {"schema": "brokkr.blender.command_intent.v0", "commandId": "t-1", "requestedBy": "test/driver"}
        admitted = at.validate({**envelope, "action": "brokkr_mesh_polish.delight", "object_name": "Hull"}, host)
        self.assertEqual(admitted["object_name"], "Hull")
        with self.assertRaises(at.IntentInvalid):
            at.validate({**envelope, "action": "brokkr_mesh_polish.delight", "object_name": "Hull", "max_gain": 9}, host)
        with self.assertRaises(at.IntentInvalid):
            at.validate({**envelope, "action": "brokkr_mesh_polish.cut_parts", "object_name": "Hull"}, host)  # seeds required


class PrivateDirsTests(unittest.TestCase):
    """The guard a driver script runs before it touches Blender's user folders."""
    HOME = str(Path("/home/her"))
    APPDATA = str(Path("/users/her/AppData/Roaming"))

    def environ(self, **changes):
        base = {"BLENDER_USER_CONFIG": "/scratch/bl/cfg", "BLENDER_USER_EXTENSIONS": "/scratch/bl/ext",
                "BLENDER_USER_SCRIPTS": "/scratch/bl/scripts", "APPDATA": self.APPDATA}
        base.update(changes)
        return {k: v for k, v in base.items() if v is not None}

    def test_scratch_directories_pass(self):
        self.assertIsNone(private_dirs.refusal(self.environ(), self.HOME))
        used = {"CONFIG": "/scratch/bl/cfg", "EXTENSIONS": "/scratch/bl/ext", "SCRIPTS": "/scratch/bl/scripts"}
        self.assertIsNone(private_dirs.refusal(self.environ(), self.HOME, lambda kind: used[kind]))

    def test_an_unset_or_empty_variable_is_refused(self):
        for name in private_dirs.VARIABLES:
            for value in (None, ""):
                self.assertIn(name, private_dirs.refusal(self.environ(**{name: value}), self.HOME))

    def test_a_variable_pointing_into_her_own_blender_folders_is_refused(self):
        own = [str(Path(self.APPDATA) / "Blender Foundation" / "Blender" / "5.3" / "extensions"),
               str(Path(self.APPDATA) / "Blender Foundation"),
               str(Path(self.HOME) / ".config" / "blender" / "5.3" / "scripts"),
               str(Path(self.HOME) / "Library" / "Application Support" / "Blender" / "5.3" / "config")]
        for folder in own:
            for name in private_dirs.VARIABLES:
                refused = private_dirs.refusal(self.environ(**{name: folder}), self.HOME)
                self.assertIsNotNone(refused, folder)
                self.assertIn("own Blender folder", refused)
        beside = str(Path(self.APPDATA) / "Blender Foundation Scratch")  # a sibling that only shares a prefix
        self.assertIsNone(private_dirs.refusal(self.environ(BLENDER_USER_EXTENSIONS=beside), self.HOME))

    def test_a_blender_that_is_not_using_the_variables_is_refused(self):
        hers = str(Path(self.APPDATA) / "Blender Foundation" / "Blender" / "5.3")
        self.assertIn("refusing to touch it", private_dirs.refusal(self.environ(), self.HOME, lambda kind: hers))
        self.assertIn("refusing", private_dirs.refusal(self.environ(), self.HOME, lambda kind: ""))


class TurntableRecipeTests(unittest.TestCase):
    def test_every_pose_looks_at_the_origin_with_z_up(self):
        for azimuth in (0, 45, 90, 200, 315):
            for elevation in (-90, -30, 0, 25, 90):
                location, (rx, _, rz) = turntable.camera_pose(azimuth, elevation, 5.0)
                forward = (-math.sin(rx) * math.sin(rz), math.sin(rx) * math.cos(rz), -math.cos(rx))  # camera -Z after XYZ Euler (rx, 0, rz)
                for axis in range(3):
                    self.assertAlmostEqual(forward[axis], -location[axis] / 5.0, places=9)

    def test_every_intent_of_a_recipe_is_admitted_by_the_action_table(self):
        for look in ("lit", "flat"):
            recipe = turntable.recipe("ship.blend", "out", "ship", 0.7, 8, 25.0, 512, "BLENDER_EEVEE", look, "nibu/hands")
            renders = [i for i in recipe["intents"] if i["action"] == "renderStill"]
            self.assertEqual(len(renders), 10)  # eight around, top, bottom
            self.assertEqual(len({i["outputPath"] for i in renders}), 10)
            for index, intent in enumerate(recipe["intents"]):
                at.validate({"schema": "brokkr.blender.command_intent.v0", "commandId": f"t-{index}",
                             "requestedBy": recipe["requestedBy"], **intent}, [])

    def test_two_recipes_with_the_same_numbers_frame_identically(self):
        a = turntable.recipe("a.blend", "out", "a", 0.7, 4, 25.0, 512, "CYCLES", "lit", "nibu/hands")
        b = turntable.recipe("b.blend", "out", "b", 0.7, 4, 25.0, 512, "CYCLES", "lit", "nibu/hands")
        moves = lambda r: [i for i in r["intents"] if i["action"] in ("setObjectTransform", "setCamera")]
        self.assertEqual(moves(a), moves(b))


if __name__ == "__main__":
    unittest.main()
