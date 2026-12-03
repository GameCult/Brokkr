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


def red_eye():
    if "red_eye" not in M.MATS:
        M.material("red_eye", (0.05, 0.0, 0.0), 0.0, 0.15, emission=((1.0, 0.06, 0.03), 9.0), coat=1.0)
    return "red_eye"


@weapon("Energy", "STAG, ARM DETAIL: DEFENSIVE LASER EMITTER (built into the forearm)", "37.webp", (880, 445, 1020, 612), view=(-34, 6, 0.9),
        sweeps=[("length=1.4", {"length": 1.4}), ("lens=0.16", {"lens": 0.16})])
def stag_laser(b, size="M", length=1.1, lens=0.12, plates=3):
    """STAG, ARM DETAIL (DEFENSIVE LASER EMITTER) inset and the hero view's right forearm: the emitter built into
    the forearm, a deep box housing as long as the forearm, its sides lapped by `plates` stepped armour plates;
    its muzzle end a framed dark face with a round red lens in a stepped bezel low on it and a small sensor
    above; a ribbed collar at the back. Mount: at the origin, facing -y (the elbow end); the beam leaves +y."""
    H.begin(b, size)
    k, d = b["khaki"], b["gunmetal"]
    w, h = 0.58, 0.56
    k.prism(Y(0.0), M.rect(w, h, 0.08), length, 0.05)                                                # the housing
    for i in range(plates):                                                                           # lapped plates, stepping toward the muzzle
        y0 = 0.08 + i * (length - 0.2) / plates
        k.prism(T((0, y0 + 0.5 * (length - 0.2) / plates, 0.5 * h - 0.01)), M.rect(w - 0.08 - 0.03 * i, (length - 0.24) / plates, 0.04), 0.05 + 0.015 * i, 0.02)
        for s in (-1, 1):
            k.prism(side(s * (0.5 * w - 0.01), y0 + 0.5 * (length - 0.2) / plates, 0.02, s), M.rect((length - 0.24) / plates, h - 0.14, 0.04), 0.045, 0.018)
    solid, cut = M.Geo(), M.Geo()                                                                    # the muzzle's frame
    solid.prism(Y(length - 0.02), M.rect(w + 0.06, h + 0.06, 0.1), 0.16, 0.03)
    cut.box(T((0, length + 0.14, 0)), (w - 0.1, 0.2, h - 0.1))
    H.drilled(k, solid, cut)
    d.box(T((0, length + 0.05, 0)), (w - 0.1, 0.04, h - 0.1))
    H.lens(b, Y(length + 0.07, z=-0.08), lens, glass=red_eye(), steps=3, hood=0.02)
    H.lens(b, Y(length + 0.07, x=0.16, z=0.14), 0.035, steps=1)
    for j in range(4):                                                                               # the collar
        d.lathe(Y(-0.02 - 0.05 * j), [(0.0, 0.0), (0.3, 0.0), (0.3, 0.03), (0.0, 0.03)], 24)
    return H.mount(b, size, REAR @ T((0, 0, 0.2)), 0.2, muzzle=Y(length + 0.1))
