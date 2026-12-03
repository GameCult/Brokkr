"""Missile racks and battery boxes, each built to a concept sheet's inset. Aetheria hardpoint type: Launcher.
One grid function (hardpoint.tube_grid) fills every housing: each rack takes `cols` and `rows`, and its housing is
sized from the grid. Tubes fire along +y; the mount is named in each docstring. Metres at size M."""
import math
from mathutils import Matrix, Vector
import mechlib as M
import hardpoint as H
from hardpoint import F, T, RX, RY, RZ, Y, weapon, pick

GRIDS = [("2x2", {"cols": 2, "rows": 2}), ("2x3", {"cols": 2, "rows": 3}), ("3x4", {"cols": 3, "rows": 4})]
BELOW = lambda y, z: F((0, y, z), (0, 0, -1), (0, 1, 0))  # noqa: E731  a mount under the rack
HINGE = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))  # a hinge along x over a mouth that faces +y: x along it, y down the shut plate, z out


def side(x, y, z, s=1):
    return F((x, y, z), (s, 0, 0), (0, 0, 1))


@weapon("Launcher", "MCR-3, RIGHT SHOULDER (MISSILE LAUNCHER)", "25.webp", (208, 607, 408, 778), view=(-28, 4, 0.82), sweeps=GRIDS + [("cover=75", {"cover": 75})])
def mcr3_launcher(b, size="M", cols=None, rows=None, cover=None):
    """MCR-3, RIGHT SHOULDER (MISSILE LAUNCHER) inset; the MODULAR EQUIPMENT inset shows it off the mech. A box
    with clipped corners and a deep front rim; in the rim a dark face of `cols` x `rows` wide tubes, each with a
    bright raised lip, the missiles far down them. Seam plates on the top and sides, a block at the back. `cover`
    (degrees) adds a lid hinged along the rim's top edge, swung that far open; the sheet draws none. Mount: below."""
    H.begin(b, size)
    cols, rows = cols or pick(size, 2, 3, 4), rows or pick(size, 2, 2, 3)
    k, d = b["khaki"], b["gunmetal"]
    p, r, depth = 0.46, 0.17, 1.5
    w, h = cols * p + 0.34, rows * p + 0.34
    solid, cut = M.Geo(), M.Geo()
    solid.prism(Y(-0.5 * depth), M.rect(w, h, 0.13), depth, 0.03)
    cut.prism(Y(-0.5 * depth + 0.12), M.rect(w - 0.2, h - 0.2, 0.08), depth, 0.0)
    H.drilled(k, solid, cut)
    H.tube_grid(b, Y(0.5 * depth - 0.19), cols, rows, p, r, 1.1, block=(w - 0.18, h - 0.18), lip=0.16, nose="warhead_grey", recess=0.55)
    k.prism(T((0, -0.1, 0.5 * h)), M.rect(0.7 * w, 0.7 * depth, 0.06), 0.045, 0.02)
    for s in (-1, 1):
        k.prism(side(s * 0.5 * w, -0.1, 0, s), M.rect(0.7 * depth, 0.66 * h, 0.06), 0.045, 0.02)
        H.bolt_grid(b["machine"], side(s * (0.5 * w + 0.045), -0.1, 0, s), 0.6 * depth, 0.54 * h, 2, 2, 0.022)
    k.prism(Y(-0.5 * depth - 0.16), M.rect(0.8 * w, 0.8 * h, 0.1), 0.18, 0.03)
    d.box(T((0, -0.1, -0.5 * h - 0.08)), (0.6 * w, 0.7, 0.16))                                          # the saddle
    if cover is not None:
        H.hinged_cover(b, T((0, 0.5 * depth + 0.02, 0.5 * h - 0.02)) @ HINGE, w - 0.04, h - 0.04, 0.05, cover)
    return H.mount(b, size, BELOW(-0.1, -0.5 * h - 0.46), 0.32, muzzle=Y(0.5 * depth))


@weapon("Launcher", "PALADIN, RIGHT SHOULDER - MISSILE BATTERY", "27.webp", (262, 513, 512, 712), view=(-30, -4, 0.82), sweeps=GRIDS + [("cover=100", {"cover": 100}), ("elevation=0", {"elevation": 0})])
def paladin_battery(b, size="M", cols=None, rows=None, cover=None, elevation=12.0):
    """PALADIN, RIGHT SHOULDER - MISSILE BATTERY inset. A broad battery box raised `elevation` degrees: a heavy
    front frame with rounded corners round a close-packed face of `cols` x `rows` tubes, a copper-nosed missile at
    each mouth; behind the frame a narrower body of bolted armour slabs in two steps, and a rear block. `cover`
    (degrees) adds the launch cover hinged along the frame's top, swung that far up; the sheet draws the battery
    open, without one. Mount: below, upright."""
    H.begin(b, size)
    cols, rows = cols or pick(size, 3, 5, 6), rows or pick(size, 3, 4, 5)
    k, d = b["khaki"], b["gunmetal"]
    p, r = 0.27, 0.105
    w, h = cols * p + 0.3, rows * p + 0.3
    P = RX(elevation)
    solid, cut = M.Geo(), M.Geo()
    solid.prism(P @ Y(0.45), M.rect(w, h, 0.14), 0.4, 0.04)
    cut.prism(P @ Y(0.5), M.rect(w - 0.24, h - 0.24, 0.07), 0.6, 0.0)
    H.drilled(k, solid, cut)
    H.tube_grid(b, P @ Y(0.72), cols, rows, p, r, 1.0, block=(w - 0.22, h - 0.22), lip=0.0, nose="warhead", recess=0.03)
    k.prism(P @ Y(-0.5), M.rect(w - 0.12, h - 0.1, 0.1), 0.96, 0.03)
    k.prism(P @ Y(-1.0), M.rect(w - 0.3, h - 0.26, 0.1), 0.52, 0.03)
    for s in (-1, 1):
        for i, (y, ln) in enumerate(((0.0, 0.8), (-0.76, 0.4))):
            k.prism(P @ side(s * (0.5 * w - 0.06 - 0.09 * i), y, 0, s), M.rect(ln, 0.74 * h, 0.05), 0.05, 0.02)
            H.bolt_grid(b["machine"], P @ side(s * (0.5 * w - 0.01 - 0.09 * i), y, 0, s), ln - 0.12, 0.62 * h, 2, 3, 0.018)
    k.prism(P @ T((0, -0.1, 0.5 * h - 0.05)), M.rect(0.6 * w, 0.8, 0.06), 0.05, 0.02)
    if cover is not None:
        H.hinged_cover(b, P @ T((0, 0.86, 0.5 * h - 0.03)) @ HINGE, w - 0.06, h - 0.06, 0.05, cover)
    d.hull([(0.3 * w, -0.5, -0.5 * h + 0.1), (0.3 * w, 0.3, -0.5 * h + 0.25), (0.24 * w, -0.4, -0.5 * h - 0.4), (0.24 * w, 0.1, -0.5 * h - 0.4)], mirror=True)   # the cradle
    return H.mount(b, size, BELOW(-0.15, -0.5 * h - 0.72), 0.32, muzzle=P @ Y(0.85))


@weapon("Launcher", "SPECTRE, RIGHT SHOULDER (recessed missile installation, 12 x multi-role missiles)", "31.webp", (415, 722, 610, 925), view=(-24, 2, 0.84), sweeps=GRIDS)
def spectre_recessed_rack(b, size="M", cols=None, rows=None):
    """SPECTRE, RIGHT SHOULDER inset. A faceted shoulder housing, one brokkr_kitbash.shell sleeve lofted round the
    front: its flat six-sided face turns in at the mouth and runs back down a deep recess, so the wall, the lip
    and the recess are one plate. The mouth is a rectangle with one lower corner clipped; deep in it `cols` x
    `rows` red-nosed missiles packed close. A lapped plate on the outboard face. Mount: inboard (-x)."""
    H.begin(b, size)
    cols, rows = cols or pick(size, 2, 3, 4), rows or pick(size, 2, 4, 5)
    p, r = 0.3, 0.125
    w, h = cols * p + 0.06, rows * p + 0.06
    ow, oh = w + 0.8, h + 0.7   # every margin between the face's outline and the mouth is a length, not a share: a share made a sliver facet on the 4 x 5 grid, which folds at any wall
    mouth = [(-0.5 * w, -0.5 * h + 0.25 * w), (-0.5 * w, 0.5 * h), (0.5 * w, 0.5 * h), (0.5 * w, -0.5 * h + 0.0), (0.5 * w, -0.5 * h), (-0.5 * w + 0.25 * w, -0.5 * h)]
    face = [(-0.5 * w - 0.42, -0.15 * h), (-0.5 * w - 0.16, 0.5 * h + 0.35), (0.5 * w + 0.25, 0.5 * h + 0.35), (0.5 * w + 0.4, 0.1 * h), (0.5 * w + 0.3, -0.5 * h - 0.35), (-0.5 * w - 0.14, -0.5 * h - 0.35)]
    mouth[3] = (0.5 * w, 0.0)

    def ring(points, y, grow=1.0):
        return [[x * grow, y, z * grow] for x, z in points]

    name = b.name + ".housing"
    sheet = {"closed": True, "rings": [ring(face, -1.5, 0.86), ring(face, -0.9, 1.04), ring(face, 0.0), ring(mouth, 0.0), ring(mouth, -0.42)],
             "creases": [{"ring": i, "from": 0, "to": 6, "weight": 1.0} for i in (1, 2, 3)] + [{"column": j, "from": 0, "to": 4, "weight": 1.0} for j in range(6)]
                        + [{"point": [i, j], "weight": 1.0} for i in (1, 2, 3) for j in range(6)]}
    M.shell_action(name, sheet, b, "khaki", thickness=0.03, levels=1, bevel=0.008)
    M.cuts_action(name, [{"name": name + ".seam", "part": "slab", "params": "gap=0.022; length=1.2; depth=0.018", "origin": [0.2 * ow, 3, 0.1 * oh + 0.4 * oh], "direction": [0, -1, 0], "up": [1, 0.35, 0]}])
    H.tube_grid(b, Y(-0.3), cols, rows, p, r, 0.9, block=(w + 0.3, h + 0.3), lip=0.0, nose="warhead", recess=0.03)
    b["gunmetal"].prism(Y(-1.45), M.rect(0.8 * ow, 0.8 * oh, 0.2), 0.3, 0.0)                               # the liner
    b["khaki"].prism(side(0.51 * ow, -0.75, -0.05 * oh), M.rect(0.9, 0.6 * oh, 0.12), 0.05, 0.02)
    return H.mount(b, size, F((-0.5 * ow - 0.28, -0.8, 0), (-1, 0, 0), (0, 0, 1)), 0.3, muzzle=Y(0.0))


@weapon("Launcher", "SERAPH, RIGHT SHOULDER MISSILE BATTERY", "30.webp", (863, 452, 1017, 598), view=(-24, 2, 0.84),
        sweeps=GRIDS + [("door=80", {"door": 80}), ("door=0", {"door": 0})])
def seraph_battery(b, size="M", cols=None, rows=None, door=24.0, cowl=True, depth=1.4):
    """SERAPH, RIGHT SHOULDER MISSILE BATTERY inset. A thick-walled cowl, an arch of five slabs from the upper
    left over the top and down the right, a floor slab, a cap slab lapped over the top; in its dark mouth `cols`
    columns of `rows` launch pipes, each column a little lower than the one before, each a pipe with a bright lip
    and a missile nose; on the left a flat door plate hinged on its outer edge, swung `door` degrees open.
    (seraph_parts.battery with a grid and a size class.) Mount: behind. `cowl=False` leaves out the cowl's slabs for
    a battery that stands in a mouth of the mech's own (SERAPH's right pauldron is its hood): the pipes, their dark
    block and the door alone, so the pipes fill the mouth at the class's size. `depth` is the body's, mouth to mount neck (1.0 at least: a shallow
    hood)."""
    depth = max(depth, 1.0)
    H.begin(b, size)
    cols, rows = cols or pick(size, 2, 2, 3), rows or pick(size, 2, 3, 3)
    k, d = b["khaki"], b["gunmetal"]
    p = 0.44
    Rx, Rz, t = 0.5 * cols * p + 0.48, 0.5 * rows * p + 0.28, 0.2
    if cowl:
        angles = [150, 110, 70, 30, -10, -50]
        for a0, a1 in zip(angles, angles[1:]):
            p0, p1 = (Vector((math.cos(math.radians(a)) * Rx * 1.05, 0, math.sin(math.radians(a)) * Rz)) for a in (a0, a1))
            mid, chord = (p0 + p1) / 2, (p1 - p0)
            k.prism(T(mid + Vector((0, -depth, 0))) @ RY(-math.degrees(math.atan2(chord.z, chord.x))) @ RX(-90), M.rect(chord.length + 0.1, t, 0.03), depth, 0.03)
        k.prism(T((0.0, -depth, -Rz + 0.1)) @ RX(-90), M.rect(2 * Rx - 0.2, t, 0.03), depth, 0.03)
        k.prism(T((-0.2, -depth - 0.1, Rz + 0.08)) @ RY(5) @ RX(-90), M.rect(2 * Rx + 0.2, 0.14, 0.03), depth * 0.86, 0.03)
    d.box(T((0.05, -0.95, 0.0)), (2 * Rx - 0.3, 0.8, 2 * Rz - 0.3))
    for col in range(cols):
        x = (col - 0.5 * (cols - 1)) * p + 0.07
        for row in range(rows):
            z = (0.5 * (rows - 1) - row) * 0.43 - 0.1 * col + 0.05 * (cols - 1) - 0.02
            at = Y(-0.95, x, z)
            d.tube(at, 0.185, 0.155, 0.85)
            H.ring(b["machine"], at @ T((0, 0, 0.84)), [(0.158, 0), (0.158, 0.025), (0.192, 0.025), (0.192, 0)], 32)
            b["rubber"].lathe(at @ T((0, 0, 0.05)), [(0.14, 0), (0.14, 0.2), (0.06, 0.36), (0, 0.38)], 20)
    hinge = T((-Rx - 0.1, -0.1, -0.02)) @ RZ(-door)
    k.prism(hinge @ T((0.36, 0, 0)) @ RX(-90), M.rect(0.72, 2 * Rz - 0.6, 0.06), 0.1, 0.03)
    d.rod(hinge @ Vector((0, 0.02, -Rz + 0.4)), hinge @ Vector((0, 0.02, Rz - 0.4)), 0.04, 10)
    if cowl:
        k.box(T((-Rx + 0.02, -0.5 * depth - 0.15, -0.1)), (0.15, depth - 0.3, 2 * Rz - 0.5))
    return H.mount(b, size, F((0, -depth - 0.3, 0), (0, -1, 0), (0, 0, 1)), 0.3, muzzle=Y(0.0))


@weapon("Launcher", "MCR-3, LEFT SHOULDER (ARMOR / AMMO STORAGE)", "25.webp", (412, 607, 612, 778), view=(-28, 4, 0.84),
        sweeps=[("cells=1", {"cells": 1}), ("cells=3", {"cells": 3}), ("wing=False", {"wing": False})])
def mcr3_ammo_box(b, size="M", cells=None, wing=True):
    """MCR-3, LEFT SHOULDER (ARMOR / AMMO STORAGE) inset: the battery box that feeds the launcher. A deep box
    behind a slab lid: the lid's lower corners clipped, a raised strip along its top carrying a strap handle and
    two latches, an L-shaped seam let into a lower corner, bolts at its corners; inside, `cells` magazine cells
    (their dividers show as seams down the lid). With `wing`, a second slab stands off the outboard edge at an
    angle. Mount: inboard, behind (-y)."""
    H.begin(b, size)
    cells = cells or pick(size, 1, 2, 3)
    k, d = b["khaki"], b["gunmetal"]
    w, h, depth = 0.55 + 0.5 * cells, 1.7, 0.7
    k.prism(Y(-depth), M.rect(w, h, 0.1), depth, 0.03)
    lid = Y(0.0)
    k.prism(lid, M.rect(w + 0.1, h + 0.06, (0.22, 0.22, 0.06, 0.06)), 0.1, 0.035)
    k.prism(lid @ T((0, 0.5 * h - 0.14, 0.1)), M.rect(w - 0.1, 0.2, 0.04), 0.045, 0.015)
    d.box(lid @ T((0, 0.5 * h - 0.14, 0.2)), (0.5 * w, 0.05, 0.05))
    for s in (-1, 1):
        d.box(lid @ T((s * 0.25 * w, 0.5 * h - 0.14, 0.17)), (0.05, 0.08, 0.08))
        d.box(lid @ T((s * 0.4 * w, 0.5 * h - 0.3, 0.12)), (0.09, 0.16, 0.05))
    for i in range(1, cells):
        d.box(lid @ T(((i / cells - 0.5) * w, -0.12, 0.1)), (0.022, h - 0.6, 0.012))
    d.box(lid @ T((-0.5 * w + 0.3, -0.5 * h + 0.34, 0.1)), (0.022, 0.4, 0.012))
    d.box(lid @ T((-0.5 * w + 0.16, -0.5 * h + 0.54, 0.1)), (0.3, 0.022, 0.012))
    H.bolt_grid(b["machine"], lid @ T((0, -0.06, 0.1)), w - 0.14, h - 0.56, 2, 2, 0.026)
    if wing:
        hinge = T((-0.5 * w - 0.12, 0.02, 0)) @ RZ(28)
        k.prism(hinge @ T((-0.34, 0, 0)) @ Y(0.0), M.rect(0.62, h - 0.2, (0.06, 0.2, 0.06, 0.06)), 0.09, 0.03)
        d.box(hinge @ T((-0.02, -0.06, 0)), (0.1, 0.1, 0.8 * h))
        b["stencil"].prism(hinge @ T((-0.34, 0.092, 0.12)) @ Y(0.0), [(0.14, 0.14), (-0.14, 0.14), (0.0, -0.14)], 0.004, 0.0)
    return H.mount(b, size, F((0.1, -depth - 0.3, 0), (0, -1, 0), (0, 0, 1)), 0.3)


@weapon("Launcher", "RAPTOR, DORSAL MISSILE BATTERY (two banks, individually armored cells)", "38.webp", (745, 340, 1024, 490), view=(-30, 10, 0.84),
        sweeps=GRIDS + [("elevation=0", {"elevation": 0}), ("lids=True", {"lids": True})])
def raptor_missile_bank(b, size="M", cols=None, rows=None, elevation=10.0, lids=False, depth=1.25):
    """RAPTOR, DORSAL MISSILE BATTERY inset: one bank. A low rack of `cols` x `rows` launch cells, each cell its own
    armoured box with clipped corners and a deep rim round one tube, the cells stood a finger apart on a tray so the
    bank's face is a grid of separate collars; a side cheek plate each end and a slab over the back. The bank is
    `depth` long and raised `elevation` degrees on a low cradle (the prompt's low profile: the cradle is 0.2 m). `lids` shuts a
    hinged lid over the top row, drawn 70 degrees open. Mount: below, on the spine."""
    H.begin(b, size)
    cols, rows = cols or pick(size, 3, 4, 5), rows or pick(size, 1, 2, 2)
    k, d = b["khaki"], b["gunmetal"]
    p, r = 0.36, 0.115
    w, h = cols * p, rows * p
    tilt = T((0, -0.5 * depth, -0.5 * h)) @ RX(elevation) @ T((0, 0.5 * depth, 0.5 * h))
    for c in range(cols):
        for q in range(rows):
            x, z = (c - 0.5 * (cols - 1)) * p, (q - 0.5 * (rows - 1)) * p
            at = tilt @ T((x, 0, z))
            solid, cut = M.Geo(), M.Geo()
            solid.prism(at @ Y(-0.5 * depth), M.rect(p - 0.035, p - 0.035, 0.07), depth, 0.03)
            cut.cylinder(at @ Y(0.5 * depth - 0.2), r, 0.6, 28)
            H.drilled(k, solid, cut)
            d.lathe(at @ Y(0.5 * depth - 0.42), [(r, 0), (r, 0.02), (0, 0.02)], 24)
            if "warhead_grey" not in M.MATS:
                M.material("warhead", (0.16, 0.05, 0.03), 0.1, 0.45, coat=0.3)
                M.material("warhead_grey", (0.2, 0.2, 0.2), 0.2, 0.4)
            b["warhead_grey"].lathe(at @ Y(0.5 * depth - 0.4), [(0.8 * r, 0), (0.7 * r, 0.08), (0.4 * r, 0.14), (0, 0.16)], 20)
            H.ring(b["machine"], at @ Y(0.5 * depth), [(r, -0.02), (r, 0.012), (r + 0.02, 0.02), (r + 0.035, 0.012), (r + 0.035, -0.02)], 28)
    d.box(tilt @ T((0, -0.02, 0)), (w - 0.06, depth - 0.2, h - 0.06))                                   # the tray the cells stand in
    for s in (-1, 1):
        k.prism(tilt @ side(s * 0.5 * w, -0.08, 0, s), M.rect(0.78 * depth, h + 0.04, 0.08), 0.05, 0.02)
        H.bolt_grid(b["machine"], tilt @ side(s * (0.5 * w + 0.05), -0.08, 0, s), 0.6 * depth, 0.6 * h, 3, 2, 0.018)
    k.prism(tilt @ Y(-0.5 * depth - 0.1), M.rect(w + 0.02, h + 0.02, 0.09), 0.12, 0.03)
    if lids:
        H.hinged_cover(b, tilt @ T((0, 0.5 * depth + 0.01, 0.5 * h)) @ HINGE, w, 0.5 * h, 0.04, 70.0)
    d.prism(T((0, -0.1, -0.5 * h - 0.2)), M.rect(0.7 * w, 0.8 * depth, 0.06), 0.2, 0.03)                 # the cradle
    for s in (-1, 1):
        d.hull([(s * 0.3 * w, 0.3 * depth, -0.5 * h - 0.02), (s * 0.3 * w, 0.42 * depth, -0.5 * h + 0.16), (s * 0.3 * w, 0.1 * depth, -0.5 * h - 0.02),
                (s * (0.3 * w - 0.06), 0.3 * depth, -0.5 * h - 0.02), (s * (0.3 * w - 0.06), 0.42 * depth, -0.5 * h + 0.16), (s * (0.3 * w - 0.06), 0.1 * depth, -0.5 * h - 0.02)])
    return H.mount(b, size, BELOW(-0.1, -0.5 * h - 0.4), 0.22, muzzle=tilt @ Y(0.5 * depth))
