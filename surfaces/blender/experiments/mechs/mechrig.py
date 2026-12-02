"""Rig from the build: an armature with one bone per mechanical degree of freedom of a kitbash assembly, the
parts parented rigidly to their bones, and the driven mechanisms (rams, hoses) following the joints.

Tools (more than one mech uses each):

  dofs(root)             the assembly's degrees of freedom, read from its kit connections: a pivot connection is a
                         hinge, what sits on a slew ring's top is a slew, a barrel on a flange is a recoil slide. A
                         ram is no DOF (its pins are closed by the loop it drives); a lug, a bolted flange and every
                         loose seat are rigid. Axis: the parent socket's z. Limits: LIMITS by mechanism, since the
                         kit stores none (a knee or an elbow stops at straight, found from the build's geometry).
  build(root, ...)       freezes modifiers, makes the armature (Root, then one bone per DOF, each lying along its
                         axis), writes axis, limits, order and mechanism on each bone both as custom properties and
                         as the bone's IK lock and limit fields (the shape Aetheria's ShipJoint is copied from),
                         parents each moving part to its bone, rigs rams and hoses. Returns the Model.
  Model                  the same rig as plain data (model.json): what a runtime needs. fk(base, q) is the pose;
                         rams(W) and hoses(W) are the driven mechanisms as a plain function of the pose, the same
                         arithmetic the Blender preview's constraints do.
  apply(arm, model, base, q, frame)   keys one solved pose on the armature. Only DOF bones and Root are keyed.

Blender preview of the driven mechanisms: a ram is split into barrel and rod; the barrel is pinned on its base
lug and tracks the far pin about its own pin axis (Locked Track), the rod is pinned on the far lug and tracks the
base pin, so the rod slides in the barrel and neither is keyed. A hose's ends are hooked to empties on its two
hosts and its middle to an empty constrained halfway between them, so it stretches with the joint.
"""
import json
import math
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

FOOT_PARTS = ("foot", "talon", "trident")
# degrees about the rest pose, by mechanism. The kit has no limit field: these are this module's, stated per bone.
LIMITS = {"hip": (-60, 60), "knee": (-100, 100), "ankle": (-40, 40), "ankle roll": (-20, 20), "waist": (-110, 110), "shoulder slew": (-100, 100),
          "shoulder hinge": (-45, 45), "arm twist": (-90, 90), "elbow": (-100, 100), "hinge": (-60, 60), "slew": (-90, 90)}
STRAIGHT_STOP, FOLD_STOP = 4.0, 125.0      # a knee or elbow: no nearer straight than this, no further folded


def _sockets(KB, obj):
    _, built = KB.built_part(obj)
    return {s["name"]: (Matrix(s["matrix"].tolist()), s["type"]) for s in built.sockets}


def _side(name):
    for tag, side in (("LegL", "L"), ("LegR", "R"), ("L", "L"), ("R", "R")):
        if name.startswith(tag) or name.split(".")[0].endswith(tag):
            return side
    return ""


def freeze():
    """Every mesh keeps its evaluated shape and loses its modifiers; cutters and other objects hidden from render
    go. A live Boolean re-evaluates whenever its operand moves against it, which a walking mech does every frame."""
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    done = 0
    for obj in list(bpy.context.scene.objects):
        if obj.type == "MESH" and obj.modifiers and not obj.hide_render:
            mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(deps))
            obj.modifiers.clear()
            obj.data = mesh
            done += 1
    for obj in [o for o in bpy.data.objects if o.hide_render and not o.children]:
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.context.view_layer.update()
    return done


def dofs(KB, root, declared=()):
    """[{name, object, parent (index or -1), kind, mechanism, side, origin, axis, lo, hi, rest_roll}] in tree order.
    origin and axis are in the world at the built pose; lo and hi are about that pose (radians; metres for a slide).
    `declared` adds DOFs the kit does not state: dicts with name, object, kind, mechanism, origin, axis, lo, hi."""
    bpy.context.view_layer.update()
    extra = {d["object"].name: d for d in declared}
    out = []

    def walk(obj, parent):
        here = parent
        d = None
        if obj.name in extra:
            d = dict(extra[obj.name])
        elif "kit_socket" in obj and obj.get("kit_part") != "ram" and obj.parent is not None and "kit_part" in obj.parent:
            psock, ptype = _sockets(KB, obj.parent)[obj["kit_parent_socket"]]
            frame = obj.parent.matrix_world @ psock
            part, ppart = obj["kit_part"], obj.parent["kit_part"]
            kind = "hinge" if ptype == "pivot" else "slew" if (ptype == "flange" and ppart == "slew_ring" and obj["kit_parent_socket"] == "top") else \
                "slide" if (ptype == "flange" and part == "barrel") else None
            if kind:
                d = dict(name=obj.name, object=obj, kind=kind, origin=frame.translation.copy(), axis=frame.col[2].xyz.normalized(), rest_roll=float(obj.get("kit_roll", 0.0)))
                if kind == "slide":
                    length = float(json.loads(obj["kit_params"])["length"])
                    d.update(mechanism="recoil slide", lo=-0.14 * length, hi=0.0)
        if d is not None:
            d.update(parent=parent, side=d.get("side", _side(obj.name)), object=obj)
            out.append(d)
            here = len(out) - 1
        for child in obj.children:
            walk(child, here)

    walk(root, -1)
    for i, d in enumerate(out):      # mechanism: what the joint is, from the parts that make it
        if "mechanism" in d:
            continue
        obj = d["object"]
        part, sock, ppart = obj["kit_part"], obj["kit_socket"], obj.parent["kit_part"]
        grand = obj.parent.parent["kit_part"] if obj.parent.parent is not None and "kit_part" in obj.parent.parent else ""
        if d["kind"] == "slew":
            d["mechanism"] = "hip" if part == "thigh" else "waist" if part == "chassis" else ("shoulder slew" if grand == "chassis" else "arm twist") if part == "yoke" else "slew"
        elif part in FOOT_PARTS:
            d["mechanism"] = "ankle roll" if sock == "tongue_roll" else "ankle"
        elif part == "cross":
            d["mechanism"] = "ankle"
        elif part == "link":
            d["mechanism"] = "knee"
        elif part == "wrist":
            up = out[d["parent"]]["mechanism"] if d["parent"] >= 0 else ""
            d["mechanism"] = "shoulder hinge" if up == "shoulder slew" else "elbow" if up == "arm twist" else "hinge"
        else:
            d["mechanism"] = "hinge"
    kids = {}
    for i, d in enumerate(out):
        kids.setdefault(d["parent"], []).append(i)
    for i, d in enumerate(out):
        if "lo" in d:
            continue
        lo, hi = (math.radians(v) for v in LIMITS[d["mechanism"]])
        if d["mechanism"] in ("knee", "elbow") and d["parent"] >= 0:      # stops at straight: the bend the build stands at says which way it folds
            a, o = d["axis"], d["origin"]
            before = o - out[d["parent"]]["origin"]
            nxt = [out[k]["origin"] for k in kids.get(i, []) if out[k]["kind"] != "slide"]
            after = (nxt[0] if nxt else d["object"].matrix_world @ Vector((0, 0, 1))) - o
            u, v = before - a * before.dot(a), after - a * after.dot(a)
            if u.length > 1e-4 and v.length > 1e-4:
                bend = math.atan2(a.dot(u.cross(v)), u.dot(v))
                if abs(bend) > math.radians(STRAIGHT_STOP):
                    s = 1.0 if bend > 0 else -1.0
                    near, far = s * math.radians(STRAIGHT_STOP) - bend, s * math.radians(FOLD_STOP) - bend
                    lo, hi = min(near, far), max(near, far)
                d["bend"] = bend
        d["lo"], d["hi"] = lo, hi
    return out


class Model:
    """The rig as plain data. dofs: name, parent, kind, mechanism, side, origin, axis, lo, hi (world at the rest
    pose). points: name -> (dof index, or -1 for the root; rest-world position). dirs likewise. rams, hoses: the
    driven mechanisms, each naming two points."""

    def __init__(self, data):
        self.data = data
        self.dofs = data["dofs"]
        self.n = len(self.dofs)
        self.origin = [Vector(d["origin"]) for d in self.dofs]
        self.axis = [Vector(d["axis"]) for d in self.dofs]
        self.parent = [d["parent"] for d in self.dofs]
        self.lo = np.array([d["lo"] for d in self.dofs])
        self.hi = np.array([d["hi"] for d in self.dofs])
        self.index = {d["name"]: i for i, d in enumerate(self.dofs)}
        self.points = {k: (v[0], Vector(v[1])) for k, v in data["points"].items()}
        self.dirs = {k: (v[0], Vector(v[1])) for k, v in data["dirs"].items()}

    @classmethod
    def load(cls, path):
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def save(self, path):
        Path(path).write_text(json.dumps(self.data, indent=1), encoding="utf-8")

    def chain(self, i):
        """The DOF indices from the root down to i."""
        out = []
        while i >= 0:
            out.append(i)
            i = self.parent[i]
        return out[::-1]

    def fk(self, base, q):
        """World matrices of every link: W[i] maps a rest-world point carried by DOF i to where it stands; W[-1]
        (the list's last entry) is the root's, `base`."""
        W = [None] * self.n + [base]
        for i in range(self.n):
            o, a = self.origin[i], self.axis[i]
            if self.dofs[i]["kind"] == "slide":
                local = Matrix.Translation(a * q[i])
            else:
                local = Matrix.Translation(o) @ Matrix.Rotation(q[i], 4, a) @ Matrix.Translation(-o)
            W[i] = W[self.parent[i]] @ local
        return W

    def point(self, W, name):
        i, p = self.points[name]
        return W[i] @ p

    def dir(self, W, name):
        i, d = self.dirs[name]
        return (W[i].to_3x3() @ d).normalized()

    def rams(self, W):
        """The driven rams as a function of the pose: per ram the pin distance, the rod's travel from the built
        pose, how far the rod's inner end stands from the barrel's two ends (both positive: seated), and how far
        the far pin has left the plane the barrel swings in (zero: the eye is in its lug)."""
        out = {}
        for r in self.data["rams"]:
            a, b = self.point(W, r["a"]), self.point(W, r["b"])
            pin = self.dir(W, r["pin"])
            span = b - a
            d = span.length
            travel = d - r["rest"]
            inner = r["inner"] + travel            # the rod's inner end, along the barrel from its base pin
            out[r["name"]] = dict(length=d, travel=travel, bottom=inner - r["barrel"][0], gland=r["barrel"][1] - inner, off_plane=0.0 if r.get("ball_ends") else abs(span.dot(pin)))
        return out

    def hoses(self, W):
        """Per hose, its ends' distance over that at the built pose: the stretch its curve takes."""
        out = {}
        for h in self.data["hoses"]:
            out[h["name"]] = (self.point(W, h["b"]) - self.point(W, h["a"])).length / h["rest"]
        return out


def _bone_of(obj, by_object):
    while obj is not None:
        if obj.name in by_object:
            return by_object[obj.name]
        obj = obj.parent
    return -1


def _split_ram(ram, pin_a, pin_b, inner, ball):
    """Barrel and rod of one kit ram, pinned and tracking each other: about the pin (Locked Track), or freely where
    the eyes are ball ends (Damped Track). `inner`: where the rod's inner end stands along the barrel from the base
    pin at this pose. Returns its record for Model.rams."""
    p = json.loads(ram["kit_params"])
    b, body, ext = p["bore_r"], p["body_len"], p["extension"]
    cut = 1.8 * b + body - 1e-4
    eye = 3.4 * b + body + ext
    world = ram.matrix_world.copy()
    host_a, host_b = pin_a.parent, pin_b.parent
    bm = bmesh.new()
    bm.from_mesh(ram.data)
    rod_faces = [f for f in bm.faces if all(v.co.z > cut for v in f.verts)]
    rod_bm = bmesh.new()
    chrome = bpy.data.materials.get("steel")
    rod_mesh = bpy.data.meshes.new(ram.name + ".rod")
    remap = {}
    for f in rod_faces:
        verts = []
        for v in f.verts:
            if v.index not in remap:
                z = inner if abs(v.co.z - (1.8 * b + body)) < 1e-3 else v.co.z
                remap[v.index] = rod_bm.verts.new((v.co.x, v.co.y, z - eye))
            verts.append(remap[v.index])
        nf = rod_bm.faces.new(verts)
        nf.smooth, nf.material_index = f.smooth, (len(ram.data.materials) if chrome and all(math.hypot(v.co.x, v.co.y) < 0.5 * b for v in f.verts) else f.material_index)
    bmesh.ops.delete(bm, geom=rod_faces, context="FACES")
    bm.to_mesh(ram.data)
    rod_bm.to_mesh(rod_mesh)
    bm.free()
    rod_bm.free()
    for m in ram.data.materials:
        rod_mesh.materials.append(m)
    if chrome:
        rod_mesh.materials.append(chrome)
    rod = bpy.data.objects.new(ram.name + ".rod", rod_mesh)
    bpy.context.scene.collection.objects.link(rod)
    for k in ("kit_socket", "kit_parent_socket", "kit_roll", "kit_close_socket", "kit_close_to", "kit_close_to_socket"):
        if k in ram:
            del ram[k]
    ram.modifiers.clear()
    ram.parent, ram.matrix_parent_inverse = host_a, Matrix.Identity(4)
    ram.matrix_world = world
    rod.parent = host_b
    rod.matrix_world = world @ Matrix.Translation((0, 0, eye))
    for obj, target, track in ((ram, pin_b, "TRACK_Z"), (rod, pin_a, "TRACK_NEGATIVE_Z")):
        c = obj.constraints.new("DAMPED_TRACK" if ball else "LOCKED_TRACK")
        c.target, c.track_axis = target, track
        if not ball:
            c.lock_axis = "LOCK_X"
    return dict(name=ram.name, a=ram.name + ".a", b=ram.name + ".b", pin=ram.name + ".pin", inner=inner, barrel=(1.15 * b, 1.15 * b + body), bore=b)


def _empty(name, parent, world):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 0.05
    bpy.context.scene.collection.objects.link(e)
    e.parent = parent
    e.matrix_world = world
    return e


def build(KB, root, name, hoses=(), declared=(), points=None, dirs=None):
    """Rig the assembly under `root`. hoses: (object name prefix, host a, host b): curves routed in the world from
    a to b. declared: extra DOFs (dofs()). points, dirs: {name: (object, local position or direction)} carried
    into the Model on the bone that moves the object. Returns (armature, Model)."""
    frozen = freeze()
    D = dofs(KB, root, declared)
    by_object = {d["object"].name: i for i, d in enumerate(D)}
    world = {d["object"].name: d["object"].matrix_world.copy() for d in D}
    root_world = root.matrix_world.copy()
    # --- the armature: Root, then a bone per DOF lying along its axis -------------------------------------------------
    data = bpy.data.armatures.new(name + ".rig")
    arm = bpy.data.objects.new(name + ".rig", data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    rb = data.edit_bones.new("Root")
    rb.head, rb.tail = root_world.translation, root_world.translation + Vector((0, 0.6, 0))
    for d in D:
        eb = data.edit_bones.new(d["name"])
        eb.head, eb.tail = d["origin"], d["origin"] + d["axis"] * (0.5 if d["kind"] != "slide" else 0.35)
        eb.parent = data.edit_bones[D[d["parent"]]["name"]] if d["parent"] >= 0 else rb
        eb.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    depth = {}
    for i, d in enumerate(D):
        depth[i] = depth[d["parent"]] + 1 if d["parent"] >= 0 else 0
        pb = arm.pose.bones[d["name"]]
        pb.rotation_mode = "XYZ"
        pb.lock_rotation = (True, d["kind"] == "slide", True)
        pb.lock_location = (True, d["kind"] != "slide", True)
        pb.lock_scale = (True, True, True)
        pb.lock_ik_x, pb.lock_ik_z, pb.lock_ik_y = True, True, d["kind"] == "slide"
        if d["kind"] != "slide":
            pb.use_ik_limit_y, pb.ik_min_y, pb.ik_max_y = True, max(-math.pi, d["lo"]), min(math.pi, d["hi"])
        bone = data.bones[d["name"]]
        bone["dof_kind"], bone["dof_mechanism"], bone["dof_side"] = d["kind"], d["mechanism"], d["side"]
        bone["dof_axis"] = list(d["axis"])
        bone["dof_min"], bone["dof_max"] = (math.degrees(d["lo"]), math.degrees(d["hi"])) if d["kind"] != "slide" else (d["lo"], d["hi"])
        bone["dof_order"], bone["dof_depth"] = i, depth[i]
        bone["dof_rest_roll"] = d.get("rest_roll", 0.0)
    # --- parts: each moving part on its bone, everything it carries rigid under it -----------------------------------
    for obj, bone in [(root, "Root")] + [(d["object"], d["name"]) for d in D]:
        w = root_world if obj is root else world[obj.name]
        for k in ("kit_socket", "kit_parent_socket", "kit_roll"):
            if k in obj:
                del obj[k]
        obj.parent, obj.parent_type, obj.parent_bone = arm, "BONE", bone
        bpy.context.view_layer.update()
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.matrix_world = w
    bpy.context.view_layer.update()
    md = dict(name=name, root=list(root_world.translation), points={}, dirs={}, rams=[], hoses=[],
              dofs=[dict(name=d["name"], parent=d["parent"], kind=d["kind"], mechanism=d["mechanism"], side=d["side"], origin=list(d["origin"]), axis=list(d["axis"]),
                         lo=d["lo"], hi=d["hi"], depth=depth[i]) for i, d in enumerate(D)])
    for key, (obj, local) in (points or {}).items():
        md["points"][key] = (_bone_of(obj, by_object), list(obj.matrix_world @ Vector(local)))
    for key, (obj, local) in (dirs or {}).items():
        md["dirs"][key] = (_bone_of(obj, by_object), list((obj.matrix_world.to_3x3() @ Vector(local)).normalized()))
    # --- rams: every kit ram, between the lug it is pinned on and the lug it closes on. Its barrel and stroke are sized
    # to the range of the joints it spans (the kit ram was sized for one pose); where no ram between those pins covers the
    # joints' limits, the limits are drawn in to what it covers: the ram is what stops the joint -------------------------
    pending = []
    for ram in [o for o in bpy.context.scene.objects if o.get("kit_part") == "ram"]:
        lug_a, lug_b = ram.parent, ram.get("kit_close_to")
        if lug_b is None:
            continue                                                   # a ram that never closed drives nothing: it stays rigid on its lug
        sa, sb = _sockets(KB, lug_a)["pivot"][0], _sockets(KB, lug_b)["pivot"][0]
        pin_a = _empty(ram.name + ".pinA", lug_a, lug_a.matrix_world @ sa)
        pin_b = _empty(ram.name + ".pinB", lug_b, lug_b.matrix_world @ sb)
        bpy.context.view_layer.update()
        ia, ib = _bone_of(lug_a, by_object), _bone_of(lug_b, by_object)
        md["points"][ram.name + ".a"] = (ia, list(pin_a.matrix_world.translation))
        md["points"][ram.name + ".b"] = (ib, list(pin_b.matrix_world.translation))
        md["dirs"][ram.name + ".pin"] = (ia, list(ram.matrix_world.col[0].xyz.normalized()))
        pending.append((ram, pin_a, pin_b, ia, ib))
    for ram, pin_a, pin_b, ia, ib in pending:
        m = Model(md)
        ca, cb = m.chain(ia), m.chain(ib)
        span = [j for j in ca + cb if (j in ca) != (j in cb)]         # the joints between the two pins
        bore = json.loads(ram["kit_params"])["bore_r"]
        pin = Vector(md["dirs"][ram.name + ".pin"][1])
        ball = any(abs(m.axis[j].dot(pin)) < 0.999 for j in span)      # a joint across the pin: the eyes are ball ends
        rest = (m.point(m.fk(Matrix.Identity(4), np.zeros(m.n)), ram.name + ".b") - m.point(m.fk(Matrix.Identity(4), np.zeros(m.n)), ram.name + ".a")).length

        def reach():
            ds = []
            grids = [np.linspace(md["dofs"][j]["lo"], md["dofs"][j]["hi"], 9) for j in span]
            for combo in np.array(np.meshgrid(*grids)).T.reshape(-1, len(span)):
                q = np.zeros(m.n)
                q[span] = combo
                W = m.fk(Matrix.Identity(4), q)
                ds.append((m.point(W, ram.name + ".b") - m.point(W, ram.name + ".a")).length)
            return min(ds), max(ds)
        drawn = 1.0
        for _ in range(40):
            d_min, d_max = reach()
            body = d_min - 3.4 * bore - 0.02                           # closed, the rod eye stands on the gland: the longest barrel these pins admit
            if d_max - d_min <= body - bore:
                break
            drawn *= 0.94
            for j in span:
                md["dofs"][j]["lo"] *= 0.94
                md["dofs"][j]["hi"] *= 0.94
                md["dofs"][j]["stopped_by"] = "ram"
        bpy.ops.brokkr_kitbash.set_params(object_name=ram.name, params=f"body_len={body:.6g}; extension={rest - 3.4 * bore - body:.6g}")
        bpy.context.view_layer.update()
        rec = _split_ram(ram, pin_a, pin_b, inner=1.65 * bore + (rest - d_min), ball=ball)
        rec.update(rest=rest, stroke=(d_min - rest, d_max - rest), spans=[md["dofs"][j]["name"] for j in span], ball_ends=ball, limits_drawn_to=drawn)
        md["rams"].append(rec)
    for d in md["dofs"]:                                               # the limits as the rams left them, on the bones
        if d.get("stopped_by"):
            pb, bone = arm.pose.bones[d["name"]], data.bones[d["name"]]
            pb.ik_min_y, pb.ik_max_y = d["lo"], d["hi"]
            bone["dof_min"], bone["dof_max"], bone["dof_stopped_by"] = math.degrees(d["lo"]), math.degrees(d["hi"]), "ram"
    # --- hoses: ends hooked to their hosts, the middle to an empty halfway ----------------------------------------------
    for prefix, host_a, host_b in hoses:
        ia, ib = _bone_of(host_a, by_object), _bone_of(host_b, by_object)
        for obj in [o for o in bpy.context.scene.objects if o.name.startswith(prefix) and o.parent is None]:
            if obj.type == "MESH":                                     # the ferrules: one mesh for both ends; each end goes with its host
                mid = sum((obj.matrix_world @ v.co for v in obj.data.vertices), Vector()) / max(1, len(obj.data.vertices))
                ca, cb = host_a.matrix_world.translation, host_b.matrix_world.translation
                bm = bmesh.new()
                bm.from_mesh(obj.data)
                seen, far = set(), []
                for v in bm.verts:
                    if v.index in seen:
                        continue
                    island, stack = [], [v]
                    seen.add(v.index)
                    while stack:
                        x = stack.pop()
                        island.append(x)
                        for e in x.link_edges:
                            y = e.other_vert(x)
                            if y.index not in seen:
                                seen.add(y.index)
                                stack.append(y)
                    c = sum((x.co for x in island), Vector()) / len(island)
                    far.append((island, c))
                curve = bpy.data.objects.get(obj.name[:-len(".ferrules")])
                pts = curve.data.splines[0].bezier_points if curve else None
                end = curve.matrix_world @ pts[-1].co if curve else cb
                start = curve.matrix_world @ pts[0].co if curve else ca
                move = [x for island, c in far if (c - end).length < (c - start).length for x in island]
                other = bpy.data.objects.new(obj.name + ".b", bpy.data.meshes.new(obj.name + ".b"))
                bpy.context.scene.collection.objects.link(other)
                bm2 = bm.copy()
                keep = {x.index for x in move}
                bmesh.ops.delete(bm, geom=move, context="VERTS")
                bm2.verts.ensure_lookup_table()
                bmesh.ops.delete(bm2, geom=[x for x in bm2.verts if x.index not in keep], context="VERTS")
                bm.to_mesh(obj.data)
                bm2.to_mesh(other.data)
                bm.free()
                bm2.free()
                for m in obj.data.materials:
                    other.data.materials.append(m)
                for o, host in ((obj, host_a), (other, host_b)):
                    w = o.matrix_world.copy()
                    o.parent = host
                    o.matrix_world = w
                continue
            if obj.type != "CURVE":
                continue
            pts = obj.data.splines[0].bezier_points
            n = len(pts)
            pa, pb = obj.matrix_world @ pts[0].co, obj.matrix_world @ pts[-1].co
            ea = _empty(obj.name + ".endA", host_a, Matrix.Translation(pa))
            eb = _empty(obj.name + ".endB", host_b, Matrix.Translation(pb))
            em = _empty(obj.name + ".mid", None, Matrix.Identity(4))
            for target, influence in ((ea, 1.0), (eb, 0.5)):
                c = em.constraints.new("COPY_TRANSFORMS")
                c.target, c.influence = target, influence
            bpy.context.view_layer.update()
            for hook, e, which in (("A", ea, [0]), ("B", eb, [n - 1]), ("M", em, list(range(1, n - 1)))):
                if not which:
                    continue
                mod = obj.modifiers.new("Hose" + hook, "HOOK")
                mod.object = e
                mod.vertex_indices_set([3 * k + j for k in which for j in range(3)])
                mod.matrix_inverse = e.matrix_world.inverted() @ obj.matrix_world
            md["points"][obj.name + ".a"] = (ia, list(pa))
            md["points"][obj.name + ".b"] = (ib, list(pb))
            md["hoses"].append(dict(name=obj.name, a=obj.name + ".a", b=obj.name + ".b", rest=(pb - pa).length))
    bpy.context.view_layer.update()
    md["frozen"] = frozen
    return arm, Model(md)


def apply(arm, model, base, q, frame):
    """Key one solved pose: Root's matrix and each DOF bone's one free channel."""
    rb = arm.pose.bones["Root"]
    rb.matrix = base @ arm.data.bones["Root"].matrix_local
    rb.rotation_mode = "QUATERNION"
    rb.keyframe_insert("location", frame=frame)
    rb.keyframe_insert("rotation_quaternion", frame=frame)
    for i, d in enumerate(model.dofs):
        pb = arm.pose.bones[d["name"]]
        if d["kind"] == "slide":
            pb.location = (0.0, q[i], 0.0)
            pb.keyframe_insert("location", index=1, frame=frame)
        else:
            pb.rotation_euler = (0.0, q[i], 0.0)
            pb.keyframe_insert("rotation_euler", index=1, frame=frame)


def census(model):
    """{mechanism: bone count} and the lines of the rig's table."""
    count = {}
    for d in model.dofs:
        count[d["mechanism"]] = count.get(d["mechanism"], 0) + 1
    lines = [f"{d['depth']} {d['name']:22s} {d['kind']:6s} {d['mechanism']:15s} axis ({d['axis'][0]:+.2f} {d['axis'][1]:+.2f} {d['axis'][2]:+.2f})  "
             + (f"{math.degrees(d['lo']):+7.1f} .. {math.degrees(d['hi']):+6.1f} deg" if d["kind"] != "slide" else f"{d['lo']:+.2f} .. {d['hi']:+.2f} m") for d in model.dofs]
    return count, lines
