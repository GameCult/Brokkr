"""Retargets a goal clip onto a rigged mech and renders it: blender ... walk_anim.py <breaker|seraph> <walk|fight> [solve|still|rig].
  (default)  solves, keys the armature, renders frames to $MECH_OUT/<name>_<clip>/ and encodes <name>_<clip>.mp4
  solve      solves and prints the report only
  still      renders three frames only
  rig        renders the armature's views for the contact sheet (walk_sheet.py lays it out)
Writes <name>_<clip>_report.json: the fit, what each goal attained, the driven mechanisms' margins, and for the walk
the foot paths and strip frames walk_sheet.py draws."""
import json, math, os, subprocess, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bpy
import numpy as np
from mathutils import Matrix, Vector
import mechrig as R
import retarget as T

args = sys.argv[sys.argv.index("--") + 1:]
name, clip_name, mode = args[0], args[1], (args[2] if len(args) > 2 else "render")
OUT = Path(os.environ["MECH_OUT"])
ENGINE = os.environ.get("MECH_ENGINE", "BLENDER_EEVEE")
SIZE = (1280, 720)
t0 = time.time()
bpy.ops.wm.open_mainfile(filepath=str(OUT / f"{name}_rigged.blend"))
scene = bpy.context.scene
arm = bpy.data.objects[scene["mech_rig"]]
model = R.Model.load(OUT / f"{name}_model.json")
c = T.clip(clip_name)
f = T.fit(model, c)
print(f"FIT {name}: hip {f['hip']:.2f} leg {f['leg']:.2f} half width {f['half_width']:.2f} reach fore {f['reach']['fore']:.2f} aft {f['reach']['aft']:.2f} step {f['step']:.2f} period {f['period']:.2f} s")
g = T.walk_goals(c, f) if clip_name == "walk" else T.fight_goals(c, f, model)
poses, rep = T.solve(model, f, g, log=print)
rams, hoses = T.mechanisms(model, poses)
print(f"SOLVED {g['n']} frames in {time.time() - t0:.1f} s")
print(f"  planted-foot slip {rep['slip'] * 1000:.1f} mm; pelvis height miss {rep['pelvis_z'] * 1000:.0f} mm, path miss {rep['pelvis_y'] * 1000:.0f} mm; facing miss {rep['facing']:.2f} deg; aim miss {rep['aim']:.2f} deg")
print(f"  sway attained {rep['sway']}; pelvis yaw attained {rep['yaw']}; frames at a limit {rep['limits']}")
for k, m in rams.items():
    print(f"  ram {k}: travel {m['travel'][0]:+.3f} .. {m['travel'][1]:+.3f} m, least seat: bottom {m['bottom']:.3f} gland {m['gland']:.3f}, off plane {m['off_plane'] * 1000:.1f} mm")
if hoses:
    print("  hose stretch", min(h[0] for h in hoses.values()), "..", max(h[1] for h in hoses.values()))


def path(key):
    return [list(model.point(model.fk(b, q), key)) for b, q in poses]


report = dict(name=name, clip=clip_name, frames=g["n"], fps=T.FPS, fit={k: v for k, v in f.items() if k != "stand"}, attained=rep, rams=rams, hoses=hoses,
              steps=g["steps"], paths={k: path(k) for k in ("soleL", "soleR", "toeL", "toeR", "heelL", "heelR", "ankleL", "ankleR", "pelvis", "muzzleR")},
              planted={sd: [bool(x) for x in g["feet"][sd]["planted"]] for sd in "LR"})
if mode == "solve":
    (OUT / f"{name}_{clip_name}_report.json").write_text(json.dumps(report, default=float), encoding="utf-8")
    sys.exit(0)

# --- keys -----------------------------------------------------------------------------------------------------------
for i, (base, q) in enumerate(poses):
    R.apply(arm, model, base, q, i + 1)
scene.frame_start, scene.frame_end = 1, g["n"]
scene.render.fps = T.FPS
print(f"KEYED in {time.time() - t0:.1f} s")


# --- stage ----------------------------------------------------------------------------------------------------------
def mat(name_, color, emission=0.0, rough=0.7):
    m = bpy.data.materials.new(name_)
    m.use_nodes = True
    n = m.node_tree.nodes["Principled BSDF"]
    n.inputs["Base Color"].default_value = (*color, 1)
    n.inputs["Roughness"].default_value = rough
    if emission:
        n.inputs["Emission Color"].default_value = (*color, 1)
        n.inputs["Emission Strength"].default_value = emission
    m.diffuse_color = (*color, 1)
    return m


def mesh_obj(name_, verts, faces, material):
    me = bpy.data.meshes.new(name_)
    me.from_pydata(verts, [], faces)
    o = bpy.data.objects.new(name_, me)
    scene.collection.objects.link(o)
    me.materials.append(material)
    return o


H = f["hip"]
z0 = f["ground"]
ext = 60.0
mesh_obj("Stage.ground", [(-ext, -ext, z0), (ext, -ext, z0), (ext, 4 * ext, z0), (-ext, 4 * ext, z0)], [(0, 1, 2, 3)], mat("stage_ground", (0.33, 0.31, 0.28)))
verts, faces = [], []
for k in range(-30, 121):                                    # a line across the path every 2 m, a heavier one every 10
    y, w = 2.0 * k, (0.09 if k % 5 == 0 else 0.03)
    n0 = len(verts)
    verts += [(-ext, y - w, z0 + 0.004), (ext, y - w, z0 + 0.004), (ext, y + w, z0 + 0.004), (-ext, y + w, z0 + 0.004)]
    faces.append((n0, n0 + 1, n0 + 2, n0 + 3))
for k in range(-30, 31):
    x, w = 2.0 * k, (0.09 if k % 5 == 0 else 0.03)
    n0 = len(verts)
    verts += [(x - w, -ext, z0 + 0.004), (x + w, -ext, z0 + 0.004), (x + w, 4 * ext, z0 + 0.004), (x - w, 4 * ext, z0 + 0.004)]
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
scene.render.resolution_x, scene.render.resolution_y = SIZE
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False
if ENGINE == "BLENDER_EEVEE":
    scene.eevee.taa_render_samples = 12
else:
    scene.display.shading.light, scene.display.shading.color_type = "STUDIO", "MATERIAL"
    scene.display.shading.show_shadows, scene.display.shading.show_cavity = True, True
scene.view_settings.view_transform = "Standard"


def look(cam_obj, eye, target):
    d = Vector(target) - Vector(eye)
    cam_obj.location = eye
    cam_obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


# --- muzzle flashes ---------------------------------------------------------------------------------------------------
if g["flashes"]:
    flash_mat = mat("flash", (1.0, 0.78, 0.35), emission=60.0)
    scene.frame_set(1)
    W1 = model.fk(*poses[0])                              # the armature stands in frame 1's pose while the flashes are seated
    flash = {}
    for sd in "LR":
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
        o = mesh_obj(f"Flash{sd}", vs, fs, flash_mat)
        lamp = bpy.data.objects.new(f"Flash{sd}.light", bpy.data.lights.new(f"Flash{sd}.light", "POINT"))
        lamp.data.color, lamp.data.shadow_soft_size = (1.0, 0.75, 0.4), 0.3
        scene.collection.objects.link(lamp)
        z = Vector(d).normalized()
        x = z.orthogonal().normalized()
        m = Matrix((x, z.cross(x), z)).transposed().to_4x4()
        m.translation = Vector(p) + z * 0.02
        o.parent, o.parent_type, o.parent_bone = arm, "BONE", (model.dofs[link]["name"] if link >= 0 else "Root")
        bpy.context.view_layer.update()
        o.matrix_parent_inverse = Matrix.Identity(4)
        o.matrix_world = W1[link] @ m
        lamp.parent = o
        lamp.location = (0, 0, 0.6 * s)
        o.scale = (0, 0, 0)
        o.keyframe_insert("scale", frame=1)
        lamp.data.energy = 0.0
        lamp.data.keyframe_insert("energy", frame=1)
        flash[sd] = (o, lamp)
    for frame, sd, kk in g["flashes"]:
        o, lamp = flash[sd]
        size = 0.55 + 0.45 * kk
        for df, sc, en in ((0, 0.0, 0.0), (1, 1.0, 1.0), (2, 0.75, 0.55), (3, 0.3, 0.12), (4, 0.0, 0.0)):
            o.scale = (sc * size,) * 3
            o.rotation_euler.rotate_axis("Z", 0.9)
            o.keyframe_insert("scale", frame=frame + df)
            lamp.data.energy = en * 2.5e3 * size * (H / 3.4) ** 2
            lamp.data.keyframe_insert("energy", frame=frame + df)
    for trg in c["targets"][:2]:                              # what it shoots at: a pylon at each target
        b, d, h = math.radians(trg["bearing"]), trg["range"] * H, trg["height"] * H
        px, py = -math.sin(b) * d, math.cos(b) * d + f["pelvis_xy"][1]
        w = 0.25 * H
        mesh_obj("Stage.target", [(px - w, py - w, z0), (px + w, py - w, z0), (px + w, py + w, z0), (px - w, py + w, z0), (px - w, py - w, z0 + h + w), (px + w, py - w, z0 + h + w), (px + w, py + w, z0 + h + w), (px - w, py + w, z0 + h + w)],
                 [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)], mat("stage_target", (0.5, 0.1, 0.06)))

# --- cameras ----------------------------------------------------------------------------------------------------------
top = H * 1.85                                               # about the mech's height
pel = np.array(report["paths"]["pelvis"])
cam.data.lens = 50
frames_dir = OUT / f"{name}_{clip_name}"
frames_dir.mkdir(exist_ok=True)


def key_camera():
    if clip_name == "walk":
        ys = T.spring(np.interp(np.arange(g["n"]), [0, g["n"] - 1], [pel[0, 1], pel[-1, 1]]) * 0.35 + pel[:, 1] * 0.65, 1 / T.FPS, 0.25, 1.0)
        for i in range(g["n"]):
            look(cam, (4.7 * H, ys[i] + 3.0 * H, 0.6 * H), (0, ys[i] + 0.1 * H, 0.8 * H))
            cam.keyframe_insert("location", frame=i + 1)
            cam.keyframe_insert("rotation_euler", frame=i + 1)
    else:
        look(cam, (-2.1 * H, 4.7 * H, 0.8 * H), (0.05 * H, 0.5 * H, 0.92 * H))


def render_frames(frames, directory, prefix="f"):
    for i in frames:
        scene.frame_set(i)
        scene.render.filepath = str(directory / f"{prefix}{i:04d}.png")
        bpy.ops.render.render(write_still=True)


if mode == "rig":
    # the armature drawn as geometry: a pin along every DOF's axis, a strut from each joint to its parent's
    scene.frame_set(1)
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light, scene.display.shading.color_type = "STUDIO", "OBJECT"
    scene.display.shading.show_shadows = False
    scene.render.film_transparent = True
    for o in scene.objects:
        if o.name.startswith("Stage.") and o.type == "MESH":
            o.hide_render = True
        elif o.type in ("MESH", "CURVE"):
            o.color = (0.62, 0.64, 0.66, 1.0)
    colors = {"hip": (0.9, 0.2, 0.1), "knee": (1.0, 0.55, 0.0), "ankle": (1.0, 0.85, 0.1), "ankle roll": (0.5, 0.9, 0.1), "waist": (0.1, 0.7, 0.9), "shoulder slew": (0.1, 0.35, 1.0),
              "shoulder hinge": (0.5, 0.3, 1.0), "arm twist": (0.85, 0.2, 0.9), "elbow": (1.0, 0.3, 0.6), "recoil slide": (0.1, 0.9, 0.6)}
    base, q = poses[0]
    W = model.fk(base, q)
    pins = {}

    def rod(a, b, r, color, nm):
        a, b = Vector(a), Vector(b)
        z = (b - a).normalized()
        x = z.orthogonal().normalized()
        y = z.cross(x)
        vs, fs = [], []
        for k in range(10):
            ang = 2 * math.pi * k / 10
            off = (x * math.cos(ang) + y * math.sin(ang)) * r
            vs += [tuple(a + off), tuple(b + off)]
        for k in range(10):
            j = (k + 1) % 10
            fs.append((2 * k, 2 * j, 2 * j + 1, 2 * k + 1))
        fs += [tuple(range(0, 20, 2)), tuple(range(1, 20, 2))]
        o = mesh_obj(nm, vs, fs, mat(nm, color[:3]))
        o.color = (*color[:3], 1.0)
        o.show_in_front = True
        return o
    labels = []
    for i, d in enumerate(model.dofs):
        Wp = W[model.parent[i]]
        o_w, a_w = Wp @ model.origin[i], (Wp.to_3x3() @ model.axis[i]).normalized()
        L = 0.16 * H
        rod(o_w - a_w * L, o_w + a_w * L, 0.022 * H, colors[d["mechanism"]], f"Pin.{d['name']}")
        par = model.parent[i]
        p_w = (W[model.parent[par]] @ model.origin[par]) if par >= 0 else base @ Vector(model.data["root"])
        if (p_w - o_w).length > 1e-3:
            rod(p_w, o_w, 0.008 * H, (0.05, 0.05, 0.05), f"Strut.{d['name']}")
        labels.append((d["name"], d["mechanism"], d["kind"], list(o_w)))
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 2.3 * H
    scene.render.resolution_x, scene.render.resolution_y = 1100, 1100
    views = {"front": ((0, 30 * H, 0.95 * H), (0, 0, 0.95 * H)), "side": ((30 * H, 0, 0.95 * H), (0, 0, 0.95 * H)), "quarter": ((18 * H, 22 * H, 8 * H), (0, 0, 0.95 * H))}
    out_views = {}
    from bpy_extras.object_utils import world_to_camera_view
    for pass_name in ("solid", "pins"):
        for o in scene.objects:
            if o.type in ("MESH", "CURVE") and not o.name.startswith(("Pin.", "Strut.", "Stage.")):
                o.hide_render = pass_name == "pins"
        for vn, (eye, target) in views.items():
            look(cam, eye, target)
            bpy.context.view_layer.update()
            scene.render.filepath = str(OUT / f"{name}_rig_{vn}_{pass_name}.png")
            bpy.ops.render.render(write_still=True)
            out_views[vn] = [(nm, mech, kind, list(world_to_camera_view(scene, cam, Vector(p)))[:2]) for nm, mech, kind, p in labels]
    count, lines = R.census(model)
    (OUT / f"{name}_rig_views.json").write_text(json.dumps(dict(views=out_views, count=count, lines=lines, colors=colors, rams=len(model.data["rams"]), hoses=len(model.data["hoses"]))), encoding="utf-8")
    print("RIG VIEWS", time.time() - t0)
    sys.exit(0)

key_camera()
if clip_name == "walk":
    # the side sheet's frames: a fixed orthographic side camera, transparent film; walk_sheet.py composes them and draws the paths
    side = bpy.data.objects.new("Stage.side", bpy.data.cameras.new("Stage.side"))
    scene.collection.objects.link(side)
    side.data.type = "ORTHO"
    y_lo, y_hi = pel[0, 1] - 1.3 * H, pel[-1, 1] + 1.6 * H
    side.data.ortho_scale = y_hi - y_lo
    sw, sh = 2400, int(2400 * (2.25 * H) / (y_hi - y_lo))
    look(side, (40 * H, 0.5 * (y_lo + y_hi), 1.0 * H), (0, 0.5 * (y_lo + y_hi), 1.0 * H))
    report["side"] = dict(y_lo=y_lo, y_hi=y_hi, z_mid=1.0 * H, size=(sw, sh))
    steps = g["steps"]
    u, fps = g["u"], T.FPS
    mids = [int(np.argmin(np.abs(u - (st["lift"] + 0.5 * (1 - c["duty"]))))) + 1 for st in steps]
    report["side"]["strobe"] = [1, mids[2], mids[4] if len(mids) > 4 else mids[-1], g["n"]]
    cyc = [int(np.argmin(np.abs(u - (1.0 + k / 8)))) + 1 for k in range(8)]      # eight phases of the second gait cycle
    report["side"]["cycle"] = cyc
(OUT / f"{name}_{clip_name}_report.json").write_text(json.dumps(report, default=float), encoding="utf-8")

if mode == "mech":
    # the driven mechanisms close up: the right lower leg from behind at eight phases of a gait cycle, each with its rams' state
    rows = []
    scene.render.resolution_x, scene.render.resolution_y = 700, 700
    cam.data.lens = 60
    for i in report["side"]["cycle"]:
        ank = Vector(report["paths"]["ankleR"][i - 1])
        look(cam, ank + Vector((1.1 * H, -1.5 * H, 0.35 * H)), ank + Vector((0, 0, 0.22 * H)))
        cam.keyframe_insert("location", frame=i)
        cam.keyframe_insert("rotation_euler", frame=i)
        render_frames([i], frames_dir, "mech")
        st = model.rams(model.fk(*poses[i - 1]))
        rows.append(dict(frame=i, rams={k: v for k, v in st.items() if k.startswith("LegR")}, hoses={k: v for k, v in model.hoses(model.fk(*poses[i - 1])).items() if k.startswith("KneeHoseR")}))
    (OUT / f"{name}_mech_views.json").write_text(json.dumps(rows, default=float), encoding="utf-8")
    print("MECH VIEWS", time.time() - t0)
    sys.exit(0)


def side_frames():
    scene.camera = side
    scene.render.film_transparent = True
    scene.render.resolution_x, scene.render.resolution_y = report["side"]["size"]
    for o in scene.objects:
        if o.name == "Stage.grid":
            o.hide_render = True
    render_frames(sorted(set(report["side"]["strobe"])), frames_dir, "side")
    track = bpy.data.objects.new("Stage.track", bpy.data.cameras.new("Stage.track"))
    scene.collection.objects.link(track)
    track.data.type, track.data.ortho_scale = "ORTHO", 2.25 * H
    scene.camera = track
    scene.render.resolution_x, scene.render.resolution_y = 600, 600
    for i in report["side"]["cycle"]:
        y = pel[i - 1, 1]
        look(track, (40 * H, y, 1.0 * H), (0, y, 1.0 * H))
        render_frames([i], frames_dir, "cyc")


if mode == "still":
    render_frames([1, g["n"] // 2, (g["flashes"][0][0] + 1) if g["flashes"] else g["n"] // 3], frames_dir, "still")
    if clip_name == "walk":
        side_frames()
    print("STILLS", time.time() - t0)
    sys.exit(0)

t1 = time.time()
render_frames(range(1, g["n"] + 1), frames_dir)
print(f"RENDERED {g['n']} frames in {time.time() - t1:.0f} s")
if clip_name == "walk":
    side_frames()
mp4 = OUT / f"{name}_{clip_name}.mp4"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(T.FPS), "-i", str(frames_dir / "f%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", str(mp4)], check=True)
print("MP4", mp4, round(time.time() - t0), "s")
