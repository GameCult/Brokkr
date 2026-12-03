"""Fit a scene to a reference image: the camera a reference view was drawn through, solved from marked points,
traced lines scored against the edges the camera sees on the build, and a kitbash shell's sheet fitted to traces of
its hard runs.

A host add-on for Brokkr beside brokkr_mesh_polish (it imports that package's operator base, and nothing from
Brokkr): brokkr_actions.json beside this file lists the operators agents may run (docs/reference.md). The
arithmetic is core.py (numpy, tested without Blender); this file is the bpy around it. Every operator writes a
JSON report to WindowManager.brokkr_mesh_polish_result, as the polish operators do.

The camera record core.solve returns is the truth; a Blender camera stood at it is derived by core.blender, and
core.camera_of reads one back (flow_score takes the camera that way, by its object's name). The images, traces
and masks a view is marked on stay with whoever marked them: this package takes points and lines and gives
cameras, scores and a fitted sheet. The edges flow_score reads are computed on each call and kept nowhere.

fit_shell reads a shell's request through brokkr_kitbash (the sheet's one parser) and returns a sheet; it writes
nothing. brokkr_kitbash.shell is the cage's one writer: the caller applies the fitted sheet with it.
block_plate returns a plate's first sheet from traces of its outline, checked by the same parser, and the traces as
fit_shell takes them; it writes nothing either.
"""
bl_info = {"name": "Brokkr Reference", "author": "GameCult", "version": (0, 1, 0), "blender": (4, 2, 0),
           "category": "Camera", "description": "Solve a reference view's camera from marked points; agent-callable through Brokkr."}

import json
import math
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector

try:
    from brokkr_mesh_polish import RESULT, PolishOperator, Refused
    MISSING = None
except ImportError as error:  # register() says so; the class below only needs something to subclass
    RESULT, PolishOperator, Refused, MISSING = "brokkr_mesh_polish_result", bpy.types.Operator, RuntimeError, error

from . import core


def stand(scene, name, cam, width):
    """Create or update the camera object `name` at a camera record, the frame being the record's box at `width`
    pixels across, and set the scene's render size to that frame: a pixel of the render is then the image's pixel
    less the box's corner, times width over the box's width (core.in_frame). Returns core.blender's params."""
    params = core.blender(cam, width)
    obj = bpy.data.objects.get(name)
    if obj is None:
        obj = bpy.data.objects.new(name, bpy.data.cameras.new(name))
        scene.collection.objects.link(obj)
    data = obj.data
    data.type, data.sensor_fit, data.sensor_width = "PERSP", params["sensor_fit"], params["sensor_width"]
    data.lens, data.shift_x, data.shift_y = params["lens"], params["shift_x"], params["shift_y"]
    data.clip_end = max(data.clip_end, 4 * cam["distance"])
    obj.matrix_world = Matrix(params["matrix_world"])
    scene.render.resolution_x, scene.render.resolution_y = params["resolution"]
    return params


class BROKKR_REFERENCE_OT_solve_camera(PolishOperator):
    """Solve the camera a reference view was drawn through from points known in the world and marked on the
    image, and optionally stand a scene camera there"""
    bl_idname = "brokkr_reference.solve_camera"
    bl_label = "Solve Reference Camera"
    world: bpy.props.StringProperty(name="World", maxlen=4000, description="name=x,y,z; name=x,y,z ... points in the world, metres")
    pixels: bpy.props.StringProperty(name="Pixels", maxlen=4000, description="name=u,v; name=u,v ... where the image draws each, v down; six or more names shared with World")
    box: bpy.props.StringProperty(name="Box", maxlen=120, description="u0,v0,u1,v1: the view's box on the image, in the pixels the points were marked in")
    model: bpy.props.EnumProperty(name="Model", default="auto", description="What the camera may do beyond standing, turning and zooming",
                                  items=[("auto", "Auto", "Upright, rolled or free, whichever predicts left-out points best"),
                                         ("upright", "Upright", "Level, its centre at the middle of the box"), ("rolled", "Rolled", "May roll about its line of sight"),
                                         ("free", "Free", "May roll, and its centre is solved (a view cropped off-axis)"),
                                         ("square", "Square", "Looks straight along a world axis: an elevation drawn from far off")])
    lens: bpy.props.FloatProperty(name="Lens", default=0.0, min=0.0, max=4000.0, description="mm on a 36 mm sensor across the box; 0 solves it. Hold it for a view that must agree with another")
    turned: bpy.props.StringProperty(name="Turned", maxlen=2000, description="Names, spaces between, of points that turn as one about the vertical through Pivot; the angle is solved")
    pivot: bpy.props.StringProperty(name="Pivot", maxlen=80, description="x,y of that vertical; empty is 0,0")
    camera_name: bpy.props.StringProperty(name="Camera", maxlen=63, description="A camera object to create or update at the solved camera, with the scene's render size; empty only computes")
    width: bpy.props.IntProperty(name="Width", default=1000, min=16, max=16384, description="Pixels across the frame the box becomes")

    def work(self, context):
        if self.camera_name and getattr(bpy.data.objects.get(self.camera_name), "type", "CAMERA") != "CAMERA":
            raise Refused(f"{self.camera_name!r} is an object that is not a camera.")
        try:
            cam = core.solve(core.points(self.world, 3, "world"), core.points(self.pixels, 2, "pixels"), core.numbers(self.box, 4, "box"), model=self.model,
                             lens=self.lens or None, turned=tuple(self.turned.split()), pivot=core.numbers(self.pivot, 2, "pivot") if self.pivot.strip() else (0.0, 0.0))
        except core.ReferenceFitError as refusal:
            raise Refused(str(refusal)) from None
        report = {**cam, "residuals": {k: [round(v, 2) for v in r] for k, r in cam["residuals"].items()}, "camera": None}  # hundredths of a pixel: 280 points still fit a receipt
        if self.camera_name:
            report.update(camera=self.camera_name, blender=stand(context.scene, self.camera_name, cam, self.width))
        return report


def record(context, name, box):
    """The camera record of the scene camera `name` (core.camera_of), the frame being `box` on the image ('' for
    the render's own frame from 0, 0)."""
    obj = bpy.data.objects.get(name)
    if obj is None or obj.type != "CAMERA":
        raise Refused(f"{name!r} is not a camera object.")
    data, render = obj.data, context.scene.render
    if data.type != "PERSP":
        raise Refused(f"camera {name!r} is {data.type}; a camera record is a perspective camera's.")
    fit = "HORIZONTAL" if data.sensor_fit == "AUTO" and render.resolution_x >= render.resolution_y else data.sensor_fit
    place, turn, _ = obj.matrix_world.decompose()  # a scaled camera object draws the same picture
    return core.camera_of({"matrix_world": [list(row) for row in Matrix.LocRotScale(place, turn, None)], "lens": data.lens, "shift_x": data.shift_x, "shift_y": data.shift_y,
                           "sensor_width": data.sensor_width, "sensor_fit": fit, "resolution": [render.resolution_x, render.resolution_y]},
                          core.numbers(box, 4, "box") if box.strip() else None)


HIDE = 1e-3  # of a diagonal: a sight line stops this share of the edge's own piece of mesh short of the edge, so that the edge's own faces do not hide it; a surface nearer the edge than that hides it only from further than this share of its own object


def _diagonal(obj, placed, dg):
    """The diagonal of an object's evaluated bounding box as `placed` (a world matrix) stands it."""
    return float(np.linalg.norm(np.ptp(np.array([placed @ Vector(corner) for corner in obj.evaluated_get(dg).bound_box]), axis=0)))


def built_edges(context, cam, objects, angle):
    """The edges a camera record sees on the build as it stands, modifiers evaluated: creases (two faces meeting at
    more than `angle` degrees, one of them toward the camera), contours (one face toward the camera, the other
    away) and open borders, each kept where two of three points along it are hidden behind nothing: a ray from the
    camera toward the point meets no surface nearer it than the hiding margin: HIDE of the diagonal of the edge's
    own piece (the connected part of its mesh it lies on: a box joined into one mesh with a ground is still a
    box) or of the object met, the smaller of the two, so the margin is the same share of the parts involved at
    any scale and whatever else the scene or the mesh holds (a ground plane, a hull). Past the own piece's margin
    the ray is cast once more, and the first surface it meets there decides; the object met is measured whole. `objects` are the meshes read; anything the
    scene renders hides. Returns {kind: [[u0, v0, u1, v1], ...]} in the record's pixels."""
    scene, dg = context.scene, context.evaluated_depsgraph_get()
    eye, out, cos_a = np.array(cam["C"]), {"crease": [], "contour": [], "border": []}, math.cos(math.radians(angle))

    def hidden(p, short):
        d = float(np.linalg.norm(p - eye))
        toward = (p - eye) / d
        if scene.ray_cast(dg, Vector(eye), Vector(toward), distance=d - short)[0]:
            return True
        hit, where, _, _, other, placed = scene.ray_cast(dg, Vector(eye + toward * (d - short)), Vector(toward), distance=short)
        return hit and d - float(np.linalg.norm(np.array(where) - eye)) > HIDE * _diagonal(other, placed, dg)

    for obj in objects:
        ev = obj.evaluated_get(dg)
        me = ev.to_mesh()
        nv, ne, nl, nf = len(me.vertices), len(me.edges), len(me.loops), len(me.polygons)
        if not nf:
            ev.to_mesh_clear()
            continue
        co, ends, loop_edge, totals, normal, centre = np.empty(nv * 3), np.empty(ne * 2, np.int32), np.empty(nl, np.int32), np.empty(nf, np.int32), np.empty(nf * 3), np.empty(nf * 3)
        me.vertices.foreach_get("co", co)
        me.edges.foreach_get("vertices", ends)
        me.loops.foreach_get("edge_index", loop_edge)
        me.polygons.foreach_get("loop_total", totals)
        me.polygons.foreach_get("normal", normal)
        me.polygons.foreach_get("center", centre)
        ev.to_mesh_clear()
        world = np.array(obj.matrix_world)
        co, centre = co.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3], centre.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3]
        normal = normal.reshape(-1, 3) @ np.linalg.inv(world[:3, :3])
        normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]
        order = np.argsort(loop_edge, kind="stable")
        faces, count = np.repeat(np.arange(nf), totals)[order], np.bincount(loop_edge, minlength=ne)
        first = np.searchsorted(loop_edge[order], np.arange(ne))
        two = count == 2
        f0, f1 = faces[np.minimum(first, nl - 1)], faces[np.minimum(first + 1, nl - 1)]
        toward = ((eye - centre) * normal).sum(1) > 0
        crease = two & ((normal[f0] * normal[f1]).sum(1) < cos_a) & (toward[f0] | toward[f1])
        contour = two & (toward[f0] != toward[f1])
        ends = ends.reshape(-1, 2)
        piece, shorts = np.arange(nv), {}  # each vertex's connected piece, named by its least vertex
        while True:
            low = np.minimum(piece[ends[:, 0]], piece[ends[:, 1]])
            spread = piece.copy()
            np.minimum.at(spread, ends[:, 0], low)
            np.minimum.at(spread, ends[:, 1], low)
            spread = spread[spread]
            if (spread == piece).all():
                break
            piece = spread
        for k in np.nonzero(crease | contour | (count == 1))[0]:
            a, b = co[ends[k, 0]], co[ends[k, 1]]
            if piece[ends[k, 0]] not in shorts:
                shorts[piece[ends[k, 0]]] = HIDE * float(np.linalg.norm(np.ptp(co[piece == piece[ends[k, 0]]], axis=0)))
            short = shorts[piece[ends[k, 0]]]
            if sum(not hidden(a + t * (b - a), short) for t in (0.2, 0.5, 0.8)) >= 2:
                (u0, v0), (u1, v1) = core.project(cam, [a, b])
                out["contour" if contour[k] else "crease" if crease[k] else "border"].append([float(u0), float(v0), float(u1), float(v1)])
    return out


class BROKKR_REFERENCE_OT_flow_score(PolishOperator):
    """Score traced lines against the edges a camera sees on the build: how much of each line has a built crease,
    contour or border running along it"""
    bl_idname = "brokkr_reference.flow_score"
    bl_label = "Flow Score"
    camera_name: bpy.props.StringProperty(name="Camera", maxlen=63, description="The camera object the view is seen through (solve_camera stands one)")
    box: bpy.props.StringProperty(name="Box", maxlen=120, description="u0,v0,u1,v1: the camera's frame on the image, in the pixels the lines were traced in; empty is the render's own frame")
    height: bpy.props.FloatProperty(name="Height", default=0.0, min=0.0, max=1000000.0, description="The figure's height in those pixels: an edge within 1% of it is near; 0 is the box's height")
    lines: bpy.props.StringProperty(name="Lines", maxlen=12000, description="tag: u,v u,v ...; tag: u,v u,v ... the traced lines")
    objects: bpy.props.StringProperty(name="Objects", maxlen=4000, description="Mesh objects whose edges are read, name; name; ... empty is every mesh the render shows")
    angle: bpy.props.FloatProperty(name="Angle", default=18.0, min=1.0, max=179.0, description="Degrees between two faces' normals past which their edge is a crease")

    def work(self, context):
        try:
            cam = record(context, self.camera_name, self.box)
            lines = core.polylines(self.lines, "lines")
        except core.ReferenceFitError as refusal:
            raise Refused(str(refusal)) from None
        names = [name.strip() for name in self.objects.split(";") if name.strip()]
        meshes = [bpy.data.objects.get(name) for name in names] if names else [o for o in context.scene.objects if o.type == "MESH" and not o.hide_render]
        for name, obj in zip(names, meshes):
            if obj is None or obj.type != "MESH" or obj.name not in context.scene.objects:
                raise Refused(f"{name!r} is not a mesh object of this scene.")
        edges = built_edges(context, cam, meshes, self.angle)
        height = self.height or cam["box"][3] - cam["box"][1]
        segments = [seg for kind in edges.values() for seg in kind]
        return {"lines": {tag: core.along(line, segments, height) for tag, line in lines.items()}, "edges": {kind: len(found) for kind, found in edges.items()},
                "objects": [o.name for o in meshes], "height": height}


class BROKKR_REFERENCE_OT_fit_shell(PolishOperator):
    """Fit a kitbash shell's sheet to traces of its hard runs through solved cameras, and return the fitted sheet
    only where the built runs explain every trace; nothing is written"""
    bl_idname = "brokkr_reference.fit_shell"
    bl_label = "Fit Shell To Traces"
    object_name: bpy.props.StringProperty(name="Object", maxlen=63, description="A shell made by brokkr_kitbash.shell, unscaled; its place in the world is the sheet's frame")
    traces: bpy.props.StringProperty(name="Traces", maxlen=12000, description="A JSON array of {camera, box, run: {ring|column, from, to} on a loft or {verts: [v, ...]} on a free cage, side, line: [[u, v], ...]}")
    share: bpy.props.FloatProperty(name="Share", default=0.1, min=0.0009, max=10.0, description="A move of this share of the sheet's diagonal from the sheet as it stands costs what one pixel of miss does")
    tol: bpy.props.FloatProperty(name="Tolerance", default=core.TOL, min=0.09, max=100.0, description="Pixels: nine tenths of every trace must lie this near its built run, or the fit is refused")

    # the action table states share from 0.001 and tol from 0.1: a float property rounds those up, so its bounds stand just under
    def work(self, context):
        try:
            import brokkr_kitbash
        except ImportError as error:
            raise Refused(f"fit_shell needs the brokkr_kitbash add-on beside this one ({error}).") from None
        obj = bpy.data.objects.get(self.object_name)
        if obj is None or obj.type != "MESH" or brokkr_kitbash.SHELL not in obj:
            raise Refused(f"{self.object_name!r} is not a shell brokkr_kitbash.shell made (a mesh carrying {brokkr_kitbash.SHELL}).")
        if max(abs(v - 1.0) for v in obj.matrix_world.to_scale()) > 1e-6:
            raise Refused(f"{obj.name!r} is scaled {tuple(round(v, 6) for v in obj.matrix_world.to_scale())}: a sheet is in metres of the shell's own frame. Apply or clear the scale.")
        try:
            document = json.loads(obj[brokkr_kitbash.SHELL])["sheet"]
            cage = brokkr_kitbash.core.sheet(document)
        except (ValueError, KeyError, TypeError, brokkr_kitbash.core.KitError) as error:
            raise Refused(f"{obj.name!r} carries a request its own parser does not take ({error}).") from None
        try:
            traces = json.loads(self.traces)
        except ValueError as error:
            raise Refused(f"traces is not JSON ({error}).") from None
        if not isinstance(traces, list) or not all(isinstance(trace, dict) for trace in traces):
            raise Refused("traces must be a JSON array of objects {camera, box, run, side, line}.")
        cams = []
        for k, trace in enumerate(traces):
            if set(trace) - {"camera", "box", "run", "side", "line"}:
                raise Refused(f"traces[{k}] has {sorted(set(trace) - {'camera', 'box', 'run', 'side', 'line'})}: a trace is {{camera, box, run, side, line}}.")
            box = trace.get("box")
            if box is not None and not (isinstance(box, list) and len(box) == 4 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in box)):
                raise Refused(f"traces[{k}].box must be [u0, v0, u1, v1], or absent for the render's own frame.")
            if not isinstance(trace.get("camera"), str):
                raise Refused(f"traces[{k}].camera must name a camera object.")
            try:
                cams.append(record(context, trace["camera"], "" if box is None else ",".join(repr(float(v)) for v in box)))
            except (Refused, core.ReferenceFitError) as refusal:
                raise Refused(f"traces[{k}]: {refusal}") from None
        started = time.perf_counter()
        try:
            out = core.fit_sheet(document, cage, [list(row) for row in obj.matrix_world], traces, cams, share=self.share, tol=self.tol)
        except core.ReferenceFitError as refusal:
            raise Refused(f"{refusal}. Nothing changed.") from None
        return {"object": obj.name, **out, "seconds": round(time.perf_counter() - started, 3)}


class BROKKR_REFERENCE_OT_block_plate(PolishOperator):
    """Block a plate's first free cage from traces of its outline through solved cameras, each trace naming the two
    corners it runs between, and say what decided each corner's depth; nothing is written"""
    bl_idname = "brokkr_reference.block_plate"
    bl_label = "Block Plate From Traces"
    frame_object: bpy.props.StringProperty(name="Frame", maxlen=63, description="An empty or object, unscaled, whose place in the world is the plate's frame")
    plate: bpy.props.StringProperty(name="Plate", maxlen=2000, description="JSON {corners: [names in the outline's order], mirror, seam: [corners on x = 0]}")
    traces: bpy.props.StringProperty(name="Traces", maxlen=12000, description="A JSON array of {camera, box, frame, from, to, side, line: [[u, v], ...]}")
    plane: bpy.props.StringProperty(name="Plane", maxlen=200, description="'' for the plane through the corners the views decide, or 'x,y,z; nx,ny,nz' in the frame")
    share: bpy.props.FloatProperty(name="Share", default=0.1, min=0.0009, max=10.0, description="A crown point this share of the plate's extent off the plane costs what one pixel of miss does")
    tol: bpy.props.FloatProperty(name="Tolerance", default=core.TOL, min=0.09, max=100.0, description="Pixels: nine tenths of every trace must lie this near its built side, or the side gains a point")

    def work(self, context):
        try:
            import brokkr_kitbash
        except ImportError as error:
            raise Refused(f"block_plate needs the brokkr_kitbash add-on beside this one ({error}).") from None
        obj = bpy.data.objects.get(self.frame_object)
        if obj is None or obj.name not in context.scene.objects:
            raise Refused(f"frame_object {self.frame_object!r} is not an object of this scene.")
        if max(abs(v - 1.0) for v in obj.matrix_world.to_scale()) > 1e-6:
            raise Refused(f"frame_object {obj.name!r} is scaled {tuple(round(v, 6) for v in obj.matrix_world.to_scale())}: a plate is in metres of its frame. Apply or clear the scale.")
        try:
            plate, traces = json.loads(self.plate), json.loads(self.traces)
        except ValueError as error:
            raise Refused(f"plate and traces must be JSON ({error}).") from None
        if not isinstance(traces, list) or not all(isinstance(trace, dict) for trace in traces):
            raise Refused("traces must be a JSON array of objects {camera, box, frame, from, to, side, line}.")
        plane = None
        if self.plane.strip():
            halves = self.plane.split(";")
            try:
                if len(halves) != 2:
                    raise core.ReferenceFitError(f"plane {self.plane.strip()!r} is not 'x,y,z; nx,ny,nz'")
                plane = {"point": core.numbers(halves[0], 3, "plane's point"), "normal": core.numbers(halves[1], 3, "plane's normal")}
            except core.ReferenceFitError as refusal:
                raise Refused(f"{refusal}.") from None
        own, views = [list(row) for row in obj.matrix_world], []
        for k, trace in enumerate(traces):
            box = trace.get("box")
            if box is not None and not (isinstance(box, list) and len(box) == 4 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in box)):
                raise Refused(f"traces[{k}].box must be [u0, v0, u1, v1], or absent for the render's own frame.")
            if not isinstance(trace.get("camera"), str):
                raise Refused(f"traces[{k}].camera must name a camera object.")
            try:
                views.append((record(context, trace["camera"], "" if box is None else ",".join(repr(float(v)) for v in box)), trace.get("frame") or own))
            except (Refused, core.ReferenceFitError) as refusal:
                raise Refused(f"traces[{k}]: {refusal}") from None
        started = time.perf_counter()
        try:
            out = core.block_plate(views, plate, traces, brokkr_kitbash.core.sheet, plane=plane, share=self.share, tol=self.tol)
        except core.ReferenceFitError as refusal:
            raise Refused(f"{refusal}. Nothing changed.") from None
        return {"frame_object": obj.name, **out, "seconds": round(time.perf_counter() - started, 3)}


classes = (BROKKR_REFERENCE_OT_solve_camera, BROKKR_REFERENCE_OT_flow_score, BROKKR_REFERENCE_OT_fit_shell, BROKKR_REFERENCE_OT_block_plate)


def register():
    if MISSING is not None or not hasattr(bpy.types.WindowManager, RESULT):
        raise RuntimeError(f"brokkr_reference needs brokkr_mesh_polish enabled first ({MISSING or 'its result property is not registered'}).")
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
