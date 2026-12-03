"""MANTICORE: concept sheets 39 (the hero view: surface language, the forward hull, the tail's size) and 40 (the
readout: the body's geometry and part detail), design intent batch3-design-prompts.md (ruling
aetheria-release:ruling:concept-prompt-is-design-intent).

The skeleton is bodyplan.py's: a hull_frame root, four legs on its corner slewing pivots (coxa yaw, hip pitch,
knee pitch, the foot's ankle), a tail of three links on the dorsal pivot's tall coxa (yaw, J0, J1, J2) and the
launcher on its own elevation pin, two arms on the belly pivots. Every joint is a kit joint with limits
(brokkr_kitbash.joint).

Pass 2 (follow-ups manticore-forward-hull-reads-as-face and manticore-tail-rams-convex-side): the hull mass first
along 39's character line (a low broad deck rising into the tail's pivot), then three pods forward of it, each its
own free-cage shell (the cockpit pod tallest and furthest forward, a laser pod each side whose front is its own
armour with the aperture cut low under a hood), then the deck's lapped plates; the pods' traced runs are fitted to
39 through the kept hero camera (brokkr_reference.fit_shell) and a fit is taken only where it moves no cage point
past manticore_form.FIT_MAX_MOVE. The tail is 40's scaled to 39's longer one, broad, its plates real shells; it
stows lying along the deck (J0 swings 150 degrees), so J0, J1 and J2 are driven inside the curl by four-bars
(manticore_fourbars.json, fourbar_design.py) checked by ram core's gates and clearance against the build. The
front shields carry MANTICORE and 07. Renders use the kept cameras (manticore_cameras_pass1.json) so the passes
compare; the side view is framed to hold the whole build.

Build order: the tail, then the hull, then the tail's drives (they clear the deck), then the legs, arms and feet.
Each finished part is frozen.

MANTICORE_STAGE: skeleton, tail, hull, full (default). MECH_QUICK renders by Workbench. MANTICORE_NO_FIT skips
trace-fit, MANTICORE_SOLVED renders at the freshly solved cameras. Writes under MECH_OUT/manticore/:
<stage>_<view>.png and <stage>_sil_<view>.png at the kept views (hero39, side40, front40), <stage>_close_*.png (the
forward hull and the tail close), tail_<pose>.png (stowed, raised, aimed), <stage>_turn_*.png,
manticore_joints.json, manticore_cameras.json (each view's solved camera and misses, and the kept ones),
manticore_cages.json (every free cage's counts), manticore_rams.json, manticore_fits.json (trace-fit and each
drive's side), manticore_boxes.json (the framed side view)."""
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


def dress_of(part):
    return [part] + [o for o in part.children if o.type == "MESH" and ".ram." not in o.name]


def fit_rams(hull_objs=()):
    """The tail's drives, on the concave side, inside the curl as 39 draws them. J0 swings 150 degrees (standing to
    stowed along the deck), past any direct ram: a bell crank (ram core) on the pivot's coxa, its clearance read
    against the deck it folds over. J1 and J2: a direct ram on the concave side on an offset clevis (seats stood
    off the link on brackets, up to 0.6 m), so the line of action stays off the pin over the range; the elevation:
    a direct ram under the launcher. A joint whose concave drive finds no seat falls back to the convex side and
    is reported (manticore_rams.json says which)."""
    out = {}
    cx, s1, s2, s3, el = tail
    L = lambda link: (M.sockets(link)["clevis"].translation - link.matrix_world.translation).length  # noqa: E731
    L1, L2, L3 = L(s1), L(s2), L(s3)
    (_, w1, d1), (_, w2, d2), (_, w3, d3) = MF.TAIL["links"]
    tw = lambda w: (-(0.62 * w + 0.17), 0.62 * w + 0.17)  # noqa: E731
    near_hull = [o for o in hull_objs if o.type == "MESH" and any(k in o.name for k in ("Deck.Aft", "Deck.Mid", "Spine", "Pivot", "Hull.mass"))]
    # J0: a designed four-bar (ram core: the excavator bucket's linkage), drawn on both sides of S1
    designs = json.loads((Path(__file__).resolve().parent / "manticore_fourbars.json").read_text(encoding="utf-8"))

    def four_bar(name, child, bore, avoid, min_arm):
        J = M.sockets(child.parent)["clevis"].translation.copy()
        for k, d in enumerate(designs[name]["designs"]):
            pins = {key: J + Vector((MF.LINK_X[name], y, z)) for key, (y, z) in d.items()}
            e = BP.linkage_ram(name, child, bore, "four_bar", pins, avoid, min_arm=min_arm, scales=(1.0,))
            if e:
                print(f"FOURBAR {name}: design {k} of {len(designs[name]['designs'])} clears the build", flush=True)
                e.design = k
                return e
        return None
    avoid = {"parent": ("parent", dress_of(cx) + near_hull), "child": ("child", dress_of(s1))}
    e = four_bar("TailJ0", s1, 0.085, avoid, 0.08)
    if e:
        e.mirror = True
        out["TailJ0"] = (e, "concave, four-bar (both sides)")
    else:
        out["TailJ0"] = (None, "no designed four-bar clears the build: J0 undriven")
    # J1, J2: direct, concave side, offset clevis
    for name, child, Lp, dp, dc, wc, bore in (("TailJ1", s2, L1, d1, d2, w2, 0.075), ("TailJ2", s3, L2, d2, d3, w3, 0.065)):
        avoid = {"parent": ("parent", dress_of(child.parent)), "child": ("child", dress_of(child))}
        if name in designs:
            e = four_bar(name, child, bore, avoid, 0.06)
            if e:
                e.mirror = True
                out[name] = (e, "concave, four-bar (both sides)")
                continue
        iy = MB.inner_y(child.parent)
        sa = [(0.0, iy * (0.5 * dp + h), Lp * (1.0 - bk)) for bk in (0.55, 0.7, 0.85) for h in (0.15, 0.3, 0.45, 0.6)]
        sb = BP.child_seats(dc, (0.45, 0.65, 0.85), angles=(25, 40, 55, 70, 85), sides=(MB.inner_y(child),))
        avoid = {"parent": ("parent", dress_of(child.parent)), "child": ("child", dress_of(child))}
        e = BP.hinge_ram(name, child, bore, sa, sb, avoid, offsets=tw(wc), min_arm=1.1 * bore)
        if e:
            out[name] = (e, "concave, offset clevis")
            continue
        par = child.parent
        Jp = M.sockets(par)["clevis"].translation.copy()
        up_ = (Jp - par.matrix_world.translation).normalized()
        fp = par.matrix_world.to_3x3() @ Vector((0, MB.inner_y(par), 0))
        fc = child.matrix_world.to_3x3() @ Vector((0, MB.inner_y(child), 0))
        uc = (M.sockets(child)["clevis"].translation - Jp).normalized()
        X = Vector((0.0, 0, 0))
        seats = {"a": [Jp - up_ * (bk * Lp) + fp * (0.5 * dp + h) for bk in (0.6, 0.8) for h in (0.12, 0.3)],
                 "rocker": [Jp - up_ * bk + fp * (0.5 * dp + h) for bk in (0.25, 0.4) for h in (0.08, 0.22)],
                 "c": [Jp + uc * ru + fc * (0.5 * dc + h) for ru in (0.08, 0.22) for h in (0.06, 0.18)], "link": (0.25, 0.45, 3)}
        e = BP.linkage_ram(name, child, bore, "four_bar", seats, avoid, offsets=tw(wc), min_arm=0.06)
        if e:
            out[name] = (e, "concave, four-bar")
            continue
        cv = (-MB.inner_y(child.parent),)
        e = BP.hinge_ram(name, child, bore, BP.parent_seats(Lp, dp, sides=cv), BP.child_seats(dc, sides=(-MB.inner_y(child),)), avoid, offsets=tw(wc), min_arm=1.1 * bore)
        out[name] = (e, "convex (concave found no seat)") if e else (None, "no seat either side")
    avoid = {"parent": ("parent", dress_of(s3)), "child": ("child", dress_of(el) + list(launcher_objs))}
    e = BP.hinge_ram("TailElev", el, 0.045, BP.parent_seats(L3, d3), BP.child_seats(0.5, (0.45, 0.6, 0.75), angles=(60, 75, 90, 105)), avoid, offsets=(-0.72, 0.72), min_arm=1.1 * 0.045)
    out["TailElev"] = (e, "direct") if e else (None, "no seat")
    RAMS[:] = [v[0] for v in out.values()]
    RAM_SIDES.update({k: v[1] for k, v in out.items()})
    BP.draw_rams(RAMS)
    print("RAMS", {k: v[1] for k, v in out.items()}, flush=True)


RAM_SIDES = {}


def trace_fit():
    """The pods' hard runs fitted to their traces on sheet 39 through the kept hero camera (brokkr_reference.fit_shell):
    a shell whose fit every trace explains is rebuilt from the fitted sheet; a refused fit leaves the shell as built
    and its readings are reported. Returns {shell: report}."""
    import addon_utils
    import brokkr_kitbash
    import brokkr_mesh_polish
    if addon_utils.enable("brokkr_reference", default_set=True) is None:
        raise SystemExit("brokkr_reference could not be enabled")
    scene = bpy.context.scene
    camo = bpy.data.objects.new("FitCam", bpy.data.cameras.new("FitCam"))
    rig = bpy.data.objects.new("FitRig", None)
    scene.collection.objects.link(camo)
    scene.collection.objects.link(rig)
    M.solved_view(rig, camo, KEPT["hero39"], 1024)
    out = {}
    for name, lines in MF.TRACES39.items():
        obj = bpy.data.objects[name]
        traces = [{"camera": camo.name, "box": [0, 0, 1024, 1024], "run": {"verts": POD_RUNS[name][run]}, "side": 1, "line": line} for run, line in lines.items()]
        res = bpy.ops.brokkr_reference.fit_shell(object_name=name, traces=json.dumps(traces), share=MF.FIT_SHARE, tol=MF.TRACE_TOL)
        got = json.loads(getattr(bpy.context.window_manager, brokkr_mesh_polish.RESULT) or "{}")
        moved = max((pt["moved_m"] for pt in got.get("points", [])), default=0.0)
        if "FINISHED" in res and "sheet" in got and moved > MF.FIT_MAX_MOVE:
            out[name] = {"fitted": False, "why": f"the fit moves a cage point {moved:.2f} m, over {MF.FIT_MAX_MOVE} m: the traces and the kept camera disagree; the shell stays as authored",
                         "traces": dict(zip(lines, got["traces"]))}
        elif "FINISHED" in res and "sheet" in got:
            sheet = got["sheet"]
            mat = next((k for k, m in M.MATS.items() if obj.data.materials and m == obj.data.materials[0]), "khaki")
            thick = obj.modifiers["Kit Solidify"].thickness if "Kit Solidify" in obj.modifiers else 0.09
            bpy.data.objects.remove(obj, do_unlink=True)
            M.shell_action(name, sheet, M.Build(name, hullf, hullf.matrix_world.inverted()), mat, thickness=thick, levels=2)
            out[name] = {"fitted": True, "traces": dict(zip(lines, got["traces"])), "moved_max_m": moved,
                         "prior_share_max": max((pt["prior_share"] for pt in got["points"]), default=0.0)}
        else:
            out[name] = {"fitted": False, "refusal": str(got.get("error") or got.get("message") or got)[:600]}
        print("TRACEFIT", name, json.dumps(out[name]), flush=True)
    bpy.data.objects.remove(camo, do_unlink=True)
    bpy.data.objects.remove(rig, do_unlink=True)
    return out


KEPT = json.loads((Path(__file__).resolve().parent / "manticore_cameras_pass1.json").read_text(encoding="utf-8"))["views"]
FITS = {}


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
    print("TAIL s", round(time.time() - t0, 1), flush=True)

# --- 2. the hull ------------------------------------------------------------------------------------------------------
HULL_OBJS, POD_RUNS = [], {}
if AT >= 2:
    before = set(bpy.data.objects.keys())
    mass, shells, POD_RUNS = BP.part("hull", MB.hull, hullf, freeze=False)
    tree = MB.hull_surface(mass)
    BP.part("rear pivot", MB.pivot_housing, hullf, tree)
    for k, socket in enumerate(("hip_fl", "hip_fr", "hip_bl", "hip_br")):
        BP.part(f"corner {socket}", MB.corner_housing, hullf, socket, MF.FRAME["rf" if k < 2 else "rb"], k < 2)
    for x, y, z in MF.LASERS:
        lz = M.Build(f"Laser{'L' if x < 0 else 'R'}", hullf, hullf.matrix_world.inverted() @ T((x, y - 1.0, z)))
        weapons_energy.manticore_laser(lz, "M", length=1.05, r=0.12)
        BP.part(f"laser {x:+.1f}", lz.done)
    if not os.environ.get("MANTICORE_NO_FIT"):
        FITS = trace_fit()
    print("FROZEN hull", BP.frozen(before), flush=True)
    HULL_OBJS = [bpy.data.objects[n] for n in set(bpy.data.objects.keys()) - before]
if AT >= 1:
    fit_rams(HULL_OBJS)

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
    J["cockpit"] = Vector(MF.COCKPIT)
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
(OUT / "manticore_cameras.json").write_text(json.dumps({"world": J, "views": CAMS, "kept": KEPT}, indent=1), encoding="utf-8")
(OUT / "manticore_fits.json").write_text(json.dumps({"tracefit": FITS, "rams": RAM_SIDES}, indent=1), encoding="utf-8")
if os.environ.get("MANTICORE_NO_RENDER"):
    raise SystemExit(0)

# --- views ------------------------------------------------------------------------------------------------------------
import paint
paint.apply("paladin", mud_top=0.9, wet_top=1.6)
rig, cam, centre, radius = M.stage_field(8 if QUICK else int(os.environ.get("MECH_SAMPLES", 40)))
scene = bpy.context.scene
WIDTH = {"hero39": 1024, "side40": 900, "front40": 645}
RENDER = {v: KEPT.get(v, c) for v, c in CAMS.items()} if not os.environ.get("MANTICORE_SOLVED") else CAMS     # the kept cameras: pass 1's, so the passes compare


def framed(view, solved, pad=10):
    """The view's box on the sheet opened out to hold the whole build as the camera draws it: the union of the
    concept's panel and the build's projected bounds, padded (pass 1 cut off the side view's feet and tail)."""
    import numpy as np
    lo_, hi_ = M.bounds()
    corners = [(x, y, z) for x in (lo_.x, hi_.x) for y in (lo_.y, hi_.y) for z in (max(lo_.z, 0.0), hi_.z)]
    px = camsolve.project(solved, np.array(corners))
    b = MF.MARKS[view]["box"]
    return [float(min(b[0], px[:, 0].min() - pad)), float(min(b[1], px[:, 1].min() - pad)), float(max(b[2], px[:, 0].max() + pad)), float(max(b[3], px[:, 1].max() + pad))]


BOX = {"side40": framed("side40", RENDER["side40"])} if "side40" in RENDER else {}
(OUT / "manticore_boxes.json").write_text(json.dumps(BOX), encoding="utf-8")
print("SIDE BOX", BOX, flush=True)
for view, solved in RENDER.items():
    W = WIDTH[view] if not QUICK else int(0.8 * WIDTH[view])
    M.silhouette(rig, cam, radius, 0, 0, OUT / f"{STAGE}_sil_{view}.png", (W, 0), solved=solved, box=BOX.get(view))
    if QUICK:
        M.preview(rig, cam, solved, OUT / f"{STAGE}_{view}.png", W, box=BOX.get(view))
    else:
        far = view != "hero39"          # 40's small views solve to a far, long-lens camera at the ground's height: the stage is left out
        under = [o for o in scene.objects if o.get("stage") and not o.hide_render] if far else []
        for o in under:
            o.hide_render = True
        if far:
            scene.render.film_transparent, scene.render.image_settings.color_mode = True, "RGBA"
        M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_{view}.png", (W, W), solved=solved, box=BOX.get(view))
        for o in under:
            o.hide_render = False
        scene.render.film_transparent, scene.render.image_settings.color_mode = False, "RGB"


def closeup(path, target, eye, lens=45.0, size=(1000, 760)):
    """A close view of part of the build (the forward hull, the tail's base) from `eye`, looking at `target`."""
    eye, target = Vector(eye), Vector(target)
    rot = (target - eye).to_track_quat("-Z", "Y").to_matrix().to_4x4()
    cam.matrix_world = Matrix.Translation(eye) @ rot
    cam.data.sensor_fit, cam.data.sensor_width, cam.data.lens, cam.data.shift_x, cam.data.shift_y = "HORIZONTAL", 36.0, lens, 0.0, 0.0
    scene.render.resolution_x, scene.render.resolution_y = size
    if QUICK:
        scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


CLOSE = {"front_hero": ((0.0, 2.3, 1.9), (-5.2, 9.6, 2.1), 40.0), "front_square": ((0.0, 2.6, 1.9), (0.0, 11.0, 2.2), 40.0),
         "front_high": ((0.0, 1.6, 2.0), (-4.0, 8.5, 5.5), 40.0), "tail_side": ((0.0, -2.4, 4.0), (-11.0, -1.6, 4.0), 40.0)}
for tag, (target, eye, lens) in CLOSE.items():
    closeup(OUT / f"{STAGE}_close_{tag}.png", target, eye, lens)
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
