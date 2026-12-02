"""The glTF round trip: blender ... walk_export.py <breaker|seraph> [clip]. Solves the clip, bakes the driven bones'
per-frame solve into keys (the only place they are baked: glTF carries keys, not records), exports armature, skinned
mesh and animation to $MECH_OUT/<name>_<clip>.glb, then empties Blender, imports the file and plays it: nothing in
that scene knows the Model. Both are rendered close on the right lower leg and set side by side in
gltf_roundtrip.mp4 (left: the rig, mechanisms solved per frame; right: the glTF, keys only), and the imported rams
are measured: each barrel bone must still point at its rod bone's pin, and the pin must stand where the Model has it."""
import json, math, os, subprocess, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bpy
import numpy as np
from mathutils import Matrix, Vector
import mechstage as S
import retarget as T

args = sys.argv[sys.argv.index("--") + 1:]
name, clip_name = args[0], (args[1] if len(args) > 1 else "walk")
OUT, FPS = S.OUT, T.FPS
t0 = time.time()
scene = S.new_scene()
actor = S.Actor(name)
model = actor.model
c = T.clip(clip_name)
f = T.fit(model, c)
g = T.comply(model, f, T.walk_goals(c, f), c)
actor.poses, rep = T.solve(model, f, g)
actor.key(bake=True)
scene.frame_start, scene.frame_end = 1, g["n"]
scene.render.fps = FPS
H = f["hip"]
u = g["u"]
a, b = int(np.argmin(np.abs(u - 1.0))) + 1, int(np.argmin(np.abs(u - 2.0))) + 1          # one gait cycle
frames = list(range(a, b + 1))
ankle = {i: model.point(actor.world(i), "ankleR") for i in frames}
truth = {i: {r["name"]: (model.point(actor.world(i), r["a"]), model.point(actor.world(i), r["b"])) for r in model.data["rams"]} for i in frames}
hose_truth = {i: model.hoses(actor.world(i)) for i in frames}


def shoot(directory, actors):
    cam = S.stage(bpy.context.scene, f["ground"], extent=80.0, size=(640, 720), centre=(0, 20))
    cam.data.lens = 50
    for i in frames:
        S.look(cam, ankle[i] + Vector((1.2 * H, -1.45 * H, 0.5 * H)), ankle[i] + Vector((0, 0, 0.3 * H)))
        cam.keyframe_insert("location", frame=i)
        cam.keyframe_insert("rotation_euler", frame=i)
    S.render(bpy.context.scene, actors, frames, directory)


shoot(OUT / "gltf_a", [actor])
glb = OUT / f"{name}_{clip_name}.glb"
for o in bpy.context.scene.objects:
    o.select_set(o is actor.arm or o.parent is actor.arm)
bpy.context.view_layer.objects.active = actor.arm
bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", use_selection=True, export_animations=True, export_skins=True, export_extras=True, export_force_sampling=True,
                          export_optimize_animation_size=False, export_frame_range=True, export_yup=True)
print(f"EXPORTED {glb} {glb.stat().st_size / 1e6:.1f} MB; baked {len(model.data['driven'])} driven bones over {g['n']} frames")

# --- a clean Blender: only the file --------------------------------------------------------------------------------
scene = S.new_scene()
bpy.ops.import_scene.gltf(filepath=str(glb), bone_heuristic="BLENDER")
scene = bpy.context.scene
scene.render.fps = FPS
arm = next(o for o in scene.objects if o.type == "ARMATURE")
meshes = [o for o in scene.objects if o.type == "MESH"]
print(f"IMPORTED: armature {arm.name} with {len(arm.data.bones)} bones, {len(meshes)} mesh(es), {sum(len(m.data.vertices) for m in meshes)} vertices, constraints {sum(len(pb.constraints) for pb in arm.pose.bones)}, drivers {len(arm.animation_data.drivers) if arm.animation_data else 0}")
worst_angle, worst_pin, worst_len = 0.0, 0.0, 0.0
for i in frames:
    scene.frame_set(i)
    bpy.context.view_layer.update()
    for r in model.data["rams"]:
        pb_a, pb_b = arm.pose.bones[r["barrel_bone"]], arm.pose.bones[r["rod_bone"]]
        Wa, Wb = arm.matrix_world @ pb_a.matrix, arm.matrix_world @ pb_b.matrix
        line = (Wb.translation - Wa.translation)
        worst_angle = max(worst_angle, math.degrees(Wa.col[1].xyz.normalized().angle(line.normalized())), math.degrees((-Wb.col[1].xyz.normalized()).angle(line.normalized())))
        ta, tb = truth[i][r["name"]]
        worst_pin = max(worst_pin, (Wa.translation - ta).length, (Wb.translation - tb).length)
        worst_len = max(worst_len, abs(line.length - (tb - ta).length))
lines = [f"glTF round trip, {name} {clip_name}, {len(frames)} frames of one gait cycle, {len(model.data['rams'])} rams:",
         f"  a barrel or rod bone off the line between its two pins: at most {worst_angle:.4f} deg",
         f"  a pin off where the Model has it: at most {worst_pin * 1000:.3f} mm; ram length off: at most {worst_len * 1000:.3f} mm",
         f"  hoses in the file are skinned mesh: knee hose length over the cycle {min(h['stretch'] for i in frames for k, h in hose_truth[i].items() if 'Knee' in k):.3f} .. {max(h['stretch'] for i in frames for k, h in hose_truth[i].items() if 'Knee' in k):.3f} of built"]
print("\n".join(lines))
(OUT / "gltf_roundtrip.txt").write_text("\n".join(lines), encoding="utf-8")
shoot(OUT / "gltf_b", [])
mp4 = OUT / "gltf_roundtrip.mp4"
font = "C\\:/Windows/Fonts/arial.ttf"
label = lambda text: f"drawtext=fontfile='{font}':text='{text}':x=16:y=16:fontsize=22:fontcolor=white:box=1:boxcolor=black@0.5"
loops = 3
cmd = ["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", str(loops - 1), "-framerate", str(FPS // 2), "-start_number", str(a), "-i", str(OUT / "gltf_a" / "f%04d.png"),
       "-stream_loop", str(loops - 1), "-framerate", str(FPS // 2), "-start_number", str(a), "-i", str(OUT / "gltf_b" / "f%04d.png")]
try:
    subprocess.run(cmd + ["-filter_complex", f"[0]{label('Blender rig, mechanisms solved per frame')}[l];[1]{label('glTF reloaded in an empty scene, keys only')}[r];[l][r]hstack", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", str(mp4)], check=True)
except subprocess.CalledProcessError:
    subprocess.run(cmd + ["-filter_complex", "[0][1]hstack", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", str(mp4)], check=True)
print("MP4", mp4, round(time.time() - t0), "s")
