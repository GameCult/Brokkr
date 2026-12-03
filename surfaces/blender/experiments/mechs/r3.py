"""R-3, second pass: the operator's concept sheet (images/26.webp), rebuilt mass first.

Kept from the first pass (nibu/fable-r3 f378c6b): the four cameras (r3_cameras.json), the marks and traced lines
(concepts.json "r3"), the skeleton triangulated from the sheet's three elevations (skel3d.three_view). New: every
part (r3_body.py over massing.py and r3_form.py), and the skeleton's body: a tree of kit joints with records
(r3_bones.py), stood as the elevations have it and rolled onto the hero view's stride (r3_pose.py).

The character form is the prow: a deep keel hung before the stooped spine, its narrow face between two edges that
converge from the horns down through the gap into the lower hull. It is built first, alone (R3_STAGE=line), then
the three masses (mass), the wells (wells), the plates and the ribs under them (plates), then everything else (full).

R3_POSE=hero rolls the tree onto the stride and renders the hero view at the kept hero camera; the default stands
it and renders the three elevations. MECH_QUICK renders by Workbench (seconds). R3_VIEWS=hero,side limits the views.
Writes MECH_OUT/r3/: <stage>_<view>.png (the sheet's own pixels), <stage>_sil_<view>.png, edges_<view>.json
(mechlib.built_edges, full only), joints_<pose>.json (the brokkr.joints report and the pose), parts.json."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import skel3d
import r3_pose
import r3_bones as RB
import r3_form as RF
import r3_body as R
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
R.paints()
STAGES = ("line", "mass", "wells", "plates", "full")
STAGE = os.environ.get("R3_STAGE", "full")
AT = STAGES.index(STAGE)
POSE, QUICK = os.environ.get("R3_POSE", "stand"), bool(os.environ.get("MECH_QUICK"))
OUT = Path(os.environ["MECH_OUT"]) / "r3"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)
CAMS = {k: {kk: (vv.tolist() if hasattr(vv, "tolist") else vv) for kk, vv in c.items()} for k, c in r3_pose.cameras().items()}
STAND = skel3d.three_view("r3")
HERO, STRIDE = r3_pose.hero()
PARTS = {}


def part(name, objects, frozen=True):
    """Record a finished part's objects under its name and freeze them."""
    objects = [o for o in objects if o is not None]
    PARTS.setdefault(name, []).extend(o.name for o in objects)
    print(f"PART {name}: {len(objects)} objects, {round(time.time() - t0, 1)} s", flush=True)
    if frozen:
        R.freeze(objects)
    return objects


# --- the skeleton: kit joints with records, stood, then rolled onto the stride ------------------------------------------
B = RB.build(STAND)
print(f"SKELETON stood: worst joint {1000 * RB.miss(B, STAND):.1f} mm off the elevations' skeleton", flush=True)
if POSE == "hero":
    off = RB.pose(B, HERO)
    for side in ("l", "r"):
        r = STRIDE[side]
        print(f"STRIDE {side}: hip pitch {r['hip_pitch']:.1f} roll {r['hip_roll']:.1f} yaw {r['hip_yaw']:.1f}, knee {r['knee']:.1f}, toe yaw {r['toe_yaw']:.1f}; ankle {1000 * r['ankle_dz']:+.0f} mm; leg marks {r['rms']:.1f} px rms", flush=True)
    print(f"STRIDE rolled by brokkr_kitbash.roll: worst joint {1000 * off:.1f} mm off the solved pose; all 17 joints {STRIDE['rms_all']:.1f} px rms at the kept hero camera ({STRIDE['rms_standing']:.1f} with the legs standing)", flush=True)
JOINTS = HERO if POSE == "hero" else STAND
(OUT / f"joints_{POSE}.json").write_text(json.dumps({"world": JOINTS, "stride": STRIDE if POSE == "hero" else None, "records": RB.report(B)}, indent=1), encoding="utf-8")
trunk, pelvis = B["Trunk"], B["Pelvis"]
head = M.stick("HeadTop", JOINTS["head"], Vector(JOINTS["head"]) + Vector((0, 0, 1)), hang=False, parent=B["Head"])   # the turret's frame: the world's axes at the head joint, carried by the neck's pan

# --- the character form first: the prow, and the lower hull its lines run on into ---------------------------------------
prow = R.prow_mass(trunk)
hull = R.hull_mass(pelvis)
masses = [prow, hull]
if AT >= 1:
    turret = R.turret_mass(head)
    masses.append(turret)
if AT >= 2:
    wells = R.prow_wells(trunk)
    if AT == 2:
        MS = R.MS
        MS.carve(prow, wells)
if AT >= 3:
    part("Prow", R.prow_plates(prow, wells), frozen=AT < 4)
    part("Prow", R.prow_ribs(prow, wells))
    part("Hull", R.hull_plates(hull), frozen=AT < 4)
    part("Turret", R.turret_plates(turret), frozen=AT < 4)
    for m in masses:
        m.hide_render = True
if AT >= 4:
    import r3_full
    r3_full.build(B, JOINTS, POSE, part, prow, hull, turret, wells)
(OUT / "parts.json").write_text(json.dumps(PARTS, indent=1), encoding="utf-8")
M.update()
lo, hi = M.bounds([o for o in bpy.context.scene.objects if o.type == "MESH" and not o.hide_render])
print("STAGE", STAGE, "POSE", POSE, "HEIGHT", round(hi.z - lo.z, 2), "LOW", round(lo.z, 3), "WIDTH", round(hi.x - lo.x, 2), "DEPTH", round(hi.y - lo.y, 2), "objects", len(bpy.data.objects), "build s", round(time.time() - t0, 1), flush=True)
if os.environ.get("R3_BUILD_ONLY"):
    sys.exit(0)

# --- views ---------------------------------------------------------------------------------------------------------------
final = AT == 4 and not QUICK
stage_, cam, centre, radius = (M.stage_field if (final and POSE == "hero") else M.stage)(int(os.environ.get("MECH_SAMPLES", "48")))
tags = ("hero",) if POSE == "hero" else ("front", "side", "rear")
only = [t for t in os.environ.get("R3_VIEWS", "").split(",") if t]
ZOOM = {"hero": 3.0, "front": 4.0, "side": 4.0, "rear": 4.0}
for tag in tags:
    if only and tag not in only:
        continue
    c = CAMS[tag]
    width = round(ZOOM[tag] * (c["box"][2] - c["box"][0]))
    if not final:
        M.preview(stage_, cam, c, OUT / f"{STAGE}_{tag}.png", width)
        continue
    M.solved_view(stage_, cam, c, width)
    M.shot(stage_, cam, radius, 0, 0, OUT / f"{STAGE}_{tag}.png", (width, 0), solved=c)
    M.silhouette(stage_, cam, radius, 0, 0, OUT / f"{STAGE}_sil_{tag}.png", (width, 0), solved=c)
    keep = lambda n: ".fit." not in n and ".mark." not in n and not n.endswith(".machine") and not n.startswith("Mark.")   # noqa: E731
    (OUT / f"edges_{tag}.json").write_text(json.dumps(M.built_edges(c, keep=keep)), encoding="utf-8")
if AT == 4:
    import r3_full
    r3_full.closeups(stage_, cam, PARTS, OUT, POSE, QUICK)
    if final:
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / f"r3_{POSE}.blend"))
print("total s", round(time.time() - t0, 1))
