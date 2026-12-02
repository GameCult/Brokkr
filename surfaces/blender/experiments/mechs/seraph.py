"""SERAPH, round 5: the operator's concept sheet (images/30.webp) laid on its proportion skeleton.
Organic armor as faceted shields (mechlib.Shields): flat faces, crisp edges, a bevelled rim, each standing off the
frame on struts and lapping its neighbour; the frame (kit girders, dark inner hulls, rams, hoses) shows in the gaps.
Nothing is a subdivided pod. Joints: hips, a large slew bearing under a hood shield; knees, a yoke and clevis;
ankles, a two-axis cross driven by twin rams down the open calf; elbows, a ribbed sleeve and a barrel hinge."""
import math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import skeleton
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
F, T = M.frame_at, Matrix.Translation
UP, DOWN, FRONT, BACK = (0, 0, 1), (0, 0, -1), (0, 1, 0), (0, -1, 0)
P = "khaki"
SK = skeleton.solve("seraph")
CROSS = 0.36
CFG = dict(pelvis=dict(span=1.4, ring_r=0.5, top_r=0.55, depth=1.1, height=1.5), hip_h=0.2, links=[(2.2, 0.8, 0.85), (2.4, 0.8, 0.8)], pin_r=0.12, bore=0.11, foot=(1.5, 2.2, 0.8), foot_part="trident",
           knee="none", ankle="cross", ankle_drive="none", cross_drop=CROSS, elbow="none", waist_h=0.14, twist=-6,
           chassis=dict(width=3.0, depth=1.5, height=3.0, top_r=0.24, side_r=0.45, shoulder=0.66),
           arm=dict(pin_r=0.11, yoke=(0.6, 0.6), twist_r=0.3, upper=1.5, elbow=(0.5, 0.5), fore=1.0),
           aims={"L": ((0, 1, 0.05), None, (-0.05, 0.4, -1)), "R": ((0, 1, 0.25), None, (0.1, 1, -0.6))},
           guns={"L": (0.26, 1.5), "R": (0.32, 3.4)})
M.lay(SK, CFG, hull_top=9.25, depth={"L": (0.55, -0.1), "R": (0.15, -0.25)}, elbow_y={"L": 0.1, "R": 0.45}, splay=0.6)
CFG["foot"] = (CFG["foot"][0], CFG["foot"][1], CFG["foot"][2] - CROSS)
FOOT, LINKS = CFG["foot"], CFG["links"]
body = M.biped(CFG)
pel, legs, core, arms = body["pelvis"], body["legs"], body["core"], body["arms"]
shields = []
DARK = dict(mat="gunmetal", thickness=0.05, chamfer=0.03, standoff=0.0, bolt_r=0.02)


def sh(name, host, **kw):
    s = M.Shields(name, host, mat=P, **kw)
    shields.append(s)
    return s


KITE = [(0, 0.42), (0.1, 0.72), (0.55, 1.0), (0.9, 0.86), (1, 0.58)]          # pointed at the -y end, broad shoulders
TOMB = [(0, 0.7), (0.08, 0.95), (0.6, 1.0), (0.92, 0.9), (1, 0.66)]
LOZ = [(0, 0.5), (0.14, 0.9), (0.5, 1.0), (0.86, 0.9), (1, 0.5)]
rows = lambda shape, w: [(v, k * w) for v, k in shape]

# --- torso: a dark inner hull; a plastron, pectorals, flanks, abdomen lames and a gorget over it; cooling banks behind --
CH = CFG["chassis"]["height"]
inner = M.Plates("Core.hull", core, **DARK)
inner.block(F((0, 0, 0.9), UP, FRONT), (2.7, 1.5), CH - 1.0, corner=0.3, top=(0.85, 0.85))
inner.block(F((0, 0, 0.0), UP, FRONT), (1.5, 1.2), 1.0, corner=0.25, top=(1.25, 1.1))
inner.finish()
ts = sh("Torso", core, t=0.09, crown=0.07, standoff=0.14)
ts.plate(F((0, 0.98, 0.62 * CH), (0, 1, 0.22), UP), 1.7, rows(KITE, 1.05), bend=3.2, ridge=0.1)                                   # plastron
for s in (-1, 1):
    ts.plate(F((s * 1.22, 0.74, 0.66 * CH), (0.7 * s, 1, 0.25), UP), 1.55, rows(TOMB, 0.62), bend=1.6)                           # pectoral
    ts.plate(F((s * 1.5, -0.05, 0.6 * CH), (s, 0, 0.1), UP), 1.7, rows(LOZ, 0.6), bend=1.4)                                      # flank
    ts.plate(F((s * 0.75, 0.3, CH - 0.08), (0.2 * s, 0.3, 1), FRONT), 1.2, rows(TOMB, 0.5), bend=2.0)                            # shoulder deck
    ts.plate(F((s * 0.8, 0.68, 0.3 * CH), (0.6 * s, 1, -0.1), UP), 0.9, rows(LOZ, 0.36), bend=0.9)                               # rib guard
for k in range(3):                                                                                                               # abdomen lames, each lapping the next
    ts.plate(F((0, 0.84 - 0.08 * k, 0.34 * CH - 0.38 * k), (0, 1, -0.12), UP), 0.52, rows(TOMB, 0.62 - 0.06 * k), bend=1.1, standoff=0.06)
ts.plate(F((0, 0.72, CH - 0.02), (0, 1, 0.9), UP), 0.7, rows(TOMB, 0.8), bend=1.6, ridge=0.06)                                   # gorget
bp = M.Plates("Back", core, mat=P, thickness=0.08, chamfer=0.03, standoff=0.0, bolt_r=0.02)
for k, s in enumerate((-1, 1)):
    bank = bp.block(F((s * 0.85, -0.82, 0.74 * CH), BACK, UP), (1.25, 2.6), 0.6, corner=0.16, top=(0.86, 0.92))
    M.seat_loose(M.place("heatsink", f"CoolingBank{k}", mat="machine", width=0.84, height=2.0, depth=0.24, fins=18), "back", core, bank["top"][0])
    for f in ("+x", "-x"):
        bp.clad(bank[f], k, 0.6)
bp.finish()
spine = M.Geo()
for s in (-1, 1):
    spine.truss((0.16 * s, -0.9, 0.1), (0.16 * s, -0.9, CH - 0.2), BACK, 0.22, 8, 0.06, 0.02)
spine.to_object("Core.spine", "frame", core)

# --- head: a neck slew, a nod hinge, a faceted helm with a visor ---------------------------------------------------------
neck = M.attach(M.place("slew_ring", "Neck", mat="machine", r=0.24, height=0.08, bolts=12, teeth=40), "base", core, "top", 12)
nod = M.attach(M.place("yoke", "NeckYoke", ring_r=0.24, drop=0.3, width=0.36, depth=0.3, pin_r=0.05), "base", neck, "top")
skull = M.attach(M.place("link", "Skull", length=0.4, width=0.36, depth=0.3, pin_r=0.05), "tongue", nod, "clevis", 8)
hm = M.Plates("Helm", skull, mat=P, thickness=0.06, chamfer=0.05, standoff=0.0, bolt_r=0.015)
helm = hm.block(F((0, 0.02, -0.3), UP, FRONT), (1.0, 1.15), 0.62, corner=0.26, top=(0.72, 0.7), shift=(0, -0.08), chamfer=0.1)
hm.block(F((0, 0.5, -0.02), (0, 1, 0.45), UP), (0.86, 0.3), 0.12, corner=(0.0, 0.0, 0.1, 0.1), top=(0.8, 0.7))                    # brow
hm.finish()
M.Geo().box(T((0, 0.55, -0.2)), (0.6, 0.1, 0.1)).to_object("Visor", "glow", skull)
M.Geo().box(T((0, 0.5, -0.2)), (0.76, 0.14, 0.24)).to_object("Visor.frame", "gunmetal", skull)

# --- pelvis: a dark hull between the legs, a codpiece and a seat shield, a hood over each hip bearing ---------------------
leg_x = 0.5 * CFG["pelvis"]["span"] + CFG["hip_h"] + 0.5 * LINKS[0][1]
ph = M.Plates("Pelvis.hull", pel, **DARK)
ph.block(F((0, 0, -1.25), UP, FRONT), (0.8, 1.1), 1.9, corner=0.2, top=(1.5, 1.1))
ph.finish()
ps = sh("Hips", pel, t=0.09, crown=0.07, standoff=0.1)
ps.plate(F((0, 0.72, -0.3), (0, 1, -0.2), UP), 1.7, rows(KITE, 0.62), bend=1.6, ridge=0.08)                                       # codpiece
ps.plate(F((0, -0.7, -0.2), (0, -1, -0.15), UP), 1.4, rows(KITE, 0.6), bend=1.6)
for s in (-1, 1):
    ps.plate(F((s * (leg_x + 0.25), 0.0, 0.62), (0.45 * s, 0, 1), FRONT), 1.7, rows(LOZ, 0.7), bend=1.0, ridge=0.05)              # hood over the bearing
    ps.plate(F((s * (leg_x - 0.15), 0.86, 0.2), (0.3 * s, 1, 0.2), UP), 1.0, rows(TOMB, 0.5), bend=1.2)                           # tasset

# --- arms: pauldron shields over the shoulder hinge, upper-arm shields, a sleeve hinge, a vambrace of four on the weapon ---
for side, arm in arms.items():
    sx, yk, up, ey, cannon = arm["sx"], arm["yoke"], arm["upper"], arm["elbow"], arm["cannon"]
    lu, lf, out = M.local_dir(yk, UP), M.local_dir(yk, FRONT), Vector((0, 0, 1))
    c = Vector((0, 0, 0.75))
    pd = sh(f"Pauldron{side}", yk, t=0.1, crown=0.08, standoff=0.2)
    pd.plate(F(c + 0.95 * lu + 0.35 * out, lu + 0.55 * out, lf), 2.3, rows(LOZ, 1.3), bend=1.25, ridge=0.1)                       # the cap, wrapped over the top
    pd.plate(F(c + 1.05 * lf + 0.05 * lu + 0.1 * out, lf + 0.2 * out, lu), 1.7, rows(KITE, 0.95), bend=2.0)                       # front
    pd.plate(F(c - 1.05 * lf + 0.05 * lu + 0.1 * out, -lf + 0.2 * out, lu), 1.7, rows(KITE, 0.95), bend=2.0)                      # rear
    pd.plate(F(c - 0.3 * lu + 1.0 * out, out - 0.1 * lu, lu), 1.5, rows(KITE, 0.9), bend=1.4, ridge=0.06)                         # outer lame
    U = CFG["arm"]["upper"]
    ua = sh(f"UpperArm{side}", up, t=0.08, crown=0.06, standoff=0.12)
    world = up.matrix_world.to_3x3().inverted()
    for d in (Vector((sx, 0, 0)), Vector((0, 1, 0)), Vector((0, -1, 0))):
        n = (world @ d).normalized()
        n.z = 0
        ua.plate(F(n * 0.52 + Vector((0, 0, 0.3 + 0.5 * U)), n, (0, 0, -1)), U - 0.1, rows(TOMB, 0.4), bend=0.6)
    M.sleeve_hinge(f"Elbow{side}", ey, 0.2, sleeve=(0.64, 0.64))
    r, length = CFG["guns"][side]
    q = 3.4 * r
    vi = M.Plates(f"Vambrace{side}.hull", cannon, **DARK)
    vi.block(F((0, 0, -0.7), (0, 0, 1), FRONT), (1.5 * q, 1.5 * q), 0.7 + 0.4 * length, corner=0.3 * q, top=(0.9, 0.9))
    vi.finish()
    vb = sh(f"Vambrace{side}", cannon, t=0.08, crown=0.06, standoff=0.1)
    for a in range(4):
        n = Vector((math.cos(a * math.pi / 2 + math.pi / 4), math.sin(a * math.pi / 2 + math.pi / 4), 0))
        vb.plate(F(n * 0.98 * q + Vector((0, 0, 0.2 * length - 0.3)), n, (0, 0, -1)), 0.9 + 0.42 * length, rows(TOMB if a % 2 else KITE, 0.72 * q), bend=1.1 * q)
    if side == "R":
        M.seat_loose(M.place("rack", "ShoulderBattery", mat="machine", width=0.9, height=0.7, depth=0.6, cols=3), "seat", yk, F(c + 0.1 * lu + 0.75 * lf - 0.2 * out, lf, lu))

# --- legs: the hip bearing, cuisse shields round the thigh's front, a clevis knee, greave shields, the calf open on rams ---
for side, leg in legs.items():
    sx = -1 if side == "L" else 1
    o = -sx
    thigh, shin = leg["links"]
    (L, w, d), (L2, w2, d2) = LINKS
    M.slew_bearing(f"Leg{side}.HipBearing", thigh, M.local_sockets(thigh)["hip_r" if sx < 0 else "hip_l"], 0.66, 0.3)
    M.clevis_knee(f"Leg{side}.Knee", thigh, 0.42, cheek=0.12, strap=1.0)
    cs = sh(f"Cuisse{side}", thigh, t=0.1, crown=0.08, standoff=0.16)
    cs.plate(F((0, 0.74, 0.5 * L + 0.05), (0, 1, 0), (0, 0, -1)), L + 0.5, rows(KITE, 0.86), bend=1.0, ridge=0.1)
    for s in (-1, 1):
        cs.plate(F((s * 0.78, 0.0, 0.58 * L + 0.1), (s, 0.15, 0), (0, 0, -1)), L - 0.5, rows(KITE, 0.66), bend=1.0)
    cs.plate(F((0, -0.62, 0.62 * L), (0, -1, 0), (0, 0, -1)), 0.9, rows(LOZ, 0.42), bend=0.8, standoff=0.08)
    gs = sh(f"Greave{side}", shin, t=0.1, crown=0.08, standoff=0.16)
    gs.plate(F((0, 0.72, 0.5 * L2 + 0.1), (0, 1, 0), (0, 0, 1)), L2 + 0.1, rows(KITE, 0.84), bend=1.0, ridge=0.1)
    for s in (-1, 1):
        gs.plate(F((s * 0.76, -0.1, 0.52 * L2), (s, -0.2, 0), (0, 0, 1)), L2 - 0.5, rows(KITE, 0.66), bend=1.0)
    gs.plate(F((0, 0.84, 0.05), (0, 1, -0.1), (0, 0, -1)), 0.9, rows(LOZ, 0.5), bend=0.7, ridge=0.08, standoff=0.2)                # knee cap
    ft, faces = M.foot_blocks(f"FootBox{side}", leg["foot"], FOOT, toes=((-0.46, -16, 0.0), (0.0, 0, 0.16), (0.46, 16, 0.0)), mat=P, thickness=0.07, chamfer=0.035, standoff=0.0, bolt_r=0.018)
    for k, face in enumerate(faces):
        ft.clad(face, k, 0.5, over=0.5)
    ft.finish()
    leg["rams"] = M.recessed_rams(f"Leg{side}", shin, leg["foot"], 0.11, 0.2, 0.5, (0.42, 0.08))

for s in shields:
    s.finish()
M.stencil_text("Mark.breast", core, F((0.45, 1.13, 0.68 * CH), (0, 1, 0.22), UP), "03", 0.3)

lo, _ = M.bounds()
pel.location.z -= lo.z
M.update()
M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal"})
for side, leg in legs.items():
    thigh, shin = leg["links"]
    M.hose_bundle(f"KneeHose{side}", M.sockets(thigh)["back_b"], M.sockets(shin)["back_a"], 4, 0.035)
for k, s in enumerate((-1, 1)):
    M.hose(f"WaistHose{k}", pel.matrix_world @ Vector((0.35 * s, -0.55, 0.6)), (0, -1, 0.4), core.matrix_world @ Vector((0.35 * s, -0.7, 0.6)), (0, 1, -0.3), 0.05, sag=0.0)
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "RAMS", {k: len(v["rams"]) for k, v in legs.items()})
M.report_skeleton("seraph", body)
Lg = legs["L"]
M.field_views("seraph", t0, hero=(18.0, 3.0), rear=(180.0, 2.0), turns=(90,), samples=64, hero_size=(1600, 1920), joints=M.joint_points(body),
              hero_cam=dict(lens=30.0, eye=1.4, margin=0.7), rear_cam=dict(lens=70.0, eye=2.0, margin=0.76), closeups=(
    ("hip", Lg["links"][0], (0.6, 0, 0.1), 1.7, 128, 0), ("knee", Lg["links"][0], (0, 0, LINKS[0][0]), 1.6, 62, 2), ("lowerleg", legs["R"]["links"][1], (0, -0.3, 1.4), 1.9, 172, 4),
    ("foot", Lg["foot"], (0, 0.3, 0.2), 1.9, 40, 12), ("elbow", arms["L"]["elbow"], (0, 0, 0.4), 1.5, 70, 0)))
