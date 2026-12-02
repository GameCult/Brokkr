"""Goal-space animation retargeted onto a mechanical rig (mechrig.Model). No Blender: numpy and mathutils only.

A clip is goals, not joint angles (clips/*.json): a pelvis path, foot plants with lift arcs, a torso facing, an aim
point per weapon, fire events. Lengths are in the chassis's own measures (steps, hip heights, leg lengths, stance
half-widths), times in gait cycles, so one clip says the same thing to every chassis. Three stages:

  fit(model, clip)        the chassis's measures: hip height, leg length, lanes, the fore and aft reach of a flat
                          foot at walking height (found by solving, within the joint limits), and from them the
                          step; the gait period from the leg's pendulum time. Nothing here is typed per chassis.
  walk_goals / fight_goals   the clip evaluated for those measures, a goal set per frame, with the weight layer
                          applied in goal space (a sprung pelvis path that overshoots a stop, impact dips and nods
                          after each footfall, a torso that lags, recoil reactions), so planted feet stay planted.
  solve(model, fit, goals)   per frame, damped least squares on the rig's own axes, in order, clamped to their
                          limits: the pelvis and both legs together (planted feet weigh most, then the swing foot,
                          then the pelvis goals, so a goal the chassis has no axis for is given up rather than
                          paid for with a sliding foot), then the waist and arms for facing and aim. Returns the
                          poses and, per goal, how much of it the chassis attained.

Driven mechanisms are not solved here: Model.rams and Model.hoses are functions of the solved pose.
"""
import json
import math
from pathlib import Path

import numpy as np
from mathutils import Matrix, Vector

G = 9.81
FPS = 24


def clip(name):
    return json.loads((Path(__file__).resolve().parent / "clips" / f"{name}.json").read_text(encoding="utf-8"))


# --- the solver ----------------------------------------------------------------------------------------------------

def _cross(a, b):
    return np.array(Vector(a).cross(Vector(b)))


def ik(model, base, q, tasks, free, base_free=False, iters=12, damping=0.06, rest=None, rest_weight=0.0, centre="pelvis"):
    """Damped least squares over the DOFs in `free` (indices) and, with base_free, the root's six. tasks:
    (kind, name, target, weights): kind "point" (a Model point to a world position) or "dir" (a Model direction to
    a world direction); weights one number or three (per world axis). rest and rest_weight pull the free DOFs
    toward a pose. Returns (base, q, residual rows)."""
    q = np.array(q, dtype=float)
    free = list(free)
    col = {j: k for k, j in enumerate(free)}
    nb = 6 if base_free else 0
    n = nb + len(free)
    anc = {}
    for kind, name, _, _ in tasks:
        link = (model.points if kind == "point" else model.dirs)[name][0]
        if link not in anc:
            anc[link] = [j for j in model.chain(link) if j in col] if link >= 0 else []
    err = None
    for _ in range(iters):
        W = model.fk(base, q)
        c = model.point(W, centre)
        rows, errs = [], []
        for kind, name, target, weight in tasks:
            w = np.array([weight] * 3 if np.isscalar(weight) else weight, dtype=float)
            link = (model.points if kind == "point" else model.dirs)[name][0]
            cur = model.point(W, name) if kind == "point" else model.dir(W, name)
            J = np.zeros((3, n))
            if base_free:
                for k in range(3):
                    e = np.eye(3)[k]
                    if kind == "point":
                        J[:, k] = e
                        J[:, 3 + k] = _cross(e, cur - c)
                    else:
                        J[:, 3 + k] = _cross(e, cur)
            for j in anc[link]:
                Wp = W[model.parent[j]]
                a = (Wp.to_3x3() @ model.axis[j])
                if model.dofs[j]["kind"] == "slide":
                    J[:, nb + col[j]] = np.array(a) if kind == "point" else 0.0
                else:
                    J[:, nb + col[j]] = _cross(a, cur - Wp @ model.origin[j]) if kind == "point" else _cross(a, cur)
            rows.append(J * w[:, None])
            errs.append((np.array(target) - np.array(cur)) * w)
        if rest is not None and rest_weight:
            R = np.zeros((len(free), n))
            for k, j in enumerate(free):
                R[k, nb + k] = rest_weight
            rows.append(R)
            errs.append(rest_weight * (np.array([rest[j] for j in free]) - q[free]))
        J, err = np.vstack(rows), np.concatenate(errs)
        dq = np.linalg.solve(J.T @ J + damping ** 2 * np.eye(n), J.T @ err)
        big = np.abs(dq).max()
        if big > 0.35:
            dq *= 0.35 / big
        if base_free:
            turn = Vector(dq[3:6])
            base = Matrix.Translation(Vector(dq[0:3])) @ Matrix.Translation(c) @ (Matrix.Rotation(turn.length, 4, turn.normalized()) if turn.length > 1e-12 else Matrix.Identity(4)) @ Matrix.Translation(-c) @ base
        q[free] = np.clip(q[free] + dq[nb:], model.lo[free], model.hi[free])
    return base, q, err


# --- the chassis's measures ---------------------------------------------------------------------------------------

def _yaw(angle):
    return Vector((-math.sin(angle), math.cos(angle), 0.0))


def chains(model):
    legs = {s: model.chain(model.points[f"sole{s}"][0]) for s in "LR"}
    waist = [i for i, d in enumerate(model.dofs) if d["mechanism"] == "waist"]
    arms = {s: [j for j in model.chain(model.dirs[f"aim{s}"][0]) if j not in waist] for s in "LR"}
    slides = {d["side"]: i for i, d in enumerate(model.dofs) if d["kind"] == "slide"}
    return legs, waist, arms, slides


def foot_tasks(side, pos, pitch=0.0, heading=0.0, w=20.0, w_ori=None):
    """A sole at a position, flat but for `pitch` (toe up positive) and facing `heading`."""
    f = _yaw(heading)
    down = Vector((0, 0, -1)) * math.cos(pitch) - f * math.sin(pitch)      # toe up: the sole's normal tips back
    front = f * math.cos(pitch) + Vector((0, 0, 1)) * math.sin(pitch)
    w_ori = w if w_ori is None else w_ori
    return [("point", f"sole{side}", pos, w), ("dir", f"sole{side}.down", down, w_ori), ("dir", f"sole{side}.front", front, 0.5 * w_ori)]


def fit(model, c):
    """The measures a clip is scaled by, and the neutral stance it starts from."""
    legs, waist, arms, slides = chains(model)
    q0 = np.zeros(model.n)
    W0 = model.fk(Matrix.Identity(4), q0)
    P = {k: model.point(W0, k) for k in model.points}
    ground = min(P["soleL"].z, P["soleR"].z)
    hip = 0.5 * (P["hipL"].z + P["hipR"].z) - ground
    leg = sum((P[f"hip{s}"] - P[f"knee{s}"]).length + (P[f"knee{s}"] - P[f"ankle{s}"]).length + (P[f"ankle{s}"].z - P[f"sole{s}"].z) for s in "LR") / 2
    lane = {s: P[f"sole{s}"].x for s in "LR"}
    pelvis_up = P["pelvis"].z - ground - hip                                         # the pelvis point above the hip axis
    f = dict(hip=hip, leg=leg, lane=lane, ground=ground, half_width=0.5 * abs(lane["R"] - lane["L"]), pelvis_up=pelvis_up, pelvis_xy=(P["pelvis"].x, P["pelvis"].y))
    if "toeL" in P:
        f["foot_half"] = max(abs(P[f"{k}{s}"].y - P[f"sole{s}"].y) for k in ("toe", "heel") for s in "LR")
    f["period"] = c.get("cadence", 0.55) * 2 * math.pi * math.sqrt(leg / G)        # the gait cycle: a share of the leg's pendulum time
    z_walk = ground + hip * c["pelvis"]["height"] + pelvis_up
    f["z_walk"] = z_walk
    # the neutral stance: both feet flat in their lanes under the pelvis
    tasks = [("point", "pelvis", (P["pelvis"].x, P["pelvis"].y, z_walk), 5.0), ("dir", "pelvis.up", (0, 0, 1), 5.0), ("dir", "pelvis.front", (0, 1, 0), 5.0)]
    for s in "LR":
        tasks += foot_tasks(s, Vector((lane[s], P["pelvis"].y, ground)))
    base, q, _ = ik(model, Matrix.Identity(4), q0, tasks, legs["L"] + legs["R"], base_free=True, iters=80)
    f["stand"] = (base, q)
    # reach: how far fore and aft a flat sole goes at the walk's lowest pelvis, per leg, the lesser kept
    low = Matrix.Translation((0, 0, -c["pelvis"]["bob"] * hip)) @ base
    reach = {}
    for sign, key in ((1, "fore"), (-1, "aft")):
        best = []
        for s in "LR":
            qq, got, step = q.copy(), 0.0, 0.02 * leg
            for k in range(1, 80):
                d = k * step
                _, qq, _ = ik(model, low, qq, foot_tasks(s, Vector((lane[s], P["pelvis"].y + sign * d, ground))), legs[s], iters=25, damping=0.02)
                W = model.fk(low, qq)
                miss = (model.point(W, f"sole{s}") - Vector((lane[s], P["pelvis"].y + sign * d, ground))).length
                tilt = math.degrees(model.dir(W, f"sole{s}.down").angle(Vector((0, 0, -1))))
                if miss > 0.004 or tilt > 0.3:
                    break
                got = d
            best.append(got)
        reach[key] = min(best)
    f["reach"] = reach
    # the step (the distance between the feet at double support): the pelvis stands over the stance foot at mid-swing and
    # moves two steps a cycle, so a foot lands, and later lifts, duty steps from under it; that has to be within reach
    f["step"] = c["stride_use"] * min(reach["fore"], reach["aft"]) / c.get("duty", 0.64)
    return f


# --- the weight layer: goal-space dynamics --------------------------------------------------------------------------

def spring(target, dt, freq, zeta, lead=True):
    """A sprung follower of a goal channel (semi-implicit, substepped). With lead, the goal is fed forward by the
    spring's steady lag, so a steady walk is not left behind and a stop still overshoots."""
    w = 2 * math.pi * freq
    target = np.asarray(target, dtype=float)
    if lead:
        target = target + np.gradient(target, dt) * (2 * zeta / w)
    x, v, out = target[0], 0.0, []
    for t in target:
        for _ in range(8):
            h = dt / 8
            v += h * (w * w * (t - x) - 2 * zeta * w * v)
            x += h * v
        out.append(x)
    return np.array(out)


def ring(times, events, amp, freq, zeta):
    """The sum of damped sines started by events [(time, scale)]: what a struck mass does."""
    w = 2 * math.pi * freq
    out = np.zeros(len(times))
    for t0, k in events:
        tau = np.clip(times - t0, 0, None)
        out += np.where(times >= t0, k * amp * np.exp(-zeta * w * tau) * np.sin(w * math.sqrt(1 - zeta * zeta) * tau), 0.0)
    return out


def _smooth(r):
    r = np.clip(r, 0.0, 1.0)
    return r * r * r * (r * (6 * r - 15) + 10)


# --- clips to goals ---------------------------------------------------------------------------------------------------

def walk_goals(c, f, fps=FPS):
    """The walk clip for one chassis: per frame the pelvis goal, each foot's goal and whether it is planted, the
    torso's facing, each arm's aim direction. Also the footfalls and the gait's times."""
    T, s, hip, leg = f["period"], f["step"], f["hip"], f["leg"]
    duty, n_steps = c["duty"], c["steps"]
    swing = 1.0 - duty
    lead_in, hold = c["lead_in"], c["hold"]
    total = lead_in + 0.5 * (n_steps - 1) + swing + hold
    n = int(round(total * T * fps)) + 1
    t = np.arange(n) / fps
    u = t / T - lead_in                                                             # gait time in cycles; step k lifts at 0.5 k
    y0, ground = f["pelvis_xy"][1], f["ground"]
    # footfalls: step k by the left then the right; the first and last are half strides (feet end side by side)
    pos = {"L": y0, "R": y0}
    steps = []
    for k in range(n_steps):
        side = "LR"[k % 2]
        land = y0 + (k + 1) * s if k < n_steps - 1 else pos["LR"[(k + 1) % 2]]
        steps.append(dict(side=side, lift=0.5 * k, land=0.5 * k + swing, a=pos[side], b=land))
        pos[side] = land
    feet = {sd: dict(pos=np.zeros((n, 3)), pitch=np.zeros(n), planted=np.ones(n, bool)) for sd in "LR"}
    fc = c["foot"]
    for sd in "LR":
        feet[sd]["pos"][:] = (f["lane"][sd], y0, ground)
        for st in [x for x in steps if x["side"] == sd]:
            r = (u - st["lift"]) / swing
            air = (r > 0) & (r < 1)
            rr = np.clip(r, 0, 1)
            feet[sd]["pos"][:, 1] = np.where(r >= 1, st["b"], np.where(air, st["a"] + (st["b"] - st["a"]) * _smooth(rr), feet[sd]["pos"][:, 1]))
            arc = np.sin(math.pi * rr ** fc["arc_skew"]) ** 1.2                      # the lift comes early: the foot is carried, then set down
            feet[sd]["pos"][:, 2] = np.where(air, ground + fc["lift"] * leg * arc, feet[sd]["pos"][:, 2])
            off = np.sin(math.pi * np.clip(rr / 0.45, 0, 1))                         # heel up as it leaves, toe up as it comes down
            strike = np.sin(math.pi * np.clip((rr - 0.5) / 0.5, 0, 1))
            feet[sd]["pitch"] = np.where(air, math.radians(fc["strike_pitch"]) * strike - math.radians(fc["off_pitch"]) * off, feet[sd]["pitch"])
            feet[sd]["planted"] &= ~air
    # the pelvis: over the stance foot at each mid-swing, sprung so it gathers way and overshoots the stop
    keys_u = [-lead_in, -0.02] + [st["lift"] + 0.5 * swing for st in steps] + [steps[-1]["land"] + 0.12, total]
    keys_y = [y0, y0] + [pos_other for pos_other in _stance_y(steps, y0)] + [steps[-1]["b"], steps[-1]["b"]]
    wt = c["weight"]
    py_goal = np.interp(u, keys_u, keys_y)
    py = spring(py_goal, 1 / fps, wt["path_freq"] / T, wt["path_zeta"])
    walking = _smooth((u + 0.1) / 0.35) * (1 - _smooth((u - steps[-1]["land"] + 0.1) / 0.3))   # 1 while the gait runs
    pc = c["pelvis"]
    m0 = steps[0]["lift"] + 0.5 * swing
    landings = [(st["land"] * T + lead_in * T, 1.0 if 0 < k < n_steps - 1 else 0.6) for k, st in enumerate(steps)]
    pz = f["z_walk"] + pc["bob"] * hip * np.cos(4 * math.pi * (u - m0)) * walking + ring(t, landings, -wt["impact_dip"] * hip, wt["ring_freq"] / T, wt["ring_zeta"])
    px = f["pelvis_xy"][0] + pc["sway"] * f["half_width"] * np.cos(2 * math.pi * (u - m0)) * walking * (1 if f["lane"]["R"] > 0 else -1)
    acc = np.gradient(np.gradient(py, 1 / fps), 1 / fps)
    pitch = -math.radians(pc["lean"]) * walking + wt["brake_pitch"] * acc / G + ring(t, landings, -math.radians(wt["impact_nod"]), wt["ring_freq"] / T, wt["ring_zeta"])
    pitch = spring(pitch, 1 / fps, wt["pitch_freq"] / T, wt["pitch_zeta"], lead=False)
    yaw = -math.radians(pc["yaw"]) * np.cos(2 * math.pi * (u - swing)) * walking          # the hip of the foot that lands is forward
    roll = np.zeros(n)
    # the torso counters the stride and lags; the arms hold a carry aim that rides the impacts late
    tc, ac = c["torso"], c["arms"]
    torso = spring(math.radians(tc["counter"]) * np.cos(2 * math.pi * (u - swing)) * walking, 1 / fps, wt["torso_freq"] / T, wt["torso_zeta"], lead=False)
    elev = math.radians(ac["carry"]) + ring(t, landings, -math.radians(ac["impact_droop"]), 0.8 * wt["ring_freq"] / T, 0.25)
    arm_yaw = spring(-0.5 * torso, 1 / fps, 0.7 * wt["torso_freq"] / T, 0.4, lead=False)
    aims = {sd: [Vector((-math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e))) for a, e in zip(arm_yaw, elev)] for sd in "LR"}
    return dict(n=n, t=t, u=u, steps=steps, feet=feet, pelvis=dict(x=px, y=py, z=pz, pitch=pitch, yaw=yaw, roll=roll), torso=torso, aims=aims, aim_points=None,
                recoil={}, flashes=[], landings=landings)


def _stance_y(steps, y0):
    """Where the planted foot stands during each step's swing."""
    pos = {"L": y0, "R": y0}
    out = []
    for st in steps:
        out.append(pos["R" if st["side"] == "L" else "L"])
        pos[st["side"]] = st["b"]
    return out


def fight_goals(c, f, model, fps=FPS):
    """The fight clip: feet planted, a brace, the torso turned to each target with the arms aimed at it, shots with
    recoil and the chassis's reaction. Times in the clip are seconds for a chassis whose gait period is 2 s."""
    k = f["period"] / 2.0
    n = int(round(c["length"] * k * fps)) + 1
    t = np.arange(n) / fps
    hip, wt = f["hip"], c["weight"]
    legs, waist, arms, slides = chains(model)
    bearing, dist, height, brace = np.zeros(n), np.full(n, c["targets"][0]["range"] * hip), np.full(n, c["targets"][0]["height"] * hip), np.zeros(n)
    for trg in c["targets"]:
        a = _smooth((t - trg["at"] * k) / (trg["slew"] * k))
        bearing = bearing * (1 - a) + math.radians(trg["bearing"]) * a
        dist = dist * (1 - a) + trg["range"] * hip * a
        height = height * (1 - a) + trg["height"] * hip * a
        brace = np.maximum(brace * (1 - a), a) if trg.get("brace", True) else brace * (1 - a)
    torso = spring(bearing, 1 / fps, wt["torso_freq"] / k, wt["torso_zeta"], lead=False)
    aim_b = spring(bearing, 1 / fps, wt["aim_freq"] / k, wt["aim_zeta"], lead=False)          # the arms come on after the torso
    shots = [(sh["at"] * k, sh["side"], 1.0 if sh["side"] in slides else wt["beam_kick"]) for sh in c["shots"]]
    recoil = {}
    for sd, j in slides.items():
        r = np.zeros(n)
        for t0, side, _ in shots:
            if side == sd:
                tau = t - t0
                r += np.where(tau >= 0, np.exp(-tau / (wt["recoil_return"] * k)) * (1 - np.exp(-tau / 0.02)), 0.0)
        recoil[sd] = np.clip(-abs(model.lo[j]) * wt["recoil_stroke"] * r, model.lo[j], 0)
    sign = {"R": -1.0, "L": 1.0}                                                               # a gun on the right throws that shoulder back
    kick = [(t0, sign[sd] * kk) for t0, sd, kk in shots]
    hits = [(t0, kk) for t0, sd, kk in shots]
    torso = torso + ring(t, kick, math.radians(wt["kick_yaw"]), wt["ring_freq"] / k, wt["ring_zeta"])
    pitch = ring(t, hits, math.radians(wt["kick_pitch"]), wt["ring_freq"] / k, wt["ring_zeta"]) - math.radians(c["brace"]["lean"]) * brace
    py = f["pelvis_xy"][1] + ring(t, hits, -wt["kick_back"] * hip, wt["ring_freq"] / k, wt["ring_zeta"])
    pz = f["z_walk"] - c["brace"]["drop"] * hip * spring(brace, 1 / fps, 1.2 / k, 0.5, lead=False) + ring(t, hits, -0.3 * wt["kick_back"] * hip, 1.3 * wt["ring_freq"] / k, wt["ring_zeta"])
    climb = {sd: ring(t, [(t0, kk) for t0, s2, kk in shots if s2 == sd], math.radians(wt["muzzle_climb"]), 1.2 * wt["ring_freq"] / k, 0.3) for sd in "LR"}
    feet = {sd: dict(pos=np.tile((f["lane"][sd], f["pelvis_xy"][1], f["ground"]), (n, 1)), pitch=np.zeros(n), planted=np.ones(n, bool)) for sd in "LR"}
    target = [Vector((-math.sin(b) * d, math.cos(b) * d, f["ground"] + h)) for b, d, h in zip(aim_b, dist, height)]
    return dict(n=n, t=t, u=t / f["period"], steps=[], feet=feet, pelvis=dict(x=np.full(n, f["pelvis_xy"][0]), y=py, z=pz, pitch=pitch, yaw=np.zeros(n), roll=np.zeros(n)),
                torso=torso, aims=None, aim_points=target, climb=climb, recoil=recoil, flashes=[(int(round(t0 * fps)), sd, kk) for t0, sd, kk in shots], landings=[],
                true_target=[Vector((-math.sin(b) * d, math.cos(b) * d, f["ground"] + h)) for b, d, h in zip(bearing, dist, height)])


# --- goals to poses -----------------------------------------------------------------------------------------------------

def solve(model, f, g, log=None):
    """Every frame's pose (base, q) and the attainment report."""
    legs, waist, arms, slides = chains(model)
    leg_free = legs["L"] + legs["R"]
    upper = waist + [j for sd in "LR" for j in arms[sd] if model.dofs[j]["kind"] != "slide"]
    base, q = f["stand"][0].copy(), f["stand"][1].copy()
    rest = np.zeros(model.n)
    poses, rep = [], dict(slip=0.0, swing_miss=0.0, aim=0.0, sway=[0.0, 0.0], yaw=[0.0, 0.0], pelvis_z=0.0, pelvis_y=0.0, facing=0.0, limits={})
    plant = {}
    p = g["pelvis"]
    for i in range(g["n"]):
        up = Matrix.Rotation(p["yaw"][i], 3, "Z") @ Matrix.Rotation(p["pitch"][i], 3, "X") @ Matrix.Rotation(p["roll"][i], 3, "Y")
        tasks = [("point", "pelvis", (p["x"][i], p["y"][i], p["z"][i]), (0.6, 3.0, 3.0)), ("dir", "pelvis.up", up @ Vector((0, 0, 1)), 1.5), ("dir", "pelvis.front", up @ Vector((0, 1, 0)), 1.5)]
        for sd in "LR":
            ft = g["feet"][sd]
            planted = bool(ft["planted"][i])
            pos = Vector(ft["pos"][i])
            if not planted:                                                         # a pitched sole turns about its middle: lift it clear of the ground
                half = f.get("foot_half", 0.0)
                pos.z += abs(math.sin(ft["pitch"][i])) * half
            tasks += foot_tasks(sd, pos, ft["pitch"][i], 0.0, w=20.0 if planted else 6.0, w_ori=12.0 if planted else 3.0)
        base, q, _ = ik(model, base, q, tasks, leg_free, base_free=True, iters=60 if i == 0 else 10)
        W = model.fk(base, q)
        # the upper body, on the pelvis the legs left it
        ut = [("dir", "torso.front", _yaw(g["torso"][i]) , 2.0)]
        for sd in "LR":
            if g["aim_points"] is not None:
                d = (g["aim_points"][i] - model.point(W, f"muzzle{sd}")).normalized()
                e = g["climb"][sd][i]
                d = (d * math.cos(e) + Vector((0, 0, 1)) * math.sin(e)).normalized()
            else:
                d = Matrix.Rotation(g["torso"][i], 3, "Z") @ g["aims"][sd][i]
            ut.append(("dir", f"aim{sd}", d, 2.0))
        for sd, j in slides.items():
            q[j] = g["recoil"][sd][i] if sd in g["recoil"] else 0.0
        base, q, _ = ik(model, base, q, ut, upper, iters=40 if i == 0 else 8, rest=rest, rest_weight=0.08)
        W = model.fk(base, q)
        poses.append((base.copy(), q.copy()))
        # attainment
        for sd in "LR":
            ft = g["feet"][sd]
            sole = model.point(W, f"sole{sd}")
            if ft["planted"][i]:
                rep["slip"] = max(rep["slip"], (sole - Vector(ft["pos"][i])).length)
                rep["tilt"] = max(rep.get("tilt", 0.0), math.degrees(model.dir(W, f"sole{sd}.down").angle(Vector((0, 0, -1)))))
            else:
                rep["swing_miss"] = max(rep["swing_miss"], (sole - Vector(ft["pos"][i])).length - abs(math.sin(ft["pitch"][i])) * f.get("foot_half", 0.0))
            if True:
                rep["aim"] = max(rep["aim"], math.degrees(model.dir(W, f"aim{sd}").angle(ut[1 + "LR".index(sd)][2])))
        pel = model.point(W, "pelvis")
        front = model.dir(W, "pelvis.front")
        got_yaw = math.atan2(-front.x, front.y)
        rep["sway"][0] += (pel.x - f["pelvis_xy"][0]) * (p["x"][i] - f["pelvis_xy"][0])
        rep["sway"][1] += (p["x"][i] - f["pelvis_xy"][0]) ** 2
        rep["yaw"][0] += got_yaw * p["yaw"][i]
        rep["yaw"][1] += p["yaw"][i] ** 2
        rep["pelvis_z"] = max(rep["pelvis_z"], abs(pel.z - p["z"][i]))
        rep["pelvis_y"] = max(rep["pelvis_y"], abs(pel.y - p["y"][i]))
        tf = model.dir(W, "torso.front")
        rep["facing"] = max(rep["facing"], abs(math.degrees(math.atan2(-tf.x, tf.y) - g["torso"][i])))
        for j in range(model.n):
            if model.dofs[j]["kind"] != "slide" and (q[j] <= model.lo[j] + 1e-6 or q[j] >= model.hi[j] - 1e-6):
                rep["limits"][model.dofs[j]["name"]] = rep["limits"].get(model.dofs[j]["name"], 0) + 1
        if log and i % 48 == 0:
            log(f"  solved {i}/{g['n']}")
    rep["sway"] = rep["sway"][0] / rep["sway"][1] if rep["sway"][1] > 1e-9 else None
    rep["yaw"] = rep["yaw"][0] / rep["yaw"][1] if rep["yaw"][1] > 1e-9 else None
    return poses, rep


def mechanisms(model, poses):
    """The driven mechanisms over a solved clip: per ram the least it kept of each seat margin, its travel and the
    worst the far pin left its plane; per hose its stretch range."""
    rams, hoses = {}, {}
    for base, q in poses:
        W = model.fk(base, q)
        for name, r in model.rams(W).items():
            m = rams.setdefault(name, dict(bottom=1e9, gland=1e9, travel=[1e9, -1e9], off_plane=0.0))
            m["bottom"], m["gland"] = min(m["bottom"], r["bottom"]), min(m["gland"], r["gland"])
            m["travel"] = [min(m["travel"][0], r["travel"]), max(m["travel"][1], r["travel"])]
            m["off_plane"] = max(m["off_plane"], r["off_plane"])
        for name, s in model.hoses(W).items():
            h = hoses.setdefault(name, [1e9, -1e9])
            hoses[name] = [min(h[0], s), max(h[1], s)]
    return rams, hoses
