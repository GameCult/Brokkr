"""Concept to skeleton: where a concept sheet's joints are, as ratios of the figure's height, and the same of a build.
Plain Python; no Blender, no Pillow. Used three ways:

  python skeleton.py <name>     prints the solved skeleton of concepts.json[<name>]["skeleton"]
  skeleton.solve(name)          the build lays itself on it (mechlib.lay turns it into a biped() cfg)
  skeleton.table(concept, ours) the proportions sheet and the build log print one against the other

concepts.json holds, per mech, "skeleton": {"unit": sheet width the pixels are in, "height_m", "views": {"rear":
{"ground": y of the soles, "top": y of the highest point, "joints": {name: [x, y]}}, "hero": {...}}}. Joints are the
mech's own left and right (hip_l is its left hip): shoulder, elbow, wrist, hip, knee, ankle per side, and waist.
They are marked by hand on the sheet, to about 8 px.

solve() takes heights and half-spans from the rear view, which the sheets draw nearly square-on, and averages the
two sides. It gives no depth: the hero views are wide-angle and close, and an orthographic solve of them put the
knees 1.2 m behind the hips (tried, removed). How far a knee or an elbow stands forward is the build's pose; the
hero view judges it in the image, where table() compares the build's projected joints with the marked ones."""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = ("shoulder", "elbow", "wrist", "hip", "knee", "ankle")
SEGMENTS = (("thigh", "hip", "knee"), ("shin", "knee", "ankle"), ("upper arm", "shoulder", "elbow"), ("forearm", "elbow", "wrist"))


def spec(name):
    return json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))[name]["skeleton"]


def ratios(view):
    """One view's joints as (across, up) in figure heights: across from the midpoint of the hips, positive to the
    image's right; up from the ground line."""
    h = view["ground"] - view["top"]
    j = view["joints"]
    x0 = (j["hip_l"][0] + j["hip_r"][0]) / 2
    return {k: ((x - x0) / h, (view["ground"] - y) / h) for k, (x, y) in j.items()}


def solve(name):
    """{"height", "joints": {hip: [x, z], ...} in metres for the mech's right side (x positive; mirror for the
    left), "ratios": {"rear": ..., "hero": ...}}. Origin on the ground under the middle of the hip axis."""
    s = spec(name)
    H = s["height_m"]
    rear, hero = ratios(s["views"]["rear"]), ratios(s["views"]["hero"])
    joints = {k: [H * (rear[k + "_r"][0] - rear[k + "_l"][0]) / 2, H * (rear[k + "_l"][1] + rear[k + "_r"][1]) / 2] for k in PAIRS if k + "_l" in rear}
    joints["waist"] = [0.0, H * rear["waist"][1]]
    return {"height": H, "joints": joints, "ratios": {"rear": rear, "hero": hero}}


def cant(sk):
    """The leg's lean outward, in degrees, read off a solved skeleton: the angle from plumb of the line from hip to
    ankle in the rear view. A mech whose feet stand wider than its hips has canted hips (mechlib.biped's hip_cant)."""
    hip, ankle = sk["joints"]["hip"], sk["joints"]["ankle"]
    return math.degrees(math.atan2(ankle[0] - hip[0], hip[1] - ankle[1]))


def lengths(r):
    """Segment lengths of one view's ratios, mean of the two sides, in figure heights."""
    return {name: sum(math.dist(r[a + s], r[b + s]) for s in ("_l", "_r")) / 2 for name, a, b in SEGMENTS if a + "_l" in r and b + "_l" in r}


def table(concept, ours):
    """Lines comparing two ratio sets of one view: per joint (mean of the sides) the height and the span, then
    the segment lengths. A joint one of the sets does not mark is left out (a rear view hides the wrists).
    Returns (lines, worst absolute difference)."""
    lines, worst = [f"{'':10s} {'concept':>8s} {'ours':>8s} {'diff':>7s}"], 0.0

    def row(label, c, o):
        nonlocal worst
        worst = max(worst, abs(o - c))
        lines.append(f"{label:10s} {c:8.3f} {o:8.3f} {o - c:+7.3f}")
    both = [k for k in PAIRS if k + "_l" in concept and k + "_l" in ours]
    for k in both:
        row(k + " up", (concept[k + "_l"][1] + concept[k + "_r"][1]) / 2, (ours[k + "_l"][1] + ours[k + "_r"][1]) / 2)
    row("waist up", concept["waist"][1], ours["waist"][1])
    for k in both:
        row(k + " span", abs(concept[k + "_r"][0] - concept[k + "_l"][0]), abs(ours[k + "_r"][0] - ours[k + "_l"][0]))
    lc, lo = lengths(concept), lengths(ours)
    for name in lc:
        if name in lo:
            row(name, lc[name], lo[name])
    return lines, worst


if __name__ == "__main__":
    sk = solve(sys.argv[1])
    print(f"{sys.argv[1]}: height {sk['height']} m")
    for k, (x, z) in sk["joints"].items():
        print(f"  {k:9s} x {x:5.2f}  z {z:5.2f}   z/H {z / sk['height']:.3f}  x/H {x / sk['height']:.3f}")
    for name in lengths(sk["ratios"]["rear"]):
        print(f"  {name:9s} rear-view length {lengths(sk['ratios']['rear'])[name]:.3f} H, {lengths(sk['ratios']['rear'])[name] * sk['height']:.2f} m")
