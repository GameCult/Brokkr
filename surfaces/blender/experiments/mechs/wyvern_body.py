"""WYVERN's body under the wings (images/35.webp; design prompt in batch3-design-prompts.md), third pass: a tall
narrow armoured hull of hard plates over a dark core, the chest projector in a deep reinforced socket, a narrow
canopy over a recessed cockpit, long digitigrade legs under hard-plate armour with jump units in the calves and
reinforced ankle bearings.

The plates' numbers are wyvern_form's tables (TORSO, HEAD, thigh, shin, cannon) and wyvern_hard.part builds them:
every plate a faceted convex solid authored by its faces, then stepped bolted detail panels and fittings on top.
This file adds what is not a plate: the canopy's glass (the one soft form), the sensors, the projector's shroud, the
dorsal yoke, the shoulders, the bearings, rams, bells and hoses.

Torso coordinates: origin on the waist ring's top, x to the mech's right, y forward, z up the torso's own axis,
which wyvern.py rakes forward (LEAN). Limb parts are drawn upright (x outboard, y forward, z up along the limb)
and seated by mechlib.seat, or in a folding limb's own coordinates (x along the spar, y its front, z along the
hinge)."""
import math

from mathutils import Matrix, Vector

import hardpoint as H
import mechlib as M
import wings as W
import wyvern_form as WF
import wyvern_hard as HD

F, T = M.frame_at, Matrix.Translation
CORE = "gunmetal"
PALE, DARK = "olive_light", "olive"
LEAN = 6.0          # degrees the torso's axis is raked forward. The side elevation hunches it 16 or more; the hero does not: its solve puts the
                    # shoulders 0.8 m before the hips, and the lapels' trace-fit, blocked in on a 16 degree torso, came back 0.85 m aft of it
PROJECTOR = (0.0, 1.0, 1.5)       # the particle projector's mouth: the prow's point
PROJECTOR_R = 0.34
BEARING = (1.83, -0.24, 3.46)      # the wing bearing's seat on the yoke's stub, right side, behind the shoulder: the race faces aft and outboard, the cowl reaches forward beside the head
SHOULDER = (1.5, 0.5, 2.42)


def projector_shroud(frame):
    """PARTICLE PROJECTOR inset and the hero view: the hexagonal armoured shroud the socket's mouth stands in, proud
    of the prow, with six gussets back to the hull (the visible structural reinforcement)."""
    b = M.Build("Shroud", None, frame)
    x, y, z = PROJECTOR
    R = 0.58
    hexa = [(R * math.cos(math.radians(60 * k)), R * math.sin(math.radians(60 * k))) for k in range(6)]
    at = F((x, y - 0.56, z), (0, 1, 0), (0, 0, 1))
    solid, cut = M.Geo(), M.Geo()
    solid.prism(at, hexa, 0.5, 0.06)
    cut.cylinder(at @ T((0, 0, 0.25)), PROJECTOR_R + 0.07, 1.2, 40)
    H.drilled(b["khaki:shroud"], solid, cut)
    g = b[CORE + ":gusset"]
    for k in range(6):
        a = math.radians(30 + 60 * k)
        c, s = math.cos(a), math.sin(a)
        g.hull([(x + 0.5 * c * R / 0.58, y - 0.1, z + 0.5 * s), (x + 0.86 * c, y - 0.62, z + 0.86 * s), (x + 0.5 * c, y - 0.62, z + 0.5 * s),
                (x + 0.5 * c - 0.05 * s, y - 0.1, z + 0.5 * s + 0.05 * c), (x + 0.86 * c - 0.05 * s, y - 0.62, z + 0.86 * s + 0.05 * c), (x + 0.5 * c - 0.05 * s, y - 0.62, z + 0.5 * s + 0.05 * c)])
    return b.done(bevel=0.02)


def torso(frame, fit=None):
    """Hero, front and rear views: the torso as a tall narrow armoured hull. wyvern_form.TORSO's hard plates over
    the dark core (the sternum, gorget, brow and cheeks round the projector, flanks, ribs, the belly's keel, the
    back's spine and blades, the shoulders' deck and vent pods), the two lapels on the corners their trace-fit
    gave the second pass (`fit`: wyvern_fit.json's `lapels`), the cooling stack down the spine, and the hoses and
    struts that fill the waist between the chest's underside and the pelvis (hero view: the belly is dark, dense
    machinery either side of the keel, not a pinched stalk)."""
    b = M.Build("Torso", None, frame)
    table = list(WF.TORSO)
    if fit:
        rows, moved = WF.lapel_plates(fit)
        table += rows
        print(f"LAPELS hard, on the second pass's fitted corners, each quad flattened to its plane: a corner moved {moved:.3f} m at most", flush=True)
    made = HD.part(b, table, seed=35)
    g = b[CORE + ":vents"]
    for k in range(4):       # the cooling stack down the spine
        g.lathe(F((0, -1.3 + 0.01 * k, 2.72 - 0.5 * k), (0, -1, 0.1)), [(0, 0), (0.17, 0), (0.17, 0.1), (0.13, 0.12), (0.13, 0.04), (0, 0.04)], 24)
    for s in (-1, 1):
        # the waist: a strut and an actuator from the chest's underside down to the pelvis, each side of the keel
        HD.ram(b, (s * 0.52, 0.5, 1.02), (s * 0.44, 0.42, -0.1), r=0.06)
        HD.ram(b, (s * 0.66, -0.5, 1.0), (s * 0.5, -0.42, -0.1), r=0.07)
        b[CORE + ":struts"].hull([(s * 0.34, 0.6, 1.0), (s * 0.46, 0.66, 1.0), (s * 0.3, 0.56, 0.1), (s * 0.4, 0.6, 0.1), (s * 0.34, 0.5, 1.0), (s * 0.3, 0.46, 0.1)])
    out = b.done(bevel=0.02)
    for s, t in ((-1, "L"), (1, "R")):
        HD.hose(b, f"hose_belly{t}", (s * 0.6, 0.62, 1.12), (0, 0.3, -1), (s * 0.5, 0.52, 0.0), (0, 0.2, 1), r=0.04)
        HD.hose(b, f"hose_side{t}", (s * 0.86, 0.3, 1.1), (s * 0.4, 0, -1), (s * 0.66, 0.2, 0.0), (0, 0, 1), r=0.03)
        HD.hose(b, f"hose_neck{t}", (s * 0.3, 0.5, 3.0), (0, 0.5, 1), (s * 0.2, 0.62, 3.2), (0, -0.3, -1), r=0.025)
        HD.hose(b, f"hose_proj{t}", (s * 0.5, 0.66, 2.0), (s * 0.3, 0.6, -0.6), (s * 0.56, 0.6, 1.1), (0, 0, 1), r=0.03)
    return made, out


def head(frame):
    """COCKPIT & SENSOR CANOPY inset for the parts, the hero and front views for the shape: a tall narrow head, not
    a box. wyvern_form.HEAD's hard plates (a skull, cheeks that stand above the glass's foot so the cockpit lies
    in a well, a sill under the glass, a jaw, a crown plate, the collar round the neck); the canopy, a long
    dark-amber dome from the crown down the head's front to the sill (the one SOFT form on the mech: a free cage of 6 authored
    vertices under a mirror, no crease, no pole); in the jaw the sensor's barrel and its lens, a second smaller
    eye beside it, an aerial off the crown."""
    b = M.Build("Head", None, frame)
    made = HD.part(b, WF.HEAD, seed=7)
    if "wyvern_canopy" not in M.MATS:
        M.material("wyvern_canopy", (0.012, 0.005, 0.002), 0.0, 0.3, coat=0.15)      # paint.apply swaps it for the MechGlass "amber" pane
    glass = M.shell_action("Canopy.glass", WF.CANOPY, M.Build("Canopy", None, frame), "wyvern_canopy", thickness=0.03, levels=3, bevel=0.0)
    for p in glass.data.polygons:
        p.use_smooth = True
    W.CAGES["Canopy.glass"] = {"verts": 9, "authored": 6, "faces": 4, "edges": 12, "creased_inside": 0, "poles": 0}
    m, d = b["machine:sensor"], b[CORE + ":sensor"]
    at = F((0, 0.62, 3.25), (0, 1, -0.12), (0, 0, 1))
    m.lathe(at, [(0, 0), (0.11, 0), (0.11, 0.1), (0.09, 0.1), (0.09, 0.22), (0.105, 0.22), (0.105, 0.27), (0.075, 0.27), (0.075, 0.2), (0, 0.2)], 32)
    H.lens(b, at @ T((0, 0, 0.22)), 0.062, steps=2, depth=0.03)
    for k in range(3):       # the neck's stacked sleeves under the jaw (hero: bright turned metal below the canopy)
        m.lathe(F((0, 0.5 - 0.03 * k, 3.06 - 0.1 * k), (0, 0.3, -1)), [(0, 0), (0.2 - 0.02 * k, 0), (0.2 - 0.02 * k, 0.07), (0.16 - 0.02 * k, 0.07), (0.16 - 0.02 * k, 0.1), (0, 0.1)], 28)
    H.lens(b, F((0.19, 0.74, 3.12), (0.2, 1, -0.05), (0, 0, 1)), 0.04, steps=1, depth=0.02)
    d.box(T((0.19, 0.67, 3.12)), (0.12, 0.14, 0.12))
    d.rod((-0.3, -0.42, 4.0), (-0.33, -0.52, 4.75), 0.014, 8)
    d.rod((-0.3, -0.42, 3.9), (-0.3, -0.42, 4.06), 0.035, 10)
    HD.PLATES["Canopy.glass"] = {"kind": WF.KINDS["Canopy.glass"], "corners": 9, "facets": 4, "thick": 0.03}
    return made, b.done(bevel=0.016) + [glass]




def dorsal_yoke(frame, seat=BEARING, r=0.5):
    """Design prompt: 'massive reinforced dorsal rotary bearings behind the shoulders'. The yoke that carries the two
    bearings: a deep cross beam behind the collar, an arm out to each bearing's seat (the seats face aft and 45
    degrees outboard), gussets down to the spine, and a round exhaust in each arm's aft face (rear view)."""
    b = M.Build("Dorsal", None, frame)
    g, k = b[CORE + ":yoke"], b["khaki:plate"]
    x, y, z = seat
    g.hull([(-0.9, -0.7, z - 0.6), (0.9, -0.7, z - 0.6), (-0.9, -1.3, z - 0.5), (0.9, -1.3, z - 0.5), (-0.9, -0.7, z + 0.3), (0.9, -0.7, z + 0.3), (-0.9, -1.3, z + 0.35), (0.9, -1.3, z + 0.35)])
    for s in (-1, 1):
        n = Vector((s * 0.7071, -0.7071, 0))        # the seat's normal: the way the race faces
        t = Vector((s * 0.7071, 0.7071, 0))
        c = Vector((s * x, y, z)) - n * 0.02
        arm = [c + t * u + Vector((0, 0, w)) - n * d for u in (-0.62, 0.62) for w in (-0.62, 0.62) for d in (0.0, 0.3)]
        g.hull([tuple(p) for p in arm] + [(s * 0.7, -0.75, z - 0.5), (s * 0.7, -1.3, z - 0.5), (s * 0.7, -0.75, z + 0.3), (s * 0.7, -1.3, z + 0.3)])
        g.hull([(s * 0.5, -0.9, 1.5), (s * 0.5, -1.2, 1.5), (s * (x - 0.3), y + 0.2, z - 0.6), (s * (x - 0.5), y - 0.1, z - 0.6), (s * 0.5, -0.9, z - 0.6), (s * 0.5, -1.25, z - 0.5)])
        k.hull([(s * 0.3, -1.32, z - 0.42), (s * 0.86, -1.32, z - 0.42), (s * 0.3, -1.42, z - 0.3), (s * 0.86, -1.42, z - 0.3), (s * 0.3, -1.32, z + 0.3), (s * 0.86, -1.32, z + 0.3), (s * 0.3, -1.42, z + 0.2), (s * 0.86, -1.42, z + 0.2)])
        g.lathe(F((s * 0.58, -1.4, z - 0.06), (0, -1, 0)), [(0, 0), (0.2, 0), (0.2, 0.1), (0.15, 0.12), (0.15, 0.03), (0, 0.03)], 28)
    return b.done()


def shoulder(frame, side, at=SHOULDER):
    """Front view: the shoulder, a ribbed drum out of the torso's flank to the arm's bearing and a faceted cap
    over it: the arms sit close to the torso, under the wing bearings (design prompt)."""
    b = M.Build(f"Shoulder{'L' if side < 0 else 'R'}", None, frame)
    x, y, z = at
    g = b[CORE]
    g.lathe(F((side * 0.8, y, z), (side, 0, 0)), [(0, 0), (0.4, 0), (0.4, 0.16), (0.32, 0.18), (0.32, abs(x) - 0.96), (0.38, abs(x) - 0.94), (0.38, abs(x) - 0.8), (0, abs(x) - 0.8)], 32)
    k = b[DARK + ":cap"]
    ax = abs(x)
    pts = [(0.95, -0.4, 0.34), (0.95, 0.44, 0.34), (1.0, -0.36, 0.58), (1.0, 0.4, 0.58), (ax + 0.3, -0.34, 0.52), (ax + 0.3, 0.36, 0.52), (ax + 0.46, -0.3, 0.2), (ax + 0.46, 0.32, 0.2),
           (1.2, -0.4, 0.3), (1.2, 0.44, 0.3)]
    k.hull([(side * px, y + py, z + pz) for px, py, pz in pts])
    return b.done()


# --- limbs ----------------------------------------------------------------------------------------------------------------
def thigh(b, L=2.5):
    """Hero view, both legs: the thigh under hard plate (wyvern_form.thigh: a pale cuisse with a dark window let
    in, an outboard side plate with cooling slats and a stepped block on it, an inboard plate, a knee cop standing
    forward over the knee, the hamstring's dark block), the hip's and the knee's reinforced bearings, and two
    exposed actuators behind. Origin at mid-thigh, the hip at +L/2, x outboard."""
    h = 0.5 * L
    made = HD.part(b, WF.thigh(L), seed=11)
    HD.bearing(b, F((0.52, 0, h), (1, 0, 0)), 0.58, 0.24, 12)
    HD.bearing(b, F((0.44, 0, -h), (1, 0, 0)), 0.5, 0.26, 10)
    HD.bearing(b, F((-0.44, 0, -h), (-1, 0, 0)), 0.46, 0.2, 10)
    for s in (-1, 1):
        HD.ram(b, (s * 0.17, -0.74, 0.55), (s * 0.17, -0.52, -h + 0.2), r=0.075)
    return made


def shin(b, L=2.4):
    """Hero view and LEG PROPULSION UNIT inset; design prompt: 'jump propulsion units built into the calves'. The
    shin under hard plate (wyvern_form.shin: a greave with a raised pale step, a plate each side) and, behind it,
    the calf's jump unit: an angular panelled cowl, an intake grille on its sloped back, the banded bell firing
    down the leg out of the cowl's foot, two struts and a fuel line to it. Origin at mid-shin."""
    h = 0.5 * L
    made = HD.part(b, WF.shin(L), seed=12)
    zc = 0.5 * (h - 0.3 + 0.5)
    H.louvres(b[CORE + ":grille"], F((0, -0.99, zc), (0, -0.72, 0.7), (0, 0, 1)), 0.44, 0.34, 4, depth=0.05, frame=0.04)
    W.nozzle(b, F((0, -0.72, -0.12), (0, -0.1, -1), (0, 1, 0)), r=0.34, length=1.0, mat=CORE + ":nozzle")
    for s in (-1, 1):
        b["steel:rod"].rod((s * 0.3, -0.36, -0.3), (s * 0.3, -0.6, -1.0), 0.03, 10)
    HD.bearing(b, F((0.4, 0, -h), (1, 0, 0)), 0.42, 0.22, 8)
    HD.bearing(b, F((-0.4, 0, -h), (-1, 0, 0)), 0.4, 0.16, 8)
    return made


def cannon_bone(b, L=1.55):
    """Hero view, below the calf (the digitigrade leg's third link), and the ANKLE MECHANISM inset; design prompt:
    'reinforced ankle bearings'. A narrow bone under hard plate (wyvern_form.cannon: a pale guard down its front,
    a plate each side), twin exposed actuators behind, and at its foot the ankle's bearing: a wide ringed, bolted
    race each side under a hoop of armour. Origin at its middle."""
    h = 0.5 * L
    made = HD.part(b, WF.cannon(L), seed=13)
    for s in (-1, 1):
        HD.ram(b, (s * 0.2, -0.34, h - 0.2), (s * 0.2, -0.34, -h + 0.4), r=0.06)
        HD.bearing(b, F((s * 0.3, 0, -h), (s, 0, 0)), 0.5, 0.26, 12)
    return made


def slab(g, pts, mirror=True):
    """A convex chunk from points (x, y, z), mirrored about x where asked."""
    g.hull(list(pts) + ([(-x, y, z) for x, y, z in pts] if mirror else []))


def pelvis(b):
    """Front, rear and hero views: a narrow pelvis; in front the long tasset the hero draws hanging between the
    thighs to 4.0 m, a pale cap at its head and a lamp at its tip; a tail plate behind."""
    k = b["khaki"]
    slab(b[PALE + ":cap"], [(0.3, 0.52, 0.3), (0.22, 0.8, 0.1), (0.3, 0.5, -0.22), (0.2, 0.84, -0.2), (0.0, 0.88, 0.06), (0.0, 0.92, -0.2)])
    slab(b["khaki:tasset"], [(0.3, 0.5, -0.28), (0.2, 0.86, -0.3), (0.0, 0.94, -0.3), (0.2, 0.5, -1.7), (0.12, 0.74, -2.0), (0.0, 0.8, -2.1), (0.14, 0.46, -2.0)])
    b["glass:lamp"].box(T((0, 0.74, -1.84)), (0.12, 0.06, 0.16))
    slab(k, [(0.36, -0.5, 0.25), (0.3, -0.7, -0.2), (0.2, -0.56, -0.9), (0.34, -0.42, -0.8), (0.36, -0.42, 0.25)])
    for s in (-1, 1):        # a hip guard each side, over the slew ring's front
        b[DARK + ":guard"].hull([(s * 0.36, 0.5, 0.2), (s * 0.78, 0.44, 0.1), (s * 0.4, 0.6, -0.3), (s * 0.74, 0.5, -0.36), (s * 0.4, 0.4, 0.2), (s * 0.76, 0.34, -0.3), (s * 0.4, 0.42, -0.34)])
    b[CORE].box(T((0, 0, -0.5)), (0.5, 0.8, 0.9))
    HD.part(b, WF.PELVIS, seed=5)


def upper_arm(b, L):
    """Front view: the upper arm, a faceted sleeve with a ridge down its front and a stepped pale panel on it.
    Folding-limb coordinates."""
    b["khaki"].hull([(0.2, 0.2, -0.27), (0.2, 0.2, 0.27), (0.2, -0.24, -0.25), (0.2, -0.24, 0.25), (0.5 * L, 0.33, -0.15), (0.5 * L, 0.33, 0.15), (0.5 * L, 0.2, -0.32), (0.5 * L, 0.2, 0.32),
                     (L - 0.3, 0.26, -0.24), (L - 0.3, 0.26, 0.24), (L - 0.3, -0.22, -0.22), (L - 0.3, -0.22, 0.22), (0.5 * L, -0.28, -0.28), (0.5 * L, -0.28, 0.28)])
    b[PALE + ":step"].hull([(0.4, 0.3, -0.12), (0.4, 0.3, 0.12), (0.5 * L, 0.4, -0.1), (0.5 * L, 0.4, 0.1), (L - 0.5, 0.34, -0.14), (L - 0.5, 0.34, 0.14), (0.4, 0.24, -0.12), (0.4, 0.24, 0.12), (L - 0.5, 0.26, -0.14), (L - 0.5, 0.26, 0.14)])
    for s in (-1, 1):
        HD.bearing(b, F((L, 0, s * 0.2), (0, 0, s)), 0.24, 0.1, 6)
        HD.bearing(b, F((0, 0, s * 0.3), (0, 0, s)), 0.3, 0.1, 8)
