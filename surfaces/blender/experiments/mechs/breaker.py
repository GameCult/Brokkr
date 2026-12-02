"""BREAKER, round 4: the operator's concept sheet (images/24.webp) rebuilt massing first, not traced.
Order of work: proportion and silhouette (closed armor masses on a skeleton whose pelvis sits between the legs),
then attachment (every limb on a visible joint), then plate layering (applique plates clad over the masses).
MECH_STAGE=1 stops after the masses, 2 after the joints; 3 (default) clads.
Joint designs: side-bearing hips with actuator housings, twin-ram knees, ram ankles, a slew shoulder with a
ram-driven abduction hinge under the shoulder box, ram elbows between cheek plates, a slew waist inside the skirt."""
import math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
F, T = M.frame_at, Matrix.Translation
STAGE = int(os.environ.get("MECH_STAGE", "3"))
UP, DOWN, FRONT = (0, 0, 1), (0, 0, -1), (0, 1, 0)

LINKS = [(1.6, 0.75, 0.8), (1.8, 0.75, 0.74)]
FOOT = (1.6, 2.2, 0.8)
CFG = dict(pelvis=dict(span=1.9, ring_r=0.5, top_r=0.6, depth=1.2, height=0.9), hip_h=0.2, links=LINKS, pin_r=0.11, bore=0.11, foot=FOOT, knee="twin", ankle_drive="ram",
           leg_aims={"L": ((0, 0.42, -1), (0, -0.38, -1)), "R": ((0, -0.04, -1), (0, -0.12, -1))},
           waist_h=0.12, twist=-6, chassis=dict(width=3.2, depth=1.7, height=1.75, top_r=0.2, side_r=0.42, shoulder=0.72),
           arm=dict(pin_r=0.1, yoke=(0.62, 0.55), twist_r=0.26, upper=1.05, elbow=(0.45, 0.46), fore=0.7), elbow="geared",
           aims={"L": ((0, 1, 0.1), (-0.3, 0.1, -1), (0.0, 1, -0.3)), "R": ((0, 1, 0.25), (0.34, 0.25, -1), (0.12, 1, -0.3))},
           guns={"L": (0.22, 2.4), "R": (0.24, 2.8)})
body = M.biped(CFG)
pel, legs, core, arms = body["pelvis"], body["legs"], body["core"], body["arms"]
A = dict(thickness=0.08, chamfer=0.03, standoff=0.0, bolt_r=0.02)
clads = []          # (plates, face, seed, cell): stage 3 work, queued while the masses are set


def want(pl, face, seed, cell=0.5, **kw):
    clads.append((pl, face, seed, cell, kw))


# --- torso: a hull set down over the waist, a prow, a chin, a glacis, a hood ------------------------------------------
tp = M.Plates("Torso", core, **A)
hull = tp.block(F((0, -0.05, 0.0), UP, FRONT), (3.3, 2.0), 1.83, corner=0.14, top=(0.95, 0.88), shift=(0, -0.05))
prow = tp.block(F((0, 0.9, 0.98), FRONT, UP), (3.0, 1.0), 0.55, corner=(0.22, 0.22, 0.0, 0.0), top=(0.8, 0.72))
chin = tp.block(F((0, 0.8, 0.5), (0, 0.8, -0.6), UP), (2.2, 0.95), 0.6, corner=0.1, top=(0.62, 0.6))
skirt = tp.block(F((0, 0.25, 0.06), DOWN, FRONT), (2.5, 1.4), 0.6, corner=0.2, top=(0.72, 0.78), shift=(0, 0.1))
glacis = tp.block(F((0, 0.66, 1.57), (0, 0.7, 1), UP), (2.6, 0.95), 0.28, corner=(0, 0, 0.12, 0.12), top=(0.86, 0.8))
hood = tp.block(F((0, 0.3, 1.75), UP, FRONT), (1.35, 1.2), 0.55, corner=0.12, top=(0.8, 0.7), shift=(0, -0.1))
banks, collars = [], []
for s in (-1, 1):
    collars.append(tp.block(F((s * 1.5, 0, 1.26), (s, 0, 0), UP), (1.2, 1.1), 0.1, corner=0.16, top=(0.8, 0.8)))
    banks.append(tp.block(F((s * 0.92, -0.98, 1.02), (0, -1, 0), UP), (1.15, 1.5), 0.5, corner=0.1, top=(0.9, 0.93)))
    tp.block(F((s * 1.12, -0.25, 1.81), UP, FRONT), (0.8, 1.1), 0.24, corner=0.08, top=(0.85, 0.85))
    tp.block(F((s * 1.62, 0.2, 0.5), (s, 0.1, -0.15), UP), (1.2, 0.8), 0.16, corner=0.12, top=(0.85, 0.8))                    # flank under the shoulder
    want(tp, collars[-1]["+x" if s > 0 else "-x"], 40 + s, 0.4)
for k, (face, cell) in enumerate(((hull["+x"], 0.6), (hull["-x"], 0.6), (hull["top"], 0.6), (prow["top"], 0.5), (prow["+y"], 0.5), (chin["top"], 0.45), (chin["-y"], 0.45), (glacis["top"], 0.5),
                                  (hood["top"], 0.4), (hood["+x"], 0.4), (hood["-x"], 0.4), (skirt["+y"], 0.5), (skirt["+x"], 0.5), (skirt["-x"], 0.5), (skirt["-y"], 0.5))):
    want(tp, face, k, cell)
for k, bank in enumerate(banks):
    sink = M.seat_loose(M.place("heatsink", f"Radiator{k}", mat="machine", width=0.9, height=1.24, depth=0.2, fins=20), "back", core, bank["top"][0])
    for f in ("+x", "-x"):
        want(tp, bank[f], 60 + k, 0.45)
tp.plate(hood["+y"][0] @ T((0, 0.1, 0.05)), (0.9, 0.1), thickness=0.07, posts=False, bolts=False)                              # brow over the slit
tp.plate(hood["+y"][0] @ T((0, -0.14, 0.05)), (0.9, 0.12), thickness=0.07, posts=False, bolts=False)                           # sill under it
M.Geo().box(hood["+y"][0] @ T((0, -0.02, 0.0)), (0.86, 0.16, 0.06)).to_object("Cockpit.glass", "glass", core)
for s in (-1, 1):                                                                                                               # chest lamps in framed ports on the prow
    port = prow["top"][0] @ T((s * 0.88, 0.08, 0.0))
    tp.block(port, (0.5, 0.46), 0.1, corner=0.06, top=(0.88, 0.88))
    lamp = M.seat_loose(M.place("sensor", f"ChestLamp{s}", mat="machine", r=0.11), "mount", core, port @ T((0, 0, 0.1)))
    M.Geo().cylinder(T((0, 0, 0.11)), 0.09, 0.05, 24).to_object(f"ChestLamp{s}.glass", "lamp", lamp)
spine = M.Geo()
for s in (-1, 1):
    spine.truss((0.2 * s, -1.0, 0.2), (0.2 * s, -1.0, 1.7), (0, -1, 0), 0.24, 6, 0.06, 0.02)
spine.beam((-0.26, -1.26, 1.7), (0.26, -1.26, 1.7), "C", 0.08, 0.12, 0.016, (0, -1, 0))
spine.to_object("Core.spine", "frame", core)
M.seat_loose(M.place("tank", "SpineTank", kit="mechanical", mat="machine", radius=0.15, length=1.4), "saddle", core, F((0, -1.02, 0.9), (0, -1, 0), UP))

# --- pelvis: a hull between the legs, skirts front and rear, tassets over the hip drives ---------------------------------
hp = M.Plates("Hips", pel, **A)
crotch = hp.block(F((0, 0, -0.9), UP, FRONT), (1.8, 1.5), 1.3, corner=0.14, top=(1.0, 0.9))
front = hp.block(F((0, 0.68, 0.02), (0, 1, -0.18), UP), (1.6, 1.35), 0.3, corner=(0.3, 0.3, 0.06, 0.06), top=(0.8, 0.86))
rear = hp.block(F((0, -0.7, -0.1), (0, -1, -0.1), UP), (1.5, 1.0), 0.22, corner=(0.2, 0.2, 0.05, 0.05), top=(0.85, 0.85))
want(hp, front["top"], 1, 0.45)
want(hp, rear["top"], 2, 0.45)
for s in (-1, 1):
    tasset = hp.block(F((s * 1.56, 0.86, 0.12), (0.35 * s, 1, -0.12), UP), (1.2, 1.05), 0.2, corner=(0.2, 0.2, 0.06, 0.06), top=(0.85, 0.85))
    want(hp, tasset["top"], 5 + s, 0.4)
    seat = hp.block(F((s * 1.56, -0.84, 0.1), (0.3 * s, -1, -0.1), UP), (1.2, 1.15), 0.2, corner=(0.2, 0.2, 0.06, 0.06), top=(0.85, 0.85))      # rear guard over the hip drum
    want(hp, seat["top"], 15 + s, 0.4)
M.waist_drives(body["waist"], pel, CFG["pelvis"]["top_r"])

# --- arms: a shoulder box on the yoke, the upper arm hanging out of it, elbow cheeks, a forearm housing -----------------
arm_plates = []
for side, arm in arms.items():
    sx, yk, up, ey, cannon = arm["sx"], arm["yoke"], arm["upper"], arm["elbow"], arm["cannon"]
    r, length = CFG["guns"][side]
    lu = M.local_dir(yk, UP)
    sp = M.Plates(f"Pauldron{side}", yk, **A)
    box = sp.block(F(Vector((0, 0, 0.3)) + 0.08 * lu, (0, 0, 1), lu), (1.45, 1.3), 1.1, corner=0.14, top=(0.9, 0.86))
    cap = sp.block(box["+y"][0], (1.05, 0.95), 0.2, corner=0.1, top=(0.85, 0.85))
    front = max(("+x", "-x"), key=lambda f: (yk.matrix_world.to_3x3() @ box[f][0].col[2].xyz).y)
    for k, f in enumerate(("top", "+x", "-x", "+y")):
        want(sp, cap["top"] if f == "+y" else box[f], k, 0.55)
    M.stencil_text(f"Mark.shoulder{side}", yk, box[front][0] @ T((0, 0.1, 0.12)), "03", 0.42)
    ap = M.Plates(f"UpperArmBox{side}", up, **A)
    ub = ap.block(F((0, 0, 0.3), (0, 0, 1), FRONT), (0.9, 0.9), 0.62, corner=0.1, top=(0.9, 0.9))
    for k, f in enumerate(("+x", "-x", "+y", "-y")):
        want(ap, ub[f], k, 0.4)
    ep = M.Plates(f"ElbowCheeks{side}", ey, thickness=0.06, chamfer=0.02, standoff=0.05, bolt_r=0.016)
    for s in (-1, 1):
        ep.plate(F((s * 0.42, 0.02, 0.4), (s, 0, 0), (0, 0, -1)), (0.62, 0.78), corner=(0.18, 0.18, 0.06, 0.06), posts=True)
    M.gaiter(f"ElbowGaiter{side}", arm["twist"], (0, 0, 0.1), (0, 0, 0.42), 0.3, 4)
    fp = M.Plates(f"CannonBox{side}", cannon, **A)
    q = 5.2 * r
    fb = fp.block(F((0, 0, -0.42), (0, 0, 1), FRONT), (q, q), 0.42 + 0.5 * length, corner=0.14, top=(0.84, 0.84))
    fp.block(F((0, 0, 0.5 * length), (0, 0, 1), FRONT), (0.6 * q, 0.6 * q), 0.14 * length, corner=0.08, top=(0.85, 0.85))
    for k, f in enumerate(("+x", "-x", "+y", "-y")):
        want(fp, fb[f], k, 0.5)
    arm_plates += [sp, ap, ep, fp]

# --- legs: a hip cover and drives, thigh and shin housings open to the rear, a knee cap, a layered splayed foot --------
leg_plates = []
for side, leg in legs.items():
    sx = -1 if side == "L" else 1
    o = -sx                                                     # the outer side, in the leg parts' own x
    thigh, shin = leg["links"]
    (L, w, d), (L2, w2, d2) = LINKS
    M.hip_bearing(f"Leg{side}", pel, thigh, sx, CFG["pelvis"]["ring_r"], proud=0.46)
    for k, s in enumerate(("hub_l", "hub_r")):
        M.seat_on(M.place("bearing", f"Knee{side}{k}", mat="machine", r=0.44, t=0.3, bolts=10), "mount", thigh, s)
    lp = M.Plates(f"ThighBox{side}", thigh, **A)
    tb = lp.block(F((0, 0.3, 0.42), (0, 0, 1), FRONT), (1.6, 1.15), 1.0, corner=0.14, top=(0.9, 0.9))
    guard = lp.block(F((0, 0.74, 0.12), (0, 1, -0.22), (0, 0, -1)), (1.45, 0.85), 0.2, corner=(0.08, 0.08, 0.2, 0.2), top=(0.85, 0.85))
    for k, f in enumerate(("+y", "+x", "-x")):
        want(lp, tb[f], k, 0.45)
    want(lp, guard["top"], 9, 0.4)
    sp = M.Plates(f"ShinBox{side}", shin, **A)
    sb = sp.block(F((0, 0.3, 0.32), (0, 0, 1), FRONT), (1.7, 1.25), 1.32, corner=0.16, top=(1.1, 1.08))
    cap = sp.block(F((0, 0.56, 0.0), (0, 1, -0.1), (0, 0, -1)), (1.0, 0.8), 0.28, corner=0.18, top=(0.8, 0.8))
    ank = sp.block(F((0, 0.9, 1.6), (0, 1, 0.4), (0, 0, -1)), (1.5, 0.5), 0.18, corner=(0, 0, 0.12, 0.12), top=(0.9, 0.8))
    for k, f in enumerate(("+y", "+x", "-x")):
        want(sp, sb[f], k, 0.45)
    want(sp, cap["top"], 8, 0.4)
    ft, faces = M.foot_blocks(f"FootBox{side}", leg["foot"], FOOT, **A)
    want(ft, faces[0], 0, 0.4)
    for k, face in enumerate(faces[1:]):
        want(ft, face, 10 + k, 0.4, over=0.5)
    leg_plates += [lp, sp, ft]

if STAGE >= 3:
    for pl, face, seed, cell, kw in clads:
        pl.clad(face, seed, cell, **kw)
for pl in [tp, hp] + arm_plates + leg_plates:
    pl.finish()
M.stencil_text("Mark.glacis", core, glacis["top"][0] @ T((0.6, 0.0, 0.12)), "03", 0.3)

lo, _ = M.bounds()
pel.location.z -= lo.z
M.update()
M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal"})
if STAGE >= 2:
    for side, leg in legs.items():
        thigh, shin = leg["links"]
        M.hose_bundle(f"KneeHose{side}", M.sockets(thigh)["back_b"], M.sockets(shin)["back_a"], 3, 0.028)
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "RAMS", {k: len(v["rams"]) for k, v in legs.items()})
L = legs["L"]
M.field_views("breaker", t0, hero=(30.0, 3.0), rear=(180.0, 6.0), turns=(90,), samples=64, hero_size=(1600, 1920), closeups=(
    ("hip", L["links"][0], (0, 0, 0), 1.3, 78, 4), ("knee", L["links"][0], (0, 0, LINKS[0][0]), 1.2, 60, 2), ("lowerleg", legs["R"]["links"][1], (0, 0, 0.6), 1.5, 178, 4),
    ("foot", L["foot"], (0, 0.3, 0.4), 1.5, 40, 12), ("elbow", arms["L"]["elbow"], (0, 0, 0.45), 1.2, 100, 4), ("waist", body["waist"], (0, 0, 0), 1.3, 160, -4)))
