"""Render a saved build (.blend, as manticore.py saves it) at a solved camera, so a past pass can be seen through a
new pass's camera. Runs inside Blender:

    blender --background --python blend_view.py -- <file.blend> <cameras.json> <view> <out.png> [width]

The .blend keeps its stage, lights and paint; its own "Rig" and "Cam" stand where camsolve puts them
(mechlib.solved_view). <cameras.json> is a build's <mech>_cameras.json: {"views": {view: camera}}."""
import json
import sys
from pathlib import Path

argv = sys.argv[sys.argv.index("--") + 1:]
blend, cams, view, out = argv[:4]
width = int(argv[4]) if len(argv) > 4 else 1024
assert Path(out).is_absolute()
import bpy  # noqa: E402

bpy.ops.wm.open_mainfile(filepath=blend)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M  # noqa: E402

solved = json.loads(Path(cams).read_text(encoding="utf-8"))["views"][view]
rig, cam = bpy.data.objects["Rig"], bpy.data.objects["Cam"]
M.solved_view(rig, cam, solved, width)
scene = bpy.context.scene
scene.render.filepath = out
scene.render.image_settings.file_format = "PNG"
bpy.ops.render.render(write_still=True)
print("RENDERED", out, flush=True)
