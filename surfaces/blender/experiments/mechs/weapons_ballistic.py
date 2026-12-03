"""Ballistic cannons and autocannons, each built to a concept sheet's inset. Aetheria hardpoint type: Ballistic.
Every function takes a mechlib.Build and a size class (hardpoint.SIZES), draws in metres at size M with the mount
at the origin facing -y (the elbow or the cradle) and the bore along +y, and ends in hardpoint.mount."""
import math
from mathutils import Matrix, Vector
import mechlib as M
import hardpoint as H
from hardpoint import F, T, RX, RY, RZ, Y, weapon, pick

REAR = F((0, 0, 0), (0, -1, 0), (0, 0, 1))  # the mount frame of a weapon carried from behind


def side(x, y, z, s=1):
    """A frame on a side face: z outboard (s * x), y up, x along the weapon."""
    return F((x, y, z), (s, 0, 0), (0, 0, 1))


@weapon("Ballistic", "BREAKER, FOREARM CANNON (integrated ballistic weapon)", "24.webp", (515, 580, 790, 755), view=(-36, 4, 0.9),
        sweeps=[("housing=False", {"housing": False}), ("calibres=20", {"calibres": 20}), ("brake=slotted", {"brake": "slotted", "housing": False})])
def breaker_cannon(b, size="M", housing=True, calibres=14, brake="pepperpot", ports=None):
    """BREAKER, FORERAM CANNON inset and the hero's right arm. A plain turned barrel, three stepped collars at its
    root, a drum muzzle brake fatter than the barrel with one ring of large round ports and a thick bored lip; the
    root sits in a dark mantlet. With `housing`, weapons_forearm.breaker_housing stands round the breech."""
    H.begin(b, size)
    R, d = 0.2, b["gunmetal"]
    L = calibres * R
    at = Y(1.9)
    H.barrel(d, at, [(-0.5, 2.1 * R), (0.0, 2.1 * R), (0.03, 1.9 * R), (0.3, 1.9 * R), (0.33, 1.55 * R), (0.62, 1.55 * R), (0.65, 1.25 * R), (0.95, 1.25 * R), (1.0, R), (L, 0.92 * R)], 0.6 * R, depth=0.5)
    H.bands(d, at, 1.9 * R, [0.15], 0.07, 0.03)
    H.muzzle_brake(d, at @ T((0, 0, L - 0.04)), 1.36 * R, 2.5 * R, 0.6 * R, brake, ports or pick(size, 6, 8, 10), port=0.26 * R)
    H.ring(d, at @ T((0, 0, L - 0.04 + 2.5 * R)), [(0.6 * R, -0.01), (1.22 * R, -0.01), (1.22 * R, 0.05), (1.1 * R, 0.09), (0.74 * R, 0.09), (0.6 * R, 0.0)], 48)        # the lip
    d.lathe(at @ T((0, 0, L - 0.16)), [(0.9 * R, 0), (1.2 * R, 0.04), (1.2 * R, 0.14), (0.9 * R, 0.14)], 48)                                              # the brake's lock ring
    d.lathe(Y(1.3), [(0.55, 0), (0.55, 0.42), (0.5, 0.5), (0.44, 0.5), (0.44, 0.62), (0.3, 0.62)], 8)                                                     # the mantlet, eight-sided
    d.lathe(Y(0.3), [(0.4, 0), (0.4, 1.0), (0.2, 1.0)], 24)                                                                                             # the breech, inside the housing
    if housing:
        import weapons_forearm
        weapons_forearm.breaker_housing(b, size, scaled=True)
    return H.mount(b, size, REAR, 0.3, muzzle=Y(1.9 + L + 2.5 * R))


@weapon("Ballistic", "MCR-3, RIGHT ARM (AUTOCANNON)", "25.webp", (617, 607, 815, 778), view=(-38, 6, 0.9),
        sweeps=[("chute=False", {"chute": False}), ("steps=6", {"steps": 6}), ("steps=2", {"steps": 2, "chute": False})])
def mcr3_autocannon(b, size="M", steps=4, chute=True):
    """MCR-3, RIGHT ARM (AUTOCANNON) inset and the hero's right arm. A telescoped barrel: `steps` sleeves, each
    thinner and with a raised joint ring, ending in a plain thick muzzle with a countersunk bore. A boxed receiver
    of slab plates with a cap block on top; under it a toothed feed sprocket; from the receiver's back a ribbed
    feed chute arcs up and over to the shoulder (the hero view's half hoop)."""
    H.begin(b, size)
    d, k = b["gunmetal"], b["khaki"]
    R, L = 0.3, 2.3
    seg, stations = L / steps, []
    for i in range(steps):
        r = R * (1.0 - 0.42 * i / max(steps - 1, 1))
        stations += [(i * seg, r), ((i + 1) * seg - 0.03, r), ((i + 1) * seg - 0.03, r * 0.9)]
    r_end = R * 0.58
    stations = stations[:-1] + [(L, r_end * 1.12), (L + 0.34, r_end * 1.12)]
    at = Y(1.7)
    H.barrel(d, at, [(-0.4, R)] + stations, 0.62 * r_end, depth=0.7, lip=0.035)
    H.bands(d, at, R, [0.06], 0.08, 0.035)
    for i in range(1, steps):
        H.bands(d, at, R * (1.0 - 0.42 * i / max(steps - 1, 1)), [i * seg + 0.05], 0.06, 0.022)
    H.slab_box(k, Y(1.0), (0.96, 0.9, 1.4), 0.14, 0.03)                                         # the receiver
    k.prism(T((0, 1.05, 0.45)), M.rect(0.56, 1.0, 0.08), 0.22, 0.04)                             # its cap block
    k.prism(T((0, 1.35, 0.67)), M.rect(0.3, 0.34, 0.05), 0.1, 0.02)
    for s in (-1, 1):
        H.slab_box(k, Y(1.05, s * 0.62, 0.06), (0.36, 0.62, 1.1 if s > 0 else 0.8), 0.08, 0.03)      # a block each side, the outboard one longer
        H.bolt_grid(b["machine"], side(s * 0.8, 1.05, 0.06, s), 0.7, 0.4, 2, 2, 0.024)
    d.lathe(Y(1.66), [(0.56, 0), (0.56, 0.05), (0.4, 0.1), (0.3, 0.1)], 8)                         # the front trunnion plate
    sprocket = F((0.1, 1.2, -0.6), (1, 0, 0), (0, 0, 1))
    d.cylinder(sprocket, 0.44, 0.6, 28)
    H.rails(d, sprocket @ T((0, 0, -0.3)), 0.44, 0.0, 0.6, 16, 0.08, 0.07)
    d.cylinder(sprocket, 0.12, 0.62, 12)
    if chute:
        pts = [Vector((0.3, 0.75, 0.3)), Vector((0.3, 0.45, 0.36))] + H.arc_points((0.3, 0.3, 1.3), 0.95, -100, -265, 12)
        H.feed_chute(b, pts, 0.34, 0.16, 0.13, teeth=False)
        k.prism(T((0.3, 0.72, 0.36)), M.rect(0.44, 0.4, 0.06), 0.12, 0.03)
    return H.mount(b, size, REAR, 0.3, muzzle=Y(1.7 + L + 0.34))


@weapon("Ballistic", "SERAPH, RIGHT FOREARM BALLISTIC CANNON", "30.webp", (703, 620, 857, 790), view=(-22, 2, 0.9),
        sweeps=[("vambrace=False", {"vambrace": False}), ("rails=10", {"rails": 10, "vambrace": False})])
def seraph_cannon(b, size="M", vambrace=True, rails=6):
    """SERAPH, RIGHT FOREARM BALLISTIC CANNON inset. One turned barrel: a jacket with raised bands and `rails`
    straight rails, a collar, a necked sleeve with four lugs, a flared muzzle shroud with a stepped mouth and an
    inner liner; over the breech the vambrace's two plates and a clamp. (seraph_parts.cannon with a size class.)"""
    H.begin(b, size)
    R, L, d = 0.32, 3.4, b["gunmetal"]
    at = Y(0.3)
    d.lathe(at, [(0.9 * R, 0), (0.9 * R, 0.05 * L), (R, 0.06 * L), (R, 0.5 * L), (1.12 * R, 0.51 * L), (1.12 * R, 0.56 * L), (0.95 * R, 0.575 * L), (0.95 * R, 0.77 * L), (1.1 * R, 0.79 * L),
                 (1.18 * R, 0.83 * L), (1.18 * R, 0.965 * L), (1.1 * R, L), (0.8 * R, L), (0.8 * R, 0.975 * L), (0.66 * R, 0.975 * L), (0.66 * R, 0.93 * L), (0.52 * R, 0.93 * L), (0.52 * R, 0.4 * L), (0, 0.4 * L)], 48)
    H.bands(d, at, R, [0.16 * L, 0.3 * L, 0.44 * L], 0.02 * L, 0.03 * R)
    H.bands(d, at, 0.95 * R, [0.66 * L], 0.02 * L, 0.035 * R)
    H.bands(d, at, 1.18 * R, [0.88 * L], 0.02 * L, 0.04 * R)
    H.rails(d, at, R, 0.11 * L, 0.47 * L, rails, 0.09, 0.035, 30)
    H.rails(d, at, 0.95 * R, 0.665 * L, 0.735 * L, 4, 0.14, 0.07, 45)
    H.rails(d, at, 1.18 * R, 0.875 * L, 0.925 * L, pick(size, 6, 8, 10), 0.1, 0.03)
    if vambrace:
        k = b["khaki"]
        k.hull([(0.52, -0.2, 0.36), (0.46, 1.0, 0.46), (0.3, -0.2, 0.72), (0.26, 0.9, 0.76), (0.58, -0.2, -0.1), (0.52, 0.85, -0.02)], mirror=True)
        k.hull([(0.32, 0.8, 0.52), (0.28, 1.3, 0.46), (0.18, 0.8, 0.7), (0.16, 1.25, 0.6), (0.36, 0.9, 0.3), (0.32, 1.3, 0.34)], mirror=True)
        d.box(T((0, 1.3, 0.44)), (0.3, 0.06, 0.14))
        d.box(T((0, 1.1, 0.3)), (0.3, 0.4, 0.14))
    return H.mount(b, size, REAR, 0.3, muzzle=Y(0.3 + L))


@weapon("Ballistic", "SPECTRE, LEFT ARM WEAPON (130 mm electromagnetic gun)", "31.webp", (213, 722, 408, 925), view=(-30, 8, 0.9),
        sweeps=[("sight=False", {"sight": False}), ("facets=6", {"facets": 6}), ("barrel=3.0 (hero view)", {"barrel": 3.0})])
def spectre_em_gun(b, size="M", facets=8, sight=True, barrel=1.3):
    """SPECTRE, LEFT ARM WEAPON inset and the hero's far arm. A long shroud of `facets` flat armour faces (a
    brokkr_kitbash.shell sleeve, its columns creased, panel lines cut across it), stepping down through a faceted
    collar to a dark recoil sleeve of three rings; from it a smooth barrel ending in a long plain muzzle sleeve
    with a deep bore. On the collar's upper corner a sight box: a square face with a ringed lens and a lamp."""
    H.begin(b, size)
    d, R = b["gunmetal"], 0.17

    def ring(y, rx, rz):
        return [[rx * math.cos(a) * (1.0 if abs(math.cos(a)) > 0.5 else 0.96), y, rz * math.sin(a)] for a in (math.radians(360 * (j + 0.5) / facets) for j in range(facets))]

    name = b.name + ".shroud"
    sheet = {"closed": True, "rings": [ring(0.25, 0.52, 0.52), ring(0.8, 0.6, 0.6), ring(2.0, 0.6, 0.6), ring(2.3, 0.52, 0.52)],
             "creases": [{"column": j, "from": 0, "to": 3, "weight": 1.0} for j in range(facets)] + [{"ring": 1, "from": 0, "to": facets, "weight": 0.7}, {"ring": 2, "from": 0, "to": facets, "weight": 0.7}]}
    M.shell_action(name, sheet, b, "khaki", thickness=0.05, levels=2, bevel=0.008)
    M.cuts_action(name, [{"name": f"{name}.line{i}", "part": "slab", "params": "gap=0.022; length=1.6; depth=0.02", "origin": [0, y, 3], "direction": [0, 0, -1], "up": [1, 0, 0]} for i, y in enumerate((0.9, 1.5))]
                  + [{"name": f"{name}.side{i}", "part": "box", "params": "width=0.5; height=0.14; depth=0.02", "origin": [3 * s, 1.3, 0.0], "direction": [-s, 0, 0], "up": [0, 0, 1]} for i, s in enumerate((-1, 1))])
    d.lathe(Y(0.3), [(0.5, 0), (0.5, 1.9), (0.3, 1.9)], facets)                                                         # the liner the plates stand on
    b["khaki"].lathe(Y(2.3) @ RZ(180 / facets), [(0.4, 0), (0.4, 0.3), (0.36, 0.34), (0.2, 0.34)], facets)                # the collar
    b["khaki"].lathe(Y(2.3) @ RZ(180 / facets), [(0.46, -0.02), (0.46, 0.08), (0.4, 0.1)], facets)
    at = Y(2.64)
    H.barrel(d, at, [(0, 0.3), (0.1, 0.3), (0.1, 0.25), (0.2, 0.25), (0.2, 0.3), (0.3, 0.3), (0.3, 0.25), (0.4, 0.25), (0.4, 1.3 * R), (0.55, 1.3 * R), (0.58, R), (barrel, R)], 0.6 * R, depth=0.4)
    sleeve = at @ T((0, 0, barrel - 0.02))
    H.barrel(d, sleeve, [(0, R), (0.03, 1.45 * R), (0.75, 1.45 * R), (0.8, 1.36 * R)], 0.92 * R, depth=0.5)
    H.bands(d, sleeve, 1.45 * R, [0.14], 0.05, 0.012)
    if sight:
        box = T((0.3, 2.55, 0.34))
        d.prism(box @ F((0, -0.3, 0), (0, 1, 0), (0, 0, 1)), M.rect(0.38, 0.36, 0.06), 0.6, 0.03)
        H.lens(b, box @ Y(0.3, -0.03, 0.02), 0.1, steps=2, depth=0.05)
        b["lamp"].cylinder(box @ Y(0.305, 0.13, -0.12), 0.026, 0.02, 10)
        b["khaki"].prism(box @ T((0, 0.0, 0.18)), M.rect(0.4, 0.5, 0.05), 0.04, 0.012)
    return H.mount(b, size, REAR, 0.3, muzzle=sleeve @ T((0, 0, 0.8)))


@weapon("Ballistic", "SPECTRE, hero view, right arm gun", "31.webp", (440, 200, 660, 370), view=(-32, 6, 0.9),
        sweeps=[("flutes=18", {"flutes": 18}), ("sight=False", {"sight": False})])
def spectre_drum_gun(b, size="M", flutes=10, sight=True):
    """SPECTRE, the hero view's near arm (no inset). A short heavy gun: a slab housing clipped along its top
    edges; out of it a dark drum of `flutes` raised staves between two ring pairs (the recoil drum); a short fat
    muzzle with a heavy lip ring and a wide bore. A sight box with a lamp on the housing's shoulder."""
    H.begin(b, size)
    d, k = b["gunmetal"], b["khaki"]
    H.slab_box(k, Y(1.1), (1.0, 0.9, 1.6), (0.08, 0.08, 0.26, 0.26), 0.03)
    k.prism(T((0, 1.1, 0.45)), M.rect(0.56, 1.3, 0.1), 0.09, 0.03)
    for s in (-1, 1):
        k.prism(side(s * 0.5, 1.1, -0.05, s), M.rect(1.3, 0.5, 0.1), 0.06, 0.02)
    at = Y(1.9)
    H.barrel(d, at, [(-0.2, 0.36), (0.0, 0.36), (0.0, 0.33), (0.9, 0.33), (0.9, 0.38), (1.0, 0.38), (1.0, 0.3), (1.22, 0.3), (1.22, 0.4), (1.4, 0.4), (1.45, 0.36)], 0.25, depth=0.9, lip=0.04)
    H.bands(d, at, 0.33, [0.06, 0.16, 0.74, 0.84], 0.06, 0.035)
    H.rails(d, at, 0.33, 0.2, 0.7, flutes, 0.09, 0.04)
    if sight:
        box = T((-0.36, 1.7, 0.42))
        k.prism(box @ F((0, -0.3, 0), (0, 1, 0), (0, 0, 1)), M.rect(0.3, 0.26, 0.05), 0.62, 0.03)
        b["lamp"].cylinder(box @ Y(0.325), 0.04, 0.02, 12)
        d.lathe(box @ Y(0.3), [(0.07, 0), (0.07, 0.035), (0.045, 0.035)], 16)
    return H.mount(b, size, REAR, 0.3, muzzle=at @ T((0, 0, 1.45)))


@weapon("Ballistic", "Walker (sheet 23), arm guns", "23.webp", (430, 360, 660, 530), view=(-38, 8, 0.9),
        sweeps=[("slots=5", {"slots": 5}), ("magazine=False", {"magazine": False}), ("shroud=3.2", {"shroud": 3.2})])
def walker_autocannon(b, size="M", slots=3, magazine=True, shroud=2.0):
    """The walker of sheet 23, both arm guns. A slab-sided gun: a receiver of bolted plates with a raised cover; a
    long rectangular barrel shroud with long cooling slots through its sides and a notched rail along the top; a box
    muzzle brake wider than the shroud, its corners clipped, `slots` upright vents through each side, a rectangular
    mouth. Under the receiver a magazine box."""
    H.begin(b, size)
    d, k = b["gunmetal"], b["khaki"]
    H.slab_box(k, Y(1.0), (0.62, 0.8, 1.4), 0.08, 0.03)
    k.prism(T((0, 1.0, 0.4)), M.rect(0.44, 1.1, 0.06), 0.08, 0.025)
    for s in (-1, 1):
        k.prism(side(s * 0.31, 1.0, 0.05, s), M.rect(1.0, 0.44, 0.06), 0.05, 0.015)
        H.bolt_grid(b["machine"], side(s * 0.36, 1.0, 0.05, s), 0.86, 0.32, 3, 2, 0.02)
    solid, cut = M.Geo(), M.Geo()
    H.slab_box(solid, Y(1.7 + 0.5 * shroud), (0.36, 0.5, shroud), 0.06, 0.0)
    n = max(2, int(shroud / 0.5))
    for i in range(n):
        cut.box(T((0, 1.7 + shroud * (i + 0.5) / n, 0.02)), (0.6, 0.6 * shroud / n, 0.12))
    cut.cylinder(Y(1.7 + 0.5 * shroud + 0.2), 0.11, shroud, 20)
    H.drilled(d, solid, cut)
    d.box(T((0, 1.7 + 0.5 * shroud, 0.28)), (0.14, shroud * 0.96, 0.07))                          # the rail
    for i in range(int(shroud / 0.22)):
        d.box(T((0, 1.76 + 0.22 * i, 0.33)), (0.18, 0.1, 0.04))
    d.box(T((0, 1.7 + 0.5 * shroud, -0.29)), (0.2, shroud * 0.8, 0.1))
    H.muzzle_brake(d, Y(1.7 + shroud - 0.02), 0.3, 0.72, 0.12, "box", slots)
    if magazine:
        d.prism(F((0, 1.15, -0.4), (0, 0, -1), (0, 1, 0)), M.rect(0.4, 0.7, 0.05), 0.5, 0.04)
        k.prism(F((0, 1.15, -0.5), (0, 0, -1), (0, 1, 0)), M.rect(0.46, 0.5, 0.05), 0.2, 0.03)
    return H.mount(b, size, REAR, 0.3, muzzle=Y(1.7 + shroud + 0.7))


@weapon("Ballistic", "CHIMERA, hero view, left forearm autocannon", "28.webp", (600, 280, 760, 480), view=(-30, 4, 0.9),
        sweeps=[("barrels=1", {"barrels": 1}), ("barrels=3", {"barrels": 3})])
def chimera_autocannon(b, size="M", barrels=2):
    """CHIMERA, the hero view's left forearm (SECONDARY: heavy manipulator with autocannon; no inset). `barrels`
    thin barrels side by side under the forearm's plate: each a stepped jacket with a brass band and a ported
    sleeve, a thin tube, a short muzzle cap; a shared receiver block; over them the forearm's slab cover with a
    clipped nose."""
    H.begin(b, size)
    d, k, R = b["gunmetal"], b["khaki"], 0.085
    d.box(T((0, 0.75, 0)), (0.3 + 0.26 * barrels, 0.9, 0.4))
    for i in range(barrels):
        x = (i - 0.5 * (barrels - 1)) * 0.26
        at = Y(1.2, x)
        H.barrel(d, at, [(0, 1.5 * R), (0.5, 1.5 * R), (0.5, 1.25 * R), (0.95, 1.25 * R), (0.95, R), (1.9, R), (1.9, 1.3 * R), (2.1, 1.3 * R)], 0.6 * R, depth=0.4)
        H.muzzle_brake(d, at @ T((0, 0, 0.52)), 1.34 * R, 0.4, R, "pepperpot", 6, 2, port=0.03)
        H.bands(b["brass"], at, 1.5 * R, [0.42], 0.06, 0.012)
        H.bands(d, at, R, [1.3], 0.05, 0.02)
    k.hull([(0.2 + 0.13 * barrels, 0.3, 0.24), (0.2 + 0.13 * barrels, 1.5, 0.24), (0.1 + 0.13 * barrels, 1.95, 0.3), (0.12 + 0.13 * barrels, 0.3, 0.5), (0.1 + 0.13 * barrels, 1.5, 0.46), (0.06 + 0.13 * barrels, 1.9, 0.4)], mirror=True)
    for s in (-1, 1):
        k.prism(side(s * (0.16 + 0.13 * barrels), 0.9, 0.0, s), M.rect(0.9, 0.36, 0.06), 0.05, 0.015)
    return H.mount(b, size, REAR, 0.3, muzzle=Y(3.3))


@weapon("Ballistic", "CHIMERA, RIGHT WEAPON ASSEMBLY (120 mm integrated cannon, sheet 34)", "34.webp", (183, 630, 362, 808), view=(-60, 6, 0.9),
        sweeps=[("hood=False", {"hood": False}), ("reach=8.0", {"reach": 8.0})])
def chimera_cannon_120(b, size="L", reach=10.8, breech=2.7, hood=True, inboard=-1.15):
    """CHIMERA sheet 34, RIGHT WEAPON ASSEMBLY inset, the right side view and the hero view. The whole right arm as
    ONE rigid assembly on a trunnion: there is no elbow and no wrist in it, and it ends in no socket plug. Drawn in
    true metres at size L (the sheet's 12.8 m figure) with the origin on the trunnion's axis (x) at the bore's line,
    the bore along +y 0.1 m under the axis; `reach` is pivot to muzzle, `breech` pivot back to the breech's end,
    `inboard` the x the trunnion's drum runs in to (the shoulder's pin face). A dark receiver the length of the
    housing; slab plates lapped along its outer side, top and underside; a heavier breech block; the armoured hood
    over the pivot (the front view's shoulder block); a cradle sleeve with two recuperators; a thick jacket in banded
    lengths; the tube; a ported brake. b.frames carries "pivot" (z along the axis) and "muzzle"."""
    k0 = H.SIZES[size]["k"] / H.SIZES["L"]["k"]
    b.to_host = (Matrix.Identity(4) if b.to_host is None else Matrix(b.to_host)) @ Matrix.Scale(k0, 4)
    d, k, m = b["gunmetal"], b["khaki"], b["machine"]
    z = -0.1
    hl = 3.6                                                    # the receiver's front, before the pivot
    # the trunnion: a drum through the receiver, a bolted cap outboard
    d.cylinder(F((0.5 * (inboard + 1.0), 0, 0), (1, 0, 0)), 0.72, 1.0 - inboard, 36)
    d.lathe(F((0.98, 0, 0), (1, 0, 0)), [(0, 0), (0.86, 0), (0.86, 0.1), (0.7, 0.16), (0.7, 0.24), (0.36, 0.3), (0, 0.3)], 36)
    m.bolts(F((1.08, 0, 0), (1, 0, 0)), 0.78, 14, 0.04)
    # the receiver
    d.prism(F((0, -breech + 0.2, z), (0, 1, 0), (0, 0, 1)), M.rect(1.5, 1.5, 0.18), breech + hl - 0.2, 0.06)
    k.prism(F((0, -breech, z + 0.05), (0, 1, 0), (0, 0, 1)), M.rect(1.95, 1.9, 0.28), 1.5, 0.08)                         # the breech block
    d.prism(F((0, -breech - 0.22, z + 0.05), (0, 1, 0), (0, 0, 1)), M.rect(1.3, 1.2, 0.2), 0.3, 0.05)
    for j, (y0, ln, w, proud) in enumerate(((-1.0, 1.9, 1.5, 0.2), (1.05, 1.5, 1.3, 0.12), (2.6, 0.95, 1.1, 0.07))):     # outer side: three slabs stepping down toward the muzzle
        k.prism(side(0.74, y0 + ln / 2, z, 1), M.rect(ln - 0.08, w, 0.14), proud, 0.06)
        k.prism(side(-0.74, y0 + ln / 2, z, -1), M.rect(ln - 0.08, 0.8 * w, 0.12), 0.6 * proud, 0.04)
    for y0, ln, w in ((-1.05, 1.4, 1.3), (0.9, 1.3, 1.1), (2.3, 1.2, 0.9)):                                              # top
        k.prism(F((0, y0 + ln / 2, z + 0.74), (0, 0, 1), (0, 1, 0)), M.rect(w, ln - 0.08, 0.12), 0.14, 0.05)
    for y0, ln in ((-0.6, 1.6), (1.4, 1.8)):                                                                             # underside: a rail and its blocks
        d.box(T((0, y0 + ln / 2, z - 0.85)), (0.7, ln, 0.22))
        k.prism(F((0, y0 + ln / 2, z - 0.74), (0, 0, -1), (0, 1, 0)), M.rect(1.1, ln - 0.3, 0.1), 0.12, 0.04)
    for j in range(5):                                                                                                    # cooling ribs between the side slabs
        m.box(T((0, 0.97, z + 0.3 - 0.15 * j)), (1.56, 0.1, 0.05))
    if hood:        # the armoured hood over the pivot: the front view's block on the right shoulder
        k.hull([(0.9, -1.5, 0.75), (0.9, 0.9, 0.75), (0.7, 1.5, 0.95), (0.6, -1.6, 1.55), (0.6, 0.6, 1.7), (0.45, 1.3, 1.3), (1.05, -0.4, 1.05)], mirror=True)
        k.prism(F((0, -0.3, 1.66), (0, 0.06, 1), (0, 1, 0)), M.rect(0.8, 1.2, 0.1), 0.1, 0.04)
        for s in (-1, 1):
            d.box(T((s * 0.5, 1.2, 0.72)), (0.24, 0.5, 0.3))
    # the cradle, the jacket, the tube, the brake
    at = Y(hl - 0.15, 0, z)
    H.recoil_sleeve(b, at, 0.5, 1.5, 2)
    jl = 0.42 * (reach - hl)
    d.lathe(at @ T((0, 0, 1.4)), [(0.3, 0), (0.48, 0.04), (0.48, 0.5 * jl), (0.52, 0.52 * jl), (0.52, 0.6 * jl), (0.44, 0.63 * jl), (0.44, jl - 0.1), (0.36, jl), (0.2, jl)], 48)
    H.bands(d, at @ T((0, 0, 1.4)), 0.48, [0.2 * jl, 0.38 * jl], 0.12, 0.035)
    H.rails(d, at @ T((0, 0, 1.4)), 0.44, 0.66 * jl, 0.95 * jl, 6, 0.1, 0.05, 30)
    tube = hl + 1.2 + jl
    R = 0.3
    H.barrel(d, Y(tube, 0, z), [(0, R), (reach - tube - 1.25, R), (reach - tube - 1.2, 0.34), (reach - tube - 1.05, 0.34), (reach - tube - 1.0, R)], 0.19, depth=1.5)
    H.bands(d, Y(tube, 0, z), R, [0.35 * (reach - tube)], 0.14, 0.03)
    H.muzzle_brake(d, Y(reach - 1.0, 0, z), 0.4, 1.0, 0.2, "pepperpot", H.pick(size, 6, 8, 8), 2, port=0.07)
    to_host = Matrix(b.to_host)
    b.frames = {"pivot": to_host @ F((0, 0, 0), (1, 0, 0)), "muzzle": to_host @ Y(reach, 0, z)}
    b.size = size
    return b
