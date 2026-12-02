"""Builds each registered weapon alone on its hardpoint socket and renders it for the catalog.
WPN_OUT (absolute): renders go to WPN_OUT/parts/. WPN_NAMES: comma-separated weapon names (default all).
WPN_MODE (add `index` to build and record without rendering): `default` (size M), `sweeps` (each sweep of the registry at size M), `sizes` (S, M and L side by side at
one scale, each on its socket), or several joined by commas (default all three).
WPN_ENGINE: `eevee` (default, for iterating) or `cycles` (WPN_SAMPLES, default 48). WPN_PX: the render's edge.
Writes WPN_OUT/parts/<name>.png, <name>__<i>.png per sweep, <name>__sizes.png, and WPN_OUT/parts/index.json
(per weapon: family, hardpoint type, concept, sheet, crop, sweep labels, faces, mount and muzzle frames)."""
import importlib, json, math, os, sys, time, traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import hardpoint as H
from mathutils import Matrix, Vector
import bpy

FAMILIES = ("weapons_ballistic", "weapons_rotary", "weapons_missile", "weapons_energy", "weapons_sensor", "weapons_forearm")
M.setup()
for family in FAMILIES:
    importlib.import_module(family)
out = Path(os.environ["WPN_OUT"]) / "parts"
assert out.is_absolute()
out.mkdir(parents=True, exist_ok=True)
names = [n for n in os.environ.get("WPN_NAMES", "").split(",") if n] or list(H.REGISTRY)
modes = os.environ.get("WPN_MODE", "default,sweeps,sizes").split(",")
engine, px = os.environ.get("WPN_ENGINE", "eevee"), int(os.environ.get("WPN_PX", "640"))
index_path = out / "index.json"
RENDER = "index" not in modes  # WPN_MODE=index,default,sizes builds and records without rendering


def clear():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        if not mesh.users:
            bpy.data.meshes.remove(mesh)
    M.FOLDED.clear(), M.STRETCH.clear()


def build(name, size, params, at=(0, 0, 0)):
    """One weapon on a host at `at`, with the mech's socket on its mount frame."""
    host = bpy.data.objects.new(f"Bench.{size}", None)
    bpy.context.scene.collection.objects.link(host)
    host.matrix_world = Matrix.Translation(at)
    b = M.Build(f"{name}.{size}", host)
    H.REGISTRY[name]["fn"](b, size, **params)
    frames = dict(b.frames)
    b.done(bevel=0.012 * H.SIZES[size]["k"])
    s = M.Build(f"{name}.{size}.socket", host)
    H.socket(s, frames["mount"], size)
    s.done()
    return frames


def render(name, path, size_px, margin_scale=1.0):
    M.update()
    if M.FOLDED:
        M.shells_sound()
    if not RENDER:
        return
    rig, cam, centre, radius = M.stage(int(os.environ.get("WPN_SAMPLES", "48")))
    if engine != "cycles":
        bpy.context.scene.render.engine = "BLENDER_EEVEE"
    az, el, _ = H.REGISTRY[name]["view"]
    H.shot_fit(rig, cam, az, el, path, size_px)


failed = []
for name in names:
    entry = H.REGISTRY[name]
    record = {}
    record.update({"family": entry["family"], "hardpoint": entry["hardpoint"], "concept": entry["concept"], "sheet": entry["sheet"], "crop": entry["crop"],
                   "sweeps": [label for label, _ in entry["sweeps"]], "doc": " ".join((entry["fn"].__doc__ or "").split())})
    jobs = []
    if "default" in modes:
        jobs.append((out / f"{name}.png", [("M", {}, 0.0)], (px, px)))
    if "sweeps" in modes:
        jobs += [(out / f"{name}__{i}.png", [("M", params, 0.0)], (px, px)) for i, (_, params) in enumerate(entry["sweeps"])]
    if "sizes" in modes:
        jobs.append((out / f"{name}__sizes.png", "sizes", (int(px * 1.8), px)))
    for path, variants, size_px in jobs:
        t0 = time.time()
        clear()
        try:
            if variants == "sizes":
                az = math.radians(entry["view"][0])
                right, cursor = Vector((-math.cos(az), -math.sin(az), 0.0)), 0.0     # the camera's right: the row runs across the frame, S on the left
                for size in ("S", "M", "L"):
                    build(name, size, {}, (0, 0, 3))
                    parts = [o for o in bpy.data.objects if o.type == "MESH" and o.parent and o.parent.name == f"Bench.{size}"]
                    lo, hi = M.bounds(parts)
                    spans = [right.dot(o.matrix_world @ Vector(c)) for o in parts for c in o.bound_box]
                    bpy.data.objects[f"Bench.{size}"].location += right * (cursor - min(spans))
                    cursor += (max(spans) - min(spans)) + 0.3
                    record.setdefault("extent", {})[size] = [round(v, 3) for v in (hi - lo)]
                    record.setdefault("socket_r", {})[size] = H.SIZES[size]["r"]
                render(name, path, size_px, 0.9)
            else:
                size, params, _ = variants[0]
                frames = build(name, size, params, (0, 0, 3))
                if not params:
                    record["mount"] = [round(v, 4) for v in frames["mount"].translation]
                    record["muzzle"] = [round(v, 4) for v in frames["muzzle"].translation] if "muzzle" in frames else None
                    record["faces"] = sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
                render(name, path, size_px)
            print("WEAPON", path.name, "s", round(time.time() - t0, 1), flush=True)
        except (Exception, SystemExit) as error:  # one weapon's failure is reported and the rest still render
            traceback.print_exc()
            failed.append(f"{path.name}: {error}")
            print("WEAPON-FAILED", path.name, error, flush=True)
    index = json.loads(index_path.read_text()) if index_path.exists() else {}   # read again at each write: the file is the record, not this run's memory of it
    index[name] = {**index.get(name, {}), **record}
    index_path.write_text(json.dumps({n: index[n] for n in H.REGISTRY if n in index}, indent=1))
print("BENCH done", len(names), "weapons;", len(failed), "failed", failed, flush=True)
