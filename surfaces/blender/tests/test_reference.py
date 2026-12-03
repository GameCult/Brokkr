"""Reference camera tests. No Blender: brokkr_reference/core.py on seeded points drawn through known cameras, and
the host action file against Brokkr's own checker.

Run: python3 -m unittest discover -s surfaces/blender/tests -v     (needs numpy; skipped without it)
The operator and a camera stood in a scene are exercised in a real Blender by tests/live/reference.py.

Bounds follow lodur:ruling:deterministic-bound-margin: a reading here is the same on every run, so a bound a mutant
claims sits at the geometric mean of the shipped reading and that mutant's, and says both. The other numbers are
tolerances round a known truth that no mutant claims. The mutants, each run once on a scratch copy:
  M1 plain squares for the pseudo-Huber loss            test_one_point_60_px_off_does_not_turn_the_camera
  M2 auto chooses by in-sample rms                      test_auto_takes_the_model_that_predicts_left_out_points
  M3 the lens walk restarts from the grid               test_the_band_is_walked_from_the_last_solve
  M4 no bound on the focal length                       SolveTests.setUpClass (OverflowError), before test_long_lenses_stay_finite_and_inside_the_range
  M5 shift_y's sign flipped in blender()                test_blender_params_draw_the_same_pixels
  M6 the turned group is not turned                     test_a_turned_torso_is_recovered_as_twist
  M7 square holds the yaw along y only                  test_square_solves_elevations_along_both_axes
  M13 the walk stops after 20 steps each way            test_a_wide_band_is_walked_to_its_end
  G10, G01 core.EXACT ten times looser, ten tighter     test_the_exact_gates_sit_at_a_billionth_of_the_marks_extent
  PL1, PL3, PL4, PL5 the band and lens_determined       test_a_plane_tilted_from_square_on_never_reports_a_lens_it_does_not_decide
"""
from __future__ import annotations

import importlib.util
import json
import math
import re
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

if np is not None:
    spec = importlib.util.spec_from_file_location("brokkr_reference_core", SURFACE / "brokkr_reference" / "core.py")
    core = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(core)

BOX = [100.0, 50.0, 1100.0, 800.0]
NAMES = [f"p{i}" for i in range(13)]


def cloud():
    """Thirteen points in a box 3 m wide, 5 m long and 2 m tall."""
    return np.random.default_rng(3).uniform([-1.5, -2.5, 0.0], [1.5, 2.5, 2.0], (13, 3))


def camera(points, azimuth, elevation, lens, centre=None):
    """A camera `lens` mm long looking at the points' middle from far enough off that they fill most of the box."""
    f = lens * (BOX[2] - BOX[0]) / 36.0
    a, e = math.radians(azimuth), math.radians(elevation)
    off = 1.3 * np.ptp(points, axis=0).max() * f / (BOX[2] - BOX[0])
    C = points.mean(0) + off * np.array([-math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)])
    return {"C": C, "R": core._rotation(a + math.pi, -e, 0.0), "f": f, "c": centre or [(BOX[0] + BOX[2]) / 2, (BOX[1] + BOX[3]) / 2], "box": BOX}


def marks(cam, points, noise=1.0, build=0.0, drawn=None):
    """(world, pixels): the points as a build has them (`build` metres of error) and as the image draws them."""
    r = np.random.default_rng(5)
    P = core.project(cam, points if drawn is None else drawn) + r.normal(0, noise, (len(points), 2))
    W = points + r.normal(0, build, points.shape) if build else points
    return dict(zip(NAMES, W.tolist())), dict(zip(NAMES, P.tolist()))


def place_error(solved, cam):
    return float(np.linalg.norm(np.array(solved["C"]) - cam["C"]))


@unittest.skipIf(np is None, "numpy")
class SolveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.points = cloud()
        cls.oblique = camera(cls.points, 35, 20, 50)
        cls.world, cls.pixels = marks(cls.oblique, cls.points)
        cls.auto = core.solve(cls.world, cls.pixels, BOX)

    def test_an_oblique_50_mm_view_is_recovered(self):
        """recovers-oblique: 1 px of marking noise on 13 points. Read 50.22 mm, 0.031 m, 34.99 and 20.08 degrees, rms 1.17."""
        s = self.auto
        self.assertAlmostEqual(s["lens"], 50.0, delta=1.0)
        self.assertLess(place_error(s, self.oblique), 0.1)
        self.assertAlmostEqual(s["azimuth"], 35.0, delta=0.3)
        self.assertAlmostEqual(s["elevation"], 20.0, delta=0.3)
        self.assertTrue(0.8 < s["rms"] < 1.6, s["rms"])
        self.assertEqual(s["lens_at_bound"], None)
        self.assertEqual(sorted(s["residuals"]), sorted(NAMES))
        self.assertEqual(json.loads(json.dumps(s)), s)

    def test_one_point_60_px_off_does_not_turn_the_camera(self):
        """M1. Azimuth off by 0.262 degrees shipped, 1.186 with plain squares: bound 0.557. Place off by 0.0411 m
        shipped, 0.1401: bound 0.0759. Median miss 1.43 px shipped, 2.82: bound 2.01."""
        pixels = dict(self.pixels, p4=[self.pixels["p4"][0] + 60, self.pixels["p4"][1]])
        s = core.solve(self.world, pixels, BOX, model="upright")
        self.assertLess(abs(s["azimuth"] - 35.0), 0.557)
        self.assertLess(place_error(s, self.oblique), 0.0759)
        self.assertLess(s["median"], 2.01)
        self.assertEqual(s["worst"][0], "p4")

    def test_auto_takes_the_model_that_predicts_left_out_points(self):
        """M2: on a centred view the free model fits the marks closest (rms 1.10 against upright's 1.17) and predicts
        a left-out one worst (1.95 against 1.49); on a view cropped off-centre it is the only one that predicts."""
        self.assertEqual(self.auto["model"], "upright")
        tried = self.auto["tried"]
        self.assertLess(tried["free"]["rms"], tried["upright"]["rms"])
        self.assertLess(tried["upright"]["left_out"], tried["free"]["left_out"])
        cropped = camera(self.points, 35, 20, 50, centre=[640.0, 400.0])
        s = core.solve(*marks(cropped, self.points), BOX)
        self.assertEqual(s["model"], "free")
        self.assertAlmostEqual(s["c"][0], 640.0, delta=5.0)

    def test_the_band_is_an_equal_error_band(self):
        """band-is-equal-error: a build 4 cm off. Every lens inside the band refits within BAND of the best rms; the
        band's ends are the first lenses that do not (PL4, a band that stops at the last lens that fits, has ends
        that fit)."""
        world, pixels = marks(self.oblique, self.points, build=0.04)
        s = core.solve(world, pixels, BOX, model="upright")
        low, high = s["lens_band"]
        self.assertLess(low, s["lens"] * 0.95)
        self.assertGreater(high, s["lens"] * 1.05)
        for lens in (low * math.exp(core.STEP), math.sqrt(low * s["lens"]), math.sqrt(high * s["lens"]), high * math.exp(-core.STEP)):
            self.assertLessEqual(core.solve(world, pixels, BOX, model="upright", lens=lens)["rms"], core.BAND * s["rms"] + 1e-6, lens)
        for lens in (low, high):
            self.assertGreater(core.solve(world, pixels, BOX, model="upright", lens=lens)["rms"], core.BAND * s["rms"], lens)
        held = core.solve(world, pixels, BOX, model="upright", lens=low)
        self.assertEqual((held["lens"], held["lens_band"], held["lens_at_bound"], held["lens_determined"]), (low, [low, low], None, None))

    def test_the_band_is_walked_from_the_last_solve(self):
        """M3: each step of the walk is one solve started at the one before; restarting from the grid costs 16 per
        step. lm calls: 34 shipped (16 starts, 13 left-out solves, 3 lenses inside the band and one past each end),
        109 restarted, separation 3.2: bound 61."""
        world, pixels = marks(self.oblique, self.points, build=0.04)
        calls, lm = [0], core.lm

        def counted(*args, **kwargs):
            calls[0] += 1
            return lm(*args, **kwargs)
        core.lm = counted
        try:
            s = core.solve(world, pixels, BOX, model="upright")
        finally:
            core.lm = lm
        self.assertGreater(s["lens_band"][1] / s["lens_band"][0], math.exp(2.5 * core.STEP))  # a band of steps to walk
        self.assertLess(calls[0], 61)

    def test_a_wide_band_is_walked_to_its_end(self):
        """M13: a 135 mm view of a build 8 cm off cannot tell 72 mm from the bound, 32 steps above its best lens
        (159.3 mm). The band's long end is 4000 mm shipped and 1177 (the best times e^2) when the walk stops after
        20 steps, separation 3.4: bound 2170."""
        s = core.solve(*marks(camera(self.points, 35, 20, 135), self.points, build=0.08), BOX, model="upright")
        self.assertGreater(s["lens_band"][1], 2170)
        self.assertEqual((s["lens_band"][1], s["lens_at_bound"]), (core.LENS_MM[1], None))  # the band reaches the bound; the best lens does not

    def test_long_lenses_stay_finite_and_inside_the_range(self):
        """long-lens-bounded, M4: with no bound the 400 mm view on a build 4 cm off runs log f to OverflowError and
        the orthographic one reads 20208 mm; so does one start of the oblique solve in setUpClass, which is where
        the mutant run died (every test of this class with it)."""
        for lens in (135, 400):
            cam = camera(self.points, 35, 20, lens)
            for build in (0.0, 0.04):
                s = core.solve(*marks(cam, self.points, build=build), BOX, model="upright")
                low, high = s["lens_band"]
                self.assertTrue(core.LENS_MM[0] <= low <= s["lens"] <= high <= core.LENS_MM[1], (lens, build, s["lens"], s["lens_band"]))
                self.assertTrue(low <= lens <= high or build == 0.0, (lens, build, s["lens_band"]))
                self.assertTrue(all(math.isfinite(v) for v in s["C"]))
                self.assertEqual(s["lens_at_bound"], "long" if s["lens"] == core.LENS_MM[1] else None)
        far = camera(self.points, 35, 20, 1e5)  # orthographic to any marking
        s = core.solve(*marks(far, self.points, noise=0.0), BOX, model="upright")
        self.assertEqual((s["lens"], s["lens_at_bound"], s["lens_band"][1]), (core.LENS_MM[1], "long", core.LENS_MM[1]))
        self.assertLess(s["rms"], 1.0)
        self.assertAlmostEqual(s["azimuth"], 35.0, delta=0.3)

    def test_a_turned_torso_is_recovered_as_twist(self):
        """torso-turn, M6: five points drawn turned 12 degrees about a pivot. Twist off by 0.05 degrees shipped and
        by 12 untwisted: bound 0.77. rms 1.16 px shipped, 23.5: bound 5.2."""
        turned, pivot = NAMES[:5], (0.2, -0.3)
        drawn = core._turned(self.points, np.array([n in turned for n in NAMES]), math.radians(12), pivot)
        world, pixels = marks(self.oblique, self.points, drawn=drawn)
        s = core.solve(world, pixels, BOX, model="upright", turned=turned, pivot=pivot)
        self.assertLess(abs(s["twist"] - 12.0), 0.77)
        self.assertLess(s["rms"], 5.2)

    def test_square_solves_elevations_along_both_axes(self):
        """square-quarter-turns, M7: a rear elevation (the camera behind, looking along +y) and a side elevation
        (looking along x) at 300 mm. The side view's rms is 1.19 px shipped and 193.9 with the yaw held to y only:
        bound 15.2."""
        for azimuth in (180, 90):
            cam = camera(self.points, azimuth, 0, 300)
            s = core.solve(*marks(cam, self.points), BOX, model="square")
            self.assertLess(s["rms"], 15.2, azimuth)
            self.assertAlmostEqual(abs(s["azimuth"]), azimuth, delta=0.05)
            look = -np.array(s["R"][2])
            self.assertLess(min(abs(look[0]), abs(look[1])), 1e-9)  # straight along a world axis

    def test_refusals_name_their_cause(self):
        """refusals"""
        few = {k: self.pixels[k] for k in NAMES[:5]}
        cases = (((self.world, few, BOX), {}, "5 points"), ((dict(self.world, p3=[0.0, float("nan"), 1.0]), self.pixels, BOX), {}, "'p3'"),
                 ((self.world, self.pixels, [100, 50, 100, 800]), {}, "no width"), ((self.world, self.pixels, [100, 50, 1100, 50]), {}, "no height"),
                 ((self.world, self.pixels, BOX), {"model": "x"}, "unknown model 'x'"), ((self.world, self.pixels, BOX), {"lens": 5000.0}, "5000"))
        for args, kwargs, said in cases:
            with self.assertRaises(core.ReferenceFitError) as caught:
                core.solve(*args, **kwargs)
            self.assertIn(said, str(caught.exception))
        self.assertTrue(issubclass(core.ReferenceFitError, ValueError))

    def test_marks_that_decide_no_camera_are_refused(self):
        """refusals: marks with no extent or in a line and a plane asked for its centre are refused by which they
        are before any solve (one pixel for every name was a bare ValueError, one world point a record of NaN)."""
        solved, lm = [], core.lm
        core.lm = lambda *args, **kwargs: solved.append(1) or lm(*args, **kwargs)
        self.addCleanup(setattr, core, "lm", lm)
        plane = np.c_[self.points[:, :2], np.zeros(13)]
        in_plane = dict(zip(NAMES, plane.tolist())), dict(zip(NAMES, core.project(self.oblique, plane).tolist()))
        square_on = in_plane[0], dict(zip(NAMES, core.project(camera(plane, 35, 90, 50), plane).tolist()))
        line = dict(zip(NAMES, np.outer(np.arange(13.0), [1.0, 2.0, 0.5]).tolist()))
        cases = (((self.world, {k: [500.0, 400.0] for k in NAMES}), {}, "1 different pixels"),
                 (({k: [1.0, 2.0, 3.0] for k in NAMES}, self.pixels), {}, "1 different world points"),
                 ((self.world, {**self.pixels, **{k: self.pixels["p0"] for k in NAMES[:9]}}), {}, "5 different pixels are marked; six are needed ('p0' and 'p1'"),
                 ((self.world, {k: [100.0 + 10 * i, 200.0 + 5 * i] for i, k in enumerate(NAMES)}), {}, "pixels lie on one line"),
                 ((line, self.pixels), {}, "world points lie on one line"),
                 (in_plane, {"model": "free"}, "one plane, which does not decide the centre"), (in_plane, {"model": "free", "lens": 50.0}, "does not decide the centre"))
        for args, kwargs, said in cases:
            with self.assertRaises(core.ReferenceFitError) as caught:
                core.solve(*args, BOX, **kwargs)
            self.assertIn(said, str(caught.exception))
        self.assertEqual(solved, [])
        held = core.solve(*square_on, BOX, model="upright", lens=50.0)  # with the lens held a plane decides the rest, square-on too
        self.assertLess(held["rms"], 1e-3)
        self.assertAlmostEqual(held["elevation"], 90.0, delta=0.01)
        self.assertAlmostEqual(held["plane"], 0.0, delta=0.01)
        self.assertNotIn("NaN", json.dumps(held))

    def test_a_plane_seen_obliquely_decides_the_lens_and_says_it_is_a_plane(self):
        """plane-honest: world points in one plane are solved, not refused: the plane's foreshortening decides the
        lens (Zhang's calibration from a plane), "plane" says how far from square-on the view is, and auto leaves
        the free model untried, since a plane never decides the centre."""
        plane = np.c_[self.points[:, :2], np.zeros(13)]
        world = dict(zip(NAMES, plane.tolist()))
        solved = core.solve(world, dict(zip(NAMES, core.project(self.oblique, plane).tolist())), BOX)
        self.assertAlmostEqual(solved["lens"], 50.0, delta=0.01)
        self.assertAlmostEqual(solved["plane"], 70.0, delta=0.01)
        self.assertEqual(sorted(solved["tried"]), ["rolled", "upright"])
        self.assertLess(place_error(solved, self.oblique), 1e-3)
        self.assertEqual((solved["planarity"], solved["lens_determined"]), (0.0, True))
        self.assertIsNone(self.auto["plane"])
        self.assertGreater(self.auto["planarity"], core.PLANAR)
        self.assertIs(self.auto["lens_determined"], True)

    def test_a_plane_tilted_from_square_on_never_reports_a_lens_it_does_not_decide(self):
        """plane-sweep: a plane of thirteen marks seen through a 50 mm lens from square-on to 30 degrees off it,
        each mark a pixel off (a second seed at 0 and 3 degrees), and from square-on and a hair off it with exact marks. At every tilt the
        band holds 50 mm; where the lens is called determined the headline is within a quarter of 50 mm, and it is
        never called determined within 3 degrees of square-on, where the headlines read 4 to 4000 mm; from 15
        degrees on it is. Truth tolerances, no bound a mutant claims by a reading; the mutants die by which
        assertion: PL1 (a band open at one end stays closed at the other) at square-on, seed 0, band [309, 4000];
        PL3 (no FINE floor under the band's error) on the exact marks square-on, band [192, 2855]; PL4 (the band
        stops at the last lens that fits) at 6 degrees, band [51, 69];
        PL5 (DECIDED 10) at 3 degrees, seed 0, 90 mm called determined."""
        plane = np.c_[self.points[:, :2], np.zeros(13)]
        world = dict(zip(NAMES, plane.tolist()))
        cases = [(tilt, 1.0, 0) for tilt in (0.0, 3.0, 6.0, 10.0, 15.0, 20.0, 30.0)] + [(0.0, 1.0, 1), (3.0, 1.0, 1), (0.0, 0.0, 0), (1e-5, 0.0, 0)]
        for tilt, noise, seed in cases:
            drawn = core.project(camera(plane, 35, 90.0 - tilt, 50), plane) + np.random.default_rng(seed).normal(0, noise, (13, 2))
            s = core.solve(world, dict(zip(NAMES, drawn.tolist())), BOX)
            said = f"tilt {tilt:g}, noise {noise:g}, seed {seed}: lens {s['lens']:.0f}, band {s['lens_band']}, determined {s['lens_determined']}"
            self.assertTrue(s["lens_band"][0] <= 50.0 <= s["lens_band"][1], said)
            self.assertNotIn("NaN", json.dumps(s))
            if s["lens_determined"]:
                self.assertAlmostEqual(math.log(s["lens"] / 50.0), 0.0, delta=math.log(1.25), msg=said)
                self.assertAlmostEqual(s["plane"], tilt, delta=3.0, msg=said)
            if tilt <= 3.0:
                self.assertIs(s["lens_determined"], False, said)
            if tilt < 1.0:
                self.assertEqual(s["lens_band"], list(core.LENS_MM), said)
            if tilt >= 15.0:
                self.assertIs(s["lens_determined"], True, said)

    def test_determined_and_planar_sit_between_readings_either_side(self):
        """lens_determined's two thresholds, each between two readings (lodur:ruling:deterministic-bound-margin).
        DECIDED: a band spans a whole number of STEPs, so the readings are discrete. Marks with depth seen through
        85 mm, 3 px off, read a band of four steps, 1.4918 times, the widest of 48 such solves, and are called
        determined; the same marks 5 px off read five steps, 1.6487, and are not. DECIDED 1.57 is the geometric
        mean, 1.05 from each: the readings are one step apart, 1.105, under the ruling's 1.2, and no nearer pair
        exists: an exception to the ruling, recorded at core.DECIDED (a band moved one step by a host fails the span
        assertion here, loudly). Mutants DECIDED 1.4 and 1.7 die here by which call flips; 2.5 too; 1.5 and 1.6 are
        unclaimed, inside the step. PLANAR: a panel with relief (planarity 0.041) seen square-on through 85 mm,
        3 px off, reads a band open at 4000 mm and so is reported open at both ends; marks with depth read 0.36.
        PLANAR 0.12 is the geometric mean, 2.9 from each: PLANAR 0.03 leaves the panel's band at [84.4, 4000] and
        dies here, as 0.001 and 0.008 do on the flatter panel (0.009); PLANAR 1.0 dies at the oblique view.
        Unclaimed: PLANAR 0.3, which differs from shipped in none of 192 solves of panels 0.009 to 0.277 thick."""
        for noise, span, determined in ((3.0, 1.4918, True), (5.0, 1.6487, False)):
            drawn = core.project(camera(self.points, 35, 20, 85), self.points) + np.random.default_rng(3).normal(0, noise, (13, 2))
            s = core.solve(dict(zip(NAMES, self.points.tolist())), dict(zip(NAMES, drawn.tolist())), BOX)
            self.assertAlmostEqual(s["lens_band"][1] / s["lens_band"][0], span, delta=1e-3)
            self.assertIs(s["lens_determined"], determined)
            self.assertAlmostEqual(s["planarity"], 0.3615, delta=1e-3)
        relief = np.random.default_rng(77).uniform(-1, 1, 13)
        for depth, lens, noise, planarity in ((0.01, 50, 1.0, 0.009), (0.045, 85, 3.0, 0.041)):
            panel = np.c_[self.points[:, :2], relief / np.ptp(relief) * depth * np.ptp(self.points[:, :2], axis=0).max()]
            drawn = core.project(camera(panel, 35, 90.0, lens), panel) + np.random.default_rng(0).normal(0, noise, (13, 2))
            s = core.solve(dict(zip(NAMES, panel.tolist())), dict(zip(NAMES, drawn.tolist())), BOX)
            self.assertAlmostEqual(s["planarity"], planarity, delta=5e-4)
            self.assertEqual((s["lens_band"], s["lens_determined"]), (list(core.LENS_MM), False))

    def test_the_exact_gates_sit_at_a_billionth_of_the_marks_extent(self):
        """exact-gate: each of _decidable's three tests reads a ratio (the marks' thinnest extent over their
        widest) against core.EXACT, 1e-9. Marks at 3.16e-10 are refused
        and marks at 3.16e-9 pass: the geometric means of the shipped gate with a gate ten times tighter and ten
        times looser, the least mutants claimed (separation 3.16 each side)."""
        r = np.random.default_rng(7)
        bump = r.normal(0, 1, 13)
        plane = np.c_[self.points[:, :2], np.zeros(13)]
        line = np.outer(np.linspace(-2, 2, 13), [1.0, 2.0, 0.5])
        across = np.cross([1.0, 2.0, 0.5], [0.0, 0.0, 1.0])
        flat_px, slope = np.c_[np.linspace(200, 900, 13), np.linspace(300, 500, 13)], np.array([-200.0, 700.0])
        thin = lambda A: (lambda s: s[-1] / s[0])(np.linalg.svd(A - A.mean(0), compute_uv=False))  # noqa: E731
        sites = (("pixels lie on one line", lambda t: (self.points, flat_px + t * np.outer(bump, slope)), lambda W, P: thin(P), {}),
                 ("world points lie on one line", lambda t: (line + t * np.outer(bump, across), np.array(list(self.pixels.values()))), lambda W, P: (lambda s: s[1] / s[0])(np.linalg.svd(W - W.mean(0), compute_uv=False)), {}),
                 ("does not decide the centre", lambda t: (plane + t * np.outer(bump, [0.0, 0.0, 1.0]), np.array(list(self.pixels.values()))), lambda W, P: thin(W), {"model": "free"}))
        for said, make, reading, how in sites:
            unit = reading(*make(1e-6)) / 1e-6  # the reading is the offset's size times this, the offset being small
            for at, refused in ((3.16e-10, True), (3.16e-9, False)):
                W, P = make(at / unit)
                self.assertAlmostEqual(reading(W, P) / at, 1.0, delta=0.01, msg=said)
                try:
                    core._decidable(NAMES, W, P, how.get("model", "auto"))
                    self.assertFalse(refused, f"{said}: marks at {at:g} passed")
                except core.ReferenceFitError as refusal:
                    self.assertTrue(refused, f"{said}: marks at {at:g} were refused: {refusal}")
                    self.assertIn(said, str(refusal))


@unittest.skipIf(np is None, "numpy")
class FlowTests(unittest.TestCase):
    """The crease Blender builds from a cage column, the flow score and the line parsers. Mutants, each run once:
      N3 crease_run without the limit step                test_crease_run_is_one_level_of_subdivision
      N3b its first step weighs (1, 4, 1) / 6             the same
      N4 along without the direction test                 test_along_scores_edges_that_run_with_the_line
    N5 (back-facing creases counted) is claimed by tests/live/reference_flow.py."""

    COLUMN = [[0.5, 0.0, 0.0], [0.6, 0.2, 1.0], [0.4, 0.1, 2.0], [0.7, -0.2, 3.0], [0.5, 0.0, 4.0]]
    BUILT = [[0.5, 0.0, 0.0], [0.54375, 0.09375, 0.5], [0.55, 0.15, 1.0], [0.504167, 0.139583, 1.5], [0.483333, 0.066667, 2.0], [0.55, -0.04375, 2.5],
             [0.616667, -0.116667, 3.0], [0.589583, -0.089583, 3.5], [0.5, 0.0, 4.0]]  # Blender 5.3's level-1 Subdivision of this column creased hard, as tests/live/reference_flow.py printed it

    def test_crease_run_is_one_level_of_subdivision(self):
        """crease-run-and-through, N3: against Blender's own numbers, which are the limit curve's (the modifier's
        Limit Surface is on unless turned off). Shipped reads 3.3e-7 m, the fixture's rounding; N3b 0.0139 and N3
        0.0208: the bound is the geometric mean of 3.3e-7 and 0.0139, separation 205 each side."""
        run = core.crease_run(self.COLUMN)
        self.assertEqual(run.shape, (9, 3))
        self.assertLess(np.abs(run - np.array(self.BUILT)).max(), 6.8e-5)

    def test_along_scores_edges_that_run_with_the_line(self):
        """along-scores, N4: rungs 5 px apart cross the line square-on, each within the 10 px that counts as near."""
        line = [[100.0, 200.0], [500.0, 200.0]]
        self.assertEqual(core.along(line, [[80.0, 203.0, 520.0, 203.0]], 1000.0), {"on": 1.0, "off": 0.3, "run": 1.0})
        rungs = [[float(u), 150.0, float(u), 250.0] for u in range(100, 501, 5)]
        self.assertEqual(core.along(line, rungs, 1000.0), {"on": 0.0, "off": 5.0, "run": 0.0})
        half = core.along(line, [[100.0, 200.0, 300.0, 200.0]], 1000.0)
        self.assertAlmostEqual(half["on"], 0.5, delta=0.03)
        self.assertEqual(half["run"], half["on"])
        self.assertEqual(core.along(line, [], 1000.0), {"on": 0.0, "off": 5.0, "run": 0.0})

    def test_line_parsers(self):
        self.assertEqual(core.polyline("1,2 3,4.5", "line_a").tolist(), [[1.0, 2.0], [3.0, 4.5]])
        self.assertEqual({k: v.tolist() for k, v in core.polylines("r: 1,2 3,4; l: 5,6 7,8;", "lines").items()}, {"r": [[1.0, 2.0], [3.0, 4.0]], "l": [[5.0, 6.0], [7.0, 8.0]]})
        for call, text, said in ((core.polyline, "1,2", "no length"), (core.polyline, "1,2 1,2", "no length"), (core.polyline, "1,2 3", "point"),
                                 (core.polylines, "1,2 3,4", "no tag"), (core.polylines, "r: 1,2 3,4; r: 1,2 3,4", "twice"), (core.polylines, " ; ", "no line")):
            with self.assertRaises(core.ReferenceFitError) as caught:
                call(text, "lines")
            self.assertIn(said, str(caught.exception))


@unittest.skipIf(np is None, "numpy")
class CameraTests(unittest.TestCase):
    CAM = {"C": [3.0, -7.0, 2.5], "f": 1400.0, "c": [640.0, 395.0], "box": BOX}

    def setUp(self):
        self.cam = dict(self.CAM, R=core._rotation(0.4, -0.2, 0.05).tolist())
        self.points = cloud()

    def blender_pixels(self, params, points):
        """Where Blender's camera draws world points, from its own definitions: the sensor spans the frame's width,
        shifts are in frame widths, and the frame's middle is the optical axis moved by the shift."""
        M = np.array(params["matrix_world"])
        q = (points - M[:3, 3]) @ M[:3, :3]
        w, h = params["resolution"]
        x = q[:, 0] / -q[:, 2] * params["lens"] / params["sensor_width"] - params["shift_x"]
        y = q[:, 1] / -q[:, 2] * params["lens"] / params["sensor_width"] - params["shift_y"]
        return np.stack([(x + 0.5) * w, h / 2 - y * w], 1)

    def test_blender_params_draw_the_same_pixels(self):
        """blender-round-trip, M5: the centre is 30 px below the box's middle, so a flipped shift_y moves every
        point 72 px at this width."""
        for width in (1200, 777):
            params = core.blender(self.cam, width)
            self.assertEqual(params["resolution"], [width, round(width * 0.75)])
            ours = core.in_frame(self.cam, core.project(self.cam, self.points), width)
            self.assertLess(np.abs(self.blender_pixels(params, self.points) - ours).max(), 1e-6)

    def test_camera_of_reads_blender_back(self):
        back = core.camera_of(core.blender(self.cam, 1200), BOX)
        for key in ("C", "R", "f", "c", "box"):
            self.assertLess(np.abs(np.array(back[key]) - np.array(self.cam[key])).max(), 1e-9, key)
        framed = core.camera_of(core.blender(self.cam, 1200))  # no box: the frame itself, in its own pixels
        self.assertEqual(framed["box"], [0.0, 0.0, 1200.0, 900.0])
        self.assertLess(np.abs(core.project(framed, self.points) - core.in_frame(self.cam, core.project(self.cam, self.points), 1200)).max(), 1e-6)
        with self.assertRaises(core.ReferenceFitError):
            core.camera_of(dict(core.blender(self.cam, 1200), sensor_fit="VERTICAL"))

    def test_a_lifted_pixel_lies_on_its_plane_and_draws_back(self):
        point = core.lift(self.cam, [500.0, 300.0], [0.0, 0.0, 1.0], [0.0, 0.0, 1.0])
        self.assertAlmostEqual(point[2], 1.0, places=9)
        self.assertLess(np.abs(core.project(self.cam, point[None])[0] - [500.0, 300.0]).max(), 1e-6)

    def test_field_parsers(self):
        self.assertEqual(core.points("a=1,2,3; b = 4, 5.5 ,6;", 3, "world"), {"a": [1.0, 2.0, 3.0], "b": [4.0, 5.5, 6.0]})
        self.assertEqual(core.numbers("100, 50,1100,800", 4, "box"), BOX)
        for text, size, said in (("a=1,2", 3, "'a'"), ("a=1,2,3; a=4,5,6", 3, "twice"), ("=1,2", 2, "no name"), ("a=1,nan", 2, "'a'"), ("a=1,x", 2, "'a'")):
            with self.assertRaises(core.ReferenceFitError) as caught:
                core.points(text, size, "world")
            self.assertIn(said, str(caught.exception))


class HostFileTests(unittest.TestCase):
    def setUp(self):
        self.document = json.loads((SURFACE / "brokkr_reference" / "brokkr_actions.json").read_text(encoding="utf-8"))
        self.host = [{**row, "host": "brokkr_reference"} for row in self.document["actions"]]
        self.envelope = {"schema": "brokkr.blender.command_intent.v0", "commandId": "t-1", "requestedBy": "test/driver", "action": "brokkr_reference.solve_camera"}

    def test_brokkr_admits_the_file(self):
        """rows-check: Brokkr's own host-file checker."""
        at.check_host(self.document, at.table()["charsets"])

    def test_the_row_names_the_operator_and_properties_the_add_on_defines(self):
        source = (SURFACE / "brokkr_reference" / "__init__.py").read_text(encoding="utf-8")
        self.assertEqual([row["name"] for row in self.document["actions"]], ["brokkr_reference.solve_camera", "brokkr_reference.flow_score"])
        self.assertEqual(source.count("bl_idname = "), 2)
        for row in self.document["actions"]:
            self.assertIn(f'bl_idname = "{row["name"]}"', source)
            self.assertEqual(row.get("result"), "brokkr_mesh_polish_result")
            body = source.split(f'bl_idname = "{row["name"]}"')[1].split("def work")[0]
            for field in row["fields"]:
                self.assertIn(f"    {field['name']}: bpy.props.", body, field["name"])
            self.assertEqual(body.count(": bpy.props."), len(row["fields"]), row["name"])

    def test_a_valid_intent_is_admitted_and_a_bound_miss_is_refused(self):
        fields = {"world": "a=0,0,0", "pixels": "a=1,2", "box": "0,0,10,10"}
        admitted = at.validate({**self.envelope, **fields}, self.host)
        self.assertEqual((admitted["model"], admitted["lens"], admitted["width"]), ("auto", 0, 1000))
        for bad in ({"lens": 4001}, {"model": "fisheye"}, {"width": 8}, {"world": ""}):
            with self.assertRaises(at.IntentInvalid):
                at.validate({**self.envelope, **fields, **bad}, self.host)
        flow = {**self.envelope, "action": "brokkr_reference.flow_score", "camera_name": "Concept", "lines": "r: 1,2 3,4"}
        self.assertEqual((at.validate(flow, self.host)["angle"], at.validate(flow, self.host)["height"]), (18, 0))
        for intent, bad in ((flow, {"angle": 0}), (flow, {"lines": ""}), (flow, {"camera_name": "x" * 64})):
            with self.assertRaises(at.IntentInvalid):
                at.validate({**intent, **bad}, self.host)


class OwnershipTests(unittest.TestCase):
    """The negative patterns of the cut: the arithmetic needs no Blender, the images and sheets stay with whoever
    marked them, and no other package reaches into this one."""

    def test_core_does_not_import_blender(self):
        self.assertIsNone(re.search(r"import bpy|mathutils", (SURFACE / "brokkr_reference" / "core.py").read_text(encoding="utf-8")))

    def test_the_package_reads_no_image_or_sheet(self):
        """Nor does it hold the harness's recipes: the centre plate, the outline descent and their masks stay there."""
        for path in (SURFACE / "brokkr_reference").glob("*"):
            if path.is_file():
                self.assertIsNone(re.search(r"concepts\.json|PIL|Image\.open|centre_plate|silhouette|polygon_mask|knotted", path.read_text(encoding="utf-8")), path.name)

    def test_no_other_package_names_this_one(self):
        for package in ("brokkr_kitbash", "brokkr_rig", "brokkr_bridge", "brokkr_mesh_polish"):
            for path in (SURFACE / package).rglob("*.py"):
                self.assertNotIn("brokkr_reference", path.read_text(encoding="utf-8"), str(path))


if __name__ == "__main__":
    unittest.main()
