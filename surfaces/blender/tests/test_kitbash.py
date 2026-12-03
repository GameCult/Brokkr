"""Kitbash tests. No Blender: the kit format and geometry in brokkr_kitbash/core.py, the mechanical kit at every
corner of its params, and the host action file against Brokkr's own checker.

Run: python3 -m unittest discover -s surfaces/blender/tests -v     (needs numpy; skipped without it)
The operators are exercised in a real Blender by tests/live/kitbash.py, tests/live/kitbash_assembly.py and
tests/live/kitbash_pose.py.

Bounds follow lodur:ruling:deterministic-bound-margin: SEATED, VOLUME and PLACED, below, carry their shipped and
mutant readings; a reading that is exact is asserted equal. Each check names the mutant it kills.
"""
from __future__ import annotations

import copy
import importlib.util
import itertools
import json
import math
import random
import re
import sys
import types
import unittest
from collections import Counter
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

if np is not None:
    spec = importlib.util.spec_from_file_location("brokkr_kitbash_core", SURFACE / "brokkr_kitbash" / "core.py")
    core = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(core)


def param(name, low=0.0, high=10.0, default=1.0, kind="number"):
    return {"name": name, "type": kind, "min": low, "max": high, "default": default, "doc": ""}


def document(shapes=None, params=(), sockets=(), **extra):
    """A kit of one part 'p'."""
    part = {"name": "p", "doc": "", "params": list(params), "shapes": shapes or [{"shape": "box", "size": [1, 1, 1]}],
            "sockets": list(sockets), **extra}
    return {"schema": "brokkr.kit.v0", "kit": "t", "doc": "", "socketTypes": {"mount": {"match": "fits", "doc": ""}}, "parts": [part]}


def built(shapes, params=(), given=None):
    return core.build(core.part(core.check_kit(document(shapes, params)), "p"), given or {})


def faces_of(b):
    start = 0
    for count in b.counts:
        yield b.faces[start:start + count]
        start += count


def closed_and_oriented(b) -> bool:
    """Every directed edge exactly once, with its reverse exactly once."""
    edges = Counter()
    for face in faces_of(b):
        for i in range(len(face)):
            edges[(int(face[i]), int(face[(i + 1) % len(face)]))] += 1
    return all(n == 1 and edges.get((v, u)) == 1 for (u, v), n in edges.items())


def signed_volume(b) -> float:
    total = 0.0
    for face in faces_of(b):
        p = b.V[face]
        for i in range(1, len(face) - 1):
            total += float(np.dot(p[0], np.cross(p[i], p[i + 1]))) / 6.0
    return total


def frustum(r0, r1, h, n) -> float:
    a0, a1 = (0.5 * n * r * r * math.sin(2 * math.pi / n) for r in (r0, r1))
    return h / 3.0 * (a0 + a1 + math.sqrt(a0 * a1))


# Bounds of the extrude shape's and the frame kit's checks (ShapeTests, FrameKitTests), by
# lodur:ruling:deterministic-bound-margin: each sits at the geometric mean of the shipped worst reading and the least
# claimed mutant's. A mutant is one edit of core.py or kits/frame.v0.json; a reading is the worst of every check under
# the bound, over every draw.
# Metres from a frame part's socket origin to the face it sits on. Shipped worst 1.1e-15; least claimed mutant 0.04
# (a portal foot one wall above its end cap); separation 6.0e6 each side. Also claimed: a truss end on its vertical's
# axis 0.05, a channel's end off its web 0.15, a tee built as an L 0.16, a wedge not lifted onto its base 0.25.
SEATED = 6.7e-9
# Cubic metres between a swept shell's volume and its section's area times its path's length. Shipped worst 2.7e-15;
# least claimed mutant 0.02 (E7, loop ignored: the ring an open path); separation 2.7e6 each side. A sweep with no
# mitre reads 0.023.
VOLUME = 7.3e-9
# Metres between a built point, extent or centre and where the part's doc puts it. Shipped worst 8.9e-16; least claimed
# mutant 0.01 (a portal foot one wall above its end cap, read against its cap's middle); separation 3.4e6 each side.
# Also claimed: a truss's chords a web short 0.015, a sweep with no mitre 0.044, S14 (box_beam's w and h swapped)
# 0.075, P1 (the portal on one up +y) 0.3, U1 (only the first of an extrude's ups used) 0.6, S9 (foot_b on foot_a) 1.2,
# a truss's falling diagonals a bay late 1.6, E1 (an extrude ignores at and rot) 3.0.
PLACED = 3.0e-9


def socket_seat(b, socket) -> float:
    """Distance from the socket's origin to the nearest face whose normal is the socket's z (inf when none faces it).
    The face's normal is Newell's sum; the origin is over the face by crossing count, and beside it the distance is
    to the nearest edge: so a cap that is not convex (an I section's) reads as a convex one does."""
    origin, z = socket["matrix"][:3, 3], socket["matrix"][:3, 2]
    best = math.inf
    for face in faces_of(b):
        p = b.V[face]
        normal = np.cross(p, np.roll(p, -1, axis=0)).sum(axis=0)
        normal /= np.linalg.norm(normal)
        if np.abs(normal - z).max() > 1e-6:
            continue
        u = np.cross(normal, [1.0, 0.0, 0.0] if abs(normal[0]) < 0.9 else [0.0, 1.0, 0.0])
        u /= np.linalg.norm(u)
        v = np.cross(normal, u)
        a, o = np.stack([p @ u, p @ v], axis=1), np.array([origin @ u, origin @ v])
        c = np.roll(a, -1, axis=0)
        straddles = (a[:, 1] > o[1]) != (c[:, 1] > o[1])
        with np.errstate(divide="ignore", invalid="ignore"):
            crossing = a[:, 0] + (o[1] - a[:, 1]) * (c[:, 0] - a[:, 0]) / (c[:, 1] - a[:, 1])
        off = float(abs((origin - p[0]) @ normal))
        if not int((straddles & (crossing > o[0])).sum()) % 2:  # beside the face: to its nearest edge
            edge = c - a
            along = np.clip(np.einsum("ij,ij->i", o - a, edge) / np.einsum("ij,ij->i", edge, edge), 0.0, 1.0)
            off = math.hypot(off, float(np.linalg.norm(a + along[:, None] * edge - o, axis=1).min()))
        best = min(best, off)
    return best


@unittest.skipIf(np is None, "numpy is not installed")
class ExpressionTests(unittest.TestCase):
    def test_the_whitelist_evaluates_exactly_and_refuses_the_rest(self):
        """expr-whitelist. Mutant M1 (drop the call-name check): pow(a,b) is admitted (abs(a) still dies on its one
        argument, so the two-argument call is the witness)."""
        env = {"a": 1.5, "b": 0.25}
        self.assertEqual(core.parse("2*(a+b)-min(a,3)/4", env, "t").value(env), 2 * (1.5 + 0.25) - 1.5 / 4)
        self.assertEqual(core.parse("-a+max(b,-2)", env, "t").value(env), -1.25)
        self.assertEqual(core.parse("+a", env, "t").value(env), 1.5)
        self.assertEqual(core.parse(3, env, "t").value(env), 3.0)
        for text in ("a.real", "a[0]", "a**2", "a<b", "abs(a)", "pow(a,b)", "getattr(a,b)", "min(a)", "min(a,b,c)", "min(a=1,b=2)", "lambda: a",
                     "__import__('os')", "c", "'a'", "True", "a if b else a", "a +", "min", "(a).__class__", "min(*[a,b])"):
            with self.assertRaises(core.KitError, msg=text) as caught:
                core.check_kit(document([{"shape": "box", "size": [text, 1, 1]}], [param("a"), param("b")]))
            self.assertIn("'p'", str(caught.exception))
            self.assertIn("size[0]", str(caught.exception))
        for value in (True, None, [1], float("inf")):
            with self.assertRaises(core.KitError):
                core.parse(value, env, "t")

    def test_division_by_zero_is_a_build_refusal_naming_the_expression(self):
        kit = core.check_kit(document([{"shape": "box", "size": ["1/(a-1)", 1, 1]}], [param("a")]))
        with self.assertRaisesRegex(core.KitError, r"division by zero in '1/\(a-1\)'"):
            core.build(core.part(kit, "p"))
        self.assertEqual(float(np.ptp(core.build(core.part(kit, "p"), {"a": 3}).V[:, 0])), 0.5)

    def test_a_value_no_float_holds_is_refused_by_name(self):
        """Mutant N4 (finite check dropped in Expr.value): 1e308*a at a=10 is inf and is no longer refused there."""
        part = core.part(core.check_kit(document([{"shape": "box", "size": ["1e308*a", 1, "a*" + "9" * 400]}], [param("a", 0, 10, 0)])), "p")
        with self.assertRaisesRegex(core.KitError, r"part 'p' shape 0 \(box\) size\[0\]: '1e308\*a' is not a finite number"):
            core.build(part, {"a": 10})
        with self.assertRaisesRegex(core.KitError, r"size\[2\]: 'a\*9+' is not a finite number"):  # an integer literal no float holds
            core.build(part, {"a": 1e-300})
        for doc, message in ((document([{"shape": "box", "size": [10 ** 400, 1, 1]}]), r"size\[0\]: 1000\d+ is not a finite number"),
                             (document(params=[param("a", 0, 10 ** 400, 1)]), r"param 'a' max must be a finite number")):
            with self.assertRaisesRegex(core.KitError, message):
                core.check_kit(doc)
        with self.assertRaisesRegex(core.KitError, r"param 'a' must be a finite number"):
            core.resolve_params(part, {"a": 10 ** 400})
        far = core.part(core.check_kit(document([{"shape": "box", "size": [1, 1, 1]}, {"shape": "box", "size": [1e308, 1, 1], "at": [1.5e308, 0, 0]}])), "p")
        with self.assertRaisesRegex(core.KitError, r"part 'p' shape 1 \(box\): its vertices are not finite"):  # each number finite, their sum not
            core.build(far)

    def test_a_socket_size_is_above_zero_and_a_bevel_is_not_negative(self):
        """Mutants N8 (socket size <= 0 allowed) and N9 (negative bevel allowed)."""
        socket = {"name": "s", "type": "mount", "size": "a-1", "at": [0, 0, 0], "z": "+z", "y": "+y"}
        part = core.part(core.check_kit(document(params=[param("a")], sockets=[socket], bevel="2-a")), "p")
        self.assertEqual((core.build(part, {"a": 2}).sockets[0]["size"], core.build(part, {"a": 2}).bevel), (1.0, 0.0))
        for a in (1.0, 0.5):
            with self.assertRaisesRegex(core.KitError, r"part 'p' socket 's' size is -?0\.\d: a socket's size must be above 0"):
                core.build(part, {"a": a})
        with self.assertRaisesRegex(core.KitError, r"part 'p' bevel is -1\.0: a bevel is 0 or more"):
            core.build(part, {"a": 3})


@unittest.skipIf(np is None, "numpy is not installed")
class CheckKitTests(unittest.TestCase):
    def test_each_refusal_names_the_part_and_field(self):
        """check-kit-refusals. Mutant M2 (skip the unknown-key check): the 'colour' and 'radius' documents are admitted."""
        socket = {"name": "s", "type": "mount", "size": 1, "at": [0, 0, 0], "z": "+z", "y": "+y"}
        box = {"shape": "box", "size": [1, 1, 1]}
        beam = {"shape": "extrude", "section": "I", "w": 0.06, "h": 0.1, "t": 0.012, "path": [[0, 0, 0], [0, 0, 1]], "up": [0, 1, 0]}
        cases = [
            ({**document(), "schema": "brokkr.kit.v1"}, r"schema must be brokkr\.kit\.v0"),
            ({**document(), "colour": 1}, r"kit has no key 'colour'"),
            (document([{**box, "radius": 1}]), r"part 'p' shape 0 \(box\) has no key 'radius'"),
            (document(sockets=[socket, socket]), r"part 'p' socket 1: 's' is listed twice"),
            (document(params=[param("a"), param("a")]), r"part 'p' param 1: 'a' is listed twice"),
            (document(params=[param("a", 0, 1, 2)]), r"part 'p' param 'a': default 2 is outside \[0, 1\]"),
            (document(params=[param("a", 0.5, 3, 1, "integer")]), r"part 'p' param 'a': an integer param's min must be whole, not 0\.5"),
            (document(params=[param("a", 0, 3, 1.5, "integer")]), r"part 'p' param 'a': an integer param's default must be whole"),
            (document(sockets=[{**socket, "type": "flange"}]), r"part 'p' socket 's': type 'flange' is not one of the kit's socketTypes"),
            (document([{"shape": "sphere", "r": 1}]), r"part 'p' shape 0: unknown shape 'sphere'"),
            (document([{"shape": "repeat", "count": 2, "step": [1, 0, 0], "of": {"shape": "repeat", "count": 2, "step": [0, 1, 0], "of": box}}]),
             r"part 'p' shape 0 \(repeat\) of \(repeat\): a repeat cannot hold a repeat"),
            (document(sockets=[{**socket, "y": "-z"}]), r"part 'p' socket 's': z \(\+z\) and y \(-z\) lie on the same axis"),
            (document([{**box, "size": ["a+", 1, 1]}]), r"part 'p' shape 0 \(box\) size\[0\]: 'a\+' does not parse"),
            (document([{**box, "size": ["width", 1, 1]}], [param("a")]), r"part 'p' shape 0 \(box\) size\[0\]: 'width' names 'width'"),
            (document(params=[param("min")]), r"part 'p' param 0: 'min' is not a name"),
            (document(bevel="a.b"), r"part 'p' bevel: 'a\.b' uses Attribute"),
            (document(sockets=[{**socket, "type": ["mount"]}]), r"part 'p' socket 's': type \['mount'\] is not one of"),  # unhashable where a name belongs
            (document(sockets=[{**socket, "z": {}}]), r"part 'p' socket 's': z must be one of"),
            (document([{"shape": ["box"], "size": [1, 1, 1]}]), r"part 'p' shape 0: unknown shape \['box'\]"),
            (document(sockets=[{**socket, "at": [0, 0, 10 ** 400]}]), r"part 'p' socket 's' at\[2\]: 1000\d+ is not a finite number"),
            # extrude-refusals. Mutants E2 (the section checked only at build) and E9 (a 65-point path admitted)
            (document([{**beam, "section": "Z"}]), r"part 'p' shape 0 \(extrude\) section: 'Z' is not one of I, C, T, L, box, wedge, gusset"),
            (document([{**beam, "section": ["I"]}]), r"part 'p' shape 0 \(extrude\) section: \['I'\] is not one of"),
            (document([{**beam, "path": [[0, 0, 0]]}]), r"part 'p' shape 0 \(extrude\) path must be an array of 2 to 64 \[x, y, z\] points$"),
            (document([{**beam, "loop": True}]), r"part 'p' shape 0 \(extrude\) path must be an array of 3 to 64 \[x, y, z\] points \(it is a loop\)"),
            (document([{**beam, "path": [[0, 0, k] for k in range(65)]}]), r"part 'p' shape 0 \(extrude\) path must be an array of 2 to 64"),
            (document([{**beam, "path": [[0, 0, 0], [0, 1]]}]), r"part 'p' shape 0 \(extrude\) path\[1\] must be an array of three"),
            (document([{**beam, "up": "+y"}]), r"part 'p' shape 0 \(extrude\) up must be an array of three"),
            (document([{**beam, "loop": "yes"}]), r"part 'p' shape 0 \(extrude\) loop must be true or false"),
            (document([{**beam, "w": "q"}]), r"part 'p' shape 0 \(extrude\) w: 'q' names 'q'"),
            (document([{**beam, "smooth": True}]), r"part 'p' shape 0 \(extrude\) has no key 'smooth'"),
            (document([{k: v for k, v in beam.items() if k != "t"}]), r"part 'p' shape 0 \(extrude\) lacks 't'"),
        ]
        self.assertEqual(len(core.check_kit(document([{**beam, "path": [[0, 0, k] for k in range(64)]}]))["parts"]["p"]["shapes"][0]["path"]), 64)
        for doc, message in cases:
            with self.assertRaisesRegex(core.KitError, message):
                core.check_kit(doc)
        two = document()
        two["parts"].append(copy.deepcopy(two["parts"][0]))
        with self.assertRaisesRegex(core.KitError, r"kit 't' part 1: 'p' is listed twice"):
            core.check_kit(two)
        self.assertEqual(list(core.check_kit(document())["parts"]), ["p"])

    def test_a_kit_name_cannot_spell_a_path(self):
        for name in ("../x", "mechanical.v0", "Mechanical", "", "a/b", "x" * 33, 3):
            with self.assertRaisesRegex(core.KitError, "must be 1 to 32 of"):
                core.load_kit(name)
        with self.assertRaisesRegex(core.KitError, "no kit named 'absent'; kits: cutters, fittings, frame, mechanical"):
            core.load_kit("absent")
        with self.assertRaisesRegex(core.KitError, "has no part 'wing'; its parts: nozzle, tank"):
            core.part(core.load_kit("mechanical"), "wing")


@unittest.skipIf(np is None, "numpy is not installed")
class ShapeTests(unittest.TestCase):
    def test_tubes_are_closed_oriented_and_hold_their_volume(self):
        """tube-closed-oriented. Mutants M3 (inner wall not reversed) and M4 (solid tube without its top cap) break
        the edge census; M5 (r0 and r1 swapped) puts the z=0 ring at r1; N10 (inner0 and inner1 swapped) puts the
        z=0 inner ring at inner1, which volume and the census cannot see."""
        for n in (3, 32):
            solid = built([{"shape": "tube", "r0": 0.5, "r1": 0.3, "length": 2.0, "segments": n}])
            hollow = built([{"shape": "tube", "r0": 0.5, "r1": 0.3, "inner0": 0.2, "inner1": 0.1, "length": 2.0, "segments": n, "smooth": True}])
            for b, expected, faces in ((solid, frustum(0.5, 0.3, 2.0, n), n + 2),
                                       (hollow, frustum(0.5, 0.3, 2.0, n) - frustum(0.2, 0.1, 2.0, n), 4 * n)):
                self.assertTrue(closed_and_oriented(b))
                self.assertLess(abs(signed_volume(b) - expected), 1e-9 * expected)
                self.assertEqual((len(b.counts), b.shell_count), (faces, 1))
                low = b.V[np.abs(b.V[:, 2]) < 1e-12]
                self.assertTrue(np.allclose(np.linalg.norm(low[:n, :2], axis=1), 0.5, atol=1e-12))
                self.assertEqual(float(b.V[:, 2].max()), 2.0)
            for rows_, radius, z in ((slice(2 * n, 3 * n), 0.2, 0.0), (slice(3 * n, 4 * n), 0.1, 2.0)):
                self.assertTrue(np.allclose(np.linalg.norm(hollow.V[rows_, :2], axis=1), radius, atol=1e-12))
                self.assertTrue((hollow.V[rows_, 2] == z).all())
            self.assertEqual(solid.smooth.tolist(), [False] * (n + 2))
            self.assertEqual(hollow.smooth.tolist(), [True] * (2 * n) + [False] * (2 * n))  # both walls smooth, both end rings flat
        tube = {"shape": "tube", "r0": 1, "r1": 1, "length": 1, "segments": 8}
        for change, message in (({"inner0": 1}, "0 <= inner < outer"), ({"inner1": -0.1}, "0 <= inner < outer"), ({"length": 0}, "length 0.0 must be above 0"),
                                ({"segments": 2}, "whole number from 3 to 128"), ({"segments": 129}, "whole number from 3 to 128"),
                                ({"segments": 8.5}, "whole number from 3 to 128"), ({"inner0": 0.5}, "both be above 0")):
            with self.assertRaisesRegex(core.KitError, message):
                built([{**tube, **change}])
        with self.assertRaisesRegex(core.KitError, "every size must be above 0"):
            built([{"shape": "box", "size": [1, 0, 1]}])

    def test_a_shape_is_rotated_about_its_own_origin_and_then_placed(self):
        """transform-order. Mutant M6 (translate before rotating): the box lands around (0, 1, 0)."""
        b = built([{"shape": "box", "size": [2, 1, 1], "rot": [0, 0, 90], "at": [1, 0, 0]}])
        self.assertTrue(np.allclose(b.V.min(axis=0), [0.5, -1.0, -0.5], atol=1e-12))
        self.assertTrue(np.allclose(b.V.max(axis=0), [1.5, 1.0, 0.5], atol=1e-12))
        self.assertTrue(closed_and_oriented(b))
        self.assertLess(abs(signed_volume(b) - 2.0), 1e-12)
        up = built([{"shape": "tube", "r0": 1, "r1": 1, "length": 3, "segments": 8, "rot": [-90, 0, 0]}])  # XYZ Euler: +z turns to +y
        self.assertTrue(np.allclose([up.V[:, 1].min(), up.V[:, 1].max()], [0.0, 3.0], atol=1e-12))
        both = built([{"shape": "tube", "r0": 1, "r1": 1, "length": 3, "segments": 8, "rot": [-90, 0, 90]}])  # x first, then z: +y turns on to -x
        self.assertTrue(np.allclose([both.V[:, 0].min(), both.V[:, 0].max()], [-3.0, 0.0], atol=1e-12))

    def test_repeat_places_count_copies_a_step_apart(self):
        """repeat-places-copies. Mutant M7 (ignore step): every copy's centroid is the first's."""
        shape = {"shape": "repeat", "count": "n", "step": [0.5, 0, "2*a"], "of": {"shape": "box", "size": [1, 1, 1], "at": [1, 2, 3]}}
        b = built([shape], [param("n", 1, 300, 4), param("a")])
        self.assertEqual(b.shell_count, 4)
        centroids = b.V.reshape(4, 8, 3).mean(axis=1)
        self.assertTrue(np.allclose(centroids, [[1 + 0.5 * k, 2, 3 + 2.0 * k] for k in range(4)], atol=1e-12))
        self.assertTrue(closed_and_oriented(b))
        for count in (0, 257, 2.5):
            with self.assertRaisesRegex(core.KitError, "count is .*whole number from 1 to 256"):
                built([shape], [param("n", 0, 300, 4), param("a")], {"n": count})

    def test_lathes_are_closed_oriented_and_hold_their_volume(self):
        """lathe-shape. Mutants K1 (first cap not reversed), K2 (pole triangles reversed) and K7 (a loop's closing
        band dropped) break the edge census; K3 (horizontal bands smooth) the smooth flags."""
        capped = [[0.5, 0], [0.5, 0.4], [0.3, 0.4], [0.3, 1.0], [0.6, 1.0], [0.6, 1.2]]           # a cap at each end, two annuli
        spindle = [[0, 0], [0.5, 0.3], [0.5, 1.0], [0, 1.4]]                                      # a pole at each end
        cup = [[0, 0], [0.5, 0], [0.7, 1.0], [0.6, 1.0], [0.4, 0.1]]                              # a pole, then back down inside to a cap
        ring = [[0.4, 0], [0.6, 0], [0.6, 0.2], [0.4, 0.2]]
        for n in (3, 32):
            for profile, loop, faces, flat in ((capped, False, 5 * n + 2, [1, 3]), (spindle, False, 3 * n, []), (cup, False, 4 * n + 1, [0, 2]),
                                               (ring, True, 4 * n, [0, 2])):
                b = built([{"shape": "lathe", "profile": profile, "segments": n, "smooth": True, "loop": loop}])
                joined = profile + profile[:1] if loop else profile
                expected = sum(frustum(r0, r1, z1 - z0, n) for (r0, z0), (r1, z1) in zip(joined, joined[1:]))
                self.assertTrue(closed_and_oriented(b), (profile, n))
                self.assertGreater(expected, 0.01)
                self.assertLess(abs(signed_volume(b) - expected), 1e-9 * expected)
                self.assertEqual((len(b.counts), b.shell_count), (faces, 1))
                bands = len(joined) - 1
                self.assertEqual(b.smooth.tolist(), [i not in flat for i in range(bands) for _ in range(n)] + [False] * (faces - bands * n))
                self.assertFalse(built([{"shape": "lathe", "profile": profile, "segments": n, "loop": loop}]).smooth.any())
        b = built([{"shape": "lathe", "profile": spindle, "segments": 8}])
        self.assertEqual(b.counts.tolist(), [3] * 8 + [4] * 8 + [3] * 8)
        self.assertEqual((len(b.V), b.V[0].tolist(), b.V[-1].tolist()), (18, [0.0, 0.0, 0.0], [0.0, 0.0, 1.4]))
        b = built([{"shape": "lathe", "profile": capped, "segments": 8, "rot": [0, 90, 0], "at": [1, 0, 0]}])  # placed as a tube is: +z turns to +x
        self.assertTrue(np.allclose([b.V[:, 0].min(), b.V[:, 0].max()], [1.0, 2.2], atol=1e-12))
        self.assertEqual(b.counts.tolist(), [4] * 40 + [8, 8])
        grown = built([{"shape": "lathe", "profile": [["a", 0], ["a", "2*a"]], "segments": 8}], [param("a")], {"a": 0.5})  # expressions, and the least profile
        self.assertLess(abs(signed_volume(grown) - frustum(0.5, 0.5, 1.0, 8)), 1e-12)

    def test_what_a_lathe_refuses_names_the_point(self):
        """Mutants K4 (the orientation refusal dropped) and K8 (r = 0 allowed inside a profile)."""
        ring = [[0.4, 0], [0.6, 0], [0.6, 0.2], [0.4, 0.2]]
        lathe = lambda profile, **more: [{"shape": "lathe", "profile": profile, "segments": 8, **more}]  # noqa: E731
        for shapes, message in (
                (lathe([[1, 0]]), r"shape 0 \(lathe\) profile must be an array of at least 2 \[r, z\] points"),
                (lathe([[1, 0], [1, 1]], loop=True), r"profile must be an array of at least 3 \[r, z\] points \(it is a loop\)"),
                (lathe("round"), r"profile must be an array of at least 2"),
                (lathe([[1, 0], [1, 1, 0]]), r"profile\[1\] must be \[r, z\] or \[r, z, \"sharp\"\]"),
                (lathe([[1, 0], [1, 1, "soft"], [0.5, 1]]), r"profile\[1\] must be \[r, z\] or \[r, z, \"sharp\"\]"),
                (lathe([[1, 0], [1, 1, "sharp", 0], [0.5, 1]]), r"profile\[1\] must be \[r, z\] or"),
                (lathe([[1, 0, "sharp"], [1, 1], [0.5, 1]]), r"profile\[0\] is marked sharp at an end of an open profile"),
                (lathe([[1, 0], [1, 1], [0.5, 1, "sharp"]]), r"profile\[2\] is marked sharp at an end of an open profile"),
                (lathe([[1, 0], [1, 1], [0, 1.5, "sharp"]]), r"profile\[2\] is marked sharp at an end"),  # a pole is an end
                (lathe([[1, 0], 1]), r"profile\[1\] must be \[r, z\]"),
                (lathe([[1, 0], [1, "q"]]), r"profile\[1\]\[1\]: 'q' names 'q'"),
                (lathe([[1, 0], [1, 1]], loop=1), r"loop must be true or false"),
                (lathe([[1, 0], [1, 1]], smooth="yes"), r"smooth must be true or false"),
                (lathe([[1, 0], [1, 1]], inner0=0.5), r"shape 0 \(lathe\) has no key 'inner0'"),
                (lathe([[1, 0], [-0.1, 0.5], [1, 1]]), r"profile\[1\]: r is -0\.1, below 0"),
                (lathe([[1, 0], [0, 0.5], [1, 1]]), r"profile\[1\]: r is 0; only the first and last point of an open profile"),
                (lathe([[0, 0], [0.6, 0], [0.6, 0.2]], loop=True), r"profile\[0\]: r is 0; only the first and last"),
                (lathe([[1, 0], [1, 1], [1, 1], [0.5, 1]]), r"profile\[2\]: \[1\.0, 1\.0\] repeats the point before it"),
                (lathe(ring + ring[:1], loop=True), r"profile\[0\]: \[0\.4, 0\.0\] repeats the point before it \(a loop closes itself\)"),
                (lathe([[1, 1], [1, 0]]), r"shape 0 \(lathe\) profile: list it out along the bottom and up the outside"),
                (lathe(ring[::-1], loop=True), r"profile: list it out along the bottom and up the outside"),
                (lathe([[0, 0], [0, 1]]), r"enclose nothing \(signed area 0 in r, z\)"),
                # flat-profile. Mutant J10 (the tolerance back to 0): the first builds, on an area of 1.6e-17 that is float rounding
                (lathe([[0.129, 0.686], [1.592, 0.686]]), r"enclose nothing \(signed area \S+e-17 in r, z\)"),
                (lathe([[1.592, 0.686], [0.129, 0.686]]), r"enclose nothing \(signed area 0 in r, z\)"),
                (lathe([[0.1, 0.3], [0.7, 0.3]]), r"enclose nothing \(signed area 0 in r, z\)"),
                (lathe([[1, 0], [1, 1]], segments=2), r"segments is 2\.0: it must be a whole number from 3 to 128")):
            with self.assertRaisesRegex(core.KitError, message):
                built(shapes)

    def test_a_sharp_point_marks_its_ring_in_every_copy(self):
        """sharp-points. Mutant J9 (a copy's pairs not offset by the vertices before it): every copy names the first's ring."""
        n = 8
        profile = [[0, 0], [0.5, 0.2, "sharp"], [0.5, 0.6], [0.3, 0.8, "sharp"], [0.3, 1.0]]   # a pole first: its ring is one vertex
        b = built([{"shape": "box", "size": [1, 1, 1]},
                   {"shape": "repeat", "count": 3, "step": [2, 0, 0], "of": {"shape": "lathe", "profile": profile, "segments": n, "smooth": True}}])
        each = 1 + 4 * n
        expected = [[8 + c * each + 1 + i * n + k, 8 + c * each + 1 + i * n + (k + 1) % n] for c in range(3) for i in (0, 2) for k in range(n)]
        self.assertEqual(b.sharp.tolist(), expected)
        self.assertEqual((b.sharp.dtype, b.sharp.shape, len(b.V)), (np.int32, (48, 2), 8 + 3 * each))
        radius = np.linalg.norm(b.V[b.sharp[:, 0]][:, :2] - np.repeat([[0, 0], [2, 0], [4, 0]], 2 * n, axis=0), axis=1)
        self.assertTrue(np.allclose(radius, np.tile(np.repeat([0.5, 0.3], n), 3), atol=1e-12))  # each pair lies on its own copy's marked ring
        plain = built([{"shape": "lathe", "profile": [point[:2] for point in profile], "segments": n}, {"shape": "tube", "r0": 1, "r1": 1, "length": 1, "segments": n}])
        self.assertEqual((plain.sharp.shape, plain.sharp.dtype), ((0, 2), np.int32))
        self.assertEqual(plain.V.tobytes(), built([{"shape": "lathe", "profile": profile, "segments": n}, {"shape": "tube", "r0": 1, "r1": 1, "length": 1, "segments": n}]).V.tobytes())
        ring = built([{"shape": "lathe", "loop": True, "segments": n, "profile": [[0.4, 0, "sharp"], [0.6, 0], [0.6, 0.2], [0.4, 0.2, "sharp"]]}])  # a loop has no end
        self.assertEqual(ring.sharp.tolist(), [[i * n + k, i * n + (k + 1) % n] for i in (0, 3) for k in range(n)])
        thin = built([{"shape": "lathe", "profile": [[0.5, 0], [0.5, 1e-6]], "segments": n}])  # thin is not flat: 2e-6 of its extent squared
        self.assertGreater(signed_volume(thin), 0.0)

    def test_repeat_around_turns_copies_about_the_axis(self):
        """repeat-around. Mutants K5 (copy k turned k*360/(count+1)) and K6 (center ignored)."""
        box = {"shape": "box", "size": [0.2, 0.2, 0.2]}
        for shape, expected in (
                ({"count": 4, "around": "+z", "of": {**box, "at": [1, 0, 0.5]}}, [[1, 0, 0.5], [0, 1, 0.5], [-1, 0, 0.5], [0, -1, 0.5]]),
                ({"count": 4, "around": "-z", "of": {**box, "at": [1, 0, 0.5]}}, [[1, 0, 0.5], [0, -1, 0.5], [-1, 0, 0.5], [0, 1, 0.5]]),
                ({"count": 4, "around": "+x", "center": [0, 1, "2*a"], "of": {**box, "at": [3, 1, 3]}}, [[3, 1, 3], [3, 0, 2], [3, 1, 1], [3, 2, 2]]),
                ({"count": "n", "around": "+y", "center": [1, 0, 0], "of": {**box, "at": [1, 5, 1]}}, [[1, 5, 1], [1 + 0.75 ** 0.5, 5, -0.5], [1 - 0.75 ** 0.5, 5, -0.5]])):
            b = built([{"shape": "box", "size": [1, 1, 1]}, {"shape": "repeat", **shape}], [param("a"), param("n", 1, 300, 3)])
            copies = len(expected)
            self.assertEqual((b.shell_count, b.shape.tolist()), (1 + copies, [0] * 6 + [1] * 6 * copies))
            self.assertTrue(np.allclose(b.V[8:].reshape(copies, 8, 3).mean(axis=1), expected, atol=1e-12), shape)
            self.assertTrue(closed_and_oriented(b))
            self.assertLess(abs(signed_volume(b) - 1.0 - 0.008 * copies), 1e-12)
        turned = built([{"shape": "repeat", "count": 3, "around": "+z", "of": {"shape": "lathe", "profile": [[0.1, 0], [0.1, 1]], "segments": 8, "at": [1, 0, 0]}}])
        self.assertTrue(closed_and_oriented(turned))
        self.assertEqual((turned.shell_count, len(turned.counts)), (3, 30))
        of = {"shape": "repeat", "count": 2, "of": box}
        for change, message in (({"step": [1, 0, 0], "around": "+z"}, r"shape 0 \(repeat\) takes exactly one of step .* and around"),
                                ({}, r"takes exactly one of step .* and around"),
                                ({"center": [0, 0, 0]}, r"takes exactly one of step"),
                                ({"step": [1, 0, 0], "center": [0, 0, 0]}, r"shape 0 \(repeat\): center goes with around, not with step"),
                                ({"around": "up"}, r"around must be one of \+x, -x, \+y, -y, \+z, -z"),
                                ({"around": ["+z"]}, r"around must be one of"),
                                ({"around": "+z", "center": [0, 0]}, r"center must be an array of three"),
                                ({"around": "+z", "of": {"shape": "repeat", "count": 2, "around": "+x", "of": box}}, r"a repeat cannot hold a repeat"),
                                ({"around": "+z", "count": 257}, r"count is .*whole number from 1 to 256")):
            with self.assertRaisesRegex(core.KitError, message):
                built([{**of, **change}])

    def test_every_face_names_its_shape(self):
        """What set_params carries per-face materials by: a repeat's copies share their shape's index."""
        b = built([{"shape": "box", "size": [1, 1, 1]},
                   {"shape": "repeat", "count": 3, "step": [2, 0, 0], "of": {"shape": "box", "size": [1, 1, 1]}},
                   {"shape": "tube", "r0": 1, "r1": 1, "length": 1, "segments": 8}])
        self.assertEqual(b.shape.tolist(), [0] * 6 + [1] * 18 + [2] * 10)
        self.assertEqual((b.shape.dtype, b.shell_count), (np.int32, 5))

    BEAM = {"shape": "extrude", "section": "I", "w": 0.06, "h": 0.1, "t": 0.012, "path": [[0, 0, 0], [0, 0, 0.3]], "up": [0, 1, 0]}

    def test_an_extrude_is_a_section_swept_along_its_path(self):
        """extrude-holds. Each of the seven sections along a straight path is one closed shell, wound outward, of the
        section's area times the length, every face flat, the outline's x on up cross the tangent and its y on up.
        Mutant E6 (up ignored, +z always): the path along z is refused, and the one along x stands its height on z
        whatever up says."""
        w, h, t = 0.06, 0.1, 0.012
        self.assertEqual(list(core.PROFILES), ["I", "C", "T", "L", "box", "wedge", "gusset"])
        for section in core.PROFILES:
            outline = core.profile(section, w, h, t)
            x, y = outline.T
            area = float(0.5 * np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))
            b = built([{**self.BEAM, "section": section, "w": "a", "path": [[0, 0, 0], [0, 0, "5*a"]]}], [param("a", 0.01, 1, w)])
            self.assertTrue(closed_and_oriented(b), section)
            self.assertLess(abs(signed_volume(b) - area * 0.3), VOLUME, section)
            self.assertEqual((b.shell_count, b.counts.tolist(), bool(b.smooth.any()), b.sharp.shape), (1, [4] * len(outline) + [len(outline)] * 2, False, (0, 2)), section)
            self.assertEqual(b.V[:len(outline)].tolist(), [[px, py, 0.0] for px, py in outline.tolist()], section)
            self.assertEqual(b.V[len(outline):, 2].tolist(), [0.06 * 5] * len(outline))
        extent = lambda up: np.round(np.ptp(built([{**self.BEAM, "path": [[0, 0, 0], [0.3, 0, 0]], "up": up}]).V, axis=0), 12).tolist()  # noqa: E731
        self.assertEqual((extent([0, 0, 1]), extent([0, 1, 0]), extent([0, 5, 5])), ([0.3, w, h], [0.3, h, w], [0.3, round((w + h) / 2 ** 0.5, 12), round((w + h) / 2 ** 0.5, 12)]))

    def test_an_extrude_is_placed_and_repeated_as_every_shape(self):
        """extrude-holds, extrude-in-repeat-and-loop. Mutants E1 (an extrude ignores at and rot: the box section stands
        at the origin, unturned), E5 (repeat refuses an extrude) and E7 (loop ignored: the ring is an open path with
        two caps, 14 faces and three quarters of the volume)."""
        rot, at, size = [30, 40, 50], [1, 2, 3], [0.06, 0.1, 0.3]
        lifted = (np.array(at) + core._rotation(rot) @ [0, 0, 0.15]).tolist()
        swept = built([{**self.BEAM, "section": "box", "rot": rot, "at": at}])
        box = built([{"shape": "box", "size": size, "rot": rot, "at": lifted}])
        order = lambda V: V[np.lexsort(np.round(V, 9).T)]  # noqa: E731
        self.assertLess(float(np.abs(order(swept.V) - order(box.V)).max()), PLACED)
        self.assertLess(abs(signed_volume(swept) - 0.06 * 0.1 * 0.3), VOLUME)
        area = 2 * 0.06 * 0.012 + (0.1 - 2 * 0.012) * 0.012
        for change, centres in (({"step": [0.5, 0, "a"]}, [[0, 0, 0.15], [0.5, 0, 1.15], [1.0, 0, 2.15]]),
                                ({"around": "+y", "center": [1, 0, 0]}, [[0, 0, 0.15], [1.5 + 0.15 * 0.75 ** 0.5, 0, 0.75 ** 0.5 - 0.075], [1.5 - 0.15 * 0.75 ** 0.5, 0, -0.75 ** 0.5 - 0.075]])):
            b = built([{"shape": "box", "size": [1, 1, 1]}, {"shape": "repeat", "count": 3, **change, "of": self.BEAM}], [param("a")])
            self.assertEqual((b.shell_count, b.shape.tolist()), (4, [0] * 6 + [1] * 14 * 3))
            self.assertTrue(closed_and_oriented(b))
            self.assertLess(abs(signed_volume(b) - 1.0 - 3 * area * 0.3), VOLUME)
            self.assertLess(float(np.abs(b.V[8:].reshape(3, 24, 3).mean(axis=1) - centres).max()), PLACED, change)
        ring = built([{**self.BEAM, "section": "box", "w": 0.1, "h": 0.2, "loop": True, "path": [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], "up": [0, 0, 1]}])
        self.assertEqual((ring.shell_count, ring.counts.tolist(), len(ring.V)), (1, [4] * 16, 16))
        self.assertTrue(closed_and_oriented(ring))
        self.assertLess(abs(signed_volume(ring) - 0.1 * 0.2 * 4.0), VOLUME)  # mitred: the area times the path's length

    def test_what_a_sweep_refuses_an_extrude_refuses_by_name(self):
        """extrude-refusals, at build. Mutant E8 (the where prefix dropped): each message starts at 'path point' or
        'profile' and names no kit, part or shape."""
        here = r"^kit 't' part 'p' shape 0 \(extrude\): "
        for change, message in (
                ({"path": [[0, 0, 0], [1, 0, 0], [0.015, 0.17, 0]], "up": [0, 0, 1]}, here + r"path point 1: the path turns 170\.2 degrees there, over 150$"),
                ({"up": [0, 0, 2]}, here + r"path point 0: up \[0\.0, 0\.0, 2\.0\] runs along the path there"),
                ({"up": [0, 0, 0]}, here + r"path point 0: up \[0\.0, 0\.0, 0\.0\] runs along the path there \(or is zero\)"),
                ({"w": 0.4, "path": [[0, 0, 0], [1, 0, 0], [1, 0.05, 0]], "up": [0, 0, 1]}, here + r"path point 1: the section folds there"),
                ({"path": [[0, 0, 0], [0, 0, 0]]}, here + r"path point 0: the segment from it is shorter than 1e-9"),
                ({"t": "a"}, here + r"profile 'I' of width 0\.06, height 0\.1, wall 0\.05: every size must be above 0 and the wall under 0\.05$"),
                ({"w": "a-0.05"}, here + r"profile 'I' of width 0\.0, ")):
            with self.assertRaisesRegex(core.KitError, message):
                built([{**self.BEAM, **change}], [param("a", 0, 1, 0.05)])
        with self.assertRaisesRegex(core.KitError, r"^kit 't' part 'p' shape 1 \(repeat\) of \(extrude\): path point 0: up"):
            built([{"shape": "box", "size": [1, 1, 1]}, {"shape": "repeat", "count": 2, "step": [1, 0, 0], "of": {**self.BEAM, "up": [0, 0, 1]}}])
        self.assertEqual(len(built([{**self.BEAM, "t": "a"}], [param("a", 0, 1, 0.05)], {"a": 0.04}).counts), 14)

    def test_an_extrude_takes_one_up_or_one_for_each_point(self):
        """portal-web-across-plane, at its owner. An L of path in the xz plane: one up +y stands the I section's height
        (0.1) across the plane; an up for each point, in the plane and across the path there, stands it in the plane,
        at the same volume, mitred. The same up given three times is the one up, byte for byte. Mutants U1 (only the
        first of the ups is used: the far leg's up runs along its path and the build is refused) and U2 (an array of
        ups of another length than the path is admitted)."""
        bent = {**self.BEAM, "path": [[0, 0, 0], [0, 0, 1], [1, 0, 1]]}
        across, three, inplane = (built([{**bent, "up": up}]) for up in ([0, 1, 0], [[0, 1, 0]] * 3, [[1, 0, 0], [1, 0, -1], [0, 0, -1]]))
        self.assertEqual((across.V.tobytes(), across.faces.tobytes()), (three.V.tobytes(), three.faces.tobytes()))
        self.assertTrue(closed_and_oriented(inplane))
        self.assertLess(abs(signed_volume(inplane) - signed_volume(across)), VOLUME)
        for b, extents in ((across, [1.03, 0.1, 1.03]), (inplane, [1.05, 0.06, 1.05])):  # the path's 1 by 1 and half the section either end
            self.assertLess(float(np.abs(np.ptp(b.V, axis=0) - extents).max()), PLACED)
        ring = inplane.V.reshape(3, 12, 3)
        self.assertLess(float(np.abs(ring[:, 1] - ring[:, 0] - [0.0, -0.06, 0.0]).max()), PLACED)  # the flange runs across y at every point
        expression = built([{**bent, "up": [["a", 0, 0], ["a", 0, "-a"], [0, 0, "-a"]]}], [param("a")])
        self.assertEqual(expression.V.tobytes(), inplane.V.tobytes())
        for up, message in (([[0, 1, 0]] * 2, r"part 'p' shape 0 \(extrude\) up lists 2 vectors for a path of 3 points: give one \[x, y, z\] or one for each point$"),
                            ([[0, 1, 0]], r"part 'p' shape 0 \(extrude\) up lists 1 vectors for a path of 3 points"),
                            ([[0, 1, 0], [0, 1, 0], [0, 1]], r"part 'p' shape 0 \(extrude\) up\[2\] must be an array of three"),
                            ([[0, 1, 0], [0, 1, 0], [0, "q", 0]], r"part 'p' shape 0 \(extrude\) up\[2\]\[1\]: 'q' names 'q'"),
                            ([], r"part 'p' shape 0 \(extrude\) up must be an array of three")):
            with self.assertRaisesRegex(core.KitError, message):
                core.check_kit(document([{**bent, "up": up}]))
        with self.assertRaisesRegex(core.KitError, r"^kit 't' part 'p' shape 0 \(extrude\): path point 2: up \[1\.0, 0\.0, 0\.0\] runs along the path there"):
            built([{**bent, "up": [[1, 0, 0], [1, 0, -1], [1, 0, 0]]}])

    def test_sockets_are_right_handed_frames(self):
        socket = {"name": "s", "type": "mount", "size": "2*a", "at": ["a", 2, 3], "z": "+x", "y": "+z"}
        kit = core.check_kit(document(params=[param("a")], sockets=[socket]))
        (made,) = core.build(core.part(kit, "p"), {"a": 0.5}).sockets
        self.assertEqual(made["matrix"].tolist(), [[0, 0, 1, 0.5], [1, 0, 0, 2], [0, 1, 0, 3], [0, 0, 0, 1]])  # x = y cross z = +y
        self.assertEqual((made["size"], made["type"]), (1.0, "mount"))


@unittest.skipIf(np is None, "numpy is not installed")
class ParamTests(unittest.TestCase):
    def setUp(self):
        self.part = core.part(core.check_kit(document(params=[param("a", 0.5, 2.0, 1.0), param("n", 1, 8, 3, "integer")])), "p")

    def test_bounds_are_inclusive_and_refusals_name_them(self):
        """params-resolve. Mutant M9 (exclusive bounds): exactly min and exactly max are refused."""
        self.assertEqual(core.resolve_params(self.part, {"a": 0.5, "n": 8}), {"a": 0.5, "n": 8})
        self.assertEqual(core.resolve_params(self.part, {"a": 2.0, "n": 1.0}), {"a": 2.0, "n": 1})
        with self.assertRaisesRegex(core.KitError, r"param 'a' = 0\.499999999 is outside \[0\.5, 2\.0\]"):
            core.resolve_params(self.part, {"a": 0.5 - 1e-9})
        with self.assertRaisesRegex(core.KitError, r"param 'a' = 2\.000000001 is outside \[0\.5, 2\.0\]"):
            core.resolve_params(self.part, {"a": 2.0 + 1e-9})
        with self.assertRaisesRegex(core.KitError, r"param 'n' is an integer; 2\.5 is not whole"):
            core.resolve_params(self.part, {"n": 2.5})
        with self.assertRaisesRegex(core.KitError, r"has no param 'b'; its params: a, n"):
            core.resolve_params(self.part, {"b": 1})
        self.assertEqual(core.resolve_params(self.part, {"n": 5}, {"a": 1.5, "n": 2}), {"a": 1.5, "n": 5})
        self.assertEqual(core.resolve_params(self.part, {}), {"a": 1.0, "n": 3})
        self.assertIs(type(core.resolve_params(self.part, {"n": 4.0})["n"]), int)

    def test_parse_params(self):
        self.assertEqual(core.parse_params(" a = 1.5 ;n=4; "), {"a": 1.5, "n": 4.0})
        self.assertEqual(core.parse_params(""), {})
        for text, message in (("a=1; a=2", "'a' is given twice"), ("a=x", "a = 'x' is not a number"), ("a", "'a' is not name=value"),
                              ("a=nan", "not a number"), ("a=inf", "not a number"), ("=1", "not name=value")):
            with self.assertRaisesRegex(core.KitError, message):
                core.parse_params(text)


@unittest.skipIf(np is None, "numpy is not installed")
class MechanicalKitTests(unittest.TestCase):
    PARTS = ["nozzle", "tank", "ribbed_cylinder", "strut", "actuator", "ram_barrel", "ram_rod", "pipe_fitting", "radiator_stack", "vent", "plate", "reducer", "bracket"]

    @classmethod
    def setUpClass(cls):
        cls.kit = core.load_kit("mechanical")

    def test_the_kit_is_the_thirteen_parts_and_five_socket_types(self):
        self.assertEqual(list(self.kit["parts"]), self.PARTS)
        self.assertEqual({k: (v["match"], v.get("dof")) for k, v in self.kit["socketTypes"].items()},
                         {"flange": ("equal", None), "mount": ("fits", None), "pivot": ("equal", "revolute"), "slide": ("equal", "prismatic"), "hose": ("fits", None)})
        self.assertEqual({name: [(s["name"], s["type"]) for s in part["sockets"]] for name, part in self.kit["parts"].items()}, {
            "nozzle": [("mount", "flange")],
            "tank": [("port_a", "flange"), ("port_b", "flange"), ("saddle", "mount"), ("lug_a", "mount"), ("lug_b", "mount"), ("lug_a_back", "mount"), ("lug_b_back", "mount")],
            "ribbed_cylinder": [("end_a", "flange"), ("end_b", "flange")],
            "strut": [("end_a", "pivot"), ("end_a_back", "pivot"), ("end_b", "pivot"), ("end_b_back", "pivot")],
            "actuator": [("base", "pivot"), ("base_back", "pivot"), ("rod_end", "pivot"), ("rod_end_back", "pivot"), ("port_cap", "hose"), ("port_rod", "hose")],
            "ram_barrel": [("base", "pivot"), ("base_back", "pivot"), ("bore", "slide"), ("port_cap", "hose"), ("port_rod", "hose")],
            "ram_rod": [("piston", "slide"), ("rod_end", "pivot"), ("rod_end_back", "pivot")],
            "pipe_fitting": [("a", "flange"), ("b", "flange"), ("c", "flange")],
            "radiator_stack": [("base", "mount")], "vent": [("back", "mount")], "plate": [("back", "mount"), ("front", "mount")],
            "reducer": [("big", "flange"), ("small", "flange")], "bracket": [("mount", "mount"), ("pivot", "pivot"), ("pivot_back", "pivot")]})
        tank = core.build(self.kit["parts"]["tank"])
        self.assertEqual(sorted(set(tank.shape.tolist())), [0, 1, 2, 3, 4, 5])  # the straps stay shape 1; the lugs are appended as 4 and 5
        self.assertEqual((int((tank.shape == 1).sum()), int((tank.shape >= 4).sum())), (2 * 4 * 24, 4 * 6))

    def test_every_part_holds_everywhere(self):
        """kit-parts-hold-everywhere. Mutant M8 (flip one socket's z in the kit): no face at that origin faces it."""
        for name, part in self.kit["parts"].items():
            rng = random.Random(f"mechanical.{name}")
            draws = [{p["name"]: p[key] for p in part["params"]} for key in ("default", "min", "max")]
            for _ in range(16):
                draws.append({p["name"]: rng.randint(p["min"], p["max"]) if p["type"] == "integer" else rng.uniform(p["min"], p["max"])
                              for p in part["params"]})
            for given in draws:
                b = core.build(part, given)
                self.assertTrue(closed_and_oriented(b), f"{name} {given}")
                self.assertLessEqual(len(b.counts), 20000)
                self.assertGreater(signed_volume(b), 0.0)
                self.assertEqual(len(b.sockets), len(part["sockets"]))
                for socket in b.sockets:
                    frame = socket["matrix"][:3, :3]
                    self.assertLess(np.abs(frame.T @ frame - np.eye(3)).max(), 1e-9)
                    self.assertLess(abs(np.linalg.det(frame) - 1.0), 1e-9)
                    self.assertLess(socket_seat(b, socket), 1e-6, f"{name}.{socket['name']} {given}")
                    self.assertGreater(socket["size"], 0.0)

    def test_no_lathe_profile_crosses_itself(self):
        """profile-simple: closed, outward and positive volume do not see a profile that crosses itself, and core does not
        check it. Mutant J11 (the nozzle's lip min(2.5*wall, 0.08*length) to 0.2*length): crosses at length 0.25, wall 0.015."""
        def side(a, b, c):
            return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

        def cross(a, b, c, d):  # the two segments share a point (touching counts): their boxes overlap and each straddles the other's line
            if any(max(min(a[x], b[x]), min(c[x], d[x])) > min(max(a[x], b[x]), max(c[x], d[x])) for x in (0, 1)):
                return False  # also what tells two stretches of one straight line apart (the bell between its hoops)
            return side(a, b, c) * side(a, b, d) <= 0 and side(c, d, a) * side(c, d, b) <= 0

        self.assertTrue(cross((0, 0), (2, 2), (0, 2), (2, 0)) and cross((0, 0), (2, 0), (1, 0), (1, 1)) and cross((0, 0), (2, 0), (1, 0), (3, 0)))
        self.assertFalse(cross((0, 0), (2, 0), (0, 1), (2, 1)) or cross((0, 0), (1, 1), (2, 2), (3, 3)) or cross((0, 0), (2, 0), (3, -1), (3, 1)))
        lathes = 0
        for name, part in self.kit["parts"].items():
            found = [s if s["shape"] == "lathe" else s["of"] for s in part["shapes"] if "lathe" in (s["shape"], s.get("of", {}).get("shape"))]
            rng = random.Random(f"mechanical.{name}")
            draws = [{p["name"]: p[key] for p in part["params"]} for key in ("default", "min", "max")]
            for _ in range(16):
                draws.append({p["name"]: rng.randint(p["min"], p["max"]) if p["type"] == "integer" else rng.uniform(p["min"], p["max"])
                              for p in part["params"]})
            draws += [dict(zip([p["name"] for p in part["params"]], corner)) for corner in itertools.product(*[(p["min"], p["max"]) for p in part["params"]])]
            for lathe in found:
                lathes += 1
                for given in draws:
                    env = core.resolve_params(part, given)
                    points = [(r.value(env), z.value(env)) for r, z in lathe["profile"]]
                    segments = list(zip(points, points[1:] + points[:1] if lathe["loop"] else points[1:]))
                    count = len(segments)
                    for i in range(count):
                        for j in range(i + 2, count):
                            if lathe["loop"] and i == 0 and j == count - 1:
                                continue  # neighbours round the loop
                            self.assertFalse(cross(*segments[i], *segments[j]), f"{name} profile segments {i} and {j} at {given}")
        self.assertEqual(lathes, 6)

    def test_extension_moves_the_rod_end_and_nothing_else(self):
        part = self.kit["parts"]["actuator"]
        short, long = ({s["name"]: s["matrix"] for s in core.build(part, {"extension": e}).sockets} for e in (0.0, 0.5))
        for name in ("base", "base_back"):
            self.assertEqual(short[name].tolist(), long[name].tolist())
        for name in ("rod_end", "rod_end_back"):
            moved = long[name] - short[name]
            self.assertAlmostEqual(moved[2, 3], 0.5, places=12)  # along the part's z
            moved[2, 3] = 0.0
            self.assertEqual(float(np.abs(moved).max()), 0.0)

    def test_builds_are_deterministic(self):
        """build-deterministic."""
        for part in self.kit["parts"].values():
            a, b = core.build(part), core.build(part)
            self.assertEqual((a.V.tobytes(), a.faces.tobytes(), a.counts.tobytes(), a.smooth.tobytes()),
                             (b.V.tobytes(), b.faces.tobytes(), b.counts.tobytes(), b.smooth.tobytes()))
            self.assertEqual((a.V.dtype, a.faces.dtype, a.counts.dtype), (np.float64, np.int32, np.int32))

    def test_describe_fits_a_receipt(self):
        text = json.dumps(core.describe(self.kit), separators=(",", ":"))
        self.assertLess(len(text), 16000)
        described = core.describe(self.kit, "tank")
        self.assertEqual([p["name"] for p in described["parts"]], ["tank"])
        self.assertEqual(described["parts"][0]["sockets"][1]["matrix"][2], [0.0, 0.0, 1.0, 0.9])
        self.assertEqual(described["parts"][0]["params"][0], {"name": "radius", "type": "number", "min": 0.12, "max": 0.35, "default": 0.22, "doc": "shell radius"})


@unittest.skipIf(np is None, "numpy is not installed")
class CuttersKitTests(unittest.TestCase):
    """The cutters kit: what brokkr_kitbash.cut places. A cutter spans z from -depth to +lift; its floor socket is the
    bottom of the recess seen from outside, so its z is +z where the cutter's own bottom face looks along -z."""

    @classmethod
    def setUpClass(cls):
        cls.kit = core.load_kit("cutters")

    def draws(self, name):
        part = self.kit["parts"][name]
        rng = random.Random(f"cutters.{name}")
        draws = [{p["name"]: p[key] for p in part["params"]} for key in ("default", "min", "max")]
        for _ in range(16):
            draws.append({p["name"]: rng.randint(p["min"], p["max"]) if p["type"] == "integer" else rng.uniform(p["min"], p["max"]) for p in part["params"]})
        return part, draws

    def test_the_kit_is_four_cutters_and_their_floors(self):
        self.assertEqual({name: [(s["name"], s["type"]) for s in part["sockets"]] for name, part in self.kit["parts"].items()},
                         {"box": [("floor", "mount")], "cyl": [("floor", "mount")], "slot": [("floor", "mount"), ("floor_l", "mount"), ("floor_r", "mount")], "slab": []})
        self.assertEqual(self.kit["socketTypes"]["mount"], core.load_kit("mechanical")["socketTypes"]["mount"])
        self.assertTrue(all(part["bevel"] is None for part in self.kit["parts"].values()))

    def test_every_cutter_holds_everywhere(self):
        """cutters-kit. Mutant S3 (the floor socket at z=+depth): the floor is not on the cutter's bottom."""
        built = refused = 0
        for name in self.kit["parts"]:
            part, draws = self.draws(name)
            for given in draws:
                if name == "slot" and given["width"] <= given["height"]:
                    with self.assertRaisesRegex(core.KitError, r"part 'slot' shape 0 \(repeat\) of \(box\): every size must be above 0"):
                        core.build(part, given)
                    refused += 1
                    continue
                b = core.build(part, given)
                built += 1
                self.assertTrue(closed_and_oriented(b), f"{name} {given}")
                self.assertGreater(signed_volume(b), 0.0)
                depth, lift = b.params["depth"], b.params["lift"]
                self.assertAlmostEqual(float(b.V[:, 2].min()), -depth, places=12)
                self.assertAlmostEqual(float(b.V[:, 2].max()), lift, places=12)
                for socket in b.sockets:
                    side = {"floor": 0.0, "floor_l": -1.0, "floor_r": 1.0}[socket["name"]] * (b.params.get("width", 0.0) - b.params.get("height", 0.0)) / 2
                    self.assertEqual(socket["matrix"][:, 3].tolist(), [side, 0.0, -depth, 1.0])
                    self.assertEqual(socket["matrix"][:3, :3].tolist(), np.eye(3).tolist())
                    self.assertGreater(socket["size"], 0.0)
        self.assertGreater(built, 60)
        self.assertGreater(refused, 0)

    def test_the_floor_is_the_bottom_of_every_copy(self):
        """Every copy's bottom face lies in the floor socket's plane looking the other way, the row is centred on the
        frame, and the socket's origin is on a copy's bottom whenever the count is odd."""
        for name, size in (("box", {"width": 0.1, "height": 0.06}), ("cyl", {"r": 0.03}), ("slot", {"width": 0.1, "height": 0.06})):
            part = self.kit["parts"][name]
            for count in (1, 2, 3, 4, 7, 64):
                b = core.build(part, {**size, "count": count, "pitch": 0.09, "depth": 0.03})
                floor = dict(b.sockets[0], matrix=b.sockets[0]["matrix"] @ core.FLIP)  # the bottom face looks along -z
                self.assertEqual(b.shell_count, count * (3 if name == "slot" else 1))
                bottoms = [b.V[face] for face in faces_of(b) if np.abs(b.V[face][:, 2] + 0.03).max() < 1e-12]
                self.assertEqual(len(bottoms), b.shell_count)
                self.assertAlmostEqual(float(b.V[:, 1].max() + b.V[:, 1].min()), 0.0, places=12)
                self.assertAlmostEqual(float(b.V[:, 1].max() - b.V[:, 1].min()), (count - 1) * 0.09 + 0.06, places=12)
                seat = socket_seat(b, floor)
                self.assertTrue(seat < 1e-12 if count % 2 else abs(seat - 0.015) < 1e-12, f"{name} x{count}: {seat}")  # even: 0.015 from each middle copy

    def test_a_slot_has_three_floors_on_its_bottom(self):
        """slot-floors. A visor carries three eyes: floor_l and floor_r lie at the centres of the slot's round ends, on
        its own bottom; the three never overlap (centres at least a size apart) and none passes the slot's ends, also
        where height exceeds a third of the width. Mutants B4 (the two side floors swapped) and F1 (the side floors
        back at a third of the width, each the size of the height: at 0.3 by 0.25 they overlap by 0.15 and pass the
        ends by 0.075)."""
        part = self.kit["parts"]["slot"]
        for given in ({"width": 0.66, "height": 0.12, "depth": 0.045}, {"width": 0.3, "height": 0.25}, {"width": 0.3, "height": 0.05, "count": 3, "pitch": 0.2},
                      {"width": 0.06, "height": 0.05}, {"width": 0.3, "height": 0.1}):
            b = core.build(part, given)
            side, size = (given["width"] - given["height"]) / 2, min(given["height"], (given["width"] - given["height"]) / 2)
            self.assertEqual([(s["name"], round(float(s["matrix"][0, 3]), 12), round(s["size"], 12)) for s in b.sockets],
                             [("floor", 0.0, round(size, 12)), ("floor_l", round(-side, 12), round(size, 12)), ("floor_r", round(side, 12), round(size, 12))])
            xs = [float(s["matrix"][0, 3]) for s in b.sockets]
            self.assertGreaterEqual(min(xs[0] - xs[1], xs[2] - xs[0]), b.sockets[0]["size"] - 1e-12, given)
            self.assertLessEqual(max(abs(x) for x in xs) + b.sockets[0]["size"] / 2, given["width"] / 2 + 1e-12, given)
            for socket in b.sockets:
                self.assertLess(socket_seat(b, dict(socket, matrix=socket["matrix"] @ core.FLIP)), 1e-12, socket["name"])

    def test_a_slot_is_a_stadium_of_its_width(self):
        """Mutant S9 (the end tubes at x = +-width/2): the slot is width + height long and the rounds stand off the box."""
        b = core.build(self.kit["parts"]["slot"], {"width": 0.3, "height": 0.05, "depth": 0.02, "lift": 0.05})
        self.assertAlmostEqual(float(b.V[:, 0].max()), 0.15, places=12)
        self.assertAlmostEqual(float(b.V[:, 0].min()), -0.15, places=12)
        self.assertAlmostEqual(float(np.abs(b.V[:, 1]).max()), 0.025, places=12)
        corners = {(round(float(x), 9), round(float(y), 9)) for x, y in b.V[:8, :2]}  # shape 0, the box
        self.assertEqual(corners, {(-0.125, -0.025), (0.125, -0.025), (0.125, 0.025), (-0.125, 0.025)})
        rounds = {(round(float(x), 9), round(float(y), 9)) for x, y in b.V[8:, :2]}
        self.assertTrue(corners <= rounds)  # each round's quarter points are the box's corners: one outline
        gon = 0.5 * 32 * 0.025 ** 2 * math.sin(2 * math.pi / 32)
        self.assertAlmostEqual(signed_volume(b), (0.25 * 0.05 + 2 * gon) * 0.07, places=12)  # shells counted where they overlap: the stadium and one more 32-gon

    def test_a_slab_has_no_socket_and_stands_on_the_normal(self):
        b = core.build(self.kit["parts"]["slab"], {"depth": 0.1})
        self.assertEqual((b.sockets, len(b.counts)), ([], 6))
        self.assertEqual([round(float(b.V[:, k].max() - b.V[:, k].min()), 12) for k in range(3)], [0.02, 2.0, 0.15])
        with self.assertRaisesRegex(core.KitError, "part 'slab' has no param 'count'"):
            core.build(self.kit["parts"]["slab"], {"count": 2})

    def test_a_floor_takes_a_part_of_the_mechanical_kit(self):
        """cross-kit-types: a mechanical vent's back on a cutter's floor, and what does not fit."""
        mechanical = core.load_kit("mechanical")
        names = ("cutters", "mechanical")
        recess = core.build(self.kit["parts"]["box"], {"width": 0.3, "height": 0.25})
        vent = core.build(mechanical["parts"]["vent"], {"width": 0.2, "height": 0.15})
        floor, back = core.joint(self.kit["parts"]["box"], recess, "floor", mechanical["parts"]["vent"], vent, "back")
        self.assertIsNone(core.mate_refusal(self.kit["socketTypes"], floor, back, mechanical["socketTypes"], names))
        seated = core.mate(floor, back) @ back["matrix"]
        self.assertLess(float(np.abs(seated[:3, 3] - [0.0, 0.0, -0.02]).max()), 1e-12)
        self.assertLess(float(np.abs(seated[:3, 2] + [0.0, 0.0, 1.0]).max()), 1e-12)  # the vent's back faces the floor: the vent breathes out of the recess
        big = core.build(mechanical["parts"]["vent"], {"width": 0.8, "height": 0.6})
        self.assertIn("it is larger", core.mate_refusal(self.kit["socketTypes"], floor, big.sockets[0], mechanical["socketTypes"], names))
        nozzle = core.build(mechanical["parts"]["nozzle"])
        self.assertIn("are of different types", core.mate_refusal(self.kit["socketTypes"], floor, nozzle.sockets[0], mechanical["socketTypes"], names))


@unittest.skipIf(np is None, "numpy is not installed")
class FrameKitTests(unittest.TestCase):
    """The frame kit: every shell an extrude, a PROFILES section along a path. Its mount and pivot are mechanical's, so a
    frame part seats on a mechanical one."""
    PARTS = ["beam_i", "channel", "tee", "angle", "box_beam", "truss", "portal", "gusset", "wedge"]

    @classmethod
    def setUpClass(cls):
        cls.kit = core.load_kit("frame")
        cls.mechanical = core.load_kit("mechanical")

    def draws(self, name):
        part = self.kit["parts"][name]
        rng = random.Random(f"frame.{name}")
        draws = [{p["name"]: p[key] for p in part["params"]} for key in ("default", "min", "max")]
        for _ in range(16):
            draws.append({p["name"]: rng.randint(p["min"], p["max"]) if p["type"] == "integer" else rng.uniform(p["min"], p["max"])
                          for p in part["params"]})
        return part, draws

    def test_the_kit_is_its_nine_parts_and_two_of_mechanicals_socket_types(self):
        """frame-kit-holds. Mutant E10 (frame's mount declared 'equal'): the types differ from mechanical's."""
        self.assertEqual(list(self.kit["parts"]), self.PARTS)
        self.assertEqual(self.kit["socketTypes"], {name: self.mechanical["socketTypes"][name] for name in ("mount", "pivot")})
        ends = [("end_a", "mount"), ("end_b", "mount")]
        self.assertEqual({name: [(s["name"], s["type"]) for s in part["sockets"]] for name, part in self.kit["parts"].items()}, {
            "beam_i": ends, "channel": ends, "tee": ends, "angle": ends, "box_beam": ends, "truss": ends,
            "portal": [("foot_a", "mount"), ("foot_b", "mount")], "gusset": [("leg_a", "mount"), ("leg_b", "mount")],
            "wedge": [("base", "mount"), ("back", "mount")]})
        kinds = {s["of"]["shape"] if s["shape"] == "repeat" else s["shape"] for part in self.kit["parts"].values() for s in part["shapes"]}
        self.assertEqual(kinds, {"extrude"})

    def test_every_part_holds_everywhere(self):
        """frame-kit-holds: at the default, every minimum, every maximum and 16 seeded draws each part is closed shells
        wound outward, of positive volume and under 20000 faces, each socket a right-handed frame on a face that
        faces its z and holds its origin."""
        for name in self.PARTS:
            part, draws = self.draws(name)
            for given in draws:
                b = core.build(part, given)
                self.assertTrue(closed_and_oriented(b), f"{name} {given}")
                self.assertLessEqual(len(b.counts), 20000)
                self.assertGreater(signed_volume(b), 0.0)
                self.assertFalse(bool(b.smooth.any()))
                self.assertEqual(len(b.sockets), 2)
                for socket in b.sockets:
                    frame = socket["matrix"][:3, :3]
                    # exact: a frame part's socket axes are named axes, so its frame is a signed permutation
                    self.assertEqual((float(np.abs(frame.T @ frame - np.eye(3)).max()), float(np.linalg.det(frame))), (0.0, 1.0))
                    self.assertLess(socket_seat(b, socket), SEATED, f"{name}.{socket['name']} {given}")
                    self.assertGreater(socket["size"], 0.0)

    def test_a_truss_is_two_chords_a_vertical_a_bay_and_a_diagonal_a_bay(self):
        """frame-kit-holds: 2 + (2*pairs + 1) + 2*pairs shells; the diagonals rise then fall, bay by bay, each from
        one chord's axis to the other's."""
        part = self.kit["parts"]["truss"]
        for pairs in (1, 4, 16):
            b = core.build(part, {"pairs": pairs, "length": 3.2, "height": 0.4})
            self.assertEqual((b.shell_count, len(b.counts)), (2 + (2 * pairs + 1) + 2 * pairs, 6 * (4 * pairs + 3)))
            bay = 3.2 / (2 * pairs)
            shells = b.V.reshape(-1, 8, 3)
            self.assertLess(float(np.abs(np.array([shells[:2, :, 0].min(axis=1), shells[:2, :, 0].max(axis=1)]).T - [-0.015, 3.215]).max()), PLACED)  # each chord runs to the end verticals' outer faces
            self.assertLess(float(np.abs(shells[2:2 * pairs + 3].mean(axis=1) - [[k * bay, 0, 0.2] for k in range(2 * pairs + 1)]).max()), PLACED)
            self.assertLess(float(np.abs(shells[2 * pairs + 3:].mean(axis=1) - [[(k + 0.5) * bay, 0, 0.2] for k in list(range(0, 2 * pairs, 2)) + list(range(1, 2 * pairs, 2))]).max()), PLACED)
            rising, falling = shells[2 * pairs + 3], shells[3 * pairs + 3]
            self.assertLess(float(np.abs(np.array([rising[:4].mean(axis=0), rising[4:].mean(axis=0)]) - [[0, 0, 0], [bay, 0, 0.4]]).max()), PLACED)
            self.assertLess(float(np.abs(np.array([falling[:4].mean(axis=0), falling[4:].mean(axis=0)]) - [[bay, 0, 0.4], [2 * bay, 0, 0]]).max()), PLACED)

    def test_the_portals_corners_are_mitred(self):
        """frame-kit-holds: at each corner every point of the section stands as far from the leg's axis as from the
        beam's, which is its own height in the section (unmitred, 0.707 of it from each): the section's height lies in
        the frame's plane. Mutant F1 (a sweep with no mitre)."""
        part, draws = self.draws("portal")
        for given in draws[:6]:
            b = core.build(part, given)
            env = b.params
            across = np.abs(core.profile("I", env["w"], env["h"], min(env["t"], 0.45 * min(env["w"], env["h"])))[:, 1])
            for ring, corner in ((1, [-env["width"] / 2, 0.0, env["height"]]), (2, [env["width"] / 2, 0.0, env["height"]])):
                off = np.abs(b.V[12 * ring:12 * ring + 12] - corner)
                self.assertLess(float(np.abs(off[:, [0, 2]] - across[:, None]).max()), PLACED, given)
            self.assertEqual((b.shell_count, b.counts.tolist()), (1, [4] * 36 + [12, 12]))

    def test_the_portal_stands_its_web_in_plane_and_its_feet_apart(self):
        """portal-web-across-plane, frame-layout-unpinned. The I section's height h lies in the xz plane and its flanges
        run w across y, at every point of the path: the frame is width + h wide, w deep and height + h / 2 tall, and
        its web is the plate on y 0. foot_a stands under the leg at -width / 2 and foot_b under the one at +width / 2,
        each on its own end cap. Mutants P1 (one up +y: the web across the plane, the frame h deep) and S9 (foot_b at
        -width / 2, on foot_a)."""
        part = self.kit["parts"]["portal"]
        for given in ({"width": 1.2, "height": 0.9, "w": 0.06, "h": 0.2, "t": 0.01}, {"width": 0.8, "height": 1.5, "w": 0.3, "h": 0.05, "t": 0.004}):
            b = core.build(part, given)
            width, height, w, h, t = (given[key] for key in ("width", "height", "w", "h", "t"))
            self.assertLess(float(np.abs(np.ptp(b.V, axis=0) - [width + h, w, height + h / 2]).max()), PLACED, given)
            ring = b.V.reshape(4, 12, 3)
            self.assertLess(float(np.abs(ring[:, 1] - ring[:, 0] - [0.0, -w, 0.0]).max()), PLACED, given)   # a flange's edge runs across y
            self.assertLess(float(np.abs(np.abs(ring[:, [3, 4, 9, 10], 1]) - t / 2).max()), PLACED, given)  # the web's four corners, t / 2 off the plane
            feet = {s["name"]: s["matrix"] for s in b.sockets}
            self.assertEqual(list(feet), ["foot_a", "foot_b"])
            for name, side, cap in (("foot_a", -1.0, ring[0]), ("foot_b", 1.0, ring[3])):
                self.assertLess(float(np.abs(feet[name][:3, 3] - [side * width / 2, 0.0, 0.0]).max()), PLACED, name)
                self.assertLess(float(np.abs(feet[name][:3, 3] - cap.mean(axis=0)).max()), PLACED, name)  # at the middle of its own cap
                self.assertEqual((feet[name][:3, 2].tolist(), feet[name][:3, 1].tolist()), ([0.0, 0.0, -1.0], [0.0, 1.0, 0.0]))

    def test_a_beam_is_w_across_x_and_h_along_y(self):
        """frame-layout-unpinned. Each of the five beams runs length along +z from 0, w wide across x and h tall along
        y, about its axis. Mutant S14 (box_beam's w and h swapped)."""
        for name in ("beam_i", "channel", "tee", "angle", "box_beam"):
            b = core.build(self.kit["parts"][name], {"length": 0.7, "w": 0.05, "h": 0.2})
            self.assertLess(float(np.abs(np.array([b.V.min(axis=0), b.V.max(axis=0)]) - [[-0.025, -0.1, 0.0], [0.025, 0.1, 0.7]]).max()), PLACED, name)

    def test_builds_are_deterministic(self):
        for part in self.kit["parts"].values():
            a, b = core.build(part), core.build(part)
            self.assertEqual((a.V.tobytes(), a.faces.tobytes(), a.counts.tobytes(), a.smooth.tobytes()),
                             (b.V.tobytes(), b.faces.tobytes(), b.counts.tobytes(), b.smooth.tobytes()))
            self.assertEqual((a.V.dtype, a.faces.dtype, a.counts.dtype), (np.float64, np.int32, np.int32))

    def test_a_beam_seats_on_a_mechanical_bracket(self):
        """cross-kit-types. Mutant E10: kit 'frame' declares mount 'equal' and kit 'mechanical' 'fits', and nothing mates."""
        names = ("mechanical", "frame")
        bracket, beam = core.build(self.mechanical["parts"]["bracket"]), core.build(self.kit["parts"]["beam_i"])
        mount, end = core.joint(self.mechanical["parts"]["bracket"], bracket, "mount", self.kit["parts"]["beam_i"], beam, "end_a")
        self.assertEqual((mount["size"], end["size"]), (0.09, 0.08))
        self.assertIsNone(core.mate_refusal(self.mechanical["socketTypes"], mount, end, self.kit["socketTypes"], names))
        seated = core.mate(mount, end) @ end["matrix"]
        self.assertLess(float(np.abs(seated[:3, 3]).max()), PLACED)
        self.assertEqual(seated[:3, 2].tolist(), [0.0, 0.0, 1.0])  # the beam's end faces the bracket's foot and the beam runs on along -z
        wide = core.build(self.kit["parts"]["box_beam"], {"w": 0.2, "h": 0.2})
        self.assertIn("it is larger", core.mate_refusal(self.mechanical["socketTypes"], mount, wide.sockets[0], self.kit["socketTypes"], names))
        self.assertIn("are of different types", core.mate_refusal(self.mechanical["socketTypes"], bracket.sockets[1], end, self.kit["socketTypes"], names))


@unittest.skipIf(np is None, "numpy is not installed")
class FittingsKitTests(unittest.TestCase):
    """kits/fittings.v0.json: what brokkr_kitbash.plate stands on a face."""
    PARTS = ["bolt", "slot", "pit", "vents", "access_port", "port_bolts", "handle", "eye", "louvres"]

    @classmethod
    def setUpClass(cls):
        cls.kit = core.load_kit("fittings")

    def shells(self, built):
        """Each shape's faces as a Built of their own: a part's shells stand through each other, and each is held closed."""
        counts = built.counts.tolist()
        starts = np.concatenate([[0], np.cumsum(counts)[:-1]])
        for index in sorted(set(built.shape.tolist())):
            own = [k for k in range(len(counts)) if built.shape[k] == index]
            yield built._replace(faces=np.concatenate([built.faces[starts[k]:starts[k] + counts[k]] for k in own]), counts=np.array([counts[k] for k in own]))

    def test_the_kit_is_its_nine_parts_and_no_sockets(self):
        self.assertEqual(list(self.kit["parts"]), self.PARTS)
        self.assertEqual(self.kit["socketTypes"], {})
        self.assertEqual([part["sockets"] for part in self.kit["parts"].values()], [[]] * 9)

    def test_the_defaults_are_the_kits_doc(self):
        """What a row that names no params gets, part by part."""
        self.assertEqual({name: {p["name"]: p["default"] for p in part["params"]} for name, part in self.kit["parts"].items()}, {
            "bolt": {"r": 0.017}, "slot": {"w": 0.2, "h": 0.04}, "pit": {"w": 0.2, "h": 0.04, "depth": 0.012, "count": 1, "pitch": 0},
            "vents": {"w": 0.3, "h": 0.03, "count": 4}, "access_port": {"r": 0.12}, "port_bolts": {"r": 0.12}, "handle": {"length": 0.3, "lift": 0.065, "r": 0.016},
            "eye": {"size": 0.1}, "louvres": {"w": 0.6, "h": 0.72, "n": 6, "depth": 0.05, "frame": 0.07, "slant": 25}})

    def test_every_part_builds_closed_and_wound_out_from_the_face(self):
        for name, part in self.kit["parts"].items():
            rng = random.Random(f"fittings.{name}")
            draws = [{}] + [{p["name"]: rng.randint(p["min"], p["max"]) if p["type"] == "integer" else rng.uniform(p["min"], p["max"]) for p in part["params"]} for _ in range(16)]
            for draw in draws:
                if name == "louvres" and draw and draw["frame"] >= min(draw["w"], draw["h"]):
                    with self.assertRaises(core.KitError):
                        core.build(part, draw)
                    continue
                if name == "handle" and draw and draw["r"] > 0.25 * min(0.4 * draw["lift"], 0.2 * draw["length"]):
                    try:                                                      # a bar thick against its bend may fold on the inside of a turn: core refuses it by name
                        core.build(part, draw)
                    except core.KitError as error:
                        self.assertIn("the section folds there", str(error))
                    continue
                built = core.build(part, draw)
                self.assertTrue(closed_and_oriented(built), (name, draw))
                for shell in self.shells(built):
                    self.assertGreater(signed_volume(shell), 0, (name, draw))
                self.assertGreater(float(built.V[:, 2].max()), 0.0, (name, draw))
            floor = float(core.build(part).V[:, 2].min())
            self.assertGreaterEqual(floor, {"bolt": -0.0005, "handle": -0.004, "eye": -0.002, "louvres": -0.008}.get(name, 0.0), name)   # what a part sinks into the face at its defaults

    def test_the_bolt_is_the_tracks_washer_and_head(self):
        built = core.build(self.kit["parts"]["bolt"], {"r": 0.017})
        washer, head = built.V[:28], built.V[28:]
        self.assertLess(float(np.abs(np.linalg.norm(washer[:, :2], axis=1) - 1.55 * 0.017).max()), 1e-15)
        self.assertLess(float(np.abs(np.linalg.norm(head[:, :2], axis=1) - 0.017).max()), 1e-15)
        self.assertEqual(sorted(set(np.round(built.V[:, 2], 12).tolist())), [-0.0005, 0.0035, 0.0035 + 0.7 * 0.017])
        self.assertLess(abs(float(head[0, 0])), 1e-15)                         # a corner on +y, as the tracks' heads stand


    # Shapes: each part at params off its defaults, every shell's place and size from the kit's doc. A reading is how
    # far a built point or extent stands from the stated one (metres). Shipped: float rounding, held as 2.2e-16 a metre.
    # Least claimed mutants: port_bolts' heads on 0.9 r (0.91 shipped) at r 0.1, a slot bar 0.001 off, the port's heads
    # 0.001 up: each reads 1e-3. The bound is the geometric mean, 4.7e-10 (lodur:ruling:deterministic-bound-margin).
    SHAPED = 4.7e-10
    TOPOLOGY = {"slot": (32, 24, 4), "pit": (24, 18, 3), "vents": (24, 18, 3), "access_port": (170, 196, 1), "port_bolts": (96, 64, 8),
                "handle": (112, 82, 5), "eye": (200, 188, 5), "louvres": (64, 48, 8)}

    def pieces(self, built, each=None):
        """Each shape's points; a repeat's copies apart, `each` points a copy."""
        counts = built.counts.tolist()
        starts = np.concatenate([[0], np.cumsum(counts)[:-1]]).astype(int)
        out = []
        for index in sorted(set(built.shape.tolist())):
            points = built.V[sorted({int(v) for k in range(len(counts)) if built.shape[k] == index for v in built.faces[starts[k]:starts[k] + counts[k]]})]
            out += [points[i:i + each] for i in range(0, len(points), each)] if each else [points]
        return out

    def box(self, points, centre, size, slant=0.0):
        """How far a box's extents stand from a box of size about centre, turned slant degrees about x."""
        c, s = math.cos(math.radians(slant)), abs(math.sin(math.radians(slant)))
        half = np.array([size[0] / 2, size[1] / 2 * c + size[2] / 2 * s, size[1] / 2 * s + size[2] / 2 * c])
        return float(np.abs(np.array([points.min(axis=0), points.max(axis=0)]) - [np.array(centre) - half, np.array(centre) + half]).max())

    def tube(self, points, axis, radius, low, high):
        """How far a tube's points stand from radius about the vertical through axis (x, y), from low to high."""
        return max(float(np.abs(np.linalg.norm(points[:, :2] - axis, axis=1) - radius).max()), abs(float(points[:, 2].min()) - low), abs(float(points[:, 2].max()) - high))

    def built(self, name, params):
        b = core.build(self.kit["parts"][name], core.parse_params(params))
        self.assertEqual((len(b.V), len(b.counts), b.shell_count), self.TOPOLOGY[name], name)
        self.assertTrue(closed_and_oriented(b), name)
        return b

    def test_slot_and_pit_are_their_boxes(self):
        """The slot's four bars around a w by h opening, 0.032 wide and 0.028 tall; the pit's count boxes pitch apart."""
        w, h = 0.3, 0.1
        bars = self.pieces(self.built("slot", "w=0.3; h=0.1"))
        for points, centre, size in zip(bars, ([0, h / 2 + 0.016, 0.014], [0, -h / 2 - 0.016, 0.014], [w / 2 + 0.016, 0, 0.014], [-w / 2 - 0.016, 0, 0.014]),
                                        ([w + 0.06, 0.032, 0.028],) * 2 + ([0.032, h, 0.028],) * 2):
            self.assertLess(self.box(points, centre, size), self.SHAPED, centre)
        for k, points in enumerate(self.pieces(self.built("pit", "w=0.1; h=0.03; depth=0.02; count=3; pitch=0.08"), 8)):
            self.assertLess(self.box(points, [0, -0.08 + 0.08 * k, 0.01], [0.1, 0.03, 0.02]), self.SHAPED, k)

    def test_vents_and_louvres_lean_their_own_ways(self):
        """A vents lip is tilted 28 degrees with its upper edge down to the face; a louvre slat is turned slant
        degrees with its upper edge up off it."""
        h = 0.04
        for k, points in enumerate(self.pieces(self.built("vents", "w=0.2; h=0.04; count=3"), 8)):
            self.assertLess(self.box(points, [0, 0.75 * h - 2.7 * h + 2.7 * h * k, 0.014], [0.24, 0.9 * h, 0.012], 28), self.SHAPED, k)
            self.assertLess(float(points[np.argmax(points[:, 1]), 2]), 0.014, k)
        w, h, n, depth, frame = 0.5, 0.4, 4, 0.06, 0.05
        louvres = self.built("louvres", "w=0.5; h=0.4; n=4; depth=0.06; frame=0.05; slant=30")
        for points, centre, size in zip(self.pieces(louvres)[:4], ([0, -h / 2, depth / 2], [0, h / 2, depth / 2], [-w / 2, 0, depth / 2], [w / 2, 0, depth / 2]),
                                        ([w + frame, frame, depth],) * 2 + ([frame, h + frame, depth],) * 2):
            self.assertLess(self.box(points, centre, size), self.SHAPED, centre)
        pitch = (h - frame) / n
        for k, points in enumerate(self.pieces(louvres, 8)[4:]):
            self.assertLess(self.box(points, [0, -0.5 * (h - frame) + 0.5 * pitch + pitch * k, 0.3 * depth], [w - frame, 0.75 * pitch, 0.25 * depth], 30), self.SHAPED, k)
            self.assertGreater(float(points[np.argmax(points[:, 1]), 2]), 0.3 * depth, k)

    def test_access_port_is_its_profile_turned_and_its_heads_on_the_rim(self):
        """The port's 28 turns of its eight profile points; eight hex heads of 0.07 r on 0.91 r at 45 degree steps,
        from the shoulder (0.035) up 0.012."""
        r = 0.1
        port = self.built("access_port", "r=0.1")
        turned = {(round(float(np.hypot(x, y)) / r, 9), round(float(z), 9)) for x, y, z in port.V}
        self.assertEqual(turned, {(0.0, 0.0), (1.0, 0.0), (1.0, 0.035), (0.82, 0.05), (0.82, 0.022), (0.34, 0.022), (0.34, 0.045), (0.0, 0.045)})
        for k, points in enumerate(self.pieces(self.built("port_bolts", "r=0.1"))):
            turn = math.radians(45 * k)
            self.assertLess(self.tube(points, 0.91 * r * np.array([math.cos(turn), math.sin(turn)]), 0.07 * r, 0.035, 0.047), self.SHAPED, k)

    def test_handle_and_eye_stand_their_shells(self):
        """The handle's bar 2 r square from 0.004 under the face to lift + r, its posts length apart on a washer of
        2.3 r and a hex foot of 1.5 r; the eye's pad, two heads 0.72 size off its middle, a neck, and a ring of 0.29
        to 0.55 size about 0.012 + 0.62 size, 0.26 size thick across x."""
        length, lift, r = 0.4, 0.08, 0.012
        bar, *feet = self.pieces(self.built("handle", "length=0.4; lift=0.08; r=0.012"))
        self.assertLess(float(np.abs(np.array([bar.min(axis=0), bar.max(axis=0)]) - [[-r, -length / 2 - r, -0.004], [r, length / 2 + r, lift + r]]).max()), self.SHAPED)
        for points, y, radius, low in zip(feet, (-1, 1, -1, 1), (2.3 * r, 2.3 * r, 1.5 * r, 1.5 * r), (0.0, 0.0, 0.008, 0.008)):
            self.assertLess(self.tube(points, [0, y * length / 2], radius, low, low + 0.008), self.SHAPED, (y, radius))
        size = 0.12
        pad, *heads, neck, ring = self.pieces(self.built("eye", "size=0.12"))
        self.assertLess(self.box(pad, [0, 0, 0.004], [1.1 * size, 2 * size, 0.012]), self.SHAPED)
        for points, y in zip(heads, (-1, 1)):
            self.assertLess(self.tube(points, [0, y * 0.72 * size], 0.11 * size, 0.01, 0.018), self.SHAPED, y)
        self.assertLess(self.box(neck, [0, 0, 0.012 + 0.1 * size], [0.34 * size, 0.5 * size, 0.24 * size]), self.SHAPED)
        across = np.hypot(ring[:, 1], ring[:, 2] - (0.012 + 0.62 * size))
        self.assertLess(max(abs(float(across.min()) - 0.29 * size), abs(float(across.max()) - 0.55 * size), abs(float(np.abs(ring[:, 0]).max()) - 0.13 * size)), self.SHAPED)


class SurfaceFrameTests(unittest.TestCase):
    """surface-frame: the frame brokkr_kitbash.cut gives a cutter. Bounds: a shipped reading is float rounding (worst
    4.4e-16 over the draws) and the least mutant's is 0.31 (S4, the roll dropped, at roll 18); 1e-9 separates them by
    2e6 and 3e8 (lodur:ruling:deterministic-bound-margin, geometric mean 1.2e-8)."""
    EXACT = 1.2e-8

    def test_z_is_the_normal_y_is_up_s_projection_and_the_frame_is_right_handed(self):
        rng = random.Random("surface-frame")
        for _ in range(64):
            point, normal, up = ([rng.uniform(-3, 3) for _ in range(3)] for _ in range(3))
            frame = core.surface_frame(point, normal, up)
            turn, n = frame[:3, :3], np.array(normal) / np.linalg.norm(normal)
            self.assertLess(np.abs(turn.T @ turn - np.eye(3)).max(), self.EXACT)
            self.assertLess(abs(np.linalg.det(turn) - 1.0), self.EXACT)
            self.assertLess(np.abs(frame[:3, 2] - n).max(), self.EXACT)
            self.assertLess(np.abs(frame[:3, 3] - point).max(), self.EXACT)
            self.assertGreater(float(frame[:3, 1] @ up), 0.0)
            self.assertLess(abs(float(np.cross(n, up) @ frame[:3, 1])), self.EXACT * 10)  # y lies in the plane of up and the normal
            self.assertEqual(frame[3].tolist(), [0.0, 0.0, 0.0, 1.0])
        self.assertLess(np.abs(core.surface_frame((1, 2, 3), (0, 0, 5), (0, 2, 9)) - [[1, 0, 0, 1], [0, 1, 0, 2], [0, 0, 1, 3], [0, 0, 0, 1]]).max(), self.EXACT)

    def test_roll_turns_the_frame_about_the_normal_right_handed(self):
        """Mutant S4 (surface_frame without the roll)."""
        rng = random.Random("surface-roll")
        for roll in (18.0, 90.0, -37.0, 180.0, 360.0):
            point, normal, up = ([rng.uniform(-3, 3) for _ in range(3)] for _ in range(3))
            flat, turned = core.surface_frame(point, normal, up), core.surface_frame(point, normal, up, roll)
            read = math.degrees(math.atan2(np.cross(flat[:3, 1], turned[:3, 1]) @ flat[:3, 2], flat[:3, 1] @ turned[:3, 1]))
            self.assertLess(abs((read - roll + 180.0) % 360.0 - 180.0), 1e-6)
            self.assertLess(np.abs(turned[:, 2:] - flat[:, 2:]).max(), self.EXACT)
        quarter = core.surface_frame((0, 0, 0), (0, 0, 1), (0, 1, 0), 90.0)
        self.assertLess(np.abs(quarter[:3, 1] - [-1.0, 0.0, 0.0]).max(), self.EXACT)  # as mate's roll: y turns toward -x

    def test_a_zero_normal_and_an_up_along_the_normal_are_refused(self):
        with self.assertRaisesRegex(core.KitError, r"normal \(0, 0, 0\) has no direction"):
            core.surface_frame((0, 0, 0), (0, 0, 0), (0, 0, 1))
        for up in ((0, 0, 1), (0, 0, -4), (0, 0, 0), (1e-7, 0, 1)):
            with self.assertRaisesRegex(core.KitError, r"up \[.*\] runs along the surface normal \[0\.0, 0\.0, 1\.0\]"):
                core.surface_frame((0, 0, 0), (0, 0, 2), up)
        core.surface_frame((0, 0, 0), (0, 0, 2), (1e-5, 0, 1))


@unittest.skipIf(np is None, "numpy is not installed")
class MateTests(unittest.TestCase):
    """core.mate, residual, mate_refusal and joint. The four bounds sit at the geometric mean of the shipped worst
    reading and the least claimed mutant's (lodur:ruling:deterministic-bound-margin); a shipped reading of exactly
    0 is taken as one float step (2.2e-16; 2.8e-14 degrees for the roll, which is read through a sum with 180)."""
    PAIRS = [("pipe_fitting", {}, "c", "nozzle", {"throat_r": 0.05}, "mount"), ("pipe_fitting", {}, "b", "tank", {"radius": 0.25}, "port_b"),
             ("strut", {"width": 0.09}, "end_b", "actuator", {"body_r": 0.06}, "rod_end"), ("tank", {}, "saddle", "radiator_stack", {}, "base"),
             ("plate", {}, "front", "vent", {"width": 0.2, "height": 0.15}, "back")]
    ORIGIN = 6.2e-8    # shipped 8.9e-16; least mutant 4.36 (the child socket's inverse replaced by its transpose); separation 4.9e15
    NORMAL = 2.1e-8    # shipped 0; least mutant 1.974 (A1, FLIP dropped); separation above 8e15
    ROLL = 2.2e-6      # degrees. shipped 0; least mutant 180 (A2, roll sign reversed, at roll -90); separation above 6e15
    RESIDUAL = 4.2e-8  # shipped 8.9e-16; least mutant 1.999 (A1 and A2 both); separation 2.2e15

    @classmethod
    def setUpClass(cls):
        cls.kit = core.load_kit("mechanical")

    def sockets(self, parent, parent_params, parent_socket, child, child_params, child_socket):
        parts = self.kit["parts"]
        return core.joint(parts[parent], core.build(parts[parent], parent_params), parent_socket,
                          parts[child], core.build(parts[child], child_params), child_socket)

    def test_a_mated_child_sits_on_the_parent_socket_at_its_roll(self):
        """mate-math, read from the two world frames and not through core.residual. Mutants A1 (FLIP dropped: the
        normals agree instead of opposing) and A2 (roll sign reversed)."""
        rng = random.Random("mate")
        worst = {"origin": 0.0, "normal": 0.0, "roll": 0.0, "residual": 0.0}
        for pair in self.PAIRS:
            sp, sc = self.sockets(*pair)
            self.assertIsNone(core.mate_refusal(self.kit["socketTypes"], sp, sc), pair)
            for _ in range(4):
                world = np.eye(4)
                world[:3, :3] = core._rotation([rng.uniform(-180, 180) for _ in range(3)])
                world[:3, 3] = [rng.uniform(-5, 5) for _ in range(3)]
                for roll in (0.0, 37.0, -90.0, 180.0):
                    child = world @ core.mate(sp, sc, roll)
                    a, b = world @ sp["matrix"], child @ sc["matrix"]
                    read = math.degrees(math.atan2(np.cross(a[:3, 1], b[:3, 1]) @ a[:3, 2], a[:3, 1] @ b[:3, 1]))  # the child's y from the parent's, about the parent's z
                    worst["origin"] = max(worst["origin"], float(np.abs(a[:3, 3] - b[:3, 3]).max()))
                    worst["normal"] = max(worst["normal"], float(np.abs(a[:3, 2] + b[:3, 2]).max()))
                    worst["roll"] = max(worst["roll"], abs((read - roll + 180.0) % 360.0 - 180.0))
                    worst["residual"] = max(worst["residual"], core.residual(world, sp, child, sc, roll))
                    self.assertLess(np.abs(child[:3, :3].T @ child[:3, :3] - np.eye(3)).max(), 1e-12)
                    if roll == 0.0:
                        self.assertLess(np.abs(a[:3, 1] - b[:3, 1]).max(), self.NORMAL, "roll 0 lines the two ys up")
        self.assertLess(worst["origin"], self.ORIGIN)
        self.assertLess(worst["normal"], self.NORMAL)
        self.assertLess(worst["roll"], self.ROLL)
        self.assertLess(worst["residual"], self.RESIDUAL)

    def test_a_pin_hinges_at_its_roll(self):
        """pin-hinge. A pivot's z runs along its pin and its y along the part, so two pinned members share the pin's axis
        and stand the roll apart about it; at roll 0 they line up. Mutant J2 (the strut's end_b with y -z): half a turn off.
        Bounds are MateTests' own: the readings are the same arithmetic."""
        parts = self.kit["parts"]
        strut, ram = core.build(parts["strut"], {"width": 0.09}), core.build(parts["actuator"], {"body_r": 0.06})
        worst = {"origin": 0.0, "normal": 0.0, "angle": 0.0}
        for parent_name in ("end_a", "end_a_back", "end_b", "end_b_back"):
            for child_name in ("base", "base_back", "rod_end", "rod_end_back"):
                sp, sc = core.joint(parts["strut"], strut, parent_name, parts["actuator"], ram, child_name)
                self.assertIsNone(core.mate_refusal(self.kit["socketTypes"], sp, sc))
                self.assertEqual((abs(sp["matrix"][1, 2]), sp["matrix"][2, 1], abs(sc["matrix"][1, 2]), sc["matrix"][2, 1]), (1.0, 1.0, 1.0, 1.0))  # z the pin (the part's y), y the part's z
                for roll in (0.0, 37.0, -90.0, 150.0):
                    child = core.mate(sp, sc, roll)  # the strut stands at the identity
                    pin, there = sp["matrix"][:3, 2], child @ sc["matrix"]
                    read = math.degrees(math.atan2(np.cross([0.0, 0.0, 1.0], child[:3, 2]) @ pin, child[2, 2]))  # the ram's +z from the strut's, about the pin
                    worst["origin"] = max(worst["origin"], float(np.abs(sp["matrix"][:3, 3] - there[:3, 3]).max()))
                    worst["normal"] = max(worst["normal"], float(np.abs(pin + there[:3, 2]).max()))
                    worst["angle"] = max(worst["angle"], abs((read - roll + 180.0) % 360.0 - 180.0))
        self.assertLess(worst["origin"], self.ORIGIN)
        self.assertLess(worst["normal"], self.NORMAL)
        self.assertLess(worst["angle"], self.ROLL)

    def test_a_bracket_turned_half_pins_on_its_own_plane(self):
        """bracket-half-turn. A bracket seated on a lug at roll 0 and one seated there at roll 180 put their pivots at one
        point with normals opposed, because the pivot face lies on the mount's centre plane; so brackets on two lugs, one
        turned half, face each other across one plane and a brace between them closes. Mutant J1 (the pivot face at
        x = -ear_t): the two origins stand 2*ear_t apart. Mutant J13 (a lug socket's z flipped) dies in kit-holds."""
        parts = self.kit["parts"]
        tank = core.build(parts["tank"], {"radius": 0.3})
        for given in ({}, {"width": 0.03, "height": 0.3, "ear_t": 0.04, "pin_r": 0.054}):
            bracket = core.build(parts["bracket"], given)
            for lug in ("lug_a", "lug_b", "lug_a_back", "lug_b_back"):
                sp, sc = core.joint(parts["tank"], tank, lug, parts["bracket"], bracket, "mount")
                self.assertIsNone(core.mate_refusal(self.kit["socketTypes"], sp, sc))
                pivot = next(s["matrix"] for s in bracket.sockets if s["name"] == "pivot")
                straight, turned = core.mate(sp, sc, 0.0) @ pivot, core.mate(sp, sc, 180.0) @ pivot
                self.assertLess(float(np.abs(straight[:3, 3] - turned[:3, 3]).max()), self.ORIGIN)
                self.assertLess(float(np.abs(straight[:3, 2] + turned[:3, 2]).max()), self.NORMAL)
                self.assertLess(max(abs(float(straight[:3, 2] @ sp["matrix"][:3, k])) for k in (1, 2)), self.NORMAL)  # the pin runs across the tank: a leg swings in a plane through its axis
                self.assertAlmostEqual(float((straight[:3, 3] - sp["matrix"][:3, 3]) @ sp["matrix"][:3, 2]), bracket.params["height"], places=12)
        with_default_tank = core.joint(parts["tank"], core.build(parts["tank"]), "lug_a", parts["bracket"], core.build(parts["bracket"]), "mount")
        self.assertIn("it is larger", core.mate_refusal(self.kit["socketTypes"], *with_default_tank))  # a lug seats a plate up to 0.3 of the tank's radius

    CLOSED = 2.5e-9    # shipped 2.2e-16; least mutant 0.028 (J1, the bracket's pivot face 2*ear_t off its centre plane); separation 1.1e7

    def brace(self, length, turned=180.0, off=0.0):
        """(leg world, its rod_end, brace world, its end_b) of a braced leg on a tank's +x lugs: a bracket on lug_b
        carries an actuator by its base, a bracket on lug_a at roll `turned` carries a strut of this length by end_a,
        and the two rolls are solved by the law of cosines so the strut's end_b meets the rod's pin."""
        parts = self.kit["parts"]
        built = {name: core.build(parts[part], given) for name, part, given in (
            ("tank", "tank", {"radius": 0.3, "length": 1.2}), ("bracket", "bracket", {}), ("leg", "actuator", {}), ("brace", "strut", {"width": 0.09, "length": length}))}
        socket = lambda name, key: next(s for s in built[name].sockets if s["name"] == key)  # noqa: E731
        upper = core.mate(socket("tank", "lug_b"), socket("bracket", "mount"), 0.0)
        lower = core.mate(socket("tank", "lug_a"), socket("bracket", "mount"), turned)
        p1, p2 = upper @ socket("bracket", "pivot")["matrix"], lower @ socket("bracket", "pivot")["matrix"]
        a = socket("leg", "rod_end")["matrix"][2, 3] - socket("leg", "base")["matrix"][2, 3]   # pin to pin along the leg
        b = socket("brace", "end_b")["matrix"][2, 3] - socket("brace", "end_a")["matrix"][2, 3]
        d = float(np.linalg.norm(p2[:3, 3] - p1[:3, 3]))
        along, out = (p2[:3, 3] - p1[:3, 3]) / d, np.array([1.0, 0.0, 0.0])                      # down the tank, and away from it
        angle = math.acos((a * a + d * d - b * b) / (2 * a * d))                                 # at the upper pin, between the tank and the leg
        knee = p1[:3, 3] + a * (math.cos(angle) * along + math.sin(angle) * out)

        def roll_to(pin, toward):  # the roll that points a pinned member's axis (its socket's y) from this pin toward a point
            toward = (toward - pin[:3, 3]) / np.linalg.norm(toward - pin[:3, 3])
            return math.degrees(math.atan2(np.cross(pin[:3, 1], toward) @ pin[:3, 2], pin[:3, 1] @ toward))

        leg = upper @ core.mate(socket("bracket", "pivot"), socket("leg", "base"), roll_to(p1, knee))
        strut = lower @ core.mate(socket("bracket", "pivot"), socket("brace", "end_a"), roll_to(p2, knee) + off)
        return leg, socket("leg", "rod_end"), strut, socket("brace", "end_b")

    def test_a_brace_closes_on_a_leg(self):
        """closure. A tree states the leg and the brace; the brace's far pin meets the leg's only by the rolls. Mutants J1
        (the bracket's pivot face at x = -ear_t: the turned bracket pins 2*ear_t off the plane), J3 (closure_residual
        drops the normal term: a bracket not turned reads 0) and J2."""
        worst = 0.0
        for length in (0.9, 1.1, 1.3):
            worst = max(worst, core.closure_residual(*self.brace(length)))
            self.assertAlmostEqual(core.closure_residual(*self.brace(length, turned=0.0)), 2.0, places=9)  # not turned: the two pin faces look the same way
            chord = 2 * (length - 0.081) * math.sin(math.radians(0.5))  # the brace swung 1 degree off: its far pin moves this far, and the residual is the move's largest entry
            self.assertTrue(chord / math.sqrt(3) - 1e-12 <= core.closure_residual(*self.brace(length, off=1.0)) <= chord + 1e-12)
        self.assertLess(worst, self.CLOSED)
        leg, rod_end, strut, end_b = self.brace(1.1)
        turned = strut @ core._roll(0.0)
        turned[:3, :3] = strut[:3, :3] @ np.linalg.inv(end_b["matrix"][:3, :3]) @ core._rotation((0.0, 0.0, 77.0)) @ end_b["matrix"][:3, :3]
        turned[:3, 3] += (strut @ end_b["matrix"])[:3, 3] - (turned @ end_b["matrix"])[:3, 3]
        self.assertLess(core.closure_residual(leg, rod_end, turned, end_b), self.CLOSED)  # a closure is a pin: any turn about it still meets
        self.assertGreater(core.residual(leg, rod_end, turned, end_b, 0.0), 0.5)

    def test_residual_is_how_far_the_child_stands_from_its_mate(self):
        sp, sc = self.sockets(*self.PAIRS[0])
        world = np.eye(4)
        world[:3, 3] = [1.0, 2.0, 3.0]
        child = world @ core.mate(sp, sc, 37.0)
        moved = child.copy()
        moved[0, 3] += 0.25
        self.assertAlmostEqual(core.residual(world, sp, moved, sc, 37.0), 0.25, places=12)
        self.assertGreater(core.residual(world, sp, child, sc, 38.0), 0.01)  # the stated roll is part of the mate
        self.assertEqual(core.FLIP.tolist(), [[-1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, -1.0, 0.0], [0.0, 0.0, 0.0, 1.0]])

    def test_what_may_mate(self):
        """mate-refusal. Mutants A3 (fits reversed), A4 (equal at 10 percent) and K10 (the equal rule's slack 5e-3)."""
        types = self.kit["socketTypes"]
        socket = lambda name, kind, size: {"name": name, "type": kind, "size": size, "matrix": np.eye(4)}  # noqa: E731
        self.assertRegex(core.mate_refusal(types, socket("p", "flange", 0.1), socket("c", "mount", 0.1)),
                         r"socket 'c' \(mount, size 0\.1\) and parent socket 'p' \(flange, size 0\.1\) are of different types")
        for kind in ("flange", "pivot"):  # equal: within 1 percent of the larger, the limit included
            self.assertIsNone(core.mate_refusal(types, socket("p", kind, 100.0), socket("c", kind, 99.0)))
            self.assertIsNone(core.mate_refusal(types, socket("p", kind, 99.0), socket("c", kind, 100.0)))
            self.assertIsNone(core.mate_refusal(types, socket("p", kind, 0.2), socket("c", kind, 0.198)))
            self.assertIn("mate at equal sizes", core.mate_refusal(types, socket("p", kind, 100.0), socket("c", kind, 98.99)))
            self.assertIn("mate at equal sizes", core.mate_refusal(types, socket("p", kind, 98.99), socket("c", kind, 100.0)))
            # equal-slack: past the 1 percent by 2.2e-6 of it. Shipped slack 1e-9; least mutant 5e-3 (K10); separation 2200 each side
            self.assertIn("mate at equal sizes", core.mate_refusal(types, socket("p", kind, 100.0), socket("c", kind, 100.0 - 1.0000022)))
            self.assertIn("mate at equal sizes", core.mate_refusal(types, socket("p", kind, 100.0 - 1.0000022), socket("c", kind, 100.0)))
        self.assertIsNone(core.mate_refusal(types, socket("p", "mount", 0.3), socket("c", "mount", 0.3)))  # fits: the child at most the parent
        self.assertIsNone(core.mate_refusal(types, socket("p", "mount", 0.3), socket("c", "mount", 0.1)))
        self.assertIn("it is larger", core.mate_refusal(types, socket("p", "mount", 0.3), socket("c", "mount", 0.3 + 1e-6)))
        self.assertIn("it is larger", core.mate_refusal(types, socket("p", "mount", 0.1), socket("c", "mount", 0.3)))
        self.assertIn("it is larger", core.mate_refusal(types, socket("p", "mount", 0.3), socket("c", "mount", 0.3 * (1 + 2.2e-6))))

    def test_kits_mate_by_the_socket_types_they_share(self):
        """cross-kit-types. Mutant S5 (mate_refusal ignores the child kit's match): a mount another kit declares 'equal' mates."""
        types = self.kit["socketTypes"]
        socket = lambda name, kind, size: {"name": name, "type": kind, "size": size, "matrix": np.eye(4)}  # noqa: E731
        hydraulic = copy.deepcopy(types)
        for kind, big, small in (("flange", 100.0, 99.0), ("pivot", 0.2, 0.198), ("mount", 0.3, 0.1)):
            self.assertIsNone(core.mate_refusal(types, socket("p", kind, big), socket("c", kind, small), hydraulic, ("mechanical", "hydraulic")))
        self.assertIn("mate at equal sizes", core.mate_refusal(types, socket("p", "flange", 100.0), socket("c", "flange", 98.0), hydraulic, ("mechanical", "hydraulic")))
        odd = {**hydraulic, "mount": {"match": "equal", "doc": ""}}
        self.assertRegex(core.mate_refusal(types, socket("p", "mount", 0.3), socket("c", "mount", 0.3), odd, ("mechanical", "odd")),
                         r"kit 'mechanical' declares socket type 'mount' with match 'fits' and kit 'odd' with match 'equal'; parts of two kits mate by socket types both declare alike")
        self.assertRegex(core.mate_refusal(odd, socket("p", "mount", 0.3), socket("c", "mount", 0.3), types, ("odd", "mechanical")),
                         r"kit 'odd' declares socket type 'mount' with match 'equal' and kit 'mechanical' with match 'fits'")
        self.assertRegex(core.mate_refusal(types, socket("p", "pivot", 0.2), socket("c", "pivot", 0.2), {"mount": types["mount"]}, ("mechanical", "bare")),
                         r"kit 'mechanical' declares socket type 'pivot' with match 'equal' and kit 'bare' does not declare it")
        self.assertIn("are of different types", core.mate_refusal(types, socket("p", "flange", 0.1), socket("c", "mount", 0.1), odd, ("mechanical", "odd")))
        self.assertIsNone(core.mate_refusal(types, socket("p", "mount", 0.3), socket("c", "mount", 0.3), None))  # one kit: as before

    def test_the_kit_s_own_flanges_do_not_meet_everywhere(self):
        """A chamber flange (ribbed_cylinder, 0.16 and up) and the plumbing (pipe_fitting, 0.14 and down) never mate
        face to face."""
        parts = self.kit["parts"]
        drum = core.build(parts["ribbed_cylinder"], {"radius": 0.08}).sockets[1]
        pipe = core.build(parts["pipe_fitting"], {"pipe_r": 0.07}).sockets[0]
        self.assertEqual((drum["size"], pipe["size"]), (0.16, 0.14))
        self.assertIn("mate at equal sizes", core.mate_refusal(self.kit["socketTypes"], drum, pipe))

    def test_a_reducer_bridges_chamber_and_plumbing(self):
        """reducer-bridges, at the ends of each range. Mutant K16 (the reducer's sockets swapped end for end): each
        socket then lies on the other flange's face."""
        parts, types = self.kit["parts"], self.kit["socketTypes"]
        for big_r, small_r in ((0.08, 0.024), (0.3, 0.07), (0.08, 0.07), (0.3, 0.024)):
            reducer = core.build(parts["reducer"], {"big_r": big_r, "small_r": small_r})
            big, small = reducer.sockets
            self.assertEqual((big["name"], small["name"], big["size"], small["size"]), ("big", "small", 2 * big_r, 2 * small_r))
            drum = core.build(parts["ribbed_cylinder"], {"radius": big_r}).sockets[1]
            tee = core.build(parts["pipe_fitting"], {"pipe_r": max(small_r, 0.03)}).sockets[0]
            port = core.build(parts["tank"], {"radius": {0.024: 0.12, 0.07: 0.35}[small_r]}).sockets[1]
            self.assertIsNone(core.mate_refusal(types, drum, big))
            self.assertIsNone(core.mate_refusal(types, big, drum))
            self.assertIsNone(core.mate_refusal(types, port, small))
            if small_r >= 0.03:
                self.assertIsNone(core.mate_refusal(types, small, tee))
            for a, b in ((big, small), (small, big), (drum, small), (tee, big), (port, big)):
                self.assertIn("mate at equal sizes", core.mate_refusal(types, a, b))
            for socket, flange in ((big, 1.35 * big_r), (small, 1.9 * small_r)):  # the face a socket lies on is its own flange's
                face = reducer.V[np.abs(reducer.V[:, 2] - socket["matrix"][2, 3]) < 1e-12]
                self.assertAlmostEqual(float(np.linalg.norm(face[:, :2], axis=1).max()), flange, places=12)
        self.assertEqual([s["matrix"][:3, 2].tolist() for s in reducer.sockets], [[0.0, 0.0, -1.0], [0.0, 0.0, 1.0]])

    def test_a_joint_is_two_named_sockets_of_one_kit(self):
        """A joint of one kit or of two (what may mate is mate_refusal's), and the unknown-socket refusals."""
        parts = self.kit["parts"]
        tank, fitting = core.build(parts["tank"]), core.build(parts["pipe_fitting"])
        sp, sc = core.joint(parts["tank"], tank, "port_b", parts["pipe_fitting"], fitting, "a")
        self.assertEqual((sp["name"], sc["name"]), ("port_b", "a"))
        other = {**parts["pipe_fitting"], "kit": "hydraulic"}
        sp, sc = core.joint(parts["tank"], tank, "port_b", other, fitting, "a")
        self.assertEqual((sp["name"], sp["size"], sc["name"], sc["size"]), ("port_b", tank.sockets[1]["size"], "a", fitting.sockets[0]["size"]))
        with self.assertRaisesRegex(core.KitError, "kit 'hydraulic' part 'pipe_fitting' has no socket 'd'; its sockets: a, b, c"):
            core.joint(parts["tank"], tank, "port_b", other, fitting, "d")
        with self.assertRaisesRegex(core.KitError, "part 'tank' has no socket 'port_c'; its sockets: port_a, port_b, saddle, lug_a, lug_b, lug_a_back, lug_b_back"):
            core.joint(parts["tank"], tank, "port_c", parts["pipe_fitting"], fitting, "a")
        with self.assertRaisesRegex(core.KitError, "part 'pipe_fitting' has no socket 'd'; its sockets: a, b, c"):
            core.joint(parts["tank"], tank, "port_b", parts["pipe_fitting"], fitting, "d")


@unittest.skipIf(np is None, "numpy is not installed")
class PoseTests(unittest.TestCase):
    """core.roll_terms, aim_roll and reach_roll: a pin's roll solved in closed form, read back through core.mate. The
    bounds sit at the geometric mean of the shipped worst reading and the least claimed mutant's
    (lodur:ruling:deterministic-bound-margin)."""
    PAIRS = MateTests.PAIRS
    AIMED = 2.1e-8     # shipped 2.2e-16; least mutant 1.91 (R1, atan2(A, B)); R6 (roll_terms' B with its sign flipped) reads 1.97; separation 8.6e15
    BEATEN = 5.0e-9    # how far a roll on the 1-degree grid may pass the solved dot. shipped 0, taken as one float step; least mutant 0.114 (R8, the dot reported without its hypot); separation 5.1e14
    REACHED = 6.6e-8   # metres off the plane. shipped 1.8e-15; least mutant 2.44 (R6); separation 1.4e15
    NEARER = 2.2e-6    # degrees the chosen root may stand farther from the current roll than the other. shipped 0, taken as 2.8e-14; least mutant 172 (R2, the farther root)

    @classmethod
    def setUpClass(cls):
        cls.kit = core.load_kit("mechanical")

    def joints(self, seed):
        """Each PAIRS joint under four seeded random parent frames: (parent world, parent socket, child socket, rng)."""
        rng, parts = random.Random(seed), self.kit["parts"]
        for parent, parent_params, parent_socket, child, child_params, child_socket in self.PAIRS:
            sp, sc = core.joint(parts[parent], core.build(parts[parent], parent_params), parent_socket,
                                parts[child], core.build(parts[child], child_params), child_socket)
            for _ in range(4):
                world = np.eye(4)
                world[:3, :3] = core._rotation([rng.uniform(-180, 180) for _ in range(3)])
                world[:3, 3] = [rng.uniform(-5, 5) for _ in range(3)]
                yield world, sp, sc, rng

    @staticmethod
    def direction(rng):
        d = np.array([rng.gauss(0, 1) for _ in range(3)])
        return d / np.linalg.norm(d)

    def aim_readings(self):
        worst = {"aimed": 0.0, "terms": 0.0, "beaten": 0.0, "least": math.inf, "cases": 0}
        for world, sp, sc, rng in self.joints("aim"):
            for name, axis in core.AXES.items():
                if abs(np.array(axis) @ sc["matrix"][:3, 2]) == 1.0:
                    continue  # the socket's own normal: the pin
                d = self.direction(rng)
                roll, dot = core.aim_roll(world, sp, sc, axis, 3.0 * d)  # any length
                A, B, C = core.roll_terms(world, sp, sc, axis, 0.0, d)
                turned = lambda r: float(d @ (world @ core.mate(sp, sc, r))[:3, :3] @ np.array(axis))  # noqa: E731
                self.assertTrue(-180.0 < roll <= 180.0, roll)
                worst["aimed"] = max(worst["aimed"], abs(dot - turned(roll)))
                worst["terms"] = max(worst["terms"], abs(dot - (C + math.hypot(A, B))))
                worst["beaten"] = max(worst["beaten"], max(turned(float(r)) for r in range(-180, 180)) - dot)
                worst["least"] = min(worst["least"], math.hypot(A, B))
                worst["cases"] += 1
        return worst

    def test_aim_is_the_roll_no_other_roll_beats(self):
        """aim-closed-form. The dot aim_roll reports is the axis's world dot after core.mate at that roll, is C + hypot(A, B),
        and no roll on a 1-degree grid passes it. Mutants R1 (atan2(A, B)) and R6 (B's sign flipped: a left-handed roll)."""
        ident = {"name": "s", "matrix": np.eye(4)}
        roll, dot = core.aim_roll(np.eye(4), ident, ident, (0.0, 1.0, 0.0), (1.0, 0.0, 0.0))  # the child's y stands at (-sin, cos, 0)
        self.assertEqual((round(roll, 9), round(dot, 12)), (-90.0, 1.0))
        roll, dot = core.aim_roll(np.eye(4), ident, ident, (1.0, 0.0, 0.0), (1.0, 1.0, 5.0))    # its x at (-cos, -sin, 0): the pin lets it reach 0.272 of the way
        self.assertEqual((round(roll, 9), round(dot, 12)), (-135.0, round(math.sqrt(2.0 / 27.0), 12)))
        self.assertEqual(core.aim_roll(np.eye(4), ident, ident, (0.0, 1.0, 0.0), (0.0, -1.0, 0.0)), (180.0, 1.0))  # half a turn is 180, never -180 (S6)
        worst = self.aim_readings()
        self.assertEqual(worst["cases"], 80)
        self.assertLess(worst["aimed"], self.AIMED)
        self.assertLess(worst["terms"], self.AIMED)
        self.assertLess(worst["beaten"], self.BEATEN)

    def reach_readings(self):
        worst = {"reached": 0.0, "residual": 0.0, "nearer": 0.0, "cases": 0}
        for world, sp, sc, rng in self.joints("reach"):
            for _ in range(3):
                point, d = [rng.uniform(-1, 1) for _ in range(3)], self.direction(rng)
                A, B, C = core.roll_terms(world, sp, sc, point, 1.0, d)
                swing, middle = math.hypot(A, B), math.degrees(math.atan2(B, A))
                for part in (-0.999, -0.4, 0.0, 0.6, 0.999):
                    height, current = C + part * swing, rng.uniform(-360, 360)
                    roll, residual = core.reach_roll(world, sp, sc, point, 2.0 * d, height, current)
                    stands = float(d @ (world @ core.mate(sp, sc, roll) @ np.array([*point, 1.0]))[:3])
                    apart = lambda r: abs((r - current + 180.0) % 360.0 - 180.0)  # noqa: E731
                    self.assertTrue(-180.0 < roll <= 180.0, roll)
                    worst["reached"] = max(worst["reached"], abs(stands - height))
                    worst["residual"] = max(worst["residual"], abs(residual - abs(stands - height)))
                    worst["nearer"] = max(worst["nearer"], apart(roll) - apart(2.0 * middle - roll))  # the other root mirrors it about the middle
                    worst["cases"] += 1
                for beyond in (-1.01, 1.01):
                    with self.assertRaisesRegex(core.KitError, re.escape(f"it reaches {C - swing:.6f} m to {C + swing:.6f} m")):
                        core.reach_roll(world, sp, sc, point, d, C + beyond * swing, 0.0)
        return worst

    def test_reach_lands_on_the_plane_by_the_nearer_root(self):
        """reach-closed-form. The chosen roll puts the point on the plane, it is the root nearer the current roll (a tie takes
        the smaller), and a height past the circle is refused with the range. Mutants R2 (the farther root) and R6."""
        ident = {"name": "s", "matrix": np.eye(4)}
        reach = lambda height, current: tuple(round(v, 9) for v in core.reach_roll(np.eye(4), ident, ident, (0.0, 1.0, 0.0), (1.0, 0.0, 0.0), height, current))  # noqa: E731
        self.assertEqual(reach(0.5, 0.0), (-30.0, 0.0))      # the point stands at x = -sin(roll): rolls -30 and -150
        self.assertEqual(reach(0.5, 170.0), (-150.0, 0.0))
        self.assertEqual(reach(0.5, -90.0), (-150.0, 0.0))   # a tie
        self.assertEqual(reach(0.5, 90.0), (-150.0, 0.0))    # and the tie across the circle
        self.assertEqual(reach(0.5, 330.0), (-30.0, 0.0))    # the current roll is read round the circle
        self.assertEqual(reach(0.0, 170.0), (180.0, 0.0))    # rolls 0 and 180: half a turn is 180, never -180 (mutant S6, the wrap's other end)
        self.assertEqual(reach(0.0, -170.0), (180.0, 0.0))
        self.assertEqual([core._wrapped(v) for v in (-180.0, 180.0, 540.0, -179.0, 0.0, 359.0)], [180.0, 180.0, 180.0, -179.0, 0.0, -1.0])
        with self.assertRaisesRegex(core.KitError, r"no roll brings the point to 1\.500000 m along \(1\.0, 0\.0, 0\.0\); it reaches -1\.000000 m to 1\.000000 m"):
            reach(1.5, 0.0)
        worst = self.reach_readings()
        self.assertEqual(worst["cases"], 300)
        self.assertLess(worst["reached"], self.REACHED)
        self.assertLess(worst["residual"], self.REACHED)
        self.assertLess(worst["nearer"], self.NEARER)

    def floor_readings(self):
        """(the largest hypot(A, B) of an axis along the pin or a direction along it in doubles; the largest for the pin's
        direction as a scene gives it: through a float32 world, as float32, at 6 and at 4 decimals; the least of a
        direction 1 degree off the pin, through the same float32 world)."""
        along, scene, least = 0.0, 0.0, math.inf
        for world, sp, sc, rng in self.joints("floor"):
            pin_local, pin_world = sc["matrix"][:3, 2], (world @ sp["matrix"])[:3, 2]
            other = (1.0, 0.0, 0.0) if abs(pin_local[0]) < 0.5 else (0.0, 1.0, 0.0)  # an axis of the child across its pin
            single = world.astype(np.float32).astype(np.float64)                    # the parent's matrix_world as Blender holds it
            near = math.cos(math.radians(1.0)) * pin_world + math.sin(math.radians(1.0)) * (world @ sp["matrix"])[:3, 0]
            for frame, axis, d, kind in ((world, pin_local, self.direction(rng), "along"), (world, other, pin_world, "along"),
                                         (single, other, pin_world.astype(np.float32).astype(np.float64), "scene"),
                                         (single, other, np.round(pin_world, 6).astype(np.float32).astype(np.float64), "scene"),
                                         (single, other, np.round(pin_world, 4).astype(np.float32).astype(np.float64), "scene"),
                                         (single, other, near.astype(np.float32).astype(np.float64), "near")):
                A, B, _ = core.roll_terms(frame, sp, sc, axis, 0.0, d / np.linalg.norm(d))
                if kind == "near":
                    least = min(least, math.hypot(A, B))
                    core.aim_roll(frame, sp, sc, axis, d)
                    continue
                along, scene = (max(along, math.hypot(A, B)), scene) if kind == "along" else (along, max(scene, math.hypot(A, B)))
                with self.assertRaisesRegex(core.KitError, "lies along the pin, so no roll turns one toward the other", msg=f"{kind} {d}"):
                    core.aim_roll(frame, sp, sc, axis, d)
        return along, scene, least

    def test_aim_along_the_pin_is_refused(self):
        """aim-floor. An axis along the pin, or a direction along it as a scene can give it (a float32 world, the pin as
        float32, at 6 and at 4 decimals), is refused; a direction 1 degree off it is solved. AIM_FLOOR sits between the
        two readings by the margin rule. Mutants R5 (no floor) and E4 (the floor at float64 rounding, 1.5e-9)."""
        along, scene, least = self.floor_readings()
        self.assertLess(along, 1e-15)
        self.assertGreater(scene, 2e-5)  # the 4 decimal pin: far above float64 rounding, so the floor is set against it
        self.assertLess(scene * 1.2, core.AIM_FLOOR)
        self.assertGreater(least, core.AIM_FLOOR * 1.2)
        self.assertLess(least, 0.0175)   # sin(1 degree): the least case the floor is set against
        self.assertGreater(min(self.aim_readings()["least"], least), core.AIM_FLOOR * 1.2)
        ident = {"name": "s", "matrix": np.eye(4)}
        with self.assertRaisesRegex(core.KitError, r"socket 's' on parent socket 's': the axis \(0\.0, 0\.0, 1\.0\) of the part or the direction \(1\.0, 0\.0, 0\.0\) lies along the pin"):
            core.aim_roll(np.eye(4), ident, ident, (0.0, 0.0, 1.0), (1.0, 0.0, 0.0))

    def edge_readings(self):
        """Reach asked for the top and bottom of its circle: exactly, as typed back from a refusal (6 decimals through
        float32), 0.32 of REACH_EDGE past and 3.2 of it past (the two sit sqrt(10) either side of the rule)."""
        worst = {"exact": 0.0, "typed": 0.0, "typed past": 0.0, "inside": 0.0, "cases": 0}
        for world, sp, sc, rng in self.joints("edge"):
            for _ in range(3):
                point, d = [rng.uniform(-1, 1) for _ in range(3)], self.direction(rng)
                A, B, C = core.roll_terms(world, sp, sc, point, 1.0, d)
                swing, middle = math.hypot(A, B), math.degrees(math.atan2(B, A))
                for sign in (1.0, -1.0):
                    end = core._wrapped(middle if sign > 0 else middle + 180.0)  # the one roll at the top, or at the bottom
                    roll, residual = core.reach_roll(world, sp, sc, point, d, C + sign * swing, rng.uniform(-360, 360))
                    worst["exact"] = max(worst["exact"], residual, abs(core._wrapped(roll - end)) * 1e-9)
                    typed = float(np.float32(f"{C + sign * swing:.6f}"))
                    roll, residual = core.reach_roll(world, sp, sc, point, d, typed, 0.0)
                    worst["typed"] = max(worst["typed"], residual)
                    worst["typed past"] = max(worst["typed past"], sign * (typed - C) - swing)
                    roll, residual = core.reach_roll(world, sp, sc, point, d, C + sign * (swing + 0.32 * core.REACH_EDGE), 0.0)
                    worst["inside"] = max(worst["inside"], abs(residual - 0.32 * core.REACH_EDGE), abs(core._wrapped(roll - end)) * 1e-9)
                    with self.assertRaisesRegex(core.KitError, re.escape(f"it reaches {C - swing:.6f} m to {C + swing:.6f} m")):
                        core.reach_roll(world, sp, sc, point, d, C + sign * (swing + 3.2 * core.REACH_EDGE), 0.0)
                    worst["cases"] += 1
        return worst

    def test_reach_takes_the_edge_of_its_circle(self):
        """reach-edge. A height at the top or bottom of the circle is reached, exactly and as typed back from the range a
        refusal names; one within REACH_EDGE past it is taken as the edge and the residual says how far off the point
        stands; one farther is refused. Mutants E1 (no tolerance: the edge refused a quarter of the time), E2 (the
        ratio not clamped into acos) and S7 (Soul's >= at the edge)."""
        worst = self.edge_readings()
        self.assertEqual(worst["cases"], 120)
        self.assertLess(worst["exact"], 6.6e-8)                           # PoseTests.REACHED: the edge is on the plane as any other height is
        self.assertLess(worst["typed"], core.REACH_EDGE / 1.2)
        self.assertLess(worst["typed past"], core.REACH_EDGE / 1.2)       # a typed edge overshoots by at most a rounding: inside the rule
        self.assertGreater(worst["typed past"], 1e-7)                     # and it does overshoot: without the tolerance these are refused
        self.assertLess(worst["inside"], 1e-12)
        ident = {"name": "s", "matrix": np.eye(4)}
        reach = lambda height, current: tuple(round(v, 9) for v in core.reach_roll(np.eye(4), ident, ident, (0.0, 1.0, 0.0), (1.0, 0.0, 0.0), height, current))  # noqa: E731
        self.assertEqual((reach(1.0, 0.0), reach(-1.0, 0.0)), ((-90.0, 0.0), (90.0, 0.0)))  # the point stands at x = -sin(roll)
        self.assertEqual(reach(1.000003, 0.0), (-90.0, 3e-06))

    def test_reach_refuses_a_point_no_roll_moves(self):
        """reach-on-the-pin. A point on the pin's axis, or a direction along the pin, is refused whatever the height: no
        roll moves the point along the direction, and solving would divide by its swing. Mutant E3 (the guard dropped:
        Soul's S8, zero swing with the point on the pin)."""
        ident = {"name": "s", "matrix": np.eye(4)}
        for point, d, height in (((0.0, 0.0, 2.0), (1.0, 0.0, 0.0), 0.0), ((0.0, 0.0, 2.0), (1.0, 0.0, 0.0), 0.5), ((0.3, 0.4, 2.0), (0.0, 0.0, 1.0), -2.0),
                                 ((0.3, 0.4, 2.0), (0.0, 0.0, 1.0), 1.0), ((0.0, 3e-6, 2.0), (1.0, 0.0, 0.0), 0.0)):
            with self.assertRaisesRegex(core.KitError, r"socket 's' on parent socket 's': no roll moves the point along .*: it lies on the pin, or the direction runs along it; it stays at -?\d+\.\d{6} m"):
                core.reach_roll(np.eye(4), ident, ident, point, d, height, 0.0)
        self.assertEqual(round(core.reach_roll(np.eye(4), ident, ident, (0.0, 3.2e-5, 2.0), (1.0, 0.0, 0.0), 0.0, 10.0)[0], 9), 0.0)  # sqrt(10) past REACH_EDGE off the pin: solved
        for world, sp, sc, rng in self.joints("pin"):
            on_pin = sc["matrix"] @ np.array([0.0, 0.0, rng.uniform(-1, 1), 1.0])  # on the child socket's own normal
            _, _, C = core.roll_terms(world, sp, sc, on_pin[:3], 1.0, self.direction(rng))
            with self.assertRaisesRegex(core.KitError, "no roll moves the point"):
                core.reach_roll(world, sp, sc, on_pin[:3], self.direction(rng), C, 0.0)
            with self.assertRaisesRegex(core.KitError, "no roll moves the point"):
                core.reach_roll(world, sp, sc, [rng.uniform(-1, 1) for _ in range(3)], (world @ sp["matrix"])[:3, 2], 0.0, 0.0)


@unittest.skipIf(np is None, "numpy is not installed")
class JointRecordTests(unittest.TestCase):
    """What a connection's joint record rests on in core: the socket type's dof, mate and residual with a slide,
    within, and aim_roll and reach_roll inside limits. Bounds sit at the geometric mean of the shipped worst reading
    and the least claimed mutant's (lodur:ruling:deterministic-bound-margin); a reading that is exact is asserted
    equal."""
    PAIRS = MateTests.PAIRS
    SLIDES = (-0.04, 0.025, 0.3)
    SLID = 2.4e-8    # metres from the point `slide` along the parent socket's z. shipped 9.7e-16; least mutant 0.6 (J1); separation 6.2e14
    RAM = 1.9e-8     # a socket of barrel and rod against the actuator's. shipped 0, taken as one float step; least mutant 1.6 (J1); separation 7.2e15
    BEATEN = 1.2e-8  # how far a roll inside the limits may pass the dot aim reports. shipped 1.1e-16; least mutant 1.26 (J2), J3 reads 1.99; separation 1.1e16

    @classmethod
    def setUpClass(cls):
        cls.kit = core.load_kit("mechanical")

    def slide_readings(self):
        """Read from the two world frames, not through core.residual: how far the child socket's origin stands from
        the point `slide` along the parent socket's z, the normals, and the residual at the stated slide."""
        rng, parts, worst = random.Random("slide"), self.kit["parts"], {"slid": 0.0, "normal": 0.0, "residual": 0.0}
        for parent, parent_params, parent_socket, child, child_params, child_socket in self.PAIRS:
            sp, sc = core.joint(parts[parent], core.build(parts[parent], parent_params), parent_socket,
                                parts[child], core.build(parts[child], child_params), child_socket)
            world = np.eye(4)
            world[:3, :3] = core._rotation([rng.uniform(-180, 180) for _ in range(3)])
            world[:3, 3] = [rng.uniform(-5, 5) for _ in range(3)]
            for roll in (0.0, 30.0, -115.0):
                self.assertEqual(core.mate(sp, sc, roll, 0.0).tolist(), core.mate(sp, sc, roll).tolist())  # slide 0 is the mate there was
                for slide in self.SLIDES:
                    placed = world @ core.mate(sp, sc, roll, slide)
                    a, b = world @ sp["matrix"], placed @ sc["matrix"]
                    worst["slid"] = max(worst["slid"], float(np.linalg.norm(b[:3, 3] - a[:3, 3] - slide * a[:3, 2])))
                    worst["normal"] = max(worst["normal"], float(np.abs(a[:3, 2] + b[:3, 2]).max()))
                    worst["residual"] = max(worst["residual"], core.residual(world, sp, placed, sc, roll, slide))
                    self.assertAlmostEqual(core.residual(world, sp, placed, sc, roll, 0.0), abs(slide) * float(np.abs(a[:3, 2]).max()), places=12)  # read at another slide it stands that far off
        return worst

    def test_a_slide_stands_the_child_along_the_parent_socket_z(self):
        """slide-mates. Mutant J1 (the slide applied after FLIP, so along the child's side of the joint: the child
        stands -slide along the parent socket's z)."""
        worst = self.slide_readings()
        self.assertLess(worst["slid"], self.SLID)
        self.assertLess(worst["normal"], MateTests.NORMAL)
        self.assertLess(worst["residual"], MateTests.RESIDUAL)

    def ram_reading(self):
        parts, worst = self.kit["parts"], 0.0
        for body_r, body_len, extension in ((0.06, 0.4, 0.0), (0.05, 0.2, 0.15), (0.12, 1.0, 0.8), (0.09, 0.55, 0.31)):
            barrel = core.build(parts["ram_barrel"], {"body_r": body_r, "body_len": body_len})
            rod = core.build(parts["ram_rod"], {"body_r": body_r, "length": body_len + 1.1 * body_r})
            whole = {s["name"]: s["matrix"] for s in core.build(parts["actuator"], {"body_r": body_r, "body_len": body_len, "extension": extension}).sockets}
            sp, sc = core.joint(parts["ram_barrel"], barrel, "bore", parts["ram_rod"], rod, "piston")
            self.assertIsNone(core.mate_refusal(self.kit["socketTypes"], sp, sc))
            placed = core.mate(sp, sc, 0.0, extension)
            for socket in barrel.sockets:
                if socket["name"] != "bore":
                    worst = max(worst, float(np.abs(socket["matrix"] - whole[socket["name"]]).max()))
            for socket in rod.sockets[1:]:
                worst = max(worst, float(np.abs(placed @ socket["matrix"] - whole[socket["name"]]).max()))
        return worst

    def test_a_rod_in_its_barrel_is_the_actuator_at_that_extension(self):
        """slide-mates, on the kit: ram_rod's piston on ram_barrel's bore at slide e puts every socket where the
        actuator has it at extension e. Slide 0 is closed. Mutant J1."""
        self.assertEqual([(s["name"], s["type"]) for s in core.build(self.kit["parts"]["ram_barrel"]).sockets],
                         [("base", "pivot"), ("base_back", "pivot"), ("bore", "slide"), ("port_cap", "hose"), ("port_rod", "hose")])
        self.assertEqual([(s["name"], s["type"]) for s in core.build(self.kit["parts"]["ram_rod"]).sockets],
                         [("piston", "slide"), ("rod_end", "pivot"), ("rod_end_back", "pivot")])
        self.assertLess(self.ram_reading(), self.RAM)

    def test_a_socket_type_states_its_dof(self):
        """dof-by-type, the format. A type states revolute or prismatic or nothing (rigid); anything else is refused
        naming the type."""
        doc = document()
        doc["socketTypes"] = {"mount": {"match": "fits", "doc": ""}, "pin": {"match": "equal", "doc": "", "dof": "revolute"}, "bore": {"match": "equal", "dof": "prismatic", "doc": ""}}
        self.assertEqual({name: entry.get("dof") for name, entry in core.check_kit(doc)["socketTypes"].items()}, {"mount": None, "pin": "revolute", "bore": "prismatic"})
        self.assertNotIn("dof", core.check_kit(doc)["socketTypes"]["mount"])
        for odd in ("hinge", "", None, ["revolute"], "rigid"):
            doc["socketTypes"]["pin"]["dof"] = odd
            with self.assertRaisesRegex(core.KitError, r"kit 't' socket type 'pin': dof must be 'revolute' or 'prismatic'"):
                core.check_kit(doc)
        doc["socketTypes"]["pin"] = {"match": "equal", "doc": "", "axis": "z"}
        with self.assertRaisesRegex(core.KitError, r"socket type 'pin' has no key 'axis'"):
            core.check_kit(doc)
        types = {kit: core.load_kit(kit)["socketTypes"] for kit in ("mechanical", "frame", "cutters")}
        self.assertEqual({(kit, name): entry["dof"] for kit, found in types.items() for name, entry in found.items() if "dof" in entry},
                         {("mechanical", "pivot"): "revolute", ("mechanical", "slide"): "prismatic", ("frame", "pivot"): "revolute"})
        self.assertEqual(core.describe(self.kit, "ram_rod")["socketTypes"]["slide"]["dof"], "prismatic")

    def test_two_kits_mate_a_type_only_when_its_dof_agrees(self):
        """dof-by-type, across kits. Mutant J6 (mate_refusal ignores dof across kits): a pivot another kit declares
        without dof mates."""
        types, frame = self.kit["socketTypes"], core.load_kit("frame")["socketTypes"]
        socket = lambda name, kind, size: {"name": name, "type": kind, "size": size, "matrix": np.eye(4)}  # noqa: E731
        self.assertIsNone(core.mate_refusal(frame, socket("p", "pivot", 0.05), socket("c", "pivot", 0.05), types, ("frame", "mechanical")))
        self.assertIsNone(core.mate_refusal(types, socket("p", "pivot", 0.05), socket("c", "pivot", 0.05), frame, ("mechanical", "frame")))
        rigid = {**types, "pivot": {"match": "equal", "doc": ""}}
        self.assertRegex(core.mate_refusal(types, socket("p", "pivot", 0.05), socket("c", "pivot", 0.05), rigid, ("mechanical", "odd")),
                         r"kit 'mechanical' declares socket type 'pivot' with dof revolute and kit 'odd' with dof none \(rigid\); parts of two kits mate by socket types both declare alike")
        self.assertRegex(core.mate_refusal(rigid, socket("p", "pivot", 0.05), socket("c", "pivot", 0.05), types, ("odd", "mechanical")),
                         r"kit 'odd' declares socket type 'pivot' with dof none \(rigid\) and kit 'mechanical' with dof revolute")
        sliding = {**types, "pivot": {"match": "equal", "doc": "", "dof": "prismatic"}}
        self.assertIn("with dof revolute and kit 'odd' with dof prismatic", core.mate_refusal(types, socket("p", "pivot", 0.05), socket("c", "pivot", 0.05), sliding, ("mechanical", "odd")))
        self.assertIsNone(core.mate_refusal(rigid, socket("p", "pivot", 0.05), socket("c", "pivot", 0.05), None))  # one kit: its own type

    def test_within_is_the_value_s_representative_inside_the_limits(self):
        """limits-everywhere, the one rule. Mutant J2 (within without the 360 k shift): -170 has no representative in
        150..210."""
        self.assertEqual(core.within(190.0, 150.0, 210.0, True), 190.0)
        self.assertEqual(core.within(-170.0, 150.0, 210.0, True), 190.0)
        self.assertEqual(core.within(550.0, 150.0, 210.0, True), 190.0)
        self.assertIsNone(core.within(-170.0, 150.0, 210.0, False))
        self.assertIsNone(core.within(100.0, 150.0, 210.0, True))
        self.assertIsNone(core.within(-100.0, 150.0, 210.0, True))
        self.assertEqual(core.within(180.0, -180.0, 180.0, True), 180.0)    # a value inside is itself
        self.assertEqual(core.within(-180.0, -180.0, 180.0, True), -180.0)
        self.assertEqual(core.within(270.0, -180.0, 180.0, True), -90.0)
        self.assertEqual(core.within(-350.0, 0.0, 20.0, True), 10.0)
        self.assertEqual(core.within(0.12, 0.0, 0.3, False), 0.12)
        self.assertIsNone(core.within(0.31, 0.0, 0.3, False))
        self.assertIsNone(core.within(-0.001, 0.0, 0.3, False))
        self.assertEqual(core.within(float(np.float32(0.3)), 0.0, 0.3, False), 0.3)    # a float32 field's 0.3 is 1.2e-08 over: the end
        self.assertEqual(core.within(float(np.float32(-20.1)), -20.1, 90.0, True), -20.1)
        self.assertEqual(core.within(-1e-7, 0.0, 0.3, False), 0.0)
        self.assertIsNone(core.within(0.3 + 3e-6, 0.0, 0.3, False))                    # 3 slacks over

    def aim_readings(self):
        """Over PoseTests' joints, each under limits drawn about it: how far a roll on a quarter-degree grid inside
        the limits passes the dot aim_roll reports there, and how far the reported dot is from the one read back."""
        worst, pose = {"beaten": -math.inf, "read": 0.0, "ends": 0, "cases": 0}, PoseTests()
        pose.kit = self.kit
        for world, sp, sc, rng in pose.joints("aim-limits"):
            for name, axis in core.AXES.items():
                if abs(np.array(axis) @ sc["matrix"][:3, 2]) == 1.0:
                    continue
                d, lo = pose.direction(rng), rng.uniform(-360.0, 300.0)
                hi = lo + rng.uniform(5.0, min(360.0, 360.0 - lo))
                roll, dot = core.aim_roll(world, sp, sc, axis, d, (lo, hi))
                turned = lambda r: float(d @ (world @ core.mate(sp, sc, r))[:3, :3] @ np.array(axis))  # noqa: E731
                self.assertTrue(lo <= roll <= hi, (roll, lo, hi))
                worst["read"] = max(worst["read"], abs(dot - turned(roll)))
                worst["beaten"] = max(worst["beaten"], max(turned(float(r)) for r in np.arange(lo, hi, 0.25)) - dot)
                worst["ends"] += roll in (lo, hi)
                worst["cases"] += 1
        return worst

    def test_aim_inside_limits_takes_the_best_roll_they_hold(self):
        """limits-everywhere, aim. The free roll's representative when the limits hold one (150..210 and a free roll
        of -170: 190), else the end with the larger dot. Mutant J3 (the end nearer the free roll by angle, read along
        the line and not round the circle: 100..185 and a free roll of -170 takes 100)."""
        ident = {"name": "s", "matrix": np.eye(4)}
        toward = lambda roll: (-math.sin(math.radians(roll)), math.cos(math.radians(roll)), 0.0)  # noqa: E731  the child's y stands there at that roll
        aim = lambda free, limits: tuple(round(v, 9) for v in core.aim_roll(np.eye(4), ident, ident, (0.0, 1.0, 0.0), toward(free), limits))  # noqa: E731
        self.assertEqual(aim(-170.0, None), (-170.0, 1.0))
        self.assertEqual(aim(-170.0, (150.0, 210.0)), (190.0, 1.0))
        self.assertEqual(aim(-170.0, (100.0, 185.0)), (185.0, round(math.cos(math.radians(5.0)), 9)))
        self.assertEqual(aim(-170.0, (-90.0, 20.0)), (-90.0, round(math.cos(math.radians(80.0)), 9)))
        self.assertEqual(aim(90.0, (-20.0, 200.0)), (90.0, 1.0))
        self.assertEqual(aim(0.0, (170.0, 190.0)), (170.0, round(math.cos(math.radians(170.0)), 9)))  # a tie takes lo
        with self.assertRaisesRegex(core.KitError, "lies along the pin"):
            core.aim_roll(np.eye(4), ident, ident, (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, 90.0))
        worst = self.aim_readings()
        self.assertEqual(worst["cases"], 80)
        self.assertGreater(worst["ends"], 20)  # the limits bind in a share of the cases
        self.assertLess(worst["read"], PoseTests.AIMED)
        self.assertLess(worst["beaten"], self.BEATEN)

    def test_reach_inside_limits_takes_a_root_they_hold(self):
        """limits-everywhere, reach. Mutant J4 (the nearer root whatever the limits)."""
        ident = {"name": "s", "matrix": np.eye(4)}
        reach = lambda current, limits: tuple(round(v, 9) for v in core.reach_roll(np.eye(4), ident, ident, (0.0, 1.0, 0.0), (1.0, 0.0, 0.0), 0.5, current, limits))  # noqa: E731
        self.assertEqual(reach(0.0, None), (-30.0, 0.0))                 # the roots are -30 and -150
        self.assertEqual(reach(0.0, (-160.0, -100.0)), (-150.0, 0.0))    # the nearer root is outside
        self.assertEqual(reach(0.0, (200.0, 220.0)), (210.0, 0.0))       # as its representative
        self.assertEqual(reach(0.0, (-180.0, 180.0)), (-30.0, 0.0))      # both inside: the nearer
        self.assertEqual(reach(-170.0, (-180.0, 180.0)), (-150.0, 0.0))
        self.assertEqual(reach(300.0, (180.0, 360.0)), (330.0, 0.0))
        with self.assertRaisesRegex(core.KitError, r"socket 's' on parent socket 's': the rolls that bring the point to 0\.500000 m, -150 and -30, are outside the joint's limits 0 to 90$"):
            reach(0.0, (0.0, 90.0))
        with self.assertRaisesRegex(core.KitError, "it reaches -1.000000 m to 1.000000 m"):
            core.reach_roll(np.eye(4), ident, ident, (0.0, 1.0, 0.0), (1.0, 0.0, 0.0), 1.5, 0.0, (0.0, 90.0))

    def test_joint_rows_are_the_tree_s_dof_connections_in_the_root_s_frame(self):
        """core.joint_rows, what brokkr_kitbash.joints reports: a barrel on a strut's pin (revolute), its rod (prismatic)
        and, on a root turned and moved in the world, a rigid part between two joints. Mutants J7 (a row's parent the
        part's parent, not the nearest joint above: 'Plate'), J8 (min and max the limits themselves: -20 and 60 for
        -50 and 30) and J11 (axis and origin in the world's frame: the origin stands 5.4 m off)."""
        parts = self.kit["parts"]
        strut, barrel, rod = (core.build(parts[name], {}) for name in ("strut", "ram_barrel", "ram_rod"))
        socket = lambda built, name: next(s for s in built.sockets if s["name"] == name)  # noqa: E731
        root = np.eye(4)
        root[:3, :3] = core._rotation((20.0, -35.0, 50.0))
        root[:3, 3] = (1.0, -2.0, 5.0)
        barrel_world = root @ core.mate(socket(strut, "end_b"), socket(barrel, "base"), 30.0)
        record = {"limits": (-20.0, 60.0), "mechanism": "elbow", "compliance": None}
        free = {"limits": None, "mechanism": None, "compliance": None}
        rows, rigid = core.joint_rows(root, [
            ("Barrel", "Root", "ram_barrel", socket(strut, "end_b"), root, "revolute", 30.0, record, None),
            ("Plate", "Barrel", "bracket", socket(barrel, "port_cap"), barrel_world, None, 0.0, free, None),
            ("Rod", "Plate", "ram_rod", socket(barrel, "bore"), barrel_world, "prismatic", 0.125, free, {"by": "Barrel", "kind": "ratio", "k": 0.001, "offset": 0.095})])
        self.assertEqual(rigid, 1)
        self.assertEqual([(row["id"], row["parent"], row["kind"], row["socket"]) for row in rows],
                         [("Barrel", None, "revolute", "Root:end_b"), ("Rod", "Barrel", "prismatic", "Plate:bore")])
        self.assertEqual((rows[0]["value"], rows[0]["limits"], rows[0]["min"], rows[0]["max"], rows[0]["mechanism"], rows[0]["driven"]), (30.0, [-20.0, 60.0], -50.0, 30.0, "elbow", None))
        self.assertEqual((rows[1]["value"], rows[1]["limits"], rows[1]["min"], rows[1]["max"], rows[1]["driven"]["by"]), (0.125, None, None, None, "Barrel"))
        self.assertEqual([row["held"] for row in rows], [False, False])
        (held,), _ = core.joint_rows(root, [("Lug", "Root", "strut", socket(strut, "end_b"), root, "revolute", 90.0, {**free, "limits": (90.0, 90.0)}, None)])
        self.assertEqual((held["limits"], held["min"], held["max"], held["held"]), ([90.0, 90.0], 0.0, 0.0, True))  # limits of one value: no travel, and the row says so
        pin = socket(strut, "end_b")["matrix"]
        self.assertEqual((rows[0]["axis"], rows[0]["origin"]), ([round(float(v), 6) for v in pin[:3, 2]], [round(float(v), 6) for v in pin[:3, 3]]))  # in the root's frame: the socket as the part has it
        bore = core.mate(socket(strut, "end_b"), socket(barrel, "base"), 30.0) @ socket(barrel, "bore")["matrix"]
        self.assertEqual((rows[1]["axis"], rows[1]["origin"]), ([round(float(v), 6) for v in bore[:3, 2]], [round(float(v), 6) for v in bore[:3, 3]]))
        self.assertGreater(float(np.linalg.norm((root @ pin)[:3, 3] - pin[:3, 3])), 5.0)  # the world's frame is not the root's here

    def test_limit_slack_sits_between_a_typed_end_and_the_least_refused(self):
        """joint-records-lows. core.LIMIT_SLACK at the midpoint of its readings (2.4e-07), read 1.2 either side: a
        slack of 1.9e-08 loses float32(-20.1) and the value 2e-07 off; one of 2e-06 or 2.9e-06 (or the 1e-06 there
        was) takes the value 2.9e-07 off."""
        typed = float(np.float32(-20.1))
        self.assertAlmostEqual(abs(typed + 20.1) / 20.1, 1.9e-8, delta=1e-9)
        for revolute in (False, True):
            self.assertEqual(core.within(typed, -20.1, 5.0, revolute), -20.1)
            self.assertEqual(core.within(-20.1 * (1 + 2.0e-7), -20.1, 5.0, revolute), -20.1)
            self.assertIsNone(core.within(5.0 + 20.1 * 2.9e-7, -20.1, 5.0, revolute))
        self.assertIsNone(core.within(-20.1 * (1 + 2.9e-7), -20.1, 5.0, False))


@unittest.skipIf(np is None, "numpy is not installed")
class FollowTests(unittest.TestCase):
    """core.close_loop: a driven pair of joints solved from the kit's socket frames and one closure. The four-bar is
    three mechanical struts, crank (the driver, on a ground pin), rocker and coupler, the coupler's end_b closing on the
    crank's end_b, against ram.pose's analytic four-bar; the ram is a ram_barrel on a ground pin and a ram_rod in its
    bore, rod_end closing on the crank's end_b_back. Bounds by lodur:ruling:deterministic-bound-margin; T1 is
    core.FOLLOW_TOLERANCE at core.HELD."""
    D0, REST, RAM_REST = 30.0, (-40.0, 70.0), (200.0, 0.1)
    PHI = 2.8e-7     # degrees between the rocker's roll change and ram.pose's phi. shipped 1.9e-10; least mutant 4.0e-4 (T1); separation 1.4e3 each side
    SLID = 5.6e-10   # metres between the rod's slide and |pin - base| less the closed length. shipped 5.4e-13; least mutant 5.9e-7 (T1); separation 1.0e3 each side
    BRANCH = 1e-6    # degrees between one solve across a jump and the stepped answer. shipped 4e-12 (both converge to FOLLOW_TOLERANCE); a rule: the other branch stands tens of degrees off
    CLOSED = 1.0e-10  # metres an accepted solve's closing origin stands from the pin, read from the frames. shipped worst 4.1e-11; a FOLLOW_TOLERANCE of 3e-10 reads 2.5e-10; separation 2.5 each side

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("brokkr_kitbash_ram_reference", SURFACE / "brokkr_kitbash" / "ram.py")
        cls.ram = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = cls.ram
        spec.loader.exec_module(cls.ram)
        kit = core.load_kit("mechanical")
        sockets = lambda name, **params: {s["name"]: s for s in core.build(core.part(kit, name), params).sockets}  # noqa: E731
        cls.crank, cls.rocker, cls.coupler = sockets("strut", length=0.5), sockets("strut", length=0.9), sockets("strut", length=0.7)
        cls.barrel, cls.rod = sockets("ram_barrel"), sockets("ram_rod")
        cls.ground = cls.pin((0.0, 0.0, 0.0))
        cls.rocker_pin = cls.pin(cls.crank_pin(cls.D0)[:3, 3] - cls.coupler_end(cls.ground, cls.REST)[:3, 3])  # where the loop closes at rest
        cls.four_bar = [(cls.rocker_pin, cls.rocker["end_a"], "revolute"), (cls.rocker["end_b"], cls.coupler["end_a"], "revolute")]
        cls.barrel_pin = cls.pin(cls.crank_pin(cls.D0, "end_b_back")[:3, 3] - cls.rod_end(cls.ground, cls.RAM_REST)[:3, 3])
        cls.ram_loop = [(cls.barrel_pin, cls.barrel["base"], "revolute"), (cls.barrel["bore"], cls.rod["piston"], "prismatic")]

    @staticmethod
    def pin(origin, z=(0.0, 1.0, 0.0), y=(0.0, 0.0, 1.0)):
        z, y, frame = np.array(z, dtype=np.float64), np.array(y, dtype=np.float64), np.eye(4)
        frame[:3, 0], frame[:3, 1], frame[:3, 2], frame[:3, 3] = np.cross(y, z), y, z, origin
        return {"name": "ground", "type": "pivot", "matrix": frame}

    @classmethod
    def crank_pin(cls, driver, socket="end_b"):
        return core.mate(cls.ground, cls.crank["end_a"], driver) @ cls.crank[socket]["matrix"]

    @classmethod
    def coupler_end(cls, pin, values):
        return core.mate(pin, cls.rocker["end_a"], values[0]) @ core.mate(cls.rocker["end_b"], cls.coupler["end_a"], values[1]) @ cls.coupler["end_b"]["matrix"]

    @classmethod
    def rod_end(cls, pin, values):
        return core.mate(pin, cls.barrel["base"], values[0]) @ core.mate(cls.barrel["bore"], cls.rod["piston"], 0.0, values[1]) @ cls.rod["rod_end"]["matrix"]

    def solve(self, driver, seed):
        return core.close_loop(np.eye(4), self.four_bar, self.coupler["end_b"], self.crank_pin(driver), seed)

    def conditioning(self, values):
        """The reading core.FOLLOW_SINGULAR bounds, by this file's own route: the two unit Jacobian columns' smaller singular value."""
        first = core.mate(self.rocker_pin, self.rocker["end_a"], values[0])
        q, columns = self.coupler_end(self.rocker_pin, values)[:3, 3], []
        for at in (self.rocker_pin["matrix"], first @ self.rocker["end_b"]["matrix"]):
            column = np.cross(at[:3, 2], q - at[:3, 3])
            columns.append(column / np.linalg.norm(column))
        return float(np.linalg.svd(np.stack(columns, axis=1), compute_uv=False)[-1])

    def stepped(self, deltas):
        seed, worst = self.REST, {"phi": 0.0, "iterations": 0, "conditioning": math.inf, "closed": 0.0}
        rest = (core.mate(self.rocker_pin, self.rocker["end_a"], self.REST[0]) @ self.rocker["end_b"]["matrix"])[:3, 3]
        four_bar = self.ram.Mechanism("four_bar", pivot=self.ground["matrix"][:3, 3], axis=self.ground["matrix"][:3, 2], lo=-90, hi=130, a=np.array([0.3, 0.0, -0.4]),
                                      rocker=self.rocker_pin["matrix"][:3, 3], p=rest, c=self.crank_pin(self.D0)[:3, 3], d=rest)
        for delta in deltas:
            seed, iterations = self.solve(self.D0 + delta, seed)
            worst["phi"] = max(worst["phi"], abs(seed[0] - self.REST[0] - math.degrees(self.ram.pose(four_bar, delta).phi[0])))
            worst["iterations"], worst["conditioning"] = max(worst["iterations"], iterations), min(worst["conditioning"], self.conditioning(seed))
            worst["closed"] = max(worst["closed"], float(np.linalg.norm(self.crank_pin(self.D0 + delta)[:3, 3] - self.coupler_end(self.rocker_pin, seed)[:3, 3])))
        return seed, worst

    def test_a_four_bar_loop_matches_ram_pose(self):
        """loop-matches-ram-pose. 56 driver steps of 5 degrees, +120 and back to -30. Mutant F1 (a revolute Jacobian
        column's sign flipped: no solve converges). The readings here are the shipped side of core's three bounds:
        conditioning least 0.184 (at -30), iterations at most 4 (the step to -30), and the closing origin 4.1e-11 m
        from the pin at worst: a FOLLOW_TOLERANCE of 3e-10 stops one step short on 2.5e-10. FOLLOW_ITERATIONS is its
        rule, four times the worst."""
        _, worst = self.stepped([*np.arange(0.0, 121.0, 5.0), *np.arange(120.0, -31.0, -5.0)])
        self.assertLess(worst["phi"], self.PHI)
        self.assertEqual(worst["iterations"], 4)
        self.assertEqual(core.FOLLOW_ITERATIONS, 4 * worst["iterations"])
        self.assertLess(worst["closed"], self.CLOSED)
        self.assertLess(worst["closed"], core.FOLLOW_TOLERANCE)
        self.assertAlmostEqual(worst["conditioning"], 0.184, delta=0.001)
        self.assertGreater(worst["conditioning"], 1.2 * core.FOLLOW_SINGULAR)

    def test_a_ram_loop_slides_to_the_pin(self):
        """loop-matches-ram-pose, a revolute and a prismatic unknown: the slide is the distance from the barrel's base
        pin to the pin the rod closes on, less that distance closed."""
        seed, base, worst = self.RAM_REST, self.barrel_pin["matrix"][:3, 3], 0.0
        closed = float(np.linalg.norm(self.rod_end(self.barrel_pin, (self.RAM_REST[0], 0.0))[:3, 3] - base))
        for delta in np.arange(0.0, 121.0, 5.0):
            target = self.crank_pin(self.D0 + delta, "end_b_back")
            seed, iterations = core.close_loop(np.eye(4), self.ram_loop, self.rod["rod_end"], target, seed)
            worst = max(worst, abs(seed[1] - (float(np.linalg.norm(target[:3, 3] - base)) - closed)))
            self.assertLessEqual(iterations, 3)
        self.assertLess(worst, self.SLID)
        self.assertGreater(seed[1] - self.RAM_REST[1], 0.2)  # the rod moved

    def test_a_ram_s_dead_centre_is_its_rod_end_on_the_barrel_pin(self):
        """A ram's conditioning is its lever over its lever closed, and its dead centre the rod's end on the barrel's
        pin: drawn in along its own line the ram is accepted at 0.184 of the closed lever and refused at 0.047, the two
        readings core.FOLLOW_SINGULAR sits between; and one solve to a pin on the far side of the barrel's, which
        Newton answers in one step with the rod's end through the pin, is refused as past the dead centre and not
        answered. Mutants C1 (the ram's revolute column scaled to unit length as a four-bar's: it reads 1 at 0.047)
        and C2 (the side not read: the far pin is answered at a slide of -1.2 closed levers)."""
        base, rest = self.barrel_pin["matrix"][:3, 3], self.crank_pin(self.D0, "end_b_back")
        closed = float(np.linalg.norm(self.rod_end(self.barrel_pin, (self.RAM_REST[0], 0.0))[:3, 3] - base))
        along = (rest[:3, 3] - base) / np.linalg.norm(rest[:3, 3] - base)

        def pin(lever):
            target = rest.copy()
            target[:3, 3] = base + along * lever * closed
            return target

        seed = self.RAM_REST
        for lever in (1.0, 0.8, 0.6, 0.4, 0.3, 0.184):
            seed, _ = core.close_loop(np.eye(4), self.ram_loop, self.rod["rod_end"], pin(lever), seed)
            self.assertAlmostEqual(seed[1], (lever - 1.0) * closed, delta=self.SLID)
            self.assertAlmostEqual(seed[0], self.RAM_REST[0], delta=self.BRANCH)
        self.assertGreater(0.184, 1.2 * core.FOLLOW_SINGULAR)
        self.assertLess(0.047, core.FOLLOW_SINGULAR / 1.2)
        with self.assertRaisesRegex(core.KitError, r"^the loop is at a dead centre \(its two joints move closing socket 'rod_end' along one line: conditioning 0\.047, under 0\.093\)$"):
            core.close_loop(np.eye(4), self.ram_loop, self.rod["rod_end"], pin(0.047), seed)
        with self.assertRaisesRegex(core.KitError, r"^the loop is past a dead centre \(the step takes the two joints that move closing socket 'rod_end' to their other assembly: "
                                                   r"conditioning 0\.184 on that side\)$"):
            core.close_loop(np.eye(4), self.ram_loop, self.rod["rod_end"], pin(-0.184), seed)

    def test_a_dead_centre_is_refused(self):
        """loop-refusals. Stepping the crank back, rocker and coupler straighten: the step to -35 stands 6.7 degrees
        from straight, conditioning 0.047, the refused side of core.FOLLOW_SINGULAR; past it no pose closes the loop,
        and at -60 Newton's first step bends the pair the other way, which is refused as past the dead centre."""
        seed, _ = self.stepped(np.arange(0.0, -31.0, -5.0))
        self.assertLess(0.047, core.FOLLOW_SINGULAR / 1.2)
        for delta in (-35.0, -40.0):
            with self.assertRaisesRegex(core.KitError, r"^the loop is at a dead centre \(its two joints move closing socket 'end_b' along one line"):
                self.solve(self.D0 + delta, seed)
        with self.assertRaisesRegex(core.KitError, r"^the loop is past a dead centre \(the step takes the two joints that move closing socket 'end_b' to their other assembly"):
            self.solve(self.D0 - 60.0, seed)
        near, _ = self.stepped(np.arange(0.0, -34.0, -1.0))  # by single degrees it is accepted to -33, and -34 reads 0.092
        self.assertAlmostEqual(self.conditioning(near), 0.1212, delta=0.001)
        with self.assertRaisesRegex(core.KitError, r"conditioning 0\.0919, under 0\.093\)$"):
            self.solve(self.D0 - 34.0, near)

    def test_a_loop_that_is_not_planar_is_refused(self):
        """loop-refusals. Mutant F8 (the parallel check dropped). A pin a degree off the closure's, a slide a degree out
        of the plane, a closing socket facing the wrong way, and a loop that closes in the plane and misses along the pin."""
        tilted = self.pin(self.rocker_pin["matrix"][:3, 3], z=(math.sin(math.radians(1.0)), math.cos(math.radians(1.0)), 0.0))
        with self.assertRaisesRegex(core.KitError, r"^the loop is not planar: the revolute joint on socket 'ground' turns about a pin that is not parallel to the pin it closes on \(off by 0\.0174"):
            core.close_loop(np.eye(4), [(tilted, self.rocker["end_a"], "revolute"), self.four_bar[1]], self.coupler["end_b"], self.crank_pin(self.D0), self.REST)
        lean = np.eye(4)
        lean[:3, :3] = core._rotation((1.0, 0.0, 0.0))
        bore = {**self.barrel["bore"], "matrix": self.barrel["bore"]["matrix"] @ lean}
        with self.assertRaisesRegex(core.KitError, r"the prismatic joint on socket 'bore' slides along a line that is not across the pin it closes on"):
            core.close_loop(np.eye(4), [self.ram_loop[0], (bore, self.rod["piston"], "prismatic")], self.rod["rod_end"], self.crank_pin(self.D0, "end_b_back"), self.RAM_REST)
        with self.assertRaisesRegex(core.KitError, r"closing socket 'end_b_back' does not face the pin it closes on"):
            core.close_loop(np.eye(4), self.four_bar, self.coupler["end_b_back"], self.crank_pin(self.D0), self.REST)
        missed = self.crank_pin(self.D0)
        missed[:3, 3] += 0.001 * missed[:3, 2]
        with self.assertRaisesRegex(core.KitError, r"^the loop closes in its plane and closing socket 'end_b' misses along the pin by 0\.001 m$"):
            core.close_loop(np.eye(4), self.four_bar, self.coupler["end_b"], missed, self.REST)
        self.assertEqual(self.solve(self.D0, self.REST), (self.REST, 0))  # at rest it holds: no step is taken

    def test_a_loop_that_does_not_converge_is_refused(self):
        """loop-refusals. A pin 3.9 m out of the reach of a 0.9 and a 0.7 strut, where Newton from rest neither
        straightens the pair nor bends it the other way in FOLLOW_ITERATIONS steps: refused by its own name, with
        how far off it stands."""
        target = self.crank_pin(self.D0)
        target[:3, 3] += (-1.2, 0.0, 3.8)
        with self.assertRaisesRegex(core.KitError, r"^the loop did not close in 16 steps \(closing socket 'end_b' stands 3\.94584 m off in the plane\)$"):
            core.close_loop(np.eye(4), self.four_bar, self.coupler["end_b"], target, self.REST)

    def test_stepping_keeps_the_assembly_branch(self):
        """branch-kept. One solve across a 40 degree jump lands on the stepped answer; one solve from near the toggle
        (-32) across 49 degrees does not: Newton's first step throws the pair through the dead centre, where it is
        refused instead of landing on the other branch, and the same jump stepped by 5 arrives. Mutant F2 is the
        add-on's (pose solving once from the stated value): tests/live/kitbash_follows.py kills it."""
        stepped, _ = self.stepped(np.arange(0.0, 41.0, 5.0))
        jumped, iterations = self.solve(self.D0 + 40.0, self.REST)
        self.assertLess(max(abs(a - b) for a, b in zip(stepped, jumped)), self.BRANCH)
        self.assertEqual(iterations, 4)
        toggle, _ = self.stepped(np.arange(0.0, -33.0, -1.0))
        with self.assertRaisesRegex(core.KitError, "dead centre"):
            self.solve(self.D0 + 17.0, toggle)
        seed = toggle
        for delta in (-27.0, -22.0, -17.0, -12.0, -7.0, -2.0, 3.0, 8.0, 13.0, 17.0):
            seed, _ = self.solve(self.D0 + delta, seed)
        direct, _ = self.stepped([17.0])
        self.assertLess(max(abs(a - b) for a, b in zip(seed, direct)), self.BRANCH)


@unittest.skipIf(np is None, "numpy is not installed")
class StructureTests(unittest.TestCase):
    """core's sweep, band, crossings, resample and spans: what brokkr_kitbash.ribs builds a frame from. Every reading is
    exact arithmetic, so each assertion is the built value and names the mutant it kills."""
    SQUARE = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0)]
    BENT = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 0.7, 0.0), (0.2, 1.4, 0.0)]

    @staticmethod
    def area(outline) -> float:
        x, y = np.asarray(outline, dtype=np.float64).T
        return float(0.5 * np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))

    def test_the_profiles_are_counter_clockwise_sections(self):
        w, h, t = 0.06, 0.1, 0.012
        areas = {"I": 2 * w * t + (h - 2 * t) * t, "C": 2 * w * t + (h - 2 * t) * t, "T": w * t + (h - t) * t, "L": w * t + (h - t) * t, "box": w * h,
                 "wedge": w * (h + t) / 2, "gusset": 0.003888}  # the gusset's five corners by the shoelace: t*h + (w - t)*(h + t)/2
        self.assertEqual(sorted(core.PROFILES), sorted(areas))
        for kind, area in areas.items():
            outline = core.profile(kind, w, h, t)
            self.assertAlmostEqual(self.area(outline), area, places=15, msg=kind)
            self.assertAlmostEqual(float(outline[:, 0].max() - outline[:, 0].min()), w, places=15)
            self.assertAlmostEqual(float(outline[:, 1].max() - outline[:, 1].min()), h, places=15)
        self.assertAlmostEqual(self.area(core.circle(0.5, 16)), 0.5 * 16 * 0.25 * math.sin(2 * math.pi / 16), places=15)
        self.assertEqual(core.circle(0.5, 16)[0].tolist(), [0.5, 0.0])
        # profiles-seven. Mutants E3 (a wedge admits t = h: a box) and E4 (a gusset ignores t: three corners, sharp tips)
        self.assertEqual(core.profile("wedge", w, h, t).tolist(), [[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, -h / 2 + t], [-w / 2, h / 2]])
        self.assertEqual(core.profile("gusset", w, h, t).tolist(), [[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, -h / 2 + t], [-w / 2 + t, h / 2], [-w / 2, h / 2]])
        self.assertEqual((len(core.profile("wedge", w, h, 0.99 * h)), len(core.profile("gusset", w, h, 0.49 * w))), (4, 5))
        for bad in (("Z", w, h, t), ("I", w, h, h / 2), ("T", w, h, w), ("L", 0.0, h, t), ("C", w, h, float("nan")), ("box", w, h, 0.0),
                    ("wedge", w, h, h), ("gusset", w, h, min(w, h) / 2), ("gusset", h, w, min(w, h) / 2), ("wedge", w, h, 0.0)):
            with self.assertRaisesRegex(core.KitError, "profile"):
                core.profile(*bad)
        for bad in ((0.0, 16), (0.5, 2), (0.5, 129)):
            with self.assertRaisesRegex(core.KitError, "circle of radius"):
                core.circle(*bad)

    def test_a_sweep_is_closed_wound_outward_and_mitred(self):
        """sweep-closed-mitred. A mitred section whose centroid lies on the path in the plane of each turn sweeps its
        area times the path's length exactly. Mutants K1 (no mitre: the square loop of a 0.1 by 0.2 box loses
        0.0117 of 0.08, and its corner stands 0.0354 from each wall, not 0.05) and K3 (caps wound inward: an open
        sweep is no longer oriented)."""
        box, tee = core.profile("box", 0.1, 0.2, 0.01), core.profile("T", 0.1, 0.12, 0.02)
        for outline in (box, tee):
            loop = core.sweep(self.SQUARE, outline, (0.0, 0.0, 1.0), closed=True)
            self.assertTrue(closed_and_oriented(loop))
            self.assertAlmostEqual(signed_volume(loop), self.area(outline) * 4.0, places=12)
            self.assertEqual((len(loop.V), len(loop.counts), int(loop.counts.sum()), bool(loop.smooth.any()), len(loop.sharp)), (4 * len(outline), 4 * len(outline), 16 * len(outline), False, 0))
            bent = core.sweep(self.BENT, outline, (0.0, 0.0, 1.0))
            self.assertTrue(closed_and_oriented(bent))
            self.assertAlmostEqual(signed_volume(bent), self.area(outline) * (1.0 + 0.7 + math.hypot(0.8, 0.7)), places=12)
            self.assertEqual(sorted(bent.counts.tolist())[-2:], [len(outline)] * 2)  # two n-gon caps
        loop = core.sweep(self.SQUARE, box, (0.0, 0.0, 1.0), closed=True)
        ring = loop.V[4:8]  # at the corner (1, 0, 0), between the walls y = 0 and x = 1
        self.assertAlmostEqual(float(np.abs(ring[:, 1]).max()), 0.05, places=12)
        self.assertAlmostEqual(float(np.abs(ring[:, 0] - 1.0).max()), 0.05, places=12)
        self.assertAlmostEqual(float(np.abs(ring[:, 0] - 1.0).min()), 0.05, places=12)
        self.assertEqual(sorted(round(float(z), 12) for z in ring[:, 2]), [-0.1, -0.1, 0.1, 0.1])
        again = core.sweep(self.SQUARE, box, (0.0, 0.0, 1.0), closed=True)
        self.assertTrue(all(np.array_equal(a, b) for a, b in zip(loop, again)))

    def test_a_sweep_stands_as_a_surface_frame_does(self):
        """x = y cross t, as core.surface_frame's x = y cross z: a rod along +z with up +y carries its outline as that frame does."""
        rod = core.sweep([(0.0, 0.0, 0.0), (0.0, 0.0, 2.0)], [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0)], (0.0, 1.0, 0.0))
        frame = core.surface_frame((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0))
        self.assertEqual(rod.V[:3].tolist(), [[0.0, 0.0, 0.0], frame[:3, 0].tolist(), frame[:3, 1].tolist()])
        self.assertEqual(rod.V[3:, 2].tolist(), [2.0, 2.0, 2.0])
        self.assertAlmostEqual(signed_volume(rod), 1.0, places=12)
        per_point = core.sweep([(0.0, 0.0, 0.0), (0.0, 0.0, 2.0)], [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0)], [(0.0, 1.0, 0.0), (1.0, 0.0, 0.0)])
        self.assertEqual(np.round(per_point.V[3:], 12).tolist(), [[0.0, 0.0, 2.0], [0.0, -1.0, 2.0], [1.0, 0.0, 2.0]])  # the far ring turned with its own up

    def test_sweep_refuses_what_makes_no_section(self):
        """sweep-refusals, each naming the path point. Mutant K2 (no fold refusal: the tight arc is swept into a
        shell that crosses itself)."""
        box = core.profile("box", 0.1, 0.1, 0.01)
        with self.assertRaisesRegex(core.KitError, "needs 2 points of three finite numbers; it has 1"):
            core.sweep([(0.0, 0.0, 0.0)], box, (0.0, 0.0, 1.0))
        with self.assertRaisesRegex(core.KitError, "needs 3 points when closed"):
            core.sweep(self.SQUARE[:2], box, (0.0, 0.0, 1.0), closed=True)
        with self.assertRaisesRegex(core.KitError, "path point 1: the segment from it is shorter than 1e-9"):
            core.sweep([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 0.0, 0.0), (2.0, 0.0, 0.0)], box, (0.0, 0.0, 1.0))
        sharp = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0 - math.cos(math.radians(10)), math.sin(math.radians(10)), 0.0)]
        with self.assertRaisesRegex(core.KitError, r"path point 1: the path turns 170\.0 degrees there, over 150"):
            core.sweep(sharp, box, (0.0, 0.0, 1.0))
        with self.assertRaisesRegex(core.KitError, r"path point 0: up \[1\.0, 0\.0, 0\.0\] runs along the path there"):
            core.sweep(self.BENT, box, (1.0, 0.0, 0.0))
        with self.assertRaisesRegex(core.KitError, r"path point 2: up \[0\.0, 0\.0, 0\.0\] runs along the path there"):
            core.sweep(self.BENT, box, [(0.0, 0.0, 1.0), (0.0, 0.0, 1.0), (0.0, 0.0, 0.0), (0.0, 0.0, 1.0)])
        with self.assertRaisesRegex(core.KitError, "one up or one for each of its 4 points"):
            core.sweep(self.BENT, box, [(0.0, 0.0, 1.0)] * 3)
        arc = [(0.05 * math.cos(a), 0.05 * math.sin(a), 0.0) for a in np.linspace(0.0, math.pi, 13)]  # radius 0.05, turning left about +z
        inside = [(0.1, -0.05), (0.3, -0.05), (0.3, 0.05), (0.1, 0.05)]                                # x = y cross t points into this turn: 0.1 to 0.3 inside a radius of 0.05
        with self.assertRaisesRegex(core.KitError, r"path point \d+: the section folds there"):
            core.sweep(arc, inside, (0.0, 0.0, 1.0))
        outside = [(-x, y) for x, y in inside][::-1]
        self.assertTrue(closed_and_oriented(core.sweep(arc, outside, (0.0, 0.0, 1.0))))
        self.assertTrue(closed_and_oriented(core.sweep(arc, [(x * 0.1, y) for x, y in inside], (0.0, 0.0, 1.0))))  # 0.01 to 0.03 inside a radius of 0.05

    def test_crossings_do_not_depend_on_where_a_chain_starts(self):
        """crossings-start-free. The same closed chain rotated to every start and reversed crosses a half-plane at
        the same point; the opposite half-plane finds the opposite point; a chain off the plane finds none. Mutant K9
        (a station at a fraction of the section's length: it moves with the start)."""
        angle = 2.0 * math.pi * (np.arange(40) + 0.3) / 40
        chain = np.stack([0.8 * np.cos(angle), 0.5 * np.sin(angle), np.full(40, 0.7)], axis=1)
        origin, axis = (0.1, 0.05, 0.0), (0.0, 0.0, 1.0)
        (segment, point), = core.crossings(chain, True, origin, axis, (1.0, 0.3, 0.0))
        self.assertTrue(point[0] > 0.1 and abs((point[1] - 0.05) - 0.3 * (point[0] - 0.1)) < 1e-12 and point[2] == 0.7)
        self.assertTrue(np.allclose(point, chain[segment] + (chain[(segment + 1) % 40] - chain[segment]) * 0.5, atol=0.1))
        for start in range(40):
            for turned in (np.roll(chain, -start, axis=0), np.roll(chain, -start, axis=0)[::-1]):
                (_, again), = core.crossings(turned, True, origin, axis, (1.0, 0.3, 0.0))
                self.assertLess(float(np.abs(again - point).max()), 1e-12)
        (_, other), = core.crossings(chain, True, origin, axis, (-1.0, -0.3, 0.0))
        self.assertLess(other[0], 0.1)
        self.assertEqual(core.crossings(chain + [5.0, 0.0, 0.0], True, origin, axis, (0.0, 1.0, 0.0)), [])
        self.assertEqual(len(core.crossings(chain[:20], False, origin, axis, (-1.0, -0.3, 0.0))), 0)  # the open half that holds the other point only
        self.assertEqual(len(core.crossings(chain[:20], False, origin, axis, (1.0, 0.3, 0.0))), 1)
        on_vertex = [(-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0)]  # its middle vertex lies on the plane x = 0: one crossing, not two
        self.assertEqual([(i, p.tolist()) for i, p in core.crossings(on_vertex, False, (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0))], [(1, [0.0, 1.0, 0.0])])
        two = core.crossings([(-1.0, 1.0, 2.0), (1.0, 1.0, 2.0), (1.0, 1.0, 1.0), (-1.0, 1.0, 1.0)], False, (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0))
        self.assertEqual([(i, p.tolist()) for i, p in two], [(2, [0.0, 1.0, 1.0]), (0, [0.0, 1.0, 2.0])])  # ordered along the axis
        with self.assertRaisesRegex(core.KitError, "has no direction"):
            core.crossings(chain, True, origin, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0))
        with self.assertRaisesRegex(core.KitError, "runs along the axis"):
            core.crossings(chain, True, origin, axis, (0.0, 0.0, 2.0))

    def test_inset_steps_each_vertex_behind_every_face_it_is_a_corner_of(self):
        """A flat vertex steps along its normal, a crease's to where its two faces' offsets meet, a corner's to where three do; four faces that share no
        point are each held at least 1 off (mutant I1, a step along the mean normal, leaves a crease's faces cos 45 off)."""
        cube = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 1.0), (1.0, 1.0, 1.0), (0.0, 1.0, 1.0)]
        faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]  # wound outward
        self.assertTrue(np.allclose(core.inset(cube, faces), [[1.0 - 2.0 * v for v in corner] for corner in cube], atol=1e-12))  # every corner toward the middle, 1 behind each of its three faces
        self.assertTrue(np.allclose(core.inset(cube, faces[:1]), [[0.0, 0.0, 1.0]] * 4 + [[0.0, 0.0, 0.0]] * 4, atol=1e-12))  # one face: along its normal's back; a vertex of no face, nowhere
        self.assertTrue(np.allclose(core.inset(cube, faces[2:4])[[1, 5]], [[-1.0, 1.0, 0.0]] * 2, atol=1e-12))  # a right-angle crease: its mitre, root 2 long
        lean = math.tan(math.radians(20.0))
        hip = [(sx * (1.0 + z), sy * (1.0 + z * lean), z) for z in (0.0, 1.0) for sx, sy in ((1, -1), (1, 1), (-1, 1), (-1, -1))]  # walls that lean 45 and 20 degrees
        walls = [(k, (k + 1) % 4, 4 + (k + 1) % 4, 4 + k) for k in range(4)]
        step, normals = core.inset(hip, walls), [np.array(n) / np.linalg.norm(n) for n in ((1.0, 0.0, -1.0), (0.0, 1.0, -lean), (-1.0, 0.0, -1.0), (0.0, -1.0, -lean))]
        for face, normal in zip(walls, normals):
            self.assertTrue(np.allclose(step[list(face)] @ normal, -1.0, atol=1e-12))  # unequal leans: still exactly 1 behind both walls
        spire = [(1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 0.3), (0.4, 0.0, 0.0)]
        sides = [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 5, 4), (5, 0, 4)]  # five faces round an apex that share no point once moved
        behind = [-(core.inset(spire, sides)[4] @ (np.cross(np.subtract(spire[b], spire[a]), np.subtract(spire[c], spire[a])) / np.linalg.norm(np.cross(np.subtract(spire[b], spire[a]), np.subtract(spire[c], spire[a])))))
                  for a, b, c in sides]
        self.assertTrue(1.0 - 1e-9 < min(behind) < 1.0 + 1e-9 and max(behind) < 2.0, behind)  # the nearest face 1 off, the others further, never nearer

    def test_resample_keeps_every_corner_and_fills_between(self):
        """A corner stays a point of the chain, and no two points stand over the step apart."""
        line = core.resample([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 0.5, 0.0)], False, 0.3)
        self.assertEqual((len(line), line[0].tolist(), line[4].tolist(), line[-1].tolist()), (7, [0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.5, 0.0]))
        self.assertTrue(np.allclose(np.linalg.norm(np.diff(line, axis=0), axis=1), [0.25] * 6, atol=1e-12))
        loop = core.resample(self.SQUARE, True, 0.25)
        self.assertEqual((len(loop), loop[0].tolist(), loop[4].tolist(), loop[15].tolist()), (16, [0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.25, 0.0]))
        self.assertEqual(core.resample(self.SQUARE, True, 100.0).tolist(), [list(p) for p in self.SQUARE])
        self.assertEqual(len(core.resample(self.SQUARE[:2], False, 100.0)), 2)
        doubled = core.resample([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 0.0, 1e-9), (1.0, 1.0, 0.0)], False, 100.0)
        self.assertEqual(len(doubled), 3)  # the doubled point is one
        for bad in ((self.SQUARE[:1], False, 0.1), (self.SQUARE, True, 0.0), ([(0.0, 0.0, 0.0)] * 2, False, 0.1)):
            with self.assertRaisesRegex(core.KitError, "resample"):
                core.resample(*bad)

    def test_away_is_the_least_distance_to_a_polyline(self):
        el = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0)]
        self.assertEqual(core.away([(0.5, 0.25, 0.0), (2.0, 0.0, 0.0), (-3.0, 4.0, 0.0), (0.5, 0.5, 0.0)], el, False).tolist(), [0.25, 1.0, 5.0, 0.5])
        self.assertAlmostEqual(float(core.away((0.5, 0.75, 0.0), el, True)[0]), 0.25 / math.sqrt(2.0), places=15)  # closed, the segment back to the start is nearest
        turns = np.linspace(0.0, 6.0 * math.pi, 400)  # a spiral of 399 segments, seven blocks of them, and points all over it: a limit changes no value under it
        spiral = np.stack([turns * np.cos(turns), turns * np.sin(turns), np.zeros(400)], axis=1)
        spots = np.random.default_rng(7).uniform(-20.0, 20.0, (500, 3)) * (1.0, 1.0, 0.0)
        lengths = np.linspace(0.0, 2.0, 399)
        for closed, less in ((False, 0.0), (True, 0.0), (False, lengths), (True, np.linspace(0.0, 2.0, 400))):
            every = core.away(spots, spiral, closed, less)
            for limit in (0.0, 1.5):
                self.assertEqual(core.away(spots, spiral, closed, less, limit).tolist(), np.minimum(every, limit).tolist())  # mutant A1 (a block's own segments only) reads the limit where another turn is nearer
            self.assertTrue((every < 0.0).any() or less is 0.0)
            self.assertTrue((every > 1.5).any())

    def test_a_band_stands_beside_a_polyline_on_the_side_it_is_told(self):
        """band on a straight run and on a square: the built values. A straight run is built at its two ends only; the
        side comes from `inward`, whichever way the polyline runs; inside a square the far edge is clipped to the
        smaller square (the points within a set-back of a corner are left out) and the volume is the ring's."""
        line, up = [(0.0, 0.0, 0.0), (0.5, 0.0, 0.0), (1.0, 0.0, 0.0)], (0.0, 0.0, 1.0)
        for path in (line, line[::-1]):
            for side in (1.0, -1.0):
                made = core.band(path, False, up, [(0.0, side, 0.0)] * 3, 0.1, 0.2, 0.05)
                self.assertTrue(closed_and_oriented(made.shell))
                self.assertAlmostEqual(signed_volume(made.shell), 1.0 * 0.2 * 0.05, places=15)
                self.assertEqual((made.at.tolist(), len(made.shell.V), len(made.shell.counts)), ([0, 2], 8, 6))
                self.assertEqual(sorted(made.outer[:, 1].tolist() + made.centre[:, 1].tolist() + made.inner[:, 1].tolist()), sorted([0.1 * side, 0.2 * side, side * (0.1 + 0.2)] * 2))
        self.assertEqual(sorted(set(np.round(made.shell.V[:, 2], 12).tolist())), [-0.025, 0.025])
        square = core.resample(self.SQUARE, True, 0.25)
        middle = np.array([0.5, 0.5, 0.0])
        for path in (square, square[::-1]):
            inside = core.band(path, True, up, middle - path, 0.1, 0.2, 0.05)
            self.assertTrue(closed_and_oriented(inside.shell))
            self.assertAlmostEqual(signed_volume(inside.shell), (0.8 ** 2 - 0.4 ** 2) * 0.05, places=15)
            self.assertEqual((len(inside.outer), len(inside.inner)), (16, 8))  # 0.25 from a corner the far edge, set back 0.3, is clipped; the near one, set back 0.1, is not
            outside = core.band(path, True, up, path - middle, 0.1, 0.2, 0.05)
            self.assertTrue(closed_and_oriented(outside.shell))
            self.assertAlmostEqual(signed_volume(outside.shell), (1.6 ** 2 - 1.2 ** 2) * 0.05, places=14)
            self.assertEqual((len(outside.outer), len(outside.inner)), (4, 4))
        el = core.resample([(-1.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, -1.0, 0.0)], False, 0.05)  # a distance for each segment: 0.1 along x, 0.3 along y, inside the right angle
        two = core.band(el, False, up, [(-1.0, -1.0, 0.0)] * len(el), [0.1] * 20 + [0.3] * 20, 0.2, 0.05)
        self.assertTrue(closed_and_oriented(two.shell))
        self.assertAlmostEqual(signed_volume(two.shell), (0.2 * (0.7 + 0.5) / 2.0 + 0.2 * (0.9 + 0.7) / 2.0) * 0.05, places=15)  # each edge's corner stands each leg's own distance off it
        self.assertIn([-0.3, -0.1, 0.0], two.outer.round(12).tolist())
        self.assertIn([-0.5, -0.3, 0.0], two.inner.round(12).tolist())
        for edge, length in ((two.outer, 0.7 + 0.9), (two.centre, 0.6 + 0.8), (two.inner, 0.5 + 0.7)):
            # an edge runs once along each leg: mutant L1 (the corner the greater distance off both legs) runs 0.2 past the corner and back, mutant V1
            # (clipped at a point's own distance) runs the first leg's edge on to 0.1 from the second; mutant W1 (no weld) has the corner twice
            self.assertAlmostEqual(float(np.linalg.norm(np.diff(edge, axis=0), axis=1).sum()), length, places=12)
            self.assertGreater(float(np.linalg.norm(np.diff(edge, axis=0), axis=1).min()), 1e-9)
        self.assertEqual(core.away([(-0.3, -0.1, 0.0), (-0.3, -0.3, 0.0)], [(-1.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, -1.0, 0.0)], False, [0.1, 0.3]).round(12).tolist(), [0.0, 0.0])
        with self.assertRaisesRegex(core.KitError, "path point 0: the section leaves a rib no room"):
            core.band(square, True, up, middle - square, 0.1, 0.45, 0.05)  # 0.55 in from a square 1 wide: nothing is that far from its sides
        with self.assertRaisesRegex(core.KitError, "path point 1: the path turns 160.0 degrees there, over 150"):
            core.band([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0 - math.cos(math.radians(20.0)), math.sin(math.radians(20.0)), 0.0)], False, up, [(0.0, 1.0, 0.0)] * 3, 0.1, 0.2, 0.05)
        with self.assertRaisesRegex(core.KitError, "path point 0: the segment from it is shorter than 1e-9"):
            core.band([line[0], line[0], line[2]], False, up, [(0.0, 1.0, 0.0)] * 3, 0.1, 0.2, 0.05)
        for bad in ((line[:1], False), (line[:2], True)):
            with self.assertRaisesRegex(core.KitError, "a band needs"):
                core.band(bad[0], bad[1], up, [(0.0, 1.0, 0.0)] * len(bad[0]), 0.1, 0.2, 0.05)

    # What a band inside a crease holds, over the area of the true clipped offset, less 1. Bound by
    # lodur:ruling:deterministic-bound-margin: shipped 0.0013 (each clipped corner is cut by a chord between points
    # 0.01 apart); least claimed mutant 0.079 (C1, nothing clipped: both edges fold through the crease); separation 7.9.
    CREASED = 0.0099

    def test_a_band_follows_a_crease_tighter_than_it_reaches(self):
        """ribs-fold-at-crease. Two runs of 0.3 that turn 49.4 degrees at each end of a facet of 0.062, as a creased
        shell's section does, and a rib from 0.09 to 0.17 inside the turn: both of the facet's offsets are gone (each
        end sets them back 0.041 and 0.078), so each edge is the two runs' offsets, met at one corner. No vertex
        stands nearer the section than 0.09 or further than 0.17. Mutant C1 reads 0.079 and stands 0.07 off."""
        turn, facet, run, near, far = math.radians(49.4), 0.062, 0.3, 0.09, 0.17
        section = [(-facet / 2 - run * math.cos(turn), -run * math.sin(turn), 0.0), (-facet / 2, 0.0, 0.0), (facet / 2, 0.0, 0.0), (facet / 2 + run * math.cos(turn), -run * math.sin(turn), 0.0)]
        dense = core.resample(section, False, 0.01)
        made = core.band(dense, False, (0.0, 0.0, 1.0), [(0.0, -1.0, 0.0)] * len(dense), near, far - near, 0.014)
        self.assertTrue(closed_and_oriented(made.shell))
        apex = facet / 2 / math.cos(turn)  # from each end of the facet to where the two runs' lines meet
        area = 2.0 * ((run + apex) * (far - near) - math.tan(turn) * (far ** 2 - near ** 2) / 2.0)
        self.assertLess(abs(signed_volume(made.shell) / 0.014 / area - 1.0), self.CREASED)
        off = core.away(made.shell.V * (1.0, 1.0, 0.0), section, False)
        self.assertGreaterEqual(float(off.min()), near - 1e-15)
        self.assertLessEqual(float(off.max()), far + 1e-15)
        self.assertEqual((len(made.outer), len(made.centre), len(made.inner)), (12, 8, 4))  # the far edge: an end, the last point before the corner, the first after, an end; the centre line and the near edge also where the edges further in start and stop being clipped
        middle = core.away(made.centre, section, False)
        self.assertAlmostEqual(float(middle.min()), (near + far) / 2.0, places=15)  # the centre line stands half a depth off both edges, so a hole of radius 0.3 of depth on it stays in the rib
        self.assertAlmostEqual(float(middle.max()), (near + far) / 2.0, places=15)

    def test_spans_bridge_a_break_and_stand_clear_of_a_port(self):
        """spans. Twenty points 0.25 apart, a bridge of 1.25 and a clearance of 0.5. Mutants K5 (bridge ignored: the two-point break splits the run) and K6
        (clearance ignored: the run reaches the port's edge points)."""
        def flags(*opened):
            return [i in opened for i in range(20)]
        closed, unclosed = [0.25] * 20, [0.25] * 19
        as_lists = lambda found: [run.tolist() for run in found]  # noqa: E731
        self.assertEqual(as_lists(core.spans(flags(), closed, True, 1.25, 0.5)), [list(range(20))])
        self.assertEqual(as_lists(core.spans(flags(), unclosed, False, 1.25, 0.5)), [list(range(20))])
        self.assertEqual(core.spans([True] * 20, closed, True, 1.25, 0.5), [])
        # a break of two open points is 0.75 between the kept points either side: under the bridge it closes, and the run is whole
        self.assertEqual(as_lists(core.spans(flags(7, 8), closed, True, 1.25, 0.5)), [list(range(20))])
        self.assertEqual(as_lists(core.spans(flags(7, 8), closed, True, 0.75, 0.0)), [list(range(9, 20)) + list(range(7))])  # as long as the bridge: not closed; the run wraps the start
        # a port of six open points (1.75) stays open, and the kept points within 0.5 of it go: two each side
        self.assertEqual(as_lists(core.spans(flags(*range(5, 11)), closed, True, 1.25, 0.5)), [list(range(13, 20)) + list(range(3))])
        self.assertEqual(as_lists(core.spans(flags(*range(5, 11)), unclosed, False, 1.25, 0.5)), [list(range(0, 3)), list(range(13, 20))])  # an open chain's own ends stand
        self.assertEqual(as_lists(core.spans(flags(*range(5, 11)), unclosed, False, 1.25, 0.0)), [list(range(0, 5)), list(range(11, 20))])
        # a port across a closed chain's start is one run; an open chain's first points being open is no break to bridge
        self.assertEqual(as_lists(core.spans(flags(18, 19, 0, 1, 2, 3), closed, True, 1.25, 0.5)), [list(range(6, 16))])
        self.assertEqual(as_lists(core.spans(flags(0, 1), unclosed, False, 1.25, 0.5)), [list(range(4, 20))])
        self.assertEqual(as_lists(core.spans(flags(7, 8, *range(12, 18)), closed, True, 1.25, 0.5)), [list(range(0, 10))])
        self.assertEqual(core.spans(flags(*range(2, 18)), closed, True, 1.25, 0.5), [])  # four kept points, each within 0.5 of the port
        with self.assertRaisesRegex(core.KitError, "20 points closed have 20 segments, not 19"):
            core.spans(flags(), unclosed, True, 1.25, 0.5)

    def test_joined_shells_stand_beside_each_other(self):
        a, b = core.sweep(self.BENT, core.profile("box", 0.1, 0.1, 0.01), (0.0, 0.0, 1.0)), core.sweep(self.SQUARE, core.profile("T", 0.1, 0.12, 0.02), (0.0, 0.0, 1.0), closed=True)
        both = core.joined([a, b])
        self.assertTrue(closed_and_oriented(both))
        self.assertAlmostEqual(signed_volume(both), signed_volume(a) + signed_volume(b), places=12)
        self.assertEqual((len(both.V), len(both.counts), both.faces[len(a.faces):].min()), (len(a.V) + len(b.V), len(a.counts) + len(b.counts), len(a.V)))
        self.assertEqual((len(core.joined([]).V), len(core.joined([]).counts)), (0, 0))


class SheetTests(unittest.TestCase):
    """core.sheet: the cage and creases of a shell description. Exact arithmetic: each assertion is the built value
    and names the mutant it kills."""

    @staticmethod
    def rings(count=3, points=4, x0=0.0):
        """Rings upward in z, points toward +x, bowed toward -y: by the winding rule their outside is -y."""
        return [[[x0 + 0.2 * j, -0.3 + 0.05 * j * j, 0.25 * i] for j in range(points)] for i in range(count)]

    @staticmethod
    def normals(built):
        V = built.V[built.faces.reshape(-1, 4)]
        return np.cross(V[:, 1] - V[:, 0], V[:, 3] - V[:, 0])

    @staticmethod
    def weights(built) -> dict:
        return {tuple(pair): weight for pair, weight in zip(built.creases.tolist(), built.weights.tolist())}

    def test_a_grid_of_quads_wound_by_the_rule(self):
        """sheet-grid. S2 (winding reversed): every quad's normal faces the known outside, -y; flip turns all."""
        built = core.sheet({"rings": self.rings(3, 4)})
        self.assertEqual((built.rings, built.points, len(built.V), len(built.counts), set(built.counts.tolist())), (3, 4, 12, 6, {4}))
        self.assertEqual(built.faces[:4].tolist(), [0, 1, 5, 4])  # P[0][0], P[0][1], P[1][1], P[1][0]
        self.assertTrue((self.normals(built)[:, 1] < 0).all())
        self.assertTrue(built.smooth.all() and len(built.sharp) == 0)
        flipped = core.sheet({"rings": self.rings(3, 4), "flip": True})
        self.assertTrue((self.normals(flipped)[:, 1] > 0).all())
        self.assertEqual(flipped.faces[:4].tolist(), [4, 5, 1, 0])
        ring = [[math.cos(a), math.sin(a)] for a in (0.0, 2.0, 4.0)]  # counter-clockwise from above, rings upward: outward
        tube = core.sheet({"rings": [[[x, y, z] for x, y in ring] for z in (0.0, 1.0, 2.0)], "closed": True})
        self.assertEqual((tube.points, len(tube.counts)), (3, 6))
        centres = tube.V[tube.faces.reshape(-1, 4)].mean(axis=1)
        self.assertTrue((np.einsum("ij,ij->i", self.normals(tube)[:, :2], centres[:, :2]) > 0).all())
        self.assertEqual(sorted(self.weights(tube)), [(0, 1), (0, 2), (1, 2), (6, 7), (6, 8), (7, 8)])  # a closed loft's rim: its two end rings

    def test_a_mirrored_sheet_is_symmetric(self):
        """sheet-mirror. S3 (the mirrored half not reversed): the ring runs from -x to +x through point 0, vertex for
        vertex the mirror of itself, and every quad faces the same outside. S10 (creases on one half)."""
        built = core.sheet({"rings": self.rings(3, 3), "mirror": True, "rim": 0.0, "creases": [
            {"ring": 1, "from": 0, "to": 2, "weight": 0.75}, {"column": 1, "from": 0, "to": 2, "weight": 0.5}, {"point": [2, 2], "weight": 0.25},
            {"point": [1, 0], "weight": 1.0}]})
        self.assertEqual((built.rings, built.points, len(built.V)), (3, 5, 15))
        P = built.V.reshape(3, 5, 3)
        self.assertEqual(P[:, :, 0].tolist(), [[-0.4, -0.2, 0.0, 0.2, 0.4]] * 3)
        np.testing.assert_array_equal(P[:, ::-1] * (-1.0, 1.0, 1.0), P)
        self.assertTrue((self.normals(built)[:, 1] < 0).all())
        quads = {tuple(q) for q in built.faces.reshape(-1, 4).tolist()}
        across = lambda v: v // 5 * 5 + 4 - v % 5  # noqa: E731
        self.assertEqual({tuple(across(v) for v in (q[1], q[0], q[3], q[2])) for q in quads}, quads)  # mirrored and rewound, the same faces
        self.assertEqual(self.weights(built), {(5, 6): 0.75, (6, 7): 0.75, (7, 8): 0.75, (8, 9): 0.75,  # ring 1, joined across point 0
                                               (1, 6): 0.5, (6, 11): 0.5, (3, 8): 0.5, (8, 13): 0.5})  # column 1, on both halves
        self.assertEqual((built.corners.tolist(), built.corner_weights.tolist()), ([7, 10, 14], [1.0, 0.25, 0.25]))

    def test_runs_map_to_edges_and_the_rim_takes_the_rest(self):
        """sheet-creases. S4 (rim ignored): every boundary edge no run names carries rim. S9 (a second run wins)."""
        built = core.sheet({"rings": self.rings(3, 4), "rim": 0.4, "creases": [
            {"ring": 1, "from": 1, "to": 3, "weight": 1.0}, {"column": 2, "from": 0, "to": 1, "weight": 0.6}, {"ring": 0, "from": 0, "to": 1, "weight": 0.0},
            {"ring": 2, "from": 2, "to": 3, "weight": 0.9}, {"point": [0, 3], "weight": 0.7}]})
        rim = {(1, 2), (2, 3), (8, 9), (9, 10), (0, 4), (4, 8), (3, 7), (7, 11)}  # the boundary less (0, 1), stated 0, and (10, 11), stated 0.9
        self.assertEqual(self.weights(built), {**{e: 0.4 for e in rim}, (5, 6): 1.0, (6, 7): 1.0, (2, 6): 0.6, (10, 11): 0.9})
        self.assertEqual((built.corners.tolist(), built.corner_weights.tolist()), ([3], [0.7]))
        self.assertEqual(len(core.sheet({"rings": self.rings(3, 4), "rim": 0.0}).creases), 0)
        self.assertEqual(set(core.sheet({"rings": self.rings(3, 4)}).weights.tolist()), {1.0})
        ring = [[math.cos(a), math.sin(a), 0.0] for a in (0.0, 1.5, 3.0, 4.5)]
        tube = core.sheet({"rings": [[[x, y, z] for x, y, _ in ring] for z in (0.0, 1.0, 2.0)], "closed": True, "rim": 0.0,
                           "creases": [{"ring": 1, "from": 2, "to": 4, "weight": 1.0}]})
        self.assertEqual(self.weights(tube), {(6, 7): 1.0, (4, 7): 1.0})  # points 2-3, and 3 back to 0
        same = {"rings": self.rings(3, 4), "creases": [{"ring": 1, "from": 0, "to": 2, "weight": 0.5}, {"ring": 1, "from": 1, "to": 3, "weight": 0.5}]}
        self.assertEqual(self.weights(core.sheet({**same, "rim": 0.0})), {(4, 5): 0.5, (5, 6): 0.5, (6, 7): 0.5})
        same["creases"][1]["weight"] = 0.6
        with self.assertRaisesRegex(core.KitError, r"sheet\.creases\[1\] gives an edge weight 0\.6 that sheet\.creases\[0\] gives 0\.5"):
            core.sheet(same)
        with self.assertRaisesRegex(core.KitError, r"sheet\.creases\[1\] gives a point weight 1 that sheet\.creases\[0\] gives 0\.5"):
            core.sheet({"rings": self.rings(), "creases": [{"point": [0, 0], "weight": 0.5}, {"point": [0, 0], "weight": 1.0}]})

    def test_refusals_name_the_field_and_index(self):
        """sheet-refusals."""
        good = self.rings(3, 4)
        bad_ring, short, nan, collapsed = copy.deepcopy(good), copy.deepcopy(good), copy.deepcopy(good), copy.deepcopy(good)
        bad_ring[2] = bad_ring[2][:3]
        short[1][2] = [0.0, 1.0]
        nan[1][2][0] = math.nan
        collapsed[1][1] = collapsed[1][2] = collapsed[0][1] = list(collapsed[0][2])
        off, behind = self.rings(3, 3, 0.01), self.rings(3, 3)
        behind[1][2][0] = -0.2
        run = lambda **keys: {"rings": good, "creases": [keys]}  # noqa: E731
        cases = [
            ([], "sheet must be an object"), ({}, "sheet lacks 'rings'"), ({"rings": good, "ring": 1}, "sheet has no key 'ring'"),
            ({"rings": good[:1]}, r"sheet\.rings must be 2 to 64 rings, not 1"), ({"rings": [good[0]] * 65}, r"2 to 64 rings, not 65"),
            ({"rings": [[[0, 0, 0]], [[0, 0, 1]]]}, r"sheet\.rings\[0\] must be 2 to 64 points, not 1"),
            ({"rings": [[[float(j), 0.0, float(i)] for j in range(65)] for i in range(2)]}, r"sheet\.rings\[0\] must be 2 to 64 points, not 65"),
            ({"rings": bad_ring}, r"sheet\.rings\[2\] has 3 points and sheet\.rings\[0\] has 4"),
            ({"rings": short}, r"sheet\.rings\[1\]\[2\] must be three finite numbers"), ({"rings": nan}, r"sheet\.rings\[1\]\[2\] must be three finite"),
            ({"rings": collapsed}, r"the quad between rings 0 and 1 at point 1 \(as built\) has area 0 m2"),
            ({"rings": off, "mirror": True}, r"sheet\.rings\[0\]\[0\] has x = 0\.01: a mirrored ring starts on x = 0"),
            ({"rings": behind, "mirror": True}, r"sheet\.rings\[1\]\[2\] has x = -0\.2: a mirrored ring is authored on the \+x side"),
            ({"rings": self.rings(3, 3), "mirror": True, "closed": True}, r"sheet\.mirror with sheet\.closed"),
            ({"rings": good, "closed": 1}, r"sheet\.closed must be true or false"), ({"rings": good, "rim": 1.5}, r"sheet\.rim must be a number from 0 to 1"),
            ({"rings": good, "rim": math.inf}, r"sheet\.rim must be"), ({"rings": good, "creases": {}}, r"sheet\.creases must be an array"),
            (run(ring=3, **{"from": 0, "to": 1}, weight=1), r"sheet\.creases\[0\]\.ring must be a whole number from 0 to 2, not 3"),
            (run(ring=0, **{"from": 0, "to": 4}, weight=1), r"sheet\.creases\[0\]\.to must be a whole number from 0 to 3, not 4"),
            (run(column=4, **{"from": 0, "to": 1}, weight=1), r"sheet\.creases\[0\]\.column must be a whole number from 0 to 3"),
            (run(column=0, **{"from": 0, "to": 3}, weight=1), r"sheet\.creases\[0\]\.to must be a whole number from 0 to 2"),
            (run(ring=0, **{"from": 2, "to": 2}, weight=1), r"sheet\.creases\[0\]: from 2 must be under to 2"),
            (run(ring=0, **{"from": 0, "to": 1}, weight=1.01), r"sheet\.creases\[0\]\.weight must be a number from 0 to 1"),
            (run(ring=0, **{"from": 0, "to": 1}), r"sheet\.creases\[0\] lacks 'weight'"),
            (run(ring=0, **{"from": 0.0, "to": 1}, weight=1), r"sheet\.creases\[0\]\.from must be a whole number"),
            (run(ring=0, column=0, **{"from": 0, "to": 1}, weight=1), r"sheet\.creases\[0\] must be \{ring, from, to, weight\}"),
            (run(weight=1), r"sheet\.creases\[0\] must be \{ring"), (run(point=[0, 4], weight=1), r"sheet\.creases\[0\]\.point\[1\] must be a whole number from 0 to 3"),
            (run(point=[0], weight=1), r"sheet\.creases\[0\]\.point must be \[ring, point\]"), (run(point=[0, 0], weight=1, ring=0), r"sheet\.creases\[0\] has no key 'ring'"),
        ]
        for document, message in cases:
            with self.assertRaisesRegex(core.KitError, message, msg=message):
                core.sheet(document)
        closed = {"rings": [[[math.cos(a), math.sin(a), z] for a in (0.0, 2.0, 4.0)] for z in (0.0, 1.0)], "closed": True}
        core.sheet({**closed, "creases": [{"ring": 0, "from": 0, "to": 3, "weight": 1}]})  # a closed ring's run may end at the count
        with self.assertRaisesRegex(core.KitError, r"\.to must be a whole number from 0 to 3, not 4"):
            core.sheet({**closed, "creases": [{"ring": 0, "from": 0, "to": 4, "weight": 1}]})


ROWS = ["brokkr_kitbash.place_part", "brokkr_kitbash.set_params", "brokkr_kitbash.describe", "brokkr_kitbash.report",
        "brokkr_kitbash.attach", "brokkr_kitbash.detach", "brokkr_kitbash.roll", "brokkr_kitbash.aim", "brokkr_kitbash.reach",
        "brokkr_kitbash.joint", "brokkr_kitbash.slide", "brokkr_kitbash.joints", "brokkr_kitbash.follow", "brokkr_kitbash.close",
        "brokkr_kitbash.boolean", "brokkr_kitbash.cut", "brokkr_kitbash.cut_many", "brokkr_kitbash.freeze", "brokkr_kitbash.thaw", "brokkr_kitbash.ribs",
        "brokkr_kitbash.shell", "brokkr_kitbash.hose", "brokkr_kitbash.plates"]


class CageTests(unittest.TestCase):
    """core.sheet's free form: a cage of vertices and faces of 3 or 4 sides. Exact arithmetic: each assertion is
    the built value and names the mutant it kills."""

    @staticmethod
    def fan(quads: int, lift=0.2):
        """`quads` quads round vertex 0, counter-clockwise seen from +z (their outside): 0 has valence `quads`."""
        ring = [[math.cos(k * math.pi / quads), math.sin(k * math.pi / quads), 0.0] for k in range(2 * quads)]
        return [[0.0, 0.0, lift]] + ring, [[0, 2 * k + 1, 2 * k + 2, (2 * k + 2) % (2 * quads) + 1] for k in range(quads)]

    PYRAMID = ([[0.0, 0.0, 0.5], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [1.0, 0.0, -1.0], [0.0, 1.0, -1.0]],
               [[0, 1, 2], [0, 2, 3], [0, 3, 4], [0, 4, 1], [2, 1, 5, 6]])  # four triangles round an apex of valence 4, a quad hung under one edge

    def refused(self, pattern, **sheet):
        with self.assertRaisesRegex(core.KitError, pattern):
            core.sheet(sheet)

    def test_a_free_cage_stating_a_loft_is_the_loft(self):
        """free-cage-grid-equals-loft. C1 (a second path that orders, winds or creases differently): the same Sheet,
        array for array, open and closed."""
        for extra in ({"creases": [{"ring": 1, "from": 0, "to": 3, "weight": 0.5}, {"column": 2, "from": 0, "to": 2, "weight": 0.25}], "rim": 0.75},
                      {"closed": True, "creases": [{"ring": 1, "from": 0, "to": 4, "weight": 1.0}]}, {"flip": True, "rim": 0.0}):
            loft = core.sheet({"rings": SheetTests.rings(3, 4), **extra})
            runs = [[int(a), int(b), w] for (a, b), w in zip(loft.creases.tolist(), loft.weights.tolist())]
            free = core.sheet({"verts": loft.V.tolist(), "faces": loft.faces.reshape(-1, 4).tolist(), "creases": runs, "rim": 0.0})
            for field in ("V", "faces", "counts", "smooth", "creases", "weights", "corners", "corner_weights", "poles"):
                self.assertEqual(getattr(free, field).tolist(), getattr(loft, field).tolist(), (field, extra))
            self.assertEqual((free.rings, free.points, free.triangles, loft.triangles, len(loft.poles)), (None, None, 0, 0, 0))
            self.assertEqual((free.boundary, loft.boundary), ("ALL", "PRESERVE_CORNERS"))  # the one field the form decides: a free cage's boundary is smoothed as a hand-modelled cage's
            self.assertEqual(core.cage_report(free), core.cage_report(loft))
        plain = core.sheet({"rings": SheetTests.rings(3, 4)})  # rim defaults to 1 on the boundary edges of either form
        free = core.sheet({"verts": plain.V.tolist(), "faces": plain.faces.reshape(-1, 4).tolist()})
        self.assertEqual((free.creases.tolist(), free.weights.tolist()), (plain.creases.tolist(), plain.weights.tolist()))
        self.assertEqual(core.cage_report(free), {"cageVerts": 12, "cageFaces": 6, "triangles": 0, "creases": 10, "corners": 0, "poles": {}, "closed": False})

    def test_a_mirrored_cage_shares_its_seam(self):
        """free-cage-mirror. C2 (the seam duplicated: an open cage; the reflected faces not reversed): seam vertices
        within SEAM_REL of the extent are snapped and shared, the rest reflected, and creases, corners and poles land
        on both halves. S1 (the seam distance in metres, not of the extent): the same cage at 1% and at 100 times builds alike."""
        verts = [[0.0, 0.0, 0.0], [0.004, 0.0, 1.0], [0.5, 0.0, 0.0], [0.5, 0.0, 1.0], [1.0, 0.2, 0.0], [1.0, 0.2, 1.0]]
        faces = [[0, 1, 3, 2], [2, 3, 5, 4]]  # outside is +y
        built = core.sheet({"verts": verts, "faces": faces, "mirror": True, "creases": [[2, 3, 0.75]], "corners": [[4, 0.5], [0, 1.0]], "rim": 0.0})
        self.assertEqual((len(built.V), built.counts.tolist()), (10, [4, 4, 4, 4]))
        self.assertEqual(built.V[:2, 0].tolist(), [0.0, 0.0])  # 0.004 of an extent of 1 is inside SEAM_REL: snapped
        for scale in (0.01, 100.0):  # S1: at 1 cm an absolute 5 mm takes face 0 for the plane's; at 100 m it leaves vertex 1 off the seam
            scaled = core.sheet({"verts": [[c * scale for c in v] for v in verts], "faces": faces, "mirror": True, "rim": 0.0})
            self.assertEqual((len(scaled.V), scaled.V[:2, 0].tolist(), scaled.faces.tolist()), (10, [0.0, 0.0], built.faces.tolist()), scale)
        turned = core.sheet({"verts": verts, "faces": faces, "mirror": True, "flip": True, "rim": 0.0})  # F1 (flip ignored on a free cage): every face reversed, the reflected ones too
        self.assertEqual(turned.faces.reshape(-1, 4).tolist(), [[2, 3, 1, 0], [4, 5, 3, 2], [0, 1, 7, 6], [6, 7, 9, 8]])
        self.assertEqual((turned.V.tolist(), SheetTests.weights(turned)), (built.V.tolist(), {}))
        self.assertEqual(built.V[6:].tolist(), [[-0.5, 0.0, 0.0], [-0.5, 0.0, 1.0], [-1.0, 0.2, 0.0], [-1.0, 0.2, 1.0]])
        self.assertEqual(built.faces.reshape(-1, 4).tolist(), [[0, 1, 3, 2], [2, 3, 5, 4], [6, 7, 1, 0], [8, 9, 7, 6]])
        V = built.V[built.faces.reshape(-1, 4)]
        self.assertTrue((np.cross(V[:, 1] - V[:, 0], V[:, 3] - V[:, 0])[:, 1] > 0).all())  # both halves face +y
        self.assertEqual(SheetTests.weights(built), {(2, 3): 0.75, (6, 7): 0.75})
        self.assertEqual((built.corners.tolist(), built.corner_weights.tolist()), ([0, 4, 8], [1.0, 0.5, 0.5]))
        edges, boundary, _, _ = core._cage_facts(len(built.V), built.faces, built.counts)
        self.assertEqual((edges[(0, 1)], (0, 1) in boundary, len(boundary)), (2, False, 10))  # the seam edge is interior
        verts[1][0] = 0.006  # outside the seam: reflected, not shared, so face 0 and its reflection meet at vertex 0 alone
        self.refused(r"sheet\.verts\[0\] is pinched: its faces meet only at it, in 2 fans \(faces 0 \| 0 mirrored\)", verts=verts, faces=faces, mirror=True, poles=[0])
        verts[0][0] = 0.006  # both off the plane: two halves 12 mm apart, no vertex shared
        apart = core.sheet({"verts": verts, "faces": faces, "mirror": True})
        self.assertEqual((len(apart.V), apart.V[6:8].tolist(), apart.poles.tolist()), (12, [[-0.006, 0.0, 0.0], [-0.006, 0.0, 1.0]], []))
        verts[0][0] = 0.0
        fan_verts, fan_faces = self.fan(3)
        aside = core.sheet({"verts": [[x + 2.0, y, z] for x, y, z in fan_verts], "faces": fan_faces, "mirror": True, "poles": [0]})
        self.assertEqual((aside.poles.tolist(), core.cage_report(aside)["poles"]), ([0, 7], {"3": 2}))  # a pole off the seam stands on both halves
        left = core.sheet({"verts": [[-x, y, z] for x, y, z in verts[:1] + [[0.0, 0.0, 1.0]] + verts[2:]], "faces": [face[::-1] for face in faces], "mirror": True})
        self.assertEqual(left.V[6:, 0].tolist(), [0.5, 0.5, 1.0, 1.0])  # authored on -x, reflected to +x
        verts[5][0] = -1.0
        self.refused(r"sheet\.verts\[5\] has x = -1: a mirrored cage is authored on one side", verts=verts, faces=faces, mirror=True)

    def test_triangles_are_counted_as_three_quads(self):
        """free-cage-triangle-counts. C3 (every face counted as a quad): q quads and t triangles subdivide to
        q * 4^L + t * 3 * 4^(L-1) faces."""
        verts, faces = self.PYRAMID
        built = core.sheet({"verts": verts, "faces": faces, "poles": [1, 2]})
        self.assertEqual((built.counts.tolist(), built.triangles, len(built.faces)), ([3, 3, 3, 3, 4], 4, 16))
        self.assertEqual([core.subdivided_faces(built, levels) for levels in (1, 2, 3)], [4 * 3 + 4, 4 * 12 + 16, 4 * 48 + 64])
        self.assertEqual(core.cage_report(built), {"cageVerts": 7, "cageFaces": 5, "triangles": 4, "creases": 6, "corners": 0, "poles": {"4": 2}, "closed": False})
        loft = core.sheet({"rings": SheetTests.rings(3, 4)})
        self.assertEqual([core.subdivided_faces(loft, levels) for levels in (1, 3)], [24, 384])

    def test_poles_are_declared_or_refused(self):
        """free-cage-pole-gate. C4 (a gate that compares counts, or skips the check): the declared set must be the
        computed set, vertex for vertex."""
        for quads in (3, 5):
            verts, faces = self.fan(quads)
            self.refused(rf"sheet\.poles lacks vertex 0 \(valence {quads}\)", verts=verts, faces=faces)
            self.refused(rf"sheet\.poles lacks vertex 0 \(valence {quads}\)", verts=verts, faces=faces, poles=[1])  # one named, one computed: the count agrees, the set does not
            built = core.sheet({"verts": verts, "faces": faces, "poles": [0]})
            self.assertEqual((built.poles.tolist(), core.cage_report(built)["poles"]), ([0], {str(quads): 1}))
        verts, faces = self.fan(4)  # valence 4 at the centre; the rim has valence 2 and 3: no pole anywhere
        self.assertEqual(core.sheet({"verts": verts, "faces": faces}).poles.tolist(), [])
        self.refused(r"sheet\.poles\[0\] names vertex 0 \(valence 4\), which is no pole", verts=verts, faces=faces, poles=[0])
        self.refused(r"sheet\.poles\[0\] names vertex 2 \(valence 2, on the boundary\), which is no pole", verts=verts, faces=faces, poles=[2])
        self.refused(r"sheet\.poles\[1\] names vertex 0 twice", verts=self.fan(3)[0], faces=self.fan(3)[1], poles=[0, 0])
        verts, faces = self.PYRAMID
        self.refused(r"sheet\.poles lacks vertex 1 \(valence 4, on the boundary\), vertex 2 \(valence 4, on the boundary\)", verts=verts, faces=faces)

    def test_a_bad_cage_is_refused_by_field_and_index(self):
        """free-cage-refusals. C5 (a check dropped): each fault is refused, naming where."""
        verts, faces = self.fan(4)
        ok = {"verts": verts, "faces": faces}
        self.refused(r"sheet\.verts\[9\] is in no face", **{**ok, "verts": verts + [[5.0, 5.0, 5.0]]})
        self.refused(r"sheet\.faces\[1\] must be 3 or 4 vertex indices, not 2", **{**ok, "faces": [faces[0], [0, 3]] + faces[1:]})
        self.refused(r"sheet\.faces\[0\] must be 3 or 4 vertex indices, not 5", **{**ok, "faces": [[0, 1, 2, 3, 4]] + faces[1:]})
        self.refused(r"sheet\.faces\[2\] names vertex 5 twice", **{**ok, "faces": faces[:2] + [[0, 5, 5, 7]] + faces[3:]})
        self.refused(r"sheet\.faces\[3\]\[2\] must be a whole number from 0 to 8, not 9", **{**ok, "faces": faces[:3] + [[0, 7, 9, 1]]})
        self.refused(r"sheet\.faces\[4\] has the vertices of sheet\.faces\[0\]: a duplicate face", **{**ok, "faces": faces + [[3, 2, 1, 0]]})
        wing = [[0.0, 0.0, 0.0], [0.0, 0.0, 1.0], [1.0, 0.0, 1.0], [1.0, 0.0, 0.0], [-1.0, 0.0, 0.0], [-1.0, 0.0, 1.0], [0.0, 1.0, 0.0], [0.0, 1.0, 1.0]]
        self.refused(r"the edge between vertices 0 and 1 is in 3 faces \(0, 1, 2\)", verts=wing, faces=[[0, 1, 2, 3], [1, 0, 4, 5], [0, 1, 7, 6]])
        self.refused(r"sheet\.faces\[1\] crosses the edge between vertices 0 and 1 the same way as sheet\.faces\[0\]", verts=wing[:6], faces=[[0, 1, 2, 3], [0, 1, 5, 4]])
        self.refused(r"sheet\.faces\[0\] and sheet\.faces\[1\] share the edge between vertices 0 and 1, which lies on the mirror plane",
                     verts=wing[:4] + [[1.0, 1.0, 0.0], [1.0, 1.0, 1.0]], faces=[[0, 1, 2, 3], [1, 0, 4, 5]], mirror=True)
        self.refused(r"sheet\.faces\[0\] lies on the mirror plane", verts=[[0.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 1.0, 1.0], [1.0, 0.0, 0.0]], faces=[[0, 1, 2], [0, 3, 1]], mirror=True)
        self.refused(r"sheet\.faces\[1\] has area 0 m2, under 1e-08: a collapsed face",
                     verts=[[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [2.0, 0.0, 0.0], [3.0, 0.0, 0.0]], faces=[[0, 1, 2], [1, 3, 4]])
        self.refused(r"sheet\.faces\[0\] has area 0 m2, under 1e-08: a collapsed face", verts=[[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [2.0, 0.0, 0.0], [3.0, 0.0, 0.0]], faces=[[0, 1, 2, 3]])
        dart = core.sheet({"verts": [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 1.0, 0.0], [-1.0, 0.0, 0.0]], "faces": [[0, 1, 2, 3]]})  # Q1 (a quad's area read from its first corner alone): vertex 0 stands on the line from 3 to 1, and the quad has area 1
        self.assertEqual((dart.counts.tolist(), dart.poles.tolist()), ([4], []))
        self.refused(r"sheet\.verts\[2\] is pinched: its faces meet only at it, in 2 fans \(faces 0 \| 1\)\. A vertex's faces are one fan",  # P1 (the fan check dropped): its valence 4 declared, it was taken
                     verts=[[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 1.0, 0.0], [0.0, 1.0, 0.0], [2.0, 1.0, 0.0], [2.0, 2.0, 0.0], [1.0, 2.0, 0.0]], faces=[[0, 1, 2, 3], [2, 4, 5, 6]], poles=[2])
        self.refused(r"sheet states both rings and verts", rings=SheetTests.rings(), **ok)
        self.refused(r"sheet lacks 'rings' and 'verts'", creases=[])
        self.refused(r"sheet\.verts must be 4 to 256 vertices, not 257", verts=[[0.0, 0.0, float(k)] for k in range(257)], faces=faces)
        self.refused(r"sheet\.verts must be 4 to 256 vertices, not 3", verts=verts[:3], faces=[[0, 1, 2]])
        self.refused(r"sheet\.verts\[2\] must be three finite numbers", **{**ok, "verts": verts[:2] + [[0.0, float("nan"), 0.0]] + verts[3:]})
        self.refused(r"sheet has no key 'closed'", closed=True, **ok)
        self.refused(r"sheet\.creases\[0\]: vertices 1 and 5 share no face's edge", creases=[[1, 5, 1.0]], **ok)
        self.refused(r"sheet\.creases\[1\] gives an edge weight 0\.5 that sheet\.creases\[0\] gives 1", creases=[[0, 1, 1.0], [1, 0, 0.5]], **ok)
        self.refused(r"sheet\.creases\[0\]\[2\] must be a number from 0 to 1, not 2", creases=[[0, 1, 2]], **ok)
        self.refused(r"sheet\.corners\[0\] must be \[vertex, weight\]", corners=[[0]], **ok)
        self.refused(r"sheet\.creases\[0\] must be \{ring, from, to, weight\}", rings=SheetTests.rings(), creases=[[0, 1, 1.0]])  # the loft keeps its own crease form
        self.refused(r"sheet has no key 'poles'", rings=SheetTests.rings(), poles=[])


class HostFileTests(unittest.TestCase):
    def setUp(self):
        self.document = json.loads((SURFACE / "brokkr_kitbash" / "brokkr_actions.json").read_text(encoding="utf-8"))

    def test_brokkr_admits_the_file(self):
        """rows-check: Brokkr's own host-file checker."""
        at.check_host(self.document, at.table()["charsets"])
        self.assertEqual([row["name"] for row in self.document["actions"]], ROWS)

    def test_every_row_names_an_operator_and_property_the_add_on_defines(self):
        source = (SURFACE / "brokkr_kitbash" / "__init__.py").read_text(encoding="utf-8")
        for row in self.document["actions"]:
            self.assertIn(f'bl_idname = "{row["name"]}"', source)
            self.assertEqual(row.get("result"), "brokkr_mesh_polish_result")
            body = source.split(f'bl_idname = "{row["name"]}"')[1].split("def work")[0]
            for field in row["fields"]:
                self.assertIn(f"    {field['name']}: bpy.props.", body, f"{row['name']}.{field['name']}")

    def test_a_valid_intent_is_admitted_and_long_params_are_refused(self):
        host = [{**row, "host": "brokkr_kitbash"} for row in self.document["actions"]]
        envelope = {"schema": "brokkr.blender.command_intent.v0", "commandId": "t-1", "requestedBy": "test/driver"}
        admitted = at.validate({**envelope, "action": "brokkr_kitbash.place_part", "part": "tank", "object_name": "Tank"}, host)
        self.assertEqual((admitted["kit"], admitted["params"]), ("mechanical", ""))
        at.validate({**envelope, "action": "brokkr_kitbash.place_part", "part": "tank", "object_name": "Tank", "params": "a=1;" * 1000}, host)
        with self.assertRaisesRegex(at.IntentInvalid, "params must have at most 4000 characters"):
            at.validate({**envelope, "action": "brokkr_kitbash.place_part", "part": "tank", "object_name": "Tank", "params": "a=1;" * 1000 + "b"}, host)
        with self.assertRaises(at.IntentInvalid):
            at.validate({**envelope, "action": "brokkr_kitbash.place_part", "part": "../x", "object_name": "Tank"}, host)
        with self.assertRaises(at.IntentInvalid):
            at.validate({**envelope, "action": "brokkr_kitbash.place_part", "part": "tank", "object_name": "Tank", "location": "0,0,0"}, host)

    def test_the_assembly_rows_take_scalars_inside_their_bounds(self):
        host = [{**row, "host": "brokkr_kitbash"} for row in self.document["actions"]]
        envelope = {"schema": "brokkr.blender.command_intent.v0", "commandId": "t-1", "requestedBy": "test/driver"}
        attach = {**envelope, "action": "brokkr_kitbash.attach", "object_name": "Nozzle", "socket": "mount", "parent_name": "Tee", "parent_socket": "c"}
        self.assertEqual(at.validate(attach, host)["roll"], 0)
        self.assertEqual(at.validate({**attach, "roll": -360}, host)["roll"], -360)
        boolean = {**envelope, "action": "brokkr_kitbash.boolean", "object_name": "Tank", "cutter": "Box"}
        close = {**envelope, "action": "brokkr_kitbash.close", "object_name": "Brace", "socket": "end_b", "other_name": "Leg", "other_socket": "rod_end"}
        self.assertEqual(at.validate(close, host)["other_socket"], "rod_end")
        self.assertEqual(at.validate(boolean, host)["operation"], "DIFFERENCE")
        for bad in ({**attach, "roll": 360.5}, {**attach, "socket": "a b"}, {**attach, "parent_socket": ""}, {**attach, "matrix": [1, 0, 0]},
                    {**boolean, "operation": "SLICE"}, {**boolean, "solver": "EXACT"}, {**boolean, "cutter": ""},
                    {**envelope, "action": "brokkr_kitbash.freeze"}, {**envelope, "action": "brokkr_kitbash.thaw", "object_name": ""},
                    {**envelope, "action": "brokkr_kitbash.detach", "object_name": "x" * 64},
                    {**close, "socket": "end b"}, {**close, "other_socket": "x" * 33}, {**close, "other_name": ""}, {**close, "roll": 10},
                    {k: v for k, v in close.items() if k != "other_socket"}):
            with self.assertRaises(at.IntentInvalid, msg=str(bad)):
                at.validate(bad, host)
        cut = {**envelope, "action": "brokkr_kitbash.cut", "object_name": "Cage", "cutter_name": "Bay", "part": "box",
               "origin_x": 3, "origin_y": 0, "origin_z": 0.5, "direction_x": -1, "direction_y": 0, "direction_z": 0}
        admitted = at.validate(cut, host)
        self.assertEqual([admitted[k] for k in ("up_x", "up_y", "up_z", "roll", "params")], [0, 0, 1, 0, ""])
        for bad in ({**cut, "part": "sphere"}, {**cut, "roll": 361}, {**cut, "origin_x": 1e4}, {k: v for k, v in cut.items() if k != "direction_z"},
                    {**cut, "up_z": -1001}, {**cut, "cutter_name": ""}, {**cut, "operation": "UNION"}, {**cut, "params": "a=1;" * 1000 + "b"}):
            with self.assertRaises(at.IntentInvalid, msg=str(bad)):
                at.validate(bad, host)
        self.assertEqual([at.validate(cut, host)[k] for k in ("axis_x", "axis_y", "axis_z")], [0, 0, 0])
        many = {**envelope, "action": "brokkr_kitbash.cut_many", "object_name": "Cage", "cuts": '[{"name": "Bay", "part": "box", "origin": [3, 0, 0], "direction": [-1, 0, 0]}]'}
        self.assertEqual(at.validate(many, host)["cuts"], many["cuts"])
        for bad in ({**cut, "axis_y": 1001}, {**many, "cuts": ""}, {**many, "cuts": "[" + " " * 16000}, {k: v for k, v in many.items() if k != "cuts"}, {**many, "cutter_name": "Bay"}):
            with self.assertRaises(at.IntentInvalid, msg=str(bad)):
                at.validate(bad, host)
        for row in self.document["actions"][4:]:
            self.assertTrue(all(field["type"] in ("string", "number", "integer", "boolean") for field in row["fields"]), row["name"])
        self.assertEqual([(row["name"], field["name"], field["default"]) for row in self.document["actions"] for field in row["fields"] if field["type"] == "boolean"],
                         [("brokkr_kitbash.shell", "count_folds", False)])  # the one evaluation shell makes is asked for, never the default
        self.assertEqual([(row["name"], field["name"]) for row in self.document["actions"] for field in row["fields"] if field["type"] == "integer"],
                         [("brokkr_kitbash.shell", "levels"), ("brokkr_kitbash.hose", "count"), ("brokkr_kitbash.plates", "side")])
        plates = {**envelope, "action": "brokkr_kitbash.plates", "table": '{"schema": "brokkr.plates.v0", "plates": []}'}
        self.assertEqual([at.validate(plates, host)[k] for k in ("host", "frame", "side", "prefix")], ["", "", 1, ""])
        self.assertEqual(at.validate({**plates, "side": -1, "prefix": "Shin.", "table": "{" + " " * 31999, "frame": "[" + " " * 999}, host)["side"], -1)
        for bad in ({**plates, "side": 2}, {**plates, "side": -2}, {**plates, "side": 0.5}, {**plates, "table": "{" + " " * 32000}, {**plates, "table": ""}, {**plates, "frame": "[" + " " * 1000},
                    {**plates, "prefix": "a b"}, {**plates, "prefix": "p" * 33}, {**plates, "host": "h" * 64}, {k: v for k, v in plates.items() if k != "table"}, {**plates, "object_name": "P"}):
            with self.assertRaises(at.IntentInvalid, msg=str(bad)[:200]):
                at.validate(bad, host)
        sheet = json.dumps({"rings": [[[0, 0, 0], [1, 0, 0]], [[0, 0, 1], [1, 0, 1]]]})
        shell = {**envelope, "action": "brokkr_kitbash.shell", "object_name": "Plate", "sheet": sheet}
        self.assertEqual([at.validate(shell, host)[k] for k in ("thickness", "offset", "levels", "bevel", "count_folds")], [0.05, -1, 3, 0, False])
        self.assertEqual(at.validate({**shell, "thickness": 0.001, "levels": 4}, host)["levels"], 4)
        for bad in ({**shell, "levels": 5}, {**shell, "levels": 2.5}, {**shell, "levels": 0}, {**shell, "thickness": 0.0005}, {**shell, "offset": 1.5}, {**shell, "bevel": 0.2},
                    {**shell, "sheet": "{" + " " * 32000}, {**shell, "sheet": ""}, {k: v for k, v in shell.items() if k != "sheet"}, {**shell, "object_name": "x" * 64},
                    {**shell, "rings": []}, {**shell, "count_folds": 1}):
            with self.assertRaises(at.IntentInvalid, msg=str(bad)[:200]):
                at.validate(bad, host)

    def test_the_ribs_row_takes_64_planes_and_16_longerons_at_full_precision(self):
        """planes-string-cap-below-64. A float's longest repr is 24 characters (-1.2345678901234567e-05): 64 planes of
        them are 11.3 KB and 16 longerons 4.2 KB, each under its cap; the 65th and 17th are the action's to refuse."""
        host = [{**row, "host": "brokkr_kitbash"} for row in self.document["actions"]]
        long = [-1.2345678901234567e-05] * 3
        planes, longerons = json.dumps([{"origin": long, "normal": long}] * 64), json.dumps([{"origin": long, "axis": long, "toward": long}] * 16)
        self.assertEqual((len(planes), len(longerons)), (11264, 4176))
        intent = {"schema": "brokkr.blender.command_intent.v0", "commandId": "t-1", "requestedBy": "test/driver", "action": "brokkr_kitbash.ribs", "object_name": "Pod",
                  "ribs_name": "Ribs", "planes": planes, "longerons": longerons}
        self.assertEqual(at.validate(intent, host)["planes"], planes)
        for field, cap in (("planes", 16000), ("longerons", 8000)):
            with self.assertRaisesRegex(Exception, f"{field} must have at most {cap} characters"):
                at.validate({**intent, field: "[" + " " * cap}, host)

    def test_the_pose_rows_take_scalars_inside_their_bounds(self):
        host = [{**row, "host": "brokkr_kitbash"} for row in self.document["actions"]]
        envelope = {"schema": "brokkr.blender.command_intent.v0", "commandId": "t-1", "requestedBy": "test/driver", "object_name": "Strut"}
        roll = {**envelope, "action": "brokkr_kitbash.roll", "roll": -360}
        aim = {**envelope, "action": "brokkr_kitbash.aim", "axis": "-y", "direction_x": 0, "direction_y": 0.5, "direction_z": -1}
        reach = {**envelope, "action": "brokkr_kitbash.reach", "socket": "end_b", "height": 0.3}
        self.assertEqual(at.validate(roll, host)["roll"], -360)
        self.assertEqual(at.validate(aim, host)["axis"], "-y")
        admitted = at.validate(reach, host)
        self.assertEqual((admitted["direction_x"], admitted["direction_y"], admitted["direction_z"], admitted["height"]), (0, 0, 1, 0.3))
        for bad in ({**roll, "roll": 361}, {k: v for k, v in roll.items() if k != "roll"}, {**aim, "axis": "x"},
                    {k: v for k, v in aim.items() if k != "direction_z"}, {**aim, "roll": 10}, {**reach, "height": 1e4},
                    {**reach, "socket": "end b"}, {k: v for k, v in reach.items() if k != "height"}, {**reach, "direction_z": "up"}):
            with self.assertRaises(at.IntentInvalid, msg=str(bad)):
                at.validate(bad, host)


class OwnershipTests(unittest.TestCase):
    """The negative patterns of the cut: expressions are walked and never run, the bridge stays out, core needs no
    Blender, and schemas/ holds no second statement of the kit format."""
    PACKAGE = (r"\beval\(|\bexec\(|\bcompile\(", r"brokkr_bridge",
               r"\bsolver\s*=\s*[\"']MANIFOLD|\buse_self\s*=\s*False",  # a boolean is Exact with self-intersection, nothing else
               r"hide_render|hide_viewport|display_type",                # a cutter's visibility is setObjectVisibility's
               r"kit_parent_name|kit_parent\b|matrix_world_stored",      # obj.parent has no second owner
               r"SCREW|\"ARRAY\"|spin\(",                                # core makes every vertex: no modifier or bmesh op makes kit geometry
               r"Kit Boolean |operand_type\s*=\s*[\"']OBJECT",           # cutters cut through one collection Boolean per operation, never a modifier each
               r"kit_axis|kit_order|kit_parent_joint")                   # a joint's axis is its parent socket's z and its order the parent tree: neither is stored
    CORE = r"^import bpy|^from bpy|^import bmesh"
    SCHEMAS = r"brokkr\.kit\.v0"

    def sources(self):
        return {p.name: p.read_text(encoding="utf-8") for p in sorted((SURFACE / "brokkr_kitbash").rglob("*")) if p.suffix in (".py", ".json")}

    def test_no_pattern_matches(self):
        self.assertEqual(sorted(self.sources()), ["__init__.py", "brokkr_actions.json", "core.py", "cutters.v0.json", "fittings.v0.json", "frame.v0.json", "mechanical.v0.json", "plate.py", "ram.py", "route.py"])
        for pattern in self.PACKAGE:
            for name, text in self.sources().items():
                if pattern is self.PACKAGE[2] and name == "__init__.py":
                    continue
                self.assertIsNone(re.search(pattern, text), f"{pattern} in {name}")
        # one Manifold Boolean in the package: the rib hole cut inside ribs, on shells ribs built closed and apart; a target's live Booleans stay Exact with self-intersection
        source = self.sources()["__init__.py"]
        self.assertEqual(re.findall(self.PACKAGE[2], source), ['solver = "MANIFOLD'])
        self.assertIn('modifier.solver = "MANIFOLD"', source.split("class BROKKR_KITBASH_OT_ribs(")[1].split("class BROKKR_KITBASH_OT_")[0])
        self.assertIn('"COLLECTION", "EXACT", True', source.split("def operation_collection(")[1].split("\n\n\n")[0])
        self.assertIsNone(re.search(self.CORE, self.sources()["core.py"], re.M))
        # plate.py is core's kind: no Blender, no experiment module, and no random source but a seeded one
        self.assertIsNone(re.search(self.CORE, self.sources()["plate.py"], re.M))
        self.assertIsNone(re.search(r"Random\(\)|^\s*(import|from)\s+(massing|mechlib|surface|mathutils)", self.sources()["plate.py"], re.M))
        schemas = [p for p in (SURFACE.parents[1] / "schemas").rglob("*") if p.is_file()]
        self.assertTrue(schemas)
        for path in schemas:
            self.assertIsNone(re.search(self.SCHEMAS, path.read_text(encoding="utf-8", errors="replace")), path.name)

    def test_a_follower_has_one_writer_and_one_place_it_is_derived(self):
        """The negative patterns of cut kit-follows-2: kit_follows and its driver pointer are written only inside
        write_connections; set_params seats through it, its checks before the mesh is rebuilt; no linkage record is
        stored and no Blender driver or constraint is made; close_loop is called from driven alone."""
        source = self.sources()["__init__.py"]
        writer = source.split("\ndef write_connections(")[1].split("\n\n\n")[0]
        writes = r"\[FOLLOWS(?:_DRIVER)?\] ="
        self.assertEqual(re.findall(writes, source), re.findall(writes, writer))
        self.assertEqual(len(re.findall(writes, writer)), 2)
        for name, text in self.sources().items():
            self.assertIsNone(re.search("kit_" "drive" r"\b", text), name)
        self.assertIsNone(re.search(r"seat\(seated|driver_add\(|constraints\.new\(", source))
        self.assertEqual(source.count("seat("), 6)  # its def, write_connections, and a cutter's, a ribs' and a hose's own frames, and a plate's own frame
        body = source.split("class BROKKR_KITBASH_OT_set_params(")[1].split("class BROKKR_KITBASH_OT_")[0]
        self.assertLess(body.index("write_checks(entries)"), body.index("clear_geometry()"))  # the writer's own checks, the one-driver rule with them (live: 'set_params of the part a two-driver loop closes on')
        self.assertLess(body.index("write_checks(entries)"), body.index("obj[PARAMS] ="))
        self.assertLess(body.index("clear_geometry()"), body.index("write_connections(entries)"))
        self.assertEqual(source.count("core.close_loop("), 1)
        self.assertIn("core.close_loop(", source.split("\ndef driven(")[1].split("\n\n\n")[0])
        self.assertEqual(source.count("write_connections(["), 2)  # write_connection, and follow clearing a statement
        # every entry is checked before one is written (mutant J5, a refusal raised after the writes; F5 is its live twin): the writer's loop runs over the
        # checks' whole answer and raises nothing itself, and the checks write nothing
        self.assertIn("    for child, parent, sockets, socket, parent_socket, roll, slide, kind, record in write_checks(entries):\n        child.parent = parent\n", writer)
        asked = source.split("\ndef write_checks(")[1].split("\n\n\n")[0]
        self.assertIn("    checked = connection_checks(entries)\n    one_driver({child: (parent, kind, record) for child, parent, _, _, _, _, _, kind, record in checked})\n    return checked", asked)
        self.assertNotIn("raise ", writer)
        # the one-driver rule has one owner, asked by write_checks (the one writer, and set_params before its mesh), by detach and by
        # brokkr_parent_refusal (Brokkr's setObjectParent) before any writes, and it writes nothing: no action states its own copy (live: an attach, a
        # clear, widened limits, a pose, a set_params, a detach and a new parent after the loop is stated are each refused)
        rule = source.split("\ndef one_driver(")[1].split("\n\n\n")[0]
        self.assertEqual((source.count("one_driver("), source.count("depend on more than one driver")), (4, 1))
        # which joints are a loop's drivers is read in one place, loop_drivers: the rule refuses by it and the reads tell by it (finding
        # two-driver-loop-reported-nowhere), so a second driver no write made is in a follower's follows row and the joints report's manyDrivers
        # (live: 'a loop given a second driver by hand reads follows.holds false' and 'the joints report lists a loop with a second driver')
        self.assertEqual((source.count("loop_drivers("), source.count("it follows nothing and its joint has travel"), rule.count("loop_drivers(closing, parent, joint)")), (4, 1, 1))
        teller = source.split("\ndef follows_report(")[1].split("\n\n\n")[0]
        self.assertLess(teller.index("loop_drivers(pair[1])"), teller.index("elif others:"))
        self.assertLess(teller.index("elif others:"), teller.index('elif not found["holds"]:'))  # a second driver is told before an open closure: 'pose the driver' is not its remedy
        joints = source.split("class BROKKR_KITBASH_OT_joints(")[1].split("class BROKKR_KITBASH_OT_")[0]
        self.assertIn('report["manyDrivers"].append({"loop": closing.name, "drivers": [driver.name, *(o.name for o in others)]})', joints)
        self.assertIsNone(re.search(r"\.parent\s*=(?!=)|\bseat\(|\w+\[[A-Z_]+\]\s*=(?!=)|\bdel ", source.split("\ndef loop_drivers(")[1].split("\n\n\n")[0]))
        asker = source.split("\ndef brokkr_parent_refusal(")[1].split("\n\n\n")[0]
        self.assertIn("one_driver({obj: (parent, kind,", asker)
        self.assertIsNone(re.search(r"\.parent\s*=(?!=)|\bseat\(|\w+\[\w+\]\s*=(?!=)|\bdel ", asker + asked))
        self.assertIsNone(re.search(r"\.parent\s*=(?!=)|\bseat\(|\w+\[[A-Z_]+\]\s*=(?!=)|\bdel ", rule))
        detach = source.split("class BROKKR_KITBASH_OT_detach(")[1].split("class BROKKR_KITBASH_OT_")[0]
        self.assertLess(detach.index("one_driver("), detach.index("obj.parent = None"))
        self.assertLess(detach.index("one_driver("), detach.index("del obj[key]"))
        checks = source.split("\ndef connection_checks(")[1].split("\n\n\n")[0]
        self.assertIsNone(re.search(r"\.parent\s*=(?!=)|\bseat\(|\w+\[\w+\]\s*=(?!=)|\bdel ", checks))
        self.assertEqual(checks.count("raise Refused("), 1)
        # a hose keeps no roll range of its own (mutant J9, a default range for a pin that states no limits; live it dies in kitbash_hose.py, 'a pin with no limits'): it reads the record's limits and refuses without them
        hose = source.split("class BROKKR_KITBASH_OT_hose(")[1].split("\n\n\n")[0]
        self.assertEqual(re.findall(r"[^\n]*\blimits\s*=(?!=)[^\n]*", hose), ['            limits = joint_record(child)["limits"]  # the roll range the hose is proven over is the pin\'s own: its connection\'s limits'])
        self.assertIn('            if limits is None:\n                raise Refused(f"{child.name!r} on {child.parent.name!r}: the pin the hose crosses states no limits', hose)
        pose = source.split("\ndef pose(")[1].split("\n\n\n")[0]
        self.assertLess(pose.index("if follows is not None and not keeps:"), pose.index("= solve(child"))
        self.assertEqual(source.count("keeps=True"), 1)
        self.assertIn("keeps=True", source.split("class BROKKR_KITBASH_OT_joint(")[1].split("class BROKKR_KITBASH_OT_")[0])

    def test_only_cut_boolean_and_ribs_evaluate_a_modifier_stack(self):
        """An Exact Boolean costs from tenths of a second to seconds: report, attach, detach and set_params read stored
        state only, and cut evaluates its target with the Booleans off."""
        source = self.sources()["__init__.py"]
        self.assertEqual(source.count("evaluated_get("), 1)
        self.assertIn("evaluated_get(", source.split("def evaluated_of(")[1].split("\n\n\n")[0])
        bodies = {body.split("(")[0]: body.split("\n\n\n")[0] for body in source.split("class BROKKR_KITBASH_OT_")[1:]}
        self.assertEqual([name for name, body in bodies.items() if "evaluated_of(" in body], ["boolean", "ribs"])
        self.assertEqual(source.count("evaluated_of("), 6)  # its def, evaluable, boolean, and ribs for the designed surface, for the plate's two faces and for its holes
        self.assertIn("evaluated_of(", source.split("def evaluable(")[1].split("\n\n\n")[0])
        place = source.split("def place_cutters(")[1].split("\n\n\n")[0]  # cut and cut_many place through it: one evaluation, with the Booleans off
        self.assertEqual((place.count("evaluable("), place.count("evaluated_of(")), (1, 0))
        self.assertLess(place.index("modifier.show_viewport = False"), place.index("evaluable("))
        self.assertLess(place.index("evaluable("), place.index("modifier.show_viewport = True"))
        # unevaluable-target: every action that evaluates refuses an object Blender does not evaluate before its first write
        for body, first_write in ((place, "bpy.data.meshes.new("), (bodies["boolean"], ".objects.link("), (bodies["freeze"], "bpy.data.meshes.new_from_object("),
                                  (bodies["ribs"], "show_viewport = False"), (bodies["shell"], "clear_geometry()")):
            self.assertLess(body.index("evaluable("), body.index(first_write))
        self.assertEqual([name for name, body in bodies.items() if "evaluable(" in body], ["boolean", "freeze", "ribs", "shell", "hose"])
        # frozen: thaw evaluates nothing, and every action that writes a mesh or a modifier stack refuses a frozen object before its first write
        for call in ("evaluable(", "evaluated_of(", "to_mesh(", "depsgraph", "view_layer.update"):
            self.assertNotIn(call, bodies["thaw"])
        for body, first_write in ((place, "bpy.data.meshes.new("), (bodies["boolean"], ".objects.link("), (bodies["freeze"], "bpy.data.meshes.new_from_object("),
                                  (bodies["ribs"], "show_viewport = False"), (bodies["shell"], "clear_geometry()"), (bodies["set_params"], "write_mesh("),
                                  (bodies["hose"], "write_mesh("), (bodies["plates"], "clear_geometry()")):
            self.assertLess(body.index("live("), body.index(first_write))
        self.assertEqual(source.count("live("), 10)  # its def, the seven callers above and plates' two: a plate and a fit child
        # the frozen state has one writer: every write of kit_frozen, kit_kept and a fake user is in hold, which swaps the meshes too
        hold = source.split("\ndef hold(")[1].split("\n\n\n")[0]
        writes = r"\[(?:FROZEN|KEPT)\](?:, obj\.data)? =(?!=)|del \w+\[(?:FROZEN|KEPT)\]|use_fake_user = "
        self.assertEqual(re.findall(writes, source), re.findall(writes, hold))
        self.assertEqual(len(re.findall(writes, hold)), 6)
        self.assertEqual(("hold(obj, frozen)" in bodies["freeze"], "hold(obj)" in bodies["thaw"], "obj.data =" in bodies["freeze"] + bodies["thaw"]), (True, True, False))
        self.assertEqual(re.findall(r"handlers\.(\w+)", source.split("SETTLED_ON = ")[1].split("\n")[0]),["depsgraph_update_post", "save_pre"])
        ribs = bodies["ribs"]  # every refusal before the ribs object is written, and the cage's modifiers shown again whatever happened
        self.assertLess(ribs.rindex("raise Refused("), ribs.index("mesh = bpy.data.meshes.new(self.ribs_name)"))
        self.assertLess(ribs.index("finally:"), ribs.index("modifier.show_viewport = True"))
        self.assertLess(ribs.index("modifier.show_viewport = True"), ribs.index("mesh = bpy.data.meshes.new(self.ribs_name)"))
        for body in (place, *(source.split(f"class BROKKR_KITBASH_OT_{name}(")[1].split("class BROKKR_KITBASH_OT_")[0] for name in ("cut", "cut_many"))):
            self.assertNotIn("view_layer.update", body)  # an update after a cutter joins would evaluate the Boolean
            self.assertEqual(body.count("place_cutters("), 0 if body is place else 1)
        shell, count = bodies["shell"].split("    def folded_faces(")  # shell evaluates nothing unless count_folds asks, and then the wall alone: no Boolean runs for it
        shell, alone = shell.split("    def wall_alone(")
        for call in ("evaluated_of(", "to_mesh(", "view_layer.update", "evaluated_get(", "depsgraph"):
            self.assertNotIn(call, shell)
        self.assertEqual((shell.count("evaluable("), shell.count("folded_faces("), shell.count("self.count_folds")), (1, 1, 2))
        self.assertLess(shell.index("if self.count_folds:"), shell.index("with self.wall_alone(obj):"))
        self.assertLess(shell.index("with self.wall_alone(obj):"), shell.index("evaluable("))
        self.assertIn("self.folded_faces(context, obj, subdivided) if self.count_folds else None", shell)
        self.assertLess(count.index("wall_alone(shell):"), count.index("evaluable("))
        self.assertEqual((count.count("evaluable("), count.count("to_mesh("), source.count("folded_faces("), source.count("wall_alone(")), (1, 1, 2, 3))
        self.assertLess(alone.index("finally:"), alone.index("modifier.show_viewport = True"))
        self.assertLess(shell.rindex("raise Refused("), shell.index("clear_geometry()"))  # every refusal before any write
        self.assertLess(shell.index("core.sheet("), shell.index("clear_geometry()"))
        self.assertLess(shell.index("clear_geometry()"), shell.index("bpy.data.meshes.new("))
        self.assertNotIn("objects.remove(", shell)  # a rebuild rewrites the mesh in place: a new object would orphan its cutters and ribs
        self.assertEqual(source.count("to_mesh("), 5)  # boolean's report, in ribs the designed surface, the plate's two faces and the holed webs, and shell's fold count

    def test_only_ribs_writes_kit_ribs(self):
        """kit_ribs is the request a ribs object was derived from: ribs assigns it once and nothing reads it back to
        decide geometry."""
        source = self.sources()["__init__.py"]
        writes = re.findall(r'[^\n]*\[(?:RIBS|"kit_ribs")\]\s*=(?!=)[^\n]*', source)
        self.assertEqual(len(writes), 1)
        self.assertIn(writes[0], source.split("class BROKKR_KITBASH_OT_ribs(")[1].split("class BROKKR_KITBASH_OT_")[0])
        self.assertEqual(len(re.findall(r'\[RIBS\]|\bRIBS\b(?! =)|"kit_ribs"', source)), 2)  # the constant's own line, and that write

    def test_only_shell_writes_kit_shell(self):
        """kit_shell is the request a shell's cage is derived from: shell assigns it once, and elsewhere it is only
        asked for (its presence admits a rebuild); shell alone names its two modifiers and its crease attributes."""
        source = self.sources()["__init__.py"]
        body = source.split("class BROKKR_KITBASH_OT_shell(")[1].split("class BROKKR_KITBASH_OT_")[0]
        writes = re.findall(r'[^\n]*\[(?:SHELL|"kit_shell")\]\s*=(?!=)[^\n]*', source)
        self.assertEqual(len(writes), 1)
        self.assertIn(writes[0], body)
        self.assertEqual(len(re.findall(r'\bSHELL\b|"kit_shell"', source.replace(body, ""))), 2)  # outside shell: the constant's own line, its name and its value
        self.assertEqual(re.findall(r"\[SHELL\]|SHELL not in obj|SHELL in obj", body), ["SHELL not in obj", "[SHELL]"])
        for name in ("SUBSURF", "SOLIDIFY", '"crease_edge"', '"crease_vert"'):
            self.assertEqual(len(re.findall(rf"(?<!['\"])\b{name}\b(?!['\"])" if name[0] != '"' else name, source.replace(body, ""))), 0 if name[0] == '"' else 1, name)
            self.assertIn(name, body)

    def test_only_hose_writes_kit_hose(self):
        """kit_hose is the request a hose was routed from: hose assigns it once, after its last refusal, and outside
        hose it is named only by its constant's line. The path is route.py's, which needs no Blender; every tube is
        core.sweep's: no curve object, no hide flag and no deleted object stand in for either (mutant H11: a write
        before the range's refusal)."""
        source = self.sources()["__init__.py"]
        body = source.split("class BROKKR_KITBASH_OT_hose(")[1].split("class BROKKR_KITBASH_OT_")[0]
        writes = re.findall(r'[^\n]*\[(?:HOSE|"kit_hose")\]\s*=(?!=)[^\n]*', source)
        self.assertEqual(len(writes), 1)
        self.assertIn(writes[0], body)
        self.assertEqual(len(re.findall(r'\bHOSE\b|"kit_hose"', source.replace(body, ""))), 2)  # outside hose: the constant's own line, its name and its value
        self.assertEqual(re.findall(r"\[HOSE\]|HOSE not in hose|HOSE in \w+", body), ["HOSE not in hose", "[HOSE]"])
        work = body.split("    @staticmethod")[0]
        first = min(work.index(write) for write in ("clear_geometry()", "bpy.data.meshes.new(", "write_mesh(", ".parent =", "[HOSE] ="))
        self.assertLess(work.rindex("raise Refused("), first)  # every refusal before any write
        for call in ("self.seed(", "self.routed(", "route.leaves(", "self.built(", "self.trees(", "self.crossed(", "self.rows()", "self.frame("):
            self.assertLess(work.rindex(call), first, call)
        for write in ("clear_geometry()", "bpy.data.meshes.new(", "write_mesh(", ".parent =", "[HOSE] ="):  # what work calls to seed, refine and shape a route writes nothing
            self.assertEqual(body.count(write), work.count(write), write)
        for owner, call in (("seed", "route.leg("), ("routed", "route.relax("), ("routed", "self.shaped(")):
            self.assertIn(call, body.split(f"    def {owner}(")[1].split("\n    def ")[0], call)
        shaped = body.split("    def shaped(")[1].split("    def built(")[0]
        self.assertLess(shaped.index("route.fillet("), shaped.index("route.verify("))
        self.assertLess(shaped.index("route.verify("), shaped.index("route.passes("))
        self.assertEqual((body.count("route.fillet("), body.count("route.verify("), body.count("route.passes("), body.count("route.leg(")), (1, 1, 1, 1))  # every leg and both sags through one path
        for pattern in (r"bevel_depth|curves\.new|\"CURVE\"", r"objects\.remove|meshes\.remove|to_mesh\(", r"scene\.frame_set|view_layer\.update|write_connection\(|\[ROLL\]"):
            self.assertIsNone(re.search(pattern, body), pattern)  # no curve object, nothing deleted or baked, and no part posed to measure a roll
        self.assertIsNone(re.search(r"bevel_depth|curves\.new|\"CURVE\"", source))
        self.assertIsNone(re.search(r"^import bpy|^from bpy|^import bmesh|mathutils", self.sources()["route.py"], re.M))
        self.assertEqual(len(re.findall(r"core\.sweep\(", body)), 5)  # a hose, two collars, a strap and a pad
        self.assertIsNone(re.search(r"def sweep|sweep\(", self.sources()["route.py"]))  # route.py sweeps nothing

    def test_the_hose_row_takes_its_bounds(self):
        host = [{**row, "host": "brokkr_kitbash"} for row in json.loads((SURFACE / "brokkr_kitbash" / "brokkr_actions.json").read_text(encoding="utf-8"))["actions"]]
        hose = {"schema": "brokkr.blender.command_intent.v0", "commandId": "t-1", "requestedBy": "test/driver", "action": "brokkr_kitbash.hose", "object_name": "Hose",
                "start": "Ram:port_cap", "end": "Feed"}
        admitted = at.validate(hose, host)
        self.assertEqual([admitted[k] for k in ("count", "radius", "spread", "clearance", "bend", "step", "sag", "clamps", "joint")], [1, 0.01, 0, 0.01, 4, 0.02, 1, "[]", ""])
        at.validate({**hose, "count": 8, "radius": 0.003, "step": 0.005, "sag": 0, "joint": '{"socket": "Shin:end_a_back", "standoff": 0.05, "range": [-120, 10]}'}, host)
        for bad in ({**hose, "count": 9}, {**hose, "count": 1.5}, {**hose, "radius": 0.002}, {**hose, "step": 0.004}, {**hose, "bend": 0.5}, {**hose, "sag": 9}, {**hose, "clamps": ""},
                    {**hose, "clamps": "[" + " " * 4000}, {**hose, "joint": "{" + " " * 4000}, {k: v for k, v in hose.items() if k != "end"}, {**hose, "start": ""}, {**hose, "object_name": "x" * 64},
                    {**hose, "range": [0, 1]}):
            with self.assertRaises(at.IntentInvalid, msg=str(bad)[:200]):
                at.validate(bad, host)

    def test_only_write_connection_writes_the_roll(self):
        """one-writer. kit_roll is the one statement of a connection's roll, and write_connection its one writer: attach
        and pose (roll, aim, reach, slide and joint) call it; set_params and the reports read the roll and never write
        it back. Mutant R7 (attach keeps its own inline write beside write_connection). The joint record (kit_slide,
        kit_min, kit_max, kit_mechanism, kit_compliance) is written there too and nowhere else: its names are read by
        link and joint_record, cleared by detach, and no other function names them; the hose keeps no roll range of
        its own, and no DOF kind is read from a socket type's name."""
        source = self.sources()["__init__.py"]
        writes = re.findall(r'[^\n]*(?:\[ROLL\]|\["kit_roll"\])\s*=(?!=)[^\n]*', source)
        self.assertEqual(writes, ["        child[SOCKET], child[PARENT_SOCKET], child[ROLL] = socket, parent_socket, roll"])
        writer = source.split("def write_connections(")[1].split("\n\n\n")[0]
        self.assertIn(writes[0], writer)
        record = r"SLIDE|LIMIT_MIN|LIMIT_MAX|MECHANISM|COMPLIANCE|RECORD"
        written = rf'\[(?:{record})\](?:, \w+\[\w+\])*\s*=(?!=)|\["kit_(?:slide|min|max|mechanism|compliance)"\]'
        self.assertIsNone(re.search(written, source))
        self.assertEqual(re.findall(r"[^\n]*\[key\] = [^\n]*", source), ["                child[key] = value"])
        self.assertIn("                child[key] = value", writer)
        named = [body.split("(")[0] for body in re.split(r"\n(?:def|class) ", source)[1:] if re.search(rf"\b(?:{record})\b", body)]
        self.assertEqual(named, ["link", "joint_record", "mated", "write_connections", "BROKKR_KITBASH_OT_detach"])
        for text in ("child[SLIDE] = slide", "obj[LIMIT_MIN], obj[LIMIT_MAX] = limits", 'obj["kit_compliance"] = text'):
            self.assertIsNotNone(re.search(written, text))
        self.assertNotIn('"range"', source)
        self.assertNotIn('"pivot"', source)
        bodies = {body.split("(")[0]: body.split("\n\n\n")[0] for body in source.split("class BROKKR_KITBASH_OT_")[1:]}
        callers = [name for name, body in bodies.items() if "write_connection(" in body]
        self.assertEqual((callers, source.count("write_connection(")), (["attach"], 2))  # its def, which is write_connections for one, and attach
        callers = [name for name, body in bodies.items() if "write_connections(" in body]
        self.assertEqual((callers, source.count("write_connections("), source.split("def pose(")[1].split("\n\n\n")[0].count("write_connections(entries)")),
                         (["set_params", "follow"], 6, 1))  # its def, write_connection, set_params, pose, and follow stating and clearing
        for name in ("roll", "aim", "reach", "slide", "joint"):
            self.assertEqual((bodies[name].count("pose(context, self.object_name, "), bool(re.search(r"\.parent\s*=(?!=)|\bseat\(|matrix_basis", bodies[name]))), (1, False), name)
        self.assertIsNone(re.search(r"\.parent\s*=(?!=)|\bseat\(|matrix_basis", bodies["attach"]))

    def test_no_roll_is_searched(self):
        """A roll is solved, never scanned: no loop in the package steps a roll."""
        for name in ("__init__.py", "core.py"):
            self.assertIsNone(re.search(r"for [^\n]* in range\([^\n]*\):\s*\n[^\n]*roll", self.sources()[name]), name)
        self.assertIsNotNone(re.search(r"for [^\n]* in range\([^\n]*\):\s*\n[^\n]*roll", "for k in range(72):\n    reroll(child, k * 5)"))

    def test_only_close_writes_a_closure(self):
        """A closure is the closing part's three properties: close assigns them, detach deletes them, nothing else does
        either, and close assigns nothing that places a part (mutant J4: close seats the part)."""
        source = self.sources()["__init__.py"]
        bodies = {body.split("(")[0]: body for body in source.split("class BROKKR_KITBASH_OT_")[1:]}
        keys = r"(?:CLOSE|CLOSE_TO|CLOSE_TO_SOCKET|\"kit_close_\w+\")"
        assigned = re.findall(rf"[^\n]*\[{keys}\][^\n=]*=(?!=)[^\n]*", source)
        self.assertEqual(assigned, ["        obj[CLOSE], obj[CLOSE_TO], obj[CLOSE_TO_SOCKET] = self.socket, other, self.other_socket"])
        self.assertIn(assigned[0], bodies["close"])
        deleted = re.findall(r"[^\n]*\(SOCKET, PARENT_SOCKET, ROLL, \*RECORD, CLOSE, CLOSE_TO, CLOSE_TO_SOCKET\)[^\n]*\n[^\n]*\n\s*del obj\[key\]", source)
        self.assertEqual((len(deleted), source.count("del obj["), "del obj[key]" in bodies["detach"]), (1, 2, True))  # detach's keys, and hold's kit_frozen; mutant J10 (detach's keys without kit_min) dies on the first, and live in kitbash_pose.py, 'detach leaves none of the eight connection keys'
        record = re.search(r"^RECORD = \((.*)\)$", source, re.M).group(1).split(", ")
        self.assertEqual(record, ["SLIDE", "LIMIT_MIN", "LIMIT_MAX", "MECHANISM", "COMPLIANCE", "FOLLOWS", "FOLLOWS_DRIVER"])  # the whole joint record: what detach clears
        self.assertEqual(source.count("CLOSE_TO]"), 1)  # the one subscript write above; every read goes through .get
        placing = r"matrix_basis|matrix_world\s*=(?!=)|matrix_parent_inverse|\.parent\s*=(?!=)|\bseat\(|\.location|\.rotation"
        self.assertIsNone(re.search(placing, bodies["close"]))
        for text in ("child.matrix_basis = basis", "obj.matrix_world = world", "obj.parent = other", "seat(obj, basis)"):
            self.assertIsNotNone(re.search(placing, text))
        self.assertIsNotNone(re.search(placing, source.split("def write_connections(")[1].split("\n\n\n")[0]))

    def test_the_patterns_bite(self):
        planted = ("value = eval(text)", "from brokkr_bridge import x", 'modifier.solver = "MANIFOLD"', "cutter.hide_render = True", 'obj["kit_parent"] = parent.name',
                   'obj.modifiers.new("Turn", "SCREW")', 'modifier.operand_type = "OBJECT"', 'child["kit_axis"] = list(axis)')
        self.assertIsNotNone(re.search(self.PACKAGE[6], 'obj.modifiers.new("Kit Boolean " + cutter.name, "BOOLEAN")'))
        for text in ('obj.modifiers.new("Bolts", "ARRAY")', "bmesh.ops.spin(bm, geom=geom)"):
            self.assertIsNotNone(re.search(self.PACKAGE[5], text))
        self.assertEqual(len(planted), len(self.PACKAGE))
        for pattern, text in zip(self.PACKAGE, planted):
            self.assertIsNotNone(re.search(pattern, text))
        for text in ("modifier.use_self = False", "cutter.display_type = 'WIRE'", "obj.hide_viewport = True", 'KEY = "kit_parent_name"'):
            self.assertTrue(any(re.search(pattern, text) for pattern in self.PACKAGE[2:]), text)
        self.assertIsNone(re.search(self.PACKAGE[4], 'PARENT_SOCKET = "kit_parent_socket"'))
        for planted in ("exec(text)", "code = compile(text, 'kit', 'eval')", "KIT = re.compile('x')"):
            self.assertIsNotNone(re.search(self.PACKAGE[0], planted))
        for planted in ("import bpy", "x = 1\nfrom bpy import props", "import bmesh"):
            self.assertIsNotNone(re.search(self.CORE, planted, re.M))
        self.assertIsNotNone(re.search(self.SCHEMAS, '{"const": "brokkr.kit.v0"}'))


if __name__ == "__main__":
    unittest.main()
