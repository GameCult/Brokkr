"""Renders the joint library: for each mechanism in joints.MECHS (hands included), one image with it posed at
both ends of its range and the middle (<name>_rom.png) and one at its concept-matched pose and view
(<name>_concept.png), under MECH_OUT/joints/. Writes report.json there: each ram's Fit as ramfit reported it and
its table over the range, the mesh clashes counted at every built pose, the notes, the parameters.
JOINTS: comma-separated names (default all). JOINT_QUICK=1: EEVEE, small, for iterating. MECH_SAMPLES: Cycles
samples for the final renders (default 48)."""
import inspect, json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy
from mathutils import Matrix
import mechlib as M
import jointlib as J
import joints
import hands  # noqa: F401  registers the hands

M.setup()
out = Path(os.environ["MECH_OUT"]) / "joints"
assert out.is_absolute()
out.mkdir(parents=True, exist_ok=True)
quick = bool(os.environ.get("JOINT_QUICK"))
names = [n for n in os.environ.get("JOINTS", "").split(",") if n] or list(joints.MECHS)
report_path = out / "report.json"
report = json.loads(report_path.read_text()) if report_path.exists() else {}


def clear():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for block in (bpy.data.meshes, bpy.data.cameras, bpy.data.lights, bpy.data.worlds):
        for item in list(block):
            if item.users == 0:
                block.remove(item)


def build(name, spec, angle, origin):
    rig = J.Rig(name, origin, spec["lo"], spec["hi"])
    spec["fn"](rig, angle)
    rig.done()
    return rig


def render(path, az, el, size, margin):
    low = M.bounds()[0].z      # stand the lot on the floor
    for obj in bpy.data.objects:
        if obj.parent is None:
            obj.matrix_world = Matrix.Translation((0, 0, 0.02 - low)) @ obj.matrix_world
    M.update()
    rig, cam, centre, radius = M.stage(int(os.environ.get("MECH_SAMPLES", "48")))
    scene = bpy.context.scene
    if quick:
        for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
            try:
                scene.render.engine = engine
                break
            except TypeError:
                pass
        size = tuple(v // 2 for v in size)
    M.shot(rig, cam, radius, az, el, path, size, margin=margin, lens=85.0)


def fit_record(entry):
    f = entry["fit"]
    return {"ok": entry["ok"], "why": f.why, "text": entry["text"], "twin": entry["twin"], "lo": entry["lo"], "hi": entry["hi"], "l_min": f.l_min, "l_max": f.l_max,
            "travel": f.travel, "barrel": f.barrel, "stroke": f.stroke, "spare": f.spare, "arm_min": f.arm_min, "clear_min": None if math.isinf(f.clear_min) else f.clear_min,
            "bore": f.ram.bore, "tail": f.ram.tail, "min_arm": f.ram.min_arm, "a": list(f.a), "b": list(f.b), "table": [[None if isinstance(v, float) and math.isinf(v) else v for v in row] for row in f.table]}


for name in names:
    spec, t0 = joints.MECHS[name], time.time()
    lo, hi = spec["lo"], spec["hi"]
    az, el = spec["rom"]
    right = (-math.cos(math.radians(az)), -math.sin(math.radians(az)))
    clear()
    poses, clashes, fits, notes, faces = [lo, (lo + hi) / 2, hi], {}, {}, [], 0
    for k, angle in enumerate(poses):
        s = (k - 1) * spec["spacing"]
        rig = build(f"{name}{k}", spec, angle, Matrix.Translation((right[0] * s, right[1] * s, 0)))
        clashes[f"{angle:g}"] = rig.clashes
        fits = {key: fit_record(entry) for key, entry in rig.fits.items()}
        notes.append(rig.notes)
        faces = sum(len(o.data.polygons) for o in rig.objects)
    render(out / f"{name}_rom.png", az, el, (1500, 800), 0.74)
    clear()
    angle, caz, cel = spec["concept"]
    rig = build(name, spec, angle, Matrix.Identity(4))
    clashes[f"concept {angle:g}"] = rig.clashes
    render(out / f"{name}_concept.png", caz, cel, (800, 800), 1.02)
    params = {k: v.default for k, v in inspect.signature(spec["fn"]).parameters.items() if v.default is not inspect.Parameter.empty}
    report[name] = {"family": spec["family"], "crop": spec["crop"], "sheet": spec["sheet"], "lo": lo, "hi": hi, "poses": poses, "concept_angle": angle, "doc": inspect.getdoc(spec["fn"]),
                    "params": {k: (list(v) if isinstance(v, tuple) else v) for k, v in params.items()}, "fits": fits, "clashes": clashes, "notes": notes, "faces": faces}
    report_path.write_text(json.dumps(report, indent=1))
    bad = sum(len(v) for v in clashes.values())
    print(f"JOINT {name}: {time.time() - t0:.1f}s, faces {faces}, rams {len(fits)} ({'all fit' if all(f['ok'] for f in fits.values()) else 'NOT FIT'}), mesh clashes {bad}", flush=True)
