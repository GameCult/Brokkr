"""BREAKER, second pass: the operator's concept sheet (images/24.webp), rebuilt mass first (mech-pass2-common).

Kept from the first pass (nibu/fable-breaker, 051a5e6): the skeleton, a tree of empties with one axis a joint (the
waist turns the torso about z; each hip is a yaw ring (z) carrying a slew ring (x); knee, ankle, shoulder and elbow
turn about x), the marks and traces in concepts.json, breaker_parts.boxplate and the shin's seated rams.

Order of work, which BREAKER_STAGE can stop after:
  volume   the masses alone: the upper mass (head-block, shoulder blocks, hump, radiator housings: one closed volume)
           and each limb's core, to be read as weight against the hero and rear silhouettes
  wells    the eye ports, the visor, the spine and the ram pockets cut into the upper mass
  plates   the masses' plates
  full     joints and weapons from the libraries, surface detail (default)
Every finished part is frozen (brokkr_kitbash.freeze) before the next is built.

Cameras. breaker_cameras.json beside this file holds the hero and rear cameras; BREAKER_SOLVE=1 solves them again
from the build's marked points (concepts.json "marks": joints, and off the joints' plane the blocks' corners, the eye
ports, the hood's brow, the 03, the nose's corners, the toes and the cannons' muzzles), the hero view with its
horizon line and an eye floor (camsolve), prints the arm angles that put elbows and muzzles on their marks, and
rewrites the file. Without it the kept cameras are used and the marks' misses are printed.

MECH_QUICK: Workbench previews at 1000 px. MECH_ONLY: comma-separated part names to build. MECH_POSE=rest."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import jointlib as J
import joints
import camsolve
import massing as MS
import breaker_parts as BP
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
HERE = Path(__file__).resolve().parent
M.setup()
BP.materials()
T = Matrix.Translation
RX = lambda deg: Matrix.Rotation(math.radians(deg), 4, "X")  # noqa: E731
RZ = lambda deg: Matrix.Rotation(math.radians(deg), 4, "Z")  # noqa: E731
MIR = Matrix.Diagonal((-1.0, 1.0, 1.0, 1.0))
QUICK = bool(os.environ.get("MECH_QUICK"))
ONLY = [n for n in os.environ.get("MECH_ONLY", "").split(",") if n]
STAGES = ("volume", "wells", "plates", "full")
STAGE = os.environ.get("BREAKER_STAGE", "full")
AT = STAGES.index(STAGE)
SOLVE = bool(os.environ.get("BREAKER_SOLVE"))
DETAIL = AT >= 3 and not os.environ.get("MECH_NO_DETAIL")
OUT = Path(os.environ["MECH_OUT"]) / "breaker"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)

# --- the skeleton -----------------------------------------------------------------------------------------------------------
D = BP.DIMS
POSE = json.loads((HERE / "breaker_pose.json").read_text(encoding="utf-8"))      # the hero view's pose: fitted at the solved camera (BREAKER_SOLVE prints the arms' angles)
REST = os.environ.get("MECH_POSE") == "rest"
if REST:
    POSE = {"waist": 0.0, "L": dict(yaw=0, hip=0, knee=0, splay=0, shoulder=0, elbow=24), "R": dict(yaw=0, hip=0, knee=0, splay=0, shoulder=0, elbow=24)}     # standing, as the rear view stands: the forearms hang a little forward


def empty(name, parent, local):
    obj = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(obj)
    obj.empty_display_size = 0.2
    obj.parent = parent
    obj.matrix_local = local
    return obj


root = empty("Breaker", None, RZ(-POSE["waist"]))          # the world is the torso's: it faces +y whatever the waist's turn, so the hero camera, solved from the torso's marks, does not move when the legs are re-posed
pelvis = empty("Pelvis", root, T((0, 0, D["hip_z"])))
torso = empty("Torso", pelvis, T((0, 0, D["waist_z"] - D["hip_z"])) @ RZ(POSE["waist"]))
RIG = {"waist": (pelvis, torso, "z")}
legs, arms = {}, {}
for side, sx in (("L", -1), ("R", 1)):
    p = POSE[side]
    carrier = empty(f"HipYaw{side}", pelvis, T((sx * D["leg_x"], 0, 0)) @ RZ(p["yaw"]))
    thigh = empty(f"Thigh{side}", carrier, RX(p["hip"]))
    shin = empty(f"Shin{side}", thigh, T((0, 0, -D["thigh"])) @ RX(p["knee"]))
    foot = empty(f"Foot{side}", shin, T((0, 0, -D["shin"])) @ RX(-p["hip"] - p["knee"]))    # the sole stays level
    legs[side] = dict(sx=sx, carrier=carrier, thigh=thigh, shin=shin, foot=foot, ankle=-p["hip"] - p["knee"], **p)
    x, y, z = D["shoulder"]
    hinge = empty(f"ShoulderHinge{side}", torso, T((sx * x, y, z)) @ RZ(-sx * p.get("splay", 0.0)))      # the shoulder's yaw ring under the block: the arm swung out, as the hero view's right cannon is
    upper = empty(f"UpperArm{side}", hinge, RX(p["shoulder"]))
    fore = empty(f"Forearm{side}", upper, T((0, 0, -D["upper"])) @ RX(p["elbow"]))
    arms[side] = dict(sx=sx, hinge=hinge, upper=upper, fore=fore, **p)
    RIG.update({f"shoulder_yaw_{side}": (torso, hinge, "z"), f"hip_yaw_{side}": (pelvis, carrier, "z"), f"hip_{side}": (carrier, thigh, "x"), f"knee_{side}": (thigh, shin, "x"), f"ankle_{side}": (shin, foot, "x"),
                f"shoulder_{side}": (hinge, upper, "x"), f"elbow_{side}": (upper, fore, "x")})
M.update()

SEATS = {}
_seen = set()


def finish(prefix=None):
    """A part is finished: its plates take their detail, then every object new since the last call that carries
    modifiers is frozen (brokkr_kitbash.freeze), so the next part's Booleans and depsgraph updates do not evaluate
    this one again."""
    if DETAIL and prefix:
        BP.detail(only=[prefix])
    M.update()
    n = 0
    for obj in list(bpy.data.objects):
        if obj.name in _seen:
            continue
        _seen.add(obj.name)
        if obj.type == "MESH" and obj.modifiers and not obj.hide_render and all(m.show_viewport and m.show_render for m in obj.modifiers):
            if "FINISHED" in bpy.ops.brokkr_kitbash.freeze(object_name=obj.name):
                n += 1
            else:
                print("FREEZE refused", obj.name, flush=True)
    print(f"PART {prefix or '-'}: frozen {n}; s {time.time() - t0:.1f}", flush=True)


def put(name, fn, host, to_host=None, **kw):
    """One component of breaker_parts on a host, in the host's frame times to_host."""
    if ONLY and not any(name.startswith(o) for o in ONLY):
        return None
    to_host = Matrix.Identity(4) if to_host is None else to_host
    SEATS[name] = (host, to_host)
    build = M.Build(name, host, to_host)
    out = fn(build, **kw)
    build.done()
    finish(name)
    return out


def joint(name, fn, parent, child, origin, angle, moving, mirror=False, **kw):
    """A mechanism of the joints library seated in the build: its rig stands at `origin` (a world frame: x the
    hinge, y front, z up), posed at `angle`; what its link `moving` (and any link hung on that) draws is parented
    to `child`, the rest to `parent`. `mirror` builds it for the mech's left side."""
    if AT < 3 or (ONLY and not any(name.startswith(o) for o in ONLY)):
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
    finish()
    return rig


# --- the character first: the upper mass, its wells, its plates ---------------------------------------------------------------
if not ONLY or "Upper" in ONLY:
    FR = torso.matrix_world.copy()
    mass = BP.upper_mass(FR, BP.ARMOUR if AT < 2 else BP.CORE)
    BP.adopt(mass, torso)
    if AT >= 1:
        wells = BP.upper_wells(FR)
        skin = mass.copy()                      # the uncarved surface, which the plates are taken from
        skin.data = mass.data.copy()
        bpy.context.scene.collection.objects.link(skin)
        MS.carve(mass, list(wells.values()))
        M.assign(mass, BP.ARMOUR if AT < 2 else BP.CORE)
        if AT >= 2:
            BP.upper_plates(skin, wells, torso)
        bpy.data.objects.remove(skin, do_unlink=True)
        BP.eye_ports(torso, Matrix.Identity(4))
        build = M.Build("Cockpit", torso, Matrix.Identity(4))
        BP.cockpit(build)
        BP.spine(build)
        build.done()
    finish("Upper")
    print("upper s", round(time.time() - t0, 1), flush=True)

# --- arms -------------------------------------------------------------------------------------------------------------------
PL = AT >= 2
for side, arm in arms.items():
    sx = arm["sx"]
    side_m = MIR if sx < 0 else Matrix.Identity(4)              # components are drawn for the mech's right side
    joint(f"ShoulderRam{side}", joints.shoulder_ram, torso, arm["upper"], arm["hinge"].matrix_world.copy(), arm["shoulder"], "arm", mirror=sx < 0, **BP.SHOULDER_RAM)
    joint(f"ElbowShroud{side}", joints.elbow_shroud, arm["upper"], arm["fore"], arm["upper"].matrix_world @ T((0, 0, -D["upper"])), arm["elbow"], "forearm", mirror=sx < 0, **BP.ELBOW_SHROUD)
    put(f"UpperArm{side}", BP.upper_arm, arm["upper"], side_m, plates=AT >= 3)
    put(f"Forearm{side}", BP.forearm, arm["fore"], side_m, side=side, plates=AT >= 3)

# --- pelvis and legs --------------------------------------------------------------------------------------------------------
put("Pelvis", BP.pelvis, pelvis, plates=PL)
if AT >= 3:
    put("Waist", BP.waist, pelvis)
for side, leg in legs.items():
    sx = leg["sx"]
    side_m = MIR if sx < 0 else Matrix.Identity(4)
    if AT >= 3:
        put(f"HipYaw{side}", BP.hip_yaw, pelvis, T((sx * D["leg_x"], 0, 0)) @ side_m)
    joint(f"SlewHip{side}", joints.slew_hip, leg["carrier"], leg["thigh"], leg["carrier"].matrix_world.copy(), leg["hip"], "thigh", mirror=sx < 0, **BP.SLEW_HIP)
    joint(f"Knee{side}", joints.bearing_knee, leg["thigh"], leg["shin"], leg["thigh"].matrix_world @ T((0, 0, -D["thigh"])), leg["knee"], "shin", mirror=sx < 0, **BP.BEARING_KNEE)
    joint(f"LowerLeg{side}", joints.twin_rams_lowerleg, leg["shin"], leg["foot"], leg["shin"].matrix_world @ T((0, 0, -D["shin"])), leg["ankle"], "foot", mirror=sx < 0, **BP.LOWER_LEG)
    put(f"Tasset{side}", BP.tasset, leg["carrier"], side_m, plates=PL)
    put(f"Thigh{side}", BP.thigh, leg["thigh"], side_m, plates=PL)
    put(f"Shin{side}", BP.shin, leg["shin"], side_m, plates=AT >= 3)          # its plates stand on the library's housing
    put(f"Foot{side}", BP.foot, leg["foot"], side_m, plates=PL)

M.update()
lo, hi = M.bounds()
root.location.z -= lo.z
M.update()
M.reskin({"khaki": BP.ARMOUR, "olive": BP.ARMOUR})        # the library parts' own armour paint, made this mech's
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "DEPTH", round(hi.y - lo.y, 2), "stage", STAGE, "build s", round(time.time() - t0, 1), flush=True)
M.tops(5)


# --- the marks and the cameras ----------------------------------------------------------------------------------------------
def marks():
    """The build's marked points in the world, named as concepts.json names them: the joints (the legs' middle at
    knee and ankle, the elbows, the waist; "shoulder" is the block's middle, which is what the rear view's mark is
    on) and the points off their plane."""
    n, b, e = BP.NOSE, BP.BLOCK, BP.EYE
    tw = torso.matrix_world
    out = {"waist": tw.translation.copy(), "eye_r": tw @ Vector((e["x"], e["front"], e["z"])), "eye_l": tw @ Vector((-e["x"], e["front"], e["z"])),
           "hood_fr": tw @ Vector(BP.HOOD["brow"]), "hood_fl": tw @ (Vector(BP.HOOD["brow"]) * Vector((-1, 1, 1))),
           "nose_br": tw @ Vector((n["half"] + 0.05, e["front"], e["z"] - e["size"] / 2 - 0.04)), "nose_bl": tw @ Vector((-n["half"] - 0.05, e["front"], e["z"] - e["size"] / 2 - 0.04)),
           "p03": tw @ Vector((-(b["x0"] + b["x1"]) / 2, b["y"] + 0.1, (b["z0"] + b["z1"]) / 2 + 0.03))}
    for s, tag in ((1, "r"), (-1, "l")):
        f = b["y"] + 0.1
        out.update({f"blk_{tag}_fti": tw @ Vector((s * b["x0"], f, b["z1"] - 0.13)), f"blk_{tag}_fto": tw @ Vector((s * b["x1"], f, b["z1"] - 0.13)),
                    f"blk_{tag}_fbo": tw @ Vector((s * b["x1"], f, b["z0"] + 0.13)), f"blk_{tag}_fbi": tw @ Vector((s * b["x0"], f, b["z0"] + 0.13)),
                    f"blk_{tag}_oft": tw @ Vector((s * (b["outer"] + 0.04), 0.78, 1.76)), f"blk_{tag}_ort": tw @ Vector((s * (b["outer"] + 0.04), -0.72, 1.82)),
                    f"blk_{tag}_ofb": tw @ Vector((s * (b["outer"] + 0.04), 0.76, 1.0)), f"blk_{tag}_orb": tw @ Vector((s * (b["outer"] + 0.04), -0.72, 0.96)),
                    f"shoulder_{tag}": tw @ Vector((s * (b["x0"] + b["x1"]) / 2, 0, (b["z0"] + b["z1"]) / 2)),
                    f"rad_{tag}_to": tw @ Vector((s * BP.RAD["x1"], BP.RAD["y0"], BP.RAD["z1"])), f"rad_{tag}_ti": tw @ Vector((s * BP.RAD["x0"], BP.RAD["y0"], BP.RAD["z1"])),
                    f"rad_{tag}_bo": tw @ Vector((s * BP.RAD["x1"], BP.RAD["y0"], BP.RAD["z0"]))})
    for side, leg in legs.items():
        s = side.lower()
        out[f"hip_{s}"], out[f"knee_{s}"], out[f"ankle_{s}"] = (leg[k].matrix_world.translation.copy() for k in ("thigh", "shin", "foot"))
        out[f"toe_{s}"] = leg["foot"].matrix_world @ Vector((0, 1.5, -0.42))
    for side, arm in arms.items():
        s = side.lower()
        out[f"elbow_{s}"] = arm["fore"].matrix_world.translation.copy()
        out[f"muzzle_{s}"] = arm["fore"].matrix_world @ BP.muzzle(side)
    return out


RIGID = tuple(k for k in marks() if k.startswith(("eye", "hood", "nose", "p03", "blk")))
world = {k: list(v) for k, v in marks().items()}
spec = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["breaker"]
sk_views = spec["skeleton"]["views"]
kept = HERE / "breaker_cameras.json"
cams = json.loads(kept.read_text(encoding="utf-8")) if kept.exists() else {}
if SOLVE:
    if REST:        # the rear view stands at rest, so its camera is solved on the build at rest: square-on, its joints and the housings' corners
        v = sk_views["rear"]
        cams["rear"] = camsolve.solve(world, v["marks"], v["box"], model="square", unit=1024, height_px=v["ground"] - v["top"], eye_floor=sk_views["hero"].get("eye_floor"),
                                      lens=float(os.environ["BREAKER_LENS"]) if os.environ.get("BREAKER_LENS") else None)
    else:           # the hero view: the torso's rigid marks alone; the limbs are posed at this camera afterwards (breaker_pose.py)
        v = sk_views["hero"]
        cams["hero"] = camsolve.solve(world, {k: p for k, p in v["marks"].items() if k in RIGID}, v["box"], model=os.environ.get("BREAKER_MODEL", "upright"), unit=1024, height_px=v["ground"] - v["top"],
                                      horizon=v.get("horizon"), eye_floor=v.get("eye_floor"), lens=float(os.environ["BREAKER_LENS"]) if os.environ.get("BREAKER_LENS") else None)
    tag = "rear" if REST else "hero"
    print("\n".join(camsolve.report(tag, cams[tag])), flush=True)
    for k, (du, dv) in cams[tag]["residuals"].items():
        print(f"    {k:11s} {du:+6.1f} {dv:+6.1f}")
    kept.write_text(json.dumps(cams, indent=1), encoding="utf-8")
import numpy as np
report = {}
for tag, cam in cams.items():
    if (tag == "rear") != REST:         # each view's marks are judged on the build as that view stands
        continue
    marked = dict(sk_views[tag]["marks"], **sk_views[tag].get("pose_marks", {}))
    names = [k for k in marked if k in world]
    res = camsolve.project(cam, [world[k] for k in names]) - np.array([marked[k] for k in names], float)
    rms = float((res ** 2).sum(1).mean() ** 0.5)
    report[tag] = {"rms": rms, "median": float(np.median(np.hypot(res[:, 0], res[:, 1]))), "residuals": {k: [float(a), float(b)] for k, (a, b) in zip(names, res)},
                   "pixels": {k: [round(float(c), 1) for c in camsolve.project(cam, [world[k]])[0]] for k in world}}
    print(f"CAMERA {tag} (kept): {len(names)} marks, rms {rms:.1f} px, median {report[tag]['median']:.1f}; lens {cam['lens']:.0f} mm, eye {cam['C'][2]:.2f} m, azimuth {cam['azimuth']:.1f}, {cam['distance']:.1f} m off; worst "
          + ", ".join(f"{k} {math.hypot(*r):.0f}" for k, r in sorted(zip(names, res), key=lambda q: -math.hypot(*q[1]))[:5]), flush=True)
(OUT / "breaker_cameras.json").write_text(json.dumps(cams, indent=1), encoding="utf-8")
(OUT / ("breaker_skeleton_rest.json" if REST else "breaker_skeleton.json")).write_text(json.dumps({"world": {k: [round(c, 3) for c in v] for k, v in world.items()}, "views": report, "pose": POSE,
                                                       "rig": {"dims": D, "waist": [round(c, 4) for c in torso.matrix_world.translation], "muzzle": {s: -BP.muzzle(s).z for s in "LR"}, "toe": [0, 1.5, -0.42]}}, indent=1), encoding="utf-8")
(OUT / "breaker_rig.json").write_text(json.dumps({k: {"parent": a.name, "child": b.name, "axis": axis, "pivot": [round(c, 3) for c in b.matrix_world.translation]} for k, (a, b, axis) in RIG.items()}, indent=1), encoding="utf-8")
print("build s", round(time.time() - t0, 1), "objects", len(bpy.data.objects), "faces", sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH"), flush=True)
if os.environ.get("MECH_NO_RENDER"):
    raise SystemExit(0)
if AT >= 3:
    M.shells_sound()

# --- the views --------------------------------------------------------------------------------------------------------------
CHARACTER = ("Upper", "EyePort", "Cockpit")
armour = lambda n: ".fit." not in n and ".mark." not in n  # noqa: E731
if AT >= 2 and not QUICK and not REST and not os.environ.get("MECH_NO_EDGES"):
    edges = M.built_edges(cams["hero"], keep=armour)
    (OUT / f"{STAGE}_edges_hero.json").write_text(json.dumps(edges), encoding="utf-8")
    (OUT / f"{STAGE}_edges_character.json").write_text(json.dumps([e for e in edges if e["object"].startswith(CHARACTER)]), encoding="utf-8")
    print("edges s", round(time.time() - t0, 1), flush=True)
rig, cam, centre, radius = M.stage_field(8 if QUICK else int(os.environ.get("MECH_SAMPLES", 64)))
scene = bpy.context.scene
W = 1000 if QUICK else 1600
frame = sk_views["hero"]["frame"]
crops = (("rear", "rear", None, W),) if REST else (("hero", "hero", frame, W), ("character", "hero", BP.CHARACTER_BOX, W))       # the rear view is taken of the build at rest (MECH_POSE=rest), the hero views of it posed
for tag in (("rear",) if REST else ("hero",)):
    M.silhouette(rig, cam, radius, 0, 0, OUT / f"{STAGE}_sil_{tag}.png", (700 if tag == "hero" else 648, 0), solved=cams[tag], box=frame if tag == "hero" else None)
if QUICK:
    for name, tag, box, w in crops:
        M.preview(rig, cam, cams[tag], OUT / f"{STAGE}_{name}.png", w, box)
    if not REST:
        for az in (90, 35):
            M.shot(rig, cam, radius, az, 6.0, OUT / f"{STAGE}_turn_{az:03d}.png", (700, 700), margin=0.8, lens=85.0)
elif REST:
    M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_rear.png", (W, W), solved=cams["rear"])
    M.shot(rig, cam, radius, 180, 8.0, OUT / f"{STAGE}_turn_180.png", (1100, 1100), margin=0.8, lens=85.0)
    (OUT / "parts").mkdir(exist_ok=True)
    M.closeup(rig, cam, torso.matrix_world @ Vector((0, -1.0, 1.5)), 2.3, 180, 8, OUT / "parts" / "back.png", size=(1000, 720))
    M.closeup(rig, cam, legs["R"]["shin"].matrix_world @ Vector((0, -0.3, -0.9)), 1.35, 174, 4, OUT / "parts" / "lowerleg.png", size=(1000, 720))
else:
    for name, tag, box, w in crops:
        M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_{name}.png", (w, w), solved=cams[tag], box=box)
    meshes = [o for o in scene.objects if o.type in ("MESH", "CURVE", "FONT") and not o.get("stage") and not o.hide_render]
    for o in meshes:
        o.hide_render = not o.name.startswith(CHARACTER)
    M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_character_alone.png", (W, W), solved=cams["hero"], box=BP.CHARACTER_BOX)
    for o in meshes:
        o.hide_render = False
    print("views s", round(time.time() - t0, 1), flush=True)
    if AT >= 3:
        (OUT / "parts").mkdir(exist_ok=True)
        Lr, Ll = legs["R"], legs["L"]
        for tag, obj, local, span, az, el in (("cockpit", torso, (0, 0.6, 1.8), 0.9, 8, 12), ("chest", torso, (0, 1.5, 0.9), 1.4, 16, 2), ("cannon", arms["R"]["fore"], (0, 0, -1.4), 1.9, -42, 6),
                                              ("elbow", arms["L"]["fore"], (0, 0, 0.2), 1.2, 75, 2), ("hip", Lr["shin"], (0, 0, 0), 0.95, 68, -6),
                                              ("foot", Ll["foot"], (0, 0.3, -0.3), 1.4, 38, 12)):
            M.closeup(rig, cam, obj.matrix_world @ Vector(local), span, az, el, OUT / "parts" / f"{tag}.png", size=(1000, 720))
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "breaker.blend"))
    M.shot(rig, cam, radius, 35, 6.0, OUT / f"{STAGE}_turn_035.png", (1100, 1100), margin=0.8, lens=85.0)
print("total s", round(time.time() - t0, 1), flush=True)
