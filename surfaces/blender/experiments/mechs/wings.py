"""Deployable armoured wings, from WYVERN (images/35.webp) and its design prompt (batch3-design-prompts.md): two
enormous swept-back wings on dorsal rotary bearings behind the shoulders, each of overlapping curved armour
sections over internal spars, with recessed radiators, integrated nozzles, a missile housing beneath the root.

Who owns what. The joints are the kit's: bodyplan.folding_limb seats rotary_bearing, wing_knuckle and two wing_spar
parts on pivot sockets and writes a joint record on each hinge (wing_bearing, wing_spread, wing_fold), with the
poses stowed, mid and spread solved by brokkr_kitbash.aim. Everything else here is dress authored in WING
COORDINATES of the spar that carries it and parented to that spar, so it follows any pose:

    x  out along the spar from its root pin        y  the front face's normal        z  up, along the hinge pins

The fold pins stand aft of the spars, so the outer spar folds flat onto the inner one's aft face; dress on an aft
face keeps inside the gap that leaves (see wing()).

    wing(name, host, at, axis, side, ...)    the whole wing: the kit chain, then every part below
    section(b, tag, u0, u1, rows, ...)       one curved armour section: a minimal free cage (brokkr_kitbash.shell)
    radiator(b, shell, u, z, w, h)           a louvred radiator in a recess cut into a section
    structure(b, ...)                        WING INTERNAL STRUCTURE: ribs, pipes and elbows on the aft face
    nozzle(b, at, r, length)                 WING PROPULSION NOZZLE / LEG PROPULSION UNIT: a banded bell
    battery(b, at, cols, rows)               WING ROOT MISSILE BATTERY: a hooded housing of red-nosed missiles
    bearing_housing(b, r, depth)             WING ROTARY BEARING: the octagonal hooded housing round the bearing
    spar_cannon(b, at, length)               hero view: the long gun laid along the leading edge
    flap(b, u0, u1, z, drop)                 hero view: a stepped trailing-edge flap
    POSES, SEQUENCE                          the deployment diagram's three figures, and the order the joints move
"""
import math

import bpy
from mathutils import Matrix, Vector

import bodyplan
import hardpoint as H
import mechlib as M

F, T = M.frame_at, Matrix.Translation
RX = lambda deg: Matrix.Rotation(math.radians(deg), 4, "X")  # noqa: E731

# DEPLOYMENT SEQUENCE, 35.webp: (1) nothing shows past the shoulders: the wings lie swept aft and folded, edge on to
# the front; (2) squarish plates stand at shoulder height: swung out, still folded; (3) spread.
POSES = {"stowed": {"droop": 4.0, "sweep": 86.0, "fold": 172.0}, "mid": {"droop": 40.0, "sweep": 22.0, "fold": 172.0}, "spread": {"droop": 40.0, "sweep": 22.0, "fold": 0.0},
         "hero": {"droop": 28.0, "sweep": 10.0, "fold": 0.0}}      # the hero view draws the wings nearer level than the elevations do: the same joints, another pose
SEQUENCE = [("stowed", []), ("mid", ["bearing", "spread"]), ("spread", ["fold1"])]
CAGES = {}      # shell name: what brokkr_kitbash.shell reported of its cage, and its creased share


def lead(u):
    """The leading edge's height at u metres out from the root pin; trail() the trailing edge's."""
    return 1.0 - 0.05 * u


def trail(u):
    return -1.6 + 0.13 * u


def section(b, tag, u0, u1, rows, crease=(), mat="khaki", wall=0.05, bevel=0.012, levels=3):
    """One curved armour section as a free cage of 2 vertices a row: rows are (z at u0, z at u1, y) from the
    leading side down; the section is straight along the span (one cage edge end to end) and curved across the
    chord by its rows' y. `crease` names rows whose spanwise edge is a hard line (a leading-edge chamfer). The four
    outline corners are pinned; the rim is creased (the shell's default), every other edge is free. No poles: a
    rim vertex has two or three edges. Returns the shell object."""
    verts = [p for z0, z1, y in rows for p in ([u0, y, z0], [u1, y, z1])]
    n = len(rows)
    faces = [[2 * r, 2 * r + 1, 2 * r + 3, 2 * r + 2] for r in range(n - 1)]
    sheet = {"verts": verts, "faces": faces, "creases": [[2 * r, 2 * r + 1, 1.0] for r in crease], "corners": [[i, 1.0] for i in (0, 1, 2 * n - 2, 2 * n - 1)], "poles": [], "rim": 0}
    name = f"{b.name}.{tag}"
    obj = M.shell_action(name, sheet, b, mat, thickness=wall, levels=levels, bevel=bevel)
    edges = 2 * (n - 1) + n
    CAGES[name] = {"verts": len(verts), "faces": len(faces), "edges": edges, "creased_inside": len(crease), "rim_edges": 2 * (n - 1) + 2, "poles": 0}
    return obj


def surface_y(obj, b, u, z):
    """Where the line through (u, ., z) of the Build's coordinates meets a shell's built face: the y there."""
    M.update()
    to_world = obj.parent.matrix_world @ Matrix(b.to_host) if obj.parent else Matrix(b.to_host)
    inv = obj.matrix_world.inverted()
    o, d = inv @ (to_world @ Vector((u, 3.0, z))), (inv.to_3x3() @ (to_world.to_3x3() @ Vector((0, -1, 0)))).normalized()
    hit, loc, _, _ = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).ray_cast(o, d)
    if not hit:
        raise SystemExit(f"surface_y: nothing of {obj.name} at u {u}, z {z}")
    return (to_world.inverted() @ (obj.matrix_world @ loc)).y


def radiator(b, shell, u, z, w, h, slats=7, depth=0.045):
    """A recessed radiator surface: a box recess cut into a section (brokkr_kitbash.cut_many), slanted louvres on
    its floor. Design prompt: 'recessed radiator surfaces'; the sheet shows dark slatted windows on the wings."""
    name = f"{shell.name}.rad{int(u * 10)}"
    M.cuts_action(shell.name, [{"name": name, "part": "box", "params": f"width={w:.4g}; height={h:.4g}; depth={depth:.4g}; lift=0.08", "origin": [u, 3.0, z], "direction": [0, -1, 0], "up": [0, 0, 1]}])
    y = surface_y(shell, b, u, z + 0.5 * h + 0.06)
    H.louvres(b["gunmetal:radiator"], F((u, y - depth - 0.02, z), (0, 1, 0), (0, 0, 1)), w - 0.03, h - 0.03, slats, depth=0.05, frame=0.03, slant=28.0)


def nozzle(b, at, r=0.24, length=1.3, bands=4, mat="gunmetal:nozzle"):
    """WING PROPULSION NOZZLE and LEG PROPULSION UNIT insets: a plain turned bell, a little wider at the mouth, its
    skin broken by shallow bands and a thick lip, the bore dark. at: z is the way the exhaust goes, the origin the
    bell's closed end."""
    prof = [(0.7 * r, 0.0), (0.92 * r, 0.06 * length)]
    for k in range(bands):
        z0, z1 = length * (0.1 + 0.62 * k / bands), length * (0.1 + 0.62 * (k + 1) / bands)
        rr = r * (0.92 + 0.07 * (k + 1) / bands)
        prof += [(rr, z0), (rr, z1 - 0.012), (rr - 0.012, z1 - 0.012), (rr - 0.012, z1)]
    prof += [(1.02 * r, 0.74 * length), (1.1 * r, 0.76 * length), (1.1 * r, length), (0.94 * r, length), (0.9 * r, 0.35 * length), (0, 0.3 * length)]
    b[mat].lathe(at, prof, 40)
    for k in range(8):       # the mouth's petals' seams
        a = 2 * math.pi * k / 8
        b[mat].box(at @ Matrix.Rotation(a, 4, "Z") @ T((1.1 * r, 0, 0.88 * length)), (0.012, 0.03, 0.2 * length))
    return b


def battery(b, at, cols=3, rows=3, pitch=0.3, r=0.11, depth=0.85, hood=0.3):
    """WING ROOT MISSILE BATTERY inset, placed as the design prompt says, in a protected housing beneath the wing
    root: a rounded frame round cols x rows red-nosed missiles set deep, a hood over it, cheek plates, a keel. at:
    the face's centre, z out of the mouths, y up."""
    w, h = (cols - 1) * pitch + 2 * r + 0.24, (rows - 1) * pitch + 2 * r + 0.24
    H.tube_grid(b, at, cols, rows, pitch, r, depth, block=(w, h), lip=0.1, nose="warhead", mat="gunmetal:rack", round_block=0.1, recess=0.12)
    k = b["khaki:housing"]
    k.hull([list(at @ Vector(p)) for p in ((-0.5 * w - 0.1, 0.5 * h + 0.02, hood), (0.5 * w + 0.1, 0.5 * h + 0.02, hood), (-0.5 * w - 0.1, 0.5 * h + 0.16, 0.5 * hood), (0.5 * w + 0.1, 0.5 * h + 0.16, 0.5 * hood),
                                           (-0.5 * w - 0.1, 0.5 * h + 0.02, -depth), (0.5 * w + 0.1, 0.5 * h + 0.02, -depth), (-0.5 * w - 0.1, 0.5 * h + 0.2, -depth), (0.5 * w + 0.1, 0.5 * h + 0.2, -depth))])
    for s in (-1, 1):
        k.hull([list(at @ Vector(p)) for p in ((s * (0.5 * w + 0.02), 0.5 * h + 0.02, 0.6 * hood), (s * (0.5 * w + 0.02), -0.5 * h, 0.08), (s * (0.5 * w + 0.14), 0.5 * h + 0.02, 0.3 * hood), (s * (0.5 * w + 0.14), -0.5 * h, 0.0),
                                               (s * (0.5 * w + 0.02), 0.5 * h + 0.02, -depth), (s * (0.5 * w + 0.02), -0.5 * h, -depth), (s * (0.5 * w + 0.14), 0.5 * h + 0.02, -depth), (s * (0.5 * w + 0.14), -0.5 * h, -depth))])
    k.hull([list(at @ Vector(p)) for p in ((-0.5 * w, -0.5 * h - 0.02, 0.04), (0.5 * w, -0.5 * h - 0.02, 0.04), (-0.4 * w, -0.5 * h - 0.14, -0.1), (0.4 * w, -0.5 * h - 0.14, -0.1),
                                           (-0.5 * w, -0.5 * h - 0.02, -depth), (0.5 * w, -0.5 * h - 0.02, -depth), (-0.4 * w, -0.5 * h - 0.14, -depth), (0.4 * w, -0.5 * h - 0.14, -depth))])
    b["gunmetal:rack"].box(at @ T((0, 0, -depth - 0.06)), (w + 0.2, h + 0.3, 0.12))
    return w, h


def bearing_housing(b, r=0.5, depth=0.3, length=1.25, mat="khaki:housing"):
    """WING ROTARY BEARING inset: an octagonal armoured housing round the bearing, open at the end away from the
    race, with the bearing's stepped rings and hub deep inside and a heavy bolted rim. Authored in the kit bearing's
    own frame (z along the race's axis, the seat at z = 0): the housing runs from z = depth - length to depth."""
    R = 1.42 * r
    z0 = depth - length
    solid, cut = M.Geo(), M.Geo()
    octa = [(R * math.cos(math.radians(22.5 + 45 * k)), R * math.sin(math.radians(22.5 + 45 * k))) for k in range(8)]
    solid.prism(T((0, 0, z0)), octa, length, 0.0)
    cut.cylinder(T((0, 0, z0 + 0.5 * length - 0.2)), 1.0 * r, length, 40)
    H.drilled(b[mat], solid, cut)
    rim = [(q[0] * 1.07, q[1] * 1.07) for q in octa]
    solid, cut = M.Geo(), M.Geo()
    solid.prism(T((0, 0, z0 - 0.06)), rim, 0.2, 0.03)
    cut.cylinder(T((0, 0, z0)), 1.06 * r, 1.0, 40)
    H.drilled(b[mat], solid, cut)
    g = b["gunmetal:race"]
    inside = T((0, 0, z0 + 0.62 * length)) @ RX(180)          # looking in from the open end
    g.lathe(inside, [(1.0 * r, 0), (1.0 * r, 0.1), (0.84 * r, 0.1), (0.84 * r, 0.2), (0.66 * r, 0.2), (0.66 * r, 0.12), (0.5 * r, 0.12), (0.5 * r, 0.3), (0.3 * r, 0.3), (0.3 * r, 0.22), (0, 0.22)], 40)
    b["machine:race"].bolts(inside @ T((0, 0, 0.2)), 0.75 * r, 10, 0.05 * r)
    for k in range(6):       # vanes between the rings
        a = 2 * math.pi * k / 6
        g.box(inside @ Matrix.Rotation(a, 4, "Z") @ T((0.75 * r, 0, 0.3)), (0.5 * r, 0.03, 0.22))
    b["machine:race"].bolts(T((0, 0, z0 - 0.06)) @ RX(180), 1.26 * r, 8, 0.06 * r, start=math.pi / 8)
    return b


def spar_cannon(b, at, length=4.2, r=0.13):
    """Hero view: the long gun laid along the wing's leading edge, muzzle at the tip: a breech block, a jacketed
    barrel in two steps, a slotted muzzle. at: z along the bore, the origin at the breech's rear."""
    g = b["gunmetal:gun"]
    g.box(at @ T((0, 0, 0.3)), (2.6 * r, 2.8 * r, 0.6))
    H.barrel(g, at @ T((0, 0, 0.6)), [(0.0, 1.25 * r), (0.34 * length, 1.25 * r), (0.35 * length, 1.05 * r), (0.52 * length, 1.05 * r), (0.53 * length, r), (0.86 * length, r), (0.87 * length, 1.3 * r), (length, 1.3 * r)], 0.6 * r,
             depth=0.3 * length, lip=0.02)
    for z in (0.12, 0.3, 0.46):
        b["machine:gun"].lathe(at @ T((0, 0, 0.6 + z * length)), [(1.38 * r, 0), (1.38 * r, 0.05), (1.25 * r, 0.05)], 24)
    for k in range(3):       # the muzzle's slots
        a = 2 * math.pi * k / 3
        g.box(at @ Matrix.Rotation(a, 4, "Z") @ T((1.3 * r, 0, 0.6 + 0.93 * length)), (0.03, 0.4 * r, 0.1 * length))
    return b


def flap(b, u0, u1, z, drop=0.42, y=(0.08, 0.24), mat="khaki:flap"):
    """A trailing-edge flap: a wedge plate hung under the trailing edge from u0 to u1, its lower corners clipped.
    z: the trailing edge's height at (u0, u1)."""
    c = 0.12
    pts = []
    for u, zt, clip in ((u0, z[0], c), (u1, z[1], c)):
        s = 1 if u == u0 else -1
        pts += [(u, y[0], zt + 0.12), (u, y[1], zt + 0.12), (u, y[0], zt - drop + clip), (u, y[1] - 0.04, zt - drop + clip), (u + s * clip, y[0], zt - drop), (u + s * clip, y[1] - 0.06, zt - drop)]
    b[mat].hull(pts)
    return b


def structure(b, u0, u1, zs, y, pipes=3, ribs=4, depth=0.14, chord=(-2.2, 0.9)):
    """WING INTERNAL STRUCTURE inset: on the aft face, chordwise ribs with flanges, spanwise pipes of two gauges
    carried through them in clamps, an elbow where a pipe turns down a rib. u0..u1: the span it covers; zs: the
    pipes' heights; y: the aft face it stands on (the ribs run aft of it by `depth`)."""
    g, s = b["gunmetal:ribs"], b["machine:pipes"]
    for k in range(ribs):
        u = u0 + (u1 - u0) * (k + 0.5) / ribs
        g.box(T((u, y - 0.5 * depth, 0.5 * (chord[0] + chord[1]))), (0.035, depth, chord[1] - chord[0]))
        g.box(T((u, y - depth, 0.5 * (chord[0] + chord[1]))), (0.14, 0.025, chord[1] - chord[0]))
    for j, z in enumerate(zs[:pipes]):
        r = 0.045 if j % 2 == 0 else 0.03
        yy = y - depth - r - 0.012
        s.rod((u0, yy, z), (u1 - 0.25 * (j % 2), yy, z), r, 12)
        if j % 2:            # the thinner pipe turns down the last rib
            ue = u1 - 0.25
            s.rod((ue, yy, z + 0.0), (ue, yy, z - 0.5), r, 12)
            s.rod((ue - 0.03, yy, z), (ue + 0.03, yy, z), 1.35 * r, 12)
        for k in range(ribs):
            u = u0 + (u1 - u0) * (k + 0.5) / ribs
            if u < u1 - 0.3 or j % 2 == 0:
                s.rod((u - 0.05, yy, z), (u + 0.05, yy, z), 1.4 * r, 12)
    return b


def wing(name, host, at, axis, side, poses=POSES, rest="spread", inner=3.8, outer=3.8, r=0.5, dress=True):
    """One WYVERN wing. host, at, axis: what the dorsal bearing is bolted to, its seat and the way its race faces
    (aft and down), in the world; side 1 the mech's right. Returns bodyplan.folding_limb's dict plus "shells".

    The stack across the wing, front to aft, in metres from the inner spar's centre plane, which is what lets it
    fold: the inner sections' faces at +0.2 to +0.5; the inner spar -0.15 to +0.15; pipes to -0.32; the fold pin at
    -0.254; folded, the outer spar lies at -0.38 to -0.64 with its own pipes toward the inner one's, and the outer
    sections face aft beyond it. Below the spars (z under -0.8) the nozzles hang in the gap, the inner wing's at
    y = 0 and the outer's one where it folds between them; the missile housing hangs under the trailing edge,
    below everything that folds."""
    limb = bodyplan.folding_limb(name, host, at, axis, side, poses, rest=rest, r=r, depth=0.3, pin_r=0.16, hinge_r=0.08, reach=0.75, drop=0.35, knuckle_w=1.5,
                                 spars=((inner, 1.4, 0.3), (outer, 1.0, 0.26)))
    limb["shells"] = []
    if not dress:
        return limb
    s0, s1 = limb["spars"]
    f0, f1 = limb["frames"]
    # the bearing's housing, on the bearing
    hb = M.Build(f"{name}.Housing", limb["bearing"], None)
    bearing_housing(hb, r=r, depth=0.3)
    hb.done()
    # the inner panel: two overlapping curved sections (three a panel: a proud leading-edge strip, the upper face, the lower face lapped under it)
    b = M.Build(f"{name}.Inner", s0, f0)
    A = section(b, "upper", 0.1, inner - 0.04, [(lead(0.1), lead(inner), 0.2), (lead(0.1) - 0.3, lead(inner) - 0.3, 0.52), (-0.36, -0.38, 0.46)], crease=(1,))
    section(b, "lead", 0.04, inner - 0.02, [(lead(0.04) + 0.05, lead(inner) + 0.05, 0.26), (lead(0.04) - 0.1, lead(inner) - 0.1, 0.62), (lead(0.04) - 0.42, lead(inner) - 0.4, 0.57)], crease=(1,), wall=0.045)
    B = section(b, "lower", 0.22, inner - 0.1, [(-0.22, -0.26, 0.34), (-0.9, -0.7, 0.44), (trail(0.22), trail(inner), 0.24)])
    radiator(b, A, 0.55 * inner, 0.12, 1.7, 0.42)
    structure(b, 0.25, inner - 0.2, (0.4, 0.05, -0.4), -0.15, chord=(-0.66, 0.66))
    for u in (inner - 1.05, inner - 0.4):
        nozzle(b, F((u, 0.0, -0.62), (0, -0.12, -1), (0, 1, 0)), r=0.2, length=0.9)
        b["gunmetal:ribs"].box(T((u, 0.12, -0.76)), (0.5, 0.2, 0.2))
    for u in (0.3, 1.5, inner - 0.08):        # ribs down to the trailing edge, clear of the nozzles
        b["gunmetal:ribs"].box(T((u, 0.05, 0.5 * (trail(u) - 0.7) + 0.05)), (0.05, 0.3, abs(trail(u) + 0.7) - 0.1))
    flap(b, 1.7, inner - 0.12, (trail(1.7), trail(inner - 0.12)))
    # the missile housing beneath the root, on struts from the spar
    battery(b, F((0.82, 0.5, trail(0.8) - 0.56), (0, 1, 0), (0, 0, 1)), pitch=0.26, r=0.095)
    for u in (0.4, 1.25):
        b["gunmetal:ribs"].box(T((u, -0.0, trail(u) - 0.05)), (0.1, 0.24, 0.5))
    # the gun along the leading edge, on two saddles
    gun_z = lead(0.3) + 0.36
    spar_cannon(b, F((0.25, 0.08, gun_z), (1, 0, -0.10), (0, 0, 1)), length=inner + 0.45 * outer)
    for u in (0.5, 0.7 * inner):
        b["gunmetal:gun"].box(T((u, 0.08, lead(u) + 0.12)), (0.3, 0.26, 0.3))
    limb["inner"] = b.done()
    # the outer panel
    b = M.Build(f"{name}.Outer", s1, f1)
    g = lambda u: inner + u    # noqa: E731  the outer spar's u, counted from the root
    C = section(b, "upper", 0.04, outer, [(lead(g(0.04)), lead(g(outer)), 0.2), (lead(g(0.04)) - 0.3, lead(g(outer)) - 0.28, 0.5), (-0.36, -0.32, 0.44)], crease=(1,))
    section(b, "lead", 0.02, outer + 0.03, [(lead(g(0.02)) + 0.05, lead(g(outer)) + 0.05, 0.26), (lead(g(0.02)) - 0.1, lead(g(outer)) - 0.08, 0.6), (lead(g(0.02)) - 0.4, lead(g(outer)) - 0.3, 0.55)], crease=(1,), wall=0.045)
    D = section(b, "lower", 0.1, outer - 0.3, [(-0.24, -0.22, 0.33), (-0.6, -0.4, 0.41), (trail(g(0.1)), trail(g(outer - 0.3)), 0.24)])
    radiator(b, C, 0.42 * outer, 0.08, 1.3, 0.32, slats=5)
    structure(b, 0.2, outer - 0.2, (0.25, -0.15), -0.13, pipes=2, ribs=3, depth=0.1, chord=(-0.45, 0.45))
    nozzle(b, F((1.25, 0.0, -0.5), (0, -0.12, -1), (0, 1, 0)), r=0.17, length=0.75)
    b["gunmetal:ribs"].box(T((1.25, 0.12, -0.56)), (0.45, 0.2, 0.12))
    for u in (0.25, outer - 0.5):
        b["gunmetal:ribs"].box(T((u, 0.05, 0.5 * (trail(g(u)) - 0.5) + 0.02)), (0.05, 0.3, max(abs(trail(g(u)) + 0.5) - 0.05, 0.05)))
    flap(b, 0.15, 1.5, (trail(g(0.15)), trail(g(1.5))), drop=0.36)
    flap(b, 1.6, outer - 0.34, (trail(g(1.6)), trail(g(outer - 0.34))), drop=0.3)
    limb["outer"] = b.done()
    # the tail number on the outer upper section, as the hero view has it
    y = surface_y(C, b, 2.7, 0.12)
    m = f1 @ F((2.7, y + 0.004, 0.12), (0, 1, 0), (0, 0, 1))
    if f1.determinant() < 0:
        m = m @ Matrix.Diagonal((-1, 1, 1, 1))
    M.stencil_text(f"{name}.Number", s1, m, "03", 0.44).data.extrude = 0.03
    limb["shells"] = [A, B, C, D]
    return limb
