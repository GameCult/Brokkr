"""SERAPH's hip and leg components (concept sheet images/30.webp): hip, thigh, knee, shin, foot, kept from rounds 7 and
8. A function takes a mechlib.Build (a Geo per material on a host) and draws in that host's frame, in metres at the
sheet's 9.8 m: x to the mech's right, y forward, z up, unless its docstring says otherwise. The thigh plate is a
brokkr_kitbash.shell free cage (M.shell_action) whose vertices fit.py places from the outline traced on the sheet
(concepts.json "outlines"). The upper body is seraph_body.py, built mass first."""
import math
from mathutils import Matrix, Vector
import fit
import mechlib as M

F, T = M.frame_at, Matrix.Translation
RX = lambda deg: Matrix.Rotation(math.radians(deg), 4, "X")
RZ = lambda deg: Matrix.Rotation(math.radians(deg), 4, "Z")

def ringed_disc(g, frame, r, t):
    """A bearing cap of concentric rings: a rim, a groove, a raised race, a dished face, a hub. z out of the face."""
    return g.lathe(frame, [(r, 0), (r, 0.5 * t), (0.9 * r, 0.6 * t), (0.86 * r, 0.6 * t), (0.86 * r, 0.42 * t), (0.8 * r, 0.42 * t), (0.8 * r, 0.82 * t), (0.64 * r, 0.82 * t), (0.64 * r, 0.6 * t),
                           (0.54 * r, 0.6 * t), (0.54 * r, t), (0.32 * r, t), (0.32 * r, 0.8 * t), (0.15 * r, 0.8 * t), (0.15 * r, 1.06 * t), (0, 1.06 * t)], 48)


def track(g, a, b, width, n, t, normal):
    """A ribbed strip from a to b: n bars across `width`, standing `t` along `normal`. A flexible cover or a belt."""
    a, b = Vector(a), Vector(b)
    step = (b - a).length / n
    for k in range(n):
        g.box(F(a.lerp(b, (k + 0.5) / n), normal, b - a), (width, 0.6 * step, t))
    g.box(F((a + b) / 2 - Vector(normal).normalized() * 0.4 * t, normal, b - a), (0.92 * width, (b - a).length, 0.3 * t))
    return g


def hip(b, length=0.6):
    """HIP JOINT, the mech's left: outboard is -x; origin at the bearing's centre, midway between the pelvis's side
    and the thigh, `length` apart. Its axis is x, across the mech, as the rear and hero views stand it: the inset
    turns the bearing's face to its own camera, and gives only what the bearing is made of. A ribbed drum round the
    axis: a bolted collar on the pelvis, a dark housing of ring ribs, a bright race at its outboard end where the
    thigh turns on it; over it the pelvis's lames, two blocks in a row. The inset's ringed face (rim, race, dished
    face, notched hub) is not drawn: no full-figure view shows a face there. In the assembly the thigh's front
    plate stands outboard of this and the codpiece inboard: the drum shows between them."""
    k, d = b["khaki"], b["gunmetal"]
    axis = F((0.5 * length, 0, 0), (-1, 0, 0), (0, 0, 1))                                                                   # a lathe's z runs outboard from the pelvis's side
    ribs = max(2, round((length - 0.19) / 0.12))
    pitch = (length - 0.19) / ribs
    profile, x = [(0.5, 0), (0.64, 0), (0.64, 0.1)], 0.1                                                                    # the collar on the pelvis
    for j in range(ribs):
        profile += [(0.56, x), (0.56, x + 0.42 * pitch), (0.62, x + 0.42 * pitch), (0.62, x + pitch)]
        x += pitch
    d.lathe(axis, profile + [(0.66, x), (0.66, x + 0.09), (0.5, x + 0.09)], 48)
    b["machine"].lathe(axis @ T((0, 0, x + 0.02)), [(0.66, 0), (0.675, 0), (0.675, 0.05), (0.66, 0.05)], 48)                     # the race, where the thigh turns on it
    for j in range(8):                                                                                                      # the collar's bolts
        a = math.radians(45 * j + 22)
        d.cylinder(axis @ T((0.59 * math.cos(a), 0.59 * math.sin(a), 0.1)), 0.035, 0.08, 6)
    w = 0.5 * length + 0.1
    for j, x0 in enumerate((0.5 * w - 0.05, -0.5 * w - 0.05)):                                                               # the pelvis's lames, stepping down outboard
        z0 = 0.72 - 0.06 * j
        k.hull([(x0 - 0.5 * w + 0.015, -0.45, z0), (x0 + 0.5 * w - 0.015, -0.45, z0), (x0 - 0.5 * w + 0.015, 0.62, z0 - 0.08), (x0 + 0.5 * w - 0.015, 0.62, z0 - 0.08),
                (x0 - 0.5 * w + 0.04, -0.45, z0 + 0.3), (x0 + 0.5 * w - 0.04, -0.45, z0 + 0.3), (x0 - 0.5 * w + 0.04, 0.5, z0 + 0.26), (x0 + 0.5 * w - 0.04, 0.5, z0 + 0.26)])


def knee(b, full=True):
    """KNEE ASSEMBLY, the left leg from its outer side: y forward, z up, the outer face -x; origin on the knee's
    axis. A ringed trunnion cap on the axis; from above, the thigh's plate ending short of it; in front and below,
    the knee cap, a bulged shield of five facets with a small roundel low on it; behind it two lapped plates on
    the shin's side; below, the shin's front plate; a ribbed strip down the back of the calf; the girder inside."""
    k, d = b["khaki"], b["gunmetal"]
    out = lambda y, z, x=0.0: F((-0.5 - x, y, z), (-1, 0, 0), (0, 0, 1))                                                     # a frame on the outer face: x is -y (back), y up
    if full:
        d.box(T((0, -0.05, -0.4)), (0.8, 0.7, 3.6))                                                                         # the girder
    ringed_disc(b["gunmetal"], out(0.22, 0.5, 0.12), 0.4, 0.2)
    d.lathe(out(0.22, 0.5, 0.0), [(0.5, 0), (0.5, 0.12), (0.42, 0.12)], 40)
    if full:
        k.prism(out(-0.05, 1.05, 0.05) @ RZ(-14), [(-0.55, -0.62), (0.3, -0.62), (0.62, -0.2), (0.62, 0.7), (-0.55, 0.7)], 0.16, 0.05, 0.94)     # the thigh's plate
    ringed_disc(b["gunmetal"], F((0.62, 0.22, 0.5), (1, 0, 0), (0, 0, 1)), 0.4, 0.2)                                         # the trunnion's inner end
    half = fit.band("seraph", "leg_l_in", "leg_l_out", "thigh.plate")
    top, low = half(0.24), half(0.06)                                                                                       # the thigh's two creases come down onto the cap's centre panel and leave it for the shin's guard
    rim = [(-0.46, -0.85), (0.0, -1.0), (0.46, -0.85), (0.62, -0.1), (0.56, 0.62), (-0.56, 0.62), (-0.62, -0.1)]              # the knee cap, facing forward: x across, y up
    cap = F((0.0, 0.72, -0.45), (0, 1, 0), (0, 0, 1))
    # The cap is one free cage of 11 vertices: the proud centre panel's four corners (0 to 3) and the rim's seven
    # (4 to 10), 0.55 m behind the panel: a dished shield. Five facets: the panel, the top, two flanks (a quad and a triangle each, the triangle where the flank's
    # crease ends on the rim) and the chin (three triangles round the rim's low point, vertex 5, its one pole). The
    # panel's four edges and the four spokes from its corners to the rim are creased, and nothing else.
    panel = [(-top, 0.5, 0.3), (top, 0.5, 0.3), (low, -0.74, 0.3), (-low, -0.74, 0.3)]
    sheet = {"verts": [list(cap @ Vector(p)) for p in panel + [(x, y, -0.25) for x, y in rim]],
             "faces": [[3, 2, 1, 0], [0, 1, 8, 9], [2, 6, 7, 1], [1, 7, 8], [3, 0, 10, 4], [0, 9, 10], [4, 5, 3], [5, 2, 3], [5, 6, 2]],
             "creases": [[a, c, 1.0] for a, c in ((0, 1), (1, 2), (2, 3), (3, 0), (1, 8), (0, 9), (2, 6), (3, 4))], "poles": [5]}
    M.shell_action(b.name + ".cap", sheet, b, "khaki", thickness=0.05, levels=2, bevel=0.01)
    for s in (-1, 1):                                                                                                       # cheeks from the cap back to the trunnion
        k.hull([(s * 0.5, 0.5, 0.1), (s * 0.5, 0.5, -1.2), (s * 0.7, 0.44, 0.05), (s * 0.7, 0.44, -1.0), (s * 0.68, -0.1, -0.2), (s * 0.68, -0.1, -0.85), (s * 0.5, -0.1, -0.2), (s * 0.5, -0.1, -0.85)])
    ringed_disc(b["gunmetal"], cap @ T((0.3, -0.62, 0.2)), 0.1, 0.07)
    k.prism(out(0.0, -0.3, 0.06), [(-0.32, -0.42), (0.2, -0.42), (0.36, 0.0), (0.2, 0.4), (-0.32, 0.4)], 0.14, 0.04, 0.94)                   # the lapped plates behind it
    k.prism(out(-0.42, -0.25, 0.0), [(-0.3, -0.6), (0.28, -0.6), (0.34, 0.5), (-0.1, 0.62), (-0.3, 0.4)], 0.14, 0.04, 0.94)
    if full:
        k.hull([(-0.52, 0.2, -0.9), (-0.52, 0.66, -0.95), (-0.5, 0.26, -2.1), (-0.5, 0.74, -2.1), (0.0, 0.5, -0.9), (0.0, 0.86, -1.0), (0.0, 0.92, -2.1), (0.0, 0.3, -2.1)])   # the shin's front plate
        track(d, (-0.3, -0.45, -0.95), (-0.3, -0.5, -2.1), 0.36, 9, 0.14, (0, -1, 0))


def foot(b):
    """FOOT, the right foot: outer is +x; origin at the ankle pin, the sole at z = -0.8. A ringed wheel on the
    ankle's outer side and a smaller one inboard; a ribbed strip down the instep between two pairs of cheek
    blocks; two big toe wedges, each a body, a cap plate and a low tip, splayed; a third short toe outboard; a
    heel block; over it the shin's cuff, one broad clipped block with three tabs hung under it."""
    k, d = b["khaki"], b["gunmetal"]
    ringed_disc(b["gunmetal"], F((0.66, -0.05, -0.22), (1, 0, 0), (0, 0, 1)), 0.42, 0.22)
    ringed_disc(b["gunmetal"], F((-0.6, 0.28, -0.2), (-1, 0.2, 0), (0, 0, 1)), 0.3, 0.16)
    d.box(T((0, 0, -0.2)), (1.2, 0.6, 0.7))                                                                                 # the ankle's block
    track(d, (0, 0.34, 0.25), (0, 1.0, -0.5), 0.34, 9, 0.12, (0, 0.75, 0.66))
    for s in (-1, 1):
        for j, (y, z, q) in enumerate(((0.36, 0.0, 0.34), (0.56, -0.3, 0.3))):                                              # cheek blocks beside the strip
            k.hull([(s * 0.22, y - 0.5 * q, z - 0.5 * q), (s * 0.22, y + 0.5 * q, z - 0.5 * q), (s * 0.22, y - 0.5 * q, z + 0.5 * q), (s * 0.22, y + 0.4 * q, z + 0.5 * q),
                    (s * 0.56, y - 0.5 * q, z - 0.5 * q), (s * 0.56, y + 0.5 * q, z - 0.5 * q), (s * 0.52, y - 0.5 * q, z + 0.5 * q), (s * 0.52, y + 0.4 * q, z + 0.44 * q)])
        toe = T((s * 0.36, 0.72, -0.8)) @ RZ(-13 * s)                                                                        # a toe wedge: origin at its heel on the ground
        k.hull([(-0.34, 0, 0), (0.34, 0, 0), (-0.34, 0.8, 0), (0.34, 0.8, 0), (-0.3, 0.0, 0.64), (0.3, 0.0, 0.64), (-0.27, 0.72, 0.4), (0.27, 0.72, 0.4)], toe)
        k.prism(toe @ F((0, 0.36, 0.52), (0, 0.33, 1), (0, 1, 0)), M.rect(0.46, 0.56, 0.05), 0.05, 0.02)
        k.hull([(-0.31, 0.82, 0), (0.31, 0.82, 0), (-0.27, 1.14, 0), (0.27, 1.14, 0), (-0.27, 0.82, 0.34), (0.27, 0.82, 0.34), (-0.23, 1.1, 0.2), (0.23, 1.1, 0.2)], toe)
    side = T((0.72, 0.42, -0.8)) @ RZ(-38)
    k.hull([(-0.2, 0, 0), (0.2, 0, 0), (-0.2, 0.6, 0), (0.2, 0.6, 0), (-0.17, 0, 0.36), (0.17, 0, 0.36), (-0.15, 0.52, 0.18), (0.15, 0.52, 0.18)], side)
    k.hull([(-0.36, -0.9, -0.8), (0.36, -0.9, -0.8), (-0.42, -0.3, -0.8), (0.42, -0.3, -0.8), (-0.3, -0.8, -0.5), (0.3, -0.8, -0.5), (-0.36, -0.3, -0.3), (0.36, -0.3, -0.3)])   # the heel
    k.hull([(-0.7, -0.5, 0.2), (0.7, -0.5, 0.2), (-0.74, 0.46, 0.3), (0.74, 0.46, 0.3), (-0.64, -0.5, 0.7), (0.64, -0.5, 0.7), (-0.68, 0.4, 0.7), (0.68, 0.4, 0.7), (-0.5, 0.6, 0.45), (0.5, 0.6, 0.45)])   # the cuff
    k.hull([(-0.56, -0.45, 0.7), (0.56, -0.45, 0.7), (-0.58, 0.34, 0.7), (0.58, 0.34, 0.7), (-0.5, -0.4, 1.4), (0.5, -0.4, 1.4), (-0.52, 0.3, 1.4), (0.52, 0.3, 1.4)])
    for x, y, rot in ((0.0, 0.56, 0), (0.62, 0.3, -70), (-0.62, 0.3, 70)):
        k.prism(T((x, y, 0.24)) @ RZ(rot) @ RX(-78), M.rect(0.42, 0.4, (0.08, 0.08, 0, 0)), 0.1, 0.03)                        # its tabs


LINES = {}   # per component, flow lines given as points of its frame


def thigh(b):
    """THIGH, the mech's left thigh from the front: outboard is -x; origin 0.12 m below the hip's axis, z up along the
    leg, the knee at z = -2.1. One long front shell, mirrored: its upper two thirds placed by fit.wrap from the
    crop's traced outline, then carried on down, tapering, to just over the knee. Its centre panel stands 0.07 m
    proud between two creases that converge downward on the operator's two leg lines (fit.band): LINES["thigh"];
    the knee cap takes them on. The shell is a free cage (three of the fitted stations), a 0.04 m wall. Round the leg: an outboard cuisse from the front plate's flank to
    the back of the leg, bulged at mid-thigh; a lower inboard cuisse under the hip's drum; a rear plate across
    the upper back; a cap over the top. The back of the leg below that plate is left open, as the rear view has it."""
    front, side, az, el = fit.load("seraph", "thigh.plate")
    rings = fit.wrap(front, side, az, el, [(-1.75, 0.85, -0.88), (-1.2, 0.95, -0.88), -0.5, 0.05, (0.7, 1.22), (1.03, 1.16, 0.7)], flat=0.5, chamfer=0.3, flare=0.03)
    half = fit.band("seraph", "leg_l_in", "leg_l_out", "thigh.plate")
    for ring in rings:                                                                                                      # the lines run from the knee guard (z -2.4) to the thigh's top
        ring[1][0] = min(0.82 * half((ring[0][2] + 2.4) / 3.43), ring[2][0] - 0.24)   # the band at the plate's own size (the hero view draws this leg large), and no facet under 0.12 m beside it
        out = Vector(ring[2]) - Vector(ring[1])
        ring.insert(2, list(Vector(ring[1]) + out.normalized() * 0.1 + Vector((0, -0.07, 0))))
    LINES["thigh"] = {"leg_l_in": [list(r[1]) for r in rings], "leg_l_out": [[-r[1][0], r[1][1], r[1][2]] for r in rings]}
    # The plate is a free cage of 14 authored vertices under a mirror (25 as built), from three of the fitted stations:
    # the top (0 to 4), mid-thigh (5 to 9) and the foot over the knee (10 to 13). Across a station: the seam, the
    # operator's line, the foot of the proud panel's step, the corner, the flank's rear edge. The flank's rear facet ends
    # in a triangle (8, 9, 13) at mid-thigh, so the plate tapers to the knee without a fifth vertex at its foot. Two
    # creases a side, from top to foot: the operator's line and the foot of the step under it. The corner is not
    # creased: the flank rolls back.
    top_ring, mid_ring, foot_ring = rings[-1], rings[2], rings[0]
    main = {"mirror": True, "verts": [list(p) for p in top_ring + mid_ring + foot_ring[:4]],
            "faces": [[0, 1, 6, 5], [1, 2, 7, 6], [2, 3, 8, 7], [3, 4, 9, 8], [5, 6, 11, 10], [6, 7, 12, 11], [7, 8, 13, 12], [8, 9, 13]],
            "creases": [[1, 6, 1.0], [6, 11, 1.0], [2, 7, 1.0], [7, 12, 1.0]], "poles": []}
    name = b.name + ".plate"
    M.shell_action(name, main, b, "khaki", thickness=0.04, levels=2, bevel=0.01)
    M.cuts_action(name, [{"name": name + ".line", "part": "slab", "params": "gap=0.025; length=0.3; depth=0.03", "origin": [0, 3, 0.32], "direction": [0, -1, 0], "up": [1, 0, 0]},
                         {"name": name + ".lap", "part": "slab", "params": "gap=0.03; length=0.3; depth=0.03", "origin": [0, 3, -0.8], "direction": [0, -1, 0], "up": [1, 0, 0]}])
    k = b["khaki:cuisse"]
    outer = ((0.95, 0.6, 0.15, -0.35), (0.4, 0.84, 0.2, -0.62), (-0.5, 0.9, 0.2, -0.7), (-1.6, 0.66, 0.2, -0.55))               # (z, the outer face's x, its front y, its rear y)
    k.hull([q for z, xo, yf, yb in outer for q in ((-xo, yf, z), (-xo, yb + 0.25, z), (-xo + 0.3, yb, z), (-0.28, yf, z), (-0.28, yb, z))])
    k.hull([q for z, xi, yb in ((-0.62, 0.72, -0.5), (-1.0, 0.86, -0.62), (-1.6, 0.7, -0.5)) for q in ((xi, 0.2, z), (xi, yb + 0.2, z), (xi - 0.2, yb, z), (0.36, 0.2, z), (0.36, yb, z))])
    k.hull([(-0.5, -0.5, 0.9), (0.55, -0.5, 0.9), (-0.55, -0.78, 0.3), (0.6, -0.74, 0.3), (-0.5, -0.72, -0.55), (0.5, -0.7, -0.55), (-0.5, -0.45, -0.55), (0.5, -0.45, -0.55)])
    k.hull([(-0.6, 0.45, 0.92), (0.45, 0.45, 0.92), (-0.6, -0.4, 0.92), (0.5, -0.5, 0.92), (-0.4, 0.3, 1.14), (0.3, 0.3, 1.14), (-0.4, -0.3, 1.14), (0.3, -0.3, 1.14)])


def shin(b):
    """SHIN PLATES, the mech's left shin from the front: origin at the middle, z up, the knee at +1.3. Down the
    front three lapped tiers, the first with a framed dark window, the last flaring to the ankle; over the first
    a knee guard pointed upward; each side a long faceted plate bulging at the calf; an ankle skirt; the girder."""
    k, d = b["khaki"], b["gunmetal"]
    front = lambda z, y=0.62: F((0, y, z), (0, 1, 0.02), (0, 0, 1))
    k.prism(front(-0.95, 0.5), [(-0.5, -0.45), (0.5, -0.45), (0.3, 0.5), (-0.3, 0.5)], 0.16, 0.05)                                           # third tier, flaring
    k.prism(front(-0.15, 0.58), [(-0.27, -0.55), (0.27, -0.55), (0.33, 0.5), (-0.33, 0.5)], 0.16, 0.05)                                       # second
    k.prism(front(0.62, 0.66), [(-0.33, -0.5), (0.33, -0.5), (0.4, 0.36), (0.2, 0.56), (-0.2, 0.56), (-0.4, 0.36)], 0.16, 0.05)               # first
    d.box(front(0.6, 0.66) @ T((0, 0, 0.165)), (0.3, 0.36, 0.02))
    for x, w, h in ((0, 0.4, 0.05), (0, 0.4, 0.05)):
        pass
    for dx, dy, sx, sy in ((0, 0.2, 0.4, 0.05), (0, -0.2, 0.4, 0.05), (0.19, 0, 0.05, 0.42), (-0.19, 0, 0.05, 0.42)):
        k.box(front(0.6, 0.66) @ T((dx, dy, 0.175)), (sx, sy, 0.04))
    k.hull([(0, 0.95, 1.5), (0.42, 0.8, 1.05), (0.3, 0.92, 0.95), (0, 1.0, 0.9), (0.4, 0.5, 1.3), (0, 0.5, 1.5)], mirror=True)                # the knee guard
    for s in (-1, 1):
        k.hull([(s * 0.4, 0.62, 1.0), (s * 0.72, 0.3, 0.9), (s * 0.86, 0.25, 0.1), (s * 0.5, 0.66, 0.0), (s * 0.7, 0.3, -1.0), (s * 0.44, 0.56, -1.05),
                (s * 0.74, -0.4, 0.8), (s * 0.84, -0.4, 0.0), (s * 0.7, -0.4, -0.9), (s * 0.45, 0.2, 0.9), (s * 0.45, -0.4, 0.8), (s * 0.45, -0.4, -0.9), (s * 0.45, 0.2, -1.0)])
    k.hull([(0.5, 0.62, -1.15), (0.74, 0.2, -1.2), (0.62, 0.86, -1.6), (0.9, 0.2, -1.62), (0.74, -0.4, -1.2), (0.86, -0.4, -1.6), (0.3, 0.6, -1.15), (0.3, 0.9, -1.6)], mirror=True)   # the ankle skirt
    d.box(T((0, 0.0, -0.1)), (0.8, 0.8, 3.0))
    calf = b["khaki:calf"]
    for s in (-1, 1):                                                                                                       # the calf: a bulged mass each side of the rams' channel, which stays open down the back
        calf.hull([q for z, xo, yb in ((0.95, 0.72, -0.8), (0.2, 0.94, -1.14), (-0.5, 0.86, -1.02), (-1.05, 0.66, -0.74)) for q in ((s * xo, -0.3, z), (s * xo, yb + 0.25, z), (s * (xo - 0.22), yb, z), (s * 0.45, yb, z), (s * 0.45, -0.3, z))])
    calf.hull([(-0.47, -0.86, 0.95), (0.47, -0.86, 0.95), (-0.47, -1.16, 0.25), (0.47, -1.16, 0.25), (-0.47, -1.08, -0.1), (0.47, -1.08, -0.1), (-0.47, -0.8, 0.95), (0.47, -0.8, -0.1), (-0.47, -0.8, -0.1), (0.47, -0.8, 0.95)])   # a plate over the rams' upper half


# part_bench.py: per component (azimuth, elevation, margin, pitch of the part in degrees), the hero camera's distance
# for a part cropped from the hero view, the bench's height, and what a crop's traced mask outlines (concepts.json "masks").
VIEWS = {"hip": (15, -11, 0.8, 0), "knee": (90, 0, 0.8, 0), "foot": (-40, 9, 0.85, 0), "thigh": (14, -7, 0.85, 14), "shin": (14, 2, 0.9, -15)}
LENS = {"thigh": 200.0, "shin": 200.0}
GROUND = {"foot": 0.8, "thigh": 8.0}
WIRE = {"thigh": (18, 8, 0.85), "knee": (22, 6, 0.8)}   # part_bench MECH_CAGE_WIRE: where a part's free-cage shells are seen from, the front, a little aside and above
ARMOR = lambda name: not name.endswith((".gunmetal", ".machine", ".rubber", ".ribs"))  # noqa: E731
MASKS = {"thigh": lambda name: name.endswith(".plate"), "shin": lambda name: ARMOR(name) and not name.endswith(".calf"), "knee": lambda name: True, "foot": lambda name: True}
PARTS = {f.__name__: f for f in (hip, knee, foot, thigh, shin)}
