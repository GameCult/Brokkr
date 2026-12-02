"""Fit a scene to a reference image: the camera a reference view was drawn through, solved from marked points.

A host add-on for Brokkr beside brokkr_mesh_polish (it imports that package's operator base, and nothing from
Brokkr): brokkr_actions.json beside this file lists the operators agents may run (docs/reference.md). The
arithmetic is core.py (numpy, tested without Blender); this file is the bpy around it. Every operator writes a
JSON report to WindowManager.brokkr_mesh_polish_result, as the polish operators do.

The camera record core.solve returns is the truth; a Blender camera stood at it is derived by core.blender, and
core.camera_of reads one back. The images, traces and masks a view is marked on stay with whoever marked them:
this package takes points and gives cameras.
"""
bl_info = {"name": "Brokkr Reference", "author": "GameCult", "version": (0, 1, 0), "blender": (4, 2, 0),
           "category": "Camera", "description": "Solve a reference view's camera from marked points; agent-callable through Brokkr."}

import bpy
from mathutils import Matrix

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


classes = (BROKKR_REFERENCE_OT_solve_camera,)


def register():
    if MISSING is not None or not hasattr(bpy.types.WindowManager, RESULT):
        raise RuntimeError(f"brokkr_reference needs brokkr_mesh_polish enabled first ({MISSING or 'its result property is not registered'}).")
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
