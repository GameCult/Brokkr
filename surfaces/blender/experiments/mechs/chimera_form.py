"""CHIMERA as numbers (concept sheet images/34.webp): the skeleton the build stands on, the solid masses and where
they split into plates. Plain Python and numpy; no Blender. chimera_body.py builds from it; chimera_sheets.py projects
it through the five solved cameras (chimera_cameras.json).

Frames. World: x to the mech's right, y forward, z up, metres, origin on the ground under the hips' middle. The torso's
frame is the world's axes at WAIST; a mass's frame is the world's axes at its "at". The left pauldron is drawn where
it stands (x negative outboard).

A mass is a closed loft (seraph_form.loft): rings up z, each (z, half-width, front reach, rear reach, y of its
middle, power, x of its middle), a superellipse whose front and rear halves have their own reach. The seventh number
is this module's: a ring's middle may stand off the axis, which is how the pauldron's crest stands inboard of its
outer face without canting the whole shell."""
import json
import math
from pathlib import Path

import numpy as np

import seraph_form as SF

HERE = Path(__file__).resolve().parent
HEIGHT = 12.8
# --- the skeleton: chimera_cameras.py's triangulated joints, squared up to what one-axis joints can stand ------------
HIP = (1.60, 0.0, 7.10)                  # right; the left is its mirror
KNEE = (1.82, 0.30, 4.12)                # the sheet's side views draw the legs as columns; the knee is given 0.3 m of bend so its hinge has a side
ANKLE = (1.98, -0.10, 1.32)
WAIST = (0.0, 0.0, 7.74)                 # the waist ring's top
SHOULDER_Z, SHOULDER_Y = 9.90, 0.25      # one shoulder line (the sheet's marks put the right 0.16 m higher than the left)
SHOULDER_R, SHOULDER_L = 2.30, 3.00      # the pivot faces' distance from the middle, right and left
CANNON = {"x": 3.45, "reach": 10.8, "breech": 2.7,       # the bore's line in x; pivot to muzzle; pivot back to the breech's end
          "elevation": {"right": -29.2, "front": -39.0, "rear": -43.5, "hero": -45.5, "left": -29.2},     # chimera_cameras.py: one axis, each view's own value of it
          "limits": (-50.0, 20.0)}
ARM_L = {"elbow": (-3.45, 0.68, 8.32), "wrist": (-3.69, 1.99, 6.58)}
HEAD = {"at": (0.05, 1.70, 11.05)}

# --- the left pauldron: the character piece ---------------------------------------------------------------------------
# One closed shell over the left shoulder: 3.7 m across, 3.9 m tall, 3.7 m deep; its crest stands inboard, by the
# head, and is the figure's top; its outer face falls away to a vertical flank; its floor is flat.
PAULDRON = {"at": (-2.70, 0.72, 10.90),
            "rings": [(-1.90, 1.62, 1.72, 1.62, 0.0, 4.6, 0.00),       # powers of 4 and more: a box with broad clipped corners, flat front, flat flank
                      (-1.05, 1.82, 1.90, 1.78, 0.0, 4.6, 0.00),
                      (0.00, 1.85, 1.86, 1.80, 0.0, 4.4, 0.00),
                      (0.85, 1.66, 1.60, 1.62, -0.05, 4.2, 0.18),
                      (1.42, 1.30, 1.16, 1.40, -0.12, 4.0, 0.52),
                      (1.66, 0.98, 0.76, 1.10, -0.20, 3.6, 0.82)]}
# --- the torso: compact, hunched -------------------------------------------------------------------------------------
TORSO = {"at": WAIST,
         "rings": [(0.00, 0.95, 1.15, 1.00, 0.15, 3.4, 0.0),
                   (0.70, 1.25, 1.65, 1.30, 0.30, 3.6, 0.0),
                   (1.55, 1.45, 1.90, 1.50, 0.50, 3.8, 0.0),
                   (2.35, 1.50, 1.62, 1.55, 0.45, 3.6, 0.0),
                   (2.85, 1.42, 1.50, 1.50, 0.42, 3.4, 0.0),          # the collar stands to the visor's height: the head is sunk in it
                   (3.15, 1.20, 1.25, 1.42, 0.40, 3.0, 0.0)]}
HELM = {"at": HEAD["at"],
        "rings": [(-0.60, 0.58, 0.62, 0.62, 0.0, 2.8, 0.0),
                  (-0.15, 0.72, 0.80, 0.72, 0.0, 3.0, 0.0),
                  (0.30, 0.70, 0.74, 0.72, -0.04, 3.0, 0.0),
                  (0.62, 0.50, 0.42, 0.56, -0.12, 2.6, 0.0)]}
# boxes, (centre, size) in the world
STACK = ((1.62, -1.00, 10.50), (0.80, 1.30, 3.60))        # the tall feed tower behind the right shoulder
COOLING = ((0.0, -2.20, 10.55), (2.00, 1.50, 2.90))       # the rear cooling assembly's housing
PAULDRON_COOLING = ((-2.30, -1.45, 10.45), (1.40, 1.10, 2.30))   # the cooling / ammo housing in the pauldron's rear


def shifted(rings):
    """(points, faces) of a loft whose rings carry a seventh number, x of the ring's middle."""
    pts, faces = SF.loft([r[:6] for r in rings])
    n = SF.N
    xs = [rings[0][6]] + [r[6] for r in rings] + [rings[-1][6]]
    for k, x in enumerate(xs):
        pts[k * n:(k + 1) * n, 0] += x
    pts[-2, 0] += xs[0]
    pts[-1, 0] += xs[-1]
    return pts, faces


def box(centre, size):
    c, h = np.array(centre, float), np.array(size, float) / 2
    pts = np.array([c + h * (sx, sy, sz) for sz in (-1, 1) for sy in (-1, 1) for sx in (-1, 1)])
    return pts, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]


def cannon_frame(elevation):
    """The cannon's frame to the world at an elevation, 4x4: origin on the pivot's axis at the bore's x, y along the
    bore, z its upper side."""
    a = math.radians(elevation)
    m = np.eye(4)
    m[:3, :3] = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    m[:3, 3] = (CANNON["x"], SHOULDER_Y, SHOULDER_Z)
    return m


# the cannon's envelope in its own frame, as boxes (centre, size): receiver, hood, sleeve, tube, brake
CANNON_BOXES = [((0.0, 0.5, 0.0), (1.9, 6.4, 1.9)), ((-0.35, -0.6, 1.25), (1.5, 2.6, 1.0)), ((0.0, 5.2, -0.1), (0.9, 3.2, 0.9)), ((0.0, 8.6, -0.1), (0.56, 3.6, 0.56)), ((0.0, 10.2, -0.1), (0.72, 1.2, 0.72))]


def masses(view="right"):
    """{name: (cage points in the world, faces, a colour for overlays)}; the cannon at the view's elevation."""
    out = {}
    for name, spec, colour in (("pauldron", PAULDRON, (255, 120, 255)), ("torso", TORSO, (0, 220, 255)), ("helm", HELM, (255, 255, 0))):
        pts, faces = shifted(spec["rings"])
        out[name] = (pts + np.array(spec["at"]), faces, colour)
    for name, b in (("stack", STACK), ("cooling", COOLING), ("pauldron_cooling", PAULDRON_COOLING)):
        out[name] = (*box(*b), (255, 160, 0))
    m = cannon_frame(CANNON["elevation"][view])
    for k, b in enumerate(CANNON_BOXES):
        pts, faces = box(*b)
        out[f"cannon{k}"] = (pts @ m[:3, :3].T + m[:3, 3], faces, (120, 255, 120))
    return out


def cameras():
    return json.loads((HERE / "chimera_cameras.json").read_text(encoding="utf-8"))["views"]


def marks():
    return json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["chimera"]["skeleton"]["views"]
