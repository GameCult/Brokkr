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
ANKLE_CROSS = (0.12, 0.42)       # pass 4: the ankle's cross (pitch pin above, roll pin under it): drop, width
LEG["foot"]["drop"] = J["ankle_r"][2] - ANKLE_CROSS[0]

# the torso, in its frame (the waist pin): a narrow waist under a broad chest
TORSO = {
    "column": (0.36, 0.55),                         # the waist's column: radius, height
    # the equipment module on the back. Pass 3: its top under the head's back and the batteries (the rear elevation and
    # the rear three-quarter draw it from the waist to the shoulders' crown; pass 2 stood it 0.3 m over the head)
    "dorsal": {"x": 0.52, "y": (-0.5, -1.45), "z": (0.2, 1.85)},
    # the batteries' centres, their cells' pitch up and yaw out. Pass 3: their cell faces stand at (1.0, -1.3, 2.05),
    # over the dorsal module's top either side of the head, as the rear three-quarter draws them once its marks sit on
    # the cell faces (follow-up stag-rear3q-batteries). A grid of face places against the stance's camera
    # (stag_cameras.py) prefers 1.6 m up by 1.5 px of 24.9, too little to choose by, and 1.6 m buries them in the
    # module; at 2.05 the left face misses by 33 px, the right by 51, both the same way: a turn of the torso on the
    # waist (18 degrees by the solve's turned model), which the stance build does not pose.
    "battery": {"at": (0.856, -0.976, 1.773), "up": 38.0, "out": 24.0},
    "shoulder": (J["shoulder_r"][0], J["shoulder_r"][1], J["shoulder_r"][2] - WAIST[2]),
    "brow_lip": (0.78, 1.28, 1.73),                  # the brow's lip, its outer front corner (the right; the left its mirror; HULL["Brow"])
}

# Per plate, decided before building (mech-lessons-2026-12-03): "hard" plates have a faceted silhouette in the
# concept; "soft" plates are ones the concept actually curves. Pass 3: the hero at its posed camera draws the breast,
# the brow, its cap, the keel and the chin as flat facets meeting at chamfers (the "curved shells" of the prompt are
# faceted at figure scale: the 37 shells' outer shoulders turn in two chamfers, not a roll), so each is a hard solid
# written by its bounding faces (massing.corners, Bastion pass 2's method), detail plates stepped on its large facets.
# Soft cages stay where the concept truly curves: the flanks wrapping the ribs into the waist, the dorsal cover.
KINDS = {
    "Breast": "hard",       # the 37 shells: front face, its top and bottom chamfers, outer side and two shoulder chamfers, crown, inner cheek
    "Brow": "hard",         # the head's wide faceted wedge, its lip overhanging the recessed visor
    "BrowCap": "hard",      # the raised crown plate stepped on the brow
    "Chin": "hard",         # the plate under the visor
    "Keel": "hard",         # the sternum's pentagon, pointing down between the shells, its centre ridge proud
    "Flank": "soft",        # the lower chest under each breast shell: curved ribs into the waist
    "Dorsal.cover": "soft", # the equipment module's rear cover: a shallow curve
}
# the limbs' plates, every one hard: stag_limbs.KINDS (pass 4)

# The hard hull, in the torso's frame, the right side (x >= 0; mirrored). A plate is {"faces": [(point, outward
# normal)]} (its corners are where three faces meet inside the rest) or {"points": [...], "mirror": True} (one solid
# across the centre line from its right half). Read off the hero at its posed camera and the front elevation, by
# hand (about 0.05 m); depths where only one view shows a face are planes of my choosing.
HULL = {
    # the 37 shell: a broad front face turned a little outboard, its top edge chamfered back to the crown, the outer
    # shoulder rounded by two chamfers into the outer side, the underside cut up in a V toward the waist. Pass 4: the
    # hero draws each shell wider than pass 3 built it (1.06 m, a box beside the head) and turned further outboard,
    # its front face about 30 degrees round (pass 3: 19), its underside cut up in a V both ways. The outer side stays
    # (the elevations' 2.8 m across); the shell grows inward to the head's cheek (1.22 m across), forward 0.1 m, its
    # crown 0.04 m (the arrays' roots stand on it, pass 3's, kept). A first cut also took it 0.28 m lower: the hero at
    # its posed camera drew it a third taller than the sheet, and it went back.
    "Breast": {"faces": [((0.95, 1.2, 1.25), (0.58, 1.0, 0.04)), ((0.95, 0.0, 1.8), (0.0, 0.0, 1.0)), ((0.95, 1.08, 1.7), (0.0, 0.75, 0.66)),
                         ((1.58, 0.0, 1.25), (1.0, 0.0, 0.06)), ((1.5, 0.85, 1.25), (0.9, 0.44, 0.0)), ((1.55, 0.0, 1.68), (0.62, 0.0, 0.78)),
                         ((1.4, 0.0, 1.77), (0.28, 0.0, 0.96)), ((0.36, 0.0, 1.25), (-1.0, 0.08, -0.3)), ((0.95, 0.0, 0.76), (0.0, 0.0, -1.0)),
                         ((1.42, 0.0, 0.98), (0.7, 0.0, -0.72)), ((0.95, 1.1, 0.88), (0.0, 0.62, -0.78)), ((0.5, 1.0, 0.9), (-0.45, 0.4, -0.8)),
                         ((0.95, -0.56, 1.25), (0.0, -1.0, 0.0))],
               "bevel": 0.035, "clad": True},
    # the head: a wide flattened wedge, its lip a front face 0.22 m deep forward over the visor (the hero's camera is
    # under the head: a lip that is only an edge reads as a dark underside), the crown ridged, its back low over the
    # dorsal; the hero draws it about 45% of the chest's width
    "Brow": {"points": [(0.0, 1.6, 1.64), (0.46, 1.53, 1.64), (0.76, 1.26, 1.62), (0.0, 1.66, 1.86), (0.46, 1.59, 1.86), (0.8, 1.3, 1.84),
                        (0.0, 1.3, 2.1), (0.44, 1.24, 2.08), (0.0, 0.45, 2.16), (0.56, 0.45, 2.09), (0.8, 0.5, 1.92),
                        (0.0, -0.25, 2.06), (0.6, -0.25, 1.96), (0.74, -0.25, 1.74), (0.7, 0.6, 1.7), (0.0, 0.6, 1.72)],
             "mirror": True, "bevel": 0.03, "clad": True},
    "BrowCap": {"points": [(0.0, 1.2, 2.18), (0.32, 1.14, 2.16), (0.0, 0.3, 2.24), (0.42, 0.3, 2.18), (0.0, 1.24, 2.08), (0.36, 1.16, 2.06),
                           (0.0, 0.25, 2.12), (0.46, 0.25, 2.08)], "mirror": True, "bevel": 0.02, "clad": False},
    # under the visor, set low and back so a camera under the head sees the visor over it; the visor itself is the
    # cockpit's (stag_body.cockpit), set back 0.3 m behind the brow's lip
    "Chin": {"points": [(0.0, 1.12, 1.42), (0.28, 1.08, 1.42), (0.44, 0.96, 1.41), (0.0, 1.18, 1.3), (0.26, 1.14, 1.3), (0.4, 1.02, 1.3),
                        (0.0, 1.06, 1.18), (0.32, 0.96, 1.18), (0.0, 0.7, 1.42), (0.44, 0.7, 1.42), (0.0, 0.7, 1.18), (0.34, 0.7, 1.18)],
             "mirror": True, "bevel": 0.025, "clad": False},
    # the sternum: a pentagon pointing down between the shells, under the cockpit's dark recess, its centre ridge proud
    # (pass 4: 0.92 m across and down to 0.3, the hero's big centre plate; pass 3 built it 0.68 across)
    "Keel": {"points": [(0.0, 1.24, 1.14), (0.44, 1.14, 1.14), (0.46, 1.08, 0.84), (0.0, 0.94, 0.3), (0.18, 0.93, 0.44),
                        (0.0, 1.3, 0.86), (0.0, 0.75, 1.14), (0.46, 0.75, 1.14), (0.46, 0.75, 0.84), (0.0, 0.7, 0.3)],
             "mirror": True, "bevel": 0.03, "clad": True},
    "Keel.ridge": {"points": [(0.0, 1.33, 1.08), (0.09, 1.3, 1.08), (0.0, 1.35, 0.86), (0.08, 1.32, 0.86), (0.0, 1.03, 0.38),
                              (0.0, 1.14, 1.08), (0.09, 1.14, 1.08), (0.0, 0.95, 0.38)], "mirror": True, "bevel": 0.015, "clad": False},
}
NUMERAL = {"at": (0.95, 1.2, 1.2), "height": 0.4}     # the 37 on each breast's front face, centred (the hero: x 215 and 350)

# The sensor arrays, pass 3: measured off the hero through its posed camera (stag_hero.py arrays; stag_arrays.json:
# the two sides averaged, on the frontal plane through the roots, from each side's marked root). Pass 2's arrays were
# held to the rear elevation's heights and read as a candelabra: short spars splayed sideways under big housings.
# The hero's are a tree that climbs: the trunk rises 0.83 m at 66 degrees to the node, the optical beam runs 1.1 m
# out and up at 30 degrees with the comms tine off it (a third tier), the radar and lidar stems climb near vertical
# (81 and 89 degrees, 0.9 and 0.6 m) and the ir stem leaves the trunk low and climbs inboard. The radar's housing
# stands 2.04 m over the root, the optical's 1.65 m outboard: the array rises 1.9 m over the brow's crown, about a
# quarter of the body's height again (the rear elevation draws 0.65 m; the hero is favoured; the two sides of the
# hero disagree by 0.2 to 0.7 m at the housings). The build stands about 9.3 m to the radar's top against the
# sheet's 8.5 m and its soldier's 6.7 m: the body is held at pass 2's scale and the disagreement recorded here.
# The housings are 0.28 to 0.42 m across, a little smaller than the hero's (about 0.45 m at the solved scale) so
# each spar runs about three times its housing's width (Self's figure-scale reading); depth (y): the side elevation's.
ROOT = (1.0, -0.08, 1.7)
PYLON = 0.1                                          # the pylon's height to the trunk's yoke
NODE = (0.34, 0.0, 0.76)                            # the trunk's top, from the root (measured)
HEAD = 0.14                                          # a head's length: the cross's drop and the wrist's, aimed along the spar's rise
# kind: (centre from the root, size (w, h, d), look yaw outboard in degrees); centres x and z measured, y the side's
HOUSINGS = {
    "optical": ((1.65, 0.15, 1.62), (0.38, 0.28, 0.36), 20.0),
    "radar": ((0.62, 0.02, 2.04), (0.42, 0.32, 0.12), 6.0),
    "lidar": ((0.28, -0.08, 1.67), (0.28, 0.28, 0.28), 0.0),
    "ir": ((-0.13, 0.1, 1.48), (0.32, 0.25, 0.3), -10.0),
    "comms": ((1.32, 0.24, 1.0), (0.34, 0.34, 0.16), 34.0),
}
# branch: (parent, where along the parent 0..1, the far end: a housing's kind (its tip) or a point, radii root and tip)
# Three tiers: the trunk; the optical beam, the radar, lidar and ir stems off it; the comms tine off the beam (where
# the hero's comms spar leaves it, 0.42 along).
BRANCHES = {
    "optical": ("trunk", 1.0, "optical", (0.085, 0.062)),
    "comms": ("optical", 0.42, "comms", (0.062, 0.048)),
    "radar": ("trunk", 1.0, "radar", (0.075, 0.055)),
    "lidar": ("trunk", 0.9, "lidar", (0.065, 0.05)),
    "ir": ("trunk", 0.72, "ir", (0.065, 0.05)),
}
TRUNK_R = (0.17, 0.13)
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
            "battery.r": (1.0, -1.3, wz + 2.05), "battery.l": (-1.0, -1.3, wz + 2.05)}
