"""Forearm-integrated weapon housings: the forearm is the weapon's body. Aetheria hardpoint type: Ballistic or
Energy, by what the housing carries. Mount at the origin facing -y (the elbow), the bore along +y, metres at size M."""
import math
from mathutils import Matrix, Vector
import mechlib as M
import hardpoint as H
from hardpoint import F, T, RX, RY, RZ, Y, weapon, pick

REAR = F((0, 0, 0), (0, -1, 0), (0, 0, 1))


def side(x, y, z, s=1):
    return F((x, y, z), (s, 0, 0), (0, 0, 1))


@weapon("Ballistic", "BREAKER, FOREARM CANNON, the housing alone", "24.webp", (515, 580, 790, 755), view=(-40, 10, 0.8),
        sweeps=[("cheeks=False", {"cheeks": False}), ("length=2.2", {"length": 2.2})])
def breaker_housing(b, size="M", cheeks=True, length=1.6, scaled=False):
    """BREAKER, FOREARM CANNON inset: the forearm block the cannon fires through. A main block with clipped long
    edges; a roof plate and a stepped nose block; with `cheeks`, an applique plate on each side, the outboard one
    thick and clipped at its lower front corner, each on bolts; under the nose a dark clamp block with two ram
    stubs. The bore's mouth is open: a cannon (weapons_ballistic.breaker_cannon) passes through it."""
    if not scaled:
        H.begin(b, size)
    k, d = b["khaki"], b["gunmetal"]
    y0, y1 = 0.3, 0.3 + length
    mid = 0.5 * (y0 + y1)
    solid, cut = M.Geo(), M.Geo()
    H.slab_box(solid, Y(mid), (1.3, 1.24, length), 0.22, 0.03)
    cut.cylinder(Y(mid), 0.44, length + 0.4, 24)
    H.drilled(k, solid, cut)
    k.prism(T((0, mid - 0.05, 0.62)), M.rect(0.84, 0.8 * length, 0.1), 0.1, 0.03)                    # the roof plate
    k.prism(T((0, mid - 0.25, 0.72)), M.rect(0.4, 0.4 * length, 0.06), 0.07, 0.02)
    solid, cut = M.Geo(), M.Geo()
    H.slab_box(solid, Y(y1 + 0.13), (1.02, 0.96, 0.3), 0.2, 0.04)                                      # the nose block
    cut.cylinder(Y(y1 + 0.13), 0.46, 0.6, 8)
    H.drilled(k, solid, cut)
    if cheeks:
        k.prism(side(0.65, mid, 0.02), M.rect(0.92 * length, 0.9, (0.3, 0.12, 0.12, 0.12)), 0.13, 0.035)
        k.prism(side(0.78, mid - 0.1, 0.12), M.rect(0.5 * length, 0.44, 0.07), 0.05, 0.02)
        k.prism(side(-0.65, mid, 0.0, -1), M.rect(0.8 * length, 0.8, 0.12), 0.09, 0.03)
        for s, x in ((1, 0.78), (-1, 0.74)):
            H.bolt_grid(b["machine"], side(s * x, mid, 0.02, s), 0.78 * length, 0.7, 2, 2, 0.028)
    d.box(T((0, y1 - 0.25, -0.68)), (0.6, 0.8, 0.22))                                                  # the clamp under the nose
    for s in (-1, 1):
        d.cylinder(Y(y1 + 0.1, s * 0.17, -0.7), 0.075, 0.5, 14)
        b["steel"].cylinder(Y(y1 + 0.42, s * 0.17, -0.7), 0.04, 0.3, 12)
    d.lathe(F((0, 0.62, 0), (1, 0, 0), (0, 0, 1)) @ T((0, 0, -0.74)), [(0.3, 0), (0.42, 0.03), (0.42, 1.45), (0.3, 1.48)], 28)   # the elbow's cross drum
    return H.mount(b, size, REAR, 0.3) if not scaled else b


@weapon("Ballistic", "KESTREL, WEAPON ARM", "29.webp", (722, 553, 893, 720), view=(-32, 12, 0.9),
        sweeps=[("muzzles=1", {"muzzles": 1}), ("plates=5", {"plates": 5})])
def kestrel_weapon_arm(b, size="M", muzzles=2, plates=3):
    """KESTREL, WEAPON ARM inset and the hero's right arm. A long slab forearm that is the gun: a dark box core;
    over it `plates` lapped roof plates stepping down toward the muzzle, each with a clipped front edge; a side
    plate with long slots and a stencil bar; at the nose a dark block carrying `muzzles` stacked short barrels,
    the upper square with clipped corners, the lower round; a pivot disc on the side at the elbow end."""
    H.begin(b, size)
    k, d = b["khaki"], b["gunmetal"]
    L = 3.0
    H.slab_box(d, Y(0.3 + 0.5 * L), (0.5, 0.64, L), 0.05, 0.02)
    seg = (L - 0.3) / plates
    for i in range(plates):
        y = 0.3 + seg * (i + 0.5)
        w, z = 0.62 - 0.05 * i, 0.36 - 0.035 * i
        k.prism(T((0, y, z)) @ RX(-2), [(-0.5 * w, -0.52 * seg), (0.5 * w, -0.52 * seg), (0.5 * w, 0.4 * seg), (0.3 * w, 0.52 * seg), (-0.3 * w, 0.52 * seg), (-0.5 * w, 0.4 * seg)], 0.07, 0.025)
        for s in (-1, 1):
            k.prism(side(s * 0.25, y, 0.08 - 0.02 * i, s), M.rect(0.94 * seg, 0.46 - 0.03 * i, (0.03, 0.1, 0.03, 0.03)), 0.06, 0.02)
    solid, cut = M.Geo(), M.Geo()
    solid.prism(side(0.31, 0.3 + 0.5 * L, -0.02), M.rect(0.5 * L, 0.2, 0.03), 0.03, 0.0)
    for i in range(3):
        cut.box(T((0.32, 0.3 + L * (0.33 + 0.17 * i), -0.02)), (0.2, 0.3, 0.05))
    H.drilled(d, solid, cut)
    b["accent_yellow"].box(T((0.343, 0.3 + 0.36 * L, 0.14)), (0.004, 0.3, 0.04))
    nose = 0.3 + L
    d.prism(F((0, nose - 0.1, -0.03), (0, 1, 0), (0, 0, 1)), M.rect(0.46, 0.6, 0.08), 0.32, 0.03)
    for i in range(muzzles):
        z = (0.5 * (muzzles - 1) - i) * 0.26 - 0.03
        solid, cut = M.Geo(), M.Geo()
        if i == 0:
            solid.prism(F((0, nose + 0.15, z), (0, 1, 0), (0, 0, 1)), M.rect(0.3, 0.24, 0.06), 0.42, 0.02)
            cut.box(T((0, nose + 0.5, z)), (0.16, 0.5, 0.12))
        else:
            solid.cylinder(Y(nose + 0.36, 0, z), 0.12, 0.42, 24)
            cut.cylinder(Y(nose + 0.5, 0, z), 0.075, 0.5, 20)
        H.drilled(d, solid, cut)
    d.lathe(side(0.3, 0.62, -0.02), [(0.3, 0), (0.3, 0.06), (0.22, 0.09), (0.22, 0.06), (0.1, 0.06), (0.1, 0.11), (0, 0.11)], 28)   # the pivot disc
    b["machine"].bolts(side(0.36, 0.62, -0.02), 0.26, 6, 0.02)
    return H.mount(b, size, REAR, 0.3, muzzle=Y(nose + 0.57))


@weapon("Energy", "R-3, hero view, right forearm with the integrated laser", "26.webp", (110, 220, 220, 440), view=(-40, 8, 0.9),
        sweeps=[("pods=1", {"pods": 1}), ("pods=3", {"pods": 3}), ("laser=0.72", {"laser": 0.72}), ("laser=0", {"laser": 0})])
def r3_forearm(b, size="M", pods=2, laser=0.44):
    """R-3, the hero view's right forearm (RIGHT ARM WEAPON, integrated laser). A thin forearm beam of two side
    rails and rungs; strapped along its outer side `pods` long weapon boxes on clamp bands, the first the laser
    (weapons_energy.r3_laser itself at the scale `laser`, drawn in by hardpoint.embed; 0 for a plain box and a
    stepped muzzle), the rest plain barrels of unequal length slung under it; two guard plates along the beam's top.
    The hero view draws the laser at about 0.72: as long as the forearm, its muzzle well past the wrist."""
    H.begin(b, size)
    k, d = b["khaki"], b["gunmetal"]
    L = 2.6
    for s in (-1, 1):
        d.box(T((s * 0.14, 0.3 + 0.5 * L, 0.0)), (0.05, L, 0.2))
    for i in range(6):
        d.box(T((0, 0.5 + 0.44 * i, 0.0)), (0.28, 0.07, 0.12))
    k.prism(T((0, 0.85, 0.1)), M.rect(0.4, 1.0, 0.08), 0.07, 0.025)
    k.prism(T((0, 2.0, 0.1)), M.rect(0.36, 1.1, 0.06), 0.06, 0.02)                 # and a second over the wrist end: the hero view shows no bare rungs from in front
    half = 0.28 * laser if laser else 0.12
    x0 = 0.18 + half
    for i in range(pods):
        x, z = (x0, -0.02) if i == 0 else (x0 - 0.3 * half + 0.2 * (i - 1), -(1.25 * half + 0.1) - 0.05 * i)
        if i == 0 and laser:
            import weapons_energy
            H.embed(b, weapons_energy.r3_laser, T((x, 0.82, z)), laser)
        elif i == 0:
            H.slab_box(k, Y(1.4, x, z), (0.24, 0.32, 1.9), 0.04, 0.02)
            at = Y(2.35, x, z)
            H.barrel(d, at, [(0, 0.11), (0.3, 0.11), (0.3, 0.09), (0.5, 0.09), (0.5, 0.1), (0.72, 0.1)], 0.07, depth=0.2)
            b["glass"].cylinder(at @ T((0, 0, 0.54)), 0.068, 0.02, 16)
            b["accent_yellow"].box(T((x + 0.122, 1.2, z)), (0.004, 0.16, 0.14))
        else:
            ln = 2.0 - 0.3 * i
            H.barrel(d, Y(0.9, x, z), [(0, 0.08), (0.9, 0.08), (0.9, 0.055), (ln, 0.055), (ln, 0.07), (ln + 0.12, 0.07)], 0.035, depth=0.3)
        for y in (0.8, 1.9):
            d.box(T((0.5 * (x + 0.165), y, 0.5 * z)), (x - 0.165 + 0.1, 0.1, 0.36 + abs(z)))
    return H.mount(b, size, REAR, 0.3, muzzle=Y(3.1, x0))
