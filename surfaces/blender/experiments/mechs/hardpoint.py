"""Hardpoints and the tools the weapon families share. Runs inside Blender beside mechlib.

A weapon is a function `name(b, size="M", **params)` in one of the family modules (weapons_ballistic, weapons_missile,
weapons_energy, weapons_rotary, weapons_sensor, weapons_forearm). It takes a mechlib.Build, draws in its own frame
(origin where its docstring says, firing along +y, z up, metres at size M) and ends in `mount(...)`, which sets the
plug on its mount frame and records the frames. Size is a class, not a zoom: SIZES gives each class a scale for the
weapon's body and a socket radius of its own, and each weapon keys its counts (ports, tubes, bands, fins) on the
class. The registry (REGISTRY, filled by @weapon) carries what the bench and the catalog need: the Aetheria
HardpointType, the concept sheet and crop, the bench view and the parameter sweeps.

Tools here, each used by more than one weapon:

  weapon / REGISTRY          the registry decorator: hardpoint type, concept crop, bench view, sweeps
  begin / mount / socket     size class to scale; the weapon's plug and frames; the mech's socket ring (the bench
                             draws it, a mech would own it)
  embed                      a weapon drawn inside another's Build at a frame and a scale (a forearm that carries
                             a laser draws the laser, not a likeness of it)
  ring                       a closed section turned about an axis: a ring with a hole, uncapped
  drilled                    a Geo minus a Geo, by an exact Boolean, added to a third: real ports, bores and mouths
  barrel                     a turned barrel from (station, radius) pairs with a true bore
  bands / rails              raised rings on a barrel; straight bars along it (rails, flutes, lugs)
  muzzle_brake               pepperpot (round ports), slotted (long ports), box (a slab-sided box with side slots)
  recoil_sleeve              a cradle sleeve with a bright recoil rod pair
  feed_chute                 a linked ammunition chute through points
  tube_grid                  a block drilled with cols x rows launch tubes, lips and missile noses
  hinged_cover               a cover plate on a hinge barrel, swung open by an angle
  lens / coil_stack / heat_fins   a stepped bezel with a glass; emitter coils; a fin pack
  louvres                    a framed recess of slanted slats
  shot_fit                   mechlib.shot with the camera fitted to the parts' corners as the lens sees them, not
                             to the scene's bounding sphere: a long part fills its frame
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

import mechlib as M

F, T = M.frame_at, Matrix.Translation
RX = lambda deg: Matrix.Rotation(math.radians(deg), 4, "X")  # noqa: E731
RY = lambda deg: Matrix.Rotation(math.radians(deg), 4, "Y")  # noqa: E731
RZ = lambda deg: Matrix.Rotation(math.radians(deg), 4, "Z")  # noqa: E731
ALONG_Y = F((0, 0, 0), (0, 1, 0), (0, 0, 1))  # a frame whose z is the weapon's y: lathes that run down the bore


def Y(y=0.0, x=0.0, z=0.0):
    """The bore frame at a point: z forward (the weapon's +y), y up."""
    return T((x, y, z)) @ ALONG_Y


# k: the body's scale against size M. r: the socket's bore radius in metres. bolts, lugs: the socket's own counts.
SIZES = {"S": {"k": 0.62, "r": 0.15, "bolts": 6, "lugs": 2}, "M": {"k": 1.0, "r": 0.25, "bolts": 8, "lugs": 3}, "L": {"k": 1.55, "r": 0.4, "bolts": 12, "lugs": 4}}
REGISTRY = {}


def weapon(hardpoint, concept, sheet=None, crop=None, view=(-25, 8, 0.8), sweeps=()):
    """Registers a weapon. hardpoint: Aetheria's HardpointType (Ballistic, Energy, Launcher, Sensors). concept: the
    mech and inset. sheet, crop: the sheet's file and the crop's box in 1024ths. view: the bench's (azimuth,
    elevation, margin). sweeps: [(label, params)] rendered beside the default."""
    def wrap(fn):
        REGISTRY[fn.__name__] = {"fn": fn, "hardpoint": hardpoint, "concept": concept, "sheet": sheet, "crop": crop, "view": view, "sweeps": list(sweeps), "family": fn.__module__}
        return fn
    return wrap


def pick(size, s, m, l):
    return {"S": s, "M": m, "L": l}[size]


def begin(b, size):
    """Scales the Build to the size class. Returns k; a length that must stay true metres is written x / k."""
    k = SIZES[size]["k"]
    b.to_host = (Matrix.Identity(4) if b.to_host is None else Matrix(b.to_host)) @ Matrix.Scale(k, 4)
    return k


def mount(b, size, frame, stand=0.3, muzzle=None, mat="gunmetal"):
    """The weapon's plug on `frame` (origin on the interface, z out of the weapon toward the mech): a neck `stand`
    long back to the body, a bolted flange, a spigot with the class's bayonet lugs. Records b.frames (mount, muzzle)
    in the host's frame and b.size."""
    spec, k = SIZES[size], SIZES[size]["k"]
    r = spec["r"] / k
    g = b[mat]
    g.lathe(frame @ T((0, 0, -stand)), [(0.86 * r, 0), (0.86 * r, stand - 0.5 * r), (1.22 * r, stand - 0.46 * r), (1.22 * r, stand - 0.24 * r), (0.7 * r, stand - 0.24 * r), (0.7 * r, stand - 0.03 * r),
                                        (0.64 * r, stand), (0.3 * r, stand), (0.3 * r, stand - 0.1 * r), (0, stand - 0.1 * r)], 40)
    b["machine"].bolts(frame @ T((0, 0, -0.5 * r)) @ RX(180), 1.04 * r, spec["bolts"], 0.07 * r, 0.06 * r)
    for j in range(spec["lugs"]):
        g.box(frame @ RZ(360 * j / spec["lugs"]) @ T((0.72 * r, 0, -0.1 * r)), (0.16 * r, 0.3 * r, 0.12 * r))
    to_host = Matrix(b.to_host)
    b.frames = {"mount": to_host @ frame}
    if muzzle is not None:
        b.frames["muzzle"] = to_host @ muzzle
    b.size = size
    return b


def embed(b, fn, at, scale=1.0, plug=False, **params):
    """Draw the weapon `fn` (size M, its own frame) into Build `b` at frame `at`, scaled. Its geometry joins b's, a
    material at a time. Without `plug` its own mount (neck, flange, spigot) is left out: the host carries it.
    Returns the weapon's frames (mount, muzzle) in b's frame."""
    global mount
    sub = M.Build(b.name + "." + fn.__name__)
    keep = mount
    if not plug:
        def mount(build, size, frame, stand=0.3, muzzle=None, mat="gunmetal"):  # noqa: F811  frames only
            build.frames = {"mount": Matrix(build.to_host) @ frame, **({"muzzle": Matrix(build.to_host) @ muzzle} if muzzle is not None else {})}
            return build
    try:
        fn(sub, size="M", **params)
    finally:
        mount = keep
    to = Matrix(at) @ Matrix.Scale(scale, 4)
    for mat, geo in sub.geos.items():
        mesh = bpy.data.meshes.new("embed")
        geo.bm.to_mesh(mesh)
        geo.bm.free()
        mesh.transform(to)
        b[mat].bm.from_mesh(mesh)
        bpy.data.meshes.remove(mesh)
    return {k: to @ v for k, v in getattr(sub, "frames", {}).items()}


def socket(b, frame, size, mat="socket", base=True):
    """The mech's side of a hardpoint on `frame` (the weapon's mount frame, in metres, unscaled): a collar the
    spigot enters, slotted for the class's lugs, on a bolted ring, on a square base plate."""
    spec = SIZES[size]
    r = spec["r"]
    if mat not in M.MATS:
        M.material("socket", (0.16, 0.19, 0.22), 0.5, 0.45, coat=0.2)
    x, y, z = (frame.to_3x3().col[i].normalized() for i in range(3))
    at = Matrix((x, y, z)).transposed().to_4x4()
    at.translation = frame.translation
    solid, cut = M.Geo(), M.Geo()
    ring(solid, at, [(0.74 * r, 0.0), (1.0 * r, 0.0), (1.0 * r, 0.18 * r), (1.5 * r, 0.18 * r), (1.5 * r, 0.42 * r), (0.74 * r, 0.42 * r)], 40)
    for j in range(spec["lugs"]):
        cut.box(at @ RZ(360 * j / spec["lugs"]) @ T((0.8 * r, 0, 0.1 * r)), (0.34 * r, 0.36 * r, 0.3 * r))
    drilled(b[mat], solid, cut)
    b["machine"].bolts(at @ T((0, 0, 0.18 * r)) @ RX(180), 1.26 * r, spec["bolts"], 0.075 * r, 0.06 * r, start=math.pi / spec["bolts"])
    if base:
        b[mat].prism(at @ T((0, 0, 0.42 * r)), M.rect(3.5 * r, 3.5 * r, 0.5 * r), 0.3 * r, 0.06 * r)
        b["frame"].box(at @ T((0, 0, 0.72 * r + 0.3 * r)), (2.2 * r, 2.2 * r, 0.6 * r))
    return b


# --- solids ------------------------------------------------------------------------------------------------------

def drilled(target, solid, cutters, solver="EXACT"):
    """target (a Geo) gains `solid` minus `cutters` (both Geos, both used up). The Boolean is Blender's exact one, on
    two throwaway objects."""
    a, c = solid.to_object("_drill_solid", "frame"), cutters.to_object("_drill_cut", "frame")
    mod = a.modifiers.new("Drill", "BOOLEAN")
    mod.operation, mod.object, mod.solver = "DIFFERENCE", c, solver
    M.update()
    mesh = bpy.data.meshes.new_from_object(a.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    target.bm.from_mesh(mesh)
    for obj in (a, c):
        old = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.meshes.remove(old)
    bpy.data.meshes.remove(mesh)
    return target


def barrel(g, at, stations, bore, depth=None, lip=0.0, segments=48):
    """A turned barrel along at's z: `stations` are (z, radius) of the outside, breech to muzzle; the muzzle face
    turns in to `bore` (past a countersunk `lip` when given) and the bore runs back `depth` (default: nearly all)."""
    z1 = stations[-1][0]
    depth = depth if depth is not None else 0.9 * (z1 - stations[0][0])
    profile = [(r, z) for z, r in stations]
    if lip:
        profile += [(bore + lip, z1), (bore, z1 - lip)]
    else:
        profile += [(bore, z1)]
    profile += [(bore, z1 - depth), (0, z1 - depth)]
    return g.lathe(at, profile, segments)


def ring(g, at, section, segments=48):
    """A closed section of (radius, height) points turned about at's z: a ring with a hole through it, where
    Geo.lathe would cap both ends."""
    loops = [[g.bm.verts.new(at @ Vector((r * math.cos(2 * math.pi * k / segments), r * math.sin(2 * math.pi * k / segments), z))) for r, z in section] for k in range(segments)]
    n = len(section)
    for k in range(segments):
        a, c = loops[k], loops[(k + 1) % segments]
        for j in range(n):
            g.bm.faces.new((a[j], c[j], c[(j + 1) % n], a[(j + 1) % n]))
    return g


def bands(g, at, r, stations, w, h, segments=48):
    """Raised rings on a barrel of radius r at each station z: w wide, h proud, their edges chamfered."""
    c = 0.25 * min(w, h)
    for z in stations:
        ring(g, at @ T((0, 0, z - 0.5 * w)), [(r - 0.01, 0), (r + h - c, 0), (r + h, c), (r + h, w - c), (r + h - c, w), (r - 0.01, w)], segments)
    return g


def rails(g, at, r, z0, z1, n, w, h, phase=0.0):
    """n straight bars along a barrel from z0 to z1, standing h proud of radius r, w wide: rails, flutes, lugs."""
    for j in range(n):
        g.box(at @ RZ(phase + 360 * j / n) @ T((r + 0.5 * h - 0.01, 0, 0.5 * (z0 + z1))), (h + 0.02, w, z1 - z0))
    return g


def muzzle_brake(g, at, r, length, bore, kind="pepperpot", ports=8, rows=1, port=None, segments=48):
    """A muzzle brake from at's origin along its z. pepperpot: a drum with `rows` rings of `ports` round ports
    drilled to the bore. slotted: the same with long ports. box: a slab-sided box, its corners clipped, `ports`
    upright slots through each side and an open rectangular mouth."""
    solid, cut = M.Geo(), M.Geo()
    if kind == "box":
        w, h = 2 * r, 1.7 * r
        solid.prism(at, M.rect(w, h, 0.22 * r), length, 0.05 * r)
        cut.box(at @ T((0, 0, 0.5 * length + 0.1 * length)), (0.62 * w, 0.62 * h, length))
        pitch = 0.62 * length / ports
        for j in range(ports):
            cut.box(at @ T((0, 0, 0.3 * length + pitch * (j + 0.5))), (2.6 * r, 0.6 * h, 0.5 * pitch))
    else:
        c = 0.08 * r
        solid.lathe(at, [(bore, 0), (r - c, 0), (r, c), (r, length - c), (r - c, length), (bore, length)], segments)
        pr = port or 0.2 * r
        cut.cylinder(at @ T((0, 0, 0.5 * length)), bore, 1.3 * length, 32)
        pitch = length / (rows + 0.6)
        for row in range(rows):
            z = pitch * (row + 0.8)
            for j in range(ports):
                spoke = at @ T((0, 0, z)) @ RZ(360 * (j + 0.5 * (row % 2)) / ports) @ RY(90)
                if kind == "slotted":
                    cut.box(spoke @ T((0, 0, 0.5 * r)), (0.6 * pitch, 2 * pr, 1.2 * r))
                else:
                    cut.cylinder(spoke @ T((0, 0, 0.5 * r)), pr, 1.2 * r, 16)
    return drilled(g, solid, cut)


def recoil_sleeve(b, at, r, length, rods=2, mat="gunmetal"):
    """A recoil cradle round a barrel of radius r from at's origin along its z: a sleeve with a collar at each
    end, and `rods` bright recuperator rods in lugs along its sides."""
    g = b[mat]
    g.lathe(at, [(r, 0), (1.32 * r, 0), (1.36 * r, 0.03 * length), (1.36 * r, 0.14 * length), (1.22 * r, 0.16 * length), (1.22 * r, 0.84 * length), (1.36 * r, 0.86 * length),
                 (1.36 * r, 0.97 * length), (1.3 * r, length), (r, length)], 48)
    for j in range(rods):
        side = at @ RZ(180 * j + (0 if rods == 2 else 90))
        b["steel"].cylinder(side @ T((1.5 * r, 0, 0.55 * length)), 0.13 * r, 0.9 * length, 14)
        g.cylinder(side @ T((1.5 * r, 0, 0.2 * length)), 0.2 * r, 0.36 * length, 14)
        for z in (0.08, 0.92):
            g.box(side @ T((1.42 * r, 0, z * length)), (0.5 * r, 0.44 * r, 0.1 * length))
    return b


def feed_chute(b, points, w, h, pitch=None, mat="gunmetal", up=(1, 0, 0), teeth=True):
    """A linked ammunition chute through `points`: a flat link every `pitch`, each a frame w wide and h deep with
    a raised rib across it (and two teeth on its outer face when `teeth`), on a flexible core."""
    pts = [Vector(p) for p in points]
    pitch = pitch or 0.45 * h
    g, core = b[mat], b["rubber"]
    lengths = [(q - p).length for p, q in zip(pts, pts[1:])]
    total, travelled, k = sum(lengths), 0.0, 0
    n = max(2, int(total / pitch))
    for i in range(n):
        s = (i + 0.5) / n * total
        while k < len(lengths) - 1 and s > travelled + lengths[k]:
            travelled += lengths[k]
            k += 1
        u = (s - travelled) / lengths[k]
        tangent = (pts[k + 1] - pts[k]).normalized()
        if 0 < k and u < 0.5:
            tangent = ((pts[k] - pts[k - 1]).normalized().lerp(tangent, 0.5 + u)).normalized()
        elif k < len(lengths) - 1 and u >= 0.5:
            tangent = (tangent.lerp((pts[k + 2] - pts[k + 1]).normalized(), u - 0.5)).normalized()
        at = F(pts[k].lerp(pts[k + 1], u), tangent, up)     # z along the chute, y across it (the hinge axis)
        g.box(at, (h, w, 0.72 * total / n))
        g.box(at @ T((0.5 * h, 0, 0)), (0.12 * h, 0.9 * w, 0.4 * total / n))
        if teeth:
            for s_ in (-1, 1):
                g.box(at @ T((0, s_ * 0.52 * w, 0)), (0.7 * h, 0.08 * w, 0.5 * total / n))
    for p, q in zip(pts, pts[1:]):
        core.sweep([p, q], [(-0.4 * w, -0.35 * h), (0.4 * w, -0.35 * h), (0.4 * w, 0.35 * h), (-0.4 * w, 0.35 * h)], Vector(up).cross(q - p))
    return b


def arc_points(centre, r, a0, a1, n, axis="x"):
    """n + 1 points on a circle about `axis` through `centre`, angles in degrees from +y toward +z (axis x) or
    from +x toward +y (axis z)."""
    c, out = Vector(centre), []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        out.append(c + (Vector((0, math.cos(a), math.sin(a))) if axis == "x" else Vector((math.cos(a), math.sin(a), 0))) * r)
    return out


# --- launchers ---------------------------------------------------------------------------------------------------

def tube_grid(b, at, cols, rows, pitch, r, depth, block=None, lip=0.12, stagger=0.0, nose="warhead", mat="gunmetal", round_block=0.0, recess=0.35):
    """cols x rows launch tubes drilled into a block. `at`: the block's face centre, z out of the mouths, x across,
    y up. pitch: (across, up) or one number. `block`: (width, height) of the block, default the grid plus a margin.
    Each tube has a raised lip ring (`lip`, a fraction of r; 0 for none) and a missile whose nose sits `recess` x
    depth down the tube; `stagger` shifts odd columns down by that fraction of the pitch. Returns (width, height)."""
    px, py = (pitch, pitch) if isinstance(pitch, (int, float)) else pitch
    w, h = block or ((cols - 1) * px + 2 * r + 0.5 * px - 0.0, (rows - 1) * py + 2 * r + 0.5 * py + abs(stagger) * py)
    solid, cut = M.Geo(), M.Geo()
    solid.prism(at @ T((0, 0, -depth)), M.rect(w, h, round_block), depth, 0.0)
    spots = []
    for c in range(cols):
        for q in range(rows):
            x = (c - 0.5 * (cols - 1)) * px
            y = (0.5 * (rows - 1) - q) * py - (stagger * py * (c % 2)) + 0.5 * abs(stagger) * py
            spots.append((x, y))
            cut.cylinder(at @ T((x, y, -0.5 * depth + 0.06 * depth)), r, depth, 28)
    drilled(b[mat], solid, cut)
    if nose not in M.MATS:
        M.material("warhead", (0.16, 0.05, 0.03), 0.1, 0.45, coat=0.3)
        M.material("warhead_grey", (0.2, 0.2, 0.2), 0.2, 0.4)
    for x, y in spots:
        spot = at @ T((x, y, 0))
        if lip:
            l = lip * r
            ring(b["machine"], spot, [(r, -l), (r, 0.6 * l), (r + 0.3 * l, l), (r + 0.8 * l, l), (r + l, 0.7 * l), (r + l, -l)], 28)
        if nose:
            z = -recess * depth
            b[nose].lathe(spot @ T((0, 0, z - 0.6 * r)), [(0.82 * r, -1.2 * r), (0.82 * r, 0), (0.7 * r, 0.3 * r), (0.4 * r, 0.52 * r), (0, 0.6 * r)], 20)
            b["machine"].lathe(spot @ T((0, 0, z - 0.6 * r)), [(0.84 * r, -0.1 * r), (0.84 * r, 0.02 * r)], 20)
    return w, h


def hinged_cover(b, hinge, w, h, t, open_deg=70.0, mat="khaki", ribs=2, strut=True):
    """A cover plate on a hinge. `hinge`: the hinge line's middle, x along it, y across the shut plate, z out of
    the mouth it covers. The plate is w along the hinge and h across, swung `open_deg` about the hinge; knuckles
    along the barrel, `ribs` stiffeners on its outside, and a strut from the frame when `strut`."""
    g, d = b[mat], b["gunmetal"]
    d.rod(hinge @ Vector((-0.5 * w, 0, 0)), hinge @ Vector((0.5 * w, 0, 0)), 0.5 * t, 12)
    for u in (-0.36, 0.0, 0.36):
        d.cylinder(hinge @ T((u * w, 0, 0)) @ RY(90), 0.75 * t, 0.16 * w, 12)
    leaf = hinge @ RX(open_deg)
    g.prism(leaf @ T((0, 0.5 * h + 0.5 * t, -0.5 * t)), M.rect(w, h, 0.06 * min(w, h)), t, 0.25 * t)
    for j in range(ribs):
        x = (j + 0.5) / ribs * w - 0.5 * w
        g.box(leaf @ T((x, 0.5 * h + 0.5 * t, 0.5 * t + 0.2 * t)), (0.1 * w, 0.8 * h, 0.4 * t))
    if strut:
        for s in (-1, 1):
            d.rod(hinge @ Vector((s * 0.46 * w, 0.42 * h, -0.2 * t)), leaf @ Vector((s * 0.46 * w, 0.55 * h, -0.5 * t)), 0.22 * t, 8)
    return b


# --- emitters and optics -----------------------------------------------------------------------------------------

def lens(b, at, r, glass="glass", steps=2, depth=None, mat="gunmetal", hood=0.0):
    """An optic along at's z: a bezel of `steps` rings stepping in to a domed glass set `depth` behind the rim;
    `hood` extends the outer ring forward as a shade."""
    depth = depth if depth is not None else 0.35 * r
    profile, ro = [(1.25 * r, hood - depth - 0.4 * r), (1.25 * r, hood), (1.12 * r, hood)], 1.12 * r
    for i in range(steps):
        z = hood - depth * (i + 1) / steps
        profile.append((ro, z))
        ro = (1.12 - 0.12 * (i + 1) / steps) * r
        profile.append((ro, z))
    profile.append((0, hood - depth))
    b[mat].lathe(at, profile, 36)
    b[glass].lathe(at @ T((0, 0, hood - depth)), [(0.98 * r, 0), (0.8 * r, 0.12 * r), (0.45 * r, 0.2 * r), (0, 0.23 * r)], 28)
    return b


def coil_stack(b, at, r, n, pitch, wire=None, mat="brass", core="gunmetal"):
    """n emitter coils along at's z on a core: each a round-section ring of radius r, `pitch` apart."""
    wire = wire or 0.3 * pitch
    b[core].cylinder(at @ T((0, 0, 0.5 * n * pitch)), r - 0.8 * wire, n * pitch, 24)
    for i in range(n):
        section = [(r + wire * math.cos(a), pitch * (i + 0.5) + wire * math.sin(a)) for a in (math.radians(45 * j) for j in range(8))]
        ring = [[b[mat].bm.verts.new(at @ Vector((q[0] * math.cos(t), q[0] * math.sin(t), q[1]))) for q in section] for t in (2 * math.pi * s / 28 for s in range(28))]
        for s in range(28):
            for j in range(8):
                b[mat].bm.faces.new((ring[s][j], ring[(s + 1) % 28][j], ring[(s + 1) % 28][(j + 1) % 8], ring[s][(j + 1) % 8]))
    return b


def heat_fins(g, at, w, h, n, pitch, t=None, taper=0.0):
    """A fin pack: n plates w by h standing on at's xy plane (x across, y up), spaced `pitch` along its z; `taper`
    clips the outer corners."""
    t = t or 0.32 * pitch
    for i in range(n):
        g.prism(at @ T((0, 0, (i - 0.5 * (n - 1)) * pitch - 0.5 * t)), M.rect(w, h, taper), t, 0.0)
    return g


def radial_fins(g, at, r0, r1, length, n, t):
    """n fins round a barrel along at's z, from radius r0 out to r1."""
    for j in range(n):
        g.box(at @ RZ(360 * j / n) @ T((0.5 * (r0 + r1), 0, 0.5 * length)), (r1 - r0, t, length))
    return g


def louvres(g, at, w, h, n, depth=0.05, frame=0.07, slant=25.0):
    """A framed recess of n slanted slats on a face: at's z out of the face, x along the slats, y up."""
    for y in (-0.5 * h, 0.5 * h):
        g.box(at @ T((0, y, 0.5 * depth)), (w + frame, frame, depth))
    for x in (-0.5 * w, 0.5 * w):
        g.box(at @ T((x, 0, 0.5 * depth)), (frame, h + frame, depth))
    pitch = (h - frame) / n
    for j in range(n):
        g.box(at @ T((0, -0.5 * (h - frame) + pitch * (j + 0.5), 0.3 * depth)) @ RX(slant), (w - frame, 0.75 * pitch, 0.25 * depth))
    return g


def slab_box(g, at, size, corner=0.0, chamfer=0.02):
    """A box whose long edges are clipped: at's z along `size[2]`, the section size[0] by size[1], centred."""
    return g.prism(at @ T((0, 0, -0.5 * size[2])), M.rect(size[0], size[1], corner), size[2], chamfer)


def bolt_grid(g, at, w, h, nx, ny, size):
    """Hex heads at the corners and along the edges of a w x h rectangle on at's xy plane."""
    for i in range(nx):
        for j in range(ny):
            if i in (0, nx - 1) or j in (0, ny - 1):
                g.cylinder(at @ T(((i / max(nx - 1, 1) - 0.5) * w, (j / max(ny - 1, 1) - 0.5) * h, 0.4 * size)), size, 0.8 * size, 6)
    return g


# --- the bench's camera ------------------------------------------------------------------------------------------

def shot_fit(rig, cam, azimuth, elevation, path, size, fill=0.86, lens=85.0):
    """mechlib.shot's view (azimuth 0 looks at the front, positive goes round to the left side), with the distance
    and the aim fitted to the bounding-box corners of every part as this lens sees them: the widest corner lands
    at `fill` of the half frame. M.shot fits the bounding sphere, which leaves a barrel seen along its length small
    in its frame."""
    scene = bpy.context.scene
    cam.data.lens = lens
    M.update()
    parts = [o for o in scene.objects if o.type in {"MESH", "CURVE", "FONT"} and not o.get("stage") and not o.hide_render]
    corners = [o.matrix_world @ Vector(c) for o in parts for c in o.bound_box]
    turn = Matrix.Rotation(math.radians(180 + azimuth), 3, "Z")
    el = math.radians(elevation)
    back = turn @ Vector((0.0, -math.cos(el), math.sin(el)))      # from the aim point toward the camera
    right = turn @ Vector((1.0, 0.0, 0.0))
    up = back.cross(right)
    wide = cam.data.sensor_width / 2 / lens
    tan_x, tan_y = (wide, wide * size[1] / size[0]) if size[0] >= size[1] else (wide * size[0] / size[1], wide)
    aim = sum(corners, Vector()) / len(corners)
    for _ in range(4):                                             # the aim and the distance settle each other
        xs, ys, zs = ([(c - aim).dot(axis) for c in corners] for axis in (right, up, back))
        d = max(max(abs(x) / (tan_x * fill) + z, abs(y) / (tan_y * fill) + z) for x, y, z in zip(xs, ys, zs))
        sx = [x / (d - z) for x, z in zip(xs, zs)]
        sy = [y / (d - z) for y, z in zip(ys, zs)]
        aim += right * (0.5 * (min(sx) + max(sx)) * d) + up * (0.5 * (min(sy) + max(sy)) * d)
    rig.location = aim
    rig.rotation_euler = (0, 0, math.radians(180 + azimuth))
    cam.location = Vector((0.0, -d * math.cos(el), d * math.sin(el)))
    cam.rotation_euler = (-cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.filepath = str(path)
    scene.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)
    print("RENDERED", path, flush=True)
