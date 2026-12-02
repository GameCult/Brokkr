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
RECESS = {"at": (0.0, 0.75, 2.60), "r": (0.92, 1.10, 1.10)}         # the head's well: an ellipsoid cut from the mass's top and open to the front, its front rim at the break (the hero view: the centre plate ends where the well begins)
CENTRE = (0.20, 0.05, 0.29, 1.43)                                    # the centre plate's half-width at a height, twice (w0, z0, w1, z1): the straight fit of her lines
HELMET = {"at": (0.0, 0.10, 2.60)}                                  # the helmet's frame: its widest ring's middle
# The left pauldron's mass, in its own frame: the torso's axes at PAULDRON["at"], rolled `cant` degrees about y (its
# crown leaning inboard). The right one is its mirror.
PAULDRON = {"at": (-2.78, 0.0, 1.80), "cant": 14.0, "arch": ((-0.45, 0.89, 0.0), 0.62),      # arch: round 10's hood edge, kept for the overlay
            "mouth": ((0.24, 0.97, 0.0), 0.74),                                              # the plane the battery's face stands on (the right pauldron): square to the front, turned a little inboard, as the hero camera sees all six pipes

            "rings": [(-1.20, 0.55, 0.80, 0.80, 0.0, 4.0),      # powers of 4 and more: a box with broad clipped corners, a flat front (the shield's face) and a flat outer face; her line runs down the corner between them
                      (-0.65, 0.72, 1.00, 0.95, 0.0, 4.6),
                      (0.00, 0.76, 1.05, 1.00, 0.0, 4.6),
                      (0.40, 0.64, 0.86, 0.80, 0.0, 3.6),
                      (0.62, 0.40, 0.50, 0.50, 0.0, 2.6)]}
# The right pauldron rides the raised right arm of the hero view: the left's mirror, pitched forward about the shoulder's
# axis and shifted, so the battery's mouth stands before and above the upper arm as the hero view has it. (The rear
# view draws both arms down and both pauldrons level: one build cannot hold both poses.)
PAULDRON_R = {"shift": (-0.1, 0.55, 0.30), "pitch": 8.0}
# The arms' pose, in the torso's frame: elbow and wrist; reach is the forearm weapon's length past the wrist.
ARMS = {"r": {"elbow": (2.50, 0.55, -0.15), "wrist": (2.75, 1.70, -1.10), "reach": 3.3},
        "l": {"elbow": (-2.80, -0.40, -0.10), "wrist": (-3.10, -0.10, -1.25), "reach": 1.9}}
# The helmet: a faceted shell of eight sides (HELM_N), wider than it is tall, about HELMET["at"].
HELM_N = 8
HELM = [(-0.46, 0.54, 0.50, 0.56, 0.0, 2.6),
        (-0.14, 0.72, 0.64, 0.66, 0.0, 3.0),
        (0.18, 0.70, 0.56, 0.64, 0.0, 2.8),
        (0.50, 0.46, 0.18, 0.46, -0.08, 2.4)]
# The brow plate over the visor (the helmet's frame, one side; mirrored): a heavy wedge from high on the crown's
# front out over the slit, its lower edge level. Its face is steep: the hero camera, 30 degrees below, sees it.
BROW = [(0.62, 0.20, 0.02), (0.46, 0.22, 0.44), (0.40, 0.84, 0.10), (0.50, 0.90, -0.15), (0.72, 0.30, -0.13), (0.0, 0.30, 0.52), (0.0, 0.90, 0.14), (0.0, 0.96, -0.15)]
VISOR = {"at": (0.0, 0.62, -0.26), "size": (1.0, 0.6, 0.17)}        # the slit under the brow, in the helmet's frame
GAP = 0.03
COOLING = {"foot": 0.28, "half": 0.72, "width": 0.84, "depth": 0.9, "y": -1.02}    # the rear cooling units (seraph_body.cooling), in the torso's frame
GAP_PX = 2.5                                                         # the same gap where a plate's edge is a traced line, in the sheet's pixels
# Reference pixels of the hero view: which side of a traced line a plate lies on (massing.Curtain).
PX = {"centre": (322, 122), "breast_r": (255, 135), "breast_l": (405, 135), "pauldron_out": (625, 110), "pauldron_in": (528, 132),
      "battery_out": (150, 88), "battery_in": (205, 150)}
PAULDRON_LINE_END = 172                                              # her pauldron line below this row of the sheet is the arm's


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
    """The centre plate's two edges as planes: the operator's chest lines, lifted (seraph_pose.py). The plates
    themselves are cut by the lines' own sight curtains; this is the straight fit the overlays draw."""
    w0, z0, w1, z1 = CENTRE
    k = (w1 - w0) / (z1 - z0)
    c = w0 - k * z0
    return k, c


def plane(a, b, keep):
    """The half-space bounded by the line through (x, z) points a and b, extruded along y, that holds `keep`."""
    n = np.array([b[1] - a[1], 0.0, -(b[0] - a[0])])
    n /= np.linalg.norm(n)
    d = n[0] * a[0] + n[2] * a[1]
    if n[0] * keep[0] + n[2] * keep[1] > d:
        n, d = -n, -d
    return (tuple(n), float(d))


DIAG = ((0.22, 0.10), (1.34, 0.86))        # the big breast plate's lower edge, (x, z): from the lip up and out to the side block


def torso_plates():
    """[(name, keep, proud, wall, chamfer, lines)] in the torso's frame, as the concept's breast is split: ONE big
    breast plate a side, from her line out to the side block and from its raked lower edge up over the break to
    the collar; under it two heavy lower blocks, the outer standing proud of the inner; a deep side block lapped
    over the big plate's outer edge and wrapping round the flank; a yoke under each periscope lapped over the big
    plate's top corner. Each plate stands at its own depth, so every neighbour is a step. Sided plates are given
    for the mech's right and mirrored. `lines`: [(traced line's tag, shift in pixels, reference pixel's tag)]: the
    plate lies on that pixel's side of her line (the centre plate's edges ARE her two lines)."""
    above, below = plane(*DIAG, (0.5, 1.2)), plane((DIAG[0][0], DIAG[0][1] - 0.05), (DIAG[1][0], DIAG[1][1] - 0.05), (0.8, 0.0))
    out = [("Centre", band("y", 0.2) + band("z", 0.0, 1.56), 0.17, 0.15, 0.05, [("chest_r", 0, "centre"), ("chest_l", 0, "centre")]),
           ("CollarBack", band("x", -1.15, 1.15) + band("z", 2.02) + band("y", -0.75, 0.2), 0.20, 0.16, 0.05, [])]
    sided = [("Breast", band("x", None, 1.34) + band("y", 0.25) + band("z", None, 2.0) + [above], 0.09, 0.13, 0.05, True),
             ("Collar", band("x", 0.36, 1.15) + band("z", 2.03) + band("y", 0.23), 0.20, 0.16, 0.05, False),
             ("LowerIn", band("x", None, 0.95) + band("y", 0.5) + band("z", 0.0) + [below], 0.01, 0.22, 0.06, True),
             ("LowerOut", band("x", 0.86) + band("y", 0.15) + band("z", 0.26) + [below], 0.13, 0.24, 0.07, False),
             ("SideBlock", band("x", 1.12) + band("y", 0.30) + band("z", 0.72, 1.42) + [plane((1.12, 1.0), (1.5, 0.72), (1.7, 1.2))], 0.27, 0.26, 0.08, False),
             ("Yoke", band("x", 1.10) + band("z", 1.56) + band("y", -0.72, 0.75), 0.22, 0.2, 0.07, False),
             ("FlankUp", band("x", 0.9) + band("y", -0.42, 0.30) + band("z", 1.18, 1.52), 0.08, 0.1, 0.04, False),
             ("FlankLow", band("x", 0.9) + band("y", -0.42, 0.11) + band("z", 0.40, 1.14), 0.02, 0.1, 0.04, False),
             ("Back", band("x", 0.10) + band("y", None, -0.46) + band("z", 0.98), 0.05, 0.1, 0.04, False),
             ("BackSkirt", band("x", 0.10) + band("y", None, -0.46) + band("z", 0.42, 1.06), 0.12, 0.1, 0.05, False)]
    for name, keep, proud, wall, chamfer, lined in sided:
        out.append((name + "R", keep, proud, wall, chamfer, [("chest_r", -GAP_PX, "breast_r")] if lined else []))
        out.append((name + "L", mirrored(keep), proud, wall, chamfer, [("chest_l", GAP_PX, "breast_l")] if lined else []))
    return out


def pauldron_plates(side):
    """[(name, keep, proud, wall, chamfer, lines)] in the left pauldron's frame (outboard is -x), for a side (-1 the
    left, 1 the right; seraph_body mirrors the right's planes). A deep shell of lapped plates: the big outer plate,
    whose front edge is the operator's line (her pauldron line on the left shoulder, her battery line on the right),
    two lames lapped under its lower edge and coming down over the upper arm, a cap inboard of the line, an inner
    wall, two rear plates. Before the line the left shoulder carries the shield and a lame under it; the right's
    mouth is open for the battery."""
    line, out_px, in_px = ("pauldron_l", "pauldron_out", "pauldron_in") if side < 0 else ("battery", "battery_out", "battery_in")
    outer, inner = [(line, 0, out_px)], [(line, GAP_PX if side < 0 else -GAP_PX, in_px)]
    out = [("Outer", band("z", -1.0) + band("y", -0.52), 0.11, 0.15, 0.06, outer),
           ("Lame1", band("z", -1.24, -0.88) + band("y", -0.52), 0.0, 0.11, 0.04, outer),
           ("Lame2", band("z", None, -1.12) + band("y", -0.52), -0.07, 0.10, 0.04, outer),
           ("Cap", band("z", 0.44), 0.05, 0.12, 0.05, inner),
           ("Inner", band("x", 0.12) + band("z", None, 0.40) + band("y", None, 0.1), 0.03, 0.09, 0.03, []),
           ("RearUp", band("y", None, -0.56) + band("z", -0.34) + band("x", None, 0.09), 0.07, 0.11, 0.05, []),
           ("RearLow", band("y", None, -0.56) + band("z", None, -0.26) + band("x", None, 0.09), 0.0, 0.10, 0.04, [])]
    if side < 0:
        clip = [((0.6, 0.0, 0.8), 0.62), ((0.6, 0.0, -0.8), 1.12)]         # the shield's clipped inboard corners: a hexagon
        out += [("Shield", band("y", 0.13) + band("z", -0.95, 0.40) + band("x", None, 0.62) + clip, 0.15, 0.13, 0.05, inner),
                ("ShieldLow", band("y", 0.13) + band("z", None, -0.85) + band("x", None, 0.46), 0.04, 0.10, 0.04, inner)]
    else:
        out += [("Lip", band("y", 0.13) + band("z", None, -0.95) + band("x", None, 0.46), 0.04, 0.12, 0.04, inner)]   # the mouth's sill
    return out


def helmet_plates():
    """[(name, keep, proud, wall, chamfer, lines)] in the helmet's frame: the crown's centre panel between the
    operator's chest lines run on over the head, a faceted panel each side of it, cheeks, the nape. Under the brow
    the helmet is its dark core: the face."""
    return [("CrownC", band("z", -0.02), 0.08, 0.09, 0.03, [("chest_r", 0, "centre"), ("chest_l", 0, "centre")]),
            ("CrownR", band("z", -0.02) + band("x", 0.0), 0.04, 0.08, 0.03, [("chest_r", -GAP_PX, "breast_r")]),
            ("CrownL", band("z", -0.02) + band("x", None, 0.0), 0.04, 0.08, 0.03, [("chest_l", GAP_PX, "breast_l")]),
            ("CheekR", band("x", 0.30) + band("z", None, -0.06) + band("y", -0.2), 0.06, 0.09, 0.03, []),
            ("CheekL", band("x", None, -0.30) + band("z", None, -0.06) + band("y", -0.2), 0.06, 0.09, 0.03, []),
            ("Nape", band("y", None, -0.24) + band("z", None, -0.06), 0.03, 0.08, 0.03, [])]


def traced(tag):
    """A line the operator traced on the hero view (concepts.json "flow"), in the sheet's pixels. Her pauldron line
    runs on down the arm: the pauldron's part of it ends at PAULDRON_LINE_END."""
    pts = np.array(json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["seraph"]["flow"]["lines"][tag]["points"], float)
    if tag == "pauldron_l":
        keep = pts[pts[:, 1] <= PAULDRON_LINE_END]
        nxt = pts[len(keep)]
        last = keep[-1] + (nxt - keep[-1]) * (PAULDRON_LINE_END - keep[-1][1]) / (nxt[1] - keep[-1][1])
        pts = np.vstack([keep, last])
    return pts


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


def pauldron_frame(side, proper=False):
    """A pauldron's frame in the torso's: side -1 the left (as drawn), 1 the right (mirrored in x). `proper` gives
    the right's as a rotation (the left's mirrored on both sides): what is drawn in it must itself be mirrored."""
    c = math.radians(PAULDRON["cant"])
    m = np.eye(4)
    m[:3, :3] = np.array([[math.cos(c), 0, math.sin(c)], [0, 1, 0], [-math.sin(c), 0, math.cos(c)]])
    m[:3, 3] = PAULDRON["at"]
    if side > 0:
        m = np.diag([-1.0, 1, 1, 1]) @ m
        dx, dy, dz = PAULDRON_R["shift"]
        p = math.radians(-PAULDRON_R["pitch"])
        pose = np.eye(4)
        pose[:3, :3] = np.array([[1, 0, 0], [0, math.cos(p), -math.sin(p)], [0, math.sin(p), math.cos(p)]])
        pose[:3, 3] = np.array(SHOULDER) + (dx, dy, dz) - pose[:3, :3] @ np.array(SHOULDER)       # pitched about the shoulder's axis, then shifted
        m = pose @ m
        if proper:
            m = m @ np.diag([-1.0, 1, 1, 1])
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
    hp, hf = loft(HELM, n=HELM_N, crown=0.2)
    hw = to_world(hp + np.array(HELMET["at"]), m)
    for k in range(len(HELM)):
        ring_ = hw[(k + 1) * HELM_N:(k + 2) * HELM_N]
        out[f"helmet_{k}"] = (np.vstack([ring_, ring_[:1]]), (255, 255, 0))
    pts, faces = loft(PAULDRON["rings"])
    arch = section(pts, faces, *PAULDRON["arch"])
    for tag, side in (("arch_l", -1), ("arch_r", 1)):
        out[tag] = (to_world(np.vstack([arch, arch[:1]]), m @ pauldron_frame(side)), (255, 255, 255))
    return out
