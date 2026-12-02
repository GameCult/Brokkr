"""Builds components alone and renders each from its concept inset's side.
MECH_PARTS: comma-separated names from <MECH_SET>_parts.PARTS (default all); MECH_SET: the mech (default seraph).
Writes MECH_OUT/<mech>/parts/<name>.png, 800 px, for compare.py's components sheet; <name>_frame.png where the
library names a FRAMES view (the frame a plate stands on); <name>_var.png where it names VARIANTS (the same function
at other sizes: the catalog's parameter variant). Prints, a part, its shells' folded faces and open edges."""
import importlib, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
from mathutils import Matrix
import bpy

M.setup()
mech = os.environ.get("MECH_SET", "seraph")
lib = importlib.import_module(mech + "_parts")
out = Path(os.environ["MECH_OUT"]) / mech / "parts"
assert out.is_absolute()
out.mkdir(parents=True, exist_ok=True)
names = [n for n in os.environ.get("MECH_PARTS", "").split(",") if n] or list(lib.PARTS)
import json
(out / "catalog.json").write_text(json.dumps({n: {"module": lib.__name__, "function": f.__name__, "doc": (f.__doc__ or "").strip().split(". ")[0], "variant": getattr(lib, "VARIANTS", {}).get(n, {})}
                                              for n, f in lib.PARTS.items()}, indent=1), encoding="utf-8")
for name in names:
    for suffix, sizes in (("", {}), ("_var", getattr(lib, "VARIANTS", {}).get(name))):
        if sizes is None:
            continue
        t0 = time.time()
        for obj in list(bpy.data.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        M.FOLDED.clear()
        az, el, margin, pitch = lib.VIEWS[name]
        host = bpy.data.objects.new("Bench", None)
        bpy.context.scene.collection.objects.link(host)
        host.matrix_world = Matrix.Translation((0, 0, getattr(lib, "GROUND", {}).get(name, 5.0))) @ Matrix.Rotation(math.radians(pitch), 4, "X")
        build = M.Build(name, host)
        lib.PARTS[name](build, **sizes)
        build.done()
        M.update()
        try:
            M.shells_sound()
        except SystemExit as unsound:
            print("PART UNSOUND", name + suffix, unsound, flush=True)
        rig, cam, centre, radius = M.stage_field(int(os.environ.get("MECH_SAMPLES", "32")))
        M.shot(rig, cam, radius, az, el, out / f"{name}{suffix}.png", (800, 800), margin=margin, lens=85.0)
        if not suffix and name in getattr(lib, "FRAMES", {}):  # a second view, from underneath: the frame the plate stands on
            faz, fel, fmargin, hidden = lib.FRAMES[name]
            for other in hidden:
                bpy.data.objects[other].hide_render = True
            M.shot(rig, cam, radius, faz, fel, out / f"{name}_frame.png", (800, 800), margin=fmargin, lens=85.0)
        print("PART", name + suffix, "s", round(time.time() - t0, 1), "faces", sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH"), flush=True)
