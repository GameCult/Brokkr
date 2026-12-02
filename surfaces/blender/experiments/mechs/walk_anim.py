"""Retargets a gait clip onto a rigged mech and renders it: blender ... walk_anim.py <breaker|seraph> <walk|turn|run> [solve|still|settle].
  (default)  solves, keys the armature, renders frames to $MECH_OUT/<name>_<clip>/ and encodes <name>_<clip>.mp4
  solve      solves and prints the report only
  still      renders five frames only
  settle     the clip solved at four times the frame rate (slow motion) and a close-up of one foot plant: the leg's
             load-path cylinders compressing, settling and rebounding. Encodes <name>_<clip>_settle.mp4
Writes <name>_<clip>_report.json: the fit, what each goal attained, the driven mechanisms' margins, the strut records'
compression and the load that drove them."""
import json, math, os, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bpy
import numpy as np
from mathutils import Matrix, Vector
import mechstage as S
import retarget as T

args = sys.argv[sys.argv.index("--") + 1:]
name, clip_name, mode = args[0], args[1], (args[2] if len(args) > 2 else "render")
OUT = S.OUT
SLOW = 4 if mode == "settle" else 1
FPS = T.FPS * SLOW
t0 = time.time()
scene = S.new_scene()
actor = S.Actor(name)
model = actor.model
c = T.clip(clip_name)
f = T.fit(model, c)
print(f"FIT {name}: hip {f['hip']:.2f} leg {f['leg']:.2f} half width {f['half_width']:.2f} reach fore {f['reach']['fore']:.2f} aft {f['reach']['aft']:.2f} step {f['step']:.2f} period {f['period']:.2f} s")
g = T.comply(model, f, T.walk_goals(c, f, FPS), c, FPS)
poses, rep = T.solve(model, f, g, log=print)
actor.poses = poses
rams, hoses = T.mechanisms(model, poses)
speed = 2 * f["step"] / f["period"]
print(f"SOLVED {g['n']} frames in {time.time() - t0:.1f} s; {clip_name}: {speed:.2f} m/s, {2 / f['period']:.2f} steps a second, duty {c['duty']}")
lines = T.report_lines(rep, rams, hoses)
print("\n".join(lines))


def path(key):
    return [list(model.point(model.fk(b, q), key)) for b, q in poses]


report = dict(name=name, clip=clip_name, frames=g["n"], fps=FPS, speed=speed, fit={k: v for k, v in f.items() if k != "stand"}, attained=rep, rams=rams, hoses=hoses, lines=lines,
              steps=g["steps"], paths={k: path(k) for k in ("soleL", "soleR", "pelvis")}, planted={sd: [bool(x) for x in g["feet"][sd]["planted"]] for sd in "LR"},
              strut={sd: [float(x) for x in g["strut"][sd]] for sd in "LR"}, load={sd: [float(x) for x in g["load"][sd]] for sd in "LR"}, sink=[float(x) for x in g["sink"]],
              struts=model.data["struts"])
suffix = "_settle" if mode == "settle" else ""
(OUT / f"{name}_{clip_name}{suffix}_report.json").write_text(json.dumps(report, default=float), encoding="utf-8")
if mode == "solve":
    sys.exit(0)

actor.key()
scene.frame_start, scene.frame_end = 1, g["n"]
H, z0 = f["hip"], f["ground"]
pel = np.array(report["paths"]["pelvis"])
mid = pel[:, :2].mean(axis=0)
cam = S.stage(scene, z0, extent=80.0, centre=(round(mid[0] / 10) * 10, round(mid[1] / 10) * 10))
cam.data.lens = 50
frames_dir = OUT / f"{name}_{clip_name}{suffix}"
frames = range(1, g["n"] + 1)
if mode == "settle":
    # one plant of the right foot, from just before it lands to its toe-off, seen from behind and outboard at shin height
    st = [s for s in g["steps"] if s["side"] == "R"][1]
    nxt = [s for s in g["steps"] if s["side"] == "R"][2]
    u = g["u"]
    a, b = int(np.argmin(np.abs(u - (st["land"] - 0.1)))) + 1, int(np.argmin(np.abs(u - (nxt["lift"] + 0.04)))) + 1
    frames = range(a, b + 1)
    foot = Vector(st["b"])
    cam.data.lens = 55
    S.look(cam, foot + Vector((1.25 * H, -1.35 * H, 0.42 * H)), foot + Vector((0.0, -0.05 * H, 0.26 * H)))
    print(f"SETTLE frames {a}..{b}: right strut settles to {max(g['strut']['R'][a - 1:b]) * 1000:.0f} mm; load peak {max(g['load']['R'][a - 1:b]):.2f} body weights; pelvis sinks {max(g['sink'][a - 1:b]) * 1000:.0f} mm")
elif clip_name == "turn":
    lo, hi = pel[:, :2].min(axis=0), pel[:, :2].max(axis=0)
    ctr, span = 0.5 * (lo + hi), max(hi - lo) + 4.5 * H
    cam.data.lens = 35
    S.look(cam, (ctr[0] + 0.75 * span, ctr[1] - 0.9 * span, 0.55 * span), (ctr[0], ctr[1], 0.75 * H))
else:
    ys = T.spring(np.interp(np.arange(g["n"]), [0, g["n"] - 1], [pel[0, 1], pel[-1, 1]]) * 0.35 + pel[:, 1] * 0.65, 1 / FPS, 0.25, 1.0)
    for i in range(g["n"]):
        S.look(cam, (4.7 * H, ys[i] + 3.0 * H, 0.6 * H), (0, ys[i] + 0.1 * H, 0.8 * H))
        cam.keyframe_insert("location", frame=i + 1)
        cam.keyframe_insert("rotation_euler", frame=i + 1)
if mode == "still":
    frames = [1] + [int(g["n"] * k / 4) for k in (1, 2, 3)] + [g["n"]]
t1 = time.time()
S.render(scene, [actor], frames, frames_dir)
print(f"RENDERED {len(frames)} frames in {time.time() - t1:.0f} s")
if mode != "still":
    mp4 = OUT / f"{name}_{clip_name}{suffix}.mp4"
    S.encode(frames_dir, mp4, T.FPS, start=frames[0])
    print("MP4", mp4, round(time.time() - t0), "s")
