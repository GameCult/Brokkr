"""BREAKER's parts, second pass (concept sheet images/24.webp), built mass first (massing.py). One function a part.

The character is the top of the hero view: a big armoured head-block with two glowing eye ports, sunk between two
massive shoulder blocks, the hood rising to a hump behind and the radiator housings behind the blocks: the hunched top
line. upper_mass() is that as ONE closed volume (massing.hull: the union of boxy chunks), to be read as weight
against the hero and rear silhouettes before anything else exists; wells are then cut into it (the eye ports, the
visor, the spine, the shoulder rams' pockets) and its surface is split into plates (upper_plates).

Frames. The torso's frame has its origin on the waist ring's axis at DIMS["waist_z"], x to the mech's right, y
forward, z up; metres at the sheet's 6.1 m. Limb parts take a mechlib.Build and are drawn for the mech's RIGHT side
(outboard +x) in their joint's frame; breaker.py mirrors them for the left. Each limb part is a core mass of hull
chunks first (`plates=False` stops there: the volume stage) and raised plates after.

Kept from the first pass (nibu/fable-breaker, 051a5e6): the one-axis skeleton with its hip-yaw ring (DIMS, hip_yaw),
boxplate / plate (a raised plate as one brokkr_kitbash.shell) and the shin's seated twin rams.

Tools here that more than one part uses:
  boxplate / plate     a raised plate as a shell from four face corners, or from a centre, a normal and a size
  px / box / mirror    the points of a hull chunk: a (y, z) profile drawn along x, a box, its mirror image
  bounds               a plate's keep as half-spaces from ranges of x, y and z

Library parts used: weapons_ballistic.breaker_cannon with weapons_forearm.breaker_housing (the forearms),
weapons_energy.breaker_chest_cannon (the eye ports: the sheet's CHEST WEAPONS inset is the two lamps in the head's
face); joints.slew_hip, bearing_knee, twin_rams_lowerleg, shoulder_ram, elbow_shroud (seated by breaker.py at the
sizes below; elbow_shroud gained `fore` this pass); surface.py for the detail."""
import math

import bpy
from mathutils import Matrix, Vector

import massing as MS
import mechlib as M
import surface as S
import weapons_ballistic
import weapons_energy

F, T = M.frame_at, Matrix.Translation
RX = lambda deg: Matrix.Rotation(math.radians(deg), 4, "X")  # noqa: E731
RZ = lambda deg: Matrix.Rotation(math.radians(deg), 4, "Z")  # noqa: E731
X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))

# The skeleton, metres: the rear view's marked joints at 75.2 px a metre. The shoulder's hinge hangs under the block
# (the arm comes out of the block's underside and its upper part is short: in the hero view the forearm's housing starts right under the block).
DIMS = dict(hip_z=3.36, waist_z=3.72, leg_x=1.15, thigh=1.27, shin=1.47, ankle_z=0.62, shoulder=(1.55, 0.0, 0.78), upper=0.6)
SHOULDER_RAM = dict(block=(0.86, 1.3, 0.38), arm=(0.66, 0.66, 0.42), r=0.19, bore=0.05)
ELBOW_SHROUD = dict(shroud=(0.86, 0.8, 0.42), r=0.2, bore=0.055, fore=(0.6, 0.6, 0.5))
SLEW_HIP = dict(r=0.4, cap=0.34, teeth=32, pinion=0.08, pelvis=(0.5, 0.9, 0.6), thigh=0.5)
BEARING_KNEE = dict(r=0.37, width=1.62)
LOWER_LEG = dict(twin=0.4, bore=0.075, housing=(1.34, 1.1, 1.0), drum=0.24)
CANNON = dict(scale=0.64, seat=0.36, length=1.9, calibres={"R": 11, "L": 10})       # smaller than the first pass's 0.7, and seated 0.36 m behind the elbow instead of 0.2 m before it
ARMOUR, CORE = "breaker_olive", "breaker_core"
CHARACTER_BOX = [150, 0, 670, 170]          # the hero view's top (sheet pixels)
PLATES = {}                                 # plate name: {"n", "up", "c", "w", "h"} in the plate's component frame, for detail()


def muzzle(side):
    """Where a forearm's muzzle stands in the forearm's frame (the elbow's, the forearm down -z)."""
    k = CANNON["scale"]
    return Vector((0, 0, CANNON["seat"] - k * (0.3 + CANNON["length"] + CANNON["calibres"][side] * 0.2 + 0.5)))


def materials():
    """This mech's paints: an olive drab (the sheet's plates are a green-brown olive, not grey: lit about
    (0.19, 0.18, 0.11) linear), less dust than SERAPH's drab so it does not fade to grey, pale chips; a darker core
    under the plates; the eye ports' lamp."""
    S.materials()
    if ARMOUR in M.MATS:
        return
    S.paint(ARMOUR, (0.07, 0.065, 0.034), chips="pale", scratch=0.12, wear=1.1, dust=0.5, grime=1.2)
    S.paint(ARMOUR + "_fit", (0.07, 0.065, 0.034), chips="pale", wear=0.3, dust=0.5)
    S.paint(CORE, (0.036, 0.035, 0.02), chips="pale", scratch=0.2, wear=0.5, dust=0.3)
    M.material("breaker_lamp", (0.03, 0.015, 0.0), 0.0, 0.3, emission=((1.0, 0.55, 0.2), 45.0))
    M.material("breaker_lamp_dim", (0.03, 0.015, 0.0), 0.0, 0.3, emission=((1.0, 0.45, 0.12), 14.0))


# --- chunk and plate tools ------------------------------------------------------------------------------------------------

def px(x0, x1, profile):
    return [(x, y, z) for x in (x0, x1) for y, z in profile]


def box(x0, x1, y0, y1, z0, z1):
    return [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]


def mirror(pts):
    return [(-x, y, z) for x, y, z in pts]


def both(pts):
    return pts + [(-x, y, z) for x, y, z in pts if abs(x) > 1e-6]


def bounds(x=None, y=None, z=None, flip=False):
    """Half-spaces (massing.plate's keep) from (low, high) ranges; None leaves a side open. `flip` mirrors x."""
    out = []
    for axis, rng in (("x", x), ("y", y), ("z", z)):
        if rng is None:
            continue
        lo, hi = rng
        if axis == "x" and flip:
            lo, hi = (None if hi is None else -hi), (None if lo is None else -lo)
        if lo is not None:
            out.append(MS.half(axis, -1, lo))
        if hi is not None:
            out.append(MS.half(axis, 1, hi))
    return out


def adopt(obj, host):
    world = obj.matrix_world.copy()
    obj.parent = host
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.matrix_world = world
    return obj


def boxplate(b, tag, bl, br, tl, tr, lift=0.07, flare=0.05, t=0.05, mat=None, _flip=False):
    """A raised armour plate as one brokkr_kitbash.shell: `bl, br, tl, tr` are the corners of its footprint on the
    mass under it, as seen from outside (so (br - bl) x (tl - bl) points out). Its face stands `lift` proud, drawn in
    from the footprint by `flare` all round: a chamfered skirt. A 4 x 4 loft (the face the middle quad, creased all
    round and pinned at its corners), walled `t` thick inward. Returns the shell's name. (Kept from the first pass.)"""
    bl, br, tl, tr = (Vector(p) for p in (bl, br, tl, tr))
    flare = min(flare, lift)            # a skirt flatter than 45 degrees folds the wall at the face's corners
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
    for _ in range(6):
        M.shell_action(name, sheet, b, mat or ARMOUR, thickness=t, levels=1, bevel=0.012)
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


def chunk(g, pts, mirrored=False):
    g.hull([tuple(p) for p in pts], None, mirrored)
    return g


# --- the character: head-block, shoulder blocks, hump, radiator housings, one closed mass ----------------------------------
# Torso frame. The numbers are read off the rear view (widths and heights at 75.2 px a metre: the housings' tops
# 2.18 m over the waist, the outer plates 2.2 m out) and the hero view through the solved camera (the nose's reach,
# the glacis' slope, the head wider at its nose than the gap between the blocks, which is why the hero view hides
# the inner half of the mech's right block behind it).
DECK = 1.5            # the head's deck over the waist
NOSE = dict(half=1.08, front=1.6, top=0.84, low=0.64, chin=0.36, crown=0.72, side=1.06)       # the glacis runs from the deck down to a short nose at the eye ports' lower half: a wedge. side: where the head's sides start to lean in       # crown: the head's half width at its deck; its sides lean in from the nose's top edge
EYE = dict(x=0.76, z=0.86, size=0.48, front=1.68)        # an eye port's middle, its box's side, and where the box's mouth stands: out of the glacis' corner, its top level
BLOCK = dict(x0=1.06, x1=2.0, y=0.85, z0=0.9, z1=1.85, outer=2.2)
RAD = dict(x0=1.02, x1=1.98, y0=-1.38, y1=-0.8, z0=0.9, z1=2.18)
HOOD = dict(brow=(0.54, 0.76, 1.78), crest=(0.5, -0.45, 2.04))      # the brow overhangs the visor's face, which leans back under it


def upper_chunks():
    """The chunks of the upper mass, torso frame: the head's hull between the blocks, its nose (a glacis leaning
    back from the nose's top edge to the deck, a near-upright face the eye ports are let into, a chin undercut back
    to the hull), the hood (a wedge rising to the rear) and the hump behind it, the abdomen; each side a shoulder
    block with its front edges clipped, an outer plate standing off it, the neck that joins it to the hull, and the
    radiator housing behind it."""
    n, b, r, e = NOSE, BLOCK, RAD, EYE
    c, h = n["crown"], n["half"]
    chunks = [both([(0.98, y, z) for y in (-1.0, 0.9) for z in (0.35, n["side"])] + [(c, y, DECK) for y in (-1.0, 0.9)]),                          # the hull between the blocks, its sides leaning in to the deck
              both([(h, 0.8, 0.5), (h, 0.8, n["side"]), (c, 0.78, DECK), (h, n["front"] - 0.18, n["top"] + 0.02), (h - 0.16, n["front"] - 0.02, n["top"]),
                    (h, n["front"] - 0.16, n["low"] + 0.02), (h - 0.16, n["front"], n["low"]), (0.8, 1.05, n["chin"]), (0.8, 0.6, n["chin"])]),          # the nose: glacis, face, chin
              both([(0.5, 0.62, DECK - 0.02), (0.6, -0.6, DECK - 0.02), HOOD["brow"], (0.5, 0.5, 1.84), HOOD["crest"], (0.52, -0.6, 2.02)]),                             # the hood
              px(-0.72, 0.72, [(-1.1, 1.3), (-0.4, 1.3), (-0.4, 2.12), (-0.95, 2.12), (-1.1, 1.95)]),                                                 # the hump
              px(-0.8, 0.8, [(-0.7, 0.02), (0.72, 0.02), (1.0, 0.3), (1.0, 0.42), (-0.7, 0.42)])]                                                                    # the abdomen
    z0, z1, f = e["z"] - e["size"] / 2 - 0.06, e["z"] + e["size"] / 2 + 0.08, e["front"]
    side = [px(b["x0"], b["x1"], [(b["y"], b["z0"] + 0.13), (b["y"], b["z1"] - 0.15), (b["y"] - 0.17, b["z1"]), (-b["y"], b["z1"]), (-b["y"], b["z0"]), (b["y"] - 0.15, b["z0"])]),
            box(0.9, 1.1, -0.6, 0.5, 0.95, DECK - 0.1),                                                                                                  # the neck that joins block and hull
            box(0.72, 0.98, -0.5, 0.16, 1.2, DECK + 0.14),                                                                                               # the neck box on the head's shoulder
            px(e["x"] - e["size"] / 2 - 0.06, h + 0.05, [(0.9, z0), (f, z0 + 0.05), (f, z1 - 0.1), (f - 0.14, z1), (0.9, z1)]),                           # the eye port's box, standing out of the nose's corner
            px(b["outer"] - 0.13, b["outer"], [(0.78, 1.02), (0.78, 1.72), (0.66, 1.82), (-0.72, 1.82), (-0.72, 0.96), (0.7, 0.96)]),
            box(b["x1"] - 0.02, b["outer"] - 0.11, -0.45, 0.45, 1.1, 1.6),
            px(r["x0"], r["x1"], [(r["y1"], r["z0"]), (r["y1"], r["z1"]), (r["y0"] + 0.08, r["z1"]), (r["y0"], r["z1"] - 0.08), (r["y0"], r["z0"] + 0.08), (r["y0"] + 0.08, r["z0"])])]
    return chunks + side + [mirror(c) for c in side]


def upper_mass(frame, mat=None):
    """HERO and REAR VIEW, the character: head-block, shoulder blocks, hump and radiator housings as one closed
    volume (upper_chunks), uncarved."""
    return MS.hull("Upper.mass", upper_chunks(), frame, mat or ARMOUR)


def upper_wells(frame):
    """The wells cut into the upper mass, as cutters: an eye port each side of the nose's face (CHEST WEAPONS
    inset), the visor's slit under the hood's brow (COCKPIT DETAIL), the open spine down the back (BACK DETAIL) and
    a pocket in each block's underside behind the shoulder's hinge, where its ram hangs."""
    e = EYE
    cuts = {"visor": MS.slab("Visor.cut", (0, 0.74, 1.63), (0.84, 0.36, 0.16), frame), "spine": MS.slab("Spine.cut", (0, -1.0, 0.95), (0.56, 0.36, 1.3), frame)}
    for s, tag in ((1, "r"), (-1, "l")):
        cuts["eye_" + tag] = MS.slab(f"Eye{tag}.cut", (s * e["x"], e["front"] - 0.3, e["z"]), (e["size"] + 0.03, 0.8, e["size"] + 0.03), frame)
        cuts["ram_" + tag] = MS.slab(f"Ram{tag}.cut", (s * DIMS["shoulder"][0], -0.44, 1.0), (0.46, 0.66, 0.56), frame)
    return cuts


# (name, x, y, z ranges for the mech's right or the middle, proud, wall, bevel, the wells that cut it, both sides)
UPPER_PLATES = [
    ("hood", (-0.68, 0.68), (-0.72, 0.98), (HOOD["brow"][2] - 0.03, None), 0.07, 0.08, 0.03, (), False),             # the cockpit's cap: roof and brow. The visor's face under the brow stays bare and dark, the slit cut in the mass
    ("hood_side", (0.42, 0.68), (-0.72, 0.52), (DECK + 0.1, HOOD["brow"][2] - 0.06), 0.04, 0.06, 0.02, (), True),
    ("glacis", (-0.36, 0.36), (0.86, None), (NOSE["low"] + 0.03, DECK + 0.06), 0.13, 0.11, 0.04, (), False),         # the centre plate, the thickest: from the deck's edge down over the nose
    ("cheek", (0.42, 1.03), (0.7, 1.52), (EYE["z"] + EYE["size"] / 2 + 0.2, DECK + 0.06), 0.08, 0.09, 0.03, (), True),   # the glacis' side plate, leaning out above the eye port's box; the left one carries the 03
    ("temple", (0.6, 1.03), (-0.96, -0.56), (NOSE["side"] + 0.06, DECK + 0.04), 0.05, 0.07, 0.02, (), True),         # the head's leaning side, behind the neck box
    ("eyebrow", (EYE["x"] - 0.34, NOSE["half"] + 0.12), (0.96, EYE["front"] + 0.02), (EYE["z"] + EYE["size"] / 2 + 0.02, EYE["z"] + EYE["size"] / 2 + 0.2), 0.06, 0.08, 0.025, (), True),   # the lid on an eye port's box; the box's face is the port's own frame
    ("eyeside", (NOSE["half"] + 0.02, NOSE["half"] + 0.16), (0.96, EYE["front"] - 0.03), (EYE["z"] - 0.26, EYE["z"] + 0.24), 0.04, 0.06, 0.02, (), True),
    ("jaw", (-0.42, 0.42), (0.9, None), (0.44, NOSE["low"] - 0.02), 0.06, 0.08, 0.02, (), False),                    # the chin under the nose
    ("belly", (-0.74, 0.74), (0.5, None), (None, 0.4), 0.07, 0.08, 0.03, (), False),                                 # the lower chest, down to the waist ring
    ("hump", (-0.76, 0.76), (None, -0.78), (DECK + 0.2, None), 0.06, 0.08, 0.03, (), False),
    ("back", (0.33, 1.0), (None, -0.9), (0.42, DECK - 0.06), 0.1, 0.1, 0.03, ("spine",), True),
    ("face", (1.1, 1.96), (0.5, None), (1.07, None), 0.13, 0.11, 0.04, (), True),                                     # a block's face, its clipped top edge and the front of its roof: one heavy plate
    ("face_low", (1.14, 1.92), (0.5, None), (None, 1.0), 0.05, 0.07, 0.02, (), True),
    ("roof", (1.12, 1.94), (-0.76, 0.43), (BLOCK["z1"] - 0.1, None), 0.06, 0.08, 0.02, (), True),
    ("outer", (BLOCK["outer"] - 0.06, None), (-0.18, None), None, 0.06, 0.07, 0.03, (), True),                       # the standing-off outer plate, fore and aft
    ("outer_aft", (BLOCK["outer"] - 0.06, None), (None, -0.26), None, 0.035, 0.06, 0.02, (), True),
    ("bank", (1.07, 1.93), (None, -1.2), (0.96, 2.12), 0.08, 0.08, 0.03, (), True),                                   # the radiator housing's rear plate: the bank is cut through it by detail()
    ("radcap", (1.0, 2.0), (-1.34, -0.86), (2.1, None), 0.05, 0.07, 0.02, (), True),
    ("radside", (1.9, None), (-1.32, -0.9), (0.96, 2.1), 0.05, 0.07, 0.02, (), True),
]
UPPER_INFO = {      # the plates detail() works on: the face's outward normal, its up, a point off its middle, its width and height (torso frame; the right one where both sides have it)
    "face": dict(n=Y, up=Z, c=(1.53, 0.98, 1.38), w=0.86, h=0.6), "bank": dict(n=-Y, up=Z, c=(1.5, -1.46, 1.54), w=0.86, h=1.16),
    "cheek": dict(n=Vector((0, 0.63, 0.77)), up=Vector((0, -0.77, 0.63)), c=(0.62, 0.95, 1.4), w=0.3, h=0.3), "hood": dict(n=Z, up=-Y, c=(0, -0.05, 2.1), w=0.9, h=0.9),
    "roof": dict(n=Z, up=Y, c=(1.53, -0.16, 1.92), w=0.82, h=1.1), "outer": dict(n=X, up=Z, c=(2.27, 0.3, 1.38), w=0.9, h=0.78), "back": dict(n=-Y, up=Z, c=(0.62, -1.2, 0.9), w=0.5, h=0.9),
    "glacis": dict(n=Vector((0, 0.63, 0.77)), up=Vector((0, -0.77, 0.63)), c=(0, 1.2, 1.2), w=0.84, h=0.9), "radcap": dict(n=Z, up=Y, c=(1.5, -1.1, 2.24), w=0.9, h=0.46),
}


def upper_plates(skin, wells, host):
    """HERO and REAR VIEW: the upper mass's own surface split into plates along its edges (UPPER_PLATES): few, big
    and unequal, each a shell of its own lifted to its own depth with a chamfered wall (massing.plate, faces lifted
    flat). `skin` is the uncarved mass. Returns the plates."""
    out = []
    for name, x, y, z, proud, wall, bevel, cut, sides in UPPER_PLATES:
        for s, tag in (((1, "_r"), (-1, "_l")) if sides else ((1, ""),)):
            cutters = [wells[c + tag if c in ("eye", "ram") else c] for c in cut]
            obj = MS.plate(f"Upper.{name}{tag}", skin, bounds(x, y, z, flip=s < 0), proud, wall, ARMOUR, cutters, bevel, even=True)
            if obj:
                adopt(obj, host)
                out.append(obj)
                if name in UPPER_INFO:
                    info = UPPER_INFO[name]
                    flip = Vector((s, 1, 1))
                    PLATES[obj.name] = {"n": Vector(info["n"]) * flip, "up": Vector(info["up"]), "c": Vector(info["c"]) * flip, "w": info["w"], "h": info["h"], "mass": True}
    return out


def eye_ports(host, frame):
    """CHEST WEAPONS inset (short-range energy cannons), which the hero view draws as the head's two eyes: the
    weapons library's chest cannon (a thick square frame with clipped corners under a hood, a deep dark well, a
    lens on a coil stack) let into each well of the nose's face, one lamp in the mech's right port and two in its
    left as the inset has them. They glow: the lens is an emitter 50 times the library's amber, and a small warm
    lamp in each well lights its walls and the frame's lip."""
    out = []
    k = EYE["size"]
    for s, tag in ((1, "R"), (-1, "L")):
        b = M.Build(f"EyePort{tag}", host, Matrix(frame) @ T((s * EYE["x"], EYE["front"] + 0.03 - 1.3 * k, EYE["z"])) @ Matrix.Scale(k, 4))
        weapons_energy.breaker_chest_cannon(b, "M", lamps=1 if s > 0 else 2, coils=2)
        objs = b.done()
        for o in objs:
            for slot in o.material_slots:
                if slot.material and slot.material.name == "amber":
                    slot.material = M.MATS["breaker_lamp"]
                elif slot.material and slot.material.name == "khaki":       # the port's frame and well are dark, so the lamp reads against them
                    slot.material = M.MATS[CORE]
        light = bpy.data.lights.new(f"EyeGlow{tag}", "POINT")
        light.energy, light.color, light.shadow_soft_size = 14.0, (1.0, 0.5, 0.18), 0.05
        lamp = bpy.data.objects.new(f"EyeGlow{tag}", light)
        bpy.context.scene.collection.objects.link(lamp)
        lamp.parent = host
        lamp.matrix_local = Matrix(frame) @ T((s * EYE["x"], EYE["front"] - 0.16, EYE["z"]))
        out += objs + [lamp]
    return out


def cockpit(b):
    """COCKPIT DETAIL: what stands in the visor's slit, dark glass leaning back under the brow in a dark pit; two
    aerials on the hump (REAR VIEW)."""
    b["pit"].box(T((0, 0.6, 1.63)), (0.82, 0.12, 0.15))
    b["glass"].box(T((0, 0.655, 1.63)) @ RX(12), (0.8, 0.025, 0.14))
    for s in (-1, 1):
        b["gunmetal"].cylinder(T((s * 0.3, -0.85, 2.36)), 0.012, 0.5, 8)
        b["gunmetal"].cylinder(T((s * 0.3, -0.85, 2.15)), 0.03, 0.1, 10)
    return b


def spine(b):
    """BACK DETAIL (radiators and power distribution): in the open spine a ribbed power column between two rails,
    a valve block at its head, a pipe each side."""
    d, m = b["gunmetal"], b["machine"]
    d.box(T((0, -0.86, 0.95)), (0.52, 0.08, 1.3))
    for j in range(10):
        m.box(T((0, -0.93, 0.4 + 0.115 * j)), (0.3, 0.14, 0.07))
    d.box(T((0, -0.95, 0.95)), (0.2, 0.1, 1.2))
    m.box(T((0, -0.98, 1.5)), (0.42, 0.2, 0.2))
    for s in (-1, 1):
        d.cylinder(F((s * 0.22, -0.95, 0.9), Z, Y), 0.035, 1.3, 12)
        m.cylinder(F((s * 0.14, -1.02, 0.7), Z, Y), 0.05, 0.8, 12)
        d.cylinder(F((s * 0.13, -1.09, 1.5), (0, -1, 0), Z), 0.05, 0.06, 10)
    return b


# --- arms -------------------------------------------------------------------------------------------------------------------

def upper_arm(b, plates=True):
    """HERO VIEW and ELBOW ASSEMBLY (protected actuation), the upper arm, the right one drawn. Origin at the
    shoulder's hinge under the block, the elbow 0.6 m down. Short: the library's shoulder stub and elbow shroud
    are its body; over them one outer plate and a front plate."""
    if not plates:
        chunk(b[CORE], box(-0.43, 0.43, -0.4, 0.42, -0.5, 0.3))
        return b
    plate(b, "outer", (0.44, 0.02, -0.1), X, Z, 0.78, 0.4, top=0.86, lift=0.08, flare=0.07)
    plate(b, "front", (0.0, 0.43, -0.1), Y, Z, 0.8, 0.38, lift=0.06, flare=0.06)
    return b


def forearm(b, side="R", plates=True):
    """FOREARM CANNON (integrated ballistic weapon). Origin at the elbow, the forearm down -z. The library's cannon
    in its housing at 0.64 of size M (the first pass had 0.7): the housing 0.83 m across and 1.2 m long with its
    rear end 0.17 m behind the elbow, so the elbow sits inside it and the gun rides further back; the hero view's
    right barrel is a calibre longer than the left."""
    k = CANNON["scale"]
    if not plates:
        chunk(b[CORE], box(-0.39, 0.39, -0.37, 0.37, CANNON["seat"] - k * (0.3 + CANNON["length"] + 0.3), CANNON["seat"] - k * 0.3))
        b["gunmetal"].cylinder(T((0, 0, (CANNON["seat"] - k * (0.3 + CANNON["length"]) + muzzle(side).z) / 2)), 0.1, -muzzle(side).z + CANNON["seat"] - k * (0.3 + CANNON["length"]), 16)
        return b
    gun = M.Build(b.name + ".Cannon", b.host, Matrix(b.to_host) @ T((0, 0, CANNON["seat"])) @ RX(-90) @ Matrix.Scale(k, 4))
    weapons_ballistic.breaker_cannon(gun, "M", housing=True, calibres=CANNON["calibres"][side], length=CANNON["length"])
    gun.done()
    return b


# --- pelvis and legs --------------------------------------------------------------------------------------------------------

def pelvis(b, plates=True):
    """HERO and REAR VIEW, the pelvis. Origin on the hips' axis, mid span. A block between the hip carriers with a
    keel under it, an outrigger each side over the hip's yaw ring; in front the codpiece, a deep wedge hanging to
    1.15 m under the hips, one big plate over a small lower one; behind, a rear plate as long."""
    k, d = b[CORE], b["gunmetal"]
    chunk(k, box(-0.3, 0.3, -0.52, 0.52, -0.5, 0.32))
    chunk(k, box(-0.32, 0.32, -0.44, 0.44, -1.0, -0.4))
    chunk(k, [(0.42, 0.5, 0.26), (0.42, 0.5, -0.4), (0.4, 0.78, 0.16), (0.38, 0.8, -0.42), (0.3, 0.5, -1.12), (0.3, 0.68, -1.12)], True)   # the codpiece's wedge
    chunk(k, [(0.44, -0.5, 0.24), (0.42, -0.74, 0.12), (0.38, -0.72, -1.05), (0.38, -0.5, -1.1)], True)
    for s in (-1, 1):
        chunk(d, [(s * 0.2, y, z) for y in (-0.36, 0.36) for z in (-0.1, 0.3)] + [(s * 0.66, y, z) for y in (-0.4, 0.4) for z in (0.3, 0.63)] + [(s * 0.56, y, 0.63) for y in (-0.4, 0.4)])
        chunk(d, [(s * x, y, z) for x, yy in ((0.6, 0.42), (1.2, 0.46), (1.52, 0.3)) for y in (-yy, yy) for z in (0.55, 0.64)])
    if not plates:
        return b
    boxplate(b, "cod", (0.42, 0.81, -0.44), (-0.42, 0.81, -0.44), (0.42, 0.79, 0.2), (-0.42, 0.79, 0.2), lift=0.1, flare=0.07, t=0.07)
    boxplate(b, "cod_low", (0.33, 0.7, -1.1), (-0.33, 0.7, -1.1), (0.4, 0.81, -0.5), (-0.4, 0.81, -0.5), lift=0.05, flare=0.05)
    plate(b, "rear", (0, -0.74, -0.18), (0, -1, 0.04), Z, 0.86, 0.66, lift=0.09, flare=0.07, t=0.07)
    plate(b, "rear_low", (0, -0.73, -0.8), (0, -1, -0.03), Z, 0.74, 0.54, top=0.9, lift=0.05, flare=0.05)
    return b


def waist(b):
    """The waist's slew ring: a toothed outer race on the pelvis, the torso's abdomen on the inner; two pinion
    drives. Not drawn by the sheet (the head's chin and the codpiece cover it); a turret needs one."""
    d, m = b["gunmetal"], b["machine"]
    d.lathe(T((0, 0, 0.26)), [(0.4, 0), (0.62, 0), (0.62, 0.1), (0.56, 0.12), (0.4, 0.12)], 48)
    for j in range(40):
        m.box(T((0, 0, 0.31)) @ Matrix.Rotation(2 * math.pi * j / 40, 4, "Z") @ T((0.635, 0, 0)), (0.04, 0.05, 0.07))
    for s in (-1, 1):
        m.cylinder(T((s * 0.3, -0.64, 0.3)), 0.07, 0.2, 14)
    return b


def hip_yaw(b):
    """The hip's yaw ring, the right one drawn (kept from the first pass). Origin on the hips' axis in the leg's
    plane. A slew ring lying flat over the hip carrier, its upper race on the pelvis's outrigger, its lower on the
    carrier, a pinion drive behind: the axis the walk track found missing. The sheet covers it; the hero view's
    right foot, toed out, is what it does."""
    d, m = b["gunmetal"], b["machine"]
    d.lathe(T((0, 0, 0.45)), [(0.2, 0), (0.42, 0), (0.42, 0.045), (0.38, 0.1), (0.2, 0.1)], 40)
    m.bolts(T((0, 0, 0.5)), 0.34, 14, 0.022, 0.03)
    m.cylinder(T((-0.1, -0.5, 0.42)), 0.07, 0.24, 14)
    return b


def tasset(b, plates=True):
    """HERO VIEW, the plates over the hip, the right side drawn. Origin on the hip's axis in the leg's plane; they
    ride the hip carrier, so they yaw with the leg. The carrier's roof, and hung from it one deep front tasset
    leaning out over the thigh and a shallower rear one."""
    chunk(b[CORE], [(-0.86, y, z) for y in (-0.52, 0.56) for z in (-0.12, 0.46)] + [(0.42, y, z) for y in (-0.46, 0.5) for z in (0.3, 0.46)])
    if not plates:
        return b
    plate(b, "front", (-0.2, 0.6, -0.06), (0.06, 1, 0.12), Z, 1.24, 0.96, top=0.84, lift=0.1, flare=0.08, t=0.07)
    plate(b, "rear", (-0.24, -0.56, 0.02), (0.06, -1, 0.12), Z, 1.1, 0.74, top=0.86, lift=0.08, flare=0.06)
    return b


THIGH = [px(-0.66, 0.74, [(0.5, 0.42), (0.76, 0.1), (0.8, -0.72), (0.66, -1.12), (-0.55, -1.12), (-0.7, -0.4), (-0.5, 0.3)]),
         px(0.72, 0.9, [(0.44, -0.1), (0.5, -0.86), (-0.38, -0.86), (-0.44, -0.2)])]


def thigh(b, plates=True):
    """HERO VIEW, the thigh, the right one drawn. Origin on the hip's axis, the knee at z -1.27. Massed to the hero
    view, where a leg is as wide as the head is tall: a block 1.3 m across and 1.4 m deep, its front bulging over
    the knee, a boss on its outer side. Plates: one big cuisse down the front under a short upper one that leans
    back to the hip, a lap over the knee, the boss's plate, a rear and an inner plate."""
    for pts in THIGH:
        chunk(b[CORE], pts)
    if not plates:
        return b
    boxplate(b, "cuisse", (0.76, 0.82, -0.72), (-0.38, 0.82, -0.72), (0.76, 0.78, 0.08), (-0.38, 0.78, 0.08), lift=0.13, flare=0.09, t=0.08)
    boxplate(b, "cuisse_in", (-0.44, 0.82, -0.66), (-0.68, 0.82, -0.66), (-0.44, 0.79, -0.1), (-0.68, 0.79, -0.1), lift=0.05, flare=0.04)
    boxplate(b, "cuisse_top", (0.7, 0.77, 0.12), (-0.62, 0.77, 0.12), (0.64, 0.52, 0.42), (-0.56, 0.52, 0.42), lift=0.06, flare=0.05)
    boxplate(b, "knee_lap", (0.62, 0.68, -1.1), (-0.54, 0.68, -1.1), (0.66, 0.81, -0.76), (-0.58, 0.81, -0.76), lift=0.05, flare=0.04)
    plate(b, "outer", (0.91, 0.04, -0.48), X, Z, 0.84, 0.7, top=0.86, lift=0.08, flare=0.07, t=0.07)
    plate(b, "outer_top", (0.75, 0.05, 0.1), X, Z, 0.96, 0.28, lift=0.04, flare=0.04)
    plate(b, "rear", (0.04, -0.63, -0.76), (0, -1, -0.2), Z, 1.26, 0.6, lift=0.07, flare=0.06)
    plate(b, "inner", (-0.67, 0.05, -0.42), -X, Z, 1.1, 0.9, lift=0.05, flare=0.05)
    return b


SHIN = [px(-0.6, 0.62, [(0.62, 0.42), (0.92, 0.14), (0.96, -0.4), (0.74, -0.52), (0.4, -0.52), (0.4, 0.3)]),         # the knee guard
        px(-0.72, 0.76, [(0.5, -0.24), (0.84, -0.46), (0.88, -1.15), (0.66, -1.3), (-0.1, -1.3), (-0.1, -0.24)]),     # the shin's front
        px(0.74, 0.9, [(0.54, -0.42), (0.6, -1.1), (-0.3, -1.1), (-0.36, -0.48)]),                                     # the outer boss
        box(-0.76, 0.8, -0.6, 0.76, -1.42, -1.22)]                                                                   # the ankle cuff


def shin(b, plates=True):
    """HERO VIEW and LOWER LEG (REAR), the shin, the right one drawn. Origin at the knee, the ankle at z -1.47. The
    library's actuator housing is its back (joints.twin_rams_lowerleg: the recess in its rear face, the twin rams,
    kept from the first pass); before it the mass the hero view shows: a knee guard standing 0.9 m in front of the
    knee, a shin block 1.4 m across, a boss on the outer side, a cuff round the ankle. Plates: the knee cap and its
    brow, one big greave, the boss's plate, an inner plate, a cheek either side of the recess; the cuff is bare mass (a shell that narrow folds its wall)."""
    for pts in SHIN:
        chunk(b[CORE], pts)
    if not plates:
        chunk(b[CORE], box(-0.67, 0.67, -0.55, 0.55, -1.17, -0.17))      # where the library's housing stands
        return b
    plate(b, "kneecap", (0.01, 0.95, -0.13), (0, 1, 0.07), Z, 1.0, 0.5, top=0.74, lift=0.12, flare=0.08, t=0.07)
    plate(b, "knee_brow", (0.01, 0.78, 0.28), (0, 0.7, 0.75), Z, 1.06, 0.38, top=0.86, lift=0.05, flare=0.05)
    plate(b, "greave", (0.02, 0.87, -0.82), (0, 1, -0.06), Z, 1.44, 0.6, top=0.78, lift=0.1, flare=0.09, t=0.08)
    plate(b, "outer", (0.91, 0.12, -0.77), X, Z, 0.86, 0.64, top=0.8, lift=0.08, flare=0.07)
    plate(b, "inner", (-0.73, 0.2, -0.78), -X, Z, 0.92, 0.94, top=0.8, lift=0.06, flare=0.06)
    for s, tag in ((1, "outer"), (-1, "inner")):
        plate(b, "cheek_" + tag, (s * 0.5, -0.56, -0.67), -Y, Z, 0.2, 0.9, lift=0.05, flare=0.03)
    return b


def foot(b, plates=True):
    """FOOT DETAIL (multi-section design), the right one drawn. Origin at the ankle, the sole 0.62 m below it. A
    base block 1.7 m across under the ankle; three toes splayed 14 degrees, each a root block and a toe cap, the
    middle one longer; two heel blocks; a bearing cap on each side of the ankle (the hero view's round cap). Plates:
    an instep from the ankle down onto the toes' roots, a plate on each toe's root."""
    k = b[CORE]
    g = -DIMS["ankle_z"]
    chunk(k, [(x, y, z) for x in (-0.84, 0.84) for y in (-0.62, 0.7) for z in (g, g + 0.26)] + [(x, y, -0.16) for x in (-0.66, 0.66) for y in (-0.5, 0.54)])
    toes = ((-0.6, 14, 0.0), (0.0, 0, 0.16), (0.6, -14, 0.0))
    for j, (x, turn, reach) in enumerate(toes):
        toe = T((x, 0.52, g)) @ RZ(turn)
        chunk(k, [toe @ Vector(p) for p in ((-0.29, 0, 0), (0.29, 0, 0), (-0.29, 0.5 + reach, 0), (0.29, 0.5 + reach, 0), (-0.27, 0, 0.6), (0.27, 0, 0.6), (-0.25, 0.48 + reach, 0.48), (0.25, 0.48 + reach, 0.48))])
        chunk(k, [toe @ Vector(p) for p in ((-0.27, 0.53 + reach, 0), (0.27, 0.53 + reach, 0), (-0.25, 0.88 + reach, 0), (0.25, 0.88 + reach, 0), (-0.25, 0.53 + reach, 0.4), (0.25, 0.53 + reach, 0.4), (-0.22, 0.84 + reach, 0.25), (0.22, 0.84 + reach, 0.25))])
    for s in (-1, 1):
        heel = T((s * 0.46, -0.56, g)) @ RZ(180 - 12 * s)
        chunk(k, [heel @ Vector(p) for p in ((-0.3, 0, 0), (0.3, 0, 0), (-0.28, 0.56, 0), (0.28, 0.56, 0), (-0.28, 0, 0.48), (0.28, 0, 0.48), (-0.24, 0.52, 0.22), (0.24, 0.52, 0.22))])
        b["gunmetal"].lathe(F((s * 0.84, 0, -0.06), (s, 0, 0), Z), [(0, 0), (0.26, 0), (0.26, 0.05), (0.22, 0.09), (0.12, 0.09), (0.12, 0.13), (0, 0.13)], 32)
    if not plates:
        return b
    for j, (x, turn, reach) in enumerate(toes):
        local = M.Build(b.name, b.host, Matrix(b.to_host) @ T((x, 0.52, g)) @ RZ(turn))
        plate(local, f"toe{j}", (0, 0.25 + reach / 2, 0.54), (0, 0.24, 1), Y, 0.5, 0.46 + reach, lift=0.05, flare=0.04)
    boxplate(b, "instep", (0.66, 0.72, -0.34), (-0.66, 0.72, -0.34), (0.56, 0.44, -0.02), (-0.56, 0.44, -0.02), lift=0.07, flare=0.06)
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


def detail(only=None, done=set()):
    """Surface detail on the recorded plates (PLATES), each kind where the sheet draws it: the radiator banks
    through the housings' rear plates, the 03 on the mech's left block's face and on the head's left cheek, a hatch
    on the hood, lifting eyes on the blocks' roofs and the housings' caps, bolt heads at the corners of the big
    plates and a rivet seam inside their edges, a panel line across the tall ones, vent slots on the outer plates.
    No cut-in scratches: the first pass's read as stars at figure scale; wear is the paint's. A plate is done once
    (`done`), so breaker.py can call this part by part before each part is frozen."""
    count = 0
    for name, info in sorted(PLATES.items()):
        if name in done or name not in bpy.data.objects or (only and not any(name.startswith(o) for o in only)):
            continue
        done.add(name)
        tag = name.split(".")[-1]
        left, mass = tag.endswith("_l"), info.get("mass")
        tag = tag[:-2] if mass and tag[-2:] in ("_l", "_r") else tag
        skin = None
        w, h = info["w"], info["h"]
        jobs = []
        if min(w, h) > 0.42 and not mass:
            jobs.append(lambda: [S.rivet_row(skin, S.along(skin, rim, spacing=0.09, offset=0.04, margin=0.07), r=0.01) for rim in skin.creases(shortest=0.2)[:4]])
        if min(w, h) > 0.4:
            jobs.append(lambda: S.bolt_row(skin, [_face(skin, info, sx * (w / 2 - 0.09), sy * (h / 2 - 0.09)) for sx in (-1, 1) for sy in (-1, 1)], r=0.02))
        if tag == "bank":
            jobs.append(lambda: S.radiator_bank(skin, _face(skin, info, 0, 0.0), size=(w - 0.2, h - 0.24), style="breaker", count=16, depth=0.16))
        if mass and tag in ("face", "cheek") and left:
            jobs.append(lambda: S.numeral(skin, _face(skin, info, 0.0, 0.06 if tag == "face" else 0.0), "03", 0.3 if tag == "face" else 0.13))
        if tag == "back" and left:
            jobs.append(lambda: S.numeral(skin, _face(skin, info, 0.0, 0.2), "03", 0.16))
        if tag == "hood":
            jobs.append(lambda: S.hatch(skin, _face(skin, info, 0, -0.1), size=(0.44, 0.4), latches=2, coaming=0.02))
        if tag in ("roof", "radcap"):
            jobs.append(lambda: [S.lifting_eye(skin, _face(skin, info, sx * (w / 2 - 0.14), h / 2 - 0.14, roll=90), size=0.08) for sx in (-1, 1)])
        if tag in ("cuisse", "greave", "cod", "front") or (mass and tag in ("glacis", "outer")):
            jobs.append(lambda: S.panel_line(skin, ("line", tuple(info["c"] - info["up"].cross(info["n"]) * (w / 2 - 0.1) - info["up"] * (h * 0.22) + info["n"] * 0.5),
                                                    tuple(info["c"] + info["up"].cross(info["n"]) * (w / 2 - 0.1) - info["up"] * (h * 0.22) + info["n"] * 0.5), tuple(-info["n"])), gap=0.018))
        if tag == "outer" and name.startswith("Thigh"):
            jobs.append(lambda: S.vent_slots(skin, [_face(skin, info, 0, (j - 1) * 0.08 + h * 0.16) for j in range(3)], width=min(0.3, w * 0.5), height=0.03, depth=0.04))
        if not jobs:
            continue
        skin = S.Skin(name)
        _each(*jobs)
        if hasattr(skin, "prune"):
            skin.prune()
        skin.commit()
        count += 1
    print("DETAIL", count, "plates", flush=True)
    return count
