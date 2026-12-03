"""SERAPH, rebuilt: the operator's concept sheet (images/30.webp, her markup images/32.webp and 33.webp).

Kept from rounds 7 to 10: the hero and rear cameras (seraph_cameras.json: solved from the marked joints, the hero's
lens settled by the marked horizon, 55 mm at 13.7 m), the marks, traced lines and masks (concepts.json), the scale,
the proportion skeleton (skeleton.py), the hip of round 7 and the legs and stance of round 8 (seraph_parts.py,
mechlib.lay and biped). New: everything above the waist ring (seraph_body.py over massing.py and seraph_form.py),
built as solid mass first and split into plates after.

The torso's pose. One camera a view, and the torso's turn and pitch are pose parameters solved at that camera
(seraph_pose.py; the result is seraph_form.POSE): the turn from symmetric pairs (the two periscope masts, the
shoulders, the operator's two chest lines taken as the edges of one plate), whose joining lines must meet at the
vanishing point of the torso's cross axis; the pitch and the chest's depth from the chest lines, which the hero
camera sees from 30 degrees below. It comes to a torso turned 0.3 degrees and pitched 3.9 forward, with the sternum
2.25 m before the waist's axis and no higher than the waist ring: a deep, hanging prow. Rounds 8 to 10 built a
torso turned 12 degrees the other way with a shallow chest, which put the chest lines right and the shoulders wrong.

Second round on that foundation (seraph_form.py holds the numbers): the breast re-split as the concept splits it,
its centre plate and the pauldrons' outer plates cut along the operator's own lines by the hero camera's sight lines
(massing.Curtain), so those edges are drawn on her lines exactly; a faceted helmet with a brow over a visor the hero
camera sees, in a well opened to the break; plated forearm housings, the joints library's fist, a battery of class M
without its cowl; an underside of blocks, lames and conduits; a detail pass by surface.py on the plates; the feet
0.4 m further forward (STANCE), which brings the toes to within 0.07 m of the chest's lip. Elbow rams fit: the elbow
had been given a range that bent it 62 degrees backward. A ram that does not fit is no longer drawn (jointlib).
The right pauldron is posed with the raised arm (seraph_form.PAULDRON_R).

SERAPH_STAGE stops the upper body early: volume (the solid masses alone), recess (the well and the helmet), plates,
full (default). MECH_QUICK renders by Workbench. Writes under MECH_OUT/seraph/: <stage>_hero.png, <stage>_rear.png,
<stage>_sil_hero.png, <stage>_sil_rear.png (the kept cameras, the sheet's own pixels), <stage>_chest.png and
<stage>_chest_alone.png (the hero camera cropped to the chest and head), <stage>_edges_hero.json
(mechlib.built_edges), <stage>_turn_*.png, seraph_skeleton.json."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import skeleton
import seraph_parts as SP
import seraph_form as SF
import seraph_body as SB
import massing as MS
import hardpoint as H
import weapons_ballistic, weapons_energy, weapons_missile, weapons_sensor
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
F, T = M.frame_at, Matrix.Translation
UP, FRONT = (0, 0, 1), (0, 1, 0)
P = "khaki"
STAGES = ("volume", "recess", "plates", "full")
STAGE = os.environ.get("SERAPH_STAGE", "full")
AT = STAGES.index(STAGE)
QUICK = bool(os.environ.get("MECH_QUICK"))
OUT = Path(os.environ["MECH_OUT"]) / "seraph"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)

# --- the lower body: rounds 7 and 8, unchanged -------------------------------------------------------------------------
SK = skeleton.solve("seraph")
CROSS = 0.36
CFG = dict(pelvis=dict(span=1.4, ring_r=0.5, top_r=0.55, depth=1.1, height=1.5), hip_h=0.6, links=[(2.2, 0.8, 0.85), (2.4, 0.8, 0.8)], pin_r=0.12, bore=0.11, foot=(1.5, 2.2, 0.8), foot_part="trident",
           knee="none", ankle="cross", ankle_drive="none", cross_drop=CROSS, waist_h=0.14,
           chassis=dict(width=3.0, depth=1.1, height=3.0, top_r=0.24, side_r=0.45, shoulder=0.66),   # lay() sizes a kit chassis and arms from the skeleton; this build makes neither
           arm=dict(pin_r=0.11, yoke=(0.6, 0.6), twist_r=0.3, upper=1.5, elbow=(0.5, 0.5), fore=1.0),
           aims={"L": ((0, 1, 0.05), None, (-0.05, 0.4, -1)), "R": ((0, 1, 0.25), None, (0.0, 0.75, -1.0))}, guns={})
# the stance in depth, {side: (knee, ankle)} before the hip axis. SERAPH_STANCE=old stands it as rounds 8 to 10 did.
STANCE = {"L": (0.55, -0.1), "R": (0.15, -0.25)} if os.environ.get("SERAPH_STANCE") == "old" else {"L": (0.75, 0.3), "R": (0.35, 0.15)}
M.lay(SK, CFG, hull_top=8.35, depth=STANCE, elbow_y={"L": 0.1, "R": 0.75}, cant=True)
CFG["pelvis"]["height"] += 0.23   # the saddle stands its waist ring 0.115 m under half its height
CFG["foot"] = (CFG["foot"][0], CFG["foot"][1], CFG["foot"][2] - CROSS)
FOOT, LINKS = CFG["foot"], CFG["links"]
body = M.biped(CFG, upper=False)
pel, legs = body["pelvis"], body["legs"]


def put(name, fn, host, to_host, **kw):
    build = M.Build(name, host, to_host)
    fn(build, **kw)
    if build.to_host is not to_host:
        build.to_host = to_host @ build.to_host
    return build.done()


def mounted(name, fn, to, **kw):
    """A library weapon at a frame in the world (hardpoint.begin scales the Build's own frame)."""
    build = M.Build(name, None, to)
    fn(build, **kw)
    return build.done()


ph = M.Plates("Pelvis.hull", pel, mat="gunmetal", thickness=0.05, chamfer=0.03, standoff=0.0, bolt_r=0.02)
ph.block(F((0, 0, -1.25), UP, FRONT), (0.6, 1.1), 1.9, corner=0.2, top=(1.2, 1.1))
ph.finish()
cod = M.Shields("Codpiece", pel, mat=P, t=0.09, crown=0.07, standoff=0.1)
cod.plate(F((0, 0.78, -0.45), (0, 1, -0.2), UP), 1.7, [(0, 0.2), (0.1, 0.32), (0.55, 0.42), (0.9, 0.38), (1, 0.26)], bend=1.6, ridge=0.08)
cod.plate(F((0, -0.7, -0.3), (0, -1, -0.15), UP), 1.4, [(0, 0.2), (0.1, 0.32), (0.55, 0.42), (0.9, 0.38), (1, 0.26)], bend=1.6)
cod.finish()
for side, sx in (("L", -1), ("R", 1)):
    along = Matrix(((0, -sx, 0, 0), (0, 0, 1, 0), (-1, 0, 0, 0), (0, 0, 0, 1)))
    put(f"Hip{side}", SP.hip, pel, legs[side]["hip_frame"] @ T((0, 0, 0.5 * CFG["hip_h"])) @ along, length=CFG["hip_h"])
for side, leg in legs.items():
    sx = -1 if side == "L" else 1
    thigh, shin = leg["links"]
    (L, w, d), (L2, w2, d2) = LINKS
    out = M.local_dir(thigh, (sx, 0, 0)) * 0.2
    put(f"Thigh{side}", SP.thigh, thigh, M.seat(thigh, (out.x, out.y, 0.12), outboard=-1, side=sx))
    put(f"Knee{side}", SP.knee, thigh, M.seat(thigh, (0, 0, L), outboard=-1, side=sx), full=False)
    put(f"Shin{side}", SP.shin, shin, M.seat(shin, (0, 0.0, 0.5 * L2 + 0.12), scale=0.92))
    foot = leg["foot"]
    k = (FOOT[2] + CROSS) / 0.8
    put(f"Foot{side}", SP.foot, foot, M.seat(foot, (0, 0, -CROSS), outboard=1, side=sx, scale=k))
    leg["rams"] = M.recessed_rams(f"Leg{side}", shin, foot, 0.11, 0.2, 0.5, (0.5, 0.0), on=leg["cross"])
lo, _ = M.bounds()
pel.location.z -= lo.z
M.update()
M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal"})
for side, leg in legs.items():
    thigh, shin = leg["links"]
    M.hose_bundle(f"KneeHose{side}", M.sockets(thigh)["back_b"], M.sockets(shin)["back_a"], 4, 0.035)
waist_top = M.sockets(body["waist"])["top"].translation
print("WAIST top", [round(c, 3) for c in waist_top], "seraph_form.WAIST", SF.WAIST, flush=True)
assert abs(waist_top.z - SF.WAIST[2]) < 0.03 and abs(waist_top.x) < 0.01 and abs(waist_top.y) < 0.01, "seraph_form.WAIST is not where the waist ring stands"

# --- the upper body: mass first ----------------------------------------------------------------------------------------
FR = SB.mat4(SF.frame())
solid_mat = P if AT < 2 else SB.CORE
mass = SB.upper_mass(FR, solid_mat)
helm = SB.helmet_mass(FR, solid_mat)
pauldrons = {side: SB.pauldron_mass(FR, side, P) for side in (-1, 1)}
if AT >= 1:
    recess = SB.head_recess(FR)
    visor_cut, face = SB.visor(FR)
    skin = mass.copy()                      # the uncarved surface, which the plates are taken from
    skin.data = mass.data.copy()
    MS.carve(mass, [recess])
    MS.carve(helm, [visor_cut])
if AT >= 2:
    bores = {side: SB.shoulder_cut(FR, side) for side in (-1, 1)}
    SB.torso_plates(skin, [recess, bores[-1], bores[1]])
    helm_skin = SB.helmet_mass(FR, SB.CORE)
    helm_skin.name = "Helmet.skin"
    SB.helmet_plates(helm_skin, [visor_cut])
    bpy.data.objects.remove(helm_skin, do_unlink=True)
    n, dd = SF.PAULDRON["mouth"]
    for side, pm in pauldrons.items():
        SB.pauldron_plates(pm, side, [bores[side]])
        # what is left of the mass is the shell's dark core, 0.15 m under the plates; the right one's is cut back
        # behind the battery's face
        for v in pm.data.vertices:
            v.co -= v.normal * 0.15
        M.assign(pm, SB.CORE)
        cuts = [bores[side]]
        if side > 0:
            nl = Vector((-n[0], n[1], n[2])).normalized()
            cuts.append(MS.slab("Mouth.cut", (0, 0, 0), (4.0, 4.0, 2.0), pm.matrix_world @ M.frame_at(nl * (dd / Vector(n).length - 0.5 + 1.0), nl)))
        MS.carve(pm, cuts)
        pm.name = pm.name.replace(".mass", ".core")
if AT >= 3:
    SB.abdomen(FR)
    SB.underside(FR)
    SB.cooling(FR, top=SK["height"] - SF.WAIST[2] - 0.17, **SF.COOLING)   # pitched with the torso, the caps' rear edge is the figure's top
    for side in (-1, 1):
        SB.shoulder_bearing(FR, side)
        objs, fore, K = SB.arm(FR, side)
        _, wrist, ob = SB.forearm(fore, side, K)
        if side > 0:    # the cannon slung under the housing, the fist on the housing's end over its breech
            mounted("Cannon", weapons_ballistic.seraph_cannon, fore @ T((0, 0.75, -(0.37 * K + 0.42))), size="M", vambrace=False)
            SB.fist(fore, side, (0, wrist, 0.05))
        else:           # the emitter under the housing, the fist inboard of it
            mounted("Emitter", weapons_energy.seraph_emitter, fore @ T((ob * 0.1, 0.75, -0.3 * K)), size="M", length=1.9)
            SB.fist(fore, side, (-ob * (0.43 * K + 0.3), wrist - 0.3, 0.1))
        mounted(f"Periscope{'L' if side < 0 else 'R'}", weapons_sensor.seraph_periscope, FR @ T((side * 1.37, -0.45, 2.12)), size="S", height=0.9)
    # the battery fills the right pauldron's open mouth: class M without its own cowl (the pauldron is its hood),
    # its face just behind the arch's plane
    pf = FR @ SB.mat4(SF.pauldron_frame(1))
    n = Vector(n).normalized()
    y = (pf.to_3x3() @ n).normalized()
    z = (Vector((0, 0, 1)) - y * y.z).normalized()
    at = Matrix((y.cross(z), y, z)).transposed().to_4x4()
    at.translation = pf @ (n * dd + Vector((0, 0, -0.3)))
    mounted("Battery", weapons_missile.seraph_battery, at, size="M", cols=2, rows=3, cowl=False, depth=1.0, door=78.0)
    if not os.environ.get("SERAPH_NO_DETAIL"):
        DETAIL = SB.detail()
if AT >= 1:
    bpy.data.objects.remove(skin, do_unlink=True)
M.update()
if os.environ.get("SERAPH_WHERE"):      # where objects stand, evaluated: SERAPH_WHERE=Helmet,Face
    dgw = bpy.context.evaluated_depsgraph_get()
    for o in bpy.context.scene.objects:
        if o.type == "MESH" and o.name.startswith(tuple(os.environ["SERAPH_WHERE"].split(","))):
            me = o.evaluated_get(dgw).to_mesh()
            pts = [o.matrix_world @ v.co for v in me.vertices]
            print("WHERE", o.name, len(me.polygons), "faces", " ".join(f"{min(q[k] for q in pts):.2f}..{max(q[k] for q in pts):.2f}" for k in range(3)) if pts else "EMPTY", "hidden" if o.hide_render else "", flush=True)
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "LOW", round(lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "stage", STAGE, "build s", round(time.time() - t0, 1), flush=True)
M.tops()

# --- the kept cameras, the views, the edges ----------------------------------------------------------------------------
cams = SF.cameras()
import camsolve
joints = {k: [float(c) for c in v] for k, v in SF.joints().items() if not k.startswith("muzzle")}
joints.update({k: list(v) for k, v in {"waist": body["waist"].matrix_world.translation, **{f"hip_{s.lower()}": leg["links"][0].matrix_world.translation for s, leg in legs.items()},
                                        **{f"knee_{s.lower()}": M.sockets(leg["links"][0])["clevis"].translation for s, leg in legs.items()},
                                        **{f"ankle_{s.lower()}": M.sockets(leg["links"][1])["clevis"].translation for s, leg in legs.items()}}.items()})
marks = json.loads((Path(__file__).resolve().parent / "concepts.json").read_text(encoding="utf-8"))["seraph"]["skeleton"]["views"]
report = {}
for tag, cam in cams.items():
    names = [k for k in marks[tag]["joints"] if k in joints]
    res = camsolve.project(cam, [joints[k] for k in names]) - [marks[tag]["joints"][k] for k in names]
    rms = float((res ** 2).sum(1).mean() ** 0.5)
    report[tag] = {"rms": rms, "residuals": {k: [float(a), float(b)] for k, (a, b) in zip(names, res)}, "projected": {k: [float(c) for c in camsolve.project(cam, [joints[k]])[0]] for k in names}}
    print(f"CAMERA {tag} (kept): {len(names)} marked joints, rms {rms:.1f} px; worst " + ", ".join(f"{k} {math.hypot(*r):.0f}" for k, r in sorted(zip(names, res), key=lambda q: -math.hypot(*q[1]))[:3]), flush=True)
(OUT / "seraph_skeleton.json").write_text(json.dumps({"world": joints, "views": report, "pose": SF.POSE}, indent=1), encoding="utf-8")
if os.environ.get("MECH_LINEUP"):          # the lineup card (lineup.py): the hero camera's stance, which is the only one this build stands in
    import lineup
    feet = {s: [o for o in (leg["foot"], *leg["foot"].children_recursive) if o.type == "MESH" and not o.hide_render] for s, leg in legs.items()}
    lineup.run("Seraph", "heavy", feet, feet["L"], roots=[pel], preset="seraph", paint_args={"legibility": 1.4})
    sys.exit(0)
rig, cam, centre, radius = M.stage_field(8 if QUICK else int(os.environ.get("MECH_SAMPLES", 48)))
scene = bpy.context.scene
W = 1050 if QUICK else 1600
CHEST, PAULDRON, PAULDRON_REAR = [200, 0, 520, 300], [440, 20, 700, 330], [700, 15, 810, 150]
upper = lambda name: name.startswith(("Torso.", "Helmet.", "Face."))
# the balance in the side view: every mesh taken solid and of one density, its centre of volume against the feet
import bmesh
dg, tot, mom = bpy.context.evaluated_depsgraph_get(), 0.0, Vector()
feet = [c for o in scene.objects if o.type == "MESH" and o.name.startswith("Foot") for c in (o.matrix_world @ Vector(q) for q in o.bound_box)]
for o in scene.objects:
    if o.type == "MESH" and not o.get("stage") and not o.hide_render:
        bm = bmesh.new()
        bm.from_object(o, dg)
        bm.transform(o.matrix_world)
        v = abs(bm.calc_volume(signed=True))
        if v > 1e-6 and bm.faces:
            c = sum((f.calc_center_median() * f.calc_area() for f in bm.faces), Vector()) / sum(f.calc_area() for f in bm.faces)
            tot, mom = tot + v, mom + c * v
        bm.free()
com = mom / tot
lo_b, hi_b = M.bounds()
BALANCE = {"com": [round(c, 2) for c in com], "feet_y": [round(min(c.y for c in feet), 2), round(max(c.y for c in feet), 2)], "ankles_y": round(sum(leg["links"][1].matrix_world.translation.y for leg in legs.values()) / 2, 2) if False else None,
           "foremost_y": round(hi_b.y, 2), "rearmost_y": round(lo_b.y, 2), "chest_lip_y": round((FR @ Vector((0, 2.25, 0.05))).y, 2)}
print("BALANCE", json.dumps(BALANCE), flush=True)
(OUT / "seraph_balance.json").write_text(json.dumps(BALANCE), encoding="utf-8")
for tag in ("hero", "rear"):
    M.silhouette(rig, cam, radius, 0, 0, OUT / f"{STAGE}_sil_{tag}.png", (700 if tag == "hero" else 648, 0), solved=cams[tag])
    if QUICK:
        M.preview(rig, cam, cams[tag], OUT / f"{STAGE}_{tag}.png", W)
    else:
        M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_{tag}.png", (W, W), solved=cams[tag])
if AT >= 2 and not os.environ.get("SERAPH_NO_EDGES"):
    armour = lambda name: ".fit." not in name and ".mark." not in name and not name.endswith((".machine", ".steel", ".rubber", ".seat", ".eye", ".ram", ".soft")) and not name.startswith(("Conduit", "ChestHose", "KneeHose", "CoolingPipe"))  # noqa: E731
    (OUT / f"{STAGE}_edges_hero.json").write_text(json.dumps(M.built_edges(cams["hero"], keep=armour)), encoding="utf-8")
    print("edges s", round(time.time() - t0, 1), flush=True)
crops = (("chest", "hero", CHEST, 1280), ("pauldron", "hero", PAULDRON, 1040), ("pauldron_rear", "rear", PAULDRON_REAR, 880), ("battery", "hero", [110, 40, 270, 220], 800))
if QUICK:
    for name, tag, box, w in crops:
        M.preview(rig, cam, cams[tag], OUT / f"{STAGE}_{name}.png", w, box)
    M.shot(rig, cam, radius, 90, 6.0, OUT / f"{STAGE}_turn_090.png", (700, 700), margin=0.8, lens=85.0)
else:
    for name, tag, box, w in crops:
        M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_{name}.png", (w, w), solved=cams[tag], box=box)
    meshes = [o for o in scene.objects if o.type in ("MESH", "CURVE", "FONT") and not o.get("stage") and not o.hide_render]
    for o in meshes:
        o.hide_render = not upper(o.name)
    M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_chest_alone.png", (1280, 1200), solved=cams["hero"], box=CHEST)
    for o in meshes:
        o.hide_render = False
    for az in (90, 35, 180):
        M.shot(rig, cam, radius, az, 6.0, OUT / f"{STAGE}_turn_{az:03d}.png", (1100, 1100), margin=0.8, lens=85.0)
    if STAGE == "full":
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "seraph.blend"))
print("total s", round(time.time() - t0, 1))
