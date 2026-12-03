"""Render a saved mech .blend at a solved camera with the paint it was saved with, then with paint.apply():
the proof renders for paint.py.

blender --background --python paint_render.py -- <mech.blend> <cameras.json> <stem> <preset> [width] [samples] [crops]
  cameras.json   camsolve cameras, {"hero": ...}, at the build's scale
  crops          JSON, {tag: [x0, y0, x1, y1]} in the concept sheet's pixels: extra renders of the hero view cropped
Writes, under MECH_OUT: <stem>_old.png, <stem>_new.png, <stem>_new_<tag>.png (and <stem>_old_<tag>.png with
PAINT_OLD_CROPS set). PAINT_ONLY=new skips the old paint. A .blend without a stage gets mechlib.stage_field().
PAINT_VARIANTS=seraph,breaker,... instead renders the first crop once per preset, <stem>_variant_<preset>.png: the
presets' catalog (paint_sheets.py lays them out).
"""
import json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy
import mechlib as M
import paint

args = sys.argv[sys.argv.index("--") + 1:]
blend, cams_path, stem, preset = args[:4]
width = int(args[4]) if len(args) > 4 else 1100
samples = int(args[5]) if len(args) > 5 else 64
crops = json.loads(args[6]) if len(args) > 6 else {}
OUT = Path(os.environ["MECH_OUT"])
assert OUT.is_absolute()
bpy.ops.wm.open_mainfile(filepath=blend)
scene = bpy.context.scene
M.MATS.update({m.name: m for m in bpy.data.materials})
if "Rig" in bpy.data.objects and scene.camera:
    rig, cam = bpy.data.objects["Rig"], scene.camera
    M.gpu(scene)
else:
    if "mud" not in M.MATS:
        M.mud_ground()
    rig, cam, _, _ = M.stage_field(samples)
scene.cycles.samples, scene.cycles.use_denoising = samples, True
hero = json.loads(Path(cams_path).read_text(encoding="utf-8"))["hero"]
only = os.environ.get("PAINT_ONLY")


def shots(tag):
    M.shot(rig, cam, 0, 0, 0, OUT / f"{stem}_{tag}.png", (width, width), solved=hero)
    if tag == "new" or os.environ.get("PAINT_OLD_CROPS"):
        for name, box in crops.items():
            M.shot(rig, cam, 0, 0, 0, OUT / f"{stem}_{tag}_{name}.png", (min(width, 900), 0), solved=hero, box=box)


if os.environ.get("PAINT_VARIANTS"):
    name, box = next(iter(crops.items()))
    for p in os.environ["PAINT_VARIANTS"].split(","):
        paint.apply(p)
        M.shot(rig, cam, 0, 0, 0, OUT / f"{stem}_variant_{p}.png", (width, 0), solved=hero, box=box)
    raise SystemExit(0)
if only != "new":
    shots("old")
overrides = json.loads(os.environ.get("PAINT_OVERRIDES", "{}"))
print("PAINTED", {k: v.name for k, v in paint.apply(preset, **overrides).items()}, flush=True)
shots("new")
