"""Articulated sensor arrays: a reinforced pylon, a trunk on a pin, rigid composite spars branching from the trunk's
node, and at each spar's tip a pan-and-tilt head carrying an armoured sensor housing. STAG's (images/37.webp, the
hero view and the SENSOR ARRAY DETAIL inset; the prompt: "two large structures rise from reinforced pylons on the
shoulders and branch outward into several rigid composite spars. Each branch carries a distinct optical, radar or
directional communications module in a compact armoured housing").

Who owns what. The joints are the kit's. An array is a tree of kit parts (kit mech: yoke, link, cross, wrist):
  trunk     a yoke seated loose on the pylon's top, its pin fore and aft, and a link on its clevis: the array's
            lean outboard (mechanism array_lean)
  spar      per housing a yoke seated loose on the trunk's node, its pin square to the plane of the spar and the
            housing's line of sight, and a link on its clevis: the spar's elevation (spar_elevation)
  head      a cross on the spar's clevis (housing_tilt, about the spar's pin) and a wrist on the cross's clevis
            (housing_pan, about the cross's second pin, which stands square to the line of sight): the housing on the
            wrist's face looks along the wrist's z
Every pin carries a kit joint record (limits about the built pose, a mechanism label), so brokkr_kitbash.joints
reports the array and brokkr_kitbash.roll aims a housing inside its limits. The dress is this module's: the pylon
is a Build on the host; sleeves, the node's hub, bands and cables are Builds on the kit part that carries them, so
they follow any pose.

  array(tag, host, side, root, trunk, housings, ...)   one array; returns an Array
  housing(b, kind, size, at)                           one housing's dress, by kind (KINDS)
  Array.points()                                       world centres of the housings' faces, the node and the root
  Array.report()                                       the kit's joints report of the array

KINDS: optical (a big stepped lens and two small), radar (a flat panel of elements), ir (two thermal lenses side by
side), comms (a dish and its feed horn, directional), lidar (a slot of five apertures under a turning cap). The
inset's legend names those five; each array carries one of each.
"""
import json
import math

import bpy
from mathutils import Matrix, Vector

import hardpoint as H
import legplan
import mechlib as M

F, T = M.frame_at, Matrix.Translation
KINDS = ("optical", "radar", "ir", "comms", "lidar")
UP = Vector((0, 0, 1))


def _glass(name, color, strength):
    if name not in M.MATS:
        M.material(name, (0.02, 0.015, 0.012), 0.0, 0.12, emission=(color, strength), coat=1.0)
    return name


def housing(b, kind, size, at, plate="khaki"):
    """SENSOR ARRAY DETAIL: a compact armoured housing, a chamfered box whose face (+y) is recessed behind a thick rim,
    a visor lip over it, side cheeks bolted on, a clamp under it; the face's fitting is the kind's. `at` is the
    housing's frame in the Build's (y its line of sight, z up), its origin the box's centre; size (w, h, d)."""
    w, h, d = size
    k, g, m = b[plate], b["gunmetal"], b["machine"]
    c = 0.12 * min(w, h)
    k.prism(at @ F((0, -d / 2, 0), (0, 1, 0), (0, 0, 1)), M.rect(w, h, c), d, chamfer=0.045)
    fy = d / 2
    rim, depth = 0.055, 0.07
    g.box(at @ T((0, fy - depth / 2 + 0.005, 0)), (w - 2 * rim, depth, h - 2 * rim))                     # the recess's floor
    k.prism(at @ F((0, fy - 0.01, h / 2 - 0.01), (0, 0.25, 1), (0, 1, 0)), M.rect(w + 0.04, 0.16, 0.02), 0.03, 0.012)  # the visor lip
    for s in (-1, 1):
        k.prism(at @ F((s * (w / 2 - 0.005), -0.02, 0.0), (s, 0, 0), (0, 0, 1)), M.rect(0.62 * d, 0.6 * h, 0.04), 0.03, 0.012)   # cheeks
        m.bolts(at @ F((s * (w / 2 + 0.025), -0.02, 0), (s, 0, 0), (0, 0, 1)), 0.16 * h, 4, 0.012, 0.01, math.pi / 4)
    face = lambda x, z: at @ F((x, fy - depth + 0.01, z), (0, 1, 0), (0, 0, 1))  # noqa: E731  a frame on the recess's floor, z out
    if kind == "optical":
        H.lens(b, face(-0.06 * w / 0.5, 0.0), 0.3 * min(w, h), steps=3, hood=0.02)
        H.lens(b, face(0.3 * w, 0.22 * h), 0.08 * min(w, h), steps=1)
        H.lens(b, face(0.3 * w, -0.2 * h), 0.06 * min(w, h), glass=_glass("glass_amber", (1.0, 0.45, 0.08), 1.5), steps=1)
    elif kind == "radar":
        nx, nz = 5, 4
        for i in range(nx):
            for j in range(nz):
                x = (i - (nx - 1) / 2) * (w - 2 * rim - 0.03) / nx
                z = (j - (nz - 1) / 2) * (h - 2 * rim - 0.03) / nz
                b["glass"].box(face(x, z) @ T((0, 0, 0.012)), (0.75 * (w - 2 * rim) / nx, 0.75 * (h - 2 * rim) / nz, 0.024))
    elif kind == "ir":
        for s in (-1, 1):
            H.lens(b, face(s * 0.22 * w, 0.02), 0.2 * min(w, h), glass=_glass("glass_ir", (0.9, 0.12, 0.05), 0.6), steps=2)
    elif kind == "comms":
        r = 0.36 * min(w, h)
        g.lathe(face(0, 0), [(r, 0.05), (0.8 * r, 0.02), (0.4 * r, 0.0), (0.0, 0.0)], 32)                  # the dish
        m.rod(face(0, 0).translation, (face(0, 0) @ T((0, 0, 0.16))).translation, 0.012, 8)              # its feed
        m.lathe(face(0, 0) @ T((0, 0, 0.14)), [(0.035, 0.0), (0.035, 0.04), (0.02, 0.05), (0.0, 0.05)], 12)
        H.lens(b, face(0.38 * w, 0.3 * h), 0.04, steps=1)
    elif kind == "lidar":
        g.box(face(0, -0.05 * h) @ T((0, 0, 0.012)), (w - 2 * rim - 0.04, 0.12 * h, 0.03))
        for i in range(5):
            H.lens(b, face((i - 2) * 0.16 * w, -0.05 * h), 0.04 * w, glass=_glass("glass_lidar", (0.25, 0.9, 0.4), 0.5), steps=1)
        H.lens(b, face(0.0, 0.27 * h), 0.1 * min(w, h), steps=1)
        m.lathe(at @ T((0, -0.05, h / 2)), [(0.12, 0.0), (0.12, 0.05), (0.09, 0.08), (0.0, 0.09)], 24)     # the turning cap on top
    else:
        raise ValueError(f"no housing kind {kind!r}: {KINDS}")
    # the clamp under it, down to the head's face (the Build's origin)
    g.box(at @ T((0, -d / 2 + 0.07, -h / 2 - 0.05)), (0.42 * w, 0.14, 0.1))
    g.box(at @ T((0, -0.05, -h / 2 - 0.015)), (0.6 * w, 0.55 * d, 0.03))
    return b


def _local(obj, frame):
    M.update()
    return obj.matrix_world.inverted() @ frame


class Array:
    def __init__(self, tag, side):
        self.tag, self.side, self.records, self.heads, self.parts, self.objects = tag, side, [], {}, [], []

    def record(self, obj, lo, hi, mechanism):
        self.records.append(legplan.record(obj, lo, hi, mechanism))

    def points(self):
        out = {f"{self.tag}.root": list(self.root), f"{self.tag}.node": list(M.sockets(self.trunk)["clevis"].translation)}
        for kind, (wrist, centre) in self.heads.items():
            out[f"{self.tag}.{kind}"] = list(wrist.matrix_world @ Vector(centre))
        return out

    def report(self):
        bpy.ops.brokkr_kitbash.joints(object_name=self.yoke.name)
        kit = json.loads(getattr(bpy.context.window_manager, "brokkr_mesh_polish_result"))
        return {"array": self.tag, "records": self.records, "kit": kit}


def pylon(name, root, top, side, base_r=0.34, top_r=0.2, plate="khaki"):
    """The reinforced pylon from the shoulder's crown to the trunk's yoke: a faceted, tapering column, two gussets
    fore and aft, a bolted foot ring and a collar under the yoke."""
    root, top = Vector(root), Vector(top)
    b = M.Build(name, None, F(root, top - root, (0, 1, 0)))
    L = (top - root).length
    k, g, m = b[plate], b["gunmetal"], b["machine"]
    ring = lambda r, z, n=8: [(r * math.cos(2 * math.pi * (i + 0.5) / n), r * math.sin(2 * math.pi * (i + 0.5) / n), z) for i in range(n)]   # noqa: E731
    k.hull(ring(base_r, 0.06) + ring(0.92 * base_r, 0.32 * L) + ring(top_r, 0.86 * L))
    for s in (-1, 1):
        k.hull([(-0.05, s * 0.4 * base_r, 0.0), (0.05, s * 0.4 * base_r, 0.0), (-0.05, s * 1.5 * base_r, 0.0), (0.05, s * 1.5 * base_r, 0.0),
                (-0.05, s * 0.5 * top_r, 0.7 * L), (0.05, s * 0.5 * top_r, 0.7 * L)])                                     # the gussets
    g.lathe(Matrix.Identity(4), [(0.0, -0.02), (1.25 * base_r, -0.02), (1.25 * base_r, 0.06), (0.0, 0.06)], 32)            # the foot ring
    m.bolts(T((0, 0, 0.06)), 1.12 * base_r, 12, 0.025, 0.02)
    g.lathe(T((0, 0, 0.84 * L)), [(0.0, 0.0), (1.15 * top_r, 0.0), (1.15 * top_r, 0.16 * L), (0.0, 0.16 * L)], 24)         # the collar
    return b.done(bevel=0.012)


def array(tag, host, side, root, trunk, housings, pylon_h=0.42, pin_r=0.045, spar_r=0.075, plate="khaki", limits=None):
    """One sensor array. `root`: the pylon's foot in the world; `trunk`: the trunk's node from the root, in the
    array's frame (x outboard: the world's x times `side`); `housings`: {kind: (centre from the root, size, look yaw
    outboard in degrees)}. `limits`: {mechanism: (below, above)} degrees about the built pose."""
    lim = {"array_lean": (20.0, 20.0), "spar_elevation": (25.0, 25.0), "housing_tilt": (35.0, 35.0), "housing_pan": (70.0, 70.0), **(limits or {})}
    A = Array(tag, side)
    s = side
    w = lambda p: Vector(root) + Vector((s * p[0], p[1], p[2]))   # noqa: E731
    A.root = Vector(root)
    top = w((0.0, 0.0, pylon_h))
    A.objects += pylon(f"{tag}.Pylon", root, top, s, plate=plate)
    # the trunk: a yoke on the pylon's top, its pin fore and aft, so the trunk leans outboard on it
    A.yoke = M.place("yoke", f"{tag}.TrunkYoke", mat="gunmetal", ring_r=0.12, drop=0.16, width=0.26, depth=0.26, pin_r=pin_r * 1.3)
    M.seat_loose(A.yoke, "base", host, _local(host, F(top, (0, 0, 1), (1, 0, 0))) if host else F(top, (0, 0, 1), (1, 0, 0)))
    start = M.sockets(A.yoke)["clevis"].translation
    node = w(trunk)
    A.trunk = M.place("link", f"{tag}.Trunk", mat="gunmetal", length=(node - start).length, width=0.2, depth=0.2, pin_r=pin_r * 1.3)
    M.attach(A.trunk, "tongue", A.yoke, "clevis")
    M.aim_roll(A.trunk, (0, 0, 1), node - start)
    roll = float(A.trunk["kit_roll"])
    A.record(A.trunk, roll - lim["array_lean"][0], roll + lim["array_lean"][1], "array_lean")
    L = (node - start).length
    tb = M.Build(f"{tag}.Trunk.dress", A.trunk, Matrix.Identity(4))
    tb["olive"].lathe(T((0, 0, 0.12)), [(0.0, 0.0), (0.15, 0.0), (0.15, 0.03), (0.13, 0.05), (0.13, L - 0.3), (0.16, L - 0.26), (0.16, L - 0.18), (0.0, L - 0.18)], 16)
    for z in (0.3, 0.5):
        tb["machine"].lathe(T((0, 0, z * L)), [(0.0, 0.0), (0.145, 0.0), (0.145, 0.05), (0.0, 0.05)], 16)
    hub = M.sockets(A.trunk)["clevis"]
    A.objects += tb.done()
    # the spars and their heads
    hb = M.Build(f"{tag}.Node", A.trunk, Matrix.Identity(4))
    hb["gunmetal"].hull([(x, y, L + z) for x in (-0.2, 0.2) for y in (-0.17, 0.17) for z in (-0.16, 0.12)] + [(0, 0, L + 0.24), (0, 0, L - 0.3)])
    A.objects += hb.done()
    cross_drop, wrist_drop = 0.1, 0.1
    for kind, (centre, size, yaw) in housings.items():
        wd, hh, dd = size
        look = Vector((s * math.sin(math.radians(yaw)), math.cos(math.radians(yaw)), 0.0))
        hc = w(centre)
        tip = hc - look * (cross_drop + wrist_drop + dd / 2) - UP * (hh / 2 + 0.06)
        d = (tip - node).normalized()
        pin = d.cross(look)
        if pin.length < 1e-3:
            pin = d.cross(Vector((1, 0, 0)))
        pin.normalize()
        base = node + d * 0.16
        frame = F(base, d, d.cross(pin))
        yk = M.place("yoke", f"{tag}.{kind}.Yoke", mat="gunmetal", ring_r=0.07, drop=0.15, width=0.16, depth=0.16, pin_r=pin_r)
        M.seat_loose(yk, "base", A.trunk, _local(A.trunk, frame))
        st = M.sockets(yk)["clevis"].translation
        spar = M.place("link", f"{tag}.{kind}.Spar", mat="gunmetal", length=(tip - st).length, width=0.11, depth=0.11, pin_r=pin_r)
        M.attach(spar, "tongue", yk, "clevis")
        M.aim_roll(spar, (0, 0, 1), tip - st)
        r = float(spar["kit_roll"])
        A.record(spar, r - lim["spar_elevation"][0], r + lim["spar_elevation"][1], "spar_elevation")
        cr = M.place("cross", f"{tag}.{kind}.Tilt", mat="machine", drop=cross_drop, width=0.12, pin_r=pin_r)
        M.attach(cr, "tongue", spar, "clevis")
        M.aim_roll(cr, (0, 0, 1), look)
        r = float(cr["kit_roll"])
        A.record(cr, r - lim["housing_tilt"][0], r + lim["housing_tilt"][1], "housing_tilt")
        wr = M.place("wrist", f"{tag}.{kind}.Pan", mat="machine", ring_r=0.08, drop=wrist_drop, width=0.12, pin_r=pin_r)
        M.attach(wr, "tongue", cr, "clevis")
        M.aim_roll(wr, (0, 0, 1), look)
        r = float(wr["kit_roll"])
        A.record(wr, r - lim["housing_pan"][0], r + lim["housing_pan"][1], "housing_pan")
        A.parts += [yk, spar, cr, wr]
        # the spar's composite sleeve, its bands and a cable along it
        Ls = (tip - st).length
        sb = M.Build(f"{tag}.{kind}.Spar.dress", spar, Matrix.Identity(4))
        sb["olive"].lathe(T((0, 0, 0.06)), [(0.0, 0.0), (spar_r * 1.15, 0.0), (spar_r * 1.15, 0.05), (spar_r, 0.08), (spar_r, Ls - 0.2), (spar_r * 0.85, Ls - 0.14), (0.0, Ls - 0.14)], 14)
        for z in (0.32, 0.62):
            sb["machine"].lathe(T((0, 0, z * Ls)), [(0.0, 0.0), (spar_r * 1.22, 0.0), (spar_r * 1.22, 0.06), (0.0, 0.06)], 14)
        sb["rubber"].sweep([(0.0, spar_r + 0.02, 0.12), (0.0, spar_r + 0.035, 0.5 * Ls), (0.0, spar_r + 0.02, Ls - 0.12)], [(0.012 * math.cos(a), 0.012 * math.sin(a)) for a in (0, 2.1, 4.2)], (1, 0, 0))
        A.objects += sb.done()
        # the housing on the pan wrist's face: its line of sight the wrist's z, its up as near the world's as that allows
        M.update()
        R = wr.matrix_world.to_3x3().inverted()
        fwd = (R @ look).normalized()
        upl = R @ UP
        upl = (upl - fwd * upl.dot(fwd)).normalized()
        centre_local = Vector((0, 0, wrist_drop + dd / 2)) + upl * (hh / 2 + 0.06) - fwd * 0.0
        at = Matrix((fwd.cross(upl), fwd, upl)).transposed().to_4x4()
        at.translation = centre_local
        hbld = M.Build(f"{tag}.{kind}.Housing", wr, Matrix.Identity(4))
        housing(hbld, kind, size, at, plate=plate)
        A.objects += hbld.done(bevel=0.008)
        A.heads[kind] = (wr, list(centre_local + fwd * (dd / 2)))
    return A
