"""Bodies on more than two legs: the skeleton read off a concept sheet's elevations and plan, the cameras of those
views, and the skeleton stood as kit parts with a joint record on every axis. skeleton.py, skel3d.py and mechlib.lay
assume a biped (hip_l, hip_r, a waist, arms); this module takes any set of legs, each named by a tag.

Plain Python and numpy (no Blender):

  LEGS                              ("fl", "fr", "rl", "rr"): a tag's first letter is its end (front, rear), its last its
                                    side (l, r). Joints are <joint>_<tag>: hip_fl, knee_fl, ankle_fl. Any other mark is
                                    a landmark (nose, muzzle, ring ...); <name>_l / <name>_r is a mirrored pair.
  stand(name)                       {mark: [x, y, z]} metres: x to the mech's right, y forward, z up, the origin on the
                                    ground under the landmark concepts.json names as "origin". Heights are the mean of
                                    the elevations that mark the point; x from front and rear (and the plan), y from
                                    the side view and the plan. A point marked on one side takes its twin's mirror.
  spread(name)                      how far the views disagree, metres, per mark: {"z": ..., "x": ..., "y": ...}
  elevation_camera(view, world)     an elevation's or a plan's camera: far off, square to the sheet, its scale and
                                    centre fitted to the view's marks (two numbers and a scale, least squares). A
                                    camsolve camera dict, so mechlib.shot(solved=...) stands in it.
  cameras(name)                     {view: camera} of every view of concepts.json[name]["skeleton"]: the elevations by
                                    elevation_camera, a perspective view by camsolve.solve
  python quadruped.py <name>        prints the standing skeleton, the spread and the cameras

Inside Blender (imports mechlib late):

  write_kit()                       kits/quadbones.v0.json: `trunk` (the root: a hip socket a leg, a turret socket) and
                                    `bone` (one axis of a joint; a segment). Every socket is a pivot, so every
                                    connection is revolute and takes a joint record.
  build(pose, records, legs, ...)   the tree stood at `pose`: per leg hip_splay (about y), hip_pitch (x) = the thigh,
                                    knee (x) = the shin, ankle pitch (x) = Ankle.<tag>, a bone of no length whose `roll`
                                    socket (axis y) takes a foot_core's tongue_roll: a splayed leg stands on a flat foot. A turret: turret_yaw (z), gun_pitch (x). Returns {name: object}.
  record(obj, key, records)         brokkr_kitbash.joint on a connection
  report(root)                      the brokkr.joints report of the tree

The sheet's conventions are stated per view in concepts.json: "kind" is front, rear, side, top or perspective; a side
view says "faces": "left" or "right" (where the nose points on the sheet); a top view says "front": "down" or "up"."""
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
LEGS = ("fl", "fr", "rl", "rr")
FAR = 600.0     # metres an elevation's camera stands off: at 15 m of depth the scale changes by 2.5%


def spec(name):
    return json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))[name]["skeleton"]


def twin(mark):
    """The mirrored mark's name, or None for one on the centre line."""
    if mark[-3:-1] in ("_f", "_r") and mark[-1] in "lr":
        return mark[:-1] + ("r" if mark[-1] == "l" else "l")
    if mark.endswith("_l"):
        return mark[:-2] + "_r"
    if mark.endswith("_r"):
        return mark[:-2] + "_l"
    return None


def side_of(mark):
    t = twin(mark)
    return 0 if t is None else (-1 if mark[-1] == "l" else 1)


def _axes(view):
    """(right, up) of a view's sheet axes in the world: u grows along right, v falls along up."""
    kind = view["kind"]
    if kind == "front":
        return (-1, 0, 0), (0, 0, 1)
    if kind == "rear":
        return (1, 0, 0), (0, 0, 1)
    if kind == "side":      # nose to the sheet's left: the camera stands on the mech's left, the sheet's u runs aft
        return ((0, -1, 0) if view.get("faces", "left") == "left" else (0, 1, 0)), (0, 0, 1)
    if kind == "top":       # nose down the sheet: u runs to the mech's left, v forward
        return ((-1, 0, 0), (0, -1, 0)) if view.get("front", "down") == "down" else ((1, 0, 0), (0, 1, 0))
    raise ValueError(kind)


def _readings(name):
    s = spec(name)
    H, origin = s["height_m"], s.get("origin", "ring")
    X, Y, Z = {}, {}, {}
    scale = {}
    for tag, view in s["views"].items():
        if view["kind"] == "perspective":
            continue
        J = view["joints"]
        k = view.get("scale") or H / (view["ground"] - view["top"])     # a plan has no height: it states metres a pixel
        scale[tag] = k
        right, up = _axes(view)
        for mark, (u, v) in J.items():
            if view["kind"] in ("front", "rear"):
                mids = [(J[m][0] + J[twin(m)][0]) / 2 for m in J if twin(m) in J]
                u0 = float(np.mean(mids)) if mids else J[origin][0]
                X.setdefault(mark, []).append(right[0] * (u - u0) * k)
                Z.setdefault(mark, []).append((view["ground"] - v) * k)
            elif view["kind"] == "side":
                Y.setdefault(mark, []).append(right[1] * (u - J[origin][0]) * k)
                Z.setdefault(mark, []).append((view["ground"] - v) * k)
            else:
                X.setdefault(mark, []).append(right[0] * (u - J[origin][0]) * k)
                Y.setdefault(mark, []).append(-up[1] * (v - J[origin][1]) * k * view.get("stretch", 1.0))
    return X, Y, Z, scale


def stand(name):
    X, Y, Z, _ = _readings(name)
    marks = sorted(set(X) | set(Y) | set(Z))
    marks += [twin(m) for m in marks if twin(m) and twin(m) not in marks]
    out = {}
    for m in marks:
        t, sgn = twin(m), side_of(m)
        zs = Z.get(m, []) + (Z.get(t, []) if t else [])
        ys = Y.get(m, []) + (Y.get(t, []) if t else [])
        xs = [abs(x) for x in X.get(m, []) + (X.get(t, []) if t else [])]
        if not zs:
            continue
        out[m] = [sgn * float(np.mean(xs)) if (sgn and xs) else 0.0, float(np.mean(ys)) if ys else 0.0, float(np.mean(zs))]
    return out


def spread(name):
    X, Y, Z, _ = _readings(name)
    out = {}
    for m in set(X) | set(Y) | set(Z):
        t = twin(m)
        row = {}
        for key, S, mag in (("x", X, True), ("y", Y, False), ("z", Z, False)):
            v = S.get(m, []) + (S.get(t, []) if t else [])
            v = [abs(q) for q in v] if mag else v
            if len(v) > 1:
                row[key] = float(max(v) - min(v))
        out[m] = row
    return out


def elevation_camera(view, world, unit=None):
    """A far, square camera of an elevation or a plan, fitted to its marks: u = u0 + k right.p, v = v0 - k up.p."""
    right, up = (np.array(a, float) for a in _axes(view))
    names = [m for m in view["joints"] if m in world]
    W, P = np.array([world[m] for m in names], float), np.array([view["joints"][m] for m in names], float)
    a, b = W @ right, W @ up
    # least squares over k, u0, v0
    A = np.zeros((2 * len(names), 3))
    A[0::2, 0], A[0::2, 1] = a, 1.0
    A[1::2, 0], A[1::2, 2] = -b, 1.0
    k, u0, v0 = np.linalg.lstsq(A, P.ravel(), rcond=None)[0]
    look = np.cross(up, right)                      # the camera's -z in the world
    R = np.stack([right, up, -look])
    C = -look * FAR                                 # the scale is exact on the plane through the origin across the line of sight
    f = k * FAR
    cam = {"C": [float(c) for c in C], "R": [[float(c) for c in row] for row in R], "f": float(f), "c": [float(u0), float(v0)], "box": list(view["box"]), "unit": unit,
           "names": names, "model": "elevation", "scale_m_per_px": float(1.0 / k)}
    import camsolve
    res = camsolve.project(cam, W) - P
    cam["rms"] = float(np.sqrt((res ** 2).sum(1).mean()))
    cam["residuals"] = {m: [float(c) for c in r] for m, r in zip(names, res)}
    cam["lens"] = float(f * 36.0 / (view["box"][2] - view["box"][0]))
    cam["azimuth"], cam["elevation"], cam["distance"] = float(math.degrees(math.atan2(-C[0], C[1]))), float(math.degrees(math.asin(C[2] / FAR))), FAR
    worst = int(np.argmax(np.linalg.norm(res, axis=1)))
    cam["worst"] = [names[worst], float(np.linalg.norm(res[worst]))]
    return cam


def cameras(name, world=None, models=None):
    import camsolve
    s = spec(name)
    world = world or stand(name)
    out = {}
    for tag, view in s["views"].items():
        if view["kind"] == "perspective":
            marks = {m: p for m, p in view["joints"].items() if m in world}
            out[tag] = camsolve.solve(world, marks, view["box"], model=(models or {}).get(tag, "auto"), unit=s["unit"], height_px=view["ground"] - view["top"], horizon=view.get("horizon"))
        else:
            out[tag] = elevation_camera(view, world, s["unit"])
    return out


# --- the skeleton as kit parts ------------------------------------------------------------------------------------------
KIT = "quadbones"


def write_kit(pin=0.2, legs=LEGS):
    """kits/quadbones.v0.json in the Brokkr surface the build loads. `pin` is every socket's size: a foot_core seats
    on a shin's out_x, so it is twice the foot's pin_r."""
    import mechlib as M

    def P(name, lo, hi, default):
        return {"name": name, "type": "number", "min": lo, "max": hi, "default": default, "doc": name}

    def S(name, at, z, y):
        return {"name": name, "type": "pivot", "size": "pin", "at": at, "z": z, "y": y}

    stub = {"shape": "box", "size": [0.02, 0.02, 0.02], "at": [0, 0, 0]}
    trunk = {"name": "trunk", "doc": "The root of a body on several legs, at the point on the ground its pose is counted from: a hip socket a leg (axis y, the splay; the pitch hangs under it), a turret socket (axis z).",
             "params": [P("pin", 0.01, 1.0, pin), P("turret_y", -10.0, 10.0, 0.0), P("turret_z", 0.0, 20.0, 1.0)] + [P(f"{t}_{c}", -20.0, 20.0, 0.0) for t in legs for c in "xyz"],
             "shapes": [stub], "sockets": [S(f"hip_{t}", [f"{t}_x", f"{t}_y", f"{t}_z"], "+y", "+z") for t in legs] + [S("turret", [0, "turret_y", "turret_z"], "+z", "+y")]}
    bone = {"name": "bone", "doc": "A segment from its origin down -z to `length`, then `ahead` along +y (a turret's trunnion stands ahead of its ring); length 0 for one axis of a joint with several. in_ sockets at the origin, out_ sockets at the tip, one an axis.",
            "params": [P("pin", 0.01, 1.0, pin), P("length", -20.0, 20.0, 1.0), P("ahead", -20.0, 20.0, 0.0)], "shapes": [stub],
            "sockets": [S("in_x", [0, 0, 0], "-x", "+y"), S("in_y", [0, 0, 0], "-y", "+z"), S("in_z", [0, 0, 0], "-z", "+y"), S("roll", [0, "ahead", "-length"], "-y", "-z"),
                        S("out_x", [0, "ahead", "-length"], "+x", "+y"), S("out_y", [0, "ahead", "-length"], "+y", "+z"), S("out_z", [0, "ahead", "-length"], "+z", "+y"),
                        S("clevis", [0, "ahead", "-length"], "-x", "-z")]}
    kit = {"schema": "brokkr.kit.v0", "kit": KIT, "doc": "A many-legged skeleton: a revolute socket an axis, metres. An armature, not machinery: hidden from renders.",
           "socketTypes": {"pivot": {"match": "equal", "dof": "revolute", "doc": "pin joint; size is the pin diameter"}}, "parts": [trunk, bone]}
    path = M.SURFACE / "brokkr_kitbash" / "kits" / f"{KIT}.v0.json"
    text = json.dumps(kit, indent=1)
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8")
    return path


def record(obj, key, records, flip=False):
    """State a joint's record: the limits are travel either way from the value it stands at; `flip` mirrors them (a
    left leg's splay opens the other way round)."""
    import bpy
    limits, label = records[key]
    if flip:
        limits = (-limits[1], -limits[0])
    value = float(obj["kit_roll"])
    result = bpy.ops.brokkr_kitbash.joint(object_name=obj.name, record=json.dumps({"limits": [value + limits[0], value + limits[1]], "mechanism": label}))
    if "FINISHED" not in result:
        raise SystemExit(f"joint record on {obj.name}: {result}")


def leg_angles(hip, knee, ankle, sx):
    """(splay, pitch, knee) degrees of one leg whose hip is two axes, y then x, and whose knee is one (x): the leg's
    plane holds hip, knee and ankle as nearly as a plane through the hip's fore-and-aft axis can (its tilt is the
    splay, from the hip to the mean of knee and ankle), the thigh hangs from the hip to the knee's foot in that
    plane, the shin on to the ankle's."""
    hip, knee, ankle = (np.array(p, float) for p in (hip, knee, ankle))
    low = (knee + ankle) / 2 - hip
    splay = math.atan2(low[0], -low[2])                 # about y: positive swings the foot toward +x
    c, s = math.cos(splay), math.sin(splay)
    out = np.array([c, 0.0, s])                         # the plane's normal: the pitch axis (the bone's x after the splay)
    down = np.array([s, 0.0, -c])
    fwd = np.array([0.0, 1.0, 0.0])

    def in_plane(v):
        return float(v @ fwd), float(v @ down)
    ty, td = in_plane(knee - hip)
    sy, sd = in_plane(ankle - knee)
    pitch = math.atan2(ty, td)                          # thigh from straight down toward the front
    shin = math.atan2(sy, sd)
    return math.degrees(splay), math.degrees(pitch), math.degrees(shin - pitch), math.hypot(ty, td), math.hypot(sy, sd)


def build(pose, records, legs=LEGS, pin=0.2, turret=None):
    """The tree stood at `pose` ({mark: [x, y, z]}: hip_, knee_, ankle_ a leg). `turret` is {"ring": [x, y, z],
    "trunnion": [x, y, z], "yaw": degrees, "pitch": degrees} or None. Returns {name: object}: Trunk, Thigh.<tag>,
    Shin.<tag>, Ankle.<tag>, Bone.hip_splay.<tag>, Aim.Turret, Aim.Gun (named to sort before the legs: a receipt
    carries 16000 characters of rows, depth first by name, and the toes of the last foot are what it leaves out). The bones are hidden from renders; each is the host its armour
    and machinery are authored on (z up the segment, toward its parent joint; x the pin; y forward at rest)."""
    import bpy
    from mathutils import Matrix
    import mechlib as M
    write_kit(pin, legs)
    bones = {}

    def place(part, name, **params):
        obj = M.place(part, name, kit=KIT, mat="frame", pin=pin, **params)
        obj.hide_render = True
        obj["armature"] = 1
        bones[name] = obj
        return obj

    hips = {f"{t}_{c}": pose[f"hip_{t}"][i] for t in legs for i, c in enumerate("xyz")}
    tr = turret or {"ring": [0, 0, 1.0]}
    trunk = place("trunk", "Trunk", turret_y=tr["ring"][1], turret_z=tr["ring"][2], **hips)
    M.update()
    for t in legs:
        sx = -1 if t[-1] == "l" else 1
        splay, pitch, knee, l1, l2 = leg_angles(pose[f"hip_{t}"], pose[f"knee_{t}"], pose[f"ankle_{t}"], sx)
        b = M.attach(place("bone", f"Bone.hip_splay.{t}", length=0.0), "in_y", trunk, f"hip_{t}", 0.0)
        _aim(b, splay_dir(splay))
        record(b, "hip_splay", records, flip=sx > 0)
        th = M.attach(place("bone", f"Thigh.{t}", length=l1), "in_x", b, "out_x", 0.0)
        _aim(th, np.array(pose[f"knee_{t}"]) - np.array(pose[f"hip_{t}"]))
        record(th, "hip_pitch_" + ("front" if t[0] == "f" else "rear"), records)
        sh = M.attach(place("bone", f"Shin.{t}", length=l2), "in_x", th, "out_x", 0.0)
        _aim(sh, np.array(pose[f"ankle_{t}"]) - np.array(pose[f"knee_{t}"]))
        record(sh, "knee_" + ("front" if t[0] == "f" else "rear"), records)
        an = M.attach(place("bone", f"Ankle.{t}", length=0.0), "in_x", sh, "out_x", 0.0)      # the ankle's pitch; the foot's core rolls on its `roll` socket
        _aim(an, (0.0, 1.0, 0.0), axis=(0, 1, 0))
        record(an, "ankle", records)
        for o, key in ((b, "hip_splay"), (th, "hip_pitch"), (sh, "knee"), (an, "ankle_pitch")):
            o["joint"] = f"{key}_{t}"
    if turret:
        ring, trun = np.array(turret["ring"], float), np.array(turret["trunnion"], float)
        tb = M.attach(place("bone", "Aim.Turret", length=-(trun[2] - ring[2]), ahead=trun[1] - ring[1]), "in_z", trunk, "turret", 0.0)
        bpy.ops.brokkr_kitbash.roll(object_name=tb.name, roll=float(tb["kit_roll"]) + turret.get("yaw", 0.0))
        record(tb, "turret_yaw", records)
        gun = M.attach(place("bone", "Aim.Gun", length=0.0), "in_x", tb, "out_x", 0.0)
        _aim(gun, (0.0, math.cos(math.radians(turret.get("pitch", 0.0))), math.sin(math.radians(turret.get("pitch", 0.0)))), axis=(0, 1, 0))
        record(gun, "gun_pitch", records)
        tb["joint"], gun["joint"] = "turret_yaw", "gun_pitch"
    M.update()
    return bones


def splay_dir(splay):
    s = math.radians(splay)
    return (math.sin(s), 0.0, -math.cos(s))


def _aim(obj, toward, axis=(0, 0, -1)):
    """Turn an attached bone about its pin until its own `axis` points as near `toward` as the pin lets it
    (brokkr_kitbash.aim: solved, not searched)."""
    import mechlib as M
    M.aim_roll(obj, axis, toward)


def miss(bones, pose, legs=LEGS):
    """The worst distance, metres, between the tree's joints and the pose's."""
    import mechlib as M
    from mathutils import Vector
    M.update()
    worst = 0.0
    for t in legs:
        th, sh = bones[f"Thigh.{t}"], bones[f"Shin.{t}"]
        L = float(json.loads(sh["kit_params"])["length"])
        for got, want in ((th.matrix_world.translation, pose[f"hip_{t}"]), (sh.matrix_world.translation, pose[f"knee_{t}"]), (sh.matrix_world @ Vector((0, 0, -L)), pose[f"ankle_{t}"])):
            worst = max(worst, (got - Vector(want)).length)
    return worst


def report(root, more=()):
    """The brokkr.joints report of the tree under `root`. A receipt carries 53 rows and counts the rest in
    jointsOmitted (four feet of nine toe joints each fill it); `more` names sub-trees to report on their own, whose
    rows are added where the first report left them out (a row's parent stays the id it names)."""
    import bpy
    import mechlib as M

    def one(obj):
        result = bpy.ops.brokkr_kitbash.joints(object_name=obj.name)
        if "FINISHED" not in result:
            raise SystemExit(f"joints report: {result}")
        return json.loads(getattr(bpy.context.window_manager, M.KB.RESULT))
    out = one(root)
    have = {r["id"] for r in out["joints"]}
    for obj in more:
        sub = one(obj)
        if obj.get("kit_parent") and obj.name not in have:      # the sub-tree's own connection to the tree
            pass
        for r in sub["joints"]:
            if r["id"] not in have:
                out["joints"].append(dict(r, frame=obj.name))
                have.add(r["id"])
    out["jointsOmitted"] = max(0, out.get("jointsOmitted", 0) - sum(1 for r in out["joints"] if r.get("frame")))
    return out


if __name__ == "__main__":
    name = sys.argv[1]
    J, S = stand(name), spread(name)
    for k, (x, y, z) in J.items():
        print(f"  {k:12s} x {x:6.2f}  y {y:6.2f}  z {z:5.2f}   views disagree by " + ", ".join(f"{a} {v:.2f}" for a, v in S.get(k, S.get(twin(k) or "", {})).items()))
    import camsolve
    for tag, cam in cameras(name).items():
        if cam["model"] == "elevation":
            print(f"CAMERA {tag}: elevation, {len(cam['names'])} marks, rms {cam['rms']:.1f} px, worst {cam['worst'][0]} {cam['worst'][1]:.1f}; {cam['scale_m_per_px']:.4f} m/px")
        else:
            print("\n".join(camsolve.report(tag, cam)))
            for k, (du, dv) in cam["residuals"].items():
                print(f"    {k:11s} {du:+6.1f} {dv:+6.1f}")


# --- rams across a bone's joint ----------------------------------------------------------------------------------------
def drive(name, parent, child, a, b, bore, limits, mat="machine", twin=0.0):
    """A ram across the revolute joint that hangs `child` (a bone) on `parent`, by ram core (brokkr_kitbash/ram.py):
    its base at `a` in the parent's frame, its eye at `b` in the child's frame (each one point or a list of seats: the
    best of the grid is taken by ram.search, and a grid none of which fits draws nothing), both at the pose as it
    stands, which is the mechanism's angle 0; `limits` are the joint's travel either way from there (lo, hi), degrees. The gates
    (assembly, stroke, arm) are read over that range and printed; the record is kept on the child as the JSON
    property quad_ram. Drawn at the pose: a barrel on a clevis and trunnion block, a gland, a chromed rod, an eye,
    as a child of `parent` (the barrel) - `twin` draws a pair that far either side along the pin. Returns the Fit."""
    import bpy
    from mathutils import Matrix, Vector
    import mechlib as M
    from brokkr_kitbash import ram as R
    M.update()
    to_parent = parent.matrix_world.inverted() @ child.matrix_world
    pivot = to_parent.translation
    axis = (to_parent.to_3x3() @ Vector((1, 0, 0))).normalized()
    many = lambda q: [q] if isinstance(q[0], (int, float)) else list(q)   # noqa: E731
    seats = {"a": [list(Vector(q)) for q in many(a)], "b": [list(to_parent @ Vector(q)) for q in many(b)]}
    found = None
    for scale in (1.0, 0.8, 0.64):
        body = R.Ram(bore * scale)
        found = R.search("direct", {"pivot": list(pivot), "axis": list(axis), "lo": float(limits[0]), "hi": float(limits[1])}, body, seats)
        print(f"RAM {name} bore {bore * scale:.3f}: {found.report()}", flush=True)
        if found.found:
            break
    if not found.found:
        return None, []
    fit, bore = found.best, body.bore
    m = fit.m
    child["quad_ram"] = json.dumps(R.record(m, body))
    p = R.pose(m, [0.0])
    base, eye, u, L = Vector(p.base[0]), Vector(p.eye[0]), Vector(p.u[0]), float(p.L[0])
    barrel = fit.barrel if fit.barrel and fit.barrel > 0 else 0.55 * L
    g, rod, lug = M.Geo(), M.Geo(), M.Geo()
    side = Vector(axis)
    for off in ((-twin, twin) if twin else (0.0,)):
        o = side * off
        at = M.frame_at(base + o, u, side)
        g.lathe(at, [(0, body.e_a), (body.barrel_r, body.e_a), (body.barrel_r, body.e_a + barrel - 0.6 * bore), (1.15 * body.barrel_r, body.e_a + barrel - 0.6 * bore), (1.15 * body.barrel_r, body.e_a + barrel), (0, body.e_a + barrel)], 24)
        g.lathe(at, [(0, 0.3 * bore), (0.8 * bore, 0.3 * bore), (0.8 * bore, body.e_a), (0, body.e_a)], 16)
        g.cylinder(M.frame_at(base + o, side), 0.9 * bore, 1.5 * bore, 16)
        g.rod(base + o + u * (body.e_a + 0.2 * barrel) + side.cross(u) * 1.3 * body.barrel_r, base + o + u * (body.e_a + 0.9 * barrel) + side.cross(u) * 1.3 * body.barrel_r, 0.22 * bore, 8)
        rod.lathe(at, [(0, body.e_a + 0.5 * barrel), (body.rod, body.e_a + 0.5 * barrel), (body.rod, L - 0.9 * bore), (0, L - 0.9 * bore)], 20)
        g.cylinder(M.frame_at(eye + o, side), 1.0 * bore, 1.2 * bore, 16)
        for end in (base + o, eye + o):
            for s in (-1, 1):
                lug.cylinder(M.frame_at(end + side * s * 1.05 * bore, side), 1.3 * bore, 0.5 * bore, 12)
    out = [g.to_object(f"{name}.barrel", mat, parent), rod.to_object(f"{name}.rod", "steel", parent), lug.to_object(f"{name}.lugs", "gunmetal", parent)]
    return fit, out
