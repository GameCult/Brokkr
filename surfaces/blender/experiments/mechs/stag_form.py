"""STAG's numbers (images/37.webp; design intent: the operator's prompt, scratchpad batch3-design-prompts.md, ruled
aetheria-release:ruling:concept-prompt-is-design-intent). Plain Python: stag_cameras.py reads it without Blender.

World: x to the mech's right, y forward, z up, metres, the ground at z = 0. The sheet's scale comparison gives
8.5 m to the top of the sensor arrays. The skeleton is legplan.solve on the REAR elevation (half-spans, heights)
and legplan.depth on the LEFT elevation (how far each leg joint stands before the hip: the digitigrade zigzag).

TORSO is in the torso's frame: origin on the waist pin, axes the world's. ARRAYS are in an array's frame: origin
on the pylon's root on the shoulder, x outboard (mirrored per side), y forward, z up.
"""
import json
from pathlib import Path

import legplan

HERE = Path(__file__).resolve().parent
SK = legplan.solve("stag", "rear", ("hock",))
DEPTH = legplan.depth("stag", "side")
DEPTH.update(elbow=-0.12, wrist=0.32, waist=0.0, shoulder=0.0)     # the arms are hidden in the side view: the hero view's lean
J = legplan.points(SK, DEPTH)
WAIST = J["waist"]
HEIGHT = SK["height"]

# legs: the yoke under the pelvis drops to the hip pin
LEG = {"pin_r": 0.11, "links": [(0.42, 0.5), (0.36, 0.42), (0.32, 0.38)], "yoke": (0.42, 0.62, 0.66),
       "limits": [("hip_pitch", 70.0, 45.0), ("knee_pitch", 60.0, 50.0), ("hock_pitch", 50.0, 60.0)],
       "foot": dict(width=1.25, length=1.85, drop=0.0, pin_r=0.11)}
LEG["foot"]["drop"] = J["ankle_r"][2]

# the torso, in its frame (the waist pin): a narrow waist under a broad chest
TORSO = {
    "column": (0.36, 0.55),                         # the waist's column: radius, height
    "chest_z": (0.55, 1.85),                        # the chest's mass from the abdomen's top to the shoulders' crown
    "breast": {"x": (0.32, 1.58), "z": (0.75, 1.78), "y": (-0.62, 0.92)},   # each "37" shell: inboard and outboard x, low and high z, rear and front y
    "keel": {"top": (0.62, 1.25, 1.62), "low": (0.26, 0.8, 0.45)},         # the centre plate: half-width, y, z at its top and its point
    "brow": {"tip": (0.0, 1.5, 1.66), "half": 0.86, "back": -0.1, "z": (1.72, 2.02)},
    "cockpit": {"at": (0.0, 1.05, 1.5), "size": (1.0, 0.7, 0.36)},
    "dorsal": {"x": 0.5, "y": (-0.42, -1.48), "z": (-0.15, 2.26)},          # the equipment module on the back
    "battery": {"at": (0.84, -0.95, 2.05), "size": (0.76, 0.72, 0.92), "up": 32.0, "out": 22.0},
    "shoulder": (J["shoulder_r"][0], J["shoulder_r"][1], J["shoulder_r"][2] - WAIST[2]),
}

# the sensor arrays: the pylon's root on the breast shell's crown, and per housing its centre in the array's frame
ROOT = (1.02, -0.08, 1.62)                          # in the torso's frame, the right one; the left is its mirror
PYLON = 0.18                                         # the pylon's height to the trunk's yoke
TRUNK = (0.06, 0.0, 0.6)                            # the trunk's node (its clevis), from the root
HOUSINGS = {                                         # kind: (centre from the root, size (w, h, d), look yaw outboard, degrees)
    "optical": ((1.0, 0.06, 1.0), (0.42, 0.34, 0.38), 14.0),
    "comms": ((0.92, 0.3, 0.7), (0.34, 0.28, 0.32), 26.0),
    "radar": ((0.5, 0.12, 1.36), (0.4, 0.3, 0.34), 6.0),
    "lidar": ((-0.14, -0.14, 1.12), (0.32, 0.28, 0.34), -4.0),
    "ir": ((-0.3, 0.2, 1.32), (0.32, 0.28, 0.32), -10.0),
}
# The fan: the rear elevation's spans and heights (the arrays' top is the figure's, 8.5 m), widened toward the hero
# view's lift (stag_cameras.py lift, the two arrays averaged), which the hero camera's 22 px rms leaves loose; the
# order round the node is the inset's: the infrared and lidar housings stacked high on the inboard stem, the radar
# on the long upper spar, the optical housing farther out and lower, the comms housing low and outboard.
KINDS = tuple(HOUSINGS)


def cameras():
    """The solved cameras (stag_cameras.py writes them): {view: camera record}."""
    return json.loads((HERE / "stag_cameras.json").read_text(encoding="utf-8"))


def array_world(side, point):
    """A point of an array's frame in the world: side 1 the right array, -1 the left."""
    x, y, z = point
    rx, ry, rz = ROOT
    return (side * (rx + x), ry + y, WAIST[2] + rz + z)


def housing_points():
    """The housings' centres in the world, {"r.optical": (x, y, z), ...}."""
    return {f"{'r' if s > 0 else 'l'}.{k}": array_world(s, v[0]) for s in (1, -1) for k, v in HOUSINGS.items()}
