"""PALADIN: concept sheet images/27.webp, second pass (aetheria-release:ruling:second-passes-all-mechs).

The character line is the chest's belt (paladin_form.BELT): the knuckle where the glacis under the turret breaks to
the hull's upright band, a chevron in plan with the amber lamp at its stem. The first pass built it first and it
landed; the hull, turret and their plates are kept from it (paladin_body.py).

What this pass rebuilds (paladin_limbs.py):
  the skeleton     kit parts, every joint a pin with a joint record and limits (bipedkit.py): waist, per leg hip
                   splay, hip pitch, knee, ankle pitch, ankle roll and feet.paladin_hoof's toes; per arm shoulder
                   abduction, shoulder pitch, elbow. brokkr_kitbash.joints reports it (paladin_joints.json).
  the cameras      solved on the kit's joints as they stand, no horizon held (paladin_form.solve)
  the plates       thighs, shins, pauldrons, upper arms and the left forearm as free cages, the big ones fitted to
                   edges traced on the sheet (platecage.py over brokkr_reference's fit), layered base / shield /
                   block and lame; the detail pass by surface.Skin; then paint.apply("paladin").

PALADIN_STAGE: skeleton (the kit and the first pass's hull alone), full (default). MECH_QUICK renders by Workbench.
Writes under MECH_OUT/paladin/: <stage>_<view>.png and <stage>_sil_<view>.png for the hero, rear and side views at
the solved cameras (the sheet's own pixels), <stage>_character.png, <stage>_edges_hero.json (mechlib.built_edges),
<stage>_turn_*.png, component close-ups, paladin_report_<stage>.json (cameras, cages, fits, joints, the detail
pass), paladin_joints.json, paladin.blend."""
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
import addon_utils
if addon_utils.enable("brokkr_reference", default_set=True) is None:
    raise SystemExit("brokkr_reference could not be enabled")
import bipedkit as BK
import paladin_limbs as PL
import platecage as PC
import surface
surface.materials()
M.material("lamp_amber", (0.02, 0.02, 0.02), 0.0, 0.2, emission=((1.0, 0.5, 0.05), 12.0))
F, T = M.frame_at, Matrix.Translation
STAGE = os.environ.get("PALADIN_STAGE", "full")
FULL = STAGE == "full"
QUICK = bool(os.environ.get("MECH_QUICK"))
OUT = Path(os.environ["MECH_OUT"]) / "paladin"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)


def adopt_named(host, *keys):
    BK.adopt(host, [o for o in bpy.data.objects if o.parent is None and not o.get("stage") and not o.get("kit_part") and any(k in o.name for k in keys)])


# --- the skeleton, then the cameras on it ---------------------------------------------------------------------------
kits = PL.skeleton()
points = PL.joint_points()
print("JOINT POINTS " + ", ".join(f"{k} ({p[0]:.2f}, {p[1]:.2f}, {p[2]:.2f})" for k, p in points.items()), flush=True)
cams = PF.solve(points)
PL.CAMS.update(cams)
trunk, pelvis = kits["trunk"], kits["pelvis"]
M.update()
FR = trunk.matrix_world.copy()
print("skeleton s", round(time.time() - t0, 1), "waist", tuple(round(v, 3) for v in FR.translation), flush=True)

# --- the character line: the hull and the turret, as the first pass built them ------------------------------------------
with BK.Adopt(trunk):
    torso = PB.torso_mass(FR)
    turret = PB.turret_mass(FR)
    slot = PB.visor_cut(FR)
    PB.torso_plates(torso)
    PB.turret_plates(turret, [slot])
    MS.carve(turret, [slot])
    PB.visor(FR)
    PB.hatch(FR)
    import weapons_missile, weapons_rotary, weapons_sensor
    PB.mast(FR)
    PB.exchangers(FR)
    PB.abdomen(FR)
    for sx in (-1, 1):
        PB.shoulder(FR, sx)
        PL.pauldron_core(FR, sx)
    crowns, shoulders = {}, {}
    if FULL:
        for sx in (-1, 1):
            PL.pauldron_shields(FR, sx, shoulders)
        for sx in (-1, 1):
            PL.pauldron_layers(FR, sx, shoulders)
    PB.put("Battery", FR @ T((3.1, 0.45, 3.62)), weapons_missile.paladin_battery, size="M", cols=6, rows=4)
    PB.put("EW", FR @ T((-3.1, 0.25, 2.95)), weapons_sensor.paladin_ew_module, size="M", dome=False, optic=False)
    b = PB.put("EWLow", FR @ T((-3.1, 1.45, 2.55)))        # the EW inset's lower case, forward on the pauldron's roof
    b["khaki"].prism(T((0, -0.5, -0.3)) @ M.frame_at((0, 0, 0), (0, 1, 0), (0, 0, 1)), M.rect(1.35, 0.62, 0.1), 1.0, 0.05)
    b["gunmetal"].box(T((0, 0.5, -0.3)), (1.1, 0.04, 0.42))
    for x in (-0.36, 0.0, 0.36):
        b["glass"].box(T((x, 0.525, -0.3)), (0.26, 0.02, 0.26))
    b.done()
    if FULL:
        wy, wz = FR.translation.y, FR.translation.z
        PB.mark("Mark07.band", "07", (1.15 + 1.8, wy + 1.47 + 2.4, wz + 1.5), (-0.61, -0.79, 0.0), 0.36)
        PB.mark("Mark7.band", "7", (-1.15 - 1.8, wy + 1.47 + 2.4, wz + 1.5), (0.61, -0.79, 0.0), 0.34)
print("upper s", round(time.time() - t0, 1), flush=True)

# --- the lower body ----------------------------------------------------------------------------------------------------
with BK.Adopt(pelvis):
    PB.pelvis()
    for sx in (-1, 1):
        PB.hip(sx)
for s, sx in (("L", -1), ("R", 1)):
    PL.leg_cores(s, sx)
if FULL:
    for s, sx in (("L", -1), ("R", 1)):
        PL.leg_shields(s, sx, crowns)
    for s, sx in (("L", -1), ("R", 1)):
        PL.leg_layers(s, sx, crowns)
        PL.knee(s)
        adopt_named(kits["legs"][s]["upper"], f"Thigh{s}")
        adopt_named(kits["legs"][s]["lower"], f"Shin{s}")
    print("legs s", round(time.time() - t0, 1), flush=True)

# --- the arms ----------------------------------------------------------------------------------------------------------
if FULL:
    for s, sx in (("L", -1), ("R", 1)):
        PL.upper_arm(s, sx)
        adopt_named(kits["arms"][s]["upper"], f"UpperArm{s}")
    PL.forearm_left(crowns)
    adopt_named(kits["arms"]["L"]["lower"], "ForearmL", "HandL", "Emitter")
    fr = kits["arms"]["R"]["lower"]
    M.update()
    elbow = fr.matrix_world.translation.copy()
    PB.put("Gatling", PB.aim(elbow, fr.matrix_world @ Vector((0, 0, 1.0))), weapons_rotary.paladin_gatling, size="M")
    adopt_named(fr, "Gatling")
    print("arms s", round(time.time() - t0, 1), flush=True)

# --- the joints, as the kit reports them ----------------------------------------------------------------------------------
joints = BK.joints(pelvis)
rows = joints["joints"]
by_mech = {}
for row in rows:
    by_mech[row["mechanism"]] = by_mech.get(row["mechanism"], 0) + 1
unlimited = [row["part"] for row in rows if row.get("limits") is None and row.get("min") is None]
knee = kits["legs"]["L"]["lower"]
try:
    bpy.ops.brokkr_kitbash.roll(object_name=knee.name, roll=float(knee["kit_roll"]) + 170.0)
    refused = False
    M.reroll(knee, float(knee["bk_rest"]))
except RuntimeError as error:
    refused = True
    print("JOINTS a roll 170 past the knee's rest is refused:", str(error).strip().splitlines()[-1][:160], flush=True)
print("JOINTS", joints["schema"], "version", joints["version"], len(rows), "rows,", joints["rigid"], "rigid;", json.dumps(by_mech), "without limits:", unlimited or "none", flush=True)
(OUT / "paladin_joints.json").write_text(json.dumps(joints, indent=1), encoding="utf-8")

M.update()
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "LOW", round(lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "DEPTH", round(lo.y, 2), round(hi.y, 2), "stage", STAGE, "frozen", len(PB.FROZEN), "build s", round(time.time() - t0, 1), flush=True)
M.tops()
summary = PC.summary()
print("CAGES", json.dumps(summary), flush=True)
print("DETAIL", PL.DRESSED[0], "features placed,", len(PL.DRESS_FAILED), "failed", flush=True)
for line in PL.DRESS_FAILED:
    print("   DETAIL FAILED", line, flush=True)

if os.environ.get("PALADIN_BUILD_ONLY"):
    raise SystemExit(0)

# --- paint, the solved cameras, the views, the edges -----------------------------------------------------------------------
import camsolve
import paint
if not os.environ.get("PALADIN_NO_PAINT"):
    paint.apply("paladin", ground=0.0)
report = {"stage": STAGE, "height": round(hi.z - lo.z, 2), "width": round(hi.x - lo.x, 2), "frozen": len(PB.FROZEN), "cameras": {}, "cages": summary,
          "plates": {k: {a: b for a, b in v.items() if a != "crown"} for k, v in PC.PLATES.items()}, "joints": {"rows": len(rows), "rigid": joints["rigid"], "by_mechanism": by_mech,
                                                                                                           "without_limits": unlimited, "over_limit_roll_refused": refused},
          "detail": {"placed": PL.DRESSED[0], "failed": PL.DRESS_FAILED}, "joint_points": {k: [round(c, 3) for c in p] for k, p in points.items()}}
for tag, cam in cams.items():
    report["cameras"][tag] = {k: cam[k] for k in ("rms", "left_out", "lens", "lens_range", "azimuth", "elevation", "distance", "model", "worst")}
    report["cameras"][tag]["eye_z"] = cam["C"][2]
    report["cameras"][tag]["projected"] = {k: [float(c) for c in camsolve.project(cam, [points.get(k, PF.world(k))])[0]] for k in PF.VIEWS[tag]["marks"]}
(OUT / f"paladin_report_{STAGE}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
rig, cam, centre, radius = M.stage_field(8 if QUICK else int(os.environ.get("MECH_SAMPLES", 48)))
scene = bpy.context.scene
K = 3
PARTS_ONLY = bool(os.environ.get("PALADIN_PARTS_ONLY"))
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
if FULL and not PARTS_ONLY and not os.environ.get("PALADIN_NO_EDGES"):
    armour = lambda name: not name.endswith((".machine", ".steel", ".rubber", ".glass", ".glow", ".glow_blue", ".lamp_amber")) and not name.startswith(("Mark", "Tri."))  # noqa: E731
    (OUT / f"{STAGE}_edges_hero.json").write_text(json.dumps(M.built_edges(cams["hero"], keep=armour)), encoding="utf-8")
    print("edges s", round(time.time() - t0, 1), flush=True)
for az in (() if PARTS_ONLY and not os.environ.get("PALADIN_TURNS") else (35, 90, 180, -35) if not QUICK else (35, 90, 180)):
    M.shot(rig, cam, radius, az, 6.0, OUT / f"{STAGE}_turn_{az % 360:03d}.png", (900, 900) if QUICK else (1100, 1100), margin=0.8, lens=85.0)
if FULL and not os.environ.get("PALADIN_NO_PARTS"):
    wy, wz = FR.translation.y, FR.translation.z
    P = {k: Vector(v) for k, v in points.items()}
    # the sheet's insets, each from about where the inset looks, and the rebuilt plates: (name, target, span, azimuth, elevation)
    shots = [("cockpit", (0, wy + 1.2, wz + 2.3), 4.2, -25, 8), ("battery", (2.95, wy + 0.6, wz + 3.5), 4.0, 28, -6), ("ew", (-2.9, wy + 0.6, wz + 3.2), 4.0, -30, 4), ("exchangers", (0, wy - 2.0, wz + 2.0), 5.6, 180, 0),
             ("gatling", tuple((P["elbow_r"] + P["muzzle_r"]) / 2), 4.8, 40, 6), ("hand", tuple(P["wrist_l"]), 3.6, -40, 4),
             ("pelvis", (0, 0.8, 5.5), 4.2, 0, 0), ("knee", tuple(P["knee_l"]), 3.6, -55, 4), ("foot", (P["ankle_l"].x, 0.6, 0.6), 4.2, -40, 14),
             ("pauldron_r", (3.1, wy + 0.3, wz + 1.9), 4.4, 38, 4), ("pauldron_side", (3.1, wy + 0.3, wz + 1.9), 4.4, 90, 2), ("pauldron_rear", (-3.1, wy + 0.3, wz + 1.9), 4.4, 150, 6),
             ("thigh_r", tuple((P["hip_r"] + P["knee_r"]) / 2), 3.8, 25, 2), ("shin_r", tuple((P["knee_r"] + P["ankle_r"]) / 2), 3.8, 25, 2),
             ("leg_side", tuple(P["knee_r"]), 6.4, 90, 2), ("forearm_l", tuple((P["elbow_l"] + P["wrist_l"]) / 2), 3.4, -30, 4)]
    for name, target, span, az, el in shots:
        M.closeup(rig, cam, Vector(target), 0.42 * span, az, el, OUT / f"part_{name}.png", (700, 620))
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "paladin.blend"))
print("total s", round(time.time() - t0, 1))
