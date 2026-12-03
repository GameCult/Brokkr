"""Energy emitters, each built to a concept sheet's inset. Aetheria hardpoint type: Energy. The beam leaves
along +y; the mount is at the origin facing -y unless the docstring says otherwise. Metres at size M."""
import math
from mathutils import Matrix, Vector
import mechlib as M
import hardpoint as H
from hardpoint import F, T, RX, RY, RZ, Y, weapon, pick

REAR = F((0, 0, 0), (0, -1, 0), (0, 0, 1))


def side(x, y, z, s=1):
    return F((x, y, z), (s, 0, 0), (0, 0, 1))


def amber():
    if "amber" not in M.MATS:
        M.material("amber", (0.02, 0.01, 0.0), 0.0, 0.3, emission=((1.0, 0.3, 0.02), 1.1))
    return "amber"


@weapon("Energy", "BREAKER, CHEST WEAPONS (short-range energy cannons)", "24.webp", (255, 580, 512, 755), view=(-24, 4, 0.86),
        sweeps=[("lamps=2", {"lamps": 2}), ("coils=5", {"coils": 5}), ("hood=False", {"hood": False})])
def breaker_chest_cannon(b, size="M", lamps=1, coils=3, hood=True):
    """BREAKER, CHEST WEAPONS inset. A square armoured box let into the chest: a thick frame with clipped corners,
    its roof run forward as a `hood`, round a deep dark well; at the back of the well a warm glowing lens in a
    stepped bezel (`lamps` of them, the second smaller, as the right-hand cannon shows) on a stack of `coils`
    emitter coils; a sill plate under the mouth. Mount: behind, into the chest."""
    H.begin(b, size)
    k, d = b["khaki"], b["gunmetal"]
    w, depth = 1.0, 1.0
    solid, cut = M.Geo(), M.Geo()
    solid.prism(Y(0.3), M.rect(w, w, 0.12), depth, 0.05)
    cut.prism(Y(0.55), M.rect(w - 0.3, w - 0.3, 0.06), depth, 0.0)
    H.drilled(k, solid, cut)
    if hood:
        k.prism(T((0, 0.3 + 0.5 * depth + 0.1, 0.5 * w)), M.rect(w + 0.06, depth + 0.2, (0.05, 0.05, 0.16, 0.16)), 0.08, 0.03)
    k.prism(T((0, 0.3 + depth + 0.02, -0.5 * w - 0.02)) @ RX(18), M.rect(w - 0.1, 0.3, 0.04), 0.07, 0.02)
    d.box(T((0, 0.62, 0)), (w - 0.28, 0.1, w - 0.28))
    spots = [(0.0, 0.0, 0.12)] if lamps == 1 else [(-0.12, -0.08, 0.13), (0.17, 0.12, 0.08)] + [(0.2, -0.2, 0.07)] * (lamps > 2)
    for x, z, r in spots:
        at = Y(0.66, x, z)
        H.coil_stack(b, at, 1.35 * r, coils, 0.3 * r)
        top = at @ T((0, 0, coils * 0.3 * r + 0.75 * r))
        H.lens(b, top, r, glass=amber(), steps=2, depth=0.35 * r)
    for s in (-1, 1):
        H.bolt_grid(b["machine"], side(s * 0.5 * w, 0.3 + 0.5 * depth, 0, s), 0.7 * depth, 0.7 * w, 2, 2, 0.026)
    return H.mount(b, size, REAR, 0.3, muzzle=Y(0.3 + depth))


@weapon("Energy", "SERAPH, LEFT FOREARM ENERGY EMITTER", "30.webp", (863, 620, 1017, 790), view=(-32, 0, 0.9),
        sweeps=[("cells=3", {"cells": 3}), ("cells=8, slats=13", {"cells": 8, "slats": 13}), ("length=1.6", {"length": 1.6})])
def seraph_emitter(b, size="M", cells=5, slats=9, length=2.5):
    """SERAPH, LEFT FOREARM ENERGY EMITTER inset. A long box of slab walls with clipped corners, open at the mouth;
    each side a framed recess of `slats` louvres; the mouth two nested frames stepping in to a stack of `cells`
    emitter cells on a spine; a rail along the top, a clamp block at the back, a chin frame under the mouth.
    (seraph_parts.emitter with its counts and a size class.)"""
    H.begin(b, size)
    d = b["gunmetal"]
    L, w, h, t, y0 = length, 1.0, 1.25, 0.09, 0.3
    for s in (-1, 1):
        d.box(T((s * (0.5 * w - 0.5 * t), y0 + 0.5 * L, 0)), (t, L, h - 0.26))
        d.box(T((0, y0 + 0.5 * L, s * (0.5 * h - 0.5 * t))), (w - 0.26, L, t))
        for u in (-1, 1):
            d.box(T((s * (0.5 * w - 0.09), y0 + 0.5 * L, u * (0.5 * h - 0.09))) @ RY(45 * s * u), (0.2, L, t))
        H.louvres(d, side(s * 0.5 * w, y0 + 0.48 * L, 0.0, s), 0.62 * L, 0.72, slats, 0.06)
    d.box(T((0, y0 + 0.02, 0)), (w - 0.2, 0.04, h - 0.2))
    for fw, fh, y, ft in ((w + 0.14, h + 0.14, L - 0.12, 0.16), (w - 0.28, h - 0.3, L - 0.26, 0.1)):
        for s in (-1, 1):
            d.box(T((s * (0.5 * fw - 0.5 * ft), y0 + y, 0)), (ft, 0.24, fh))
            d.box(T((0, y0 + y, s * (0.5 * fh - 0.5 * ft))), (fw, 0.24, ft))
    pitch = 0.72 / cells
    for j in range(cells):
        z = (j - 0.5 * (cells - 1)) * pitch
        d.box(T((0, y0 + L - 0.5, z)), (0.34, 0.2, 0.6 * pitch))
        b["glow_blue"].box(T((0, y0 + L - 0.39, z)), (0.2, 0.02, 0.2 * pitch))
    d.box(T((0, y0 + L - 0.5, 0)), (0.12, 0.3, 0.86))
    d.box(T((0, y0 + 0.55 * L, 0.5 * h + 0.06)), (0.3, 0.8 * L, 0.12))
    for y in (0.3, 0.55, 0.8):
        d.box(T((0, y0 + y * L, 0.5 * h + 0.14)), (0.4, 0.12, 0.08))
    d.box(T((0, y0 + L - 0.2, -0.5 * h - 0.1)), (0.6, 0.5, 0.16))
    d.box(T((0, y0 + L - 0.02, -0.5 * h - 0.02)), (0.76, 0.08, 0.28))
    d.hull([(0.56, 0.3, 0.7), (0.5, 0.6, 0.74), (0.62, 0.3, -0.5), (0.58, 0.55, -0.4), (0.3, 0.3, 0.86), (0.28, 0.58, 0.86)], mirror=True)
    return H.mount(b, size, REAR, 0.3, muzzle=Y(y0 + L))


@weapon("Energy", "R-3, RIGHT ARM WEAPON (integrated laser)", "26.webp", (190, 728, 364, 918), view=(-36, 6, 0.9),
        sweeps=[("fins=0", {"fins": 0}), ("fins=12", {"fins": 12}), ("sleeves=4", {"sleeves": 4})])
def r3_laser(b, size="M", fins=7, sleeves=2):
    """R-3, RIGHT ARM WEAPON inset. A long rectangular case with a raised framed panel on each side (the outboard
    one carrying a hazard triangle) and a ribbed heat rail of `fins` fins along the top; from its front face a
    dark barrel of `sleeves` stepped sleeves, each ringed, ending in a thick-lipped tube with the lens deep in it."""
    H.begin(b, size)
    k, d = b["khaki"], b["gunmetal"]
    H.slab_box(k, Y(1.3), (0.56, 0.7, 2.0), 0.06, 0.03)
    for s in (-1, 1):
        k.prism(side(s * 0.28, 1.45, 0.0, s), M.rect(1.1, 0.46, 0.05), 0.045, 0.015)
        d.box(T((s * 0.29, 0.7, 0.0)), (0.05, 0.3, 0.5))
    b["accent_yellow"].prism(side(0.326, 1.6, 0.0), [(0.13, -0.11), (0.0, 0.12), (-0.13, -0.11)], 0.004, 0.0)
    d.box(T((0, 1.3, 0.38)), (0.3, 1.9, 0.07))
    if fins:
        H.heat_fins(d, Y(1.3, 0, 0.47), 0.4, 0.12, fins, 1.7 / fins, 0.4 * 1.7 / fins)
    d.prism(Y(2.3), M.rect(0.5, 0.62, 0.1), 0.12, 0.03)
    at, r, stations, z = Y(2.42), 0.24, [], 0.0
    for i in range(sleeves):
        ri = r * (1.0 - 0.14 * i)
        stations += [(z, ri), (z + 0.24, ri)]
        H.bands(d, at, ri, [z + 0.06], 0.05, 0.02)
        z += 0.24
    rm = r * (1.0 - 0.14 * sleeves)
    stations += [(z, rm), (z + 0.3, rm), (z + 0.3, 1.18 * rm), (z + 0.5, 1.18 * rm)]
    H.barrel(d, at, stations, 0.84 * rm, depth=0.32, lip=0.02)
    b["glass"].lathe(at @ T((0, 0, z + 0.18)), [(0.84 * rm, 0), (0.5 * rm, 0.03), (0, 0.04)], 24)
    return H.mount(b, size, REAR, 0.3, muzzle=at @ T((0, 0, z + 0.5)))


@weapon("Energy", "MCR-3, LEFT ARM (LASER EMITTER / MANIPULATOR)", "25.webp", (822, 607, 1020, 778), view=(-30, 6, 0.8),
        sweeps=[("cells=2", {"cells": 2}), ("cells=4", {"cells": 4}), ("shutter=True", {"shutter": True})])
def mcr3_laser_emitter(b, size="M", cells=1, shutter=False):
    """MCR-3, LEFT ARM (LASER EMITTER / MANIPULATOR) inset: the emitter block at the wrist, over the hand. A squat
    box with chamfered edges on the end of the forearm's sleeve; its face a square frame round an amber emitter
    pane (`cells` panes, divided by bars); a rim plate round the box behind the face; `shutter` adds the two
    half doors, drawn open, that the frame's side lugs carry. Heat fins down the back. Mount: behind, on the forearm."""
    H.begin(b, size)
    k, d = b["khaki"], b["gunmetal"]
    w = 0.7
    k.prism(Y(0.3), M.rect(0.8, 0.9, 0.1), 0.7, 0.03)                                     # the forearm sleeve's end
    solid, cut = M.Geo(), M.Geo()
    solid.prism(Y(0.95), M.rect(w, w, 0.1), 0.6, 0.05)
    cut.box(T((0, 1.6, 0)), (w - 0.26, 0.3, w - 0.26))
    H.drilled(k, solid, cut)
    k.prism(Y(1.2), M.rect(w + 0.1, w + 0.1, 0.12), 0.09, 0.02)
    d.box(T((0, 1.42, 0)), (w - 0.24, 0.06, w - 0.24))
    n = max(1, round(math.sqrt(cells)))
    m = math.ceil(cells / n)
    pane = (w - 0.3)
    for i in range(m):
        for j in range(n):
            b[amber()].box(T(((i - 0.5 * (m - 1)) * pane / m, 1.46, (j - 0.5 * (n - 1)) * pane / n)), (pane / m - 0.03, 0.02, pane / n - 0.03))
    H.heat_fins(d, F((0, 0.98, 0.5 * w), (0, 1, 0), (1, 0, 0)), 0.1, 0.5 * w, 5, 0.07)
    for s in (-1, 1):
        d.box(T((s * 0.5 * w, 1.5, 0)), (0.06, 0.08, 0.3))
        if shutter:
            k.prism(T((s * (0.5 * w + 0.03), 1.55, 0)) @ RZ(-s * 70) @ F((0, 0, 0), (0, 1, 0), (0, 0, 1)) @ T((-s * 0.11, 0, 0)), M.rect(0.22, w - 0.2, 0.03), 0.03, 0.01)
    return H.mount(b, size, REAR, 0.3, muzzle=Y(1.56))


@weapon("Energy", "PALADIN, LEFT FOREARM - MANIPULATOR & ENERGY (defensive energy weapon)", "27.webp", (207, 742, 390, 930), view=(-34, -6, 0.9),
        sweeps=[("coils=2, fins=8", {"coils": 2, "fins": 8}), ("coils=7", {"coils": 7}), ("fins=24", {"fins": 24})])
def paladin_energy_emitter(b, size="M", coils=4, fins=14):
    """PALADIN, LEFT FOREARM - MANIPULATOR & ENERGY inset: the emitter carried beside the hand. A slab case with
    a raised panel and a top plate; out of its end a round emitter: a ring of `fins` radial heat fins round a
    stack of `coils` brass coils, a heavy mouth ring, and deep in the mouth an amber lens."""
    H.begin(b, size)
    k, d = b["khaki"], b["gunmetal"]
    H.slab_box(k, Y(1.05), (0.8, 0.9, 1.5), 0.09, 0.03)
    k.prism(T((0, 1.0, 0.45)), M.rect(0.56, 1.1, 0.07), 0.07, 0.02)
    for s in (-1, 1):
        k.prism(side(s * 0.4, 1.05, 0.0, s), M.rect(1.1, 0.56, 0.06), 0.05, 0.02)
        k.prism(side(s * 0.45, 1.25, 0.0, s), M.rect(0.4, 0.3, 0.04), 0.03, 0.01)
    at, r = Y(1.8), 0.3
    pitch = 0.5 / coils
    d.lathe(at, [(0.42, 0), (0.42, 0.06), (r + 0.02, 0.1), (r - 0.06, 0.1)], 32)
    H.coil_stack(b, at @ T((0, 0, 0.1)), r - 0.06, coils, pitch)
    H.radial_fins(d, at @ T((0, 0, 0.1)), r - 0.04, r + 0.1, 0.5, fins, 0.025)
    mouth = at @ T((0, 0, 0.6))
    H.ring(d, mouth, [(r - 0.08, 0), (r + 0.12, 0), (r + 0.12, 0.12), (r + 0.06, 0.18), (r - 0.04, 0.18), (r - 0.08, 0.1)], 40)
    H.lens(b, mouth @ T((0, 0, -0.16)), 0.17, glass=amber(), steps=2, depth=0.08)
    return H.mount(b, size, REAR, 0.3, muzzle=mouth @ T((0, 0, 0.18)))


@weapon("Energy", "WYVERN, PARTICLE PROJECTOR (chest, in a deep cylindrical socket)", "35.webp", (830, 130, 1024, 268), view=(-22, 4, 0.86),
        sweeps=[("fins=12", {"fins": 12}), ("depth=1.4", {"depth": 1.4}), ("channels=2", {"channels": 2})])
def wyvern_particle_projector(b, size="M", fins=8, channels=4, depth=1.0, r=0.5):
    """WYVERN, PARTICLE PROJECTOR inset, placed as the design prompt says: 'in a deep armoured cylindrical socket
    with visible structural reinforcement and cooling channels'. The origin is the socket's mouth, the beam leaves
    along +y. A thick bolted mouth ring of armour, eight-sided outside as the inset's shroud is; a liner tube
    `depth` deep; down the liner `fins` radial webs (the reinforcement) and between them `channels` grooved cooling
    rings; on the axis the projector itself, a stepped barrel of three sleeves ending in a hooded lens set well
    inside the mouth. Mount: the socket's floor (-y)."""
    H.begin(b, size)
    k, d, m = b["khaki"], b["gunmetal"], b["machine"]
    mouth = Y(0.0)
    octa = [(1.36 * r * math.cos(math.radians(22.5 + 45 * j)), 1.36 * r * math.sin(math.radians(22.5 + 45 * j))) for j in range(8)]
    solid, cut = M.Geo(), M.Geo()
    solid.prism(Y(-0.22), octa, 0.34, 0.05)
    cut.cylinder(Y(-0.1), r, 1.0, 48)
    H.drilled(k, solid, cut)
    H.ring(d, Y(-depth), [(r, 0.0), (r + 0.06, 0.0), (r + 0.06, depth - 0.02), (r, depth - 0.02)], 48)       # the liner
    d.lathe(Y(-depth - 0.08), [(r + 0.06, 0.0), (r + 0.06, 0.08), (0, 0.08)], 48)                             # its floor
    m.bolts(mouth @ T((0, 0, 0.12)), 1.16 * r, 8, 0.07 * r, start=math.pi / 8)
    H.radial_fins(d, Y(-depth), 0.62 * r, r, depth - 0.12, fins, 0.035)
    for j in range(channels):
        z = -depth + (depth - 0.2) * (j + 0.5) / channels
        H.ring(m, Y(z), [(0.86 * r, 0.0), (0.99 * r, 0.0), (0.99 * r, 0.07), (0.93 * r, 0.07), (0.93 * r, 0.04), (0.86 * r, 0.04)], 48)
    at = Y(-depth)
    H.barrel(d, at, [(0.0, 0.6 * r), (0.3 * depth, 0.6 * r), (0.3 * depth, 0.52 * r), (0.55 * depth, 0.52 * r), (0.55 * depth, 0.46 * r), (0.8 * depth, 0.46 * r)], 0.36 * r, depth=0.2 * depth, lip=0.02)
    for z in (0.14, 0.42, 0.68):
        m.lathe(at @ T((0, 0, z * depth)), [(0.64 * r, 0.0), (0.64 * r, 0.05), (0.52 * r, 0.05)], 40)
    H.lens(b, at @ T((0, 0, 0.64 * depth)), 0.34 * r, steps=3, depth=0.1)
    return H.mount(b, size, F((0, -depth - 0.08, 0), (0, -1, 0), (0, 0, 1)), 0.2, muzzle=mouth)


@weapon("Energy", "WYVERN, FOREARM LASER EMITTER (small defensive laser, built into each forearm)", "35.webp", (830, 270, 1024, 408), view=(-34, 8, 0.9),
        sweeps=[("rods=5", {"rods": 5}), ("lames=5", {"lames": 5})])
def wyvern_forearm_laser(b, size="M", rods=3, lames=3, length=1.2):
    """WYVERN, FOREARM LASER EMITTER inset. The forearm's own housing, `lames` lapped armour lames over its back
    stepping down toward the wrist, a ribbed collar, and out of the wrist end a tight cluster: one stepped emitter
    tube with a lens, and round it `rods` thin tuning rods of unequal length. The beam leaves along +y; the origin
    is the housing's elbow end. Mount: the elbow end (-y)."""
    H.begin(b, size)
    k, d, m = b["khaki"], b["gunmetal"], b["machine"]
    H.slab_box(d, Y(0.5 * length), (0.4, 0.4, length), 0.08, 0.02)
    for j in range(lames):
        y0 = length * (0.06 + 0.86 * j / lames)
        w = 0.56 - 0.07 * j
        k.prism(F((0, y0 + 0.43 * length / lames, 0.2 + 0.035 * (lames - 1 - j)), (0, 0, 1), (0, 1, 0)), M.rect(w, 0.92 * length / lames, (0.03, 0.03, 0.09, 0.09)), 0.09, 0.035)
        for s in (-1, 1):
            k.prism(side(s * 0.2, y0 + 0.43 * length / lames, 0.0, s), M.rect(0.8 * length / lames, 0.34, 0.05), 0.07 + 0.02 * (lames - 1 - j), 0.03)
    d.lathe(Y(length), [(0.22, 0.0), (0.22, 0.05), (0.19, 0.07), (0.19, 0.11), (0.22, 0.13), (0.22, 0.17), (0.12, 0.2), (0, 0.2)], 32)
    at = Y(length + 0.17)
    H.barrel(d, at, [(0.0, 0.075), (0.16, 0.075), (0.16, 0.06), (0.34, 0.06), (0.34, 0.045), (0.55, 0.045)], 0.028, depth=0.12, lip=0.008, segments=24)
    b["glass"].lathe(at @ T((0, 0, 0.44)), [(0.028, 0), (0.014, 0.008), (0, 0.01)], 12)
    for j in range(rods):
        a = 2 * math.pi * (j + 0.5) / rods
        p = Vector((0.13 * math.cos(a), length + 0.17, 0.13 * math.sin(a)))
        m.rod(p, p + Vector((0, 0.2 + 0.11 * ((j * 2) % 3), 0)), 0.022, 10)
        m.rod(p, p + Vector((0, 0.06, 0)), 0.036, 10)
    return H.mount(b, size, REAR, 0.2, muzzle=at @ T((0, 0, 0.55)))
