"""SERAPH's upper body as numbers: the torso's pose, the solid masses and where they split into plates. Plain Python
and numpy; no Blender, no Pillow. seraph_body.py builds from it; seraph_overlay.py and seraph_pose.py project it through
the solved cameras (seraph_cameras.json, kept from round 10: one camera a view, the torso's pitch and turn are POSE).

Frames. World: x to the mech's right, y forward, z up, metres, origin on the ground under the hips' middle. Torso:
the same axes at the waist ring's top, turned POSE["turn"] degrees about z (positive turns the chest to the mech's
left) and then pitched POSE["pitch"] degrees forward about its own x. Every mass and plate here is in the torso's
frame; a pauldron's is in its own (PAULDRON["at"], on the shoulder's axis), drawn for the mech's left (x negative
outboard) and mirrored for the right.

A mass is a closed loft: rings up the z axis, each (z, half-width, front reach, rear reach, y of its middle,
power), a superellipse whose front and rear halves have their own reach, closed by a small ring and a point at each
end. loft() gives its cage (points, quads); Blender subdivides it once. A plate is that surface kept inside a set of
half-spaces (planes(): (normal, offset), kept where n.p <= d), lifted `proud` and given `wall`."""
import json
import math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
WAIST = (0.0, 0.0, 6.29)                 # the waist ring's top in the world, as biped() stands it at 9.79 m
POSE = {"turn": 0.3, "pitch": 3.9}        # seraph_pose.py, at the kept hero camera: see seraph.py's doc
SHOULDER = (2.25, 0.0, 1.82)             # the right shoulder's pivot in the torso's frame (the skeleton's 2.24 m out, 8.11 m up)
N = 20                                   # points round a ring

# z, half-width, front reach, rear reach, middle y, power
TORSO = [(-0.06, 0.92, 0.98, 0.85, 1.14, 3.5),       # under the lip: the underside is flat, not a bowl
         (0.05, 1.05, 1.15, 0.95, 1.10, 3.5),        # the lip: the sternum, foremost (2.25 m before the waist's axis)
         (0.60, 1.55, 1.55, 1.05, 0.40, 4.0),
         (1.43, 1.92, 1.45, 1.10, 0.00, 4.5),        # the centre plate's top edge: the face breaks back to the cowl here
         (1.95, 1.95, 1.05, 1.15, 0.00, 4.5),        # the shoulders' line
         (2.30, 1.70, 0.60, 1.10, 0.00, 3.6),
         (2.50, 1.15, 0.20, 0.90, -0.10, 2.8)]
RECESS = {"at": (0.0, 0.50, 2.50), "r": (0.82, 0.85, 0.70)}         # the head's well: an ellipsoid cut from the mass's top
HELMET = {"at": (0.0, 0.12, 2.52), "r": (0.56, 0.62, 0.60)}         # the dome set in it: its crown stands at at.z + r.z
CENTRE = (0.20, 0.05, 0.29, 1.43)                                    # the centre plate's half-width at a height, twice: (w0, z0, w1, z1)
# The left pauldron's mass, in its own frame: the torso's axes at PAULDRON["at"], rolled `cant` degrees about y (its
# crown leaning inboard). The right one is its mirror.
PAULDRON = {"at": (-2.78, 0.0, 1.80), "cant": 14.0, "arch": ((-0.45, 0.89, 0.0), 0.62),      # arch: the hood's front edge, the plane n.p = d

            "rings": [(-1.20, 0.55, 0.80, 0.80, 0.0, 3.0),
                      (-0.65, 0.72, 1.00, 0.95, 0.0, 3.0),
                      (0.00, 0.76, 1.05, 1.00, 0.0, 3.0),
                      (0.40, 0.64, 0.86, 0.80, 0.0, 2.8),
                      (0.62, 0.40, 0.50, 0.50, 0.0, 2.4)]}
# The arms' pose, in the torso's frame: elbow and wrist; reach is the forearm weapon's length past the wrist.
ARMS = {"r": {"elbow": (2.50, 0.55, -0.15), "wrist": (2.75, 1.70, -1.10), "reach": 3.3},
        "l": {"elbow": (-2.80, -0.40, -0.10), "wrist": (-3.10, -0.10, -1.25), "reach": 1.9}}
HELM = [(-0.45, 0.50, 0.55, 0.55, 0.0, 2.6),                        # the helmet's own rings, about HELMET["at"]
        (-0.10, 0.56, 0.64, 0.60, 0.0, 2.8),
        (0.22, 0.52, 0.60, 0.58, 0.0, 2.6),
        (0.45, 0.36, 0.40, 0.42, 0.0, 2.3)]
VISOR = {"at": (0.0, 0.62, -0.13), "size": (0.86, 0.6, 0.11)}       # the slit under the brow, in the helmet's frame
GAP = 0.03


def band(axis, lo=None, hi=None):
    """Half-spaces keeping lo <= axis <= hi (either may be None)."""
    n = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}[axis]
    out = []
    if hi is not None:
        out.append((n, hi))
    if lo is not None:
        out.append((tuple(-c for c in n), -lo))
    return out


def mirrored(keep):
    return [((-n[0], n[1], n[2]), d) for n, d in keep]


def centre_edges():
    """The centre plate's two edges as planes: the operator's chest lines, lifted (seraph_pose.py)."""
    w0, z0, w1, z1 = CENTRE
    k = (w1 - w0) / (z1 - z0)
    c = w0 - k * z0
    return k, c


def torso_plates():
    """[(name, keep, proud, wall)] in the torso's frame. Sided plates are given for the mech's right and mirrored."""
    k, c = centre_edges()
    inside = [((1.0, 0.0, -k), c), ((-1.0, 0.0, -k), c)]
    right_of = [((-1.0, 0.0, k), -(c + GAP))]
    out = [("Centre", inside + band("y", 0.2) + band("z", 0.0), 0.16, 0.12),      # from the lip up over the break to the well's rim: her lines its edges all the way
           ("Collar", band("x", -1.15, 1.15) + band("z", 2.02) + band("y", -0.75), 0.2, 0.14),
           ("Chin", band("x", -0.6, 0.6) + band("z", None, -0.03) + band("y", 1.1), 0.05, 0.1)]
    sided = [("BreastIn", right_of + band("x", None, 1.10) + band("y", 0.5) + band("z", 0.02, 1.36), 0.07, 0.08),
             ("BreastBlock", band("x", 0.98) + band("y", 0.42) + band("z", 0.42, 1.50), 0.20, 0.20),
             ("Deck", right_of + band("z", 1.46) + band("y", 0.25), 0.10, 0.10),
             ("Flank", band("x", 0.9) + band("y", -0.40, 0.38) + band("z", 0.40), 0.05, 0.08),
             ("BackUp", band("x", 0.10) + band("y", None, -0.44) + band("z", 1.25), 0.06, 0.08),
             ("BackLow", band("x", 0.10) + band("y", None, -0.44) + band("z", 0.45, 1.21), 0.09, 0.08)]
    for name, keep, proud, wall in sided:
        out.append((name + "R", keep, proud, wall))
        out.append((name + "L", mirrored(keep), proud, wall))
    return out


def pauldron_plates(face):
    """[(name, keep, proud, wall)] in the left pauldron's frame (outboard is -x). The arch plane parts the hood from
    the face: the operator's pauldron line on the left shoulder, her battery line on the right. `face`: the plates
    before the arch (the left shoulder's shield); without them the mouth is open (the right shoulder's battery)."""
    n, d = PAULDRON["arch"]
    hood = [(n, d - GAP)]
    front = [(tuple(-c for c in n), -d)]
    out = [("Cap", hood + band("z", 0.12), 0.10, 0.10),
           ("OuterUp", hood + band("z", -0.50, 0.08) + band("x", None, 0.10), 0.06, 0.09),
           ("OuterLow", hood + band("z", -1.20, -0.42) + band("x", None, 0.10), 0.0, 0.08),
           ("Inner", hood + band("z", -0.90, 0.08) + band("x", 0.14), 0.04, 0.08)]
    if face:
        out += [("Shield", front + band("z", -0.72, 0.5), -0.02, 0.10),
                ("ShieldLow", front + band("z", -1.20, -0.66), -0.09, 0.08)]
    return out


def helmet_plates():
    """[(name, keep, proud, wall)] in the helmet's frame: the crown's centre panel between the chest lines run on
    over the head, a panel each side of it, the nape. Under the brow the helmet is its dark core: the face."""
    return [("CrownC", band("x", -0.27, 0.27) + band("z", -0.03), 0.09, 0.08),
            ("CrownR", band("x", 0.30) + band("z", -0.03), 0.05, 0.07),
            ("CrownL", band("x", None, -0.30) + band("z", -0.03), 0.05, 0.07),
            ("Nape", band("y", None, -0.15) + band("z", None, -0.07), 0.04, 0.07)]


def cameras():
    return json.loads((HERE / "seraph_cameras.json").read_text(encoding="utf-8"))


def frame(pose=None, at=WAIST):
    """Torso to world, 4x4."""
    pose = pose or POSE
    a, p = math.radians(pose["turn"]), math.radians(-pose["pitch"])
    rz = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    rx = np.array([[1, 0, 0], [0, math.cos(p), -math.sin(p)], [0, math.sin(p), math.cos(p)]])
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = rz @ rx, at
    return m


def to_world(points, m=None):
    m = frame() if m is None else m
    return np.asarray(points, float) @ m[:3, :3].T + m[:3, 3]


def ring(z, hw, front, rear, y0, power, n=N):
    out = []
    for i in range(n):
        a = 2 * math.pi * (i + 0.5) / n
        c, s = math.cos(a), math.sin(a)
        out.append((hw * math.copysign(abs(c) ** (2 / power), c), y0 + (front if s > 0 else rear) * math.copysign(abs(s) ** (2 / power), s), z))
    return out


def loft(rings, n=N, cap=0.5, crown=0.18):
    """(points, faces) of a closed loft: the rings, a ring `cap` of the end ring's size standing `crown` of its
    half-width beyond each end, and a fan to a point there."""
    table = list(rings)
    for end, sign in ((table[0], -1), (table[-1], 1)):
        z, hw, f, r, y0, p = end
        extra = (z + sign * crown * hw, cap * hw, cap * f, cap * r, y0, p)
        table = [extra] + table if sign < 0 else table + [extra]
    pts, faces = [], []
    for row in table:
        pts += ring(*row, n=n)
    for k in range(len(table) - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
    for k, sign in ((0, -1), (len(table) - 1, 1)):
        z, hw, f, r, y0, p = table[k]
        pts.append((0.0, y0 + 0.5 * cap * (f - r) / max(cap, 1e-6) * 0.0, z + sign * 0.12 * hw))
        c = len(pts) - 1
        for i in range(n):
            j = (i + 1) % n
            faces.append((c, k * n + j, k * n + i) if sign < 0 else (c, k * n + i, k * n + j))
    return np.array(pts), faces


def reach(rings, z, side):
    """The mass's front (side 1) or rear (-1) reach, or its half-width (0), at a height, off the ring table."""
    zs = [r[0] for r in rings]
    col = {1: 2, -1: 3, 0: 1}[side]
    return float(np.interp(z, zs, [r[col] for r in rings]))


def pauldron_frame(side):
    """A pauldron's frame in the torso's: side -1 the left (as drawn), 1 the right (mirrored in x)."""
    c = math.radians(PAULDRON["cant"])
    m = np.eye(4)
    m[:3, :3] = np.array([[math.cos(c), 0, math.sin(c)], [0, 1, 0], [-math.sin(c), 0, math.cos(c)]])
    m[:3, 3] = PAULDRON["at"]
    if side > 0:
        m = np.diag([-1.0, 1, 1, 1]) @ m
    return m


def masses():
    """{name: (cage points, faces, its frame to the world, a colour for work overlays)}."""
    out = {"torso": (*loft(TORSO), frame(), (0, 220, 255))}
    for tag, side in (("pauldron_l", -1), ("pauldron_r", 1)):
        out[tag] = (*loft(PAULDRON["rings"]), frame() @ pauldron_frame(side), (255, 120, 255))
    return out


def joints():
    """The arms' joints in the world, at the pose."""
    m = frame()
    sx, sy, sz = SHOULDER
    out = {"shoulder_r": (sx, sy, sz), "shoulder_l": (-sx, sy, sz)}
    for side, arm in ARMS.items():
        e, w = np.array(arm["elbow"]), np.array(arm["wrist"])
        out.update({f"elbow_{side}": e, f"wrist_{side}": w, f"muzzle_{side}": w + arm["reach"] * (w - e) / np.linalg.norm(w - e)})
    return {k: to_world([v], m)[0] for k, v in out.items()}


def front(z, x, rings=None):
    """y of the mass's front face at a height and an x, off the ring table."""
    rings = rings or TORSO
    zs = [r[0] for r in rings]
    hw, f, y0, p = (float(np.interp(z, zs, [r[c] for r in rings])) for c in (1, 2, 4, 5))
    return y0 + f * max(0.0, 1 - abs(x / hw) ** p) ** (1 / p)


def centre_w(z):
    w0, z0, w1, z1 = CENTRE
    return w0 + (w1 - w0) * (z - z0) / (z1 - z0)


def ellipse(at, r, plane, n=40):
    out = []
    for i in range(n + 1):
        a = 2 * math.pi * i / n
        c, s = math.cos(a), math.sin(a)
        out.append({"xy": (at[0] + r[0] * c, at[1] + r[1] * s, at[2]), "xz": (at[0] + r[0] * c, at[1], at[2] + r[2] * s), "yz": (at[0], at[1] + r[1] * c, at[2] + r[2] * s)}[plane])
    return out


def section(points, faces, normal, d):
    """Where a cage crosses the plane n.p = d: points in order of angle about their middle (one closed curve)."""
    n = np.asarray(normal, float)
    side = points @ n - d
    hit = []
    for f in faces:
        for k in range(len(f)):
            a, b = f[k], f[(k + 1) % len(f)]
            if a < b and side[a] * side[b] < 0:
                hit.append(points[a] + (points[b] - points[a]) * side[a] / (side[a] - side[b]))
    hit = np.array(hit)
    c = hit.mean(0)
    u = np.cross(n, (0, 0, 1.0) if abs(n[2]) < 0.9 else (1.0, 0, 0))
    v = np.cross(n, u)
    order = np.argsort(np.arctan2((hit - c) @ v, (hit - c) @ u))
    return hit[order]


def curves():
    """Work overlays, in the world: the centre plate's two edges on the mass's face, the well's rim, the helmet."""
    m = frame()
    out = {}
    zs = np.linspace(TORSO[0][0], TORSO[-1][0], 20)
    for tag, s in (("plate_r", 1), ("plate_l", -1)):
        out[tag] = (to_world([(s * centre_w(z), front(z, centre_w(z)), z) for z in zs], m), (0, 255, 0))
    out["well"] = (to_world(ellipse(RECESS["at"], RECESS["r"], "xy"), m), (255, 160, 0))
    for plane in ("xz", "yz", "xy"):
        out["helmet_" + plane] = (to_world(ellipse(HELMET["at"], HELMET["r"], plane), m), (255, 255, 0))
    pts, faces = loft(PAULDRON["rings"])
    arch = section(pts, faces, *PAULDRON["arch"])
    for tag, side in (("arch_l", -1), ("arch_r", 1)):
        out[tag] = (to_world(np.vstack([arch, arch[:1]]), m @ pauldron_frame(side)), (255, 255, 255))
    return out
