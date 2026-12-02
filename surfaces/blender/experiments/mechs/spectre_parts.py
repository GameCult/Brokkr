"""Parts of SPECTRE (concept sheet 31, images/31.webp: hero view, rear view, right side view; insets COCKPIT / OPTICS,
LEFT ARM WEAPON, RIGHT SHOULDER, LEG ASSEMBLY, FOOT DETAIL). Runs inside Blender beside mechlib and massing.

The hull is built mass first (massing.py): one closed faceted arrowhead with a raised spine (hull_mass), the visor
slots cut at the foot of the spine's walls (visor), then its surface split into plates along its own creases
(hull_plates). The lower edge of the spine's wall, from the tail down the beak to its tip over the visor, is the
figure's character line (the brow); it is a crease of the cage, so the plates on both sides of it are cut on it.

Every other part is a function (b, **params) on a mechlib.Build. Hull parts are drawn in the hull's frame (the side
view's: x right, y forward, z up, metres, z from the ground; spectre.py pitches it about the waist). Limb parts are
drawn in limb(): origin at the upper joint, z down the limb, y forward of it, x the mech's LEFT; `out` is the sign
of x that is outboard.

Tools here, used by more than one part:

  limb(a, b)                    the frame of a limb from a to b
  pivot(b, at, r, w)            a lateral hinge: a dark drum, a stepped bolted cap on each end
  slab(g, quad, t, ...)         a raised armour plate over four corners, its rim chamfered (walker_parts.plate)
  cable(g, a, b, r, sag)        a hanging hose between two points
  cage(L) / creases(L)          the hull's rings and its roof crease as points

Parts: hull_mass, visor, hull_plates, tail, stack, guts, pelvis, pod, shoulder, thigh, hock_link, hock_shield,
shank, foot.
"""
import math

import bmesh
from mathutils import Matrix, Vector

import mechlib as M
import massing as MS

F, T = M.frame_at, Matrix.Translation
RZ = lambda deg: Matrix.Rotation(math.radians(deg), 4, "Z")  # noqa: E731


# --- tools ---------------------------------------------------------------------------------------------------------------

def limb(a, b):
    """The frame of a limb from a to b: origin a, z toward b, x the mech's left squared to it, y forward of it."""
    a, b = Vector(a), Vector(b)
    z = (b - a).normalized()
    x = Vector((-1, 0, 0))
    x = (x - z * x.dot(z)).normalized()
    y = z.cross(x)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = a
    return m


def pivot(b, at, r, w, bolts=8, mat="gunmetal"):
    """A hinge on the z of `at`, centred on it: a drum `w` long, and on each end a stepped cap with a bolt circle
    (the sheet's knee, hock, ankle and shoulder discs)."""
    b[mat].cylinder(at, r, w, 32)
    for s in (-1, 1):
        cap = at @ (Matrix.Identity(4) if s > 0 else Matrix.Rotation(math.pi, 4, "X")) @ T((0, 0, w / 2))
        b["machine"].lathe(cap, [(0, 0), (1.12 * r, 0), (1.12 * r, 0.22 * r), (0.8 * r, 0.22 * r), (0.8 * r, 0.36 * r), (0.45 * r, 0.36 * r), (0.45 * r, 0.5 * r), (0, 0.5 * r)], 32)
        b["steel"].bolts(cap @ T((0, 0, 0.22 * r)), 0.96 * r, bolts, 0.07 * r, 0.06 * r)
    return b


def slab(g, quad, t=0.06, inset=0.03, lift=0.0, out=None):
    """A plate over the quad's four corners (in order round it), `t` thick, standing `lift` off the face toward
    `out` (a direction; else the quad's own winding), its rim chamfered. One convex slab."""
    q = [Vector(p) for p in quad]
    n = (q[2] - q[0]).cross(q[3] - q[1]).normalized()
    if out is not None and n.dot(Vector(out)) < 0:
        n = -n
    c = sum(q, Vector()) / 4
    foot = [p + (c - p).normalized() * min(inset, 0.3 * (c - p).length) + n * lift for p in q]
    top = [p + (c - p).normalized() * min(inset + 0.6 * t, 0.4 * (c - p).length) + n * (lift + t) for p in q]
    g.hull(foot + top)
    return g


def cable(g, a, b, r=0.04, sag=0.3, n=8):
    a, b = Vector(a), Vector(b)
    pts = [a.lerp(b, i / n) + Vector((0, 0, -sag * 4 * (i / n) * (1 - i / n))) for i in range(n + 1)]
    circle = [(r * math.cos(2 * math.pi * k / 8), r * math.sin(2 * math.pi * k / 8)) for k in range(8)]
    g.sweep(pts, circle, Vector((1, 0.01, 0.02)))
    return g


# --- the hull: mass, wells, plates ---------------------------------------------------------------------------------------

def cage(L):
    """The hull's rings, tail to nose, each [belly L, chine L, base L, ridge L, ridge R, base R, chine R, belly R]
    (hull frame). Between the two ridge points is the spine's narrow top; ridge to base is the spine's wall (the
    hero's long 'roof plate': it faces up and out); base to chine is the deck, which lies nearly level out to the
    pods; chine to belly is the tuck under it. The last ring is the jaw's tip."""
    rings = [[Vector(p) for p in ((-hb, y, zb), (-hc, y, zc), (-hs, y, zs), (-hr, y, zr), (hr, y, zr), (hs, y, zs), (hc, y, zc), (hb, y, zb))] for y, zb, hb, zc, hc, zs, hs, zr, hr in L["sections"]]
    ny, nz = L["nose"]
    rings.append([Vector(p) for p in ((-0.1, ny - 0.1, nz - 0.2), (-0.16, ny, nz), (-0.03, ny - 0.22, nz + 0.3), (-0.012, ny - 0.24, nz + 0.33), (0.012, ny - 0.24, nz + 0.33), (0.03, ny - 0.22, nz + 0.3), (0.16, ny, nz), (0.1, ny - 0.1, nz - 0.2))])
    return rings


N = 8
STRIPS = ("FlankL", "DeckL", "WallL", "Ridge", "WallR", "DeckR", "FlankR")


def creases(L):
    """The hull's long creases on the mech's left (the hero's near side) as hull-frame points, tail first:
    "brow" the foot of the spine's wall (the character line: the roof plate's edge down to its tip over the visor),
    "ridge" the wall's top, "cheek" the deck's outer edge (the chine)."""
    rings = cage(L)
    return {"brow": [list(r[2]) for r in rings], "ridge": [list(r[3]) for r in rings], "cheek": [list(r[1]) for r in rings]}


def hull_mass(frame, L, mat="khaki", name="Hull.mass"):
    """Sheet 31, the hull as one closed mass: an arrowhead in plan, widest between the pods, with a narrow raised
    spine down its middle that falls forward to a point over the visor (hero, side view, rear view's spine). No
    head: the cockpit is the beak. Hull frame."""
    rings = cage(L)
    pts = [p for r in rings for p in r]
    faces = [[N * n + i, N * n + (i + 1) % N, N * (n + 1) + (i + 1) % N, N * (n + 1) + i] for n in range(len(rings) - 1) for i in range(N)]
    faces += [list(range(N)), [N * (len(rings) - 1) + i for i in range(N)]]
    obj = MS.solid(name, pts, faces, frame, mat=mat, levels=0)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.to_mesh(obj.data)
    bm.free()
    return obj


def _normal(quad, inside):
    n = (quad[2] - quad[0]).cross(quad[3] - quad[1]).normalized()
    return n if n.dot(sum(quad, Vector()) / 4 - inside) > 0 else -n


def _plane(a, b, along, keep, gap):
    """The half-space bounded by the plane through a, b and the direction `along`, on the side of `keep`, drawn
    in by gap."""
    n = (b - a).cross(along).normalized()
    if n.dot(keep - a) > 0:
        n = -n
    return (tuple(n), n.dot(a) - gap)


def strip_keep(rings, n, i, gap=0.022, over=None):
    """The half-spaces that bound strip i of bay n on the cage's surface: its two creases (each cut along the
    bisector of the faces that meet on it) and its two stations. `over` {edge: gap} sets an edge's own gap, a
    negative one an overhang; edges are "lo" (the crease at ring point i), "hi" (at i + 1), "back", "front". A
    fifth half-space keeps only what lies within 0.3 m under the strip's own face."""
    over = over or {}
    inside = sum(rings[n] + rings[n + 1], Vector()) / (2 * N)
    quad = lambda k: [rings[n][k % N], rings[n][(k + 1) % N], rings[n + 1][(k + 1) % N], rings[n + 1][k % N]]  # noqa: E731
    q = quad(i)
    c, m = sum(q, Vector()) / 4, _normal(q, inside)
    lo, hi = (_normal(quad(i - 1), inside) + m).normalized(), (_normal(quad(i + 1), inside) + m).normalized()
    return [_plane(q[0], q[3], lo, c, over.get("lo", gap / 2)), _plane(q[1], q[2], hi, c, over.get("hi", gap / 2)),
            _plane(q[0], q[1], m, c, over.get("back", gap / 2)), _plane(q[3], q[2], m, c, over.get("front", gap / 2)),
            (tuple(-m), -(m.dot(c) - 0.3))]       # and nothing far under the face: the planes above run on through the hull's other side


SLOT = 0.2      # the visor slot's height up the spine's wall


def visor(frame, L, b, depth=0.32, back=0.45):
    """Sheet 31, COCKPIT / OPTICS: 'deeply recessed cockpit with armored optical aperture'. A dark slot along the
    foot of the spine's wall on each side, under the wall plate's lower edge (the brow), from the brow's tip back
    along the beak (`back`: how far into the bay behind the beak's, 0 to 1); glass deep in it and a lamp at its
    rear end. Returns the cutters (hidden objects) that cut the mass; draws the glass and lamps on b."""
    rings, cutters = cage(L), []
    for s, (ci, ei) in (("L", (2, 3)), ("R", (5, 4))):
        runs = [(rings[-4][ci].lerp(rings[-3][ci], 1 - back), rings[-4][ei].lerp(rings[-3][ei], 1 - back)), (rings[-3][ci], rings[-3][ei]), (rings[-2][ci], rings[-2][ei])]
        for k, ((c0, e0), (c1, e1)) in enumerate(zip(runs, runs[1:])):
            pts, glass = [], []
            for c, e in ((c0, e0), (c1, e1)):
                d = (e - c).normalized()
                n = Vector((-c.x, 0, 0)) + Vector((0, 0, -0.25))
                n = (n - d * n.dot(d)).normalized()
                h = min(SLOT, 0.7 * (e - c).length)
                pts += [c - d * 0.01 - n * 0.3, c + d * h - n * 0.3, c + d * h + n * depth, c - d * 0.01 + n * depth]
                glass += [c + d * 0.02 + n * (depth - 0.12), c + d * (h - 0.02) + n * (depth - 0.12), c + d * (h - 0.02) + n * depth, c + d * 0.02 + n * depth]
            geo = M.Geo()
            geo.hull(pts)
            cutters.append(MS._cutter(f"Visor.cut.{s}{k}", geo.bm, frame))
            b["glass"].hull(glass)
        c, e = runs[0]
        b["lamp"].box(T(c + (e - c).normalized() * 0.1 + Vector((-0.04 if c.x < 0 else 0.04, -0.08, 0))), (0.09, 0.12, 0.07))
    return cutters


def hull_plates(skin, L, wall=0.09):
    """Sheet 31, the hull's armour: the mass's own surface split along its creases. The spine's walls are the top
    layer, one long seamed plate a side from the tail to the brow's tip (the hero's 'roof plate'); over the visor
    slots their lower edge stands SLOT up the wall and overhangs: the brow. The ridge strip caps them. The deck
    plates lie under them out to the chine, one a bay, alternately stepped (the hero's big cheek facets); the tuck
    plates under the chine are the deck's rim. The belly is left as the dark mass. Returns the plates' names."""
    rings, made = cage(L), []
    bays = len(rings) - 1
    for n in range(bays):
        for i, strip in enumerate(STRIPS):
            kind = strip.rstrip("LR") if strip != "Ridge" else strip
            slot = n >= bays - 3
            over = {}
            if kind == "Wall":
                foot = "lo" if strip.endswith("L") else "hi"
                over = {"front": 0.004, "back": 0.004, foot: SLOT * (1.0 if n > bays - 3 else 0.55) if slot else 0.02}
            elif kind == "Ridge":
                over = {"front": 0.004, "back": 0.004}
            proud = {"Wall": 0.09, "Ridge": 0.12, "Deck": 0.04, "Flank": 0.03}[kind] + (0.03 if (n % 2 and kind == "Deck") else 0.0)
            obj = MS.plate(f"Hull.{strip}.{n}", skin, strip_keep(rings, n, i, over=over), proud=proud, wall=wall, bevel=0.03)
            if obj:
                made.append(obj.name)
    return made


def tail(b, L):
    """Sheet 31, rear view: the hull's back. A tall spine box down the middle, from the roof to under the belly
    (panels up its rear face), a louvred block each side of it, and a low sensor box on the roof's rear edge.
    Hull frame."""
    import hardpoint as H
    y, zb, hb, zc, hc, zs, hs, zr, hr = L["sections"][0]
    d, k = b["gunmetal"], b["khaki"]
    x0, y0, y1, z0, z1 = 0.58, y - 0.42, y + 0.25, zb - 0.75, zr + 0.3
    d.box(T((0, (y0 + y1) / 2, (z0 + z1) / 2)), (2 * x0 - 0.08, y1 - y0 - 0.06, z1 - z0 - 0.06))
    for j in range(4):
        za, zc_ = z0 + j * (z1 - z0) / 4, z0 + (j + 1) * (z1 - z0) / 4
        slab(k, [(-x0, y0, za), (x0, y0, za), (x0, y0, zc_), (-x0, y0, zc_)], 0.07 + 0.04 * (j % 2), 0.03, out=(0, -1, 0))
    for s in (-1, 1):
        slab(k, [(s * x0, y0, z0 + 0.6), (s * x0, y1, z0 + 0.6), (s * x0, y1, z1), (s * x0, y0, z1)], 0.06, 0.03, out=(s, 0, 0))
        cx, cz, w, h = s * (x0 + 0.34), zc - 0.25, 0.56, 1.2
        d.box(T((cx, y - 0.1, cz)), (w, 0.5, h))
        k.prism(F((cx, y - 0.1, cz + h / 2), (0, 0, 1), (0, 1, 0)), M.rect(w + 0.06, 0.56, 0.06), 0.06, 0.02)
        H.louvres(d, F((cx, y - 0.36, cz), (0, -1, 0), (0, 0, 1)), w - 0.14, h - 0.2, 6, 0.05, 0.05)
    slab(k, [(-x0, y0, z1), (x0, y0, z1), (x0, y1, z1), (-x0, y1, z1)], 0.06, 0.03, out=(0, 0, 1))
    k.prism(T((0, y + 0.1, z1 + 0.06)), M.rect(0.5, 0.42, 0.06), 0.2, 0.04)
    d.rod(Vector((0.42, y + 0.05, z1)), Vector((0.42, y - 0.1, z1 + 0.9)), 0.014, 6)
    return b


def stack(b, L):
    """Sheet 31, side view and hero: the low equipment on the deck each side of the spine, behind the pods' line:
    a hatch box with a lid, a smaller box, a ringed port. Hull frame."""
    (y0, _a, _b, z0, *_r0), (y1, _c, _d, z1, *_r1) = L["sections"][0], L["sections"][1]
    d, k = b["gunmetal"], b["khaki"]
    z = lambda y: z0 + (z1 - z0) * (y - y0) / (y1 - y0) + 0.04  # noqa: E731   the deck beside the spine
    for s in (-1, 1):
        k.prism(T((s * 0.82, -1.25, z(-1.25))), M.rect(0.5, 0.9, 0.08), 0.2, 0.05)
        k.prism(T((s * 0.82, -1.25, z(-1.25) + 0.2)), M.rect(0.3, 0.55, 0.05), 0.05, 0.02)
        k.prism(T((s * 0.95, -0.35, z(-0.35))), M.rect(0.34, 0.5, 0.05), 0.13, 0.03)
        d.lathe(T((s * 0.7, 0.3, z(0.3))), [(0, 0), (0.13, 0), (0.13, 0.06), (0.09, 0.06), (0.09, 0.03), (0, 0.03)], 20)
    return b


def guts(b, L):
    """Sheet 31, hero view, under the beak: the dark machinery the hull hangs over. A faceted keel block, a cross
    drum with ring bands, two blocks at the chin, hoses in loops between the chin and the keel. Hull frame."""
    d, m, r = b["gunmetal"], b["machine"], b["rubber"]
    zb = L["sections"][1][1]
    d.hull([(0.62, -0.2, zb + 0.05), (0.6, 2.3, zb + 0.2), (0.4, 0.0, zb - 0.55), (0.34, 1.9, zb - 0.28), (0.3, 2.75, zb + 0.22)], mirror=True)
    ax = F((0, 1.15, zb - 0.32), (1, 0, 0), (0, 0, 1))
    d.cylinder(ax, 0.27, 1.5, 24)
    for x in (-0.62, -0.3, 0.3, 0.62):
        m.lathe(ax @ T((0, 0, x - 0.04)), [(0.27, 0), (0.32, 0), (0.32, 0.08), (0.27, 0.08)], 24)
    for s in (-1, 1):
        d.box(T((s * 0.42, 2.25, zb - 0.02)), (0.34, 0.5, 0.3))
        m.box(T((s * 0.78, 0.55, zb - 0.2)), (0.26, 0.7, 0.34))
        for j in range(3):
            x = s * (0.16 + 0.17 * j)
            cable(r, (x, 2.35, zb - 0.15), (x * 1.5, 0.35 + 0.15 * j, zb - 0.45), 0.045, 0.28 + 0.07 * j)
    return b


def pelvis(b, L):
    """Sheet 31, hero and rear views: the block between the hips, a shield plate on its front (the hero's
    pentagonal apron) and its back, and the ribbed waist column up into the hull's belly. World frame."""
    d, k, m = b["gunmetal"], b["khaki"], b["machine"]
    hz = L["hip"][2]
    d.hull([(0.5, -0.55, hz - 0.45), (0.5, 0.55, hz - 0.45), (0.56, -0.62, hz + 0.4), (0.56, 0.62, hz + 0.4), (0.3, -0.4, hz - 0.8), (0.3, 0.4, hz - 0.8)], mirror=True)
    for s in (-1, 1):
        k.hull([(0.44, s * 0.6, hz + 0.42), (0.5, s * 0.74, hz - 0.02), (0.24, s * 0.7, hz - 0.82), (0.4, s * 0.58, hz - 0.3), (0.4, s * 0.6, hz + 0.42), (0.2, s * 0.6, hz - 0.8)], mirror=True)
        slab(k, [(-0.26, s * 0.75, hz - 0.5), (0.26, s * 0.75, hz - 0.5), (0.3, s * 0.75, hz + 0.25), (-0.3, s * 0.75, hz + 0.25)], 0.06, 0.03, out=(0, s, 0))
    wz = L["waist"][2]
    d.cylinder(T((0, 0, (hz + 0.4 + wz + 0.5) / 2)), 0.4, wz + 0.5 - hz - 0.4, 32)
    for j in range(4):
        m.lathe(T((0, 0, hz + 0.45 + j * 0.2)), [(0.4, 0), (0.47, 0), (0.47, 0.09), (0.4, 0.09)], 32)
    return b


def pod(b, L=2.55, rack=False):
    """Sheet 31, hero and side views, the shoulder pods: a six-sided housing along the hull's flank, the same
    outline as the RIGHT SHOULDER inset's (weapons_missile.spectre_pod_face). Frame: origin at the middle of its
    front face, y forward, +x OUTBOARD (build the left one with a mirrored frame). `rack=True` is the pod that
    carries weapons_missile.spectre_recessed_rack: the rack's own housing is its front 1.5 m and only the rear
    is drawn here. Otherwise the whole pod: its lump, a stepped front plate, an outboard plate, a roof plate."""
    import weapons_missile
    face, _mouth, w, h = weapons_missile.spectre_pod_face(3, 4)
    d, k = b["gunmetal"], b["khaki"]
    ring = lambda y, g, dz=0.0: [Vector((x * g, y, z * g + dz)) for x, z in face]  # noqa: E731
    if rack:
        k.hull(ring(-1.5, 0.86) + ring(-L + 0.2, 0.8) + ring(-L, 0.62))
    else:
        k.hull(ring(0.0, 0.84) + ring(-0.16, 1.0) + ring(-0.9, 1.04) + ring(-L + 0.2, 0.8) + ring(-L, 0.62))
        k.hull(ring(0.0, 0.7) + ring(0.07, 0.62))                                         # the front plate, stepped
        d.box(T((0.05, 0.08, 0.1)), (0.5, 0.06, 0.16))
    xo, zt = max(x for x, _ in face), max(z for _, z in face)
    slab(k, [(xo * 0.98, -1.05, -0.5 * zt), (xo * 0.98, -L + 0.45, -0.42 * zt), (xo * 0.98, -L + 0.45, 0.5 * zt), (xo * 0.98, -1.05, 0.62 * zt)], 0.06, 0.03, 0.02, out=(1, 0, 0))
    slab(k, [(-0.45, -0.3 if not rack else -1.55, zt * 1.02), (0.5, -0.3 if not rack else -1.55, zt * 1.02), (0.42, -L + 0.5, zt * 0.84), (-0.4, -L + 0.5, zt * 0.84)], 0.06, 0.03, 0.02, out=(0, 0, 1))
    xi = min(x for x, _ in face)
    d.box(T((xi - 0.12, -L / 2, 0.0)), (0.5, 1.3, 0.9))                               # the pylon into the hull's flank
    return b


def shoulder(b, r=0.3, w=0.86, drop=0.42):
    """Sheet 31, hero and side views: the arm's one joint, a bolted disc on a lateral pin hung under the pod, the
    gun plugged straight into it. Frame: origin on the pin's middle, x lateral, z up."""
    d = b["gunmetal"]
    pivot(b, F((0, 0, 0), (1, 0, 0), (0, 0, 1)), r, w)
    for s in (-1, 1):
        d.hull([(s * (w / 2 - 0.02), dy, dz) for dy, dz in ((-0.34, drop), (0.34, drop), (-0.22, -0.1), (0.22, -0.1))] + [(s * (w / 2 - 0.14), dy, dz) for dy, dz in ((-0.34, drop), (0.34, drop), (-0.22, -0.1), (0.22, -0.1))])
    d.box(T((0, 0, drop + 0.06)), (w + 0.1, 0.8, 0.16))
    return b


# --- the legs ------------------------------------------------------------------------------------------------------------

def thigh(b, L=2.03, out=1):
    """Sheet 31, hero, side view and LEG ASSEMBLY: the thigh, a long leaf of armour over a dark beam: wide over
    the hip, its front edge straight down to the knee, where it ends in a stepped guard; a lapped plate on its
    front and on its outboard face. Frame: limb() from the hip to the knee."""
    g, k = b["gunmetal"], b["khaki"]
    g.box(T((0, 0, L / 2)), (0.46, 0.5, L - 0.1))
    g.cylinder(F((0, 0, 0), (1, 0, 0), (0, 0, 1)), 0.4, 0.62, 28)
    o = out
    k.hull([(o * 0.46, -0.34, -0.5), (o * 0.46, 0.42, -0.42), (-o * 0.08, 0.5, -0.36), (-o * 0.08, -0.2, -0.45),
            (o * 0.54, -0.46, 0.45 * L), (o * 0.54, 0.52, 0.45 * L), (-o * 0.27, 0.6, 0.45 * L), (-o * 0.27, -0.3, 0.45 * L),
            (o * 0.42, -0.16, L + 0.12), (o * 0.42, 0.44, L + 0.18), (-o * 0.2, 0.52, L + 0.18), (-o * 0.2, -0.06, L + 0.12)])
    slab(k, [(o * 0.52, -0.3, -0.2), (o * 0.52, 0.34, -0.14), (o * 0.56, 0.42, 0.42 * L), (o * 0.56, -0.38, 0.42 * L)], 0.06, 0.03, 0.01, out=(o, 0, 0))
    slab(k, [(o * 0.56, -0.38, 0.48 * L), (o * 0.56, 0.42, 0.48 * L), (o * 0.46, 0.38, L - 0.1), (o * 0.46, -0.14, L - 0.1)], 0.08, 0.03, 0.01, out=(o, 0, 0))
    slab(k, [(o * 0.36, 0.5, -0.22), (-o * 0.06, 0.54, -0.2), (-o * 0.2, 0.62, 0.42 * L), (o * 0.46, 0.57, 0.42 * L)], 0.06, 0.03, 0.01, out=(0, 1, 0))
    slab(k, [(o * 0.46, 0.57, 0.48 * L), (-o * 0.2, 0.62, 0.48 * L), (-o * 0.16, 0.55, L - 0.2), (o * 0.36, 0.5, L - 0.2)], 0.08, 0.03, 0.01, out=(0, 1, 0))
    # the knee guard: two stepped blocks under the leaf's end
    k.hull([(o * 0.46, 0.4, L - 0.25), (-o * 0.22, 0.48, L - 0.25), (o * 0.44, 0.72, L - 0.05), (-o * 0.2, 0.76, L - 0.05), (o * 0.4, 0.66, L + 0.4), (-o * 0.16, 0.7, L + 0.4), (o * 0.4, 0.4, L + 0.3), (-o * 0.16, 0.44, L + 0.3)])
    k.hull([(o * 0.34, 0.6, L + 0.36), (-o * 0.1, 0.63, L + 0.36), (o * 0.3, 0.62, L + 0.62), (-o * 0.06, 0.64, L + 0.62), (o * 0.3, 0.42, L + 0.56), (-o * 0.06, 0.44, L + 0.56)])
    return b


def hock_link(b, L=1.53, out=1):
    """Sheet 31, side view and LEG ASSEMBLY: the short link from the knee back to the hock: two dark side bars,
    a cross tube, a narrow cover plate along its upper side. Frame: limb() from the knee to the hock."""
    g, k = b["gunmetal"], b["khaki"]
    for s in (-1, 1):
        g.box(T((s * 0.24, 0, L / 2)), (0.1, 0.34, L))
    g.cylinder(F((0, 0, L / 2), (1, 0, 0), (0, 0, 1)), 0.1, 0.5, 12)
    slab(k, [(-0.26, -0.18, 0.32), (0.26, -0.18, 0.32), (0.22, -0.18, L - 0.32), (-0.22, -0.18, L - 0.32)], 0.07, 0.03, out=(0, -1, 0))
    return b


def hock_shield(b, r=0.56):
    """Sheet 31, LEG ASSEMBLY: the plate over the hock's outboard end, five-sided, a ringed disc in its middle.
    Frame: origin on the hock pin's outboard end, z outboard, y up."""
    k, m = b["khaki"], b["machine"]
    outline = [(r * 0.95 * math.cos(math.radians(a)), r * (1.25 if a == 270 else 0.95) * math.sin(math.radians(a))) for a in (270, 342, 54, 126, 198)]
    k.prism(Matrix.Identity(4), outline, 0.12, 0.04)
    m.lathe(T((0, 0, 0.12)), [(0, 0), (0.3 * r, 0), (0.3 * r, 0.03), (0.42 * r, 0.03), (0.42 * r, 0.07), (0.2 * r, 0.07), (0.2 * r, 0.04), (0, 0.04)], 24)
    return b


def shank(b, L=1.84, out=1):
    """Sheet 31, hero and side views: the shank from the hock down to the ankle: a dark beam, a long shin plate
    down its front with a lapped upper plate, a strip on its outboard side. The rams behind it are the ankle's
    (joints.heel_rams_ankle). Frame: limb() from the hock to the ankle."""
    g, k = b["gunmetal"], b["khaki"]
    g.box(T((0, 0, L / 2)), (0.34, 0.38, L - 0.2))
    k.hull([(0.3, 0.2, 0.12), (0.36, 0.44, 0.32), (0.3, 0.4, L - 0.3), (0.22, 0.2, L - 0.14), (0.36, 0.2, 0.32)], mirror=True)
    slab(k, [(-0.3, 0.44, 0.34), (0.3, 0.44, 0.34), (0.27, 0.42, 0.52 * L), (-0.27, 0.42, 0.52 * L)], 0.07, 0.03, out=(0, 1, 0))
    slab(k, [(out * 0.2, -0.16, 0.3), (out * 0.2, 0.16, 0.3), (out * 0.2, 0.14, L - 0.35), (out * 0.2, -0.14, L - 0.35)], 0.07, 0.03, out=(out, 0, 0))
    return b


def _toe(b, at, length, w, h=0.4):
    """A toe: a hinge barrel at its root, an armoured wedge falling to a blunt tip, a pad plate on its back."""
    k, g = b["khaki"], b["gunmetal"]
    g.cylinder(at @ F((0, 0.02, 0.22), (1, 0, 0), (0, 0, 1)), 0.15, w + 0.12, 16)
    g.box(at @ T((0, length * 0.5, 0.07)), (0.8 * w, length * 0.9, 0.14))
    k.hull([at @ Vector(p) for p in ((w / 2, 0.12, h), (w / 2, 0.1, 0.12), (0.42 * w, length, 0.04), (0.42 * w, length - 0.12, 0.3 * h + 0.14), (0.5 * w, 0.55 * length, 0.92 * h), (0.36 * w, length + 0.16, 0.04), (0.36 * w, length + 0.14, 0.2))], None, True)
    slab(k, [at @ Vector(p) for p in ((-0.32 * w, 0.62 * length, 0.86 * h), (0.32 * w, 0.62 * length, 0.86 * h), (0.3 * w, length - 0.16, 0.3 * h + 0.16), (-0.3 * w, length - 0.16, 0.3 * h + 0.16))], 0.06, 0.02, out=(0, 0, 1))
    return b


def foot(b, ankle_z=0.74, out=1, toes=((0, 1.45, 0.52), (40, 1.2, 0.5), (-40, 1.2, 0.5), (180, 0.95, 0.46))):
    """Sheet 31, FOOT DETAIL ('multi-surface foot, shock absorption system') and the hero's feet: a block under
    the ankle with a slatted front panel, and round it toes on hinge barrels: one ahead, one splayed to each
    side, a spur behind. `toes`: (yaw degrees, length, width) each. Frame: on the ground under the ankle, y
    forward. The ankle's drum and rams are joints.heel_rams_ankle."""
    g, k = b["gunmetal"], b["khaki"]
    g.hull([(0.32, -0.36, 0.14), (0.32, 0.42, 0.14), (0.26, -0.26, ankle_z - 0.2), (0.26, 0.3, ankle_z - 0.2)], mirror=True)
    k.hull([(0.3, 0.4, 0.3), (0.26, 0.56, 0.36), (0.24, 0.36, ankle_z + 0.02), (0.26, 0.5, ankle_z - 0.14)], mirror=True)
    for j in range(3):
        g.box(T((0, 0.555, 0.42 + 0.085 * j)), (0.36, 0.05, 0.04))
    for yaw, length, w in toes:
        _toe(b, RZ(-yaw) @ T((0, 0.2, 0)), length, w)
    return b
