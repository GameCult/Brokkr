"""BREAKER: an assault walker rebuilt from the operator's concept sheet (images/24.webp), not traced from it.
Box armor throughout: chamfered slab plates on standoffs over every joint, huge hip bearings, a slit cockpit
hood, two chest ports, forearm cannons, radiator banks on the back, actuators open to the rear."""
import math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
F = M.frame_at
T = Matrix.Translation

LINKS = [(1.15, 0.7, 0.74), (1.2, 0.64, 0.68)]
CFG = dict(pelvis=dict(span=2.7, ring_r=0.36, top_r=0.52, depth=0.95, height=0.56), links=LINKS, rolls={"L": (24, -40), "R": (-6, -14)}, toe=9, pin_r=0.11, hip_h=0.16,
           yoke=(0.72, 0.7, 0.74), foot=(1.5, 1.75, 0.72), bore=0.12, waist_h=0.2, twist=-6,
           chassis=dict(width=2.2, depth=1.5, height=1.6, top_r=0.2, side_r=0.3, shoulder=0.62),
           arm=dict(pin_r=0.09, yoke=(0.55, 0.5), twist_r=0.24, upper=0.75, elbow=(0.45, 0.44), fore=0.7),
           aims={"L": ((0, 1, 0.1), (-0.22, 0.1, -1), (0.0, 1, -0.12)), "R": ((0, 1, 0.3), (0.22, 0.3, -1), (0.05, 1, -0.42))},
           guns={"L": (0.2, 2.5), "R": (0.24, 2.9)})
body = M.humanoid(CFG)
pel, legs, core, arms = body["pelvis"], body["legs"], body["core"], body["arms"]

# --- torso: slab plates set against each other ------------------------------------------------------------------
tp = M.Plates("Torso", core, thickness=0.09, chamfer=0.03, standoff=0.1, bolt_r=0.022)
tp.plate(F((0, 0.98, 0.28), (0, 1, -0.5), (0, 0, 1)), (1.5, 0.74), corner=(0.26, 0.26, 0.0, 0.0))                         # chin wedge
tp.panels(F((0, 1.14, 0.9), (0, 1, 0), (0, 0, 1)), (2.5, 0.62), nx=3, gap=0.035, corner=0.05)                              # chest band
glacis = tp.plate(F((0, 0.9, 1.5), (0, 1, 0.75), (0, 0, 1)), (2.3, 0.72), taper=0.2, corner=(0.0, 0.0, 0.1, 0.1))
tp.panels(F((0, 0.0, 1.82), (0, 0, 1), (0, 1, 0)), (2.3, 1.3), nx=2, gap=0.035, corner=0.08)                               # roof
for s in (-1, 1):
    tp.plate(F((1.2 * s, 0.55, 0.42), (s, 0.25, -0.15), (0, 0, 1)), (0.9, 0.7), corner=0.1)                                # flank, under the shoulder
    tp.plate(F((0.66 * s, -0.86, 1.0), (0, -1, 0), (0, 0, 1)), (0.86, 1.36), corner=0.08)                                  # radiator backs
hood = tp.housing((0, 0.6, 1.96), (0.95, 0.8, 0.3), faces=("+y", "+x", "-x", "+z"), corner=0.07, shrink=0.0, thickness=0.07, posts=False)
slit = tp.cut("slot", (0, 3, 1.96), (0, -1, 0), "width=0.66; height=0.11; depth=0.3; lift=0.1")
ports = [tp.cut("box", (0.845 * s, 3, 0.9), (0, -1, 0), "width=0.36; height=0.3; depth=0.06; lift=0.1") for s in (-1, 1)]
rads = [tp.cut("box", (0.66 * s, -3, 1.0), (0, 1, 0), "width=0.7; height=1.16; depth=0.05; lift=0.1") for s in (-1, 1)]
vents = tp.cut("slot", (0, 3, 0.9), (0, -1, 0), "width=0.5; height=0.045; depth=0.05; lift=0.1; count=4; pitch=0.1")
tp.finish()
for k, name in enumerate(ports):
    lamp = M.attach(M.place("sensor", f"ChestLamp{k}", mat="machine", r=0.1), "mount", bpy.data.objects[name], "floor")
    M.Geo().cylinder(T((0, 0, 0.1)), 0.082, 0.05, 24).to_object(f"ChestLamp{k}.glass", "lamp", lamp)
for k, name in enumerate(rads):
    M.attach(M.place("heatsink", f"Radiator{k}", mat="machine", width=0.66, height=1.1, depth=0.22, fins=16), "back", bpy.data.objects[name], "floor", 90)
M.Geo().box(T((0, 0.72, 1.96)), (0.8, 0.3, 0.18)).to_object("Cockpit.glass", "glass", core)
M.stencil_text("Mark.glacis", core, glacis @ T((0.72, 0.0, 0)), "03", 0.3)
spine = M.Geo()
for s in (-1, 1):
    spine.truss((0.22 * s, -0.78, 0.15), (0.22 * s, -0.78, 1.7), (0, -1, 0), 0.22, 6, 0.06, 0.02)
    spine.beam((0.9 * s, -0.8, 0.25), (0.9 * s, 0.9, 0.25), "I", 0.1, 0.16, 0.02, (0, 0, 1))
spine.beam((-0.22, -1.0, 1.7), (0.22, -1.0, 1.7), "C", 0.08, 0.12, 0.016, (0, -1, 0))
spine.to_object("Core.spine", "frame", core)
tank = M.attach(M.place("tank", "SpineTank", kit="mechanical", mat="machine", radius=0.16, length=1.3), "saddle", core, "back")

hp = M.Plates("Hips", pel, thickness=0.09, chamfer=0.03, standoff=0.08, bolt_r=0.02)
hp.plate(F((0, 0.62, 0.22), (0, 1, -0.25), (0, 0, 1)), (1.5, 0.8), corner=(0.3, 0.3, 0.06, 0.06))
hp.plate(F((0, -0.6, 0.3), (0, -1, 0), (0, 0, 1)), (1.4, 0.6), corner=0.1)
for s in (-1, 1):
    hp.plate(F((1.2 * s, 0.6, 0.3), (0.35 * s, 1, 0), (0, 0, 1)), (0.7, 0.62), corner=0.1)
hp.finish()

# --- arms: boxes on shoulder, upper arm and cannon ---------------------------------------------------------------
for side, arm in arms.items():
    sx, yk, up, ey, cannon = arm["sx"], arm["yoke"], arm["upper"], arm["elbow"], arm["cannon"]
    gun = CFG["guns"][side]
    M.attach(M.place("bearing", f"ElbowCap{side}", mat="machine", r=0.3, t=0.1), "mount", ey, M.outer(ey, "hub_l", "hub_r", (sx, 0, 0)))
    sp = M.Plates(f"Pauldron{side}", yk, thickness=0.09, chamfer=0.03, standoff=0.08, bolt_r=0.02)       # the shoulder box
    faces = sp.housing((0, 0, 0.34), (1.55, 1.5, 1.2), faces=("+z", "+x", "-x", "+y", "-y"), up="+z", corner=0.1, shrink=0.02)
    sp.finish()
    front = max(("+x", "-x", "+y", "-y"), key=lambda f: (yk.matrix_world.to_3x3() @ faces[f].col[2].xyz).y)
    M.stencil_text(f"Mark.shoulder{side}", yk, faces[front], "03", 0.4)
    ap = M.Plates(f"UpperArmBox{side}", up, thickness=0.07, standoff=0.07)
    ap.housing((0, 0, 0.42), (0.74, 0.74, 0.6), faces=("+x", "-x", "+y", "-y"), corner=0.08, shrink=0.03)
    ap.finish()
    fp = M.Plates(f"CannonBox{side}", cannon, thickness=0.08, standoff=0.06)
    q = 4.4 * gun[0]
    fp.housing((0, 0, 0.28 * gun[1] - 0.25), (q, q, 0.56 * gun[1] + 0.5), faces=("+x", "-x", "+y", "-y"), corner=0.1, shrink=0.02, split={f: (1, 2) for f in ("+x", "-x", "+y", "-y")})
    for f, d in (("x", Vector((1, 0, 0))), ("y", Vector((0, 1, 0)))):
        for sgn in (-1, 1):
            fp.cut("slot", d * 3 * sgn + Vector((0, 0, 0.42 * gun[1])), -d * sgn, f"width={0.5 * q:.3f}; height=0.05; depth=0.04; lift=0.1; count=3; pitch=0.1", up=(0, 0, 1), roll=90)
    fp.finish()

# --- legs: bearings on hip and knee, boxes on thigh and shin open to the rear, plates on knee and toes -------------
for side, leg in legs.items():
    sx = -1 if side == "L" else 1
    thigh, shin = leg["links"]
    M.attach(M.place("bearing", f"HipBearing{side}", mat="machine", r=0.56, t=0.2, bolts=14), "mount", leg["yoke"], M.outer(leg["yoke"], "hub_l", "hub_r", (sx, 0, 0)))
    M.attach(M.place("bearing", f"HipBearing{side}.in", mat="machine", r=0.4, t=0.1, bolts=10), "mount", leg["yoke"], M.outer(leg["yoke"], "hub_l", "hub_r", (-sx, 0, 0)))
    for k, s in enumerate(("hub_l", "hub_r")):
        M.attach(M.place("bearing", f"Knee{side}{k}", mat="machine", r=0.36, t=0.12, bolts=10), "mount", thigh, s)
    (L, w, d), (L2, w2, d2) = LINKS
    lp = M.Plates(f"ThighBox{side}", thigh, thickness=0.09, chamfer=0.03, standoff=0.09, bolt_r=0.02)
    lp.housing((0, 0.1, 0.47 * L), (w + 0.5, d + 0.6, 0.78 * L), faces=("+y", "+x", "-x"), corner=0.1, shrink=0.02, split={"+y": (1, 2)})
    lp.plate(F((0, 0.5 * d + 0.42, -0.12 * L), (0, 1, -0.35), (0, 0, 1)), (w + 0.36, 0.5), corner=(0.0, 0.0, 0.12, 0.12))        # hip guard
    lp.cut("slot", (0, 4, 0.3 * L), (0, -1, 0), f"width={0.6 * w:.3f}; height=0.05; depth=0.045; lift=0.1; count=3; pitch=0.1", roll=90)
    for s in (-1, 1):
        lp.cut("slot", (4 * s, 0.1, 0.5 * L), (-s, 0, 0), f"width={0.4 * L:.3f}; height=0.16; depth=0.4; lift=0.1")
    lp.finish()
    sp = M.Plates(f"ShinBox{side}", shin, thickness=0.09, chamfer=0.03, standoff=0.09, bolt_r=0.02)
    sp.housing((0, 0.1, 0.52 * L2), (w2 + 0.5, d2 + 0.56, 0.72 * L2), faces=("+y", "+x", "-x"), corner=0.1, shrink=0.02, split={"+y": (1, 2)})
    sp.plate(F((0, 0.5 * d2 + 0.44, 0.02), (0, 1, -0.15), (0, 0, 1)), (0.7, 0.56), corner=0.14, thickness=0.11)                    # knee cap
    sp.plate(F((0, 0.5 * d2 + 0.34, 0.97 * L2), (0, 1, 0.5), (0, 0, 1)), (w2 + 0.3, 0.4), corner=(0.1, 0.1, 0, 0))                # ankle guard
    for s in (-1, 1):
        sp.cut("slot", (4 * s, 0.1, 0.5 * L2), (-s, 0, 0), f"width={0.36 * L2:.3f}; height=0.14; depth=0.4; lift=0.1")
    sp.finish()
    fw, fl, fd = 1.5, 1.75, 0.72
    ft = M.Plates(f"FootBox{side}", leg["foot"], thickness=0.07, standoff=0.03, bolt_r=0.018)
    for s in (-1, 1):
        ft.plate(F((0.3 * fw * s, 0.4 * fl, 0.44 * fd), (0, 0.3, -1), (0, 1, 0)) @ Matrix.Rotation(math.radians(-11 * s), 4, "Z"), (0.4 * fw, 0.46 * fl), corner=(0, 0, 0.08, 0.08))
        ft.plate(F((0.3 * fw * s, 0.7 * fl, 0.8 * fd), (0, 1, -0.45), (0, 0, -1)), (0.38 * fw, 0.3 * fd), corner=0.04, posts=False)
        ft.plate(F((0.52 * fw * s, 0.02 * fl, 0.6 * fd), (s, 0, -0.2), (0, 1, 0)), (0.5 * fl, 0.5 * fd), corner=0.08)
    ft.plate(F((0, -0.38 * fl, 0.66 * fd), (0, -0.4, -1), (0, 1, 0)), (0.5 * fw, 0.4 * fl), corner=0.08)
    ft.finish()

M.ground(pel)
M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal"})
for side, leg in legs.items():
    thigh, shin = leg["links"]
    a, b = M.sockets(leg["yoke"])["back"], M.sockets(thigh)["back_a"]
    M.hose_bundle(f"HipHose{side}", a, b, 3, 0.03)
    a, b = M.sockets(thigh)["back_b"], M.sockets(shin)["back_a"]
    M.hose_bundle(f"KneeHose{side}", a, b, 4, 0.028)
print("RAMS", {k: sum(r is not None for r in v["rams"]) for k, v in legs.items()})
M.field_finale("breaker", t0, hero=(30.0, 3.0), rear=(180.0, 6.0))
