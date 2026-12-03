"""BASTION (sheet 36, images/36.webp): a quadruped, a broad low tortoise hull on four heavy legs, a ballistic turret.

Mass first: the hull is one closed free cage fitted to the sheet's five views (hero, front, side, rear, plan) at their
solved cameras (bastion_cameras.json, by quadruped.cameras), then cut by its wells and split into plates. The legs are
quadruped.build's kit skeleton, a joint record an axis; the turret's yaw and the gun's pitch are two more.

BASTION_STAGE stops early: volume (the hull's mass alone), legs (mass and skeleton with its legs), recess, plates,
full (default). MECH_QUICK renders by Workbench. Writes under MECH_OUT/bastion/: <stage>_<view>.png for hero, front,
side, rear, top (the kept cameras, the sheet's own pixels; alpha is the silhouette), <stage>_turn_*.png."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import massing as MS
import bastion_form as BF
import bastion_body as BB
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
M.cache_kits()
STAGES = ("volume", "legs", "recess", "plates", "full")
STAGE = os.environ.get("BASTION_STAGE", "full")
AT = STAGES.index(STAGE)
QUICK = bool(os.environ.get("MECH_QUICK"))
OUT = Path(os.environ["MECH_OUT"]) / "bastion"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)
KEPT = BF.cameras()
CAMS, STAND = KEPT["cameras"], KEPT["stand"]

mass = BB.hull_mass("khaki")
sheet = BB.hull_cage()
print("CAGE Hull", json.dumps(MS.cage_stats(sheet)), flush=True)
print("CAGE Hull (brokkr_kitbash.shell)", json.dumps(MS.cage_report(sheet)), flush=True)
if AT >= 1:
    import bastion_build
    bastion_build.run(mass, AT, STAND)
M.update()
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "LOW", round(lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "LENGTH", round(hi.y - lo.y, 2), "stage", STAGE, "build s", round(time.time() - t0, 1), flush=True)

rig, cam, centre, radius = M.stage_field(8 if QUICK else int(os.environ.get("MECH_SAMPLES", 48)))
if not QUICK:
    import paint
    paint.apply(os.environ.get("BASTION_PAINT", "paladin"))
WIDTH = {"hero": 1536, "front": 711, "side": 855, "rear": 795, "top": 711}       # three times the sheet's pixels; the hero one and a half
VIEWS = os.environ.get("BASTION_VIEWS", "hero,front,side,rear,top").split(",")
if AT >= 3 and not os.environ.get("BASTION_NO_EDGES"):
    armour = lambda name: name.startswith(("Hull.", "Cooling.hood", "Thigh.guard", "Shin.guard", "Turret.housing")) and ".fit." not in name and ".mark." not in name   # noqa: E731
    for tag in ("hero", "side", "top"):
        (OUT / f"{STAGE}_edges_{tag}.json").write_text(json.dumps(M.built_edges(CAMS[tag], keep=armour)), encoding="utf-8")
    print("edges s", round(time.time() - t0, 1), flush=True)
for tag in VIEWS:
    if QUICK:
        M.preview(rig, cam, CAMS[tag], OUT / f"{STAGE}_{tag}.png", WIDTH[tag])
    else:
        M.preview(rig, cam, CAMS[tag], OUT / f"{STAGE}_sil_{tag}.png", WIDTH[tag])
        if tag == "hero":
            M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_{tag}.png", (WIDTH[tag], 0), solved=CAMS[tag])
        else:       # an elevation stands 600 m off, outside the field: the mech alone on a transparent film
            scene = bpy.context.scene
            hidden = [o for o in scene.objects if o.get("stage") and not o.hide_render]
            for o in hidden:
                o.hide_render = True
            keep = scene.render.film_transparent, scene.render.image_settings.color_mode
            scene.render.film_transparent, scene.render.image_settings.color_mode = True, "RGBA"
            M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_{tag}.png", (WIDTH[tag], 0), solved=CAMS[tag])
            scene.render.film_transparent, scene.render.image_settings.color_mode = keep
            for o in hidden:
                o.hide_render = False
if not QUICK and not os.environ.get("BASTION_NO_TURNS"):
    for az in (35, 145, 215):
        M.shot(rig, cam, radius, az, 8.0, OUT / f"{STAGE}_turn_{az:03d}.png", (1200, 900), margin=0.8, lens=85.0)
    if STAGE == "full":
        CLOSE = {"cockpit": ((0, 6.0, 5.1), 2.4, 18, -2), "magazine": ((-5.0, 0.0, 6.3), 2.3, 72, 4), "turret": ((0, 1.2, 8.6), 3.6, 35, 10), "interceptor": ((-1.5, 4.25, 7.6), 1.1, 28, 12),
                 "rear_leg": ((-4.7, -5.7, 2.7), 3.6, 98, 4), "cooling": ((0, -6.0, 6.2), 3.4, 180, 8), "front_leg": ((-4.4, 5.0, 2.2), 3.0, 55, 4), "foot": ((-4.3, 5.4, 0.5), 1.9, 40, 14)}
        for name, (target, span, az, el) in CLOSE.items():
            M.closeup(rig, cam, target, span, az, el, OUT / f"close_{name}.png", size=(640, 640))
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "bastion.blend"))
print("total s", round(time.time() - t0, 1))
