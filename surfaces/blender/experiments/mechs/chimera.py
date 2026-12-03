"""CHIMERA, second pass: the operator's concept sheet 34 (images/34.webp; ruling aetheria-release:ruling:chimera-concept-34),
a 12.8 m asymmetric assault mech, rebuilt mass first.

The skeleton is kit parts and every joint is one axis (brokkr_kitbash joint records): a saddle, a slew ring and a
thigh a side (the hip), a shin on the thigh's pin (the knee), a cross and a foot (the ankle's two pins), the waist's
slew ring, a spine (kit part `spine`: the waist's turning face up to the two shoulder pins). On the right shoulder's
pin hangs ONE part, the cannon's carriage, and the whole right arm is drawn on it
(weapons_ballistic.chimera_cannon_120): the right arm's joint record is one revolute row, `cannon_elevation`, and
there is no elbow or wrist under it. On the left pin hang the upper arm and, on its pin, the forearm.

The armour is chimera_body.py over massing.py, from chimera_form.py's numbers, in the order of mech-pass2-common: the
left pauldron first, as one closed mass fitted to the five solved views (chimera_cameras.py), then its floor and
hollow, then its plates; the torso and head the same way; then the cannon, the left arm, the legs. Each finished
part is frozen (brokkr_kitbash.freeze) before the next is built.

Pose. The sheet draws the cannon at a different elevation in each view (chimera_form.CANNON["elevation"]); it is
the one axis's value, and each view is rendered at its own.

CHIMERA_STAGE stops early: skeleton (kit parts alone), volume (the solid masses on it), plates (the masses split),
full (default). MECH_QUICK renders by Workbench. Writes under MECH_OUT/chimera/: <stage>_<view>.png and
<stage>_sil_<view>.png for the five solved views (the sheet's own pixels), <stage>_pauldron_<view>.png (the pauldron
alone, the four views that draw it), <stage>_turn_*.png, chimera_joints.json (brokkr_kitbash.joints from the pelvis,
at the standing pose and at the cannon's two limits), chimera_skeleton.json (the built joints in the world and each
camera's misses)."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import chimera_form as CF
import chimera_body as CB
import massing as MS
import camsolve
import weapons_ballistic
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
F, T = M.frame_at, Matrix.Translation
P = "khaki"
STAGES = ("skeleton", "volume", "plates", "full")
STAGE = os.environ.get("CHIMERA_STAGE", "full")
AT = STAGES.index(STAGE)
QUICK = bool(os.environ.get("MECH_QUICK"))
OUT = Path(os.environ["MECH_OUT"]) / "chimera"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)
VIEWS = ("hero", "front", "rear", "right", "left")


def frozen(before):
    """brokkr_kitbash.freeze on every object made since `before` that has a live modifier: nothing built later
    evaluates its Booleans, bevels or walls again. Returns how many."""
    n = 0
    for o in list(bpy.context.scene.objects):
        if o.name in before or o.type != "MESH" or not o.modifiers or o.get("kit_frozen") or o.hide_render:
            continue
        if any(not (md.show_viewport and md.show_render) for md in o.modifiers):
            continue
        if "FINISHED" in bpy.ops.brokkr_kitbash.freeze(object_name=o.name):
            n += 1
    return n


def part(name, fn, *args, **kw):
    before, t = set(bpy.data.objects.keys()), time.time()
    out = fn(*args, **kw)
    M.update()
    n = frozen(before)
    print(f"PART {name}: {round(time.time() - t, 1)} s, {n} frozen", flush=True)
    return out


def record(obj, mechanism, lo, hi, axis, toward):
    """States a joint's record (brokkr_kitbash.joint): a mechanism label and limits `lo`..`hi` degrees about the pose
    it stands at, counted positive in the sense that turns the part's own `axis` toward the world direction `toward`."""
    roll = float(obj["kit_roll"])
    before = (obj.matrix_world.to_3x3() @ Vector(axis)).dot(Vector(toward))
    M.reroll(obj, roll + 1.0)
    sense = 1.0 if (obj.matrix_world.to_3x3() @ Vector(axis)).dot(Vector(toward)) > before else -1.0
    M.reroll(obj, roll)
    a, b = sorted((roll + sense * lo, roll + sense * hi))
    if "FINISHED" not in bpy.ops.brokkr_kitbash.joint(object_name=obj.name, record=json.dumps({"limits": [a, b], "mechanism": mechanism})):
        raise SystemExit(f"joint record refused on {obj.name}")
    return sense


# --- the skeleton: kit parts, one axis a joint ------------------------------------------------------------------------------
CROSS, HIP_H, W1, WAIST_H = 0.4, 0.3, 1.0, 0.14
hip, knee, ankle = Vector(CF.HIP), Vector(CF.KNEE), Vector(CF.ANKLE)
LEG_X = knee.x                                                    # the legs have no splay joint: they stand at the knee's span, 0.2 m outside the marked hips and 0.16 inside the ankles
CFG = dict(pelvis=dict(span=2 * (LEG_X - HIP_H - 0.5 * W1), ring_r=0.6, top_r=0.9, depth=1.6, height=2 * (CF.WAIST[2] - hip.z - WAIST_H)), hip_h=HIP_H,
           links=[((knee - hip).yz.length, W1, 1.0), ((ankle - knee).yz.length, 0.9, 0.9)], pin_r=0.2, bore=0.12,
           foot=(2.0, 3.0, ankle.z - CROSS), foot_part="trident", knee="none", ankle="cross", ankle_drive="none", cross_drop=CROSS, waist_h=WAIST_H,
           leg_aims={s: ((0, knee.y - hip.y, knee.z - hip.z), (0, ankle.y - knee.y, ankle.z - knee.z)) for s in ("L", "R")})
body = M.biped(CFG, upper=False)
pel, legs, waist = body["pelvis"], body["legs"], body["waist"]
lo, _ = M.bounds()
pel.location.z -= lo.z
M.update()
wt = M.sockets(waist)["top"].translation
print("WAIST top", [round(c, 3) for c in wt], "form", CF.WAIST, flush=True)
spine = M.attach(M.place("spine", "Spine", mat="machine", height=CF.SHOULDER_Z - wt.z, reach_r=CF.SHOULDER_R, reach_l=CF.SHOULDER_L, forward=CF.SHOULDER_Y, ring_r=0.9, pin_r=0.2), "bottom", waist, "top")
# the right arm: one part on one pin
carriage = M.attach(M.place("wrist", "Cannon", mat="machine", ring_r=0.5, drop=0.6, width=0.8, pin_r=0.2), "tongue", spine, "shoulder_r")
ELEV = CF.CANNON["elevation"]


def bore(e):
    a = math.radians(e)
    return Vector((0, math.cos(a), math.sin(a)))


def aim(e):
    """The cannon's one axis set to an elevation, degrees."""
    M.aim_roll(carriage, (0, 0, 1), bore(e))
    return float(carriage["kit_roll"])


aim(ELEV["right"])
SENSE = record(carriage, "cannon_elevation", CF.CANNON["limits"][0] - ELEV["right"], CF.CANNON["limits"][1] - ELEV["right"], (0, 0, 1), (0, 0, 1))
# the left arm: upper arm on the shoulder's pin, forearm on the elbow's
sl = M.sockets(spine)["shoulder_l"].translation
elbow, wrist = Vector(CF.ARM_L["elbow"]), Vector(CF.ARM_L["wrist"])
elbow.x = wrist.x = sl.x - 0.55                                   # one axis a joint: the arm swings in the plane square to the shoulder's pin
upper = M.attach(M.place("link", "UpperArmL", mat="machine", length=(elbow - sl).yz.length, width=0.8, depth=0.8, pin_r=0.2), "tongue", spine, "shoulder_l")
M.aim_roll(upper, (0, 0, 1), (0, elbow.y - sl.y, elbow.z - sl.z))
fore = M.attach(M.place("wrist", "ForearmL", mat="machine", ring_r=0.5, drop=(wrist - elbow).yz.length, width=0.8, pin_r=0.2), "tongue", upper, "clevis")
M.aim_roll(fore, (0, 0, 1), (0, wrist.y - elbow.y, wrist.z - elbow.z))
record(upper, "shoulder_l", -60, 90, (0, 0, 1), (0, 1, 0))
record(fore, "elbow_l", -10, 110, (0, 0, 1), (0, 1, 0))
for side, leg in legs.items():
    th, sh = leg["links"]
    record(th, f"hip_{side.lower()}", -40, 60, (0, 0, 1), (0, 1, 0))
    record(sh, f"knee_{side.lower()}", -90, 8, (0, 0, 1), (0, 1, 0))
M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal"})
M.update()
J = {"waist": wt, "shoulder_r": Vector((CF.CANNON["x"], CF.SHOULDER_Y, M.sockets(spine)["shoulder_r"].translation.z)), "shoulder_l": M.sockets(spine)["shoulder_l"].translation,
     "elbow_l": M.sockets(upper)["clevis"].translation, "wrist_l": M.sockets(fore)["face"].translation, "head": Vector(CF.HEAD["at"]) + Vector((0, 0.6, -0.1)),
     "pauldron_top": Vector(CF.PAULDRON["at"]) + Vector((0.8, -0.2, 1.9)), "stack_top": Vector(CF.STACK[0]) + Vector((0, 0, CF.STACK[1][2] / 2))}
for side, leg in legs.items():
    s = side.lower()
    J[f"hip_{s}"], J[f"knee_{s}"], J[f"ankle_{s}"] = leg["links"][0].matrix_world.translation.copy(), M.sockets(leg["links"][0])["clevis"].translation, M.sockets(leg["links"][1])["clevis"].translation
print("SKELETON", {k: [round(c, 2) for c in v] for k, v in J.items()}, "s", round(time.time() - t0, 1), flush=True)

# --- the armour: mass first -----------------------------------------------------------------------------------------------
PARTS = {}
if AT >= 1:
    solid_mat = P if AT < 2 else CB.CORE
    # 1. the left pauldron
    pm = CB.pauldron_mass(solid_mat)
    cuts = CB.pauldron_hollow()
    if AT >= 2:
        skin = pm.copy()
        skin.data = pm.data.copy()
        def plated():
            out = CB.pauldron_plates(skin)
            if AT >= 3 and not os.environ.get("CHIMERA_NO_DETAIL"):
                CB.pauldron_detail()                      # on the live plates: a frozen plate takes no cut
            return out
        PARTS["pauldron"] = part("pauldron plates", plated)
        bpy.data.objects.remove(skin, do_unlink=True)
        part("pauldron core", CB._core, pm, 0.14, cuts, "Pauldron.core")
    else:
        part("pauldron mass", MS.carve, pm, cuts[:1])
    CB.hang([pm] + PARTS.get("pauldron", []), spine)
    # 2. the torso and the head
    tm = CB.torso_mass(solid_mat)
    well = CB.head_recess()
    if AT >= 2:
        skin = tm.copy()
        skin.data = tm.data.copy()
        PARTS["torso"] = part("torso plates", CB.torso_plates, skin, [well])
        bpy.data.objects.remove(skin, do_unlink=True)
        part("torso core", CB._core, tm, 0.12, [well], "Torso.core")
    else:
        part("torso mass", MS.carve, tm, [well])
    CB.hang([tm] + PARTS.get("torso", []), spine)
    part("helmet", CB.helmet, spine)
    if AT < 3:        # the masses the plates are not cut from, as boxes: read with the volume
        b = CB.on("Blocks", spine)
        for centre, size in (CF.STACK, CF.COOLING, CF.PAULDRON_COOLING):
            b[P].box(T(centre), size)
        b.done()
    # 3. the cannon: one rigid assembly on the carriage
    cb = CB.on("CannonBody", carriage, Matrix([list(r) for r in CF.cannon_frame(ELEV["right"])]))
    part("cannon", lambda: weapons_ballistic.chimera_cannon_120(cb, "L", reach=CF.CANNON["reach"], breech=CF.CANNON["breech"], inboard=CF.SHOULDER_R - CF.CANNON["x"]).done(bevel=0.03))
if AT >= 3:
    part("stack", CB.stack, spine)
    part("rear cooling", CB.rear_cooling, spine)
    part("pauldron cooling", CB.pauldron_cooling, spine)
    part("abdomen", CB.abdomen, spine)
    part("right shoulder", CB.shoulder_r, spine)
    # 4. the left arm and the legs
    part("upper arm", CB.upper_arm, upper, sl, elbow)
    _, fore_frame = part("forearm", CB.forearm, fore, elbow, wrist)
    part("fist", CB.fist, fore, fore_frame, (0.0, 0.0, (wrist - elbow).length + 0.5))
    gun = CB.on("AutocannonL", fore, Matrix(fore_frame) @ Matrix(((0, 0, -1, -1.08), (-1, 0, 0, -0.1), (0, 1, 0, 0.1), (0, 0, 0, 1))))      # the bore down the forearm, the gun on its outboard face
    part("autocannon", lambda: weapons_ballistic.chimera_autocannon(gun, "M").done())
    part("pelvis", CB.pelvis, pel, pel.matrix_world.translation)
    for side, leg in legs.items():
        sx = -1 if side == "L" else 1
        th, sh = leg["links"]
        s = side.lower()
        part(f"hip {side}", CB.hip, th, J[f"hip_{s}"], sx)
        part(f"thigh {side}", CB.thigh, th, J[f"hip_{s}"], J[f"knee_{s}"], sx)
        part(f"knee {side}", CB.knee, th, J[f"knee_{s}"], sx)
        part(f"shin {side}", CB.shin, sh, J[f"knee_{s}"], J[f"ankle_{s}"], sx)
        part(f"foot {side}", CB.foot, leg["foot"], J[f"ankle_{s}"], sx)
M.update()
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "LOW", round(lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "DEPTH", round(hi.y - lo.y, 2), "stage", STAGE, "build s", round(time.time() - t0, 1), flush=True)

# --- the joints report: the cannon's one axis ---------------------------------------------------------------------------
import brokkr_mesh_polish


def joints():
    if "FINISHED" not in bpy.ops.brokkr_kitbash.joints(object_name=pel.name):
        raise SystemExit("joints report refused")
    return json.loads(getattr(bpy.context.window_manager, brokkr_mesh_polish.RESULT))


def muzzle():
    M.update()
    return [round(c, 3) for c in carriage.matrix_world @ (carriage.matrix_world.inverted() @ Matrix([list(r) for r in CF.cannon_frame(ELEV["right"])]) @ Vector((0, CF.CANNON["reach"], -0.1)))]


standing = joints()
rows = {r["id"]: r for r in standing["joints"]}
below = [r["id"] for r in standing["joints"] if r["parent"] == "Cannon"]
MUZZLE0 = carriage.matrix_world.inverted() @ Matrix([list(r) for r in CF.cannon_frame(ELEV["right"])]) @ Vector((0, CF.CANNON["reach"], -0.1))
sweep = {}
for tag, e in (("low", CF.CANNON["limits"][0]), ("high", CF.CANNON["limits"][1]), *ELEV.items()):
    aim(e)
    M.update()
    sweep[tag] = {"elevation": e, "value": round(float(carriage["kit_roll"]), 3), "muzzle": [round(c, 3) for c in carriage.matrix_world @ MUZZLE0]}
aim(ELEV["right"])
report = {"standing": standing, "cannon": {"row": rows["Cannon"], "joints_below": below, "sweep": sweep, "arm_r_dof": 1 + len(below)},
          "root_world": [list(r) for r in pel.matrix_world], "count": len(standing["joints"]), "mechanisms": {r["id"]: r["mechanism"] for r in standing["joints"]}}
(OUT / "chimera_joints.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
print("JOINTS", len(standing["joints"]), "rows, rigid", standing["rigid"], "; cannon:", json.dumps(rows["Cannon"]), "; joints below the cannon:", below, flush=True)
assert not below, "the cannon carries a joint"

# --- the views ----------------------------------------------------------------------------------------------------------
cams, marks = CF.cameras(), CF.marks()
J["muzzle"] = Vector(sweep["right"]["muzzle"])
sk = {}
for tag in VIEWS:
    Jv = {**J, "muzzle": Vector(sweep[tag]["muzzle"])}
    names = [k for k in marks[tag]["joints"] if k in Jv]
    res = camsolve.project(cams[tag], [list(Jv[k]) for k in names]) - [marks[tag]["joints"][k] for k in names]
    rms = float((res ** 2).sum(1).mean() ** 0.5)
    sk[tag] = {"rms": rms, "projected": {k: [float(c) for c in camsolve.project(cams[tag], [list(Jv[k])])[0]] for k in names}}
    print(f"CAMERA {tag}: {len(names)} marked joints against the build's, rms {rms:.1f} px; worst " + ", ".join(f"{k} {math.hypot(*r):.0f}" for k, r in sorted(zip(names, res), key=lambda q: -math.hypot(*q[1]))[:3]), flush=True)
(OUT / "chimera_skeleton.json").write_text(json.dumps({"world": {k: list(v) for k, v in J.items()}, "views": sk}, indent=1), encoding="utf-8")
if os.environ.get("MECH_LINEUP"):          # the lineup card (lineup.py): the hero view's stance, the cannon at the hero's elevation
    import lineup
    aim(ELEV["hero"])
    M.update()
    feet = {s: [o for o in (leg["foot"], *leg["foot"].children_recursive) if o.type == "MESH" and not o.hide_render] for s, leg in legs.items()}
    lineup.run("Chimera", "heavy", feet, feet["L"], roots=[pel], preset="paladin", paint_args={"legibility": 1.5}, fit_card=True)
    raise SystemExit(0)
if os.environ.get("CHIMERA_NO_RENDER"):
    raise SystemExit(0)
rig, cam, centre, radius = M.stage_field(8 if QUICK else int(os.environ.get("MECH_SAMPLES", 48)))
scene = bpy.context.scene
W = {"hero": 1170 if QUICK else 1755, "front": 660 if QUICK else 990, "rear": 660 if QUICK else 990, "right": 795 if QUICK else 1190, "left": 582 if QUICK else 870}
PCROP = {"hero": [355, 0, 575, 220], "front": [700, 15, 800, 115], "rear": [808, 15, 890, 115], "left": [845, 322, 950, 415]}
only = os.environ.get("CHIMERA_VIEWS", ",".join(VIEWS)).split(",")
pauldron = lambda o: o.name.startswith(("Pauldron", "PauldronCooling"))  # noqa: E731
for tag in VIEWS:
    if tag not in only:
        continue
    aim(ELEV[tag])
    M.update()
    M.silhouette(rig, cam, radius, 0, 0, OUT / f"{STAGE}_sil_{tag}.png", (cams[tag]["box"][2] - cams[tag]["box"][0], 0), solved=cams[tag])
    if QUICK:
        M.preview(rig, cam, cams[tag], OUT / f"{STAGE}_{tag}.png", W[tag])
    else:
        under = [o for o in scene.objects if o.get("stage") and not o.hide_render] if cams[tag]["C"][2] < 0.5 else []    # an elevation's camera that solved to below the ground would see the ground's underside
        for o in under:
            o.hide_render = True
        if under:
            scene.render.film_transparent, scene.render.image_settings.color_mode = True, "RGBA"
        M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_{tag}.png", (W[tag], W[tag]), solved=cams[tag])
        if tag in PCROP and AT >= 2:
            M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_pauldronfull_{tag}.png", (900, 900), solved=cams[tag], box=PCROP[tag])
        for o in under:
            o.hide_render = False
        if under:
            scene.render.film_transparent = False
    if tag in PCROP:
        meshes = [o for o in scene.objects if o.type in ("MESH", "CURVE", "FONT") and not o.get("stage") and not o.hide_render]
        for o in meshes:
            o.hide_render = not pauldron(o)
        M.preview(rig, cam, cams[tag], OUT / f"{STAGE}_pauldron_{tag}.png", 900, PCROP[tag])
        for o in meshes:
            o.hide_render = False
if STAGE == "full" and not QUICK and not os.environ.get("CHIMERA_NO_EDGES"):        # the creases and contours the hero camera sees, for the flow-line sheet (the cannon still at the hero's elevation)
    aim(ELEV["hero"])
    M.update()
    armour = lambda name: not name.endswith((".machine", ".steel", ".rubber", ".gunmetal")) and not name.startswith(("Leg", "Pelvis", "Waist", "Spine", "Cannon", "UpperArmL", "ForearmL"))  # noqa: E731
    (OUT / f"{STAGE}_edges_hero.json").write_text(json.dumps(M.built_edges(cams["hero"], keep=armour)), encoding="utf-8")
    print("edges s", round(time.time() - t0, 1), flush=True)
aim(ELEV["right"])
M.update()
if STAGE == "full" and not os.environ.get("CHIMERA_NO_CLOSE"):      # the insets' subjects, each from about where its inset looks
    pa = Vector(CF.PAULDRON["at"])
    for name, target, span, az, el in (("cockpit", Vector(CF.HEAD["at"]) + Vector((0, 0.3, -0.2)), 1.5, 28, 2), ("cannon", Vector((CF.CANNON["x"], 2.8, 8.4)), 3.4, -62, 4),
                                       ("pauldron", pa + Vector((0, 0, 0.0)), 2.9, 52, 8), ("cooling", Vector((-0.8, -2.5, 10.5)), 3.0, 180, 0),
                                       ("leg_right", Vector((J["ankle_r"].x, 0.6, 2.2)), 3.2, -75, 6), ("leg_left", Vector((J["knee_l"].x, 0.3, 3.6)), 3.4, 12, 4)):
        if QUICK:
            scene.render.engine = "BLENDER_WORKBENCH"
        M.closeup(rig, cam, target, span, az, el, OUT / f"{STAGE}_close_{name}.png", (700, 700))
if not os.environ.get("CHIMERA_NO_TURNS"):
    for az in ((35,) if QUICK else (35, 90, 180, -60)):
        if QUICK:
            scene.render.engine = "BLENDER_WORKBENCH"
        M.shot(rig, cam, radius, az, 6.0, OUT / f"{STAGE}_turn_{az:+04d}.png", (800, 800) if QUICK else (1100, 1100), margin=0.8, lens=85.0)
    if STAGE == "full" and not QUICK:
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "chimera.blend"))
print("total s", round(time.time() - t0, 1))
