"""BREAKER, round 5: the operator's concept sheet (images/24.webp) laid on its proportion skeleton.
Order of work: the skeleton (skeleton.py solves the sheet's marked joints; mechlib.lay turns them into the biped's
lengths, spans and aims; the build prints its joints against the sheet's), then massing (closed armor masses), then
a mechanism per joint class, then plate layering. MECH_STAGE=1 stops after the masses, 3 (default) clads.
Joints, each its own mechanism: hip, one large slew bearing with a cap, a hood and a tasset from the pelvis over it;
knee, a yoke and clevis with tombstone cheeks and trunnion caps; lower leg, twin rams to the heel in a recess between
the shin's cheeks; elbow, a ribbed sleeve and a barrel hinge under a cowl; waist and shoulders, toothed slew rings."""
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
STAGE = int(os.environ.get("MECH_STAGE", "3"))
UP, DOWN, FRONT = (0, 0, 1), (0, 0, -1), (0, 1, 0)

SK = skeleton.solve("breaker")
FOOT = (1.45, 1.6, 0.6)
CFG = dict(pelvis=dict(span=1.2, ring_r=0.42, top_r=0.5, depth=1.0, height=0.7), hip_h=0.16, links=[(1.3, 0.6, 0.62), (1.5, 0.6, 0.6)], pin_r=0.09, bore=0.09, foot=FOOT,
           knee="none", hip_yaw=dict(h=0.1), ankle_drive="none", waist_h=0.1, twist=-5, chassis=dict(width=1.6, depth=1.4, height=2.0, top_r=0.2, side_r=0.36, shoulder=0.57),
           arm=dict(pin_r=0.09, yoke=(0.5, 0.5), twist_r=0.24, upper=0.8, elbow=(0.42, 0.44), fore=0.7), elbow="none",
           aims={"L": ((0, 1, 0.1), None, (0.05, 1, -0.5)), "R": ((0, 1, 0.2), None, (0.1, 1, -0.4))},
           guns={"L": (0.19, 2.0), "R": (0.2, 2.3)})
M.lay(SK, CFG, hull_top=5.7, depth={"L": (0.34, -0.02), "R": (0.1, -0.12)}, elbow_y={"L": 0.05, "R": 0.3})
FOOT, LINKS = CFG["foot"], CFG["links"]
print("LAID", {k: (tuple(round(v, 2) for v in val) if isinstance(val, tuple) else val) for k, val in CFG.items() if k in ("foot",)}, [round(l[0], 2) for l in LINKS],
      {k: round(v, 2) for k, v in CFG["pelvis"].items()}, {k: round(v, 2) for k, v in CFG["chassis"].items()}, round(CFG["arm"]["upper"], 2))
M.cache_kits()
import feet
# each leg's load strut: the joint record's limits and compliance. Its torque links stand on the shin armour's front face,
# bridging the band of piston the two armour masses leave between them (the legs block below)
BORE_R = 0.2 * min(CFG["links"][1][1], CFG["links"][1][2])
OLEO = dict(travel=0.2, hertz=1.6, damping_ratio=0.45, drop=0.3, bore_r=BORE_R)
GLAND = CFG["links"][1][0] - (OLEO["travel"] + 0.9 * BORE_R + OLEO["drop"])       # the gland along the shin (mechlib.oleo_shin)
SPAT_TOP = -0.9 * BORE_R + 0.03                                                    # the lower armour's top in the fork's frame: 40 mm under the upper's with the strut closed
OLEO["link"] = dict(a=(0.9, GLAND - 0.16), b=(0.92, SPAT_TOP + 0.16), size=1.7, arm=0.6, lug=0.16)
CFG.update(foot_fn=feet.breaker_sections, oleo=OLEO)
body = M.biped(CFG)
pel, legs, core, arms = body["pelvis"], body["legs"], body["core"], body["arms"]
A = dict(thickness=0.07, chamfer=0.028, standoff=0.0, bolt_r=0.018)
clads = []          # (plates, face, seed, cell): stage 3 work, queued while the masses are set


def want(pl, face, seed, cell=0.42, **kw):
    clads.append((pl, face, seed, cell, kw))


# --- torso: a hull set down over the waist, a prow, a chin, a glacis, a hood, radiator banks behind the shoulders ------
HB = 1.85                                                                                                # the hull block's height; the hood and the banks stand above it
tp = M.Plates("Torso", core, **A)
hull = tp.block(F((0, -0.05, 0.0), UP, FRONT), (2.2, 1.75), HB, corner=0.12, top=(0.95, 0.88), shift=(0, -0.05))
prow = tp.block(F((0, 0.78, 1.08), FRONT, UP), (2.0, 1.0), 0.5, corner=(0.2, 0.2, 0.0, 0.0), top=(0.8, 0.72))
chin = tp.block(F((0, 0.7, 0.5), (0, 0.8, -0.6), UP), (1.5, 0.9), 0.5, corner=0.1, top=(0.62, 0.6))
skirt = tp.block(F((0, 0.2, 0.06), DOWN, FRONT), (1.7, 1.3), 0.4, corner=0.18, top=(0.72, 0.78), shift=(0, 0.1))
glacis = tp.block(F((0, 0.6, HB - 0.26), (0, 0.7, 1), UP), (1.8, 0.9), 0.24, corner=(0, 0, 0.12, 0.12), top=(0.86, 0.8))
hood = tp.block(F((0, 0.22, HB - 0.05), UP, FRONT), (1.1, 1.1), 0.4, corner=0.12, top=(0.8, 0.7), shift=(0, -0.1))
banks = []
for s in (-1, 1):
    banks.append(tp.block(F((s * 1.22, -0.8, 1.52), (0, -1, 0), UP), (0.95, 1.5), 0.5, corner=0.1, top=(0.9, 0.93)))
    tp.block(F((s * 0.78, -0.2, HB), UP, FRONT), (0.55, 1.0), 0.18, corner=0.08, top=(0.85, 0.85))
for k, (face, cell) in enumerate(((hull["+x"], 0.5), (hull["-x"], 0.5), (hull["top"], 0.5), (prow["top"], 0.42), (prow["+y"], 0.42), (chin["top"], 0.4), (chin["-y"], 0.4), (glacis["top"], 0.42),
                                  (hood["top"], 0.36), (hood["+x"], 0.36), (hood["-x"], 0.36), (skirt["+y"], 0.42), (skirt["+x"], 0.42), (skirt["-x"], 0.42), (skirt["-y"], 0.42), (hull["-y"], 0.5))):
    want(tp, face, k, cell)
for k, bank in enumerate(banks):
    M.seat_loose(M.place("heatsink", f"Radiator{k}", mat="machine", width=0.74, height=1.26, depth=0.18, fins=18), "back", core, bank["top"][0])
    for f in ("+x", "-x"):
        want(tp, bank[f], 60 + k, 0.4)
tp.plate(hood["+y"][0] @ T((0, 0.09, 0.05)), (0.74, 0.09), thickness=0.07, posts=False, bolts=False)                             # brow over the slit
tp.plate(hood["+y"][0] @ T((0, -0.12, 0.05)), (0.74, 0.1), thickness=0.07, posts=False, bolts=False)                             # sill under it
M.Geo().box(hood["+y"][0] @ T((0, -0.02, 0.0)), (0.7, 0.14, 0.06)).to_object("Cockpit.glass", "glass", core)
for s in (-1, 1):                                                                                                               # chest lamps in framed ports on the prow
    port = prow["top"][0] @ T((s * 0.58, 0.06, 0.0))
    tp.block(port, (0.42, 0.4), 0.09, corner=0.05, top=(0.88, 0.88))
    lamp = M.seat_loose(M.place("sensor", f"ChestLamp{s}", mat="machine", r=0.095), "mount", core, port @ T((0, 0, 0.09)))
    M.Geo().cylinder(T((0, 0, 0.1)), 0.078, 0.05, 24).to_object(f"ChestLamp{s}.glass", "lamp", lamp)
spine = M.Geo()
for s in (-1, 1):
    spine.truss((0.2 * s, -0.95, 0.2), (0.2 * s, -0.95, HB - 0.1), (0, -1, 0), 0.22, 6, 0.06, 0.02)
spine.beam((-0.26, -1.19, HB - 0.1), (0.26, -1.19, HB - 0.1), "C", 0.08, 0.12, 0.016, (0, -1, 0))
spine.to_object("Core.spine", "frame", core)
M.seat_loose(M.place("tank", "SpineTank", kit="mechanical", mat="machine", radius=0.14, length=1.3), "saddle", core, F((0, -0.97, 0.95), (0, -1, 0), UP))

# --- pelvis: a hull between the legs, skirts front and rear; over each hip bearing a hood and a tasset -------------------
leg_x = 0.5 * CFG["pelvis"]["span"] + CFG["hip_h"] + 0.5 * LINKS[0][1]                                    # the legs' centre plane
hp = M.Plates("Hips", pel, **A)
crotch = hp.block(F((0, 0, -1.1), UP, FRONT), (0.95, 1.2), 1.35, corner=0.12, top=(1.12, 0.92))
front = hp.block(F((0, 0.58, -0.2), (0, 1, -0.18), UP), (1.0, 1.25), 0.24, corner=(0.25, 0.25, 0.06, 0.06), top=(0.8, 0.86))
rear = hp.block(F((0, -0.6, -0.25), (0, -1, -0.1), UP), (0.95, 1.0), 0.2, corner=(0.2, 0.2, 0.05, 0.05), top=(0.85, 0.85))
want(hp, front["top"], 1, 0.4)
want(hp, rear["top"], 2, 0.4)
for s in (-1, 1):
    roof = hp.block(F((s * (leg_x + 0.12), -0.02, 0.36), UP, FRONT), (0.98, 1.3), 0.2, corner=0.14, top=(0.86, 0.86))                # the hood: over the bearing's top
    tasset = hp.block(F((s * (leg_x + 0.02), 0.7, 0.2), (0.25 * s, 1, 0.1), UP), (0.9, 0.62), 0.16, corner=(0.06, 0.06, 0.16, 0.16), top=(0.85, 0.85))
    seat = hp.block(F((s * (leg_x + 0.02), -0.68, 0.12), (0.25 * s, -1, 0.1), UP), (0.9, 0.8), 0.16, corner=(0.06, 0.06, 0.16, 0.16), top=(0.85, 0.85))   # the same behind
    want(hp, seat["top"], 25 + s, 0.36)
    want(hp, roof["top"], 5 + s, 0.4)
    want(hp, tasset["top"], 15 + s, 0.36)

# --- arms: a shoulder box on the yoke, the upper arm hanging out of it, a sleeve hinge under a cowl, a forearm housing --
arm_plates = []
for side, arm in arms.items():
    sx, yk, up, ey, cannon = arm["sx"], arm["yoke"], arm["upper"], arm["elbow"], arm["cannon"]
    r, length = CFG["guns"][side]
    lu = M.local_dir(yk, UP)
    sp = M.Plates(f"Pauldron{side}", yk, **A)
    box = sp.block(F(Vector((0, 0, 0.14)) + 0.12 * lu, (0, 0, 1), lu), (1.35, 1.4), 1.0, corner=0.14, top=(0.9, 0.86))
    cap = sp.block(box["+y"][0], (0.9, 0.8), 0.16, corner=0.1, top=(0.85, 0.85))
    front = max(("+x", "-x"), key=lambda f: (yk.matrix_world.to_3x3() @ box[f][0].col[2].xyz).y)
    for k, f in enumerate(("top", "+x", "-x", "+y")):
        want(sp, cap["top"] if f == "+y" else box[f], k, 0.5)
    M.stencil_text(f"Mark.shoulder{side}", yk, box[front][0] @ T((0, 0.1, 0.11)), "03", 0.36)
    U = CFG["arm"]["upper"]
    ap = M.Plates(f"UpperArmBox{side}", up, **A)
    ub = ap.block(F((0, 0, 0.42), (0, 0, 1), FRONT), (0.74, 0.74), U - 0.36, corner=0.1, top=(0.92, 0.92))
    world = up.matrix_world.to_3x3()
    order = sorted(("+x", "-x", "+y", "-y"), key=lambda f: -(world @ ub[f][0].col[2].xyz).dot(Vector((sx, 0.6, 0))))                   # the faces that look outward and forward
    for k, f in enumerate(order):
        want(ap, ub[f], k, 0.36)
    for k, f in enumerate(order[:2]):                                                                                               # the cowl: plates that hang past the housing over the sleeve
        ap.block(ub[f][0] @ T((0, 0.5 * ub[f][1][1] + 0.02 - 0.06 * k, 0.0)), (0.7 - 0.08 * k, 0.5), 0.12, corner=(0.0, 0.0, 0.14, 0.14), top=(0.9, 0.9))
    M.sleeve_hinge(f"Elbow{side}", ey, 0.17, sleeve=(0.56, 0.56))
    fp = M.Plates(f"CannonBox{side}", cannon, **A)
    q = 5.0 * r
    fb = fp.block(F((0, 0, -0.3), (0, 0, 1), FRONT), (q, q), 0.3 + 0.45 * length, corner=0.14, top=(0.86, 0.86))
    fp.block(F((0, 0, 0.45 * length), (0, 0, 1), FRONT), (0.6 * q, 0.6 * q), 0.14 * length, corner=0.08, top=(0.85, 0.85))
    for k, f in enumerate(("+x", "-x", "+y", "-y")):
        want(fp, fb[f], k, 0.42)
    arm_plates += [sp, ap, fp]

# --- legs: the hip bearing, a cuisse over the thigh's front, a clevis knee, a shin whose cheeks make the rams' recess ----
leg_plates = []
for side, leg in legs.items():
    sx = -1 if side == "L" else 1
    thigh, shin = leg["links"]
    (L, w, d), (L2, w2, d2) = LINKS
    M.slew_bearing(f"Leg{side}.HipBearing", leg["hip"], M.local_sockets(leg["hip"])["hip_r" if sx < 0 else "hip_l"], 0.54, 0.24)   # on the hip drum: the thigh swivels under it
    M.clevis_knee(f"Leg{side}.Knee", thigh, 0.3, cheek=0.09, strap=0.7)
    lp = M.Plates(f"ThighBox{side}", thigh, **A)
    tb = lp.block(F((0, -0.02, 0.56), (0, 0, 1), FRONT), (0.9, 0.8), L - 0.9, corner=0.12, top=(0.94, 0.92))
    cuisse = lp.block(F((0, 0.5, 0.5), (0, 1, -0.1), (0, 0, -1)), (0.96, 1.3), 0.2, corner=(0.1, 0.1, 0.2, 0.2), top=(0.86, 0.9))
    for k, f in enumerate(("+x", "-x", "-y")):
        want(lp, tb[f], k, 0.36)
    want(lp, cuisse["top"], 9, 0.4)
    # THE SHIN OVER A LOAD STRUT, as landing gear shows its oleo: the concept's shin box in two masses, the upper on the shin
    # down to the gland, the lower (a spat) on the strut's fork over the ankle. Between them a band of piston the height of
    # the stroke left, bridged in front by the torque links on brackets on the two faces. Nothing of the box is given up:
    # with the strut closed the two stand 40 mm apart.
    fork = leg["oleo"]
    k = (GLAND - 0.37) / (L2 - 0.3)
    sp = M.Plates(f"ShinBox{side}", shin, **A)
    sb = sp.block(F((0, 0.24, 0.36), (0, 0, 1), FRONT), (1.16, 0.84), GLAND - 0.37, corner=0.14, top=(1 + 0.06 * k, 1 + 0.1 * k))
    lo = M.Plates(f"ShinSpat{side}", fork, **A)
    drop = OLEO["drop"]
    lb = lo.block(F((0, 0.24, SPAT_TOP), (0, 0, 1), FRONT), (1.16 * (1 + 0.06 * k), 0.84 * (1 + 0.1 * k)), drop + 0.06 - SPAT_TOP, corner=0.14, top=(1.02, 1.03))
    for s in (-1, 1):                                                                                                               # the cheeks: they stand behind the rams
        cheek = sp.block(F((s * 0.47, -0.5, 0.3), (0, 0, 1), FRONT), (0.25, 0.72), GLAND - 0.31, corner=0.06, top=(1.0, 1.0 + 0.06 * k))
        want(sp, cheek["+x" if s > 0 else "-x"], 20 + s, 0.4)
        low = lo.block(F((s * 0.47, -0.5, SPAT_TOP), (0, 0, 1), FRONT), (0.25, 0.72 * (1.0 + 0.06 * k)), drop + 0.1 - SPAT_TOP, corner=0.06, top=(1.0, 1.02))
        want(lo, low["+x" if s > 0 else "-x"], 30 + s, 0.4)
    sp.block(F((0, -0.32, 0.12), (0, -1, 0.2), (0, 0, -1)), (0.66, 0.3), 0.3, corner=0.04, top=(0.9, 0.8))                             # the recess's head: the rams' lugs hang under it
    cap = sp.block(F((0, 0.6, 0.02), (0, 1, -0.1), (0, 0, -1)), (0.8, 0.72), 0.22, corner=0.16, top=(0.8, 0.8))
    for k2, f in enumerate(("+y", "+x", "-x")):
        want(sp, sb[f], k2, 0.42)
        want(lo, lb[f], 40 + k2, 0.42)
    want(sp, cap["top"], 8, 0.36)
    leg_plates.append(lo)
    leg["rams"] = M.recessed_rams(f"Leg{side}", shin, leg["foot"], 0.09, 0.17, 0.1, (0.24, 0.1))     # the rams also span the strut's slide: seated high, they are long enough for both
    leg_plates += [lp, sp]

if STAGE >= 3:
    for pl, face, seed, cell, kw in clads:
        pl.clad(face, seed, cell, **kw)
for pl in [tp, hp] + arm_plates + leg_plates:
    pl.finish()
M.stencil_text("Mark.glacis", core, glacis["top"][0] @ T((0.45, 0.0, 0.11)), "03", 0.26)

lo, _ = M.bounds()
pel.location.z -= lo.z
M.update()
M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal"})
for side, leg in legs.items():                                # two hoses over the outer end of each knee pin
    M.hose_past_pin(f"KneeHose{side}o", leg["links"][0], leg["links"][1], -1 if side == "L" else 1, 2, 0.03, run=(0.6, 0.7))
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "RAMS", {k: len(v["rams"]) for k, v in legs.items()})
M.report_skeleton("breaker", body)
Lg = legs["L"]
L1 = LINKS[0][0]
M.field_views("breaker", t0, hero=(16.0, 3.0), rear=(180.0, 2.0), turns=(90,), samples=64, hero_size=(1600, 1920), joints=M.joint_points(body), hero_cam=dict(lens=30.0, eye=1.0, margin=0.68), rear_cam=dict(lens=70.0, eye=1.5, margin=0.74), closeups=(
    ("hip", Lg["links"][0], (0.5, 0, 0.1), 1.2, 128, 0), ("knee", Lg["links"][0], (0, 0, L1), 1.1, 62, 2), ("lowerleg", legs["R"]["links"][1], (0, -0.3, 0.8), 1.35, 172, 4),
    ("foot", Lg["foot"], (0, 0.3, 0.3), 1.4, 40, 12), ("elbow", arms["L"]["elbow"], (0, 0, 0.35), 1.25, 70, 0), ("waist", body["waist"], (0, 0, 0), 1.3, 160, -4)))
