"""Rig a fused generated mesh for the spring-bone runtime: body bones and weights, tendril chains grown from the
mesh's own thickness, body colliders, and VRMC_springBone written by Blender's own glTF exporter.

A host add-on for Brokkr beside brokkr_mesh_polish (it imports that package's operator base and arithmetic, and
nothing from Brokkr): brokkr_actions.json beside this file lists the operators agents may run (docs/rig.md).
The arithmetic is core.py (numpy, tested without Blender); this file is the bpy around it. Every operator writes
a JSON report to WindowManager.brokkr_mesh_polish_result, as the polish operators do.

The rig lives in the scene as bones, vertex groups and bone ID properties. glTF2ExportUserExtension below reads
those properties when anything exports (Brokkr's exportGltf or File > Export) and writes VRMC_springBone into
the GLB; whether the result is acceptable is the runtime's own parse (SpringRigData.FromGlbJson), which this
add-on does not copy.
"""
bl_info = {"name": "Brokkr Rig", "author": "GameCult", "version": (0, 1, 0), "blender": (4, 2, 0),
           "category": "Rigging", "description": "Rig generated creatures for spring-bone tendrils; agent-callable through Brokkr."}

import json
from types import SimpleNamespace

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

try:
    from brokkr_mesh_polish import RESULT, PolishOperator, Refused, arrays, mesh_object
    from brokkr_mesh_polish import core as polish
    MISSING = None
except ImportError as error:  # register() says so; the classes below only need something to subclass
    RESULT, PolishOperator, Refused, polish, MISSING = "brokkr_mesh_polish_result", bpy.types.Operator, RuntimeError, None, error

from . import core

CHAIN, INDEX, STIFFNESS, DRAG, GRAVITY, HIT, COLLIDERS = ("rig_chain", "rig_index", "rig_stiffness", "rig_drag", "rig_gravity",
                                                          "rig_hit_radius", "rig_colliders")
OPEN_SHEET_WARN = 0.042  # the share of the mesh one chain may hold before tendrils warns: the geometric mean of the lace leviathan (0.0227) and the skeletal hull (0.0774), docs/rig.md
SPINE_THICK = 0.04  # shape diameter, as a share of the longest side, a triangle needs to take a spine seed
GRAVITY_DOWN = (0.0, 0.0, -1.0)  # Blender world; the exporter hook turns it into glTF world


# --- the scene around the arithmetic ---------------------------------------------------------------------

def armature_of(obj, name: str):
    if name:
        arm = bpy.data.objects.get(name)
        if arm is None or arm.type != "ARMATURE":
            raise Refused(f"No armature object named {name!r}.")
        return arm
    for modifier in obj.modifiers:
        if modifier.type == "ARMATURE" and modifier.object is not None:
            return modifier.object
    raise Refused(f"Object {obj.name!r} has no Armature modifier: run brokkr_rig.body first or give armature_name.")


def welded(obj) -> SimpleNamespace:
    """The mesh as the rig sees it: world positions and triangles welded over UV seams (ids maps each mesh vertex to its
    welded vertex), the welded edge graph and per-vertex normals."""
    data = arrays(obj)
    V, T = data["V"], data["T"]
    diagonal = float(np.linalg.norm(V.max(axis=0) - V.min(axis=0)))
    ids, TW = polish.weld(V, T, diagonal * 1e-5)
    count = int(ids.max()) + 1
    Vw, N = np.zeros((count, 3)), np.zeros((count, 3))
    Vw[ids] = V
    np.add.at(N, ids, data["N"])
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-30)
    return SimpleNamespace(V=V, ids=ids, Vw=Vw, TW=TW, N=N, E=core.welded_edges(TW), count=count,
                           diagonal=diagonal, length=float((V.max(axis=0) - V.min(axis=0)).max()))


class edit_mode:
    """Edit Mode on an armature object for the length of the block; yields its edit bones."""

    def __init__(self, context, arm):
        self.context, self.arm = context, arm

    def __enter__(self):
        self.context.view_layer.objects.active = self.arm
        bpy.ops.object.mode_set(mode="EDIT")
        return self.arm.data.edit_bones

    def __exit__(self, *_):
        bpy.ops.object.mode_set(mode="OBJECT")


def spine_of(arm) -> list:
    """The spine of an armature as the runtime finds it: from the first root, the child with the most descendants at
    each step. Bones that belong to tendril chains are not part of the body."""
    bones = [b for b in arm.data.bones if CHAIN not in b]
    kids = {b.name: [c for c in b.children if CHAIN not in c] for b in bones}
    weight = {}

    def count(bone):
        weight[bone.name] = 1 + sum(count(c) for c in kids[bone.name])
        return weight[bone.name]

    roots = [b for b in bones if b.parent is None or CHAIN in b.parent]
    if not roots:
        raise Refused(f"Armature {arm.name!r} has no body bones.")
    for root in roots:
        count(root)
    spine, bone = [], roots[0]
    while bone is not None:
        spine.append(bone)
        bone = max(kids[bone.name], key=lambda c: weight[c.name], default=None)
    return spine


def write_weights(obj, names: list, ids: np.ndarray, idx: np.ndarray, w: np.ndarray):
    """Replace the mesh's vertex groups with one per bone name; idx indexes names, (idx, w) per welded vertex."""
    obj.vertex_groups.clear()
    groups = [obj.vertex_groups.new(name=name) for name in names]
    wi, ww = idx[ids].tolist(), w[ids].tolist()
    for vertex in range(len(ids)):
        for b, weight in zip(wi[vertex], ww[vertex]):
            if weight > 0:
                groups[b].add([vertex], weight, "REPLACE")


SOURCE = ("rig_src_i0", "rig_src_i1", "rig_src_i2", "rig_src_i3", "rig_src_w0", "rig_src_w1", "rig_src_w2", "rig_src_w3")


def write_source(obj, names: list, ids: np.ndarray, idx: np.ndarray, w: np.ndarray):
    """Keep the body's own weights on the mesh (eight point attributes and the bone names they index), so tendrils,
    which rewrite the vertex groups, always start again from them: a rerun is a function of its inputs."""
    for name in SOURCE:
        if name in obj.data.attributes:
            obj.data.attributes.remove(obj.data.attributes[name])
    for slot in range(4):
        for prefix, column in (("rig_src_i", idx[ids, slot]), ("rig_src_w", w[ids, slot])):
            attribute = obj.data.attributes.new(f"{prefix}{slot}", "FLOAT", "POINT")
            attribute.data.foreach_set("value", column.astype(np.float32))
    obj["rig_src_bones"] = json.dumps(names)


def read_source(obj, names: list, ids: np.ndarray, count: int) -> np.ndarray:
    """Dense body weights (welded vertices, names) from write_source; Refused when body has not run or a bone it
    named is gone."""
    if "rig_src_bones" not in obj or SOURCE[0] not in obj.data.attributes:
        raise Refused(f"Object {obj.name!r} has no body weights: run brokkr_rig.body first.")
    kept = json.loads(obj["rig_src_bones"])
    missing = [n for n in kept if n not in names]
    if missing:
        raise Refused(f"Body bone {missing[0]!r} is gone from the armature: run brokkr_rig.body again.")
    column = [names.index(n) for n in kept]
    n = len(obj.data.vertices)
    own = np.zeros((n, len(names)))
    for slot in range(4):
        i, v = np.empty(n, dtype=np.float32), np.empty(n, dtype=np.float32)
        obj.data.attributes[f"rig_src_i{slot}"].data.foreach_get("value", i)
        obj.data.attributes[f"rig_src_w{slot}"].data.foreach_get("value", v)
        np.add.at(own, (np.arange(n), np.array(column)[i.astype(np.int64)]), v.astype(np.float64))
    out = np.zeros((count, len(names)))
    out[ids] = own
    return out


def read_weights(obj, names: list, ids: np.ndarray, count: int) -> np.ndarray:
    """Dense weights (welded vertices, names) of the mesh's vertex groups called names."""
    column = {obj.vertex_groups[n].index: i for i, n in enumerate(names) if n in obj.vertex_groups}
    out = np.zeros((len(obj.data.vertices), len(names)))
    for vertex in obj.data.vertices:
        for entry in vertex.groups:
            if entry.group in column:
                out[vertex.index, column[entry.group]] = entry.weight
    dense = np.zeros((count, len(names)))
    dense[ids] = out
    return dense


def shape_diameter(w: SimpleNamespace) -> np.ndarray:
    """Per welded vertex, the median of five rays going inward (one along the reversed normal, four jittered inside a
    cone, fixed seed) to the far side of the surface; a vertex whose rays find no back face (an open sheet) reads 0."""
    live = (w.TW[:, 0] != w.TW[:, 1]) & (w.TW[:, 1] != w.TW[:, 2]) & (w.TW[:, 0] != w.TW[:, 2])
    tree = BVHTree.FromPolygons([tuple(p) for p in w.Vw], [tuple(int(i) for i in t) for t in w.TW[live]])
    jitter = np.random.default_rng(0).normal(0.0, 0.35, (w.count, 4, 3))
    reach, lift = 0.5 * w.length, 1e-5 * w.length
    out = np.zeros(w.count)
    for i in range(w.count):
        inward = -w.N[i]
        hits = []
        for k in range(5):
            way = inward if k == 0 else inward + jitter[i, k - 1]
            way = way / max(float(np.linalg.norm(way)), 1e-30)
            if way @ inward < 0.5:
                continue
            hit = tree.ray_cast(Vector(w.Vw[i] + way * lift), Vector(way), reach)
            if hit[0] is not None:
                hits.append(hit[3])
        out[i] = np.median(hits) if hits else 0.0
    return out


def rounded(values) -> list:
    return [round(float(x), 6) for x in values]


# --- operators -------------------------------------------------------------------------------------------

class BROKKR_RIG_OT_body(PolishOperator):
    """Give a mesh its body skeleton and weights: a spine along the long axis (root at the head end) and a bone
    for each named seed region, or the weights alone against an armature that is already authored"""
    bl_idname = "brokkr_rig.body"
    bl_label = "Rig Body"
    object_name: bpy.props.StringProperty(name="Object")
    armature_name: bpy.props.StringProperty(name="Armature", description="An authored armature to weight against; empty makes <object>.rig")
    spine_bones: bpy.props.IntProperty(name="Spine Bones", default=8, min=2, max=32, description="Bones along the long axis of a new armature")
    head: bpy.props.EnumProperty(name="Head", items=[("+y", "+Y", "The head is at the +Y end"), ("-y", "-Y", "The head is at the -Y end")],
                                 default="+y", description="Which end of the long axis is the head: the spine's root, where the swim wave starts")
    seeds: bpy.props.StringProperty(name="Seeds", maxlen=4000,
                                    description="name=x,y,z; name=x,y,z ... world-space surface points: each name is a part with its own bone (a jaw, a fin); the spine takes the rest")
    crease_cost: bpy.props.FloatProperty(name="Crease Cost", default=40.0, min=0.0, max=1000.0,
                                         description="How strongly parts stop at concave creases; 0 splits by distance alone")
    smooth_rounds: bpy.props.IntProperty(name="Smooth Rounds", default=3, min=0, max=64, description="Laplacian rounds over the weights")

    def work(self, context):
        obj = mesh_object(self.object_name)
        try:
            seeds = polish.parse_seeds(self.seeds) if self.seeds.strip() else []
        except ValueError as error:
            raise Refused(str(error)) from None
        w = welded(obj)
        _, frame = polish.principal_frame(w.Vw, w.TW)
        axis = frame[0] / np.linalg.norm(frame[0])
        existing = bpy.data.objects.get(self.armature_name) if self.armature_name else None
        if self.armature_name and (existing is None or existing.type != "ARMATURE"):
            raise Refused(f"No armature object named {self.armature_name!r}.")
        if existing is None:
            if bpy.data.objects.get(f"{obj.name}.rig") is not None:
                raise Refused(f"{obj.name}.rig exists: give armature_name={obj.name}.rig to weight against it.")
            if (axis[1] < 0) == (self.head == "+y"):
                axis = -axis
            joints, u, length = core.spine_points(w.Vw, axis, self.spine_bones)
            names = [f"spine_{i:02d}" for i in range(self.spine_bones)]
            spine = [(joints[i], joints[i + 1]) for i in range(self.spine_bones)]
            knots = np.arange(self.spine_bones) * (length / self.spine_bones)
            others = []  # (name, head, tail) of bones the armature does not have yet; filled from the regions
            wanted = [name for name, _ in seeds]
        else:
            matrix = np.array(existing.matrix_world)
            body = spine_of(existing)
            names = [b.name for b in body]
            spine = [(matrix[:3, :3] @ np.array(b.head_local) + matrix[:3, 3], matrix[:3, :3] @ np.array(b.tail_local) + matrix[:3, 3]) for b in body]
            if len(names) < 2:
                raise Refused(f"Armature {existing.name!r} has a spine of {len(names)} bone: a spine needs 2 or more.")
            if spine[0][0] @ axis < spine[-1][0] @ axis:
                axis = -axis
            top = w.Vw @ axis
            u = top.max() - top
            knots = top.max() - np.array([head @ axis for head, _ in spine])
            if np.any(np.diff(knots) <= 0):
                raise Refused("The spine's bones do not run from the head end to the tail end of the mesh's long axis.")
            others = [b for b in existing.data.bones if b.name not in names and CHAIN not in b]
            known = {b.name for b in others}
            for name, _ in seeds:
                if name not in known:
                    raise Refused(f"Seed {name!r} names no bone of {existing.name!r} outside its spine.")
            wanted = [b.name for b in others]
            tails = {b.name: matrix[:3, :3] @ np.array(b.tail_local) + matrix[:3, 3] for b in others}
            seeds = seeds + [(name, tail) for name, tail in tails.items()]
        parts = ["spine"] + [n for n in dict.fromkeys(wanted) if n != "spine"]
        pairs = polish.face_adjacency(w.TW)
        centroid = w.Vw[w.TW].mean(axis=1)
        nearest = lambda point: int(np.argmin(((centroid - np.asarray(point)) ** 2).sum(axis=1)))  # noqa: E731
        sd = shape_diameter(w)  # the spine's seeds take body surface: a triangle with a thin vertex is a tendril or a sheet
        solid = (sd[w.TW] >= SPINE_THICK * w.length).all(axis=1)
        pool = np.flatnonzero(solid) if solid.any() else np.arange(len(w.TW))
        nearest_solid = lambda point: int(pool[np.argmin(((centroid[pool] - np.asarray(point)) ** 2).sum(axis=1))])  # noqa: E731
        placed = [(nearest_solid(point), 0) for point in ([a for a, _ in spine] + [spine[-1][1]])]
        placed += [(nearest(point), parts.index(name) if name in parts else 0) for name, point in seeds]
        part, _ = polish.grow_parts(len(w.TW), pairs, polish.crease_costs(w.Vw, w.TW, pairs, self.crease_cost), placed)
        part[part < 0] = 0
        areas = polish.triangle_areas(w.Vw, w.TW)
        pa, pb, mids, lengths = core.cut_edges(w.Vw, w.TW, part)
        region = []
        for p in range(1, len(parts)):
            mine = part == p
            if not mine.any():
                raise Refused(f"Part {parts[p]!r} came out empty: move its seed onto the surface.")
            tail = (centroid[mine] * areas[mine][:, None]).sum(axis=0) / max(float(areas[mine].sum()), 1e-30)
            cut = (pa == p) | (pb == p)
            region.append((parts[p], polish.boundary_root(mids[cut], lengths[cut]), tail))
        if existing is None:
            for name, head, tail in region:
                if np.linalg.norm(tail - head) < 1e-4 * w.diagonal:
                    raise Refused(f"Part {name!r} has no length from its root to its centre: move its seed.")
        # weights: spine bones along the axis, a region 1 on its bone, then the rounds
        bones = names + [n for n in parts[1:]]
        W = np.zeros((w.count, len(bones)))
        W[:, :len(names)] = core.axial_weights(u, knots)
        for p in range(1, len(parts)):
            verts = np.unique(w.TW[part == p])
            W[verts] = 0.0
            W[verts, len(names) + p - 1] = 1.0
        idx, weight = core.top4(core.smooth(W, w.E, self.smooth_rounds))
        # the scene: bake the object's transform, make or keep the armature, skin
        mesh = obj.data
        mesh.transform(obj.matrix_world)
        obj.parent = None
        obj.matrix_world = Matrix.Identity(4)
        collection = obj.users_collection[0] if obj.users_collection else context.scene.collection
        if existing is None:
            arm = bpy.data.objects.new(f"{obj.name}.rig", bpy.data.armatures.new(f"{obj.name}.rig"))
            collection.objects.link(arm)
            with edit_mode(context, arm) as edits:
                for i, (head, tail) in enumerate(spine):
                    bone = edits.new(names[i])
                    bone.head, bone.tail = Vector(head), Vector(tail)
                    bone.parent = edits[names[i - 1]] if i else None
                for name, head, tail in region:
                    bone = edits.new(name)
                    bone.head, bone.tail = Vector(head), Vector(tail)
                    bone.parent = edits[names[int(np.argmin([core.segment_distance(head[None], a, b)[0] for a, b in spine]))]]
        else:
            arm = existing
        cleared = 0
        if existing is not None:  # chains hang on the old weights: they go, and tendrils runs again
            with edit_mode(context, arm) as edits:
                for old in [e for e in edits if CHAIN in e]:
                    edits.remove(old)
                    cleared += 1
            for bone in arm.data.bones:
                if COLLIDERS in bone:
                    del bone[COLLIDERS]
        write_weights(obj, bones, w.ids, idx, weight)
        write_source(obj, bones, w.ids, idx, weight)
        for modifier in [m for m in obj.modifiers if m.type == "ARMATURE"]:
            obj.modifiers.remove(modifier)
        obj.modifiers.new("Armature", "ARMATURE").object = arm
        obj.parent = arm
        obj.matrix_parent_inverse = arm.matrix_world.inverted()
        return {"object": obj.name, "armature": arm.name, "created": existing is None, "chainBonesCleared": cleared, "spine": names,
                "parts": [{"name": n, "root": rounded(h), "tail": rounded(t), "triangles": int((part == i + 1).sum())}
                          for i, (n, h, t) in enumerate(region)],
                "head": rounded(spine[0][0]), "tail": rounded(spine[-1][1]), "axis": rounded(axis),
                "vertices": int(len(mesh.vertices)), "weldedVertices": w.count}


class BROKKR_RIG_OT_tendrils(PolishOperator):
    """Grow spring chains from the mesh's thin parts: skin each tendril to a chain of bones hung from the body and
    mark the chains' stiffness, drag, gravity and hit radii for the exporter"""
    bl_idname = "brokkr_rig.tendrils"
    bl_label = "Rig Tendrils"
    object_name: bpy.props.StringProperty(name="Object")
    armature_name: bpy.props.StringProperty(name="Armature", description="Empty: the object's Armature modifier")
    tau: bpy.props.FloatProperty(name="Tau", default=0.04, min=0.0, max=0.5, description="Shape diameter below which the surface is thin, as a share of the longest side")
    band: bpy.props.FloatProperty(name="Band", default=0.04, min=0.0, max=0.5, description="Distance from the body one joint ring spans, as a share of the longest side")
    dilate: bpy.props.FloatProperty(name="Dilate", default=0.04, min=0.0, max=0.5, description="How far the thick body is grown over its roots, as a share of the longest side")
    fold_bands: bpy.props.FloatProperty(name="Fold Bands", default=1.5, min=0.0, max=10.0, description="A chain whose every vertex lies within this many bands of the body is a vein and folds into it")
    min_joints: bpy.props.IntProperty(name="Min Joints", default=2, min=1, max=64, description="A chain with fewer rings than this folds into the body")
    blend: bpy.props.FloatProperty(name="Blend", default=0.5, min=0.0, max=4.0, description="Bands over which weights blend between neighbouring bones and into the body")
    stiffness: bpy.props.FloatProperty(name="Stiffness", default=3.0, min=0.0, max=1000.0, description="Rate (1 per second) a joint closes on its rest pose, at the root")
    stiffness_tip_ratio: bpy.props.FloatProperty(name="Tip Ratio", default=0.5, min=0.0, max=10.0, description="Stiffness at the tip as a multiple of the root's")
    drag: bpy.props.FloatProperty(name="Drag", default=0.3, min=0.0, max=1.0, description="Share of velocity a joint loses per substep")
    gravity_power: bpy.props.FloatProperty(name="Gravity", default=0.0, min=0.0, max=100.0, description="Displacement per second along the world's down, in scene units")
    hit_scale: bpy.props.FloatProperty(name="Hit Scale", default=1.0, min=0.0, max=10.0, description="Joint hit radius as a multiple of half the ring's median shape diameter")

    def work(self, context):
        obj = mesh_object(self.object_name)
        arm = armature_of(obj, self.armature_name)
        w = welded(obj)
        body_bones = [b for b in arm.data.bones if CHAIN not in b]
        if not body_bones:
            raise Refused(f"Armature {arm.name!r} has no body bones.")
        body_names = [b.name for b in body_bones]
        Wb = read_source(obj, body_names, w.ids, w.count)
        bidx, bw = core.top4(Wb)
        scale, band = w.length, self.band * w.length
        sd = shape_diameter(w)
        try:
            found = core.extract(w.Vw, w.E, sd, self.tau * scale, band, self.dilate * scale, self.fold_bands, self.min_joints)
        except ValueError as error:
            raise Refused(str(error)) from None
        springs = core.plan(w.Vw, sd, found, band)
        for spring in springs:
            spring.bone = body_names[int(np.argmax(Wb[spring.anchor].sum(axis=0)))]
        idx, weight, start = core.tendril_weights(w.Vw, w.E, found, springs, bidx, bw, len(body_names), band, self.blend)
        names = list(body_names)
        for c, spring in enumerate(springs):
            spring.names = [f"tendril_{c:03d}_{k:02d}" for k in range(len(spring.pos))]
            names += spring.names
        matrix = np.array(arm.matrix_world)
        inverse = np.linalg.inv(matrix)
        to_arm = lambda p: inverse[:3, :3] @ np.asarray(p) + inverse[:3, 3]  # noqa: E731
        with edit_mode(context, arm) as edits:
            for old in [e for e in edits if CHAIN in e]:
                edits.remove(old)
            for spring in springs:
                for k, name in enumerate(spring.names):
                    head = spring.pos[k]
                    tail = spring.pos[k + 1] if k + 1 < len(spring.pos) else head + (head - spring.pos[k - 1]) * 0.5
                    bone = edits.new(name)
                    bone.head, bone.tail = Vector(to_arm(head)), Vector(to_arm(tail))
                    bone.parent = edits[spring.names[k - 1]] if k else edits[spring.bone]
        for c, spring in enumerate(springs):
            stiffness, hit = core.joint_params(spring.sd, self.stiffness, self.stiffness_tip_ratio, self.hit_scale)
            for k, name in enumerate(spring.names):
                bone = arm.data.bones[name]
                bone[CHAIN], bone[INDEX] = f"tendril_{c:03d}", k
                bone[STIFFNESS] = float(stiffness[k])
                bone[DRAG], bone[GRAVITY] = self.drag, self.gravity_power
                bone[HIT] = float(hit[k])
        arm.data["rig_gravity_dir"] = list(GRAVITY_DOWN)
        write_weights(obj, names, w.ids, idx, weight)
        kept = [c for c in found.chains if not c.folded]
        lost = ~found.body & ~np.isfinite(found.d)
        shells = len(np.unique(polish.components(w.count, w.E[lost[w.E[:, 0]] & lost[w.E[:, 1]]])[lost])) if lost.any() else 0
        branches = int(sum(1 for r in range(len(found.parent)) if not found.on_main[r] and found.parent[r] >= 0
                           and found.on_main[found.parent[r]] and found.tree[r] in {c.tree for c in kept}))
        on_chain = (found.ring >= 0) & np.isin(found.tree[np.maximum(found.ring, 0)], [c.tree for c in kept])
        kept_trees = [c.tree for c in kept]
        trees = found.tree[found.ring[on_chain]]
        open_share = float(np.bincount(trees).max() / w.count) if on_chain.any() else 0.0  # the biggest chain's share of the mesh
        ring_of = np.where(found.ring >= 0, found.tree[np.maximum(found.ring, 0)], -1)
        a, b = ring_of[w.E[:, 0]], ring_of[w.E[:, 1]]
        fused = int(((a >= 0) & (b >= 0) & (a != b) & np.isin(a, [c.tree for c in kept]) & np.isin(b, [c.tree for c in kept])).sum())
        warnings = []
        if open_share >= OPEN_SHEET_WARN:
            warnings.append(f"one chain holds {open_share:.0%} of the mesh: a plate of a hull may have become a chain; "
                            "raise tau or fold_bands, or rig a mesh whose tendrils are tubes")
        return {"object": obj.name, "armature": arm.name, "bodyVertices": int(found.body.sum()), "chains": len(springs),
                "chainVertexShare": float(on_chain.mean()), "largestChainShare": open_share, "fusedContacts": fused, "warnings": warnings,
                "springBones": int(sum(len(s.pos) for s in springs)), "branchesRigid": branches,
                "veinsFolded": len(found.chains) - len(kept), "shellsAttached": shells,
                "unreachedVertices": int(lost.sum()), "rings": int(len(found.parent)),
                "shapeDiameterMedian": float(np.median(sd)), "tau": self.tau * scale, "band": band}


class BROKKR_RIG_OT_colliders(PolishOperator):
    """Size body colliders for the spring chains: a capsule on each spine bone, a sphere on each other body bone,
    shrunk until every spring joint past the first stands outside its hit radius at rest"""
    bl_idname = "brokkr_rig.colliders"
    bl_label = "Rig Colliders"
    object_name: bpy.props.StringProperty(name="Object")
    armature_name: bpy.props.StringProperty(name="Armature", description="Empty: the object's Armature modifier")
    scale: bpy.props.FloatProperty(name="Scale", default=0.8, min=0.0, max=2.0, description="Collider radius as a multiple of the median radius of the body around it")

    def work(self, context):
        obj = mesh_object(self.object_name)
        arm = armature_of(obj, self.armature_name)
        w = welded(obj)
        matrix = np.array(arm.matrix_world)
        world = lambda p: matrix[:3, :3] @ np.array(p) + matrix[:3, 3]  # noqa: E731
        body = [b for b in arm.data.bones if CHAIN not in b]
        spine = {b.name for b in spine_of(arm)}
        Wb = read_weights(obj, [b.name for b in body], w.ids, w.count)
        solid = Wb.sum(axis=1) >= 0.5
        heaviest = Wb.argmax(axis=1)
        chain = [b for b in arm.data.bones if CHAIN in b and b[INDEX] >= 1]
        joints = np.array([world(b.head_local) for b in chain]).reshape(-1, 3)
        hit = np.array([b[HIT] for b in chain])
        made = {"capsules": 0, "spheres": 0, "shrunk": 0, "dropped": 0, "skipped": 0, "shrinks": [], "shrunkMax": 0.0}
        for bone in body:
            if COLLIDERS in bone:
                del bone[COLLIDERS]
        for column, bone in enumerate(body):
            head, tail = world(bone.head_local), world(bone.tail_local)
            if bone.name in spine:
                radius = core.capsule_radius(w.Vw[solid], head, tail, self.scale)
                shape, offset, end = "capsule", head, tail
            else:
                mine = solid & (heaviest == column)
                if not mine.any():
                    made["skipped"] += 1
                    continue
                offset, radius = core.sphere_fit(w.Vw[mine], self.scale)
                shape, end = "sphere", offset
            cleared = core.clear_radius(radius, joints, hit, offset, end)
            if cleared < radius:
                made["shrunk"] += 1
                made["shrinks"].append({"bone": bone.name, "before": round(float(radius), 6), "after": round(float(max(cleared, 0.0)), 6)})
                made["shrunkMax"] = round(max(made["shrunkMax"], float(1.0 - max(cleared, 0.0) / radius)), 4)
            if cleared <= 0:
                made["dropped"] += 1
                continue
            entry = {"shape": shape, "offset": rounded(offset), "radius": float(cleared)}
            if shape == "capsule":
                entry["tail"] = rounded(end)
            bone[COLLIDERS] = [entry]
            made["capsules" if shape == "capsule" else "spheres"] += 1
        made.update({"object": obj.name, "armature": arm.name, "springJoints": len(chain)})
        return made


# --- the export hook: VRMC_springBone ----------------------------------------------------------------------

def _node_matrix(node) -> np.ndarray:
    if getattr(node, "matrix", None):
        return np.array(node.matrix, dtype=np.float64).reshape(4, 4).T
    x, y, z, s = node.rotation if getattr(node, "rotation", None) else (0.0, 0.0, 0.0, 1.0)
    rotation = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * s), 2 * (x * z + y * s)],
                         [2 * (x * y + z * s), 1 - 2 * (x * x + z * z), 2 * (y * z - x * s)],
                         [2 * (x * z - y * s), 2 * (y * z + x * s), 1 - 2 * (x * x + y * y)]])
    scale = np.array(node.scale) if getattr(node, "scale", None) else np.ones(3)
    local = np.eye(4)
    local[:3, :3] = rotation * scale
    local[:3, 3] = node.translation if getattr(node, "translation", None) else (0.0, 0.0, 0.0)
    return local


def _spring_bone(gltf, export_settings) -> dict | None:
    """The VRMC_springBone object for the armatures this export carries (those with brokkr_rig chains whose bones all
    became nodes), or None when there are none."""
    nodes = gltf.nodes or []
    node_of = {node.name: i for i, node in enumerate(nodes)}
    parent = {}
    for i, node in enumerate(nodes):
        for child in node.children or []:
            parent[child if isinstance(child, int) else next(j for j, n in enumerate(nodes) if n is child)] = i
    world = {}

    def matrix_of(i):
        if i not in world:
            world[i] = (matrix_of(parent[i]) if i in parent else np.eye(4)) @ _node_matrix(nodes[i])
        return world[i]

    yup = bool(export_settings.get("gltf_yup", True))
    swing = np.array([[1.0, 0, 0], [0, 0, 1.0], [0, -1.0, 0]]) if yup else np.eye(3)
    local = lambda i, p: (np.linalg.inv(matrix_of(i)) @ np.append(swing @ np.asarray(p, dtype=np.float64), 1.0))[:3].tolist()  # noqa: E731
    springs, colliders = [], []
    for arm in sorted((o for o in bpy.data.objects if o.type == "ARMATURE"), key=lambda o: o.name):
        by_chain = {}
        for bone in arm.data.bones:
            if CHAIN in bone:
                by_chain.setdefault(bone[CHAIN], []).append(bone)
        gravity = (swing @ np.asarray(list(arm.data.get("rig_gravity_dir", GRAVITY_DOWN)), dtype=np.float64)).tolist()
        for name in sorted(by_chain):
            chain = sorted(by_chain[name], key=lambda b: b[INDEX])
            if not all(b.name in node_of for b in chain):
                continue
            springs.append({"name": name, "colliderGroups": [0], "joints": [
                {"node": node_of[b.name], "hitRadius": float(b[HIT]), "stiffness": float(b[STIFFNESS]), "gravityPower": float(b[GRAVITY]),
                 "gravityDir": gravity, "dragForce": float(b[DRAG])} for b in chain]})
        for bone in arm.data.bones:
            if COLLIDERS in bone and bone.name in node_of:
                for entry in bone[COLLIDERS]:
                    entry = entry.to_dict() if hasattr(entry, "to_dict") else entry
                    at = node_of[bone.name]
                    shape = {"offset": local(at, entry["offset"]), "radius": float(entry["radius"])}
                    if entry["shape"] == "capsule":
                        shape["tail"] = local(at, entry["tail"])
                    colliders.append({"node": at, "shape": {entry["shape"]: shape}})
    if not springs:
        return None
    if not colliders:
        springs = [{k: v for k, v in s.items() if k != "colliderGroups"} for s in springs]
    return {"specVersion": "1.0", "colliders": colliders,
            "colliderGroups": [{"name": "body", "colliders": list(range(len(colliders)))}] if colliders else [], "springs": springs}


class glTF2ExportUserExtension:
    """Blender's glTF exporter finds this class on every enabled add-on and calls its hook once the nodes are final."""

    def __init__(self):
        from io_scene_gltf2.io.com.gltf2_io_extensions import Extension
        self.Extension = Extension

    def gather_gltf_extensions_hook(self, gltf, export_settings):
        spring = _spring_bone(gltf, export_settings)
        if spring is None:
            return
        gltf.extensions = gltf.extensions or {}
        gltf.extensions["VRMC_springBone"] = self.Extension(name="VRMC_springBone", extension=spring, required=False)
        gltf.extensions_used = gltf.extensions_used or []
        if "VRMC_springBone" not in gltf.extensions_used:
            gltf.extensions_used.append("VRMC_springBone")


classes = (BROKKR_RIG_OT_body, BROKKR_RIG_OT_tendrils, BROKKR_RIG_OT_colliders)


def register():
    if MISSING is not None or not hasattr(bpy.types.WindowManager, RESULT):
        raise RuntimeError(f"brokkr_rig needs brokkr_mesh_polish enabled first ({MISSING or 'its result property is not registered'}).")
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
