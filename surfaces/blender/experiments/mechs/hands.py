"""Hands for the joint library: every finger joint is one hinge, the thumb's first joint is one swing across the
palm, and a hand closes by `curl` (0 open, 1 closed). Registered into joints.MECHS; the range of motion of a hand
is its curl, written as 0..100.

One builder, hand(), and the concept hands as parameter sets of it: R-3's utility hand, Seraph's fist, Kestrel's
long manipulator and MCR-3's three-fingered gripper.
"""
import math

from mathutils import Matrix, Vector

import jointlib as J
from jointlib import X, Y, Z
from joints import mech


def hand(rig, curl, fingers=4, phalanges=3, length=0.5, width=0.1, palm=(0.46, 0.14, 0.36), thumb=0.3, cuff=(0.4, 0.34, 0.3), plate="olive", plates=True,
         knuckle_guard=0.0, bend=(75.0, 85.0, 60.0), spread=4.0, taper=0.82, wrist=0.0, finger_gap=0.012):
    """A hand under a forearm cuff. The palm hangs from a wrist pin (axis x, `wrist` degrees); each finger is
    `phalanges` links on parallel pins, each closing bend[k] * curl degrees toward the palm's face (+y); the
    thumb swings across the palm about its own base axis (along the fingers) and then closes on two pins.
    `plates` puts an armor plate on the back of every phalanx and the palm; knuckle_guard is the depth of a
    plate standing over the first knuckles."""
    pw, pt, ph = palm
    fore = rig.root
    fore.box("gunmetal", (0, 0, 0.12 + cuff[2] / 2), (cuff[0] * 0.7, cuff[1] * 0.7, cuff[2]))
    fore.box(plate, (0, 0, 0.2 + cuff[2] / 2), cuff, 0.05)
    fore.cyl("machine", (0, 0, 0.0), 0.07, pw * 0.5)
    hand_ = rig.link("palm", angle=wrist)
    hand_.box("gunmetal", (0, 0, -0.06 - ph / 2), (pw, pt, ph))
    for s in (-1, 1):
        hand_.box("gunmetal", (s * pw * 0.36, 0, -0.03), (pw * 0.14, pt * 0.9, 0.16))
    if plates:
        hand_.box(plate, (0, -pt / 2 - 0.02, -0.06 - ph / 2), (pw * 0.94, 0.035, ph * 0.86), 0.02)
    z0 = -0.06 - ph
    if knuckle_guard:
        hand_.box(plate, (0, -pt / 2 - 0.035, z0 - 0.02), (pw * 1.02, knuckle_guard, 0.16), 0.03)
    pitch = pw / fingers
    lens = [length * f for f in ((0.44, 0.33, 0.23) if phalanges == 3 else (0.56, 0.44))]
    for i in range(fingers):
        x = -pw / 2 + pitch * (i + 0.5)
        fan = -spread * (i - (fingers - 1) / 2)
        parent, z, w = hand_, z0, min(width, pitch - finger_gap)
        base = rig.link(f"f{i}fan", hand_, (x, 0, z), Y, fan)      # the finger's fixed fan: built in, not a freedom
        parent = base
        for k in range(phalanges):
            ph_ = rig.link(f"f{i}p{k}", parent, (x, 0, z), X, bend[k] * curl)
            ln, wk = lens[k], w * taper ** k
            ph_.cyl("machine", (x, 0, z), wk * 0.52, wk * 1.02, X, 14)
            ph_.box("gunmetal", (x, 0, z - ln * 0.5), (wk * 0.84, wk * 0.9, ln * 0.82))
            if plates:
                ph_.box(plate, (x, -wk * 0.5 - 0.012, z - ln * 0.52), (wk * 0.98, 0.028, ln * 0.7), 0.012)
            if k == phalanges - 1:
                ph_.box("rubber", (x, wk * 0.3, z - ln * 0.62), (wk * 0.7, wk * 0.4, ln * 0.5))
            parent, z = ph_, z - ln
    if thumb:
        p0 = Vector((pw / 2 + 0.01, pt * 0.15, -0.06 - ph * 0.3))
        splay = 50.0
        d = Vector((math.sin(math.radians(splay)), 0, -math.cos(math.radians(splay))))
        swing = rig.link("thumb0", hand_, p0, Z, 75.0 * curl)       # opposition: the thumb comes round to face the palm
        swing.cyl("machine", p0, 0.5 * width + 0.02, width * 1.2, Z, 14)
        tilt = Matrix.Rotation(math.radians(-splay), 4, "Y")
        parent, p, w = swing, p0, width * 1.05
        for k, ln in enumerate((thumb * 0.55, thumb * 0.45)):
            if k:
                parent = rig.link(f"thumb{k}", parent, p, Y, 60.0 * curl)
                parent.cyl("machine", p, w * 0.5, w, Y, 14)
            parent.box("gunmetal", p + d * ln * 0.5, (w * 0.9, w * 0.85, ln * 0.84), rot=tilt)
            if plates:
                parent.box(plate, p + d * ln * 0.5 + Vector((d.z, 0, -d.x)) * -(w * 0.5 + 0.012), (0.028, w * 0.95, ln * 0.7), 0.01, rot=tilt)
            p = p + d * ln
    rig.note(f"{fingers} fingers x {phalanges} pins + thumb ({'swing + 2 pins' if thumb else 'none'}); every joint one axis; curl {curl:.2f}")


def _curl(angle):
    return max(0.0, min(1.0, angle / 100.0))


@mech("hands", "r3_hand", 0.0, 100.0, rom=(28, 8), concept=(48.0, 108.0, 4.0), spacing=1.1, sheet="R-3")
def utility_hand(rig, angle, length=0.62, width=0.1):
    """R-3, LEFT MANIPULATOR (utility hand): four three-pin fingers and a thumb under a boxy cuff, a plate on the
    back of every phalanx, rubber pads on the tips."""
    hand(rig, _curl(angle), 4, 3, length, width)


@mech("hands", "seraph_fist", 0.0, 100.0, rom=(28, 8), concept=(55.0, 116.0, 6.0), spacing=1.5, sheet="SERAPH")
def fist(rig, angle, length=0.56, width=0.15):
    """SERAPH, the hands of the rear view: a fist. Four thick two-pin fingers and a short thumb, a deep plate
    standing over the knuckles, the palm as wide as the forearm's cuff."""
    hand(rig, _curl(angle), 4, 2, length, width, palm=(0.62, 0.22, 0.32), thumb=0.34, cuff=(0.62, 0.52, 0.34), plate="khaki", knuckle_guard=0.07,
         bend=(88.0, 95.0), spread=2.0, taper=0.9)


@mech("hands", "kestrel_hand", 0.0, 100.0, rom=(28, 8), concept=(22.0, 150.0, 4.0), spacing=1.2, sheet="KESTREL")
def manipulator(rig, angle, length=0.72, width=0.075):
    """KESTREL, MANIPULATOR: a long, narrow hand; four slim three-pin fingers fanned a little apart, bare
    machinery with plates only on the palm's back and the first phalanges."""
    hand(rig, _curl(angle), 4, 3, length, width, palm=(0.4, 0.1, 0.34), thumb=0.34, cuff=(0.34, 0.3, 0.3), spread=7.0, bend=(60.0, 80.0, 60.0), taper=0.8)


@mech("hands", "mcr3_hand", 0.0, 100.0, rom=(28, 8), concept=(70.0, 118.0, 6.0), spacing=1.3, sheet="MCR-3")
def gripper(rig, angle, length=0.5, width=0.14):
    """MCR-3, LEFT ARM (laser emitter / manipulator): a three-fingered gripper under the emitter's box, thick
    three-pin fingers that close into a hook, and a thumb opposite."""
    hand(rig, _curl(angle), 3, 3, length, width, palm=(0.48, 0.18, 0.3), thumb=0.3, cuff=(0.5, 0.5, 0.36), bend=(70.0, 85.0, 70.0), spread=3.0, taper=0.88)
