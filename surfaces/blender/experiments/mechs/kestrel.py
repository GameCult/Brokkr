"""KESTREL: the operator's concept sheet 29 (images/29.webp), a 9.8 m recon and strike walker, assembled from its
components on its skeleton. kestrel_parts.py builds each component to its inset (detail) and to the front, rear, side
and hero views (orientation and exposure); this file lays the biped on the solved skeleton and seats them.
The joints, as the sheet draws them: canted side-bearing hips (the feet stand 0.7 m wider than the hips), disc-capped
pin knees, a two-axis ankle, drum shoulders (one pitch bearing, no abduction), a waist ring on a thin spine.
MECH_STAGE=1 stops at the bare skeleton."""
import math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import skeleton
import kestrel_parts as KP
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
F, T = M.frame_at, Matrix.Translation
STAGE = int(os.environ.get("MECH_STAGE", "3"))
SK = skeleton.solve("kestrel")
CROSS = 0.3
CFG = dict(pelvis=dict(ring_r=0.36, top_r=0.3, depth=0.9), hip_h=0.22, links=[(0, 0.5, 0.55), (0, 0.42, 0.5)], pin_r=0.1, bore=0.08, foot=(0.5, 0.7, 0.8), foot_part="trident",
           knee="none", ankle="cross", ankle_drive="none", cross_drop=CROSS, waist_h=0.12, twist=0,
           chassis=dict(width=1.8, depth=0.8, top_r=0.2, side_r=0.35), arms="drum",
           arm=dict(pin_r=0.08, width=0.4, depth=0.45, fore={"L": 1.3, "R": 0.7}, face_r=0.2),
           aims={"L": (None, None, (-0.25, 0.2, -1)), "R": (None, None, (0.25, 1, -0.7))}, guns={})
M.lay(SK, CFG, hull_top=8.31, depth={"L": (0.95, -0.2), "R": (0.7, -0.45)}, elbow_y={"L": 0.15, "R": -0.25}, splay=0.0, cant=skeleton.cant(SK))
CFG["foot"] = (CFG["foot"][0], CFG["foot"][1], CFG["foot"][2] - CROSS)
print("CFG", {k: v for k, v in CFG.items() if k in ("pelvis", "links", "chassis", "arm", "hip_cant")})
body = M.biped(CFG)
pel, legs, core, arms = body["pelvis"], body["legs"], body["core"], body["arms"]
CH = CFG["chassis"]["height"]
MIR = Matrix.Diagonal((-1.0, 1.0, 1.0, 1.0))


def put(name, fn, host, to_host, lines=None, **kw):
    """Build one component on its host, put its cut shells to rest, and add its edges to the figure's flow lines:
    `lines` maps a line of the component (Build.lines, set by the function) to a flow line of the figure."""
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
    # the leg's two long lines, hip to ankle: the plates' width and the stand-off of their faces, carried through the knee
    W, FACE = (0.8, 0.62, 0.42), (0.46, 0.52, 0.36)
    # --- torso: the hull on the torso frame, the cooling units on its roof and down its back, a shoulder assembly a side ---
    put("Hull", KP.hull, core, None, lines={"ridge": "ridge", "chine": "chine"})
    put("Cooling", KP.cooling, core, None)
    to_core = core.matrix_world.inverted()
    for side, arm in arms.items():
        sx, up, fore = arm["sx"], arm["upper"], arm["fore"]
        line = {"outer": "arm_l" if side == "L" else "arm_r"}
        put(f"Shoulder{side}", KP.shoulder, core, T(to_core @ up.matrix_world.translation) @ (MIR if sx > 0 else Matrix.Identity(4)), lines=line, drum=CFG["arm"]["drum"] + 0.42)
        put(f"UpperArm{side}", KP.upper_arm, up, M.seat(up, outboard=-1, side=sx), lines=line, length=CFG["arm"]["upper"])
        if side == "L":
            put("Manipulator", KP.manipulator, fore, M.seat(fore, outboard=-1, side=sx), lines=line, fore=CFG["arm"]["fore"]["L"])
        else:
            put("WeaponArm", KP.weapon_arm, fore, M.seat_along(fore), lines=line)
    # --- pelvis and legs --------------------------------------------------------------------------------------------------
    put("PelvisDress", KP.pelvis, pel, None, span=CFG["pelvis"]["span"], drum=CFG["hip_h"] + 0.04)
    (L1, _, _), (L2, _, _) = CFG["links"]
    for side, leg in legs.items():
        sx = -1 if side == "L" else 1
        thigh, shin = leg["links"]
        line = {"outer": "leg_l_outer", "inner": "leg_l_front"} if side == "L" else {"outer": "leg_r_front"}
        put(f"Thigh{side}", KP.thigh, thigh, M.seat(thigh, outboard=-1, side=sx), lines=line, length=L1, width=W[:2], front=FACE[:2])
        put(f"Knee{side}", KP.knee, shin, M.seat(shin, outboard=-1, side=sx), lines=line, cap=(W[1], 0.86), front=FACE[1])
        put(f"LowerLeg{side}", KP.lower_leg, shin, M.seat(shin, outboard=-1, side=sx), lines=line, length=L2, width=W[1:], front=FACE[1:])
        put(f"Foot{side}", KP.foot, leg["foot"], M.seat(leg["foot"], (0, 0, -CROSS), outboard=-1, side=sx), lines=line, drop=SK["joints"]["ankle"][1])

M.wake()
lo, _ = M.bounds()
pel.location.z -= lo.z
M.update()
M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal"})
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "DEPTH", round(hi.y - lo.y, 2))
M.report_skeleton("kestrel", body)
M.field_views("kestrel", t0, hero=(24.0, 3.0), rear=(180.0, 2.0), turns=(90,), samples=64, hero_size=(1600, 2400), joints=M.joint_points(body),
              hero_cam=dict(lens=30.0, eye=2.4, margin=0.8), rear_cam=dict(lens=70.0, eye=3.0, margin=0.8))
