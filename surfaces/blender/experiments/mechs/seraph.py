"""SERAPH, round 7: the operator's concept sheet (images/30.webp) assembled from its components on its skeleton.
Each component is built to its inset or region of the sheet in seraph_parts.py and checked alone by part_bench.py
(compare.py's components sheet sets each beside its crop); this file lays the biped on the solved skeleton and seats
the components on it. What is not a matched component is said so where it is built."""
import math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import skeleton
import seraph_parts as SP
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
F, T = M.frame_at, Matrix.Translation
UP, DOWN, FRONT, BACK = (0, 0, 1), (0, 0, -1), (0, 1, 0), (0, -1, 0)
P = "khaki"
SK = skeleton.solve("seraph")
CROSS = 0.36
CFG = dict(pelvis=dict(span=1.4, ring_r=0.5, top_r=0.55, depth=1.1, height=1.5), hip_h=0.6, links=[(2.2, 0.8, 0.85), (2.4, 0.8, 0.8)], pin_r=0.12, bore=0.11, foot=(1.5, 2.2, 0.8), foot_part="trident",
           knee="none", hip_yaw=dict(h=0.12), ankle="cross", ankle_drive="none", cross_drop=CROSS, elbow="none", waist_h=0.14, twist=-6,
           chassis=dict(width=3.0, depth=1.5, height=3.0, top_r=0.24, side_r=0.45, shoulder=0.66),
           arm=dict(pin_r=0.11, yoke=(0.6, 0.6), twist_r=0.3, upper=1.5, elbow=(0.5, 0.5), fore=1.0),
           aims={"L": ((0, 1, 0.05), None, (-0.05, 0.4, -1)), "R": ((0, 1, 0.25), None, (0.1, 1, -0.6))},
           guns={"L": (0.26, 1.5), "R": (0.32, 3.4)})
M.lay(SK, CFG, hull_top=9.25, depth={"L": (0.55, -0.1), "R": (0.15, -0.25)}, elbow_y={"L": 0.1, "R": 0.45}, splay=0.6)
CFG["foot"] = (CFG["foot"][0], CFG["foot"][1], CFG["foot"][2] - CROSS)
FOOT, LINKS = CFG["foot"], CFG["links"]
M.cache_kits()
import feet
# each leg's load strut: the joint record's limits and compliance. Its torque links stand on the shin plates' faces: the
# upper pin over the gate in the second tier, the lower on the third tier, which rides the fork (seraph_parts.shin)
BORE_R = 0.2 * min(LINKS[1][1], LINKS[1][2])
OLEO = dict(travel=0.4, hertz=1.2, damping_ratio=0.45, drop=0.42, bore_r=BORE_R)
GLAND = LINKS[1][0] - (OLEO["travel"] + 0.9 * BORE_R + OLEO["drop"])                 # the gland along the shin (mechlib.oleo_shin)
SHIN_Z, SHIN_K = 0.5 * LINKS[1][0] + 0.12, 0.92                                      # where the shin plates' origin stands on the shin, and their scale
OLEO["link"] = dict(a=(SHIN_K * 0.86, GLAND - SHIN_K * 0.12), b=(SHIN_K * 0.68, SHIN_Z + SHIN_K * 1.15 - (GLAND + OLEO["travel"] + 0.9 * BORE_R)), size=1.5, arm=0.6, lug=0.14)
CFG.update(foot_fn=feet.seraph_caps, oleo=OLEO)
body = M.biped(CFG)
pel, legs, core, arms = body["pelvis"], body["legs"], body["core"], body["arms"]
CH = CFG["chassis"]["height"]
MIR = Matrix.Diagonal((-1.0, 1.0, 1.0, 1.0))


def put(name, fn, host, to_host, **kw):
    build = M.Build(name, host, to_host)
    fn(build, **kw)
    if build.to_host is not to_host:                # the component mirrors itself (it is drawn for one side)
        build.to_host = to_host @ build.to_host
    return build.done()


# --- torso: chest plates, the cockpit in its gorget, the cooling assemblies ----------------------------------------------
put("Chest", SP.chest, core, T((0, 0.0, CH - 1.05)))
put("Cockpit", SP.cockpit, core, T((0, 0.05, CH + 0.3)) @ Matrix.Scale(0.82, 4))
put("Cooling", SP.cooling, core, T((0, -1.0, CH - 1.0)))
sh_x, sh_z = 0.5 * CFG["chassis"]["width"] + 0.47 * CFG["chassis"]["side_r"] + CFG["arm"]["yoke"][0], CFG["chassis"]["shoulder"] * CH
for side, sx in (("L", -1), ("R", 1)):
    put(f"Pauldron{side}", SP.pauldron, core, T((sx * sh_x, 0.0, sh_z)) @ (MIR if sx > 0 else Matrix.Identity(4)))   # the cap's inboard edge stands at the shoulder's pivot
put("Battery", SP.battery, core, T((sh_x - 0.2, 1.45, sh_z + 0.05)) @ Matrix.Scale(0.7, 4))

# --- pelvis: the hip bearings on its sides, their axis across the mech, under their lames; the thigh plates stand in
# front of them (below). The dark hull and the codpiece are not matched components ---------------------------------------
leg_x = 0.5 * CFG["pelvis"]["span"] + CFG["hip_h"] + 0.5 * LINKS[0][1]
ph = M.Plates("Pelvis.hull", pel, mat="gunmetal", thickness=0.05, chamfer=0.03, standoff=0.0, bolt_r=0.02)
ph.block(F((0, 0, -1.25), UP, FRONT), (0.6, 1.1), 1.9, corner=0.2, top=(1.2, 1.1))
ph.finish()
cod = M.Shields("Codpiece", pel, mat=P, t=0.09, crown=0.07, standoff=0.1)
cod.plate(F((0, 0.78, -0.45), (0, 1, -0.2), UP), 1.7, [(0, 0.2), (0.1, 0.32), (0.55, 0.42), (0.9, 0.38), (1, 0.26)], bend=1.6, ridge=0.08)   # 0.8 m across, as the hero view has it: the hip drums show beside it
cod.plate(F((0, -0.7, -0.3), (0, -1, -0.15), UP), 1.4, [(0, 0.2), (0.1, 0.32), (0.55, 0.42), (0.9, 0.38), (1, 0.26)], bend=1.6)
cod.finish()
for side, sx in (("L", -1), ("R", 1)):
    put(f"Hip{side}", SP.hip, pel, T((sx * (0.5 * CFG["pelvis"]["span"] + 0.5 * CFG["hip_h"]), 0.0, 0.0)) @ (MIR if sx > 0 else Matrix.Identity(4)), length=CFG["hip_h"])   # the drum is the hip's slew ring dressed: 0.6 m of it between a narrow pelvis and the thigh, as the rear view has it

# --- arms: the upper arm's tiers, a sleeve hinge, the cannon on the right forearm and the emitter on the left -------------
for side, arm in arms.items():
    sx, up, ey, fore = arm["sx"], arm["upper"], arm["elbow"], arm["fore"]
    U = CFG["arm"]["upper"]
    put(f"UpperArm{side}", SP.upper_arm, up, M.seat(up, (0, 0, -0.35), scale=0.85))
    M.sleeve_hinge(f"Elbow{side}", ey, 0.2, sleeve=(0.64, 0.64))
    bpy.data.objects.remove(arm["cannon"], do_unlink=True)
    face = M.local_sockets(fore)["face"]
    world = fore.matrix_world.to_3x3()
    roll = max(range(4), key=lambda q: (world @ (face.to_3x3() @ (Matrix.Rotation(q * math.pi / 2, 3, "Z") @ Vector((0, -1, 0))))).z)
    put(f"Weapon{side}", SP.cannon if side == "R" else SP.emitter, fore, face @ Matrix.Rotation(roll * math.pi / 2, 4, "Z") @ Matrix.Rotation(math.pi / 2, 4, "X") @ T((0, -0.3, 0)))

# --- legs: thigh plate, knee assembly, shin plates, foot; twin rams down the open calf ------------------------------------
for side, leg in legs.items():
    sx = -1 if side == "L" else 1
    thigh, shin = leg["links"]
    (L, w, d), (L2, w2, d2) = LINKS
    out = M.local_dir(thigh, (sx, 0, 0)) * 0.2                                                                              # and stands outboard, its inner edge at the bearing: the drum shows between it and the codpiece
    put(f"Thigh{side}", SP.thigh, thigh, M.seat(thigh, (out.x, out.y, 0.12), outboard=-1, side=sx))   # the plate straddles the hip axis, as the hero view has it: 0.9 m of it stands above
    put(f"Knee{side}", SP.knee, thigh, M.seat(thigh, (0, 0, L), outboard=-1, side=sx), full=False)
    # the shin plates over a load strut: the sheet's plates whole, in three parts (seraph_parts.shin). What rides the fork (and the ankle skirt, on the cross) is
    # seated where the sheet has it with the strut extended, and comes up under the second tier as the strut closes.
    at = M.seat(shin, (0, 0.0, SHIN_Z), scale=SHIN_K)
    put(f"Shin{side}", SP.shin, shin, at, part="upper", gland=(SHIN_Z - GLAND) / SHIN_K)
    fork = leg["oleo"]
    put(f"ShinLow{side}", SP.shin, fork, fork.matrix_world.inverted() @ shin.matrix_world @ at, part="lower")
    put(f"AnkleSkirt{side}", SP.shin, leg["cross"], leg["cross"].matrix_world.inverted() @ shin.matrix_world @ at, part="skirt")
    foot = leg["foot"]
    leg["rams"] = M.recessed_rams(f"Leg{side}", shin, foot, 0.11, 0.2, 0.5, (0.36, 0.0))     # a short arm at the heel: the rams also span the strut's slide, and a longer arm drew the ankle's range in

lo, _ = M.bounds()
pel.location.z -= lo.z
M.update()
M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal"})
for side, leg in legs.items():
    thigh, shin = leg["links"]
    for tag, sd in (("o", 1), ("i", -1)):                    # two hoses over each end of the knee pin: on the hinge axis a skinned hose keeps its length
        M.hose_past_pin(f"KneeHose{side}{tag}", thigh, shin, sd * (-1 if side == "L" else 1), 2, 0.035)
for k, s in enumerate((-1, 1)):                               # a service loop up the back, across the waist slew: long, so the twist winds it rather than stretching it
    a, b = pel.matrix_world @ Vector((0.42 * s, -0.5, 0.25)), core.matrix_world @ Vector((0.5 * s, -0.72, 0.95))
    M.hose(f"WaistHose{k}", a, (0, -1, 0.5), b, (0, -1, -0.6), 0.05, via=[a.lerp(b, 0.5) + Vector((0.12 * s, -0.42, 0))], stiffness=0.2)
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "RAMS", {k: len(v["rams"]) for k, v in legs.items()})
M.report_skeleton("seraph", body)
M.field_views("seraph", t0, hero=(18.0, 3.0), rear=(180.0, 2.0), turns=(90,), samples=64, hero_size=(1600, 1920), joints=M.joint_points(body),
              hero_cam=dict(lens=45.0, eye=2.4, margin=0.72), rear_cam=dict(lens=70.0, eye=2.0, margin=0.76),
              masks={"hip_exposed": lambda name: name.startswith("Hip") and name.endswith((".gunmetal", ".machine")) or ".HipSlew" in name})
