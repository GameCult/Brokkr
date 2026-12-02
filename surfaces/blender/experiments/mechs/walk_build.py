"""Builds a round-7 mech without its renders and saves it for the rig: blender ... walk_build.py -- <breaker|seraph>.
Writes $MECH_OUT/<name>_built.blend; scene["mech_body"] names the biped()'s objects (pelvis, waist, core, legs, arms)."""
import json, os, runpy, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bpy
import mechlib as M

name = sys.argv[sys.argv.index("--") + 1]
t0 = time.time()
M.field_views = lambda *a, **k: None
g = runpy.run_path(str(HERE / f"{name}.py"))
body = g["body"]


def names(v):
    if isinstance(v, dict):
        return {k: names(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [names(x) for x in v]
    return v.name if hasattr(v, "name") else v


for leg in body["legs"].values():       # removed objects (rams replaced) are not named
    leg["rams"] = [r for r in leg["rams"] if r is not None]
for arm in body["arms"].values():
    for k in ("cannon", "ram"):
        try:
            arm[k] = arm[k].name if arm[k] is not None and not isinstance(arm[k], list) else None
        except ReferenceError:
            arm[k] = None
bpy.context.scene["mech_body"] = json.dumps(names(body))
out = Path(os.environ["MECH_OUT"]) / f"{name}_built.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(out))
print("BUILT", name, out, round(time.time() - t0, 1), "s", len(bpy.data.objects), "objects")
