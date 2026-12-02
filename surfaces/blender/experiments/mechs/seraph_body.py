"""SERAPH's upper body (concept sheet images/30.webp; the operator's markup images/32.webp, 33.webp): the torso, the
head, the pauldrons and the arms, built mass first (massing.py) from the numbers in seraph_form.py. One function a
part; each takes the frame it stands in (4x4, to the world) and returns its objects. Metres at the sheet's 9.8 m.

Order of the build, which seraph.py follows and can stop after any step of (SERAPH_STAGE):
  volume   upper_mass, helmet_mass, pauldron_mass: the solid masses alone, to be read as weight against the hero and
           rear silhouettes
  recess   head_recess: the well cut into the mass's top, the helmet set in it
  plates   torso_plates, helmet_plates, pauldron_plates: the masses' surfaces split along the operator's lines
  full     shoulder_bearing, arm (joints.fork_elbow), forearm (the plated housing), fist (hands.fist), the forearm
           weapons, cooling, abdomen, underside, periscopes, and detail (surface.py on the plates)
"""
import math

import bpy
from mathutils import Matrix, Vector

import massing as MS
import mechlib as M
import seraph_form as SF

T = Matrix.Translation
CORE = "gunmetal"
COLLAR = (0.76, 0.64, 0.95)      # the elbow collar under the forearm's plates, at the elbow's scale 1


def mat4(m):
    return Matrix([list(r) for r in m])


_CURTAINS = {}


def curtains(lines, world):
    """[(massing.Curtain, pixel)] for a plate's `lines` ([(traced line's tag, shift in pixels, reference pixel's
    tag)], seraph_form) in a mass whose frame to the world is `world`: the hero camera's sight curtains."""
    out = []
    for tag, shift, ref in lines:
        key = (tag, shift, tuple(round(v, 6) for row in world for v in row))
        if key not in _CURTAINS:
            _CURTAINS[key] = MS.Curtain(SF.cameras()["hero"], SF.traced(tag), world, shift)
        out.append((_CURTAINS[key], SF.PX[ref]))
    return out


def _plates(prefix, mass, specs, cutters=(), flip=False):
    out = []
    for name, keep, proud, wall, chamfer, lines in specs:
        obj = MS.plate(f"{prefix}.{name}", mass, SF.mirrored(keep) if flip else keep, proud, wall, cutters=cutters, bevel=chamfer, curtains=curtains(lines, mass.matrix_world))
        if obj:
            out.append(obj)
    return out


def upper_mass(frame, mat="khaki"):
    """Hero and rear views: chest, shoulders and cowl as ONE closed, rounded mass (seraph_form.TORSO). The sternum is
    its foremost point, low; the face above it recedes to the cowl. Returns the mass (uncarved)."""
    return MS.solid("Torso.mass", *SF.loft(SF.TORSO), frame, mat, levels=0)


def helmet_mass(frame, mat="khaki"):
    """COCKPIT / SENSOR CLUSTER inset: the helmet as a faceted shell of eight sides, wider than it is tall
    (seraph_form.HELM), in the helmet's frame. Not subdivided: its facets are the concept's."""
    return MS.solid("Helmet.mass", *SF.loft(SF.HELM, n=SF.HELM_N, crown=0.2), frame @ T(SF.HELMET["at"]), mat, levels=0)


def pauldron_mass(frame, side, mat="khaki"):
    """Hero and rear views: a pauldron as a closed mass (seraph_form.PAULDRON), canted, its crown inboard. The right
    one is the left's cage mirrored, in a frame that is a rotation (brokkr_kitbash.cut refuses a mirrored object)."""
    pts, faces = SF.loft(SF.PAULDRON["rings"])
    if side > 0:
        pts, faces = pts * [-1.0, 1.0, 1.0], [tuple(reversed(f)) for f in faces]
    return MS.solid(f"Pauldron{'L' if side < 0 else 'R'}.mass", pts, faces, frame @ mat4(SF.pauldron_frame(side, proper=True)), mat, levels=0)


def head_recess(frame):
    """COCKPIT inset: the well the head sits in, cut into the top of the mass and open to the front. The cutter."""
    return MS.ellipsoid("Recess.cut", SF.RECESS["at"], SF.RECESS["r"], frame)


def shoulder_cut(frame, side):
    """The bore a shoulder's bearing passes through in the flank and the pauldron's inner plate. The cutter."""
    x, y, z = SF.SHOULDER
    return MS.drum(f"Shoulder{'L' if side < 0 else 'R'}.cut", (side * (x - 0.1), y, z), (1, 0, 0), 0.6, 1.6, frame)


def torso_plates(mass, cutters):
    """Hero view and the operator's two chest lines: the mass's surface split as the concept's breast is
    (seraph_form.torso_plates): the centre plate, whose edges are her two lines as the hero camera draws them
    (massing.Curtain); one big breast plate a side; heavy lower blocks under it; a deep side block and a periscope
    yoke lapped over it. Each a shell of its own, at its own depth, with a chamfered wall (massing.plate)."""
    return _plates("Torso", mass, SF.torso_plates(), cutters)


def helmet_plates(mass, cutters=()):
    """COCKPIT inset: the faceted helmet's crown panels (the centre one between her chest lines run on over the
    head), cheeks and nape over its dark core, and the brow: a heavy plate from the crown's front edge out over the
    visor slit, its lower edge level."""
    out = _plates("Helmet", mass, SF.helmet_plates(), cutters)
    b = M.Build("Helmet.Brow", None, mass.matrix_world)
    b["khaki"].hull(SF.BROW, mirror=True)
    return out + b.done(bevel=0.03)


def visor(frame):
    """COCKPIT inset: the slit under the brow. Returns (the cutter, the two amber eyes and the jaw as objects)."""
    hf = frame @ T(SF.HELMET["at"])
    cut = MS.slab("Visor.cut", SF.VISOR["at"], SF.VISOR["size"], hf)
    if "amber_eye" not in M.MATS:
        M.material("amber_eye", (0.02, 0.01, 0.0), 0.0, 0.3, emission=((1.0, 0.3, 0.04), 1.2))
    z = SF.VISOR["at"][2]
    b = M.Build("Face", None, hf)
    b[CORE].box(T((0, 0.36, z)), (0.96, 0.1, 0.3))                   # the dark face behind the slit
    for s in (-1, 1):
        b["amber_eye"].box(T((s * 0.24, 0.43, z)) @ Matrix.Rotation(math.radians(-s * 12), 4, "Y"), (0.17, 0.04, 0.035))
        b[CORE].box(T((s * 0.36, 0.4, z - 0.2)), (0.2, 0.3, 0.2))
    b[CORE].box(T((0, 0.44, z - 0.2)), (0.3, 0.3, 0.18))
    return cut, b.done()


def pauldron_plates(mass, side, cutters=()):
    """Hero and rear views, the operator's pauldron line (left) and battery line (right): the pauldron's mass split
    into a deep shell of lapped plates (seraph_form.pauldron_plates). The big outer plate's front edge is her line
    as the hero camera draws it; lames lap under it down over the upper arm; the left shoulder carries the shield
    before the line, the right's mouth is open for the battery."""
    return _plates(f"Pauldron{'L' if side < 0 else 'R'}", mass, SF.pauldron_plates(side), cutters, flip=side > 0)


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
    (objects, the forearm's frame: origin at the elbow, y down the forearm, z its upper side; the elbow's scale).
    A ram that does not fit is not drawn (jointlib.Rig.drive)."""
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
    rig = J.Rig(f"Elbow{tag}", frame @ origin @ Matrix.Scale(K, 4), 0.0, max(62.0, bend + 5))        # the library elbow's own range: it only flexes
    joints.fork_elbow(rig, bend, collar=COLLAR, collar_mat=CORE)        # the collar is the forearm's dark core: forearm() plates it
    rig.done()
    print(f"ARM {tag}: elbow bend {bend:.1f}, scale {K:.2f}", flush=True)
    # the upper arm's armour: a rounded mass round the spine, split front from flank
    rings = [(0.25 * K, 0.36 * K, 0.4 * K, 0.36 * K, 0.0, 3.2), (0.7 * K, 0.42 * K, 0.46 * K, 0.4 * K, 0.0, 3.2), (1.15 * K, 0.4 * K, 0.42 * K, 0.38 * K, 0.0, 3.0)]
    mass = MS.solid(f"UpperArm{tag}.mass", *SF.loft(rings, crown=0.1), frame @ origin, CORE, levels=1)
    out = [mass]
    for name, keep, proud in (("Front", SF.band("y", 0.05) + SF.band("z", 0.3 * K, 1.2 * K), 0.07), ("Out", SF.band("y", None, 0.0) + SF.band("z", 0.2 * K, 1.1 * K) + (SF.band("x", None, 0.05) if side < 0 else SF.band("x", -0.05)), 0.05),
                              ("Rear", SF.band("y", None, -0.05) + SF.band("z", 0.45 * K, 1.25 * K) + (SF.band("x", 0.1) if side < 0 else SF.band("x", None, -0.1)), 0.03)):
        out.append(MS.plate(f"UpperArm{tag}.{name}", mass, keep, proud, 0.07))
    fore = Matrix((x, f, x.cross(f))).transposed().to_4x4()
    fore.translation = elbow
    return out, frame @ fore, K


def forearm(fore, side, K):
    """Hero view, both arms; LEFT FOREARM inset: the forearm as a plated housing. `fore`: origin at the elbow, y down
    the forearm, z its upper side. The elbow's collar (COLLAR, dark) is the core; on each of its four faces stand
    plates of their own, lapped toward the wrist, the corners between them open to the core: two along the top, two
    inboard, one under, and outboard the deep block of the hero view's left forearm with a smaller plate stepped on
    it; a ribbed cuff at the wrist. Returns (objects, the wrist's y, the sign of the frame's x that is outboard)."""
    tag = "L" if side < 0 else "R"
    ob = 1 if (fore.to_3x3() @ Vector((1, 0, 0))).x * side > 0 else -1
    a, c, y0, y1 = 0.5 * COLLAR[0] * K, 0.5 * COLLAR[1] * K, 0.08 * K, 1.03 * K
    F = M.frame_at
    b = M.Build(f"Forearm{tag}", None, fore)
    k, d = b["khaki"], b[CORE]
    k.prism(F((0, y0 + 0.28 * K, c + 0.04), (0, 0, 1), (0, 1, 0)), M.rect(0.82 * K, 0.52 * K, 0.1), 0.14, 0.05)                         # top, by the elbow
    k.prism(F((0, y0 + 0.70 * K, c + 0.01), (0, 0, 1), (0, 1, 0)), M.rect(0.72 * K, 0.46 * K, (0.12, 0.12, 0.03, 0.03)), 0.1, 0.04)     # lapped under it, toward the wrist
    k.prism(F((ob * (a + 0.02), y0 + 0.5 * K, 0.0), (ob, 0, 0), (0, 1, 0)), M.rect(0.72 * K, 0.84 * K, 0.1), 0.3, 0.08, 0.9)            # the outboard block
    k.prism(F((ob * (a + 0.32), y0 + 0.48 * K, 0.0), (ob, 0, 0), (0, 1, 0)), M.rect(0.44 * K, 0.5 * K, 0.07), 0.09, 0.035)              # stepped on it
    k.prism(F((-ob * (a + 0.04), y0 + 0.27 * K, 0), (-ob, 0, 0), (0, 1, 0)), M.rect(0.68 * K, 0.5 * K, 0.09), 0.12, 0.05)               # inboard, by the elbow
    k.prism(F((-ob * (a + 0.01), y0 + 0.69 * K, 0), (-ob, 0, 0), (0, 1, 0)), M.rect(0.6 * K, 0.44 * K, 0.07), 0.09, 0.04)               # lapped under it
    k.prism(F((0, y0 + 0.44 * K, -c - 0.02), (0, 0, -1), (0, 1, 0)), M.rect(0.7 * K, 0.8 * K, 0.09), 0.09, 0.04)                        # under
    d.lathe(F((0, y1, 0), (0, 1, 0), (0, 0, 1)), [(0, 0), (0.3 * K, 0), (0.3 * K, 0.05), (0.26 * K, 0.07), (0.26 * K, 0.12), (0.3 * K, 0.14), (0.3 * K, 0.19), (0.22 * K, 0.22), (0, 0.22)], 28)
    return b.done(), y1 + 0.2, ob


def fist(fore, side, at, curl=72.0, scale=1.0):
    """Rear view and the hero view's right arm: the hand at the wrist, the joints library's SERAPH fist
    (hands.fist), hanging on down the forearm from `at` (the forearm's frame), its palm turned inboard."""
    import jointlib as J
    import hands
    ob = 1 if (fore.to_3x3() @ Vector((1, 0, 0))).x * side > 0 else -1
    z, y = Vector((0, -1, 0)), Vector((-ob, 0, 0))
    m = Matrix((y.cross(z), y, z)).transposed().to_4x4()
    m.translation = Vector(at)
    rig = J.Rig(f"Hand{'L' if side < 0 else 'R'}", fore @ m @ Matrix.Scale(scale, 4), 0.0, 100.0)
    hands.fist(rig, curl)
    return rig.done()


def underside(frame):
    """Hero view, under the breast: what the camera sees from below is not a plate. A slatted block under the lip,
    between the two lower breast blocks; a jowl block a side hung under the outer lower block; three lames stepping
    up and back from the lip to the abdomen; two fat conduits a side from under the sternum out to the armpit;
    two struts from the abdomen's column up to the chest's floor."""
    b = M.Build("Underside", None, frame)
    k, d, m = b["khaki"], b[CORE], b["machine"]
    k.hull([(0.44, 2.16, 0.02), (0.38, 2.2, -0.42), (0.44, 1.5, 0.0), (0.36, 1.56, -0.5), (0.3, 2.26, -0.2)], mirror=True)                       # the block under the lip
    for j in range(4):
        d.box(T((0, 2.235 - 0.012 * j, -0.08 - 0.09 * j)), (0.5, 0.05, 0.035))
    for s in (-1, 1):
        k.hull([(s * x, y, z) for x, y, z in ((0.62, 1.95, 0.0), (0.7, 1.9, -0.34), (1.3, 1.5, 0.0), (1.24, 1.5, -0.3), (0.62, 1.2, 0.0), (0.7, 1.24, -0.4), (1.4, 0.9, 0.05), (1.3, 0.95, -0.26))])   # the jowl
        k.hull([(s * x, y, z) for x, y, z in ((1.36, 1.3, 0.3), (1.5, 1.2, -0.02), (1.7, 0.5, 0.42), (1.72, 0.55, 0.1), (1.36, 0.6, 0.3), (1.45, 0.62, 0.02))])                                # and the block behind it, under the armpit
    for j, (y, z, w) in enumerate(((1.42, -0.16, 1.5), (1.06, -0.3, 1.3), (0.72, -0.44, 1.1))):
        (k if j == 0 else d).prism(M.frame_at((0, y, z), (0, 0.35, -1), (0, 1, 0)), M.rect(w, 0.46, 0.1), 0.1, 0.035)                              # the lames
    for s in (-1, 1):
        m.rod((s * 0.3, 0.55, -0.02), (s * 0.5, 1.25, -0.2), 0.05)
        d.rod((s * 0.3, 0.55, -0.02), (s * 0.4, 0.9, -0.11), 0.085)
        d.cylinder(M.frame_at((s * 0.5, 1.25, -0.2), (1, 0, 0)), 0.1, 0.16, 16)
    out = b.done()
    for s in (-1, 1):
        for j, (r, ya, yb) in enumerate(((0.12, 1.15, 0.7), (0.09, 0.85, 0.45))):
            M.hose(f"Conduit{s}{j}", frame @ Vector((s * 0.3, ya, -0.26 - 0.06 * j)), (s * 1.0, 0, -0.5), frame @ Vector((s * (1.22 - 0.1 * j), yb, 0.3)), (s * 0.2, 0, -1), r, sag=0.0, mat=CORE)
    return out


def detail():
    """The detail pass, by surface.py on the plates (its Skin reads a massing plate's own face): the 03 and the
    wings on the centre plate with two sunk panels above them, the mark on the left side block, panel lines, a
    hatch and an access port on the breast plates, bolt rows inside the rims, gills in the lower blocks and in the
    pauldrons' outer plates, the roundel on the left pauldron's shield, bitten lower edges. Each feature is tried on
    its own: one that misses its plate is reported, not drawn. Returns (made, failed)."""
    import surface as S
    S.materials()
    made, failed = [0], []

    def on(plate, steps):
        if plate not in bpy.data.objects:
            failed.append(f"{plate}: no such plate")
            return
        skin = S.Skin(plate)
        for label, step in steps:
            try:
                step(skin)
                made[0] += 1
            except Exception as error:      # a ray that misses, a rim too short: say so and go on
                failed.append(f"{plate} {label}: {type(error).__name__} {error}")
        try:
            lost = skin.prune()
            if lost:
                failed.append(f"{plate}: {lost} cutters fall where the plate is cut away (a well, a bore); left out")
            skin.commit()
        except BaseException as error:
            failed.append(f"{plate} commit: {type(error).__name__} {error}")

    fwd = (0, -1, 0)
    ray = lambda x, z: ((x, 4.0, z), fwd)                                                       # noqa: E731  a ray at the torso's front

    def middle(s):
        """A frame on the plate's face nearest the middle of its points, upright."""
        at = sum((v.co for v in s.bm.verts), Vector()) / len(s.bm.verts)
        return S._frame(*s.nearest(at), (0, 0, 1))

    def rim(k, spacing=0.24):
        return (f"bolts on rim {k}", lambda s: S.bolt_row(s, S.along(s, ("rim", k), spacing=spacing, offset=0.07, margin=0.1), r=0.018))

    on("Torso.Centre", [("03", lambda s: S.numeral(s, s.at(*ray(0.0, 0.74)), "03", 0.24, "marking_fresh")),
                        ("wings", lambda s: S.emblem(s, s.at(*ray(0.0, 0.42)), "wings", 0.2)),
                        ("inset low", lambda s: S.inset(s, s.at(*ray(0.0, 1.22)), (0.3, 0.13))),
                        ("inset high", lambda s: S.inset(s, s.at((0, 3.0, 4.0), (0, -0.55, -1)), (0.3, 0.13))),
                        ("line", lambda s: S.panel_line(s, ("line", (-0.4, 4, 1.0), (0.4, 4, 1.0), fwd), gap=0.025)), rim(0), rim(1)])
    for tag, sx in (("L", -1), ("R", 1)):
        mark = (lambda s, sx=sx: S.hatch(s, s.at(*ray(sx * 0.78, 0.86)), (0.34, 0.24))) if sx < 0 else (lambda s, sx=sx: S.access_port(s, s.at(*ray(sx * 0.8, 0.9)), 0.08))
        on(f"Torso.Breast{tag}", [("line", lambda s, sx=sx: S.panel_line(s, ("line", (sx * 0.5, 4, 1.2), (sx * 1.25, 4, 1.02), fwd), gap=0.022)), ("hatch" if sx < 0 else "port", mark),
                                  rim(0, 0.3), rim(1, 0.3), ("dings", lambda s, sx=sx: S.edge_dings(s, ("rim", 0), count=6, seed=3 + sx))])
        block = (lambda s, sx=sx: S.numeral(s, s.at(*ray(sx * 1.72, 1.02)), "8", 0.3, "marking_fresh")) if sx < 0 else (lambda s, sx=sx: S.access_port(s, s.at(*ray(sx * 1.7, 1.0)), 0.07))
        on(f"Torso.SideBlock{tag}", [("mark", block), rim(0, 0.3)])
        on(f"Torso.LowerOut{tag}", [("gills", lambda s, sx=sx: S.vent_slots(s, S.along(s, ("line", (sx * 1.2, 4, 0.52), (sx * 1.62, 4, 0.72), fwd), count=3, turn=90), 0.2, 0.035))])
        px = sx                                                                                 # the pauldron's outboard x in its own frame
        on(f"Pauldron{tag}.Outer", [("gills", lambda s, px=px: S.vent_slots(s, S.along(s, ("line", (px * 3, 0.5, 0.1), (px * 3, 0.5, -0.3), (-px, 0, 0)), count=2, turn=90), 0.26, 0.04)),
                                    ("line", lambda s, px=px: S.panel_line(s, ("line", (px * 3, 0.75, -0.42), (px * 3, -0.4, -0.42), (-px, 0, 0)), gap=0.022)), rim(0, 0.3),
                                    ("dings", lambda s: S.edge_dings(s, ("rim", 1), count=7, seed=5))])
    on("PauldronL.Shield", [("roundel", lambda s: S.emblem(s, middle(s), "roundel", 0.36)), rim(0, 0.26), rim(1, 0.26)])
    print(f"DETAIL: {made[0]} features made, {len(failed)} failed" + "".join("\n  DETAIL FAILED " + f for f in failed), flush=True)
    return made[0], failed


def cooling(frame, top=3.5, foot=0.42, half=0.78, width=0.95, depth=0.8, y=-1.02):
    """REAR COOLING ASSEMBLIES inset and the rear view: two tall housings on the back, each a slab-walled box with a
    stepped cap, its rear face a deep frame round a bank of vertical fins, a U of pipe under its foot. `top` is the
    caps' top in the torso's frame: the figure's highest point. The fin bank runs nearly the housing's whole height
    (the rear view: 3 m of fins between a low sill and a low lintel)."""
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
        k.box(at @ T((0, -depth / 2 + 0.04, 0.17)), (width, 0.08, 0.24))                                  # the frame's sill
        k.box(at @ T((0, -depth / 2 + 0.04, h - 0.32)), (width, 0.08, 0.24))                             # and lintel
        n = 13
        for i in range(n):
            x = (i - (n - 1) / 2) * (width - 2 * wall - 0.06) / (n - 1)
            d.box(at @ T((x, -depth / 2 + 0.2, h / 2 - 0.07)), (0.018, 0.3, h - 0.72))
        d.box(at @ T((0, 0.0, h / 2)), (width - 2 * wall, depth - 0.3, h - 0.3))                        # the core behind the fins
        for j in range(7):
            d.box(at @ T((0, -depth / 2 + 0.08, 0.5 + j * (h - 1.1) / 6)), (width - 2 * wall, 0.04, 0.04))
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
