"""PALADIN's second pass (concept sheet images/27.webp): the kit skeleton and the sculpted plates. Runs inside Blender.

The skeleton is kit parts whose every joint is a pin with a record (skeleton(), over bipedkit.py and feet.py's
paladin_hoof). Everything else is built in the world on the kit's frames and parented to the kit part that carries
it (bipedkit.Adopt / adopt), so the build follows brokkr_kitbash.roll.

The limbs' and pauldrons' armour is sculpted plates: free cages of 2N + 1 vertices (platecage.py). The big ones are
blocked by lifting their traced edges (paladin_form.TRACES) onto a plane of the limb and fitted to those traces by
brokkr_reference's fit (plate(trace=...)); a plate the sheet hides on one side is the other side's fitted crown
mirrored (PC.mirrored); the plates under and on them are derived from the fitted crowns (PC.grown, PC.patch), so they
layer as the sheet layers them: a base plate standing back under each shield, blocks and lames proud of it. The
detail pass is surface.Skin on those shells (dress()), after which each shell is frozen.

Tools here, each used by more than one part:
  plate(name, frame, ...)                      one free-cage plate: traced and fitted, or from a crown
  on_plane(point, normal, pts) / extent(crown) a crown authored in a plane; a crown's span in its own plane
  dress(name, steps)                           surface.Skin on a plate, features placed in its crown's plane
  bolts / inset / port / slots / numeral / line / dings      feature makers for dress()
  tri_on(name, size) / stowage(b, frame, size)

Parts: skeleton; pauldron_core, pauldron_shields, pauldron_layers; leg_cores, leg_shields, leg_layers, knee;
upper_arm, forearm_left.
"""
import math

import bpy
import numpy as np
from mathutils import Matrix, Vector

import bipedkit as BK
import mechlib as M
import paladin_form as PF
import platecage as PC
from paladin_body import CORE, UP, F, T, aim, freeze, mass, put, sided, triangle

CAMS = {}        # the solved cameras, set by paladin.py once the skeleton stands
KITS = {}        # the skeleton's parts, by name
DRESS_FAILED = []
DRESSED = [0]


def skeleton():
    """The kit tree: hipbeam; per leg a cross (hip_splay), a thigh link (hip_pitch), a shin link (knee), an ankle
    cross (ankle_pitch, ankle_roll) and feet.paladin_hoof (its toes' pitch pins); trunk on the waist pin
    (waist_yaw); per arm a cross (shoulder_abduct), an upper arm (shoulder_pitch) and a forearm (elbow). Every
    connection is a pivot with limits. The right shin is re-solved (brokkr_kitbash.reach) so both ankle pins stand
    at one height, and the root is set down so the soles stand on z = 0."""
    import feet
    M.cache_kits()
    k, J = PF.KIT, PF.JOINTS
    pel = M.place("hipbeam", "Pelvis", mat="gunmetal", span=k["hip_span"], depth=1.0, height=0.7, pin_r=k["pin_r"], waist_r=0.8, waist_z=k["waist_z"])
    pel.matrix_world = T((0.0, J["hip_r"][1], k["hip_z"]))
    M.update()
    legs, feet_ = {}, {}
    fw, fl, fd = k["foot"]
    for s, sx in (("L", -1), ("R", 1)):
        leg = BK.limb(f"Leg{s}", pel, f"hip_{s.lower()}", (J[f"knee_{s.lower()}"], J[f"ankle_{s.lower()}"]), (k["thigh"], k["shin"]), [(0.6, 0.7), (0.55, 0.6)], k["pin_r"],
                      cross=(k["hip_drop"], 0.7), names=("hip_splay", "hip_pitch", "knee"), limits=((-8, 30), (-40, 70), (-5, 100)),
                      toward=((sx, 0, 0), (0, 1, 0), (0, -1, 0)), mat="gunmetal", splay_at=1)
        if legs:
            want = M.sockets(legs["L"]["lower"])["clevis"].translation.z
            bpy.ops.brokkr_kitbash.reach(object_name=leg["lower"].name, socket="clevis", height=want, direction_x=0.0, direction_y=0.0, direction_z=1.0)
            M.update()
            BK.record(leg["lower"], "knee", -5, 100, toward=(0, -1, 0))
        foot = feet.paladin_hoof(f"Foot{s}", None, width=fw, length=fl, drop=fd, pin_r=k["pin_r"])
        leg["ankle"] = BK.ankle(f"Leg{s}", leg["lower"], foot.core, k["ankle_drop"], k["pin_r"], 0.7)
        foot.done()
        legs[s], feet_[s] = leg, foot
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
        leg, arm, t = KITS["legs"][s], KITS["arms"][s], s.lower()
        out[f"hip_{t}"] = leg["upper"].matrix_world.translation.copy()
        out[f"knee_{t}"] = leg["lower"].matrix_world.translation.copy()
        out[f"ankle_{t}"] = M.sockets(leg["lower"])["clevis"].translation
        out[f"shoulder_{t}"] = arm["upper"].matrix_world.translation.copy()
        out[f"elbow_{t}"] = arm["lower"].matrix_world.translation.copy()
    out["wrist_l"] = M.sockets(KITS["arms"]["L"]["lower"])["clevis"].translation
    reach = (Vector(PF.JOINTS["muzzle_r"]) - Vector(PF.JOINTS["elbow_r"])).length
    out["muzzle_r"] = KITS["arms"]["R"]["lower"].matrix_world @ Vector((0, 0, reach))
    return {name: tuple(p) for name, p in out.items()}


# --- plates --------------------------------------------------------------------------------------------------------

def plate(name, frame, trace=None, point=None, normal=None, crown=None, near=(), **kw):
    """One free-cage plate at `frame` (a kit part's authoring frame, world). With `trace` (a key of
    paladin_form.TRACES) the crown is blocked by lifting the traced polygon onto the plane (point, normal) of the
    frame and fitted to the trace; `near` names the marked joints whose miss at the solved camera the trace is
    moved by first, so the plate sits on the limb as built. Otherwise `crown` is the crown, facing `normal`.
    Returns the crown as built (frame coordinates)."""
    if trace is not None:
        view, line = PF.TRACES[trace]
        cam = CAMS[view]
        misses = [cam["shift"][j] for j in near if j in cam["shift"]]
        shift = tuple(np.mean(misses, axis=0)) if misses else (0.0, 0.0)
        crown = PC.lift(cam, frame, line, point, normal, shift)
        Fm = np.asarray(frame)
        sight = PC._unit(np.asarray(cam["C"]) - (Fm[:3, :3] @ crown.mean(0) + Fm[:3, 3]))
        square = float(sight @ (Fm[:3, :3] @ PC._unit(normal)))
        if square < 0.4:
            raise SystemExit(f"plate {name}: its blocking plane stands {math.degrees(math.acos(max(-1.0, square))):.0f} degrees off square-on to the {view} camera; a trace lifted onto it "
                             "stretches past 2.5 times. Turn the plane to the face the view shows, or author the crown.")
        PC.shell(name, crown, frame, facing=normal, trace=line, cam=cam, view=view, shift=shift, **kw)
    else:
        PC.shell(name, crown, frame, facing=normal, **kw)
    return np.array(PC.PLATES[name]["crown"])


def on_plane(point, normal, pts):
    """2D points (across, up: as seen from outside) on the plane through `point` facing `normal`."""
    n = PC._unit(normal)
    up = np.array([0.0, 0.0, 1.0]) if abs(n[2]) < 0.9 else np.array([0.0, 1.0, 0.0])
    e2 = PC._unit(up - n * (up @ n))
    e1 = np.cross(e2, n)
    return np.array([np.asarray(point, float) + e1 * x + e2 * y for x, y in pts])


def extent(crown):
    """(x0, x1, y0, y1) of a crown in its own plane's coordinates (PC.basis)."""
    c, e1, e2, n = PC.basis(crown)
    xs, ys = [(np.asarray(p) - c) @ e1 for p in crown], [(np.asarray(p) - c) @ e2 for p in crown]
    return min(xs), max(xs), min(ys), max(ys)


def dress(name, steps):
    """The detail pass on one plate: surface.Skin on the shell, each step(skin, at) placing features at plane
    coordinates of the plate's crown (at(x, y, roll) is a frame on the skin there). A step that misses is listed
    in DRESS_FAILED and left out. The shell is frozen afterwards."""
    import surface as S
    obj = bpy.data.objects.get(name)
    if obj is None:
        DRESS_FAILED.append(f"{name}: no such plate")
        return
    if steps:
        crown = np.array(PC.PLATES[name]["crown"])
        c, e1, e2, n = PC.basis(crown)
        skin = S.Skin(obj)

        def at(x, y, roll=0.0):
            return skin.at(tuple(c + e1 * x + e2 * y + n * 0.4), tuple(-n), up=tuple(e2), roll=roll)
        at.crown, at.c, at.e1, at.e2 = crown, c, e1, e2
        for label, step in steps:
            try:
                step(skin, at)
                DRESSED[0] += 1
            except Exception as error:
                DRESS_FAILED.append(f"{name} {label}: {type(error).__name__} {str(error)[:120]}")
        try:
            skin.prune()
            skin.commit()
        except BaseException as error:
            DRESS_FAILED.append(f"{name} commit: {type(error).__name__} {str(error)[:120]}")
    freeze(obj)


def bolts(inset_=0.07, spacing=0.26, r=0.02, sides=None):
    """A bolt row inside each of the crown's sides (or those named)."""
    def step(skin, at):
        import surface as S
        P, c = at.crown, at.c
        frames = []
        for i in range(len(P)):
            if sides is not None and i not in sides:
                continue
            a, b = P[i], P[(i + 1) % len(P)]
            a, b = a + PC._unit(c - a) * inset_ * 1.6, b + PC._unit(c - b) * inset_ * 1.6
            count = max(2, int(np.linalg.norm(b - a) / spacing) + 1)
            for t in np.linspace(0.0, 1.0, count)[: count - 1]:
                q = a + (b - a) * t - c
                frames.append(at(q @ at.e1, q @ at.e2))
        S.bolt_row(skin, frames, r=r)
    return ("bolts", step)


def inset(x, y, size, **kw):
    import surface as S
    return ("inset", lambda skin, at: S.inset(skin, at(x, y), size, **kw))


def port(x, y, r=0.07):
    import surface as S
    return ("port", lambda skin, at: S.access_port(skin, at(x, y), r))


def slots(x, y, count=3, pitch=0.09, width=0.3, height=0.04):
    import surface as S
    return ("slots", lambda skin, at: S.vent_slots(skin, [at(x, y + (i - (count - 1) / 2) * pitch) for i in range(count)], width, height))


def numeral(x, y, text, height):
    import surface as S
    return (text, lambda skin, at: S.numeral(skin, at(x, y), text, height, "marking"))


def line(x0, y0, x1, y1):
    import surface as S

    def step(skin, at):
        a, b = at.c + at.e1 * x0 + at.e2 * y0, at.c + at.e1 * x1 + at.e2 * y1
        n = np.cross(at.e1, at.e2)
        S.panel_line(skin, ("line", tuple(a + n * 0.4), tuple(b + n * 0.4), tuple(-n)), gap=0.022)
    return ("line", step)


def dings(seed=1):
    import surface as S
    return ("dings", lambda skin, at: S.edge_dings(skin, ("rim", 0), count=5, seed=seed))


def tri_on(name, size):
    """The sheet's hollow triangle on a plate's face: a ray down the crown's normal at its middle (the world)."""
    obj = bpy.data.objects[name]
    c, e1, e2, n = PC.basis(np.array(PC.PLATES[name]["crown"]))
    w = obj.matrix_world
    return triangle(f"Tri.{name}", w @ Vector(c + n * 0.4), w.to_3x3() @ Vector(-n), size)


def stowage(b, frame, size, mat="khaki"):
    """A strapped stowage box on a frame (z out of the face): the box, a lid step, two straps, a latch."""
    w, h, d = size
    b[mat].prism(frame, M.rect(w, h, 0.03), d, 0.02)
    b[mat].prism(frame @ T((0, 0.04 * h, d)), M.rect(0.92 * w, 0.8 * h, 0.03), 0.025, 0.012)
    for x in (-0.28, 0.28):
        b["gunmetal"].box(frame @ T((x * w, 0, 0.5 * d + 0.02)), (0.06 * w, 1.04 * h, d + 0.04))
    b["machine"].box(frame @ T((0, -0.5 * h, 0.6 * d)), (0.16 * w, 0.03, 0.08))


# --- pauldrons -------------------------------------------------------------------------------------------------------

def pauldron_frame(frame, sx):
    at = PF.PAULDRON_AT
    return frame @ T((-sx * at[0], at[1], at[2]))


def pauldron_core(frame, sx):
    """The pauldron's dark body under its shields: a faceted hood, its roof falling outboard, its front and rear
    faces leaning back to the roof, its foot cut back under the knuckle."""
    pts = [(-0.9, 1.0, 1.15), (-0.9, -1.0, 1.15), (0.45, 0.95, 0.72), (0.45, -0.95, 0.72), (0.86, 1.0, -0.1), (0.86, -1.0, -0.1), (0.5, 0.8, -0.95), (0.5, -0.8, -0.95),
           (-0.8, 0.85, -0.85), (-0.8, -0.85, -0.85), (0.0, 1.22, 0.1), (0.0, -1.22, 0.1), (-0.9, 1.1, 0.2), (-0.9, -1.1, 0.2)]
    return mass(f"Pauldron{'L' if sx < 0 else 'R'}.core", sided(pts, sx), pauldron_frame(frame, sx), CORE)


def pauldron_shields(frame, sx, crowns):
    """The traced shields of one pauldron: the front shield (both sides, hero), the right's front-outboard facet (hero), the
    left's rear shield (rear view). Each stands on a sloped plane of the pauldron: the front leans back 17 degrees,
    the outboard facet is turned 50 degrees out from it, the rear leans forward. The side shield, which no view but
    the square-on side shows, is authored (pauldron_layers): it leans in 20 degrees to the roof."""
    s, t = ("L", "l") if sx < 0 else ("R", "r")
    Fp = pauldron_frame(frame, sx)
    near = (f"shoulder_{t}",)
    crowns[s, "Front"] = plate(f"Pauldron{s}.Front", Fp, f"Pauldron{s}.Front", (0, 1.34, 0.1), (sx * 0.22, 1, 0.3), near=near, flare=0.08, drop=0.09, dome=0.03, soft=(3,), thickness=0.015)
    if sx > 0:
        crowns[s, "Outer"] = plate("PauldronR.Outer", Fp, "PauldronR.Outer", (sx * 0.72, 1.0, 0.0), (sx * 0.75, 0.6, 0.3), near=near, flare=0.08, drop=0.09, dome=0.03, soft=(2,), thickness=0.015)
    else:
        crowns[s, "Rear"] = plate("PauldronL.Rear", Fp, "PauldronL.Rear", (0, -1.34, 0.1), (sx * 0.2, -1, 0.3), near=near, flare=0.08, drop=0.09, dome=0.03, soft=(3,), thickness=0.015)


def pauldron_layers(frame, sx, crowns):
    """The rest of a pauldron, layered on the shields: the shield the sheet hides on this side from the other side's
    fitted crown mirrored; a base plate standing back under each shield and larger than it; the roof, a sloped plate
    of its own; lames stepping down under the outer shield; a block and a sunk box on the front shield; bolts."""
    s, o = ("L", "R") if sx < 0 else ("R", "L")
    Fp = pauldron_frame(frame, sx)
    for face in ("Outer", "Rear"):
        if (s, face) not in crowns:
            crowns[s, face] = plate(f"Pauldron{s}.{face}", Fp, crown=PC.mirrored(crowns[o, face]), normal=(sx * 0.75, 0.6, 0.3) if face == "Outer" else (sx * 0.2, -1, 0.3),
                                    flare=0.08, drop=0.09, dome=0.03, thickness=0.015)
    side = on_plane((sx * 0.98, -0.1, 0.05), (sx, -0.05, 0.36), [(-0.95 * sx, 0.72), (-1.0 * sx, -0.2), (-0.45 * sx, -0.95), (0.5 * sx, -0.95), (0.85 * sx, -0.1), (0.7 * sx, 0.72)])
    crowns[s, "Side"] = plate(f"Pauldron{s}.Side", Fp, crown=side, normal=(sx, -0.05, 0.36), flare=0.08, drop=0.09, dome=0.04, soft=(2,), thickness=0.015)
    for face in ("Front", "Outer", "Rear", "Side"):
        cr = crowns[s, face]
        plate(f"Pauldron{s}.{face}Base", Fp, crown=PC.grown(cr, 1.13, 0.13, (0.0, 0.04)), normal=PC.basis(cr)[3], flare=0.05, drop=0.08, dome=0.0, soft=(0, 2), thickness=0.015)
    roof = sided([(-0.92, -1.08, 1.3), (0.5, -1.0, 0.9), (0.5, 1.0, 0.9), (-0.92, 1.08, 1.3)], sx)
    crowns[s, "Roof"] = plate(f"Pauldron{s}.Roof", Fp, crown=roof, normal=(sx * 0.3, 0, 1), flare=0.07, drop=0.08, dome=0.03, thickness=0.015)
    x0, x1, y0, y1 = extent(crowns[s, "Side"])
    for i in range(2):                                   # lames stepping down under the side shield's foot
        plate(f"Pauldron{s}.Lame{i}", Fp, crown=PC.patch(crowns[s, "Side"], (0.0, y0 - 0.1 - 0.3 * i), (0.7 * (x1 - x0) - 0.2 * i, 0.34), -0.1 - 0.07 * i, cut=0.08),
              normal=PC.basis(crowns[s, "Side"])[3], flare=0.04, drop=0.05, dome=0.0, soft=(0,), thickness=0.015)
    fx0, fx1, fy0, fy1 = extent(crowns[s, "Front"])
    plate(f"Pauldron{s}.Block", Fp, crown=PC.patch(crowns[s, "Front"], (0.0, fy1 - 0.3), (0.5 * (fx1 - fx0), 0.36), 0.06, cut=0.06), normal=PC.basis(crowns[s, "Front"])[3],
          flare=0.035, drop=0.05, dome=0.0, thickness=0.015)
    mid, low = 0.5 * (fy0 + fy1), fy0 + 0.42
    dress(f"Pauldron{s}.Front", [bolts(0.08, 0.3), inset(0.05, low, (0.42, 0.26)), line(fx0 + 0.1, mid - 0.2, fx1 - 0.1, mid - 0.2)] + ([numeral(0.0, mid + 0.02, "07", 0.34)] if sx > 0 else []))
    dress(f"Pauldron{s}.Outer", [bolts(0.08, 0.34), dings(3)])
    dress(f"Pauldron{s}.Side", [bolts(0.08, 0.34), slots(0.0, 0.5 * (y0 + y1) - 0.15, 3, 0.1, 0.4, 0.04), port(0.0, 0.5 * (y0 + y1) + 0.35, 0.08)])
    dress(f"Pauldron{s}.Rear", [bolts(0.08, 0.34), port(0.1, 0.1, 0.08), line(-0.4, -0.3, 0.4, -0.3)])
    dress(f"Pauldron{s}.Roof", [bolts(0.08, 0.4), inset(0.0, 0.0, (0.5, 0.3))])
    for name in (f"Pauldron{s}.FrontBase", f"Pauldron{s}.OuterBase", f"Pauldron{s}.RearBase", f"Pauldron{s}.SideBase", f"Pauldron{s}.Lame0", f"Pauldron{s}.Lame1", f"Pauldron{s}.Block"):
        dress(name, [bolts(0.05, 0.3, 0.014)] if "Lame" in name or "Block" in name else [])
    if sx < 0:
        tri_on("PauldronL.Front", 0.4)
    b = put(f"Pauldron{s}.fittings", Fp)                 # a grab rail along the roof's inner edge
    g = b["gunmetal"]
    g.rod((-sx * 0.8, -0.8, 1.42), (-sx * 0.8, 0.8, 1.42), 0.03, 8)
    for y in (-0.8, 0.0, 0.8):
        g.rod((-sx * 0.8, y, 1.25), (-sx * 0.8, y, 1.42), 0.03, 8)
    b.done()


# --- legs ------------------------------------------------------------------------------------------------------------

def leg_frames(s):
    leg = KITS["legs"][s]
    return BK.frame(leg["upper"]), BK.frame(leg["lower"])


def leg_cores(s, sx):
    """The legs' dark bodies round the kit's girders: a deep hexagonal thigh block from above the hip's pin to the
    knee, the shin a block that widens to mid-height; the calf's two rams behind; a stowage box on the calf."""
    Ft, Fs = leg_frames(s)
    Lt, Ls = PF.KIT["thigh"], PF.KIT["shin"]
    b = put(f"Thigh{s}.core", Ft)
    sec = [(-0.56, 0.6), (0.56, 0.6), (0.72, 0.0), (0.56, -0.54), (-0.56, -0.54), (-0.72, 0.0)]
    b[CORE].hull([(x * k, y * k, z) for z, k in ((0.5, 0.7), (0.15, 1.0), (-Lt + 0.5, 1.0), (-Lt + 0.15, 0.72)) for x, y in sec])
    for z in (-0.5, -0.95, -1.4):                          # ribs showing between the plates
        b["machine"].box(T((0, 0, z)), (1.1, 1.0, 0.06))
    with BK.Adopt(KITS["legs"][s]["upper"]):
        b.done()
    b = put(f"Shin{s}.core", Fs)
    sec = [(-0.5, 0.54), (0.5, 0.54), (0.64, 0.0), (0.5, -0.5), (-0.5, -0.5), (-0.64, 0.0)]
    b[CORE].hull([(x * k, y * k, z) for z, k in ((-0.35, 0.75), (-0.8, 1.0), (-Ls + 0.75, 0.95), (-Ls + 0.4, 0.7)) for x, y in sec])
    g = b["gunmetal"]
    for x in (-0.3, 0.3):
        g.rod((x, -0.6, -0.6), (x, -0.68, -Ls + 0.9), 0.11, 12)
        b["steel"].rod((x, -0.68, -Ls + 0.9), (x, -0.6, -Ls + 0.3), 0.06, 12)
        g.cylinder(F((x, -0.58, -0.55), (1, 0, 0)), 0.14, 0.2, 12)
    stowage(b, F((0, -0.5, -1.25), (0, -1, 0), UP), (0.62, 0.5, 0.2))
    for z in (-1.0, -1.6):
        b["machine"].box(T((0, 0, z)), (0.98, 0.9, 0.06))
    with BK.Adopt(KITS["legs"][s]["lower"]):
        b.done()


def leg_shields(s, sx, crowns):
    """The traced plates of one leg (hero view): the thigh's front shield; the right thigh's outer plate and the
    left's inner; the plate over the knee (Shin.Upper: the sheet draws it centred on the knee) and the shin's front plate under it
    (Shin.Lower; on the left leg the sheet shows only a short plate under the knee, the greave being in shadow); the
    right shin's front-outboard plate and the left's inner."""
    t = s.lower()
    Ft, Fs = leg_frames(s)
    hip, knee, ankle = f"hip_{t}", f"knee_{t}", f"ankle_{t}"
    crowns[s, "Shield"] = plate(f"Thigh{s}.Shield", Ft, f"Thigh{s}.Shield", (0, 0.86, -0.9), (sx * 0.12, 1, 0.08), near=(hip, knee), flare=0.09, drop=0.1, dome=0.04, soft=(4,) if sx > 0 else (3,),
                                thickness=0.015)
    if sx > 0:
        crowns[s, "Outer"] = plate("ThighR.Outer", Ft, "ThighR.Outer", (sx * 0.62, 0.5, -0.6), (sx * 0.7, 0.7, 0.1), near=(hip, knee), flare=0.07, drop=0.08, dome=0.03, soft=(3,), thickness=0.015)
        crowns[s, "ShinOuter"] = plate("ShinR.Outer", Fs, "ShinR.Outer", (sx * 0.6, 0.35, -1.5), (sx * 0.7, 0.7, 0), near=(knee, ankle), flare=0.06, drop=0.08, dome=0.03, soft=(3,), thickness=0.015)
    else:
        crowns[s, "Inner"] = plate("ThighL.Inner", Ft, "ThighL.Inner", (-sx * 0.74, 0.25, -1.0), (-sx, 0.55, 0), near=(hip, knee), flare=0.06, drop=0.08, dome=0.03, soft=(2,), thickness=0.015)
        crowns[s, "ShinInner"] = plate("ShinL.Inner", Fs, "ShinL.Inner", (-sx * 0.64, 0.1, -1.2), (-sx, 0.5, 0), near=(knee, ankle), flare=0.06, drop=0.08, dome=0.03, soft=(2,), thickness=0.015)
    crowns[s, "Upper"] = plate(f"Shin{s}.Upper", Fs, f"Shin{s}.Upper", (0, 0.86, -0.1), (sx * 0.1, 1, 0.1), near=(knee,), flare=0.07, drop=0.09, dome=0.04, soft=(2,), thickness=0.015)
    crowns[s, "Lower"] = plate(f"Shin{s}.Lower", Fs, f"Shin{s}.Lower", (0, 0.7, -1.4), (sx * 0.1, 1, -0.08), near=(knee, ankle) if sx > 0 else (knee,), flare=0.07, drop=0.09, dome=0.03, soft=(0,), thickness=0.015)


def leg_layers(s, sx, crowns):
    """The rest of a leg's armour, layered on the fitted plates: the side plate the sheet hides, mirrored from the
    other leg's; a base plate under each shield; on the thigh's shield the block over its head and a lame across its
    foot; the left shin's greave; rear plates; stowage; bolts, sunk panels, slots and marks."""
    o = "R" if s == "L" else "L"
    Ft, Fs = leg_frames(s)
    for key, F_, pre, n in (("Outer", Ft, "Thigh", (sx * 0.7, 0.7, 0.1)), ("Inner", Ft, "Thigh", (-sx, 0.55, 0)), ("ShinOuter", Fs, "Shin", (sx * 0.7, 0.7, 0)), ("ShinInner", Fs, "Shin", (-sx, 0.5, 0))):
        if (s, key) not in crowns:
            crowns[s, key] = plate(f"{pre}{s}.{key.replace('Shin', '')}", F_, crown=PC.mirrored(crowns[o, key]), normal=n, flare=0.06, drop=0.08, dome=0.03, thickness=0.015)
    sh = crowns[s, "Shield"]
    n = PC.basis(sh)[3]
    x0, x1, y0, y1 = extent(sh)
    plate(f"Thigh{s}.ShieldBase", Ft, crown=PC.grown(sh, 1.12, 0.15, (0.0, 0.06)), normal=n, flare=0.06, drop=0.09, dome=0.0, soft=(1, 4), thickness=0.015)
    plate(f"Thigh{s}.Block", Ft, crown=PC.patch(sh, (0.04, y1 - 0.08), (0.52, 0.46), 0.09, cut=0.07), normal=n, flare=0.04, drop=0.07, dome=0.0, thickness=0.015)
    plate(f"Thigh{s}.Lame", Ft, crown=PC.patch(sh, (0.0, y0 + 0.2), (0.8 * (x1 - x0), 0.3), 0.05, cut=0.06), normal=n, flare=0.04, drop=0.05, dome=0.0, soft=(0,), thickness=0.015)
    plate(f"Thigh{s}.OuterBase", Ft, crown=PC.grown(crowns[s, "Outer"], 1.1, 0.1), normal=PC.basis(crowns[s, "Outer"])[3], flare=0.05, drop=0.07, dome=0.0, soft=(0, 3), thickness=0.015)
    plate(f"Thigh{s}.Rear", Ft, crown=on_plane((0, -0.66, -0.85), (0, -1, 0.05), [(-0.5, 0.7), (-0.62, 0.2), (-0.5, -0.75), (0.5, -0.75), (0.62, 0.2), (0.5, 0.7)]), normal=(0, -1, 0.05),
          flare=0.07, drop=0.09, dome=0.03, soft=(2,), thickness=0.015)
    plate(f"Thigh{s}.Cap", Ft, crown=on_plane((0, 0.05, 0.58), (0, 0.25, 1), [(-0.5, -0.4), (0.5, -0.4), (0.56, 0.2), (0.3, 0.46), (-0.3, 0.46), (-0.56, 0.2)]), normal=(0, 0.25, 1),
          flare=0.06, drop=0.08, dome=0.02, thickness=0.015)
    up, lo = crowns[s, "Upper"], crowns[s, "Lower"]
    nu = PC.basis(up)[3]
    plate(f"Shin{s}.UpperBase", Fs, crown=PC.grown(up, 1.12, 0.13), normal=nu, flare=0.05, drop=0.08, dome=0.0, soft=(0, 2), thickness=0.015)
    ux0, ux1, uy0, uy1 = extent(up)
    if sx < 0:                                           # the left shin's greave is in shadow on the sheet: the right's fitted crown, mirrored
        crowns[s, "Greave"] = plate("ShinL.Greave", Fs, crown=PC.mirrored(crowns["R", "Lower"]), normal=(sx * 0.1, 1, -0.08), flare=0.07, drop=0.09, dome=0.03, soft=(0,), thickness=0.015)
    lx0, lx1, ly0, ly1 = extent(lo)
    plate(f"Shin{s}.LowerBase", Fs, crown=PC.grown(lo, 1.1, 0.12), normal=PC.basis(lo)[3], flare=0.05, drop=0.08, dome=0.0, soft=(1, 3), thickness=0.015)
    plate(f"Shin{s}.Step", Fs, crown=PC.patch(lo, (0.0, ly0 + 0.2), (0.7 * (lx1 - lx0), 0.3), 0.05, cut=0.05), normal=PC.basis(lo)[3], flare=0.04, drop=0.05, dome=0.0, thickness=0.015)
    plate(f"Shin{s}.Calf", Fs, crown=on_plane((0, -0.62, -2.0), (0, -1, -0.1), [(-0.4, 0.3), (-0.5, -0.1), (-0.36, -0.4), (0.36, -0.4), (0.5, -0.1), (0.4, 0.3)]), normal=(0, -1, -0.1),
          flare=0.05, drop=0.07, dome=0.02, thickness=0.015)
    mid = 0.5 * (y0 + y1)
    dress(f"Thigh{s}.Shield", [bolts(0.09, 0.3), line(x0 + 0.12, y0 + 0.42, x1 - 0.12, y0 + 0.42)] + ([numeral(0.0, mid - 0.05, "07", 0.4)] if sx < 0 else []))
    dress(f"Thigh{s}.Block", [inset(0.0, 0.0, (0.3, 0.22))])
    dress(f"Thigh{s}.Lame", [slots(0.0, 0.0, 1, 0.1, 0.4, 0.05), bolts(0.05, 0.3, 0.014, sides=(0,))])
    dress(f"Thigh{s}.Outer", [bolts(0.08, 0.32), port(0.0, 0.25, 0.08), dings(5)])
    dress(f"Thigh{s}.Inner", [bolts(0.08, 0.34)])
    dress(f"Thigh{s}.Rear", [bolts(0.08, 0.34), inset(0.0, 0.1, (0.5, 0.3)), slots(0.0, -0.45, 2, 0.1, 0.4, 0.04)])
    dress(f"Shin{s}.Upper", [bolts(0.08, 0.3), line(ux0 + 0.1, uy0 + 0.25, ux1 - 0.1, uy0 + 0.25)])
    dress(f"Shin{s}.Lower", [bolts(0.08, 0.32), inset(0.0, 0.5 * (ly0 + ly1) + 0.15, (0.4, 0.5)), dings(7)])
    if sx < 0:
        dress("ShinL.Greave", [bolts(0.08, 0.32), inset(0.0, 0.2, (0.4, 0.5)), dings(9)])
    dress(f"Shin{s}.Outer", [bolts(0.07, 0.34), slots(0.0, 0.0, 3, 0.1, 0.3, 0.04)])
    dress(f"Shin{s}.Inner", [bolts(0.07, 0.34)])
    for name in ("Thigh%s.ShieldBase", "Thigh%s.OuterBase", "Thigh%s.Cap", "Shin%s.UpperBase", "Shin%s.LowerBase", "Shin%s.Step", "Shin%s.Calf"):
        dress(name % s, [bolts(0.05, 0.32, 0.014)] if "Step" in name or "Cap" in name or "Calf" in name else [])
    if sx > 0:
        tri_on("ThighR.Shield", 0.5)
    else:
        tri_on("ShinL.Lower", 0.3)
    b = put(f"Thigh{s}.stowage", Ft)                     # a stowage box and a rail on the thigh's outer side, behind the outer plate
    stowage(b, F((sx * 0.7, -0.3, -1.2), (sx, -0.2, 0), UP), (0.5, 0.42, 0.18))
    b["gunmetal"].rod((sx * 0.72, -0.05, -0.2), (sx * 0.72, -0.4, -0.2), 0.035, 8)
    b.done()


def knee(s):
    """KNEE & LEG DETAIL inset: the joints library's kneecap_bisector at the knee's bend as the kit stands, for
    its carrier ring and the pin's disc at the side. Its limb stubs and its cap are left out: the plate over the knee
    is the fitted Shin.Upper."""
    import jointlib as J
    import joints
    leg = KITS["legs"][s]
    Ft, Fs = leg_frames(s)
    frame = Ft.copy()
    frame.translation = Fs.translation
    down = frame.to_3x3().inverted() @ (Fs.to_3x3() @ Vector((0, 0, -1)))
    angle = math.degrees(math.atan2(down.y, -down.z))
    rig = J.Rig(f"Knee{s}", frame, -95.0, 0.0)
    joints.kneecap_bisector(rig, angle, r=0.5, cap=(1.15, 1.25), disc=0.34)
    objs = list(rig.done())
    for o in list(objs):
        if o.get("mat") == "khaki":            # its limb stubs and its cap: the fitted plate over the knee is this build's
            objs.remove(o)
            bpy.data.objects.remove(o, do_unlink=True)
    BK.adopt(leg["lower"], [o for o in objs if o.get("link") == "shin"])
    BK.adopt(leg["upper"], [o for o in objs if o.get("link") != "shin"])
    print(f"KNEE {s}: bend {angle:.1f}", flush=True)
    return angle


# --- arms ------------------------------------------------------------------------------------------------------------

def arm_frames(s):
    arm = KITS["arms"][s]
    return BK.frame(arm["upper"]), BK.frame(arm["lower"])


def upper_arm(s, sx):
    """Hero view: a short dark upper arm under the pauldron, ribbed; an outer and a front plate on it, each a free
    cage, a lame on the outer plate; the elbow's drum on its pin."""
    Fu, Ff = arm_frames(s)
    L = PF.KIT["upper_arm"]
    b = put(f"UpperArm{s}", Fu)
    g = b["gunmetal"]
    g.box(T((0, 0, -0.5 * L)), (0.66, 0.76, L))
    for i in range(5):
        g.box(T((0, 0, -0.25 - 0.26 * i)), (0.78, 0.88, 0.08))
    g.lathe(F((-0.5, 0, -L), (1, 0, 0), UP), [(0, 0), (0.4, 0), (0.44, 0.05), (0.44, 0.95), (0.4, 1.0), (0, 1.0)], 24)
    for x in (-0.54, 0.54):
        b["machine"].cylinder(F((x, 0, -L), (1, 0, 0), UP), 0.28, 0.08, 16)
    b.done()
    out_ = plate(f"UpperArm{s}.Outer", Fu, crown=on_plane((sx * 0.5, 0, -0.85), (sx, 0, 0.05), [(-0.4, 0.5), (-0.46, -0.1), (-0.3, -0.55), (0.3, -0.55), (0.46, -0.1), (0.4, 0.5)]), normal=(sx, 0, 0.05),
                 flare=0.05, drop=0.07, dome=0.03, soft=(2,), thickness=0.015)
    plate(f"UpperArm{s}.Front", Fu, crown=on_plane((0, 0.5, -0.9), (0, 1, 0), [(-0.3, 0.45), (-0.3, -0.5), (0.3, -0.5), (0.3, 0.45)]), normal=(0, 1, 0), flare=0.05, drop=0.07, dome=0.02, thickness=0.015)
    plate(f"UpperArm{s}.Lame", Fu, crown=PC.patch(out_, (0.0, -0.3), (0.5, 0.24), 0.05, cut=0.05), normal=PC.basis(out_)[3], flare=0.035, drop=0.05, dome=0.0, thickness=0.015)
    dress(f"UpperArm{s}.Outer", [bolts(0.07, 0.28, 0.016), port(0.0, 0.2, 0.06)])
    dress(f"UpperArm{s}.Front", [bolts(0.06, 0.3, 0.016)])
    dress(f"UpperArm{s}.Lame", [])


def forearm_left(crowns):
    """LEFT FOREARM - MANIPULATOR & ENERGY inset and the hero view: a dark housing from the elbow to the wrist; a
    front plate and an outer plate traced on the hero view, three small stepped plates down the front as the sheet
    stacks them, an inner plate; under its end the open hand (the joints library's), beside it the emitter (the
    weapons library's paladin_energy_emitter, class S)."""
    import jointlib as J
    import hands
    import weapons_energy
    Fu, Ff = arm_frames("L")
    L = PF.KIT["forearm_l"]
    b = put("ForearmL.core", Ff)
    sec = [(-0.36, 0.4), (0.36, 0.4), (0.44, 0.0), (0.36, -0.42), (-0.36, -0.42), (-0.44, 0.0)]
    b[CORE].hull([(x * k, y * k, z) for z, k in ((-0.15, 0.7), (-0.5, 1.0), (-L + 0.2, 1.0), (-L - 0.05, 0.75)) for x, y in sec])
    for z in (-0.7, -1.1, -1.5):
        b["machine"].box(T((0, 0, z)), (0.94, 0.9, 0.05))
    b.done()
    near = ("elbow_l", "wrist_l")
    fr = crowns["L", "ForearmFront"] = plate("ForearmL.Front", Ff, "ForearmL.Front", (0, 0.5, -1.0), (0.12, 1, 0.05), near=near, flare=0.05, drop=0.07, dome=0.02, thickness=0.015)
    crowns["L", "ForearmOuter"] = plate("ForearmL.Outer", Ff, "ForearmL.Outer", (-0.36, 0.38, -1.0), (-0.6, 0.8, 0), near=near, flare=0.05, drop=0.07, dome=0.02, thickness=0.015)
    n = PC.basis(fr)[3]
    x0, x1, y0, y1 = extent(fr)
    for i in range(3):
        y = y1 - 0.25 - i * (y1 - y0 - 0.3) / 3
        plate(f"ForearmL.Step{i}", Ff, crown=PC.patch(fr, (0.0, y), (0.72 * (x1 - x0), 0.3), 0.05 + 0.02 * (2 - i), cut=0.05), normal=n, flare=0.035, drop=0.05, dome=0.0, soft=(0,), thickness=0.015)
    plate("ForearmL.Inner", Ff, crown=on_plane((0.5, 0.0, -1.05), (1, 0.2, 0), [(-0.36, 0.55), (-0.36, -0.6), (0.36, -0.6), (0.36, 0.55)]), normal=(1, 0.2, 0), flare=0.05, drop=0.07, dome=0.02, thickness=0.015)
    dress("ForearmL.Front", [bolts(0.06, 0.28, 0.014)])
    dress("ForearmL.Outer", [bolts(0.06, 0.28, 0.014), slots(0.0, 0.0, 3, 0.09, 0.2, 0.035)])
    dress("ForearmL.Inner", [bolts(0.06, 0.3, 0.014), port(0.0, 0.1, 0.06)])
    for i in range(3):
        dress(f"ForearmL.Step{i}", [bolts(0.045, 0.3, 0.012, sides=(0,))])
    z, y = Ff.to_3x3() @ Vector((0, 0, 1)), Ff.to_3x3() @ Vector((1, 0, 0))          # the hand hangs down the forearm, its palm inboard
    m = Matrix((y.cross(z), y, z)).transposed().to_4x4()
    m.translation = Ff @ Vector((0, 0, -L - 0.25))
    rig = J.Rig("HandL", m @ Matrix.Scale(1.55, 4), 0.0, 100.0)
    hands.hand(rig, 30.0, plate="khaki")
    rig.done()
    side = Ff.to_3x3() @ Vector((-1, 0, 0))
    E_, W_ = Ff.translation, Ff @ Vector((0, 0, -L))
    put("Emitter", aim(E_ + side * 0.8 - z * 0.7, W_ + side * 0.8 - z * 0.7), weapons_energy.paladin_energy_emitter, size="S")
