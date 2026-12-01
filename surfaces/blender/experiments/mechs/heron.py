"""HERON: a digitigrade scout walker. Off-white plates on a dark frame, one orange accent.
Design language: long reverse-jointed legs, big thigh fairings, a forward-slung pod open at nose and tail."""
import os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
from mathutils import Matrix, Vector
import bpy

QUICK = os.environ.get("MECH_QUICK")
t0 = time.time()
M.setup()
W, A = "plate_white", "accent"

pel = M.place("pelvis", "Pelvis", span=1.5, ring_r=0.2, top_r=0.32, depth=0.55, height=0.36)
legs = {}
for side, psock, rolls, yaw in (("L", "hip_l", (58, -108, 78), 6), ("R", "hip_r", (22, -92, 52), -8)):
    legs[side] = M.leg(f"Leg{side}", pel, psock, [(1.25, 0.36, 0.38), (1.45, 0.3, 0.3), (1.05, 0.26, 0.24)], rolls, yaw=yaw, pin_r=0.06, hip_r=0.2,
                       yoke=(0.55, 0.36, 0.38), foot=(0.66, 1.0, 0.36), bore=0.06, slew_roll=180 if side == "L" else 0, plant_z=legs["L"]["sole_z"] if legs else None)

waist = M.attach(M.place("slew_ring", "Waist", mat="machine", r=0.32, height=0.14, bolts=24, teeth=72), "base", pel, "top")
core = M.attach(M.place("chassis", "Core", width=1.0, depth=0.9, height=1.0, ring_r=0.32, top_r=0.14, side_r=0.15, shoulder=0.55), "bottom", waist, "top", -10)

# --- the pod: a closed loft along the fore-aft axis, open at nose and tail ------------------------------------
AX = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))  # (across, up, along) -> chassis (x, y, z)
stations = [(-1.05, 0.95, 0.8, 0.62), (-0.6, 1.5, 1.3, 0.62), (0.25, 1.62, 1.42, 0.6), (0.95, 1.36, 1.05, 0.5), (1.6, 0.9, 0.62, 0.36), (1.95, 0.6, 0.4, 0.3)]
rings = [M.superellipse(w, h, 8, 2.6, z=along, y=up, start=3.14159 / 8) for along, w, h, up in stations]
M.shell("Pod", rings, core, closed=True, thickness=0.06, levels=3, mat=W, ring_crease={2: 0.55, 3: 0.4}, col_crease={0: 0.82, 3: 0.82, 4: 0.82, 7: 0.82}, to_host=AX, inside=(0, 0.2, 0.6))
M.recess("Pod", (0, 0, -2), (0, 0, 1), (1.0, 1.0), shape="cyl")                                    # waist opening
for s in (-1, 1):
    M.recess("Pod", (3 * s, 0, 0.55), (-s, 0, 0), (0.62, 0.62), shape="cyl")                        # shoulder openings
    M.recess("Pod", (3 * s, -0.62, 0.72), (-s, 0, 0), (0.42, 0.5), shape="box")                    # flank bays: frame shows
    M.recess("Pod", (3 * s, 0.95, 0.62), (-s, 0, 0), (0.5, 0.045), depth=0.03, count=(1, 4), pitch=(0, 0.09), shape="slot")  # gills
    M.recess("Pod", (0.42 * s, 0.4, 3), (0, 0, -1), (0.05, 0.42), count=(4, 1), pitch=(0.085, 0), up=(0, 1, 0), shape="slot")  # roof vents
M.recess("Pod", (0, -0.35, 3), (0, 0, -1), (0.7, 0.5), up=(0, 1, 0))                                # dorsal bay over the tanks
visor = M.recess("Pod", (0, 1.25, 3), (0, 0, -1), (0.66, 0.12), depth=0.045, shape="slot", up=(0, 1, 0))     # visor recess
M.slab_cut("Pod", (0, 0.72, 0), (0, 1, 0.18), 0.022)
M.slab_cut("Pod", (0, -0.86, 0), (0, 1, -0.1), 0.022)
M.ribs("Pod", [((0, y, 0), (0, 1, 0)) for y in (-0.9, -0.45, 0.42, 0.9, 1.4)], standoff=0.1, depth=0.11, longerons=(0.07, 0.19, 0.31, 0.44, 0.56, 0.69, 0.81, 0.93))
M.finish("Pod")
for k, x in enumerate((-0.2, 0.0, 0.2)):
    lens = M.place("sensor", f"Eye{k}", mat="machine", r=0.035 if x else 0.045)
    M.seat_loose(lens, "mount", core, visor @ Matrix.Translation((x, 0, 0.0)))
    glass = M.Geo().cylinder(Matrix.Translation((0, 0, 0.03)), 0.028, 0.02, 20).to_object(f"Eye{k}.glass", "glow", lens)

# --- what fills the pod: tanks through the dorsal bay, a radiator in the tail, vents in the flank bays ---------
back = M.local_sockets(core)["back"]
tanks = []
for k, x in enumerate((-0.24, 0.24)):
    tank = M.place("tank", f"Tank{k}", kit="mechanical", mat="accent" if k == 0 else "machine", radius=0.2, length=0.95)
    M.seat_loose(tank, "saddle", core, back @ Matrix.Translation((x, -0.1, 0)))
    tanks.append(tank)
rad = M.place("radiator_stack", "TailRadiator", kit="mechanical", mat="machine", fins=22, fin_w=0.6, fin_h=0.3, pitch=0.022)
M.seat_loose(rad, "base", core, M.frame_at((0, -0.52, 0.2), (0, 0, 1), (0, 1, 0)), 90)
struct = M.Geo()
for s in (-1, 1):                       # a truss each side from the frame's posts aft to the tail, with gussets
    struct.truss((0.42 * s, -0.45, 0.15), (0.3 * s, -1.0, 0.3), (0, 0, 1), 0.5, 3, 0.045, 0.014)
    struct.gusset((0.42 * s, -0.45, 0.15), (0, -1, 0), (0, 0, 1), 0.2)
    struct.beam((0.42 * s, 0.45, 0.94), (0.3 * s, 1.5, 0.5), "I", 0.07, 0.11, 0.012, (0, 0, 1))   # nose spars
    struct.beam((0.42 * s, 0.45, 0.06), (0.3 * s, 1.5, 0.3), "C", 0.06, 0.1, 0.012, (0, 0, 1))
struct.beam((-0.3, 1.5, 0.4), (0.3, 1.5, 0.4), "box", 0.08, 0.26, 0, (0, 1, 0))
for s in (-1, 1):
    struct.rod((0.3 * s, -0.7, 1.25), (0.42 * s, -1.25, 2.3), 0.012)          # whip aerials
    struct.rod((0.3 * s, -0.7, 1.1), (0.3 * s, -0.7, 1.3), 0.03)
struct.to_object("Core.structure", "frame", core)
grille = M.place("vent", "NoseGrille", kit="mechanical", mat="machine", width=0.52, height=0.3, depth=0.12, slats=7, tilt=30)
M.seat_loose(grille, "back", core, M.frame_at((0, 1.82, 0.31), (0, 1, 0), (0, 0, 1)))
chin = M.place("barrel", "ChinGun", mat="machine", r=0.05, length=0.9, fins=8)
M.seat_loose(chin, "mount", core, M.frame_at((0, 1.5, 0.12), (0, 1, -0.12), (0, 0, 1)))
# the pelvis is where things connect: accumulators, a vent, a skirt plate each side
front, rear = M.local_sockets(pel)["front"], M.local_sockets(pel)["back"]
for k, x in enumerate((-0.42, -0.2, 0.2, 0.42)):
    acc = M.place("ribbed_cylinder", f"Accumulator{k}", kit="mechanical", mat="machine" if k % 3 else "brass", radius=0.085, length=0.42, ribs=6, rib_depth=0.012, rib_width=0.012)
    M.seat_loose(acc, "end_a", pel, M.frame_at((x, 0.3, 0.02), (0, 0.25, 1), (0, 1, 0)))
pv = M.place("vent", "PelvisVent", kit="mechanical", mat="machine", width=0.7, height=0.26, depth=0.1, slats=6)
M.seat_loose(pv, "back", pel, rear)
M.shell("Codpiece", [M.arc(0.5, 0.2, 20, 160, 5, z=z, y=y, power=4.0) for z, y in ((-0.25, 0.12), (0.1, 0.22), (0.42, 0.2))], pel, closed=False, thickness=0.05, levels=3, mat=W, inside=(0, 0, 0.1), ring_crease={1: 0.7})
M.recess("Codpiece", (0, 3, 0.2), (0, -1, 0), (0.5, 0.05), count=(1, 2), pitch=(0, 0.1), shape="slot")
M.ribs("Codpiece", [((x, 0, 0), (1, 0, 0)) for x in (-0.3, 0.3)], standoff=0.07, depth=0.06, thickness=0.012)
M.finish("Codpiece")

# --- gun arms: shoulder slew (elevation), one hinge (fold) --------------------------------------------------------
for side, sock, fold in (("L", "left", 86), ("R", "right", -86)):
    sl = M.attach(M.place("slew_ring", f"Shoulder{side}", mat="machine", r=0.15, height=0.09, bolts=12, teeth=36), "base", core, sock, 90)
    yk = M.attach(M.place("yoke", f"ArmYoke{side}", ring_r=0.15, drop=0.42, width=0.26, depth=0.26, pin_r=0.045), "base", sl, "top", 8 if side == "L" else -4)
    wr = M.attach(M.place("wrist", f"Wrist{side}", ring_r=0.13, drop=0.38, width=0.26, pin_r=0.045), "tongue", yk, "clevis", fold)
    gun = M.attach(M.place("barrel", f"Gun{side}", mat="machine", r=0.13, length=1.9, fins=12), "mount", wr, "face", 0)
    rings = [M.superellipse(w, w, 8, 5.0, z=z, start=3.14159 / 8) for z, w in ((-0.08, 0.5), (0.2, 0.56), (0.62, 0.52), (0.86, 0.4))]
    M.shell(f"GunShroud{side}", rings, gun, thickness=0.04, mat=W, ring_crease={1: 0.6, 2: 0.6})
    for a in range(4):
        d = Vector((1, 0, 0)) @ Matrix.Rotation(a * 1.5708 + 0.7854, 3, "Z")
        M.recess(f"GunShroud{side}", d * 2 + Vector((0, 0, 0.42)), -d, (0.11, 0.32), shape="slot")
    M.ribs(f"GunShroud{side}", [((0, 0, z), (0, 0, 1)) for z in (0.12, 0.42, 0.7)], standoff=0.06, depth=0.05, thickness=0.01, post_r=0.008)
    M.finish(f"GunShroud{side}")

# --- leg armor ---------------------------------------------------------------------------------------------------
for side, L in legs.items():
    thigh, shin, tarsus = L["links"]
    name = f"Thigh{side}"
    M.shell(name, M.wrap_rings((-0.28, 0.2, 0.75, 1.12), (0.4, 0.44, 0.36, 0.27), (0.5, 0.56, 0.42, 0.3), -50, 230, 9, 4.0, y_list=(0.06, 0.1, 0.05, 0.0)), thigh,
            closed=False, thickness=0.055, levels=3, mat=W, inside=(0, 0, 0.5), ring_crease={1: 0.6, 2: 0.3}, col_crease={2: 0.45, 6: 0.45})
    for s in (-1, 1):
        M.recess(name, (2 * s, 0.05, 0.42), (-s, 0, 0), (0.2, 0.52), shape="slot")                 # side windows onto the girder
        M.recess(name, (2 * s, 0.1, -0.02), (-s, 0, 0), (0.3, 0.3), depth=0.025, shape="cyl")       # hip boss recess
    M.recess(name, (0, 2, 0.3), (0, -1, 0), (0.3, 0.04), depth=0.03, count=(1, 5), pitch=(0, 0.075), shape="slot")
    M.slab_cut(name, (0, 0, 0.72), (0, 0.35, 1), 0.02)
    M.ribs(name, [((0, 0, z), (0, 0, 1)) for z in (0.0, 0.3, 0.6, 0.95)], standoff=0.085, depth=0.08, longerons=(0.12, 0.5, 0.88))
    M.finish(name)
    name = f"Shin{side}"
    M.shell(name, M.wrap_rings((0.2, 0.55, 1.0, 1.32), (0.25, 0.3, 0.27, 0.2), (0.26, 0.34, 0.3, 0.2), 10, 170, 6, 4.0, turn=180), shin,
            closed=False, thickness=0.045, levels=3, mat=W, inside=(0, 0, 0.7), ring_crease={1: 0.6}, col_crease={1: 0.5, 4: 0.5})
    M.recess(name, (0, -2, 0.75), (0, 1, 0), (0.16, 0.42), shape="slot")
    M.slab_cut(name, (0, 0, 0.45), (0, -0.3, 1), 0.018)
    M.ribs(name, [((0, 0, z), (0, 0, 1)) for z in (0.36, 0.8, 1.2)], standoff=0.07, depth=0.06, longerons=(0.2, 0.8))
    M.finish(name)
    name = f"Tarsus{side}"
    M.shell(name, M.wrap_rings((0.18, 0.5, 0.9), (0.2, 0.23, 0.2), (0.2, 0.26, 0.2), 20, 160, 5, 4.0), tarsus,
            closed=False, thickness=0.04, levels=3, mat=A, inside=(0, 0, 0.5), ring_crease={1: 0.6})
    M.recess(name, (0, 2, 0.52), (0, -1, 0), (0.12, 0.3), shape="slot")
    M.ribs(name, [((0, 0, z), (0, 0, 1)) for z in (0.3, 0.75)], standoff=0.06, depth=0.045, thickness=0.01, post_r=0.008)
    M.finish(name)

M.ground(pel)
print("legs", {k: [r.name if r else None for r in v["rams"]] for k, v in legs.items()})

# --- hoses: tank ports to the frame, bundles across every joint ---------------------------------------------------
for k, tank in enumerate(tanks):
    port = M.sockets(tank)["port_a"]
    target = M.sockets(pel)["back"] @ Matrix.Translation(((-0.3, 0.3)[k], 0, 0))
    M.hose(f"TankFeed{k}", port.translation, port.col[2].xyz, target.translation, target.col[2].xyz, 0.03, mat="rubber", stiffness=0.45)
for side, L in legs.items():
    thigh, shin, tarsus = L["links"]
    out = "side_r" if side == "L" else "side_l"
    chainparts = [L["yoke"], thigh, shin, tarsus]
    for i in range(len(chainparts) - 1):
        a, b = M.sockets(chainparts[i]), M.sockets(chainparts[i + 1])
        fa = a["back"] if i == 0 else a[out] @ Matrix.Translation((0, 0.2 * (chainparts[i]["kit_params"] and 1), 0))
        fb = b[out] @ Matrix.Translation((0, -0.2, 0))
        M.hose_bundle(f"Hose{side}{i}", fa, fb, 3, 0.016, sag=0.0)
    f = M.sockets(tarsus)[out] @ Matrix.Translation((0, 0.2, 0))
    g = M.sockets(L["foot"])["heel" if L["rams"][-1] is None or "instep" in str(L["rams"][-1]) else "instep"]
    M.hose_bundle(f"Hose{side}F", f, g, 2, 0.014)

for side, L in legs.items():     # toe caps
    name = f"Toe{side}"
    M.shell(name, [M.arc(0.37, 0.26, 0, 180, 5, z=z, y=y, power=5.0) for z, y in ((0.1, 0.3), (0.25, 0.4), (0.37, 0.42))], L["foot"], closed=False, thickness=0.04, levels=3, mat=W, inside=(0, 0.3, 0.3), ring_crease={1: 0.7})
    M.finish(name)
print("build s", round(time.time() - t0, 1))
M.finale("heron", t0)
