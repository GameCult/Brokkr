"""CHIMERA's parts (concept sheet images/34.webp), built mass first (massing.py) from the numbers in chimera_form.py.
One function a part; each names the view or inset it is drawn from, takes the frames it stands in and returns its
objects. Metres at the sheet's 12.8 m. chimera.py assembles them on the kit skeleton and freezes each when done.

Order (mech-pass2-common): the left pauldron first, as one closed mass, then its floor and hollow, then its plates;
the torso and the head the same way; then the cannon (weapons_ballistic.chimera_cannon_120, one rigid assembly),
the left arm, the legs.

  hang(objects, host)            parents finished objects to a kit part where they stand, so a pose carries them
  on(name, host, frame)          a mechlib.Build drawn in a world frame and carried by a kit part
  pauldron_mass / pauldron_hollow / pauldron_plates / pauldron_cooling / pauldron_detail
  torso_mass / head_recess / torso_plates / helmet / stack / rear_cooling / radiator
  upper_arm / forearm / fist     the left arm's armour on its kit links
  hip / thigh / knee / shin / foot / pelvis
"""
import math

import bpy
from mathutils import Matrix, Vector

import chimera_form as CF
import massing as MS
import mechlib as M
import seraph_form as SF

T = Matrix.Translation
F = M.frame_at
CORE, P = "gunmetal", "khaki"
band = SF.band


def mat4(m):
    return Matrix([list(r) for r in m])


def hang(objects, host):
    """Finished objects parented to a kit part where they stand: the part's pose carries them from then on."""
    M.update()
    inv = host.matrix_world.inverted()
    for o in objects:
        if o is None or o.parent is not None:
            continue
        world = o.matrix_world.copy()
        o.parent = host
        o.matrix_parent_inverse = Matrix.Identity(4)
        o.matrix_basis = inv @ world
    return objects


def on(name, host, frame=None):
    """A Build drawn in a frame of the world (default: the world's own axes) and carried by a kit part."""
    M.update()
    return M.Build(name, host, host.matrix_world.inverted() @ (Matrix(frame) if frame is not None else Matrix.Identity(4)))


def limb(a, b, forward=(0, 1, 0)):
    """A frame at a, its z toward b, its y as near `forward` as that allows."""
    return F(a, Vector(b) - Vector(a), forward)


def _plates(prefix, mass, specs, cutters=(), mat=P):
    out = []
    for name, keep, proud, wall, chamfer in specs:
        obj = MS.plate(f"{prefix}.{name}", mass, keep, proud, wall, mat=mat, cutters=cutters, bevel=chamfer)
        if obj:
            out.append(obj)
    return out


def _core(mass, shrink, cutters, name):
    """What is left of a mass under its plates: its surface drawn in `shrink`, dark, carved by `cutters`."""
    for v in mass.data.vertices:
        v.co -= v.normal * shrink
    M.assign(mass, CORE)
    if cutters:
        MS.carve(mass, cutters)
    mass.name = name
    return mass


# --- the left pauldron ----------------------------------------------------------------------------------------------------

PAULDRON_FLOOR = -1.80          # the shell's flat floor, in the pauldron's frame


def pauldron_frame():
    return T(CF.PAULDRON["at"])


def pauldron_mass(mat=P):
    """Hero, front, rear and left side views; LEFT SHOULDER ARMOR inset: the pauldron as ONE closed, rounded mass
    (chimera_form.PAULDRON): 3.7 m across, 3.9 m tall, 3.7 m deep, its crest inboard by the head and the figure's
    top, its outer face falling to a vertical flank. Returns the mass, uncut."""
    return MS.solid("Pauldron.mass", *CF.shifted(CF.PAULDRON["rings"]), pauldron_frame(), mat, levels=0)


def pauldron_hollow():
    """Hero view (the camera looks up into it) and the left side view: the shell's flat floor and the hollow the
    shoulder stands in. The cutters: a slab under the floor, an ellipsoid open to it."""
    fr = pauldron_frame()
    return [MS.slab("Pauldron.floor", (0, 0, PAULDRON_FLOOR - 1.0), (6.0, 6.0, 2.0), fr), MS.ellipsoid("Pauldron.hollow", (-0.1, 0.0, PAULDRON_FLOOR), (1.35, 1.4, 1.25), fr)]


def pauldron_plates(mass, cutters=()):
    """Hero view and the LEFT SHOULDER ARMOR inset: the mass's surface split as the concept splits it, few plates and
    big, each at its own depth. Inboard is +x here. The tall front slab beside the head, a lame under it; the outer
    dome plate that carries the 03, parted from the slab by a seam down the front, and its upper plate over the
    shoulder of the shell; between slab and dome, over the crest, a sunk band (the louvres' strap); a second, prouder
    layer on the outer flank and rear quarter, its front edge raked (the hero view's right edge); a skirt lame under
    the dome; a rear plate round the cooling housing; the inner wall."""
    fl = band("z", PAULDRON_FLOOR + 0.02)
    rake = [((0.0, 0.94, 0.34), 0.80)]                              # the outer layer's front edge, leaning back as it rises
    specs = [("Front", band("x", 0.50) + band("y", 0.45) + band("z", -1.12), 0.17, 0.20, 0.07),
             ("FrontLame", band("x", 0.58) + band("y", 0.50) + band("z", None, -1.00) + fl, 0.04, 0.14, 0.05),
             ("Dome", band("x", None, 0.36) + band("y", -0.50) + band("z", -1.22, 0.42), 0.08, 0.16, 0.06),
             ("DomeTop", band("x", None, -0.86) + band("y", -0.50) + band("z", 0.50), 0.11, 0.16, 0.06),
             ("Band", band("x", -0.78, 0.30) + band("z", 0.50) + band("y", -1.0), -0.03, 0.10, 0.03),
             ("Flank", band("x", None, -0.78) + band("z", -1.46, 0.92) + rake, 0.24, 0.16, 0.07),
             ("Skirt", band("x", None, 0.44) + band("y", -0.70) + band("z", None, -1.10) + fl, -0.02, 0.12, 0.04),
             ("Rear", band("x", None, 0.95) + band("y", None, -0.68) + band("z", -1.30), 0.04, 0.12, 0.05),
             ("Inner", band("x", 1.22) + band("y", None, 0.38) + fl, 0.03, 0.10, 0.04)]
    return _plates("Pauldron", mass, specs, cutters)


def radiator(b, at, w, h, depth, bars=11, posts=3, mat=P):
    """REAR COOLING ASSEMBLY inset: a radiator in a heavy frame, drawn on `at` (z out of its face, y up): a slab
    housing `depth` deep, a thick rim with clipped corners round a sunk bank of `bars` horizontal fins behind `posts`
    upright bars, a sill block under it."""
    k, d, m = b[mat], b[CORE], b["machine"]
    k.prism(at @ T((0, 0, -depth)), M.rect(w, h, 0.12 * w), depth - 0.02, 0.04)
    rim = 0.13 * w
    for sx in (-1, 1):
        k.box(at @ T((sx * (w / 2 - rim / 2), 0, 0.05)), (rim, h, 0.16))
    for sy in (-1, 1):
        k.box(at @ T((0, sy * (h / 2 - rim / 2), 0.05)), (w, rim, 0.16))
    d.box(at @ T((0, 0, -0.06)), (w - 2 * rim, h - 2 * rim, 0.1))
    ih = h - 2 * rim
    for i in range(bars):
        m.box(at @ T((0, (i + 0.5) * ih / bars - ih / 2, 0.02)) @ Matrix.Rotation(math.radians(20), 4, "X"), (w - 2 * rim, 0.022, 0.11))
    for j in range(posts):
        d.box(at @ T(((j + 1) * (w - 2 * rim) / (posts + 1) - (w - 2 * rim) / 2, 0, 0.07)), (0.03, ih, 0.05))
    k.box(at @ T((0, -h / 2 - 0.1, -0.3 * depth)), (0.7 * w, 0.24, 0.6 * depth))
    return b


def pauldron_cooling(host):
    """Rear view and the REAR COOLING ASSEMBLY inset's left edge: the cooling / ammunition housing in the pauldron's
    rear, a framed radiator standing out of the shell's back."""
    (cx, cy, cz), (w, dp, h) = CF.PAULDRON_COOLING
    b = on("PauldronCooling", host)
    radiator(b, F((cx, cy - dp / 2, cz), (0, -1, 0), (0, 0, 1)), w, h, dp)
    return b.done()


def pauldron_detail():
    """Hero view: the 03 on the dome plate, a louvre high on it (the inset's vent), panel lines and bolt rows.
    surface.py on the plates; a feature that misses is reported, not drawn."""
    import surface as S
    S.materials()
    made, failed = 0, []

    def on_plate(plate, steps):
        nonlocal made
        if plate not in bpy.data.objects:
            failed.append(f"{plate}: no such plate")
            return
        skin = S.Skin(plate)
        for label, step in steps:
            try:
                step(skin)
                made += 1
            except Exception as error:
                failed.append(f"{plate} {label}: {type(error).__name__} {error}")
        try:
            skin.prune()
            skin.commit()
        except BaseException as error:
            failed.append(f"{plate} commit: {type(error).__name__} {error}")

    back, inb = (0, -1, 0), (1, 0, 0)
    on_plate("Pauldron.Dome", [("03", lambda s: S.numeral(s, s.at((-0.6, 5.0, -0.25), back), "03", 0.55, "marking_fresh")),
                                                              ("line", lambda s: S.panel_line(s, ("line", (0.2, 5.0, -0.8), (-1.6, 5.0, -0.8), back), gap=0.03))])
    on_plate("Pauldron.Front", [("line", lambda s: S.panel_line(s, ("line", (0.6, 5.0, 0.35), (1.6, 5.0, 0.35), back), gap=0.03)),
                                ("inset", lambda s: S.inset(s, s.at((1.1, 5.0, -0.55), back), (0.5, 0.3)))])
    on_plate("Pauldron.Band", [("louvres", lambda s: S.vent_slots(s, S.along(s, ("line", (-0.25, 5.0, 0.95), (-0.25, 5.0, 0.6), back), count=4, turn=90), 0.36, 0.06))])
    on_plate("Pauldron.DomeTop", [("louvre", lambda s: S.vent_slots(s, S.along(s, ("line", (-1.3, 5.0, 0.95), (-1.9, 5.0, 0.8), back), count=3, turn=90), 0.4, 0.05))])
    on_plate("Pauldron.Flank", [("03", lambda s: S.numeral(s, s.at((-5.0, -0.5, -0.3), inb), "03", 0.42, "marking_fresh")),
                                ("gills", lambda s: S.vent_slots(s, S.along(s, ("line", (-5.0, -0.9, 0.3), (-5.0, -0.3, 0.3), inb), count=3, turn=90), 0.3, 0.045))])
    print(f"DETAIL pauldron: {made} features made, {len(failed)} failed" + "".join("\n  DETAIL FAILED " + f for f in failed), flush=True)
    return made, failed


# --- the torso and the head -----------------------------------------------------------------------------------------------

def torso_frame():
    return T(CF.TORSO["at"])


def torso_mass(mat=P):
    """Front and side views: the torso as one compact, hunched mass (chimera_form.TORSO): fullest at the breast, 2.4 m
    before the waist's axis, drawn in to the waist below and to a collar above."""
    return MS.solid("Torso.mass", *CF.shifted(CF.TORSO["rings"]), torso_frame(), mat, levels=1)


def head_recess():
    """COCKPIT / SENSOR VISOR inset: the well the head is sunk in, cut into the top of the torso and open forward."""
    at = Vector(CF.HEAD["at"]) - Vector(CF.TORSO["at"])
    return MS.ellipsoid("Recess.cut", (at.x, at.y + 0.25, at.z - 0.05), (0.95, 1.35, 0.95), torso_frame())


def torso_plates(mass, cutters=()):
    """Hero and front views: the breast plate with its emblem, a belly plate under it drawn in to the waist, a cheek
    plate each side wrapping to the flank, the collar round the head's well, the back."""
    specs = [("Breast", band("x", -0.80, 0.80) + band("y", 0.90) + band("z", 1.02, 2.42), 0.15, 0.18, 0.06),
             ("Belly", band("x", -0.72, 0.72) + band("y", 0.70) + band("z", 0.12, 0.94), 0.06, 0.14, 0.05),
             ("Collar", band("z", 2.52) + band("y", -0.70), 0.16, 0.16, 0.06),
             ("Back", band("y", None, -0.85) + band("z", 0.50), 0.04, 0.12, 0.04)]
    for tag, s in (("R", 1), ("L", -1)):
        x = (lambda lo, hi=None: band("x", lo, hi)) if s > 0 else (lambda lo, hi=None: band("x", None if hi is None else -hi, -lo))
        specs += [(f"Cheek{tag}", x(0.90) + band("y", 0.25) + band("z", 0.78, 2.30), 0.10, 0.16, 0.06),
                  (f"Flank{tag}", x(1.00) + band("y", -0.80, 0.16) + band("z", 0.60, 2.30), 0.04, 0.12, 0.04)]
    return _plates("Torso", mass, specs, cutters)


def helmet(host):
    """COCKPIT / SENSOR VISOR inset and the hero view: a low, wide helmet sunk in the collar. A faceted mass, a crown
    plate over it, a heavy brow whose lower edge is the visor's top, the visor a dark slit with an amber strip, a jaw
    block with two slots under it, cheek plates. Returns its objects."""
    fr = T(CF.HELM["at"])
    mass = MS.solid("Helmet.mass", *CF.shifted(CF.HELM["rings"]), fr, P, levels=0)
    slit = MS.slab("Visor.cut", (0, 0.62, -0.10), (1.04, 0.7, 0.17), fr)
    out = _plates("Helmet", mass, [("Crown", band("z", 0.06), 0.07, 0.10, 0.04),
                                   ("CheekR", band("x", 0.34) + band("z", None, 0.0) + band("y", -0.3), 0.06, 0.10, 0.04),
                                   ("CheekL", band("x", None, -0.34) + band("z", None, 0.0) + band("y", -0.3), 0.06, 0.10, 0.04),
                                   ("Nape", band("y", None, -0.36) + band("z", None, 0.0), 0.03, 0.08, 0.03)])
    _core(mass, 0.02, [slit], "Helmet.core")
    if "amber_eye" not in M.MATS:
        M.material("amber_eye", (0.02, 0.01, 0.0), 0.0, 0.3, emission=((1.0, 0.42, 0.06), 6.0))
    b = M.Build("Head", None, fr)
    k, d = b[P], b[CORE]
    k.hull([(0.70, 0.30, 0.04), (0.60, 0.86, 0.02), (0.34, 0.96, 0.04), (0.62, 0.30, 0.30), (0.42, 0.74, 0.30), (0.20, 0.84, 0.26), (0.0, 1.0, 0.03), (0.0, 0.86, 0.30)], mirror=True)   # the brow
    d.box(T((0, 0.5, -0.10)), (1.0, 0.5, 0.17))                                 # the dark face behind the slit
    b["amber_eye"].box(T((0, 0.77, -0.10)), (0.62, 0.03, 0.035))
    k.hull([(0.44, 0.50, -0.22), (0.36, 0.90, -0.24), (0.40, 0.50, -0.56), (0.30, 0.84, -0.54), (0.0, 0.96, -0.24), (0.0, 0.90, -0.54)], mirror=True)                                 # the jaw
    for s in (-1, 1):
        d.box(T((s * 0.17, 0.92, -0.39)), (0.2, 0.06, 0.05))
    d.cylinder(T((0, -0.05, -0.75)), 0.5, 0.4, 24)                              # the neck ring
    b["machine"].rod((0.42, -0.2, 0.55), (0.42, -0.2, 1.25), 0.02)             # the whip aerial of the hero view
    return hang(out + [mass] + b.done(bevel=0.03), host)


def stack(host):
    """Front, rear and hero views; the REAR COOLING ASSEMBLY inset's right edge: the tall tower behind the right
    shoulder, slab walls open to the front and the rear on a ribbed dark gut, a stepped cap. It is on the torso: no
    feed crosses to the cannon."""
    (cx, cy, cz), (w, dp, h) = CF.STACK
    b = on("Stack", host, T((cx, cy, cz)))
    k, d, m = b[P], b[CORE], b["machine"]
    t = 0.14
    for sx in (-1, 1):
        k.prism(F((sx * (w / 2 - t), 0, 0), (sx, 0, 0), (0, 0, 1)), M.rect(dp, h, 0.16), t, 0.04)
    k.prism(T((0, 0, h / 2 - 0.2)), M.rect(w + 0.08, dp + 0.08, 0.1), 0.24, 0.06)
    k.box(T((0, 0, h / 2 - 0.45)), (w - 0.1, dp - 0.3, 0.3))
    k.box(T((0, 0, -h / 2 + 0.2)), (w, dp, 0.4))
    d.box(T((0, 0, 0)), (w - 2 * t - 0.04, dp - 0.36, h - 0.5))
    for j in range(9):
        z = -h / 2 + 0.6 + j * (h - 1.3) / 8
        m.box(T((0, 0, z)), (w - 2 * t - 0.02, dp - 0.26, 0.07))
    for sy in (-1, 1):
        d.rod((0.0, sy * (dp / 2 - 0.16), -h / 2 + 0.5), (0.0, sy * (dp / 2 - 0.16), h / 2 - 0.5), 0.07)
    return b.done()


def rear_cooling(host):
    """REAR COOLING ASSEMBLY inset and the rear view: the housing on the torso's back, 2 m across and 2.9 m tall,
    its rear face one framed radiator, a slatted hood over it, two fat pipes down from its foot to the waist."""
    (cx, cy, cz), (w, dp, h) = CF.COOLING
    b = on("RearCooling", host)
    radiator(b, F((cx, cy - dp / 2, cz), (0, -1, 0), (0, 0, 1)), w, h, dp, bars=17, posts=4)
    k, d = b[P], b[CORE]
    k.hull([(sx * (w / 2 + 0.04), cy + sy * dp / 2 + (0.0 if sy > 0 else -0.1), cz + h / 2 + dz) for sx in (-1, 1) for sy in (-1, 1) for dz in (0.0, 0.26 if sy > 0 else 0.1)])
    for sx in (-1, 1):
        d.cylinder(F((sx * 0.55, cy + 0.1, cz - h / 2 - 0.45), (0, 0, 1)), 0.2, 0.9, 16)
        k.box(T((sx * (w / 2 + 0.1), cy, cz)), (0.2, dp * 0.7, h * 0.6))
    return b.done()


def shoulder_r(host):
    """Front and hero views: the right shoulder's housing on the torso, round the cannon's trunnion: a block with
    clipped corners and a bearing ring on its outer face. It is the torso's; the cannon turns in it."""
    b = on("ShoulderR", host, T((0, CF.SHOULDER_Y, CF.SHOULDER_Z)))
    k, d = b[P], b[CORE]
    k.hull([(x, y, z) for x in (1.15, 2.22) for y, z in ((-0.95, -0.7), (-0.95, 0.75), (-0.5, 1.1), (0.7, 1.1), (1.15, 0.6), (1.15, -0.55), (0.6, -1.0), (-0.5, -1.0))])
    k.prism(F((1.7, 1.15, 0.0), (0, 1, 0), (0, 0, 1)), M.rect(0.8, 0.8, 0.12), 0.1, 0.04)
    d.lathe(F((2.2, 0, 0), (1, 0, 0)), [(0.95, 0), (0.95, 0.1), (0.8, 0.14), (0.8, 0.05)], 36)
    b["machine"].bolts(F((2.3, 0, 0), (1, 0, 0)), 0.87, 16, 0.035)
    return b.done(bevel=0.03)


def abdomen(host):
    """Hero and front views, under the breast: the dark waist column, three stepped drums, two struts."""
    b = on("Abdomen", host, torso_frame())
    d = b[CORE]
    for r, z0, z1 in ((0.95, -0.02, 0.2), (0.8, 0.2, 0.45), (0.9, 0.45, 0.7)):
        d.cylinder(T((0, 0.1, (z0 + z1) / 2)), r, z1 - z0, 28)
    for s in (-1, 1):
        b["machine"].rod((s * 0.75, 0.75, 0.0), (s * 0.95, 0.9, 0.85), 0.07)
    return b.done()


# --- the left arm ---------------------------------------------------------------------------------------------------------

def upper_arm(host, a, b_):
    """Hero and left side views, under the pauldron: the upper arm from the shoulder's pin to the elbow, a dark
    ribbed core with a slab each side and a drum at the elbow."""
    L = (Vector(b_) - Vector(a)).length
    b = on("UpperArmL", host, limb(a, b_))
    k, d, m = b[P], b[CORE], b["machine"]
    d.prism(T((0, 0, 0.15)), M.rect(0.9, 0.95, 0.15), L - 0.3, 0.05)
    for j in range(4):
        m.box(T((0, 0, 0.5 + j * 0.22)), (0.96, 1.0, 0.07))
    for sx in (-1, 1):
        k.prism(F((sx * 0.46, 0, L * 0.5), (sx, 0, 0), (0, 1, 0)), M.rect(0.9, L * 0.7, 0.14), 0.14, 0.05)
    k.prism(F((0, 0.48, L * 0.5), (0, 1, 0), (0, 0, 1)), M.rect(0.8, L * 0.6, 0.12), 0.13, 0.05)
    d.cylinder(F((0, 0, L), (1, 0, 0)), 0.52, 1.25, 28)
    m.cylinder(F((0, 0, L), (1, 0, 0)), 0.3, 1.36, 20)
    return b.done()


def forearm(host, a, b_):
    """Hero, front and left side views: the heavy left forearm, a block 1.9 m across and 2.3 m long. A dark core; on
    its front a big plate with a second stepped on it, an outboard block standing proud, an inboard plate, a rear
    plate, a deep cuff at the wrist. Returns (objects, the forearm's frame in the world: z down the arm, y forward)."""
    L = (Vector(b_) - Vector(a)).length
    fr = limb(a, b_)
    b = on("ForearmL", host, fr)
    k, d = b[P], b[CORE]
    d.prism(T((0, 0, 0.1)), M.rect(1.35, 1.25, 0.2), L - 0.1, 0.06)
    k.prism(F((0, 0.60, 0.50 * L), (0, 1, 0), (0, 0, 1)), M.rect(1.45, 0.86 * L, 0.2), 0.22, 0.08, 0.92)
    k.prism(F((0.1, 0.82, 0.42 * L), (0, 1, 0), (0, 0, 1)), M.rect(0.9, 0.42 * L, 0.1), 0.1, 0.04)
    k.prism(F((-0.66, 0.0, 0.52 * L), (-1, 0, 0), (0, 0, 1)), M.rect(1.3, 0.9 * L, 0.22), 0.34, 0.1, 0.88)       # outboard
    k.prism(F((-1.0, 0.05, 0.45 * L), (-1, 0, 0), (0, 0, 1)), M.rect(0.8, 0.5 * L, 0.12), 0.1, 0.04)
    k.prism(F((0.66, 0.0, 0.5 * L), (1, 0, 0), (0, 0, 1)), M.rect(1.15, 0.8 * L, 0.18), 0.16, 0.06)              # inboard
    k.prism(F((0, -0.60, 0.5 * L), (0, -1, 0), (0, 0, 1)), M.rect(1.3, 0.8 * L, 0.18), 0.14, 0.05)               # rear
    d.lathe(T((0, 0, L - 0.05)), [(0, 0), (0.62, 0), (0.62, 0.1), (0.54, 0.14), (0.54, 0.26), (0.62, 0.3), (0.62, 0.4), (0.4, 0.46), (0, 0.46)], 28)
    return b.done(bevel=0.03), fr


def fist(host, fore, at, scale=3.0, curl=74.0):
    """Hero and front views: the left fist, the joints library's (hands.fist), hanging from the wrist at `at` (the
    forearm's frame), its palm turned inboard."""
    import jointlib as J
    import hands
    z, y = Vector((0, 0, -1)), Vector((1, 0, 0))
    m = Matrix((y.cross(z), y, z)).transposed().to_4x4()
    m.translation = Vector(at)
    rig = J.Rig("HandL", Matrix(fore) @ m @ Matrix.Scale(scale, 4), 0.0, 100.0)
    hands.fist(rig, curl)
    return hang(rig.done(), host)


# --- the legs -------------------------------------------------------------------------------------------------------------

def hip(host, at, sx):
    """Hero view and the leg insets: the hip's bearing, a stepped disc on the thigh's outer side."""
    b = on(f"Hip{'L' if sx < 0 else 'R'}", host, F(at, (sx, 0, 0), (0, 0, 1)))
    b[CORE].lathe(T((0, 0, 0.35)), [(0, 0), (0.95, 0), (0.95, 0.14), (0.8, 0.2), (0.8, 0.3), (0.45, 0.36), (0.45, 0.46), (0, 0.46)], 36)
    b["machine"].bolts(T((0, 0, 0.49)), 0.87, 14, 0.04)
    return b.done()


def thigh(host, a, b_, sx):
    """Front view and LEG DETAIL insets: the thigh as a slab block. A dark core; a front plate 2 m across with a
    stepped panel and a raked lower edge, an outer plate, a rear plate; khaki throughout."""
    L = (Vector(b_) - Vector(a)).length
    b = on(f"Thigh{'L' if sx < 0 else 'R'}", host, limb(a, b_))
    k, d = b[P], b[CORE]
    d.prism(T((0, 0, 0.3)), M.rect(1.5, 1.4, 0.2), L - 0.6, 0.05)
    k.prism(F((0, 0.66, 0.47 * L), (0, 1, 0), (0, 0, -1)), M.rect(2.25, 0.74 * L, (0.3, 0.3, 0.12, 0.12)), 0.26, 0.09, 0.9)
    k.prism(F((0, 0.9, 0.38 * L), (0, 1, 0), (0, 0, -1)), M.rect(1.3, 0.34 * L, 0.1), 0.1, 0.04)
    k.prism(F((sx * 0.78, -0.05, 0.5 * L), (sx, 0, 0), (0, 0, -1)), M.rect(1.5, 0.7 * L, 0.2), 0.3, 0.1, 0.9)
    k.prism(F((-sx * 0.76, -0.05, 0.5 * L), (-sx, 0, 0), (0, 0, -1)), M.rect(1.3, 0.6 * L, 0.18), 0.12, 0.05)
    k.prism(F((0, -0.7, 0.5 * L), (0, -1, 0), (0, 0, -1)), M.rect(1.8, 0.6 * L, 0.2), 0.16, 0.06)
    return b.done(bevel=0.03)


def knee(host, at, sx):
    """Side views and LEG DETAIL insets: the knee, a great round disc each side on the pin, bolted, with a hub; a cap
    plate before it."""
    tag = "L" if sx < 0 else "R"
    b = on(f"Knee{tag}", host, T(at))
    d, m, k = b[CORE], b["machine"], b[P]
    for s in (-1, 1):
        fr = F((s * 0.74, 0, 0), (s, 0, 0), (0, 0, 1))
        (k if s == sx else d).lathe(fr, [(0, 0), (0.92, 0), (0.92, 0.14), (0.78, 0.24), (0.46, 0.26), (0.46, 0.34), (0.28, 0.38), (0, 0.38)], 36)
        m.bolts(fr @ T((0, 0, 0.24)), 0.64, 10, 0.05)
    d.cylinder(F((0, 0, 0), (1, 0, 0)), 0.74, 1.48, 32)
    k.hull([(0.72, 0.6, 0.6), (0.6, 1.05, 0.2), (0.6, 1.0, -0.45), (0.72, 0.6, -0.7), (0.0, 1.15, 0.12), (0.0, 1.05, -0.48), (0.0, 0.66, 0.72)], mirror=True)
    return b.done(bevel=0.03)


def shin(host, a, b_, sx):
    """Front view and LEG DETAIL insets: the shin, a tall front plate in two steps, side plates, a dark core with
    two bright rams down its back (the rear view's lower legs)."""
    L = (Vector(b_) - Vector(a)).length
    b = on(f"Shin{'L' if sx < 0 else 'R'}", host, limb(a, b_))
    k, d = b[P], b[CORE]
    d.prism(T((0, 0, 0.4)), M.rect(1.4, 1.2, 0.2), L - 0.6, 0.05)
    k.prism(F((0, 0.6, 0.56 * L), (0, 1, 0), (0, 0, -1)), M.rect(2.0, 0.7 * L, (0.12, 0.12, 0.3, 0.3)), 0.28, 0.1, 0.88)
    k.prism(F((0, 0.84, 0.48 * L), (0, 1, 0), (0, 0, -1)), M.rect(0.95, 0.3 * L, 0.1), 0.1, 0.04)
    for s in (-1, 1):
        k.prism(F((s * 0.7, -0.05, 0.56 * L), (s, 0, 0), (0, 0, -1)), M.rect(1.3, 0.64 * L, 0.2), 0.26 if s == sx else 0.14, 0.08, 0.9)
        b["steel"].rod((s * 0.3, -0.66, 0.3 * L), (s * 0.3, -0.72, 0.92 * L), 0.06)
        d.rod((s * 0.3, -0.64, 0.2 * L), (s * 0.3, -0.69, 0.6 * L), 0.11)
    return b.done(bevel=0.03)


def foot(host, at, sx):
    """Side views and LEG DETAIL (RIGHT) inset: a foot 3 m across and 4.6 m long, piled from blocks: an ankle housing
    with a disc each side, three stepped toe blocks forward, each with a raked nose cap, a heel block and two
    spurs. `at` is the ankle's pin; the sole is the ground."""
    tag = "L" if sx < 0 else "R"
    h = Vector(at).z
    b = on(f"Foot{tag}", host, T((at[0], at[1], 0.0)))
    k, d, m = b[P], b[CORE], b["machine"]
    d.box(T((0, 0.0, 0.5 * h + 0.15)), (1.5, 1.6, h - 0.1))
    for s in (-1, 1):
        fr = F((s * 0.75, 0, h), (s, 0, 0), (0, 0, 1))
        d.lathe(fr, [(0, 0), (0.56, 0), (0.56, 0.12), (0.4, 0.18), (0.4, 0.26), (0, 0.26)], 28)
        m.bolts(fr @ T((0, 0, 0.14)), 0.46, 8, 0.04)
    k.hull([(1.2, -0.7, 0.0), (1.2, 1.2, 0.0), (0.9, 1.2, 0.95), (0.9, -0.6, 1.05), (1.35, 0.2, 0.5)], mirror=True)                 # the instep block
    for j, x in enumerate((-0.98, 0.0, 0.98)):
        w, reach = (0.9, 2.9) if j == 1 else (0.86, 2.55)
        k.hull([(x + sxx * w / 2, y, z) for sxx in (-1, 1) for y, z in ((0.9, 0.0), (reach, 0.0), (reach, 0.3), (reach - 0.5, 0.72), (0.9, 0.86))])
        k.hull([(x + sxx * (w / 2 - 0.1), y, z) for sxx in (-1, 1) for y, z in ((reach - 0.45, 0.0), (reach + 0.28, 0.0), (reach + 0.28, 0.2), (reach - 0.1, 0.5), (reach - 0.45, 0.5))])
        d.box(T((x, 1.3, 0.92)), (w * 0.6, 0.5, 0.16))
    k.hull([(1.05, -0.5, 0.0), (1.05, -1.5, 0.0), (0.8, -1.6, 0.6), (0.8, -0.5, 0.95)], mirror=True)                                  # the heel
    for s in (-1, 1):
        k.hull([(s * 0.75 + sxx * 0.3, y, z) for sxx in (-1, 1) for y, z in ((-1.4, 0.0), (-1.95, 0.0), (-1.95, 0.22), (-1.5, 0.5))])
    return b.done(bevel=0.035)


def pelvis(host, at):
    """Front and hero views: the pelvis between the hips, a cod block before it in two steps, a rear block, a skirt
    plate over each hip."""
    b = on("PelvisArmour", host, T(at))
    k, d = b[P], b[CORE]
    d.box(T((0, 0, -0.1)), (2.1, 1.7, 1.5))
    k.hull([(0.62, 0.8, 0.45), (0.5, 1.25, 0.2), (0.42, 1.2, -1.0), (0.5, 0.8, -1.3), (0.0, 1.36, 0.1), (0.0, 1.3, -1.0)], mirror=True)
    k.prism(F((0, 1.3, -0.3), (0, 1, 0), (0, 0, 1)), M.rect(0.6, 0.7, 0.1), 0.12, 0.04)
    k.hull([(0.7, -0.8, 0.4), (0.6, -1.2, 0.2), (0.5, -1.15, -0.8), (0.6, -0.8, -1.0)], mirror=True)
    for s in (-1, 1):
        k.hull([(s * x, y, z) for x, y, z in ((0.75, 0.95, 0.55), (1.5, 0.85, 0.5), (1.6, 0.9, -0.25), (0.8, 1.05, -0.35), (0.75, 0.6, 0.6), (1.55, 0.5, 0.55))])
    return b.done(bevel=0.03)
