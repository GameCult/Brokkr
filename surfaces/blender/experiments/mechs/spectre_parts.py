"""Parts of SPECTRE (concept sheet 31, images/31.webp: hero view, rear view, right side view; insets COCKPIT / OPTICS,
LEFT ARM WEAPON, RIGHT SHOULDER, LEG ASSEMBLY, FOOT DETAIL), second pass. Runs inside Blender beside mechlib.

The sculpted plates are free cages (spectre_cages.py: roof, cheek, flank, the two pods, the thigh's leaf, the shank,
the knee cap, the hock shield), made by brokkr_kitbash.shell and fitted by brokkr_reference.fit_shell (spectre_fit.py).
The hull is built mass first: a dark closed core under the plates (hull_core), the cockpit's wells carved from it
(visor), then the plates. Every limb is a kit chain (splayleg.py; the waist and the guns' pins here), and every part
below is carried by the kit part it belongs to, so the build re-poses for each view of the sheet.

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
  strut(name, a, b, bore, host)         a ram between two world points at the pose as it stands (rams())

Parts: hull_core, visor, hull_plates, tail, hump, guts, pelvis, waist_column, pods, hanger, hip_housing, shin_link,
shank_beam, leg_dress, rams, detail.
"""
import math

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
    obj = M.shell_action(name, CG.sheet(spec), M.Build(name, host, to_host), mat, thickness=thickness, levels=levels, bevel=bevel)
    CAGES[name] = dict(CG.counts(spec), cage=key, built=M.CAGES.get(name))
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
    """Sheet 31, the hull as one closed mass: a wedge under a slab roof that falls from the tail to a point over the
    visor, widest on its chine, tucked under to a narrow belly. It is drawn inside the plates' own lines as they
    stand fitted (spectre_cages.hull_lines), `shrink` inside them: under the plates the dark core; with shrink 0 the
    volume the silhouettes are checked against."""
    lines = CG.hull_lines()
    ys = [s["y"] for s in SS.HULL[:5]] + [SS.HULL[5]["y"] - 0.15]
    rings = []
    for y in ys:
        ridge, edge, chine, belly = (CG._edge(lines[k], y) for k in ("ridge", "edge", "chine", "belly"))
        edge[0] = min(edge[0], 0.62)
        zc = 0.5 * (ridge[2] + belly[2])
        pts = [(-belly[0], belly[2]), (-chine[0], chine[2]), (-edge[0], edge[2]), (0.0, ridge[2]), (edge[0], edge[2]), (chine[0], chine[2]), (belly[0], belly[2])]
        ring = []
        for x, z in pts:
            v = Vector((x, z - zc))
            v = v * max(0.0, 1.0 - shrink / max(v.length, 1e-6))
            ring.append(Vector((v.x, y, zc + v.y)))
        rings.append(ring)
    n = 7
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
    """(brow point, lip point) on the right side at share t of the aperture, y0 to the beak: the roof plate's edge
    and the cheek's upper lip as the cages stand."""
    roof, cheek = CG.CAGES["roof"]()["verts"], CG.CAGES["cheek"]()["verts"]
    brow = [roof[i] for i in (10, 11, 12, 13, 14)]
    lip = [cheek[i] for i in (0, 1, 2)]
    y0, y1 = lip[0][1] + 0.06, lip[2][1] - 0.02
    y = y0 + (y1 - y0) * t
    return Vector(CG._edge(brow, y)), Vector(CG._edge(lip, y))


def visor(frame, b, inset=0.14, mullions=(0.36, 0.7)):
    """Sheet 31, COCKPIT / OPTICS ('deeply recessed cockpit with armored optical aperture') and the hero: a glazed
    aperture each side of the beak, the whole gap between the roof plate's edge (the brow, which overhangs it) and
    the cheek's upper lip: 0.3 m high at its rear end, 1.2 m long, closing to the beak. A well is carved from the
    core behind it; set `inset` back in the well a glass pane in a dark frame, a sill and a head rail, two mullions,
    a jamb at the rear end with the lamp the inset shows there. Returns the wells' cutters; draws on b (hull frame)."""
    cutters = []
    for s in (-1, 1):
        side = lambda p: Vector((s * p.x, p.y, p.z))  # noqa: E731
        n = 8
        tops, lips = zip(*[_visor_line(k / n) for k in range(n + 1)])
        inward = Vector((-1.0, 0.0, -0.12)).normalized()
        well = M.Geo()
        well.hull([side(p + Vector((0.2, 0, 0.03))) for p in (tops[0], tops[-1])] + [side(p + Vector((0.2, 0, -0.03))) for p in (lips[0], lips[-1])]
                  + [side(p + inward * 0.5 + Vector((0, 0, 0.05))) for p in (tops[0], tops[-1])] + [side(p + inward * 0.5 + Vector((0, 0, -0.05))) for p in (lips[0], lips[-1])])
        cutters.append(MS._cutter(f"Visor.cut.{'L' if s < 0 else 'R'}", well.bm, frame))
        pane_t = [p + inward * inset for p in tops]
        pane_l = [p + inward * (inset - 0.04) for p in lips]
        for k in range(n):
            b["glass"].hull([side(p) for p in (pane_t[k], pane_t[k + 1], pane_l[k], pane_l[k + 1])] + [side(p + inward * 0.025) for p in (pane_t[k], pane_t[k + 1], pane_l[k], pane_l[k + 1])])
        g = b["gunmetal"]
        rail = [(-0.03, -0.025), (0.03, -0.025), (0.03, 0.025), (-0.03, 0.025)]
        g.sweep([side(p + inward * (inset - 0.03)) for p in pane_t], rail, Vector((0, 0, 1)))
        g.sweep([side(p + inward * (inset - 0.07)) for p in pane_l], rail, Vector((0, 0, 1)))
        for t in mullions:
            a, c = _visor_line(t)
            g.rod(side(a + inward * (inset - 0.03)), side(c + inward * (inset - 0.07)), 0.022, 6)
        a, c = _visor_line(0.0)
        g.hull([side(p) for p in (a + inward * 0.02, c + inward * 0.02, a + inward * (inset + 0.04), c + inward * (inset + 0.02))] + [side(p + Vector((0, 0.07, 0))) for p in (a + inward * 0.02, c + inward * 0.02, a + inward * (inset + 0.04), c + inward * (inset + 0.02))])
        mid = a.lerp(c, 0.5) + inward * 0.03 + Vector((0, 0.035, 0))
        b["lamp"].box(T(side(mid + Vector((0.0, 0.0, 0.0)))), (0.05, 0.09, 0.1))
        # the sill: the cheek's lip turned in to the pane, so the aperture has a floor and the wall's thickness shows
        for k in range(n):
            b[P].hull([side(p) for p in (lips[k], lips[k + 1], pane_l[k] + Vector((0, 0, -0.02)), pane_l[k + 1] + Vector((0, 0, -0.02)))] + [side(p + Vector((0, 0, -0.05))) for p in (lips[k], lips[k + 1], pane_l[k], pane_l[k + 1])])
    return cutters


def hull_plates(frame):
    """Sheet 31, the hull's armour: roof, cheek and flank, each a free cage mirrored about the hull's middle. The
    roof's edge over the aperture is the brow. Walls are 0.05 to 0.07 m: at 0.09 the cheek's wall folded on itself
    beside the chine (16 inner faces). Returns the shells."""
    return [cage("Hull.Roof", "roof", None, frame, thickness=0.06, bevel=0.012), cage("Hull.Cheek", "cheek", None, frame, thickness=0.035, bevel=0.0),
            cage("Hull.Flank", "flank", None, frame, thickness=0.07, bevel=0.012)]


def tail(b):
    """Sheet 31, rear view: the hull's back. A tall spine box down the middle, from above the roof to under the
    belly (panels up its rear face), a louvred block each side of it, and a low sensor box on the roof's rear edge.
    Hull frame."""
    import hardpoint as H
    s = SS.HULL[0]
    y, zb, zc, zr = s["y"], s["belly"][1], s["chine"][1], s["ridge"]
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
    zb = SS.HULL[1]["belly"][1] + 0.25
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
    wz, top = SS.LAYOUT["waist"][2], SS.HULL[1]["belly"][1] + 0.3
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


def hanger(b, sx, drop):
    """Sheet 31, rear view: the shoulder's housing hanging from the pod's hood down to the gun's pin: two cheek
    plates either side of the pin's hub and a cross block. Frame: origin on the pin's end, z up, x lateral."""
    d, k = b["gunmetal"], b[P]
    for s in (-1, 1):
        d.hull([(s * 0.34 + e, dy, dz) for e in (-0.05, 0.05) for dy, dz in ((-0.4, drop), (0.4, drop), (-0.24, -0.22), (0.24, -0.22))])
    d.box(T((0, 0, drop - 0.08)), (0.9, 0.9, 0.18))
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
    """Sheet 31, side view and LEG ASSEMBLY: the short link from the knee back to the hock: a cross tube and a
    narrow cover plate along its upper side over the kit link's bars. Frame: the shin link's."""
    g, k = b["gunmetal"], b[P]
    g.cylinder(F((0, 0, L / 2), (1, 0, 0), (0, 0, 1)), 0.11, 0.6, 12)
    slab(k, [(-0.27, -0.2, 0.3), (0.27, -0.2, 0.3), (0.23, -0.2, L - 0.3), (-0.23, -0.2, L - 0.3)], 0.07, 0.03, out=(0, -1, 0))
    slab(k, [(0.27, -0.16, 0.36), (0.27, 0.16, 0.36), (0.27, 0.14, L - 0.5), (0.27, -0.14, L - 0.5)], 0.05, 0.03, out=(1, 0, 0))
    return b


def shank_beam(b, L=1.84):
    """Sheet 31, hero and side views: under the shank's plate, a dark ribbed beam down the cannon link's back and
    the heel lugs the hock's rams end on. Frame: the cannon link's."""
    g, m = b["gunmetal"], b["machine"]
    g.box(T((0, -0.12, L / 2)), (0.36, 0.3, L - 0.3))
    for j in range(4):
        m.box(T((0, -0.28, 0.4 + j * 0.32)), (0.4, 0.05, 0.08))
    for s in (-1, 1):
        g.hull([(s * 0.2 + e, -0.2, L - 0.5) for e in (-0.03, 0.03)] + [(s * 0.2 + e, -0.48, L - 0.3) for e in (-0.03, 0.03)] + [(s * 0.2 + e, -0.2, L - 0.12) for e in (-0.03, 0.03)])
    return b


def leg_dress(tag, leg, mirror):
    """One leg's armour and joints on its kit links: the thigh's leaf (ONE shell), the knee cap, the hock shield and
    the shank's plate as free cages; the hip's housing, bolted discs on the knee, hock and ankle pins, the shin
    link's cover, the shank's beam. `mirror`: the right leg."""
    D = SS.DIMS
    to = MIRX if mirror else None
    out = [cage(f"{tag}.Leaf", "thigh", leg["thigh"], to, thickness=0.09, bevel=0.014), cage(f"{tag}.KneeCap", "knee_cap", leg["thigh"], to, thickness=0.1, bevel=0.012),
           cage(f"{tag}.HockShield", "hock_shield", leg["shin"], to, thickness=0.08, bevel=0.012), cage(f"{tag}.Shank", "shank", leg["cannon"], to, thickness=0.08, bevel=0.012)]
    on_link(f"{tag}.HipHousing", leg["hip"], hip_housing, mirror)
    lateral = lambda z: F((0, 0, z), (1, 0, 0), (0, 0, 1))  # noqa: E731
    on_link(f"{tag}.KneePin", leg["thigh"], pivot, mirror, at=lateral(D["thigh"]), r=0.36, w=0.92)
    on_link(f"{tag}.HockPin", leg["shin"], pivot, mirror, at=lateral(D["shin"]), r=0.3, w=0.84)
    on_link(f"{tag}.AnklePin", leg["cannon"], pivot, mirror, at=lateral(D["cannon"]), r=0.26, w=0.78)
    on_link(f"{tag}.ShinLink", leg["shin"], shin_link, mirror, L=D["shin"])
    on_link(f"{tag}.ShankBeam", leg["cannon"], shank_beam, mirror, L=D["cannon"])
    return out


RAMS = []


def strut(name, a, b, bore, host):
    """A ram from a to b (world points) as the pose stands: barrel on a, rod to b, an eye on each end. Parented to
    `host` where it stands. Not a fitted mechanism: the seats are given, nothing checks its stroke or clearance."""
    a, b = Vector(a), Vector(b)
    u = (b - a).normalized()
    L = (b - a).length
    g, s = M.Geo(), M.Geo()
    at = F(a, u, (1, 0.02, 0.01))
    g.lathe(at, [(0, 0.5 * bore), (1.1 * bore, 0.5 * bore), (1.1 * bore, 0.58 * L), (1.25 * bore, 0.58 * L), (1.25 * bore, 0.64 * L), (0.6 * bore, 0.66 * L), (0, 0.66 * L)], 20)
    s.lathe(at, [(0, 0.6 * L), (0.5 * bore, 0.6 * L), (0.5 * bore, L - 0.6 * bore), (0, L - 0.6 * bore)], 14)
    for p in (a, b):
        g.cylinder(F(p, (1, 0, 0), u), 0.95 * bore, 1.6 * bore, 16)
    made = [g.to_object(f"{name}.barrel", "machine", None, 38.0), s.to_object(f"{name}.rod", "steel", None, 38.0)]
    inv = host.matrix_world.inverted()
    for o in made:
        world = o.matrix_world.copy()
        o.parent, o.matrix_parent_inverse = host, inv
        o.matrix_world = world
    RAMS.extend(made)
    return made


def rams(body):
    """Sheet 31, LEG ASSEMBLY ('articulated knee joint, hydraulic actuators') and the hero: the leg's rams drawn at
    the pose as it stands, last pose's removed: one behind the knee from the thigh's back to the shin link, a pair
    behind the shank from the hock's side to the cannon link's heel lugs (the hero shows them right of the near
    shank)."""
    for o in RAMS:
        bpy.data.objects.remove(o, do_unlink=True)
    RAMS.clear()
    M.update()
    D = SS.DIMS
    for side, leg in body["legs"].items():
        th, sh, cn = leg["thigh"].matrix_world, leg["shin"].matrix_world, leg["cannon"].matrix_world
        strut(f"Leg{side}.KneeRam", th @ Vector((0, -0.42, 0.55 * D["thigh"])), sh @ Vector((0, -0.3, 0.45 * D["shin"])), 0.075, leg["thigh"])
        for s in (-1, 1):
            strut(f"Leg{side}.HockRam{'ab'[s > 0]}", sh @ Vector((s * 0.2, -0.36, D["shin"] - 0.3)), cn @ Vector((s * 0.2, -0.46, D["cannon"] - 0.3)), 0.06, leg["shin"])
    M.update()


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
    cheek = []
    for sx in (-1, 1):
        out = (-sx, 0, 0)
        cheek += [line((sx * 3, 2.78, 6.05), (sx * 3, 2.74, 6.3), out),
                  ("gills", lambda s, sx=sx, out=out: S.vent_slots(s, S.along(s, ("line", (sx * 3, 2.34, 6.3), (sx * 3, 2.62, 6.22), out), count=3, turn=90), 0.14, 0.028)),
                  ("port", lambda s, sx=sx, out=out: S.access_port(s, s.at((sx * 3, 2.95, 6.14), out), 0.055)),
                  ("lip bolts", lambda s, sx=sx: S.bolt_row(s, S.along(s, "rim", spacing=0.2, offset=0.06, margin=0.1, near=(sx * 0.5, 2.9, 6.2)), r=0.014))]
    on("Hull.Cheek", cheek)
    flank = []
    for sx in (-1, 1):
        out = (-sx, 0, 0)
        flank += [("wall vents", lambda s, sx=sx, out=out: S.vent_slots(s, S.along(s, ("line", (sx * 3, 1.3, 7.05), (sx * 3, 2.0, 6.78), out), count=3), 0.2, 0.05)),
                  ("wall port", lambda s, sx=sx, out=out: S.sensor_window(s, s.at((sx * 3, 1.05, 7.12), out), (0.26, 0.09))),
                  line((sx * 3, 1.6, 6.2), (sx * 3, 1.56, 6.75), out),
                  ("shoulder bolts", lambda s, sx=sx: S.bolt_row(s, S.along(s, "crease", spacing=0.24, offset=-0.07, margin=0.1, near=(sx * 0.8, 1.7, 6.75)), r=0.015)),
                  ("number", lambda s, sx=sx, out=out: S.numeral(s, s.at((sx * 3, 1.85, 6.42), out), "A", 0.2, "marking"))]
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
