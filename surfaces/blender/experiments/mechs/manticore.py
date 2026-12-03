"""MANTICORE: concept sheets 39 (the hero view: surface language) and 40 (the readout: geometry and part detail),
design intent batch3-design-prompts.md (ruling aetheria-release:ruling:concept-prompt-is-design-intent).

The skeleton is bodyplan.py's: a hull_frame root, four legs on its corner slewing pivots (coxa yaw, hip pitch,
knee pitch, the foot's ankle), a tail of three links on the dorsal pivot (yaw, J0, J1, J2) and the launcher on its
own elevation pin, two arms on the belly pivots. Every joint is a kit joint with limits (brokkr_kitbash.joint).
The tail's four pitch joints are driven by twin rams seated by ram core over each joint's whole range.

Build order (the brief's): the tail, then the hull, then the legs, arms and feet. Each finished part is frozen.

MANTICORE_STAGE: skeleton, tail, hull, full (default). MECH_QUICK renders by Workbench. Writes under
MECH_OUT/manticore/: <stage>_<view>.png and <stage>_sil_<view>.png at the solved views (hero39, side40,
front40), tail_<pose>.png (the tail's range: stowed, raised, aimed), <stage>_turn_*.png, manticore_joints.json,
manticore_cameras.json (each view's solved camera and misses), manticore_cages.json (every free cage's counts),
manticore_rams.json."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import bodyplan as BP
import manticore_form as MF
import manticore_body as MB
import camsolve
import feet
import hardpoint as H
import weapons_missile, weapons_energy, weapons_ballistic
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
M.cache_kits()
F, T = M.frame_at, Matrix.Translation
STAGES = ("skeleton", "tail", "hull", "full")
STAGE = os.environ.get("MANTICORE_STAGE", "full")
AT = STAGES.index(STAGE)
QUICK = bool(os.environ.get("MECH_QUICK"))
OUT = Path(os.environ["MECH_OUT"]) / "manticore"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)

# --- the skeleton -----------------------------------------------------------------------------------------------------
hullf = M.place("hull_frame", "Hull", mat="machine", **MF.FRAME)
hullf.location.z = MF.HULL_Z0
M.update()
mirror = lambda p, s: Vector((s * p[0], p[1], p[2]))  # noqa: E731
LEGS = {}
for key, spec in MF.LEGS.items():
    for s, side in ((-1, "l"), (1, "r")):
        tag = f"Leg{key.upper()}{side.upper()}"
        hip, knee, ankle = (mirror(spec[k], s) for k in ("hip", "knee", "ankle"))
        LEGS[key + side] = BP.leg(tag, hullf, spec["socket"] % side, MF.FRAME["rf" if key == "f" else "rb"], spec["coxa"], spec["links"], hip, knee, ankle, spec["foot"]["drop"])
tail = BP.chain("Tail", hullf, "dorsal", MF.FRAME["tr"], MF.TAIL["coxa"], MF.TAIL["links"], MF.TAIL["pins"], MF.TAIL["end"])
# the launcher's elevation pin: the wrist level, the launcher's bore forward
M.aim_roll(tail[-1], (0, 0, 1), (0, 1, 0.05))
ARMS = {}
for s, side in ((-1, "l"), (1, "r")):
    drop, w, d, pin = MF.ARMS["coxa"]
    cx = M.attach(M.place("coxa", f"Arm{side.upper()}.Coxa", mat="machine", ring_r=MF.FRAME["ar"], drop=drop, width=w, depth=d, pin_r=pin), "base", hullf, MF.ARMS["socket"] % side)
    M.aim_roll(cx, (0, 1, 0), (0, 1, 0))
    L, uw, ud = MF.ARMS["upper"]
    up = M.attach(M.place("link", f"Arm{side.upper()}.Upper", mat="machine", length=L, width=uw, depth=ud, pin_r=pin), "tongue", cx, "clevis")
    M.aim_roll(up, (0, 0, 1), MF.ARMS["aim"])
    ARMS[side] = (cx, up)

# joint records: the brief's every degree of freedom, with limits
for key, parts in LEGS.items():
    cx, fem, tib = parts
    BP.record(cx, f"hip_yaw_{key}", -30, 30, (0, 1, 0), (1, 0, 0))
    BP.record(fem, f"hip_pitch_{key}", -35, 40, (0, 0, 1), (0, 0, 1))
    BP.record(tib, f"knee_{key}", -45, 40, (0, 0, 1), (0, 1 if key[0] == "f" else -1, 0))
tl = MF.TAIL_LIMITS
SENSE = {"yaw": BP.record(tail[0], "tail_yaw", *tl["yaw"], (0, 1, 0), (1, 0, 0))}
for k, name in enumerate(("j0", "j1", "j2")):
    BP.record(tail[k + 1], f"tail_{name}", *tl[name], (0, 0, 1), (0, 1, 0))
BP.record(tail[4], "launcher_elevation", *tl["elev"], (0, 0, 1), (0, 0, 1))
for side, (cx, up) in ARMS.items():
    BP.record(cx, f"arm_yaw_{side}", -40, 40, (0, 1, 0), (1, 0, 0))
    BP.record(up, f"arm_pitch_{side}", -30, 50, (0, 0, 1), (0, 0, 1))
M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal"})
M.update()
print("SKELETON s", round(time.time() - t0, 1), flush=True)


def tail_pose(angles):
    BP.pose(tail[0], angles["yaw"])
    for k, name in enumerate(("j0", "j1", "j2")):
        BP.pose(tail[k + 1], angles[name])
    BP.pose(tail[4], angles["elev"])
    M.update()


# --- 1. the tail ------------------------------------------------------------------------------------------------------
RAMS = []
launcher = None
if AT >= 1:
    BP.part("tail dress", MB.tail_dress, tail)
    # the launcher on the elevation pin, its bore forward and level at the standing pose
    el = tail[4]
    face = M.sockets(el)["face"]
    lb = M.Build("Launcher", el, el.matrix_world.inverted() @ T(face.translation + Vector((0, 0.15, 0.3))))
    weapons_missile.manticore_launcher(lb, "M")
    launcher = lb
    launcher_objs = BP.part("launcher", lb.done)
    MUZZLE = Matrix(lb.frames["muzzle"])           # in the elevation part's frame
    # rams: twin rams across J0, J1 and J2 on the concave face, one under the launcher

    def dress_of(part):
        return [part] + [o for o in part.children if o.type == "MESH" and ".ram." not in o.name]

    def seats(link, L, d, zr, hs, inner=None, xs=(0.0,)):
        iy = MB.inner_y(link) if inner is None else inner
        return [(x, iy * (0.5 * d + h), z * L) for z in zr for h in hs for x in xs]

    def length(link):
        return (M.sockets(link)["clevis"].translation - link.matrix_world.translation).length

    cx, s1, s2, s3, el = tail
    L1, L2, L3 = length(s1), length(s2), length(s3)
    (_, w1, d1), (_, w2, d2), (_, w3, d3) = MF.TAIL["links"]
    drop, cw, cd, _ = MF.TAIL["coxa"]
    steps = lambda a, b, n: [a + (b - a) * i / (n - 1) for i in range(n)]  # noqa: E731
    # convex side: over a joint's whole range a direct ram on the concave side passes its dead centre (ram core
    # refuses every seat of 220 at +-35 deg); on the convex side it does not. The twin rams flank the carapace.
    cv = lambda link: (-MB.inner_y(link),)  # noqa: E731
    tw = lambda w: (-(0.62 * w + 0.17), 0.62 * w + 0.17)  # noqa: E731
    asks = [
        ("TailJ0", s1, 0.08, [(0.0, sy * y, z) for sy in (-1, 1) for y in (0.5, 0.7, 0.9, 1.1) for z in (drop - 0.15, drop - 0.3)], BP.child_seats(d1, (0.4, 0.55, 0.7, 0.85), sides=(MB.inner_y(s1),)), (-0.84, 0.84)),
        ("TailJ1", s2, 0.07, BP.parent_seats(L1, d1, sides=cv(s1)), BP.child_seats(d2, sides=cv(s2)), tw(w2)),
        ("TailJ2", s3, 0.06, BP.parent_seats(L2, d2, sides=cv(s2)), BP.child_seats(d3, sides=cv(s3)), tw(w3)),
        ("TailElev", el, 0.045, BP.parent_seats(L3, d3), BP.child_seats(0.5, (0.45, 0.6, 0.75), angles=(60, 75, 90, 105)), (-0.72, 0.72)),
    ]
    for name, child, bore, sa, sb, offs in asks:
        avoid = {"parent": ("parent", dress_of(child.parent)), "child": ("child", dress_of(child) + ([o for o in launcher_objs] if child is el else []))}
        RAMS.append(BP.hinge_ram(name, child, bore, sa, sb, avoid, offsets=offs, min_arm=1.1 * bore))
    BP.draw_rams(RAMS)
    print("TAIL s", round(time.time() - t0, 1), "rams", [bool(r) for r in RAMS], flush=True)

# --- 2. the hull ------------------------------------------------------------------------------------------------------
if AT >= 2:
    mass, shells = BP.part("hull", MB.hull, hullf)
    tree = MB.hull_surface(mass)
    BP.part("rear pivot", MB.pivot_housing, hullf, tree)
    for k, socket in enumerate(("hip_fl", "hip_fr", "hip_bl", "hip_br")):
        BP.part(f"corner {socket}", MB.corner_housing, hullf, socket, MF.FRAME["rf" if k < 2 else "rb"], k < 2)
    for x, y, z in MF.LASERS:
        lz = M.Build(f"Laser{'L' if x < 0 else 'R'}", hullf, hullf.matrix_world.inverted() @ T((x, y - 1.25, z)))
        weapons_energy.manticore_laser(lz, "M", length=1.05)
        BP.part(f"laser {x:+.1f}", lz.done)

# --- 3. legs, feet, arms ----------------------------------------------------------------------------------------------
FEET = {}
if AT >= 3:
    for key, parts in LEGS.items():
        front = key[0] == "f"
        BP.part(f"leg {key}", MB.leg_dress, f"Leg{key.upper()}", parts, front)
        spec = MF.LEGS[key[0]]["foot"]
        ft = feet.manticore_paws(f"Foot{key.upper()}", shin=parts[-1], socket="clevis", **spec)
        ft.level(0.0)
        FEET[key] = BP.part(f"foot {key}", ft.done)
        try:
            BP.record(ft.core, f"ankle_{key}", -30, 30, (0, 1, 0), (0, 0, 1))
        except SystemExit as e:
            print("ANKLE", key, e, flush=True)
    for side, (cx, up) in ARMS.items():
        BP.part(f"arm {side}", MB.arm_dress, f"Arm{side.upper()}", cx, up, -1 if side == "l" else 1)
        tip = M.sockets(up)["clevis"]
        fwd = Vector(MF.ARMS["aim"]).normalized()
        g = M.Build(f"ArmGun{side.upper()}", up, up.matrix_world.inverted() @ T(tip.translation + Vector((0, 0.05, -0.05))))
        weapons_ballistic.manticore_arm_gun(g, "S")
        ARMS[side] = (cx, up, Matrix(g.frames["muzzle"]))
        BP.part(f"arm gun {side}", g.done)
M.update()
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "LOW", round(lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "LENGTH", round(hi.y - lo.y, 2), "stage", STAGE, "build s", round(time.time() - t0, 1), flush=True)

# --- reports ----------------------------------------------------------------------------------------------------------
import brokkr_mesh_polish
bpy.ops.brokkr_kitbash.joints(object_name=hullf.name)
JOINTS = json.loads(getattr(bpy.context.window_manager, brokkr_mesh_polish.RESULT))
(OUT / "manticore_joints.json").write_text(json.dumps(JOINTS, indent=1), encoding="utf-8")
print("JOINTS", len(JOINTS["joints"]), "rows; limited", sum(1 for r in JOINTS["joints"] if r.get("limits")), flush=True)
(OUT / "manticore_cages.json").write_text(json.dumps(BP.STATS, indent=1), encoding="utf-8")
for k, v in BP.STATS.items():
    print("CAGESTAT", k, json.dumps(v), flush=True)


def ram_report():
    rep = {}
    ram = BP.ramcore()
    for e in RAMS:
        if e is None:
            continue
        f = e.fit
        lo_, hi_ = BP.limits(e.child)
        rep[e.name] = {"bore": e.ram.bore, "offsets": list(f.m.offsets), "range": [lo_, hi_], "report": f.report(), "clear_min": float(f.clear_min), "arm_min": float(f.arm_min),
                       "stroke_spare": float(f.spare)}
    return rep


(OUT / "manticore_rams.json").write_text(json.dumps(ram_report(), indent=1), encoding="utf-8")

# --- the cameras: solved from the marks against the build's joints --------------------------------------------------
def joints_world():
    M.update()
    J = {}
    if True:
        J.update({"j0": M.sockets(tail[0])["clevis"].translation, "j1": M.sockets(tail[1])["clevis"].translation,
                  "j2": M.sockets(tail[2])["clevis"].translation, "j3": M.sockets(tail[3])["clevis"].translation,
                  })
        if AT >= 1:
            J["launcher"] = tail[4].matrix_world @ MUZZLE.translation
    J.update({f"laser_{'l' if x < 0 else 'r'}": Vector((x, y + 0.12, z)) for x, y, z in MF.LASERS})
    J["cockpit"] = Vector((0, 2.55, 2.32))
    for key, (cx, fem, tib) in LEGS.items():
        J[f"knee_{key}"] = M.sockets(fem)["clevis"].translation
        a = M.sockets(tib)["clevis"].translation
        J[f"foot_{key}"] = Vector((a.x, a.y, 0.0))
    for side, v in ARMS.items():
        if len(v) == 3:
            J[f"muzzle_{side}"] = v[1].matrix_world @ v[2].translation
    return {k: [float(c) for c in p] for k, p in J.items()}


def solve_fixed(world, pixels, box, model, lenses=(24, 30, 35, 42, 50, 60, 80, 100, 130, 170, 220)):
    """camsolve's fit at a series of fixed lenses (36 mm across the box): the small orthographic-looking views of
    sheet 40 run the free focal length off to infinity. The best lens wins; the result has solve()'s keys that
    the renders read."""
    import numpy as np
    names = list(pixels)
    W, Pp = np.array([world[k] for k in names], float), np.array([pixels[k] for k in names], float)
    c0 = [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2]
    best = None
    for lens in lenses:
        f = lens * (box[2] - box[0]) / 36.0
        try:
            rms, p, cam, X, angle = camsolve._fit(W, Pp, c0, model, f_fixed=f)
        except (OverflowError, ValueError):
            continue
        if best is None or rms < best[0]:
            best = (rms, cam, X, lens)
    rms, cam, X, lens = best
    off = np.asarray(cam["C"]) - X.mean(0)
    res = camsolve.project(cam, X) - Pp
    worst = int(np.argmax(np.linalg.norm(res, axis=1)))
    return {"C": [float(v) for v in cam["C"]], "R": [[float(v) for v in r] for r in cam["R"]], "f": float(cam["f"]), "c": [float(v) for v in cam["c"]], "box": list(box),
            "names": names, "rms": float(rms), "model": model + "@fixed", "lens": float(lens), "worst": [names[worst], float(np.linalg.norm(res[worst]))],
            "azimuth": float(math.degrees(math.atan2(-off[0], off[1]))), "elevation": float(math.degrees(math.atan2(off[2], math.hypot(off[0], off[1])))),
            "distance": float(np.linalg.norm(off)), "residuals": {k: [float(v) for v in r] for k, r in zip(names, res)}}


TAIL_MARKS = ("j0", "j1", "j2", "j3", "launcher")
J = joints_world()
CAMS = {}
for view, mk in MF.MARKS.items():
    names = [k for k in mk["joints"] if k in J]
    if len(names) < 6:
        continue
    model = "auto" if view == "hero39" else "upright"
    solve_names = [k for k in names if not (view == "hero39" and (k in TAIL_MARKS or k.startswith("foot")))]   # 39 draws a bigger tail and a wider stance than 40's geometry: its camera is solved on the body
    try:
        cam = camsolve.solve({k: J[k] for k in solve_names}, {k: mk["joints"][k] for k in solve_names}, mk["box"], model=model)
    except (OverflowError, ValueError) as e:
        cam = solve_fixed({k: J[k] for k in solve_names}, {k: mk["joints"][k] for k in solve_names}, mk["box"], "upright")
    pr = camsolve.project(cam, [J[k] for k in names])
    cam["all_residuals"] = {k: [float(pr[i][0] - mk["joints"][k][0]), float(pr[i][1] - mk["joints"][k][1])] for i, k in enumerate(names)}
    CAMS[view] = cam
    print(f"CAMERA {view}: {len(names)} marks, model {cam['model']}, rms {cam['rms']:.1f} px, lens {cam['lens']:.0f} mm, az {cam['azimuth']:.0f}, el {cam['elevation']:.0f}, dist {cam['distance']:.1f}; worst {cam['worst'][0]} {cam['worst'][1]:.0f}", flush=True)
(OUT / "manticore_cameras.json").write_text(json.dumps({"world": J, "views": CAMS}, indent=1), encoding="utf-8")
if os.environ.get("MANTICORE_NO_RENDER"):
    raise SystemExit(0)

# --- views ------------------------------------------------------------------------------------------------------------
import paint
paint.apply("paladin", mud_top=0.9, wet_top=1.6)
rig, cam, centre, radius = M.stage_field(8 if QUICK else int(os.environ.get("MECH_SAMPLES", 40)))
scene = bpy.context.scene
WIDTH = {"hero39": 1024, "side40": 900, "front40": 645}
for view, solved in CAMS.items():
    W = WIDTH[view] if not QUICK else int(0.8 * WIDTH[view])
    M.silhouette(rig, cam, radius, 0, 0, OUT / f"{STAGE}_sil_{view}.png", (W, 0), solved=solved)
    if QUICK:
        M.preview(rig, cam, solved, OUT / f"{STAGE}_{view}.png", W)
    else:
        far = view != "hero39"          # 40's small views solve to a far, long-lens camera at the ground's height: the stage is left out
        under = [o for o in scene.objects if o.get("stage") and not o.hide_render] if far else []
        for o in under:
            o.hide_render = True
        if far:
            scene.render.film_transparent, scene.render.image_settings.color_mode = True, "RGBA"
        M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_{view}.png", (W, W), solved=solved)
        for o in under:
            o.hide_render = False
        scene.render.film_transparent, scene.render.image_settings.color_mode = False, "RGB"
if AT >= 1 and not os.environ.get("MANTICORE_NO_TAILSHEET"):
    for pose_name, angles in MF.TAIL_POSES.items():
        tail_pose(angles)
        BP.draw_rams(RAMS)
        if QUICK:
            scene.render.engine = "BLENDER_WORKBENCH"
        M.shot(rig, cam, radius, -62, 8.0, OUT / f"tail_{pose_name}.png", (900, 900), margin=0.85, lens=70.0)
    tail_pose(MF.TAIL_POSES["raised"])
    BP.draw_rams(RAMS)
for az in ((35,) if QUICK else (35, 90, -90, 180)):
    if QUICK:
        scene.render.engine = "BLENDER_WORKBENCH"
    M.shot(rig, cam, radius, az, 8.0, OUT / f"{STAGE}_turn_{az:+04d}.png", (1000, 1000), margin=0.85, lens=70.0)
if STAGE == "full" and not QUICK:
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "manticore.blend"))
print("total s", round(time.time() - t0, 1))
