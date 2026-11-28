bl_info = {
    "name": "Brokkr",
    "author": "GameCult",
    "version": (0, 2, 0),
    "blender": (4, 0, 0),
    "location": "View3D > Sidebar > Brokkr",
    "description": "Blender adapter for the Brokkr CultMesh creative-tool broker.",
    "category": "System",
}

import bpy

from .blender_target import (
    DEFAULT_BROKER_URI,
    DEFAULT_CULTLIB_PY_SRC,
    DEFAULT_CULTMESH_CACHE_PATH,
    DEFAULT_DEBUG_MIRROR_ROOT,
    PROVIDER_ID,
    TOOL_KIND,
    BrokkrBlenderTarget,
)
from .server_guard import BindRefused

_target = None


def target():
    global _target
    if _target is None:
        _target = BrokkrBlenderTarget(bpy)
    return _target


def _sink_changed(prefs):
    """The sink toggle moved: the stored host snapshot says so, so brokkr-ctl status never reads a stale toggle.
    A node nothing has opened yet holds no snapshot to correct."""
    adapter = target()
    if adapter.node_open:
        adapter.publish_snapshot(bpy.context, prefs.cultmesh_cache_path, prefs.cultlib_py_src,
                                 prefs.debug_mirror_root, prefs.auto_drain_commands)


def _redraw():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


class BrokkrPreferences(bpy.types.AddonPreferences):
    bl_idname = __name__

    broker_uri: bpy.props.StringProperty(
        name="Broker URI",
        default=DEFAULT_BROKER_URI,
        description="CultMesh broker URI for Brokkr",
    )

    cultmesh_cache_path: bpy.props.StringProperty(
        name="CultMesh Cache",
        subtype="FILE_PATH",
        default=DEFAULT_CULTMESH_CACHE_PATH,
        description="CultMesh node cache used for Blender mirror documents",
    )

    cultlib_py_src: bpy.props.StringProperty(
        name="CultLib Python Source",
        subtype="DIR_PATH",
        default=DEFAULT_CULTLIB_PY_SRC,
        description="Path to the CultLib packages directory when cultcache-py, cultnet-py and cultmesh-py are not installed in Blender",
    )

    debug_mirror_root: bpy.props.StringProperty(
        name="Debug Export Root",
        subtype="DIR_PATH",
        default=DEFAULT_DEBUG_MIRROR_ROOT,
        description="Optional JSON debug export root (export only); CultMesh remains the mirror owner",
    )

    import_dir: bpy.props.StringProperty(
        name="Import Directory",
        subtype="DIR_PATH",
        default="",
        description="importGltf may only read files inside this directory; empty disables importGltf",
    )

    output_dir: bpy.props.StringProperty(
        name="Render Output Directory",
        subtype="DIR_PATH",
        default="",
        description="renderStill and exportGltf may only write files inside this directory; empty disables both",
    )

    auto_capture: bpy.props.BoolProperty(
        name="Auto Capture",
        default=False,
        description="Capture and publish a Blender host snapshot on dependency graph updates",
    )

    auto_drain_commands: bpy.props.BoolProperty(
        name="Auto Drain Commands",
        default=False,
        update=lambda self, context: _sink_changed(self),
        description="The command sink: poll and run queued agent intents on a timer. Only the operator turns it on, "
                    "and Stop agents turns it off; no agent intent can write it",
    )

    serve_host: bpy.props.StringProperty(
        name="Serve Host",
        default="127.0.0.1",
        description="Host interface for the Blender CultMesh server",
    )

    serve_port: bpy.props.IntProperty(
        name="Serve Port",
        default=0,
        min=0,
        max=65535,
        description="Port for the Blender CultMesh server; 0 asks the OS for a free port",
    )

    allow_non_loopback: bpy.props.BoolProperty(
        name="Allow Non-Loopback Bind",
        default=False,
        update=lambda self, context: target().enforce_bind_policy(self.allow_non_loopback),
        description="Let the server bind an address other than loopback (for example 0.0.0.0), which exposes it beyond this machine. Set by hand; Start Server refuses a non-loopback Serve Host without it",
    )

    require_session_token: bpy.props.BoolProperty(
        name="Require Session Token",
        default=False,
        description="Optional. Generate a random token at Start Server, show it in the panel, and reject any document put or delete that lacks it in the sessionToken field. Off by default; the token is never saved",
    )

    max_snapshot_documents: bpy.props.IntProperty(
        name="Max Snapshot Documents",
        default=1000,
        min=1,
        description="Maximum documents returned by a served snapshot response",
    )

    max_snapshot_bytes: bpy.props.IntProperty(
        name="Max Snapshot Bytes",
        default=4194304,
        min=1024,
        description="Maximum encoded snapshot response size",
    )

    sync_session_id: bpy.props.StringProperty(
        name="Sync Session",
        default="default",
        description="Brokkr sync session id shared with Unity",
    )

    sync_display_name: bpy.props.StringProperty(
        name="Sync Display Name",
        default="Brokkr Editor Sync",
        description="Human-readable Brokkr sync session label",
    )

    unity_object_id: bpy.props.StringProperty(
        name="Unity Object Id",
        default="",
        description="Unity GlobalObjectId for the object bound to the active Blender object",
    )

    unity_object_path: bpy.props.StringProperty(
        name="Unity Object Path",
        default="",
        description="Unity hierarchy path for the bound object",
    )

    sync_transform: bpy.props.BoolProperty(
        name="Sync Transform",
        default=True,
        description="Synchronize object transforms",
    )

    sync_parent: bpy.props.BoolProperty(
        name="Sync Parent",
        default=True,
        description="Synchronize object parent relationships",
    )

    sync_material: bpy.props.BoolProperty(
        name="Sync Material",
        default=True,
        description="Synchronize material assignment",
    )

    sync_visibility: bpy.props.BoolProperty(
        name="Sync Visibility",
        default=True,
        description="Synchronize Blender object visibility to Unity active state",
    )

    sync_custom_properties: bpy.props.BoolProperty(
        name="Sync Custom Properties",
        default=False,
        description="Synchronize Blender custom properties as sync vars",
    )

    unity_custom_property_component_type: bpy.props.StringProperty(
        name="Unity Custom Component",
        default="",
        description="Optional Unity component type for custom property sync",
    )

    unity_custom_property_path: bpy.props.StringProperty(
        name="Unity Custom Property",
        default="",
        description="Unity serialized property path receiving the Blender custom property",
    )

    blender_custom_property_path: bpy.props.StringProperty(
        name="Blender Custom Property",
        default="",
        description="Blender custom property name to sync",
    )

    unity_timeline_object_id: bpy.props.StringProperty(
        name="Unity Timeline Object",
        default="",
        description="Unity object id that owns the timeline binding",
    )

    unity_cinemachine_object_id: bpy.props.StringProperty(
        name="Unity Cinemachine Object",
        default="",
        description="Unity Cinemachine object id receiving camera sync",
    )

    blender_action_name: bpy.props.StringProperty(
        name="Blender Action",
        default="",
        description="Blender action name for timeline sync; blank uses the active object's action",
    )

    sync_timeline_frame: bpy.props.BoolProperty(
        name="Sync Timeline Frame",
        default=True,
        description="Synchronize Blender scene frame/time into the Brokkr timeline sync var",
    )

    sync_cinemachine_camera: bpy.props.BoolProperty(
        name="Sync Cinemachine Camera",
        default=True,
        description="Synchronize Blender camera animation into Unity Cinemachine lanes",
    )

    ad_hoc_sync_var_binding_id: bpy.props.StringProperty(
        name="Sync Var Binding",
        default="",
        description="Optional binding id for an ad hoc Brokkr sync var",
    )

    ad_hoc_sync_var_kind: bpy.props.StringProperty(
        name="Sync Var Kind",
        default="custom-property",
        description="Brokkr sync var kind",
    )

    ad_hoc_sync_var_display_name: bpy.props.StringProperty(
        name="Sync Var Name",
        default="Custom Property",
        description="Human-readable sync var label",
    )

    ad_hoc_sync_var_unity_path: bpy.props.StringProperty(
        name="Unity Path",
        default="",
        description="Unity property path for the ad hoc sync var",
    )

    ad_hoc_sync_var_blender_path: bpy.props.StringProperty(
        name="Blender Path",
        default="",
        description="Blender property path for the ad hoc sync var",
    )

    ad_hoc_sync_var_authority: bpy.props.StringProperty(
        name="Authority",
        default="blender-to-unity",
        description="Sync authority, for example blender-to-unity or unity-to-blender",
    )

    ad_hoc_sync_var_interpolation: bpy.props.StringProperty(
        name="Interpolation",
        default="step",
        description="Sync interpolation mode",
    )

    ad_hoc_sync_var_enabled: bpy.props.BoolProperty(
        name="Sync Var Enabled",
        default=True,
        description="Whether the ad hoc sync var is enabled",
    )

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "broker_uri")
        layout.prop(self, "cultmesh_cache_path")
        layout.prop(self, "cultlib_py_src")
        layout.prop(self, "debug_mirror_root")
        layout.prop(self, "import_dir")
        layout.prop(self, "output_dir")
        layout.prop(self, "auto_capture")
        layout.prop(self, "auto_drain_commands")
        layout.prop(self, "serve_host")
        layout.prop(self, "serve_port")
        layout.prop(self, "allow_non_loopback")
        layout.prop(self, "require_session_token")
        layout.prop(self, "max_snapshot_documents")
        layout.prop(self, "max_snapshot_bytes")
        layout.prop(self, "sync_session_id")
        layout.prop(self, "sync_display_name")
        layout.prop(self, "unity_object_id")
        layout.prop(self, "unity_object_path")
        layout.prop(self, "sync_transform")
        layout.prop(self, "sync_parent")
        layout.prop(self, "sync_material")
        layout.prop(self, "sync_visibility")
        layout.prop(self, "sync_custom_properties")
        layout.prop(self, "unity_custom_property_component_type")
        layout.prop(self, "unity_custom_property_path")
        layout.prop(self, "blender_custom_property_path")
        layout.prop(self, "unity_timeline_object_id")
        layout.prop(self, "unity_cinemachine_object_id")
        layout.prop(self, "blender_action_name")
        layout.prop(self, "sync_timeline_frame")
        layout.prop(self, "sync_cinemachine_camera")
        layout.prop(self, "ad_hoc_sync_var_binding_id")
        layout.prop(self, "ad_hoc_sync_var_kind")
        layout.prop(self, "ad_hoc_sync_var_display_name")
        layout.prop(self, "ad_hoc_sync_var_unity_path")
        layout.prop(self, "ad_hoc_sync_var_blender_path")
        layout.prop(self, "ad_hoc_sync_var_authority")
        layout.prop(self, "ad_hoc_sync_var_interpolation")
        layout.prop(self, "ad_hoc_sync_var_enabled")


class BROKKR_PT_status(bpy.types.Panel):
    bl_label = "Brokkr"
    bl_idname = "BROKKR_PT_status"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Brokkr"

    def draw(self, context):
        layout = self.layout
        prefs = context.preferences.addons[__name__].preferences
        adapter = target()

        stop = layout.row()
        stop.scale_y = 1.6
        stop.operator("brokkr.stop_agents", icon="CANCEL")

        if adapter.node_open and not adapter.receipts_loaded:
            adapter.load_recent_receipts(prefs.cultmesh_cache_path, prefs.cultlib_py_src)
        agents_box = layout.box()
        agents_box.label(text="Agents")
        agents_box.label(text=f"Agent commands: {'on' if prefs.auto_drain_commands else 'off'}")
        active = adapter.active_agents()
        agents_box.label(text=f"Active: {', '.join(active)}" if active else "Active: none in the last 5 minutes")
        agents_box.label(text=f"Pending: {adapter.pending_count}")
        for item in adapter.recent_receipts():
            agents_box.label(text=f"{item.get('requestedBy') or '?'} {item.get('action', '')} {item.get('status', '')}")
            if item.get("note"):
                agents_box.label(text=f"    {item['note']}")
            if item.get("undoLabel"):
                agents_box.label(text=f"    {item['undoLabel']}")

        layout.label(text=f"Provider: {PROVIDER_ID}")
        layout.label(text=f"Tool: {TOOL_KIND}")
        layout.label(text=f"Broker: {prefs.broker_uri}")
        layout.label(text=f"Node: {adapter.resolve_cache_path(prefs.cultmesh_cache_path)}")
        server = adapter.server_status()
        layout.label(text=f"Server: {server['endpoint'] if server['running'] else 'stopped'}")
        if server["running"]:
            layout.label(text=f"Bind: {server['host']}:{server['port']}")
            layout.label(text=f"cultmesh_py loaded from: {server['cultmeshModule']}")
            if not server["loopback"]:
                warning = layout.box()
                warning.alert = True
                warning.label(text="WARNING: bound beyond loopback; reachable from the network", icon="ERROR")
            if server["tokenRequired"]:
                layout.label(text="Session token required (sessionToken on every put):")
                layout.operator("brokkr.copy_session_token", icon="COPYDOWN")

        row = layout.row(align=True)
        row.operator("brokkr.capture_snapshot", icon="FILE_REFRESH")
        layout.operator("brokkr.reload_host_actions", icon="FILE_REFRESH")
        row.operator("brokkr.drain_commands", icon="PLAY")
        layout.prop(prefs, "auto_drain_commands")

        server_row = layout.row(align=True)
        server_row.operator("brokkr.start_server", icon="NETWORK_DRIVE")
        server_row.operator("brokkr.stop_server", icon="CANCEL")

        sync_row = layout.row(align=True)
        sync_row.operator("brokkr.publish_object_sync", icon="LINKED")
        sync_row.operator("brokkr.publish_timeline_sync", icon="TIME")
        sync_row.operator("brokkr.refresh_sync_receipt", icon="FILE_REFRESH")

        object_box = layout.box()
        object_box.label(text="Object Sync")
        object_box.prop(prefs, "sync_session_id")
        object_box.prop(prefs, "sync_display_name")
        object_box.prop(prefs, "unity_object_id")
        object_box.prop(prefs, "unity_object_path")
        object_box.prop(prefs, "sync_transform")
        object_box.prop(prefs, "sync_parent")
        object_box.prop(prefs, "sync_material")
        object_box.prop(prefs, "sync_visibility")
        object_box.prop(prefs, "sync_custom_properties")
        property_column = object_box.column()
        property_column.enabled = prefs.sync_custom_properties
        property_column.prop(prefs, "unity_custom_property_component_type")
        property_column.prop(prefs, "unity_custom_property_path")
        property_column.prop(prefs, "blender_custom_property_path")
        object_box.operator("brokkr.publish_object_sync", icon="LINKED")

        timeline_box = layout.box()
        timeline_box.label(text="Timeline / Cinemachine")
        timeline_box.prop(prefs, "unity_timeline_object_id")
        timeline_box.prop(prefs, "unity_cinemachine_object_id")
        timeline_box.prop(prefs, "blender_action_name")
        timeline_box.prop(prefs, "sync_timeline_frame")
        timeline_box.prop(prefs, "sync_cinemachine_camera")
        timeline_box.operator("brokkr.publish_timeline_sync", icon="TIME")

        var_box = layout.box()
        var_box.label(text="Ad Hoc Sync Var")
        var_box.prop(prefs, "ad_hoc_sync_var_binding_id")
        var_box.prop(prefs, "ad_hoc_sync_var_kind")
        var_box.prop(prefs, "ad_hoc_sync_var_display_name")
        var_box.prop(prefs, "ad_hoc_sync_var_unity_path")
        var_box.prop(prefs, "ad_hoc_sync_var_blender_path")
        var_box.prop(prefs, "ad_hoc_sync_var_authority")
        var_box.prop(prefs, "ad_hoc_sync_var_interpolation")
        var_box.prop(prefs, "ad_hoc_sync_var_enabled")
        var_box.operator("brokkr.publish_sync_var", icon="DRIVER")

        if adapter.last_snapshot:
            layout.separator()
            layout.label(text=f"Objects: {adapter.last_snapshot.get('objectCount', 0)}")
            layout.label(text=f"Materials: {adapter.last_snapshot.get('materialCount', 0)}")
            layout.label(text=f"Selected: {len(adapter.last_snapshot.get('selectedObjectNames', []))}")

        if adapter.last_auto_drain_error:
            layout.separator()
            layout.label(text="Auto drain error:")
            layout.label(text=adapter.last_auto_drain_error)

        if adapter.last_sync_receipt:
            layout.separator()
            layout.label(text=f"Last sync pass: {adapter.last_sync_receipt.get('status', '')}")
            layout.label(text=adapter.last_sync_receipt.get("observedAt", ""))
            layout.label(text=adapter.last_sync_receipt.get("message", ""))


class BROKKR_OT_capture_snapshot(bpy.types.Operator):
    bl_idname = "brokkr.capture_snapshot"
    bl_label = "Capture Snapshot"
    bl_description = "Capture and publish the current Blender host snapshot"

    def execute(self, context):
        prefs = context.preferences.addons[__name__].preferences
        snapshot = target().publish_snapshot(
            context,
            prefs.cultmesh_cache_path,
            prefs.cultlib_py_src,
            prefs.debug_mirror_root,
            prefs.auto_drain_commands,
        )
        self.report({"INFO"}, f"Brokkr mirrored Blender snapshot: {snapshot['observedAt']}")
        return {"FINISHED"}


class BROKKR_OT_stop_agents(bpy.types.Operator):
    bl_idname = "brokkr.stop_agents"
    bl_label = "Stop agents"
    bl_description = ("Turn agent commands off and give every pending intent a 'stopped' receipt without running it. "
                      "An action already running finishes as one undo step; Ctrl+Z takes it back")

    def execute(self, context):
        prefs = context.preferences.addons[__name__].preferences
        prefs.auto_drain_commands = False
        try:
            stopped = target().stop_pending("stopped by the operator", prefs.cultmesh_cache_path,
                                            prefs.cultlib_py_src, prefs.debug_mirror_root)
        except Exception as exc:
            self.report({"ERROR"}, f"Agent commands are off, but pending intents could not be stopped: {exc}")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Agent commands off; {stopped} pending intent(s) stopped.")
        return {"FINISHED"}


class BROKKR_OT_reload_host_actions(bpy.types.Operator):
    bl_idname = "brokkr.reload_host_actions"
    bl_label = "Reload Host Actions"
    bl_description = ("Read each enabled add-on's brokkr_actions.json again. Only this button does: an agent cannot cause "
                      "a re-read, so an edited file admits nothing until you press it")

    def execute(self, context):
        try:
            found = target().reload_host_actions()
        except PermissionError as exc:  # inside an agent turn: a human acts here, never an agent
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        rows, errors = target().host_actions()
        self.report({"INFO"}, f"{found} host file(s) read; {len(rows)} host action(s) admitted, {len(errors)} file(s) refused.")
        return {"FINISHED"}


class BROKKR_OT_drain_commands(bpy.types.Operator):
    bl_idname = "brokkr.drain_commands"
    bl_label = "Drain Commands"
    bl_description = "Execute pending Brokkr Blender command intents and publish receipts"

    def execute(self, context):
        prefs = context.preferences.addons[__name__].preferences
        target().configure_action_dirs(prefs.import_dir, prefs.output_dir)
        receipts = target().drain_commands(
            context,
            prefs.cultmesh_cache_path,
            prefs.cultlib_py_src,
            prefs.debug_mirror_root,
        )
        self.report({"INFO"}, f"Brokkr processed {len(receipts)} Blender command(s)")
        return {"FINISHED"}


class BROKKR_OT_start_server(bpy.types.Operator):
    bl_idname = "brokkr.start_server"
    bl_label = "Start Server"
    bl_description = "Serve the Blender CultMesh node over the local CultNet/CultMesh endpoint"

    def execute(self, context):
        prefs = context.preferences.addons[__name__].preferences
        try:
            status = target().start_server(
                prefs.cultmesh_cache_path,
                prefs.cultlib_py_src,
                prefs.serve_host,
                prefs.serve_port,
                prefs.max_snapshot_documents,
                prefs.max_snapshot_bytes,
                prefs.allow_non_loopback,
                prefs.require_session_token,
            )
        except BindRefused as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Brokkr Blender server: {status['endpoint']}")
        return {"FINISHED"}


class BROKKR_OT_copy_session_token(bpy.types.Operator):
    bl_idname = "brokkr.copy_session_token"
    bl_label = "Copy Session Token"
    bl_description = "Copy the running server's session token to the clipboard"

    def execute(self, context):
        token = target().session_token
        if not token:
            self.report({"WARNING"}, "No session token: the server is stopped or the token is off.")
            return {"CANCELLED"}
        context.window_manager.clipboard = token
        self.report({"INFO"}, "Brokkr session token copied.")
        return {"FINISHED"}


class BROKKR_OT_stop_server(bpy.types.Operator):
    bl_idname = "brokkr.stop_server"
    bl_label = "Stop Server"
    bl_description = "Stop the Blender CultMesh server"

    def execute(self, context):
        target().stop_server()
        self.report({"INFO"}, "Brokkr Blender server stopped.")
        return {"FINISHED"}


class BROKKR_OT_publish_object_sync(bpy.types.Operator):
    bl_idname = "brokkr.publish_object_sync"
    bl_label = "Object Sync"
    bl_description = "Publish a Brokkr object binding for the active Blender object"

    def execute(self, context):
        prefs = context.preferences.addons[__name__].preferences
        binding = target().publish_object_sync(
            context,
            prefs.cultmesh_cache_path,
            prefs.cultlib_py_src,
            prefs.sync_session_id,
            prefs.sync_display_name,
            prefs.unity_object_id,
            prefs.unity_object_path,
            prefs.sync_transform,
            prefs.sync_parent,
            prefs.sync_material,
            prefs.sync_visibility,
            prefs.sync_custom_properties,
            prefs.unity_custom_property_component_type,
            prefs.unity_custom_property_path,
            prefs.blender_custom_property_path,
        )
        self.report({"INFO"}, f"Brokkr object sync: {binding['displayName']}")
        return {"FINISHED"}


class BROKKR_OT_publish_timeline_sync(bpy.types.Operator):
    bl_idname = "brokkr.publish_timeline_sync"
    bl_label = "Timeline Sync"
    bl_description = "Publish a Brokkr timeline binding for Blender animation and Unity Cinemachine"

    def execute(self, context):
        prefs = context.preferences.addons[__name__].preferences
        binding = target().publish_timeline_sync(
            context,
            prefs.cultmesh_cache_path,
            prefs.cultlib_py_src,
            prefs.sync_session_id,
            prefs.sync_display_name,
            prefs.unity_timeline_object_id,
            prefs.unity_cinemachine_object_id,
            prefs.blender_action_name,
            prefs.sync_timeline_frame,
            prefs.sync_cinemachine_camera,
        )
        self.report({"INFO"}, f"Brokkr timeline sync: {binding['displayName']}")
        return {"FINISHED"}


class BROKKR_OT_refresh_sync_receipt(bpy.types.Operator):
    bl_idname = "brokkr.refresh_sync_receipt"
    bl_label = "Refresh Sync Receipt"
    bl_description = "Read the latest Brokkr daemon sync receipt from the Blender mirror"

    def execute(self, context):
        prefs = context.preferences.addons[__name__].preferences
        receipt = target().refresh_sync_receipt(
            prefs.cultmesh_cache_path,
            prefs.cultlib_py_src,
        )
        if receipt is None:
            self.report({"INFO"}, "No Brokkr sync receipt found.")
        else:
            self.report({"INFO"}, f"Brokkr sync pass: {receipt.get('status', '')} {receipt.get('message', '')}")
        return {"FINISHED"}


class BROKKR_OT_publish_sync_var(bpy.types.Operator):
    bl_idname = "brokkr.publish_sync_var"
    bl_label = "Publish Sync Var"
    bl_description = "Publish an ad hoc Brokkr sync var through the Blender mirror"

    def execute(self, context):
        prefs = context.preferences.addons[__name__].preferences
        sync_var = target().publish_sync_var(
            prefs.cultmesh_cache_path,
            prefs.cultlib_py_src,
            prefs.sync_session_id,
            prefs.sync_display_name,
            prefs.ad_hoc_sync_var_display_name,
            prefs.ad_hoc_sync_var_binding_id,
            prefs.ad_hoc_sync_var_kind,
            prefs.ad_hoc_sync_var_unity_path,
            prefs.ad_hoc_sync_var_blender_path,
            prefs.ad_hoc_sync_var_authority,
            prefs.ad_hoc_sync_var_enabled,
            prefs.ad_hoc_sync_var_interpolation,
        )
        self.report({"INFO"}, f"Brokkr sync var: {sync_var['displayName']}")
        return {"FINISHED"}


def _auto_capture(scene, depsgraph):
    context = bpy.context
    prefs = context.preferences.addons.get(__name__)
    if not prefs or not prefs.preferences.auto_capture:
        return
    target().publish_snapshot(
        context,
        prefs.preferences.cultmesh_cache_path,
        prefs.preferences.cultlib_py_src,
        prefs.preferences.debug_mirror_root,
        prefs.preferences.auto_drain_commands,
    )


# Human-edit tracking is always on and reads no preference: it must not depend on auto_capture. Persistent, so
# opening another file does not drop them.
@bpy.app.handlers.persistent
def _track_human_edits(scene, depsgraph):
    target().track_human_edits(depsgraph)


@bpy.app.handlers.persistent
def _track_undo_redo(scene, *_):
    target().note_undo_redo()


@bpy.app.handlers.persistent
def _new_session(*_):
    target().renew_session()


_PERCEPTION_HANDLERS = (
    ("depsgraph_update_post", _track_human_edits),
    ("undo_post", _track_undo_redo),
    ("redo_post", _track_undo_redo),
    ("load_post", _new_session),
)

BUSY_INTERVAL = 0.05  # one intent per tick: Stop is a UI event, and it lands between two intents
IDLE_INTERVAL = 1.0


def _auto_drain_commands():
    context = bpy.context
    addon = context.preferences.addons.get(__name__)
    adapter = target()
    if not addon:
        return IDLE_INTERVAL

    prefs = addon.preferences
    ran = 0
    pending_before = adapter.pending_count
    try:
        # The sink on, a node open, or a store already on disk: any running Blender answers within a tick, and
        # an idle session never creates a store.
        if prefs.auto_drain_commands or adapter.node_open or adapter.store_exists(prefs.cultmesh_cache_path):
            if prefs.auto_drain_commands:
                adapter.configure_action_dirs(prefs.import_dir, prefs.output_dir)
                ran = len(adapter.drain_commands(
                    context,
                    prefs.cultmesh_cache_path,
                    prefs.cultlib_py_src,
                    prefs.debug_mirror_root,
                    limit=1,
                ))
                adapter.count_pending(prefs.cultmesh_cache_path, prefs.cultlib_py_src)
            else:  # the add-on owns the sink, so it answers: nothing queues to fire on re-enable
                adapter.stop_pending("agent commands are off", prefs.cultmesh_cache_path,
                                     prefs.cultlib_py_src, prefs.debug_mirror_root)
        adapter.last_auto_drain_error = ""
    except Exception as exc:
        adapter.last_auto_drain_error = str(exc)

    if ran or adapter.pending_count != pending_before:
        _redraw()
    return BUSY_INTERVAL if ran else IDLE_INTERVAL


classes = (
    BrokkrPreferences,
    BROKKR_PT_status,
    BROKKR_OT_stop_agents,
    BROKKR_OT_capture_snapshot,
    BROKKR_OT_reload_host_actions,
    BROKKR_OT_drain_commands,
    BROKKR_OT_start_server,
    BROKKR_OT_stop_server,
    BROKKR_OT_copy_session_token,
    BROKKR_OT_publish_object_sync,
    BROKKR_OT_publish_timeline_sync,
    BROKKR_OT_refresh_sync_receipt,
    BROKKR_OT_publish_sync_var,
)


def _load_host_actions_once():
    """One read of the host files shortly after startup, when the other add-ons are enabled (not an intent's doing)."""
    try:
        target().reload_host_actions()
    except Exception:
        pass
    return None


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    if _auto_capture not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_auto_capture)
    for name, handler in _PERCEPTION_HANDLERS:
        if handler not in getattr(bpy.app.handlers, name):
            getattr(bpy.app.handlers, name).append(handler)
    if not bpy.app.timers.is_registered(_auto_drain_commands):
        bpy.app.timers.register(_auto_drain_commands, first_interval=1.0, persistent=True)
    bpy.app.timers.register(_load_host_actions_once, first_interval=3.0)


def unregister():
    if _auto_capture in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_auto_capture)
    for name, handler in _PERCEPTION_HANDLERS:
        if handler in getattr(bpy.app.handlers, name):
            getattr(bpy.app.handlers, name).remove(handler)
    if bpy.app.timers.is_registered(_auto_drain_commands):
        bpy.app.timers.unregister(_auto_drain_commands)
    global _target
    if _target is not None:
        _target.stop_server()
    _target = None
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
