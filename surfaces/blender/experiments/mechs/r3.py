"""R-3: a recon walker rebuilt from the operator's concept sheet (images/26.webp), not traced from it.
Thin limbs, small slab plates on standoffs, a sensor turret for a head, three-toed feet, comms and cooling on the back."""
import math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
F, T = M.frame_at, Matrix.Translation
LINKS = [(1.15, 0.16, 0.18), (1.25, 0.14, 0.16)]
CFG = dict(pelvis=dict(span=0.8, ring_r=0.1, top_r=0.14, depth=0.3, height=0.2), links=LINKS, rolls={"L": (16, -26), "R": (-10, -12)}, toe=8, pin_r=0.035, hip_h=0.05,
           yoke=(0.26, 0.16, 0.18), foot=(0.42, 0.62, 0.2), foot_part="trident", bore=0.04, waist_h=0.06, twist=6,
           chassis=dict(width=0.75, depth=0.45, height=0.95, top_r=0.08, side_r=0.09, shoulder=0.84),
           arm=dict(pin_r=0.026, yoke=(0.2, 0.14), twist_r=0.07, upper=0.55, elbow=(0.17, 0.12), fore=0.5),
           aims={"L": ((0, 1, 0.0), (-0.14, 0.0, -1), (-0.05, 0.25, -1)), "R": ((0, 1, 0.1), (0.14, 0.1, -1), (0.05, 0.7, -1))},
           guns={"R": (0.06, 0.62)})
body = M.humanoid(CFG)
pel, legs, core, arms = body["pelvis"], body["legs"], body["core"], body["arms"]
K = dict(thickness=0.035, chamfer=0.012, standoff=0.035, bolt_r=0.008)

tp = M.Plates("Torso", core, **K)
chest = tp.plate(F((0, 0.3, 0.52), (0, 1, 0.06), (0, 0, -1)), (0.84, 0.82), taper=0.42, corner=(0.08, 0.08, 0.0, 0.0))       # wide at the shoulders, narrow at the waist
tp.plate(F((0, 0.28, 0.06), (0, 1, -0.3), (0, 0, 1)), (0.4, 0.26), corner=0.05)
for s in (-1, 1):
    tp.plate(F((0.42 * s, 0.02, 0.5), (s, 0.15, 0), (0, 0, 1)), (0.34, 0.6), corner=0.05)
    tp.plate(F((0.2 * s, 0.0, 1.0), (0, 0, 1), (0, 1, 0)), (0.34, 0.44), corner=0.04)
back = tp.plate(F((0, -0.29, 0.55), (0, -1, 0), (0, 0, 1)), (0.7, 0.8), corner=0.06)
seats = [tp.cut("box", (0.2 * s, -3, 0.55), (0, 1, 0), "width=0.2; height=0.6; depth=0.012; lift=0.05") for s in (-1, 1)]
tp.cut("slot", (0, 3, 0.2), (0, -1, 0), "width=0.2; height=0.022; depth=0.02; lift=0.05; count=3; pitch=0.045", roll=0)
tp.finish()
M.stencil_text("Mark.chest", core, chest @ T((0, 0.12, 0)), "3", 0.26)
packs = [M.attach(M.place("tank", "PowerPack", kit="mechanical", mat="machine", radius=0.12, length=0.72), "saddle", bpy.data.objects[seats[0]], "floor"),
         M.attach(M.place("heatsink", "Cooler", mat="machine", width=0.2, height=0.58, depth=0.14, fins=8), "back", bpy.data.objects[seats[1]], "floor")]
aerial = M.Geo().rod((0.3, -0.26, 0.9), (0.3, -0.26, 1.2), 0.02).rod((0.3, -0.26, 1.2), (0.32, -0.3, 2.3), 0.007).rod((-0.3, -0.26, 0.9), (-0.3, -0.26, 1.5), 0.012)
aerial.to_object("Aerials", "frame", core)

# --- the sensor turret: neck slew (pan), one hinge (tilt), a box of optics ----------------------------------------
neck = M.attach(M.place("slew_ring", "Neck", mat="machine", r=0.08, height=0.04, bolts=10, teeth=30), "base", core, "top", -20)
tilt = M.attach(M.place("yoke", "Tilt", ring_r=0.08, drop=0.16, width=0.12, depth=0.12, pin_r=0.02), "base", neck, "top")
head = M.attach(M.place("link", "Head", length=0.3, width=0.12, depth=0.12, pin_r=0.02), "tongue", tilt, "clevis", 6)
hp = M.Plates("Turret", head, **K)
hp.housing((0, 0.03, 0.2), (0.46, 0.5, 0.3), faces=("+y", "+x", "-x", "+z", "-y"), corner=0.04, shrink=0.0, posts=False)
eyes = [hp.cut("cyl", (x, 3, z), (0, -1, 0), f"r={r}; depth=0.02; lift=0.05") for x, z, r in ((-0.1, 0.2, 0.085), (0.11, 0.25, 0.055), (0.11, 0.13, 0.04))]
hp.finish()
for name, r in zip(eyes, (0.075, 0.048, 0.034)):
    lens = M.attach(M.place("sensor", name + ".lens", mat="machine", r=r), "mount", bpy.data.objects[name], "floor")
    M.Geo().cylinder(T((0, 0, r * 0.95)), r * 0.8, r * 0.5, 20).to_object(name + ".glass", "glass", lens)
M.Geo().rod((0.2, -0.2, 0.3), (0.2, -0.22, 0.9), 0.006).to_object("Head.whip", "frame", head)

# --- arms and legs: small boxes, bearings on hip and knee ---------------------------------------------------------------
for side, arm in arms.items():
    sx = arm["sx"]
    sp = M.Plates(f"Shoulder{side}Box", arm["yoke"], **K)
    sp.housing((0, 0, 0.1), (0.3, 0.3, 0.3), faces=("+z", "+x", "-x", "+y", "-y"), corner=0.04, posts=False)
    sp.finish()
    up = M.Plates(f"UpperArm{side}Box", arm["upper"], **K)
    up.housing((0, 0, 0.3), (0.22, 0.22, 0.36), faces=("+x", "-x", "+y", "-y"), corner=0.03, shrink=0.01)
    up.finish()
    fp = M.Plates(f"Forearm{side}Box", arm["fore"], **K)
    fp.housing((0, 0, 0.3), (0.2, 0.22, 0.34), faces=("+x", "-x", "+y", "-y"), corner=0.03, shrink=0.01)
    fp.finish()
    if arm["cannon"]:
        gp = M.Plates("LaserBox", arm["cannon"], **K)
        gp.housing((0, 0, 0.2), (0.26, 0.3, 0.44), faces=("+x", "-x", "+y", "-y"), corner=0.03, shrink=0.0)
        gp.finish()
    else:
        hand = M.Geo()
        for k, (x, y) in enumerate(((-0.05, 0.03), (0.0, 0.04), (0.05, 0.03), (0.0, -0.05))):
            hand.box(T((x, y, 0.58)), (0.035, 0.035, 0.14)).box(T((x, y * 0.6, 0.7)) @ Matrix.Rotation(0.5 * (1 if y > 0 else -1), 4, "X"), (0.03, 0.03, 0.12))
        hand.box(T((0, 0, 0.5)), (0.16, 0.1, 0.06))
        hand.to_object("Hand", "frame", arm["fore"])
for side, leg in legs.items():
    sx = -1 if side == "L" else 1
    thigh, shin = leg["links"]
    M.attach(M.place("bearing", f"HipBearing{side}", mat="machine", r=0.17, t=0.06, bolts=10), "mount", leg["yoke"], M.outer(leg["yoke"], "hub_l", "hub_r", (sx, 0, 0)))
    for k, s in enumerate(("hub_l", "hub_r")):
        M.attach(M.place("bearing", f"Knee{side}{k}", mat="machine", r=0.11, t=0.04, bolts=8), "mount", thigh, s)
    for link, (L, w, d), tag in ((thigh, LINKS[0], "Thigh"), (shin, LINKS[1], "Shin")):
        lp = M.Plates(f"{tag}{side}Box", link, **K)
        lp.housing((0, 0.02, 0.5 * L), (w + 0.16, d + 0.18, 0.62 * L), faces=("+y", "+x", "-x"), corner=0.04, shrink=0.01, split={"+y": (1, 2), "+x": (1, 2), "-x": (1, 2)})
        lp.plate(F((0, 0.5 * d + 0.12, 0.03), (0, 1, -0.2), (0, 0, 1)), (0.2, 0.2), corner=0.04)
        lp.finish()
    fw, fl, fd = CFG["foot"]
    ft = M.Plates(f"Foot{side}Box", leg["foot"], thickness=0.03, chamfer=0.01, standoff=0.012, bolt_r=0.007)
    for x, rz, y in ((-0.3 * fw, 11, 0.4), (0.3 * fw, -11, 0.4), (0.0, 0, 0.52)):
        ft.plate(F((x, y * fl, 0.44 * fd), (0, 0.3, -1), (0, 1, 0)) @ Matrix.Rotation(math.radians(-rz), 4, "Z"), (0.3 * fw, 0.42 * fl), corner=(0, 0, 0.03, 0.03))
    ft.finish()
M.ground(pel)
M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal"})
for side, leg in legs.items():
    thigh, shin = leg["links"]
    M.hose_bundle(f"KneeHose{side}", M.sockets(thigh)["back_b"], M.sockets(shin)["back_a"], 3, 0.012)
    M.hose_bundle(f"HipHose{side}", M.sockets(leg["yoke"])["back"], M.sockets(thigh)["back_a"], 2, 0.012)
print("RAMS", {k: sum(r is not None for r in v["rams"]) for k, v in legs.items()})
M.field_finale("r3", t0, hero=(28.0, 4.0), rear=(180.0, 6.0))
