"""Hard plates authored by their faces, with stepped, bolted detail on top: the method of nibu/fable-bastion-2
(bastion_form) as Paladin pass 3 wrote it for limbs (nibu/fable-paladin-3 c35e57e, paladin_hard.part and _fits),
made generic so any mech's tables can use it. STAG pass 4 is the first caller (stag_limbs.py). Runs inside Blender.

A plate is a table row (name, spec); a spec is one of:
  slab(at, n, outline, thick, ...)   an outline drawn on the plate's outer face (the plane through `at` facing `n`;
                                     the outline's a toward `right`, b toward `up`), a thickness, a chamfer on the
                                     face's rim; `fit` lists what stands on that face, in the face's (a, b)
  house(sections)                    a housing of chamfered sections down a limb: [(z, width, y0, y1, chamfer)]
  solid(points)                      a convex solid on given corners (faces(planes): the corners of the solid a set
                                     of faces bounds); with clad=True each of its large facets takes a raised panel
Each becomes a faceted convex solid (massing.hard): no shell, no folded face, every facet flat.

Fits on a slab's face: ("bolts", inset, spacing), ("slot", a, b, w, h), ("vents", a, b, w, h, count),
("port", a, b, r), ("handle", a, b, length), ("eye", a, b), ("step", outline, a, b, lift) a raised panel stepped
on the face, and a marking name ("mark", "mark2", "num", ...) at (a, b), whose text or emblem the caller's `marks`
gives per (prefix, side, name): ("37", height) a numeral, ("emblem:<kind>", height) a surface.emblem.

Tools here, each used by more than one part:
  part(prefix, tag, table, frame, host, sx, marks)   a table built at a world frame (x outboard on a limb, y forward,
                                       z up the limb), mirrored across x for sx -1, clad, fitted, frozen, adopted
  disc(g, at, r, w) / drum(g, at, r, length)   a bearing's stepped, bolted cover; a ribbed drum or bellows
  hose(name, host, a, da, b, db, r)    mechlib.hose between two world points, adopted to a host
  machine(name, host, build, mat)      a Geo drawn by build(g), adopted to a host
  adopt(host, objects)                 parent keeping the world transform
  link_frame(host, top=False)          a kit link's table frame in the world: origin on its upper pin, z back up the
                                       link, y forward (or, for a link that lies fore and aft, `top`: its upper side)
HARD and COUNT gather the report: each plate's kind, corners and facets; panels, fits, marks, hoses, failures.
"""
import math
import random

import bpy
from mathutils import Matrix, Vector

import massing as MS
import mechlib as M

P, P2, CORE = "khaki", "olive_light", "gunmetal"
UP, FWD, OUT = (0, 0, 1), (0, 1, 0), (1, 0, 0)
T = Matrix.Translation
HARD = {}
COUNT = {"panels": 0, "fits": 0, "marks": 0, "hoses": 0, "failed": []}
MARKING = {"mark", "mark2", "mark3", "num"}


def slab(at, n, outline, thick, up=UP, right=OUT, taper=0.04, mat=P, clad=True, fit=(), back=1.0, bevel=0.022):
    return {"kind": "slab", "at": at, "n": n, "outline": outline, "thick": thick, "up": up, "right": right, "taper": taper, "mat": mat, "clad": clad,
            "fit": list(fit), "back": back, "bevel": bevel}


def house(sections, mat=CORE, clad=False, bevel=0.02, clad_min=0.3, clad_split=0.9):
    return {"kind": "house", "sections": sections, "mat": mat, "clad": clad, "bevel": bevel, "fit": [], "clad_min": clad_min, "clad_split": clad_split}


def solid(points, mat=CORE, clad=False, bevel=0.02, mirror=False, clad_min=0.3, clad_split=0.9):
    return {"kind": "points", "points": points, "mat": mat, "clad": clad, "bevel": bevel, "fit": [], "mirror": mirror, "clad_min": clad_min, "clad_split": clad_split}


def faces(planes):
    """The corners of the convex solid bounded by `planes` [(point, outward normal)]: solid(faces([...]))."""
    return MS.corners([MS.plane(p, n) for p, n in planes])


def link_frame(host, top=False):
    """A kit link's table frame in the world: origin on the link's own origin (its upper pin), z back up the link
    (the kit's z runs down it), y the world's forward squared to z, or with `top` the world's up squared to z (a
    forearm that lies fore and aft: y is its upper side), x = y cross z (the mech's right for a hanging limb)."""
    M.update()
    R = host.matrix_world.to_3x3()
    z = -(R @ Vector((0, 0, 1))).normalized()
    ref = Vector((0, 0, 1)) if top else Vector((0, 1, 0))
    y = (ref - z * ref.dot(z)).normalized()
    x = y.cross(z)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = host.matrix_world.translation
    return m


def hexa(w, h, c):
    """A rectangle w by h with its four corners cut c: the commonest plate outline."""
    return [(-w / 2 + c, h / 2), (w / 2 - c, h / 2), (w / 2, h / 2 - c), (w / 2, -h / 2 + c), (w / 2 - c, -h / 2), (-w / 2 + c, -h / 2), (-w / 2, -h / 2 + c), (-w / 2, h / 2 - c)]


def octa(w, h, top, bottom):
    """An elongated octagon w by h, its top corners cut `top` across and its bottom corners `bottom`: a limb's shield."""
    return [(-w / 2 + top, h / 2), (w / 2 - top, h / 2), (w / 2, h / 2 - 1.6 * top), (w / 2, -h / 2 + 1.6 * bottom), (w / 2 - bottom, -h / 2),
            (-w / 2 + bottom, -h / 2), (-w / 2, -h / 2 + 1.6 * bottom), (-w / 2, h / 2 - 1.6 * top)]


def adopt(host, objects):
    """Parent `objects` (those without a parent) to `host`, keeping where they stand."""
    M.update()
    inv = host.matrix_world.inverted()
    for o in objects:
        if o.parent is None and o is not host:
            world = o.matrix_world.copy()
            o.parent = host
            o.matrix_parent_inverse = Matrix.Identity(4)
            o.matrix_basis = inv @ world
    M.update()


def freeze(obj):
    if obj.modifiers:
        try:
            bpy.ops.brokkr_kitbash.freeze(object_name=obj.name)
        except RuntimeError as error:
            print(f"FREEZE {obj.name} refused: {str(error).strip()[:160]}", flush=True)


def _mx(v, sx):
    return Vector((sx * v[0], v[1], v[2]))


def _flat(obj):
    for p in obj.data.polygons:
        p.use_smooth = False
    return obj


def _fits(spec, PMw, face, geos, key, clad, z0, marks):
    """What stands on a slab's outer face, at PMw (the face's frame in the world: x the outline's a, y its b, z out).
    Geometry goes into geos[material]; marks and handles go through surface.py on `face` (a massing.Face)."""
    import surface as S
    n, b = PMw.col[2].xyz.normalized(), PMw.col[1].xyz.normalized()
    at = lambda x, y, z=0.0: PMw @ Vector((x, y, z0 + z))                        # noqa: E731
    upright = lambda x, y, z=0.0, up=None: M.frame_at(at(x, y, z), n, up or b)   # noqa: E731  a right-handed frame on the face
    g, dark = geos.setdefault("gunmetal", M.Geo()), geos.setdefault("pit", M.Geo())
    rim = geos.setdefault(spec["mat"], M.Geo())
    for kind, *a in spec["fit"]:
        try:
            if kind == "bolts":
                inset, spacing = (0.04, a[1]) if clad else a
                flat = [Vector(p) for p in spec["outline"]]
                ring = M._inset(flat if sum(flat[i].x * flat[(i + 1) % len(flat)].y - flat[(i + 1) % len(flat)].x * flat[i].y for i in range(len(flat))) > 0 else flat[::-1], inset + spec["taper"])
                frames = []
                for i in range(len(ring)):
                    p, q = ring[i], ring[(i + 1) % len(ring)]
                    count = max(1, int((q - p).length / spacing))
                    frames += [upright(*(p.lerp(q, (j + 0.5) / count)), -z0) for j in range(count)]
                S.bolt_row(face, frames, r=0.017, mat="gunmetal")
            elif kind == "slot":
                x, y, w, h = a
                dark.box(upright(x, y, 0.006), (w, h, 0.012))
                for dx, dy, sw, sh in ((0, h / 2 + 0.016, w + 0.06, 0.032), (0, -h / 2 - 0.016, w + 0.06, 0.032), (w / 2 + 0.016, 0, 0.032, h), (-w / 2 - 0.016, 0, 0.032, h)):
                    rim.box(upright(x + dx, y + dy, 0.014), (sw, sh, 0.028))
            elif kind == "vents":
                x, y, w, h, count = a
                pitch = 2.7 * h
                for i in range(count):
                    yy = y + (i - (count - 1) / 2) * pitch
                    dark.box(upright(x, yy, 0.005), (w, h, 0.01))
                    rim.box(upright(x, yy + 0.75 * h, 0.014) @ Matrix.Rotation(math.radians(-28), 4, "X"), (w + 0.04, 0.9 * h, 0.012))
            elif kind == "port":
                x, y, r = a
                fr = upright(x, y)
                geos.setdefault("machine", M.Geo()).lathe(fr, [(0, 0), (r, 0), (r, 0.035), (0.82 * r, 0.05), (0.82 * r, 0.022), (0.34 * r, 0.022), (0.34 * r, 0.045), (0, 0.045)], 28)
                g.bolts(fr @ T((0, 0, 0.035)), 0.91 * r, 8, 0.07 * r, 0.012)
            elif kind == "handle":
                x, y, length = a
                S.grab_handle(face, upright(x, y) @ Matrix.Rotation(math.radians(90), 4, "Z"), length=length, lift=0.065, r=0.016)
            elif kind == "eye":
                S.lifting_eye(face, upright(a[0], a[1]), size=0.1)
            elif kind == "step":
                outline, x, y, lift = a
                MS.panel(geos.setdefault(P2 if spec["mat"] == P else P, M.Geo()), [at(x + px, y + py) for px, py in outline], lift=lift, inset=0.0, out=n, bolts=g)
            elif kind in MARKING:
                what = marks.get(key + (kind,))
                if what is None:
                    continue
                text, height = what
                fr = M.frame_at(at(a[0], a[1], 0.003), n, b)          # a mark stands on the face's own up
                if text.startswith("emblem:"):
                    S.emblem(face, fr, text.split(":", 1)[1], height, "marking")
                else:
                    S.numeral(face, fr, text, height, "marking")
                COUNT["marks"] += 1
                continue
            else:
                raise ValueError(f"no fit named {kind}")
            COUNT["fits"] += 1
        except Exception as error:      # a fit that fails is listed and left out, not hidden
            COUNT["failed"].append(f"{'.'.join(key[:2])} {kind}: {type(error).__name__} {str(error)[:100]}")


def part(prefix, tag, table, frame, host, sx=1, seed=0, marks=None, kinds=None):
    """A table of plates [(name, spec[, sided])] built at `frame` (a world matrix: the table's own frame, x outboard
    on a limb), mirrored across the frame's x for sx -1, each a massing.hard solid; a slab's outer face is clad (a
    raised panel, split in two at uneven lifts where it carries no mark) and takes its fits. Everything is frozen
    and adopted to `host`. A row with a third entry True is built once a side (a centre part's sided plates).
    Returns {name: object}."""
    import surface as S
    S.materials()
    marks, kinds = marks or {}, kinds or {}
    made, rnd = {}, random.Random(seed)
    for row in table:
        name, spec = row[0], row[1]
        sides = ((1, "R"), (-1, "L")) if len(row) > 2 and row[2] else ((sx, tag),)
        for s, t in sides:
            full = f"{prefix}{t}.{name}"
            if spec["kind"] == "slab":
                pts = MS.slab_points(spec["at"], spec["n"], spec["outline"], spec["thick"], spec["taper"], spec["up"], spec["right"], spec["back"])
            elif spec["kind"] == "house":
                pts = MS.section_points(spec["sections"])
            else:
                pts = list(spec["points"]) + ([(-x, y, z) for x, y, z in spec["points"] if abs(x) > 1e-6] if spec.get("mirror") else [])
            obj = MS.hard(full, [frame @ _mx(p, s) for p in pts], None, spec["mat"], bevel=spec["bevel"])
            obj["plate_kind"] = kinds.get(f"{prefix}.{name}", "hard")
            HARD[full] = {"kind": obj["plate_kind"], "corners": len(obj.data.vertices), "facets": len(obj.data.polygons), "thick": spec.get("thick")}
            made[full] = obj
            if spec["kind"] != "slab":
                if spec["clad"]:        # a faceted block: each large facet takes its own raised panel, the largest split in two
                    g, studs = M.Geo(), M.Geo()
                    COUNT["panels"] += MS.clad(obj, g, min_area=spec.get("clad_min", 0.3), lifts=(0.035, 0.06), inset=0.07, gap=0.04, split=spec.get("clad_split", 0.9),
                                               seed=rnd.randrange(1 << 20), bolts=studs)
                    for mat, geo in ((P2 if spec["mat"] == P else P, g), ("gunmetal", studs)):
                        if len(geo.bm.verts):
                            o = geo.to_object(f"{full}.fit.{mat}", mat, obj, 1.0 if mat != "gunmetal" else 30.0)
                            if mat != "gunmetal":
                                mod = o.modifiers.new("Bevel", "BEVEL")
                                mod.width, mod.segments, mod.limit_method, mod.angle_limit = 0.008, 1, "ANGLE", math.radians(20)
                                _flat(o)
                continue
            a, b, n = MS.plane_basis(spec["n"], spec["up"], spec["right"])
            PM = Matrix((_mx(a, s), _mx(b, s), _mx(n, s))).transposed().to_4x4()
            PM.translation = _mx(spec["at"], s)
            PMw = frame @ PM
            nw = PMw.col[2].xyz.normalized()
            geos, lift = {}, 0.0
            marked = any(k[0] in MARKING and marks.get((prefix, t, k[0])) for k in spec["fit"])
            if spec["clad"]:
                lift = 0.045
                g = geos.setdefault(P2 if spec["mat"] == P else P, M.Geo())
                plain = marked or any(k[0] in ("slot", "port", "vents", "handle", "eye", "step") for k in spec["fit"])
                COUNT["panels"] += MS.clad(obj, g, keep=lambda fn, c: fn.dot(nw) > 0.97, min_area=0.12, lifts=(lift, lift) if plain else (0.035, 0.06), inset=0.06, gap=0.04,
                                           split=99.0 if plain else 0.45, seed=rnd.randrange(1 << 20), bolts=geos.setdefault("gunmetal", M.Geo()))
            face = MS.Face(obj, "gunmetal")
            _fits(spec, PMw, face, geos, (prefix, t), spec["clad"], lift, marks)
            face.done()
            for mat, g in geos.items():
                if len(g.bm.verts):
                    o = g.to_object(f"{full}.fit.{mat}", mat, obj, 1.0 if mat in (P, P2) else 30.0)
                    if mat in (P, P2):
                        mod = o.modifiers.new("Bevel", "BEVEL")
                        mod.width, mod.segments, mod.limit_method, mod.angle_limit = 0.008, 1, "ANGLE", math.radians(20)
                        _flat(o)
    M.update()
    for obj in made.values():
        for o in [obj] + list(obj.children):
            if o.type == "MESH":
                freeze(o)
    adopt(host, list(made.values()))
    return made


def disc(g, at, r, w, rings=3, bolts=12):
    """A bearing's cover: a drum along at's z from 0 to w, its outer face stepped in `rings` rings to a hub, a bolt
    circle on its rim."""
    prof = [(0, 0), (r, 0), (r, 0.72 * w)]
    for k in range(rings):
        r0, r1 = r * (1 - 0.8 * k / rings), r * (1 - 0.8 * (k + 0.55) / rings)
        z = w * (0.72 + 0.28 * (k % 2))
        prof += [(r0, z), (r1, z)]
    prof += [(0.16 * r, w * 1.05), (0, w * 1.05)]
    g.lathe(at, prof, 40)
    g.bolts(at @ T((0, 0, 0.72 * w)), 0.9 * r, bolts, 0.04 * r, 0.05 * r)
    return g


def drum(g, at, r, length, ribs=5, depth=0.08):
    """A ribbed drum or bellows along at's z."""
    prof = [(0.0, 0.0), (r - depth, 0.0)]
    for i in range(ribs):
        z = length * i / ribs
        step = length / ribs
        prof += [(r - depth, z + 0.12 * step), (r, z + 0.3 * step), (r, z + 0.7 * step), (r - depth, z + 0.88 * step)]
    prof += [(r - depth, length), (0.0, length)]
    g.lathe(at, prof, 36)
    return g


def hose(name, host, a, da, b, db, r=0.05, sag=0.0, via=(), stiffness=0.45):
    """mechlib.hose between two world points, leaving along da and arriving against db, with its ferrules, adopted
    to `host` (laid as the figure stands: it does not follow a pose)."""
    M.hose(name, a, da, b, db, r, sag=sag, via=via, stiffness=stiffness)
    adopt(host, [o for o in (bpy.data.objects.get(name), bpy.data.objects.get(name + ".ferrules")) if o is not None])
    COUNT["hoses"] += 1


def machine(name, host, build, mat="machine", smooth=38.0):
    g = M.Geo()
    build(g)
    obj = g.to_object(name, mat, None, smooth)
    adopt(host, [obj])
    return obj
