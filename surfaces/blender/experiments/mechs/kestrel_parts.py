"""KESTREL's components (concept sheet 29, images/29.webp), one function per component, each built to its inset of
the sheet for detail and to the front, rear, side and hero views for orientation and exposure. A function takes a
mechlib.Build and keyword sizes in metres at the sheet's 9.8 m, and draws in the Build's frame: x to the mech's
right, y forward, z up. A sided component is drawn as the mech's LEFT one (outboard is -x); the assembly mirrors it.

Armour is brokkr_kitbash.shell sheets (M.shell_action), cut by cut_many (M.cuts_action) and stood on ribs
(M.ribs_action); solid blocks (toes, the knee cap, the shoulder's shield) are M.mass, cut by M.cuts_on; machinery is
Geo on the Build. part_bench.py builds each alone; compare.py sets it beside its crop.

PARTS: name -> function. VIEWS: name -> (azimuth, elevation, margin, pitch) of the bench camera, the inset's side.
VARIANTS: name -> keyword sizes of a second build for the catalog. GROUND: origin heights on the bench."""
import math
from mathutils import Matrix, Vector
import mechlib as M

F, T = M.frame_at, Matrix.Translation
RX = lambda deg: Matrix.Rotation(math.radians(deg), 4, "X")
RY = lambda deg: Matrix.Rotation(math.radians(deg), 4, "Y")
RZ = lambda deg: Matrix.Rotation(math.radians(deg), 4, "Z")
ALONG_Y = F((0, 0, 0), (0, 1, 0), (0, 0, 1))        # a frame whose z is y: lathes and prisms that run forward
OUT = lambda x, y, z: F((x, y, z), (-1, 0, 0), (0, 0, 1))   # a frame on a left part's outer face: z out (-x), y up
P, D = "khaki", "gunmetal"


def red():
    if "sensor_red" not in M.MATS:
        M.material("sensor_red", (0.03, 0.005, 0.003), 0.0, 0.25, emission=((1.0, 0.12, 0.03), 4.0))
    return "sensor_red"


def both(cuts):
    """Each cut and its mirror across x, for a mirrored sheet: a ray reaches one side only."""
    out = []
    for cut in cuts:
        flip = lambda v: [-v[0], v[1], v[2]]
        out += [{**cut, "name": cut["name"] + "_l"}, {**cut, "name": cut["name"] + "_r", **{k: flip(cut[k]) for k in ("origin", "direction", "up", "axis") if k in cut}}]
    return out


def slab(name, origin, direction, up, length, gap=0.022, depth=0.016):
    return {"name": name, "part": "slab", "params": f"gap={gap:g}; length={length:g}; depth={depth:g}", "origin": list(origin), "direction": list(direction), "up": list(up)}


def box(name, origin, direction, width, height, depth, up=(0, 0, 1), lift=0.05, **kw):
    return {"name": name, "part": "box", "params": f"width={width:g}; height={height:g}; depth={depth:g}; lift={lift:g}", "origin": list(origin), "direction": list(direction), "up": list(up), **kw}


def cyl(name, origin, direction, r, depth, **kw):
    return {"name": name, "part": "cyl", "params": f"r={r:g}; depth={depth:g}", "origin": list(origin), "direction": list(direction), **kw}


def ribbed_drum(g, frame, r, length, ribs, groove=0.06):
    """A drum of raised bands: the shoulder's and the hip's bearing housing. z along the frame's z from 0 to length."""
    step = length / ribs
    profile = [(0.0, 0.0)]
    for k in range(ribs):
        z0 = k * step
        profile += [(r - groove, z0), (r - groove, z0 + 0.15 * step), (r, z0 + 0.25 * step), (r, z0 + 0.8 * step), (r - groove, z0 + 0.9 * step)]
    profile += [(r - groove, length), (0.0, length)]
    return g.lathe(frame, profile, 40)


# --- hull -----------------------------------------------------------------------------------------------------------

def hull(b, nose=2.56, drop=0.95, half=1.04, tail=1.5, slope=32.0, crest=1.72, number="07", lenses=4):
    """COCKPIT / SENSOR ARRAY (inset 1) and the hull of the front and hero views. Origin at the foot of the torso
    frame, on the waist's axis. A long wedge carried nose-down: a roof plate of two facets a side falling `slope`
    degrees (the front and hero views show its top; the side view draws it flatter) from the tail to a brow lip, its
    ridge `crest` above the origin there; under it the body, one mirrored sheet whose stem runs from under the brow
    down to a beak `drop` below the origin and `nose` ahead of it, creased down the stem, at the front corner, along
    the cheek and along the belly chine. The roof's edge runs on into the front corner and the chine into the beak:
    the hull's two flow lines. A sensor bay cut into the stem under the brow with `lenses` red lenses, two to a row;
    the number stencilled on the left cheek; panel breaks across the roof and down the cheeks; a port through each
    cheek for the shoulder's drum; a tooth notched out of the beak's edge. Under roof and body their frames."""
    g = b[D]
    k = nose / 2.56
    fall = math.tan(math.radians(slope))
    top = lambda y: crest - fall * y                # the roof's ridge line
    body = {"mirror": True, "rings": [
        [[0, 2.3 * k, top(2.3 * k) - 0.18], [0.52, 2.24 * k, top(2.3 * k) - 0.27], [half, 0.3, top(0.3) - 0.32], [0.92 * half, -tail, top(-tail) - 0.32]],
        [[0, 2.42 * k, 0.7 - drop], [0.46, 2.3 * k, 0.7 - drop], [half + 0.04, 0.3, 0.6], [0.95 * half, -tail, 1.5]],
        [[0, 2.5 * k, 0.33 - drop], [0.32, 2.38 * k, 0.35 - drop], [0.87 * half, 0.4, 0.0], [0.73 * half, -tail, 0.7]],
        [[0, nose, -drop], [0.16, 2.44 * k, 0.05 - drop], [0.5, 0.75, -0.2], [0.36, 0.2 - tail, 0.35]]],
        "creases": [{"column": 0, "from": 0, "to": 3, "weight": 1.0}, {"column": 1, "from": 0, "to": 3, "weight": 1.0}, {"ring": 1, "from": 1, "to": 3, "weight": 0.8},
                    {"ring": 2, "from": 1, "to": 3, "weight": 1.0}, {"ring": 2, "from": 0, "to": 1, "weight": 0.6}]}
    name = b.name + ".body"
    M.shell_action(name, M.face_out(body, (0, 1, 0)), b, P, thickness=0.035, levels=2, bevel=0.012)
    sh_z, bay = min(1.28, top(0) - 0.5), 0.5 * (body["rings"][0][0][2] + body["rings"][1][0][2])
    M.cuts_action(name, [box(name + ".bay", (0, 6, bay), (0, -1, 0), 0.62, 0.26, 0.5, lift=0.1, axis=[0, 1, 0])] + both([
        slab(name + ".cheek_a", (4, 1.25 * k, 0.1), (-1, 0, 0), (0, 0, 1), 0.9),
        slab(name + ".cheek_b", (4, -0.75, 1.2), (-1, 0, 0), (0, 0, 1), 1.0),
        slab(name + ".cheek_c", (4, 0.3, 0.4), (-1, 0, 0), (0, 1, 0), 1.6),
        slab(name + ".nose_a", (0.25, 6, 0.5 - drop), (0, -1, 0), (1, 0, 0), 0.3),
        cyl(name + ".port", (4, 0.0, sh_z), (-1, 0, 0), 0.43, 0.4),
        box(name + ".tooth", (4, 2.36 * k, 0.14 - drop), (-1, 0, 0), 0.1, 0.18, 0.3),
        cyl(name + ".bolt_a", (4, 1.7 * k, -0.1), (-1, 0, 0), 0.035, 0.02), cyl(name + ".bolt_b", (4, -1.1, 1.0), (-1, 0, 0), 0.035, 0.02)]))
    M.ribs_action(name, [{"origin": [0, y, 0], "normal": [0, 1, 0]} for y in (1.4 * k, -1.0)], standoff=0.03, depth=0.12, thickness=0.03, holes=0.4, posts=0.5, post_r=0.02)
    stations = ((-tail - 0.1, 0.94 * half, 0.26), (-0.5, half, 0.3), (0.7, 0.96 * half, 0.26), (1.7 * k, 0.72, 0.2), (2.3 * k, 0.56, 0.16))
    roof = {"mirror": True, "rings": [[[0, y, top(y)], [0.62 * w, y, top(y) - 0.06], [w, y, top(y) - sag]] for y, w, sag in stations],
            "creases": [{"column": 1, "from": 0, "to": 4, "weight": 1.0}, {"column": 0, "from": 0, "to": 4, "weight": 0.5}, {"ring": 3, "from": 0, "to": 2, "weight": 0.5}]}
    lid = b.name + ".roof"
    M.shell_action(lid, M.face_out(roof, (0, 0, 1)), b, P, thickness=0.07, levels=2, bevel=0.012)
    M.cuts_action(lid, both([slab(f"{lid}.break{j}", (0.45, y, 6), (0, 0, -1), (1, 0, 0), 0.8) for j, y in enumerate((1.3 * k, 0.45, -0.4, -1.1))] +
                            [slab(lid + ".edge", (0.84, -0.2, 6), (0, 0, -1), (0, 1, 0), 1.9), cyl(lid + ".bolt", (0.3, 2.0 * k, 6), (0, 0, -1), 0.03, 0.02)]))
    M.ribs_action(lid, [{"origin": [0, y, 0], "normal": [0, 1, 0]} for y in (1.2 * k, 0.1, -1.0)], standoff=0.03, depth=0.1, thickness=0.03, holes=0.35, posts=0.45, post_r=0.02)
    b.lines = {"ridge": [(-w, y, top(y) - sag) for y, w, sag in stations] + [(-r[1][0], r[1][1], r[1][2]) for r in body["rings"]] + [(0, nose, -drop)],
               "chine": [(-q[0], q[1], q[2]) for q in body["rings"][2][::-1][:3]] + [(0, nose, -drop)]}
    g.box(T((0, 2.06 * k, bay)), (0.8, 0.3, 0.42))                                                                           # the sensor block, behind the bay
    for j in range(lenses):
        at = T((0.15 * (1 if j % 2 else -1), 2.2 * k, bay + 0.07 - 0.14 * (j // 2))) @ ALONG_Y
        g.tube(at, 0.065, 0.048, 0.16, 20)
        b[red()].cylinder(at @ T((0, 0, 0.1)), 0.044, 0.02, 16)
    g.box(T((0, -tail + 0.12, 0.5 * (0.7 + top(-tail) - 0.3))), (1.8 * half, 0.1, top(-tail) - 1.0))                           # the tail bulkhead
    if number:
        M.update()
        M.stencil_text(b.name + ".number", b.host, (Matrix.Identity(4) if b.to_host is None else Matrix(b.to_host)) @ F((-0.87, 1.2 * k, 0.3), (-1, 0.26, 0.1), (0, 0, 1)), number, 0.36)


def cooling(b, length=2.6, width=0.7, height=0.36, deep=2.5, gap=1.1, bars=5, slope=32.0, crest=1.72, start=-1.72):
    """REAR COOLING UNITS (inset 2), with the rear and side views. Origin as the hull's. Two long units, `gap`
    apart: each lies along the roof as a low pod, falling with it to a nose, and at the tail turns down the hull's
    back as a tall housing `deep` high, open to the rear. One closed sleeve of five facets each (two walls, two
    shoulders, a crown), stepped where the pod leaves the housing, its crown broken into panels; in the rear mouth a
    frame, `bars` uprights and nine cross bars; between the units a ribbed spine over the roof and down the back."""
    g = b[D]
    fall = math.tan(math.radians(slope))
    top = lambda y: crest - fall * y
    y0, w = start, 0.5 * width
    for s in (-1, 1):
        x = s * 0.5 * gap

        def ring(y, h, floor=None, kw=1.0):
            crown = top(y) - 0.05 + h
            floor = crown - h if floor is None else floor
            sag = min(0.16, 0.36 * h)
            return [[x + u * kw, y, z] for u, z in ((-w, floor), (-w, crown - sag), (-0.6 * w, crown), (0.6 * w, crown), (w, crown - sag), (w, floor))]
        low = top(y0) - 0.05 + height - deep
        columns = [{"column": j, "from": 0, "to": 1, "weight": 1.0} for j in range(6)]
        housing = {"closed": True, "rings": [ring(y0, height, low), ring(y0 + 0.5, height, low)], "creases": columns}
        pod = {"closed": True, "rings": [ring(y0 + 0.3, 0.96 * height), ring(y0 + 0.5 * length, 0.9 * height), ring(y0 + 0.82 * length, 0.62 * height, None, 0.92), ring(y0 + length, 0.45 * height, None, 0.84)],
               "creases": [{"column": j, "from": 0, "to": 3, "weight": 1.0} for j in range(6)]}
        side = "L" if s < 0 else "R"
        name, house = f"{b.name}.pod{side}", f"{b.name}.housing{side}"
        M.shell_action(house, M.face_out(housing, None), b, P, thickness=0.05, levels=1, bevel=0.01)
        M.cuts_action(house, [slab(f"{house}.side", (x - s * 3, y0 + 0.2, low + 0.5 * deep), (s, 0, 0), (0, 0, 1), 0.6 * deep), cyl(f"{house}.bolt", (x - s * 3, y0 + 0.36, low + 0.2), (s, 0, 0), 0.025, 0.02)])
        M.shell_action(name, M.face_out(pod, None), b, P, thickness=0.022, levels=1, bevel=0.008)
        M.cuts_action(name, [slab(f"{name}.break{j}", (x, y0 + t * length, 6), (0, 0, -1), (1, 0, 0), 0.5 * width) for j, t in enumerate((0.26, 0.42, 0.58, 0.74))])
        crown = top(y0) - 0.05 + height
        back = T((x, y0 + 0.1, 0))
        g.box(back @ T((0, 0.12, 0.5 * (low + crown) - 0.05)), (0.9 * width, 0.05, deep - 0.2))                                 # the mouth's back plate
        for j in range(bars):
            g.box(back @ T((0.66 * width * (j / (bars - 1) - 0.5), 0.04, 0.5 * (low + crown) - 0.08)), (0.022, 0.1, deep - 0.34))
        for j in range(9):
            g.box(back @ T((0, 0.0, low + 0.16 + j * (deep - 0.5) / 8)), (0.82 * width, 0.03, 0.025))
        g.box(back @ T((0, -0.04, low + 0.05)), (0.92 * width, 0.14, 0.07))                                                   # the sill
    rib = min(0.34, gap - width - 0.04)
    M.track(g, (0, y0 + 0.2, top(y0) + 0.12), (0, -0.3, top(-0.3) + 0.06), rib, 11, 0.16, (0, fall, 1))
    M.track(g, (0, y0 + 0.2, top(y0) + 0.1), (0, y0 + 0.5, 0.5), rib, 11, 0.14, (0, -1, -0.1))


# --- shoulder and arms ----------------------------------------------------------------------------------------------

def shoulder(b, r=0.41, drum=0.84, shield=0.56, cap=True):
    """SHOULDER ASSEMBLY (inset 3), the mech's left: outboard is -x; origin at the shoulder's pivot. A black drum of
    raised bands on the pitch axis, `drum` long from the hull's side; on its outer end a shield, a seven-sided
    plate scribed with a cross about a hub; over the drum the pauldron, one sheet bent along two edges (a back skirt,
    a top, a front lip) and turned down at its outboard end, a panel break across the top, an inset in the lip."""
    g = b[D]
    ribbed_drum(g, F((0.62, 0, 0), (-1, 0, 0), (0, 0, 1)), r, drum, 6)
    disc = M.Geo()
    angles = (12, 62, 112, 158, 204, 258, 312)
    disc.prism(OUT(-0.24, 0, 0), [(shield * math.cos(math.radians(a)), shield * math.sin(math.radians(a))) for a in angles], 0.1, 0.03)
    name = b.name + ".shield"
    M.mass(b, name, disc, P)
    M.cuts_on(name, [slab(name + ".h", (-4, 0, 0.02), (1, 0, 0), (0, 1, 0), 2.2 * shield), slab(name + ".v", (-4, 0.03, 0), (1, 0, 0), (0, 0, 1), 2.2 * shield),
                     cyl(name + ".hub", (-4, 0, 0), (1, 0, 0), 0.14, 0.03), cyl(name + ".bolt", (-4, 0.3 * shield, 0.5 * shield), (1, 0, 0), 0.03, 0.02)])
    M.ringed_disc(g, OUT(-0.31, 0, 0), 0.12, 0.06)
    b.lines = {"outer": [(-0.36, 0.0, 0.0)]}
    if not cap:
        return
    pts = ((-0.72, 0.16), (-0.66, 0.62), (0.5, 0.7), (0.88, 0.26))                                                           # back skirt, back top, front top, front lip: (y, z)
    rings = [[[x, y, z] for y, z in pts] for x in (0.66, 0.12, -0.42)] + [[[-0.58, 0.94 * y, z - 0.1] for y, z in pts]]
    sheet = {"rings": rings, "creases": [{"column": 1, "from": 0, "to": 3, "weight": 1.0}, {"column": 2, "from": 0, "to": 3, "weight": 1.0}, {"ring": 2, "from": 0, "to": 3, "weight": 1.0}]}
    name = b.name + ".cap"
    M.shell_action(name, M.face_out(sheet, (0, 0, 1)), b, P, thickness=0.05, levels=2, bevel=0.012)
    M.cuts_action(name, [slab(name + ".top", (0.1, -0.1, 4), (0, 0, -1), (1, 0, 0), 0.9), slab(name + ".out", (-0.3, 0.1, 4), (0, 0, -1), (0, 1, 0), 0.8),
                         box(name + ".lip", (0.15, 4, 0.47), (0, -1, 0), 0.4, 0.14, 0.02, up=(1, 0, 0)),
                         cyl(name + ".bolt_a", (0.45, -0.45, 4), (0, 0, -1), 0.03, 0.02), cyl(name + ".bolt_b", (-0.2, 0.3, 4), (0, 0, -1), 0.03, 0.02)])
    M.ribs_action(name, [{"origin": [x, 0, 0], "normal": [1, 0, 0]} for x in (0.4, -0.15)], standoff=0.03, depth=0.09, thickness=0.03, holes=0.3, posts=0.4, post_r=0.018)


def upper_arm(b, length=1.8, half=(0.27, 0.3)):
    """The upper arm under the drum, from the hero and front views; origin at the shoulder's pivot, hanging along -z.
    A sleeve of eight facets over the girder's middle, a panel break round it and bolts; at the elbow a ringed disc a
    side."""
    w, d = half
    section = lambda kx, z: [[kx * u * w, kx * v * d, z] for u, v in ((-1, -0.6), (-1, 0.6), (-0.6, 1), (0.6, 1), (1, 0.6), (1, -0.6), (0.6, -1), (-0.6, -1))]
    sleeve = {"closed": True, "rings": [section(0.94, -0.3 * length), section(1.0, -0.42 * length), section(1.0, -0.7 * length), section(0.9, -0.8 * length)],
              "creases": [{"column": j, "from": 0, "to": 3, "weight": 1.0} for j in range(8)]}
    name = b.name + ".sleeve"
    M.shell_action(name, M.face_out(sleeve, None), b, P, thickness=0.04, levels=1, bevel=0.01)
    M.cuts_action(name, [slab(name + ".a", (-4, 0, -0.55 * length), (1, 0, 0), (0, 1, 0), 0.9 * d), slab(name + ".b", (0, 4, -0.55 * length), (0, -1, 0), (1, 0, 0), 0.9 * w),
                         cyl(name + ".bolt", (-4, 0, -0.38 * length), (1, 0, 0), 0.03, 0.02)])
    b.lines = {"outer": [(-w - 0.02, 0, -0.3 * length), (-w - 0.02, 0, -0.8 * length), (-0.36, 0, -length)]}
    for s in (-1, 1):
        M.ringed_disc(b[D], F((s * 0.26, 0, -length), (s, 0, 0), (0, 0, 1)), 0.24, 0.1)


def weapon_arm(b, length=3.2, barrels=2):
    """WEAPON ARM (inset 4), the right forearm. Origin at the elbow's pin, the bores along y. A receiver of stepped
    housings: a rear housing under a bent cover plate (one sheet, a panel break and an inset on top, a rail slot down
    each side), a narrower fore housing with side rails; from it `barrels` barrels one over the other, the upper an
    eight-sided shroud with a square muzzle block, the lower a tube in a collar; a ringed disc on the elbow's side."""
    g = b[D]
    L = length
    g.box(T((0, 0.19 * L, 0)), (0.62, 0.38 * L, 0.74))                                                                       # the rear housing
    g.box(T((0, 0.5 * L, -0.04)), (0.5, 0.26 * L, 0.6))                                                                      # the fore housing
    for s in (-1, 1):
        g.box(T((s * 0.27, 0.47 * L, 0.02)), (0.05, 0.3 * L, 0.16))
        g.box(T((s * 0.33, 0.2 * L, -0.2)), (0.05, 0.3 * L, 0.2))
        M.ringed_disc(g, F((s * 0.31, 0.02, 0), (s, 0, 0), (0, 0, 1)), 0.26, 0.1)
    cover = {"rings": [[[x, y, z] for x, z in ((-0.36, -0.12), (-0.36, 0.3), (-0.24, 0.43), (0.24, 0.43), (0.36, 0.3), (0.36, -0.12))] for y in (-0.05 * L, 0.14 * L, 0.3 * L, 0.4 * L)],
             "creases": [{"column": j, "from": 0, "to": 3, "weight": 1.0} for j in (1, 2, 3, 4)]}
    cover["rings"][3] = [[0.86 * x, y, z - 0.07] for x, y, z in cover["rings"][3]]
    name = b.name + ".cover"
    M.shell_action(name, M.face_out(cover, (0, 0, 1)), b, "olive", thickness=0.05, levels=2, bevel=0.01)
    M.cuts_action(name, [slab(name + ".break", (0, 0.2 * L, 4), (0, 0, -1), (1, 0, 0), 0.44), box(name + ".inset", (0, 0.08 * L, 4), (0, 0, -1), 0.26, 0.3, 0.02, up=(0, 1, 0)),
                         {"name": name + ".slot_l", "part": "slot", "params": "width=0.5; height=0.07; depth=0.02", "origin": [-4, 0.15 * L, 0.1], "direction": [1, 0, 0], "up": [0, 0, 1], "roll": 90},
                         {"name": name + ".slot_r", "part": "slot", "params": "width=0.5; height=0.07; depth=0.02", "origin": [4, 0.15 * L, 0.1], "direction": [-1, 0, 0], "up": [0, 0, 1], "roll": 90}])
    M.ribs_action(name, [{"origin": [0, y * L, 0], "normal": [0, 1, 0]} for y in (0.05, 0.25)], standoff=0.02, depth=0.07, thickness=0.025, holes=0.0, posts=0.3, post_r=0.016)
    b.lines = {"outer": [(0, 0.4 * L, 0.38), (0, L, 0.32)]}
    octagon = [(0.17 * math.cos(math.radians(22.5 + 45 * j)), 0.17 * math.sin(math.radians(22.5 + 45 * j))) for j in range(8)]
    for j in range(barrels):
        z = 0.14 - 0.33 * j
        if j == 0:
            g.prism(T((0, 0.45 * L, z)) @ ALONG_Y, octagon, 0.5 * L)
            g.box(T((0, 0.95 * L, z)), (0.38, 0.12 * L, 0.36))
            b["rubber"].box(T((0, 1.005 * L, z)), (0.2, 0.02, 0.2))
            g.box(T((0, 0.74 * L, z + 0.2)), (0.1, 0.2 * L, 0.06))
        else:
            g.tube(T((0, 0.45 * L, z)) @ ALONG_Y, 0.12, 0.07, (0.5 - 0.04 * j) * L, 24)
            g.tube(T((0, (0.86 - 0.04 * j) * L, z)) @ ALONG_Y, 0.16, 0.07, 0.09 * L, 24)
            g.box(T((0, 0.62 * L, z)), (0.3, 0.05 * L, 0.26))
    b["accent_yellow"].box(T((-0.255, 0.56 * L, 0.02)), (0.012, 0.14, 0.05))


def manipulator(b, fore=1.3, fingers=4, curl=22.0, spread=6.0):
    """MANIPULATOR (inset 5), the left forearm and hand. Origin at the elbow's pin, the forearm hanging `fore` along
    -z, the back of the hand outboard (-x). A forearm sleeve of eight facets tapering to a stepped cuff; a wrist; a
    back-of-hand plate over the palm block; `fingers` fingers of three links on knuckle pins, each link turned `curl`
    degrees toward the palm, fanned `spread` degrees apart; a thumb of two links off the front edge."""
    g = b[D]
    section = lambda w, d, z: [[u * w, v * d, z] for u, v in ((-1, -0.55), (-1, 0.55), (-0.55, 1), (0.55, 1), (1, 0.55), (1, -0.55), (0.55, -1), (-0.55, -1))]
    sleeve = {"closed": True, "rings": [section(0.27, 0.3, -0.18 * fore), section(0.3, 0.34, -0.36 * fore), section(0.25, 0.28, -0.72 * fore)],
              "creases": [{"column": j, "from": 0, "to": 2, "weight": 1.0} for j in range(8)]}
    name = b.name + ".sleeve"
    M.shell_action(name, M.face_out(sleeve, None), b, P, thickness=0.04, levels=1, bevel=0.01)
    M.cuts_action(name, [slab(name + ".a", (-4, 0, -0.5 * fore), (1, 0, 0), (0, 1, 0), 0.5), box(name + ".inset", (-4, 0, -0.3 * fore), (1, 0, 0), 0.26, 0.16, 0.02),
                         cyl(name + ".bolt", (-4, 0.12, -0.62 * fore), (1, 0, 0), 0.025, 0.02)])
    b.lines = {"outer": [(-0.3, 0, -0.36 * fore), (-0.26, 0, -0.72 * fore), (-0.1, 0, -fore - 0.25), (0.12, 0, -fore - 0.95)]}
    cuff = M.Geo()
    cuff.prism(T((0, 0, -0.74 * fore)) @ RX(180), M.rect(0.6, 0.66, 0.12), 0.14 * fore, 0.03, 0.86)
    cname = b.name + ".cuff"
    M.mass(b, cname, cuff, P)
    M.cuts_on(cname, [{"name": cname + ".slot", "part": "slot", "params": "width=0.3; height=0.05; depth=0.02", "origin": [-4, 0, -0.8 * fore], "direction": [1, 0, 0], "up": [0, 0, 1], "roll": 90}])
    wz = -fore
    g.cylinder(T((0, 0, wz + 0.06)), 0.14, 0.2, 20)
    g.hull([(x, y, z) for x in (-0.07, 0.07) for y, z in ((-0.2, wz - 0.05), (0.2, wz - 0.05), (-0.23, wz - 0.42), (0.23, wz - 0.42))])                 # the palm
    b[P].prism(OUT(-0.07, 0, wz - 0.22), [(-0.17, -0.16), (0.17, -0.16), (0.2, 0.06), (0.1, 0.17), (-0.1, 0.17), (-0.2, 0.06)], 0.035, 0.012)            # the back plate
    links = (0.25, 0.19, 0.15)
    for f in range(fingers):
        u = (f - 0.5 * (fingers - 1)) / max(fingers - 1, 1)
        at = T((0, 0.4 * u, wz - 0.44)) @ RX(-spread * 2 * u)
        for j, ln in enumerate(links):
            at = at @ RY(-curl * (0.5 if j == 0 else 1.0))
            g.cylinder(at @ RX(90), 0.05 - 0.006 * j, 0.11 - 0.012 * j, 12)
            g.box(at @ T((0, 0, -0.5 * ln)), (0.085 - 0.01 * j, 0.09 - 0.012 * j, ln * 0.92))
            b[P].box(at @ T((-0.045 + 0.004 * j, 0, -0.5 * ln)), (0.02, 0.07 - 0.01 * j, ln * 0.6))
            at = at @ T((0, 0, -ln))
    at = T((0.02, 0.24, wz - 0.16)) @ RX(-48) @ RY(-20)
    for j, ln in enumerate((0.2, 0.17)):
        g.cylinder(at @ RX(90), 0.05, 0.11, 12)
        g.box(at @ T((0, 0, -0.5 * ln)), (0.085, 0.09, ln * 0.92))
        at = at @ T((0, 0, -ln)) @ RY(-25)


# --- pelvis and legs ------------------------------------------------------------------------------------------------

def pelvis(b, span=1.05, r=0.42, drum=0.34):
    """The pelvis of the hero and front views (the sheet has no inset of it). Origin on the hip axis, mid-way. A
    narrow block between two black hip drums of raised bands, `drum` long each; in front a cod plate, one mirrored
    sheet creased down its middle and across its shoulder, a panel break and two bolts; behind, a tail plate."""
    g = b[D]
    for s in (-1, 1):
        ribbed_drum(g, F((s * 0.5 * span, 0, 0), (s, 0, 0), (0, 0, 1)), r, drum, 4, 0.05)
    cod = {"mirror": True, "rings": [[[0, 0.5, 0.42], [0.3, 0.44, 0.4]], [[0, 0.62, 0.05], [0.36, 0.52, 0.05]], [[0, 0.56, -0.5], [0.26, 0.47, -0.48]], [[0, 0.36, -0.86], [0.13, 0.32, -0.82]]],
           "creases": [{"ring": 1, "from": 0, "to": 1, "weight": 0.8}]}
    name = b.name + ".cod"
    M.shell_action(name, M.face_out(cod, (0, 1, 0)), b, P, thickness=0.06, levels=2, bevel=0.012)
    M.cuts_action(name, [slab(name + ".break", (0.0, 4, -0.2), (0, -1, 0), (1, 0, 0), 0.5, depth=0.02)] + both([cyl(name + ".bolt", (0.2, 4, 0.22), (0, -1, 0), 0.03, 0.02)]))
    tail = {"mirror": True, "rings": [[[0, -0.5, 0.4], [0.3, -0.46, 0.4]], [[0, -0.58, 0.0], [0.34, -0.5, 0.0]], [[0, -0.5, -0.6], [0.2, -0.44, -0.58]]], "creases": []}
    M.shell_action(b.name + ".tail", M.face_out(tail, (0, -1, 0)), b, P, thickness=0.06, levels=2, bevel=0.012)


def thigh(b, length=2.68, r=0.45, width=(0.8, 0.62), front=(0.46, 0.52)):
    """The left thigh and hip of the hero view (crop; the sheet has no inset). Origin at the hip's pivot, the thigh
    hanging `length` along -z, outboard -x. On the hip's outer end a ringed bearing cap; down the front a long plate,
    one sheet bent round the outer corner, its outer flank starting below the cap so the cap stays bare; a top lame
    over its head; two panel breaks, an inset and bolts; under it three ribs on posts. `width` and `front` are the
    plate's width and its face's stand-off at the hip and at the knee: its two edges are straight lines between them,
    which the knee cap and the shin's plate carry on (the leg's flow lines)."""
    M.ringed_disc(b[D], OUT(-0.3, 0, 0), r, 0.16)
    rows = ((0.3, 0.0, 0.3), (-0.22, 0.08, 0.3), (-0.62, 0.24, -0.12), (-0.62 * length, 0.7, -0.16), (-0.9 * length, 1.0, -0.02))    # z, how far down the taper, how far back the outer flank reaches (y)
    half = lambda t: 0.5 * (width[0] + (width[1] - width[0]) * t)
    face = lambda t: front[0] + (front[1] - front[0]) * t
    w = half(0.5)
    plate = {"rings": [[[half(t), face(t) - 0.16, z], [0.7 * half(t), face(t), z], [-half(t), face(t), z], [-half(t) - 0.04, back, z]] for z, t, back in rows][::-1],
             "creases": [{"column": 2, "from": 0, "to": 4, "weight": 1.0}, {"column": 1, "from": 0, "to": 4, "weight": 0.6}]}
    name = b.name + ".plate"
    M.shell_action(name, M.face_out(plate, (-0.4, 1, 0)), b, P, thickness=0.05, levels=2, bevel=0.012)
    M.cuts_action(name, [slab(name + ".a", (-0.05, 4, -0.3 * length), (0, -1, 0), (1, 0, 0), 0.6), slab(name + ".b", (-0.05, 4, -0.66 * length), (0, -1, 0), (1, 0, 0), 0.5),
                         box(name + ".inset", (-0.06, 4, -0.48 * length), (0, -1, 0), 0.24, 0.42, 0.02), slab(name + ".flank", (-4, 0.2, -0.5 * length), (1, 0, 0), (0, 0, 1), 0.9),
                         cyl(name + ".bolt_a", (-0.2, 4, -0.16 * length), (0, -1, 0), 0.03, 0.02), cyl(name + ".bolt_b", (0.1, 4, -0.76 * length), (0, -1, 0), 0.03, 0.02)])
    M.ribs_action(name, [{"origin": [0, 0, z * length], "normal": [0, 0, 1]} for z in (-0.3, -0.52, -0.74)], standoff=0.03, depth=0.09, thickness=0.03, holes=0.0, posts=0.3, post_r=0.018)
    lame = {"rings": [[[0.9 * half(0), 0.34, z], [-0.9 * half(0), 0.5, z]] for z in (0.44, 0.1)], "creases": []}
    M.shell_action(b.name + ".lame", M.face_out(lame, (0, 1, 0)), b, P, thickness=0.06, levels=1, bevel=0.01)
    b.lines = {"outer": [(-half(t) - 0.04, face(t), z) for z, t, _ in rows], "inner": [(half(t), face(t) - 0.16, z) for z, t, _ in rows]}


def knee(b, r=0.34, cap=(0.62, 0.86), boss=0.17, front=0.52):
    """KNEE ASSEMBLY (inset 6), the left knee from its outer side: outboard -x; origin on the knee's axis. A ringed
    cap on each end of the pin; in front of it the knee cap, a tall block (`cap`: width, height) with clipped corners,
    a panel break, an inset and two bolts on its outer face; behind and below, on the shin's outer side, the calf
    plate, six-sided, carrying a ringed boss of radius `boss`."""
    g = b[D]
    M.ringed_disc(g, OUT(-0.28, 0, 0), r, 0.14)
    M.ringed_disc(g, F((0.28, 0, 0), (1, 0, 0), (0, 0, 1)), 0.8 * r, 0.1)
    w, h = cap
    block = M.Geo()
    block.hull([(x, y, z) for x in (-0.5 * w, 0.5 * w) for y, z in ((0.3, -0.5 * h), (0.3, 0.5 * h), (front - 0.08, 0.56 * h), (front + 0.1, 0.3 * h), (front + 0.1, -0.36 * h), (front - 0.06, -0.56 * h))], T((0, 0, -0.08)))
    b.lines = {"outer": [(-0.5 * w - 0.04, front, 0.0)], "inner": [(0.5 * w, front - 0.16, 0.0)]}
    name = b.name + ".cap"
    M.mass(b, name, block, P)
    M.cuts_on(name, [slab(name + ".a", (-4, 0.45, 0.06 * h - 0.08), (1, 0, 0), (0, 1, 0), 0.26), box(name + ".inset", (-4, 0.45, -0.3 * h), (1, 0, 0), 0.16, 0.19 * h, 0.02),
                     cyl(name + ".bolt_a", (-4, 0.4, 0.3 * h), (1, 0, 0), 0.028, 0.02), cyl(name + ".bolt_b", (-4, front, 0.23 * h - 0.08), (1, 0, 0), 0.028, 0.02),
                     slab(name + ".front", (0, 4, -0.06 * h), (0, -1, 0), (1, 0, 0), 0.77 * w)])
    calf = M.Geo()
    calf.prism(OUT(-0.3, -0.3, -0.62), [(0.0, -0.46), (0.3, -0.32), (0.34, 0.2), (0.12, 0.46), (-0.26, 0.34), (-0.3, -0.24)], 0.09, 0.03)   # in OUT's frame x is -y (back): the plate leans back
    cname = b.name + ".calf"
    M.mass(b, cname, calf, P)
    M.cuts_on(cname, [cyl(cname + ".seat", (-4, -0.3, -0.62), (1, 0, 0), boss + 0.03, 0.025)])
    M.ringed_disc(g, OUT(-0.37, -0.3, -0.62), boss, 0.06)
    g.box(T((0, -0.1, -0.5)), (0.4, 0.4, 0.5))                                                                              # the shin's head, behind the plates


def lower_leg(b, length=2.78, pistons=2, r=0.3, width=(0.62, 0.42), front=(0.52, 0.36)):
    """LOWER LEG (inset 7), the left shin: outboard -x; origin on the knee's axis, the shin hanging `length` along -z
    to the ankle. Down the front a long narrow plate of three facets (an inner flank, a face, an outer flank), panel
    breaks and two yellow marks; down the open back `pistons` rams side by side, each a barrel, a gland and a bright
    rod; a guard plate over their heads; at the ankle a ringed cap a side."""
    g = b[D]
    rows = ((-0.2 * length, 0.0, 0.12), (-0.4 * length, 0.3, -0.04), (-0.74 * length, 0.76, -0.02), (-0.92 * length, 1.0, 0.1))      # z, how far down the taper, how far back the flanks reach
    half = lambda t: 0.5 * (width[0] + (width[1] - width[0]) * t)
    face = lambda t: front[0] + (front[1] - front[0]) * t
    b.lines = {"outer": [(-half(t) - 0.04, face(t), z) for z, t, _ in rows], "inner": [(half(t), face(t) - 0.12, z) for z, t, _ in rows]}
    plate = {"rings": [[[half(t), back, z], [0.5 * half(t), face(t), z], [-0.5 * half(t), face(t), z], [-half(t) - 0.04, back, z]] for z, t, back in rows][::-1],
             "creases": [{"column": 1, "from": 0, "to": 3, "weight": 1.0}, {"column": 2, "from": 0, "to": 3, "weight": 1.0}]}
    name = b.name + ".plate"
    M.shell_action(name, M.face_out(plate, (0, 1, 0)), b, P, thickness=0.05, levels=2, bevel=0.012)
    M.cuts_action(name, [slab(name + ".a", (0, 4, -0.5 * length), (0, -1, 0), (1, 0, 0), 0.2), slab(name + ".b", (0, 4, -0.7 * length), (0, -1, 0), (1, 0, 0), 0.16),
                         slab(name + ".flank", (-4, 0.2, -0.56 * length), (1, 0, 0), (0, 0, 1), 0.8), cyl(name + ".bolt", (0, 4, -0.34 * length), (0, -1, 0), 0.025, 0.02)])
    M.ribs_action(name, [{"origin": [0, 0, z * length], "normal": [0, 0, 1]} for z in (-0.4, -0.6, -0.8)], standoff=0.03, depth=0.07, thickness=0.025, holes=0.0, posts=0.25, post_r=0.016)
    for z in (-0.47, -0.63):
        b["accent_yellow"].box(T((-half(0.5) - 0.045, 0.2, z * length)), (0.012, 0.1, 0.04))
    for j in range(pistons):
        x = 0.26 * (j - 0.5 * (pistons - 1))
        top, end = Vector((x, -0.3, -0.2 * length)), Vector((x, -0.24, -0.93 * length))
        along = F(top, end - top, (0, 1, 0))
        ln = (end - top).length
        g.lathe(along, [(0, 0), (0.085, 0), (0.085, 0.03), (0.075, 0.04), (0.075, 0.5 * ln), (0.09, 0.51 * ln), (0.09, 0.56 * ln), (0.06, 0.57 * ln), (0, 0.57 * ln)], 20)
        b["steel"].cylinder(along @ T((0, 0, 0.77 * ln)), 0.042, 0.44 * ln, 16)
        g.box(along @ T((0, 0, ln)), (0.14, 0.16, 0.12))
    guard = {"rings": [[[0.3, -0.38, z], [-0.3, -0.38, z]] for z in (-0.12 * length, -0.3 * length)], "creases": []}
    M.shell_action(b.name + ".guard", M.face_out(guard, (0, -1, 0)), b, P, thickness=0.05, levels=1, bevel=0.01)
    for s in (-1, 1):
        M.ringed_disc(g, F((s * 0.25, 0, -length), (s, 0, 0), (0, 0, 1)), r, 0.12)


def foot(b, drop=0.83, toes=3, splay=24.0, toe=1.55, heel=2):
    """FOOT (FRONT) and FOOT (REAR) (insets 8 and 9); the hero view gives the three toes. Origin at the ankle's pin,
    the sole `drop` below. A bright shank into a drum on the pin's axis with a ringed cap a side; `toes` long wedge
    toes fanned `splay` degrees apart, each a block cut across into a root and a claw, an inset on its root and a
    bolt; `heel` short blocks behind."""
    g = b[D]
    b["steel"].cylinder(T((0, 0, 0.36)), 0.1, 0.5, 20)
    g.cylinder(T((0, 0, 0.12)), 0.15, 0.14, 20)
    g.cylinder(RY(90), 0.33, 0.62, 32)
    for s in (-1, 1):
        M.ringed_disc(g, F((s * 0.31, 0, 0), (s, 0, 0), (0, 0, 1)), 0.34, 0.1)
    g.box(T((0, 0.1, -0.5 * drop)), (0.5, 0.5, drop - 0.2))
    for j in range(toes):
        u = j - 0.5 * (toes - 1)
        ln = toe * (1.0 if u else 1.06)
        at = T((0.27 * u, 0.12, -drop)) @ RZ(-splay * u)
        wedge = M.Geo()
        wedge.hull([(-0.2, 0, 0), (0.2, 0, 0), (-0.21, 0.5 * ln, 0), (0.21, 0.5 * ln, 0), (-0.1, ln, 0), (0.1, ln, 0), (-0.17, 0.02, 0.5), (0.17, 0.02, 0.5),
                    (-0.17, 0.4 * ln, 0.42), (0.17, 0.4 * ln, 0.42), (-0.08, 0.98 * ln, 0.1), (0.08, 0.98 * ln, 0.1)], at)
        name = f"{b.name}.toe{j}"
        M.mass(b, name, wedge, P)
        up = at @ Vector((0, 0, 4))
        fwd = (at.to_3x3() @ Vector((0, 1, 0)))
        side = (at.to_3x3() @ Vector((1, 0, 0)))
        M.cuts_on(name, [slab(name + ".joint", at @ Vector((0, 0.52 * ln, 4)), (0, 0, -1), side, 0.5, gap=0.035, depth=0.05),
                         box(name + ".inset", at @ Vector((0, 0.24 * ln, 4)), (0, 0, -1), 0.18, 0.24, 0.02, up=fwd),
                         cyl(name + ".bolt", at @ Vector((0, 0.72 * ln, 4)), (0, 0, -1), 0.025, 0.02)])
    tip = lambda j: tuple((T((0.27 * (j - 0.5 * (toes - 1)), 0.12, -drop)) @ RZ(-splay * (j - 0.5 * (toes - 1)))) @ Vector((0, toe, 0.1)))
    b.lines = {"outer": [(-0.3, 0.3, 0.0), tip(0)], "inner": [(0.3, 0.3, 0.0), tip(toes // 2)]}
    for j in range(heel):
        u = j - 0.5 * (heel - 1)
        at = T((0.42 * u, -0.2, -drop)) @ RZ(180 + 16 * u)
        b[P].hull([(-0.15, 0, 0), (0.15, 0, 0), (-0.13, 0.42, 0), (0.13, 0.42, 0), (-0.13, 0, 0.34), (0.13, 0, 0.34), (-0.1, 0.36, 0.16), (0.1, 0.36, 0.16)], at)


def foot_rear(b, **kw):
    """FOOT (REAR) (inset 9): foot(), seen from behind."""
    foot(b, **kw)


PARTS = {f.__name__: f for f in (hull, cooling, shoulder, upper_arm, weapon_arm, manipulator, pelvis, thigh, knee, lower_leg, foot, foot_rear)}
VIEWS = {"hull": (42, 22, 0.85, 0), "cooling": (165, 14, 0.9, 0), "shoulder": (32, 4, 0.9, 0), "upper_arm": (40, 0, 1.0, 0), "weapon_arm": (36, 8, 0.8, -22), "manipulator": (72, 0, 1.0, 0),
         "pelvis": (20, 0, 0.95, 0), "thigh": (28, -4, 1.0, 0), "knee": (90, 0, 0.95, 0), "lower_leg": (-150, 0, 1.0, 0), "foot": (38, 12, 0.9, 0), "foot_rear": (164, 6, 0.9, 0)}
GROUND = {"foot": 0.83, "foot_rear": 0.83}
VARIANTS = {"hull": dict(nose=3.0, drop=0.6, slope=20.0, crest=1.4, number="12"), "cooling": dict(gap=1.3, width=0.5, bars=4, length=2.4, deep=1.2), "shoulder": dict(shield=0.42, drum=0.6),
            "weapon_arm": dict(length=2.6, barrels=3), "manipulator": dict(fingers=3, curl=38.0, spread=12.0), "thigh": dict(length=2.0, width=(1.0, 0.5)), "knee": dict(cap=(0.5, 0.6), boss=0.24),
            "lower_leg": dict(length=2.2, pistons=3), "foot": dict(toes=2, splay=34.0, toe=1.2), "upper_arm": dict(length=1.4, half=(0.32, 0.26)), "pelvis": dict(span=1.5, drum=0.2)}
