"""MCR-3's limbs and pelvis (concept sheet images/25.webp), second pass: each a function of a mechlib.Build drawn in
its own frame (x to the mech's right or, on a limb, outboard; y forward; z up) in the sheet's units. The upper body
is mcr3_body.py; weapons, hip, knee, ankle and hand come from the libraries and mcr3.py seats them.

A limb here is layers, as the hero view draws it: a dark core, and over it separate armour plates of real thickness
and different sizes, each on its own standoff, lapping the next one down. No limb is a box. The backs of the shins
are open, as the REAR view has them: two bare rams between the side plates.

Tools here, used by more than one part:
  plate(g, frame, w, h, t, corner)    a thick plate on a frame (z out of the face, y up), its rim chamfered
  poly(g, frame, outline, t)          the same of any convex outline
  ram(b, a, c, r)                     a bare ram from a to c: barrel, gland, bright rod, an eye at each end
PARTS: the parts by name, for a bench."""
import math

from mathutils import Matrix, Vector

import hardpoint as H
import mechlib as M

F, T = M.frame_at, Matrix.Translation
UP, FRONT, BACK = (0, 0, 1), (0, 1, 0), (0, -1, 0)
A, D = "khaki", "gunmetal"


def plate(g, frame, w, h, t=0.07, corner=0.08, chamfer=0.03):
    return g.prism(Matrix(frame), M.rect(w, h, corner), t, chamfer)


def poly(g, frame, outline, t=0.07, chamfer=0.03):
    return g.prism(Matrix(frame), outline, t, chamfer)


def ram(b, a, c, r=0.07, split=0.55):
    """A bare ram from a (the barrel's end) to c (the rod's): barrel, gland ring, bright rod, an eye and pin each end."""
    a, c = Vector(a), Vector(c)
    mid = a.lerp(c, split)
    g, m = b[D], b["machine"]
    g.rod(a, mid, r, 16)
    m.rod(a.lerp(c, split - 0.07), mid, r * 1.14, 16)
    b["steel"].rod(mid, c, r * 0.52, 12)
    for p in (a, c):
        g.box(T(p), (2.2 * r, 2.4 * r, 2.4 * r))
        m.cylinder(F(p, (1, 0, 0)), 0.5 * r, 3.4 * r, 10)
    return b


# --- pelvis ------------------------------------------------------------------------------------------------------------

def pelvis(b, drop=0.95):
    """Hero and FRONT views: the pelvis between the hip drums (the drums and the block they stand on are the library's
    rotary_hip). A cod hanging to a blunt wedge `drop` under the hip axis, in two lapped plates; a yoke over the top
    whose wings reach out over the drums; a rear cod. Origin: the middle of the hip axis."""
    k, g = b[A], b[D]
    g.box(T((0, 0, 0.0)), (0.5, 1.1, 1.1))
    k.hull([(0.43, 0.5, 0.42), (0.45, 0.66, 0.2), (0.45, 0.7, -0.4), (0.26, 0.56, -drop), (0.43, 0.4, 0.42), (0.26, 0.4, -drop)], mirror=True)
    plate(k, F((0, 0.69, -0.1), (0, 1, 0.03), UP), 0.72, 0.56, 0.07, (0.1, 0.1, 0.0, 0.0), 0.03)
    plate(k, F((0, 0.76, -0.14), (0, 1, 0.03), UP), 0.3, 0.3, 0.04, 0.05, 0.02)
    plate(k, F((0, 0.63, -0.69), (0, 1, -0.5), UP), 0.42, 0.34, 0.06, 0.06, 0.025)
    k.hull([(0.34, -0.5, 0.4), (0.36, -0.64, 0.2), (0.36, -0.66, -0.35), (0.2, -0.54, -0.82), (0.34, -0.4, 0.4), (0.2, -0.4, -0.82)], mirror=True)
    plate(k, F((0, -0.66, -0.08), (0, -1, 0.0), UP), 0.52, 0.5, 0.06, (0.08, 0.08, 0.0, 0.0), 0.025)
    for s in (-1, 1):                                                              # the yoke's wings, over the drums
        k.hull([(s * 0.3, 0.58, 0.46), (s * 0.3, 0.42, 0.64), (s * 0.98, 0.46, 0.44), (s * 0.98, 0.3, 0.58), (s * 0.3, -0.3, 0.64), (s * 1.0, -0.3, 0.58),
                (s * 0.3, 0.58, 0.4), (s * 1.0, 0.46, 0.38), (s * 0.3, -0.3, 0.56), (s * 1.0, -0.3, 0.5)])
        plate(k, F((s * 0.64, 0.38, 0.615), (s * 0.085, 0.75, 0.66), UP), 0.56, 0.2, 0.04, 0.04, 0.018)
    return b


# --- legs --------------------------------------------------------------------------------------------------------------

def thigh(b, length=1.82):
    """Hero and FRONT views, the thigh: a dark core and over it a tall front plate that stands up past the hip's
    axis, a shorter, thicker plate lapped over its lower half down to the knee (with a small raised panel), a
    clipped shield outboard with a raised inner panel, a plain plate inboard below the drum, and behind two short
    plates with a bare ram between them. Outboard is +x. Origin: the hip's axis; the knee is `length` down -z."""
    k, g = b[A], b[D]
    g.box(T((0, -0.02, -0.5 * length)), (0.5, 0.56, length - 0.5))
    poly(k, F((-0.1, 0.42, -0.48), (0, 1, 0.07), UP), [(-0.46, -0.65), (0.46, -0.65), (0.6, -0.2), (0.6, 0.47), (0.42, 0.65), (-0.42, 0.65), (-0.6, 0.47), (-0.6, -0.2)], 0.09)   # the tall front plate, widest at the hip
    poly(k, F((-0.07, 0.5, -length + 0.62), (0, 1, -0.08), UP), [(-0.4, -0.43), (0.4, -0.43), (0.54, -0.26), (0.5, 0.43), (-0.5, 0.43), (-0.54, -0.26)], 0.11, 0.04)   # the lower lap
    plate(k, F((-0.07, 0.6, -length + 0.66), (0, 1, -0.08), UP), 0.46, 0.44, 0.045, 0.05, 0.02)
    plate(k, F((0.0, 0.5, 0.0), (0, 1, 0.07), UP), 0.5, 0.26, 0.05, 0.04, 0.02)
    plate(k, F((0.4, 0.02, -0.85), (1, 0, 0), UP), 0.96, 1.4, 0.08, 0.26, 0.035)                               # the shield
    plate(k, F((0.48, 0.02, -0.85), (1, 0, 0), UP), 0.52, 0.8, 0.045, 0.12, 0.02)
    plate(k, F((-0.5, 0.0, -1.12), (-1, 0, 0), UP), 0.8, 0.9, 0.07, 0.16, 0.03)
    g.box(T((-0.36, 0.0, -1.12)), (0.3, 0.5, 0.7))
    plate(k, F((0, -0.4, -0.5), BACK, UP), 0.62, 0.5, 0.07, 0.1, 0.03)
    plate(k, F((0, -0.42, -length + 0.5), (0, -1, -0.06), UP), 0.7, 0.56, 0.08, (0.0, 0.0, 0.12, 0.12), 0.03)
    ram(b, (0, -0.36, -0.72), (0, -0.4, -length + 0.72), 0.06)
    H.bolt_grid(b["machine"], F((0, 0.52, -0.48), (0, 1, 0.07), UP), 0.72, 1.08, 2, 2, 0.022)
    return b


def shin(b, length=2.06):
    """Hero, FRONT, SIDE and REAR views, the shin (the knee's lames and the ankle's ram are the library's). A clipped
    guard plate over the knee's lames; a long
    front plate that widens toward the ankle; a thick skirt plate lapped over its foot, standing well proud; on each
    side a big clipped calf plate with a disc, high, and a lower guard plate; behind, nothing but two bare rams from
    under the knee to the heel and a cross-brace between the side plates: the REAR view's open pistons. Origin: the
    knee's axis; the ankle is `length` down -z."""
    k, g, m = b[A], b[D], b["machine"]
    z1 = -length
    g.box(T((0, -0.02, 0.5 * z1)), (0.46, 0.5, length - 0.5))
    poly(k, F((0, 0.52, z1 + 0.95), (0, 1, -0.03), UP), [(-0.43, -0.72), (0.43, -0.72), (0.31, 0.25), (0.27, 0.62), (-0.27, 0.62), (-0.31, 0.25)], 0.08)        # the long front plate
    plate(k, F((0, 0.6, z1 + 1.12), (0, 1, -0.03), UP), 0.3, 0.6, 0.04, 0.05, 0.02)
    plate(k, F((0, 0.6, z1 + 0.46), (0, 1, -0.22), UP), 1.02, 0.56, 0.11, (0.16, 0.16, 0.05, 0.05), 0.04)            # the skirt
    plate(k, F((0, 0.71, z1 + 0.44), (0, 1, -0.22), UP), 0.5, 0.3, 0.045, 0.05, 0.02)
    plate(k, F((0, 0.6, -0.16), (0, 1, 0.3), UP), 0.66, 0.7, 0.09, 0.2, 0.035)                                        # the knee's guard, over the lames
    plate(k, F((0, 0.69, -0.16), (0, 1, 0.3), UP), 0.3, 0.32, 0.04, 0.08, 0.02)
    for s in (-1, 1):
        plate(k, F((s * 0.42, -0.04, -0.82), (s, 0, 0), UP), 0.9, 1.06, 0.09, 0.27, 0.035)                             # the calf plate
        m.cylinder(F((s * 0.48, -0.04, -0.82), (s, 0, 0), UP) @ T((0, 0, 0.03)), 0.18, 0.06, 24)
        g.cylinder(F((s * 0.48, -0.04, -0.82), (s, 0, 0), UP) @ T((0, 0, 0.07)), 0.09, 0.04, 12)
        plate(k, F((s * 0.42, 0.08, z1 + 0.5), (s, 0, -0.1), UP), 0.84, 0.52, 0.07, (0.14, 0.05, 0.05, 0.14) if s > 0 else (0.05, 0.14, 0.14, 0.05), 0.03)
        ram(b, (s * 0.15, -0.36, -0.42), (s * 0.15, -0.5, z1 + 0.12), 0.075, 0.6)
    g.box(T((0, -0.34, -0.36)), (0.6, 0.2, 0.2))
    g.box(T((0, -0.3, z1 + 0.78)), (0.74, 0.08, 0.1))
    g.box(T((0, -0.3, -1.0)), (0.74, 0.08, 0.1))
    return b


TOE = 1.26  # how far the middle toe's tip stands ahead of the ankle's axis (SIDE view)


def foot(b, w=1.46, ankle=0.94):
    """Hero and FRONT views, the foot (the ankle's drum and wedges are the library's ankle_strut): a low sole block,
    an instep plate rising to the ankle, three toes, each a root block with a plate on its back and a lower tip
    block on a dark knuckle, the outer two turned out; two heel blocks. Origin: the ground under the ankle's axis."""
    k, g = b[A], b[D]
    hw = 0.5 * w
    k.hull([(hw - 0.08, 0.62, 0.0), (hw - 0.14, 0.5, 0.44), (hw - 0.2, -0.36, 0.44), (hw - 0.08, -0.52, 0.0)], mirror=True)
    plate(k, F((0, 0.5, 0.56), (0, 1, 0.9), FRONT), w - 0.56, 0.5, 0.09, (0.1, 0.1, 0.04, 0.04))
    g.box(T((0, 0.0, 0.5)), (w - 0.5, 0.6, 0.3))
    for i in (-1, 0, 1):
        tw = 0.46
        at = T((i * 0.48, 0.52, 0)) @ Matrix.Rotation(math.radians(-11.0 * i), 4, "Z")
        reach = TOE - 0.52 - 0.34 + (0.0 if i == 0 else -0.08)
        pts = ((-0.5 * tw, 0, 0), (0.5 * tw, 0, 0), (-0.5 * tw, 0.04, 0.58), (0.5 * tw, 0.04, 0.58), (-0.5 * tw, reach, 0), (0.5 * tw, reach, 0), (-0.45 * tw, reach - 0.08, 0.46), (0.45 * tw, reach - 0.08, 0.46))
        k.hull([at @ Vector(p) for p in pts])
        plate(k, at @ F((0, 0.5 * reach - 0.02, 0.52), (0, 0.12 / reach, 1), FRONT), tw - 0.1, reach - 0.16, 0.05, 0.05, 0.02)
        g.cylinder(at @ F((0, reach + 0.02, 0.15), (1, 0, 0), UP), 0.13, tw * 0.8, 14)
        pts = ((-0.43 * tw, reach + 0.03, 0), (0.43 * tw, reach + 0.03, 0), (-0.43 * tw, reach + 0.36, 0), (0.43 * tw, reach + 0.36, 0), (-0.4 * tw, reach + 0.05, 0.36), (0.4 * tw, reach + 0.05, 0.36), (-0.38 * tw, reach + 0.27, 0.26), (0.38 * tw, reach + 0.27, 0.26))
        k.hull([at @ Vector(p) for p in pts])
    for s in (-1, 1):
        k.hull([(s * 0.1, -0.45, 0), (s * hw, -0.45, 0), (s * 0.14, -0.98, 0), (s * (hw - 0.1), -0.98, 0), (s * 0.12, -0.5, 0.44), (s * (hw - 0.06), -0.5, 0.44), (s * 0.16, -0.88, 0.3), (s * (hw - 0.14), -0.88, 0.3)])
    return b


# --- arms --------------------------------------------------------------------------------------------------------------

def upper_arm(b, length=1.4):
    """Hero and FRONT views, the upper arm under the pauldron: a ribbed swivel under the shoulder, a dark column, and
    over it a clipped sleeve with a thick plate front and outboard and a thinner one behind. Outboard is +x.
    Origin: the shoulder's pivot; the elbow is `length` down -z."""
    k, g, m = b[A], b[D], b["machine"]
    g.box(T((0, 0, -0.5 * length)), (0.36, 0.42, length))
    g.cylinder(T((0, 0, -0.42)), 0.27, 0.3, 28)
    for z in (-0.33, -0.42, -0.51):
        m.cylinder(T((0, 0, z)), 0.295, 0.04, 28)
    top, foot = -0.62, -length + 0.16
    k.prism(F((0, 0, foot), UP, FRONT), M.rect(0.6, 0.7, 0.1), top - foot, 0.04)
    mid, h = 0.5 * (top + foot), top - foot
    plate(k, F((0, 0.35, mid), FRONT, UP), 0.48, h - 0.1, 0.07, (0.0, 0.0, 0.08, 0.08))
    plate(k, F((0.3, 0, mid), (1, 0, 0), UP), 0.56, h - 0.06, 0.07, 0.1)
    plate(k, F((0, -0.35, mid), BACK, UP), 0.44, h - 0.16, 0.05, 0.06)
    return b


def elbow(b, r=0.26):
    """Hero view, the left elbow: a drum on the pin with a stepped cap each end. Origin: the pin's middle, the pin along x."""
    g, m = b[D], b["machine"]
    g.cylinder(F((0, 0, 0), (1, 0, 0), UP), r, 0.6, 32)
    for s in (-1, 1):
        m.lathe(F((s * 0.3, 0, 0), (s, 0, 0), UP), [(0.0, 0.0), (r * 0.92, 0.0), (r * 0.92, 0.05), (r * 0.6, 0.08), (r * 0.6, 0.12), (r * 0.3, 0.14), (0.0, 0.14)], 28)
        m.bolts(F((s * 0.35, 0, 0), (s, 0, 0), UP), r * 0.76, 8, 0.018)
    return b


def forearm(b, length=1.2):
    """LEFT ARM inset and the hero view, the forearm: a dark core, a clipped sleeve, a long plate with clipped upper
    corners on each side and a shorter thick one on the front, and a stepped cuff at the wrist, wider than the
    sleeve. Origin: the elbow's axis; the wrist is `length` down -z."""
    k, g = b[A], b[D]
    g.box(T((0, 0, -0.5 * length)), (0.4, 0.48, length))
    top, foot = -0.3, -length + 0.06
    k.prism(F((0, 0, foot), UP, FRONT), M.rect(0.62, 0.74, 0.12), top - foot, 0.04)
    mid, h = 0.5 * (top + foot), top - foot
    for s in (-1, 1):
        plate(k, F((s * 0.31, 0, mid - 0.04), (s, 0, 0), UP), 0.64, h - 0.06, 0.07, (0.0, 0.0, 0.14, 0.14))
    plate(k, F((0, 0.37, mid - 0.08), FRONT, UP), 0.5, h - 0.24, 0.08, 0.08)
    plate(k, F((0, 0.45, mid - 0.12), FRONT, UP), 0.26, 0.3, 0.04, 0.04, 0.02)
    k.prism(F((0, 0, foot - 0.02), UP, FRONT), M.rect(0.78, 0.9, 0.12), 0.24, 0.04)
    return b


def feed_hoop(b, start, end, out, w=0.3, h=0.15, n=14):
    """Hero view and RIGHT ARM inset, behind the gun arm: the ribbed ammunition chute, a half hoop from the back of
    the autocannon's receiver (`start`) round behind and outboard of the elbow (`out`: the way it bulges) and up to
    the shoulder (`end`). Links by hardpoint.feed_chute; a clipped box where it enters the receiver."""
    a, c = Vector(start), Vector(end)
    e = (c - a).normalized()
    u = (Vector(out) - e * Vector(out).dot(e)).normalized()
    mid, r = (a + c) / 2, (c - a).length / 2
    pts = [mid + r * (-math.cos(math.pi * i / n) * e + math.sin(math.pi * i / n) * u) for i in range(n + 1)]
    H.feed_chute(b, pts, w, h, 0.13, up=tuple(e.cross(u)), teeth=True)
    for p in (a, c):
        b[D].box(F(p, e, tuple(u)), (w + 0.1, h + 0.12, 0.24))
    return b


PARTS = {f.__name__: f for f in (pelvis, thigh, shin, foot, upper_arm, elbow, forearm)}
