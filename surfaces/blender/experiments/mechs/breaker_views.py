"""BREAKER's cameras and views, third pass: builds it (breaker.py), solves the hero and rear cameras on the build's
marked points (breaker_form.marks against concepts.json's marks), paints it and renders what breaker_sheets.py reads.

The hero camera is solved on the torso's rigid marks alone (eye ports, hood brow, prow corners, the 03, the blocks'
corners), upright, with the marked horizon and an eye floor, as the second pass solved it; the limbs stand as the
walking skeleton's lay poses them, and their marks' misses are printed, not fitted. The rear camera is solved
square-on from the rear view's marks on the same build (the sheet's rear view stands at rest; ours is the hero's
pose from behind). BREAKER_KEEP=1 reads breaker_cameras.json beside this file and solves nothing.

MECH_QUICK: 8 samples at 1000 px, hero and rear only. BREAKER_LOOK=1: hand-set turns only."""
import json, math, os, runpy, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
g = runpy.run_path(str(HERE / "breaker.py"))
import bpy
import numpy as np
from mathutils import Vector
import camsolve
import mechlib as M
import paint
import breaker_form as BF

body, OUT, t0, CFG = g["body"], g["OUT"], g["t0"], g["CFG"]
core, legs, arms = body["core"], body["legs"], body["arms"]
QUICK = bool(os.environ.get("MECH_QUICK"))
CHARACTER_BOX = [150, 0, 670, 170]
PAINT = dict(base_color=(0.082, 0.078, 0.056), wear=1.3, grime=1.0, streaks=1.2)     # the sheet's drab under this stage's light: the preset's own base rendered near black at figure scale (first look)

# --- cameras ----------------------------------------------------------------------------------------------------------------
world = {k: list(v) for k, v in BF.marks(body, CFG).items()}
views = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["breaker"]["skeleton"]["views"]
kept = HERE / "breaker_cameras.json"
POSE = g["POSE"]
TAG = "hero" if POSE == "hero" else "rear"          # each view's camera is solved, and its marks judged, on the build as that view stands
cams = json.loads(kept.read_text(encoding="utf-8")) if kept.exists() else {}
if not os.environ.get("BREAKER_KEEP"):
    v = views[TAG]
    if TAG == "hero":
        cams["hero"] = camsolve.solve(world, {k: p for k, p in v["marks"].items() if k.startswith(BF.RIGID)}, v["box"], model="upright", unit=1024, height_px=v["ground"] - v["top"],
                                      horizon=v.get("horizon"), eye_floor=v.get("eye_floor"))
    else:
        cams["rear"] = camsolve.solve(world, v["marks"], v["box"], model="square", unit=1024, height_px=v["ground"] - v["top"], eye_floor=views["hero"].get("eye_floor"))
    kept.write_text(json.dumps(cams, indent=1), encoding="utf-8")
cam = cams[TAG]
print("\n".join(camsolve.report(TAG, cam)), flush=True)
marked = dict(views[TAG]["marks"], **views[TAG].get("pose_marks", {}))
names = [k for k in marked if k in world]
res = camsolve.project(cam, [world[k] for k in names]) - np.array([marked[k] for k in names], float)
rms = float((res ** 2).sum(1).mean() ** 0.5)
report = {"rms": rms, "median": float(np.median(np.hypot(res[:, 0], res[:, 1]))), "residuals": {k: [float(a), float(b)] for k, (a, b) in zip(names, res)},
          "pixels": {k: [round(float(c), 1) for c in camsolve.project(cam, [world[k]])[0]] for k in world}}
print(f"MARKS {TAG}: all {len(names)} on the build as it stands: rms {rms:.1f} px, median {report['median']:.1f}; worst "
      + ", ".join(f"{k} {math.hypot(*r):.0f}" for k, r in sorted(zip(names, res), key=lambda q: -math.hypot(*q[1]))[:6]), flush=True)
(OUT / "breaker_cameras.json").write_text(json.dumps(cams, indent=1), encoding="utf-8")
(OUT / f"breaker_skeleton_{TAG}.json").write_text(json.dumps({"world": {k: [round(c, 3) for c in v] for k, v in world.items()}, "view": report, "pose": POSE}, indent=1), encoding="utf-8")
(OUT / "breaker_plates.json").write_text(json.dumps(g.get("REPORT") or {}, indent=1), encoding="utf-8")
if os.environ.get("MECH_NO_RENDER"):
    raise SystemExit(0)

if os.environ.get("MECH_LINEUP"):          # the lineup card (lineup.py): BREAKER_POSE=hero, the hero camera's stance, the best solved
    import lineup
    feet = {s: [o for o in (leg["foot"], *leg["foot"].children_recursive) if o.type == "MESH" and not o.hide_render] for s, leg in legs.items()}
    lineup.run("Breaker", "assault", feet, feet["L"], roots=[body["pelvis"]], preset="breaker", paint_args=dict(PAINT, legibility=1.5))
    raise SystemExit(0)

# --- views ------------------------------------------------------------------------------------------------------------------
CHARACTER = ("Torso", "Eye", "Block", "Cockpit")
if TAG == "hero" and not QUICK and not os.environ.get("MECH_NO_EDGES"):
    edges = M.built_edges(cams["hero"], keep=lambda n: ".fit." not in n and ".mark." not in n)
    (OUT / "full_edges_hero.json").write_text(json.dumps(edges), encoding="utf-8")
    (OUT / "full_edges_character.json").write_text(json.dumps([e for e in edges if e["object"].startswith(CHARACTER)]), encoding="utf-8")
    print("edges", len(edges), "s", round(time.time() - t0, 1), flush=True)
lo, hi = M.bounds()
swapped = paint.apply("breaker", ground=lo.z, **PAINT)
print("PAINT", {k: v.name for k, v in swapped.items()}, flush=True)
rig, cam, centre, radius = M.stage_field(8 if QUICK else int(os.environ.get("MECH_SAMPLES", 64)))
W = 1000 if QUICK else 1600
frame = views["hero"]["frame"]
if os.environ.get("BREAKER_LOOK"):
    for az, el in ((18, 4), (180, 3), (90, 3), (-40, 10)):
        M.shot(rig, cam, radius, az, el, OUT / f"look_{az % 360:03d}.png", (W, W), margin=0.85, lens=60.0)
    raise SystemExit(0)
(OUT / "parts").mkdir(exist_ok=True)
Ll, Lr = legs["L"], legs["R"]
if TAG == "hero":
    M.shot(rig, cam, radius, 0, 0, OUT / "full_hero.png", (W, W), solved=cams["hero"], box=frame)
    shots = [("shin_side", Ll["links"][1], (0, 0.2, 1.05), 1.15, 96, 2), ("shin_front", Lr["links"][1], (0, 0.3, 0.9), 1.35, -24, 4)]
    if not QUICK:
        M.shot(rig, cam, radius, 0, 0, OUT / "full_character.png", (W, W), solved=cams["hero"], box=CHARACTER_BOX)
        M.silhouette(rig, cam, radius, 0, 0, OUT / "full_sil_hero.png", (700, 0), solved=cams["hero"], box=frame)
        M.shot(rig, cam, radius, 35, 6.0, OUT / "full_turn_035.png", (1100, 1100), margin=0.8, lens=85.0)
        shots += [("cockpit", core, (0, 0.8, 1.6), 0.9, 8, 12), ("chest", core, (0, 1.7, 0.8), 1.4, 16, 2), ("cannon", arms["R"]["fore"], (0, 0, 1.3), 1.9, -42, 6),
                  ("elbow", arms["L"]["elbow"], (0, 0, 0.3), 1.2, 75, 2), ("hip", Ll["links"][1], (0, 0, 0), 0.95, 68, -4), ("foot", Ll["foot"], (0, 0.3, 0.3), 1.4, 38, 12)]
else:
    M.shot(rig, cam, radius, 0, 0, OUT / "full_rear.png", (W, W), solved=cams["rear"])
    shots = [("lowerleg", Lr["links"][1], (0, -0.3, 0.9), 1.35, 174, 4)]
    if not QUICK:
        M.shot(rig, cam, radius, 150, 8.0, OUT / "full_turn_150.png", (1100, 1100), margin=0.8, lens=85.0)
        M.shot(rig, cam, radius, 90, 3.0, OUT / "full_turn_090.png", (1100, 1100), margin=0.8, lens=85.0)
        shots += [("back", core, (0, -1.0, 1.3), 2.3, 180, 8), ("shin_walk", Ll["links"][1], (0, 0.2, 1.05), 1.15, 96, 2)]
print("views s", round(time.time() - t0, 1), flush=True)
for tag, obj, local, span, az, el in shots:
    M.closeup(rig, cam, obj.matrix_world @ Vector(local), span, az, el, OUT / "parts" / f"{tag}.png", size=(1000, 720))
if not QUICK:
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / f"breaker_{POSE}.blend"))
print("total s", round(time.time() - t0, 1), flush=True)
