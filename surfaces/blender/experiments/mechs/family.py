"""One faction's walkers in three weight classes, built by one function from one design language:
off-white faceted plates on a dark frame with bare-alloy ribs showing through cut-outs, one orange accent.
MECH_CLASS = shrike (light) | harrier (medium) | condor (heavy)."""
import math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
from mathutils import Matrix, Vector
import bpy

W_, A_ = "plate_white", "accent"
AX = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))  # (across, up, along) -> chassis (x, y, z)

CLASSES = {
    "shrike": dict(
        pelvis=dict(span=1.5, ring_r=0.2, top_r=0.32, depth=0.55, height=0.36),
        links=[(1.25, 0.36, 0.38), (1.45, 0.3, 0.3), (1.05, 0.26, 0.24)], rolls={"L": (58, -108, 78), "R": (22, -92, 52)}, toe=(6, -8),
        pin_r=0.06, bore=0.06, hip_h=0.1, yoke=(0.55, 0.36, 0.38), foot=(0.72, 0.95, 0.42),
        waist_h=0.14, twist=-10, chassis=dict(width=1.0, depth=0.9, height=1.0, top_r=0.14, side_r=0.15, shoulder=0.55), nose=1.5, tail=0.6,
        arm=dict(pin_r=0.045, drop=0.42, width=0.26), arms={"L": ("gun", 0.13, 1.9), "R": ("gun", 0.13, 1.9)}, deck_racks=None, jet_r=0.14, chin=True, tank_r=0.2),
    "harrier": dict(
        pelvis=dict(span=1.85, ring_r=0.24, top_r=0.38, depth=0.66, height=0.42),
        links=[(1.45, 0.44, 0.46), (1.6, 0.38, 0.38), (1.15, 0.32, 0.3)], rolls={"L": (52, -104, 74), "R": (30, -96, 60)}, toe=(8, -6),
        pin_r=0.075, bore=0.075, hip_h=0.12, yoke=(0.62, 0.44, 0.46), foot=(0.9, 1.15, 0.5),
        waist_h=0.16, twist=8, chassis=dict(width=1.3, depth=1.05, height=1.2, top_r=0.14, side_r=0.18, shoulder=0.56), nose=1.5, tail=0.65,
        arm=dict(pin_r=0.055, drop=0.5, width=0.32), arms={"L": ("rack", 0.85, 0.62, 1.0, 4), "R": ("gun", 0.17, 2.5)}, deck_racks=None, jet_r=0.18, chin=False, tank_r=0.22),
    "condor": dict(
        pelvis=dict(span=2.9, ring_r=0.34, top_r=0.56, depth=0.95, height=0.56),
        links=[(1.6, 0.7, 0.72), (1.65, 0.6, 0.62)], rolls={"L": (30, -50), "R": (-6, -22)}, toe=(10, -10),
        pin_r=0.11, bore=0.12, hip_h=0.17, yoke=(0.78, 0.7, 0.72), foot=(1.35, 1.6, 0.62),
        waist_h=0.22, twist=-8, chassis=dict(width=2.2, depth=1.5, height=1.75, top_r=0.16, side_r=0.26, shoulder=0.5), nose=1.15, tail=0.8,
        arm=dict(pin_r=0.075, drop=0.66, width=0.44), arms={"L": ("gun", 0.19, 2.9), "R": ("gun", 0.23, 3.6)}, deck_racks=(0.95, 0.7, 1.6, 4), jet_r=0.3, chin=False, tank_r=0.3),
}


def limb_plate(name, link, role, L, w, d, mat=W_):
    """Armor for one limb segment in the family's language. Roles: thigh (a deep fairing round front and sides),
    shin (a guard on the back of a reversed shin), greave (a guard on the front of a straight shin), tarsus (a
    small accent guard). Windows show the girder and the ribs; a seam, a bolt row and a louvre set finish it."""
    if role == "thigh":
        rings = M.wrap_rings((-0.22 * L, 0.16 * L, 0.6 * L, 0.9 * L), (1.11 * w, 1.22 * w, 1.0 * w, 0.75 * w), (1.3 * d, 1.47 * d, 1.1 * d, 0.8 * d), -50, 230, 9, 4.0,
                             y_list=(0.16 * d, 0.26 * d, 0.13 * d, 0.0))
        M.shell(name, rings, link, closed=False, thickness=0.14 * w, levels=3, mat=mat, inside=(0, 0, 0.4 * L), ring_crease={1: 0.85, 2: 0.5}, col_crease={2: 0.7, 6: 0.7})
        for s in (-1, 1):
            M.recess(name, (4 * s, 0.1 * d, 0.36 * L), (-s, 0, 0), (0.62 * d, 0.5 * L), shape="slot")          # windows onto girder and ribs
            M.recess(name, (4 * s, 0.26 * d, -0.02 * L), (-s, 0, 0), (0.8 * d, 0.8 * d), depth=0.025, shape="cyl")
            M.bolt_row(name, (4 * s, -0.25 * d, 0.7 * L), (4 * s, 0.6 * d, 0.7 * L), (-s, 0, 0), 4, 0.04 * w)
        M.recess(name, (0, 4, 0.24 * L), (0, -1, 0), (0.8 * w, 0.1 * w), depth=0.03, count=(1, 5), pitch=(0, 0.06 * L), shape="slot")
        M.slab_cut(name, (0, 0, 0.58 * L), (0, 0.35, 1), 0.024)
        M.stencil(name, (0, 4, 0.08 * L), (0, -1, 0), (0.9 * w, 0.05 * L))
        M.bolt_row(name, (-0.5 * w, 4, 0.52 * L), (0.5 * w, 4, 0.52 * L), (0, -1, 0), 5, 0.04 * w)
        M.ribs(name, [((0, 0, z * L), (0, 0, 1)) for z in (0.0, 0.2, 0.36, 0.52, 0.78)], standoff=0.24 * w, depth=0.2 * w, thickness=0.04 * w, longerons=(0.12, 0.3, 0.5, 0.7, 0.88),
               post_r=0.03 * w)
    elif role in ("shin", "greave"):
        turn = 180 if role == "shin" else 0
        a0, a1 = (10, 170) if role == "shin" else (-25, 205)
        rings = M.wrap_rings((0.14 * L, 0.38 * L, 0.69 * L, 0.91 * L), (0.86 * w, 1.04 * w, 0.92 * w, 0.7 * w), (0.9 * d, 1.15 * d, 1.0 * d, 0.7 * d), a0, a1, 7, 4.0, turn=turn)
        M.shell(name, rings, link, closed=False, thickness=0.14 * w, levels=3, mat=mat, inside=(0, 0, 0.5 * L), ring_crease={1: 0.85, 2: 0.4}, col_crease={1: 0.7, 5: 0.7})
        f = -1 if role == "shin" else 1
        M.recess(name, (0, 4 * f, 0.55 * L), (0, -f, 0), (0.5 * w, 0.3 * L), shape="slot")
        if role == "greave":
            for s in (-1, 1):
                M.recess(name, (4 * s, 0, 0.55 * L), (-s, 0, 0), (0.5 * d, 0.32 * L), shape="slot")
            M.stencil(name, (0, 4, 0.22 * L), (0, -1, 0), (0.8 * w, 0.04 * L))
        M.slab_cut(name, (0, 0, 0.32 * L), (0, -0.3 * f, 1), 0.02)
        M.bolt_row(name, (-0.4 * w, 4 * f, 0.27 * L), (0.4 * w, 4 * f, 0.27 * L), (0, -f, 0), 4, 0.04 * w)
        M.ribs(name, [((0, 0, z * L), (0, 0, 1)) for z in (0.25, 0.45, 0.65, 0.83)], standoff=0.22 * w, depth=0.18 * w, thickness=0.04 * w, longerons=(0.2, 0.5, 0.8), post_r=0.03 * w)
    else:
        rings = M.wrap_rings((0.17 * L, 0.48 * L, 0.86 * L), (0.77 * w, 0.88 * w, 0.77 * w), (0.83 * d, 1.08 * d, 0.83 * d), 20, 160, 5, 4.0)
        M.shell(name, rings, link, closed=False, thickness=0.15 * w, levels=3, mat=mat, inside=(0, 0, 0.5 * L), ring_crease={1: 0.8})
        M.recess(name, (0, 4, 0.5 * L), (0, -1, 0), (0.46 * w, 0.28 * L), shape="slot")
        M.ribs(name, [((0, 0, z * L), (0, 0, 1)) for z in (0.3, 0.7)], standoff=0.22 * w, depth=0.16 * w, thickness=0.04 * w, post_r=0.03 * w)
    return M.finish(name)


def build(kind):
    c = CLASSES[kind]
    ch = c["chassis"]
    cw, cd, hh = ch["width"], ch["depth"], ch["height"]
    pel = M.place("pelvis", "Pelvis", **c["pelvis"])
    legs = {}
    for side, psock, yaw in (("L", "hip_l", c["toe"][0]), ("R", "hip_r", c["toe"][1])):
        legs[side] = M.leg(f"Leg{side}", pel, psock, c["links"], c["rolls"][side], yaw=yaw, pin_r=c["pin_r"], hip_r=c["pelvis"]["ring_r"], hip_h=c["hip_h"], yoke=c["yoke"],
                           foot=c["foot"], bore=c["bore"], slew_roll=180 if side == "L" else 0, plant_z=legs["L"]["sole_z"] if legs else None)
    ring = c["pelvis"]["top_r"]
    waist = M.attach(M.place("slew_ring", "Waist", mat="machine", r=ring, height=c["waist_h"], bolts=24, teeth=72), "base", pel, "top")
    core = M.attach(M.place("chassis", "Core", ring_r=ring, **ch), "bottom", waist, "top", c["twist"])

    # --- the pod: a closed loft along the fore-aft axis, open at nose and tail -----------------------------------
    PW, PH, nose, tail, yf, yb = 1.62 * cw, 1.42 * hh, c["nose"], c["tail"], cd / 2, -cd / 2
    stations = [(yb - tail, 0.58 * PW, 0.56 * PH, 0.62 * hh), (yb - 0.15, 0.93 * PW, 0.92 * PH, 0.62 * hh), (0.28 * cd, PW, PH, 0.6 * hh),
                (yf + 0.33 * nose, 0.84 * PW, 0.74 * PH, 0.5 * hh), (yf + 0.77 * nose, 0.56 * PW, 0.44 * PH, 0.36 * hh), (yf + nose, 0.37 * PW, 0.28 * PH, 0.3 * hh)]
    rings = [M.superellipse(w, h, 8, 2.6, z=along, y=up, start=math.pi / 8) for along, w, h, up in stations]
    M.shell("Pod", rings, core, closed=True, thickness=0.06, levels=3, mat=W_, ring_crease={2: 0.6, 3: 0.5, 4: 0.3}, col_crease={0: 0.85, 3: 0.85, 4: 0.85, 7: 0.85}, to_host=AX,
            inside=(0, 0.2, 0.6 * hh))
    sz = ch["shoulder"] * hh
    M.recess("Pod", (0, 0, -5), (0, 0, 1), (3.1 * ring, 3.1 * ring), shape="cyl")                                   # waist
    for s in (-1, 1):
        M.recess("Pod", (6 * s, 0, sz), (-s, 0, 0), (4.1 * ch["side_r"], 4.1 * ch["side_r"]), shape="cyl")           # shoulders
        M.recess("Pod", (6 * s, yb - 0.2, 0.68 * hh), (-s, 0, 0), (0.62 * cd, 0.5 * hh), shape="box")                # flank bays: ribs, truss, tanks
        M.recess("Pod", (6 * s, yf + 0.33 * nose, 0.6 * hh), (-s, 0, 0), (0.34 * nose, 0.045), depth=0.03, count=(1, 4), pitch=(0, 0.09), shape="slot")
        M.recess("Pod", (0.36 * cw * s, 0.42 * cd, 6), (0, 0, -1), (0.05, 0.4 * cd), count=(4, 1), pitch=(0.085, 0), up=(0, 1, 0), shape="slot")
        M.bolt_row("Pod", (6 * s, yf + 0.12 * nose, 0.3 * hh), (6 * s, yf + 0.12 * nose, 0.95 * hh), (-s, 0, 0), 6, 0.016)
        M.rail("Pod", (6 * s, yf - 0.05, 0.98 * hh), (6 * s, yf - 0.45, 0.98 * hh), (-s, 0, 0))
        M.stencil("Pod", (6 * s, yf - 0.28, 0.32 * hh), (-s, 0, 0), (0.5 * cd, 0.07 * hh))
        for k in range(3):
            M.stencil("Pod", (6 * s, yf + 0.5 * nose + 0.09 * k * s, 0.52 * hh), (-s, 0, 0), (0.05, 0.11), mat="frame")
        lamp = M.recess("Pod", (0.19 * PW * s, yf + 0.86 * nose, 6), (0, 0, -1), (0.12, 0.12), depth=0.03, shape="cyl", up=(0, 1, 0))
        light = M.seat_loose(M.place("sensor", f"Lamp{s}", mat="machine", r=0.045), "mount", core, lamp)
        M.Geo().cylinder(Matrix.Translation((0, 0, 0.042)), 0.036, 0.024, 20).to_object(f"Lamp{s}.glass", "lamp", light)
    M.recess("Pod", (0, yb - 0.02, 6), (0, 0, -1), (0.66 * cw, 0.5 * cd), up=(0, 1, 0))                             # dorsal bay over tanks and heat sink
    M.recess("Pod", (0, yb - 0.32, -6), (0, 0, 1), (0.95 * cw, 0.6), up=(0, 1, 0))                                  # jet bay under the tail
    M.slab_cut("Pod", (0, yf + 0.18 * nose, 0), (0, 1, 0.18), 0.024)
    M.slab_cut("Pod", (0, yb - 0.4, 0), (0, 1, -0.1), 0.024)
    M.bolt_row("Pod", (-0.3 * PW, yf + 0.18 * nose + 0.1, 6), (0.3 * PW, yf + 0.18 * nose + 0.1, 6), (0, 0, -1), 7, 0.016)
    hatch = M.recess("Pod", (-0.2 * cw, 0.05, 6), (0, 0, -1), (0.5, 0.5), depth=0.025, shape="cyl", up=(0, 1, 0))
    # cockpit: an opening on the nose's roof, a glazed blister standing in it
    cy, cl, cx = yf + 0.42 * nose, 0.42 * nose, 0.21 * PW
    M.recess("Pod", (0, cy, 6), (0, 0, -1), (2 * cx, cl), up=(0, 1, 0))
    grid, bars = [], M.Geo()
    for v in (-1, -0.5, 0, 0.5, 1):
        row = []
        for u in (-1, -0.5, 0, 0.5, 1):
            p, n = M._hit("Pod", (u * cx * 1.08, cy + v * cl * 0.54, 6), (0, 0, -1))
            row.append(p + Vector((0, 0, 0.02 + 0.2 * PH * (1 - u * u) ** 0.6 * (1 - v * v) ** 0.6 * (0.6 + 0.4 * (v < 0)))))
        grid.append(row)
    M.shell("Canopy", grid, core, closed=False, thickness=0.03, levels=3, mat="glass", inside=(0, cy, 0.6 * hh), ring_crease={2: 0.5}, col_crease={2: 0.7})
    M.finish("Canopy", bevel=0)
    for line in ([row[2] for row in grid], grid[2], grid[1], grid[3]):
        bars.sweep([p + Vector((0, 0, 0.012)) for p in line], M.PROFILES["box"](0.035, 0.02, 0), (0, 0, 1))
    bars.to_object("Canopy.frame", "frame", core)
    racks, rack_seats = c["deck_racks"], {}
    if racks:
        for s in (-1, 1):
            rack_seats[s] = M.recess("Pod", (0.42 * cw * s, -0.1, 6), (0, 0, -1), (0.6 * racks[0], 0.6 * racks[2]), depth=0.03, up=(0, 1, 0), flat=(0, 0, 1))
    M.ribs("Pod", [((0, y, 0), (0, 1, 0)) for y in (yb - 0.45, yb, yf - 0.03, yf + 0.3 * nose, yf + 0.63 * nose)], standoff=0.1, depth=0.11,
           longerons=(0.07, 0.19, 0.31, 0.44, 0.56, 0.69, 0.81, 0.93))
    M.finish("Pod")
    M.seat_loose(M.place("hatch", "Hatch", mat=W_, r=0.21), "mount", core, hatch)

    # --- what the pod holds: tanks, heat sink, jets, a truss to the tail, spars to the nose ------------------------
    back = M.local_sockets(core)["back"]
    tanks = []
    for k, x in enumerate((-0.27 * cw, 0.27 * cw)):
        tank = M.place("tank", f"Tank{k}", kit="mechanical", mat=A_ if k == 0 else "machine", radius=c["tank_r"], length=0.92 * hh)
        tanks.append(M.seat_loose(tank, "saddle", core, back @ Matrix.Translation((x, -0.08, 0))))
    sink = M.attach(M.place("heatsink", "HeatSink", mat="machine", width=0.34 * cw, height=0.7 * hh, depth=0.3, fins=12), "back", core, "back")
    jets = [M.attach(M.place("jet", f"Jet{s}", mat="machine", r=c["jet_r"], cant=48), "mount", core, s) for s in ("rear_l", "rear_r")]
    st = M.Geo()
    for s in (-1, 1):
        st.truss((0.42 * cw * s, yb, 0.15 * hh), (0.3 * cw * s, yb - 0.9 * tail, 0.3 * hh), (0, 0, 1), 0.5 * hh, 3, 0.045, 0.014)
        st.gusset((0.42 * cw * s, yb, 0.15 * hh), (0, -1, 0), (0, 0, 1), 0.2)
        st.beam((0.42 * cw * s, yf, 0.94 * hh), (0.2 * PW * s, yf + nose, 0.4 * hh), "I", 0.07, 0.11, 0.012, (0, 0, 1))
        st.beam((0.42 * cw * s, yf, 0.06 * hh), (0.2 * PW * s, yf + nose, 0.25 * hh), "C", 0.06, 0.1, 0.012, (0, 0, 1))
        st.rod((0.3 * cw * s, yb - 0.25, 1.22 * hh), (0.42 * cw * s, yb - 0.8, 1.22 * hh + 1.0), 0.012)                 # whip aerials
        st.rod((0.3 * cw * s, yb - 0.25, 1.05 * hh), (0.3 * cw * s, yb - 0.25, 1.26 * hh), 0.03)
    st.beam((-0.2 * PW, yf + nose, 0.32 * hh), (0.2 * PW, yf + nose, 0.32 * hh), "box", 0.08, 0.2 * hh, 0, (0, 1, 0))
    st.to_object("Core.structure", "frame", core)
    grille = M.place("vent", "NoseGrille", kit="mechanical", mat="machine", width=min(0.8, 0.32 * PW), height=min(0.6, 0.21 * PH), depth=0.12, slats=7, tilt=30)
    M.seat_loose(grille, "back", core, M.frame_at((0, yf + nose - 0.13, 0.31 * hh), (0, 1, 0), (0, 0, 1)))
    if c["chin"]:
        M.seat_loose(M.place("barrel", "ChinGun", mat="machine", r=0.05, length=0.9, fins=8), "mount", core, M.frame_at((0, yf + nose - 0.45, 0.12 * hh), (0, 1, -0.12), (0, 0, 1)))
    if racks:
        py = M.Geo()
        for s in (-1, 1):
            seat = rack_seats[s] @ Matrix.Translation((0, 0, 0.16))
            M.seat_loose(M.place("rack", f"DeckRack{s}", mat="machine", width=racks[0], height=racks[1], depth=racks[2], cols=racks[3]), "base", core, seat)
            for dy in (-0.3 * racks[2], 0.3 * racks[2]):       # pylons carry the rack down to the frame's roof
                top = seat @ Vector((0, dy, 0))
                py.beam(top, (0.3 * cw * s, top.y, hh), "I", 0.1, 0.14, 0.016, (0, 1, 0))
            cap = f"RackCap{s}"
            M.shell(cap, [[seat @ Vector((u * (0.5 * racks[0] + 0.07), v, racks[1] + 0.07 - 0.1 * abs(u) ** 3)) for u in (-1, -0.5, 0, 0.5, 1)] for v in (-0.52 * racks[2], -0.15 * racks[2], 0.25 * racks[2], 0.5 * racks[2])],
                    core, closed=False, thickness=0.045, levels=3, mat=W_, inside=seat @ Vector((0, 0, 0)), ring_crease={1: 0.8, 2: 0.8}, col_crease={1: 0.8, 3: 0.8})
            M.stencil(cap, seat @ Vector((0, 0.3 * racks[2], 6)), (0, 0, -1), (0.7 * racks[0], 0.07), up=(0, 1, 0))
            M.ribs(cap, [(seat @ Vector((0, v * racks[2], 0)), (0, 1, 0)) for v in (-0.35, 0.1, 0.4)], standoff=0.05, depth=0.04, thickness=0.01, post_r=0.008)
            M.finish(cap)
        py.to_object("DeckRack.pylons", "frame", core)

    # --- the pelvis is where things connect -----------------------------------------------------------------------
    span, ph, pd = c["pelvis"]["span"], c["pelvis"]["height"], c["pelvis"]["depth"]
    for k, x in enumerate((-0.28 * span, -0.135 * span, 0.135 * span, 0.28 * span)):
        acc = M.place("ribbed_cylinder", f"Accumulator{k}", kit="mechanical", mat="machine" if k % 3 else "brass", radius=0.085, length=0.42, ribs=6, rib_depth=0.012, rib_width=0.012)
        M.seat_loose(acc, "end_a", pel, M.frame_at((x, 0.55 * pd, 0.02), (0, 0.25, 1), (0, 1, 0)))
    M.seat_loose(M.place("vent", "PelvisVent", kit="mechanical", mat="machine", width=0.7, height=0.26, depth=0.1, slats=6), "back", pel, M.local_sockets(pel)["back"])
    M.shell("Codpiece", [M.arc(0.33 * span, 0.2, 20, 160, 5, z=z, y=y, power=4.0) for z, y in ((-0.25, pd / 2 - 0.15), (0.1, pd / 2 - 0.05), (ph + 0.06, pd / 2 - 0.07))], pel, closed=False,
            thickness=0.05, levels=3, mat=W_, inside=(0, 0, 0.1), ring_crease={1: 0.8})
    M.recess("Codpiece", (0, 3, 0.2), (0, -1, 0), (0.3 * span, 0.05), count=(1, 2), pitch=(0, 0.1), shape="slot")
    M.bolt_row("Codpiece", (-0.22 * span, 3, -0.08), (0.22 * span, 3, -0.08), (0, -1, 0), 5, 0.016)
    M.ribs("Codpiece", [((x, 0, 0), (1, 0, 0)) for x in (-0.2 * span, 0.2 * span)], standoff=0.07, depth=0.06, thickness=0.012)
    M.finish("Codpiece")

    # --- arms are weapon pods: shoulder slew (elevation), one hinge (fold), the weapon on the wrist's flange ----------
    a, sr = c["arm"], ch["side_r"]
    for side, sock, fold in (("L", "left", 86), ("R", "right", -86)):
        spec = c["arms"][side]
        sl = M.attach(M.place("slew_ring", f"Shoulder{side}", mat="machine", r=sr, height=0.6 * sr, bolts=12, teeth=36), "base", core, sock, 90)
        yk = M.attach(M.place("yoke", f"ArmYoke{side}", ring_r=sr, drop=a["drop"], width=a["width"], depth=a["width"], pin_r=a["pin_r"]), "base", sl, "top", 8 if side == "L" else -4)
        wr = M.attach(M.place("wrist", f"Wrist{side}", ring_r=0.85 * sr, drop=0.9 * a["drop"], width=a["width"], pin_r=a["pin_r"]), "tongue", yk, "clevis", fold)
        M.joint_ram(f"Arm{side}", yk, wr, 0.9 * a["pin_r"])
        name = f"Shroud{side}"
        if spec[0] == "gun":
            r, length = spec[1], spec[2]
            gun = M.attach(M.place("barrel", f"Gun{side}", mat="machine", r=0.85 * sr, length=length, fins=12), "mount", wr, "face")
            q = 4.0 * 0.85 * sr
            M.shell(name, [M.superellipse(w, w, 8, 5.0, z=z, start=math.pi / 8) for z, w in ((-0.16 * q, q * 0.96), (0.4 * q, q * 1.08), (1.2 * q, q), (1.66 * q, q * 0.77))], gun,
                    thickness=0.04, mat=W_, ring_crease={1: 0.8, 2: 0.8}, col_crease={k: 0.5 for k in range(8)})
            for k in range(4):
                dvec = Vector((1, 0, 0)) @ Matrix.Rotation(k * math.pi / 2 + math.pi / 4, 3, "Z")
                M.recess(name, dvec * 3 + Vector((0, 0, 0.8 * q)), -dvec, (0.21 * q, 0.62 * q), shape="slot")
                M.bolt_row(name, dvec * 3 + Vector((0, 0, 0.2 * q)) , dvec * 3 + Vector((0, 0, 0.2 * q)), -dvec, 1, 0.014)
            M.ribs(name, [((0, 0, z * q), (0, 0, 1)) for z in (0.23, 0.8, 1.35)], standoff=0.06, depth=0.05, thickness=0.01, post_r=0.008)
            M.finish(name)
        else:
            rw, rh, rd, cols = spec[1:]
            rack = M.attach(M.place("rack", f"Rack{side}", mat="machine", width=rw, height=rh, depth=rd, cols=cols, ring_r=0.85 * sr), "back", wr, "face")
            up = M.up_angle(rack)
            M.shell(name, M.wrap_rings((-0.1 * rd, 0.3 * rd, 0.75 * rd, 1.02 * rd), (0.5 * rw + 0.1,) * 4, (0.5 * rh + 0.1,) * 4, up - 150, up + 150, 9, 9.0), rack, closed=False,
                    thickness=0.045, levels=3, mat=W_, inside=(0, 0, 0.5 * rd), ring_crease={1: 0.8, 2: 0.8}, col_crease={2: 0.85, 6: 0.85})
            dv = Vector((math.cos(math.radians(up)), math.sin(math.radians(up)), 0))
            M.recess(name, dv * 3 + Vector((0, 0, 0.5 * rd)), -dv, (0.5 * rw, 0.05), depth=0.03, count=(1, 3), pitch=(0, 0.09), shape="slot", up=(0, 0, 1))
            M.stencil(name, dv * 3 + Vector((0, 0, 0.88 * rd)), -dv, (0.7 * rw, 0.06), up=(0, 0, 1))
            M.slab_cut(name, (0, 0, 0.28 * rd), (0, 0, 1), 0.02)
            M.ribs(name, [((0, 0, z * rd), (0, 0, 1)) for z in (0.1, 0.5, 0.9)], standoff=0.06, depth=0.04, thickness=0.01, post_r=0.008)
            M.finish(name)

    # --- leg armor -------------------------------------------------------------------------------------------------
    for side, leg in legs.items():
        roles = ("thigh", "shin", "tarsus") if len(c["links"]) == 3 else ("thigh", "greave")
        for link, role, (L, w, d) in zip(leg["links"], roles, c["links"]):
            limb_plate(f"{role.title()}{side}", link, role, L, w, d, mat=A_ if role == "tarsus" else W_)
    M.ground(pel)

    # --- hoses: tank ports to the pelvis, a bundle across every leg joint -----------------------------------------------
    for k, tank in enumerate(tanks):
        port = M.sockets(tank)["port_a"]
        target = M.sockets(pel)["back"] @ Matrix.Translation(((-0.2 * span, 0.2 * span)[k], 0, 0))
        M.hose(f"TankFeed{k}", port.translation, port.col[2].xyz, target.translation, target.col[2].xyz, 0.03, stiffness=0.45)
    for side, leg in legs.items():
        out = "side_r" if side == "L" else "side_l"
        chain = [leg["yoke"]] + leg["links"]
        for i in range(len(chain) - 1):
            fa, fb = M.sockets(chain[i]), M.sockets(chain[i + 1])
            start = fa["back"] if i == 0 else fa[out] @ Matrix.Translation((0, 0.2, 0))
            M.hose_bundle(f"Hose{side}{i}", start, fb[out] @ Matrix.Translation((0, -0.2, 0)), 3, 0.016 * c["bore"] / 0.06, sag=0.0)
    return legs


if __name__ == "__main__":
    kind = os.environ.get("MECH_CLASS", "shrike")
    quick = os.environ.get("MECH_QUICK")
    t0 = time.time()
    M.setup()
    legs = build(kind)
    print("RAMS", {k: sum(r is not None for r in v["rams"]) for k, v in legs.items()}, "of", {k: len(v["rams"]) for k, v in legs.items()})
    print("build s", round(time.time() - t0, 1), "objects", len(bpy.data.objects), "faces", sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH"))
    out = Path(os.environ["MECH_OUT"]) / kind
    out.mkdir(parents=True, exist_ok=True)
    rig, cam, centre, radius = M.stage(24 if quick else 160)
    if quick:
        M.shot(rig, cam, radius, 35, 8, out / "q_0.png", (1000, 1000))
        M.shot(rig, cam, radius, -140, 12, out / "q_1.png", (1000, 1000))
    else:
        bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{kind}.blend"))
        M.turntable(rig, cam, radius, out, kind, hero=(35.0, 8.0))
        M.shot(rig, cam, radius, -145, 12, out / f"{kind}_hero_rear.png", (2000, 2400), margin=0.88, lens=85.0)
        rig.location.z = 3.4                         # the family lineup: one camera, one scale, for all three
        bpy.data.objects["Cyclorama"].location.z = -3.4
        M.shot(rig, cam, 5.6, 35, 6, out / f"{kind}_lineup.png", (1300, 1700), margin=0.9)
    print("total s", round(time.time() - t0, 1))
