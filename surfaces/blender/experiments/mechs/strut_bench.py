"""The load strut's catalog sheet: blender ... strut_bench.py. Each rigged mech (walk_rig.py) standing on both feet with
its body held at one height, and both oleos' slides written to four compressions: extended, as it stands
(Model.strut_rest under half the weight), under one weight, and closed. The body does not come down as a strut
closes: the legs are solved again for each (retarget.ik on the hip, knee and ankle, the soles kept where they stand),
so the knee straightens by what the strut gives up and bends as it extends. The torque links, the heel rams and the
toe rams are solved for each (mechrig.pose).
Writes $MECH_OUT/catalog_load_strut.png: a row per mech, the compression, the knee's bend and the joint record's
numbers under each tile."""
import math, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bpy
import numpy as np
from mathutils import Matrix, Vector
import mechstage as S
import retarget as T

OUT = S.OUT
tiles, labels = [], []
for name in ("breaker", "seraph"):
    scene = S.new_scene()
    actor = S.Actor(name)
    model = actor.model
    f = T.fit(model, T.clip("walk"))
    st = next(x for x in model.data["struts"] if x["side"] == "R")
    sd, slides = st["side"], [model.index[x["dof"]] for x in model.data["struts"]]
    cases = [("extended", 0.0), ("standing", model.strut_rest({st["name"]: 0.5})[st["name"]][0]), ("one weight", model.strut_rest({st["name"]: 1.0})[st["name"]][0]), ("closed", st["travel"])]
    legs = T.chains(model)[0]
    knee = next(j for j in legs[sd] if model.dofs[j]["mechanism"] == "knee")
    base, q0 = f["stand"]
    soles = {s: model.point(model.fk(base, q0), f"sole{s}") for s in "LR"}
    base = Matrix.Translation((0, 0, -0.55 * st["travel"])) @ base              # the body's one height: low enough that the knee has the closed strut's length to give
    actor.poses, bends = [], []
    for label, x in cases:
        q = q0.copy()
        q[slides] = -x
        tasks = [t for s in "LR" for t in T.foot_tasks(s, soles[s])]
        _, q, _ = T.ik(model, base, q, tasks, legs["L"] + legs["R"], iters=120, damping=0.02)
        W = model.fk(base, q)
        miss = max((model.point(W, f"sole{s}") - soles[s]).length for s in "LR")
        bends.append(math.degrees(q[knee] - q0[knee]))
        print(f"BENCH {name} {label}: strut in {x * 1000:.0f} mm, knee {bends[-1]:+.1f} deg from the stance, soles off their marks by {miss * 1000:.1f} mm")
        actor.poses.append((base.copy(), q))
    actor.key()
    H = f["hip"]
    cam = S.stage(scene, f["ground"], extent=30.0, size=(640, 800))
    cam.data.lens = 48
    foot = soles[sd]
    S.look(cam, foot + Vector((1.75 * H, 1.0 * H, 0.42 * H)), foot + Vector((0, 0, 0.4 * H)))        # from outboard and a little ahead: the strut leg from sole to knee
    frames_dir = OUT / f"strut_bench_{name}"
    S.render(scene, [actor], range(1, len(cases) + 1), frames_dir)
    for k, (label, x) in enumerate(cases):
        tiles.append(frames_dir / f"f{k + 1:04d}.png")
        labels.append(f"{name.upper()} oleo_shin  {label}  {x * 1000:.0f} mm of {st['travel'] * 1000:.0f}  knee {bends[k]:+.1f} deg  ({st['hertz']} Hz  ratio {st['damping_ratio']})")
font = "C\:/Windows/Fonts/arial.ttf"
args = ["ffmpeg", "-y", "-loglevel", "error"]
for t in tiles:
    args += ["-i", str(t)]
chain = "".join(f"[{k}:v]drawtext=fontfile='{font}':text='{labels[k]}':x=10:y=h-30:fontsize=15:fontcolor=white:box=1:boxcolor=black@0.6[t{k}];" for k in range(len(tiles)))
chain += "".join(f"[t{k}]" for k in range(len(tiles))) + f"xstack=inputs={len(tiles)}:layout=" + "|".join(f"{640 * (k % 4)}_{800 * (k // 4)}" for k in range(len(tiles)))
subprocess.run(args + ["-filter_complex", chain, "-frames:v", "1", str(OUT / "catalog_load_strut.png")], check=True)
print("CATALOG", OUT / "catalog_load_strut.png")
