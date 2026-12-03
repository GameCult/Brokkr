"""Articulated sensor arrays as an antler's branching tree: a reinforced pylon, a short thick trunk on a pin, and
long, thin, tapering composite spars branching from the trunk's node and from each other, each terminal spar
carrying a small armoured housing on a tilt head above its tip. STAG's (images/37.webp, the hero view and the SENSOR
ARRAY DETAIL inset; the prompt: "two large structures rise from reinforced pylons on the shoulders and branch outward
into several rigid composite spars. Each branch carries a distinct optical, radar or directional communications
module in a compact armoured housing. They must read as precision-engineered sensor arrays").

Pass 2, rebuilt: pass 1's spars were 0.2 to 0.6 m, each eaten by a forward pan head, and the arrays read as clusters
of boxes. Here the tree is a hierarchy (trunk, beam and stem off the node, tines off the beam and the stem), the
spars run 0.4 to 1.2 m and taper, and the heads stand the housings above the tips, as the inset draws them.

Who owns what. The joints are the kit's (kit mech: yoke, link, cross, wrist):
  trunk     a yoke seated on the pylon's top, its pin fore and aft, and a link on its clevis: the array's lean
            outboard (mechanism array_lean)
  branch    a yoke seated loose on its parent link where it leaves it, its pin square to the plane of the branch
            and its parent, and a link on its clevis: the branch's swing in that plane (branch_swing)
  head      a cross on a terminal spar's clevis aimed along the spar's rise (housing_tilt, about the spar's pin) and a
            wrist on the cross's clevis (housing_cant, about the cross's second pin): the housing sits upright on the
            wrist's flange, so the spar runs on into the housing's underside as the inset draws it.
            Pan about the vertical is a kit gap (aetheria-release:follow_up:kit-vertical-pivot-part).
Every pin carries a kit joint record. The dress is this module's, on the kit part that carries it, so it follows
any pose: the pylon, the spars' tapered faceted composite sleeves, collars and bands, the node's hub, a cable along
each spar, the housings.

  array(tag, host, side, root, node, branches, housings, ...)   one array; returns an Array
  housing(b, kind, size, at)                                     one housing's dress, by kind (KINDS)
  spar_sleeve(b, length, r0, r1, ...)                            a tapered faceted composite sleeve on a link

KINDS, each its own silhouette as well as its own face, all small against the spars:
  optical   a deep box under a long shade hood, a big stepped lens and two small ones
  radar     a thin flat panel of elements on a spine, edge on it is a blade
  lidar     a drum with a band of five apertures round it and a domed cap
  ir        a box with two thermal lenses side by side and a cooling fin stack on top
  comms     a directional dish in an armoured ring, its feed on three struts
"""
import json
import math

import bpy
from mathutils import Matrix, Vector

import hardpoint as H
import legplan
import mechlib as M

F, T = M.frame_at, Matrix.Translation
KINDS = ("optical", "radar", "lidar", "ir", "comms")
UP = Vector((0, 0, 1))


def _glass(name, color, strength):
    if name not in M.MATS:
        M.material(name, (0.02, 0.015, 0.012), 0.0, 0.12, emission=(color, strength), coat=1.0)
    return name


def housing(b, kind, size, at, plate="khaki"):
    """SENSOR ARRAY DETAIL: one compact armoured housing on its clamp. `at`: the housing's frame in the Build's (y its
    line of sight, z up), its origin the housing's centre; size (w, h, d). The clamp hangs under it to z = -h/2 - 0.03,
    where the head's flange is."""
    w, h, d = size
    k, g, m = b[plate], b["gunmetal"], b["machine"]
    face = lambda x, z, y=None: at @ F((x, d / 2 if y is None else y, z), (0, 1, 0), (0, 0, 1))  # noqa: E731  a frame on the face, z out
    if kind == "optical":
        k.prism(at @ F((0, -d / 2, 0), (0, 1, 0), (0, 0, 1)), M.rect(w, h, 0.1 * min(w, h)), d, chamfer=0.025)
        for s in (-1, 1):                                                                                       # the hood's cheeks and roof
            k.prism(at @ F((s * (w / 2 - 0.012), d / 2 + 0.06, 0.02), (s, 0, 0), (0, 0, 1)), M.rect(0.14, h - 0.02, 0.03), 0.024, 0.008)
        k.prism(at @ F((0, d / 2 + 0.07, h / 2 - 0.01), (0, 0.15, 1), (0, 1, 0)), M.rect(w + 0.02, 0.17, 0.02), 0.024, 0.008)
        g.box(at @ T((0, d / 2 - 0.02, 0)), (w - 0.05, 0.04, h - 0.05))
        H.lens(b, face(-0.05 * w / 0.3, -0.01, d / 2), 0.075, steps=3, hood=0.02)
        H.lens(b, face(0.09, 0.05, d / 2), 0.022, steps=1)
        H.lens(b, face(0.09, -0.05, d / 2), 0.018, glass=_glass("glass_amber", (1.0, 0.45, 0.08), 1.2), steps=1)
    elif kind == "radar":
        k.prism(at @ F((0, -d / 2, 0), (0, 1, 0), (0, 0, 1)), M.rect(w, h, 0.03), d, chamfer=0.015)
        nx, nz = 6, 4
        for i in range(nx):
            for j in range(nz):
                x = (i - (nx - 1) / 2) * (w - 0.06) / nx
                z = (j - (nz - 1) / 2) * (h - 0.06) / nz
                b["glass"].box(face(x, z) @ T((0, 0, 0.006)), (0.8 * (w - 0.06) / nx, 0.8 * (h - 0.06) / nz, 0.012))
        g.box(at @ T((0, -d / 2 - 0.05, 0)), (0.3 * w, 0.1, 0.8 * h))                                         # the spine behind
        m.bolts(at @ F((0, -d / 2 - 0.1, 0), (0, -1, 0), (0, 0, 1)), 0.05, 4, 0.012, 0.01, math.pi / 4)
    elif kind == "lidar":
        r = w / 2
        g.lathe(at @ T((0, 0, -h / 2)), [(0.0, 0.0), (0.9 * r, 0.0), (r, 0.03), (r, 0.12 * h)], 24)           # the base ring
        k.lathe(at @ T((0, 0, -h / 2)), [(0.0, 0.12 * h), (0.94 * r, 0.12 * h), (0.94 * r, 0.62 * h), (0.0, 0.62 * h)], 24)
        b["glass"].lathe(at @ T((0, 0, -h / 2)), [(0.0, 0.6 * h), (0.86 * r, 0.6 * h), (0.86 * r, 0.8 * h), (0.0, 0.8 * h)], 24)   # the scan band
        k.lathe(at @ T((0, 0, -h / 2)), [(0.0, 0.78 * h), (0.96 * r, 0.78 * h), (0.9 * r, 0.9 * h), (0.5 * r, h), (0.0, h)], 24)   # the cap
        for i in range(5):
            a = math.radians(-50 + 25 * i)
            fr = at @ F((0.87 * r * math.sin(a), 0.87 * r * math.cos(a), 0.2 * h), (math.sin(a), math.cos(a), 0), (0, 0, 1))
            H.lens(b, fr, 0.016, glass=_glass("glass_lidar", (0.25, 0.9, 0.4), 0.5), steps=1)
    elif kind == "ir":
        k.prism(at @ F((0, -d / 2, 0), (0, 1, 0), (0, 0, 1)), M.rect(w, h, 0.1 * min(w, h)), d, chamfer=0.02)
        g.box(at @ T((0, d / 2 - 0.015, 0)), (w - 0.04, 0.03, h - 0.05))
        for s in (-1, 1):
            H.lens(b, face(s * 0.25 * w, 0.0, d / 2), 0.045, glass=_glass("glass_ir", (0.9, 0.12, 0.05), 0.6), steps=2)
        for j in range(5):                                                                                       # the fin stack
            g.box(at @ T(((j - 2) * 0.045, -0.03, h / 2 + 0.035)), (0.018, 0.7 * d, 0.07))
    elif kind == "comms":
        r = min(w, h) / 2
        g.box(at @ T((0, -d / 2 + 0.03, 0)), (0.55 * w, 0.08, 0.55 * h))                                    # the drive box behind
        k.lathe(at @ F((0, -d / 2 + 0.06, 0), (0, 1, 0)), [(0.0, 0.0), (0.5 * r, 0.0), (r, 0.05), (r, d - 0.03), (0.92 * r, d - 0.03), (0.92 * r, 0.08)], 28)   # the armoured ring
        g.lathe(at @ F((0, -d / 2 + 0.06, 0), (0, 1, 0)), [(0.0, 0.1), (0.5 * r, 0.085), (0.9 * r, 0.06)], 28)                                              # the dish
        feed = at @ T((0, d / 2 + 0.06, 0))
        for i in range(3):
            a = 2 * math.pi * i / 3
            m.rod((at @ Vector((0.8 * r * math.cos(a), d / 2 - 0.03, 0.8 * r * math.sin(a)))), feed.translation, 0.006, 6)
        m.lathe(feed @ F((0, 0, 0), (0, 1, 0)), [(0.0, -0.03), (0.025, -0.03), (0.03, 0.02), (0.0, 0.02)], 12)
    else:
        raise ValueError(f"no housing kind {kind!r}: {KINDS}")
    # the clamp: a saddle under the housing's back half and a strap ring down to the head's flange
    g.box(at @ T((0, -0.25 * d, -h / 2 - 0.012)), (0.5 * w, 0.4 * d + 0.04, 0.024))
    g.lathe(at @ T((0, -0.1 * d, -h / 2 - 0.035)), [(0.0, 0.0), (0.05, 0.0), (0.05, 0.03), (0.0, 0.03)], 16)
    return b


def spar_sleeve(b, length, r0, r1, start=0.02, sides=8, mat="olive", bands=(0.3, 0.62), cable=True):
    """A rigid composite spar's sleeve along a link's z, from `start` to `length`: faceted (`sides`), tapering from
    r0 to r1, a stepped collar at the root, machined bands, a turned-down ferrule at the tip, a cable along it."""
    L = length
    b[mat].lathe(T((0, 0, start)), [(0.0, 0.0), (r0 * 1.25, 0.0), (r0 * 1.25, 0.05), (r0, 0.08), (r1, L - start - 0.07), (r1 * 0.8, L - start - 0.03), (0.0, L - start - 0.03)], sides)
    for z in bands:
        rr = r0 + (r1 - r0) * z
        b["machine"].lathe(T((0, 0, start + z * (L - start))), [(0.0, 0.0), (rr * 1.18, 0.0), (rr * 1.18, 0.035), (0.0, 0.035)], sides)
    if cable:
        b["rubber"].sweep([(0.0, r0 + 0.02, start + 0.1), (0.0, 0.5 * (r0 + r1) + 0.032, 0.5 * L), (0.0, r1 + 0.02, L - 0.1)], [(0.009 * math.cos(a), 0.009 * math.sin(a)) for a in (0, 2.1, 4.2)], (1, 0, 0))
    return b


def _local(obj, frame):
    M.update()
    return obj.matrix_world.inverted() @ frame


class Array:
    def __init__(self, tag, side):
        self.tag, self.side, self.records, self.heads, self.links, self.objects, self.spars = tag, side, [], {}, {}, [], {}

    def record(self, obj, lo, hi, mechanism):
        self.records.append(legplan.record(obj, lo, hi, mechanism))

    def points(self):
        out = {f"{self.tag}.root": list(self.root), f"{self.tag}.node": list(M.sockets(self.links["trunk"])["clevis"].translation)}
        for kind, (obj, centre) in self.heads.items():
            out[f"{self.tag}.{kind}"] = list(obj.matrix_world @ Vector(centre))
        for name, link in self.links.items():
            out[f"{self.tag}.{name}.tip"] = list(M.sockets(link)["clevis"].translation)
        return out

    def report(self):
        bpy.ops.brokkr_kitbash.joints(object_name=self.yoke.name)
        kit = json.loads(getattr(bpy.context.window_manager, "brokkr_mesh_polish_result"))
        return {"array": self.tag, "records": self.records, "kit": kit, "spars": self.spars}


def pylon(name, root, top, side, base_r=0.3, top_r=0.17, plate="khaki"):
    """The reinforced pylon from the shoulder's crown to the trunk's yoke: a faceted, tapering column, two gussets
    fore and aft, a bolted foot ring and a collar under the yoke."""
    root, top = Vector(root), Vector(top)
    b = M.Build(name, None, F(root, top - root, (0, 1, 0)))
    L = (top - root).length
    k, g, m = b[plate], b["gunmetal"], b["machine"]
    ring = lambda r, z, n=8: [(r * math.cos(2 * math.pi * (i + 0.5) / n), r * math.sin(2 * math.pi * (i + 0.5) / n), z) for i in range(n)]   # noqa: E731
    k.hull(ring(base_r, 0.0) + ring(0.92 * base_r, 0.35 * L) + ring(top_r, 0.86 * L))
    for s in (-1, 1):
        k.hull([(-0.04, s * 0.4 * base_r, 0.0), (0.04, s * 0.4 * base_r, 0.0), (-0.04, s * 1.45 * base_r, 0.0), (0.04, s * 1.45 * base_r, 0.0),
                (-0.04, s * 0.5 * top_r, 0.75 * L), (0.04, s * 0.5 * top_r, 0.75 * L)])                                   # the gussets
    g.lathe(T((0, 0, -0.04)), [(0.0, 0.0), (1.2 * base_r, 0.0), (1.2 * base_r, 0.06), (0.0, 0.06)], 32)                    # the foot ring
    m.bolts(T((0, 0, 0.02)), 1.1 * base_r, 12, 0.022, 0.02)
    g.lathe(T((0, 0, 0.84 * L)), [(0.0, 0.0), (1.15 * top_r, 0.0), (1.15 * top_r, 0.16 * L), (0.0, 0.16 * L)], 24)         # the collar
    return b.done(bevel=0.01)


def _branch(A, name, parent, frac, far, r, pin_r, limits, plane_hint):
    """One branch: a yoke seated on `parent` at `frac` along it, a link from its clevis to `far` (world), the sleeve."""
    M.update()
    ps = M.sockets(parent)
    a, b = ps["tongue"].translation, ps["clevis"].translation
    base = a.lerp(b, frac)
    pdir = (b - a).normalized()
    d = (far - base).normalized()
    pin = d.cross(pdir)
    if pin.length < 0.15:                                   # nearly along its parent: swing it in the plane the hint names
        pin = d.cross(plane_hint)
    pin.normalize()
    frame = F(base, d, d.cross(pin))
    yk = M.place("yoke", f"{A.tag}.{name}.Yoke", mat="gunmetal", ring_r=max(0.05, 1.05 * r[0]), drop=0.15, width=max(0.08, 1.6 * r[0]), depth=max(0.08, 1.6 * r[0]), pin_r=pin_r)
    M.seat_loose(yk, "base", parent, _local(parent, frame))
    st = M.sockets(yk)["clevis"].translation
    L = (far - st).length
    link = M.place("link", f"{A.tag}.{name}.Spar", mat="gunmetal", length=L, width=max(0.04, 1.2 * r[1]), depth=max(0.03, 1.2 * r[1]), pin_r=pin_r)
    M.attach(link, "tongue", yk, "clevis")
    M.aim_roll(link, (0, 0, 1), far - st)
    roll = float(link["kit_roll"])
    A.record(link, roll - limits[0], roll + limits[1], "branch_swing")
    sb = M.Build(f"{A.tag}.{name}.Spar.dress", link, Matrix.Identity(4))
    spar_sleeve(sb, L, r[0], r[1], bands=(0.5,), cable=False)
    A.objects += sb.done()
    A.links[name] = link
    A.spars[name] = {"length": round(L + 0.15, 3), "r": list(r), "parent": parent.name, "at": frac}
    return link


def array(tag, host, side, root, node, branches, housings, pylon_h=0.2, trunk_r=(0.15, 0.11), head=0.2, pin_r=0.04, plate="khaki", limits=None):
    """One sensor array. `root`: the pylon's foot in the world; `node`: the trunk's top from the root, in the array's
    frame (x outboard: the world's x times `side`); `branches`: {name: (parent, frac, far, (r0, r1))}, parents named
    before their children, `far` a housing's kind (the branch ends at that housing's tip) or a point in the array's
    frame; `housings`: {kind: (centre, size, look yaw outboard in degrees)}. `limits`: {mechanism: (below, above)}."""
    lim = {"array_lean": (15.0, 15.0), "branch_swing": (20.0, 20.0), "housing_tilt": (35.0, 35.0), "housing_cant": (25.0, 25.0), **(limits or {})}
    A = Array(tag, side)
    s = side
    w = lambda p: Vector(root) + Vector((s * p[0], p[1], p[2]))   # noqa: E731
    A.root = Vector(root)
    top = w((0.0, 0.0, pylon_h))
    A.objects += pylon(f"{tag}.Pylon", root, top, s, plate=plate)
    A.yoke = M.place("yoke", f"{tag}.TrunkYoke", mat="gunmetal", ring_r=0.13, drop=0.15, width=0.24, depth=0.24, pin_r=pin_r * 1.4)
    M.seat_loose(A.yoke, "base", host, _local(host, F(top, (0, 0, 1), (1, 0, 0))) if host else F(top, (0, 0, 1), (1, 0, 0)))
    start = M.sockets(A.yoke)["clevis"].translation
    nd = w(node)
    trunk = M.place("link", f"{tag}.Trunk", mat="gunmetal", length=(nd - start).length, width=0.18, depth=0.18, pin_r=pin_r * 1.4)
    M.attach(trunk, "tongue", A.yoke, "clevis")
    M.aim_roll(trunk, (0, 0, 1), nd - start)
    roll = float(trunk["kit_roll"])
    A.record(trunk, roll - lim["array_lean"][0], roll + lim["array_lean"][1], "array_lean")
    A.links["trunk"] = trunk
    L = (nd - start).length
    tb = M.Build(f"{tag}.Trunk.dress", trunk, Matrix.Identity(4))
    spar_sleeve(tb, L + 0.05, trunk_r[0], trunk_r[1], start=0.04, sides=8, bands=(0.45,), cable=False)
    tb["gunmetal"].hull([(x, y, L + z) for x in (-0.15, 0.15) for y in (-0.14, 0.14) for z in (-0.12, 0.1)] + [(0, 0, L + 0.17), (0, 0, L - 0.22)])   # the node's hub
    A.objects += tb.done()
    outb = Vector((s, 0, 0))
    for name, (parent, frac, far, r) in branches.items():
        kind = far if isinstance(far, str) else None
        rise = None
        if kind:
            (cx, cy, cz), (wd, hh, dd), _ = housings[kind]
            out = Vector((cx, cy, cz)) - Vector(node)
            rise = (out.normalized() + UP).normalized()           # the head continues the spar's rise, half way to vertical
            far = tuple(Vector((cx, cy, cz)) - rise * (head + hh / 2 + 0.03))
            rise = Vector((s * rise.x, rise.y, rise.z))
        _branch(A, name, A.links[parent], frac, w(far), r, pin_r, lim["branch_swing"], outb)
        if kind:
            _head(A, kind, A.links[name], housings[kind], lim, pin_r, plate, rise)
    return A


def _head(A, kind, spar, spec, lim, pin_r, plate, rise=UP):
    """The tilt head on a terminal spar's clevis, aimed along `rise` (the spar's rise, half way to vertical), and
    the housing upright on the wrist's flange, its centre on along the rise."""
    s = A.side
    centre, size, yaw = spec
    wd, hh, dd = size
    look = Vector((s * math.sin(math.radians(yaw)), math.cos(math.radians(yaw)), 0.0))
    cr = M.place("cross", f"{A.tag}.{kind}.Tilt", mat="machine", drop=0.1, width=0.09, pin_r=pin_r)
    M.attach(cr, "tongue", spar, "clevis")
    M.aim_roll(cr, (0, 0, 1), rise)
    r = float(cr["kit_roll"])
    A.record(cr, r - lim["housing_tilt"][0], r + lim["housing_tilt"][1], "housing_tilt")
    wr = M.place("wrist", f"{A.tag}.{kind}.Cant", mat="machine", ring_r=0.06, drop=0.1, width=0.09, pin_r=pin_r)
    M.attach(wr, "tongue", cr, "clevis")
    M.aim_roll(wr, (0, 0, 1), rise)
    r = float(wr["kit_roll"])
    A.record(wr, r - lim["housing_cant"][0], r + lim["housing_cant"][1], "housing_cant")
    M.update()
    face = M.sockets(wr)["face"].translation
    world = F(face + rise * (hh / 2 + 0.03), look, UP)
    at = Matrix((look.cross(UP).normalized(), look, UP)).transposed().to_4x4()
    at.translation = world.translation
    local = wr.matrix_world.inverted() @ at
    hb = M.Build(f"{A.tag}.{kind}.Housing", wr, Matrix.Identity(4))
    housing(hb, kind, size, local, plate=plate)
    A.objects += hb.done(bevel=0.006)
    A.heads[kind] = (wr, list((local @ Vector((0, dd / 2, 0)))))
