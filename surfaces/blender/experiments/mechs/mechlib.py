"""Experiment helpers for armor-shell mechs over brokkr_kitbash. Runs inside a background Blender with private
BLENDER_USER_* directories. Nothing here is a Brokkr action yet; this is where the action shapes are being found.

Conventions: a kit part's frame is its own (limbs run along +z, +y is front, x is the pin axis). Armor shells,
their cutters, fittings, ribs, standoffs and longerons are authored in the frame of the kit part that carries
them (the host) and parented to it with identity matrices, so they follow any pose. Hoses are routed in the
world, after posing. Every helper is deterministic: same arguments, same scene, same result.

Helpers that have held up across six mechs, and what Brokkr would need to make each an action:

  shell / recess / slab_cut / finish   cut an armor cage where a ray meets it; the recess floor comes back as a
      frame. Needs: boolean on a mesh that is not a kit part; a cut's floor stored as a named frame on the object
      (today SHELLS, a Python dict that dies with the process, owns the uncut surface and the pending cutters).
  ribs                                 ribs, lightening holes, standoff posts and longerons from sections of the
      subdivided shell. Needs: the same uncut-surface owner; a way to say where inside is without a caller's point.
  bolt_row / rail / stencil            fittings set on the surface by rays. Needs: nothing new but the surface owner.
  seat_loose / seat_on                 core.mate onto any frame. Needs: attach to a non-kit host and across kits.
  best_roll / aim_roll / plant / level_foot   pose by search over one roll. Needs: attach able to re-roll an
      attached part (each trial is a detach and an attach), or a pose solver in core.
  joint_ram / ram_between              a ram sized and rolled to span two pins, on the seat pair that clears the
      hinge. Needs: a clearance report (does a part's line pass through another part) and the re-roll above.
  Geo.sweep / beam / truss / gusset    structural sections. Needs: an extrude shape in the kit format.
  hose / hose_bundle                   Bezier hoses between frames. Needs: hose-port sockets, clamps, avoidance.
  stage / shot / turntable / gpu       a cyclorama, a light rig that turns with the camera, a camera distance
      fitted to the bounding sphere. Needs: turntable_recipe.py to fit its radius the same way, and a GPU choice
      made per session (it lives in preferences, not in the .blend).
"""
import json
import math
import os
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

SURFACE = Path(__file__).resolve().parents[2]
FLIP = Matrix.Diagonal((-1.0, 1.0, -1.0, 1.0))
SHELLS = {}
MATS = {}
KB = None


# --- session -----------------------------------------------------------------------------------------------------

def setup():
    global KB
    sys.path.insert(0, str(SURFACE / "tools"))
    import private_dirs
    refusal = private_dirs.refusal(os.environ, str(Path.home()), bpy.utils.user_resource)
    if refusal:
        raise SystemExit(refusal)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import addon_utils
    if str(SURFACE) not in sys.path:
        sys.path.append(str(SURFACE))
    for module in ("brokkr_mesh_polish", "brokkr_kitbash"):
        if addon_utils.enable(module, default_set=True) is None:
            raise SystemExit(f"{module} could not be enabled")
    import brokkr_kitbash
    KB = brokkr_kitbash
    materials()


def material(name, color, metallic=0.0, rough=0.5, emission=None, coat=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    node = mat.node_tree.nodes["Principled BSDF"]
    node.inputs["Base Color"].default_value = (*color, 1.0)
    node.inputs["Metallic"].default_value = metallic
    node.inputs["Roughness"].default_value = rough
    if coat:
        node.inputs["Coat Weight"].default_value = coat
    if emission:
        node.inputs["Emission Color"].default_value = (*emission[0], 1.0)
        node.inputs["Emission Strength"].default_value = emission[1]
    mat.diffuse_color = (*color, 1.0)
    MATS[name] = mat
    return mat


def materials():
    material("plate_white", (0.6, 0.59, 0.55), 0.0, 0.45, coat=0.2)
    material("plate_dark", (0.045, 0.05, 0.055), 0.3, 0.38, coat=0.2)
    material("plate_olive", (0.075, 0.09, 0.048), 0.1, 0.5)
    material("plate_grey", (0.2, 0.21, 0.225), 0.2, 0.4, coat=0.2)
    material("plate_sand", (0.42, 0.3, 0.16), 0.0, 0.5)
    material("frame", (0.07, 0.073, 0.08), 0.8, 0.5)
    material("machine", (0.15, 0.155, 0.165), 0.9, 0.36)
    material("steel", (0.62, 0.63, 0.65), 1.0, 0.18)
    material("rubber", (0.012, 0.012, 0.012), 0.0, 0.62)
    material("accent", (0.85, 0.16, 0.02), 0.0, 0.4, coat=0.4)
    material("accent_yellow", (0.9, 0.55, 0.03), 0.0, 0.4, coat=0.4)
    material("brass", (0.75, 0.55, 0.25), 1.0, 0.3)
    material("glow", (0.02, 0.02, 0.02), 0.0, 0.2, emission=((1.0, 0.18, 0.05), 18.0))
    material("glow_blue", (0.02, 0.02, 0.02), 0.0, 0.2, emission=((0.2, 0.6, 1.0), 14.0))
    material("structure", (0.34, 0.35, 0.36), 0.9, 0.42)
    material("glass", (0.01, 0.015, 0.02), 0.0, 0.04, coat=1.0)
    material("lamp", (0.02, 0.02, 0.02), 0.0, 0.2, emission=((1.0, 0.9, 0.7), 10.0))
    material("ground", (0.2, 0.2, 0.2), 0.0, 0.7)


def assign(obj, mat):
    obj.data.materials.clear()
    obj.data.materials.append(MATS[mat])
    return obj


def update():
    bpy.context.view_layer.update()


# --- kit wrappers ----------------------------------------------------------------------------------------------

def _params(params):
    return "; ".join(f"{k}={v:.6g}" for k, v in params.items())


def place(part, name, kit="mech", mat="frame", **params):
    bpy.ops.brokkr_kitbash.place_part(kit=kit, part=part, object_name=name, params=_params(params))
    obj = bpy.data.objects[name]
    assign(obj, mat)
    return obj


def attach(child, socket, parent, parent_socket, roll=0.0):
    roll = ((roll + 360.0) % 720.0) - 360.0
    bpy.ops.brokkr_kitbash.attach(object_name=child.name, socket=socket, parent_name=parent.name, parent_socket=parent_socket, roll=roll)
    update()
    return child


def reroll(child, roll):
    socket, parent_socket, parent = child["kit_socket"], child["kit_parent_socket"], child.parent
    bpy.ops.brokkr_kitbash.detach(object_name=child.name)
    return attach(child, socket, parent, parent_socket, roll)


def set_params(obj, **params):
    bpy.ops.brokkr_kitbash.set_params(object_name=obj.name, params=_params(params))
    update()


def local_sockets(obj):
    _, built = KB.built_part(obj)
    return {s["name"]: Matrix(s["matrix"].tolist()) for s in built.sockets}


def sockets(obj):
    update()
    return {name: obj.matrix_world @ frame for name, frame in local_sockets(obj).items()}


def seat_loose(child, socket, host, frame, roll=0.0):
    """Seat a kit part of any kit on a frame given in the host object's own space (a socket of another kit, or a
    recess floor), and parent it there. The mate arithmetic is the kit's; the connection is not a kit connection."""
    own = local_sockets(child)[socket]
    child.parent = host
    child.matrix_parent_inverse = Matrix.Identity(4)
    child.matrix_basis = frame @ Matrix.Rotation(math.radians(roll), 4, "Z") @ FLIP @ own.inverted()
    update()
    return child


def seat_on(child, socket, parent, parent_socket, roll=0.0):
    return seat_loose(child, socket, parent, local_sockets(parent)[parent_socket], roll)


def frame_at(origin, normal, up=(0, 0, 1)):
    z = Vector(normal).normalized()
    y = Vector(up) - z * Vector(up).dot(z)
    if y.length < 1e-4:
        y = Vector((0, 1, 0)) - z * z.y
    y.normalize()
    x = y.cross(z)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = Vector(origin)
    return m


def _signed_angle(axis, a, b):
    a = (a - axis * a.dot(axis)).normalized()
    b = (b - axis * b.dot(axis)).normalized()
    return math.degrees(math.atan2(axis.dot(a.cross(b)), a.dot(b)))


def level_foot(foot, down=Vector((0, 0, -1)), bias=0.0):
    """Turn an attached foot about its ankle pin until its sole (its own +z) faces `down`, plus `bias` degrees.
    Analytic: the signed angle about the pin, both signs tried. Returns the roll it left the foot at."""
    update()
    best = None
    axis = (foot.matrix_world.to_3x3() @ Vector((1, 0, 0))).normalized()
    here = (foot.matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized()
    angle = _signed_angle(axis, here, down)
    base = float(foot["kit_roll"])
    for sign in (1, -1):
        reroll(foot, base + sign * angle + bias)
        score = (foot.matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized().dot(down)
        if best is None or score > best[0]:
            best = (score, base + sign * angle + bias)
    reroll(foot, best[1])
    return best[1]


def lug_on(name, parent, parent_socket, bore_r, height=None, width=None, roll=0.0):
    height = height or 2.6 * bore_r
    host = local_sockets(parent)[parent_socket]
    lug = place("lug", name, mat="machine", pin_r=bore_r / 2, height=height, width=width or 2.6 * bore_r)
    return attach(lug, "mount", parent, parent_socket, roll)


def ram_between(name, lug_a, lug_b, bore_r, body_fraction=0.6):
    """A ram pinned in lug_a's clevis whose rod eye is driven to lug_b's pin.
    Contract: the two lugs' pins must be parallel and their clevises on one plane (the off-plane distance is
    printed). The far lug is turned half round if its clevis faces the other way. The ram's body takes
    `body_fraction` of the free span and its extension the rest; its roll is found from the signed angle about the
    pin and both signs are tried. Ends with brokkr_kitbash.close, and prints whether the loop closed. Returns the
    ram, or None, placing nothing, when the pins stand closer than the ram closed plus 0.1 m or beyond its reach."""
    a, b = sockets(lug_a)["pivot"], sockets(lug_b)["pivot"]
    if a.col[2].xyz.dot(b.col[2].xyz) < 0:      # the two clevises face opposite ways along the pin: turn the far one half round
        reroll(lug_b, float(lug_b["kit_roll"]) + 180.0)
        b = sockets(lug_b)["pivot"]
    axis = a.col[2].xyz.normalized()
    span = b.translation - a.translation
    off = span.dot(axis)
    distance = (span - axis * off).length
    free = distance - 3.4 * bore_r
    if free < 0.1 or free > 5.9:
        print(f"RAM {name}: pins {distance:.3f} apart, too close for bore {bore_r}")
        return None
    body = max(0.1, free * body_fraction)
    ram = place("ram", name, mat="machine", bore_r=bore_r, body_len=body, extension=free - body)
    attach(ram, "base", lug_a, "pivot", 0.0)
    rod = sockets(ram)["rod_end"].translation
    angle = _signed_angle(axis, rod - a.translation, b.translation - a.translation)
    best = None
    for sign in (1, -1):
        reroll(ram, sign * angle)
        miss = (sockets(ram)["rod_end"].translation - b.translation).length
        if best is None or miss < best[0]:
            best = (miss, sign * angle)
    reroll(ram, best[1])
    try:
        bpy.ops.brokkr_kitbash.close(object_name=ram.name, socket="rod_end", other_name=lug_b.name, other_socket="pivot")
        held = "closed"
    except RuntimeError as error:
        held = "OPEN: " + str(error).strip().splitlines()[-1][:160]
    print(f"RAM {name}: span {distance:.3f} off-plane {off:.4f} miss {best[0]:.5f} {held}")
    chrome_rod(ram, bore_r)
    return ram


def chrome_rod(ram, bore_r):
    mesh = ram.data
    mesh.materials.append(MATS["steel"])
    for poly in mesh.polygons:
        if all(math.hypot(mesh.vertices[v].co.x, mesh.vertices[v].co.y) < 0.5 * bore_r for v in poly.vertices) and len(poly.vertices) == 4:
            poly.material_index = 1


# --- raw geometry ------------------------------------------------------------------------------------------------

PROFILES = {
    "I": lambda w, h, t: [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, -h / 2 + t), (t / 2, -h / 2 + t), (t / 2, h / 2 - t), (w / 2, h / 2 - t),
                          (w / 2, h / 2), (-w / 2, h / 2), (-w / 2, h / 2 - t), (-t / 2, h / 2 - t), (-t / 2, -h / 2 + t), (-w / 2, -h / 2 + t)],
    "C": lambda w, h, t: [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, -h / 2 + t), (-w / 2 + t, -h / 2 + t), (-w / 2 + t, h / 2 - t), (w / 2, h / 2 - t),
                          (w / 2, h / 2), (-w / 2, h / 2)],
    "T": lambda w, h, t: [(-t / 2, -h / 2), (t / 2, -h / 2), (t / 2, h / 2 - t), (w / 2, h / 2 - t), (w / 2, h / 2), (-w / 2, h / 2), (-w / 2, h / 2 - t), (-t / 2, h / 2 - t)],
    "L": lambda w, h, t: [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, -h / 2 + t), (-w / 2 + t, -h / 2 + t), (-w / 2 + t, h / 2), (-w / 2, h / 2)],
    "box": lambda w, h, t: [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)],
}


class Geo:
    """A bmesh that collects beams, rods, plates and boxes, then becomes one object in a host's frame."""

    def __init__(self):
        self.bm = bmesh.new()

    def sweep(self, path, profile, up, closed=False):
        """A 2D profile (x across, y along `up`) swept along a polyline. `up` is one vector or one per point."""
        path = [Vector(p) for p in path]
        n = len(path)
        ups = [Vector(up)] * n if not isinstance(up, list) else [Vector(u) for u in up]
        rings = []
        for i, p in enumerate(path):
            a = path[(i - 1) % n] if (closed or i > 0) else p
            b = path[(i + 1) % n] if (closed or i < n - 1) else p
            tangent = (b - a).normalized()
            side = ups[i].cross(tangent)
            if side.length < 1e-5:
                side = Vector((1, 0, 0)).cross(tangent)
            side.normalize()
            u = tangent.cross(side).normalized()
            rings.append([self.bm.verts.new(p + side * x + u * y) for x, y in profile])
        m = len(profile)
        for i in range(n if closed else n - 1):
            r0, r1 = rings[i], rings[(i + 1) % n]
            for j in range(m):
                self.bm.faces.new((r0[j], r0[(j + 1) % m], r1[(j + 1) % m], r1[j]))
        if not closed:
            self.bm.faces.new(rings[0])
            self.bm.faces.new(list(reversed(rings[-1])))
        return self

    def beam(self, a, b, kind="I", w=0.06, h=0.1, t=0.012, up=(0, 0, 1)):
        return self.sweep([a, b], PROFILES[kind](w, h, t), up)

    def rod(self, a, b, r, segments=10):
        a, b = Vector(a), Vector(b)
        if (b - a).length < 1e-6:
            return self
        circle = [(r * math.cos(2 * math.pi * k / segments), r * math.sin(2 * math.pi * k / segments)) for k in range(segments)]
        axis = (b - a).normalized()
        up = Vector((0, 0, 1)) if abs(axis.z) < 0.9 else Vector((1, 0, 0))
        return self.sweep([a, b], circle, up)

    def box(self, matrix, size):
        result = bmesh.ops.create_cube(self.bm, size=1.0, matrix=matrix @ Matrix.Diagonal((*size, 1.0)))
        return self

    def cylinder(self, matrix, r, depth, segments=24):
        bmesh.ops.create_cone(self.bm, cap_ends=True, segments=segments, radius1=r, radius2=r, depth=depth, matrix=matrix)
        return self

    def truss(self, a, b, up, height, bays, chord=0.04, web=0.014):
        """Two chords `height` apart along `up`, verticals and alternating diagonals."""
        a, b, up = Vector(a), Vector(b), Vector(up).normalized()
        side = (b - a).normalized().cross(up)
        for off in (0.0, height):
            self.beam(a + up * off, b + up * off, "box", chord, chord, 0, side)
        for k in range(bays + 1):
            p = a.lerp(b, k / bays)
            self.rod(p, p + up * height, web)
            if k < bays:
                q = a.lerp(b, (k + 1) / bays)
                self.rod(p + up * (height if k % 2 else 0.0), q + up * (0.0 if k % 2 else height), web)
        return self

    def gusset(self, corner, dir_a, dir_b, size, thickness=0.012):
        """A triangular corner plate in the plane of two beam directions."""
        c, da, db = Vector(corner), Vector(dir_a).normalized(), Vector(dir_b).normalized()
        n = da.cross(db).normalized() * (thickness / 2)
        tri = [c, c + da * size, c + db * size]
        top = [self.bm.verts.new(p + n) for p in tri]
        bottom = [self.bm.verts.new(p - n) for p in tri]
        self.bm.faces.new(top)
        self.bm.faces.new(list(reversed(bottom)))
        for i in range(3):
            self.bm.faces.new((top[i], bottom[i], bottom[(i + 1) % 3], top[(i + 1) % 3]))
        return self

    def to_object(self, name, mat="frame", parent=None, smooth_angle=35.0):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces[:])
        mesh = bpy.data.meshes.new(name)
        self.bm.to_mesh(mesh)
        self.bm.free()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        assign(obj, mat)
        shade(obj, smooth_angle)
        if parent is not None:
            obj.parent = parent
            obj.matrix_parent_inverse = Matrix.Identity(4)
        return obj


def shade(obj, angle=35.0):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    limit = math.radians(angle)
    for face in bm.faces:
        face.smooth = True
    for edge in bm.edges:
        edge.smooth = not (len(edge.link_faces) != 2 or edge.calc_face_angle(0.0) > limit)
    bm.to_mesh(obj.data)
    bm.free()


def bake(obj, angle=35.0):
    """The evaluated mesh becomes the object's mesh; modifiers go."""
    update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = bpy.data.meshes.new_from_object(evaluated)
    old = obj.data
    obj.modifiers.clear()
    obj.data = mesh
    if old.users == 0:
        bpy.data.meshes.remove(old)
    shade(obj, angle)
    return obj


# --- armor shells ------------------------------------------------------------------------------------------------

def superellipse(w, d, n=8, power=3.0, z=0.0, y=0.0, x=0.0, start=0.0):
    points = []
    for k in range(n):
        a = start + 2 * math.pi * k / n
        c, s = math.cos(a), math.sin(a)
        points.append(Vector((x + 0.5 * w * math.copysign(abs(c) ** (2 / power), c), y + 0.5 * d * math.copysign(abs(s) ** (2 / power), s), z)))
    return points


def arc(rx, ry, a0, a1, n, z=0.0, y=0.0, x=0.0, power=2.0):
    """An open ring: n points on a (super)ellipse in the xy plane from angle a0 to a1 (degrees; 90 is +y)."""
    points = []
    for k in range(n):
        a = math.radians(a0 + (a1 - a0) * k / (n - 1))
        c, s = math.cos(a), math.sin(a)
        points.append(Vector((x + rx * math.copysign(abs(c) ** (2 / power), c), y + ry * math.copysign(abs(s) ** (2 / power), s), z)))
    return points


def shell(name, rings, host, closed=True, thickness=0.05, levels=2, mat="plate_white", ring_crease=None, col_crease=None,
          rim_crease=1.0, inside=None, to_host=None):
    """A subdivision-surface armor plate from a sparse quad cage: a loft of rings of equal count, authored in the
    host part's frame (or in to_host @ those coordinates). Rim creased, patch corners kept. Not yet solid: cut it,
    derive ribs from it, then finish() it."""
    n = len(rings[0])
    if to_host is not None:
        rings = [[to_host @ Vector(p) for p in ring] for ring in rings]
    bm = bmesh.new()
    crease = bm.edges.layers.float.new("crease_edge")
    vcrease = bm.verts.layers.float.new("crease_vert")
    verts = [[bm.verts.new(Vector(p)) for p in ring] for ring in rings]
    for i in range(len(rings) - 1):
        for j in range(n if closed else n - 1):
            bm.faces.new((verts[i][j], verts[i][(j + 1) % n], verts[i + 1][(j + 1) % n], verts[i + 1][j]))
    centre = sum((v.co for v in bm.verts), Vector()) / len(bm.verts)
    inside = Vector(inside) if inside is not None else centre
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if sum((f.calc_center_median() - inside).dot(f.normal) for f in bm.faces) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    index = {v: (i, j) for i, ring in enumerate(verts) for j, v in enumerate(ring)}
    for edge in bm.edges:
        (i0, j0), (i1, j1) = index[edge.verts[0]], index[edge.verts[1]]
        if edge.is_boundary:
            edge[crease] = rim_crease
        elif i0 == i1 and ring_crease and i0 in ring_crease:
            edge[crease] = ring_crease[i0]
        elif j0 == j1 and col_crease and j0 in col_crease:
            edge[crease] = col_crease[j0]
    for v in bm.verts:
        if len(v.link_edges) == 2:
            v[vcrease] = 1.0
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    assign(obj, mat)
    obj.modifiers.new("Subsurf", "SUBSURF").levels = levels
    obj.modifiers["Subsurf"].render_levels = levels
    update()
    surface = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    sbm = bmesh.new()
    sbm.from_mesh(surface)
    bpy.data.meshes.remove(surface)
    SHELLS[name] = {"obj": obj, "host": host, "thickness": thickness, "inside": inside, "surface": sbm, "bvh": BVHTree.FromBMesh(sbm), "cutters": Geo(), "cuts": 0, "details": Geo(), "stencils": {}}
    return obj


def _hit(name, origin, direction):
    info = SHELLS[name]
    origin, direction = Vector(origin), Vector(direction).normalized()
    location, normal, _, _ = info["bvh"].ray_cast(origin, direction)
    if location is None:
        raise RuntimeError(f"cut on {name}: the ray from {tuple(origin)} along {tuple(direction)} misses the shell")
    if normal.dot(direction) > 0:
        normal = -normal
    return location, normal


def recess(name, origin, direction, size, depth=None, shape="box", up=(0, 0, 1), count=(1, 1), pitch=(0.0, 0.0), roll=0.0, flat=None):
    """Cut into a shell where a ray meets it. `size` is (across, along up) of each cutter; depth beyond the
    plate's thickness opens a hole. Returns the frame of the recess floor in the host's frame: origin on the
    floor's centre, z outward, y up. `flat` forces the cutter's axis (else the surface normal)."""
    info = SHELLS[name]
    location, normal = _hit(name, origin, direction)
    through = depth is None
    depth = info["thickness"] * 3.0 if through else depth
    frame = frame_at(location, Vector(flat) if flat is not None else normal, up) @ Matrix.Rotation(math.radians(roll), 4, "Z")
    lift = 0.25 * max(size) + 0.05
    geo = info["cutters"]
    for i in range(count[0]):
        for j in range(count[1]):
            at = Vector(((i - (count[0] - 1) / 2) * pitch[0], (j - (count[1] - 1) / 2) * pitch[1], (lift - depth) / 2))
            cell = frame @ Matrix.Translation(at)
            if shape == "cyl":
                geo.cylinder(cell, size[0] / 2, lift + depth, 32)
            elif shape == "slot":
                r = min(size) / 2
                long_x = size[0] >= size[1]
                half = (max(size) / 2 - r)
                geo.box(cell, (size[0] - (2 * r if long_x else 0), size[1] - (0 if long_x else 2 * r), lift + depth))
                for s in (-1, 1):
                    geo.cylinder(cell @ Matrix.Translation((s * half, 0, 0) if long_x else (0, s * half, 0)), r, lift + depth, 24)
            else:
                geo.box(cell, (size[0], size[1], lift + depth))
    info["cuts"] += count[0] * count[1]
    floor = frame @ Matrix.Translation((0, 0, -min(depth, info["thickness"] * (3.0 if through else 1.0)) if not through else -info["thickness"]))
    return floor


def slab_cut(name, point, normal, width=0.02, extent=8.0):
    """A panel break: a thin slab through the whole shell on a plane."""
    info = SHELLS[name]
    frame = frame_at(point, normal)
    info["cutters"].box(frame, (extent, extent, width))
    info["cuts"] += 1


def bolt_row(name, a, b, direction, count, r=0.012):
    """Bolt heads on a shell: `count` hex heads where rays from points between a and b (host frame), cast along
    `direction`, meet the uncut surface, each set on the surface normal. A ray that misses places nothing.
    Returns how many were placed. They become <name>.fittings at finish()."""
    info, placed = SHELLS[name], 0
    for k in range(count):
        origin = Vector(a).lerp(Vector(b), k / max(count - 1, 1))
        try:
            location, normal = _hit(name, origin, direction)
        except RuntimeError:
            continue
        info["details"].cylinder(frame_at(location + normal * r * 0.35, normal), r, r * 0.9, 6)
        placed += 1
    return placed


def rail(name, a, b, direction, lift=0.05, r=0.009):
    """A grab rail on a shell: two posts where rays from a and b meet the surface, and a bar between their tops."""
    info = SHELLS[name]
    (pa, na), (pb, nb) = _hit(name, a, direction), _hit(name, b, direction)
    ta, tb = pa + na * lift, pb + nb * lift
    info["details"].rod(pa - na * 0.01, ta, r, 8).rod(pb - nb * 0.01, tb, r, 8).rod(ta - (tb - ta).normalized() * r, tb + (tb - ta).normalized() * r, r, 8)
    for p, n in ((pa, na), (pb, nb)):
        info["details"].cylinder(frame_at(p + n * 0.004, n), r * 2.2, 0.008, 10)


def stencil(name, origin, direction, size, up=(0, 0, 1), mat="accent", roll=0.0):
    """A marking as geometry: a plate 3 mm proud of the shell where the ray meets it, `size` (across, along up).
    Flat, so it wants a facet at least its own size. Becomes <name>.mark.<mat> at finish()."""
    info = SHELLS[name]
    location, normal = _hit(name, origin, direction)
    frame = frame_at(location + normal * 0.0015, normal, up) @ Matrix.Rotation(math.radians(roll), 4, "Z")
    info["stencils"].setdefault(mat, Geo()).box(frame, (size[0], size[1], 0.006))
    return frame


def finish(name, bevel=0.006):
    """Solidify, bevel, apply the cutters in one Exact Boolean, bake, and parent to the host."""
    info = SHELLS[name]
    obj = info["obj"]
    solid = obj.modifiers.new("Solidify", "SOLIDIFY")
    solid.thickness, solid.offset, solid.use_even_offset = info["thickness"], -1.0, True
    if bevel:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width, mod.segments, mod.limit_method, mod.angle_limit = bevel, 2, "ANGLE", math.radians(50)
    cutter = None
    if info["cuts"]:
        cutter = info["cutters"].to_object(name + ".cutters", "frame")
        boolean = obj.modifiers.new("Cuts", "BOOLEAN")
        boolean.object, boolean.operation, boolean.solver = cutter, "DIFFERENCE", "EXACT"
        boolean.use_self = True
    bake(obj, 32.0)
    if cutter is not None:
        mesh = cutter.data
        bpy.data.objects.remove(cutter)
        bpy.data.meshes.remove(mesh)
    obj.parent = info["host"]
    obj.matrix_parent_inverse = Matrix.Identity(4)
    if len(info["details"].bm.verts):
        info["details"].to_object(name + ".fittings", "machine", info["host"])
    for mat, geo in info["stencils"].items():
        geo.to_object(f"{name}.mark.{mat}", mat, info["host"])
    print(f"SHELL {name}: {len(obj.data.polygons)} faces, {info['cuts']} cutters")
    return obj


# --- structure derived from a shell -----------------------------------------------------------------------------

def _chains(edges):
    """Order cut edges into polylines of points. Returns [(points, closed)]."""
    links = {}
    for e in edges:
        a, b = e.verts
        links.setdefault(a, []).append(b)
        links.setdefault(b, []).append(a)
    seen, chains = set(), []
    starts = [v for v, n in links.items() if len(n) == 1] + list(links)
    for start in starts:
        if start in seen:
            continue
        chain, prev, here = [start], None, start
        seen.add(start)
        while True:
            nxt = [v for v in links[here] if v is not prev and v not in seen]
            if not nxt:
                break
            prev, here = here, nxt[0]
            chain.append(here)
            seen.add(here)
        closed = len(chain) > 2 and chain[0] in links[chain[-1]]
        chains.append(([v.co.copy() for v in chain], closed))
    return chains


def _resample(points, closed, spacing):
    """(point, tangent index) samples along a polyline every `spacing`, centred."""
    pts = points + ([points[0]] if closed else [])
    lengths = [(pts[i + 1] - pts[i]).length for i in range(len(pts) - 1)]
    total = sum(lengths)
    count = max(1, int(total / spacing))
    out = []
    for k in range(count):
        target = (k + 0.5) * total / count
        acc = 0.0
        for i, seg in enumerate(lengths):
            if acc + seg >= target:
                out.append((pts[i].lerp(pts[i + 1], (target - acc) / max(seg, 1e-9)), i % len(points)))
                break
            acc += seg
    return out


def _at_fraction(points, closed, fraction):
    pts = points + ([points[0]] if closed else [])
    lengths = [(pts[i + 1] - pts[i]).length for i in range(len(pts) - 1)]
    target, acc = fraction * sum(lengths), 0.0
    for i, seg in enumerate(lengths):
        if acc + seg >= target - 1e-9:
            return pts[i].lerp(pts[i + 1], (target - acc) / max(seg, 1e-9))
        acc += seg
    return pts[-1]


def _rib(info, geo, cutter, sections, points, closed, no, standoff, depth, thickness, holes, posts, post_r):
    """One rib from one section polyline of the shell's surface."""
    normals = []
    for p in points:
        _, n, _, _ = info["bvh"].find_nearest(p)
        if (p - info["inside"]).dot(n) < 0:
            n = -n
        n = n - no * n.dot(no)
        normals.append(n.normalized())
    if sections and (points[0] - sections[-1][0][0]).length > (points[-1] - sections[-1][0][0]).length and not closed:
        points.reverse()
        normals.reverse()
    if sections is not None:
        sections.append((points, normals, closed))
    outer = [geo.bm.verts.new(p - n * standoff + no * thickness / 2) for p, n in zip(points, normals)]
    inner = [geo.bm.verts.new(p - n * (standoff + depth) + no * thickness / 2) for p, n in zip(points, normals)]
    outer_b = [geo.bm.verts.new(v.co - no * thickness) for v in outer]
    inner_b = [geo.bm.verts.new(v.co - no * thickness) for v in inner]
    count = len(points)
    for i in range(count if closed else count - 1):
        j = (i + 1) % count
        geo.bm.faces.new((outer[i], outer[j], inner[j], inner[i]))
        geo.bm.faces.new((outer_b[j], outer_b[i], inner_b[i], inner_b[j]))
        geo.bm.faces.new((outer[j], outer[i], outer_b[i], outer_b[j]))
        geo.bm.faces.new((inner[i], inner[j], inner_b[j], inner_b[i]))
    if not closed:
        geo.bm.faces.new((outer[0], inner[0], inner_b[0], outer_b[0]))
        geo.bm.faces.new((inner[-1], outer[-1], outer_b[-1], inner_b[-1]))
    mid = [p - n * (standoff + depth / 2) for p, n in zip(points, normals)]
    if holes:
        for centre, _ in _resample(mid, closed, depth * 1.25):
            cutter.cylinder(frame_at(centre, no), depth * 0.3, thickness * 4, 16)
    if posts:
        for centre, i in _resample(points, closed, depth * 3.0):
            n = normals[i]
            geo.rod(centre - n * (info["thickness"] * 0.6), centre - n * (standoff + 0.3 * depth), post_r, 8)
            geo.rod(centre - n * (info["thickness"] * 0.9), centre - n * (info["thickness"] + 0.012), post_r * 2.4, 12)


def ribs(name, planes, standoff=0.09, depth=0.09, thickness=0.014, holes=True, posts=True, longerons=(), longeron=("T", 0.05, 0.05, 0.008),
         mat="structure", post_r=0.011):
    """Frames that fit the armor by construction: slice the subdivided shell on each plane, move the section in by
    `standoff`, thicken it `depth` inward and `thickness` across, pierce it with lightening holes, stand the plate
    off it on posts, and run longerons through the ribs at the given fractions of each section's length.
    Returns the ribs object (parented to the shell's host)."""
    info = SHELLS[name]
    geo, cutter, any_hole = Geo(), Geo(), False
    sections = []
    for co, no in planes:
        co, no = Vector(co), Vector(no).normalized()
        bm = info["surface"].copy()
        cut = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co, plane_no=no, dist=1e-6)
        edges = [g for g in cut["geom_cut"] if isinstance(g, bmesh.types.BMEdge)]
        chains = [c for c in sorted(_chains(edges), key=lambda c: -len(c[0])) if len(c[0]) >= 3]
        bm.free()
        for points, closed in chains:
            _rib(info, geo, cutter, sections if len(chains) == 1 else None, points, closed, no, standoff, depth, thickness, holes, posts, post_r)
    any_hole = len(cutter.bm.verts) > 0
    rib_obj = geo.to_object(name + ".ribs", mat, info["host"])
    if any_hole:
        cut_obj = cutter.to_object(name + ".ribholes", mat)
        boolean = rib_obj.modifiers.new("Holes", "BOOLEAN")
        boolean.object, boolean.operation, boolean.solver, boolean.use_self = cut_obj, "DIFFERENCE", "EXACT", True
        bake(rib_obj)
        mesh = cut_obj.data
        bpy.data.objects.remove(cut_obj)
        bpy.data.meshes.remove(mesh)
    if longerons and len(sections) > 1:
        lg = Geo()
        kind, w, h, t = longeron
        for fraction in longerons:
            path, ups = [], []
            for points, normals, closed in sections:
                p = _at_fraction(points, closed, fraction)
                _, n, _, _ = info["bvh"].find_nearest(p)
                if (p - info["inside"]).dot(n) < 0:
                    n = -n
                path.append(p - n * (standoff + depth * 0.5))
                ups.append(n)
            first, last = path[0] + (path[0] - path[1]) * 0.12, path[-1] + (path[-1] - path[-2]) * 0.12
            lg.sweep([first] + path + [last], PROFILES[kind](w, h, t), [ups[0]] + ups + [ups[-1]])
        lg.to_object(name + ".longerons", mat, info["host"])
    return rib_obj


# --- hoses -------------------------------------------------------------------------------------------------------

def hose(name, start, start_dir, end, end_dir, radius=0.015, sag=0.0, via=(), mat="rubber", stiffness=0.35, collars=True):
    """A hose in world space: a Bezier from a point leaving along start_dir to a point arriving against end_dir,
    through optional `via` points, sagging under gravity, with a ferrule at each end."""
    start, end = Vector(start), Vector(end)
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions, curve.bevel_depth, curve.bevel_resolution, curve.resolution_u, curve.use_fill_caps = "3D", radius, 3, 16, True
    spline = curve.splines.new("BEZIER")
    points = [start] + [Vector(v) for v in via] + [end]
    if sag and not via:
        points.insert(1, start.lerp(end, 0.5) + Vector((0, 0, -sag)))
    spline.bezier_points.add(len(points) - 1)
    reach = (end - start).length * stiffness
    for i, (bp, p) in enumerate(zip(spline.bezier_points, points)):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    first, last = spline.bezier_points[0], spline.bezier_points[-1]
    first.handle_left_type = first.handle_right_type = "FREE"
    last.handle_left_type = last.handle_right_type = "FREE"
    first.handle_right = start + Vector(start_dir).normalized() * reach
    first.handle_left = start - Vector(start_dir).normalized() * reach
    last.handle_left = end + Vector(end_dir).normalized() * reach
    last.handle_right = end - Vector(end_dir).normalized() * reach
    obj = bpy.data.objects.new(name, curve)
    bpy.context.scene.collection.objects.link(obj)
    curve.materials.append(MATS[mat])
    if collars:
        geo = Geo()
        for p, d in ((start, Vector(start_dir).normalized()), (end, Vector(end_dir).normalized())):
            geo.rod(p - d * radius, p + d * radius * 3.5, radius * 1.45, 12)
            geo.rod(p + d * radius * 3.5, p + d * radius * 5.0, radius * 1.2, 12)
        geo.to_object(name + ".ferrules", "steel")
    return obj


def hose_bundle(name, a, b, count=3, radius=0.014, spread=None, sag=0.08, via=(), mat="rubber"):
    """`count` hoses side by side between two world frames (4x4: origin, z outward). Each sags a little differently."""
    a, b = Matrix(a), Matrix(b)
    spread = spread or radius * 2.6
    out = []
    for k in range(count):
        off = (k - (count - 1) / 2) * spread
        p0 = a.translation + a.col[0].xyz * off
        p1 = b.translation - b.col[0].xyz * off if a.col[0].xyz.dot(b.col[0].xyz) < 0 else b.translation + b.col[0].xyz * off
        out.append(hose(f"{name}.{k}", p0, a.col[2].xyz, p1, b.col[2].xyz, radius * (1.0 if k % 2 == 0 else 0.8), sag * (1.0 + 0.25 * k),
                        [Vector(v) + a.col[0].xyz * off for v in via], mat if k != count - 1 or count < 3 else "frame"))
    return out


def world_frame(obj, local):
    update()
    return obj.matrix_world @ local


# --- staging -----------------------------------------------------------------------------------------------------

def bounds(objects=None):
    update()
    lo, hi = Vector((1e9, 1e9, 1e9)), Vector((-1e9, -1e9, -1e9))
    for obj in objects or [o for o in bpy.context.scene.objects if o.type in {"MESH", "CURVE"} and not o.get("stage")]:
        for corner in obj.bound_box:
            p = obj.matrix_world @ Vector(corner)
            lo, hi = Vector(map(min, lo, p)), Vector(map(max, hi, p))
    return lo, hi


def ground(root):
    lo, _ = bounds()
    root.location.z -= lo.z
    update()


def gpu(scene):
    """Cycles on the GPU for this session. The device choice lives in preferences, not in a .blend, so a scene
    opened in a fresh Blender renders on the CPU until this runs."""
    scene.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for kind in ("OPTIX", "CUDA"):
            prefs.compute_device_type = kind
            prefs.get_devices()
            if any(d.type == kind for d in prefs.devices):
                for d in prefs.devices:
                    d.use = d.type == kind
                scene.cycles.device = "GPU"
                print("CYCLES device", kind)
                return kind
    except Exception as error:
        print("cycles on CPU:", error)
    scene.cycles.device = "CPU"
    return "CPU"


def stage(samples=96):
    scene = bpy.context.scene
    gpu(scene)
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    lo, hi = bounds()
    centre, radius = (lo + hi) / 2, (hi - lo).length / 2
    world = bpy.data.worlds.new("Studio")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.2, 0.2, 0.2, 1.0)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.9
    scene.world = world
    rig = bpy.data.objects.new("Rig", None)
    scene.collection.objects.link(rig)
    rig.location = centre
    prof, bend, far = [], radius * 5.0, radius * 9.0
    prof.append((-radius * 60.0, 0.0))
    for k in range(13):
        ang = math.radians(-90 + 90 * k / 12)
        prof.append((far - bend + bend * math.cos(ang) , bend + bend * math.sin(ang)))
    prof.append((far, radius * 60.0))
    wide = radius * 150.0
    cyc = Geo()
    rows = [[cyc.bm.verts.new((x, y, z)) for (y, z) in prof] for x in (-wide, wide)]
    for j in range(len(prof) - 1):
        cyc.bm.faces.new((rows[0][j], rows[1][j], rows[1][j + 1], rows[0][j + 1]))
    floor = cyc.to_object("Cyclorama", "ground", None, 80.0)
    floor["stage"] = 1
    floor.parent = rig
    floor.location = (0.0, 0.0, -centre.z)
    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens, cam_data.clip_end = 70.0, 5000.0
    cam = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam)
    cam.parent = rig
    scene.camera = cam

    def light(name, kind, energy, location, size, color):
        data = bpy.data.lights.new(name, kind)
        data.energy, data.color = energy, color
        if kind == "AREA":
            data.size = size
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.parent = rig
        obj.location = Vector(location) * radius
        obj.rotation_euler = (-obj.location).to_track_quat("-Z", "Y").to_euler()
        return obj

    scale = radius * radius
    light("Key", "AREA", 360 * scale, (-1.6, -2.0, 2.4), radius * 1.6, (1.0, 0.95, 0.88))
    light("Fill", "AREA", 190 * scale, (2.4, -1.4, 0.6), radius * 3.0, (0.8, 0.88, 1.0))
    light("Rim", "AREA", 800 * scale, (1.2, 2.6, 2.0), radius * 1.2, (0.85, 0.92, 1.0))
    return rig, cam, centre, radius


def shot(rig, cam, radius, azimuth, elevation, path, size, margin=0.95, lens=70.0, lift=0.0):
    """azimuth 0 looks at the mech's front (+y) from in front; positive goes round to its left side. The distance
    fits the scene's bounding sphere, times `margin`, in the narrower of the frame's two angles."""
    scene = bpy.context.scene
    cam.data.lens = lens
    el = math.radians(elevation)
    narrow = min(size) / max(size) * cam.data.sensor_width / 2
    d = radius * margin / math.sin(math.atan(narrow / lens))
    cam.location = Vector((0.0, -d * math.cos(el), d * math.sin(el) + lift * radius))
    cam.rotation_euler = (Vector((0, 0, lift * radius * 0.5)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    rig.rotation_euler = (0, 0, math.radians(180 + azimuth))
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.filepath = str(path)
    scene.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)
    print("RENDERED", path, flush=True)


def turntable(rig, cam, radius, out_dir, prefix, views=8, size=(1100, 1100), elevation=12.0, hero=(35.0, 8.0), hero_size=(2000, 2400)):
    out_dir = Path(out_dir)
    assert out_dir.is_absolute()
    out_dir.mkdir(parents=True, exist_ok=True)
    shot(rig, cam, radius, hero[0], hero[1], out_dir / f"{prefix}_hero.png", hero_size, margin=0.88, lens=85.0)
    for k in range(views):
        shot(rig, cam, radius, k * 360.0 / views, elevation, out_dir / f"{prefix}_turn_{k:02d}.png", size)


# --- limbs -------------------------------------------------------------------------------------------------------

SIDE_SOCKETS = {"link": {"front": ("front_a", "front_b"), "back": ("back_a", "back_b")}, "yoke": {"front": ("front",), "back": ("back",)},
                "wrist": {"front": ("front",), "back": ("back",)}, "foot": {"front": ("instep",), "back": ("heel",)}, "talon": {"front": ("instep",), "back": ("heel",)}}


def occupied(part, socket):
    return part.get("kit_socket") == socket or any(c.get("kit_parent_socket") == socket for c in part.children)


def joint_ram(tag, a, b, bore, hub=None):
    """A ram across the hinge that pins b's tongue in a's clevis, with a lug on each part.
    Contract: tries every pair of free seats on one side of the two parts (front with front, back with back), two
    lug heights and three bores (bore, 0.75, 0.55 of it), keeps those where the lug fits its seat, the pins stand
    far enough apart for the ram closed (3.4 bore plus 0.16 of travel) and the ram's line clears the hinge's hub
    by 1.2 bore, and takes the largest bore, then the widest clearance. Places two lugs and a ram, closes the ram
    on the second lug, and returns the ram; returns None, placing nothing, when no candidate passes. Deterministic.
    `hub` is the hinge's outer radius (default: half of a's depth)."""
    update()
    pa_kind, pb_kind = str(a["kit_part"]), str(b["kit_part"])
    a_frames, b_frames = sockets(a), sockets(b)
    sizes_a = {s["name"]: s["size"] for s in KB.built_part(a)[1].sockets}
    sizes_b = {s["name"]: s["size"] for s in KB.built_part(b)[1].sockets}
    pivot = b_frames["tongue"]
    axis, centre = pivot.col[2].xyz.normalized(), pivot.translation
    hub = hub if hub is not None else 0.5 * float(json.loads(a["kit_params"]).get("depth", 0.3))
    chosen = None
    for scale in (1.0, 0.75, 0.55):
        r = bore * scale
        options = []
        for side in ("front", "back"):
            for sa in SIDE_SOCKETS[pa_kind][side]:
                for sb in SIDE_SOCKETS[pb_kind][side]:
                    if occupied(a, sa) or occupied(b, sb) or 2.6 * r > min(sizes_a[sa], sizes_b[sb]):
                        continue
                    for lift in (2.6, 4.4):
                        p0 = a_frames[sa].translation + a_frames[sa].col[2].xyz * (lift * r)
                        p1 = b_frames[sb].translation + b_frames[sb].col[2].xyz * (lift * r)
                        p0, p1 = p0 - axis * (p0 - centre).dot(axis), p1 - axis * (p1 - centre).dot(axis)
                        span = (p1 - p0).length
                        if span - 3.4 * r < 0.16 or span - 3.4 * r > 5.5:
                            continue
                        t = max(0.0, min(1.0, (centre - p0).dot(p1 - p0) / max(span * span, 1e-9)))
                        clear = (p0.lerp(p1, t) - centre).length - hub - 1.2 * r
                        if clear < 0:
                            continue
                        options.append((min(clear, 0.25) - 0.05 * abs(span - 9 * r) - (0.1 if lift > 3 else 0.0), sa, sb, lift, r))
        if options:
            chosen = max(options)
            break
    if chosen is None:
        print(f"RAM {tag}: no seat pair fits a ram at any bore")
        return None
    _, sa, sb, lift, r = chosen
    la = lug_on(f"{tag}.LugA", a, sa, r, height=lift * r)
    lb = lug_on(f"{tag}.LugB", b, sb, r, height=lift * r)
    return ram_between(f"{tag}.Ram", la, lb, r)


def leg(tag, parent, parent_socket, links, rolls, yaw=0.0, pin_r=0.06, hip_r=0.2, hip_h=0.1, yoke=(0.5, 0.34, 0.34), foot=(0.5, 0.9, 0.25),
        bore=0.06, slew_roll=0.0, rams=True, foot_bias=0.0, plant_z=None, foot_part="talon"):
    """Hip slew ring (yaw), yoke, a chain of hinged links, a levelled foot, a ram across every hinge.
    One axis per joint: the slew ring's roll is the yaw, each hinge's roll its angle."""
    slew = attach(place("slew_ring", f"{tag}.HipSlew", mat="machine", r=hip_r, height=hip_h), "base", parent, parent_socket, slew_roll)
    yk = attach(place("yoke", f"{tag}.Yoke", ring_r=hip_r, drop=yoke[0], width=yoke[1], depth=yoke[2], pin_r=pin_r), "base", slew, "top", 0.0)
    if isinstance(yaw, (int, float)):
        aim_roll(yk, (0, 1, 0), (math.sin(math.radians(-yaw)), math.cos(math.radians(yaw)), 0), 1.0)   # front, toed out by yaw
    else:
        aim_roll(yk, (0, 1, 0), yaw, 1.0)
    chain = [yk]
    for i, (length, width, depth) in enumerate(links):
        chain.append(attach(place("link", f"{tag}.Link{i}", length=length, width=width, depth=depth, pin_r=pin_r), "tongue", chain[-1], "clevis", rolls[i]))
    if plant_z is not None:      # turn the last hinge until the ankle stands where a level sole meets the ground plane
        last, base = chain[-1], rolls[len(links) - 1]
        want = plant_z + foot[2]
        got = best_roll(last, lambda: -abs(sockets(last)["clevis"].translation.z - want), around=base, reach=40.0)
        rolls = list(rolls[:len(links) - 1]) + [got]
        print(f"PLANT {tag}: last hinge {got:.1f} (asked {base:.0f}), miss {abs(sockets(last)['clevis'].translation.z - want):.4f}")
    ft = attach(place(foot_part, f"{tag}.Foot", width=foot[0], length=foot[1], drop=foot[2], pin_r=pin_r), "tongue", chain[-1], "clevis", 0.0)
    ankle = level_foot(ft, bias=foot_bias)
    update()
    out = {"slew": slew, "yoke": yk, "links": chain[1:], "foot": ft, "rams": [], "sole_z": (ft.matrix_world @ Vector((0, 0, foot[2]))).z}
    if rams:
        for i in range(1, len(chain)):
            out["rams"].append(joint_ram(f"{tag}.J{i}", chain[i - 1], chain[i], bore))
        out["rams"].append(joint_ram(f"{tag}.Ankle", chain[-1], ft, bore * 0.7))
    return out


def wrap_rings(z_list, rx_list, ry_list, a0=-30.0, a1=210.0, n=7, power=3.5, y_list=None, turn=0.0):
    """Open rings round a limb's axis: a wrap that leaves a gap from a1 to a0 (90 is the front; turn 180 for the back)."""
    return [arc(rx, ry, a0 + turn, a1 + turn, n, z=z, y=(y_list[i] if y_list else 0.0), power=power) for i, (z, rx, ry) in enumerate(zip(z_list, rx_list, ry_list))]


def best_roll(child, score, around=None, reach=180.0):
    """Give an attached part the roll that scores highest. `score()` reads the scene after each trial. Coarse to
    fine: every 20 degrees over `around` +- `reach` (the whole turn by default), then +-15 by 5, +-3 by 1, +-0.6 by
    0.2: about 36 trials where a 1-degree scan took 360. Deterministic. Returns the roll, to 0.2 degrees."""
    best = None

    def probe(roll):
        nonlocal best
        reroll(child, roll)
        value = score()
        if best is None or value > best[0] + 1e-9:
            best = (value, roll)

    centre = 0.0 if around is None else around
    k = 0
    while k * 20.0 <= reach:
        probe(centre + k * 20.0)
        if k:
            probe(centre - k * 20.0)
        k += 1
    for step in (5.0, 1.0, 0.2):
        c = best[1]
        for j in (-3, -2, -1, 1, 2, 3):
            probe(c + j * step)
    reroll(child, best[1])
    return best[1]


def aim_roll(child, local_axis, world_target, step=None):
    """Give an attached part the roll that best points one of its own axes at a world direction."""
    target, axis = Vector(world_target).normalized(), Vector(local_axis)
    return best_roll(child, lambda: (child.matrix_world.to_3x3() @ axis).normalized().dot(target))


def up_angle(host, world=(0, 0, 1)):
    """The angle (degrees, in the host's xy plane) of a world direction: where to centre a wrap on a turned part."""
    update()
    v = host.matrix_world.to_3x3().inverted() @ Vector(world)
    return math.degrees(math.atan2(v.y, v.x))


def finale(name, t0, hero=(35.0, 8.0), quick_views=((35, 8), (-145, 12)), hero_size=(2000, 2400)):
    quick = os.environ.get("MECH_QUICK")
    out = Path(os.environ["MECH_OUT"]) / name
    out.mkdir(parents=True, exist_ok=True)
    print("objects", len(bpy.data.objects), "faces", sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH"))
    rig, cam, centre, radius = stage(24 if quick else 160)
    if quick:
        for k, (az, el) in enumerate(quick_views):
            shot(rig, cam, radius, az, el, out / f"q_{k}.png", (1000, 1000))
    else:
        bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{name}.blend"))
        turntable(rig, cam, radius, out, name, hero=hero, hero_size=hero_size)
