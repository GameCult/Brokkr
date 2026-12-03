"""WYVERN: the concept sheet images/35.webp and its design prompt (batch3-design-prompts.md, ruling
aetheria-release:ruling:concept-prompt-is-design-intent). Third pass: the torso, head and legs rebuilt as hard plates
authored by their faces (wyvern_form's tables, wyvern_hard's builder: the method of bastion_form, paladin_form and
raptor_form), with stepped bolted panels, fittings, rams and hoses on top. Kept from the second pass: the skeleton,
the cameras (the hero solved with the wings' pose from 17 marks, wyvern_hero.py), the wings' kit chains, poses, stow
and the fold's clearance sweep.

  torso         a tall narrow hull 2.1 m across the chest (the second pass's was 1.76 and read slim and empty): a dark
                core of three hard solids, 30 plates over it (wyvern_form.TORSO), the lapels hard on the corners their
                trace-fit gave the second pass, the projector in its hexagonal shroud with a brow and cheeks round it,
                rams, struts and hoses through the waist.
  head          tall and narrow, the amber dome its face, in a well between two cheek plates (wyvern_form.HEAD); the
                dome is the mech's one soft form.
  legs          three links, digitigrade, under hard plate (wyvern_form.thigh, shin, cannon): a jump unit in each calf,
                reinforced ringed bearings at hip, knee, hock and ankle.
  wings         the second pass's sections, sized and posed as it left them; on them stepped bolted panels and more
                recessed radiators (wings.plating, radiator); the tip and the trailing edge moved to the hero's traced
                lines lifted onto the posed wing's plane (wyvern_trail.py; not a fit), the flaps inside that outline;
                the missiles' noses proud of their tubes; the tail number and the unit mark through surface.decal.
  paint         paint.py and surface.py of nibu/fable-paint-2: MechGlass amber on the canopy; the preset's one paint
                in three tones (pale, drab, dark) as the hero's plates are.

Where the sheet disagrees with itself the hero view is favoured, and where the sheet and the prompt disagree the
prompt is the intent and the inset gives the look:
  wing sweep         the hero's wings are swept forward (solved); the side elevation draws them swept 5 m aft
  legs               the hero draws a two-link leg; the prompt says long and digitigrade: three links (bodyplan.legs)
  missile batteries  the prompt: beneath the wing roots, in housings: in the root's notch
  jump units         the prompt: in the calves
  wing nozzles       the prompt: integrated: bells in the trailing structure
  chest projector    the prompt: in a deep cylindrical socket with reinforcement and cooling channels

WYVERN_STAGE: wings (the wings on a bare frame), mass (legs, the solid torso and head, wings), full (default).
WYVERN_POSE: stowed, mid or spread (default; the hero's and the elevations'). WYVERN_SWEEP=1 runs the fold's
clearance sweep and writes wyvern_clearance.json. MECH_QUICK renders by Workbench. Writes under MECH_OUT/wyvern/."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import bodyplan
import camsolve
import feet
import wings as W
import wyvern_body as B
import wyvern_form as WF
import wyvern_hard as HD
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
import surface
surface.materials()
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
    FOOT = (1.7, 2.4, ankle.y - CROSS)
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
print("WAIST", [round(c, 3) for c in WAIST], "legs s", round(time.time() - t0, 1), flush=True)

# --- the wings: the character, built before the torso -----------------------------------------------------------------------
FR = T(WAIST) @ Matrix.Rotation(-math.radians(B.LEAN), 4, "X")      # the torso's frame, raked forward
FIT_FILE = Path(__file__).resolve().parent / "wyvern_fit.json"
FIT = json.loads(FIT_FILE.read_text(encoding="utf-8")) if FIT_FILE.exists() and not os.environ.get("WYVERN_NO_FIT") else {}
wing = {side: W.wing(f"Wing{side}", None, FR @ Vector((sx * B.BEARING[0], B.BEARING[1], B.BEARING[2])), W.axis(sx), sx, number="03" if side == "L" else "tri", fitted=FIT.get("wing")) for side, sx in SIDES}
print("wings s", round(time.time() - t0, 1), flush=True)

# --- the torso and head: mass first ------------------------------------------------------------------------------------------
arms = {}
if AT >= 1:
    B.torso(FR, FIT.get("lapels"))
    B.head(FR)
if AT >= 2:
    B.dorsal_yoke(FR)
    B.projector_shroud(FR)
    b = M.Build("Projector", None, FR @ T(B.PROJECTOR))
    weapons_energy.wyvern_particle_projector(b, size="M", r=B.PROJECTOR_R, depth=1.1)
    b.done()
    import jointlib as JL
    import hands
    for side, sx in SIDES:
        at = (sx * B.SHOULDER[0], B.SHOULDER[1], B.SHOULDER[2])
        B.shoulder(FR, sx)
        limb = bodyplan.folding_limb(f"Arm{side}", None, FR @ Vector(at), (0, -1, 0), sx, {"rest": {"droop": 80.0, "sweep": -10.0, "fold": -24.0 if side == "L" else -38.0}, "raised": {"droop": 20.0, "sweep": -60.0, "fold": -100.0},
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
    print("HARD", json.dumps(HD.COUNT), "kinds", json.dumps({k: sum(1 for v in HD.PLATES.values() if v["kind"] == k) for k in ("hard", "soft")}), "wing panels", sum(W.PLATED.values()), flush=True)
    (OUT / "wyvern_plates.json").write_text(json.dumps({"count": HD.COUNT, "plates": HD.PLATES, "wing_panels": W.PLATED, "kinds": WF.KINDS}, indent=1), encoding="utf-8")
    for name in list(M.FOLDED):          # every finished shell frozen (docs/kitbash.md, Freezing)
        obj = bpy.data.objects.get(name)
        if obj is not None and obj.modifiers and not obj.get("kit_frozen") and not os.environ.get("WYVERN_FIT"):
            try:
                bpy.ops.brokkr_kitbash.freeze(object_name=name)
            except RuntimeError as error:
                print("FREEZE", name, str(error).strip().splitlines()[-1][:160], flush=True)
M.update()
for limb in wing.values():
    limb["chain"].pose(POSE)
def clearance(steps=8):
    """The fold checked by sweeping it: both wings run through wings.SEQUENCE (stowed, swung out, unfolded), and at
    each step every triangle of a wing's moving parts is tested against the body, the other wing and, outer panel
    against inner, itself (mathutils BVHTree.overlap on the evaluated meshes in the world). The bearing, its
    housing and the knuckle are left out of a wing (they turn in the yoke), the spars out of the self test (they
    share the fold pin). Returns rows of {t, stage, pairs: {a|b: count}}."""
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()

    def tree(obj):
        ev = obj.evaluated_get(dg)
        me = ev.to_mesh()
        mw = ev.matrix_world
        vs = [mw @ v.co for v in me.vertices]
        ps = [tuple(p.vertices) for p in me.polygons]
        ev.to_mesh_clear()
        return BVHTree.FromPolygons(vs, ps) if ps else None
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.get("stage") and not o.hide_render]
    fixed = (".Bearing", ".Housing", ".Knuckle")
    body = [(o.name, tree(o)) for o in meshes if not o.name.startswith("Wing")]
    parts = {side: [o for o in meshes if o.name.startswith(f"Wing{side}.") and not any(k in o.name for k in fixed)] for side, _ in SIDES}
    rows = []
    n = len(W.SEQUENCE) - 1
    for i in range(n * steps + 1):
        t = i / steps
        for limb in wing.values():
            limb["chain"].stage(W.SEQUENCE, t)
        dg = bpy.context.evaluated_depsgraph_get()
        trees = {side: [(o.name, tree(o)) for o in parts[side]] for side in parts}
        pairs = {}

        def hit(a, b, key=None):
            for na, ta in a:
                for nb, tb in b:
                    if ta is None or tb is None:
                        continue
                    c = len(ta.overlap(tb))
                    if c:
                        pairs[f"{na}|{nb}"] = c
        for side in trees:
            hit(trees[side], body)
            inner = [(nm, tr) for nm, tr in trees[side] if ".Inner" in nm]
            outer = [(nm, tr) for nm, tr in trees[side] if ".Outer" in nm or ".Number" in nm]
            hit(outer, inner)
        hit(trees["L"], trees["R"])
        lo_, hi_ = M.bounds()
        rows.append({"t": round(t, 3), "aft": round(lo_.y, 2), "pairs": pairs})
        print(f"SWEEP t {t:.2f}: {sum(pairs.values())} triangle pairs in {len(pairs)} object pairs; aft {lo_.y:.2f}" + ("" if not pairs else " :: " + ", ".join(f"{k} {v}" for k, v in sorted(pairs.items(), key=lambda kv: -kv[1])[:6])), flush=True)
    return rows


if os.environ.get("WYVERN_SWEEP") and AT >= 2:
    rows = clearance(int(os.environ.get("WYVERN_SWEEP_STEPS", 8)))
    (OUT / "wyvern_clearance.json").write_text(json.dumps({"sequence": [[p, k] for p, k in W.SEQUENCE], "poses": W.POSES, "rows": rows}, indent=1), encoding="utf-8")
    print("CLEARANCE", sum(1 for r in rows if r["pairs"]), "of", len(rows), "steps touch; stowed aft", rows[0]["aft"], flush=True)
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
(OUT / f"wyvern_joints_{STAGE if POSE == 'spread' else STAGE + '_' + POSE}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")

world = {}
for side, limb in wing.items():
    s = side.lower()
    on = lambda k, p: list(limb["spars"][k].matrix_world @ (limb["frames"][k] @ Vector(p)))      # noqa: E731
    world[f"wing_root_{s}"] = list(limb["bearing"].matrix_world @ Vector((0, 0, 0.3 - W.COWL)))        # the cowl's open mouth, which is what the sheet's mark is on
    world[f"lead_in_{s}"] = on(0, (0.04, 0.3, W.LEAD_Z + 0.06))
    world[f"lead_tip_{s}"] = on(1, (W.OUTER + 0.02, 0.3, W.TIP_Z + 0.06))
    if POSE != "spread" or True:
        world[f"wing_tip_{s}"] = world[f"lead_tip_{s}"]
    world[f"trail_tip_{s}"] = on(1, (W.tip_u(W.TRAIL_TIP), 0.3, W.TRAIL_TIP))
    world[f"muzzle_{s}"] = on(0, (W.GUN, 0.1, W.LEAD_Z + 0.34))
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
(OUT / f"wyvern_wingframes_{POSE}.json").write_text(json.dumps({side: [[list(r) for r in (limb["spars"][k].matrix_world @ limb["frames"][k])] for k in (0, 1)] for side, limb in wing.items()}), encoding="utf-8")      # wing coordinates to the world, inner and outer panel: what wyvern_trail.py lifts the traced outline onto
spec = json.loads((Path(__file__).resolve().parent / "concepts.json").read_text(encoding="utf-8"))["wyvern"]
views = spec["skeleton"]["views"]
CAMS_FILE = Path(__file__).resolve().parent / "wyvern_cameras.json"      # front and rear: the first pass's; hero: wyvern_hero.py's solve
cams = json.loads(CAMS_FILE.read_text(encoding="utf-8"))
if body and AT >= 2:
    world["head_top"] = list(FR @ Vector((0, -0.3, 4.38)))
    world["projector"] = list(FR @ Vector(B.PROJECTOR))
HERO_MARKS = spec["hero_solve"]["marks"]
# --- trace-fit: the lapels and the wings' leading edges fitted to their traced edges through the hero camera ---------------------
if os.environ.get("WYVERN_FIT") and AT >= 2:
    import addon_utils
    if addon_utils.enable("brokkr_reference", default_set=True) is None:
        raise SystemExit("brokkr_reference could not be enabled")
    par = RC.blender(cams["hero"], 830)
    cobj = bpy.data.objects.new("Hero", bpy.data.cameras.new("Hero"))
    bpy.context.scene.collection.objects.link(cobj)
    cobj.matrix_world = Matrix(par["matrix_world"])
    cobj.data.lens, cobj.data.shift_x, cobj.data.shift_y, cobj.data.sensor_width, cobj.data.sensor_fit = par["lens"], par["shift_x"], par["shift_y"], par["sensor_width"], par["sensor_fit"]
    bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y, bpy.context.scene.render.resolution_percentage = par["resolution"][0], par["resolution"][1], 100
    M.update()
    TR = spec["hero_solve"]["traces"]
    BOX = views["hero"]["box"]

    def fit(obj_name, traces, tol=5.2):
        """brokkr_reference.fit_shell on one shell: (the fitted sheet or None, the report or the refusal's words)."""
        doc = [{"camera": "Hero", "box": BOX, "run": {"verts": run}, "side": side, "line": line} for run, side, line in traces]
        try:
            bpy.ops.brokkr_reference.fit_shell(object_name=obj_name, traces=json.dumps(doc, separators=(",", ":")), tol=tol)
        except RuntimeError as error:
            return None, str(error).strip().splitlines()[-1][:400]
        rep = json.loads(getattr(bpy.context.window_manager, "brokkr_mesh_polish_result"))
        return rep["sheet"], {"traces": rep["traces"], "points": rep["points"], "seconds": rep["seconds"]}
    out_fit, rep_fit = {"wing": {}}, {}
    if FIT.get("lapels"):       # the lapels are hard plates now, on the corners the second pass's fit gave their cage: carried over, not fitted again
        out_fit["lapels"] = FIT["lapels"]
    WT = {"L": {"Inner": TR["wing_lead_l"], "Outer": TR["wing_lead_out_l"]}, "R": {"Inner": [[330, 96], [250, 138], [175, 180]], "Outer": [[175, 180], [100, 236], [22, 303]]}}
    for part in ("Inner", "Outer"):
        got = []
        for side in ("L", "R"):
            name = f"Wing{side}.{part}.lead"
            for tol in (5.2, 8.0, 12.0):
                sheet, rep = fit(name, [([0, 1], 1, WT[side][part])], tol)
                rep_fit[f"{name} tol {tol}"] = rep
                print("FIT", name, "tol", tol, "->", "accepted" if sheet else "refused", json.dumps(rep)[:700], flush=True)
                if not sheet and "px" not in str(rep):
                    break
                if sheet:
                    st = M.STRETCH[name]
                    got.append([[p[k] / st[k][k] for k in range(3)] for p in sheet["verts"]])       # back from the object's frame to wing coordinates
                    break
        if got:
            asked = W.SHEETS[f"WingL.{part}.lead"][0]
            mean = [[sum(g[i][k] for g in got) / len(got) for k in range(3)] for i in range(len(got[0]))]
            out_fit["wing"][f"{part}.lead"] = {**asked, "verts": mean}
            rep_fit[f"{part}.lead moved"] = [[round(m[k] - a[k], 3) for k in range(3)] for m, a in zip(mean, asked["verts"])][:2]
            print("FIT-WING", part, "rim moved (m, wing coordinates)", rep_fit[f"{part}.lead moved"], "from", len(got), "side(s)", flush=True)
    out_fit["report"] = rep_fit
    FIT_FILE.write_text(json.dumps(out_fit, indent=1), encoding="utf-8")
    print("FIT written", FIT_FILE, flush=True)
    raise SystemExit(0)

skel = {"world": {key: [float(c) for c in v] for key, v in world.items()}, "views": {}}
for tag, cam in cams.items():
    marks = dict(views[tag]["joints"])
    if tag == "hero":
        marks.update(HERO_MARKS)
    names = [key for key in marks if key in world]
    res = camsolve.project(cam, [world[key] for key in names]) - [marks[key] for key in names]
    wingn = [i for i, key in enumerate(names) if key.startswith(("wing_", "lead_", "trail_", "muzzle_"))]
    bodyn = [i for i in range(len(names)) if i not in wingn]
    rms = float((res[bodyn] ** 2).sum(1).mean() ** 0.5) if bodyn else float("nan")
    wrms = float((res[wingn] ** 2).sum(1).mean() ** 0.5) if wingn else float("nan")
    skel["views"][tag] = {"rms": rms, "wing_rms": wrms, "marks": marks, "projected": {key: [float(c) for c in camsolve.project(cam, [world[key]])[0]] for key in names}, "residuals": {key: [float(a), float(b_)] for key, (a, b_) in zip(names, res)}}
    print(f"CAMERA {tag}: {len(bodyn)} body marks rms {rms:.1f} px; {len(wingn)} wing marks rms {wrms:.1f} px: " + ", ".join(f"{key} {math.hypot(*r):.0f}" for key, r in zip(names, res) if key.startswith(("wing_", "lead_", "trail_", "muzzle_"))), flush=True)
(OUT / f"wyvern_skeleton_{STAGE if POSE == 'spread' else STAGE + '_' + POSE}.json").write_text(json.dumps(skel, indent=1), encoding="utf-8")       # a stowed or mid run must not overwrite the spread pose's marks, which the camera sheet reads

if os.environ.get("MECH_LINEUP"):          # the lineup card (lineup.py): the sheet's stance, the wings spread as the hero draws them
    import lineup
    assert POSE == "spread"
    _tones = {"olive_light": (0.105, 0.1, 0.082), "olive": (0.03, 0.03, 0.024)}          # the hero's three tones of plate, as below
    _slots = [(slot, slot.material.name) for o in bpy.context.scene.objects if o.type == "MESH" for slot in o.material_slots if slot.material and slot.material.name in _tones]

    def _toned():
        import paint
        made = {name: paint.material(f"paint_wyvern_{name}", "armour", "mcr3", ground_z=0.0, base_color=color) for name, color in _tones.items()}
        for slot, name in _slots:
            slot.material = made[name]
    lineup.run("Wyvern", "medium", {s: lineup.named(f"Foot{s}") for s in ("L", "R")}, lineup.named("FootL"), paint_args={"roles": {name: None for name in _tones}}, roots=[body["pelvis"]], after_paint=_toned, fit_card=True)
    sys.exit(0)
# --- paint, stage, views -------------------------------------------------------------------------------------------------------
import paint
if not QUICK:
    # one preset is one paint; the hero's plates are of three tones, so the pale and the dark plates take the preset with another base colour
    tones = {"olive_light": (0.105, 0.1, 0.082), "olive": (0.03, 0.03, 0.024)}
    slots = [(slot, slot.material.name) for o in bpy.context.scene.objects if o.type == "MESH" for slot in o.material_slots if slot.material and slot.material.name in tones]
    paint.apply("mcr3", ground=0.0, glass="amber", roles={name: None for name in tones})
    toned = {name: paint.material(f"paint_wyvern_{name}", "armour", "mcr3", ground_z=0.0, base_color=color) for name, color in tones.items()}
    for slot, name in slots:
        slot.material = toned[name]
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
if STAGE == "full" and POSE == "spread" and "hero" in VIEWS and os.environ.get("WYVERN_EDGES"):
    armour = lambda name: not name.endswith((".machine", ".steel", ".rubber", ".seat", ".eye", ".ram", ".soft")) and not name.startswith(("Hand", "Foot"))  # noqa: E731
    (OUT / "full_edges_hero.json").write_text(json.dumps(M.built_edges(cams["hero"], keep=armour)), encoding="utf-8")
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
    wl, s0, f0 = wing["R"], wing["R"]["spars"][0], wing["R"]["frames"][0]
    on = lambda p: s0.matrix_world @ (f0 @ Vector(p))      # noqa: E731  a point of the left wing's inner panel
    legl = body["legs"]["L"]
    shin_mid = legl["links"][1].matrix_world @ Vector((0, 0, 0.5 * CFG["links"][1][0]))
    ank = legl["foot"].core.matrix_world.translation
    fore = arms["L"]["spars"][1]
    for name, target, az, el, dist in (("cockpit", FR @ Vector((0, 0.4, 4.1)), 28, 12, 6.0), ("projector", FR @ Vector(B.PROJECTOR), 24, 6, 5.0),
                                       ("forearm_laser", fore.matrix_world @ Vector((0, 0, 1.0)), -6, -4, 4.5), ("wing_bearing", wl["bearing"].matrix_world @ Vector((0, 0, -0.5)), 30, 12, 7.0),
                                       ("wing_battery", on((2.4, 0.64, W.trail(2.4) + 0.1)), 8, -6, 5.0), ("wing_nozzle", on((3.3, 0.0, W.trail(3.3))), 24, -26, 4.5),
                                       ("leg_propulsion", shin_mid, 150, -4, 6.5), ("ankle", ank + Vector((0, 0, 0.2)), 42, 6, 6.5), ("foot", ank + Vector((0, 0.3, -0.3)), 30, 16, 7.0),
                                       ("wing_structure", on((1.6, -0.3, -1.5)), -150, 0, 6.5), ("wing_back", on((3.4, -0.3, -0.5)), -150, 6, 16.0)):
        look(OUT / f"close_{name}.png", target, az, el, dist)
if STAGE == "full" and POSE == "spread" and not QUICK:
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "wyvern.blend"))
print("total s", round(time.time() - t0, 1))
