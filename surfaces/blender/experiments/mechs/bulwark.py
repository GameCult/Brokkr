"""BULWARK: a heavy assault frame. Graphite plates hung on an exposed truss, one yellow accent.
Design language: boxy faceted plates with wide panel breaks, an open back full of structure, a cannon arm and a shield arm."""
import os, sys, time, math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
P, A = "plate_grey", "accent_yellow"

pel = M.place("pelvis", "Pelvis", span=1.7, ring_r=0.28, top_r=0.4, depth=0.75, height=0.45)
legs = {}
for side, psock, rolls, yaw in (("L", "hip_l", (30, -48), 14), ("R", "hip_r", (-12, -16), -14)):
    legs[side] = M.leg(f"Leg{side}", pel, psock, [(1.3, 0.5, 0.5), (1.35, 0.44, 0.46)], rolls, yaw=yaw, pin_r=0.09, hip_r=0.28, hip_h=0.13,
                       yoke=(0.62, 0.5, 0.5), foot=(0.85, 1.25, 0.42), bore=0.09, slew_roll=180 if side == "L" else 0, plant_z=legs["L"]["sole_z"] if legs else None)
waist = M.attach(M.place("slew_ring", "Waist", mat="machine", r=0.4, height=0.16, bolts=28, teeth=84), "base", pel, "top")
core = M.attach(M.place("chassis", "Core", width=1.7, depth=1.1, height=1.6, ring_r=0.4, top_r=0.2, side_r=0.26, shoulder=0.78), "bottom", waist, "top", 12)

# --- cuirass: one wrap round front and flanks, open at the back; broken into plates by slab cuts -----------------
zs, rxs, rys = (0.42, 0.8, 1.25, 1.66, 1.86), (0.86, 1.0, 1.16, 1.14, 0.9), (0.72, 0.84, 0.95, 0.9, 0.62)
M.shell("Cuirass", M.wrap_rings(zs, rxs, rys, -22, 202, 9, 7.0), core, closed=False, thickness=0.075, levels=3, mat=P, inside=(0, 0, 1.1),
        ring_crease={1: 0.75, 2: 0.5, 3: 0.8}, col_crease={2: 0.8, 6: 0.8})
for s in (-1, 1):
    M.recess("Cuirass", (4 * s, 0, 1.25), (-s, 0, 0), (0.86, 0.86), shape="cyl")                      # shoulder openings
    M.recess("Cuirass", (0.52 * s, 4, 1.42), (0, -1, 0), (0.42, 0.26), depth=0.035)                    # chest recesses
    M.recess("Cuirass", (0.52 * s, 4, 0.72), (0, -1, 0), (0.07, 0.34), count=(4, 1), pitch=(0.12, 0), shape="slot")  # belly louvres, through
    M.recess("Cuirass", (4 * s, 0.1, 0.72), (-s, 0, 0), (0.5, 0.3), shape="box")                       # flank bays
    M.slab_cut("Cuirass", (0.98 * s, 0, 0), (1, 0.0, 0.12 * s), 0.04)                                 # flank breaks
vent_floor = M.recess("Cuirass", (0, 4, 1.1), (0, -1, 0), (0.5, 0.34), depth=0.04)
M.slab_cut("Cuirass", (0, 0, 0.98), (0, 0.1, 1), 0.045)                                              # belt line
M.slab_cut("Cuirass", (0, 0, 0), (1, 0, 0), 0.03)                                                    # sternum split
M.ribs("Cuirass", [((0, 0, z), (0, 0, 1)) for z in (0.55, 0.9, 1.08, 1.5, 1.75)], standoff=0.13, depth=0.13, thickness=0.018, post_r=0.014,
       longerons=(0.06, 0.2, 0.36, 0.5, 0.64, 0.8, 0.94), longeron=("T", 0.07, 0.07, 0.01))
M.finish("Cuirass")
cv = M.place("vent", "ChestVent", kit="mechanical", mat="machine", width=0.46, height=0.3, depth=0.08, slats=8, tilt=40)
M.seat_loose(cv, "back", core, vent_floor)
for s in (-1, 1):
    badge = M.Geo().box(Matrix.Translation((0.52 * s, 0.86, 1.42)), (0.3, 0.02, 0.14)).to_object(f"Badge{s}", A, core)

# --- the open back: truss, tanks, radiators, spars ---------------------------------------------------------------
st = M.Geo()
for s in (-1, 1):
    st.truss((0.72 * s, -0.5, 0.1), (0.72 * s, -0.5, 1.55), (0, -1, 0), 0.42, 5, 0.06, 0.018)
    st.gusset((0.72 * s, -0.5, 0.1), (0, -1, 0), (0, 0, 1), 0.28, 0.016)
    st.gusset((0.72 * s, -0.5, 1.55), (0, -1, 0), (0, 0, -1), 0.28, 0.016)
    st.beam((0.72 * s, -0.92, 1.55), (0.72 * s, 0.5, 1.75), "I", 0.09, 0.14, 0.014, (0, 0, 1))
for z in (0.1, 0.82, 1.55):
    st.beam((-0.72, -0.92, z), (0.72, -0.92, z), "C", 0.08, 0.12, 0.014, (0, -1, 0))
st.truss((-0.72, -0.92, 0.82), (0.72, -0.92, 0.82), (0, 0, 1), 0.73, 4, 0.05, 0.016)
st.to_object("Core.backframe", "frame", core)
back = M.local_sockets(core)["back"]
tanks = []
for k, x in enumerate((-0.36, 0.36)):
    tank = M.place("tank", f"Tank{k}", kit="mechanical", mat=A if k else "machine", radius=0.2, length=1.25)
    M.seat_loose(tank, "saddle", core, back @ Matrix.Translation((x, 0.0, -0.05)))
    tanks.append(tank)
for k, x in enumerate((-0.36, 0.36)):
    rad = M.place("radiator_stack", f"Radiator{k}", kit="mechanical", mat="machine", fins=20, fin_w=0.5, fin_h=0.24, pitch=0.022)
    M.seat_loose(rad, "base", core, M.frame_at((x, -0.2, 1.62), (0, -0.5, 1), (0, 1, 0)), 90)

# --- head: neck slew, a nod hinge, a low helmet --------------------------------------------------------------------
neck = M.attach(M.place("slew_ring", "Neck", mat="machine", r=0.2, height=0.07, bolts=12, teeth=40), "base", core, "top", -18)
nod = M.attach(M.place("yoke", "NeckYoke", ring_r=0.2, drop=0.26, width=0.3, depth=0.26, pin_r=0.04), "base", neck, "top")
skull = M.attach(M.place("link", "Skull", length=0.34, width=0.3, depth=0.26, pin_r=0.04), "tongue", nod, "clevis", 8)
rings = [M.superellipse(w, d, 8, 6.0, z=z, y=y, start=math.pi / 8) for z, w, d, y in ((-0.2, 0.62, 0.7, 0.0), (0.1, 0.7, 0.86, 0.04), (0.34, 0.62, 0.78, 0.02), (0.5, 0.36, 0.5, -0.04))]
M.shell("Helm", rings, skull, thickness=0.05, levels=3, mat=P, ring_crease={1: 0.8, 2: 0.8}, col_crease={1: 0.6, 2: 0.6}, inside=(0, 0, 0.15))
slit = M.recess("Helm", (0, 3, 0.2), (0, -1, 0), (0.46, 0.07), depth=0.04, shape="slot")
M.recess("Helm", (0, -3, 0.12), (0, 1, 0), (0.4, 0.3))
for s in (-1, 1):
    M.recess("Helm", (3 * s, 0.05, 0.16), (-s, 0, 0), (0.05, 0.2), count=(3, 1), pitch=(0.09, 0), shape="slot")
M.finish("Helm")
for k, x in enumerate((-0.13, 0.0, 0.13)):
    lens = M.seat_loose(M.place("sensor", f"Eye{k}", mat="machine", r=0.028), "mount", skull, slit @ Matrix.Translation((x, 0, 0)))
    M.Geo().cylinder(Matrix.Translation((0, 0, 0.026)), 0.022, 0.016, 16).to_object(f"Eye{k}.glass", "glow", lens)

# --- arms: shoulder slew (swing), abduction hinge, humeral slew (twist), elbow hinge --------------------------------
arms = {}
for side, sock, sx in (("L", "left", -1), ("R", "right", 1)):
    sl = M.attach(M.place("slew_ring", f"Shoulder{side}", mat="machine", r=0.26, height=0.12, bolts=18, teeth=60), "base", core, sock, 90)
    yk = M.attach(M.place("yoke", f"ShoulderYoke{side}", ring_r=0.26, drop=0.5, width=0.44, depth=0.46, pin_r=0.08), "base", sl, "top")
    M.aim_roll(yk, (1, 0, 0), (0, 1, 0.25 if side == "R" else -0.2))                    # pin fore-aft, tilted by the swing
    up = M.attach(M.place("wrist", f"UpperArm{side}", ring_r=0.2, drop=0.62, width=0.44, pin_r=0.08), "tongue", yk, "clevis")
    M.aim_roll(up, (0, 0, 1), (0.28 * sx, 0.25 if side == "R" else -0.2, -1))
    tw = M.attach(M.place("slew_ring", f"Twist{side}", mat="machine", r=0.2, height=0.09, bolts=14, teeth=44), "base", up, "face")
    ey = M.attach(M.place("yoke", f"ElbowYoke{side}", ring_r=0.2, drop=0.4, width=0.38, depth=0.38, pin_r=0.07), "base", tw, "top")
    M.aim_roll(ey, (1, 0, 0), (1, 0.0, 0))                                               # elbow pin across the body
    fore = M.attach(M.place("link", f"Forearm{side}", length=0.95, width=0.38, depth=0.38, pin_r=0.07), "tongue", ey, "clevis")
    M.aim_roll(fore, (0, 0, 1), (0, 1, -0.25) if side == "R" else (0.1, 1, 0.35))
    hand = M.attach(M.place("wrist", f"Hand{side}", ring_r=0.2 if side == "R" else 0.16, drop=0.36, width=0.38, pin_r=0.07), "tongue", fore, "clevis", 0)
    M.joint_ram(f"Elbow{side}", ey, fore, float(fore["kit_roll"]), 0.07, a_is_link=False)
    arms[side] = dict(slew=sl, yoke=yk, upper=up, twist=tw, elbow=ey, fore=fore, hand=hand)
    # pauldron: a wrap over the shoulder yoke, centred on world up
    c = M.up_angle(yk)
    name = f"Pauldron{side}"
    M.shell(name, M.wrap_rings((-0.2, 0.12, 0.55, 0.86), (0.66, 0.76, 0.72, 0.5), (0.66, 0.76, 0.72, 0.5), c - 118, c + 118, 9, 6.0), yk, closed=False,
            thickness=0.07, levels=3, mat=P, inside=(0, 0, 0.3), ring_crease={1: 0.8, 2: 0.6}, col_crease={2: 0.7, 6: 0.7})
    d = Vector((math.cos(math.radians(c)), math.sin(math.radians(c)), 0))
    M.recess(name, d * 3 + Vector((0, 0, 0.34)), -d, (0.34, 0.06), count=(1, 3), pitch=(0, 0.11), shape="slot", up=(0, 0, 1))
    M.slab_cut(name, (0, 0, 0.6), (0, 0, 1), 0.035)
    M.ribs(name, [((0, 0, z), (0, 0, 1)) for z in (0.0, 0.34, 0.72)], standoff=0.1, depth=0.09, thickness=0.016, longerons=(0.1, 0.3, 0.5, 0.7, 0.9))
    M.finish(name)
    # forearm guard
    name = f"Vambrace{side}"
    c = M.up_angle(fore, (sx, 0, 0.3))
    M.shell(name, M.wrap_rings((0.16, 0.5, 0.9), (0.34, 0.38, 0.33), (0.34, 0.38, 0.33), c - 95, c + 95, 7, 7.0), fore, closed=False, thickness=0.05, levels=3,
            mat=P if side == "R" else A, inside=(0, 0, 0.5), ring_crease={1: 0.8})
    d = Vector((math.cos(math.radians(c)), math.sin(math.radians(c)), 0))
    M.recess(name, d * 3 + Vector((0, 0, 0.52)), -d, (0.14, 0.4), shape="slot")
    M.ribs(name, [((0, 0, z), (0, 0, 1)) for z in (0.3, 0.75)], standoff=0.07, depth=0.06, thickness=0.012)
    M.finish(name)
cannon = M.attach(M.place("barrel", "Cannon", mat="machine", r=0.2, length=2.6, fins=14), "mount", arms["R"]["hand"], "face")
M.shell("CannonJacket", [M.superellipse(w, w, 8, 8.0, z=z, start=math.pi / 8) for z, w in ((-0.1, 0.7), (0.35, 0.78), (0.95, 0.7), (1.2, 0.5))], cannon, thickness=0.05, mat=P,
        ring_crease={1: 0.8, 2: 0.8})
for a in range(4):
    d = Vector((1, 0, 0)) @ Matrix.Rotation(a * math.pi / 2, 3, "Z")
    M.recess("CannonJacket", d * 2 + Vector((0, 0, 0.62)), -d, (0.2, 0.42), shape="slot")
M.ribs("CannonJacket", [((0, 0, z), (0, 0, 1)) for z in (0.1, 0.62, 1.05)], standoff=0.08, depth=0.07, thickness=0.012)
M.finish("CannonJacket")
ram_head = M.attach(M.place("barrel", "Breacher", mat="machine", r=0.16, length=0.7, fins=8), "mount", arms["L"]["hand"], "face")
# shield: a slab plate on the left forearm's outer face, on a truss
fore = arms["L"]["fore"]
c = math.radians(M.up_angle(fore, (-1, 0, 0.1)))
out, along, tang = Vector((math.cos(c), math.sin(c), 0)), Vector((0, 0, 1)), Vector((-math.sin(c), math.cos(c), 0))
base = out * 0.62 + along * 0.45
grid = [[base + tang * u + along * v + out * (0.1 - 0.16 * abs(u) ** 2 - 0.03 * abs(v)) for u in (-0.75, -0.4, 0, 0.4, 0.75)] for v in (-1.0, -0.4, 0.3, 0.95, 1.3)]
M.shell("Shield", grid, fore, closed=False, thickness=0.07, levels=3, mat=P, inside=(0, 0, 0.45), ring_crease={1: 0.6, 3: 0.8}, col_crease={1: 0.7, 3: 0.7})
M.recess("Shield", base + out * 3 + along * 0.1, -out, (0.5, 0.12), up=along, count=(1, 3), pitch=(0, 0.22), depth=0.03, shape="slot")
M.recess("Shield", base + out * 3 - along * 0.62, -out, (0.26, 0.26), up=along, shape="cyl")
M.slab_cut("Shield", base + along * 0.62, along + tang * 0.25, 0.04)
M.ribs("Shield", [(base + along * v, along) for v in (-0.7, -0.15, 0.45, 1.0)], standoff=0.11, depth=0.1, thickness=0.016, longerons=(0.15, 0.5, 0.85), longeron=("I", 0.06, 0.08, 0.01))
M.finish("Shield")
sg = M.Geo()
for v in (-0.1, 0.5):
    sg.truss(along * (0.45 + v) + out * 0.2 - tang * 0.12, along * (0.45 + v) + out * 0.5 - tang * 0.12, tang, 0.24, 2, 0.04, 0.014)
sg.to_object("Shield.mount", "frame", fore)
M.Geo().box(M.frame_at(base + out * 0.1 + along * 1.05, out, along), (0.9, 0.12, 0.012)).to_object("Shield.stripe", A, fore)

# --- leg armor: boxy cuisses and greaves, yellow knee caps ----------------------------------------------------------
for side, L in legs.items():
    thigh, shin = L["links"]
    name = f"Cuisse{side}"
    M.shell(name, M.wrap_rings((-0.1, 0.4, 0.95, 1.15), (0.5, 0.56, 0.5, 0.42), (0.52, 0.6, 0.52, 0.42), -35, 215, 9, 7.0), thigh, closed=False, thickness=0.07, levels=3, mat=P,
            inside=(0, 0, 0.5), ring_crease={1: 0.8, 2: 0.6}, col_crease={2: 0.8, 6: 0.8})
    for s in (-1, 1):
        M.recess(name, (3 * s, 0, 0.5), (-s, 0, 0), (0.26, 0.56), shape="slot")
    M.recess(name, (0, 3, 0.36), (0, -1, 0), (0.4, 0.05), depth=0.035, count=(1, 4), pitch=(0, 0.1), shape="slot")
    M.slab_cut(name, (0, 0, 0.78), (0, 0.2, 1), 0.04)
    M.ribs(name, [((0, 0, z), (0, 0, 1)) for z in (0.08, 0.45, 0.7, 1.02)], standoff=0.1, depth=0.09, thickness=0.016, longerons=(0.1, 0.36, 0.64, 0.9))
    M.finish(name)
    name = f"Greave{side}"
    M.shell(name, M.wrap_rings((0.25, 0.6, 1.05, 1.3), (0.4, 0.5, 0.46, 0.4), (0.42, 0.52, 0.5, 0.46), -20, 200, 7, 7.0), shin, closed=False, thickness=0.06, levels=3, mat=P,
            inside=(0, 0, 0.7), ring_crease={1: 0.8}, col_crease={1: 0.7, 5: 0.7})
    for s in (-1, 1):
        M.recess(name, (3 * s, 0, 0.8), (-s, 0, 0), (0.22, 0.5), shape="slot")
    M.slab_cut(name, (0, 0, 0.52), (0, -0.25, 1), 0.035)
    M.ribs(name, [((0, 0, z), (0, 0, 1)) for z in (0.4, 0.8, 1.18)], standoff=0.09, depth=0.08, thickness=0.014, longerons=(0.15, 0.5, 0.85))
    M.finish(name)
    name = f"Knee{side}"
    M.shell(name, [M.arc(0.3, 0.36, 15, 165, 5, z=z, y=y, power=5.0) for z, y in ((-0.22, 0.1), (0.0, 0.2), (0.22, 0.1))], shin, closed=False, thickness=0.05, levels=3, mat=A,
            inside=(0, 0, 0), ring_crease={1: 0.8})
    M.finish(name)
    name = f"Sabaton{side}"
    M.shell(name, [M.arc(0.5, 0.5, -10, 190, 7, z=z, y=y, power=6.0) for z, y in ((0.02, 0.45), (0.24, 0.6), (0.4, 0.68))], L["foot"], closed=False, thickness=0.05, levels=3, mat=P,
            inside=(0, 0.3, 0.3), ring_crease={1: 0.8})
    M.finish(name)

M.ground(pel)
# --- hoses ---------------------------------------------------------------------------------------------------------
for k, tank in enumerate(tanks):
    port = M.sockets(tank)["port_b"]
    arm = arms["L" if k == 0 else "R"]
    target = M.sockets(arm["yoke"])["back"]
    M.hose(f"TankFeed{k}", port.translation, port.col[2].xyz, target.translation, target.col[2].xyz, 0.035, stiffness=0.5)
    low = M.sockets(tank)["port_a"]
    tp = M.sockets(pel)["back"] @ Matrix.Translation(((0.3, -0.3)[k], 0, 0))
    M.hose(f"TankDrain{k}", low.translation, low.col[2].xyz, tp.translation, tp.col[2].xyz, 0.035, stiffness=0.4)
for side, arm in arms.items():
    a = M.sockets(arm["elbow"])["back"]
    b = M.sockets(arm["fore"])["back_b"]
    M.hose_bundle(f"ArmHose{side}", a, b, 3, 0.02)
for side, L in legs.items():
    thigh, shin = L["links"]
    out = "side_r" if side == "L" else "side_l"
    a = M.sockets(L["yoke"])["back"]
    b = M.sockets(thigh)[out] @ Matrix.Translation((0, -0.15, 0))
    M.hose_bundle(f"HipHose{side}", a, b, 3, 0.022)
    a = M.sockets(thigh)["back_b"]
    b = M.sockets(shin)["back_a"]
    M.hose_bundle(f"KneeHose{side}", a, b, 4, 0.02)
print("build s", round(time.time() - t0, 1))
M.finale("bulwark", t0, hero=(-32.0, 6.0), quick_views=((-32, 6), (150, 14)))
