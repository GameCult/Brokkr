"""MCR-3, a first build: the operator's concept sheet (images/25.webp) laid on its skeleton, its cameras solved, and
its character line built first: the shoulder belt (mcr3_parts.belt and the two pauldrons), one straight chamfered
band at a single height from pauldron face to chest glacis to pauldron face, the hooded head notched into its top
edge, the launcher standing on its right end. Components are in mcr3_parts.py; weapons, hip, knee, ankle and hand
come from the libraries (weapons_*.py, joints.py, hands.py). MECH_STAGE=0 stops at the skeleton."""
import math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import skeleton
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
M.setup()
import mcr3_parts as MP
F, T = M.frame_at, Matrix.Translation
STAGE = int(os.environ.get("MECH_STAGE", "9"))
SK = skeleton.solve("mcr3")
TWIST = float(os.environ.get("MECH_TWIST", "12"))   # the torso turned on its waist ring: the hero draws the 07 band facing to the mech's left of the legs
CFG = dict(pelvis=dict(span=0.7, ring_r=0.4, top_r=0.5, depth=1.0, height=1.0), hip_h=0.3, links=[(1.8, 0.7, 0.75), (2.0, 0.6, 0.7)], pin_r=0.1, bore=0.1, foot=(1.2, 1.7, 0.9), foot_part="talon",
           knee="none", ankle_drive="none", elbow="none", waist_h=0.12, twist=TWIST,
           chassis=dict(width=2.0, depth=1.3, height=2.0, top_r=0.2, side_r=0.34, shoulder=0.66),
           arm=dict(pin_r=0.1, yoke=(0.45, 0.5), twist_r=0.26, upper=1.0, elbow=(0.42, 0.44), fore=1.2),
           aims={"L": ((0, 1, 0.0), None, (-0.35, 0.25, -1)), "R": ((0, 1, 0.0), None, (0.22, 0.55, -0.8))},
           guns={"L": (0.2, 1.0), "R": (0.24, 2.0)})
M.lay(SK, CFG, hull_top=7.35, depth={"L": (0.5, 0.0), "R": (0.6, 0.15)}, elbow_y={"L": 0.2, "R": 0.4})
FOOT, LINKS = CFG["foot"], CFG["links"]
print("LAID", [round(l[0], 2) for l in LINKS], {k: round(v, 2) for k, v in CFG["pelvis"].items()}, {k: round(v, 2) for k, v in CFG["chassis"].items()}, round(CFG["arm"]["upper"], 2), FOOT)
body = M.biped(CFG)
pel, legs, core, arms = body["pelvis"], body["legs"], body["core"], body["arms"]
SEATS = {}
MIR = Matrix.Diagonal((-1.0, 1.0, 1.0, 1.0))


def put(name, fn, host, to_host, **kw):
    """A component (mcr3_parts) or a library weapon (hardpoint.begin scales the Build's own to_host) on a host."""
    SEATS[name] = (host, to_host)
    build = M.Build(name, host, to_host)
    fn(build, **kw)
    return build.done()


def mechanism(name, fn, host, origin, angle, mirror=False, scale=1.0, **kw):
    """A joints.py or hands.py mechanism stood in the build: its rig's origin is `origin` (world: where the hinge is,
    x the hinge's axis, z up the parent limb), scaled and, for the left side, mirrored; its objects ride on `host`."""
    spec = JT.MECHS[fn.__name__]
    rig = JL.Rig(name, Matrix(origin) @ Matrix.Scale(scale, 4) @ (MIR if mirror else Matrix.Identity(4)), spec["lo"], spec["hi"])
    fn(rig, angle, **kw)
    M.update()
    for obj in rig.done():
        obj.parent = host
        obj.matrix_parent_inverse = host.matrix_world.inverted()
    for note in rig.notes:
        print("MECHANISM", name, note)
    return rig


def limb_frame(at, up):
    """A world frame at a hinge: x across the mech (the pin), z along `up` (toward the parent limb), y forward."""
    z = Vector(up).normalized()
    x = Vector((1, 0, 0))
    y = z.cross(x).normalized()
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = Vector(at)
    return m


def pitch(up):
    """Degrees a limb whose upward direction is `up` is swung forward at its lower end (positive about +x)."""
    return math.degrees(math.atan2(-up.y, up.z))


LEVEL = int(os.environ.get("MECH_LEVEL", "9"))   # 1: the character line alone (belt, hood, pauldrons, launcher, ammo box); 9: everything
if STAGE >= 1:
    import joints as JT, jointlib as JL, hands as HD
    import weapons_missile, weapons_ballistic, weapons_energy
    M.update()
    CH = CFG["chassis"]["height"]
    sh_z, sh_x = CFG["chassis"]["shoulder"] * CH, SK["joints"]["shoulder"][0]
    PY, PZ = -0.1, sh_z - 0.25                                # the pauldrons' middle: a little behind and under the shoulder's axis, where the hero's faces solve
    Y0, Z0 = 0.1, PZ - 1.05                                   # the belt: how far its axis stands ahead of the waist's, and its bottom edge; the band is then level with the pauldrons' lower half, as the hero has it
    core.hide_render = True                                   # the kit's chassis box is wider than the keel; the belt, keel and exchangers are the torso
    belt_at = T((0, Y0, Z0))
    put("Belt", MP.belt, core, belt_at)
    put("Hood", MP.hood, core, T((0, Y0 + 0.35, Z0 + MP.BELT["height"])))
    M.stencil_text("Mark07", core, belt_at @ MP.band_frame(-0.22, 0.07), "07", 0.2)       # F()'s x runs to the mech's left on a front face: the 07 stands on the mech's right, as the hero has it
    M.stencil_text("Mark01", core, belt_at @ MP.cheek_frame(1, lift=0.06), "01", 0.2)     # the hull number on the right corner facet
    RH = 1.0                                                  # the right pauldron is the shorter: its bottom is level with the left one's middle band, the launcher takes the height
    RZ0 = PZ - 0.625 + 0.5 * RH + 0.12
    put("PauldronR", MP.pauldron, core, T((sh_x, PY, RZ0)), h=RH)
    put("PauldronL", MP.pauldron, core, T((-sh_x, PY, PZ)) @ MIR, cap=0.42)
    put("AmmoBox", weapons_missile.mcr3_ammo_box, core, T((-sh_x, PY + 0.65, PZ)) @ Matrix.Scale(0.7, 4), cells=1)
    LY = PY - 0.2                                            # the launcher stands on the back half of the pauldron: the hero's top point solved 35 px high with it over the middle, and the REAR view draws it flush with the back
    put("Launcher", weapons_missile.mcr3_launcher, core, T((sh_x - 0.05, LY, RZ0 + 0.5 * RH + 0.4)) @ Matrix.Scale(0.6, 4))
    LAUNCHER_TOP = (sh_x - 0.05, LY + 0.6 * 0.75, RZ0 + 0.5 * RH + 0.4 + 0.6 * 0.63)   # the middle of its top front edge: the hero view's highest point
if STAGE >= 1 and LEVEL >= 2:
    put("Keel", MP.keel, core, belt_at, height=Z0 + 0.02)
    put("Exchangers", MP.exchangers, core, belt_at)
    hipL, hipR = (legs[s]["links"][0].matrix_world.translation.copy() for s in ("L", "R"))
    put("Cod", MP.cod, pel, pel.matrix_world.inverted() @ T((hipL + hipR) / 2))
    (L1, _, _), (L2, _, _) = LINKS
    for side, leg in legs.items():
        sx = -1 if side == "L" else 1
        th, sh = leg["links"]
        hip, knee, ankle = th.matrix_world.translation.copy(), M.sockets(th)["clevis"].translation.copy(), M.sockets(sh)["clevis"].translation.copy()
        put(f"Thigh{side}", MP.thigh, th, M.seat(th, (0, 0, 0), outboard=1, side=sx), length=L1)
        put(f"Shin{side}", MP.shin, sh, M.seat(sh, (0, 0, 0), outboard=1, side=sx), length=L2)
        ft = leg["foot"]
        ft.hide_render = True                                 # the kit's talon; foot() and the ankle mechanism's wedges are the foot
        put(f"Foot{side}", MP.foot, ft, M.seat(ft, (0, 0, FOOT[2])))
        t_up, s_up = hip - knee, knee - ankle
        mechanism(f"Hip{side}", JT.rotary_hip, pel, T((sx * (abs(hip.x) - 0.52), hip.y, hip.z)), pitch(t_up), mirror=sx < 0, scale=1.0, splay=0.0, stubs=False)
        mechanism(f"Knee{side}", JT.lobster_knee, th, limb_frame(knee, t_up), pitch(s_up) - pitch(t_up), mirror=sx < 0, scale=1.45)
        mechanism(f"Ankle{side}", JT.ankle_strut, sh, limb_frame(ankle, s_up), -pitch(s_up), mirror=sx < 0, scale=1.25)
    for side, arm in arms.items():
        sx, up, fore = arm["sx"], arm["upper"], arm["fore"]
        bpy.data.objects.remove(arm["cannon"], do_unlink=True)
        shoulder, elbow = M.sockets(arm["yoke"])["clevis"].translation.copy(), M.sockets(arm["elbow"])["clevis"].translation.copy()
        put(f"UpperArm{side}", MP.upper_arm, up, M.seat(up, (0, 0, 0), outboard=1, side=sx), length=(shoulder - elbow).length - 0.15)
        face = M.local_sockets(fore)["face"]
        world = fore.matrix_world.to_3x3()
        roll = max(range(4), key=lambda q: (world @ (face.to_3x3() @ (Matrix.Rotation(q * math.pi / 2, 3, "Z") @ Vector((0, -1, 0))))).z)
        bore = face @ Matrix.Rotation(roll * math.pi / 2, 4, "Z") @ Matrix.Rotation(math.pi / 2, 4, "X")     # a weapon's frame at the forearm's end: its y out along the arm, its z up
        if side == "R":
            put("Autocannon", weapons_ballistic.mcr3_autocannon, fore, bore @ T((0, -CFG["arm"]["fore"] - 0.1, 0)) @ Matrix.Scale(0.6, 4))
        else:
            put("ForearmL", MP.forearm, fore, M.seat(fore, (0, 0, 0), outboard=1, side=sx), length=CFG["arm"]["fore"])
            put("Emitter", weapons_energy.mcr3_laser_emitter, fore, M.seat(fore, tuple(face.translation * 0.8), scale=0.5))
            wrist = fore.matrix_world @ face.translation
            mechanism("HandL", HD.gripper, fore, limb_frame(wrist, elbow - wrist), 55.0)

lo, _ = M.bounds()
pel.location.z -= lo.z
M.update()
M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal", "olive": "khaki"})   # the libraries' olive plates take the sheet's one armour colour
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "WIDTH", round(hi.x - lo.x, 2))
M.report_skeleton("mcr3", body)
POINTS = M.joint_points(body)
for s in ("l", "r"):                                          # the ground under each ankle and each middle toe's tip: marked points off the joints' plane, which pin the lens the joints alone leave loose
    POINTS[f"sole_{s}"] = Vector((POINTS[f"ankle_{s}"].x, POINTS[f"ankle_{s}"].y, 0.0))
    POINTS[f"toe_{s}"] = Vector((POINTS[f"ankle_{s}"].x, POINTS[f"ankle_{s}"].y + MP.TOE, 0.0))
if STAGE >= 1:
    POINTS["top"] = core.matrix_world @ Vector(LAUNCHER_TOP)
M.field_views("mcr3", t0, hero=(18.0, 3.0), rear=(180.0, 2.0), samples=48, hero_size=(1400, 1826), joints=POINTS,
              solve=True, frames={k: host.matrix_world @ to_host for k, (host, to_host) in SEATS.items()})
