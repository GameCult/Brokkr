"""The stage the mech clips are rendered on: a scene made from nothing, rigs appended into it, the per-frame solve of
the driven mechanisms, cameras, simple effects, the render loop and the encoder. Used by walk_anim.py,
fight_scene.py and walk_export.py.

  new_scene / append_rig     an empty scene; a rigged mech's derived rig (<name>.rig of <name>_rigged.blend) in it.
  Actor                      a rig in the scene with its Model and solved poses: key() keys Root and the DOF bones,
                             pose(i) sets the driven bones for frame i (mechrig.pose: solved, not keyed).
  stage                      ground, grid, sun, sky and the render settings.
  mat / mesh_obj / look      a plain material, a mesh object from vertices, a camera aimed at a point.
  flashes                    muzzle flashes with their lamps, on the bones that carry the muzzles.
  render / encode / strip    frames (every actor's driven bones solved first), an MP4 from them, a contact strip.
"""
import math, os, subprocess
from pathlib import Path

import bpy
from mathutils import Matrix, Vector
import mechrig as R

OUT = Path(os.environ["MECH_OUT"])
ENGINE = os.environ.get("MECH_ENGINE", "BLENDER_EEVEE")


def new_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return bpy.context.scene


def append_rig(name, scene=None):
    scene = scene or bpy.context.scene
    with bpy.data.libraries.load(str(OUT / f"{name}_rigged.blend"), link=False) as (src, dst):
        dst.collections = [name + ".rig"]
    coll = dst.collections[0]
    scene.collection.children.link(coll)
    return next(o for o in coll.objects if o.type == "ARMATURE")


class Actor:
    def __init__(self, name, scene=None):
        self.name = name
        self.arm = append_rig(name, scene)
        self.model = R.Model.load(OUT / f"{name}_model.json")
        self.poses = []

    def key(self, bake=False):
        memo = {}
        for i, (base, q) in enumerate(self.poses):
            R.apply(self.arm, self.model, base, q, i + 1, memo, bake=bake)

    def pose(self, frame):
        base, q = self.poses[min(len(self.poses), max(1, frame)) - 1]
        R.pose(self.arm, self.model, base, q)

    def world(self, frame):
        return self.model.fk(*self.poses[min(len(self.poses), max(1, frame)) - 1])

    def bone(self, link):
        return self.model.dofs[link]["name"] if link >= 0 else "Root"


def mat(name, color, emission=0.0, rough=0.7, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = m.node_tree.nodes["Principled BSDF"]
    n.inputs["Base Color"].default_value = (*color, 1)
    n.inputs["Roughness"].default_value = rough
    if emission:
        n.inputs["Emission Color"].default_value = (*color, 1)
        n.inputs["Emission Strength"].default_value = emission
    if alpha < 1.0:
        n.inputs["Alpha"].default_value = alpha
    m.diffuse_color = (*color, alpha)
    return m


def mesh_obj(name, verts, faces, material, scene=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    o = bpy.data.objects.new(name, me)
    (scene or bpy.context.scene).collection.objects.link(o)
    me.materials.append(material)
    return o


def box(name, size, material, at=(0, 0, 0), rot=(0, 0, 0)):
    x, y, z = (0.5 * v for v in size)
    vs = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z), (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    o = mesh_obj(name, vs, [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], material)
    o.location, o.rotation_euler = at, tuple(math.radians(v) for v in rot)
    return o


def look(cam, eye, target):
    d = Vector(target) - Vector(eye)
    cam.location = eye
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def stage(scene, z0, extent=60.0, size=(1280, 720), fps=24, grid=True, ground=(0.33, 0.31, 0.28), centre=(0, 0)):
    cx, cy = centre
    mesh_obj("Stage.ground", [(cx - extent, cy - extent, z0), (cx + extent, cy - extent, z0), (cx + extent, cy + extent, z0), (cx - extent, cy + extent, z0)], [(0, 1, 2, 3)], mat("stage_ground", ground))
    if grid:
        verts, faces = [], []
        k0 = int(extent // 2)
        for k in range(-k0, k0 + 1):                              # a line every 2 m, a heavier one every 10
            w = 0.09 if k % 5 == 0 else 0.03
            for horizontal in (True, False):
                n0 = len(verts)
                a, b = 2.0 * k - w, 2.0 * k + w
                verts += [(cx - extent, cy + a, z0 + 0.004), (cx + extent, cy + a, z0 + 0.004), (cx + extent, cy + b, z0 + 0.004), (cx - extent, cy + b, z0 + 0.004)] if horizontal else \
                    [(cx + a, cy - extent, z0 + 0.004), (cx + b, cy - extent, z0 + 0.004), (cx + b, cy + extent, z0 + 0.004), (cx + a, cy + extent, z0 + 0.004)]
                faces.append((n0, n0 + 1, n0 + 2, n0 + 3))
        mesh_obj("Stage.grid", verts, faces, mat("stage_grid", (0.16, 0.15, 0.14)))
    sun = bpy.data.objects.new("Stage.sun", bpy.data.lights.new("Stage.sun", "SUN"))
    sun.data.energy, sun.data.angle = 4.0, math.radians(6)
    sun.rotation_euler = (math.radians(52), 0, math.radians(140))
    scene.collection.objects.link(sun)
    world = bpy.data.worlds.new("Stage.world")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.62, 0.72, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.7
    scene.world = world
    cam = bpy.data.objects.new("Stage.cam", bpy.data.cameras.new("Stage.cam"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    scene.render.engine = ENGINE
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.render.fps = fps
    if ENGINE == "BLENDER_EEVEE":
        scene.eevee.taa_render_samples = 12
    else:
        scene.display.shading.light, scene.display.shading.color_type = "STUDIO", "MATERIAL"
        scene.display.shading.show_shadows, scene.display.shading.show_cavity = True, True
    scene.view_settings.view_transform = "Standard"
    return cam


def flashes(actor, shots, H, frame_scale=1):
    """A muzzle flash and its lamp per arm weapon, seated on the muzzle at the actor's first pose and keyed for each
    shot (frame, side, strength)."""
    scene = bpy.context.scene
    model, arm = actor.model, actor.arm
    flash_mat = bpy.data.materials.get("flash") or mat("flash", (1.0, 0.78, 0.35), emission=60.0)
    W1 = actor.world(1)
    made = {}
    for sd in sorted({s[1] for s in shots}):
        link = model.points[f"muzzle{sd}"][0]
        p, d = model.points[f"muzzle{sd}"][1], model.dirs[f"aim{sd}"][1]
        s = 0.16 * H
        vs, fs = [], []
        for k in range(4):                                    # a star of blades down the bore and a disc across it
            a = math.pi * k / 4
            u = Vector((math.cos(a), math.sin(a), 0))
            n0 = len(vs)
            vs += [tuple(u * 0.07 * s), tuple(u * 0.5 * s + Vector((0, 0, 0.9 * s))), tuple(Vector((0, 0, 2.6 * s))), tuple(-u * 0.5 * s + Vector((0, 0, 0.9 * s))), tuple(-u * 0.07 * s)]
            fs.append((n0, n0 + 1, n0 + 2, n0 + 3, n0 + 4))
        for k in range(8):
            a0, a1 = math.pi * k / 4, math.pi * (k + 0.5) / 4
            n0 = len(vs)
            vs += [(0, 0, 0.08 * s), (math.cos(a0) * 1.1 * s, math.sin(a0) * 1.1 * s, 0.1 * s), (math.cos(a1) * 0.45 * s, math.sin(a1) * 0.45 * s, 0.1 * s),
                   (math.cos(a0 + math.pi / 4) * 1.1 * s, math.sin(a0 + math.pi / 4) * 1.1 * s, 0.1 * s)]
            fs += [(n0, n0 + 1, n0 + 2), (n0, n0 + 2, n0 + 3)]
        o = mesh_obj(f"Flash.{actor.name}.{sd}", vs, fs, flash_mat)
        lamp = bpy.data.objects.new(o.name + ".light", bpy.data.lights.new(o.name + ".light", "POINT"))
        lamp.data.color, lamp.data.shadow_soft_size = (1.0, 0.75, 0.4), 0.3
        scene.collection.objects.link(lamp)
        z = Vector(d).normalized()
        x = z.orthogonal().normalized()
        m = Matrix((x, z.cross(x), z)).transposed().to_4x4()
        m.translation = Vector(p) + z * 0.02
        scene.frame_set(1)
        o.parent, o.parent_type, o.parent_bone = arm, "BONE", actor.bone(link)
        bpy.context.view_layer.update()
        o.matrix_parent_inverse = Matrix.Identity(4)
        o.matrix_world = W1[link] @ m
        lamp.parent = o
        lamp.location = (0, 0, 0.6 * s)
        o.scale = (0, 0, 0)
        o.keyframe_insert("scale", frame=1)
        lamp.data.energy = 0.0
        lamp.data.keyframe_insert("energy", frame=1)
        made[sd] = (o, lamp)
    for frame, sd, kk in shots:
        o, lamp = made[sd]
        size = 0.55 + 0.45 * kk
        for df, sc, en in ((0, 0.0, 0.0), (1, 1.0, 1.0), (2, 0.75, 0.55), (3, 0.3, 0.12), (4, 0.0, 0.0)):
            o.scale = (sc * size,) * 3
            o.rotation_euler.rotate_axis("Z", 0.9)
            o.keyframe_insert("scale", frame=frame + df * frame_scale)
            lamp.data.energy = en * 2.5e3 * size * (H / 3.4) ** 2
            lamp.data.keyframe_insert("energy", frame=frame + df * frame_scale)
    return made


def render(scene, actors, frames, directory, prefix="f", each=None):
    """Render frames: per frame the scene is set, every actor's driven bones are solved for it, then it is drawn."""
    directory = Path(directory)
    directory.mkdir(exist_ok=True, parents=True)
    for i in frames:
        scene.frame_set(i)
        for a in actors:
            a.pose(i)
        if each:
            each(i)
        bpy.context.view_layer.update()
        scene.render.filepath = str(directory / f"{prefix}{i:04d}.png")
        bpy.ops.render.render(write_still=True)


def encode(directory, mp4, fps=24, prefix="f", start=1, extra=()):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-start_number", str(start), "-i", str(Path(directory) / f"{prefix}%04d.png"), *extra,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", str(mp4)], check=True)


def strip(mp4, png, every, cols=4, rows=2, width=480):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp4), "-vf", f"select='not(mod(n,{every}))',scale={width}:-1,tile={cols}x{rows}", "-frames:v", "1", str(png)], check=True)
