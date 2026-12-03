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

import copy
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
    spec = importlib.util.spec_from_file_location("brokkr_kitbash_core_for_reference", SURFACE / "brokkr_kitbash" / "core.py")
    kit = importlib.util.module_from_spec(spec)  # the sheet's one parser: fit_sheet takes what it parses
    sys.modules[spec.name] = kit
    spec.loader.exec_module(kit)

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


FIT_FRAME = [[0.9659258262890683, -0.25881904510252074, 0.0, 0.3], [0.25881904510252074, 0.9659258262890683, 0.0, -0.2], [0.0, 0.0, 1.0, 0.1], [0.0, 0.0, 0.0, 1.0]]  # turned 15 degrees about z and moved
FIT_VIEWS = ((35, 20, 50), (-60, 40, 85), (150, 10, 35))
FIT_K = 10  # cage points in the traced column


def crease(A, w, n=400):
    """A crease 2 m long on the +x side of a mirror plane, in the shell's frame: the family the fit was mapped on."""
    t = np.linspace(0, 1, n)
    return np.stack([0.4 + A * np.sin(w * t), -1.0 + 2.0 * t, 0.5 + 0.3 * t * t], 1)


def overdrawn(line, start, stop, off, kind):
    """A stroke that runs along `line`, and between two shares of it doubles back and over again, each pass `off`
    of the line's extent further to one side: a trace drawn twice over."""
    n = len(line)
    i0, i1 = int(start * (n - 1)), int(stop * (n - 1))
    v = line[i1] - line[i0]
    d = np.array([-v[1], v[0]]) / np.linalg.norm(v) * off * np.ptp(line, axis=0).max()
    forward, back = line[i0:i1 + 1], line[i1:i0 - 1 if i0 > 0 else None:-1]
    if kind == "mid":
        return np.vstack([line[:i1 + 1], back + d, forward + 2 * d, line[i1 + 1:]])
    if kind == "truth-last":
        return np.vstack([line[:i0], forward + d, back + 2 * d, line[i0:]])
    return np.vstack([line[:i0], forward + d, back + 2 * d, forward, line[i1 + 1:]])


def strip(column, weight=1.0, last=None):
    """A mirrored sheet three points wide whose column 1 is `column`, creased from ring 0 to `last` (the far rim)."""
    return {"mirror": True, "rim": 1.0, "creases": [{"column": 1, "from": 0, "to": len(column) - 1 if last is None else last, "weight": weight}],
            "rings": [[[0.0, float(p[1]), float(p[2]) + 0.15], [float(v) for v in p], [float(p[0]) + 0.5, float(p[1]), float(p[2]) - 0.2]] for p in column]}


def blocked(A, w, share):
    """(the true crease, a strip whose column stands up to `share` of the crease's 2 m off it)."""
    truth, t, r = crease(A, w), np.linspace(0, 1, FIT_K), np.random.default_rng(int(A * 100 + w * 10))
    bump = sum(r.normal(0, 1, 3)[None] * np.sin(np.pi * (j + 1) * t)[:, None] for j in range(2))
    return truth, strip(core.resampled(truth, FIT_K) + share * 2.0 * bump / np.abs(bump).max())


def fit_views(truth):
    both = np.vstack([truth, truth * [-1, 1, 1]]) @ np.array(FIT_FRAME)[:3, :3].T + np.array(FIT_FRAME)[:3, 3]
    return [camera(both, *view) for view in FIT_VIEWS]


def pair_traces(a, b=None):
    run = {"column": 1, "from": 0, "to": FIT_K - 1}
    return [{"camera": "View", "run": run, "side": side, "line": np.asarray(line).tolist()} for side, line in ((1, a), (-1, b)) if line is not None]


def fitted(document, traces, cam, **more):
    return core.fit_sheet(document, kit.sheet(document), FIT_FRAME, traces, [cam] * len(traces), **more)


def off_truth(document, truth):
    """The furthest the column's built run stands from the true crease, or the crease's ends from the run."""
    run = core.resampled(core.crease_run(core.crease_run(np.array(document["rings"])[:, 1])), 400)
    return max(float(core._off(run, truth).max()), float(core._off(truth[[0, -1]], run).max()))


def hand(line, sigma, rng, corr=30.0, jitter=0.7, tip=6.0):
    """`line` as a hand draws it: a wander of `sigma` px that holds over `corr` px, a jitter on every point, and
    each tip (its 10 px) set off whole by about `tip` px."""
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    grid = np.arange(0, s[-1] + corr, corr / 2)
    wander = rng.normal(0, 1, (len(grid), 2))
    out = line + sigma * np.stack([np.interp(s, grid, wander[:, k]) for k in range(2)], 1) + rng.normal(0, jitter, line.shape)
    out[s < 10] += rng.normal(0, 1, 2) * tip
    out[s > s[-1] - 10] += rng.normal(0, 1, 2) * tip
    return out


def free_strip(points=6):
    """A mirrored free cage three columns wide (x 0 on the mirror plane, 0.5, 1) whose middle column is a hard
    crease, and that column's vertices in order."""
    verts = [[x, -1 + 2 * i / (points - 1), 0.5 - x * x + 0.1 * math.sin(3 * i / (points - 1)) * (c == 1)] for c, x in enumerate((0.0, 0.5, 1.0)) for i in range(points)]
    faces = [[c * points + i, c * points + i + 1, c * points + i + 1 + points, c * points + i + points] for c in range(2) for i in range(points - 1)]
    chain = list(range(points, 2 * points))
    return {"verts": verts, "faces": faces, "creases": [[a, b, 1.0] for a, b in zip(chain, chain[1:])], "mirror": True, "rim": 1.0}, chain


@unittest.skipIf(np is None, "numpy")
class FitTests(unittest.TestCase):
    """fit_runs and fit_sheet: a shell's traced runs fitted through cameras, accepted only where the built runs
    explain the traces. Bounds follow lodur:ruling:deterministic-bound-margin. Mutants, each run once on a copy:
      F1 no explained check                                 test_an_overdrawn_stroke_is_refused_naming_its_trace
      F3 the prior left out of S                            test_one_trace_alone_reads_as_held_by_the_blocking
      F4 no end terms                                       test_a_mirrored_column_is_recovered_from_a_blocking_well_off
      F5 a semi-sharp run admitted                          test_refusals_name_their_field_before_fitting
      G1 m_per_px along the sight line whole                test_a_mirrored_column_is_recovered_from_a_blocking_well_off
      G2 the gate on the trace's worst point (PART 100)     test_hand_traces_are_explained_at_the_default
      G3 a point on the mirror plane free to leave it       test_a_spine_on_the_mirror_plane_stays_on_it
      G4 a run's last index allowed one past the sheet      test_refusals_name_their_field_before_fitting
      G5 the prior's share not scaled by the diagonal       test_one_trace_alone_reads_as_held_by_the_blocking
      G6 the gate at 1.2 x tol                              test_an_overdrawn_stroke_is_refused_naming_its_trace
      G7 a free cage's mirrored half read as the authored   test_a_free_cage_is_fitted_by_its_vertex_chains
      G8 the prior in the Jacobian and not the residual     test_one_trace_alone_reads_as_held_by_the_blocking

    core.PART and core.TOL were read from 296 fits kept outside the suite (108 hand traces by `hand`,
    wander 1, 2 and 4 px; 108 strokes by `overdrawn` 1, 2, 3 and 5% off; the Orchid pair, moved and overdrawn).
    Read at the PART-th percentile, the traces to accept read 3.76 px at most (the 72 hand traces of wander 1 and
    2 px; the Orchid pair 0.80) and the least to refuse 7.27 (the Orchid's traces overdrawn 2%; the strokes 3% off
    7.70): TOL is their geometric mean, separation 1.39 each side. The trace's worst point,
    which that reading replaces, read 9.20 on the Orchid pair against 9.12 on its least 1% overdraw. What TOL does
    not separate: 31 of the 36 hand traces of wander 4 px are accepted (they read up to 5.84), 9 of 27 strokes 1%
    off and 2 of 18 Orchid 1% overdraws are accepted (from 2.57 and 4.25), and of the strokes 2% off, which read
    from 5.10, 2 of 27 are accepted. A very unsteady hand and a slight overdraw read alike; the report carries the reading.

    Unclaimed, with readings: F6, the Jacobian by differences (time only: tests/live/reference_fit.py's header);
    the least, in place of the worst, of the traces that draw a point (the 18 pairs' greatest prior_share reads 0.060
    against 0.080, both under PAIR_FROM_SINGLE; one point's two readings differ up to 4.3 times); the guard on a run
    seen end on (the reading is dropped either way)."""

    @classmethod
    def setUpClass(cls):
        cls.orchid = json.loads((Path(__file__).resolve().parent / "fixtures" / "orchid_c09_traces.json").read_text(encoding="utf-8"))

    def test_the_projection_derivative_is_the_projections(self):
        cam, X = camera(cloud(), 35, 20, 50), cloud()
        u, J = core._drawn(cam, FIT_FRAME, X)
        self.assertLess(np.abs(u - core.seen(cam, FIT_FRAME, X)).max(), 1e-9)
        self.assertLess(np.abs(core.seen(cam, FIT_FRAME, X) - core.project(cam, X @ np.array(FIT_FRAME)[:3, :3].T + np.array(FIT_FRAME)[:3, 3])).max(), 1e-9)  # seen is project past the frame
        for c in range(3):
            step = np.zeros(3)
            step[c] = 1e-6
            numeric = (core.seen(cam, FIT_FRAME, X + step) - core.seen(cam, FIT_FRAME, X - step)) / 2e-6
            self.assertLess(np.abs(numeric - J[:, :, c]).max(), 1e-4 * np.abs(J).max())
        self.assertIsNone(core._drawn(cam, np.eye(4), np.array([cam["C"]]) - np.array(cam["R"])[2] * -1.0))  # a point behind it

    def families(self):
        for A, w in ((0.2, 2.5), (0.1, 5.0), (0.4, 1.0)):
            for share in (0.05, 0.15):
                truth, document = blocked(A, w, share)
                for cam in fit_views(truth):
                    yield truth, document, cam

    PAIR_FROM_SINGLE = 0.2  # prior_share: the geometric mean of 0.080, the most any point of the 18 mirrored pairs reads, and 0.503, the least an inner point of the 18 single traces reads: separation 2.5 each side

    def test_a_mirrored_column_is_recovered_from_a_blocking_well_off(self):
        """fit-recovers, F4 and G1: each of three views alone, both halves traced, from blockings 0.10 m and 0.30 m
        off. Shipped: the built run ends within 0.67 mm of the true crease (the 3 mm asked is a tolerance round a
        known truth) and the worst point of any trace stands 0.196 px off its run. F4 (no end terms): the run stops
        short of its traces and the worst reads 2.06 px and up: the bound is the geometric mean of 0.196 and 2.06,
        separation 3.2 each side. Every point reads a prior_share under PAIR_FROM_SINGLE: the pair decides it. G1
        (the sight line whole, a point's slide along its own run counted in) reads inner points up to 0.95."""
        worst = 0.0
        for truth, document, cam in self.families():
            self.assertGreater(off_truth(document, truth), 0.09)
            out = fitted(document, pair_traces(core.seen(cam, FIT_FRAME, truth), core.seen(cam, FIT_FRAME, truth * [-1, 1, 1])), cam)
            worst = max(worst, off_truth(out["sheet"], truth))
            self.assertLess(max(row["worst_px"] for row in out["traces"]), 0.64)
            self.assertEqual(len(out["points"]), FIT_K)
            self.assertLess(max(row["prior_share"] for row in out["points"]), self.PAIR_FROM_SINGLE)
        self.assertLess(worst, 0.003)

    def test_one_trace_alone_reads_as_held_by_the_blocking(self):
        """F3, G5, G8: one half traced in one view decides nothing along the sight line. The same 18 fits with one
        trace end 17.6 to 355 mm off the truth (G8, the prior left out of the residual, lets the nearest drift to 11.2:
        the bound is their geometric mean, separation 1.25 each side), and every inner point reads a prior_share over PAIR_FROM_SINGLE
        (0.503 to 1.0, the sine of the angle its run stands off the sight line; an end seen along its run reads
        down to 0.005, and its depth across the run is decided). F3 (the prior left out of S) reads 771366 where
        the ceiling is 1. m_per_px is prior_share x share x the sheet's diagonal (2.77 m here); G5 leaves the
        diagonal out."""
        for truth, document, cam in self.families():
            out = fitted(document, pair_traces(core.seen(cam, FIT_FRAME, truth)), cam)
            shares = [row["prior_share"] for row in out["points"]]
            self.assertGreater(min(shares[1:-1]), self.PAIR_FROM_SINGLE)
            self.assertLessEqual(max(shares), 1.0)
            self.assertGreater(off_truth(out["sheet"], truth), 0.014)
            diagonal = float(np.linalg.norm(np.ptp(kit.sheet(document).V, axis=0)))
            for row in out["points"][1:-1]:
                self.assertAlmostEqual(row["m_per_px"] / row["prior_share"], 0.1 * diagonal, delta=0.01 * diagonal)

    def test_an_overdrawn_stroke_is_refused_naming_its_trace(self):
        """overdraw-refused, F1 and G6: the mirrored half's trace doubled back over part of itself 3% of its extent
        off. All 27 are refused, naming the trace and the span that no built run draws; the least reads 7.70 px
        against core.TOL, separation 1.48. F1 returns all 27 as fits, the worst 0.104 m off the truth. Asked with
        tol 1.1 times its own reading a stroke is accepted, and with tol that reading over 1.1 refused: tol is what
        the reading is held to (G6 holds it to 1.2 x tol)."""
        truth, document = blocked(0.2, 2.5, 0.05)
        least = 1e9
        for cam in fit_views(truth):
            a, b = core.seen(cam, FIT_FRAME, truth), core.seen(cam, FIT_FRAME, truth * [-1, 1, 1])
            for start, stop in ((0.1, 0.3), (0.3, 0.7), (0.6, 1.0)):
                for kind in ("mid", "truth-last", "truth-first"):
                    with self.assertRaisesRegex(core.ReferenceFitError, r"^traces\[[01]\] is not explained: \d+ px of the trace, between \d+ and \d+ px along it") as caught:
                        fitted(document, pair_traces(a, overdrawn(b, start, stop, 0.03, kind)), cam)
                    self.assertEqual(set(caught.exception.traces[0]), {"unexplained_px", "worst_px"})
                    least = min(least, max(row["unexplained_px"] for row in caught.exception.traces))
        self.assertGreater(least, core.TOL * 1.2)  # lodur:ruling:deterministic-bound-margin's least separation
        traces = pair_traces(a, overdrawn(b, 0.3, 0.7, 0.03, "mid"))
        with self.assertRaises(core.ReferenceFitError) as caught:
            fitted(document, traces, cam)
        reading = max(row["unexplained_px"] for row in caught.exception.traces)
        self.assertAlmostEqual(max(row["unexplained_px"] for row in fitted(document, traces, cam, tol=reading * 1.1)["traces"]), reading, delta=0.002)
        with self.assertRaises(core.ReferenceFitError):
            fitted(document, traces, cam, tol=reading / 1.1)

    def test_hand_traces_are_explained_at_the_default(self):
        """G2: both halves traced by `hand` (wander 2 px, tips 6 px off), each of three views. All three are
        accepted at core.TOL, reading 2.99 px at most (TOL over 1.74), while the worst point of each stands 6.08 to
        6.94 px off its run: G2, which holds that point to TOL, refuses all three. The fits end 20 to 64 mm off the
        true crease, up to 1.3 times TOL x the m_per_px they report: m_per_px is a sensitivity, what one pixel of
        error on a single point moves, and a wander that holds over 30 px moves more."""
        truth, document = blocked(0.2, 2.5, 0.05)
        rng, most = np.random.default_rng(1), 0.0
        for cam in fit_views(truth):
            a, b = hand(core.seen(cam, FIT_FRAME, truth), 2.0, rng), hand(core.seen(cam, FIT_FRAME, truth * [-1, 1, 1]), 2.0, rng)
            out = fitted(document, pair_traces(a, b), cam)
            self.assertLess(max(row["unexplained_px"] for row in out["traces"]), core.TOL / 1.2)
            most = max(most, max(row["worst_px"] for row in out["traces"]))
        self.assertGreater(most, core.TOL * 1.2)

    def test_a_clean_fit_moves_less_than_its_reported_sensitivity(self):
        """m_per_px as a sensitivity, on clean strokes only: strokes doubled back 0.2% off pass as explained, and each
        accepted fit stands within core.TOL x the worst m_per_px it reports of the truth: all 27 are accepted, the
        worst 8.9 mm off, 0.16 of that. It is no error bound: no mutant claims it, and hand traces end past it
        (test_hand_traces_are_explained_at_the_default)."""
        truth, document = blocked(0.2, 2.5, 0.05)
        accepted, most = 0, 0.0
        for cam in fit_views(truth):
            a, b = core.seen(cam, FIT_FRAME, truth), core.seen(cam, FIT_FRAME, truth * [-1, 1, 1])
            for start, stop in ((0.1, 0.3), (0.3, 0.7), (0.6, 1.0)):
                for kind in ("mid", "truth-last", "truth-first"):
                    out = fitted(document, pair_traces(a, overdrawn(b, start, stop, 0.002, kind)), cam)
                    accepted += 1
                    most = max(most, off_truth(out["sheet"], truth) / (core.TOL * max(row["m_per_px"] for row in out["points"])))
        self.assertEqual(accepted, 27)
        self.assertLess(most, 1.0)

    def test_a_spine_on_the_mirror_plane_stays_on_it(self):
        """G3: a mirrored sheet's column 0 is on the mirror plane and has no partner; the plane decides its depth.
        Traced in one view from a blocking 0.07 m off, its points keep x = 0 and the built run ends 0.15 mm
        from the true spine, every point reading a prior_share of 0.019 or under. G3 (x free there) leaves the run as far off as a single trace is."""
        t = np.linspace(0, 1, FIT_K)
        spine = np.stack([0 * t, -1 + 2 * t, 0.5 + 0.3 * t * t], 1)
        sheet_ = {"mirror": True, "rim": 1.0, "creases": [{"column": 0, "from": 0, "to": FIT_K - 1, "weight": 1.0}],
                  "rings": [[[0.0, float(p[1]) + 0.05, float(p[2]) + 0.05], [0.4, float(p[1]), float(p[2]) - 0.1], [0.9, float(p[1]), float(p[2]) - 0.3]] for p in spine]}
        built = core.crease_run(core.crease_run(spine))
        cam = fit_views(built)[0]
        out = fitted(sheet_, [{"camera": "View", "run": {"column": 0, "from": 0, "to": FIT_K - 1}, "side": 1, "line": core.seen(cam, FIT_FRAME, built).tolist()}], cam)
        column = np.array(out["sheet"]["rings"])[:, 0]
        self.assertEqual(float(np.abs(column[:, 0]).max()), 0.0)
        self.assertLess(float(core._off(core.resampled(core.crease_run(core.crease_run(column)), 400), built).max()), 0.001)
        self.assertLess(max(row["prior_share"] for row in out["points"]), self.PAIR_FROM_SINGLE)

    def test_a_free_cage_is_fitted_by_its_vertex_chains(self):
        """free-cage, G7: a mirrored free cage's crease, six vertices, both halves traced in one view from a
        blocking 0.057 m off: the built run ends 0.45 mm from the true one, the six traced vertices are the only
        ones moved, each with a row naming its vertex and a prior_share under PAIR_FROM_SINGLE (0.036 at most). The
        mirrored half is the reflections the cage's own parser lists (Sheet.mirror_of); G7 reads it as the authored
        half and the fit is refused, the second trace unexplained."""
        truth, chain = free_strip()
        run = core.crease_run(core.crease_run(np.array(truth["verts"])[chain]))
        cam = fit_views(run)[0]
        document, bump = copy.deepcopy(truth), np.random.default_rng(1).normal(0, 0.06, (len(chain), 3))
        for v, d in zip(chain, bump):
            document["verts"][v] = [float(x) for x in np.array(truth["verts"][v]) + d]
        off = lambda sheet_: float(core._off(core.resampled(core.crease_run(core.crease_run(np.array(sheet_["verts"])[chain])), 400), run).max())  # noqa: E731
        traces = [{"camera": "View", "run": {"verts": chain}, "side": side, "line": core.seen(cam, FIT_FRAME, run * [side, 1, 1]).tolist()} for side in (1, -1)]
        out = fitted(document, traces, cam)
        self.assertGreater(off(document), 0.05)
        self.assertLess(off(out["sheet"]), 0.001)
        self.assertEqual([row["vertex"] for row in out["points"]], chain)
        self.assertLess(max(row["prior_share"] for row in out["points"]), self.PAIR_FROM_SINGLE)
        self.assertTrue(all(out["sheet"]["verts"][v] == document["verts"][v] for v in range(len(document["verts"])) if v not in chain))
        self.assertTrue(np.array_equal(kit.sheet(document).mirror_of, np.r_[np.arange(18), np.arange(6, 18)]))  # the six on the mirror plane are shared, the twelve others reflected after them

    def orchid_strip(self):
        return strip(np.array(self.orchid["blocking"]))

    def orchid_fit(self, lines):
        document, run = self.orchid_strip(), {"column": 1, "from": 0, "to": 7}
        traces = [{"camera": "Concept", "run": run, "side": side, "line": line} for side, line in lines]
        return core.fit_sheet(document, kit.sheet(document), self.orchid["frame"], traces, [self.orchid["camera"]] * len(traces))

    def test_orchid_c09_hand_traces(self):
        """orchid-c09: the inboard edges of two petals traced by hand on one concept view, through a camera solved
        from hand marks (13 px rms). At the default the pair is explained: its traces read 0.80 and 0.68 px (TOL
        over 6.5), though the left trace's first 10 px stand up to 9.2 px off the built run, because the two
        traces' tips are not one point and its mirror image through that camera; the gate on the worst point
        refused the pair for that. Its points read a prior_share of 0.018 at most; either trace alone reads 0.271
        and up on every point: the bound is their geometric mean, separation 3.9 each side. The right trace
        overdrawn 2% of its extent is refused nine ways of nine, reading 7.27 px and up."""
        left, right, side = self.orchid["left"], self.orchid["right"], self.orchid["left_side"]
        pair = self.orchid_fit([(side, left), (-side, right)])
        self.assertLess(max(row["unexplained_px"] for row in pair["traces"]), core.TOL / 1.2)
        self.assertGreater(pair["traces"][0]["worst_px"], core.TOL * 1.2)
        self.assertLess(max(row["prior_share"] for row in pair["points"]), 0.07)
        self.assertEqual(pair["sheet"]["rings"][3][0], self.orchid_strip()["rings"][3][0])  # only the traced column moves
        for alone in ([(side, left)], [(-side, right)]):
            self.assertGreater(min(row["prior_share"] for row in self.orchid_fit(alone)["points"]), 0.07)
        least = 1e9
        for start, stop in ((0.1, 0.3), (0.3, 0.7), (0.6, 1.0)):
            for kind in ("mid", "truth-last", "truth-first"):
                with self.assertRaisesRegex(core.ReferenceFitError, r"^traces\[1\] is not explained") as caught:
                    self.orchid_fit([(side, left), (-side, overdrawn(np.array(right), start, stop, 0.02, kind))])
                least = min(least, caught.exception.traces[1]["unexplained_px"])
        self.assertGreater(least, core.TOL * 1.2)

    def test_refusals_name_their_field_before_fitting(self):
        """refusals, F5 (which takes the semi-sharp run as far as its end and refuses it there for another cause)."""
        truth, document = blocked(0.2, 2.5, 0.05)
        cam = fit_views(truth)[0]
        a = core.seen(cam, FIT_FRAME, truth)
        column = np.array(document["rings"])[:, 1]
        crossed = strip(column)
        crossed["creases"].append({"ring": 4, "from": 0, "to": 2, "weight": 1.0})
        big = strip(core.resampled(column, 64))
        big["rings"] = [[ring[0]] + [[ring[1][0] + 0.01 * j, ring[1][1], ring[1][2]] for j in range(30)] for ring in big["rings"]]
        whole = {"column": 1, "from": 0, "to": 63}
        for sheet_, traces, cams, message in (
                (strip(column, weight=0.6), pair_traces(a), [cam], r"^traces\[0\]: the edge after point 0 of its run has crease weight 0\.6"),
                (strip(column, last=FIT_K - 2), [dict(pair_traces(a)[0], run={"column": 1, "from": 0, "to": FIT_K - 2})], [cam], r"^traces\[0\]: the last end of its run does not hold: it is a dart"),
                (strip(column, last=FIT_K - 2), pair_traces(a), [cam], r"^traces\[0\]: the edge after point 8 of its run has crease weight 0\b"),
                (crossed, pair_traces(a), [cam], r"^traces\[0\]: point 4 of its run is held or pulled by more than the run"),
                (document, pair_traces(a), [None], r"^traces\[0\]\.camera 'View' is no camera"),
                (document, [dict(pair_traces(a)[0], line=[[10.0, 20.0]])], [cam], r"^traces\[0\]: its line must be two or more"),
                (document, [dict(pair_traces(a)[0], side=2)], [cam], r"^traces\[0\]\.side must be 1"),
                (document, [dict(pair_traces(a)[0], run={"column": 3, "from": 0, "to": 2})], [cam], r"^traces\[0\]\.run must name a column under 3"),
                (document, [dict(pair_traces(a)[0], run={"ring": 0, "from": 0, "to": 2})], [cam], r"^traces\[0\]: the first end of its run does not hold"),
                (document, [dict(pair_traces(a)[0], run={"column": 1, "from": 0, "to": FIT_K})], [cam], r"^traces\[0\]\.run must name a column under 3 and from under to, to at most 9$"),
                (document, [dict(pair_traces(a)[0], run={"ring": 0, "from": 0, "to": 3})], [cam], r"^traces\[0\]\.run must name a ring under 10 and from under to, to at most 2$"),
                (document, [dict(pair_traces(a)[0], run={"verts": [0, 1]})], [cam], r"^traces\[0\]\.run must be \{ring, from, to\} or \{column, from, to\}: the sheet is a loft"),
                (free_strip()[0], pair_traces(a), [cam], r"^traces\[0\]\.run must be \{verts: \[v, \.\.\.\]\}, authored vertices under 18 in the run's order: the sheet is a free cage"),
                (free_strip()[0], [dict(pair_traces(a)[0], run={"verts": [6, 18]})], [cam], r"^traces\[0\]\.run must be \{verts"),
                (free_strip()[0], [dict(pair_traces(a)[0], run={"verts": [0, 6]})], [cam], r"^traces\[0\]: the first end of its run does not hold"),  # a rim run from the mirror plane runs on across it
                (big, [dict(pair_traces(a)[0], run=whole)], [cam], r"would be about \d+ characters, over the 16000 a receipt carries: nothing was fitted")):
            with self.assertRaisesRegex(core.ReferenceFitError, message):
                core.fit_sheet(sheet_, kit.sheet(sheet_), FIT_FRAME, traces, cams)


EYE = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]
PLATE = [f"c{i}" for i in range(5)]
ON_Y = {"point": [0, 0, 0], "normal": [0, 1, 0]}


def plate_camera(azimuth, distance=17.6, f=663.0):
    """A camera `distance` off the origin, level, turned `azimuth` degrees from looking along +y: Paladin's hero's
    lens and range (663 px, 17.6 m)."""
    a = math.radians(azimuth)
    C = distance * np.array([math.sin(a), -math.cos(a), 0.0])
    right = np.cross(-C / distance, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    return {"C": C.tolist(), "R": np.stack([right, np.cross(right, -C / distance), C / distance]).tolist(), "f": f, "c": [500.0, 500.0]}


def pentagon(bow, lateral=0.0, twist=0.15):
    """The sides of a pentagon plate 1.2 m across facing -y, as five-point cage chains: its corners `twist` metres
    off the plane y = 0 (a twisted plate), each side bowed `bow` of its length toward -y, which a view from there
    sees end on, and `lateral` of it outward in the plate."""
    angles = [2 * math.pi * i / 5 + 0.3 for i in range(5)]
    P = np.array([[0.6 * math.cos(t), twist * math.cos(2 * t), 0.6 * math.sin(t)] for t in angles])
    s, sides = np.linspace(0, 1, 5)[:, None], []
    for a, b in zip(P, np.roll(P, -1, axis=0)):
        sides.append(a + s * (b - a) + np.sin(math.pi * s) * np.linalg.norm(b - a) * (bow * np.array([0, -1.0, 0]) + lateral * (a + b) / np.linalg.norm(a + b)))
    return sides


def plate_traces(cams, sides, sigma=0.0, seed=7):
    """(views, traces) of a plate's sides as built, drawn through each camera in 12 points, `sigma` px of noise."""
    rng, views, traces = np.random.default_rng(seed), [], []
    for i, side in enumerate(sides):
        for k, cam in enumerate(cams):
            u = core.resampled(core.project(cam, core.crease_run(core.crease_run(side))), 12)
            traces.append({"camera": f"View{k}", "from": PLATE[i], "to": PLATE[(i + 1) % 5], "side": 1, "line": (u + rng.normal(0, sigma, u.shape)).tolist()})
            views.append((cam, EYE))
    return views, traces


def crown_chains(out):
    """Per side of a block_plate report, its crown vertices in the sheet."""
    n, first, chains = sum(side["points"] - 1 for side in out["sides"]), 0, []
    for side in out["sides"]:
        chains.append([(first + m) % n for m in range(side["points"])])
        first += side["points"] - 1
    return chains


def off_run(out, chain, truth):
    """The furthest a blocked side as built stands from a true cage chain as built, metres."""
    built = core.crease_run(core.crease_run(np.array(out["sheet"]["verts"])[chain]))
    return core._off(built, core.resampled(core.crease_run(core.crease_run(np.asarray(truth, float))), 400))


def off_plate(out, sides):
    return max(float(off_run(out, chain, side).max()) for chain, side in zip(crown_chains(out), sides))


def blocked_plate(views, traces, **more):
    return core.block_plate(views, {"corners": PLATE}, traces, kit.sheet, **more)


def rendered(name, corners, sigma=0.0, close=0.0, seed=0, take=None, off=None):
    """(views, plate, traces, the true sides, the fixture's plate) of a plate of tests/fixtures/spectre_truth.json
    with `corners` of its loop named: each stroke traced from the renders is cut at the named corners it passes
    through, every point `sigma` px off, a closing stroke moved `close` px as one. The strokes are the fixture's
    own, searched from the truth's projection, or those of its `take`, searched from a seed off it, or with
    `off` (d, degrees) no search at all: the truth's projection, each point of each stroke in turn moved d px
    in its own direction."""
    fixture = json.loads((Path(__file__).resolve().parent / "fixtures" / "spectre_truth.json").read_text(encoding="utf-8"))
    plate, rng, views, traces = fixture["plates"][name], np.random.default_rng(seed), [], []
    turns = iter(np.radians(off[1])) if off else None
    for k, stroke in enumerate(plate["strokes"]):
        line = np.array(stroke["line"] if take is None else plate["takes"][take]["lines"][k])
        if off:
            line = core.seen(fixture["cameras"][stroke["view"]], fixture["frames"][stroke["view"]], np.array([plate["truth"][corner] for corner in stroke["through"]]) * [stroke["side"], 1, 1])
            line = line + off[0] * np.array([[math.cos(turn), math.sin(turn)] for _, turn in zip(line, turns)])
        line = line + (rng.normal(0, sigma, line.shape) if sigma else 0.0)
        if stroke["closing"] and close:
            turn = rng.uniform(0, 2 * math.pi)
            line = line + close * np.array([math.cos(turn), math.sin(turn)])
        cuts = [k for k, corner in enumerate(stroke["through"]) if corner in corners]
        for a, b in zip(cuts, cuts[1:]):
            traces.append({"camera": stroke["view"], "from": stroke["through"][a], "to": stroke["through"][b], "side": stroke["side"], "line": line[a:b + 1].tolist(),
                           **({"frame": fixture["frames"]["hero"]} if stroke["view"] == "hero" else {})})
            views.append((fixture["cameras"][stroke["view"]], fixture["frames"][stroke["view"]]))
    loop, named = plate["loop"], [corner for corner in plate["loop"] if corner in corners]
    sides = []
    for i, corner in enumerate(named):
        a, b = loop.index(corner), loop.index(named[(i + 1) % len(named)])
        sides.append(np.array([plate["truth"][loop[k % len(loop)]] for k in range(a, (b if b > a else b + len(loop)) + 1)]))
    return views, {"corners": named, "mirror": True, "seam": [corner for corner in plate["seam"] if corner in corners]}, traces, sides, (fixture, plate)


def off_projection(fixture, plate, take):
    """The furthest a point of a take's strokes stands from the truth's projection, px."""
    worst = 0.0
    for stroke, line in zip(plate["strokes"], plate["takes"][take]["lines"]):
        drawn = core.seen(fixture["cameras"][stroke["view"]], fixture["frames"][stroke["view"]], np.array([plate["truth"][corner] for corner in stroke["through"]]) * [stroke["side"], 1, 1])
        worst = max(worst, float(np.linalg.norm(np.array(line) - drawn, axis=1).max()))
    return worst


def off_rendered(out, sides):
    """(the furthest a blocked corner stands from its own, the furthest a side as built and its true edge, a polyline
    through the truth's corners, stand apart either way), metres."""
    verts, chains = np.array(out["sheet"]["verts"]), crown_chains(out)
    edge = 0.0
    for chain, side in zip(chains, sides):
        built = core.crease_run(core.crease_run(verts[chain]))
        edge = max(edge, float(core._off(built, side).max()), float(core._off(core.resampled(side, 300), built).max()))
    return max(float(np.linalg.norm(verts[chain[0]] - side[0])) for chain, side in zip(chains, sides)), edge


@unittest.skipIf(np is None, "numpy")
class BlockTests(unittest.TestCase):
    """block_plate: a plate's first cage from traces of its outline. Bounds follow
    lodur:ruling:deterministic-bound-margin; the other numbers are tolerances round a known truth. Mutants, each
    run once on a copy:
      M1 no end terms                                       test_spectre_roof_and_cheek, test_every_point_as_far_off_bounds_the_rendered_roof
      M2 a point prior (fit_shell's) for the plane distance test_one_view_and_a_plane_block_a_bowed_plate, test_fairness_is_set_by_the_rendered_roof
      M3 a seam corner's x free                             test_spectre_roof_and_cheek, test_the_rendered_roof_blocks_from_traces_of_its_renders
      M4 no fairness                                        test_fairness_is_set_by_the_rendered_roof
      M5 the 66 degree guard off                            test_a_plane_far_off_square_on_to_its_one_view_is_refused, test_a_seam_corner_says_what_decided_it
      M6 no growth (K_MAX 2)                                test_a_side_grows_until_its_trace_is_explained, test_spectre_roof_and_cheek
      F5 FAIR 0.5, F05 FAIR 0.05                            test_fairness_is_set_by_the_rendered_roof; test_a_side_grows_until_its_trace_is_explained
      S1 a seam point labelled mirror whatever its share    test_a_seam_corner_says_what_decided_it
      S2 a seam corner never sent to the plane's guard      test_a_seam_corner_says_what_decided_it
      I1 a side's label from its first point only, never plane   test_a_side_says_what_decided_its_inner_points
      T06, T08, T2, T26, T3 START 0.6, 0.8, 2.0, 2.6, 3.3   test_views_5_degrees_apart_take_their_depth_from_a_plane_or_are_refused
      K1 a skirt of fixed metres                            test_a_plate_keeps_its_proportions_at_any_size

    What the blocking is worth against a known truth is test_the_rendered_roof_blocks_from_traces_of_its_renders:
    a built plate, rendered, its edges traced off the renders. test_spectre_roof_and_cheek and
    test_paladin_plates_one_view_each read agreement with another fit and with a harness's lift on the same
    pixels, not accuracy."""

    def test_a_twisted_bowed_plate_blocks_from_two_views(self):
        """block-synthetic. Views 60 and 19 degrees apart, traces 0.5 and 1.5 px off: every trace is explained with
        two points a side, and the crown as built ends 39.3, 52.1 (60 degrees) and 65.0, 135.1 mm (19) from the
        truth: the 56 mm bow toward the first camera reads under 2 px, the default tol explains it with a straight
        side, and the bow is the error. At 60 degrees every corner is decided by the views (prior_share 0.138 at
        most, under core.VIEWS by 1.45); at 19 the plane has 0.30 to 0.38 of each. A side of two points has no
        point of its own: it says corners."""
        sides = pentagon(0.08)
        for apart, sigma, most, by in ((60, 0.5, 0.06, "views"), (60, 1.5, 0.08, "views"), (19, 0.5, 0.1, "plane"), (19, 1.5, 0.2, "plane")):
            out = blocked_plate(*plate_traces([plate_camera(0), plate_camera(apart)], sides, sigma))
            self.assertLess(off_plate(out, sides), most, (apart, sigma))
            self.assertEqual({corner["decided_by"] for corner in out["corners"]}, {by}, (apart, sigma))
            self.assertLess(max(abs(corner["parallax_deg"] - apart) for corner in out["corners"]), 1.5)
            self.assertEqual(out["plane"]["from"], "corners")
            self.assertEqual([(side["decided_by"], side["inner"]) for side in out["sides"]], [("corners", [])] * 5)
            kit.sheet(out["sheet"])

    def test_views_5_degrees_apart_take_their_depth_from_a_plane_or_are_refused(self):
        """block-low-parallax, T06, T3, T08, T2, T26 (Soul s2, start-unpinned-and-comment-stale). The views start a
        corner where one pixel moves their meeting point less than core.START x share x the plate's extent, the
        prior's own scale; with no plane a plate blocks when three corners start. START is 1, the prior's own
        unit: it is not derived from a measurement, it is pinned between two. At Paladin's lens and range the
        pentagon's third corner starts at START 0.724 with the views 19 degrees apart, 0.831 at 16.5 and 2.729 at 5;
        at 11 this test's plate (0.5 px, seed 7) turns from refused to blocked between START 1.22 and 1.23. So
        at 16.5 degrees it blocks with no plane (73.0 mm from the truth) and at 11 it is refused naming its
        corners: 1 stands 1.20 over the one reading and 1.22 under the other, the two's geometric mean within
        1%. START 0.6 and 0.8 refuse the 16.5 degrees; 2.0, 2.6 and 3.3 block the 11 (104.4
        mm off; the line switches blocking and refusal and is no cliff in accuracy). At 5 degrees the corners
        triangulate 0.25 to 1.5 m off: with a plane every corner is decided by it (prior_share 0.795 to 0.838),
        with none the plate is refused. The line is metres a pixel, not degrees: through a lens three times as
        long the same plate 7 degrees apart starts at 0.648 and blocks from its views, 60.5 mm from the truth
        (65.0 at 19 degrees through the short lens)."""
        sides = pentagon(0.08)
        self.assertEqual(blocked_plate(*plate_traces([plate_camera(0), plate_camera(16.5)], sides, 0.5))["plane"]["from"], "corners")
        with self.assertRaisesRegex(core.ReferenceFitError, r"^plane: none was given, and 'c0', 'c1', 'c2', 'c3', 'c4' are decided by no view"):
            blocked_plate(*plate_traces([plate_camera(0), plate_camera(11)], sides, 0.5))
        views, traces = plate_traces([plate_camera(0), plate_camera(5)], pentagon(0.08), 0.5)
        out = blocked_plate(views, traces, plane=ON_Y)
        self.assertEqual([corner["decided_by"] for corner in out["corners"]], ["plane"] * 5)
        self.assertGreater(min(corner["prior_share"] for corner in out["corners"]), 0.7)
        self.assertEqual(out["plane"]["from"], "given")
        with self.assertRaisesRegex(core.ReferenceFitError, r"^plane: none was given, and 'c0', 'c1', 'c2', 'c3', 'c4' are decided by no view"):
            blocked_plate(views, traces)
        sides = pentagon(0.08)
        out = blocked_plate(*plate_traces([plate_camera(0, f=1989.0), plate_camera(7, f=1989.0)], sides, 0.5))
        self.assertEqual(out["plane"]["from"], "corners")
        self.assertLess(off_plate(out, sides), 0.1)

    def test_a_side_grows_until_its_trace_is_explained(self):
        """block-growth, M6. A straight-sided plate blocks with its corners alone, 1.9 mm from the truth (the plane
        draws its twisted corners in). Sides bowed 35% of their length in the plate grow to three points and every
        trace reads under 1 px; M6 refuses the plate, its first side not explained at two points. The grown crown
        ends 41.6 mm off: fairness holds the bow in while the traces stay explained (M4, in the class's notes)."""
        cams = [plate_camera(0), plate_camera(60)]
        out = blocked_plate(*plate_traces(cams, pentagon(0.0)))
        self.assertEqual(([side["points"] for side in out["sides"]], out["rounds"], len(out["sheet"]["verts"])), ([2] * 5, 1, 11))
        self.assertLess(off_plate(out, pentagon(0.0)), 0.004)
        sides = pentagon(0.08, 0.35)
        out = blocked_plate(*plate_traces(cams, sides))
        self.assertEqual(([side["points"] for side in out["sides"]], out["rounds"], len(out["sheet"]["verts"])), ([3] * 5, 2, 21))
        self.assertLess(max(trace["unexplained_px"] for side in out["sides"] for trace in side["traces"]), core.TOL / 1.2)
        self.assertLess(off_plate(out, sides), 0.06)

    def test_a_side_says_what_decided_its_inner_points(self):
        """interior-points (Soul s1), I1. The bowed pentagon from exact traces 60 degrees apart, asked at tol 0.1:
        the sides grow to 4, 4, 4, 3, 4 points and every trace reads under 0.12 px, every corner is decided by the
        views, and the side from c3 still ends 52.8 mm off the truth (the others 2.4 to 7.4). Its one inner point
        has prior_share 0.405, twice core.VIEWS: the side says plane, and its inner point says why. A side whose
        trace is explained is not thereby a side the views decided."""
        sides = pentagon(0.08)
        out = blocked_plate(*plate_traces([plate_camera(0), plate_camera(60)], sides), tol=0.1)
        self.assertEqual([side["points"] for side in out["sides"]], [4, 4, 4, 3, 4])
        self.assertEqual([len(side["inner"]) for side in out["sides"]], [2, 2, 2, 1, 2])
        self.assertEqual({corner["decided_by"] for corner in out["corners"]}, {"views"})
        self.assertLess(max(trace["unexplained_px"] for side in out["sides"] for trace in side["traces"]), 0.12)
        off = [float(off_run(out, chain, side).max()) for chain, side in zip(crown_chains(out), sides)]
        self.assertEqual(int(np.argmax(off)), 3)
        self.assertEqual((out["sides"][3]["decided_by"], out["sides"][3]["inner"][0]["decided_by"]), ("plane", "plane"))
        self.assertGreater(out["sides"][3]["inner"][0]["prior_share"], 1.2 * core.VIEWS)
        self.assertEqual(set(out["sides"][3]["inner"][0]), {"decided_by", "m_per_px", "prior_share"})

    def test_a_seam_corner_says_what_decided_it(self):
        """seam-corner-grazing (Soul s1), S1, S2, M5. A mirrored plate, its seam a to b on x = 0, traced in one view
        0.5 px off with the plane y = 0.05 given. From 60 degrees off the mirror plane the seam's corners are
        decided by it (prior_share 0.135 and 0.117, under core.VIEWS by 1.48; 7 mm off). From 10 degrees the sight
        lines run along x = 0: the seam's corners are lifted onto the plane as any corner one view sees, and read
        plane (0.571 and 0.513; 33 mm off): S1 reads them mirror. With a plane the view also runs along (its
        normal 73 degrees off x) there is no depth at all, and the plate is refused naming the seam's corner: S2
        and M5 block it."""
        P, names = np.array([[0, 0, 0.6], [0, 0, -0.6], [0.5, 0.1, -0.5], [0.45, 0.1, 0.5]]), ["a", "b", "c", "d"]

        def block(azimuth, normal):
            rng, cam, traces = np.random.default_rng(1), plate_camera(azimuth), []
            for i in range(4):
                u = core.project(cam, P[[i, (i + 1) % 4]])
                traces.append({"from": names[i], "to": names[(i + 1) % 4], "side": 1, "line": (np.linspace(u[0], u[1], 6) + rng.normal(0, 0.5, (6, 2))).tolist()})
            return core.block_plate([(cam, EYE)] * 4, {"corners": names, "mirror": True, "seam": ["a", "b"]}, traces, kit.sheet, plane={"point": [0, 0.05, 0], "normal": normal})

        out = block(60, [0, 1, 0])
        self.assertEqual([corner["decided_by"] for corner in out["corners"]], ["mirror", "mirror", "plane", "plane"])
        self.assertLess(max(corner["prior_share"] for corner in out["corners"][:2]), core.VIEWS / 1.2)
        self.assertLess(max(float(np.linalg.norm(np.array(out["sheet"]["verts"])[k] - P[k])) for k in (0, 1)), 0.012)
        out = block(10, [0, 1, 0])
        self.assertEqual([corner["decided_by"] for corner in out["corners"]], ["plane"] * 4)
        self.assertGreater(min(corner["prior_share"] for corner in out["corners"][:2]), 1.2 * core.VIEWS)
        self.assertEqual([float(x) for x in np.array(out["sheet"]["verts"])[:2, 0]], [0.0, 0.0])
        with self.assertRaisesRegex(core.ReferenceFitError, r"^plate\.corners\[0\] 'a': the plane stands 83 degrees off square-on to the view of traces\[0\]"):
            block(10, [1, 0.3, 0])

    def test_a_plate_keeps_its_proportions_at_any_size(self):
        """plate-template (Soul s1), K1. The pentagon at 0.1, 1 and 10 times its size through cameras as many times
        as far: the skirt stands 0.078 of the crown's extent from the crown and the centre 0.017 of it proud at
        every size, where a skirt of fixed metres stood 0.81 of a 0.11 m plate's extent out and 0.008 of an 11 m
        one's. The crown blocks within a ten-thousandth of the extent at each."""
        for scale in (0.1, 1.0, 10.0):
            sides = [side * scale for side in pentagon(0.0, twist=0.0)]
            out = blocked_plate(*plate_traces([plate_camera(0, distance=17.6 * scale), plate_camera(60, distance=17.6 * scale)], sides))
            verts = np.array(out["sheet"]["verts"])
            extent = float(np.linalg.norm(verts[:5, None] - verts[None, :5], axis=2).max())
            self.assertAlmostEqual(float(np.linalg.norm(verts[5:10] - verts[:5], axis=1).mean()) / extent, math.hypot(core.FLARE, core.DROP), places=4)
            self.assertAlmostEqual(float(np.linalg.norm(verts[10] - verts[:5].mean(0))) / extent, core.DOME, places=4)
            self.assertLess(off_plate(out, sides), 1e-4 * extent)

    def test_one_view_and_a_plane_block_a_bowed_plate(self):
        """M2. A flat plate in the plane it is given, its sides bowed 35% in the plate, traced exactly in one view
        30 degrees off square-on: every corner is decided by the plane, the sides grow to three points and the
        crown ends 85.1 mm off the truth. M2, which holds each point where it was started instead of to the plane,
        ends 109.7 mm off: the bound is their geometric mean, separation 1.14 each side (1.29 across), the least
        the ruling takes."""
        sides = pentagon(0.0, 0.35, twist=0.0)
        out = blocked_plate(*plate_traces([plate_camera(30)], sides), plane=ON_Y)
        self.assertEqual([corner["decided_by"] for corner in out["corners"]], ["plane"] * 5)
        self.assertEqual([corner["parallax_deg"] for corner in out["corners"]], [0.0] * 5)
        self.assertEqual([side["points"] for side in out["sides"]], [3] * 5)
        self.assertLess(off_plate(out, sides), 0.0966)

    def test_a_plane_far_off_square_on_to_its_one_view_is_refused(self):
        """M5: the guard promoted from the Paladin harness (paladin_limbs.plate, the 8 m pauldron). One view 64
        degrees off the plane's normal blocks the plate on it; at 68 degrees (cosine 0.375, under core.SQUARE) the
        plate is refused naming the corner, the trace and the angle. M5 blocks it."""
        sides = pentagon(0.0, twist=0.0)
        out = blocked_plate(*plate_traces([plate_camera(64)], sides), plane=ON_Y)
        self.assertLess(off_plate(out, sides), 1e-4)
        with self.assertRaisesRegex(core.ReferenceFitError, r"^plate\.corners\[0\] 'c0': the plane stands 67 degrees off square-on to the view of traces\[0\]"):
            blocked_plate(*plate_traces([plate_camera(68)], sides), plane=ON_Y)

    def spectre(self, name):
        fixture = json.loads((Path(__file__).resolve().parent / "fixtures" / "spectre_plates.json").read_text(encoding="utf-8"))
        plate = fixture["plates"][name]
        traces = [{"camera": trace["view"], **{key: trace[key] for key in ("from", "to", "side", "line")}, **({"frame": fixture["frames"]["hero"]} if trace["view"] == "hero" else {})} for trace in plate["traces"]]
        return fixture, plate, core.block_plate([(fixture["cameras"][trace["view"]], fixture["frames"][trace["view"]]) for trace in plate["traces"]], plate["plate"], traces, kit.sheet)

    def test_spectre_roof_and_cheek(self):
        """block-spectre, M1, M3, M6. SPECTRE's roof and cheek from no blocking (tests/fixtures/spectre_plates.json:
        the brow, ridge and chine are hand traces, the sides nobody traced are edges of the fitted cage). Roof: the
        brow's free corner is decided by the views (62.8 degrees, prior_share 0.054), the ridge's two by the mirror
        plane; the ridge, traced in the side view alone, is built 7.3 mm at most from the fitted ridge and the brow
        a median of 8.4 mm from the fitted brow (78.6 at most), in four points. M1 reads 27.7 and 18.9 (M4 19.8 on the brow): the bounds
        are the geometric means, separations 1.95 and 1.50 each side. Cheek: the jaw, where the two hand traces
        disagree by 0.27 m, stays on x = 0. M3 lands the roof's nose at x = -0.049 and the jaw at -0.140 and the
        cage's parser refuses both; M1 puts the cheek's skirt across the plane and it is refused; M6 refuses both
        at two points a side."""
        fixture, plate, out = self.spectre("roof")
        self.assertEqual([(corner["name"], corner["decided_by"]) for corner in out["corners"]], [("ridge_rear", "mirror"), ("nose", "mirror"), ("brow_rear", "views")])
        self.assertLess(out["corners"][2]["prior_share"], core.VIEWS / 1.2)
        self.assertGreater(out["corners"][2]["parallax_deg"], 60)
        ridge, brow, rear = crown_chains(out)
        self.assertEqual([side["points"] for side in out["sides"]], [2, 4, 2])
        self.assertLess(float(off_run(out, ridge, plate["reference"]["ridge"]).max()), 0.0142)
        self.assertLess(float(np.median(off_run(out, brow, plate["reference"]["brow"]))), 0.0126)
        verts = np.array(out["sheet"]["verts"])
        self.assertEqual(float(np.abs(verts[ridge, 0]).max()), 0.0)
        self.assertEqual(out["left_out"], [1, 3])  # the hero poses the hull 3 degrees down: fit_shell has one frame
        self.assertEqual([trace["run"] for trace in out["fit_traces"]], [{"verts": ridge}, {"verts": brow[::-1]}, {"verts": rear}])
        fixture, plate, out = self.spectre("cheek")
        self.assertEqual([(corner["name"], corner["decided_by"]) for corner in out["corners"]], [("chine_rear", "views"), ("jaw", "mirror"), ("chin", "mirror")])
        chine, seam, _ = crown_chains(out)
        self.assertEqual([float(x) for x in np.array(out["sheet"]["verts"])[seam, 0]], [0.0, 0.0])
        self.assertEqual(out["sheet"]["mirror"], True)
        self.assertEqual(out["sheet"]["poles"], [seam[0], seam[1], len(out["sheet"]["verts"]) - 1])

    def test_the_rendered_roof_blocks_from_traces_of_its_renders(self):
        """block-truth (Soul s1, real-readings-not-accuracy; Soul s2, bound-premise-seeded-by-truth), M3. SPECTRE's
        pass-3 roof, a hard mirrored cage of 11 known vertices, built by brokkr_kitbash.shell, rendered through
        SPECTRE's two solved cameras at the sheet's pixel size and its edges traced off the renders: one plate,
        one pair of views. The ridge is traced in the side view alone, the lip, the outer edge and the rear edge
        in the hero's mirrored half and in the side view, 62 degrees apart; the side view's pixel is 27.6 mm
        across at the plate, the hero's 11.6.

        The traces are the fixture's takes (tests/fixtures/spectre_truth.json says how): a search for the
        strongest brightness step across each edge, from a seed that is not on the answer. Six families of twelve
        draws: the truth's projection moved as one by 0.5, 1 and 1.5 px in a drawn direction (a 2.5 px window),
        and each of its vertices moved by a normal draw of 1 and 2 px (3.5 px) and of 3 px (6 px). Such a take's
        points stand 2.1 to 30.7 px from the truth's projection, 6.8 at the median: a stroke ends where it
        crosses its neighbours, and two that run nearly along each other cross far off. 62 of the 72 block (12,
        12, 11, 10, 10, 7 by family; nine are refused at a side not explained at six points, one at the cage's
        parser), every one with the ridge's six corners decided by the mirror plane and the outer edge's five by
        the views (prior_share 0.037 at most).

        What the takes read: a blocked plate's worst corner over its take's worst point x the coarser view's
        pixel is 1.18 at most (1.12, 1.16, 1.18, 1.04, 1.06, 1.11 by family), 33 to 929 mm, 142 at the median;
        the three draws that grow a side stand at 0.51, 0.75 and 1.08. That is no bound: a take's worst point is
        one far crossing, and it inflates the denominator (Soul s3, bound-is-the-takes-outliers). The bound is
        BOUND, set by test_every_point_as_far_off_bounds_the_rendered_roof, and the takes are held to it. M3
        lands the ridge off x = 0 and every take is refused. No bound is stated in the takes' rms: against the
        rms the same readings reach 5.3. A search seeded on the truth's projection itself is no reading: its
        2.5 px window ends its strokes 2.5 px off and its plate 39 mm off."""
        corners = ["ridge_rear", "r4", "r3", "r2", "r1", "nose", "a", "b", "c", "d", "e"]
        views, plate, traces, sides, (fixture, record) = rendered("roof", corners)
        middle = np.mean(list(record["truth"].values()), axis=0)
        pixel = max(float(np.linalg.norm(np.array(cam["C"]) - middle)) / cam["f"] for cam in fixture["cameras"].values())
        self.assertAlmostEqual(pixel, 0.0276, places=4)
        self.assertEqual(len(record["takes"]), 72)
        blocked = 0
        for take in range(len(record["takes"])):
            views, plate, traces, sides, _ = rendered("roof", corners, take=take)
            try:
                out = core.block_plate(views, plate, traces, kit.sheet)
            except core.ReferenceFitError:
                continue
            blocked += 1
            self.assertEqual([corner["decided_by"] for corner in out["corners"]], ["mirror"] * 6 + ["views"] * 5, take)
            self.assertLess(max(corner["prior_share"] for corner in out["corners"]), core.VIEWS / 1.2, take)
            self.assertGreater(min(corner["parallax_deg"] for corner in out["corners"][6:]), 59, take)
            self.assertEqual(max(abs(float(np.array(out["sheet"]["verts"])[chain[0], 0])) for chain in crown_chains(out)[:6]), 0.0, take)
            self.assertLess(off_rendered(out, sides)[0], self.BOUND * off_projection(fixture, record, take) * pixel, take)
        self.assertGreaterEqual(blocked, 52)

    BOUND = 2.08  # a blocked plate's worst corner, in its worst traced point x the coarser view's pixel: one plate, one pair of views
    FAR = [0, 107, 45, 33, 216, 300, 270, 165, 99, 150, 45, 30, 90, 270, 180, 285, 345, 270, 90, 240, 125, 184, 321, 279]  # degrees, a point: the worst a search found

    def test_every_point_as_far_off_bounds_the_rendered_roof(self):
        """block-bound (Soul s3, bound-is-the-takes-outliers, bound-families-left-out), M1. The worst a trace
        does for its worst point is to have no outlier: every point of every stroke the same d px off the
        truth's projection. No search, no renders: the rendered roof's truth drawn through its two cameras and
        moved. Each view moved as one, 12 directions by 12 at 1 px: all 144 block and the worst corner stands
        1.005 to 1.505 x d x the coarser view's pixel off (1.096 at the median; 1.504 and 1.502 at 2 and 3 px).
        M1 reads 2.865 there: BOUND, 2.08, is the geometric mean, separation 1.38 each side. Each stroke its own
        direction reaches 1.582 (a coordinate ascent over 12 and 36 directions, six starts) and each point its
        own 1.666 at 1 px and 1.659 at 3: FAR, a coordinate ascent over 8 directions from nine starts, which
        end at 1.57 to 1.65, the best refined over 24. FAR is the worst found, not the worst there is; BOUND
        stands 1.25 over it and claims no mutant there (M1 reads 1.994). The eight families of searched takes,
        40 fresh draws each, read 1.11 to 1.33 (docs/reference.md), every one under the 1.505."""
        corners = ["ridge_rear", "r4", "r3", "r2", "r1", "nose", "a", "b", "c", "d", "e"]
        _, _, _, _, (fixture, record) = rendered("roof", corners)
        middle = np.mean(list(record["truth"].values()), axis=0)
        pixel = max(float(np.linalg.norm(np.array(cam["C"]) - middle)) / cam["f"] for cam in fixture["cameras"].values())

        def reads(d, degrees):
            views, plate, traces, sides, _ = rendered("roof", corners, off=(d, degrees))
            return off_rendered(core.block_plate(views, plate, traces, kit.sheet), sides)[0] / (d * pixel)

        moved = [reads(1.0, [side if stroke["view"] == "side" else hero for stroke in record["strokes"] for _ in stroke["through"]])
                 for hero in range(0, 360, 30) for side in range(0, 360, 30)]
        self.assertLess(max(moved), self.BOUND)
        for d in (1.0, 3.0):
            self.assertLess(1.6, reads(d, self.FAR), d)  # still the far draw
            self.assertLess(reads(d, self.FAR), self.BOUND, d)

    def test_fairness_is_set_by_the_rendered_roof(self):
        """fair (Soul s1, fair-default-tuned-to-a-fit), F5, M4, M2. The rendered roof with four corners named
        (ridge_rear, nose, a, e), so the ridge and the outer edge are one side each and grow through their knees:
        from the traces as taken they grow to three points and stand 196.0 mm from the true edges at most, the
        hard knees cut by a run that reads as explained within tol (5.2 px is 144 mm in the side view). With every
        point 2 px off and the closing strokes moved 3 px, 24 draws: 15 block, and nine tenths of those stand
        within 196.9 mm. FAIR 0.5 reads 369.5 there, no fairness 394.0, M2 388.8: the bound is the geometric mean
        of 196.9 and 369.5, separation 1.37 each side. Over ten cells of known truth at 1 and 2 px (this roof four
        ways, and the bowed pentagon at 60 and 30 degrees and in one view) the mean of the cells' 90th percentiles
        reads 194, 184, 178, 178, 179, 186, 193, 196 mm at FAIR 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 1 and the
        worst draw 301, 275, 273, 272, 312, 382, 494, 577, over the draws that blocked: 19, 20, 23, 24, 24, 25,
        26, 27 of the 168 are refused and counted in neither. FAIR is flat from 0.1 to 0.3: 0.2 and 0.25
        tie here, and on Soul's seeds (verdict cut-trace-block.s3) 0.1, 0.15 and 0.2 read 196, 196, 195. 0.2 is
        kept as a point on that plateau, not a resolved lowest (docs/reference.md has all three sets). The roof's strokes here are the fixture's
        own, searched from the truth's projection, with the noise added on top. From exact traces weaker
        fairness is nearer the truth (the bowed pentagon: 41.6 mm at 0.2, 16.2 at 0.5, 12.1 with none); nobody
        traces exactly, and at 1 px the difference is 16 mm at 60 degrees and the other way at 30."""
        corners = ["ridge_rear", "nose", "a", "e"]
        views, plate, traces, sides, _ = rendered("roof", corners)
        out = core.block_plate(views, plate, traces, kit.sheet)
        self.assertEqual([side["points"] for side in out["sides"]], [3, 2, 3, 2])
        self.assertLess(off_rendered(out, sides)[1], 0.235)
        edges = []
        for seed in range(24):
            views, plate, traces, sides, _ = rendered("roof", corners, 2.0, 3.0, seed)
            try:
                edges.append(off_rendered(core.block_plate(views, plate, traces, kit.sheet), sides)[1])
            except core.ReferenceFitError:
                pass
        self.assertGreaterEqual(len(edges), 12)
        self.assertLess(sorted(edges)[math.ceil(0.9 * len(edges)) - 1], 0.270)

    def test_raptor_plate_from_two_views(self):
        """block-raptor (tests/fixtures/raptor_plates.json): the hull plate bearing RAPTOR's 27, its corners marked
        by eye in the hero (right flank) and in the SIDE view (left flank, side -1). The hero camera is solved
        from hull marks alone (the nose, both emitters, the plate's corners): the seven admit none under 25.1 px
        rms at 50 mm (the sheet's hero and SIDE view do not draw one rigid hull), where the first hero, solved
        from leg joints, stood 18.5 degrees from the SIDE view and drew the hull tens of pixels off. Through it
        the plate blocks from its two views: sight lines 33.9 to 40.1 degrees apart, every trace explained
        within 3.2 px, the corners on the right flank at x 0.87 to 1.72 m. The prior has 0.173 to 0.197 of each
        corner, under core.VIEWS by less than the margin, so the label is not asserted: on this sheet two views
        decide a flank corner only just. No truth exists for the plate and four of the camera's seven marks are
        its corners: this is two views agreeing, pinned as it read, not an accuracy."""
        fixture = json.loads((Path(__file__).resolve().parent / "fixtures" / "raptor_plates.json").read_text(encoding="utf-8"))
        solved = core.solve(fixture["world"], fixture["pixels"], fixture["box"], model="rolled", lens=50)
        self.assertGreater(solved["rms"], 20)
        self.assertLess(float(np.abs(np.array(solved["C"]) - fixture["cameras"]["hero"]["C"]).max()), 1e-6)
        traces = [{key: trace[key] for key in ("from", "to", "side", "line")} for trace in fixture["traces"]]
        out = core.block_plate([(fixture["cameras"][trace["view"]], EYE) for trace in fixture["traces"]], fixture["plate"], traces, kit.sheet)
        self.assertGreater(min(corner["parallax_deg"] for corner in out["corners"]), 30)
        self.assertLess(max(corner["prior_share"] for corner in out["corners"]), 1.2 * core.VIEWS)
        self.assertLess(max(trace["unexplained_px"] for side in out["sides"] for trace in side["traces"]), core.TOL / 1.2)
        self.assertEqual((out["plane"]["from"], [side["points"] for side in out["sides"]]), ("corners", [2] * 4))
        crown = np.array(out["sheet"]["verts"])[:4]
        self.assertTrue((crown[:, 0] > 0.8).all() and (crown[:, 0] < 1.8).all(), crown[:, 0])

    def test_paladin_plates_one_view_each(self):
        """block-paladin (tests/fixtures/paladin_plates.json). Paladin's 16 traced plates, each a polygon traced in
        one view with the plane the agent gave it: every corner is decided by the plane (prior_share 1.00 to 2.13:
        over 1 where the sight line leans on the plane), every side stays two points, and the crown is the one the
        harness lifted onto that plane, within 1 mm (its fit_shell read 0.65 to 1.0 on the same plates). None of
        the 16 planes stands over 66 degrees off its view at e688951 (ForearmL.Outer, 61.6, is the furthest): the
        guard is claimed by test_a_plane_far_off_square_on_to_its_one_view_is_refused. The thigh shields as
        partners, the left's polygon seen as the right's reflection in the left thigh's frame, are refused, a side
        19.0 px unexplained at six points: the sheet's two polygons are not one plate mirrored (their lifted corners
        stand 0.16 to 0.77 m apart), so no Paladin plate has a corner decided by a partner view here."""
        fixture = json.loads((Path(__file__).resolve().parent / "fixtures" / "paladin_plates.json").read_text(encoding="utf-8"))

        def block(name):
            plate = fixture["plates"][name]
            views = [(fixture["cameras"][trace["view"]], fixture["frames"][trace["frame"]]) for trace in plate["traces"]]
            return plate, core.block_plate(views, plate["plate"], [{key: trace[key] for key in ("from", "to", "side", "line")} for trace in plate["traces"]], kit.sheet, plane=plate.get("plane"))

        single = sorted(name for name in fixture["plates"] if name != "ThighShield.partners")
        self.assertEqual(len(single), 16)
        for name in single:
            plate, out = block(name)
            n = len(plate["plate"]["corners"])
            self.assertEqual(({corner["decided_by"] for corner in out["corners"]}, [side["points"] for side in out["sides"]], out["plane"]["from"]), ({"plane"}, [2] * n, "given"), name)
            self.assertGreater(min(corner["prior_share"] for corner in out["corners"]), 0.9, name)
            crown, lifted = np.array(out["sheet"]["verts"])[:n], np.array(plate["reference"]["crown"])  # the harness turned some crowns to face out: the same ring from another corner, or the other way round
            self.assertLess(min(float(np.abs(crown - np.roll(lifted[::way], turn, axis=0)).max()) for way in (1, -1) for turn in range(n)), 0.001, name)
        with self.assertRaisesRegex(core.ReferenceFitError, r"^the side from 'c0' to 'c1' is not explained at 6 points, the most a side is given: traces\[0\] is not explained"):
            block("ThighShield.partners")

    def test_the_blocking_goes_to_the_parser_and_to_fit_shell(self):
        """block-then-fit without Blender (tests/live/reference_block.py builds it): the sheet is one the cage's
        parser takes, fit_traces name each side as a run of authored vertices, and fit_sheet takes both. On the
        straight plate fit_shell's own prior moves no point 5 mm (2.2 at most: the plane had drawn the twisted
        corners in); on the bowed plate it moves the grown points up to 74 mm, back toward the bow fairness held in."""
        cams = [plate_camera(0), plate_camera(60)]
        for sides, most in ((pentagon(0.0), 0.005), (pentagon(0.08, 0.35), 0.09)):
            views, traces = plate_traces(cams, sides)
            out = blocked_plate(views, traces)
            self.assertEqual((len(out["fit_traces"]), out["left_out"]), (10, []))
            self.assertEqual(set(out["fit_traces"][0]), {"camera", "run", "side", "line"})
            fit = core.fit_sheet(out["sheet"], kit.sheet(out["sheet"]), EYE, out["fit_traces"], [cam for cam, _ in views])
            self.assertLess(max(point["moved_m"] for point in fit["points"]), most)
            self.assertLess(len(json.dumps(out, separators=(",", ":"))), core.RESULT_LIMIT)

    def test_block_refusals_name_their_field(self):
        """block-refusals."""
        cams = [plate_camera(0), plate_camera(60)]
        views, traces = plate_traces(cams, pentagon(0.0))

        def refused(pattern, views_=views, traces_=traces, plate=None, parse=None, **more):
            with self.assertRaisesRegex(core.ReferenceFitError, pattern):
                core.block_plate(views_, plate or {"corners": PLATE}, traces_, parse or kit.sheet, **more)

        keep = [k for k, trace in enumerate(traces) if trace["from"] != "c2"]
        refused(r"^the side from 'c2' to 'c3' is traced in no view", [views[k] for k in keep], [traces[k] for k in keep])
        keep = [k for k, trace in enumerate(traces) if trace["from"] not in ("c1", "c2")]
        refused(r"^plate\.corners\[2\] 'c2': no trace ends at it", [views[k] for k in keep], [traces[k] for k in keep])
        refused(r"^traces\[0\]\.from 'c0' and \.to 'c2' are not consecutive corners", traces_=[{**traces[0], "to": "c2"}] + traces[1:])
        refused(r"^traces\[0\]\.from and \.to must name corners", traces_=[{**traces[0], "to": "c9"}] + traces[1:])
        refused(r"^traces\[3\]\.camera 'View1' is no camera of this plate", views[:3] + [(None, EYE)] + views[4:])
        refused(r"^traces\[1\]\.frame must be a 4 x 4 that only turns and moves", views[:1] + [(cams[1], (2 * np.eye(4)).tolist())] + views[2:])
        refused(r"^traces\[2\]\.side must be 1, or -1", traces_=traces[:2] + [{**traces[2], "side": 2}] + traces[3:])
        refused(r"^traces\[2\]\.line must be two or more", traces_=traces[:2] + [{**traces[2], "line": [[1, 2]]}] + traces[3:])
        refused(r"^traces\[2\] must be \{camera, box, frame, from, to, side, line\}", traces_=traces[:2] + [{**traces[2], "run": {}}] + traces[3:])
        refused(r"^plate\.corners must be three or more different names", plate={"corners": ["a", "b"]})
        refused(r"^plate\.seam must name two or more corners next to each other", plate={"corners": PLATE, "mirror": True, "seam": ["c0"]})
        refused(r"^plate\.seam must name two or more corners next to each other", plate={"corners": PLATE, "seam": ["c0", "c1"]})
        refused(r"^plane must be \{point: \[x, y, z\], normal: \[x, y, z\]\}", plane={"point": [0, 0, 0], "normal": [0, 0, 0]})

        def no(document):
            raise kit.KitError("sheet.verts[0] is not to its taste")

        refused(r"^sheet: the cage's parser does not take the plate as blocked \(sheet\.verts\[0\] is not to its taste\)", parse=no)
        long = [{**trace, "line": core.resampled(np.array(trace["line"]), 160).round(1).tolist()} for trace in traces]
        refused(r"^traces: the sheet and its report could be about \d+ characters, over the 16000", traces_=long)
        # a mirrored plate's corner drawn across the mirror plane from the others
        P, names = np.array([[0, 0, 0.5], [0, 0, -0.5], [0.5, 0.1, -0.4], [-0.05, 0.1, 0.4]]), ["a", "b", "c", "d"]
        mirrored = [{"from": names[i], "to": names[(i + 1) % 4], "side": 1, "line": core.project(cam, P[[i, (i + 1) % 4]]).tolist()} for i in range(4) for cam in cams]
        refused(r"^plate\.corners\[3\] 'd' starts at x = -0\.050, across the mirror plane", [(cam, EYE) for _ in range(4) for cam in cams], mirrored, {"corners": names, "mirror": True, "seam": ["a", "b"]})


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
        self.assertEqual([row["name"] for row in self.document["actions"]], ["brokkr_reference.solve_camera", "brokkr_reference.flow_score", "brokkr_reference.fit_shell", "brokkr_reference.block_plate"])
        self.assertEqual(source.count("bl_idname = "), 4)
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
        fit = {**self.envelope, "action": "brokkr_reference.fit_shell", "object_name": "Plate", "traces": "[{}]"}
        self.assertEqual((at.validate(fit, self.host)["share"], at.validate(fit, self.host)["tol"]), (0.1, core.TOL))
        for bad in ({"tol": 0}, {"share": 11}, {"traces": ""}, {"object_name": "x" * 64}):
            with self.assertRaises(at.IntentInvalid):
                at.validate({**fit, **bad}, self.host)
        block = {**self.envelope, "action": "brokkr_reference.block_plate", "frame_object": "Frame", "plate": "{}", "traces": "[{}]"}
        self.assertEqual((at.validate(block, self.host)["share"], at.validate(block, self.host)["tol"], at.validate(block, self.host)["plane"]), (0.1, core.TOL, ""))
        for bad in ({"tol": 0}, {"share": 11}, {"traces": ""}, {"plate": ""}, {"frame_object": "x" * 64}, {"plane": "x" * 201}):
            with self.assertRaises(at.IntentInvalid):
                at.validate({**block, **bad}, self.host)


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

    def test_fit_shell_never_writes_the_request_and_nothing_here_searches_a_correspondence(self):
        """The cut's negative patterns: brokkr_kitbash.shell is the cage's one writer, and no point's depth is
        decided by matching trace points to each other."""
        for path in (SURFACE / "brokkr_reference").glob("*.py"):
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"def pair|_smoothest|cage_through|on_plane|epipolar", text), path.name)
            self.assertIsNone(re.search(r"SHELL\] *=|kit_shell\"\] *=|\.data\.vertices|foreach_set|from_pydata", text), path.name)

    def test_no_other_package_names_this_one(self):
        for package in ("brokkr_kitbash", "brokkr_rig", "brokkr_bridge", "brokkr_mesh_polish"):
            for path in (SURFACE / package).rglob("*.py"):
                self.assertNotIn("brokkr_reference", path.read_text(encoding="utf-8"), str(path))


if __name__ == "__main__":
    unittest.main()
