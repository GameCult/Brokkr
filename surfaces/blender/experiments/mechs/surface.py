"""Surface detail that sits on and in armor shells made by brokkr_kitbash.shell (mechlib.shell_action): cut-in
features, fasteners and fittings, markings and wear, and a render-only paint. Experiment code over mechlib; nothing
here is a Brokkr action yet.

Everything is authored in the shell object's own frame and conforms to the shell's outer face, which a Skin reads
from the cage under its Subdivision alone (what brokkr_kitbash.cut casts its rays at). A feature takes a Skin and a
frame on it (origin on the surface, z the outward normal, y up or along a path) and queues cutters and geometry;
Skin.commit() places every queued cutter with brokkr_kitbash.cut_many and makes the geometry objects, children of
the shell. Sizes are metres as stated at any Build.to_host.

Tools here that more than one part uses:

  Skin                 the outer face of one shell: hit, nearest, at (a frame where a ray in the component's frame
                       meets it), sub (a frame beside a frame, on the local surface), drape (2D points of a frame's
                       plane laid on the surface, as a Path), sag (how far the surface leaves a frame's plane over a
                       footprint: what a cutter's lift and a liner's depth are sized by), cut, geo, commit.
  Path                 a polyline on the skin with its normals: offset (sideways along the surface), part, frames.
  Skin.creases / Skin.rim / Skin.line / Skin.cutter_line / Skin.path
                       where paths come from: the shell's facet edges, the sides of its outline, a straight run
                       of rays, the centreline of a slab cutter already placed (a panel line).
  along                THE PLACEMENT TOOL (promotion candidate): evenly spaced frames along a crease, a rim side, a
                       panel line or a line, offset sideways on the surface, with end margins. bolt_row, rivet_row,
                       vent_slots, armour_clip, lifting_eye and edge_dings all take its frames.
  liner                the dark pit under a through cut: its rim follows the surface, so no gap shows on a curve.
  strip                a mitred profile swept along a Path with the surface's normals: trims, coamings, bezels.
  decal                a flat 2D curve (text or outlines) cut to a grid and laid on the surface: markings.
  paint / marking_paint   render-only (Cycles) materials matched to concepts 24 and 30.

Parts (each a function with a docstring naming its concept; catalogued by surface_bench.py):

  cut-in     panel_line, inset, hatch, vent_slots, louvre_bank, grille, radiator_bank, access_port, sensor_window
  fittings   bolt_row, rivet_row, lifting_eye, grab_handle, armour_clip, edge_trim
  marks/wear numeral, emblem, edge_dings, scratches

What Brokkr would need to make `along` an action: the shell's outer face readable without toggling modifiers (cut
already evaluates it), a crease run addressable by its index in the sheet (here creases are found again by fold
angle on the subdivided face, and chosen by a point near them), and a place for the fittings to live (today one
joined mesh a material, children of the shell, lost at a shell rebuild)."""
import json
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

import mechlib as M
from paint import mirrored

T = Matrix.Translation
RX = lambda deg: Matrix.Rotation(math.radians(deg), 4, "X")  # noqa: E731
RY = lambda deg: Matrix.Rotation(math.radians(deg), 4, "Y")  # noqa: E731
RZ = lambda deg: Matrix.Rotation(math.radians(deg), 4, "Z")  # noqa: E731


def _frame(point, normal, up):
    """A frame at `point`: z the normal, y the projection of `up`, x = y cross z (core.surface_frame's convention)."""
    z = Vector(normal).normalized()
    y = Vector(up) - z * Vector(up).dot(z)
    if y.length < 1e-5:
        y = Vector((1, 0, 0)) - z * z.x if abs(z.x) < 0.9 else Vector((0, 1, 0)) - z * z.y
    y.normalize()
    x = y.cross(z)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = Vector(point)
    return m


# --- the skin and paths on it -------------------------------------------------------------------------------------

class Path:
    """A polyline on a Skin: points, the outward normal at each, open or closed. Left of travel, seen from outside,
    is normal cross tangent; a rim path runs so that left is into the plate."""

    def __init__(self, skin, points, normals, closed=False):
        self.skin, self.points, self.normals, self.closed = skin, [Vector(p) for p in points], [Vector(n).normalized() for n in normals], closed
        pts = self.points + ([self.points[0]] if closed else [])
        self.acc = [0.0]
        for a, b in zip(pts, pts[1:]):
            self.acc.append(self.acc[-1] + (b - a).length)
        self.length = self.acc[-1]

    def sample(self, s):
        """(point, normal, tangent) at arclength s."""
        n = len(self.points)
        s = s % self.length if self.closed else min(max(s, 0.0), self.length)
        i = max(0, min(len(self.acc) - 2, next((k for k in range(1, len(self.acc)) if self.acc[k] >= s), len(self.acc) - 1) - 1))
        seg = self.acc[i + 1] - self.acc[i]
        f = (s - self.acc[i]) / seg if seg > 1e-9 else 0.0
        a, b = self.points[i], self.points[(i + 1) % n]
        normal = self.normals[i].lerp(self.normals[(i + 1) % n], f)
        return a.lerp(b, f), normal.normalized(), (b - a).normalized()

    def tangent(self, i):
        n = len(self.points)
        a = self.points[(i - 1) % n] if (self.closed or i > 0) else self.points[i]
        b = self.points[(i + 1) % n] if (self.closed or i < n - 1) else self.points[i]
        return (b - a).normalized()

    def offset(self, d):
        """The path moved d sideways along the surface (positive to the left of travel: into the plate on a rim
        path), each point set back on the skin and given the normal of the facet it lands on."""
        points, normals = [], []
        for i, (p, n) in enumerate(zip(self.points, self.normals)):
            q, m = self.skin.nearest(p + n.cross(self.tangent(i)).normalized() * d)
            points.append(q)
            normals.append(m)
        return Path(self.skin, points, normals, self.closed)

    def part(self, f0, f1):
        """The stretch from fraction f0 to f1 of the length."""
        s0, s1 = f0 * self.length, f1 * self.length
        inner = [k for k in range(len(self.points)) if s0 < self.acc[k] < s1]
        a, b = self.sample(s0), self.sample(s1)
        return Path(self.skin, [a[0]] + [self.points[k] for k in inner] + [b[0]], [a[1]] + [self.normals[k] for k in inner] + [b[1]])

    def reversed(self):
        return Path(self.skin, self.points[::-1], self.normals[::-1], self.closed)

    def stations(self, count=None, spacing=None, margin=0.0):
        """Evenly spaced arclengths: `count` of them from margin to length - margin (one: the middle), or as many
        as fit `spacing` apart, centred. A closed path takes no margin and spaces count around the loop."""
        if self.closed:
            count = count or max(1, int(self.length / spacing))
            return [k * self.length / count for k in range(count)]
        span = self.length - 2 * margin
        if span < 0:
            return []
        if count is None:
            count = int(span / spacing) + 1
            margin += (span - (count - 1) * spacing) / 2
            return [margin + k * spacing for k in range(count)]
        return [margin + span / 2] if count == 1 else [margin + k * span / (count - 1) for k in range(count)]

    def frames(self, count=None, spacing=None, margin=0.0):
        """Frames at stations(): z the normal, y along the path."""
        return [_frame(p, n, t) for p, n, t in (self.sample(s) for s in self.stations(count, spacing, margin))]

    def split(self, degrees=35.0):
        """The path broken where it turns more than `degrees` at a point: the sides of an outline."""
        n = len(self.points)
        corners = [i for i in range(n) if (self.closed or 0 < i < n - 1)
                   and (self.points[i] - self.points[i - 1]).normalized().dot((self.points[(i + 1) % n] - self.points[i]).normalized()) < math.cos(math.radians(degrees))]
        if not corners:
            return [self]
        order = list(range(corners[0], n)) + list(range(0, corners[0] + 1)) if self.closed else list(range(n))
        cuts, out, run = set(corners), [], []
        for k, i in enumerate(order):
            run.append(i)
            if i in cuts and len(run) > 1:
                out.append(run)
                run = [i]
        if len(run) > 1:
            out.append(run)
        return [Path(self.skin, [self.points[i] for i in run], [self.normals[i] for i in run]) for run in out]


def _vert_chains(edges):
    """Edges ordered into chains of BMVerts: [(verts, closed)]. A branch point ends a chain."""
    links = {}
    for e in edges:
        a, b = e.verts
        links.setdefault(a, []).append(b)
        links.setdefault(b, []).append(a)
    used, chains = set(), []
    starts = [v for v, n in links.items() if len(n) != 2] + list(links)
    for start in starts:
        for first in links[start]:
            if frozenset((start, first)) in used:
                continue
            chain, prev, here = [start], start, first
            used.add(frozenset((start, first)))
            while True:
                chain.append(here)
                if here is start or len(links[here]) != 2:
                    break
                nxt = [v for v in links[here] if frozenset((here, v)) not in used]
                if not nxt:
                    break
                used.add(frozenset((here, nxt[0])))
                prev, here = here, nxt[0]
            closed = chain[-1] is chain[0] and len(chain) > 3
            chains.append((chain[:-1] if closed else chain, closed))
    return chains


class Skin:
    """The outer face of a plate, in the plate's own frame: a brokkr_kitbash.shell's cage under its Kit Subsurf
    alone, or a massing.plate's own mesh (no Kit Subsurf: the mesh is the face, a Kit Solidify walls it inward).
    Any mesh with a Kit Solidify whose base mesh is its outer face will do. Collects the cutters and the geometry
    features queue on it; commit() writes them."""

    def __init__(self, shell):
        obj = bpy.data.objects[shell] if isinstance(shell, str) else shell
        self.obj, self.name = obj, obj.name
        self.thickness = obj.modifiers["Kit Solidify"].thickness
        self.stretch = M.STRETCH.get(obj.name, Matrix.Identity(3))
        self.mat = next((key for key, mat in M.MATS.items() if obj.data.materials and mat == obj.data.materials[0]), "khaki")
        self.bm = bmesh.new()
        if "Kit Subsurf" in obj.modifiers:
            probe = bpy.data.objects.new(obj.name + ".skin", obj.data)
            bpy.context.scene.collection.objects.link(probe)
            source, mod = obj.modifiers["Kit Subsurf"], probe.modifiers.new("Subsurf", "SUBSURF")
            for prop in source.bl_rna.properties:
                if not prop.is_readonly and prop.identifier not in ("name", "show_viewport", "show_render"):
                    setattr(mod, prop.identifier, getattr(source, prop.identifier))
            M.update()
            mesh = bpy.data.meshes.new_from_object(probe.evaluated_get(bpy.context.evaluated_depsgraph_get()))
            bpy.data.objects.remove(probe, do_unlink=True)
            self.bm.from_mesh(mesh)
            bpy.data.meshes.remove(mesh)
        else:       # a massing.plate: its mesh IS the outer face, walled inward by its Kit Solidify
            self.bm.from_mesh(obj.data)
        self.bm.normal_update()
        self.bm.faces.ensure_lookup_table()
        self.bvh = BVHTree.FromBMesh(self.bm)
        self.cuts, self.geos, self.decals, self.count = [], {}, [], 0

    # -- reading the surface
    def nearest(self, point):
        location, normal, index, _ = self.bvh.find_nearest(Vector(point))
        return location, self.bm.faces[index].normal.copy()

    def hit(self, origin, direction):
        """Where a ray in the shell's frame meets the face, and the outward normal there; None, None on a miss."""
        location, normal, index, _ = self.bvh.ray_cast(Vector(origin), Vector(direction).normalized())
        return (location, self.bm.faces[index].normal.copy()) if location is not None else (None, None)

    def at(self, origin, direction, up=(0, 0, 1), roll=0.0):
        """A frame where a ray given in the component's frame (the frame the shell's sheet was written in) meets
        the skin: y along the projection of `up`, turned `roll` degrees about the normal."""
        location, normal = self.hit(self.stretch @ Vector(origin), self.stretch @ Vector(direction))
        if location is None:
            raise RuntimeError(f"{self.name}: the ray from {tuple(origin)} along {tuple(direction)} misses the shell")
        return _frame(location, normal, self.stretch @ Vector(up)) @ RZ(roll)

    def sub(self, frame, x, y, roll=0.0, z=0.0):
        """A frame at (x, y) of `frame`'s plane, set down on the surface there with that surface's normal and the
        same y; `z` lifts it along its own normal."""
        down = -frame.col[2].xyz
        location, normal = self.hit(frame @ Vector((x, y, 0.3)), down)
        if location is None:
            location, normal = self.nearest(frame @ Vector((x, y, 0.0)))
        return _frame(location + normal * z, normal, frame.col[1].xyz) @ RZ(roll)

    def drape(self, frame, points, closed=False, step=0.03):
        """2D points of a frame's plane laid on the surface along the frame's -z, as a Path with a point every
        `step` at most."""
        pts = list(points) + ([points[0]] if closed else [])
        dense = []
        for a, b in zip(pts, pts[1:]):
            a, b = Vector(a[:2]), Vector(b[:2])
            n = max(1, math.ceil((b - a).length / step))
            dense += [a.lerp(b, k / n) for k in range(n)]
        if not closed:
            dense.append(Vector(pts[-1][:2]))
        subs = [self.sub(frame, p.x, p.y) for p in dense]
        return Path(self, [s.translation for s in subs], [s.col[2].xyz for s in subs], closed)

    def sag(self, frame, width, height, n=5):
        """(lowest, highest) z of the surface, in the frame, over a width x height footprint centred on it."""
        inverse, zs = frame.inverted(), []
        for i in range(n):
            for j in range(n):
                zs.append((inverse @ self.sub(frame, (i / (n - 1) - 0.5) * width, (j / (n - 1) - 0.5) * height).translation).z)
        return min(zs), max(zs)

    # -- paths
    def creases(self, degrees=14.0, shortest=0.15):
        """The facet edges of the face as Paths, longest first: chains of edges whose two faces fold by more than
        `degrees`. Normals are the mean of the two facets, so a frame on the path straddles the fold; offset()
        puts it on one facet."""
        limit = math.radians(degrees)
        edges = [e for e in self.bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > limit]
        paths = [Path(self, [v.co for v in chain], [v.normal for v in chain], closed) for chain, closed in _vert_chains(edges)]
        return sorted((p for p in paths if p.length >= shortest), key=lambda p: -p.length)

    def rim(self, corner=35.0):
        """The sides of the plate's outline as Paths, longest first, each running with the plate on its left."""
        edges = [e for e in self.bm.edges if e.is_boundary]
        paths = []
        for chain, closed in _vert_chains(edges):
            a, b = chain[0], chain[1]
            edge = next(e for e in a.link_edges if e.other_vert(a) is b)
            face = edge.link_faces[0]
            if a.normal.cross(b.co - a.co).dot(face.calc_center_median() - (a.co + b.co) / 2) < 0:
                chain = chain[::-1]
            paths += Path(self, [v.co for v in chain], [v.normal for v in chain], closed).split(corner)
        return sorted(paths, key=lambda p: -p.length)

    def line(self, a, b, direction, step=0.03):
        """A straight run on the face: rays cast along `direction` from points between a and b (the component's
        frame). Rays that miss are left out."""
        a, b, d = self.stretch @ Vector(a), self.stretch @ Vector(b), self.stretch @ Vector(direction)
        n = max(1, math.ceil((b - a).length / step))
        hits = [self.hit(a.lerp(b, k / n), d) for k in range(n + 1)]
        hits = [h for h in hits if h[0] is not None]
        return Path(self, [h[0] for h in hits], [h[1] for h in hits])

    def cutter_line(self, cutter, step=0.03):
        """The centreline of a slab cutter already on the shell (a panel line), as a Path on the uncut face."""
        obj = bpy.data.objects[cutter] if isinstance(cutter, str) else cutter
        length = json.loads(obj["kit_params"])["length"]
        frame = obj.matrix_basis
        return self.drape(frame, [(0, -length / 2), (0, length / 2)], step=step)

    def path(self, where, near=None):
        """A Path from what names it: a Path; "crease" or "rim" (the one whose middle is nearest `near`, a point in
        the component's frame, else the longest); ("crease", k) or ("rim", k) by rank of length; ("cutter", name);
        ("line", a, b, direction)."""
        if isinstance(where, Path):
            return where
        kind, args = (where, ()) if isinstance(where, str) else (where[0], where[1:])
        if kind in ("crease", "rim"):
            paths = self.creases() if kind == "crease" else self.rim()
            if not paths:
                raise RuntimeError(f"{self.name}: no {kind} to follow")
            if args:
                return paths[args[0]]
            if near is not None:
                target = self.stretch @ Vector(near)
                return min(paths, key=lambda p: min((q - target).length for q in p.points))
            return paths[0]
        if kind == "cutter":
            return self.cutter_line(args[0])
        if kind == "line":
            return self.line(*args)
        raise ValueError(f"path: {where!r}")

    # -- writing
    def cut(self, part, frame, **params):
        """Queue a cutter of the cutters kit standing exactly on `frame` (its z the cutter's axis, its y the
        cutter's up). Returns the cutter's name."""
        self.count += 1
        name = f"{self.name}.s{self.count:03d}"
        z = frame.col[2].xyz
        self.cuts.append({"name": name, "part": part, "origin": list(frame.translation + z * 0.12), "direction": list(-z), "up": list(frame.col[1].xyz), "axis": list(z),
                          "params": "; ".join(f"{k}={v:.6g}" for k, v in params.items())})
        return name

    def prune(self):
        """Drop the queued cutters whose ray misses the plate as it stands evaluated (brokkr_kitbash.cut refuses the
        whole call for one miss): a feature queued off the uncut face where a well or a bore has since taken the
        plate away. Returns how many were dropped."""
        M.update()
        tree = BVHTree.FromObject(self.obj, bpy.context.evaluated_depsgraph_get())
        kept = [c for c in self.cuts if tree.ray_cast(Vector(c["origin"]), Vector(c["direction"]).normalized())[0] is not None]
        lost = len(self.cuts) - len(kept)
        self.cuts = kept
        return lost

    def geo(self, mat=None):
        """The Geo of one material; None is the plate's own paint (its _fit twin where there is one)."""
        mat = mat or (self.mat + "_fit" if self.mat + "_fit" in M.MATS else self.mat)
        return self.geos.setdefault(mat, M.Geo())

    def commit(self, smooth=32.0, cut_bevel=0.002):
        """Place every queued cutter (brokkr_kitbash.cut_many, 64 a call), hide the cutters from the render, and
        make the queued geometry: <shell>.fit.<material> and <shell>.mark.<n>, children of the shell.
        The shell's Kit Bevel stands after its Boolean and rounds every cut edge by the rim's width, which folds a
        groove narrower than twice that width into itself (a 12 mm hatch groove, a scratch, a ding, under the
        Seraph's 12 mm rim). So here the Kit Bevel is moved above the Boolean, where it rounds the rim and the
        facet edges only, and the cuts' edges get a bevel of their own, `cut_bevel` wide, after it."""
        for k in range(0, len(self.cuts), 64):
            result = bpy.ops.brokkr_kitbash.cut_many(object_name=self.name, cuts=json.dumps(self.cuts[k:k + 64]))
            if "FINISHED" not in result:
                raise SystemExit(f"surface cuts on {self.name}: {result}")
        for cut in self.cuts:
            bpy.data.objects[cut["name"]].hide_render = True
        mods = self.obj.modifiers
        order = [m.name for m in mods]
        if "Kit Bevel" in order and "Kit Difference" in order:
            if order.index("Kit Bevel") > order.index("Kit Difference"):
                mods.move(order.index("Kit Bevel"), order.index("Kit Difference"))
            fine = mods.get("Surface Bevel") or mods.new("Surface Bevel", "BEVEL")
            fine.width, fine.segments, fine.limit_method, fine.angle_limit = cut_bevel, 1, "ANGLE", math.radians(35)
        made = []
        for mat, geo in self.geos.items():
            if len(geo.bm.verts):
                obj = geo.to_object(f"{self.name}.fit.{mat}", mat, self.obj, smooth)
                if mat in (self.mat, self.mat + "_fit"):
                    mod = obj.modifiers.new("Bevel", "BEVEL")
                    mod.width, mod.segments, mod.limit_method, mod.angle_limit = 0.002, 1, "ANGLE", math.radians(40)
                made.append(obj)
        for obj in self.decals:
            made.append(obj)
        print(f"SURFACE {self.name}: {len(self.cuts)} cutters, {len(made)} objects", flush=True)
        self.cuts, self.geos, self.decals = [], {}, []
        M.update()
        return made


def along(skin, where, count=None, spacing=None, offset=0.0, margin=0.0, part=(0.0, 1.0), near=None, turn=0.0):
    """THE PLACEMENT TOOL. Frames evenly spaced along something on a shell: `where` is what Skin.path takes (a
    crease, a rim side, a panel line's cutter, a line of rays, a Path). `offset` moves the run sideways along the
    surface first (positive: left of travel, into the plate from a rim; the frames then lie flat on the facet they
    land on), `part` keeps a stretch of the length, `margin` holds the ends back, and `count` or `spacing` sets the
    stations (Path.stations). Each frame: origin on the surface, z the normal, y along the run, turned `turn`
    degrees about the normal. A crease-following bolt row is along(skin, "crease", spacing=0.12, offset=0.05);
    evenly spaced vents are along(skin, ("line", a, b, d), count=5, turn=90)."""
    path = skin.path(where, near)
    if part != (0.0, 1.0):
        path = path.part(*part)
    if offset:
        path = path.offset(offset)
    return [f @ RZ(turn) for f in path.frames(count, spacing, margin)]


def strip(geo, path, profile, cap=True):
    """A profile swept along a Path with mitred corners: profile points are (across, out), across to the right of
    travel, out along the surface normal."""
    n = len(path.points)
    rings = []
    for i, (p, normal) in enumerate(zip(path.points, path.normals)):
        t = path.tangent(i)
        prev = path.points[(i - 1) % n] if (path.closed or i > 0) else None
        nxt = path.points[(i + 1) % n] if (path.closed or i < n - 1) else None
        scale = 1.0
        if prev is not None and nxt is not None:
            cos_half = math.sqrt(max(0.0, (1.0 + (p - prev).normalized().dot((nxt - p).normalized())) / 2))
            scale = 1.0 / max(cos_half, 0.5)
        right = t.cross(normal).normalized()
        out = right.cross(t).normalized()
        rings.append([geo.bm.verts.new(p + right * u * scale + out * v) for u, v in profile])
    m = len(profile)
    for i in range(n if path.closed else n - 1):
        r0, r1 = rings[i], rings[(i + 1) % n]
        for j in range(m):
            geo.bm.faces.new((r0[j], r0[(j + 1) % m], r1[(j + 1) % m], r1[j]))
    if cap and not path.closed:
        geo.bm.faces.new(rings[0])
        geo.bm.faces.new(list(reversed(rings[-1])))
    return geo


def _rect(w, h, r=0.0, n=4):
    """A rectangle's outline, counter-clockwise, its corners rounded to radius r by n segments each."""
    if r <= 1e-6:
        return [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]
    out = []
    for cx, cy, a0 in ((w / 2 - r, -h / 2 + r, -90), (w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180)):
        out += [(cx + r * math.cos(math.radians(a0 + 90 * k / n)), cy + r * math.sin(math.radians(a0 + 90 * k / n))) for k in range(n + 1)]
    return out


def liner(skin, frame, outline, depth, mat="pit", grow=0.003):
    """The pit under a through cut: a wall from just under the outer face, following it point by point, down to a
    flat floor `depth` under the lowest point of the opening, in a dark material. `outline` is the opening in the
    frame's plane; the wall stands `grow` outside it, in the plate's own thickness, so it shows only below the
    plate. Returns the floor's z in the frame."""
    geo = skin.geo(mat)
    grown = [(x + grow * (1 if x > 0 else -1), y + grow * (1 if y > 0 else -1)) for x, y in outline]
    path = skin.drape(frame, grown, closed=True, step=0.025)
    inverse = frame.inverted()
    local = [inverse @ p for p in path.points]
    floor = min(p.z for p in local) - depth
    top = [geo.bm.verts.new(frame @ Vector((p.x, p.y, p.z - 0.5 * skin.thickness))) for p in local]
    bottom = [geo.bm.verts.new(frame @ Vector((p.x, p.y, floor))) for p in local]
    n = len(top)
    for i in range(n):
        geo.bm.faces.new((top[i], bottom[i], bottom[(i + 1) % n], top[(i + 1) % n]))
    geo.bm.faces.new(bottom)
    return floor


def _through(skin, part, frame, width, height, **more):
    """Queue a through cutter sized to the curve under it. Returns (lowest, highest) z of the surface over it."""
    low, high = skin.sag(frame, width, height)
    params = {"r": width / 2} if part == "cyl" else {"width": width, "height": height}
    skin.cut(part, frame, depth=skin.thickness * 1.6 - low + 0.004, lift=high + 0.012, **params, **more)
    return low, high


# --- cut-in features ----------------------------------------------------------------------------------------------

def panel_line(skin, where, gap=0.02, depth=None, tolerance=0.0025, near=None, part=(0.0, 1.0)):
    """PANEL LINE (SERAPH, 30.webp: the dark breaks across the pauldron cap and the breast; BREAKER, 24.webp: the
    plate joints). A groove along a path: slab cutters laid end to end, each as long as the path stays straight and
    on one facet within `tolerance`, so a line runs over a crease as two slabs that meet on it. `where` is anything
    Skin.path takes; depth defaults to 0.6 of the wall. Returns the cutters' names (each is itself a path for
    `along`)."""
    path = skin.path(where, near)
    if part != (0.0, 1.0):
        path = path.part(*part)
    depth = depth if depth is not None else 0.6 * skin.thickness
    pts, normals, names, i = path.points, path.normals, [], 0
    while i < len(pts) - 1:
        j = i + 1
        while j + 1 < len(pts):
            chord = (pts[j + 1] - pts[i]).normalized()
            off = max(((pts[k] - pts[i]) - chord * (pts[k] - pts[i]).dot(chord)).length for k in range(i + 1, j + 1))
            if off > tolerance or normals[j + 1].angle(normals[i + 1 if i + 1 < j else j]) > math.radians(5.0):
                break
            j += 1
        a, b = pts[i], pts[j]
        mid, normal = skin.nearest((a + b) / 2)
        names.append(skin.cut("slab", _frame(mid, normal, b - a), gap=gap, length=(b - a).length + gap, depth=depth, lift=0.012 + tolerance))
        i = j
    return names


def inset(skin, frame, size=(0.3, 0.2), depth=None, bolts=True, bolt_r=0.009):
    """INSET PANEL (SERAPH, 30.webp: the two sunk rectangles on the breast's upper facet and the one on the left
    pectoral block). A shallow rectangular recess that does not go through, a bolt in each corner of its floor.
    Returns the floor's frame."""
    depth = depth if depth is not None else 0.6 * skin.thickness
    low, high = skin.sag(frame, *size)
    skin.cut("box", frame, width=size[0], height=size[1], depth=depth, lift=high + 0.01)
    floor = frame @ T((0, 0, -depth))
    if bolts:
        m = 2.4 * bolt_r
        for sx in (-1, 1):
            for sy in (-1, 1):
                skin.geo().cylinder(floor @ T((sx * (size[0] / 2 - m), sy * (size[1] / 2 - m), 0.3 * bolt_r)), bolt_r, 0.6 * bolt_r, 6)
    return floor


def hatch(skin, frame, size=(0.4, 0.3), hinges=2, latches=1, coaming=0.0, gap=0.012, pull=True):
    """RECESSED HATCH (SERAPH, 30.webp, COCKPIT / SENSOR CLUSTER: the small framed door on the gorget's front
    plate; BREAKER, 24.webp: the service doors on the chest). The door is the plate itself inside a groove cut all
    round it, so it follows the plate's curve and facets: hinges (a barrel between two leaves) down its left edge,
    latches (a tongue over the groove on a pivot bolt) down its right, a finger pull sunk beside the latch, and
    with `coaming` a raised frame of that width around the opening."""
    w, h = size
    for a, b in (((-w / 2, -h / 2), (w / 2, -h / 2)), ((w / 2, -h / 2), (w / 2, h / 2)), ((w / 2, h / 2), (-w / 2, h / 2)), ((-w / 2, h / 2), (-w / 2, -h / 2))):
        panel_line(skin, skin.drape(frame, [a, b], step=0.025), gap=gap)
    g, d = skin.geo(), skin.geo("gunmetal")
    for k in range(hinges):
        y = (k + 0.5) / hinges * h - h / 2
        seat = skin.sub(frame, -w / 2, y)
        for sx in (-1, 1):
            g.box(seat @ T((sx * (0.5 * gap + 0.022), 0, 0.003)), (0.04, 0.07, 0.006))
            g.cylinder(seat @ T((sx * (0.5 * gap + 0.028), 0.02 * sx, 0.008)), 0.006, 0.005, 6)
        for j, (y0, y1) in enumerate(((-0.04, -0.015), (-0.012, 0.012), (0.015, 0.04))):
            d.rod(seat @ Vector((0, y0, 0.009)), seat @ Vector((0, y1, 0.009)), 0.0095, 10)
    for k in range(latches):
        y = (k + 0.5) / latches * h - h / 2
        seat = skin.sub(frame, w / 2, y)
        d.box(seat @ T((-0.012, 0, 0.005)), (0.07, 0.028, 0.01))
        d.cylinder(seat @ T((0.014, 0, 0.012)), 0.011, 0.012, 6)
        if pull:
            skin.cut("slot", skin.sub(frame, w / 2 - 0.085, y, roll=90), width=min(0.09, 0.5 * h), height=0.022, depth=0.5 * skin.thickness, lift=0.012)
    if coaming:
        off = 0.5 * gap + 0.5 * coaming + 0.004
        strip(g, skin.drape(frame, _rect(w + 2 * off, h + 2 * off), closed=True, step=0.025), [(-coaming / 2, -0.004), (coaming / 2, -0.004), (coaming / 2, 0.008), (coaming / 2 - 0.004, 0.012), (-coaming / 2 + 0.004, 0.012), (-coaming / 2, 0.008)])


def vent_slots(skin, frames, width=0.16, height=0.03, depth=0.05):
    """VENT SLOTS (SERAPH, 30.webp: the gills cut in the pauldron's outer face and the breast's upper facet;
    BREAKER, 24.webp: the slots under the chest lamps). A round-ended slot through the plate at every frame, long
    across the frame's y (give along(..., turn=90) for slots that lie along the run), each over a dark pit."""
    r = height / 2
    outline = [(width / 2 - r + r * math.cos(math.radians(a)), r * math.sin(math.radians(a))) for a in range(-90, 91, 30)]
    outline += [(-x, -y) for x, y in outline]
    for frame in frames:
        _through(skin, "slot", frame, width, height * 0.999)
        liner(skin, frame, outline, depth)


def louvre_bank(skin, frame, size=(0.4, 0.3), slats=5, tilt=38.0, depth=0.07, mat=None):
    """LOUVRE BANK (SERAPH, 30.webp, LEFT FOREARM ENERGY EMITTER: the framed recess of nine louvres on each side;
    BREAKER, 24.webp: the louvred panels on the hip plates). A rectangular opening through the plate over a pit,
    crossed by `slats` tilted blades just under the face, a thin lip around it."""
    w, h = size
    low, high = _through(skin, "box", frame, w, h)
    liner(skin, frame, _rect(w, h), depth)
    pitch = h / slats
    chord, g = 1.25 * pitch, skin.geo(mat)
    for k in range(slats):
        y = (k + 0.5) * pitch - h / 2
        z = low - 0.6 * skin.thickness - 0.5 * chord * math.sin(math.radians(tilt))
        g.box(frame @ T((0, y, z)) @ RX(-tilt), (w + 0.004, chord, 0.007))
    lip = 0.016
    strip(skin.geo(), skin.drape(frame, _rect(w + lip + 0.006, h + lip + 0.006), closed=True, step=0.025), [(-lip / 2, -0.004), (lip / 2, -0.004), (lip / 2, 0.006), (-lip / 2, 0.006)])


def grille(skin, frame, size=(0.4, 0.3), bars=(9, 0), bar=0.011, depth=0.08, surround=0.03, bolts=True):
    """GRILLE (BREAKER, 24.webp, CHEST WEAPONS: the barred guard in front of each chest lamp; SERAPH, 30.webp: the
    intake under the cockpit). An opening through the plate over a pit, `bars` (upright, level) round bars across
    it just under the face, and a raised surround bolted at its corners."""
    w, h = size
    low, high = _through(skin, "box", frame, w, h)
    liner(skin, frame, _rect(w, h), depth)
    d, z = skin.geo("gunmetal"), low - 0.7 * skin.thickness - bar
    for k in range(bars[0]):
        x = (k + 0.5) / bars[0] * w - w / 2
        d.rod(frame @ Vector((x, -h / 2 - 0.002, z)), frame @ Vector((x, h / 2 + 0.002, z)), bar / 2, 8)
    for k in range(bars[1]):
        y = (k + 0.5) / bars[1] * h - h / 2
        d.rod(frame @ Vector((-w / 2 - 0.002, y, z - bar)), frame @ Vector((w / 2 + 0.002, y, z - bar)), bar / 2, 8)
    if surround:
        off = 0.5 * surround + 0.004
        s = surround / 2
        strip(skin.geo(), skin.drape(frame, _rect(w + 2 * off, h + 2 * off), closed=True, step=0.025), [(-s, -0.004), (s, -0.004), (s, 0.01), (s - 0.005, 0.015), (-s + 0.005, 0.015), (-s, 0.01)])
        if bolts:
            for sx in (-1, 1):
                for sy in (-1, 1):
                    skin.geo().cylinder(skin.sub(frame, sx * (w / 2 + off), sy * (h / 2 + off), z=0.018), 0.008, 0.008, 6)


def radiator_bank(skin, frame, size=(0.4, 0.9), style="seraph", count=None, depth=0.14, surround=0.05):
    """RADIATOR BANK. style "seraph": SERAPH, 30.webp, REAR COOLING ASSEMBLIES: a tall opening with rounded
    corners in a heavy raised surround, in its deep pit `count` (default 5) upright finned tubes, each a pipe
    threaded through a stack of thin fins, on two cross rails. style "breaker": BREAKER, 24.webp, BACK DETAIL
    (RADIATORS AND POWER DISTRIBUTION): a rounded surround standing proud, `count` (default 16) level louvre blades
    across the opening and two upright tie bars behind them."""
    w, h = size
    r = min(w, h) * (0.12 if style == "seraph" else 0.16)
    low, high = _through(skin, "box", frame, w, h)
    floor = liner(skin, frame, _rect(w, h), depth)
    d, m = skin.geo("gunmetal"), skin.geo("machine")
    top = low - 0.7 * skin.thickness
    if style == "seraph":
        count = count or 5
        pitch = w / count
        fin = 0.42 * pitch
        for k in range(count):
            x = (k + 0.5) * pitch - w / 2
            z = top - fin - 0.012
            m.rod(frame @ Vector((x, -h / 2, z)), frame @ Vector((x, h / 2, z)), 0.3 * fin, 10)
            for j in range(int(h / 0.022)):
                y = (j + 0.5) * 0.022 - int(h / 0.022) * 0.011
                d.box(frame @ T((x, y, z)), (2 * fin, 0.006, 2 * fin))
        for y in (-0.3 * h, 0.3 * h):
            d.box(frame @ T((0, y, floor + 0.02)), (w + 0.004, 0.04, 0.04))
    else:
        count = count or 16
        pitch = h / count
        for k in range(count):
            y = (k + 0.5) * pitch - h / 2
            d.box(frame @ T((0, y, top - 0.014)) @ RX(-28), (w + 0.004, 0.72 * pitch, 0.006))
        for x in (-w / 6, w / 6):
            d.box(frame @ T((x, 0, top - 0.045)), (0.02, h + 0.004, 0.02))
    if surround:
        off, s = 0.5 * surround + 0.004, surround / 2
        proud = 0.03 if style == "seraph" else 0.045
        strip(skin.geo(), skin.drape(frame, _rect(w + 2 * off, h + 2 * off, r + off), closed=True, step=0.025),
              [(-s, -0.006), (s, -0.006), (s, 0.6 * proud), (s - 0.012, proud), (-s + 0.008, proud), (-s, proud - 0.008)])
        n = max(2, round(h / 0.22))
        for sx in (-1, 1):
            for k in range(n):
                skin.geo().cylinder(skin.sub(frame, sx * (w / 2 + off), (k + 0.5) / n * h - h / 2, z=proud + 0.003), 0.009, 0.008, 6)


def access_port(skin, frame, r=0.07, bolts=6, depth=None, slot=True):
    """ACCESS PORT (SERAPH, 30.webp: the ringed round mark on the right pectoral and the plugs on the thigh
    plates; BREAKER, 24.webp, HIP JOINT: the bolted cap). A round recess with a cap seated in it (a rim, a raised
    centre, a driver slot) and a ring of `bolts` on the plate around it."""
    depth = depth if depth is not None else 0.6 * skin.thickness
    low, high = skin.sag(frame, 2 * r, 2 * r)
    skin.cut("cyl", frame, r=r, depth=depth, lift=high + 0.01)
    g, floor = skin.geo(), frame @ T((0, 0, -depth))
    g.lathe(floor, [(0.9 * r, 0), (0.9 * r, 0.75 * depth), (0.78 * r, 0.75 * depth), (0.78 * r, 0.45 * depth), (0.5 * r, 0.45 * depth), (0.5 * r, 0.85 * depth), (0, 0.85 * depth)], 32)
    if slot:
        skin.geo("gunmetal").box(floor @ T((0, 0, 0.85 * depth)), (0.7 * r, 0.12 * r, 0.004))
    for k in range(bolts):
        a = 2 * math.pi * (k + 0.5) / bolts
        g.cylinder(skin.sub(frame, 1.42 * r * math.cos(a), 1.42 * r * math.sin(a), z=0.004), 0.16 * r, 0.01, 6)


def sensor_window(skin, frame, size=(0.3, 0.08), shape="slot", eyes=1, glow="amber_eye", bezel=0.018, depth=0.07):
    """SENSOR WINDOW (SERAPH, 30.webp, COCKPIT / SENSOR CLUSTER: the dark face slit with two amber eyes; BREAKER,
    24.webp, COCKPIT DETAIL: the glazed slit, and CHEST WEAPONS: the lit lamp ports). A slot or box through the
    plate over a pit, glazed just under the face, `eyes` lenses behind the glass each with a lit pupil, a raised bezel
    around it."""
    w, h = size
    if "amber_eye" not in M.MATS:
        M.material("amber_eye", (0.02, 0.01, 0.0), 0.0, 0.3, emission=((1.0, 0.32, 0.05), 6.0))
    if shape == "slot":
        rr = h / 2
        outline = [(w / 2 - rr + rr * math.cos(math.radians(a)), rr * math.sin(math.radians(a))) for a in range(-90, 91, 30)]
        outline += [(-x, -y) for x, y in outline]
        low, high = _through(skin, "slot", frame, w, h * 0.999)
    else:
        outline = _rect(w, h)
        low, high = _through(skin, "box", frame, w, h)
    floor = liner(skin, frame, outline, depth)
    z = low - skin.thickness - 0.008
    skin.geo("glass").box(frame @ T((0, 0, z)), (w + 0.004, h + 0.004, 0.004))
    for k in range(eyes):
        x = ((k + 0.5) / eyes - 0.5) * (w - h)
        skin.geo("gunmetal").lathe(frame @ T((x, 0, floor)), [(0.42 * h, 0), (0.42 * h, depth * 0.5), (0.3 * h, depth * 0.5), (0.3 * h, depth * 0.3), (0, depth * 0.3)], 24)
        skin.geo(glow).cylinder(frame @ T((x, 0, z + 0.005)), 0.2 * h, 0.004, 16)        # the lit pupil, on the glass: the pane is opaque to Cycles
    if bezel:
        s = bezel / 2
        grown = [(x + (s + 0.004) * (1 if x > 0 else -1), y * (1 + (2 * s + 0.008) / h)) for x, y in outline] if shape == "slot" else _rect(w + bezel + 0.008, h + bezel + 0.008)
        strip(skin.geo(), skin.drape(frame, grown, closed=True, step=0.02), [(-s, -0.004), (s, -0.004), (s, 0.006), (s - 0.004, 0.01), (-s + 0.004, 0.01), (-s, 0.006)])


# --- fasteners and fittings ---------------------------------------------------------------------------------------

def bolt_row(skin, frames, r=0.012, washer=True, mat=None):
    """BOLT ROW (SERAPH, 30.webp: the heads along the pauldron's shoulder line and at the shield's corners;
    BREAKER, 24.webp: the heads along every plate edge). A hex head on a washer at every frame, standing on the
    frame's normal."""
    g = skin.geo(mat)
    for frame in frames:
        if washer:
            g.cylinder(frame @ T((0, 0, 0.0015)), 1.55 * r, 0.004, 14)
        g.cylinder(frame @ T((0, 0, 0.0035 + 0.35 * r)), r, 0.7 * r, 6)
    return len(frames)


def rivet_row(skin, frames, r=0.008, mat=None):
    """RIVET ROW (BREAKER, 24.webp: the fine dotted seams on the shoulder boxes and shin plates; SERAPH, 30.webp:
    the dots beside the cooling assemblies' frames). A domed head at every frame."""
    g = skin.geo(mat)
    for frame in frames:
        g.lathe(frame @ T((0, 0, -0.001)), [(r, 0), (0.94 * r, 0.3 * r), (0.72 * r, 0.56 * r), (0.4 * r, 0.7 * r), (0, 0.74 * r)], 10)
    return len(frames)


def lifting_eye(skin, frame, size=0.07, mat="gunmetal"):
    """LIFTING EYE (BREAKER, 24.webp: the rings on the shoulder boxes' top corners and the hull roof; SERAPH,
    30.webp: the lugs on the cooling assemblies' caps). A bolted pad on the plate, a neck, and a ring standing in
    the plane of the frame's y and its normal."""
    g = skin.geo(mat)
    g.prism(frame @ T((0, 0, -0.002)), _rect(1.1 * size, 2.0 * size, 0.2 * size, 2), 0.012, 0.004)
    for sy in (-1, 1):
        g.cylinder(frame @ T((0, sy * 0.72 * size, 0.014)), 0.11 * size, 0.008, 6)
    g.box(frame @ T((0, 0, 0.012 + 0.1 * size)), (0.34 * size, 0.5 * size, 0.24 * size))
    centre, ring, tube = 0.012 + 0.62 * size, 0.42 * size, 0.13 * size
    path = [frame @ Vector((0, ring * math.cos(2 * math.pi * k / 20), centre + ring * math.sin(2 * math.pi * k / 20))) for k in range(20)]
    g.sweep(path, [(tube * math.cos(2 * math.pi * k / 8), tube * math.sin(2 * math.pi * k / 8)) for k in range(8)], frame.col[0].xyz, closed=True)


def grab_handle(skin, frame, length=0.3, lift=0.055, r=0.01, mat="gunmetal"):
    """GRAB HANDLE (BREAKER, 24.webp: the rails on the hull roof and beside the cockpit; SERAPH, 30.webp: the bar
    on the missile battery's door). A round bar along the frame's y on two feet, each foot set on the surface
    under it, so the handle spans a curve or a crease."""
    g = skin.geo(mat)
    feet = [skin.sub(frame, 0, s * length / 2) for s in (-1, 1)]
    a, b = feet[0].translation, feet[1].translation
    na, nb = feet[0].col[2].xyz, feet[1].col[2].xyz
    run = (b - a).normalized()
    bend = min(0.4 * lift, 0.2 * length)
    path = [a - na * 0.004, a + na * (lift - bend)]
    path += [a + na * (lift - bend * (1 - math.sin(t))) + run * bend * (1 - math.cos(t)) for t in (math.pi / 6, math.pi / 3)]
    path += [a + na * lift + run * bend, b + nb * lift - run * bend]
    path += [b + nb * (lift - bend * (1 - math.sin(t))) - run * bend * (1 - math.cos(t)) for t in (math.pi / 3, math.pi / 6)]
    path += [b + nb * (lift - bend), b - nb * 0.004]
    g.sweep(path, [(r * math.cos(2 * math.pi * k / 8), r * math.sin(2 * math.pi * k / 8)) for k in range(8)], frame.col[0].xyz)
    for foot in feet:
        g.cylinder(foot @ T((0, 0, 0.004)), 2.3 * r, 0.008, 12)
        g.cylinder(foot @ T((0, 0, 0.012)), 1.5 * r, 0.008, 6)


def armour_clip(skin, frames, width=0.09, reach=0.07, mat=None):
    """ARMOUR CLIP (SERAPH, 30.webp: the tabs that grip the lower edges of the pauldron and thigh plates; BREAKER,
    24.webp: the clamps on the skirt plates' edges). At every frame, which lies on a rim path (along(skin, "rim",
    ...), no offset; its x points off the plate): a strap over the plate's face, hooked over its edge, bolted
    through."""
    g = skin.geo(mat)
    t = skin.thickness
    for frame in frames:
        g.box(frame @ T((-reach / 2 + 0.008, 0, 0.005)), (reach + 0.016, width, 0.012))
        g.box(frame @ T((0.012, 0, -t / 2 - 0.002)), (0.012, width, t + 0.026))
        g.box(frame @ T((-0.006, 0, -t - 0.012)), (0.036, width, 0.01))
        seat = skin.sub(frame, -0.6 * reach, 0)
        g.cylinder(seat @ T((0, 0, 0.016)), 0.012, 0.01, 6)
    return len(frames)


def edge_trim(skin, where, width=0.045, proud=0.012, inset=None, near=None, part=(0.0, 1.0), mat=None):
    """EDGE TRIM (SERAPH, 30.webp: the raised band over the pauldron's shoulder line and the lips on the shin
    plates; BREAKER, 24.webp: the doubled plate edges). A chamfered band lying on the plate along a path, `inset`
    from it (default: just inside a rim's rounded edge; 0 on a crease lays it astride the fold). Returns the Path
    it follows, for a bolt row down its middle."""
    path = skin.path(where, near)
    if part != (0.0, 1.0):
        path = path.part(*part)
    inset = (0.5 * width + 0.014) if inset is None else inset
    if inset:
        path = path.offset(inset)
    s, c = width / 2, min(0.006, 0.4 * proud)
    strip(skin.geo(mat), path, [(-s, -0.004), (s, -0.004), (s, proud - c), (s - c, proud), (-s + c, proud), (-s, proud - c)])
    return path


# --- markings and wear --------------------------------------------------------------------------------------------

FONT = r"C:\Windows\Fonts\bahnschrift.ttf"


def decal(skin, frame, curve, mat="marking", lift=0.0012, grid=0.03):
    """A flat 2D curve (in its own xy, metres, centred) laid on the surface along the frame's -z: filled, cut to a
    `grid` so it bends over a curve or a crease, each vertex set `lift` off the face. Becomes <shell>.mark.<n>.
    It reads left to right from outside the plate on either side of a mech: where the plate's world matrix and the
    frame together reverse handedness (paint.mirrored(): a plate instanced at a negative scale, a frame carried
    through a mirroring to_host or written for the other side), the curve's own x is reversed before it is laid.
    paint_test.py pins that on a mirrored plate."""
    reading = -1.0 if mirrored(skin.obj.matrix_world, frame) else 1.0
    holder = bpy.data.objects.new("decal.tmp", curve)
    bpy.context.scene.collection.objects.link(holder)
    M.update()
    mesh = bpy.data.meshes.new_from_object(holder.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(holder, do_unlink=True)
    bpy.data.curves.remove(curve)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    lo = Vector((min(v.co.x for v in bm.verts), min(v.co.y for v in bm.verts)))
    hi = Vector((max(v.co.x for v in bm.verts), max(v.co.y for v in bm.verts)))
    centre = (lo + hi) / 2
    for axis in (0, 1):
        k = math.ceil(lo[axis] / grid)
        while k * grid < hi[axis]:
            normal = Vector((1, 0, 0)) if axis == 0 else Vector((0, 1, 0))
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=normal * (k * grid), plane_no=normal)
            k += 1
    for v in bm.verts:
        seat = skin.sub(frame, reading * (v.co.x - centre.x), v.co.y - centre.y)
        v.co = seat.translation + seat.col[2].xyz * lift
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    probe = next(iter(bm.faces))
    if probe.normal.dot(frame.col[2].xyz) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.to_mesh(mesh)
    bm.free()
    mesh.name = f"{skin.name}.mark.{len(skin.decals) + skin.count}"
    obj = bpy.data.objects.new(mesh.name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    M.assign(obj, mat)
    obj.parent = skin.obj
    obj.matrix_parent_inverse = Matrix.Identity(4)
    skin.decals.append(obj)
    return obj


def _outlines(name, loops):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions, curve.fill_mode = "2D", "BOTH"
    for loop in loops:
        spline = curve.splines.new("POLY")
        spline.points.add(len(loop) - 1)
        for point, (x, y) in zip(spline.points, loop):
            point.co = (x, y, 0.0, 1.0)
        spline.use_cyclic_u = True
    return curve


def numeral(skin, frame, text="03", height=0.2, mat="marking", font=FONT, spacing=1.0):
    """STENCIL NUMERAL (SERAPH, 30.webp: the 03 on the breast's centre panel and the mark on the left pectoral
    block; BREAKER, 24.webp: the 03 on the hull brow and the left shoulder box; R-3, 26.webp: the 3). Chalk-white
    block numerals painted on the plate, bent with it, worn through by the marking paint."""
    curve = bpy.data.curves.new("numeral", "FONT")
    try:
        curve.font = bpy.data.fonts.load(font, check_existing=True)
    except RuntimeError:
        pass
    curve.body, curve.align_x, curve.align_y, curve.space_character = text, "CENTER", "CENTER", spacing
    curve.size = height / 0.72          # a capital of this face stands 0.72 of the size
    return decal(skin, frame, curve, mat)


def emblem(skin, frame, kind="wings", height=0.3, mat="marking"):
    """UNIT MARK (PALADIN, 27.webp: "triangle", the hollow triangle, point down; SERAPH, 30.webp: "wings", the Union Defense Systems blade between swept wings from the sheet's
    margin; "roundel", the ringed swoosh on the pauldron's front shield; BREAKER, 24.webp and R-3: "shield", an
    emblem shield with a chevron). Painted, bent with the plate."""
    s = height
    if kind == "wings":
        loops = [[(-0.035, -0.5), (0.035, -0.5), (0.05, 0.3), (0, 0.5), (-0.05, 0.3)]]
        for side in (-1, 1):
            for k, (reach, top, drop) in enumerate(((0.52, 0.42, 0.1), (0.4, 0.2, -0.1), (0.27, 0.0, -0.26))):
                x0 = 0.08 + 0.01 * k
                loops.append([(side * x0, drop - 0.06), (side * (x0 + 0.07), drop - 0.1), (side * reach, top), (side * (reach - 0.11), top - 0.04), (side * x0, drop + 0.1)][::side])
    elif kind == "roundel":
        outer = [(0.5 * math.cos(2 * math.pi * k / 40), 0.5 * math.sin(2 * math.pi * k / 40)) for k in range(40)]
        inner = [(0.43 * math.cos(2 * math.pi * k / 40), 0.43 * math.sin(2 * math.pi * k / 40)) for k in range(40)][::-1]
        swoosh = [(-0.3, -0.16), (-0.1, -0.3), (0.14, -0.26), (0.3, -0.08), (0.34, 0.16), (0.22, 0.02), (0.06, -0.08), (-0.1, -0.08), (-0.2, 0.02), (-0.24, 0.2), (-0.1, 0.32), (-0.3, 0.26), (-0.36, 0.06)]
        loops = [outer, inner, swoosh]
    elif kind == "triangle":          # PALADIN, 27.webp: the hollow triangle, point down, on the thigh's shield and the calf block
        outer = [(-0.5, 0.42), (0.5, 0.42), (0.0, -0.5)]
        loops = [outer, [(0.72 * x, 0.72 * (y - 0.11) + 0.11) for x, y in outer][::-1]]
    elif kind == "stag":              # STAG, 37.webp: the stag's head and antlers on the thigh shields and the dorsal cover, one outline
        half = [(0.0, -0.5), (0.07, -0.4), (0.11, -0.08), (0.3, -0.02), (0.31, 0.03), (0.15, 0.06), (0.11, 0.11), (0.2, 0.2), (0.33, 0.26),
                (0.45, 0.2), (0.49, 0.24), (0.38, 0.33), (0.45, 0.47), (0.41, 0.5), (0.33, 0.38), (0.25, 0.48), (0.21, 0.46), (0.27, 0.34),
                (0.17, 0.27), (0.07, 0.17), (0.0, 0.16)]
        loops = [half + [(-x, y) for x, y in reversed(half[1:-1])]]
    else:
        heater = [(-0.4, 0.5), (0.4, 0.5), (0.4, 0.05), (0.26, -0.28), (0, -0.5), (-0.26, -0.28), (-0.4, 0.05)]
        loops = [heater, [(0.86 * x, 0.86 * y + 0.01) for x, y in heater][::-1], [(-0.24, 0.2), (0, -0.02), (0.24, 0.2), (0.24, 0.02), (0, -0.2), (-0.24, 0.02)]]
    return decal(skin, frame, _outlines("emblem", [[(x * s, y * s) for x, y in loop] for loop in loops]), mat)


def edge_dings(skin, where, count=8, size=(0.015, 0.05), seed=1, near=None, part=(0.0, 1.0), bite=None):
    """EDGE DINGS, wear as geometry (SERAPH, 30.webp: the bitten lower edges of the pauldron and the nicked facet
    edges of the breast; BREAKER, 24.webp: the chewed plate corners). Small cutters at random stations of a
    crease or rim side, each rolled and sized at random: on a crease a ding is a short gouge along the fold, on a rim a
    bite out of the plate's edge (`bite`: how far in, 0.017 at least; default 0.017 to 0.03). Seeded."""
    path = skin.path(where, near)
    if part != (0.0, 1.0):
        path = path.part(*part)
    rng = random.Random(seed)
    middle = path.points[len(path.points) // 2]
    on_rim = min(skin.bm.verts, key=lambda v: (v.co - middle).length_squared).is_boundary
    if on_rim:
        path = path.offset(0.006)       # the cutter's ray must meet the plate, inside its rounded edge
    names = []
    for _ in range(count):
        p, n, t = path.sample(rng.uniform(0.04, 0.96) * path.length)
        w, h = rng.uniform(*size), rng.uniform(*size)
        frame = _frame(p, n, t) @ RZ(rng.uniform(-28, 28))
        if on_rim:
            names.append(skin.cut("box", frame, width=2 * ((bite or rng.uniform(0.017, 0.03)) - 0.006), height=h, depth=1.3 * skin.thickness + 0.01, lift=0.02))
        else:
            names.append(skin.cut("slab", _frame(p, n, t) @ RZ(rng.uniform(-14, 14)), gap=0.5 * w, length=1.6 * h, depth=rng.uniform(0.1, 0.25) * skin.thickness, lift=0.03))
    return names


def scratches(skin, frame, area=(0.5, 0.4), count=10, length=(0.06, 0.25), lean=20.0, spread=25.0, seed=1, depth=0.0035):
    """SCRATCHES, wear as geometry (BREAKER, 24.webp: the long pale gouges across the hull brow and shoulder
    boxes; SERAPH, 30.webp: the scores on the shin plates). Hair-fine slab cuts scattered over an area of the
    frame's plane, leaning `lean` degrees from its y give or take `spread`, each on the facet it lands on. Seeded."""
    rng = random.Random(seed)
    names = []
    for _ in range(count):
        seat = skin.sub(frame, rng.uniform(-0.5, 0.5) * area[0], rng.uniform(-0.5, 0.5) * area[1], roll=lean + rng.gauss(0, spread))
        names.append(skin.cut("slab", seat, gap=rng.uniform(0.005, 0.009), length=rng.uniform(*length), depth=depth, lift=0.01))
    return names


# --- paint ----------------------------------------------------------------------------------------------------------

def paint(name, base, chips="dark", wear=1.0, dust=1.0, grime=1.0, scratch=0.5, mud_top=0.0):
    """A painted, used armor paint for Cycles from geometry alone (no UVs, no bake), matched to the concepts: SERAPH
    (30.webp) is a warm grey drab, red over green over blue, lit about (0.20, 0.17, 0.13) linear, peppered with dark
    chips that carry a pale halo, pale rubbed edges, dark runs down its faces and soot in its seams; BREAKER
    (24.webp) is the same drab two stops darker with pale scratches and pale edges. Layers, bottom up: the paint,
    mottled at three scales and faded toward a dusty tan in patches and on faces that look up; rain streaks, noise
    drawn out along the object's z; soot where ambient occlusion is dark; rubbed edges where an inside-out ambient
    occlusion finds a thin convex edge; chips, blobs of a thresholded noise, dense on edges and sparse on faces,
    each bare steel inside a ring of primer (`chips` "dark") or primer alone ("pale"); hairline scratches; mud below
    `mud_top` metres of world height. `wear`, `dust`, `grime` and `scratch` scale their layers."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes["Principled BSDF"]
    coords = nodes.new("ShaderNodeTexCoord")
    geo = nodes.new("ShaderNodeNewGeometry")
    mix, math_ = (lambda a, b, fac, blend="MIX": M._mix(nodes, links, "c", a, b, fac, blend)), (lambda op, a, b=None, clamp=False: M._math(nodes, links, op, a, b, clamp))

    def mapped(scale, rotation=(0.0, 0.0, 0.0)):
        node = nodes.new("ShaderNodeMapping")
        node.inputs["Scale"].default_value, node.inputs["Rotation"].default_value = scale, rotation
        links.new(coords.outputs["Object"], node.inputs["Vector"])
        return node.outputs[0]

    def noise(scale, detail=6.0, rough=0.6, vector=None, distortion=0.0):
        node = nodes.new("ShaderNodeTexNoise")
        node.inputs["Scale"].default_value, node.inputs["Detail"].default_value, node.inputs["Roughness"].default_value = scale, detail, rough
        node.inputs["Distortion"].default_value = distortion
        links.new(vector or coords.outputs["Object"], node.inputs["Vector"])
        return node.outputs[0]

    def ramp(value, lo, hi):
        node = nodes.new("ShaderNodeMapRange")
        node.inputs[1].default_value, node.inputs[2].default_value = lo, hi
        links.new(value, node.inputs[0])
        return node.outputs[0]

    def ao(distance, inside=False):
        node = nodes.new("ShaderNodeAmbientOcclusion")
        node.samples, node.inside, node.only_local = 6, inside, inside
        node.inputs["Distance"].default_value = distance
        return node.outputs["AO"]

    grey = sum(base) / 3
    tan = tuple(min(1.0, 0.55 * c + 0.45 * g) for c, g in zip(base, (1.5 * grey * 1.08, 1.5 * grey, 1.5 * grey * 0.84)))
    soot, steel, primer = (0.012, 0.011, 0.009), (0.02, 0.019, 0.018), tuple(min(1.0, 2.6 * grey * k) for k in (1.05, 1.0, 0.9))
    blotch, mid, grain = noise(1.1, 4.0), noise(5.5, 6.0, 0.65), noise(60.0, 3.0)
    color = mix(tuple(c * 0.6 for c in base), tuple(min(1.0, c * 1.3) for c in base), ramp(blotch, 0.3, 0.7))
    color = mix(color, tuple(c * 0.5 for c in base), math_("MULTIPLY", ramp(noise(9.0, 6.0, 0.7), 0.52, 0.72), 0.5))
    color = mix(color, tan, math_("MULTIPLY", ramp(mid, 0.45, 0.8), 0.45 * dust, clamp=True))
    up = nodes.new("ShaderNodeSeparateXYZ")
    links.new(geo.outputs["True Normal"], up.inputs[0])
    color = mix(color, tan, math_("MULTIPLY", math_("MULTIPLY", ramp(up.outputs["Z"], 0.35, 1.0), ramp(noise(3.0, 5.0), 0.3, 0.7)), 0.5 * dust, clamp=True))
    color = mix(color, tuple(c * 0.55 for c in base), math_("MULTIPLY", ramp(grain, 0.5, 0.75), 0.25))               # the paint's own grain
    streak = math_("MULTIPLY", ramp(noise(1.0, 5.0, 0.7, mapped((11.0, 11.0, 0.7))), 0.5, 0.78), ramp(noise(2.2, 3.0), 0.35, 0.65))
    color = mix(color, soot, math_("MULTIPLY", streak, 0.8 * grime, clamp=True))
    cavity = math_("MULTIPLY", ramp(ao(0.14), 0.9, 0.4), math_("ADD", 0.45, ramp(mid, 0.2, 0.8)), clamp=True)
    color = mix(color, soot, math_("MULTIPLY", cavity, 0.85 * grime, clamp=True))
    bevel = nodes.new("ShaderNodeBevel")
    bevel.samples, bevel.inputs["Radius"].default_value = 4, 0.012
    dot = nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    links.new(bevel.outputs["Normal"], dot.inputs[0])
    links.new(geo.outputs["Normal"], dot.inputs[1])
    edge = math_("MAXIMUM", ramp(ao(0.006, inside=True), 0.97, 0.6), ramp(dot.outputs["Value"], 0.999, 0.97))
    edge = math_("MULTIPLY", edge, ramp(ao(0.1), 0.55, 0.9), clamp=True)                                               # not in a seam
    rub = math_("MULTIPLY", math_("MULTIPLY", edge, ramp(noise(26.0, 4.0, 0.7), 0.38, 0.66)), 0.75 * wear, clamp=True)
    color = mix(color, primer, rub)
    field = noise(31.0, 2.5, 0.55, distortion=1.4)
    where = math_("ADD", math_("MULTIPLY", edge, 0.16), math_("MULTIPLY", ramp(noise(2.6, 3.0), 0.35, 0.75), 0.13), clamp=True)   # how far the threshold drops: edges first, then patches of the face
    level = math_("SUBTRACT", 0.72, math_("MULTIPLY", where, wear))
    halo = ramp(math_("SUBTRACT", field, level), -0.012, 0.0)
    core = ramp(math_("SUBTRACT", field, level), 0.012, 0.02)
    color = mix(color, primer, math_("MULTIPLY", halo, 0.85, clamp=True))
    if chips == "dark":
        color = mix(color, steel, core)
    lines = None
    for k, turn in enumerate((0.5, 1.9, 2.7)):
        line = ramp(noise(1.6, 2.0, 0.5, mapped((3.0 + k, 170.0, 3.0), (0.3 * k, 0.2, turn))), 0.71, 0.73)
        lines = line if lines is None else math_("MAXIMUM", lines, line)
    lines = math_("MULTIPLY", math_("MULTIPLY", lines, ramp(noise(1.7, 2.0), 0.4, 0.7)), scratch, clamp=True)
    color = mix(color, steel if chips == "dark" else primer, lines)
    bare = math_("MAXIMUM", core, 0.0) if chips == "dark" else math_("MULTIPLY", core, 0.0)
    rough = math_("ADD", 0.66, math_("MULTIPLY", cavity, 0.2))
    rough = math_("SUBTRACT", rough, math_("MULTIPLY", bare, 0.22))
    rough = math_("ADD", rough, math_("MULTIPLY", ramp(mid, 0.3, 0.7), 0.1), clamp=True)
    metal = math_("MULTIPLY", bare, 0.7)
    if mud_top > 0:
        height = nodes.new("ShaderNodeSeparateXYZ")
        links.new(geo.outputs["Position"], height.inputs[0])
        mud = math_("MULTIPLY", math_("MULTIPLY", ramp(height.outputs["Z"], mud_top, 0.05), ramp(mid, 0.2, 0.8)), 0.85, clamp=True)
        color = mix(color, (0.07, 0.055, 0.04), mud)
        metal = math_("MULTIPLY", metal, math_("SUBTRACT", 1.0, mud))
    links.new(color, bsdf.inputs["Base Color"])
    links.new(metal, bsdf.inputs["Metallic"])
    links.new(rough, bsdf.inputs["Roughness"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = 0.35, 0.004
    relief = math_("ADD", math_("MULTIPLY", grain, 0.35), math_("MULTIPLY", math_("ADD", halo, core), -0.9))
    links.new(math_("ADD", relief, math_("MULTIPLY", lines, -0.6)), bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mat.diffuse_color = (*base, 1.0)
    M.MATS[name] = mat
    return mat


def marking_paint(name="marking", color=(0.62, 0.6, 0.54), worn=0.5):
    """Stencil paint for decals (Cycles): chalk white, blotched, and worn through to the plate under it where a
    noise passes a threshold, the more the higher `worn` (0 to 1): SERAPH's 03 is about half gone."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes["Principled BSDF"]
    coords = nodes.new("ShaderNodeTexCoord")

    def noise(scale, detail, distortion=0.0):
        node = nodes.new("ShaderNodeTexNoise")
        node.inputs["Scale"].default_value, node.inputs["Detail"].default_value, node.inputs["Distortion"].default_value = scale, detail, distortion
        links.new(coords.outputs["Object"], node.inputs["Vector"])
        return node.outputs[0]

    def ramp(value, lo, hi):
        node = nodes.new("ShaderNodeMapRange")
        node.inputs[1].default_value, node.inputs[2].default_value = lo, hi
        links.new(value, node.inputs[0])
        return node.outputs[0]

    links.new(M._mix(nodes, links, "c", tuple(c * 0.6 for c in color), color, ramp(noise(9.0, 4.0), 0.3, 0.7)), bsdf.inputs["Base Color"])
    fine, patch = 0.68 - 0.24 * worn, 0.8 - 0.36 * worn
    gone = M._math(nodes, links, "MAXIMUM", ramp(noise(34.0, 3.0, 1.2), fine, fine + 0.02), ramp(noise(5.0, 5.0), patch, patch + 0.04))
    links.new(M._math(nodes, links, "SUBTRACT", 1.0, gone, clamp=True), bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = 0.8
    mat.diffuse_color = (*color, 1.0)
    M.MATS[name] = mat
    return mat


def materials():
    """The paints and the pit this module's parts use, made once a session after mechlib.setup()."""
    if "drab" in M.MATS:
        return
    paint("drab", (0.072, 0.061, 0.046))
    paint("drab_fit", (0.072, 0.061, 0.046), wear=0.3)                            # the same paint on fittings: a small part is all edge                                             # SERAPH, 30.webp
    paint("drab_dark", (0.04, 0.036, 0.027), chips="pale", scratch=1.0, wear=1.2)
    paint("drab_dark_fit", (0.04, 0.036, 0.027), chips="pale", wear=0.3)    # BREAKER, 24.webp
    marking_paint("marking")
    marking_paint("marking_fresh", worn=0.12)
    M.material("pit", (0.006, 0.006, 0.006), 0.0, 0.9)
