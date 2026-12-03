"""The walker of concept sheet 23 (images/23.webp), first build: the character line and the massing.

The sheet is one painted view, no insets, no rear. The mech is a two-legged gun carrier: a long wedge hull raked
nose-down over forward-kneed legs, a slab gun slung on each side from a shoulder arm, both bores pitched down with
the hull. Its character line is the prow: the crease between the roof and the flank that falls from the turret
block's shoulder to the lens nose, with the cheek strakes, the roof's far edge and both gun barrels running the same
way under and beside it. walker_skel.py holds the layout, the marks, the traced lines and the camera;
walker_parts.py the parts. Library parts used: weapons_ballistic.walker_autocannon, weapons_sensor.walker_lens_box,
joints.trunnion_cradle, joints.knee_rams_trunnion.

MECH_QUICK: Workbench renders. Writes under MECH_OUT/walker/: walker_hero.png (the solved camera, the sheet's own
pixels), walker_rear.png, walker_side.png, walker_character.png (the solved camera cropped to the prow),
walker_sil.png, walker_edges.json (mechlib.built_edges), walker_part_<name>.png (a component alone at the solved
camera, in its crop of the sheet), walker_camera.json, walker.blend."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import walker_skel as WS
import walker_parts as WP
import hardpoint as H
import weapons_ballistic, weapons_sensor
import jointlib as J
import joints
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
T = Matrix.Translation
L = WS.LAYOUT
HZ = L["hip_z"]
HULL = T((0, 0, HZ))
OUT = Path(os.environ["MECH_OUT"]) / "walker"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)
QUICK = bool(os.environ.get("MECH_QUICK"))


def put(name, fn, to, **kw):
    b = M.Build(name, None, to)
    fn(b, **kw)
    return b.done()


# --- the hull: the prow first (the character line), then what stands on and under it ----------------------------------
put("Prow", WP.prow, HULL, sections=L["sections"])
put("Block", WP.turret_block, HULL, y0=L["rear_y"], y1=L["block_y"], hw=L["block_hw"], z0=L["block_z"][0], z1=L["block_z"][1])
put("Stack", WP.stack, HULL, z=L["block_z"][1])
put("Chin", WP.chin, HULL)
put("Pelvis", WP.pelvis, HULL, leg_x=L["leg_x"])
put("Nose", weapons_sensor.walker_lens_box, HULL @ T((0, L["nose_y"] - 1.2, 0.66)), size="M", cols=2, rows=2)
for side, s in (("L", -1), ("R", 1)):
    put(f"Cheek{side}", WP.cheek, HULL, s=s)
    put(f"CheekLens{side}", weapons_sensor.walker_lens_box, HULL @ T((s * 1.27, 4.25 - 0.5, 1.5)), size="S", cols=1, rows=1)

# --- the guns: shoulder arm, trunnion cradle (joints), autocannon (weapons) -------------------------------------------
(tx, ty, tz), muzzle, bore = WS.gun(L)
K = H.SIZES["L"]["k"]
for side, s in (("L", -1), ("R", 1)):
    put(f"Arm{side}", WP.shoulder, HULL, s=s, cradle=(L["gun_x"], L["gun_y"], L["gun_z"]))
    at = T((s * tx, ty, tz))
    rig = J.Rig(f"Trunnion{side}", at @ Matrix.Scale(K, 4), -L["gun_pitch"] - 0.5, 25.0)
    joints.trunnion_cradle(rig, -L["gun_pitch"], stand_in=False)
    rig.done()
    put(f"Gun{side}", weapons_ballistic.walker_autocannon, at @ H.RX(-L["gun_pitch"]) @ T((0, -0.55, -0.05)), size="L", receiver=2.5, height=1.1, shroud=(L["gun_len"] + 0.55) / K - 3.5)

# --- the legs: thigh, knee with its trunnion rams (joints), shin armour, foot -----------------------------------------
LEGS = WS.legs(L)
KNEE = 2.2
for side, s in (("L", -1), ("R", 1)):
    hip, knee, ankle = (Vector(LEGS[side][k]) for k in ("hip", "knee", "ankle"))
    put(f"Thigh{side}", WP.thigh, WP.limb(hip, knee), L=L["thigh"], out=-s)
    z = (knee - ankle).normalized()
    frame = Matrix((Vector((1, 0, 0)), z.cross(Vector((1, 0, 0))), z)).transposed().to_4x4()
    d = frame.to_3x3().transposed() @ (hip - knee)
    bend = math.degrees(math.atan2(-d.y, d.z))
    frame.translation = knee
    rig = J.Rig(f"Knee{side}", frame @ Matrix.Scale(KNEE, 4), -6.0, 70.0)
    joints.knee_rams_trunnion(rig, bend, bore=0.075, r=0.26)
    rig.done()
    print(f"KNEE {side} bend {bend:.1f}", flush=True)
    put(f"Shin{side}", WP.shin, WP.limb(knee, ankle), L=L["shin"])
    put(f"Foot{side}", WP.foot, T((ankle.x, ankle.y, 0.0)), ankle_z=L["ankle_z"])

import flatmark
for side, s in (("L", -1), ("R", 1)):
    py0, py1, pz0, pz1 = -0.5, 1.14, 1.88, 2.94
    host = bpy.data.objects.new(f"NumberHost{side}", None)
    bpy.context.scene.collection.objects.link(host)
    flatmark.numeral(host, M.frame_at((s * (L["block_hw"] + 0.125), (py0 + py1) / 2, HZ + (pz0 + pz1) / 2), (s, 0, 0), (0, 0, 1)), "03", 0.72 * 0.72, "stencil", f"Number{side}")      # through surface.numeral: read left to right on either side
M.update()
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "LOW", round(lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "LENGTH", round(hi.y - lo.y, 2), "build s", round(time.time() - t0, 1), flush=True)

if os.environ.get("MECH_LINEUP"):          # the lineup card (lineup.py): the one stance of the one painted view
    import lineup
    feet = {s: [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.hide_render and o.name.startswith(f"Foot{s}")] for s in ("L", "R")}
    lineup.run("Walker", "medium", feet, feet["L"], preset="mcr3", paint_args={"legibility": 1.5}, fit_card=True)
    raise SystemExit(0)

# --- the camera, the views, the edges -----------------------------------------------------------------------------------
cam_path = OUT / "walker_camera.json"
solved = json.loads(cam_path.read_text(encoding="utf-8")) if cam_path.exists() and os.environ.get("WALKER_KEEP_CAMERA") else WS.camera(L)
cam_path.write_text(json.dumps(solved, indent=1), encoding="utf-8")
import camsolve
print("\n".join(camsolve.report("walker", solved)), flush=True)
rig, cam, centre, radius = M.stage_field(8 if QUICK else int(os.environ.get("MECH_SAMPLES", 48)))
scene = bpy.context.scene
if QUICK:
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light, scene.display.shading.color_type, scene.display.shading.show_cavity = "STUDIO", "MATERIAL", True
    scene.display.shading.show_shadows = False
W = 1000 if QUICK else 1600
M.silhouette(rig, cam, radius, 0, 0, OUT / "walker_sil.png", (1024, 1024), solved=solved)
(OUT / "walker_edges.json").write_text(json.dumps(M.built_edges(solved)), encoding="utf-8")
M.shot(rig, cam, radius, 0, 0, OUT / "walker_hero.png", (W, W), solved=solved)
M.shot(rig, cam, radius, 0, 0, OUT / "walker_character.png", (W, W), solved=solved, box=WS.CHARACTER)
PARTS = WS.COMPONENTS
meshes = [o for o in scene.objects if (o.type in ("MESH", "FONT")) and not o.get("stage")]
for tag, spec in PARTS.items():
    for o in meshes:
        o.hide_render = not o.name.startswith(tuple(spec["objects"]))
    M.shot(rig, cam, radius, 0, 0, OUT / f"walker_part_{tag}.png", (700, 700), solved=solved, box=spec["box"])
for o in meshes:
    o.hide_render = False
M.shot(rig, cam, radius, 215.0, 6.0, OUT / "walker_rear.png", (W, W), margin=0.8, lens=85.0)
M.shot(rig, cam, radius, 90.0, 3.0, OUT / "walker_side.png", (W, W), margin=0.8, lens=120.0)
if not QUICK:
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "walker.blend"))
print("total s", round(time.time() - t0, 1))
