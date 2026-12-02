"""MCR-3's own components (concept sheet images/25.webp), each a function of a mechlib.Build drawn in its own frame
(x to the mech's right, y forward, z up, metres) and benched alone by part_bench.py (MECH_SET=mcr3).

The sheet's character line is the shoulder belt: one straight band at a single height, pauldron face to chest glacis
to pauldron face, every block a rectangle with clipped corners, the hooded head notched into the band's top edge.
belt(), hood() and pauldron() carry it; BELT gives the band's own lines for the flow-line sheet.

Every armour mass is a closed block (Geo.hull or Geo.prism) and every raised plate is its own prism standing proud of
the block it lies on, so plates lap and step. Weapons (launcher, ammo box, autocannon, emitter) and the hip, knee,
ankle and hand mechanisms are the libraries' (weapons_*.py, joints.py, hands.py); mcr3.py seats them.

Tools here, used by more than one part:
  plate(g, frame, w, h, t, corner)     a raised plate on a face: frame's z out of the face, y up
  slab(g, lo, hi, corner, axis)        a box between two corners with its edges clipped along one axis
  tri(g, frame, size)                  the sheet's downward triangle marking, as stencil geometry
PARTS, VIEWS, GROUND, LENS: part_bench's tables."""
import math

from mathutils import Matrix, Vector

import mechlib as M
import hardpoint as H

F, T = M.frame_at, Matrix.Translation
UP, DOWN, FRONT, BACK = (0, 0, 1), (0, 0, -1), (0, 1, 0), (0, -1, 0)
A, D, S = "khaki", "gunmetal", "stencil"


def plate(g, frame, w, h, t=0.05, corner=0.06, chamfer=0.018):
    """A raised plate w across and h up on a face, t proud, its corners clipped (one number or four from the
    bottom left) and its rim chamfered. Returns g."""
    return g.prism(Matrix(frame), M.rect(w, h, corner), t, chamfer)


def slab(g, lo, hi, corner=0.08, axis="x", chamfer=0.03, scale=1.0):
    """A block between corners lo and hi whose four edges along `axis` are clipped by `corner`: the sheet's
    clipped rectangle, drawn out along that axis (toward + of it, the far end scaled by `scale`)."""
    lo, hi = Vector(lo), Vector(hi)
    c, size = (lo + hi) / 2, hi - lo
    if axis == "x":
        frame, outline, depth = F((lo.x, c.y, c.z), (1, 0, 0), UP), M.rect(size.y, size.z, corner), size.x
    elif axis == "y":
        frame, outline, depth = F((c.x, lo.y, c.z), (0, 1, 0), UP), M.rect(size.x, size.z, corner), size.y
    else:
        frame, outline, depth = F((c.x, c.y, lo.z), (0, 0, 1), FRONT), M.rect(size.x, size.y, corner), size.z
    return g.prism(frame, outline, depth, chamfer, scale)


def tri(g, frame, size=0.3):
    """The sheet's marking: a hollow triangle, point down, on a frame (z out, y up)."""
    frame = Matrix(frame)
    for k in range(3):
        a0, a1 = math.radians(90 + 120 * k + 180), math.radians(90 + 120 * (k + 1) + 180)
        p0, p1 = Vector((math.cos(a0), math.sin(a0), 0)) * size * 0.58, Vector((math.cos(a1), math.sin(a1), 0)) * size * 0.58
        mid, d = (p0 + p1) / 2, (p1 - p0)
        g.box(frame @ T(mid) @ Matrix.Rotation(math.atan2(d.y, d.x), 4, "Z") @ T((0, 0, 0.004)), (d.length + 0.03, 0.035, 0.008))
    return g


# --- the shoulder belt: chest, head, pauldrons -----------------------------------------------------------------------

# The belt's section, front to back (y, z), z from its bottom edge: the lower face's foot, the band's bottom crease,
# the band's top (the brow line), the deck's front edge. The hero view draws the 07 band upright, level with the lower
# half of the pauldrons, over a short lower face that slopes in to the waist, and a tall glacis from the band back up
# to a deck about as high as the pauldrons' tops; the hood stands astride the glacis.
SECTION = ((0.70, 0.0), (0.85, 0.49), (0.88, 0.85), (0.5, 1.2))
BELT = dict(width=2.0, height=1.2, back=-0.62, clip=0.5, band=(0.49, 0.85))


def band_frame(x=0.0, lift=0.0):
    """The band's face: a frame at its middle, x along it (to the mech's left), y up, z out, `lift` proud."""
    (y1, z1), (y2, z2) = SECTION[1], SECTION[2]
    return F((0, 0.5 * (y1 + y2), 0.5 * (z1 + z2)), (0, z2 - z1, y1 - y2), UP) @ T((x, 0, lift))


def cheek_frame(s, width=BELT["width"], clip=BELT["clip"], lift=0.0):
    """The band's clipped corner on side s (+1 the mech's right): a frame at its middle, z out."""
    (y1, z1), (y2, z2) = SECTION[1], SECTION[2]
    n = Vector((s * 0.9 * clip, clip, 0)).normalized()
    return F(Vector((s * (0.5 * width - 0.5 * clip), 0.5 * (y1 + y2) - 0.45 * clip, 0.5 * (z1 + z2))) + n * lift, n, UP)


def belt(b, width=BELT["width"], clip=BELT["clip"], back=BELT["back"], plates=True, marks=True):
    """MCR-3 hero and FRONT views, the chest: the middle of the shoulder belt. A flat-decked block `width` across
    whose front is three facets (a lower face sloping out, the upright 07 band, a tall glacis sloping back to the
    deck) and whose front corners are clipped in plan by `clip`, so the band is a short flat between two wide
    corner facets. Raised plates, each its own prism: the band's centre plate (the 07 plate), a cheek plate on each
    clipped corner, a glacis plate each side of the head, a lower-face plate with a dark inlay, side and deck
    plates. Origin: the torso's axis, at the belt's bottom edge."""
    k, d = b[A], b[D]
    hw, top = 0.5 * width, SECTION[3][1]
    pts = []
    for y, z in SECTION:
        pts += [(hw - clip, y, z), (hw, y - 0.9 * clip, z)]
    pts += [(hw, back, 0.0), (hw, back, top), (hw - 0.12, back - 0.12, 0.08), (hw - 0.12, back - 0.12, top - 0.08)]
    k.hull(pts, mirror=True)
    if plates:
        (y0, z0), (y1, z1), (y2, z2), (y3, z3) = SECTION
        flat = width - 2 * clip
        plate(k, band_frame(), flat + 0.04, z2 - z1 - 0.04, 0.06, (0.0, 0.0, 0.07, 0.07))            # the 07 plate
        low = F((0, 0.5 * (y0 + y1), 0.5 * (z0 + z1)), (0, z1 - z0, y0 - y1), UP)
        plate(k, low, flat - 0.1, 0.4, 0.06, (0.1, 0.1, 0.0, 0.0))
        d.box(low @ T((0, 0.0, 0.07)), (0.5 * flat, 0.2, 0.03))                                       # the recessed panel the hero draws on it, as a dark inlay
        glacis_n = Vector((0, z3 - z2, y2 - y3))
        for s in (-1, 1):
            plate(k, F((s * (hw - clip - 0.02), 0.5 * (y2 + y3), 0.5 * (z2 + z3)), glacis_n, UP) @ T((0, 0, -0.01)), 0.4, 0.4, 0.05, (0.0, 0.1, 0.1, 0.0) if s > 0 else (0.1, 0.0, 0.0, 0.1))
            plate(k, cheek_frame(s, width, clip), 1.25 * clip - 0.1, z2 - z1 - 0.04, 0.05, 0.05)
            plate(k, F((s * hw, 0.5 * (back + y1 - 0.9 * clip), 0.5 * top), (s, 0, 0), UP), 0.8, top - 0.4, 0.05, 0.1)
            plate(k, F((s * 0.72, -0.15, top), UP, FRONT), 0.4, 0.8, 0.04, 0.06)
            H.bolt_grid(b["machine"], cheek_frame(s, width, clip, 0.05), 1.25 * clip - 0.24, z2 - z1 - 0.16, 2, 2, 0.018)
        H.bolt_grid(b["machine"], band_frame(0, 0.06), flat - 0.1, z2 - z1 - 0.14, 2, 2, 0.018)
        d.box(band_frame() @ T((0, -0.5 * (z2 - z1), 0.02)), (flat + 0.3, 0.03, 0.03))                # the seam under the band
    if marks:
        tri(b[S], band_frame(0.24, 0.06), 0.2)                                                        # on the mech's left of the plate: the 07 stands on its right (mcr3.py, text)
    return b


def keel(b, width=0.86, height=0.6):
    """MCR-3 FRONT view, under the belt: the chest's lower tier, narrower than the belt, down to the waist ring. A
    block with a bib plate on its front and its lower corners clipped; dark machinery blocks at its sides.
    Origin: the torso's axis, at the belt's bottom edge (the keel hangs below)."""
    k, d = b[A], b[D]
    hw = 0.5 * width
    h = height
    k.hull([(hw, 0.62, 0.0), (hw, 0.68, -0.5 * h), (hw - 0.14, 0.5, -0.9 * h), (hw, -0.5, 0.0), (hw, -0.5, -0.9 * h), (hw - 0.1, 0.25, -h)], mirror=True)
    plate(k, F((0, 0.66, -0.28 * h), (0, 1, 0.12), UP), 0.6, 0.45 * h, 0.06, (0.08, 0.08, 0.0, 0.0))
    for s in (-1, 1):
        d.box(T((s * (hw + 0.2), 0.05, -0.5 * h)), (0.4, 0.9, 0.9 * h))
        if h > 0.5:                                                                                    # a short keel has no room for them (a clip wider than the box turns it inside out)
            slab(k, (s * (hw + 0.4) - 0.12, 0.2, -0.85 * h), (s * (hw + 0.4) + 0.12, 0.6, -0.15 * h), 0.07, "y")   # the small boxes at the flanks
    return b


def hood(b, width=1.05, rise=0.26, slit=0.2, jaw=0.35, depth=1.1):
    """MCR-3, COCKPIT inset: the head, a hood standing astride the chest's glacis. A jaw block that runs down the
    glacis to the band's top edge (`jaw` below the deck), wider at its foot; a cheek each side; a flat roof with a
    clipped brow overhanging a dark slit `slit` tall with the glass far back in it; a hatch plate and two lugs on
    the roof. Origin: on the belt's deck (z = 0), the hood's front face `depth`/2 ahead; `rise` is how far the roof
    stands above the deck."""
    k, d = b[A], b[D]
    hw, f, r = 0.5 * width, 0.5 * depth, -0.5 * depth
    sill = rise - slit - 0.08                                                                                # the slit's sill, from the deck
    k.hull([(hw, f, sill), (hw + 0.12, f + 0.02, -jaw), (hw - 0.1, f + 0.08, -jaw + 0.1), (hw - 0.06, f + 0.06, sill - 0.04), (hw, r, sill), (hw + 0.12, r, -0.1)], mirror=True)
    plate(k, F((0, f + 0.07, 0.5 * (sill - jaw)), (0, 1, 0.04), UP), width - 0.3, 0.28, 0.04, 0.04)
    for s in (-1, 1):
        k.hull([(s * hw, f - 0.04, sill), (s * hw, r, sill), (s * hw, f - 0.1, rise - 0.08), (s * hw, r, rise - 0.08),
                (s * (hw - 0.14), f - 0.04, sill), (s * (hw - 0.14), r, sill), (s * (hw - 0.14), f - 0.1, rise - 0.08), (s * (hw - 0.14), r, rise - 0.08)])
        plate(k, F((s * hw, 0.0, 0.5 * (sill + rise - 0.08)), (s, 0, 0), UP), 0.6 * depth, slit - 0.04, 0.035, 0.03)
        plate(k, F((s * (hw + 0.06), 0.2, -0.22), (s, 0.0, 0.25), UP), 0.5, 0.3, 0.04, 0.05)             # the cheek plate the inset draws under the slit's corner
    k.hull([(hw + 0.03, f - 0.1, rise - 0.08), (hw - 0.12, f + 0.12, rise - 0.06), (hw - 0.14, f + 0.06, rise), (hw - 0.02, f - 0.3, rise), (hw - 0.02, r, rise), (hw + 0.03, r, rise - 0.08)], mirror=True)   # the roof, its brow clipped
    plate(k, F((0, -0.05, rise), UP, FRONT), 0.5, 0.5, 0.035, 0.05)
    d.box(T((0, -0.02, 0.5 * (sill + rise - 0.08))), (width - 0.26, depth - 0.14, slit))                     # the dark of the slit
    b["glass"].box(T((0, f - 0.22, 0.5 * (sill + rise - 0.08))), (width - 0.3, 0.03, slit - 0.04))
    for s in (-1, 1):
        d.box(T((s * 0.3, r + 0.14, rise + 0.05)), (0.08, 0.12, 0.1))
        b["machine"].cylinder(T((s * 0.38, r + 0.05, rise + 0.3)), 0.01, 0.6, 6)                           # the two whips behind the roof
    return b


def pauldron(b, w=0.95, d=1.25, h=1.25, cap=0.0, axle=0.34, mark=True):
    """MCR-3 hero, FRONT and SIDE views: a shoulder block, the belt's end. A box w across, d deep and h tall, its
    four fore-and-aft edges and its outer rim clipped; a raised plate on its front, outer, top and back faces; the
    triangle marking on its outer face; inboard, the ribbed shoulder drum of radius `axle`. `cap` stands a second,
    smaller block that tall on its top (the left shoulder's lid). Drawn for the mech's right (outboard is +x).
    Origin: the middle of the box."""
    k, g = b[A], b[D]
    hw, hd, hh = 0.5 * w, 0.5 * d, 0.5 * h
    slab(k, (-hw, -hd, -hh), (hw, hd, hh), 0.16, "x", 0.07, 0.96)
    plate(k, F((hw, 0, 0), (1, 0, 0), UP), d - 0.34, h - 0.34, 0.05, 0.12)
    plate(k, F((0, hd, 0.02), FRONT, UP), w - 0.2, h - 0.42, 0.05, (0.1, 0.1, 0.0, 0.0))
    plate(k, F((0, -hd, 0.02), BACK, UP), w - 0.2, h - 0.42, 0.05, 0.08)
    plate(k, F((0, 0, hh), UP, FRONT), w - 0.22, d - 0.44, 0.045, 0.08)
    H.bolt_grid(b["machine"], F((0, hd + 0.05, 0.02), FRONT, UP), w - 0.34, h - 0.58, 2, 2, 0.02)
    g.box(T((0, 0, -hh - 0.06)), (w - 0.3, d - 0.4, 0.14))                                                 # the dark under the box, where the arm hangs
    if cap:
        slab(k, (-hw + 0.04, -hd + 0.1, hh), (hw - 0.04, hd - 0.06, hh + cap), 0.1, "x", 0.05, 0.96)
        plate(k, F((0, hd - 0.06, hh + 0.5 * cap), FRONT, UP), w - 0.26, cap - 0.14, 0.04, 0.04)
    if mark:
        tri(b[S], F((hw + 0.05, 0, 0.08), (1, 0, 0), UP), 0.34)
    ax = F((-hw, 0, 0.05), (-1, 0, 0), UP)
    g.cylinder(ax @ T((0, 0, 0.25)), axle, 0.5, 32)
    for z in (0.08, 0.2, 0.32):
        b["machine"].cylinder(ax @ T((0, 0, z)), axle + 0.035, 0.05, 32)
    return b


# --- the back --------------------------------------------------------------------------------------------------------

def exchangers(b, w=0.62, h=1.95, d=0.72, gap=0.26, slats=22):
    """MCR-3, BACK (HEAT EXCHANGERS) inset and REAR view: two upright exchanger boxes side by side behind the belt,
    `gap` apart, each a framed grille of `slats` fine slats on its rear face under a clipped top, an antenna on
    each; between them a spine block, and under each a pipe down to the waist. Origin: the torso's axis at the
    belt's bottom edge; the boxes stand from 0.25 m below it."""
    k, g = b[A], b[D]
    y0 = -0.62
    for s in (-1, 1):
        x = s * 0.5 * (gap + w)
        slab(k, (x - 0.5 * w, y0 - d, -0.25), (x + 0.5 * w, y0, -0.25 + h), 0.07, "y", 0.03)
        face = F((x, y0 - d, -0.25 + 0.5 * h + 0.04), BACK, UP)
        g.box(face @ T((0, 0, -0.01)), (w - 0.14, h - 0.3, 0.04))
        H.louvres(g, face, w - 0.2, h - 0.34, slats, 0.05, 0.06, 20.0)
        for j in (-1, 1):
            g.box(face @ T((j * 0.1, 0, 0.03)), (0.015, h - 0.36, 0.03))                                    # the mesh's uprights
        plate(k, F((x, y0 - 0.5 * d, -0.25 + h), UP, FRONT), w - 0.16, d - 0.2, 0.05, 0.06)
        b["machine"].cylinder(T((x - s * 0.1, y0 - 0.5 * d, -0.25 + h + 0.4)), 0.012, 0.8, 6)                 # the antenna
        g.cylinder(T((x, y0 - 0.5 * d, -0.25 - 0.3)), 0.07, 0.7, 12)                                         # the pipe down
        g.cylinder(F((x, y0 - 0.5 * d + 0.2, -0.25 - 0.62), FRONT, UP), 0.07, 0.5, 12)
    slab(k, (-0.5 * gap + 0.02, y0 - 0.5 * d, -0.1), (0.5 * gap - 0.02, y0, 1.2), 0.04, "y", 0.02)
    g.box(T((0, y0 - 0.3, -0.5)), (0.5, 0.5, 0.8))                                                           # the spine under them
    return b


# --- pelvis and legs -------------------------------------------------------------------------------------------------

def cod(b, width=0.7, drop=0.95, rise=0.5):
    """MCR-3 FRONT and hero views, the pelvis: a block hanging between the hip drums, from `rise` above the hip
    axis to `drop` below it, its lower end clipped to a blunt wedge; a raised plate front and back, a dark hull
    behind them that the drums stand on. Origin: the middle of the hip axis."""
    k, g = b[A], b[D]
    hw = 0.5 * width
    g.box(T((0, 0, 0.1)), (width - 0.1, 0.8, 0.8))
    for sy in (-1, 1):
        k.hull([(hw, sy * 0.4, rise), (hw, sy * 0.62, rise - 0.15), (hw, sy * 0.66, -0.45), (hw - 0.12, sy * 0.5, -drop), (hw, sy * 0.3, rise), (hw - 0.12, sy * 0.3, -drop)], mirror=True)
        plate(k, F((0, sy * 0.65, -0.12), (0, sy, -0.03), UP), width - 0.2, 0.55, 0.05, (0.08, 0.08, 0.0, 0.0))
    plate(k, F((0, 0.6, -0.68), (0, 1, -0.55), UP), width - 0.3, 0.32, 0.05, 0.05)
    return b


def thigh(b, length=1.8, w=0.78, top=0.4):
    """MCR-3 hero and FRONT views, the thigh: a tall slab-sided box from `top` above the hip axis (the thigh's
    armour stands up past the hip drum) to the knee, its top corners clipped; a raised front plate in two laps, an
    outboard shield plate with clipped corners (the SIDE view's hexagon), a back plate. Drawn for the mech's right
    (outboard is +x). Origin: the hip axis, on the thigh's centre line; `length` is hip to knee."""
    k, g = b[A], b[D]
    hw, z0 = 0.5 * w, -(length - 0.42)
    g.box(T((0, 0, 0.5 * (z0 - 0.3))), (w - 0.25, 0.7, -(z0 - 0.3) + 0.2))
    k.hull([(hw, 0.6, z0), (hw, 0.66, 0.5 * z0), (hw, 0.56, top - 0.2), (hw - 0.14, 0.42, top), (hw - 0.14, -0.3, top), (hw, -0.52, top - 0.3), (hw, -0.52, z0), (hw - 0.1, 0.5, z0 - 0.12), (hw - 0.1, -0.4, z0 - 0.12)], mirror=True)
    plate(k, F((0, 0.63, 0.5 * z0 + 0.5), (0, 1, 0.05), UP), w - 0.16, 0.95, 0.06, (0.0, 0.0, 0.12, 0.12))  # the upper lap
    plate(k, F((0, 0.66, 0.5 * z0 - 0.3), (0, 1, -0.05), UP), w - 0.1, 0.72, 0.09, (0.1, 0.1, 0.0, 0.0))    # the lower lap, standing prouder: it overhangs the knee
    plate(k, F((0, 0.74, 0.5 * z0 - 0.28), (0, 1, -0.05), UP), w - 0.44, 0.4, 0.04, 0.05)
    plate(k, F((hw, 0.05, 0.5 * z0 + 0.25), (1, 0, 0), UP), 1.0, -z0 + 0.1, 0.07, 0.22)                     # the shield
    plate(k, F((hw + 0.07, 0.05, 0.5 * z0 + 0.25), (1, 0, 0), UP), 0.6, -z0 - 0.5, 0.04, 0.12)
    plate(k, F((0, -0.52, 0.5 * z0 + 0.2), BACK, UP), w - 0.2, -z0 - 0.1, 0.05, 0.1)
    H.bolt_grid(b["machine"], F((0, 0.7, 0.5 * z0 + 0.5), FRONT, UP), w - 0.34, 0.75, 2, 2, 0.02)
    return b


def shin(b, length=2.05, w=1.05, foot=0.75):
    """MCR-3 hero, FRONT and SIDE views, the shin: a guard widest under the knee (`w`) and narrowing to `foot` at
    the ankle, a hexagon from the front and from the side. Raised plates: a knee-guard plate on its upper front, a
    long shin plate lapped under it, a clipped shield on each side with a disc, a calf block behind. Drawn for the
    mech's right. Origin: the knee's axis; `length` is knee to ankle."""
    k, g = b[A], b[D]
    hw, hf, z1 = 0.5 * w, 0.5 * foot, -(length - 0.3)
    g.box(T((0, -0.05, 0.5 * z1)), (0.5, 0.6, -z1))
    k.hull([(hw - 0.24, 0.5, -0.12), (hw, 0.42, -0.5), (hw, 0.4, -0.95), (hf, 0.5, z1), (hw - 0.24, -0.3, -0.12), (hw, -0.42, -0.5), (hw, -0.4, -0.95), (hf, -0.36, z1), (hw - 0.3, 0.62, -0.6), (hf - 0.08, 0.6, z1 + 0.1)], mirror=True)
    plate(k, F((0, 0.58, -0.5), (0, 1, 0.12), UP), w - 0.5, 0.74, 0.08, (0.12, 0.12, 0.1, 0.1))            # the knee guard
    plate(k, F((0, 0.62, 0.5 * (z1 - 0.8)), (0, 1, -0.02), UP), foot - 0.08, -(z1 + 0.8) - 0.02, 0.06, (0.0, 0.0, 0.1, 0.1))
    plate(k, F((0, 0.69, z1 + 0.28), (0, 1, -0.02), UP), foot + 0.1, 0.4, 0.07, (0.1, 0.1, 0.0, 0.0))      # the ankle skirt, lapped over the shin plate
    for s in (-1, 1):
        plate(k, F((s * hw, 0.0, -0.72), (s, 0, 0.0), UP), 0.74, 0.8, 0.06, 0.2)
        g.cylinder(F((s * (hw + 0.06), 0.0, -0.72), (s, 0, 0), UP) @ T((0, 0, 0.03)), 0.17, 0.06, 24)
    slab(k, (-hf, -0.62, z1 + 0.2), (hf, -0.36, -0.7), 0.08, "y", 0.04)                                     # the calf block
    return b


TOE = 1.5   # how far the middle toe's tip stands ahead of the ankle's axis (SIDE view): mcr3.py marks it for the camera


def foot(b, w=1.3, length=TOE + 0.5, h=0.62, toes=3):
    """MCR-3 hero and FRONT views, the foot: a low wedge block under the ankle, `toes` separate blocky toes in
    front of it, each a clipped block with a lower tip block, and two heel blocks behind. Origin: on the ground
    under the ankle's axis."""
    k, g = b[A], b[D]
    hw = 0.5 * w
    k.hull([(hw - 0.1, 0.55, 0.0), (hw - 0.16, 0.42, h), (hw - 0.22, -0.3, h), (hw - 0.1, -0.5, 0.0)], mirror=True)
    plate(k, F((0, 0.5, 0.5 * h), (0, 1, 0.25), UP), w - 0.5, h - 0.2, 0.05, 0.06)
    reach = length - 1.3                                                                          # the toe block's length; its tip block stands 0.3 past it, the root 0.5 ahead of the ankle
    for i in range(toes):
        x = (i - 0.5 * (toes - 1)) * (w + 0.1) / toes
        tw = (w + 0.1) / toes - 0.07
        yaw = Matrix.Rotation(math.radians(-9.0 * (i - 0.5 * (toes - 1))), 4, "Z")
        at = T((x, 0.5, 0)) @ yaw
        k.hull([at @ Vector(p) for p in ((-0.5 * tw, 0, 0), (0.5 * tw, 0, 0), (-0.5 * tw, 0.05, 0.48), (0.5 * tw, 0.05, 0.48), (-0.5 * tw, reach, 0), (0.5 * tw, reach, 0), (-0.42 * tw, reach - 0.12, 0.36), (0.42 * tw, reach - 0.12, 0.36))])
        k.hull([at @ Vector(p) for p in ((-0.42 * tw, reach - 0.05, 0), (0.42 * tw, reach - 0.05, 0), (-0.42 * tw, reach + 0.3, 0), (0.42 * tw, reach + 0.3, 0), (-0.36 * tw, reach, 0.26), (0.36 * tw, reach, 0.26), (-0.36 * tw, reach + 0.22, 0.2), (0.36 * tw, reach + 0.22, 0.2))])
    for s in (-1, 1):
        k.hull([(s * 0.12, -0.45, 0), (s * hw, -0.45, 0), (s * 0.16, -0.95, 0), (s * (hw - 0.08), -0.95, 0), (s * 0.14, -0.5, 0.42), (s * (hw - 0.06), -0.5, 0.42), (s * 0.18, -0.85, 0.3), (s * (hw - 0.12), -0.85, 0.3)])
    return b


# --- arms ------------------------------------------------------------------------------------------------------------

def upper_arm(b, length=1.1, w=0.6, d=0.7):
    """MCR-3 hero and FRONT views, the upper arm under the pauldron: a dark column and over it a clipped box of
    slab plates, a raised plate front and outboard. Origin: the shoulder's pivot; the arm hangs `length` down -z."""
    k, g = b[A], b[D]
    g.box(T((0, 0, -0.5 * length)), (w - 0.2, d - 0.2, length))
    slab(k, (-0.5 * w, -0.5 * d, -length + 0.1), (0.5 * w, 0.5 * d, -0.55), 0.1, "z", 0.04)
    plate(k, F((0, 0.5 * d, -0.5 * (length + 0.45)), FRONT, UP), w - 0.14, length - 0.75, 0.05, 0.05)
    plate(k, F((0.5 * w, 0, -0.5 * (length + 0.45)), (1, 0, 0), UP), d - 0.14, length - 0.75, 0.05, 0.05)
    return b


def forearm(b, length=1.2, w=0.62, d=0.74):
    """MCR-3, LEFT ARM inset and hero view, the forearm: a clipped box sleeve with a long raised plate on its outer
    and front faces and a stepped cuff at the wrist. Origin: the elbow's axis; the forearm runs `length` down -z."""
    k, g = b[A], b[D]
    g.box(T((0, 0, -0.5 * length)), (w - 0.22, d - 0.22, length))
    slab(k, (-0.5 * w, -0.5 * d, -length + 0.05), (0.5 * w, 0.5 * d, -0.3), 0.12, "z", 0.04)
    for s in (-1, 1):
        plate(k, F((s * 0.5 * w, 0, -0.5 * length - 0.15), (s, 0, 0), UP), d - 0.12, length - 0.55, 0.06, (0.0, 0.0, 0.12, 0.12))
    plate(k, F((0, 0.5 * d, -0.5 * length - 0.15), FRONT, UP), w - 0.12, length - 0.6, 0.06, 0.08)
    plate(k, F((0, 0.5 * d + 0.06, -0.5 * length - 0.2), FRONT, UP), w - 0.34, 0.3, 0.04, 0.04)
    return b


def launcher(b):
    """The library's weapons_missile.mcr3_launcher, as mcr3.py seats it on the right pauldron."""
    import weapons_missile
    return weapons_missile.mcr3_launcher(b)


def ammo_box(b):
    """The library's weapons_missile.mcr3_ammo_box, one cell, as mcr3.py seats it on the left pauldron's front."""
    import weapons_missile
    return weapons_missile.mcr3_ammo_box(b, cells=1)


def autocannon(b):
    """The library's weapons_ballistic.mcr3_autocannon: the right forearm."""
    import weapons_ballistic
    return weapons_ballistic.mcr3_autocannon(b)


def emitter(b):
    """The library's weapons_energy.mcr3_laser_emitter: on the left wrist."""
    import weapons_energy
    return weapons_energy.mcr3_laser_emitter(b)


PARTS = {f.__name__: f for f in (belt, hood, pauldron, keel, exchangers, cod, thigh, shin, foot, upper_arm, forearm, launcher, ammo_box, autocannon, emitter)}
VIEWS = {"belt": (-14, -6, 0.85, 0), "hood": (-22, 6, 0.8, 0), "pauldron": (-30, -6, 0.85, 0), "keel": (20, 0, 0.85, 0), "exchangers": (172, 4, 0.85, 0), "cod": (20, 0, 0.85, 0),
         "thigh": (-12, -6, 0.85, 0), "shin": (-20, 0, 0.85, 0), "foot": (-30, 10, 0.85, 0), "upper_arm": (-25, 0, 0.85, 0), "forearm": (-25, 0, 0.85, 0),
         "launcher": (-28, 4, 0.82, 0), "ammo_box": (-28, 4, 0.84, 0), "autocannon": (-38, 6, 0.9, 0), "emitter": (-30, 6, 0.8, 0)}
GROUND = {"foot": 0.0}
