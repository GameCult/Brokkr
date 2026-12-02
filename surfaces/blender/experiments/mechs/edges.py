"""The built edges of a saved build at the cameras solved for it: for scoring an earlier round the way this one is.
Runs in Blender: blender --background <build>.blend --python edges.py -- <mech> <its _skeleton.json> <out dir>
Writes <out dir>/<mech>_cameras.json and <mech>_edges_hero.json (mechlib.built_edges at camsolve.views)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import camsolve
import mechlib as M

mech, skeleton, out = sys.argv[sys.argv.index("--") + 1:]
out = Path(out)
assert out.is_absolute()
out.mkdir(parents=True, exist_ok=True)
cams = camsolve.views(mech, json.loads(Path(skeleton).read_text(encoding="utf-8"))["world"])
(out / f"{mech}_cameras.json").write_text(json.dumps(cams, indent=1), encoding="utf-8")
print("\n".join(camsolve.report("hero", cams["hero"])))
edges = M.built_edges(cams["hero"])
(out / f"{mech}_edges_hero.json").write_text(json.dumps(edges), encoding="utf-8")
print("EDGES", len(edges))
