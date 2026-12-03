"""RAPTOR: the hull's built edges at the side camera, read again from the saved build (MECH_OUT/raptor/raptor.blend)
without rendering. Runs inside Blender. Writes full_edges_side.json."""
import json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
M.setup()
import bpy
OUT = Path(os.environ["MECH_OUT"]) / "raptor"
bpy.ops.wm.open_mainfile(filepath=str(OUT / "raptor.blend"))
import raptor_form as RF
import raptor_body as RB
cams = RF.cameras()
side = dict(cams["side"], **{k: cams["side_solved"][k] for k in ("C", "R", "f", "c", "distance", "model", "rms")})
edges = M.built_edges(RB.near(side), keep=RB.hull)
(OUT / "full_edges_side.json").write_text(json.dumps(edges), encoding="utf-8")
print("EDGES side", len(edges))
