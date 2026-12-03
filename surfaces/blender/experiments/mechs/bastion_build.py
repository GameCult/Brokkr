"""BASTION beyond its hull's mass: the kit skeleton (quadruped.build), the wells, the plates, the hip housings, the
legs' dress and rams, the feet (feet.bastion_pads), the turret and gun, the magazines, the interceptors, the cooling.
Every part function takes the host it is authored on; every finished part is frozen (brokkr_kitbash.freeze).

Reconciliations with the design prompt (ruling concept-prompt-is-design-intent), each built as the prompt says:
  magazines     the sheet draws an open recess in the flank and, in plan, a box outside the rim. The prompt: recessed
                side compartments with segmented doors that open upward. Built: a recess in the flank band, a
                three-segment door hinged on its upper edge and standing open (the plan's box is the open door).
  interceptors  the sheet's inset shows one launcher; the hero scatters seven boxes on the dome. The prompt: spread
                round the shell's perimeter. Built: eight, evenly round the shoulder line, the inset's look.
  cooling       the rear view shows two bare radiator faces flush in the tail, the side view a block 2 m behind the
                hull, the plan nothing behind the tail. The prompt: under sculpted protective housings. Built: two
                housings (free cages) over the banks, standing 0.7 m behind the tail, the fins in their mouths.
  hips          the prompt: rotary housings at the hull's corners. Built: a fixed drum housing under each corner of the
                overhang, the thigh's drum turning in it.
  legs          front shorter and heavily armoured, rear longer with exposed hydraulics: as the sheet draws them."""
import json
import math
import os
import time

import bpy
from mathutils import Matrix, Vector

import bastion_form as BF
import bastion_body as BB
import massing as MS
import mechlib as M
import quadruped as Q

F, T = M.frame_at, Matrix.Translation
P, P2, CORE = "olive", "olive_light", "gunmetal"
FOOT_PIN = 0.1
RECORDS = {"hip_splay": ((-6.0, 14.0), "hip_splay"), "hip_pitch_front": ((-32.0, 32.0), "hip_pitch"), "hip_pitch_rear": ((-30.0, 34.0), "hip_pitch"),
           "knee_front": ((-35.0, 40.0), "knee"), "knee_rear": ((-40.0, 45.0), "knee"), "turret_yaw": ((-180.0, 180.0), "turret_yaw"), "gun_pitch": ((-8.0, 28.0), "gun_pitch"),
           "ankle": ((-30.0, 30.0), "ankle_pitch"), "ankle_roll": ((-22.0, 22.0), "ankle_roll")}
RX = lambda d: Matrix.Rotation(math.radians(d), 4, "X")  # noqa: E731
RY = lambda d: Matrix.Rotation(math.radians(d), 4, "Y")  # noqa: E731
RZ = lambda d: Matrix.Rotation(math.radians(d), 4, "Z")  # noqa: E731
TIMES = {}


def frozen(before):
    n = 0
    for o in list(bpy.data.objects):
        if o.name not in before and o.type == "MESH" and o.modifiers and not o.get("kit_frozen") and not o.hide_render:
            try:
                if "FINISHED" in bpy.ops.brokkr_kitbash.freeze(object_name=o.name):
                    n += 1
            except RuntimeError:
                pass
    return n


def part(name, fn, *args, **kw):
    before, t = set(bpy.data.objects.keys()), time.time()
    out = fn(*args, **kw)
    M.update()
    n = frozen(before)
    TIMES[name] = round(time.time() - t, 1)
    print(f"PART {name}: {TIMES[name]} s, {n} frozen", flush=True)
    return out


def geo(name, mat, host, build, smooth=38.0, bevel=0.0):
    g = M.Geo()
    build(g)
    obj = g.to_object(name, mat, host, smooth)
    if bevel:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width, mod.segments, mod.limit_method, mod.angle_limit = bevel, 1, "ANGLE", math.radians(25)
        for p in obj.data.polygons:
            p.use_smooth = False
    return obj


def disc(g, at, r, w, rings=3, bolts=12):
    """A rotary housing's face: a drum along at's z from 0 to w, its outer face stepped in `rings` rings to a hub."""
    prof = [(0, 0), (r, 0), (r, 0.72 * w)]
    for k in range(rings):
        r0, r1 = r * (1 - 0.8 * k / rings), r * (1 - 0.8 * (k + 0.55) / rings)
        z = w * (0.72 + 0.28 * (k % 2))
        prof += [(r0, z), (r1, z)]
    prof += [(0.16 * r, w * 1.05), (0, w * 1.05)]
    g.lathe(at, prof, 48)
    g.bolts(at @ T((0, 0, 0.72 * w)), 0.92 * r, bolts, 0.035 * r, 0.05 * r)
    return g


# --- wells and plates ---------------------------------------------------------------------------------------------------
CROWN = 7.6
MAG = dict(y0=-1.25, y1=1.05, z0=5.55, z1=6.55, depth=1.5)


def wells():
    """The cutters: the cockpit's recess under the nose's rim, a magazine's compartment in each flank band."""
    cuts = [MS.slab("Cockpit.cut", (0, 6.0, 5.2), (3.5, 1.9, 0.5), BB.I4)]
    for sx in (-1, 1):
        cuts.append(MS.slab(f"Magazine.cut.{'L' if sx < 0 else 'R'}", (sx * 4.6, 0.5 * (MAG["y0"] + MAG["y1"]), 0.5 * (MAG["z0"] + MAG["z1"])), (2 * MAG["depth"], MAG["y1"] - MAG["y0"], MAG["z1"] - MAG["z0"]), BB.I4))
    return cuts


def plates(skin, cuts):
    """The carapace split into its plates along the shoulder line and the quarters: fewer, bigger, each at its own
    depth. A plate is the mass's own surface (massing.plate), so they conform by construction."""
    g = 0.035
    up = lambda e: ((0, -0.065, -1), -(6.62 + e))        # noqa: E731  above the shoulder line
    low = lambda e: ((0, 0.065, 1), 6.62 - e)            # noqa: E731  below it
    rim = ((0, -0.085, -1), -5.27)                       # above the rim: the overhang's underside stays the mass
    H = MS.half
    made = []

    def add(name, keep, proud, wall, mat=P):
        o = MS.plate(name, skin, keep, proud=proud, wall=wall, mat=mat, cutters=cuts, bevel=0.03)
        if o is not None:
            made.append(o)
    add("Hull.Crown", [H("z", -1, CROWN)], 0.07, 0.1)
    add("Hull.Glacis", [H("x", 1, 1.85), H("x", -1, -1.85), H("y", -1, 2.3), H("z", 1, CROWN - 2 * g), H("z", -1, 5.52)], 0.15, 0.16)
    add("Hull.Tail", [H("x", 1, 1.15), H("x", -1, -1.15), H("y", 1, -2.7), H("z", 1, CROWN - 2 * g), rim], 0.12, 0.14)
    for sx, tag in ((-1, "L"), (1, "R")):
        side = lambda at: H("x", -sx, sx * at)           # noqa: E731  outboard of |x| = at
        for name, extra, proud, wall, mat in (
                ("CheekUp", [side(1.85 + 2 * g), H("y", -1, 1.5), up(g)], 0.08, 0.12, P),
                ("CheekBand", [side(1.85 + 2 * g), H("y", -1, 1.5), low(g), rim], 0.13, 0.16, P),
                ("FlankUp", [side(1.0), H("y", 1, 1.5 - 2 * g), H("y", -1, -2.0), up(g)], 0.05, 0.1, P2),
                ("FlankBand", [side(1.0), H("y", 1, 1.5 - 2 * g), H("y", -1, -2.0), low(g), rim], 0.17, 0.2, P),
                ("RearUp", [side(1.15 + 2 * g), H("y", 1, -2.0 - 2 * g), up(g)], 0.09, 0.12, P),
                ("RearBand", [side(1.15 + 2 * g), H("y", 1, -2.0 - 2 * g), low(g), rim], 0.12, 0.15, P2)):
            add(f"Hull.{name}.{tag}", [H("z", 1, CROWN - 2 * g)] + extra, proud, wall, mat)
    add("Hull.Chin", [H("x", 1, 2.0), H("x", -1, -2.0), H("y", -1, 4.75), H("z", 1, 4.9), H("z", -1, 3.75)], 0.1, 0.14, P2)
    return made


def cockpit(host):
    """RECESSED COCKPIT & SENSOR SUITE inset: a narrow armoured visor deep under the nose's rim, a row of lamps."""
    def build(g):
        g.box(T((0, 5.45, 5.2)), (3.3, 0.3, 0.46))
        for x in (-1.2, 0.0, 1.2):
            g.box(T((x, 5.62, 5.2)), (0.12, 0.2, 0.46))
    geo("Cockpit.frame", CORE, host, build)
    geo("Cockpit.visor", "glass", host, lambda g: [g.box(T((x, 5.61, 5.22)) @ RX(-12), (1.05, 0.05, 0.3)) for x in (-0.6, 0.6)])
    geo("Cockpit.lamps", "glow_blue", host, lambda g: [g.box(T((x, 5.64, 5.07)), (0.22, 0.04, 0.05)) for x in (-1.0, -0.45, 0.45, 1.0)])
    # the cheeks' lamp slots under the rim, either side (the hero's light bars)
    for sx in (-1, 1):
        at = F((sx * 3.3, 5.02, 4.98), (sx * 0.45, 1, -0.1))
        geo(f"Cheek.lamp.{sx}", CORE, host, lambda g: g.box(at, (1.3, 0.34, 0.5)), bevel=0.02)
        geo(f"Cheek.glow.{sx}", "lamp", host, lambda g: g.box(at @ T((0.2, 0.0, 0.26)), (0.42, 0.09, 0.02)))


def magazine(host, sx):
    """LATERAL MISSILE MAGAZINE inset: missiles lying in three tiers in a framed compartment in the flank band; the
    prompt's segmented door, hinged on the upper edge, open upward."""
    import hardpoint as HP
    tag = "L" if sx < 0 else "R"
    y0, y1, z0, z1 = MAG["y0"], MAG["y1"], MAG["z0"], MAG["z1"]
    w, h = y1 - y0, z1 - z0
    face = F((sx * 4.3, 0.5 * (y0 + y1), 0.5 * (z0 + z1)), (sx, 0, 0.0), (0, 0, 1))     # z outboard, y up, x along the hull
    b = M.Build(f"Magazine.{tag}", host, None)
    fr = b["gunmetal"]
    for u in (-0.5 * w - 0.06, 0.5 * w + 0.06):
        fr.box(face @ T((u, 0, -0.2)), (0.12, h + 0.24, 0.6))
    for v in (-0.5 * h - 0.06, 0.5 * h + 0.06):
        fr.box(face @ T((0, v, -0.2)), (w + 0.24, 0.12, 0.6))
    fr.box(face @ T((0, 0, -0.95)), (w, h, 0.1))
    if "warhead" not in M.MATS:
        M.material("warhead", (0.2, 0.07, 0.04), 0.1, 0.45, coat=0.3)
    for row in range(3):
        v = (row - 1) * 0.3
        for col in range(2):
            for lane in range(2):
                at = face @ T(((lane - 0.5) * 1.1, v, -0.3 - 0.36 * col)) @ RY(90)
                b["machine"].lathe(at @ T((0, 0, -0.48)), [(0, 0), (0.12, 0), (0.12, 0.8), (0.07, 0.94), (0, 0.98)], 16)
                b["warhead"].lathe(at @ T((0, 0, -0.48)), [(0.125, 0.12), (0.125, 0.2), (0.125, 0.2)], 16)
                b["warhead"].lathe(at @ T((0, 0, 0.1)), [(0.123, 0), (0.123, 0.22), (0.072, 0.36), (0.0, 0.4)], 16)
        fr.box(face @ T((0, v - 0.15, -0.5)), (w, 0.03, 0.8))
    # the door: three segments, each hinged on the last, standing open upward
    hinge = face @ T((0, 0.5 * h + 0.08, 0.06))
    seg = h / 3 + 0.03
    at = hinge
    for k, turn in enumerate((-78.0, -22.0, -14.0)):
        at = at @ RX(turn)
        b["gunmetal"].rod(at @ Vector((-0.5 * w, 0, 0)), at @ Vector((0.5 * w, 0, 0)), 0.035, 10)
        b[P if k != 1 else P2].prism(at @ T((0, -0.5 * seg, 0.0)), M.rect(w + 0.2, seg - 0.03, 0.04), 0.08, 0.02)
        at = at @ T((0, -seg, 0))
    for s in (-1, 1):
        b["steel"].rod(face @ Vector((s * 0.46 * w, 0.45 * h, 0.0)), hinge @ RX(-78.0) @ Vector((s * 0.46 * w, -0.8 * seg, 0.0)), 0.03, 8)
    return b.done()


def interceptor(name, host, at, yaw):
    """PERIMETER INTERCEPTOR LAUNCHER inset: a small box of four tubes, two over two, with a hooded sight on its
    cheek, trunnioned in a fork on a turning pedestal. `at` is the pedestal's foot, z out of the shell."""
    b = M.Build(name, host, at @ RZ(yaw))
    g, m = b[P2], b["gunmetal"]
    m.lathe(Matrix.Identity(4), [(0, 0), (0.3, 0), (0.3, 0.06), (0.2, 0.1), (0.2, 0.22), (0, 0.22)], 20)
    for s in (-1, 1):
        m.box(T((s * 0.33, 0, 0.42)), (0.07, 0.24, 0.5))
        m.cylinder(T((s * 0.38, 0, 0.5)) @ RY(90), 0.08, 0.06, 12)
    box = T((0, 0.02, 0.5)) @ RX(-12)
    g.box(box, (0.56, 0.7, 0.46))
    for i in (-1, 1):
        for j in (-1, 1):
            m.tube(box @ T((i * 0.13, 0.3, j * 0.11)) @ RX(-90), 0.105, 0.08, 0.12, 14)
    m.box(box @ T((0.2, -0.05, 0.3)), (0.14, 0.3, 0.12))
    b["glass"].cylinder(box @ T((0.2, 0.11, 0.3)) @ RX(90), 0.04, 0.02, 10)
    return b.done()


def cooling(host):
    """REAR COOLING ARRAYS inset under the prompt's sculpted housings: two fin banks on the tail, each under a
    housing that is a minimal free cage (an arched hood open to the rear), a manifold between them."""
    out = []
    for sx in (-1, 1):
        tag = "L" if sx < 0 else "R"
        c = Vector((sx * 2.25, -5.6, 6.3))
        w, d, h = 1.6, 1.8, 2.2
        # the hood: authored on its right half and mirrored; front (toward the hull), crown and flank, open behind and below
        verts = [[0.0, 0.5 * d, 0.5 * h + 0.05], [0.0, -0.5 * d, 0.5 * h + 0.2],
                 [0.5 * w, 0.5 * d, 0.32 * h], [0.5 * w, -0.5 * d, 0.4 * h],
                 [0.56 * w, 0.42 * d, -0.5 * h], [0.56 * w, -0.5 * d, -0.5 * h],
                 [0.0, 0.62 * d, -0.1 * h], [0.5 * w, 0.6 * d, -0.2 * h]]
        faces = [[0, 1, 3, 2], [2, 3, 5, 4], [6, 0, 2, 7]]
        sheet = {"verts": verts, "faces": faces, "creases": [[2, 3, 0.7], [0, 2, 0.5]], "mirror": True, "rim": 0.6}
        out.append(MS.cage_shell(f"Cooling.hood.{tag}", sheet, host, T(c), mat=P, thickness=0.14, levels=2, bevel=0.03, inside=(0, 0, -0.3)))

        def fins(g):
            n = 15
            for k in range(n):
                g.box(T(c + Vector(((k - (n - 1) / 2) * 0.085, -0.25, -0.1))), (0.03, 1.2, 1.9))
        out.append(geo(f"Cooling.fins.{tag}", "machine", host, fins, smooth=5))

        def core(g):
            g.box(T(c + Vector((0, 0.1, -0.15))), (1.36, 1.5, 1.7))
            g.box(T(c + Vector((0, -0.86, -1.1))), (1.42, 0.12, 0.14))
            g.box(T(c + Vector((0, -0.86, 0.82))), (1.42, 0.12, 0.14))
        out.append(geo(f"Cooling.core.{tag}", CORE, host, core))

    def manifold(g):
        g.box(T((0, -5.5, 5.75)), (3.0, 1.2, 1.3))
        for z in (5.4, 5.9, 6.3):
            g.rod((-1.5, -6.05, z), (1.5, -6.05, z), 0.11, 12)
        g.box(T((0, -5.8, 4.9)), (1.8, 0.9, 0.7))
    out.append(geo("Cooling.manifold", CORE, host, manifold))
    return out


# --- legs -----------------------------------------------------------------------------------------------------------
def hip_housing(tag, host, hip, rear):
    """The rotary housing at a corner of the hull: a fixed drum under the overhang, on the hull's flank, the thigh's
    drum turning in it. Authored in the world (the trunk's frame)."""
    sx = -1 if tag[-1] == "l" else 1
    r = 1.3 if rear else 0.98
    hip = Vector(hip)
    inner = 2.3

    def fixed(g):
        at = F((sx * inner, hip.y, hip.z), (sx, 0, 0), (0, 0, 1))
        g.lathe(at, [(0, 0), (1.02 * r, 0), (1.02 * r, abs(hip.x) - inner - 0.5), (0.9 * r, abs(hip.x) - inner - 0.42), (0, abs(hip.x) - inner - 0.42)], 48)
        # the bracket up into the overhang
        g.box(T((sx * (inner + 0.6), hip.y, hip.z + 0.75 * r)), (1.3, 1.5 * r, 1.4 * r))
    geo(f"Hip.housing.{tag}", CORE, host, fixed)
    geo(f"Hip.collar.{tag}", "machine", host, lambda g: (g.lathe(F((sx * (abs(hip.x) - 0.52), hip.y, hip.z), (sx, 0, 0), (0, 0, 1)),
                                                              [(1.08 * r, 0), (1.08 * r, 0.14), (0.96 * r, 0.14), (0.96 * r, 0)], 48),
                                                      g.bolts(F((sx * (abs(hip.x) - 0.38), hip.y, hip.z), (sx, 0, 0), (0, 0, 1)), 1.02 * r, 20, 0.035, 0.04)))


def shield_sheet(w, top, bottom, lead, crown, back):
    """A leg's guard plate as a minimal free cage, right half (mirrored): a front face from `top` to `bottom` (z,
    down the limb is negative) standing `lead` before the limb's axis and `crown` further at its middle, a side
    wrapped back to `back`, a hood over the top. Ten authored vertices."""
    mid = 0.45 * top + 0.55 * bottom
    verts = [[0, lead + 0.1, top + 0.1], [0, lead + crown, mid], [0, lead + 0.05, bottom - 0.1],          # the seam
             [0.5 * w, lead - 0.05, top], [0.52 * w, lead + 0.7 * crown, mid], [0.44 * w, lead - 0.05, bottom],   # the front's edge
             [0.56 * w, back, top - 0.05], [0.58 * w, back + 0.05, mid], [0.5 * w, back + 0.1, bottom + 0.1],     # the side's rear edge
             [0, back + 0.1, top + 0.22]]                                                                    # the hood's rear, on the seam
    faces = [[0, 3, 4, 1], [1, 4, 5, 2], [3, 6, 7, 4], [4, 7, 8, 5], [9, 6, 3, 0]]
    return {"verts": verts, "faces": faces, "creases": [[3, 4, 0.75], [4, 5, 0.75], [0, 3, 0.5]], "mirror": True, "rim": 0.7}


def leg_dress(tag, bones, pose):
    """One leg's machinery and armour on its bones (z up the segment, toward its upper joint; x the pin).
    Front: a short stout girder, a great guard plate before the thigh that hides the hip from the front, a smaller
    one down the shin. Rear: REAR LEG PROPULSION ASSEMBLY inset - a long open twin-beam thigh, two exposed chromed
    rams from the hip's housing to the hock, a great layered hip disc, a guard plate behind the lower thigh."""
    rear, sx = tag[0] == "r", (-1 if tag[-1] == "l" else 1)
    th, sh, hipb = bones[f"Thigh.{tag}"], bones[f"Shin.{tag}"], bones[f"Bone.hip_splay.{tag}"]
    l1, l2 = (float(json.loads(o["kit_params"])["length"]) for o in (th, sh))
    r_hip, r_knee = (1.22, 0.62) if rear else (0.9, 0.56)
    out = F((0, 0, 0), (sx, 0, 0), (0, 0, 1))                # a frame whose z is outboard

    def thigh(g):
        if rear:
            for s in (-1, 1):
                g.sweep([(s * 0.52, 0, 0), (s * 0.52, 0, -l1)], [(-0.09, -0.3), (0.09, -0.3), (0.09, 0.3), (-0.09, 0.3)], (0, 1, 0))
            for z in (0.3, 0.52, 0.74):
                g.box(T((0, 0.12, -z * l1)), (1.0, 0.18, 0.24))
            g.cylinder(T((0, 0, -l1)) @ RY(90), 0.3, 1.3, 20)
        else:
            g.box(T((0, 0, -0.5 * l1)), (0.9, 0.8, l1))
            g.box(T((0, -0.36, -0.5 * l1)), (0.6, 0.3, 0.7 * l1))
    geo(f"Thigh.girder.{tag}", CORE, th, thigh, bevel=0.015)

    def drums(g):
        disc(g, out @ T((0, 0, 0.1)), r_hip, 0.62 if rear else 0.5, rings=4 if rear else 3, bolts=20 if rear else 14)
        g.cylinder(RY(90), 0.82 * r_hip, 1.0, 40)
        kn = T((0, 0, -l1))
        disc(g, kn @ out @ T((0, 0, 0.42)), r_knee, 0.22, rings=2, bolts=10)
        g.cylinder(kn @ RY(90), r_knee, 0.84, 32)
        disc(g, kn @ F((0, 0, 0), (-sx, 0, 0), (0, 0, 1)) @ T((0, 0, 0.42)), 0.8 * r_knee, 0.14, rings=2, bolts=8)
    geo(f"Thigh.drums.{tag}", "machine", th, drums)

    def shin(g):
        g.box(T((0, 0, -0.5 * l2)), (0.74, 0.7, l2))
        g.cylinder(T((0, 0, -l2)) @ RY(90), 0.4, 1.0, 24)
        if rear:
            g.box(T((0, 0.3, -0.45 * l2)), (0.5, 0.4, 0.7 * l2))
    geo(f"Shin.column.{tag}", CORE, sh, shin, bevel=0.015)
    made = []
    if rear:
        # the guard plate behind the lower thigh (the hero's plate standing up from the hock), its face aft
        sheet = shield_sheet(1.5, -0.42 * l1, -l1 - 0.25, 0.62, 0.16, 0.05)
        made.append(MS.cage_shell(f"Thigh.guard.{tag}", sheet, th, RZ(180), mat=P, thickness=0.12, levels=2, bevel=0.025, inside=(0, 0, -0.7 * l1)))
        # the propulsion rams: from the fixed housing under the hip, either side of the beams' middle, to the hock
        M.update()
        to_hip = hipb.matrix_world.inverted() @ th.matrix_world
        a = [to_hip @ Vector((0, y, z)) for y in (0.7, 0.95, 1.2) for z in (0.3, 0.0, -0.3)]
        fit, objs = Q.drive(f"Leg.ram.{tag}", hipb, th, a, [(0, 0.34, -k * l1) for k in (0.9, 0.8, 0.7)], 0.15, RECORDS["hip_pitch_rear"][0], twin=0.26)
        made += objs
    else:
        # the thigh's guard hangs upright at the stance, a boxed shroud before the hip and over the knee: the concept's
        # front leg reads as a pillar, whatever the thigh's lean under it
        M.update()
        upright = (th.matrix_world.inverted() @ hipb.matrix_world).to_3x3().to_4x4()
        knee = upright.inverted() @ Vector((0, 0, -l1))
        sheet = shield_sheet(2.0, 1.0, knee.z - 0.45, knee.y + 0.55, 0.14, 0.4)
        made.append(MS.cage_shell(f"Thigh.guard.{tag}", sheet, th, upright @ T((sx * 0.25, 0, 0)), mat=P, thickness=0.14, levels=2, bevel=0.03, inside=(0, 0, 0.5 * knee.z)))
        sheet = shield_sheet(1.45, 0.25, -l2 + 0.1, 0.5, 0.12, -0.2)
        made.append(MS.cage_shell(f"Shin.guard.{tag}", sheet, sh, T((sx * 0.1, 0, 0)), mat=P2, thickness=0.11, levels=2, bevel=0.025, inside=(0, 0, -0.5 * l2)))
        to_hip = hipb.matrix_world.inverted() @ th.matrix_world
        a = [to_hip @ Vector((0, y, z)) for y in (-0.5, -0.75, -1.0) for z in (0.9, 0.6, 0.3)]
        fit, objs = Q.drive(f"Leg.ram.{tag}", hipb, th, a, [(0, -0.52, -k * l1) for k in (0.95, 0.8, 0.65)], 0.11, RECORDS["hip_pitch_front"][0])
        made += objs
    return made


def foot(tag, bones, pose):
    import feet
    an = bones[f"Ankle.{tag}"]
    drop = pose[f"ankle_{tag}"][2]
    f = feet.bastion_pads(f"Foot.{tag}", None, width=2.3, length=2.7, drop=drop, pin_r=FOOT_PIN, heel=0.24 if tag[0] == "f" else 0.2)
    M.attach(f.core, "tongue_roll", an, "roll", 0.0)
    f.level(0.0)
    Q.record(f.core, "ankle_roll", RECORDS)
    f.done()
    return f


# --- turret -------------------------------------------------------------------------------------------------------------
def turret_ring(host):
    """The reinforced circular bearing on the crown (the plan view's ring): a bolted outer race on the deck."""
    def build(g):
        at = T(BF.RING)
        r = BF.RING_R
        g.lathe(at, [(1.42 * r, -0.2), (1.42 * r, 0.1), (1.3 * r, 0.16), (1.12 * r, 0.16), (1.12 * r, 0.3), (0.9 * r, 0.3), (0.9 * r, -0.2)], 72)
        g.bolts(at @ T((0, 0, 0.16)), 1.2 * r, 36, 0.045, 0.05)
    return geo("Turret.ring", "machine", host, build)


def turret(tb):
    """MAIN BALLISTIC TURRET inset: a low faceted housing, the receiver built into it, a raised cupola block at its
    rear left with a hatch, sight boxes on its roof. Authored on the Turret bone: origin on the ring's centre, the
    trunnion ahead of it."""
    r = BF.RING_R

    def body(g):
        g.hull([(1.45, 2.0, 0.28), (1.6, 0.6, 0.22), (1.55, -1.7, 0.25), (0.9, -2.3, 0.3), (1.2, 1.95, 1.0), (1.3, 0.3, 1.2), (1.2, -1.6, 1.25), (0.7, -2.1, 1.15), (0.6, 2.25, 0.35), (0.55, 2.2, 0.92)], mirror=True)
    out = [geo("Turret.housing", P, tb, body, bevel=0.03)]
    out.append(geo("Turret.race", "machine", tb, lambda g: g.lathe(Matrix.Identity(4), [(0, 0.05), (0.88 * r, 0.05), (0.88 * r, 0.3), (0, 0.3)], 64)))

    def top(g):
        g.hull([(0.15, -1.8, 1.1), (1.1, -1.8, 1.1), (1.1, -0.45, 1.1), (0.15, -0.45, 1.1), (0.27, -1.68, 1.72), (0.98, -1.68, 1.72), (0.98, -0.62, 1.64), (0.27, -0.62, 1.64)])
        g.hull([(-1.05, -1.65, 1.1), (-0.2, -1.65, 1.1), (-0.2, -0.7, 1.1), (-1.05, -0.7, 1.1), (-0.95, -1.53, 1.48), (-0.3, -1.53, 1.48), (-0.3, -0.82, 1.42), (-0.95, -0.82, 1.42)])
        g.box(T((0.75, 0.9, 1.2)), (0.55, 0.75, 0.3))
        g.box(T((-0.7, 0.6, 1.2)), (0.7, 0.9, 0.16))
    out.append(geo("Turret.cupola", P2, tb, top, bevel=0.025))
    out.append(geo("Turret.hatch", CORE, tb, lambda g: (g.cylinder(T((0.62, -1.15, 1.72)), 0.32, 0.07, 20), g.box(T((0.75, 1.3, 1.2)), (0.32, 0.06, 0.18)))))
    # cheek plates stepped off the housing's sides
    for sx in (-1, 1):
        out.append(geo(f"Turret.cheek.{sx}", P2, tb, lambda g: g.hull([(sx * 1.62, 1.6, 0.4), (sx * 1.72, 0.5, 0.36), (sx * 1.7, -1.3, 0.4), (sx * 1.42, 1.55, 0.95), (sx * 1.47, 0.3, 1.1), (sx * 1.42, -1.2, 1.14),
                                                                      (sx * 1.5, 1.6, 0.4), (sx * 1.55, -1.3, 0.4)]), bevel=0.025))
    return out


def gun(gb):
    """The gun on the Gun bone (origin on the trunnion, y down the bore): a boxed mantlet, a short heavy barrel of
    stepped sleeves, a banded muzzle with a thick lip, the recoil sleeve at its root."""
    import hardpoint as HP
    out = [geo("Gun.mantlet", P, gb, lambda g: g.hull([(0.66, -0.25, -0.34), (0.66, -0.25, 0.36), (0.55, 0.75, -0.3), (0.55, 0.75, 0.33), (0.36, 1.05, -0.25), (0.36, 1.05, 0.28)], mirror=True), bevel=0.025)]

    def tube(g):
        at = HP.Y(0.9)
        HP.barrel(g, at, [(0.0, 0.4), (0.8, 0.4), (0.85, 0.33), (1.7, 0.31), (1.75, 0.37), (1.95, 0.37), (2.0, 0.3), (2.35, 0.3), (2.4, 0.4), (3.05, 0.4), (3.1, 0.36)], 0.22, depth=1.4, lip=0.05)
        for z in (2.5, 2.68, 2.86):
            g.lathe(at, [(0.43, z), (0.43, z + 0.09), (0.4, z + 0.09), (0.4, z)], 40)
    out.append(geo("Gun.barrel", "machine", gb, tube))
    out.append(geo("Gun.trunnion", CORE, gb, lambda g: g.cylinder(RY(90), 0.3, 1.5, 24)))
    return out


def detail():
    """The detail pass by surface.py on the plates (its Skin reads a massing plate's own face): the 03 on each cheek
    band, the wings on the chin, panel lines, bolt rows inside the rims, hatches on the upper plates. A feature that
    misses its plate is reported, not drawn. Returns (made, failed)."""
    import surface as S
    S.materials()
    made, failed = [0], []

    def on(plate, steps):
        if plate not in bpy.data.objects:
            failed.append(f"{plate}: no such plate")
            return
        try:
            skin = S.Skin(plate)
        except BaseException as error:
            failed.append(f"{plate}: {type(error).__name__} {error}")
            return
        for label, step in steps:
            try:
                step(skin)
                made[0] += 1
            except BaseException as error:
                failed.append(f"{plate} {label}: {type(error).__name__} {error}")
        try:
            skin.prune()
            skin.commit()
        except BaseException as error:
            failed.append(f"{plate} commit: {type(error).__name__} {error}")

    def rim(k, spacing=0.4):
        return (f"bolts on rim {k}", lambda s: S.bolt_row(s, S.along(s, ("rim", k), spacing=spacing, offset=0.12, margin=0.2), r=0.03))
    for sx, tag in ((-1, "L"), (1, "R")):
        side = ((sx * 9.0, 3.2, 5.9), (-sx, 0, 0))
        on(f"Hull.CheekBand.{tag}", [("03", lambda s: S.numeral(s, s.at(*side), "03", 0.75, "marking_fresh")), rim(0),
                                     ("hatch", lambda s: S.hatch(s, s.at((sx * 9.0, 2.0, 5.75), (-sx, 0, 0)), size=(0.6, 0.5)))])
        on(f"Hull.CheekUp.{tag}", [rim(0), ("hatch", lambda s: S.hatch(s, s.at((sx * 3.0, 3.2, 12.0), (0, 0, -1), up=(0, 1, 0)), size=(0.8, 0.6))),
                                   ("port", lambda s: S.access_port(s, s.at((sx * 3.4, 2.2, 12.0), (0, 0, -1), up=(0, 1, 0)), r=0.16))])
        on(f"Hull.RearUp.{tag}", [rim(0), ("louvres", lambda s: S.louvre_bank(s, s.at((sx * 2.6, -3.4, 12.0), (0, 0, -1), up=(0, 1, 0)), size=(0.9, 0.6), slats=6))])
        on(f"Hull.RearBand.{tag}", [rim(0), ("port", lambda s: S.access_port(s, s.at((sx * 9.0, -3.2, 6.3), (-sx, 0, 0)), r=0.18))])
        on(f"Hull.FlankUp.{tag}", [rim(0)])
    on("Hull.Chin", [("wings", lambda s: S.emblem(s, s.at((0, 9.0, 4.45), (0, -1, 0)), "wings", 0.6, "marking_fresh")), rim(0)])
    on("Hull.Glacis", [rim(0), ("hatch", lambda s: S.hatch(s, s.at((0.9, 4.4, 12.0), (0, 0, -1), up=(0, 1, 0)), size=(0.7, 0.6))),
                       ("panel", lambda s: S.inset(s, s.at((-0.8, 4.6, 12.0), (0, 0, -1), up=(0, 1, 0)), size=(0.8, 0.5)))])
    on("Hull.Crown", [rim(0, 0.5)])
    print(f"DETAIL {made[0]} features made; {len(failed)} failed", flush=True)
    for f in failed:
        print("  DETAIL failed:", f, flush=True)
    return made[0], failed


# --- the build ------------------------------------------------------------------------------------------------------------
def run(mass, at, stand):
    pose = {k: list(v) for k, v in stand.items()}
    ring = BF.RING
    trunnion = (0.0, 1.75, ring[2] + 0.68)
    bones = part("skeleton", Q.build, pose, RECORDS, pin=2 * FOOT_PIN, turret={"ring": list(ring), "trunnion": list(trunnion), "yaw": 0.0, "pitch": 2.0})
    trunk = bones["Trunk"]
    print("SKELETON miss", round(Q.miss(bones, pose), 4), "m", flush=True)
    mass.parent = trunk
    for t in Q.LEGS:
        part(f"hip {t}", hip_housing, t, trunk, pose[f"hip_{t}"], t[0] == "r")
        part(f"leg {t}", leg_dress, t, bones, pose)
        part(f"foot {t}", foot, t, bones, pose)
    part("turret ring", turret_ring, trunk)
    part("turret", turret, bones["Aim.Turret"])
    part("gun", gun, bones["Aim.Gun"])
    part("cooling", cooling, trunk)
    if at >= 2:
        skin = mass.copy()
        skin.data = mass.data.copy()
        bpy.context.scene.collection.objects.link(skin)
        skin.hide_render = True
        M.update()
        cuts = wells()
        MS.carve(mass, cuts)
        part("cockpit", cockpit, trunk)
        for sx in (-1, 1):
            part(f"magazine {sx}", magazine, trunk, sx)
    if at >= 3:
        M.assign(mass, CORE)
        before = set(bpy.data.objects.keys())
        t = time.time()
        made = plates(skin, cuts)
        for o in made:
            o.parent = trunk
        if at >= 4:
            detail()
        M.update()
        TIMES["plates"] = round(time.time() - t, 1)
        print(f"PART plates: {TIMES['plates']} s, {frozen(before)} frozen", flush=True)
        n = 8
        for k in range(n):
            a = math.radians(22.5 + 360.0 * k / n)
            d = Vector((math.sin(a), math.cos(a), 0))
            hit = ray_down(skin, d * 1.0 + Vector((d.x * 2.9, d.y * 3.6, 0)))
            if hit:
                part(f"interceptor {k}", interceptor, f"Interceptor.{k}", trunk, T(hit[0] - Vector((0, 0, 0.12))), -math.degrees(a))
    if at >= 2:
        bpy.data.objects.remove(skin, do_unlink=True)
    report = Q.report(trunk, more=[bones[f"Ankle.{t}"] for t in Q.LEGS])
    rows = report["joints"]
    print("JOINTS", report["schema"], len(rows), "rows;", json.dumps({m: sum(1 for r in rows if r["mechanism"] == m) for m in sorted({str(r["mechanism"]) for r in rows})}), flush=True)
    out = os.environ.get("MECH_OUT")
    if out:
        with open(os.path.join(out, "bastion", "bastion_joints.json"), "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=1)
    print("TIMES", json.dumps(TIMES), flush=True)
    return bones


def ray_down(obj, xy):
    """Where a ray straight down meets the mass at a plan point: (point, normal) in the world."""
    ok, loc, nor, _ = obj.ray_cast(obj.matrix_world.inverted() @ Vector((xy.x, xy.y, 20.0)), Vector((0, 0, -1)))
    return (obj.matrix_world @ loc, (obj.matrix_world.to_3x3() @ nor).normalized()) if ok else None
