"""SERAPH: a heavy rebuilt from the operator's concept sheet (images/30.webp), not traced from it.
Organic armor: softly faceted subdivision plates with chamfered rims, lapped like scales over massive joints,
a missile battery recessed in the right shoulder, cooling banks on the back, the frame showing at hip, knee and ankle."""
import math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
F, T = M.frame_at, Matrix.Translation
P = "khaki"
LINKS = [(1.3, 0.7, 0.74), (1.35, 0.64, 0.68)]
CFG = dict(pelvis=dict(span=2.9, ring_r=0.36, top_r=0.52, depth=0.95, height=0.56), links=LINKS, rolls={"L": (26, -42), "R": (-4, -16)}, toe=10, pin_r=0.11, hip_h=0.16,
           yoke=(0.72, 0.7, 0.74), foot=(1.5, 1.75, 0.72), bore=0.12, waist_h=0.2, twist=-8,
           chassis=dict(width=2.3, depth=1.5, height=1.7, top_r=0.2, side_r=0.3, shoulder=0.66),
           arm=dict(pin_r=0.09, yoke=(0.6, 0.5), twist_r=0.24, upper=0.8, elbow=(0.45, 0.44), fore=0.7),
           aims={"L": ((0, 1, 0.05), (-0.3, 0.05, -1), (-0.05, 0.5, -1)), "R": ((0, 1, 0.3), (0.3, 0.3, -1), (0.05, 1, -0.5))},
           guns={"L": (0.2, 1.3), "R": (0.26, 3.0)})
body = M.humanoid(CFG)
pel, legs, core, arms = body["pelvis"], body["legs"], body["core"], body["arms"]
RIM = dict(bevel=0.028, segments=1)


def ribbed(name, zs, **kw):
    M.ribs(name, [((0, 0, z), (0, 0, 1)) for z in zs], mat="gunmetal", **kw)


# --- breastplate: one wrap, a sternum facet, seams, lapped by a gorget ----------------------------------------------
M.shell("Breast", M.wrap_rings((0.55, 0.95, 1.4, 1.8, 2.0), (1.0, 1.3, 1.5, 1.38, 0.95), (0.85, 1.08, 1.2, 1.02, 0.6), -28, 208, 9, 4.5, y_list=(0, 0.02, 0.05, 0.0, -0.1)), core,
        closed=False, thickness=0.09, levels=3, mat=P, inside=(0, 0, 1.2), ring_crease={1: 0.85, 2: 0.5, 3: 0.9}, col_crease={1: 0.5, 2: 0.85, 3: 0.5, 4: 0.7, 5: 0.5, 6: 0.85, 7: 0.5})
for s in (-1, 1):
    M.recess("Breast", (6 * s, 0, 1.12), (-s, 0, 0), (1.05, 1.05), shape="cyl")                                    # shoulders
    M.recess("Breast", (0.6 * s, 6, 0.85), (0, -1, 0), (0.4, 0.05), depth=0.05, count=(1, 3), pitch=(0, 0.1), shape="slot")
    M.bolt_row("Breast", (0.25 * s, 6, 1.0), (0.25 * s, 6, 1.7), (0, -1, 0), 5, 0.022)
M.slab_cut("Breast", (0, 0, 1.36), (0, 0.12, 1), 0.035)
M.slab_cut("Breast", (0.62, 0, 0), (1, 0.25, 0), 0.03)
M.slab_cut("Breast", (-0.62, 0, 0), (1, -0.25, 0), 0.03)
loc, nrm = M._hit("Breast", (0, 6, 1.62), (0, -1, 0))
ribbed("Breast", (0.7, 1.2, 1.62), standoff=0.14, depth=0.14, thickness=0.02, post_r=0.016, longerons=(0.1, 0.3, 0.5, 0.7, 0.9))
M.finish("Breast", **RIM)
M.stencil_text("Mark.breast", core, F(loc, nrm, (0, 0, 1)), "03", 0.26)
M.shell("Belly", M.wrap_rings((0.02, 0.3, 0.72), (0.8, 0.92, 0.9), (0.72, 0.84, 0.8), 15, 165, 5, 3.0), core, closed=False, thickness=0.08, levels=3, mat=P, inside=(0, 0, 0.4),
        ring_crease={1: 0.7}, col_crease={2: 0.5})
M.finish("Belly", **RIM)
# back: two cooling banks in slab housings, a spine truss between
bp = M.Plates("Back", core, mat=P, thickness=0.09, chamfer=0.03, standoff=0.1, bolt_r=0.022)
banks = []
for s in (-1, 1):
    bp.plate(F((0.66 * s, -0.86, 1.15), (0, -1, 0), (0, 0, 1)), (0.86, 1.5), corner=0.1)
    bp.plate(F((1.12 * s, -0.55, 1.15), (s, -0.3, 0), (0, 0, 1)), (0.6, 1.4), corner=0.1)
    banks.append(bp.cut("box", (0.66 * s, -4, 1.15), (0, 1, 0), "width=0.66; height=1.3; depth=0.05; lift=0.1"))
bp.finish()
for k, name in enumerate(banks):
    M.attach(M.place("heatsink", f"CoolingBank{k}", mat="machine", width=0.62, height=1.24, depth=0.26, fins=14), "back", bpy.data.objects[name], "floor")
spine = M.Geo()
for s in (-1, 1):
    spine.truss((0.2 * s, -0.78, 0.15), (0.2 * s, -0.78, 1.85), (0, -1, 0), 0.2, 6, 0.06, 0.02)
spine.to_object("Core.spine", "frame", core)

# --- head: neck slew, a nod hinge, a helm with a visor slit -----------------------------------------------------------
neck = M.attach(M.place("slew_ring", "Neck", mat="machine", r=0.2, height=0.07, bolts=12, teeth=40), "base", core, "top", 14)
nod = M.attach(M.place("yoke", "NeckYoke", ring_r=0.2, drop=0.24, width=0.3, depth=0.26, pin_r=0.04), "base", neck, "top")
skull = M.attach(M.place("link", "Skull", length=0.34, width=0.3, depth=0.26, pin_r=0.04), "tongue", nod, "clevis", 10)
rings = [M.superellipse(w, d, 8, 3.0, z=z, y=y, start=math.pi / 8) for z, w, d, y in ((-0.2, 0.7, 0.8, 0.0), (0.08, 0.82, 0.98, 0.05), (0.32, 0.7, 0.86, 0.02), (0.46, 0.36, 0.5, -0.06))]
M.shell("Helm", rings, skull, thickness=0.06, levels=3, mat=P, ring_crease={1: 0.6, 2: 0.7}, col_crease={1: 0.5, 2: 0.5}, inside=(0, 0, 0.15))
M.recess("Helm", (0, 3, 0.14), (0, -1, 0), (0.5, 0.09), depth=0.3, shape="slot")
M.recess("Helm", (0, -3, 0.1), (0, 1, 0), (0.4, 0.3))
M.finish("Helm", **RIM)
M.Geo().box(T((0, 0.3, 0.14)), (0.46, 0.2, 0.07)).to_object("Visor", "glow", skull)

# --- shoulders: two lapped scales each; the right one carries a recessed missile battery -----------------------------
for side, arm in arms.items():
    sx, yk, up, cannon = arm["sx"], arm["yoke"], arm["upper"], arm["cannon"]
    c = M.up_angle(yk)
    names = M.scales(f"Pauldron{side}", yk, -0.3, 1.0, 2, (1.0, 0.5), (1.0, 0.5), c - 125, c + 125, cols=9, overlap=0.35, flare=0.1, thickness=0.09, mat=P)
    fwd = yk.matrix_world.to_3x3().inverted() @ Vector((0, 1, 0.15))
    fwd = Vector((fwd.x, fwd.y, 0)).normalized()
    rack_cut = None
    if side == "R":
        M.recess(names[0], fwd * 4 + Vector((0, 0, 0.1)), -fwd, (0.66, 0.56), depth=0.5, up=(0, 0, 1), flat=fwd)
        rack_cut = M.last_cut(names[0])
    else:
        M.recess(names[0], fwd * 4 + Vector((0, 0, 0.1)), -fwd, (0.5, 0.06), depth=0.05, count=(1, 3), pitch=(0, 0.12), shape="slot", up=(0, 0, 1))
    ribbed(names[0], (0.0, 0.3), standoff=0.12, depth=0.1, thickness=0.018, post_r=0.014)
    for n in names:
        M.finish(n, **RIM)
    if rack_cut:
        M.attach(M.place("rack", "ShoulderBattery", mat="machine", width=0.6, height=0.5, depth=0.48, cols=3), "seat", bpy.data.objects[rack_cut], "floor")
    for n in M.scales(f"UpperArm{side}", up, 0.1, 0.78, 1, (0.5, 0.44), (0.5, 0.44), M.up_angle(up, (sx, 0.3, 0)) - 130, M.up_angle(up, (sx, 0.3, 0)) + 130, cols=7, flare=0.04, thickness=0.07, mat=P):
        M.finish(n, **RIM)
    M.attach(M.place("bearing", f"ElbowCap{side}", mat="machine", r=0.32, t=0.1), "mount", arm["elbow"], M.outer(arm["elbow"], "hub_l", "hub_r", (sx, 0, 0)))
    r, length = CFG["guns"][side]
    q = 4.2 * r
    name = f"Vambrace{side}"
    M.shell(name, [M.superellipse(w, w, 8, 3.2, z=z, start=math.pi / 8) for z, w in ((-0.75, q * 0.9), (-0.3, q * 1.12), (0.3 * length, q * 1.05), (0.42 * length + 0.2, q * 0.8))], cannon,
            thickness=0.07, levels=3, mat=P, ring_crease={1: 0.7, 2: 0.7}, col_crease={k: 0.45 for k in range(8)}, inside=(0, 0, 0))
    for k in range(4):
        d = Vector((1, 0, 0)) @ Matrix.Rotation(k * math.pi / 2, 3, "Z")
        M.recess(name, d * 4 + Vector((0, 0, 0.1 * length)), -d, (0.2 * q, 0.5 * q), shape="slot")
    M.slab_cut(name, (0, 0, -0.1), (0, 0, 1), 0.03)
    M.finish(name, **RIM)

# --- legs: bearings, lapped scales on thigh and shin, a knee cap, petals on the toes ---------------------------------
for side, leg in legs.items():
    sx = -1 if side == "L" else 1
    thigh, shin = leg["links"]
    M.attach(M.place("bearing", f"HipBearing{side}", mat="machine", r=0.58, t=0.2, bolts=14), "mount", leg["yoke"], M.outer(leg["yoke"], "hub_l", "hub_r", (sx, 0, 0)))
    for k, s in enumerate(("hub_l", "hub_r")):
        M.attach(M.place("bearing", f"Knee{side}{k}", mat="machine", r=0.38, t=0.12, bolts=10), "mount", thigh, s)
    (L, w, d), (L2, w2, d2) = LINKS
    names = M.scales(f"Thigh{side}", thigh, -0.3 * L, 0.86 * L, 2, (0.86 * w + 0.12, 0.7 * w + 0.1), (0.9 * d + 0.2, 0.72 * d + 0.12), -48, 228, cols=9, overlap=0.3, flare=0.08, y=(0.12, 0.04),
                     thickness=0.09, mat=P)
    for s in (-1, 1):
        M.recess(names[1], (4 * s, 0.05, 0.62 * L), (-s, 0, 0), (0.22, 0.4 * L), shape="slot")
    M.recess(names[0], (0, 4, 0.0), (0, -1, 0), (0.5 * w, 0.05), depth=0.05, count=(1, 3), pitch=(0, 0.1), shape="slot")
    ribbed(names[0], (-0.05 * L, 0.2 * L), standoff=0.13, depth=0.12, thickness=0.02, post_r=0.014, longerons=(0.2, 0.5, 0.8))
    ribbed(names[1], (0.5 * L, 0.75 * L), standoff=0.13, depth=0.12, thickness=0.02, post_r=0.014, longerons=(0.2, 0.5, 0.8))
    for n in names:
        M.finish(n, **RIM)
    names = M.scales(f"Shin{side}", shin, 0.16 * L2, 0.98 * L2, 2, (0.8 * w2 + 0.14, 0.7 * w2 + 0.1), (0.85 * d2 + 0.2, 0.7 * d2 + 0.14), -30, 210, cols=7, overlap=0.3, flare=0.07, y=(0.06, 0.02),
                     thickness=0.085, mat=P)
    for s in (-1, 1):
        M.recess(names[0], (4 * s, 0.05, 0.42 * L2), (-s, 0, 0), (0.2, 0.3 * L2), shape="slot")
    ribbed(names[0], (0.3 * L2, 0.5 * L2), standoff=0.12, depth=0.1, thickness=0.02, post_r=0.014)
    for n in names:
        M.finish(n, **RIM)
    name = f"KneeCap{side}"
    M.shell(name, [M.arc(0.4, 0.5, 15, 165, 5, z=z, y=y, power=3.2) for z, y in ((-0.34, 0.12), (0.0, 0.3), (0.34, 0.12))], shin, closed=False, thickness=0.08, levels=3, mat=P,
            inside=(0, 0, 0), ring_crease={1: 0.75}, col_crease={2: 0.5})
    M.finish(name, **RIM)
    fw, fl, fd = CFG["foot"]
    for k, (x, rz, y0) in enumerate(((-0.3 * fw, 11, 0.42), (0.3 * fw, -11, 0.42))):
        name = f"Petal{side}{k}"
        base = T((x, y0 * fl, 0.0)) @ Matrix.Rotation(math.radians(rz), 4, "Z")
        grid = [[base @ Vector((u * 0.22 * fw, v * 0.34 * fl, 0.4 * fd - 0.1 * (1 - u * u) + 0.42 * fd * max(0.0, v) ** 2)) for u in (-1, -0.5, 0, 0.5, 1)] for v in (-0.9, -0.3, 0.4, 1.0)]
        M.shell(name, grid, leg["foot"], closed=False, thickness=0.07, levels=3, mat=P, inside=(x, y0 * fl, fd), ring_crease={2: 0.7}, col_crease={2: 0.5})
        M.finish(name, **RIM)
    name = f"Ankle{side}"
    M.shell(name, [M.arc(0.5 * fw, 0.42, 20, 160, 5, z=z, y=y, power=3.2) for z, y in ((-0.2, 0.1), (0.12, 0.22), (0.4 * fd, 0.2))], leg["foot"], closed=False, thickness=0.07, levels=3, mat=P,
            inside=(0, 0, 0.1), ring_crease={1: 0.7})
    M.finish(name, **RIM)

hp = M.Plates("Hips", pel, mat=P, thickness=0.09, chamfer=0.03, standoff=0.08, bolt_r=0.02)
hp.plate(F((0, 0.62, 0.22), (0, 1, -0.25), (0, 0, 1)), (1.4, 0.8), corner=(0.3, 0.3, 0.06, 0.06))
hp.finish()
M.ground(pel)
M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal"})
for side, leg in legs.items():
    thigh, shin = leg["links"]
    M.hose_bundle(f"HipHose{side}", M.sockets(leg["yoke"])["back"], M.sockets(thigh)["back_a"], 3, 0.03)
    M.hose_bundle(f"KneeHose{side}", M.sockets(thigh)["back_b"], M.sockets(shin)["back_a"], 4, 0.028)
print("RAMS", {k: sum(r is not None for r in v["rams"]) for k, v in legs.items()})
M.field_finale("seraph", t0, hero=(30.0, 3.0), rear=(180.0, 6.0))
