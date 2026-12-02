"""SERAPH's upper body (concept sheet images/30.webp; the operator's markup images/32.webp, 33.webp): the torso, the
head, the pauldrons and the arms, built mass first (massing.py) from the numbers in seraph_form.py. One function a
part; each takes the frame it stands in (4x4, to the world) and returns its objects. Metres at the sheet's 9.8 m.

Order of the build, which seraph.py follows and can stop after any step of (SERAPH_STAGE):
  volume   upper_mass, helmet_mass, pauldron_mass: the solid masses alone, to be read as weight against the hero and
           rear silhouettes
  recess   head_recess: the well cut into the mass's top, the helmet set in it
  plates   torso_plates, helmet_plates, pauldron_plates: the masses' surfaces split along the operator's lines
  full     shoulder_bearing, upper_arm, arm (joints.fork_elbow), the forearm weapons, cooling, abdomen, periscopes
"""
import math

import bpy
from mathutils import Matrix, Vector

import massing as MS
import mechlib as M
import seraph_form as SF

T = Matrix.Translation
CORE = "gunmetal"


def mat4(m):
    return Matrix([list(r) for r in m])


def upper_mass(frame, mat="khaki"):
    """Hero and rear views: chest, shoulders and cowl as ONE closed, rounded mass (seraph_form.TORSO). The sternum is
    its foremost point, low; the face above it recedes to the cowl. Returns the mass (uncarved)."""
    return MS.solid("Torso.mass", *SF.loft(SF.TORSO), frame, mat, levels=0)


def helmet_mass(frame, mat="khaki"):
    """COCKPIT / SENSOR CLUSTER inset: the helmet as a low dome (seraph_form.HELM), in the helmet's frame."""
    return MS.solid("Helmet.mass", *SF.loft(SF.HELM, crown=0.2), frame @ T(SF.HELMET["at"]), mat, levels=1)


def pauldron_mass(frame, side, mat="khaki"):
    """Hero and rear views: a pauldron as a closed mass (seraph_form.PAULDRON), canted, its crown inboard."""
    return MS.solid(f"Pauldron{'L' if side < 0 else 'R'}.mass", *SF.loft(SF.PAULDRON["rings"]), frame @ mat4(SF.pauldron_frame(side)), mat, levels=1)


def head_recess(frame):
    """COCKPIT inset: the well the head sits in, cut into the top of the mass and open to the front. The cutter."""
    return MS.ellipsoid("Recess.cut", SF.RECESS["at"], SF.RECESS["r"], frame)


def shoulder_cut(frame, side):
    """The bore a shoulder's bearing passes through in the flank and the pauldron's inner plate. The cutter."""
    x, y, z = SF.SHOULDER
    return MS.drum(f"Shoulder{'L' if side < 0 else 'R'}.cut", (side * (x - 0.1), y, z), (1, 0, 0), 0.6, 1.6, frame)


def torso_plates(mass, cutters):
    """Hero view and the operator's two chest lines: the mass's surface split into plates. The centre plate is
    bounded by her lines and stands proudest; the breast blocks stand proud of the inner breasts; the collar is a
    raised rim round the well. Each is a shell of its own with a wall (massing.plate)."""
    out = []
    for name, keep, proud, wall in SF.torso_plates():
        obj = MS.plate(f"Torso.{name}", mass, keep, proud, wall, cutters=cutters)
        if obj:
            out.append(obj)
    return out


def helmet_plates(mass):
    """COCKPIT inset: the helmet's crown panels and nape over its dark core; the brow is the crown's front edge."""
    return [o for o in (MS.plate(f"Helmet.{name}", mass, keep, proud, wall, bevel=0.012) for name, keep, proud, wall in SF.helmet_plates()) if o]


def visor(frame):
    """COCKPIT inset: the slit under the brow. Returns (the cutter, the two amber eyes and the jaw as objects)."""
    hf = frame @ T(SF.HELMET["at"])
    cut = MS.slab("Visor.cut", SF.VISOR["at"], SF.VISOR["size"], hf)
    if "amber_eye" not in M.MATS:
        M.material("amber_eye", (0.02, 0.01, 0.0), 0.0, 0.3, emission=((1.0, 0.3, 0.04), 3.0))
    b = M.Build("Face", None, hf)
    b[CORE].box(T((0, 0.3, -0.13)), (0.8, 0.1, 0.2))                 # the dark face behind the slit
    for s in (-1, 1):
        b["amber_eye"].box(T((s * 0.2, 0.37, -0.13)) @ Matrix.Rotation(math.radians(-s * 12), 4, "Y"), (0.17, 0.04, 0.035))
        b[CORE].box(T((s * 0.33, 0.4, -0.3)), (0.2, 0.3, 0.26))
    b[CORE].box(T((0, 0.46, -0.3)), (0.3, 0.3, 0.22))
    b[CORE].box(T((0, 0.5, -0.2)), (0.5, 0.2, 0.03))
    return cut, b.done()


def pauldron_plates(mass, side, cutters=()):
    """Hero view, the operator's pauldron line (left) and battery line (right): the pauldron's mass split at the arch
    into a hood of lapped plates and, on the left shoulder, the shield before it. The right shoulder's mouth is open
    for the battery."""
    tag = "L" if side < 0 else "R"
    return [o for o in (MS.plate(f"Pauldron{tag}.{name}", mass, keep, proud, wall, cutters=cutters) for name, keep, proud, wall in SF.pauldron_plates(face=side < 0)) if o]


def shoulder_bearing(frame, side):
    """Hero view, the left shoulder: a ribbed bearing drum out of the torso's flank, as wide as the breast is deep,
    and the yoke that carries the pauldron over it."""
    x, y, z = SF.SHOULDER
    tag = "L" if side < 0 else "R"
    b = M.Build(f"Shoulder{tag}", None, frame @ M.frame_at((side * 1.7, y, z), (side, 0, 0)))
    g = b[CORE]
    g.lathe(Matrix.Identity(4), [(0.0, 0.0), (0.62, 0.0), (0.62, 0.22), (0.5, 0.26), (0.5, 0.62), (0.56, 0.66), (0.56, 0.86), (0.36, 0.9), (0.36, 1.2), (0.0, 1.2)], 40)
    for k in range(4):
        b["machine"].lathe(T((0, 0, 0.3 + 0.085 * k)), [(0.5, 0.0), (0.54, 0.01), (0.54, 0.045), (0.5, 0.055)], 40)
    b["machine"].bolts(T((0, 0, 0.22)), 0.57, 16, 0.03)
    # the pauldron's carrier: a post up from the drum's outer end to the cap
    g.box(T((0, 0.45, 0.95)), (0.5, 0.5, 0.36))
    return b.done()


def _limb_frame(a, b, forward=(0, 1, 0)):
    """A frame at a, its z toward b, its y as near `forward` as that allows."""
    return M.frame_at(a, Vector(b) - Vector(a), forward)


def arm(frame, side):
    """Hero view: an arm from the shoulder to the wrist on joints.fork_elbow (the library's SERAPH elbow: the upper
    arm's ribbed spine into the forearm's deep collar, twin rams), the upper arm's armour over the spine. Returns
    (objects, the forearm's frame: origin at the elbow, y down the forearm, z its upper side)."""
    import jointlib as J
    import joints
    key = "l" if side < 0 else "r"
    tag = key.upper()
    sx, sy, sz = SF.SHOULDER
    top = Vector((side * (sx + 0.45), sy, sz - 0.1))
    elbow, wrist = Vector(SF.ARMS[key]["elbow"]), Vector(SF.ARMS[key]["wrist"])
    z = (top - elbow).normalized()
    f = (wrist - elbow).normalized()
    y = (f - z * f.dot(z)).normalized()
    x = y.cross(z)
    origin = Matrix((x, y, z)).transposed().to_4x4()
    origin.translation = elbow
    bend = math.degrees(math.atan2(f.dot(y), -f.dot(z)))
    K = (top - elbow).length / 1.3                                   # fork_elbow's upper arm is 1.3 m of spine and block
    rig = J.Rig(f"Elbow{tag}", frame @ origin @ Matrix.Scale(K, 4), min(-62.0, bend - 5), max(0.0, bend + 5))
    joints.fork_elbow(rig, bend)
    rig.done()
    print(f"ARM {tag}: elbow bend {bend:.1f}, scale {K:.2f}", flush=True)
    # the upper arm's armour: a rounded mass round the spine, split front from flank
    rings = [(0.25 * K, 0.36 * K, 0.4 * K, 0.36 * K, 0.0, 3.2), (0.7 * K, 0.42 * K, 0.46 * K, 0.4 * K, 0.0, 3.2), (1.15 * K, 0.4 * K, 0.42 * K, 0.38 * K, 0.0, 3.0)]
    mass = MS.solid(f"UpperArm{tag}.mass", *SF.loft(rings, crown=0.1), frame @ origin, CORE, levels=1)
    out = [mass]
    for name, keep, proud in (("Front", SF.band("y", 0.05) + SF.band("z", 0.3 * K, 1.2 * K), 0.07), ("Out", SF.band("y", None, 0.0) + SF.band("z", 0.2 * K, 1.1 * K) + (SF.band("x", None, 0.05) if side < 0 else SF.band("x", -0.05)), 0.05),
                              ("Rear", SF.band("y", None, -0.05) + SF.band("z", 0.45 * K, 1.25 * K) + (SF.band("x", 0.1) if side < 0 else SF.band("x", None, -0.1)), 0.03)):
        out.append(MS.plate(f"UpperArm{tag}.{name}", mass, keep, proud, 0.07))
    fore = Matrix((f.cross(y.cross(f)).cross(f) * 0 + x, f, x.cross(f))).transposed().to_4x4()
    fore.translation = elbow
    return out, frame @ fore


def cooling(frame, top=3.5, foot=0.42, half=0.78, width=0.95, depth=0.8, y=-1.02):
    """REAR COOLING ASSEMBLIES inset and the rear view: two tall housings on the back, each a slab-walled box with a
    stepped cap, its rear face a deep frame round a bank of vertical fins, a U of pipe under its foot. `top` is the
    caps' top in the torso's frame: the figure's highest point."""
    b = M.Build("Cooling", None, frame)
    k, d = b["khaki"], b[CORE]
    h = top - foot
    for s in (-1, 1):
        at = T((s * half, y - depth / 2, foot))
        wall = 0.09
        k.box(at @ T((0, depth / 2 - 0.1, h / 2)), (width, 0.2, h))                                   # the back wall, on the torso
        for sx in (-1, 1):
            k.box(at @ T((sx * (width / 2 - wall / 2), 0, h / 2)), (wall, depth, h - 0.1))            # cheeks
        k.box(at @ T((0, 0, wall / 2)), (width, depth, wall))                                           # foot
        k.box(at @ T((0, 0, h - 0.14)), (width + 0.06, depth + 0.06, 0.12))                             # cap, stepped
        k.box(at @ T((0, 0.04, h - 0.03)), (width - 0.16, depth - 0.16, 0.1))
        k.box(at @ T((0, -depth / 2 + 0.04, 0.3)), (width, 0.08, 0.5))                                  # the frame's sill
        k.box(at @ T((0, -depth / 2 + 0.04, h - 0.45)), (width, 0.08, 0.5))                             # and lintel
        n = 13
        for i in range(n):
            x = (i - (n - 1) / 2) * (width - 2 * wall - 0.06) / (n - 1)
            d.box(at @ T((x, -depth / 2 + 0.2, h / 2)), (0.018, 0.3, h - 0.9))
        d.box(at @ T((0, 0.0, h / 2)), (width - 2 * wall, depth - 0.3, h - 0.3))                        # the core behind the fins
        for j in range(5):
            d.box(at @ T((0, -depth / 2 + 0.08, 0.7 + j * (h - 1.4) / 4)), (width - 2 * wall, 0.04, 0.04))
        k.hull([(s * half + sx * 0.3, y - depth - 0.0 + 0.02, foot + h * 0.12 + dz) for sx in (-1, 1) for dz in (0, 0.5)] + [(s * half + sx * 0.3, y - depth - 0.07, foot + h * 0.12 + dz) for sx in (-1, 1) for dz in (0.06, 0.44)])
    out = b.done()
    for s in (-1, 1):
        a, c = frame @ Vector((s * (half - 0.25), y - depth * 0.5, foot)), frame @ Vector((s * 0.25, y - 0.2, foot - 0.35))
        M.hose(f"CoolingPipe{s}", a, (0, 0, -1), c, (0, 1, 0.2), 0.09, sag=0.0)
    return out


def abdomen(frame):
    """Hero view, under the chest: the dark, segmented column from the waist ring up into the mass, three stepped
    blocks and a khaki lame before the lowest, hoses each side."""
    b = M.Build("Abdomen", None, frame)
    d = b[CORE]
    for k, (w, dp, z0, z1) in enumerate(((1.25, 1.15, 0.0, 0.34), (1.05, 1.0, 0.34, 0.62), (0.9, 0.9, 0.62, 1.0))):
        d.prism(T((0, 0.05, z0)), M.rect(w, dp, 0.16), z1 - z0, chamfer=0.04)
    b["khaki"].hull([(sx * 0.42, 0.62, 0.03) for sx in (-1, 1)] + [(sx * 0.34, 0.74, 0.3) for sx in (-1, 1)] + [(sx * 0.42, 0.52, 0.03) for sx in (-1, 1)] + [(sx * 0.34, 0.62, 0.32) for sx in (-1, 1)])
    out = b.done()
    for s in (-1, 1):
        for j, x in enumerate((0.5, 0.72)):
            M.hose(f"ChestHose{s}{j}", frame @ Vector((s * x, 0.75 - 0.2 * j, 0.5)), (0, 0.3, -1), frame @ Vector((s * (x + 0.1), 0.3 - 0.2 * j, -0.05)), (0, -0.2, -1), 0.07, sag=0.0)
    return out
