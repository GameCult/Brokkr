"""Legs of any number of links on kit pins, and the skeleton they are laid on. For body plans that break
skeleton.py's and mechlib.biped's two-link biped: a digitigrade leg (thigh, shin, metatarsus: hip, knee, hock and
ankle pins) first, STAG's (images/37.webp). solve() alone is plain Python; the rest runs inside Blender beside
mechlib.

What biped does not give, and this does:
  every leg pin is a kit pivot with a joint record (brokkr_kitbash.joint: limits and a mechanism label), so
  brokkr_kitbash.joints reports the leg and a walk drives it with brokkr_kitbash.roll inside the record. biped's
  hip is a roll on a flange (the thigh's hip flange on a slew ring), which the kit counts as rigid.

  solve(name, view, extra)   skeleton.solve for any square-on view and any marked pairs past skeleton.PAIRS
                             (hock, ...): {pair: [half-span x, height z]} in metres. A view that "faces" "front"
                             draws the mech's left at the image's right, and the half-spans keep their sign.
  depth(name, view)          {pair: y} from a side elevation ("faces": "left" or "right"): how far each marked
                             joint stands before the hip, in metres. The sheets' side views give the leg's zigzag.
  points(sk, depth, pairs)   the world joints {name_l, name_r: (x, y, z)} of both, mirrored.
  Leg(tag, pelvis, hip, pins, links, limits)   one leg: a yoke hung under the pelvis at the hip, canted so its
                             pin tilts with the leg's splay, then one kit `link` a segment, each on the one before's
                             clevis, aimed at the next joint, with a record per pin. foot(...) seats a feet.py foot.
  pelvis(name, span, ...)    a kit saddle for legs hung from its underside (no hip flanges used)

Kit parts: saddle, yoke, link (kits/mech.v0.json, gen_kit.py). Nothing here is STAG's but the defaults' docstring
examples; stag.py calls it with STAG's numbers.
"""
import json
import math

import skeleton


def solve(name, view="rear", extra=("hock",)):
    """skeleton.solve from `view`, with the pairs in `extra` as well: {"height", "joints": {pair: [x, z]}, "ratios"}.
    x is the half-span (the mech's right, positive), z the height above the ground, metres."""
    s = skeleton.spec(name)
    H, v = s["height_m"], s["views"][view]
    r = skeleton.ratios(v)
    sign = -1.0 if v.get("faces") == "front" else 1.0
    pairs = tuple(skeleton.PAIRS) + tuple(extra)
    joints = {k: [H * sign * (r[k + "_r"][0] - r[k + "_l"][0]) / 2, H * (r[k + "_l"][1] + r[k + "_r"][1]) / 2] for k in pairs if k + "_l" in r and k + "_r" in r}
    if "waist" in r:
        joints["waist"] = [0.0, H * r["waist"][1]]
    return {"height": H, "joints": joints, "ratios": r}


def depth(name, view="side", origin="hip"):
    """{pair or name: y} from a side elevation: metres before `origin` (a pair, either side's mark). The view's
    "faces" says which way the mech faces on the sheet: "left" (its front at the image's left) or "right"."""
    s = skeleton.spec(name)
    H, v = s["height_m"], s["views"][view]
    k = H / (v["ground"] - v["top"])
    j = v["joints"]
    ref = j.get(origin + "_l", j.get(origin + "_r", j.get(origin)))
    sign = 1.0 if v.get("faces", "left") == "left" else -1.0
    return {key.rsplit("_", 1)[0] if key.endswith(("_l", "_r")) else key: sign * k * (ref[0] - u) for key, (u, _) in j.items()}


def points(sk, ys, pairs=None):
    """World joints of both sides, {name_l: (x, y, z), ...}, x to the mech's right: the half-spans and heights of
    solve() with the depths of depth() (0 where a joint has none)."""
    out = {}
    for k, (x, z) in sk["joints"].items():
        if pairs and k not in pairs:
            continue
        y = ys.get(k, 0.0)
        if k == "waist":
            out[k] = (0.0, y, z)
        else:
            out[k + "_l"], out[k + "_r"] = (-x, y, z), (x, y, z)
    return out


# --- in Blender ----------------------------------------------------------------------------------------------------

def _bpy():
    import bpy
    import mechlib as M
    from mathutils import Matrix, Vector
    return bpy, M, Matrix, Vector


def record(obj, lo, hi, mechanism):
    """A kit joint record on an attached part: its roll's limits (degrees) and what drives it."""
    bpy, M, _, _ = _bpy()
    lo, hi = float(min(lo, hi)), float(max(lo, hi))
    result = bpy.ops.brokkr_kitbash.joint(object_name=obj.name, record=json.dumps({"limits": [lo, hi], "mechanism": mechanism}))
    if "FINISHED" not in result:
        raise SystemExit(f"joint record on {obj.name}: {result}")
    return {"part": obj.name, "mechanism": mechanism, "limits": [lo, hi], "roll": float(obj["kit_roll"])}


def pelvis(name, span, ring_r=0.42, top_r=0.42, depth=1.0, height=1.0):
    """A kit saddle: the hip block. Legs hang from its underside (Leg), the waist stands on its top flange."""
    _, M, _, _ = _bpy()
    return M.place("saddle", name, span=span, ring_r=ring_r, top_r=top_r, depth=depth, height=height)


class Leg:
    """One leg of len(links) segments from the hip down. `hip` is the hip pin's centre in the pelvis's frame; `pins`
    the world points of the joints below it, one a segment, the last being the ankle (a digitigrade leg: knee,
    hock, ankle); `links` [(width, depth)] a segment; `limits` [(mechanism, below, above)] a pin: the record's
    range in degrees about the pose it is built in. The hip's yoke is hung loose under the pelvis (its frame is the
    pelvis's, turned by `cant` degrees about the front axis, the pin's outboard end up, so a splayed leg swings in
    its own plane); each segment is a kit link on the clevis before it, aimed by brokkr_kitbash.aim at its next joint."""

    def __init__(self, tag, pel, hip, pins, links, limits, pin_r=0.1, yoke=(0.5, 0.5, 0.55), cant=0.0, side=1, mat="gunmetal"):
        bpy, M, Matrix, Vector = _bpy()
        self.tag, self.side, self.records, self.parts = tag, side, [], []
        drop, width, ydepth = yoke
        self.yoke = M.place("yoke", f"{tag}.HipYoke", mat=mat, ring_r=0.5 * width, drop=drop, width=width, depth=ydepth, pin_r=pin_r)
        hip = Vector(hip)
        frame = Matrix.Translation(hip) @ Matrix.Rotation(math.radians(-side * cant), 4, "Y") @ Matrix.Translation((0, 0, drop)) @ M.frame_at((0, 0, 0), (0, 0, -1), (0, 1, 0))
        M.seat_loose(self.yoke, "base", pel, frame)
        M.update()
        parent, socket = self.yoke, "clevis"
        start = M.sockets(self.yoke)["clevis"].translation
        self.lengths = []
        for k, (point, (w, d)) in enumerate(zip(pins, links)):
            point = Vector(point)
            length = (point - start).length
            seg = M.place("link", f"{tag}.Seg{k}", mat=mat, length=length, width=w, depth=d, pin_r=pin_r)
            M.attach(seg, "tongue", parent, socket)
            M.aim_roll(seg, (0, 0, 1), point - start)
            self.parts.append(seg)
            self.lengths.append(length)
            parent, start = seg, M.sockets(seg)["clevis"].translation
        for seg, (mechanism, below, above) in zip(self.parts, limits):
            roll = float(seg["kit_roll"])
            self.records.append(record(seg, roll - below, roll + above, mechanism))
        self.miss = [(M.sockets(seg)["clevis"].translation - Vector(p)).length for seg, p in zip(self.parts, pins)]

    def foot(self, fn, name, mechanism="ankle_pitch", below=30.0, above=25.0, pitch=0.0, roll=None, cross=(0.12, 0.42), **kw):
        """A feet.py foot on the last segment's clevis, levelled (its sole down, `pitch` nose down), with the
        ankle's record. With `roll` (degrees (below, above)), a two-axis ankle: a kit cross on the clevis (the pitch
        pin, `cross` its drop and width) and the foot's core on the cross's clevis by its tongue_roll pin, each with
        its record. A leg splayed at the hip tilts the pitch pin; the roll pin is what lays the sole flat (pass 4:
        STAG's hero, a foot rolled with its abducted leg stood one sole 0.11 m over the other). The foot's drop is
        then the skeleton's ankle height less the cross's drop. Returns the Foot."""
        bpy, M, _, Vector = _bpy()
        if roll is None:
            foot = fn(name, shin=self.parts[-1], socket="clevis", **kw)
            foot.level(pitch)
            r = float(foot.core["kit_roll"])
            self.records.append(record(foot.core, r - below, r + above, mechanism))
        else:
            drop, width = cross
            cr = M.attach(M.place("cross", f"{self.tag}.Ankle", mat="machine", drop=drop, width=width, pin_r=kw.get("pin_r", 0.1)), "tongue", self.parts[-1], "clevis")
            foot = fn(name, shin=None, **kw)
            M.attach(foot.core, "tongue_roll", cr, "clevis")
            M.aim_roll(cr, (0, 0, 1), Vector((0, 0, -1)))             # the cross hangs plumb as near as the pitch pin lets
            M.aim_roll(foot.core, (0, 0, 1), Vector((0, 0, -1)))      # the roll pin takes what the tilted pitch pin leaves
            r = float(cr["kit_roll"])
            self.records.append(record(cr, r - below, r + above, mechanism))
            r = float(foot.core["kit_roll"])
            self.records.append(record(foot.core, r - roll[0], r + roll[1], "ankle_roll"))
            self.ankle = cr
        self.feet = foot
        return foot

    def report(self):
        return {"tag": self.tag, "lengths": [round(v, 3) for v in self.lengths], "miss": [round(v, 5) for v in self.miss], "records": self.records}
