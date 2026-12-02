"""Checks of ramfit under plain Python: python test_ramfit.py. Each case is a ram whose answer is known by hand."""
import math

import numpy as np

import ramfit as R

X, O = (1.0, 0.0, 0.0), (0.0, 0.0, 0.0)


def close(a, b, tol=1e-6):
    return abs(a - b) <= tol


def test_lengths_by_hand():
    # hinge about x at the origin; a at (0, -0.3, 1), b at (0, -0.3, -1) at rest. Turning the child by t moves b
    # on a circle of radius hypot(0.3, 1); at 0 the length is 2.
    f = R.fit(O, X, (0, -0.3, 1.0), (0, -0.3, -1.0), 0, 0, R.Ram(0.05), steps=1)
    assert close(f.l_min, 2.0) and close(f.l_max, 2.0)
    # lever arm at rest: the ram runs along z at y = -0.3, so its arm about x is 0.3
    assert close(f.arm_min, 0.3), f.arm_min
    f = R.fit(O, X, (0, -0.3, 1.0), (0, -0.3, -1.0), -60, 0, R.Ram(0.05))
    eye = R.turned(np.zeros(3), np.array(X), (0, -0.3, -1.0), -60)
    assert close(f.l_min, float(np.linalg.norm(eye - np.array((0, -0.3, 1.0)))))
    assert f.ok, f.report()
    assert close(f.barrel + f.ram.e_a + f.ram.e_b + f.ram.over, f.l_min)
    pose = f.at(0.0)
    assert close(pose["extension"], f.travel + f.ram.over), pose


def test_stroke_refused():
    # seats close to the hinge on a wide range: the travel exceeds what the closed length holds
    f = R.fit(O, X, (0, -0.25, 0.3), (0, -0.25, -0.3), -120, 0, R.Ram(0.05))
    assert not f.ok and any(w.startswith("stroke") for w in f.why), f.report()
    # the same seats with a trunnion mount hold more stroke
    g = R.fit(O, X, (0, -0.25, 0.3), (0, -0.25, -0.3), -120, 0, R.Ram(0.05, tail=0.25))
    assert g.barrel > f.barrel + 0.3


def test_toggle_refused():
    # a ram whose line crosses the hinge axis inside the range has a dead centre
    f = R.fit(O, X, (0, 0.0, 1.0), (0, 0.2, -1.0), -40, 40, R.Ram(0.04))
    assert f.arm_sign == 0 and any(w.startswith("toggle") for w in f.why), f.report()


def test_clash_and_which():
    pin = ("capsule", (-0.5, 0, 0), (0.5, 0, 0), 0.2)
    f = R.fit(O, X, (0, -0.3, 1.0), (0, -0.3, -1.0), -60, 0, R.Ram(0.05), obstacles_a=[pin])
    assert f.ok and f.clear_min > 0, f.report()
    fat = ("capsule", (-0.5, 0, 0), (0.5, 0, 0), 0.3)
    f = R.fit(O, X, (0, -0.3, 1.0), (0, -0.3, -1.0), -60, 0, R.Ram(0.05), obstacles_a=[fat])
    assert not f.ok and any(w.startswith("clash") for w in f.why), f.report()
    # an obstacle that turns with the child is the same obstacle, turned, on the parent
    p, q = np.array((-0.2, -0.6, -0.9)), np.array((0.2, -0.6, -0.5))
    for angle in (-50.0, 0.0, 35.0):
        on_child = R.fit(O, X, (0, -0.3, 1.0), (0, -0.3, -1.0), angle, angle, R.Ram(0.05), obstacles_b=[("capsule", p, q, 0.1)], steps=1)
        moved = ("capsule", R.turned(np.zeros(3), np.array(X), p, angle), R.turned(np.zeros(3), np.array(X), q, angle), 0.1)
        on_parent = R.fit(O, X, (0, -0.3, 1.0), (0, -0.3, -1.0), angle, angle, R.Ram(0.05), obstacles_a=[moved], steps=1)
        assert close(on_child.clear_min, on_parent.clear_min, 1e-9), (angle, on_child.clear_min, on_parent.clear_min)
    box = ("box", (-0.2, -0.36, -0.2), (0.2, -0.2, 0.2))
    assert R.fit(O, X, (0, -0.3, 1.0), (0, -0.3, -1.0), -10, 0, R.Ram(0.05), obstacles_a=[box]).clear_min < 0


def test_search_and_why():
    ram = R.Ram(0.05)
    seats_a = R.grid((0, -0.5, 0.4), (0, -0.2, 1.2), (1, 3, 5))
    seats_b = R.grid((0, -0.5, -1.2), (0, -0.2, -0.4), (1, 3, 5))
    s = R.search(O, X, seats_a, seats_b, -70, 0, ram, obstacles_a=[("capsule", (-0.5, 0, 0), (0.5, 0, 0), 0.18)])
    assert s.found and s.best.ok and s.fits < s.tried and s.tally, s.report()
    for a in seats_a:        # no fitting pair has a larger least arm
        for b in seats_b:
            f = R.fit(O, X, a, b, -70, 0, ram, obstacles_a=[("capsule", (-0.5, 0, 0), (0.5, 0, 0), 0.18)])
            assert not f.ok or f.arm_min <= s.best.arm_min + 1e-9
    none = R.search(O, X, [(0, -0.1, 0.2)], [(0, -0.1, -0.2)], -100, 0, ram)
    assert not none.found and none.tally and "no seat pair" in none.report(), none.report()


def test_envelope_holds_the_ram():
    f = R.fit(O, X, (0, -0.3, 1.0), (0, -0.3, -1.0), -60, 0, R.Ram(0.05))
    for frame in ("a", "b"):
        pts = f.envelope(frame, margin=0.02)
        lo, hi = pts.min(axis=0), pts.max(axis=0)
        for base, eye in f.sweep(frame, 31):
            for t in np.linspace(0, 1, 9):
                p = base + (eye - base) * t
                assert (p >= lo - 1e-9).all() and (p <= hi + 1e-9).all()
    assert close(np.linalg.norm(f.sweep("b")[0][1] - np.array((0, -0.3, -1.0))), 0.0)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
