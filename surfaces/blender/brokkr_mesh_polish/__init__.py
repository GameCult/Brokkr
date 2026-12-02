"""Mesh polish for generated meshes (Tripo and other image-to-3D output): measure, repair, orient, undo baked
lighting, scrub baked markings, cut a fused skin into articulated parts.

A host add-on for Brokkr: it imports nothing from Brokkr, and brokkr_actions.json beside this file lists the
operators agents may run (docs/mesh-polish.md). The arithmetic is core.py (numpy, tested without Blender);
this file is the bpy around it. Every operator writes a JSON report to WindowManager.brokkr_mesh_polish_result.
"""
bl_info = {"name": "Brokkr Mesh Polish", "author": "GameCult", "version": (0, 1, 0), "blender": (4, 2, 0),
           "category": "Mesh", "description": "Measure and polish generated meshes; agent-callable through Brokkr."}

import json
import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from . import core

RESULT = "brokkr_mesh_polish_result"
CAP_MATERIAL = "Polish Cap"
CAP_COLOUR = (0.02, 0.02, 0.025, 1.0)


class Refused(Exception):
    """The request cannot run on this scene; the message is the receipt."""


def mesh_object(name: str):
    obj = bpy.data.objects.get(name)
    if obj is None or obj.type != "MESH":
        raise Refused(f"No mesh object named {name!r}.")
    if not obj.users_collection:
        raise Refused(f"{name!r} is in no collection (a deleted object something still points to); nothing changed.")
    return obj


def mesh_objects(name: str) -> list:
    if name:
        return [mesh_object(name)]
    found = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not found:
        raise Refused("The scene has no mesh objects.")
    return found


def arrays(obj) -> dict:
    """World-space triangle arrays of a mesh object: V, T, UV (per corner, or None), CN (per corner, the
    normals the mesh is shaded with: its custom normals when it has them), N (per vertex, the mean of its
    corners' CN) and polygon (the polygon each triangle came from). The normals never come from the winding
    alone when the mesh carries custom normals, so a shell wound inside out still reads as it is drawn."""
    mesh = obj.data
    mesh.calc_loop_triangles()
    count = len(mesh.loop_triangles)
    V = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", V)
    corner = np.empty(len(mesh.loops) * 3, dtype=np.float32)
    mesh.corner_normals.foreach_get("vector", corner)
    T = np.empty(count * 3, dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", T)
    L = np.empty(count * 3, dtype=np.int32)
    mesh.loop_triangles.foreach_get("loops", L)
    P = np.empty(count, dtype=np.int32)
    mesh.loop_triangles.foreach_get("polygon_index", P)
    world = np.array(obj.matrix_world, dtype=np.float64)
    V = V.reshape(-1, 3).astype(np.float64) @ world[:3, :3].T + world[:3, 3]
    corner = corner.reshape(-1, 3).astype(np.float64) @ np.linalg.inv(world[:3, :3])
    corner /= np.maximum(np.linalg.norm(corner, axis=1, keepdims=True), 1e-30)
    CN = corner[L.reshape(-1, 3)]
    N = np.zeros((len(V), 3))
    np.add.at(N, T.reshape(-1), CN.reshape(-1, 3))
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-30)
    UV = None
    if mesh.uv_layers.active is not None:
        flat = np.empty(len(mesh.loops) * 2, dtype=np.float32)
        mesh.uv_layers.active.uv.foreach_get("vector", flat)
        UV = flat.reshape(-1, 2).astype(np.float64)[L.reshape(-1, 3)]
    return {"V": V, "T": T.reshape(-1, 3).astype(np.int64), "UV": UV, "N": N, "CN": CN, "polygon": P}


def merged(objects: list) -> dict:
    """The arrays of several objects as one mesh (vertex indices offset)."""
    parts = [arrays(o) for o in objects]
    offsets = np.cumsum([0] + [len(p["V"]) for p in parts[:-1]])
    uv = None if any(p["UV"] is None for p in parts) else np.concatenate([p["UV"] for p in parts])
    return {"V": np.concatenate([p["V"] for p in parts]), "N": np.concatenate([p["N"] for p in parts]),
            "CN": np.concatenate([p["CN"] for p in parts]),
            "T": np.concatenate([p["T"] + o for p, o in zip(parts, offsets)]), "UV": uv}


def base_color_nodes(obj) -> list:
    """Image Texture nodes feeding a Principled BSDF Base Color in the object's materials, nearest first."""
    found = []
    for slot in obj.material_slots:
        material = slot.material
        if material is None or material.node_tree is None:
            continue
        for node in material.node_tree.nodes:
            if node.type != "BSDF_PRINCIPLED":
                continue
            queue = [link.from_node for link in node.inputs["Base Color"].links]
            seen = set()
            while queue:
                upstream = queue.pop(0)
                if upstream.name in seen:
                    continue
                seen.add(upstream.name)
                if upstream.type == "TEX_IMAGE" and upstream.image is not None:
                    found.append(upstream)
                    break
                queue.extend(link.from_node for socket in upstream.inputs for link in socket.links)
    return found


def base_color_image(obj):
    nodes = base_color_nodes(obj)
    if not nodes:
        raise Refused(f"Object {obj.name!r} has no image texture on a Principled Base Color.")
    return nodes[0].image


def image_users(image) -> list:
    return [o for o in bpy.context.scene.objects
            if o.type == "MESH" and any(n.image == image for n in base_color_nodes(o))]


def read_pixels(image) -> np.ndarray:
    """(h, w, 4) float32, row 0 at v = 0, in the image's stored values (sRGB-encoded for an sRGB image)."""
    width, height = image.size
    if width == 0 or height == 0:
        raise Refused(f"Image {image.name!r} has no pixels.")
    flat = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(flat)
    return flat.reshape(height, width, 4)


def replace_image(old, pixels: np.ndarray, suffix: str):
    """A new packed image holding pixels, swapped in for old on every image texture node that used it. Nothing
    is written to disk: the image lives in the .blend and in any glTF exported from it."""
    height, width = pixels.shape[:2]
    stem = old.name.rsplit(".", 1)[0] if old.name.lower().endswith((".jpg", ".jpeg", ".png")) else old.name
    ours = old.get("brokkr_mesh_polish", False)
    name = old.name if ours and old.name.endswith("." + suffix) else f"{stem}.{suffix}"
    image = bpy.data.images.new(name, width, height, alpha=False)
    image["brokkr_mesh_polish"] = True
    image.colorspace_settings.name = old.colorspace_settings.name
    image.pixels.foreach_set(np.ascontiguousarray(pixels, dtype=np.float32).reshape(-1))
    image.pack()
    for material in bpy.data.materials:
        if material.node_tree is not None:
            for node in material.node_tree.nodes:
                if node.type == "TEX_IMAGE" and node.image == old:
                    node.image = image
    if ours and old.users == 0:  # an intermediate this add-on made: a chain of edits keeps one image, not one per step
        bpy.data.images.remove(old)
        image.name = name
    return image


def ambient_occlusion(V: np.ndarray, T: np.ndarray, N: np.ndarray, rays: int, reach: float, seed: int = 0) -> np.ndarray:
    """Open-sky share (0..1) at each vertex: cosine-weighted rays from just above it, against the mesh itself."""
    tree = BVHTree.FromPolygons([tuple(v) for v in V], [tuple(int(i) for i in t) for t in T])
    rng = np.random.default_rng(seed)
    u, phi = rng.random(rays), rng.random(rays) * 2 * math.pi
    local = np.stack([np.sqrt(u) * np.cos(phi), np.sqrt(u) * np.sin(phi), np.sqrt(1 - u)], axis=1)
    helper = np.where(np.abs(N[:, [0]]) < 0.9, [[1.0, 0.0, 0.0]], [[0.0, 1.0, 0.0]])
    tangent = np.cross(N, helper)
    tangent /= np.maximum(np.linalg.norm(tangent, axis=1, keepdims=True), 1e-30)
    bitangent = np.cross(N, tangent)
    open_sky = np.empty(len(V))
    offset = reach * 1e-3
    for i in range(len(V)):
        directions = local[:, [0]] * tangent[i] + local[:, [1]] * bitangent[i] + local[:, [2]] * N[i]
        origin = Vector(V[i] + N[i] * offset)
        hits = sum(1 for d in directions if tree.ray_cast(origin, Vector(d), reach)[0] is not None)
        open_sky[i] = 1.0 - hits / rays
    return open_sky


def resample(pixels: np.ndarray, size: int) -> np.ndarray:
    """pixels (h,w,c) at size x size: block mean when the sides divide evenly, nearest texel otherwise."""
    h, w = pixels.shape[:2]
    if h == size and w == size:
        return pixels
    if h % size == 0 and w % size == 0:
        return pixels.reshape(size, h // size, size, w // size, -1).mean(axis=(1, 3))
    rows = np.minimum(((np.arange(size) + 0.5) * h / size).astype(int), h - 1)
    cols = np.minimum(((np.arange(size) + 0.5) * w / size).astype(int), w - 1)
    return pixels[rows][:, cols]


def upsample(field: np.ndarray, height: int, width: int) -> np.ndarray:
    """A (s,s) field bilinearly resampled to (height, width), texel centres aligned."""
    s = field.shape[0]
    y = np.clip((np.arange(height) + 0.5) * s / height - 0.5, 0, s - 1)
    x = np.clip((np.arange(width) + 0.5) * s / width - 0.5, 0, s - 1)
    y0, x0 = np.floor(y).astype(int), np.floor(x).astype(int)
    y1, x1 = np.minimum(y0 + 1, s - 1), np.minimum(x0 + 1, s - 1)
    fy, fx = (y - y0)[:, None].astype(np.float32), (x - x0)[None, :].astype(np.float32)
    top = field[y0][:, x0] * (1 - fx) + field[y0][:, x1] * fx
    bottom = field[y1][:, x0] * (1 - fx) + field[y1][:, x1] * fx
    return top * (1 - fy) + bottom * fy


def pin_uvs(bm, faces) -> None:
    """Give each new face (a filled hole, a cap) one UV point, taken from an old face beside it, so it shows
    that texel's colour and takes no area of the texture: a face made by filling has no place in the UV map,
    and corners copied from several islands would smear the atlas across it and overlap everything. The fill
    also copies its neighbours' stashed shading normals onto the new corners; those are cleared, so the new
    face is shaded by its own direction."""
    kept = bm.loops.layers.float_vector.get(KEPT_NORMAL)
    if kept is not None:
        for face in faces:
            for loop in face.loops:
                loop[kept] = (0.0, 0.0, 0.0)
    layer = bm.loops.layers.uv.active
    if layer is None:
        return
    fresh = set(faces)
    for face in faces:
        anchor = None
        for loop in face.loops:
            for other in loop.vert.link_loops:
                if other.face not in fresh:
                    anchor = other[layer].uv.copy()
                    break
            if anchor is not None:
                break
        if anchor is None:
            anchor = face.loops[0][layer].uv.copy()
        for loop in face.loops:
            loop[layer].uv = anchor


KEPT_NORMAL = "polish_kept_normal"


def stash_normals(mesh, bm) -> bool:
    """Copy the mesh's custom shading normals onto the bmesh's face corners, as plain vectors, so they survive
    edits. Blender stores a custom normal against the automatic normal of its corner; welding or cutting
    changes the automatic normals, and the stored ones would then be read as different directions."""
    if "custom_normal" not in mesh.attributes:
        return False
    flat = np.empty(len(mesh.loops) * 3, dtype=np.float32)
    mesh.corner_normals.foreach_get("vector", flat)
    normals = flat.reshape(-1, 3)
    layer = bm.loops.layers.float_vector.new(KEPT_NORMAL)
    for face in bm.faces:
        for loop in face.loops:
            loop[layer] = normals[loop.index]
    return True


def restore_normals(mesh, keep: bool = True) -> None:
    """Set the stashed vectors back as the mesh's custom normals (a new face's zero vector means automatic),
    or with keep False only drop the stash."""
    attribute = mesh.attributes.get(KEPT_NORMAL)
    if attribute is None:
        return
    flat = np.empty(len(mesh.loops) * 3, dtype=np.float32)
    attribute.data.foreach_get("vector", flat)
    mesh.attributes.remove(attribute)
    if keep:
        stale = mesh.attributes.get("custom_normal")
        if stale is not None:  # else a zero vector would keep the stale value instead of meaning automatic
            mesh.attributes.remove(stale)
        mesh.normals_split_custom_set(flat.reshape(-1, 3).tolist())


def cap_surface():
    """The dark, rough material of cut faces and joints: what shows in the gap when a part swings away."""
    material = bpy.data.materials.get(CAP_MATERIAL)
    if material is None:
        material = bpy.data.materials.new(CAP_MATERIAL)
        material.use_nodes = True
        material.diffuse_color = CAP_COLOUR
        shader = next((n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if shader is not None:
            shader.inputs["Base Color"].default_value = CAP_COLOUR
            shader.inputs["Roughness"].default_value = 0.7
    return material


class PolishOperator(bpy.types.Operator):
    """Runs work(context) and stores its report; a Refused is an ERROR report (a failed receipt through Brokkr)."""
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        try:
            report = self.work(context)
        except Refused as refusal:
            self.report({"ERROR"}, str(refusal))
            return {"CANCELLED"}
        setattr(context.window_manager, RESULT, json.dumps(report, separators=(",", ":")))
        return {"FINISHED"}


class BROKKR_MESH_POLISH_OT_audit(PolishOperator):
    """Measure the meshes: triangles, welded topology (open and non-manifold edges, shells), UV overlap, UV
    islands, texel density, and the size of the base colour texture"""
    bl_idname = "brokkr_mesh_polish.audit"
    bl_label = "Audit Mesh"
    bl_options = {"REGISTER"}
    object_name: bpy.props.StringProperty(name="Object", description="A mesh object; every mesh in the scene when empty")
    raster: bpy.props.IntProperty(name="UV Raster", default=1024, min=64, max=4096)

    def work(self, context):
        report = {}
        for obj in mesh_objects(self.object_name):
            data = arrays(obj)
            nodes = base_color_nodes(obj)
            size = max(nodes[0].image.size) if nodes else 0
            entry = core.audit(data["V"], data["T"], data["UV"], size, raster=self.raster, CN=data["CN"])
            entry["baseColorImage"] = nodes[0].image.name if nodes else ""
            entry["baseColorSize"] = list(nodes[0].image.size) if nodes else [0, 0]
            entry["customNormals"] = "custom_normal" in obj.data.attributes
            report[obj.name] = entry
        return report


class BROKKR_MESH_POLISH_OT_repair(PolishOperator):
    """Weld coincident vertices (UV seams keep their UVs), drop degenerate and loose geometry, drop shells
    below an area share, close small holes; on request rewind faces outward or recompute shading from a sharp angle"""
    bl_idname = "brokkr_mesh_polish.repair"
    bl_label = "Repair Mesh"
    object_name: bpy.props.StringProperty(name="Object")
    weld_fraction: bpy.props.FloatProperty(name="Weld", default=1e-4, min=0.0, max=0.02, precision=6,
                                           description="Weld distance as a share of the bounding diagonal")
    min_shell_area: bpy.props.FloatProperty(name="Min Shell Area", default=0.0, min=0.0, max=0.5, precision=5,
                                            description="Delete shells holding less than this share of the surface; 0 keeps all")
    fill_holes_sides: bpy.props.IntProperty(name="Fill Holes", default=0, min=0, max=1000,
                                            description="Close holes of up to this many edges; 0 leaves holes")
    recalc_normals: bpy.props.BoolProperty(name="Recalculate Normals", default=False,
                                           description="Rewind each shell so Blender judges it to face outward. Off leaves every face's winding as it is. On an open or intersecting shell the judgement can be wrong, and a face it turns is culled by a single-sided material: read windingFlipped in the report")
    sharp_angle: bpy.props.FloatProperty(name="Sharp Angle", default=0.0, min=0.0, max=180.0,
                                         description="Degrees; above 0, generated custom normals are dropped and edges sharper than this shade hard")

    def work(self, context):
        obj = mesh_object(self.object_name)
        mesh = obj.data
        start = arrays(obj)
        before = core.audit(start["V"], start["T"], None, CN=start["CN"])
        bm = bmesh.new()
        bm.from_mesh(mesh)
        stash_normals(mesh, bm)
        diagonal = (Vector(obj.bound_box[6]) - Vector(obj.bound_box[0])).length
        counts = {"vertices": len(bm.verts)}
        faces = len(bm.faces)
        if self.weld_fraction > 0:
            bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=diagonal * self.weld_fraction)
        counts["welded"] = counts.pop("vertices") - len(bm.verts)
        counts["facesCollapsedByWeld"] = faces - len(bm.faces)
        faces = len(bm.faces)
        bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=diagonal * 1e-7)
        counts["degenerateFacesRemoved"] = faces - len(bm.faces)
        loose_edges = [e for e in bm.edges if not e.link_faces]
        bmesh.ops.delete(bm, geom=loose_edges, context="EDGES")
        loose_verts = [v for v in bm.verts if not v.link_edges]
        bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")
        counts["looseEdgesRemoved"], counts["looseVertsRemoved"] = len(loose_edges), len(loose_verts)
        counts["shellsRemoved"] = 0
        if self.min_shell_area > 0:
            bm.verts.index_update()
            pairs = np.array([[e.verts[0].index, e.verts[1].index] for e in bm.edges], dtype=np.int64).reshape(-1, 2)
            labels = core.components(len(bm.verts), pairs)
            face_label = np.array([f.verts[0].index for f in bm.faces], dtype=np.int64)
            face_label = labels[face_label] if len(face_label) else face_label
            area = np.array([f.calc_area() for f in bm.faces])
            shells, inverse = np.unique(face_label, return_inverse=True)
            share = np.bincount(inverse, weights=area, minlength=len(shells)) / max(area.sum(), 1e-30)
            small = share < self.min_shell_area
            doomed = [f for f, s in zip(bm.faces[:], small[inverse]) if s]
            bmesh.ops.delete(bm, geom=doomed, context="FACES")
            counts["shellsRemoved"] = int(small.sum())
        counts["holesFilled"] = 0
        if self.fill_holes_sides > 0:
            filled = bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=self.fill_holes_sides)
            counts["holesFilled"] = len(filled["faces"])
            pin_uvs(bm, filled["faces"])
            bmesh.ops.triangulate(bm, faces=[f for f in filled["faces"] if len(f.verts) > 3])
        counts["windingFlipped"] = 0
        if self.recalc_normals:
            was = [face.normal.copy() for face in bm.faces]
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
            bm.normal_update()
            counts["windingFlipped"] = sum(1 for face, normal in zip(bm.faces, was) if face.normal.dot(normal) < 0)
        bm.to_mesh(mesh)
        bm.free()
        # Custom normals are stored against each face's own normal: a face that was turned would carry its
        # custom normal turned with it, so they cannot outlive a rewind.
        drop_custom = self.sharp_angle > 0 or counts["windingFlipped"] > 0
        counts["customNormalsDropped"] = bool(drop_custom and "custom_normal" in mesh.attributes)
        if drop_custom and "custom_normal" in mesh.attributes:
            mesh.attributes.remove(mesh.attributes["custom_normal"])
        restore_normals(mesh, keep=not drop_custom)
        if self.sharp_angle > 0:
            mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
            mesh.set_sharp_from_angle(angle=math.radians(self.sharp_angle))
        mesh.update()
        end = arrays(obj)
        after = core.audit(end["V"], end["T"], None, CN=end["CN"])
        keys = ("triangles", "vertices", "boundaryEdges", "nonManifoldEdges", "shells", "windingAgainstNormals")
        return {"object": obj.name, "changes": counts,
                "before": {k: before[k] for k in keys}, "after": {k: after[k] for k in keys}}


class BROKKR_MESH_POLISH_OT_orient(PolishOperator):
    """Turn an object and everything parented under it (or the whole scene), as one rigid body, onto its
    principal axes (longest on Y, shortest on Z), centre it at the origin and scale its longest side to a length.
    Rotation and scale are baked into the mesh data; every object keeps its parent and its pivot point"""
    bl_idname = "brokkr_mesh_polish.orient"
    bl_label = "Orient Meshes"
    object_name: bpy.props.StringProperty(name="Object", description="The root of what to turn: it and its descendants; every object in the scene when empty")
    length: bpy.props.FloatProperty(name="Length", default=0.0, min=0.0, max=1e6,
                                    description="Longest side after scaling, in scene units; 0 keeps the size")
    flip_forward: bpy.props.BoolProperty(name="Flip Forward", description="Turn half a turn about Z: swap bow and stern")
    roll_quarter_turns: bpy.props.IntProperty(name="Roll", default=0, min=0, max=3,
                                              description="Quarter turns about the long axis, to choose which side is up")
    principal: bpy.props.BoolProperty(name="Principal Axes", default=True,
                                      description="Off keeps the current axes and only applies the turns, centre and scale")

    def work(self, context):
        if self.object_name:
            top = bpy.data.objects.get(self.object_name)
            if top is None:
                raise Refused(f"No object named {self.object_name!r}.")
            members = [top] + list(top.children_recursive)
        else:
            members = list(context.scene.objects)
        objects = [o for o in members if o.type == "MESH"]
        if not objects:
            raise Refused("There is no mesh to orient.")
        context.view_layer.update()
        data = merged(objects)
        centre, rotation = core.principal_frame(data["V"], data["T"])
        if self.principal:
            rotation = np.array([rotation[1], rotation[0], -rotation[2]])  # long on Y, middle on X, right-handed
            if np.linalg.det(rotation) < 0:
                rotation[2] *= -1
        else:
            rotation = np.eye(3)
        turn = Matrix.Rotation(math.radians(90 * self.roll_quarter_turns), 3, "Y")
        if self.flip_forward:
            turn = Matrix.Rotation(math.pi, 3, "Z") @ turn
        rotation = np.array(turn) @ rotation
        local = (data["V"] - centre) @ rotation.T
        low, high = local.min(axis=0), local.max(axis=0)
        scale = self.length / float((high - low).max()) if self.length > 0 else 1.0
        middle = (low + high) / 2.0
        frame = Matrix.Translation(Vector(-middle * scale)) @ Matrix.Diagonal((scale, scale, scale, 1.0)) \
            @ Matrix([list(row) + [0.0] for row in rotation] + [[0, 0, 0, 1]]) @ Matrix.Translation(Vector(-centre))
        def depth(obj):
            return 0 if obj.parent is None else 1 + depth(obj.parent)

        world = {o.name: o.matrix_world.copy() for o in members}
        for obj in sorted(members, key=depth):  # parents first: a child's new place is set against its parent's
            target = frame @ world[obj.name]
            pivot = Matrix.Translation(target.translation)
            if obj.type == "MESH":
                if obj.data.users > 1:
                    obj.data = obj.data.copy()
                obj.data.transform(pivot.inverted() @ target)
                obj.data.update()
            obj.matrix_world = pivot if obj.type in ("MESH", "EMPTY") else target
            context.view_layer.update()
        final = (local - middle) * scale
        return {"objects": [o.name for o in objects], "scale": scale,
                "extent": [round(float(x), 6) for x in (high - low) * scale],
                "mirrorError": {axis: core.mirror_error(final, index) for index, axis in enumerate("XYZ")}}


class BROKKR_MESH_POLISH_OT_delight(PolishOperator):
    """Undo lighting baked into a base colour texture: fit the light that the surface's own normals and ambient
    occlusion explain, then raise shaded texels to the level of the lit ones. The result is a new packed image"""
    bl_idname = "brokkr_mesh_polish.delight"
    bl_label = "Delight Base Colour"
    object_name: bpy.props.StringProperty(name="Object", description="Any object using the texture; all its users are treated together")
    strength: bpy.props.FloatProperty(name="Strength", default=1.0, min=0.0, max=1.0)
    max_gain: bpy.props.FloatProperty(name="Max Gain", default=3.0, min=1.0, max=8.0,
                                      description="No texel is brightened or darkened by more than this factor")
    clusters: bpy.props.IntProperty(name="Colour Clusters", default=3, min=1, max=8,
                                    description="How many distinct paints the texture is assumed to hold")
    fit_size: bpy.props.IntProperty(name="Fit Size", default=1024, min=128, max=2048)
    occlusion_rays: bpy.props.IntProperty(name="Occlusion Rays", default=48, min=8, max=256)

    def work(self, context):
        image = base_color_image(mesh_object(self.object_name))
        users = image_users(image)
        data = merged(users)
        if data["UV"] is None:
            raise Refused("An object using the texture has no UV map.")
        V, T, N = data["V"], data["T"], data["N"]
        diagonal = float(np.linalg.norm(V.max(axis=0) - V.min(axis=0)))
        occlusion = ambient_occlusion(V, T, N, self.occlusion_rays, 0.35 * diagonal)
        owner, bary, _ = core.rasterize(data["UV"], self.fit_size)
        covered = owner >= 0
        if covered.sum() < 64:
            raise Refused("The UV map covers too little of the texture to fit lighting.")
        normals = core.interpolate(owner, bary, data["CN"])[covered]
        normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-30)
        sky = core.interpolate(owner, bary, occlusion[T][..., None])[covered][:, 0]
        pixels = read_pixels(image)
        encoded = image.colorspace_settings.name == "sRGB"
        linear = core.srgb_to_linear(pixels[..., :3]) if encoded else pixels[..., :3]
        small = resample(linear, self.fit_size)[covered].astype(np.float64)
        log_l = np.log(core.luminance(small) + 1e-4)
        basis = core.shading_basis(normals, sky)
        # Texels below 4% of the white point are unpainted fill (what the generator never saw): no paint to judge.
        judged = np.flatnonzero(core.luminance(small) > 0.04 * np.percentile(core.luminance(small), 95))
        if len(judged) < 64:
            raise Refused("The texture is too dark to fit lighting.")
        fit = np.random.default_rng(0).choice(judged, size=min(len(judged), 200000), replace=False)
        labels = core.chroma_clusters(small[fit], min(self.clusters, len(fit)))
        weights, explained = core.fit_shading(log_l[fit], basis[fit], labels)
        gain = core.delight_gain(basis, weights, self.strength, self.max_gain)
        after_log = np.log(core.luminance(small * gain[:, None]) + 1e-4)
        _, explained_after = core.fit_shading(after_log[fit], basis[fit], labels)
        field = np.ones((self.fit_size, self.fit_size, 1), dtype=np.float32)
        field[covered] = gain[:, None]
        field = core.push_pull(field, covered)[..., 0]
        full = upsample(field, pixels.shape[0], pixels.shape[1])
        out = pixels.copy()
        lit = linear * full[..., None]
        out[..., :3] = core.linear_to_srgb(lit) if encoded else np.clip(lit, 0.0, None)
        source = image.name
        new = replace_image(image, out, "delit")  # may remove image, when it was this add-on's own
        return {"image": source, "newImage": new.name, "objects": [o.name for o in users],
                "explainedByLight": {"before": explained, "after": explained_after},
                "before": core.lighting_signature(log_l[judged], normals[judged], sky[judged]),
                "after": core.lighting_signature(after_log[judged], normals[judged], sky[judged]),
                "gain": {"min": float(gain.min()), "median": float(np.median(gain)), "max": float(gain.max()),
                         "clamped": float(((gain >= self.max_gain * 0.999) | (gain <= 1.001 / self.max_gain)).mean())}}


class BROKKR_MESH_POLISH_OT_scrub_markings(PolishOperator):
    """Paint out markings (garbled text, stray decals) on the base colour texture inside a sphere: texels far
    from the sphere's median colour are replaced by a blend of their surroundings, with the surroundings' grain"""
    bl_idname = "brokkr_mesh_polish.scrub_markings"
    bl_label = "Scrub Markings"
    object_name: bpy.props.StringProperty(name="Object")
    x: bpy.props.FloatProperty(name="X", min=-1e6, max=1e6)
    y: bpy.props.FloatProperty(name="Y", min=-1e6, max=1e6)
    z: bpy.props.FloatProperty(name="Z", min=-1e6, max=1e6)
    radius: bpy.props.FloatProperty(name="Radius", default=0.1, min=1e-4, max=1e6)
    tolerance: bpy.props.FloatProperty(name="Tolerance", default=0.12, min=0.0, max=2.0,
                                       description="Colour distance (0..1 texture values) from the region's median that counts as a marking")
    grow: bpy.props.IntProperty(name="Grow", default=2, min=0, max=32, description="Texels to widen the marking mask by")

    def work(self, context):
        obj = mesh_object(self.object_name)
        image = base_color_image(obj)
        data = arrays(obj)
        if data["UV"] is None:
            raise Refused(f"Object {obj.name!r} has no UV map.")
        centre = np.array([self.x, self.y, self.z])
        corners = data["V"][data["T"]]
        middle = corners.mean(axis=1)
        reach = np.linalg.norm(corners - middle[:, None, :], axis=2).max(axis=1)
        near = np.linalg.norm(middle - centre, axis=1) <= self.radius + reach
        if not near.any():
            raise Refused("No surface lies inside the sphere.")
        pixels = read_pixels(image)
        height, width = pixels.shape[:2]
        if height != width:
            raise Refused("The base colour texture is not square.")
        owner, bary, _ = core.rasterize(data["UV"][near], height)
        position = core.interpolate(owner, bary, corners[near])
        region = (owner >= 0) & (np.linalg.norm(position - centre, axis=2) <= self.radius)
        mask = core.marking_mask(pixels[..., :3], region, self.tolerance, self.grow)
        if not mask.any():
            return {"object": obj.name, "image": image.name, "regionTexels": int(region.sum()), "scrubbedTexels": 0}
        rows, cols = np.nonzero(mask)
        pad = 24
        y0, y1 = max(rows.min() - pad, 0), min(rows.max() + pad + 1, height)
        x0, x1 = max(cols.min() - pad, 0), min(cols.max() + pad + 1, width)
        crop = pixels[y0:y1, x0:x1, :3].copy()
        hole = mask[y0:y1, x0:x1]
        source = region[y0:y1, x0:x1] & ~hole  # fill from the same panel only, never from another UV island
        if not source.any():
            raise Refused("The whole region counts as marking: raise the tolerance or the radius.")
        filled = core.push_pull(crop, source)
        grain = crop - core.box_blur(filled, 3)
        donors = np.flatnonzero(source)
        picks = np.random.default_rng(0).choice(donors, size=int(hole.sum()))
        filled[hole] = np.clip(filled[hole] + grain.reshape(-1, 3)[picks], 0.0, 1.0)
        out = pixels.copy()
        out[y0:y1, x0:x1, :3][hole] = filled[hole]
        source = image.name
        new = replace_image(image, out, "scrubbed")  # may remove image, when it was this add-on's own
        return {"object": obj.name, "image": source, "newImage": new.name,
                "regionTexels": int(region.sum()), "scrubbedTexels": int(mask.sum())}


class BROKKR_MESH_POLISH_OT_cut_parts(PolishOperator):
    """Cut one fused skin into named parts grown from seed points along its concave creases, cap both sides of
    every cut, and give each part an origin at the centre of its cut, parented to the first-named part"""
    bl_idname = "brokkr_mesh_polish.cut_parts"
    bl_label = "Cut Parts"
    object_name: bpy.props.StringProperty(name="Object")
    seeds: bpy.props.StringProperty(name="Seeds", maxlen=4000,
                                    description="name=x,y,z; name=x,y,z ... world-space points on the surface; the first name is the body")
    crease_cost: bpy.props.FloatProperty(name="Crease Cost", default=40.0, min=0.0, max=1000.0,
                                         description="How strongly parts stop at concave creases; 0 splits by distance alone")
    through: bpy.props.FloatProperty(name="Through", default=0.0, min=0.0, max=1.0,
                                     description="Above 0, each seed off the body also seeds the far face of its part, found by a ray inward no longer than this share of the bounding diagonal: for thin shells")
    joint_scale: bpy.props.FloatProperty(name="Joint Scale", default=0.0, min=0.0, max=10.0,
                                         description="Above 0, a ball joint is added at each cut: radius = this x the cut's mean radius")

    def work(self, context):
        obj = mesh_object(self.object_name)
        try:
            seeds = core.parse_seeds(self.seeds)
        except ValueError as error:
            raise Refused(str(error)) from None
        names = list(dict.fromkeys(name for name, _ in seeds))
        if len(names) < 2:
            raise Refused("Cutting needs seeds for at least two parts.")
        mesh = obj.data
        world = obj.matrix_world.copy()
        bm = bmesh.new()
        bm.from_mesh(mesh)
        stash_normals(mesh, bm)
        diagonal = (Vector(obj.bound_box[6]) - Vector(obj.bound_box[0])).length
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=diagonal * 1e-5)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
        bm.verts.index_update()
        bm.faces.index_update()
        matrix = np.array(world)
        V = np.array([v.co[:] for v in bm.verts]) @ matrix[:3, :3].T + matrix[:3, 3]
        T = np.array([[v.index for v in f.verts] for f in bm.faces], dtype=np.int64)
        pairs = core.face_adjacency(T)
        costs = core.crease_costs(V, T, pairs, self.crease_cost)
        centroid = V[T].mean(axis=1)
        placed = [(int(np.argmin(((centroid - np.array(point)) ** 2).sum(axis=1))), names.index(name)) for name, point in seeds]
        if self.through > 0:  # a thin part's far face: where a ray from the seed, going inward, comes out again
            tree = BVHTree.FromPolygons([tuple(v) for v in V], [tuple(int(i) for i in t) for t in T])
            for triangle, index in list(placed):
                if index == 0:
                    continue
                a, b, c = V[T[triangle]]
                inward = -np.cross(b - a, c - a)
                inward /= max(np.linalg.norm(inward), 1e-30)
                hit = tree.ray_cast(Vector(centroid[triangle] + inward * diagonal * 1e-4), Vector(inward), self.through * diagonal)
                if hit[0] is not None and hit[2] != triangle:
                    placed.append((int(hit[2]), index))
        part, _ = core.grow_parts(len(T), pairs, costs, placed)
        part[part < 0] = 0  # shells no seed reaches stay with the body
        label = bm.faces.layers.int.new("polish_part")
        was_open = bm.edges.layers.int.new("polish_was_open")
        for face, value in zip(bm.faces, part):
            face[label] = int(value)
        for edge in bm.edges:
            edge[was_open] = int(edge.is_boundary)
        cap_material = cap_surface()
        materials = (list(mesh.materials) or [None]) + [cap_material]  # a bare mesh keeps a bare first slot: only caps are dark
        cap_slot = len(materials) - 1
        collection = obj.users_collection[0] if obj.users_collection else context.scene.collection
        made, report = [], []
        for index, name in enumerate(names):
            piece = bm.copy()
            piece_label = piece.faces.layers.int["polish_part"]
            piece_open = piece.edges.layers.int["polish_was_open"]
            bmesh.ops.delete(piece, geom=[f for f in piece.faces if f[piece_label] != index], context="FACES")
            cut = [e for e in piece.edges if e.is_boundary and not e[piece_open]]
            if not piece.faces:
                piece.free()
                raise Refused(f"Part {name!r} came out empty: move its seed onto the surface.")
            lengths = np.array([e.calc_length() for e in cut])
            mids = np.array([((e.verts[0].co + e.verts[1].co) / 2)[:] for e in cut]).reshape(-1, 3)
            root_local = core.boundary_root(mids, lengths)
            spread = mids - root_local
            normal_local = np.linalg.eigh((spread * lengths[:, None]).T @ spread)[1][:, 0] if len(cut) >= 3 else np.array([0.0, 0.0, 1.0])
            mean_radius = float((np.linalg.norm(spread, axis=1) * lengths).sum() / lengths.sum()) if len(cut) else 0.0
            caps = bmesh.ops.holes_fill(piece, edges=cut, sides=0)["faces"] if cut else []
            pin_uvs(piece, caps)
            caps = bmesh.ops.triangulate(piece, faces=caps)["faces"] if caps else []
            for face in caps:
                face.material_index = cap_slot
                face.smooth = False
            new_mesh = bpy.data.meshes.new(f"{obj.name}.{name}")
            root_world = world @ Vector(root_local) if index else world.translation.copy()
            piece.to_mesh(new_mesh)
            piece.free()
            restore_normals(new_mesh)
            for material in materials:
                new_mesh.materials.append(material)
            new_obj = bpy.data.objects.new(f"{obj.name}.{name}", new_mesh)
            collection.objects.link(new_obj)
            new_obj.matrix_world = world
            if index:  # move the origin to the cut centre without moving the surface
                new_mesh.transform(Matrix.Translation(-Vector(root_local)))
                new_obj.matrix_world = world @ Matrix.Translation(Vector(root_local))
            normal_world = (world.to_3x3() @ Vector(normal_local)).normalized()
            new_obj["polish_cut_normal"] = [round(c, 6) for c in normal_world]
            new_obj["polish_cut_radius"] = mean_radius
            made.append(new_obj)
            report.append({"name": new_obj.name, "triangles": len(new_mesh.polygons), "capTriangles": len(caps),
                           "cutEdges": len(cut), "root": [round(c, 6) for c in root_world],
                           "cutNormal": [round(c, 6) for c in normal_world], "cutRadius": mean_radius})
        bm.free()
        body = made[0]
        for child, entry in zip(made[1:], report[1:]):
            child.parent = body
            child.matrix_parent_inverse = body.matrix_world.inverted()
            if self.joint_scale > 0 and entry["cutRadius"] > 0:
                ball = bmesh.new()
                bmesh.ops.create_uvsphere(ball, u_segments=16, v_segments=8, radius=entry["cutRadius"] * self.joint_scale)
                joint_mesh = bpy.data.meshes.new(f"{child.name}.joint")
                ball.to_mesh(joint_mesh)
                ball.free()
                joint_mesh.materials.append(cap_material)
                joint_mesh.polygons.foreach_set("use_smooth", [True] * len(joint_mesh.polygons))
                joint = bpy.data.objects.new(f"{child.name}.joint", joint_mesh)
                collection.objects.link(joint)
                joint.matrix_world = Matrix.Translation(Vector(entry["root"]))
                joint.parent = body
                joint.matrix_parent_inverse = body.matrix_world.inverted()
                entry["joint"] = joint.name
        bpy.data.objects.remove(obj)
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)
        return {"body": body.name, "parts": report}


class BROKKR_MESH_POLISH_OT_pick(PolishOperator):
    """Name the surface point seen at a place in a camera's frame: where a render shows something, this says
    where it is, so a region can be given to another action"""
    bl_idname = "brokkr_mesh_polish.pick"
    bl_label = "Pick Surface Point"
    bl_options = {"REGISTER"}
    camera_name: bpy.props.StringProperty(name="Camera")
    u: bpy.props.FloatProperty(name="U", default=0.5, min=0.0, max=1.0, description="Across the frame, 0 left to 1 right")
    v: bpy.props.FloatProperty(name="V", default=0.5, min=0.0, max=1.0, description="Up the frame, 0 bottom to 1 top")
    resolution_x: bpy.props.IntProperty(name="Resolution X", default=0, min=0, max=16384,
                                        description="Width of the picture (u, v) was read from; 0 is the scene's render width")
    resolution_y: bpy.props.IntProperty(name="Resolution Y", default=0, min=0, max=16384,
                                        description="Height of the picture (u, v) was read from; 0 is the scene's render height")

    def work(self, context):
        camera = bpy.data.objects.get(self.camera_name)
        if camera is None or camera.type != "CAMERA":
            raise Refused(f"No camera named {self.camera_name!r}.")
        scene = context.scene
        context.view_layer.update()
        render = scene.render
        kept = (render.resolution_x, render.resolution_y)
        try:  # the frame's shape is the picture's: the same numbers the still was rendered with
            render.resolution_x = self.resolution_x or kept[0]
            render.resolution_y = self.resolution_y or kept[1]
            top_right, bottom_right, bottom_left, top_left = camera.data.view_frame(scene=scene)
        finally:
            render.resolution_x, render.resolution_y = kept
        on_frame = bottom_left + (bottom_right - bottom_left) * self.u + (top_left - bottom_left) * self.v
        world = camera.matrix_world
        if camera.data.type == "ORTHO":
            origin = world @ Vector((on_frame.x, on_frame.y, 0.0))
            direction = (world.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
        else:
            origin = world.translation.copy()
            direction = (world.to_3x3() @ on_frame).normalized()
        hit, location, normal, _, obj, _ = scene.ray_cast(context.evaluated_depsgraph_get(), origin, direction)
        if not hit:
            return {"hit": False}
        return {"hit": True, "object": obj.name, "point": [round(c, 6) for c in location],
                "normal": [round(c, 6) for c in normal]}


classes = (BROKKR_MESH_POLISH_OT_audit, BROKKR_MESH_POLISH_OT_repair, BROKKR_MESH_POLISH_OT_orient,
           BROKKR_MESH_POLISH_OT_delight, BROKKR_MESH_POLISH_OT_scrub_markings, BROKKR_MESH_POLISH_OT_cut_parts,
           BROKKR_MESH_POLISH_OT_pick)


def register():
    setattr(bpy.types.WindowManager, RESULT, bpy.props.StringProperty())
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    delattr(bpy.types.WindowManager, RESULT)
