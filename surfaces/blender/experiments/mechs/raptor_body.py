"""RAPTOR's parts (concept sheet images/38.webp, second hero images/43.webp), fourth pass: every plate HARD, authored
by its bounding faces (the method of nibu/fable-bastion-2's bastion_form and nibu/fable-paladin-3's paladin_hard),
with stepped, bolted detail panels and fittings on top. One function a part. Metres at the sheet's 6.8 m.

The third pass's hull was one soft cage down to the belly's trace with free-cage plates lapped on it, and it read as
a rounded pod with a deep belly. None of that is kept. The hull here is a slim wedge (raptor_form.section): a dark
hard core, hard slabs over it each on its own plane at its own lift, a framed canopy over the whole front, and an
OPEN underbody: a narrow keel with ribs, pipes, tanks and hoses, nothing plated under the lip.

Tools here, each used by more than one part:
  slab(name, frame, outline, ...)        a hard plate as a slab on a frame (z its outward normal): massing.hard on the
                                         outline's chamfered face, its rim and its back
  dress(obj, frame, ring, mat, ...)      what stands on a slab's face: massing.clad's stepped, bolted panels and the
                                         fits (bolt rows, handles, eyes, louvres, ports, numerals through
                                         surface.numeral so a mirrored plate reads left to right)
  wedge_plate(spec, side)                a raptor_form.H plate: the plane through its corners on the wedge
  limb(prefix, tag, sx, a, b, table)     a link's hard armour in the link's frame: housings by section, slabs by face
  block(name, pts, ...) / box_pts        chamfered equipment blocks with detail panels

Order of the build (RAPTOR_STAGE): volume (the wedge's core and the legs' cores), plates (the hull's plates, canopy,
beak, dorsal spine), full (underbody, skeleton as kit joints by digitigrade.py, limb armour, bearings, actuators,
feet, arms, lasers, battery, the rear equipment pack).

The hull is authored in its own coordinates (raptor_form.SHEET) and stood in the world by OFF; W(yh) is a hull
station's world y.
"""
import json
import math

import bpy
import numpy as np
from mathutils import Matrix, Vector

import digitigrade as DG
import massing as MS
import mechlib as M
import raptor_form as RF
import sidehull as SH

T = Matrix.Translation
I4 = Matrix.Identity(4)
OFF = Matrix(RF.OFF)
CORE = "gunmetal"
P, P2 = RF.P1, RF.P2
PLATES = {}          # each hull plate's outline as built, hull coordinates (yh, z): what the plate map draws
HARD = {}            # every hard solid's report: kind, corners, facets
JOINTS = {}          # the kit's joints reports, by root
COUNT = {"solids": 0, "panels": 0, "fits": 0, "marks": 0, "hoses": 0, "failed": []}
RZ = lambda d: Matrix.Rotation(math.radians(d), 4, "Z")  # noqa: E731


def W(yh):
    return yh - RF.SHIFT


def freeze(objects):
    """brokkr_kitbash.freeze on each finished object that has modifiers: its evaluated mesh becomes its mesh."""
    n = 0
    for o in objects:
        if o is not None and o.type == "MESH" and any(m.show_viewport for m in o.modifiers):
            try:
                bpy.ops.brokkr_kitbash.freeze(object_name=o.name)
                n += 1
            except RuntimeError as error:
                print(f"FREEZE {o.name}: {str(error).strip()[:160]}", flush=True)
    return n


def faceted(obj, angle=14.0):
    M.shade(obj, angle)
    return obj


# --- hard plates ---------------------------------------------------------------------------------------------------------

def _ccw(flat):
    area = 0.5 * sum(flat[i].x * flat[(i + 1) % len(flat)].y - flat[(i + 1) % len(flat)].x * flat[i].y for i in range(len(flat)))
    return flat if area > 0 else flat[::-1]


def _hard(name, pts, mat, bevel, frame=None):
    obj = MS.hard(name, pts, None, mat, bevel=bevel)
    if frame is not None:
        obj.matrix_world = Matrix(frame)
    HARD[name] = {"kind": "hard", "corners": len(obj.data.vertices), "facets": len(obj.data.polygons)}
    COUNT["solids"] += 1
    return obj


def slab(name, frame, outline, thick, mat=P, taper=0.035, back=0.94, bevel=0.012, gap=0.0, world=None):
    """A hard plate as a slab: `outline` [(x, y)] on `frame`'s xy plane is its outer face (z the outward normal),
    drawn in `gap`, the face's rim chamfered `taper`, the back face `thick` behind and scaled `back` about the
    middle. `world` stands the object. Returns (object, the face's ring as drawn)."""
    ring = _ccw([Vector(p) for p in outline])
    if gap:
        ring = M._inset(ring, gap)
    inner = M._inset(ring, taper)
    mid = sum(ring, Vector((0.0, 0.0))) / len(ring)
    pts = [frame @ Vector((p.x, p.y, 0.0)) for p in inner] + [frame @ Vector((p.x, p.y, -taper)) for p in ring]
    pts += [frame @ Vector((mid.x + (p.x - mid.x) * back, mid.y + (p.y - mid.y) * back, -thick)) for p in ring]
    return _hard(name, pts, mat, bevel, world), inner


def _geo_out(geos, obj):
    made = []
    for mat, g in geos.items():
        if len(g.bm.verts):
            o = g.to_object(f"{obj.name}.fit.{mat}", mat, obj, 1.0 if mat in (P, P2) else 30.0)
            if mat in (P, P2):
                mod = o.modifiers.new("Bevel", "BEVEL")
                mod.width, mod.segments, mod.limit_method, mod.angle_limit = 0.009, 1, "ANGLE", math.radians(20)
                for p in o.data.polygons:
                    p.use_smooth = False
            made.append(o)
    return made


def dress(obj, frame, ring, mat, clad=True, split=0.9, fit=(), seed=0, flip=1.0, lifts=(0.035, 0.06), inset=0.07):
    """What stands on a slab's outer face. `frame` is the face's frame in the object's own coordinates, `ring` its
    outline there. Panels: massing.clad on that facet (a raised, chamfered panel with a bolt in each corner, cut in
    two at uneven lifts where the facet is over `split` m2). Fits: see raptor_form.H; (u, v) from the face's middle,
    u reversed by `flip` -1 so a plate's twin on the other side carries its fits mirrored. A fit that fails is
    listed in COUNT["failed"] and left out."""
    import hardpoint as HP
    import surface as S
    n = frame.col[2].xyz.normalized()
    geos = {}
    marked = any(f[0] == "num" for f in fit)
    lift = 0.0
    clad = clad and not any(f[0] == "louvres" for f in fit)           # a louvre bank is let into the slab's own face
    if clad:
        g = geos.setdefault(P2 if mat == P else P, M.Geo())
        plain = marked or any(f[0] in ("louvres", "port") for f in fit)
        made = MS.clad(obj, g, keep=lambda fn, c: fn.dot(n) > 0.97, min_area=0.12, lifts=(lifts[0], lifts[0]) if plain else lifts, inset=inset, gap=0.04, split=99.0 if plain else split, seed=seed,
                       bolts=geos.setdefault("gunmetal", M.Geo()))
        COUNT["panels"] += made
        lift = lifts[0] if made else 0.0
    mid = sum(ring, Vector((0.0, 0.0))) / len(ring)
    at = lambda u, v, z=0.0: frame @ Vector((mid.x + flip * u, mid.y + v, lift + z))            # noqa: E731
    up = frame.col[1].xyz
    face = MS.Face(obj, "gunmetal")
    for kind, *a in fit:
        try:
            if kind == "bolts":
                rim = M._inset(ring, 0.05 if not clad else 0.028)
                frames = []
                for i in range(len(rim)):
                    p, q = rim[i], rim[(i + 1) % len(rim)]
                    count = max(1, int((q - p).length / a[0]))
                    frames += [M.frame_at(frame @ Vector((*p.lerp(q, (j + 0.5) / count), 0.0)), n, up) for j in range(count)]
                S.bolt_row(face, frames, r=0.017, mat="gunmetal")
            elif kind == "handle":
                S.grab_handle(face, M.frame_at(at(a[0], a[1]), n, up) @ RZ(90.0), length=a[2], lift=0.07, r=0.016)
            elif kind == "eye":
                S.lifting_eye(face, M.frame_at(at(a[0], a[1]), n, up), size=0.1)
            elif kind == "louvres":
                u, v, w, h, count = a[:5]
                HP.louvres(geos.setdefault(CORE, M.Geo()), M.frame_at(at(u, v, -lift), n, up) @ RZ(a[5] if len(a) > 5 else 0.0), w, h, count, depth=0.05, frame=0.05)
            elif kind == "port":
                u, v, r = a
                fr = M.frame_at(at(u, v), n, up)
                geos.setdefault("machine", M.Geo()).lathe(fr, [(0, 0), (r, 0), (r, 0.035), (0.82 * r, 0.05), (0.82 * r, 0.022), (0.34 * r, 0.022), (0.34 * r, 0.045), (0, 0.045)], 24)
                geos.setdefault("gunmetal", M.Geo()).bolts(fr @ T((0, 0, 0.035)), 0.91 * r, 8, 0.07 * r, 0.012)
            elif kind == "num":
                text, height = a[0], a[1]
                u, v = (a[2], a[3]) if len(a) > 3 else (0.0, 0.0)
                S.numeral(face, M.frame_at(at(u, v, 0.003), n, (0, 0, 1)), text, height, "marking")      # upright in the world, whatever the plate's lean
                COUNT["marks"] += 1
                continue
            else:
                raise ValueError(f"no fit named {kind}")
            COUNT["fits"] += 1
        except Exception as error:
            COUNT["failed"].append(f"{obj.name} {kind}: {type(error).__name__} {str(error)[:100]}")
    return face.done() + _geo_out(geos, obj)


def box_pts(x0, x1, y0, y1, z0, z1, c=0.0):
    """A block's corners, its four upright edges and its top's rim clipped `c`."""
    if not c:
        return [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    ring = lambda a, b, d, e, k: [(a + k, d), (b - k, d), (b, d + k), (b, e - k), (b - k, e), (a + k, e), (a, e - k), (a, d + k)]      # noqa: E731
    return [(x, y, z0) for x, y in ring(x0, x1, y0, y1, c)] + [(x, y, z1 - c) for x, y in ring(x0, x1, y0, y1, c)] + [(x, y, z1) for x, y in ring(x0 + c, x1 - c, y0 + c, y1 - c, c)]


def block(name, pts, mat=P, frame=None, bevel=0.015, clad=None, seed=0, min_area=0.14, split=0.7):
    """An equipment block: a hard solid on `pts`; `clad(normal, centre)` picks the facets that take detail panels."""
    obj = _hard(name, pts, mat, bevel, frame)
    if clad:
        g, bolts = M.Geo(), M.Geo()
        made = MS.clad(obj, g, keep=clad, min_area=min_area, seed=seed, inset=0.06, lifts=(0.03, 0.055), gap=0.035, split=split, bolts=bolts)
        COUNT["panels"] += made
        _geo_out({(P2 if mat == P else P): g, "gunmetal": bolts}, obj)
    return obj


def kin(obj):
    """An object and what was dressed onto it."""
    return [obj] + [c for c in obj.children_recursive if c.type == "MESH"]


# --- the hull ------------------------------------------------------------------------------------------------------------

def keel(yh):
    """(half-width, z) of the open keel's lower corner at station yh: the dark machinery spine under the lip."""
    s = RF.section(yh)
    return 0.45 * s[4][0], s[4][2] - 0.3 * min(1.0, max(0.12, (5.5 - yh) / 0.9))          # drawn up into the beak ahead of the lasers


def under(x, yh):
    """z of the hull's underside at (x, station yh), hull coordinates: the keel's, or the lip's outboard of it."""
    wk, zk = keel(yh)
    return zk if abs(x) <= wk else RF.section(yh)[4][2]


def over(x, yh):
    s = RF.section(yh)
    f = min(abs(x) / max(s[1][0], 1e-6), 1.0)
    return s[0][2] + f * (s[1][2] - s[0][2])


def belly(yh):
    return keel(yh)[1]


def hull_core(mat=CORE):
    """SIDE and FRONT views: the wedge itself, a closed hard solid drawn in 0.05 m under the plates' seats, with the
    keel under it: what shows dark in every seam between plates, and the hull's volume for balance.py. Sections at
    raptor_form's stations, straight between them."""
    pts, faces = [], []
    ys = [5.62] + [r[0] for r in RF.STATIONS] + [-2.42]
    for yh in ys:
        s = RF.section(yh)
        wk, zk = keel(yh)
        k = 0.55 if yh > 5.5 else 1.0
        half = [(0.0, yh, s[0][2] - 0.05), (k * (s[1][0] - 0.04), yh, s[1][2] - 0.04), (k * (s[2][0] - 0.06), yh, s[2][2]), (k * (s[3][0] - 0.06), yh, s[3][2] + 0.02), (k * (s[4][0] - 0.04), yh, s[4][2] + 0.03),
                (k * wk, yh, zk), (0.0, yh, zk - 0.04)]
        pts += half + [(-x, y, z) for x, y, z in half[-2:0:-1]]
    n = 12
    for k in range(len(ys) - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, (k + 1) * n + i, (k + 1) * n + j, k * n + j))
    faces.append(tuple(range(n)))
    faces.append(tuple((len(ys) - 1) * n + i for i in reversed(range(n))))
    obj = MS.solid("Torso.core", pts, faces, OFF, mat, levels=0, flat=True)
    HARD["Torso.core"] = {"kind": "hard", "corners": len(pts), "facets": len(faces)}
    return obj


def _fit_plane(points, inside):
    pts = np.array(points, float)
    c = pts.mean(0)
    n = np.linalg.svd(pts - c)[2][2]
    if n.dot(c - np.array(inside, float)) < 0:
        n = -n
    return Vector(c), Vector(n).normalized()


def wedge_plate(spec, side=1, seed=0):
    """One raptor_form.H plate on one side: its corners on the wedge (RF.surf), the plane through them (least
    squares; the outward side is away from the hull's axis), a slab on that plane standing `lift` off it, dressed.
    The plane is my own through the corners; the corners' stations and columns are read off the views by hand."""
    name = f"Torso.{spec['name']}{'R' if side > 0 else 'L'}"
    corners = [RF.surf(yh, t) for yh, t in spec["outline"]]
    corners = [(side * x, y, z) for x, y, z in corners]
    ym = sum(c[1] for c in corners) / len(corners)
    c, n = _fit_plane(corners, (0.0, ym, RF.chine(ym) + 0.25))
    frame = M.frame_at(c + n * spec["lift"], n, (0, 0, 1))
    inv = frame.inverted()
    obj, ring = slab(name, frame, [(inv @ Vector(p)).to_2d() for p in corners], spec["thick"], spec["mat"], gap=spec["gap"], back=spec["back"], world=OFF)
    if side > 0:
        PLATES[spec["name"]] = {"outline": [[c_[1], c_[2]] for c_ in corners], "creases": []}
    dress(obj, frame, ring, spec["mat"], spec["clad"], spec["split"], spec["fit"], seed, flip=float(side))
    return obj


def hull_plates():
    """Both hero views, the SIDE view: the wedge's armour (raptor_form.hull_plates), each plate built on both sides.
    Returns the objects (plates with their panels and fittings)."""
    out = []
    for i, spec in enumerate(RF.hull_plates()):
        for side in (1, -1):
            out += kin(wedge_plate(spec, side, seed=17 * i + (side > 0)))
    return out


def dorsal_spine():
    """Both hero views: the raised spine down the centre of the deck, in short hard lengths that step with the
    decks."""
    out = []
    for i, (y0, y1) in enumerate(((3.44, 3.08), (3.02, 2.02), (1.98, 0.46), (0.4, -0.62), (-0.68, -1.48), (-1.52, -2.3))):
        h = 0.07 + 0.03 * (i % 2)
        pts = [(0.09, y, RF.top(y) + h) for y in (y0, y1)] + [(0.17, y, RF.top(y) - 0.06) for y in (y0, y1)]
        obj = MS.hard(f"Torso.Spine{i}", pts, None, P2 if i % 2 else P, mirror=True, bevel=0.012)
        obj.matrix_world = OFF
        HARD[obj.name] = {"kind": "hard", "corners": len(obj.data.vertices), "facets": len(obj.data.polygons)}
        COUNT["solids"] += 1
        out.append(obj)
    return out


def beak():
    """Hero views (the armoured snout under the canopy's last hoop, a lamp either side of its tip): one hard solid
    from the foremost section to the nose's traced tip, with a chin under it; clad on its flanks."""
    y0 = RF.CANOPY_Y[-1] + 0.04
    s = RF.section(y0)
    ny, nz = RF.NOSE
    half = [(s[1][0] * 0.7, y0, s[1][2] + 0.03), (s[2][0] + 0.04, y0, s[2][2] + 0.03), (s[3][0] + 0.05, y0 - 0.1, s[3][2]), (s[4][0], y0 - 0.1, s[4][2] - 0.05), (0.0, y0, s[0][2] + 0.04),
            (0.1, ny + 0.02, nz + 0.07), (0.12, ny + 0.03, nz - 0.03), (0.0, ny + 0.06, nz + 0.03), (0.0, ny - 0.04, nz - 0.1), (0.1, ny - 0.3, nz - 0.12)]
    obj = block("Torso.Beak", half + [(-x, y, z) for x, y, z in half if x > 1e-6], P, OFF, bevel=0.015, clad=lambda n, c: abs(n.x) > 0.5, seed=5, min_area=0.08, split=9)
    b = M.Build("Torso.BeakLamp", None, OFF)
    for sx in (-1, 1):
        f = M.frame_at((sx * 0.2, ny - 0.16, nz - 0.1), (sx * 0.5, 1, -0.1), (0, 0, 1))
        b[CORE].lathe(f, [(0, 0), (0.075, 0), (0.075, 0.07), (0.055, 0.07), (0.055, 0.04), (0, 0.04)], 16)
        b["lamp"].lathe(f, [(0, 0.045), (0.05, 0.045), (0.0, 0.06)], 12)
    return kin(obj) + b.done(bevel=0.0)


def canopy():
    """RECESSED COCKPIT inset and both hero views: the whole front of the wedge above the jaw band is glazed. The
    glass is flat panes, two triangles a cell of the lattice (raptor_form.CANOPY_Y by CANOPY_T), lying 0.02 m off
    the core; the lattice stands over it: a hoop at each station, rails down the ridge, the deck's edge and the belt,
    a diagonal across every pane, each bar a dark box standing proud, a boss on every node. The panes are material
    `glass`: paint.apply(glass="faceted") makes them smoked and breaks each into smaller facets. A hard brow in two
    plates a side stands over the first hoop."""
    import bmesh
    ys, ts = RF.CANOPY_Y, RF.CANOPY_T
    axis = lambda y: Vector((0.0, y, RF.chine(y) + 0.1))                                    # noqa: E731

    def node(i, j, sx, lift):
        p = Vector(RF.surf(ys[i], ts[j]))
        n = (p - axis(p.y)).normalized()
        p = p + n * lift
        return Vector((sx * p.x, p.y, p.z)), Vector((sx * n.x, n.y, n.z))

    glass, bars = M.Geo(), M.Geo()
    for sx in (1, -1):
        for i in range(len(ys) - 1):
            for j in range(len(ts) - 1):
                a, b, c, d = (node(i, j, sx, 0.02)[0], node(i + 1, j, sx, 0.02)[0], node(i + 1, j + 1, sx, 0.02)[0], node(i, j + 1, sx, 0.02)[0])
                tris = ((a, b, c), (a, c, d)) if (i + j) % 2 == 0 else ((a, b, d), (b, c, d))
                for tri in tris:
                    glass.bm.faces.new([glass.bm.verts.new(p) for p in tri])
    bmesh.ops.remove_doubles(glass.bm, verts=glass.bm.verts[:], dist=1e-4)
    pane = glass.to_object("Torso.Canopy.glass", "glass", None, 1.0)
    for p in pane.data.polygons:
        p.use_smooth = False
    wall = pane.modifiers.new("Solidify", "SOLIDIFY")
    wall.thickness, wall.offset = 0.03, -1.0
    pane.matrix_world = OFF

    def bar(a, b, w=0.07, d=0.06):
        (pa, na), (pb, nb) = a, b
        along = pb - pa
        if along.length < 1e-4:
            return
        n = na + nb
        n = (n - along * (n.dot(along) / along.length_squared)).normalized()          # square to the bar: the canopy slopes, the nodes' normals do not
        bars.box(M.frame_at((pa + pb) / 2 + n * (0.5 * d - 0.02), n, along), (w, along.length + 0.04, d))

    count = 0
    for sx in (1, -1):
        N = [[node(i, j, sx, 0.02) for j in range(len(ts))] for i in range(len(ys))]
        for i in range(len(ys)):
            for j in range(len(ts) - 1):
                bar(N[i][j], N[i][j + 1], 0.09 if i == 0 else 0.07)
        for j in range(len(ts)):
            if j == 0 and sx < 0:
                continue
            for i in range(len(ys) - 1):
                bar(N[i][j], N[i + 1][j], 0.09 if j else 0.11, 0.07)
        for i in range(len(ys) - 1):
            for j in range(len(ts) - 1):
                if (i + j) % 2 == 0:
                    bar(N[i][j], N[i + 1][j + 1], 0.05, 0.05)
                else:
                    bar(N[i + 1][j], N[i][j + 1], 0.05, 0.05)
                count += 2
        for row in N:
            for p, n in row:
                bars.box(M.frame_at(p + n * 0.03, n, (0, 1, 0)), (0.13, 0.13, 0.09))
    if "lattice" not in M.MATS:          # near black and left alone by paint.apply: both concepts draw the canopy's frames darker than any plate
        M.material("lattice", (0.014, 0.015, 0.014), 0.3, 0.55)
    frame = bars.to_object("Torso.Canopy.frame", "lattice", None, 1.0)
    frame.matrix_world = OFF
    for p in frame.data.polygons:
        p.use_smooth = False
    HARD["Torso.Canopy.glass"] = {"kind": "hard", "corners": len(pane.data.vertices), "facets": len(pane.data.polygons)}
    HARD["Torso.Canopy.frame"] = {"kind": "hard", "corners": len(frame.data.vertices), "facets": len(frame.data.polygons), "panes": count}
    out = [pane, frame]
    for sx in (1, -1):
        (p0, n0), (p1, n1), (p2, n2) = (node(0, j, sx, 0.0) for j in range(3))
        for k, (a, na, b, nb) in enumerate(((p0, n0, p1, n1), (p1, n1, p2, n2))):
            n = (na + nb).normalized()
            fr = M.frame_at((a + b) / 2 + n * 0.14 + Vector((0, 0.1, 0)), n, (0, 1, 0))
            inv = fr.inverted()
            q = [(inv @ (a + Vector((0, -0.12, 0)))).to_2d(), (inv @ (b + Vector((0, -0.12, 0)))).to_2d(), (inv @ (b + Vector((0, 0.3, 0)))).to_2d(), (inv @ (a + Vector((0, 0.22, 0)))).to_2d()]
            obj, ring = slab(f"Torso.Brow{k}{'R' if sx > 0 else 'L'}", fr, q, 0.1, P, taper=0.03, world=OFF)
            out += kin(obj)
    return out


def underbody():
    """Both hero views (under the chine: dark frames, drums, pipes and hose runs between the jaw and the hips, nothing
    plated): the open underbody. Ribs across the keel every 0.45 m, hung from the lip; two pipe runs a side under
    the lip; a tank a side behind the lasers; a gearbox under the chest between the lasers; junction boxes; hoses
    from the keel out to the lip. All dark metal: it is machinery, and it stays open."""
    b = M.Build("Underbody", None, OFF)
    d, m, s = b[CORE], b["machine"], b["steel"]
    y = 4.9
    while y > -0.1:
        sec = RF.section(y)
        wk, zk = keel(y)
        d.box(T((0, y, 0.5 * (sec[4][2] + zk) - 0.02)), (2 * sec[4][0] - 0.1, 0.06, sec[4][2] - zk + 0.1))
        m.box(T((0, y, zk - 0.06)), (2 * wk + 0.16, 0.1, 0.08))
        y -= 0.45
    for sx in (-1, 1):
        for k, (fx, dz, r, mat) in enumerate(((0.92, -0.1, 0.035, m), (0.74, -0.16, 0.05, d))):
            pts = [Vector((sx * fx * RF.section(yy)[4][0], yy, RF.section(yy)[4][2] + dz)) for yy in (5.0, 4.2, 3.4, 2.6, 1.8, 1.0, 0.3)]
            for p, q in zip(pts, pts[1:]):
                mat.rod(p, q, r, 10)
            for p in pts[1:-1]:
                m.cylinder(M.frame_at(p, (0, 1, 0)), r + 0.022, 0.08, 10)
        sec = RF.section(2.1)
        f = M.frame_at((sx * 0.5, 2.55, sec[4][2] - 0.28), (0, -1, 0.04), (0, 0, 1))
        d.lathe(f, [(0, 0), (0.17, 0), (0.2, 0.05), (0.2, 0.8), (0.17, 0.85), (0, 0.85)], 20)
        for z in (0.16, 0.42, 0.68):
            m.lathe(f @ T((0, 0, z)), [(0.2, 0), (0.22, 0), (0.22, 0.045), (0.2, 0.045)], 20)
        sec = RF.section(4.2)
        d.box(T((sx * 0.3, 4.2, sec[4][2] - 0.22)), (0.22, 0.5, 0.26))
        m.bolts(M.frame_at((sx * 0.3, 4.2, sec[4][2] - 0.35), (0, 0, -1), (0, 1, 0)), 0.08, 6, 0.02)
        sec = RF.section(1.0)
        d.box(T((sx * 0.38, 1.0, sec[4][2] - 0.2)), (0.3, 0.6, 0.24))
    wk, zk = keel(3.6)
    d.lathe(M.frame_at((0, 3.95, zk - 0.02), (0, -1, 0), (0, 0, 1)), [(0, 0), (0.24, 0), (0.27, 0.06), (0.27, 0.5), (0.2, 0.6), (0, 0.6)], 12)
    m.bolts(M.frame_at((0, 3.95, zk - 0.02), (0, 1, 0), (0, 0, 1)), 0.2, 8, 0.025)
    out = b.done(bevel=0.0)
    for sx in (-1, 1):
        for k, (ya, yb, r) in enumerate(((4.6, 4.0, 0.04), (3.3, 2.7, 0.05), (2.2, 1.5, 0.04), (1.2, 0.5, 0.05))):
            wa, za = keel(ya)
            sb = RF.section(yb)
            a = Vector((sx * wa, W(ya), za + 0.08))
            c = Vector((sx * (sb[4][0] - 0.1), W(yb), sb[4][2] - 0.05))
            out.append(M.hose(f"Underbody.hose{k}{'R' if sx > 0 else 'L'}", a, Vector((sx, 0, -0.6)), c, Vector((0, 0.4, 1)), r, sag=0.0, mat="rubber"))
            COUNT["hoses"] += 1
    return out


def near(cam, distance=400.0):
    """A square-on camera drawn in to `distance` and levelled about the point its axis meets the subject, its focal
    length scaled with it: the same picture to a square-on view. mechlib.built_edges casts its sight lines from the
    camera's place; the solved side camera stands 989 m off and 24 m under the ground (its 1.6 degree pitch is a
    shift of the frame), so every sight line crossed the stage's ground and every edge read as hidden."""
    R, C = np.array(cam["R"], float), np.array(cam["C"], float)
    mid = C - R[2] * cam["distance"]
    level = np.array([[R[0][0], R[0][1], 0.0], [0.0, 0.0, 1.0], [R[2][0], R[2][1], 0.0]])
    level[0] /= np.linalg.norm(level[0])
    level[2] /= np.linalg.norm(level[2])
    return dict(cam, C=[float(v) for v in mid + level[2] * distance], R=level.tolist(), f=cam["f"] * distance / cam["distance"], distance=distance)


def hull(name):
    return name.startswith(("Torso.",))


# --- limbs -----------------------------------------------------------------------------------------------------------

def link_frame(a, b):
    """A frame on a limb's link from joint a to joint b: z along it, y its front, x across (world -x)."""
    a, b = Vector(a), Vector(b)
    z = (b - a).normalized()
    x = Vector((-1.0, 0.0, 0.0))
    y = z.cross(x).normalized()
    m = Matrix((y.cross(z), y, z)).transposed().to_4x4()
    m.translation = a
    return m


def limb(prefix, tag, sx, a, b, table, seed=0):
    """A link's hard armour, authored in the link's frame (z along it from joint a, y its front) at the pose the leg
    stands in, to be carried by the link afterwards. Rows:
      ("house", name, sections, mat)                      massing.section_points: a faceted housing round the member
      ("slab", name, face, offset, outline, thick, mat, clad split, fits)
                                                          a slab on the link's `out` (outboard), `front` or `rear`
                                                          face, its outer face `offset` from the link's axis;
                                                          outline (across, along): across is the link's front on an
                                                          outboard slab, world +x on a front or rear one
    Returns the objects."""
    F = link_frame(a, b)
    out_dir = Vector((-float(sx), 0.0, 0.0))                                                   # the frame's x is world -x
    made = []
    for i, row in enumerate(table):
        name = f"{prefix}{tag}.{row[1]}"
        if row[0] == "house":
            obj = block(name, [F @ Vector(p) for p in MS.section_points(row[2])], row[3], bevel=0.02, clad=lambda n, c: True, seed=seed + i, min_area=0.1, split=0.45)
            made += kin(obj)
            continue
        _, _, face, offset, outline, thick, mat, split, fits = row
        if face == "out":
            n, across = out_dir, Vector((0, 1, 0))
        else:
            n, across = Vector((0, 1.0 if face == "front" else -1.0, 0)), Vector((-1, 0, 0))
        lz = Vector((0, 0, 1))
        x_axis = lz.cross(n)                                                                      # right-handed: x, y = along, z = n
        local = Matrix((x_axis, lz, n)).transposed().to_4x4()
        local.translation = n * offset
        k = across.dot(x_axis)                                                                    # the outline's `across` on the frame's x
        frame = F @ local
        obj, ring = slab(name, frame, [(k * u, v) for u, v in outline], thick, mat, taper=0.04, back=0.9, bevel=0.014)
        dress(obj, frame, ring, mat, True, split, fits, seed + i, flip=k)
        made += kin(obj)
    return made


def leg_armour(side, sx, hip, knee, hock, ank):
    """Both hero views and LEG DETAIL (composite armor): the legs' armour, all hard. Image 43 draws each link as a
    boxed housing with a flat shield bolted on: the thigh's hangs outboard under the hip's bearing, the shin's
    covers the calf, the cannon's runs down its front. The third pass's free-cage shells were thinner than either
    concept draws the lower leg: the shin's housing is 1.0 m across here, the cannon's 0.88."""
    Lt, Ls, Lc = ((Vector(q) - Vector(p)).length for p, q in ((hip, knee), (knee, hock), (hock, ank)))
    thigh = [("house", "house", [(0.2, 0.80, -0.26, 0.50, 0.14), (0.45 * Lt, 0.86, -0.26, 0.62, 0.16), (0.74 * Lt, 0.74, -0.22, 0.50, 0.13), (0.9 * Lt, 0.62, -0.18, 0.40, 0.1)], P),
             ("slab", "shield", "out", 0.56, [(-0.3, 0.44), (0.5, 0.32), (0.66, 0.85), (0.56, 1.5), (0.1, 1.68), (-0.3, 1.45)], 0.14, P2, 0.5, [("bolts", 0.2), ("handle", 0.1, 0.42, 0.3)]),
             ("slab", "front", "front", 0.7, [(-0.3, 0.3), (0.3, 0.3), (0.34, 0.5 * Lt), (-0.34, 0.5 * Lt)], 0.16, P, 9, [("bolts", 0.2)]),
             ("slab", "knee", "front", 0.62, [(-0.28, 0.55 * Lt), (0.28, 0.55 * Lt), (0.22, 0.93 * Lt), (-0.22, 0.93 * Lt)], 0.14, P2, 9, [("port", 0.0, 0.0, 0.07)])]
    shin = [("house", "house", [(0.3, 0.90, -0.50, 0.38, 0.14), (0.45 * Ls, 1.0, -0.66, 0.44, 0.16), (0.75 * Ls, 0.84, -0.5, 0.38, 0.13), (0.93 * Ls, 0.66, -0.34, 0.3, 0.1)], P),
            ("slab", "shield", "out", 0.6, [(-0.5, 0.42), (0.3, 0.36), (0.36, 0.75 * Ls), (0.1, 0.92 * Ls), (-0.34, 0.9 * Ls), (-0.62, 0.5 * Ls)], 0.13, P2, 0.5, [("bolts", 0.2)]),
            ("slab", "calf", "rear", 0.72, [(-0.34, 0.38), (0.34, 0.38), (0.3, 0.78 * Ls), (-0.3, 0.78 * Ls)], 0.14, P, 0.3, [("bolts", 0.22)])]
    cannon = [("house", "house", [(0.24, 0.80, -0.3, 0.44, 0.12), (0.5 * Lc, 0.88, -0.32, 0.52, 0.14), (0.86 * Lc, 0.68, -0.26, 0.38, 0.1)], P),
              ("slab", "shield", "front", 0.6, [(-0.36, 0.22), (0.36, 0.22), (0.42, 0.5 * Lc), (0.3, 0.9 * Lc), (-0.3, 0.9 * Lc), (-0.42, 0.5 * Lc)], 0.14, P2, 0.35, [("bolts", 0.2), ("handle", 0.0, -0.45, 0.26)]),
              ("slab", "side", "out", 0.5, [(-0.24, 0.32), (0.36, 0.32), (0.4, 0.8 * Lc), (-0.2, 0.8 * Lc)], 0.1, P, 9, [("louvres", 0.0, 0.0, 0.3, 0.2, 3)])]
    return {"thigh": limb("Thigh", side, sx, hip, knee, thigh, seed=101), "shin": limb("Shin", side, sx, knee, hock, shin, seed=201), "cannon": limb("Cannon", side, sx, hock, ank, cannon, seed=301)}


def pauldron(tag, side):
    """Hero view (the boxed plate over the arm that carries the second 27) and image 43 (the plate round the
    shoulder's bearing): hard. A five-sided shield outboard of the shoulder pin, a cap plate leaning in over it to
    the hull's belt, a lame under it; the shield carries the number."""
    sx, sy, sz = RF.SHOULDER
    c = Vector((side * (sx + 0.34), sy, sz + 0.16))
    n = Vector((side, 0, 0.12)).normalized()
    fr = M.frame_at(c, n, (0, 0, 1))
    k = fr.col[0].xyz.dot(Vector((0, 1, 0)))                 # the outline's fore on the frame's x
    out = []
    obj, ring = slab(f"Pauldron{tag}.shield", fr, [(k * u, v) for u, v in ((-0.5, -0.4), (0.4, -0.4), (0.62, 0.0), (0.46, 0.44), (-0.5, 0.44))], 0.2, P2, taper=0.04, back=0.9)
    dress(obj, fr, ring, P2, False, 9, [("num", "27", 0.36, -0.06, 0.0), ("bolts", 0.2)], flip=k)
    out += kin(obj)
    n2 = Vector((side * 0.55, 0, 1)).normalized()
    fr2 = M.frame_at(c + Vector((-side * 0.2, 0.0, 0.52)), n2, (0, 1, 0))
    obj, ring = slab(f"Pauldron{tag}.cap", fr2, [(-0.26, -0.52), (0.26, -0.52), (0.26, 0.44), (-0.26, 0.5)], 0.14, P, taper=0.03)
    dress(obj, fr2, ring, P, True, 9, [("eye", 0.0, 0.0)])
    out += kin(obj)
    fr3 = M.frame_at(c + Vector((-side * 0.04, -0.06, -0.56)), Vector((side, 0, -0.1)), (0, 0, 1))
    k3 = fr3.col[0].xyz.dot(Vector((0, 1, 0)))
    obj, ring = slab(f"Pauldron{tag}.lame", fr3, [(k3 * u, v) for u, v in ((-0.36, -0.1), (0.22, -0.1), (0.34, 0.2), (-0.4, 0.2))], 0.12, P, taper=0.03)
    dress(obj, fr3, ring, P, True, 9, [("bolts", 0.2)])
    out += kin(obj)
    return out


CORES = {"thigh": [(0.0, 0.30, 0.30, 0.32, 4.0), (1.0, 0.24, 0.24, 0.24, 4.0)], "shin": [(0.0, 0.25, 0.27, 0.27, 4.0), (1.0, 0.21, 0.22, 0.22, 4.0)], "cannon": [(0.0, 0.2, 0.22, 0.2, 4.0), (1.0, 0.17, 0.18, 0.17, 4.0)]}
NAMES = {"thigh": "Thigh", "shin": "Shin", "cannon": "Cannon"}


def leg_cores(mat=CORE, pose="side"):
    """The legs' structural members, one closed mass a link on the digitigrade skeleton at the SIDE pose: what the
    volume stage shows of the legs (their proportions before any armour), and the dark structure under it after."""
    out = {}
    for side, sx in (("L", -1.0), ("R", 1.0)):
        p = [np.array([sx * RF.HIP_X, y, z]) for y, z in DG.chain(RF.HIP, RF.LINKS, RF.POSES[pose][side])]
        for name, a, b in zip(("thigh", "shin", "cannon"), p, p[1:]):
            out[f"{name}{side}"] = faceted(MS.solid(f"{NAMES[name]}{side}.core", *SH.tube(np.linspace(a, b, 5), CORES[name]), I4, mat, levels=0, flat=False), 20.0)
    return out


def disc(g, at, side, r, x0, x1, segments=40):
    g.lathe(M.frame_at(Vector(at) + Vector((side * x0, 0, 0)), (side, 0, 0)), [(0, 0), (r, 0), (r, x1 - x0), (0, x1 - x0)], segments)


def bearing(name, at, side, r, half, cap=True):
    """LEG DETAIL inset (knee bearings): an exposed bearing on a joint's pin: a dark drum across the limb, on its
    outboard face a stepped steel race, a bolt circle and a khaki hub cap; a plain boss inboard."""
    b = M.Build(name, None, I4)
    d, m, k = b[CORE], b["machine"], b[P]
    at = Vector(at)
    cx = abs(at.x)
    c = (0, at.y, at.z)
    disc(d, c, side, r, cx - half, cx + half)
    disc(m, c, side, 0.86 * r, cx + half, cx + half + 0.06)
    disc(d, c, side, 0.66 * r, cx + half + 0.06, cx + half + 0.1)
    if cap:
        disc(k, c, side, 0.42 * r, cx + half + 0.1, cx + half + 0.17, segments=8)
    m.bolts(M.frame_at((side * (cx + half + 0.06), at.y, at.z), (side, 0, 0)), 0.76 * r, 12, 0.028)
    disc(m, c, side, 0.6 * r, cx - half - 0.06, cx - half)
    return b.done(bevel=0.02)


def actuators(tag, side, hip, knee):
    """The design prompt's massive upper-leg actuators (hero views: the cans behind the thigh's housing): two fat
    cylinders down the thigh's open rear, each a barrel, a gland and a bright rod to a clevis by the knee, under a
    manifold block across their heads."""
    hip, knee = Vector(hip), Vector(knee)
    z = (knee - hip).normalized()
    rear = Vector((1, 0, 0)).cross(z) * -1
    b = M.Build(f"Actuators{tag}", None, I4)
    d, m, s = b[CORE], b["machine"], b["steel"]
    L = (knee - hip).length
    for dx in (-0.25, 0.25):
        a = hip + Vector((dx, 0, 0)) + rear * 0.52 + z * 0.04
        f = M.frame_at(a, z, (1, 0, 0))
        d.lathe(f, [(0, 0), (0.23, 0), (0.23, 0.5 * L), (0.26, 0.5 * L), (0.26, 0.56 * L), (0.15, 0.58 * L), (0, 0.58 * L)], 28)
        s.lathe(f @ T((0, 0, 0.58 * L)), [(0, 0), (0.1, 0), (0.1, 0.3 * L), (0, 0.3 * L)], 20)
        m.lathe(f @ T((0, 0, 0.86 * L)), [(0, 0), (0.1, 0), (0.1, 0.1), (0, 0.1)], 16)
        m.bolts(f @ T((0, 0, 0.56 * L)), 0.14, 8, 0.02)
    d.box(M.frame_at(hip + rear * 0.52 + z * 0.02, z, (1, 0, 0)), (0.56, 1.0, 0.3))
    d.box(M.frame_at(knee + rear * 0.3 - z * 0.1, z, (1, 0, 0)), (0.32, 0.66, 0.2))
    return b.done(bevel=0.0)


def hydraulics(tag, hock, ankle, face=-1, r=0.085, off=0.3):
    """LEG DETAIL inset (hydraulics): a link's bare struts, two bright rods in dark sleeves down its rear (`face` 1:
    its front) from joint to joint."""
    hock, ankle = Vector(hock), Vector(ankle)
    z = (ankle - hock).normalized()
    rear = Vector((1, 0, 0)).cross(z) * -1
    b = M.Build(f"Hydraulics{tag}", None, I4)
    L = (ankle - hock).length
    for dx in (-0.13, 0.13):
        f = M.frame_at(hock + Vector((dx, 0, 0)) - rear * face * off + z * 0.18, z, (1, 0, 0))
        b[CORE].lathe(f, [(0, 0), (r, 0), (r, 0.42 * L), (1.2 * r, 0.42 * L), (1.2 * r, 0.47 * L), (0, 0.47 * L)], 20)
        b["steel"].lathe(f @ T((0, 0, 0.47 * L)), [(0, 0), (0.6 * r, 0), (0.6 * r, 0.34 * L), (0, 0.34 * L)], 16)
    return b.done(bevel=0.0)


def pelvis_block():
    """SIDE, FRONT and REAR views, under the hull between the legs: the dark hip block the axle runs through, hung
    from the keel, and the khaki belly pod under it (the REAR view's rounded pod between the thighs)."""
    hy, hz = RF.HIP
    b = M.Build("PelvisBlock", None, I4)
    top = belly(RF.SHIFT) + 0.3
    b[CORE].hull([(0.5, 0.75, top), (0.5, -0.7, top), (0.52, 0.6, hz - 0.5), (0.52, -0.5, hz - 0.5), (0.34, 0.4, hz - 0.95), (0.34, -0.34, hz - 0.95)], mirror=True)
    b[P].hull([(0.4, 0.82, hz + 0.1), (0.42, 0.72, hz - 0.5), (0.26, 0.5, hz - 1.0), (0.3, 0.92, hz + 0.1), (0.34, 0.8, hz - 0.5), (0.2, 0.56, hz - 1.02)], mirror=True)
    b[P].hull([(0.4, -0.76, hz + 0.1), (0.42, -0.6, hz - 0.5), (0.26, -0.42, hz - 1.0), (0.3, -0.86, hz + 0.1), (0.34, -0.68, hz - 0.5), (0.2, -0.48, hz - 1.02)], mirror=True)
    for side in (-1, 1):
        for j in range(4):
            disc(b["machine"], (0, hy, hz), side, 0.36, 0.56 + 0.08 * j, 0.6 + 0.08 * j)
    return b.done(bevel=0.025)


def arms():
    """Hero view and image 43: compact arms hanging forward under the chest, part of the silhouette, no weapons
    (43's smaller arms are the guide): a second axle through the hull at the shoulders, an upper arm and a forearm
    on kit pins (shoulder, elbow, each with its record); a hard pauldron (shield, cap, lame) over each
    shoulder, a slab of armour on each forearm, and the joints library's three-fingered gripper, half closed."""
    import hands
    import jointlib as J
    sx, sy, sz = RF.SHOULDER
    axle = M.place("axle", "Shoulders", mat=CORE, span=2 * sx, r=0.18, block=0.4, hub=0.28, pin_r=0.05)
    axle.matrix_world = T((0, sy, sz))
    M.update()
    made = [axle]
    lu, lf = RF.ARM["links"]
    for side, s in (("L", -1), ("R", 1)):
        upper = M.place("link", f"Arm{side}.Upper", mat=CORE, length=lu, width=0.28, depth=0.28, pin_r=0.05)
        M.attach(upper, "tongue", axle, "hinge_l" if s < 0 else "hinge_r", 0.0)
        DG._aim(upper, RF.ARM["angles"][0])
        fore = M.place("link", f"Arm{side}.Fore", mat=CORE, length=lf, width=0.24, depth=0.24, pin_r=0.05)
        M.attach(fore, "tongue", upper, "clevis", 0.0)
        DG._aim(fore, RF.ARM["angles"][1])
        DG._record(upper, "shoulder", (-70.0, 60.0))
        DG._record(fore, "elbow", (-60.0, 60.0))
        b = M.Build(f"Forearm{side}", fore, None)                                    # in the forearm's frame: z along it, y its front (up, as it lies)
        b[P].hull([(0.18, 0.18, 0.1), (0.18, -0.14, 0.1), (0.2, 0.22, 0.5 * lf), (0.2, -0.18, 0.5 * lf), (0.15, 0.16, 0.94 * lf), (0.15, -0.12, 0.94 * lf), (0.11, 0.25, 0.18), (0.11, 0.28, 0.5 * lf), (0.09, 0.2, 0.9 * lf)], mirror=True)
        b[CORE].box(T((0, 0, 0.5 * lf)), (0.27, 0.27, 0.9 * lf))
        bu = M.Build(f"UpperArm{side}", upper, None)
        bu[P].hull([(0.19, 0.2, 0.2), (0.19, -0.16, 0.2), (0.17, 0.18, 0.86 * lu), (0.17, -0.14, 0.86 * lu), (0.1, 0.25, 0.3), (0.1, 0.23, 0.8 * lu)], mirror=True)
        dress = bu.done(bevel=0.02)
        dress += b.done(bevel=0.02)
        p = [Vector((s * sx, y, z)) for y, z in DG.chain((sy, sz), RF.ARM["links"], RF.ARM["angles"])]
        pd = pauldron(side, s)
        cap = bearing(f"ShoulderBearing{side}", p[0], s, 0.3, 0.16, cap=False)
        elb = bearing(f"ElbowBearing{side}", p[1], s, 0.2, 0.16, cap=False)
        along = (p[2] - p[1]).normalized()
        y = Vector((-s, 0.0, 0.0))
        m = Matrix((y.cross(-along), y, -along)).transposed().to_4x4()
        m.translation = p[2] + along * 0.08
        rig = J.Rig(f"Hand{side}", m @ Matrix.Scale(0.5, 4), 0.0, 100.0)
        hands.gripper(rig, 55.0)
        hand = rig.done()
        freeze(pd + dress)
        DG.carry(cap + elb, upper)
        DG.carry(hand, fore)
        made += [upper, fore] + pd + dress + cap + elb + hand          # the pauldrons are the hull's: they stay as the arm swings
    JOINTS["arms"] = DG.report(axle)
    return made


def mounted_at(name, fn, world, mount, size, **kw):
    """A library weapon stood so that its mount frame (`mount`, in the weapon's own metres at size M) lies on `world`."""
    import hardpoint as H
    k = Matrix.Scale(H.SIZES[size]["k"], 4)
    build = M.Build(name, None, Matrix(world) @ k @ Matrix(mount).inverted() @ k.inverted())
    fn(build, size=size, **kw)
    return build.done()


def lasers():
    """DUAL LASER EMITTERS inset, where the design prompt and image 43 put them: under the chest, each hanging in
    the open from its own socket. The socket is an eight-sided armoured collar let into the belly (the core is
    carved under it); in it the kit `trunnion`, the visible circular bearing, at the belly's surface; the emitter
    hangs from the bearing by a kit pivot whose roll is its traverse (record laser_traverse, 35 degrees either
    way): two joints, so they traverse independently, and are posed toed differently to show it. The emitter is
    weapons_energy.raptor_laser_emitter, class S."""
    import weapons_energy as WE
    made = []
    yh, x = RF.LASER["yh"], RF.LASER["x"]
    y, z = W(yh), under(x, yh) - 0.04
    for (side, s), toe in zip((("R", 1), ("L", -1)), RF.LASER["toe"]):
        b = M.Build(f"Laser{side}.Socket", None, I4)
        f = M.frame_at((s * x, y, z + 0.16), (0, 0, -1), (0, 1, 0))
        b[P].lathe(f, [(0.31, 0.0), (0.41, 0.0), (0.44, 0.14), (0.38, 0.2), (0.31, 0.2)], 8)
        b["machine"].bolts(f @ T((0, 0, 0.2)), 0.345, 8, 0.022)
        made += b.done(bevel=0.02)
        ring = M.place("trunnion", f"Laser{side}.Bearing", mat="machine", r=0.28, height=0.14, pin_r=0.04)
        ring.matrix_world = T((s * x, y, z - 0.08))
        M.update()
        yoke = M.place("lug", f"Laser{side}.Yoke", mat=CORE, pin_r=0.04, height=0.14, width=0.18)
        M.attach(yoke, "pivot", ring, "pivot", 0.0)
        DG._record(yoke, "laser_traverse", (-35.0, 35.0))
        gun = mounted_at(f"Laser{side}", WE.raptor_laser_emitter, T((s * x, y, z - 0.2)) @ Matrix.Rotation(math.radians(-toe), 4, "Z"), WE.ABOVE(-0.05, 0.7), "S")
        DG.carry(gun, yoke)
        made += [ring, yoke] + gun
        JOINTS[f"laser{side}"] = DG.report(ring)
    return made


def battery():
    """DORSAL MISSILE BATTERY inset and both hero views: two low banks abreast on the deck over the hips
    (weapons_missile.raptor_missile_bank, class S: individually armoured cells), each on a dark plinth let onto the
    deck plate."""
    import weapons_missile as WM
    made = []
    for i, bank in enumerate(RF.BANKS):
        z = over(abs(bank["x"]), bank["yh"]) + 0.3
        h = bank["rows"] * 0.36
        frame = M.frame_at((bank["x"], W(bank["yh"]), z - 0.4), (0, 0, -1), (0, 1, 0))
        made += mounted_at(f"Bank{i}", WM.raptor_missile_bank, frame, WM.BELOW(-0.1, -0.5 * h - 0.4), "S", cols=bank["cols"], rows=bank["rows"], depth=1.9, elevation=7.0)
        b = M.Build(f"Bank{i}.plinth", None, I4)
        b[CORE].box(T((bank["x"] * 0.8, W(bank["yh"]) - 0.2, z - 0.32)), (0.5, 1.3, 0.5))
        made += b.done(bevel=0.02)
    return made


def legs(cores):
    """The digitigrade skeleton (digitigrade.build: axle, three links a leg, every joint a kit pivot with its
    record), dressed: each link's core, its hard armour (leg_armour), the actuators, the struts and the bare
    bearings are authored in the world at the SIDE pose and carried by their links, so they follow every pose; the
    feet are feet.raptor_claws, whose core is the ankle. The joints' limits span the poses the sheets draw, with 15
    degrees to spare. Returns (body, objects)."""
    import feet
    hy, hz = RF.HIP
    widths = [(0.5, 0.5), (0.36, 0.36), (0.3, 0.3)]
    body = DG.build({"hip": (RF.HIP_X, hy, hz), "links": [(length, w, d) for length, (w, d) in zip(RF.LINKS, widths)], "pin_r": 0.09, "axle": {"r": 0.3, "block": 0.9, "hub": 0.4},
                     "pose": RF.POSES["side"]})
    made = [body["pelvis"]]
    body["feet"] = {}
    for side in ("L", "R"):
        sx = 1 if side == "R" else -1
        links = body["legs"][side]["links"]
        hip, knee, hock, ank = (Vector((sx * RF.HIP_X, y, z)) for y, z in DG.chain(RF.HIP, RF.LINKS, RF.POSES["side"][side]))
        armour = leg_armour(side, sx, hip, knee, hock, ank)
        dressed = {"thigh": [cores[f"thigh{side}"]] + armour["thigh"] + bearing(f"HipBearing{side}", hip, sx, 0.52, 0.46) + actuators(side, sx, hip, knee) + bearing(f"KneeBearing{side}", knee, sx, 0.38, 0.45),
                   "shin": [cores[f"shin{side}"]] + armour["shin"] + hydraulics(f"Shin{side}", knee, hock, face=1, r=0.08, off=0.56) + bearing(f"HockBearing{side}", hock, sx, 0.3, 0.42, cap=False),
                   "cannon": [cores[f"cannon{side}"]] + armour["cannon"] + hydraulics(side, hock, ank, off=0.47)}
        for name, link in zip(("thigh", "shin", "cannon"), links):
            freeze(dressed[name])
            DG.carry([o for o in dressed[name] if o.parent is None], link)
            made += dressed[name] + [link]
        foot = feet.raptor_claws(f"Foot{side}", links[-1], "clevis", width=1.55, length=2.4, drop=RF.ANKLE_Z, pin_r=0.09)
        foot.level()
        foot.done()
        body["legs"][side]["foot"] = foot.core
        body["feet"][side] = foot
        made += foot.objects
    DG.limits(body, RF.POSES, "side")
    JOINTS["legs"] = DG.report(body["pelvis"])
    return body, made


# --- the rear equipment pack ----------------------------------------------------------------------------------------------

def pack():
    """REAR EQUIPMENT SPINE inset (cooling systems, jump-jets), the REAR view and image 43's rear: a dense equipment
    pack on and round the boom, every housing a hard block with stepped panels. On the boom's back two cooling
    stacks, each a dark radiator box under an armoured lid with louvres in its flanks and a fin pack behind, and two
    ribbed exhaust stacks behind them; on each flank three stepped equipment blocks of different depth (louvres,
    a fin pack), a stowage box and grab rails on their tops, a strapped canister outboard at the rear, a jump-jet
    bell under the middle block; under the boom a manifold and its pipes; feed hoses from the stacks down to the
    blocks; in the boom's tail the main jump jet, a ringed drum with its bell (image 43's rear drum); a whip aerial."""
    import hardpoint as HP
    out = []
    up = lambda n, c: n.z > 0.5                                                              # noqa: E731
    b = M.Build("Pack", None, OFF)                 # authored in the hull's coordinates
    d, m, s = b[CORE], b["machine"], b["steel"]
    for i, (y, w, ln, h) in enumerate(((-0.42, 0.66, 0.74, 0.5), (-1.28, 0.58, 0.66, 0.42))):
        z = RF.top(y) - 0.06
        out += kin(block(f"Pack.stack{i}", box_pts(-0.5 * w, 0.5 * w, y - 0.5 * ln, y + 0.5 * ln, z, z + h), CORE, OFF, bevel=0.01))
        out += kin(block(f"Pack.lid{i}", box_pts(-0.5 * w - 0.05, 0.5 * w + 0.05, y - 0.5 * ln - 0.05, y + 0.5 * ln + 0.05, z + h - 0.02, z + h + 0.12, 0.05), P if i else P2, OFF, clad=up, seed=40 + i, split=0.2))
        for side in (-1, 1):
            HP.louvres(d, M.frame_at((side * 0.5 * w, y, z + 0.5 * h - 0.04), (side, 0, 0), (0, 0, 1)), ln - 0.16, h - 0.2, 4, depth=0.05)
        HP.heat_fins(m, M.frame_at((0, y - 0.5 * ln - 0.1, z + 0.5 * h), (1, 0, 0), (0, 0, 1)), 0.16, h - 0.08, 7, 0.07)
    for side in (-1, 1):                           # exhaust stacks
        f = M.frame_at((side * 0.2, -1.95, RF.top(-1.95) - 0.1), (0, -0.12, 1), (0, 1, 0))
        prof = [(0, 0), (0.13, 0)]
        for k in range(5):
            prof += [(0.13, 0.1 * k + 0.02), (0.155, 0.1 * k + 0.04), (0.155, 0.1 * k + 0.08), (0.13, 0.1 * k + 0.1)]
        d.lathe(f, prof + [(0.13, 0.62), (0.1, 0.62), (0.1, 0.4), (0, 0.4)], 20)
    bell = [(0.0, 0.0), (0.2, 0.0), (0.2, 0.16), (0.15, 0.24), (0.25, 0.5), (0.33, 0.62), (0.29, 0.62), (0.21, 0.5), (0.1, 0.24), (0.0, 0.24)]
    zt = lambda y: RF.chine(y) + 0.12                                                        # noqa: E731
    for side in (-1, 1):
        tag = "R" if side > 0 else "L"
        X = lambda a, c: (min(side * a, side * c), max(side * a, side * c))                  # noqa: E731
        for k, (y0, y1, x1, drop, mat) in enumerate(((0.06, -0.56, 1.0, 0.62, P), (-0.6, -1.2, 1.1, 0.84, P2), (-1.24, -1.78, 0.96, 0.56, P))):
            z1 = zt(0.5 * (y0 + y1)) + 0.03 * k
            out += kin(block(f"Pack.block{k}{tag}", box_pts(*X(0.4, x1), y1, y0, z1 - drop, z1, 0.06), mat, OFF, clad=lambda n, c: True, seed=50 + 3 * k + (side > 0), split=0.3))
            ym = 0.5 * (y0 + y1)
            if k == 1:
                HP.heat_fins(m, M.frame_at((side * (x1 + 0.09), ym, z1 - 0.42), (0, 1, 0), (0, 0, 1)), 0.16, 0.5, 6, 0.08)
            else:
                HP.louvres(d, M.frame_at((side * (x1 + 0.055), ym, z1 - 0.5 * drop), (side, 0, 0), (0, 0, 1)), abs(y0 - y1) - 0.24, drop - 0.3, 4, depth=0.05)
            m.bolts(M.frame_at((side * 0.72, ym, z1 + 0.058), (0, 0, 1), (0, 1, 0)), 0.11, 6, 0.02)
        out += kin(block(f"Pack.stow{tag}", box_pts(*X(0.5, 0.92), -0.5, -0.06, zt(-0.3) + 0.04, zt(-0.3) + 0.3, 0.04), CORE, OFF, bevel=0.01))
        b["hazard"].box(T((side * 0.71, -0.28, zt(-0.3) + 0.303)), (0.34, 0.08, 0.012))
        for ya, yb in ((-0.66, -1.16), (-1.3, -1.72)):                                         # grab rails on the blocks' tops
            za = zt(0.5 * (ya + yb)) + 0.22
            s.rod((side * 0.94, ya, za), (side * 0.94, yb, za), 0.018, 8)
            for yy in (ya, yb):
                s.rod((side * 0.94, yy, za - 0.16), (side * 0.94, yy, za), 0.018, 8)
        f = M.frame_at((side * 0.66, -2.06, zt(-2.0) - 0.62), (0, 0, 1), (0, 1, 0))               # the canister
        d.lathe(f, [(0, 0), (0.17, 0), (0.2, 0.04), (0.2, 0.66), (0.16, 0.72), (0.07, 0.72), (0.07, 0.78), (0, 0.78)], 20)
        for zz in (0.14, 0.5):
            m.lathe(f @ T((0, 0, zz)), [(0.2, 0), (0.215, 0), (0.215, 0.05), (0.2, 0.05)], 20)
        b["hazard"].lathe(f @ T((0, 0, 0.3)), [(0.203, 0), (0.203, 0.1)], 20)
        d.box(T((side * 0.5, -2.02, zt(-2.0) - 0.3)), (0.3, 0.2, 0.36))
        d.box(T((side * 0.78, -0.92, zt(-0.9) - 0.94)), (0.5, 0.5, 0.24))                       # the jet's trunnion block under the middle block
        m.lathe(M.frame_at((side * 0.78, -0.98, zt(-0.9) - 1.02), (0, -0.5, -1.0), (1, 0, 0)), bell, 28)
        d.lathe(M.frame_at((side * 0.78, -0.98, zt(-0.9) - 1.0), (0, -0.5, -1.0), (1, 0, 0)), [(0.0, 0.1), (0.24, 0.1), (0.24, 0.2), (0.0, 0.2)], 28)
    d.box(T((0, -0.9, RF.chine(-0.9) - 0.34)), (1.0, 0.9, 0.3))
    # REAR view: the plated back of the hip block under the boom, a louvred centre plate between two stepped wings
    for name, x, w, lift, mat, fits in (("skirt", 0.0, 0.5, 0.0, P, [("louvres", 0.0, 0.18, 0.5, 0.24, 4), ("bolts", 0.22)]), ("skirtR", 0.66, 0.3, -0.08, P2, [("bolts", 0.2)]), ("skirtL", -0.66, 0.3, -0.08, P2, [("bolts", 0.2)])):
        fr = M.frame_at((x, 0.3 - lift, 4.62), (0.35 * (x > 0) - 0.35 * (x < 0), -1, -0.1), (0, 0, 1))
        obj, ring = slab(f"Pack.{name}", fr, [(-w, -0.62), (w, -0.62), (w - 0.06, 0.52), (-w + 0.06, 0.52)], 0.14, mat, world=OFF)
        dress(obj, fr, ring, mat, True, 0.4, fits, seed=70)
        out += kin(obj)
    for x in (-0.3, 0.0, 0.3):
        s.rod((x, -0.3, RF.chine(-0.3) - 0.4), (x, -1.9, RF.chine(-1.9) - 0.26), 0.035, 8)
    ty, tz = RF.TAIL
    f = M.frame_at((0, ty + 0.34, tz - 0.2), (0, -1, -0.1), (1, 0, 0))
    d.lathe(f, [(0.0, 0.0), (0.42, 0.0), (0.42, 0.4), (0.34, 0.47), (0.0, 0.47)], 32)
    for j in range(4):
        m.lathe(f @ T((0, 0, 0.04 + 0.095 * j)), [(0.42, 0.0), (0.455, 0.0), (0.455, 0.04), (0.42, 0.04)], 32)
    m.lathe(f @ T((0, 0, 0.43)), [(r * 1.25, z * 0.9) for r, z in bell], 32)
    s.rod((0.3, -2.2, RF.top(-2.2)), (0.32, -2.3, RF.top(-2.2) + 0.55), 0.012, 6)                # the aerial
    d.cylinder(T((0.3, -2.2, RF.top(-2.2) + 0.05)), 0.04, 0.12, 10)
    out += b.done(bevel=0.0)
    for side in (-1, 1):
        tag = "R" if side > 0 else "L"
        runs = [((side * 0.33, -0.3, RF.top(-0.42) + 0.14), (side, 0, 0.3), (side * 0.7, -0.3, zt(-0.3) + 0.0), (0, 0, 1), 0.045),
                ((side * 0.29, -1.2, RF.top(-1.3) + 0.12), (side, 0, 0.3), (side * 0.74, -0.95, zt(-0.9) + 0.03), (0, 0, 1), 0.04),
                ((side * 0.29, -1.45, RF.top(-1.3) + 0.2), (side, -0.3, 0.2), (side * 0.72, -1.5, zt(-1.5) + 0.06), (0, 0, 1), 0.035),
                ((side * 0.2, -1.95, RF.top(-1.95) + 0.05), (side, 0, -0.2), (side * 0.62, -2.06, zt(-2.0) + 0.14), (0, 0, 1), 0.03),
                ((side * 1.0, -0.3, zt(-0.3) - 0.5), (side * 0.3, 0, -1), (side * 0.9, -0.92, zt(-0.9) - 0.86), (0, 1, 0.3), 0.04)]
        for k, (a, da, c, dc, r) in enumerate(runs):
            a, c = Vector((a[0], W(a[1]), a[2])), Vector((c[0], W(c[1]), c[2]))
            out.append(M.hose(f"Pack.hose{k}{tag}", a, Vector(da), c, Vector(dc), r, sag=0.0, mat="rubber", stiffness=0.5))
            COUNT["hoses"] += 1
    return out


# What raptor.py photographs for the components sheet: {crop of concepts.json "components": (target, span, azimuth, elevation)}
COMPONENTS = {"cockpit": ((0.6, W(4.4), 5.2), 3.4, -60.0, 14.0), "lasers": ((0.0, W(3.4), 3.9), 2.6, -20.0, -12.0), "battery": ((0.0, W(1.75), 6.7), 3.6, -40.0, 12.0),
              "spine": ((0.0, W(-1.0), 5.8), 4.2, -150.0, 8.0), "leg": ((-1.5, 0.3, 3.2), 4.2, 62.0, 2.0), "foot": ((-1.4, 0.4, 0.5), 3.4, 40.0, 10.0), "arm": ((1.4, W(3.2), 4.4), 2.4, -70.0, 4.0)}


def full(cores):
    """Everything past the hull's plates. Each finished part is frozen before the next is built. Returns the legs' body."""
    def done(objects):
        freeze(objects)
        return objects
    done(underbody())
    done(pelvis_block())
    body, _ = legs(cores)
    arms()
    done(lasers())
    done(battery())
    done(pack())
    print("COUNT", json.dumps(COUNT), flush=True)
    return body
