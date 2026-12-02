"""CHIMERA: the operator's concept sheet 28 (images/28.webp), a 13.8 m asymmetric fire-support mech, first pass:
laid on its skeleton and dressed with chimera_parts.py. Joints as the sheet draws them: canted side-bearing hips,
disc-capped knees, drum shoulders. What is a stand-in is named so in chimera_parts.py. MECH_STAGE=1: bare skeleton.
The kit's ranges do not reach this mech (torso frame 4 m, bearing 0.6 m long): the waist ring is at its longest and
the shoulders are marked at the bearings, inside the pauldrons."""
import math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import skeleton
import chimera_parts as CP
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
F, T = M.frame_at, Matrix.Translation
STAGE = int(os.environ.get("MECH_STAGE", "3"))
SK = skeleton.solve("chimera")
CROSS = 0.4
CFG = dict(pelvis=dict(ring_r=0.8, top_r=0.9, depth=1.8), hip_h=0.4, links=[(0, 1.0, 1.0), (0, 0.9, 0.9)], pin_r=0.2, bore=0.15, foot=(1.0, 1.4, 0.8), foot_part="trident",
           knee="none", ankle="cross", ankle_drive="none", cross_drop=CROSS, waist_h=0.6, twist=0,
           chassis=dict(width=4.0, depth=2.2, top_r=0.4, side_r=0.9), arms="drum",
           arm=dict(pin_r=0.2, width=0.9, depth=0.9, fore={"L": 1.8, "R": 1.2}, face_r=0.5),
           aims={"L": (None, None, (-0.15, 0.35, -1)), "R": (None, None, (-0.2, 1, -0.5))}, guns={})
M.lay(SK, CFG, hull_top=11.7, depth={"L": (0.7, 0.2), "R": (0.4, -0.3)}, elbow_y={"L": 0.4, "R": 1.6}, splay=0.0, cant=skeleton.cant(SK))
CFG["foot"] = (CFG["foot"][0], CFG["foot"][1], CFG["foot"][2] - CROSS)
CFG["pelvis"]["height"] = min(CFG["pelvis"]["height"], 2.0)      # the kit's hip block is 2 m at its tallest; the skeleton asks 2.45, so the waist sits 0.22 m low
body = M.biped(CFG)
pel, legs, core, arms = body["pelvis"], body["legs"], body["core"], body["arms"]
MIR = Matrix.Diagonal((-1.0, 1.0, 1.0, 1.0))


def put(name, fn, host, to_host, lines=None, **kw):
    before, t = set(bpy.data.objects.keys()), time.time()
    build = M.Build(name, host, to_host)
    fn(build, **kw)
    build.done()
    M.rest(before)
    for own, line in (lines or {}).items():
        M.flow(line, host, to_host, build.lines[own])
    print("PUT", name, round(time.time() - t, 1), flush=True)
    return build


if STAGE > 1:
    CH = CFG["chassis"]["height"]
    put("Chest", CP.chest, core, None, lines={"crease": "chest"}, height=CH)
    put("Cockpit", CP.cockpit, core, T((0, 0.7, CH)))
    put("RearCooling", CP.rear_cooling, core, None)
    to_core = core.matrix_world.inverted()
    put("Shield", CP.shield, core, T(to_core @ arms["L"]["upper"].matrix_world.translation), lines={"edge": "shield_edge"})
    put("ArmPlateL", CP.leg_plate, arms["L"]["upper"], M.seat(arms["L"]["upper"], outboard=-1, side=-1), lines={"outer": "arm_l"}, length=CFG["arm"]["upper"], width=(1.3, 1.2), depth=0.7)
    put("ForePlateL", CP.leg_plate, arms["L"]["fore"], M.seat(arms["L"]["fore"], outboard=-1, side=-1), lines={"outer": "arm_l"}, length=CFG["arm"]["fore"]["L"], width=(1.2, 1.0), depth=0.7)
    put("Cannon", CP.rotary_cannon, arms["R"]["fore"], M.seat_along(arms["R"]["fore"]), lines={"bore": "cannon"})
    put("PelvisDress", CP.pelvis, pel, None, lines={"cod": "chest"}, span=CFG["pelvis"]["span"], drum=CFG["hip_h"] + 0.1)
    (L1, _, _), (L2, _, _) = CFG["links"]
    for side, leg in legs.items():
        sx = -1 if side == "L" else 1
        thigh, shin = leg["links"]
        line = {"outer": "leg_l_outer" if side == "L" else "leg_r_outer"}
        put(f"Thigh{side}", CP.leg_plate, thigh, M.seat(thigh, outboard=-1, side=sx), lines=line, length=L1, width=(1.7, 1.5), depth=0.95)
        put(f"Shin{side}", CP.leg_plate, shin, M.seat(shin, outboard=-1, side=sx), lines=line, length=L2, width=(1.5, 1.3), depth=0.9)
        put(f"Foot{side}", CP.foot, leg["foot"], M.seat(leg["foot"], (0, 0, -CROSS), outboard=-1, side=sx), lines=line, drop=SK["joints"]["ankle"][1])

M.wake()
lo, _ = M.bounds()
pel.location.z -= lo.z
M.update()
M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal"})
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "DEPTH", round(hi.y - lo.y, 2))
M.report_skeleton("chimera", body)
M.field_views("chimera", t0, hero=(22.0, 3.0), rear=(180.0, 2.0), samples=64, hero_size=(1600, 1600), joints=M.joint_points(body),
              hero_cam=dict(lens=30.0, eye=2.5, margin=0.8), rear_cam=dict(lens=70.0, eye=4.0, margin=0.8))
