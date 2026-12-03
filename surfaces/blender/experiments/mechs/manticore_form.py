"""MANTICORE's numbers: where the skeleton stands, the tail's poses and limits, and the marks the cameras are solved
from. World: x to the mech's right, y forward, z up, metres, the ground at z = 0, the origin under the hull's middle.

Which sheet each number comes from (the coordinator's rulings of 2026-12-03: sheet 40 for the body's geometry, sheet
39 for the surface language and the forward hull's three pods, 40's insets for part detail; pass 2: keep 39's
longer tail, hold 40's numbers for the body only):
  sheet 40, SIDE VIEW    the hull's length and height, where the legs stand fore and aft, the front legs shorter
                         (DIMENSIONS: length 8.6, width 4.2)
  sheet 40, FRONT/REAR   the hull's width, the legs' spread, the tail on the centre line and broad
  sheet 39, hero         the character line (a low broad deck rising into the tail's pivot), the three forward pods
                         (cockpit between two laser pods, each its own shell, lasers deep in octagonal apertures),
                         the deck's layered plates, the arms under it, the leg shields and their markings, the tail's
                         size (40's side tail scaled TAIL_SCALE about the pivot; 39's body-solved camera misses the
                         pivot by 150 px, so the tail is not lifted from 39 point by point)
  inferred               the belly, the tail's yaw (no sheet shows it turned), the rams' seats, the arms' pitch,
                         the stowed pose (the brief: the tail lies along the deck)
"""
HULL_Z0 = 1.32                        # the hull_frame's flange plane: the corner bearings' faces
FRAME = dict(fx=1.42, fy=1.95, rf=0.38, bx=1.48, by=-1.9, rb=0.36, ty=-2.35, tz=1.38, tr=0.5, ax=0.78, ay=2.55, ar=0.2, depth=0.6)

# the hull's mass, stations fore and aft (y, half width, top, shoulder, belly): 40 SIDE and FRONT for the sizes, 39's
# character line for the top: low and broad at the front, rising into the tail's pivot at the back. The mass ends at
# y 2.45; the three pods stand forward of it as shells of their own. Pass 3: the core is hard (its corners are
# these sections'), and its top under the pivot drops to 2.78 so the pivot's drums stand clear of it; the collar
# (COLLAR) and the coxa carry the rise into the tail.
HULL = [(-3.05, 1.3, 2.56, 2.22, 1.36), (-2.45, 1.66, 2.78, 2.34, 1.12), (-1.2, 1.82, 2.84, 2.3, 1.02), (0.4, 1.82, 2.62, 2.22, 1.02),
        (1.6, 1.66, 2.44, 2.12, 1.08), (2.45, 1.3, 2.24, 1.96, 1.2)]

# the forward pods (39 hero; 40 COCKPIT (RECESSED) and FORWARD LASER EMITTERS for detail). A laser pod is an
# octagonal tube: (y, half width, top, bottom) at each station, rear to front, centred at x = +-POD_X; its front is an
# open aperture with the laser deep in it.
POD_X = 1.08                    # pass 3: inboard of the front shields, as 40 FRONT VIEW draws the lasers (between the knees and the centre line)
# pass 3: the pods shortened to start at y 0.9 and their tops raised at the rear (39's hero camera, solved on the
# forward hull, put the vent boxes on their rear tops 17-31 px under where 39 draws them)
POD_RINGS = [(0.9, 0.46, 2.62, 1.44), (1.7, 0.45, 2.52, 1.44), (2.5, 0.44, 2.36, 1.46), (3.05, 0.43, 2.28, 1.48)]   # the last is the front's rim
POD_RAKE = 0.1                  # the hood: the front's top stands this far forward of its bottom
APERTURE = (0.22, 0.2, 0.0)     # the aperture in the pod's front: half width, half height, its centre above the front's middle (pass 3: 39 centres it)
LASER_DEPTH = 0.36              # the lens stands this far behind the front
# the cockpit pod, the tallest of the three and the furthest forward (39 hero, 40 FRONT VIEW): its stations (y, roof,
# side top, bottom) rear to front; roof half width, side half width. Pass 3: two hard blocks, the canopy (rows 0-2,
# the windscreen on the slope between rows 1 and 2) and the nose (rows 2-4), since the profile turns concave at row 2;
# the nose's bottom drops to 1.22 (39: the nose stands lower than the laser pods; the pass 2 camera missed it 44 px low)
# the windscreen moved forward and the nose shortened (the solved hero camera put pass 2's windscreen 30 px behind
# 39's and its nose 45 px ahead of it)
COCKPIT_ROWS = [(0.4, 2.8, 2.46, 1.46), (2.25, 2.8, 2.46, 1.46), (2.72, 2.22, 2.14, 1.4), (2.95, 2.1, 2.02, 1.28), (3.2, 2.0, 1.92, 1.22)]
COCKPIT_W = (0.36, 0.56)
FRAME_D = 0.5                   # the laser pod's armoured aperture frame: this deep from the pod's front back to its dark wall
APERTURE_IN = (0.3, 0.3, 0.11, 0.09)   # the aperture's inner octagon: half width, half height, top and bottom chamfers

# legs: (hip pin, knee pin, ankle pin) for the right side, mirrored for the left; front shorter and heavier (40)
LEGS = {
    "f": dict(socket="hip_f%s", hip=(1.42, 1.95, 0.84), knee=(1.88, 2.7, 2.02), ankle=(2.08, 3.3, 0.42), coxa=(0.48, 0.62, 0.62, 0.12),
              links=[(None, 0.6, 0.62), (None, 0.58, 0.58)], foot=dict(width=1.32, length=1.72, drop=0.46, pin_r=0.12, heavy=True)),
    "b": dict(socket="hip_b%s", hip=(1.48, -1.9, 0.86), knee=(2.02, -2.75, 2.08), ankle=(2.24, -3.5, 0.38), coxa=(0.46, 0.52, 0.52, 0.1),
              links=[(None, 0.5, 0.52), (None, 0.46, 0.48)], foot=dict(width=1.18, length=1.55, drop=0.42, pin_r=0.1, heavy=False)),
}

# the tail: pins J0 (the rear pivot, on the coxa's clevis) .. J3 (the launcher's elevation), standing as 40 SIDE
# draws it and scaled TAIL_SCALE about J0 to 39's longer tail (the coordinator's ruling, pass 2); links (length from
# the pins, width, depth): 40 FRONT draws the tail broad
TAIL_SCALE = 1.15
_J0 = (0.0, -2.35, 1.32 + 1.38 + 0.6)      # the pivot stands on a tall coxa: the drive at J0 needs room under the tail when it lies along the deck
_PINS40 = [(0.0, -0.9, 0.98), (0.0, -0.67, 2.02), (0.0, 0.29, 2.26)]      # 40 SIDE, from J0
TAIL = dict(coxa=(0.6, 1.0, 0.9, 0.17), pins=[_J0] + [(0.0, _J0[1] + TAIL_SCALE * dy, _J0[2] + TAIL_SCALE * dz) for _, dy, dz in _PINS40],
            links=[(None, 1.15, 0.98), (None, 1.1, 0.92), (None, 1.0, 0.86)], end=("wrist", "Elev", dict(ring_r=0.26, drop=0.44, width=0.62, pin_r=0.17)))
# each joint's range about the standing pose (degrees, positive pitches the next segment forward over the hull). J0
# swings the tail from standing to lying along the deck (stowed): 150 degrees, more than any direct ram turns
TAIL_LIMITS = {"yaw": (-40.0, 40.0), "j0": (-32.0, 118.0), "j1": (-40.0, 35.0), "j2": (-58.0, 28.0), "elev": (-30.0, 40.0)}
# the tail sheet's three poses, angles about standing; stowed lays S1 forward at 18 degrees over the deck and S2,
# S3 level along it, the launcher over the forward deck behind the cockpit
TAIL_POSES = {"stowed": {"yaw": 0.0, "j0": 114.6, "j1": -35.1, "j2": -57.5, "elev": -20.0},
              "raised": {"yaw": 0.0, "j0": 0.0, "j1": 0.0, "j2": 0.0, "elev": 0.0},
              "aimed": {"yaw": 28.0, "j0": -12.0, "j1": 18.0, "j2": 22.0, "elev": 24.0}}

ARMS = dict(socket="arm_%s", coxa=(0.22, 0.34, 0.34, 0.07), upper=(0.62, 0.32, 0.32), aim=(0.0, 0.55, -0.83))
LASERS = [(-1.08, 3.05 - 0.36, 1.88), (1.08, 3.05 - 0.36, 1.88)]   # the lens, LASER_DEPTH behind the aperture's rim, centred in it
COCKPIT = (0.0, 2.48, 2.51)    # the windscreen's middle (the hero mark "cockpit")

# marks: sheet pixels of named points (1024 wide sheets). Sheet 39 the hero; sheet 40 the side, front, rear boxes
MARKS = {
    "hero39": {"box": [0, 0, 1024, 1024], "sheet": "39.webp", "joints": {
        "launcher": [520, 62], "j3": [664, 78], "j2": [768, 188], "j1": [718, 334], "j0": [800, 372],
        "laser_r": [272, 523], "laser_l": [497, 527], "cockpit": [408, 468],
        "knee_fr": [217, 488], "knee_fl": [722, 498], "knee_bl": [842, 498],
        "foot_fr": [112, 782], "foot_fl": [640, 826], "foot_bl": [930, 756], "foot_br": [318, 734],
        "muzzle_r": [246, 668], "muzzle_l": [412, 672],
        # pass 3, the forward hull's hard corners, read off a 3x crop under a 20 px grid: each laser pod's armoured
        # frame (the top's middle, the bottom's middle, the outer side's middle), the windscreen's top middle, the
        # nose's bottom middle
        "podR_top": [270, 492], "podR_bot": [268, 566], "podR_out": [233, 528], "podL_top": [492, 497], "podL_bot": [492, 582], "podL_out": [541, 535],
        "wind_top": [425, 440], "nose_bot": [405, 606], "ventR": [358, 414], "ventL": [548, 414]}},
    "side40": {"box": [215, 600, 515, 790], "sheet": "40.webp", "joints": {
        "launcher": [400, 612], "j3": [450, 612], "j2": [476, 640], "j1": [470, 682], "j0": [452, 700],
        "laser_l": [262, 722], "knee_fl": [298, 712], "knee_bl": [452, 724], "foot_fl": [272, 763], "foot_bl": [488, 763]}},
    "front40": {"box": [0, 600, 215, 790], "sheet": "40.webp", "joints": {
        "launcher": [111, 612], "laser_r": [77, 722], "laser_l": [141, 722], "knee_fr": [42, 715], "knee_fl": [178, 715],
        "foot_fr": [36, 766], "foot_fl": [186, 766], "j0": [111, 690]}},
}


# the marks 39's hero camera is solved on (pass 3, follow-up manticore-hero-camera-for-trace-fit): the forward hull's
# hard corners only. Left out, and reported through the camera as misses: the tail (39 draws it bigger than 40's,
# ruled to stay), the feet, knees and the arms' muzzles (39 stands the legs taller and hangs the arms lower than 40's
# geometry, which the body holds: pass 2's solve with them put the camera at the deck's height, elevation 0, where
# 39 plainly looks down on the pods' tops). Over these marks the error is flat from 40 to 800 mm (16.2 to 16.5 px
# in a sweep), so the lens is chosen from 39's perspective: the near (07) shield drawn about 1.2 times the far one's
# size, which a 60 mm lens at the solved distance (18 m, the shields 3.5 m apart in depth) gives; 130 mm gives 1.09.
HERO_SOLVE = ("laser_r", "laser_l", "cockpit", "podR_top", "podR_bot", "podR_out", "podL_top", "podL_bot", "podL_out", "wind_top", "nose_bot", "ventR", "ventL")
HERO_LENS = 60.0

# the shields' paint (39 hero: MANTICORE over the unit's wings on the right front shield, 07 on the left front)
SHIELD_MARKS = {"LegFR": dict(text="MANTICORE", emblem=True), "LegFL": dict(text="07")}

# the leg shields (39 hero): an elongated hexagonal plate on the shin, a narrower upper plate folded back above it with
# a tab at the fold, side flanges turned back round the shin. Front shields face forward and a little out: 39 draws
# the far (MANTICORE) shield 0.78 of the near (07) one's width from a camera about 28 degrees to the left, which a
# face turned 14 degrees out gives (cos 14 against cos 42); the rear shields stand on the shin's outer face.
# length, width (m), yaw out of the facing (degrees), facing (+1 forward, -1 back), how far past the knee its top
# stands along the shin; the bottom stops at the ankle, clear of the foot (39 shows the foot's works under it)
SHIELDS = {"f": dict(length=1.95, width=1.2, yaw=14.0, facing=1.0, top=0.22), "b": dict(length=1.7, width=1.05, yaw=70.0, facing=-1.0, top=0.1)}

# the tail's linkages, inside the curl (39's rams' side): a four-bar each side of the link in the planes x = +-LINK_X
# [joint]. Designs in manticore_fourbars.json (fourbar_design.py), tried in order against the build's clearance
LINK_X = {"TailJ0": 1.1, "TailJ1": 0.98, "TailJ2": 1.0}
# the design each four-bar took in the last full build (pass 3), tried first; the rest follow in order if it fails
LINK_DESIGN = {"TailJ0": 15, "TailJ1": 0, "TailJ2": 0}

# plate kinds (mech-lessons-2026-12-03): hard where 39 draws a faceted silhouette, soft only where it curves. 39 draws
# every plate of this mech chamfered and flat-faced, the tail's carapaces included; the round forms are turned
# machinery (bearings, drums, the launcher's tubes), not plates. So no plate is soft. manticore_hard reports every
# plate it makes under its family here.
KINDS = {"Hull.core": "hard", "Deck.*": "hard", "Flank.*": "hard", "Rear.*": "hard", "Pod*.body": "hard", "Pod*.rim*": "hard", "Pod*.hood": "hard",
         "Pod*.vent": "hard", "Cockpit.canopy": "hard", "Cockpit.nose": "hard", "Cockpit.visor": "hard", "Cockpit.step": "hard", "Cockpit.chin": "hard", "Pivot.collar*": "hard",
         "Leg*.shield*": "hard", "Tail.S*.plate*": "hard", "Tail.S*.side*": "hard", "Tail.S*.inner": "hard"}

# the deck's and flanks' hard plating (39 hero: the deck behind the pods is dense, chamfered, layered plating, each
# plate its own flat-faced slab with a raised panel and bolts on it). Each plate is laid on the hull's hard core
# where the core's surface lies under its four corners, its face fitted flat through them, lifted `lift` proud of the
# highest. Columns across the deck are shares of the core's half width at each station, so the plating follows the
# hull's taper; rows run fore and aft (y). The pivot's collar stands in the deck's middle at the rear, so a plate
# whose middle falls within PIVOT_CLEAR of the pivot is not laid. Lifts alternate so neighbours step.
# (tag, x share from, to, mirrored, [(y from, to, lift)])
DECK = [("Spine", -0.2, 0.2, False, [(-1.3, -0.48, 0.2), (-0.42, 0.42, 0.15)]),
        ("In", 0.23, 0.52, True, [(-3.0, -2.35, 0.12), (-1.45, -0.72, 0.1), (-0.66, 0.88, 0.14)]),
        ("Mid", 0.55, 0.8, True, [(-3.0, -2.2, 0.1), (-2.14, -1.4, 0.15), (-1.34, -0.52, 0.1), (-0.46, 0.88, 0.13)]),
        ("Out", 0.83, 0.99, True, [(-2.95, -1.92, 0.12), (-1.86, -0.84, 0.08), (-0.78, 0.88, 0.12)])]
# the flanks: bands as shares of the height from the belly's foot to the shoulder; (tag, z share from, to, [(y from, to, lift)])
# the lower band stops forward of the rear thigh, which swings past the hull's side
FLANK = [("Up", 0.5, 0.98, [(-2.95, -1.98, 0.1), (-1.92, -0.96, 0.14), (-0.9, 0.88, 0.1)]),
         ("Low", 0.04, 0.46, [(-1.5, -0.56, 0.08), (-0.5, 0.88, 0.12)])]
# the rear face: (tag, x share from, to, z share from, to, lift)
REAR = [("In", 0.04, 0.5, 0.2, 0.92, 0.1), ("Out", 0.53, 0.96, 0.2, 0.85, 0.14)]
PIVOT_CLEAR = 1.2
COLLAR = dict(r_in=0.82, r_out=1.2, z_top=2.9, z_foot=2.55)   # the pivot's armoured collar: eight hard blocks round the coxa
GAP = 0.05               # between neighbouring plates: the dark core shows through as the panel line
