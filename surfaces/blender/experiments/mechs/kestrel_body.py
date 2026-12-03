"""KESTREL's parts (concept sheet images/29.webp), built mass first (massing.py) from the numbers in kestrel_form.py.
One function a part; each returns its objects. Metres at the sheet's 9.8 m; the torso's frame is the world's.

Order of the build, which kestrel.py follows and can stop after any step of (KESTREL_STAGE):
  volume   torso_mass, and the limbs' masses: the solids alone, read as weight against the side, front, rear and
           hero views. The torso is ONE closed, smooth mass whose side profile is the traced curve.
  recess   torso_wells: the sensor slot under the bill, the shoulders' bores, the dorsal trough, the pods' mouths
  plates   torso_plates: the mass's surface split in the curve's coordinates (kestrel_form.torso_plates)
  full     the neck, the pelvis, the legs and arms on their curved spines, the joints and weapons from the
           libraries, the detail pass
"""
import math

import bpy
from mathutils import Matrix, Vector

import kestrel_form as KF
import massing as MS
import mechlib as M

T = Matrix.Translation
I4 = Matrix.Identity(4)
CORE = "gunmetal"
P = "khaki"
_CURTAINS = {}


def curtains(lines, world=I4):
    """[(massing.Curtain, pixel)] for a plate's seams ([(line in the sheet's pixels, a pixel on the kept side)]):
    the side camera's sight curtains, so each edge is drawn on its line in the side view exactly."""
    out, cam = [], KF.side_camera()
    for line, ref in lines:
        key = (tuple(map(tuple, line)), tuple(round(v, 6) for row in world for v in row))
        if key not in _CURTAINS:
            _CURTAINS[key] = MS.Curtain(cam, line, world, n=max(3, min(28, len(line))), extend=1.5)
        out.append((_CURTAINS[key], ref))
    return out


def plates(prefix, mass, specs, cutters=None, smooth=14.0):
    """massing.plate for each spec. `cutters` is {plate's name: [cutter objects]}: a plate is cut only by the wells
    that are its own (an exact Boolean on a plate it does not touch can lose the plate). The wall is a plain
    offset, not an even one: on a creased mass an even offset throws spikes from the creases' corners."""
    out = []
    for name, keep, proud, wall, chamfer, lines in specs:
        obj = MS.plate(f"{prefix}.{name}", mass, keep, proud, wall, cutters=(cutters or {}).get(name, ()), bevel=chamfer, curtains=curtains(lines, mass.matrix_world), flat=False)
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
            except RuntimeError as error:
                print(f"FREEZE {o.name}: {str(error).strip()[:160]}", flush=True)
    return n


def faceted(obj, angle=14.0):
    """Shade a mass by angle: smooth along its curve, creased at its chines."""
    M.shade(obj, angle)
    return obj


def torso_mass(mat=P):
    """SIDE view, the whole upper body: ONE closed, smooth mass whose side profile is the traced character curve
    (beak, forehead, back, tail), the rear block's face and the belly, `inset` inside the trace so that the
    silhouette's plates stand on it. Its sections are ten-sided (deck, shoulder, wall, bilge, keel), so its
    corners are chines that run its length and follow the curve. Widths from the FRONT and REAR views. Returns
    the mass (uncarved)."""
    return faceted(MS.solid("Torso.mass", *KF.torso(), I4, mat, levels=0, flat=False))


WELLS = {"Nose": ("sensor",), "BillR": ("sensor",), "BillL": ("sensor",), "CowlR": ("mouthR", "port"), "CowlL": ("mouthL", "port"), "ShoulderR": ("shoulderR",), "ShoulderL": ("shoulderL",),
         "TempleR": ("shoulderR",), "TempleL": ("shoulderL",)}


def torso_plates(skin, wells):
    """SIDE view (seams), FRONT view (the centre strip), COCKPIT / SENSOR ARRAY and REAR COOLING UNITS insets:
    the mass's surface split in the curve's own coordinates. Each plate edge follows the curve or crosses it
    square. `wells`: torso_wells(); each plate is cut by its own (WELLS)."""
    return plates("Torso", skin, KF.torso_plates(), {name: [wells[k] for k in keys] for name, keys in WELLS.items()})


def hull(name):
    """Whether an object is the hull's (it nods on the neck in the hero view's pose)."""
    return name.startswith(("Torso.", "Sensor", "Trough"))


def arms(name):
    """Whether an object is an arm's (it turns with the torso on the waist ring, and does not nod)."""
    return name.startswith(("Shoulder", "UpperArm", "Elbow", "Forearm", "Hand", "WeaponArm"))


NAMES = {"thigh": "Thigh", "shin": "Shin", "upper": "UpperArm", "fore": "Forearm"}


def limb_masses(mat=P):
    """SIDE and hero views: the limbs as closed masses on curved spines (kestrel_form.leg, .arm): a thigh bowed
    forward, a shin bowed back with its calf standing up past the knee, an upper arm, the left forearm.
    {"thighR": object, ...}"""
    out = {}
    for side in (-1, 1):
        tag = "L" if side < 0 else "R"
        for name, (spine, rows) in {**KF.leg(side), **KF.arm(side)}.items():
            out[f"{name}{tag}"] = faceted(MS.solid(f"{NAMES[name]}{tag}.mass", *KF.tube(spine, rows), I4, mat, levels=0, flat=False), 20.0)
    return out


def chord(spine, side):
    """A limb's chord frame as (origin, out, front, along, length): `out` is the mech's outboard there."""
    a, b = Vector(spine[0]), Vector(spine[-1])
    z = (b - a).normalized()
    x = Vector((1.0, 0.0, 0.0))
    x = (x - z * x.dot(z)).normalized()
    return a, x * side, x.cross(z), z, (b - a).length


def quadrant(frame, face, along=(None, None), centre=(0.0, 0.0), gap=0.03):
    """Half-spaces keeping one quadrant of a limb about its chord: face "front", "out", "rear" or "in"; `along`
    is the kept span as shares of the chord; `centre` moves the chord (out, front), for a bowed limb. The seams
    between quadrants run the limb's length down its corners."""
    a, out, front, z, length = frame
    u, v = {"front": (front, out), "out": (out, front), "rear": (-front, out), "in": (-out, front)}[face]
    c = a + out * centre[0] + front * centre[1]
    keep = []
    for n in (u + v, u - v):            # kept where (u +- v).(p - c) >= gap, as n.p <= d
        keep.append((tuple(-n), -(n.dot(c) + gap * 1.414)))
    lo, hi = along
    if lo is not None:
        keep.append((tuple(-z), -(z.dot(a) + lo * length)))
    if hi is not None:
        keep.append((tuple(z), z.dot(a) + hi * length))
    return keep


# name: [(plate, face, along, proud, wall, chamfer)], and the chord's shift (out, front) for the bow
LIMB_PLATES = {"thigh": ([("FrontUp", "front", (0.08, 0.50), 0.09, 0.13, 0.05), ("FrontLow", "front", (0.53, 0.97), 0.05, 0.11, 0.045), ("OuterUp", "out", (0.02, 0.40), 0.06, 0.11, 0.045),
                          ("OuterLow", "out", (0.43, 0.90), 0.02, 0.09, 0.04), ("Rear", "rear", (0.22, 0.85), 0.0, 0.08, 0.03)], (0.05, 0.14)),
               "shin": ([("FrontUp", "front", (0.14, 0.52), 0.09, 0.13, 0.05), ("FrontLow", "front", (0.55, 0.985), 0.05, 0.11, 0.045), ("Outer", "out", (0.0, 0.72), 0.03, 0.10, 0.04),
                         ("Calf", "rear", (0.0, 0.50), 0.06, 0.12, 0.05), ("Heel", "rear", (0.56, 0.92), 0.0, 0.08, 0.03)], (0.06, -0.10)),
               "upper": ([("Outer", "out", (0.05, 0.9), 0.05, 0.10, 0.04), ("Front", "front", (0.12, 0.8), 0.02, 0.08, 0.03), ("Rear", "rear", (0.12, 0.8), 0.02, 0.08, 0.03)], (0.03, -0.04)),
               "fore": ([("Outer", "out", (0.04, 0.85), 0.05, 0.10, 0.04), ("Front", "front", (0.1, 0.9), 0.03, 0.08, 0.03), ("Rear", "rear", (0.0, 0.7), 0.02, 0.08, 0.03)], (0.0, 0.05))}


def limb_plates(masses):
    """Hero and SIDE views: each limb's mass split down its corners into long plates that run its curve: the
    thigh's and the shin's front plates are the leg's S. The masses become the dark cores."""
    out = []
    for side in (-1, 1):
        tag = "L" if side < 0 else "R"
        for name, (spine, rows) in {**KF.leg(side), **KF.arm(side)}.items():
            mass = masses[f"{name}{tag}"]
            specs, centre = LIMB_PLATES[name]
            frame = chord(spine, side)
            out += plates(f"{NAMES[name]}{tag}", mass, [(plate, quadrant(frame, face, along, centre), proud, wall, chamfer, []) for plate, face, along, proud, wall, chamfer in specs], smooth=20.0)
            core = faceted(MS.solid(f"{NAMES[name]}{tag}.core", *KF.tube(spine, [(t, hw - 0.09, f - 0.09, r - 0.09, p) for t, hw, f, r, p in rows]), I4, CORE, levels=0, flat=False), 20.0)
            bpy.data.objects.remove(mass, do_unlink=True)
            out.append(core)
    return out


def on_curve(s, d=0.0, x=0.0):
    """kestrel_form.CURVE.frame as a Matrix: x the world's, y along the curve toward the beak, z out of the hull."""
    return Matrix(KF.CURVE.frame(s, d, x))


def torso_wells():
    """COCKPIT / SENSOR ARRAY and REAR COOLING UNITS insets, the SIDE and REAR views: the wells, as cutters.
    sensor: the slot in the forehead under the fins' tips; shoulder: the bore each drum comes out of; trough: the
    back between the pods' cowls, open to the core (the rear view's dark spine); mouth: each pod's rear end;
    port: the two long openings in each cowl's flank (the side view)."""
    sx, sy, sz = KF.JOINTS["shoulder_r"]
    out = {"sensor": MS.slab("Sensor.cut", (0, 0, 0), SENSOR["size"], on_curve(SENSOR["s"], SENSOR["size"][2] / 2 - 0.12)),
           "trough": MS.slab("Trough.cut", (0, 0, 0), (2 * KF.RIDGE - 0.1, 1.9, 0.8), on_curve(5.35, 0.1))}
    for side in (-1, 1):
        tag = "L" if side < 0 else "R"
        out[f"shoulder{tag}"] = MS.drum(f"Shoulder{tag}.cut", (side * 1.35, sy, sz), (1, 0, 0), 0.6, 1.2, I4)
        out[f"mouth{tag}"] = MS.slab(f"Mouth{tag}.cut", (0, 0, 0), (0.46, 0.9, 0.24), on_curve(5.95, 0.2, side * 0.93))
    out["port"] = MS.slab("Port.cut", (0, 0, 0), (3.6, 0.5, 0.15), on_curve(5.1, 0.2))
    return out


SENSOR = {"s": 1.62, "size": (0.84, 0.42, 0.7)}       # the sensor slot: where along the curve, and (across, along, deep)


def mounted(name, fn, to, **kw):
    """A library weapon at a frame in the world (hardpoint.begin scales the Build's own frame)."""
    build = M.Build(name, None, to)
    fn(build, **kw)
    return build.done()


def disc(g, at, side, r, x0, x1, segments=40, steps=()):
    """A lathe about the world's x at a point: a drum from x0 to x1 (outboard-positive), with (r, x0, x1) steps."""
    for rr, a, b in ((r, x0, x1), *steps):
        g.lathe(M.frame_at(Vector(at) + Vector((side * a, 0, 0)), (side, 0, 0)), [(0, 0), (rr, 0), (rr, b - a), (0, b - a)], segments)


def sensor():
    """COCKPIT / SENSOR ARRAY inset: the weapons library's kestrel_sensor_array (three lenses in a row, a short
    brow) in the slot in the forehead, looking out square to the curve."""
    turn = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    import weapons_sensor
    return mounted("Sensor", weapons_sensor.kestrel_sensor_array, on_curve(SENSOR["s"], 0.72) @ turn, size="S", cols=3, rows=1, brow=0.12)


def cooling():
    """REAR COOLING UNITS inset, the REAR and SIDE views: in each pod's mouth a bank of vertical slats before a dark
    core; down the open back between the cowls the spine's stepped blocks and two pipes, following the curve."""
    b = M.Build("Trough", None, I4)
    d, m = b[CORE], b["machine"]
    for side in (-1, 1):
        at = on_curve(5.72, 0.2, side * 0.93)
        d.box(at @ T((0, 0.1, 0)), (0.4, 0.3, 0.2))
        for i in range(6):
            m.box(at @ T(((i - 2.5) * 0.065, -0.1, 0)), (0.018, 0.3, 0.2))
    for i, s in enumerate((4.62, 4.84, 5.06, 5.28, 5.5, 5.72)):
        d.prism(on_curve(s, 0.52), M.rect(0.62 - 0.05 * (i % 2), 0.17, 0.03), 0.16 + 0.05 * (i % 2), 0.02)
        m.box(on_curve(s, 0.34) @ T((0, 0, 0)), (0.3, 0.05, 0.05))
    out = b.done()
    c = KF.CURVE
    for side in (-1, 1):
        pts = [Vector((side * 0.36, *c.at(s, 0.3))) for s in (4.6, 5.2, 5.8)]
        out.append(M.hose(f"Trough.pipe{side}", pts[0], pts[1] - pts[0], pts[2], pts[1] - pts[2], 0.05, sag=0.0, via=(pts[1],), mat=CORE))
    return out


def rails():
    """SIDE view, behind the shoulder: two long round-ended bars along each flank between the pod and the rear
    block, lying along the curve. Masses on spines taken from the curve at two depths."""
    out, c = [], KF.CURVE
    for side in (-1, 1):
        tag = "L" if side < 0 else "R"
        for j, (d, s0, s1, x) in enumerate(((0.66, 4.22, 5.5, 1.36), (1.0, 4.3, 5.45, 1.34))):
            ss = [s0 + (s1 - s0) * i / 9 for i in range(10)]
            spine = [(side * (x - 0.1 * max(0.0, s - 4.9)), *c.at(s, d)) for s in ss]
            out.append(MS.solid(f"Torso.Rail{tag}{j}", *KF.tube(spine, [(0, 0.13, 0.11, 0.11, 2.4), (0.08, 0.2, 0.15, 0.15, 2.6), (0.92, 0.2, 0.15, 0.15, 2.6), (1, 0.13, 0.11, 0.11, 2.4)], n=14), I4, P, levels=0, flat=False))
    return out


def neck():
    """SIDE and REAR views, under the hull: the dark abdomen, a leaning column of stepped rings from the waist ring
    up into the belly, a hose pair each side; the waist ring itself."""
    waist = Vector(KF.JOINTS["waist"])
    top = Vector((0.0, 0.42, 7.72))
    b = M.Build("Neck", None, I4)
    d, m = b[CORE], b["machine"]
    d.lathe(T(waist - Vector((0, 0, 0.16))), [(0, 0), (0.52, 0), (0.52, 0.1), (0.44, 0.16), (0, 0.16)], 40)
    m.bolts(T(waist - Vector((0, 0, 0.05))), 0.47, 14, 0.03)
    axis = (top - waist).normalized()
    n = 5
    for i in range(n):
        t = i / n
        at = waist.lerp(top, t)
        w = 0.9 - 0.06 * i
        d.prism(M.frame_at(at, axis, (0, 1, 0)), M.rect(w, w * 0.9, 0.18), (top - waist).length / n * (0.62 if i % 2 else 0.98), 0.04)
    out = b.done()
    for side in (-1, 1):
        for j in range(2):
            out.append(M.hose(f"Neck.hose{side}{j}", waist + Vector((side * (0.3 + 0.16 * j), -0.42, 0.0)), (0, -0.4, 1), top + Vector((side * (0.36 + 0.2 * j), -0.5, -0.1)), (0, -0.2, -1), 0.06, sag=0.0, mat=CORE))
    return out


def pelvis():
    """FRONT and REAR views, the hero view's pelvis: a narrow faceted block between the hips whose front plate
    comes down to a point; a ribbed drum each side out to the thigh, a khaki saddle plate over each drum."""
    hip = Vector(KF.JOINTS["hip_r"])
    b = M.Build("Pelvis", None, I4)
    k, d, m = b[P], b[CORE], b["machine"]
    d.hull([(0.58, 0.5, 6.62), (0.58, -0.5, 6.62), (0.5, 0.52, 5.75), (0.5, -0.5, 5.75), (0.26, 0.4, 5.3), (0.26, -0.36, 5.3)], mirror=True)
    k.hull([(0.34, 0.56, 6.6), (0.32, 0.72, 6.25), (0.22, 0.7, 5.7), (0.07, 0.6, 5.12), (0.34, 0.5, 6.6), (0.3, 0.56, 6.2), (0.2, 0.54, 5.72), (0.07, 0.48, 5.2)], mirror=True)          # the front plate, to a point
    k.hull([(0.46, -0.56, 6.6), (0.4, -0.68, 6.2), (0.2, -0.6, 5.5), (0.46, -0.5, 6.6), (0.4, -0.56, 6.2), (0.2, -0.5, 5.55)], mirror=True)                                                   # the rear plate
    for side in (-1, 1):
        disc(d, (0, hip.y, hip.z), side, 0.36, 0.5, hip.x - 0.02)
        for j in range(5):
            disc(m, (0, hip.y, hip.z), side, 0.39, 0.56 + 0.075 * j, 0.6 + 0.075 * j)
        k.hull([(side * x, y, z) for x, y, z in ((0.52, 0.42, 6.66), (0.98, 0.36, 6.62), (0.52, -0.42, 6.66), (0.98, -0.36, 6.62), (0.52, 0.5, 6.5), (0.98, 0.46, 6.44), (0.52, -0.5, 6.5), (0.98, -0.46, 6.44),
                                                 (0.52, 0.42, 6.74), (0.9, 0.3, 6.72), (0.52, -0.42, 6.74), (0.9, -0.3, 6.72))])
    return b.done(bevel=0.025)


def leg_joints(side):
    """SIDE view and KNEE ASSEMBLY inset: the hip's and the knee's discs, each a drum across the limb closed
    outboard by a stepped khaki cap with a bolt circle, the big round joints the side view strings the leg on."""
    tag = "r" if side > 0 else "l"
    hip, knee = Vector(KF.JOINTS["hip_" + tag]), Vector(KF.JOINTS["knee_" + tag])
    b = M.Build(f"LegJoints{tag.upper()}", None, I4)
    k, d, m = b[P], b[CORE], b["machine"]
    for at, r, x0, x1 in ((hip, 0.5, 0.1, 0.5), (knee, 0.38, -0.26, 0.36)):
        cx = at.x * side
        disc(d, (0, at.y, at.z), side, r, cx + x0, cx + x1)
        disc(k, (0, at.y, at.z), side, r - 0.05, cx + x1, cx + x1 + 0.07, segments=8)
        disc(k, (0, at.y, at.z), side, r * 0.45, cx + x1 + 0.07, cx + x1 + 0.12, segments=8)
        m.bolts(M.frame_at((side * (cx + x1 + 0.07), at.y, at.z), (side, 0, 0)), r - 0.14, 8, 0.03)
    return b.done(bevel=0.02)


def ankle(side, toe_out=8.0):
    """FOOT (REAR) inset: the joints library's yoke_ankle (the shin's strut in a yoke outside a wide ankle drum, a
    ram to the heel's horn) at the ankle, toed out. Returns (objects, the foot's frame: origin under the ankle on
    the ground, y down the middle toe)."""
    import jointlib as J
    import joints
    tag = "R" if side > 0 else "L"
    at = Vector(KF.JOINTS["ankle_" + tag.lower()])
    turn = Matrix.Rotation(math.radians(-side * toe_out), 4, "Z")
    rig = J.Rig(f"Ankle{tag}", T(at) @ turn @ Matrix.Scale(1.45, 4), -25.0, 25.0)
    joints.yoke_ankle(rig, 0.0)
    return rig.done(), T((at.x, at.y, 0.0)) @ turn


def foot(frame, side, drop):
    """FOOT (FRONT) and FOOT (REAR) insets, the SIDE view: a long trident. Three toes forward, each a low wedge of
    two stepped plates over a dark sole, the middle one longest; a heel spur behind; a khaki block over the instep.
    `drop` is the ankle's height: the instep comes up to the yoke."""
    tag = "R" if side > 0 else "L"
    b = M.Build(f"Foot{tag}", None, frame)
    k, d = b[P], b[CORE]
    for a, length, w in ((-22.0, 1.55, 0.36), (0.0, 1.95, 0.42), (22.0, 1.55, 0.36)):
        r = Matrix.Rotation(math.radians(a), 4, "Z") @ T((0, 0.25, 0))
        h = 0.5
        d.hull([r @ Vector(q) for q in ((-w / 2, 0, 0), (w / 2, 0, 0), (-w / 2, 0, h), (w / 2, 0, h), (-w * 0.3, length, 0), (w * 0.3, length, 0), (-w * 0.26, length - 0.08, 0.12), (w * 0.26, length - 0.08, 0.12))])
        k.hull([r @ Vector(q) for q in ((-w * 0.56, 0.02, 0.2), (w * 0.56, 0.02, 0.2), (-w * 0.5, 0.0, h + 0.08), (w * 0.5, 0.0, h + 0.08), (-w * 0.5, 0.55 * length, 0.12), (w * 0.5, 0.55 * length, 0.12),
                                                (-w * 0.44, 0.55 * length, 0.37), (w * 0.44, 0.55 * length, 0.37))])
        k.hull([r @ Vector(q) for q in ((-w * 0.42, 0.52 * length, 0.08), (w * 0.42, 0.52 * length, 0.08), (-w * 0.4, 0.5 * length, 0.3), (w * 0.4, 0.5 * length, 0.3), (-w * 0.3, length + 0.03, 0.05), (w * 0.3, length + 0.03, 0.05),
                                                (-w * 0.26, length - 0.06, 0.17), (w * 0.26, length - 0.06, 0.17))])
    d.hull([(-0.2, -0.2, 0), (0.2, -0.2, 0), (-0.2, -0.2, 0.42), (0.2, -0.2, 0.42), (-0.12, -1.25, 0), (0.12, -1.25, 0), (-0.1, -1.2, 0.14), (0.1, -1.2, 0.14)])
    k.hull([(-0.24, -0.22, 0.14), (0.24, -0.22, 0.14), (-0.22, -0.2, 0.48), (0.22, -0.2, 0.48), (-0.15, -1.0, 0.08), (0.15, -1.0, 0.08), (-0.13, -0.95, 0.24), (0.13, -0.95, 0.24)])
    d.box(T((0, 0.0, 0.26)), (0.62, 0.7, 0.5))
    k.hull([(-0.34, 0.34, 0.4), (0.34, 0.34, 0.4), (-0.3, 0.3, drop - 0.36), (0.3, 0.3, drop - 0.36), (-0.34, 0.5, 0.36), (0.34, 0.5, 0.36), (-0.3, 0.44, drop - 0.42), (0.3, 0.44, drop - 0.42)])
    return b.done(bevel=0.02)


def shoulder(side, angle=0.0):
    """SHOULDER ASSEMBLY inset: the joints library's trunnion_shoulder (a ribbed drum on a stub shaft out of the
    flank, an eight-sided cap; the arm hangs from the drum) through the Shoulder plate's bore. The library's hood
    is left out: it stands through the hull's back line, and no part may break the curve."""
    import jointlib as J
    import joints
    tag = "R" if side > 0 else "L"
    sx, sy, sz = KF.JOINTS["shoulder_r"]
    k = 1.42
    turn = I4 if side > 0 else Matrix.Rotation(math.pi, 4, "Z")
    rig = J.Rig(f"Shoulder{tag}", T((side * (KF.ARM_X - 0.5 * k + 0.08), sy, sz)) @ turn @ Matrix.Scale(k, 4), -40.0, 60.0)
    joints.trunnion_shoulder(rig, angle * side, r=0.33, length=0.5, hood=0.5)
    out = []
    for o in rig.done():        # the library's hood and its slab stand inside the hull and through its back line: the hull's own Shoulder plate is the housing here
        if o.name.startswith(f"Shoulder{tag}.root.olive"):
            bpy.data.objects.remove(o, do_unlink=True)
        else:
            out.append(o)
    return out


def elbow(side):
    """Hero view: the elbow's disc, a drum across the arm with an eight-sided cap."""
    tag = "r" if side > 0 else "l"
    at = Vector(KF.JOINTS["elbow_" + tag])
    b = M.Build(f"Elbow{tag.upper()}", None, I4)
    cx = at.x * side
    disc(b[CORE], (0, at.y, at.z), side, 0.3, cx - 0.34, cx + 0.34)
    disc(b[P], (0, at.y, at.z), side, 0.26, cx + 0.34, cx + 0.4, segments=8)
    b["machine"].bolts(M.frame_at((side * (cx + 0.4), at.y, at.z), (side, 0, 0)), 0.19, 6, 0.025)
    return b.done(bevel=0.02)


def hand():
    """MANIPULATOR inset, the left arm: the joints library's manipulator (hands.manipulator: four slim three-pin
    fingers), hanging on from the wrist, its palm turned inboard, half curled."""
    import jointlib as J
    import hands
    el, wr = Vector(KF.JOINTS["elbow_l"]), Vector(KF.JOINTS["wrist_l"])
    z = (el - wr).normalized()
    y = Vector((1.0, 0.25, 0.0))
    y = (y - z * y.dot(z)).normalized()
    m = Matrix((y.cross(z), y, z)).transposed().to_4x4()
    m.translation = wr - z * 0.12
    rig = J.Rig("HandL", m @ Matrix.Scale(1.25, 4), 0.0, 100.0)
    hands.manipulator(rig, 38.0)
    return rig.done()


def weapon_arm():
    """WEAPON ARM inset, the hero view's right arm: the weapons library's kestrel_weapon_arm (the slab forearm that
    is the gun), its pivot disc on the elbow, along the forearm's line."""
    import weapons_forearm
    el, wr = Vector(KF.JOINTS["elbow_r"]), Vector(KF.JOINTS["wrist_r"])
    y = (wr - el).normalized()
    z = Vector((0, 0, 1))
    z = (z - y * z.dot(y)).normalized()
    m = Matrix((y.cross(z), y, z)).transposed().to_4x4()
    k = 0.8
    m.translation = el - y * 0.62 * k
    return mounted("WeaponArm", weapons_forearm.kestrel_weapon_arm, m @ Matrix.Scale(k, 4), size="M")


def detail():
    """COCKPIT / SENSOR ARRAY inset and the hero view: the detail pass, by surface.py on the torso's plates before
    they are frozen: the 07 on the left cheek and temple, the kestrel on the brow, bolt rows inside the rims,
    an inset on each pod, a hatch in each rear block's flank. (A radiator bank in each block's rear face, the rear
    view's tall cooling slots, was tried: surface.Skin's ray from behind misses the plate, and it is not built.) Each feature is tried on its own: one that misses its
    plate is reported, not drawn. Returns (made, failed)."""
    import surface as S
    S.materials()
    made, failed = [0], []

    def on(plate, steps):
        if plate not in bpy.data.objects:
            failed.append(f"{plate}: no such plate")
            return
        try:
            skin = S.Skin(plate)
        except Exception as error:
            failed.append(f"{plate}: Skin {type(error).__name__} {error}")
            return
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
            skin.commit()
        except BaseException as error:
            failed.append(f"{plate} commit: {type(error).__name__} {error}")

    def middle(s, up=(0, 0, 1)):
        at = sum((v.co for v in s.bm.verts), Vector()) / len(s.bm.verts)
        return S._frame(*s.nearest(at), up)

    def rim(k, spacing=0.26):
        return (f"bolts on rim {k}", lambda s: S.bolt_row(s, S.along(s, ("rim", k), spacing=spacing, offset=0.07, margin=0.1), r=0.018))

    on("Torso.TempleL", [("07", lambda s: S.numeral(s, middle(s), "07", 0.3, "marking_fresh")), rim(0)])
    on("Torso.Brow", [("kestrel", lambda s: S.emblem(s, middle(s, (0, 1, 0)), "wings", 0.26)), rim(0), rim(1)])
    on("Torso.TempleR", [("port", lambda s: S.access_port(s, middle(s), 0.09)), rim(0)])
    for tag in ("L", "R"):
        on(f"Torso.Pod{tag}", [("inset", lambda s: S.inset(s, middle(s, (0, 1, 0)), (0.3, 0.16))), rim(0, 0.3), rim(1, 0.3)])
        on(f"Torso.Fin{tag}", [rim(0, 0.3), ("dings", lambda s: S.edge_dings(s, ("rim", 0), count=6, seed=4))])
        on(f"Torso.Block{tag}", [("hatch", lambda s: S.hatch(s, middle(s), (0.5, 0.36))), rim(0, 0.34)])
        on(f"Torso.Bill{tag}", [rim(0, 0.24)])
        on(f"Torso.Jaw{tag}", [rim(0, 0.24), ("dings", lambda s: S.edge_dings(s, ("rim", 0), count=5, seed=7))])
    print(f"DETAIL: {made[0]} features made, {len(failed)} failed" + "".join("\n  DETAIL FAILED " + f for f in failed), flush=True)
    return made[0], failed


# What kestrel.py photographs for the components sheet: {crop of concepts.json "components": (target, span, azimuth, elevation)}
COMPONENTS = {"hull": ((0.0, 1.9, 7.6), 2.6, 28.0, -8.0), "cooling": ((0.0, -1.3, 9.2), 3.0, 180.0, 14.0), "shoulder": ((-1.7, 0.5, 8.3), 2.2, 62.0, 4.0),
              "weapon_arm": ((2.05, 1.5, 5.6), 3.4, -58.0, 6.0), "manipulator": ((-2.15, 0.95, 4.2), 2.0, 60.0, 4.0), "knee": ((-1.3, 0.6, 3.7), 2.6, 70.0, 2.0),
              "lower_leg": ((-1.5, 0.0, 2.3), 3.4, 40.0, 2.0), "foot": ((-1.67, 0.3, 0.5), 3.0, 30.0, 8.0), "foot_rear": ((-1.67, -0.4, 0.6), 2.6, 160.0, 8.0),
              "thigh": ((-1.2, 0.3, 5.0), 3.2, 30.0, 0.0), "pelvis": ((0.0, 0.2, 6.0), 2.6, 15.0, -6.0)}


def full(limbs):
    """Everything past the torso's plates. Each finished part is frozen before the next is built."""
    made = []

    def done(objects):
        made.extend(o for o in objects if o is not None)
        freeze(objects)
    done(limb_plates(limbs))
    done(rails())
    done(sensor())
    done(cooling())
    done(neck())
    done(pelvis())
    for side in (-1, 1):
        done(leg_joints(side))
        objs, frame = ankle(side)
        done(objs)
        done(foot(frame, side, KF.JOINTS["ankle_r"][2]))
        done(shoulder(side, 4.0 if side > 0 else 0.0))
        done(elbow(side))
    done(hand())
    done(weapon_arm())
    return made
