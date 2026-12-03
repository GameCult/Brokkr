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
    structure(b, ...)                        WING INTERNAL STRUCTURE: ribs, pipes and elbows in the aft face's open bay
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

# DEPLOYMENT SEQUENCE, 35.webp: (1) nothing shows past the shoulders; (2) squarish plates stand at shoulder height:
# swung out, still folded; (3) spread. The spread pose is the hero view's, solved with the hero camera from the
# marked bearings, leading-edge tips, trailing tips and muzzles of both wings (wyvern_hero.py): the leading edge
# runs out, FORWARD and down, (0.58, 0.49, -0.66), which is a wing lying in the plane of a bearing whose race
# faces aft and 45 degrees outboard, drooped 41 degrees. The sheet's side elevation draws the wings swept aft
# instead; the hero is favoured (wyvern.py's header records the disagreement).
# Stowed, the wing hangs straight down from its bearing, the outer panel folded up onto the inner's aft face: the
# two wings stand behind the back as a tent, front faces inward.
TOE = 45.0
POSES = {"stowed": {"droop": 90.0, "sweep": 16.0, "fold": 174.0}, "mid": {"droop": 39.0, "sweep": 3.7, "fold": 174.0}, "spread": {"droop": 39.0, "sweep": 3.7, "fold": 0.0}}
POSES["hero"] = POSES["spread"]
# the two poses between: the folded wing is first swung aft on its spread hinge, clear of the hip, then turned up on the bearing
POSES["out"] = {"droop": 90.0, "sweep": 40.0, "fold": 174.0}
POSES["up"] = {"droop": 39.0, "sweep": 40.0, "fold": 174.0}
SEQUENCE = [("stowed", []), ("out", ["spread"]), ("up", ["bearing"]), ("mid", ["spread"]), ("spread", ["fold1"])]
CAGES = {}      # shell name: what brokkr_kitbash.shell reported of its cage, and its creased share
INNER, OUTER = 3.6, 3.35      # the two spars: 0.75 of knuckle and 6.95 of spar is the 7.7 m the hero's marks give from bearing to tip
TIP = INNER + OUTER
LEAD_Z, TIP_Z, GUN = 0.85, 0.1, 5.85      # the leading edge's height at the root and at the tip; how far out the muzzle stands
DROP = 0.55                               # the dress hangs this far down the chord from the spars' centre line: the leading edge starts level with the bearing, as the hero has it
COWL = 1.1                                # the bearing cowl's length, from the race forward
NOTCH = 1.05                              # inboard of this the trailing corner is cut away: the missile battery hangs there


def axis(side, toe=TOE):
    """The way a wing's bearing race faces: aft and `toe` degrees outboard. The bearing stands on a stub of the
    dorsal yoke behind the shoulder; its cowl reaches forward and inboard from the seat, beside the head, and the
    wing turns in the plane across the axis, behind the arm."""
    t = math.radians(toe)
    return (side * math.sin(t), -math.cos(t), 0.0)


def lead(g):
    """The leading edge's height g metres out from the root pin: level along the inner panel, raked down along
    the outer one (the gun runs on straight above it). trail() is the trailing edge's: a root chord of 2.7 m
    past the notch, 1.5 m at the tip, both edges of the outer panel running down together."""
    return LEAD_Z if g <= INNER else LEAD_Z + (TIP_Z - LEAD_Z) * (g - INNER) / OUTER


def trail(g):
    if g < NOTCH:
        return -1.3
    return -1.85 + (g - NOTCH) * (0.45 / (TIP - NOTCH))


def section(b, tag, rows, crease=(), mat="khaki", wall=0.05, bevel=0.012, levels=3, back=False):
    """One curved armour section as a free cage of 2 vertices a row: rows are ((u0, z0), (u1, z1), y) from the
    leading side down, so the two ends may slant; the section is straight along the span (one cage edge end to
    end) and curved across the chord by its rows' y. `crease` names rows whose spanwise edge is a hard line.
    The four outline corners are pinned; the rim is creased (the shell's default), every other edge is free. No
    poles. back: a section of the aft face, its outside toward -y. Returns the shell object."""
    verts = [p for (u0, z0), (u1, z1), y in rows for p in ([u0, y, z0], [u1, y, z1])]
    n = len(rows)
    faces = [[2 * r, 2 * r + 1, 2 * r + 3, 2 * r + 2] for r in range(n - 1)]
    if back:
        faces = [f[::-1] for f in faces]
    sheet = {"verts": verts, "faces": faces, "creases": [[2 * r, 2 * r + 1, 1.0] for r in crease], "corners": [[i, 1.0] for i in (0, 1, 2 * n - 2, 2 * n - 1)], "poles": [], "rim": 0}
    name = f"{b.name}.{tag}"
    obj = M.shell_action(name, sheet, b, mat, thickness=wall, levels=levels, bevel=bevel)
    edges = 2 * (n - 1) + n
    CAGES[name] = {"verts": len(verts), "faces": len(faces), "edges": edges, "creased_inside": len(crease), "rim_edges": 2 * (n - 1) + 2, "poles": 0}
    SHEETS[name] = (sheet, b, mat, wall, levels, bevel)
    return obj


SHEETS = {}     # shell name: (sheet, build, mat, wall, levels, bevel) as asked, for a trace-fit to ask again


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


DIGITS = {  # stencil digits on a 5 x 8 grid: bars (x0, z0, x1, z1), cut by the stencil's bridges
    "0": [(0, 0, 1, 3.6), (0, 4.4, 1, 8), (4, 0, 5, 3.6), (4, 4.4, 5, 8), (1, 0, 4, 1), (1, 7, 4, 8)],
    "3": [(0, 7, 5, 8), (0, 0, 5, 1), (1.5, 3.5, 4, 4.5), (4, 1, 5, 3.6), (4, 4.4, 5, 7)],
}


def stencil_digits(nb, shell, b, text, u, z, height, mat="stencil:number"):
    """Stencilled digits as thin bars on a section's built face: `text` starting at (u, z) of the Build's coordinates
    (z the digits' middle), `height` tall, reading outboard."""
    k = height / 8.0
    for i, ch in enumerate(text):
        u0 = u + i * 6.6 * k
        for x0, z0, x1, z1 in DIGITS[ch]:
            cu, cz = u0 + 0.5 * (x0 + x1) * k, z - 0.5 * height + 0.5 * (z0 + z1) * k
            y = max(surface_y(shell, b, cu + du, cz + dz) for du in (-0.4 * (x1 - x0) * k, 0.4 * (x1 - x0) * k) for dz in (-0.4 * (z1 - z0) * k, 0.4 * (z1 - z0) * k))
            nb[mat].box(T((cu, y + 0.004, cz)), ((x1 - x0) * k, 0.02, (z1 - z0) * k))


def wing(name, host, at, axis_, side, poses=POSES, rest="spread", r=0.5, dress=True, number=None, fitted=None):
    """One WYVERN wing. host, at, axis_: what the dorsal bearing is bolted to, its seat and the way its race faces
    (axis(side)), in the world; side 1 the mech's right. number: a tail number stencilled on the outer panel.
    fitted: {section tag: sheet} from a trace-fit (wyvern.py, WYVERN_FIT=1), used in place of the blocked-in sheets.
    Returns bodyplan.folding_limb's dict plus "shells".

    Sized to the hero view (wyvern_hero.py): 8.0 m from bearing to tip, a 2.7 m chord at the root and 1.5 m at
    the tip, the outer panel's leading edge raked down and its tip raked out.

    The stack across the wing, front to aft, in metres from the spars' centre plane, which is what lets it fold:
    the front sections' faces at +0.26 to +0.64; the spar -0.17 to +0.17; the aft sections' faces at -0.19 to
    -0.25; the fold pin at -0.27. Folded, the outer panel's aft sections lie face to face with the inner's. The
    nozzles hang below the trailing edge, the gun stands above the leading edge and the battery in the root's
    notch, all clear of what folds."""
    limb = bodyplan.folding_limb(name, host, at, axis_, side, poses, rest=rest, r=r, depth=0.3, pin_r=0.16, hinge_r=0.08, reach=0.75, drop=0.35, knuckle_w=1.5,
                                 spars=((INNER, 0.7, 0.34), (OUTER, 0.6, 0.3)), margins={"bearing": (8.0, 20.0), "spread": (15.0, 8.0)})
    limb["shells"] = []
    if not dress:
        return limb
    fitted = fitted or {}
    s0, s1 = limb["spars"]
    limb["frames"] = [f @ T((0, 0, -DROP)) for f in limb["frames"]]
    f0, f1 = limb["frames"]
    # the bearing's cowl: forward of the seat, its open mouth beside the head (the hero's octagon)
    hb = M.Build(f"{name}.Housing", limb["bearing"], None)
    bearing_housing(hb, r=0.5, depth=0.3, length=COWL)
    hb.done()

    def sec(b, tag, rows, **kw):
        key = f"{b.name.split('.')[-1]}.{tag}"
        if key in fitted:           # the trace-fit's sheet for this section: the same cage, its traced runs moved
            sheet = fitted[key]
            obj = M.shell_action(f"{b.name}.{tag}", sheet, b, kw.get("mat", "khaki"), thickness=kw.get("wall", 0.05), levels=kw.get("levels", 3), bevel=kw.get("bevel", 0.012))
            n = len(sheet["verts"]) // 2
            CAGES[obj.name] = {"verts": 2 * n, "faces": n - 1, "edges": 3 * n - 2, "creased_inside": len(sheet["creases"]), "rim_edges": 2 * n, "poles": 0, "fitted": True}
            return obj
        return section(b, tag, rows, **kw)
    # --- the inner panel: a proud leading-edge beam, the main face, the lower face lapped under it, a root plate over the notch
    b = M.Build(f"{name}.Inner", s0, f0)
    L = LEAD_Z
    sec(b, "lead", [((0.04, L + 0.06), (INNER - 0.02, L + 0.06), 0.3), ((0.04, L - 0.12), (INNER - 0.02, L - 0.12), 0.66), ((0.04, L - 0.5), (INNER - 0.02, L - 0.5), 0.6)], crease=(0, 1), wall=0.045)
    A = sec(b, "upper", [((0.12, L - 0.42), (INNER - 0.04, L - 0.42), 0.46), ((0.12, -0.1), (INNER - 0.04, -0.1), 0.54), ((0.12, -0.8), (INNER - 0.04, -0.8), 0.47)], crease=(1,))
    B = sec(b, "lower", [((NOTCH, -0.64), (INNER - 0.08, -0.64), 0.36), ((NOTCH, -1.25), (INNER - 0.08, -1.2), 0.43), ((NOTCH + 0.04, trail(NOTCH)), (INNER - 0.08, trail(INNER - 0.08)), 0.27)])
    sec(b, "root", [((0.1, -0.66), (NOTCH - 0.06, -0.66), 0.33), ((0.1, -1.0), (NOTCH - 0.06, -1.0), 0.38), ((0.14, -1.3), (NOTCH - 0.06, -1.3), 0.3)])
    radiator(b, A, 0.5 * INNER, -0.42, 1.9, 0.44)
    # the aft face, plated (the rear view): one long upper section, a lower one outboard of the open bay where the structure shows
    sec(b, "aft_upper", [((0.14, L - 0.02), (INNER - 0.05, L - 0.02), -0.19), ((0.14, 0.0), (INNER - 0.05, 0.0), -0.25), ((0.14, -0.78), (INNER - 0.05, -0.78), -0.2)], back=True, mat="olive")
    sec(b, "aft_lower", [((2.2, -0.72), (INNER - 0.08, -0.72), -0.19), ((2.2, -1.25), (INNER - 0.08, -1.2), -0.25), ((2.2, trail(2.2) + 0.03), (INNER - 0.08, trail(INNER - 0.08) + 0.03), -0.2)], back=True)
    structure(b, NOTCH + 0.05, 2.15, (-0.95, -1.25, -1.55), -0.02, depth=0.12, chord=(-1.78, -0.78))
    b["gunmetal:ribs"].box(T((0.5 * (NOTCH + 2.15), 0.02, -1.28)), (2.15 - NOTCH, 0.06, 1.0))        # the bay's floor
    for u in (1.4, 3.3):          # two bells in the trailing structure, firing past the trailing edge
        nozzle(b, F((u, 0.02, trail(u) + 0.42), (0, -0.1, -1), (0, 1, 0)), r=0.2, length=0.9)
        b["gunmetal:ribs"].box(T((u, 0.03, trail(u) + 0.3)), (0.52, 0.3, 0.26))
    # the missile housing on the inner panel's trailing edge, a quarter of the way out, as the hero hangs it; on struts from the trailing structure
    battery(b, F((2.4, 0.64, trail(2.4) + 0.1), (0, 1, 0), (0, 0, 1)), pitch=0.26, r=0.095, depth=0.5)
    for u in (2.05, 2.75):
        b["gunmetal:ribs"].box(T((u, 0.2, trail(u) + 0.1)), (0.12, 0.4, 0.5))
    # the gun along the leading edge, on two saddles; it runs on straight where the outer panel's edge rakes away
    spar_cannon(b, F((0.15, 0.1, L + 0.34), (1, 0, 0), (0, 0, 1)), length=GUN - 0.75, r=0.15)
    for u in (0.5, 0.75 * INNER):
        b["gunmetal:gun"].box(T((u, 0.1, L + 0.12)), (0.34, 0.3, 0.3))
    limb["inner"] = b.done()
    # --- the outer panel, in its own spar's coordinates: g = INNER + u
    b = M.Build(f"{name}.Outer", s1, f1)
    O = OUTER
    dz = TIP_Z - LEAD_Z
    Tz, Tt = TIP_Z, trail(TIP)
    sec(b, "lead", [((0.03, L + 0.06), (O + 0.02, Tz + 0.06), 0.3), ((0.03, L - 0.12), (O + 0.06, Tz - 0.12), 0.64), ((0.03, L - 0.5), (O + 0.18, Tz - 0.42), 0.58)], crease=(0, 1), wall=0.045)
    C = sec(b, "upper", [((0.06, L - 0.42), (O + 0.16, Tz - 0.36), 0.45), ((0.06, -0.1), (O + 0.3, Tz - 0.7), 0.52), ((0.06, -0.8), (O + 0.44, Tz - 1.02), 0.45)], crease=(1,))
    D = sec(b, "lower", [((0.08, -0.66), (O + 0.4, Tz - 0.95), 0.35), ((0.08, -1.2), (O + 0.52, Tz - 1.24), 0.41), ((0.08, trail(INNER + 0.08)), (O + 0.62, Tt), 0.27)])
    radiator(b, C, 0.3 * O, -0.42, 1.2, 0.3, slats=5)
    sec(b, "aft_upper", [((0.06, L - 0.02), (O + 0.04, Tz - 0.02), -0.19), ((0.06, -0.05), (O + 0.28, Tz - 0.66), -0.25), ((0.06, -0.78), (O + 0.42, Tz - 1.0), -0.2)], back=True, mat="olive")
    sec(b, "aft_lower", [((0.08, -0.72), (O + 0.4, Tz - 0.96), -0.19), ((0.08, -1.2), (O + 0.5, Tz - 1.22), -0.25), ((0.08, trail(INNER + 0.08) + 0.03), (O + 0.6, Tt + 0.03), -0.2)], back=True)
    nozzle(b, F((0.6, 0.02, trail(INNER + 0.6) + 0.36), (0, -0.1, -1), (0, 1, 0)), r=0.17, length=0.75)
    b["gunmetal:ribs"].box(T((0.6, 0.03, trail(INNER + 0.6) + 0.26)), (0.45, 0.28, 0.22))
    flap(b, 1.1, 2.2, (trail(INNER + 1.1), trail(INNER + 2.2)), drop=0.36)
    flap(b, 2.32, O + 0.3, (trail(INNER + 2.32), trail(TIP - 0.1)), drop=0.3)
    limb["outer"] = b.done()
    if number:      # the tail number on the outer panel's main face, as the hero view has it on the mech's left wing
        nb = M.Build(f"{name}.Number", s1, f1)
        stencil_digits(nb, C, b, number, 1.25, -0.46, 0.6)
        nb.done()
    limb["shells"] = [A, B, C, D]
    return limb
