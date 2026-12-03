"""KESTREL, second pass: the operator's concept sheet (images/29.webp), rebuilt mass first.

The character is the torso's side profile: one long curve from the sensor beak up the forehead and over the hunched
back to the tail (ruling kestrel-curved-torso-profile). kestrel_trace.py takes that curve off the sheet's SIDE view;
kestrel_form.py makes it a mass and cuts the mass into plates in the curve's own coordinates; kestrel_body.py builds.

Kept from the first pass: the marks (concepts.json "kestrel": the joints of the hero and rear views, the component
crops, the flow lines). New: the side trace, the cameras (the hero's solved by camsolve from those marks; the side,
front and rear views set square-on at the sheet's scale), and every part function.

KESTREL_STAGE stops the build early: volume (the solid masses alone), recess (wells cut), plates, full (default).
MECH_QUICK renders by Workbench. KESTREL_VIEWS names the views to render (side,front,rear,hero); KESTREL_COLOURS
gives each torso plate a colour of its own (a work view); KESTREL_NO_DETAIL, _NO_EDGES and _NO_PARTS skip the
detail pass, the built edges and the components' photographs. Writes under MECH_OUT/kestrel/: <stage>_<view>.png for side, front, rear, hero
(each at its camera, the sheet's own pixels), <stage>_sil_<view>.png, <stage>_edges_side.json and _hero.json
(mechlib.built_edges), <stage>_turn_*.png, kestrel_skeleton.json."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import kestrel_form as KF
import kestrel_body as KB
import massing as MS
import camsolve
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
STAGES = ("volume", "recess", "plates", "full")
STAGE = os.environ.get("KESTREL_STAGE", "full")
AT = STAGES.index(STAGE)
QUICK = bool(os.environ.get("MECH_QUICK"))
OUT = Path(os.environ["MECH_OUT"]) / "kestrel"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)
P = "khaki"

# --- the torso: mass first ----------------------------------------------------------------------------------------------
mass = KB.torso_mass(P if AT < 2 else KB.CORE)
limbs = KB.limb_masses(P if AT < 3 else KB.CORE)
if AT >= 1:
    skin = mass.copy()                      # the uncarved surface, which the plates are taken from
    skin.data = mass.data.copy()
    wells = KB.torso_wells()
    if AT >= 2:                             # under plates the mass is the dark core, 0.16 m inside them
        bpy.data.objects.remove(mass, do_unlink=True)
        mass = KB.faceted(MS.solid("Torso.core", *KF.torso(0.16, narrow=0.16), Matrix.Identity(4), KB.CORE, levels=0, flat=False))
    MS.carve(mass, list(wells.values()), flat=False)
if AT >= 2:
    torso = KB.torso_plates(skin, wells)
    if AT >= 3 and not os.environ.get("KESTREL_NO_DETAIL"):
        DETAIL = KB.detail()
        print("detail s", round(time.time() - t0, 1), flush=True)
    print("FROZEN", KB.freeze(torso), "torso plates; s", round(time.time() - t0, 1), flush=True)
if AT >= 3:
    KB.full(limbs)
if AT >= 1:
    bpy.data.objects.remove(skin, do_unlink=True)
M.update()
M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal", "olive": "khaki"})
if os.environ.get("KESTREL_COLOURS"):          # work view: each torso plate in a colour of its own
    import colorsys
    names = sorted(o.name for o in bpy.data.objects if o.name.startswith("Torso.") and not o.name.endswith((".core", ".mass")))
    for i, name in enumerate(names):
        mat = bpy.data.materials.new("dbg" + name)
        mat.diffuse_color = (*colorsys.hsv_to_rgb((i * 0.381966) % 1.0, 0.75, 0.9), 1.0)
        bpy.data.objects[name].data.materials.clear()
        bpy.data.objects[name].data.materials.append(mat)
        print("COLOUR", name, [round(c, 2) for c in mat.diffuse_color[:3]], flush=True)
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "LOW", round(lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "DEPTH", round(hi.y - lo.y, 2), "stage", STAGE, "build s", round(time.time() - t0, 1), flush=True)
M.tops()

# --- the cameras, the views, the edges --------------------------------------------------------------------------------
cams = KF.cameras()
marks = KF.BOOK["skeleton"]["views"]
report = {}
for tag in ("hero", "rear"):
    cam = cams[tag]
    world = cam.get("solved") or {k: list(v) for k, v in KF.JOINTS.items()}
    names = [k for k in marks[tag]["joints"] if k in world]
    res = camsolve.project(cam, [world[k] for k in names]) - [marks[tag]["joints"][k] for k in names]
    rms = float((res ** 2).sum(1).mean() ** 0.5)
    report[tag] = {"rms": rms, "model": cam.get("model"), "residuals": {k: [float(a), float(b)] for k, (a, b) in zip(names, res)}, "projected": {k: [float(c) for c in camsolve.project(cam, [world[k]])[0]] for k in names}}
    print(f"CAMERA {tag} ({cam.get('model')}): {len(names)} marked joints, rms {rms:.1f} px; worst " + ", ".join(f"{k} {math.hypot(*r):.0f}" for k, r in sorted(zip(names, res), key=lambda q: -math.hypot(*q[1]))[:3]), flush=True)
(OUT / "kestrel_skeleton.json").write_text(json.dumps({"world": {k: list(v) for k, v in KF.JOINTS.items()}, "views": report}, indent=1), encoding="utf-8")
rig, cam, centre, radius = M.stage_field(8 if QUICK else int(os.environ.get("MECH_SAMPLES", 48)))
scene = bpy.context.scene
# the hero view draws the hull nodded on its neck and the torso turned on its waist ring (kestrel_form.POSE); the
# flat views draw both square
turn = bpy.data.objects.new("Torso.pose", None)
nod = bpy.data.objects.new("Hull.pose", None)
for o in (turn, nod):
    scene.collection.objects.link(o)
turn.location = Vector(KF.JOINTS["waist"])
M.update()
nod.parent = turn
nod.matrix_world = Matrix.Translation(KF.POSE["hero"]["pivot"])
M.update()
for o in scene.objects:
    if o.type in ("MESH", "CURVE", "FONT") and not o.get("stage"):
        top = o
        while top.parent is not None and top.parent not in (turn, nod):
            top = top.parent
        if top.parent is None and (KB.hull(top.name) or KB.arms(top.name)):
            world = top.matrix_world.copy()
            top.parent = nod if KB.hull(top.name) else turn
            top.matrix_world = world


def pose(tag):
    p = KF.POSE.get(tag, {})
    turn.rotation_euler = (0, 0, math.radians(p.get("twist", 0.0)))
    nod.rotation_euler = (math.radians(-p.get("pitch", 0.0)), 0, 0)
    M.update()


if os.environ.get("MECH_LINEUP"):          # the lineup card (lineup.py): the hero view's pose, the hull nodded and the torso turned
    import lineup
    pose("hero")
    feet = {s: [o for o in scene.objects if o.type == "MESH" and not o.hide_render and o.name.startswith(f"Foot{s}")] for s in ("L", "R")}
    lineup.run("Kestrel", "light", feet, feet["L"], preset="kestrel", paint_args={"legibility": 1.5}, fit_card=True)
    raise SystemExit(0)
WIDTH = {"hero": 1050 if QUICK else 1600, "side": 900, "front": 900, "rear": 900}
VIEWS = [v for v in os.environ.get("KESTREL_VIEWS", "side,front,rear,hero").split(",") if v]
for tag in VIEWS:
    pose(tag)
    cam.data.clip_start = max(0.1, cams[tag]["distance"] - 40.0)      # a set camera stands 400 m off: keep the depth buffer for the figure
    M.silhouette(rig, cam, radius, 0, 0, OUT / f"{STAGE}_sil_{tag}.png", (700 if tag == "hero" else 648, 0), solved=cams[tag])
    if QUICK:
        M.preview(rig, cam, cams[tag], OUT / f"{STAGE}_{tag}.png", WIDTH[tag])
    else:
        M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_{tag}.png", (WIDTH[tag], WIDTH[tag]), solved=cams[tag])
TORSO_BOX = [862, 8, 1024, 135]
pose("side")
cam.data.clip_start = cams["side"]["distance"] - 40.0
if QUICK:
    M.preview(rig, cam, cams["side"], OUT / f"{STAGE}_profile.png", 1296, TORSO_BOX)
else:
    M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_profile.png", (1296, 1296), solved=cams["side"], box=TORSO_BOX)
if AT >= 2 and not os.environ.get("KESTREL_NO_EDGES"):
    armour = lambda name: name.startswith("Torso.") and not name.endswith((".core", ".mass"))  # noqa: E731
    (OUT / f"{STAGE}_edges_side.json").write_text(json.dumps(M.built_edges(cams["side"], keep=armour)), encoding="utf-8")
    pose("hero")
    (OUT / f"{STAGE}_edges_hero.json").write_text(json.dumps(M.built_edges(cams["hero"], keep=armour)), encoding="utf-8")
    pose("side")
    print("edges s", round(time.time() - t0, 1), flush=True)
cam.data.clip_start = 0.1
if STAGE == "full" and not os.environ.get("KESTREL_NO_PARTS"):      # the components, each from where its inset is drawn
    for name, (target, spanned, az, el) in KB.COMPONENTS.items():
        M.closeup(rig, cam, Vector(target), spanned, az, el, OUT / f"part_{name}.png", size=(600, 600) if QUICK else (760, 760))
if QUICK:
    M.shot(rig, cam, radius, 35, 6.0, OUT / f"{STAGE}_turn_035.png", (700, 700), margin=0.8, lens=85.0)
elif STAGE != "full":
    M.shot(rig, cam, radius, 35, 6.0, OUT / f"{STAGE}_turn_035.png", (1100, 1100), margin=0.8, lens=85.0)
else:
    for az in (35, 90, 145, 215):
        M.shot(rig, cam, radius, az, 6.0, OUT / f"{STAGE}_turn_{az:03d}.png", (1100, 1100), margin=0.8, lens=85.0)
    if STAGE == "full":
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "kestrel.blend"))
print("total s", round(time.time() - t0, 1))
