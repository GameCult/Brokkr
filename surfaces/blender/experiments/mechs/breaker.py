"""BREAKER, round 10: the operator's concept sheet (images/24.webp), built by the round 7 to 9 method.

Skeleton: a tree of empties, one axis a joint (RIG below): the waist turns the torso about z; each hip is a yaw ring
(z) carrying a slew ring (x); knee, ankle, shoulder and elbow turn about x. No kit part carries a limb here: the
joint mechanisms are the joints library's rigs (joints.slew_hip, bearing_knee, twin_rams_lowerleg, shoulder_ram,
elbow_shroud), seated at each joint's frame and posed at its angle, and the armour is breaker_parts' components.
Order of work: camera (the hero and rear cameras solved from the marked joints, camsolve), the character line (the
hunched top line: shoulder blocks, hood, hump, radiator housings), massing, plates, joints, detail.

MECH_QUICK: EEVEE at 1000 px, no silhouettes. MECH_ONLY: comma-separated component names to build (the bench).
MECH_POSE=rest: every joint at 0."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import jointlib as J
import joints
import camsolve
import breaker_parts as BP
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
import surface
surface.materials()
T = Matrix.Translation
RX = lambda deg: Matrix.Rotation(math.radians(deg), 4, "X")  # noqa: E731
RZ = lambda deg: Matrix.Rotation(math.radians(deg), 4, "Z")  # noqa: E731
MIR = Matrix.Diagonal((-1.0, 1.0, 1.0, 1.0))
QUICK = bool(os.environ.get("MECH_QUICK"))
ONLY = [n for n in os.environ.get("MECH_ONLY", "").split(",") if n]
OUT = Path(os.environ["MECH_OUT"]) / "breaker"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)

# --- the skeleton: metres, from the rear view's marked joints (skeleton.py) -----------------------------------------------
D = BP.DIMS
REST = os.environ.get("MECH_POSE") == "rest"
POSE = {"waist": -8.0,                                                                      # the hero view's pose, read off the sheet
        "L": dict(yaw=2.0, hip=-3.0, knee=-7.0, shoulder=12.0, elbow=50.0),
        "R": dict(yaw=-18.0, hip=7.0, knee=-11.0, shoulder=14.0, elbow=58.0)}
if REST:
    POSE = {"waist": 0.0, "L": dict(yaw=0, hip=0, knee=0, shoulder=0, elbow=0), "R": dict(yaw=0, hip=0, knee=0, shoulder=0, elbow=0)}


def empty(name, parent, local):
    obj = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(obj)
    obj.empty_display_size = 0.2
    obj.parent = parent
    obj.matrix_local = local
    return obj


root = empty("Breaker", None, Matrix.Identity(4))
pelvis = empty("Pelvis", root, T((0, 0, D["hip_z"])))
torso = empty("Torso", pelvis, T((0, 0, D["waist_z"] - D["hip_z"])) @ RZ(POSE["waist"]))
TS = D["torso_scale"]                                        # the torso and arms are this much larger than DIMS (see DIMS): written into every position and every component, never an object's scale
TSM = Matrix.Scale(TS, 4)
RIG = {"waist": (pelvis, torso, "z")}
legs, arms = {}, {}
for side, sx in (("L", -1), ("R", 1)):
    p = POSE[side]
    carrier = empty(f"HipYaw{side}", pelvis, T((sx * D["leg_x"], 0, 0)) @ RZ(p["yaw"]))
    thigh = empty(f"Thigh{side}", carrier, RX(p["hip"]))
    shin = empty(f"Shin{side}", thigh, T((0, 0, -D["thigh"])) @ RX(p["knee"]))
    foot = empty(f"Foot{side}", shin, T((0, 0, -D["shin"])) @ RX(-p["hip"] - p["knee"]))    # the sole stays level
    legs[side] = dict(sx=sx, carrier=carrier, thigh=thigh, shin=shin, foot=foot, ankle=-p["hip"] - p["knee"], **p)
    block = empty(f"Shoulder{side}", torso, T((sx * D["shoulder_x"] * TS, 0, (D["shoulder_z"] - D["waist_z"]) * TS)))
    hinge = empty(f"ShoulderHinge{side}", block, T((sx * D["arm_out"] * TS, 0, 0)))             # the arm hangs a little outboard of the block's middle, as the rear view has it
    upper = empty(f"UpperArm{side}", hinge, RX(p["shoulder"]))
    fore = empty(f"Forearm{side}", upper, T((0, 0, -D["upper"] * TS)) @ RX(p["elbow"]))
    arms[side] = dict(sx=sx, block=block, hinge=hinge, upper=upper, fore=fore, **p)
    RIG.update({f"hip_yaw_{side}": (pelvis, carrier, "z"), f"hip_{side}": (carrier, thigh, "x"), f"knee_{side}": (thigh, shin, "x"), f"ankle_{side}": (shin, foot, "x"),
                f"shoulder_{side}": (hinge, upper, "x"), f"elbow_{side}": (upper, fore, "x")})
M.update()

SEATS = {}


def put(name, fn, host, to_host=None, **kw):
    """One component of breaker_parts on a host, in the host's frame times to_host."""
    if ONLY and not any(name.startswith(o) for o in ONLY):
        return None
    to_host = Matrix.Identity(4) if to_host is None else to_host
    SEATS[name] = (host, to_host)
    build = M.Build(name, host, to_host)
    out = fn(build, **kw)
    build.done()
    return out


def joint(name, fn, parent, child, origin, angle, moving, mirror=False, **kw):
    """A mechanism of the joints library seated in the build: its rig stands at `origin` (a world frame: x the
    hinge, y front, z up), posed at `angle`; what its link `moving` (and any link hung on that) draws is parented
    to `child`, the rest to `parent`. `mirror` builds it for the mech's left side."""
    if ONLY and not any(name.startswith(o) for o in ONLY):
        return None
    spec = joints.MECHS[fn.__name__]
    rig = J.Rig(name, origin @ MIR if mirror else origin, spec["lo"], spec["hi"])
    fn(rig, angle, **kw)
    rig.done()
    links = {link.name: link for link in rig.links}

    def moves(link):
        while link is not None:
            if link.name == moving:
                return True
            link = link.parent
        return False
    for obj in rig.objects:
        host = child if moves(links[obj["link"]]) else parent
        world = obj.matrix_world.copy()
        obj.parent = host
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.matrix_world = world
    for key, entry in rig.fits.items():
        print(f"JOINT {name}.{key}: {'fits' if entry['ok'] else 'DOES NOT FIT'}; clashes {len(rig.clashes)}", flush=True)
    return rig


# --- torso and shoulders: the character line first ------------------------------------------------------------------------
put("Torso", BP.torso, torso, TSM)
put("Back", BP.back, torso, TSM)
for side, arm in arms.items():
    sx = arm["sx"]
    side_m = (MIR if sx < 0 else Matrix.Identity(4)) @ TSM              # components are drawn for the mech's right side
    put(f"ShoulderBlock{side}", BP.shoulder_block, arm["block"], side_m, number=(side == "L"))
    put(f"Radiator{side}", BP.radiator, arm["block"], side_m)
    joint(f"ShoulderRam{side}", joints.shoulder_ram, arm["block"], arm["upper"], arm["hinge"].matrix_world @ TSM, arm["shoulder"], "arm", mirror=sx < 0, **BP.SHOULDER_RAM)
    joint(f"ElbowShroud{side}", joints.elbow_shroud, arm["upper"], arm["fore"], arm["upper"].matrix_world @ T((0, 0, -D["upper"] * TS)) @ TSM, arm["elbow"], "forearm", mirror=sx < 0, **BP.ELBOW_SHROUD)
    put(f"UpperArm{side}", BP.upper_arm, arm["upper"], side_m)
    put(f"Forearm{side}", BP.forearm, arm["fore"], side_m, long=(side == "R"))

# --- pelvis and legs ------------------------------------------------------------------------------------------------------
put("Pelvis", BP.pelvis, pelvis)
put("Waist", BP.waist, pelvis)
for side, leg in legs.items():
    sx = leg["sx"]
    side_m = MIR if sx < 0 else Matrix.Identity(4)
    put(f"HipYaw{side}", BP.hip_yaw, pelvis, T((sx * D["leg_x"], 0, 0)) @ side_m)
    joint(f"SlewHip{side}", joints.slew_hip, leg["carrier"], leg["thigh"], leg["carrier"].matrix_world.copy(), leg["hip"], "thigh", mirror=sx < 0, **BP.SLEW_HIP)
    joint(f"Knee{side}", joints.bearing_knee, leg["thigh"], leg["shin"], leg["thigh"].matrix_world @ T((0, 0, -D["thigh"])), leg["knee"], "shin", mirror=sx < 0, **BP.BEARING_KNEE)
    joint(f"LowerLeg{side}", joints.twin_rams_lowerleg, leg["shin"], leg["foot"], leg["shin"].matrix_world @ T((0, 0, -D["shin"])), leg["ankle"], "foot", mirror=sx < 0, **BP.LOWER_LEG)
    put(f"Tasset{side}", BP.tasset, leg["carrier"], side_m)
    put(f"Thigh{side}", BP.thigh, leg["thigh"], side_m)
    put(f"Shin{side}", BP.shin, leg["shin"], side_m)
    put(f"Foot{side}", BP.foot, leg["foot"], side_m)

M.update()
lo, hi = M.bounds()
root.location.z -= lo.z
M.update()
M.reskin({"khaki": BP.ARMOUR, "olive": BP.ARMOUR})        # the library parts' own armour paint, made this mech's
print("parts s", round(time.time() - t0, 1), flush=True)
if not os.environ.get("MECH_NO_DETAIL"):
    BP.detail()
print("detail s", round(time.time() - t0, 1), flush=True)
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "DEPTH", round(hi.y - lo.y, 2), flush=True)


def joint_points():
    """The build's joints, named as skeleton.py names them. "shoulder" is the shoulder block's middle, which is
    what the sheet's mark is on; the hinge is SHOULDER_DROP below it, inside the block."""
    out = {"waist": torso.matrix_world.translation.copy()}
    for side, leg in legs.items():
        s = side.lower()
        out[f"hip_{s}"], out[f"knee_{s}"], out[f"ankle_{s}"] = (leg[k].matrix_world.translation.copy() for k in ("thigh", "shin", "foot"))
    for side, arm in arms.items():
        s = side.lower()
        out[f"shoulder_{s}"] = arm["block"].matrix_world @ Vector((0, 0, D["shoulder_mark"] * TS))
        out[f"elbow_{s}"] = arm["fore"].matrix_world.translation.copy()
    return out


pts = joint_points()
H = hi.z - lo.z
import skeleton
lines, worst = skeleton.table(skeleton.solve("breaker")["ratios"]["rear"], {k: (p.x / H, p.z / H) for k, p in pts.items()})
print("SKELETON breaker, rear view, in figure heights:\n  " + "\n  ".join(lines) + f"\n  worst {worst:.3f} H", flush=True)
world = {k: list(v) for k, v in pts.items()}
sk_views = json.loads((Path(__file__).resolve().parent / "concepts.json").read_text(encoding="utf-8"))["breaker"]["skeleton"]["views"]
view = sk_views["rear"]
cams = {"rear": camsolve.solve(world, view["joints"], view["box"], model="square", unit=1024, height_px=view["ground"] - view["top"])}
view = sk_views["hero"]                 # the joints do not place this camera (concepts.json "station" says why and gives it); pan, tilt and lens are solved
cams["hero"] = camsolve.station(world, view["joints"], view["box"], unit=1024, height_px=view["ground"] - view["top"], about=world["waist"][:2], **{k: view["station"][k] for k in ("azimuth", "eye", "distance")})
for tag, c in cams.items():
    print("\n".join(camsolve.report(tag, c)), flush=True)
    for k, (du, dv) in c["residuals"].items():
        print(f"    {k:11s} {du:+6.1f} {dv:+6.1f}")
(OUT / "breaker_cameras.json").write_text(json.dumps(cams, indent=1), encoding="utf-8")
(OUT / "breaker_skeleton.json").write_text(json.dumps({"world": {k: [round(c, 3) for c in v] for k, v in pts.items()},
                                                       "pixels": {tag: {k: [round(float(c), 1) for c in camsolve.project(cam, [list(v)])[0]] for k, v in pts.items()} for tag, cam in cams.items()}}, indent=1), encoding="utf-8")
(OUT / "breaker_frames.json").write_text(json.dumps({k: [list(row) for row in host.matrix_world @ to_host] for k, (host, to_host) in SEATS.items()}), encoding="utf-8")
(OUT / "breaker_rig.json").write_text(json.dumps({k: {"parent": a.name, "child": b.name, "axis": axis, "pivot": [round(c, 3) for c in b.matrix_world.translation]} for k, (a, b, axis) in RIG.items()}, indent=1), encoding="utf-8")
print("build s", round(time.time() - t0, 1), "objects", len(bpy.data.objects), "faces", sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH"), flush=True)
if os.environ.get("MECH_NO_RENDER"):
    raise SystemExit(0)
M.shells_sound()
print("sound s", round(time.time() - t0, 1), flush=True)
CHARACTER = ("Torso", "ShoulderBlock", "Radiator", "Back")                 # the components that carry the character line
edges = M.built_edges(cams["hero"], keep=lambda n: ".fit." not in n and ".mark." not in n) if not os.environ.get("MECH_NO_EDGES") else []   # the plates' and mechanisms' own edges: rivets and markings are not lines of the figure
(OUT / "breaker_edges_hero.json").write_text(json.dumps(edges), encoding="utf-8")
(OUT / "breaker_edges_character.json").write_text(json.dumps([e for e in edges if e["object"].startswith(CHARACTER)]), encoding="utf-8")
print("edges s", round(time.time() - t0, 1), flush=True)
rig, cam, centre, radius = M.stage_field(24 if QUICK else 64)
scene = bpy.context.scene
if QUICK:
    scene.render.engine = "BLENDER_EEVEE"
W = 1000 if QUICK else 1600
stem = "q" if QUICK else "breaker"
if not QUICK:
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "breaker.blend"))
    for tag in ("hero", "rear"):
        M.silhouette(rig, cam, radius, 0, 0, OUT / f"breaker_sil_{tag}.png", (W, W), solved=cams[tag])
M.shot(rig, cam, radius, 0, 0, OUT / f"{stem}_hero.png", (W, W), solved=cams["hero"], box=sk_views["hero"]["frame"])      # the solved camera, its frame opened past the view's box so the whole mech shows
M.shot(rig, cam, radius, 0, 0, OUT / f"{stem}_rear.png", (W, W), solved=cams["rear"])
u0, v0, u1, v1 = BP.CHARACTER_BOX
M.shot(rig, cam, radius, 0, 0, OUT / f"{stem}_character.png", (W, W), solved=cams["hero"], box=BP.CHARACTER_BOX)
print("views s", round(time.time() - t0, 1), flush=True)
(OUT / "parts").mkdir(exist_ok=True)
Lr, Ll = legs["R"], legs["L"]
for tag, obj, local, span, az, el in (("cockpit", torso, (0, 0.6, 1.62), 0.75, 8, 12), ("chest", torso, (0, 1.3, 1.0), 1.2, 16, 2), ("cannon", arms["R"]["fore"], (0, 0, -1.7), 2.1, -42, 6),
                                      ("elbow", arms["L"]["fore"], (0, 0, 0.25), 1.1, 75, 2), ("hip", Lr["shin"], (0, 0, 0), 0.85, 68, -6), ("lowerleg", Lr["shin"], (0, -0.3, -0.9), 1.25, 174, 4),
                                      ("foot", Ll["foot"], (0, 0.3, -0.3), 1.25, 38, 12), ("back", torso, (0, -1.0, 1.3), 1.9, 180, 8)):
    M.closeup(rig, cam, obj.matrix_world @ Vector(local), span, az, el, OUT / "parts" / f"{'q_' if QUICK else ''}{tag}.png", size=(700, 500) if QUICK else (1000, 720))
if not QUICK:
    for az in (90, 270):
        M.shot(rig, cam, radius, az, 8.0, OUT / f"breaker_turn_{az:03d}.png", (1100, 1100))
print("total s", round(time.time() - t0, 1), flush=True)
