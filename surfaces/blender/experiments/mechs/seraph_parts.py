"""SERAPH's components, each built to its inset or region of the concept sheet (images/30.webp), one function per
component. A function takes a mechlib.Build (a Geo per material on a host) and draws in that host's frame, in
metres at the sheet's 9.8 m: x to the mech's right, y forward, z up, unless its docstring says otherwise.
part_bench.py builds one alone and renders it from the inset's side; compare.py sets it beside the crop.
VIEWS: per component (azimuth, elevation, margin, pitch of the part in degrees) for the bench.
The pauldron, chest and thigh plates are brokkr_kitbash.shell sheets (M.shell_action), cut by cut_many and framed by ribs:
they are objects on the host, not geometry in the Build. Their rings are placed by fit.py from outlines traced on the
sheet (concepts.json "outlines"), and compare.py scores each against its crop's traced mask (MASKS below)."""
import math
from mathutils import Matrix, Vector
import fit
import mechlib as M

F, T = M.frame_at, Matrix.Translation
RX = lambda deg: Matrix.Rotation(math.radians(deg), 4, "X")
RY = lambda deg: Matrix.Rotation(math.radians(deg), 4, "Y")
RZ = lambda deg: Matrix.Rotation(math.radians(deg), 4, "Z")
ALONG_Y = F((0, 0, 0), (0, 1, 0), (0, 0, 1))                # a frame whose z is the host's y: lathes and prisms that run forward

VIEWS = {"cockpit": (0, 20, 0.52, 0), "battery": (24, 2, 0.78, 0), "cannon": (-20, 2, 0.6, -20), "emitter": (-32, 0, 0.66, -32),
         "cooling": (174, 3, 0.8, 0), "hip": (15, -11, 0.8, 0), "knee": (90, 0, 0.8, 0), "foot": (-40, 9, 0.85, 0),
         "chest": (20, -19, 0.8, 0), "pauldron": (8, -21, 0.85, 0), "thigh": (14, -7, 0.85, 14), "shin": (14, 2, 0.9, -15)}
# The last four are crops of the hero view, so their camera is the hero camera's direction onto that part of the
# assembled build (seraph.py: 18 degrees round to the left, 17 m off, its eye 2.4 m up, so it looks up 19 degrees at
# the chest and 21 at the left pauldron), and their pitch is the lean of the limb the part rides. An inset's camera
# is the inset's own: it gives the part's detail. Where a part stands and what covers it is the full-figure views'.
LENS = {"chest": 200.0, "pauldron": 200.0, "thigh": 200.0, "shin": 200.0}   # the hero camera's distance, on a part alone
GROUND = {"foot": 0.8, "chest": 12.0, "pauldron": 12.0, "thigh": 8.0}      # the bench's height for a part: the foot stands on the ground; a part seen from below is held clear of it
ARMOR = lambda name: not name.endswith((".gunmetal", ".machine", ".rubber", ".ribs", ".amber", ".glow_blue"))  # noqa: E731
MASKS = {"pauldron": ARMOR, "chest": lambda name: ARMOR(name) and ".lame" not in name, "thigh": ARMOR, "shin": ARMOR,   # what a crop's traced mask outlines (concepts.json "masks")
         "knee": lambda name: True, "foot": lambda name: True}
MIRROR = Matrix.Diagonal((-1.0, 1.0, 1.0, 1.0))
FRAMES = {"pauldron": (-118, -14, 0.6, ("pauldron.gunmetal", "pauldron.shield"))}   # (azimuth, elevation, margin, objects hidden): a second bench view, from inboard and below, of the frame a plate stands on


def amber():
    if "amber" not in M.MATS:
        M.material("amber", (0.02, 0.01, 0.0), 0.0, 0.3, emission=((1.0, 0.3, 0.04), 2.5))
    return "amber"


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


def cockpit(b):
    """COCKPIT / SENSOR CLUSTER. Origin at the neck. A low, broad faceted helm (a flat crown panel, three brow facets,
    a facet down each side), under the brow a wide dark face with two slanted amber eyes, a jaw block and cables, set
    down into the chest's gorget: a plate rising to each shoulder and a front plate carrying a small framed hatch."""
    k = b["khaki"]
    k.hull([(0.36, 0.2, 0.78), (0.42, -0.5, 0.74), (0.44, 0.9, 0.36), (0.94, 0.52, 0.3), (1.04, -0.3, 0.32), (0.52, -0.95, 0.34),
            (0.44, 0.88, 0.16), (0.94, 0.5, 0.1), (1.04, -0.3, 0.0), (0.54, -0.96, 0.0), (0.96, 0.2, 0.0)], mirror=True)
    k.prism(T((0, -0.14, 0.765)) @ RX(-3.3), [(-0.3, -0.3), (0.3, -0.3), (0.26, 0.3), (-0.26, 0.3)], 0.025, 0.012)            # the crown's panel
    k.prism(F((0, 0.56, 0.585), (0, 0.42, 0.7), (0, 1, 0)), [(-0.3, -0.22), (0.3, -0.22), (0.36, 0.26), (-0.36, 0.26)], 0.02, 0.01)   # the brow's centre panel
    for s in (-1, 1):                                                                                                       # cheek guards beside the face
        k.hull([(s * 0.78, 0.62, 0.2), (s * 1.0, 0.36, 0.16), (s * 0.84, 0.66, -0.4), (s * 1.04, 0.36, -0.44), (s * 1.0, 0.0, 0.1), (s * 1.04, 0.0, -0.44)])
    d = b["gunmetal"]
    d.hull([(0.72, 0.6, 0.26), (0.72, 0.1, 0.26), (0.66, 0.7, -0.1), (0.7, 0.1, -0.5), (0.4, 0.78, -0.5)], mirror=True)       # the face
    d.box(T((0, 0.84, -0.26)), (0.26, 0.18, 0.4))                                                                           # the jaw block
    d.box(T((0, 0.9, -0.1)), (0.36, 0.08, 0.07))
    for s in (-1, 1):
        d.box(T((s * 0.42, 0.76, -0.32)) @ RZ(-18 * s), (0.24, 0.14, 0.24))
        for j in range(3):
            d.rod((s * (0.17 + 0.08 * j), 0.82, -0.08), (s * (0.28 + 0.11 * j), 0.74, -0.5), 0.025, 8)
        b[amber()].box(T((s * 0.34, 0.69, 0.06)) @ RY(14 * s), (0.3, 0.03, 0.05))                                            # the eyes
    for s in (-1, 1):                                                                                                       # the gorget: a plate rising to each shoulder
        k.hull([(s * 1.1, 1.05, -0.46), (s * 2.3, 0.8, 0.1), (s * 2.3, -0.7, 0.3), (s * 1.16, -0.7, 0.1), (s * 1.08, 0.3, -0.2),
                (s * 1.1, 1.05, -1.1), (s * 2.3, 0.8, -1.1), (s * 2.3, -0.7, -1.1), (s * 1.16, -0.7, -1.1)])
    k.hull([(1.1, 1.05, -0.5), (0.7, 1.42, -0.62), (1.1, 1.05, -1.2), (0.7, 1.5, -1.2), (1.1, 0.6, -0.5)], mirror=True)       # the front plate
    hatch = F((0, 1.455, -0.86), (0, 1, 0.14), (0, 0, 1))
    k.prism(hatch, M.rect(0.44, 0.38, 0.03), 0.035, 0.012)
    d.box(hatch @ T((0, 0.09, 0.04)), (0.26, 0.07, 0.03))
    k.prism(hatch @ T((0, -0.03, 0.035)), M.rect(0.32, 0.15, 0.02), 0.02, 0.008)


def battery(b):
    """RIGHT SHOULDER MISSILE BATTERY. Origin at the middle of the mouth, firing along y. A thick-walled cowl, an
    arch of five slabs from the upper left over the top and down the right, a floor slab, a cap slab lapped over
    the top; in its dark mouth six launch tubes, two columns of three, the right column a little lower, each a
    pipe with a bright lip and a missile nose; on the left a flat door plate swung part open."""
    b.to_host = MIRROR                              # drawn with the arch on the right; on the sheet it is inboard
    k, d = b["khaki"], b["gunmetal"]
    R, depth, t = 0.9, 1.4, 0.2
    angles = [150, 110, 70, 30, -10, -50]
    for a0, a1 in zip(angles, angles[1:]):
        p0, p1 = (Vector((math.cos(math.radians(a)) * R * 1.05, 0, math.sin(math.radians(a)) * R)) for a in (a0, a1))
        mid, chord = (p0 + p1) / 2, (p1 - p0)
        k.prism(T(mid + Vector((0, -0.5 * depth, 0))) @ RY(-math.degrees(math.atan2(chord.z, chord.x))) @ RX(-90) @ T((0, 0, 0)), M.rect(chord.length + 0.1, t, 0.03), depth, 0.03)
    k.prism(T((0.0, -0.5 * depth, -0.8)) @ RX(-90), M.rect(1.6, t, 0.03), depth, 0.03)                                    # the floor
    k.prism(T((-0.2, -0.5 * depth - 0.1, 0.98)) @ RY(5) @ RX(-90), M.rect(2.0, 0.14, 0.03), depth * 0.86, 0.03)                # the cap, lapped over the top
    d.box(T((0.05, -0.1, 0.02)), (1.5, 0.9, 1.5))                                                                          # the liner
    for col, x in enumerate((-0.16, 0.3)):
        for row in range(3):
            z = 0.42 - 0.43 * row - 0.1 * col
            at = T((x, -0.45, z)) @ ALONG_Y
            d.tube(at, 0.185, 0.155, 0.85)
            b["machine"].lathe(at @ T((0, 0, 0.84)), [(0.158, 0), (0.158, 0.025), (0.192, 0.025), (0.192, 0)], 32)
            b["rubber"].lathe(at @ T((0, 0, 0.05)), [(0.14, 0), (0.14, 0.2), (0.06, 0.36), (0, 0.38)], 20)
            b[amber()].cylinder(at @ T((0, 0, 0.44)), 0.035, 0.02, 12)
    door = T((-1.0, 0.5 * depth - 0.1, -0.02)) @ RZ(-24)                                                                   # hinged on its left edge
    k.prism(door @ T((0.36, 0, 0)) @ RX(-90), M.rect(0.72, 1.2, 0.06), 0.1, 0.03)
    d.rod(door @ Vector((0, 0.02, -0.5)), door @ Vector((0, 0.02, 0.5)), 0.04, 10)
    k.hull([(-0.95, -0.6, 0.55), (-0.95, 0.3, 0.5), (-0.95, 0.3, -0.75), (-0.95, -0.6, -0.75), (-0.8, -0.6, 0.6), (-0.8, 0.3, 0.55), (-0.8, 0.3, -0.75), (-0.8, -0.6, -0.75)])   # the left wall, behind the door


def cannon(b):
    """RIGHT FOREARM BALLISTIC CANNON. Origin at the breech, the bore along y. One turned barrel: a jacket with
    raised bands and six rails, a collar, a necked sleeve with four lugs, a flared muzzle shroud with a stepped
    mouth and an inner liner; over the breech the vambrace's two plates and a clamp."""
    R, L = 0.32, 3.4
    d = b["gunmetal"]
    d.lathe(ALONG_Y, [(0.9 * R, 0), (0.9 * R, 0.05 * L), (R, 0.06 * L), (R, 0.5 * L), (1.12 * R, 0.51 * L), (1.12 * R, 0.56 * L), (0.95 * R, 0.575 * L), (0.95 * R, 0.77 * L), (1.1 * R, 0.79 * L),
                      (1.18 * R, 0.83 * L), (1.18 * R, 0.965 * L), (1.1 * R, L), (0.8 * R, L), (0.8 * R, 0.975 * L), (0.66 * R, 0.975 * L), (0.66 * R, 0.93 * L), (0.52 * R, 0.93 * L), (0.52 * R, 0.4 * L), (0, 0.4 * L)], 48)
    for z in (0.16, 0.3, 0.44, 0.66, 0.88):
        d.lathe(ALONG_Y @ T((0, 0, z * L)), [((1.19 if z > 0.8 else 0.96 if z > 0.6 else 1.0) * R, 0), ((1.225 if z > 0.8 else 0.99 if z > 0.6 else 1.03) * R, 0.004 * L), ((1.225 if z > 0.8 else 0.99 if z > 0.6 else 1.03) * R, 0.016 * L), ((1.19 if z > 0.8 else 0.96 if z > 0.6 else 1.0) * R, 0.02 * L)], 48)
    for j in range(6):
        a = math.radians(60 * j + 30)
        d.box(Matrix.Rotation(a, 4, "Y") @ T((1.01 * R, 0.29 * L, 0)), (0.035, 0.36 * L, 0.09))
    for j in range(4):
        a = math.radians(90 * j + 45)
        d.box(Matrix.Rotation(a, 4, "Y") @ T((0.98 * R, 0.7 * L, 0)), (0.07, 0.07 * L, 0.14))
    for j in range(8):
        a = math.radians(45 * j)
        d.box(Matrix.Rotation(a, 4, "Y") @ T((1.19 * R, 0.9 * L, 0)), (0.03, 0.05 * L, 0.1))
    k = b["khaki"]
    k.hull([(0.52, -0.5, 0.36), (0.46, 0.7, 0.46), (0.3, -0.5, 0.72), (0.26, 0.6, 0.76), (0.58, -0.5, -0.1), (0.52, 0.55, -0.02)], mirror=True)      # the vambrace over the breech
    k.hull([(0.32, 0.5, 0.52), (0.28, 1.0, 0.46), (0.18, 0.5, 0.7), (0.16, 0.95, 0.6), (0.36, 0.6, 0.3), (0.32, 1.0, 0.34)], mirror=True)          # its beak
    d.box(T((0, 1.0, 0.44)), (0.3, 0.06, 0.14))
    d.box(T((0, 0.8, 0.3)), (0.3, 0.4, 0.14))


def emitter(b):
    """LEFT FOREARM ENERGY EMITTER. Origin at the back, firing along y. A long box of slab walls with clipped
    corners, open at the mouth; each side a framed recess of nine louvres; the mouth two nested frames stepping
    in to a stack of emitter cells; a rail along the top, a clamp block at the back, a chin frame under the mouth."""
    k, d = b["khaki"], b["gunmetal"]
    L, w, h, t = 2.5, 1.0, 1.25, 0.09
    for s in (-1, 1):
        d.prism(T((s * (0.5 * w - t), 0, 0)) @ F((0, 0, 0), (s, 0, 0), (0, 0, 1)), M.rect(L, h - 0.24, 0.0), t, 0.02) if False else None
        d.box(T((s * (0.5 * w - 0.5 * t), 0.5 * L, 0)), (t, L, h - 0.26))                                                    # side walls
        d.box(T((0, 0.5 * L, s * (0.5 * h - 0.5 * t))), (w - 0.26, L, t))                                                    # roof and floor
        for u in (-1, 1):                                                                                                   # the clipped corners
            d.box(T((s * (0.5 * w - 0.09), 0.5 * L, u * (0.5 * h - 0.09))) @ RY(45 * s * u), (0.2, L, t))
        side = F((s * 0.5 * w, 0.48 * L, 0.0), (s, 0, 0), (0, 0, 1))                                                        # x along the box, y up
        for y in (-0.36, 0.36):
            d.box(side @ T((0, y, 0.03)), (0.62 * L, 0.07, 0.06))
        for x in (-0.31 * L, 0.31 * L):
            d.box(side @ T((x, 0, 0.03)), (0.07, 0.79, 0.06))
        for j in range(9):
            d.box(side @ T((0, -0.28 + 0.07 * j, 0.012)) @ RX(25), (0.58 * L, 0.05, 0.02))
    d.box(T((0, 0.02, 0)), (w - 0.2, 0.04, h - 0.2))                                                                        # the back
    for i, (fw, fh, y, ft) in enumerate(((w + 0.14, h + 0.14, L - 0.12, 0.16), (w - 0.28, h - 0.3, L - 0.26, 0.1))):         # the mouth's frames
        for s in (-1, 1):
            d.box(T((s * (0.5 * fw - 0.5 * ft), y, 0)), (ft, 0.24, fh))
            d.box(T((0, y, s * (0.5 * fh - 0.5 * ft))), (fw, 0.24, ft))
    for j in range(5):
        d.box(T((0, L - 0.5, -0.3 + 0.15 * j)), (0.34, 0.2, 0.09))
        b["glow_blue"].box(T((0, L - 0.39, -0.3 + 0.15 * j)), (0.2, 0.02, 0.03))
    d.box(T((0, L - 0.5, 0)), (0.12, 0.3, 0.86))
    d.box(T((0, 0.55 * L, 0.5 * h + 0.06)), (0.3, 0.8 * L, 0.12))                                                           # the top rail
    for y in (0.3, 0.55, 0.8):
        d.box(T((0, y * L, 0.5 * h + 0.14)), (0.4, 0.12, 0.08))
    d.box(T((0, L - 0.2, -0.5 * h - 0.1)), (0.6, 0.5, 0.16))                                                                # the chin frame
    d.box(T((0, L - 0.02, -0.5 * h - 0.02)), (0.76, 0.08, 0.28))
    d.hull([(0.56, -0.4, 0.7), (0.5, 0.3, 0.74), (0.62, -0.4, -0.5), (0.58, 0.25, -0.4), (0.3, -0.4, 0.86), (0.28, 0.28, 0.86)], mirror=True)       # the clamp block: the forearm's end


def cooling(b):
    """REAR COOLING ASSEMBLIES. Origin between the two units at mid-height; they face -y, toed out 8 degrees. Each a
    tall housing open to the rear: two thick side walls with a clipped outer rear edge and a row of bolts, a
    stepped cap of two blocks, a clipped foot; in the recess a dark back plate, eleven vertical fins, two
    riser pipes and cross wires. A ribbed spine stands between them."""
    k, d = b["khaki"], b["gunmetal"]
    Hh, w, dep = 3.1, 1.2, 0.8
    for s in (-1, 1):
        at = T((s * 0.86, 0, 0)) @ RZ(8 * s)
        for u in (-1, 1):
            xo, xi = u * 0.5 * w, u * (0.5 * w - 0.24)
            pts = [(xi, -0.5 * dep), (xi, 0.5 * dep), (xo, 0.5 * dep), (xo, -0.5 * dep + 0.12), (xo - u * 0.1, -0.5 * dep)]
            k.hull([(x, y, z) for x, y in pts for z in (-0.5 * Hh, 0.5 * Hh)], at)
            for j in range(9):
                d.cylinder(at @ T((u * (0.5 * w - 0.14), -0.5 * dep - 0.01, -0.5 * Hh + 0.2 + j * (Hh - 0.4) / 8)) @ RX(90), 0.03, 0.03, 6)
        k.hull([(x, y, z) for x in (-0.5 * w, 0.5 * w) for y in (-0.5 * dep, 0.5 * dep) for z in (0.5 * Hh,)] + [(x, y, 0.5 * Hh + 0.3) for x in (-0.5 * w + 0.1, 0.5 * w - 0.1) for y in (-0.5 * dep + 0.1, 0.5 * dep)], at)
        k.hull([(x, y, 0.5 * Hh + 0.3) for x in (-0.32, 0.32) for y in (-0.2, 0.3)] + [(x, y, 0.5 * Hh + 0.52) for x in (-0.26, 0.26) for y in (-0.14, 0.26)], at)
        k.hull([(x, y, -0.5 * Hh) for x in (-0.5 * w, 0.5 * w) for y in (-0.5 * dep, 0.5 * dep)] + [(x, y, -0.5 * Hh - 0.34) for x in (-0.5 * w + 0.22, 0.5 * w - 0.22) for y in (-0.5 * dep + 0.2, 0.5 * dep)], at)
        d.box(at @ T((0, 0.2, 0)), (w - 0.4, 0.1, Hh))
        for j in range(11):
            d.box(at @ T((-0.3 + 0.06 * j, -0.05, 0)), (0.016, 0.4, Hh - 0.1))
        for x in (-0.14, 0.14):
            b["machine"].rod(at @ Vector((x, -0.3, -0.5 * Hh + 0.05)), at @ Vector((x, -0.3, 0.5 * Hh - 0.05)), 0.035, 10)
        for j in range(14):
            z = -0.5 * Hh + 0.15 + j * (Hh - 0.3) / 13
            d.rod(at @ Vector((-0.36, -0.27, z)), at @ Vector((0.36, -0.27, z)), 0.01, 6)
    track(d, (0, -0.1, -1.4), (0, -0.1, 1.5), 0.36, 12, 0.3, (0, -1, 0))
    for s in (-1, 1):
        d.box(T((s * 0.2, 0.1, 0.0)), (0.06, 0.4, 3.0))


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
    rim = [(-0.62, -0.8), (0.14, -0.95), (0.64, -0.4), (0.64, 0.5), (0.16, 0.8), (-0.62, 0.44)]                                # the knee cap, in the cap's own frame
    cap = F((-0.42, 0.7, -0.5), (-0.75, 0.66, 0), (0, 0, 1))
    k.hull([(x, y, 0) for x, y in rim] + [(x * 0.62, y * 0.62, 0.26) for x, y in rim] + [(x, y, -0.2) for x, y in rim], cap)
    ringed_disc(b["gunmetal"], cap @ T((0.34, -0.66, 0.1)), 0.12, 0.08)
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


def corrugated(g, points, r, pitch=0.09):
    """A ribbed hose through points: a core rod with a collar every `pitch`."""
    points = [Vector(q) for q in points]
    for a, b in zip(points, points[1:]):
        g.rod(a, b, 0.86 * r, 12)
        n = max(1, int((b - a).length / pitch))
        for j in range(n):
            g.cylinder(F(a.lerp(b, (j + 0.5) / n), b - a), 1.12 * r, 0.5 * pitch, 14)
    return g


def block_sheet(front, back):
    """The sheet of a boxed block standing proud of a plate: `front` is its face's corners (bottom then top, each
    in ring order), `back` the same four where the block meets the plate. A 4 x 4 loft draped over the box: the
    middle quad is the face, creased all round; the four sides run back from it to a rim on the plate."""
    (fa, fb), (fc, fd) = [[Vector(p) for p in row] for row in front]
    (ba, bb), (bc, bd) = [[Vector(p) for p in row] for row in back]
    third = lambda p, q: p.lerp(q, 1 / 3)  # noqa: E731
    rings = [[ba, third(ba, bb), third(bb, ba), bb], [third(ba, bc), fa, fb, third(bb, bd)], [third(bc, ba), fc, fd, third(bd, bb)], [bc, third(bc, bd), third(bd, bc), bd]]
    return {"rings": [[list(p) for p in ring] for ring in rings],
            "creases": [{"ring": 1, "from": 1, "to": 2, "weight": 1.0}, {"ring": 2, "from": 1, "to": 2, "weight": 1.0},
                        {"column": 1, "from": 1, "to": 2, "weight": 1.0}, {"column": 2, "from": 1, "to": 2, "weight": 1.0},
                        *({"point": [i, j], "weight": 1.0} for i in (1, 2) for j in (1, 2))]}  # a closed loop of creases rounds into a disc unless its corners are pinned


def chest(b):
    """CHEST PLATES. Origin at the middle of the chest; the plates' lower edge is z = -0.7. One breast shell,
    mirrored, its rings placed by fit.wrap from the crop's traced outline and a side outline (concepts.json
    "outlines"): a flat centre panel between two creases, a pectoral facet each side, a flank, a brow line where
    the upper facets lean back to the collar. Every facet is planar and 0.4 m or more across, so the wall is 0.14 m.
    Cut into it: two slots in the upper facet, a break under the number, a seam and a ring mark on the right
    pectoral. On the mech's left a boxed pectoral block standing proud, a shell of its own with a recessed panel.
    A row of five vent teeth under the front edge; a sternum block hung below; under that the dark
    abdomen column with three stacked lames and a ribbed hose each side."""
    k, d = b["khaki"], b["gunmetal"]
    front, side, az, el = fit.load("seraph", "chest.breast")
    rings = fit.wrap(front, side, az, el, [(-0.7, 1.25, -0.4), (-0.1, 1.1), 0.32, (0.95, 0.85, 0.88)], flat=0.42, chamfer=0.3, flare=0.06)
    breast = {"mirror": True, "flip": True, "rings": rings, "creases": fit.creased(rings)}
    name = b.name + ".breast"
    M.shell_action(name, breast, b, "khaki", thickness=0.14, levels=1, bevel=0.014)
    yf = rings[1][0][1]
    upper = {"direction": [0, -1.0, -1.0]}
    M.cuts_action(name, [
        {"name": name + ".slot_a", "part": "box", "params": "width=0.2; height=0.3; depth=0.03", "origin": [-0.34, 2.9, 2.55], **upper},
        {"name": name + ".slot_b", "part": "box", "params": "width=0.2; height=0.3; depth=0.03", "origin": [-0.08, 2.9, 2.55], **upper},
        {"name": name + ".break", "part": "slab", "params": "gap=0.025; length=0.7; depth=0.03", "origin": [0, 3, -0.4], "direction": [0, -1, 0], "up": [1, 0, 0]},
        {"name": name + ".mark", "part": "cyl", "params": "r=0.075; depth=0.025", "origin": [0.3, 3, 0.05], "direction": [0, -1, 0]},
    ])
    hw = rings[1][1][0]
    block = b.name + ".pectoral"                                                                                           # the left pectoral block
    M.shell_action(block, block_sheet([[(-hw - 0.08, yf + 0.16, -0.3), (-hw - 0.7, yf - 0.2, -0.32)], [(-hw - 0.1, yf + 0.1, 0.26), (-hw - 0.7, yf - 0.26, 0.24)]],
                                      [[(-hw, yf - 0.2, -0.42), (-hw - 0.86, yf - 0.7, -0.44)], [(-hw - 0.02, yf - 0.3, 0.38), (-hw - 0.86, yf - 0.8, 0.36)]]), b, "khaki", thickness=0.08, levels=1, bevel=0.012)
    for j in range(5):
        k.box(T((-0.44 + 0.22 * j, yf - 0.1, -0.78)), (0.13, 0.12, 0.14))
    d.box(T((0, yf - 0.18, -0.78)), (1.1, 0.1, 0.12))
    sternum = lambda x0, y0, z0, x1, y1, z1: {"mirror": True, "flip": True, "rings": [  # noqa: E731  a hung block: a front face and a flank each side
        [[0, y1, z1], [x1, y1, z1], [x1, 0.5, z1]], [[0, y0, z0], [x0, y0, z0], [x0, 0.5, z0]]], "creases": [{"column": 1, "from": 0, "to": 1, "weight": 1.0}]}
    M.shell_action(b.name + ".sternum", sternum(0.5, yf - 0.1, -0.7, 0.4, yf - 0.2, -1.1), b, "khaki", thickness=0.12, levels=1, bevel=0.012)
    d.hull([(0.6, -0.5, -0.4), (0.6, 0.75, -0.4), (0.45, -0.4, -2.3), (0.45, 0.6, -2.3)], mirror=True)                                      # the abdomen column
    for j in range(3):
        z = -1.36 - 0.3 * j
        lame = {"mirror": True, "flip": True, "rings": [[[0, 0.86 - 0.05 * j, z - 0.24], [0.32 - 0.03 * j, 0.86 - 0.05 * j, z - 0.24], [0.32 - 0.03 * j, 0.5, z - 0.26]],
                                                        [[0, 0.92 - 0.05 * j, z + 0.02], [0.36 - 0.03 * j, 0.92 - 0.05 * j, z + 0.02], [0.36 - 0.03 * j, 0.5, z]]],
                "creases": [{"column": 1, "from": 0, "to": 1, "weight": 1.0}]}
        M.shell_action(f"{b.name}.lame{j}", lame, b, "khaki", thickness=0.06, levels=1, bevel=0.01)
    for s in (-1, 1):
        corrugated(d, [(s * 0.95, 0.7, -0.5), (s * 0.85, 0.9, -0.95), (s * 0.62, 0.86, -1.5), (s * 0.5, 0.66, -2.0)], 0.13)
        corrugated(d, [(s * 1.25, 0.5, -0.5), (s * 1.1, 0.62, -1.1), (s * 0.7, 0.5, -1.9)], 0.09)


def pauldron(b, arm=False):
    """SHOULDER PAULDRON, the mech's left: outboard is -x; origin at the shoulder's pivot, which is the cap's inboard
    edge. One cap shell, a dome of planar facets: its section (inboard edge, crown, shoulder line, outer face,
    lower rim) is the crop's traced outline, and a side outline lowers it to a brow fore and aft (fit.arch). Facets
    0.5 m and more across carry a 0.16 m wall. Its lower rim is stepped into a tab by a notch; a panel line and a
    slot down the outer face. In front, the emblem's shield: a six-sided plate of its own hung before the shoulder,
    its outline the crop's, bent down its middle. Under the cap its frame: three ribs with lightening holes."""
    front, side, az, el = fit.load("seraph", "pauldron.cap")
    rings = fit.arch(front, side, az, el, [("in", 0.45), ("top", 0.32), ("top", 1.02), ("out", 0.25), ("out", -0.44)], [1.1, 0.7, 0.0, -0.7, -1.1], plan=[0.9, 0.98, 1.0, 0.98, 0.9])
    cap = {"rings": rings, "creases": fit.creased(rings)}
    name = b.name + ".cap"
    M.shell_action(name, cap, b, "khaki", thickness=0.16, levels=1, bevel=0.016)
    side_ray = {"direction": [1, 0, 0], "up": [0, 0, 1]}
    M.cuts_action(name, [
        {"name": name + ".line_a", "part": "slab", "params": "gap=0.03; length=0.8; depth=0.03", "origin": [-4, 0.3, -0.05], **side_ray},
        {"name": name + ".slot", "part": "box", "params": "width=0.16; height=0.4; depth=0.05", "origin": [-4, -0.2, 0.1], **side_ray},
        {"name": name + ".notch", "part": "box", "params": "width=0.5; height=0.3; depth=0.5", "origin": [-4, 0.28, -0.6], **side_ray},     # through the rim: what is left beside it is a tab
    ])
    M.ribs_action(name, [{"origin": [0, y, 0], "normal": [0, 1, 0]} for y in (0.45, -0.05, -0.55)], standoff=0.03, depth=0.14, thickness=0.03, holes=0.34, posts=0.45, post_r=0.022)
    front, side, az, el = fit.load("seraph", "pauldron.shield")
    y0 = 1.2
    at = lambda px, py, dy=0.0: fit.back((px - 500) * front_scale, (120 - py) * front_scale, y0 + dy, az, el)  # noqa: E731  a pixel of the crop, at the shield's depth
    front_scale = 9.8 / 758
    rows = [[(500, 155), (530, 171), (563, 163)], [(492, 135), (532, 137), (568, 138)], [(490, 112), (528, 112), (556, 112)], [(500, 90), (524, 90), (545, 90)]]
    shield = {"rings": [[at(px, py, (0.0, 0.07, -0.12)[j]) for j, (px, py) in enumerate(row)] for row in rows],
              "creases": [{"column": 1, "from": 0, "to": 3, "weight": 0.9}]}
    plate = b.name + ".shield"
    M.shell_action(plate, shield, b, "khaki", thickness=0.14, levels=2, bevel=0.016)
    M.cuts_action(plate, [{"name": plate + ".bracket", "part": "slot", "params": "width=0.3; height=0.06; depth=0.04", "origin": [-0.42, 4, -0.95], "direction": [0, -1, 0]},
                          {"name": plate + ".bolt", "part": "cyl", "params": "r=0.05; depth=0.04", "origin": [-0.75, 4, -0.5], "direction": [0, -1, 0]}])
    d = b["gunmetal"]
    d.box(T((-0.5, 0.95, -0.45)), (0.5, 0.4, 0.3))                                                                          # the shield's bracket to the frame
    if arm:
        upper_arm(b, Matrix.Translation((-0.55, 0, 0)))


def upper_arm(b, at=Matrix.Identity(4)):
    """The upper arm under a pauldron, hanging along -z from the shoulder's pivot: what the cap covers, two boxed
    tiers, a ringed elbow disc on each side and a ribbed strip down the front between them."""
    k, d = b["khaki"], b["gunmetal"]
    d.box(at @ T((0.05, -0.1, 0.1)), (1.2, 1.4, 1.0))
    k.hull([(x, y, z) for x in (-0.45, 0.45) for y in (-0.5, 0.42) for z in (-0.5,)] + [(x, y, -1.15) for x in (-0.4, 0.4) for y in (-0.46, 0.4)], at)
    k.hull([(x, y, -1.2) for x in (-0.37, 0.37) for y in (-0.44, 0.38)] + [(x, y, -1.75) for x in (-0.33, 0.33) for y in (-0.4, 0.34)], at)
    d.box(at @ T((0, 0.0, -2.0)), (0.6, 0.6, 0.6))
    for x in (-1, 1):                                                                                                       # the elbow's discs stand on its sides: its axis runs across the arm, as the hero view has it
        ringed_disc(d, at @ F((x * 0.3, 0.0, -2.1), (x, 0, 0), (0, 0, 1)), 0.3, 0.14)
    track(d, at @ Vector((0, 0.36, -1.72)), at @ Vector((0, 0.36, -2.5)), 0.3, 6, 0.1, (0, 1, 0))


def thigh(b):
    """THIGH PLATE, the mech's left thigh from the front: outboard is -x; origin at the plate's middle, z up. One
    tall front shell, mirrored, its rings placed by fit.wrap from the crop's traced outline: a flat front between
    two creases, a facet each side turning back along the leg, its top edge leaning back; a 0.13 m wall. Over its
    lower part a second shell, the lapped plate with its centre notch; down the outboard side a strip plate turned
    back along the leg. It straddles the hip's axis: the hip stands 0.1 m above its middle."""
    front, side, az, el = fit.load("seraph", "thigh.plate")
    rings = fit.wrap(front, side, az, el, [(-1.03, 0.82, -0.88), -0.5, 0.05, 0.7, (1.03, 0.8, 0.7)], flat=0.5, chamfer=0.3, flare=0.03)
    main = {"mirror": True, "flip": True, "rings": rings, "creases": fit.creased(rings)}
    name = b.name + ".plate"
    M.shell_action(name, main, b, "khaki", thickness=0.13, levels=1, bevel=0.014)
    yf = rings[1][0][1]
    M.cuts_action(name, [{"name": name + ".line", "part": "slab", "params": "gap=0.025; length=0.5; depth=0.03", "origin": [0, 3, 0.32], "direction": [0, -1, 0], "up": [1, 0, 0]},
                         {"name": name + ".flank_a", "part": "slab", "params": "gap=0.025; length=0.8; depth=0.03", "origin": [-3, 0.4, 0.3], "direction": [1, 0, 0], "up": [0, 0, 1]}])
    hw = rings[1][1][0]
    lower = {"mirror": True, "flip": True, "rings": [[[0, yf + 0.1, -0.98], [hw + 0.02, yf + 0.1, -0.98], [hw + 0.14, yf - 0.12, -0.98]],
                                                     [[0, yf + 0.1, -0.45], [hw + 0.02, yf + 0.1, -0.45], [hw + 0.14, yf - 0.12, -0.45]]],
             "creases": [{"column": 1, "from": 0, "to": 1, "weight": 1.0}]}
    over = b.name + ".lower"
    M.shell_action(over, lower, b, "khaki", thickness=0.09, levels=1, bevel=0.012)
    M.cuts_action(over, [{"name": over + ".tab", "part": "box", "params": "width=0.3; height=0.24; depth=0.3", "origin": [0, 3, -0.52], "direction": [0, -1, 0]}])
    edge_x = rings[2][3][0]
    strip = {"rings": [[[-edge_x - 0.08, yf - 0.22, z0], [-edge_x - 0.12, yf - 0.62, z1]] for z0, z1 in ((-0.6, -0.7), (0.55, 0.45))]}
    edge = b.name + ".strip"
    M.shell_action(edge, strip, b, "khaki", thickness=0.1, levels=1, bevel=0.012)
    M.cuts_action(edge, [{"name": f"{edge}.bolt{j}", "part": "cyl", "params": "r=0.045; depth=0.03", "origin": [-3, yf - 0.4, z], "direction": [1, 0, 0]} for j, z in enumerate((0.25, -0.35))])


def shin(b, part="all", gland=-0.13):
    """SHIN PLATES, the mech's left shin from the front: origin at the middle, z up, the knee at +1.3. Down the
    front three lapped tiers, the first with a framed dark window, the last flaring to the ankle; over the first
    a knee guard pointed upward; each side a long faceted plate bulging at the calf; an ankle skirt; the girder.
    part: "all" is the sheet's shin on a rigid girder. Over a load strut (mechlib.oleo_shin) it is built in two:
    "upper" rides the shin (the knee guard, the first tier, the side plates, the girder down to the gland at z=`gland`,
    and the second tier with a gate cut up its middle from its lower edge to the gland: the piston shows in the gate);
    "lower" rides the strut's fork (the third tier, set back so it laps under the second and rises in the gate as the
    strut closes); "skirt" rides the ankle's cross, below the pitch pin (the ankle skirt as a wedge in front and a slab
    each side that pass outside the side plates), so it pitches with the foot and does not sweep through the toes."""
    k, d = b["khaki"], b["gunmetal"]
    front = lambda z, y=0.62: F((0, y, z), (0, 1, 0.02), (0, 0, 1))
    if part == "all":
        k.prism(front(-0.95, 0.5), [(-0.5, -0.45), (0.5, -0.45), (0.3, 0.5), (-0.3, 0.5)], 0.16, 0.05)                                       # third tier, flaring
        k.prism(front(-0.15, 0.58), [(-0.27, -0.55), (0.27, -0.55), (0.33, 0.5), (-0.33, 0.5)], 0.16, 0.05)                                   # second
        k.hull([(0.5, 0.62, -1.15), (0.74, 0.2, -1.2), (0.62, 0.86, -1.6), (0.9, 0.2, -1.62), (0.74, -0.4, -1.2), (0.86, -0.4, -1.6), (0.3, 0.6, -1.15), (0.3, 0.9, -1.6)], mirror=True)   # the ankle skirt
        d.box(T((0, 0.0, -0.1)), (0.8, 0.8, 3.0))
    if part == "lower":
        k.prism(front(-0.95, 0.4), [(-0.5, -0.45), (0.5, -0.45), (0.33, 0.35), (-0.33, 0.35)], 0.16, 0.05)                                   # third tier: under the second, clear of the gland when the strut is closed
        return
    if part == "skirt":
        k.hull([(0.5, 0.58, -1.15), (0.5, 0.7, -1.15), (0.62, 0.58, -1.6), (0.62, 0.94, -1.6)], mirror=True)                                # the ankle skirt: a wedge in front
        for s in (-1, 1):                                                                                                                # and a slab each side, outside the side plates
            k.hull([(s * 0.76, 0.62, -1.15), (s * 0.84, 0.62, -1.15), (s * 0.76, -0.4, -1.2), (s * 0.84, -0.4, -1.2), (s * 0.88, 0.9, -1.6), (s * 0.96, 0.9, -1.6), (s * 0.88, -0.4, -1.6), (s * 0.96, -0.4, -1.6),
                    (s * 0.5, 0.7, -1.15), (s * 0.62, 0.94, -1.6)])
        return
    if part == "upper":
        g, half = gland + 0.15, 0.13                                    # the gate: to the gland, as wide as shows the piston's middle
        edge = lambda y: 0.27 + 0.06 * (y + 0.55) / 1.05                 # the second tier's half width at a height on it
        for s in (-1, 1):
            strip = [(s * half, -0.55), (s * edge(-0.55), -0.55), (s * edge(g), g), (s * half, g)]
            k.prism(front(-0.15, 0.58), strip if s > 0 else strip[::-1], 0.16, 0.05)
        k.prism(front(-0.15, 0.58), [(-edge(g), g), (edge(g), g), (0.33, 0.5), (-0.33, 0.5)], 0.16, 0.05)
        top = 1.4
        d.box(T((0, 0.0, 0.5 * (top + gland + 0.1))), (0.8, 0.8, top - gland - 0.1))
    k.prism(front(0.62, 0.66), [(-0.33, -0.5), (0.33, -0.5), (0.4, 0.36), (0.2, 0.56), (-0.2, 0.56), (-0.4, 0.36)], 0.16, 0.05)               # first
    d.box(front(0.6, 0.66) @ T((0, 0, 0.165)), (0.3, 0.36, 0.02))
    for dx, dy, sx, sy in ((0, 0.2, 0.4, 0.05), (0, -0.2, 0.4, 0.05), (0.19, 0, 0.05, 0.42), (-0.19, 0, 0.05, 0.42)):
        k.box(front(0.6, 0.66) @ T((dx, dy, 0.175)), (sx, sy, 0.04))
    k.hull([(0, 0.95, 1.5), (0.42, 0.8, 1.05), (0.3, 0.92, 0.95), (0, 1.0, 0.9), (0.4, 0.5, 1.3), (0, 0.5, 1.5)], mirror=True)                # the knee guard
    for s in (-1, 1):
        k.hull([(s * 0.4, 0.62, 1.0), (s * 0.72, 0.3, 0.9), (s * 0.86, 0.25, 0.1), (s * 0.5, 0.66, 0.0), (s * 0.7, 0.3, -1.0), (s * 0.44, 0.56, -1.05),
                (s * 0.74, -0.4, 0.8), (s * 0.84, -0.4, 0.0), (s * 0.7, -0.4, -0.9), (s * 0.45, 0.2, 0.9), (s * 0.45, -0.4, 0.8), (s * 0.45, -0.4, -0.9), (s * 0.45, 0.2, -1.0)])


PARTS = {f.__name__: f for f in (cockpit, battery, cannon, emitter, cooling, hip, knee, foot, chest, pauldron, thigh, shin)}
