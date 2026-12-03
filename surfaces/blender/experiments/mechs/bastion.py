"""BASTION (sheet 36, images/36.webp), second pass: a quadruped, a broad low angular carapace on four heavy legs, a
ballistic turret.

Mass first, and hard: the hull is a set of hard plates, each a faceted solid authored by its faces (bastion_form,
bastion_body), looked at as mass against the sheet's five views at their solved cameras (bastion_cameras.json, by
bastion_cams.py) before any detail; then the detail plating, the legs, the rest (bastion_build). The legs are
quadruped.build's kit skeleton, a joint record an axis; the turret's yaw and the gun's pitch are two more.

BASTION_STAGE stops early: volume (the hull's mass alone), legs (mass and legs), full (default). MECH_QUICK renders
by Workbench. Writes under MECH_OUT/bastion/: <stage>_<view>.png for hero, front, side, rear, top (the kept cameras,
the sheet's own pixels; alpha is the silhouette), <stage>_turn_*.png, close_*.png, bastion.blend."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import massing as MS
import bastion_form as BF
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
M.cache_kits()
STAGES = ("volume", "legs", "full")
STAGE = os.environ.get("BASTION_STAGE", "full")
AT = STAGES.index(STAGE)
QUICK = bool(os.environ.get("MECH_QUICK"))
OUT = Path(os.environ["MECH_OUT"]) / "bastion"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)
KEPT = BF.cameras()
CAMS, STAND = KEPT["cameras"], KEPT["stand"]

import bastion_build
if os.environ.get("MECH_LINEUP"):          # the lineup's standing pose: at the sheet's marks the soles stand off the ground (rear 6.3 cm, front 0.2 cm; the rear gap closes at 6.6 cm of ankle), so each ankle is lowered by its gap; the feet keep their height
    SOLE_GAP = {"fl": 0.0018, "fr": 0.0018, "rl": 0.066, "rr": 0.066}
    STAND = {k: list(v) for k, v in STAND.items()}
    for _t, _gap in SOLE_GAP.items():
        STAND[f"drop_{_t}"] = [STAND[f"ankle_{_t}"][2]]
        STAND[f"ankle_{_t}"][2] -= _gap
bastion_build.run(AT, STAND)
M.update()
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "LOW", round(lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "LENGTH", round(hi.y - lo.y, 2), "stage", STAGE, "build s", round(time.time() - t0, 1), flush=True)

if os.environ.get("MECH_LINEUP"):          # the lineup card (lineup.py): the sheet's standing pose
    import lineup
    import quadruped
    lineup.run("Bastion", "assault", {t: lineup.named(f"Foot.{t}") for t in quadruped.LEGS}, lineup.named("Foot.fl"), roots=[], preset=os.environ.get("BASTION_PAINT", "paladin"), fit_card=True)
    sys.exit(0)
rig, cam, centre, radius = M.stage_field(8 if QUICK else int(os.environ.get("MECH_SAMPLES", 48)))
if not QUICK:
    import paint
    # a slit of upright panes seen level mirrors the horizon, the brightest band of MechGlass's sky: at the preset's Sky
    # 2.2 the visor rendered pale grey in the cockpit close-up, so the sky is painted weaker on this glass
    paint.apply(os.environ.get("BASTION_PAINT", "paladin"), glass={"sky": 0.4})
WIDTH = {"hero": 1536, "front": 711, "side": 855, "rear": 795, "top": 711}       # three times the sheet's pixels; the hero one and a half
VIEWS = [v for v in os.environ.get("BASTION_VIEWS", "hero,front,side,rear,top").split(",") if v and v != "none"]
if AT >= 2 and VIEWS and not os.environ.get("BASTION_NO_EDGES"):
    armour = lambda name: name.startswith(("Hull.", "Cooling.hood", "Cooling.frame", "Thigh.guard", "Thigh.shroud", "Shin.guard", "Turret.housing")) and ".fit." not in name and ".mark." not in name   # noqa: E731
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
ONLY = [c for c in os.environ.get("BASTION_CLOSE", "").split(",") if c]
if not QUICK and not os.environ.get("BASTION_NO_TURNS"):
    for az in (() if ONLY else (35, 145, 215)):
        M.shot(rig, cam, radius, az, 8.0, OUT / f"{STAGE}_turn_{az:03d}.png", (1200, 900), margin=0.8, lens=85.0)
    if STAGE == "full":
        CLOSE = {"cockpit": ((0, 6.0, 5.1), 2.6, 18, -2), "magazine": ((-5.0, -0.2, 6.2), 2.3, 72, 4), "turret": ((0, 1.2, 8.6), 3.6, 35, 10), "interceptor": ((-3.55, 4.0, 7.0), 1.2, 40, 12),
                 "rear_leg": ((-4.7, -5.7, 2.9), 3.8, 98, 4), "cooling": ((0, -6.6, 6.2), 3.6, 180, 6), "front_leg": ((-4.4, 5.0, 2.4), 3.2, 55, 4), "foot": ((-4.3, 5.4, 0.5), 1.9, 40, 14),
                 "hull": ((-1.5, 2.5, 6.2), 6.2, 42, 12), "cooling_flank": ((-3.6, -6.2, 6.2), 3.0, 120, 6)}
        for name, (target, span, az, el) in CLOSE.items():
            if ONLY and name not in ONLY:
                continue
            M.closeup(rig, cam, target, span, az, el, OUT / f"close_{name}.png", size=(640, 640))
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "bastion.blend"))
print("total s", round(time.time() - t0, 1))
