"""Massing: a body built as solid mass first and split into plates after. Runs inside Blender beside mechlib.

The order is the method (mech-build-common, step 3 before step 4): a closed, rounded mass is fitted to the concept's
silhouettes at the solved cameras and looked at as weight; wells are carved from it; only then is its surface split
into plates. A plate is the mass's own surface kept inside a set of half-spaces, lifted proud of the mass and given
a wall, so plates conform to the mass by construction and step from their neighbours by their lift.

Tools here (seraph_body uses each more than once):

  solid(name, points, faces, frame, ...)   a closed cage, subdivided: the mass. Its mesh is in its own frame.
  hull(name, chunks, frame, ...)           a boxy mass: the exact union of convex chunks (each the hull of its points),
                                            one closed mesh. BREAKER's head and shoulder blocks, its thighs and shins.
  ellipsoid / slab                          cutters (hidden objects) in a mass's frame
  carve(obj, cutters)                       wells: an exact Boolean difference, applied
  plate(name, mass, keep, ...)              the mass's surface lifted `proud`, kept inside the half-spaces `keep`
                                            [(normal, d): kept where n.p <= d] and on the named side of each traced
                                            line (`curtains`), walled `wall` inward, cut by `cutters`, chamfered
  Curtain(cam, line, frame)                 a line traced on the concept as a cut: the solved camera's sight lines
                                            along it, so the plate's edge is drawn exactly on the line
  half(axis, sign, at)                      a half-space by axis: half("x", -1, 0.3) keeps x >= 0.3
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


def hull(name, chunks, frame, mat="khaki", flat=True):
    """A boxy mass: each of `chunks` is a list of points whose convex hull is one block; the blocks are joined by an
    exact Boolean union into one closed mesh, in `frame`. Faceted: nothing is subdivided."""
    obj = None
    for k, pts in enumerate(chunks):
        bm = bmesh.new()
        got = bmesh.ops.convex_hull(bm, input=[bm.verts.new(p) for p in pts])
        junk = list({v for v in got["geom_interior"] + got["geom_unused"] if isinstance(v, bmesh.types.BMVert)})
        if junk:
            bmesh.ops.delete(bm, geom=junk, context="VERTS")
        bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(0.5), verts=bm.verts[:], edges=bm.edges[:])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        piece = _object(name if obj is None else f"{name}.chunk{k}", bm, mat, frame)
        if obj is None:
            obj = piece
            continue
        mod = obj.modifiers.new("Union", "BOOLEAN")
        mod.operation, mod.solver, mod.object = "UNION", "EXACT", piece
        M.bake(obj)
        bpy.data.objects.remove(piece, do_unlink=True)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(0.5), verts=bm.verts[:], edges=bm.edges[:])
    bm.to_mesh(obj.data)
    bm.free()
    for p in obj.data.polygons:
        p.use_smooth = not flat
    return obj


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


def plate(name, mass, keep, proud=0.06, wall=0.08, mat="khaki", cutters=(), bevel=0.018, flat=True, curtains=(), even=False):
    """The mass's surface inside `keep`, as a plate of its own: the surface is lifted `proud` first and cut after,
    so a cut stands where it was asked for on the lifted face. `mass` is a solid() as built (before any carve:
    pass the uncarved mesh's object, or a copy). `curtains` are [(Curtain, pixel)]: the plate is what lies on the
    pixel's side of each traced line as the camera sees it. Its wall is a Kit Solidify and its chamfer a Kit Bevel
    (`bevel` wide: 0.04 and up reads as a chamfered edge at figure scale), the names brokkr_kitbash.cut and
    surface.Skin look for. `even` lifts a faceted mass's faces each by `proud` along its own normal and keeps them
    flat (a vertex goes to where its faces' lifted planes meet); without it a vertex goes `proud` along its own
    normal, which is right for a rounded mass and warps a box's faces. Returns the object, or None where nothing of
    the surface is kept."""
    bm = bmesh.new()
    bm.from_mesh(mass.data)
    bm.normal_update()
    if even:
        import numpy as np
        for v in bm.verts:
            normals = []
            for f in v.link_faces:
                if not any((f.normal - n).length < 1e-3 for n in normals):
                    normals.append(f.normal.copy())
            if normals:
                N = np.array([list(n) for n in normals])
                move = np.linalg.lstsq(N, np.full(len(N), proud), rcond=1e-6)[0]
                if np.linalg.norm(move) > 4 * proud:        # a knife edge: its planes meet far off
                    move *= 4 * proud / np.linalg.norm(move)
                v.co += Vector(move)
    else:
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
