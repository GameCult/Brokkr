"""STAG's numbers (images/37.webp; design intent: the operator's prompt, scratchpad batch3-design-prompts.md, ruled
aetheria-release:ruling:concept-prompt-is-design-intent). Plain Python: stag_cameras.py reads it without Blender.

World: x to the mech's right, y forward, z up, metres, the ground at z = 0. The sheet's scale comparison gives
8.5 m to the top of the sensor arrays. The skeleton is legplan.solve on the REAR elevation (half-spans, heights)
and legplan.depth on the LEFT elevation (how far each leg joint stands before the hip: the digitigrade zigzag).

TORSO is in the torso's frame: origin on the waist pin, axes the world's. ARRAY is in an array's frame: origin
on the pylon's root on the shoulder, x outboard (mirrored per side), y forward, z up.

Pass 2. Where the hero view and the elevations disagree, the hero is favoured and the disagreement recorded here:
  arrays   the hero draws them about 1.5 times the rear elevation's size (stag_cameras.py arrays: lifted at the
           side elevation's depth, the outboard housings 1.3 to 1.5 m out against the rear's 0.8 to 1.0, the tops
           2.0 to 2.5 m up against 1.3 to 1.5). Taken: the outboard reach toward the hero's (optical 1.35 m, the
           hero's 1.5, the rear's 1.0: at the full 1.5 the 8.5 m cap laid the spars near flat, a candelabra, not an
           antler); the height held to the scale comparison's 8.5 m (the rear's heights). Depth: the side
           elevation's (the stems stand over the chest, not ahead of it).
  chest    the hero draws the breast shells narrower than pass 1 built them; the front and rear elevations agree
           with the hero at about 2.75 to 2.85 m across the breast shells. Taken: 2.8 m (pass 1 built 3.3).
  brow     the hero's brow lip spans about 1.5 m at the solved camera, the front elevation's 1.0 m. Taken: 1.1 m.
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
    "dorsal": {"x": 0.52, "y": (-0.5, -1.45), "z": (0.2, 2.42)},             # the equipment module on the back
    "battery": {"at": (0.9, -1.12, 2.2), "up": 38.0, "out": 24.0},          # the batteries' centres, their cells' pitch up and yaw out
    "shoulder": (J["shoulder_r"][0], J["shoulder_r"][1], J["shoulder_r"][2] - WAIST[2]),
    "brow_lip": (0.55, 1.38, 1.76),                  # the brow's lip, its outer front corner (the right; the left its mirror)
}

# Per plate, decided before building (mech-lessons-2026-12-03): "hard" plates have a faceted silhouette in the
# concept and are cages creased fully along every facet edge; "soft" plates are ones the concept actually curves.
KINDS = {
    "Breast": "hard",       # the "37" shells: flat faces, chamfered facets, a crisp outer corner
    "Brow": "hard",         # the sculpted brow: a faceted wedge with a lip, its crown ridge a facet edge
    "BrowCap": "hard",      # the smaller crown plate layered over the brow
    "Chin": "hard",         # the plate under the cockpit
    "Keel": "hard",         # the sternum's stepped V, two layers
    "Flank": "soft",        # the lower chest under each breast shell: curved ribs into the waist
    "Dorsal.cover": "soft", # the equipment module's rear cover: a shallow curve
    "Shield": "soft",       # the thigh shields: ovoid, one crease down the outer front
    "Plate": "hard",        # shin, metatarsus and forearm plates: a ridge and flat faces
    "Shell": "soft",        # the upper arms' shells
}

# The sensor arrays. ROOT: the pylon's foot on the breast shell's crown, in the torso's frame (the right; the left
# its mirror). The tree is the antler's: a short trunk on the pylon to the node; from the node the main beam
# outboard and up, toward the optical housing; off the beam a tine up (radar); low off the trunk the inner stem
# (lidar), a tine inboard (ir) and a long tine out (comms). Each terminal spar carries one housing on a tilt head (a cross and a wrist, 0.2 m) above its tip.
ROOT = (1.0, -0.08, 1.7)
PYLON = 0.1                                          # the pylon's height to the trunk's yoke
NODE = (0.1, 0.0, 0.55)                             # the trunk's top, from the root
HEAD = 0.2                                           # a head's length: the cross's drop and the wrist's, aimed along the spar's rise
# kind: (centre from the root, size (w, h, d), look yaw outboard in degrees). Centres: the hero's outboard reach
# (stag_cameras.py arrays, the two sides averaged), the rear elevation's heights less 0.12 m so the radar's top
# stands at the scale comparison's 8.5 m, the side elevation's depth.
HOUSINGS = {
    "optical": ((1.35, 0.15, 1.18), (0.4, 0.3, 0.4), 20.0),
    "radar": ((0.5, 0.02, 1.32), (0.46, 0.32, 0.14), 6.0),
    "lidar": ((0.18, -0.08, 1.1), (0.3, 0.3, 0.3), 0.0),
    "ir": ((-0.18, 0.1, 1.0), (0.34, 0.26, 0.32), -10.0),
    "comms": ((1.15, 0.24, 0.8), (0.38, 0.38, 0.18), 34.0),
}
# branch: (parent, where along the parent 0..1, the far end: a housing's kind (its tip) or a point, radii root and tip)
BRANCHES = {
    "beam": ("trunk", 1.0, (0.68, 0.07, 0.72), (0.11, 0.085)),
    "optical": ("beam", 1.0, "optical", (0.085, 0.06)),
    "radar": ("beam", 0.25, "radar", (0.075, 0.055)),
    "stem": ("trunk", 0.3, "lidar", (0.09, 0.065)),
    "ir": ("trunk", 0.12, "ir", (0.07, 0.05)),
    "comms": ("trunk", 0.5, "comms", (0.08, 0.055)),
}
TRUNK_R = (0.18, 0.14)
KINDS_ARRAY = tuple(HOUSINGS)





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


def design_points():
    """Points the cameras read before a build writes its own: brow lip corners, soles, battery faces."""
    wz = WAIST[2]
    bx, by, bz = TORSO["brow_lip"]
    return {"brow.r": (bx, by, wz + bz), "brow.l": (-bx, by, wz + bz),
            "sole.r": (J["ankle_r"][0], J["ankle_r"][1] + 0.25, 0.0), "sole.l": (J["ankle_l"][0], J["ankle_l"][1] + 0.25, 0.0),
            "battery.r": (0.95, -1.25, wz + 2.4), "battery.l": (-0.95, -1.25, wz + 2.4)}
