"""Run inside a child Blender by blender_target.gl_render_failure: render one pixel with the engine named
after `--`, and print the completion marker only if the render returned."""
import sys

import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = sys.argv[-1]
scene.render.resolution_x = scene.render.resolution_y = 1
camera = bpy.data.objects.new("probe", bpy.data.cameras.new("probe"))
scene.collection.objects.link(camera)
scene.camera = camera
bpy.ops.render.render(write_still=False)
print("BROKKR_GL_PROBE_OK")
