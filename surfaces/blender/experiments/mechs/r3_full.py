"""R-3, the full stage: everything after the masses and their plates. r3.py calls build() once the prow, the lower
hull and the turret stand plated on the skeleton, and closeups() after the views. The parts are r3_body's and the
libraries'; this file seats them on the bones, runs the hoses between them and dresses the plates."""
import math

import bpy
from mathutils import Matrix, Vector

import hands
import jointlib as J
import joints
import mechlib as M
import r3_body as R
import r3_form as RF
import surface as S
import weapons_forearm

T = Matrix.Translation
MIRROR = Matrix.Diagonal((-1, 1, 1, 1))
KNEE, ANKLE, HAND = 0.6, 0.32, 0.42          # the library joints' scales: a knee disc of 0.15 m, an ankle drum of 0.1 m
COMPONENTS = RF.COMPONENTS


def _put(name, fn, bone, to_host=None, bevel=0.006, **kw):
    b = M.Build(name, bone, to_host)
    extra = fn(b, **kw)
    return b.done(bevel=bevel) + (extra if isinstance(extra, list) else [])      # a library weapon returns its Build, which is not a list of objects


def _rig(name, fn, origin, angle, lo, hi, **kw):
    r = J.Rig(name, origin, lo, hi)
    fn(r, angle, **kw)
    out = r.done()
    if r.clashes:
        print(f"CLASH {name}: {r.clashes}", flush=True)
    return out


def _dress(plate, steps, failed, made):
    if plate not in bpy.data.objects:
        failed.append(f"{plate}: no such plate")
        return []
    skin = S.Skin(plate)
    for label, step in steps:
        try:
            step(skin)
            made[0] += 1
        except Exception as error:
            failed.append(f"{plate} {label}: {type(error).__name__} {error}")
    try:
        lost = skin.prune()
        if lost:
            failed.append(f"{plate}: {lost} cutters fall where the plate is cut away; left out")
        return list(skin.commit() or [])
    except BaseException as error:
        failed.append(f"{plate} commit: {type(error).__name__} {error}")
        return []


def detail(part):
    """The detail pass by surface.py on the massing plates: the 3 on the number plate, bolt rows inside the rims, an
    access port and a sunk panel on the upper face, panel lines, the mark on the left shoulder plate."""
    made, failed = [0], []
    fwd = (0, -1, 0)

    def rim(k, spacing=0.085, offset=0.022, r=0.007):
        return (f"rivets rim {k}", lambda s: S.rivet_row(s, S.along(s, ("rim", k), spacing=spacing, offset=offset, margin=0.03), r=r))

    out = []
    out += _dress("Prow.Number", [("3", lambda s: S.numeral(s, s.at((0.0, 3, 0.2), fwd), "3", 0.17, "marking_fresh")), rim(0), rim(1), rim(2), rim(3)], failed, made)
    out += _dress("Prow.Upper", [("emblem", lambda s: S.emblem(s, s.at((0.0, 3, 0.55), fwd), "wings", 0.07)), ("port", lambda s: S.access_port(s, s.at((0.1, 3, 0.7), fwd), r=0.03, bolts=5)), rim(0), rim(1), rim(2), rim(3)], failed, made)
    out += _dress("Prow.Chin", [rim(0), rim(1)], failed, made)
    for tag, sx in (("R", 1), ("L", -1)):
        side = (-sx, -0.6, 0)
        out += _dress(f"Prow.Chamfer{tag}", [("line", lambda s, sx=sx: S.panel_line(s, ("line", (sx * 3, 3, 0.72), (sx * 0.0, 3, 0.72), (-sx * 0.7, -0.7, 0)), gap=0.012)), rim(0, 0.11), rim(1, 0.11), rim(2, 0.11)], failed, made)
        out += _dress(f"Prow.ChamferLow{tag}", [rim(0, 0.1), rim(1, 0.1)], failed, made)
        out += _dress(f"Prow.Shoulder{tag}", [rim(0, 0.07, 0.02, 0.009), rim(1, 0.07, 0.02, 0.009)], failed, made)
        out += _dress(f"Hull.Side{tag}", [rim(0, 0.07, 0.016, 0.006)], failed, made)
    out += _dress("Hull.Face", [("port", lambda s: S.access_port(s, s.at((0.0, 3, -0.08), fwd), r=0.03, bolts=6)), rim(0, 0.07, 0.016, 0.006), rim(1, 0.07, 0.016, 0.006)], failed, made)
    print(f"DETAIL: {made[0]} features made, {len(failed)} failed" + "".join("\n  DETAIL FAILED " + f for f in failed), flush=True)
    part("Detail", out)


def build(B, V, pose, part, prow, hull, turret, wells):
    V = {k: Vector(v) for k, v in V.items()}
    trunk, pelvis = B["Trunk"], B["Pelvis"]
    head = bpy.data.objects["HeadTop"]
    detail(part)
    R.freeze([o for o in bpy.data.objects if o.name.startswith(("Prow.", "Hull.", "Turret.")) and not o.name.endswith(".mass")])
    hull.hide_render = turret.hide_render = False                                   # the small masses stay as the dark cores under their plates
    for m in (hull, turret):
        M.assign(m, R.D)
    # --- the trunk's inside, the neck, the optics ---------------------------------------------------------------------------
    part("Core", R.trunk_core(trunk))
    part("Neck", _put("Neck", R.neck, trunk, top=tuple(trunk.matrix_world.inverted() @ V["head"])))
    part("Turret", _put("TurretKit", R.turret_optics, head, Matrix.Scale(0.86, 4), bevel=0.004))
    part("Shoulder", _put("Shoulder", R.shoulders, trunk))
    part("Backpack", _put("Backpack", R.backpack, trunk) + R.backpack_frame(trunk))
    part("Hips", _put("Hips", R.hips, pelvis, half=V["hip_r"].x))
    # --- legs ---------------------------------------------------------------------------------------------------------------
    for tag, sx in (("L", -1), ("R", 1)):
        s = "_l" if sx < 0 else "_r"
        mir = MIRROR if sx < 0 else Matrix.Identity(4)
        th, sh, ft = B["Thigh" + tag], B["Shin" + tag], B["Foot" + tag]
        L1, L2 = (V["knee" + s] - V["hip" + s]).length, (V["ankle" + s] - V["knee" + s]).length
        part("Thigh" + tag, _put("Thigh" + tag, R.thigh, th, mir, L=L1) + R.thigh_frame(th, tag, L1))
        part("Shin" + tag, _put("Shin" + tag, R.shin, sh, mir, L=L2) + R.shin_frame(sh, tag, L2))
        flex = math.degrees(math.atan2(-(th.matrix_world.to_3x3().inverted() @ sh.matrix_world.to_3x3().col[2]).y, (th.matrix_world.to_3x3().inverted() @ sh.matrix_world.to_3x3().col[2]).z))
        at_knee = th.matrix_world.copy()
        at_knee.translation = V["knee" + s]
        part("Knee" + tag, _rig("Knee" + tag, joints.clevis_knee, at_knee @ mir @ Matrix.Scale(KNEE, 4), flex, -125.0, 0.0, stubs=False, drive="four_bar"))
        at_ankle = sh.matrix_world.copy()
        at_ankle.translation = V["ankle" + s]
        up = sh.matrix_world.to_3x3().col[2]
        pitch = -math.degrees(math.atan2(-up.y, up.z))
        part("Ankle" + tag, _rig("Ankle" + tag, joints.ankle_strut, at_ankle @ mir @ Matrix.Scale(ANKLE, 4), max(-18.0, min(22.0, pitch)), -18.0, 22.0, stubs=False))
        part("Foot" + tag, _put("Foot" + tag, R.foot, ft, mir, drop=V["ankle" + s].z - min(V["toe" + s].z - 0.03, 0.0)))
    # --- arms ---------------------------------------------------------------------------------------------------------------
    for tag, sx in (("L", -1), ("R", 1)):
        s = "_l" if sx < 0 else "_r"
        mir = MIRROR if sx < 0 else Matrix.Identity(4)
        ua, fa = B["UpperArm" + tag], B["Forearm" + tag]
        La, Lf = (V["elbow" + s] - V["shoulder" + s]).length, (V["wrist" + s] - V["elbow" + s]).length
        ob = 1.0 if (ua.matrix_world.to_3x3() @ Vector((1, 0, 0))).x * sx > 0 else -1.0     # which of the bone's x is outboard
        side = Matrix.Diagonal((ob, 1, 1, 1))
        part("Pauldron" + tag, _put("Pauldron" + tag, R.pauldron, ua, side, comms=sx > 0))
        part("UpperArm" + tag, _put("UpperArm" + tag, R.upper_arm, ua, side, L=La))
        if sx > 0:
            along = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))        # the weapon's bore (+y) down the forearm, its top (+z) forward
            part("Laser", _put("Laser", weapons_forearm.r3_forearm, fa, side @ along @ Matrix.Scale(0.48 / 0.62, 4), size="S", pods=2, laser=0.78))
        else:
            part("ForearmL", _put("ForearmL", R.forearm, fa, side, L=Lf))
            at_wrist = fa.matrix_world.copy()
            at_wrist.translation = V["wrist" + s]
            part("Hand", _rig("Hand", hands.utility_hand, at_wrist @ Matrix.Rotation(math.radians(-90), 4, "Z") @ Matrix.Diagonal((-1, 1, 1, 1)) @ Matrix.Scale(HAND, 4), 38.0, 0.0, 100.0))
    part("Hoses", R.hoses(B, V), frozen=False)
    M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal", "khaki": R.P, "olive": R.P, "olive_light": R.P2})
    for o in bpy.data.objects:
        if o.get("armature"):
            o.hide_render = True
    M.shells_sound()


def closeups(stage_, cam, parts, out, pose, quick):
    """Each component alone, as it stands on the mech, for the components sheet."""
    if pose == "hero" or quick:
        return
    scene = bpy.context.scene
    meshes = [o for o in scene.objects if o.type in ("MESH", "FONT", "CURVE") and not o.get("stage") and not o.hide_render]
    for tag, (prefixes, az, el, _, _) in COMPONENTS.items():
        keep = [o for o in meshes if o.name.startswith(prefixes)]
        if not keep:
            continue
        hidden = [o for o in meshes if o not in keep]
        for o in hidden:
            o.hide_render = True
        lo, hi = M.bounds([o for o in keep if o.type == "MESH"])
        M.closeup(stage_, cam, (lo + hi) / 2, 0.5 * (hi - lo).length, az, el, out / f"part_{tag}.png", size=(800, 800))
        for o in hidden:
            o.hide_render = False
