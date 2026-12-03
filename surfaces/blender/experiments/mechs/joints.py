"""A library of joint and articulation mechanisms, each drawn from an inset or a hero view of the nine concept sheets.

Every mechanism is a function (rig, angle, **params) that builds itself posed at `angle` on a jointlib.Rig, and is
registered in MECHS with its family, the concept crop it answers (joint_crops.json), its range of motion and the
views joint_bench.py renders it from. One axis at a time: a joint with two freedoms is two links in series, and
there is no ball joint anywhere. hands.py adds the hands to the same registry.

Families: yoke and clevis; sleeve hinge; trunnion; slew ring with pinion drives; rams in recesses; cable and
tendon; bellows and boots; armoured hinge covers. Rams are seated by Rig.drive (ramfit), never by eye.
"""
import math

from mathutils import Matrix, Vector

import jointlib as J
from jointlib import X, Y, Z, pol
import ramfit

MECHS = {}


def mech(family, crop, lo, hi, rom=(90.0, 6.0), concept=(0.0, 60.0, 8.0), spacing=1.7, sheet=""):
    """Register a mechanism: its family, concept crop, range lo..hi (degrees), the ROM view (azimuth, elevation),
    the concept-matched pose and view (angle, azimuth, elevation), and how far apart its three poses stand."""
    def wrap(fn):
        MECHS[fn.__name__] = {"fn": fn, "family": family, "crop": crop, "lo": lo, "hi": hi, "rom": rom, "concept": concept, "spacing": spacing, "sheet": sheet}
        return fn
    return wrap


def hub(r, w):
    """A hinge barrel as an obstacle for the ram solver."""
    return ("capsule", (-w / 2, 0, 0), (w / 2, 0, 0), r)


def limb(link, z0, z1, w=0.3, d=0.32, plate="olive", core="gunmetal", front=0.06, sides=0.05, back=0.0, ch=0.035, inset=0.08):
    """A limb stub from z0 to z1: a frame core and armor plates stood off its front, sides and back."""
    zc, h = (z0 + z1) / 2, abs(z1 - z0)
    link.box(core, (0, 0, zc), (w, d, h))
    if front:
        link.box(plate, (0, d / 2 + front / 2 + 0.015, zc), (w + 0.08, front, h - inset), ch)
    if back:
        link.box(plate, (0, -d / 2 - back / 2 - 0.015, zc), (w + 0.08, back, h - inset), ch)
    if sides:
        for s in (-1, 1):
            link.box(plate, (s * (w / 2 + sides / 2 + 0.012), 0, zc), (sides, d - 0.04, h - inset * 1.6), ch * 0.6)


# --- yoke and clevis ---------------------------------------------------------------------------------------------

@mech("yoke and clevis", "r3_knee", -62.0, 0.0, rom=(-80, 4), concept=(-28.0, -118.0, 2.0), spacing=1.9, sheet="R-3")
def clevis_knee(rig, angle, r=0.25, gap=0.22, cheek=0.07, bore=0.042, cap=0.19):
    """R-3, KNEE ASSEMBLY (hydraulic actuators): the thigh ends in a tongue, the shin in a fork of two teardrop
    cheeks pinned through it, a bolted disc cap on each cheek, and one ram behind the knee from a clevis on the
    thigh's back to a clevis on the shin's, with a hose looping past the hub."""
    thigh, shin = rig.root, rig.link("shin", angle=angle)
    limb(thigh, 0.3, 1.15, 0.26, 0.28, sides=0.0)
    thigh.box("gunmetal", (0, 0, 0.2), (gap - 0.03, 0.24, 0.4)).cyl("machine", (0, 0, 0), r * 0.9, gap - 0.03)
    half = gap / 2 + cheek
    outline = [(r * math.cos(math.radians(a)), r * math.sin(math.radians(a))) for a in range(0, 181, 15)] + [(-0.12, -0.95), (0.12, -0.95)]
    for s in (-1, 1):
        shin.xplate("gunmetal", outline, s * gap / 2, s * half)
        shin.cap("machine", (s * half, 0, 0), cap, X * s, bolts=8)
    shin.box("gunmetal", (0, 0, -0.72), (gap, 0.22, 0.46))
    shin.box("olive", (0, 0.15, -0.62), (2 * half + 0.06, 0.06, 0.58), 0.03)
    for s in (-1, 1):
        shin.box("olive", (s * (half + 0.03), 0.0, -0.62), (0.045, 0.2, 0.5), 0.02)
    seats_a = ramfit.grid((0, -0.36, 0.45), (0, -0.24, 1.05), (1, 3, 6))
    seats_b = ramfit.grid((0, -0.34, -0.85), (0, -0.2, -0.35), (1, 3, 6))
    rig.drive("knee", shin, seats_a, seats_b, bore, [hub(r, gap), ("box", (-0.13, -0.14, 0.3), (0.13, 0.14, 1.15))],
              [("box", (-half, -0.11, -0.95), (half, 0.11, -0.49))], toward_a=Y, toward_b=Y, reach_a=0.3, reach_b=0.3)
    J.hose(thigh, "rubber", (0.1, -0.15, 0.5), -Y, thigh.see(shin, (0.1, -0.12, -0.45)), thigh.see(shin, (0, -1, 0)) - thigh.see(shin, (0, 0, 0)), 0.018)


@mech("yoke and clevis", "kestrel_foot_rear", -28.0, 28.0, rom=(90, 4), concept=(0.0, 172.0, 6.0), spacing=2.0, sheet="KESTREL")
def yoke_ankle(rig, angle, r=0.22, span=0.5, arm=0.06, bore=0.04):
    """KESTREL, FOOT (REAR): the shin's strut ends in a yoke whose two arms come down outside a wide ankle drum
    carried by the foot, a disc cap on each arm, and a single ram down the back of the strut to a horn on the heel."""
    shin, foot = rig.root, rig.link("foot", angle=angle)
    limb(shin, 0.5, 1.4, 0.2, 0.24, sides=0.0, back=0.0)
    shin.box("gunmetal", (0, 0, 0.47), (span + 2 * arm, 0.26, 0.14))
    outline = [(0.17 * math.cos(math.radians(a)), 0.17 * math.sin(math.radians(a))) for a in range(180, 361, 15)] + [(0.13, 0.46), (-0.13, 0.46)]
    for s in (-1, 1):
        shin.xplate("gunmetal", outline, s * span / 2, s * (span / 2 + arm))
        shin.cap("machine", (s * (span / 2 + arm), 0, 0), 0.15, X * s, bolts=6)
    foot.cyl("machine", (0, 0, 0), r, span - 0.04)
    for x in (-0.15, 0.0, 0.15):
        foot.cyl("gunmetal", (x, 0, 0), r + 0.015, 0.03)
    foot.box("gunmetal", (0, 0.05, -0.27), (span - 0.1, 0.5, 0.16))
    foot.hull("olive", [(0.2, 0.25, -0.2), (0.2, 0.25, -0.38), (0.16, 0.85, -0.38), (0.14, 0.8, -0.27), (0.06, 0.25, -0.2), (0.06, 0.25, -0.38), (0.06, 0.85, -0.38), (0.06, 0.8, -0.27)], mirror=True)
    foot.box("olive", (0, -0.28, -0.3), (0.34, 0.26, 0.16), 0.04)
    foot.box("gunmetal", (0, -0.42, -0.2), (0.12, 0.16, 0.2), tag="trim")
    seats_a = ramfit.grid((0, -0.3, 0.6), (0, -0.2, 1.3), (1, 2, 6))
    seats_b = ramfit.grid((0, -0.5, -0.12), (0, -0.4, -0.04), (1, 2, 2))
    rig.drive("ankle", foot, seats_a, seats_b, bore, [("box", (-0.1, -0.12, 0.5), (0.1, 0.12, 1.4)), ("box", (-0.31, -0.13, 0.4), (0.31, 0.13, 0.54))],
              [hub(r + 0.015, span)], toward_a=Y, toward_b=-Z)


@mech("yoke and clevis", "seraph_elbow", 0.0, 62.0, rom=(90, 4), concept=(8.0, 20.0, 4.0), spacing=2.2, sheet="SERAPH")
def fork_elbow(rig, angle, r=0.2, twin=0.34, bore=0.05, collar=(0.86, 0.74, 0.95), collar_mat="khaki"):
    """SERAPH, the left elbow of the hero view: the forearm's armor is a deep collar; the upper arm's ribbed spine
    runs down into it to the elbow pin, flanked by twin rams whose rod eyes are seated inside the collar. The
    collar's recess is cut from the rams' sweep, so they clear it through the whole range."""
    arm, fore = rig.root, rig.link("forearm", angle=angle)
    arm.box("gunmetal", (0, 0, 0.62), (0.2, 0.3, 1.1))
    for k in range(9):
        arm.box("machine", (0, 0.16, 0.2 + 0.1 * k), (0.2, 0.05, 0.05))
    arm.box("khaki", (0, -0.03, 1.02), (0.74, 0.62, 0.5), 0.08)
    arm.cyl("machine", (0, 0, 0), r, 0.26)
    w, d, h = collar
    fore.box(collar_mat, (0, 0.0, -0.08 - h / 2), (w, d, h), 0.09)       # collar_mat: a dark core where the mech plates the forearm itself (SERAPH: seraph_body.forearm)
    for s in (-1, 1):
        fore.box("gunmetal", (s * 0.19, 0, -0.06), (0.1, 0.3, 0.34), tag="trim")
        fore.cap("machine", (s * 0.24, 0, 0), 0.14, X * s, bolts=6, tag="trim")
    seats_a = ramfit.grid((0, 0.22, 0.45), (0, 0.34, 1.0), (1, 3, 6))
    seats_b = ramfit.grid((0, 0.2, -0.75), (0, 0.3, -0.35), (1, 3, 5))
    rig.drive("elbow", fore, seats_a, seats_b, bore, [hub(r, 0.26), ("box", (-0.1, -0.15, 0.07), (0.1, 0.19, 1.17))],
              [("box", (-0.24, -0.15, -0.23), (0.24, 0.15, 0.11))], twin=twin, toward_a=-Y, toward_b=-Y, pocket_b=Y, reach_a=0.3)


# --- sleeve hinge ------------------------------------------------------------------------------------------------

@mech("sleeve hinge", "seraph_knee", -85.0, 0.0, rom=(-78, 4), concept=(-12.0, -62.0, 4.0), spacing=2.0, sheet="SERAPH")
def sleeve_hinge(rig, angle, r=0.24, width=0.7, ribs=4, cap=0.3):
    """SERAPH, KNEE ASSEMBLY: a barrel hinge. Two outer sleeves belong to the thigh, the middle sleeve to the
    shin, one pin through all three; each sleeve is ribbed, the outboard end carries a wide stepped disc cap and
    the inboard end the drive's can. The thigh's plate stops short above the barrel and the shin's kneecap plate
    turns with the shin."""
    thigh, shin = rig.root, rig.link("shin", angle=angle)
    mid = width * 0.36
    for s in (-1, 1):
        x0, x1 = s * (mid / 2 + 0.015), s * width / 2
        thigh.cyl("gunmetal", ((x0 + x1) / 2, 0, 0), r, abs(x1 - x0))
        for k in range(ribs):
            thigh.cyl("machine", (x0 + (x1 - x0) * (k + 0.5) / ribs, 0, 0), r + 0.02, 0.022)
        thigh.xplate("gunmetal", [(-0.2, 0.0), (0.2, 0.0), (0.16, 0.55), (-0.16, 0.55)], x0, x1)
    thigh.cap("machine", (width / 2, 0, 0), cap, X, steps=((1.0, 0.16), (0.8, 0.26), (0.52, 0.32), (0.3, 0.42), (0.12, 0.36)), bolts=10)
    thigh.cyl("gunmetal", (-width / 2 - 0.12, 0, 0), r * 0.8, 0.24).cyl("machine", (-width / 2 - 0.25, 0, 0), r * 0.5, 0.06)
    thigh.box("gunmetal", (0, 0, 0.8), (width * 0.7, 0.4, 0.7))
    thigh.hull("khaki", [(0.42, 0.3, 0.42), (0.42, -0.26, 0.5), (0.46, 0.38, 1.1), (0.46, -0.3, 1.1), (0.3, 0.46, 0.5), (0.3, 0.5, 1.1), (0.2, 0.36, 0.34)], mirror=True)
    shin.cyl("gunmetal", (0, 0, 0), r, mid)
    for k in range(ribs - 1):
        shin.cyl("machine", (-mid / 2 + mid * (k + 0.5) / (ribs - 1), 0, 0), r + 0.02, 0.022)
    shin.xplate("gunmetal", [(-0.18, 0.0), (0.18, 0.0), (0.16, -0.9), (-0.16, -0.9)], -mid / 2, mid / 2)
    shin.hull("khaki", [(0.4, 0.3, -0.3), (0.4, -0.25, -0.34), (0.36, 0.36, -1.0), (0.36, -0.28, -1.0), (0.24, 0.44, -0.34), (0.22, 0.46, -1.0)], mirror=True)
    shin.hull("khaki", [(0.2, 0.3, 0.16), (0.24, 0.42, -0.02), (0.22, 0.5, -0.3), (0.12, 0.38, 0.22), (0.2, 0.34, -0.3)], mirror=True)
    rig.note(f"barrel hinge, three sleeves on one pin; rotary drive in the inboard can; no ram")


# --- cable and tendon --------------------------------------------------------------------------------------------

@mech("cable and tendon", "kestrel_lowerleg", -32.0, 32.0, rom=(90, 4), concept=(-8.0, 150.0, 4.0), spacing=1.9, sheet="KESTREL")
def tendon_ankle(rig, angle, sheave=0.19, run=1.25, cable=0.014, pair=0.16):
    """KESTREL, LOWER LEG: the slim rods and cables that run the length of the shin. Two cable loops pass over a
    sheave on the foot, concentric with the ankle pin, and over an idler at the top of the shin; a crosshead
    clamped to the front runs rides a screw. The crosshead travels sheave radius times the ankle angle, and the
    loop's length does not change: the wrap the front run gives up the rear run takes."""
    shin, foot = rig.root, rig.link("foot", angle=angle)
    for s in (-1, 1):
        shin.box("gunmetal", (s * (pair / 2 + 0.11), 0, run / 2 + 0.05), (0.06, 0.2, run + 0.5))
        shin.box("olive", (s * (pair / 2 + 0.16), 0.0, run / 2 + 0.25), (0.04, 0.3, run - 0.3), 0.03)
        shin.cap("machine", (s * (pair / 2 + 0.14), 0, 0), 0.12, X * s, bolts=6)
    shin.box("gunmetal", (0, -0.02, run + 0.32), (pair + 0.28, 0.26, 0.14))
    shin.cyl("machine", (0, 0, run), sheave, pair + 0.1).cyl("steel", (0, 0, run), 0.05, pair + 0.24)
    travel = sheave * math.radians(angle)
    z0 = run * 0.55
    shin.cyl("steel", (0, sheave + 0.07, run * 0.55), 0.022, run * 0.62, Z, 12)
    shin.cyl("machine", (0, sheave + 0.07, run * 0.9), 0.06, 0.16, Z, 16)
    shin.box("gunmetal", (0, sheave + 0.07, run * 0.99), (0.14, 0.14, 0.06))
    shin.box("hazard", (0, sheave + 0.035, z0 + travel), (pair + 0.1, 0.16, 0.12), 0.015, tag="trim")
    foot.cyl("machine", (0, 0, 0), sheave, pair + 0.1)
    foot.cyl("gunmetal", (0, 0, 0), sheave - 0.03, pair + 0.16)
    foot.box("hazard", (0, 0, -sheave - 0.005), (pair + 0.1, 0.1, 0.05), tag="trim")
    foot.box("gunmetal", (0, 0.1, -0.33), (0.3, 0.6, 0.14))
    foot.hull("olive", [(0.19, 0.2, -0.26), (0.19, 0.2, -0.42), (0.15, 0.95, -0.42), (0.13, 0.9, -0.33), (0.19, -0.3, -0.42), (0.17, -0.3, -0.3)], mirror=True)
    for s in (-1, 1):
        x = s * pair / 2
        loop = [Vector((x, sheave * math.cos(t), run + sheave * math.sin(t))) for t in (math.pi * k / 12 for k in range(13))]
        loop += [Vector((x, -sheave * math.cos(t), -sheave * math.sin(t))) for t in (math.pi * k / 12 for k in range(13))]
        shin.line("steel", loop + [loop[0]], cable)
    rig.note(f"crosshead travel {travel:+.3f} m at {angle:+.0f} deg (sheave {sheave} m x angle); loop length constant {2 * run + 2 * math.pi * sheave:.3f} m")


# --- trunnion ----------------------------------------------------------------------------------------------------

@mech("trunnion", "walker_shoulder", -12.0, 38.0, rom=(90, 6), concept=(-6.0, 128.0, 10.0), spacing=2.6, sheet="walker (23)")
def trunnion_cradle(rig, angle, r=0.13, span=0.62, cheek=0.09, bore=0.05, length=1.7):
    """The walker of sheet 23, its arm guns: the gun's receiver hangs between two cheeks of a cradle on a pair of
    trunnion pins, each under a bolted bearing cap, and an elevation ram under the receiver is seated on the
    cradle's floor and on a lug under the gun."""
    cradle, gun = rig.root, rig.link("gun", angle=angle)
    cradle.box("gunmetal", (0, 0.1, -0.62), (span + 2 * cheek + 0.1, 1.1, 0.16))
    cradle.box("olive", (0, -0.5, -0.36), (span + 2 * cheek + 0.1, 0.14, 0.6), 0.04)
    outline = [(0.24 * math.cos(math.radians(a)), 0.24 * math.sin(math.radians(a))) for a in range(0, 181, 20)] + [(-0.5, -0.56), (0.55, -0.56)]
    for s in (-1, 1):
        cradle.xplate("gunmetal", outline, s * span / 2, s * (span / 2 + cheek))
        cradle.cap("machine", (s * (span / 2 + cheek), 0, 0), 0.2, X * s, steps=((1.0, 0.2), (0.72, 0.34), (0.4, 0.44)), bolts=6)
    gun.cyl("steel", (0, 0, 0), r, span + 2 * cheek + 0.04)
    gun.box("gunmetal", (0, 0.15, 0), (span - 0.08, length * 0.75, 0.36))
    gun.box("olive", (0, 0.2, 0.2), (span - 0.02, length * 0.6, 0.06), 0.03)
    for s in (-1, 1):
        gun.box("olive", (s * (span / 2 - 0.035), 0.55, 0), (0.05, length * 0.36, 0.3), 0.03)
    gun.cyl("machine", (0, length * 0.75, 0.02), 0.1, length * 0.6, Y).cyl("gunmetal", (0, length * 1.02, 0.02), 0.13, 0.22, Y)
    seats_a = ramfit.grid((0, -0.2, -0.46), (0, 0.3, -0.46), (1, 5, 1))
    seats_b = ramfit.grid((0, 0.6, -0.3), (0, 0.85, -0.3), (1, 4, 1))
    rig.drive("elevation", gun, seats_a, seats_b, bore, [("box", (-0.45, -0.5, -0.7), (0.45, 0.65, -0.54))],
              [hub(r, span), ("box", (-0.27, -0.49, -0.18), (0.27, 0.79, 0.18))], toward_a=-Z, toward_b=Z, reach_a=0.1, reach_b=0.15)


@mech("trunnion", "kestrel_shoulder", -40.0, 80.0, rom=(-60, 8), concept=(10.0, -52.0, 6.0), spacing=2.0, sheet="KESTREL")
def trunnion_shoulder(rig, angle, r=0.3, length=0.5, ribs=5, hood=0.46):
    """KESTREL, SHOULDER ASSEMBLY: a ribbed drum on a stub shaft out of the torso's side, closed outboard by an
    eight-sided armored cap; the arm hangs from the drum. A hood plate fixed to the torso arches over the top of
    the drum, and the drum turns under it."""
    torso, arm = rig.root, rig.link("arm", angle=angle)
    torso.box("gunmetal", (-0.22, 0, 0.05), (0.3, 0.8, 0.9))
    torso.box("olive", (-0.3, 0, 0.62), (0.5, 0.9, 0.2), 0.05)
    torso.cyl("machine", (-0.02, 0, 0), r * 0.75, 0.12)
    torso.arc("olive", hood, hood + 0.05, 105, 250, -0.08, length * 0.9, 9)
    torso.box("olive", (length * 0.4, 0, hood + 0.06), (length * 0.9, 0.5, 0.05), 0.02)
    arm.cyl("gunmetal", (length / 2 + 0.04, 0, 0), r, length)
    for k in range(ribs):
        arm.cyl("machine", (0.08 + (length - 0.08) * k / ribs, 0, 0), r + 0.025, 0.035)
    arm.cyl("olive", (length + 0.07, 0, 0), r + 0.06, 0.07, X, 8)
    arm.cyl("olive", (length + 0.11, 0, 0), r * 0.5, 0.03, X, 8)
    arm.box("gunmetal", (length * 0.55, 0, -0.55), (length * 0.6, 0.3, 0.9))
    arm.box("olive", (length * 0.55, 0.19, -0.65), (length * 0.7, 0.06, 0.7), 0.03)
    arm.box("olive", (length * 0.9, 0.0, -0.65), (0.05, 0.3, 0.7), 0.03)
    rig.note("rotary drive inside the drum; the hood is the torso's and does not turn")


# --- slew ring with pinion drives --------------------------------------------------------------------------------

def _pinion(rig, name, parent, centre, axis, ring_r, pinion_r, angle, carried, motor=0.3, teeth=9, tooth=0.03):
    """A pinion drive: a motor can on `parent` and a toothed pinion on its shaft, its own link, turned so its
    teeth stay in mesh with a gear of radius ring_r. `carried` says the pinion rides round a fixed gear (it then
    turns by the ratio relative to its carrier) instead of standing still and driving a turning one."""
    axis = Vector(axis)
    spin = angle * ring_r / pinion_r * (1.0 if carried else -1.0)
    p = rig.link(name, parent, centre, axis, spin)
    p.cyl("steel", centre, pinion_r - tooth * 0.4, 0.09, axis, 20)
    p.teeth("steel", centre, axis, pinion_r, teeth, (tooth * 1.3, tooth, 0.085), phase=180.0 / teeth)
    parent.cyl("machine", Vector(centre) + axis * (0.06 + motor / 2), pinion_r * 0.95, motor, axis, 20)
    parent.cyl("gunmetal", Vector(centre) + axis * (0.07 + motor), pinion_r * 0.6, 0.06, axis, 12)
    return p


@mech("slew ring with pinion drives", "breaker_hip", -30.0, 45.0, rom=(-64, 6), concept=(4.0, -48.0, 8.0), spacing=2.4, sheet="BREAKER")
def slew_hip(rig, angle, r=0.5, cap=0.44, teeth=40, pinion=0.1, pelvis=(0.6, 1.3, 1.2), thigh=0.9):
    """BREAKER, HIP JOINT (large diameter bearing): the thigh hangs from a slew ring as wide as the pelvis is
    deep. The outer race is the pelvis's; the inner race, the stepped cap and the ring gear turn with the thigh;
    two pinion drives stand on the pelvis above the ring and turn the gear. `pelvis` is the carrier block's size
    (BREAKER round 10 seats it on a yaw ring, so it is a hip carrier there) and `thigh` the thigh stub's length."""
    box, stub = pelvis, thigh
    pelvis, thigh = rig.root, rig.link("thigh", angle=angle)
    pelvis.box("khaki", (-0.22 - box[0] / 2, 0, 0.25 * box[2]), box, 0.1)
    pelvis.lathe("gunmetal", (-0.22, 0, 0), X, [(r + 0.02, 0), (r + 0.14, 0), (r + 0.14, 0.2), (r + 0.02, 0.2)], 56)
    pelvis.arc("khaki", r + 0.2, r + 0.26, 95, 265, -0.24, 0.16, 12)
    tooth = 2 * math.pi * (r + 0.05) / teeth * 0.5
    thigh.cyl("gunmetal", (0.02, 0, 0), r, 0.3, X, 56)
    thigh.teeth("steel", (0.05, 0, 0), X, r + 0.035, teeth, (tooth * 1.2, tooth, 0.08))
    thigh.cap("machine", (0.17, 0, 0), cap, X, steps=((1.0, 0.14), (0.86, 0.2), (0.6, 0.26), (0.34, 0.3)), bolts=14)
    thigh.box("gunmetal", (0.02, 0, -0.35 - (stub - 0.1) / 2), (0.34, 0.5, stub - 0.1))
    thigh.box("khaki", (0.08, 0.0, -0.55 - stub / 2), (0.6, 0.86, stub), 0.1)
    for a in (150.0, 210.0):
        c = pol(r + 0.035 + pinion + tooth * 0.55, a, 0.05)
        _pinion(rig, f"pinion{a:.0f}", pelvis, c, -X, r + 0.035, pinion, angle, False, motor=0.22, tooth=tooth)
    rig.note(f"ring gear {teeth} teeth on the thigh, two pinions on the pelvis; pinion turns {r / pinion:.1f}x the hip")


@mech("slew ring with pinion drives", "breaker_hip", -70.0, 5.0, rom=(-64, 6), concept=(-10.0, -48.0, 8.0), spacing=2.4, sheet="BREAKER")
def bearing_knee(rig, angle, r=0.3, width=0.84, teeth=30, pinion=0.07):
    """BREAKER, the knees of the hero view, with the HIP JOINT inset's detail (large diameter bearing). In the full
    views the large bearing with its stepped, bolted cap stands at the knee, on both faces of the leg; the hip is
    covered by its tassets (the inset gives the bearing's detail, not where it stands). The thigh ends in a fork of
    two cheeks; the shin's drum turns between them and carries a stepped cap outside each cheek and a ring gear at
    its middle; one pinion drive on the thigh, behind the knee, turns the gear. `width` is the fork's outside."""
    thigh, shin = rig.root, rig.link("shin", angle=angle)
    half, t = width / 2, 0.1
    thigh.box("gunmetal", (0, 0, 0.42), (width - 0.1, 0.5, 0.36), tag="trim")
    outline = [(r * 1.12 * math.sin(math.radians(a)), -r * 1.12 * math.cos(math.radians(a))) for a in range(-90, 91, 20)] + [(r * 1.0, 0.5), (-r * 1.0, 0.5)]
    for s in (-1, 1):
        thigh.xplate("gunmetal", outline, s * (half - t), s * half, tag="trim")
        shin.cap("gunmetal", (s * half, 0, 0), r, X * s, steps=((1.0, 0.18), (0.88, 0.3), (0.62, 0.36), (0.5, 0.3), (0.3, 0.42)), bolts=14, bolt_mat="machine", tag="trim")   # dark, deep steps, a recessed ring: the inset's cap
    shin.cyl("gunmetal", (0, 0, 0), r * 0.92, width - 2 * t - 0.02, X, 48)
    tooth = 2 * math.pi * r / teeth * 0.5
    shin.teeth("steel", (0, 0, 0), X, r * 0.92 + tooth * 0.4, teeth, (tooth * 1.2, tooth, 0.09))
    shin.box("gunmetal", (0, 0, -0.3), (width - 2 * t - 0.06, 0.44, 0.5), tag="trim")
    c = pol(r * 0.92 + pinion + tooth * 0.9, 205.0)
    _pinion(rig, "pinion", thigh, c, X, r * 0.92, pinion, angle, False, motor=0.2, tooth=tooth)
    rig.note(f"ring gear {teeth} teeth on the shin's drum, one pinion on the thigh; the pinion turns {r * 0.92 / pinion:.1f}x the knee")


@mech("slew ring with pinion drives", "paladin_hip", -50.0, 50.0, rom=(20, 24), concept=(12.0, 8.0, 10.0), spacing=2.9, sheet="PALADIN")
def slew_waist(rig, angle, r=0.62, teeth=48, pinion=0.11, torso=(1.5, 0.9, 0.5)):
    """PALADIN, PELVIS & HIP ASSEMBLY: the waist. The pelvis's faceted block carries the fixed outer race with a
    ring gear cut on its outside; the torso sits on the inner race and brings its two pinion drives round with
    it, one each side, their pinions walking on the fixed gear."""
    pelvis, top = rig.root, rig.link("torso", axis=Z, angle=angle)
    pelvis.hull("khaki", [(0.5, 0.44, -0.1), (0.5, -0.4, -0.1), (0.34, 0.5, -0.75), (0.3, -0.36, -0.7), (0.2, 0.62, -0.2), (0.16, 0.6, -0.8), (0.62, 0.2, -0.3), (0.62, -0.2, -0.3)], mirror=True)
    pelvis.box("khaki", (0, 0.6, -0.42), (0.3, 0.1, 0.44), 0.04)
    pelvis.lathe("gunmetal", (0, 0, -0.12), Z, [(r - 0.12, 0), (r, 0), (r, 0.16), (r - 0.12, 0.16)], 64)
    tooth = 2 * math.pi * r / teeth * 0.5
    pelvis.teeth("steel", (0, 0, 0.0), Z, r + tooth * 0.5, teeth, (tooth * 1.2, tooth, 0.08))
    top.lathe("machine", (0, 0, 0.05), Z, [(r - 0.2, 0), (r - 0.03, 0), (r - 0.03, 0.1), (r + 0.3, 0.1), (r + 0.3, 0.16), (r - 0.2, 0.16)], 64)
    top.box("gunmetal", (0, 0, 0.3), (torso[0] * 0.8, torso[1] * 0.8, 0.2))
    top.box("khaki", (0, 0, 0.4 + torso[2] / 2), torso, 0.12)
    top.box("khaki", (0, torso[1] / 2 + 0.03, 0.42 + torso[2] / 2), (torso[0] * 0.4, 0.08, torso[2] * 0.7), 0.04)
    for s in (-1, 1):
        _pinion(rig, f"pinion{s}", top, (s * (r + tooth + pinion), 0, 0.0), Z, r + tooth * 0.5, pinion, angle, True, motor=0.2, tooth=tooth)
    rig.note(f"fixed ring gear {teeth} teeth; two pinions carried by the torso, {r / pinion:.1f} turns per turn of the waist")


@mech("slew ring with pinion drives", "chimera_shoulder", -55.0, 55.0, rom=(-52, 10), concept=(20.0, -40.0, 12.0), spacing=2.6, sheet="CHIMERA")
def slew_shoulder(rig, angle, r=0.6, segments=7, teeth=44, pinion=0.1):
    """CHIMERA, the right shoulder of the hero view: a slew ring the arm passes through. The outer ring is the
    torso's and wears a band of armor segments; the ribbed inner drum turns in it and carries the arm; a pinion
    drive on the ring's back turns a gear on the drum."""
    torso, arm = rig.root, rig.link("arm", angle=angle)
    torso.lathe("gunmetal", (-0.16, 0, 0), X, [(r, 0), (r + 0.2, 0), (r + 0.2, 0.32), (r, 0.32)], 64)
    step = 300.0 / segments
    for k in range(segments):
        a0 = 30 + step * k
        torso.arc("olive", r + 0.21, r + 0.3, a0 + 2, a0 + step - 2, -0.2, 0.2, 5, taper=0.25)
    torso.box("gunmetal", (-0.5, 0, 0.1), (0.5, 0.9, 1.0))
    torso.box("olive", (-0.62, 0, 0.75), (0.7, 1.0, 0.3), 0.08)
    arm.cyl("gunmetal", (0.02, 0, 0), r - 0.02, 0.56, X, 56)
    for x in (-0.2, 0.2, 0.26):
        arm.cyl("machine", (x, 0, 0), r - 0.005, 0.035, X, 56)
    for k, rr in enumerate((0.5, 0.4, 0.3)):
        arm.cyl("machine" if k % 2 else "gunmetal", (0.3 + 0.05 * k, 0, 0), rr, 0.06, X, 48)
    tooth = 2 * math.pi * r / teeth * 0.5
    arm.teeth("steel", (-0.24, 0, 0), X, r + 0.0, teeth, (tooth * 1.2, tooth, 0.07))
    arm.box("gunmetal", (0.5, 0.25, -0.35), (0.34, 0.4, 0.9), rot=Matrix.Rotation(math.radians(-35), 4, "X"))
    arm.box("olive", (0.69, 0.25, -0.35), (0.06, 0.44, 0.8), 0.04, rot=Matrix.Rotation(math.radians(-35), 4, "X"))
    _pinion(rig, "pinion", torso, pol(r + pinion + tooth * 0.5, 180.0, -0.24), -X, r, pinion, angle, False, motor=0.2, tooth=tooth)
    rig.note(f"gear {teeth} teeth on the drum's back, one pinion on the fixed ring")


@mech("slew ring with pinion drives", "mcr3_hip", -35.0, 55.0, rom=(-60, 6), concept=(6.0, -46.0, 6.0), spacing=2.2, sheet="MCR-3")
def rotary_hip(rig, angle, r=0.4, splay=6.0):
    """MCR-3, HIP ASSEMBLY (rotary actuators): two rotary actuators in series, one axis each. The first is a
    stepped drum on the pelvis's side, its stator ribbed and its rotor a stack of smaller discs, that swings the
    leg fore and aft; a second, smaller drum under it, fore-and-aft axis, splays the thigh."""
    pelvis = rig.root
    rotor = rig.link("rotor", angle=angle)
    thigh = rig.link("thigh", rotor, (0.34, 0, -0.52), Y, splay)
    pelvis.box("olive", (-0.42, 0, 0.25), (0.6, 1.0, 1.0), 0.08)
    pelvis.cyl("gunmetal", (0.0, 0, 0), r, 0.26, X, 48)
    for x in (-0.09, 0.0, 0.09):
        pelvis.cyl("machine", (x, 0, 0), r + 0.025, 0.04, X, 48)
    rotor.cap("machine", (0.13, 0, 0), r * 0.92, X, steps=((1.0, 0.3), (0.72, 0.5), (0.5, 0.56), (0.3, 0.66)), bolts=10)
    rotor.box("gunmetal", (0.3, 0, -0.3), (0.2, 0.36, 0.5))
    rotor.cyl("gunmetal", (0.34, 0, -0.52), 0.2, 0.44, Y, 32)
    for y in (-0.15, 0.15):
        rotor.cyl("machine", (0.34, y, -0.52), 0.22, 0.05, Y, 32)
    thigh.cap("machine", (0.34, 0.22, -0.52), 0.17, Y, bolts=6)
    thigh.box("gunmetal", (0.34, 0, -0.95), (0.3, 0.3, 0.7))
    thigh.box("olive", (0.36, 0.2, -1.0), (0.44, 0.07, 0.7), 0.04)
    thigh.box("olive", (0.55, 0.0, -1.0), (0.07, 0.4, 0.7), 0.04)
    rig.note(f"two rotary actuators in series: swing (x) shown, splay (y) held at {splay:.0f} deg")


# --- rams in recesses --------------------------------------------------------------------------------------------

@mech("twin and single rams in recesses", "breaker_lowerleg", -22.0, 24.0, rom=(128, 6), concept=(0.0, 176.0, 4.0), spacing=2.3, sheet="BREAKER")
def twin_rams_lowerleg(rig, angle, twin=0.4, bore=0.06, housing=(1.0, 0.8, 1.45), drum=0.22):
    """BREAKER, LOWER LEG (REAR), actuator housing: the shin is a housing with a recess in its rear face, and in
    the recess stand twin rams with dust boots, a rib between them, their base pins seated at the recess's top
    and their rod eyes on a horn at the heel. The recess is cut from the rams' sweep; they work the ankle."""
    shin, foot = rig.root, rig.link("foot", angle=angle)
    w, d, h = housing
    shin.box("khaki", (0, 0, 0.3 + h / 2), (w, d, h), 0.1)
    shin.box("gunmetal", (0, 0, 0.2), (w * 0.5, d * 0.5, 0.5), tag="trim")
    shin.box("khaki", (0, -d / 2 + 0.07, 0.3 + h * 0.52), (0.07, 0.12, h * 0.8), 0.02, tag="trim")
    for s in (-1, 1):
        shin.cap("machine", (s * w * 0.27, 0, 0), 0.18, X * s, bolts=6, tag="trim")
    foot.cyl("machine", (0, 0, 0), drum, w * 0.5)
    foot.box("gunmetal", (0, 0.08, -0.32), (w * 0.8, 1.0, 0.2))
    foot.hull("khaki", [(0.5, 0.2, -0.2), (0.5, 0.2, -0.46), (0.42, 0.95, -0.46), (0.4, 0.85, -0.26), (0.08, 0.2, -0.16), (0.08, 0.2, -0.46), (0.08, 0.95, -0.46), (0.08, 0.85, -0.22)], mirror=True)
    foot.box("khaki", (0, -0.42, -0.36), (w * 0.84, 0.3, 0.2), 0.05)
    foot.box("gunmetal", (0, -0.42, -0.14), (twin + 0.22, 0.2, 0.3), tag="trim")
    seats_a = ramfit.grid((0, -0.36, 0.3 + 0.345 * h), (0, -0.24, 0.3 + 0.793 * h), (1, 3, 6))      # the base pins in the upper half of the housing, whatever its height
    seats_b = ramfit.grid((0, -0.5, -0.06), (0, -0.4, 0.08), (1, 2, 3))
    rig.drive("ankle", foot, seats_a, seats_b, bore, [("box", (-0.25, -0.2, -0.05), (0.25, 0.2, 0.45))], [hub(drum, w * 0.5)],
              twin=twin, boot_=True, toward_a=Y, toward_b=-Z, pocket_a=-Y, reach_b=0.12)


@mech("twin and single rams in recesses", "mcr3_ankle", -18.0, 22.0, rom=(-64, 6), concept=(0.0, -36.0, 6.0), spacing=2.2, sheet="MCR-3")
def ankle_strut(rig, angle, bore=0.085, drum=0.3, out=0.42):
    """MCR-3, ANKLE (ACTUATOR): a wide stepped drum on the ankle pin and, outboard of the shin, one thick ram
    standing nearly upright from a clevis on the shin's side to a clevis on the foot's wedge block."""
    shin, foot = rig.root, rig.link("foot", angle=angle)
    limb(shin, 0.25, 1.3, 0.36, 0.4, sides=0.0)
    shin.hull("olive", [(0.24, 0.3, 0.5), (0.24, -0.26, 0.6), (0.26, 0.34, 1.25), (0.26, -0.3, 1.25), (0.1, 0.38, 0.4), (0.1, 0.4, 1.25)], mirror=True)
    shin.box("gunmetal", (0, 0, 0.12), (0.3, 0.34, 0.4), tag="trim")
    foot.cyl("gunmetal", (0, 0, 0), drum * 0.8, 0.5)
    foot.cap("machine", (-0.25, 0, 0), drum, -X, steps=((1.0, 0.2), (0.74, 0.36), (0.5, 0.44), (0.3, 0.54)), bolts=10)
    foot.box("gunmetal", (0, 0.05, -0.36), (0.8, 1.0, 0.16))
    foot.hull("olive", [(0.62, -0.5, -0.44), (0.62, 0.55, -0.44), (0.56, 0.4, -0.14), (0.56, -0.4, -0.1), (0.24, -0.5, -0.44), (0.24, 0.55, -0.44), (0.26, 0.4, -0.14), (0.26, -0.4, -0.1)])
    foot.hull("olive", [(-0.5, -0.5, -0.44), (-0.5, 0.75, -0.44), (-0.44, 0.6, -0.2), (-0.44, -0.4, -0.16), (0.2, -0.5, -0.44), (0.2, 0.75, -0.44), (0.2, 0.6, -0.2), (0.2, -0.4, -0.16)])
    seats_a = ramfit.grid((0, -0.3, 0.7), (0, -0.14, 1.15), (1, 3, 4))
    seats_b = ramfit.grid((0, -0.3, 0.02), (0, -0.16, 0.02), (1, 3, 1))
    rig.drive("ankle", foot, seats_a, seats_b, bore, [("box", (-0.18, -0.2, 0.25), (0.26, 0.42, 1.3))], [hub(drum * 0.8, 0.5)], shift=out, toward_a=-X, toward_b=-Z, reach_a=0.2, reach_b=0.14)


@mech("twin and single rams in recesses", "walker_shin", -6.0, 52.0, rom=(90, 4), concept=(18.0, 128.0, 4.0), spacing=2.5, sheet="walker (23)")
def knee_rams_trunnion(rig, angle, twin=0.64, bore=0.05, tail=0.34, r=0.2):
    """The walker of sheet 23, its shins: twin rams lie along the outside of the shin, each carried at the middle
    of its barrel in a trunnion ring, the rod running up to a horn behind the knee disc. Mounting the barrel by
    its middle is what lets a long stroke fit a short distance between pins. The shin is the fixed body here and
    the thigh the one that swings, as it does over a planted foot."""
    shin, thigh = rig.root, rig.link("thigh", angle=angle)
    shin.box("gunmetal", (0, 0, -0.75), (0.26, 0.3, 1.5))
    shin.box("olive", (0, 0.2, -0.95), (0.4, 0.07, 1.0), 0.04)
    shin.cyl("machine", (0, 0, 0), r, 0.3)
    thigh.box("gunmetal", (0, 0, 0.55), (0.24, 0.3, 0.9), tag="trim")
    thigh.box("olive", (0, 0.2, 0.7), (0.5, 0.07, 0.7), 0.04)
    for s in (-1, 1):
        thigh.xplate("gunmetal", [(0.22, 0.0), (0.0, 0.26), (-0.24, 0.3), (-0.42, 0.2), (-0.42, 0.02), (-0.1, -0.2)], s * 0.16, s * 0.22)
        thigh.cap("machine", (s * 0.22, 0, 0), 0.17, X * s, bolts=6, tag="trim")
    thigh.cyl("steel", (0, -0.36, 0.12), 0.03, twin + 0.2)
    seats_a = ramfit.grid((0, -0.34, -1.0), (0, -0.2, -0.5), (1, 3, 6))
    seats_b = [(0, -0.36, 0.12)]
    rig.drive("knee", thigh, seats_a, seats_b, bore, [hub(r, 0.3), ("box", (-0.13, -0.15, -1.5), (0.13, 0.15, 0.0))], [],
              twin=twin, tail=tail, toward_a=Y, reach_a=0.3)


@mech("twin and single rams in recesses", "breaker_shoulder", -30.0, 35.0, rom=(90, 4), concept=(8.0, 128.0, 8.0), spacing=2.6, sheet="BREAKER")
def shoulder_ram(rig, angle, bore=0.06, r=0.22, block=(0.9, 1.1, 0.75), arm=(0.62, 0.62, 0.8)):
    """BREAKER, the shoulder block of the hero view. The concept hides this joint's drive under the block; this
    is the class that had no seats in earlier rounds, so the seat is made here: one ram hangs inside a recess
    cut in the block's underside, base pin in the block, rod eye on a clevis on the back of the upper arm."""
    arm_size = arm
    block_, arm = rig.root, rig.link("arm", angle=angle)
    w, d, h = block
    block_.box("khaki", (0, -0.05, 0.12 + h / 2), (w, d, h), 0.12)
    block_.box("khaki", (0, 0.2, 0.12 + h + 0.03), (w * 0.7, 0.5, 0.08), 0.03, tag="trim")
    for s in (-1, 1):
        block_.xplate("gunmetal", [(-0.2, 0.3), (0.2, 0.3), (0.16, -0.05), (0.0, -0.2), (-0.16, -0.05)], s * 0.2, s * 0.29, tag="trim")
        block_.cap("machine", (s * 0.29, 0, 0), 0.16, X * s, bolts=6, tag="trim")
    arm.cyl("machine", (0, 0, 0), r, 0.38)
    aw, ad, ah = arm_size
    arm.box("gunmetal", (0, 0, -0.05 - (ah + 0.2) / 2), (0.34, 0.4, ah + 0.2))
    arm.box("khaki", (0, 0.03, -0.35 - ah / 2), arm_size, 0.09)
    seats_a = ramfit.grid((0, -0.52, 0.12 + 0.24 * h), (0, -0.3, 0.12 + 0.84 * h), (1, 4, 5))
    seats_b = ramfit.grid((0, -ad / 2 - 0.15, -0.35 - 0.69 * ah), (0, -ad / 2 - 0.07, -0.3), (1, 2, 7))
    rig.drive("shoulder", arm, seats_a, seats_b, bore, [hub(r, 0.38)], [("box", (-aw / 2, -ad / 2 + 0.03, -0.35 - ah), (aw / 2, ad / 2 + 0.03, -0.35))],
              toward_a=Y, toward_b=Y, pocket_a=-Z, reach_a=0.3, reach_b=0.2)


# --- armoured hinge covers ---------------------------------------------------------------------------------------

@mech("armoured hinge covers", "breaker_elbow", 0.0, 58.0, rom=(90, 4), concept=(6.0, 14.0, 2.0), spacing=2.5, sheet="BREAKER")
def elbow_shroud(rig, angle, bore=0.06, r=0.22, shroud=(1.0, 0.86, 0.85), fore=(0.8, 0.8, 0.9)):
    """BREAKER, ELBOW ASSEMBLY (protected actuation): the upper arm's shroud comes down over the elbow like a
    visor, stepped along its lower edge; the ram that works the elbow hangs inside it, booted, and only its
    lower end shows below the step before it reaches the forearm's block. Behind the pin a curved plate on the
    forearm slides up inside the shroud as the elbow bends, so the gap at the back never opens. `fore` is the
    forearm block's size (BREAKER's second pass seats a cannon housing round it, so it is that housing's core)."""
    fw, fd, fh = fore
    arm, fore = rig.root, rig.link("forearm", angle=angle)
    w, d, h = shroud
    arm.box("gunmetal", (0, -0.05, 0.15 + (h + 0.05) / 2), (0.4, 0.4, h + 0.05), tag="trim")
    arm.box("khaki", (0, 0.02, 0.2 + h / 2), (w, d, h), 0.12)
    for s in (-1, 1):
        arm.box("khaki", (s * (w / 2 - 0.13), 0.06, 0.04), (0.26, d * 0.8, 0.36), 0.06)
        arm.xplate("gunmetal", [(-0.2, 0.3), (0.2, 0.3), (0.14, -0.08), (0.0, -0.2), (-0.14, -0.08)], s * 0.2, s * 0.28, tag="trim")
    fore.cyl("machine", (0, 0, 0), r, 0.38)
    fore.box("gunmetal", (0, 0, -0.05 - fh / 2), (0.36, 0.4, fh))
    fore.box("khaki", (0, 0.02, -0.5 - fh / 2), (fw, fd, fh), 0.1)
    fore.arc("khaki", 0.34, 0.39, -175, -70, -0.19, 0.19, 9)
    seats_a = ramfit.grid((0, 0.24, 0.2 + 0.353 * h), (0, 0.34, 0.2 + 0.88 * h), (1, 3, 5))
    seats_b = ramfit.grid((0, fd / 2 - 0.14, -0.75), (0, fd / 2 - 0.04, -0.42), (1, 3, 4))
    rig.drive("elbow", fore, seats_a, seats_b, bore, [hub(r, 0.38)], [("box", (-0.18, -0.2, -0.05 - fh), (0.18, 0.2, -0.05))],
              boot_=True, toward_a=-Y, toward_b=-Y, pocket_a=-Z, pocket_b=Y, reach_a=0.3)


@mech("armoured hinge covers", "mcr3_knee", -88.0, 0.0, rom=(-78, 4), concept=(-10.0, -50.0, 4.0), spacing=2.2, sheet="MCR-3")
def lobster_knee(rig, angle, lames=3, r=0.5, step=0.035, width=0.56, disc=0.2):
    """MCR-3, KNEE (EXTERNAL ARMOR): the knee's front is closed by lames, curved plates concentric with the
    pin, nested from the thigh's skirt down to the shin's guard. Each lame turns a fixed share of the knee's angle
    (1/4, 1/2, 3/4 for three), so they fan out from under the skirt as the knee bends and stack again as it
    straightens. A stacked disc on the pin shows at the side."""
    thigh, shin = rig.root, rig.link("shin", angle=angle)
    limb(thigh, 0.25, 1.1, 0.34, 0.36, front=0.07, sides=0.06)
    thigh.box("gunmetal", (0, 0, 0.12), (0.2, 0.3, 0.3)).cyl("machine", (0, 0, 0), 0.2, 0.22)
    thigh.arc("olive", r, r + 0.045, 92, 152, -width / 2, width / 2, 8, taper=0.12)
    limb(shin, -1.1, -0.25, 0.3, 0.34, front=0.07, sides=0.06)
    for s in (-1, 1):
        shin.xplate("gunmetal", [(0.18, 0.0), (0.0, 0.2), (-0.18, 0.0), (-0.12, -0.3), (0.12, -0.3)], s * 0.12, s * 0.19)
        shin.cap("machine", (s * 0.19, 0, 0), disc, X * s, steps=((1.0, 0.3), (0.7, 0.5), (0.42, 0.6)), bolts=8)
    inner = r - step * (lames + 1)
    shin.arc("olive", inner, inner + 0.03, 30, 90, -width / 2 + 0.05, width / 2 - 0.05, 8, taper=0.12)
    for k in range(1, lames + 1):
        lame = rig.link(f"lame{k}", thigh, angle=angle * k / (lames + 1))
        rr = r - step * k
        lame.arc("olive", rr, rr + 0.03, 58, 121, -width / 2 + 0.012 * k, width / 2 - 0.012 * k, 8, taper=0.12)
    rig.note(f"{lames} lames, each turning k/{lames + 1} of the knee's angle about the same pin")


@mech("armoured hinge covers", "paladin_knee", -95.0, 0.0, rom=(-78, 4), concept=(-14.0, -40.0, 6.0), spacing=2.2, sheet="PALADIN")
def kneecap_bisector(rig, angle, r=0.3, cap=(0.62, 0.7), disc=0.18):
    """PALADIN, KNEE & LEG DETAIL: one large faceted kneecap plate rides in front of the knee on a carrier ring
    of its own about the pin, turned half the knee's angle so that it always faces along the bisector of the
    bend and covers the opening from both sides. A disc on the pin shows at the side, under the cap's edge."""
    thigh, shin = rig.root, rig.link("shin", angle=angle)
    cap_link = rig.link("kneecap", thigh, angle=angle / 2)
    limb(thigh, 0.3, 1.1, 0.4, 0.42, plate="khaki", front=0.08, sides=0.07)
    thigh.box("gunmetal", (0, 0, 0.15), (0.24, 0.3, 0.3)).cyl("machine", (0, 0, 0), 0.22, 0.26)
    limb(shin, -1.1, -0.35, 0.36, 0.4, plate="khaki", front=0.08, sides=0.07)
    for s in (-1, 1):
        shin.xplate("gunmetal", [(0.2, 0.0), (0.0, 0.22), (-0.2, 0.0), (-0.14, -0.4), (0.14, -0.4)], s * 0.14, s * 0.22)
        shin.cap("machine", (s * 0.22, 0, 0), disc, X * s, bolts=6)
    w, h = cap
    for s in (-1, 1):
        cap_link.arc("gunmetal", r - 0.04, r, 40, 140, s * 0.25 - 0.02, s * 0.25 + 0.02, 8)
    y0 = r + 0.02
    cap_link.hull("khaki", [(w / 2, y0, 0.12 * h), (w / 2, y0, -0.2 * h), (w * 0.36, y0, 0.5 * h), (w * 0.3, y0, -0.5 * h), (w * 0.36, y0 + 0.14, 0.1 * h), (w * 0.3, y0 + 0.12, -0.3 * h),
                             (w * 0.22, y0 + 0.1, 0.42 * h), (0.0, y0 + 0.2, 0.0), (0.0, y0 + 0.13, 0.46 * h), (0.0, y0 + 0.13, -0.46 * h)], mirror=True)
    rig.note("kneecap on its own ring, turned half the knee's angle (held on the bisector by a link to each side)")


# --- bellows and dust boots --------------------------------------------------------------------------------------

@mech("bellows and dust boots", "spectre_hip", -18.0, 28.0, rom=(0, 6), concept=(6.0, 18.0, 4.0), spacing=2.6, sheet="SPECTRE")
def bellows_hip(rig, angle, r=0.28, pleats=7, reach=0.32):
    """SPECTRE, the hip of the hero view (and PALADIN's, CHIMERA's): a black pleated boot between the pelvis and
    the head of the thigh. Under it is a plain fore-and-aft pin that lets the leg splay; the boot's pleats close
    on the inside of the splay and open on the outside, and its two end rings are clamped with bands."""
    pelvis, thigh = rig.root, rig.link("thigh", axis=Y, angle=angle)
    pelvis.box("olive", (-reach - 0.4, 0, 0.1), (0.7, 0.9, 0.8), 0.1)
    pelvis.cyl("gunmetal", (-reach - 0.02, 0, 0), r + 0.05, 0.08)
    pelvis.box("gunmetal", (-0.15, 0, 0), (0.34, 0.2, 0.16), tag="trim")
    thigh.cyl("steel", (0, 0, 0), 0.06, 0.3, Y, 16, tag="trim")
    thigh.box("gunmetal", (0.18, 0, 0), (0.36, 0.3, 0.3), tag="trim")
    thigh.cyl("gunmetal", (reach + 0.02, 0, 0), r + 0.05, 0.08)
    thigh.box("gunmetal", (reach + 0.3, 0, -0.1), (0.5, 0.5, 0.6))
    thigh.hull("olive", [(reach + 0.1, 0.34, 0.3), (reach + 0.1, -0.34, 0.3), (reach + 0.62, 0.3, 0.2), (reach + 0.62, -0.3, 0.2), (reach + 0.66, 0.36, -1.0), (reach + 0.66, -0.36, -1.0),
                           (reach + 0.2, 0.42, -1.0), (reach + 0.2, -0.42, -1.0), (reach + 0.1, 0.4, -0.3), (reach + 0.1, -0.4, -0.3)])
    end = pelvis.see(thigh, (reach, 0, 0))
    out = pelvis.see(thigh, (reach + 1, 0, 0)) - end
    J.boot(pelvis, "rubber", (-reach, 0, 0), X, end, out, r, r, pleats, 0.2, ref=Y)
    rig.note(f"{pleats} pleats at every angle; splay pin fore-and-aft under the boot")


@mech("bellows and dust boots", "chimera_pelvis", -14.0, 24.0, rom=(90, 6), concept=(4.0, 150.0, 6.0), spacing=2.6, sheet="CHIMERA")
def bellows_waist(rig, angle, r=0.36, pleats=8, height=0.62, bore=0.05, twin=0.9):
    """CHIMERA, PELVIS & HIP DETAIL: the waist column is an accordion boot from the pelvis up into the torso.
    Inside it the torso pitches on one cross pin; twin rams outside the boot, one each side, hold the pitch."""
    pelvis, torso = rig.root, rig.link("torso", pivot=(0, 0, 0.1), angle=angle)
    pelvis.hull("olive", [(0.5, 0.4, -0.5), (0.5, -0.4, -0.5), (0.62, 0.3, -0.1), (0.62, -0.34, -0.1), (0.3, 0.5, -0.12), (0.3, -0.46, -0.1), (0.34, 0.44, -0.62), (0.3, -0.4, -0.62)], mirror=True)
    pelvis.cyl("gunmetal", (0, 0, -0.07), r + 0.06, 0.1, Z, 40)
    pelvis.box("gunmetal", (0, 0, 0.0), (0.3, 0.2, 0.3), tag="trim")
    torso.cyl("gunmetal", (0, 0, height + 0.02), r + 0.06, 0.1, Z, 40)
    torso.box("gunmetal", (0, 0, height - 0.1), (0.2, 0.2, 0.5), tag="trim")
    torso.box("olive", (0, 0, height + 0.42), (1.5, 0.95, 0.7), 0.12)
    top = pelvis.see(torso, (0, 0, height))
    up = pelvis.see(torso, (0, 0, height + 1)) - top
    J.boot(pelvis, "rubber", (0, 0, -0.02), Z, top, up, r, r * 0.92, pleats, 0.17, ref=X)
    seats_a = ramfit.grid((0, -0.34, 0.0), (0, -0.2, 0.0), (1, 3, 1))
    seats_b = ramfit.grid((0, -0.4, 0.54), (0, -0.28, 0.6), (1, 3, 2))
    rig.drive("pitch", torso, seats_a, seats_b, bore, [("box", (-0.62, -0.46, -0.62), (0.62, 0.5, -0.1))], [("box", (-0.75, -0.48, 0.69), (0.75, 0.48, 1.39))],
              twin=twin, boot_=True, toward_a=-Z, toward_b=Z, reach_a=0.13, reach_b=0.16)
