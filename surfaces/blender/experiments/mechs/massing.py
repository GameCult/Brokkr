"""Massing: a body built as solid mass first and split into plates after. Runs inside Blender beside mechlib.

The order is the method (mech-build-common, step 3 before step 4): a closed, rounded mass is fitted to the concept's
silhouettes at the solved cameras and looked at as weight; wells are carved from it; only then is its surface split
into plates. A plate is the mass's own surface kept inside a set of half-spaces, lifted proud of the mass and given
a wall, so plates conform to the mass by construction and step from their neighbours by their lift.

Tools here (seraph_body uses each more than once):

  solid(name, points, faces, frame, ...)   a closed cage, subdivided: the mass. Its mesh is in its own frame.
  ellipsoid / slab                          cutters (hidden objects) in a mass's frame
  carve(obj, cutters)                       wells: an exact Boolean difference, applied
  plate(name, mass, keep, ...)              the mass's surface inside the half-spaces `keep` [(normal, d): kept where
                                            n.p <= d], lifted `proud`, walled `wall` inward, cut by `cutters`, bevelled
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


def plate(name, mass, keep, proud=0.06, wall=0.08, mat="khaki", cutters=(), bevel=0.018, flat=True):
    """The mass's surface inside `keep`, as a plate of its own. `mass` is a solid() as built (before any carve:
    pass the uncarved mesh's object, or a copy). Returns the object, or None where nothing of the surface is kept."""
    bm = bmesh.new()
    bm.from_mesh(mass.data)
    for n, d in keep:
        n = Vector(n)
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-5, plane_co=n * (d / n.length_squared), plane_no=n, clear_outer=True)
    if not bm.faces:
        bm.free()
        print(f"PLATE {name}: nothing kept", flush=True)
        return None
    bm.normal_update()
    for v in bm.verts:
        v.co += v.normal * proud
    obj = _object(name, bm, mat, mass.matrix_world)
    mod = obj.modifiers.new("Wall", "SOLIDIFY")
    mod.thickness, mod.offset, mod.use_even_offset = wall, -1.0, True
    for c in cutters:
        mod = obj.modifiers.new("Cut", "BOOLEAN")
        mod.operation, mod.solver, mod.object = "DIFFERENCE", "EXACT", c
    if bevel:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width, mod.segments, mod.limit_method, mod.angle_limit = bevel, 1, "ANGLE", math.radians(40)
    for p in obj.data.polygons:
        p.use_smooth = not flat
    return obj
