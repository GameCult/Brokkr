"""BREAKER's components, each built to its region or inset of the concept sheet (images/24.webp), one function per
component. A function takes a mechlib.Build and draws in its host's frame, metres at the sheet's 6.1 m: x to the
mech's right, y forward, z up. Side components are drawn for the mech's RIGHT side (outboard +x); breaker.py mirrors
them for the left.

Every component is a dark core mass (Geo hulls and prisms, "olive") under raised armour plates, and every raised plate
is its own brokkr_kitbash.shell (boxplate: a face, a chamfered skirt, a 50 mm wall), so the plates lap and step the
way the sheet's do and the surface library (surface.py) can cut into and fasten onto each. PLATES records them.

Tools here that more than one part uses (promotion candidates for mechlib):
  boxplate / plate     a raised plate as a shell from four face corners, or from a centre, a normal and a size
  slab                 a core block from two corners, its upright edges clipped

Library parts used: weapons_ballistic.breaker_cannon, weapons_forearm.breaker_housing, weapons_energy.
breaker_chest_cannon; joints.slew_hip, twin_rams_lowerleg, elbow_shroud, shoulder_ram (seated by breaker.py, sized by
the dicts below) and joints.bearing_knee, which this round added."""
import math
from mathutils import Matrix, Vector
import mechlib as M
import hardpoint as H
import weapons_ballistic
import weapons_energy
import surface as S

F, T = M.frame_at, Matrix.Translation
RX = lambda deg: Matrix.Rotation(math.radians(deg), 4, "X")  # noqa: E731
RY = lambda deg: Matrix.Rotation(math.radians(deg), 4, "Y")  # noqa: E731
RZ = lambda deg: Matrix.Rotation(math.radians(deg), 4, "Z")  # noqa: E731
X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))

# The skeleton, metres: the rear view's marked joints at 75.2 px a metre (skeleton.solve), the legs' plane at the mean
# of the hips', knees' and ankles' half spans. torso_scale: the torso and arms stand 1.07 times the rear skeleton's size
# about the waist: the hero view draws them 14% larger against the legs than the rear view does, and the rear view's own
# shoulders stand 0.1 m higher than this file's numbers; 1.07 splits the difference and fits both better. The shoulder's hinge stands inside the block, under the sheet's mark.
DIMS = dict(torso_scale=1.07, hip_z=3.36, waist_z=3.72, leg_x=1.15, arm_out=0.1, thigh=1.27, shin=1.47, ankle_z=0.62, shoulder_x=1.49, shoulder_z=4.8, shoulder_mark=0.18, upper=1.08)
# The library mechanisms at this mech's sizes.
SHOULDER_RAM = dict(block=(0.86, 1.3, 0.38), arm=(0.6, 0.6, 0.42), r=0.17, bore=0.05)
ELBOW_SHROUD = dict(shroud=(0.92, 0.84, 0.6), r=0.2, bore=0.055)
SLEW_HIP = dict(r=0.36, cap=0.31, teeth=32, pinion=0.08, pelvis=(0.5, 0.9, 0.6), thigh=0.5)
BEARING_KNEE = dict(r=0.32, width=1.0)
LOWER_LEG = dict(twin=0.38, bore=0.07, housing=(1.08, 0.98, 0.98), drum=0.22)
CHARACTER_BOX = [150, 0, 650, 170]          # the hero view's top: shoulder blocks, hood, hump, radiator housings (sheet pixels)
ARMOUR, CORE = "drab_dark", "drab_dark"    # one paint (surface.py's, matched to this sheet): the plates read by their steps and shadows, as the sheet's do
PLATES = {}                                 # shell name: {"n": outward normal, "up": up, "c": face centre, "w", "h"} in the component's frame, for detail()


def slab(g, lo, hi, ch=0.04, top=0.03):
    """A core block between two corners, its four upright edges clipped by `ch`, its top rim chamfered by `top`."""
    lo, hi = Vector(lo), Vector(hi)
    c = (lo + hi) / 2
    g.prism(T((c.x, c.y, lo.z)), M.rect(hi.x - lo.x, hi.y - lo.y, ch), hi.z - lo.z, top)
    return g


def boxplate(b, tag, bl, br, tl, tr, lift=0.07, flare=0.05, t=0.05, mat=None, _flip=False):
    """A raised armour plate as one brokkr_kitbash.shell: `bl, br, tl, tr` are the corners of its footprint on the
    mass under it, as seen from outside (so (br - bl) x (tl - bl) points out). Its face stands `lift` proud, drawn in
    from the footprint by `flare` all round: a chamfered skirt. A 4 x 4 loft (the face the middle quad, creased all
    round and pinned at its corners), walled `t` thick inward. Returns the shell's name."""
    bl, br, tl, tr = (Vector(p) for p in (bl, br, tl, tr))
    flare = min(flare, lift)            # a skirt flatter than 45 degrees folds the wall at the face's corners (count_folds: 4, at any thickness)
    n = (br - bl).cross(tl - bl).normalized()
    c = (bl + br + tl + tr) / 4

    def face(p):
        d = c - p
        return p + d.normalized() * min(flare * 1.4142, 0.45 * d.length) + n * lift
    fa, fb, fc, fd = face(bl), face(br), face(tl), face(tr)
    def foot(p, a, c):          # the face corner p set down on the footprint's edge a-c
        d = (c - a).normalized()
        return a + d * (p - a).dot(d)
    rings = [[bl, foot(fa, bl, br), foot(fb, bl, br), br], [foot(fa, bl, tl), fa, fb, foot(fb, br, tr)], [foot(fc, bl, tl), fc, fd, foot(fd, br, tr)], [tl, foot(fc, tl, tr), foot(fd, tl, tr), tr]]
    sheet = {"rings": [[list(p) for p in ring] for ring in rings], "flip": _flip,
             "creases": [{"ring": 1, "from": 1, "to": 2, "weight": 1.0}, {"ring": 2, "from": 1, "to": 2, "weight": 1.0}, {"column": 1, "from": 1, "to": 2, "weight": 1.0},
                         {"column": 2, "from": 1, "to": 2, "weight": 1.0}, *({"point": [i, j], "weight": 1.0} for i in (1, 2) for j in (1, 2))]}
    name = f"{b.name}.{tag}"
    t = min(t, 0.3 * min((fb - fa).length, (fd - fc).length, (fc - fa).length, (fd - fb).length))      # a wall thicker than a third of the face folds on itself
    for _ in range(4):
        M.shell_action(name, sheet, b, mat or ARMOUR, thickness=t, levels=1, bevel=0.008)
        if not M.FOLDED[name]:
            break
        t *= 0.6                                                                                         # the shell is rebuilt in place, thinner, until its wall is sound
    up = ((fc + fd) - (fa + fb)).normalized()
    PLATES[name] = {"n": n, "up": up, "c": (fa + fb + fc + fd) / 4, "w": ((fb - fa).length + (fd - fc).length) / 2, "h": ((fc - fa).length + (fd - fb).length) / 2}
    return name


def plate(b, tag, c, n, up, w, h, top=1.0, lean=0.0, **kw):
    """boxplate from a footprint's centre, its outward normal, its up, its width and height. `top` is the top edge's
    width as a share of w (a trapezoid), `lean` moves the top edge sideways (metres, to the plate's right)."""
    c, n, up = Vector(c), Vector(n).normalized(), Vector(up)
    up = (up - n * up.dot(n)).normalized()
    right = up.cross(n)
    return boxplate(b, tag, c - right * w / 2 - up * h / 2, c + right * w / 2 - up * h / 2, c + right * (lean - top * w / 2) + up * h / 2, c + right * (lean + top * w / 2) + up * h / 2, **kw)


def hull(g, pts, mirror=False):
    g.hull([tuple(p) for p in pts], None, mirror)
    return g


# --- torso: the hunched block ---------------------------------------------------------------------------------------------
# Origin at the waist ring, on the centre plane, sizes before DIMS["torso_scale"]. The top line, front to back and side
# to side: the hull's deck, the hood's roof (level with the shoulder blocks' roofs: the hero view's head is sunk between
# them), the hump's crest behind it, and the radiator housings behind the blocks, the highest.
DECK, HOOD, HUMP = 1.3, 1.62, 1.82        # z above the waist
BLOCK_TOP = 0.53                          # the shoulder block's roof above its hinge (the hinge is 1.08 above the waist: 1.61)

def torso(b):
    """HERO VIEW, the torso between the shoulder blocks, and COCKPIT DETAIL, CHEST WEAPONS. A hull as wide as the
    gap between the blocks; a prow run 0.6 m forward of it, blunt, its lower face undercut back to a chin; over the
    prow a glacis leaning back to the hood: a centre plate between two cheek plates that fall away to the chest
    cannon boxes at the prow's corners (weapons_energy.breaker_chest_cannon, one lamp on the mech's right, two on
    its left, as the inset has them); the hood sunk between the blocks, its roof a flat trapezoid no higher than
    the blocks' roofs, over a visor slit under a brow; a neck box each side of it. The hood's roof is the low
    middle of the top line: the blocks either side stand as high, the hump behind it (back()) higher."""
    k, d = b[CORE], b["gunmetal"]
    slab(k, (-0.8, -0.85, 0.3), (0.8, 0.72, DECK), 0.1)                                                                       # the hull: 0.2 m clear of each shoulder block, the trunnions in the gap
    for s in (-1, 1):
        d.cylinder(F((s * 0.88, 0.0, 1.08), (s, 0, 0), Z), 0.3, 0.26, 24)
        d.cylinder(F((s * 0.86, -0.5, 0.9), (s, 0, 0), Z), 0.12, 0.3, 14)
    slab(k, (-0.55, -0.6, 0.02), (0.55, 0.5, 0.32), 0.12)                                                                     # the abdomen, down to the waist ring
    hull(k, [(0.95, 0.6, 0.42), (0.95, 0.6, 1.02), (0.93, 1.3, 0.58), (0.93, 1.3, 0.86), (0.5, 1.4, 0.56), (0.5, 1.4, 0.86), (0.6, 0.5, 0.28)], mirror=True)   # the prow
    hull(k, [(0.5, 1.36, 0.84), (0.44, 0.6, DECK + 0.04), (0.93, 1.26, 0.84), (0.93, 0.6, DECK), (0.93, 0.6, 0.9)], mirror=True)   # the glacis' mass
    slab(k, (-0.5, 0.36, 0.06), (0.5, 0.98, 0.5), 0.08)                                                                       # the chin
    boxplate(b, "glacis", (0.46, 1.38, 0.86), (-0.46, 1.38, 0.86), (0.4, 0.66, DECK + 0.03), (-0.4, 0.66, DECK + 0.03), lift=0.09)
    for s, tag in ((1, "cheek_r"), (-1, "cheek_l")):
        bl, br, tl, tr = Vector((s * 0.94, 1.02, 1.06)), Vector((s * 0.5, 1.32, 0.9)), Vector((s * 0.94, 0.62, DECK)), Vector((s * 0.45, 0.64, DECK))
        boxplate(b, tag, *((bl, br, tl, tr) if s > 0 else (br, bl, tr, tl)), lift=0.07)
    plate(b, "prow", (0, 1.41, 0.71), (0, 1, 0.05), Z, 0.96, 0.26)
    for s, tag in ((1, "jaw_r"), (-1, "jaw_l")):
        plate(b, tag, (s * 0.72, 1.36, 0.6), (s * 0.12, 1, -0.1), Z, 0.4, 0.2, lift=0.05)
        plate(b, tag + "_side", (s * 0.95, 0.96, 0.72), (s, 0.04, 0), Z, 0.66, 0.5, top=1.0, lift=0.06)
    plate(b, "underjaw", (0, 1.0, 0.44), (0, 0.42, -1), Y, 1.5, 0.74, top=0.8, lift=0.06)
    plate(b, "chin", (0, 0.99, 0.27), Y, Z, 0.8, 0.34, lift=0.05)
    for s in (1, -1):                                                                                                       # the chest cannons, in the prow's corners
        gun = M.Build(f"{b.name}.ChestCannon{'R' if s > 0 else 'L'}", b.host, Matrix(b.to_host) @ T((s * 0.72, 0.74, 0.9)) @ RZ(-4 * s) @ Matrix.Scale(0.44, 4))     # let into the prow: the box's mouth stands 0.1 m behind the prow's face
        weapons_energy.breaker_chest_cannon(gun, "M", lamps=1 if s > 0 else 2, coils=2)
        gun.done()
    z0, z1 = DECK - 0.02, HOOD                                                                                              # the hood
    hull(k, [(0.54, 0.62, z0), (0.54, -0.3, z0), (0.48, 0.64, z1 - 0.04), (0.46, -0.3, z1 + 0.02), (0.36, 0.76, z0 + 0.08), (0.36, 0.76, z1 - 0.06)], mirror=True)
    d.box(T((0, 0.74, z0 + 0.17)), (0.82, 0.1, 0.13))                                                                          # the visor's pit
    b["glass"].box(T((0, 0.765, z0 + 0.17)) @ RX(-8), (0.74, 0.03, 0.1))
    boxplate(b, "hood", (0.46, 0.82, z1 - 0.05), (-0.46, 0.82, z1 - 0.05), (0.38, -0.26, z1 + 0.03), (-0.38, -0.26, z1 + 0.03), lift=0.06, flare=0.06)   # the roof, run forward as the brow
    plate(b, "sill", (0, 0.79, z0 + 0.05), (0, 1, 0.25), Z, 0.9, 0.1, lift=0.05, flare=0.03)
    for s, tag in ((1, "hood_r"), (-1, "hood_l")):
        plate(b, tag, (s * 0.51, 0.18, (z0 + z1) / 2 + 0.01), (s, 0, 0.14), Z, 0.84, z1 - z0 - 0.04, lift=0.05)
        slab(k, (s * 0.7 - 0.14, 0.12, DECK - 0.1), (s * 0.7 + 0.14, 0.56, DECK + 0.18), 0.04)                                   # the neck box
        plate(b, f"neckbox{tag[-2:]}", (s * 0.7, 0.34, DECK + 0.18), Z, Y, 0.26, 0.42, lift=0.04, flare=0.04)
        plate(b, f"neckface{tag[-2:]}", (s * 0.7, 0.56, DECK + 0.09), Y, Z, 0.26, 0.16, lift=0.03, flare=0.03)
        plate(b, f"deck{tag[-2:]}", (s * 0.66, -0.25, DECK), Z, Y, 0.26, 0.66, lift=0.04)
    return b


def back(b):
    """REAR VIEW and BACK DETAIL (radiators and power distribution), the torso's back: the hump, a block behind the
    hood whose roof climbs to the rear (the hunch: the hull is highest at its back) and carries two aerials; a back
    plate each side of an open spine, the mech's left one numbered; in the spine a ribbed power column between two
    rails, a valve block at its head, a pipe each side."""
    k, d, m = b[CORE], b["gunmetal"], b["machine"]
    z0, z1 = DECK - 0.02, HUMP
    hull(k, [(0.52, -0.24, z0), (0.52, -0.95, z0), (0.48, -0.26, HOOD), (0.46, -0.95, z1), (0.38, -1.04, z0 + 0.12), (0.38, -1.04, z1 - 0.08)], mirror=True)
    boxplate(b, "hump", (0.46, -0.3, HOOD + 0.01), (-0.46, -0.3, HOOD + 0.01), (0.44, -0.93, z1), (-0.44, -0.93, z1), lift=0.05, flare=0.05)
    plate(b, "hump_rear", (0, -1.05, (z0 + z1) / 2 + 0.06), (0, -1, 0.1), Z, 0.7, 0.34, lift=0.04)
    for s, tag in ((1, "_r"), (-1, "_l")):
        plate(b, "hump" + tag, (s * 0.51, -0.6, (z0 + HOOD) / 2 + 0.03), (s, 0, 0.1), Z, 0.6, 0.28, lean=-0.03 * s, lift=0.04)
        d.cylinder(T((s * 0.26, -0.78, z1 + 0.2)), 0.012, 0.42, 8)                                                             # the aerials
        d.cylinder(T((s * 0.26, -0.78, z1 + 0.03)), 0.03, 0.08, 10)
        plate(b, "backplate" + tag, (s * 0.58, -0.87, 0.92), (0, -1, 0), Z, 0.6, 0.86, lift=0.1, flare=0.06)                      # the back plates
        plate(b, "backfoot" + tag, (s * 0.6, -0.88, 0.38), (0, -1, -0.2), Z, 0.5, 0.22, lift=0.06)
        plate(b, "flank" + tag, (s * 0.8, -0.1, 0.52), (s, 0, -0.1), Z, 1.3, 0.4, lift=0.04)
        d.cylinder(F((s * 0.24, -0.93, 0.85), Z, Y), 0.035, 1.3, 12)                                                            # the spine's rails
        m.cylinder(F((s * 0.16, -0.99, 0.6), Z, Y), 0.05, 0.8, 12)
    d.box(T((0, -0.88, 0.85)), (0.52, 0.08, 1.3))
    for j in range(9):                                                                                                          # the power column: ribbed
        m.box(T((0, -0.94, 0.3 + 0.115 * j)), (0.3, 0.14, 0.07))
    d.box(T((0, -0.95, 0.9)), (0.2, 0.1, 1.2))
    m.box(T((0, -0.97, 1.38)), (0.42, 0.2, 0.2))                                                                                # the valve block at its head
    for s in (-1, 1):
        d.cylinder(F((s * 0.13, -1.06, 1.38), (0, -1, 0), Z), 0.05, 0.06, 10)
    return b


def shoulder_block(b, number=False):
    """HERO VIEW, the shoulder blocks, the mech's right one drawn (outboard +x). Origin at the shoulder's hinge. A
    block 1.05 m wide, 1.65 m deep and 0.73 m high (the hero view's faces are 0.65 to 0.75 m) built as slabs round
    the hinge: a face, a roof, an outer wall and a rear wall, the underside and the inboard side open, so the arm
    hangs out of it (joints.shoulder_ram's block is its core). The face leans back 4 degrees and has a chamfer plate
    along its lower edge; the outer wall is two lapped plates and a lower strip; the roof two plates and a hatch
    box. `number`: the 03 goes on this face."""
    k = b[CORE]
    top = BLOCK_TOP
    slab(k, (-0.5, 0.62, -0.16), (0.5, 0.8, top - 0.03), 0.04)                                                                 # the face's slab
    slab(k, (0.4, -0.8, -0.2), (0.53, 0.78, top - 0.03), 0.03)                                                                 # the outer wall
    slab(k, (-0.5, -0.86, -0.14), (0.5, -0.7, top - 0.03), 0.04)                                                               # the rear wall
    slab(k, (-0.52, -0.84, top - 0.09), (0.52, 0.8, top), 0.05)                                                                # the roof
    plate(b, "face", (0, 0.81, 0.2), (0, 1, 0.07), Z, 0.98, 0.56, lift=0.08, flare=0.07)
    plate(b, "face_low", (0, 0.77, -0.14), (0, 1, -0.75), Z, 0.94, 0.18, lift=0.05, flare=0.03)
    plate(b, "outer_fore", (0.54, 0.3, 0.17), X, Z, 0.9, 0.62, lift=0.08, flare=0.07)
    plate(b, "outer_aft", (0.54, -0.42, 0.2), X, Z, 0.62, 0.56, lift=0.05, flare=0.05)
    plate(b, "outer_low", (0.52, 0.0, -0.2), (1, 0, -0.6), Y, 0.14, 1.4, lift=0.04, flare=0.03)
    plate(b, "roof_fore", (0.0, 0.36, top), (0, 0.03, 1), Y, 0.96, 0.82, lift=0.05, flare=0.05)
    plate(b, "roof_aft", (0.0, -0.36, top), Z, Y, 0.9, 0.56, lift=0.04, flare=0.04)
    slab(k, (-0.22, 0.1, top + 0.03), (0.2, 0.52, top + 0.17), 0.04)                                                           # the hatch box on the roof
    plate(b, "roofbox", (-0.01, 0.31, top + 0.17), Z, Y, 0.4, 0.4, lift=0.03, flare=0.03)
    plate(b, "roofbox_face", (-0.01, 0.52, top + 0.1), Y, Z, 0.38, 0.12, lift=0.025, flare=0.025)
    plate(b, "inner", (-0.5, 0.71, 0.17), (-1, 0, 0), Z, 0.16, 0.6, lift=0.03, flare=0.03)
    return b


def radiator(b):
    """REAR VIEW and BACK DETAIL, the radiator housings, the right one drawn. Origin at the shoulder's hinge. A
    tall box on the back of the shoulder block, 0.4 m higher than the block's roof: the highest thing on the mech
    but the aerials. Its rear face is one plate with the radiator bank cut through it (surface.radiator_bank,
    style "breaker", by detail()); a cap plate; a strip down each side."""
    k = b[CORE]
    top = BLOCK_TOP + 0.4
    slab(k, (-0.47, -1.3, -0.24), (0.47, -0.84, top), 0.06, 0.05)
    plate(b, "bank", (0, -1.3, (top - 0.24) / 2), (0, -1, 0), Z, 0.86, top + 0.16, lift=0.07, flare=0.06, t=0.06)
    plate(b, "cap", (0, -1.07, top), Z, Y, 0.84, 0.4, lift=0.04, flare=0.04)
    plate(b, "side", (0.47, -1.07, top / 2 - 0.1), X, Z, 0.4, top + 0.06, lift=0.04, flare=0.04)
    plate(b, "inside", (-0.47, -1.07, top / 2), -X, Z, 0.4, top - 0.2, lift=0.03, flare=0.03)
    plate(b, "fore", (0, -0.84, top - 0.2), Y, Z, 0.8, 0.3, lift=0.03, flare=0.03)
    return b


def upper_arm(b):
    """HERO VIEW and ELBOW ASSEMBLY (protected actuation), the upper arm, the right one drawn. Origin at the
    shoulder's hinge, the arm hanging down -z, the elbow at -1.08. The library's elbow shroud is its body; over it
    an outer plate, a front plate stepped along its lower edge and a rear plate."""
    plate(b, "outer", (0.47, 0.02, -0.58), X, Z, 0.74, 0.62, lift=0.06, flare=0.06)
    plate(b, "front", (0.0, 0.45, -0.52), Y, Z, 0.84, 0.5, lift=0.06, flare=0.06)
    plate(b, "front_low", (0.0, 0.45, -0.86), (0, 1, -0.2), Z, 0.5, 0.2, lift=0.05, flare=0.03)
    plate(b, "rear", (0.0, -0.41, -0.56), -Y, Z, 0.8, 0.5, lift=0.05, flare=0.06)
    return b


def forearm(b, long=True):
    """FOREARM CANNON (integrated ballistic weapon), the right arm drawn. Origin at the elbow, the forearm running
    down -z. The library's cannon in its housing (weapons_ballistic.breaker_cannon, weapons_forearm.
    breaker_housing), at 0.7 of size M so the housing is 0.9 m across as the rear view has it and 1.5 m long; `long` is
    the hero view's right arm, whose barrel shows 1.8 m past the housing, the left one a little shorter."""
    gun = M.Build(b.name + ".Cannon", b.host, Matrix(b.to_host) @ T((0, 0, -0.2)) @ RX(-90) @ Matrix.Scale(0.7, 4))
    weapons_ballistic.breaker_cannon(gun, "M", housing=True, calibres=13 if long else 11, length=2.1)
    gun.done()
    return b


# --- pelvis and legs ------------------------------------------------------------------------------------------------------

def pelvis(b):
    """HERO and REAR VIEW, the pelvis. Origin on the hips' axis, mid span. A narrow block between the hip carriers;
    an outrigger each side that rises round the abdomen and carries the upper race of the hip's yaw ring; in front
    the codpiece, two lapped plates with a rib between them, hanging to 1.15 m under the hips; behind, a rear plate
    as long; a keel block under."""
    k, d = b[CORE], b["gunmetal"]
    slab(k, (-0.24, -0.5, -0.5), (0.24, 0.5, 0.3), 0.06)
    slab(k, (-0.3, -0.42, -1.0), (0.3, 0.42, -0.4), 0.1)                                                                       # the keel
    for s in (-1, 1):
        hull(d, [(s * 0.2, y, z) for y in (-0.36, 0.36) for z in (-0.1, 0.3)] + [(s * 0.66, y, z) for y in (-0.4, 0.4) for z in (0.3, 0.63)] + [(s * 0.56, y, 0.63) for y in (-0.4, 0.4)])
        hull(d, [(s * x, y, z) for x, yy in ((0.6, 0.42), (1.2, 0.46), (1.52, 0.3)) for y in (-yy, yy) for z in (0.55, 0.64)])
    hull(k, [(0.36, 0.5, 0.2), (0.36, 0.5, -0.4), (0.34, 0.66, 0.12), (0.34, 0.68, -0.35), (0.3, 0.5, -1.1), (0.3, 0.62, -1.1)], mirror=True)   # the codpiece's mass
    hull(k, [(0.4, -0.5, 0.2), (0.38, -0.66, 0.1), (0.36, -0.66, -1.05), (0.36, -0.5, -1.1)], mirror=True)
    plate(b, "cod_upper", (0, 0.68, -0.1), (0, 1, 0.08), Z, 0.76, 0.6, top=0.9, lift=0.08, flare=0.06)
    plate(b, "cod_lower", (0, 0.66, -0.72), (0, 1, -0.06), Z, 0.66, 0.76, top=1.08, lift=0.05, flare=0.05)
    plate(b, "cod_rib", (0, 0.72, -0.5), Y, Z, 0.2, 0.9, lift=0.05, flare=0.03)
    plate(b, "rear_upper", (0, -0.67, -0.12), (0, -1, 0.06), Z, 0.84, 0.62, lift=0.08, flare=0.06)
    plate(b, "rear_lower", (0, -0.67, -0.74), (0, -1, -0.04), Z, 0.74, 0.7, top=0.9, lift=0.05, flare=0.05)
    return b


def waist(b):
    """The waist's slew ring: a toothed outer race on the pelvis, the torso's abdomen on the inner; two pinion
    drives. Not drawn by the sheet (the prow and the codpiece cover it); a turret needs one."""
    d, m = b["gunmetal"], b["machine"]
    d.lathe(T((0, 0, 0.26)), [(0.4, 0), (0.6, 0), (0.6, 0.1), (0.54, 0.12), (0.4, 0.12)], 48)
    for j in range(40):
        a = 2 * math.pi * j / 40
        m.box(T((0, 0, 0.31)) @ Matrix.Rotation(a, 4, "Z") @ T((0.615, 0, 0)), (0.04, 0.05, 0.07))
    for s in (-1, 1):
        m.cylinder(T((s * 0.3, -0.62, 0.3)), 0.07, 0.2, 14)
    return b


def hip_yaw(b):
    """The hip's yaw ring, the right one drawn. Origin on the hips' axis in the leg's plane. A slew ring lying flat
    over the hip carrier, its upper race on the pelvis's outrigger, its lower on the carrier, a pinion drive behind:
    the axis the walk track found missing. The sheet covers it (tassets, thigh plates); the hero view's right foot,
    toed out 13 degrees, is what it does."""
    d, m = b["gunmetal"], b["machine"]
    d.lathe(T((0, 0, 0.45)), [(0.2, 0), (0.42, 0), (0.42, 0.045), (0.38, 0.1), (0.2, 0.1)], 40)
    m.bolts(T((0, 0, 0.5)) , 0.34, 14, 0.022, 0.03)
    m.cylinder(T((-0.1, -0.5, 0.42)), 0.07, 0.24, 14)
    return b


def tasset(b):
    """HERO VIEW, the plates over the hip, the right side drawn. Origin on the hip's axis in the leg's plane; they
    ride the hip carrier, so they yaw with the leg. A front tasset and a rear one hung from the carrier's roof,
    leaning out; a shelf plate over the yaw ring."""
    k = b[CORE]
    hull(k, [(-0.86, y, z) for y in (-0.48, 0.48) for z in (-0.12, 0.44)] + [(0.3, y, z) for y in (-0.42, 0.42) for z in (0.3, 0.44)])       # the carrier's roof
    plate(b, "front", (-0.36, 0.52, -0.04), (0.1, 1, 0.1), Z, 0.9, 0.86, top=0.86, lift=0.08, flare=0.06)
    plate(b, "rear", (-0.36, -0.52, -0.02), (0.1, -1, 0.12), Z, 0.9, 0.8, top=0.86, lift=0.08, flare=0.06)
    return b


def thigh(b):
    """HERO VIEW, the thigh, the right one drawn. Origin on the hip's axis, the knee at z -1.27. Deep and plated,
    1.2 m across: an upper cuisse that stands over the hip's axis and laps a lower one down to the knee's cheeks,
    both leaning forward of the leg's line; an outer plate with a raised boss; a rear plate; an inner plate."""
    k = b[CORE]
    hull(k, [(x, y, z) for x in (-0.5, 0.56) for y in (-0.5, 0.52) for z in (-0.3, -1.02)] + [(x, 0.34, 0.32) for x in (-0.4, 0.5)] + [(x, -0.3, 0.1) for x in (-0.4, 0.5)])
    boxplate(b, "cuisse_upper", (0.68, 0.58, -0.5), (-0.6, 0.58, -0.5), (0.6, 0.44, 0.4), (-0.5, 0.44, 0.4), lift=0.14, flare=0.08)
    boxplate(b, "cuisse_lower", (0.62, 0.64, -1.14), (-0.54, 0.64, -1.14), (0.64, 0.58, -0.4), (-0.56, 0.58, -0.4), lift=0.08, flare=0.06)
    plate(b, "outer", (0.58, 0.02, -0.6), (1, 0, 0), Z, 1.0, 0.86, top=0.8, lift=0.08, flare=0.07)
    plate(b, "outer_boss", (0.66, 0.06, -0.62), (1, 0, 0), Z, 0.56, 0.46, top=0.8, lift=0.06, flare=0.05)
    plate(b, "rear", (0.03, -0.52, -0.6), (0, -1, 0), Z, 0.96, 0.76, lift=0.07, flare=0.06)
    plate(b, "inner", (-0.52, 0.0, -0.72), (-1, 0, 0), Z, 0.9, 0.56, lift=0.05, flare=0.05)
    return b


def shin(b):
    """HERO VIEW and LOWER LEG (REAR), the shin, the right one drawn. Origin at the knee, the ankle at z -1.47. The
    library's actuator housing is its body (joints.twin_rams_lowerleg: the recess in its rear face, the twin rams).
    Over it, 1.4 m across the plates: a knee guard, five-sided, standing in front of the knee; a shin plate in two
    tiers; an outer plate and an inner one, each clipped top and bottom, the outer with a raised boss (the hero
    view's round-shouldered calf); a cheek either side of the recess; an ankle cuff."""
    k = b[CORE]
    hull(k, [(0.44, 0.56, 0.2), (0.52, 0.62, -0.2), (0.5, 0.54, -0.5), (0.26, 0.7, -0.08), (0.26, 0.52, 0.34), (0.36, 0.3, 0.2), (0.36, 0.3, -0.4)], mirror=True)   # the knee guard's mass
    boxplate(b, "kneeguard", (0.5, 0.66, -0.44), (-0.5, 0.66, -0.44), (0.36, 0.56, 0.3), (-0.36, 0.56, 0.3), lift=0.09, flare=0.08)
    plate(b, "shin_upper", (0, 0.5, -0.66), (0, 1, 0.04), Z, 1.06, 0.62, lift=0.12, flare=0.08)
    plate(b, "shin_lower", (0, 0.5, -1.08), (0, 1, -0.05), Z, 0.94, 0.42, top=1.1, lift=0.07, flare=0.05)
    for s, tag in ((1, "outer"), (-1, "inner")):
        plate(b, tag, (s * 0.55, 0.0, -0.68), (s, 0, 0), Z, 0.98, 0.98, top=0.7, lift=0.1 if s > 0 else 0.06, flare=0.08)
        plate(b, tag + "_boss", (s * (0.65 if s > 0 else 0.61), 0.02, -0.7), (s, 0, 0), Z, 0.6, 0.6, top=0.7, lift=0.07 if s > 0 else 0.04, flare=0.06)
        plate(b, "cheek_" + tag, (s * 0.43, -0.5, -0.7), (0, -1, 0), Z, 0.24, 0.9, lift=0.06, flare=0.03)
    hull(k, [(x, y, z) for x in (-0.6, 0.6) for y in (-0.44, 0.56) for z in (-1.3, -1.12)] + [(x, y, -1.4) for x in (-0.5, 0.5) for y in (-0.36, 0.46)])   # the ankle cuff
    plate(b, "cuff", (0, 0.56, -1.22), (0, 1, -0.2), Z, 1.06, 0.2, lift=0.04, flare=0.03)
    return b


def foot(b):
    """FOOT DETAIL (multi-section design), the right one drawn. Origin at the ankle, the sole 0.62 m below it. A
    base block under the ankle; three toes splayed 14 degrees, each a root block and a toe cap, the middle one
    longer; two heel blocks; an instep plate from the ankle down onto the toes' roots; a cap plate on every toe."""
    k = b[CORE]
    g = -DIMS["ankle_z"]
    hull(k, [(x, y, z) for x in (-0.72, 0.72) for y in (-0.56, 0.62) for z in (g, g + 0.24)] + [(x, y, -0.2) for x in (-0.58, 0.58) for y in (-0.44, 0.48)])
    for j, (x, turn, reach) in enumerate(((-0.54, 14, 0.0), (0.0, 0, 0.14), (0.54, -14, 0.0))):
        toe = T((x, 0.46, g)) @ RZ(turn)
        hull(k, [toe @ Vector(p) for p in ((-0.26, 0, 0), (0.26, 0, 0), (-0.26, 0.46 + reach, 0), (0.26, 0.46 + reach, 0), (-0.24, 0, 0.58), (0.24, 0, 0.58), (-0.22, 0.44 + reach, 0.46), (0.22, 0.44 + reach, 0.46))])
        hull(k, [toe @ Vector(p) for p in ((-0.24, 0.49 + reach, 0), (0.24, 0.49 + reach, 0), (-0.22, 0.8 + reach, 0), (0.22, 0.8 + reach, 0), (-0.22, 0.49 + reach, 0.38), (0.22, 0.49 + reach, 0.38), (-0.2, 0.76 + reach, 0.24), (0.2, 0.76 + reach, 0.24))])
        local = M.Build(b.name, b.host, Matrix(b.to_host) @ toe)
        plate(local, f"toe{j}", (0, 0.23 + reach / 2, 0.52), (0, 0.27, 1), Y, 0.44, 0.44 + reach, lift=0.04, flare=0.04)
        plate(local, f"cap{j}", (0, 0.64 + reach, 0.31), (0, 0.5, 1), Y, 0.38, 0.3, lift=0.03, flare=0.03)
    for s in (-1, 1):
        heel = T((s * 0.4, -0.5, g)) @ RZ(180 - 12 * s)
        hull(k, [heel @ Vector(p) for p in ((-0.27, 0, 0), (0.27, 0, 0), (-0.25, 0.52, 0), (0.25, 0.52, 0), (-0.25, 0, 0.46), (0.25, 0, 0.46), (-0.21, 0.48, 0.22), (0.21, 0.48, 0.22))])
        local = M.Build(b.name, b.host, Matrix(b.to_host) @ heel)
        plate(local, f"heel{s}", (0, 0.25, 0.35), (0, 0.46, 1), Y, 0.44, 0.46, lift=0.03, flare=0.03)
        plate(b, f"ankle{s}", (s * 0.73, 0.02, -0.4), (s, 0, 0.3), Y, 0.34, 0.9, lift=0.04, flare=0.04)
    boxplate(b, "instep", (0.58, 0.66, -0.34), (-0.58, 0.66, -0.34), (0.5, 0.4, -0.04), (-0.5, 0.4, -0.04), lift=0.06, flare=0.05)
    return b


# --- detail: the surface library on the plates ------------------------------------------------------------------------------

def _each(*jobs):
    for job in jobs:
        try:
            job()
        except (RuntimeError, IndexError, ValueError, ZeroDivisionError) as error:
            print("MISS", error, flush=True)


def _face(skin, info, x=0.0, y=0.0, roll=0.0):
    """A frame on a plate's face at (x, y) from its middle, in metres along its right and its up."""
    n, up = info["n"], info["up"]
    right = up.cross(n)
    return skin.at(info["c"] + right * x + up * y + n * 0.5, -n, up=up, roll=roll)


def detail(only=None):
    """Surface detail on the plates boxplate recorded, each kind where the sheet draws it: a rivet seam inside every
    plate's edge and bolt heads at the corners of the big ones (the fine dotted seams and the corner bolts of the
    shoulder boxes and shin plates), panel lines across the tall plates, the radiator banks through the radiator
    housings' rear plates, the 03 on the mech's left shoulder block, on the glacis' left cheek and on the left back
    plate, a hatch on the hood's roof, lifting eyes on the blocks' roofs, vent slots on the outer plates."""
    import bpy
    S.materials()
    count = 0
    for name, info in sorted(PLATES.items()):
        if name not in bpy.data.objects or (only and not any(name.startswith(o) for o in only)):
            continue
        part, tag = name.split(".")[0], name.split(".")[-1]
        skin = None
        w, h = info["w"], info["h"]
        big = min(w, h) > 0.34
        jobs = []
        if min(w, h) > 0.3:
            jobs.append(lambda: [S.rivet_row(skin, S.along(skin, rim, spacing=0.085, offset=0.035, margin=0.06), r=0.009) for rim in skin.creases(shortest=0.12)[:4]])
        if big:
            jobs.append(lambda: S.bolt_row(skin, [_face(skin, info, sx * (w / 2 - 0.075), sy * (h / 2 - 0.075)) for sx in (-1, 1) for sy in (-1, 1)], r=0.017))
        if tag == "bank":
            jobs.append(lambda: S.radiator_bank(skin, _face(skin, info, 0, 0.02), size=(w - 0.24, h - 0.3), style="breaker", count=16, depth=0.16))
        elif tag in ("face", "cheek_l", "backplate_l") and (part.endswith("L") or part in ("Torso", "Back")):
            jobs.append(lambda: S.numeral(skin, _face(skin, info, 0.0, 0.08 if tag == "face" else 0.1), "03", 0.3 if tag == "face" else 0.17))
        if tag == "hood":
            jobs.append(lambda: S.hatch(skin, _face(skin, info, 0, -0.1), size=(0.42, 0.4), latches=2, coaming=0.02))
        if tag in ("roof_fore", "cap"):
            jobs.append(lambda: [S.lifting_eye(skin, _face(skin, info, sx * (w / 2 - 0.13), h / 2 - 0.12, roll=90), size=0.07) for sx in (-1, 1)])
        if tag in ("outer_fore", "outer", "shin_upper", "cuisse_upper", "backplate_r", "backplate_l", "face", "glacis", "rear_upper", "cod_upper"):
            jobs.append(lambda: S.panel_line(skin, ("line", tuple(info["c"] - info["up"].cross(info["n"]) * (w / 2 - 0.09) - info["up"] * (h * 0.2) + info["n"] * 0.5),
                                                    tuple(info["c"] + info["up"].cross(info["n"]) * (w / 2 - 0.09) - info["up"] * (h * 0.2) + info["n"] * 0.5), tuple(-info["n"])), gap=0.016))
        if tag in ("outer_aft", "outer", "side", "hump_r", "hump_l", "kneeguard"):
            jobs.append(lambda: S.vent_slots(skin, [_face(skin, info, 0, (j - 1) * 0.07 + h * 0.18) for j in range(3)], width=min(0.26, w * 0.5), height=0.028, depth=0.04))
        if tag in ("glacis", "face"):             # cut-in wear only where the hero view looks hardest: each cutter costs a Boolean on its plate
            jobs.append(lambda: S.scratches(skin, _face(skin, info, 0, -h * 0.1), area=(w * 0.6, h * 0.4), count=7, length=(0.06, 0.2), seed=len(name), depth=0.003))
            jobs.append(lambda: [S.edge_dings(skin, c, count=4, seed=len(name) + k, size=(0.02, 0.06)) for k, c in enumerate(skin.creases(shortest=0.12)[:2])])
        if not jobs:                              # a small plate with nothing on it: no Skin is made (a Skin a plate costs seconds)
            continue
        skin = S.Skin(name)
        _each(*jobs)
        skin.commit()
        count += 1
    print("DETAIL", count, "plates", flush=True)
