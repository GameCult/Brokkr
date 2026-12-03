"""MANTICORE's machinery and dress over bodyplan's kit skeleton (manticore.py builds the skeleton and calls these).

Pass 3: every plate is hard and lives in manticore_hard.py (the hull's core, deck, flanks, pods, cockpit, collar,
shields, the tail's plates). What stays here is what is not a plate: the turned bearings at every pin, the tail's
pivot machinery and longerons, the corner bearing housings, the legs' dress (drums, a hard femur plate, the shield
and its markings by manticore_hard), the arms' dress. Pass 2's free-cage hull, pods, deck, carapaces, cheeks and
shields are deleted with their trace-fit: they read as a few smooth panels at figure scale.

Every piece is authored in world coordinates at the standing pose (or the link's own frame) and parented to the
kit part that carries it, so it follows every pose of the tail sheet.
"""
import math

import bpy
from mathutils import Matrix, Vector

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


# --- the tail ---------------------------------------------------------------------------------------------------------

def inner_y(link):
    """+1 or -1: the link's local y that faces the tail's concave side (world forward at the standing pose)."""
    return 1.0 if (link.matrix_world.to_3x3() @ Vector((0, 1, 0))).y > 0 else -1.0


def bearing(b, at, axis, r, width, mat="machine"):
    """An exposed rotary bearing (40 TAIL SEGMENT DETAIL): a drum with a stepped face, a bolt circle and a hub."""
    for s in (-1, 1):
        fr = F(at + axis * s * 0.5 * width, axis * s)
        b[mat].lathe(fr, [(r, -0.5 * width * 0.5), (r, 0.0), (0.86 * r, 0.04), (0.86 * r, 0.08), (0.5 * r, 0.1), (0.42 * r, 0.16), (0, 0.16)], 40)
        b["machine"].bolts(fr @ T((0, 0, 0.08)), 0.7 * r, 12, 0.04 * r, 0.05)


def tail_dress(parts):
    """The tail's plates and bearings: each segment's hard plates (manticore_hard.tail_plates: the carapace with a
    plate stepped on it, the flank plates, the inner face's plate behind the rams), a drum at every pin, the
    pivot coxa's drums and cheeks, the launcher's cradle. parts: [coxa, S1, S2, S3, Elev]."""
    import manticore_hard as MH
    coxa, segs, elev = parts[0], parts[1:4], parts[4]
    out = []
    for k, (link, (L, w, d)) in enumerate(zip(segs, MF.TAIL["links"])):
        L = (M.sockets(link)["clevis"].translation - link.matrix_world.translation).length
        out += MH.tail_plates(link, k + 1, L, w, d, inner_y(link))
        b = M.Build(f"Tail.S{k + 1}.dress", link, Matrix.Identity(4))
        bearing(b, Vector((0, 0, 0)), Vector((1, 0, 0)), 0.36 - 0.04 * k, w * 1.05)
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


def pivot_housing(hullf):
    """The reinforced rear structural pivot (39: the thick housing the tail rises from; prompt: recoil carried
    through the dorsal structure into the hull): a heavy turned bearing on the dorsal pivot inside the hard collar
    (manticore_hard.collar). Pass 2's longerons along the deck are gone: the deck's plates cover where they ran."""
    import manticore_hard as MH
    ty, z = MF.FRAME["ty"], MF.HULL_Z0 + MF.FRAME["tz"]
    b = on("Pivot", hullf)
    b["machine"].lathe(F((0, ty, z - 0.05), (0, 0, 1)), [(0.86, -0.25), (0.86, 0.1), (0.76, 0.14), (0.72, 0.22), (0.56, 0.22)], 64)
    b["machine"].bolts(F((0, ty, z + 0.12), (0, 0, 1)), 0.79, 24, 0.025, 0.04)
    return b.done() + MH.collar(hullf)


# --- the legs ---------------------------------------------------------------------------------------------------------

def femur_plate(tag, fem, L, w, d):
    """The femur's top plate (39: a chamfered plate over the thigh, between the hip and knee drums): a hard slab on
    the link's upper face, a crown chamfered along it."""
    import manticore_hard as MH
    sy = 1.0 if (fem.matrix_world.to_3x3() @ Vector((0, 1, 0))).z > 0 else -1.0
    W = lambda p: fem.matrix_world @ Vector(p)  # noqa: E731
    out = [(-0.6 * w, 0.2 * L), (0.6 * w, 0.2 * L), (0.6 * w, 0.8 * L), (-0.6 * w, 0.8 * L)]
    pts = [W((x, sy * (0.5 * d + 0.04), z)) for x, z in out] + [W((0.75 * x, sy * (0.5 * d + 0.16), 0.5 * L + 0.85 * (z - 0.5 * L))) for x, z in out]
    return MH.hard(f"{tag}.femur.plate", pts, fem, P2, bevel=0.03, clad=False)


def leg_dress(tag, parts, front):
    """A leg's dress: drums at hip and knee, a hard femur plate, the hard shield (manticore_hard.shield) and its
    markings (MF.SHIELD_MARKS)."""
    import manticore_hard as MH
    coxa, fem, tib = parts
    (_, fw, fd), (_, tw, td) = MF.LEGS["f" if front else "b"]["links"]
    Lf = (M.sockets(fem)["clevis"].translation - fem.matrix_world.translation).length
    out = []
    b = M.Build(f"{tag}.coxa.dress", coxa, Matrix.Identity(4))
    drop, cw, cd, _ = MF.LEGS["f" if front else "b"]["coxa"]
    bearing(b, Vector((0, 0, drop)), Vector((1, 0, 0)), 0.34 if front else 0.3, cw * 1.1)
    out += b.done()
    out.append(femur_plate(tag, fem, Lf, fw, fd))
    b = M.Build(f"{tag}.knee.dress", fem, Matrix.Identity(4))
    bearing(b, Vector((0, 0, Lf)), Vector((1, 0, 0)), 0.4 if front else 0.34, fw * 1.12)
    out += b.done()
    side = 1.0 if tib.matrix_world.translation.x > 0 else -1.0
    plates, lower, face, L = MH.shield(tag, tib, front, side)
    out += plates
    mark = MF.SHIELD_MARKS.get(tag)
    if mark:
        out += MH.markings(lower, face, L, tib, **mark)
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
