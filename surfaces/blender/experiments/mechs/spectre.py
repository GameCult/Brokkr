"""SPECTRE (concept sheet 31, images/31.webp), third pass.

A two-legged hunter-killer with no head and no hands: a long wedge hull whose beak is the cockpit, a hooded pod on
each flank, a gun on a pin under each pod, and under the hull three-link legs on three-toed feet. Its character line
is the brow: the roof's edge, which runs from the tail forward along the hull and, as a straight sharp lip, over the
slit visor to a point. spectre_skel.py holds the layout, the marks, the poses, the lifted hull points, the traces and
the cameras, and records where the sheet disagrees with itself (the rack's side, the height) and the reading built.

Third pass, what changed and why:
  the right tool a plate   Each plate was called HARD or SOFT before it was built (spectre_cages.KINDS). The hull's roof,
                           cheeks, jaw and flanks, the pods and the shank's and shin's boxes are hard: faceted cages,
                           every facet edge an edge. The thigh's leaf, the knee cap and the hock shield stay soft
                           subdivision cages. The second pass subdivided the cockpit's flat facets into a sagging roof.
  the cockpit              Its corners are LIFTED off the hero through the solved camera (spectre_skel.HULLPTS), the
                           "far edge" trace read as the ridge. Brow lip, slit, sill, jaw, cheek slab.
  the shoulders            Each gun's pin is a stub axle inside its housing; no bar under the hull.
  the guns                 Pitch and length from each muzzle's mark lifted onto its pin's plane.
  the legs                 A box of plates round the shank and the shin link; rams by ram core (bodyplan.hinge_ram).
  the feet                 feet.spectre_pads: the inset's tall hinged pads.

Order (mech-pass2-common): the cameras; the hull as one closed mass looked at as a silhouette (SPECTRE_STAGE=volume);
the cockpit's wells carved from it; the plates; then limbs, weapons, detail (surface.Skin), paint (paint.apply).

Every limb is a kit chain with joint records: the legs by splayleg.py (hip pitch, hip abduction, knee, hock, ankle
pitch, ankle roll), the feet by feet.spectre_pads (toe pitch and splay), the hull on a waist pin over the pelvis, each
gun on the pin of its shoulder's stub axle. So the build is posed for each view of the sheet (spectre_skel.POSES,
GUNS, PITCH) and photographed in it.

Library parts used: feet.Foot (spectre_pads added to feet.py), weapons_ballistic.spectre_em_gun and spectre_drum_gun,
weapons_missile.spectre_recessed_rack, digitigrade.carry and report, bodyplan.hinge_ram and draw_rams (the manticore
track's module, checked out whole), surface.py's cut-ins, fittings and marks, paint.apply("mcr3", spectre_skel.PAINT).

MECH_QUICK: Workbench previews, no paint. SPECTRE_VIEWS: the views to render (hero,rear,side). SPECTRE_SKIP: pods,
guns, legs, rams left out. SPECTRE_RAMDEBUG: why each ram's best seats fail. Writes under MECH_OUT/spectre/:
<stage>_<view>.png (the solved cameras, the sheet's own pixels), <stage>_sil_<view>.png, spectre_character.png,
spectre_edges.json (mechlib.built_edges at the hero camera), spectre_part_<name>.png, spectre_turn_<az>.png,
spectre_cameras.json, spectre_build.json (sizes, cages and their kinds, joints, rams, detail), spectre.blend."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
M.setup()
M.cache_kits()
import digitigrade as DG
import splayleg as SL
import spectre_skel as SS
import spectre_parts as SP
import feet
import weapons_ballistic, weapons_missile
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
T, F = Matrix.Translation, M.frame_at
L, D = SS.LAYOUT, SS.DIMS
STAGE = os.environ.get("SPECTRE_STAGE", "full")
FULL = STAGE == "full"
QUICK = bool(os.environ.get("MECH_QUICK"))
OUT = Path(os.environ["MECH_OUT"]) / "spectre"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)
PIN = 0.09
REST = "hero"
SKIP = set(os.environ.get("SPECTRE_SKIP", "").split(","))     # pods, guns, legs, rams: left out of a quick look at the rest


def hull_frame(view):
    return T(L["waist"]) @ Matrix.Rotation(math.radians(-SS.PITCH[view]), 4, "X") @ T(-Vector(L["waist"]))


HULLF = hull_frame(REST)


def roots(before):
    """What a step made that nothing carries yet."""
    return [o for o in bpy.data.objects if o.name not in before and o.parent is None and not o.get("stage") and o.type in ("MESH", "FONT", "CURVE", "EMPTY")]


def step(name, fn, carrier=None):
    """Run a step; hand what it made to the kit part that carries it."""
    before, t = set(bpy.data.objects.keys()), time.time()
    out = fn()
    M.update()
    if carrier is not None:
        DG.carry(roots(before), carrier)
    print(f"STEP {name}: {time.time() - t:.1f} s", flush=True)
    return out


def put(name, fn, to, **kw):
    b = M.Build(name, None, to)
    fn(b, **kw)
    return b.done()


# --- the skeleton: every limb a kit chain ----------------------------------------------------------------------------------
body = SL.build({"hip": L["hip"], "dims": D, "pin_r": PIN, "cross": 0.56, "widths": {"thigh": (0.62, 0.6), "shin": (0.52, 0.36), "cannon": (0.44, 0.42)},
                 "axle": {"r": 0.24, "block": 0.7, "hub": 0.4}, "pose": SS.POSES[REST]})
pelvis = body["pelvis"]
lug = M.lug_on("WaistLug", pelvis, "top", 2 * PIN, height=L["waist"][2] - L["hip"][2] - 0.35, width=0.5)
waist = M.attach(M.place("link", "Waist", mat="gunmetal", length=0.5, width=0.5, depth=0.5, pin_r=PIN), "tongue", lug, "pivot", 0.0)


def aim_waist(view):
    a = math.radians(SS.PITCH[view])
    M.aim_roll(waist, (0, 0, 1), (0.0, math.sin(a), math.cos(a)))


aim_waist(REST)
print("WAIST pin", [round(v, 3) for v in waist.matrix_world.translation], "wanted", L["waist"], flush=True)
sh = L["shoulder"]
# Each gun's pin is a stub axle of its own under its pod, inside the shoulder's housing (spectre_parts.hanger): the
# second pass ran one axle across under the hull, a bar the sheet does not draw.
STUB = 0.6
shoulders, cradles = {}, {}
for side, sx in (("L", -1), ("R", 1)):
    ax = M.place("axle", f"Shoulder{side}", mat="gunmetal", span=STUB, r=0.09, pin_r=0.08, block=0.3, hub=0.24)
    ax.matrix_world = HULLF @ T((sx * (sh[0] - STUB / 2), sh[1], sh[2]))
    M.update()
    DG.carry([ax], waist)
    shoulders[side] = ax
    cradles[side] = M.attach(M.place("link", f"Gun{side}.Cradle", mat="gunmetal", length=0.4, width=0.46, depth=0.4, pin_r=0.08), "tongue", ax, "hinge_l" if sx < 0 else "hinge_r", 0.0)
    print(f"SHOULDER {side}: pin end at", [round(v, 3) for v in cradles[side].matrix_world.translation], flush=True)


def bore(side, view):
    """A gun's bore direction in the world at a view's pose: pitched below level (spectre_skel.gun)."""
    return Vector(SS.gun(side, view)[1])


def aim_guns(view):
    for side in cradles:
        M.aim_roll(cradles[side], (0, 0, 1), bore(side, view))


aim_guns(REST)
step("pelvis", lambda: put("PelvisBlock", SP.pelvis, Matrix.Identity(4)), pelvis)

# --- the hull: mass, wells, plates (the brow first) ---------------------------------------------------------------------------
def hull():
    core = SP.hull_core(HULLF, "gunmetal" if FULL else "khaki", shrink=0.14 if FULL else 0.0)
    if FULL:
        vb = M.Build("Visor", None, HULLF)
        wells = SP.visor(HULLF, vb)
        vb.done()
        SP.MS.carve(core, wells)
        for w in wells:
            bpy.data.objects.remove(w, do_unlink=True)
        SP.hull_plates(HULLF)
        for name, fn in (("Tail", SP.tail), ("Hump", SP.hump), ("Guts", SP.guts), ("WaistColumn", SP.waist_column)):
            put(name, fn, HULLF)


step("hull", hull, waist)


def pods():
    pod = L["pod"]
    SP.pods(HULLF)
    if FULL:
        k = 0.6     # the hero's rack face is 1.0 by 1.1 m: the library's class M housing at 0.6
        at = HULLF @ T((-(pod["x"] + 0.03), 0.25 + 1.5 * k, pod["top"] - 0.62 * pod["fall"] - 0.52)) @ SP.MIRX @ Matrix.Scale(k, 4)
        put("Rack", weapons_missile.spectre_recessed_rack, at, size="M")
        put("RackTail", SP.rack_tail, HULLF)
    for side, sx in (("L", -1), ("R", 1)):
        put(f"Hanger{side}", SP.hanger, HULLF @ T((sx * sh[0], sh[1], sh[2])), sx=sx, drop=pod["top"] - 1.4 - sh[2], stub=STUB)


if "pods" not in SKIP:
    step("pods", pods, waist)

GUNS = {}
for side, sx in (("L", -1), ("R", 1)):
    def gun(side=side, sx=sx):
        pin = cradles[side].matrix_world.translation.copy()
        y = bore(side, REST)
        z = (Vector((0, 0, 1)) - y * y.z).normalized()
        frame = Matrix((y.cross(z), y, z)).transposed().to_4x4()
        frame.translation = pin
        if sx > 0:
            b = M.Build("GunR", None, frame)
            weapons_ballistic.spectre_em_gun(b, size="M", barrel=0.87)      # 4.76 m from pin to muzzle: the hero's muzzle mark on the pin's plane
        else:
            # The drum gun fitted to the hero: its muzzle mark lifted onto the pin's plane stands 3.66 m from the pin, 17.6
            # degrees under level, and its housing is 0.9 m across (the second pass built it 0.72 across and 3.4 long).
            b = M.Build("GunL", None, frame @ Matrix.Diagonal((0.92, 1.18, 0.92, 1.0)) @ T((0, -0.25, 0)))
            weapons_ballistic.spectre_drum_gun(b, size="M")
        muzzle = (b.frames["muzzle"].translation - pin).length
        b.done()
        GUNS[side] = {"pin": list(pin), "bore": list(y), "reach": round(muzzle, 3)}
    if FULL and "guns" not in SKIP:
        step(f"gun {side}", gun, cradles[side])
print("GUN REACH", {k: v["reach"] for k, v in GUNS.items()}, "skeleton has", SS.GUN_REACH, flush=True)

# --- the legs' dress, the feet ---------------------------------------------------------------------------------------------------
FEET = {}
for side, leg in body["legs"].items():
    if FULL and "legs" not in SKIP:
        step(f"leg {side}", lambda side=side, leg=leg: SP.leg_dress(f"Leg{side}", leg, side == "R"))
    f = feet.spectre_pads(f"Foot{side}", None, width=1.9, length=2.5, drop=D["foot_drop"], pin_r=PIN)
    M.attach(f.core, "tongue_roll", leg["ankle"], "clevis", 0.0)
    M.aim_roll(f.core, (0, 0, 1), (0, 0, -1))
    f.done()
    leg["foot"] = f.core
    FEET[side] = f
print("feet s", round(time.time() - t0, 1), flush=True)

# --- joint records: the span of the poses the sheet draws, and a margin ----------------------------------------------------------
LIMITS = {name: list(v) for name, v in SL.limits(body, SS.POSES, REST).items()}
for obj, mech, aim, margin in ((waist, "waist_pitch", aim_waist, 10.0), (cradles["L"], "gun_pitch", None, 20.0), (cradles["R"], "gun_pitch", None, 20.0)):
    rolls = []
    for view in [v for v in SS.POSES if v != REST] + [REST]:
        aim_waist(view) if aim else aim_guns(view)
        rolls.append(float(obj["kit_roll"]))
    r = rolls[-1]
    near = [r + ((v - r + 180.0) % 360.0 - 180.0) for v in rolls]
    lo, hi = min(near) - margin, max(near) + margin
    bpy.ops.brokkr_kitbash.joint(object_name=obj.name, record=json.dumps({"limits": [lo, hi], "mechanism": mech}))
    LIMITS[obj.name] = [mech, lo, hi]
JOINTS = {"pelvis": SL.report(pelvis), "shoulder_l": SL.report(shoulders["L"]), "shoulder_r": SL.report(shoulders["R"])}
n_joints = sum(len(r.get("joints", [])) for r in JOINTS.values())
print(f"JOINTS: {n_joints} kit joints with records under the pelvis and the shoulders' stub axles", flush=True)
RAMS = SP.seat_rams(body, LIMITS) if FULL and not SKIP & {"legs", "rams"} else []
for root, rep in JOINTS.items():
    for j in rep.get("joints", []):
        print(f"JOINT {root}: {j.get('part')} {j.get('mechanism')} {j.get('kind')} limits {j.get('limits')}", flush=True)


def pose(view):
    SL.pose(body, SS.POSES[view])
    aim_waist(view)
    aim_guns(view)
    SP.draw_rams(RAMS)
    M.update()
    lo, _ = M.bounds([o for o in bpy.context.scene.objects if o.type == "MESH" and not o.get("stage") and not o.hide_render])
    print(f"POSE {view}: lowest point {lo.z:.3f}", flush=True)


pose(REST)
if os.environ.get("SPECTRE_STOP") == "rams":
    raise SystemExit(0)

# --- detail, then freeze what is finished ------------------------------------------------------------------------------------------
DETAIL = (0, [])
if FULL and not os.environ.get("SPECTRE_NO_DETAIL"):
    DETAIL = step("detail", SP.detail)
M.update()
frozen, refused = 0, []
if FULL and not os.environ.get("SPECTRE_NO_FREEZE"):
    tf = time.time()
    for o in list(bpy.context.scene.objects):
        if o.type == "MESH" and o.modifiers and not o.hide_render and not o.get("kit_frozen"):
            try:
                if "FINISHED" in bpy.ops.brokkr_kitbash.freeze(object_name=o.name):
                    frozen += 1
                else:
                    refused.append(o.name)
            except RuntimeError as error:
                refused.append(f"{o.name}: {str(error).strip().splitlines()[-1][:120]}")
    print(f"FREEZE {frozen} objects frozen in {time.time() - tf:.1f} s; refused {len(refused)}: {refused[:6]}", flush=True)
sound = None
if FULL:
    try:
        sound = M.shells_sound()
    except SystemExit as error:      # said, recorded and reported; a fold inside a wall does not stop the photographs
        sound = str(error)
        print("SHELLS UNSOUND:", sound, flush=True)
lo, hi = M.bounds()
SIZE = {"height": round(hi.z - lo.z, 2), "low": round(lo.z, 2), "width": round(hi.x - lo.x, 2), "length": round(hi.y - lo.y, 2)}
print("SIZE", SIZE, "stage", STAGE, "build s", round(time.time() - t0, 1), flush=True)
for name, c in SP.CAGES.items():
    print(f"CAGE {name}: {c['authored']} authored, {c['verts']} built, {c['faces']} faces ({c['triangles']} triangles), {c['creased']} of {c['edges']} edges creased ({100 * c['share']:.0f}%), rim {c['rim']} edges, poles {c['poles']} {c['pole_valences']}", flush=True)

# --- the cameras, the views, the edges ----------------------------------------------------------------------------------------------
cams = SS.cameras()
(OUT / "spectre_cameras.json").write_text(json.dumps(cams, indent=1), encoding="utf-8")
for tag, c in cams.items():
    print(SS.report(tag, c), flush=True)
if os.environ.get("MECH_LINEUP"):          # the lineup card (lineup.py): the hero view's pose (REST), which the build stands in
    import lineup
    feet_ = {s: [o for o in f.objects if o.type == "MESH" and not o.hide_render] for s, f in FEET.items()}
    lineup.run("Spectre", "medium", feet_, feet_["L"], roots=[pelvis], preset="mcr3", paint_args=dict(SS.PAINT, legibility=1.5), fit_card=True)
    raise SystemExit(0)
if not QUICK:
    import paint
    paint.apply("mcr3", **SS.PAINT)
rig, cam, centre, radius = M.stage_field(8 if QUICK else int(os.environ.get("MECH_SAMPLES", 48)))
scene = bpy.context.scene
W = 1512 if not QUICK else 1134
WIDTH = {"hero": W, "rear": 792, "side": 792}
VIEWS = [v for v in os.environ.get("SPECTRE_VIEWS", "rear,side,hero").split(",") if v]
for tag in [v for v in VIEWS if v != REST] + ([REST] if REST in VIEWS else []):
    pose(tag)
    c = cams[tag]
    M.silhouette(rig, cam, radius, 0, 0, OUT / f"{STAGE}_sil_{tag}.png", (c["box"][2] - c["box"][0], 0), solved=c)
    if QUICK:
        M.preview(rig, cam, c, OUT / f"{STAGE}_{tag}.png", WIDTH[tag])
    else:
        M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_{tag}.png", (WIDTH[tag], 0), solved=c)
pose(REST)
if FULL:
    armour = lambda name: not name.endswith((".machine", ".steel", ".rubber", ".glass", ".lamp", ".barrel", ".rod")) and not name.startswith(("Guts", "Pelvis", "Waist", "Shoulder"))  # noqa: E731
    edges = M.built_edges(cams["hero"], keep=armour)
    (OUT / "spectre_edges.json").write_text(json.dumps(edges), encoding="utf-8")
    core = SS._core()
    lines = {}
    for flow, names in (("brow", "CBAT"), ("ridge", ("R2", "R1", "T")), ("shoulder", "VUA"), ("chine", "QPNJ")):
        lines[flow] = [[float(v) for v in q] for q in core.project(cams["hero"], [list(HULLF @ Vector((-SS.H[n][0], SS.H[n][1], SS.H[n][2]))) for n in names])]
    for side in GUNS:
        g = GUNS[side]
        lines[f"gun_{side.lower()}"] = [[float(v) for v in q] for q in core.project(cams["hero"], [list(Vector(g["pin"]) + Vector(g["bore"]) * d) for d in (0.3, g["reach"] - 0.3)])]
    (OUT / "spectre_build.json").write_text(json.dumps({"size": SIZE, "cages": SP.CAGES, "frozen": frozen, "refused": refused, "built_lines": lines, "guns": GUNS, "limits": LIMITS, "joints": JOINTS,
                                                        "detail": {"made": DETAIL[0], "failed": DETAIL[1]}, "shells": sound, "hull_points_px": SS.hull_check(cams), "kinds": {k: list(v) for k, v in SP.CG.KINDS.items()},
                                                        "rams": [r.report() for r in RAMS], "feet": {s: f.report() for s, f in FEET.items()}}, indent=1, default=str), encoding="utf-8")
    shoot = (lambda path, w, box, c=cams["hero"]: M.preview(rig, cam, c, path, w, box)) if QUICK else (lambda path, w, box, c=cams["hero"]: M.shot(rig, cam, radius, 0, 0, path, (w, 0), solved=c, box=box))
    shoot(OUT / "spectre_character.png", 1320, SS.CHARACTER)
    if not os.environ.get("SPECTRE_NO_PARTS"):
        meshes = [o for o in scene.objects if o.type in ("MESH", "FONT") and not o.get("stage") and not o.hide_render]
        for tag, spec in SS.COMPONENTS.items():
            for o in meshes:
                o.hide_render = not o.name.startswith(tuple(spec["objects"]))
            shoot(OUT / f"spectre_part_{tag}.png", 700, spec["box"])
        for o in meshes:
            o.hide_render = False
    if not QUICK:
        for az in () if os.environ.get("SPECTRE_NO_TURNS") else (215, 90, 35):
            M.shot(rig, cam, radius, az, 6.0, OUT / f"spectre_turn_{az:03d}.png", (1100, 1100), margin=0.8, lens=85.0)
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "spectre.blend"))
print("total s", round(time.time() - t0, 1))
