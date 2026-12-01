"""Kitbash parts: place a parametric machine part from a kit, re-parameterise it, and report where its sockets are.

A host add-on for Brokkr beside brokkr_mesh_polish and brokkr_rig (it imports the polish package's operator base,
Refused and mesh_object, and nothing from Brokkr): brokkr_actions.json beside this file lists the operators agents
may run (docs/kitbash.md). The kit format, its checks and the geometry are core.py (numpy, tested without
Blender); this file is the bpy around it. Every operator writes a JSON report to
WindowManager.brokkr_mesh_polish_result, as the polish operators do.

What a placed part is lives on its object as three ID properties: kit_kit, kit_part and kit_params. The mesh is
derived from them (set_params rebuilds it), and socket frames are derived again at every report: nothing else in
the scene stores them. Two things would give a part a second owner and are refused: a mesh datablock shared with
another object (set_params), and a world transform that scales, mirrors or shears (set_params and report: a
part's size is its params). Placement, materials and export are Brokkr's own rows (setObjectTransform, assignMaterial,
exportGltf).
"""
bl_info = {"name": "Brokkr Kitbash", "author": "GameCult", "version": (0, 1, 0), "blender": (4, 2, 0),
           "category": "Object", "description": "Parametric machine parts from kits, with socket frames; agent-callable through Brokkr."}

import json
import math

import bpy
import numpy as np

try:
    from brokkr_mesh_polish import RESULT, PolishOperator, Refused, mesh_object
    MISSING = None
except ImportError as error:  # register() says so; the classes below only need something to subclass
    RESULT, PolishOperator, Refused, mesh_object, MISSING = "brokkr_mesh_polish_result", bpy.types.Operator, RuntimeError, None, error

from . import core

KIT, PART, PARAMS = "kit_kit", "kit_part", "kit_params"
BEVEL = "Kit Bevel"
BEVEL_SEGMENTS, BEVEL_ANGLE = 2, math.radians(30.0)
REPORT_LIMIT = 16000  # characters of a result Brokkr copies into a receipt before it truncates


def kit_work(work):
    """A KitError from core is this request's refusal."""
    def wrapped(self, context):
        try:
            return work(self, context)
        except core.KitError as error:
            raise Refused(str(error)) from None
    return wrapped


def write_mesh(mesh, built) -> None:
    """The built part into an empty mesh datablock: vertices, n-gon faces, and flat shading on every face not marked smooth."""
    mesh.vertices.add(len(built.V))
    mesh.vertices.foreach_set("co", built.V.astype(np.float32).ravel())
    mesh.loops.add(len(built.faces))
    mesh.loops.foreach_set("vertex_index", built.faces)
    mesh.polygons.add(len(built.counts))
    mesh.polygons.foreach_set("loop_start", (np.cumsum(built.counts) - built.counts).astype(np.int32))
    sharp = mesh.attributes.get("sharp_face") or mesh.attributes.new("sharp_face", "BOOLEAN", "FACE")
    sharp.data.foreach_set("value", ~built.smooth)
    mesh.update(calc_edges=True)


def sync_bevel(obj, width: float) -> None:
    modifier = obj.modifiers.get(BEVEL)
    if modifier is None and width > 0:
        modifier = obj.modifiers.new(BEVEL, "BEVEL")
        modifier.segments, modifier.limit_method, modifier.angle_limit = BEVEL_SEGMENTS, "ANGLE", BEVEL_ANGLE
    if modifier is not None:
        modifier.width = width


RIGID = 1e-5  # how far a world matrix's 3x3 may stand from a rotation


def kit_part_of(obj):
    """(part, stored params) of a placed part, read from its ID properties. Refuses a part whose world transform is
    not rigid: its socket frames would not be frames, and its size would have a second owner."""
    if PART not in obj:
        raise Refused(f"{obj.name!r} is not a kit part (it has no {PART} property); place_part makes one.")
    turn = np.array(obj.matrix_world)[:3, :3]
    if np.abs(turn.T @ turn - np.eye(3)).max() > RIGID or np.linalg.det(turn) < 0:
        scale = ", ".join(f"{s:.4g}" for s in obj.matrix_world.to_scale())
        raise Refused(f"{obj.name!r} is scaled, mirrored or sheared in the world (scale {scale}): a kit part's size is its params. "
                      "Set its scale, and its parents', to 1 (setObjectTransform) and resize it with set_params.")
    try:
        stored = json.loads(obj.get(PARAMS, "{}"))
    except ValueError:
        stored = None
    if not isinstance(stored, dict):
        raise Refused(f"{obj.name!r} has a {PARAMS} property that is not a JSON object.")
    return core.part(core.load_kit(str(obj.get(KIT, ""))), str(obj[PART])), stored


def part_report(obj, part, built) -> dict:
    return {"object": obj.name, "kit": part["kit"], "part": part["name"], "params": built.params,
            "faces": len(obj.data.polygons), "shells": built.shell_count, "bevel": round(built.bevel, 6),
            "sockets": core.socket_rows(built.sockets, np.array(obj.matrix_world))}


def carried_materials(mesh, old, new):
    """Per-face material indices for a rebuilt mesh, or None when there is nothing to carry: each shape of the part
    keeps the index most of its faces had (the lowest on a tie), since faces do not survive a change of segments
    or counts but shapes do. A mesh that is no longer the old build (edited by hand) carries nothing."""
    if old is None or len(mesh.polygons) != len(old.counts):
        return None
    index = np.zeros(len(old.counts), dtype=np.int32)
    mesh.polygons.foreach_get("material_index", index)
    if not index.any():
        return None
    carried = np.zeros(len(new.counts), dtype=np.int32)
    for shape in np.unique(old.shape):
        carried[new.shape == shape] = np.bincount(index[old.shape == shape]).argmax()
    return carried


def bounded(report: dict, advice: str) -> dict:
    size = len(json.dumps(report, separators=(",", ":")))
    if size > REPORT_LIMIT:
        raise Refused(f"The report is {size} characters, over the {REPORT_LIMIT} a receipt carries: {advice}.")
    return report


class BROKKR_KITBASH_OT_place_part(PolishOperator):
    """Place a kit part at the origin as a new mesh object: its geometry from the kit and params, a Bevel modifier
    when the part has a bevel, and the kit, part and params stored on the object"""
    bl_idname = "brokkr_kitbash.place_part"
    bl_label = "Place Kit Part"
    kit: bpy.props.StringProperty(name="Kit", default="mechanical")
    part: bpy.props.StringProperty(name="Part")
    object_name: bpy.props.StringProperty(name="Object")
    params: bpy.props.StringProperty(name="Params", description="name=value; name=value ... the rest take the part's defaults")

    @kit_work
    def work(self, context):
        part = core.part(core.load_kit(self.kit), self.part)
        if self.object_name in bpy.data.objects:
            raise Refused(f"An object named {self.object_name!r} exists; nothing changed.")
        built = core.build(part, core.parse_params(self.params))
        mesh = bpy.data.meshes.new(self.object_name)
        write_mesh(mesh, built)
        obj = bpy.data.objects.new(self.object_name, mesh)
        context.scene.collection.objects.link(obj)
        sync_bevel(obj, built.bevel)
        obj[KIT], obj[PART], obj[PARAMS] = part["kit"], part["name"], json.dumps(built.params)
        return part_report(obj, part, built)


class BROKKR_KITBASH_OT_set_params(PolishOperator):
    """Change params of a placed kit part and rebuild its mesh in place: its transform, parent, modifiers and
    material slots stay, each shape keeps its faces' material, and the Bevel width follows"""
    bl_idname = "brokkr_kitbash.set_params"
    bl_label = "Set Kit Part Params"
    object_name: bpy.props.StringProperty(name="Object")
    params: bpy.props.StringProperty(name="Params", description="name=value; name=value ... the rest keep their stored values")

    @kit_work
    def work(self, context):
        obj = mesh_object(self.object_name)
        part, stored = kit_part_of(obj)
        if obj.data.users > 1:
            raise Refused(f"{obj.name!r} shares its mesh {obj.data.name!r} with {obj.data.users - 1} other user(s): rebuilding it would change "
                          "them while their params stay. Give it its own mesh (place_part a new part) and set that; nothing changed.")
        built = core.build(part, core.resolve_params(part, core.parse_params(self.params), stored))
        try:
            old = core.build(part, stored)
        except core.KitError:  # stored params an edited kit no longer admits: nothing to map faces by
            old = None
        materials = carried_materials(obj.data, old, built)
        obj.data.clear_geometry()
        write_mesh(obj.data, built)
        if materials is not None:
            obj.data.polygons.foreach_set("material_index", materials)
            obj.data.update()
        sync_bevel(obj, built.bevel)
        obj[PARAMS] = json.dumps(built.params)
        return part_report(obj, part, built)


class BROKKR_KITBASH_OT_describe(PolishOperator):
    """List a kit's parts, or one part: params with type, bounds, default and doc, and sockets in the part's frame
    at default params"""
    bl_idname = "brokkr_kitbash.describe"
    bl_label = "Describe Kit"
    bl_options = {"REGISTER"}
    kit: bpy.props.StringProperty(name="Kit", default="mechanical")
    part: bpy.props.StringProperty(name="Part", description="Empty: every part of the kit")

    @kit_work
    def work(self, context):
        return bounded(core.describe(core.load_kit(self.kit), self.part), "name a part to describe it alone")


class BROKKR_KITBASH_OT_report(PolishOperator):
    """Report placed kit parts as the scene has them: kit, part, params, faces, shells and each socket's world frame"""
    bl_idname = "brokkr_kitbash.report"
    bl_label = "Report Kit Parts"
    bl_options = {"REGISTER"}
    object_name: bpy.props.StringProperty(name="Object", description="Empty: every object that is a kit part")

    @kit_work
    def work(self, context):
        chosen = [mesh_object(self.object_name)] if self.object_name else sorted(
            (o for o in context.scene.objects if o.type == "MESH" and PART in o), key=lambda o: o.name)
        parts = []
        for obj in chosen:
            part, stored = kit_part_of(obj)
            parts.append(part_report(obj, part, core.build(part, stored)))
        return bounded({"parts": parts}, "name an object to report it alone")


classes = (BROKKR_KITBASH_OT_place_part, BROKKR_KITBASH_OT_set_params, BROKKR_KITBASH_OT_describe, BROKKR_KITBASH_OT_report)


def register():
    if MISSING is not None or not hasattr(bpy.types.WindowManager, RESULT):
        raise RuntimeError(f"brokkr_kitbash needs brokkr_mesh_polish enabled first ({MISSING or 'its result property is not registered'}).")
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
