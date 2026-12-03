"""MCR-3's upper body (concept sheet images/25.webp), second pass, built mass first (massing.py): the chest and the
hood as ONE closed faceted mass, the two pauldrons each a mass of its own, wells cut into them, their surfaces then
split into few, big plates at their own depths. One function a part; each takes the frame it stands in (4x4, to the
world) and returns its objects. Units are the sheet's (the rear view's skeleton, hip axis 4.80 up); mcr3.py scales
the finished figure so its launcher's top stands 8.6 m up.

The torso's frame ("belt frame"): x to the mech's right, y forward, z up, origin on the torso's axis at the chest's
bottom edge. The torso's layout is the hero view's (the 07 band level with the pauldrons' lower halves, a deck
barely over the pauldrons' middles); limb lengths are the rear view's.

Order of the build, which mcr3.py follows and can stop after any step of (MCR3_STAGE):
  line     torso_mass, pauldron_mass: the shoulder belt's blocks alone, the character line: one upright band at a
           single height from pauldron face to chest to pauldron face (BAND gives its edges)
  recess   wells: the visor's slot under the brow, the shoulders' bores, the abdomen's socket
  plates   torso_plates, hood_plates, pauldron_plates
  full     brow and visor, shoulder drums, exchangers, abdomen, back (open: spine, rams, pipes), marks

Tools here, used by more than one part:
  ring(z, hw, front, rear, cf, cr)   a clipped rectangle at a height: the sheet's block section, as a cage ring
  loft(rings)                        a closed faceted cage through rings (points, faces) for massing.solid
  band(axis, lo, hi) / above(n, d)   half-spaces for massing.plate
"""
import math

import bpy
from mathutils import Matrix, Vector

import hardpoint as H
import massing as MS
import mechlib as M

T, F = Matrix.Translation, M.frame_at
UP, FRONT, BACK = (0, 0, 1), (0, 1, 0), (0, -1, 0)
K, D, CORE = "khaki", "gunmetal", "gunmetal"

CLIP, STEEP = 0.42, 1.1                # the chest's front corners: how far each is clipped across, and how much further back than across
FLAT = 1.0 - CLIP                     # half the band's flat
# z, half-width, front, rear, front clip, rear clip: the chest. The band is the upright face between 0.49 and 0.85.
TORSO = [(-0.02, 0.66, 0.52, -0.55, 0.30, 0.10), (0.07, 0.80, 0.68, -0.62, 0.40, 0.12), (0.49, 1.00, 0.85, -0.62, CLIP, 0.12), (0.85, 1.00, 0.88, -0.62, CLIP, 0.12),
         (1.20, 0.96, 0.50, -0.62, 0.36, 0.12), (1.25, 0.88, 0.42, -0.56, 0.30, 0.10)]
BAND = (0.49, 0.85)
DECK = 1.20
# The hood: a low dome astride the glacis, its jaw down to the band's top, its crown three facets from a flat cap.
HOOD = [(0.86, 0.60, 0.90, -0.46, 0.24, 0.16), (1.22, 0.58, 0.88, -0.46, 0.22, 0.16), (1.40, 0.53, 0.82, -0.45, 0.21, 0.16), (1.54, 0.43, 0.64, -0.42, 0.18, 0.15), (1.66, 0.32, 0.44, -0.36, 0.13, 0.12),
        (1.73, 0.20, 0.26, -0.24, 0.07, 0.07)]
CROWN = 1.40                          # where the dome's crown begins: the brow's line
VISOR = dict(lo=1.25, hi=1.385, half=0.33, back=0.58)
GLACIS = (Vector((0.0, 0.35, 0.38)).normalized(), Vector((0.0, 0.35, 0.38)).normalized().dot(Vector((0, 0.88, 0.85))))   # the plane of the chest's sloping top face
SHOULDER = (1.62, -0.20, 1.10)        # the right shoulder's pivot: the pauldron hangs on it, the arm under it
PAULDRON = {1: dict(at=(1.70, -0.20, 0.965), w=0.95, d=1.25, h=1.16, cap=0.0), -1: dict(at=(-1.62, -0.20, 1.10), w=0.95, d=1.25, h=1.20, cap=0.42)}
G = 0.016                             # half the gap between neighbouring plates


def band(axis, lo=None, hi=None):
    """Half-spaces keeping lo <= axis <= hi (either may be None)."""
    return ([MS.half(axis, 1, hi)] if hi is not None else []) + ([MS.half(axis, -1, lo)] if lo is not None else [])


def above(n, d):
    """The half-space kept where n.p >= d."""
    return (tuple(-Vector(n)), -d)


def mirrored(keep):
    return [((-n[0], n[1], n[2]), d) for n, d in keep]


def ring(z, hw, front, rear, cf, cr):
    """A rectangle hw to each side, from `rear` to `front`, its front corners clipped by cf and its rear by cr."""
    half = [(hw - cf, front), (hw, front - STEEP * cf), (hw, rear + cr), (hw - cr, rear)]
    return [(x, y, z) for x, y in half] + [(-x, y, z) for x, y in reversed(half)]


def loft(rings):
    """(points, faces) of a closed cage through ring()s of rows (z, hw, front, rear, cf, cr): quads between
    neighbours, a cap at each end."""
    pts, faces, n = [], [], 8
    for row in rings:
        pts += ring(*row)
    for i in range(len(rings) - 1):
        faces += [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for k in range(n)]
    faces += [tuple(range(n)), tuple(range((len(rings) - 1) * n, len(rings) * n))]
    return pts, faces


def torso_mass(frame, mat=K):
    """Hero and FRONT views: the chest and the hood as one closed faceted mass. The chest is a flat-decked block whose
    front is three facets (a lower face sloping out, the upright 07 band, a glacis sloping back to the deck) and
    whose front corners are clipped in plan, so the band is a flat between two wide corner facets; the hood is a low
    dome astride the glacis. Returns (the fused mass, the chest alone, the hood alone): plates are taken from the
    two alone, so a chest plate does not run on under the hood."""
    chest = MS.solid("Chest.skin", *loft(TORSO), frame, mat, levels=0)
    hood = MS.solid("Hood.skin", *loft(HOOD), frame, mat, levels=0)
    mass = MS.solid("Torso.mass", *loft(TORSO), frame, mat, levels=0)
    other = MS.solid("Hood.mass", *loft(HOOD), frame, mat, levels=0)
    return MS.fuse(mass, [other]), chest, hood


def pauldron_rings(w, d, h):
    hw, hd, hh = 0.5 * w, 0.5 * d, 0.5 * h
    return [(-hh, hw - 0.10, hd - 0.12, -(hd - 0.12), 0.10, 0.10), (-hh + 0.17, hw, hd, -hd, 0.13, 0.13), (hh - 0.22, hw, hd, -hd, 0.13, 0.13), (hh, hw - 0.10, hd - 0.16, -(hd - 0.16), 0.10, 0.10)]


def pauldron_mass(frame, side, mat=K):
    """Hero, FRONT and SIDE views: a shoulder block, the belt's end: a box with every edge clipped. The left one is
    taller and carries a lid block (the hero's left shoulder, ARMOR / AMMO STORAGE); the right one is shorter, the
    launcher stands on it. Its frame is the block's middle."""
    p = PAULDRON[side]
    tag = "L" if side < 0 else "R"
    mass = MS.solid(f"Pauldron{tag}.mass", *loft(pauldron_rings(p["w"], p["d"], p["h"])), frame @ T(p["at"]), mat, levels=0)
    if p["cap"]:
        hh, c = 0.5 * p["h"], p["cap"]
        lid = MS.solid("Lid.mass", *loft([(hh - 0.05, 0.40, 0.50, -0.50, 0.10, 0.10), (hh + c - 0.09, 0.40, 0.50, -0.50, 0.10, 0.10), (hh + c, 0.33, 0.42, -0.42, 0.08, 0.08)]), frame @ T(p["at"]), mat, levels=0)
        MS.fuse(mass, [lid])
    return mass


def wells(frame):
    """The cutters: the visor's slot (COCKPIT inset: a dark slit under the brow, the glass far back in it), a bore
    each side for the shoulder's drum, the socket in the chest's underside that the abdomen's lames enter."""
    v = VISOR
    visor = MS.slab("Visor.cut", (0, v["back"] + 1.0, 0.5 * (v["lo"] + v["hi"])), (2 * v["half"], 2.0, v["hi"] - v["lo"]), frame)
    bores = [MS.drum(f"Bore{'L' if s < 0 else 'R'}.cut", (s * 1.0, SHOULDER[1], SHOULDER[2]), (1, 0, 0), 0.46, 0.5, frame) for s in (-1, 1)]
    socket = MS.slab("Socket.cut", (0, 0.35, 0.0), (0.84, 0.9, 0.3), frame)
    return dict(visor=visor, bores=bores, socket=socket)


def _plates(prefix, mass, specs, cutters=()):
    out = []
    for name, keep, proud, wall, bevel in specs:
        obj = MS.plate(f"{prefix}.{name}", mass, keep, proud, wall, cutters=cutters, bevel=bevel, facets=True)
        if obj:
            out.append(obj)
    return out


def torso_plates(chest, cutters=()):
    """Hero view, the chest split as the concept splits it: the 07 plate (the band's flat, the thickest), a cheek
    plate on each clipped corner (the right one carries the 01), a glacis plate each side of the hood, the lower
    face's centre box standing well proud between two shallow lower plates, a side plate round each shoulder's
    bore, a deck plate each side, the back. Each a shell of its own at its own depth with a chamfered wall."""
    z0, z1 = BAND
    specs = [("Band07", band("z", z0 + G, z1 - G) + band("x", -FLAT + G, FLAT - G) + band("y", 0.6), 0.09, 0.12, 0.04),
             ("LowerMid", band("z", 0.10, z0 - G) + band("x", -0.33, 0.33) + band("y", 0.45), 0.13, 0.15, 0.045),
             ("Back", band("y", None, -0.58) + band("z", 0.12, DECK - 0.04), 0.03, 0.06, 0.02)]
    for tag, s in (("L", -1), ("R", 1)):
        side = lambda lo: band("x", lo) if s > 0 else band("x", None, -lo)  # noqa: E731
        specs += [(f"Cheek{tag}", band("z", z0 + G, z1 - G) + side(FLAT + G) + band("y", 0.41), 0.05, 0.08, 0.03),
                  (f"Glacis{tag}", band("z", z1 + G, DECK + 0.12) + side(0.62) + band("y", 0.47), 0.06, 0.09, 0.03),
                  (f"Lower{tag}", band("z", 0.10, z0 - G) + side(0.33 + 2 * G) + band("y", 0.22), 0.035, 0.07, 0.025),
                  (f"Side{tag}", side(0.9) + band("y", -0.55, 0.30) + band("z", 0.12, DECK - 0.03), 0.05, 0.08, 0.03),
                  (f"Deck{tag}", band("z", DECK - 0.01) + side(0.62) + band("y", -0.6, 0.43), 0.04, 0.07, 0.025)]
    return _plates("Torso", chest, specs, cutters)


def hood_plates(hood, cutters=()):
    """COCKPIT inset and the hero view: the hood's shells over its dark core: the crown (the cap and its three
    sloping facets, one plate), a cheek each side of the slit, the jaw that stands on the glacis down to the band's
    top edge, the nape."""
    v = VISOR
    n, d = GLACIS
    specs = [("Crown", band("z", CROWN + 0.02), 0.05, 0.08, 0.03),
             ("Jaw", band("z", None, v["lo"] - 0.02) + [above(n, d + 0.06)], 0.05, 0.09, 0.03),
             ("Nape", band("y", None, -0.36) + band("z", DECK + 0.06, CROWN - 0.01), 0.03, 0.06, 0.02)]
    for tag, s in (("L", -1), ("R", 1)):
        keep = band("z", DECK + 0.06, CROWN - 0.01) + band("y", -0.33) + [above(n, d + 0.04)] + (band("x", 0.3) if s > 0 else band("x", None, -0.3))
        specs.append((f"Cheek{tag}", keep, 0.04, 0.07, 0.025))
    return _plates("Hood", hood, specs, cutters)


def brow(frame):
    """COCKPIT inset: the brow, a heavy clipped wedge from the crown's front out over the slit, its lower edge level,
    and behind the slit the glass and the dark of the cockpit; a hatch plate and two lugs on the crown; two whips."""
    v = VISOR
    b = M.Build("Hood.Brow", None, frame)
    k, g = b[K], b[D]
    hi, hw = v["hi"], v["half"] + 0.12
    k.hull([(hw, 0.50, hi - 0.02), (hw - 0.07, 0.93, hi - 0.02), (hw - 0.09, 0.93, hi + 0.06), (hw - 0.06, 0.55, hi + 0.17), (hw - 0.16, 0.96, hi - 0.02), (hw - 0.2, 0.96, hi + 0.05)], mirror=True)
    g.box(T((0, v["back"] + 0.06, 0.5 * (v["lo"] + hi))), (2 * v["half"] + 0.1, 0.12, hi - v["lo"] + 0.1))
    b["glass"].box(T((0, v["back"] + 0.14, 0.5 * (v["lo"] + hi))), (2 * v["half"] - 0.06, 0.03, hi - v["lo"] - 0.03))
    for s in (-1, 1):
        g.box(T((s * (v["half"] - 0.02), 0.62, 0.5 * (v["lo"] + hi))), (0.05, 0.4, hi - v["lo"]))               # the slit's jambs
        g.box(T((s * 0.2, -0.2, HOOD[-1][0] + 0.07)), (0.08, 0.12, 0.08))
        b["machine"].cylinder(T((s * 0.62, -0.5, DECK + 0.45)), 0.011, 0.9, 6)
    return b.done(bevel=0.02)


def pauldron_plates(mass, side, cutters=()):
    """Hero, FRONT and SIDE views: a pauldron's shells: the front plate, which wraps both of its upright clipped
    corners and is the thickest (the belt's end face); the outer plate, which carries the triangle; the back; the
    top; a skirt round the foot. The inner face is the core's, with the drum's bore."""
    p = PAULDRON[side]
    hw, hd, hh = 0.5 * p["w"], 0.5 * p["d"], 0.5 * p["h"]
    z = band("z", -hh + 0.17 + G, hh - 0.22 - G)
    specs = [("Front", band("y", hd - 0.125) + z, 0.08, 0.11, 0.04),
             ("Back", band("y", None, -(hd - 0.125)) + z, 0.05, 0.08, 0.03),
             ("Outer", band("x", hw - 0.02) + band("y", -(hd - 0.125 - 2 * G), hd - 0.125 - 2 * G) + z, 0.05, 0.08, 0.03),
             ("Top", band("z", hh - 0.22 + G, hh + 0.02 if p["cap"] else None) + band("x", -hw + 0.12), 0.04, 0.07, 0.025),
             ("Skirt", band("z", None, -hh + 0.17 - G) + band("x", -hw + 0.12), 0.03, 0.06, 0.02)]
    if p["cap"]:
        specs.append(("Lid", band("z", hh + 0.03) + band("x", -0.4 + 0.03), 0.05, 0.08, 0.03))
    if side < 0:
        specs = [(name, mirrored(keep), *rest) for name, keep, *rest in specs]
    return _plates(f"Pauldron{'L' if side < 0 else 'R'}", mass, specs, cutters)


def shoulder_drum(frame, side):
    """Hero view, the right shoulder: the ribbed drum between the chest's clipped corner and the pauldron's inner
    face, on the shoulder's axis."""
    x, y, z = SHOULDER
    b = M.Build(f"Shoulder{'L' if side < 0 else 'R'}", None, frame @ F((side * 0.82, y, z), (side, 0, 0)))
    b[D].lathe(Matrix.Identity(4), [(0.0, 0.0), (0.42, 0.0), (0.42, 0.34), (0.34, 0.38), (0.34, 0.6), (0.0, 0.6)], 40)
    for k in range(4):
        b["machine"].lathe(T((0, 0, 0.1 + 0.065 * k)), [(0.42, 0.0), (0.455, 0.008), (0.455, 0.034), (0.42, 0.042)], 40)
    b["machine"].bolts(T((0, 0, 0.38)), 0.28, 10, 0.022)
    return b.done()


def exchangers(frame, w=0.62, z0=0.35, z1=1.70, d=0.72, gap=0.26, slats=20):
    """BACK (HEAT EXCHANGERS) inset and REAR view: two upright exchanger boxes side by side behind the chest, each a
    framed grille of fine slats on its rear face under a clipped top, an antenna on each; between them a spine
    block. They stop well above the pelvis: under them the back is open (back())."""
    b = M.Build("Exchangers", None, frame)
    k, g = b[K], b[D]
    y0, h = -0.62, z1 - z0
    for s in (-1, 1):
        x = s * 0.5 * (gap + w)
        k.prism(F((x, y0, z0 + 0.5 * h), BACK, UP), M.rect(w, h, 0.07), d, 0.03)
        face = F((x, y0 - d, z0 + 0.5 * h + 0.03), BACK, UP)
        g.box(face @ T((0, 0, -0.01)), (w - 0.14, h - 0.3, 0.04))
        H.louvres(g, face, w - 0.2, h - 0.34, slats, 0.05, 0.06, 20.0)
        for j in (-1, 1):
            g.box(face @ T((j * 0.1, 0, 0.03)), (0.015, h - 0.36, 0.03))
        k.prism(F((x, y0 - 0.5 * d, z1), UP, FRONT), M.rect(w - 0.16, d - 0.2, 0.06), 0.05, 0.02)
        k.prism(F((x + s * 0.5 * w, y0 - 0.5 * d, z0 + 0.5 * h), (s, 0, 0), UP), M.rect(d - 0.2, h - 0.3, 0.08), 0.04, 0.02)
        b["machine"].cylinder(T((x - s * 0.1, y0 - 0.5 * d, z1 + 0.4)), 0.012, 0.8, 6)
    k.prism(F((0, y0, 0.75), BACK, UP), M.rect(gap - 0.04, 0.9, 0.04), 0.4, 0.02)
    return b.done()


def abdomen(frame, drop=0.5):
    """Hero view, between the chest and the pelvis: where the first pass left a dark gap. Three armour lames, each
    lapped under the one above and narrower, from the chest's socket down to the pelvis; at each flank a ribbed
    pod on a fore-and-aft axis (the round faces the hero draws beside the lames); under them the waist's ring."""
    b = M.Build("Abdomen", None, frame)
    k, g, m = b[K], b[D], b["machine"]
    step = (drop + 0.1) / 3
    for i in range(3):
        z, w = 0.1 - (i + 0.5) * step, 0.74 - 0.05 * i
        k.prism(F((0, 0.38 + 0.02 * i, z), (0, 1, -0.06), UP), M.rect(w, step + 0.07, (0.08, 0.08, 0.02, 0.02)), 0.2 - 0.03 * i, 0.035)
        m.box(T((0, 0.585 - 0.01 * i, z + 0.02)), (0.26, 0.03, 0.06))
    g.box(T((0, 0.1, -0.5 * drop)), (0.7, 0.7, drop + 0.1))
    for s in (-1, 1):
        at = F((s * 0.6, 0.12, -0.19), FRONT, UP)
        k.lathe(at, [(0.0, 0.0), (0.19, 0.0), (0.19, 0.42), (0.16, 0.46), (0.0, 0.46)], 28)
        for j in range(3):
            g.lathe(at @ T((0, 0, 0.08 + 0.1 * j)), [(0.19, 0.0), (0.21, 0.006), (0.21, 0.04), (0.19, 0.046)], 28)
        m.lathe(at @ T((0, 0, 0.46)), [(0.0, 0.0), (0.12, 0.0), (0.12, 0.03), (0.07, 0.05), (0.0, 0.05)], 20)
        m.bolts(at @ T((0, 0, 0.46)), 0.14, 6, 0.014)
        g.box(T((s * 0.4, 0.05, -0.2)), (0.3, 0.3, 0.3))
    g.lathe(T((0, -0.1, -drop - 0.12)), [(0.0, 0.0), (0.5, 0.0), (0.5, 0.05), (0.46, 0.06), (0.46, 0.13), (0.0, 0.13)], 40)
    return b.done()


def back(frame, drop=0.5):
    """REAR view, under the exchangers: open. A narrow ribbed spine from the chest's back down to the pelvis; a ram
    each side of it, from a clevis under the chest's rear edge down and in to a clevis on the pelvis (the waist's
    pitch drives the rear view draws bare); a pipe out of each exchanger's foot, bent in to the spine; small
    manifolds. Nothing here is closed by armour."""
    b = M.Build("Back", None, frame)
    g, m, st = b[D], b["machine"], b["steel"]
    g.box(T((0, -0.5, 0.5 * (0.5 - drop))), (0.26, 0.3, 0.5 + drop))
    for k in range(7):
        m.box(T((0, -0.66, 0.42 - k * (0.42 + drop) / 6.5)), (0.34, 0.05, 0.05))
    for s in (-1, 1):
        top, foot = Vector((s * 0.6, -0.72, 0.3)), Vector((s * 0.34, -0.6, -drop - 0.3))
        mid = top.lerp(foot, 0.58)
        g.box(T(top + Vector((0, 0.08, 0.06))), (0.16, 0.22, 0.2))
        g.rod(top, mid, 0.075, 16)
        m.rod(top.lerp(foot, 0.52), mid, 0.085, 16)
        st.rod(mid, foot, 0.04, 12)
        g.box(T(foot), (0.14, 0.16, 0.16))
        m.cylinder(F(top, (1, 0, 0)), 0.045, 0.24, 12)
        m.cylinder(F(foot, (1, 0, 0)), 0.04, 0.22, 12)
        x = s * 0.44
        pts = [Vector((x, -1.0, 0.36)), Vector((x, -1.0, 0.1)), Vector((x - s * 0.06, -0.92, -0.08)), Vector((s * 0.2, -0.72, -0.2)), Vector((s * 0.16, -0.62, -0.42))]
        for p, q in zip(pts, pts[1:]):
            g.rod(p, q, 0.06, 12)
        for p in pts[1:-1]:
            m.cylinder(T(p), 0.07, 0.07, 12)
        g.box(T((s * 0.82, -0.5, 0.02)), (0.26, 0.3, 0.2))
        m.rod(Vector((s * 0.82, -0.66, 0.02)), Vector((s * 0.5, -0.7, -0.3)), 0.03, 8)
    return b.done()


def tri(g, frame, size=0.3):
    """The sheet's marking: a hollow triangle, point down, on a frame (z out, y up)."""
    frame = Matrix(frame)
    for k in range(3):
        a0, a1 = math.radians(270 + 120 * k), math.radians(270 + 120 * (k + 1))
        p0, p1 = Vector((math.cos(a0), math.sin(a0), 0)) * size * 0.58, Vector((math.cos(a1), math.sin(a1), 0)) * size * 0.58
        mid, d = (p0 + p1) / 2, (p1 - p0)
        g.box(frame @ T(mid) @ Matrix.Rotation(math.atan2(d.y, d.x), 4, "Z") @ T((0, 0, 0.004)), (d.length + 0.03, 0.035, 0.008))
    return g


def band_frame(x=0.0, lift=0.0):
    """The band's face: a frame at its middle, x along it (to the mech's left), y up, z out, `lift` proud."""
    (z1, z2), y1, y2 = BAND, 0.85, 0.88
    return F((0, 0.5 * (y1 + y2), 0.5 * (z1 + z2)), (0, z2 - z1, y1 - y2), UP) @ T((x, 0, lift))


def cheek_frame(s, lift=0.0):
    """The band's clipped corner on side s (+1 the mech's right): a frame at its middle, z out."""
    z1, z2 = BAND
    n = Vector((s * STEEP, 1.0, 0)).normalized()
    return F(Vector((s * (FLAT + 0.5 * CLIP), 0.865 - 0.5 * STEEP * CLIP, 0.5 * (z1 + z2))) + n * lift, n, UP)


def marks(frame, host):
    """Hero view: 07 and the triangle on the band's plate, 01 on the right cheek, the triangle on each pauldron's
    outer plate, a yellow one on the left shoulder's lid."""
    b = M.Build("Marks", None, frame)
    tri(b["stencil"], band_frame(0.25, 0.095), 0.2)
    for s in (-1, 1):
        p = PAULDRON[s]
        tri(b["stencil"], F((p["at"][0] + s * (0.5 * p["w"] + 0.055), p["at"][1], p["at"][2] + 0.05), (s, 0, 0), UP), 0.34)
    p = PAULDRON[-1]
    tri(b["hazard"], F((p["at"][0], p["at"][1] + 0.65 + 0.075, p["at"][2] - 0.08), FRONT, UP), 0.3)
    out = b.done()
    inv = host.matrix_world.inverted() @ frame
    import flatmark          # through surface.numeral and the decal path: read left to right whatever frame carries them
    out.append(flatmark.numeral(host, inv @ band_frame(-0.2, 0.095), "07", 0.2 * 0.72, "stencil", "Mark07"))
    out.append(flatmark.numeral(host, inv @ cheek_frame(1, 0.055), "01", 0.2 * 0.72, "stencil", "Mark01"))
    return out


def detail():
    """The detail pass, by surface.py on the plates before they are frozen (its Skin reads a massing plate's own
    face): a sunk panel and vent slots in the lower face's centre box, panel lines and a port on the lower plates,
    a hatch on the left glacis, a panel line and a sunk panel on each pauldron's front, bolt rows inside the rims of
    the band's plates and the pauldrons' outer plates, bitten edges. Each feature is tried on its own: one that
    misses its plate is reported, not drawn. Returns (made, failed)."""
    import surface as S
    S.materials()
    made, failed = [0], []

    def on(plate, steps):
        if plate not in bpy.data.objects:
            failed.append(f"{plate}: no such plate")
            return
        skin = S.Skin(plate)
        for label, step in steps:
            try:
                step(skin)
                made[0] += 1
            except Exception as error:      # a ray that misses, a rim too short: say so and go on
                failed.append(f"{plate} {label}: {type(error).__name__} {error}")
        try:
            lost = skin.prune()
            if lost:
                failed.append(f"{plate}: {lost} cutters fall where the plate is cut away; left out")
            skin.commit()
        except BaseException as error:
            failed.append(f"{plate} commit: {type(error).__name__} {error}")

    fwd = (0, -1, 0)
    ray = lambda x, z: ((x, 4.0, z), fwd)                                                       # noqa: E731
    rim = lambda k, spacing=0.22: (f"bolts on rim {k}", lambda s: S.bolt_row(s, S.along(s, ("rim", k), spacing=spacing, offset=0.06, margin=0.08), r=0.016))   # noqa: E731
    z0, z1 = BAND
    on("Torso.Band07", [rim(0), rim(2), ("line", lambda s: S.panel_line(s, ("line", (0.02, 4, z0), (0.02, 4, z1), fwd), gap=0.02)), ("dings", lambda s: S.edge_dings(s, ("rim", 0), count=7, seed=2))])
    on("Torso.LowerMid", [("inset", lambda s: S.inset(s, s.at(*ray(0.0, 0.33)), (0.4, 0.16))), ("slots", lambda s: S.vent_slots(s, S.along(s, ("line", (-0.18, 4, 0.17), (0.18, 4, 0.17), fwd), count=3, turn=90), 0.1, 0.03))])
    for tag, sx in (("L", -1), ("R", 1)):
        on(f"Torso.Cheek{tag}", [rim(0), rim(2)])
        on(f"Torso.Lower{tag}", [("line", lambda s, sx=sx: S.panel_line(s, ("line", (sx * 0.42, 4, 0.3), (sx * 0.7, 4, 0.3), fwd), gap=0.02)), ("port", lambda s, sx=sx: S.access_port(s, s.at(*ray(sx * 0.52, 0.2)), 0.05)), rim(0, 0.26)])
        on(f"Torso.Glacis{tag}", [("hatch", lambda s, sx=sx: S.hatch(s, s.at((sx * 0.82, 0.7, 3.0), (0, 0, -1), up=(0, 1, 0)), (0.22, 0.2))) if sx < 0 else ("port", lambda s, sx=sx: S.access_port(s, s.at((sx * 0.82, 0.7, 3.0), (0, 0, -1), up=(0, 1, 0)), 0.06))])
        p = PAULDRON[sx]
        on(f"Pauldron{tag}.Front", [("line", lambda s, p=p: S.panel_line(s, ("line", (-0.4, 4, -0.5 * p["h"] + 0.42), (0.4, 4, -0.5 * p["h"] + 0.42), fwd), gap=0.022)),
                                    ("inset", lambda s, sx=sx: S.inset(s, s.at((sx * 0.14, 4, 0.02), fwd), (0.3, 0.16))), rim(0, 0.26), ("dings", lambda s, sx=sx: S.edge_dings(s, ("rim", 0), count=6, seed=4 + sx))])
        on(f"Pauldron{tag}.Outer", [rim(0, 0.26), rim(2, 0.26)])
    print(f"DETAIL: {made[0]} features made, {len(failed)} failed" + "".join("\n  DETAIL FAILED " + f for f in failed), flush=True)
    return made[0], failed
