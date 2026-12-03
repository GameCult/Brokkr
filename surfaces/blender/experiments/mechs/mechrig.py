"""Rig from the build: an armature with one bone per mechanical degree of freedom of a kitbash assembly, one
skinned mesh derived from the assembly, and the driven mechanisms (rams, hoses) as plain functions of the pose,
baked into bone keys. The assembly itself is read, never changed: it keeps its modifiers, its kit connections
and its parents, so it can be rebuilt (set_params, roll, attach) and rigged again.

Tools (more than one mech uses each):

  dofs(root)             the assembly's degrees of freedom, read from its kit connections: a pivot connection is a
                         hinge, what sits on a slew ring's top is a slew, a barrel on a flange is a recoil slide. A
                         ram is no DOF (its pins are closed by the loop it drives); a lug, a bolted flange and every
                         loose seat are rigid. Axis: the parent socket's z. Limits: LIMITS by mechanism, since the
                         kit stores none (a knee or an elbow stops at straight, found from the build's geometry).
  build(root, ...)       the derived rig (torque links, `scissors`, get a driven bone per arm as rams do), in the collection <name>.rig: the armature (Root, one bone per DOF lying
                         along its axis, and per ram a barrel bone on its base pin and a rod bone on its far pin),
                         and <name>.mesh, every visible part's evaluated mesh joined and weighted: a rigid part
                         wholly to the bone that carries it, a ram's barrel and rod to their bones, a hose blended
                         between the bones on either side of each joint it crosses. Axis, limits, order and
                         mechanism are written on each DOF bone as custom properties and as its IK lock and limit
                         fields (the shape Aetheria's ShipJoint is copied from). The assembly is moved, unchanged,
                         into the collection <name>.build (hidden from render). Returns (armature, Model).
                         A feet.py toe ram (a feet_ram record on the segment it drives) is read as a kit ram is:
                         two driven bones on its pins, its drawn barrel and rod skinned to them (_toe_ram_weights).
  unrig(name)            removes the derived rig, so a changed assembly can be rigged again.
  fingerprint(objects)   what build() must leave alone, to compare before and after.
  Model                  the same rig as plain data (model.json): what a runtime needs. fk(base, q) is the pose;
                         rams(W), hoses(W) and driven(W) are the driven mechanisms as plain functions of the pose:
                         a ram's seat margins, a hose's length and bow, and the transform of every driven bone.
  apply(arm, model, base, q, frame)   keys one solved pose: Root and each DOF bone's one free channel. The driven
                         bones are not keyed: they are records (Model.data rams, struts, hoses) solved from the
                         pose every frame, here by pose(), in a game by its runtime. bake=True keys them too, which
                         is only for a format that carries nothing but keys (the glTF round trip).
  pose(arm, model, base, q)   sets the driven bones for one pose, unkeyed: the per-frame solve, in Blender.
  Model.strut_step       a load strut's compliance: an oleo (a gas spring and an orifice) under the load its leg
                         carries, stepped a frame at a time. The strut is a slide DOF of its own in the leg; its
                         record (struts) is the kit joint record's: travel (limits), hertz, damping_ratio.

A ram: the barrel bone stands on the base pin and points at the far pin, the rod bone stands on the far pin and
points back, each turned the shortest way from where its host carries it (about the pin for pin ends, freely for
ball ends), so the rod slides in the barrel. A hose: its centreline is sampled, each sample weighted by where it
stands along the hose against the joints it crosses (a smooth step `blend` either side of the point nearest the
joint's axis), and the mesh takes its nearest sample's weights; posed, it is plain linear blend skinning.
"""
import json
import math
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

FOOT_PARTS = ("foot", "talon", "trident", "foot_core")
# degrees about the rest pose, by mechanism. The kit has no limit field: these are this module's, stated per bone.
LIMITS = {"hip": (-60, 60), "hip yaw": (-35, 35), "knee": (-100, 100), "ankle": (-40, 40), "ankle roll": (-20, 20), "waist": (-110, 110), "shoulder slew": (-100, 100),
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
                "slide" if (ptype == "slide" or (ptype == "flange" and part == "barrel")) else None
            if kind:
                d = dict(name=obj.name, object=obj, kind=kind, origin=frame.translation.copy(), axis=frame.col[2].xyz.normalized(), rest_roll=float(obj.get("kit_roll", 0.0)))
                if ptype == "slide":                 # the kit's prismatic joint: its record states travel, label and compliance
                    value = float(obj.get("kit_slide", 0.0))
                    d.update(mechanism=str(obj.get("kit_mechanism", "slide")), lo=float(obj["kit_min"]) - value, hi=float(obj["kit_max"]) - value)
                    if obj.get("kit_compliance"):
                        d["compliance"] = json.loads(obj["kit_compliance"])
                elif kind == "slide":
                    length = float(json.loads(obj["kit_params"])["length"])
                    d.update(mechanism="recoil slide", lo=-0.14 * length, hi=0.0)
                elif kind == "hinge" and "kit_min" in obj and obj.get("kit_mechanism"):      # a pin whose connection states its record (a toe): the kit's limits, about the built roll
                    d.update(mechanism=str(obj["kit_mechanism"]).replace("_", " "), lo=math.radians(float(obj["kit_min"]) - d["rest_roll"]), hi=math.radians(float(obj["kit_max"]) - d["rest_roll"]))
        if d is not None:
            d.update(parent=parent, side=d.get("side", _side(obj.name)), object=obj)
            out.append(d)
            here = len(out) - 1
        for child in obj.children:
            walk(child, here)

    for r in (root if isinstance(root, (list, tuple)) else [root]):          # lineup: a mech whose kit chains hang from more than one root
        walk(r, -1)
    for i, d in enumerate(out):      # mechanism: what the joint is, from the parts that make it
        if "mechanism" in d:
            continue
        obj = d["object"]
        part, sock, ppart = obj["kit_part"], obj["kit_socket"], obj.parent["kit_part"]
        grand = obj.parent.parent["kit_part"] if obj.parent.parent is not None and "kit_part" in obj.parent.parent else ""
        if d["kind"] == "slew":
            d["mechanism"] = "hip" if part in ("thigh", "hip_stub") else "hip yaw" if part == "shank" else "waist" if part == "chassis" else ("shoulder slew" if grand == "chassis" else "arm twist") if part == "yoke" else "slew"
        elif part in FOOT_PARTS:
            d["mechanism"] = "ankle roll" if sock == "tongue_roll" else "ankle"
        elif part == "cross":
            d["mechanism"] = "ankle"
        elif part in ("link", "strut_shin"):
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

    def hose_points(self, W, h):
        """A hose's centreline at a pose: each sample skinned between its bones."""
        out = []
        for p, w in zip(h["pts"], h["w"]):
            p = Vector(p)
            out.append(sum((W[b] @ p * wk for b, wk in zip(h["bones"], w) if wk), Vector()))
        return out

    def hoses(self, W):
        """The hoses as a function of the pose: per hose its length over its built length (1: it neither
        stretched nor was squeezed), its ends' distance over that built, its bow (how far it stands off the
        straight line between its ends, in metres) and its tightest bend radius over its own radius."""
        out = {}
        for h in self.data["hoses"]:
            P = self.hose_points(W, h)
            length = sum((b - a).length for a, b in zip(P, P[1:]))
            chord = P[-1] - P[0]
            c = chord.normalized() if chord.length > 1e-9 else Vector((0, 0, 1))
            bow = max(((p - P[0]) - c * (p - P[0]).dot(c)).length for p in P)
            tight = 1e9
            for a, b, d in zip(P, P[2:], P[4:]):
                u, v = b - a, d - b
                area = u.cross(v).length
                if area > 1e-12:
                    tight = min(tight, u.length * v.length * (d - a).length / (2 * area))
            out[h["name"]] = dict(stretch=length / h["rest_len"], chord=chord.length / h["rest_chord"], bow=bow, bend=tight / h["radius"])
        return out

    def strut_step(self, state, loads, dt):
        """One frame of every load strut, an aircraft oleo: `loads` {strut: the load it carries, in weights of the
        mass it carries}; `state` {strut: [compression, rate]}, kept by the caller between frames (strut_rest gives
        the settled state under a load). From the joint record: `hertz` is the strut's natural frequency about full
        extension, `damping_ratio` its damping there, `travel` its stroke. The spring is a gas column a little
        longer than the stroke, compressed polytropically (exponent 1.3), so it stiffens toward the stop and never
        strikes it; the damping is the orifice's, 1.3 times as heavy on the recoil as on the compression, so it settles
        without bouncing. Returns {strut: compression in metres}."""
        out = {}
        for st in self.data["struts"]:
            x, v = state.setdefault(st["name"], [0.0, 0.0])
            w, column = 2 * math.pi * st["hertz"], 1.15 * st["travel"]
            for _ in range(16):
                h = dt / 16
                spring = w * w * column * ((1.0 - x / column) ** -1.3 - 1.0) / 1.3
                c = 2 * st["damping_ratio"] * w * (1.3 if v < 0 else 1.0)
                v += h * (9.81 * loads.get(st["name"], 0.0) - spring - c * v)
                x += h * v
                if x < 0.0 or x > st["travel"]:
                    x, v = min(max(x, 0.0), st["travel"]), 0.0
            state[st["name"]] = [x, v]
            out[st["name"]] = x
        return out

    def strut_rest(self, loads):
        """{strut: [compression, 0]}: each strut settled under its load, the state strut_step starts from."""
        state = {}
        for st in self.data["struts"]:
            w, column = 2 * math.pi * st["hertz"], 1.15 * st["travel"]
            x = column * (1.0 - (1.0 + 1.3 * 9.81 * loads.get(st["name"], 0.0) / (w * w * column)) ** (-1 / 1.3))
            state[st["name"]] = [min(x, st["travel"]), 0.0]
        return state

    def apex(self, W, sc):
        """Where a pair of torque links meets: `arm` from each of its two pins, on the side `out` points to."""
        a, b, o = self.point(W, sc["a"]), self.point(W, sc["b"]), self.dir(W, sc["out"])
        u = b - a
        d = u.length
        u = u / d
        return (a + b) / 2 + (o - u * o.dot(u)).normalized() * math.sqrt(max(sc["arm"] ** 2 - (d / 2) ** 2, 0.0))

    def driven(self, W):
        """{bone: the world transform of what it carries, from the built pose} for every driven bone: a function
        of the pose alone. apply() keys it; a runtime evaluates it or plays the keys."""
        out = {}
        for r in self.data["rams"]:
            ia, a0 = self.points[r["a"]]
            ib, b0 = self.points[r["b"]]
            a, b = W[ia] @ a0, W[ib] @ b0
            want = (b - a).normalized()
            d0 = (b0 - a0).normalized()
            for bone, link, p0, p in ((r["barrel_bone"], ia, a0, a), (r["rod_bone"], ib, b0, b)):
                carried = W[link].to_3x3()
                turn = (carried @ d0).rotation_difference(want).to_matrix()
                out[bone] = Matrix.Translation(p) @ (turn @ carried).to_4x4() @ Matrix.Translation(-p0)
        if self.data.get("scissors"):
            W0 = self.fk(Matrix.Identity(4), np.zeros(self.n))
            for sc in self.data["scissors"]:                     # each arm turns on its pin until it points at the apex
                c0, c = self.apex(W0, sc), self.apex(W, sc)
                for bone, key in ((sc["upper_bone"], sc["a"]), (sc["lower_bone"], sc["b"])):
                    link, p0 = self.points[key]
                    p, carried = W[link] @ p0, W[link].to_3x3()
                    turn = (carried @ (c0 - p0).normalized()).rotation_difference((c - p).normalized()).to_matrix()
                    out[bone] = Matrix.Translation(p) @ (turn @ carried).to_4x4() @ Matrix.Translation(-p0)
        return out


def _bone_of(obj, by_object):
    while obj is not None:
        if obj.name in by_object:
            return by_object[obj.name]
        obj = obj.parent
    return -1


def fingerprint(objects):
    """What rigging must leave alone, per object: its parent, its modifiers, its kit properties, where it stands
    and its own mesh's size."""
    out = {}
    for o in objects:
        props = {k: (o[k].name if hasattr(o[k], "name") else str(o[k])) for k in o.keys() if k.startswith("kit_")}
        out[o.name] = (o.parent.name if o.parent else None, o.parent_type, tuple(m.type for m in o.modifiers), tuple(sorted(props.items())),
                       tuple(round(v, 5) for row in o.matrix_world for v in row), len(o.data.vertices) if o.type == "MESH" else 0, tuple(c.type for c in o.constraints))
    return out


def unrig(name):
    """Remove the derived rig <name>.rig (armature, mesh). The assembly in <name>.build is untouched."""
    coll = bpy.data.collections.get(name + ".rig")
    if coll is None:
        return 0
    n = 0
    for o in list(coll.objects):
        data = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if data is not None and data.users == 0:
            (bpy.data.meshes if isinstance(data, bpy.types.Mesh) else bpy.data.armatures).remove(data)
        n += 1
    bpy.data.collections.remove(coll)
    return n


def _copy(obj, deps, name):
    """A mesh object standing in the world as `obj` is evaluated: modifiers applied on the copy, not the source."""
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(deps), depsgraph=deps)
    mesh.name = name
    mesh.transform(obj.matrix_world)
    if obj.matrix_world.to_3x3().determinant() < 0:
        mesh.flip_normals()
    out = bpy.data.objects.new(name, mesh)
    return out


def _weigh(obj, weights):
    """weights: {bone name: [(vertex index, weight)] or None for every vertex at 1}."""
    for bone, rows in weights.items():
        g = obj.vertex_groups.new(name=bone)
        if rows is None:
            g.add(range(len(obj.data.vertices)), 1.0, "REPLACE")
        else:
            by_w = {}
            for i, w in rows:
                if w > 1e-4:
                    by_w.setdefault(round(w, 4), []).append(i)
            for w, idx in by_w.items():
                g.add(idx, w, "REPLACE")


def _centreline(curve, step=0.02):
    """A hose curve's centreline in the world, and each point's distance along it."""
    pts = []
    from mathutils.geometry import interpolate_bezier
    bp = curve.data.splines[0].bezier_points
    for a, b in zip(bp, list(bp)[1:]):
        n = max(8, int((b.co - a.co).length / step))
        seg = interpolate_bezier(a.co, a.handle_right, b.handle_left, b.co, n + 1)
        pts += [curve.matrix_world @ q for q in (seg if not pts else seg[1:])]
    s = [0.0]
    for a, b in zip(pts, pts[1:]):
        s.append(s[-1] + (b - a).length)
    return pts, s


def _smooth(r):
    r = min(1.0, max(0.0, r))
    return r * r * (3 - 2 * r)


def hose_weights(model, ia, ib, pts, s, blend):
    """The bones a hose from link ia to link ib is skinned to, and each centreline point's weights over them. It
    crosses the joints between the two links in order; at each, the weight steps smoothly from the bone before to
    the bone after over `blend` metres either side of the point nearest the joint's axis (None: over its whole
    length)."""
    ca, cb = model.chain(ia) if ia >= 0 else [], model.chain(ib) if ib >= 0 else []
    common = [j for j in ca if j in cb]
    up = [j for j in reversed(ca) if j not in common]            # joints climbed from a's link: each leads to its parent's link
    down = [j for j in cb if j not in common]                    # joints descended to b's link: each leads to its own link
    bones, joints = [ia], []
    for j in up:
        bones.append(model.parent[j])
        joints.append(j)
    for j in down:
        bones.append(j)
        joints.append(j)
    L = s[-1]
    steps = []
    for j in joints:
        o, a = model.origin[j], model.axis[j]
        k = min(range(len(pts)), key=lambda i: ((pts[i] - o) - a * (pts[i] - o).dot(a)).length + 0.05 * (pts[i] - o).length)
        steps.append((s[k], blend) if blend else (0.5 * L, 0.5 * L))
    W = []
    for si in s:
        sig = [1.0] + [_smooth((si - (c - b)) / (2 * b)) for c, b in steps]
        w = []
        for k in range(len(bones)):
            x = sig[k]
            for m in range(k + 1, len(bones)):
                x *= 1.0 - sig[m]
            w.append(x)
        W.append(w)
    return bones, W, joints


def _toe_ram_weights(mesh, r, md, soft):
    """Weights for one drawn piece of a toe ram (a mesh in the world at the built pose): each connected piece goes to the
    barrel bone if it stands on the barrel (its middle short of the gland) and to the rod bone if beyond it; the rod's
    inner end is drawn back into the barrel so it never shows; a boot (`soft`) is blended from the gland to the rod's
    end, so it stretches with the stroke."""
    a, b = Vector(md["points"][r["a"]][1]), Vector(md["points"][r["b"]][1])
    u, end = (b - a).normalized(), r["barrel"][1]
    s = [(v.co - a).dot(u) for v in mesh.vertices]
    if soft:
        lo, hi = min(s), max(s)
        w = [min(1.0, max(0.0, (x - lo) / max(hi - lo, 1e-6))) for x in s]
        return {r["rod_bone"]: list(enumerate(w)), r["barrel_bone"]: [(i, 1.0 - x) for i, x in enumerate(w)]}
    label = list(range(len(mesh.vertices)))

    def find(i):
        while label[i] != i:
            label[i] = label[label[i]]
            i = label[i]
        return i
    for e in mesh.edges:
        i, j = find(e.vertices[0]), find(e.vertices[1])
        if i != j:
            label[max(i, j)] = min(i, j)
    pieces = {}
    for i in range(len(label)):
        pieces.setdefault(find(i), []).append(i)
    rod = []
    for idx in pieces.values():
        if sum(s[i] for i in idx) / len(idx) > end:
            rod += idx
            if min(s[i] for i in idx) < end and max(s[i] for i in idx) < r["rest"] - 0.2 * r["bore"]:       # the rod itself: its inner end goes down the barrel
                for i in idx:
                    if s[i] < end:
                        mesh.vertices[i].co += u * (r["inner"] - s[i])
    rod_set = set(rod)
    return {r["rod_bone"]: [(i, 1.0) for i in rod], r["barrel_bone"]: [(i, 1.0) for i in range(len(label)) if i not in rod_set]}


def build(KB, root, name, hoses=(), declared=(), points=None, dirs=None, scissors=()):
    """Rig the assembly under `root`, deriving, not changing. hoses: (object name prefix, host a, host b, blend):
    curves routed in the world from a to b (hose_weights). declared: extra DOFs (dofs()). points, dirs: {name:
    (object, local position or direction)} carried into the Model on the bone that moves the object.
    A load strut is not named here: it is any slide whose kit joint record carries a compliance block.
    scissors: torque links, [{name, upper, lower (objects), a, b ((object, local pin)), out ((object, local
    direction)), arm}]: two arms of length `arm` pinned at a and b, meeting at an apex on the `out` side; each arm
    gets a driven bone on its pin that points at the apex (Model.driven).
    Returns (armature, Model)."""
    scene = bpy.context.scene
    unrig(name)
    bpy.context.view_layer.update()
    source = [o for o in scene.objects]
    before = fingerprint(source)
    D = dofs(KB, root, declared)
    by_object = {d["object"].name: i for i, d in enumerate(D)}
    root_world = (root[0] if isinstance(root, (list, tuple)) else root).matrix_world.copy()
    rig = bpy.data.collections.new(name + ".rig")
    scene.collection.children.link(rig)
    depth = {}
    for i, d in enumerate(D):
        depth[i] = depth[d["parent"]] + 1 if d["parent"] >= 0 else 0
    md = dict(name=name, root=list(root_world.translation), points={}, dirs={}, rams=[], hoses=[], driven=[], struts=[],
              dofs=[dict(name=d["name"], parent=d["parent"], kind=d["kind"], mechanism=d["mechanism"], side=d["side"], origin=list(d["origin"]), axis=list(d["axis"]),
                         lo=d["lo"], hi=d["hi"], depth=depth[i], **({"compliance": d["compliance"]} if "compliance" in d else {})) for i, d in enumerate(D)])
    for d in md["dofs"]:                                                # load struts: every slide whose joint record carries a compliance block
        if d.get("compliance"):
            md["struts"].append(dict(name=d["name"], side=d["side"], dof=d["name"], travel=-d["lo"], hertz=d["compliance"]["hertz"], damping_ratio=d["compliance"]["damping_ratio"],
                                     doc="an oleo: travel is the slide's limits; hertz and damping_ratio are its joint record's compliance block (Model.strut_step)"))
    for key, (obj, local) in (points or {}).items():
        md["points"][key] = (_bone_of(obj, by_object), list(obj.matrix_world @ Vector(local)))
    for key, (obj, local) in (dirs or {}).items():
        md["dirs"][key] = (_bone_of(obj, by_object), list((obj.matrix_world.to_3x3() @ Vector(local)).normalized()))
    # --- rams: every kit ram, between the lug it is pinned on and the lug it closes on. Its barrel and stroke are sized
    # to the range of the joints it spans (the kit ram was sized for one pose); where no ram between those pins covers the
    # joints' limits, the limits are drawn in to what it covers: the ram is what stops the joint -------------------------
    def sockets(obj):
        _, built = KB.built_part(obj)
        return {s["name"]: Matrix(s["matrix"].tolist()) for s in built.sockets}
    pending, ram_objects = [], {}
    for ram in [o for o in source if o.get("kit_part") == "ram"]:
        lug_a, lug_b = ram.parent, ram.get("kit_close_to")
        if lug_b is None:
            continue                                                   # a ram that never closed drives nothing: it stays rigid on its lug
        pa, pb = (lug_a.matrix_world @ sockets(lug_a)["pivot"]).translation, (lug_b.matrix_world @ sockets(lug_b)["pivot"]).translation
        ia, ib = _bone_of(lug_a, by_object), _bone_of(lug_b, by_object)
        md["points"][ram.name + ".a"] = (ia, list(pa))
        md["points"][ram.name + ".b"] = (ib, list(pb))
        md["dirs"][ram.name + ".pin"] = (ia, list(ram.matrix_world.col[0].xyz.normalized()))
        pending.append((ram, ia, ib, pa, pb))
    for ram, ia, ib, pa, pb in pending:
        m = Model(md)
        ca, cb = m.chain(ia), m.chain(ib)
        span = [j for j in ca + cb if (j in ca) != (j in cb)]         # the joints between the two pins
        bore = json.loads(ram["kit_params"])["bore_r"]
        pin = Vector(md["dirs"][ram.name + ".pin"][1])
        ball = any(abs(m.axis[j].dot(pin)) < 0.999 for j in span if md["dofs"][j]["kind"] != "slide" or abs(m.axis[j].dot(pin)) > 0.02)      # a joint across the pin (or a slide along it): the eyes are ball ends
        rest = (pb - pa).length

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
                if md["dofs"][j].get("compliance"):                    # a load strut's travel is its record's: the ram is sized to it, never it to the ram
                    continue
                md["dofs"][j]["lo"] *= 0.94
                md["dofs"][j]["hi"] *= 0.94
                md["dofs"][j]["stopped_by"] = "ram"
        ext = rest - 3.4 * bore - body
        inner = 1.65 * bore + (rest - d_min)                           # the rod's inner end, along the barrel from the base pin
        md["rams"].append(dict(name=ram.name, a=ram.name + ".a", b=ram.name + ".b", pin=ram.name + ".pin", inner=inner, barrel=(1.15 * bore, 1.15 * bore + body), bore=bore, body=body, extension=ext,
                               rest=rest, stroke=(d_min - rest, d_max - rest), spans=[md["dofs"][j]["name"] for j in span], ball_ends=ball, limits_drawn_to=drawn,
                               barrel_bone=ram.name + ".barrel", rod_bone=ram.name + ".rod"))
        ram_objects[ram.name] = md["rams"][-1]
    # --- toe rams: every feet.py ram, read from its record (feet_ram, on the segment it drives, in the frame of the part
    # before the joint). The pins and the barrel are the record's (ram core: from_record, pose, barrel_length); the bones
    # are a kit ram's. Its drawn pieces (feet.Foot.draw_rams) are skinned below, by where each stands along the ram.
    drawn_ram = {}
    for seg in [o for o in source if o.get("feet_ram")]:
        from brokkr_kitbash import ram as RAM
        mech, body = RAM.from_record(json.loads(seg["feet_ram"]))
        driver, rname = seg.parent, seg.name + ".ram"
        frame = driver.matrix_world
        at = RAM.pose(mech, float(seg.get("kit_roll", 0.0)))
        pa, pb = frame @ Vector(at.base[0]), frame @ Vector(at.eye[0])
        ia, ib = _bone_of(driver, by_object), _bone_of(seg, by_object)
        if ia == ib:
            continue                                                   # the segment is no DOF of this rig: its ram stays rigid on it
        md["points"][rname + ".a"], md["points"][rname + ".b"] = (ia, list(pa)), (ib, list(pb))
        md["dirs"][rname + ".pin"] = (ia, list((frame.to_3x3() @ Vector(mech.axis)).normalized()))
        ends = RAM.pose(mech, (mech.lo, mech.hi)).L
        barrel, rest = RAM.barrel_length(mech, body), float(at.L[0])
        md["rams"].append(dict(name=rname, a=rname + ".a", b=rname + ".b", pin=rname + ".pin", inner=rest - body.e_b - barrel, barrel=(body.back, body.back + barrel), bore=body.bore, body=barrel,
                               extension=float(RAM.extension(mech, body, float(seg.get("kit_roll", 0.0)))[0]), rest=rest, stroke=(float(min(ends)) - rest, float(max(ends)) - rest),
                               spans=[md["dofs"][ib]["name"]], ball_ends=False, limits_drawn_to=1.0, barrel_bone=rname + ".barrel", rod_bone=rname + ".rod", record="feet_ram"))
        drawn_ram[seg.name] = md["rams"][-1]
    scissor_bone = {}
    for sc in scissors:
        md["points"][sc["name"] + ".a"] = (_bone_of(sc["a"][0], by_object), list(sc["a"][0].matrix_world @ Vector(sc["a"][1])))
        md["points"][sc["name"] + ".b"] = (_bone_of(sc["b"][0], by_object), list(sc["b"][0].matrix_world @ Vector(sc["b"][1])))
        md["dirs"][sc["name"] + ".out"] = (_bone_of(sc["out"][0], by_object), list((sc["out"][0].matrix_world.to_3x3() @ Vector(sc["out"][1])).normalized()))
        md.setdefault("scissors", []).append(dict(name=sc["name"], a=sc["name"] + ".a", b=sc["name"] + ".b", out=sc["name"] + ".out", arm=sc["arm"], upper_bone=sc["name"] + ".upper", lower_bone=sc["name"] + ".lower"))
        scissor_bone[sc["upper"].name], scissor_bone[sc["lower"].name] = sc["name"] + ".upper", sc["name"] + ".lower"
    # --- the armature: Root, a bone per DOF lying along its axis, two bones per ram ------------------------------------
    data = bpy.data.armatures.new(name + ".rig")
    arm = bpy.data.objects.new(name + ".rig", data)
    rig.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    rb = data.edit_bones.new("Root")
    rb.head, rb.tail = root_world.translation, root_world.translation + Vector((0, 0.6, 0))
    for d in D:
        eb = data.edit_bones.new(d["name"])
        eb.head, eb.tail = d["origin"], d["origin"] + d["axis"] * (0.5 if d["kind"] != "slide" else 0.35)
        eb.parent = data.edit_bones[D[d["parent"]]["name"]] if d["parent"] >= 0 else rb
        eb.use_connect = False
    for r in md["rams"]:
        (ia, pa), (ib, pb) = md["points"][r["a"]], md["points"][r["b"]]
        pa, pb = Vector(pa), Vector(pb)
        for bone, link, p, q in ((r["barrel_bone"], ia, pa, pb), (r["rod_bone"], ib, pb, pa)):
            eb = data.edit_bones.new(bone)
            eb.head, eb.tail = p, p + (q - p).normalized() * 0.3
            eb.parent = data.edit_bones[D[link]["name"]] if link >= 0 else rb
            eb.use_connect = False
            md["driven"].append(dict(name=bone, parent=link, kind="ram", of=r["name"]))
    for sc in md.get("scissors", []):
        m0 = Model(md)
        W0 = m0.fk(Matrix.Identity(4), np.zeros(m0.n))
        apex = m0.apex(W0, sc)
        for bone, key in ((sc["upper_bone"], sc["a"]), (sc["lower_bone"], sc["b"])):
            link, p = md["points"][key]
            eb = data.edit_bones.new(bone)
            eb.head, eb.tail = Vector(p), Vector(p) + (apex - Vector(p)).normalized() * 0.2
            eb.parent = data.edit_bones[D[link]["name"]] if link >= 0 else rb
            eb.use_connect = False
            md["driven"].append(dict(name=bone, parent=link, kind="scissor", of=sc["name"]))
    bpy.ops.object.mode_set(mode="OBJECT")
    md["root_rest"] = [list(row) for row in data.bones["Root"].matrix_local]
    for dv in md["driven"]:
        dv["rest"] = [list(row) for row in data.bones[dv["name"]].matrix_local]
        arm.pose.bones[dv["name"]].rotation_mode = "QUATERNION"
        data.bones[dv["name"]]["driven_by"] = "Model.driven: " + dv["of"]
    for d in md["dofs"]:
        i = md["dofs"].index(d)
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
        bone["dof_order"], bone["dof_depth"] = i, d["depth"]
        bone["dof_rest_roll"] = D[i].get("rest_roll", 0.0)
        if d.get("stopped_by"):
            bone["dof_stopped_by"] = "ram"
    m = Model(md)
    bone_name = lambda i: md["dofs"][i]["name"] if i >= 0 else "Root"
    # --- hoses: which bones, and each centreline sample's weights -------------------------------------------------------
    hose_of, ferrule_of = {}, {}
    for prefix, host_a, host_b, blend in hoses:
        ia, ib = _bone_of(host_a, by_object), _bone_of(host_b, by_object)
        for obj in [o for o in source if o.name.startswith(prefix) and o.parent is None and o.type == "CURVE"]:
            pts, s = _centreline(obj)
            bones, W, joints = hose_weights(m, ia, ib, pts, s, blend)
            keep = [int(round(k)) for k in np.linspace(0, len(pts) - 1, 65)]
            rec = dict(name=obj.name, bones=bones, joints=[md["dofs"][j]["name"] for j in joints], pts=[list(pts[k]) for k in keep], w=[W[k] for k in keep],
                       rest_len=sum((pts[b] - pts[a]).length for a, b in zip(keep, keep[1:])), rest_chord=(pts[-1] - pts[0]).length, radius=obj.data.bevel_depth, blend=blend)
            md["hoses"].append(rec)
            hose_of[obj.name] = (pts, W, bones)
            ferrule_of[obj.name + ".ferrules"] = (pts[0], pts[-1], ia, ib)
    # --- the mesh: every visible part's evaluated mesh, in the world, weighted, joined -----------------------------------
    deps = bpy.context.evaluated_depsgraph_get()
    from mathutils.kdtree import KDTree
    parts = []
    for obj in source:
        if obj.type not in ("MESH", "CURVE") or obj.hide_render:
            continue
        if obj.name in ram_objects:
            r = ram_objects[obj.name]
            tmp_name = "__rig_ram"
            bpy.ops.brokkr_kitbash.place_part(kit=str(obj.get("kit_kit", "mech")), part="ram", object_name=tmp_name, params=f"bore_r={r['bore']:.6g}; body_len={r['body']:.6g}; extension={r['extension']:.6g}")
            tmp = bpy.data.objects[tmp_name]
            tmp.matrix_world = obj.matrix_world
            bpy.context.view_layer.update()
            deps = bpy.context.evaluated_depsgraph_get()
            local = bpy.data.meshes.new_from_object(tmp.evaluated_get(deps), depsgraph=deps)
            bpy.data.objects.remove(tmp, do_unlink=True)
            b, top, eye = r["bore"], 1.8 * r["bore"] + r["body"], 3.4 * r["bore"] + r["body"] + r["extension"]
            rod = set()
            for poly in local.polygons:
                zs = [local.vertices[v].co.z for v in poly.vertices]
                rs = [math.hypot(local.vertices[v].co.x, local.vertices[v].co.y) for v in poly.vertices]
                if min(zs) > top - 1e-4 and not (max(zs) < top + 1e-3 and max(rs) > 0.5 * b):
                    rod.update(poly.vertices)
            for v in rod:
                if abs(local.vertices[v].co.z - top) < 1e-3:
                    local.vertices[v].co.z = r["inner"]                # the rod runs on into the barrel: it never shows its end
            for mat in obj.data.materials:
                local.materials.append(mat)
            chrome = bpy.data.materials.get("steel")
            if chrome:
                if chrome.name not in [x.name for x in local.materials if x]:
                    local.materials.append(chrome)
                ci = [x.name if x else "" for x in local.materials].index(chrome.name)
                for poly in local.polygons:
                    if all(v in rod for v in poly.vertices) and all(math.hypot(local.vertices[v].co.x, local.vertices[v].co.y) < 0.5 * b for v in poly.vertices):
                        poly.material_index = ci
            local.transform(obj.matrix_world)
            copy = bpy.data.objects.new("__rig_part", local)
            _weigh(copy, {r["rod_bone"]: [(v, 1.0) for v in rod], r["barrel_bone"]: [(v.index, 1.0) for v in local.vertices if v.index not in rod]})
            deps = bpy.context.evaluated_depsgraph_get()
        else:
            copy = _copy(obj, deps, "__rig_part")
            if obj.name in hose_of:
                pts, W, bones = hose_of[obj.name]
                tree = KDTree(len(pts))
                for k, pnt in enumerate(pts):
                    tree.insert(pnt, k)
                tree.balance()
                near = [tree.find(v.co)[1] for v in copy.data.vertices]
                _weigh(copy, {bone_name(bn): [(vi, W[k][bi]) for vi, k in enumerate(near)] for bi, bn in enumerate(bones)})
            elif obj.name in ferrule_of:
                start, end, ia, ib = ferrule_of[obj.name]
                at_a = [(v.co - start).length <= (v.co - end).length for v in copy.data.vertices]
                rows = {bone_name(ia): [(i, 1.0) for i, f in enumerate(at_a) if f]}
                rows.setdefault(bone_name(ib), [])
                rows[bone_name(ib)] = rows[bone_name(ib)] + [(i, 1.0) for i, f in enumerate(at_a) if not f]
                _weigh(copy, rows)
            elif obj.get("feet_ram_of") in drawn_ram:
                _weigh(copy, _toe_ram_weights(copy.data, drawn_ram[obj["feet_ram_of"]], md, obj.get("mat") == "rubber"))
            elif obj.name in scissor_bone:
                _weigh(copy, {scissor_bone[obj.name]: None})
            else:
                _weigh(copy, {bone_name(_bone_of(obj, by_object)): None})
        rig.objects.link(copy)
        parts.append(copy)
    with bpy.context.temp_override(active_object=parts[0], object=parts[0], selected_objects=parts, selected_editable_objects=parts):
        bpy.ops.object.join()
    mesh = parts[0]
    mesh.name = mesh.data.name = name + ".mesh"
    for me in [x for x in bpy.data.meshes if x.name.startswith("__rig_part") and x.users == 0]:
        bpy.data.meshes.remove(me)
    mesh.parent = arm
    mod = mesh.modifiers.new("Rig", "ARMATURE")
    mod.object = arm
    md["mesh"] = dict(vertices=len(mesh.data.vertices), faces=len(mesh.data.polygons), parts=len(parts), materials=len(mesh.data.materials))
    # --- the assembly, unchanged, out of the render --------------------------------------------------------------------
    built = bpy.data.collections.get(name + ".build")
    if built is None:
        built = bpy.data.collections.new(name + ".build")
        scene.collection.children.link(built)
    for o in source:
        if built not in o.users_collection:
            for c in list(o.users_collection):
                c.objects.unlink(o)
            built.objects.link(o)
    built.hide_render = True
    bpy.context.view_layer.update()
    after = fingerprint(source)
    changed = [k for k in before if before[k] != after.get(k)]
    if changed or len(before) != len(after):
        raise RuntimeError(f"rigging changed its source: {changed[:8]}")
    md["source"] = dict(objects=len(source), modifiers=sum(len(o.modifiers) for o in source), kit_parts=sum(1 for o in source if "kit_part" in o), connections=sum(1 for o in source if "kit_socket" in o))
    return arm, Model(md)


def _basis(rest, parent_world, world):
    return rest.inverted() @ parent_world.inverted() @ world @ rest


def pose(arm, model, base, q):
    """The driven bones at one pose, set and not keyed: Model.driven, each frame."""
    W = model.fk(base, q)
    deltas = model.driven(W)
    for dv in model.data["driven"]:
        loc, rot, _ = _basis(Matrix(dv["rest"]), W[dv["parent"]], deltas[dv["name"]]).decompose()
        pb = arm.pose.bones[dv["name"]]
        pb.location, pb.rotation_quaternion = loc, rot


def apply(arm, model, base, q, frame, memo=None, bake=False):
    """Key one solved pose: Root and each DOF bone's one free channel; with `bake`, each driven bone too
    (Model.driven) as a location and a quaternion. `memo` (a dict the caller keeps over a clip) holds each
    quaternion's sign steady."""
    memo = {} if memo is None else memo
    W = model.fk(base, q)

    def key(pb, basis):
        loc, rot, _ = basis.decompose()
        last = memo.get(pb.name)
        if last is not None and last.dot(rot) < 0:
            rot.negate()
        memo[pb.name] = rot.copy()
        pb.rotation_mode = "QUATERNION"
        pb.location, pb.rotation_quaternion = loc, rot
        pb.keyframe_insert("location", frame=frame)
        pb.keyframe_insert("rotation_quaternion", frame=frame)
    root_rest = Matrix(model.data["root_rest"])
    key(arm.pose.bones["Root"], root_rest.inverted() @ base @ root_rest)
    for i, d in enumerate(model.dofs):
        pb = arm.pose.bones[d["name"]]
        if d["kind"] == "slide":
            pb.location = (0.0, q[i], 0.0)
            pb.keyframe_insert("location", index=1, frame=frame)
        else:
            pb.rotation_euler = (0.0, q[i], 0.0)
            pb.keyframe_insert("rotation_euler", index=1, frame=frame)
    if not bake:
        return
    deltas = model.driven(W)
    for dv in model.data["driven"]:
        key(arm.pose.bones[dv["name"]], _basis(Matrix(dv["rest"]), W[dv["parent"]], deltas[dv["name"]]))


def census(model):
    """{mechanism: bone count} and the lines of the rig's table."""
    count = {}
    for d in model.dofs:
        count[d["mechanism"]] = count.get(d["mechanism"], 0) + 1
    lines = [f"{d['depth']} {d['name']:22s} {d['kind']:6s} {d['mechanism']:15s} axis ({d['axis'][0]:+.2f} {d['axis'][1]:+.2f} {d['axis'][2]:+.2f})  "
             + (f"{math.degrees(d['lo']):+7.1f} .. {math.degrees(d['hi']):+6.1f} deg" if d["kind"] != "slide" else f"{d['lo']:+.2f} .. {d['hi']:+.2f} m") for d in model.dofs]
    return count, lines
