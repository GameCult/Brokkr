"""SERAPH, round 4: the operator's concept sheet (images/30.webp) rebuilt massing first, not traced.
Organic armor as closed masses: softly faceted pods with chamfered creases (nothing open, nothing hollow), scale
plates lapped over them, panel breaks cut through. MECH_STAGE=1 stops after the masses; 3 (default) laps and cuts.
Joint designs, each the alternative to Breaker's: side-bearing hips, geared knees (a rotary drive on the pin, no
ram), cross ankles (two axes, one at a time), geared elbows, a slew waist under abdomen lames."""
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
P = "khaki"
RIM = dict(bevel=0.03, segments=1)
LINKS = [(2.0, 0.7, 0.76), (2.0, 0.7, 0.7)]
FOOT = (1.2, 1.8, 0.6)
CFG = dict(pelvis=dict(span=1.3, ring_r=0.45, top_r=0.5, depth=1.0, height=0.8), hip_h=0.2, links=LINKS, pin_r=0.11, bore=0.1, foot=FOOT, foot_part="trident",
           knee="geared", ankle="cross", cross_drop=0.3, elbow="geared",
           leg_aims={"L": ((0, 0.4, -1), (0, -0.36, -1)), "R": ((0, -0.02, -1), (0, -0.14, -1))},
           waist_h=0.14, twist=-8, chassis=dict(width=2.4, depth=1.2, height=1.9, top_r=0.2, side_r=0.4, shoulder=0.72),
           arm=dict(pin_r=0.1, yoke=(0.5, 0.55), twist_r=0.26, upper=1.3, elbow=(0.45, 0.46), fore=0.9),
           aims={"L": ((0, 1, 0.05), (-0.28, 0.05, -1), (-0.05, 0.45, -1)), "R": ((0, 1, 0.3), (0.3, 0.3, -1), (0.1, 1, -0.5))},
           guns={"L": (0.22, 1.3), "R": (0.28, 3.0)})
body = M.biped(CFG)
pel, legs, core, arms = body["pelvis"], body["legs"], body["core"], body["arms"]
pods = []


def ring(z, w, d, y=0.0, x=0.0, power=4.0):
    return M.superellipse(w, d, 8, power, z=z, y=y, x=x, start=math.pi / 8)


def pod(name, host, rings, creases=None, cols=0.8, cap=0.45):
    M.pod(name, rings, host, cap=cap, levels=2, mat=P, ring_crease={k: min(1.0, v + 0.15) for k, v in (creases or {k: 0.6 for k in range(len(rings))}).items()}, col_crease={k: cols for k in range(8)})
    pods.append(name)
    return name


def lames(prefix, host, z0, z1, n, rx, ry, centre=90.0, half=110.0, **kw):
    names = M.scales(prefix, host, z0, z1, n, rx, ry, centre - half, centre + half, mat=P, **kw) if STAGE >= 3 else []
    pods.extend(names)
    return names


# --- torso: a breast pod over the chassis, abdomen lames over the waist, a gorget, cooling banks on the back --------------
pod("Breast", core, [ring(0.5, 2.2, 1.6, 0.02), ring(0.95, 2.75, 2.0, 0.08), ring(1.5, 2.75, 2.05, 0.08), ring(1.98, 1.9, 1.5, -0.05)], {0: 0.5, 1: 0.8, 2: 0.8, 3: 0.5})
pod("Belly", core, [ring(-0.3, 1.7, 1.2, 0.0), ring(0.1, 2.3, 1.5, 0.02), ring(0.62, 2.4, 1.55, 0.02)], {0: 0.4, 1: 0.7, 2: 0.4}, cap=0.6)
lames("Abdomen", core, 0.7, -0.25, 3, (1.26, 0.92), (0.88, 0.7), 90, 80, cols=7, overlap=0.35, flare=0.05, thickness=0.06)
pod("Collar", core, [ring(1.7, 2.1, 1.3, 0.5), ring(1.95, 1.7, 1.2, 0.35), ring(2.12, 1.1, 0.9, 0.1)], {1: 0.8}, cap=0.6)
if STAGE >= 3:
    M.slab_cut("Breast", (0, 0, 1.25), (0, 0.1, 1), 0.035)
    for s in (-1, 1):
        M.slab_cut("Breast", (0.7 * s, 0, 0), (1, 0.2 * s, 0), 0.03)
bp = M.Plates("Back", core, mat=P, thickness=0.08, chamfer=0.03, standoff=0.0, bolt_r=0.02)
for k, s in enumerate((-1, 1)):
    bank = bp.block(F((s * 0.72, -0.9, 1.15), (0, -1, 0), UP), (1.05, 1.7), 0.5, corner=0.14, top=(0.86, 0.92))
    M.seat_loose(M.place("heatsink", f"CoolingBank{k}", mat="machine", width=0.7, height=1.4, depth=0.22, fins=16), "back", core, bank["top"][0])
    for f in ("+x", "-x"):
        bp.clad(bank[f], k, 0.5)
bp.finish()
spine = M.Geo()
for s in (-1, 1):
    spine.truss((0.14 * s, -0.86, 0.1), (0.14 * s, -0.86, 1.9), (0, -1, 0), 0.2, 6, 0.05, 0.018)
spine.to_object("Core.spine", "frame", core)

# --- head: a neck slew, a nod hinge, a closed helm with a visor --------------------------------------------------------------
neck = M.attach(M.place("slew_ring", "Neck", mat="machine", r=0.2, height=0.07, bolts=12, teeth=40), "base", core, "top", 14)
nod = M.attach(M.place("yoke", "NeckYoke", ring_r=0.2, drop=0.24, width=0.3, depth=0.26, pin_r=0.04), "base", neck, "top")
skull = M.attach(M.place("link", "Skull", length=0.34, width=0.3, depth=0.26, pin_r=0.04), "tongue", nod, "clevis", 10)
pod("Helm", skull, [ring(-0.22, 0.72, 0.84), ring(0.06, 0.86, 1.02, 0.05), ring(0.32, 0.74, 0.9, 0.02), ring(0.46, 0.4, 0.54, -0.06)], {1: 0.7, 2: 0.7})
M.Geo().box(T((0, 0.46, 0.12)), (0.5, 0.14, 0.09)).to_object("Visor", "glow", skull)
M.Geo().box(T((0, 0.44, 0.12)), (0.62, 0.16, 0.2)).to_object("Visor.frame", "gunmetal", skull)

# --- pelvis: a hull between the legs, a codpiece, hip drives open to the side ------------------------------------------------
pod("Crotch", pel, [ring(-0.85, 0.7, 0.9, 0.05), ring(-0.4, 1.05, 1.35, 0.05), ring(0.1, 1.1, 1.4, 0.0), ring(0.42, 1.0, 1.2, 0.0)], {1: 0.7, 2: 0.7}, cap=0.6)
hp = M.Plates("Hips", pel, mat=P, thickness=0.08, chamfer=0.03, standoff=0.0, bolt_r=0.02)
cod = hp.block(F((0, 0.62, -0.1), (0, 1, -0.2), UP), (0.95, 1.15), 0.28, corner=(0.3, 0.3, 0.08, 0.08), top=(0.78, 0.85))
if STAGE >= 3:
    hp.clad(cod["top"], 1, 0.45)
hp.finish()
M.waist_drives(body["waist"], pel, CFG["pelvis"]["top_r"])

# --- arms: a pauldron pod over the shoulder hinge, lames down it, an upper-arm pod, a vambrace on the weapon ----------------
for side, arm in arms.items():
    sx, yk, up, cannon = arm["sx"], arm["yoke"], arm["upper"], arm["cannon"]
    lu = M.local_dir(yk, UP)
    c = math.degrees(math.atan2(lu.y, lu.x))
    off = lambda k: dict(x=lu.x * k, y=lu.y * k)
    pod(f"Pauldron{side}", yk, [ring(0.1, 1.3, 1.3, **off(0.15)), ring(0.45, 1.7, 1.65, **off(0.25)), ring(0.85, 1.6, 1.55, **off(0.2)), ring(1.2, 1.0, 1.0, **off(0.08))], {1: 0.8, 2: 0.8})
    pod(f"PauldronCap{side}", yk, [ring(0.25, 1.05, 0.7, **off(0.78)), ring(0.62, 1.3, 0.8, **off(0.84)), ring(1.02, 0.9, 0.6, **off(0.66))], {1: 0.8}, cap=0.6)
    if STAGE >= 3:
        M.slab_cut(f"Pauldron{side}", (0, 0, 0.66), (0, 0, 1), 0.035)
    pod(f"UpperArm{side}", up, [ring(0.2, 0.8, 0.8), ring(0.6, 0.95, 0.95), ring(1.15, 0.8, 0.8)], {1: 0.7})
    r, length = CFG["guns"][side]
    q = 4.0 * r
    pod(f"Vambrace{side}", cannon, [ring(-0.5, 0.85 * q, 0.85 * q), ring(-0.15, 1.12 * q, 1.12 * q), ring(0.32 * length, 1.05 * q, 1.05 * q), ring(0.45 * length + 0.15, 0.78 * q, 0.78 * q)], {1: 0.8, 2: 0.8})
    if STAGE >= 3:
        M.slab_cut(f"Vambrace{side}", (0, 0, 0.12 * length), (0, 0, 1), 0.03)
    M.gaiter(f"ElbowGaiter{side}", arm["twist"], (0, 0, 0.1), (0, 0, 0.4), 0.3, 4)
    if side == "R":
        rack = M.seat_loose(M.place("rack", "ShoulderBattery", mat="machine", width=0.7, height=0.56, depth=0.5, cols=3), "seat", yk,
                            F(Vector((0, 0, 0.6)) + 0.25 * lu + 0.56 * M.local_dir(yk, FRONT), M.local_dir(yk, FRONT), lu))

# --- legs: a hip cover and drives, cuisse and greave pods with lames, a knee cap, a cross ankle, three wedge toes -----------
feet = []
for side, leg in legs.items():
    sx = -1 if side == "L" else 1
    thigh, shin = leg["links"]
    (L, w, d), (L2, w2, d2) = LINKS
    M.hip_bearing(f"Leg{side}", pel, thigh, sx, CFG["pelvis"]["ring_r"], proud=0.36)
    pod(f"Cuisse{side}", thigh, [ring(0.42, 1.2, 1.25, 0.12), ring(0.9, 1.42, 1.5, 0.16), ring(1.55, 1.25, 1.3, 0.1), ring(1.84, 0.95, 1.0, 0.06)], {1: 0.8, 2: 0.7})
    pod(f"Tasset{side}", thigh, [ring(-0.05, 0.9, 0.5, 0.6), ring(0.35, 1.15, 0.6, 0.72), ring(0.75, 0.85, 0.5, 0.74)], {1: 0.8}, cap=0.6)
    ap = M.Plates(f"LegApplique{side}", thigh, mat=P, thickness=0.06, chamfer=0.025, standoff=0.0, bolt_r=0.018)
    for o in (-1, 1):
        ap.clad((F((0.72 * o, 0.16, 0.95), (o, 0, 0), (0, 0, -1)), (0.9, 0.8)), 3 + o, 0.4)
    ap.finish()
    if STAGE >= 3:
        M.slab_cut(f"Cuisse{side}", (0, 0, 1.2), (0, 0.2, 1), 0.035)
    pod(f"Greave{side}", shin, [ring(0.36, 1.0, 1.05, 0.1), ring(0.9, 1.3, 1.4, 0.14), ring(1.6, 1.12, 1.2, 0.1), ring(1.9, 0.9, 0.95, 0.06)], {1: 0.8, 2: 0.7})
    if STAGE >= 3:
        M.slab_cut(f"Greave{side}", (0, 0, 0.75), (0, 0.2, 1), 0.035)
        M.slab_cut(f"Greave{side}", (0, 0, 1.4), (0, -0.2, 1), 0.03)
    pod(f"KneeCap{side}", shin, [ring(-0.3, 0.6, 0.4, 0.45), ring(0.0, 0.8, 0.55, 0.52), ring(0.3, 0.6, 0.4, 0.45)], {1: 0.8}, cap=0.6)
    ft, faces = M.foot_blocks(f"FootBox{side}", leg["foot"], FOOT, toes=((-0.46, -16, 0.0), (0.0, 0, 0.16), (0.46, 16, 0.0)), mat=P, thickness=0.07, chamfer=0.035, standoff=0.0, bolt_r=0.018)
    if STAGE >= 3:
        for k, face in enumerate(faces):
            ft.clad(face, k, 0.42, over=0.5)
    ft.finish()

for name in pods:
    M.finish(name, **RIM)
loc, nrm = M._hit("Breast", (0.5, 6, 1.6), (0, -1, 0))
M.stencil_text("Mark.breast", core, F(loc, nrm, UP), "03", 0.26)

lo, _ = M.bounds()
pel.location.z -= lo.z
M.update()
M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal"})
for side, leg in legs.items():
    thigh, shin = leg["links"]
    M.hose_bundle(f"KneeHose{side}", M.sockets(thigh)["back_b"], M.sockets(shin)["back_a"], 4, 0.028)
for k, s in enumerate((-1, 1)):
    M.hose(f"WaistHose{k}", pel.matrix_world @ Vector((0.3 * s, -0.5, 0.35)), (0, -1, 0.4), core.matrix_world @ Vector((0.3 * s, -0.62, 0.5)), (0, 1, -0.3), 0.04, sag=0.0)
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "WIDTH", round(hi.x - lo.x, 2))
L = legs["L"]
M.field_views("seraph", t0, hero=(30.0, 3.0), rear=(180.0, 6.0), turns=(90,), samples=64, hero_size=(1600, 1920), closeups=(
    ("hip", L["links"][0], (0, 0, 0), 1.3, 78, 4), ("knee", L["links"][0], (0, 0, LINKS[0][0]), 1.2, 70, 2), ("lowerleg", legs["R"]["links"][1], (0, 0, 1.0), 1.6, 178, 4),
    ("foot", L["foot"], (0, 0.3, 0.2), 1.5, 40, 12), ("elbow", arms["L"]["elbow"], (0, 0, 0.45), 1.2, 100, 4), ("waist", body["waist"], (0, 0, 0), 1.3, 160, -4)))
