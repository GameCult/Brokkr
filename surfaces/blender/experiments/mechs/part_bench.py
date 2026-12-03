"""Builds components alone and renders each from its concept inset's side.
MECH_PARTS: comma-separated names from <MECH_SET>_parts.PARTS (default all); MECH_SET: the mech (default seraph).
Writes MECH_OUT/<mech>/parts/<name>.png, 800 px, for compare.py's components sheet, and for a part in the set's
MASKS, <name>_mask.png: its scored objects' outline at the same camera, for compare.py's match score.
A part in the set's SOLVED ({part: (component of the assembled build, crop of concepts.json "components")}) is benched
where that component stands in the build (<mech>_frames.json) and seen by the solved hero camera
(<mech>_cameras.json; both from the mech's own script, MECH_SKELETON_ONLY is enough), the frame being its crop of the
sheet: a pixel of the render is that pixel of the crop. Its built edges at that camera go to <name>_edges.json
(mechlib.built_edges, sheet pixels).
MECH_CAGE_WIRE: for each free-cage shell of a part (kit_shell with verts), <name>_wire_<shell>.png: that shell alone, as
built, under its cage (mechlib.cage_wire: cage edges dark, creased edges red, poles yellow), from the set's WIRE view.
MECH_MASK_ONLY: masks only. MECH_FOLDS: mechlib.shells_sound() on each part (folds and open edges stop the bench)."""
import importlib, json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
from mathutils import Matrix, Vector
import bpy

M.setup()
mech = os.environ.get("MECH_SET", "seraph")
lib = importlib.import_module(mech + "_parts")
out = Path(os.environ["MECH_OUT"]) / mech / "parts"
assert out.is_absolute()
out.mkdir(parents=True, exist_ok=True)
names = [n for n in os.environ.get("MECH_PARTS", "").split(",") if n] or list(lib.PARTS)
solved_parts, root = getattr(lib, "SOLVED", {}), out.parent
if solved_parts and (root / f"{mech}_cameras.json").exists():
    hero_cam = json.loads((root / f"{mech}_cameras.json").read_text(encoding="utf-8"))["hero"]
    frames = json.loads((root / f"{mech}_frames.json").read_text(encoding="utf-8"))
    crops = json.loads((Path(__file__).resolve().parent / "concepts.json").read_text(encoding="utf-8"))[mech]["components"]["crops"]
else:
    solved_parts = {}
for name in names:
    t0 = time.time()
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    M.FOLDED.clear()
    az, el, margin, pitch = lib.VIEWS[name]
    host = bpy.data.objects.new("Bench", None)
    bpy.context.scene.collection.objects.link(host)
    host.matrix_world = Matrix.Translation((0, 0, getattr(lib, "GROUND", {}).get(name, 5.0))) @ Matrix.Rotation(math.radians(pitch), 4, "X")
    view = {}
    if name in solved_parts:
        host.matrix_world = Matrix(frames[solved_parts[name][0]])
        view = {"solved": hero_cam, "box": crops[solved_parts[name][1]]}
    build = M.Build(name, host)
    lib.PARTS[name](build)
    build.done()
    M.update()
    rig, cam, centre, radius = M.stage_field(int(os.environ.get("MECH_SAMPLES", "32")))
    lens = getattr(lib, "LENS", {}).get(name, 85.0)
    if name in getattr(lib, "MASKS", {}):   # the scored outline: the armor the crop's mask traces, alone, at the same camera
        M.part_mask(rig, cam, radius, az, el, out / f"{name}_mask.png", (800, 800), lib.MASKS[name], margin=margin, lens=lens, **view)
    for tag, (az2, el2, margin2, lens2) in getattr(lib, "SECOND", {}).get(name, {}).items():   # a second scored view of the same part
        M.part_mask(rig, cam, radius, az2, el2, out / f"{tag}_mask.png", (800, 800), lib.MASKS[name], margin=margin2, lens=lens2)
        if not os.environ.get("MECH_MASK_ONLY"):
            M.shot(rig, cam, radius, az2, el2, out / f"{tag}.png", (800, 800), margin=margin2, lens=lens2)
    if not os.environ.get("MECH_MASK_ONLY"):
        M.shot(rig, cam, radius, az, el, out / f"{name}.png", (800, 800), margin=margin, lens=lens, **view)
    if view:
        (out / f"{name}_edges.json").write_text(json.dumps(M.built_edges(hero_cam)), encoding="utf-8")
    if os.environ.get("MECH_CAGE_WIRE"):
        shells = [o for o in bpy.data.objects if o.type == "MESH" and "verts" in json.loads(o.get("kit_shell", "{}")).get("sheet", {})]
        shown = [o for o in bpy.data.objects if o.type in ("MESH", "CURVE", "FONT") and not o.hide_render]
        for shell in shells:
            wires = M.cage_wire(shell)
            for o in shown:
                o.hide_render = o is not shell and not o.get("stage")
            waz, wel, wmargin = getattr(lib, "WIRE", {}).get(name, (az, el, margin))
            M.shot(rig, cam, radius, waz, wel, out / f"{name}_wire_{shell.name.split('.')[-1]}.png", (800, 800), margin=wmargin, lens=lens)
            for o in wires:
                bpy.data.objects.remove(o, do_unlink=True)
            for o in shown:
                o.hide_render = False
    lines = getattr(lib, "LINES", {}).get(name)
    if lines:                               # the flow lines the part carries, as built, in this view's pixels
        drawn = {line: [M.project(cam, {"p": host.matrix_world @ Vector(p)}, (800, 800))["p"] for p in points] for line, points in lines.items()}
        (out / f"{name}_lines.json").write_text(json.dumps(drawn), encoding="utf-8")
    if os.environ.get("MECH_FOLDS"):
        try:
            M.shells_sound()
        except SystemExit as stop:
            print("UNSOUND", name, stop)
    if name in getattr(lib, "FRAMES", {}):  # a second view, from underneath: the frame the plate stands on
        faz, fel, fmargin, hidden = lib.FRAMES[name]
        for other in hidden:
            bpy.data.objects[other].hide_render = True
        M.shot(rig, cam, radius, faz, fel, out / f"{name}_frame.png", (800, 800), margin=fmargin, lens=85.0)
    print("PART", name, "s", round(time.time() - t0, 1), "faces", sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH"))
