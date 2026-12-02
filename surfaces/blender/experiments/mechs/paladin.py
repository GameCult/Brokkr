"""PALADIN: concept sheet images/27.webp, built on the method of Seraph's clean rebuild and the walker's: the
character line first, then mass as solids checked against the silhouettes, then plates.

The character line is the chest's belt (paladin_form.BELT): the knuckle where the glacis under the turret breaks to
the hull's upright band, a chevron in plan with the amber lamp at its stem, carried outboard by the pauldrons'
knuckles and repeated above by the turret's visor band.

PALADIN_STAGE: line (the hull, the turret and the pauldrons alone, plated: the belt and nothing else), volume (the
whole figure as solids, no plate), full (default). MECH_QUICK renders by Workbench. Writes under MECH_OUT/paladin/:
<stage>_<view>.png and <stage>_sil_<view>.png for the hero, rear and side views at the solved cameras
(paladin_cameras.json: the sheet's own pixels), <stage>_character.png (the hero camera cropped to the belt),
<stage>_edges_hero.json (mechlib.built_edges), <stage>_turn_*.png, component close-ups (full), paladin_report.json.

The skeleton is paladin_form.JOINTS: every part is built on those points, so the cameras are solved from them before
anything is built (python paladin_form.py solve). The legs and arms are not kit parts: the joints are drawn as the
sheet draws them (hip drums, the library's kneecap on its bisector ring, ankle discs, the library's waist slew
ring), but nothing here turns on a kit socket, and brokkr_kitbash's joint records have nothing to read."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import massing as MS
import paladin_form as PF
import paladin_body as PB
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
M.material("lamp_amber", (0.02, 0.02, 0.02), 0.0, 0.2, emission=((1.0, 0.5, 0.05), 12.0))
F, T = M.frame_at, Matrix.Translation
STAGES = ("line", "volume", "full")
STAGE = os.environ.get("PALADIN_STAGE", "full")
AT = STAGES.index(STAGE)
QUICK = bool(os.environ.get("MECH_QUICK"))
OUT = Path(os.environ["MECH_OUT"]) / "paladin"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)
FR = T(PF.WAIST)
PLATED = STAGE != "volume"

# --- the character line first: the hull, the turret, the pauldrons ------------------------------------------------------
torso = PB.torso_mass(FR)
turret = PB.turret_mass(FR)
pauldrons = {sx: PB.pauldron_mass(FR, sx) for sx in (-1, 1)}
slot = PB.visor_cut(FR)
PB.torso_plates(torso, plates=PLATED)
PB.turret_plates(turret, [slot], plates=PLATED)
for sx, pm in pauldrons.items():
    PB.pauldron_plates(pm, sx, plates=PLATED)
if PLATED:
    MS.carve(turret, [slot])
    PB.visor(FR)
    PB.hatch(FR)
print("line s", round(time.time() - t0, 1), flush=True)

if AT >= 1:
    import jointlib as J
    import joints
    import weapons_missile, weapons_rotary, weapons_sensor
    PB.mast(FR)
    PB.exchangers(FR)
    PB.abdomen(FR)
    for sx in (-1, 1):
        PB.shoulder(FR, sx)
        PB.upper_arm(sx)
        PB.hip(sx)
        PB.thigh(sx, plates=PLATED)
        PB.knee(sx)
        PB.shin(sx, plates=PLATED)
        PB.foot(sx)
    PB.pelvis()
    rig = J.Rig("Waist", T((0, PF.WAIST[1] - 0.1, PF.WAIST[2] - 0.35)), -50.0, 50.0)
    joints.slew_waist(rig, 0.0, r=0.8, torso=(1.3, 1.0, 0.3))
    rig.done()
    PB.forearm_left(plates=PLATED)
    PB.put("Gatling", PB.aim(PF.JOINTS["elbow_r"], PF.JOINTS["muzzle_r"]), weapons_rotary.paladin_gatling, size="M")
    PB.put("Battery", FR @ T((3.1, 0.45, 3.62)), weapons_missile.paladin_battery, size="M", cols=6, rows=4)
    PB.put("EW", FR @ T((-3.1, 0.25, 2.95)), weapons_sensor.paladin_ew_module, size="M", dome=False, optic=False)
    b = PB.put("EWLow", FR @ T((-3.1, 1.45, 2.55)))        # the EW inset's lower case, forward on the pauldron's roof
    b["khaki"].prism(T((0, -0.5, -0.3)) @ M.frame_at((0, 0, 0), (0, 1, 0), (0, 0, 1)), M.rect(1.35, 0.62, 0.1), 1.0, 0.05)
    b["gunmetal"].box(T((0, 0.5, -0.3)), (1.1, 0.04, 0.42))
    for x in (-0.36, 0.0, 0.36):
        b["glass"].box(T((x, 0.525, -0.3)), (0.26, 0.02, 0.26))
    b.done()
    print("volume s", round(time.time() - t0, 1), flush=True)

if AT >= 2:
    wy, wz = PF.WAIST[1], PF.WAIST[2]
    PB.mark("Mark07.band", "07", (1.15 + 1.8, wy + 1.47 + 2.4, wz + 1.5), (-0.61, -0.79, 0.0), 0.36)
    PB.mark("Mark07.pauldron", "07", (2.95, 6.0, wz + PF.PAULDRON_AT[2] + 0.55), (0, -1, 0), 0.42)
    PB.mark("Mark07.thigh", "07", (-1.85, 6.0, 4.9), (0, -1, 0), 0.42)
    PB.mark("Mark7.band", "7", (-1.15 - 1.8, wy + 1.47 + 2.4, wz + 1.5), (0.61, -0.79, 0.0), 0.34)
    PB.triangle("Tri.thigh", (1.85, 6.0, 4.9), (0, -1, 0), 0.5)
    PB.triangle("Tri.shin", (-1.8, 6.0, 2.5), (0, -1, 0), 0.34)
    PB.triangle("Tri.pauldron", (-2.95, 6.0, wz + PF.PAULDRON_AT[2] + 0.5), (0, -1, 0), 0.4)

M.update()
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "LOW", round(lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "DEPTH", round(lo.y, 2), round(hi.y, 2), "stage", STAGE, "frozen", len(PB.FROZEN), "build s", round(time.time() - t0, 1), flush=True)
M.tops()

# --- the solved cameras, the views, the edges ---------------------------------------------------------------------------
import camsolve
cams = PF.cameras()
report = {"stage": STAGE, "height": round(hi.z - lo.z, 2), "width": round(hi.x - lo.x, 2), "frozen": len(PB.FROZEN), "cameras": {}}
for tag, cam in cams.items():
    report["cameras"][tag] = {k: cam[k] for k in ("rms", "left_out", "lens", "lens_range", "azimuth", "elevation", "distance", "model", "worst")}
    report["cameras"][tag]["projected"] = {k: [float(c) for c in camsolve.project(cam, [PF.world(k)])[0]] for k in PF.VIEWS[tag]["marks"]}
rig, cam, centre, radius = M.stage_field(8 if QUICK else int(os.environ.get("MECH_SAMPLES", 48)))
scene = bpy.context.scene
K = 3
PARTS_ONLY = bool(os.environ.get("PALADIN_PARTS_ONLY"))      # the turns and close-ups alone: a rerun after the GPU ran out under them
for tag in ([] if PARTS_ONLY else cams):
    box = cams[tag]["box"]
    w = int(box[2] - box[0]) * K
    M.silhouette(rig, cam, radius, 0, 0, OUT / f"{STAGE}_sil_{tag}.png", (w, 0), solved=cams[tag])
    if QUICK:
        M.preview(rig, cam, cams[tag], OUT / f"{STAGE}_{tag}.png", w)
    else:
        M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_{tag}.png", (w, w), solved=cams[tag])
CHARACTER = [20, 0, 352, 200]
if PARTS_ONLY:
    pass
elif QUICK:
    M.preview(rig, cam, cams["hero"], OUT / f"{STAGE}_character.png", 1328, CHARACTER)
else:
    M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_character.png", (1328, 800), solved=cams["hero"], box=CHARACTER)
if PLATED and not PARTS_ONLY and not os.environ.get("PALADIN_NO_EDGES"):
    armour = lambda name: not name.endswith((".machine", ".steel", ".rubber", ".glass", ".glow", ".glow_blue", ".lamp_amber")) and not name.startswith(("Mark", "Tri."))  # noqa: E731
    (OUT / f"{STAGE}_edges_hero.json").write_text(json.dumps(M.built_edges(cams["hero"], keep=armour)), encoding="utf-8")
    print("edges s", round(time.time() - t0, 1), flush=True)
for az in (() if PARTS_ONLY else (35, 90, 180) if not QUICK else (35, 180)):
    M.shot(rig, cam, radius, az, 6.0, OUT / f"{STAGE}_turn_{az:03d}.png", (900, 900) if QUICK else (1100, 1100), margin=0.8, lens=85.0)
if STAGE == "full":
    wz = PF.WAIST[2]
    # the sheet's insets, each from about where the inset looks: (name, target, span, azimuth, elevation)
    wy = PF.WAIST[1]
    shots = [("cockpit", (0, wy + 1.2, wz + 2.3), 4.2, -25, 8), ("battery", (2.95, wy + 0.6, wz + 3.5), 4.0, 28, -6), ("ew", (-2.9, wy + 0.6, wz + 3.2), 4.0, -30, 4), ("exchangers", (0, wy - 2.0, wz + 2.0), 5.6, 180, 0),
             ("gatling", tuple((Vector(PF.JOINTS["elbow_r"]) + Vector(PF.JOINTS["muzzle_r"])) / 2), 4.8, 40, 6), ("hand", PF.JOINTS["wrist_l"], 3.6, -40, 4),
             ("pelvis", (0, 0.8, 5.5), 4.2, 0, 0), ("knee", PF.JOINTS["knee_l"], 3.6, -55, 4), ("foot", (-1.85, 0.6, 0.6), 4.2, -40, 14)]
    for name, target, span, az, el in shots:
        M.closeup(rig, cam, Vector(target), 0.42 * span, az, el, OUT / f"part_{name}.png", (700, 620))
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "paladin.blend"))
if not PARTS_ONLY:
    (OUT / f"paladin_report_{STAGE}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
print("total s", round(time.time() - t0, 1))
