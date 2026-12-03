"""PALADIN's parts (concept sheet images/27.webp), over massing.py, mechlib.Build and the joints and weapons
libraries. Runs inside Blender. Every armoured part is a faceted solid first (mass(): a convex hull of the form's
points) and plates after (armour(): massing.plate per plate, each frozen by brokkr_kitbash.freeze once its cuts are
in, the solid drawn back under them as the dark core).

Tools here, each used by more than one part:
  mass(name, points, frame)        a faceted closed solid: the convex hull of points, coplanar triangles merged
  armour(prefix, solid, specs)     plates off a solid [(name, keep, proud, wall, bevel)], frozen; the solid becomes the core
  limb(a, b)                       a frame at a, z up the link from b to a, y forward, x to the mech's right
  sided(points, sx)                points written with x outboard, for a side
  mark(...) / triangle(...)        a stencil seated on whatever a ray hits

Parts kept from the first pass, where the character line landed: torso_mass, turret_mass, torso_plates,
turret_plates, visor, hatch, mast, shoulder, exchangers, abdomen, pelvis, hip. The skeleton, the pauldrons and the
limbs' armour are the second pass's: paladin_limbs.py.
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

import mechlib as M
import massing as MS
import paladin_form as PF

F, T = M.frame_at, Matrix.Translation
CORE = "gunmetal"
P = "khaki"
UP, FRONT = (0, 0, 1), (0, 1, 0)
FROZEN = []


def band(axis, lo=None, hi=None):
    """Half-spaces keeping lo <= axis <= hi (either may be None)."""
    out = []
    if hi is not None:
        out.append(MS.half(axis, 1, hi))
    if lo is not None:
        out.append(MS.half(axis, -1, lo))
    return out


def out(sx, lo=None, hi=None):
    """Half-spaces on the outboard coordinate u = sx * x."""
    keep = []
    if hi is not None:
        keep.append(((sx, 0.0, 0.0), hi))
    if lo is not None:
        keep.append(((-sx, 0.0, 0.0), -lo))
    return keep


def sided(points, sx):
    return [(sx * u, y, z) for u, y, z in points]


def both(points):
    seen, res = set(), []
    for x, y, z in points:
        for q in ((x, y, z), (-x, y, z)):
            key = tuple(round(c, 5) for c in q)
            if key not in seen:
                seen.add(key)
                res.append(q)
    return res


def mass(name, points, frame, mat=P):
    bm = bmesh.new()
    verts = [bm.verts.new(p) for p in points]
    got = bmesh.ops.convex_hull(bm, input=verts)
    junk = list({v for v in got["geom_interior"] + got["geom_unused"] if isinstance(v, bmesh.types.BMVert)})
    if junk:
        bmesh.ops.delete(bm, geom=junk, context="VERTS")
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(1.0), verts=bm.verts[:], edges=bm.edges[:])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    obj = MS._object(name, bm, mat, frame)
    for p in obj.data.polygons:
        p.use_smooth = False
    return obj


def freeze(obj):
    """brokkr_kitbash.freeze: the plate's evaluated mesh becomes its mesh, so the assembly stops re-evaluating it."""
    if not obj.modifiers:
        return
    try:
        if "FINISHED" in bpy.ops.brokkr_kitbash.freeze(object_name=obj.name):
            FROZEN.append(obj.name)
    except RuntimeError as e:
        print(f"FREEZE {obj.name} refused: {str(e).strip()[:160]}", flush=True)


def facets(solid, pick):
    """The solid's faces whose normal pick() takes, as a surface of its own: a plate cut from it ends on the solid's
    own creases, so a character line that is a crease of the mass is a plate's edge, whatever its slope."""
    bm = bmesh.new()
    bm.from_mesh(solid.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not pick(f.normal)], context="FACES")
    obj = MS._object(solid.name + ".facets", bm, P, solid.matrix_world)
    return obj


def armour(prefix, solid, specs, cutters=(), inset=0.05, plates=True):
    """Plates off a solid, then the solid drawn in as the core. Without `plates` the solid stays as it is: the
    volume stage."""
    made = []
    if not plates:
        return made
    for name, keep, proud, wall, bevel, *pick in specs:
        src = facets(solid, pick[0]) if pick else solid
        obj = MS.plate(f"{prefix}.{name}", src, keep, proud=proud, wall=wall, cutters=cutters, bevel=bevel)
        if pick:
            bpy.data.objects.remove(src, do_unlink=True)
        if obj is not None:
            freeze(obj)
            made.append(obj)
    for v in solid.data.vertices:
        v.co -= v.normal * inset
    M.assign(solid, CORE)
    solid.name = f"{prefix}.core"
    return made


def limb(a, b):
    a, b = Vector(a), Vector(b)
    z = (a - b).normalized()
    x = (Vector((1, 0, 0)) - z * z.x).normalized()
    y = z.cross(x)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = a
    return m


def put(name, to, fn=None, **kw):
    """A Build at a frame in the world; fn(build, **kw) draws into it, or the caller does and calls done()."""
    b = M.Build(name, None, to)
    if fn is None:
        return b
    fn(b, **kw)
    return b.done()


def mark(name, text, origin, direction, height, up=UP):
    """A stencil on whatever the ray from origin along direction hits first (the world)."""
    M.update()
    dg = bpy.context.evaluated_depsgraph_get()
    d = Vector(direction).normalized()
    hit, at, normal, _, obj, _ = bpy.context.scene.ray_cast(dg, Vector(origin), d)
    if not hit:
        print(f"MARK {name}: the ray hits nothing", flush=True)
        return None
    inv = obj.matrix_world.inverted()
    frame = inv @ F(at + normal * 0.004, normal, up)
    return M.stencil_text(name, obj, frame, text, height)


def triangle(name, origin, direction, size, up=UP):
    """The sheet's hollow triangle mark, point down, seated like mark()."""
    M.update()
    dg = bpy.context.evaluated_depsgraph_get()
    hit, at, normal, _, obj, _ = bpy.context.scene.ray_cast(dg, Vector(origin), Vector(direction).normalized())
    if not hit:
        return None
    g = M.Geo()
    frame = F(at + normal * 0.004, normal, up)
    yv = (frame.to_3x3() @ Vector((0, 1, 0)))
    flip = -1.0 if yv.z > 0 else 1.0                     # point down
    pts = [(-0.5 * size, -0.45 * size * flip), (0.5 * size, -0.45 * size * flip), (0.0, 0.5 * size * flip)]
    t = 0.09 * size
    for i in range(3):
        a, b = Vector(pts[i]), Vector(pts[(i + 1) % 3])
        g.box(frame @ T(((a.x + b.x) / 2, (a.y + b.y) / 2, 0.0)) @ Matrix.Rotation(math.atan2(b.y - a.y, b.x - a.x), 4, "Z"), ((b - a).length + t, t, 0.004))
    return g.to_object(name, "stencil")


# --- the character line: torso, turret, pauldrons as solids ----------------------------------------------------------

def _ring(points, z):
    return [(x, y, z) for x, y in points]


def _inset(points, by):
    res = []
    for x, y in points:
        r = math.hypot(x, y)
        k = max(0.0, 1.0 - by / r) if r > 1e-6 else 1.0
        res.append((x * k, y * k))
    return res


def torso_mass(frame, mat=P):
    """The hull above the waist: the belt (the knuckle), the band under it leaning in to its foot, the glacis over
    it rising to the turret's deck, the keel under the band."""
    pts = list(PF.BELT) + list(PF.FOOT_RING) + _ring(PF.DECK, PF.DECK_Z)
    for z, ring in PF.KEEL:
        pts += _ring(ring, z)
    return mass("Torso.mass", both(pts), frame, mat)


GLACIS = lambda n: 0.25 < n.z <= 0.98          # noqa: E731  the hull's facets by where they face
DECK = lambda n: n.z > 0.98                    # noqa: E731
BANDF = lambda n: -0.35 <= n.z <= 0.25         # noqa: E731
KEELF = lambda n: n.z < -0.35                  # noqa: E731


def turret_mass(frame, mat=P):
    t = PF.TURRET
    h, f, r, c, H = t["half"], t["front"], t["rear"], t["clip"], t["height"]
    plan = [(0.0, f), (h - c, f), (h, f - c), (h, -r + c), (h - c, -r), (0.0, -r)]
    k = t["crown"]
    pts = _ring(_inset(plan, 0.1), 0.0) + _ring(plan, 0.2 * H) + _ring(plan, 0.62 * H) + _ring([(x * k, y * k - 0.1) for x, y in plan], H)
    return mass("Turret.mass", both(pts), frame @ T(t["at"]), mat)


def torso_plates(solid, cutters=(), plates=True):
    """The hull's plates, cut along the hull's own creases (facets): the glacis plates stand furthest proud and end
    on the belt, the band's plates stand under it, so the knuckle is a step; the stem between the band's halves
    carries the lamp."""
    cx, cy = PF.BELT[2][0], PF.BELT[2][1]
    specs = [("Stem", band("x", -0.43, 0.43) + band("y", 1.2), 0.14, 0.16, 0.04, BANDF),
             ("GlacisC", band("x", -0.45, 0.45) + band("y", 0.4), 0.10, 0.12, 0.04, GLACIS),
             ("Deck", [], 0.04, 0.08, 0.03, DECK),
             ("GlacisBack", band("x", -1.2, 1.2) + band("y", None, -0.6), 0.10, 0.1, 0.04, GLACIS),
             ("BandBack", band("x", -1.25, 1.25) + band("y", None, -0.8), 0.05, 0.1, 0.04, BANDF)
]        # the keel takes no plate: under the band the hull is the dark core, as the hero view has it
    for sx, s in ((1, "R"), (-1, "L")):
        specs += [("Glacis" + s, out(sx, 0.49) + band("y", 0.3), 0.17, 0.14, 0.05, GLACIS),
                  ("GlacisSide" + s, out(sx, 0.49) + band("y", -0.56, 0.26), 0.13, 0.12, 0.04, GLACIS),
                  ("GlacisRear" + s, out(sx, 1.24) + band("y", None, -0.6), 0.10, 0.1, 0.04, GLACIS),
                  ("Band" + s, out(sx, 0.47) + band("y", cy + 0.02), 0.07, 0.14, 0.05, BANDF),
                  ("Cheek" + s, out(sx, 1.0) + band("y", 0.28, cy - 0.02), 0.11, 0.14, 0.05, BANDF),
                  ("Flank" + s, out(sx, 1.0) + band("y", -0.52, 0.24), 0.05, 0.12, 0.04, BANDF),
                  ("Quarter" + s, out(sx, 1.29) + band("y", None, -0.56), 0.08, 0.12, 0.04, BANDF)]
    return armour("Torso", solid, specs, cutters, plates=plates)


def visor_cut(frame):
    t = PF.TURRET
    return MS.slab("Visor.cut", (0.0, t["front"] - 0.05, 0.41 * t["height"]), (2 * t["half"] - 0.7, 0.8, 0.3 * t["height"]), frame @ T(t["at"]))


def turret_plates(solid, cutters=(), plates=True):
    H, h = PF.TURRET["height"], PF.TURRET["half"]
    specs = [("Crown", band("z", 0.6 * H), 0.10, 0.12, 0.04),
             ("Brow", band("z", 0.22 * H, 0.6 * H - 0.02) + band("y", 0.2), 0.07, 0.14, 0.04),
             ("Rear", band("z", 0.22 * H, 0.6 * H - 0.02) + band("y", None, 0.16), 0.04, 0.1, 0.03),
             ("Jaw", band("z", None, 0.22 * H - 0.02), 0.03, 0.1, 0.03)]
    return armour("Turret", solid, specs, cutters, plates=plates)


def visor(frame):
    """COCKPIT & SENSOR ARRAY inset: in the slot across the turret's brow, a dark sill, a glass strip in the
    middle, two red lenses a side, a pale lamp at each end."""
    t = PF.TURRET
    b = put("Visor", frame @ T(t["at"]))
    z, y, H = 0.41 * t["height"], t["front"] - 0.2, t["height"]
    b["gunmetal"].box(T((0, y - 0.1, z)), (2 * t["half"] - 0.6, 0.3, 0.3 * H))
    b["glass"].box(T((0, y + 0.06, z)), (0.72, 0.04, 0.2 * H))
    b["glow_blue"].box(T((0, y + 0.075, z + 0.02)), (0.3, 0.02, 0.08 * H))
    for s in (-1, 1):
        for i, x in enumerate((0.52, 0.76)):
            b["machine"].cylinder(F((s * x, y + 0.05, z), FRONT), 0.085, 0.06, 16)
            b["glow"].cylinder(F((s * x, y + 0.085, z), FRONT), 0.05, 0.02, 12)
        b["glass"].cylinder(F((s * 0.98, y + 0.03, z), FRONT), 0.07, 0.05, 12)
    return b.done()


# --- the rest of the upper body ----------------------------------------------------------------------------------------

def hatch(frame):
    """COCKPIT & SENSOR ARRAY inset: the dark block on the glacis's middle, from under the turret down to the stem,
    a grille in its nose; and the amber lamp on the stem."""
    b = put("Hatch", frame)
    (y0, z0), (y1, z1) = (PF.DECK[0][1] - 0.05, PF.DECK_Z + 0.02), (PF.BELT[0][1] - 0.45, PF.BELT[0][2] + 0.42)
    b["gunmetal"].hull([(0.36, y0, z0), (0.36, y0, z0 + 0.2), (0.4, y1, z1), (0.36, y1 - 0.1, z1 + 0.3), (0.3, y1 + 0.16, z1 - 0.06), (0.3, y1 + 0.1, z1 + 0.2)], mirror=True)
    for i in range(4):
        b["machine"].box(T((0, y1 + 0.15, z1 + 0.0 + 0.05 * i)) @ Matrix.Rotation(math.radians(-25), 4, "X"), (0.5, 0.03, 0.02))
    lamp = (0.0, PF.BELT[0][1] - 0.05, PF.BELT[0][2] - 0.2)
    b["gunmetal"].box(T(lamp), (0.4, 0.3, 0.16))
    b["lamp_amber"].box(T((lamp[0], lamp[1] + 0.155, lamp[2])), (0.3, 0.02, 0.08))
    return b.done()


def mast(frame):
    """Hero view and the EW inset's background: on the turret's roof a low sensor deck, a black radome ball to
    the mech's right, a hooded optic head to its left, whip antennas behind."""
    t = PF.TURRET
    b = put("Mast", frame @ T(t["at"]) @ T((0, -0.25, t["height"] + 0.06)))
    k, d = b["khaki"], b["gunmetal"]
    k.prism(T((0, 0, 0)), M.rect(1.5, 0.8, 0.12), 0.22, 0.04)
    d.box(T((0, 0.41, 0.11)), (1.1, 0.04, 0.1))
    d.cylinder(T((0.32, 0.0, 0.3)), 0.1, 0.2, 12)
    d.lathe(T((0.32, 0.0, 0.62)), [(0.0, -0.24)] + [(0.24 * math.cos(math.radians(a)), 0.24 * math.sin(math.radians(a))) for a in range(-80, 81, 20)] + [(0.0, 0.24)], 20)
    d.box(T((-0.42, 0.0, 0.3)), (0.16, 0.16, 0.2))
    k.prism(F((-0.42, -0.22, 0.56), FRONT), M.rect(0.44, 0.34, 0.08), 0.46, 0.03)
    b["glass"].cylinder(F((-0.42, 0.25, 0.56), FRONT), 0.11, 0.03, 16)
    for x, y, h in ((-0.68, -0.32, 0.95), (0.05, -0.34, 1.25), (0.66, -0.3, 0.8), (0.9, 0.2, 0.55)):
        d.rod((x, y, 0.2), (x, y, 0.2 + h), 0.014, 6)
        d.cylinder(T((x, y, 0.26)), 0.035, 0.12, 8)
    return b.done()


def shoulder(frame, sx):
    """Hero view: the ribbed bearing between the hull's cheek and the pauldron, on the shoulder's axis."""
    b = put(f"Shoulder{'L' if sx < 0 else 'R'}", frame)
    x0, x1, z = 1.55, abs(PF.PAULDRON_AT[0]) - 0.7, PF.JOINTS["shoulder_r"][2] - PF.WAIST[2]
    at = F((sx * x0, PF.PAULDRON_AT[1], z), (sx, 0, 0), UP)
    prof = [(0.0, 0.0), (0.66, 0.0)]
    n = 5
    for i in range(n):
        a = (x1 - x0) * i / n
        prof += [(0.66, a), (0.66, a + 0.04), (0.56, a + 0.06), (0.56, a + (x1 - x0) / n - 0.02)]
    prof += [(0.66, x1 - x0), (0.0, x1 - x0)]
    b["gunmetal"].lathe(at, prof, 32)
    return b.done()


def exchangers(frame):
    """DORSAL SPINE & HEAT EXCHANGERS inset and the rear view: two tall boxes on the back, each a heavy frame with
    rounded corners round a dark grille, a cap on top; between them the spine: a column of blocks, a plated ridge
    down its middle, a pipe a side."""
    e = PF.EXCHANGER
    z0, z1 = e["z"]
    h, w, dp = z1 - z0, e["width"], e["depth"]
    import hardpoint as H
    b = put("Exchangers", frame)
    for s in (-1, 1):
        back = F((s * e["x"], e["y"] + 0.5 * dp - dp, 0.5 * (z0 + z1)), (0, -1, 0), UP)      # on the rear face, z out of the back
        solid, cut = M.Geo(), M.Geo()
        solid.prism(back @ T((0, 0, -dp)), M.rect(w, h, 0.16), dp, 0.05)
        cut.prism(back @ T((0, 0, -0.14)), M.rect(w - 0.3, h - 0.34, 0.1), 0.3, 0.0)
        H.drilled(b["khaki"], solid, cut)
        g = b["gunmetal"]
        g.box(back @ T((0, 0, -0.16)), (w - 0.28, h - 0.32, 0.04))
        nb = 13
        for i in range(nb):
            g.box(back @ T(((i - (nb - 1) / 2) * (w - 0.36) / nb, 0, -0.1)), (0.022, h - 0.36, 0.06))
        for j in range(5):
            g.box(back @ T((0, (j - 2) * (h - 0.4) / 5, -0.075)), (w - 0.32, 0.03, 0.03))
        b["khaki"].prism(T((s * e["x"], e["y"] - 0.05, z1)), M.rect(w * 0.62, dp * 0.6, 0.06), 0.14, 0.04)
        g.box(T((s * e["x"], e["y"], z0 - 0.12)), (w * 0.7, dp * 0.7, 0.3))
    g, k = b["gunmetal"], b["khaki"]
    y = e["y"] + 0.05
    g.box(T((0, y + 0.2, 0.5 * (z0 + z1) - 0.2)), (0.85, 0.5, h - 0.5))
    for i in range(5):
        zc = z0 + 0.35 + i * (h - 0.9) / 4
        k.hull([(0.2, y - 0.12, zc - 0.24), (0.2, y - 0.12, zc + 0.24), (0.13, y - 0.3, zc - 0.17), (0.13, y - 0.3, zc + 0.2)], mirror=True)
        g.box(T((0, y - 0.02, zc + 0.29)), (0.6, 0.3, 0.06))
    for s in (-1, 1):
        g.rod((s * 0.33, y - 0.12, z0 + 0.1), (s * 0.33, y - 0.12, z1 - 0.3), 0.07, 12)
        for i in range(6):
            g.cylinder(T((s * 0.33, y - 0.12, z0 + 0.3 + i * (h - 0.8) / 5)), 0.095, 0.08, 12)
    return b.done()


def abdomen(frame):
    """Hero view, under the band: a ribbed column down to the waist ring, an armoured pod a side, a hose loop a side."""
    b = put("Abdomen", frame)
    g, k = b["gunmetal"], b["khaki"]
    foot = PF.FOOT_RING[0][2]
    for i in range(5):
        z = 0.02 + i * (foot - 0.05) / 5
        g.box(T((0, 0.25, z + 0.04)), (1.15 - 0.04 * i, 1.5, 0.07))
        g.box(T((0, 0.25, z + 0.1)), (0.95, 1.35, 0.06))
    for s in (-1, 1):
        k.hull([(s * 0.62, 1.0, 0.52), (s * 1.1, 0.85, 0.5), (s * 1.18, 0.5, 0.2), (s * 0.66, 1.08, 0.12), (s * 1.0, 0.95, 0.02), (s * 0.7, 0.6, -0.08), (s * 1.15, 0.45, -0.05), (s * 0.75, 0.55, 0.55), (s * 1.12, 0.4, 0.5)])
        path = [(s * 1.25, 0.55, foot - 0.05), (s * 1.6, 0.75, 0.2), (s * 1.45, 0.8, -0.35), (s * 0.95, 0.75, -0.5)]
        for a, c in zip(path, path[1:]):
            b["rubber"].rod(a, c, 0.06, 8)
    return b.done()


# --- the lower body ----------------------------------------------------------------------------------------------------

def pelvis():
    """PELVIS & HIP ASSEMBLY inset: the hip beam; in front a long shield (the codpiece) under a centre block, a
    hexagonal wing plate a side; a seat plate behind."""
    hz = PF.JOINTS["hip_r"][2]
    b = put("PelvisArmour", T((0, PF.JOINTS["hip_r"][1] + 0.05, hz)))
    g, k = b["gunmetal"], b["khaki"]
    g.hull([(0.95, 0.6, 0.45), (0.95, -0.6, 0.45), (0.95, 0.7, -0.35), (0.95, -0.65, -0.35), (0.6, 0.75, 0.6), (0.6, -0.7, 0.6), (0.55, 0.6, -0.75), (0.55, -0.5, -0.75)], mirror=True)
    k.hull([(0.5, 0.78, 0.25), (0.42, 0.74, -1.0), (0.28, 0.76, -1.3), (0.4, 1.05, 0.1), (0.34, 1.12, -0.85), (0.22, 1.0, -1.2), (0.3, 0.95, 0.4)], mirror=True)      # the codpiece
    k.hull([(0.42, 0.75, 0.3), (0.42, 0.75, 0.82), (0.3, 1.0, 0.36), (0.3, 0.98, 0.74), (0.2, 1.06, 0.55)], mirror=True)                                          # the centre block over it
    g.box(T((0, 1.06, -0.55)), (0.34, 0.1, 0.3))
    for s in (-1, 1):
        k.hull(sided([(0.5, 0.74, 0.2), (0.5, 0.74, 0.75), (1.0, 0.7, 0.95), (1.3, 0.62, 0.7), (1.25, 0.62, 0.3), (0.85, 0.7, 0.05),
                      (0.6, 0.9, 0.3), (0.6, 0.9, 0.7), (1.0, 0.86, 0.82), (1.18, 0.8, 0.66), (1.15, 0.8, 0.36), (0.85, 0.86, 0.18)], s))                           # the wings
    k.hull([(0.6, -0.68, 0.5), (0.5, -0.68, -0.6), (0.45, -0.95, 0.3), (0.38, -0.92, -0.45), (0.3, -0.75, -0.85)], mirror=True)                                    # the seat plate
    return b.done()


def hip(sx):
    """PELVIS & HIP ASSEMBLY inset: the black ribbed drum between the hip beam and the thigh, on the hip's axis."""
    j = PF.JOINTS["hip_r"]
    b = put(f"Hip{'L' if sx < 0 else 'R'}", F((sx * 0.9, j[1], j[2]), (sx, 0, 0), UP))
    prof, n, L = [(0.0, 0.0), (0.56, 0.0)], 5, 0.5
    for i in range(n):
        a = L * i / n
        prof += [(0.56, a + 0.02), (0.6, a + 0.05), (0.56, a + 0.08), (0.48, a + 0.1)]
    prof += [(0.5, L), (0.0, L)]
    b["rubber"].lathe(Matrix.Identity(4), prof, 32)
    b["machine"].lathe(T((0, 0, L)), [(0.0, 0.0), (0.4, 0.0), (0.4, 0.25), (0.0, 0.25)], 24)
    return b.done()


# --- the arms ------------------------------------------------------------------------------------------------------------

def aim(a, b):
    """A weapon's frame at a: its y along a to b, its z as near up as that leaves."""
    a, b = Vector(a), Vector(b)
    y = (b - a).normalized()
    x = y.cross(Vector((0, 0, 1))).normalized()
    z = x.cross(y)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = a
    return m


