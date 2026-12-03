"""WYVERN's body under the wings (images/35.webp; design prompt in batch3-design-prompts.md): a narrow upright
torso built mass first (massing.py), a tall head with a narrow canopy, compact arms on kit joints, long digitigrade
legs with jump units in the calves. Every function draws one part and names the view or inset it is from.

Torso coordinates: origin on the waist ring's top, x to the mech's right, y forward, z up. Limb parts are drawn
upright (x outboard, y forward, z up along the limb) and seated by mechlib.seat, or in a folding limb's own
coordinates (x along the spar, y its front, z along the hinge)."""
import math

import bpy
from mathutils import Matrix, Vector

import hardpoint as H
import massing as MS
import mechlib as M
import wings as W

F, T = M.frame_at, Matrix.Translation
CORE = "gunmetal"
# the torso's stations, waist to collar: (z, half width, front y, back y)
TORSO = ((0.0, 0.52, 0.5, -0.5), (0.9, 0.78, 1.0, -0.72), (1.85, 1.12, 0.86, -0.9), (2.55, 0.92, 0.52, -0.98), (3.0, 0.6, 0.3, -0.8))
HELMET = ((2.8, 0.6, 0.5, -0.66), (3.45, 0.58, 0.72, -0.66), (4.0, 0.5, 0.56, -0.56), (4.3, 0.32, 0.2, -0.4))
PROJECTOR = (0.0, 1.0, 1.3)       # the particle projector's mouth: on the breast's prow, where the front views draw the lens
PROJECTOR_R = 0.42


def _ring(z, h, f, b):
    return [(0, f, z), (0.62 * h, 0.86 * f, z), (h, 0.25 * f, z), (h, 0.55 * b, z), (0.6 * h, b, z), (0, b, z), (-0.6 * h, b, z), (-h, 0.55 * b, z), (-h, 0.25 * f, z), (-0.62 * h, 0.86 * f, z)]


def loft(stations):
    """A closed cage from stations (z, half width, front, back): ten points a ring, capped."""
    pts = [p for s in stations for p in _ring(*s)]
    n, faces = 10, []
    for i in range(len(stations) - 1):
        for j in range(n):
            faces.append([i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j])
    faces.append(list(reversed(range(n))))
    faces.append([(len(stations) - 1) * n + j for j in range(n)])
    return pts, faces


def band(axis, lo=None, hi=None):
    return ([MS.half(axis, -1, lo)] if lo is not None else []) + ([MS.half(axis, 1, hi)] if hi is not None else [])


def torso_mass(frame, mat="khaki"):
    """Front, side and rear views: the torso as one closed mass, narrow at the waist, a deep prow at the breast
    where the projector sits, widest at the shoulders, drawn in to the collar."""
    return MS.solid("Torso.mass", *loft(TORSO), frame, mat, levels=1)


def helmet_mass(frame, mat="khaki"):
    """COCKPIT & SENSOR CANOPY inset and the front view: a tall narrow head, deepest at the brow."""
    return MS.solid("Helmet.mass", *loft(HELMET), frame, mat, levels=1)


def projector_cut(frame):
    """The deep cylindrical socket the particle projector sits in, as a cutter through the breast."""
    x, y, z = PROJECTOR
    return MS.drum("Projector.cut", (x, y - 0.45, z), (0, 1, 0), PROJECTOR_R + 0.07, 1.6, frame)


def cockpit_cut(frame):
    """The recessed cockpit beneath the canopy: a slot across the helmet's face."""
    return MS.slab("Cockpit.cut", (0, 0.7, 3.3), (0.78, 0.5, 0.2), frame)


def torso_plates(mass, cutters):
    """The mass split into its plates, each at its own depth: a proud centre breast plate round the projector's
    socket, a breast plate each side stepping back to the shoulder, a collar, a belly lame, a flank each side and
    one back plate."""
    specs = (("Breast", band("x", -0.4, 0.4) + band("y", 0.1) + band("z", 0.55, 2.3), 0.12, 0.1),
             ("BreastL", band("x", None, -0.45) + band("y", -0.02) + band("z", 0.78, 2.42), 0.06, 0.08), ("BreastR", band("x", 0.45) + band("y", -0.02) + band("z", 0.78, 2.42), 0.06, 0.08),
             ("Collar", band("z", 2.5) + band("y", -0.35), 0.09, 0.08), ("Belly", band("z", 0.06, 0.48) + band("y", 0.0), 0.05, 0.07),
             ("FlankL", band("x", None, -0.3) + band("y", -0.78, -0.1) + band("z", 0.3, 2.3), 0.035, 0.07), ("FlankR", band("x", 0.3) + band("y", -0.78, -0.1) + band("z", 0.3, 2.3), 0.035, 0.07),
             ("Back", band("y", None, -0.6) + band("z", 0.35, 2.2) + band("x", -0.7, 0.7), 0.05, 0.08))
    out = []
    for name, keep, proud, wall in specs:
        p = MS.plate(f"Torso.{name}", mass, keep, proud, wall, cutters=cutters, bevel=0.03)
        if p is not None:
            out.append(p)
    return out


def helmet_plates(mass, cutters):
    """The helmet's shell: a face plate, a cheek each side, a crown behind the canopy."""
    specs = (("Face", band("y", 0.2) + band("x", -0.36, 0.36) + band("z", 2.9, 3.75), 0.07), ("CheekL", band("x", None, -0.3) + band("z", 2.95, 4.0) + band("y", -0.4), 0.05),
             ("CheekR", band("x", 0.3) + band("z", 2.95, 4.0) + band("y", -0.4), 0.05), ("Crown", band("y", None, -0.02) + band("z", 3.3) + band("x", -0.2, 0.2), 0.06))
    return [p for p in (MS.plate(f"Helmet.{name}", mass, keep, proud, 0.06, cutters=cutters, bevel=0.02) for name, keep, proud in specs) if p is not None]


def core_of(mass, shrink=0.1, cutters=()):
    """What is left of a mass under its plates: the dark core, `shrink` under the surface, the wells cut into it."""
    for v in mass.data.vertices:
        v.co -= v.normal * shrink
    M.assign(mass, CORE)
    if cutters:
        MS.carve(mass, list(cutters))
    mass.name = mass.name.replace(".mass", ".core")
    return mass


def canopy(frame):
    """COCKPIT & SENSOR CANOPY inset: the narrow amber canopy over the head's brow, a free cage of 6 authored
    vertices under a mirror (9 built), no crease, no pole; behind it a dark frame, and in the cockpit's slot under
    it a strip of dark glass and two small optics."""
    if "canopy" not in M.MATS:
        M.material("canopy", (0.09, 0.03, 0.006), 0.0, 0.05, coat=1.0)
    b = M.Build("Canopy", None, frame)
    sheet = {"mirror": True, "verts": [[0, -0.02, 4.5], [0, 0.56, 4.3], [0, 0.86, 3.66], [0.34, -0.08, 4.12], [0.42, 0.46, 3.95], [0.36, 0.76, 3.6]], "faces": [[0, 3, 4, 1], [1, 4, 5, 2]], "creases": [], "poles": [], "rim": 0}
    glass = M.shell_action("Canopy.glass", sheet, b, "canopy", thickness=0.03, levels=3, bevel=0.0)
    for p in glass.data.polygons:
        p.use_smooth = True
    g = b[CORE + ":frame"]
    g.hull([(-0.36, -0.25, 4.0), (0.36, -0.25, 4.0), (-0.28, -0.2, 4.4), (0.28, -0.2, 4.4), (-0.36, 0.66, 3.5), (0.36, 0.66, 3.5), (-0.26, 0.34, 4.2), (0.26, 0.34, 4.2)])
    b["glass:slit"].box(T((0, 0.56, 3.3)), (0.7, 0.1, 0.14))
    for s in (-1, 1):
        H.lens(b, F((s * 0.24, 0.72, 3.05), (0, 1, 0), (0, 0, 1)), 0.07, steps=2, depth=0.03)
    return b.done() + [glass]


def dorsal_yoke(frame, x=1.55, y=-1.0, z=3.1, r=0.5):
    """Design prompt: 'massive reinforced dorsal rotary bearings behind the shoulders'. The yoke that carries the two
    bearings: a deep cross beam behind the collar from bearing to bearing, a spine block down the back, gussets."""
    b = M.Build("Dorsal", None, frame)
    g, k = b[CORE + ":yoke"], b["khaki:plate"]
    g.hull([(-x, y + 0.5, z - 0.75), (x, y + 0.5, z - 0.75), (-x, y - 0.25, z - 0.6), (x, y - 0.25, z - 0.6), (-x, y + 0.5, z + 0.1), (x, y + 0.5, z + 0.1), (-x, y - 0.25, z + 0.25), (x, y - 0.25, z + 0.25)])
    g.hull([(-0.55, -0.7, 0.7), (0.55, -0.7, 0.7), (-0.45, -1.2, 1.0), (0.45, -1.2, 1.0), (-0.6, -0.7, z - 0.2), (0.6, -0.7, z - 0.2), (-0.55, -1.3, z - 0.3), (0.55, -1.3, z - 0.3)])
    k.hull([(-0.5, -1.22, 1.05), (0.5, -1.22, 1.05), (-0.4, -1.34, 1.3), (0.4, -1.34, 1.3), (-0.58, -1.32, z - 0.5), (0.58, -1.32, z - 0.5), (-0.5, -1.44, z - 0.7), (0.5, -1.44, z - 0.7)])
    for s in (-1, 1):
        g.hull([(s * 0.6, -0.9, 1.6), (s * 0.6, -1.25, 1.6), (s * (x - 0.3), y + 0.2, z - 0.75), (s * (x - 0.3), y - 0.2, z - 0.6), (s * 0.6, -0.9, z - 0.7), (s * 0.6, -1.25, z - 0.6)])
        k.hull([(s * 0.75, y - 0.27, z - 0.5), (s * (x + 0.1), y - 0.27, z - 0.5), (s * 0.75, y - 0.36, z - 0.4), (s * (x + 0.1), y - 0.36, z - 0.4), (s * 0.75, y - 0.27, z + 0.2), (s * (x + 0.1), y - 0.27, z + 0.2),
                (s * 0.75, y - 0.36, z + 0.1), (s * (x + 0.1), y - 0.36, z + 0.1)])
    return b.done()


def shoulder(frame, side, at):
    """Front view: the shoulder, a ribbed drum out of the torso's flank to the arm's bearing and a small faceted cap
    over it: the arms sit close to the torso (design prompt)."""
    b = M.Build(f"Shoulder{'L' if side < 0 else 'R'}", None, frame)
    x, y, z = at
    g = b[CORE]
    g.lathe(F((side * 0.95, y, z), (side, 0, 0)), [(0, 0), (0.44, 0), (0.44, 0.18), (0.36, 0.2), (0.36, abs(x) - 1.1), (0.42, abs(x) - 1.08), (0.42, abs(x) - 0.92), (0, abs(x) - 0.92)], 32)
    k = b["khaki:cap"]
    pts = [(1.02, -0.5, 0.25), (1.02, 0.52, 0.25), (1.05, -0.46, 0.62), (1.05, 0.46, 0.62), (abs(x) + 0.42, -0.42, 0.46), (abs(x) + 0.42, 0.42, 0.46), (abs(x) + 0.62, -0.36, 0.05), (abs(x) + 0.62, 0.36, 0.05),
           (abs(x) + 0.6, -0.3, -0.35), (abs(x) + 0.6, 0.3, -0.35), (1.3, -0.5, 0.2), (1.3, 0.52, 0.2)]
    k.hull([(side * px, y + py, z + pz) for px, py, pz in pts])
    return b.done()


def limb_plate(b, tag, stations, mat="khaki", wall=0.05, levels=1):
    """A limb's wrap-round plate as a minimal free cage under a mirror: stations top to bottom, each (z, the ridge's
    y on the seam, the crease's (x, y), the flank's (x, y), the rear edge's (x, y)): four authored vertices a
    station. The crease column is the one hard line (the proud centre panel's edge); the rim is free; no poles."""
    verts, n = [], len(stations)
    for z, ridge, crease, flank, rear in stations:
        verts += [[0, ridge, z], [crease[0], crease[1], z], [flank[0], flank[1], z], [rear[0], rear[1], z]]
    faces = [[4 * i + j, 4 * i + j + 1, 4 * (i + 1) + j + 1, 4 * (i + 1) + j] for i in range(n - 1) for j in range(3)]
    sheet = {"mirror": True, "verts": verts, "faces": faces, "creases": [[4 * i + 1, 4 * (i + 1) + 1, 1.0] for i in range(n - 1)], "poles": [], "rim": 0}
    name = f"{b.name}.{tag}"
    obj = M.shell_action(name, sheet, b, mat, thickness=wall, levels=levels, bevel=0.01)
    edges = 2 * (3 * n + 4 * (n - 1)) - (n - 1)        # both halves; the seam's column is shared
    W.CAGES[name] = {"verts": 7 * n, "authored": 4 * n, "faces": 6 * (n - 1), "edges": edges, "creased_inside": 2 * (n - 1), "poles": 0}
    return obj


def disc(g, frame, r, t):
    g.lathe(frame, [(0, 0), (r, 0), (r, 0.6 * t), (0.86 * r, t), (0.6 * r, t), (0.6 * r, 0.7 * t), (0.3 * r, 0.7 * t), (0.3 * r, 1.2 * t), (0, 1.2 * t)], 32)


def thigh(b, L=2.2):
    """Hero view, the left leg: the thigh, a long plate wrapped round the front and both flanks, proud down its
    centre, a rear cuisse, the hip's ringed disc outboard. Origin at mid-thigh, the hip at +L/2."""
    h = 0.5 * L
    limb_plate(b, "plate", [(h - 0.1, 0.66, (0.24, 0.6), (0.62, 0.24), (0.66, -0.36)), (0.0, 0.8, (0.3, 0.72), (0.7, 0.3), (0.74, -0.42)), (-h + 0.15, 0.6, (0.2, 0.54), (0.5, 0.2), (0.54, -0.28))])
    b["khaki:cuisse"].hull([(-0.4, -0.42, h - 0.3), (0.4, -0.42, h - 0.3), (-0.44, -0.6, 0.2), (0.44, -0.6, 0.2), (-0.34, -0.5, -h + 0.5), (0.34, -0.5, -h + 0.5), (-0.36, -0.36, h - 0.3), (0.36, -0.36, -h + 0.5), (-0.36, -0.36, -h + 0.5),
                            (0.36, -0.36, h - 0.3)])
    disc(b[CORE], F((0.44, 0, h), (1, 0, 0)), 0.55, 0.2)
    disc(b[CORE], F((0.42, 0, -h), (1, 0, 0)), 0.44, 0.22)
    disc(b[CORE], F((-0.42, 0, -h), (-1, 0, 0)), 0.4, 0.16)


def shin(b, L=2.4):
    """Hero view and LEG PROPULSION UNIT inset; design prompt: 'jump propulsion units built into the calves'. A slim
    greave over the front; behind it the calf's jump unit: a cowl, an intake grille, the banded nozzle firing down
    the leg. Origin at mid-shin."""
    h = 0.5 * L
    limb_plate(b, "greave", [(h - 0.2, 0.5, (0.16, 0.45), (0.42, 0.18), (0.45, -0.12)), (0.1, 0.58, (0.19, 0.52), (0.48, 0.22), (0.5, -0.16)), (-h + 0.25, 0.44, (0.13, 0.4), (0.34, 0.15), (0.36, -0.08))])
    k = b["khaki:cowl"]
    k.hull([(-0.36, -0.3, h - 0.3), (0.36, -0.3, h - 0.3), (-0.3, -0.62, h - 0.45), (0.3, -0.62, h - 0.45), (-0.4, -0.86, 0.3), (0.4, -0.86, 0.3), (-0.38, -0.3, -0.15), (0.38, -0.3, -0.15), (-0.36, -0.8, -0.1), (0.36, -0.8, -0.1)])
    H.louvres(b[CORE + ":grille"], F((0, -0.76, 0.52), (0, -1, 0.42), (0, 0, 1)), 0.5, 0.4, 5, depth=0.05, frame=0.04)
    W.nozzle(b, F((0, -0.56, -0.02), (0, -0.1, -1), (0, 1, 0)), r=0.3, length=1.0, mat=CORE + ":nozzle")
    disc(b[CORE], F((0.4, 0, -h), (1, 0, 0)), 0.38, 0.2)
    disc(b[CORE], F((-0.4, 0, -h), (-1, 0, 0)), 0.36, 0.14)


def cannon_bone(b, L=1.55):
    """Hero view, below the calf (the digitigrade leg's third link): a narrow plated bone, a guard down its front,
    twin exposed actuator rods behind. Origin at its middle."""
    h = 0.5 * L
    b["khaki"].hull([(-0.22, 0.2, h - 0.2), (0.22, 0.2, h - 0.2), (-0.16, 0.36, 0.0), (0.16, 0.36, 0.0), (-0.2, 0.22, -h + 0.25), (0.2, 0.22, -h + 0.25), (-0.3, 0.0, h - 0.2), (0.3, 0.0, h - 0.2), (-0.3, 0.0, -h + 0.25), (0.3, 0.0, -h + 0.25)])
    for s in (-1, 1):
        b["steel:rod"].rod((s * 0.2, -0.3, h - 0.25), (s * 0.2, -0.3, -h + 0.5), 0.04, 12)
        b[CORE].rod((s * 0.2, -0.3, h - 0.25), (s * 0.2, -0.3, 0.1), 0.075, 14)


def pelvis(b):
    """Front and rear views: a narrow pelvis, a codpiece wedge in front, a tail plate behind, both hung low."""
    k = b["khaki"]
    k.hull([(-0.34, 0.5, 0.25), (0.34, 0.5, 0.25), (-0.26, 0.74, -0.2), (0.26, 0.74, -0.2), (-0.12, 0.6, -1.0), (0.12, 0.6, -1.0), (-0.3, 0.42, -0.9), (0.3, 0.42, -0.9), (-0.34, 0.4, 0.25), (0.34, 0.4, 0.25)])
    k.hull([(-0.36, -0.5, 0.25), (0.36, -0.5, 0.25), (-0.3, -0.7, -0.2), (0.3, -0.7, -0.2), (-0.2, -0.56, -0.8), (0.2, -0.56, -0.8), (-0.34, -0.42, -0.7), (0.34, -0.42, -0.7), (-0.36, -0.42, 0.25), (0.36, -0.42, 0.25)])
    b[CORE].box(T((0, 0, -0.5)), (0.5, 0.8, 0.9))


def upper_arm(b, L):
    """Front view: the upper arm, a faceted sleeve with a ridge down its front. Folding-limb coordinates."""
    b["khaki"].hull([(0.2, 0.2, -0.27), (0.2, 0.2, 0.27), (0.2, -0.24, -0.25), (0.2, -0.24, 0.25), (0.5 * L, 0.33, -0.15), (0.5 * L, 0.33, 0.15), (0.5 * L, 0.2, -0.32), (0.5 * L, 0.2, 0.32),
                     (L - 0.3, 0.26, -0.24), (L - 0.3, 0.26, 0.24), (L - 0.3, -0.22, -0.22), (L - 0.3, -0.22, 0.22), (0.5 * L, -0.28, -0.28), (0.5 * L, -0.28, 0.28)])
    for s in (-1, 1):
        disc(b[CORE], F((L, 0, s * 0.2), (0, 0, s)), 0.24, 0.1)
        disc(b[CORE], F((0, 0, s * 0.3), (0, 0, s)), 0.3, 0.1)
