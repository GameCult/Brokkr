"""Rotary and multi-barrel weapons, each built to a concept sheet. Aetheria hardpoint type: Ballistic. Mount at
the origin facing -y, the bores along +y, metres at size M."""
import math
from mathutils import Matrix, Vector
import mechlib as M
import hardpoint as H
from hardpoint import F, T, RX, RY, RZ, Y, weapon, pick

REAR = F((0, 0, 0), (0, -1, 0), (0, 0, 1))


@weapon("Ballistic", "CHIMERA, RIGHT WEAPON ASSEMBLY (320 mm rotary cannon)", "28.webp", (207, 760, 408, 990), view=(-34, 0, 0.9),
        sweeps=[("bores=4", {"bores": 4}), ("bores=8, belt=False", {"bores": 8, "belt": False}), ("jacket=5.0", {"jacket": 5.0})])
def chimera_rotary_cannon(b, size="M", bores=6, belt=True, jacket=3.4):
    """CHIMERA, RIGHT WEAPON ASSEMBLY inset and the hero's right arm. One great jacketed barrel in banded lengths,
    a collar, and a revolver muzzle: a drum wider than the jacket whose face carries a centre bore ringed by
    `bores` smaller bores, with two rings of ports round its side. The breech is a stack of toothed rings between
    olive blocks; from under it a linked ammunition belt hangs in a loop and returns behind (`belt`)."""
    H.begin(b, size)
    d, k, R = b["gunmetal"], b["olive"], 0.36
    breech = Y(0.3)
    d.lathe(breech, [(0.5, 0), (0.62, 0.04), (0.62, 0.3), (0.74, 0.3), (0.74, 0.52), (0.6, 0.52), (0.6, 0.7), (0.78, 0.7), (0.78, 0.98), (0.62, 0.98), (0.62, 1.2), (0.52, 1.3), (0.4, 1.3)], 40)
    H.rails(d, breech, 0.74, 0.32, 0.5, 20, 0.1, 0.06)
    H.rails(d, breech, 0.78, 0.72, 0.96, 24, 0.09, 0.06, 7.5)
    for s in (-1, 1):
        k.hull([(s * 0.5, 0.36, 0.6), (s * 0.5, 1.5, 0.6), (s * 0.95, 0.4, 0.2), (s * 0.95, 1.4, 0.24), (s * 0.95, 0.4, -0.3), (s * 0.95, 1.4, -0.26), (s * 0.6, 0.36, -0.5), (s * 0.6, 1.5, -0.46), (s * 0.4, 1.7, 0.4), (s * 0.7, 1.7, 0.0)])
    k.prism(T((0, 0.95, 0.74)), M.rect(0.8, 1.1, 0.1), 0.2, 0.04)
    k.prism(T((0, 1.1, 0.94)), M.rect(0.44, 0.6, 0.06), 0.1, 0.03)
    at = Y(1.6)
    H.barrel(d, at, [(-0.1, 1.4 * R), (0.5, 1.4 * R), (0.55, 1.22 * R), (0.9, 1.22 * R), (0.95, R), (jacket, R), (jacket, 1.14 * R), (jacket + 0.3, 1.14 * R), (jacket + 0.33, R), (jacket + 0.42, R)], 0.5 * R, depth=0.2)
    seams = [0.95 + (jacket - 0.95) * (i + 1) / 4 for i in range(3)]
    H.bands(d, at, R, seams, 0.05, 0.02)
    H.bands(d, at, 1.4 * R, [0.1, 0.3], 0.08, 0.03)
    drum = at @ T((0, 0, jacket + 0.4))
    solid, cut = M.Geo(), M.Geo()
    Rd, Ld = 1.42 * R, 0.82
    solid.lathe(drum, [(0, 0), (0.98 * Rd, 0), (Rd, 0.04), (Rd, Ld - 0.06), (0.9 * Rd, Ld), (0, Ld)], 48)
    cut.cylinder(drum @ T((0, 0, 0.5 * Ld + 0.1)), 0.46 * R, Ld, 28)
    for j in range(bores):
        cut.cylinder(drum @ RZ(360 * j / bores) @ T((0.98 * R, 0, Ld - 0.2)), 0.19 * R * min(1.0, 6 / bores) ** 0.5, 0.6, 18)
    for row in range(2):
        for j in range(pick(size, 8, 10, 12)):
            cut.box(drum @ T((0, 0, 0.22 + 0.3 * row)) @ RZ(360 * (j + 0.5 * row) / pick(size, 8, 10, 12)) @ T((Rd, 0, 0)), (0.3, 0.13, 0.15))
    H.drilled(d, solid, cut)
    H.bands(d, drum, Rd, [0.04], 0.07, 0.025)
    if belt:
        pts = [Vector((0.55, 0.9, -0.5))] + H.arc_points((0.55, 0.75, -1.5), 1.0, 75, -215, 14)
        H.feed_chute(b, pts, 0.42, 0.2, 0.17)
        d.box(T((0.55, 0.9, -0.42)), (0.52, 0.5, 0.3))
    return H.mount(b, size, REAR, 0.3, muzzle=drum @ T((0, 0, Ld)))


@weapon("Ballistic", "PALADIN, RIGHT FOREARM - BALLISTIC WEAPON", "27.webp", (0, 742, 205, 930), view=(-36, 2, 0.9),
        sweeps=[("barrels=2", {"barrels": 2}), ("barrels=6 (not drawn)", {"barrels": 6}), ("plates=False", {"plates": False})])
def paladin_gatling(b, size="M", barrels=3, plates=True):
    """PALADIN, RIGHT FOREARM - BALLISTIC WEAPON inset. A bundle of `barrels` barrels held by two clamp plates: each
    barrel a jacket, a recoil sleeve step, a tube and a muzzle of two collars with a bright bored lip; the upper
    barrel shorter than the lower ones, as drawn. A dark receiver; with `plates`, the forearm's slab plates lapped
    over it and a rail block on top. The sheet draws three; two is its lower pair, and six on a spindle is this
    library's rotary reading of the same bundle, not a drawing."""
    H.begin(b, size)
    d, k = b["gunmetal"], b["khaki"]
    R = 0.15 if barrels <= 3 else 0.11
    ring = 0.2 if barrels == 2 else 0.24 if barrels == 3 else 0.3
    d.lathe(Y(0.3), [(0.5, 0), (0.56, 0.05), (0.56, 1.1), (0.46, 1.2), (0.3, 1.2)], 10)
    spots = []
    for j in range(barrels):
        a = math.radians(90 + 360 * j / barrels + (0 if barrels != 2 else 0))
        spots.append((ring * math.cos(a), ring * math.sin(a)))
    for j, (x, z) in enumerate(spots):
        L = 2.6 if not (barrels == 3 and j == 0) else 2.0
        at = Y(1.4, x, z)
        H.barrel(d, at, [(0, 1.3 * R), (0.7, 1.3 * R), (0.74, 1.12 * R), (1.2, 1.12 * R), (1.24, R), (L, R)], 0.62 * R, depth=0.5)
        H.bands(d, at, R, [L - 0.34, L - 0.14], 0.11, 0.03)
        H.ring(b["steel"], at @ T((0, 0, L)), [(0.62 * R, -0.01), (0.96 * R, -0.01), (0.96 * R, 0.03), (0.7 * R, 0.03), (0.62 * R, 0.0)], 32)
        H.bands(d, at, 1.3 * R, [0.3], 0.08, 0.02)
    for y in (2.15, 2.9):
        solid, cut = M.Geo(), M.Geo()
        solid.lathe(Y(y), [(0, 0), (ring + 1.55 * R, 0), (ring + 1.55 * R, 0.07), (0, 0.07)], 4 * max(barrels, 3))
        for j, (x, z) in enumerate(spots):
            if y < 2.4 + (0.0 if not (barrels == 3 and j == 0) else 0.6) + 1.0:
                cut.cylinder(Y(y, x, z), 1.1 * R, 0.3, 20)
        H.drilled(d, solid, cut)
    if barrels > 3:
        d.cylinder(Y(2.4), 0.07, 2.2, 14)
    if plates:
        for s in (-1, 1):
            k.hull([(s * 0.6, 0.3, 0.4), (s * 0.6, 1.5, 0.36), (s * 0.66, 0.3, -0.3), (s * 0.66, 1.4, -0.3), (s * 0.44, 0.3, 0.62), (s * 0.44, 1.6, 0.56), (s * 0.5, 1.75, 0.2)])
        k.prism(T((0, 1.0, 0.6)), M.rect(0.6, 1.3, 0.1), 0.12, 0.04)
        d.box(T((0, 1.5, 0.74)), (0.2, 1.3, 0.1))
        for i in range(5):
            d.box(T((0, 1.0 + 0.25 * i, 0.8)), (0.26, 0.1, 0.05))
    return H.mount(b, size, REAR, 0.3, muzzle=Y(4.0))
