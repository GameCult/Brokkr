"""WYVERN's wings alone on their bearings, at the three figures of the sheet's DEPLOYMENT SEQUENCE: the character
built first (mech-pass2-common, step 1). Writes MECH_OUT/wyvern/wings_<pose>_<view>.png by Workbench, and
wings_joints.json (brokkr_kitbash.joints of each wing, the poses' rolls and limits)."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import wings as W
from mathutils import Vector
import bpy

t0 = time.time()
M.setup()
M.cache_kits()
import surface
surface.materials()
OUT = Path(os.environ["MECH_OUT"]) / "wyvern"
OUT.mkdir(parents=True, exist_ok=True)
limbs = {side: W.wing(f"Wing{'R' if side > 0 else 'L'}", None, (side * 1.83, 0.12, 9.79), W.axis(side), side, number="03" if side < 0 else "tri") for side in (1, -1)}
print("built s", round(time.time() - t0, 1), flush=True)
for name, c in W.CAGES.items():
    print("CAGE-SUMMARY", name, json.dumps(c), flush=True)
report = {}
for side, limb in limbs.items():
    ch = limb["chain"]
    report[ch.name] = {"joints": ch.report(limb["bearing"]), "poses": {k: {p: round(v, 2) for p, v in j["rolls"].items()} | {"limits": [round(j["lo"], 2), round(j["hi"], 2)], "mechanism": j["mechanism"]} for k, j in ch.joints.items()}}
(OUT / "wings_joints.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
print("JOINTS", json.dumps({k: v["poses"] for k, v in report.items()}), flush=True)
rig, cam, centre, radius = M.stage_field(8)
scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
sh = scene.display.shading
sh.light, sh.color_type, sh.show_cavity, sh.show_shadows, sh.cavity_type = "STUDIO", "MATERIAL", True, True, "BOTH"
for o in scene.objects:
    if o.get("stage"):
        o.hide_render = True
scene.render.film_transparent = True
scene.view_settings.view_transform, scene.view_settings.look, scene.view_settings.exposure = "Standard", "None", 1.2
lo, hi = M.bounds()
rig.location = (lo + hi) / 2
radius = (hi - lo).length / 2
for pose in ("spread", "mid", "stowed"):
    for limb in limbs.values():
        limb["chain"].pose(pose)
    for tag, az, el in (("front", 0, 4), ("q", 35, 10), ("rear", 180, 6), ("side", 90, 4), ("top", 0, 80)):
        M.shot(rig, cam, radius, az, el, OUT / f"wings_{pose}_{tag}.png", (1000, 760), margin=0.62, lens=85.0)
print("total s", round(time.time() - t0, 1))
