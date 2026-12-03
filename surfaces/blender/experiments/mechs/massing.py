"""Massing: a body built as solid mass first and split into plates after. Runs inside Blender beside mechlib.

The order is the method (mech-build-common, step 3 before step 4): a closed, rounded mass is fitted to the concept's
silhouettes at the solved cameras and looked at as weight; wells are carved from it; only then is its surface split
into plates. A plate is the mass's own surface kept inside a set of half-spaces, lifted proud of the mass and given
a wall, so plates conform to the mass by construction and step from their neighbours by their lift.

Tools here (seraph_body uses each more than once):

  solid(name, points, faces, frame, ...)   a closed cage, subdivided: the mass. Its mesh is in its own frame.
  cage(name, sheet, frame, ...)             the same from a free-cage sheet as brokkr_kitbash.shell takes one (verts,
                                            faces, creases, mirror): a closed, creased, minimal cage made a mass.
                                            cage_sheet(sheet) is that sheet wound and with its poles declared, and
                                            cage_report(sheet) what the shell action reports of it.
  ellipsoid / slab                          cutters (hidden objects) in a mass's frame
  carve(obj, cutters)                       wells: an exact Boolean difference, applied
  plate(name, mass, keep, ...)              the mass's surface lifted `proud`, kept inside the half-spaces `keep`
                                            [(normal, d): kept where n.p <= d] and on the named side of each traced
                                            line (`curtains`), walled `wall` inward, cut by `cutters`, chamfered
  Curtain(cam, line, frame)                 a line traced on the concept as a cut: the solved camera's sight lines
                                            along it, so the plate's edge is drawn exactly on the line
  half(axis, sign, at)                      a half-space by axis: half("x", -1, 0.3) keeps x >= 0.3

Hard plates (a plate whose silhouette the concept draws faceted: mech-lessons-2026-12-03; bastion_body uses each):

  plane(point, normal) / through(a, b, c, out)   a face as a half-space (n, d): kept where n.p <= d
  corners(planes)                           the corners of the convex solid a set of faces bounds: every three
                                            faces' meeting point that lies inside all the others. Authoring a
                                            plate by its faces is what keeps every facet flat.
  slab_points(at, normal, outline, thick)   a hard plate as a thick slab: an outline drawn on its outer face (the
                                            plane through `at` facing `normal`), the face's rim chamfered by `taper`
  section_points(sections)                  a housing's corners from chamfered sections down a limb
  hard(name, points, host, ...)             a faceted solid on those corners (or any points): flat faces, every
                                            edge chamfered by a bevel; obj["plate_kind"] = "hard"
  panel(geo, polygon, ...)                  a raised inner panel on a flat polygon: inset, lifted, chamfered
  clad(obj, geo, ...)                       detail plating after the main split: every large facet of a hard solid
                                            gets its own raised panel, split in two at varied depths
  Face(obj)                                 a flat facet standing in for a surface.Skin, so surface.py's numerals,
                                            emblems, bolt rows and handles land on a hard plate
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

import mechlib as M

AXES = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}


def half(axis, sign, at):
    """sign 1 keeps axis <= at; -1 keeps axis >= at."""
    n = Vector(AXES[axis]) * sign
    return (tuple(n), sign * at)


def _object(name, bm, mat, frame, parent=None):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    M.assign(obj, mat)
    obj.matrix_world = Matrix(frame)
    return obj


def solid(name, points, faces, frame, mat="khaki", levels=1, flat=True):
    """A closed cage made a mass: Catmull-Clark `levels` times, applied. `frame` is its frame in the world."""
    bm = bmesh.new()
    verts = [bm.verts.new(p) for p in points]
    for f in faces:
        bm.faces.new([verts[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    obj = _object(name, bm, mat, frame)
    if levels:
        mod = obj.modifiers.new("Subdivision", "SUBSURF")
        mod.levels = mod.render_levels = levels
        M.bake(obj)
    for p in obj.data.polygons:
        p.use_smooth = not flat
    return obj


def _cage_bmesh(sheet):
    """(bmesh, crease layer) of a free-cage sheet, mirrored about x where it says so, its faces wound outward."""
    V = [Vector(p) for p in sheet["verts"]]
    faces = [list(f) for f in sheet["faces"]]
    creases = [tuple(c) for c in sheet.get("creases", ())]
    if sheet.get("mirror"):
        tol = 0.005 * max(abs(p.x) for p in V)
        twin = {}
        for i, p in enumerate(list(V)):
            if abs(p.x) <= tol:
                V[i] = Vector((0.0, p.y, p.z))
                twin[i] = i
            else:
                twin[i] = len(V)
                V.append(Vector((-p.x, p.y, p.z)))
        faces += [[twin[i] for i in reversed(f)] for f in faces]
        creases += [(twin[a], twin[b], w) for a, b, w in creases if (twin[a], twin[b]) != (a, b)]
    bm = bmesh.new()
    verts = [bm.verts.new(p) for p in V]
    for f in faces:
        bm.faces.new([verts[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    layer = bm.edges.layers.float.new("crease_edge")
    bm.verts.ensure_lookup_table()
    for a, b, w in creases:
        e = bm.edges.get((bm.verts[a], bm.verts[b]))
        if e is None:
            raise ValueError(f"cage: a crease on no edge ({a}, {b})")
        e[layer] = w
    return bm, layer


def cage_sheet(sheet, inside=None):
    """The sheet as brokkr_kitbash.shell takes it: every authored face wound counter-clockwise seen from outside (read
    off the cage's recalculated normals; an open cage says where `inside` is, a point its faces look away from) and
    its poles declared (the authored vertices whose valence is not 4 off the boundary, not 2 or 3 on it)."""
    bm, _ = _cage_bmesh(sheet)
    n = len(sheet["verts"])
    out = dict(sheet)
    if inside is not None and sum(f.normal.dot(f.calc_center_median() - Vector(inside)) * f.calc_area() for f in bm.faces) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    out["faces"] = [[v.index for v in f.verts] for f in bm.faces[:len(sheet["faces"])]]
    bm.verts.ensure_lookup_table()
    out["poles"] = [i for i in range(n) if len(bm.verts[i].link_edges) not in ((2, 3) if bm.verts[i].is_boundary else (4,))]
    bm.free()
    return out


def cage_stats(sheet):
    """{"verts" (authored), "all_verts" (mirrored), "edges", "creased", "crease_share", "poles" {valence: count},
    "triangles"} of the cage as built."""
    bm, layer = _cage_bmesh(sheet)
    poles = {}
    for v in bm.verts:
        if len(v.link_edges) != 4:
            poles[len(v.link_edges)] = poles.get(len(v.link_edges), 0) + 1
    out = {"verts": len(sheet["verts"]), "all_verts": len(bm.verts), "faces": len(bm.faces), "edges": len(bm.edges), "creased": sum(1 for e in bm.edges if e[layer] > 0),
           "poles": poles, "triangles": sum(1 for f in bm.faces if len(f.verts) == 3), "closed": all(e.is_manifold for e in bm.edges)}
    out["crease_share"] = out["creased"] / out["edges"]
    bm.free()
    return out


def cage(name, sheet, frame, mat="khaki", levels=3, flat=True):
    """A free cage made a mass: Catmull-Clark `levels` times with its creases, applied. Closed where the cage is."""
    bm, _ = _cage_bmesh(sheet)
    obj = _object(name, bm, mat, frame)
    mod = obj.modifiers.new("Subdivision", "SUBSURF")
    mod.levels = mod.render_levels = levels
    mod.use_creases = True
    M.bake(obj)
    for p in obj.data.polygons:
        p.use_smooth = not flat
    return obj


def cage_through(sheet, levels=3, rounds=5):
    """The sheet with its vertices moved until the subdivided surface passes through the points it was authored at:
    a Catmull-Clark surface lies inside its cage, by a tenth of its size on a cage this coarse, so a cage authored
    on the concept's outline builds a mass a tenth too small. Each round moves every vertex by what its surface
    point misses (a subdivided mesh keeps the cage's vertices first, in order)."""
    want = [Vector(p) for p in sheet["verts"]]
    out = dict(sheet, verts=[list(p) for p in sheet["verts"]])
    for _ in range(rounds):
        obj = cage("Cage.through", out, Matrix.Identity(4), levels=levels)
        got = [obj.data.vertices[i].co.copy() for i in range(len(want))]
        bpy.data.objects.remove(obj, do_unlink=True)
        out["verts"] = [list(Vector(p) + (w - g)) for p, w, g in zip(out["verts"], want, got)]
        if sheet.get("mirror"):
            out["verts"] = [[0.0 if abs(w.x) < 1e-6 else p[0], p[1], p[2]] for p, w in zip(out["verts"], want)]
    return out


def cage_shell(name, sheet, host=None, to_host=None, mat="khaki", thickness=0.1, levels=2, bevel=0.02, inside=(0, 0, 0)):
    """A sculpted plate as a minimal free cage, by brokkr_kitbash.shell: the sheet in its own frame, the object
    parented to `host` at `to_host`. Prints the cage's count (CAGE). Returns the object."""
    import json
    result = bpy.ops.brokkr_kitbash.shell(object_name=name, sheet=json.dumps(cage_sheet(sheet, inside)), thickness=thickness, levels=levels, bevel=bevel, count_folds=True)
    if "FINISHED" not in result:
        raise SystemExit(f"cage_shell {name}: {result}")
    report = json.loads(getattr(bpy.context.window_manager, M.KB.RESULT))
    stats = cage_stats_open(sheet)
    print("CAGE", name, json.dumps({"authored": len(sheet["verts"]), "cageVerts": report["cageVerts"], "cageFaces": report["cageFaces"], "creases": report["creases"], "crease_share": round(stats, 3),
                                    "poles": report["poles"], "folded": report["folded"]}), flush=True)
    obj = bpy.data.objects[name]
    if host is not None:
        obj.parent = host
        obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.matrix_local = Matrix(to_host) if to_host is not None else Matrix.Identity(4)
    M.assign(obj, mat)
    for p in obj.data.polygons:
        p.use_smooth = False
    return obj


def cage_stats_open(sheet):
    """The share of the cage's edges that carry a crease (the rim's own weight not counted)."""
    bm, layer = _cage_bmesh(sheet)
    share = sum(1 for e in bm.edges if e[layer] > 0) / max(len(bm.edges), 1)
    bm.free()
    return share


def cage_report(sheet, thickness=0.05, levels=2):
    """What brokkr_kitbash.shell reports of the cage (it refuses an unsound one, naming the fault): the action's own
    count of vertices, faces, creases and poles. The shell it makes is removed."""
    import json
    name = "Cage.report"
    result = bpy.ops.brokkr_kitbash.shell(object_name=name, sheet=json.dumps(cage_sheet(sheet)), thickness=thickness, levels=levels)
    if "FINISHED" not in result:
        raise SystemExit(f"cage_report: {result}")
    report = json.loads(getattr(bpy.context.window_manager, M.KB.RESULT))
    bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)
    return {key: report.get(key) for key in ("cageVerts", "cageFaces", "triangles", "creases", "poles", "closed", "subdividedFaces")}


def _cutter(name, bm, frame):
    obj = _object(name, bm, "frame", frame)
    obj.hide_render = obj.hide_viewport = True
    obj.display_type = "WIRE"
    return obj


def ellipsoid(name, at, r, frame, segments=24):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=segments // 2, radius=1.0)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(at) @ Matrix.Diagonal((*r, 1.0)), verts=bm.verts[:])
    return _cutter(name, bm, frame)


def slab(name, at, size, frame, turn=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(at) @ (turn or Matrix.Identity(4)) @ Matrix.Diagonal((*size, 1.0)), verts=bm.verts[:])
    return _cutter(name, bm, frame)


def drum(name, at, axis, r, length, frame, segments=32):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=r, radius2=r, depth=length)
    bmesh.ops.transform(bm, matrix=M.frame_at(at, axis), verts=bm.verts[:])
    return _cutter(name, bm, frame)


def carve(obj, cutters, flat=True):
    """Wells cut from a mass, applied."""
    for c in cutters:
        mod = obj.modifiers.new("Carve", "BOOLEAN")
        mod.operation, mod.solver, mod.object = "DIFFERENCE", "EXACT", c
    M.bake(obj)
    for p in obj.data.polygons:
        p.use_smooth = not flat
    return obj


class Curtain:
    """A traced line (the sheet's pixels) as a cut through a mass: the surface a solved camera's sight lines sweep
    along the line. A plate cut by it has an edge that the camera draws exactly on the line, whatever the mass's
    shape there. `planes` are the sight planes of the line's segments in the mass's frame (bisected, nothing
    cleared); side(points) is each point's signed distance from the line in pixels as the camera draws it (positive
    on the left of the line's travel on the sheet, y down). `shift` moves the line sideways first, in pixels: a
    neighbour's gap. The line is run on straight past its ends (`extend`, a share of its length), so it parts the
    whole mass."""

    def __init__(self, cam, line, frame, shift=0.0, n=14, extend=1.5):
        import camsolve
        import numpy as np
        self.cam, self.frame = cam, Matrix(frame)
        p = np.asarray(line, float)
        d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
        t = np.linspace(0, d[-1], n)
        p = np.stack([np.interp(t, d, p[:, k]) for k in range(2)], 1)
        if shift:
            tan = np.gradient(p, axis=0)
            tan /= np.linalg.norm(tan, axis=1)[:, None]
            p = p + shift * np.stack([tan[:, 1], -tan[:, 0]], 1)
        head, tail = p[0] - p[1], p[-1] - p[-2]
        self.line = np.vstack([p[0] + head / np.linalg.norm(head) * extend * d[-1], p, p[-1] + tail / np.linalg.norm(tail) * extend * d[-1]])
        inv = self.frame.inverted()
        eye = inv @ Vector(cam["C"])
        rays = []
        for q in self.line:
            o, dr = camsolve.ray(cam, q)
            rays.append((inv.to_3x3() @ Vector(dr)).normalized())
        self.eye = eye
        self.planes = [(a.cross(b).normalized(), eye) for a, b in zip(rays, rays[1:])]

    def side(self, points):
        import camsolve
        import numpy as np
        world = np.array([list(self.frame @ Vector(p)) for p in points])
        q = camsolve.project(self.cam, world)
        a, d = self.line[:-1], self.line[1:] - self.line[:-1]
        length = np.maximum((d * d).sum(1), 1e-12)
        t = np.clip(((q[:, None] - a) * d).sum(2) / length, 0, 1)
        off = q[:, None] - (a + t[:, :, None] * d)
        k = np.linalg.norm(off, axis=2).argmin(1)
        i = np.arange(len(q))
        return (d[k, 0] * off[i, k, 1] - d[k, 1] * off[i, k, 0]) / np.sqrt(length[k])

    def toward(self, pixel):
        """The sign of the side a pixel of the sheet is on."""
        import numpy as np
        q = np.asarray(pixel, float)
        a, d = self.line[:-1], self.line[1:] - self.line[:-1]
        t = np.clip(((q - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
        off = q - (a + t[:, None] * d)
        k = np.linalg.norm(off, axis=1).argmin()
        return 1.0 if d[k, 0] * off[k, 1] - d[k, 1] * off[k, 0] > 0 else -1.0


def plate(name, mass, keep, proud=0.06, wall=0.08, mat="khaki", cutters=(), bevel=0.018, flat=True, curtains=()):
    """The mass's surface inside `keep`, as a plate of its own: the surface is lifted `proud` first and cut after,
    so a cut stands where it was asked for on the lifted face. `mass` is a solid() as built (before any carve:
    pass the uncarved mesh's object, or a copy). `curtains` are [(Curtain, pixel)]: the plate is what lies on the
    pixel's side of each traced line as the camera sees it. Its wall is a Kit Solidify and its chamfer a Kit Bevel
    (`bevel` wide: 0.04 and up reads as a chamfered edge at figure scale), the names brokkr_kitbash.cut and
    surface.Skin look for. Returns the object, or None where nothing of the surface is kept."""
    bm = bmesh.new()
    bm.from_mesh(mass.data)
    bm.normal_update()
    for v in bm.verts:
        v.co += v.normal * proud
    for n, d in keep:
        n = Vector(n)
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-5, plane_co=n * (d / n.length_squared), plane_no=n, clear_outer=True)
    for curtain, pixel in curtains:
        if not bm.faces:
            break
        for n, co in curtain.planes:
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-5, plane_co=co, plane_no=n)
        faces = bm.faces[:]
        side = curtain.side([f.calc_center_median() for f in faces]) * curtain.toward(pixel)
        bmesh.ops.delete(bm, geom=[f for f, s in zip(faces, side) if s < 0], context="FACES")
    if not bm.faces:
        bm.free()
        print(f"PLATE {name}: nothing kept", flush=True)
        return None
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(0.5), verts=bm.verts[:], edges=bm.edges[:])
    obj = _object(name, bm, mat, mass.matrix_world)
    mod = obj.modifiers.new("Kit Solidify", "SOLIDIFY")
    mod.thickness, mod.offset, mod.use_even_offset = wall, -1.0, True
    world = obj.matrix_world
    pts = [world @ v.co for v in obj.data.vertices]
    lo, hi = Vector([min(q[k] for q in pts) - wall for k in range(3)]), Vector([max(q[k] for q in pts) + wall for k in range(3)])
    for c in cutters:       # only the cutters that reach the plate: an exact Boolean is slow, and can lose a plate it does not touch
        box = [c.matrix_world @ Vector(q) for q in c.bound_box]
        if any(max(q[k] for q in box) < lo[k] or min(q[k] for q in box) > hi[k] for k in range(3)):
            continue
        mod = obj.modifiers.new("Cut", "BOOLEAN")
        mod.operation, mod.solver, mod.object = "DIFFERENCE", "EXACT", c
        M.update()
        if not len(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.polygons):
            mod.solver = "FLOAT" if hasattr(mod, "solver") and "FLOAT" in {e.identifier for e in mod.bl_rna.properties["solver"].enum_items} else "FAST"
            M.update()
            if not len(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.polygons):
                obj.modifiers.remove(mod)
                print(f"PLATE {name}: the cut by {c.name} leaves nothing by either solver; left uncut", flush=True)
    if bevel:
        mod = obj.modifiers.new("Kit Bevel", "BEVEL")
        mod.width, mod.segments, mod.limit_method, mod.angle_limit = min(bevel, 0.45 * wall), 1, "ANGLE", math.radians(40)
    for p in obj.data.polygons:
        p.use_smooth = not flat
    lo, hi = (min(v.co[k] for v in obj.data.vertices) for k in range(3)), (max(v.co[k] for v in obj.data.vertices) for k in range(3))
    print(f"PLATE {name}: {len(obj.data.polygons)} faces, " + " ".join(f"{a:.2f}..{b:.2f}" for a, b in zip(lo, hi)), flush=True)
    return obj


# --- hard plates ---------------------------------------------------------------------------------------------------------
def plane(point, normal):
    """A face through `point` whose outward normal is `normal`: (n, d), kept where n.p <= d."""
    n = Vector(normal).normalized()
    return (n, n.dot(Vector(point)))


def through(a, b, c, out):
    """The face through three points, its outward side the one `out` points to."""
    a, b, c = Vector(a), Vector(b), Vector(c)
    n = (b - a).cross(c - a).normalized()
    if n.dot(Vector(out)) < 0:
        n = -n
    return (n, n.dot(a))


def moved(face, by):
    """A face moved `by` metres along its outward normal (negative: inward)."""
    return (face[0], face[1] + by)


def corners(planes, tol=1e-6):
    """The corners of the convex solid bounded by `planes` [(n, d)]: each three faces' meeting point that is inside
    every other face. An unbounded or empty set of faces is an error, not a guess."""
    out = []
    P = [(Vector(n), float(d)) for n, d in planes]
    for i in range(len(P)):
        for j in range(i + 1, len(P)):
            for k in range(j + 1, len(P)):
                m = Matrix((P[i][0], P[j][0], P[k][0]))
                if abs(m.determinant()) < 1e-7:
                    continue
                p = m.inverted() @ Vector((P[i][1], P[j][1], P[k][1]))
                if p.length < 1e3 and all(n.dot(p) <= d + tol for n, d in P) and not any((p - q).length < 1e-5 for q in out):
                    out.append(p)
    if len(out) < 4:
        raise ValueError(f"massing.corners: {len(planes)} faces bound no solid ({len(out)} corners)")
    return out


def plane_basis(normal, up=(0, 0, 1), right=None):
    """(a, b, n): unit axes of the plane facing `normal`: b the in-plane part of `up`, a across it, turned to the
    side `right` points to where one is given (so an outline's +a is a named direction on either side of a mech)."""
    n = Vector(normal).normalized()
    b = Vector(up) - n * n.dot(Vector(up))
    if b.length < 1e-6:
        raise ValueError("massing.plane_basis: up lies along the normal")
    b.normalize()
    a = b.cross(n)
    if right is not None and a.dot(Vector(right)) < 0:
        a = -a
    return a, b, n


def slab_points(at, normal, outline, thick, taper=0.04, up=(0, 0, 1), right=None, back=1.0):
    """The corners of a hard plate authored as a slab: `outline` [(a, b)] is its outer face, drawn on the plane
    through `at` facing `normal` (plane_basis); the face's rim is chamfered `taper` wide and deep; the back face
    stands `thick` behind, its outline scaled by `back` about the middle (under 1: a plate undercut to its seat)."""
    a, b, n = plane_basis(normal, up, right)
    at = Vector(at)
    flat = [Vector((x, y)) for x, y in outline]
    area = 0.5 * sum(flat[i].x * flat[(i + 1) % len(flat)].y - flat[(i + 1) % len(flat)].x * flat[i].y for i in range(len(flat)))
    ring = flat if area > 0 else flat[::-1]
    inner = M._inset(ring, taper) if taper else ring
    out = [at + a * p.x + b * p.y for p in inner]
    if taper:
        out += [at + a * p.x + b * p.y - n * taper for p in ring]
    out += [at + a * p.x * back + b * p.y * back - n * thick for p in ring]
    return out


def ring8(w, y0, y1, c):
    """A chamfered rectangle's eight corners: w across x, from y0 to y1."""
    return [(-w / 2 + c, y0), (w / 2 - c, y0), (w / 2, y0 + c), (w / 2, y1 - c), (w / 2 - c, y1), (-w / 2 + c, y1), (-w / 2, y1 - c), (-w / 2, y0 + c)]


def section_points(sections):
    """A housing's corners from its sections down a limb: [(z, width, y0, y1, chamfer)]."""
    return [(x, y, z) for z, w, y0, y1, c in sections for x, y in ring8(w, y0, y1, c)]


def hard(name, points, host=None, mat="olive", mirror=False, bevel=0.03, sx=1):
    """A hard plate or block: the faceted convex solid on `points` (massing.corners of its faces, or corners given
    outright), every facet flat, every edge chamfered `bevel` wide. `sx` -1 builds its mirror across x; `mirror`
    one solid across the centre line from its right half."""
    g = M.Geo()
    g.hull([(sx * Vector(p).x, Vector(p).y, Vector(p).z) for p in points], mirror=mirror)
    bmesh.ops.dissolve_limit(g.bm, angle_limit=math.radians(0.5), verts=g.bm.verts[:], edges=g.bm.edges[:])
    obj = g.to_object(name, mat, host, 1.0)
    if bevel:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width, mod.segments, mod.limit_method, mod.angle_limit = bevel, 1, "ANGLE", math.radians(12)
    for p in obj.data.polygons:
        p.use_smooth = False
    obj["plate_kind"] = "hard"
    return obj


def _clip(poly, point, normal):
    """A convex polygon (3D points in one plane) kept on the side of a line the normal points away from."""
    out = []
    for i, a in enumerate(poly):
        b = poly[(i + 1) % len(poly)]
        da, db = (a - point).dot(normal), (b - point).dot(normal)
        if da <= 0:
            out.append(a)
        if (da < 0) != (db < 0) and abs(da - db) > 1e-9:
            out.append(a + (b - a) * (da / (da - db)))
    return out


def panel(geo, polygon, lift=0.05, inset=0.1, chamfer=0.02, out=None, sink=0.02, bolts=None, bolt_r=0.028):
    """A raised inner panel on a flat convex polygon (3D points, either winding): the polygon moved in `inset` on
    every edge, standing `lift` proud, its outer rim chamfered. `bolts` is a Geo that takes a hex head inside each
    of the panel's corners. Returns its frame (z the outward normal), or None for a polygon too small to take one."""
    P = [Vector(p) for p in polygon]
    c = sum(P, Vector()) / len(P)
    n = sum(((P[i] - c).cross(P[(i + 1) % len(P)] - c) for i in range(len(P))), Vector())
    if n.length < 1e-9:
        return None
    n.normalize()
    if out is not None and n.dot(Vector(out)) < 0:
        P.reverse()
        n = -n
    frame = M.frame_at(c, n)
    inv = frame.inverted()
    flat = [(inv @ p).to_2d() for p in P]
    inner = M._inset(flat, inset)
    area = lambda q: 0.5 * sum(q[i].x * q[(i + 1) % len(q)].y - q[(i + 1) % len(q)].x * q[i].y for i in range(len(q)))    # noqa: E731
    if area(inner) < 0.25 * area(flat) or area(inner) < 0.02:
        return None
    geo.prism(frame @ Matrix.Translation((0, 0, -sink)), inner, lift + sink, chamfer)
    if bolts is not None:
        for q in M._inset(inner, 3.2 * bolt_r):
            bolts.cylinder(frame @ Matrix.Translation((q.x, q.y, lift + 0.3 * bolt_r)), bolt_r, 0.6 * bolt_r, 6)
    return frame


def facets(obj, min_area=0.6):
    """The flat facets of a hard solid's own mesh, in its frame: [(points, normal, area)], largest first."""
    out = []
    for p in obj.data.polygons:
        if p.area >= min_area:
            out.append(([obj.data.vertices[i].co.copy() for i in p.vertices], p.normal.copy(), p.area))
    return sorted(out, key=lambda f: -f[2])


def clad(obj, geo, keep=None, min_area=0.9, lifts=(0.045, 0.075), inset=0.11, gap=0.05, split=2.2, seed=0, bolts=None):
    """Detail plating on a hard solid, after the main split: each facet of at least `min_area` (and passing
    `keep(normal, centre)`) takes a raised panel; a facet over `split` square metres is cut in two across its
    longest side at an uneven share, the two panels at different lifts. Geometry goes into `geo`, in the solid's
    frame; `bolts` is a Geo for the panels' corner bolts. Returns the number of panels made."""
    import random
    rnd = random.Random(seed)
    made = 0
    for pts, n, area in facets(obj, min_area):
        c = sum(pts, Vector()) / len(pts)
        if keep and not keep(n, c):
            continue
        if area > split:
            k = max(range(len(pts)), key=lambda i: (pts[(i + 1) % len(pts)] - pts[i]).length)
            a, b = pts[k], pts[(k + 1) % len(pts)]
            way = (b - a).normalized()
            at = a + (b - a) * rnd.uniform(0.36, 0.64)
            parts = [_clip(pts, at - way * gap / 2, way), _clip(pts, at + way * gap / 2, -way)]
        else:
            parts = [pts]
        order = list(lifts) if rnd.random() < 0.5 else list(reversed(lifts))
        for i, part in enumerate(parts):
            if len(part) >= 3 and panel(geo, part, lift=order[i % len(order)], inset=inset, out=n, bolts=bolts) is not None:
                made += 1
    return made


class Face:
    """A hard plate's flat facet standing in for a surface.Skin: surface.py's numeral, emblem, bolt_row, rivet_row,
    grab_handle and lifting_eye take it. Frames are in the plate object's own frame; done() makes the geometry."""

    def __init__(self, obj, mat="olive"):
        self.obj, self.name, self.mat = obj, obj.name, mat
        self.geos, self.decals, self.count = {}, [], 0

    def frame(self, point, normal, up=(0, 0, 1)):
        return M.frame_at(point, normal, up)

    def sub(self, frame, x, y, roll=0.0, z=0.0):
        return frame @ Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(roll), 4, "Z")

    def geo(self, mat=None):
        return self.geos.setdefault(mat or self.mat, M.Geo())

    def done(self, smooth=32.0):
        made = [g.to_object(f"{self.name}.fit.{mat}", mat, self.obj, smooth) for mat, g in self.geos.items() if len(g.bm.verts)]
        self.geos = {}
        return made + self.decals
