"""MCR-3, second pass: the operator's concept sheet (images/25.webp) rebuilt mass first.

Kept from the first pass (nibu/fable-mcr3, f8ed553): the marks and traced lines (concepts.json "mcr3"), the
proportion skeleton (skeleton.py) and the two solved cameras (mcr3_cameras.json: the hero's eye held above the
ground and its pitch settled by the marked horizon; the rear drawn level), and the split the sheet's disagreeing
views were given: limb lengths from the REAR view, the torso's layout from the hero. Rebuilt: every part function
(mcr3_body.py, mcr3_parts.py). No kit skeleton stands under it: the joints are points, the limbs are frames on them.

The scale. The sheet's own number is 8.6 m. The first pass took it as the REAR view's height and built the hero's
compact torso on the rear view's legs, which stood 7.99 m. Here the build is drawn in the first pass's units (the
rear skeleton's: hip axis 4.80 up) and the finished figure is scaled by K so the launcher's top, the hero view's
highest marked point, stands 8.6 m up; the cameras are scaled with it, so they draw the same pixels.

The stance is the hero's: STANCE gives each leg's knee and ankle (wider than the hip, the right knee forward) and
how far its foot is turned out.

MCR3_STAGE stops early: line (the shoulder belt's masses alone: the character line), recess, plates, full (default).
MECH_QUICK renders by Workbench. Writes under MECH_OUT/mcr3/: <stem>_hero.png, <stem>_hero_rear.png, <stem>_sil_*.png,
<stem>_belt.png (the hero camera cropped to the belt), <stem>_edges_hero.json, <stem>_turn_*.png, mcr3_cameras.json
(the kept cameras at the build's scale, with the build's joints through them) and mcr3_skeleton.json; <stem> is the
stage, or mcr3 (q under MECH_QUICK) for the full build."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import skeleton
import massing as MS
import mcr3_body as MB
import mcr3_parts as MP
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
import joints as JT, jointlib as JL, hands as HD
import weapons_missile, weapons_ballistic, weapons_energy
F, T = M.frame_at, Matrix.Translation
STAGES = ("line", "recess", "plates", "full")
STAGE = os.environ.get("MCR3_STAGE", "full")
AT = STAGES.index(STAGE)
QUICK = bool(os.environ.get("MECH_QUICK"))
STEM = STAGE if AT < 3 else ("q" if QUICK else "mcr3")
OUT = Path(os.environ["MECH_OUT"]) / "mcr3"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)
HERE = Path(__file__).resolve().parent
SK = skeleton.solve("mcr3")
J = SK["joints"]
TURN = 12.0                                  # the torso on its waist, turned to the mech's left: the hero shows the right cheek (01) broad and the left one barely
BELT = (0.0, 0.1, 5.49)                      # the belt frame's origin: the chest's bottom edge
FR = Matrix.Rotation(math.radians(TURN), 4, "Z") @ T(BELT)
MIR = Matrix.Diagonal((-1.0, 1.0, 1.0, 1.0))
HIP, KNEE, ANKLE = J["hip"], J["knee"], J["ankle"]
# each leg's knee and ankle (x out from the middle, y before the hip's axis) and its foot's turn out, degrees: the hero's stance
STANCE = {"R": dict(knee=(1.13, 0.42), ankle=(1.32, 0.12), out=13.0), "L": dict(knee=(1.07, 0.2), ankle=(1.22, -0.1), out=17.0)}
SEATS = {}


def put(name, fn, to, **kw):
    """A component (mcr3_parts) or a library weapon at a frame in the world."""
    SEATS[name] = Matrix(to)
    build = M.Build(name, None, to)
    fn(build, **kw)
    return build.done()


def mechanism(name, fn, origin, angle, mirror=False, scale=1.0, **kw):
    """A joints.py or hands.py mechanism stood in the build: its rig's origin is `origin` (the hinge: x its axis, z up
    the parent limb), scaled and, for the left side, mirrored."""
    spec = JT.MECHS[fn.__name__]
    rig = JL.Rig(name, Matrix(origin) @ Matrix.Scale(scale, 4) @ (MIR if mirror else Matrix.Identity(4)), spec["lo"], spec["hi"])
    fn(rig, angle, **kw)
    M.update()
    rig.done()
    for note in rig.notes:
        print("MECHANISM", name, note)
    return rig


def limb(at, up, fwd=(0, 1, 0)):
    """A frame at a hinge: z along `up` (toward the parent limb), y `fwd` squared to it, x the pin."""
    z = Vector(up).normalized()
    y = (Vector(fwd) - z * Vector(fwd).dot(z)).normalized()
    m = Matrix((y.cross(z), y, z)).transposed().to_4x4()
    m.translation = Vector(at)
    return m


def aimed(at, along, up=(0, 0, 1)):
    """A weapon's frame: y down its bore (`along`), z as near `up` as that allows."""
    y = Vector(along).normalized()
    z = (Vector(up) - y * Vector(up).dot(y)).normalized()
    m = Matrix((y.cross(z), y, z)).transposed().to_4x4()
    m.translation = Vector(at)
    return m


def freeze():
    """brokkr_kitbash.freeze on every finished object that still has a live modifier: nothing built later evaluates
    its Booleans, wall and bevel again."""
    n = 0
    for o in bpy.context.scene.objects:
        if o.type == "MESH" and o.modifiers and "kit_frozen" not in o and not o.hide_render and all(m.show_viewport and m.show_render for m in o.modifiers):
            try:
                bpy.ops.brokkr_kitbash.freeze(object_name=o.name)
                n += 1
            except RuntimeError as error:
                print("FREEZE refused", o.name, str(error).strip()[:160], flush=True)
    print(f"FROZEN {n} objects at {time.time() - t0:.1f} s", flush=True)


# --- the upper body: the character line, then the mass, the wells, the plates --------------------------------------------
solid = MB.K if AT < 2 else MB.CORE
mass, chest, hood = MB.torso_mass(FR, solid)
pauldrons = {s: MB.pauldron_mass(FR, s, solid) for s in (-1, 1)}
if AT >= 1:
    W = MB.wells(FR)
    MS.carve(mass, [W["visor"], W["socket"], *W["bores"]])
    for s, pm in pauldrons.items():
        MS.carve(pm, [W["bores"][0 if s < 0 else 1]])
if AT >= 2:
    MB.torso_plates(chest, W["bores"] + [W["socket"]])
    MB.hood_plates(hood, [W["visor"]])
    for s, pm in pauldrons.items():
        skin = MB.pauldron_mass(FR, s)
        MB.pauldron_plates(skin, s)
        bpy.data.objects.remove(skin, do_unlink=True)
    MB.brow(FR)
    if not os.environ.get("MCR3_NO_DETAIL"):
        MB.detail()
    freeze()
for o in (chest, hood):
    bpy.data.objects.remove(o, do_unlink=True)
LAUNCHER = FR @ T((MB.PAULDRON[1]["at"][0] - 0.05, -0.4, MB.PAULDRON[1]["at"][2] + 0.5 * MB.PAULDRON[1]["h"] + 0.4))
TOP = LAUNCHER @ Vector((0, 0.6 * 0.75, 0.6 * 0.63))         # the middle of the launcher's top front edge: the hero view's highest marked point
K = SK["height"] / TOP.z
shoulder = {s: FR @ Vector((MB.PAULDRON[s]["at"][0], MB.SHOULDER[1], MB.SHOULDER[2])) for s in (-1, 1)}
hip = {s: Vector((s * HIP[0], 0.0, HIP[1])) for s in (-1, 1)}
knee = {s: Vector((s * STANCE[t]["knee"][0], STANCE[t]["knee"][1], KNEE[1])) for s, t in ((-1, "L"), (1, "R"))}
ankle = {s: Vector((s * STANCE[t]["ankle"][0], STANCE[t]["ankle"][1], ANKLE[1])) for s, t in ((-1, "L"), (1, "R"))}
turn_dir = lambda v: FR.to_3x3() @ Vector(v)                                                      # noqa: E731
elbow = {1: shoulder[1] + turn_dir((0.1, -0.85, -1.05)), -1: shoulder[-1] + turn_dir((-0.12, -0.25, -1.4))}
GUN = turn_dir((0.3, 0.6, -0.74)).normalized()                # the way the autocannon points: down, forward and out, as the hero draws it
FORE = turn_dir((-0.2, 0.42, -0.88)).normalized()              # the left forearm, swung forward and out
wrist = {-1: elbow[-1] + FORE * 1.2}
if AT >= 3:
    host = bpy.data.objects.new("Torso", None)
    bpy.context.scene.collection.objects.link(host)
    host.matrix_world = FR
    M.update()
    for s in (-1, 1):
        MB.shoulder_drum(FR, s)
    MB.exchangers(FR)
    MB.abdomen(FR, drop=BELT[2] - HIP[1] - 0.2)
    MB.back(FR, drop=BELT[2] - HIP[1] - 0.2)
    MB.marks(FR, host)
    put("Launcher", weapons_missile.mcr3_launcher, LAUNCHER @ Matrix.Scale(0.6, 4))
    pl = MB.PAULDRON[-1]["at"]
    put("AmmoBox", weapons_missile.mcr3_ammo_box, FR @ T((pl[0], pl[1] + 0.65, pl[2])) @ Matrix.Scale(0.7, 4), cells=1)
    freeze()

    # --- pelvis and legs: frames on the joints -----------------------------------------------------------------------
    put("Pelvis", MP.pelvis, T((0, 0, HIP[1])))
    for s, tag in ((-1, "L"), (1, "R")):
        out = math.radians(STANCE[tag]["out"])
        fwd = Vector((s * math.sin(out), math.cos(out), 0.0))
        t_up, s_up = hip[s] - knee[s], knee[s] - ankle[s]
        side = MIR if s < 0 else Matrix.Identity(4)
        pitch = lambda up: math.degrees(math.atan2(-up.dot(fwd), up.z))                           # noqa: E731
        splay = math.degrees(math.atan2(s * (knee[s].x - hip[s].x), -(knee[s].z - hip[s].z)))
        mechanism(f"Hip{tag}", JT.rotary_hip, T((s * (HIP[0] - 0.52), 0.0, HIP[1])), pitch(t_up), mirror=s < 0, splay=splay)
        put(f"Thigh{tag}", MP.thigh, limb(hip[s], t_up, fwd) @ side, length=t_up.length)
        mechanism(f"Knee{tag}", JT.lobster_knee, limb(knee[s], t_up, fwd), pitch(s_up) - pitch(t_up), mirror=s < 0, scale=1.25)
        put(f"Shin{tag}", MP.shin, limb(knee[s], s_up, fwd) @ side, length=s_up.length)
        mechanism(f"Ankle{tag}", JT.ankle_strut, limb(ankle[s], s_up, fwd), -pitch(s_up), mirror=s < 0, scale=1.15)
        for o in [o for o in bpy.context.scene.objects if o.name.startswith(f"Ankle{tag}.foot.olive")]:      # the library's foot wedges: foot() is this mech's foot, and stands turned out
            bpy.data.objects.remove(o, do_unlink=True)
        put(f"Foot{tag}", MP.foot, limb((ankle[s].x, ankle[s].y, 0.0), (0, 0, 1), fwd) @ side, ankle=ANKLE[1])
    freeze()

    # --- arms and weapons ----------------------------------------------------------------------------------------------
    for s, tag in ((-1, "L"), (1, "R")):
        side = MIR if s < 0 else Matrix.Identity(4)
        up = shoulder[s] - elbow[s]
        put(f"UpperArm{tag}", MP.upper_arm, limb(shoulder[s], up) @ side, length=up.length)
        put(f"Elbow{tag}", MP.elbow, limb(elbow[s], up))
    put("ForearmR", MP.forearm, limb(elbow[1], -GUN), length=0.8)
    gun = aimed(elbow[1] + GUN * 0.55, GUN) @ Matrix.Scale(0.72, 4)
    put("Autocannon", weapons_ballistic.mcr3_autocannon, gun, chute=False)
    pr = MB.PAULDRON[1]
    hoop_top = FR @ Vector((pr["at"][0] + 0.3, pr["at"][1] - 0.3, pr["at"][2] - 0.5 * pr["h"] - 0.1))
    put("FeedHoop", MP.feed_hoop, Matrix.Identity(4), start=gun @ Vector((0.5, 0.75, 0.2)), end=hoop_top, out=turn_dir((1.0, -0.35, 0.0)))
    put("ForearmL", MP.forearm, limb(elbow[-1], -FORE) @ MIR, length=1.2)
    put("Emitter", weapons_energy.mcr3_laser_emitter, aimed(elbow[-1] + FORE * 0.62, FORE) @ Matrix.Scale(0.5, 4))
    mechanism("HandL", HD.gripper, limb(wrist[-1] + FORE * 0.1, -FORE), 55.0)
    freeze()
for o in list(bpy.context.scene.objects):
    if o.name.endswith(".cut"):
        bpy.data.objects.remove(o, do_unlink=True)
M.update()
M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal", "olive": "khaki"})   # the libraries' olive plates take the sheet's one armour colour

# --- the scale: the whole figure, so the launcher's top stands at the sheet's 8.6 m -------------------------------------
root = bpy.data.objects.new("MCR3", None)
bpy.context.scene.collection.objects.link(root)
M.update()
for o in list(bpy.context.scene.objects):
    if o is not root and o.parent is None:
        o.parent = root
        o.matrix_parent_inverse = Matrix.Identity(4)
root.scale = (K, K, K)
M.update()
lo, hi = M.bounds()
if AT >= 3:
    root.location.z = -lo.z
    M.update()
    lo, hi = M.bounds()
print("SCALE", round(K, 4), "launcher top", round(TOP.z * K + root.location.z, 2), "HEIGHT with whips", round(hi.z, 2), "WIDTH", round(hi.x - lo.x, 2), "stage", STAGE, "build s", round(time.time() - t0, 1), flush=True)
M.tops()

# --- the kept cameras, at the build's scale ------------------------------------------------------------------------------
import camsolve
world = {"waist": Vector((0, 0, J["waist"][1])), "top": TOP}
for s, t in ((-1, "l"), (1, "r")):
    world.update({f"hip_{t}": hip[s], f"knee_{t}": knee[s], f"ankle_{t}": ankle[s], f"shoulder_{t}": Vector((shoulder[s].x, shoulder[s].y, J["shoulder"][1])), f"elbow_{t}": elbow[s],
                  f"sole_{t}": Vector((ankle[s].x, ankle[s].y, 0.0))})
    fwd = Vector((s * math.sin(math.radians(STANCE[t.upper()]["out"])), math.cos(math.radians(STANCE[t.upper()]["out"])), 0.0))
    world[f"toe_{t}"] = Vector((ankle[s].x, ankle[s].y, 0.0)) + fwd * MP.TOE
world = {k: [c * K for c in v] for k, v in world.items()}
marks = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["mcr3"]["skeleton"]["views"]
cams = {}
for tag, cam in json.loads((HERE / "mcr3_cameras.json").read_text(encoding="utf-8")).items():
    cam = dict(cam, C=[c * K for c in cam["C"]], distance=cam["distance"] * K)
    names = [k for k in marks[tag]["joints"] if k in world and (tag == "rear" or not k.startswith("elbow"))]
    res = camsolve.project(cam, [world[k] for k in names]) - [marks[tag]["joints"][k] for k in names]
    miss = [math.hypot(*r) for r in res]
    cam.update(names=names, rms=float((res ** 2).sum(1).mean() ** 0.5), rms_h=float((res ** 2).sum(1).mean() ** 0.5) / (marks[tag]["ground"] - marks[tag]["top"]), median=float(sorted(miss)[len(miss) // 2]),
               worst=[names[max(range(len(miss)), key=miss.__getitem__)], max(miss)], residuals={k: [float(a), float(b)] for k, (a, b) in zip(names, res)}, solved={k: world[k] for k in names}, kept_from="nibu/fable-mcr3 f8ed553", scale=K)
    cams[tag] = cam
    print(f"CAMERA {tag} (kept, scaled {K:.3f}): {len(names)} marked points, rms {cam['rms']:.1f} px; worst {cam['worst'][0]} {cam['worst'][1]:.0f}; eye {cam['C'][2]:.2f} m", flush=True)
(OUT / "mcr3_cameras.json").write_text(json.dumps(cams, indent=1), encoding="utf-8")
(OUT / "mcr3_skeleton.json").write_text(json.dumps({"world": world, "scale": K, "height": SK["height"]}, indent=1), encoding="utf-8")

if STAGE == "full" and not QUICK:
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "mcr3.blend"))
if os.environ.get("MECH_LINEUP"):          # the lineup card (lineup.py): the hero's stance (STANCE), the only one this build stands in
    import lineup
    feet = {s: [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.hide_render and o.name.startswith(f"Foot{s}")] for s in ("L", "R")}
    lineup.run("MCR3", "medium", feet, feet["L"], preset="mcr3", paint_args={"legibility": 1.5})
    raise SystemExit(0)
rig, cam, centre, radius = M.stage_field(8 if QUICK else int(os.environ.get("MECH_SAMPLES", 48)))
scene = bpy.context.scene
WIDE = 900 if QUICK else 1400
BELT_BOX = [110, 20, 460, 190]
for tag, name in (("hero", f"{STEM}_hero"), ("rear", f"{STEM}_hero_rear")):
    box = cams[tag]["box"]
    M.silhouette(rig, cam, radius, 0, 0, OUT / f"{STEM}_sil_{tag}.png", (700, 0), solved=cams[tag])
    w = WIDE if tag == "hero" else round(WIDE * (box[2] - box[0]) / (box[3] - box[1]) * 1.3)
    if QUICK:
        M.preview(rig, cam, cams[tag], OUT / f"{name}.png", w)
    else:
        M.shot(rig, cam, radius, 0, 0, OUT / f"{name}.png", (w, w), solved=cams[tag])
if QUICK:
    M.preview(rig, cam, cams["hero"], OUT / f"{STEM}_belt.png", 1200, BELT_BOX)
else:
    M.shot(rig, cam, radius, 0, 0, OUT / f"{STEM}_belt.png", (1400, 1400), solved=cams["hero"], box=BELT_BOX)
if not os.environ.get("MCR3_NO_EDGES"):
    armour = lambda name: ".mark" not in name and not name.startswith(("Mark", "FeedHoop", "Back")) and not name.endswith((".machine", ".steel", ".rubber", ".glass"))  # noqa: E731
    (OUT / f"{STEM}_edges_hero.json").write_text(json.dumps(M.built_edges(cams["hero"], keep=armour)), encoding="utf-8")
    print("edges s", round(time.time() - t0, 1), flush=True)
turns = ((90, 4.0), (35, 6.0), (205, 8.0)) if AT >= 3 else ((35, 6.0),)
for az, el in turns:
    scene.render.engine = "BLENDER_WORKBENCH"                 # the turn views are for checking the build from where no concept view stands: Workbench, always
    scene.display.shading.light, scene.display.shading.color_type, scene.display.shading.show_cavity = "STUDIO", "MATERIAL", True
    M.shot(rig, cam, radius, az, el, OUT / f"{STEM}_turn_{az:03d}.png", (900, 900), margin=0.8, lens=85.0)
print("total s", round(time.time() - t0, 1))
