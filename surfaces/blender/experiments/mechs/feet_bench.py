"""Builds the feet library's feet alone on a shin stub and renders them. Environment:
FEET: comma-separated names of feet.FEET (default all). FEET_MODE: catalog (each foot planted, from its concept's
side, and its parameter variant), motion (each foot at heel strike, flat plant and toe-off, side by side), step
(FEET_STEP frames of one foot rolling through a step, to MECH_OUT/feet/step_<name>/f%04d.png). FEET_FAST: EEVEE
in place of Cycles. FEET_NOVAR: no variants. FEET_SAMPLES: Cycles samples (default 48). Writes MECH_OUT/feet/<name>.png, <name>_var.png,
<name>_motion.png and feet_report.json (the kit's joints report and the rams of every foot built)."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
from mathutils import Matrix, Vector
import bpy
import numpy as np

M.setup()
M.cache_kits()
import feet

OUT = Path(os.environ["MECH_OUT"]) / "feet"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)
MODE, FAST = os.environ.get("FEET_MODE", "catalog"), bool(os.environ.get("FEET_FAST"))
NAMES = [n for n in os.environ.get("FEET", "").split(",") if n] or list(feet.FEET)
SAMPLES = int(os.environ.get("FEET_SAMPLES", "48"))
POSES = {"heel strike": dict(pitch=-14.0, strike=14.0, splay=0.0, lean=-16.0), "flat plant": dict(pitch=0.0, splay=1.0, lean=0.0),
         "toe-off": dict(pitch=38.0, roll=38.0, splay=0.35, lean=30.0)}


def clear():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)


def stand(name, tag, y=0.0, pose=None, **params):
    """A foot of the library on a shin stub at y, posed, its lowest point on the ground. Returns the Foot."""
    entry = feet.FEET[name]
    w, l, d, pin = (params.get(k, v) for k, v in zip(("width", "length", "drop", "pin_r"), entry["dims"]))
    pose = dict(pose or POSES["flat plant"])
    shin_len = 1.0 * d + 0.12 * l
    shin = M.place("link", f"{tag}.Shin", mat="gunmetal", length=shin_len, width=min(0.3 * w, 1.0), depth=min(0.22 * w, 0.9), pin_r=pin)
    lean = pose.pop("lean", 0.0)
    shin.matrix_world = Matrix.Translation((0, y, 2.0 * d)) @ Matrix.Rotation(math.radians(-lean), 4, "X") @ Matrix.Rotation(math.pi, 4, "Y") @ Matrix.Translation((0, 0, -shin_len))
    M.update()
    t1 = time.time()
    foot = entry["fn"](tag, shin, "clevis", **params)
    print("BUILT", tag, round(time.time() - t1, 1), "s", flush=True)
    foot.level(pose.pop("pitch", 0.0))
    foot.done()
    foot.drive(**pose)
    M.update()
    shin.matrix_world = Matrix.Translation((0, 0, -lowest(foot))) @ shin.matrix_world
    M.update()
    return foot


def lowest(foot):
    """The least z of the foot's own vertices as it stands (a bounding box of a tilted part reaches below it)."""
    M.update()
    low = 1e9
    for obj in [foot.core] + list(foot.core.children_recursive):
        if obj.type == "MESH" and len(obj.data.vertices):
            co = np.empty(len(obj.data.vertices) * 3)
            obj.data.vertices.foreach_get("co", co)
            m = np.array(obj.matrix_world)
            low = min(low, float((co.reshape(-1, 3) @ m[2, :3] + m[2, 3]).min()))
    return low


def stage():
    rig, cam, centre, radius = M.stage(SAMPLES)
    scene = bpy.context.scene
    if FAST:
        scene.render.engine = "BLENDER_EEVEE"
        scene.eevee.taa_render_samples = 16
    return rig, cam, radius


report, t_all = {}, time.time()
for name in NAMES:
    entry, t0 = feet.FEET[name], time.time()
    az, el = entry["view"]
    if MODE == "catalog":
        for suffix, params in (("", {}), ("_var", entry["variant"])):
            if suffix and (not params or os.environ.get("FEET_NOVAR")):
                continue
            clear()
            foot = stand(name, name, **params)
            if not suffix:
                report[name] = dict(foot.report(), clashes=foot.check(), sheet=entry["sheet"], doc=" ".join(entry["fn"].__doc__.split()), variant=entry["variant"])
            rig, cam, radius = stage()
            M.shot(rig, cam, radius, az, el, OUT / f"{name}{suffix}.png", (900, 760), margin=0.7, lens=85.0)
    elif MODE == "motion":
        clear()
        gap = 1.55 * max(entry["dims"][0], entry["dims"][1])
        clashes = {}
        for k, (label, pose) in enumerate(POSES.items()):
            foot = stand(name, f"{name}{k}", y=(k - 1) * gap, pose=pose)
            clashes[label] = foot.check()
        report[name] = {"clashes": clashes}
        rig, cam, radius = stage()
        M.shot(rig, cam, radius, -68.0, 10.0, OUT / f"{name}_motion.png", (1800, 620), margin=0.4, lens=110.0)
    elif MODE == "step":
        clear()
        w, l, d, pin = entry["dims"]
        frames, out = int(os.environ.get("FEET_STEP", "48")), OUT / f"step_{name}"
        out.mkdir(parents=True, exist_ok=True)
        shin_len = 1.0 * d + 0.12 * l
        shin = M.place("link", "Step.Shin", mat="gunmetal", length=shin_len, width=min(0.3 * w, 1.0), depth=min(0.22 * w, 0.9), pin_r=pin)
        base = Matrix.Rotation(math.pi, 4, "Y") @ Matrix.Translation((0, 0, -shin_len))
        shin.matrix_world = Matrix.Translation((0, 0, 2.0 * d)) @ base
        M.update()
        foot = entry["fn"]("Step", shin, "clevis")
        foot.level(0.0)
        foot.done()
        anchor = foot.toes[0]["segs"][-1]
        foot.drive(splay=1.0)
        at = anchor.matrix_world.translation
        shin.matrix_world = Matrix.Translation((-at.x, 0.25 * l - at.y, -lowest(foot))) @ shin.matrix_world
        rig, cam, radius = stage()
        mix = lambda a, b, u: a + (b - a) * (u * u * (3 - 2 * u))
        log = []
        for k in range(frames):
            t = k / (frames - 1)
            if t < 0.18:        # heel strike rolling down to the plant
                u = t / 0.18
                pitch, strike, roll, splay, lean, lift = mix(-14, 0, u), mix(14, 0, u), 0.0, mix(0, 1, u), mix(-16, -8, u), 0.0
            elif t < 0.5:       # planted, the shin passing over
                u = (t - 0.18) / 0.32
                pitch, strike, roll, splay, lean, lift = 0.0, 0.0, 0.0, 1.0, mix(-8, 14, u), 0.0
            elif t < 0.82:      # the heel rises, the toes roll
                u = (t - 0.5) / 0.32
                pitch, strike, roll, splay, lean, lift = mix(0, 44, u), 0.0, mix(0, 44, u), mix(1, 0.3, u), mix(14, 36, u), 0.0
            else:               # the foot leaves the ground and the toes fall back
                u = (t - 0.82) / 0.18
                pitch, strike, roll, splay, lean, lift = mix(44, 26, u), 0.0, mix(44, 6, u), mix(0.3, 0.0, u), mix(36, 28, u), mix(0, 0.9 * d, u)
            shin.matrix_world = Matrix.Translation((0, 0, 3.0 * d)) @ Matrix.Rotation(math.radians(-lean), 4, "X") @ base
            M.update()
            foot.level(pitch)
            wrote = foot.drive(roll=roll, strike=strike, splay=splay)
            M.update()
            at = anchor.matrix_world.translation        # the talon's last pin stays where it is planted
            shin.matrix_world = Matrix.Translation((-at.x, 0.25 * l - at.y + (0.5 * lift if lift else 0.0), 0)) @ shin.matrix_world
            shin.matrix_world = Matrix.Translation((0, 0, lift - lowest(foot))) @ shin.matrix_world
            M.update()
            log.append({"frame": k, "pitch": round(pitch, 1), "roll": round(roll, 1), "strike": round(strike, 1), "splay": round(splay, 2),
                        "joints": {n: round(float(j["obj"]["kit_roll"]) - j["rest"], 1) for n, j in foot.joints.items()}})
            M.shot(rig, cam, radius * 1.3, -62.0, 11.0, out / f"f{k:04d}.png", (960, 600), margin=0.85, lens=95.0, lift=0.12)
        report[name] = {"frames": log}
    print("FOOT", name, MODE, "s", round(time.time() - t0, 1), flush=True)
(OUT / f"feet_report_{MODE}.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
print("DONE", MODE, len(NAMES), "feet", round(time.time() - t_all, 1), "s")
