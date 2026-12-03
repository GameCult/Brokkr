"""Parts of SPECTRE (concept sheet 31, images/31.webp: hero view, rear view, right side view; insets COCKPIT / OPTICS,
LEFT ARM WEAPON, RIGHT SHOULDER, LEG ASSEMBLY, FOOT DETAIL), third pass. Runs inside Blender beside mechlib.

Every plate is a cage of spectre_cages.py built by brokkr_kitbash.shell, HARD or SOFT as spectre_cages.KINDS says: the
hull's roof, cheeks, jaw and flanks, the pods and the shank's and shin's boxes are hard (faceted, level 1); the
thigh's leaf, the knee cap and the hock shield are soft free cages (the leaf and the pod fitted by
brokkr_reference.fit_shell, spectre_fit.py). The hull is built mass first: a dark closed core under the plates
(hull_core), the cockpit's wells carved from it (visor), then the plates. Every limb is a kit chain (splayleg.py; the
waist and the guns' pins in spectre.py), and every part below is carried by the kit part it belongs to, so the build
re-poses for each view of the sheet.

Frames. Hull parts: the hull's frame (the side view's: x right, y forward, z up, metres from the ground); spectre.py
builds them at the hero's pitch and hands them to the waist link. Leg parts: the frame of the kit link that carries
them, drawn for the LEFT leg (x outboard, y the link's front, z down the link from its upper pin); the right leg is
built through MIRX.

Tools here, used by more than one part:

  cage(name, key, host, to_host, ...)   a free cage of spectre_cages as a shell; its counts go to CAGES
  on_link(name, link, fn, mirror, **kw) a Build on a kit link (mirrored for the right leg), fn(b, **kw), done
  pivot(b, at, r, w)                    a lateral hinge: a dark drum, a stepped bolted cap on each end
  slab(g, quad, t, ...)                 a raised armour plate over four corners, its rim chamfered
  cable(g, a, b, r, sag)                a hanging hose between two points
  seat_rams(body, limits)               the leg's rams through ram core (bodyplan.hinge_ram); draw_rams at each pose

Parts: hull_core, visor, hull_plates, tail, hump, guts, pelvis, waist_column, pods, hanger, hip_housing, shin_link,
rack_tail, shank_beam, thigh_back, leg_dress, seat_rams, draw_rams, detail.
"""
import math
import os

import bmesh
import bpy
from mathutils import Matrix, Vector

import massing as MS
import mechlib as M
import spectre_cages as CG
import spectre_skel as SS

F, T = M.frame_at, Matrix.Translation
RX = lambda deg: Matrix.Rotation(math.radians(deg), 4, "X")  # noqa: E731
RZ = lambda deg: Matrix.Rotation(math.radians(deg), 4, "Z")  # noqa: E731
MIRX = Matrix.Scale(-1, 4, (1, 0, 0))
CAGES = {}      # shell name -> spectre_cages.counts and what brokkr_kitbash.shell reported
P = "khaki"


# --- tools ---------------------------------------------------------------------------------------------------------------

def cage(name, key, host=None, to_host=None, thickness=0.08, levels=2, bevel=0.01, mat=P):
    """A free cage of spectre_cages (key) as a shell on a host, in the cage's own frame carried by to_host."""
    spec = CG.CAGES[key]()
    if spec.get("hard"):
        levels = 1          # a hard cage is its own facets at any level: one is enough, and its wall folds latest
    obj = M.shell_action(name, CG.sheet(spec), M.Build(name, host, to_host), mat, thickness=thickness, levels=levels, bevel=bevel)
    CAGES[name] = dict(CG.counts(spec), cage=key, kind=CG.KINDS.get(key, ("soft", ""))[0], built=M.CAGES.get(name))
    return obj


def on_link(name, link, fn, mirror=False, **kw):
    b = M.Build(name, link, MIRX if mirror else None)
    fn(b, **kw)
    return b.done()


def pivot(b, at, r, w, bolts=8, mat="gunmetal"):
    """A hinge on the z of `at`, centred on it: a drum `w` long, and on each end a stepped cap with a bolt circle
    (the sheet's knee, hock, ankle and shoulder discs)."""
    b[mat].cylinder(at, r, w, 32)
    for s in (-1, 1):
        cap = at @ (Matrix.Identity(4) if s > 0 else Matrix.Rotation(math.pi, 4, "X")) @ T((0, 0, w / 2))
        b["machine"].lathe(cap, [(0, 0), (1.12 * r, 0), (1.12 * r, 0.22 * r), (0.8 * r, 0.22 * r), (0.8 * r, 0.36 * r), (0.45 * r, 0.36 * r), (0.45 * r, 0.5 * r), (0, 0.5 * r)], 32)
        b["steel"].bolts(cap @ T((0, 0, 0.22 * r)), 0.96 * r, bolts, 0.07 * r, 0.06 * r)
    return b


def slab(g, quad, t=0.06, inset=0.03, lift=0.0, out=None):
    """A plate over the quad's four corners (in order round it), `t` thick, standing `lift` off the face toward
    `out` (a direction; else the quad's own winding), its rim chamfered. One convex slab."""
    q = [Vector(p) for p in quad]
    n = (q[2] - q[0]).cross(q[3] - q[1]).normalized()
    if out is not None and n.dot(Vector(out)) < 0:
        n = -n
    c = sum(q, Vector()) / 4
    foot = [p + (c - p).normalized() * min(inset, 0.3 * (c - p).length) + n * lift for p in q]
    top = [p + (c - p).normalized() * min(inset + 0.6 * t, 0.4 * (c - p).length) + n * (lift + t) for p in q]
    g.hull(foot + top)
    return g


def cable(g, a, b, r=0.04, sag=0.3, n=8):
    a, b = Vector(a), Vector(b)
    pts = [a.lerp(b, i / n) + Vector((0, 0, -sag * 4 * (i / n) * (1 - i / n))) for i in range(n + 1)]
    circle = [(r * math.cos(2 * math.pi * k / 8), r * math.sin(2 * math.pi * k / 8)) for k in range(8)]
    g.sweep(pts, circle, Vector((1, 0.01, 0.02)))
    return g


# --- the hull: mass, wells, plates ---------------------------------------------------------------------------------------

def hull_core(frame, mat="gunmetal", name="Hull.core", shrink=0.14):
    """Sheet 31, the hull as one closed mass: a wedge under a pitched roof that falls from the tail to a point over
    the visor, a deck beside the roof, widest on its chine, tucked under to a narrow belly. It is drawn inside the
    plates' own lines (spectre_cages.hull_lines), `shrink` inside them: under the plates the dark core; with
    shrink 0 the volume the silhouettes are checked against."""
    lines = CG.hull_lines()
    ys = [-1.9, -0.8, 1.0, 1.8, 2.57, 3.05, 3.3]
    rings = []
    for y in ys:
        ridge, edge, deck, chine, belly = (CG._edge(lines[k], y) for k in ("ridge", "edge", "deck", "chine", "belly"))
        zc = 0.5 * (ridge[2] + belly[2])
        half = [(belly[0], belly[2]), (chine[0], chine[2]), (deck[0], deck[2]), (edge[0], edge[2])]
        pts = [(-x, z) for x, z in half] + [(0.0, ridge[2])] + [(x, z) for x, z in reversed(half)]
        ring = []
        for x, z in pts:
            v = Vector((x, z - zc))
            v = v * max(0.0, 1.0 - shrink / max(v.length, 1e-6))
            ring.append(Vector((v.x, y, zc + v.y)))
        rings.append(ring)
    n = 9
    pts = [p for r in rings for p in r]
    faces = [[n * a + i, n * a + (i + 1) % n, n * (a + 1) + (i + 1) % n, n * (a + 1) + i] for a in range(len(rings) - 1) for i in range(n)]
    faces += [list(range(n)), [n * (len(rings) - 1) + i for i in range(n)]]
    obj = MS.solid(name, pts, faces, frame, mat=mat, levels=0)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.to_mesh(obj.data)
    bm.free()
    return obj


def _visor_line(t):
    """(brow point, sill point) on the right side at share t of the slit, from its rear end (A over S) to the stem
    (T over F): the roof's lip and the jaw's sill, both straight (spectre_skel.HULLPTS)."""
    H = SS.H
    return Vector(H["A"]).lerp(Vector(H["T"]), t), Vector(H["S"]).lerp(Vector(H["F"]), t)


def visor(frame, b, inset=0.13, mullions=(0.45,), nose=0.84):
    """Sheet 31, COCKPIT / OPTICS ('deeply recessed cockpit with armored optical aperture') and the hero: a SLIT each
    side of the beak under the roof's lip, 0.27 m high at the stem and closing to 0.14 m at its rear end, 1.1 m
    long. A well is carved from the core behind it; set `inset` back in the well a dark glass pane between a head
    rail and a sill rail, one mullion, a jamb at the rear end, and a lamp at each end of the slit (the hero shows
    both). The slit stops at share `nose` of the lip: ahead of it the stem is a solid armoured nose block from the
    brow's tip down to the sill, as the hero draws the beak's front. Returns the wells' cutters; draws on b (hull
    frame)."""
    cutters = []
    H = SS.H
    lip = Vector(H["T"]) - Vector(H["A"])
    out = Vector((-lip.y, lip.x, 0.0)).normalized()          # out of the slit, level, square to the lip in plan
    if out.x < 0:
        out = -out
    inward = -out
    for s in (-1, 1):
        side = lambda p: Vector((s * p.x, p.y, p.z))  # noqa: E731
        n = 6
        tops, lips = zip(*[_visor_line(nose * k / n) for k in range(n + 1)])
        well = M.Geo()
        well.hull([side(p + out * 0.25 + Vector((0, 0, 0.0))) for p in (tops[0], tops[-1])] + [side(p + out * 0.25) for p in (lips[0], lips[-1])]
                  + [side(p + inward * 0.5 + Vector((0, 0, 0.03))) for p in (tops[0], tops[-1])] + [side(p + inward * 0.5 + Vector((0, 0, -0.06))) for p in (lips[0], lips[-1])])
        cutters.append(MS._cutter(f"Visor.cut.{'L' if s < 0 else 'R'}", well.bm, frame))
        pane_t = [p + inward * inset + Vector((0, 0, -0.02)) for p in tops]
        pane_l = [p + inward * (inset - 0.03) + Vector((0, 0, 0.02)) for p in lips]
        for k in range(n):
            b["glass"].hull([side(p) for p in (pane_t[k], pane_t[k + 1], pane_l[k], pane_l[k + 1])] + [side(p + inward * 0.025) for p in (pane_t[k], pane_t[k + 1], pane_l[k], pane_l[k + 1])])
        g = b["gunmetal"]
        rail = [(-0.02, -0.02), (0.02, -0.02), (0.02, 0.02), (-0.02, 0.02)]
        g.sweep([side(p + inward * (inset - 0.02) + Vector((0, 0, -0.03))) for p in tops], rail, Vector((0, 0, 1)))
        g.sweep([side(p + inward * (inset - 0.05) + Vector((0, 0, 0.02))) for p in lips], rail, Vector((0, 0, 1)))
        # the sill: the jaw's lip turned in level to the pane, so the slit has a floor
        b[P].hull([side(p) for p in (lips[0], lips[-1])] + [side(p + inward * (inset + 0.03)) for p in (lips[0], lips[-1])] + [side(p + Vector((0, 0, -0.05))) for p in (lips[0], lips[-1])]
                  + [side(p + inward * (inset + 0.03) + Vector((0, 0, -0.05))) for p in (lips[0], lips[-1])])
        for t in mullions:
            a, c = _visor_line(t)
            g.rod(side(a + inward * (inset - 0.02)), side(c + inward * (inset - 0.04)), 0.016, 6)
        a, c = _visor_line(0.0)
        g.hull([side(p + inward * d + Vector((0, e, 0))) for p in (a, c) for d in (0.0, inset + 0.06) for e in (0.0, 0.06)])
        for t, r in ((0.07, 0.05), (nose - 0.07, 0.04)):
            a, c = _visor_line(t)
            b["lamp"].cylinder(F(side(a.lerp(c, 0.45) + inward * (inset - 0.05)), side(out) if s > 0 else Vector((-out.x, out.y, 0))), r, 0.04, 12)
    a, c = _visor_line(nose)
    block = [Vector(H["T"]) + Vector((0, 0.0, -0.02)), Vector(H["F"]) + Vector((0, 0.03, 0.0))]
    for sx in (-1, 1):
        block += [Vector((sx * q.x, q.y, q.z)) for q in (a + Vector((0, 0, -0.02)), c, a + inward * 0.3, c + inward * 0.3)]
    b[P].hull(block)
    return cutters


def hull_plates(frame):
    """Sheet 31, the hull's armour, all HARD (spectre_cages.KINDS): the roof (its lip over the slit is the brow), the
    jaw under the slit, the flank with its vent deck, and a cheek slab a side, thicker and proud of them, its rim
    chamfered wide so its raked front edge reads as the bolted band the hero draws. Returns the shells."""
    return [cage("Hull.Roof", "roof", None, frame, thickness=0.1, bevel=0.016), cage("Hull.Jaw", "jaw", None, frame, thickness=0.06, bevel=0.012),
            cage("Hull.Flank", "flank", None, frame, thickness=0.05, bevel=0.01),
            cage("Hull.CheekR", "cheek", None, frame, thickness=0.11, bevel=0.035), cage("Hull.CheekL", "cheek", None, frame @ MIRX, thickness=0.11, bevel=0.035)]


def tail(b):
    """Sheet 31, rear view: the hull's back. A tall spine box down the middle, from above the roof to under the
    belly (panels up its rear face), a louvred block each side of it, and a low sensor box on the roof's rear edge.
    Hull frame."""
    import hardpoint as H
    y, _, chine, belly = SS.AFT[-1]
    zb, zc, zr = belly[1], chine[1], SS.HULL[0]["ridge"]
    d, k = b["gunmetal"], b[P]
    x0, y0, y1, z0, z1 = 0.52, y - 0.42, y + 0.25, zb - 0.75, zr + 0.04
    d.box(T((0, (y0 + y1) / 2, (z0 + z1) / 2)), (2 * x0 - 0.08, y1 - y0 - 0.06, z1 - z0 - 0.06))
    for j in range(4):
        za, zc_ = z0 + j * (z1 - z0) / 4, z0 + (j + 1) * (z1 - z0) / 4
        slab(k, [(-x0, y0, za), (x0, y0, za), (x0, y0, zc_), (-x0, y0, zc_)], 0.07 + 0.04 * (j % 2), 0.03, out=(0, -1, 0))
    for sx in (-1, 1):
        slab(k, [(sx * x0, y0, z0 + 0.6), (sx * x0, y1, z0 + 0.6), (sx * x0, y1, z1), (sx * x0, y0, z1)], 0.06, 0.03, out=(sx, 0, 0))
        cx, cz, w, h = sx * (x0 + 0.34), zc - 0.1, 0.56, 1.2
        d.box(T((cx, y - 0.1, cz)), (w, 0.5, h))
        k.prism(F((cx, y - 0.1, cz + h / 2), (0, 0, 1), (0, 1, 0)), M.rect(w + 0.06, 0.56, 0.06), 0.06, 0.02)
        H.louvres(d, F((cx, y - 0.36, cz), (0, -1, 0), (0, 0, 1)), w - 0.14, h - 0.2, 6, 0.05, 0.05)
    slab(k, [(-x0, y0, z1), (x0, y0, z1), (x0, y1, z1), (-x0, y1, z1)], 0.06, 0.03, out=(0, 0, 1))
    k.prism(T((0, y + 0.1, z1 + 0.06)), M.rect(0.5, 0.42, 0.06), 0.2, 0.04)
    d.rod(Vector((0.42, y + 0.05, z1)), Vector((0.42, y - 0.1, z1 + 0.9)), 0.014, 6)
    return b


def hump(b):
    """Sheet 31, side view and hero: the low equipment along the roof's flat top behind the pods' line: a long
    hatch box with a stepped lid, a ringed port ahead of it. Hull frame."""
    a, c = SS.HULL[0], SS.HULL[1]
    d, k = b["gunmetal"], b[P]
    z = lambda y: a["ridge"] + (c["ridge"] - a["ridge"]) * (y - a["y"]) / (c["y"] - a["y"]) - 0.03  # noqa: E731
    slope = math.degrees(math.atan2(c["ridge"] - a["ridge"], c["y"] - a["y"]))
    at = T((0, -1.2, z(-1.2))) @ RX(slope)
    k.prism(at, M.rect(0.62, 1.0, 0.08), 0.2, 0.05)
    k.prism(at @ T((0, 0, 0.2)), M.rect(0.4, 0.6, 0.05), 0.05, 0.02)
    d.lathe(T((0, -0.45, z(-0.45))) @ RX(slope), [(0, 0), (0.15, 0), (0.15, 0.07), (0.1, 0.07), (0.1, 0.035), (0, 0.035)], 20)
    return b


def guts(b):
    """Sheet 31, hero view, under the beak: the dark machinery the hull hangs over. A faceted keel block, a cross
    drum with ring bands, two blocks at the chin, hoses in loops between the chin and the keel. Hull frame."""
    d, m, r = b["gunmetal"], b["machine"], b["rubber"]
    zb = SS.AFT[1][3][1] + 0.25
    d.hull([(0.62, -0.2, zb + 0.05), (0.6, 2.3, zb + 0.1), (0.4, 0.0, zb - 0.55), (0.34, 1.9, zb - 0.28), (0.3, 2.75, zb + 0.02)], mirror=True)
    ax = F((0, 1.15, zb - 0.32), (1, 0, 0), (0, 0, 1))
    d.cylinder(ax, 0.27, 1.5, 24)
    for x in (-0.62, -0.3, 0.3, 0.62):
        m.lathe(ax @ T((0, 0, x - 0.04)), [(0.27, 0), (0.32, 0), (0.32, 0.08), (0.27, 0.08)], 24)
    for s in (-1, 1):
        d.box(T((s * 0.42, 2.25, zb - 0.1)), (0.34, 0.5, 0.3))
        m.box(T((s * 0.78, 0.55, zb - 0.2)), (0.26, 0.7, 0.34))
        for j in range(3):
            x = s * (0.16 + 0.17 * j)
            cable(r, (x, 2.35, zb - 0.2), (x * 1.5, 0.35 + 0.15 * j, zb - 0.45), 0.045, 0.28 + 0.07 * j)
    return b


def pelvis(b):
    """Sheet 31, hero and rear views: the block between the hips round the kit's axle, a shield plate on its front
    (the hero's pentagonal apron) and its back. World frame; carried by the axle."""
    d, k = b["gunmetal"], b[P]
    hz = SS.LAYOUT["hip"][2]
    d.hull([(0.5, -0.55, hz - 0.45), (0.5, 0.55, hz - 0.45), (0.56, -0.62, hz + 0.4), (0.56, 0.62, hz + 0.4), (0.3, -0.4, hz - 0.8), (0.3, 0.4, hz - 0.8)], mirror=True)
    for s in (-1, 1):
        k.hull([(0.44, s * 0.6, hz + 0.42), (0.5, s * 0.74, hz - 0.02), (0.24, s * 0.7, hz - 0.82), (0.4, s * 0.58, hz - 0.3), (0.4, s * 0.6, hz + 0.42), (0.2, s * 0.6, hz - 0.8)], mirror=True)
        slab(k, [(-0.26, s * 0.75, hz - 0.5), (0.26, s * 0.75, hz - 0.5), (0.3, s * 0.75, hz + 0.25), (-0.3, s * 0.75, hz + 0.25)], 0.06, 0.03, out=(0, s, 0))
    return b


def waist_column(b):
    """Sheet 31, hero and rear views: the ribbed column from the waist's pin up into the hull's belly. Hull frame
    (it pitches with the hull about the pin at its foot)."""
    d, m = b["gunmetal"], b["machine"]
    wz, top = SS.LAYOUT["waist"][2], SS.AFT[1][3][1] + 0.3
    d.cylinder(T((0, 0, (wz + top) / 2)), 0.4, top - wz, 32)
    for j in range(4):
        m.lathe(T((0, 0, wz + 0.12 + j * 0.2)), [(0.4, 0), (0.47, 0), (0.47, 0.09), (0.4, 0.09)], 32)
    return b


# --- pods, shoulders -------------------------------------------------------------------------------------------------------

def pods(frame):
    """Sheet 31: the two shoulder pods as free cages sized to the rear view (spectre_cages.pod_prow, pod_rack), the
    prowed one on the mech's right, the rack's on its left (the hero's sides), each on a pylon into the hull's
    flank; a lapped plate on the outer wall and a roof plate, as the hero's near pod shows them. Returns the shells
    and where the rack's face goes (hull frame)."""
    pod = SS.LAYOUT["pod"]
    right = cage("PodR.shell", "pod_prow", None, frame, thickness=0.07, bevel=0.014)
    left = cage("PodL.shell", "pod_rack", None, frame @ MIRX, thickness=0.07, bevel=0.014)
    b = M.Build("Pods", None, frame)
    d, k = b["gunmetal"], b[P]
    for sx in (-1, 1):
        d.box(T((sx * (pod["x"] - pod["half"] - 0.02), 0.5 * (pod["y0"] + pod["y1"]) - 0.2, pod["top"] - 0.85)), (0.6, 1.5, 1.0))            # the pylon into the hull's flank
        xo = sx * (pod["x"] + pod["half"])
        slab(k, [(xo, pod["y0"] + 0.35, pod["top"] - 1.3), (xo, pod["y0"] + 1.5, pod["top"] - 1.32), (xo, pod["y0"] + 1.5, pod["top"] - 0.72), (xo, pod["y0"] + 0.35, pod["top"] - 0.7)], 0.06, 0.03, 0.02, out=(sx, 0, 0))
        d.box(T((sx * (pod["x"] - 0.1), pod["y0"] + 0.02, pod["top"] - 0.85)), (0.8, 0.1, 0.7))                                             # the rear face's dark panel
    b.done()
    return right, left


def rack_tail(b):
    """Sheet 31, rear view: the rack's back end, a box standing above its pod's roof with the launch tubes' blast
    ports in its rear face (the rear view draws six, in two rows). It stands on the pod the HERO gives the rack (the
    mech's left; the rear view draws it on the other shoulder: spectre_skel's header). Hull frame."""
    pod = SS.LAYOUT["pod"]
    d, k = b["gunmetal"], b[P]
    x, y0, y1, z0, z1 = -(pod["x"] + 0.03), pod["y0"] + 0.12, pod["y0"] + 0.95, pod["top"] - 0.12, pod["top"] + 0.42
    k.prism(F((x, (y0 + y1) / 2, z0), (0, 0, 1), (0, 1, 0)), M.rect(0.96, y1 - y0, 0.06), z1 - z0, 0.04)
    d.box(T((x, y0 - 0.005, (z0 + z1) / 2 + 0.03)), (0.8, 0.03, 0.4))
    for i in range(3):
        for j in range(2):
            at = F((x + (i - 1) * 0.25, y0 - 0.02, z0 + 0.17 + j * 0.2), (0, -1, 0), (0, 0, 1))
            b["machine"].lathe(at, [(0.085, 0), (0.085, 0.03), (0.06, 0.03), (0.06, 0.0)], 16)
            b["rubber"].cylinder(at @ T((0, 0, 0.004)), 0.058, 0.01, 12)
    return b


def hanger(b, sx, drop, stub=0.6):
    """Sheet 31, rear view and hero: the shoulder's housing hanging from the pod's hood down to the gun's pin. The
    pin is a stub axle `stub` long running inboard from the gun, and the housing closes round it: an armoured box
    inboard of the gun from the hood down past the pin, a cheek plate outboard, a cross block under the hood, and
    the pin's bolted disc on the outer end. Nothing of the axle shows. Frame: origin on the pin's outer end (the
    gun's middle), z up, x lateral."""
    d, k = b["gunmetal"], b[P]
    x0, x1 = -sx * 0.3, -sx * (stub + 0.3)                    # the box: from beside the gun's cradle to past the stub's inner end
    k.hull([(x, y * (1.0 if z > -0.2 else 0.7), z) for x in (x0, x1) for y in (-0.42, 0.42) for z in (drop, -0.2, -0.4)])
    slab(k, [(x0 * 0.98, -0.3, drop - 0.25), (x0 * 0.98, 0.3, drop - 0.25), (x0 * 0.98, 0.26, -0.12), (x0 * 0.98, -0.26, -0.12)], 0.05, 0.03, 0.0, out=(sx, 0, 0))
    d.hull([(sx * 0.34 + e, dy, dz) for e in (-0.05, 0.05) for dy, dz in ((-0.4, drop), (0.4, drop), (-0.24, -0.22), (0.24, -0.22))])
    d.box(T((-sx * 0.3, 0, drop - 0.08)), (0.8, 0.8, 0.18))
    slab(k, [(sx * 0.42, -0.36, drop - 0.2), (sx * 0.42, 0.36, drop - 0.2), (sx * 0.42, 0.22, -0.1), (sx * 0.42, -0.22, -0.1)], 0.06, 0.03, 0.0, out=(sx, 0, 0))
    pivot(b, F((0, 0, 0), (1, 0, 0), (0, 0, 1)), 0.3, 0.6)
    return b


# --- the legs (the left leg's frames: x outboard) ---------------------------------------------------------------------------

def hip_housing(b, drop=0.3):
    """Sheet 31, hero and rear views: the hip. A wide drum on the pitch pin with a stepped cap outboard, the ribbed
    boot the hero shows inboard of it (the abduction's gaiter), a block down to the abduction pin. Frame: the hip
    cross's (origin on the pitch pin, z down)."""
    d, m, r = b["gunmetal"], b["machine"], b["rubber"]
    ax = F((0.1, 0, 0), (1, 0, 0), (0, 0, 1))
    d.cylinder(ax, 0.5, 0.56, 36)
    m.lathe(ax @ T((0, 0, 0.28)), [(0, 0), (0.54, 0), (0.54, 0.1), (0.4, 0.1), (0.4, 0.18), (0.22, 0.18), (0.22, 0.24), (0, 0.24)], 36)
    b["steel"].bolts(ax @ T((0, 0, 0.38)), 0.46, 10, 0.03, 0.03)
    for j in range(4):
        r.lathe(F((-0.2 - 0.09 * j, 0, 0), (-1, 0, 0), (0, 0, 1)), [(0.36, 0), (0.44, 0.045), (0.36, 0.09)], 28)
    d.box(T((0, 0, drop)), (0.5, 0.5, 0.3))
    return b


def shin_link(b, L=1.53):
    """Sheet 31, side view and LEG ASSEMBLY: under the shin's cover plates (spectre_cages.shin), a cross tube and a
    dark liner box the plates stand on. Frame: the shin link's."""
    g = b["gunmetal"]
    g.cylinder(F((0, 0, L / 2), (1, 0, 0), (0, 0, 1)), 0.11, 0.6, 12)
    g.box(T((0, -0.13, L / 2)), (0.66, 0.34, L - 0.9))      # kept to the link's upper side: the knee's ram runs along the lower (ram core met it there)
    return b


def shank_beam(b, L=1.84):
    """Sheet 31, hero and side views: inside the shank's box of plates, a dark liner, and down the cannon link's
    back a shallow ribbed beam, kept shallow so the hock's two rams run clear behind it (ram core met a deeper one;
    the rams' own brackets replace the second pass's heel lugs). Frame: the cannon link's."""
    g, m = b["gunmetal"], b["machine"]
    g.box(T((0, -0.08, L / 2)), (0.36, 0.2, L - 0.3))
    g.box(T((0, 0.14, 0.92)), (0.74, 0.5, 1.4))            # the liner the box of plates stands on
    for j in range(4):
        m.box(T((0, -0.19, 0.4 + j * 0.32)), (0.3, 0.04, 0.08))
    return b


def thigh_back(b, L=1.73):
    """Sheet 31, rear view: the thigh's rear, which the leaf does not reach: a stepped pair of flat plates down the
    link's back (the rear view draws the thighs plated, not bare). Frame: the thigh link's."""
    k = b[P]
    slab(k, [(-0.3, -0.33, 0.25), (0.3, -0.33, 0.25), (0.28, -0.33, 0.95), (-0.28, -0.33, 0.95)], 0.07, 0.03, out=(0, -1, 0))
    slab(k, [(-0.26, -0.33, 1.0), (0.26, -0.33, 1.0), (0.22, -0.33, L - 0.38), (-0.22, -0.33, L - 0.38)], 0.05, 0.03, out=(0, -1, 0))
    return b


def leg_dress(tag, leg, mirror):
    """One leg's armour and joints on its kit links: the thigh's leaf (ONE shell), the knee cap, the hock shield and
    the shank's plate as free cages; the hip's housing, bolted discs on the knee, hock and ankle pins, the shin
    link's cover, the shank's beam. `mirror`: the right leg."""
    D = SS.DIMS
    to = MIRX if mirror else None
    out = [cage(f"{tag}.Leaf", "thigh", leg["thigh"], to, thickness=0.09, bevel=0.014), cage(f"{tag}.KneeCap", "knee_cap", leg["thigh"], to, thickness=0.1, bevel=0.012),
           cage(f"{tag}.HockShield", "hock_shield", leg["shin"], to, thickness=0.08, bevel=0.012), cage(f"{tag}.Shank", "shank", leg["cannon"], to, thickness=0.07, bevel=0.016),
           cage(f"{tag}.ShinBox", "shin", leg["shin"], to, thickness=0.07, bevel=0.016)]
    on_link(f"{tag}.ThighBack", leg["thigh"], thigh_back, mirror, L=D["thigh"])
    on_link(f"{tag}.HipHousing", leg["hip"], hip_housing, mirror)
    lateral = lambda z: F((0, 0, z), (1, 0, 0), (0, 0, 1))  # noqa: E731
    on_link(f"{tag}.KneePin", leg["thigh"], pivot, mirror, at=lateral(D["thigh"]), r=0.36, w=0.92)
    on_link(f"{tag}.HockPin", leg["shin"], pivot, mirror, at=lateral(D["shin"]), r=0.26, w=0.84)
    on_link(f"{tag}.AnklePin", leg["cannon"], pivot, mirror, at=lateral(D["cannon"]), r=0.26, w=0.78)
    on_link(f"{tag}.ShinLink", leg["shin"], shin_link, mirror, L=D["shin"])
    on_link(f"{tag}.ShankBeam", leg["cannon"], shank_beam, mirror, L=D["cannon"])
    return out


class LegRam:
    def __init__(self, entry, name, asked):
        self.entry, self.name, self.asked = entry, name, asked

    def report(self):
        e = self.entry
        if e is None:
            return {"name": self.name, "found": False, "bore": self.asked}
        return {"name": self.name, "found": True, "bore": round(e.ram.bore, 4), "record": e.child.get(f"ram_{e.name}"), "length": getattr(e, "length", None), "extension": getattr(e, "extension", None)}


def seat_rams(body, limits):
    """Sheet 31, LEG ASSEMBLY ('articulated knee joint, hydraulic actuators') and the hero: the leg's rams, seated by
    ram core's search (brokkr_kitbash/ram.py through bodyplan.hinge_ram): one behind the knee from the thigh's back
    to the shin link, a pair behind the shank from the shin link to the cannon link (the hero shows them right of
    the near shank). Each is sized and seated so that its barrel and rod clear the links and their dress over the
    joint's whole recorded range (`limits`: {object name: (mechanism, lo, hi)}), and its mechanism record is kept on
    the driven link. A ram that finds no seat is reported and not drawn. Returns [LegRam]."""
    import bodyplan as BP
    D = SS.DIMS
    out = []
    M.update()

    def dress(link):
        return [link] + [o for o in bpy.data.objects if o.parent is link and o.type == "MESH" and not o.get("kit_part") and not o.name.endswith((".rod", ".barrel", ".eyes"))]

    for side, leg in body["legs"].items():
        for key in ("shin", "cannon"):
            obj = leg[key]
            _, lo, hi = limits[obj.name]
            rest = float(obj["kit_roll"])
            obj["bp_range"] = [lo - rest, hi - rest, 1.0, rest]
        th, sh_, cn = leg["thigh"], leg["shin"], leg["cannon"]
        grid = lambda L, ys, zs: [(0.0, y, L * z) for y in ys for z in zs]  # noqa: E731  seats on brackets proud of a link's face
        ys = (0.4, 0.5, 0.62)
        # Both seats stand on the same face of their links: a ram from one face to the other passes through the joint (every
        # such seat pair clashed with the links). The grids are the pairs that pass ram core's stroke, toggle and arm gates
        # for these ranges (work/ramlab.py scanned them without clearance).
        # In the links' own plane every pair that passes those gates runs through a link (the legs stand folded 77 to 131
        # degrees at the knee): the knee's ram stands beside the links on the inboard side, the hock's pair outside the
        # shank's box, where the hero draws them.
        inboard = -0.43 if side == "L" else 0.43
        asks = [(f"Leg{side}.Knee", sh_, th, 0.075, (0.15, 0.25, 0.35, 0.5), (0.55, 0.7, 0.85), (inboard,)),
                (f"Leg{side}.Hock", cn, sh_, 0.06, (0.15, 0.25, 0.4, 0.65, 0.85), (0.15, 0.55, 0.75, 0.85), (-0.56, 0.56))]
        for name, child, parent, bore, za, zb, offsets in asks:
            entry = None
            avoid = {o.name: (body_, [o]) for body_, link in (("parent", parent), ("child", child)) for o in dress(link)}     # a part an object: a clash names what it met
            if os.environ.get("SPECTRE_RAMDEBUG"):
                _ram_debug(BP, name, child, parent, bore, za, zb, offsets, avoid, grid, ys, D)
                continue
            for face in (-1, 1):
                sa, sb = grid(parent["kit_length"] if "kit_length" in parent else D[parent.name.split(".")[1].lower()], [face * y for y in ys], za), grid(D[child.name.split(".")[1].lower()], [face * y for y in ys + (0.75,)], zb)
                entry = BP.hinge_ram(name, child, bore, sa, sb, avoid, offsets=offsets, scales=(1.0, 0.8))
                if entry:
                    break
            out.append(LegRam(entry, name, bore))
    print(f"RAMS: {sum(1 for r in out if r.entry)} of {len(out)} seated by ram core", flush=True)
    return out


def _ram_debug(BP, name, child, parent, bore, za, zb, offsets, avoid, grid, ys, D):
    """Why each face's best seat pairs fail: the gate, the angle and the object met."""
    from dataclasses import replace
    import numpy as np
    ram = BP.ramcore()
    pivot, axis, rest0 = BP.hinge(child)
    lo, hi = BP.limits(child)
    M.update()
    wp, wc = parent.matrix_world.inverted(), rest0 @ child.matrix_world.inverted()
    shells = {part: BP.closed_shells(objs, wp if body_ == "parent" else wc) for part, (body_, objs) in avoid.items()}
    parts = {part: body_ for part, (body_, _) in avoid.items()}
    body = ram.Ram(bore)
    oracle = ram.Signed(shells, cap=body.reach())
    for face in (-1, 1):
        sa, sb = grid(D[parent.name.split(".")[1].lower()], [face * y for y in ys], za), grid(D[child.name.split(".")[1].lower()], [face * y for y in ys + (0.75,)], zb)
        passed = []
        for seat in ram.candidates("direct", {"pivot": list(pivot), "axis": list(axis), "lo": lo, "hi": hi, "offsets": offsets}, {"a": [list(p) for p in sa], "b": [list(rest0 @ Vector(p)) for p in sb]}):
            try:
                m = ram.Mechanism("direct", list(pivot), list(axis), lo, hi, offsets=offsets, **seat)
                f = ram._fit(m, body, 13, clear=False)
            except ram.RamError:
                continue
            if f.ok:
                passed.append((f.arm_min, m))
        passed.sort(key=lambda e: -e[0])
        met = {}
        for arm, m in passed[:40]:
            r = min(3.0 * body.bore, 0.45 * float(np.linalg.norm(m.b - m.a)))
            touch = {member: [(p, "a" if b_ == "parent" else "b", r, 0.0) for p, b_ in parts.items()] for member in ("barrel", "rod")}
            f2 = ram._fit(replace(m, parts=parts, touch=touch), body, 13, oracle, None)
            for w in f2.why:
                key = w[3].split("part ")[-1]
                met[key] = met.get(key, 0) + 1
            if f2.ok:
                print("RAMDEBUG", name, face, "OK", np.round(m.a, 2).tolist(), np.round(m.b, 2).tolist(), flush=True)
        print("RAMDEBUG", name, "face", face, len(passed), "pass the gates; of the best 40, met:", met, flush=True)


def draw_rams(rams):
    """Each seated ram drawn from its record at the pose as it stands (bodyplan.draw_ram)."""
    import bodyplan as BP
    BP.draw_rams([r.entry for r in rams])


# --- the detail pass ---------------------------------------------------------------------------------------------------------

def detail(legs=("LegL", "LegR")):
    """The detail pass by surface.py on the free-cage shells (surface.Skin reads the cage under its Subdivision):
    panel lines across the roof, the cheeks, the leaves and the shanks, as the hero's plates break; a hatch on the
    roof's flat top and one on each pod's outer wall; bolt rows inside the rims; vent slots in the cheek and the
    pods' hoods; access ports on the leaves; the 03 on the rack pod's outer wall and the roof, the far pod's number;
    lifting eyes, a grab handle by the cockpit; bitten edges and scratches. Each feature is tried on its own: one
    that misses its plate is reported, not drawn. Returns (made, failed)."""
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
                failed.append(f"{plate}: {lost} cutters fall where the plate is cut away; left out")
            skin.commit()
        except BaseException as error:
            failed.append(f"{plate} commit: {type(error).__name__} {error}")

    def rim(k, spacing=0.3, r=0.016, offset=0.07):
        return (f"bolts on rim {k}", lambda s: S.bolt_row(s, S.along(s, ("rim", k), spacing=spacing, offset=offset, margin=0.12), r=r))

    def line(a, b, d, gap=0.022):
        return ("line", lambda s: S.panel_line(s, ("line", a, b, d), gap=gap))

    down, pod = (0, 0, -1), SS.LAYOUT["pod"]
    roof = []
    for sx in (-1, 1):
        roof += [line((sx * 0.05, y, 9), (sx * 0.7, y + 0.12, 9), down) for y in (0.2, 1.75, 2.75)]
        roof += [("eye", lambda s, sx=sx: S.lifting_eye(s, s.at((sx * 0.3, 1.0, 9), down, up=(0, 1, 0)), 0.08)),
                 ("dings", lambda s, sx=sx: S.edge_dings(s, "rim", count=7, seed=4 + sx, near=(sx * 0.6, 2.4, 6.6))),
                 ("scratches", lambda s, sx=sx: S.scratches(s, s.at((sx * 0.3, 2.4, 9), down, up=(0, 1, 0)), (0.4, 0.6), 8, seed=2 + sx))]
    roof += [("hatch", lambda s: S.hatch(s, s.at((0.0, -0.3, 9), down, up=(0, 1, 0)), (0.5, 0.42))), ("03", lambda s: S.numeral(s, s.at((0.34, 1.45, 9), down, up=(-0.4, 1, 0)), "03", 0.22, "marking")),
             ("brow bolts", lambda s: S.bolt_row(s, S.along(s, "rim", spacing=0.22, offset=0.07, margin=0.15, near=(-0.55, 2.7, 6.5)), r=0.016)),
             ("brow bolts", lambda s: S.bolt_row(s, S.along(s, "rim", spacing=0.22, offset=0.07, margin=0.15, near=(0.55, 2.7, 6.5)), r=0.016))]
    on("Hull.Roof", roof)
    jaw = []
    for sx in (-1, 1):
        jaw += [("sill bolts", lambda s, sx=sx: S.bolt_row(s, S.along(s, "rim", spacing=0.2, offset=0.06, margin=0.1, near=(sx * 0.3, 2.95, 6.22)), r=0.014)),
                ("port", lambda s, sx=sx: S.access_port(s, s.at((sx * 0.25, 3.3, 9), down), 0.05))]
    on("Hull.Jaw", jaw)
    for name in ("Hull.CheekR", "Hull.CheekL"):
        # a cheek's cage is written for the right side; the left is its mirror, and its rays are given in the cage's own frame
        wall = (-1, -0.45, -0.4)                                  # against the slab's own normal
        ray = lambda y, z: (4.5165 - 0.45 * y - 0.4 * z + 2.0, y + 0.9, z + 0.8)  # noqa: E731  the ray's start for the plane's point at (y, z)
        on(name, [("front bolts", lambda s: S.bolt_row(s, S.along(s, "rim", spacing=0.15, offset=0.07, margin=0.08, near=(0.72, 2.9, 6.25)), r=0.016)),
                  line(ray(2.78, 6.02), ray(2.62, 6.44), wall), line(ray(2.08, 6.02), ray(1.95, 6.68), wall),
                  ("port", lambda s: S.access_port(s, s.at(ray(2.5, 6.2), wall), 0.05)),
                  ("number", lambda s: S.numeral(s, s.at(ray(1.72, 6.5), wall), "A", 0.2, "marking")),
                  ("dings", lambda s: S.edge_dings(s, "rim", count=8, seed=21)),
                  ("scratches", lambda s: S.scratches(s, s.at(ray(2.35, 6.3), wall), (0.5, 0.3), 9, seed=7))])
    flank = []
    for sx in (-1, 1):
        flank += [("deck vents", lambda s, sx=sx: S.vent_slots(s, S.along(s, ("line", (sx * 0.84, 1.7, 9), (sx * 0.98, 1.15, 9), down), count=3, turn=90), 0.22, 0.05)),
                  ("deck port", lambda s, sx=sx: S.sensor_window(s, s.at((sx * 0.8, 2.05, 9), down, up=(0, 1, 0)), (0.2, 0.08)))]
    on("Hull.Flank", flank)
    for name, sx in (("PodR.shell", 1), ("PodL.shell", -1)):
        # a pod's cage is written for the right side; the left is its mirror, and its rays are given in the cage's own frame
        wall, x = (-1, 0, 0), 9
        steps = [line((x, pod["y0"] + 0.15, pod["top"] - 0.62), (x, pod["y0"] + (1.9 if sx > 0 else 1.0), pod["top"] - 0.66), wall),
                 ("gills", lambda s: S.vent_slots(s, S.along(s, ("line", (pod["x"] + 0.78, pod["y0"] + 0.3, 9), (pod["x"] + 0.78, pod["y0"] + 0.95, 9), (-0.35, 0, -1)), count=3, turn=90), 0.2, 0.035)),
                 line((pod["x"] - 0.5, pod["y0"] + 0.9, 9), (pod["x"] + 0.3, pod["y0"] + 0.9, 9), down),
                 ("eye", lambda s: S.lifting_eye(s, s.at((pod["x"] - 0.1, pod["y0"] + 0.45, 9), down, up=(0, 1, 0)), 0.08))]
        if sx > 0:
            steps += [("hatch", lambda s: S.hatch(s, s.at((x, pod["y0"] + 1.5, pod["top"] - 0.85), wall), (0.4, 0.3))),
                      ("number", lambda s: S.numeral(s, s.at((x, pod["y0"] + 0.7, pod["top"] - 0.85), wall), "B01", 0.26, "marking"))]
        else:
            steps += [("number", lambda s: S.numeral(s, s.at((x, pod["y0"] + 0.6, pod["top"] - 0.9), wall), "03", 0.34, "marking"))]
        on(name, steps)
    L = SS.DIMS
    for tag in legs:
        # leg cages are written for the left leg: x outboard
        side, front = (-1, 0, 0), (0, -1, 0)
        on(f"{tag}.Leaf", [line((9, -0.5, 0.62), (9, 0.5, 0.62), side), line((9, -0.5, 1.5), (9, 0.5, 1.5), side), line((-0.1, 9, 0.62), (0.5, 9, 0.62), front), line((-0.1, 9, 1.5), (0.5, 9, 1.5), front),
                           ("port", lambda s: S.access_port(s, s.at((9, -0.12, 0.3), side), 0.07)), ("inset", lambda s: S.inset(s, s.at((9, 0.1, 1.05), side), (0.34, 0.2))),
                           rim(0, 0.26), rim(1, 0.26), ("dings", lambda s: S.edge_dings(s, ("rim", 0), count=8, seed=11)),
                           ("scratches", lambda s: S.scratches(s, s.at((9, 0.1, 1.75), side), (0.5, 0.3), 9, seed=5))])
        on(f"{tag}.Shank", [line((-0.3, 9, 0.8), (0.3, 9, 0.8), front), ("gills", lambda s: S.vent_slots(s, S.along(s, ("line", (0.0, 9, 0.4), (0.0, 9, 0.62), front), count=2), 0.26, 0.03)),
                            rim(0, 0.22, 0.013, 0.055), ("dings", lambda s: S.edge_dings(s, ("rim", 1), count=5, seed=13))])
        on(f"{tag}.KneeCap", [line((-0.2, 9, L["thigh"] + 0.28), (0.45, 9, L["thigh"] + 0.28), front), rim(0, 0.18, 0.013, 0.05)])
        on(f"{tag}.HockShield", [("boss", lambda s: S.access_port(s, s.at((9, 0.0, L["shin"]), side), 0.13, bolts=8)), rim(0, 0.2, 0.013, 0.06)])
    print(f"DETAIL: {made[0]} features made, {len(failed)} failed" + "".join("\n  DETAIL FAILED " + f for f in failed), flush=True)
    return made[0], failed
