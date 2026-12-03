"""The load strut's catalog sheet: blender ... strut_bench.py. Each rigged mech's strut leg (walk_rig.py), standing, with
its oleo's slide written to four compressions: extended, as it stands on both feet (Model.strut_rest), under one weight,
and closed. The torque links and the heel rams are solved for each (mechrig.pose), the sole is kept on the ground.
Writes $MECH_OUT/catalog_load_strut.png: a row per mech, the compression and the joint record's numbers under each."""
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
    st = model.data["struts"][0]
    j, sd = model.index[st["dof"]], st["side"]
    cases = [("extended", 0.0), ("standing, half the weight", model.strut_rest({st["name"]: 0.5})[st["name"]][0]), ("one weight", model.strut_rest({st["name"]: 1.0})[st["name"]][0]), ("closed", st["travel"])]
    base, q0 = f["stand"]
    actor.poses = []
    for _, x in cases:
        q = q0.copy()
        q[j] = -x
        b = base.copy()
        sole = model.point(model.fk(b, q), f"sole{sd}")
        b = Matrix.Translation((0, 0, f["ground"] - sole.z)) @ b           # the strut leg's sole on the ground
        actor.poses.append((b, q))
    actor.key()
    H = f["hip"]
    cam = S.stage(scene, f["ground"], extent=30.0, size=(640, 800))
    cam.data.lens = 60
    foot = model.point(model.fk(*actor.poses[0]), f"sole{sd}")
    S.look(cam, foot + Vector((1.5 * H, 1.25 * H, 0.38 * H)), foot + Vector((0, 0, 0.3 * H)))
    frames_dir = OUT / f"strut_bench_{name}"
    S.render(scene, [actor], range(1, len(cases) + 1), frames_dir)
    for k, (label, x) in enumerate(cases):
        tiles.append(frames_dir / f"f{k + 1:04d}.png")
        labels.append(f"{name.upper()} oleo_shin  {label}  {x * 1000:.0f} mm of {st['travel'] * 1000:.0f}  ({st['hertz']} Hz  ratio {st['damping_ratio']})")
font = "C\:/Windows/Fonts/arial.ttf"
args = ["ffmpeg", "-y", "-loglevel", "error"]
for t in tiles:
    args += ["-i", str(t)]
chain = "".join(f"[{k}:v]drawtext=fontfile='{font}':text='{labels[k]}':x=10:y=h-30:fontsize=17:fontcolor=white:box=1:boxcolor=black@0.6[t{k}];" for k in range(len(tiles)))
chain += "".join(f"[t{k}]" for k in range(len(tiles))) + f"xstack=inputs={len(tiles)}:layout=" + "|".join(f"{640 * (k % 4)}_{800 * (k // 4)}" for k in range(len(tiles)))
subprocess.run(args + ["-filter_complex", chain, "-frames:v", "1", str(OUT / "catalog_load_strut.png")], check=True)
print("CATALOG", OUT / "catalog_load_strut.png")
