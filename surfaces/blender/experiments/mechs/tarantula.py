"""TARANTULA: a four-legged gun platform. Olive faceted plates, sand accents, a low turret between high knees.
Design language: flat facets and hard creases, a skirted hull with leg arches, long shin blades, everything angular."""
import os, sys, time, math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
P, A = "plate_olive", "plate_sand"
AX = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))

deck = M.place("deck", "Deck", span_x=1.9, span_y=1.9, ring_r=0.24, top_r=0.6, thickness=0.36)
legs = {}
poses = {"fl": ((-1, 1.25, 0), (112, -118)), "fr": ((1, 0.8, 0), (104, -96)), "bl": ((-1, -0.8, 0), (118, -128)), "br": ((1, -1.2, 0), (108, -112))}
for tag, (aim, rolls) in poses.items():
    legs[tag] = M.leg(f"Leg.{tag}", deck, f"hip_{tag}", [(1.6, 0.4, 0.4), (2.3, 0.34, 0.34)], rolls, yaw=aim, pin_r=0.07, hip_r=0.24, hip_h=0.12,
                      yoke=(0.5, 0.4, 0.4), foot=(0.8, 0.95, 0.36), bore=0.075, plant_z=-2.5)

# --- hull skirt: a faceted ring round the deck, arched over each hip, open on top for the turret ring -------------
rings = [M.superellipse(w, w, 8, 5.0, z=z, start=math.pi / 8) for z, w in ((-0.12, 3.5), (0.22, 3.7), (0.5, 3.1), (0.6, 2.3))]
M.shell("Skirt", rings, deck, thickness=0.07, levels=3, mat=P, ring_crease={1: 0.85, 2: 0.85}, col_crease={k: 0.75 for k in range(8)}, inside=(0, 0, 0.2))
for sx in (-1, 1):
    for sy in (-1, 1):
        d = Vector((sx, sy, 0)).normalized()
        M.recess("Skirt", d * 5 + Vector((0, 0, 0.0)), -d, (0.8, 0.62), shape="box")                  # leg arches
        M.recess("Skirt", d * 5 + Vector((0, 0, 0.37)), -d, (0.36, 0.05), count=(1, 3), pitch=(0, 0.09), depth=0.035, shape="slot")
    M.recess("Skirt", (5 * sx, 0, 0.1), (-sx, 0, 0), (0.9, 0.2), shape="slot")                        # side windows onto the deck rails
    M.slab_cut("Skirt", (0.55 * sx, 0, 0), (1, 0, 0), 0.035)
front_bay = M.recess("Skirt", (0, 5, 0.37), (0, -1, 0), (0.6, 0.3), depth=0.04)
M.recess("Skirt", (0, -5, 0.1), (0, 1, 0), (0.8, 0.22), shape="slot")
M.slab_cut("Skirt", (0, 0, 0.23), (0, 0, 1), 0.03)
M.ribs("Skirt", [((0, 0, z), (0, 0, 1)) for z in (0.0, 0.4)], standoff=0.11, depth=0.12, thickness=0.018, longerons=tuple((k + 0.5) / 8 for k in range(8)),
       longeron=("I", 0.06, 0.08, 0.01))
M.finish("Skirt")
fv = M.place("vent", "BowVent", kit="mechanical", mat="machine", width=0.56, height=0.26, depth=0.08, slats=6, tilt=35)
M.seat_loose(fv, "back", deck, front_bay)
belly = M.place("tank", "BellyTank", kit="mechanical", mat=A, radius=0.3, length=1.5)
M.seat_loose(belly, "saddle", deck, M.local_sockets(deck)["belly"], 90)
bg = M.Geo()
for s in (-1, 1):
    bg.truss((0.5 * s, -0.8, 0.0), (0.5 * s, 0.8, 0.0), (0, 0, -1), 0.5, 4, 0.05, 0.016)
    bg.gusset((0.5 * s, -0.8, 0.0), (0, 1, 0), (0, 0, -1), 0.25, 0.016)
    bg.gusset((0.5 * s, 0.8, 0.0), (0, -1, 0), (0, 0, -1), 0.25, 0.016)
for y in (-0.8, 0.0, 0.8):
    bg.beam((-0.5, y, -0.5), (0.5, y, -0.5), "C", 0.07, 0.1, 0.012, (0, 0, 1))
bg.to_object("Deck.cradle", "frame", deck)

# --- turret: slew ring (traverse), a frame, a wedge shell open at the mantlet and the bustle --------------------------
ring = M.attach(M.place("slew_ring", "TurretRing", mat="machine", r=0.6, height=0.16, bolts=36, teeth=110), "base", deck, "top")
tur = M.attach(M.place("chassis", "Turret", width=1.3, depth=1.4, height=0.78, ring_r=0.6, top_r=0.16, side_r=0.18, shoulder=0.55), "bottom", ring, "top", 24)
stations = [(-1.25, 1.2, 0.6, 0.44), (-0.6, 1.9, 1.0, 0.44), (0.4, 1.8, 0.94, 0.42), (1.05, 1.15, 0.64, 0.38)]
rings = [M.superellipse(w, h, 8, 6.0, z=along, y=up, start=math.pi / 8) for along, w, h, up in stations]
M.shell("TurretShell", rings, tur, thickness=0.07, levels=3, mat=P, ring_crease={1: 0.85, 2: 0.85}, col_crease={k: 0.7 for k in (0, 3, 4, 7)}, to_host=AX, inside=(0, 0, 0.4))
M.recess("TurretShell", (0, 0, -3), (0, 0, 1), (1.55, 1.55), shape="cyl")                              # ring opening
hatch = M.recess("TurretShell", (-0.42, -0.1, 4), (0, 0, -1), (0.52, 0.52), depth=0.03, shape="cyl", up=(0, 1, 0))
M.recess("TurretShell", (0.35, -0.2, 4), (0, 0, -1), (0.4, 0.5), up=(0, 1, 0))                         # roof bay for the mast
for s in (-1, 1):
    M.recess("TurretShell", (4 * s, -0.1, 0.5), (-s, 0, 0), (0.7, 0.2), shape="slot")
    M.recess("TurretShell", (4 * s, 0.62, 0.48), (-s, 0, 0), (0.04, 0.3), count=(4, 1), pitch=(0.08, 0), depth=0.035, shape="slot")
M.slab_cut("TurretShell", (0, 0.25, 0), (0, 1, 0.2), 0.035)
M.slab_cut("TurretShell", (0, -0.82, 0), (0, 1, -0.15), 0.035)
M.ribs("TurretShell", [((0, y, 0), (0, 1, 0)) for y in (-1.0, -0.45, 0.05, 0.7)], standoff=0.11, depth=0.11, thickness=0.016,
       longerons=tuple((k + 0.5) / 8 for k in range(8)))
M.finish("TurretShell")
M.Geo().cylinder(hatch @ Matrix.Translation((0, 0, 0.012)), 0.22, 0.03, 32).to_object("Hatch", A, tur)
trunnion = M.attach(M.place("lug", "Trunnion", mat="machine", pin_r=0.08, height=0.36, width=0.5), "mount", tur, "front")
cradle = M.attach(M.place("wrist", "Cradle", ring_r=0.2, drop=0.5, width=0.28, pin_r=0.08), "tongue", trunnion, "pivot")
M.aim_roll(cradle, (0, 0, 1), tur.matrix_world.to_3x3() @ Vector((0, 1, 0.16)), 1.0)                 # one hinge: elevation
gun = M.attach(M.place("barrel", "MainGun", mat="machine", r=0.2, length=3.6, fins=16), "mount", cradle, "face")
M.shell("Mantlet", [M.superellipse(w, h, 8, 7.0, z=z, start=math.pi / 8) for z, w, h in ((-0.5, 1.0, 0.62), (-0.05, 1.05, 0.7), (0.5, 0.8, 0.6), (0.85, 0.52, 0.5))], gun,
        thickness=0.05, levels=3, mat=A, ring_crease={1: 0.85, 2: 0.85}, inside=(0, 0, 0.2))
for s in (-1, 1):
    M.recess("Mantlet", (3 * s, 0, 0.25), (-s, 0, 0), (0.16, 0.36), shape="slot", up=(0, 0, 1))
M.ribs("Mantlet", [((0, 0, z), (0, 0, 1)) for z in (0.1, 0.6)], standoff=0.07, depth=0.06, thickness=0.012)
M.finish("Mantlet")
mast_ring = M.attach(M.place("slew_ring", "MastRing", mat="machine", r=0.16, height=0.06, bolts=10, teeth=32), "base", tur, "top", 40)
mast = M.attach(M.place("yoke", "Mast", ring_r=0.16, drop=0.5, width=0.2, depth=0.2, pin_r=0.03), "base", mast_ring, "top")
head = M.attach(M.place("link", "Optics", length=0.4, width=0.2, depth=0.2, pin_r=0.03), "tongue", mast, "clevis", 55)
for k, sock in enumerate(("front_a", "front_b")):
    lens = M.attach(M.place("sensor", f"Optic{k}", mat="machine", r=0.06), "mount", head, sock)
    M.Geo().cylinder(Matrix.Translation((0, 0, 0.055)), 0.048, 0.03, 20).to_object(f"Optic{k}.glass", "glow_blue", lens)
rad = M.place("radiator_stack", "Bustle", kit="mechanical", mat="machine", fins=26, fin_w=0.6, fin_h=0.3, pitch=0.022)
M.seat_loose(rad, "base", tur, M.frame_at((0, -0.72, 0.3), (0, 0, 1), (0, 1, 0)), 90)
tg = M.Geo()
for s in (-1, 1):
    tg.beam((0.55 * s, -0.7, 0.74), (0.4 * s, -1.2, 0.5), "I", 0.06, 0.09, 0.01, (0, 0, 1))
    tg.beam((0.55 * s, -0.7, 0.04), (0.4 * s, -1.2, 0.28), "C", 0.06, 0.09, 0.01, (0, 0, 1))
    tg.rod((0.4 * s, -1.2, 0.5), (0.4 * s, -1.2, 0.28), 0.02)
tg.beam((-0.4, -1.2, 0.28), (0.4, -1.2, 0.28), "box", 0.06, 0.06, 0, (0, 0, 1))
tg.to_object("Turret.bustle", "frame", tur)

# --- leg armor: a roof plate on each femur, a long blade down each shin, sand knee caps -----------------------------
for tag, L in legs.items():
    femur, tibia = L["links"]
    name = f"Femur.{tag}"
    M.shell(name, M.wrap_rings((0.12, 0.6, 1.2, 1.62), (0.36, 0.44, 0.42, 0.3), (0.4, 0.5, 0.46, 0.34), -40, 220, 9, 7.0), femur, closed=False, thickness=0.06, levels=3, mat=P,
            inside=(0, 0, 0.8), ring_crease={1: 0.85, 2: 0.85}, col_crease={2: 0.8, 6: 0.8})
    M.recess(name, (0, 3, 0.9), (0, -1, 0), (0.2, 0.5), shape="slot")
    for s in (-1, 1):
        M.recess(name, (3 * s, 0, 0.8), (-s, 0, 0), (0.18, 0.6), shape="slot")
    M.recess(name, (0, 3, 0.36), (0, -1, 0), (0.3, 0.04), depth=0.03, count=(1, 3), pitch=(0, 0.08), shape="slot")
    M.slab_cut(name, (0, 0, 0.62), (0.3, 0, 1), 0.03)
    M.ribs(name, [((0, 0, z), (0, 0, 1)) for z in (0.3, 0.75, 1.15, 1.5)], standoff=0.085, depth=0.07, thickness=0.014, longerons=(0.2, 0.5, 0.8))
    M.finish(name)
    name = f"Tibia.{tag}"
    M.shell(name, M.wrap_rings((0.1, 0.6, 1.5, 2.25), (0.34, 0.4, 0.3, 0.16), (0.4, 0.5, 0.36, 0.2), 0, 180, 5, 7.0), tibia, closed=False, thickness=0.055, levels=3, mat=P,
            inside=(0, 0, 1.0), ring_crease={1: 0.85, 2: 0.6}, col_crease={1: 0.8, 3: 0.8})
    M.recess(name, (0, 3, 0.95), (0, -1, 0), (0.16, 0.6), shape="slot")
    for s in (-1, 1):
        M.recess(name, (3 * s, 0.05, 0.5), (-s, 0, 0), (0.2, 0.4), shape="slot")
    M.slab_cut(name, (0, 0, 1.4), (0, 0.4, 1), 0.03)
    M.ribs(name, [((0, 0, z), (0, 0, 1)) for z in (0.35, 0.8, 1.25, 1.8)], standoff=0.08, depth=0.06, thickness=0.014, longerons=(0.25, 0.75))
    M.finish(name)
    name = f"Knee.{tag}"
    M.shell(name, [M.arc(0.26, 0.4, 20, 160, 5, z=z, y=y, power=6.0) for z, y in ((-0.3, 0.0), (0.0, 0.12), (0.3, 0.0))], tibia, closed=False, thickness=0.05, levels=3, mat=A,
            inside=(0, 0, 0), ring_crease={1: 0.85})
    M.finish(name)

M.ground(deck)
# --- hoses: belly tank to each hip, across each knee -----------------------------------------------------------------
ports = M.sockets(belly)
for tag, L in legs.items():
    femur, tibia = L["links"]
    port = ports["lug_a" if tag[0] == "b" else "lug_b"] if tag[1] == "r" else ports["lug_a_back" if tag[0] == "b" else "lug_b_back"]
    target = M.sockets(L["yoke"])["back"]
    M.hose_bundle(f"Feed.{tag}", port, target, 2, 0.026, sag=0.12)
    a, b = M.sockets(femur)["side_l"] @ Matrix.Translation((0, 0.3, 0)), M.sockets(tibia)["side_l"] @ Matrix.Translation((0, -0.5, 0))
    M.hose_bundle(f"Knee.{tag}", a, b, 3, 0.02)
print("build s", round(time.time() - t0, 1))
M.finale("tarantula", t0, hero=(62.0, 14.0), quick_views=((32, 12), (-150, 22)), hero_size=(2400, 1600))
