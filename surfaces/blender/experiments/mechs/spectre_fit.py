"""SPECTRE's plates fitted to their traced edges by brokkr_reference.fit_shell (docs/reference.md). Runs inside
Blender; writes spectre_fits.json beside this file, which spectre_cages reads: the build never fits.

For each plate of spectre_skel.TRACES: the cage as blocked (spectre_cages, BLOCKED) is built as a shell where the
build stands it (hull plates at the hero's pitch; the thigh's leaf on the right leg's kit link, in the pose the hero
and the side view share), the views' cameras are stood by brokkr_reference.solve_camera from spectre_skel's marks,
and fit_shell is asked for the sheet whose traced runs lie on the traces. A hull trace from a view drawn at another
pitch is seen through that view's camera carried round the waist with the hull (Cam.<view>.hull), which draws the
same picture. A fit the action refuses is recorded with its refusal and the blocking stands. Plates are fitted in
order, the roof first: the cheek's lip follows the roof's edge as fitted.

Prints a FIT line a trace (unexplained_px, worst_px) and a POINT line a moved vertex (moved_m, m_per_px,
prior_share: under 0.2 the traces decide the point's depth, over it the blocking does)."""
import json, math, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
M.setup()
M.cache_kits()
import addon_utils
if addon_utils.enable("brokkr_reference", default_set=True) is None:
    raise SystemExit("brokkr_reference could not be enabled")
import splayleg as SL
import spectre_cages as CG
import spectre_parts as SP
import spectre_skel as SS
from mathutils import Matrix, Vector
import bpy

T = Matrix.Translation
L = SS.LAYOUT
REST = "hero"
ONLY = [n for n in os.environ.get("SPECTRE_FIT", "").split(",") if n]
TOL = float(os.environ.get("SPECTRE_FIT_TOL", 5.2))
# The prior. At the action's default (0.1 of the sheet's diagonal a pixel) a 6 m hull plate's vertex slides 0.6 m along
# its own run for a pixel of miss, and hand traces of a kinked edge slid the roof's edge vertices 0.65 m, one across
# the mirror plane. 0.02 holds a vertex to 0.12 m a pixel on the hull and 0.05 m on a leg plate.
SHARE = float(os.environ.get("SPECTRE_FIT_SHARE", 0.02))
SHARES = {"pod_prow": 0.1}     # the pod's runs are single cage edges, which cannot slide: the action's default. At 0.02 its rear rim was refused, 7.1 px unexplained


def hull_frame(view):
    return T(L["waist"]) @ Matrix.Rotation(math.radians(-SS.PITCH[view]), 4, "X") @ T(-Vector(L["waist"]))


def result():
    return json.loads(getattr(bpy.context.window_manager, M.KB.RESULT))


fmt = lambda pts, n: "; ".join(f"{k}=" + ",".join(f"{c:.6g}" for c in v) for k, v in pts.items())  # noqa: E731
for view, marks in SS.MARKS.items():
    marks = {k: v for k, v in marks.items() if not k.startswith("muzzle")}
    world = {k: v for k, v in SS.points(view).items() if k in marks}
    bpy.ops.brokkr_reference.solve_camera(world=fmt(world, 3), pixels=fmt(marks, 2), box=",".join(str(v) for v in SS.BOXES[view]), model="upright" if view == "hero" else "square",
                                          lens={"hero": SS.HERO_LENS, "side": SS.ELEVATION_LENS}.get(view, 0.0), camera_name=f"Cam.{view}", width=1000)
    r = result()
    print(f"CAMERA {view}: rms {r['rms']:.2f} px, lens {r['lens']:.0f} mm, by the action", flush=True)
    cam = bpy.data.objects[f"Cam.{view}"]
    twin = bpy.data.objects.new(f"Cam.{view}.hull", cam.data)
    bpy.context.scene.collection.objects.link(twin)
    twin.matrix_world = hull_frame(REST) @ hull_frame(view).inverted() @ cam.matrix_world
M.update()

body = SL.build({"hip": L["hip"], "dims": SS.DIMS, "pin_r": 0.09, "cross": 0.56, "widths": {"thigh": (0.62, 0.6), "shin": (0.52, 0.36), "cannon": (0.44, 0.42)},
                 "axle": {"r": 0.24, "block": 0.7, "hub": 0.4}, "pose": SS.POSES[REST]})
right = body["legs"]["R"]
WHERE = {"roof": (None, hull_frame(REST), True), "cheek": (None, hull_frame(REST), True), "pod_prow": (None, hull_frame(REST), True),
         "thigh": (right["thigh"], SP.MIRX, False), "shank": (right["cannon"], SP.MIRX, False)}
fits = json.loads(CG.FITS.read_text(encoding="utf-8")) if CG.FITS.exists() else {}
for name, traces in SS.TRACES.items():
    if ONLY and name not in ONLY:
        continue
    CG.BLOCKED.add(name)
    host, to_host, on_hull = WHERE[name]
    shell = SP.cage(f"Fit.{name}", name, host, to_host, thickness=0.08)
    M.update()
    runs = CG.RUNS[name]
    ask = []
    for t in traces:
        line = t["line"]
        ask.append({"camera": f"Cam.{t['view']}" + (".hull" if on_hull else ""), "box": SS.BOXES[t["view"]], "run": {"verts": runs[t["run"]]}, "side": t["side"], "line": line})
    entry = {"traces": [dict(run=t["run"], view=t["view"], side=t["side"]) for t in traces], "tol": TOL, "share": SHARES.get(name, SHARE)}
    try:
        bpy.ops.brokkr_reference.fit_shell(object_name=shell.name, traces=json.dumps(ask), tol=TOL, share=SHARES.get(name, SHARE))
        r = result()
        entry.update(verts=r["sheet"]["verts"], seconds=r.get("seconds"), points=r["points"])
        for t, got in zip(entry["traces"], r["traces"]):
            t.update(unexplained_px=got["unexplained_px"], worst_px=got["worst_px"])
            print(f"FIT {name} {t['run']} in the {t['view']} view (side {t['side']}): unexplained {got['unexplained_px']:.2f} px, worst {got['worst_px']:.2f} px", flush=True)
        for p in r["points"]:
            print(f"POINT {name} vertex {p['vertex']}: moved {p['moved_m']:.3f} m, {p['m_per_px']:.4f} m per px, prior share {p['prior_share']:.3f}" + ("" if p["prior_share"] < 0.2 else "  (the blocking holds its depth)"), flush=True)
        if "FINISHED" not in bpy.ops.brokkr_kitbash.shell(object_name=shell.name, sheet=json.dumps(r["sheet"]), thickness=0.08, levels=2):
            raise SystemExit(f"the fitted sheet of {name} was refused by brokkr_kitbash.shell")
    except RuntimeError as error:
        entry.pop("verts", None)
        entry["refused"] = str(error).strip().splitlines()[-1][:600]
        print(f"FIT {name} REFUSED: {entry['refused']}", flush=True)
    fits[name] = entry
    CG.FITS.write_text(json.dumps(fits, indent=1), encoding="utf-8")
    CG.BLOCKED.discard(name)
print("fits written:", {k: ("refused" if v.get("refused") else "fitted") for k, v in fits.items()})
