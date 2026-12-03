"""RAPTOR: the operator's concept sheet (images/38.webp), its second hero (images/43.webp) and its design prompt,
built mass first. Second pass (ruling concept-divergence-may-be-deliberate).

The character is the body's side profile: one long curve from the nose's low tip up the canopy, over the back and
along the raised equipment spine to the tail. raptor_trace.py takes it off the sheet's SIDE view; raptor_form.py makes
it a mass (sidehull.py) and lays the hull's plates on it as free cages; raptor_body.py builds; the legs are
digitigrade.py's kit chain (hip, knee, hock, ankle), re-posed for each view (the sheet's views are not one pose);
balance.py reads the centre of mass against the feet in the standing pose.

RAPTOR_STAGE stops the build early: volume (the solid masses alone), plates, full (default). MECH_QUICK renders by
Workbench. RAPTOR_VIEWS names the views to render (side,front,rear,hero,balance,v43); RAPTOR_NO_DETAIL, _NO_EDGES and
_NO_PARTS skip the detail pass, the built edges and the components' photographs. Writes under MECH_OUT/raptor/:
<stage>_<view>.png (each at its camera, the sheet's own pixels), <stage>_sil_<view>.png, <stage>_profile.png,
<stage>_edges_side.json, <stage>_turn_*.png, part_<name>.png, raptor_skeleton.json, raptor_joints.json (the kit's
joints reports), raptor_cages.json (the free cages' counts) and raptor_balance.json (balance.report, standing)."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
M.setup()
M.cache_kits()
import raptor_form as RF
import raptor_body as RB
import digitigrade as DG
import massing as MS
import camsolve
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
STAGES = ("volume", "plates", "full")
STAGE = os.environ.get("RAPTOR_STAGE", "full")
AT = STAGES.index(STAGE)
QUICK = bool(os.environ.get("MECH_QUICK"))
OUT = Path(os.environ["MECH_OUT"]) / "raptor"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)
P = "khaki"

# --- the body: mass first -----------------------------------------------------------------------------------------------
mass = RB.torso_mass(P) if AT < 1 else RB.torso_mass(RB.CORE, core=True)
limbs = RB.leg_masses(P if AT < 2 else RB.CORE)
body = None
if AT >= 1:
    torso = RB.hull_plates()
    if AT >= 2 and not os.environ.get("RAPTOR_NO_DETAIL"):
        RB.detail()
        print("detail s", round(time.time() - t0, 1), flush=True)
    print("FROZEN", RB.freeze(torso), "hull plates; s", round(time.time() - t0, 1), flush=True)
    (OUT / "raptor_cages.json").write_text(json.dumps(RB.CAGES, indent=1), encoding="utf-8")
if AT >= 2:
    body = RB.full(limbs)
    (OUT / "raptor_joints.json").write_text(json.dumps(RB.JOINTS, indent=1), encoding="utf-8")
    (OUT / "raptor_cages.json").write_text(json.dumps(RB.CAGES, indent=1), encoding="utf-8")
    for root, rep in RB.JOINTS.items():
        for j in rep.get("joints", []):
            print(f"JOINT {root}: {j.get('part')} {j.get('mechanism')} {j.get('kind')} value {j.get('value'):.1f} limits {j.get('limits')}", flush=True)
if RB.CAGES:
    hull = [v for k, v in RB.CAGES.items() if k.startswith("Torso.")]
    print(f"CAGES: {len(RB.CAGES)} free cages; hull {len(hull)} cages, {sum(v['verts'] for v in hull)} vertices, crease share {sum(v['creased'] for v in hull) / sum(v['edges'] for v in hull):.3f}; "
          f"all {sum(v['creased'] for v in RB.CAGES.values()) / sum(v['edges'] for v in RB.CAGES.values()):.3f}", flush=True)
M.update()
M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal", "olive": "khaki"})
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "LOW", round(lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "LENGTH", round(hi.y - lo.y, 2), "stage", STAGE, "build s", round(time.time() - t0, 1), flush=True)
M.tops()

# --- the cameras, the views, the edges --------------------------------------------------------------------------------
cams = RF.cameras()
view = RF.SK["views"]["hero"]
world = RF.joints("hero")
names = [k for k in view["joints"] if k in world]
res = camsolve.project(cams["hero"], [world[k] for k in names]) - [view["joints"][k] for k in names]
rms = float((res ** 2).sum(1).mean() ** 0.5)
report = {"hero": {"rms": rms, "model": cams["hero"].get("model"), "projected": {k: [float(c) for c in camsolve.project(cams["hero"], [world[k]])[0]] for k in names}}}
side_world = RF.joints("side")
report["side"] = {"projected": {k: [float(c) for c in RF.SIDE.px(side_world[k][1:])] for k in side_world if k.split("_")[0] in DG.CHAIN}}
print(f"CAMERA hero ({cams['hero'].get('model')}): {len(names)} marks, rms {rms:.1f} px", flush=True)
if body is not None:
    built = DG.joint_points(body)
    miss = max((Vector(built[k]) - Vector(side_world[k])).length for k in built)
    print(f"SKELETON: the kit chain's joints stand within {miss:.3f} m of digitigrade.world at the side pose", flush=True)
    report["kit_miss_m"] = miss
(OUT / "raptor_skeleton.json").write_text(json.dumps({"world": {p: {k: list(v) for k, v in RF.joints(p).items()} for p in RF.POSES}, "views": report}, indent=1), encoding="utf-8")
if not QUICK:
    import paint
    paint.apply("breaker")
rig, cam, centre, radius = M.stage_field(8 if QUICK else int(os.environ.get("MECH_SAMPLES", 48)))
scene = bpy.context.scene


def pose(tag):
    if body is not None:
        DG.pose(body, RF.POSES[RF.VIEW_POSE.get(tag, "side")])
        if tag == "balance":
            import balance
            parts = [o for o in scene.objects if o.type == "MESH" and not o.get("stage") and not o.hide_render]
            rep = balance.report(parts, [o for o in parts if o.name.startswith("Foot")])
            (OUT / "raptor_balance.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
            print("BALANCE", json.dumps({k: v for k, v in rep.items() if k not in ("groups", "support", "sole")}), flush=True)
            for g in rep["groups"]:
                print("  MASS", g, flush=True)
        lo, _ = M.bounds([o for o in scene.objects if o.type == "MESH" and not o.get("stage")])
        print(f"POSE {tag}: {RF.VIEW_POSE.get(tag, 'side')}; lowest point {lo.z:.3f}", flush=True)


WIDTH = {"hero": 1050 if QUICK else 1600, "side": 1024, "front": 800, "rear": 800, "balance": 1024}
cams["balance"] = cams["side"]
VIEWS = [v for v in os.environ.get("RAPTOR_VIEWS", "side,front,rear,hero,balance,v43").split(",") if v]
HULL_BOX = [176, 650, 432, 765]
for tag in VIEWS:
    pose(tag)
    if tag == "v43":                      # image 43's view, set by eye: from ahead of the right side (its lasers' lenses show), a low eye, a short lens
        cam.data.clip_start = 0.1
        M.shot(rig, cam, radius, -62.0, 0.0, OUT / f"{STAGE}_v43.png", (900, 900) if QUICK else (1400, 1400), margin=0.92, lens=35.0, eye=1.5)
        continue
    cam.data.clip_start = max(0.1, cams[tag]["distance"] - 40.0)
    box = cams[tag]["box"]
    M.silhouette(rig, cam, radius, 0, 0, OUT / f"{STAGE}_sil_{tag}.png", (4 * (box[2] - box[0]), 0), solved=cams[tag])
    if QUICK:
        M.preview(rig, cam, cams[tag], OUT / f"{STAGE}_{tag}.png", WIDTH[tag])
    else:
        M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_{tag}.png", (WIDTH[tag], WIDTH[tag]), solved=cams[tag])
    if tag == "side":
        if QUICK:
            M.preview(rig, cam, cams["side"], OUT / f"{STAGE}_profile.png", 1536, HULL_BOX)
        else:
            M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_profile.png", (1536, 1536), solved=cams["side"], box=HULL_BOX)
        if AT >= 1 and not os.environ.get("RAPTOR_NO_EDGES"):
            (OUT / f"{STAGE}_edges_side.json").write_text(json.dumps(M.built_edges(cams["side"], keep=RB.hull)), encoding="utf-8")
            print("edges s", round(time.time() - t0, 1), flush=True)
pose("side")
cam.data.clip_start = 0.1
if STAGE == "full" and not os.environ.get("RAPTOR_NO_PARTS"):
    for name, (target, spanned, az, el) in RB.COMPONENTS.items():
        M.closeup(rig, cam, Vector(target), spanned, az, el, OUT / f"part_{name}.png", size=(600, 600) if QUICK else (760, 760))
for az in ((35,) if QUICK or STAGE != "full" else (35, 145, 215, 325)):
    M.shot(rig, cam, radius, az, 6.0, OUT / f"{STAGE}_turn_{az:03d}.png", (700, 700) if QUICK else (1100, 1100), margin=0.8, lens=85.0)
if STAGE == "full" and not QUICK:
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "raptor.blend"))
print("total s", round(time.time() - t0, 1))
