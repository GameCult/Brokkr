"""Body plans beyond the biped: a legged hull and a dorsal chain as kit parts, every joint one axis with a kit
joint record, rams seated by ram core across any of them. Runs inside Blender beside mechlib. First built for
MANTICORE (manticore.py), a quadruped with a scorpion's tail; kept apart from skeleton.py and mechlib.lay, which
assume two legs under a pelvis, so the next quadruped, hexapod or tailed build reuses it.

The kit (gen_kit.py) holds the two parts this needs:
  hull_frame   the root: a keel with four corner slewing pivots facing down (hip_fl, hip_fr, hip_bl, hip_br),
               a dorsal slewing pivot facing up (dorsal), two belly pivots facing down (arm_l, arm_r). Every one
               is a `pivot` socket, so the yaw of what turns on it is a revolute joint with a record.
  coxa         a slewing bearing's turning race carrying a clevis: the yaw on a hull pivot and the next pitch.

Tools (used by manticore.py; each takes and returns kit parts):

  record(obj, mechanism, lo, hi, axis, toward)   brokkr_kitbash.joint: limits about the pose it stands at, positive
                       in the sense that turns the part's own `axis` toward a world direction
  chain(tag, parent, socket, ring_r, coxa, links, points, end=None)   a run of one-axis joints from a pivot: a coxa
                       (yaw) then a link per segment (pitch), each aimed at the next point; `end` a part on the
                       last clevis (a wrist). Returns the parts root first.
  leg(tag, hull, socket, ...)   a chain of coxa, femur and tibia aimed at hip/knee/ankle and planted by
                       brokkr_kitbash.reach so its ankle pin stands at a height (the foot's drop)
  closed_shells(objs, into)     the closed islands of objects' evaluated meshes in a frame: what ram.Signed reads
  hinge_ram(name, parent, child, bore, seats_a, seats_b, lo, hi, avoid)   a direct ram across the child's pin,
                       seated by ram core's search over two seat grids (parent's rest frame), its clearance gate
                       reading the closed shells of `avoid` (part -> (body, objects)) over the joint's whole range.
                       Returns a Ram entry (record kept on the child as JSON `ram_<name>`) or None.
  linkage_ram(name, child, bore, kind, seats_w, avoid)   the same through ram core's four_bar or bell_crank, for a
                       joint whose range is past a direct ram's; seats in the world at the standing pose
  draw_rams(entries)            each ram (and linkage) drawn from its record at the child's roll as it stands; old
                       drawings removed
  free_cage(name, verts, faces, creases, corners, host, mat, thickness)   brokkr_kitbash.shell on a free cage, its
                       poles found from the faces; returns (object, stats: verts, faces, crease share, poles)
  frozen(before) / part(name, fn)   freeze what a step made (brokkr_kitbash.freeze), as chimera.py does
"""
import json
import math
import time

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

import mechlib as M

Z = Vector((0, 0, 1))
_RAM = None


def ramcore():
    global _RAM
    if _RAM is None:
        from brokkr_kitbash import ram
        _RAM = ram
    return _RAM


# --- joints ------------------------------------------------------------------------------------------------------

def record(obj, mechanism, lo, hi, axis=(0, 0, 1), toward=(0, 1, 0)):
    """State a joint record (brokkr_kitbash.joint) with limits lo..hi degrees about the roll it stands at, counted
    positive where the part's own `axis` turns toward the world direction `toward`. Returns the sense (+1 / -1) and
    stores the authored range on the object (bp_range: [lo, hi, sense, rest])."""
    roll = float(obj["kit_roll"])
    before = (obj.matrix_world.to_3x3() @ Vector(axis)).dot(Vector(toward))
    M.reroll(obj, roll + 1.0)
    sense = 1.0 if (obj.matrix_world.to_3x3() @ Vector(axis)).dot(Vector(toward)) > before else -1.0
    M.reroll(obj, roll)
    a, b = sorted((roll + sense * lo, roll + sense * hi))
    if "FINISHED" not in bpy.ops.brokkr_kitbash.joint(object_name=obj.name, record=json.dumps({"limits": [a, b], "mechanism": mechanism})):
        raise SystemExit(f"joint record refused on {obj.name}")
    obj["bp_range"] = [lo, hi, sense, roll]
    return sense


def pose(obj, angle):
    """Turn a recorded joint to `angle` degrees from its authored rest, in its authored sense."""
    lo, hi, sense, rest = obj["bp_range"]
    angle = max(lo, min(hi, angle))
    M.reroll(obj, rest + sense * angle)


def limits(obj):
    lo, hi, sense, rest = obj["bp_range"]
    a, b = sorted((rest + sense * lo, rest + sense * hi))
    return a, b


def chain(tag, parent, socket, ring_r, coxa, links, points, end=None, mat="machine", yaw_axis=(0, 1, 0)):
    """coxa (drop, width, depth, pin_r) on parent's pivot `socket`, its yaw set so its own +y runs toward the
    horizontal of points[1] - points[0]; links [(length, width, depth)], link k aimed from points[k] to points[k+1]
    (the points are the pins: points[0] the coxa's clevis). `end` (part, name, params) goes on the last clevis by
    its tongue. Lengths are taken from the points where a link's length is None."""
    drop, w, d, pin = coxa
    cx = M.attach(M.place("coxa", f"{tag}.Coxa", mat=mat, ring_r=ring_r, drop=drop, width=w, depth=d, pin_r=pin), "base", parent, socket)
    flat = Vector(points[1]) - Vector(points[0])
    flat.z = 0
    if flat.length > 1e-6:
        M.aim_roll(cx, yaw_axis, flat)
    out, host = [cx], cx
    for k, (L, lw, ld) in enumerate(links):
        a, b = Vector(points[k]), Vector(points[k + 1])
        ln = M.attach(M.place("link", f"{tag}.S{k + 1}", mat=mat, length=L or (b - a).length, width=lw, depth=ld, pin_r=pin), "tongue", host, "clevis")
        M.aim_roll(ln, (0, 0, 1), b - a)
        out.append(ln)
        host = ln
    if end:
        part, name, params = end
        out.append(M.attach(M.place(part, f"{tag}.{name}", mat=mat, **params), "tongue", host, "clevis"))
    return out


def leg(tag, hull, socket, ring_r, coxa, links, hip, knee, ankle, ankle_z):
    """A leg: coxa (yaw), femur, tibia aimed at the marks, then the knee re-solved (brokkr_kitbash.reach on the
    tibia's clevis) so the ankle pin stands at ankle_z."""
    parts = chain(tag, hull, socket, ring_r, coxa, links, [hip, knee, ankle])
    tib = parts[-1]
    bpy.ops.brokkr_kitbash.reach(object_name=tib.name, socket="clevis", height=ankle_z, direction_x=0.0, direction_y=0.0, direction_z=1.0)
    M.update()
    miss = abs(M.sockets(tib)["clevis"].translation.z - ankle_z)
    print(f"PLANT {tag}: tibia roll {float(tib['kit_roll']):.1f}, ankle miss {miss:.4f}", flush=True)
    return parts


# --- rams by ram core --------------------------------------------------------------------------------------------

def closed_shells(objs, into):
    """The closed islands of the objects' evaluated meshes, vertices carried into the frame `into` (a 4x4 taking
    world to the body's rest frame): [(verts (N, 3), faces)]."""
    dg = bpy.context.evaluated_depsgraph_get()
    out = []
    for o in objs:
        if o.type != "MESH" or o.hide_render:
            continue
        bm = bmesh.new()
        bm.from_object(o, dg)
        bm.transform(into @ o.matrix_world)
        bm.faces.ensure_lookup_table()
        seen = set()
        for start in bm.faces:
            if start.index in seen:
                continue
            island, stack = [], [start]
            seen.add(start.index)
            while stack:
                f = stack.pop()
                island.append(f)
                for e in f.edges:
                    for g in e.link_faces:
                        if g.index not in seen:
                            seen.add(g.index)
                            stack.append(g)
            edges = {e for f in island for e in f.edges}
            if any(len(e.link_faces) != 2 for e in edges):
                continue
            verts = {}
            faces = [[verts.setdefault(v.index, (len(verts), v.co.copy()))[0] for v in f.verts] for f in island]
            vs = [None] * len(verts)
            for i, co in verts.values():
                vs[i] = list(co)
            out.append((np.array(vs), faces))
        bm.free()
    return out


def hinge(child):
    """(pivot, axis, rest0) of a child's pin in its parent's frame: rest0 is the child's frame at roll 0."""
    sock = M.local_sockets(child.parent)[child["kit_parent_socket"]]
    own = M.local_sockets(child)[child["kit_socket"]]
    rest0 = sock @ M.FLIP @ own.inverted()
    return sock.translation.copy(), (sock.to_3x3() @ Z).normalized(), rest0


def parent_seats(L, d, back=(0.7, 0.85, 1.0), h=(0.06, 0.15, 0.25), sides=(-1, 1)):
    """Ram base seats on a link whose next pin is its clevis at z = L: `back` shares of L behind the pin, `h`
    proud of its face (half depth d/2), either side."""
    return [(0.0, s * (0.5 * d + hh), L * (1.0 - b)) for s in sides for b in back for hh in h]


def child_seats(d, radii=(0.4, 0.55, 0.7), angles=(40, 55, 70, 85, 100), sides=(-1, 1), z0=0.0):
    """Ram eye seats on a part hinged at its origin (z along it): polar about the pin, `angles` off its axis
    toward either face, kept off the body (half depth d/2)."""
    out = []
    for s in sides:
        for r in radii:
            for a in angles:
                y, z = r * math.sin(math.radians(a)), r * math.cos(math.radians(a))
                if y > 0.5 * d + 0.05:
                    out.append((0.0, s * y, z0 + z))
    return out


class RamEntry:
    def __init__(self, name, parent, child, fit, ram):
        self.name, self.parent, self.child, self.fit, self.ram = name, parent, child, fit, ram
        self.objects = []


def hinge_ram(name, child, bore, seats_a, seats_b, avoid, zone=3.0, scales=(1.0, 0.85, 0.7), min_arm=None, tail=0.0, offsets=(0.0,), steps=13):
    """A direct ram across `child`'s pin, base on its parent, eye on the child. seats_a are points in the parent's
    frame; seats_b in the child's own frame (taken to the parent's at roll 0). avoid: {part: ("parent"|"child",
    [objects])}, the shells the barrel and rod keep clear of over the joint's whole recorded range; within `zone`
    bores of its own pins a member may stand beside (never in) the part its clevis seats on. The record is kept on
    the child (ram_<name>). A bore that finds no seat is retried slimmer; a ram that finds none is reported, not
    drawn."""
    ram = ramcore()
    parent = child.parent
    pivot, axis, rest0 = hinge(child)
    lo, hi = limits(child)
    M.update()
    world_to_parent = parent.matrix_world.inverted()
    world_to_child_rest = rest0 @ child.matrix_world.inverted()   # a child's object carried back to roll 0, in the parent's frame
    shells, parts = {}, {}
    for part, (body, objs) in avoid.items():
        shells[part] = closed_shells(objs, world_to_parent if body == "parent" else world_to_child_rest)
        parts[part] = body
    near_a = [p for p, b in parts.items() if b == "parent"]
    near_b = [p for p, b in parts.items() if b == "child"]
    sb = [list(rest0 @ Vector(p)) for p in seats_b]
    sa = [list(Vector(p)) for p in seats_a]
    found, body = None, None
    for k in scales:
        body = ram.Ram(bore * k, min_arm=min_arm, tail=tail * bore * k)
        oracle = ram.Signed(shells, cap=body.reach())

        def world(m, body=body, oracle=oracle):
            r = min(zone * body.bore, 0.45 * float(np.linalg.norm(m.b - m.a)))
            touch = {member: [(p, "a", r, 0.0) for p in near_a] + [(p, "b", r, 0.0) for p in near_b] for member in ("barrel", "rod")}
            return parts, touch, oracle
        found = ram.search("direct", {"pivot": list(pivot), "axis": list(axis), "lo": lo, "hi": hi, "offsets": tuple(offsets)}, body, {"a": sa, "b": sb}, world=world, steps=steps)
        print(f"RAM {name} bore {body.bore:.3f} over {lo:.1f}..{hi:.1f}: {found.report()}", flush=True)
        if found.found:
            break
    if not found.found:
        return None
    child[f"ram_{name}"] = json.dumps(ram.record(found.best.m, body))
    return RamEntry(name, parent, child, found.best, body)


def linkage_ram(name, child, bore, kind, seats_w, avoid, zone=3.0, scales=(1.0, 0.85), min_arm=None, offsets=(0.0,), steps=13, limit=20000):
    """A ram driving `child`'s pin through a linkage (ram core's "four_bar" or "bell_crank": a rocker pinned on the
    parent, a coupler from the rocker to the child), for a joint whose range is past what a direct ram turns.
    seats_w are in the world at the pose the joint stands at: {"a": base pins, "rocker": rocker pivots, "c": child
    pins, "link": (lo, hi, n) rocker lengths, "d": (lo, hi, n) crank arm radii (bell_crank)}, searched by ram core;
    or one designed linkage, {"a", "rocker", "p", "c"} (and "d" for a bell crank) points, checked by ram core's
    gates as it stands (a grid rarely finds a four-bar for a range of 150 degrees; a design does). The clearance gate
    reads the closed shells of `avoid` (part -> ("parent"|"child", objects)) over the whole recorded range, every
    member near its own pins only within `zone` bores. Returns a RamEntry (record on the child, ram_<name>) or None."""
    ram = ramcore()
    parent = child.parent
    pivot, axis, rest0 = hinge(child)
    lo, hi = limits(child)
    M.update()
    to_parent = parent.matrix_world.inverted()
    child_rest = rest0 @ child.matrix_world.inverted()
    shells, parts = {}, {}
    for part, (body, objs) in avoid.items():
        shells[part] = closed_shells(objs, to_parent if body == "parent" or "p" in seats_w else child_rest)
        parts[part] = body
    rest = 0.0
    if "p" in seats_w:      # one designed linkage: its pins, not a grid, all at the standing pose, which is its rest
        rest = float(child["kit_roll"])
        lo, hi = lo - rest, hi - rest
        pins = {k: np.array(list(to_parent @ Vector(seats_w[k]))) for k in ("a", "rocker", "p", "c")}
        pins["d"] = pins["p"] if kind == "four_bar" else np.array(list(to_parent @ Vector(seats_w["d"])))
    else:
        seats = {"a": [list(to_parent @ Vector(p)) for p in seats_w["a"]], "rocker": [list(to_parent @ Vector(p)) for p in seats_w["rocker"]],
                 "c": [list(child_rest @ Vector(p)) for p in seats_w["c"]], "link": seats_w["link"]}
        if kind == "bell_crank":
            seats["d"] = seats_w["d"]
    near = {b: [p for p, bb in parts.items() if bb == b] for b in ("parent", "child")}
    found = body = None
    for k in scales:
        body = ram.Ram(bore * k, min_arm=min_arm)
        oracle = ram.Signed(shells, cap=body.reach())

        def world(m, body=body, oracle=oracle):
            if kind != "direct" and "rocker" not in parts:
                # the rocker's and the coupler's own parts: the retaining caps on their pins' outer ends (at the
                # rocker's pivot and at p), outside the bars along the axis; built here because they ride bodies
                # that exist only in the linkage
                n_ = np.asarray(m.axis, float)
                out_ = 3.0 * body.link_r + 0.03
                for part_, at in (("rocker", m.rocker), ("coupler", m.p)):
                    shells[part_] = [_cap(np.asarray(at, float) + n_ * out_, n_, 0.6 * body.bore, 0.04)]
                    parts[part_] = part_
                oracle_ = ram.Signed(shells, cap=body.reach())
            else:
                oracle_ = oracle
            def span(u, v):
                return float(np.linalg.norm(np.asarray(u) - np.asarray(v)))
            members = {"barrel": ("a", span(m.a, m.d)), "rod": ("a", span(m.a, m.d)), "rocker": ("rocker", span(m.rocker, m.p)),
                       "coupler": ("c", span(m.p, m.c))}
            if kind == "bell_crank":
                members["rocker arm"] = ("rocker", span(m.rocker, m.d))
            touch = {}
            for member, (pin, length) in members.items():
                r = min(zone * body.bore, 0.45 * length)
                own = "child" if pin == "c" else "parent"
                touch[member] = [(p, pin, r, 0.0) for p in near[own]]
            return parts, touch, oracle_
        hinge_ = {"pivot": list(pivot), "axis": list(axis), "lo": lo, "hi": hi, "offsets": tuple(offsets)}
        if "p" in seats_w:
            from dataclasses import replace
            try:
                m = ram.Mechanism(kind, np.array(list(pivot)), np.array(list(axis)), lo, hi, offsets=tuple(offsets), **pins)
                parts_, touch, oracle_ = world(m)
                f = ram._fit(replace(m, parts=parts_, touch=touch), body, steps, oracle_, None)
            except ram.RamError as refusal:
                print(f"RAM {name} ({kind}, designed) bore {body.bore:.3f} over {lo:.1f}..{hi:.1f}: refused: {refusal}", flush=True)
                continue
            print(f"RAM {name} ({kind}, designed) bore {body.bore:.3f} over {lo:.1f}..{hi:.1f}: {f.report()}", flush=True)
            found = (f, f.ok)
        else:
            s_ = ram.search(kind, hinge_, body, seats, world=world, steps=steps, limit=limit)
            print(f"RAM {name} ({kind}) bore {body.bore:.3f} over {lo:.1f}..{hi:.1f}: {s_.report()}", flush=True)
            found = (s_.best, s_.found)
        if found[1]:
            break
    if not found or not found[1]:
        return None
    child[f"ram_{name}"] = json.dumps(ram.record(found[0].m, body))
    e = RamEntry(name, parent, child, found[0], body)
    e.kind, e.rest = kind, rest
    return e


def _cap(centre, n, r, t, k=12):
    """A closed disc (verts, faces): a pin's retaining cap, `t` thick along n."""
    n = n / np.linalg.norm(n)
    u = np.cross(n, [0.31, 0.53, 0.79])
    u /= np.linalg.norm(u)
    w = np.cross(n, u)
    ring = [centre + r * (math.cos(2 * math.pi * i / k) * u + math.sin(2 * math.pi * i / k) * w) for i in range(k)]
    verts = np.array([q - n * t / 2 for q in ring] + [q + n * t / 2 for q in ring])
    faces = [list(range(k))[::-1], list(range(k, 2 * k))] + [[i, (i + 1) % k, k + (i + 1) % k, k + i] for i in range(k)]
    return verts, faces


def draw_linkage(entry, mat="machine"):
    """A linkage ram at its child's roll, as objects parented to the parent: the ram (barrel, rod, eyes) from a to
    d, the rocker's plates from its pivot to p (and d), the coupler's from p to c, a pin at each. entry.mirror draws
    a second, identical drive mirrored across the parent's x = 0 (a pair either side of a link). entry.cover (a
    material name) armours the drive: an eight-flat sleeve over each barrel and the rocker's and coupler's plates
    in that material (MANTICORE 39: the tail's rams sleeved, their links plated)."""
    ram = ramcore()
    for o in entry.objects:
        bpy.data.objects.remove(o, do_unlink=True)
    m, r = entry.fit.m, entry.ram
    p = ram.pose(m, float(entry.child["kit_roll"]) - getattr(entry, "rest", 0.0))
    b, br, rod, t = r.bore, r.barrel_r, r.rod, r.link_r
    barrel = max(ram.barrel_length(m, r), 2.0 * b)
    g, s, k, lk, sv = M.Geo(), M.Geo(), M.Geo(), M.Geo(), M.Geo()
    cover = getattr(entry, "cover", None)
    for sx in ((1.0, -1.0) if getattr(entry, "mirror", False) else (1.0,)):
        mx = lambda v: Vector((sx * v[0], v[1], v[2]))  # noqa: E731
        base, eye, u = mx(p.base[0]), mx(p.eye[0]), mx(p.u[0])
        P, C, Rk, n = mx(p.P[0]), mx(p.C[0]), mx(m.rocker), mx(m.axis)
        L = float(p.L[0])
        for off in m.offsets:
            _one(g, s, k, base + n * off, eye + n * off, u, n, L, r, r.back, r.back + barrel, b, br, rod)
            if cover:
                _lathe(sv, base + n * off, u, [(0, r.back + 0.6 * b), (br * 1.5, r.back + 0.6 * b), (br * 1.5, r.back + barrel - 1.1 * b), (br * 1.25, r.back + barrel - 0.8 * b), (0, r.back + barrel - 0.8 * b)], 8)
        bars = [(Rk, P), (P, C)] + ([(Rk, eye)] if m.kind == "bell_crank" else [])
        for x0, x1 in bars:
            for side in (-1, 1):
                off = n * side * (1.6 * b + t)
                lk.beam(x0 + off, x1 + off, "box", 1.6 * t, 3.4 * t, t, up=n)
        for at in (Rk, P, C) + ((eye,) if m.kind == "bell_crank" else ()):
            k.cylinder(M.frame_at(at, n), 0.9 * b, 2 * (1.6 * b + 2 * t) + 0.04, 16)
    made = []
    for geo, mt, tag in ((g, mat, "barrel"), (s, "steel", "rod"), (k, "gunmetal", "pins"), (lk, cover or mat, "links"), (sv, cover, "sleeve")):
        if mt and len(geo.bm.verts):
            made.append(geo.to_object(f"{entry.name}.ram.{tag}", mt, entry.parent, 20.0 if tag == "sleeve" else 38.0))
        else:
            geo.bm.free()
    entry.objects = made
    return made


def _lathe(geo, base, u, profile, segments):
    geo.lathe(M.frame_at(base, u, (0.31, 0.53, 0.79) if abs(u.dot(Vector((0.31, 0.53, 0.79)).normalized())) < 0.95 else (1, 0, 0)), profile, segments)


def draw_ram(entry, mat="machine"):
    """The ram of an entry at its child's roll, as objects parented to the parent: barrel, rod, eyes, ports."""
    ram = ramcore()
    for o in entry.objects:
        bpy.data.objects.remove(o, do_unlink=True)
    m, r = entry.fit.m, entry.ram
    p = ram.pose(m, float(entry.child["kit_roll"]))
    base, eye, u, L = Vector(p.base[0]), Vector(p.eye[0]), Vector(p.u[0]), float(p.L[0])
    n = Vector(m.axis)
    b, br, rod = r.bore, r.barrel_r, r.rod
    barrel = max(ram.barrel_length(m, r), 2.0 * b)
    back = r.back
    end = back + barrel
    g, s, k = M.Geo(), M.Geo(), M.Geo()
    pz = Vector((0, 0, 1))
    cz = (entry.parent.matrix_world.inverted() @ entry.child.matrix_world).to_3x3() @ Vector((0, 0, 1))
    co = (entry.parent.matrix_world.inverted() @ entry.child.matrix_world).translation
    for off in m.offsets:
        _one(g, s, k, base + n * off, eye + n * off, u, n, L, r, back, end, b, br, rod)
        for pin, axis_o, axis_d in ((base + n * off, Vector((0, 0, 0)), pz), (eye + n * off, co, cz)):
            foot = axis_o + axis_d * (pin - axis_o).dot(axis_d)
            foot = foot + n * (pin - foot).dot(n) * 0.7          # the bracket stays beside the ram, not across the part
            if (pin - foot).length > 2.2 * b:
                k.beam(pin, foot + (pin - foot).normalized() * 0.05, "I", 1.6 * b, 1.8 * b, 0.35 * b, up=n)
    made = []
    for geo, mt, tag in ((g, mat, "barrel"), (s, "steel", "rod"), (k, "gunmetal", "eyes")):
        made.append(geo.to_object(f"{entry.name}.ram.{tag}", mt, entry.parent, 38.0))
    entry.objects = made
    entry.length, entry.extension = L, float(ram.extension(m, r, float(entry.child["kit_roll"]))[0])
    return made


def _one(g, s, k, base, eye, u, n, L, r, back, end, b, br, rod):
    _lathe(g, base, u, [(0, back), (br * 1.12, back), (br * 1.12, back + 0.5 * b), (br, back + 0.5 * b), (br, end - 0.8 * b), (br * 1.16, end - 0.8 * b),
                        (br * 1.16, end - 0.15 * b), (rod * 1.5, end), (0, end)], 24)
    rod_end = max(L - r.e_b * 0.55, end + 0.02)
    _lathe(s, base, u, [(0, end - 0.05), (rod, end - 0.05), (rod, rod_end), (0, rod_end)], 16)
    _lathe(k, base, u, [(0, rod_end - 0.02), (0.75 * b, rod_end - 0.02), (0.75 * b, L - 0.5 * b), (0, L - 0.5 * b)], 12)
    for at in (base, eye):
        k.cylinder(M.frame_at(at, n), 1.0 * b, 1.3 * b, 20)
        s.cylinder(M.frame_at(at, n), 0.45 * b, 1.7 * b, 12)
    side = u.cross(n).normalized()
    for z in (back + 1.0 * b, end - 1.4 * b):
        k.cylinder(M.frame_at(base + u * z + side * br * 1.05, side), 0.24 * b, 0.5 * b, 10)


def draw_rams(entries, mat="machine"):
    for e in entries:
        if e:
            (draw_linkage if getattr(e, "kind", "direct") != "direct" else draw_ram)(e, mat)
    M.update()


# --- free cages --------------------------------------------------------------------------------------------------

def poles(verts, faces):
    """The vertices of a cage whose valence is irregular: not 4 inside, not 2 or 3 on the boundary."""
    edges = {}
    for f in faces:
        for i in range(len(f)):
            e = tuple(sorted((f[i], f[(i + 1) % len(f)])))
            edges[e] = edges.get(e, 0) + 1
    val, bnd = [0] * len(verts), [False] * len(verts)
    for (a, b), c in edges.items():
        val[a] += 1
        val[b] += 1
        if c == 1:
            bnd[a] = bnd[b] = True
    return [i for i in range(len(verts)) if val[i] and (val[i] not in (2, 3) if bnd[i] else val[i] != 4)], len(edges)


STATS = {}


def free_cage(name, verts, faces, host, mat="khaki", thickness=0.08, creases=(), corners=(), levels=2, bevel=0.0, rim=1.0, to_host=None, flip=False):
    """A sculpted plate by brokkr_kitbash.shell on a free cage (world coordinates unless to_host maps the cage's
    frame into the host's). Its poles are counted from the faces and declared. Returns the object; its stats go
    in STATS[name] (verts, faces, edges, creased share, poles)."""
    pl, n_edges = poles(verts, faces)
    sheet = {"verts": [list(map(float, v)) for v in verts], "faces": [list(f) for f in faces], "creases": [[a, b, w] for a, b, w in creases],
             "corners": [[v, w] for v, w in corners], "poles": pl, "rim": rim, "flip": flip}
    build = M.Build(name, host, to_host if to_host is not None else (host.matrix_world.inverted() if host is not None else None))
    obj = M.shell_action(name, sheet, build, mat, thickness=thickness, levels=levels, bevel=bevel)
    STATS[name] = {"verts": len(verts), "faces": len(faces), "edges": n_edges, "creased": len(creases), "crease_share": round(len(creases) / n_edges, 3), "poles": len(pl)}
    return obj


def mirror_cage(verts, faces, creases=(), seam=1e-4):
    """A half cage authored on x >= 0 made whole: vertices on x = 0 are shared, faces mirrored with their winding
    reversed, creases carried over."""
    idx, out = {}, list(map(list, verts))
    for i, v in enumerate(verts):
        if abs(v[0]) <= seam:
            idx[i] = i
        else:
            idx[i] = len(out)
            out.append([-v[0], v[1], v[2]])
    fs = [list(f) for f in faces] + [[idx[i] for i in reversed(f)] for f in faces]
    cs = list(creases) + [(idx[a], idx[b], w) for a, b, w in creases if not (idx[a] == a and idx[b] == b)]
    return out, fs, cs


# --- freezing ----------------------------------------------------------------------------------------------------

def frozen(before):
    n = 0
    for o in list(bpy.context.scene.objects):
        if o.name in before or o.type != "MESH" or not o.modifiers or o.get("kit_frozen") or o.hide_render:
            continue
        if any(not (md.show_viewport and md.show_render) for md in o.modifiers):
            continue
        if "FINISHED" in bpy.ops.brokkr_kitbash.freeze(object_name=o.name):
            n += 1
    return n


def part(name, fn, *args, freeze=True, **kw):
    before, t = set(bpy.data.objects.keys()), time.time()
    out = fn(*args, **kw)
    M.update()
    n = frozen(before) if freeze else 0
    print(f"PART {name}: {round(time.time() - t, 1)} s, {n} frozen", flush=True)
    return out
