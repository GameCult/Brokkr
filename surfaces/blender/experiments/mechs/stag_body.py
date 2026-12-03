"""STAG's hull, arms and leg armour (images/37.webp; the prompt in the scratchpad's batch3-design-prompts.md is the
design intent, aetheria-release:ruling:concept-prompt-is-design-intent). One function a part; each takes the frame
it stands on (the torso's host, an empty at the waist pin: every part is authored in its frame) and returns its
objects. Metres at the sheet's 8.5 m. Numbers in stag_form.

Mass first (mech-pass2-common): torso_mass is one closed solid, the chest's weight read against the hero and rear
silhouettes before any plate; it stays as the dark core. The armour over it is "elegant interlocking curved
composite shells" (the prompt): each a free cage (cagekit, brokkr_kitbash.shell) of a few vertices with its creases
where the form breaks: the breast shells that carry the 37, the centre keel, the brow over the recessed cockpit,
the lower chest's V, the dorsal module's cover; on the limbs the thigh shields, the shin and metatarsus plates,
the upper arms' shells.
"""
import math

import bpy
from mathutils import Matrix, Vector

import cagekit as CK
import massing as MS
import mechlib as M
import stag_form as SF

F, T = M.frame_at, Matrix.Translation
CORE = "gunmetal"
PLATE = "khaki"


def _ring(z, hw, yf, yr, n=8, power=4.0):
    y0, ry = (yf + yr) / 2, (yf - yr) / 2
    out = []
    for k in range(n):
        a = 2 * math.pi * (k + 0.5) / n
        c, s = math.cos(a), math.sin(a)
        out.append((hw * math.copysign(abs(c) ** (2 / power), c), y0 + ry * math.copysign(abs(s) ** (2 / power), s), z))
    return out


def _loft(rings, bottom, top, n=8):
    pts = [p for r in rings for p in _ring(*r, n=n)]
    faces = []
    for i in range(len(rings) - 1):
        for k in range(n):
            a, b = i * n + k, i * n + (k + 1) % n
            faces.append((a, b, b + n, a + n))
    lo, hi = len(pts), len(pts) + 1
    pts += [bottom, top]
    for k in range(n):
        faces.append((lo, (k + 1) % n, k))
        faces.append((hi, (len(rings) - 1) * n + k, (len(rings) - 1) * n + (k + 1) % n))
    return pts, faces


CHEST = [(0.3, 0.38, 0.42, -0.38), (0.62, 0.8, 0.72, -0.45), (0.95, 1.26, 0.86, -0.5), (1.35, 1.4, 0.86, -0.5), (1.6, 1.1, 0.62, -0.45)]


def torso_mass(frame, mat=CORE):
    """Hero and rear views: the hull as one closed mass, the narrow waist's top widening to the broad upper chest
    (CHEST: z, half-width, front, rear in the torso's frame)."""
    pts, faces = _loft(CHEST, (0.0, 0.0, 0.22), (0.0, 0.08, 1.7))
    return MS.solid("Torso.mass", pts, faces, frame.matrix_world, mat, levels=1)


def _mirror_rows(rows, s):
    return [[(s * x, y, z) for x, y, z in r] for r in rows]


def breast_shell(frame, side):
    """Hero view: a "37" shell, the big curved plate over each upper chest corner, wrapping its front, its outer
    side and the crown, the shoulder's arm coming out from under its lower edge. A free cage of 4 x 4: four stations
    up the chest, four round it (inboard front, the front's outer corner, the side, the side's rear). The outer
    corner is creased down its length (the hero view's light edge), the crown's turn on its front half."""
    tag = "R" if side > 0 else "L"
    rows = [[(0.5, 0.86, 0.7), (1.12, 0.86, 0.68), (1.42, 0.4, 0.7), (1.38, -0.44, 0.72)],
            [(0.48, 1.04, 0.95), (1.28, 1.04, 0.93), (1.62, 0.44, 0.95), (1.58, -0.52, 0.97)],
            [(0.5, 1.04, 1.44), (1.3, 1.04, 1.44), (1.64, 0.44, 1.44), (1.6, -0.54, 1.44)],
            [(0.58, 0.66, 1.7), (1.14, 0.66, 1.7), (1.38, 0.34, 1.7), (1.34, -0.46, 1.68)]]
    sheet = CK.grid(_mirror_rows(rows, side), crease_cols=[(1, 1.0)])
    sheet["creases"] += [[8, 9, 1.0], [9, 10, 1.0], [4, 5, 0.7]]        # the crown's turn over the front and the corner; the lower bevel of the front
    sheet["rim"] = 1.0
    b = M.Build(f"Breast{tag}", frame, Matrix.Identity(4))
    obj = CK.shell(f"Breast{tag}.shell", sheet, b, PLATE, thickness=0.08, levels=2, bevel=0.015, inside=(side * 0.8, 0.0, 1.2))
    return [obj]


def keel(frame):
    """Hero view: the centre plate under the cockpit, a V narrowing down the chest to a point over the waist, its
    middle a soft ridge. Free cage, mirrored: three stations, three columns a side."""
    rows = [[(0.0, 1.26, 1.3), (0.28, 1.16, 1.3), (0.48, 0.98, 1.28)],
            [(0.0, 1.2, 1.0), (0.22, 1.1, 1.0), (0.38, 0.94, 0.98)],
            [(0.0, 0.98, 0.44), (0.11, 0.92, 0.46), (0.2, 0.8, 0.5)]]
    sheet = CK.mirrored(CK.grid(rows, crease_cols=[(0, 0.85)]))
    sheet["rim"] = 1.0
    b = M.Build("Keel", frame, Matrix.Identity(4))
    return [CK.shell("Keel.shell", sheet, b, PLATE, thickness=0.07, levels=2, bevel=0.012, inside=(0.0, 0.3, 1.0))]


def brow(frame):
    """COCKPIT inset and the hero view: the sculpted armoured brow over the recessed cockpit, a broad wedge whose
    front edge turns down into a lip; its sides sweep back. Free cage, mirrored: four stations front to back,
    three columns a side; the lip's turn creased, the crown's ridge softly."""
    rows = [[(0.0, 1.62, 1.56), (0.5, 1.48, 1.58), (0.96, 1.12, 1.62)],
            [(0.0, 1.52, 1.74), (0.52, 1.4, 1.76), (0.98, 1.06, 1.78)],
            [(0.0, 0.8, 1.88), (0.54, 0.78, 1.88), (0.96, 0.6, 1.84)],
            [(0.0, 0.0, 1.86), (0.5, 0.0, 1.86), (0.86, 0.02, 1.82)]]
    g = CK.grid(rows, crease_rows=[(1, 1.0)], crease_cols=[(0, 0.5)])
    g["creases"] = [c for c in g["creases"] if not (c[0] in (0, 3) and c[1] in (0, 3))]     # the ridge from the crown back only
    sheet = CK.mirrored(g)
    sheet["rim"] = 1.0
    b = M.Build("Brow", frame, Matrix.Identity(4))
    out = [CK.shell("Brow.shell", sheet, b, PLATE, thickness=0.06, levels=2, bevel=0.012, inside=(0.0, 0.6, 1.48))]
    # the cheeks that carry it down to the breast shells, either side of the cockpit
    for s in (-1, 1):
        b[PLATE].hull([(s * x, y, z) for x, y, z in ((0.62, 1.2, 1.58), (0.82, 1.0, 1.63), (0.6, 1.08, 1.32), (0.8, 0.9, 1.34), (0.62, 0.7, 1.66), (0.8, 0.6, 1.38))])
    out += b.done(bevel=0.02)
    return out


def cockpit(frame):
    """COCKPIT inset ("RECESSED COCKPIT"): deep under the brow, a dark well, a long amber canopy slit in a framed
    visor, a chin block under it."""
    if "amber_canopy" not in M.MATS:
        M.material("amber_canopy", (0.05, 0.025, -0.12), 0.2, 0.12, emission=((1.0, 0.42, -0.07), 1.6), coat=1.0)
    b = M.Build("Cockpit", frame, Matrix.Identity(4))
    d = b[CORE]
    d.hull([(s * x, y, z) for s in (-1, 1) for x, y, z in ((0.58, 0.7, 1.28), (0.58, 0.7, 1.62), (0.52, 1.2, 1.32), (0.52, 1.16, 1.56))])
    b["amber_canopy"].hull([(s * x, y, z) for s in (-1, 1) for x, y, z in ((0.44, 1.2, 1.41), (0.44, 1.22, 1.48), (0.4, 1.24, 1.44))])
    b[PLATE].prism(F((0, 1.18, 1.36), (0, 1, -0.3), (0, 0, 0.88)), M.rect(1.0, 0.09, -0.1), 0.06, 0.02)          # the visor's sill
    b["machine"].box(T((0, 1.22, 1.445)), (0.03, 0.04, -0.02))
    return b.done(bevel=0.01)


def lower_chest(frame):
    """Hero view: under each breast shell a V plate sloping in to the waist. Free cage 3 x 3 a side."""
    out = []
    for s in (-1, 1):
        rows = [[(0.3, 0.84, 0.76), (0.7, 0.82, 0.72), (0.98, 0.46, 0.7)],
                [(0.26, 0.72, 0.5), (0.55, 0.68, 0.48), (0.76, 0.38, 0.48)],
                [(0.2, 0.52, 0.27), (0.38, 0.48, 0.27), (0.5, 0.27, 0.3)]]
        sheet = CK.grid(_mirror_rows(rows, s), crease_rows=[(1, 0.7)])
        sheet["rim"] = 1.0
        tag = "R" if s > 0 else "L"
        b = M.Build(f"LowerChest{tag}", frame, Matrix.Identity(4))
        out.append(CK.shell(f"LowerChest{tag}.shell", sheet, b, PLATE, thickness=0.06, levels=2, bevel=0.012, inside=(s * 0.3, 0.2, 0.6)))
    return out


def abdomen(frame):
    """Hero view: the narrow waist, a dark segmented column from the waist ring up into the chest, ribbed, with a
    hose pair each side."""
    b = M.Build("Abdomen", frame, Matrix.Identity(4))
    d = b[CORE]
    for k, (w, dp, z0, z1) in enumerate(((0.78, 0.7, 0.0, 0.18), (0.66, 0.6, 0.18, 0.34), (0.72, 0.66, 0.34, 0.5))):
        d.prism(T((0, 0.0, z0)), M.rect(w, dp, 0.12), z1 - z0, chamfer=0.03)
    for j in range(4):
        b["machine"].lathe(T((0, 0, 0.04 + 0.11 * j)), [(0.0, 0.0), (0.4, 0.0), (0.4, 0.03), (0.0, 0.03)], 24)
    out = b.done()
    for s in (-1, 1):
        for j, x in enumerate((0.3, 0.42)):
            M.hose(f"WaistHose{s}{j}", frame.matrix_world @ Vector((s * x, 0.3 - 0.25 * j, 0.62)), (0, 0, -1), frame.matrix_world @ Vector((s * (x + 0.05), 0.2 - 0.25 * j, -0.08)), (0, 0, -1), 0.05, sag=0.0)
    return out


def dorsal(frame):
    """Rear views, "TARGETING COMPUTERS / ELECTRONIC WARFARE SUITE": the large equipment module on the back, a tall
    chamfered box; its rear a curved cover shell (a free cage 3 x 3) with the stag's head stencilled on it, framed by
    side plates; vents and conduit boxes on its flanks; two whips and a stub mast on top."""
    x, (y0, y1), (z0, z1) = SF.TORSO["dorsal"]["x"], SF.TORSO["dorsal"]["y"], SF.TORSO["dorsal"]["z"]
    b = M.Build("Dorsal", frame, Matrix.Identity(4))
    k, d = b[PLATE], b[CORE]
    k.prism(F((0, y0 + 0.05, (z0 + z1) / 2), (0, -1, 0), (0, 0, 1)), M.rect(2 * x, z1 - z0, 0.16), y0 - y1 - 0.06, chamfer=0.06)
    for s in (-1, 1):
        k.prism(F((s * x, (y0 + y1) / 2, (z0 + z1) / 2 + 0.2), (s, 0, 0), (0, 0, 1)), M.rect(0.8 * (y0 - y1), 0.62 * (z1 - z0), 0.08), 0.06, 0.025)   # side plates
        for j in range(5):
            d.box(T((s * (x + 0.07), (y0 + y1) / 2 - 0.15, z0 + 0.35 + 0.1 * j)), (0.04, 0.5, 0.05))                                              # vents
        d.box(T((s * (x - 0.05), y1 + 0.1, z0 + 0.3)), (0.22, 0.3, 0.4))
    k.prism(T((0, (y0 + y1) / 2, z1 - 0.01)), M.rect(1.5 * x, 0.7 * (y0 - y1), 0.08), 0.08, 0.03)                                                  # the top's plate
    d.box(T((0, (y0 + y1) / 2 - 0.1, z1 + 0.12)), (0.36, 0.3, 0.16))
    b["machine"].rod((0.0, (y0 + y1) / 2 - 0.1, z1 + 0.18), (0.0, (y0 + y1) / 2 - 0.1, z1 + 0.62), 0.04)
    for s in (-1, 1):
        b["rubber"].rod((s * 0.4 * x, y1 + 0.25, z1 + 0.02), (s * 0.45 * x, y1 + 0.2, z1 + 0.85), 0.012, 6)
    out = b.done(bevel=0.02)
    # the rear cover: a shallow curved shell proud of the box's back
    rows = [[(-0.5, y1 - 0.06, z1 - 0.25), (0.0, y1 - 0.13, z1 - 0.22), (0.5, y1 - 0.06, z1 - 0.25)],
            [(-0.54, y1 - 0.08, (z0 + z1) / 2 + 0.2), (0.0, y1 - 0.18, (z0 + z1) / 2 + 0.2), (0.54, y1 - 0.08, (z0 + z1) / 2 + 0.2)],
            [(-0.46, y1 - 0.06, z0 + 0.6), (0.0, y1 - 0.12, z0 + 0.62), (0.46, y1 - 0.06, z0 + 0.6)]]
    sheet = CK.grid(rows)
    sheet["rim"] = 1.0
    cb = M.Build("Dorsal.cover", frame, Matrix.Identity(4))
    out.append(CK.shell("Dorsal.cover", sheet, cb, PLATE, thickness=0.06, levels=2, bevel=0.012, inside=(0.0, (y0 + y1) / 2, (z0 + z1) / 2)))
    out.append(M.stencil_text("Dorsal.mark", frame, F((0, y1 - 0.2, (z0 + z1) / 2 + 0.35), (0, -1, 0), (0, 0, 1)), "37", 0.26))
    return out


def batteries(frame):
    """MISSILE BATTERY DETAIL and the rear view: two compact batteries (weapons_missile.stag_battery, 2 x 2) on the
    dorsal module's upper corners, their cells angled up and out (TORSO["battery"]: pitch up, yaw out), each on a
    cradle block down to the module."""
    import weapons_missile
    spec = SF.TORSO["battery"]
    out = []
    for s in (-1, 1):
        x, y, z = spec["at"]
        up, yaw = math.radians(spec["up"]), math.radians(spec["out"])
        fire = Vector((s * math.sin(yaw) * math.cos(up), -math.cos(yaw) * math.cos(up), math.sin(up)))      # the cells' line: up, out and back
        top = Vector((0, 0, 1)) - fire * fire.z
        at = F((s * x, y, z), (0, 0, 1), (0, 1, 0))
        rot = Matrix((fire.cross(top.normalized()), fire, top.normalized())).transposed().to_4x4()
        rot.translation = Vector((s * x, y, z))
        build = M.Build(f"Battery{'R' if s > 0 else 'L'}", frame, rot)
        weapons_missile.stag_battery(build, size="M")
        out += build.done()
        cb = M.Build(f"Battery{'R' if s > 0 else 'L'}.cradle", frame, Matrix.Identity(4))
        cb[CORE].hull([(s * (x + dx), y + dy, z0) for dx in (-0.2, 0.2) for dy in (-0.25, 0.25) for z0 in (z - 0.55, SF.TORSO["dorsal"]["z"][1] - 0.5)])
        out += cb.done()
    return out


def pylon_seats(frame):
    """Hero view: the sensor pylons' reinforced seats on the breast shells' crowns, a stepped block a side."""
    b = M.Build("PylonSeats", frame, Matrix.Identity(4))
    for s in (-1, 1):
        x, y, z = SF.ROOT
        b[CORE].hull([(s * (x + dx), y + dy, zz) for dx in (-0.36, 0.36) for dy in (-0.36, 0.36) for zz in (z - 0.3, z + 0.02)])
        b[PLATE].prism(T((s * x, y, z - 0.12)), M.rect(0.86, 0.86, 0.12), 0.1, 0.03)
    return b.done(bevel=0.015)


# --- limbs: dress on kit links -----------------------------------------------------------------------------------

def limb_frame(link, origin_z, side, outboard=1):
    """mechlib.seat on a link: a component drawn upright (x its outboard side for a right part, y front, z up) at
    `origin_z` along the link. Mirrored for the left side."""
    return M.seat(link, (0, 0, origin_z), outboard=outboard, side=side)


def thigh_shield(link, length, side, tag):
    """Hero view: the thigh's big shield, a long oval shell over its front and outer side, widest at mid-thigh,
    its outer front corner a crease down its length. Free cage 4 x 4."""
    cols = [(-0.26, 0.38), (0.1, 0.46), (0.42, 0.26), (0.46, -0.3)]
    rows = CK.rect_rows([(0.5 * length, 0.72, -0.08), (0.2 * length, 0.95, 0.02), (-0.2 * length, 0.92, 0.01), (-0.5 * length + 0.08, 0.64, -0.1)], cols)
    sheet = CK.grid(rows, crease_cols=[(2, 0.8)])
    sheet["rim"] = 1.0
    b = M.Build(f"{tag}.Shield", link, limb_frame(link, 0.5 * length, side))
    return [CK.shell(f"{tag}.Shield", sheet, b, PLATE, thickness=0.07, levels=2, bevel=0.015, inside=(0.0, 0.0, 0.0))]


def shin_plate(link, length, side, tag, front=0.34, width=0.3):
    """Hero view: a front plate down a lower leg link, ridged. Free cage 3 x 3."""
    cols = [(-width, front - 0.12), (0.0, front), (width, front - 0.12)]
    rows = CK.rect_rows([(0.42 * length, 0.9, 0.0), (0.0, 1.0, 0.03), (-0.42 * length, 0.8, -0.02)], cols)
    sheet = CK.grid(rows, crease_cols=[(1, 0.6)])
    sheet["rim"] = 1.0
    b = M.Build(f"{tag}.Plate", link, limb_frame(link, 0.5 * length, side))
    return [CK.shell(f"{tag}.Plate", sheet, b, PLATE, thickness=0.05, levels=2, bevel=0.012, inside=(0.0, 0.0, 0.0))]


def knee(link, side, tag, r=0.36, width=0.7):
    """A joint's drum on a link's tongue pin, capped both sides, and a cap plate over its front."""
    b = M.Build(f"{tag}.Drum", link, Matrix.Identity(4))
    b[CORE].cylinder(F((0, 0, 0), (1, 0, 0)), r, width, 28)
    for s in (-1, 1):
        b["machine"].lathe(F((s * width / 2, 0, 0), (s, 0, 0)), [(0.0, 0.0), (0.82 * r, 0.0), (0.82 * r, 0.05), (0.5 * r, 0.09), (0.0, 0.09)], 28)
        b["machine"].bolts(F((s * (width / 2 + 0.05), 0, 0), (s, 0, 0)), 0.66 * r, 8, 0.025, 0.02)
    return b.done()


def lower_rams(link, length, side, tag):
    """Hero view, the lower legs: two bright rods and their barrels down the metatarsus's back."""
    b = M.Build(f"{tag}.Rams", link, Matrix.Identity(4))
    fr = M.local_dir(link, (0, 1, 0))
    back = -1 if fr.y > 0 else 1
    for x in (-0.12, 0.12):
        b[CORE].cylinder(F((x, back * 0.26, 0.35 * length), (0, 0, 1)), 0.07, 0.5 * length, 16)
        b["steel"].rod((x, back * 0.26, 0.6 * length), (x, back * 0.26, 0.9 * length), 0.035, 12)
        b[CORE].box(T((x, back * 0.2, 0.08 * length)), (0.1, 0.16, 0.12))
    return b.done()


def upper_arm(link, length, side, tag):
    """Hero view: the short upper arm's shell over its front and outer side. Free cage 3 x 3."""
    cols = [(-0.2, 0.26), (0.18, 0.28), (0.3, -0.12)]
    rows = CK.rect_rows([(0.38 * length, 1.0, 0.0), (0.0, 1.08, 0.02), (-0.34 * length, 0.86, -0.02)], cols)
    sheet = CK.grid(rows, crease_cols=[(1, 0.7)])
    sheet["rim"] = 1.0
    b = M.Build(f"{tag}.Shell", link, limb_frame(link, 0.5 * length, side))
    return [CK.shell(f"{tag}.Shell", sheet, b, PLATE, thickness=0.05, levels=2, bevel=0.012, inside=(0.0, 0.0, 0.0))]


def shoulder(frame, side):
    """Hero view: the shoulder's bearing drum under the breast shell, out of the chest's flank."""
    x, y, z = SF.TORSO["shoulder"]
    b = M.Build(f"Shoulder{'R' if side > 0 else 'L'}", frame, F((side * (x - 0.5), y, z + 0.2), (side, 0, 0)))
    b[CORE].lathe(Matrix.Identity(4), [(0.0, 0.0), (0.42, 0.0), (0.42, 0.2), (0.36, 0.24), (0.36, 0.42), (0.0, 0.42)], 32)
    b["machine"].bolts(T((0, 0, 0.2)), 0.38, 12, 0.025)
    return b.done()


def manipulator(wrist, side, curl=34.0):
    """ARM DETAIL: MANIPULATOR, the hero view's left hand: the joints library's long manipulator (hands.manipulator)
    on the wrist's face, hanging on down the arm, its palm turned inboard."""
    import jointlib as J
    import hands
    face = M.local_sockets(wrist)["face"]
    z = -(face.to_3x3() @ Vector((0, 0, 1)))
    inb = M.local_dir(wrist, (-side, 0, 0))
    y = (inb - z * inb.dot(z)).normalized()
    m = Matrix((y.cross(z), y, z)).transposed().to_4x4()
    m.translation = face.translation - z * 0.08
    rig = J.Rig(f"Hand{'R' if side > 0 else 'L'}", wrist.matrix_world @ m @ Matrix.Scale(1.05, 4), 0.0, 100.0)
    hands.manipulator(rig, curl)
    out = rig.done()
    for o in rig_objects(rig):
        o.parent, o.matrix_parent_inverse = wrist, wrist.matrix_world.inverted()
    return out


def rig_objects(rig):
    return [o for o in bpy.context.scene.objects if o.name.startswith(rig.name)]


def laser(fore, length, side):
    """ARM DETAIL: DEFENSIVE LASER EMITTER, the hero view's right forearm: the emitter housing built into the
    forearm (weapons_energy.stag_laser), on the forearm link from the elbow to past the wrist, its lens toward the
    ground ahead."""
    import weapons_energy
    fr = M.local_dir(fore, (0, 1, 0))
    yl = Vector((0, 1 if fr.y > 0 else -1, 0))
    m = Matrix((yl.cross(Vector((0, 0, 1))), Vector((0, 0, 1)), yl)).transposed().to_4x4()   # the weapon's y down the link, its top to the front
    m.translation = Vector((0, 0, 0.18))
    build = M.Build("Laser", fore, m)
    weapons_energy.stag_laser(build, size="M", length=length / 0.8 * 0.9)
    return build.done()


def limb_block(link, z0, z1, w, d, tag, mat="olive", taper=0.85):
    """Hero view: the armoured bulk round a limb link, a chamfered octagonal block from z0 to z1 along it (the
    link's frame), narrowing by `taper` toward z1: what reads as the leg's mass under the shields and plates."""
    b = M.Build(f"{tag}.Block", link, Matrix.Identity(4))
    pts = []
    for z, k in ((z0, 1.0), (z1, taper)):
        a, c = 0.5 * w * k, 0.5 * d * k
        q = 0.3 * min(a, c)
        pts += [(sx * a, sy * (c - q), z) for sx in (-1, 1) for sy in (-1, 1)] + [(sx * (a - q), sy * c, z) for sx in (-1, 1) for sy in (-1, 1)]
    b[mat].hull(pts)
    return b.done(bevel=0.02)
