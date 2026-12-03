"""R-3's masses as numbers: the prow, the lower hull, the turret, and where each splits into plates. Plain Python
and numpy; no Blender. r3_body.py builds from it; r3_sheets.py projects it through the kept cameras.

Frames. World: x to the mech's right, y forward, z up, metres, origin on the ground under the hips' middle.
Trunk: the world's axes at the waist joint (r3_bones' Trunk). Pelvis: the world's axes at the middle of the hip
axis. Head: the world's axes at the head joint.

R-3 is boxy: a mass here is a faceted loft, never subdivided. Each ring is one section at a height, given as its
right half from the front round to the back, and mirrored; a facet between two rings and two columns is a flat
quad, so a plate is a facet (or a band of one) by construction. loft() gives the cage. sector() gives the
half-spaces that keep one facet's strip: the planes through its two edges and the mass's axis.

THE PROW (the character form, PROW): a deep keel hung before the stooped spine. Columns: A the front face's edge,
B the chamfer's back edge, C the side face's back edge, D the back's corner. Rings: tip, low, brk (the face breaks
here: above it the face leans back to the collar, below it stands steep and carries the 3), top. The face's two
edges (column A) are the hero view's face_r and face_l and run on down the lower hull (HULL): one line, two parts.
"""
import math

import numpy as np

# name: z, then (half-width, y) for columns A, B, C, D. Trunk frame.
PROW = {"tip": (-0.20, (0.085, 0.50), (0.125, 0.43), (0.13, 0.33), (0.09, 0.27)),
        "low": (-0.08, (0.11, 0.545), (0.165, 0.455), (0.18, 0.29), (0.10, 0.21)),
        "brk": (0.38, (0.185, 0.63), (0.31, 0.47), (0.385, 0.13), (0.24, -0.05)),
        "top": (1.00, (0.20, 0.33), (0.335, 0.20), (0.40, 0.03), (0.24, -0.10))}
ORDER = ("tip", "low", "brk", "top")
SHOULDER = (0.58, 0.12, 0.85)             # the right shoulder's pivot in the trunk's frame (skel3d: 0.58 out, 3.55 up)
NECK = (0.0, 0.20, 1.10)
COLLAR = {"at": (0.0, 0.30, 0.99), "size": (0.21, 0.5, 0.30)}      # the notch between the horns: a slab cut from the top of the face, the neck standing in it
BORE = {"r": 0.19, "reach": 0.5}          # the shoulder's bore through the side face
# The lower hull, on the pelvis: the prow's lines carried on under the gap. Pelvis frame. Columns A, B, D.
HULL = {"foot": (-0.33, (0.060, 0.47), (0.11, 0.40), (0.11, 0.16)),
        "knee": (-0.24, (0.075, 0.52), (0.135, 0.44), (0.135, 0.14)),
        "head": (0.05, (0.095, 0.545), (0.165, 0.46), (0.165, 0.14)),
        "lip": (0.11, (0.085, 0.50), (0.15, 0.43), (0.15, 0.16))}
HULL_ORDER = ("foot", "knee", "head", "lip")
# The turret: a low box, wider than it is tall, its brow forward. Head frame; rings bottom to top, columns A (face), B (cheek's front), C (cheek's back), D.
TURRET = {"chin": (-0.10, (0.145, 0.18), (0.20, 0.13), (0.20, -0.145), (0.13, -0.195)),
          "jaw": (-0.05, (0.185, 0.23), (0.25, 0.16), (0.25, -0.17), (0.16, -0.23)),
          "brow": (0.065, (0.185, 0.255), (0.25, 0.17), (0.25, -0.17), (0.16, -0.23)),
          "roof": (0.105, (0.145, 0.19), (0.205, 0.12), (0.205, -0.135), (0.13, -0.18))}
TURRET_ORDER = ("chin", "jaw", "brow", "roof")


def ring(row):
    """A section's points, counter-clockwise seen from above, starting at the right front corner."""
    z, cols = row[0], row[1:]
    right = [(w, y, z) for w, y in cols]
    return right + [(-w, y, z) for w, y, _ in reversed(right)]


def loft(table, order):
    """(points, faces) of the closed cage through the rings of `table` in `order` (bottom to top), capped flat."""
    rings = [ring(table[k]) for k in order]
    n = len(rings[0])
    pts = [p for r in rings for p in r]
    faces = [tuple(reversed(range(n)))]
    for i in range(len(rings) - 1):
        for j in range(n):
            a, b = i * n + j, i * n + (j + 1) % n
            faces.append((a, b, b + n, a + n))
    faces.append(tuple(range((len(rings) - 1) * n, len(rings) * n)))
    return pts, faces


def column(table, key, col, side=1):
    """A ring's corner: column 0 is A. `side` -1 mirrors it."""
    z, cols = table[key][0], table[key][1:]
    w, y = cols[col]
    return np.array([side * w, y, z])


def axis_point(table, lower, upper):
    """A point on the mass's own axis between two rings: the middle of their sections' middles."""
    mid = lambda k: np.mean([[0.0, y, table[k][0]] for _, y in table[k][1:]], axis=0)  # noqa: E731
    return 0.5 * (mid(lower) + mid(upper))


def _through(p0, p1, c, keep):
    n = np.cross(np.asarray(p1) - p0, np.asarray(c) - p0)
    n /= np.linalg.norm(n)
    d = float(n @ p0)
    if n @ keep > d:
        n, d = -n, -d
    return (tuple(float(v) for v in n), d)


def sector(table, lower, upper, col_a, col_b, side=1):
    """The half-spaces that keep the facet of the interval lower..upper between two columns (col_b = -1 - col: the
    same column on the other side; a facet across the front is sector(.., 0, -1), across the back (3, -4)): the
    planes through each edge and the axis."""
    def corner(key, col):
        return column(table, key, col, side) if col >= 0 else column(table, key, -1 - col, -side)
    a0, a1, b0, b1 = corner(lower, col_a), corner(upper, col_a), corner(lower, col_b), corner(upper, col_b)
    c = axis_point(table, lower, upper)
    mid = 0.25 * (a0 + a1 + b0 + b1)
    return [_through(a0, a1, c, mid), _through(b0, b1, c, mid)]


def band(axis, lo=None, hi=None):
    """Half-spaces keeping lo <= axis <= hi (either may be None)."""
    n = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}[axis]
    out = []
    if hi is not None:
        out.append((n, hi))
    if lo is not None:
        out.append((tuple(-c for c in n), -lo))
    return out


def prow_plates():
    """[(name, keep, proud, wall, chamfer, paint)] in the trunk's frame, as the hero view splits the prow: few plates,
    each a whole facet or a band of one, each at its own depth. The face: the number plate (the steep lower face,
    the 3), the chin under it, the upper face leaning back above the break, two horns either side of the collar's
    notch. Each side: the chamfer as one tall dark facet above the break and a narrower one below; the shoulder
    plate, the thick side plate the shoulder's drum comes through. The flank behind and below it is open: ribs."""
    P = PROW
    out = [("Number", sector(P, "low", "brk", 0, -1) + band("z", 0.0, 0.365), 0.04, 0.05, 0.012, 0),
           ("Chin", sector(P, "low", "brk", 0, -1) + band("z", -0.2, -0.025), 0.016, 0.04, 0.01, 1),
           ("Upper", sector(P, "brk", "top", 0, -1) + band("z", 0.40, 0.79), 0.022, 0.045, 0.012, 1)]
    for tag, s in (("R", 1), ("L", -1)):
        horn = band("x", 0.075) if s > 0 else band("x", None, -0.075)
        out += [("Horn" + tag, sector(P, "brk", "top", 0, -1) + band("z", 0.815, 1.0) + horn, 0.05, 0.05, 0.012, 0),
                ("Chamfer" + tag, sector(P, "brk", "top", 0, 1, s) + band("z", 0.41, 1.0), 0.03, 0.05, 0.012, 0),
                ("ChamferLow" + tag, sector(P, "low", "brk", 0, 1, s) + band("z", -0.03, 0.37), 0.012, 0.04, 0.01, 1),
                ("Shoulder" + tag, sector(P, "brk", "top", 1, 2, s) + band("z", 0.56, 1.0), 0.055, 0.07, 0.015, 0),
                ("Flank" + tag, sector(P, "brk", "top", 2, 3, s) + band("z", 0.62, 0.98), 0.02, 0.04, 0.01, 1)]
    return out


def hull_plates():
    """The lower hull's plates (pelvis frame): the face, a chamfer a side, a side plate a side."""
    Hh = HULL
    out = [("Face", sector(Hh, "knee", "head", 0, -1) + band("z", -0.23, 0.04), 0.03, 0.04, 0.01, 0)]
    for tag, s in (("R", 1), ("L", -1)):
        out += [("Chamfer" + tag, sector(Hh, "knee", "head", 0, 1, s) + band("z", -0.23, 0.04), 0.012, 0.035, 0.008, 1),
                ("Side" + tag, sector(Hh, "knee", "head", 1, 2, s) + band("z", -0.2, 0.02) + band("y", 0.2), 0.025, 0.035, 0.008, 0)]
    return out


def turret_plates():
    """The turret's plates (head frame): the roof slab, the brow band round front and cheeks, the rear."""
    Tt = TURRET
    out = [("Roof", band("z", 0.085) + band("y", -0.13, 0.1), 0.012, 0.03, 0.008, 1),
           ("Rear", sector(Tt, "jaw", "brow", 3, -4) + band("z", -0.04, 0.06), 0.015, 0.03, 0.008, 0)]
    for tag, s in (("R", 1), ("L", -1)):
        out.append(("Cheek" + tag, sector(Tt, "jaw", "brow", 1, 2, s) + band("z", -0.04, 0.06), 0.018, 0.035, 0.008, 0))
    return out


def edge_lines(table, order, col, side=1):
    """A column's corners up the rings: the 3D polyline of one edge of the mass (for overlays and scores)."""
    return [column(table, k, col, side).tolist() for k in order]


# component: (object name prefixes, azimuth, elevation, the sheet's crop, label): what the components sheet sets side by side
COMPONENTS = {"head": (("Turret", "Neck"), 20, 4, [8, 728, 183, 918], "SENSOR TURRET: r3_body.turret_mass, turret_plates, turret_optics, neck"),
              "laser": (("Laser",), -50, 5, [190, 728, 364, 918], "RIGHT ARM WEAPON: weapons_forearm.r3_forearm + weapons_energy.r3_laser"),
              "hand": (("Hand", "ForearmL"), 60, 5, [370, 728, 510, 918], "LEFT MANIPULATOR: hands.utility_hand on r3_body.forearm"),
              "knee": (("KneeR", "ThighR", "ShinR"), -115, 4, [515, 728, 665, 918], "KNEE ASSEMBLY: joints.clevis_knee (four-bar); r3_body.thigh, shin"),
              "backpack": (("Backpack",), 180, 8, [670, 728, 845, 918], "REAR EQUIPMENT: r3_body.backpack"),
              "foot": (("FootR", "AnkleR"), -25, 14, [850, 728, 1016, 918], "FOOT DESIGN: r3_body.foot + joints.ankle_strut"),
              "torso": (("Prow", "Hull", "Core", "Hips", "Shoulder"), -30, -6, [240, 70, 420, 360], "hero view, trunk: r3_body.prow_*, hull_*, trunk_core, hips")}
