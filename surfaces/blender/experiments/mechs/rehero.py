"""Render one more view of a saved mech .blend: MECH_NAME, MECH_VIEW="az,el,w,h,margin,lens,suffix"."""
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy
import mechlib as M
name = os.environ["MECH_NAME"]
out = Path(os.environ["MECH_OUT"]) / name
bpy.ops.wm.open_mainfile(filepath=str(out / f"{name}.blend"))
M.gpu(bpy.context.scene)
lo, hi = M.bounds()
radius = (hi - lo).length / 2
for view in os.environ["MECH_VIEW"].split(";"):
    az, el, w, h, margin, lens, suffix = view.split(",")
    M.shot(bpy.data.objects["Rig"], bpy.data.objects["Cam"], radius, float(az), float(el), out / f"{name}_{suffix}.png", (int(w), int(h)), margin=float(margin), lens=float(lens))
