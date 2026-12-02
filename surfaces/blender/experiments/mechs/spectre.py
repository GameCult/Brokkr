"""SPECTRE (concept sheet 31, images/31.webp), first build.

A two-legged hunter-killer with no head and no hands: a long wedge hull whose beak is the cockpit, a six-sided pod on
each flank, a gun hung under each pod on one lateral pin, and under the hull three-link legs (thigh forward, a short
link back to a hock, shank forward) on four-toed feet. Its character line is the brow: the roof plate's edge, which
runs from the tail forward along the hull and down the beak to a point over the visor slot, the cheek's lower edge
and both gun barrels running the same way under it. spectre_skel.py holds the layout, the marks, the traced lines
and the cameras; spectre_parts.py the parts.

Method (mech-build-common): the cameras first (brokkr_reference's solve); the hull as one closed mass, looked at as
a silhouette at the solved cameras (SPECTRE_STAGE=volume); the visor slots cut from it; its surface split into
plates along its own creases (massing.plate), so the brow is one crease of the mass and the plates each side of it
are cut on it. Finished parts are frozen (brokkr_kitbash.freeze).

Library parts used: weapons_ballistic.spectre_em_gun, weapons_ballistic.spectre_drum_gun,
weapons_missile.spectre_recessed_rack (and its outline, spectre_pod_face, for both pods), joints.bellows_hip,
joints.heel_rams_ankle (added for this build).

The sheet contradicts itself on sides: the hero draws the rack and the drum gun on the mech's left, the rear view and
the labels on its right. The hero is followed. The rear view also hangs the guns straight down; this build keeps the
hero's pose in every view.

MECH_QUICK: Workbench previews. Writes under MECH_OUT/spectre/: <stage>_hero.png, _rear.png, _side.png (the solved
cameras, the sheet's own pixels), <stage>_sil_<view>.png, spectre_character.png, spectre_edges.json
(mechlib.built_edges at the hero camera), spectre_part_<name>.png, spectre_turn_<az>.png, spectre_cameras.json,
spectre_build.json, spectre.blend."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import massing as MS
import spectre_skel as SS
import spectre_parts as SP
import hardpoint as H
import jointlib as J
import joints
import weapons_ballistic, weapons_missile
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
T, F = Matrix.Translation, M.frame_at
L = SS.LAYOUT
STAGE = os.environ.get("SPECTRE_STAGE", "full")
FULL = STAGE == "full"
QUICK = bool(os.environ.get("MECH_QUICK"))
OUT = Path(os.environ["MECH_OUT"]) / "spectre"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)
HULLF = T(L["waist"]) @ Matrix.Rotation(math.radians(-L["pitch"]), 4, "X") @ T(-Vector(L["waist"]))
MIRROR = Matrix.Scale(-1, 4, (1, 0, 0))
FAT = lambda k: Matrix.Diagonal((k, k, 1.0, 1.0))  # noqa: E731   a limb part made thicker, its length kept


def put(name, fn, to, **kw):
    b = M.Build(name, None, to)
    fn(b, **kw)
    return b.done()


# --- the hull: mass, wells, plates (the brow first) ---------------------------------------------------------------------
mass = SP.hull_mass(HULLF, L, "khaki" if not FULL else "gunmetal")
PLATES = []
if FULL:
    skin = mass.copy()
    skin.data = mass.data.copy()
    vb = M.Build("Visor", None, HULLF)
    wells = SP.visor(HULLF, L, vb)
    vb.done()
    MS.carve(mass, wells)
    PLATES = SP.hull_plates(skin, L)
    bpy.data.objects.remove(skin, do_unlink=True)
    mass.name = "Hull.core"
    put("Tail", SP.tail, HULLF, L=L)
    put("Stack", SP.stack, HULLF, L=L)
    put("Guts", SP.guts, HULLF, L=L)

# --- pods, the rack, the guns ---------------------------------------------------------------------------------------------
pod, sh = L["pod"], L["shoulder"]
GUNS = {}
for side, sx in (("L", -1), ("R", 1)):
    at = HULLF @ T((sx * pod["x"], pod["y1"], pod["z"])) @ (MIRROR if sx < 0 else Matrix.Identity(4)) @ Matrix.Scale(pod["k"], 4)
    put(f"Pod{side}", SP.pod, at, L=(pod["y1"] - pod["y0"]) / pod["k"], rack=sx < 0)
    if sx < 0 and FULL:
        put("Rack", weapons_missile.spectre_recessed_rack, at, size="M")
    pin = HULLF @ Vector((sx * sh[0], sh[1], sh[2]))
    put(f"Shoulder{side}", SP.shoulder, HULLF @ T((sx * sh[0], sh[1], sh[2])), drop=pod["z"] - 0.98 * pod["k"] - sh[2] + 0.1)
    _, bore = SS.gun(side)
    y = Vector(bore)
    z = (Vector((0, 0, 1)) - y * y.z).normalized()
    frame = Matrix((y.cross(z), y, z)).transposed().to_4x4()
    frame.translation = pin + y * 0.1
    if FULL:
        if sx > 0:
            put("GunR", weapons_ballistic.spectre_em_gun, frame, size="M", barrel=1.6)
        else:
            put("GunL", weapons_ballistic.spectre_drum_gun, frame, size="M")
    GUNS[side] = {"pin": list(pin), "bore": list(bore)}

# --- pelvis, hips, legs ----------------------------------------------------------------------------------------------------
put("Pelvis", SP.pelvis, Matrix.Identity(4), L=L)
LEGS = SS.legs()
RAMS = {}
for side, sx in (("L", -1), ("R", 1)):
    hip, knee, hock, ankle = (Vector(LEGS[side][k]) for k in ("hip", "knee", "hock", "ankle"))
    out = -sx
    splay = math.degrees(math.atan2(abs(knee.x) - abs(hip.x), hip.z - knee.z))
    rig = J.Rig(f"Hip{side}", T((sx * (abs(hip.x) - 0.5), 0, hip.z)) @ (SP.RZ(180) if sx < 0 else Matrix.Identity(4)) @ Matrix.Scale(1.45, 4), -18.0, 28.0)
    joints.bellows_hip(rig, -splay if sx > 0 else -splay, reach=0.14, stand_in=False)
    rig.done()
    put(f"Thigh{side}", SP.thigh, SP.limb(hip, knee) @ FAT(1.35), L=(knee - hip).length, out=out)
    put(f"Knee{side}", SP.pivot, Matrix.Identity(4), at=F(knee, (1, 0, 0), (0, 0, 1)), r=0.36, w=0.92)
    put(f"HockLink{side}", SP.hock_link, SP.limb(knee, hock) @ FAT(1.3), L=(hock - knee).length, out=out)
    put(f"Hock{side}", SP.pivot, Matrix.Identity(4), at=F(hock, (1, 0, 0), (0, 0, 1)), r=0.3, w=0.8)
    put(f"HockShield{side}", SP.hock_shield, F(hock + Vector((sx * 0.47, 0, 0)), (sx, 0, 0), (0, 0, 1)))
    put(f"Shank{side}", SP.shank, SP.limb(hock, ankle) @ FAT(1.4), L=(ankle - hock).length, out=out)
    z = (hock - ankle).normalized()
    x = (Vector((1, 0, 0)) - z * z.x).normalized()
    yv = z.cross(x)
    frame = Matrix((x, yv, z)).transposed().to_4x4()
    frame.translation = ankle
    up = frame.to_3x3().transposed() @ Vector((0, 0, 1))
    angle = math.degrees(math.atan2(-up.y, up.z))
    K = 1.5
    rig = J.Rig(f"Ankle{side}", frame @ Matrix.Scale(K, 4), angle - 15.0, angle + 15.0)
    joints.heel_rams_ankle(rig, angle, shank=((hock - ankle).length - 0.25) / K, stand_in=False)
    rig.done()
    RAMS[side] = {k: {"ok": v["ok"], "text": v["text"]} for k, v in rig.fits.items()}
    put(f"Foot{side}", SP.foot, T((ankle.x, ankle.y, 0)) @ SP.RZ(-10 * sx), ankle_z=ankle.z, out=out)

# --- markings ----------------------------------------------------------------------------------------------------------------
if FULL:
    for side, sx in (("L", -1), ("R", 1)):
        host = bpy.data.objects.new(f"NumberHost{side}", None)
        bpy.context.scene.collection.objects.link(host)
        M.stencil_text(f"Number{side}", host, HULLF @ F((sx * (pod["x"] + 0.9 * pod["k"]), pod["y1"] - 0.95, pod["z"] + 0.05), (sx, 0, 0), (0, 0, 1)), "03", 0.36)

# --- freeze what is finished -----------------------------------------------------------------------------------------------
M.update()
frozen, refused = 0, []
if FULL and not os.environ.get("SPECTRE_NO_FREEZE"):
    tf = time.time()
    for o in list(bpy.context.scene.objects):
        if o.type == "MESH" and o.modifiers and not o.hide_render:
            try:
                if "FINISHED" in bpy.ops.brokkr_kitbash.freeze(object_name=o.name):
                    frozen += 1
                else:
                    refused.append(o.name)
            except RuntimeError as error:
                refused.append(f"{o.name}: {str(error).strip().splitlines()[-1][:120]}")
    print(f"FREEZE {frozen} objects frozen in {time.time() - tf:.1f} s; refused {len(refused)}: {refused[:6]}", flush=True)
lo, hi = M.bounds()
SIZE = {"height": round(hi.z - lo.z, 2), "low": round(lo.z, 2), "width": round(hi.x - lo.x, 2), "length": round(hi.y - lo.y, 2)}
print("SIZE", SIZE, "stage", STAGE, "build s", round(time.time() - t0, 1), flush=True)

# --- the cameras, the views, the edges ------------------------------------------------------------------------------------
cam_path = OUT / "spectre_cameras.json"
cams = json.loads(cam_path.read_text(encoding="utf-8")) if cam_path.exists() and os.environ.get("SPECTRE_KEEP_CAMERAS") else SS.cameras()
cam_path.write_text(json.dumps(cams, indent=1), encoding="utf-8")
for tag, c in cams.items():
    print(SS.report(tag, c), flush=True)
rig, cam, centre, radius = M.stage_field(8 if QUICK else int(os.environ.get("MECH_SAMPLES", 48)))
scene = bpy.context.scene
W = 1512 if not QUICK else 1134
WIDTH = {"hero": W, "rear": 792, "side": 792}
for tag, c in cams.items():
    M.silhouette(rig, cam, radius, 0, 0, OUT / f"{STAGE}_sil_{tag}.png", (c["box"][2] - c["box"][0], 0), solved=c)
    if QUICK:
        M.preview(rig, cam, c, OUT / f"{STAGE}_{tag}.png", WIDTH[tag])
    else:
        M.shot(rig, cam, radius, 0, 0, OUT / f"{STAGE}_{tag}.png", (WIDTH[tag], 0), solved=c)
if FULL:
    armour = lambda name: not name.endswith((".machine", ".steel", ".rubber", ".glass", ".lamp")) and not name.startswith(("Number", "Guts", "Hip", "Ankle"))  # noqa: E731
    edges = M.built_edges(cams["hero"], keep=armour)
    (OUT / "spectre_edges.json").write_text(json.dumps(edges), encoding="utf-8")
    import numpy as np
    core = SS._core()
    lines = {k: [[float(c) for c in q] for q in core.project(cams["hero"], [list(HULLF @ Vector(p)) for p in pts])] for k, pts in SP.creases(L).items()}
    for side in ("L", "R"):
        g = GUNS[side]
        lines[f"gun_{side.lower()}"] = [[float(c) for c in q] for q in core.project(cams["hero"], [list(Vector(g["pin"]) + Vector(g["bore"]) * d) for d in (0.3, 3.4)])]
    (OUT / "spectre_build.json").write_text(json.dumps({"size": SIZE, "plates": PLATES, "frozen": frozen, "refused": refused, "rams": RAMS, "built_lines": lines, "legs": LEGS, "guns": GUNS}, indent=1), encoding="utf-8")
    shoot = (lambda path, w, box, c=cams["hero"]: M.preview(rig, cam, c, path, w, box)) if QUICK else (lambda path, w, box, c=cams["hero"]: M.shot(rig, cam, radius, 0, 0, path, (w, 0), solved=c, box=box))
    shoot(OUT / "spectre_character.png", 1320, SS.CHARACTER)
    meshes = [o for o in scene.objects if o.type in ("MESH", "FONT") and not o.get("stage") and not o.hide_render]
    for tag, spec in SS.COMPONENTS.items():
        for o in meshes:
            o.hide_render = not o.name.startswith(tuple(spec["objects"]))
        shoot(OUT / f"spectre_part_{tag}.png", 700, spec["box"])
    for o in meshes:
        o.hide_render = False
    if not QUICK:
        for az in (215, 90, 35):
            M.shot(rig, cam, radius, az, 6.0, OUT / f"spectre_turn_{az:03d}.png", (1100, 1100), margin=0.8, lens=85.0)
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "spectre.blend"))
print("total s", round(time.time() - t0, 1))
