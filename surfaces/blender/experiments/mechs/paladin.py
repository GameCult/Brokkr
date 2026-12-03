"""PALADIN: concept sheet images/27.webp, third pass.

The character line is the chest's belt (paladin_form.BELT): the knuckle where the glacis under the turret breaks to
the hull's upright band, a chevron in plan with the amber lamp at its stem. The first pass built it first and it
landed; the hull and turret are kept from it (paladin_body.py) and take detail panels here.

What this pass rebuilds (paladin_hard.py, numbers in paladin_form.py):
  the plates       every limb, the pelvis, the abdomen and the pauldrons as HARD plates authored by their faces
                   (massing.hard on massing.slab_points / section_points: the method of nibu/fable-bastion-2), 0.13 to
                   0.34 m thick, with stepped and bolted panels, slots, vents, ports, handles on top. Their numbers are
                   read off the sheet by hand; nothing is a fit (paladin_form says so, and where the views disagree).
  the machinery    a kit ram across the back of each knee, bearing covers, ribbed hip drums and a ribbed waist column,
                   calf struts, 30-odd hoses at the waist, hips, knees, ankles and elbows
  the left hand    handkit.hand: a kit palm and fifteen pins with joint records
  the cameras      the sheet's horizon held (paladin_form.HORIZON)
  the marks        every numeral and triangle through surface.py

PALADIN_STAGE: skeleton (the kit, the hull), legs (those and the lower body), full (default). MECH_QUICK renders by
Workbench. Writes under MECH_OUT/paladin/: <stage>_<view>.png and <stage>_sil_<view>.png for the hero, rear and side
views at the solved cameras (the sheet's own pixels), <stage>_character.png, <stage>_edges_hero.json
(mechlib.built_edges), <stage>_turn_*.png, component close-ups, paladin_report_<stage>.json (cameras, hard plates,
joints, the detail pass), paladin_joints.json, paladin.blend."""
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
import paladin_hard as PH
import surface
surface.materials()
M.material("lamp_amber", (0.02, 0.02, 0.02), 0.0, 0.2, emission=((1.0, 0.5, 0.05), 12.0))
F, T = M.frame_at, Matrix.Translation
STAGE = os.environ.get("PALADIN_STAGE", "full")
FULL = STAGE == "full"
LOWER = STAGE in ("legs", "full")
QUICK = bool(os.environ.get("MECH_QUICK"))
OUT = Path(os.environ["MECH_OUT"]) / "paladin"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)


def adopt_named(host, *keys):
    BK.adopt(host, [o for o in bpy.data.objects if o.parent is None and not o.get("stage") and not o.get("kit_part") and any(k in o.name for k in keys)])


def mark(text, origin, direction, height):
    """A numeral through surface.py on whatever plate the ray from origin along direction meets (the world)."""
    M.update()
    hit, at, normal, _, obj, _ = bpy.context.scene.ray_cast(bpy.context.evaluated_depsgraph_get(), Vector(origin), Vector(direction).normalized())
    if not hit:
        PH.COUNT["failed"].append(f"mark {text}: the ray meets nothing")
        return
    face = MS.Face(obj, "gunmetal")
    surface.numeral(face, obj.matrix_world.inverted() @ F(at + normal * 0.004, normal, (0, 0, 1)), text, height, "marking")
    face.done()
    PH.COUNT["marks"] += 1


# --- the skeleton, then the cameras on it ---------------------------------------------------------------------------
kits = PH.skeleton()
points = PH.joint_points()
print("JOINT POINTS " + ", ".join(f"{k} ({p[0]:.2f}, {p[1]:.2f}, {p[2]:.2f})" for k, p in points.items()), flush=True)
cams = PF.solve(points)
trunk, pelvis = kits["trunk"], kits["pelvis"]
M.update()
FR = trunk.matrix_world.copy()
print("skeleton s", round(time.time() - t0, 1), "waist", tuple(round(v, 3) for v in FR.translation), flush=True)

# --- the character line: the hull and the turret, as the first pass built them, with detail panels ----------------------
with BK.Adopt(trunk):
    torso = PB.torso_mass(FR)
    turret = PB.turret_mass(FR)
    slot = PB.visor_cut(FR)
    if FULL:
        PH.clad_mass("Torso", torso, PB.torso_specs())
        PH.clad_mass("Turret", turret, PB.turret_specs(), take=lambda n: n.y < 0.5, min_area=0.25, inset=0.08)
    PB.torso_plates(torso)
    PB.turret_plates(turret, [slot])
    MS.carve(turret, [slot])
    PB.visor(FR)
    PB.hatch(FR)
    import weapons_missile, weapons_rotary, weapons_sensor
    PB.mast(FR)
    PB.exchangers(FR)
    for sx in (-1, 1):
        PB.shoulder(FR, sx)
if FULL:
    for sx in (-1, 1):
        PH.pauldron(FR, sx)
with BK.Adopt(trunk):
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
    mark("07", (1.15 + 1.8, wy + 1.47 + 2.4, wz + 1.72), (-0.61, -0.79, 0.0), 0.3)
    mark("7", (-1.15 - 1.8, wy + 1.47 + 2.4, wz + 1.72), (0.61, -0.79, 0.0), 0.3)
print("upper s", round(time.time() - t0, 1), flush=True)

# --- the lower body ----------------------------------------------------------------------------------------------------
if LOWER:
    PH.pelvis()
    for s, sx in (("L", -1), ("R", 1)):
        PH.leg(s, sx)
    PH.abdomen(FR)
    print("legs s", round(time.time() - t0, 1), flush=True)

# --- the arms ----------------------------------------------------------------------------------------------------------
hand = None
if FULL:
    for s, sx in (("L", -1), ("R", 1)):
        PH.upper_arm(s, sx)
    _, hand = PH.forearm_left()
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
kinds = {}
for row in PH.HARD.values():
    kinds[row["kind"]] = kinds.get(row["kind"], 0) + 1
thick = [row["thick"] for row in PH.HARD.values() if row.get("thick")]
summary = {"solids": len(PH.HARD), "kinds": kinds, "corners": sum(r["corners"] for r in PH.HARD.values()), "facets": sum(r["facets"] for r in PH.HARD.values()),
           "thinnest": min(thick) if thick else None, "thickest": max(thick) if thick else None, **{k: v for k, v in PH.COUNT.items() if k != "failed"}, "folded": sum(M.FOLDED.values())}
print("HARD", json.dumps(summary), flush=True)
print("DETAIL", PH.COUNT["panels"], "panels,", PH.COUNT["fits"], "fits,", PH.COUNT["marks"], "marks,", PH.COUNT["hoses"], "hoses,", PH.COUNT["rams"], "rams;", len(PH.COUNT["failed"]), "failed", flush=True)
for line in PH.COUNT["failed"]:
    print("   DETAIL FAILED", line, flush=True)

if os.environ.get("PALADIN_BUILD_ONLY"):
    raise SystemExit(0)

if os.environ.get("MECH_LINEUP"):          # the lineup card (lineup.py): the one stance this build stands in, the hero camera's
    import lineup
    feet = {s: [o for o in f.objects if o.type == "MESH" and not o.hide_render] for s, f in kits["feet"].items()}
    lineup.run("Paladin", "heavy", feet, feet["L"], roots=[pelvis], preset="paladin", paint_args=dict(PF.PAINT, legibility=1.5), fit_card=True)
    raise SystemExit(0)

# --- paint, the solved cameras, the views, the edges -----------------------------------------------------------------------
import camsolve
import paint
if not os.environ.get("PALADIN_NO_PAINT"):
    paint.apply("paladin", ground=0.0, **PF.PAINT)
report = {"stage": STAGE, "height": round(hi.z - lo.z, 2), "width": round(hi.x - lo.x, 2), "frozen": len(PB.FROZEN), "cameras": {}, "hard": summary,
          "plates": PH.HARD, "joints": {"rows": len(rows), "rigid": joints["rigid"], "by_mechanism": by_mech,
                                                                                                           "without_limits": unlimited, "over_limit_roll_refused": refused},
          "detail": {k: v for k, v in PH.COUNT.items()}, "joint_points": {k: [round(c, 3) for c in p] for k, p in points.items()}}
for tag, cam in cams.items():
    report["cameras"][tag] = {k: cam.get(k) for k in ("rms", "left_out", "lens", "lens_range", "azimuth", "elevation", "distance", "model", "worst", "horizon")}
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
    armour = lambda name: name in PH.HARD or (name.startswith(("Torso.", "Turret.")) and not name.endswith((".panels", ".bolts", ".core")))  # noqa: E731  the plates themselves: no panel, fit, bolt or machine
    (OUT / f"{STAGE}_edges_hero.json").write_text(json.dumps(M.built_edges(cams["hero"], keep=armour)), encoding="utf-8")
    print("edges s", round(time.time() - t0, 1), flush=True)
for az in (() if PARTS_ONLY and not os.environ.get("PALADIN_TURNS") else (35, 90, 180, -35) if not QUICK else (35, 90, 180)):
    M.shot(rig, cam, radius, az, 6.0, OUT / f"{STAGE}_turn_{az % 360:03d}.png", (900, 900) if QUICK else (1100, 1100), margin=0.8, lens=85.0)
if FULL and not os.environ.get("PALADIN_NO_PARTS"):
    wy, wz = FR.translation.y, FR.translation.z
    P = {k: Vector(v) for k, v in points.items()}
    # the sheet's insets, each from about where the inset looks, and the rebuilt plates: (name, target, span, azimuth, elevation)
    shots = [("cockpit", (0, wy + 1.2, wz + 2.3), 4.2, -25, 8), ("battery", (2.95, wy + 0.6, wz + 3.5), 4.4, -30, -4), ("ew", (-2.9, wy + 0.8, wz + 3.0), 4.4, 32, 6), ("exchangers", (0, wy - 1.6, wz + 2.0), 5.8, 180, 2),
             ("gatling", tuple((P["elbow_r"] + P["muzzle_r"]) / 2), 4.6, -42, 4), ("hand", tuple(P["wrist_l"] + Vector((0, 0, -0.6))), 3.4, 6, 2),
             ("pelvis", (0, 0.6, P["hip_r"].z - 0.1), 4.4, 0, 2), ("knee", tuple(P["knee_r"] + Vector((0, 0, -0.3))), 4.0, -62, 4), ("foot", (P["ankle_l"].x, 0.35, 0.95), 5.0, 38, 10),
             ("pauldron_r", (3.1, wy + 0.3, wz + 1.9), 4.6, -34, 2), ("pauldron_side", (3.1, wy + 0.3, wz + 1.7), 5.2, -90, 2), ("pauldron_rear", (-3.1, wy + 0.3, wz + 1.9), 4.8, 150, 4),
             ("thigh_r", tuple((P["hip_r"] + P["knee_r"]) / 2), 4.0, 12, 2), ("shin_r", tuple((P["knee_r"] + P["ankle_r"]) / 2 + Vector((0, 0, 0.2))), 4.2, -20, 2),
             ("leg_side", tuple(P["knee_r"] + Vector((0, -0.2, -0.6))), 7.2, -90, 2), ("forearm_l", tuple((P["elbow_l"] + P["wrist_l"]) / 2), 4.2, 14, 4),
             ("abdomen", (0, wy + 0.8, wz + 0.5), 4.4, -12, 0), ("leg_rear", tuple((P["knee_l"] + P["ankle_l"]) / 2 + Vector((0, 0, 0.8))), 5.6, 152, 4)]
    only = os.environ.get("PALADIN_SHOTS")
    if only:
        shots = [row for row in shots if row[0] in only.split(",")]
    for name, target, span, az, el in shots:
        M.closeup(rig, cam, Vector(target), 0.42 * span, az, el, OUT / f"part_{name}.png", (700, 620))
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "paladin.blend"))
print("total s", round(time.time() - t0, 1))
