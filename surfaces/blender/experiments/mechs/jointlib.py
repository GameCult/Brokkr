"""Tools for one-axis joint mechanisms: links that turn one axis at a time, rams seated by ramfit, recesses cut from
a ram's sweep, boots, tendons, gear teeth. joints.py and hands.py are the libraries built on it; joint_bench.py
renders them. Runs inside a background Blender, over mechlib (Geo, materials, staging).

A mechanism is authored once, in its rest pose, in the rig's frame (x the hinge axis of a limb joint, +y front,
+z up, angles in degrees, positive about +x swinging a hanging child forward). Posing is the links' business:

  Rig(name, origin, lo, hi)        one mechanism on the bench; lo..hi is its range of motion
  Rig.link(name, parent, pivot, axis, angle)   a rigid body hinged to its parent: ONE axis, no ball joints
  Link.box / cyl / lathe / cap / xplate / arc / teeth / line / hull    geometry in rest coordinates, per material
  Link.seat(point, toward, bore)   a clevis bracket for a ram pin, its foot run into the host
  Link.pocket(points, open)        a recess cut (boolean) from the link's bodies: the box around points. Geometry
                                   tagged "trim" is solid like a body but is never cut (a rib inside a recess)
  Link.see(other, point)           where another link's rest point is now, in this link's rest coordinates
  Rig.drive(...)                   a ram across a hinge, seated at both ends: ramfit.search over candidate seats
                                   (or ramfit.fit for a given pair), the ram drawn at the pose, a clevis at each
                                   end, a recess cut from the ram's sweep in either body, twins, dust boots,
                                   trunnion mounts. The Fit is kept in Rig.fits and written to the bench report.
  boot(link, ...)                  a pleated bellows between two frames; the pleat count is fixed, so pleats close
                                   on the inside of a bend and open on the outside
  hose(link, ...)                  a slack hose between two points, bowing as they close
  Rig.linkage(...)                 a ram that drives the hinge through a rocker and a coupler (the ram core's
                                   four_bar and bell_crank, brokkr_kitbash/ram.py on nibu/kit-ram-core): the loop
                                   is posed by ram.pose, checked by ram.fit, and drawn: twin rocker bars on an
                                   axle, twin coupler bars, the ram from its seat to the rocker's pin
  Rig.done()                       objects, cuts applied; Rig.clashes counts real mesh overlaps between each ram
                                   (barrel and rod) and every body, the check that does not trust the solver
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

import mechlib as M
import ramfit

X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
ARMOR = ("olive", "khaki", "olive_light", "plate_sand", "hazard")


def ramcore():
    """The ram and linkage core, brokkr_kitbash/ram.py of nibu/kit-ram-core (numpy only; it loads alone). It is not on
    Brokkr main yet: BROKKR_RAMCORE names the directory of a worktree of that branch that holds it."""
    import importlib.util
    import os
    import sys
    if "brokkr_ramcore" not in sys.modules:
        path = os.path.join(os.environ.get("BROKKR_RAMCORE") or str(M.SURFACE / "brokkr_kitbash"), "ram.py")
        if not os.path.exists(path):
            raise SystemExit(f"jointlib.ramcore: {path} is missing; set BROKKR_RAMCORE to brokkr_kitbash of a nibu/kit-ram-core worktree")
        spec = importlib.util.spec_from_file_location("brokkr_ramcore", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules["brokkr_ramcore"] = module
        spec.loader.exec_module(module)
    return sys.modules["brokkr_ramcore"]


def hinge(pivot, axis, degrees):
    pivot = Vector(pivot)
    return Matrix.Translation(pivot) @ Matrix.Rotation(math.radians(degrees), 4, Vector(axis).normalized()) @ Matrix.Translation(-pivot)


def pol(r, a, x=0.0, pivot=(0, 0, 0)):
    """A point at radius r and angle a (degrees; 0 hangs down -z, positive swings to +y) about an x axis."""
    p, a = Vector(pivot), math.radians(a)
    return Vector((p.x + x, p.y + r * math.sin(a), p.z - r * math.cos(a)))


def along(origin, direction, up=X):
    """A frame at origin whose z runs along direction."""
    return M.frame_at(origin, direction, up)


class Link:
    def __init__(self, rig, name, parent=None, pivot=(0, 0, 0), axis=X, angle=0.0):
        self.rig, self.name, self.parent = rig, name, parent
        self.pivot, self.axis, self.angle = Vector(pivot), Vector(axis).normalized(), angle
        self.T = (parent.T if parent else Matrix.Identity(4)) @ hinge(pivot, axis, angle)
        self.geos, self.cuts = {}, []

    def g(self, mat, tag="body"):
        return self.geos.setdefault((mat, tag), M.Geo())

    def at(self, point):
        return self.T @ Vector(point)

    def see(self, other, point):
        """Another link's rest point, as it stands now, in this link's rest coordinates."""
        return self.T.inverted() @ (other.T @ Vector(point))

    # -- geometry, all in rest coordinates -------------------------------------------------------------------

    def box(self, mat, centre, size, ch=0.0, rot=None, tag="body"):
        """A block; ch chamfers its four z-running corners and its top rim (armor)."""
        m = Matrix.Translation(Vector(centre)) @ (rot or Matrix.Identity(4)) @ Matrix.Translation((0, 0, -size[2] / 2))
        self.g(mat, tag).prism(m, M.rect(size[0], size[1], ch), size[2], ch)
        return self

    def cyl(self, mat, centre, r, width, axis=X, segments=32, tag="body"):
        self.g(mat, tag).cylinder(along(Vector(centre), axis, Y if abs(Vector(axis).normalized().y) < 0.9 else Z), r, width, segments)
        return self

    def lathe(self, mat, origin, axis, profile, segments=40, tag="body"):
        """(radius, height) points turned about `axis` from origin."""
        self.g(mat, tag).lathe(along(Vector(origin), axis, Y if abs(Vector(axis).normalized().y) < 0.9 else Z), profile, segments)
        return self

    def cap(self, mat, centre, r, axis=X, steps=((1.0, 0.25), (0.78, 0.4), (0.5, 0.5), (0.22, 0.62)), bolts=8, bolt_mat="steel", tag="body"):
        """A stepped hub cap standing along axis from centre: (fraction of r, height as a fraction of r) per step,
        and a bolt circle on the first step."""
        profile, last = [(0.0, 0.0)], 0.0
        for k, (fr, fh) in enumerate(steps):
            profile += [(fr * r, last), (fr * r, fh * r)]
            last = fh * r
        profile.append((0.0, last))
        self.lathe(mat, centre, axis, profile, tag=tag)
        if bolts:
            f = along(Vector(centre) + Vector(axis).normalized() * steps[0][1] * r, axis, Y if abs(Vector(axis).normalized().y) < 0.9 else Z)
            ring = 0.5 * (steps[0][0] + steps[1][0]) * r
            self.g(bolt_mat, tag).bolts(f, ring, bolts, 0.045 * r + 0.008, 0.05 * r)
        return self

    def xplate(self, mat, outline, x0, x1, tag="body"):
        """A plate cut to an outline of (y, z) points, from x0 to x1."""
        bm = self.g(mat, tag).bm
        a = [bm.verts.new((x0, y, z)) for y, z in outline]
        b = [bm.verts.new((x1, y, z)) for y, z in outline]
        bm.faces.new(a)
        bm.faces.new(list(reversed(b)))
        n = len(outline)
        for i in range(n):
            bm.faces.new((a[i], b[i], b[(i + 1) % n], a[(i + 1) % n]))
        return self

    def arc(self, mat, r0, r1, a0, a1, x0, x1, n=10, pivot=(0, 0, 0), tag="body", taper=0.0):
        """A curved plate (a lame) about an x axis through pivot: radii r0..r1, angles a0..a1, from x0 to x1.
        taper narrows its two ends in x."""
        bm = self.g(mat, tag).bm
        rings = []
        for k in range(n + 1):
            t = k / n
            a = a0 + (a1 - a0) * t
            inset = taper * abs(2 * t - 1) ** 2 * 0.5 * (x1 - x0)
            rings.append([bm.verts.new(pol(r, a, x, pivot)) for r, x in ((r0, x0 + inset), (r1, x0 + inset), (r1, x1 - inset), (r0, x1 - inset))])
        for k in range(n):
            for j in range(4):
                bm.faces.new((rings[k][j], rings[k][(j + 1) % 4], rings[k + 1][(j + 1) % 4], rings[k + 1][j]))
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])
        return self

    def teeth(self, mat, centre, axis, r, count, size, phase=0.0, arc=360.0, tag="body"):
        """Gear teeth as blocks on a circle about axis: size is (radial, tangential, along the axis)."""
        f = along(Vector(centre), axis, Y if abs(Vector(axis).normalized().y) < 0.9 else Z)
        for k in range(count):
            a = math.radians(phase + arc * k / count)
            self.g(mat, tag).box(f @ Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((r, 0, 0)), size)
        return self

    def line(self, mat, points, r, tag="soft", segments=10):
        """A round rod or cable along a polyline."""
        pts = [Vector(p) for p in points]
        pts = [p for i, p in enumerate(pts) if i == 0 or (p - pts[i - 1]).length > 1e-5]
        if len(pts) > 1:
            circle = [(r * math.cos(2 * math.pi * k / segments), r * math.sin(2 * math.pi * k / segments)) for k in range(segments)]
            self.g(mat, tag).sweep(pts, circle, X + Vector((0, 0.013, 0.007)))
        return self

    def hull(self, mat, points, mirror=False, tag="body"):
        self.g(mat, tag).hull(points, None, mirror)
        return self

    def seat(self, point, toward, bore, axis=X, reach=None, half=None, mat="gunmetal", foot=1.7):
        """A clevis for a ram's pin at point: two cheeks either side of the eye, their feet run `reach` toward the
        host, and the pin through them. half is the eye's half width (a trunnion ring's, for a tail-mounted ram)."""
        point, toward, axis = Vector(point), Vector(toward).normalized(), Vector(axis).normalized()
        reach = reach or 2.4 * bore
        half = half or 0.62 * bore
        thick = 0.5 * bore
        side = axis.cross(toward).normalized()
        outline = [(1.25 * bore * math.cos(math.radians(a)), 1.25 * bore * math.sin(math.radians(a))) for a in range(90, 271, 30)]
        outline += [(reach, -foot * bore), (reach, foot * bore)]
        for s in (-1, 1):
            frame = Matrix((toward, side, axis)).transposed().to_4x4()
            frame.translation = point + axis * (s * (half + thick / 2) - thick / 2)
            self.g(mat, "seat").prism(frame, outline, thick)
        self.cyl("steel", point, 0.42 * bore, 2 * (half + thick) + 0.5 * bore, axis, 16, "seat")
        return self

    def pocket(self, points, open=None, grow=0.0, mats=None, far=6.0):
        """Cut the box around points out of this link's bodies. `open` (an axis direction) runs the box out of
        the body on that side, so the recess is open there."""
        pts = np.asarray([tuple(p) for p in points], dtype=float)
        lo, hi = pts.min(axis=0) - grow, pts.max(axis=0) + grow
        if open is not None:
            for k in range(3):
                if open[k] > 0.5:
                    hi[k] += far
                elif open[k] < -0.5:
                    lo[k] -= far
        self.cuts.append((mats, lo, hi))
        return lo, hi


def boot(link, mat, pa, na, pb, nb, r_a, r_b, pleats=8, depth=0.22, ref=X, tag="soft", segments=28):
    """A pleated bellows from the ring at pa (leaving along na) to the ring at pb (arriving along nb), in the
    link's rest coordinates. The centre line is a Bezier between the two, and the number of pleats is fixed, so
    they close up where the boot is short and open where it is long."""
    pa, pb, na, nb, ref = Vector(pa), Vector(pb), Vector(na).normalized(), Vector(nb).normalized(), Vector(ref)
    k = (pb - pa).length * 0.4
    c1, c2 = pa + na * k, pb - nb * k
    bm = link.g(mat, tag).bm
    rings, steps = [], pleats * 2
    for i in range(steps + 1):
        t = i / steps
        p = pa * (1 - t) ** 3 + c1 * 3 * t * (1 - t) ** 2 + c2 * 3 * t * t * (1 - t) + pb * t ** 3
        tan = ((c1 - pa) * (1 - t) ** 2 + (c2 - c1) * 2 * t * (1 - t) + (pb - c2) * t * t).normalized()
        e1 = (ref - tan * ref.dot(tan)).normalized()
        e2 = tan.cross(e1)
        r = (r_a + (r_b - r_a) * t) * (1.0 + (depth if i % 2 else 0.0)) * (1.0 if 0 < i < steps else 1.0)
        rings.append([bm.verts.new(p + e1 * r * math.cos(2 * math.pi * j / segments) + e2 * r * math.sin(2 * math.pi * j / segments)) for j in range(segments)])
    for a, b in zip(rings, rings[1:]):
        for j in range(segments):
            bm.faces.new((a[j], a[(j + 1) % segments], b[(j + 1) % segments], b[j]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])


def hose(link, mat, pa, da, pb, db, r, slack=0.35, steps=18, tag="soft"):
    """A hose from pa (leaving along da) to pb (arriving against db), a Bezier whose handles are `slack` of the
    span: it bows more as its ends come together."""
    pa, pb = Vector(pa), Vector(pb)
    k = max((pb - pa).length, 0.2) * slack + 0.08
    c1, c2 = pa + Vector(da).normalized() * k, pb + Vector(db).normalized() * k
    pts = [pa * (1 - t) ** 3 + c1 * 3 * t * (1 - t) ** 2 + c2 * 3 * t * t * (1 - t) + pb * t ** 3 for t in (i / steps for i in range(steps + 1))]
    link.line(mat, pts, r, tag)


class Rig:
    def __init__(self, name, origin=None, lo=0.0, hi=0.0):
        self.name, self.origin, self.lo, self.hi = name, origin or Matrix.Identity(4), lo, hi
        self.root = Link(self, "root")
        self.links, self.fits, self.notes, self.objects, self.clashes = [self.root], {}, [], [], []
        self.rams = []

    def link(self, name, parent=None, pivot=(0, 0, 0), axis=X, angle=0.0):
        link = Link(self, name, parent or self.root, pivot, axis, angle)
        self.links.append(link)
        return link

    def note(self, text):
        self.notes.append(text)

    def drive(self, name, child, a, b, bore, obstacles_a=(), obstacles_b=(), twin=0.0, tail=0.0, boot_=False, toward_a=None, toward_b=None,
              pocket_a=None, pocket_b=None, grow=None, lo=None, hi=None, mat="machine", min_arm=None, shift=0.0, reach_a=None, reach_b=None):
        """A ram across child's hinge, from seat a on child's parent to seat b on child (rest coordinates; either
        may be a list of candidates, and then ramfit.search picks the pair). Draws the ram at the child's angle,
        once or as twins `twin` apart along the axis (`shift` moves the lot along it), a clevis at each end running
        toward_a / toward_b into its host, and cuts a recess from the ram's sweep where pocket_a / pocket_b name
        the side it is open on. Returns the Fit; a ram that does not fit (it, or its twin) is reported and NOT drawn:
        no ram, no clevis, no pocket."""
        parent = child.parent
        ram = ramfit.Ram(bore, tail=tail, min_arm=min_arm)
        lo, hi = self.lo if lo is None else lo, self.hi if hi is None else hi
        many = lambda v: isinstance(v, list)
        pivot, axis = np.array(child.pivot), np.array(child.axis)
        ax = Vector(child.axis)
        offsets = [shift - twin / 2, shift + twin / 2] if twin else [shift]
        first = np.array(ax) * offsets[0]      # the solver sees the ram where it stands: obstacles are not all symmetric
        seats_a = [np.asarray(p, float) + first for p in (a if many(a) else [a])]
        seats_b = [np.asarray(p, float) + first for p in (b if many(b) else [b])]
        if many(a) or many(b):
            found = ramfit.search(pivot, axis, seats_a, seats_b, lo, hi, ram, obstacles_a, obstacles_b)
            fit, text = found.best, found.report()
        else:
            fit = ramfit.fit(pivot, axis, seats_a[0], seats_b[0], lo, hi, ram, obstacles_a, obstacles_b)
            text = fit.report()
        ok = fit.ok
        for dx in offsets[1:]:      # the twin, at its own place
            move = np.array(ax) * (dx - offsets[0])
            other = ramfit.fit(pivot, axis, fit.a + move, fit.b + move, lo, hi, ram, obstacles_a, obstacles_b)
            if not other.ok:
                ok, text = False, text + "; TWIN: " + other.report()
        self.fits[name] = {"fit": fit, "ok": ok, "text": text, "twin": twin, "lo": lo, "hi": hi}
        print(f"RAM {self.name}.{name}: {text}", flush=True)
        if not ok:      # a ram that does not fit is not drawn: a drawn one reads as a working mechanism
            print(f"RAM {self.name}.{name}: NOT DRAWN, no seat pair fits", flush=True)
            return fit
        for dx in offsets:
            move = ax * (dx - offsets[0])
            _draw_ram(parent, fit, child.angle, move, boot_, mat)
            half = (ram.barrel_r * 1.3 + 0.1 * bore) if tail else None
            if toward_a is not None:
                parent.seat(Vector(fit.a) + move, toward_a, bore, ax, half=half, reach=reach_a)
            if toward_b is not None:
                child.seat(Vector(fit.b) + move, toward_b, bore, ax, reach=reach_b)
        grow = 0.35 * bore if grow is None else grow
        for link, frame, open_ in ((parent, "a", pocket_a), (child, "b", pocket_b)):
            if open_ is not None:
                pts = [Vector(p) + ax * (dx - offsets[0]) for p in fit.envelope(frame, grow) for dx in offsets]
                link.pocket(pts, open_)
        return fit

    def linkage(self, name, child, kind, pins, bore, x_rocker, x_coupler, lo=None, hi=None, mat="machine", toward_a=None, reach_a=None):
        """A ram across child's hinge that works through a linkage, for a knee that folds deeper than a ram seated
        on both limbs can follow. `kind` is the ram core's "four_bar" or "bell_crank"; `pins` are its pins as (y, z)
        in rest coordinates: a and rocker on child's parent, c on child, p and d on the rocker. The rocker's twin
        bars stand at +-x_rocker along the axis, the coupler's at +-x_coupler, the ram on the centre plane. The
        loop is the core's (ram.pose at child's angle); ram.fit's gates are run without a clearance oracle and
        their refusal, if any, is reported and the linkage drawn all the same. Returns the core's Fit or None."""
        R = ramcore()
        parent = child.parent
        lo, hi = self.lo if lo is None else lo, self.hi if hi is None else hi
        at = {"a": 0.0, "p": 0.0, "d": 0.0, "rocker": x_rocker, "c": x_coupler}
        m = R.Mechanism(kind, tuple(child.pivot), tuple(child.axis), lo, hi, **{k: (at[k], v[0], v[1]) for k, v in pins.items()})
        ram = R.Ram(bore)
        try:
            fit, ok, text = R.fit(m, ram), True, "fits"
        except R.RamError as refusal:
            fit, ok, text = refusal.fit, False, str(refusal)
        p = R.pose(m, child.angle)
        P, C, eye, Rk = Vector(p.P[0]), Vector(p.C[0]), Vector(p.eye[0]), Vector(m.rocker)
        ax, r = Vector(child.axis), ram.link_r
        for s in (-1, 1):
            off_r, off_c = ax * (s * x_rocker - Rk.dot(ax)), ax * (s * x_coupler - C.dot(ax))
            ends = [(Rk + off_r, P - ax * P.dot(ax) + ax * s * x_rocker, 1.5 * r), (P - ax * P.dot(ax) + ax * s * x_coupler, C + off_c, 1.3 * r)]
            if kind == "bell_crank":
                ends.append((Rk + off_r, eye - ax * eye.dot(ax) + ax * s * x_rocker, 1.5 * r))
            for a_, b_, w in ends:
                u = (b_ - a_).normalized()
                frame = Matrix((u, ax.cross(u), ax)).transposed().to_4x4()
                frame.translation = a_ - ax * 0.5 * r
                n = max((b_ - a_).length, 1e-6)
                outline = [(-w * math.sin(math.radians(k)), w * math.cos(math.radians(k))) for k in range(0, 181, 30)] + [(n + w * math.sin(math.radians(k)), -w * math.cos(math.radians(k))) for k in range(0, 181, 30)]
                parent.g("gunmetal", "link").prism(frame, outline, r)
        span = 2 * max(x_rocker, x_coupler) + 3 * r
        parent.cyl("steel", Rk - ax * Rk.dot(ax), 0.8 * r, span, ax, 14, "link")           # the rocker's axle through the limb
        parent.cyl("steel", P - ax * P.dot(ax), 0.7 * r, span, ax, 14, "link")             # the pin the coupler, the rocker and (four_bar) the ram's eye share
        parent.cyl("steel", C - ax * C.dot(ax), 0.7 * r, 2 * x_coupler + 3 * r, ax, 14, "link")
        length = float(p.L[0])
        closed = fit.closed if fit is not None else ram.back + 0.6 * length + ram.e_b
        barrel = fit.barrel if fit is not None else 0.6 * length
        drawn = type("Drawn", (), {"ram": ram, "axis": tuple(child.axis), "barrel": barrel,
                                   "at": lambda self_, degrees: {"base": Vector(m.a), "eye": eye, "dir": Vector(p.u[0]), "length": length, "extension": length - closed}})()
        _draw_ram(parent, drawn, child.angle, Vector((0, 0, 0)), False, mat)
        if toward_a is not None:
            parent.seat(Vector(m.a), toward_a, bore, ax, reach=reach_a)
        self.fits[name] = {"fit": fit, "ok": ok, "text": f"{kind}: {text}", "twin": 0.0, "lo": lo, "hi": hi, "linkage": kind}
        print(f"RAM {self.name}.{name}: {kind}: {text}; pin to pin {length:.3f} at {child.angle:g} deg", flush=True)
        return fit

    def done(self):
        for link in self.links:
            world = self.origin @ link.T
            made = []
            for (mat, tag), geo in link.geos.items():
                if not len(geo.bm.verts):
                    continue
                obj = geo.to_object(f"{self.name}.{link.name}.{mat}.{tag}", mat, None, 22.0 if mat in ARMOR else 38.0)
                obj.matrix_world = world
                obj["tag"], obj["link"], obj["mat"] = tag, link.name, mat
                made.append(obj)
            for mats, lo, hi in link.cuts:
                cutter = M.Geo()
                cutter.box(Matrix.Translation((lo + hi) / 2), tuple(hi - lo))
                tool = cutter.to_object(f"{self.name}.{link.name}.cut", "frame", None)
                tool.matrix_world = world
                for obj in made:
                    if obj["tag"] == "body" and (mats is None or obj["mat"] in mats):
                        mod = obj.modifiers.new("Pocket", "BOOLEAN")
                        mod.operation, mod.object, mod.solver = "DIFFERENCE", tool, "EXACT"
                        M.bake(obj, 22.0 if obj["mat"] in ARMOR else 38.0)
                bpy.data.objects.remove(tool, do_unlink=True)
            for obj in made:
                if obj["mat"] in ARMOR:
                    mod = obj.modifiers.new("Bevel", "BEVEL")
                    mod.width, mod.segments, mod.limit_method, mod.angle_limit = 0.012, 1, "ANGLE", math.radians(18)
            self.objects += made
            link.geos = {}
        M.update()
        self.clashes = self._clashes()
        return self.objects

    def _clashes(self):
        """Mesh overlaps between each ram (barrel and rod, not its eyes) and every body: the count of crossing
        triangle pairs per (ram object, body object)."""
        deps = bpy.context.evaluated_depsgraph_get()

        def tree(obj):
            bm = bmesh.new()
            bm.from_object(obj, deps)
            bm.transform(obj.matrix_world)
            bmesh.ops.triangulate(bm, faces=bm.faces[:])
            t = BVHTree.FromBMesh(bm, epsilon=0.0)
            bm.free()
            return t

        rams = [o for o in self.objects if o["tag"] == "ram"]
        bodies = [o for o in self.objects if o["tag"] in ("body", "trim")]
        out = []
        if rams:
            body_trees = [(o, tree(o)) for o in bodies]
            for ram in rams:
                rt = tree(ram)
                for body, bt in body_trees:
                    n = len(rt.overlap(bt))
                    if n:
                        out.append((ram.name, body.name, n))
        return out


def _draw_ram(link, fit, angle, offset, booted, mat):
    """The ram of a Fit at an angle, in the parent link's rest coordinates."""
    pose, ram = fit.at(angle), fit.ram
    b, br, rod = ram.bore, ram.barrel_r, ram.rod
    base, eye, u, n = Vector(pose["base"]) + offset, Vector(pose["eye"]) + offset, Vector(pose["dir"]), Vector(fit.axis)
    length, back, barrel = pose["length"], ram.back, max(fit.barrel, 2.0 * b)
    end = back + barrel
    link.lathe(mat, base, u, [(0, back), (br * 1.1, back), (br * 1.1, back + 0.45 * b), (br, back + 0.45 * b), (br, end - 0.7 * b), (br * 1.14, end - 0.7 * b),
                              (br * 1.14, end - 0.12 * b), (rod * 1.5, end), (0, end)], 24, "ram")
    rod_end = max(length - ram.e_b * 0.55, end + 0.02)
    link.lathe("steel", base, u, [(0, end - 0.05), (rod, end - 0.05), (rod, rod_end), (0, rod_end)], 16, "ram")
    if ram.tail > 0:        # a trunnion ring on the barrel and its two stubs
        link.lathe("gunmetal", base, u, [(br, -0.55 * b), (br * 1.3, -0.55 * b), (br * 1.3, 0.55 * b), (br, 0.55 * b)], 24, "eye")
        link.cyl("steel", base, 0.5 * b, 2 * (br * 1.3 + 0.75 * b), n, 16, "eye")
    else:
        link.cyl(mat, base, 1.0 * b, 1.15 * b, n, 20, "eye")
        link.lathe(mat, base, u, [(0, 0.6 * b), (0.75 * b, 0.6 * b), (0.75 * b, back + 0.02), (0, back + 0.02)], 12, "eye")
    link.cyl("gunmetal", eye, 0.95 * b, 1.1 * b, n, 20, "eye")
    link.lathe("gunmetal", base, u, [(0, rod_end - 0.02), (0.7 * b, rod_end - 0.02), (0.7 * b, length - 0.55 * b), (0, length - 0.55 * b)], 12, "eye")
    side = u.cross(n).normalized()
    for z in (back + 0.9 * b, end - 1.3 * b):      # hose ports on the barrel
        link.cyl("steel", base + u * z + side * br * 1.05, 0.22 * b, 0.5 * b, side, 10, "eye")
    if booted and rod_end - end > 0.05:
        pleats, prof = 9, [(rod * 1.3, end)]
        for k in range(pleats * 2 + 1):
            z = end + (rod_end - end) * k / (pleats * 2)
            prof.append((br * 0.98 if k % 2 else rod * 1.55, z))
        prof.append((rod * 1.3, rod_end))
        link.lathe("rubber", base, u, prof, 20, "soft")
    link.rig.rams.append({"length": length, "extension": pose["extension"]})
