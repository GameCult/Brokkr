"""RAPTOR's parts (concept sheet images/38.webp), built mass first (massing.py) from the numbers in raptor_form.py.
One function a part; each returns its objects. Metres at the sheet's 6.8 m; the hull's frame is the world's.

Order of the build, which raptor.py follows and can stop after any step of (RAPTOR_STAGE):
  volume   torso_mass: ONE closed mass from the nose to the spine's tip whose side profile is the traced curve; the
           legs' masses on the digitigrade skeleton at the SIDE pose
  plates   hull_plates: the hull's armour and glazing as FREE cages lapped over the dark core (raptor_form.hull_plates)
  full     the skeleton as kit joints (digitigrade.py: hip, knee, hock, ankle; shoulder, elbow; the lasers'
           traverse), the legs' armour carried by its links, the feet (feet.raptor_claws), the lasers and the
           dorsal battery from the weapons library, the spine's cooling and jump jets

The hull is authored in its own coordinates (raptor_form.SHEET) and stood in the world by OFF, which carries it
back over the hips; W(yh) is a hull station's world y.
"""
import json
import math

import bpy
import numpy as np
from mathutils import Matrix, Vector

import digitigrade as DG
import massing as MS
import mechlib as M
import raptor_form as RF
import sidehull as SH

T = Matrix.Translation
I4 = Matrix.Identity(4)
OFF = Matrix(RF.OFF)
CORE = "gunmetal"
P = "khaki"
CAGES = {}           # free-cage plates as built: {name: {"verts", "authored", "faces", "edges", "creased", "share", "poles"}}
JOINTS = {}          # the kit's joints reports, by root


def W(yh):
    return yh - RF.SHIFT


def plates(prefix, mass, specs, smooth=14.0):
    """massing.plate for each spec (name, keep, proud, wall, chamfer, material): a limb's mass split into plates."""
    out = []
    for name, keep, proud, wall, chamfer, mat in specs:
        obj = MS.plate(f"{prefix}.{name}", mass, keep, proud, wall, mat=mat, bevel=chamfer, flat=False)
        if obj:
            obj.modifiers["Kit Solidify"].use_even_offset = False
            M.shade(obj, smooth)
            out.append(obj)
    return out


def freeze(objects):
    """brokkr_kitbash.freeze on each finished object that has modifiers: its evaluated mesh becomes its mesh."""
    n = 0
    for o in objects:
        if o is not None and o.type == "MESH" and any(m.show_viewport for m in o.modifiers):
            try:
                bpy.ops.brokkr_kitbash.freeze(object_name=o.name)
                n += 1
                if o.name in CAGES:
                    M.shade(o, 30.0)          # a cage's facets and walls read flat; only its own soft turns are smoothed
            except RuntimeError as error:
                print(f"FREEZE {o.name}: {str(error).strip()[:160]}", flush=True)
    return n


def faceted(obj, angle=14.0):
    M.shade(obj, angle)
    return obj


def torso_mass(mat=P, core=False):
    """SIDE view, the whole body: ONE closed mass whose side profile is the traced character curve (nose, canopy,
    back, equipment spine, tail) and the belly, `inset` inside the trace so the silhouette's plates stand on it.
    Ten-sided sections (sidehull.Hull), widths from the FRONT and REAR views. `core`: the dark body under the
    plates, 0.16 m inside them, with the two laser sockets carved up into its chest."""
    if not core:
        return faceted(MS.solid("Torso.mass", *RF.HULL.cage(), OFF, mat, levels=0, flat=False))
    obj = faceted(MS.solid("Torso.core", *RF.HULL.cage(0.16, narrow=0.16), OFF, mat, levels=0, flat=False))
    y, x = RF.LASER["yh"], RF.LASER["x"]
    MS.carve(obj, [MS.drum(f"Laser{tag}.cut", (side * x, y, belly(y) + 0.1), (0, 0, 1), 0.5, 0.5, OFF) for tag, side in (("L", -1), ("R", 1))], flat=False)
    return obj


def belly(yh):
    return RF.HULL.chines(yh)[0]


def hull_plates():
    """SIDE, FRONT and hero views, image 43, RECESSED COCKPIT inset: the hull's armour and glazing, every plate a
    free cage on the mass's surface (raptor_form.hull_plates, plate_cage), lapped like scales. Returns the objects."""
    out = []
    for spec in RF.hull_plates():
        for tag, side in ((("R", 1), ("L", -1)) if spec["sided"] else (("", 1),)):
            verts, faces, creases, pins, inside = RF.plate_cage(spec, side)
            out.append(cage(f"Torso.{spec['name']}{tag}", verts, faces, OFF, inside, creases=creases, mirror=spec["mirror"], mat=spec["mat"], thickness=spec["thick"], rim=0, corners=pins))
    return out


def hull(name):
    return name.startswith(("Torso.",))


# --- free cages (ruling minimal-cages-learned-from-operator) ---------------------------------------------------------

def _edges(faces):
    out = {}
    for f in faces:
        for a, b in zip(f, f[1:] + f[:1]):
            out[frozenset((a, b))] = out.get(frozenset((a, b)), 0) + 1
    return out


def _built(verts, faces, mirror):
    """The cage as built: (faces, seam flags) after the mirror about x = 0, vertices on the seam shared."""
    if not mirror:
        return [list(f) for f in faces]
    reach = max(max(abs(c) for c in v) for v in verts)
    twin, k = {}, len(verts)
    for i, v in enumerate(verts):
        if abs(v[0]) <= 0.005 * reach:
            twin[i] = i
        else:
            twin[i] = k
            k += 1
    return [list(f) for f in faces] + [[twin[i] for i in reversed(f)] for f in faces]


def poles_of(verts, faces, mirror):
    """The authored vertices of irregular valence on the cage as built: not 4 off the boundary, not 2 or 3 on it."""
    edges = _edges(_built(verts, faces, mirror))
    val, rim = {}, set()
    for e, n in edges.items():
        for v in e:
            val[v] = val.get(v, 0) + 1
            if n == 1:
                rim.add(v)
    return sorted(v for v in range(len(verts)) if (val[v] not in (2, 3) if v in rim else val[v] != 4))


def cage(name, verts, faces, frame, inside, creases=(), mirror=False, mat=P, thickness=0.07, levels=2, corners=(), rim=0):
    """A sculpted plate as a FREE cage (brokkr_kitbash.shell, docs/kitbash.md "A free cage"): the fewest vertices
    that hold the form, creases only where it breaks. `verts` and `faces` in the plate's own frame; each face is
    wound to look away from `inside` (a point under the plate); the poles are counted here and declared, as the
    action's gate demands. `frame` stands it in the world. Records what the ruling asks for in CAGES."""
    c = Vector(inside)
    wound = []
    for f in faces:
        p = [Vector(verts[i]) for i in f]
        n = sum(((p[i] - p[0]).cross(p[i + 1] - p[0]) for i in range(1, len(p) - 1)), Vector())
        mid = sum(p, Vector()) / len(p)
        wound.append(list(f) if n.dot(mid - c) > 0 else list(reversed(f)))
    poles = poles_of(verts, wound, mirror)
    sheet = {"verts": [list(map(float, v)) for v in verts], "faces": wound, "creases": [list(cr) for cr in creases], "poles": poles, "mirror": mirror, "rim": rim, "corners": [list(k) for k in corners]}
    result = bpy.ops.brokkr_kitbash.shell(object_name=name, sheet=json.dumps(sheet), thickness=thickness, offset=-1.0, levels=levels, bevel=0.0, count_folds=True)
    if "FINISHED" not in result:
        raise SystemExit(f"cage {name}: {result}")
    rep = json.loads(getattr(bpy.context.window_manager, M.KB.RESULT))
    obj = bpy.data.objects[name]
    obj.matrix_world = Matrix(frame)
    M.assign(obj, mat)
    edges = len(_edges(_built(verts, wound, mirror)))
    creased = rep.get("creases", len(creases) * (2 if mirror else 1))
    CAGES[name] = {"authored": len(verts), "verts": rep.get("cageVerts"), "faces": rep.get("cageFaces"), "triangles": rep.get("triangles"), "edges": edges, "creased": creased,
                   "share": round(creased / edges, 3), "poles": rep.get("poles"), "folded": rep.get("folded")}
    print(f"CAGE {name}: {CAGES[name]}", flush=True)
    return obj


def link_frame(a, b):
    """A frame on a limb's link from joint a to joint b: z along it, y its front, x across (the sign does not
    matter to a mirrored cage)."""
    a, b = Vector(a), Vector(b)
    z = (b - a).normalized()
    x = Vector((-1.0, 0.0, 0.0))
    y = z.cross(x).normalized()
    m = Matrix((y.cross(z), y, z)).transposed().to_4x4()
    m.translation = a
    return m


def thigh_guard(tag, hip, knee):
    """Hero view, image 43 (the slab that carries the stencil) and LEG DETAIL inset: the big shield over the upper
    leg, from over the hip's bearing down the thigh's front to a point below the knee. One free cage, mirrored about
    the leg's own plane: a flat crown strip and a flank each side, creased down the shoulder line between them to
    its tip; its foot closes onto a point with two triangles a side (the one pole). Outline uncreased, its two
    top corners pinned. It stands outside the hip's bearing, which shows over its top edge."""
    L = (Vector(knee) - Vector(hip)).length
    v = [(0, 0.8, -0.34), (0.6, 0.78, -0.3), (0.8, -0.3, -0.12),
         (0, 0.98, 0.3), (0.64, 0.95, 0.32), (0.82, -0.2, 0.4),
         (0, 0.94, 0.74 * L), (0.56, 0.9, 0.74 * L), (0.72, -0.04, 0.68 * L),
         (0, 0.72, L + 0.5)]
    f = [(0, 1, 4, 3), (1, 2, 5, 4), (3, 4, 7, 6), (4, 5, 8, 7), (6, 7, 9), (7, 8, 9)]
    return cage(f"ThighGuard{tag}", v, f, link_frame(hip, knee), (0, -0.2, 0.4 * L), creases=[(1, 4, 1.0), (4, 7, 1.0), (7, 9, 1.0)], mirror=True, thickness=0.07, rim=0, corners=[(2, 1.0)])


def pauldron(tag, side):
    """Hero view (the plate over the arm) and image 43 (the boxed plate round the shoulder's bearing): two real
    plates lapped over the shoulder pin, hard against the hull's flank. The upper is a free cage of nine vertices,
    creased once along its waist: its top leans in under the hull's Shoulder plate, its skirt hangs square over
    the arm, the front lower corner cut back. The lower lame is six vertices, uncreased, tucked under the skirt."""
    sx, sy, sz = RF.SHOULDER
    frame = T((side * (sx + 0.24), sy, sz))
    up = [(-0.18, -0.6, 0.46), (-0.18, 0.0, 0.5), (-0.18, 0.62, 0.42),
          (0.1, -0.7, 0.16), (0.12, 0.0, 0.18), (0.1, 0.76, 0.12),
          (0.1, -0.6, -0.44), (0.12, 0.0, -0.5), (0.1, 0.5, -0.36)]
    lo = [(0.02, -0.5, -0.3), (0.04, 0.0, -0.36), (0.02, 0.42, -0.24), (0.0, -0.4, -0.86), (0.02, 0.0, -0.92), (0.0, 0.3, -0.74)]
    quads = lambda nr, nc: [(r * nc + k, r * nc + k + 1, (r + 1) * nc + k + 1, (r + 1) * nc + k) for r in range(nr - 1) for k in range(nc - 1)]      # noqa: E731
    a = cage(f"Pauldron{tag}", [(side * x, y, z) for x, y, z in up], quads(3, 3), frame, (-side * 1.0, 0, 0), creases=[(3, 4, 1.0), (4, 5, 1.0)], thickness=0.09, rim=0, corners=[(k, 1.0) for k in (0, 2, 6, 8)])
    b = cage(f"PauldronLame{tag}", [(side * x, y, z) for x, y, z in lo], quads(2, 3), frame, (-side * 1.0, 0, -0.5), thickness=0.07, rim=0, corners=[(k, 1.0) for k in (0, 2, 3, 5)])
    return [a, b]


# --- limbs -----------------------------------------------------------------------------------------------------------

def chord(spine, side):
    a, b = Vector(spine[0]), Vector(spine[-1])
    z = (b - a).normalized()
    x = Vector((1.0, 0.0, 0.0))
    x = (x - z * x.dot(z)).normalized()
    return a, x * side, x.cross(z), z, (b - a).length


def quadrant(frame, face, along=(None, None), centre=(0.0, 0.0), gap=0.03):
    """Half-spaces keeping one quadrant of a limb about its chord: face "front", "out", "rear" or "in"; `along` is
    the kept span as shares of the chord (kestrel_body.quadrant)."""
    a, out, front, z, length = frame
    u, v = {"front": (front, out), "out": (out, front), "rear": (-front, out), "in": (-out, front)}[face]
    c = a + out * centre[0] + front * centre[1]
    keep = []
    for n in (u + v, u - v):
        keep.append((tuple(-n), -(n.dot(c) + gap * 1.414)))
    lo, hi = along
    if lo is not None:
        keep.append((tuple(-z), -(z.dot(a) + lo * length)))
    if hi is not None:
        keep.append((tuple(z), z.dot(a) + hi * length))
    return keep


NAMES = {"thigh": "Thigh", "shin": "Shin", "cannon": "Cannon"}
# name: [(plate, face, along, proud, wall, chamfer)]: fewer, bigger plates, each at its own depth. The thigh's front is
# the guard's (a free cage), so its mass keeps its outer and rear plates; the shin is the sculpted calf; the cannon a
# long front shield over bare hydraulics.
LIMB_PLATES = {"thigh": [("Outer", "out", (0.05, 0.95), 0.03, 0.11, 0.045), ("Rear", "rear", (0.1, 0.8), 0.0, 0.09, 0.035)],
               "shin": [("Calf", "rear", (0.0, 0.8), 0.07, 0.13, 0.05), ("Outer", "out", (0.08, 0.92), 0.03, 0.10, 0.04), ("Front", "front", (0.3, 0.95), 0.0, 0.09, 0.035)],
               "cannon": [("Front", "front", (0.0, 0.9), 0.05, 0.10, 0.04), ("Outer", "out", (0.1, 0.7), 0.0, 0.08, 0.03)]}


def leg_masses(mat=P):
    out = {}
    for side in ("L", "R"):
        for name, (spine, rows) in RF.leg_masses(side).items():
            out[f"{name}{side}"] = faceted(MS.solid(f"{NAMES[name]}{side}.mass", *SH.tube(spine, rows), I4, mat, levels=0, flat=False), 20.0)
    return out


def leg_plates(masses, side):
    """Hero view, LEG DETAIL inset: each link's mass split down its corners into long plates; the masses become
    the dark cores. {link name: objects}."""
    out, sx = {}, (1 if side == "R" else -1)
    for name, (spine, rows) in RF.leg_masses(side).items():
        mass = masses[f"{name}{side}"]
        frame = chord(spine, sx)
        made = plates(f"{NAMES[name]}{side}", mass, [(plate, quadrant(frame, face, along), proud, wall, chamfer, P) for plate, face, along, proud, wall, chamfer in LIMB_PLATES[name]], smooth=20.0)
        core = faceted(MS.solid(f"{NAMES[name]}{side}.core", *SH.tube(spine, [(t, hw - 0.1, f - 0.1, r - 0.1, p) for t, hw, f, r, p in rows]), I4, CORE, levels=0, flat=False), 20.0)
        bpy.data.objects.remove(mass, do_unlink=True)
        out[name] = made + [core]
    return out


def disc(g, at, side, r, x0, x1, segments=40):
    g.lathe(M.frame_at(Vector(at) + Vector((side * x0, 0, 0)), (side, 0, 0)), [(0, 0), (r, 0), (r, x1 - x0), (0, x1 - x0)], segments)


def bearing(name, at, side, r, half, cap=True):
    """LEG DETAIL inset (knee bearings): an exposed bearing on a joint's pin: a dark drum across the limb, on its
    outboard face a stepped steel race, a bolt circle and a khaki hub cap; a plain boss inboard."""
    b = M.Build(name, None, I4)
    d, m, k = b[CORE], b["machine"], b[P]
    at = Vector(at)
    cx = abs(at.x)
    c = (0, at.y, at.z)
    disc(d, c, side, r, cx - half, cx + half)
    disc(m, c, side, 0.86 * r, cx + half, cx + half + 0.06)
    disc(d, c, side, 0.66 * r, cx + half + 0.06, cx + half + 0.1)
    if cap:
        disc(k, c, side, 0.42 * r, cx + half + 0.1, cx + half + 0.17, segments=8)
    m.bolts(M.frame_at((side * (cx + half + 0.06), at.y, at.z), (side, 0, 0)), 0.76 * r, 12, 0.028)
    disc(m, c, side, 0.6 * r, cx - half - 0.06, cx - half)
    return b.done(bevel=0.02)


def actuators(tag, side, hip, knee):
    """The design prompt's massive upper-leg actuators (the sheet's hero view shows their cans behind the thigh's
    shield): two fat cylinders down the thigh's rear, each a barrel, a gland and a bright rod to a clevis by the
    knee, and a manifold block across their heads."""
    hip, knee = Vector(hip), Vector(knee)
    z = (knee - hip).normalized()
    front = Vector((1, 0, 0)).cross(z) * -1
    b = M.Build(f"Actuators{tag}", None, I4)
    d, m, s = b[CORE], b["machine"], b["steel"]
    L = (knee - hip).length
    for dx in (-0.26, 0.26):
        a = hip + Vector((dx, 0, 0)) - front * 0.66 + z * 0.02
        f = M.frame_at(a, z, (1, 0, 0))
        d.lathe(f, [(0, 0), (0.22, 0), (0.22, 0.5 * L), (0.245, 0.5 * L), (0.245, 0.56 * L), (0.15, 0.58 * L), (0, 0.58 * L)], 28)
        s.lathe(f @ T((0, 0, 0.58 * L)), [(0, 0), (0.1, 0), (0.1, 0.3 * L), (0, 0.3 * L)], 20)
        m.lathe(f @ T((0, 0, 0.86 * L)), [(0, 0), (0.11, 0), (0.11, 0.1), (0, 0.1)], 16)
        m.bolts(f @ T((0, 0, 0.56 * L)), 0.15, 8, 0.02)
    d.box(M.frame_at(hip - front * 0.66 + z * 0.0, z, (1, 0, 0)), (0.62, 1.1, 0.3))
    d.box(M.frame_at(knee - front * 0.44 - z * 0.08, z, (1, 0, 0)), (0.36, 0.76, 0.24))
    return b.done(bevel=0.0)


def hydraulics(tag, hock, ankle):
    """LEG DETAIL inset (hydraulics): the cannon's bare struts, two bright rods in dark sleeves down its rear from
    the hock to the ankle."""
    hock, ankle = Vector(hock), Vector(ankle)
    z = (ankle - hock).normalized()
    front = Vector((1, 0, 0)).cross(z) * -1
    b = M.Build(f"Hydraulics{tag}", None, I4)
    L = (ankle - hock).length
    for dx in (-0.15, 0.15):
        f = M.frame_at(hock + Vector((dx, 0, 0)) - front * 0.34 + z * 0.18, z, (1, 0, 0))
        b[CORE].lathe(f, [(0, 0), (0.095, 0), (0.095, 0.42 * L), (0.115, 0.42 * L), (0.115, 0.47 * L), (0, 0.47 * L)], 20)
        b["steel"].lathe(f @ T((0, 0, 0.47 * L)), [(0, 0), (0.055, 0), (0.055, 0.34 * L), (0, 0.34 * L)], 16)
    return b.done(bevel=0.0)


def pelvis_block():
    """SIDE and REAR views, under the hull between the legs: the dark hip block the axle runs through, hung from
    the belly, and a khaki skid plate under it."""
    hy, hz = RF.HIP
    b = M.Build("PelvisBlock", None, I4)
    top = belly(RF.SHIFT + 0.2) + 0.25
    b[CORE].hull([(0.86, 1.0, top), (0.86, -0.9, top), (0.8, 0.8, hz - 0.56), (0.8, -0.66, hz - 0.56), (0.46, 0.54, hz - 0.86), (0.46, -0.44, hz - 0.86)], mirror=True)
    b[P].hull([(0.5, 0.96, hz + 0.3), (0.44, 0.9, hz - 0.5), (0.3, 0.66, hz - 0.84), (0.5, 0.86, hz + 0.3), (0.44, 0.8, hz - 0.5), (0.3, 0.56, hz - 0.8)], mirror=True)
    for side in (-1, 1):
        for j in range(4):
            disc(b["machine"], (0, hy, hz), side, 0.48, 0.9 + 0.09 * j, 0.94 + 0.09 * j)
    return b.done(bevel=0.025)


def legs(masses):
    """The digitigrade skeleton (digitigrade.build: axle, three links a leg, every joint a kit pivot with its
    record), dressed: the links' armour and cores, the guards, the bearings and the actuators are authored in the
    world at the SIDE pose and carried by their links, so they follow every pose; the feet are feet.raptor_claws,
    whose core is the ankle. The joints' limits span the three poses the sheet draws, with 15 degrees to spare.
    Returns (body, objects)."""
    import feet
    hy, hz = RF.HIP
    widths = [(0.64, 0.64), (0.54, 0.54), (0.44, 0.44)]
    body = DG.build({"hip": (RF.HIP_X, hy, hz), "links": [(length, w, d) for length, (w, d) in zip(RF.LINKS, widths)], "pin_r": 0.1, "axle": {"r": 0.36, "block": 1.1, "hub": 0.5},
                     "pose": RF.POSES["side"]})
    made = [body["pelvis"]]
    body["feet"] = {}
    for side in ("L", "R"):
        sx = 1 if side == "R" else -1
        links = body["legs"][side]["links"]
        hip, knee, hock, ank = (Vector((sx * RF.HIP_X, y, z)) for y, z in DG.chain(RF.HIP, RF.LINKS, RF.POSES["side"][side]))
        dressed = leg_plates(masses, side)
        dressed["thigh"] += [thigh_guard(side, hip, knee)] + bearing(f"HipBearing{side}", hip, sx, 0.62, 0.44) + actuators(side, sx, hip, knee)
        dressed["thigh"] += bearing(f"KneeBearing{side}", knee, sx, 0.5, 0.4)
        dressed["shin"] += bearing(f"HockBearing{side}", hock, sx, 0.4, 0.36, cap=False)
        dressed["cannon"] += hydraulics(side, hock, ank)
        for name, link in zip(("thigh", "shin", "cannon"), links):
            freeze(dressed[name])
            DG.carry(dressed[name], link)
            made += dressed[name] + [link]
        foot = feet.raptor_claws(f"Foot{side}", links[-1], "clevis", width=1.7, length=2.5, drop=RF.ANKLE_Z, pin_r=0.1)
        foot.level()
        foot.done()
        body["legs"][side]["foot"] = foot.core
        body["feet"][side] = foot
        made += foot.objects
    DG.limits(body, RF.POSES, "side")
    JOINTS["legs"] = DG.report(body["pelvis"])
    return body, made


def arms():
    """Hero view and image 43: compact arms hanging forward under the chest, part of the silhouette, no weapons
    (43's smaller arms are the guide): a second axle through the hull at the shoulders, an upper arm and a forearm
    on kit pins (shoulder, elbow, each with its record); two lapped pauldron plates (free cages) over each
    shoulder, a slab of armour on each forearm, and the joints library's three-fingered gripper, half closed."""
    import hands
    import jointlib as J
    sx, sy, sz = RF.SHOULDER
    axle = M.place("axle", "Shoulders", mat=CORE, span=2 * sx, r=0.18, block=0.4, hub=0.28, pin_r=0.05)
    axle.matrix_world = T((0, sy, sz))
    M.update()
    made = [axle]
    lu, lf = RF.ARM["links"]
    for side, s in (("L", -1), ("R", 1)):
        upper = M.place("link", f"Arm{side}.Upper", mat=CORE, length=lu, width=0.28, depth=0.28, pin_r=0.05)
        M.attach(upper, "tongue", axle, "hinge_l" if s < 0 else "hinge_r", 0.0)
        DG._aim(upper, RF.ARM["angles"][0])
        fore = M.place("link", f"Arm{side}.Fore", mat=CORE, length=lf, width=0.24, depth=0.24, pin_r=0.05)
        M.attach(fore, "tongue", upper, "clevis", 0.0)
        DG._aim(fore, RF.ARM["angles"][1])
        DG._record(upper, "shoulder", (-70.0, 60.0))
        DG._record(fore, "elbow", (-60.0, 60.0))
        b = M.Build(f"Forearm{side}", fore, None)                                    # in the forearm's frame: z along it, y its front (up, as it lies)
        b[P].hull([(0.18, 0.18, 0.1), (0.18, -0.14, 0.1), (0.2, 0.22, 0.5 * lf), (0.2, -0.18, 0.5 * lf), (0.15, 0.16, 0.94 * lf), (0.15, -0.12, 0.94 * lf), (0.11, 0.25, 0.18), (0.11, 0.28, 0.5 * lf), (0.09, 0.2, 0.9 * lf)], mirror=True)
        b[CORE].box(T((0, 0, 0.5 * lf)), (0.27, 0.27, 0.9 * lf))
        bu = M.Build(f"UpperArm{side}", upper, None)
        bu[P].hull([(0.19, 0.2, 0.2), (0.19, -0.16, 0.2), (0.17, 0.18, 0.86 * lu), (0.17, -0.14, 0.86 * lu), (0.1, 0.25, 0.3), (0.1, 0.23, 0.8 * lu)], mirror=True)
        dress = bu.done(bevel=0.02)
        dress += b.done(bevel=0.02)
        p = [Vector((s * sx, y, z)) for y, z in DG.chain((sy, sz), RF.ARM["links"], RF.ARM["angles"])]
        pd = pauldron(side, s)
        cap = bearing(f"ShoulderBearing{side}", p[0], s, 0.3, 0.16, cap=False)
        elb = bearing(f"ElbowBearing{side}", p[1], s, 0.2, 0.16, cap=False)
        along = (p[2] - p[1]).normalized()
        y = Vector((-s, 0.0, 0.0))
        m = Matrix((y.cross(-along), y, -along)).transposed().to_4x4()
        m.translation = p[2] + along * 0.08
        rig = J.Rig(f"Hand{side}", m @ Matrix.Scale(0.5, 4), 0.0, 100.0)
        hands.gripper(rig, 55.0)
        hand = rig.done()
        freeze(pd + dress)
        DG.carry(cap + elb, upper)
        DG.carry(hand, fore)
        made += [upper, fore] + pd + dress + cap + elb + hand          # the pauldrons are the hull's: they stay as the arm swings
    JOINTS["arms"] = DG.report(axle)
    return made


def mounted_at(name, fn, world, mount, size, **kw):
    """A library weapon stood so that its mount frame (`mount`, in the weapon's own metres at size M) lies on `world`."""
    import hardpoint as H
    k = Matrix.Scale(H.SIZES[size]["k"], 4)
    build = M.Build(name, None, Matrix(world) @ k @ Matrix(mount).inverted() @ k.inverted())
    fn(build, size=size, **kw)
    return build.done()


def lasers():
    """DUAL LASER EMITTERS inset, where the design prompt and image 43 put them: under the chest, each hanging in
    the open from its own socket. The socket is an eight-sided armoured collar let into the belly (the core is
    carved under it); in it the kit `trunnion`, the visible circular bearing, at the belly's surface; the emitter
    hangs from the bearing by a kit pivot whose roll is its traverse (record laser_traverse, 35 degrees either
    way): two joints, so they traverse independently, and are posed toed differently to show it. The emitter is
    weapons_energy.raptor_laser_emitter, class M."""
    import weapons_energy as WE
    made = []
    yh, x = RF.LASER["yh"], RF.LASER["x"]
    y, z = W(yh), belly(yh)
    for (side, s), toe in zip((("R", 1), ("L", -1)), RF.LASER["toe"]):
        b = M.Build(f"Laser{side}.Socket", None, I4)
        f = M.frame_at((s * x, y, z + 0.16), (0, 0, -1), (0, 1, 0))
        b[P].lathe(f, [(0.5, 0.0), (0.66, 0.0), (0.7, 0.2), (0.6, 0.3), (0.5, 0.3)], 8)
        b["machine"].bolts(f @ T((0, 0, 0.3)), 0.55, 8, 0.03)
        made += b.done(bevel=0.02)
        ring = M.place("trunnion", f"Laser{side}.Bearing", mat="machine", r=0.44, height=0.2, pin_r=0.05)
        ring.matrix_world = T((s * x, y, z - 0.12))
        M.update()
        yoke = M.place("lug", f"Laser{side}.Yoke", mat=CORE, pin_r=0.05, height=0.2, width=0.24)
        M.attach(yoke, "pivot", ring, "pivot", 0.0)
        DG._record(yoke, "laser_traverse", (-35.0, 35.0))
        gun = mounted_at(f"Laser{side}", WE.raptor_laser_emitter, T((s * x, y, z - 0.3)) @ Matrix.Rotation(math.radians(-toe), 4, "Z"), WE.ABOVE(-0.05, 0.7), "M")
        DG.carry(gun, yoke)
        made += [ring, yoke] + gun
        JOINTS[f"laser{side}"] = DG.report(ring)
    return made


def battery():
    """DORSAL MISSILE BATTERY inset, where the design prompt puts it: two low banks in tandem on the rear spine
    (weapons_missile.raptor_missile_bank, class S: individually armoured cells), the rear one a step higher so it
    fires over the front one."""
    import weapons_missile as WM
    made = []
    for i, bank in enumerate(RF.BANKS):
        z = RF.HULL.chines(bank["yh"])[3] + 0.16 + bank["lift"]
        h = bank["rows"] * 0.36
        frame = M.frame_at((0, W(bank["yh"]), z - 0.4), (0, 0, -1), (0, 1, 0))
        made += mounted_at(f"Bank{i}", WM.raptor_missile_bank, frame, WM.BELOW(-0.1, -0.5 * h - 0.4), "S", cols=bank["cols"], rows=bank["rows"], depth=2.0, elevation=8.0)
        if bank["lift"]:
            b = M.Build(f"Bank{i}.plinth", None, I4)
            b[CORE].box(T((0, W(bank["yh"]), z - 0.5 * bank["lift"] - 0.02)), (0.6, 0.7, bank["lift"] + 0.06))
            made += b.done()
    return made


def spine():
    """REAR EQUIPMENT SPINE inset (cooling systems, jump-jets), the SIDE and REAR views: on each flank of the raised
    spine a louvred cooling bank per segment; a fin pack on its back behind the battery; two jump-jet bells under
    it, canted back, and a third in its tail."""
    import hardpoint as H
    b = M.Build("Spine", None, OFF)                 # authored in the hull's coordinates
    d, m = b[CORE], b["machine"]
    for y, w in ((-0.1, 0.7), (-1.05, 0.6), (-1.9, 0.5)):
        zb, zl, zu, zt = RF.HULL.chines(y)
        hw = RF.HULL.section(y)[0]
        for side in (-1, 1):
            H.louvres(d, M.frame_at((side * (hw - 0.06), y, 0.5 * (zb + zl) + 0.02), (side, 0, 0), (0, 0, 1)), w, 0.8 * (zl - zb), 4, depth=0.06)
    y = -1.95
    H.heat_fins(d, M.frame_at((0, y, RF.HULL.chines(y)[3] + 0.12), (0, 0, 1), (1, 0, 0)), 0.5, 0.16, 7, 0.07)
    bell = [(0.0, 0.0), (0.16, 0.0), (0.16, 0.14), (0.12, 0.2), (0.2, 0.42), (0.26, 0.5), (0.23, 0.5), (0.17, 0.42), (0.08, 0.2), (0.0, 0.2)]
    for y in (-0.25, -1.15):
        for side in (-1, 1):
            m.lathe(M.frame_at((side * 0.3, y, belly(y) + 0.1), (0, -0.45, -1.0), (1, 0, 0)), bell, 28)
    tail = RF.SHEET.world(RF.BOOK["side"]["curve"][-1])
    m.lathe(M.frame_at((0, tail[0] + 0.3, tail[1] - 0.12), (0, -1, -0.1), (1, 0, 0)), [(r * 0.8, z * 0.8) for r, z in bell], 28)
    out = b.done(bevel=0.0)
    for side in (-1, 1):
        pts = [Vector((side * 0.5, W(y), RF.HULL.chines(y)[2] + 0.1)) for y in (0.3, -0.6, -1.6)]
        out.append(M.hose(f"Spine.pipe{side}", pts[0], pts[1] - pts[0], pts[2], pts[1] - pts[2], 0.045, sag=0.0, via=(pts[1],), mat=CORE))
    return out


def detail():
    """Hero view: the number 27 on each Cheek plate and a bolt row inside the rims of the big plates, by surface.py
    on the cages as built, before they are frozen. Each feature is tried on its own: one that fails is reported,
    not drawn. Returns (made, failed)."""
    import surface as S
    S.materials()
    made, failed = 0, []
    for plate, what in [(f"Torso.{n}{t}", w) for t in ("L", "R") for n, w in (("Cheek", "27"), ("Shoulder", "bolts"), ("RoofA", "bolts"), ("Flank", "bolts"))] + [("Torso.DeckA", "bolts"), ("Torso.Hood1", "bolts")]:
        try:
            skin = S.Skin(plate)
            if what == "27":
                at = sum((v.co for v in skin.bm.verts), Vector()) / len(skin.bm.verts)
                S.numeral(skin, S._frame(*skin.nearest(at), (0, 0, 1)), "27", 0.36, "marking_fresh")
            else:
                S.bolt_row(skin, S.along(skin, ("rim", 0), spacing=0.3, offset=0.07, margin=0.1), r=0.018)
            skin.prune()
            skin.commit()
            made += 1
        except BaseException as error:
            failed.append(f"{plate} {what}: {type(error).__name__} {str(error)[:120]}")
    print(f"DETAIL: {made} features made, {len(failed)} failed" + "".join("\n  DETAIL FAILED " + f for f in failed), flush=True)
    return made, failed


# What raptor.py photographs for the components sheet: {crop of concepts.json "components": (target, span, azimuth, elevation)}
COMPONENTS = {"cockpit": ((0.6, W(4.4), 5.3), 3.4, -60.0, 14.0), "lasers": ((0.0, W(3.4), 3.7), 2.6, -20.0, -12.0), "battery": ((0.0, W(-0.7), 6.6), 3.6, -40.0, 12.0),
              "spine": ((0.0, W(-1.3), 5.9), 3.8, -150.0, 6.0), "leg": ((-1.6, 0.2, 3.2), 3.6, 62.0, 2.0), "foot": ((-1.6, 0.4, 0.5), 3.4, 40.0, 10.0), "arm": ((1.6, W(3.1), 4.5), 2.4, -70.0, 4.0)}


def full(masses):
    """Everything past the hull's plates. Each finished part is frozen before the next is built. Returns the legs' body."""
    def done(objects):
        freeze(objects)
        return objects
    done(pelvis_block())
    body, _ = legs(masses)
    arms()
    done(lasers())
    done(battery())
    done(spine())
    return body
