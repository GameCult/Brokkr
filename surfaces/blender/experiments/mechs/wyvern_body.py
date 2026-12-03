"""WYVERN's body under the wings (images/35.webp; design prompt in batch3-design-prompts.md), second pass, mass
first: a tall narrow hull raked forward along its keel, a deep socket for the chest projector, a narrow canopy
over a recessed cockpit, long digitigrade legs under sculpted plates with jump units in the calves.

Order (mech-pass2-common): torso_mass and helmet_mass are closed solids checked against the hero and front
silhouettes; the wells (projector_cut, cockpit_cut) are carved from them; then the plates. A plate here is
applique(): a flat, chamfered slab whose outline is drawn on a view of the mass and whose face stands `proud` of
the mass's surface under it, so every plate has its own depth and the dark mass shows in the gaps between them.
The two lapels are one mirrored free cage (lapels()), fitted to their traced edges through the hero camera
(wyvern.py with WYVERN_FIT=1: brokkr_reference.fit_shell; the result is wyvern_fit.json).

Torso coordinates: origin on the waist ring's top, x to the mech's right, y forward, z up the torso's own axis,
which wyvern.py rakes forward (LEAN). Limb parts are drawn upright (x outboard, y forward, z up along the limb)
and seated by mechlib.seat, or in a folding limb's own coordinates (x along the spar, y its front, z along the
hinge)."""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

import hardpoint as H
import massing as MS
import mechlib as M
import wings as W

F, T = M.frame_at, Matrix.Translation
CORE = "gunmetal"
PALE, DARK = "olive_light", "olive"
LEAN = 6.0          # degrees the torso's axis is raked forward. The side elevation hunches it 16 or more; the hero does not: its solve puts the
                    # shoulders 0.8 m before the hips, and the lapels' trace-fit, blocked in on a 16 degree torso, came back 0.85 m aft of it
# the torso's stations, waist to collar: (z, half width, front y, back y). The front is the character line: the keel
# swells to a prow at the projector and falls back to the collar.
TORSO = ((-0.15, 0.5, 0.45, -0.5), (0.45, 0.56, 0.5, -0.6), (1.0, 0.7, 0.72, -0.8), (1.55, 0.8, 0.84, -0.92), (2.2, 0.88, 0.8, -1.0), (2.9, 0.84, 0.55, -1.05), (3.4, 0.55, 0.4, -0.85))
HELMET = ((3.25, 0.36, 0.42, -0.5), (3.7, 0.44, 0.78, -0.58), (4.2, 0.42, 0.72, -0.52), (4.62, 0.27, 0.3, -0.3))
PROJECTOR = (0.0, 1.0, 1.5)       # the particle projector's mouth: the prow's point
PROJECTOR_R = 0.34
BEARING = (1.83, -0.24, 3.46)      # the wing bearing's seat on the yoke's stub, right side, behind the shoulder: the race faces aft and outboard, the cowl reaches forward beside the head
SHOULDER = (1.5, 0.5, 2.42)


def _ring(z, h, f, b):
    return [(0, f, z), (0.55 * h, 0.8 * f, z), (h, 0.3 * f, z), (h, 0.6 * b, z), (0.6 * h, b, z), (0, b, z), (-0.6 * h, b, z), (-h, 0.6 * b, z), (-h, 0.3 * f, z), (-0.55 * h, 0.8 * f, z)]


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


def torso_mass(frame, mat="khaki"):
    """Hero, front and side views: the torso as one closed mass. A tall narrow hull, 1.0 m across at the waist and
    1.76 m at the chest, its keel running out to a prow at the projector and back to a narrow collar."""
    return MS.solid("Torso.mass", *loft(TORSO), frame, mat, levels=1)


def helmet_mass(frame, mat="khaki"):
    """COCKPIT & SENSOR CANOPY inset and the hero view: a tall narrow head, deepest at the brow."""
    return MS.solid("Helmet.mass", *loft(HELMET), frame, mat, levels=1)


def projector_cut(frame):
    """The deep cylindrical socket the particle projector sits in, as a cutter through the prow."""
    x, y, z = PROJECTOR
    return MS.drum("Projector.cut", (x, y - 0.5, z), (0, 1, 0), PROJECTOR_R + 0.09, 1.9, frame)


def cockpit_cut(frame):
    """The recessed cockpit beneath the canopy: a slot across the helmet's face, under the brow."""
    return MS.slab("Cockpit.cut", (0, 0.72, 3.93), (0.6, 0.6, 0.24), frame)


def core_of(mass, shrink=0.05, cutters=()):
    """What is left of a mass under its plates: the dark core, `shrink` under the surface, the wells cut into it."""
    for v in mass.data.vertices:
        v.co -= v.normal * shrink
    M.assign(mass, CORE)
    if cutters:
        MS.carve(mass, list(cutters))
    mass.name = mass.name.replace(".mass", ".core")
    return mass


# --- plates ---------------------------------------------------------------------------------------------------------------
VIEW = {"front": ((1, 0, 0), (0, 0, 1), (0, 1, 0)), "back": ((1, 0, 0), (0, 0, 1), (0, -1, 0)), "right": ((0, 1, 0), (0, 0, 1), (1, 0, 0)), "left": ((0, 1, 0), (0, 0, 1), (-1, 0, 0)),
        "top": ((1, 0, 0), (0, 1, 0), (0, 0, 1))}
PLATES = []        # (name, view, corners, proud, thick): the catalogue of what applique() drew


class Surface:
    """A mass's surface as built, read by rays in the mass's own frame."""

    def __init__(self, mass):
        bm = bmesh.new()
        bm.from_mesh(mass.data)
        self.bvh, self.bm = BVHTree.FromBMesh(bm), bm

    def depth(self, view, u, v):
        """How far along a view's outward axis the surface stands under the point (u, v) of the view; None off it."""
        a, b, n = (Vector(q) for q in VIEW[view])
        hit = self.bvh.ray_cast(a * u + b * v + n * 9.0, -n)
        return None if hit[0] is None else hit[0].dot(n)


def applique(b, surf, view, outline, proud=0.1, thick=0.1, ch=0.04, mat="khaki", tag=None):
    """One armour plate: `outline` is a convex polygon [(u, v)] drawn on a view of the mass (front and back: x, z;
    right and left: y, z; top: x, y). The plate is flat: its face is the plane through the surface under its
    corners, raised until it stands `proud` of the surface everywhere under the outline, so a plate over a curve
    stands off it at its edges and never sinks into it. `thick` is its wall, `ch` its chamfer."""
    a, bb, n = (Vector(q) for q in VIEW[view])
    cu, cv = sum(p[0] for p in outline) / len(outline), sum(p[1] for p in outline) / len(outline)
    samples = list(outline) + [((p[0] + q[0]) / 2, (p[1] + q[1]) / 2) for p, q in zip(outline, outline[1:] + outline[:1])] + [(cu, cv)] + [((p[0] + cu) / 2, (p[1] + cv) / 2) for p in outline]
    hits = [(u, v, surf.depth(view, u, v)) for u, v in samples]
    known = [h for h in hits if h[2] is not None]
    if len(known) < 3:
        raise SystemExit(f"applique {b.name}.{tag}: the outline misses the mass")
    # least squares plane d = p*u + q*v + r through the samples that hit, then lifted clear
    import numpy as np
    A = np.array([[u, v, 1.0] for u, v, _ in known])
    p, q, r = np.linalg.lstsq(A, np.array([d for _, _, d in known]), rcond=None)[0]
    r += max(d - (p * u + q * v + r) for u, v, d in known) + proud
    plane = lambda u, v: p * u + q * v + r      # noqa: E731
    pts = []
    for u, v in outline:
        du, dv = cu - u, cv - v
        k = 1.5 * ch / max(math.hypot(du, dv), 1e-6)
        pts.append(a * (u + du * k) + bb * (v + dv * k) + n * plane(u, v))
        pts.append(a * u + bb * v + n * (plane(u, v) - ch))
        pts.append(a * u + bb * v + n * (plane(u, v) - thick))
    b[f"{mat}:{tag}" if tag else mat].hull([tuple(x) for x in pts])
    PLATES.append((f"{b.name}.{tag or mat}", view, len(outline), round(proud, 3), round(thick, 3)))
    return plane


def mirrored(outline):
    return [(-u, v) for u, v in reversed(outline)]


LAPEL = {"mirror": True, "verts": [[0.4, 0.62, 3.02], [0.76, 0.48, 2.98], [0.42, 0.86, 2.5], [0.84, 0.66, 2.5], [0.46, 0.98, 1.98], [0.88, 0.78, 2.08]],
         "faces": [[0, 1, 3, 2], [2, 3, 5, 4]], "creases": [[2, 3, 1.0], [0, 2, 1.0], [2, 4, 1.0], [1, 3, 1.0], [3, 5, 1.0]], "corners": [[0, 1.0], [1, 1.0], [4, 1.0], [5, 1.0]], "poles": [], "rim": 0}
# the lapel's traced runs (wyvern.py, WYVERN_FIT=1): its inner edge and its outer edge, top to bottom, in authored vertices
LAPEL_RUNS = {"inner": [0, 2, 4], "outer": [1, 3, 5]}


def lapels(frame, sheet=None, mat=PALE):
    """Hero view: the two tall pale plates that run from the collar down either side of the breast and close on the
    projector, a V the head stands in. One mirrored free cage of 6 authored vertices (12 built), one crease across
    each (the step where the plate breaks at mid-height), the rim hard. `sheet` is the trace-fit's."""
    b = M.Build("Lapels", None, frame)
    obj = M.shell_action("Lapels.plate", sheet or LAPEL, b, mat, thickness=0.11, levels=2, bevel=0.02)
    W.CAGES["Lapels.plate"] = {"verts": 12, "authored": 6, "faces": 4, "edges": 14, "creased_inside": 2, "poles": 0, "fitted": sheet is not None}
    return obj


def torso_plates(frame, mass):
    """The torso's armour over its mass (hero and front views): fewer, bigger plates, each at its own depth. Front:
    the sternum over the projector, the projector's hexagonal shroud, a gorget, three belly lames stepping down
    to the waist; sides: a long flank plate and a hip plate; back: a spine plate and two shoulder blades."""
    s = Surface(mass)
    b = M.Build("Torso", None, frame)
    applique(b, s, "front", [(-0.27, 2.62), (0.27, 2.62), (0.36, 2.02), (0.0, 1.9), (-0.36, 2.02)], proud=0.2, thick=0.2, ch=0.05, mat=PALE, tag="sternum")
    applique(b, s, "front", [(-0.34, 3.3), (0.34, 3.3), (0.3, 2.72), (-0.3, 2.72)], proud=0.1, thick=0.14, mat="khaki", tag="gorget")
    for k, (z0, z1, w0, w1, proud) in enumerate(((0.78, 1.06, 0.34, 0.4, 0.2), (0.44, 0.74, 0.3, 0.34, 0.14), (0.06, 0.4, 0.26, 0.3, 0.08))):
        applique(b, s, "front", [(-w1, z1), (w1, z1), (w0, z0 + 0.06), (0.0, z0), (-w0, z0 + 0.06)], proud=proud, thick=0.12, mat="khaki", tag=f"lame{k}")
    for side, tag in ((1, "R"), (-1, "L")):
        view = "right" if side > 0 else "left"
        applique(b, s, view, [(-0.62, 2.7), (0.3, 2.62), (0.62, 1.5), (0.5, 1.02), (-0.5, 0.86)], proud=0.07, thick=0.1, mat=DARK, tag=f"flank{tag}")
        applique(b, s, view, [(-0.34, 2.36), (0.16, 2.3), (0.3, 1.66), (-0.3, 1.52)], proud=0.2, thick=0.1, mat="khaki", tag=f"flank_step{tag}")
        applique(b, s, view, [(-0.4, 0.74), (0.34, 0.86), (0.3, 0.1), (-0.36, 0.04)], proud=0.1, thick=0.1, mat="khaki", tag=f"hip{tag}")
        blade = [(0.34, 2.86), (0.74, 2.7), (0.7, 1.7), (0.3, 1.5)]
        applique(b, s, "back", blade if side > 0 else mirrored(blade), proud=0.09, thick=0.1, mat="khaki", tag=f"blade{tag}")
        cheek = [(0.4, 1.82), (0.72, 1.62), (0.66, 1.16), (0.44, 1.08)]
        applique(b, s, "front", cheek if side > 0 else mirrored(cheek), proud=0.08, thick=0.1, mat=DARK, tag=f"cheek{tag}")
    applique(b, s, "back", [(-0.24, 3.1), (0.24, 3.1), (0.3, 0.5), (-0.3, 0.5)], proud=0.2, thick=0.16, mat=DARK, tag="spine")
    applique(b, s, "back", [(-0.5, 0.42), (0.5, 0.42), (0.42, -0.08), (-0.42, -0.08)], proud=0.08, thick=0.1, mat="khaki", tag="lumbar")
    # the vent pods at the lapels' heads (hero: a slatted box above each), and the cooling stack down the spine
    g = b[CORE + ":vents"]
    for side in (-1, 1):
        b["khaki:pod"].hull([(side * x, y, z) for x, y, z in ((0.4, 0.5, 3.04), (0.8, 0.36, 3.04), (0.4, 0.74, 3.1), (0.8, 0.6, 3.1), (0.42, 0.36, 3.5), (0.78, 0.26, 3.5), (0.42, 0.66, 3.44), (0.78, 0.5, 3.44))])
        H.louvres(g, F((side * 0.6, 0.66, 3.28), (0, 1, 0.34), (0, 0, 1)), 0.3, 0.26, 4, depth=0.04, frame=0.03)
    for k in range(4):
        g.lathe(F((0, -1.22 + 0.03 * k, 2.7 - 0.52 * k), (0, -1, 0.1)), [(0, 0), (0.17, 0), (0.17, 0.1), (0.13, 0.12), (0.13, 0.04), (0, 0.04)], 24)
    return b.done(bevel=0.02)


def projector_shroud(frame):
    """PARTICLE PROJECTOR inset and the hero view: the hexagonal armoured shroud the socket's mouth stands in, proud
    of the prow, with six gussets back to the hull (the visible structural reinforcement)."""
    b = M.Build("Shroud", None, frame)
    x, y, z = PROJECTOR
    R = 0.58
    hexa = [(R * math.cos(math.radians(60 * k)), R * math.sin(math.radians(60 * k))) for k in range(6)]
    at = F((x, y - 0.56, z), (0, 1, 0), (0, 0, 1))
    solid, cut = M.Geo(), M.Geo()
    solid.prism(at, hexa, 0.5, 0.06)
    cut.cylinder(at @ T((0, 0, 0.25)), PROJECTOR_R + 0.07, 1.2, 40)
    H.drilled(b["khaki:shroud"], solid, cut)
    g = b[CORE + ":gusset"]
    for k in range(6):
        a = math.radians(30 + 60 * k)
        c, s = math.cos(a), math.sin(a)
        g.hull([(x + 0.5 * c * R / 0.58, y - 0.1, z + 0.5 * s), (x + 0.86 * c, y - 0.62, z + 0.86 * s), (x + 0.5 * c, y - 0.62, z + 0.5 * s),
                (x + 0.5 * c - 0.05 * s, y - 0.1, z + 0.5 * s + 0.05 * c), (x + 0.86 * c - 0.05 * s, y - 0.62, z + 0.86 * s + 0.05 * c), (x + 0.5 * c - 0.05 * s, y - 0.62, z + 0.5 * s + 0.05 * c)])
    return b.done(bevel=0.02)


def helmet_plates(frame, mass):
    """COCKPIT & SENSOR CANOPY inset: a face plate under the cockpit's slot, a brow over it, a cheek each side
    and a crown plate behind the canopy."""
    s = Surface(mass)
    b = M.Build("Helmet", None, frame)
    applique(b, s, "front", [(-0.2, 3.78), (0.2, 3.78), (0.27, 3.36), (0.0, 3.26), (-0.27, 3.36)], proud=0.09, thick=0.12, mat="khaki", tag="face")
    applique(b, s, "front", [(-0.3, 4.2), (0.3, 4.2), (0.34, 4.06), (-0.34, 4.06)], proud=0.12, thick=0.1, mat="khaki", tag="brow")
    for side, view in ((1, "right"), (-1, "left")):
        applique(b, s, view, [(-0.4, 4.3), (0.34, 4.24), (0.5, 3.5), (-0.44, 3.4)], proud=0.06, thick=0.09, mat=DARK, tag=f"cheek{'R' if side > 0 else 'L'}")
        applique(b, s, view, [(-0.36, 3.9), (0.1, 3.86), (0.14, 3.52), (-0.38, 3.48)], proud=0.16, thick=0.08, mat="khaki", tag=f"ear{'R' if side > 0 else 'L'}")
    applique(b, s, "back", [(-0.22, 4.46), (0.22, 4.46), (0.3, 3.5), (-0.3, 3.5)], proud=0.07, thick=0.1, mat="khaki", tag="crown")
    H.lens(b, F((0, 0.86, 3.56), (0, 1, 0.1), (0, 0, 1)), 0.09, steps=2, depth=0.04)       # the bright sensor under the cockpit (hero)
    b["glass:slit"].box(T((0, 0.5, 3.93)), (0.5, 0.06, 0.18))
    return b.done(bevel=0.016)


def canopy(frame):
    """COCKPIT & SENSOR CANOPY inset: the narrow canopy over the head's crown, dark amber glass, a free cage of 6
    authored vertices under a mirror (9 built), no crease, no pole, in a dark frame."""
    if "wyvern_canopy" not in M.MATS:      # mechlib's own "canopy" is a pale glass: the first pass used it unawares
        M.material("wyvern_canopy", (0.012, 0.005, 0.002), 0.0, 0.3, coat=0.15)     # dark amber, as the hero draws it: a full clear coat mirrors the sky and reads pale (pass 1, and this pass's first render)
    b = M.Build("Canopy", None, frame)
    sheet = {"mirror": True, "verts": [[0, -0.1, 4.78], [0, 0.5, 4.62], [0, 0.82, 4.1], [0.2, -0.14, 4.5], [0.25, 0.42, 4.36], [0.22, 0.74, 4.04]], "faces": [[0, 3, 4, 1], [1, 4, 5, 2]], "creases": [], "poles": [], "rim": 0}
    glass = M.shell_action("Canopy.glass", sheet, b, "wyvern_canopy", thickness=0.03, levels=3, bevel=0.0)
    for p in glass.data.polygons:
        p.use_smooth = True
    W.CAGES["Canopy.glass"] = {"verts": 9, "authored": 6, "faces": 4, "edges": 12, "creased_inside": 0, "poles": 0}
    g = b[CORE + ":frame"]
    g.hull([(-0.24, -0.26, 4.3), (0.24, -0.26, 4.3), (-0.18, -0.2, 4.68), (0.18, -0.2, 4.68), (-0.26, 0.7, 3.98), (0.26, 0.7, 3.98), (-0.2, 0.36, 4.5), (0.2, 0.36, 4.5)])
    return b.done() + [glass]


def dorsal_yoke(frame, seat=BEARING, r=0.5):
    """Design prompt: 'massive reinforced dorsal rotary bearings behind the shoulders'. The yoke that carries the two
    bearings: a deep cross beam behind the collar, an arm out to each bearing's seat (the seats face aft and 45
    degrees outboard), gussets down to the spine, and a round exhaust in each arm's aft face (rear view)."""
    b = M.Build("Dorsal", None, frame)
    g, k = b[CORE + ":yoke"], b["khaki:plate"]
    x, y, z = seat
    g.hull([(-0.9, -0.7, z - 0.6), (0.9, -0.7, z - 0.6), (-0.9, -1.3, z - 0.5), (0.9, -1.3, z - 0.5), (-0.9, -0.7, z + 0.3), (0.9, -0.7, z + 0.3), (-0.9, -1.3, z + 0.35), (0.9, -1.3, z + 0.35)])
    for s in (-1, 1):
        n = Vector((s * 0.7071, -0.7071, 0))        # the seat's normal: the way the race faces
        t = Vector((s * 0.7071, 0.7071, 0))
        c = Vector((s * x, y, z)) - n * 0.02
        arm = [c + t * u + Vector((0, 0, w)) - n * d for u in (-0.62, 0.62) for w in (-0.62, 0.62) for d in (0.0, 0.3)]
        g.hull([tuple(p) for p in arm] + [(s * 0.7, -0.75, z - 0.5), (s * 0.7, -1.3, z - 0.5), (s * 0.7, -0.75, z + 0.3), (s * 0.7, -1.3, z + 0.3)])
        g.hull([(s * 0.5, -0.9, 1.5), (s * 0.5, -1.2, 1.5), (s * (x - 0.3), y + 0.2, z - 0.6), (s * (x - 0.5), y - 0.1, z - 0.6), (s * 0.5, -0.9, z - 0.6), (s * 0.5, -1.25, z - 0.5)])
        k.hull([(s * 0.3, -1.32, z - 0.42), (s * 0.86, -1.32, z - 0.42), (s * 0.3, -1.42, z - 0.3), (s * 0.86, -1.42, z - 0.3), (s * 0.3, -1.32, z + 0.3), (s * 0.86, -1.32, z + 0.3), (s * 0.3, -1.42, z + 0.2), (s * 0.86, -1.42, z + 0.2)])
        g.lathe(F((s * 0.58, -1.4, z - 0.06), (0, -1, 0)), [(0, 0), (0.2, 0), (0.2, 0.1), (0.15, 0.12), (0.15, 0.03), (0, 0.03)], 28)
    return b.done()


def shoulder(frame, side, at=SHOULDER):
    """Front view: the shoulder, a ribbed drum out of the torso's flank to the arm's bearing and a faceted cap
    over it: the arms sit close to the torso, under the wing bearings (design prompt)."""
    b = M.Build(f"Shoulder{'L' if side < 0 else 'R'}", None, frame)
    x, y, z = at
    g = b[CORE]
    g.lathe(F((side * 0.8, y, z), (side, 0, 0)), [(0, 0), (0.4, 0), (0.4, 0.16), (0.32, 0.18), (0.32, abs(x) - 0.96), (0.38, abs(x) - 0.94), (0.38, abs(x) - 0.8), (0, abs(x) - 0.8)], 32)
    k = b["khaki:cap"]
    pts = [(0.92, -0.42, 0.3), (0.92, 0.46, 0.3), (0.96, -0.38, 0.6), (0.96, 0.4, 0.6), (abs(x) + 0.36, -0.36, 0.5), (abs(x) + 0.36, 0.38, 0.5), (abs(x) + 0.56, -0.3, 0.08), (abs(x) + 0.56, 0.34, 0.08),
           (abs(x) + 0.52, -0.26, -0.4), (abs(x) + 0.52, 0.28, -0.4), (1.2, -0.42, 0.24), (1.2, 0.46, 0.24)]
    k.hull([(side * px, y + py, z + pz) for px, py, pz in pts])
    return b.done()


# --- limbs ----------------------------------------------------------------------------------------------------------------
def disc(g, frame, r, t):
    g.lathe(frame, [(0, 0), (r, 0), (r, 0.6 * t), (0.86 * r, t), (0.6 * r, t), (0.6 * r, 0.7 * t), (0.3 * r, 0.7 * t), (0.3 * r, 1.2 * t), (0, 1.2 * t)], 32)


def slab(g, pts, mirror=True):
    """A convex chunk from points (x, y, z), mirrored about x where asked."""
    g.hull(list(pts) + ([(-x, y, z) for x, y, z in pts] if mirror else []))


def thigh(b, L=2.5):
    """Hero view, both legs: the thigh as slabs, not a sleeve. A long cuisse down the front with a ridge, a raised
    panel on its upper half with a dark window let in (the hero's pale panel), an outboard side plate with a
    step, a knee cop standing forward over the knee, a dark hamstring block behind with two actuator rods, the
    hip's and the knee's ringed discs. Origin at mid-thigh, the hip at +L/2, x outboard."""
    h = 0.5 * L
    slab(b["khaki:cuisse"], [(0.44, 0.36, h - 0.3), (0.2, 0.56, h - 0.3), (0.5, 0.4, 0.2), (0.24, 0.7, 0.2), (0.42, 0.36, -h + 0.5), (0.2, 0.6, -h + 0.5), (0.5, 0.1, h - 0.3), (0.5, 0.1, -h + 0.5)])
    slab(b[PALE + ":panel"], [(0.25, 0.62, h - 0.45), (0.3, 0.76, 0.3), (0.25, 0.56, h - 0.45), (0.3, 0.66, 0.3), (0.0, 0.7, h - 0.45), (0.0, 0.84, 0.3)])
    b["glass:window"].box(F((0, 0.74, 0.5 * (h - 0.45) + 0.2), (0, 1, 0.12), (0, 0, 1)), (0.28, 0.5, 0.04))
    b["khaki:side"].hull([(0.5, -0.4, h - 0.5), (0.5, 0.3, h - 0.4), (0.64, -0.34, h - 0.6), (0.64, 0.24, h - 0.5), (0.5, -0.36, -h + 0.6), (0.5, 0.3, -h + 0.5), (0.62, -0.3, -h + 0.7), (0.62, 0.24, -h + 0.6)])
    b[DARK + ":side_step"].hull([(0.62, -0.2, 0.5), (0.62, 0.18, 0.56), (0.72, -0.16, 0.44), (0.72, 0.14, 0.5), (0.62, -0.22, -0.5), (0.62, 0.18, -0.56), (0.7, -0.18, -0.44), (0.7, 0.14, -0.5)])
    slab(b["khaki:cop"], [(0.38, 0.46, -h + 0.55), (0.26, 0.84, -h + 0.2), (0.34, 0.5, -h - 0.28), (0.2, 0.8, -h - 0.16), (0.4, 0.2, -h + 0.5), (0.36, 0.24, -h - 0.25)])
    slab(b[CORE + ":ham"], [(0.34, -0.36, h - 0.4), (0.38, -0.62, 0.3), (0.3, -0.52, -h + 0.6), (0.34, -0.3, -h + 0.6), (0.34, -0.3, h - 0.4)])
    for s in (-1, 1):
        b["steel:rod"].rod((s * 0.16, -0.68, 0.5), (s * 0.16, -0.5, -h + 0.25), 0.045, 12)
        b[CORE].rod((s * 0.16, -0.68, 0.5), (s * 0.16, -0.6, -0.2), 0.08, 14)
    disc(b[CORE], F((0.5, 0, h), (1, 0, 0)), 0.56, 0.22)
    disc(b[CORE], F((0.42, 0, -h), (1, 0, 0)), 0.46, 0.24)
    disc(b[CORE], F((-0.42, 0, -h), (-1, 0, 0)), 0.42, 0.18)


def shin(b, L=2.4):
    """Hero view and LEG PROPULSION UNIT inset; design prompt: 'jump propulsion units built into the calves'. A slim
    greave of two slabs over the front, a side plate; behind it the calf's jump unit: an angular cowl, an intake
    grille, the banded nozzle firing down the leg. Origin at mid-shin."""
    h = 0.5 * L
    slab(b["khaki:greave"], [(0.3, 0.26, h - 0.25), (0.14, 0.46, h - 0.25), (0.36, 0.3, 0.1), (0.16, 0.56, 0.1), (0.28, 0.24, -h + 0.3), (0.12, 0.42, -h + 0.3), (0.36, 0.0, h - 0.25), (0.34, 0.0, -h + 0.3)])
    slab(b[PALE + ":greave_step"], [(0.17, 0.5, h - 0.5), (0.19, 0.6, 0.2), (0.0, 0.56, h - 0.5), (0.0, 0.66, 0.2), (0.17, 0.44, h - 0.5), (0.19, 0.5, 0.2)])
    k = b["khaki:cowl"]
    slab(k, [(0.34, -0.2, h - 0.3), (0.26, -0.6, h - 0.5), (0.42, -0.9, 0.3), (0.4, -0.2, -0.2), (0.38, -0.84, -0.12)])
    slab(b[DARK + ":cowl_step"], [(0.43, -0.3, h - 0.62), (0.47, -0.76, 0.34), (0.45, -0.3, 0.0), (0.45, -0.7, 0.02), (0.3, -0.3, 0.0)])
    H.louvres(b[CORE + ":grille"], F((0, -0.8, 0.56), (0, -1, 0.5), (0, 0, 1)), 0.5, 0.42, 5, depth=0.05, frame=0.04)
    W.nozzle(b, F((0, -0.56, -0.04), (0, -0.1, -1), (0, 1, 0)), r=0.31, length=1.0, mat=CORE + ":nozzle")
    disc(b[CORE], F((0.4, 0, -h), (1, 0, 0)), 0.38, 0.2)
    disc(b[CORE], F((-0.4, 0, -h), (-1, 0, 0)), 0.36, 0.14)


def cannon_bone(b, L=1.55):
    """Hero view, below the calf (the digitigrade leg's third link): a narrow plated bone, a guard down its front
    in two steps, twin exposed actuator rods behind. Origin at its middle."""
    h = 0.5 * L
    slab(b["khaki"], [(0.22, 0.2, h - 0.2), (0.1, 0.38, 0.0), (0.2, 0.22, -h + 0.25), (0.3, 0.0, h - 0.2), (0.3, 0.0, -h + 0.25), (0.24, 0.3, 0.0)])
    slab(b[PALE + ":step"], [(0.11, 0.34, h - 0.4), (0.12, 0.44, 0.0), (0.0, 0.38, h - 0.4), (0.0, 0.48, 0.0), (0.11, 0.3, 0.0), (0.11, 0.28, h - 0.4)])
    for s in (-1, 1):
        b["steel:rod"].rod((s * 0.2, -0.3, h - 0.25), (s * 0.2, -0.3, -h + 0.5), 0.04, 12)
        b[CORE].rod((s * 0.2, -0.3, h - 0.25), (s * 0.2, -0.3, 0.1), 0.075, 14)


def pelvis(b):
    """Front, rear and hero views: a narrow pelvis; in front the long tasset the hero draws hanging between the
    thighs to 4.0 m, a pale cap at its head and a lamp at its tip; a tail plate behind."""
    k = b["khaki"]
    slab(b[PALE + ":cap"], [(0.3, 0.52, 0.3), (0.22, 0.8, 0.1), (0.3, 0.5, -0.22), (0.2, 0.84, -0.2), (0.0, 0.88, 0.06), (0.0, 0.92, -0.2)])
    slab(b["khaki:tasset"], [(0.3, 0.5, -0.28), (0.2, 0.86, -0.3), (0.0, 0.94, -0.3), (0.2, 0.5, -1.7), (0.12, 0.74, -2.0), (0.0, 0.8, -2.1), (0.14, 0.46, -2.0)])
    b["glass:lamp"].box(T((0, 0.74, -1.84)), (0.12, 0.06, 0.16))
    slab(k, [(0.36, -0.5, 0.25), (0.3, -0.7, -0.2), (0.2, -0.56, -0.9), (0.34, -0.42, -0.8), (0.36, -0.42, 0.25)])
    for s in (-1, 1):        # a hip guard each side, over the slew ring's front
        b[DARK + ":guard"].hull([(s * 0.36, 0.5, 0.2), (s * 0.78, 0.44, 0.1), (s * 0.4, 0.6, -0.3), (s * 0.74, 0.5, -0.36), (s * 0.4, 0.4, 0.2), (s * 0.76, 0.34, -0.3), (s * 0.4, 0.42, -0.34)])
    b[CORE].box(T((0, 0, -0.5)), (0.5, 0.8, 0.9))


def upper_arm(b, L):
    """Front view: the upper arm, a faceted sleeve with a ridge down its front and a stepped pale panel on it.
    Folding-limb coordinates."""
    b["khaki"].hull([(0.2, 0.2, -0.27), (0.2, 0.2, 0.27), (0.2, -0.24, -0.25), (0.2, -0.24, 0.25), (0.5 * L, 0.33, -0.15), (0.5 * L, 0.33, 0.15), (0.5 * L, 0.2, -0.32), (0.5 * L, 0.2, 0.32),
                     (L - 0.3, 0.26, -0.24), (L - 0.3, 0.26, 0.24), (L - 0.3, -0.22, -0.22), (L - 0.3, -0.22, 0.22), (0.5 * L, -0.28, -0.28), (0.5 * L, -0.28, 0.28)])
    b[PALE + ":step"].hull([(0.4, 0.3, -0.12), (0.4, 0.3, 0.12), (0.5 * L, 0.4, -0.1), (0.5 * L, 0.4, 0.1), (L - 0.5, 0.34, -0.14), (L - 0.5, 0.34, 0.14), (0.4, 0.24, -0.12), (0.4, 0.24, 0.12), (L - 0.5, 0.26, -0.14), (L - 0.5, 0.26, 0.14)])
    for s in (-1, 1):
        disc(b[CORE], F((L, 0, s * 0.2), (0, 0, s)), 0.24, 0.1)
        disc(b[CORE], F((0, 0, s * 0.3), (0, 0, s)), 0.3, 0.1)
