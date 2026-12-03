"""WYVERN: the concept sheet images/35.webp and its design prompt (batch3-design-prompts.md, ruling
aetheria-release:ruling:concept-prompt-is-design-intent). A first build by the mass-first method.

Order (mech-pass2-common): the character is the wings, built first and alone (wyvern_wingbench.py, wings.py over
bodyplan.folding_limb: kit joints wing_bearing, wing_spread, wing_fold with limits and the deployment diagram's three
poses); then the torso as one closed mass (massing.py, wyvern_body.py), its wells, its plates; then the rest.

Where the sheet and the prompt disagree the prompt is the intent and the inset gives the look:
  legs               the sheet draws a two-link leg; the prompt says long and digitigrade: three links (bodyplan.legs)
  missile batteries  the sheet sets them on the wing's front face; the prompt beneath the wing roots, in housings
  jump units         the sheet shows one LEG PROPULSION UNIT inset and none in the views; the prompt: in the calves
  wing nozzles       the sheet hangs pods under the wing; the prompt: integrated: three bells in the wing's aft
                     structure, firing past the trailing edge
  radiators          not legible on the sheet; the prompt: recessed radiator surfaces: louvred recesses cut in the
                     upper sections
  chest projector    the views draw a lens on a boss; the prompt: in a deep cylindrical socket with reinforcement
                     and cooling channels (weapons_energy.wyvern_particle_projector)
  forearm lasers     the inset shows one forearm; the prompt: each forearm

WYVERN_STAGE: wings (the wings on a bare frame), mass (legs, the solid torso and head, wings), full (default).
WYVERN_POSE: stowed, mid, spread (default: the elevations' pose) or hero (the hero view's). MECH_QUICK renders by Workbench. Writes under MECH_OUT/wyvern/."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import bodyplan
import camsolve
import feet
import massing as MS
import wings as W
import wyvern_body as B
import weapons_energy
import importlib.util
_spec = importlib.util.spec_from_file_location("reference_core", M.SURFACE / "brokkr_reference" / "core.py")      # brokkr_reference's arithmetic: numpy only
RC = importlib.util.module_from_spec(_spec)
sys.modules["reference_core"] = RC
_spec.loader.exec_module(RC)
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
M.cache_kits()
F, T = M.frame_at, Matrix.Translation
STAGES = ("wings", "mass", "full")
STAGE = os.environ.get("WYVERN_STAGE", "full")
AT = STAGES.index(STAGE)
QUICK = bool(os.environ.get("MECH_QUICK"))
POSE = os.environ.get("WYVERN_POSE", "spread")
OUT = Path(os.environ["MECH_OUT"]) / "wyvern"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)
SIDES = (("L", -1), ("R", 1))
HERO_LENS = float(os.environ.get("WYVERN_HERO_LENS", 35.0))


def put(name, fn, host, to_host, **kw):
    build = M.Build(name, host, to_host)
    fn(build, **kw)
    return build.done()


def record(obj, lo, hi, mechanism):
    """A joint record about the roll the part stands at: lo and hi degrees either way."""
    roll = float(obj["kit_roll"])
    bpy.ops.brokkr_kitbash.joint(object_name=obj.name, record=json.dumps({"limits": [roll + lo, roll + hi], "mechanism": mechanism}))


# --- the legs: three links, digitigrade (bodyplan.legs) -------------------------------------------------------------------
SK = bodyplan.solve("wyvern", view="front", extra=("wing_root", "wing_tip"))
J = {k: Vector(v) for k, v in SK["joints"].items()}
hip, ankle = J["hip"], J["ankle"]
PIN, CROSS = 0.1, 0.3
lean = (ankle.x - hip.x) / (hip.y - ankle.y)
k = 1 / math.cos(math.atan(lean))
drop = hip.y - ankle.y
# heights of the knee and the hock as shares of the drop from hip to ankle, and how far each joint stands before the hip
SHARE = (0.4, 0.76)
DEPTH = {"L": (0.9, -0.55, 0.1), "R": (1.05, -0.35, 0.35)}
segs = (SHARE[0] * drop, (SHARE[1] - SHARE[0]) * drop, (1 - SHARE[1]) * drop)
aims = {}
for side, (ky, hy, ay) in DEPTH.items():
    aims[side] = [(0, ky, -segs[0]), (0, hy - ky, -segs[1]), (0, ay - hy, -segs[2])]
ky, hy, ay = DEPTH["L"]
W1, W2, W3 = 0.7, 0.55, 0.4
CFG = dict(pelvis=dict(span=2 * (hip.x - 0.4 - 0.5 * W1), ring_r=0.42, top_r=0.5, depth=0.9, height=2 * (J["waist"].y - hip.y)), hip_h=0.4, pin_r=PIN, waist_h=0.14, hip_cant=math.degrees(math.atan(lean)),
           links=[(k * math.hypot(segs[0], ky), W1, 0.7), (k * math.hypot(segs[1], hy - ky), W2, 0.55), (k * math.hypot(segs[2], ay - hy), W3, 0.4)], leg_aims=aims)
body = {}
if AT >= 1:
    body = bodyplan.legs(CFG)
    pel, legs = body["pelvis"], body["legs"]
    FOOT = (1.6, 2.2, ankle.y - CROSS)
    for side, sx in SIDES:
        leg = legs[side]
        th, sh, mt = leg["links"]
        cross = M.attach(M.place("cross", f"Leg{side}.Cross", mat="machine", drop=CROSS, width=0.8 * W3, pin_r=PIN), "tongue", mt, "clevis")
        M.aim_roll(cross, (0, 0, 1), (0, 0, -1))
        foot = feet.wyvern_landing(f"Foot{side}", None, width=FOOT[0], length=FOOT[1], drop=FOOT[2], pin_r=PIN)
        M.attach(foot.core, "tongue_roll", cross, "clevis")
        M.aim_roll(foot.core, (0, 0, 1), (0, 0, -1))
        foot.done()
        leg["foot"], leg["cross"] = foot, cross
        for obj, lo, hi, mech in ((sh, -50, 40, "knee"), (mt, -45, 45, "hock"), (cross, -35, 35, "ankle_pitch"), (foot.core, -15, 15, "ankle_roll")):
            record(obj, lo, hi, mech)
        try:
            record(th, -40, 60, "hip_pitch")
        except RuntimeError as error:
            print(f"HIP Leg{side}: the kit writes no record on the hip:", str(error).strip().splitlines()[-1][:200], flush=True)
        L1, L2, L3 = (c[0] for c in CFG["links"])
        put(f"Thigh{side}", B.thigh, th, M.seat(th, (0, 0, 0.5 * L1), outboard=1, side=sx), L=L1)
        put(f"Shin{side}", B.shin, sh, M.seat(sh, (0, 0, 0.5 * L2), outboard=1, side=sx), L=L2)
        put(f"Cannon{side}", B.cannon_bone, mt, M.seat(mt, (0, 0, 0.5 * L3), outboard=1, side=sx), L=L3)
    put("PelvisArmour", B.pelvis, pel, Matrix.Identity(4))
    lo, _ = M.bounds()
    pel.location.z -= lo.z
    M.update()
    M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal"})
    WAIST = M.sockets(body["waist"])["top"].translation.copy()
else:
    WAIST = Vector((0, 0, J["waist"].y + 0.14))
FR = T(WAIST)
print("WAIST", [round(c, 3) for c in WAIST], "legs s", round(time.time() - t0, 1), flush=True)

# --- the wings: the character, built before the torso -----------------------------------------------------------------------
AXIS = (0.0, -math.cos(math.radians(25)), -math.sin(math.radians(25)))
BEARING = (1.55, -1.0, 3.1)      # in the torso's frame
wing = {side: W.wing(f"Wing{side}", None, FR @ Vector((sx * BEARING[0], BEARING[1], BEARING[2])), AXIS, sx) for side, sx in SIDES}
print("wings s", round(time.time() - t0, 1), flush=True)

# --- the torso and head: mass first ------------------------------------------------------------------------------------------
arms = {}
if AT >= 1:
    solid_mat = "khaki" if AT < 2 else B.CORE
    mass, helm = B.torso_mass(FR, solid_mat), B.helmet_mass(FR, solid_mat)
if AT >= 2:
    cuts = [B.projector_cut(FR), B.cockpit_cut(FR)]
    B.torso_plates(mass, cuts[:1])
    B.helmet_plates(helm, cuts[1:])
    B.core_of(mass, 0.1, cuts[:1])
    B.core_of(helm, 0.08, cuts[1:])
    B.canopy(FR)
    B.dorsal_yoke(FR, *BEARING)
    b = M.Build("Projector", None, FR @ T(B.PROJECTOR))
    weapons_energy.wyvern_particle_projector(b, size="M", r=B.PROJECTOR_R)
    b.done()
    import jointlib as JL
    import hands
    for side, sx in SIDES:
        at = (sx * 1.72, 0.3, 2.2)
        B.shoulder(FR, sx, at)
        limb = bodyplan.folding_limb(f"Arm{side}", None, FR @ Vector(at), (0, -1, 0), sx, {"rest": {"droop": 80.0, "sweep": -6.0, "fold": -24.0 if side == "L" else -38.0}, "raised": {"droop": 20.0, "sweep": -60.0, "fold": -100.0},
                                                                                         "back": {"droop": 88.0, "sweep": 25.0, "fold": 0.0}},
                                     rest="rest", limb="arm", r=0.3, depth=0.2, pin_r=0.1, hinge_r=0.06, reach=0.3, drop=0.12, knuckle_w=0.5, spars=((1.85, 0.3, 0.24), (1.5, 0.26, 0.2)),
                                     mechanisms=("shoulder_roll", "shoulder_pitch", "elbow"), margins={"bearing": (5.0, 5.0), "spread": (5.0, 5.0)})
        s0, s1 = limb["spars"]
        f0, f1 = limb["frames"]
        put(f"UpperArm{side}", B.upper_arm, s0, f0, L=1.85)
        to_arm = Matrix(((0, 1, 0, 0.12), (0, 0, 1, 0), (1, 0, 0, 0), (0, 0, 0, 1)))      # the weapon's beam (+y) down the forearm, its back (+z) to the forearm's front
        put(f"Laser{side}", weapons_energy.wyvern_forearm_laser, s1, f1 @ to_arm, size="M", length=1.25)
        M.update()
        m = Matrix(((0, 0, -1, 1.38), (-1, 0, 0, -0.3), (0, 1, 0, 0), (0, 0, 0, 1)))        # the hand: hanging on down the forearm, behind the emitter
        rig = JL.Rig(f"Hand{side}", s1.matrix_world @ f1 @ m @ Matrix.Scale(0.8, 4), 0.0, 100.0)
        hands.manipulator(rig, 55.0)
        for obj in rig.done():
            obj.parent = s1
            obj.matrix_parent_inverse = s1.matrix_world.inverted()
        arms[side] = limb
    M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal"})
    for name in list(M.FOLDED):          # every finished shell frozen (docs/kitbash.md, Freezing)
        obj = bpy.data.objects.get(name)
        if obj is not None and obj.modifiers and not obj.get("kit_frozen"):
            try:
                bpy.ops.brokkr_kitbash.freeze(object_name=name)
            except RuntimeError as error:
                print("FREEZE", name, str(error).strip().splitlines()[-1][:160], flush=True)
M.update()
for limb in wing.values():
    limb["chain"].pose(POSE)
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "LOW", round(lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "DEPTH", round(lo.y, 2), round(hi.y, 2), "stage", STAGE, "pose", POSE, "build s", round(time.time() - t0, 1), flush=True)
for name, c in W.CAGES.items():
    print("CAGE-SUMMARY", name, json.dumps(c), flush=True)

# --- joints: the kit's report, the world's joints, the cameras ---------------------------------------------------------------
report = {}
for side, limb in {**{f"Wing{s}": l for s, l in wing.items()}, **{f"Arm{s}": l for s, l in arms.items()}}.items():
    ch = limb["chain"]
    report[side] = {"kit": ch.report(limb["bearing"]), "poses": {key: {**{p: round(v, 2) for p, v in j["rolls"].items()}, "limits": [round(j["lo"], 2), round(j["hi"], 2)], "mechanism": j["mechanism"]} for key, j in ch.joints.items()}}
if body:
    for side, leg in body["legs"].items():       # the hip's ring is seated loose on its wedge (mechlib.canted_hip), so each leg is a kit tree of its own
        bpy.ops.brokkr_kitbash.joints(object_name=leg["slew"].name)
        report[f"Leg{side}"] = {"kit": json.loads(getattr(bpy.context.window_manager, "brokkr_mesh_polish_result"))}
rows = [r for v in report.values() for r in v["kit"]["joints"]]
mechs = {}
for r in rows:
    mechs[r["mechanism"]] = mechs.get(r["mechanism"], 0) + 1
print("JOINTS", len(rows), "kit joints;", json.dumps(mechs), "; without limits:", sum(1 for r in rows if not r["limits"]), flush=True)
(OUT / f"wyvern_joints_{STAGE}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")

world = {}
for side, limb in wing.items():
    s = side.lower()
    world[f"wing_root_{s}"] = list(limb["bearing"].matrix_world.translation)
    tip = limb["spars"][1]
    world[f"wing_tip_{s}"] = list(tip.matrix_world @ (limb["frames"][1] @ Vector((float(json.loads(tip["kit_params"])["length"]), 0.3, W.lead(7.0)))))
if body:
    world["waist"] = list(body["waist"].matrix_world.translation)
    for side, leg in body["legs"].items():
        s = side.lower()
        world[f"hip_{s}"] = list(leg["links"][0].matrix_world.translation)
        world[f"knee_{s}"] = list(M.sockets(leg["links"][0])["clevis"].translation)
        world[f"hock_{s}"] = list(M.sockets(leg["links"][1])["clevis"].translation)
        world[f"ankle_{s}"] = list(M.sockets(leg["links"][-1])["clevis"].translation)
for side, limb in arms.items():
    s = side.lower()
    world[f"shoulder_{s}"] = list(limb["bearing"].matrix_world.translation)
    world[f"elbow_{s}"] = list(M.sockets(limb["spars"][0])["clevis"].translation)
    world[f"wrist_{s}"] = list(M.sockets(limb["spars"][1])["clevis"].translation)
if AT == 1:      # the arms are not built yet: their joints stand where the skeleton has them
    for side, sx in SIDES:
        s = side.lower()
        for key in ("shoulder", "elbow", "wrist"):
            world[f"{key}_{s}"] = [sx * J[key].x, 0.0, J[key].y]
spec = json.loads((Path(__file__).resolve().parent / "concepts.json").read_text(encoding="utf-8"))["wyvern"]
views = spec["skeleton"]["views"]
CAMS_FILE = Path(__file__).resolve().parent / "wyvern_cameras.json"
cams = {}
if AT >= 1 and (os.environ.get("WYVERN_SOLVE") or not CAMS_FILE.exists()):
    import numpy as np

    def framed(view, azimuth, lens, eye, height):
        """A level camera at `azimuth` round the figure and `eye` metres up, of a held lens, set by the view's own framing: its distance
        and pitch are the ones that draw the ground under the figure at the view's ground line and the figure's top at its top line;
        the principal point's u puts the waist where it is marked."""
        box = view["box"]
        f, a = lens * (box[2] - box[0]) / 36.0, math.radians(azimuth)
        c = [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2]

        def cam_at(d, pitch):
            return {"C": [-d * math.sin(a), d * math.cos(a), eye], "R": camsolve._rotation(a + math.pi, pitch, 0.0).tolist(), "f": f, "c": list(c), "box": list(box)}

        def pitch_for(d):
            lo_p, hi_p = -1.2, 1.2
            for _ in range(60):
                mid = (lo_p + hi_p) / 2
                if camsolve.project(cam_at(d, mid), [[0, 0, 0]])[0][1] < view["ground"]:
                    lo_p = mid          # pitching up moves the ground down the frame
                else:
                    hi_p = mid
            return (lo_p + hi_p) / 2
        lo_d, hi_d = 3.0, 600.0
        for _ in range(60):
            d = math.sqrt(lo_d * hi_d)
            if camsolve.project(cam_at(d, pitch_for(d)), [[0, 0, height]])[0][1] < view["top"]:
                lo_d = d                # too near: the figure is taller than the view draws it
            else:
                hi_d = d
        cam = cam_at(d, pitch_for(d))
        cam["c"][0] += view["joints"]["waist"][0] - camsolve.project(cam, [world["waist"]])[0][0]
        cam.update(azimuth=azimuth, distance=d, lens=lens, unit=1024, elevation=math.degrees(math.atan2(eye - 0.5 * height, d)))
        return cam

    def rms_of(cam, marks):
        names = [key for key in marks if key in world]
        res = camsolve.project(cam, [world[key] for key in names]) - np.array([marks[key] for key in names])
        return float((res ** 2).sum(1).mean() ** 0.5)
    lo_b, hi_b = M.bounds()
    for tag, view in views.items():
        marks = {key: v for key, v in view["joints"].items() if not key.startswith("wing_")}
        if tag == "hero":
            # The hero camera is framed, not solved. The marked joints of a standing figure lie near one plane: brokkr_reference's solve
            # left the lens open (457 mm from 203 m unheld) and, with the lens held, landed on azimuth +26 at 40 mm and -22 at 85 mm, at
            # 28 and 30 px either way. So: the eye at the height the marked horizon gives (the soldiers' heads lie on it: head height),
            # distance and pitch from the figure's own top and ground lines, and azimuth and lens from a scan scored on the marked joints.
            eye = float(os.environ.get("WYVERN_EYE", 1.6))
            scan = sorted((rms_of(framed(view, az, lens, eye, hi_b.z), marks), az, lens) for az in range(-40, 41, 5) for lens in (28.0, 35.0, 50.0, 70.0, 100.0))
            print("HERO-SCAN best five (rms px, azimuth, lens):", [(round(r, 1), az, lens) for r, az, lens in scan[:5]], "; best with the camera to the mech's left:", next((round(r, 1), az, lens) for r, az, lens in scan if az > 0),
                  "; to its right:", next((round(r, 1), az, lens) for r, az, lens in scan if az < 0), flush=True)
            # The scan is flat (30 px from -10 to +10 degrees, any lens): the marks do not choose. The sheet does: the mech's left wing is
            # drawn the larger and its keel runs to the image's left, so the camera stands to the mech's left; the wide, low look is a short lens.
            az, lens = float(os.environ.get("WYVERN_HERO_AZ", 15.0)), HERO_LENS
            cams[tag] = framed(view, az, lens, eye, hi_b.z)
            cams[tag]["rms"] = rms_of(cams[tag], marks)
            c = cams[tag]
            print(f"CAMERA-FRAMED hero: {len(marks)} marks, rms {c['rms']:.1f} px ({100 * c['rms'] / (view['ground'] - view['top']):.1f}% of the figure); lens {c['lens']:.0f} mm, {c['distance']:.1f} m off, azimuth {c['azimuth']:.1f}; "
                  f"eye {c['C'][2]:.2f} m up; horizon at v {camsolve.horizon_v(c):.0f} (marked {view['horizon']})", flush=True)
            continue
        if tag == "rear":       # framed as the hero is: solved square-on, its camera stood 6 m under the ground looking up (11 joints near one plane)
            cams[tag] = framed(view, 180.0, 200.0, 5.5, hi_b.z)
            cams[tag]["rms"] = rms_of(cams[tag], marks)
            print(f"CAMERA-FRAMED rear: {len(marks)} marks, rms {cams[tag]['rms']:.1f} px; lens 200 mm, {cams[tag]['distance']:.1f} m off, eye 5.5 m up", flush=True)
            continue
        cams[tag] = RC.solve(world, marks, view["box"], model="square", lens=200.0)        # brokkr_reference's solve (the promoted camsolve), the lens held long: an elevation
        cams[tag]["unit"] = 1024
        c = cams[tag]
        print(f"CAMERA-SOLVE {tag}: {len(marks)} marks, rms {c['rms']:.1f} px ({100 * c['rms'] / (view['ground'] - view['top']):.1f}% of the figure), worst {c['worst'][0]} {c['worst'][1]:.0f}; lens {c['lens']:.0f} mm, {c['distance']:.1f} m off, "
              f"azimuth {c['azimuth']:.1f}, elevation {c['elevation']:.1f}", flush=True)
    if STAGE == "full" and POSE == "spread":
        CAMS_FILE.write_text(json.dumps(cams, indent=1), encoding="utf-8")
elif CAMS_FILE.exists():
    cams = json.loads(CAMS_FILE.read_text(encoding="utf-8"))
skel = {"world": {key: [float(c) for c in v] for key, v in world.items()}, "views": {}}
for tag, cam in cams.items():
    names = [key for key in views[tag]["joints"] if key in world]
    res = camsolve.project(cam, [world[key] for key in names]) - [views[tag]["joints"][key] for key in names]
    bodyn = [i for i, key in enumerate(names) if not key.startswith("wing_")]
    rms = float((res[bodyn] ** 2).sum(1).mean() ** 0.5)
    skel["views"][tag] = {"rms": rms, "projected": {key: [float(c) for c in camsolve.project(cam, [world[key]])[0]] for key in names}, "residuals": {key: [float(a), float(b_)] for key, (a, b_) in zip(names, res)}}
    print(f"CAMERA {tag}: {len(bodyn)} body joints rms {rms:.1f} px; wing marks " + ", ".join(f"{key} {math.hypot(*r):.0f}" for key, r in zip(names, res) if key.startswith("wing_")), flush=True)
(OUT / f"wyvern_skeleton_{STAGE}.json").write_text(json.dumps(skel, indent=1), encoding="utf-8")

# --- paint, stage, views -------------------------------------------------------------------------------------------------------
import paint
if not QUICK:
    paint.apply("mcr3", ground=0.0, roles={"canopy": None} if False else None)
rig, cam, centre, radius = M.stage_field(8 if QUICK else int(os.environ.get("MECH_SAMPLES", 32)))
scene = bpy.context.scene
tagp = STAGE if POSE == "spread" else f"{STAGE}_{POSE}"
WID = {"hero": 1245, "front": 600, "rear": 620}
VIEWS = os.environ.get("WYVERN_VIEWS", "hero,front,rear").split(",")
for tag in [v for v in VIEWS if v in cams]:
    w = WID[tag] if QUICK else int(WID[tag] * 1.6)
    if QUICK:
        M.preview(rig, cam, cams[tag], OUT / f"{tagp}_{tag}.png", w)
    else:
        M.silhouette(rig, cam, radius, 0, 0, OUT / f"{tagp}_sil_{tag}.png", (WID[tag], 0), solved=cams[tag])
        M.shot(rig, cam, radius, 0, 0, OUT / f"{tagp}_{tag}.png", (w, w), solved=cams[tag])
if STAGE == "full" and POSE == "hero" and "hero" in cams and not os.environ.get("WYVERN_NO_EDGES"):
    armour = lambda name: not name.endswith((".machine", ".steel", ".rubber", ".seat", ".eye", ".ram", ".soft")) and not name.startswith(("Hand", "Foot"))  # noqa: E731
    (OUT / "full_hero_edges_hero.json").write_text(json.dumps(M.built_edges(cams["hero"], keep=armour)), encoding="utf-8")
    print("edges s", round(time.time() - t0, 1), flush=True)
if "hero" in cams and "crops" in VIEWS:
    for name, box, w in (("wing_l", [540, 20, 830, 360], 1100), ("wing_r", [0, 60, 360, 420], 1100), ("chest", [340, 20, 540, 300], 900), ("legs", [280, 250, 620, 600], 1000)):
        if QUICK:
            M.preview(rig, cam, cams["hero"], OUT / f"{tagp}_{name}.png", w, box)
        else:
            M.shot(rig, cam, radius, 0, 0, OUT / f"{tagp}_{name}.png", (w, w), solved=cams["hero"], box=box)
def workbench():
    scene.render.engine = "BLENDER_WORKBENCH"
    sh_ = scene.display.shading
    sh_.light, sh_.color_type, sh_.show_cavity, sh_.cavity_type = "STUDIO", "MATERIAL", True, "BOTH"
    scene.view_settings.view_transform, scene.view_settings.look, scene.view_settings.exposure = "Standard", "None", 1.2
    scene.render.film_transparent = True
    for o in scene.objects:
        if o.get("stage"):
            o.hide_render = True


def look(path, target, azimuth, elevation, dist, lens=60.0, size=(760, 640)):
    """A close view of a part: the camera `dist` from a world point, at mechlib.shot's azimuth and elevation."""
    a, e = math.radians(azimuth), math.radians(elevation)
    rig.rotation_euler = (0, 0, math.radians(180 + azimuth))
    M.update()
    target = Vector(target)
    pos = target + dist * Vector((-math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))
    cam.data.sensor_fit, cam.data.shift_x, cam.data.shift_y, cam.data.lens = "AUTO", 0.0, 0.0, lens
    cam.matrix_world = Matrix.Translation(pos) @ (target - pos).to_track_quat("-Z", "Y").to_matrix().to_4x4()
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.filepath = str(path)
    scene.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)
    print("RENDERED", path, flush=True)


if QUICK and ("turn" in VIEWS or "close" in VIEWS):
    workbench()
if "turn" in VIEWS:
    for az in [int(v) for v in os.environ.get("WYVERN_TURNS", "90,35,180,215,0").split(",")]:
        M.shot(rig, cam, radius, az, 8.0, OUT / f"{tagp}_turn_{az:03d}.png", (1000, 1000), margin=0.8, lens=85.0)
if "close" in VIEWS and STAGE == "full":
    wl, s0, f0 = wing["L"], wing["L"]["spars"][0], wing["L"]["frames"][0]
    on = lambda p: s0.matrix_world @ (f0 @ Vector(p))      # noqa: E731  a point of the left wing's inner panel
    legl = body["legs"]["L"]
    shin_mid = legl["links"][1].matrix_world @ Vector((0, 0, 0.5 * CFG["links"][1][0]))
    ank = legl["foot"].core.matrix_world.translation
    fore = arms["R"]["spars"][1]
    for name, target, az, el, dist in (("cockpit", FR @ Vector((0, 0.4, 3.75)), 28, 12, 6.0), ("projector", FR @ Vector(B.PROJECTOR), 24, 6, 5.0),
                                       ("forearm_laser", fore.matrix_world @ Vector((0, 0, 1.0)), -62, 4, 7.0), ("wing_bearing", wl["bearing"].matrix_world @ Vector((0, 0, -0.5)), 30, 12, 7.0),
                                       ("wing_battery", on((0.82, 0.5, W.trail(0.8) - 0.56)), 72, -6, 6.5), ("wing_nozzle", on((2.9, -0.2, -1.2)), 140, -22, 6.5),
                                       ("leg_propulsion", shin_mid, 150, -4, 6.5), ("ankle", ank + Vector((0, 0, 0.2)), 42, 6, 6.5), ("foot", ank + Vector((0, 0.3, -0.3)), 30, 16, 7.0),
                                       ("wing_structure", on((1.9, -0.4, 0.0)), 170, 4, 8.5)):
        look(OUT / f"close_{name}.png", target, az, el, dist)
if STAGE == "full" and POSE == "spread" and not QUICK:
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "wyvern.blend"))
print("total s", round(time.time() - t0, 1))
