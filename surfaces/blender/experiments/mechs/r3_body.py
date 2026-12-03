"""R-3's parts (the operator's concept sheet, images/26.webp), second pass: built mass first (massing.py) from the
numbers in r3_form.py, on the skeleton of kit joints in r3_bones.py. One function a part; each takes the bone it
hangs on (an object: its frame is the part's) and returns its objects. Metres at the sheet's 4.2 m.

Order of the build, which r3.py follows and can stop after any step of (R3_STAGE):
  line     prow_mass, hull_mass: the character form alone, the keel line run through both
  mass     turret_mass too: the three solid masses, read as weight against the hero, front, side and rear views
  wells    prow_wells: the collar's notch and the shoulders' bores cut into the prow
  plates   prow_plates, hull_plates, turret_plates: the masses' facets split into plates, each at its own depth;
           prow_ribs: the frame under the prow, derived from its mass (brokkr_kitbash.ribs), shown where no plate is
  full     the trunk's core and spine, the neck and the turret's optics, hips, legs (thigh, wrapped shin and calf
           guards, the foot), arms, the backpack, hoses, and detail (surface.py on the plates)

R-3 is a skeletal recon machine: every limb is a frame first (frame-kit beams and trusses, rods, rams and the
joint library's mechanisms), and its armour is a few thick plates wrapped round that frame, never a closed box.

Tools here that more than one part uses:

  hang(objects, bone)        parent built objects to a bone, where they stand
  freeze(objects)            brokkr_kitbash.freeze on each that has modifiers: a finished part stops being evaluated
  plates(prefix, mass, ...)  massing.plate over a list of r3_form plate specs, painted by each spec's paint index
  beam(name, part, a, b,..)  a frame-kit part (beam_i, channel, tee, angle, box_beam, truss) laid from a to b in a
                             bone's frame
  wrap(...)                  a guard wrapped round a limb: a faceted C-section loft, open toward the limb's frame
  disc(...)                  a stepped, bolted bearing cap on an axis

Library parts used, each seated here: joints.clevis_knee (four_bar), joints.ankle_strut, joints.rotary_hip,
joints.trunnion_shoulder, hands.utility_hand, weapons_forearm.r3_forearm with weapons_energy.r3_laser embedded,
weapons_sensor.whip."""
import json
import math

import bpy
from mathutils import Matrix, Vector

import hardpoint as H
import massing as MS
import mechlib as M
import r3_form as RF

F, T = M.frame_at, Matrix.Translation
P, P2, D = "r3", "r3_light", "gunmetal"        # plate, paler plate, mechanism
PAINTS = (P, P2)


def paints():
    """R-3's paint (surface.paint), made once after mechlib.setup(): a grey olive drab, chipped dark, and a paler
    mix of it; `_fit` twins for small fittings; dark glass for the optics."""
    import surface as S
    S.materials()
    for name, base in ((P, (0.042, 0.041, 0.028)), (P2, (0.06, 0.057, 0.04))):
        S.paint(name, base, wear=0.9, scratch=0.7, dust=0.45, grime=1.4)
        S.paint(name + "_fit", base, wear=0.3, dust=0.45, grime=1.4)
    M.material("optic", (0.004, 0.006, 0.01), 0.0, 0.03, coat=1.0)
    M.material("optic_rim", (0.02, 0.02, 0.02), 0.6, 0.45)
    M.Build.ARMOR = tuple(M.Build.ARMOR) + (P, P2)


# --- tools -------------------------------------------------------------------------------------------------------

def hang(objects, bone):
    M.update()
    for o in objects:
        if o is not None and o.parent is None:
            world = o.matrix_world.copy()
            o.parent = bone
            o.matrix_world = world
    return objects


def freeze(objects):
    """Freeze each finished object that has live modifiers; returns how many."""
    n = 0
    for o in objects:
        if o is None or o.type != "MESH" or not o.modifiers or o.get("kit_frozen") is not None:
            continue
        if "FINISHED" in bpy.ops.brokkr_kitbash.freeze(object_name=o.name):
            n += 1
    return n


def plates(prefix, mass, specs, cutters=()):
    out = []
    for name, keep, proud, wall, chamfer, paint in specs:
        obj = MS.plate(f"{prefix}.{name}", mass, keep, proud, wall, mat=PAINTS[paint], cutters=cutters, bevel=chamfer)
        if obj:
            out.append(obj)
    return out


def beam(name, part, a, b, bone, up=(0, 1, 0), mat=D, **params):
    """A frame-kit part from a to b (the bone's frame). Beams run along their +z; a truss along its +x in its xz
    plane, `up` its z. `length` is set from the two points."""
    a, b = Vector(a), Vector(b)
    obj = M.place(part, name, kit="frame", mat=mat, length=(b - a).length, **params)
    run = (b - a).normalized()
    u = (Vector(up) - run * Vector(up).dot(run)).normalized()
    if part == "truss":
        m = Matrix((run, u.cross(run), u)).transposed().to_4x4()
    else:
        m = Matrix((u.cross(run), u, run)).transposed().to_4x4()
    m.translation = a
    obj.matrix_world = bone.matrix_world @ m
    return hang([obj], bone)[0]


def disc(b, at, r, t, bolts=8, mat=D):
    """A bearing cap along at's z: three steps and a ring of bolts."""
    b[mat].lathe(at, [(r, 0), (r, 0.45 * t), (0.78 * r, 0.55 * t), (0.78 * r, 0.8 * t), (0.42 * r, 0.8 * t), (0.42 * r, t), (0, t)], 28)
    if bolts:
        b["machine"].bolts(at @ T((0, 0, 0.5 * t)), 0.89 * r, bolts, 0.09 * r, 0.14 * t + 0.01)


def wrap(g, stations, t=0.035, open_to=(0, -1, 0), turn=0.0):
    """A guard wrapped round a limb, into Geo `g`: `stations` are (z, half-width across, depth of the wrap, y of its
    face, chamfer) down the limb; each section is a C: a face, two chamfers and two cheeks running `depth` back
    toward the limb, `t` thick, open on the side `open_to` (the part's frame; (0, -1, 0): the face looks forward).
    Faceted: every station is a hard ring."""
    fy = -Vector(open_to).normalized()
    fx = Vector((0, 0, 1)).cross(fy).normalized()
    rot = Matrix.Rotation(math.radians(turn), 3, "Z")

    def section(z, w, depth, y, c, inset):
        w, y, c, d = w - inset, y - inset, max(c - 0.4 * inset, 0.004), depth - inset
        pts2 = [(-w, y - d), (-w, y - c), (-w + c, y), (w - c, y), (w, y - c), (w, y - d)]
        return [rot @ (fx * u + fy * v) + Vector((0, 0, z)) for u, v in pts2]

    outer = [section(*s, 0.0) for s in stations]
    inner = [section(*s, t) for s in stations]
    bm = g.bm
    vo = [[bm.verts.new(p) for p in ring] for ring in outer]
    vi = [[bm.verts.new(p) for p in ring] for ring in inner]
    n = len(vo[0])
    for i in range(len(stations) - 1):
        for j in range(n - 1):
            bm.faces.new((vo[i][j], vo[i][j + 1], vo[i + 1][j + 1], vo[i + 1][j]))
            bm.faces.new((vi[i][j + 1], vi[i][j], vi[i + 1][j], vi[i + 1][j + 1]))
        for j in (0, n - 1):                                                       # the two open edges
            q = (vo[i][j], vi[i][j], vi[i + 1][j], vo[i + 1][j])
            bm.faces.new(q if j == 0 else tuple(reversed(q)))
    for i, flip in ((0, False), (len(stations) - 1, True)):                        # the rims at the two ends
        for j in range(n - 1):
            q = (vo[i][j], vi[i][j], vi[i][j + 1], vo[i][j + 1])
            bm.faces.new(tuple(reversed(q)) if flip else q)
    import bmesh
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return g


# --- the character form: the prow and the lower hull ------------------------------------------------------------------

def prow_mass(trunk, mat=P):
    """Hero, front and side views: the torso as ONE closed, faceted mass (r3_form.PROW): a deep keel hung before the
    stooped spine, its narrow face between two edges that run from the horns down and in to the tip, a chamfer and
    a side face each way back to the shoulders, breaking at the height the face changes its lean. Uncarved."""
    return hang([MS.solid("Prow.mass", *RF.loft(RF.PROW, RF.ORDER), trunk.matrix_world, mat, levels=0)], trunk)[0]


def hull_mass(pelvis, mat=P):
    """Hero and front views: the lower hull, a short keel of the prow's own section hung before the hips; the prow's
    face edges run on down it across the gap (r3_form.HULL)."""
    return hang([MS.solid("Hull.mass", *RF.loft(RF.HULL, RF.HULL_ORDER), pelvis.matrix_world, mat, levels=0)], pelvis)[0]


def turret_mass(head, mat=P):
    """SENSOR TURRET inset, hero and front views: the turret as a low, wide, faceted box (r3_form.TURRET), 0.59 m
    across and 0.24 tall, its brow forward."""
    return hang([MS.solid("Turret.mass", *RF.loft(RF.TURRET, RF.TURRET_ORDER), head.matrix_world, mat, levels=0)], head)[0]


def prow_wells(trunk):
    """Hero view: what is cut into the prow. The collar's notch between the two horns, where the neck stands; the
    bore each shoulder's drum comes through the side plate by. Returns the cutters."""
    w = trunk.matrix_world
    out = [MS.slab("Collar.cut", RF.COLLAR["at"], RF.COLLAR["size"], w)]
    x, y, z = RF.SHOULDER
    for s in (-1, 1):
        out.append(MS.drum(f"Bore{'L' if s < 0 else 'R'}.cut", (s * (x - 0.16), y, z), (1, 0, 0), RF.BORE["r"], RF.BORE["reach"], w))
    return hang(out, trunk)


def prow_plates(mass, cutters):
    """Hero view: the prow's facets as plates (r3_form.prow_plates), each a shell of its own with a chamfered wall."""
    return hang(plates("Prow", mass, RF.prow_plates(), cutters), mass.parent)


def hull_plates(mass):
    return hang(plates("Hull", mass, RF.hull_plates()), mass.parent)


def turret_plates(mass):
    return hang(plates("Turret", mass, RF.turret_plates()), mass.parent)


def prow_ribs(mass, cutters, levels=(-0.12, 0.02, 0.16, 0.30, 0.47, 0.62, 0.77, 0.92)):
    """Hero view, the flank behind and under the shoulder plate: the prow is a frame under its plates. Hoop ribs and
    longerons derived from the mass itself (brokkr_kitbash.ribs on the mass's whole skin as a cage, cut by the same
    wells), so the frame fits the plates by construction and shows wherever no plate stands. Returns the ribs."""
    cage = MS.plate("Prow.cage", mass, [], 0.0, 0.02, mat=D, cutters=cutters, bevel=0.0)
    axis = Vector((0, -0.26, 1.2)).normalized()                                     # the mass's own axis, tip to top: every section holds it
    planes = [{"origin": list(Vector((0, 0.38, -0.2)) + axis * ((z + 0.2) / axis.z)), "normal": [0, 0.12, 1]} for z in levels]
    lines = [{"origin": [0, 0.38, -0.2], "axis": list(axis), "toward": list(t)} for t in ((1, 1.1, 0), (-1, 1.1, 0), (1, -1.3, 0), (-1, -1.3, 0), (0.3, -1, 0), (-0.3, -1, 0))]
    result = bpy.ops.brokkr_kitbash.ribs(object_name=cage.name, ribs_name="Prow.ribs", planes=json.dumps(planes), standoff=0.012, depth=0.075, thickness=0.016, holes=0.11, posts=0.0,
                                         longerons=json.dumps(lines), longeron="T", longeron_w=0.04, longeron_h=0.045, longeron_t=0.008)
    if "FINISHED" not in result:
        raise SystemExit(f"prow ribs: {result}")
    got = json.loads(getattr(bpy.context.window_manager, M.KB.RESULT))
    print(f"RIBS prow: {got['ribs']} ribs, {got['holes']} holes, {len(got.get('longerons', []))} longerons, {got['faces']} faces", flush=True)
    ribs = M.assign(bpy.data.objects["Prow.ribs"], D)
    cage.hide_render = True
    hang([cage], mass.parent)
    return [ribs]


# --- the trunk's inside ---------------------------------------------------------------------------------------------

def trunk_core(trunk):
    """Hero and side views, through the open flank: what the prow hangs on. The spine, two frame-kit trusses side by
    side from the waist ring stooping forward to the neck; a dark machinery block low in the chest and a smaller
    one above it; the shoulders' cross tube; the waist ring's upper race; under the prow's tip the louvred block
    that fills the gap down to the lower hull; a boxed unit hung in the right flank (the hero view's '9' box)."""
    out = []
    nx, ny, nz = RF.NECK
    for k, x in enumerate((-0.085, 0.085)):
        out.append(beam(f"Core.spine{k}", "truss", (x, -0.085, 0.0), (x, ny - 0.105, nz - 0.02), trunk, up=(0, 1, 0), height=0.15, pairs=4, chord=0.034, web=0.014))
    for k, z in enumerate((0.16, 0.5, 0.84)):
        y = (ny - 0.02) * z / nz
        out.append(beam(f"Core.tie{k}", "box_beam", (-0.1, y, z), (0.1, y, z), trunk, w=0.04, h=0.05))
    b = M.Build("Core", trunk)
    d, st = b[D], b["machine"]
    d.prism(T((0, 0.33, 0.02)), M.rect(0.3, 0.3, 0.05), 0.38, 0.03)                       # the lower machinery block
    for z in (0.08, 0.16, 0.24, 0.32):
        st.box(T((0, 0.33, z)), (0.33, 0.33, 0.018))
    d.prism(T((0, 0.24, 0.46)), M.rect(0.26, 0.22, 0.04), 0.3, 0.03)
    sx, sy, sz = RF.SHOULDER
    d.cylinder(F((0, sy, sz), (1, 0, 0), (0, 0, 1)), 0.07, 2 * sx - 0.3, 20)              # the cross tube
    d.box(T((0, sy - 0.02, sz)), (0.3, 0.18, 0.2))
    d.lathe(T((0, 0, -0.06)), [(0.0, 0.0), (0.15, 0.0), (0.15, 0.05), (0.12, 0.07), (0.12, 0.12), (0.0, 0.12)], 28)   # the waist's upper race
    st.bolts(T((0, 0, -0.0)), 0.135, 12, 0.012)
    d.prism(F((0, 0.33, -0.22), (0, 1, 0), (0, 0, 1)), M.rect(0.2, 0.2, 0.02), 0.13, 0.015)                         # the gap's block
    H.louvres(d, F((0, 0.46, -0.3), (0, 1, 0), (0, 0, 1)), 0.13, 0.1, 4, 0.03, 0.025)
    for s in (-1, 1):
        d.rod((s * 0.07, 0.3, -0.26), (s * 0.1, 0.12, -0.05), 0.022, 10)
        st.rod((s * 0.13, 0.2, 0.02), (s * 0.2, 0.16, 0.5), 0.016, 8)                     # two small rams in the flanks: the trunk's pitch
        d.rod((s * 0.2, 0.16, 0.5), (s * 0.21, 0.15, 0.64), 0.026, 10)
    H.slab_box(b[P2], F((0.27, 0.22, 0.2), (0, 0, 1), (0, 1, 0)), (0.13, 0.2, 0.2), 0.02, 0.012)                    # the flank's hung unit
    d.box(T((0.2, 0.22, 0.31)), (0.1, 0.06, 0.05))
    st.bolts(F((0.337, 0.22, 0.2), (1, 0, 0), (0, 0, 1)), 0.06, 4, 0.009, start=math.pi / 4)
    return out + b.done(bevel=0.005)


def neck(b, top=(0.0, 0.24, 1.35)):
    """SENSOR TURRET inset and the hero view: a thin neck. A ribbed post from the collar's floor to the turret's
    pan bearing, a short ram each side, a cable bundle behind, and the small raised plate the hero view shows
    standing in the notch before it. Trunk frame; `top` is the head joint."""
    d, st = b[D], b["machine"]
    base, top = Vector((RF.NECK[0], RF.NECK[1] - 0.02, RF.NECK[2] - 0.22)), Vector(top) + Vector((0, 0, -0.13))
    d.rod(base, top, 0.05, 14)
    for k in range(5):
        p = base.lerp(top, 0.15 + 0.17 * k)
        st.cylinder(F(p, top - base), 0.066, 0.022, 16)
    d.lathe(T(top - Vector((0, 0, 0.02))), [(0.0, 0.0), (0.11, 0.0), (0.11, 0.03), (0.085, 0.045), (0.0, 0.045)], 24)   # the pan bearing
    for s in (-1, 1):
        st.rod(base + Vector((s * 0.09, 0.03, 0.0)), top + Vector((s * 0.085, 0.02, -0.03)), 0.014, 8)
        d.rod(base + Vector((s * 0.09, 0.03, 0.0)), base.lerp(top, 0.45) + Vector((s * 0.088, 0.025, 0)), 0.024, 10)
        b["rubber"].sweep([base + Vector((s * 0.04, -0.07, 0)), base.lerp(top, 0.5) + Vector((s * 0.06, -0.1, 0)), top + Vector((s * 0.05, -0.08, -0.02))], M.rect(0.02, 0.02, 0.005), (0, 1, 0))
    b[P2].prism(F((0, RF.COLLAR["at"][1] + 0.01, 0.93), (0, 1, 0.45), (0, 0, 1)), M.rect(0.15, 0.15, 0.02), 0.03, 0.01)    # the plate in the notch
    d.box(T((0, 0.2, 0.86)), (0.2, 0.26, 0.06))                                             # the collar's floor


def turret_optics(b):
    """SENSOR TURRET (optical / thermal / comms) inset: what the low turret carries. On its face a sunk dark panel
    and three hooded lenses of dark glass, the large one to the mech's right, two smaller stacked to its left; a
    brow visor over them; a boxed thermal unit on the right cheek; on the left cheek the comms canister on a
    bracket and the short whip; a chin block under the face. Head frame."""
    d, k = b[D], b[P]
    face = RF.TURRET["brow"][1][1] / 0.86                                                   # the face's y; r3_full seats this kit at 0.86, the turret's size against the first sketch of it
    d.box(T((0, face - 0.005, 0.005)), (0.38, 0.03, 0.115))                                 # the sunk panel
    for x, z, r in ((0.085, 0.005, 0.062), (-0.075, 0.035, 0.036), (-0.07, -0.04, 0.03), (-0.15, 0.0, 0.02)):
        at = F((x, face, z), (0, 1, 0), (0, 0, 1))
        H.ring(b["optic_rim"], at, [(r, 0.0), (r + 0.016, 0.0), (r + 0.016, 0.055), (r + 0.006, 0.065), (r, 0.065)], 28)
        b["optic"].lathe(at @ T((0, 0, 0.012)), [(0.0, 0.012), (0.6 * r, 0.009), (r, 0.0)], 24)
        d.cylinder(at @ T((0, 0, 0.0)), r + 0.004, 0.02, 24)
    k.hull([(sx * 0.21, face - 0.03, 0.08), (sx * 0.2, face + 0.075, 0.07), (sx * 0.2, face + 0.075, 0.092), (sx * 0.21, face - 0.03, 0.105)] if False else
           [(x, y, z) for x in (-0.21, 0.21) for y, z in ((face - 0.03, 0.078), (face + 0.07, 0.066), (face + 0.07, 0.086), (face - 0.03, 0.104))])     # the visor
    k.hull([(x, y, z) for x in (-0.13, 0.13) for y, z in ((0.05, -0.115), (face - 0.06, -0.115), (face - 0.03, -0.165), (0.07, -0.175))])            # the chin block
    d.box(T((0, 0.0, -0.13)), (0.2, 0.24, 0.05))
    H.slab_box(b[P2], F((0.325, 0.03, 0.0), (0, 1, 0), (0, 0, 1)), (0.07, 0.13, 0.2), 0.012, 0.008)                                                   # the thermal unit, right cheek
    d.box(T((0.33, 0.135, 0.0)), (0.05, 0.012, 0.09))
    d.box(T((-0.32, -0.02, -0.02)), (0.06, 0.1, 0.05))                                      # the comms canister's bracket, left cheek
    d.lathe(T((-0.37, -0.02, -0.07)), [(0.0, 0.0), (0.05, 0.0), (0.055, 0.02), (0.055, 0.12), (0.04, 0.14), (0.0, 0.14)], 18)
    import weapons_sensor
    weapons_sensor.whip(b, (-0.37, -0.02, 0.07), 0.32, 0.008)
    b["machine"].bolts(T((0, -0.02, 0.125)), 0.1, 6, 0.008)


def shoulders(b):
    """Hero view, the right shoulder: a ribbed drum on the cross tube out through the side plate's bore, a stepped
    bolted race on its outer end where the arm hangs. Trunk frame; both sides."""
    x, y, z = RF.SHOULDER
    for s in (-1, 1):
        at = F((s * (x - 0.24), y, z), (s, 0, 0), (0, 0, 1))
        b[D].lathe(at, [(0.0, 0.0), (0.165, 0.0), (0.165, 0.05), (0.14, 0.06), (0.14, 0.16), (0.12, 0.17), (0.12, 0.22), (0.0, 0.22)], 32)
        for j in range(3):
            b["machine"].lathe(at @ T((0, 0, 0.068 + 0.03 * j)), [(0.14, 0.0), (0.152, 0.004), (0.152, 0.014), (0.14, 0.018)], 32)
        b["machine"].bolts(at @ T((0, 0, 0.05)), 0.15, 10, 0.009)


def backpack(b):
    """REAR EQUIPMENT (comms / cooling / power) inset and the rear view: three deep cases side by side on a frame off
    the spine's back, unequal in height, depth and section. Middle, power: the tallest, a deep case with a domed
    cap and a raised spine strip, hazard marks. The mech's left, cooling: a case open at the back on a fin bank,
    a canister under it. The right, comms: a round-shouldered case, a second box under it, a drum, and the hoop
    antenna arched over the top; a lower unit under the three. Trunk frame; -y is the back."""
    k, k2, d, st = b[P], b[P2], b[D], b["machine"]
    back = lambda x, y, z: F((x, y, z), (0, -1, 0), (0, 0, 1))  # noqa: E731

    def case(geo, x, y0, y1, z0, z1, w, cap=0.06, nose=0.05):
        """A deep case from y0 (on the frame) back to y1: an eight-sided section, its rear edges clipped by `nose`,
        its top a clipped cap `cap` high."""
        pts = []
        for z, inset in ((z0, 0.03), (z0 + 0.04, 0.0), (z1 - cap, 0.0), (z1, 0.045)):
            hw = 0.5 * w - inset
            pts += [(x - hw, y0, z), (x + hw, y0, z), (x - hw, y1 + nose + inset, z), (x + hw, y1 + nose + inset, z), (x - hw + nose, y1 + inset, z), (x + hw - nose, y1 + inset, z)]
        geo.hull(pts)

    case(k, 0.0, -0.2, -0.56, 0.2, 1.2, 0.27, cap=0.09)                                      # power
    k2.prism(back(0, -0.56, 0.72), M.rect(0.11, 0.62, 0.02), 0.035, 0.01)
    for z in (0.92, 0.8):
        b["accent_yellow"].prism(back(0, -0.596, z), [(0.04, -0.035), (0.0, 0.04), (-0.04, -0.035)], 0.004)
    for z in (0.3, 0.37):
        d.cylinder(back(0.0, -0.57, z), 0.03, 0.03, 12)
    d.box(T((0, -0.4, 1.215)), (0.14, 0.2, 0.03))
    case(k, -0.3, -0.2, -0.46, 0.34, 1.02, 0.25)                                             # cooling, the mech's left
    d.box(T((-0.3, -0.455, 0.7)), (0.19, 0.03, 0.5))
    H.heat_fins(d, F((-0.3, -0.47, 0.7), (1, 0, 0), (0, 0, 1)), 0.05, 0.48, 7, 0.027)
    d.lathe(T((-0.3, -0.36, 0.12)), [(0.0, 0.0), (0.07, 0.0), (0.085, 0.02), (0.085, 0.18), (0.07, 0.2), (0.0, 0.2)], 20)
    st.lathe(T((-0.3, -0.36, 0.19)), [(0.085, 0.0), (0.092, 0.004), (0.092, 0.02), (0.085, 0.024)], 20)
    case(k, 0.31, -0.2, -0.42, 0.52, 1.1, 0.23, cap=0.1, nose=0.07)                          # comms, the right
    case(k2, 0.31, -0.2, -0.38, 0.26, 0.5, 0.2, cap=0.03, nose=0.03)
    d.cylinder(back(0.31, -0.43, 0.78), 0.05, 0.05, 16)
    H.bolt_grid(st, back(0.31, -0.425, 0.95), 0.15, 0.18, 2, 3, 0.009)
    d.sweep([(0.33, -0.3, 1.1), (0.33, -0.3, 1.24), (0.24, -0.3, 1.33), (-0.02, -0.3, 1.34), (-0.12, -0.3, 1.27), (-0.14, -0.3, 1.2)], M.rect(0.05, 0.035, 0.008), (0, 1, 0))    # the hoop
    d.box(T((0.4, -0.28, 1.12)), (0.07, 0.07, 0.06))
    import weapons_sensor
    weapons_sensor.whip(b, (0.4, -0.28, 1.15), 0.95, 0.008)
    case(k, 0.0, -0.18, -0.4, -0.02, 0.19, 0.46, cap=0.03, nose=0.04)                        # the lower unit
    for s in (-1, 1):
        d.cylinder(back(s * 0.13, -0.41, 0.09), 0.04, 0.03, 12)
        d.rod((s * 0.155, -0.3, 0.3), (s * 0.155, -0.3, 1.0), 0.02, 8)                       # standpipes in the gaps between the cases
        st.rod((s * 0.155, -0.36, 0.42), (s * 0.155, -0.36, 0.9), 0.012, 8)


def backpack_frame(trunk):
    """The frame the cases hang on: two frame-kit channels up the back and three angle cross-members."""
    out = []
    for k, x in enumerate((-0.2, 0.2)):
        out.append(beam(f"Backpack.post{k}", "channel", (x, -0.16, 0.05), (x, -0.16, 1.12), trunk, up=(0, -1, 0), w=0.05, h=0.07, t=0.008))
    for k, z in enumerate((0.25, 0.62, 0.98)):
        out.append(beam(f"Backpack.rail{k}", "angle", (-0.42, -0.18, z), (0.42, -0.18, z), trunk, up=(0, -1, 0), w=0.045, h=0.045, t=0.007))
    return out


def hips(b, half=0.39, drum=0.2):
    """Hero and front views: the hips. A narrow dark block on the hip axis between two big ribbed drums, each closed
    outboard by a stepped, bolted cap and banded with a painted ring; the waist's lower race on top with a lump each
    side; struts forward to the lower hull and a plate behind. Pelvis frame, origin mid-hips."""
    k, d, st = b[P], b[D], b["machine"]
    d.prism(F((0, -0.02, -0.14), (0, 0, 1), (0, 1, 0)), M.rect(0.34, 0.3, 0.05), 0.34, 0.03)
    d.cylinder(F((0, 0, 0), (1, 0, 0), (0, 0, 1)), 0.075, 2 * half + 0.1, 18)
    d.lathe(T((0, -0.03, 0.2)), [(0.0, 0.0), (0.15, 0.0), (0.15, 0.04), (0.11, 0.05), (0.0, 0.05)], 28)
    for sx in (-1, 1):
        at = F((sx * (half - 0.15), 0, 0), (sx, 0, 0), (0, 0, 1))
        d.lathe(at, [(0.0, 0.0), (drum, 0.0), (drum, 0.2), (0.0, 0.2)], 36)
        for j in range(4):
            st.lathe(at @ T((0, 0, 0.02 + 0.045 * j)), [(drum, 0.0), (drum + 0.014, 0.005), (drum + 0.014, 0.02), (drum, 0.025)], 36)
        H.ring(b[P2], at @ T((0, 0, 0.085)), [(drum + 0.015, 0), (drum + 0.03, 0.006), (drum + 0.03, 0.05), (drum + 0.015, 0.056)], 36)
        disc(b, at @ T((0, 0, 0.2)), drum * 0.92, 0.07, 12)
        b[P2].hull([(sx * x, y, z) for x in (0.12, 0.3) for y, z in ((-0.13, 0.17), (0.11, 0.17), (-0.1, 0.28), (0.08, 0.28))])
        d.box(T((sx * 0.12, 0.18, -0.06)), (0.06, 0.3, 0.07))
        d.rod((sx * 0.12, 0.3, -0.1), (sx * 0.1, 0.36, 0.14), 0.02, 8)
    k.prism(F((0, -0.17, -0.04), (0, -1, 0), (0, 0, 1)), [(-0.17, 0.12), (-0.19, 0.02), (-0.1, -0.2), (0.1, -0.2), (0.19, 0.02), (0.17, 0.12)], 0.06, 0.015)
    d.box(T((0, 0.28, 0.14)), (0.2, 0.26, 0.05))


# --- legs ------------------------------------------------------------------------------------------------------------

def thigh(b, L=0.79):
    """Hero view: the thigh. Armour wrapped round the frame's front and both sides: one deep guard over the upper two
    thirds, clipped top and bottom, with a raised panel and a lip plate under the hip drum; behind it the frame
    shows, and below it the bare frame runs to the knee. Hangs from the hip; drawn as the right."""
    k, d, st = b[P], b[D], b["machine"]
    wrap(k, [(-0.1, 0.13, 0.2, 0.15, 0.03), (-0.16, 0.165, 0.27, 0.185, 0.045), (-0.52 * L - 0.1, 0.165, 0.27, 0.185, 0.045), (-0.62 * L - 0.1, 0.13, 0.2, 0.15, 0.03)], t=0.035)
    b[P2].prism(F((0, 0.186, -0.36 * L - 0.08), (0, 1, 0), (0, 0, 1)), M.rect(0.2, 0.3 * L, 0.03), 0.022, 0.008)
    b[P2].prism(F((0.166, 0.03, -0.36 * L - 0.08), (1, 0, 0), (0, 0, 1)), M.rect(0.16, 0.26 * L, 0.025), 0.02, 0.008)
    st.bolts(F((0, 0.208, -0.36 * L - 0.08), (0, 1, 0), (0, 0, 1)), 0.1, 4, 0.01, start=math.pi / 4)
    d.box(T((0, 0, -0.03)), (0.2, 0.17, 0.18))                                              # the head block under the drum
    for z in (-0.25, -0.5 * L, -L + 0.2):
        d.box(T((0, 0.0, z)), (0.22, 0.05, 0.04))                                           # rungs
    st.rod((0.0, -0.11, -0.12), (0.0, -0.1, -0.5 * L), 0.03, 12)                            # a ram down the thigh's back
    b["steel"].rod((0.0, -0.1, -0.5 * L), (0.0, -0.07, -L + 0.16), 0.016, 10)
    d.box(T((0, -0.08, -0.13)), (0.1, 0.08, 0.06))
    d.box(T((0, -0.05, -L + 0.15)), (0.1, 0.08, 0.05))
    for s in (-1, 1):
        b["rubber"].sweep([(s * 0.05, -0.1, -0.1), (s * 0.07, -0.14, -0.4 * L), (s * 0.05, -0.11, -L + 0.2)], M.rect(0.02, 0.02, 0.005), (1, 0, 0))


def thigh_frame(bone, tag, L):
    """The thigh's frame: two frame-kit channels, hip to knee, either side of the knee's tongue."""
    return [beam(f"Thigh{tag}.rail{k}", "channel", (x, 0.0, -0.08), (x, 0.0, -L + 0.02), bone, up=(0, 1, 0), w=0.05, h=0.11, t=0.01) for k, x in enumerate((-0.115, 0.075))]


def shin(b, L=1.29):
    """Hero and side views, KNEE ASSEMBLY inset: the lower leg. A shin guard wrapped round the front under the knee;
    behind the leg the CALF GUARD, a long leaf wrapped round the back and both sides, widest at a third of its
    length, standing off the frame on two bridges (the side view's big rounded shield, the hero view's slabs
    either side of the shin); between them the frame, twin rods to the ankle, a sleeve, hoses. Hangs from the
    knee; drawn as the right."""
    k, d, st = b[P], b[D], b["machine"]
    wrap(b[P2], [(-0.12, 0.085, 0.13, 0.1, 0.02), (-0.18, 0.11, 0.19, 0.145, 0.035), (-0.42, 0.11, 0.19, 0.14, 0.035), (-0.5, 0.08, 0.13, 0.1, 0.02)], t=0.03)       # the shin guard
    k.prism(F((0, 0.146, -0.3), (0, 1, 0.02), (0, 0, 1)), M.rect(0.13, 0.17, 0.02), 0.018, 0.006)
    leaf = [(-0.14, 0.09, 0.1, -0.2, 0.03), (-0.2, 0.15, 0.2, -0.27, 0.05), (-0.42, 0.185, 0.27, -0.33, 0.07), (-0.8, 0.165, 0.25, -0.31, 0.06), (-0.98, 0.12, 0.17, -0.25, 0.045), (-1.04, 0.08, 0.1, -0.19, 0.03)]
    wrap(k, [(z, w, dp, -y, c) for z, w, dp, y, c in leaf], t=0.034, open_to=(0, 1, 0), turn=32.0)                                                                         # the calf guard, its face to the rear
    b[P2].prism(Matrix.Rotation(math.radians(32.0), 4, "Z") @ F((0, -0.335, -0.6), (0, -1, 0), (0, 0, 1)), M.rect(0.2, 0.34, 0.035), 0.02, 0.008)
    for z in (-0.36, -0.82):                                                                 # the bridges that stand the guard off the frame
        d.box(Matrix.Rotation(math.radians(32.0), 4, "Z") @ T((0, -0.17, z)), (0.3, 0.3, 0.04))
        st.bolts(F((0.186, -0.2, z), (1, 0, 0), (0, 0, 1)), 0.03, 4, 0.008)
    for sx in (-1, 1):
        d.rod((sx * 0.06, 0.0, -0.2), (sx * 0.06, 0.0, -L + 0.06), 0.028, 12)
        b["steel"].rod((sx * 0.06, 0.02, -0.72 * L), (sx * 0.06, 0.02, -L + 0.1), 0.02, 12)
        st.rod((sx * 0.115, -0.05, -0.5), (sx * 0.1, -0.04, -L + 0.12), 0.018, 8)             # a slim ram a side down to the ankle
        d.rod((sx * 0.115, -0.05, -0.5), (sx * 0.11, -0.045, -0.82), 0.03, 10)
    d.box(T((0, 0, -0.26)), (0.2, 0.13, 0.14))
    d.box(T((0, 0, -0.56 * L)), (0.25, 0.11, 0.1))
    d.box(T((0, 0, -L + 0.08)), (0.24, 0.13, 0.1))
    b["rubber"].sweep([(0.03, -0.08, -0.05), (0.04, -0.17, -0.18), (0.03, -0.13, -0.34), (0.02, -0.04, -0.4)], M.rect(0.022, 0.022, 0.005), (1, 0, 0))


def shin_frame(bone, tag, L):
    """The shin's frame: a frame-kit truss down its back, knee to ankle, in the fore-and-aft plane."""
    return [beam(f"Shin{tag}.truss", "truss", (0.0, -0.13, -0.22), (0.0, -0.11, -L + 0.14), bone, up=(0, 1, 0), height=0.1, pairs=4, chord=0.026, web=0.012)]


def foot(b, drop=0.42, toes=((0.0, 0.64), (128.0, 0.5), (-128.0, 0.5))):
    """FOOT DESIGN (three-toed stability) inset and the side view: a tripod. Under the ankle's wide axle a hub block;
    from it three toes, one forward and two back and out (`toes`: degrees from forward, length), each a two-piece
    wedge with a knuckle pin where it breaks, a sole pad, and a thick plate wrapped over each piece. Origin at the
    ankle pin, `drop` above the ground; the foot bone's level frame."""
    k, d = b[P], b[D]
    RZ = lambda a: Matrix.Rotation(math.radians(a), 4, "Z")  # noqa: E731
    d.cylinder(F((0, 0, 0), (1, 0, 0), (0, 0, 1)), 0.05, 0.44, 16)
    for x in (-0.2, -0.07, 0.07, 0.2):
        d.cylinder(F((x, 0, 0), (1, 0, 0), (0, 0, 1)), 0.1 if abs(x) < 0.1 else 0.085, 0.05, 24)
    d.hull([(sx * w, y, z) for sx in (-1, 1) for w, y, z in ((0.1, -0.1, -0.02), (0.1, 0.1, -0.02), (0.15, -0.16, -drop + 0.14), (0.15, 0.16, -drop + 0.14))])
    for angle, length in toes:
        at = RZ(-angle)
        a, m, e = 0.1, 0.5 * length, length
        za, zm, ze = -drop + 0.27, -drop + 0.2, -drop + 0.1
        d.hull([at @ Vector((sx * w, y, z)) for sx in (-1, 1) for w, y, z in ((0.08, a, za), (0.08, a, -drop + 0.05), (0.1, m, zm), (0.1, m, -drop + 0.02))])
        d.hull([at @ Vector((sx * w, y, z)) for sx in (-1, 1) for w, y, z in ((0.095, m + 0.02, zm), (0.095, m + 0.02, -drop + 0.02), (0.075, e, ze), (0.075, e, -drop))])
        d.cylinder(at @ F((0, m + 0.01, zm - 0.07), (1, 0, 0), (0, 0, 1)), 0.05, 0.24, 12)
        s1, s2 = Vector((0, za - zm, m - a)).normalized(), Vector((0, zm - ze, e - m)).normalized()
        for geo, y0, y1, z0, z1, n, w in ((k, a, m, za, zm, s1, 0.125), (b[P2], m + 0.03, e, zm, ze, s2, 0.115)):
            mid, run = Vector((0, 0.5 * (y0 + y1), 0.5 * (z0 + z1))), 0.5 * 0.86 * math.hypot(y1 - y0, z1 - z0)
            fwd = Vector((0, y1 - y0, z1 - z0)).normalized()
            pts = [mid + fwd * (u * run) + n * h + Vector((sx * ww, 0, 0)) for u in (-1, 1) for sx in (-1, 1) for ww, h in ((w, -0.05), (w, 0.015), (w - 0.03, 0.045))]
            geo.hull([at @ p for p in pts])
        b["rubber"].box(at @ T((0, 0.5 * (m + e), -drop + 0.012)), (0.17, 0.9 * (e - m), 0.024))


# --- arms ------------------------------------------------------------------------------------------------------------

def pauldron(b, comms=False):
    """Hero view: the shoulder's guard, wrapped over the upper arm's head from outboard: a deep clipped C of thick
    plate, its face outboard, a raised panel on the face and one on the front cheek, a cap plate over the top; with
    `comms` (the right shoulder) the equipment box on its roof with its lens port and whip. Hangs on the shoulder
    pivot; +x outboard."""
    k, d, st = b[P], b[D], b["machine"]
    wrap(k, [(0.1, 0.11, 0.15, 0.2, 0.03), (0.05, 0.155, 0.2, 0.235, 0.04), (-0.24, 0.155, 0.2, 0.235, 0.04), (-0.32, 0.12, 0.15, 0.2, 0.03)], t=0.035, open_to=(-1, 0, 0))
    k.hull([(x, y, z) for y in (-0.11, 0.11) for x, z in ((0.03, 0.1), (0.2, 0.1), (0.17, 0.135), (0.05, 0.135))])                # the cap
    b[P2].prism(F((0.235, 0.0, -0.1), (1, 0, 0), (0, 0, 1)), M.rect(0.2, 0.2, 0.03), 0.02, 0.008)
    b[P2].prism(F((0.13, 0.155, -0.1), (0, 1, 0), (0, 0, 1)), M.rect(0.12, 0.18, 0.02), 0.018, 0.007)
    st.bolts(F((0.255, 0.0, -0.1), (1, 0, 0), (0, 0, 1)), 0.115, 4, 0.009, start=math.pi / 4)
    d.cylinder(F((0.02, 0, 0), (1, 0, 0), (0, 0, 1)), 0.1, 0.2, 20)
    d.box(T((0.06, 0, -0.1)), (0.12, 0.12, 0.22))
    if comms:
        H.slab_box(k, F((0.1, -0.02, 0.2), (0, 0, 1), (0, 1, 0)), (0.17, 0.2, 0.11), 0.02, 0.01)
        H.ring(b["optic_rim"], F((0.1, 0.08, 0.2), (0, 1, 0), (0, 0, 1)), [(0.026, 0.0), (0.04, 0.0), (0.04, 0.04), (0.026, 0.04)], 20)
        b["optic"].cylinder(F((0.1, 0.09, 0.2), (0, 1, 0), (0, 0, 1)), 0.026, 0.02, 20)
        import weapons_sensor
        weapons_sensor.whip(b, (0.14, -0.08, 0.255), 1.0, 0.008)


def upper_arm(b, L=0.69):
    """Hero view: the upper arm. Two rods and a box spine from the shoulder to the elbow's twin discs, a ram behind,
    and one short guard wrapped round the outboard side at mid length. Hangs from the shoulder; +x outboard."""
    k, d, st = b[P], b[D], b["machine"]
    for s in (-1, 1):
        d.rod((s * 0.055, 0.02, -0.2), (s * 0.055, 0.02, -L), 0.022, 10)
        disc(b, F((s * 0.075, 0, -L), (s, 0, 0), (0, 0, 1)), 0.085, 0.04, 6)
    d.box(T((0, -0.02, -0.5 * L - 0.08)), (0.07, 0.07, L - 0.2))
    for z in (-0.3, -L + 0.14):
        d.box(T((0, 0.0, z)), (0.15, 0.09, 0.04))
    d.cylinder(F((0, 0, -L), (1, 0, 0), (0, 0, 1)), 0.05, 0.16, 16)
    st.rod((0, -0.08, -0.3), (0, -0.09, -0.62 * L), 0.024, 10)
    b["steel"].rod((0, -0.09, -0.62 * L), (0, -0.07, -L + 0.03), 0.013, 8)
    wrap(k, [(-0.36 * L, 0.11, 0.15, 0.12, 0.025), (-0.42 * L, 0.135, 0.2, 0.145, 0.035), (-0.72 * L, 0.135, 0.2, 0.145, 0.035), (-0.78 * L, 0.11, 0.15, 0.12, 0.025)], t=0.028, open_to=(-1, 0, 0))
    b[P2].prism(F((0.146, 0, -0.57 * L), (1, 0, 0), (0, 0, 1)), M.rect(0.16, 0.15 * L, 0.02), 0.016, 0.006)
    b["rubber"].sweep([(-0.03, -0.06, -0.14), (-0.06, -0.12, -0.45 * L), (-0.03, -0.08, -0.9 * L)], M.rect(0.018, 0.018, 0.004), (1, 0, 0))


def forearm(b, L=0.89):
    """LEFT MANIPULATOR (utility hand) inset and the front view: the left forearm. Two rods from the elbow to a wrist
    cuff, and two guards wrapped round the outboard side, the lower the wider, a raised strip on it. The hand is
    hands.utility_hand under the cuff. Hangs from the elbow; +x outboard."""
    k, d, st = b[P], b[D], b["machine"]
    for s in (-1, 1):
        d.rod((s * 0.05, 0, -0.06), (s * 0.05, 0, -L + 0.08), 0.02, 10)
    for z in (-0.16, -0.5 * L, -L + 0.16):
        d.box(T((0, 0, z)), (0.13, 0.07, 0.035))
    wrap(k, [(-0.12 * L, 0.085, 0.12, 0.09, 0.02), (-0.17 * L, 0.11, 0.17, 0.115, 0.03), (-0.43 * L, 0.115, 0.18, 0.12, 0.03), (-0.47 * L, 0.095, 0.13, 0.1, 0.02)], t=0.026, open_to=(-1, 0, 0))
    wrap(k, [(-0.5 * L, 0.1, 0.13, 0.1, 0.02), (-0.55 * L, 0.13, 0.2, 0.13, 0.035), (-0.82 * L, 0.14, 0.21, 0.14, 0.035), (-0.88 * L, 0.11, 0.14, 0.11, 0.02)], t=0.026, open_to=(-1, 0, 0))
    b[P2].prism(F((0.142, 0, -0.68 * L), (1, 0, 0), (0, 0, 1)), M.rect(0.15, 0.24 * L, 0.02), 0.016, 0.006)
    d.cylinder(T((0, 0, -L + 0.05)), 0.08, 0.1, 20)
    st.bolts(T((0, 0, -L + 0.0)), 0.065, 8, 0.008)
    st.rod((-0.04, -0.06, -0.1), (-0.04, -0.06, -0.55 * L), 0.02, 8)


def hoses(B, V):
    """Hero view: the hoses and cable runs that cross the joints, in world space between the bones as they stand:
    three down each flank from the chest to the pelvis, two from the prow's tip to the lower hull, one from each
    shoulder drum to its upper arm, one past each hip drum to the thigh, and the neck's pair."""
    out = []
    tw, pw = B["Trunk"].matrix_world, B["Pelvis"].matrix_world
    for s in (-1, 1):
        for k in range(3):
            out.append(M.hose(f"Hose.flank{s}{k}", tw @ Vector((s * (0.2 + 0.03 * k), 0.26 - 0.06 * k, 0.42)), (s * 0.3, 0, -1), pw @ Vector((s * (0.14 + 0.03 * k), 0.1 - 0.05 * k, 0.22)), (0, 0, -1), 0.017 - 0.002 * k, sag=0.0))
        out.append(M.hose(f"Hose.keel{s}", tw @ Vector((s * 0.06, 0.4, -0.18)), (s * 0.4, 0.3, -1), pw @ Vector((s * 0.08, 0.4, 0.11)), (0, 0, -1), 0.014, sag=0.0))
        tag = "L" if s < 0 else "R"
        ua, th = B["UpperArm" + tag].matrix_world, B["Thigh" + tag].matrix_world
        ob = 1.0 if (ua.to_3x3() @ Vector((1, 0, 0))).x * s > 0 else -1.0
        out.append(M.hose(f"Hose.arm{s}", tw @ Vector((s * 0.4, 0.0, 0.74)), (s, -0.4, -0.3), ua @ Vector((-ob * 0.03, -0.08, -0.25)), (0, 0.2, -1), 0.016, sag=0.0))
        out.append(M.hose(f"Hose.hip{s}", pw @ Vector((s * 0.2, -0.12, 0.1)), (s, -0.6, 0), th @ Vector((0.02, -0.11, -0.16)), (0, 0.3, -1), 0.018, sag=0.0))
    out += [o for o in bpy.data.objects if o.name.startswith("Hose.") and o.name.endswith(".ferrules")]
    return out
