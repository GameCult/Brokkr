"""R-3's components (the operator's concept sheet, images/26.webp), each a function that draws itself into a
mechlib.Build in its own frame: x to the mech's right, y forward, z up, metres. r3.py stands them on the skeleton
skel3d.three_view() reads off the sheet's three elevations. A trunk part's origin is its lower joint; a limb part
hangs from its upper joint (z = 0) down to z = -length. A part drawn for one side is the RIGHT one (+x outboard);
r3.py mirrors it for the left.

R-3 is lean: thin frames carry the load and show, and the armour is many small plates stood off them. So every
limb here is a frame first (rails, rods, discs) and plates second, and no plate closes a limb all round.

Tools here that more than one part uses:

  plate      a faceted armour shell (brokkr_kitbash.shell through mechlib.shell_action), every ring and column a
             hard edge, faced by an outward hint instead of a `flip` worked out by hand
  rails      a limb's frame: two side rails and rungs between them
  disc       a stepped, bolted bearing cap on an axis
  leaf       the outline of a leaf-shaped guard as loft rings

Library parts used, each seated by r3.py: weapons_sensor.r3_sensor_turret (head), weapons_forearm.r3_forearm with
weapons_energy.r3_laser embedded (right forearm), joints.clevis_knee with the ram core's deep-knee four-bar,
joints.ankle_strut, hands.utility_hand."""
import json
import math

import bpy
from mathutils import Matrix, Vector

import fit
import hardpoint as H
import mechlib as M

F, T = M.frame_at, Matrix.Translation
RX, RY, RZ = H.RX, H.RY, H.RZ
P, P2, D = "r3", "r3_light", "gunmetal"     # plate, raised plate, mechanism


def paints():
    """R-3's paint (surface.paint), made once after mechlib.setup(): a grey olive drab, chipped dark, and a paler
    mix of it for the raised plates; `_fit` twins for small fittings. Build shades them flat, as armour."""
    import surface as S
    S.materials()
    for name, base in ((P, (0.04, 0.04, 0.027)), (P2, (0.056, 0.054, 0.038))):       # the sheet's plates are dark and grimy: these render two stops under Seraph's drab
        S.paint(name, base, wear=0.9, scratch=0.7, dust=0.45, grime=1.4)
        S.paint(name + "_fit", base, wear=0.3, dust=0.45, grime=1.4)
    M.Build.ARMOR = tuple(M.Build.ARMOR) + (P, P2)


# --- tools -------------------------------------------------------------------------------------------------------

def plate(b, tag, rings, out, mat=P, t=0.03, mirror=False, bevel=0.006, creases=None):
    """A faceted shell named <build>.<tag> from loft rings in the component's frame. `out` is any direction that
    leaves the plate's outer face (the component's frame): the shell is made, its reported facing read, and it is
    remade flipped if it faces the other way. Every inner ring and column is a hard edge unless `creases` is given."""
    name = f"{b.name}.{tag}"
    sheet = {"rings": [[[float(c) for c in p] for p in ring] for ring in rings], "mirror": mirror, "creases": fit.creased(rings, soft_rim=1.0) if creases is None else creases}
    obj = M.shell_action(name, sheet, b, mat, thickness=t, levels=1, bevel=bevel)
    facing = Vector(json.loads(getattr(bpy.context.window_manager, M.KB.RESULT))["facing"])
    st = M.STRETCH[name]
    want = Vector(((abs(st[0][0]) if mirror else st[0][0]) * out[0], st[1][1] * out[1], st[2][2] * out[2]))
    if facing.dot(want) < 0:
        sheet["flip"] = True
        obj = M.shell_action(name, sheet, b, mat, thickness=t, levels=1, bevel=bevel)
    return obj


def rails(g, length, gap=0.12, w=0.03, d=0.09, rungs=4, z0=0.0, y=0.0):
    """A limb's frame from z0 down to -length: two side rails `gap` apart, each w by d, and `rungs` between them."""
    for s in (-1, 1):
        g.box(T((s * gap / 2, y, 0.5 * (z0 - length))), (w, d, length + z0))
    for k in range(rungs):
        g.box(T((0, y, z0 - (k + 0.5) * (length + z0) / rungs)), (gap, 0.6 * d, 0.035))
    return g


def disc(b, at, r, t, bolts=8, mat=D):
    """A bearing cap along at's z: three steps and a ring of bolts."""
    b[mat].lathe(at, [(r, 0), (r, 0.45 * t), (0.78 * r, 0.55 * t), (0.78 * r, 0.8 * t), (0.42 * r, 0.8 * t), (0.42 * r, t), (0, t)], 28)
    if bolts:
        b["machine"].bolts(at @ T((0, 0, 0.5 * t)), 0.89 * r, bolts, 0.09 * r, 0.14 * t + 0.01)


def leaf(length, width, x=0.0, y=0.0, wrap=0.07, cant=0.0, stations=((0.0, 0.34), (0.07, 0.8), (0.3, 1.0), (0.72, 0.72), (1.0, 0.3)), flat=0.6):
    """Loft rings of a leaf-shaped guard standing in the fore-and-aft plane at x: `stations` are (fraction down its
    length, fraction of its width). Its section is a channel: a flat middle `flat` of the width, and the front and
    rear edges turned `wrap` back toward the limb (the side `wrap`'s sign is opposite to); `cant` leans the top
    outboard by that many metres. Rings run bottom to top."""
    rings = []
    for f, w in reversed(stations):
        z, half, lean = -f * length, 0.5 * w * width, cant * (1.0 - f)
        rings.append([(x + lean - wrap * w, y + half, z), (x + lean, y + flat * half, z), (x + lean, y - flat * half, z), (x + lean - wrap * w, y - half, z)])
    return rings


# --- the trunk ---------------------------------------------------------------------------------------------------

# The prow's stations up the spine, as fractions of the trunk's length (waist to neck): the front face's depth, the
# face's half width, the hull's half width at its back edges, the back edges' depth. Read off the front and side
# elevations; the face's two edges are the trunk's flow lines.
PROW = ((0.03, 0.5, 0.105, 0.155, 0.36), (0.1, 0.53, 0.12, 0.18, 0.36), (0.36, 0.53, 0.155, 0.27, 0.31), (0.66, 0.45, 0.19, 0.35, 0.22), (0.92, 0.20, 0.18, 0.33, 0.0))


def prow_at(s, L):
    """The prow's section at fraction s of the trunk: (z, face depth, face half width, hull half width, back depth)."""
    for (s0, *a), (s1, *c) in zip(PROW, PROW[1:]):
        if s <= s1 or s1 == PROW[-1][0]:
            k = (s - s0) / (s1 - s0)
            return (s * L, *(u + k * (v - u) for u, v in zip(a, c)))


def torso(b, L=1.12, shoulder=(0.58, 0.05, 0.86)):
    """R-3, hero, front and side views: the trunk. A slender spine of two rails with hoop ribs standing off it, and
    over its front a PROW: a long coffin-shaped hull of three facets, a narrow front face between two edges that
    run from the shoulders down and in toward the waist, and a shallow side facet each way (the side view shows the
    hull as a blade 0.2 m deep, the flank dark behind it). The face carries three raised plates of its own, stepped
    proud (collar, number, belly); each side facet three; behind each, on the frame, a clipped cheek plate the
    shoulder's drum comes through. The flanks behind the hull are open: ribs, a hanging unit, cables. Origin at the waist, z up the spine to the neck (`L`); `shoulder` is the shoulder pivot here."""
    d, st = b[D], b["machine"]
    for s in (-1, 1):                                                                # the spine: two rails, rungs, a neck block
        d.box(T((s * 0.075, -0.04, 0.5 * L)), (0.035, 0.13, L + 0.06))
    for k in range(7):
        d.box(T((0, -0.04, (k + 0.5) * L / 7)), (0.15, 0.08, 0.04))
    d.cylinder(T((0, -0.04, -0.02)), 0.13, 0.1, 24)                                  # the waist ring's upper race
    st.bolts(T((0, -0.04, 0.03)), 0.11, 12, 0.012)
    for k, s in enumerate((0.1, 0.27, 0.44, 0.61, 0.78, 0.93)):                      # hoop ribs out to the hull's back edges and round to the pack
        z, yf, wf, wt, yb = prow_at(s, L)
        for sx in (-1, 1):
            d.sweep([(sx * 0.07, -0.04, z), (sx * (wt - 0.02), -0.02, z), (sx * (wt - 0.015), yb - 0.02, z)], M.rect(0.028, 0.05), (0, 0, 1))
            d.sweep([(sx * (wt - 0.02), -0.02, z), (sx * (wt - 0.06), -0.17, z)], M.rect(0.022, 0.04), (0, 0, 1))
    rings = [[(0, yf, z), (wf, yf, z), (wt, yb, z)] for z, yf, wf, wt, yb in (prow_at(s, L) for s, *_ in PROW)]
    plate(b, "prow", rings, (0, 1, 0), t=0.035, mirror=True, bevel=0.008)
    for tag, s0, s1, inset, lift, mat in (("belly", 0.12, 0.34, 0.03, 0.022, P2), ("number", 0.38, 0.64, 0.028, 0.026, P), ("collar", 0.69, 0.89, 0.05, 0.03, P2)):
        face = []
        for s in (s0, s1):
            z, yf, wf, wt, yb = prow_at(s, L)
            face.append([(0, yf + lift, z), (wf - inset, yf + lift, z)])
        plate(b, tag, face, (0, 1, 0), mat=mat, t=0.02, mirror=True, bevel=0.004)
    for sx in (-1, 1):                                                               # the side facets' plates: flat, proud of the facet
        for s0, s1, lo, hi, mat in ((0.68, 0.9, 0.14, 0.92, P2), (0.39, 0.63, 0.16, 0.9, P), (0.12, 0.33, 0.2, 0.9, P2)):
            quad = []
            for s in (s0, s1):
                z, yf, wf, wt, yb = prow_at(s, L)
                a, c = Vector((sx * wf, yf, z)), Vector((sx * wt, yb, z))
                quad.append((a.lerp(c, lo), a.lerp(c, hi)))
            (p0, p1), (p2, p3) = quad
            n = (p1 - p0).cross(p2 - p0).normalized() * (-sx)
            n = n if n.y > 0 else -n
            b[mat].hull([p + n * k for p in (p0, p1, p2, p3) for k in (0.012, 0.04)])
            st.bolts(F((p0 + p1 + p2 + p3) / 4 + n * 0.04, n, (0, 0, 1)), 0.5 * min((p1 - p0).length, (p3 - p2).length) - 0.02, 4, 0.009, start=math.pi / 4)
    for sx in (-1, 1):                                                               # shoulder sockets: a drum each side on the frame, its race toward the arm
        x, y, z = shoulder
        d.cylinder(F((sx * (x - 0.2), y, z), (sx, 0, 0), (0, 0, 1)), 0.14, 0.12, 28)
        disc(b, F((sx * (x - 0.14), y, z), (sx, 0, 0), (0, 0, 1)), 0.16, 0.04, 10)
        d.box(T((sx * 0.2, 0.0, z)), (0.26, 0.12, 0.1))
        k8 = [(-0.2, 0.08), (-0.12, 0.17), (0.14, 0.17), (0.22, 0.06), (0.22, -0.12), (0.12, -0.2), (-0.12, -0.2), (-0.2, -0.1)]
        b[P].prism(F((sx * (x - 0.27), y - 0.01, z - 0.02), (sx, 0, 0), (0, 0, 1)), k8 if sx > 0 else [(-u, v) for u, v in reversed(k8)], 0.03, 0.01)   # the cheek plate
    z, yf, wf, wt, yb = prow_at(0.3, L)                                              # the right flank's hanging unit and the cables down both flanks
    H.slab_box(b[P], F((wt + 0.03, -0.04, z), (0, 0, 1), (0, 1, 0)), (0.12, 0.22, 0.3), 0.02, 0.012)
    d.box(T((wt - 0.03, -0.04, z + 0.1)), (0.1, 0.06, 0.05))
    for sx in (-1, 1):
        for k in range(3):
            y = -0.02 + 0.045 * k
            b["rubber"].sweep([(sx * 0.11, y, 0.05), (sx * 0.16, y + 0.02, 0.3 * L), (sx * 0.2, y, 0.62 * L), (sx * 0.14, y - 0.02, 0.9 * L)], M.rect(0.02, 0.02, 0.005), (0, 1, 0))
    d.lathe(T((0, -0.02, L - 0.04)), [(0.12, 0), (0.12, 0.04), (0.09, 0.06), (0.09, 0.1), (0.0, 0.1)], 20)   # the neck's seat


def backpack(b, L=1.12):
    """R-3, REAR EQUIPMENT (comms / cooling / power) inset and the rear view: three tall cases side by side on the
    spine's back, unequal in height and depth, on a cross frame, with a lower unit under them. The middle (power)
    is the tallest and narrowest, a raised strip down it and a hazard mark; the mech's left (cooling) carries a
    fin bank; the right (comms) is two stacked boxes, a drum and the long whip. Origin and axes as torso()."""
    k, k2, d = b[P], b[P2], b[D]
    for z in (0.3 * L, 0.62 * L, 0.9 * L):                                           # the cross frame the cases hang on
        d.box(T((0, -0.13, z)), (0.72, 0.05, 0.05))
    for sx in (-1, 1):
        d.box(T((sx * 0.3, -0.13, 0.6 * L)), (0.04, 0.04, 0.66 * L))
    back = lambda x, y, z: F((x, y, z), (0, -1, 0), (0, 0, 1))  # noqa: E731
    H.slab_box(k, F((0, -0.28, 0.62 * L), (0, 0, 1), (0, 1, 0)), (0.25, 0.26, 0.78 * L), 0.03, 0.015)                 # power: z 0.23 L to 1.01 L
    k2.prism(back(0, -0.41, 0.68 * L), M.rect(0.12, 0.5 * L, 0.02), 0.03, 0.008)
    b["accent_yellow"].prism(back(0, -0.44, 0.8 * L), [(0.045, -0.04), (0.0, 0.045), (-0.045, -0.04)], 0.004)
    for z in (0.3 * L, 0.36 * L):
        d.cylinder(back(0.0, -0.41, z), 0.035, 0.03, 12)
    H.slab_box(k, F((-0.29, -0.26, 0.6 * L), (0, 0, 1), (0, 1, 0)), (0.24, 0.22, 0.62 * L), 0.03, 0.015)              # cooling, on the mech's left
    H.heat_fins(d, F((-0.29, -0.385, 0.64 * L), (1, 0, 0), (0, 0, 1)), 0.03, 0.44 * L, 6, 0.034)
    H.louvres(d, back(-0.29, -0.37, 0.38 * L), 0.16, 0.1, 3, 0.03, 0.03)
    H.slab_box(k, F((0.3, -0.25, 0.72 * L), (0, 0, 1), (0, 1, 0)), (0.25, 0.2, 0.4 * L), 0.03, 0.015)                 # comms, on the right: two boxes, a drum
    H.slab_box(k2, F((0.3, -0.24, 0.42 * L), (0, 0, 1), (0, 1, 0)), (0.22, 0.18, 0.2 * L), 0.025, 0.012)
    d.cylinder(F((0.3, -0.36, 0.6 * L), (0, -1, 0), (0, 0, 1)), 0.055, 0.06, 16)
    H.bolt_grid(b["machine"], back(0.3, -0.35, 0.74 * L), 0.19, 0.26 * L, 2, 3, 0.01)
    d.box(T((0.36, -0.25, 0.94 * L)), (0.08, 0.08, 0.08))
    d.cylinder(T((0.36, -0.25, 0.94 * L + 0.1)), 0.022, 0.14, 10)
    b["frame"].rod((0.36, -0.25, 0.94 * L + 0.15), (0.37, -0.27, 0.94 * L + 0.8), 0.007, 6)                           # the whip
    H.slab_box(k, F((0, -0.3, 0.14 * L), (0, 0, 1), (0, 1, 0)), (0.5, 0.2, 0.2 * L), 0.03, 0.012)                     # the lower unit
    for sx in (-1, 1):
        d.cylinder(back(sx * 0.14, -0.4, 0.14 * L), 0.045, 0.03, 12)


def pelvis(b, half=0.39, drum=0.19):
    """R-3, hero and front views: the hips. A narrow dark block between two big hip drums whose stepped faces look
    outboard (the legs hang inboard of the faces, on the drums' rims); a lump either side on top; in front, in line
    with the prow and under a gap that shows the mechanism, the LOWER HULL: a prow of the same three facets, short,
    with its own raised face plate; a plate behind. Origin on the hip axis, mid-hips; `half` is a hip's x."""
    k, d = b[P], b[D]
    d.box(T((0, -0.02, 0.03)), (0.36, 0.3, 0.3))
    d.cylinder(F((0, 0, 0), (1, 0, 0), (0, 0, 1)), 0.07, 2 * half + 0.1, 16)
    d.cylinder(T((0, -0.04, 0.2)), 0.12, 0.1, 24)                                    # the waist ring's lower race
    b["machine"].lathe(T((0, -0.04, 0.24)), [(0.14, 0), (0.14, 0.02), (0.1, 0.02)], 28)
    for sx in (-1, 1):
        d.cylinder(F((sx * (half - 0.03), 0, 0), (sx, 0, 0), (0, 0, 1)), drum, 0.14, 32)
        H.ring(b[P2], F((sx * (half - 0.06), 0, 0), (sx, 0, 0), (0, 0, 1)), [(drum + 0.005, 0), (drum + 0.03, 0), (drum + 0.03, 0.11), (drum + 0.005, 0.11)], 32)   # the drum's painted band
        disc(b, F((sx * (half + 0.04), 0, 0), (sx, 0, 0), (0, 0, 1)), drum, 0.07, 12)
        b[P2].hull([(sx * x, y, z) for x in (0.13, 0.3) for y, z in ((-0.12, 0.17), (0.12, 0.17), (-0.09, 0.27), (0.09, 0.27))])   # the lumps on top
        d.box(T((sx * 0.22, 0.12, -0.02)), (0.08, 0.2, 0.08))                        # arms out to the lower hull
    rings = [[(0, yf, z), (wf, yf, z), (wt, yb, z)] for z, yf, wf, wt, yb in ((-0.33, 0.4, 0.068, 0.095, 0.2), (-0.27, 0.45, 0.074, 0.105, 0.18), (0.07, 0.465, 0.09, 0.125, 0.16), (0.12, 0.43, 0.085, 0.115, 0.16))]
    plate(b, "hull", rings, (0, 1, 0), t=0.022, mirror=True, bevel=0.006)
    plate(b, "face", [[(0, 0.474, -0.24), (0.048, 0.474, -0.24)], [(0, 0.489, 0.04), (0.066, 0.489, 0.04)]], (0, 1, 0), mat=P2, t=0.02, mirror=True, bevel=0.004)
    k.prism(F((0, -0.17, -0.04), (0, -1, 0), (0, 0, 1)), [(-0.17, 0.12), (-0.19, 0.02), (-0.1, -0.2), (0.1, -0.2), (0.19, 0.02), (0.17, 0.12)], 0.06, 0.015)   # the rear plate
    b["rubber"].sweep([(0.1, 0.1, 0.16), (0.14, 0.22, 0.22), (0.1, 0.3, 0.3)], M.rect(0.025, 0.025, 0.006), (1, 0, 0))


# --- legs --------------------------------------------------------------------------------------------------------

def thigh(b, L=0.8):
    """R-3, hero view: the thigh. A short frame of two rails from the hip drum's rim to the knee, and over its
    upper two thirds a box-section plate folded round front and both sides, a lip plate across its top and a
    raised panel on its front; the lower third is bare frame down to the knee. Hangs from the hip."""
    k, d = b[P], b[D]
    rails(d, L - 0.08, gap=0.13, w=0.035, d=0.1, rungs=4)
    d.box(T((0, 0, -0.02)), (0.2, 0.16, 0.16))
    section = lambda w, yb, yf, z: [(-0.5 * w, yb, z), (-0.5 * w, yf, z), (0.5 * w, yf, z), (0.5 * w + 0.01, yb - 0.03, z)]  # noqa: E731
    plate(b, "plate", [section(0.24, -0.07, 0.13, -0.62 * L - 0.04), section(0.29, -0.09, 0.15, -0.54 * L), section(0.3, -0.1, 0.155, -0.2), section(0.26, -0.08, 0.13, -0.15)], (0, 1, 0), t=0.03)
    b[P2].prism(F((0, 0.156, -0.38 * L - 0.02), (0, 1, 0), (0, 0, 1)), M.rect(0.2, 0.3 * L, 0.03), 0.02, 0.008)
    b[P2].prism(F((0, 0.13, -0.15), (0, 1, 0.5), (0, 0, 1)), M.rect(0.26, 0.1, 0.03), 0.03, 0.01)                     # the lip, under the drum
    b["machine"].bolts(F((0, 0.176, -0.38 * L - 0.02), (0, 1, 0), (0, 0, 1)), 0.1, 4, 0.01, start=math.pi / 4)


def shin(b, L=1.28):
    """R-3, hero and side views and the KNEE ASSEMBLY inset: the lower leg. Two thin rods the whole length from the
    knee's fork to the ankle, a sleeve block across them; a boxed kneecap plate at the top front; and behind the
    rods, on a bowed strut with two cross bars, a pair of large LEAF GUARDS, one outboard and one inboard, each a
    channelled leaf standing fore and aft 0.33 m behind the rods (the side view), canted so the tops stand apart: the calf. The rods show below the guards.
    Hangs from the knee."""
    k, d = b[P], b[D]
    for sx in (-1, 1):
        d.rod((sx * 0.06, 0.0, -0.2), (sx * 0.06, 0.0, -L + 0.06), 0.027, 12)
        b["steel"].rod((sx * 0.06, 0.0, -0.74 * L), (sx * 0.06, 0.0, -L + 0.1), 0.02, 12)
    d.box(T((0, 0, -0.26)), (0.2, 0.12, 0.14))
    d.box(T((0, 0, -0.56 * L)), (0.2, 0.1, 0.12))
    d.box(T((0, 0, -L + 0.08)), (0.22, 0.12, 0.1))
    k.hull([(sx * w, y, z) for sx in (-1, 1) for w, y, z in ((0.1, 0.1, -0.02), (0.12, 0.17, -0.12), (0.11, 0.16, -0.36), (0.08, 0.09, -0.42), (0.1, 0.06, -0.02), (0.08, 0.06, -0.4))])   # the kneecap box
    b[P2].prism(F((0, 0.168, -0.24), (0, 1, 0.03), (0, 0, 1)), M.rect(0.15, 0.2, 0.025), 0.016, 0.006)
    bow = [(0, -0.05, -0.16), (0, -0.3, -0.3), (0, -0.36, -0.62), (0, -0.24, -0.9), (0, -0.02, -1.02)]
    d.sweep(bow, M.rect(0.04, 0.05), (1, 0, 0))
    for y, z in ((-0.14, -0.5), (-0.1, -0.8)):                                       # struts from the rods back to the bow
        d.sweep([(0, 0, z), (0, y - 0.2, z + 0.03)], M.rect(0.03, 0.035), (1, 0, 0))
    for y, z in ((-0.32, -0.36), (-0.33, -0.74)):
        d.box(T((0, y, z)), (0.3, 0.045, 0.045))
    for tag, sx in (("guard_out", 1), ("guard_in", -1)):
        rings = leaf(0.86, 0.44, x=sx * 0.16, y=-0.33, wrap=sx * 0.06, cant=sx * 0.04, stations=((0.0, 0.5), (0.07, 0.84), (0.3, 1.0), (0.72, 0.74), (1.0, 0.45)), flat=0.45)
        for ring in rings:
            for i, p in enumerate(ring):
                ring[i] = (p[0], p[1], p[2] - 0.12)
        plate(b, tag, rings, (sx, 0, 0), t=0.018, bevel=0.005)
    plate(b, "front", [[(-0.07, 0.03, -0.64 * L), (-0.055, 0.065, -0.64 * L), (0.055, 0.065, -0.64 * L), (0.07, 0.03, -0.64 * L)], [(-0.085, 0.03, -0.6 * L), (-0.07, 0.08, -0.6 * L), (0.07, 0.08, -0.6 * L), (0.085, 0.03, -0.6 * L)],
                        [(-0.085, 0.03, -0.42 * L), (-0.07, 0.08, -0.42 * L), (0.07, 0.08, -0.42 * L), (0.085, 0.03, -0.42 * L)]], (0, 1, 0), mat=P2, t=0.024)
    b["rubber"].sweep([(0.03, -0.1, -0.05), (0.04, -0.2, -0.16), (0.03, -0.16, -0.3), (0.02, -0.04, -0.3)], M.rect(0.022, 0.022, 0.005), (1, 0, 0))


def foot(b, drop=0.42, toes=((0.0, 0.64), (128.0, 0.5), (-128.0, 0.5))):
    """R-3, FOOT DESIGN (three-toed stability) inset and the side view: a tripod. Under the ankle's wide axle a hub
    block; from it three toes, one forward and two back and out (`toes`: degrees from forward, length), each a
    two-piece wedge with a knuckle pin where it breaks, a sole pad, and an armour plate on each piece. Origin at
    the ankle pin, `drop` above the ground; world axes."""
    k, d = b[P], b[D]
    d.cylinder(F((0, 0, 0), (1, 0, 0), (0, 0, 1)), 0.05, 0.44, 16)
    for x in (-0.2, -0.07, 0.07, 0.2):
        d.cylinder(F((x, 0, 0), (1, 0, 0), (0, 0, 1)), 0.1 if abs(x) < 0.1 else 0.085, 0.05, 24)
    d.hull([(sx * w, y, z) for sx in (-1, 1) for w, y, z in ((0.1, -0.1, -0.02), (0.1, 0.1, -0.02), (0.15, -0.16, -drop + 0.14), (0.15, 0.16, -drop + 0.14))])
    for angle, length in toes:
        at = RZ(-angle)
        a, m, e = 0.1, 0.5 * length, length
        za, zm, ze = -drop + 0.27, -drop + 0.2, -drop + 0.1
        d.hull([at @ Vector((sx * w, y, z)) for sx in (-1, 1) for w, y, z in ((0.08, a, za), (0.08, a, -drop + 0.05), (0.1, m, zm), (0.1, m, -drop + 0.02))])
        d.hull([at @ Vector((sx * w, y, z)) for sx in (-1, 1) for w, y, z in ((0.095, m + 0.02, zm), (0.095, m + 0.02, -drop + 0.02), (0.075, e, ze), (0.075, e, -drop))])
        d.cylinder(at @ F((0, m + 0.01, zm - 0.07), (1, 0, 0), (0, 0, 1)), 0.05, 0.24, 12)
        slope1, slope2 = Vector((0, za - zm, m - a)).normalized(), Vector((0, zm - ze, e - m)).normalized()
        k.prism(at @ F((0, 0.5 * (a + m), 0.5 * (za + zm) + 0.004), slope1, (0, 1, 0)), M.rect(0.23, 0.86 * (m - a), 0.03), 0.035, 0.012)
        b[P2].prism(at @ F((0, 0.5 * (m + e) + 0.02, 0.5 * (zm + ze) + 0.004), slope2, (0, 1, 0)), M.rect(0.21, 0.84 * (e - m), (0.02, 0.02, 0.06, 0.06)), 0.035, 0.012)
        for sx in (-1, 1):
            k.prism(at @ F((sx * 0.1, 0.5 * (m + e) + 0.02, 0.5 * (zm + ze) - 0.05), (sx, 0, 0), (0, 1, 0.0)), M.rect(0.1, 0.7 * (e - m), 0.02), 0.02, 0.006)
        b["rubber"].box(at @ T((0, 0.5 * (m + e), -drop + 0.012)), (0.17, 0.9 * (e - m), 0.024))


# --- arms --------------------------------------------------------------------------------------------------------

def pauldron(b, top=False):
    """R-3, hero view: the shoulder's box. An open-bottomed armour box over the upper arm's head, clipped along its
    top edges, a raised panel on its outer face and one on its front; with `top`, the small equipment block the
    right shoulder carries on its roof. Hangs on the shoulder pivot, which is the upper arm's head."""
    k, d = b[P], b[D]
    x0, x1, y0, y1, z0, z1 = -0.12, 0.14, -0.2, 0.2, -0.3, 0.12
    arch = lambda x, i: [(x, y0 + i, z0), (x, y0 + i, z1 - 0.05), (x, y0 + 0.05 + i, z1 - i), (x, y1 - 0.05 - i, z1 - i), (x, y1 - i, z1 - 0.05), (x, y1 - i, z0)]  # noqa: E731
    plate(b, "box", [arch(x0, 0.0), arch(x1 - 0.03, 0.0), arch(x1, 0.03)], (0.3, 0, 1), t=0.028)
    b[P2].prism(F((x1 - 0.005, 0.0, -0.1), (1, 0, 0), (0, 0, 1)), M.rect(0.3, 0.3, 0.03), 0.02, 0.008)               # the outer face's panel closes the box
    b[P2].prism(F((0.01, y1, -0.1), (0, 1, 0), (0, 0, 1)), M.rect(0.18, 0.26, 0.025), 0.018, 0.006)
    b["machine"].bolts(F((x1 + 0.015, 0.0, -0.1), (1, 0, 0), (0, 0, 1)), 0.17, 4, 0.01, start=math.pi / 4)
    d.cylinder(F((-0.06, 0, 0), (1, 0, 0), (0, 0, 1)), 0.11, 0.1, 20)
    d.box(T((0.0, 0, -0.08)), (0.1, 0.1, 0.2))
    if top:
        H.slab_box(k, F((0.0, -0.04, z1 + 0.06), (0, 0, 1), (0, 1, 0)), (0.2, 0.22, 0.12), 0.02, 0.01)
        d.cylinder(F((0.0, 0.08, z1 + 0.06), (0, 1, 0), (0, 0, 1)), 0.035, 0.04, 12)


def upper_arm(b, L=0.69):
    """R-3, hero view: the upper arm. Two thin rails from the shoulder to the elbow's twin discs, a short armour
    sleeve of three faces round their middle with a raised panel, and the rails bare above and below it. Hangs
    from the shoulder pivot."""
    k, d = b[P], b[D]
    x = 0.0
    for s in (-1, 1):
        d.box(T((x + s * 0.055, 0, -0.5 * L)), (0.028, 0.07, L))
    for z in (-0.22, -0.5 * L, -L + 0.14):
        d.box(T((x, 0, z)), (0.11, 0.05, 0.035))
    section = lambda w, dp, z: [(x - 0.5 * w, -0.5 * dp, z), (x - 0.5 * w + 0.01, 0.5 * dp, z), (x + 0.5 * w, 0.5 * dp, z), (x + 0.5 * w + 0.01, -0.5 * dp, z)]  # noqa: E731
    plate(b, "sleeve", [section(0.2, 0.22, -0.74 * L), section(0.23, 0.25, -0.68 * L), section(0.23, 0.25, -0.48 * L), section(0.2, 0.22, -0.42 * L)], (0.4, 1, 0), t=0.026)
    b[P2].prism(F((x + 0.123, 0, -0.58 * L), (1, 0, 0), (0, 0, 1)), M.rect(0.17, 0.14 * L, 0.02), 0.016, 0.006)
    for s in (-1, 1):                                                                # the elbow: a pin and a disc each side
        disc(b, F((x + s * 0.075, 0, -L), (s, 0, 0), (0, 0, 1)), 0.085, 0.04, 6)
    d.cylinder(F((x, 0, -L), (1, 0, 0), (0, 0, 1)), 0.05, 0.16, 16)
    b["rubber"].sweep([(x - 0.02, -0.05, -0.12), (x - 0.04, -0.1, -0.4 * L), (x - 0.02, -0.07, -0.86 * L)], M.rect(0.018, 0.018, 0.004), (1, 0, 0))


def forearm(b, L=0.89):
    """R-3, LEFT MANIPULATOR (utility hand) inset and the front view: the left forearm (drawn as a right one and
    mirrored). Two rails from the elbow to a wrist cuff, and a plated sleeve that widens toward the wrist: an
    outer plate and a front plate, each split in two along the arm, a raised strip on the outer one. The hand is
    hands.utility_hand, seated by r3.py under the cuff. Hangs from the elbow."""
    k, d = b[P], b[D]
    x = 0.0
    for s in (-1, 1):
        d.box(T((x + s * 0.05, 0, -0.5 * L)), (0.026, 0.065, L - 0.1))
    for z in (-0.16, -0.5 * L, -L + 0.16):
        d.box(T((x, 0, z)), (0.1, 0.045, 0.03))
    section = lambda w, dp, z: [(x - 0.5 * w + 0.02, -0.5 * dp, z), (x - 0.5 * w, 0.5 * dp, z), (x + 0.5 * w, 0.5 * dp, z), (x + 0.5 * w + 0.01, -0.5 * dp, z)]  # noqa: E731
    plate(b, "upper", [section(0.2, 0.2, -0.47 * L), section(0.21, 0.21, -0.42 * L), section(0.18, 0.19, -0.16 * L), section(0.16, 0.17, -0.12 * L)], (0.4, 1, 0), t=0.024)
    plate(b, "lower", [section(0.2, 0.2, -0.88 * L), section(0.25, 0.24, -0.82 * L), section(0.23, 0.23, -0.52 * L), section(0.2, 0.2, -0.49 * L)], (0.4, 1, 0), t=0.024)
    b[P2].prism(F((x + 0.125, 0, -0.67 * L), (1, 0, 0), (0, 0, 1)), M.rect(0.15, 0.24 * L, 0.02), 0.016, 0.006)
    d.cylinder(T((x, 0, -L + 0.05)), 0.08, 0.1, 20)                                  # the wrist's cuff ring
    b["machine"].bolts(T((x, 0, -L + 0.0)), 0.065, 8, 0.008)
