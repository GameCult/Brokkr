"""MANTICORE's armour and dress, over bodyplan's kit skeleton (manticore.py builds the skeleton and calls these).

The order is the mass-first method: the hull as one closed mass along 39's character line (a low broad deck rising
into the tail's pivot), then the three forward pods each as its own sculpted shell (laser_pod, cockpit_pod, prow),
then the deck's plates lapped over the mass (deck_plates, spine_plate, flank_plates). The tail's segments carry
real plates (carapace, cheek), the legs their shields with markings (shield, markings).

Surface language is sheet 39's: compound-curved panels as minimal free cages, creased hard only along the panel
edges 39 draws. Part detail (launcher, lasers, arms, tail bearings) is sheet 40's insets.

Every plate is a function of the kit part it rides on, authored in world coordinates at the standing pose (or the
link's own frame) and parented to that part, so it follows every pose of the tail sheet.
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

import bodyplan as BP
import massing as MS
import mechlib as M
import manticore_form as MF

P, P2, CORE = "khaki", "olive", "gunmetal"
F, T = M.frame_at, Matrix.Translation


def on(name, host, to_host=None):
    """A Build drawn in world coordinates (at the standing pose) and parented to host."""
    return M.Build(name, host, to_host if to_host is not None else host.matrix_world.inverted())


def local(host, p):
    return host.matrix_world.inverted() @ Vector(p)


def world(host, p):
    return host.matrix_world @ Vector(p)


# --- the hull: one closed mass, then the pods and the deck's plates ------------------------------------------------

def half_ring(y, w, top, sh, bot):
    """A station's half section, top centre round the shoulder to the belly's centre (x >= 0)."""
    return [(0.0, y, top), (0.62 * w, y, top - 0.06), (w, y, sh), (0.9 * w, y, bot + 0.22), (0.45 * w, y, bot), (0.0, y, bot)]


def hull_mass(mat=CORE):
    """The hull's mass along 39's character line (manticore_form.HULL): a closed loft through the stations, low and
    broad at the front and rising into the tail's pivot, subdivided smooth twice. It is the core the plates lap
    over; the pods stand forward of its front end."""
    rings = []
    for st in MF.HULL:
        h = half_ring(*st)
        rings.append(h + [(-x, y, z) for x, y, z in reversed(h[1:-1])])
    n = len(rings[0])
    pts = [p for r in rings for p in r]
    faces = []
    for i in range(len(rings) - 1):
        for j in range(n):
            a, b = i * n + j, i * n + (j + 1) % n
            faces.append((a, b, b + n, a + n))
    faces.append(tuple(range(n))[::-1])
    faces.append(tuple((len(rings) - 1) * n + j for j in range(n)))
    return MS.solid("Hull.mass", pts, faces, Matrix.Identity(4), mat=mat, levels=2, flat=False)


def hull_surface(mass):
    """A BVH of the mass's surface, for shells laid over it."""
    from mathutils.bvhtree import BVHTree
    bm = bmesh.new()
    bm.from_mesh(mass.data)
    bm.transform(mass.matrix_world)
    tree = BVHTree.FromBMesh(bm)
    bm.free()
    return tree


def drape(tree, x, y, lift, z0=6.0):
    """The point over (x, y) on the hull's upper surface, `lift` proud of it along its normal."""
    hit = tree.ray_cast(Vector((x, y, z0)), Vector((0, 0, -1)))
    if hit[0] is None:
        return Vector((x, y, 2.0))
    return hit[0] + hit[1] * lift


def side_drape(tree, x_out, y, z, lift):
    hit = tree.ray_cast(Vector((x_out, y, z)), Vector((-math.copysign(1, x_out), 0, 0)))
    if hit[0] is None:
        return Vector((x_out, y, z))
    return hit[0] + hit[1] * lift


def grid_cage(pts, cols, rows, hole=()):
    """Quads of a rows x cols grid of points (row-major), leaving out the cells in `hole` ((row, col) pairs)."""
    faces = []
    for r in range(rows - 1):
        for c in range(cols - 1):
            if (r, c) in hole:
                continue
            a = r * cols + c
            faces.append([a, a + 1, a + cols + 1, a + cols])
    return faces


def tube_faces(rings, n):
    """Quads of `rings` closed rings of n points each (ring-major): a tube open at both ends."""
    return [[i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j] for i in range(rings - 1) for j in range(n)]


def outward(faces, verts, centre):
    """Flip every face if the cage's mean normal points toward `centre` (a point, or a callable giving the
    inside point nearest a face's first vertex: a tube's axis)."""
    V = [Vector(v) for v in verts]
    s = 0.0
    for f in faces:
        a, b, c = V[f[0]], V[f[1]], V[f[2]]
        n = (b - a).cross(c - a)
        o = Vector(centre(a)) if callable(centre) else Vector(centre)
        s += n.dot(a - o)
    return faces if s > 0 else [list(reversed(f)) for f in faces]


def shell(name, verts, faces, host, centre, mat=P, thickness=0.07, creases=(), corners=(), levels=2):
    faces = outward(faces, verts, centre)
    return BP.free_cage(name, verts, faces, host, mat=mat, thickness=thickness, creases=creases, corners=corners, levels=levels)


def octagon(cx, y, top, bot, hw, ct=0.17, cb=0.13, rake=0.0):
    """An octagonal section at station y, clockwise seen from the front from the top's left corner: top left, top
    right, the right shoulder, the right side's foot, bottom right, bottom left, the left side's foot, the left
    shoulder. The top is carried `rake` forward of the bottom."""
    def at(x, z):
        return [cx + x, y + rake * (z - bot) / max(top - bot, 1e-6), z]
    return [at(-hw + ct, top), at(hw - ct, top), at(hw, top - ct), at(hw, bot + cb), at(hw - cb, bot), at(-hw + cb, bot), at(-hw, bot + cb), at(-hw, top - ct)]


def laser_pod(side, host):
    """A forward laser pod (39 hero: the outer pods either side of the cockpit; 40 FORWARD LASER EMITTERS: a small
    lens in a collar, low in the pod's blunt front): its own sculpted shell, one minimal free cage of 5 rings of 8
    (40 verts): an octagonal tube along the deck whose last ring turns in to the aperture, so the front is the
    pod's own armour, raked forward at the top as a hood over the opening. The top's two corners and both
    shoulders are creased hard along the pod, and the front's rim all round (24 of 72 edges); the rest is left to
    curve. The laser stands deep behind the aperture in a collar. Returns (shell, [objects], {run: cage
    vertices}) for trace-fit."""
    cx = side * MF.POD_X
    rings = MF.POD_RINGS
    verts = []
    for k, (y, hw, top, bot) in enumerate(rings):
        verts += octagon(cx, y, top, bot, hw, rake=MF.POD_RAKE if k == len(rings) - 1 else 0.0)
    y_f, hw_f, top_f, bot_f = rings[-1]
    zc = 0.5 * (top_f + bot_f)
    ah, av, dz = MF.APERTURE
    verts += octagon(cx, y_f + 0.03, zc + dz + av, zc + dz - av, ah, 0.08, 0.08)
    n, R = 8, len(rings) + 1
    faces = outward(tube_faces(R, n), verts, lambda a: (cx, a.y - 1.0, 0.5 * (rings[0][2] + rings[0][3])))
    rim = len(rings) - 1
    creases = [(i * n + j, (i + 1) * n + j, 1.0) for i in range(rim) for j in (0, 1, 2, 7)]
    creases += [(rim * n + j, rim * n + (j + 1) % n, 1.0) for j in range(n)]
    tag = "R" if side > 0 else "L"
    pod = BP.free_cage(f"Pod{tag}", verts, faces, host, mat=P, thickness=0.09, creases=creases, levels=2)
    runs = {"top_in" if side > 0 else "top_out": [i * n + 0 for i in range(rim + 1)], "top_out" if side > 0 else "top_in": [i * n + 1 for i in range(rim + 1)]}
    lz = zc + dz
    b = on(f"Pod{tag}.liner", host)
    lz = zc + dz
    i = octagon(cx, 0.0, lz + av, lz - av, ah, 0.08, 0.08)
    b[CORE].prism(F((cx, y_f - MF.LASER_DEPTH - 0.05, lz), (0, 1, 0), (0, 0, 1)), [(1.3 * (x - cx), 1.3 * (z - lz)) for x, _, z in i], 0.04, 0.0)
    b[CORE].lathe(F((cx, y_f - MF.LASER_DEPTH, lz), (0, 1, 0), (0, 0, 1)), [(0.2, 0.0), (0.2, MF.LASER_DEPTH - 0.06), (0.16, MF.LASER_DEPTH - 0.06), (0.16, 0.05), (0.0, 0.05)], 24)
    # the vent box on the pod's back (39: the louvred box where the pod meets the deck)
    yv, w = rings[1][0] - 0.35, rings[1][1] - 0.12
    topv = rings[1][2] + 0.04
    b["olive"].prism(F((cx, yv, topv), (0, 0, 1), (0, 1, 0)), M.rect(2 * w, 0.62, 0.06), 0.14, 0.02)
    for k in range(5):
        b[CORE].box(T((cx, yv - 0.22 + 0.11 * k, topv + 0.15)), (2 * w - 0.12, 0.04, 0.03))
    return pod, b.done(), runs


def cockpit_pod(host):
    """The centre pod and its deeply recessed cockpit (39 hero: the narrow middle pod with the slanted windscreen
    and the stepped prow; 40 COCKPIT (RECESSED) for the glazing's frame): a free cage of 5 rows of 7 (35 verts),
    a hexagonal section (bottom, side, roof edge, the roof's middle), open below where it sits on the hull, the
    windscreen's two cells left open, the roof's two edges and the sides' top edges creased hard on the nose
    and the canopy's back (12 of 56 edges). The glass sits 0.2 behind the opening behind a centre mullion. Returns (shell,
    objects, runs)."""
    rw, sw = MF.COCKPIT_W
    verts = []
    for y, roof, side_top, bot in MF.COCKPIT_ROWS:
        verts += [[-sw, y, bot], [-sw, y, side_top], [-rw, y, roof], [0.0, y, roof + 0.035], [rw, y, roof], [sw, y, side_top], [sw, y, bot]]
    cols, rows = 7, len(MF.COCKPIT_ROWS)
    hole = {(1, 2), (1, 3)}
    faces = outward(grid_cage(verts, cols, rows, hole), verts, lambda a: (0.0, a.y, 1.9))
    creases = []
    for c in (1, 2, 4, 5):
        for r in (0, 2, 3):
            creases.append((r * cols + c, (r + 1) * cols + c, 1.0))
    pod = BP.free_cage("Cockpit.pod", verts, faces, host, mat=P, thickness=0.09, creases=creases, levels=2)
    runs = {"nose_r": [2 * cols + 4, 3 * cols + 4, 4 * cols + 4], "nose_l": [2 * cols + 2, 3 * cols + 2, 4 * cols + 2]}
    # glazing: the windscreen's plane between rows 1 and 3, set back into the pod
    (y1, z1), (y3, z3) = (MF.COCKPIT_ROWS[1][0], MF.COCKPIT_ROWS[1][1]), (MF.COCKPIT_ROWS[2][0], MF.COCKPIT_ROWS[2][1])
    a, c = Vector((0, y1, z1)), Vector((0, y3, z3))
    n = (c - a).cross(Vector((1, 0, 0))).normalized()
    if n.z < 0:
        n = -n
    mid = (a + c) / 2 - n * 0.2
    up = (a - c).normalized()
    fr = F(mid, n, up)
    span = (a - c).length
    b = on("Cockpit", host)
    b["glass"].prism(fr, M.rect(2 * rw - 0.06, span * 0.9, 0.05), 0.04, 0.0)
    b[CORE].prism(fr @ T((0, 0, -0.16)), M.rect(2 * rw + 0.1, span + 0.1, 0.05), 0.16, 0.0)
    b["machine"].box(fr @ T((0, 0, 0.05)), (0.05, span * 0.92, 0.06))
    b["machine"].box(fr @ T((0, -0.12 * span, 0.05)), (2 * rw - 0.04, 0.04, 0.05))
    return pod, b.done(), runs


def prow(host):
    """The cockpit pod's blunt prow (39: the stepped plate that closes the nose over the arms; 40 COCKPIT
    (RECESSED): the nose block under the windscreen): one 3 x 3 free cage across the pod's front, its middle column
    creased hard (a vertical ridge) and its middle row hard (the step), its top raked forward under the nose."""
    y0, roof, side_top, bot = MF.COCKPIT_ROWS[-1]
    rw, sw = MF.COCKPIT_W
    rows = ((side_top + 0.02, 0.06, sw - 0.02), (0.5 * (side_top + bot), 0.1, sw - 0.06), (bot - 0.04, -0.04, sw - 0.12))
    verts = []
    for z, dy, w in rows:
        verts += [[-w, y0 + dy - 0.06, z], [0.0, y0 + dy + 0.04, z], [w, y0 + dy - 0.06, z]]
    faces = grid_cage(verts, 3, 3)
    return [shell("Cockpit.prow", verts, faces, host, (0, y0 - 1.5, 1.7), thickness=0.1, creases=[(1, 4, 1.0), (4, 7, 1.0), (3, 4, 1.0), (4, 5, 1.0)],
                  corners=[(0, 1.0), (2, 1.0), (6, 1.0), (8, 1.0)])]


def deck_plates(tree, host):
    """39's deck: per side three big compound-curved plates lapped one over the next, rear to front, each a 4 x 3
    free cage (12 verts) draped over the mass and wrapped down over the shoulder, its shoulder column creased
    hard (the one panel edge the plate keeps), each a step prouder than the one behind it."""
    out = []
    plates = (("Aft", (-3.0, -1.95, -1.15), 0.08), ("Mid", (-1.45, -0.45, 0.45), 0.2), ("Fore", (0.15, 0.75, 1.4), 0.32))
    for s in (-1, 1):
        for tag, ys, lift in plates:
            xs = [0.36, 0.95, 1.5]
            verts = []
            for y in ys:
                for x in xs:
                    verts.append(list(drape(tree, s * x, y, lift)))
                verts.append(list(side_drape(tree, s * 2.6, y, 2.0, lift)))
            faces = grid_cage(verts, 4, 3)
            creases = [(2, 6, 1.0), (6, 10, 1.0)]
            out.append(shell(f"Deck.{tag}{'L' if s < 0 else 'R'}", verts, faces, host, (0, 0.5 * (ys[0] + ys[-1]), 1.2), creases=creases,
                             corners=[(0, 1.0), (3, 1.0), (8, 1.0), (11, 1.0)], thickness=0.09))
    return out


def spine_plate(tree, host):
    """The dorsal spine plate between the deck plates, from behind the cockpit up to the tail's pivot: a 3 x 4
    free cage with its middle column creased hard (39's ridge)."""
    xs, ys = [-0.34, 0.0, 0.34], [-1.85, -0.9, 0.0, 0.7]
    verts = [list(drape(tree, x, y, 0.2 + (0.06 if x == 0 else 0.0))) for y in ys for x in xs]
    faces = grid_cage(verts, 3, 4)
    return shell("Spine", verts, faces, host, (0, 0, 1.4), creases=[(1, 4, 1.0), (4, 7, 1.0), (7, 10, 1.0)], thickness=0.08,
                 corners=[(0, 1.0), (2, 1.0), (9, 1.0), (11, 1.0)])


def flank_plates(tree, host):
    """The flank skirts under the deck plates: two per side, each 3 x 3 with a hard chine across its middle row."""
    out = []
    for s in (-1, 1):
        for tag, ys in (("Aft", (-2.85, -1.85, -0.75)), ("Fore", (-0.95, 0.4, 1.7))):
            zs = (2.12, 1.78, 1.34)
            verts = [list(side_drape(tree, s * 2.6, y, z, 0.13 + 0.03 * (tag == "Fore") + 0.06 * (r == 1))) for r, z in enumerate(zs) for y in ys]
            faces = grid_cage(verts, 3, 3)
            out.append(shell(f"Flank.{tag}{'L' if s < 0 else 'R'}", verts, faces, host, (0, ys[1], 1.75), thickness=0.08, creases=[(3, 4, 1.0), (4, 5, 1.0)],
                             corners=[(0, 1.0), (2, 1.0), (6, 1.0), (8, 1.0)]))
    return out


def hull(host):
    """The hull, mass first: its mass, then the pods forward of it, then the deck's plates lapped over it. Returns
    (mass, shells, runs) where runs is {shell name: {run: cage vertices}} for trace-fit."""
    mass = hull_mass()
    tree = hull_surface(mass)
    shells, runs = [], {}
    for side in (-1, 1):
        pod, liner, r = laser_pod(side, host)
        shells += [pod] + liner
        runs[pod.name] = r
    pod, objs, r = cockpit_pod(host)
    shells += [pod] + objs
    runs[pod.name] = r
    shells += prow(host) + deck_plates(tree, host) + [spine_plate(tree, host)] + flank_plates(tree, host)
    mass.parent = host
    mass.matrix_parent_inverse = host.matrix_world.inverted()
    return mass, shells, runs


# --- the tail ---------------------------------------------------------------------------------------------------------

def inner_y(link):
    """+1 or -1: the link's local y that faces the tail's concave side (world forward at the standing pose)."""
    return 1.0 if (link.matrix_world.to_3x3() @ Vector((0, 1, 0))).y > 0 else -1.0


def carapace(name, link, length, w, d, mat=P, back=None):
    """A tail segment's armour (39: the big sculpted plates on the segments' outer faces; 40 FRONT: the tail broad;
    40 TAIL SEGMENT DETAIL): a real plate, a free cage of 4 x 4 in the link's frame over its convex (outer) face
    and wrapped round both sides to past mid-depth, wider than the link, its two top corners creased hard (a flat
    crown between chamfered shoulders), swelling along its middle; its ends short of the bearings."""
    sy = -inner_y(link) if back is None else back
    xs = [-0.78 * w, -0.48 * w, 0.48 * w, 0.78 * w]
    zs = [0.16 * length, 0.4 * length, 0.66 * length, 0.88 * length]
    verts = []
    for zi, z in enumerate(zs):
        swell = 1.0 + (0.08 if zi in (1, 2) else 0.0)
        for xi, x in enumerate(xs):
            y = sy * (0.5 * d + 0.14) * swell if xi in (1, 2) else -sy * 0.08 * d
            verts.append([x * swell, y, z])
    faces = grid_cage(verts, 4, 4)
    faces = outward(faces, verts, (0, -sy * 2.0, 0.5 * length))
    creases = [(1, 5, 1.0), (5, 9, 1.0), (9, 13, 1.0), (2, 6, 1.0), (6, 10, 1.0), (10, 14, 1.0)]
    return BP.free_cage(name, verts, faces, link, mat=mat, thickness=0.11, creases=creases, to_host=Matrix.Identity(4), corners=[(0, 1.0), (3, 1.0), (12, 1.0), (15, 1.0)])


def cheek(name, link, length, w, d, s, mat=P2):
    """A tail segment's side plate (39: the lapped plates on the segments' flanks under the carapace's edge): a 3 x 3
    free cage on the link's side s, its middle row creased hard, set proud of the carapace's foot."""
    sy = inner_y(link)
    zs = [0.24 * length, 0.52 * length, 0.8 * length]
    ys = [sy * 0.5 * d, 0.0, -sy * 0.42 * d]
    verts = [[s * (0.5 * w + 0.1 + (0.05 if r == 1 else 0.0)), y, z] for r, z in enumerate(zs) for y in ys]
    faces = outward(grid_cage(verts, 3, 3), verts, (-s * 2.0, 0, 0.5 * length))
    return BP.free_cage(name, verts, faces, link, mat=mat, thickness=0.08, creases=[(3, 4, 1.0), (4, 5, 1.0)], to_host=Matrix.Identity(4),
                        corners=[(0, 1.0), (2, 1.0), (6, 1.0), (8, 1.0)])


def bearing(b, at, axis, r, width, mat="machine"):
    """An exposed rotary bearing (40 TAIL SEGMENT DETAIL): a drum with a stepped face, a bolt circle and a hub."""
    for s in (-1, 1):
        fr = F(at + axis * s * 0.5 * width, axis * s)
        b[mat].lathe(fr, [(r, -0.5 * width * 0.5), (r, 0.0), (0.86 * r, 0.04), (0.86 * r, 0.08), (0.5 * r, 0.1), (0.42 * r, 0.16), (0, 0.16)], 40)
        b["machine"].bolts(fr @ T((0, 0, 0.08)), 0.7 * r, 12, 0.04 * r, 0.05)


def tail_dress(parts):
    """The tail's plates and bearings: a carapace on each segment, side cheeks on the first, a drum at every pin,
    the launcher's cradle. parts: [coxa, S1, S2, S3, Elev]."""
    coxa, segs, elev = parts[0], parts[1:4], parts[4]
    out = []
    for k, (link, (L, w, d)) in enumerate(zip(segs, MF.TAIL["links"])):
        L = (M.sockets(link)["clevis"].translation - link.matrix_world.translation).length
        out.append(carapace(f"Tail.S{k + 1}.plate", link, L, w, d))
        b = M.Build(f"Tail.S{k + 1}.dress", link, Matrix.Identity(4))
        bearing(b, Vector((0, 0, 0)), Vector((1, 0, 0)), 0.36 - 0.04 * k, w * 1.05)
        sy = inner_y(link)
        for s_ in ((-1, 1) if k == 1 else ()):            # S1 and S3 carry the four-bars on their flanks
            out.append(cheek(f"Tail.S{k + 1}.cheek{'L' if s_ < 0 else 'R'}", link, L, w, d, s_))
        # the inner face's spine: a box beam the rams seat on
        b[CORE].box(T((0, sy * 0.5 * d, 0.5 * L)), (0.4 * w, 0.12, 0.8 * L))
        out += b.done()
    # the rear pivot's coxa: a drum each side of J0 and the turning race's bolt ring
    b = M.Build("Tail.pivot.dress", coxa, Matrix.Identity(4))
    drop, cw, cd, cpin = MF.TAIL["coxa"]
    bearing(b, Vector((0, 0, drop)), Vector((1, 0, 0)), 0.46, cw * 1.15)
    for s in (-1, 1):       # the coxa's cheeks: thick plates the J0 pin passes through
        b[P].prism(F((s * (0.5 * cw + 0.1), 0, 0.5 * drop), (s, 0, 0), (0, 0, 1)), [(-0.5 * cd - 0.1, -0.45 * drop), (0.5 * cd + 0.1, -0.45 * drop), (0.42 * cd, 0.55 * drop + 0.2), (-0.42 * cd, 0.55 * drop + 0.2)], 0.12, 0.03)
    out += b.done()
    # the elevation joint's cradle and the launcher's own drums
    b = M.Build("Tail.elev.dress", elev, Matrix.Identity(4))
    bearing(b, Vector((0, 0, 0)), Vector((1, 0, 0)), 0.26, 0.62)
    out += b.done()
    return out


def pivot_housing(hullf, tree):
    """The reinforced rear structural pivot (39: the thick housing the tail rises from; prompt: recoil carried
    through the dorsal structure into the hull): a heavy turned bearing on the dorsal pivot, a cast housing round
    it as a free cage, and two longerons from the housing forward along the deck into the hull's frame, gusseted."""
    ty, z = MF.FRAME["ty"], MF.HULL_Z0 + MF.FRAME["tz"]
    b = on("Pivot", hullf)
    b["machine"].lathe(F((0, ty, z - 0.05), (0, 0, 1)), [(0.75, -0.25), (0.75, 0.02), (0.64, 0.05), (0.62, 0.12), (0.5, 0.12)], 64)
    b["machine"].bolts(F((0, ty, z + 0.02), (0, 0, 1)), 0.68, 24, 0.025, 0.04)
    g = b[CORE]
    for s in (-1, 1):
        a = Vector((s * 0.55, ty + 0.1, z - 0.1))
        c = drape(tree, s * 0.55, 0.9, 0.03)
        g.beam(a, c, "I", 0.22, 0.26, 0.04)
        for t in (0.25, 0.5, 0.75):
            p = a.lerp(c, t)
            g.box(T(p - Vector((0, 0, 0.12))), (0.3, 0.06, 0.24))
    out = b.done()
    # the cast housing: a ring of 8 round the bearing and an outer ring on the deck, 16 verts
    verts = []
    for rr, lift in ((0.86, 0.12), (1.3, -0.08)):
        for k in range(8):
            a = math.radians(45 * k + 22.5)
            x, y = rr * math.cos(a), ty + rr * 1.15 * math.sin(a)
            p = drape(tree, x, y, 0.06) if lift < 0 else Vector((x, y, z + lift))
            verts.append(list(p))
    faces = []
    for k in range(8):
        j = (k + 1) % 8
        faces.append([k, j, 8 + j, 8 + k])
    out.append(shell("Pivot.housing", verts, faces, hullf, (0, ty, z - 2.0), thickness=0.12, creases=[(k, (k + 1) % 8, 0.8) for k in range(8)]))
    return out


# --- the legs ---------------------------------------------------------------------------------------------------------

def facing(link, toward):
    """The link's own axis, of +-x and +-y, whose world direction points most along `toward`: (normal, across)."""
    R = link.matrix_world.to_3x3()
    best = max(((Vector(v), Vector(w)) for v, w in (((1, 0, 0), (0, 1, 0)), ((-1, 0, 0), (0, 1, 0)), ((0, 1, 0), (1, 0, 0)), ((0, -1, 0), (1, 0, 0)))),
               key=lambda vw: (R @ vw[0]).normalized().dot(Vector(toward).normalized()))
    return best


def shield(name, link, L, w, d, normal, across, mat=P, length=(0.02, 1.02), width=2.0):
    """A leg's great shield (39: the MANTICORE and 07 plates on the front legs' shins, facing forward and out; 40
    FRONT and REAR VIEW): a sculpted plate, a free cage of 3 x 4 on the link's face `normal` (a local axis), its
    upper quarter folded back along a hard crease across the plate, curved across below the fold, its lower end
    flared out over the foot, its four corners pinned. Returns the shell; markings() paints it."""
    half = 0.5 * (w if abs(normal.x) > 0.5 else d)
    xs = [-0.5, 0.0, 0.5]
    zs = [length[0] * L, 0.26 * L, 0.64 * L, length[1] * L]
    verts = []
    for zi, z in enumerate(zs):
        flare = 1.0 + 0.22 * zi / 3
        for xi, u in enumerate(xs):
            out = half + 0.12 + (0.1 if xi == 1 else 0.0) + (0.0 if zi == 0 else 0.14 + 0.05 * zi)
            p = normal * out + across * (u * width * w * flare)
            verts.append([p.x, p.y, z])
    faces = grid_cage(verts, 3, 4)
    faces = outward(faces, verts, tuple(-normal * 2.0 + Vector((0, 0, 0.5 * L))))
    creases = [(3, 4, 1.0), (4, 5, 1.0)]
    return BP.free_cage(name, verts, faces, link, mat=mat, thickness=0.1, creases=creases, to_host=Matrix.Identity(4), corners=[(0, 1.0), (2, 1.0), (9, 1.0), (11, 1.0)])


def markings(obj, normal, L, text=None, emblem=False):
    """The shield's paint (39: MANTICORE over the unit's wings on the right front shield, 07 on the left front):
    surface.numeral and surface.emblem laid on the plate's outer face below its fold."""
    import surface as SF
    SF.materials()
    skin = SF.Skin(obj)
    up = (0, 0, -1)                          # the link's z runs down the leg
    if text:
        h = 0.13 if len(text) > 3 else 0.42
        z = 0.44 * L if len(text) > 3 else 0.55 * L
        fr = skin.at(tuple(normal * 3.0 + Vector((0, 0, z))), tuple(-normal), up=up)
        SF.numeral(skin, fr, text, height=h)
    if emblem:
        fr = skin.at(tuple(normal * 3.0 + Vector((0, 0, 0.62 * L))), tuple(-normal), up=up)
        SF.emblem(skin, fr, "wings", height=0.42)
    skin.commit()
    return skin


def femur_cover(name, link, L, w, d, mat=P):
    """The femur's top plate: a 3 x 3 cage arched over the link's upper face (local -y or +y, whichever faces up)."""
    sy = 1.0 if (link.matrix_world.to_3x3() @ Vector((0, 1, 0))).z > 0 else -1.0
    xs = [-0.62 * w, 0.0, 0.62 * w]
    zs = [0.12 * L, 0.55 * L, 0.98 * L]
    verts = [[x, sy * (0.5 * d + 0.08 + (0.14 if x == 0 else 0.0)), z] for z in zs for x in xs]
    faces = outward(grid_cage(verts, 3, 3), verts, (0, -sy * 2, 0.5 * L))
    return BP.free_cage(name, verts, faces, link, mat=mat, thickness=0.08, to_host=Matrix.Identity(4), corners=[(0, 1.0), (2, 1.0), (6, 1.0), (8, 1.0)])


def leg_dress(tag, parts, front):
    """A leg's dress: drums at hip and knee, femur cover, the shield and its markings (MF.SHIELD_MARKS)."""
    coxa, fem, tib = parts
    (_, fw, fd), (_, tw, td) = MF.LEGS["f" if front else "b"]["links"]
    Lf = (M.sockets(fem)["clevis"].translation - fem.matrix_world.translation).length
    Lt = (M.sockets(tib)["clevis"].translation - tib.matrix_world.translation).length
    out = []
    b = M.Build(f"{tag}.coxa.dress", coxa, Matrix.Identity(4))
    drop, cw, cd, _ = MF.LEGS["f" if front else "b"]["coxa"]
    bearing(b, Vector((0, 0, drop)), Vector((1, 0, 0)), 0.34 if front else 0.3, cw * 1.1)
    out += b.done()
    out.append(femur_cover(f"{tag}.femur.plate", fem, Lf, fw, fd))
    b = M.Build(f"{tag}.knee.dress", fem, Matrix.Identity(4))
    bearing(b, Vector((0, 0, Lf)), Vector((1, 0, 0)), 0.4 if front else 0.34, fw * 1.12)
    out += b.done()
    out_x = 1.0 if tib.matrix_world.translation.x > 0 else -1.0
    normal, across = facing(tib, (0.15 * out_x, 1.0 if front else -1.0, 0.0))
    sh = shield(f"{tag}.shield", tib, Lt, tw, td, normal, across, width=2.2 if front else 1.8)
    out.append(sh)
    mark = MF.SHIELD_MARKS.get(tag)
    if mark:
        markings(sh, normal, Lt, **mark)
    return out


def corner_housing(hullf, socket, r, front):
    """The reinforced corner bearing housing on the hull (prompt; 39 shows the drums at the hull's corners): a
    turned bearing race round the leg's slewing pivot and a boxed bracket up into the hull's mass."""
    sk = M.sockets(hullf)[socket]
    p = sk.translation
    b = on(f"Corner.{socket}", hullf)
    b["machine"].lathe(F(p, (0, 0, -1)), [(1.45 * r, -0.12), (1.45 * r, 0.0), (1.25 * r, 0.06), (1.2 * r, 0.16), (0.9 * r, 0.16)], 48)
    b["machine"].bolts(F(p + Vector((0, 0, -0.06)), (0, 0, -1)), 1.32 * r, 16, 0.03, 0.04)
    b[CORE].hull([p + Vector((sx * 1.4 * r, sy * 1.4 * r, 0.0)) for sx in (-1, 1) for sy in (-1, 1)] + [p * Vector((0.6, 1, 1)) + Vector((sx * 0.7 * r, sy * 1.1 * r, 0.65)) for sx in (-1, 1) for sy in (-1, 1)])
    return b.done()


# --- arms ---------------------------------------------------------------------------------------------------------------

def arm_dress(tag, coxa, upper, side):
    b = M.Build(f"{tag}.dress", upper, Matrix.Identity(4))
    L = (M.sockets(upper)["clevis"].translation - upper.matrix_world.translation).length
    bearing(b, Vector((0, 0, 0)), Vector((1, 0, 0)), 0.2, 0.36)
    b[P].prism(F((0, 0, 0.1), (0, 0, 1)), M.rect(0.42, 0.42, 0.08), 0.75 * L, 0.03)
    return b.done()
