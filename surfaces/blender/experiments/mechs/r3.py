"""R-3, round 10: the operator's concept sheet (images/26.webp) built on the skeleton its three elevations give.

The skeleton is points, not kit parts: skel3d.three_view() triangulates the joints marked on the front, rear and
side views (concepts.json "r3"), so the spine's stoop and the knees' set come off the sheet; each bone is a
mechlib.stick() between two of them, and every component (r3_parts.py, and the weapon, joint and hand libraries) is
a Build or a Rig on a bone. The character line is the spine: waist to neck to head, 10 degrees forward and then
on, with the prow's front face hung ahead of it; it is built first and its edges are what the flow-line score reads.

R3_POSE=hero builds the arms where the hero view has them (skel3d.posed) and renders the hero view at the camera
solved on the trunk (skel3d.hero_camera); the default builds the standing pose and renders the three elevations at
their solved cameras. MECH_QUICK=1 renders with Workbench; R3_EDGES_ONLY=1 writes the built edges and renders nothing. Writes MECH_OUT/r3/: r3_<view>.png, r3_sil_<view>.png,
r3_edges_<view>.json, r3_cameras[_hero].json, r3_joints[_hero].json."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import camsolve
import skel3d
import jointlib as J
import joints
import hands
import hardpoint as H
import weapons_sensor, weapons_forearm
import r3_parts as R
import surface as S
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
R.paints()
T = Matrix.Translation
POSE, QUICK = os.environ.get("R3_POSE", "stand"), bool(os.environ.get("MECH_QUICK"))
SPEC = skel3d.spec("r3")
STAND = skel3d.three_view("r3")
HERO_CAM, HERO_POSE, SCAN = skel3d.hero_camera(STAND, SPEC["views"]["hero"], SPEC["unit"])
JOINTS = HERO_POSE if POSE == "hero" else STAND
V = {k: Vector(v) for k, v in JOINTS.items()}
PARTS = {}                                         # component name: its objects, for the components sheet


def put(name, fn, host, to_host=None, **kw):
    b = M.Build(name, host, to_host)
    fn(b, **kw)
    names = [o.name for o in bpy.data.objects if o.name.startswith(name + ".")]
    PARTS[name] = names + [o.name for o in b.done(bevel=0.006)]


def rig(name, fn, origin, angle, lo, hi, **kw):
    r = J.Rig(name, origin, lo, hi)
    fn(r, angle, **kw)
    PARTS[name] = [o.name for o in r.done()]
    if r.clashes:
        print(f"CLASH {name}: {r.clashes}", flush=True)
    return r


def pitch(v):
    """How far a limb's down direction swings forward of straight down, degrees."""
    return math.degrees(math.atan2(v.y, -v.z))


# --- the character line first: pelvis, spine, prow, neck, head ---------------------------------------------------------------
mid = (V["hip_l"] + V["hip_r"]) / 2
pel = M.stick("Pelvis", mid, mid + Vector((0, 0, 1)), hang=False)
trunk = M.stick("Trunk", V["waist"], V["neck"], hang=False)
L = trunk["length"]
shoulder = trunk.matrix_world.inverted() @ V["shoulder_r"]
put("Pelvis", R.pelvis, pel, half=V["hip_r"].x)
put("Torso", R.torso, trunk, L=L, shoulder=tuple(shoulder))
put("Backpack", R.backpack, trunk, L=L)
K_HEAD = 0.74                                      # on size S (0.62): the turret's box 0.5 m across, as the front view has it
head = M.stick("Head", V["head"], V["head"] + Vector((0.07 if POSE == "hero" else 0.0, 0.04, 1)), front=(0.12 if POSE == "hero" else 0.0, 1, 0), hang=False)
put("Head", weapons_sensor.r3_sensor_turret, head, T((0, -0.02, -1.22 * 0.62 * K_HEAD)) @ Matrix.Scale(K_HEAD, 4), size="S", antenna=1.1)

# --- legs: thigh, the clevis knee on its four-bar, shin and leaf guards, the ankle's strut, the tripod foot -------------
KNEE, ANKLE = 0.5, 0.32                            # the library joints' scale: a knee disc of 0.125 m, an ankle drum of 0.1 m
for side, sx in (("L", -1), ("R", 1)):
    s = "_l" if sx < 0 else "_r"
    MIR = Matrix.Diagonal((sx, 1, 1, 1))
    hip, knee, ankle, toe = V["hip" + s], V["knee" + s], V["ankle" + s], V["toe" + s]
    th = M.stick(f"Thigh{side}", hip, knee)
    sh = M.stick(f"Shin{side}", knee, ankle)
    put(f"Thigh{side}", R.thigh, th, MIR, L=th["length"])
    put(f"Shin{side}", R.shin, sh, MIR, L=sh["length"])
    flex = pitch(ankle - knee) - pitch(knee - hip)
    at_knee = th.matrix_world.copy()
    at_knee.translation = knee
    rig(f"Knee{side}", joints.clevis_knee, at_knee @ MIR @ Matrix.Scale(KNEE, 4), flex, -125.0, 0.0, stubs=False, drive="four_bar")
    at_ankle = sh.matrix_world.copy()
    at_ankle.translation = ankle
    up = sh.matrix_world.to_3x3().col[2]
    rig(f"Ankle{side}", joints.ankle_strut, at_ankle @ MIR @ Matrix.Scale(ANKLE, 4), -math.degrees(math.atan2(-up.y, up.z)), -18.0, 22.0, stubs=False)
    out = toe - ankle
    ft = M.stick(f"Foot{side}", ankle, ankle + Vector((0, 0, 1)), front=(out.x, out.y, 0), hang=False)
    put(f"Foot{side}", R.foot, ft, MIR, drop=ankle.z)

# --- arms: pauldron, upper arm, then the laser pack on the right forearm and the plated forearm and hand on the left -----
for side, sx in (("L", -1), ("R", 1)):
    s = "_l" if sx < 0 else "_r"
    MIR = Matrix.Diagonal((sx, 1, 1, 1))
    sho, elbow, wrist = V["shoulder" + s], V["elbow" + s], V["wrist" + s]
    ua = M.stick(f"UpperArm{side}", sho, elbow)
    fa = M.stick(f"Forearm{side}", elbow, wrist)
    lean = (elbow - sho).normalized().lerp(Vector((0, 0, -1)), 0.5)
    pd = M.stick(f"Pauldron{side}", sho, sho + lean)
    put(f"Pauldron{side}", R.pauldron, pd, MIR, top=sx > 0)
    put(f"UpperArm{side}", R.upper_arm, ua, MIR, L=ua["length"])
    if sx > 0:
        along = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))                     # the weapon's bore (+y) down the forearm, its top (+z) forward
        put("Laser", weapons_forearm.r3_forearm, fa, along @ Matrix.Scale(0.48 / 0.62, 4), size="S", pods=2, laser=0.78)
    else:
        put(f"Forearm{side}", R.forearm, fa, MIR, L=fa["length"])
        at_wrist = fa.matrix_world.copy()
        at_wrist.translation = wrist
        rig("Hand", hands.utility_hand, at_wrist @ Matrix.Rotation(math.radians(-90), 4, "Z") @ Matrix.Diagonal((-1, 1, 1, 1)) @ Matrix.Scale(0.42, 4), 38.0, 0.0, 100.0)

# --- detail, on the shells: the number, fasteners along the prow's two edges and the plates' rims, the guards' stencil --------
def dress(shell, fn):
    skin = S.Skin(shell)
    fn(skin)
    PARTS[shell.split(".")[0]] += [o.name for o in skin.commit()]


def rim_rivets(skin, spacing=0.09, inset=0.022, r=0.006):
    for side_ in skin.rim():
        if side_.length > 2.5 * spacing:
            S.rivet_row(skin, S.along(skin, side_, spacing=spacing, offset=inset, margin=0.03), r=r)


FRONT = (0, -1, 0)
dress("Torso.number", lambda k: (S.numeral(k, k.at((0, 3, 0.5 * L), FRONT), "3", 0.17), rim_rivets(k, 0.08, 0.018)))
dress("Torso.belly", lambda k: (rim_rivets(k, 0.08, 0.018), S.access_port(k, k.at((0, 3, 0.18 * L), FRONT), r=0.035, bolts=6)))
dress("Torso.collar", lambda k: (rim_rivets(k, 0.07, 0.016), S.inset(k, k.at((0, 3, 0.79 * L), FRONT), size=(0.1, 0.04), bolts=False)))
dress("Torso.prow", lambda k: [S.bolt_row(k, S.along(k, "crease", spacing=0.13, offset=-sx * 0.035, margin=0.05, near=(sx * 0.15, 0.5, 0.3 * L)), r=0.008) for sx in (-1, 1)])
dress("Pelvis.hull", lambda k: rim_rivets(k, 0.08, 0.02))
for side in "LR":
    dress(f"Thigh{side}.plate", lambda k: rim_rivets(k, 0.1, 0.022))
    dress(f"Pauldron{side}.box", lambda k: rim_rivets(k, 0.1, 0.022))
    sx = -1 if side == "L" else 1
    for tag, o in (("guard_out", 1), ("guard_in", -1)):
        dress(f"Shin{side}.{tag}", lambda k: (rim_rivets(k, 0.1, 0.02), S.access_port(k, k.at((3 * o, -0.33, -0.3), (-o, 0, 0)), r=0.04, bolts=5)) + ((S.numeral(k, k.at((3, -0.33, -0.62), (-1, 0, 0), up=(0, 1, 0)), "R3-07", 0.055),) if tag == "guard_out" else ()))
pr = bpy.data.objects["PauldronR"]
M.stencil_text("Mark.pauldron", pr, M.frame_at((0.158, 0.0, -0.1), (1, 0, 0), (0, 0, 1)), "3", 0.16, mat="marking")

M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal", "khaki": R.P, "olive": R.P, "olive_light": R.P2})
M.update()
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "LOW", round(lo.z, 3), "WIDTH", round(hi.x - lo.x, 2), "DEPTH", round(hi.y - lo.y, 2), "objects", len(bpy.data.objects), "build s", round(time.time() - t0, 1), flush=True)
M.shells_sound()

# --- cameras, renders, built edges -------------------------------------------------------------------------------------------
out = Path(os.environ["MECH_OUT"]) / "r3"
assert out.is_absolute()
out.mkdir(parents=True, exist_ok=True)
views = SPEC["views"]
if POSE == "hero":
    cams, stem = {"hero": HERO_CAM}, "_hero"
    print(f"CAMERA hero: solved on the trunk's 7 joints, rms {HERO_CAM['trunk_rms']:.1f} px; lens {HERO_CAM['lens']:.0f} mm, azimuth {HERO_CAM['azimuth']:.1f}, elevation {HERO_CAM['elevation']:.1f}, {HERO_CAM['distance']:.1f} m off; "
          f"all 17 joints of the build (hero arms, standing legs) against their marks: rms {HERO_CAM['rms']:.1f} px ({100 * HERO_CAM['rms'] / (views['hero']['ground'] - views['hero']['top']):.1f}% of the figure's height)")
else:
    cams, stem = {tag: camsolve.solve(STAND, views[tag]["joints"], views[tag]["box"], model="square", unit=SPEC["unit"], height_px=views[tag]["ground"] - views[tag]["top"]) for tag in ("front", "rear", "side")}, ""
    for tag, c in cams.items():
        print("\n".join(camsolve.report(tag, c)[:2]), flush=True)
(out / f"r3_cameras{stem}.json").write_text(json.dumps(cams, indent=1), encoding="utf-8")
(out / f"r3_joints{stem}.json").write_text(json.dumps({"world": JOINTS, "scan": SCAN, "parts": PARTS}, indent=1), encoding="utf-8")
if os.environ.get("R3_BUILD_ONLY"):
    sys.exit(0)
stage_, cam, centre, radius = (M.stage_field if POSE == "hero" else M.stage)(int(os.environ.get("MECH_SAMPLES", "48")))
scene = bpy.context.scene
if QUICK:
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light, scene.display.shading.color_type, scene.display.shading.show_cavity = "STUDIO", "MATERIAL", True
only = [t for t in os.environ.get("R3_VIEWS", "").split(",") if t]
EDGES_ONLY = bool(os.environ.get("R3_EDGES_ONLY"))
for tag, c in cams.items():
    if only and tag not in only:
        continue
    width = 4 * (c["box"][2] - c["box"][0]) if tag != "hero" else 3 * (c["box"][2] - c["box"][0])
    M.solved_view(stage_, cam, c, width)             # the stage turns with the camera: its wall would hide the build from built_edges' rays otherwise
    if not EDGES_ONLY:
        M.shot(stage_, cam, radius, 0, 0, out / f"r3_{tag}.png", (width, 0), solved=c)
        if not QUICK:
            M.silhouette(stage_, cam, radius, 0, 0, out / f"r3_sil_{tag}.png", (width, 0), solved=c)
    plates_and_frames = lambda n: ".fit." not in n and ".mark." not in n and not n.endswith(".machine") and not n.startswith("Mark.")   # noqa: E731  fasteners and markings are hundreds of short edges in every direction: a line anywhere would find one
    (out / f"r3_edges_{tag}.json").write_text(json.dumps(M.built_edges(c, keep=plates_and_frames)), encoding="utf-8")
if EDGES_ONLY:
    sys.exit(0)
# --- each component alone, for the components sheet: what r3_sheets.py sets beside its crop of the concept -------------------
if POSE != "hero" and not only:
    meshes = [o for o in scene.objects if o.type in ("MESH", "FONT") and not o.get("stage")]
    for tag, (prefixes, az, el) in json.loads((Path(__file__).resolve().parent / "concepts.json").read_text(encoding="utf-8"))["r3"]["components"]["views"].items():
        keep = [o for o in meshes if o.name.startswith(tuple(prefixes)) and not o.hide_render]
        hidden = [o for o in meshes if o not in keep and not o.hide_render]
        for o in hidden:
            o.hide_render = True
        lo, hi = M.bounds(keep)
        M.closeup(stage_, cam, (lo + hi) / 2, 0.5 * (hi - lo).length, az, el, out / f"r3_part_{tag}.png", size=(800, 800))
        for o in hidden:
            o.hide_render = False
if not QUICK:
    bpy.ops.wm.save_as_mainfile(filepath=str(out / f"r3{stem}.blend"))
print("total s", round(time.time() - t0, 1))
