"""WYVERN's hard plates built from wyvern_form's tables: each plate a faceted convex solid on the corners of its
bounding faces (massing.hard), then the detail pass on top: stepped, bolted panels on its outer face (massing.clad),
and its fittings (slots, cooling slats, ports, bolt rows through surface.py on a massing.Face). The method is
bastion_form / paladin_hard / raptor_body's; follow-up hard-plate-by-faces-promotion moves it into Brokkr. Runs inside
Blender.

Tools here, each used by more than one part:
  part(b, table, seed)        a table of plates built on a mechlib.Build's host at its to_host (the table's own frame),
                              a "both" row once a side; clad and fitted. Returns {name: object}.
  hose(b, name, a, da, c, dc, r)   mechlib.hose between two points of the Build's frame, adopted to its host
  ram(b, a, c, r)             an exposed actuator between two points: a sleeve, a bright rod, an eye at each end
  bearing(b, at, r, t)        a reinforced bearing's cover: stepped rings, a bolt circle, a hub
COUNT is the build's tally; PLATES every hard plate's record (kind, corners, facets)."""
import math
import random

import bpy
from mathutils import Matrix, Vector

import massing as MS
import mechlib as M
import wyvern_form as WF

T = Matrix.Translation
COUNT = {"plates": 0, "panels": 0, "fits": 0, "hoses": 0, "rams": 0, "failed": []}
PLATES = {}


def _points(spec):
    """(corners, face frame or None) of one plate in its table's frame. The face frame of a slab: x the outline's a,
    y its b, z out, the origin at `at`."""
    if spec["kind"] == "slab":
        pts = MS.slab_points(spec["at"], spec["n"], spec["outline"], spec["thick"], spec["taper"], spec["up"], spec["right"], spec["back"])
        a, b, n = MS.plane_basis(spec["n"], spec["up"], spec["right"])
        pm = Matrix((a, b, n)).transposed().to_4x4()
        pm.translation = Vector(spec["at"])
        return pts, pm
    if spec["kind"] == "house":
        return [Vector(p) for p in MS.section_points(spec["sections"])], None
    pts = [Vector(p) for p in spec["points"]]
    if spec.get("mirror"):
        pts += [Vector((-p.x, p.y, p.z)) for p in pts if abs(p.x) > 1e-6]
    return pts, None


def _fits(spec, pm, face, geos, lift):
    """What stands on a slab's outer face, at pm (the face's frame in the plate object's frame); `lift` is the
    detail panel's height, which the fittings stand on."""
    import surface as S
    n, b = pm.col[2].xyz.normalized(), pm.col[1].xyz.normalized()
    at = lambda x, y, z=0.0: pm @ Vector((x, y, lift + z))                       # noqa: E731
    upright = lambda x, y, z=0.0: M.frame_at(at(x, y, z), n, b)                  # noqa: E731
    g, dark, rim = geos.setdefault("gunmetal", M.Geo()), geos.setdefault("pit", M.Geo()), geos.setdefault(spec["mat"], M.Geo())
    for kind, *a in spec["fit"]:
        try:
            if kind == "bolts":
                inset, spacing = a
                flat = [Vector(p) for p in spec["outline"]]
                area = sum(flat[i].x * flat[(i + 1) % len(flat)].y - flat[(i + 1) % len(flat)].x * flat[i].y for i in range(len(flat)))
                ring = M._inset(flat if area > 0 else flat[::-1], inset + spec["taper"])
                frames = []
                for i in range(len(ring)):
                    p, q = ring[i], ring[(i + 1) % len(ring)]
                    count = max(1, int((q - p).length / spacing))
                    frames += [upright(*(p.lerp(q, (j + 0.5) / count)), -lift) for j in range(count)]
                S.bolt_row(face, frames, r=0.02, mat="gunmetal")
            elif kind == "slot":
                x, y, w, h = a
                dark.box(upright(x, y, 0.006), (w, h, 0.012))
                for dx, dy, sw, sh in ((0, h / 2 + 0.018, w + 0.07, 0.036), (0, -h / 2 - 0.018, w + 0.07, 0.036), (w / 2 + 0.018, 0, 0.036, h), (-w / 2 - 0.018, 0, 0.036, h)):
                    rim.box(upright(x + dx, y + dy, 0.016), (sw, sh, 0.032))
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
                S.grab_handle(face, upright(x, y) @ Matrix.Rotation(math.radians(90), 4, "Z"), length=length, lift=0.075, r=0.018)
            elif kind == "eye":
                S.lifting_eye(face, upright(a[0], a[1]), size=0.11)
            elif kind == "step":
                outline, x, y, up = a
                MS.panel(geos.setdefault(WF.ALT[spec["mat"]], M.Geo()), [at(x + px, y + py) for px, py in outline], lift=up, inset=0.0, out=n, bolts=g)
            else:
                raise ValueError(f"no fit named {kind}")
            COUNT["fits"] += 1
        except Exception as error:      # a fit that fails is listed and left out, not hidden
            COUNT["failed"].append(f"{face.name} {kind}: {type(error).__name__} {str(error)[:100]}")


def part(b, table, seed=0):
    """Build a table of wyvern_form plates on the Build `b`: in b.to_host's frame, children of b.host. Every plate is
    a massing.hard solid. A slab's outer face, a `face_n` plate's face and (clad=True) a housing's large facets
    take raised, bolted detail panels in the alternate paint, cut in two at uneven lifts over `split` m2; a slab
    then takes its fits. Returns {name: object}."""
    made, rnd = {}, random.Random(seed)
    to = Matrix(b.to_host) if b.to_host is not None else Matrix.Identity(4)
    for row in table:
        name, spec = row[0], row[1]
        sides = ((1, "R"), (-1, "L")) if len(row) > 2 and row[2] == "both" else ((1, ""),)
        pts, pm = _points(spec)
        for s, tag in sides:
            full = f"{b.name}.{name}{tag}"
            X = to @ Matrix.Diagonal((s, 1, 1, 1))
            obj = MS.hard(full, [X @ Vector(p) for p in pts], b.host, spec["mat"], bevel=spec["bevel"])
            obj["plate_kind"] = WF.KINDS.get(f"{b.name}.{name}", "hard")
            PLATES[full] = {"kind": obj["plate_kind"], "corners": len(obj.data.vertices), "facets": len(obj.data.polygons), "thick": spec.get("thick")}
            COUNT["plates"] += 1
            made[full] = obj
            geos, lift = {}, 0.0
            face_n = spec.get("face_n") or (spec["n"] if spec["kind"] == "slab" else None)
            if spec["clad"]:
                g, bolts = geos.setdefault(WF.ALT.get(spec["mat"], WF.P), M.Geo()), geos.setdefault("gunmetal", M.Geo())
                if face_n is not None:
                    nw = (X.to_3x3() @ Vector(face_n)).normalized()
                    plain = any(k[0] in ("slot", "port", "vents", "handle", "eye", "step") for k in spec["fit"])
                    lift = 0.05
                    COUNT["panels"] += MS.clad(obj, g, keep=lambda fn, c: fn.dot(nw) > 0.97, min_area=0.12, lifts=(lift, lift) if plain else (0.04, 0.07), inset=0.07, gap=0.045,
                                               split=99.0 if plain else spec["split"], seed=rnd.randrange(1 << 20), bolts=bolts)
                else:
                    axis = (X.to_3x3() @ Vector((0, 0, 1))).normalized()
                    COUNT["panels"] += MS.clad(obj, g, keep=lambda fn, c: abs(fn.dot(axis)) < 0.6, min_area=0.3, lifts=(0.04, 0.065), inset=0.08, gap=0.045, split=spec["split"], seed=rnd.randrange(1 << 20), bolts=bolts)
            if pm is not None and spec["fit"]:
                face = MS.Face(obj, "gunmetal")
                _fits(spec, X @ pm, face, geos, lift)
                face.done()
            for mat, g in geos.items():
                if len(g.bm.verts):
                    armour = mat in WF.ALT
                    o = g.to_object(f"{full}.fit.{mat}", mat, obj, 1.0 if armour else 30.0)
                    if armour:
                        mod = o.modifiers.new("Bevel", "BEVEL")
                        mod.width, mod.segments, mod.limit_method, mod.angle_limit = 0.01, 1, "ANGLE", math.radians(20)
                        for p in o.data.polygons:
                            p.use_smooth = False
    return made


def _world(b, p):
    M.update()
    to = Matrix(b.to_host) if b.to_host is not None else Matrix.Identity(4)
    return ((b.host.matrix_world if b.host is not None else Matrix.Identity(4)) @ to) @ Vector(p)


def _dir(b, d):
    to = Matrix(b.to_host) if b.to_host is not None else Matrix.Identity(4)
    return (((b.host.matrix_world if b.host is not None else Matrix.Identity(4)) @ to).to_3x3() @ Vector(d)).normalized()


def hose(b, name, a, da, c, dc, r=0.035, sag=0.0, mat="rubber"):
    """A hose between two points of the Build's frame (leaving along da, arriving against dc), routed in the world
    as the pose stands and adopted to the Build's host, so it follows it."""
    obj = M.hose(f"{b.name}.{name}", _world(b, a), _dir(b, da), _world(b, c), _dir(b, dc), radius=r, sag=sag, mat=mat)
    if b.host is not None:
        M.update()
        for o in (obj, bpy.data.objects.get(obj.name + ".ferrules")):
            if o is not None:
                o.parent = b.host
                o.matrix_parent_inverse = b.host.matrix_world.inverted()
    COUNT["hoses"] += 1
    return obj


def ram(b, a, c, r=0.07, body=0.55):
    """An exposed actuator from a to c in the Build's frame: a dark sleeve over `body` of its length from a, a
    bright rod on to c, a clevis eye across x at each end."""
    a, c = Vector(a), Vector(c)
    mid = a.lerp(c, body)
    b["gunmetal:rams"].rod(a, mid, r, 16)
    b["gunmetal:rams"].rod(mid - (c - a).normalized() * 0.05, mid, 1.2 * r, 16)
    b["steel:rods"].rod(mid, c, 0.55 * r, 14)
    for p in (a, c):
        b["gunmetal:rams"].rod(p - Vector((1.1 * r, 0, 0)), p + Vector((1.1 * r, 0, 0)), 1.25 * r, 14)
    COUNT["rams"] += 1


def bearing(b, at, r, t, bolts=10, mat="gunmetal:bearings"):
    """A reinforced bearing's cover (hero view: the knees and ankles are ringed discs; ANKLE MECHANISM inset): a
    thick outer race, a stepped inner ring, a hub with a cap, a circle of bolts on the race. at: z out along the axis."""
    b[mat].lathe(at, [(0, 0), (r, 0), (r, 0.55 * t), (0.92 * r, 0.75 * t), (0.74 * r, 0.75 * t), (0.74 * r, 0.5 * t), (0.5 * r, 0.5 * t), (0.5 * r, t), (0.3 * r, t), (0.3 * r, 1.25 * t), (0.14 * r, 1.25 * t), (0.14 * r, 1.1 * t), (0, 1.1 * t)], 40)
    b["machine:bolts"].bolts(at @ T((0, 0, 0.75 * t)), 0.83 * r, bolts, 0.05 * r, 0.035 * r)
    b["machine:bolts"].bolts(at @ T((0, 0, t)), 0.4 * r, 6, 0.045 * r, 0.03 * r)
