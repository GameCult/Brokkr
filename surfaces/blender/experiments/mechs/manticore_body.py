"""MANTICORE's armour and dress, over bodyplan's kit skeleton (manticore.py builds the skeleton and calls these).

The order is the brief's: the tail first (its carapace plates, the rear pivot's housing, the load path into the
hull, its rams), then the hull (one closed mass, its sculpted shells as minimal free cages, the recessed cockpit,
the two laser pods), then the legs (shields, femur covers, corner bearing housings), the arms and the feet.

Surface language is sheet 39's: smooth, compound-curved panels (subdivided free cages with few creases), not sheet
40's boxy plates. Part detail (launcher, lasers, arms, tail bearings) is sheet 40's insets.

Every plate is a function of the kit part it rides on, authored in world coordinates at the standing pose and
parented to that part, so it follows every pose of the tail sheet.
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


# --- the hull: one closed mass ------------------------------------------------------------------------------------

def half_ring(y, w, top, sh, bot):
    """A station's half section, top centre round the shoulder to the belly's centre (x >= 0)."""
    return [(0.0, y, top), (0.62 * w, y, top - 0.07), (w, y, sh), (0.9 * w, y, bot + 0.22), (0.45 * w, y, bot), (0.0, y, bot)]


def hull_mass(mat=CORE):
    """The hull's mass (40 SIDE and FRONT): a closed loft through HULL's stations, subdivided smooth twice."""
    rings = []
    for st in MF.HULL:
        h = half_ring(*st)
        ring = h + [(-x, y, z) for x, y, z in reversed(h[1:-1])]
        rings.append(ring)
    n = len(rings[0])
    pts = [p for r in rings for p in r]
    faces = []
    for i in range(len(rings) - 1):
        for j in range(n):
            a, b = i * n + j, i * n + (j + 1) % n
            faces.append((a, b, b + n, a + n))
    faces.append(tuple(range(n))[::-1])
    faces.append(tuple((len(rings) - 1) * n + j for j in range(n)))
    obj = MS.solid("Hull.mass", pts, faces, Matrix.Identity(4), mat=mat, levels=2, flat=False)
    return obj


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
    """Quads of a rows x cols grid of points (row-major), leaving out the cells in `hole` ((row, col) pairs).
    Faces wind counter-clockwise seen from the side the rows run toward x cols... the caller checks facing."""
    faces = []
    for r in range(rows - 1):
        for c in range(cols - 1):
            if (r, c) in hole:
                continue
            a = r * cols + c
            faces.append([a, a + 1, a + cols + 1, a + cols])
    return faces


def outward(faces, verts, centre):
    """Flip every face if the cage's mean normal points toward `centre`."""
    import numpy as np
    V = [Vector(v) for v in verts]
    s = 0.0
    for f in faces:
        a, b, c = V[f[0]], V[f[1]], V[f[2]]
        n = (b - a).cross(c - a)
        s += n.dot(a - Vector(centre))
    return faces if s > 0 else [list(reversed(f)) for f in faces]


def shell(name, verts, faces, host, centre, mat=P, thickness=0.07, creases=(), corners=(), levels=2):
    faces = outward(faces, verts, centre)
    return BP.free_cage(name, verts, faces, host, mat=mat, thickness=thickness, creases=creases, corners=corners, levels=levels)


def deck_shells(tree, host):
    """Sheet 39's two great deck panels either side of the spine, curving from the deck over the shoulder: one
    free cage each, 4 x 4, no inner crease, the four corners pinned."""
    out = []
    for s in (-1, 1):
        xs = [0.18, 0.75, 1.32, 1.72]
        ys = [-2.55, -1.3, 0.05, 1.05]
        verts = []
        for y in ys:
            for k, x in enumerate(xs):
                p = drape(tree, s * x, y, 0.09) if k < 3 else side_drape(tree, s * 2.6, y, 2.05, 0.09)
                verts.append(list(p))
        faces = grid_cage(verts, 4, 4)
        corners = [(0, 1.0), (3, 1.0), (12, 1.0), (15, 1.0)]
        creases = [(2, 6, 0.7), (6, 10, 0.7), (10, 14, 0.7)]
        out.append(shell(f"Deck{'L' if s < 0 else 'R'}", verts, faces, host, (0, -0.6, 1.4), corners=corners, creases=creases, thickness=0.08))
    return out


def spine_shell(tree, host):
    """The dorsal spine plate between the deck panels, from behind the cockpit to the tail's pivot: a narrow
    3 x 4 cage with its centre column creased (sheet 39's ridge)."""
    xs, ys = [-0.3, 0.0, 0.3], [-1.75, -0.7, 0.4, 1.35]
    verts = [list(drape(tree, x, y, 0.16 + (0.05 if x == 0 else 0.0))) for y in ys for x in xs]
    faces = grid_cage(verts, 3, 4)
    creases = [(1, 4, 0.7), (4, 7, 0.7), (7, 10, 0.7)]
    return shell("Spine", verts, faces, host, (0, 0, 1.4), creases=creases, thickness=0.07)


def flank_shells(tree, host):
    """The lower flank skirts: 4 x 2 cages along each side under the deck panels' lower edge."""
    out = []
    for s in (-1, 1):
        ys, zs = [-2.4, -0.9, 0.6, 1.55], [2.0, 1.45]
        verts = [list(side_drape(tree, s * 2.6, y, z, 0.1)) for z in zs for y in ys]
        faces = grid_cage(verts, 4, 2)
        out.append(shell(f"Flank{'L' if s < 0 else 'R'}", verts, faces, host, (0, -0.4, 1.7), thickness=0.08, corners=[(0, 1.0), (3, 1.0), (4, 1.0), (7, 1.0)]))
    return out


def cockpit(tree, host):
    """Sheet 39's centre pod and its deeply recessed cockpit (40 COCKPIT (RECESSED) for the glazing's frame): a
    6 x 4 free cage hood with the window's cell left open, the glass set 0.22 m behind the opening, a frame bar."""
    xs = [-0.74, -0.56, -0.3, 0.3, 0.56, 0.74]
    rows = [(1.15, 2.72, 0.0), (2.2, 2.56, 0.0), (2.9, 2.08, 0.0), (3.3, 1.78, 0.0)]
    verts = []
    for y, z, _ in rows:
        for x in xs:
            dz = -0.3 if abs(x) > 0.7 else (-0.06 if abs(x) > 0.5 else 0.0)
            verts.append([x, y + (0.08 if abs(x) < 0.4 and y > 3 else 0.0), z + dz])
    faces = grid_cage(verts, 6, 4, hole={(1, 2)})
    creases = [(1, 7, 0.6), (7, 13, 0.6), (13, 19, 0.6), (4, 10, 0.6), (10, 16, 0.6), (16, 22, 0.6)]
    cowl = shell("Cockpit.cowl", verts, faces, host, (0, 2.3, 1.4), creases=creases, thickness=0.09)
    b = on("Cockpit", host)
    # the glazing well and its glass, set back in the window's opening
    a, c = Vector((0, 2.2, 2.56)), Vector((0, 2.9, 2.08))
    n = (c - a).cross(Vector((1, 0, 0))).normalized()
    if n.z < 0:
        n = -n
    mid = (a + c) / 2 - n * 0.12
    up = (a - c).normalized()
    fr = F(mid, n, up)
    b["glass"].prism(fr, M.rect(0.62, (a - c).length * 0.86, 0.06), 0.05, 0.0)
    b[CORE].prism(fr @ T((0, 0, -0.18)), M.rect(0.8, (a - c).length + 0.1, 0.05), 0.18, 0.0)
    for x in (-0.17, 0.17):
        b["machine"].box(fr @ T((x, 0, 0.06)), (0.04, (a - c).length * 0.86, 0.05))
    return [cowl] + b.done()


def laser_pods(tree, host):
    """The two laser pods either side of the cockpit (39: the forward hull's outer pods; 40 FORWARD LASER
    EMITTERS): a 4 x 3 hood cage each over the deck's front corner, and the aperture's curved face, an 8-vert
    ring round a 4-vert opening that subdivides round (sheet 39's curved aperture)."""
    out = []
    for s in (-1, 1):
        lx, ly, lz = MF.LASERS[0 if s < 0 else 1]
        xs = [0.6, 0.78, 1.38, 1.6]
        ys = [1.0, 2.1, 3.12]
        verts = []
        for y in ys:
            for k, x in enumerate(xs):
                top = (2.52 - 0.08 * (y - 1.0)) if k in (1, 2) else 1.52
                verts.append([s * x, y, top])
        faces = grid_cage(verts, 4, 3)
        creases = [(1, 5, 0.85), (5, 9, 0.85), (2, 6, 0.85), (6, 10, 0.85)]
        out.append(shell(f"Pod{'L' if s < 0 else 'R'}.hood", verts, faces, host, (s * 1.1, 1.6, 1.2), thickness=0.1, creases=creases,
                         corners=[(0, 1.0), (3, 1.0), (8, 1.0), (11, 1.0)]))
        # the face: outer ring of 8 round the opening of 4
        o, i = [], []
        for k in range(8):
            a = math.radians(45 * k + 22.5)
            o.append([lx + 0.44 * math.cos(a), ly + 0.2, lz + 0.42 * math.sin(a)])
        for k in range(4):
            a = math.radians(90 * k + 45)
            i.append([lx + 0.3 * math.cos(a), ly - 0.2, lz + 0.3 * math.sin(a)])
        verts = o + i
        faces = []
        for k in range(4):
            a0, a1, a2 = 2 * k, 2 * k + 1, (2 * k + 2) % 8
            i0, i1 = 8 + k, 8 + (k + 1) % 4
            faces.append([a0, a1, i0])
            faces.append([a1, a2, i1, i0])
        out.append(shell(f"Pod{'L' if s < 0 else 'R'}.face", verts, faces, host, (lx, ly - 1.0, lz), thickness=0.1, levels=2,
                         corners=[(k, 1.0) for k in range(8)], creases=[(8 + k, 8 + (k + 1) % 4, 0.8) for k in range(4)]))
    return out


def hull(host):
    """The hull: its mass, carved under the cockpit and the pods, and its shells. Returns (mass, shells)."""
    mass = hull_mass()
    tree = hull_surface(mass)
    shells = deck_shells(tree, host) + [spine_shell(tree, host)] + flank_shells(tree, host) + cockpit(tree, host) + laser_pods(tree, host)
    mass.parent = host
    mass.matrix_parent_inverse = host.matrix_world.inverted()
    return mass, shells


# --- the tail ---------------------------------------------------------------------------------------------------------

def inner_y(link):
    """+1 or -1: the link's local y that faces the tail's concave side (world forward at the standing pose)."""
    return 1.0 if (link.matrix_world.to_3x3() @ Vector((0, 1, 0))).y > 0 else -1.0


def carapace(name, link, length, w, d, mat=P, arch=0.22, back=None):
    """A tail segment's armour (39: the big sculpted plates on the segments' outer faces; 40 TAIL SEGMENT DETAIL):
    a free cage of 4 x 4 in the link's frame, over its convex (outer) face and wrapping round its sides, arched
    across and swelling along; its ends tucked short of the bearings."""
    sy = -inner_y(link) if back is None else back
    xs = [-0.55 * w, -0.4 * w, 0.4 * w, 0.55 * w]
    zs = [0.2 * length, 0.42 * length, 0.66 * length, 0.86 * length]
    verts = []
    for zi, z in enumerate(zs):
        swell = 1.0 + (0.12 if zi in (1, 2) else 0.0)
        for xi, x in enumerate(xs):
            y = sy * (0.5 * d + 0.08 + (arch if xi in (1, 2) else 0.0)) * swell
            if xi in (0, 3):
                y = sy * (0.12 * d)
            verts.append([x * swell, y, z])
    faces = grid_cage(verts, 4, 4)
    faces = outward(faces, verts, (0, -sy * 2.0, 0.5 * length))
    creases = [(1, 5, 0.5), (5, 9, 0.5), (9, 13, 0.5), (2, 6, 0.5), (6, 10, 0.5), (10, 14, 0.5)]
    return BP.free_cage(name, verts, faces, link, mat=mat, thickness=0.09, creases=creases, to_host=Matrix.Identity(4), corners=[(0, 1.0), (3, 1.0), (12, 1.0), (15, 1.0)])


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
        # side cheeks: a stepped plate on each side of the segment, its back edge cut on a slant
        for s in (-1, 1):
            b[P2].prism(F((s * (0.5 * w + 0.03), 0, 0.5 * L), (s, 0, 0), (0, 0, 1)), [(-0.24, -0.38 * L), (0.26, -0.3 * L), (0.3, 0.3 * L), (-0.18, 0.4 * L)], 0.06, 0.02)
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

def shield(name, link, L, w, d, side_x, front=True, mat=P, length=(0.05, 1.02), width=1.7):
    """A leg's great shield (39: the MANTICORE and 07 plates; 40 FRONT and REAR VIEW): a free cage of 3 x 4 on
    the link's side `side_x` (its x, the pin axis's side facing the view), curved across and along, its lower
    end flared out over the foot."""
    xs = [-0.5, 0.0, 0.5]
    zs = [length[0] * L, 0.38 * L, 0.72 * L, length[1] * L]
    verts = []
    for zi, z in enumerate(zs):
        flare = 1.0 + 0.25 * zi / 3
        for xi, u in enumerate(xs):
            y = u * width * w * flare
            x = side_x * (0.5 * w + 0.1 + (0.12 if xi == 1 else 0.0) + 0.06 * zi)
            verts.append([x, y, z])
    faces = grid_cage(verts, 3, 4)
    faces = outward(faces, verts, (-side_x * 2.0, 0, 0.5 * L))
    creases = [(1, 4, 0.6), (4, 7, 0.6), (7, 10, 0.6)]
    return BP.free_cage(name, verts, faces, link, mat=mat, thickness=0.09, creases=creases, to_host=Matrix.Identity(4), corners=[(0, 1.0), (2, 1.0), (9, 1.0), (11, 1.0)])


def femur_cover(name, link, L, w, d, mat=P):
    """The femur's top plate: a 3 x 3 cage arched over the link's upper face (local -y or +y, whichever faces up)."""
    sy = 1.0 if (link.matrix_world.to_3x3() @ Vector((0, 1, 0))).z > 0 else -1.0
    xs = [-0.62 * w, 0.0, 0.62 * w]
    zs = [0.12 * L, 0.55 * L, 0.98 * L]
    verts = [[x, sy * (0.5 * d + 0.08 + (0.14 if x == 0 else 0.0)), z] for z in zs for x in xs]
    faces = outward(grid_cage(verts, 3, 3), verts, (0, -sy * 2, 0.5 * L))
    return BP.free_cage(name, verts, faces, link, mat=mat, thickness=0.08, to_host=Matrix.Identity(4), corners=[(0, 1.0), (2, 1.0), (6, 1.0), (8, 1.0)])


def leg_dress(tag, parts, front):
    """A leg's dress: the corner bearing's housing on the hull, drums at hip and knee, femur cover, the shield."""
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
    sgn = 1.0 if front else -1.0
    side = 1.0 if (tib.matrix_world.to_3x3() @ Vector((1, 0, 0))).y * sgn > 0 else -1.0
    out.append(shield(f"{tag}.shield", tib, Lt, tw, td, side, width=2.0 if front else 1.6))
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
