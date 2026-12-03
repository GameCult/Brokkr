"""MANTICORE, pass 3: the hull, the three forward pods, the leg shields and the tail's plates as HARD plates, each
authored by its faces (the method of nibu/fable-bastion-2's bastion_form and nibu/fable-paladin-3's paladin_hard),
with stepped, bolted detail panels on top. Runs inside Blender; manticore.py calls it.

Pass 2 built these as minimal free cages subdivided soft, and at figure scale they read as a few smooth panels
where sheet 39 draws dense, chamfered, layered plating. Nothing of that is kept. Every plate here is a convex,
flat-faced solid (massing.hard) with chamfered edges: a slab drawn by its outline on its outer face (massing.
slab_points) or a block given by its corners. Which plates are hard and which soft is manticore_form.KINDS: on this
mech none is soft, since 39 draws every plate chamfered and flat-faced; its round forms are turned machinery.

The deck and flanks are laid on a hard core (core) by `tile`: the core's surface is found under a plate's four
corners, the plate's face is fitted flat through those points and lifted proud of the highest, so a plate follows
the hull wherever it stands and steps from its neighbours by its lift (manticore_form.DECK, FLANK, REAR). Each
plate then takes a raised, bolted inner panel on its face (massing.clad). Numbers are manticore_form's; they are
read off sheet 39 by hand under a grid (and 40's insets for detail), not fitted.

Tools here, each used by more than one part:
  hard(name, world_points, host, ...)      massing.hard on world points, parented to a kit part, reported in HARD,
                                           optionally clad with bolted panels on the facets facing `out`
  slab(name, at, normal, outline, ...)     a slab plate by its outer face's outline (massing.slab_points), via hard
  tile(name, tree, host, corners, ...)     a slab laid on the core under four corners (rays along `axis`)
  ring_blocks(prefix, outer, inner, ...)   a ring of hard blocks between two loops: an aperture's frame, a collar
  octagon(cx, y, top, bot, hw, ...)        an octagonal section, as manticore_body names its corners

Parts: core, laser_pod, cockpit, deck, collar, shield, tail_plates, laser_glow.
"""
import math

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

import massing as MS
import mechlib as M
import manticore_form as MF

P, P2, CORE = "khaki", "olive", "gunmetal"
F, T = M.frame_at, Matrix.Translation
HARD = {}          # every hard plate: kind, corners, facets, panels
COUNT = {"plates": 0, "panels": 0, "skipped": []}


# --- tools ----------------------------------------------------------------------------------------------------------

def to_local(host, pts):
    inv = host.matrix_world.inverted() if host is not None else Matrix.Identity(4)
    return [inv @ Vector(p) for p in pts]


def hard(name, pts, host, mat=P, bevel=0.025, out=None, clad=True, seed=0, min_area=0.18, inset=0.075, lifts=(0.03, 0.05), split=0.7):
    """massing.hard on world points (at the standing pose), its mesh in `host`'s frame. `out` (a world direction):
    the facets facing it within 45 degrees take raised, bolted inner panels (massing.clad), split in two at uneven
    shares where they are large. Returns the plate."""
    obj = MS.hard(name, to_local(host, pts), host, mat, bevel=bevel)
    made = 0
    if clad and out is not None:
        o = (host.matrix_world.inverted().to_3x3() @ Vector(out)).normalized() if host is not None else Vector(out).normalized()
        g, bolts = M.Geo(), M.Geo()
        made = MS.clad(obj, g, keep=lambda n, c: n.normalized().dot(o) > 0.7, min_area=min_area, lifts=lifts, inset=inset, gap=0.04, split=split, seed=seed, bolts=bolts)
        if made:
            bolts.to_object(name + ".bolts", "gunmetal", host)
            pnl = g.to_object(name + ".panels", P2 if mat == P else P, host, 1.0)
            mod = pnl.modifiers.new("Bevel", "BEVEL")
            mod.width, mod.segments, mod.limit_method, mod.angle_limit = 0.01, 1, "ANGLE", math.radians(20)
            for p in pnl.data.polygons:
                p.use_smooth = False
    HARD[name] = {"kind": "hard", "corners": len(obj.data.vertices), "facets": len(obj.data.polygons), "panels": made}
    COUNT["plates"] += 1
    COUNT["panels"] += made
    return obj


def slab(name, at, normal, outline, thick, host, up=(0, 0, 1), right=None, mat=P, taper=0.04, back=1.0, **kw):
    """A slab plate: `outline` [(a, b)] on its outer face, the plane through `at` facing `normal`."""
    pts = MS.slab_points(at, normal, outline, thick, taper=taper, up=up, right=right, back=back)
    return hard(name, pts, host, mat, out=normal, **kw)


def chamfered(quad, c):
    """A convex outline's corners cut by c: each corner becomes two points c along its edges."""
    out = []
    n = len(quad)
    for i in range(n):
        u, v, w = Vector(quad[i - 1]), Vector(quad[i]), Vector(quad[(i + 1) % n])
        k = min(c, 0.3 * (u - v).length, 0.3 * (w - v).length)
        out += [tuple(v + (u - v).normalized() * k), tuple(v + (w - v).normalized() * k)]
    return out


def octagon(cx, y, top, bot, hw, ct=0.17, cb=0.13, rake=0.0):
    """An octagonal section at station y (manticore_body.octagon's order: top left, top right, right shoulder, the
    right side's foot, bottom right, bottom left, the left side's foot, the left shoulder), the top carried `rake`
    forward of the bottom."""
    def at(x, z):
        return Vector((cx + x, y + rake * (z - bot) / max(top - bot, 1e-6), z))
    return [at(-hw + ct, top), at(hw - ct, top), at(hw, top - ct), at(hw, bot + cb), at(hw - cb, bot), at(-hw + cb, bot), at(-hw, bot + cb), at(-hw, top - ct)]


def ring_blocks(prefix, outer, inner, host, mat=P2, bevel=0.02, out=None):
    """A frame of hard blocks round an opening: block j stands between outer loop edge j and inner loop edge j, each
    loop given at its front and its back ([front points], [back points]). Returns the blocks."""
    (of, ob), (inf, inb) = outer, inner
    n = len(of)
    made = []
    for j in range(n):
        k = (j + 1) % n
        pts = [of[j], of[k], inf[j], inf[k], ob[j], ob[k], inb[j], inb[k]]
        made.append(hard(f"{prefix}{j}", pts, host, mat, bevel=bevel, out=out, clad=False))
    return made


def surface_tree(obj):
    """A BVH of a hard object's own faces in the world (before its bevel)."""
    mw = obj.matrix_world
    verts = [mw @ v.co for v in obj.data.vertices]
    return BVHTree.FromPolygons(verts, [list(p.vertices) for p in obj.data.polygons])


def tile(name, tree, host, corners, axis, lift, up, out, mat=P, seed=0, chamfer=0.05, depth=0.16, right=None):
    """A slab plate laid on the core: `corners` are four points across the plate's footprint (world, any order
    round it) which rays along `axis` carry onto the core's surface; the plate's face is the plane fitted through
    those hits (and the footprint's middle), facing `out`, lifted `lift` proud of the highest hit. Its outline is
    the hits seen on that plane, corners chamfered. A footprint off the core is skipped and reported."""
    axis = Vector(axis).normalized()
    hits = []
    for p in list(corners) + [sum((Vector(c) for c in corners), Vector()) / len(corners)]:
        h = tree.ray_cast(Vector(p) - axis * 8.0, axis)
        if h[0] is None:
            COUNT["skipped"].append(name)
            return None
        hits.append(h[0])
    A = np.array([tuple(h) for h in hits])
    c = A.mean(0)
    n = Vector(np.linalg.svd(A - c)[2][-1])
    if n.dot(Vector(out)) < 0:
        n = -n
    d = max(n.dot(h) for h in hits) + lift
    at = Vector(c) + n * (d - n.dot(Vector(c)))
    a, b, _ = MS.plane_basis(n, up, right)
    flat = [((h - at).dot(a), (h - at).dot(b)) for h in [h + n * (d - n.dot(h)) for h in hits[:4]]]
    return slab(name, at, n, chamfered(flat, chamfer), lift + depth, host, up=up, right=right, mat=mat, taper=0.035, bevel=0.018, seed=seed)


def half_width(y):
    """The core's half width, shoulder, top and belly at station y (manticore_form.HULL, linear between stations)."""
    H = MF.HULL
    y = min(max(y, H[0][0]), H[-1][0])
    for (y0, *a), (y1, *b) in zip(H, H[1:]):
        if y0 <= y <= y1:
            t = (y - y0) / (y1 - y0)
            return [u + (v - u) * t for u, v in zip(a, b)]
    return list(H[-1][1:])


# --- the hull ---------------------------------------------------------------------------------------------------------

def core(host):
    """The hull's core (39: the dark structure the plates stand on, showing between them as panel lines): a hard
    solid through manticore_form.HULL's sections, each section's top, shoulder, side foot and belly corners."""
    pts = []
    for y, w, top, sh, bot in MF.HULL:
        for x, z in ((0.55 * w, top), (w, sh), (0.92 * w, bot + 0.25), (0.5 * w, bot)):
            pts += [(x, y, z), (-x, y, z)]
    return hard("Hull.core", pts, host, CORE, bevel=0.0, clad=False)


def deck(core_obj, host):
    """39's deck, flanks and rear face: dense, chamfered, layered plating (manticore_form.DECK, FLANK, REAR) laid on
    the core by `tile`, each plate clad with a bolted inner panel. Returns the plates."""
    tree = surface_tree(core_obj)
    made, seed = [], 0
    g = MF.GAP / 2
    py = MF.FRAME["ty"]
    for tag, f0, f1, mirror, rows in MF.DECK:
        for s in ((1, -1) if mirror else (1,)):
            for k, (y0, y1, lift) in enumerate(rows):
                y0, y1 = y0 + g, y1 - g
                w0, w1 = half_width(y0)[0], half_width(y1)[0]
                corners = [(s * (f0 * w0 + g), y0, 0), (s * (f1 * w0 - g), y0, 0), (s * (f1 * w1 - g), y1, 0), (s * (f0 * w1 + g), y1, 0)]
                mx, my = sum(c[0] for c in corners) / 4, sum(c[1] for c in corners) / 4
                if math.hypot(mx, my - py) < MF.PIVOT_CLEAR:
                    continue
                seed += 1
                o = tile(f"Deck.{tag}{k}.{'R' if s > 0 else 'L'}", tree, host, corners, (0, 0, -1), lift, (0, 1, 0), (0, 0, 1), mat=P if (k + seed) % 3 else P2, seed=seed)
                made += [o] if o else []
    for tag, t0, t1, rows in MF.FLANK:
        for s in (1, -1):
            for k, (y0, y1, lift) in enumerate(rows):
                y0, y1 = y0 + g, y1 - g
                c = []
                for y, t in ((y0, t0), (y1, t0), (y1, t1), (y0, t1)):
                    w, top, sh, bot = half_width(y)
                    c.append((s * 3.0, y, (bot + 0.25) + t * (sh - bot - 0.25)))
                seed += 1
                o = tile(f"Flank.{tag}{k}.{'R' if s > 0 else 'L'}", tree, host, c, (-s, 0, 0), lift, (0, 0, 1), (s, 0, 0), mat=P if k % 2 else P2, seed=seed)
                made += [o] if o else []
    y, w, top, sh, bot = MF.HULL[0]
    for tag, x0, x1, z0, z1, lift in MF.REAR:
        for s in (1, -1):
            c = [(s * x0 * w, y - 2.0, bot + z0 * (top - bot)), (s * x1 * w, y - 2.0, bot + z0 * (top - bot)), (s * x1 * w, y - 2.0, bot + z1 * (top - bot)), (s * x0 * w, y - 2.0, bot + z1 * (top - bot))]
            seed += 1
            o = tile(f"Rear.{tag}.{'R' if s > 0 else 'L'}", tree, host, c, (0, 1, 0), lift, (0, 0, 1), (0, -1, 0), seed=seed)
            made += [o] if o else []
    return made


def collar(host):
    """The reinforced rear pivot's collar (39: the heavy housing the tail rises out of; the prompt: recoil carried
    through the dorsal structure into the hull): eight hard blocks round the tail's coxa, an octagonal ring whose
    top slopes down and out to the deck, each block clad."""
    c = MF.COLLAR
    ty = MF.FRAME["ty"]
    loops = {}
    for key, r, z in (("of", c["r_out"], c["z_top"] - 0.12), ("ob", c["r_out"] + 0.12, c["z_foot"]), ("if", c["r_in"], c["z_top"]), ("ib", c["r_in"], c["z_foot"])):
        loops[key] = [Vector((r * math.cos(math.radians(45 * k + 22.5)), ty + r * math.sin(math.radians(45 * k + 22.5)), z)) for k in range(8)]
    made = []
    for j in range(8):
        k = (j + 1) % 8
        mid = (loops["of"][j] + loops["of"][k]) / 2 - Vector((0, ty, 0))
        pts = [loops["of"][j], loops["of"][k], loops["if"][j], loops["if"][k], loops["ob"][j], loops["ob"][k], loops["ib"][j], loops["ib"][k]]
        made.append(hard(f"Pivot.collar{j}", pts, host, P2 if j % 2 else P, bevel=0.03, out=(mid.x, mid.y, 1.2), min_area=0.08, inset=0.06, seed=40 + j))
    return made


def laser_pod(side, host):
    """A forward laser pod (39 hero: an outer pod either side of the cockpit, its front a thick octagonal armoured
    frame round a deep aperture with the laser's lens far inside; 40 FORWARD LASER EMITTERS): a hard octagonal body
    along the deck, clad on its top and sides; the frame as eight hard blocks between the pod's front octagon and
    the aperture's (manticore_form.APERTURE_IN), FRAME_D deep, raked forward at the top as a hood; a dark wall at
    the aperture's back; a hood plate over the front of the top, overhanging the frame; a louvred vent box on the
    top's rear (39: the dark slatted box where the pod meets the deck). Returns the objects."""
    cx = side * MF.POD_X
    tag = "R" if side > 0 else "L"
    rings = MF.POD_RINGS
    yf, hwf, topf, botf = rings[-1]
    yb = yf - MF.FRAME_D
    y2, hw2, top2, bot2 = rings[-2]
    t = (yb - rings[1][0]) / (y2 - rings[1][0])
    mid = [a + (b - a) * t for a, b in zip(rings[1][1:], rings[-2][1:])]
    made = []
    body = [p for y, hw, top, bot in (rings[0], rings[1]) for p in octagon(cx, y, top, bot, hw)] + octagon(cx, yb, mid[1], mid[2], mid[0])
    made.append(hard(f"Pod{tag}.body", body, host, P, bevel=0.035, out=(0, 0, 1), seed=11 if side > 0 else 12))
    zc = 0.5 * (topf + botf) + MF.APERTURE[2]
    ah, av, ct, cb = MF.APERTURE_IN
    outer = (octagon(cx, yf, topf, botf, hwf, rake=MF.POD_RAKE), octagon(cx, yb, mid[1], mid[2], mid[0]))
    inner = (octagon(cx, yf, zc + av, zc - av, ah, ct, cb, rake=MF.POD_RAKE * 0.6), octagon(cx, yb, zc + av, zc - av, ah, ct, cb))
    made += ring_blocks(f"Pod{tag}.rim", outer, inner, host, P2, bevel=0.025)
    wall = [p + Vector((0, d, 0)) for p in inner[1] for d in (-0.06, 0.03)]
    made.append(hard(f"Pod{tag}.wall", wall, host, CORE, bevel=0.0, clad=False))
    # the hood: a plate over the top's front, its face along the top's slope, overhanging the raked frame
    ya, za = rings[1][0] + 0.25, rings[1][2]
    yh, zh = yf + MF.POD_RAKE + 0.1, topf
    n = Vector((0, -(zh - za), yh - ya)).normalized()
    if n.z < 0:
        n = -n
    at = Vector((cx, 0.5 * (ya + yh), 0.5 * (za + zh))) + n * 0.08
    L = (Vector((0, yh, zh)) - Vector((0, ya, za))).length
    made.append(slab(f"Pod{tag}.hood", at, n, chamfered([(-hwf + 0.12, -L / 2), (hwf - 0.12, -L / 2), (hwf - 0.04, L / 2), (-hwf + 0.04, L / 2)], 0.1), 0.2, host,
                     up=(0, 1, 0), right=(1, 0, 0), mat=P, seed=13 if side > 0 else 14))
    # the vent box on the top's rear
    y0, y1 = rings[0][0] + 0.12, rings[1][0] - 0.05
    zt = rings[0][2] + 0.02
    hw = rings[0][1] - 0.16
    box = [(cx + sx * hw, y, z) for sx in (-1, 1) for y in (y0, y1) for z in (zt - 0.2, zt + 0.2)]
    made.append(hard(f"Pod{tag}.vent", box, host, P2, bevel=0.03, clad=False))
    b = M.Build(f"Pod{tag}.vent.slats", host, host.matrix_world.inverted())
    b[CORE].box(T((cx, 0.5 * (y0 + y1), zt + 0.19)), (2 * hw - 0.14, y1 - y0 - 0.14, 0.03))
    for k in range(6):
        y = y0 + 0.14 + (y1 - y0 - 0.28) * k / 5
        b["machine"].box(T((cx, y, zt + 0.22)) @ Matrix.Rotation(math.radians(35), 4, "X"), (2 * hw - 0.18, 0.025, 0.09))
    made += b.done()
    return made


def cockpit(host):
    """The centre pod and its deeply recessed cockpit (39 hero: the narrow middle pod, the windscreen slanted back
    under a visor, a stepped nose below; 40 COCKPIT (RECESSED): the glazing's frame and the mullion): two hard
    blocks, the canopy (manticore_form.COCKPIT_ROWS 0 to 2) and the nose (rows 2 to 4), since the pod's side
    profile turns concave where the windscreen meets the nose; the windscreen as two panes set back inside a frame
    of hard bars proud of the slope; a visor slab over the windscreen's head; a plate over the nose's face and a
    chin plate standing out under it. Returns the objects."""
    rw, sw = MF.COCKPIT_W
    R = MF.COCKPIT_ROWS
    hexa = lambda y, roof, st, bot: [(sx * x, y, z) for sx in (-1, 1) for x, z in ((sw, bot), (sw, st), (rw, roof))] + [(0.0, y, roof + 0.035)]  # noqa: E731
    made = [hard("Cockpit.canopy", [p for r in R[:3] for p in hexa(*r)], host, P, bevel=0.035, out=(0, -0.2, 1), seed=21),
            hard("Cockpit.nose", [p for r in R[2:] for p in hexa(*r)], host, P2, bevel=0.035, out=(0, 0.3, 1), seed=22)]
    # the windscreen: the slope between rows 1 and 2
    (y1, z1), (y2, z2) = (R[1][0], R[1][1]), (R[2][0], R[2][1])
    a, c = Vector((0, y1, z1)), Vector((0, y2, z2))
    n = (c - a).cross(Vector((1, 0, 0))).normalized()
    if n.z < 0:
        n = -n
    up = (a - c).normalized()
    span = (a - c).length
    fr = F((a + c) / 2, n, up)
    b = M.Build("Cockpit.glazing", host, host.matrix_world.inverted())
    for sx in (-1, 1):
        b["glass"].prism(fr @ T((sx * 0.5 * rw, 0, 0.035)), M.rect(rw - 0.1, span - 0.18, 0.04), 0.02, 0.0)
    frm = b[P2]
    for x, y, w, h in ((0, 0.5 * span - 0.05, 2 * rw + 0.06, 0.12), (0, -0.5 * span + 0.05, 2 * rw + 0.06, 0.12), (rw - 0.02, 0, 0.1, span), (-rw + 0.02, 0, 0.1, span), (0, 0, 0.09, span)):
        frm.box(fr @ T((x, y, 0.07)), (w, h, 0.09))
    made += b.done()
    # the visor over the windscreen's head
    made.append(slab("Cockpit.visor", Vector((0, y1 - 0.05, z1 + 0.09)), (0, 0.18, 1), chamfered([(-rw - 0.1, -0.45), (rw + 0.1, -0.45), (rw + 0.02, 0.33), (-rw - 0.02, 0.33)], 0.08), 0.16, host,
                     up=(0, 1, 0), right=(1, 0, 0), mat=P2, seed=23))
    # the nose's armour (39: an upright plate over the nose's face, a chin plate under it standing further out; pass
    # 3's first try split the face plate in two with a panel on each, and at figure scale it read as a pair of eyes)
    yn, z_top, z_bot = R[-1][0], R[-1][2], R[-1][3]
    nn = Vector((0, 1, -0.1)).normalized()
    zc = 0.5 * (z_top + 0.1 + 1.52)
    face = [(-sw + 0.04, 1.56), (sw - 0.04, 1.56), (sw - 0.04, z_top - 0.04), (-sw + 0.04, z_top - 0.04)]
    made.append(slab("Cockpit.step", Vector((0, yn + 0.07, zc)), nn, chamfered([(x, z - zc) for x, z in face], 0.1), 0.26, host, right=(1, 0, 0), mat=P, clad=False))
    zc = 0.5 * (z_bot + 1.5)
    chin = [(-sw + 0.02, z_bot - 0.02), (sw - 0.02, z_bot - 0.02), (sw + 0.04, 1.5), (-sw - 0.04, 1.5)]
    made.append(slab("Cockpit.chin", Vector((0, yn + 0.16, zc)), (0, 1, -0.35), chamfered([(x, z - zc) for x, z in chin], 0.08), 0.34, host, right=(1, 0, 0), mat=P2, clad=False))
    return made


# --- legs --------------------------------------------------------------------------------------------------------------

def shield(tag, tib, front, side):
    """A leg's great shield (39 hero: the MANTICORE and 07 plates on the front legs' shins and the plates on the rear
    legs' outer faces): an elongated hexagonal slab on the shin, a narrower plate above it folded back 18 degrees
    with a tab at the fold, a flange each side turned back round the shin; each hard. Set at the standing pose in
    the world (manticore_form.SHIELDS: facing, yaw out) and carried by the shin. Returns (plates, the lower plate,
    its face's frame in the world) for the markings."""
    spec = MF.SHIELDS["f" if front else "b"]
    knee, ankle = tib.matrix_world.translation.copy(), M.sockets(tib)["clevis"].translation.copy()
    up = (knee - ankle).normalized()
    yaw = math.radians(spec["yaw"])
    t = Vector((side * math.sin(yaw), spec["facing"] * math.cos(yaw), 0.0))
    n = (t - up * t.dot(up)).normalized()
    a = up.cross(n).normalized()
    if a.x * side < 0:
        a = -a
    L, W = spec["length"], spec["width"]
    base = ankle + up * ((knee - ankle).length + spec["top"] - L) + n * 0.5 + a * 0.12
    P_ = lambda u, v, w=0.0: base + a * u + up * v + n * w  # noqa: E731
    made = []
    lower = [(-0.36 * W, 0.0), (0.36 * W, 0.0), (0.5 * W, 0.14 * L), (0.5 * W, 0.64 * L), (-0.5 * W, 0.64 * L), (-0.5 * W, 0.14 * L)]
    centre = P_(0, 0.32 * L)
    lp = slab(f"{tag}.shield", centre, n, [(u, v - 0.32 * L) for u, v in lower], 0.16, tib, up=up, right=a, mat=P, taper=0.05, clad=False, bevel=0.03)
    made.append(lp)
    fold = math.radians(18.0)
    upper = []
    for u, v in ((-0.46 * W, 0.58 * L), (0.46 * W, 0.58 * L), (0.42 * W, 0.9 * L), (0.28 * W, L), (-0.28 * W, L), (-0.42 * W, 0.9 * L)):
        w = 0.05 - (v - 0.6 * L) * math.tan(fold)
        upper += [P_(u, v, w), P_(u * 0.97, v, w - 0.14)]
    made.append(hard(f"{tag}.shield.upper", upper, tib, P2, bevel=0.03, out=n, seed=31, min_area=0.12))
    made.append(hard(f"{tag}.shield.tab", [P_(u, v, w) for u in (-0.13 * W, 0.13 * W) for v in (0.5 * L, 0.66 * L) for w in (-0.02, 0.1 if v < 0.6 * L else 0.12)], tib, P2, bevel=0.015, clad=False))
    for s in (-1, 1):
        fl = [P_(s * (0.5 * W - 0.02) + s * dx, v, w) for v in (0.16 * L, 0.62 * L) for dx, w in ((0.0, -0.02), (-0.12, -0.32), (0.04, -0.06), (-0.08, -0.34))]
        made.append(hard(f"{tag}.shield.flange{'R' if s > 0 else 'L'}", fl, tib, P, bevel=0.02, clad=False))
    # a seam down the lower plate and bolt rows along its sides (39: the plate's lines and fasteners)
    b = M.Build(f"{tag}.shield.fit", tib, tib.matrix_world.inverted())
    for s in (-1, 1):
        for k in range(7):
            v = 0.1 * L + 0.075 * L * k
            b["gunmetal"].cylinder(F(P_(s * 0.44 * W, v, 0.005), n), 0.022, 0.03, 6)
    for k in range(5):
        b["gunmetal"].cylinder(F(P_(-0.3 * W + 0.15 * W * k, 0.04 * L, 0.005), n), 0.022, 0.03, 6)
    made += b.done()
    face = F(P_(0, 0.0, 0.0), n, up)
    return made, lp, face, L


def markings(plate, face, L, host, text=None, emblem=False):
    """The shield's paint (39: MANTICORE over the unit's wings on the right front shield, 07 on the left front),
    through surface.py on a massing.Face of the plate, so a marking reads left to right on either side."""
    import surface as S
    S.materials()
    fc = MS.Face(plate, P)
    inv = host.matrix_world.inverted()
    loc = lambda v, z=0.004: inv @ face @ T((0, v, z))  # noqa: E731
    if text:
        h = 0.15 if len(text) > 3 else 0.48
        S.numeral(fc, loc(0.5 * L if len(text) > 3 else 0.4 * L), text, h, "marking_fresh")
    if emblem:
        S.emblem(fc, loc(0.33 * L), "wings", 0.46, "marking_fresh")
    return fc.done()


# --- the tail ---------------------------------------------------------------------------------------------------------

def tail_plates(link, k, L, w, d, inner):
    """A tail segment's armour (39: each segment's outer face is a big chamfered plate with a second plate stepped
    on it, plates wrap its flanks, and its inner face, behind the rams, is plated too; 40 TAIL SEGMENT DETAIL):
    authored in the link's own frame (z along it, y toward the concave side when `inner` is +1). The flank plates
    stand inside the four-bars' planes (manticore_form.LINK_X). Returns the plates."""
    sy = -inner                        # the convex side
    made = []
    host = link
    W = lambda p: link.matrix_world @ Vector(p)  # noqa: E731
    nW = lambda v: (link.matrix_world.to_3x3() @ Vector(v)).normalized()  # noqa: E731
    # the carapace: a long hexagon on the convex face
    out = [(-0.55 * w, 0.12 * L), (0.55 * w, 0.12 * L), (0.8 * w, 0.32 * L), (0.8 * w, 0.72 * L), (0.55 * w, 0.92 * L), (-0.55 * w, 0.92 * L), (-0.8 * w, 0.72 * L), (-0.8 * w, 0.32 * L)]
    y0 = sy * (0.5 * d + 0.08)
    carapace = [W((x, y0, z)) for x, z in out] + [W((0.92 * x, y0 - sy * 0.3, z)) for x, z in out]
    made.append(hard(f"Tail.S{k}.plate", carapace, host, P, bevel=0.02, out=nW((0, sy, 0)), seed=50 + k, min_area=0.15))
    top = [(-0.45 * w, 0.3 * L), (0.45 * w, 0.3 * L), (0.55 * w, 0.42 * L), (0.55 * w, 0.66 * L), (0.4 * w, 0.78 * L), (-0.4 * w, 0.78 * L), (-0.55 * w, 0.66 * L), (-0.55 * w, 0.42 * L)]
    y1 = y0 + sy * 0.06
    made.append(hard(f"Tail.S{k}.plate2", [W((x, y1, z)) for x, z in top] + [W((0.9 * x, y1 + sy * 0.12, z)) for x, z in top] + [W((x, y1 - sy * 0.1, z)) for x, z in top], host, P2, bevel=0.025, clad=False))
    # the flank plates: wrap the carapace's edge down each side, short of the four-bars
    for s in (-1, 1):
        xs = s * (0.5 * w + 0.03)
        fl = [(sy * (0.5 * d + 0.06), 0.2 * L), (sy * (0.5 * d + 0.06), 0.82 * L), (-sy * 0.1 * d, 0.74 * L), (-sy * 0.1 * d, 0.3 * L)]
        made.append(hard(f"Tail.S{k}.side{'R' if s > 0 else 'L'}", [W((xs + s * dx, y, z)) for y, z in fl for dx in (0.0, 0.1)], host, P2 if k % 2 else P, bevel=0.025, clad=False))
    # the inner face: a plate behind the rams, narrower than the four-bars' spread
    iy = inner * 0.5 * d
    inn = [(-0.24 * w, 0.24 * L), (0.24 * w, 0.24 * L), (0.3 * w, 0.32 * L), (0.3 * w, 0.7 * L), (0.24 * w, 0.78 * L), (-0.24 * w, 0.78 * L), (-0.3 * w, 0.7 * L), (-0.3 * w, 0.32 * L)]
    made.append(hard(f"Tail.S{k}.inner", [W((x, iy + inner * dy, z)) for x, z in inn for dy in (-0.1, 0.08)], host, P2, bevel=0.025, out=nW((0, inner, 0)), seed=60 + k, min_area=0.08))
    return made


# --- the lasers' glow --------------------------------------------------------------------------------------------------

def laser_glow(host, at, axis=(0, 1, 0), r=0.12):
    """The medium lasers lit (39 hero: each lens burns warm white inside its dark aperture and lights the frame's
    inner faces): an emissive core on the lens's face and a small warm point light in front of it, both carried
    by the hull. Returns the objects."""
    mat = bpy.data.materials.get("laser_glow") or M.material("laser_glow", (0.02, 0.02, 0.02), 0.0, 0.3, emission=((1.0, 0.78, 0.5), 30.0))
    b = M.Build("Laser.glow", host, host.matrix_world.inverted())
    b["laser_glow"].cylinder(F(Vector(at), Vector(axis)), 0.6 * r, 0.02, 24)
    made = b.done()
    light = bpy.data.lights.new("Laser.light", "POINT")
    light.energy, light.color, light.shadow_soft_size = 14.0, (1.0, 0.72, 0.42), 0.06
    lo = bpy.data.objects.new("Laser.light", light)
    bpy.context.scene.collection.objects.link(lo)
    lo.location = Vector(at) + Vector(axis).normalized() * 0.18
    lo.parent = host
    lo.matrix_parent_inverse = host.matrix_world.inverted()
    del mat
    return made + [lo]


def report():
    """Every hard plate, by kind, and the totals."""
    return {"plates": HARD, "count": {k: (len(v) if isinstance(v, list) else v) for k, v in COUNT.items()}, "skipped": COUNT["skipped"], "kinds": MF.KINDS}
