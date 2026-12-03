from __future__ import annotations

import contextlib
import ctypes
import functools
import json
import math
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
import uuid
import zlib
from array import array
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

if os.name == "nt":
    import msvcrt
else:
    import fcntl

from . import action_table as at
from . import node_actions as na
from . import scene_actions as sa
from .server_guard import BindRefused, SessionGuard, check_bind, guarded_server_class, is_loopback_host, stop_pending

PROVIDER_ID = "brokkr.blender_editor"
TOOL_KIND = "blender-editor"
DEFAULT_BROKER_URI = "cultmesh://brokkr"
DEFAULT_CULTMESH_CACHE_PATH = "//.brokkr/blender-editor.ccmp"
# The CultLib `packages` directory. The Python runtime is three layered
# packages there (cultcache-py, cultnet-py, cultmesh-py); each one's `src` is
# added to sys.path when they are not installed into Blender's interpreter.
DEFAULT_CULTLIB_PY_SRC = "F:/Projects/CultLib/packages"
CULTLIB_PY_PACKAGES = ("cultcache-py", "cultnet-py", "cultmesh-py")
DEFAULT_DEBUG_MIRROR_ROOT = "//.brokkr/blender-editor-debug"

HOST_SNAPSHOT_SCHEMA = "brokkr.blender.host_snapshot.v0"
HOST_ACTIONS_FILE = "brokkr_actions.json"
HOST_RESULT_LIMIT = 16000  # characters of a host operator's result copied into a receipt
KIT_RESERVED = "kit_"  # brokkr_kitbash owns every custom property so named: kit_owned is the one test, setObjectCustomProperty refuses them and importGltf drops them
PARENT_REFUSAL = "brokkr_parent_refusal"  # a function(object, parent or None) -> why not, or None, that an enabled add-on may define: setObjectParent asks each before it writes (brokkr_kitbash: its one-driver rule)
KIT_FROZEN = "kit_frozen"  # brokkr_kitbash's frozen state (its FROZEN): read here only, to refuse an export that would apply a stack twice
COMMAND_INTENT_SCHEMA = "brokkr.blender.command_intent.v0"
COMMAND_RECEIPT_SCHEMA = "brokkr.blender.command_receipt.v0"
SYNC_SESSION_SCHEMA = "brokkr.sync.session.v0"
SYNC_OBJECT_BINDING_SCHEMA = "brokkr.sync.object_binding.v0"
SYNC_VAR_SCHEMA = "brokkr.sync.var.v0"
SYNC_TIMELINE_BINDING_SCHEMA = "brokkr.sync.timeline_binding.v0"
SYNC_RECEIPT_SCHEMA = "brokkr.sync.receipt.v0"

# Engines that draw through the GL stack. A headless Blender with no usable GL device aborts the whole
# process inside bpy.ops.render.render for these (no receipt); CYCLES renders on the CPU. Whether it
# will is found by rendering one pixel in a child Blender (gl_render_failure), not by guessing at libraries.
GL_RENDER_ENGINES = ("BLENDER_WORKBENCH", "BLENDER_EEVEE", "BLENDER_EEVEE_NEXT")
GL_PROBE_TIMEOUT_SECONDS = 120
EXPORT_STAGE_PREFIX = ".brokkr-export-"
LEGACY_STAGE_LOCK = ".brokkr-lock"  # older layout: the lock file inside the stage folder
STAGE_LOCK_SUFFIX = ".lock"  # the lock file sits beside its stage folder: <stage name>.lock
STAGE_JOURNAL = ".brokkr-journal"

LOOK_DIR = "look"  # under the output directory: scratch captures named by command id (brush-tree:ruling:look-files-are-scratch)
LOOK_KEPT = 20  # the newest captures that stay after each look
EDIT_SELECTION_CAP = 4096  # indices listed per element kind and object; the total stays true beside the list
REQUESTED_BY_SHAPE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
# A commandId becomes part of a receipt key, so it is a short string of key-safe characters ('.' is left
# out: it separates the '<id>.denied' suffix).
COMMAND_ID_SHAPE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
NOTE_LIMIT = 200
ACTIVE_AGENT_WINDOW = timedelta(minutes=5)  # an agent is active when a receipt of its own is this recent
RECEIPTS_SHOWN = 8
RECEIPTS_KEPT = 64  # the display cache; the node holds the receipts

EVALUATED_POSITION_CAP = 256
EVALUATED_VERTEX_LIMIT = 1_000_000
EVALUATED_INSTANCE_SCAN_LIMIT = 100_000  # depsgraph items visited per capture; iterating one in Python costs ~5 us

CAPABILITIES = (
    "cultcache.mirror.publish",
    "cultcache.intent.watch",
    "host.status.read",
    "scene.tree.read",
    "object.graph.read",
    "object.transform.write",
    "object.create",
    "object.delete",
    "material.catalog.read",
    "material.assign",
    "selection.read",
    "selection.write",
    "asset.import.gltf",
    "asset.export.gltf",
    "camera.write",
    "light.write",
    "world.write",
    "render.still",
    "nodegraph.geometry.write",
    "geometry.evaluated.read",
    "command.receipt.publish",
)


def _first_line(text: str) -> str:
    return text.strip().splitlines()[0] if text.strip() else "failed"


class BrokkrBlenderTarget:
    """Blender-owned adapter target for Brokkr mirror documents."""

    def __init__(self, bpy_module: Any):
        self.bpy = bpy_module
        self.last_snapshot: dict[str, Any] | None = None
        self.last_sync_receipt: dict[str, Any] | None = None
        self.last_auto_drain_error: str = ""
        self._node_key: tuple[str, str, str] | None = None
        self._node: Any | None = None
        self._documents: dict[str, Any] | None = None
        self._server_key: tuple[str, str, str, str, int, int, int] | None = None
        self._server: Any | None = None
        self._guard: SessionGuard | None = None
        self._cultmesh_module: str = ""
        self.import_dir: str = ""
        self.output_dir: str = ""
        self.nodes = na.NodeActions(bpy_module)
        self.agent_turn = False  # true only inside run_intent
        self._wrote = True  # run_intent: false when an accepted action changed nothing
        self._receipted: set[str] = set()
        self._host_docs: dict[str, Any] = {}  # module -> parsed host document or the error that refused it; written only by reload_host_actions
        self._unsent: list[tuple[dict[str, Any], str]] = []  # receipts whose write failed: written first on the next drain, never read as truth
        self._recent: deque[dict[str, Any]] = deque(maxlen=RECEIPTS_KEPT)  # display cache of the node's receipts
        self._receipts_loaded = False
        self.pending_count = 0  # display cache: intents queued in the node
        # What she did, as observed: nothing reads these back to admit or refuse an intent (scene-last-writer-wins).
        self.session_id = uuid.uuid4().hex
        self.human_edit_seq = 0
        self._last_human_edit: dict[str, int] = {}  # object name -> human_edit_seq when she last changed it
        self._looked: dict[str, int] = {}  # requestedBy -> human_edit_seq at that agent's last look
        self.scene_update_seq = 0  # every depsgraph update, hers or the agent's: what a capture reflects
        self._coarse = {"seq": 0, "why": ""}  # the latest human edit whose per-object stamps are not precise

    def configure_action_dirs(self, import_dir: str, output_dir: str) -> None:
        """The directories importGltf and renderStill may touch; empty leaves that action disabled."""
        self.import_dir = self.bpy.path.abspath(import_dir) if import_dir else ""
        self.output_dir = self.bpy.path.abspath(output_dir) if output_dir else ""

    def resolve_cache_path(self, cache_path: str) -> str:
        return self.bpy.path.abspath(cache_path or DEFAULT_CULTMESH_CACHE_PATH)

    def resolve_debug_mirror_root(self, debug_mirror_root: str) -> str:
        return self.bpy.path.abspath(debug_mirror_root or DEFAULT_DEBUG_MIRROR_ROOT)

    def publish_snapshot(
        self,
        context: Any,
        cache_path: str,
        cultlib_py_src: str,
        debug_mirror_root: str = "",
        agent_commands_enabled: bool = False,
    ) -> dict[str, Any]:
        snapshot = self.capture_snapshot(context, agent_commands_enabled)
        node, documents = self._open_node(cache_path, cultlib_py_src)
        node.database.put(documents["host_snapshot"], "blender/host/current", snapshot)
        if debug_mirror_root:
            self._write_debug_document(debug_mirror_root, "blender/host/current.json", snapshot)
        self.last_snapshot = snapshot
        return snapshot

    def drain_commands(
        self,
        context: Any,
        cache_path: str,
        cultlib_py_src: str,
        debug_mirror_root: str = "",
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """Run queued intents, oldest key first: all of them, or at most `limit`, the rest staying queued.

        At most once: an intent is deleted from the node before it runs, so a failed receipt write or a
        crash can never run it again. A receipt that could not be written is held and written first on
        the next drain; the intent is not on the queue to be re-run."""
        node, documents = self._open_node(cache_path, cultlib_py_src)
        for receipt, suffix in list(self._unsent):
            self.publish_receipt(cache_path, cultlib_py_src, receipt, debug_mirror_root, key_suffix=suffix)
            self._unsent.pop(0)
        snapshot = node.database.snapshot()
        commands = snapshot.get(COMMAND_INTENT_SCHEMA, {})
        receipts: list[dict[str, Any]] = []
        self._seed_receipted(snapshot)

        for command_key, command in sorted(commands.items())[:limit]:
            command_id = command.get("commandId")
            valid = _valid_command_id(command_id)
            reused = valid and command_id in self._receipted
            node.database.delete(documents["command_intent"], command_key)  # claimed: nothing below can run it twice
            receipt = self.run_intent(context, command)
            if not valid:
                # No safe key exists for this id: the denial is receipted under a fresh key and names the
                # queue key, so the intent leaves the queue and its sender can still find the refusal.
                receipt["message"] += f" (queue key {command_key})"
            # Receipts are write-once: a reused id's denial goes under '<id>.denied', never over the
            # original. The sender learns of it by reading that key (and the drain's returned list).
            suffix = ".denied" if reused else ""
            receipts.append(receipt)
            try:
                self.publish_receipt(cache_path, cultlib_py_src, receipt, debug_mirror_root, key_suffix=suffix)
            except Exception:
                self._unsent.append((receipt, suffix))
                raise

        return receipts

    def publish_receipt(
        self,
        cache_path: str,
        cultlib_py_src: str,
        receipt: dict[str, Any],
        debug_mirror_root: str = "",
        key_suffix: str = "",
    ) -> None:
        node, documents = self._open_node(cache_path, cultlib_py_src)
        self._put_receipt(node, documents, receipt, debug_mirror_root, key_suffix)

    def _put_receipt(self, node: Any, documents: dict[str, Any], receipt: dict[str, Any],
                     debug_mirror_root: str = "", key_suffix: str = "") -> None:
        """The one place a receipt is written: the node, the debug export, and the panel's display cache."""
        command_id = (receipt.get("commandId") or uuid.uuid4().hex) + key_suffix
        node.database.put(documents["command_receipt"], f"blender/receipts/{command_id}", receipt)
        if debug_mirror_root:
            self._write_debug_document(debug_mirror_root, f"blender/receipts/{command_id}.json", receipt)
        self.note_receipt(receipt)

    def _seed_receipted(self, snapshot: dict[str, Any]) -> None:
        self._receipted.update(
            r["commandId"] for r in snapshot.get(COMMAND_RECEIPT_SCHEMA, {}).values()
            if isinstance(r.get("commandId"), str))

    def stop_pending(self, reason: str, cache_path: str, cultlib_py_src: str, debug_mirror_root: str = "") -> int:
        """The Stop button's path: every queued intent gets a 'stopped' receipt and leaves the queue unrun."""
        node, documents = self._open_node(cache_path, cultlib_py_src)
        return self._stop_pending(node, documents, reason, debug_mirror_root)

    def _stop_pending(self, node: Any, documents: dict[str, Any], reason: str, debug_mirror_root: str = "") -> int:
        """Stop, server start and server stop all take intents off the queue here and nowhere else."""
        if node is None:
            return 0
        self._seed_receipted(node.database.snapshot())

        def write(queue_key: str, intent: dict[str, Any], why: str) -> None:
            valid = _valid_command_id(intent.get("commandId"))
            reused = valid and intent["commandId"] in self._receipted
            receipt = self._receipt(intent, "stopped", f"Stopped ({why}); the intent was not run and nothing was changed.", "")
            if not valid:
                receipt["message"] += f" (queue key {queue_key})"
            self._put_receipt(node, documents, receipt, debug_mirror_root, ".stopped" if reused else "")
            if valid:
                self._receipted.add(intent["commandId"])  # the id is spent: the sender resends under a new one

        stopped = stop_pending(node, documents["command_intent"], COMMAND_INTENT_SCHEMA, write, reason)
        self.pending_count = 0
        return stopped

    def note_receipt(self, receipt: dict[str, Any]) -> None:
        self._recent.append(receipt)

    def recent_receipts(self) -> list[dict[str, Any]]:
        """The last few receipts, newest first."""
        return list(self._recent)[::-1][:RECEIPTS_SHOWN]

    def active_agents(self) -> list[str]:
        """Distinct requestedBy among receipts from the last five minutes, in order of first appearance."""
        cutoff = datetime.now(timezone.utc) - ACTIVE_AGENT_WINDOW
        agents: dict[str, None] = {}
        for item in self._recent:
            who, seen = item.get("requestedBy"), _parse_time(item.get("observedAt"))
            if who and seen is not None and seen >= cutoff:
                agents[who] = None
        return list(agents)

    def load_recent_receipts(self, cache_path: str, cultlib_py_src: str) -> None:
        """Rebuild the display cache from the node's receipts, once: it replaces what this session noted, since each of those was written to the node."""
        if self._receipts_loaded:
            return
        node, _documents = self._open_node(cache_path, cultlib_py_src)
        stored = sorted(node.database.snapshot().get(COMMAND_RECEIPT_SCHEMA, {}).values(),
                        key=lambda r: str(r.get("observedAt", "")))
        self._recent = deque(stored, maxlen=RECEIPTS_KEPT)  # the node holds every receipt this session noted
        self._receipts_loaded = True

    def count_pending(self, cache_path: str, cultlib_py_src: str) -> int:
        node, _documents = self._open_node(cache_path, cultlib_py_src)
        node.database.pull()
        self.pending_count = len(node.database.snapshot().get(COMMAND_INTENT_SCHEMA, {}))
        return self.pending_count

    def store_exists(self, cache_path: str) -> bool:
        return Path(self.resolve_cache_path(cache_path)).is_file()

    @property
    def receipts_loaded(self) -> bool:
        return self._receipts_loaded

    @property
    def node_open(self) -> bool:
        return self._node is not None

    def refresh_sync_receipt(
        self,
        cache_path: str,
        cultlib_py_src: str,
    ) -> dict[str, Any] | None:
        node, _documents = self._open_node(cache_path, cultlib_py_src)
        receipts = node.database.snapshot().get(SYNC_RECEIPT_SCHEMA, {})
        if not receipts:
            self.last_sync_receipt = None
            return None

        self.last_sync_receipt = max(
            receipts.values(),
            key=lambda receipt: receipt.get("observedAt", ""),
        )
        return self.last_sync_receipt

    def publish_object_sync(
        self,
        context: Any,
        cache_path: str,
        cultlib_py_src: str,
        session_id: str,
        display_name: str,
        unity_object_id: str,
        unity_path: str,
        sync_transform: bool,
        sync_parent: bool,
        sync_material: bool,
        sync_visibility: bool,
        sync_custom_properties: bool,
        unity_custom_property_component_type: str = "",
        unity_custom_property_path: str = "",
        blender_custom_property_path: str = "",
    ) -> dict[str, Any]:
        obj = context.active_object
        if obj is None:
            raise RuntimeError("Select a Blender object before publishing object sync.")

        now = _now()
        node, documents = self._open_node(cache_path, cultlib_py_src)
        normalized_session_id = session_id or "default"
        binding_id = _stable_id("object", normalized_session_id, obj.name, unity_object_id)
        session = _sync_session(normalized_session_id, display_name, now)
        binding = {
            "schema": SYNC_OBJECT_BINDING_SCHEMA,
            "bindingId": binding_id,
            "sessionId": normalized_session_id,
            "displayName": obj.name,
            "unityObjectId": unity_object_id,
            "unityPath": unity_path,
            "blenderObjectName": obj.name,
            "blenderCollectionName": obj.users_collection[0].name if obj.users_collection else "",
            "enabled": True,
            "authority": "blender-to-unity",
            "updatedAt": now,
        }

        node.database.put(documents["sync_session"], f"sync/sessions/{normalized_session_id}", session)
        node.database.put(documents["sync_object_binding"], f"sync/bindings/objects/{binding_id}", binding)
        self._put_sync_var(node, documents, normalized_session_id, binding_id, "transform", "Transform", "Transform", "location,rotationEuler,scale", "blender-to-unity", sync_transform, "linear", now)
        self._put_sync_var(node, documents, normalized_session_id, binding_id, "parent", "Parent", "parentId", "parentName", "blender-to-unity", sync_parent, "step", now)
        self._put_sync_var(node, documents, normalized_session_id, binding_id, "active-state", "Active State", "m_IsActive", "visible", "blender-to-unity", sync_visibility, "step", now)
        self._put_sync_var(node, documents, normalized_session_id, binding_id, "material", "Material", "Renderer.m_Materials", "materials", "blender-to-unity", sync_material, "step", now)
        unity_custom_path = _unity_custom_property_path(
            unity_custom_property_component_type,
            unity_custom_property_path,
        )
        blender_custom_path = _blender_custom_property_path(blender_custom_property_path)
        self._put_sync_var(node, documents, normalized_session_id, binding_id, "custom-property", "Custom Property", unity_custom_path, blender_custom_path, "blender-to-unity", sync_custom_properties, "step", now)
        return binding

    def publish_timeline_sync(
        self,
        context: Any,
        cache_path: str,
        cultlib_py_src: str,
        session_id: str,
        display_name: str,
        unity_timeline_object_id: str,
        unity_cinemachine_object_id: str,
        blender_action_name: str,
        sync_frame: bool,
        sync_camera: bool,
    ) -> dict[str, Any]:
        scene = context.scene
        if scene is None:
            raise RuntimeError("Open a Blender scene before publishing timeline sync.")

        now = _now()
        node, documents = self._open_node(cache_path, cultlib_py_src)
        normalized_session_id = session_id or "default"
        action_name = blender_action_name or _active_action_name(context)
        binding_id = _stable_id("timeline", normalized_session_id, scene.name, action_name, unity_timeline_object_id)
        session = _sync_session(normalized_session_id, display_name, now)
        binding = {
            "schema": SYNC_TIMELINE_BINDING_SCHEMA,
            "bindingId": binding_id,
            "sessionId": normalized_session_id,
            "displayName": action_name or scene.name,
            "unityTimelineObjectId": unity_timeline_object_id,
            "unityCinemachineObjectId": unity_cinemachine_object_id,
            "blenderSceneName": scene.name,
            "blenderActionName": action_name,
            "clockAuthority": "blender",
            "frameRate": float(scene.render.fps),
            "syncFrame": bool(sync_frame),
            "syncCamera": bool(sync_camera),
            "enabled": bool(sync_frame or sync_camera),
            "updatedAt": now,
        }

        node.database.put(documents["sync_session"], f"sync/sessions/{normalized_session_id}", session)
        node.database.put(documents["sync_timeline_binding"], f"sync/bindings/timelines/{binding_id}", binding)
        self._put_sync_var(node, documents, normalized_session_id, binding_id, "timeline-frame", "Timeline Frame", "Timeline.time", "scene.frame_current", "blender-to-unity", sync_frame, "linear", now)
        self._put_sync_var(node, documents, normalized_session_id, binding_id, "cinemachine-virtual-camera", "Cinemachine Camera", "CinemachineVirtualCamera", "camera", "blender-to-unity", sync_camera, "linear", now)
        return binding

    def publish_sync_var(
        self,
        cache_path: str,
        cultlib_py_src: str,
        session_id: str,
        session_display_name: str,
        sync_var_display_name: str,
        binding_id: str,
        kind: str,
        unity_property_path: str,
        blender_property_path: str,
        authority: str,
        enabled: bool,
        interpolation: str,
    ) -> dict[str, Any]:
        now = _now()
        node, documents = self._open_node(cache_path, cultlib_py_src)
        normalized_session_id = session_id or "default"
        normalized_kind = kind or "custom-property"
        normalized_binding_id = binding_id or _stable_id(
            "adhoc-binding",
            normalized_session_id,
            normalized_kind,
            unity_property_path,
            blender_property_path,
        )
        session = _sync_session(normalized_session_id, session_display_name, now)
        sync_var_id = _stable_id("var", normalized_session_id, normalized_binding_id, normalized_kind)
        sync_var = {
            "schema": SYNC_VAR_SCHEMA,
            "syncVarId": sync_var_id,
            "sessionId": normalized_session_id,
            "bindingId": normalized_binding_id,
            "displayName": sync_var_display_name or normalized_kind,
            "kind": normalized_kind,
            "unityPropertyPath": unity_property_path,
            "blenderPropertyPath": blender_property_path,
            "authority": authority or "blender-to-unity",
            "enabled": bool(enabled),
            "interpolation": interpolation or "step",
            "updatedAt": now,
        }
        node.database.put(documents["sync_session"], f"sync/sessions/{normalized_session_id}", session)
        node.database.put(documents["sync_var"], f"sync/vars/{sync_var_id}", sync_var)
        return sync_var

    def start_server(
        self,
        cache_path: str,
        cultlib_py_src: str,
        host: str,
        port: int,
        max_snapshot_documents: int,
        max_snapshot_bytes: int,
        allow_non_loopback: bool = False,
        require_token: bool = False,
    ) -> dict[str, Any]:
        try:
            resolved_host = check_bind(host, allow_non_loopback)
        except BindRefused:
            self.enforce_bind_policy(allow_non_loopback)
            raise
        self.enforce_bind_policy(allow_non_loopback)
        node, documents = self._open_node(cache_path, cultlib_py_src)
        server_key = (
            self.resolve_cache_path(cache_path),
            str(Path(cultlib_py_src or DEFAULT_CULTLIB_PY_SRC)),
            node.runtime_id,
            resolved_host,
            int(port),
            int(max_snapshot_documents),
            int(max_snapshot_bytes),
            bool(require_token),
        )
        if self._server is not None and self._server_key == server_key:
            return self.server_status()

        self.stop_server()
        self._cultmesh_module = ""
        self._stop_pending(node, documents, "server started")
        cultmesh, _cultcache = _load_cultmesh(cultlib_py_src)
        self._cultmesh_module = str(getattr(cultmesh, "__file__", "") or "")
        verse_catalog = cultmesh.CultMesh.create_verse_catalog()
        peer_catalog = cultmesh.CultMesh.create_peer_catalog()
        server_class = cultmesh.CultMeshLocalServer
        guard = SessionGuard() if require_token else None
        if guard is not None:
            server_class = guarded_server_class(server_class, guard)
        # The add-on's own clients put command intents to this server, so it grants peer writes
        # explicitly: cultmesh_py refuses them by default, and the session token above is what
        # authenticates a peer when it is required. A cultmesh_py older than the gate has no
        # CultMeshGrantAllWrites and already accepts every write.
        grant_all = getattr(cultmesh, "CultMeshGrantAllWrites", None)
        authority_args = {"write_authority": grant_all()} if grant_all is not None else {}
        server = server_class(
            node=node,
            verse_catalog=verse_catalog,
            peer_catalog=peer_catalog,
            host=resolved_host,
            port=int(port),
            display_name="Brokkr Blender Editor",
            max_snapshot_documents=int(max_snapshot_documents),
            max_snapshot_bytes=int(max_snapshot_bytes),
            **authority_args,
        ).start()

        endpoint = f"cultnet://{resolved_host}:{server.port}"
        verse_catalog.upsert(cultmesh.CultMeshVerseDescriptor(
            verse_id="brokkr.blender",
            display_name="Brokkr Blender",
            authority_model="host-owned-editor-mirror",
            compatibility=cultmesh.CultMeshVerseCompatibility(
                transport_version="cultmesh.v0",
                rules_hash="brokkr.blender.v0",
            ),
            discovery_endpoints=(endpoint,),
            authority_runtime_ids=(node.runtime_id,),
            description="Blender editor mirror served by Brokkr through CultMesh Python.",
        ))
        peer_catalog.upsert(cultmesh.CultMeshPeerCard(
            peer_id=node.runtime_id,
            verse_id="brokkr.blender",
            endpoints=(endpoint,),
            roles=("shard-primary", "editor-host", "read-replica"),
            shard_ids=("primary",),
            region="local",
        ))

        self._server = server
        self._server_key = server_key
        self._guard = guard
        return self.server_status()

    def enforce_bind_policy(self, allow_non_loopback: bool) -> None:
        """Stop a running server that is bound beyond loopback when the allow is not set."""
        if self._server is not None and not allow_non_loopback and not is_loopback_host(self._server.host):
            self.stop_server()

    def stop_server(self) -> None:
        was_running = self._server is not None
        try:
            if was_running:
                self._server.stop()
        finally:
            try:
                if self._guard is not None:
                    self._guard.revoke()
            finally:
                try:
                    if was_running and self._node is not None:
                        self._stop_pending(self._node, self._documents, "server stopped")
                finally:
                    self._server = None
                    self._server_key = None
                    self._guard = None

    @property
    def session_token(self) -> str:
        """The running server's token, or "" when the server is stopped or the token is off."""
        return self._guard.token if self._guard is not None else ""

    def server_status(self) -> dict[str, Any]:
        if self._server is None:
            return {
                "running": False,
                "endpoint": "",
                "host": "",
                "port": 0,
                "loopback": True,
                "tokenRequired": False,
                "cultmeshModule": "",
            }
        return {
            "running": True,
            "endpoint": f"cultnet://{self._server.host}:{self._server.port}",
            "host": self._server.host,
            "port": self._server.port,
            "loopback": is_loopback_host(self._server.host),
            "tokenRequired": self._guard is not None,
            "cultmeshModule": self._cultmesh_module,
        }

    def capture_snapshot(self, context: Any, agent_commands_enabled: bool) -> dict[str, Any]:
        bpy = self.bpy
        host_rows, host_errors = self.host_actions()
        scan = self._instance_scan() if any(o.type == "MESH" and len(o.modifiers) for o in bpy.data.objects) else None
        selected = [item.name for item in context.selected_objects if item is not None]
        active_object = context.active_object.name if context.active_object else ""
        active_scene = context.scene.name if context.scene else ""

        return {
            "schema": HOST_SNAPSHOT_SCHEMA,
            "providerId": PROVIDER_ID,
            "toolKind": TOOL_KIND,
            "projectPath": bpy.data.filepath,
            "observedAt": _now(),
            "blenderVersion": ".".join(str(part) for part in bpy.app.version),
            "activeScene": active_scene,
            "activeObjectName": active_object,
            "mode": context.mode,
            "sessionId": self.session_id,
            "humanEditSeq": self.human_edit_seq,
            "editSelection": self.edit_selection(),
            "selectedObjectNames": selected,
            "sceneCount": len(bpy.data.scenes),
            "objectCount": len(bpy.data.objects),
            "collectionCount": len(bpy.data.collections),
            "materialCount": len(bpy.data.materials),
            "imageCount": len(bpy.data.images),
            "agentCommandsEnabled": bool(agent_commands_enabled),
            "capabilities": list(CAPABILITIES),
            "scenes": [self._scene_snapshot(scene) for scene in bpy.data.scenes],
            "objects": [self._object_snapshot(obj, scan) for obj in bpy.data.objects],
            "materials": [self._material_snapshot(material) for material in bpy.data.materials],
            "collections": [self._collection_snapshot(collection) for collection in bpy.data.collections],
            "hostActions": host_rows,
            "hostActionErrors": host_errors,
        }

    def reload_host_actions(self) -> int:
        """Read every enabled add-on's brokkr_actions.json (this add-on excepted) into the stored host documents,
        replacing what was stored: the one place a host file is read. A human act: the panel's Reload Host Actions
        button, and once shortly after this add-on registers. An intent never reaches it (an agent turn cannot
        cause a re-read: this refuses inside one), so a file rewritten to list another operator admits nothing
        until she reloads. A file is stored parsed and checked, or as the error that refused it; the live checks in
        host_actions still run at every intent. Returns the number of host files found."""
        if self.agent_turn:
            raise PermissionError("Host actions are reloaded by the human only, never inside an agent turn.")
        own = __package__ or ""
        docs: dict[str, Any] = {}
        for module in self.bpy.context.preferences.addons.keys():
            if module == own:
                continue
            source = getattr(sys.modules.get(module), "__file__", None)
            path = Path(source).with_name(HOST_ACTIONS_FILE) if source else None
            if path is None or not path.is_file():
                continue
            try:
                document = json.loads(path.read_text(encoding="utf-8"))
                at.check_host(document, at.table()["charsets"])
                docs[module] = document
            except Exception as error:
                docs[module] = str(error)
        self._host_docs = docs
        return len(docs)

    def host_actions(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """The host rows admitted now: ([row + 'host' module], [{host, error}]), from the documents the last
        reload stored (no file is read here). A document is admitted whole or not at all. The file is the add-on's
        word; what is checked here, at every call, is what Brokkr can see: the add-on is still enabled, the operator
        exists and is a Python class defined by that add-on (module equal to it or under it: 'aeth_ships' is not
        under 'aeth'), every field is a property of it of the matching type whose RNA hard limits contain the row's
        bounds, a row that changes nothing names no operator that pushes undo itself (bl_options UNDO), and result
        is a writable WindowManager string property. A disabled add-on or an unregistered operator is gone at the
        next intent. A name two files claim fails ownership in all but its owner."""
        rows: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []
        enabled = set(self.bpy.context.preferences.addons.keys())
        for module, document in self._host_docs.items():
            if module not in enabled:
                continue
            if isinstance(document, str):
                errors.append({"host": module, "error": _first_line(f"{HOST_ACTIONS_FILE}: {document}")})
                continue
            try:
                for row in document["actions"]:
                    self._check_host_row(module, row)
            except Exception as error:
                errors.append({"host": module, "error": _first_line(f"{HOST_ACTIONS_FILE}: {error}")})
                continue
            rows.extend({**row, "host": module} for row in document["actions"])
        return rows, errors

    def _check_host_row(self, module: str, row: dict[str, Any]) -> None:
        bpy = self.bpy
        name = row["name"]
        first, second = name.split(".")
        operator = getattr(getattr(bpy.ops, first), second)
        owner = getattr(bpy.types, operator.idname(), None)
        owned = getattr(owner, "__module__", None)
        if not isinstance(owner, type) or not isinstance(owned, str) or not (owned == module or owned.startswith(module + ".")):
            raise ValueError(f"{name} is not an operator defined by {module}")
        if "UNDO" in getattr(owner, "bl_options", ()) and not row["changesScene"]:
            raise ValueError(f"{name} pushes undo itself (bl_options UNDO) but the row says changesScene is false")
        properties = {p.identifier: p for p in operator.get_rna_type().properties}
        kinds = {"string": "STRING", "number": "FLOAT", "integer": "INT", "boolean": "BOOLEAN"}
        for field in row["fields"]:
            prop = properties.get(field["name"])
            where = f"{name}.{field['name']}"
            if prop is None:
                raise ValueError(f"{where} is not a property of the operator")
            enum = field.get("enum")
            if prop.type != ("ENUM" if enum is not None else kinds[field["type"]]):
                raise ValueError(f"{where} is {prop.type} in the operator, not {field['type']}")
            if enum is not None and {item.identifier for item in prop.enum_items} != set(enum):
                raise ValueError(f"{where} enum differs from the operator's")
            if field["type"] in ("number", "integer") and not (prop.hard_min <= field["minimum"] and field["maximum"] <= prop.hard_max):
                raise ValueError(f"{where} bounds exceed the operator's own limits")
        result = row.get("result")
        if result is not None:
            prop = bpy.types.WindowManager.bl_rna.properties.get(result)
            if prop is None or prop.type != "STRING" or prop.is_readonly:
                raise ValueError(f"{name} result {result} is not a writable string property of WindowManager")

    def run_intent(self, context: Any, command: dict[str, Any]) -> dict[str, Any]:
        """The one agent turn: admit, run with operator undo off, push one labelled undo step, receipt.

        Admission order: commandId shape, id unused, requestedBy, then the action table (action known, fields
        valid), then Edit Mode. While an object is in Edit Mode undo steps are edit-mesh steps, so a scene write
        is not reverted by one undo and some operators leave Edit Mode
        (brokkr-live:ruling:object-intents-refused-in-edit-mode); the table's editModeSafe actions write nothing
        and change no mode. Host add-on rows (host_actions) are admitted by the same table check and run through
        the same turn. A refusal at admission is 'denied': nothing ran, no undo step."""
        command_id = command.get("commandId")
        requested_by = command.get("requestedBy")
        action = command.get("action", "")
        denial = ""
        row = None
        if not _valid_command_id(command_id):
            denial = "Intent has no commandId of 1 to 128 letters, digits, '_' or '-'."
        elif command_id in self._receipted:
            denial = f"commandId {command_id!r} was already receipted; ids are single-use."
        elif not isinstance(requested_by, str) or not REQUESTED_BY_SHAPE.fullmatch(requested_by):
            denial = "Intent has no requestedBy of the form '<mind>/<agent>'."
        else:
            try:
                host, _ = self.host_actions()
                command = at.validate(command, host)
                row = at.entry(action, host)
            except at.IntentInvalid as error:
                denial = str(error)
            if not denial and not row["editModeSafe"] and self._edit_mode_object() is not None:
                denial = (f"Object {self._edit_mode_object()!r} is in Edit Mode: object-level intents are refused "
                          "until she leaves it; nothing was changed.")
        if denial:
            if _valid_command_id(command_id):
                self._receipted.add(command_id)
            return self._receipt(command, "denied", denial, "")

        label = f"Brokkr {requested_by}: {action} {command_id[-8:]}"  # the tail: uuid v7 ids lead with a timestamp, one value per minute
        push = row["changesScene"]
        self.agent_turn = True
        self._wrote = True
        try:
            try:
                receipt = self._dispatch(context, command, row)
                if receipt["status"] != "accepted" or not self._wrote:
                    push = False  # a refusal, or an accepted no-op: it wrote nothing
            except sa.ActionRefused as error:  # raised before any write: nothing to push
                receipt, push = self._receipt(command, "failed", str(error), ""), False
            except Exception as error:  # a partial write is one undoable step, not part of her next action
                label += " (failed)"
                receipt = self._receipt(command, "failed", str(error), "")
            if push:
                try:
                    self._push_undo(label)
                    receipt["undoLabel"] = label
                except Exception as error:  # the write stands; the intent is receipted, never re-run
                    receipt = self._receipt(
                        command, "failed",
                        f"{receipt['message']} The undo step could not be pushed ({error}); the change stands "
                        "but is not one undo step.", receipt["objectName"])
        finally:
            self.agent_turn = False
        self._receipted.add(command_id)
        return receipt

    def _edit_mode_object(self) -> str | None:
        for obj in self.bpy.data.objects.values():
            if getattr(obj, "mode", "OBJECT") == "EDIT":
                return obj.name
        return None

    def _push_undo(self, label: str) -> None:
        windows = self.bpy.context.window_manager.windows
        if windows:
            with self.bpy.context.temp_override(window=windows[0]):
                self.bpy.ops.ed.undo_push(message=label)
        else:
            self.bpy.ops.ed.undo_push(message=label)

    def _dispatch(self, context: Any, command: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
        """Only run_intent calls it, with an intent the table admitted: a host row runs its operator; otherwise the
        handler is '_' + the action's name, on NodeActions for the node actions and on this target for the rest.
        It owns refusal, failure and the undo step."""
        action = command["action"]
        if "host" in row:
            return self._run_host_operator(context, command, row)
        if hasattr(self.nodes, "_" + action):
            message, name = self.nodes.execute(action, command)
            self._wrote = self.nodes.changed
            return self._receipt(command, "accepted", message, name)
        return getattr(self, "_" + action)(context, command)

    def _run_host_operator(self, context: Any, command: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
        """A host add-on's own operator, called with exactly the declared fields. FINISHED is accepted; CANCELLED
        is failed and wrote nothing; an argument Blender will not convert raises ActionRefused before anything
        ran; an ERROR report or exception is RuntimeError, failed (run_intent pushes '(failed)' for a changesScene
        row). A row's result property is cleared before and copied, capped, into the receipt."""
        bpy = self.bpy
        name = row["name"]
        skip = set(at.table()["envelope"])
        kwargs = {k: v for k, v in command.items() if k not in skip}
        result = row.get("result")
        manager = bpy.context.window_manager
        first, second = name.split(".")
        operator = getattr(getattr(bpy.ops, first), second)
        windows = manager.windows
        override = bpy.context.temp_override(window=windows[0]) if windows else contextlib.nullcontext()
        # Everything that can refuse before the operator runs does so here, as ActionRefused: no undo step is pushed.
        try:
            with override:
                runnable = operator.poll()
        except Exception as error:
            raise sa.ActionRefused(f"Operator {name} cannot run here: {_first_line(str(error))}") from None
        if not runnable:
            raise sa.ActionRefused(f"Operator {name} cannot run in this context (its poll failed); nothing changed.")
        if result:
            try:
                setattr(manager, result, "")
            except Exception as error:
                raise sa.ActionRefused(f"Operator {name} result {result} cannot be cleared: {_first_line(str(error))}") from None
        try:
            with override:
                outcome = operator("EXEC_DEFAULT", False, **kwargs)
        except TypeError as error:
            raise sa.ActionRefused(f"Operator {name} refused its arguments: {_first_line(str(error))}") from None
        except RuntimeError as error:
            lines = [line for line in str(error).splitlines() if line.strip()]
            cause = lines[-1] if lines and "Traceback" in lines[0] else (lines[0] if lines else "failed")  # a traceback's cause is its last line
            raise RuntimeError(cause.strip()) from None
        text = ""
        if result:
            text = getattr(manager, result, "") or ""
            if len(text) > HOST_RESULT_LIMIT:
                text = text[:HOST_RESULT_LIMIT] + " [truncated]"
        if "FINISHED" in outcome:  # run_intent pushes an undo step for an accepted changesScene row only
            receipt = self._receipt(command, "accepted", f"Operator {name} finished.", "")
        else:
            receipt = self._receipt(command, "failed", f"Operator {name} cancelled; nothing changed.", "")
        receipt["hostResult"] = text
        return receipt

    def _createObject(self, context: Any, command: dict[str, Any]) -> dict[str, Any]:
        object_type = command["objectType"]
        name = command.get("name") or f"Brokkr {object_type.title()}"
        location = tuple(command.get("location") or (0.0, 0.0, 0.0))

        if object_type == "MESH":
            self.bpy.ops.mesh.primitive_cube_add("EXEC_DEFAULT", False, size=float(command["size"]), location=location)
        elif object_type == "LIGHT":
            self.bpy.ops.object.light_add("EXEC_DEFAULT", False, type=command["lightType"], location=location)
        elif object_type == "CAMERA":
            self.bpy.ops.object.camera_add("EXEC_DEFAULT", False, location=location)
        else:  # EMPTY
            self.bpy.ops.object.empty_add("EXEC_DEFAULT", False, type=command["emptyDisplayType"], location=location)

        obj = context.object
        obj.name = name
        return self._receipt(command, "accepted", "Blender object created.", obj.name)

    def _deleteObject(self, context: Any, command: dict[str, Any]) -> dict[str, Any]:
        obj = self._resolve_object(command)
        if obj is None:
            return self._receipt(command, "failed", "Target Blender object was not found.", "")
        self.bpy.data.objects.remove(obj, do_unlink=True)
        return self._receipt(command, "accepted", "Blender object deleted.", command.get("targetObjectName", ""))

    def _setObjectTransform(self, context: Any, command: dict[str, Any]) -> dict[str, Any]:
        obj = self._resolve_object(command)
        if obj is None:
            return self._receipt(command, "failed", "Target Blender object was not found.", "")

        if "location" in command:
            obj.location = tuple(command["location"])
        if "rotationEuler" in command:
            obj.rotation_euler = tuple(command["rotationEuler"])
        if "scale" in command:
            obj.scale = tuple(command["scale"])

        return self._receipt(command, "accepted", "Blender object transform updated.", obj.name)

    def _setObjectVisibility(self, context: Any, command: dict[str, Any]) -> dict[str, Any]:
        obj = self._resolve_object(command)
        if obj is None:
            return self._receipt(command, "failed", "Target Blender object was not found.", "")

        visible = command["visible"]
        obj.hide_viewport = not visible
        obj.hide_render = not visible
        return self._receipt(command, "accepted", "Blender object visibility updated.", obj.name)

    def _setObjectParent(self, context: Any, command: dict[str, Any]) -> dict[str, Any]:
        obj = self._resolve_object(command)
        if obj is None:
            return self._receipt(command, "failed", "Target Blender object was not found.", "")

        parent_name = command.get("parentObjectName") or ""
        parent = self.bpy.data.objects.get(parent_name) if parent_name else None
        if parent_name and parent is None:
            return self._receipt(command, "failed", f"Parent Blender object was not found: {parent_name}", obj.name)
        ancestor = parent
        while ancestor is not None:  # Blender raises for a loop after the undo step is owed: refuse it before
            if ancestor.name == obj.name:
                raise sa.ActionRefused(f"{obj.name!r} cannot be parented to itself or to one of its own children.")
            ancestor = getattr(ancestor, "parent", None)
        for module in self.bpy.context.preferences.addons.keys():  # an enabled add-on that owns a rule over parents is asked before the write
            refusal = getattr(sys.modules.get(module), PARENT_REFUSAL, None)
            reason = refusal(obj, parent) if callable(refusal) else None
            if reason:
                raise sa.ActionRefused(reason)

        obj.parent = parent
        return self._receipt(command, "accepted", "Blender object parent updated.", obj.name)

    def _setObjectCustomProperty(self, context: Any, command: dict[str, Any]) -> dict[str, Any]:
        obj = self._resolve_object(command)
        if obj is None:
            return self._receipt(command, "failed", "Target Blender object was not found.", "")

        property_name = command["propertyName"]
        if property_name.startswith("customProperties."):
            property_name = property_name[len("customProperties."):]
        if kit_owned(property_name):
            raise sa.ActionRefused(f"{property_name!r} is brokkr_kitbash's own state ({KIT_RESERVED}*): its actions write it, and a value set "
                                   "here would leave the object and the property disagreeing. Use the brokkr_kitbash action; nothing changed.")
        modifier_name = na.drives_modifier_input(obj, property_name)
        if modifier_name:
            return self._receipt(command, "failed", f"{property_name!r} is an input of Geometry Nodes modifier {modifier_name!r}; "
                                 "a custom property does not drive it, use setModifierInput.", obj.name)
        obj[property_name] = command["value"]
        return self._receipt(command, "accepted", "Blender custom property updated.", obj.name)

    def _selectObject(self, context: Any, command: dict[str, Any]) -> dict[str, Any]:
        obj = self._resolve_object(command)
        if obj is None:
            return self._receipt(command, "failed", "Target Blender object was not found.", "")

        if command["clearSelection"]:
            for existing in context.selected_objects:
                existing.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        return self._receipt(command, "accepted", "Blender object selected.", obj.name)

    def _assignMaterial(self, context: Any, command: dict[str, Any]) -> dict[str, Any]:
        obj = self._resolve_object(command)
        if obj is None:
            return self._receipt(command, "failed", "Target Blender object was not found.", "")

        if not (obj.data and hasattr(obj.data, "materials")):
            return self._receipt(command, "failed", "Target object cannot receive materials.", obj.name)
        color = command.get("color")
        rgba = (*color, 1.0)[:4] if color is not None else None  # the table admits [r,g,b] or [r,g,b,a]
        material_name = command["materialName"]
        material = self.bpy.data.materials.get(material_name) or self.bpy.data.materials.new(material_name)
        if rgba is not None:
            if not material.use_nodes or material.node_tree is None:
                material.use_nodes = True
            nodes = material.node_tree.nodes
            principled = nodes.get("Principled BSDF") or next(
                (n for n in nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"), None) or nodes.new("ShaderNodeBsdfPrincipled")
            principled.inputs["Base Color"].default_value = rgba
            material.diffuse_color = rgba
        if not any(slot is not None and slot.name == material.name for slot in obj.data.materials):
            obj.data.materials.append(material)
        return self._receipt(command, "accepted", "Blender material assigned.", obj.name)

    def _importGltf(self, context: Any, command: dict[str, Any]) -> dict[str, Any]:
        name = command["filepath"]
        path = sa.resolve_inside(self.import_dir, name, "import")
        sa.require_gltf(path)
        stamped = sa.fingerprint([path])  # before the parse, so a swap during it shows
        references = sa.gltf_references(path)
        existing = references  # gltf_references refuses a missing one
        checked = (stamped, sa.fingerprint(existing))
        # Re-check immediately before use: the same path, the same files, the same bytes' stats.
        # Blender then opens the files itself, so a swap in that last gap is not prevented
        # (residual TOCTOU): the import directory must only be writable by trusted users.
        if sa.resolve_inside(self.import_dir, name, "import") != path or \
                (sa.fingerprint([path]), sa.fingerprint(existing)) != checked:
            raise sa.ActionRefused("Import file changed while it was being checked.")
        before = set(self.bpy.data.objects.keys())
        self.bpy.ops.import_scene.gltf("EXEC_DEFAULT", False, filepath=str(path))
        added = sorted(set(self.bpy.data.objects.keys()) - before)
        # A file's extras become custom properties, and kit_* is brokkr_kitbash's own state, as setObjectCustomProperty
        # has it: an imported kit_frozen would make a frozen object with no live mesh to thaw to.
        dropped = []
        for name in added:
            obj = self.bpy.data.objects[name]
            for holder in (obj, obj.data):
                for key in [key for key in (holder.keys() if holder is not None else ()) if kit_owned(key)]:
                    del holder[key]
                    dropped.append(name)
        dropped = sorted(set(dropped))
        return self._receipt(command, "accepted", f"Imported {len(added)} object(s) from {path.name}." + (
            f" Dropped the file's {KIT_RESERVED}* properties from {', '.join(dropped)}: they are brokkr_kitbash's own state and its actions write them." if dropped else ""),
            added[0] if added else "")

    def _exportGltf(self, context: Any, command: dict[str, Any]) -> dict[str, Any]:
        """Write the scene (or the named objects) as .glb or .gltf under the output directory."""
        name = command["filepath"]
        if self.output_dir:
            _sweep_stale_stages(Path(self.output_dir).resolve())
        path = sa.resolve_inside(self.output_dir, name, "output", new_file=True)
        suffix = path.suffix.lower()
        if suffix not in sa.GLTF_EXTENSIONS:
            raise sa.ActionRefused(f"Export path must end in {' or '.join(sa.GLTF_EXTENSIONS)}.")
        options = {"export_extras": command["extras"], "export_yup": command["yUp"], "export_apply": command["applyModifiers"]}
        names = command.get("selection")
        chosen = []
        if names is not None:
            missing = [n for n in names if n not in self.bpy.data.objects]
            if missing:
                raise sa.ActionRefused(f"Selection object was not found: {missing[0]}")
            chosen = [self.bpy.data.objects[n] for n in dict.fromkeys(names)]
            # select_set raises for an object with no base in the view layer (another scene, an
            # orphan, an excluded collection), and use_selection exports only selected layer objects.
            off_layer = [o.name for o in chosen if o.name not in context.view_layer.objects]
            if off_layer:
                raise sa.ActionRefused(f"Selection object is not in the active view layer: {off_layer[0]}")
        if command["applyModifiers"]:
            # A frozen object's mesh is already its stack's result: a modifier shown on it again would be applied twice.
            dirty = sorted(o.name for o in (chosen or context.view_layer.objects.values())
                           if o.get(KIT_FROZEN) is not None and any(m.show_viewport or m.show_render for m in o.modifiers))
            if dirty:
                raise sa.ActionRefused(f"{', '.join(dirty)}: frozen (brokkr_kitbash.freeze) with a modifier shown again, so the export would apply "
                                       "the stack on top of its own result. Thaw it (brokkr_kitbash.thaw), or hide its modifiers in viewports and renders; nothing written.")
        # The exporter writes into a fresh staging folder beside the target, never onto the output
        # directory: it may also write a .bin and texture files whose names Brokkr does not choose. Only
        # after it finishes does every file move into place, each refused if its name is taken, so no
        # existing file is overwritten and a failed export leaves nothing behind (not even new folders).
        made = []
        for folder in (path.parent, *path.parent.parents):
            if folder.exists() or folder == Path(self.output_dir).resolve():
                break
            made.append(folder)
        stage = None
        lock_fd = None
        moved: list[tuple[Path, Path]] = []
        new_dirs: list[Path] = []
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            # Re-check after the folders exist and just before use (residual TOCTOU as in renderStill).
            if sa.resolve_inside(self.output_dir, name, "output", new_file=True) != path:
                raise sa.ActionRefused("Output path changed while it was being checked.")
            stage, lock_fd = _open_stage(path.parent)
            staged = stage / path.name
            # The selection is touched only when one was asked for, and only on view-layer objects.
            objects = list(context.view_layer.objects.values()) if chosen else []
            saved = [(obj, obj.select_get()) for obj in objects]
            try:
                for obj in objects:
                    obj.select_set(obj in chosen)
                result = self.bpy.ops.export_scene.gltf("EXEC_DEFAULT", False,
                    filepath=str(staged), export_format="GLB" if suffix == ".glb" else "GLTF_SEPARATE",
                    use_selection=bool(chosen), **options)
            finally:
                for obj, state in saved:
                    if obj.name in self.bpy.data.objects:
                        obj.select_set(state)
            if "FINISHED" not in result:
                raise sa.ActionRefused(f"glTF export did not finish: {sorted(result)}")
            if not staged.is_file():
                raise sa.ActionRefused("glTF export wrote no file.")
            written = sorted(f.relative_to(stage) for f in stage.rglob("*") if f.is_file())
            taken = [str(f) for f in written if os.path.lexists(path.parent / f)]
            if taken:
                raise sa.ActionRefused("output path already exists; output actions never overwrite: " + taken[0])
            for relative in written:
                target = path.parent / relative
                for folder in (target.parent, *target.parent.parents):
                    if folder.exists() or folder == path.parent:
                        break
                    new_dirs.append(folder)
                target.parent.mkdir(parents=True, exist_ok=True)
                os.rename(stage / relative, target)
                moved.append((stage / relative, target))
        except BaseException as failure:
            # A move that fails partway is rolled back: the target is the whole new export or untouched.
            stuck = []
            for source, target in reversed(moved):
                try:
                    os.rename(target, source)
                except OSError:
                    stuck.append(target)
            if stage is not None and stuck:
                # The rollback itself failed: keep the stage with a journal of the files left in the
                # target. The journal is written while the lock is held, so no sweep can take the stage
                # first; once the lock is released the next export's sweep removes them and the retry works.
                try:
                    (stage / STAGE_JOURNAL).write_text(
                        "\n".join(t.relative_to(path.parent).as_posix() for t in stuck), encoding="utf-8")
                finally:
                    os.close(lock_fd)
                raise sa.ActionRefused(
                    "glTF export failed and could not be rolled back; files left in the output directory: "
                    + ", ".join(t.relative_to(Path(self.output_dir).resolve()).as_posix() for t in stuck)
                    + ". The next export removes them.") from failure
            if stage is not None:
                _close_stage(stage, lock_fd)
            for folder in sorted(set(new_dirs), key=lambda f: -len(f.parts)):
                try:
                    folder.rmdir()
                except OSError:
                    pass
            for folder in made:  # deepest first: only the folders this call made, only if still empty
                try:
                    folder.rmdir()
                except OSError:
                    pass
            raise
        _close_stage(stage, lock_fd)
        return self._receipt(command, "accepted", f"Exported glTF to {path} ({path.stat().st_size} bytes).", "")

    def _resolve_typed(self, command: dict[str, Any], object_type: str) -> Any:
        obj = self._resolve_object(command)
        if obj is None:
            raise sa.ActionRefused("Target Blender object was not found.")
        if obj.type != object_type:
            raise sa.ActionRefused(f"Target Blender object is not a {object_type}.")
        return obj

    def _setCamera(self, context: Any, command: dict[str, Any]) -> dict[str, Any]:
        obj = self._resolve_typed(command, "CAMERA")
        camera = obj.data
        # Nothing below can be refused: the table checked every value, so a camera is never half set.
        if "lens" in command:
            camera.lens = command["lens"]
        if "cameraType" in command:
            camera.type = command["cameraType"]
        if "orthoScale" in command:
            camera.ortho_scale = command["orthoScale"]
        if "clipStart" in command:
            camera.clip_start = command["clipStart"]
        if "clipEnd" in command:
            camera.clip_end = command["clipEnd"]
        if "panoramaType" in command:
            camera.panorama_type = command["panoramaType"]  # on the camera since Blender 4.2
        if command.get("active"):
            context.scene.camera = obj
        return self._receipt(command, "accepted", "Blender camera updated.", obj.name)

    def _setLight(self, context: Any, command: dict[str, Any]) -> dict[str, Any]:
        obj = self._resolve_typed(command, "LIGHT")
        if "energy" in command:
            obj.data.energy = command["energy"]
        if "color" in command:
            obj.data.color = tuple(command["color"])
        if "lightType" in command:
            obj.data.type = command["lightType"]
        return self._receipt(command, "accepted", "Blender light updated.", obj.name)

    def _setWorld(self, context: Any, command: dict[str, Any]) -> dict[str, Any]:
        world_color = command.get("color")
        strength = command.get("strength")
        name = command.get("worldName") or ""
        scene = context.scene
        world = self.bpy.data.worlds.get(name) if name else scene.world
        if world is None:
            world = self.bpy.data.worlds.new(name or "Brokkr World")
        scene.world = world
        world.use_nodes = True
        background = world.node_tree.nodes.get("Background")
        if background is None:
            raise sa.ActionRefused("World has no Background node to configure.")
        if world_color is not None:
            background.inputs["Color"].default_value = (*world_color, 1.0)
        if strength is not None:
            background.inputs["Strength"].default_value = strength
        return self._receipt(command, "accepted", "Blender world updated.", world.name)

    def _renderStill(self, context: Any, command: dict[str, Any]) -> dict[str, Any]:
        scene = context.scene
        render = scene.render
        name = command["outputPath"]
        path = sa.resolve_inside(self.output_dir, name, "output", new_file=True)
        file_format = sa.still_format(path)
        # The engine enum is dynamic (Cycles and add-on engines register at runtime), and RNA's
        # enum_items on a dynamic enum lists only its static defaults, so the running Blender is
        # asked by assignment below and a TypeError there is the refusal.
        engine = command.get("engine")  # an identifier, exactly as given: a name Blender does not have is a TypeError below
        width = command.get("resolutionX")
        height = command.get("resolutionY")
        camera_name = command.get("cameraName") or ""
        camera = None
        if camera_name:
            camera = self.bpy.data.objects.get(camera_name)
            if camera is None or camera.type != "CAMERA":
                raise sa.ActionRefused(f"Camera object was not found: {camera_name}")
        # Render settings are the intent's for this render only; put them back afterwards.
        saved = (render.engine, render.resolution_x, render.resolution_y, render.filepath,
                 render.image_settings.file_format, scene.camera)
        try:
            if engine is not None:
                try:
                    render.engine = engine
                except TypeError:
                    raise sa.ActionRefused(f"engine {engine} is not available in this Blender.") from None
            if render.engine in GL_RENDER_ENGINES and getattr(getattr(self.bpy, "app", None), "background", False):
                failure = gl_render_failure(getattr(self.bpy.app, "binary_path", ""), render.engine)
                if failure:
                    raise sa.ActionRefused(
                        f"engine {render.engine} cannot render in this headless Blender ({failure}); "
                        "rendering would abort the process; use engine CYCLES.")
            if width is not None:
                render.resolution_x = width
            if height is not None:
                render.resolution_y = height
            if camera is not None:
                scene.camera = camera
            render.filepath = str(path)
            render.image_settings.file_format = file_format
            # Folders are made only after every refusal that can still come from Blender (an unknown
            # engine), so a refused render leaves none behind. Then re-check after the folders exist
            # and immediately before use: no link was swapped in, and the name is still free. Blender
            # opens the file itself afterwards, so a swap in that last gap is not prevented (residual
            # TOCTOU): the output directory must only be writable by trusted users.
            path.parent.mkdir(parents=True, exist_ok=True)
            if sa.resolve_inside(self.output_dir, name, "output", new_file=True) != path:
                raise sa.ActionRefused("Output path changed while it was being checked.")
            self.bpy.ops.render.render("EXEC_DEFAULT", False, write_still=True)
        finally:
            (render.engine, render.resolution_x, render.resolution_y, render.filepath,
             render.image_settings.file_format, scene.camera) = saved
        return self._receipt(command, "accepted", f"Rendered still to {path.name}.", scene.name)

    # ---- perception: what she sees and what she did ----------------------------------------------------------

    def renew_session(self) -> None:
        """A new session id and zeroed counters: names mean something else in a freshly loaded file."""
        self.session_id = uuid.uuid4().hex
        self.human_edit_seq = 0
        self._last_human_edit.clear()
        self._looked.clear()
        self.scene_update_seq = 0
        self._coarse = {"seq": 0, "why": ""}

    def track_human_edits(self, depsgraph: Any) -> None:
        """A depsgraph update outside an agent turn is hers. What changed is read from each update's flags, never
        from presence in the list: an update also names what only depends on the change."""
        self.scene_update_seq += 1
        if self.agent_turn:
            return
        changed = [u.id.name for u in depsgraph.updates
                   if u.id.id_type == "OBJECT" and (u.is_updated_transform or u.is_updated_geometry or u.is_updated_shading)]
        if not changed:
            return
        self.human_edit_seq += 1
        for name in changed:
            self._last_human_edit[name] = self.human_edit_seq
        if len(changed) >= 2 and len(changed) == len(self.bpy.data.objects):
            self._coarse = {"seq": self.human_edit_seq, "why": "all objects flagged"}  # an add or a link does this

    def note_undo_redo(self) -> None:
        """An undo or redo cannot be narrowed to objects from its updates, so it moves the session counter only."""
        self.human_edit_seq += 1
        self._coarse = {"seq": self.human_edit_seq, "why": "undo or redo flags all objects"}

    def last_human_edit_seq(self, name: str) -> int:
        return self._last_human_edit.get(name, 0)

    def edit_selection(self) -> list[dict[str, Any]]:
        """Her selection in every object in Edit Mode, read live from the edit mesh without leaving the mode."""
        editing = [obj for obj in self.bpy.data.objects if getattr(obj, "mode", "OBJECT") == "EDIT"]
        entries: list[dict[str, Any]] = []
        if not editing:
            return entries
        import bmesh  # exists only inside Blender; nothing is imported when no object is being edited
        for obj in editing:
            if obj.type != "MESH":
                entries.append({"name": obj.name, "type": obj.type, "unsupported": True})
                continue
            mesh = bmesh.from_edit_mesh(obj.data)
            entry: dict[str, Any] = {"name": obj.name, "type": obj.type}
            # The totals are the mesh's own counts; the scan stops at the cap or when every selected one is found.
            for key, elements, total in (("vertices", mesh.verts, obj.data.total_vert_sel),
                                         ("edges", mesh.edges, obj.data.total_edge_sel),
                                         ("faces", mesh.faces, obj.data.total_face_sel)):
                chosen: list[int] = []
                want = min(total, EDIT_SELECTION_CAP)
                if want:
                    for index, element in enumerate(elements):
                        if element.select:
                            chosen.append(index)
                            if len(chosen) == want:
                                break
                entry[key] = chosen
                entry[key + "Total"] = total
            entries.append(entry)
        return entries

    def _viewport(self) -> tuple[Any, Any, Any]:
        """The window, area and WINDOW region of the largest 3D view: the only pixels look may read."""
        best = None
        for window in self.bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.type == "VIEW_3D" and (best is None or area.width * area.height > best[1].width * best[1].height):
                    best = (window, area)
        region = next((r for r in best[1].regions if r.type == "WINDOW"), None) if best else None
        if region is None:
            raise sa.ActionRefused("No 3D viewport is open to look at.")
        return best[0], best[1], region

    def _look(self, context: Any, command: dict[str, Any]) -> dict[str, Any]:
        """Capture her 3D view to <output_dir>/look/<commandId>.png. screenshot_area reads Blender's own framebuffer
        for the area it is overridden to, so the desktop and other applications are never in the picture; a menu or
        popup Blender draws over the view is, as she sees it."""
        name = f"{LOOK_DIR}/{command['commandId']}.png"
        path = sa.resolve_inside(self.output_dir, name, "output", new_file=True)
        window, area, region = self._viewport()
        path.parent.mkdir(parents=True, exist_ok=True)
        if sa.resolve_inside(self.output_dir, name, "output", new_file=True) != path:
            raise sa.ActionRefused("Output path changed while it was being checked.")
        source = "region" if self._windows_drawn() else "offscreen"
        if source == "region":
            with self.bpy.context.temp_override(window=window, area=area, region=region):
                result = self.bpy.ops.screen.screenshot_area("EXEC_DEFAULT", False, filepath=str(path))
            if "FINISHED" not in result or not path.is_file():
                raise sa.ActionRefused("Blender did not write the capture.")
        else:  # a minimised window stops redrawing, so its framebuffer is a stale frame: draw the view itself
            try:
                width, height, rgba = self._render_view_offscreen(window, area, region)
                path.write_bytes(_png_bytes(width, height, rgba))
            except Exception:
                path.unlink(missing_ok=True)
                raise sa.ActionRefused("Blender is not drawing its window and the view could not be rendered offscreen.") from None
        self._prune_looks(path.parent)
        requested_by = command["requestedBy"]
        since = self._looked.get(requested_by, 0)
        self._looked[requested_by] = self.human_edit_seq
        coarse = self._coarse["seq"] > since
        receipt = self._receipt(command, "accepted", f"Captured the 3D view to {LOOK_DIR}/{path.name}.", "")
        receipt.update({
            "lookPath": str(path),
            "captureSource": source,
            "sceneUpdateSeq": self.scene_update_seq,
            "sessionId": self.session_id,
            "humanEditSeq": self.human_edit_seq,
            "humanEditsSinceLook": self.human_edit_seq - since,
            "editedSinceLook": sorted(n for n, seq in self._last_human_edit.items() if seq > since),
            "editedSinceLookCoarse": coarse,
            "editedSinceLookNote": (f"Coarse: {self._coarse['why']}; editedSinceLook may name objects she did not touch."
                                    if coarse else ""),
            "editSelection": self.edit_selection(),
        })
        self._wrote = False
        return receipt

    def _windows_drawn(self) -> bool:
        """False when every Blender window of this process is minimised, so none is redrawing. Only Windows can
        say; elsewhere a window is taken as drawn."""
        if sys.platform != "win32":
            return True
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        iconic: list[bool] = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def visit(hwnd, _lparam):
            owner = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            name = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, name, 64)
            if owner.value == os.getpid() and name.value == "GHOST_WindowClass" and user32.IsWindowVisible(hwnd):
                iconic.append(bool(user32.IsIconic(hwnd)))
            return True

        user32.EnumWindows(visit, 0)
        return not iconic or not all(iconic)

    def _render_view_offscreen(self, window: Any, area: Any, region: Any) -> tuple[int, int, bytes]:
        """The 3D view's own viewpoint drawn into an offscreen buffer of the region's size: RGBA bytes, bottom row
        first. Overlays and popups are not drawn."""
        import gpu  # only inside Blender
        space = area.spaces.active
        rv3d = space.region_3d
        width, height = region.width, region.height
        context = self.bpy.context
        offscreen = gpu.types.GPUOffScreen(width, height)
        try:
            offscreen.draw_view3d(context.scene, context.view_layer, space, region, rv3d.view_matrix,
                                  rv3d.window_matrix, do_color_management=True)
            with offscreen.bind():
                buffer = gpu.state.active_framebuffer_get().read_color(0, 0, width, height, 4, 0, "UBYTE")
            return width, height, bytes(buffer)
        finally:
            offscreen.free()

    @staticmethod
    def _prune_looks(directory: Path) -> None:
        """Keep the newest LOOK_KEPT captures: plain .png files directly in the look directory, nothing else."""
        found = []
        with os.scandir(directory) as entries:
            for entry in entries:
                if entry.name.lower().endswith(".png") and entry.is_file(follow_symlinks=False):
                    found.append((entry.stat(follow_symlinks=False).st_mtime_ns, entry.name, entry.path))
        for _mtime, _name, old in sorted(found)[:-LOOK_KEPT]:
            os.unlink(old)

    def _resolve_object(self, command: dict[str, Any]) -> Any:
        name = command.get("targetObjectName")
        return self.bpy.data.objects.get(name) if name else None

    def _scene_snapshot(self, scene: Any) -> dict[str, Any]:
        return {
            "name": scene.name,
            "frameCurrent": scene.frame_current,
            "frameStart": scene.frame_start,
            "frameEnd": scene.frame_end,
            "cameraName": scene.camera.name if scene.camera else "",
            "renderEngine": scene.render.engine,
            "collectionName": scene.collection.name if scene.collection else "",
        }

    def _object_snapshot(self, obj: Any, scan: Any = None) -> dict[str, Any]:
        data = obj.data if hasattr(obj, "data") else None
        return {
            "name": obj.name,
            "type": obj.type,
            "dataName": data.name if data else "",
            "libraryPath": obj.library.filepath if obj.library else "",
            "location": _to_list(obj.location),
            "rotationEuler": _to_list(obj.rotation_euler),
            "scale": _to_list(obj.scale),
            "visible": bool(obj.visible_get()),
            "selected": bool(obj.select_get()),
            "lastHumanEditSeq": self.last_human_edit_seq(obj.name),
            "parentName": obj.parent.name if obj.parent else "",
            "collections": [collection.name for collection in obj.users_collection],
            "materials": [slot.material.name for slot in obj.material_slots if slot.material],
            "modifiers": [self._modifier_snapshot(modifier) for modifier in obj.modifiers],
            "constraints": [constraint.name for constraint in obj.constraints],
            "camera": self._camera_snapshot(data) if obj.type == "CAMERA" and data else None,
            "mesh": self._mesh_snapshot(data) if obj.type == "MESH" and data else None,
            "evaluated": self._evaluated_snapshot(obj, scan),
            "customProperties": self._custom_properties(obj.items()),
        }

    def _camera_snapshot(self, camera: Any) -> dict[str, Any]:
        return {
            "lensMillimeters": float(camera.lens),
            "fieldOfViewDegrees": math.degrees(float(camera.angle)),
            "clipStart": float(camera.clip_start),
            "clipEnd": float(camera.clip_end),
            "type": camera.type,
        }

    def _mesh_snapshot(self, mesh: Any) -> dict[str, Any]:
        return {
            "vertexCount": len(mesh.vertices),
            "edgeCount": len(mesh.edges),
            "polygonCount": len(mesh.polygons),
            "uvLayerCount": len(mesh.uv_layers),
            "shapeKeyCount": len(mesh.shape_keys.key_blocks) if mesh.shape_keys else 0,
        }

    def _instance_scan(self) -> Any:
        """One pass over the depsgraph's instances: per original parent object, the count, the first locations
        and the running bounds (world space). Nothing is kept per instance beyond the cap."""
        depsgraph = self.bpy.context.evaluated_depsgraph_get()
        depsgraph.update()
        found: dict[str, dict[str, Any]] = {}
        visited = 0
        complete = True
        for item in depsgraph.object_instances:
            visited += 1
            if visited > EVALUATED_INSTANCE_SCAN_LIMIT:
                complete = False
                break
            if not item.is_instance or item.parent is None:
                continue
            entry = found.setdefault(item.parent.original.name, {"count": 0, "first": [], "min": None, "max": None})
            point = tuple(float(c) for c in item.matrix_world.translation)
            entry["count"] += 1
            if len(entry["first"]) < EVALUATED_POSITION_CAP:
                entry["first"].append([round(c, 5) for c in point])
            entry["min"] = list(point) if entry["min"] is None else [min(a, b) for a, b in zip(entry["min"], point)]
            entry["max"] = list(point) if entry["max"] is None else [max(a, b) for a, b in zip(entry["max"], point)]
        return depsgraph, found, complete

    def _evaluated_snapshot(self, obj: Any, scan: Any) -> dict[str, Any] | None:
        """What the modifier stack produced, for mesh objects that have one. Vertex positions and their bounds
        are in the object's local space; instance locations and their bounds are world space. A Geometry Nodes
        object's own mesh is empty, so the base mesh counts say nothing about it. Above EVALUATED_VERTEX_LIMIT
        vertices only the counts are read, and any non-finite coordinate drops the positions and sets nonFinite."""
        if obj.type != "MESH" or not len(obj.modifiers) or scan is None:
            return None
        depsgraph, found, complete = scan
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            count = len(mesh.vertices)
            result = {"vertexCount": count, "edgeCount": len(mesh.edges), "polygonCount": len(mesh.polygons)}
            coords = array("f", bytes(12 * count)) if 0 < count <= EVALUATED_VERTEX_LIMIT else None
            if coords is not None:
                mesh.vertices.foreach_get("co", coords)
        finally:
            evaluated.to_mesh_clear()
        entry = found.get(obj.name)
        reached = entry is not None
        entry = entry or {"count": 0, "first": [], "min": [], "max": []}
        finite = all(math.isfinite(c) for c in coords) if coords is not None else True
        finite = finite and all(math.isfinite(c) for c in (entry["min"] or []) + (entry["max"] or []) + [c for p in entry["first"] for c in p])
        points = [coords[i:i + 3] for i in range(0, 3 * count, 3)] if coords is not None else []
        result.update({
            # An object the stopped scan never reached has an unknown count, not zero.
            "instanceCount": entry["count"] if complete or reached else None,
            "instancesComplete": complete,
            "positionsSkipped": count > EVALUATED_VERTEX_LIMIT,
            "nonFinite": not finite,
            "vertexBoundsMin": [min(p[a] for p in points) for a in range(3)] if points and finite else [],
            "vertexBoundsMax": [max(p[a] for p in points) for a in range(3)] if points and finite else [],
            "vertexLocations": [[round(c, 5) for c in p] for p in points[:EVALUATED_POSITION_CAP]] if finite else [],
            "instanceBoundsMin": entry["min"] if finite and entry["min"] else [],
            "instanceBoundsMax": entry["max"] if finite and entry["max"] else [],
            "instanceLocations": entry["first"] if finite else [],
            "truncated": count > EVALUATED_POSITION_CAP or entry["count"] > EVALUATED_POSITION_CAP,
        })
        return result

    def _modifier_snapshot(self, modifier: Any) -> dict[str, Any]:
        return {
            "name": modifier.name,
            "type": modifier.type,
            "showViewport": modifier.show_viewport,
            "showRender": modifier.show_render,
        }

    def _material_snapshot(self, material: Any) -> dict[str, Any]:
        return {
            "name": material.name,
            "useNodes": material.use_nodes,
            "diffuseColor": _to_list(material.diffuse_color),
            "libraryPath": material.library.filepath if material.library else "",
        }

    def _collection_snapshot(self, collection: Any) -> dict[str, Any]:
        return {
            "name": collection.name,
            "objectNames": [obj.name for obj in collection.objects],
            "childCollectionNames": [child.name for child in collection.children],
        }

    def _custom_properties(self, items: Iterable[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            if key.startswith("_"):
                continue
            result[key] = _jsonable(value)
        return result

    def _receipt(self, command: dict[str, Any], status: str, message: str, object_name: str) -> dict[str, Any]:
        return {
            "schema": COMMAND_RECEIPT_SCHEMA,
            "commandId": command["commandId"] if _valid_command_id(command.get("commandId")) else uuid.uuid4().hex,
            "action": command.get("action", ""),
            "status": status,
            "message": message,
            "objectName": object_name,
            "requestedBy": command["requestedBy"] if isinstance(command.get("requestedBy"), str) else "",
            "note": command["note"][:NOTE_LIMIT] if isinstance(command.get("note"), str) else "",
            "undoLabel": "",
            "lookPath": "",
            "hostResult": "",
            "observedAt": _now(),
        }

    def _open_node(self, cache_path: str, cultlib_py_src: str) -> tuple[Any, dict[str, Any]]:
        path = self.resolve_cache_path(cache_path)
        source = str(Path(cultlib_py_src or DEFAULT_CULTLIB_PY_SRC))
        runtime_id = PROVIDER_ID
        node_key = (path, source, runtime_id)
        if self._node is not None and self._documents is not None and self._node_key == node_key:
            self._node.database.pull()
            return self._node, self._documents

        cultmesh, cultcache = _load_cultmesh(cultlib_py_src)
        documents = bridge_documents(cultcache)
        node = cultmesh.CultMesh.start_node(path, runtime_id=runtime_id)
        for document in documents.values():
            node.database.register_document(document)
        node.database.pull()

        self._node_key = node_key
        self._node = node
        self._documents = documents
        return node, documents

    def _write_debug_document(self, debug_mirror_root: str, relative_path: str, document: dict[str, Any]) -> None:
        path = Path(self.resolve_debug_mirror_root(debug_mirror_root)) / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as handle:
            json.dump(document, handle, indent=2, sort_keys=True)

    def _put_sync_var(
        self,
        node: Any,
        documents: dict[str, Any],
        session_id: str,
        binding_id: str,
        kind: str,
        display_name: str,
        unity_property_path: str,
        blender_property_path: str,
        authority: str,
        enabled: bool,
        interpolation: str,
        updated_at: str,
    ) -> None:
        sync_var_id = _stable_id("var", session_id, binding_id, kind)
        node.database.put(documents["sync_var"], f"sync/vars/{sync_var_id}", {
            "schema": SYNC_VAR_SCHEMA,
            "syncVarId": sync_var_id,
            "sessionId": session_id,
            "bindingId": binding_id,
            "displayName": display_name,
            "kind": kind,
            "unityPropertyPath": unity_property_path,
            "blenderPropertyPath": blender_property_path,
            "authority": authority,
            "enabled": bool(enabled),
            "interpolation": interpolation,
            "updatedAt": updated_at,
        })


def bridge_documents(cultcache: Any) -> dict[str, Any]:
    """The bridge's eight document definitions, under cultcache-py's default (MessagePack) payload codec."""
    return {
        "host_snapshot": cultcache.define_document_type(HOST_SNAPSHOT_SCHEMA),
        "command_intent": cultcache.define_document_type(COMMAND_INTENT_SCHEMA),
        "command_receipt": cultcache.define_document_type(COMMAND_RECEIPT_SCHEMA),
        "sync_session": cultcache.define_document_type(SYNC_SESSION_SCHEMA),
        "sync_object_binding": cultcache.define_document_type(SYNC_OBJECT_BINDING_SCHEMA),
        "sync_var": cultcache.define_document_type(SYNC_VAR_SCHEMA),
        "sync_timeline_binding": cultcache.define_document_type(SYNC_TIMELINE_BINDING_SCHEMA),
        "sync_receipt": cultcache.define_document_type(SYNC_RECEIPT_SCHEMA),
    }


def convert_store(source: str, destination: str, cultlib_py_src: str = "") -> int:
    """Write the records of a bridge store to a new MessagePack file and return the count converted.
    JSON payloads (the old default) are converted; MessagePack payloads, such as records the new daemon already
    appended to the old store, are carried through. The destination must not exist and the source is never written:
    stop every writer, convert, then swap the files."""
    _cultmesh, cultcache = _load_cultmesh(cultlib_py_src)
    json_codec, msgpack_codec = cultcache.JSON_PAYLOAD_CODEC, cultcache.MESSAGEPACK_PAYLOAD_CODEC

    def decode_either(payload: bytes) -> Any:
        # A JSON object or array never starts like a MessagePack map or array, so a payload JSON refuses is MessagePack.
        try:
            return json_codec.decode(payload)
        except Exception:
            return msgpack_codec.decode(payload)

    either = cultcache.PayloadCodec("JSON or MessagePack", json_codec.encode, decode_either)
    return cultcache.convert(
        cultcache.SingleFileMessagePackBackingStore(source), destination, bridge_documents(cultcache).values(),
        source_codec=either)


def _load_cultmesh(cultlib_py_src: str) -> tuple[Any, Any]:
    packages = Path(cultlib_py_src or DEFAULT_CULTLIB_PY_SRC)
    for name in CULTLIB_PY_PACKAGES:
        source = packages / name / "src"
        if source.exists():
            source_text = str(source)
            if source_text not in sys.path:
                sys.path.insert(0, source_text)
    try:
        import cultmesh_py  # type: ignore
        import cultcache_py  # type: ignore
    except ModuleNotFoundError as exc:
        own = {name.replace("-", "_") for name in CULTLIB_PY_PACKAGES}
        if exc.name in own:
            raise RuntimeError(
                "Brokkr Blender target requires CultLib's Python packages. Set CultLib Python Source "
                "to the CultLib packages directory or install cultcache-py, cultnet-py and cultmesh-py into Blender's Python."
            ) from exc
        raise RuntimeError(
            f"A CultLib Python package needs the module {exc.name!r}, which Blender's Python does not have. "
            "Install the add-on as an extension (it bundles msgpack) or install that module into Blender's Python."
        ) from exc
    if not hasattr(cultcache_py, "convert"):
        raise RuntimeError(
            "Brokkr Blender target requires CultLib's cultcache-py with the MessagePack payload default "
            "(CultLib main after the py-msgpack-default merge); the cultcache-py found here predates it. "
            "Update the CultLib checkout named by CultLib Python Source.")
    return cultmesh_py, cultcache_py


GL_PROBE_SCRIPT = Path(__file__).with_name("gl_probe.py")  # runs inside the child Blender


def _try_lock(fd: int) -> bool:
    """Take an exclusive lock on the file, without waiting; the OS drops it when the holder dies."""
    try:
        if os.name == "nt":
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _stage_lock_path(stage: Path) -> Path:
    return stage.with_name(stage.name + STAGE_LOCK_SUFFIX)


def _open_stage(parent: Path) -> tuple[Path, int]:
    """A fresh staging folder in parent, guarded by a lock file beside it that this export holds until it
    closes the descriptor or dies. The lock file is created and locked first and the folder second, so
    every stage on disk is either locked-live or sweepable: a kill at any step leaves a lock file a sweep
    can take, never a folder no sweep can see."""
    while True:
        stage = parent / (EXPORT_STAGE_PREFIX + uuid.uuid4().hex[:16])
        try:
            fd = os.open(_stage_lock_path(stage), os.O_RDWR | os.O_CREAT | os.O_EXCL)
        except FileExistsError:
            continue
        break
    try:
        for attempt in range(5):  # a sweep may hold a fresh lock file for an instant
            if _try_lock(fd):
                break
            time.sleep(0.02 * (attempt + 1))
        else:
            raise OSError(f"could not lock staging folder {stage}")
        stage.mkdir()
    except BaseException:
        os.close(fd)
        _unlink_quietly(_stage_lock_path(stage))
        raise
    return stage, fd


def _close_stage(stage: Path, fd: int) -> None:
    """End a finished stage: remove the folder while the lock is held, then the lock file."""
    shutil.rmtree(stage, ignore_errors=True)
    os.close(fd)
    _unlink_quietly(_stage_lock_path(stage))


def _unlink_quietly(path: Path) -> None:
    """Remove a lock file; where the OS refuses (Windows, a sweeper holds it) the next sweep removes it."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _sweep_stale_stages(top: Path) -> None:
    """Remove every staging folder under top whose lock can be taken: its export is over or its Blender
    died. A held lock (an export running now, in any process) leaves the stage alone. A lock file with
    no folder is a stage killed before its folder existed. A folder with no sibling lock file is the
    older layout, locked by a file inside it, or never locked at all."""
    for root, dirs, files in os.walk(top):
        for name in [d for d in dirs if d.startswith(EXPORT_STAGE_PREFIX)]:
            dirs.remove(name)
            stage = Path(root) / name
            if not _stage_lock_path(stage).exists():
                _sweep_stage(stage, stage / LEGACY_STAGE_LOCK)
        for name in files:
            if name.startswith(EXPORT_STAGE_PREFIX) and name.endswith(STAGE_LOCK_SUFFIX):
                stage = Path(root) / name[:-len(STAGE_LOCK_SUFFIX)]
                _sweep_stage(stage, Path(root) / name)


def _sweep_stage(stage: Path, lock_path: Path) -> None:
    try:
        fd = os.open(lock_path, os.O_RDWR)
    except FileNotFoundError:
        fd = None  # no lock was ever made for this folder: nothing can hold it
    except OSError:
        return
    try:
        if fd is not None and not _try_lock(fd):
            return
        journal = stage / STAGE_JOURNAL
        if journal.is_file():  # a failed rollback's leftovers in the target
            for line in journal.read_text(encoding="utf-8").splitlines():
                relative = Path(line)
                if not line or relative.is_absolute() or ".." in relative.parts:
                    continue
                target = stage.parent / relative
                if target.is_file() and not target.is_symlink():
                    target.unlink(missing_ok=True)
                    for folder in target.parents:
                        if folder == stage.parent:
                            break
                        try:
                            folder.rmdir()
                        except OSError:
                            break
    finally:
        if fd is not None:
            os.close(fd)
    shutil.rmtree(stage, ignore_errors=True)
    if lock_path.parent != stage:
        _unlink_quietly(lock_path)


def _kill_tree(process: "subprocess.Popen[str]") -> None:
    """Kill process and everything it started, so none keeps its output pipe open."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True, check=False)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            pass
    process.kill()


_GL_PROBES: dict[tuple[str, str], str | None] = {}


def gl_render_failure(binary: str, engine: str) -> str | None:
    """Why a headless render with this engine would not survive on this host, or None when it does.

    Renders one pixel in a child process of the same Blender binary: the render aborts the process
    it runs in, so only a child can find out. A definite outcome (it rendered, or it exited without
    finishing) is cached per binary and engine for the life of the process; a hang, an unstartable
    binary or an unknown binary is reported but not cached, so the next render probes again."""
    if not binary or not os.path.isfile(binary):
        return "the Blender binary is unknown, so rendering could not be probed"
    if (binary, engine) in _GL_PROBES:
        return _GL_PROBES[(binary, engine)]
    command = [binary, "--background", "--factory-startup", "--python-exit-code", "1",
               "--python", str(GL_PROBE_SCRIPT), "--", engine]
    group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    try:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **group)
    except OSError as exc:
        return f"the one-pixel test render could not start: {exc}"
    try:
        stdout, _ = process.communicate(timeout=GL_PROBE_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        _kill_tree(process)
        try:
            process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            pass
        return f"a one-pixel test render did not finish in {GL_PROBE_TIMEOUT_SECONDS} s"
    if process.returncode == 0 and "BROKKR_GL_PROBE_OK" in stdout:
        outcome = None
    else:
        outcome = f"a one-pixel test render exited with status {process.returncode}"
    _GL_PROBES[(binary, engine)] = outcome
    return outcome


gl_render_failure.cache_clear = _GL_PROBES.clear


def _parse_time(value: Any) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _png_bytes(width: int, height: int, rgba: bytes) -> bytes:
    """An 8-bit RGBA PNG of bottom-row-first pixels, written top row first."""
    stride = width * 4
    rows = b"".join(b"\x00" + rgba[y * stride:(y + 1) * stride] for y in range(height - 1, -1, -1))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 1)) + chunk(b"IEND", b""))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_list(value: Any) -> list[float]:
    return [float(item) for item in value]


def _valid_command_id(value: Any) -> bool:
    return isinstance(value, str) and COMMAND_ID_SHAPE.fullmatch(value) is not None


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        if isinstance(value, float) and not math.isfinite(value):
            return None
        return value
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return str(value)


def _sync_session(session_id: str, display_name: str, updated_at: str) -> dict[str, Any]:
    return {
        "schema": SYNC_SESSION_SCHEMA,
        "sessionId": session_id,
        "displayName": display_name or "Brokkr Editor Sync",
        "owner": "brokkr.creative_tool_broker",
        "unityProviderId": "brokkr.unity_editor",
        "blenderProviderId": PROVIDER_ID,
        "mode": "manual",
        "enabled": True,
        "createdAt": updated_at,
        "updatedAt": updated_at,
    }


def kit_owned(property_name: str) -> bool:
    """A custom property brokkr_kitbash owns: no bridge action writes one from outside input."""
    return property_name.startswith(KIT_RESERVED)


def _unity_custom_property_path(component_type: str, property_path: str) -> str:
    property_path = (property_path or "value").strip()
    component_type = (component_type or "").strip()
    if not component_type:
        return property_path
    return f"{component_type}::{property_path}"


def _blender_custom_property_path(property_path: str) -> str:
    property_path = (property_path or "value").strip()
    if property_path.startswith("customProperties."):
        return property_path
    return f"customProperties.{property_path}"


def _stable_id(*parts: str) -> str:
    return ":".join(str(part or "").replace(" ", "_").replace("/", "_").replace("\\", "_") for part in parts)


def _active_action_name(context: Any) -> str:
    obj = context.active_object
    if obj is not None and obj.animation_data and obj.animation_data.action:
        return obj.animation_data.action.name
    return ""
