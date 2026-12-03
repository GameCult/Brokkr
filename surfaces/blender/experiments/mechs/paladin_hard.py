"""PALADIN's third pass (concept sheet images/27.webp): the kit skeleton and every limb, the pelvis, the abdomen and
the pauldrons as HARD plates, each authored by its faces (paladin_form's tables; the method of nibu/fable-bastion-2's
bastion_form), with stepped, bolted detail panels on top. Runs inside Blender.

The second pass's limbs were free-cage shells 0.015 m thick lifted from traces; they read thin and their fit did no
work. Nothing of that is kept: a plate here is a convex faceted solid 0.13 to 0.34 m thick (massing.hard), so there
is no wall to fold; its numbers are read off the sheet by hand (paladin_form says how, and where the views disagree).

Tools here, each used by more than one part:
  part(prefix, tag, table, frame, host, sx)   a table of paladin_form plates built at a frame, mirrored for the left,
                                       clad, fitted and adopted to the kit part that carries them
  disc(g, at, r, w) / drum(g, at, r, length)  a bearing's stepped, bolted cover; a ribbed drum or bellows
  hose(name, host, a, da, b, db, r)    mechlib.hose between two world points, adopted to a kit part
  clad_mass(prefix, solid, specs)      detail panels on a mass's facets, clipped to each plate cut from it

Parts: skeleton, joint_points; leg; pelvis; abdomen; pauldron; upper_arm; forearm_left (handkit's hand, the weapons
library's emitter); hoses.
"""
import math
import random

import bpy
from mathutils import Matrix, Vector

import bipedkit as BK
import massing as MS
import mechlib as M
import paladin_form as PF
from paladin_body import CORE, UP, F, T, aim, freeze, put

KITS = {}
HARD = {}        # every hard plate's report: kind, corners, facets
COUNT = {"panels": 0, "fits": 0, "marks": 0, "hoses": 0, "rams": 0, "failed": []}
P, P2 = PF.P, PF.P2
MARKING = {"mark", "mark2", "mark3", "num"}


def skeleton():
    """The kit tree, as the second pass stood it: hipbeam; per leg a cross (hip_splay), a thigh link (hip_pitch), a
    shin link (knee), an ankle cross (ankle_pitch, ankle_roll) and feet.paladin_hoof (its toes' pins); trunk on the
    waist pin; per arm a cross (shoulder_abduct), an upper arm (shoulder_pitch) and a forearm (elbow). Every
    connection is a pivot with limits. The left hand's pins are handkit's (forearm_left)."""
    import feet
    M.cache_kits()
    k, J = PF.KIT, PF.JOINTS
    pel = M.place("hipbeam", "Pelvis", mat="gunmetal", span=k["hip_span"], depth=1.0, height=0.7, pin_r=k["pin_r"], waist_r=0.8, waist_z=k["waist_z"])
    pel.matrix_world = T((0.0, J["hip_r"][1], k["hip_z"]))
    M.update()
    legs, feet_ = {}, {}
    fw, fl, fd = k["foot"]
    for s, sx in (("L", -1), ("R", 1)):
        leg_ = BK.limb(f"Leg{s}", pel, f"hip_{s.lower()}", (J[f"knee_{s.lower()}"], J[f"ankle_{s.lower()}"]), (k["thigh"], k["shin"]), [(0.6, 0.7), (0.55, 0.6)], k["pin_r"],
                       cross=(k["hip_drop"], 0.7), names=("hip_splay", "hip_pitch", "knee"), limits=((-8, 30), (-40, 70), (-5, 100)),
                       toward=((sx, 0, 0), (0, 1, 0), (0, -1, 0)), mat="gunmetal", splay_at=1)
        if legs:
            want = M.sockets(legs["L"]["lower"])["clevis"].translation.z
            bpy.ops.brokkr_kitbash.reach(object_name=leg_["lower"].name, socket="clevis", height=want, direction_x=0.0, direction_y=0.0, direction_z=1.0)
            M.update()
            BK.record(leg_["lower"], "knee", -5, 100, toward=(0, -1, 0))
        foot = feet.paladin_hoof(f"Foot{s}", None, width=fw, length=fl, drop=fd, pin_r=k["pin_r"])
        leg_["ankle"] = BK.ankle(f"Leg{s}", leg_["lower"], foot.core, k["ankle_drop"], k["pin_r"], 0.7)
        foot.done()
        legs[s], feet_[s] = leg_, foot
    M.update()
    sole = min((f.core.matrix_world @ Vector((0, 0, fd))).z for f in feet_.values())
    pel.matrix_world = T((0.0, J["hip_r"][1], k["hip_z"] - sole))
    M.update()
    trunk = M.attach(M.place("trunk", "Trunk", mat="gunmetal", waist_r=0.8, pin_r=k["arm_pin_r"], sx=k["shoulder_sx"], sy=k["shoulder_sy"], sz=k["shoulder_sz"], depth=0.9), "base", pel, "waist", 0.0)
    BK.record(trunk, "waist_yaw", -50, 50)
    arms = {}
    for s, sx in (("L", -1), ("R", 1)):
        end = J["wrist_l"] if sx < 0 else J["muzzle_r"]
        arms[s] = BK.limb(f"Arm{s}", trunk, f"shoulder_{s.lower()}", (J[f"elbow_{s.lower()}"], end), (k["upper_arm"], k["forearm_l"] if sx < 0 else k["forearm_r"]), [(0.5, 0.6), (0.45, 0.5)],
                          k["arm_pin_r"], cross=(k["shoulder_drop"], 0.6), names=("shoulder_abduct", "shoulder_pitch", "elbow"), limits=((-10, 70), (-60, 150), (-5, 120)),
                          toward=((sx, 0, 0), (0, 1, 0), (0, 1, 0)), mat="gunmetal")
    KITS.update(pelvis=pel, trunk=trunk, legs=legs, arms=arms, feet=feet_)
    return KITS


def joint_points():
    """The kit's joints as they stand, world, named as paladin_form names them: what the cameras are solved on."""
    M.update()
    out = {"waist": KITS["trunk"].matrix_world.translation.copy()}
    for s in ("L", "R"):
        leg_, arm, t = KITS["legs"][s], KITS["arms"][s], s.lower()
        out[f"hip_{t}"] = leg_["upper"].matrix_world.translation.copy()
        out[f"knee_{t}"] = leg_["lower"].matrix_world.translation.copy()
        out[f"ankle_{t}"] = M.sockets(leg_["lower"])["clevis"].translation
        out[f"shoulder_{t}"] = arm["upper"].matrix_world.translation.copy()
        out[f"elbow_{t}"] = arm["lower"].matrix_world.translation.copy()
    out["wrist_l"] = M.sockets(KITS["arms"]["L"]["lower"])["clevis"].translation
    reach = (Vector(PF.JOINTS["muzzle_r"]) - Vector(PF.JOINTS["elbow_r"])).length
    out["muzzle_r"] = KITS["arms"]["R"]["lower"].matrix_world @ Vector((0, 0, reach))
    return {name: tuple(p) for name, p in out.items()}


# --- tools -----------------------------------------------------------------------------------------------------------

def _mx(v, sx):
    return Vector((sx * v[0], v[1], v[2]))


def _flat(obj):
    for p in obj.data.polygons:
        p.use_smooth = False
    return obj


def _fits(spec, PMw, face, geos, key, clad, z0):
    """What stands on a slab's outer face (paladin_form's `fit` entries), at PMw (the face's frame in the world: x the
    outline's a, y its b, z out). Geometry goes into geos[material]; marks and handles go through surface.py on
    `face` (a massing.Face on the plate)."""
    import surface as S
    n, b = PMw.col[2].xyz.normalized(), PMw.col[1].xyz.normalized()
    at = lambda x, y, z=0.0: PMw @ Vector((x, y, z0 + z))                        # noqa: E731
    upright = lambda x, y, z=0.0, up=None: M.frame_at(at(x, y, z), n, up or b)   # noqa: E731  a right-handed frame on the face
    g, dark = geos.setdefault("gunmetal", M.Geo()), geos.setdefault("pit", M.Geo())
    rim = geos.setdefault(spec["mat"], M.Geo())
    for kind, *a in spec["fit"]:
        try:
            if kind == "bolts":
                inset, spacing = (0.04, a[1]) if clad else a
                flat = [Vector(p) for p in spec["outline"]]
                ring = M._inset(flat if sum(flat[i].x * flat[(i + 1) % len(flat)].y - flat[(i + 1) % len(flat)].x * flat[i].y for i in range(len(flat))) > 0 else flat[::-1], inset + spec["taper"])
                frames = []
                for i in range(len(ring)):
                    p, q = ring[i], ring[(i + 1) % len(ring)]
                    count = max(1, int((q - p).length / spacing))
                    frames += [upright(*(p.lerp(q, (j + 0.5) / count)), -z0) for j in range(count)]
                S.bolt_row(face, frames, r=0.019, mat="gunmetal")
            elif kind == "slot":
                x, y, w, h = a
                dark.box(upright(x, y, 0.006), (w, h, 0.012))
                for dx, dy, sw, sh in ((0, h / 2 + 0.018, w + 0.07, 0.036), (0, -h / 2 - 0.018, w + 0.07, 0.036), (w / 2 + 0.018, 0, 0.036, h), (-w / 2 - 0.018, 0, 0.036, h)):
                    rim.box(upright(x + dx, y + dy, 0.016), (sw, sh, 0.032))
            elif kind == "vents":
                x, y, w, h, count = a
                pitch = 2.7 * h
                for i in range(count):
                    yy = y + (i - (count - 1) / 2) * pitch
                    dark.box(upright(x, yy, 0.005), (w, h, 0.01))
                    rim.box(upright(x, yy + 0.75 * h, 0.014) @ Matrix.Rotation(math.radians(-28), 4, "X"), (w + 0.04, 0.9 * h, 0.012))
            elif kind == "port":
                x, y, r = a
                fr = upright(x, y)
                geos.setdefault("machine", M.Geo()).lathe(fr, [(0, 0), (r, 0), (r, 0.035), (0.82 * r, 0.05), (0.82 * r, 0.022), (0.34 * r, 0.022), (0.34 * r, 0.045), (0, 0.045)], 28)
                g.bolts(fr @ T((0, 0, 0.035)), 0.91 * r, 8, 0.07 * r, 0.012)
            elif kind == "handle":
                x, y, length = a
                S.grab_handle(face, upright(x, y) @ Matrix.Rotation(math.radians(90), 4, "Z"), length=length, lift=0.075, r=0.018)
            elif kind == "eye":
                S.lifting_eye(face, upright(a[0], a[1]), size=0.11)
            elif kind == "step":
                outline, x, y, lift = a
                MS.panel(geos.setdefault(P2 if spec["mat"] == P else P, M.Geo()), [at(x + px, y + py) for px, py in outline], lift=lift, inset=0.0, out=n, bolts=g)
            elif kind in MARKING:
                what = PF.MARKS.get(key + (kind,))
                if what is None:
                    continue
                text, height = what
                fr = M.frame_at(at(a[0], a[1], 0.003), n, (0, 0, 1))                 # a mark stands upright in the world, whatever the plate's lean
                if text == "tri":
                    S.emblem(face, fr, "triangle", height, "marking")
                else:
                    S.numeral(face, fr, text, height, "marking")
                COUNT["marks"] += 1
                continue
            else:
                raise ValueError(f"no fit named {kind}")
            COUNT["fits"] += 1
        except Exception as error:      # a fit that fails is listed and left out, not hidden
            COUNT["failed"].append(f"{'.'.join(key[:2])} {kind}: {type(error).__name__} {str(error)[:100]}")


def part(prefix, tag, table, frame, host, sx=1, seed=0, only=None):
    """A table of plates [(name, spec[, sided])] built at `frame` (a world matrix: the table's own frame, x outboard on
    a limb), mirrored across the frame's x for sx -1, each a massing.hard solid; a slab's outer face is clad (a raised
    panel, split in two at uneven lifts where it carries no mark) and takes its fits. Everything is adopted to
    `host`. A table row with a third entry is the pelvis's and the abdomen's: True builds it once a side.
    Returns {name: object}."""
    made, rnd = {}, random.Random(seed)
    for row in table:
        name, spec = row[0], row[1]
        sides = ((1, "R"), (-1, "L")) if len(row) > 2 and row[2] else ((sx, tag),)
        for s, t in sides:
            full = f"{prefix}{t}.{name}" if t else f"{prefix}.{name}"
            if only and not only(full):
                continue
            if spec["kind"] == "slab":
                pts = MS.slab_points(spec["at"], spec["n"], spec["outline"], spec["thick"], spec["taper"], spec["up"], spec["right"], spec["back"])
            elif spec["kind"] == "house":
                pts = MS.section_points(spec["sections"])
            else:
                pts = list(spec["points"]) + ([(-x, y, z) for x, y, z in spec["points"] if abs(x) > 1e-6] if spec.get("mirror") else [])
            obj = MS.hard(full, [frame @ _mx(p, s) for p in pts], None, spec["mat"], bevel=spec["bevel"])
            obj["plate_kind"] = PF.KINDS.get(f"{prefix}.{name}", "hard")
            HARD[full] = {"kind": obj["plate_kind"], "corners": len(obj.data.vertices), "facets": len(obj.data.polygons), "thick": spec.get("thick")}
            made[full] = obj
            if spec["kind"] != "slab":
                continue
            a, b, n = MS.plane_basis(spec["n"], spec["up"], spec["right"])
            PM = Matrix((_mx(a, s), _mx(b, s), _mx(n, s))).transposed().to_4x4()
            PM.translation = _mx(spec["at"], s)
            PMw = frame @ PM
            nw = PMw.col[2].xyz.normalized()
            geos, lift = {}, 0.0
            marked = any(k[0] in MARKING and PF.MARKS.get((prefix, t, k[0])) for k in spec["fit"])
            if spec["clad"]:
                lift = 0.05
                g = geos.setdefault(P2 if spec["mat"] == P else P, M.Geo())
                plain = marked or any(k[0] in ("slot", "port", "vents", "handle", "eye", "step") for k in spec["fit"])
                COUNT["panels"] += MS.clad(obj, g, keep=lambda fn, c: fn.dot(nw) > 0.97, min_area=0.2, lifts=(lift, lift) if plain else (0.04, 0.07), inset=0.075, gap=0.045,
                                           split=99.0 if plain else 0.8, seed=rnd.randrange(1 << 20), bolts=geos.setdefault("gunmetal", M.Geo()))
            face = MS.Face(obj, "gunmetal")
            _fits(spec, PMw, face, geos, (prefix, t), spec["clad"], lift)
            face.done()
            for mat, g in geos.items():
                if len(g.bm.verts):
                    o = g.to_object(f"{full}.fit.{mat}", mat, obj, 1.0 if mat in (P, P2) else 30.0)
                    if mat in (P, P2):
                        mod = o.modifiers.new("Bevel", "BEVEL")
                        mod.width, mod.segments, mod.limit_method, mod.angle_limit = 0.01, 1, "ANGLE", math.radians(20)
                        _flat(o)
    M.update()
    for obj in made.values():
        for o in [obj] + list(obj.children):
            if o.type == "MESH":
                freeze(o)
    BK.adopt(host, list(made.values()))
    return made


def disc(g, at, r, w, rings=3, bolts=12):
    """A bearing's cover (KNEE & LEG DETAIL inset; the rear view's knee and ankle): a drum along at's z from 0 to w,
    its outer face stepped in `rings` rings to a hub, a bolt circle on its rim."""
    prof = [(0, 0), (r, 0), (r, 0.72 * w)]
    for k in range(rings):
        r0, r1 = r * (1 - 0.8 * k / rings), r * (1 - 0.8 * (k + 0.55) / rings)
        z = w * (0.72 + 0.28 * (k % 2))
        prof += [(r0, z), (r1, z)]
    prof += [(0.16 * r, w * 1.05), (0, w * 1.05)]
    g.lathe(at, prof, 40)
    g.bolts(at @ T((0, 0, 0.72 * w)), 0.9 * r, bolts, 0.04 * r, 0.05 * r)
    return g


def drum(g, at, r, length, ribs=5, depth=0.08):
    """A ribbed drum or bellows along at's z (PELVIS & HIP ASSEMBLY inset: the black coils between the hip beam and a
    thigh; the abdomen's column)."""
    prof = [(0.0, 0.0), (r - depth, 0.0)]
    for i in range(ribs):
        z = length * i / ribs
        step = length / ribs
        prof += [(r - depth, z + 0.12 * step), (r, z + 0.3 * step), (r, z + 0.7 * step), (r - depth, z + 0.88 * step)]
    prof += [(r - depth, length), (0.0, length)]
    g.lathe(at, prof, 36)
    return g


def hose(name, host, a, da, b, db, r=0.05, sag=0.0, via=(), stiffness=0.45):
    """mechlib.hose between two world points, leaving along da and arriving against db, with its ferrules, adopted to
    `host` (the hose is laid as the figure stands: it does not follow a pose)."""
    M.hose(name, a, da, b, db, r, sag=sag, via=via, stiffness=stiffness)
    BK.adopt(host, [o for o in (bpy.data.objects.get(name), bpy.data.objects.get(name + ".ferrules")) if o is not None])
    COUNT["hoses"] += 1


def machine(name, host, build, mat="machine", smooth=38.0):
    g = M.Geo()
    build(g)
    obj = g.to_object(name, mat, None, smooth)
    BK.adopt(host, [obj])
    return obj


def clad_mass(prefix, solid, specs, lift=0.045, inset=0.11, min_area=0.3, take=None):
    """Detail plating on a mass whose plates are cut from it by half-spaces (paladin_body.armour's specs): every
    facet of the mass, clipped to each plate that takes it, carries a raised panel standing `lift` over that
    plate's own height; a panel over 1.4 square metres is split in two at uneven lifts. `take(normal)` picks the
    facets. Returns the panels made."""
    rnd = random.Random(7)
    gp, gb, made = M.Geo(), M.Geo(), 0
    for pts, n, area in MS.facets(solid, 0.2):
        if take and not take(n):
            continue
        for name, keep, proud, wall, bevel, *pick in specs:
            if pick and not pick[0](n):
                continue
            poly = list(pts)
            for hn, hd in keep:
                hn = Vector(hn)
                poly = MS._clip(poly, hn * (hd / hn.length_squared), hn.normalized()) if len(poly) >= 3 else poly
            if len(poly) < 3:
                continue
            c = sum(poly, Vector()) / len(poly)
            size = 0.5 * sum(((poly[i] - c).cross(poly[(i + 1) % len(poly)] - c)).length for i in range(len(poly)))
            if size < min_area:
                continue
            parts = [poly]
            if size > 1.4:
                k = max(range(len(poly)), key=lambda i: (poly[(i + 1) % len(poly)] - poly[i]).length)
                p, q = poly[k], poly[(k + 1) % len(poly)]
                way, cut = (q - p).normalized(), p + (q - p) * rnd.uniform(0.38, 0.62)
                parts = [MS._clip(poly, cut - way * 0.03, way), MS._clip(poly, cut + way * 0.03, -way)]
            for i, piece in enumerate(parts):
                if len(piece) >= 3 and MS.panel(gp, [v + n * proud for v in piece], lift=lift + 0.025 * ((i + made) % 2), inset=inset, out=n, sink=0.5 * proud, bolts=gb) is not None:
                    made += 1
    out = []
    for g, mat, tag in ((gp, P2, "panels"), (gb, "gunmetal", "bolts")):
        if len(g.bm.verts):
            o = g.to_object(f"{prefix}.{tag}", mat, None, 1.0 if mat == P2 else 30.0)
            o.matrix_world = solid.matrix_world.copy()
            if mat == P2:
                mod = o.modifiers.new("Bevel", "BEVEL")
                mod.width, mod.segments, mod.limit_method, mod.angle_limit = 0.012, 1, "ANGLE", math.radians(20)
                _flat(o)
                M.update()
                freeze(o)
            out.append(o)
    COUNT["panels"] += made
    return made


# --- legs ------------------------------------------------------------------------------------------------------------

def leg_frames(s):
    leg_ = KITS["legs"][s]
    return BK.frame(leg_["upper"]), BK.frame(leg_["lower"])


def leg(s, sx):
    """One leg (hero and rear views, the side view for the right's depths; KNEE & LEG DETAIL inset for the knee's
    disc): the thigh and the shin as stepped hard blocks over dark cores open to the rear, where the machinery shows:
    a ram across the back of the knee seated by the kit (mechlib.joint_ram), bearing covers at knee and ankle, two
    struts down the calf to the ankle, ribs between the plates."""
    up, lo = KITS["legs"][s]["upper"], KITS["legs"][s]["lower"]
    Ft, Fs = leg_frames(s)
    Lt, Ls = PF.KIT["thigh"], PF.KIT["shin"]
    ram = M.joint_ram(f"Knee{s}", up, lo, 0.1, hub=0.42)
    if ram is not None:
        COUNT["rams"] += 1
        BK.record(ram, "knee_ram", -50, 50)          # the ram's own pin: it follows the knee
    else:
        COUNT["failed"].append(f"Knee{s}: no ram seat fits")
    made = part("Thigh", s, PF.THIGH, Ft, up, sx, seed=11)
    made.update(part("Shin", s, PF.SHIN, Fs, lo, sx, seed=12))

    def thigh_machinery(g):
        for z in (-0.25, -0.7, -1.15):                                # ribs showing in the gaps between the plates
            g.box(Ft @ T((0, 0.14, z)), (1.36, 1.16, 0.07))
    machine(f"Thigh{s}.ribs", up, thigh_machinery, "machine")

    def knee_machinery(g):
        g.cylinder(Fs @ Matrix.Rotation(math.radians(90), 4, "Y"), 0.36, 1.34, 36)
        for side in (-1, 1):
            disc(g, Fs @ M.frame_at((side * 0.67, 0, 0), (side, 0, 0), UP), 0.4, 0.2, rings=3, bolts=12)
    machine(f"Knee{s}.bearing", up, knee_machinery, "machine")

    def shin_machinery(g):
        for z in (-0.95, -1.5, -2.05):
            g.box(Fs @ T((0, 0.12, z)), (1.26, 1.0, 0.07))
        for side in (-1, 1):
            disc(g, Fs @ M.frame_at((side * 0.42, 0, -Ls), (side, 0, 0), UP), 0.38, 0.18, rings=2, bolts=10)
        for x in (-0.3, 0.3):                                         # the calf's struts to the ankle (rear view, x 480..540, y 385..425)
            g.rod(Fs @ Vector((x, -0.62, -1.55)), Fs @ Vector((x, -0.42, -2.62)), 0.085, 12)
            g.cylinder(Fs @ M.frame_at((x - 0.1, -0.62, -1.55), (1, 0, 0), UP), 0.13, 0.2, 14)
            g.cylinder(Fs @ M.frame_at((x - 0.1, -0.42, -2.62), (1, 0, 0), UP), 0.11, 0.2, 14)
    machine(f"Shin{s}.machinery", lo, shin_machinery, "machine")
    machine(f"Shin{s}.rods", lo, lambda g: [g.rod(Fs @ Vector((x, -0.6, -1.2)), Fs @ Vector((x, -0.62, -1.55)), 0.12, 14) for x in (-0.3, 0.3)], "gunmetal")
    # hoses (hero: the loop inboard of the left knee, x 212..228, y 295..335; rear: the bundle behind each knee)
    for i, (x, r) in enumerate(((-sx * 0.5, 0.055), (-sx * 0.36, 0.04), (sx * 0.5, 0.045))):
        hose(f"Knee{s}.hose{i}", up, Ft @ Vector((x, -0.36, -1.2 - 0.1 * i)), Ft.to_3x3() @ Vector((1.2 * (1 if x > 0 else -1), -1, -0.3)),
             Fs @ Vector((x, -0.4, -0.7 - 0.08 * i)), Fs.to_3x3() @ Vector((0.8 * (1 if x > 0 else -1), -1, 0.4)), r, stiffness=0.6)
    hose(f"Ankle{s}.hose", lo, Fs @ Vector((-sx * 0.3, -0.45, -2.0)), Fs.to_3x3() @ Vector((-sx, -1, -0.2)), Fs @ Vector((-sx * 0.25, -0.5, -Ls - 0.15)), Vector((-sx * 0.3, -1, 0.5)), 0.04, stiffness=0.55)
    return made


# --- pelvis and abdomen ------------------------------------------------------------------------------------------------

def pelvis():
    """PELVIS & HIP ASSEMBLY inset, the hero and the rear view: the hip beam's dark block; in front the crown block,
    a wing a side, the long codpiece with its step and lame; behind a pentagonal seat plate a side and a tail plate;
    a black ribbed drum on the hip's axis between the block and each thigh; hoses from the block to each thigh."""
    pel = KITS["pelvis"]
    M.update()
    Fp = pel.matrix_world.copy()
    made = part("Pelvis", "", PF.PELVIS, Fp, pel, seed=21)
    span = 0.5 * PF.KIT["hip_span"]

    def drums(g):
        for sx in (-1, 1):
            drum(g, Fp @ M.frame_at((sx * 0.66, 0, 0), (sx, 0, 0), UP), 0.6, span - 0.66 - 0.5, ribs=4, depth=0.09)
    machine("Pelvis.hip_drums", pel, drums, "rubber")
    machine("Pelvis.hip_collars", pel, lambda g: [g.lathe(Fp @ M.frame_at((sx * (span - 0.52), 0, 0), (sx, 0, 0), UP), [(0.5, 0), (0.66, 0), (0.66, 0.1), (0.5, 0.1)], 36) for sx in (-1, 1)], "machine")
    for sx, s in ((-1, "L"), (1, "R")):
        Ft = BK.frame(KITS["legs"][s]["upper"])
        for i, (y, r) in enumerate(((-0.5, 0.06), (-0.3, 0.045), (0.45, 0.05))):
            hose(f"Hip{s}.hose{i}", pel, Fp @ Vector((sx * 0.5, y, 0.56)), Vector((sx * 0.6, -0.3 if y < 0 else 0.3, 1)), Ft @ Vector((-sx * 0.25 + sx * 0.2 * i, y * 0.7, 0.42)), Ft.to_3x3() @ Vector((0, 0, 1)), r, stiffness=0.75)
    return made


def abdomen(frame):
    """Hero view under the chest's band (x 165..245, y 140..200) and the rear view: a ribbed column on the waist
    ring, an armoured pod a side with a round port, a keel plate, a back plate; hose loops outboard of the pods from
    under the band down to the hip block, as the hero draws them at x 115..140, y 155..185."""
    trunk, pel = KITS["trunk"], KITS["pelvis"]
    foot = PF.FOOT_RING[0][2]
    machine("Abdomen.column", trunk, lambda g: drum(g, frame @ T((0, 0.1, 0.0)), 0.92, foot + 0.3, ribs=6, depth=0.12), "rubber")
    machine("Abdomen.rings", trunk, lambda g: [g.lathe(frame @ T((0, 0.1, z)), [(0.78, 0), (1.0, 0), (1.0, 0.07), (0.78, 0.07)], 36) for z in (0.0, foot + 0.24)], "machine")
    made = part("Abdomen", "", PF.ABDOMEN, frame, trunk, seed=31)
    Fp = pel.matrix_world
    for sx, s in ((-1, "L"), (1, "R")):
        for i, (y, r, reach) in enumerate(((0.75, 0.07, 1.75), (0.45, 0.055, 1.6), (-0.3, 0.06, 1.55))):
            hose(f"Waist{s}.hose{i}", trunk, frame @ Vector((sx * 1.35, y, foot + 0.3)), Vector((sx * 0.5, 0.15, -1)), Fp @ Vector((sx * 0.5, y * 0.6, 0.62)), Vector((sx * 0.4, 0, 1)), r,
                 via=[frame @ Vector((sx * reach, y * 0.9, 0.25))], stiffness=0.5)
    return made


# --- pauldrons and arms --------------------------------------------------------------------------------------------------

def pauldron_frame(frame, sx):
    at = PF.PAULDRON_AT
    return frame @ T((-sx * at[0], at[1], at[2]))


def pauldron(frame, sx):
    """Hero (the right pauldron), rear (the left) and side views: a faceted hood whose roof falls outboard, a hard
    shield on its front, its front-outboard facet, its side and its rear, each stepped and bolted; a lip block under
    the front shield; two lames stepping down under the side shield; the roof a plate of its own with a grab rail."""
    s = "L" if sx < 0 else "R"
    Fp = pauldron_frame(frame, sx)
    made = part("Pauldron", s, PF.PAULDRON, Fp, KITS["trunk"], sx, seed=41)

    def rail(g):
        g.rod(Fp @ Vector((-sx * 0.8, -0.8, 1.5)), Fp @ Vector((-sx * 0.8, 0.8, 1.5)), 0.03, 8)
        for y in (-0.8, 0.0, 0.8):
            g.rod(Fp @ Vector((-sx * 0.8, y, 1.3)), Fp @ Vector((-sx * 0.8, y, 1.5)), 0.03, 8)
    machine(f"Pauldron{s}.rail", KITS["trunk"], rail, "gunmetal")
    return made


def arm_frames(s):
    arm = KITS["arms"][s]
    return BK.frame(arm["upper"]), BK.frame(arm["lower"])


def upper_arm(s, sx):
    """Hero view: a short dark upper arm under the pauldron, ribbed; hard plates on its outer, front and rear faces, a
    lame on the outer; the elbow's drum on its pin with a bearing cover a side; a hose from the arm to the forearm."""
    Fu, Ff = arm_frames(s)
    L = PF.KIT["upper_arm"]
    host = KITS["arms"][s]["upper"]

    def body(g):
        g.box(Fu @ T((0, 0, -0.5 * L)), (0.66, 0.76, L))
        for i in range(5):
            g.box(Fu @ T((0, 0, -0.25 - 0.26 * i)), (0.8, 0.9, 0.08))
        g.cylinder(Fu @ T((0, 0, -L)) @ Matrix.Rotation(math.radians(90), 4, "Y"), 0.42, 0.96, 28)
    machine(f"UpperArm{s}.body", host, body, "gunmetal")
    machine(f"UpperArm{s}.elbow", host, lambda g: [disc(g, Fu @ M.frame_at((side * 0.48, 0, -L), (side, 0, 0), UP), 0.38, 0.14, rings=2, bolts=10) for side in (-1, 1)], "machine")
    made = part("UpperArm", s, PF.UPPER_ARM, Fu, host, sx, seed=51)
    hose(f"Elbow{s}.hose", host, Fu @ Vector((-sx * 0.2, -0.46, -1.1)), Fu.to_3x3() @ Vector((0, -1, -0.5)), Ff @ Vector((-sx * 0.2, -0.42, -0.5)), Ff.to_3x3() @ Vector((0, -1, 0.6)), 0.045, stiffness=0.6)
    return made


def forearm_left():
    """LEFT FOREARM - MANIPULATOR & ENERGY inset and the hero view: a faceted housing from the elbow to the wrist with
    stepped plates down its front, the 07 on its outer plate; on the wrist's pin a hand whose knuckles are kit pins
    (handkit.hand); beside the housing the emitter (the weapons library's paladin_energy_emitter, class S)."""
    import handkit
    import weapons_energy
    Fu, Ff = arm_frames("L")
    L = PF.KIT["forearm_l"]
    host = KITS["arms"]["L"]["lower"]
    made = part("Forearm", "L", PF.FOREARM, Ff, host, -1, seed=61)
    hand = handkit.hand("HandL", host, width=0.74, drop=0.5, depth=0.26, pin_r=PF.KIT["arm_pin_r"])
    z, side = Ff.to_3x3() @ Vector((0, 0, 1)), Ff.to_3x3() @ Vector((-1, 0, 0))
    E_, W_ = Ff.translation, Ff @ Vector((0, 0, -L))
    put("Emitter", aim(E_ + side * 0.86 - z * 0.7, W_ + side * 0.86 - z * 0.7), weapons_energy.paladin_energy_emitter, size="S")
    BK.adopt(host, [o for o in bpy.data.objects if o.parent is None and o.name.startswith("Emitter")])
    return made, hand
