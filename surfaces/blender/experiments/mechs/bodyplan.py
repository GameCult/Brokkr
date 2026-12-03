"""Body plans past the two-link biped. Runs inside Blender beside mechlib; solve() alone is plain Python.

skeleton.py and mechlib.lay/biped assume one body: a rear view, six paired joints, two-link legs, nothing on the
back. This module holds what a concept that breaks those needs, so a later track takes it instead of forking biped:

  solve(name, view, extra)       skeleton.solve for any square-on view and any marked pairs. A front view draws the
                                 mech's left at the image's right ("faces": "front" in the view): the half-spans
                                 keep their sign. `extra` names pairs past skeleton.PAIRS (hock, wing_root, ...).
  Chain                          a tree of kit parts whose every hinge is a kit connection with a joint record
                                 (brokkr_kitbash.joint: limits, mechanism) and named poses. A pose is solved by
                                 brokkr_kitbash.aim from directions, joint by joint down the chain, so no sign of a
                                 roll is worked out by hand; the limits are the span of the poses plus a margin.
                                 Chain.pose(name) / blend(a, b, t) write rolls through brokkr_kitbash.roll, which
                                 refuses a value outside the record. Chain.report() is brokkr_kitbash.joints.
  folding_limb(...)              a limb on the back: rotary bearing (kit rotary_bearing, loose on a host frame),
                                 knuckle (wing_knuckle: the spread hinge, square to the bearing), then spars
                                 (wing_spar) hinged back to back so each folds flat on the one before. Three kinds
                                 of joint: <limb>_bearing, <limb>_spread, <limb>_fold. Poses are stated as
                                 {droop, sweep, fold}: degrees the limb hangs below level at the bearing, degrees it
                                 is swept from straight out toward straight back along the bearing's axis, degrees
                                 each later spar is folded onto the one before.
  legs(cfg)                      mechlib.biped's lower body for a leg of any number of links: saddle, canted hips,
                                 thigh, then links aimed one by one (a digitigrade leg is three), a foot seated by
                                 the caller. Returns what biped(upper=False) returns, links as a list of any length.

Kit parts this needs (gen_kit.py): rotary_bearing, wing_knuckle, wing_spar.
"""
import json
import math

import skeleton


def solve(name, view="rear", extra=()):
    """As skeleton.solve, from `view`: {"height", "joints": {pair: [half-span x, height z]} in metres, "ratios"}."""
    s = skeleton.spec(name)
    H, v = s["height_m"], s["views"][view]
    r = skeleton.ratios(v)
    sign = -1.0 if v.get("faces") == "front" else 1.0
    joints = {k: [H * sign * (r[k + "_r"][0] - r[k + "_l"][0]) / 2, H * (r[k + "_l"][1] + r[k + "_r"][1]) / 2] for k in (*skeleton.PAIRS, *extra) if k + "_l" in r}
    joints["waist"] = [0.0, H * r["waist"][1]]
    ratios = {tag: skeleton.ratios(view_) for tag, view_ in s["views"].items()}
    return {"height": H, "joints": joints, "ratios": ratios}


# --- everything below runs in Blender ------------------------------------------------------------------------------------

def _bl():
    import bpy
    import mechlib as M
    from mathutils import Matrix, Vector
    return bpy, M, Matrix, Vector


def _near(value, ref):
    """value turned by whole turns to within half a turn of ref."""
    return ref + ((value - ref + 180.0) % 360.0) - 180.0


class Chain:
    def __init__(self, name):
        self.name, self.joints, self.order, self.poses = name, {}, [], {}

    def hinge(self, key, child, socket, parent, parent_socket, mechanism):
        """Seat child on parent (a pivot socket) at roll 0 and name the joint."""
        bpy, M, Matrix, Vector = _bl()
        M.attach(child, socket, parent, parent_socket, 0.0)
        self.joints[key] = {"obj": child, "mechanism": mechanism, "rolls": {}, "lo": None, "hi": None}
        self.order.append(key)
        return child

    def solve(self, pose, aims):
        """Stand the chain in a pose and remember it. aims: {joint: (the child's own axis, world direction or a
        callable giving it once the joints above stand)} in the chain's order; a joint not named keeps its roll."""
        bpy, M, Matrix, Vector = _bl()
        for key in self.order:
            j = self.joints[key]
            if key in aims:
                axis, direction = aims[key]
                M.aim_roll(j["obj"], axis, direction() if callable(direction) else direction)
            j["rolls"][pose] = float(j["obj"]["kit_roll"])
        self.poses[pose] = True

    def record(self, rest, margin=(6.0, 6.0), margins=None):
        """Write each joint's record: limits spanning its poses (unwrapped about `rest`) and a margin, mechanism.
        The chain is left standing at `rest`."""
        bpy, M, Matrix, Vector = _bl()
        for key in self.order:
            j = self.joints[key]
            base = j["rolls"][rest]
            j["rolls"] = {p: _near(r, base) for p, r in j["rolls"].items()}
            lo_m, hi_m = (margins or {}).get(key, margin)
            j["lo"], j["hi"] = min(j["rolls"].values()) - lo_m, max(j["rolls"].values()) + hi_m
            M.reroll(j["obj"], base)
            bpy.ops.brokkr_kitbash.joint(object_name=j["obj"].name, record=json.dumps({"limits": [j["lo"], j["hi"]], "mechanism": j["mechanism"]}))
        self.rest = rest
        return self

    def blend(self, a, b, t):
        """Every joint at (1 - t) of pose a and t of pose b, written by brokkr_kitbash.roll inside the limits."""
        bpy, M, Matrix, Vector = _bl()
        for key in self.order:
            j = self.joints[key]
            M.reroll(j["obj"], j["rolls"][a] + (j["rolls"][b] - j["rolls"][a]) * t)
        M.update()

    def pose(self, name):
        self.blend(name, name, 0.0)

    def stage(self, stages, t):
        """A sequence run joint group by joint group: stages = [(pose, [joints that move to it])...] from the first
        pose; t in 0..len(stages)-1."""
        bpy, M, Matrix, Vector = _bl()
        at = {key: self.joints[key]["rolls"][stages[0][0]] for key in self.order}
        for i, (pose, keys) in enumerate(stages[1:]):
            f = max(0.0, min(1.0, t - i))
            for key in keys:
                at[key] += (self.joints[key]["rolls"][pose] - at[key]) * f
        for key in self.order:
            M.reroll(self.joints[key]["obj"], at[key])
        M.update()

    def report(self, root):
        bpy, M, Matrix, Vector = _bl()
        bpy.ops.brokkr_kitbash.joints(object_name=root.name)
        return json.loads(getattr(bpy.context.window_manager, "brokkr_mesh_polish_result"))


def folding_limb(name, host, at, axis, side, poses, rest="spread", limb="wing", r=0.5, depth=0.3, pin_r=0.15, hinge_r=0.08, reach=0.7, drop=0.3, knuckle_w=1.4,
                 spars=((3.0, 1.6, 0.3), (2.6, 1.4, 0.26)), mat="gunmetal", mechanisms=None, margins=None):
    """A folding limb on a rotary bearing. host: the object the bearing is bolted to (or None); at, axis: the
    bearing's seat and the way its race faces, in the world (a dorsal bearing faces aft); side: 1 the mech's right
    (+x), -1 its left. poses: {name: {"droop", "sweep", "fold"}}; sweep turns the limb toward the aft end of the
    bearing's axis, and a folded spar lies on the aft face of the one before. Returns {"chain", "bearing",
    "knuckle", "spars", "frames", "off"}: frames[k] carries wing coordinates (x out along the spar, y the front
    face's normal, z up along the hinges) into spar k's own frame, mirrored on the left, for a Build's to_host;
    off is how far aft of a spar's centre plane the fold pins stand."""
    bpy, M, Matrix, Vector = _bl()
    a = Vector(axis).normalized()
    aft = a if a.y < 0 else -a
    fy = 1.0 if a.y < 0 else -1.0                      # the spar's own +y is the limb's front face when the race faces aft
    out = Vector((side, 0, 0))
    out = (out - a * out.dot(a)).normalized()
    down = a.cross(out)
    if down.z > 0:
        down = -down
    bearing = M.place("rotary_bearing", f"{name}.Bearing", mat="machine", r=r, depth=depth, pin_r=pin_r)
    world = M.frame_at(at, a, (0, 0, 1))
    if host is not None:
        bearing.parent = host
        bearing.matrix_parent_inverse = Matrix.Identity(4)
        M.update()
        bearing.matrix_basis = host.matrix_world.inverted() @ world
    else:
        bearing.matrix_world = world
    M.update()
    chain = Chain(name)
    mech_b, mech_s, mech_f = mechanisms or (f"{limb}_bearing", f"{limb}_spread", f"{limb}_fold")       # a wing's three; an arm's are shoulder_roll, shoulder_pitch, elbow
    knuckle = chain.hinge("bearing", M.place("wing_knuckle", f"{name}.Knuckle", mat=mat, pin_r=pin_r, hinge_r=hinge_r, reach=reach, drop=drop, width=knuckle_w), "hub", bearing, "race", mech_b)
    parts, parent, psock = [], knuckle, "clevis"
    for k, (length, width, dep) in enumerate(spars):
        off = -fy * (0.5 * max(d for _, _, d in spars) + 1.3 * hinge_r)
        spar = M.place("wing_spar", f"{name}.Spar{k}", mat=mat, length=length, width=width, depth=dep, pin_r=hinge_r, root_off=0.0 if k == 0 else off, tip_off=off if k < len(spars) - 1 else 0.0)
        chain.hinge("spread" if k == 0 else f"fold{k}", spar, "tongue", parent, psock, mech_s if k == 0 else mech_f)
        parts.append(spar)
        parent, psock = spar, "clevis"
    for pose, p in poses.items():
        b, s = math.radians(p["droop"]), math.radians(p["sweep"])
        e = out * math.cos(b) + down * math.sin(b)
        u = e * math.cos(s) + aft * math.sin(s)
        aims = {"bearing": ((0, 1, 0), e), "spread": ((0, 0, 1), u)}
        for k in range(1, len(spars)):
            th = math.radians(p["fold"][k - 1] if isinstance(p["fold"], (list, tuple)) else p["fold"])
            aims[f"fold{k}"] = ((0, 0, 1), (lambda prev=parts[k - 1], th=th: prev.matrix_world.to_3x3() @ Vector((0, -fy * math.sin(th), math.cos(th)))))
        chain.solve(pose, aims)
    chain.record(rest, margins=margins or {"bearing": (20.0, 20.0), "spread": (5.0, 15.0)})
    M.update()
    R = parts[0].matrix_world.to_3x3()
    uz = 1.0 if (R @ Vector((1, 0, 0))).z > 0 else -1.0      # which way the spar's own x (the pins) runs: up or down
    frames = [Matrix(((0, 0, uz, 0), (0, fy, 0, 0), (1, 0, 0, 0), (0, 0, 0, 1))) for _ in parts]
    return {"chain": chain, "bearing": bearing, "knuckle": knuckle, "spars": parts, "frames": frames, "axis": a, "side": side, "off": abs(off), "fy": fy}


def legs(cfg):
    """mechlib.biped(upper=False) for legs of any number of links. cfg as biped's, with links [(length, width,
    depth), ...] hip to ankle and leg_aims {side: [world direction per link]}; hip_cant as biped's. No foot is
    placed: the caller seats one on the last link's clevis (feet.py). The right leg's last link is re-solved
    (brokkr_kitbash.reach) so both ankles stand at one height. Returns {pelvis, legs: {side: {slew, hip_frame,
    links}}, waist}."""
    bpy, M, Matrix, Vector = _bl()
    sad = M.place("saddle", "Pelvis", **cfg["pelvis"])
    r, pin, out = cfg["pelvis"]["ring_r"], cfg["pin_r"], {}
    links = cfg["links"]
    for side in ("L", "R"):
        tag, sock = f"Leg{side}", "hip_l" if side == "L" else "hip_r"
        slew = M.place("slew_ring", f"{tag}.HipSlew", mat="machine", r=r, height=cfg["hip_h"], bolts=20, teeth=64)
        if cfg.get("hip_cant"):
            hip_frame = M.canted_hip(tag, sad, sock, slew, r, cfg["hip_cant"], -1 if side == "L" else 1)
        else:
            M.attach(slew, "base", sad, sock, 0 if side == "L" else 180)
            hip_frame = M.frame_at(M.local_sockets(sad)[sock].translation, (-1 if side == "L" else 1, 0, 0), (0, 0, 1))
        l1, w1, d1 = links[0]
        parts = [M.attach(M.place("thigh", f"{tag}.Thigh", length=l1, width=w1, depth=d1, pin_r=pin, ring_r=r), sock, slew, "top")]
        M.aim_roll(parts[0], (0, 0, 1), cfg["leg_aims"][side][0])
        for k, (length, w, d) in enumerate(links[1:], 1):
            part = M.attach(M.place("link", f"{tag}.Link{k}", length=length, width=w, depth=d, pin_r=pin), "tongue", parts[-1], "clevis")
            M.aim_roll(part, (0, 0, 1), cfg["leg_aims"][side][k])
            parts.append(part)
        if out:
            want = M.sockets(out["L"]["links"][-1])["clevis"].translation.z
            bpy.ops.brokkr_kitbash.reach(object_name=parts[-1].name, socket="clevis", height=want, direction_x=0.0, direction_y=0.0, direction_z=1.0)
            M.update()
        out[side] = {"slew": slew, "hip_frame": hip_frame, "links": parts}
    ring = cfg["pelvis"]["top_r"]
    waist = M.attach(M.place("slew_ring", "Waist", mat="machine", r=ring, height=cfg["waist_h"], bolts=30, teeth=90), "base", sad, "top")
    return dict(pelvis=sad, legs=out, waist=waist)
