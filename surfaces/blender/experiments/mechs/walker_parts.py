"""Parts of the walker of concept sheet 23 (images/23.webp: one painted three-quarter view of the mech's left side; the
sheet has no insets, so every part is drawn from that view). Runs inside Blender beside mechlib.

Each part is a function (b, **params) on a mechlib.Build, drawn in the frame its docstring names, metres. The hull
parts share one frame: the middle of the hip axis, x right, y forward, z up.

Tools here, used by more than one part:

  plate(g, quad, t)            a raised armour plate over four corners: its own closed slab with a chamfered rim
  panels(g, quad, nu, nv)      a face split into nu x nv such plates with gaps, alternate plates stepped proud
  limb(a, b)                   the frame of a limb from a to b: z down the limb, y forward, so x is the mech's LEFT

Parts: prow, turret_block, stack, cheek, chin, pelvis, shoulder, thigh, shin, foot.
"""
import math

from mathutils import Matrix, Vector

import mechlib as M

F, T = M.frame_at, Matrix.Translation
RZ = lambda deg: Matrix.Rotation(math.radians(deg), 4, "Z")  # noqa: E731


def plate(g, quad, t=0.06, inset=0.03, lift=0.0, out=None):
    """A plate over the quad's four corners (in order round it), `t` thick, standing `lift` off the face toward
    `out` (a direction; else the quad's own winding), its rim chamfered. One convex slab."""
    q = [Vector(p) for p in quad]
    n = (q[2] - q[0]).cross(q[3] - q[1]).normalized()
    if out is not None and n.dot(Vector(out)) < 0:
        n = -n
    c = sum(q, Vector()) / 4
    foot = [p + (c - p).normalized() * min(inset, 0.3 * (c - p).length) + n * lift for p in q]
    top = [p + (c - p).normalized() * min(inset + 0.6 * t, 0.4 * (c - p).length) + n * (lift + t) for p in q]
    g.hull(foot + top)
    return g


def panels(g, quad, nu=2, nv=1, t=0.05, step=0.035, gap=0.03, out=None, lift=0.0):
    """The quad (a, b, c, d: a to b is u, a to d is v) as nu x nv plates, `gap` apart; every other plate stands
    `step` thicker, so the face reads as layered plates and not as one slab with grooves."""
    a, b, c, d = (Vector(p) for p in quad)
    at = lambda u, v: (1 - u) * (1 - v) * a + u * (1 - v) * b + u * v * c + (1 - u) * v * d  # noqa: E731
    for i in range(nu):
        for j in range(nv):
            plate(g, [at(i / nu, j / nv), at((i + 1) / nu, j / nv), at((i + 1) / nu, (j + 1) / nv), at(i / nu, (j + 1) / nv)], t + step * ((i + j) % 2), 0.5 * gap, lift, out)
    return g


def limb(a, b):
    """The frame of a limb that runs from a to b in a plane of constant x: origin a, z toward b, y forward of it."""
    a, b = Vector(a), Vector(b)
    z = (b - a).normalized()
    x = Vector((-1, 0, 0))
    y = z.cross(x).normalized()
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = a
    return m


def _ring(s):
    y, zb, hb, zf, hf, zr, hr = s
    return [Vector(p) for p in ((-hb, y, zb), (-hf, y, zf), (-hr, y, zr), (hr, y, zr), (hf, y, zf), (hb, y, zb))]


def prow(b, sections, split=(3, 2, 1), window=True):
    """Sheet 23, the hull forward of the turret block: a wedge of long plates falling to the lens nose. `sections`
    are stations front to back or back to front, each (y, belly z, belly half width, flank-top z, flank-top half
    width, roof z, roof half width). Between stations: a dark core, and over it five runs of plates (flank, shoulder
    deck, roof, deck, flank), `split[k]` plates long in bay k. The plates of one run meet the next run's along the
    section points, so the flank-top points down the stations are one crease from the block to the nose: the
    figure's character line. `window`: the dark slot the sheet cuts in each flank behind the brow."""
    d, k = b["gunmetal"], b["khaki"]
    rings = [_ring(s) for s in sections]
    for n, (r0, r1) in enumerate(zip(rings, rings[1:])):
        mid = sum(r0 + r1, Vector()) / 12
        d.hull([p + (mid - p).normalized() * 0.06 for p in r0 + r1])
        nu = split[min(n, len(split) - 1)]
        for i in range(5):
            quad = [r0[i], r1[i], r1[i + 1], r0[i + 1]]
            c = sum(quad, Vector()) / 4
            panels(k, quad, nu, 2 if i in (0, 4) else 1, 0.05, 0.04, 0.035, out=c - Vector((0, c.y, mid.z)))
    if window:
        r0, r1 = rings[-3], rings[-2]
        for s in (-1, 1):
            a = r0[1].lerp(r1[1], 0.72)
            a = Vector((s * abs(a.x) * 1.02, a.y, a.z - 0.22))
            b["rubber"].box(T(a), (0.16, 0.55, 0.26))
            k.hull([Vector((s * (abs(a.x) + dx), a.y + dy, a.z + dz)) for dx, dy, dz in ((0.02, -0.4, 0.14), (0.02, 0.4, 0.14), (0.14, -0.36, 0.14), (0.14, 0.34, 0.14), (0.02, -0.4, 0.24), (0.02, 0.4, 0.24))])   # its brow
    return b


def turret_block(b, y0=-2.0, y1=1.6, hw=1.6, z0=0.3, z1=2.95, panel=(-0.5, 1.14, 1.88, 2.94), louvres=3):
    """Sheet 23, the block over the hips that carries the number: a slab-sided box, each flank a tall raised panel
    (`panel`: y0, y1, z0, z1; the sheet stencils 03 on it) among smaller plates, and behind the panel two stacked
    louvred boxes standing proud of the flank. Hull frame."""
    import hardpoint as H
    d, k = b["gunmetal"], b["khaki"]
    d.box(T((0, (y0 + y1) / 2, (z0 + z1) / 2)), (2 * hw - 0.1, y1 - y0 - 0.1, z1 - z0 - 0.1))
    py0, py1, pz0, pz1 = panel
    for s in (-1, 1):
        x, out = s * hw, (s, 0, 0)
        plate(k, [(x, py0, pz0), (x, py1, pz0), (x, py1, pz1), (x, py0, pz1)], 0.12, 0.03, out=out)
        panels(k, [(x, py0, z0), (x, y1, z0), (x, y1, pz0), (x, py0, pz0)], 2, 2, 0.05, 0.03, out=out)
        panels(k, [(x, py1, pz0), (x, y1, pz0), (x, y1, z1), (x, py1, z1)], 1, 2, 0.05, 0.03, out=out)
        panels(k, [(x, y0, z0), (x, py0, z0), (x, py0, z1), (x, y0, z1)], 1, 2, 0.05, 0.03, out=out)
        for j in range(2):                                                                   # the louvred boxes
            zc = pz0 + (j + 0.5) * (pz1 - pz0) / 2 - 0.25
            box = T((s * (hw + 0.14), (y0 + py0) / 2 - 0.05, zc))
            k.prism(box @ F((0, 0, 0), (s, 0, 0), (0, 0, 1)) @ T((0, 0, -0.14)), M.rect(py0 - y0 - 0.2, 0.62, 0.05), 0.3, 0.03)
            H.louvres(d, box @ F((s * 0.165, 0, 0), (s, 0, 0), (0, 0, 1)), py0 - y0 - 0.5, 0.4, louvres, 0.05, 0.05)
    panels(k, [(-hw, y0, z1), (hw, y0, z1), (hw, y1, z1), (-hw, y1, z1)], 3, 2, 0.05, 0.03, out=(0, 0, 1))
    panels(k, [(-hw, y0, z0 + 0.5), (hw, y0, z0 + 0.5), (hw, y0, z1), (-hw, y0, z1)], 3, 2, 0.05, 0.04, out=(0, -1, 0))
    panels(k, [(-hw, y1, z0), (hw, y1, z0), (hw, y1, z1), (-hw, y1, z1)], 3, 1, 0.04, 0.02, out=(0, 1, 0))
    return b


def stack(b, y=-0.5, z=2.95, tiers=((1.9, 1.85, 0.5), (1.4, 1.25, 0.47)), mast=1.2):
    """Sheet 23, the two-tier equipment stack on the block's roof: `tiers` of (width, length, height), each a
    clipped box with a dark band under its lid, and a whip aerial. Hull frame."""
    d, k = b["gunmetal"], b["khaki"]
    for w, l, h in tiers:
        d.prism(T((0, y, z)), M.rect(w - 0.12, l - 0.12, 0.1), h - 0.1)
        k.prism(T((0, y, z)), M.rect(w, l, 0.16), 0.55 * h, 0.03)
        k.prism(T((0, y, z + 0.66 * h)), M.rect(w, l, 0.16), 0.34 * h, 0.06)
        for s in (-1, 1):
            k.prism(F((s * w / 2, y, z + 0.3 * h), (s, 0, 0), (0, 0, 1)), M.rect(0.55 * l, 0.34 * h, 0.04), 0.07, 0.02)
        z += h
        y -= 0.1
    if mast:
        d.rod(Vector((0.3, y - 0.2, z)), Vector((0.3, y - 0.2, z + mast)), 0.012, 6)
    return b


def cheek(b, s=-1, y0=1.5, y1=4.25, back=(1.3, 1.78, 1.85, 2.44), front=(1.0, 1.5, 1.32, 1.72)):
    """Sheet 23, the strake that overhangs each shoulder and ends in a single lens box: a long clipped slab from
    the block's shoulder (`back`: inner x, outer x, bottom z, top z) falling forward to `front`. `s` is the side
    (-1 the mech's left). The lens box is weapons_sensor.walker_lens_box(cols=1, rows=1). Hull frame."""
    k, d = b["khaki"], b["gunmetal"]
    (bi, bo, bz0, bz1), (fi, fo, fz0, fz1) = back, front
    pts = [(bi, y0, bz0), (bo, y0, bz0 + 0.18), (bo, y0, bz1 - 0.12), (bi, y0, bz1), (fi, y1, fz0), (fo, y1, fz0 + 0.1), (fo, y1, fz1 - 0.08), (fi, y1, fz1)]
    d.hull([(s * (x - 0.03), y, z) for x, y, z in pts])
    P = lambda i: Vector((s * pts[i][0], pts[i][1], pts[i][2]))  # noqa: E731
    panels(k, [P(1), P(5), P(6), P(2)], 3, 1, 0.05, 0.03, out=(s, 0, 0))
    panels(k, [P(3), P(7), P(6), P(2)], 3, 1, 0.05, 0.03, out=(0, 0, 1))
    return b


def chin(b, y0=0.4, y1=6.0, hw=0.6, z=(-0.2, 0.3)):
    """Sheet 23, under the prow: a khaki jaw slab below the lens box and the dark machinery of the belly behind it
    (the sheet shows it only as a shadowed mass with pipes). Hull frame."""
    d, k = b["gunmetal"], b["khaki"]
    d.hull([(hw, y0, z[0]), (hw, y1 - 1.2, z[0] + 0.1), (hw * 0.8, y1 - 0.3, z[0] + 0.45), (hw, y0, z[1] + 0.3), (hw, y1 - 0.3, z[1])], mirror=True)
    k.hull([(hw * 0.95, y1 - 1.3, z[1] - 0.42), (hw * 0.9, y1 + 0.08, z[1] - 0.3), (hw * 0.95, y1 - 1.3, z[1] - 0.12), (hw * 0.9, y1 + 0.08, z[1] - 0.12)], mirror=True)
    for s in (-1, 1):
        for j in range(3):
            b["rubber"].rod(Vector((s * (0.25 + 0.16 * j), y0 + 0.6, z[0] - 0.02)), Vector((s * (0.25 + 0.16 * j), y1 - 1.5, z[0] + 0.06)), 0.05, 8)
    return b


def pelvis(b, leg_x=1.9, r=0.58, hw=1.3):
    """Sheet 23, between the hips (hidden by the guns on the sheet; built as what must be there): a dark cross
    block under the hull, the hip axis through it, a bolted bearing cap outboard of each thigh. Hull frame."""
    d, m = b["gunmetal"], b["machine"]
    d.hull([(hw, -1.1, -0.6), (hw, 1.1, -0.6), (hw, -1.3, 0.5), (hw, 1.5, 0.5), (hw * 0.6, -0.8, -0.95), (hw * 0.6, 0.8, -0.95)], mirror=True)
    for s in (-1, 1):
        at = F((s * hw, 0, 0), (s, 0, 0), (0, 0, 1))
        d.cylinder(at @ T((0, 0, 0.5 * (leg_x - hw) + 0.1)), 0.42, leg_x - hw + 0.9, 24)
        m.lathe(at @ T((0, 0, leg_x - hw + 0.42)), [(0, 0), (r, 0), (r, 0.1), (0.78 * r, 0.1), (0.78 * r, 0.18), (0.4 * r, 0.18), (0.4 * r, 0.25), (0, 0.25)], 32)
        m.bolts(at @ T((0, 0, leg_x - hw + 0.52)), 0.89 * r, 10, 0.045)
        m.lathe(at @ T((0, 0, 0.02)), [(0, 0), (r, 0), (r, 0.14), (0, 0.14)], 32)
    return b


def shoulder(b, s=-1, at=(1.3, 2.8, 1.1), r=0.6, reach=0.9, box=(0.95, 1.5, 1.2), elbow=(3.3, 1.75, 1.0), cradle=(3.47, 1.05, 0.2)):
    """Sheet 23, a gun arm from the hull to the gun's cradle: a ribbed drum on a lateral axis out of the hull's
    side under the cheek, an armoured box on its end (clipped corners, a raised lid), and a dark link from the box
    back and down to a bolted elbow disc over the cradle. `at`: the drum's root; `elbow`, `cradle`: the disc and
    the gun's trunnion, all for the right side and mirrored by `s`. Hull frame."""
    d, k, m = b["gunmetal"], b["khaki"], b["machine"]
    x0, y, z = at
    ax = F((s * x0, y, z), (s, 0, 0), (0, 0, 1))
    d.cylinder(ax @ T((0, 0, reach / 2)), r, reach, 32)
    for j in range(4):
        m.lathe(ax @ T((0, 0, 0.08 + j * (reach - 0.2) / 3)), [(r, 0), (r + 0.05, 0), (r + 0.05, 0.07), (r, 0.07)], 32)
    w, l, h = box
    cx, cz = x0 + reach + w / 2 - 0.1, z + 0.25
    c = Vector((s * cx, y, cz))
    pts = [(dx * (w / 2 - (0.1 if abs(dz) > 0 and dy > 0 else 0)), dy * (l / 2 - (0.22 if dz > 0 and dy > 0 else 0.0)), dz * h / 2) for dx in (-1, 1) for dy in (-1, 1) for dz in (-1, 1)]
    pts += [(dx * w / 2, l / 2, 0.1 * h) for dx in (-1, 1)]
    k.hull([c + Vector(p) for p in pts])
    plate(k, [c + Vector((dx * (w / 2 - 0.1), dy * (l / 2 - 0.25) - 0.1, h / 2)) for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))], 0.07, 0.02, out=(0, 0, 1))
    plate(k, [c + Vector((s * w / 2, dy * (l / 2 - 0.2), dz * (h / 2 - 0.15))) for dy, dz in ((-1, -1), (1, -1), (1, 1), (-1, 1))], 0.06, 0.02, out=(s, 0, 0))
    e, t = Vector((s * elbow[0], elbow[1], elbow[2])), Vector((s * cradle[0], cradle[1], cradle[2]))
    a = c + Vector((s * 0.1, -l / 2 + 0.2, -0.2))
    d.beam(a, e, "I", 0.3, 0.34, 0.05, up=(0, 0, 1))
    d.beam(e, t + Vector((0, 0, 0.25)), "I", 0.3, 0.34, 0.05, up=(0, 1, 0))
    cap = F(e + Vector((s * 0.16, 0, 0)), (s, 0, 0), (0, 0, 1))
    m.lathe(cap @ T((0, 0, -0.32)), [(0, 0), (0.34, 0), (0.34, 0.36), (0.24, 0.36), (0.24, 0.42), (0, 0.42)], 28)
    m.bolts(cap @ T((0, 0, 0.04)), 0.29, 8, 0.03)
    return b


def thigh(b, L=3.5, out=1, w=1.1, d=1.25, guard=0.42):
    """Sheet 23, a thigh: a dark box beam under plates, the outer flank one long plate clipped to a point at the
    knee (the sheet's near thigh), the front two plates, and over the knee a guard `guard` of L long that stands
    proud of the front and wraps the sides (the sheet's far knee). Frame: limb() from the hip to the knee; `out` is the sign
    of the frame's x that is outboard."""
    g, k = b["gunmetal"], b["khaki"]
    g.box(T((0, 0, L / 2)), (w - 0.16, d - 0.16, L - 0.5))
    x = out * w / 2
    k.hull([(x, -d / 2, 0.55), (x, d / 2, 0.45), (x, d / 2 + 0.1, 0.72 * L), (x, 0.05, L - 0.35), (x, -d / 2, 0.8 * L),
            (x + out * 0.1, -d / 2 + 0.06, 0.62), (x + out * 0.1, d / 2 - 0.06, 0.55), (x + out * 0.1, d / 2, 0.7 * L), (x + out * 0.1, 0.05, L - 0.48), (x + out * 0.1, -d / 2 + 0.06, 0.78 * L)])
    plate(k, [(x, -0.3, 0.9), (x, 0.32, 0.85), (x, 0.36, 0.62 * L), (x, -0.3, 0.6 * L)], 0.07, 0.02, 0.1, out=(out, 0, 0))
    panels(k, [(-w / 2, d / 2, 0.4), (w / 2, d / 2, 0.4), (w / 2, d / 2 + 0.08, 0.74 * L), (-w / 2, d / 2 + 0.08, 0.74 * L)], 1, 2, 0.07, 0.04, out=(0, 1, 0))
    panels(k, [(-w / 2, -d / 2, 0.5), (w / 2, -d / 2, 0.5), (w / 2, -d / 2, 0.8 * L), (-w / 2, -d / 2, 0.8 * L)], 1, 2, 0.05, 0.03, out=(0, -1, 0))
    plate(k, [(-x, -d / 2, 0.6), (-x, d / 2, 0.5), (-x, d / 2, 0.72 * L), (-x, -d / 2, 0.78 * L)], 0.06, 0.03, out=(-out, 0, 0))
    if guard:
        g0, g1, y = L * (1 - guard), L + 0.25, d / 2 + 0.14
        k.hull([(sx * (w / 2 + 0.12), y - 0.5, g0 + 0.25) for sx in (-1, 1)] + [(sx * (w / 2 - 0.05), y + 0.12, g0) for sx in (-1, 1)] + [(sx * (w / 2 + 0.16), y + 0.22, 0.5 * (g0 + g1)) for sx in (-1, 1)]
               + [(sx * (w / 2 + 0.02), y + 0.1, g1) for sx in (-1, 1)] + [(sx * (w / 2 + 0.14), y - 0.45, g1 - 0.2) for sx in (-1, 1)])
        plate(k, [(-w / 2 + 0.15, y + 0.17, g0 + 0.25), (w / 2 - 0.15, y + 0.17, g0 + 0.25), (w / 2 - 0.1, y + 0.2, g1 - 0.4), (-w / 2 + 0.1, y + 0.2, g1 - 0.4)], 0.07, 0.02, out=(0, 1, 0))
    return b


def shin(b, L=3.5, guard=(0.44, 1.5, 0.72), calf=(-0.08, 0.5)):
    """Sheet 23, a shin's armour (its beam and rams are joints.knee_rams_trunnion): the big guard over the lower
    front, wider than the leg, a raised panel on it and a notch in its top edge (`guard`: where it starts as a
    share of L, its width, how far it stands forward); and the tall narrow calf plate standing off the back of the
    upper shin (`calf`: its span as shares of L). Frame: limb() from the knee to the ankle."""
    g, k = b["gunmetal"], b["khaki"]
    z0, w, y = guard[0] * L, guard[1], guard[2]
    z1 = L - 0.05
    pts = [(sx * w / 2, y - 0.12, z0) for sx in (-1, 1)] + [(sx * (w / 2 - 0.12), y + 0.1, z0 + 0.14) for sx in (-1, 1)] + [(sx * w / 2, y + 0.16, z0 + 0.5 * (z1 - z0)) for sx in (-1, 1)]
    pts += [(sx * (w / 2 - 0.05), y + 0.12, z1 - 0.2) for sx in (-1, 1)] + [(sx * (w / 2 - 0.28), y - 0.02, z1) for sx in (-1, 1)] + [(sx * w / 2, y - 0.32, z0 + 0.1) for sx in (-1, 1)] + [(sx * w / 2, y - 0.32, z1 - 0.3) for sx in (-1, 1)]
    k.hull(pts)
    plate(k, [(-w / 2 + 0.2, y + 0.13, z0 + 0.3), (w / 2 - 0.2, y + 0.13, z0 + 0.3), (w / 2 - 0.2, y + 0.15, z0 + 0.62 * (z1 - z0)), (-w / 2 + 0.2, y + 0.15, z0 + 0.62 * (z1 - z0))], 0.07, 0.02, out=(0, 1, 0))
    for sx in (-1, 1):
        plate(k, [(sx * w / 2, y - 0.28, z0 + 0.2), (sx * w / 2, y + 0.1, z0 + 0.25), (sx * w / 2, y + 0.08, z1 - 0.35), (sx * w / 2, y - 0.28, z1 - 0.4)], 0.05, 0.02, out=(sx, 0, 0))
        g.box(T((sx * (w / 2 - 0.2), y - 0.25, z0 + 0.4 * (z1 - z0))), (0.12, 0.5, 0.2))      # the guard's standoffs to the beam
    c0, c1 = calf[0] * L, calf[1] * L
    k.hull([(sx * 0.3, -0.72, c0 + 0.15) for sx in (-1, 1)] + [(sx * 0.36, -0.95, c0) for sx in (-1, 1)] + [(sx * 0.4, -1.0, 0.5 * (c0 + c1)) for sx in (-1, 1)] + [(sx * 0.3, -0.92, c1) for sx in (-1, 1)] + [(sx * 0.3, -0.74, c1 - 0.1) for sx in (-1, 1)])
    for z in (c0 + 0.35, c1 - 0.3):
        g.box(T((0, -0.5, z)), (0.3, 0.5, 0.16))
    return b


def foot(b, ankle_z=1.0, toes=(-40, -13, 13, 40), heel=1.0, toe=1.75):
    """Sheet 23, a foot: a dark ankle block on a cross pin, `toes` splayed claws (degrees from straight ahead), each
    a dark wedge on the ground under a khaki cap in two steps, and a short heel spur. Frame: the ground under the
    ankle, y forward, z up."""
    g, k, m = b["gunmetal"], b["khaki"], b["machine"]
    g.hull([(0.42, -0.45, ankle_z + 0.25), (0.42, 0.45, ankle_z + 0.25), (0.5, -0.6, 0.35), (0.5, 0.65, 0.35), (0.3, -0.5, 0.1), (0.3, 0.5, 0.1)], mirror=True)
    m.cylinder(F((0, 0, ankle_z), (1, 0, 0), (0, 0, 1)), 0.3, 1.1, 24)
    for a, length in [(t, toe) for t in toes] + [(180, heel)]:
        at = RZ(-a)
        w = 0.3
        g.hull([(w, 0.3, 0.0), (w, 0.3, 0.62), (w, 0.62 * length, 0.0), (w * 0.95, 0.62 * length, 0.5), (w * 0.85, length, 0.0), (w * 0.8, length, 0.26)], at, mirror=True)
        k.hull([(w + 0.05, 0.42, 0.3), (w + 0.05, 0.42, 0.7), (w + 0.05, 0.6 * length, 0.22), (w + 0.03, 0.6 * length, 0.58), (w - 0.02, 0.5, 0.78), (w - 0.04, 0.58 * length, 0.66)], at, mirror=True)
        k.hull([(w + 0.02, 0.66 * length, 0.12), (w + 0.02, 0.66 * length, 0.5), (w - 0.06, length + 0.04, 0.08), (w - 0.08, length + 0.04, 0.3), (w - 0.06, 0.7 * length, 0.56)], at, mirror=True)
    return b
