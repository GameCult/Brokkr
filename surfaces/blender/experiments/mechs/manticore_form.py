"""MANTICORE's numbers: where the skeleton stands, the tail's poses and limits, and the marks the cameras are solved
from. World: x to the mech's right, y forward, z up, metres, the ground at z = 0, the origin under the hull's middle.

Which sheet each number comes from (the coordinator's ruling of 2026-12-03: sheet 40 for geometry, sheet 39 for
the surface language, 40's insets for part detail):
  sheet 40, SIDE VIEW    the hull's length and height, the tail's three segments and its standing pose, where the
                         legs stand fore and aft, the front legs shorter (DIMENSIONS: length 8.6, width 4.2, height
                         with the tail up 5.1)
  sheet 40, FRONT/REAR   the hull's width, the legs' spread, the tail on the centre line
  sheet 39, hero         the forward hull's three pods (cockpit between two laser pods), the arms under it, the leg
                         shields, the tail's rams; the solved hero camera
  inferred               the belly, the tail's yaw (no sheet shows it turned), the rams' seats, the arms' pitch
"""
HULL_Z0 = 1.32                        # the hull_frame's flange plane: the corner bearings' faces
FRAME = dict(fx=1.42, fy=1.95, rf=0.38, bx=1.48, by=-1.9, rb=0.36, ty=-2.35, tz=0.98, tr=0.46, ax=0.78, ay=2.55, ar=0.2, depth=0.6)

# the hull's mass, stations fore and aft (y, half width, top, shoulder, belly): 40 SIDE and FRONT
HULL = [(-3.0, 1.2, 2.4, 2.05, 1.32), (-2.3, 1.62, 2.66, 2.2, 1.1), (-0.6, 1.8, 2.78, 2.28, 1.02), (1.3, 1.78, 2.66, 2.22, 1.02),
        (2.55, 1.5, 2.28, 1.98, 1.12), (3.3, 1.08, 1.86, 1.72, 1.34)]

# legs: (hip pin, knee pin, ankle pin) for the right side, mirrored for the left; front shorter and heavier (40)
LEGS = {
    "f": dict(socket="hip_f%s", hip=(1.42, 1.95, 0.84), knee=(1.88, 2.7, 2.02), ankle=(2.08, 3.3, 0.42), coxa=(0.48, 0.62, 0.62, 0.12),
              links=[(None, 0.6, 0.62), (None, 0.58, 0.58)], foot=dict(width=1.0, length=1.3, drop=0.42, pin_r=0.12, heavy=True)),
    "b": dict(socket="hip_b%s", hip=(1.48, -1.9, 0.86), knee=(2.02, -2.75, 2.08), ankle=(2.24, -3.5, 0.38), coxa=(0.46, 0.52, 0.52, 0.1),
              links=[(None, 0.5, 0.52), (None, 0.46, 0.48)], foot=dict(width=0.9, length=1.2, drop=0.38, pin_r=0.1, heavy=False)),
}

# the tail: pins J0 (the rear pivot, on the coxa's clevis) .. J3 (the launcher's elevation), standing as 40 SIDE
# draws it; links (length from the pins, width, depth)
TAIL = dict(coxa=(0.3, 0.86, 0.8, 0.16), pins=[(0.0, -2.35, 2.6), (0.0, -3.25, 3.58), (0.0, -3.02, 4.62), (0.0, -2.06, 4.86)],
            links=[(None, 0.98, 0.92), (None, 0.9, 0.86), (None, 0.82, 0.78)], end=("wrist", "Elev", dict(ring_r=0.24, drop=0.42, width=0.56, pin_r=0.16)))
# each joint's range about the standing pose (degrees, positive pitches the next segment forward over the hull)
TAIL_LIMITS = {"yaw": (-40.0, 40.0), "j0": (-35.0, 32.0), "j1": (-45.0, 35.0), "j2": (-40.0, 40.0), "elev": (-30.0, 40.0)}
# the tail sheet's three poses, angles about standing
TAIL_POSES = {"stowed": {"yaw": 0.0, "j0": 30.0, "j1": 30.0, "j2": 22.0, "elev": -12.0},
              "raised": {"yaw": 0.0, "j0": 0.0, "j1": 0.0, "j2": 0.0, "elev": 0.0},
              "aimed": {"yaw": 28.0, "j0": -12.0, "j1": 18.0, "j2": 22.0, "elev": 24.0}}

ARMS = dict(socket="arm_%s", coxa=(0.22, 0.34, 0.34, 0.07), upper=(0.62, 0.32, 0.32), aim=(0.0, 0.55, -0.83))
LASERS = [(-0.98, 3.0, 1.86), (0.98, 3.0, 1.86)]
COCKPIT = (0.0, 2.75, 2.2)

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
