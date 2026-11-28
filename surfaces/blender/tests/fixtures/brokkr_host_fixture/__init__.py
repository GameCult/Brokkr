"""A legacy host add-on for Brokkr's host-action tests. It knows nothing of Brokkr: its brokkr_actions.json is
the whole contract. apply is registered but left out of that file, the shape of an operator only a human runs."""
bl_info = {"name": "Brokkr host fixture", "blender": (4, 2, 0), "category": "Development"}

import bpy


class BROKKR_HOST_FIXTURE_OT_add_empty(bpy.types.Operator):
    bl_idname = "brokkr_host_fixture.add_empty"
    bl_label = "Fixture add empty"
    bl_options = {"REGISTER", "UNDO"}
    name: bpy.props.StringProperty(default="Fixture")
    size: bpy.props.FloatProperty(default=1.0, min=0.0, max=100.0)

    def execute(self, context):
        empty = bpy.data.objects.new(self.name, None)
        empty.empty_display_size = self.size
        context.scene.collection.objects.link(empty)
        return {"FINISHED"}


class BROKKR_HOST_FIXTURE_OT_report(bpy.types.Operator):
    bl_idname = "brokkr_host_fixture.report"
    bl_label = "Fixture report"
    bl_options = {"REGISTER"}

    def execute(self, context):
        context.window_manager.brokkr_host_fixture_result = f"objects: {len(bpy.data.objects)}\nscenes: {len(bpy.data.scenes)}"
        return {"FINISHED"}


class BROKKR_HOST_FIXTURE_OT_refuse(bpy.types.Operator):
    bl_idname = "brokkr_host_fixture.refuse"
    bl_label = "Fixture refuse"

    def execute(self, context):
        self.report({"ERROR"}, "the fixture refuses")
        return {"CANCELLED"}


class BROKKR_HOST_FIXTURE_OT_cancel(bpy.types.Operator):
    bl_idname = "brokkr_host_fixture.cancel"
    bl_label = "Fixture cancel"

    def execute(self, context):
        return {"CANCELLED"}


class BROKKR_HOST_FIXTURE_OT_apply(bpy.types.Operator):
    bl_idname = "brokkr_host_fixture.apply"
    bl_label = "Fixture apply"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        bpy.data.objects.new("Applied", None)
        return {"FINISHED"}


classes = (BROKKR_HOST_FIXTURE_OT_add_empty, BROKKR_HOST_FIXTURE_OT_report, BROKKR_HOST_FIXTURE_OT_refuse,
           BROKKR_HOST_FIXTURE_OT_cancel, BROKKR_HOST_FIXTURE_OT_apply)


def register():
    bpy.types.WindowManager.brokkr_host_fixture_result = bpy.props.StringProperty()
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    del bpy.types.WindowManager.brokkr_host_fixture_result
