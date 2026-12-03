"""BASTION beyond its hull's mass, second pass: the kit skeleton (quadruped.build), the head's visor, the magazines,
the legs as armoured housings on rotary bearings with their rams (ram core), the feet (feet.bastion_pads), the
turret and gun, the interceptors, the cooling assemblies under their housings, the surface detail.
Every part function takes the host it is authored on; every finished part is frozen (brokkr_kitbash.freeze).

Rebuilt in this pass: the hull (bastion_body: hard plates), the visor, the hip housings, both leg dresses, the
cooling, the detail. Carried over from the first pass unchanged in form: magazine, interceptor, foot, turret, gun.

Reconciliations with the design prompt (ruling concept-prompt-is-design-intent), each built as the prompt says:
  magazines     the sheet draws an open recess in the flank and, in plan, a box outside the rim. The prompt: recessed
                side compartments with segmented doors that open upward. Built: a framed compartment in the flank, a
                three-segment door hinged on its upper edge and standing open (the plan's box is the open door).
  interceptors  the sheet's inset shows one launcher; the hero scatters seven boxes on the deck. The prompt: spread
                round the shell's perimeter. Built: eight, on the pods and the flank roofs, the inset's look.
  cooling       the rear view shows two framed radiator faces either side of the tail, the hero a ribbed housing with
                a grille in its flank, the side view a block 1.3 m behind the tail. Built: two housings, each a
                hood over a ribbed wall, radiator faces to the rear and in the flank, a machinery block between.
  legs          front shorter and heavily armoured, rear longer with exposed hydraulics: as the sheet draws them."""
import json
import math
import os
import time

import bpy
from mathutils import Matrix, Quaternion, Vector

import bastion_form as BF
import bastion_body as BB
import massing as MS
import mechlib as M
import quadruped as Q

F, T = M.frame_at, Matrix.Translation
P, P2, CORE = BF.P, BF.P2, BF.CORE
FOOT_PIN = 0.1
LEAN_FRONT = 18.0      # degrees a front thigh's housing stands off upright (the side view)
RECORDS = {"hip_splay": ((-6.0, 14.0), "hip_splay"), "hip_pitch_front": ((-32.0, 32.0), "hip_pitch"), "hip_pitch_rear": ((-30.0, 34.0), "hip_pitch"),
           "knee_front": ((-35.0, 40.0), "knee"), "knee_rear": ((-40.0, 45.0), "knee"), "turret_yaw": ((-180.0, 180.0), "turret_yaw"), "gun_pitch": ((-8.0, 28.0), "gun_pitch"),
           "ankle": ((-30.0, 30.0), "ankle_pitch"), "ankle_roll": ((-22.0, 22.0), "ankle_roll")}
RX = lambda d: Matrix.Rotation(math.radians(d), 4, "X")  # noqa: E731
RY = lambda d: Matrix.Rotation(math.radians(d), 4, "Y")  # noqa: E731
RZ = lambda d: Matrix.Rotation(math.radians(d), 4, "Z")  # noqa: E731
TIMES = {}
HARD = {}        # every hard plate's report: kind, corners, facets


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


def hard(name, points, host, mat=P, bevel=0.035, clad=None, seed=0, **kw):
    """massing.hard, reported; `clad` is a test (normal, centre) of which facets take detail plating."""
    obj = MS.hard(name, points, host, mat, bevel=bevel, **kw)
    HARD[name] = {"kind": "hard", "corners": len(obj.data.vertices), "facets": len(obj.data.polygons)}
    if clad:
        g, bolts = M.Geo(), M.Geo()
        if MS.clad(obj, g, keep=clad, min_area=0.5, seed=seed, inset=0.09, bolts=bolts):
            bolts.to_object(name + ".bolts", "gunmetal", host)
            o = g.to_object(name + ".panels", P2 if mat == P else P, host, 1.0)
            mod = o.modifiers.new("Bevel", "BEVEL")
            mod.width, mod.segments, mod.limit_method, mod.angle_limit = 0.012, 1, "ANGLE", math.radians(20)
            for p in o.data.polygons:
                p.use_smooth = False
    return obj


def box_pts(x0, x1, y0, y1, z0, z1):
    return [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]


def ring8(w, y0, y1, c):
    """A chamfered rectangle's eight corners: w across x, from y0 to y1."""
    return [(-w / 2 + c, y0), (w / 2 - c, y0), (w / 2, y0 + c), (w / 2, y1 - c), (w / 2 - c, y1), (-w / 2 + c, y1), (-w / 2, y1 - c), (-w / 2, y0 + c)]


def housing_pts(sections):
    """A housing's corners from its sections down a limb: [(z, width, y0, y1, chamfer)]."""
    return [(x, y, z) for z, w, y0, y1, c in sections for x, y in ring8(w, y0, y1, c)]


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


def stack(g, at, bolts=20):
    """A rear hip's bearing as the hero draws it: a drum, a flange, two stepped discs and a hub along at's z, bolted,
    the second step webbed with eight ribs."""
    g.lathe(at, [(0, 0.55), (1.2, 0.55), (1.2, 0.8), (1.32, 0.8), (1.32, 0.88), (1.0, 0.88), (1.0, 1.06), (0.78, 1.06), (0.78, 1.2), (0.3, 1.2), (0.3, 1.32), (0, 1.32)], 56)
    g.bolts(at @ T((0, 0, 0.88)), 1.16, bolts, 0.04, 0.05)
    g.bolts(at @ T((0, 0, 1.2)), 0.54, 10, 0.035, 0.04)
    for k in range(8):
        g.box(at @ RZ(45.0 * k + 22.5) @ T((0.89, 0, 1.13)), (0.2, 0.08, 0.14))
    return g


# --- the head ------------------------------------------------------------------------------------------------------------
def cockpit(host):
    """RECESSED COCKPIT & SENSOR SUITE inset: a narrow armoured visor deep under the brow, three panes round the
    head's front and its two chamfers, dark glass between an upper and a lower armoured lid, two sensor lamps."""
    V = BF.VISOR
    z0, z1, yf, h, (wx, wy), yb, (g0, g1) = V["z0"], V["z1"], V["front"], V["half"], V["wing"], V["back"], V["glass"]
    MS.hard("Cockpit.tub", [(x, y, z) for z in (z0, z1) for x, y in ((0, yf), (h, yf), (wx, wy), (wx, yb), (0, yb))], host, CORE, mirror=True, bevel=0.0)
    zc, gh = 0.5 * (g0 + g1), g1 - g0
    n = Vector((yf - wy, wx - h, 0)).normalized()
    length = math.hypot(wx - h, wy - yf)
    wing = lambda sx, lift: F((sx * (0.5 * (h + wx) + n.x * lift), 0.5 * (yf + wy) + n.y * lift, 0), (sx * n.x, n.y, 0))   # noqa: E731

    def glass(g):
        g.box(T((0, yf + 0.02, zc)), (2 * h - 0.14, 0.04, gh))
        for sx in (-1, 1):
            g.box(wing(sx, 0.02) @ T((0, zc, 0)), (length - 0.16, gh, 0.04))
    geo("Cockpit.visor", "glass", host, glass)

    def lids(g):
        for za, zb in ((g1, z1), (z0, g0)):
            g.box(T((0, yf + 0.05, 0.5 * (za + zb))), (2 * h + 0.06, 0.12, zb - za))
            for sx in (-1, 1):
                g.box(wing(sx, 0.05) @ T((0, 0.5 * (za + zb), 0)), (length + 0.04, zb - za, 0.12))
        for sx in (-1, 1):
            g.box(T((sx * h, yf + 0.03, zc)), (0.12, 0.14, gh + 0.02))
            g.box(wing(sx, 0.05) @ T((sx * 0.5 * length - sx * 0.04, zc, 0)), (0.1, gh, 0.12))
        g.box(T((0, yf + 0.04, zc)), (0.07, 0.1, gh))
    geo("Cockpit.frame", P2, host, lids, bevel=0.015)
    geo("Cockpit.lamps", "glow_blue", host, lambda g: [g.box(T((x, yf + 0.045, g0 + 0.07)), (0.14, 0.02, 0.045)) for x in (-0.62, 0.62)])


def cheek_lamp(host, sx):
    """The light bar in the slot under a cheek pod's front (the hero and the front view): a dark housing on the
    tray's face, one lit lens at its inboard end, two dark ones."""
    L = BF.LAMP
    at = F((sx * L["at"][0], L["at"][1], L["at"][2]), (sx * L["normal"][0], L["normal"][1], 0))
    tag = "L" if sx < 0 else "R"
    geo(f"Cheek.lamp.{tag}", CORE, host, lambda g: [g.box(at @ T((0, 0, 0.03)), (2.0, 0.17, 0.1))] + [g.box(at @ T((x, 0, 0.09)), (0.34, 0.12, 0.04)) for x in (-0.25, 0.3)], bevel=0.01)
    geo(f"Cheek.glow.{tag}", "lamp", host, lambda g: g.box(at @ T((sx * 0.72, 0, 0.1)), (0.3, 0.07, 0.02)))


def magazine(host, sx):
    """LATERAL MISSILE MAGAZINE inset: missiles lying in three tiers in a framed compartment in the flank band; the
    prompt's segmented door, hinged on the upper edge, open upward."""
    import hardpoint as HP
    tag = "L" if sx < 0 else "R"
    MAG = BF.MAG
    y0, y1, z0, z1 = MAG["y0"], MAG["y1"], MAG["z0"], MAG["z1"]
    w, h = y1 - y0, z1 - z0
    face = F((sx * (MAG["face"] - 0.1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)), (sx, 0, 0.0), (0, 0, 1))     # z outboard, y up, x along the hull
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


# --- cooling ---------------------------------------------------------------------------------------------------------------
def cooling(host):
    """REAR COOLING ARRAYS inset, the rear view's two framed radiator faces and the hero's ribbed housing: each
    assembly is a fin bank behind a framed rear face of two panels and a second bank in its flank, under a housing
    (a chamfered hood that overhangs the rear face and falls forward into the tail, a ribbed outer wall, an inner
    wall, a floor); a machinery block with its manifold stands between the two. Hard: the concept draws them boxed."""
    x0, x1, ya, yb, z0, z1 = 1.5, 3.64, -4.85, -7.15, 5.14, 7.35
    xc = 0.5 * (x0 + x1)
    out = []
    for sx in (-1, 1):
        tag = "L" if sx < 0 else "R"
        hood = [(x0 - 0.08, yb - 0.1, z1 - 0.2), (x1 + 0.08, yb - 0.1, z1 - 0.2), (x0 + 0.12, yb - 0.02, z1), (x1 - 0.14, yb - 0.02, z1), (x0 + 0.12, ya - 0.7, z1 + 0.04), (x1 - 0.14, ya - 0.7, z1 + 0.04),
                (x0, ya + 0.55, 6.98), (x1 - 0.1, ya + 0.55, 6.84), (x0 - 0.08, ya - 0.7, z1 - 0.2), (x1 + 0.08, ya - 0.7, z1 - 0.2), (x0 - 0.08, ya + 0.55, 6.78), (x1 + 0.08, ya + 0.55, 6.66),
                (x0 - 0.08, yb - 0.1, z1 - 0.36), (x1 + 0.08, yb - 0.1, z1 - 0.36), (x0 - 0.08, ya + 0.55, 6.6), (x1 + 0.08, ya + 0.55, 6.5)]
        out.append(hard(f"Cooling.hood.{tag}", hood, host, P, bevel=0.06, sx=sx, clad=lambda n, c: n.z > 0.6, seed=3))
        out.append(hard(f"Cooling.wall.{tag}", box_pts(x1 - 0.16, x1 + 0.04, ya, yb + 0.78, z0, z1 - 0.3), host, P, bevel=0.03, sx=sx))
        out.append(hard(f"Cooling.inner.{tag}", box_pts(x0 - 0.04, x0 + 0.14, ya, yb, z0, z1 - 0.3), host, P, bevel=0.03, sx=sx))
        out.append(hard(f"Cooling.floor.{tag}", box_pts(x0 - 0.08, x1 + 0.08, ya, yb - 0.06, z0 - 0.04, z0 + 0.16), host, P2, bevel=0.04, sx=sx))

        def frame(g):
            for x, w in ((x0 + 0.1, 0.22), (xc, 0.14), (x1 - 0.07, 0.2)):          # posts and the mullion of the rear face
                g.box(T((sx * x, yb + 0.06, 0.5 * (z0 + z1) - 0.1)), (w, 0.2, z1 - z0 - 0.5))
            for z, hgt in ((z1 - 0.44, 0.2), (z0 + 0.25, 0.2)):
                g.box(T((sx * xc, yb + 0.06, z)), (x1 - x0, 0.2, hgt))
            for y in (yb + 0.74,):                                              # the flank window's forward post
                g.box(T((sx * (x1 - 0.06), y, 0.5 * (z0 + z1) - 0.1)), (0.2, 0.16, z1 - z0 - 0.5))
            for k in range(5):                                                  # the ribs of the outer wall
                g.box(T((sx * (x1 + 0.07), ya - 0.2 - 0.27 * k, 0.5 * (z0 + z1) - 0.12)), (0.12, 0.11, z1 - z0 - 0.62))
        out.append(geo(f"Cooling.frame.{tag}", P2, host, frame, bevel=0.03))

        def fins(g):
            for x_a, x_b in ((x0 + 0.23, xc - 0.09), (xc + 0.09, x1 - 0.19)):
                n = int((x_b - x_a) / 0.062)
                for k in range(n + 1):
                    g.box(T((sx * (x_a + (x_b - x_a) * k / n), yb + 0.24, 0.5 * (z0 + z1) - 0.1)), (0.02, 0.3, z1 - z0 - 0.86))
            n = 9
            for k in range(n + 1):
                g.box(T((sx * (x1 - 0.2), yb + 0.2 + 0.46 * k / n, 0.5 * (z0 + z1) - 0.1)), (0.3, 0.02, z1 - z0 - 0.86))
        out.append(geo(f"Cooling.fins.{tag}", "machine", host, fins, smooth=5))
        out.append(geo(f"Cooling.core.{tag}", CORE, host, lambda g: g.box(T((sx * xc, 0.5 * (ya + yb) + 0.2, 0.5 * (z0 + z1) - 0.1)), (x1 - x0 - 0.5, ya - yb - 0.4, z1 - z0 - 0.5))))
    out.append(hard("Cooling.block", box_pts(-1.5, 1.5, -6.5, -4.6, 5.5, 7.18), host, CORE, bevel=0.04))
    out.append(hard("Cooling.block.cap", [(-1.46, -6.62, 7.18), (1.46, -6.62, 7.18), (-1.46, -4.9, 7.18), (1.46, -4.9, 7.18), (-1.3, -6.5, 7.34), (1.3, -6.5, 7.34), (-1.3, -4.9, 7.34), (1.3, -4.9, 7.34)],
                    host, P2, bevel=0.03, clad=lambda n, c: n.z > 0.6, seed=5))
    out.append(hard("Cooling.block.low", box_pts(-1.15, 1.15, -6.1, -4.4, 4.1, 5.5), host, CORE, bevel=0.04))

    def manifold(g):
        for z in (5.95, 6.4, 6.85):
            g.rod((-1.5, -6.6, z), (1.5, -6.6, z), 0.12, 12)
            for x in (-1.2, 0.0, 1.2):
                g.cylinder(T((x, -6.6, z)) @ RY(90), 0.16, 0.12, 12)
        g.box(T((0, -6.62, 5.2)), (1.7, 0.3, 0.75))
        for x in (-0.55, 0.55):
            g.cylinder(T((x, -6.8, 5.2)) @ RX(90), 0.24, 0.12, 20)
    out.append(geo("Cooling.manifold", "machine", host, manifold))
    return out


# --- legs -----------------------------------------------------------------------------------------------------------
def hip_housing(tag, host, hip, rear):
    """The reinforced rotary housing at a corner of the hull (the prompt): a fixed drum under the overhang on a
    bracket into the hull, its outer race bolted; over a front hip an armoured shroud."""
    sx = -1 if tag[-1] == "l" else 1
    r = 1.25 if rear else 0.8
    hip = Vector(hip)
    inner = 2.3
    reach = abs(hip.x) - inner - (0.62 if rear else 1.0)

    def fixed(g):
        at = F((sx * inner, hip.y, hip.z), (sx, 0, 0), (0, 0, 1))
        g.lathe(at, [(0, 0), (1.02 * r, 0), (1.02 * r, reach), (0.9 * r, reach + 0.08), (0, reach + 0.08)], 48)
        g.box(T((sx * (inner + 0.6), hip.y, hip.z + 0.75 * r)), (1.3, 1.5 * r, 1.4 * r))
    geo(f"Hip.housing.{tag}", CORE, host, fixed)
    geo(f"Hip.collar.{tag}", "machine", host, lambda g: (g.lathe(F((sx * (inner + reach - 0.02), hip.y, hip.z), (sx, 0, 0), (0, 0, 1)), [(1.08 * r, 0), (1.08 * r, 0.14), (0.96 * r, 0.14), (0.96 * r, 0)], 48),
                                                      g.bolts(F((sx * (inner + reach + 0.12), hip.y, hip.z), (sx, 0, 0), (0, 0, 1)), 1.02 * r, 20, 0.035, 0.04)))
    if not rear:
        hard(f"Hip.shroud.{tag}", [(sx * x, hip.y + y, hip.z + z) for x, y, z in ((2.35, -1.2, 0.5), (2.35, 1.0, 0.5), (3.5, -1.2, 0.7), (3.5, 1.0, 0.7), (2.35, -1.3, 1.75), (2.35, 1.1, 1.75), (3.7, -1.3, 1.75), (3.7, 1.1, 1.75))],
             host, P2, bevel=0.03)


def leg_front(tag, bones, pose):
    """A front leg (the hero's near leg, the side and front views; no inset): short and heavily armoured. The thigh is
    an armoured housing on the hip's bearing, its discs standing proud either side; the shin a second, flared
    housing; each housing a hard solid of chamfered sections with stepped panels on its face and flanks. A ram
    behind the thigh drives the hip's pitch (ram core)."""
    sx = -1 if tag[-1] == "l" else 1
    th, sh, hipb = bones[f"Thigh.{tag}"], bones[f"Shin.{tag}"], bones[f"Bone.hip_splay.{tag}"]
    l1, l2 = (float(json.loads(o["kit_params"])["length"]) for o in (th, sh))
    r_hip, r_knee = 0.88, 0.56
    out = F((0, 0, 0), (sx, 0, 0), (0, 0, 1))
    face = lambda n, c: n.y > 0.5 or abs(n.x) > 0.7      # noqa: E731  the front and the flanks take panels

    # the housing leans less than the thigh under it: the side view's guard stands about 18 degrees off upright over a
    # thigh the marks put at 39, and the hero's near leg reads as a pillar. G is that frame, in the thigh's own.
    M.update()
    upright = (th.matrix_world.inverted() @ hipb.matrix_world).to_3x3().to_quaternion()
    pitch = math.degrees(upright.angle)
    G = Quaternion().slerp(upright, max(0.0, 1.0 - LEAN_FRONT / max(pitch, 1e-6))).to_matrix().to_4x4()
    knee = G.inverted() @ Vector((0, 0, -l1))
    geo(f"Thigh.girder.{tag}", CORE, th, lambda g: (g.box(T((0, 0, -0.5 * l1)), (1.5, 0.9, l1)), g.box(T((0, -0.5, -0.5 * l1)), (0.7, 0.4, 0.8 * l1))), bevel=0.015)
    y1 = knee.y + 0.62
    pts = housing_pts([(1.0, 1.35, -0.3, 0.6, 0.2), (0.72, 1.9, -0.6, y1, 0.24), (knee.z + 0.1, 1.9, -0.45, y1, 0.24), (knee.z - 0.42, 1.62, -0.2, y1 - 0.14, 0.2)])
    made = [hard(f"Thigh.guard.{tag}", [G @ Vector(p) for p in pts], th, P, clad=lambda n, c: (G.inverted().to_3x3() @ n).y > 0.5 or abs(n.x) > 0.7, seed=11)]

    def drums(g):
        for s in (-1, 1):
            side = F((0, 0, 0), (s, 0, 0), (0, 0, 1))
            disc(g, side @ T((0, 0, 0.93)), r_hip, 0.3, rings=3, bolts=14)
            disc(g, T((0, 0, -l1)) @ side @ T((0, 0, 0.93)), r_knee, 0.22, rings=2, bolts=10)
        g.cylinder(RY(90), 0.8 * r_hip, 1.9, 40)
        g.cylinder(T((0, 0, -l1)) @ RY(90), 0.9 * r_knee, 1.9, 32)
    geo(f"Thigh.drums.{tag}", "machine", th, drums)

    geo(f"Shin.column.{tag}", CORE, sh, lambda g: (g.box(T((0, 0, -0.5 * l2)), (1.2, 0.8, l2)), g.cylinder(T((0, 0, -l2)) @ RY(90), 0.42, 1.5, 24)), bevel=0.015)
    made.append(hard(f"Shin.guard.{tag}", housing_pts([(0.02, 1.5, -0.42, 0.62, 0.18), (-0.3, 1.74, -0.5, 0.76, 0.2), (-l2 + 0.3, 1.9, -0.56, 0.84, 0.22), (-l2 + 0.08, 1.7, -0.46, 0.72, 0.2)]), sh, P2, clad=face, seed=12))
    M.update()
    to_hip = hipb.matrix_world.inverted() @ th.matrix_world
    a = [to_hip @ Vector((0, y, z)) for y in (-0.6, -0.85, -1.1) for z in (0.9, 0.6, 0.3)]
    fit, objs = Q.drive(f"Leg.ram.{tag}", hipb, th, a, [(0, -0.66, -k * l1) for k in (0.95, 0.8, 0.65)], 0.11, RECORDS["hip_pitch_front"][0])
    return made + objs


def leg_rear(tag, bones, pose):
    """A rear leg, REAR LEG PROPULSION ASSEMBLY inset with orientation and exposure from the side view and the hero:
    longer, its hydraulics exposed. A great stepped bearing stack outboard of the hip; a long open twin-beam thigh;
    two chromed rams under it from a mount on the hull's hip housing to the hock, seated by ram core (the hip's
    pitch); an armoured shroud over the thigh's head and a tall guard plate standing off the back of its lower
    half; a bearing either side of the hock; a short armoured shin."""
    sx = -1 if tag[-1] == "l" else 1
    th, sh, hipb = bones[f"Thigh.{tag}"], bones[f"Shin.{tag}"], bones[f"Bone.hip_splay.{tag}"]
    l1, l2 = (float(json.loads(o["kit_params"])["length"]) for o in (th, sh))
    out = F((0, 0, 0), (sx, 0, 0), (0, 0, 1))
    inb = F((0, 0, 0), (-sx, 0, 0), (0, 0, 1))
    kn = T((0, 0, -l1))

    def thigh(g):
        for s in (-1, 1):
            g.sweep([(s * 0.52, 0, 0), (s * 0.52, 0, -l1)], [(-0.09, -0.32), (0.09, -0.32), (0.09, 0.32), (-0.09, 0.32)], (0, 1, 0))
            g.sweep([(s * 0.52, -0.3, -0.1 * l1), (s * 0.52, -0.3, -0.95 * l1)], [(-0.13, -0.05), (0.13, -0.05), (0.13, 0.05), (-0.13, 0.05)], (0, 1, 0))
        for z in (0.3, 0.46, 0.62, 0.78):
            g.box(T((0, 0.1, -z * l1)), (1.0, 0.2, 0.26))
        g.rod((0, -0.12, -0.2 * l1), (0, -0.12, -0.92 * l1), 0.16, 16)
        g.cylinder(kn @ RY(90), 0.34, 1.5, 24)
    geo(f"Thigh.girder.{tag}", CORE, th, thigh, bevel=0.015)

    def bearings(g):
        stack(g, out)
        g.cylinder(RY(90), 0.98, 1.3, 48)
        g.lathe(inb, [(0, 0.6), (1.05, 0.6), (1.05, 0.72), (0.6, 0.72), (0.6, 0.8), (0, 0.8)], 40)
        for at in (kn @ out, kn @ inb):
            disc(g, at @ T((0, 0, 0.62)), 0.62, 0.24, rings=3, bolts=12)
    geo(f"Thigh.drums.{tag}", "machine", th, bearings)

    behind = lambda n, c: n.y < -0.5      # noqa: E731
    made = [hard(f"Thigh.shroud.{tag}", housing_pts([(-0.75, 1.5, -1.08, -0.25, 0.2), (-1.35, 1.62, -1.12, -0.2, 0.22), (-0.42 * l1, 1.5, -0.98, -0.2, 0.2), (-0.42 * l1 - 0.3, 1.2, -0.8, -0.2, 0.16)]), th, P2, clad=behind, seed=21)]
    zt, zb = -0.4 * l1, -l1 - 0.35
    outline = [(-0.5, zt), (0.5, zt), (0.8, zt - 0.4), (0.8, zb + 0.35), (0.55, zb), (-0.55, zb), (-0.8, zb + 0.35), (-0.8, zt - 0.4)]
    made.append(hard(f"Thigh.guard.{tag}", [(x, -0.86, z) for x, z in outline] + [(1.06 * x, -0.56, z + 0.04 * (1 if z > 0.5 * (zt + zb) else -1)) for x, z in outline], th, P, clad=behind, seed=22))
    geo(f"Thigh.struts.{tag}", CORE, th, lambda g: [g.box(T((s * 0.52, -0.46, z * l1)), (0.2, 0.3, 0.3)) for s in (-1, 1) for z in (-0.5, -0.72, -0.94)])

    geo(f"Shin.column.{tag}", CORE, sh, lambda g: (g.box(T((0, 0, -0.5 * l2)), (0.9, 0.7, l2)), g.cylinder(T((0, 0, -l2)) @ RY(90), 0.4, 1.3, 24), g.box(T((0, 0.3, -0.45 * l2)), (0.6, 0.4, 0.7 * l2))), bevel=0.015)
    made.append(hard(f"Shin.guard.{tag}", housing_pts([(-0.1, 1.3, -0.62, -0.15, 0.14), (-l2 + 0.05, 1.5, -0.7, -0.15, 0.16)]), sh, P2, clad=behind, seed=23))

    # the propulsion rams: from the hull's mount ahead of and under the hip to the hock, a pair either side of the beams' middle
    M.update()
    to_hip = hipb.matrix_world.inverted() @ th.matrix_world
    a = [to_hip @ Vector((0, y, z)) for y in (0.85, 1.1, 1.35) for z in (0.25, -0.05, -0.35)]
    fit, objs = Q.drive(f"Leg.ram.{tag}", hipb, th, a, [(0, 0.44, -k * l1) for k in (0.93, 0.85, 0.77)], 0.18, RECORDS["hip_pitch_rear"][0], twin=0.3)
    if fit is not None:
        from brokkr_kitbash import ram as R
        base = Vector(R.pose(fit.m, [0.0]).base[0])
        axis = (to_hip.to_3x3() @ Vector((1, 0, 0))).normalized()
        toward = (-base).normalized()
        pts = [base + axis * s * 0.62 + d for s in (-1, 1) for d in (toward * -0.3, toward.cross(axis) * 0.3, toward.cross(axis) * -0.3)] + [axis * s * 0.6 + toward.cross(axis) * k for s in (-1, 1) for k in (-0.5, 0.5)]
        objs.append(MS.hard(f"Leg.ram.mount.{tag}", pts, hipb, CORE, bevel=0.03))
    return made + objs


def foot(tag, bones, pose):
    import feet
    an = bones[f"Ankle.{tag}"]
    drop = pose[f"drop_{tag}"][0] if f"drop_{tag}" in pose else pose[f"ankle_{tag}"][2]          # the foot's height: the ankle's, unless the pose states it apart (the lineup lowers an ankle to seat its sole)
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


# --- detail ----------------------------------------------------------------------------------------------------------------
def ray_down(xy, keep=lambda name: name.startswith("Hull.")):
    """Where a ray straight down meets the hull's plates at a plan point: (point, normal, object) in the world."""
    dg = bpy.context.evaluated_depsgraph_get()
    origin = Vector((xy[0], xy[1], 30.0))
    for _ in range(8):
        ok, loc, nor, _, obj, _ = bpy.context.scene.ray_cast(dg, origin, Vector((0, 0, -1)))
        if not ok:
            return None
        if keep(obj.name):
            return loc, nor, obj
        origin = loc - Vector((0, 0, 0.002))
    return None


def detail(plates, host):
    """The detail pass on the hard plates (massing.Face stands in for surface.py's Skin): the 03 on each skirt and the
    wings on the chin, each on a raised panel of its own; bolt rows round the collar and along the brow; grab
    handles and lifting eyes on the pods. Returns (made, failed)."""
    import surface as S
    S.materials()
    made, failed = 0, []
    for sx, tag in ((1, "R"), (-1, "L")):
        sk = plates[f"Hull.Skirt.{tag}"]
        n = Vector((sx * BF.NUMERAL["normal"][0], BF.NUMERAL["normal"][1], BF.NUMERAL["normal"][2]))
        g = M.Geo()
        MS.panel(g, [(sx * x, y, z) for x, y, z in BF.SKIRT["points"][:6]], lift=0.06, inset=0.13, out=n)
        o = g.to_object(f"Hull.Skirt.{tag}.panels", P, host, 1.0)
        face = MS.Face(o, P)
        at = Vector((sx * BF.NUMERAL["at"][0], BF.NUMERAL["at"][1], BF.NUMERAL["at"][2])) + n * 0.068
        S.numeral(face, F(at, n), BF.NUMERAL["text"], BF.NUMERAL["height"], "marking_fresh")
        face.done()
        made += 2
    chin = plates["Hull.Chin"]
    n = Vector(BF.EMBLEM["normal"]).normalized()
    c = BF.CHIN["points"]
    g = M.Geo()
    MS.panel(g, [c[1], (-c[1][0], c[1][1], c[1][2]), (-c[5][0], c[5][1], c[5][2]), c[5]], lift=0.06, inset=0.1, out=n)
    o = g.to_object("Hull.Chin.panels", P2, host, 1.0)
    face = MS.Face(o, P2)
    S.emblem(face, F(Vector(BF.EMBLEM["at"]) + n * 0.068, n), "wings", BF.EMBLEM["height"], "marking_fresh")
    face.done()
    made += 2
    M.update()
    fit = MS.Face(plates["Hull.Collar"], "gunmetal")
    for k in range(8):
        a = math.radians(45.0 * k)
        for off in (-0.8, 0.0, 0.8):
            hit = ray_down((3.2 * math.sin(a) + off * math.cos(a), 3.2 * math.cos(a) - off * math.sin(a)), keep=lambda name: name == "Hull.Collar")
            if hit:
                S.bolt_row(fit, [F(hit[0], hit[1])], r=0.04, mat="gunmetal")
                made += 1
    for sx in (-1, 1):
        for xy, length, turn in (((sx * 3.9, -2.9), 0.7, 20.0 * sx), ((sx * 3.3, -3.9), 0.6, 60.0 * sx), ((sx * 3.9, 2.6), 0.7, -10.0 * sx), ((sx * 1.1, 4.6), 0.6, 90.0)):
            hit = ray_down(xy)
            if hit:
                S.grab_handle(fit, F(hit[0], hit[1], (0, 1, 0)) @ RZ(turn), length=length, lift=0.11, r=0.025)
                made += 1
            else:
                failed.append(f"handle at {xy}: no plate under it")
        for xy in ((sx * 4.2, 1.4), (sx * 2.9, 4.4), (sx * 4.3, -1.9)):
            hit = ray_down(xy)
            if hit:
                S.lifting_eye(fit, F(hit[0], hit[1], (0, 1, 0)), size=0.16)
                made += 1
    fit.done()
    print(f"DETAIL {made} features made; {len(failed)} failed", flush=True)
    for f in failed:
        print("  DETAIL failed:", f, flush=True)
    return made, failed


# --- the build ------------------------------------------------------------------------------------------------------------
def body(trunk, at):
    """The hull: its mass (bastion_body.hull), the magazines' wells cut from the core, and from the full stage its
    detail plating."""
    plates, dark = BB.hull(trunk)
    M.update()
    cuts = [MS.slab(f"Magazine.cut.{'L' if sx < 0 else 'R'}", (sx * (BF.MAG["face"] - 0.5 * BF.MAG["depth"] + 0.3), 0.5 * (BF.MAG["y0"] + BF.MAG["y1"]), 0.5 * (BF.MAG["z0"] + BF.MAG["z1"])),
                    (BF.MAG["depth"] + 0.6, BF.MAG["y1"] - BF.MAG["y0"] + 0.2, BF.MAG["z1"] - BF.MAG["z0"] + 0.2), BB.I4) for sx in (-1, 1)]
    MS.carve(dark["Core.upper"], cuts)
    HARD.update(BB.report(plates))
    if at >= 2:
        made = BB.plating(plates, trunk)
        print("PLATING", sum(made.values()), "panels on", len(made), "plates", flush=True)
    return plates, dark


def run(at, stand):
    pose = {k: list(v) for k, v in stand.items()}
    ring = BF.RING
    trunnion = (0.0, 1.75, ring[2] + 0.68)
    bones = part("skeleton", Q.build, pose, RECORDS, pin=2 * FOOT_PIN, turret={"ring": list(ring), "trunnion": list(trunnion), "yaw": 0.0, "pitch": 2.0})
    trunk = bones["Trunk"]
    print("SKELETON miss", round(Q.miss(bones, pose), 4), "m", flush=True)
    plates, dark = part("hull", body, trunk, at)
    if at >= 1:
        for t in Q.LEGS:
            part(f"hip {t}", hip_housing, t, trunk, pose[f"hip_{t}"], t[0] == "r")
            part(f"leg {t}", leg_rear if t[0] == "r" else leg_front, t, bones, pose)
            part(f"foot {t}", foot, t, bones, pose)
    if at >= 2:
        part("cockpit", cockpit, trunk)
        for sx in (-1, 1):
            part(f"cheek lamp {sx}", cheek_lamp, trunk, sx)
            part(f"magazine {sx}", magazine, trunk, sx)
        part("turret ring", turret_ring, trunk)
        part("turret", turret, bones["Aim.Turret"])
        part("gun", gun, bones["Aim.Gun"])
        part("cooling", cooling, trunk)
        k = 0
        for sx in (-1, 1):
            for x, y in BF.INTERCEPTORS:
                hit = ray_down((sx * x, y))
                if hit:
                    part(f"interceptor {k}", interceptor, f"Interceptor.{k}", trunk, T(hit[0] - Vector((0, 0, 0.1))), -math.degrees(math.atan2(sx * x, y)))
                    k += 1
        part("detail", detail, plates, trunk)
        report = Q.report(trunk, more=[bones[f"Ankle.{t}"] for t in Q.LEGS])
        rows = report["joints"]
        print("JOINTS", report["schema"], len(rows), "rows;", json.dumps({m: sum(1 for r in rows if r["mechanism"] == m) for m in sorted({str(r["mechanism"]) for r in rows})}), flush=True)
        out = os.environ.get("MECH_OUT")
        if out:
            with open(os.path.join(out, "bastion", "bastion_joints.json"), "w", encoding="utf-8") as fh:
                json.dump(report, fh, indent=1)
            with open(os.path.join(out, "bastion", "bastion_plates.json"), "w", encoding="utf-8") as fh:
                json.dump({"kinds": BF.KINDS, "plates": HARD}, fh, indent=1)
    print("HARD", len(HARD), "hard plates;", json.dumps({k: v["corners"] for k, v in sorted(HARD.items())}), flush=True)
    print("TIMES", json.dumps(TIMES), flush=True)
    return bones
