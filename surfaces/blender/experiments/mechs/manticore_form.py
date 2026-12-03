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
# y 2.45; the three pods stand forward of it as shells of their own.
HULL = [(-3.05, 1.3, 2.62, 2.22, 1.36), (-2.45, 1.66, 2.98, 2.34, 1.12), (-1.2, 1.82, 2.84, 2.3, 1.02), (0.4, 1.82, 2.62, 2.22, 1.02),
        (1.6, 1.66, 2.44, 2.12, 1.08), (2.45, 1.3, 2.24, 1.96, 1.2)]

# the forward pods (39 hero; 40 COCKPIT (RECESSED) and FORWARD LASER EMITTERS for detail). A laser pod is an
# octagonal tube: (y, half width, top, bottom) at each station, rear to front, centred at x = +-POD_X; its front is an
# open aperture with the laser deep in it.
POD_X = 1.3
POD_RINGS = [(0.3, 0.5, 2.44, 1.44), (1.45, 0.49, 2.38, 1.44), (2.5, 0.48, 2.3, 1.46), (3.05, 0.47, 2.28, 1.48)]   # the last is the front's rim
POD_RAKE = 0.1                  # the hood: the front's top stands this far forward of its bottom
APERTURE = (0.22, 0.2, -0.2)    # the aperture in the pod's front: half width, half height, its centre below the front's middle
LASER_DEPTH = 0.36              # the lens stands this far behind the front
# the cockpit pod, the tallest of the three and the furthest forward (39 hero, 40 FRONT VIEW): its stations (y, roof,
# side top, bottom) rear to front; roof half width, side half width
COCKPIT_ROWS = [(0.4, 2.8, 2.46, 1.46), (1.45, 2.8, 2.46, 1.46), (2.4, 2.2, 2.12, 1.44), (3.05, 2.08, 2.0, 1.42), (3.4, 1.98, 1.9, 1.42)]
COCKPIT_W = (0.42, 0.64)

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
LASERS = [(-1.3, 3.05 - 0.36, 1.66), (1.3, 3.05 - 0.36, 1.66)]   # the lens, LASER_DEPTH behind the aperture's rim
COCKPIT = (0.0, 1.93, 2.5)     # the windscreen's middle (the hero mark "cockpit")

# marks: sheet pixels of named points (1024 wide sheets). Sheet 39 the hero; sheet 40 the side, front, rear boxes
MARKS = {
    "hero39": {"box": [0, 0, 1024, 1024], "sheet": "39.webp", "joints": {
        "launcher": [520, 62], "j3": [664, 78], "j2": [768, 188], "j1": [718, 334], "j0": [800, 372],
        "laser_r": [272, 523], "laser_l": [497, 527], "cockpit": [408, 468],
        "knee_fr": [217, 488], "knee_fl": [722, 498], "knee_bl": [842, 498],
        "foot_fr": [112, 782], "foot_fl": [640, 826], "foot_bl": [930, 756], "foot_br": [318, 734],
        "muzzle_r": [246, 668], "muzzle_l": [412, 672]}},
    "side40": {"box": [215, 600, 515, 790], "sheet": "40.webp", "joints": {
        "launcher": [400, 612], "j3": [450, 612], "j2": [476, 640], "j1": [470, 682], "j0": [452, 700],
        "laser_l": [262, 722], "knee_fl": [298, 712], "knee_bl": [452, 724], "foot_fl": [272, 763], "foot_bl": [488, 763]}},
    "front40": {"box": [0, 600, 215, 790], "sheet": "40.webp", "joints": {
        "launcher": [111, 612], "laser_r": [77, 722], "laser_l": [141, 722], "knee_fr": [42, 715], "knee_fl": [178, 715],
        "foot_fr": [36, 766], "foot_fl": [186, 766], "j0": [111, 690]}},
}


# the shields' paint (39 hero): MANTICORE over the unit's wings on the right front shield, 07 on the left front
SHIELD_MARKS = {"LegFR": dict(text="MANTICORE", emblem=True), "LegFL": dict(text="07")}

# trace-fit (brokkr_reference.fit_shell): the pods' hard runs traced on sheet 39 at the kept hero camera, each line
# drawn from the run's rear end to its front (sheet pixels, 1024 wide). Traced by hand off a 3x crop: the top
# panel edges of the two laser pods and the nose's roof edges
TRACES39 = {
    "PodR": {"top_out": [[343, 410], [292, 450], [243, 490]], "top_in": [[372, 438], [336, 466], [300, 493]]},
    "PodL": {"top_out": [[603, 427], [571, 459], [540, 492]], "top_in": [[530, 410], [492, 453], [453, 497]]},
    "Cockpit.pod": {"nose_r": [[367, 493], [351, 519], [335, 545]], "nose_l": [[420, 503], [413, 525], [407, 547]]},
}
TRACE_TOL = 8.0          # px: nine tenths of each hand trace within this of its built run
FIT_SHARE = 0.03         # the prior: a move of this share of the shell's diagonal costs a pixel
FIT_MAX_MOVE = 0.2       # m: a fit that moves a cage point further than this is reported and not taken (the hero camera misses its marks by 15-36 px)

# the tail's linkages, inside the curl (39's rams' side): a four-bar each side of the link in the planes x = +-LINK_X
# [joint]. Designs in manticore_fourbars.json (fourbar_design.py), tried in order against the build's clearance
LINK_X = {"TailJ0": 1.1, "TailJ1": 0.98, "TailJ2": 1.0}
