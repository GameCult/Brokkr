"""Articulated feet for the mech builds, one per concept sheet (23 to 31 and 34): toes of one to three segments, each
on its own hinge, splay hinges where the toes fan, heel spurs and rear toes, toe rams, stepped armour over the
segments. Ruling aetheria-release:ruling:mech-toes-articulated.

Who owns what. The joints are the kit's: a foot is a tree of kit parts (kit mech: foot_core, toe_knuckle, link, toe)
seated on pivot sockets, and every hinge carries a kit joint record (brokkr_kitbash.joint: limits, a mechanism label
toe_pitch or toe_splay), so brokkr_kitbash.joints reports the foot and a walk drives it with brokkr_kitbash.roll.
The rams are ram core's (brokkr_kitbash/ram.py): seats come from ram.search over a grid on the two parts' backs,
its clearance gate reading the dress through ram.Signed, and the mechanism record it writes is kept on the driven part as the JSON property feet_ram, in the driving part's frame.
The armour, housings, hinge barrels and soles are this module's: jointlib.Link geometry authored in the frame of the
kit part that carries it and parented to it, so it follows any pose. Rams are drawn at the pose (Foot.draw_rams).

A foot is a drop-in for the kit's foot, talon and trident: its root is a foot_core, which takes (width, length, drop,
pin_r), stands on the ankle pin by `tongue` (or `tongue_roll` under a cross ankle) and carries their instep and heel
sockets. mechlib.leg and humanoid seat a foot with attach(foot, "tongue", shin, "clevis"); every function here takes
the shin and that socket and does the same (shin None: the caller seats Foot.core, as under a cross ankle).
feet_dropin.py checks both against the kit's talon.

    Foot(name, dims, toes, shin, socket)   the kit tree at rest: flat on the ground, toes fanned as the concept plants them
    T(at, yaw, segs, ...)                  one toe: where its splay pin stands on the core, its heading, its segments
    Foot.armour / housing / mass / pbox / drums    dress, in the part's frame (the core's in plan coordinates)
    Foot.ram(i, j, bore)                   a ram across a pitch joint, seated at done() clear of all the dress
    Foot.level(pitch)                      the ankle: the core nose down by pitch degrees
    Foot.drive(roll, strike, splay, curl)  the walk's four inputs, written to the kit joints inside their limits
    Foot.done()                            objects made, rams drawn; Foot.report() is the kit's joints report and the rams
    FEET                                   the concept feet, registered by @concept with their crop and view

Conventions: a pitch joint's roll is positive lifting the toe. A toe's authored yaw is its heading when planted
(degrees from the foot's front toward the core's +x); `splay` is how far it closes inward from there. Plan
coordinates are (x, y, height above the ground) in the core's frame.
"""
import json
import math

import bpy
import numpy as np
from mathutils import Matrix, Vector

import jointlib as J
import mechlib as M
from jointlib import X, Y, Z

TOES = "abcdef"
FEET = {}
_RAM = None


def ramcore():
    """brokkr_kitbash/ram.py of the add-on tree mechlib.setup() enabled."""
    global _RAM
    if _RAM is None:
        from brokkr_kitbash import ram
        _RAM = ram
    return _RAM


def concept(sheet, number, crop, view=(40.0, 14.0), variant=None, dims=None):
    """Register a concept foot: the sheet's name and number, its crop of the sheet (pixels), the catalog view
    (azimuth, elevation), a parameter variant for the catalog and its default (width, length, drop, pin_r)."""
    def wrap(fn):
        FEET[fn.__name__] = {"fn": fn, "sheet": sheet, "number": number, "crop": crop, "view": view, "variant": variant or {}, "dims": dims}
        return fn
    return wrap


def T(at, yaw=0.0, segs=(), role="front", splay=0.0, lim=None, fall=None, reach=None, pad=None):
    """One toe. at: its splay pin on the core (x, y); yaw: its heading planted; segs: (length, width, depth) per
    segment, root first; role: front or rear; splay: degrees it closes inward on a splay hinge (0: a fixed seat);
    lim: (lo, hi) degrees about rest per pitch joint; fall: the share of the drop to the ground each segment but
    the last takes (the last lies flat)."""
    return {"at": at, "yaw": yaw, "dims": [tuple(s) for s in segs], "role": role, "splay": splay, "lim": lim, "fall": fall, "reach": reach, "pad": pad}


class Dress(J.Link):
    """Geometry in one kit part's own frame, parented to it."""

    def __init__(self, foot, part):
        super().__init__(foot, part.name)
        self.part = part

    def make(self, bevel):
        made = []
        for (mat, tag), geo in self.geos.items():
            if not len(geo.bm.verts):
                continue
            armour = mat in J.ARMOR
            obj = geo.to_object(f"{self.part.name}.{mat}.{tag}", mat, self.part, 12.0 if armour else 38.0)
            obj["tag"], obj["mat"] = tag, mat
            if armour:          # faceted: a bevel's faces would be shaded round across a smooth hull
                obj.data.polygons.foreach_set("use_smooth", [False] * len(obj.data.polygons))
            if armour and bevel:
                mod = obj.modifiers.new("Bevel", "BEVEL")
                mod.width, mod.segments, mod.limit_method, mod.angle_limit = bevel, 1, "ANGLE", math.radians(18)
            made.append(obj)
        self.geos = {}
        return made


class _Fit:
    """A ram core Fit as jointlib._draw_ram reads one."""

    def __init__(self, fit):
        self.fit, self.ram, self.axis, self.barrel = fit, fit.ram, tuple(fit.m.axis), fit.barrel

    def at(self, degrees):
        ram = ramcore()
        p = ram.pose(self.fit.m, degrees)
        return {"base": p.base[0], "eye": p.eye[0], "dir": p.u[0], "length": float(p.L[0]), "extension": float(ram.extension(self.fit.m, self.ram, degrees)[0])}


class Foot:
    def __init__(self, name, dims, toes, shin=None, socket="clevis", toe_pin=None, toe_h=None, plate="olive", plate2="olive_light", pad=None):
        self.name, self.dims = name, dims
        self.w, self.l, self.d, self.pin = dims
        self.tp = tp = toe_pin or 0.42 * self.pin
        self.pad = pad if pad is not None else 0.04 * self.d
        self.plate, self.plate2 = plate, plate2
        self.dress, self.joints, self.drives, self.rams, self.notes, self.asked = {}, {}, [], [], [], []
        self.objects, self.ram_objects, self.clashes = [], [], []
        if len(toes) > len(TOES):
            raise ValueError(f"{name}: a foot_core carries {len(TOES)} toes, got {len(toes)}")
        if toe_h is None:       # a one-segment front toe lies flat: the pins stand just above the ground
            first = next((t for t in toes if t["role"] == "front"), toes[0])
            toe_h = 1.0 - (first["dims"][-1][2] / 2 + self.pad + 1.6 * tp) / self.d if len(first["dims"]) == 1 else 0.5
        self.toe_h = toe_h = max(0.15, min(0.95, toe_h))
        pins = {f"t{TOES[i]}{c}": t["at"][j] for i, t in enumerate(toes) for j, c in enumerate("xy")}
        self.core = M.place("foot_core", name, mat="gunmetal", width=self.w, length=self.l, drop=self.d, pin_r=self.pin, toe_pin_r=tp, toe_h=toe_h, **pins)
        if shin is not None:
            M.attach(self.core, "tongue", shin, socket, 0.0)
        self.hk = self.d * (1.0 - toe_h) - 1.6 * tp      # the first pitch pins' height above the ground
        self.toes = [self._toe(i, dict(t)) for i, t in enumerate(toes)]

    # -- the kit tree -----------------------------------------------------------------------------------------

    def _joint(self, name, obj, kind, rest, lo, hi):
        bpy.ops.brokkr_kitbash.joint(object_name=obj.name, record=json.dumps({"limits": [lo, hi], "mechanism": f"toe_{kind}"}))
        self.joints[name] = {"obj": obj, "kind": kind, "rest": rest, "lo": lo, "hi": hi}

    def _toe(self, i, t):
        tp, key, dims = self.tp, TOES[i], t["dims"]
        n, pad = len(dims), t["pad"] if t["pad"] is not None else self.pad
        t["pad"], t["i"] = pad, i
        t["reach"] = reach = t["reach"] or 2.6 * tp
        x, yaw = t["at"][0], t["yaw"]
        side = 1 if x > 1e-6 else -1 if x < -1e-6 else 0
        t["out"] = out = side if abs((yaw + 180.0) % 360.0 - 180.0) < 90.0 else -side
        kn = M.place("toe_knuckle", f"{self.name}.Toe{i}.Knuckle", mat="gunmetal", pin_r=tp, reach=reach, width=dims[0][1])
        if t["splay"] and out:
            M.attach(kn, "splay", self.core, f"toe_{key}", -yaw)
            closed = -(yaw - out * t["splay"])
            self._joint(f"toe{i}.splay", kn, "splay", -yaw, min(-yaw, closed), max(-yaw, closed))
        else:
            t["splay"] = 0.0
            M.attach(kn, "seat", self.core, f"seat_{key}", -yaw)
        t["knuckle"] = kn
        last = dims[-1]
        if n == 1:              # one segment: it slopes until its tip's sole meets the ground
            lo_a, hi_a = -0.6, 1.2
            for _ in range(40):
                a = (lo_a + hi_a) / 2
                if self.hk - 0.92 * last[0] * math.sin(a) - (last[2] / 2 + pad) * math.cos(a) > 0:
                    lo_a = a
                else:
                    hi_a = a
            alphas = [a]
        else:                   # the last lies flat; the others share the drop to it
            drop = self.hk - (last[2] / 2 + pad)
            fall = t["fall"] or [d[0] for d in dims[:-1]]
            alphas = [math.asin(max(-0.9, min(0.9, f / sum(fall) * drop / d[0]))) for f, d in zip(fall, dims[:-1])] + [0.0]
        t["alphas"] = alphas
        rest = [-math.degrees(alphas[0])] + [math.degrees(alphas[k - 1] - alphas[k]) for k in range(1, n)]
        lim = t["lim"] or [(-10.0, 30.0)] * (n - 1) + [(-12.0, 48.0)]
        t["rest"], t["lim"], t["segs"] = rest, lim, []
        parent = kn
        for k, (length, width, depth) in enumerate(dims):
            seg = M.place("toe" if k == n - 1 else "link", f"{self.name}.Toe{i}.Seg{k}", mat="gunmetal", length=length, width=width, depth=depth, pin_r=tp)
            M.attach(seg, "tongue", parent, "clevis", rest[k])
            self._joint(f"toe{i}.pitch{k}", seg, "pitch", rest[k], rest[k] + lim[k][0], rest[k] + lim[k][1])
            t["segs"].append(seg)
            parent = seg
        return t

    def set(self, name, value):
        """Write a joint, `value` degrees from rest, held inside its limits. Returns what was written."""
        j = self.joints[name]
        roll = max(j["lo"], min(j["hi"], j["rest"] + value))
        M.reroll(j["obj"], roll)
        return roll - j["rest"]

    def level(self, pitch=0.0):
        """Turn the core about the ankle pin until its sole faces down, then `pitch` degrees nose down."""
        M.update()
        fwd = self.core.matrix_world.to_3x3() @ Y
        fwd.z = 0.0
        fwd.normalize()
        a = math.radians(pitch)
        return M.aim_roll(self.core, (0, 0, 1), -Z * math.cos(a) - fwd * math.sin(a))

    def drive(self, roll=0.0, strike=0.0, splay=1.0, curl=0.0):
        """The walk's inputs, in degrees. roll: toe roll at push-off, the heel risen that far over toes that stay
        on the ground (the last pitch joint takes most, the one before it the rest). strike: the heel-first
        landing, the core nose up that far: the rear toes stay flat and the front toes cock up. splay: 0 closed
        to 1 fanned. curl: every toe's first joint, positive lifting. The caller pitches the core (level)."""
        for t in self.toes:
            n, i = len(t["segs"]), t["i"]
            add = [0.0] * n
            if t["role"] == "front":
                share = (1.0,) if n == 1 else (0.3, 0.7) if n == 2 else (0.0,) * (n - 2) + (0.35, 0.65)
                for k in range(n):
                    add[k] += roll * share[k]
                add[0] += 0.5 * strike
            else:
                add[-1] += strike
                add[0] -= 0.25 * roll
            add[0] += curl
            for k in range(n):
                self.set(f"toe{i}.pitch{k}", add[k])
            if t["splay"]:
                self.set(f"toe{i}.splay", t["out"] * t["splay"] * (1.0 - splay))
        if self.objects:
            self.draw_rams()

    # -- dress ------------------------------------------------------------------------------------------------

    def on(self, part):
        if part.name not in self.dress:
            self.dress[part.name] = Dress(self, part)
        return self.dress[part.name]

    def plan(self, x, y, h):
        return Vector((x, y, self.d - h))

    def mass(self, mat, points, mirror=True, tag="body"):
        """A faceted block on the core: the hull of plan points (and their mirrors)."""
        self.on(self.core).hull(mat, [self.plan(*p) for p in points], mirror, tag)

    def pbox(self, mat, centre, size, ch=0.0, yaw=0.0, tag="body"):
        """A block on the core, in plan coordinates: size is (x, y, height), its top rim chamfered."""
        rot = Matrix.Rotation(math.radians(-yaw), 4, "Z") @ Matrix.Rotation(math.pi, 4, "X")
        self.on(self.core).box(mat, self.plan(*centre), size, ch, rot, tag)

    def drums(self, r, x, width, cap=0.8, bolts=8, mat="machine"):
        """The ankle's drums: a disc on the ankle pin either side of the core, capped."""
        core = self.on(self.core)
        for s in (-1, 1):
            core.cyl(mat, (s * x, 0, 0), r, width)
            if cap:
                core.cap(mat, (s * (x + width / 2), 0, 0), r * cap, X * s, bolts=bolts)

    def top_at(self, i, k, z):
        """The height of toe i's segment k armour above its pin axis at z along it."""
        (z_r, y_r), (z_f, y_f) = self.toes[i]["line"][k]
        return y_r + (y_f - y_r) * max(0.0, min(1.0, (z - z_r) / max(z_f - z_r, 1e-6))) + self.toes[i].get("plate", 0.0)

    def armour(self, i, tops, widen=1.3, cap="block", tab=False, plate=0.0, mat=None, mat2=None, nose=0.35, tip=(0.6, 0.35), ch=None, barrel=0.9, treads=3,
               sole="rubber", over=0.0):
        """Armour over toe i: per segment a faceted block from its sole to tops[k] = (rear, front) heights above
        the pin axis, its end faces raked back from each hinge by half the joint's travel so two blocks close on
        each other at the limit and no sooner (the first block's rear face is raked the same, which clears a
        housing raked like it; against an instep mass above the pins it is not checked); a hinge barrel with bolted caps on every pin; an applique plate of
        thickness `plate` on each back, a second step on its rear half; a sole pad with tread bars. The last
        segment ends in a cap: block (a chamfered nose), claw (tapering to tip = (width, height) fractions) or
        hoof (a block drawn in at the nose). tab: a steel wear tab let into the nose. over: the cap past the pin."""
        t = self.toes[i]
        n, mat, mat2 = len(t["segs"]), mat or self.plate, mat2 or self.plate2
        t["line"], t["wa"], t["plate"] = [], [], 0.0
        for k, seg in enumerate(t["segs"]):
            length, width, depth = t["dims"][k]
            wa, half = width * widen, width * widen / 2
            c = ch if ch is not None else 0.1 * wa
            dr, (top_r, top_f), (lo, hi) = self.on(seg), tops[k], t["lim"][k]
            gap = 0.03 * length
            rt, rb = math.tan(math.radians(hi) / 2), math.tan(math.radians(-lo) / 2)
            z0 = gap
            pts = [(half, -depth / 2, z0 + rb * depth / 2), (half, 0, z0), (half, top_r - c, z0 + rt * (top_r - c)), (half - c, top_r, z0 + rt * top_r)]
            rear = (z0 + rt * top_r, top_r)
            if k < n - 1:
                lo2, hi2 = t["lim"][k + 1]
                ft, fb, z1 = math.tan(math.radians(hi2) / 2), math.tan(math.radians(-lo2) / 2), length - gap
                pts += [(half, -depth / 2, z1 - fb * depth / 2), (half, 0, z1), (half, top_f - c, z1 - ft * (top_f - c)), (half - c, top_f, z1 - ft * top_f)]
                front = (z1 - ft * top_f, top_f)
            else:
                z1 = length * (1.0 + over)
                zn = z1 - nose * length
                if cap == "claw":
                    tw, th = tip[0] * half, -depth / 2 + tip[1] * (top_f + depth / 2)
                    pts += [(half, -depth / 2, zn), (half, top_f - c, zn), (half - c, top_f, zn), (tw, -depth / 2, z1), (tw, th - 0.3 * c, z1), (tw - 0.3 * c, th, z1)]
                else:
                    nh = -depth / 2 + 0.5 * (top_f + depth / 2)
                    nw = half * (0.82 if cap == "hoof" else 1.0)
                    pts += [(half, -depth / 2, zn), (nw, -depth / 2, z1), (nw, nh - c, z1), (nw - c, nh, z1), (half, top_f - c, zn), (half - c, top_f, zn)]
                    if cap == "hoof":
                        pts += [(nw * 0.86, -depth / 2, z1 + 0.05 * length), (nw * 0.86, nh * 0.4 - depth * 0.3, z1 + 0.05 * length)]
                front = (zn, top_f)
                if tab:
                    dr.box("steel", (0, -depth / 2 + 0.16 * (top_f + depth / 2), z1 - 0.02 * length), (0.3 * wa, 0.3 * (top_f + depth / 2), 0.12 * length), tag="trim")
                    dr.box("gunmetal", (0, -depth / 2 + 0.42 * (top_f + depth / 2), z1 - 0.07 * length), (0.2 * wa, 0.08 * (top_f + depth / 2), 0.1 * length), tag="trim")
            dr.hull(mat, pts, mirror=True)
            t["line"].append((rear, front))
            t["wa"].append(wa)
            if plate:
                t["plate"] = 0.0
                span = front[0] - rear[0]
                for z_a, z_b, thick, inset in ((rear[0] + 0.1 * span, front[0] - 0.08 * span, plate, 0.08), (rear[0] + 0.1 * span, rear[0] + 0.5 * span, 2.0 * plate, 0.16)):
                    px = half - c - inset * wa
                    y_a, y_b = self.top_at(i, k, z_a), self.top_at(i, k, z_b)
                    dr.hull(mat2, [(px, y_a - 0.01, z_a), (px, y_a + thick, z_a + 0.3 * thick), (px, y_b - 0.01, z_b), (px, y_b + thick, z_b - 0.3 * thick)], mirror=True, tag="trim")
            t["plate"] = 2.0 * plate          # what a ram's seat stands above
            z_s0, z_s1 = z0 + 0.06 * length, (front[0] if k == n - 1 else z1) - 0.04 * length
            pad = t["pad"]
            if sole:
                dr.g(sole, "trim").box(Matrix.Translation((0, -depth / 2 - 0.45 * pad, (z_s0 + z_s1) / 2)), (wa * 0.9, 0.9 * pad, z_s1 - z_s0))
                for m in range(treads):
                    z_t = z_s0 + (z_s1 - z_s0) * (m + 0.5) / treads
                    dr.g("gunmetal", "trim").box(Matrix.Translation((0, -depth / 2 - 0.9 * pad, z_t)), (wa * 0.96, 0.22 * pad, 0.16 * (z_s1 - z_s0) / treads + 0.01))
            if barrel:
                r = barrel * 0.5 * min(depth, t["dims"][k - 1][2] if k else depth)
                dr.cyl("machine", (0, 0, 0), r, wa * 1.03)
                for s in (-1, 1):
                    dr.cap("machine", (s * wa * 0.515, 0, 0), r * 0.82, X * s, steps=((1.0, 0.16), (0.7, 0.26), (0.36, 0.34)), bolts=6)

    def housing(self, i, horn=0.0, mat=None, widen=None, back=2.4):
        """Toe i's root: a block over its knuckle, from the pin's seat (or `horn` above it, where a ram's base
        stands) to the toe's sole line, and on a splay hinge the pin's cap."""
        t = self.toes[i]
        tp, dr = self.tp, self.on(t["knuckle"])
        wa = (widen * t["dims"][0][1]) if widen else t.get("wa", [t["dims"][0][1] * 1.3])[0]
        half, c = wa / 2, 0.1 * wa
        y_b, y_f = -(back + 3.0 * horn / max(wa, 1e-6)) * tp, t["reach"] - 0.2 * tp
        z_t, z_b = -horn, 1.6 * tp + 0.42 * t["dims"][0][2]
        lean = 0.45 * horn
        dr.hull(mat or self.plate, [(half, y_b, z_t + c), (half - c, y_b, z_t), (half, y_f - lean, z_t + c), (half - c, y_f - lean, z_t), (half, y_f, min(z_t + c + 1.2 * lean, z_b)),
                                    (half, y_b, z_b), (half, y_f, z_b)], mirror=True)
        t["horn"] = horn
        if t["splay"]:
            dr.cyl("machine", (0, 0, z_t - 0.2 * tp), 2.4 * tp, 0.5 * tp, Z, 20, "trim")
            dr.cyl("steel", (0, 0, z_t - 0.55 * tp), 1.1 * tp, 0.3 * tp, Z, 6, "trim")

    def ram(self, i, j, bore, **how):
        """Ask for a ram across toe i's pitch joint j. It is seated when the foot is done, against all the dress
        there is by then (_seat takes the rest: x, boot, mat, high, along, back, min_arm)."""
        self.asked.append(dict(how, i=i, j=j, bore=bore))

    def _shells(self, part, into):
        """The closed shells of a part's dress as authored so far, their vertices carried through `into`: what ram
        core's distance oracle (ram.Signed) reads. Clevis seats are left out: a ram's own pins stand in them."""
        out = []
        dr = self.dress.get(part.name)
        for (mat, tag), geo in (dr.geos.items() if dr else ()):
            if tag == "seat":
                continue
            bm = geo.bm
            bm.faces.ensure_lookup_table()
            bm.faces.index_update()
            seen = set()
            for start in bm.faces:
                if start.index in seen:
                    continue
                island, stack = [], [start]
                seen.add(start.index)
                while stack:
                    face = stack.pop()
                    island.append(face)
                    for edge in face.edges:
                        for other in edge.link_faces:
                            if other.index not in seen:
                                seen.add(other.index)
                                stack.append(other)
                verts = {}
                faces = [[verts.setdefault(v, len(verts)) for v in face.verts] for face in island]
                out.append((np.array([list(into @ v.co) for v in verts]), faces))
        return out

    def _seat(self, i, j, bore, x=0.0, boot=False, mat="machine", high=(2.2, 3.4, 5.0), along=(0.3, 0.9), back=(0.15, 1.3), min_arm=None, tail=0.0):
        """A ram across toe i's pitch joint j, seated by ram core's search: its base on the part before the joint
        (the knuckle's housing and horn for j = 0, the segment's back otherwise), its eye on the segment's back,
        both from a grid `high` bores above the armour, and clear over the joint's whole range of the dress of
        the two parts and of the core (ram.Signed over their shells; the core as it stands at the planted splay).
        `tail` (in bores) mounts the ram on a trunnion that far ahead of its barrel's back end, which leaves a short
        span more barrel. The record is kept on the driven segment (feet_ram); a ram that finds no seat is reported
        and not drawn."""
        ram, t = ramcore(), self.toes[i]
        parent, child = (t["knuckle"] if j == 0 else t["segs"][j - 1]), t["segs"][j]
        socket = M.local_sockets(parent)["clevis"]
        rest0 = socket @ M.FLIP @ M.local_sockets(child)["tongue"].inverted()        # the child at roll 0, in the parent's frame
        pivot, axis = socket.translation.copy(), socket.to_3x3() @ Z
        fwd, up = rest0.to_3x3() @ Z, rest0.to_3x3() @ Y
        length = t["dims"][j][0]
        steps = lambda a, b, n: [a + (b - a) * q / (n - 1) for q in range(n)]
        seats_b = [rest0 @ Vector((0, self.top_at(i, j, z) + h * bore, z)) + axis * x for z in steps(along[0] * length, along[1] * length, 6) for h in high]
        if j == 0:
            base, run = t.get("horn", 0.0) + 1.6 * self.tp, t["reach"] + 2.4 * self.tp
            seats_a = [pivot - fwd * s + up * (base + h * bore) + axis * x for s in steps(back[0] * run, back[1] * run, 6) for h in high]
        else:
            run = t["dims"][j - 1][0]
            seats_a = [pivot - fwd * s + up * (self.top_at(i, j - 1, run - s) + h * bore) + axis * x for s in steps(back[0] * run, back[1] * run, 6) for h in high]
        joint = self.joints[f"toe{i}.pitch{j}"]
        name = f"toe{i}.ram{j}"
        M.update()
        shells = {"before": self._shells(parent, Matrix.Identity(4)), "segment": self._shells(child, rest0),
                  "core": self._shells(self.core, parent.matrix_world.inverted() @ self.core.matrix_world)}
        parts = {"before": "parent", "segment": "child", "core": "parent"}

        def touch(m, body):
            """The zones about the ram's two pins: within three bores of its base pin the barrel and rod may stand
            beside the part the base's clevis stands on, and within three of the eye beside the segment's back (depth
            0: beside, never inside), no wider than the ram is long."""
            r = min(3.0 * body.bore, 0.45 * float(np.linalg.norm(m.b - m.a)))
            return {member: [("before", "a", r, 0.0), ("segment", "b", r, 0.0)] for member in ("barrel", "rod")}
        for scale in (1.0, 0.8, 0.64):      # a slimmer ram is shorter closed: tried when the bore asked for finds no seat
            body = ram.Ram(bore * scale, min_arm=min_arm, tail=tail * bore * scale)
            oracle = ram.Signed(shells, cap=body.reach())
            found = ram.search("direct", {"pivot": list(pivot), "axis": list(axis), "lo": joint["lo"], "hi": joint["hi"]}, body, {"a": [list(p) for p in seats_a], "b": [list(p) for p in seats_b]},
                               world=lambda m: (parts, touch(m, body), oracle))
            print(f"RAM {self.name}.{name} bore {bore * scale:.4f}: {found.report()}", flush=True)
            if found.found:
                break
        entry = {"name": name, "ok": bool(found.found), "text": f"bore {body.bore:.4f}: {found.report()}", "parent": parent, "child": child, "boot": boot, "mat": mat}
        self.drives.append(entry)
        if not found.found:
            return None
        fit = found.best
        child["feet_ram"] = json.dumps(ram.record(fit.m, body))
        entry["fit"] = _Fit(fit)
        a, b = Vector(fit.m.a), rest0.inverted() @ Vector(fit.m.b)
        bore = body.bore
        self.on(parent).seat(a, -up, bore, axis, reach=(high[0] + 1.6) * bore)
        self.on(child).seat(b, -Y, bore, X, reach=(high[0] + 1.6) * bore)
        return fit

    def draw_rams(self):
        """The rams at the joints' rolls as they stand: last pose's are removed, each is drawn from its record."""
        for obj in self.ram_objects:
            if obj in self.objects:
                self.objects.remove(obj)
            bpy.data.objects.remove(obj, do_unlink=True)
        self.ram_objects = []
        for entry in self.drives:
            if entry["ok"]:
                dr = Dress(self, entry["parent"])
                J._draw_ram(dr, entry["fit"], float(entry["child"]["kit_roll"]), Vector((0, 0, 0)), entry["boot"], entry["mat"])
                made = dr.make(0.0)
                for obj in made:
                    obj["tag"] = "ram" if obj["tag"] == "ram" else "eye"
                    obj["feet_ram_of"] = entry["child"].name          # the driven segment, which holds the record: mechrig.build skins this ram to a barrel and a rod bone
                self.ram_objects += made
        self.objects += self.ram_objects
        M.update()

    def done(self):
        for ask in self.asked:
            self._seat(**ask)
        self.asked = []
        bevel = 0.005 * self.w
        for dr in self.dress.values():
            self.objects += dr.make(bevel)
        self.draw_rams()
        return self

    def check(self):
        """Mesh overlaps between each ram (barrel and rod) and the armour, at the pose as it stands."""
        self.clashes = J.Rig._clashes(self)
        return self.clashes

    def report(self):
        """The kit's joints report of the foot, and each ram's fit."""
        bpy.ops.brokkr_kitbash.joints(object_name=self.core.name)
        kit = json.loads(getattr(bpy.context.window_manager, "brokkr_mesh_polish_result"))
        return {"foot": self.name, "dims": list(self.dims), "toes": len(self.toes), "segments": sum(len(t["segs"]) for t in self.toes),
                "splay_hinges": sum(1 for t in self.toes if t["splay"]), "joints": kit,
                "rams": [{"name": e["name"], "ok": e["ok"], "fit": e["text"]} for e in self.drives], "notes": self.notes}


# --- the concept feet ----------------------------------------------------------------------------------------------

@concept("KESTREL", 29, (775, 745, 908, 988), view=(52.0, 12.0), variant={"length": 2.3, "claw": 0.26, "splay": 26.0}, dims=(1.0, 1.9, 0.46, 0.07))
def kestrel_talons(name, shin=None, socket="clevis", width=1.0, length=1.9, drop=0.46, pin_r=0.07, claw=0.34, splay=16.0, rams=True):
    """KESTREL, FOOT (FRONT) and FOOT (REAR): two long talons, each a root block, a stepped mid plate and a long
    tapering claw on three pitch pins, fanned on splay pins either side of a bare ankle drum in a yoke; two short
    rear toes angled out behind; a booted ram from each talon's root horn to its first plate and a second from
    that plate to the next."""
    w, l, d = width, length, drop
    front = [(0.19 * l, 0.3 * w, 0.46 * d), (0.2 * l, 0.28 * w, 0.4 * d), (claw * l, 0.27 * w, 0.34 * d)]
    rear = [(0.17 * l, 0.24 * w, 0.44 * d)]
    f = Foot(name, (w, l, d, pin_r), [T((s * 0.25 * w, 0.06 * l), s * 9.0, front, splay=splay, fall=(0.75, 0.25)) for s in (-1, 1)]
             + [T((s * 0.22 * w, -0.1 * l), s * 152.0, rear, role="rear", splay=splay * 0.6, lim=[(-14.0, 30.0)]) for s in (-1, 1)], shin, socket, toe_h=0.42)
    for i in (0, 1):
        f.armour(i, [(0.42 * d, 0.34 * d), (0.3 * d, 0.25 * d), (0.22 * d, 0.16 * d)], widen=1.25, cap="claw", plate=0.03 * d + 0.006, nose=0.6, tip=(0.5, 0.34), treads=2)
        f.housing(i, horn=0.3 * d)
        if rams:
            f.ram(i, 0, 0.02 * w, boot=True)
            f.ram(i, 1, 0.016 * w)
    for i in (2, 3):
        f.armour(i, [(0.28 * d, 0.16 * d)], widen=1.3, cap="block", plate=0.02 * d + 0.005, nose=0.3, treads=2)
        f.housing(i)
    f.drums(0.36 * d, 0.2 * w, 0.14 * w, cap=0.78)
    core = f.on(f.core)
    core.cyl("gunmetal", (0, 0, 0), 0.27 * d, 0.3 * w)
    for x in (-0.08 * w, 0.0, 0.08 * w):
        core.cyl("machine", (x, 0, 0), 0.3 * d, 0.025 * w)
    f.mass("gunmetal", [(0.2 * w, -0.14 * l, 0.58 * d), (0.2 * w, 0.1 * l, 0.58 * d), (0.3 * w, -0.14 * l, 0.3 * d), (0.3 * w, 0.1 * l, 0.3 * d)])
    f.mass(f.plate, [(0.16 * w, 0.02 * l, 0.62 * d), (0.16 * w, 0.14 * l, 0.5 * d), (0.12 * w, 0.02 * l, 0.74 * d), (0.12 * w, 0.12 * l, 0.66 * d), (0.16 * w, 0.02 * l, 0.5 * d), (0.16 * w, 0.14 * l, 0.44 * d)])
    return f


def _heavy(f, drum=0.42, drum_x=0.36, drum_w=0.16, top=0.95, back=-0.16, front=0.2, half=0.34, nose=0.55, mat=None):
    """The instep of a heavy foot: a faceted mass from the ankle's column down over the toes' roots, a stepped
    plate on its slope, and the ankle's drums."""
    w, l, d = f.w, f.l, f.d
    base = 1.0 - f.toe_h - 0.04
    f.mass(mat or f.plate, [(half * w, back * l, base * d), (half * w, front * l, base * d), (half * w, back * l, 0.7 * d), (0.8 * half * w, back * 0.8 * l, top * d),
                            (0.7 * half * w, 0.05 * l, top * d), (0.9 * half * w, front * l, nose * d)])
    # the ankle's housing between the drums, and three plates stepping down its front
    f.mass(mat or f.plate, [(0.5 * half * w, back * 0.7 * l, top * d), (0.42 * half * w, back * 0.5 * l, (top + 0.34) * d), (0.42 * half * w, 0.03 * l, (top + 0.34) * d),
                            (0.5 * half * w, 0.09 * l, top * d)])
    for k in range(3):
        y, h = (0.07 + 0.3 * (front - 0.07) * k) * l, (top + 0.12 - (top + 0.12 - nose) * k / 2.4) * d
        f.pbox(f.plate2, (0, y, h), ((0.56 + 0.12 * k) * half * 2 * w * 0.8, 0.3 * (front - 0.04) * l, 0.1 * d), 0.025 * d, tag="trim")
    f.drums(drum * d, drum_x * w, drum_w * w)


@concept("walker", 23, (700, 770, 1010, 950), view=(12.0, 12.0), variant={"outrigger": 0.3, "splay": 30.0}, dims=(1.5, 1.9, 0.6, 0.09))
def walker_slabs(name, shin=None, socket="clevis", width=1.5, length=1.9, drop=0.6, pin_r=0.09, outrigger=0.22, splay=18.0, rams=True):
    """walker (23), the hero view's two feet: two wide slab toes, each an upper plate sloping down from the instep
    and a blunt toe block with a wear tab let into its nose; a ram on each slab's inner edge, from the upper
    plate to the toe block, either side of the centre line; a wedge outrigger fanned out on a splay pin either side; and
    behind, a tall tapered heel pylon on its own pin."""
    w, l, d = width, length, drop
    slab = [(0.25 * l, 0.36 * w, 0.4 * d), (0.24 * l, 0.36 * w, 0.42 * d)]
    f = Foot(name, (w, l, d, pin_r), [T((s * 0.23 * w, 0.08 * l), s * 5.0, slab) for s in (-1, 1)]
             + [T((s * 0.44 * w, -0.03 * l), s * 62.0, [(outrigger * l, 0.2 * w, 0.4 * d)], splay=splay, lim=[(-14.0, 28.0)]) for s in (-1, 1)]
             + [T((0, -0.17 * l), 180.0, [(0.21 * l, 0.36 * w, 0.44 * d)], role="rear", lim=[(-12.0, 26.0)])], shin, socket, toe_h=0.5)
    for i in (0, 1):
        f.armour(i, [(0.52 * d, 0.36 * d), (0.3 * d, 0.3 * d)], widen=1.22, cap="block", tab=True, plate=0.03 * d, nose=0.34)
        f.housing(i)
        if rams:
            f.ram(i, 1, 0.024 * w, x=(0.1 if i == 0 else -0.1) * w, tail=2.5)
    for i in (2, 3):
        f.armour(i, [(0.62 * d, 0.3 * d)], widen=1.3, cap="block", nose=0.3, plate=0.025 * d)
        f.housing(i, horn=0.2 * d)
    f.armour(4, [(1.15 * d, 0.5 * d)], widen=1.15, cap="block", nose=0.2, plate=0.03 * d)
    f.housing(4)
    _heavy(f, drum=0.36, drum_x=0.33, drum_w=0.12, top=0.9, half=0.3, front=0.16)
    core = f.on(f.core)
    for x in (-0.04 * w, 0.04 * w):         # the linkage between the slabs
        core.box("gunmetal", f.plan(x, 0.2 * l, 0.36 * d), (0.03 * w, 0.2 * l, 0.3 * d))
    core.cyl("machine", f.plan(0, 0.27 * l, 0.42 * d), 0.07 * d, 0.14 * w)
    return f


@concept("BREAKER", 24, (505, 785, 755, 985), view=(40.0, 14.0), variant={"toe": 0.3, "width": 1.7}, dims=(1.45, 1.6, 0.6, 0.09))
def breaker_sections(name, shin=None, socket="clevis", width=1.45, length=1.6, drop=0.6, pin_r=0.09, toe=0.23):
    """BREAKER, FOOT DETAIL (multi-section design): a stepped instep slab over two broad front toes, each a sloped
    plate and a square toe block on two pins; a short block toe at each front corner; two heel blocks behind;
    the ankle's disc on the side. No ram shows: the toes' drives are under the instep."""
    w, l, d = width, length, drop
    f = Foot(name, (w, l, d, pin_r), [T((s * 0.22 * w, 0.1 * l), s * 5.0, [(0.25 * l, 0.36 * w, 0.42 * d), (toe * l, 0.36 * w, 0.44 * d)]) for s in (-1, 1)]
             + [T((s * 0.46 * w, 0.0), s * 38.0, [(0.21 * l, 0.22 * w, 0.44 * d)], lim=[(-10.0, 30.0)]) for s in (-1, 1)]
             + [T((s * 0.25 * w, -0.17 * l), s * 166.0, [(0.19 * l, 0.34 * w, 0.44 * d)], role="rear", lim=[(-12.0, 24.0)]) for s in (-1, 1)], shin, socket, toe_h=0.5)
    for i in (0, 1):
        f.armour(i, [(0.56 * d, 0.36 * d), (0.32 * d, 0.3 * d)], widen=1.2, cap="block", plate=0.035 * d, nose=0.3)
        f.housing(i)
    for i in (2, 3, 4, 5):
        f.armour(i, [(0.42 * d, 0.3 * d)], widen=1.25, cap="block", plate=0.03 * d, nose=0.32)
        f.housing(i)
    _heavy(f, drum=0.4, drum_x=0.4, drum_w=0.14, top=1.0, half=0.36, front=0.2, nose=0.62)
    f.pbox(f.plate2, (0, 0.1 * l, 0.82 * d), (0.5 * w, 0.2 * l, 0.1 * d), 0.03 * d)
    f.pbox(f.plate, (0, 0.17 * l, 0.68 * d), (0.56 * w, 0.14 * l, 0.1 * d), 0.03 * d)
    return f


@concept("MCR-3", 25, (280, 500, 480, 595), view=(48.0, 10.0), variant={"toes": 2, "heel": 0.3}, dims=(1.3, 1.6, 0.55, 0.085))
def mcr3_wedges(name, shin=None, socket="clevis", width=1.3, length=1.6, drop=0.55, pin_r=0.085, toes=3, heel=0.24):
    """MCR-3, the hero and side views and ANKLE (ACTUATOR): a rotary actuator's drum on each side of the ankle
    over a wedge instep; chamfered wedge toes on two pins each, three across the front (`toes` 2: a pair), and
    one long heel toe sloping back to the ground, so the foot stands as the side view's A."""
    w, l, d = width, length, drop
    seg = lambda k: [(0.22 * l, k * w, 0.42 * d), (0.2 * l, k * w, 0.4 * d)]
    front = [T((0, 0.1 * l), 0.0, seg(0.28))] if toes == 3 else []
    x = 0.33 if toes == 3 else 0.2
    front += [T((s * x * w, 0.06 * l), s * 13.0, seg(0.27)) for s in (-1, 1)]
    f = Foot(name, (w, l, d, pin_r), front + [T((0, -0.12 * l), 180.0, [(heel * l, 0.42 * w, 0.46 * d)], role="rear", lim=[(-12.0, 26.0)])], shin, socket, toe_h=0.42)
    for i in range(len(front)):
        f.armour(i, [(0.5 * d, 0.34 * d), (0.3 * d, 0.24 * d)], widen=1.18, cap="block", plate=0.03 * d, nose=0.5)
        f.housing(i)
    f.armour(len(front), [(0.56 * d, 0.26 * d)], widen=1.15, cap="block", plate=0.03 * d, nose=0.4)
    f.housing(len(front))
    _heavy(f, drum=0.5, drum_x=0.3, drum_w=0.2, top=0.9, half=0.27, front=0.16, nose=0.6)
    return f


@concept("R-3", 26, (845, 725, 1015, 925), view=(20.0, 22.0), variant={"rear": 2, "splay": 34.0}, dims=(0.42, 0.62, 0.2, 0.035))
def r3_tripod(name, shin=None, socket="clevis", width=0.42, length=0.62, drop=0.2, pin_r=0.035, rear=1, splay=24.0, rams=True):
    """R-3, FOOT DESIGN (three-toed stability): a tripod. Two long front toes of three stepped segments fan out
    on splay pins from under a twin-disc ankle, a ram from each one's first segment to its second; behind, one
    shorter toe of two segments (`rear` 2: the inset's pair, angled out)."""
    w, l, d = width, length, drop
    front = [(0.26 * l, 0.26 * w, 0.44 * d), (0.22 * l, 0.25 * w, 0.4 * d), (0.2 * l, 0.24 * w, 0.36 * d)]
    back = [(0.2 * l, 0.25 * w, 0.44 * d), (0.2 * l, 0.24 * w, 0.38 * d)]
    rears = [T((0, -0.1 * l), 180.0, back, role="rear")] if rear == 1 else [T((s * 0.17 * w, -0.08 * l), s * 148.0, back, role="rear", splay=0.5 * splay) for s in (-1, 1)]
    f = Foot(name, (w, l, d, pin_r), [T((s * 0.2 * w, 0.07 * l), s * splay, front, splay=0.6 * splay, fall=(0.7, 0.3)) for s in (-1, 1)] + rears, shin, socket, toe_h=0.3, pad=0.05 * d)
    for i in (0, 1):
        f.armour(i, [(0.44 * d, 0.36 * d), (0.34 * d, 0.3 * d), (0.28 * d, 0.2 * d)], widen=1.3, cap="block", plate=0.04 * d, nose=0.4)
        f.housing(i, horn=0.3 * d)
        if rams:
            f.ram(i, 1, 0.03 * w, tail=2.5)
    for i in range(2, len(f.toes)):
        f.armour(i, [(0.42 * d, 0.34 * d), (0.3 * d, 0.2 * d)], widen=1.3, cap="block", plate=0.04 * d, nose=0.4)
        f.housing(i, horn=0.2 * d)
    f.drums(0.46 * d, 0.3 * w, 0.14 * w, cap=0.8, bolts=6)
    core = f.on(f.core)
    core.cyl("gunmetal", (0, 0, 0), 0.32 * d, 0.5 * w)
    f.mass("gunmetal", [(0.24 * w, -0.1 * l, 0.72 * d), (0.24 * w, 0.1 * l, 0.72 * d), (0.3 * w, -0.12 * l, 0.5 * d), (0.3 * w, 0.12 * l, 0.5 * d)])
    return f


@concept("PALADIN", 27, (815, 740, 1012, 928), view=(-34.0, 16.0), variant={"lames": 2, "length": 2.4}, dims=(1.6, 2.0, 0.7, 0.1))
def paladin_hoof(name, shin=None, socket="clevis", width=1.6, length=2.0, drop=0.7, pin_r=0.1, lames=3):
    """PALADIN, FOOT & ANKLE: the instep steps down the centre in `lames` short plates, each on its own pin, to a
    narrow centre toe; a heavy two-segment toe with a deep cap either side of it; two heel blocks angled out
    behind; the ankle's drums under a boxed instep."""
    w, l, d = width, length, drop
    centre = [(0.46 / lames * l, 0.3 * w, (0.42 - 0.03 * k) * d) for k in range(lames)]
    f = Foot(name, (w, l, d, pin_r), [T((0, 0.13 * l), 0.0, centre)]
             + [T((s * 0.34 * w, 0.05 * l), s * 12.0, [(0.24 * l, 0.3 * w, 0.46 * d), (0.2 * l, 0.3 * w, 0.44 * d)]) for s in (-1, 1)]
             + [T((s * 0.3 * w, -0.15 * l), s * 150.0, [(0.21 * l, 0.3 * w, 0.46 * d)], role="rear", lim=[(-12.0, 24.0)]) for s in (-1, 1)], shin, socket, toe_h=0.46,
             plate="khaki", plate2="olive_light")
    f.armour(0, [((0.52 - 0.1 * k) * d, (0.44 - 0.1 * k) * d) for k in range(lames)], widen=1.2, cap="block", plate=0.035 * d, nose=0.4)
    f.housing(0)
    for i in (1, 2):
        f.armour(i, [(0.6 * d, 0.42 * d), (0.38 * d, 0.3 * d)], widen=1.25, cap="hoof", plate=0.035 * d, nose=0.36)
        f.housing(i)
    for i in (3, 4):
        f.armour(i, [(0.5 * d, 0.32 * d)], widen=1.25, cap="hoof", plate=0.03 * d, nose=0.34)
        f.housing(i)
    _heavy(f, drum=0.4, drum_x=0.4, drum_w=0.14, top=1.0, half=0.36, front=0.18, nose=0.66)
    f.pbox(f.plate2, (0, 0.06 * l, 0.92 * d), (0.4 * w, 0.2 * l, 0.12 * d), 0.03 * d)
    return f


@concept("CHIMERA (28)", 28, (460, 630, 680, 715), view=(-30.0, 9.0), variant={"toes": 2, "width": 1.9}, dims=(1.7, 2.1, 0.7, 0.1))
def chimera_slabs(name, shin=None, socket="clevis", width=1.7, length=2.1, drop=0.7, pin_r=0.1, toes=3):
    """CHIMERA (sheet 28), the hero view's feet: broad slab toes abreast, each a long sloped plate and a square
    cap on two pins, under a low instep with the ankle's drum outboard; one wide heel block behind."""
    w, l, d = width, length, drop
    xs = (-0.36, 0.0, 0.36) if toes == 3 else (-0.24, 0.24)
    f = Foot(name, (w, l, d, pin_r), [T((x * w, (0.1 if x else 0.13) * l), x * 22.0, [(0.26 * l, (0.3 if toes == 3 else 0.4) * w, 0.4 * d), (0.2 * l, (0.3 if toes == 3 else 0.4) * w, 0.42 * d)]) for x in xs]
             + [T((0, -0.17 * l), 180.0, [(0.2 * l, 0.56 * w, 0.44 * d)], role="rear", lim=[(-12.0, 24.0)])], shin, socket, toe_h=0.5)
    for i in range(toes):
        f.armour(i, [(0.5 * d, 0.34 * d), (0.3 * d, 0.3 * d)], widen=1.16, cap="block", plate=0.035 * d, nose=0.28)
        f.housing(i)
    f.armour(toes, [(0.46 * d, 0.3 * d)], widen=1.1, cap="block", plate=0.03 * d, nose=0.3)
    f.housing(toes)
    _heavy(f, drum=0.42, drum_x=0.42, drum_w=0.14, top=0.92, half=0.38, front=0.2, nose=0.6)
    return f


@concept("SERAPH", 30, (605, 812, 818, 992), view=(34.0, 13.0), variant={"toe": 0.28, "skirt": False}, dims=(1.5, 2.2, 0.62, 0.12))
def seraph_caps(name, shin=None, socket="clevis", width=1.5, length=2.2, drop=0.62, pin_r=0.12, toe=0.21, skirt=True, rams=True):
    """SERAPH, FOOT DETAIL: two big toes, each a wedge plate off the instep and a deep toe cap with a skirt of
    sole plates round its rim, on two pins; between them the instep's ribbed strut, a booted ram driving a narrow
    centre toe; a short block toe on a splay pin at each side behind the ankle's drum; a heel block."""
    w, l, d = width, length, drop
    f = Foot(name, (w, l, d, pin_r), [T((s * 0.27 * w, 0.1 * l), s * 6.0, [(0.24 * l, 0.36 * w, 0.42 * d), (toe * l, 0.36 * w, 0.44 * d)]) for s in (-1, 1)]
             + [T((0, 0.17 * l), 0.0, [(0.22 * l, 0.13 * w, 0.3 * d)], lim=[(-12.0, 36.0)])]
             + [T((s * 0.45 * w, -0.05 * l), s * 78.0, [(0.15 * l, 0.26 * w, 0.42 * d)], splay=12.0, lim=[(-10.0, 26.0)]) for s in (-1, 1)]
             + [T((0, -0.19 * l), 180.0, [(0.16 * l, 0.52 * w, 0.42 * d)], role="rear", lim=[(-12.0, 24.0)])], shin, socket, toe_h=0.5, plate="khaki", plate2="olive_light")
    for i in (0, 1):
        f.armour(i, [(0.6 * d, 0.38 * d), (0.36 * d, 0.3 * d)], widen=1.2, cap="block", plate=0.035 * d, nose=0.36)
        f.housing(i)
        if skirt:                           # the cap's rim: sole plates round the nose
            dr, (ln, wd, dp) = f.on(f.toes[i]["segs"][1]), f.toes[i]["dims"][1]
            for x in (-0.4, 0.0, 0.4):
                dr.box(f.plate2, (x * wd, -0.3 * dp, ln * 1.0), (0.34 * wd, 0.36 * dp, 0.06 * ln), tag="trim")
            for s in (-1, 1):
                dr.box(f.plate2, (s * 0.61 * wd, -0.3 * dp, 0.6 * ln), (0.04 * wd, 0.36 * dp, 0.5 * ln), tag="trim")
    f.armour(2, [(0.2 * d, 0.16 * d)], widen=1.2, cap="block", nose=0.3, barrel=0.8, mat="gunmetal")
    f.housing(2, horn=0.5 * d, mat="gunmetal")
    if rams:
        f.ram(2, 0, 0.034 * w, boot=True)
    for i in (3, 4):
        f.armour(i, [(0.44 * d, 0.3 * d)], widen=1.2, cap="block", plate=0.03 * d, nose=0.34)
        f.housing(i, horn=0.1 * d)
    f.armour(5, [(0.44 * d, 0.3 * d)], widen=1.1, cap="block", plate=0.03 * d, nose=0.3)
    f.housing(5)
    _heavy(f, drum=0.46, drum_x=0.36, drum_w=0.16, top=1.0, half=0.32, front=0.12, nose=0.7)
    return f


@concept("SPECTRE", 31, (815, 718, 1017, 928), view=(6.0, 14.0), variant={"splay": 52.0, "spur": 0.36}, dims=(1.3, 1.6, 0.5, 0.07))
def spectre_shocks(name, shin=None, socket="clevis", width=1.3, length=1.6, drop=0.5, pin_r=0.07, splay=38.0, spur=0.26, rams=True):
    """SPECTRE, FOOT DETAIL (multi-surface foot, shock absorption system): three toes, the centre one ahead and
    one fanned out on a splay pin either side, each a shrouded root and a toe plate with a wear tab on two pins,
    and each hung on a booted damper from the horn of its root to its plate; a spur on its own pin behind."""
    w, l, d = width, length, drop
    seg = [(0.2 * l, 0.26 * w, 0.4 * d), (0.23 * l, 0.26 * w, 0.36 * d)]
    f = Foot(name, (w, l, d, pin_r), [T((0, 0.1 * l), 0.0, seg)] + [T((s * 0.3 * w, 0.02 * l), s * splay, seg, splay=0.6 * splay) for s in (-1, 1)]
             + [T((0, -0.12 * l), 180.0, [(spur * l, 0.22 * w, 0.38 * d)], role="rear", lim=[(-14.0, 30.0)])], shin, socket, toe_h=0.36)
    for i in (0, 1, 2):
        f.armour(i, [(0.46 * d, 0.34 * d), (0.3 * d, 0.24 * d)], widen=1.25, cap="block", tab=True, plate=0.035 * d, nose=0.36)
        f.housing(i, horn=0.34 * d)
        if rams:
            f.ram(i, 0, 0.024 * w, boot=True)
    f.armour(3, [(0.4 * d, 0.2 * d)], widen=1.25, cap="claw", plate=0.03 * d, nose=0.5, tip=(0.6, 0.4))
    f.housing(3, horn=0.1 * d)
    f.drums(0.36 * d, 0.2 * w, 0.12 * w)
    f.mass(f.plate, [(0.2 * w, -0.12 * l, 0.6 * d), (0.2 * w, 0.1 * l, 0.6 * d), (0.16 * w, -0.1 * l, 0.98 * d), (0.14 * w, 0.06 * l, 0.98 * d), (0.2 * w, 0.13 * l, 0.72 * d)])
    return f


@concept("CHIMERA (34)", 34, (725, 628, 872, 812), view=(-52.0, 12.0), variant={"hoof": 0.3, "width": 1.9}, dims=(1.6, 1.9, 0.8, 0.1))
def chimera_hooves(name, shin=None, socket="clevis", width=1.6, length=1.9, drop=0.8, pin_r=0.1, hoof=0.2):
    """CHIMERA (sheet 34), LEG DETAIL (RIGHT) and (LEFT): three hooves abreast, each a sloped plate and a drawn-in
    hoof on two pins; a block toe at each rear corner and a heel block; a tall stepped instep with the ankle's drum
    cluster. No toe ram: the leg detail's twin struts are the ankle's, and a ram from the instep to a hoof found
    no seat clear of the drums (ram core, 324 candidates)."""
    w, l, d = width, length, drop
    f = Foot(name, (w, l, d, pin_r), [T((x * w, (0.1 if x else 0.13) * l), x * 26.0, [(0.2 * l, 0.3 * w, 0.4 * d), (hoof * l, 0.3 * w, 0.4 * d)]) for x in (-0.34, 0.0, 0.34)]
             + [T((s * 0.38 * w, -0.1 * l), s * 132.0, [(0.2 * l, 0.26 * w, 0.4 * d)], role="rear", lim=[(-10.0, 24.0)]) for s in (-1, 1)]
             + [T((0, -0.2 * l), 180.0, [(0.19 * l, 0.5 * w, 0.4 * d)], role="rear", lim=[(-12.0, 24.0)])], shin, socket, toe_h=0.52)
    for i in (0, 1, 2):
        f.armour(i, [(0.46 * d, 0.34 * d), (0.3 * d, 0.26 * d)], widen=1.2, cap="hoof", plate=0.03 * d, nose=0.4)
        f.housing(i)
    for i in (3, 4, 5):
        f.armour(i, [(0.36 * d, 0.24 * d)], widen=1.15, cap="block", plate=0.03 * d, nose=0.3)
        f.housing(i)
    _heavy(f, drum=0.36, drum_x=0.4, drum_w=0.14, top=1.0, half=0.36, front=0.2, nose=0.6)
    f.pbox(f.plate2, (0, 0.08 * l, 0.9 * d), (0.46 * w, 0.2 * l, 0.1 * d), 0.03 * d)
    f.pbox(f.plate, (0, 0.16 * l, 0.72 * d), (0.52 * w, 0.14 * l, 0.1 * d), 0.03 * d)
    for s in (-1, 1):
        f.on(f.core).cyl("machine", (s * 0.44 * w, -0.12 * l, 0.2 * d), 0.2 * d, 0.1 * w)
    return f


@concept("STAG", 37, (20, 640, 420, 790), view=(30.0, 12.0), variant={"splay": 26.0, "claw": 0.26}, dims=(1.25, 1.85, 0.71, 0.09))
def stag_claws(name, shin=None, socket="clevis", width=1.25, length=1.85, drop=0.71, pin_r=0.09, claw=0.2, splay=16.0, rams=False):
    """STAG, the hero view's feet and the rear view's: three front toes, each a drum knuckle, a sloped plate and a
    wedge cap stepping down to a blunt point on two pins, the outer two fanned on splay pins; a heel toe behind on
    its own pin; a booted ram from each outer toe's root horn to its plate; over the toes' roots a stepped instep
    with the ankle's drums and, up its front, the ribbed strut the hero view draws as a ladder."""
    w, l, d = width, length, drop
    seg = [(0.25 * l, 0.25 * w, 0.42 * d), (claw * l, 0.25 * w, 0.4 * d)]
    lim = [(-8.0, 20.0), (-12.0, 40.0)]
    f = Foot(name, (w, l, d, pin_r), [T((0, 0.12 * l), 0.0, seg, lim=lim)] + [T((s * 0.3 * w, 0.06 * l), s * 22.0, seg, splay=splay, lim=lim) for s in (-1, 1)]
             + [T((0, -0.17 * l), 180.0, [(0.2 * l, 0.34 * w, 0.42 * d)], role="rear", lim=[(-12.0, 28.0)])], shin, socket, toe_h=0.5)
    for i in (0, 1, 2):
        f.armour(i, [(0.5 * d, 0.36 * d), (0.32 * d, 0.24 * d)], widen=1.22, cap="claw", plate=0.03 * d, nose=0.55, tip=(0.55, 0.3))
        f.housing(i, horn=(0.0 if i == 0 else 0.4 * d))
        if rams and i:
            f.ram(i, 0, 0.022 * w, boot=True, tail=2.0)
    f.armour(3, [(0.46 * d, 0.26 * d)], widen=1.15, cap="block", plate=0.03 * d, nose=0.32)
    f.housing(3)
    _heavy(f, drum=0.4, drum_x=0.3, drum_w=0.12, top=0.98, half=0.26, front=0.16, nose=0.7)
    core = f.on(f.core)
    for k in range(6):                                                   # the strut's rungs up the instep's front
        core.box("machine", f.plan(0.0, 0.13 * l - 0.012 * k, (0.62 + 0.06 * k) * d), (0.2 * w, 0.03 * l, 0.025 * d))
    for s in (-1, 1):
        core.box("gunmetal", f.plan(s * 0.11 * w, 0.11 * l, 0.8 * d), (0.035 * w, 0.05 * l, 0.42 * d))
    return f
