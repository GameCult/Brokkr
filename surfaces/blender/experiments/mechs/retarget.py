"""Goal-space animation retargeted onto a mechanical rig (mechrig.Model). No Blender: numpy and mathutils only.

A clip is goals, not joint angles (clips/*.json): a pelvis path with its heading, foot plants with lift arcs, a
torso facing, an aim point per weapon, fire events, hits taken. Lengths are in the chassis's own measures (steps,
hip heights, leg lengths, stance half-widths), gait times in gait cycles, so one clip says the same thing to every
chassis; a clip may name a `base` clip and state only what it changes (run.json is walk.json at a faster cadence).

  fit(model, clip)        the chassis's measures: hip height, leg length, lanes, the fore and aft reach of a flat
                          foot at walking height (found by solving, within the joint limits), and from them the
                          step; the gait period from the leg's pendulum time. Nothing here is typed per chassis.
  walk_goals(clip, fit)   a gait along a path that may turn: per frame the pelvis goal and heading, each foot's goal,
                          heading and whether it is planted, the torso's facing, the arms' carry. The weight layer is
                          applied in goal space (a sprung progress that overshoots a stop, impact dips and nods
                          after each footfall, a torso that lags), so planted feet stay planted. With a duty under
                          a half both feet are in the air between plants: a run. `extra` adds steps out of gait.
  duel_goals(clip, fits, models)   two chassis in one scene: each advances by its own gait, turns its torso to the
                          other and aims, fires (recoil and its reaction) and is hit: a shove, a pitch, a twist and
                          a step back, all as goals, so the stagger is solved like the walk.
  solve(model, fit, goals)   per frame, damped least squares on the rig's own axes, in order, clamped to their
                          limits: the pelvis and both legs together (planted feet weigh most, then the swing foot,
                          then the pelvis goals, so a goal the chassis has no axis for is given up rather than
                          paid for with a sliding foot), then the waist and arms for facing and aim. Returns the
                          poses and, per goal, how much of it the chassis attained.
  comply(model, goals, clip)   the load-path cylinders: the load each leg carries from the gait's phase (its share of
                          the weight while planted, a spike as it lands, more when the chassis is hit), each strut
                          stepped as a damped spring (Model.strut_step), and the pelvis let down by a share of the
                          settle the legs' geometry asks for, which is what strokes the cylinders.
  mechanisms(model, poses)   the driven mechanisms over a solved clip: Model.rams and Model.hoses, their extremes.
"""
import json
import math
from pathlib import Path

import numpy as np
from mathutils import Matrix, Vector

G = 9.81
FPS = 24


def _merge(base, over):
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def clip(name):
    """A clip by name; one that names a `base` is that clip with its own entries laid over it."""
    c = json.loads((Path(__file__).resolve().parent / "clips" / f"{name}.json").read_text(encoding="utf-8"))
    return _merge(clip(c["base"]), c) if "base" in c else c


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
            w = np.diag(w) if w.ndim == 1 else w                                      # three numbers weigh the world axes; a matrix weighs any frame's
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
            rows.append(w @ J)
            errs.append(w @ (np.array(target) - np.array(cur)))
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
    # the load-path struts: a leg is a closed chain from a planted foot to the pelvis, so its cylinders stroke only as
    # the pelvis comes down. `strut_ratio` is their stroke per metre the pelvis sinks, found by sinking it: positive where
    # they close, negative where they draw out (a cylinder behind the ankle holds the shin back, and yields by lengthening)
    if model.data.get("struts"):
        eps = 0.01 * hip
        tk = [("point", "pelvis", (P["pelvis"].x, P["pelvis"].y, z_walk - eps), 5.0)] + tasks[1:]
        b2, q2, _ = ik(model, base, q, tk, legs["L"] + legs["R"], base_free=True, iters=60)
        Ra, Rb = model.rams(model.fk(base, q)), model.rams(model.fk(b2, q2))
        names = [nm for st in model.data["struts"] for nm in st["rams"]]
        f["strut_ratio"] = sum(Ra[nm]["length"] - Rb[nm]["length"] for nm in names) / len(names) / eps
    # reach: how far fore and aft a flat sole goes at the walk's lowest pelvis, per leg, the lesser kept
    low = Matrix.Translation((0, 0, -(abs(c["pelvis"]["bob"]) + c.get("weight", {}).get("impact_dip", 0.0)) * hip)) @ base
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

def _right(angle):
    return Vector((math.cos(angle), math.sin(angle), 0.0))


def _wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def walk_goals(c, f, fps=FPS, origin=None, heading=0.0, length=0.0, extra=()):
    """The gait clip for one chassis, from `origin` (the pelvis point's x, y) facing `heading`, lasting at least
    `length` seconds. The path is a chain of nodes a step apart; c["turn"] degrees are turned over it, evenly, a
    node at a time. extra: steps out of gait [(side, seconds, (dx, dy))], each a foot lifted at that time and set
    down that far from where it stood (a stagger). Returns per frame the pelvis goal (x, y, z, pitch, yaw, roll,
    its heading and its path's centre), each foot's goal, the torso's facing and the arms' carry."""
    T, s, hip, leg = f["period"], f["step"], f["hip"], f["leg"]
    duty, n_steps = c["duty"], c["steps"]
    swing = 1.0 - duty
    lead_in, hold = c["lead_in"], c["hold"]
    total = max(lead_in + 0.5 * (n_steps - 1) + swing + hold, length / T)
    n = int(round(total * T * fps)) + 1
    t = np.arange(n) / fps
    u = t / T - lead_in                                                             # gait time in cycles; step k lifts at 0.5 k
    origin = Vector((origin[0], origin[1], 0.0)) if origin is not None else Vector((f["pelvis_xy"][0], f["pelvis_xy"][1], 0.0))
    ground = f["ground"]
    off = {sd: f["lane"][sd] - f["pelvis_xy"][0] for sd in "LR"}
    # the path: node j is where the pelvis stands over the foot that step j-1 set down
    turn = math.radians(c.get("turn", 0.0)) / max(1, n_steps - 1)
    nodes, th = [origin.copy()], [heading]
    for j in range(1, n_steps):
        th.append(th[-1] + turn)
        nodes.append(nodes[-1] + _yaw(0.5 * (th[-2] + th[-1])) * s)
    # footfalls: step k by the left then the right; the last sets its foot beside the other
    first = c.get("first", "L")
    order = first + ("R" if first == "L" else "L")
    stand = {sd: (origin + _right(heading) * off[sd], heading) for sd in "LR"}
    steps = []
    for k in range(n_steps):
        side = order[k % 2]
        j = min(k + 1, n_steps - 1)
        land = (nodes[j] + _right(th[j]) * off[side], th[j])
        steps.append(dict(side=side, lift=0.5 * k, land=0.5 * k + swing, a=list(stand[side][0]), b=list(land[0]), ha=stand[side][1], hb=land[1]))
        stand[side] = land
    gait_end = steps[-1]["land"]
    for side, at, (dx, dy) in extra:
        lift = at / T - lead_in
        b = stand[side][0] + Vector((dx, dy, 0.0))
        steps.append(dict(side=side, lift=lift, land=lift + 0.8 * swing, a=list(stand[side][0]), b=list(b), ha=stand[side][1], hb=stand[side][1], extra=True))
        stand[side] = (b, stand[side][1])
    feet = {sd: dict(pos=np.zeros((n, 3)), pitch=np.zeros(n), heading=np.full(n, heading), planted=np.ones(n, bool)) for sd in "LR"}
    fc = c["foot"]
    for sd in "LR":
        p0 = origin + _right(heading) * off[sd]
        feet[sd]["pos"][:] = (p0.x, p0.y, ground)
        for st in [x for x in steps if x["side"] == sd]:
            r = (u - st["lift"]) / (st["land"] - st["lift"])
            air = (r > 0) & (r < 1)
            rr = np.clip(r, 0, 1)
            e = _smooth(rr)
            for ax in (0, 1):
                feet[sd]["pos"][:, ax] = np.where(r >= 1, st["b"][ax], np.where(air, st["a"][ax] + (st["b"][ax] - st["a"][ax]) * e, feet[sd]["pos"][:, ax]))
            feet[sd]["heading"] = np.where(r >= 1, st["hb"], np.where(air, st["ha"] + (st["hb"] - st["ha"]) * e, feet[sd]["heading"]))
            arc = np.sin(math.pi * rr ** fc["arc_skew"]) ** 1.2                      # the lift comes early: the foot is carried, then set down
            feet[sd]["pos"][:, 2] = np.where(air, ground + fc["lift"] * leg * arc * (0.6 if st.get("extra") else 1.0), feet[sd]["pos"][:, 2])
            lift_off = np.sin(math.pi * np.clip(rr / 0.45, 0, 1))                    # heel up as it leaves, toe up as it comes down
            strike = np.sin(math.pi * np.clip((rr - 0.5) / 0.5, 0, 1))
            feet[sd]["pitch"] = np.where(air, math.radians(fc["strike_pitch"]) * strike - math.radians(fc["off_pitch"]) * lift_off, feet[sd]["pitch"])
            feet[sd]["planted"] &= ~air
    # the pelvis: over the stance foot's node at each mid-swing; its progress along the nodes is sprung, so it gathers
    # way and overshoots the stop
    gait = steps[:n_steps]
    keys_u = [-lead_in - 1.0, -0.02] + [st["lift"] + 0.5 * swing for st in gait] + [gait_end + 0.12, max(total, gait_end + 0.2)]
    keys_j = [0.0, 0.0] + [float(k) for k in range(n_steps)] + [n_steps - 1.0, n_steps - 1.0]
    wt = c["weight"]
    prog = spring(np.interp(u, keys_u, keys_j), 1 / fps, wt["path_freq"] / T, wt["path_zeta"])
    jj = np.arange(n_steps, dtype=float)
    ext = lambda arr: np.interp(prog, jj, arr) + np.where(prog > n_steps - 1, (prog - (n_steps - 1)) * (arr[-1] - arr[-2] if n_steps > 1 else 0.0), 0.0) \
        + np.where(prog < 0, prog * (arr[1] - arr[0] if n_steps > 1 else 0.0), 0.0)
    cx, cy = ext(np.array([p.x for p in nodes])), ext(np.array([p.y for p in nodes]))
    head = np.interp(prog, jj, np.array(th))
    walking = _smooth((u + 0.1) / 0.35) * (1 - _smooth((u - gait_end + 0.1) / 0.3))   # 1 while the gait runs
    pc = c["pelvis"]
    m0 = gait[0]["lift"] + 0.5 * swing
    landings = [(st["land"] * T + lead_in * T, (1.0 if 0 < k < n_steps - 1 else 0.6) if k < n_steps else 0.8) for k, st in enumerate(steps)]
    pz = f["z_walk"] + pc["bob"] * hip * np.cos(4 * math.pi * (u - m0)) * walking + ring(t, landings, -wt["impact_dip"] * hip, wt["ring_freq"] / T, wt["ring_zeta"])
    sway = pc["sway"] * f["half_width"] * np.cos(2 * math.pi * (u - m0)) * walking * (1 if off[order[1]] > 0 else -1)     # toward the stance foot
    speed = np.gradient(prog, 1 / fps) * s
    acc = np.gradient(speed, 1 / fps)
    pitch = -math.radians(pc["lean"]) * walking + np.clip(wt["brake_pitch"] * acc / G, -0.12, 0.12) + ring(t, landings, -math.radians(wt["impact_nod"]), wt["ring_freq"] / T, wt["ring_zeta"])
    pitch = spring(pitch, 1 / fps, wt["pitch_freq"] / T, wt["pitch_zeta"], lead=False)
    swing_sign = 1.0 if first == "L" else -1.0
    yaw = -math.radians(pc["yaw"]) * np.cos(2 * math.pi * (u - swing)) * walking * swing_sign         # the hip of the foot that lands is forward
    roll = np.zeros(n)
    px, py = cx + sway * np.cos(head), cy + sway * np.sin(head)
    # the torso counters the stride and lags; the arms hold a carry aim that rides the impacts late
    tc, ac = c["torso"], c["arms"]
    counter = spring(math.radians(tc["counter"]) * np.cos(2 * math.pi * (u - swing)) * walking * swing_sign, 1 / fps, wt["torso_freq"] / T, wt["torso_zeta"], lead=False)
    elev = math.radians(ac["carry"]) + ring(t, landings, -math.radians(ac["impact_droop"]), 0.8 * wt["ring_freq"] / T, 0.25)
    arm_yaw = spring(-0.5 * counter, 1 / fps, 0.7 * wt["torso_freq"] / T, 0.4, lead=False)
    aims = {sd: [Vector((-math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e))) for a, e in zip(arm_yaw, elev)] for sd in "LR"}
    return dict(n=n, t=t, u=u, steps=steps, feet=feet, start=(origin.x, origin.y, heading), nodes=[list(p) for p in nodes], stand=stand,
                pelvis=dict(x=px, y=py, z=pz, pitch=pitch, yaw=head + yaw, roll=roll, heading=head, cx=cx, cy=cy, sway=sway, gait_yaw=yaw),
                torso=head + counter, aims=aims, aim_points=None, aim_mix=np.zeros(n), climb={sd: np.zeros(n) for sd in "LR"}, recoil={}, flashes=[], landings=landings)


def duel_goals(c, fits, models, fps=FPS):
    """The duel clip for both chassis: {who: goals}. Times are seconds. Each actor walks its own gait clip from its
    start, then stands; from `track` its torso faces the other and from `aim` its arms point at the other's
    torso; each shot kicks it (a weapon on a recoil slide whole, a beam by beam_kick) and each hit shoves it along
    the shot's line, pitches it back, twists its torso and, when hard enough, makes it step back."""
    wt, sg = c["weight"], c["stagger"]
    walks, out = {}, {}
    for who, a in c["actors"].items():
        f = fits[who]
        gc = _merge(clip(a["gait"]), a.get("change", {}))
        other = c["actors"][a["target"]]
        line = Vector((a["start"][0] - other["start"][0], a["start"][1] - other["start"][1], 0.0)).normalized()     # the way a hit from the other shoves
        extra, sides = [], "RL"
        for k, h in enumerate([h for h in c["hits"] if h["on"] == who and h["strength"] >= sg["threshold"]]):
            back = sg["step"] * f["step"] * h["strength"]
            extra.append((sides[k % 2], h["at"] + sg["delay"], (line.x * back, line.y * back)))
        walks[who] = (walk_goals(gc, f, fps, origin=a["start"][:2], heading=math.radians(a["start"][2]), length=c["length"], extra=extra), line, extra)
    n = min(g["n"] for g, _, _ in walks.values())
    for who, a in c["actors"].items():
        g, line, extra = walks[who]
        f, model = fits[who], models[who]
        hip, T = f["hip"], f["period"]
        og, of = walks[a["target"]][0], fits[a["target"]]
        for k, v in list(g.items()):                                               # both actors run the same number of frames
            if isinstance(v, np.ndarray):
                g[k] = v[:n]
        for sd in "LR":
            g["feet"][sd] = {k: v[:n] for k, v in g["feet"][sd].items()}
            g["aims"][sd] = g["aims"][sd][:n]
        p = {k: v[:n].copy() for k, v in g["pelvis"].items()}
        g["n"], g["pelvis"] = n, p
        t = g["t"]
        legs, waist, arms, slides = chains(model)
        # facing and aim: the other's pelvis goal, its torso a quarter hip above
        dx, dy = og["pelvis"]["x"][:n] - p["x"], og["pelvis"]["y"][:n] - p["y"]
        bearing = p["heading"] + np.array([_wrap(b) for b in np.arctan2(-dx, dy) - p["heading"]])
        track = _smooth((t - a["track"]) / 1.2)
        torso = spring(g["torso"] * (1 - track) + bearing * track, 1 / fps, wt["torso_freq"], wt["torso_zeta"], lead=False)
        g["aim_mix"] = spring(_smooth((t - a["aim"]) / 1.0), 1 / fps, wt["aim_freq"], wt["aim_zeta"], lead=False)
        g["aim_points"] = [Vector((x, y, of["ground"] + of["hip"] * 1.25)) for x, y in zip(og["pelvis"]["x"][:n], og["pelvis"]["y"][:n])]
        # shots: recoil on a slide, and the chassis's reaction
        shots = [(sh["at"], sh["weapon"], 1.0 if sh["weapon"] in slides else wt["missile_kick"] if sh["weapon"] == "battery" else wt["beam_kick"]) for sh in c["shots"] if sh["by"] == who]
        for sd, j in slides.items():
            r = np.zeros(n)
            for t0, w, _ in shots:
                if w == sd:
                    tau = t - t0
                    r += np.where(tau >= 0, np.exp(-tau / wt["recoil_return"]) * (1 - np.exp(-tau / 0.02)), 0.0)
            g["recoil"][sd] = np.clip(-abs(model.lo[j]) * wt["recoil_stroke"] * r, model.lo[j], 0)
        sign = {"R": -1.0, "L": 1.0, "battery": -0.5}                               # a gun on the right throws that shoulder back
        fq, zt = wt["ring_freq"], wt["ring_zeta"]
        torso = torso + ring(t, [(t0, sign[w] * kk) for t0, w, kk in shots], math.radians(wt["kick_yaw"]), fq, zt)
        pitch = ring(t, [(t0, kk) for t0, w, kk in shots], math.radians(wt["kick_pitch"]), fq, zt)
        back = ring(t, [(t0, kk) for t0, w, kk in shots], wt["kick_back"] * hip, fq, zt)
        for sd in "LR":
            g["climb"][sd] = ring(t, [(t0, kk) for t0, w, kk in shots if w == sd], math.radians(wt["muzzle_climb"]), 1.2 * fq, 0.3)
        g["flashes"] = [(int(round(t0 * fps)), w, kk) for t0, w, kk in shots if w in "LR"]
        # hits: a shove along the shot's line, a pitch back, a twist, a dip, and the pelvis following the foot that steps back
        hits = [(h["at"], h["strength"]) for h in c["hits"] if h["on"] == who]
        shove = ring(t, hits, sg["shove"] * hip, sg["freq"], sg["zeta"]) + back
        for side, at, (ex, ey) in extra:
            follow = spring(_smooth((t - at) / (0.8 * (1 - 0.64) * T)), 1 / fps, sg["freq"], 0.45, lead=False)
            p["x"] += 0.5 * ex * follow
            p["y"] += 0.5 * ey * follow
            p["cx"] += 0.5 * ex * follow
            p["cy"] += 0.5 * ey * follow
        p["x"] += line.x * shove
        p["y"] += line.y * shove
        facing_hit = -line.dot(_yaw(g["start"][2] + math.radians(c["actors"][who].get("turn", 0.0))))   # 1: hit from the front
        p["pitch"] = p["pitch"] + pitch + facing_hit * ring(t, hits, math.radians(sg["pitch"]), sg["freq"], sg["zeta"])
        p["z"] = p["z"] + ring(t, hits, -sg["dip"] * hip, 1.3 * sg["freq"], sg["zeta"])
        torso = torso + ring(t, [(t0, kk * (1 if i % 2 == 0 else -1)) for i, (t0, kk) in enumerate(hits)], math.radians(sg["twist"]), sg["freq"], sg["zeta"])
        g["torso"] = torso
        g["hits"] = hits
        out[who] = g
    return out


def comply(model, f, g, c, fps=FPS, hits=()):
    """The load-path cylinders over a clip, in place. A leg's load comes from the gait's phase: its share of the
    weight while planted, a spike as it lands, more when the chassis is hit [(seconds, strength)]. Each strut is
    stepped as a damped spring under it (Model.strut_step): g["strut"][side] is its record's stroke. The pelvis
    goal comes down by the carrying legs' stroke over f["strut_ratio"], which is what strokes the cylinders that
    far: the whole chassis sinks into each step, and solve() reports how far the cylinders then stand from their
    records."""
    sc = c.get("strut", {})
    spike, spike_t = sc.get("spike", 0.9), sc.get("spike_time", 0.07)
    n, t = g["n"], g["t"]
    planted = {sd: g["feet"][sd]["planted"].astype(float) for sd in "LR"}
    both = planted["L"] + planted["R"]
    struts = {st["side"]: st for st in model.data["struts"]}
    load = {}
    for sd in "LR":
        carried = spring(np.where(both > 0, planted[sd] / np.maximum(both, 1.0), 0.0), 1 / fps, 4.0, 1.0, lead=False)      # the weight comes on over a tenth of a second
        for t0 in [t[i] for i in range(1, n) if planted[sd][i] and not planted[sd][i - 1]]:
            carried = carried + np.where(t >= t0, spike * np.exp(-(t - t0) / spike_t), 0.0)
        for t0, k in hits:
            carried = carried + np.where(t >= t0, 0.8 * k * np.exp(-(t - t0) / 0.1), 0.0)
        load[sd] = carried * planted[sd]
    state, x = {}, {sd: np.zeros(n) for sd in "LR"}
    for i in range(n):
        got = model.strut_step(state, {struts[sd]["name"]: load[sd][i] for sd in struts}, 1 / fps)
        for sd in struts:
            x[sd][i] = got[struts[sd]["name"]]
    total = load["L"] + load["R"]
    carried = spring(np.where(total > 1e-6, (x["L"] * load["L"] + x["R"] * load["R"]) / np.maximum(total, 1e-6), 0.0), 1 / fps, 6.0, 1.0, lead=False)
    g["load"], g["strut"], g["sink"] = load, x, carried / abs(f["strut_ratio"])
    g["pelvis"]["z"] = g["pelvis"]["z"] - g["sink"]
    return g


# --- goals to poses -----------------------------------------------------------------------------------------------------

def solve(model, f, g, log=None):
    """Every frame's pose (base, q) and the attainment report."""
    legs, waist, arms, slides = chains(model)
    leg_free = legs["L"] + legs["R"]
    upper = waist + [j for sd in "LR" for j in arms[sd] if model.dofs[j]["kind"] != "slide"]
    x0, y0, h0 = g["start"]
    pivot = Vector((f["pelvis_xy"][0], f["pelvis_xy"][1], 0.0))
    base = Matrix.Translation((x0 - pivot.x, y0 - pivot.y, 0.0)) @ Matrix.Translation(pivot) @ Matrix.Rotation(h0, 4, "Z") @ Matrix.Translation(-pivot) @ f["stand"][0]
    q = f["stand"][1].copy()
    rest = np.zeros(model.n)
    poses, rep = [], dict(slip=0.0, creep=0.0, twist=0.0, swing_miss=0.0, aim=0.0, sway=[0.0, 0.0], yaw=[0.0, 0.0], heading=0.0, pelvis_z=0.0, path=0.0, facing=0.0, tilt=0.0, limits={})
    p = g["pelvis"]
    last = {}
    for i in range(g["n"]):
        hd = p["heading"][i]
        up = Matrix.Rotation(p["yaw"][i], 3, "Z") @ Matrix.Rotation(p["pitch"][i], 3, "X") @ Matrix.Rotation(p["roll"][i], 3, "Y")
        frame = np.array([list(_right(hd)), list(_yaw(hd)), [0, 0, 1]])              # rows: across the path, along it, up
        tasks = [("point", "pelvis", (p["x"][i], p["y"][i], p["z"][i]), np.diag([0.6, 3.0, 3.0]) @ frame), ("dir", "pelvis.up", up @ Vector((0, 0, 1)), 3.0), ("dir", "pelvis.front", up @ Vector((0, 1, 0)), 6.0)]
        for sd in "LR":
            ft = g["feet"][sd]
            planted = bool(ft["planted"][i])
            pos = Vector(ft["pos"][i])
            if not planted:                                                         # a pitched sole turns about its middle: lift it clear of the ground
                pos.z += abs(math.sin(ft["pitch"][i])) * f.get("foot_half", 0.0)
            tasks += foot_tasks(sd, pos, ft["pitch"][i], ft["heading"][i], w=40.0 if planted else 6.0, w_ori=24.0 if planted else 3.0)
        base, q, _ = ik(model, base, q, tasks, leg_free, base_free=True, iters=80 if i == 0 else 10)
        W = model.fk(base, q)
        if g.get("strut") is not None:                                              # the cylinders against their records: the stroke the sink gave them
            if i % 4 == 0 and g["sink"][i] > 1e-4 and g["feet"]["L"]["planted"][i] != g["feet"]["R"]["planted"][i]:
                free = [("point", "pelvis", (p["x"][i], p["y"][i], p["z"][i] + g["sink"][i]), tasks[0][3])] + tasks[1:]
                Wf = model.fk(*ik(model, base, q, free, leg_free, base_free=True, iters=8)[:2])
                sd = "L" if g["feet"]["L"]["planted"][i] else "R"
                Ra, Rb = model.rams(Wf), model.rams(W)
                for st in [st for st in model.data["struts"] if st["side"] == sd]:
                    stroke = sum(Ra[nm]["length"] - Rb[nm]["length"] for nm in st["rams"]) / len(st["rams"]) * (1 if f["strut_ratio"] > 0 else -1)
                    rep["strut_miss"] = max(rep.get("strut_miss", 0.0), abs(stroke - g["strut"][sd][i]))
            rep["settle"] = max(rep.get("settle", 0.0), max(g["strut"][sd][i] for sd in "LR"))
            rep["sink"] = max(rep.get("sink", 0.0), g["sink"][i])
        # the upper body, on the pelvis the legs left it
        ut = [("dir", "torso.front", _yaw(g["torso"][i]), 2.0)]
        for sd in "LR":
            d = Matrix.Rotation(g["torso"][i], 3, "Z") @ g["aims"][sd][i]
            mix = g["aim_mix"][i] if g["aim_points"] is not None else 0.0
            if mix > 1e-4:
                at = (g["aim_points"][i] - model.point(W, f"muzzle{sd}")).normalized()
                e = g["climb"][sd][i]
                at = (at * math.cos(e) + Vector((0, 0, 1)) * math.sin(e)).normalized()
                d = d.slerp(at, min(1.0, mix))
            ut.append(("dir", f"aim{sd}", d, 2.0))
        for sd, j in slides.items():
            q[j] = g["recoil"][sd][i] if sd in g["recoil"] else 0.0
        base, q, _ = ik(model, base, q, ut, upper, iters=40 if i == 0 else 8, rest=rest, rest_weight=0.08)
        W = model.fk(base, q)
        poses.append((base.copy(), q.copy()))
        # attainment
        for sd in "LR":
            ft = g["feet"][sd]
            sole, front = model.point(W, f"sole{sd}"), model.dir(W, f"sole{sd}.front")
            if ft["planted"][i]:
                rep["slip"] = max(rep["slip"], (sole - Vector(ft["pos"][i])).length)
                rep["tilt"] = max(rep["tilt"], math.degrees(model.dir(W, f"sole{sd}.down").angle(Vector((0, 0, -1)))))
                if sd in last and i > 0 and g["feet"][sd]["planted"][i - 1]:        # what the eye sees: a planted sole moving between frames
                    rep["creep"] = max(rep["creep"], (sole - last[sd][0]).length)
                    rep["twist"] = max(rep["twist"], math.degrees(front.angle(last[sd][1])))
            else:
                rep["swing_miss"] = max(rep["swing_miss"], (sole - Vector(ft["pos"][i])).length - abs(math.sin(ft["pitch"][i])) * f.get("foot_half", 0.0))
            last[sd] = (sole, front)
            rep["aim"] = max(rep["aim"], math.degrees(model.dir(W, f"aim{sd}").angle(ut[1 + "LR".index(sd)][2])))
        pel = model.point(W, "pelvis")
        front = model.dir(W, "pelvis.front")
        got_yaw = math.atan2(-front.x, front.y)
        off = pel - Vector((p["cx"][i], p["cy"][i], pel.z))
        rep["sway"][0] += off.dot(_right(hd)) * p["sway"][i]
        rep["sway"][1] += p["sway"][i] ** 2
        rep["yaw"][0] += _wrap(got_yaw - hd) * p["gait_yaw"][i]
        rep["yaw"][1] += p["gait_yaw"][i] ** 2
        rep["heading"] = max(rep["heading"], abs(math.degrees(_wrap(got_yaw - p["yaw"][i]))))
        rep["pelvis_z"] = max(rep["pelvis_z"], abs(pel.z - p["z"][i]))
        rep["path"] = max(rep["path"], abs((pel - Vector((p["x"][i], p["y"][i], pel.z))).dot(_yaw(hd))))
        tf = model.dir(W, "torso.front")
        rep["facing"] = max(rep["facing"], abs(math.degrees(_wrap(math.atan2(-tf.x, tf.y) - g["torso"][i]))))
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
    worst the far pin left its plane; per hose the range of its length, of its ends' distance and of its bow, and
    its tightest bend."""
    rams, hoses = {}, {}
    for base, q in poses:
        W = model.fk(base, q)
        for name, r in model.rams(W).items():
            m = rams.setdefault(name, dict(bottom=1e9, gland=1e9, travel=[1e9, -1e9], off_plane=0.0))
            m["bottom"], m["gland"] = min(m["bottom"], r["bottom"]), min(m["gland"], r["gland"])
            m["travel"] = [min(m["travel"][0], r["travel"]), max(m["travel"][1], r["travel"])]
            m["off_plane"] = max(m["off_plane"], r["off_plane"])
        for name, s in model.hoses(W).items():
            h = hoses.setdefault(name, dict(stretch=[1e9, -1e9], chord=[1e9, -1e9], bow=[1e9, -1e9], bend=1e9))
            for k in ("stretch", "chord", "bow"):
                h[k] = [min(h[k][0], s[k]), max(h[k][1], s[k])]
            h["bend"] = min(h["bend"], s["bend"])
    return rams, hoses


def report_lines(rep, rams, hoses):
    """The attainment report as text."""
    out = [f"  planted feet: off their plant {rep['slip'] * 1000:.1f} mm, moved between frames {rep['creep'] * 1000:.2f} mm, turned {rep['twist']:.3f} deg, tilted {rep['tilt']:.2f} deg; swing miss {rep['swing_miss'] * 1000:.0f} mm",
           f"  pelvis: height miss {rep['pelvis_z'] * 1000:.0f} mm, path miss {rep['path'] * 1000:.0f} mm, heading miss {rep['heading']:.2f} deg; sway attained {rep['sway']}; gait yaw attained {rep['yaw']}",
           f"  torso facing miss {rep['facing']:.2f} deg; aim miss {rep['aim']:.2f} deg; frames at a limit {rep['limits']}"]
    if "settle" in rep:
        out.append(f"  load-path struts: greatest settle {rep['settle'] * 1000:.0f} mm, a single-support cylinder off its record by at most {rep.get('strut_miss', 0.0) * 1000:.1f} mm; the pelvis sinks up to {rep['sink'] * 1000:.0f} mm")
    for k, m in rams.items():
        out.append(f"  ram {k}: travel {m['travel'][0]:+.3f} .. {m['travel'][1]:+.3f} m, least seat: bottom {m['bottom']:.3f} gland {m['gland']:.3f}, off plane {m['off_plane'] * 1000:.1f} mm")
    if hoses:
        knee = [h for k, h in hoses.items() if "Knee" in k]
        other = [h for k, h in hoses.items() if "Knee" not in k]
        for label, hs in (("knee hoses", knee), ("other hoses", other)):
            if hs:
                out.append(f"  {label} ({len(hs)}): length {min(h['stretch'][0] for h in hs):.3f} .. {max(h['stretch'][1] for h in hs):.3f} of built, ends {min(h['chord'][0] for h in hs):.3f} .. {max(h['chord'][1] for h in hs):.3f}, "
                           f"bow {min(h['bow'][0] for h in hs):.3f} .. {max(h['bow'][1] for h in hs):.3f} m, tightest bend {min(h['bend'] for h in hs):.1f} radii")
    return out
