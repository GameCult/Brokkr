"""Rig builder tests. No Blender: the arithmetic in brokkr_rig/core.py on a hand-built tube graph with one fork, the
host action file against Brokkr's own checker, and the shared cut-root formula.

Run: python3 -m unittest discover -s surfaces/blender/tests -v     (needs numpy; skipped without it)
The operators and the exporter hook are exercised in a real Blender by tests/live/rig.py; the runtime's own parse
of the GLB is Aetheria's SpringRigVerify.VerifyGlb.

Bounds follow lodur:ruling:deterministic-bound-margin: a deterministic reading is exact here, so each assertion is
the built value, and each names the mutant it kills.
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import re
import sys
import types
import unittest
from pathlib import Path

SURFACE = Path(__file__).resolve().parents[1]
for name in ("brokkr_bridge", "brokkr_mesh_polish"):
    package = types.ModuleType(name)
    package.__path__ = [str(SURFACE / name)]
    sys.modules.setdefault(name, package)
from brokkr_bridge import action_table as at  # noqa: E402

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

if np is not None:
    polish = importlib.import_module("brokkr_mesh_polish.core")
    spec = importlib.util.spec_from_file_location("brokkr_rig_core", SURFACE / "brokkr_rig" / "core.py")
    core = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(core)

BAND, TAU = 0.25, 0.1


def tube_graph(vein: bool = True, perm=None, trunk_stations: int = 9):
    """A body of three stations (thick), a trunk of nine stations along x that forks at station 5 into a branch of
    three along y, a short vein of two stations off the body (vein=True also adds a lone far
    ring joined by one long edge and a detached shell). Every station is two vertices 0.01 apart, so a
    ring is a handful of vertices. Distances from the body run .11 per trunk station: bands 0,0,1,1,2,2,3,3,3."""
    V, E, sd = [], [], []

    def station(x, y, thick=False):
        a = len(V)
        V.extend([(x, y, 0.0), (x, y, 0.01)])
        sd.extend([1.0 if thick else 0.01] * 2)
        E.append((a, a + 1))
        return a

    def join(a, b):
        E.extend([(a, b), (a + 1, b + 1), (a, b + 1), (a + 1, b)])

    body = [station(-0.2 + 0.1 * i, 0.0, True) for i in range(3)]
    for a, b in zip(body, body[1:]):
        join(a, b)
    trunk, last = [], body[-1]
    for k in range(1, trunk_stations + 1):
        trunk.append(station(0.11 * k, 0.0))
        join(last, trunk[-1])
        last = trunk[-1]
    branch, last = [], trunk[4]
    for k in range(1, 4):
        branch.append(station(0.55, 0.11 * k))
        join(last, branch[-1])
        last = branch[-1]
    veins, last = [], body[0]
    for k in range(1, 3) if vein else ():
        veins.append(station(-0.2, 0.11 * k))
        join(last, veins[-1])
        last = veins[-1]
    lone, shell = [], []
    if vein:
        a = len(V)
        V.extend([(-0.1, 0.9, 0.0), (-0.1, 0.9, 0.01)])
        sd.extend([0.01, 0.01])
        E.extend([(a, a + 1), (body[1], a), (body[1] + 1, a + 1)])
        lone = [a]
        b = len(V)
        V.extend([(0.3, 0.0, 0.6), (0.3, 0.0, 0.61)])
        sd.extend([0.01, 0.01])
        E.append((b, b + 1))
        shell = [b]
    V, E, sd = np.array(V), np.array(E), np.array(sd)
    if perm is not None:  # the same graph with its vertices numbered another way
        V2, sd2 = np.empty_like(V), np.empty_like(sd)
        V2[perm], sd2[perm] = V, sd
        V, E, sd = V2, perm[E], sd2
    return V, E, sd, {"body": body, "trunk": trunk, "branch": branch, "vein": veins, "lone": lone, "shell": shell}


def extract(fold_bands=1.5, min_joints=1, vein=True, perm=None, trunk_stations=9):
    V, E, sd, at_ = tube_graph(vein, perm, trunk_stations)
    return V, E, sd, at_, core.extract(V, E, sd, TAU, BAND, 0.0, fold_bands, min_joints)


class RingTests(unittest.TestCase):
    @unittest.skipIf(np is None, "numpy")
    def test_rings_make_the_tree(self):
        """Dies if a ring's parent is taken from its own band."""
        V, E, sd, s, f = extract(vein=False)
        self.assertEqual(int(f.body.sum()), 6)
        trunk_rings = [int(f.ring[s["trunk"][i]]) for i in (0, 2, 4, 6)]
        self.assertEqual([int(f.band[r]) for r in trunk_rings], [0, 1, 2, 3])
        self.assertEqual(len(f.parent), 5)
        self.assertEqual([int(f.parent[r]) for r in trunk_rings], [-1, trunk_rings[0], trunk_rings[1], trunk_rings[2]])
        branch_ring = int(f.ring[s["branch"][2]])
        self.assertNotEqual(branch_ring, trunk_rings[3])
        self.assertEqual(int(f.parent[branch_ring]), trunk_rings[2])
        self.assertEqual(int(f.band[branch_ring]), 3)
        self.assertEqual([int(r) for r in np.flatnonzero(f.parent < 0)], [trunk_rings[0]])
        for r in range(5):
            self.assertNotEqual(int(f.band[f.parent[r]]) if f.parent[r] >= 0 else -1, int(f.band[r]))

    @unittest.skipIf(np is None, "numpy")
    def test_main_path_and_tip(self):
        """Dies without the tip or with the branch as a second spring."""
        V, E, sd, s, f = extract(vein=False)
        self.assertEqual(len(f.chains), 1)
        chain = f.chains[0]
        trunk_rings = [int(f.ring[s["trunk"][i]]) for i in (0, 2, 4, 6)]
        self.assertEqual(chain.rings, trunk_rings)
        self.assertFalse(chain.folded)
        branch_ring = int(f.ring[s["branch"][2]])
        self.assertFalse(bool(f.on_main[branch_ring]))
        self.assertEqual(int(f.fork[branch_ring]), trunk_rings[2])
        springs = core.plan(V, sd, f, BAND)
        self.assertEqual(len(springs), 1)
        spring = springs[0]
        self.assertEqual(len(spring.pos), 5)  # four rings and the tip
        tip = s["trunk"][8]
        farthest = tip + int(np.argmax(f.d[[tip, tip + 1]]))
        self.assertTrue(np.allclose(spring.pos[-1], V[farthest]))
        self.assertGreater(float(np.linalg.norm(spring.pos[-1] - spring.pos[-2])), 0.0)
        # the side branch's vertices weight 1 to the fork's bone
        body_idx, body_w = np.zeros((len(V), 4), dtype=np.int64), np.zeros((len(V), 4))
        body_w[:, 0] = 1.0
        idx, w, start = core.tendril_weights(V, E, f, springs, body_idx, body_w, 1, BAND, 0.5)
        for v in (s["branch"][1], s["branch"][2]):
            self.assertEqual((int(idx[v, 0]), float(w[v, 0])), (start[0] + 2, 1.0))

    @unittest.skipIf(np is None, "numpy")
    def test_vein_folds(self):
        """Dies with fold off or fold always on."""
        for bands, folded in ((0.0, [False] * 3), (1.5, [False, False, True]), (4.0, [True] * 3)):  # trunk, a far lone ring, a vein
            *_, f = extract(fold_bands=bands)
            self.assertEqual(sorted(c.folded for c in f.chains), sorted(folded), bands)
        *_, f = extract(min_joints=3)
        self.assertEqual(sorted(c.folded for c in f.chains), [False, True, True])  # the vein has two rings, the lone ring one


    @unittest.skipIf(np is None, "numpy")
    def test_the_main_path_is_the_tallest_subtree_however_the_vertices_are_numbered(self):
        """Dies if the main path is the shortest subtree, or the lowest ring id. The long trunk (12 stations, six rings
        past the fork) is taller than the branch (one ring), so the height alone decides, never the size tie-break."""
        for seed in range(8):
            perm = np.random.default_rng(seed).permutation(len(tube_graph(False, trunk_stations=12)[0]))
            V, E, sd, s, f = extract(vein=False, perm=perm, trunk_stations=12)
            leaf = f.chains[0].rings[-1]
            self.assertIn(int(perm[s["trunk"][11]]), np.flatnonzero(f.ring == leaf).tolist(), seed)
            self.assertEqual(len(f.chains[0].rings), 6)

    @unittest.skipIf(np is None, "numpy")
    def test_a_mesh_with_no_thin_part_has_no_rings_and_no_chains(self):
        V, E, sd, s = tube_graph(False)
        f = core.extract(V, E, np.ones(len(V)), TAU, BAND, 0.0, 1.5, 1)
        self.assertEqual((len(f.parent), f.chains, int(f.body.sum())), (0, [], len(V)))
        self.assertEqual(core.plan(V, np.ones(len(V)), f, BAND), [])
        self.assertEqual(core.chain_gauges(f, E, [], len(V)), {"chainVertexShare": 0.0, "largestChainShare": 0.0, "fusedContacts": 0})
        idx, w, start = core.tendril_weights(V, E, f, [], np.zeros((len(V), 4), dtype=np.int64), np.eye(4)[[0] * len(V)], 1, BAND, 0.5)
        self.assertTrue((w[:, 0] == 1.0).all() and start == [])

    @unittest.skipIf(np is None, "numpy")
    def test_gauges_count_the_biggest_chain_the_total_and_only_edges_between_chains(self):
        """Dies if the largest share is the total, or fused contacts count edges inside one chain."""
        V, E, sd, s, f = extract()
        kept = [c.tree for c in f.chains if not c.folded]
        self.assertEqual(len(kept), 2)  # the trunk and the lone ring
        n = len(V)
        own = core.chain_gauges(f, E, kept, n)
        self.assertAlmostEqual(own["largestChainShare"], 24 / n)  # the trunk's 9 stations and the branch's 3, two vertices each
        self.assertAlmostEqual(own["chainVertexShare"], 26 / n)
        self.assertEqual(own["fusedContacts"], 0)  # trunk-branch edges are one chain
        crossed = np.vstack([E, [s["trunk"][2], s["lone"][0]], [s["trunk"][3], s["lone"][0]]])
        self.assertEqual(core.chain_gauges(f, crossed, kept, n)["fusedContacts"], 2)

    @unittest.skipIf(np is None, "numpy")
    def test_a_spine_seed_takes_the_nearest_solid_triangle_not_the_nearest_triangle(self):
        """Dies if the seed is the nearest triangle whatever its thickness, or if no solid triangle leaves it nowhere."""
        centre = np.array([[0.0, 0, 0], [1.0, 0, 0], [3.0, 0, 0]])
        solid = np.array([False, True, True])
        self.assertEqual(core.seed_triangle(centre, solid, np.array([0.1, 0, 0])), 1)
        self.assertEqual(core.seed_triangle(centre, np.array([False] * 3), np.array([0.1, 0, 0])), 0)  # nothing solid: the nearest

    @unittest.skipIf(np is None, "numpy")
    def test_shrink_fraction_is_the_share_of_the_radius_taken(self):
        self.assertAlmostEqual(core.shrink_fraction(0.1, 0.0079), 0.921)
        self.assertEqual(core.shrink_fraction(0.2, 0.2), 0.0)
        self.assertEqual(core.shrink_fraction(0.2, -0.1), 1.0)


class WeightTests(unittest.TestCase):
    @unittest.skipIf(np is None, "numpy")
    def test_a_detached_shell_rides_the_nearest_spring_bone(self):
        """Dies if the shell takes the farthest bone, or any other than the nearest."""
        V, E, sd, s, f = extract()
        springs = core.plan(V, sd, f, BAND)
        trunk = [sp for sp in springs if np.linalg.norm(sp.pos[0] - V[s["trunk"][0]]) < 0.2][0]
        body_idx, body_w = np.zeros((len(V), 4), dtype=np.int64), np.zeros((len(V), 4))
        body_w[:, 0] = 1.0
        idx, w, start = core.tendril_weights(V, E, f, springs, body_idx, body_w, 1, BAND, 0.5)
        every = np.concatenate([sp.pos for sp in springs])
        owner = np.concatenate([start[c] + np.arange(len(sp.pos)) for c, sp in enumerate(springs)])
        centre = V[s["shell"][0]:s["shell"][0] + 2].mean(axis=0)
        near = int(owner[np.argmin(np.linalg.norm(every - centre, axis=1))])
        far = int(owner[np.argmax(np.linalg.norm(every - centre, axis=1))])
        self.assertNotEqual(near, far)
        for v in (s["shell"][0], s["shell"][0] + 1):
            self.assertEqual((int(idx[v, 0]), float(w[v, 0])), (near, 1.0))
        self.assertIn(near, range(start[springs.index(trunk)], start[springs.index(trunk)] + len(trunk.pos)))

    @unittest.skipIf(np is None, "numpy")
    def test_stiffness_tapers_to_the_tip_ratio_and_the_hit_radius_is_half_the_diameter(self):
        """Dies if the taper runs tip to root, or the hit radius is a diameter."""
        stiffness, hit = core.joint_params(np.array([0.02, 0.04, 0.06, 0.0]), 3.0, 0.5, 1.0)
        self.assertTrue(np.allclose(stiffness, [3.0, 2.5, 2.0, 1.5]))
        self.assertTrue(np.allclose(hit, [0.01, 0.02, 0.03, 0.0]))
        self.assertTrue(np.allclose(core.joint_params(np.array([0.02, 0.04]), 3.0, 0.5, 2.0)[1], [0.02, 0.04]))

    @unittest.skipIf(np is None, "numpy")
    def test_weights_partition(self):
        """Dies if weights go to bone k + 1 (the joint the segment ends at)."""
        V, E, sd, s, f = extract(vein=False)
        springs = core.plan(V, sd, f, BAND)
        body_idx, body_w = np.zeros((len(V), 4), dtype=np.int64), np.zeros((len(V), 4))
        body_w[:, 0] = 1.0
        idx, w, start = core.tendril_weights(V, E, f, springs, body_idx, body_w, 1, BAND, 0.5)
        self.assertTrue(np.allclose(w.sum(axis=1), 1.0, atol=1e-6))
        self.assertLessEqual(int((w > 0).sum(axis=1).max()), 4)
        self.assertTrue((idx[w > 0] < start[0] + len(springs[0].pos)).all())
        reach = 0.5 * BAND
        D = springs[0].dist
        for v in (s["trunk"][2], s["trunk"][3]):  # outside the blend: bone k alone; inside: linear from bone k - 1
            d = f.d[v]
            k = int(np.searchsorted(D, d, side="right")) - 1
            t = min((d - D[k]) / reach, 1.0)
            got = {int(b): float(x) for b, x in zip(idx[v], w[v]) if x > 0}
            if t >= 1.0:
                self.assertEqual(got, {start[0] + k: 1.0})
            else:
                self.assertAlmostEqual(got[start[0] + k], t, places=9)
                self.assertAlmostEqual(got[start[0] + k - 1], 1.0 - t, places=9)
        outside = [v for v in s["trunk"] if (lambda k: k >= 0 and (f.d[v] - D[k]) / reach >= 1.0)(int(np.searchsorted(D, f.d[v], side="right")) - 1)]
        self.assertTrue(outside)
        # a vertex at the body is the body's; one in the blend is part body
        near = s["trunk"][0]
        self.assertGreater(float(w[near][idx[near] == 0].sum()) if (idx[near] == 0).any() else 0.0, 0.0)

    @unittest.skipIf(np is None, "numpy")
    def test_axial_weights_are_linear_between_knots_and_sum_to_one(self):
        knots = np.array([0.0, 1.0, 3.0])
        W = core.axial_weights(np.array([-1.0, 0.0, 0.5, 1.0, 2.0, 3.0, 9.0]), knots)
        self.assertTrue(np.allclose(W.sum(axis=1), 1.0))
        self.assertTrue(np.allclose(W[[0, 1, 3, 5, 6]], np.eye(3)[[0, 0, 1, 2, 2]]))
        self.assertTrue(np.allclose(W[2], [0.5, 0.5, 0.0]) and np.allclose(W[4], [0.0, 0.5, 0.5]))

    @unittest.skipIf(np is None, "numpy")
    def test_top4_keeps_the_heaviest_and_normalises(self):
        idx, w = core.top4(np.array([[0.1, 0.5, 0.2, 0.15, 0.05]]))
        self.assertEqual(sorted(idx[0].tolist()), [0, 1, 2, 3])
        self.assertAlmostEqual(float(w.sum()), 1.0, places=12)
        self.assertAlmostEqual(float(w[0, 0]), 0.5 / 0.95, places=12)


class ColliderTests(unittest.TestCase):
    @unittest.skipIf(np is None, "numpy")
    def test_colliders_clear_rest(self):
        """Dies without the shrink."""
        a, b = np.array([0.0, 0.0, 0.0]), np.array([1.0, 0.0, 0.0])
        joints = np.array([[0.5, 0.4, 0.0], [2.0, 0.0, 0.0]])
        hit = np.array([0.05, 0.05])
        radius = core.clear_radius(0.5, joints, hit, a, b)
        self.assertAlmostEqual(radius, 0.35, places=12)
        self.assertTrue((core.segment_distance(joints, a, b) - hit >= radius - 1e-12).all())
        self.assertFalse((core.segment_distance(joints, a, b) - hit >= 0.5).all())
        self.assertEqual(core.clear_radius(0.2, joints, hit, a, b), 0.2)  # already clear: unchanged
        self.assertAlmostEqual(core.clear_radius(1.0, joints[:1], hit[:1], a, a), float(np.linalg.norm([0.5, 0.4])) - 0.05, places=12)  # a sphere

    @unittest.skipIf(np is None, "numpy")
    def test_capsule_and_sphere_sizes(self):
        ring = np.array([[np.cos(t), np.sin(t), z] for z in (0.2, 0.5, 0.8) for t in np.linspace(0, 6.2, 12)])
        self.assertAlmostEqual(core.capsule_radius(ring, np.array([0.0, 0.0, 0.0]), np.array([0.0, 0.0, 1.0]), 0.8), 0.8, places=9)
        centre, radius = core.sphere_fit(ring[:12], 0.5)
        self.assertTrue(np.allclose(centre[:2], ring[:12, :2].mean(axis=0)))
        self.assertAlmostEqual(radius, 0.5 * float(np.median(np.linalg.norm(ring[:12] - centre, axis=1))), places=12)


class SharedRootTests(unittest.TestCase):
    @unittest.skipIf(np is None, "numpy")
    def test_boundary_root_equals_the_former_inline_formula(self):
        mids = np.array([[0.0, 0.0, 0.0], [2.0, 0.0, 0.0], [2.0, 4.0, 0.0]])
        lengths = np.array([1.0, 1.0, 2.0])
        inline = (mids * lengths[:, None]).sum(axis=0) / lengths.sum()
        self.assertTrue(np.array_equal(polish.boundary_root(mids, lengths), inline))
        self.assertTrue(np.array_equal(polish.boundary_root(np.zeros((0, 3)), np.zeros(0)), np.zeros(3)))
        source = (SURFACE / "brokkr_mesh_polish" / "__init__.py").read_text(encoding="utf-8")
        self.assertIn("core.boundary_root(mids, lengths)", source)
        self.assertNotIn("(mids * lengths[:, None]).sum(axis=0) / lengths.sum() if len(cut)", source)


class HostFileTests(unittest.TestCase):
    def setUp(self):
        self.document = json.loads((SURFACE / "brokkr_rig" / "brokkr_actions.json").read_text(encoding="utf-8"))

    def test_brokkr_admits_the_file(self):
        """rows-check: Brokkr's own host-file checker."""
        at.check_host(self.document, at.table()["charsets"])

    def test_every_row_names_an_operator_and_property_the_add_on_defines(self):
        source = (SURFACE / "brokkr_rig" / "__init__.py").read_text(encoding="utf-8")
        for row in self.document["actions"]:
            self.assertIn(f'bl_idname = "{row["name"]}"', source)
            self.assertEqual(row.get("result"), "brokkr_mesh_polish_result")
            body = source.split(f'bl_idname = "{row["name"]}"')[1].split("def work")[0]
            for field in row["fields"]:
                self.assertIn(f"    {field['name']}: bpy.props.", body, f"{row['name']}.{field['name']}")

    def test_a_valid_intent_is_admitted_and_a_bound_miss_is_refused(self):
        host = [{**row, "host": "brokkr_rig"} for row in self.document["actions"]]
        envelope = {"schema": "brokkr.blender.command_intent.v0", "commandId": "t-1", "requestedBy": "test/driver"}
        admitted = at.validate({**envelope, "action": "brokkr_rig.tendrils", "object_name": "Hull"}, host)
        self.assertEqual(admitted["tau"], 0.04)
        with self.assertRaises(at.IntentInvalid):
            at.validate({**envelope, "action": "brokkr_rig.tendrils", "object_name": "Hull", "tau": 0.9}, host)


class OwnershipTests(unittest.TestCase):
    """The negative patterns of the cut: the contract's refusals, a second exporter and the bridge stay out of brokkr_rig."""
    PATTERNS = (r"non-unit scale|first joint|named twice|not a skin joint", r"brokkr_bridge", r"export_scene\.gltf|struct\.pack")

    def sources(self):
        return {p.name: p.read_text(encoding="utf-8") for p in (SURFACE / "brokkr_rig").glob("*.py")}

    def test_no_pattern_matches_the_package(self):
        for pattern in self.PATTERNS:
            for name, text in self.sources().items():
                self.assertIsNone(re.search(pattern, text), f"{pattern} in {name}")

    def test_the_patterns_bite(self):
        for pattern, planted in zip(self.PATTERNS, ("Node 3 has a non-unit scale", "from brokkr_bridge import x", "struct.pack('<I', 1)")):
            self.assertIsNotNone(re.search(pattern, planted))


if __name__ == "__main__":
    unittest.main()
