"""STAG, first build (images/37.webp; design intent: the operator's prompt, scratchpad batch3-design-prompts.md,
ruled aetheria-release:ruling:concept-prompt-is-design-intent; batch aetheria-release:ruling:mech-batch-3-concepts).

Order of the build, the mass-first method (mech-pass2-common) with the character first:
  arrays    the character: two sensor arrays on reinforced shoulder pylons, branching into rigid composite spars,
            each ending in a distinct housing on a pan-and-tilt head; every branch a kit joint (sensor_arrays.py)
  volume    the hull as one closed mass (stag_body.torso_mass), read against the silhouettes
  plates    the interlocking curved composite shells over it, free cages (cagekit), the brow over the recessed
            cockpit, the dorsal equipment module
  full      the missile batteries on the upper rear torso, angled up and out; the short arms (the laser emitter
            built into the right forearm, the manipulator on the left wrist); the digitigrade legs (legplan.py: hip,
            knee, hock and ankle pins, each a kit joint) and the articulated toes (feet.stag_claws)
The legs are built first all the same: the torso stands on their waist ring.

STAG_STAGE stops early (arrays, volume, plates, full: default). MECH_QUICK renders by Workbench. STAG_PAINT names the
paint.apply preset (default mcr3). Writes under MECH_OUT/stag/: <stage>_<view>.png at the solved cameras (hero,
rear3q, rear, side, and inset once stag_cameras.py has solved it from stag_points.json), <stage>_sil_<view>.png,
<stage>_arrays_<view>.png (the arrays alone), <stage>_edges_hero.json, stag_skeleton.json, stag_points.json,
stag_report.json (joint records, cages, legs), cages.png (the free cages drawn over their shells), turns.
"""
import json
import math
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy
from mathutils import Matrix, Vector

import cagekit as CK
import feet
import legplan
import mechlib as M
import sensor_arrays as SA
import stag_body as SB
import stag_form as SF

t0 = time.time()
M.setup()
M.cache_kits()
F, T = M.frame_at, Matrix.Translation
STAGES = ("arrays", "volume", "plates", "full")
STAGE = os.environ.get("STAG_STAGE", "full")
AT = STAGES.index(STAGE)
QUICK = bool(os.environ.get("MECH_QUICK"))
OUT = Path(os.environ["MECH_OUT"]) / "stag"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)
POSE = os.environ.get("STAG_POSE", "stance")         # stance: the elevations' (rear, side, rear3q, turns); hero: stag_hero.py's solved pose
assert POSE in ("stance", "hero")
HERO = SF.cameras()["hero"]["solved"] if POSE == "hero" else None
J = {k: tuple(v) for k, v in HERO["joints"].items()} if HERO else SF.J
R_TORSO = Matrix(HERO["torso"]["R"]).to_4x4() if HERO else Matrix.Identity(4)
REPORT = {"pose": POSE, "legs": [], "arms": [], "arrays": [], "cages": {}, "frozen": 0}


def freeze_all():
    """Freeze every finished mesh with modifiers (brokkr_kitbash.freeze): later actions then evaluate none of it. The
    free-cage shells stay live: they carry no Boolean, and cage_wire reads their cage."""
    n = 0
    for o in list(bpy.context.scene.objects):
        if o.type == "MESH" and o.modifiers and o.name not in CK.CAGES and not o.get("kit_frozen") and all(m.show_viewport and m.show_render for m in o.modifiers):
            if "FINISHED" in bpy.ops.brokkr_kitbash.freeze(object_name=o.name):
                n += 1
    REPORT["frozen"] += n
    return n


# --- the legs and the pelvis -------------------------------------------------------------------------------------
hip_z, waist_z = J["hip_r"][2], J["waist"][2]
WAIST_H = 0.12
pel = legplan.pelvis("Pelvis", span=0.5, ring_r=0.3, top_r=0.36, depth=0.8, height=2 * (waist_z - hip_z - WAIST_H))
pel.location = (0.0, 0.0, hip_z)
M.update()
legs = {}
for tag, s in (("L", -1), ("R", 1)):
    k = tag.lower()
    cant = math.degrees(math.atan(s * (J[f"ankle_{k}"][0] - J[f"hip_{k}"][0]) / (J[f"hip_{k}"][2] - J[f"ankle_{k}"][2])))   # each leg's own splay: the hero's differ
    leg = legplan.Leg(f"Leg{tag}", pel, (J[f"hip_{k}"][0], J[f"hip_{k}"][1], 0.0), [J[f"knee_{k}"], J[f"hock_{k}"], J[f"ankle_{k}"]], SF.LEG["links"], SF.LEG["limits"],
                      pin_r=SF.LEG["pin_r"], yoke=SF.LEG["yoke"], cant=cant, side=s)
    leg.foot(feet.stag_claws, f"Foot{tag}", **SF.LEG["foot"])
    leg.feet.done()
    legs[tag] = leg
    th, sh, mt = leg.parts
    SB.thigh_shield(th, leg.lengths[0], s, f"Thigh{tag}")
    SB.knee(sh, s, f"Knee{tag}", r=0.34, width=0.62)
    SB.knee(mt, s, f"Hock{tag}", r=0.27, width=0.52)
    SB.knee(th, s, f"Hip{tag}", r=0.32, width=0.7)
    SB.shin_plate(sh, leg.lengths[1], s, f"Shin{tag}", front=0.3, width=0.26)
    SB.shin_plate(mt, leg.lengths[2], s, f"Meta{tag}", front=0.28, width=0.22)
    SB.lower_rams(mt, leg.lengths[2], s, f"Meta{tag}")
    SB.limb_block(th, 0.2, 0.88 * leg.lengths[0], 0.62, 0.66, f"Thigh{tag}")
    SB.limb_block(sh, 0.18, 0.86 * leg.lengths[1], 0.5, 0.5, f"Shin{tag}", taper=0.8)
    SB.limb_block(mt, 0.2, 0.8 * leg.lengths[2], 0.42, 0.4, f"Meta{tag}", taper=0.9)
    REPORT["legs"].append(leg.report())
    print("LEG", tag, json.dumps(leg.report()["lengths"]), "miss", leg.report()["miss"], flush=True)
hb = M.Build("HipBeam", pel, Matrix.Identity(4))
hb[SB.CORE].prism(T((0, 0, 0.42)), M.rect(2.0, 0.78, 0.14), 0.22, 0.05)
hb[SB.PLATE].hull([(x, y, z) for x in (-0.36, 0.36) for y, z in ((0.5, 0.3), (0.42, -0.5), (0.3, 0.3))] + [(0, 0.5, -0.62)])        # the cod plate
hb.done()
waist = M.attach(M.place("slew_ring", "Waist", mat="machine", r=0.36, height=WAIST_H, bolts=24, teeth=80), "base", pel, "top")
lo, _ = M.bounds()
pel.location.z -= lo.z          # the soles on the ground: the toes' pads stand a little under the foot's drop
M.update()
print("SOLES were at", round(lo.z, 3), "; the build stands", round(-lo.z, 3), "m higher than stag_form's skeleton", flush=True)
TORSO = bpy.data.objects.new("Torso", None)
bpy.context.scene.collection.objects.link(TORSO)
TORSO.matrix_world = Matrix.Translation(M.sockets(waist)["top"].translation) @ R_TORSO      # the hero's torso turns on the waist pin
M.update()
print("WAIST at", [round(c, 3) for c in TORSO.matrix_world.translation], "stag_form", SF.WAIST, flush=True)
freeze_all()

# --- the character: the sensor arrays -----------------------------------------------------------------------------
arrays = {}
SB.pylon_seats(TORSO)
for tag, s in (("R", 1), ("L", -1)):
    root = TORSO.matrix_world @ Vector((s * SF.ROOT[0], SF.ROOT[1], SF.ROOT[2]))
    arrays[tag] = SA.array(f"Array{tag}", TORSO, s, root, SF.NODE, SF.BRANCHES, SF.HOUSINGS, pylon_h=SF.PYLON, trunk_r=SF.TRUNK_R, head=SF.HEAD)
    REPORT["arrays"].append({"array": f"Array{tag}", "records": arrays[tag].records, "spars": arrays[tag].spars})
freeze_all()
points = {}
for tag, a in arrays.items():
    for key, p in a.points().items():
        points[(key.split(".", 1)[1] if False else key).replace(f"Array{tag}.", f"{tag.lower()}.")] = [round(float(c), 4) for c in p]

# --- the hull: mass, plates -----------------------------------------------------------------------------------------
if AT >= 1:
    mass = SB.torso_mass(TORSO, SB.PLATE if AT < 2 else SB.CORE)
    SB.abdomen(TORSO)
    SB.dorsal(TORSO) if AT >= 2 else None
if AT >= 2:
    SB.hull(TORSO)              # the hard plates: breasts, brow, cap, chin, keel (stag_form.HULL)
    SB.cockpit(TORSO)
    SB.lower_chest(TORSO)
    # markings through surface (decals that read on mirrored plates): the 37 on each breast's front face (massing.Face
    # on the hard plate), the unit number on the dorsal module's cover
    SB.numerals(TORSO)
    import surface as S
    y1 = SF.TORSO["dorsal"]["y"][1]
    skin = S.Skin("Dorsal.cover.shell")
    z0, z1 = SF.TORSO["dorsal"]["z"]
    S.numeral(skin, skin.at((0.0, y1 - 1.0, z1 - 0.5), (0, 1, 0)), "37", 0.26)
    skin.commit()
    freeze_all()

# --- the rest: batteries, arms ----------------------------------------------------------------------------------------
if AT >= 3:
    SB.batteries(TORSO)
    for tag, s in (("L", -1), ("R", 1)):
        k = tag.lower()
        inv = TORSO.matrix_world.inverted()
        sh = inv @ Vector(J[f"shoulder_{k}"])                       # the shoulder in the torso's frame (turned in the hero)
        wl = inv @ Vector(J[f"wrist_{k}"])
        alean = math.degrees(math.atan(s * (wl.x - sh.x) / (sh.z - wl.z)))
        arm = legplan.Leg(f"Arm{tag}", TORSO, sh, [J[f"elbow_{k}"], J[f"wrist_{k}"]], [(0.26, 0.3), (0.28, 0.3)],
                          [("shoulder_pitch", 60.0, 80.0), ("elbow_pitch", 75.0, 25.0)], pin_r=0.07, yoke=(0.28, 0.4, 0.4), cant=alean, side=s)
        upper, fore = arm.parts
        SB.shoulder(TORSO, s)
        SB.upper_arm(upper, arm.lengths[0], s, f"UpperArm{tag}")
        SB.knee(fore, s, f"Elbow{tag}", r=0.22, width=0.44)
        SB.limb_block(upper, 0.12, 0.85 * arm.lengths[0], 0.36, 0.36, f"UpperArm{tag}")
        if s < 0:
            SB.limb_block(fore, 0.15, 0.85 * arm.lengths[1], 0.38, 0.38, f"Forearm{tag}", taper=0.9)
        if s > 0:
            SB.laser(fore, arm.lengths[1], s)
        else:
            wr = M.place("wrist", f"Arm{tag}.Wrist", mat="gunmetal", ring_r=0.12, drop=0.14, width=0.24, pin_r=0.07)
            M.attach(wr, "tongue", fore, "clevis")
            M.aim_roll(wr, (0, 0, 1), Vector((0.1 * s, 0.25, -1)))
            r = float(wr["kit_roll"])
            arm.records.append(legplan.record(wr, r - 50, r + 50, "wrist_pitch"))
            SB.manipulator(wr, s)
            SB.shin_plate(fore, arm.lengths[1], s, f"Forearm{tag}", front=0.24, width=0.2)
        REPORT["arms"].append(arm.report())
    freeze_all()

M.update()
# the points the cameras read past the joints (stag_cameras.py): the brow's lip corners, the soles, the batteries' faces
tw = TORSO.matrix_world
bx, by, bz = SF.TORSO["brow_lip"]
for tag, s in (("r", 1), ("l", -1)):
    points[f"brow.{tag}"] = [round(float(c), 4) for c in tw @ Vector((s * bx, by + 0.08, bz + 0.02))]
    points[f"sole.{tag}"] = list(SF.design_points()[f"sole.{tag}"])          # the footprint's middle: the ankle 0.25 m forward, on the ground
    if tag in SB.BATTERY_FACES:
        points[f"battery.{tag}"] = [round(float(c), 4) for c in tw @ SB.BATTERY_FACES[tag]]
(OUT / ("stag_points.json" if POSE == "stance" else "stag_points_hero.json")).write_text(json.dumps(points, indent=1), encoding="utf-8")
REPORT["kinds"] = SF.KINDS
REPORT["hard"] = SB.HARD
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "LOW", round(lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "DEPTH", round(hi.y - lo.y, 2), "stage", STAGE, "build s", round(time.time() - t0, 1), flush=True)
REPORT["cages"] = CK.CAGES
REPORT["bounds"] = {"lo": [round(c, 3) for c in lo], "hi": [round(c, 3) for c in hi]}
(OUT / ("stag_report.json" if POSE == "stance" else "stag_report_hero.json")).write_text(json.dumps(REPORT, indent=1, default=str), encoding="utf-8")

# --- the built skeleton against the marks ---------------------------------------------------------------------------
built = {}
for tag, leg in legs.items():
    k = tag.lower()
    built[f"hip_{k}"] = M.sockets(leg.yoke)["clevis"].translation
    for name, seg in zip(("knee", "hock", "ankle"), leg.parts):
        built[f"{name}_{k}"] = M.sockets(seg)["clevis"].translation
built["waist"] = TORSO.matrix_world.translation
skel = {k: [round(float(c), 4) for c in v] for k, v in built.items()}
(OUT / ("stag_skeleton.json" if POSE == "stance" else "stag_skeleton_hero.json")).write_text(json.dumps({"built": skel, "design": {k: list(v) for k, v in J.items()}}, indent=1), encoding="utf-8")
print("SKELETON miss", {k: round((Vector(v) - Vector(J[k])).length, 3) for k, v in skel.items() if k in J}, flush=True)

# --- views ---------------------------------------------------------------------------------------------------------
import paint
cams = SF.cameras()
rig, cam, centre, radius = M.stage_field(8 if QUICK else int(os.environ.get("MECH_SAMPLES", 48)))
ground = lo.z
paint.apply(os.environ.get("STAG_PAINT", "mcr3"), ground=ground)
scene = bpy.context.scene
W = 1000 if QUICK else 1500
ARRAYS = lambda name: name.startswith(("ArrayR", "ArrayL"))   # noqa: E731
meshes = [o for o in scene.objects if o.type in ("MESH", "CURVE", "FONT") and not o.get("stage")]


def view(tag, stem, width, box=None):
    if QUICK:
        M.preview(rig, cam, cams[tag], OUT / f"{stem}.png", width, box)
    else:
        M.shot(rig, cam, radius, 0, 0, OUT / f"{stem}.png", (width, width), solved=cams[tag], box=box)


VIEWS = ("hero",) if POSE == "hero" else ("rear3q", "rear", "side", "inset")
for tag in [t for t in VIEWS if t in cams]:
    if tag in ("hero", "rear3q"):
        M.silhouette(rig, cam, radius, 0, 0, OUT / f"{STAGE}_sil_{tag}.png", (cams[tag]["box"][2] - cams[tag]["box"][0], 0), solved=cams[tag])
    view(tag, f"{STAGE}_{tag}", W if tag in ("hero", "rear3q") else 700)
if POSE == "hero":
    # the whole figure at the hero's camera, framed wider than the sheet's box so nothing is cut (the sheet's box
    # crops the arrays' tips and the feet)
    u0, v0, u1, v1 = cams["hero"]["box"]
    view("hero", f"{STAGE}_hero_wide", W, [u0 - 60, v0 - 60, u1 + 60, v1 + 40])
# the character: the arrays alone, at the hero camera and the inset's
if POSE == "hero":
    for o in meshes:
        o.hide_render = not ARRAYS(o.name)
    view("hero", f"{STAGE}_arrays_hero", 1100, [0, 0, 470, 180])
    for o in meshes:
        o.hide_render = False
    view("hero", f"{STAGE}_hero_arrays", 1100, [0, 0, 470, 180])
    view("hero", f"{STAGE}_hero_torso", 1100, [120, 90, 400, 330])
elif "inset" in cams:
    for o in meshes:
        o.hide_render = not ARRAYS(o.name)
    view("inset", f"{STAGE}_arrays_inset", 900)
    for o in meshes:
        o.hide_render = False
    view("inset", f"{STAGE}_inset_full", 900)
if POSE == "hero" and AT >= 2 and not os.environ.get("STAG_NO_EDGES"):
    armour = lambda name: not name.endswith((".machine", ".steel", ".rubber")) and not name.startswith(("WaistHose",))   # noqa: E731
    (OUT / f"{STAGE}_edges_hero.json").write_text(json.dumps(M.built_edges(cams["hero"], keep=armour)), encoding="utf-8")
if not QUICK and POSE == "stance":
    for az in (35, 90, 180, 300):
        M.shot(rig, cam, radius, az, 8.0, OUT / f"{STAGE}_turn_{az:03d}.png", (1000, 1000), margin=0.85, lens=85.0)
    # the free cages over their shells
    wires = []
    for name in CK.CAGES:
        o = bpy.data.objects.get(name)
        if o is not None:
            try:
                wires += M.cage_wire(o)
            except Exception as error:
                print("WIRE", name, type(error).__name__, error, flush=True)
    if wires:
        for o in meshes:
            o.hide_render = o.name not in CK.CAGES
        M.shot(rig, cam, radius, 30, 10.0, OUT / "cages.png", (1300, 1300), margin=0.85, lens=70.0)
        for o in meshes:
            o.hide_render = False
        for o in wires:
            o.hide_render = True
    if STAGE == "full":
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "stag.blend"))
print("total s", round(time.time() - t0, 1), flush=True)
