"""Sensor pods and turrets, each built to a concept sheet's inset. Aetheria hardpoint type: Sensors. A sensor
looks along +y; the mount is under it (-z) unless the docstring says otherwise. Metres at size M."""
import math
from mathutils import Matrix, Vector
import mechlib as M
import hardpoint as H
from hardpoint import F, T, RX, RY, RZ, Y, weapon, pick

UNDER = F((0, 0, 0), (0, 0, -1), (0, 1, 0))


def side(x, y, z, s=1):
    return F((x, y, z), (s, 0, 0), (0, 0, 1))


def tint(name, color, strength):
    if name not in M.MATS:
        M.material(name, (0.02, 0.01, 0.01), 0.0, 0.15, emission=(color, strength), coat=1.0)
    return name


def whip(b, base, height, r=0.012):
    """A whip antenna on a sprung base, standing along z from `base` (a point)."""
    p = Vector(base)
    b["gunmetal"].lathe(T(p), [(3.2 * r, 0), (3.2 * r, 3 * r), (2 * r, 4 * r), (2 * r, 10 * r), (1.2 * r, 12 * r)], 12)
    b["rubber"].rod(p + Vector((0, 0, 11 * r)), p + Vector((0, 0, height)), r, 8)
    return b


@weapon("Sensors", "R-3, SENSOR TURRET (optical / thermal / comms)", "26.webp", (8, 728, 183, 918), view=(22, 6, 0.86),
        sweeps=[("lenses=2", {"lenses": 2}), ("lenses=4", {"lenses": 4}), ("canister=False, antenna=0", {"canister": False, "antenna": 0})])
def r3_sensor_turret(b, size="M", lenses=3, canister=True, antenna=1.3):
    """R-3, SENSOR TURRET inset: the mech's head. A box head with clipped edges and a seamed roof plate; in its
    face a large brass-rimmed objective, a second smaller lens beside it and a small one below between them
    (`lenses` of these), and a framed window at the far corner; on one side a `canister` drum on a stub with a
    cap; a whip antenna `antenna` long at the back corner. It stands on a tilt yoke with a cross pin, on a pan
    ring, on a neck post with two cables. Mount: under the neck."""
    H.begin(b, size)
    k, d = b["khaki"], b["gunmetal"]
    d.lathe(T((0, 0, 0.3)), [(0.2, 0), (0.26, 0.03), (0.26, 0.1), (0.16, 0.12), (0.16, 0.3), (0.22, 0.32), (0.22, 0.4), (0.1, 0.4)], 28)       # neck post and pan ring
    for s in (-1, 1):
        d.box(T((s * 0.24, 0.0, 0.84)), (0.07, 0.3, 0.4))
        d.cylinder(F((s * 0.29, 0, 0.86), (s, 0, 0), (0, 0, 1)), 0.1, 0.06, 16)
        b["rubber"].rod((s * 0.1, -0.16, 0.36), (s * 0.16, -0.22, 0.95), 0.03, 8)
    d.box(T((0, 0, 0.7)), (0.5, 0.26, 0.08))
    d.cylinder(F((0, 0, 0.86), (1, 0, 0), (0, 0, 1)), 0.05, 0.62, 12)
    head = T((0, 0.08, 1.22))
    H.slab_box(k, head @ F((0, 0, 0), (0, 1, 0), (0, 0, 1)), (1.08, 0.62, 0.8), 0.1, 0.04)
    k.prism(head @ T((0.04, -0.04, 0.31)), M.rect(0.9, 0.6, 0.08), 0.05, 0.02)
    k.prism(head @ T((-0.2, -0.08, 0.36)), M.rect(0.3, 0.3, 0.04), 0.05, 0.015)
    face = head @ Y(0.4)
    spots = [(0.12, 0.02, 0.2, "brass", 0.14), (-0.26, 0.07, 0.13, "gunmetal", 0.1), (-0.1, -0.2, 0.075, "gunmetal", 0.06), (-0.4, -0.16, 0.06, "gunmetal", 0.05)][:lenses]
    for x, z, r, rim, hood in spots:
        H.lens(b, face @ T((-x, z, 0.0)), r, glass=tint("optic", (0.1, 0.12, 0.3), 0.3), steps=2, depth=0.7 * hood, mat=rim, hood=hood)
    solid, cut = M.Geo(), M.Geo()
    solid.prism(face @ T((-0.44, 0.04, -0.02)), M.rect(0.2, 0.36, 0.04), 0.1, 0.02)                    # the corner window
    cut.box(face @ T((-0.44, 0.04, 0.1)), (0.12, 0.26, 0.12))
    H.drilled(k, solid, cut)
    b["glass"].box(face @ T((-0.44, 0.04, 0.03)), (0.12, 0.26, 0.02))
    if canister:
        can = F((-0.54, 0.02, 1.22), (-1, 0, 0), (0, 0, 1))
        d.lathe(can, [(0.08, 0), (0.08, 0.06), (0.17, 0.06), (0.19, 0.09), (0.19, 0.26), (0.15, 0.3), (0.07, 0.3), (0.07, 0.36), (0, 0.36)], 24)
        d.cylinder(F((-0.66, 0.02, 1.02), (0, 0, 1), (0, 1, 0)), 0.06, 0.16, 12)
    if antenna:
        whip(b, (-0.38, -0.18, 1.6), antenna)
        d.box(T((-0.38, -0.18, 1.57)), (0.14, 0.14, 0.06))
    H.bolt_grid(b["machine"], head @ T((0.04, -0.04, 0.36)), 0.78, 0.48, 3, 2, 0.02)
    return H.mount(b, size, UNDER, 0.3, muzzle=face)


@weapon("Sensors", "SERAPH, COCKPIT / SENSOR CLUSTER", "30.webp", (703, 452, 857, 598), view=(-8, 14, 0.86),
        sweeps=[("eyes=1", {"eyes": 1}), ("eyes=4", {"eyes": 4}), ("cables=0", {"cables": 0})])
def seraph_sensor_cluster(b, size="M", eyes=2, cables=3):
    """SERAPH, COCKPIT / SENSOR CLUSTER inset: the sensor face under the helm. A low, broad faceted helm (a flat
    crown panel, three brow facets, a facet down each side) overhanging a wide dark face; in the face `eyes`
    slanted amber slits, a jaw block with a bar across it, a cheek block each side and `cables` cables running
    down from under each eye. (seraph_parts.cockpit's head, without the gorget, as a hardpoint.) Mount: under."""
    H.begin(b, size)
    k, d = b["khaki"], b["gunmetal"]
    up = T((0, 0, 0.85))
    k.hull([(0.36, 0.2, 0.78), (0.42, -0.5, 0.74), (0.44, 0.9, 0.36), (0.94, 0.52, 0.3), (1.04, -0.3, 0.32), (0.52, -0.95, 0.34),
            (0.44, 0.88, 0.16), (0.94, 0.5, 0.1), (1.04, -0.3, 0.0), (0.54, -0.96, 0.0), (0.96, 0.2, 0.0)], matrix=up, mirror=True)
    k.prism(up @ T((0, -0.14, 0.765)) @ RX(-3.3), [(-0.3, -0.3), (0.3, -0.3), (0.26, 0.3), (-0.26, 0.3)], 0.025, 0.012)
    k.prism(up @ F((0, 0.56, 0.585), (0, 0.42, 0.7), (0, 1, 0)), [(-0.3, -0.22), (0.3, -0.22), (0.36, 0.26), (-0.36, 0.26)], 0.02, 0.01)
    for s in (-1, 1):
        k.hull([(s * 0.78, 0.62, 0.2), (s * 1.0, 0.36, 0.16), (s * 0.84, 0.66, -0.4), (s * 1.04, 0.36, -0.44), (s * 1.0, 0.0, 0.1), (s * 1.04, 0.0, -0.44)], matrix=up)
    d.hull([(0.72, 0.6, 0.26), (0.72, 0.1, 0.26), (0.66, 0.7, -0.1), (0.7, 0.1, -0.5), (0.4, 0.78, -0.5)], matrix=up, mirror=True)
    d.box(up @ T((0, 0.84, -0.26)), (0.26, 0.18, 0.4))
    d.box(up @ T((0, 0.9, -0.1)), (0.36, 0.08, 0.07))
    glow = tint("eye_amber", (1.0, 0.28, 0.03), 1.6)
    for s in (-1, 1):
        d.box(up @ T((s * 0.42, 0.76, -0.32)) @ RZ(-18 * s), (0.24, 0.14, 0.24))
        for j in range(cables):
            d.rod(up @ Vector((s * (0.17 + 0.08 * j), 0.82, -0.08)), up @ Vector((s * (0.28 + 0.11 * j), 0.74, -0.5)), 0.025, 8)
        n = max(1, eyes // 2)
        for j in range(n if eyes > 1 else (1 if s == 1 else 0)):
            x = s * (0.34 + 0.0 * j) if eyes > 1 else 0.0
            b[glow].box(up @ T((x, 0.69 + (0.0 if eyes > 1 else 0.07), 0.06 - 0.12 * j)) @ RY(14 * s if eyes > 1 else 0), (0.3 if eyes > 1 else 0.5, 0.03, 0.05))
    d.lathe(T((0, 0, 0.3)), [(0.5, 0), (0.56, 0.04), (0.56, 0.14), (0.4, 0.2), (0.4, 0.1)], 28)                    # the neck ring
    d.cylinder(T((0, 0, 0.45)), 0.42, 0.3, 24)
    return H.mount(b, size, UNDER, 0.3, muzzle=up @ Y(0.9))


@weapon("Sensors", "SERAPH, hero view, the two masts behind the helm", "30.webp", (240, 5, 500, 110), view=(-20, 8, 0.86),
        sweeps=[("height=1.2", {"height": 1.2}), ("slats=0", {"slats": 0})])
def seraph_periscope(b, size="M", height=0.6, slats=3):
    """SERAPH, hero view: the boxed sensor mast standing each side behind the helm (no inset). An upright armoured
    box, its front a thick frame round a dark window with `slats` louvre bars and a glass behind; a lapped cap
    plate; a seam plate on each side; on a stepped foot `height` tall. Mount: under."""
    H.begin(b, size)
    k, d = b["khaki"], b["gunmetal"]
    w, h, dp = 0.7, 0.86, 0.7
    z0 = 0.3 + height
    k.prism(T((0, 0, 0.3)), M.rect(0.9 * w, 0.9 * dp, 0.1), height, 0.04, 0.86)
    solid, cut = M.Geo(), M.Geo()
    solid.prism(T((0, 0, z0)), M.rect(w, dp, 0.07), h, 0.04)
    cut.box(T((0, 0.5 * dp, z0 + 0.52 * h)), (w - 0.24, 0.3, h - 0.3))
    H.drilled(k, solid, cut)
    b["glass"].box(T((0, 0.5 * dp - 0.14, z0 + 0.52 * h)), (w - 0.24, 0.02, h - 0.3))
    for j in range(slats):
        d.box(T((0, 0.5 * dp - 0.06, z0 + 0.52 * h + ((j + 0.5) / slats - 0.5) * (h - 0.3))) @ RX(-25), (w - 0.24, 0.1, 0.025))
    k.prism(T((0, -0.03, z0 + h)), M.rect(w + 0.08, dp + 0.1, 0.06), 0.06, 0.02)
    for s in (-1, 1):
        k.prism(side(s * 0.5 * w, -0.04, z0 + 0.5 * h, s), M.rect(0.6 * dp, 0.7 * h, 0.05), 0.035, 0.012)
    H.bolt_grid(b["machine"], F((0, 0.5 * dp, z0 + 0.52 * h), (0, 1, 0), (0, 0, 1)), w - 0.12, h - 0.14, 2, 2, 0.02)
    return H.mount(b, size, UNDER, 0.3, muzzle=T((0, 0.5 * dp, z0 + 0.5 * h)) @ H.ALONG_Y)


@weapon("Sensors", "PALADIN, LEFT SHOULDER - SENSOR / EW MODULE", "27.webp", (512, 513, 762, 712), view=(-26, 8, 0.86),
        sweeps=[("dome=False", {"dome": False}), ("windows=6", {"windows": 6}), ("optic=False, whips=4", {"optic": False, "whips": 4})])
def paladin_ew_module(b, size="M", dome=True, optic=True, windows=4, whips=2):
    """PALADIN, LEFT SHOULDER - SENSOR / EW MODULE inset. A broad low case with clipped corners; its front face
    a framed panel of `windows` receiver windows, the middle ones lensed; on its roof a flat second tier with a
    strip of three small lenses; above that, on posts, a black radome ball (`dome`) and an optic head with one
    large hooded lens (`optic`); `whips` whip antennas at the back. Mount: under."""
    H.begin(b, size)
    k, d = b["khaki"], b["gunmetal"]
    w, dp, h, z0 = 1.7, 1.2, 0.62, 0.3
    k.prism(T((0, 0, z0)), M.rect(w, dp, 0.16), h, 0.06)
    face = F((0, 0.5 * dp, z0 + 0.5 * h), (0, 1, 0), (0, 0, 1))
    solid, cut = M.Geo(), M.Geo()
    solid.prism(face, M.rect(w - 0.36, h - 0.1, 0.06), 0.07, 0.02)
    pitch = (w - 0.5) / windows
    for i in range(windows):
        cut.box(face @ T(((i + 0.5) * pitch - 0.5 * (w - 0.5), 0, 0.06)), (pitch - 0.07, h - 0.3, 0.1))
    H.drilled(k, solid, cut)
    d.box(face @ T((0, 0, 0.01)), (w - 0.46, h - 0.26, 0.02))
    for i in range(windows):
        x = (i + 0.5) * pitch - 0.5 * (w - 0.5)
        if 0 < i < windows - 1 or windows < 3:
            H.lens(b, face @ T((x, 0, 0.06)), 0.3 * min(pitch, h - 0.3), glass=M_optic(), steps=1, depth=0.03)
        else:
            for j in range(4):
                d.box(face @ T((x, (j - 1.5) * 0.07, 0.03)), (pitch - 0.12, 0.03, 0.03))
    tier = z0 + h
    k.prism(T((0.05, -0.05, tier)), M.rect(w - 0.5, dp - 0.3, 0.1), 0.2, 0.04)
    for i in range(3):
        H.lens(b, F((0.05 + (i - 1) * 0.22, 0.5 * dp - 0.2, tier + 0.1), (0, 1, 0), (0, 0, 1)), 0.055, glass=M_optic(), steps=1, depth=0.02)
    if dome:
        d.lathe(T((0.42, -0.1, tier + 0.2)), [(0.1, 0), (0.1, 0.16), (0.07, 0.2)], 16)
        ball = [(0.21 * math.sin(a), 0.2 + 0.21 * (1 - math.cos(a)) - 0.02) for a in (math.radians(12 * j) for j in range(2, 16))]
        b["plate_dark"].lathe(T((0.42, -0.1, tier + 0.2)), [(0.05, 0.2)] + ball[::-1][::-1] + [(0, 0.2 + 0.42 - 0.02)], 32)
    if optic:
        d.lathe(T((-0.38, -0.05, tier + 0.2)), [(0.09, 0), (0.09, 0.18), (0.13, 0.2), (0.13, 0.24)], 16)
        box = T((-0.38, -0.02, tier + 0.6))
        H.slab_box(k, box @ F((0, 0, 0), (0, 1, 0), (0, 0, 1)), (0.44, 0.36, 0.46), 0.08, 0.03)
        H.lens(b, box @ Y(0.23), 0.14, glass=M_optic(), steps=2, depth=0.08, hood=0.06)
    for i in range(whips):
        whip(b, ((i / max(whips - 1, 1) - 0.5) * (w - 0.5), -0.5 * dp + 0.14, tier + (0.2 if abs((i / max(whips - 1, 1) - 0.5)) < 0.3 else 0.0)), 0.9 + 0.3 * (i % 2))
    return H.mount(b, size, UNDER, 0.3, muzzle=face)


def M_optic():
    return tint("optic", (0.1, 0.12, 0.3), 0.3)


@weapon("Sensors", "KESTREL, COCKPIT / SENSOR ARRAY", "29.webp", (523, 350, 775, 523), view=(-32, -6, 0.86),
        sweeps=[("cols=3, rows=1", {"cols": 3, "rows": 1}), ("cols=3, rows=2", {"cols": 3, "rows": 2}), ("brow=0.2", {"brow": 0.2})])
def kestrel_sensor_array(b, size="M", cols=2, rows=2, brow=0.55):
    """KESTREL, COCKPIT / SENSOR ARRAY inset: the eye cluster under the nose plate. A slab brow plate, creased
    down its middle, overhanging by `brow` a dark pod with clipped corners; in the pod's face `cols` x `rows` red
    lenses in deep ringed sockets, close together. A cheek plate each side. Mount: behind (-y), into the nose."""
    H.begin(b, size)
    k, d = b["khaki"], b["gunmetal"]
    p, r = 0.3, 0.115
    w, h = cols * p + 0.2, rows * p + 0.18
    solid, cut = M.Geo(), M.Geo()
    solid.prism(Y(0.3), M.rect(w, h, 0.09), 0.7, 0.04)
    for i in range(cols):
        for j in range(rows):
            cut.cylinder(Y(0.95, (i - 0.5 * (cols - 1)) * p, (j - 0.5 * (rows - 1)) * p), r, 0.4, 24)
    H.drilled(d, solid, cut)
    red = tint("optic_red", (1.0, 0.05, 0.02), 0.45)
    for i in range(cols):
        for j in range(rows):
            at = Y(0.86, (i - 0.5 * (cols - 1)) * p, (j - 0.5 * (rows - 1)) * p)
            H.ring(b["machine"], at, [(r, 0.1), (r, 0.16), (r + 0.02, 0.16), (r + 0.02, 0.1)], 24)
            b[red].lathe(at, [(r, 0), (0.7 * r, 0.03), (0, 0.045)], 20)
    k.hull([(0.0, 0.2, 0.5 * h + 0.2), (0.5 * w + 0.22, 0.2, 0.5 * h + 0.06), (0.0, 1.0 + brow, 0.5 * h + 0.1), (0.5 * w + 0.12, 1.0 + brow, 0.5 * h + 0.0),
            (0.0, 0.2, 0.5 * h + 0.08), (0.5 * w + 0.22, 0.2, 0.5 * h - 0.06), (0.0, 1.0 + brow, 0.5 * h + 0.03), (0.5 * w + 0.12, 1.0 + brow, 0.5 * h - 0.07)], mirror=True)
    for s in (-1, 1):
        k.hull([(s * (0.5 * w + 0.03), 0.25, 0.5 * h), (s * (0.5 * w + 0.03), 0.95, 0.5 * h - 0.05), (s * (0.5 * w + 0.03), 0.3, -0.5 * h - 0.05), (s * (0.5 * w + 0.03), 0.8, -0.5 * h),
                (s * (0.5 * w + 0.14), 0.25, 0.5 * h - 0.05), (s * (0.5 * w + 0.12), 0.85, 0.5 * h - 0.1), (s * (0.5 * w + 0.12), 0.3, -0.5 * h)])
    return H.mount(b, size, F((0, 0, 0), (0, -1, 0), (0, 0, 1)), 0.3, muzzle=Y(1.0))


@weapon("Sensors", "Walker (sheet 23), nose lens boxes", "23.webp", (290, 220, 410, 330), view=(-30, 4, 0.86),
        sweeps=[("cols=1, rows=2", {"cols": 1, "rows": 2}), ("cols=3, rows=1", {"cols": 3, "rows": 1})])
def walker_lens_box(b, size="M", cols=2, rows=2):
    """The walker of sheet 23: the lens boxes in the nose. `rows` tiers, each a slab-fronted box set back from
    the one below, carrying `cols` square frames with rounded corners; in each frame a deep well and a dark
    round lens. Mount: behind (-y), into the hull."""
    H.begin(b, size)
    k, d = b["khaki"], b["gunmetal"]
    p = 0.56
    for j in range(rows):
        z = (j - 0.5 * (rows - 1)) * 0.52
        y1 = 1.2 - 0.14 * j
        w = cols * p + 0.2 - 0.06 * j
        solid, cut = M.Geo(), M.Geo()
        solid.prism(Y(0.3, 0, z), M.rect(w, 0.48, 0.07), y1 - 0.3, 0.04)
        for i in range(cols):
            cut.prism(Y(y1 - 0.2, (i - 0.5 * (cols - 1)) * p, z), M.rect(0.42, 0.34, 0.09), 0.5, 0.0)
        H.drilled(k, solid, cut)
        for i in range(cols):
            x = (i - 0.5 * (cols - 1)) * p
            d.box(T((x, y1 - 0.24, z)), (0.44, 0.06, 0.36))
            H.lens(b, Y(y1 - 0.1, x, z), 0.11, glass=M_optic(), steps=2, depth=0.06, hood=0.0)
    k.prism(T((0, 0.7, 0.26 * rows + 0.02)), M.rect(cols * p + 0.3, 0.9, 0.08), 0.06, 0.02)
    return H.mount(b, size, F((0, 0, 0), (0, -1, 0), (0, 0, 1)), 0.3, muzzle=Y(1.2))
