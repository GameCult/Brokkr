"""WYVERN's numbers (sheet 35), third pass: the torso, the head and the legs as HARD plates, each authored by its faces
(the method of bastion_form, paladin_form and raptor_form; mech-lessons-2026-12-03). Plain Python.

The second pass built the torso as a lofted mass under flat appliques and the legs as loose hull chunks: at figure
scale the torso read slimmer and far emptier than the concept, the head as a small box, the legs as slabs. The hero
draws every one of these as flat, chamfered, stepped plate over dark structure, so every plate here is hard (KINDS);
the one soft form is the canopy's glass, which the COCKPIT & SENSOR CANOPY inset draws as a blown dome.

Torso and head: torso coordinates (wyvern_body): the origin on the waist ring's top, x to the mech's right, y forward,
z up the torso's own axis. Legs: a link's own coordinates, the origin at its middle, z up the link (the upper joint
at +L/2), y its front, x outboard. Plates are written for the right side.

Where the numbers come from. Widths and heights are read off the hero view through its solved camera
(work/proj.py projects a torso point to the sheet's pixels): the second pass's chest projected 85 px wide where the
hero draws about 105, its waist 49 where the hero draws 65, its head 42 wide and 82 tall above the lapels' heads
where the hero draws 32 and 57. So the hull here is 2.1 m across the chest (1.76), 1.2 m at the waist (1.0), and
the head 0.66 m wide and 1.2 m tall. Read by hand to about 3 px (0.07 m). Depth (y) is seen in no view squarely:
it is my own choice of plane, proud of the core by 0.05 to 0.15 m, not a fit.

A plate is one of
  slab(at, n, outline, thick, ...)   an outline [(a, b)] drawn on the plane through `at` facing `n` (b up the plane,
                                     a toward `right`), `thick` deep, its rim chamfered (massing.slab_points)
  house(sections, ...)               chamfered sections down a limb [(z, width, y0, y1, chamfer)] (massing.section_points)
  pts(points, ...)                   corners given outright; mirror: one solid across the centre line
and carries "mat", "bevel", "clad" (the detail pass panels its outer face; "split": the area over which a face is
cut in two panels at uneven lifts) and "fit": what stands on a slab's face, in the outline's own metres:
  ("bolts", inset, spacing)  ("slot", x, y, w, h)  ("vents", x, y, w, h, count)  ("port", x, y, r)
  ("handle", x, y, length)   ("eye", x, y)         ("step", outline, x, y, lift)
A table row is (name, plate) or (name, plate, "both"): built once a side, mirrored across x."""
P, P2, DARK, CORE = "khaki", "olive_light", "olive", "gunmetal"
ALT = {P: P2, P2: P2, DARK: P}         # the paint a plate's detail panels take: the hero's raised panels are paler than the plate under them
KINDS = {"Canopy.glass": "soft"}       # every other plate is hard; wings' sections are the second pass's free cages, kept (brief)


def slab(at, n, outline, thick, mat=P, right=(1, 0, 0), up=(0, 0, 1), taper=0.04, back=0.96, clad=True, split=0.7, fit=(), bevel=0.02):
    return {"kind": "slab", "at": at, "n": n, "outline": outline, "thick": thick, "mat": mat, "right": right, "up": up, "taper": taper, "back": back, "clad": clad, "split": split, "fit": tuple(fit), "bevel": bevel}


def house(sections, mat=CORE, clad=False, split=1.2, bevel=0.03):
    return {"kind": "house", "sections": sections, "mat": mat, "clad": clad, "split": split, "fit": (), "bevel": bevel}


def pts(points, mat=P, mirror=False, clad=False, split=1.2, bevel=0.02):
    return {"kind": "pts", "points": points, "mirror": mirror, "mat": mat, "clad": clad, "split": split, "fit": (), "bevel": bevel}


# --- the torso: a tall narrow hull ---------------------------------------------------------------------------------------
# The dark core the plates stand on, waist to collar: three hard solids. (z, width, back y, front y, chamfer.)
BELLY = [(-0.15, 1.2, -0.6, 0.5, 0.2), (1.0, 1.6, -0.85, 0.66, 0.25)]
CHEST = [(1.0, 1.6, -0.85, 0.66, 0.25), (1.6, 2.0, -1.0, 0.72, 0.34), (2.4, 2.1, -1.05, 0.5, 0.36), (3.05, 1.9, -1.05, 0.2, 0.34)]
NECK = [(3.05, 1.3, -0.9, 0.3, 0.2), (3.4, 1.0, -0.75, 0.25, 0.2)]
FRONT, SIDE, BACK = (1, 0, 0), (0, 1, 0), (1, 0, 0)        # `right` for a plate that faces forward, outboard, aft


def lapel_plates(sheet, thick=0.17):
    """The two tall pale plates either side of the breast (hero view), hard: each half of the second pass's lapel
    cage as it came back from its trace-fit (wyvern_fit.json, `lapels`: six vertices, an upper and a lower quad)
    becomes a slab `thick` deep on those four corners, flattened to their own plane. Returns [(name, plate, "both")]
    and the furthest a fitted corner was moved to flatten its quad."""
    import numpy as np
    V = np.array(sheet["verts"], float)
    rows, worst = [], 0.0
    for name, quad in (("LapelUp", (0, 1, 3, 2)), ("LapelLow", (2, 3, 5, 4))):
        q = V[list(quad)]
        c = q.mean(0)
        n = np.linalg.svd(q - c)[2][2]
        if n[1] < 0:
            n = -n
        off = (q - c) @ n
        worst = max(worst, float(abs(off).max()))
        flat = q - np.outer(off, n)
        back = flat - n * thick
        inner = c + 0.97 * (flat - c)
        rows.append((name, {"kind": "pts", "points": [tuple(p) for p in inner] + [tuple(p - n * 0.04) for p in flat] + [tuple(p) for p in back], "mirror": False, "mat": P2, "clad": True, "split": 99.0, "fit": (), "bevel": 0.02,
                            "face_n": tuple(n)}, "both"))
    return rows, worst


TORSO = [
    ("CoreBelly", house(BELLY)), ("CoreChest", house(CHEST)), ("CoreNeck", house(NECK)),
    # front: the sternum between the lapels, a gorget under the chin, a brow over the projector, a cheek each side of it
    ("Sternum", slab((0, 0.8, 2.2), (0, 1, 0.35), [(-0.4, 0.34), (0.4, 0.34), (0.37, -0.2), (0.18, -0.36), (-0.18, -0.36), (-0.37, -0.2)], 0.22, P2, FRONT, split=0.25, fit=[("slot", 0, 0.2, 0.3, 0.07), ("bolts", 0.05, 0.2)])),
    ("Gorget", slab((0, 0.5, 2.85), (0, 1, 0.55), [(-0.42, 0.22), (0.42, 0.22), (0.44, -0.2), (-0.44, -0.2)], 0.16, P, FRONT, fit=[("vents", 0, 0, 0.5, 0.03, 3)])),
    ("Brow", slab((0, 1.08, 2.02), (0, 1, 0.25), [(-0.34, 0.1), (0.34, 0.1), (0.44, -0.1), (-0.44, -0.1)], 0.22, P2, FRONT, clad=False, fit=[("bolts", 0.05, 0.22)])),
    ("Cheek", slab((0.8, 0.68, 1.52), (0.5, 0.86, 0), [(-0.16, 0.44), (0.2, 0.38), (0.24, -0.32), (-0.12, -0.48)], 0.16, P, FRONT, split=9, fit=[("vents", 0.04, 0.0, 0.2, 0.03, 6)]), "both"),
    ("Jowl", slab((0.5, 0.76, 0.98), (0.3, 0.9, -0.3), [(-0.2, 0.16), (0.24, 0.2), (0.2, -0.16), (-0.14, -0.2)], 0.14, DARK, FRONT, clad=False, fit=[("port", 0.02, 0, 0.09)]), "both"),
    # sides: one long dark flank plate with a raised step, a rib plate under it, the belly's side and the waist's
    ("Flank", slab((1.1, -0.1, 2.15), (1, 0, 0.04), [(-0.8, 0.7), (0.35, 0.72), (0.62, 0.2), (0.55, -0.7), (-0.75, -0.62)], 0.16, DARK, SIDE, split=0.6, fit=[("vents", -0.34, 0.3, 0.46, 0.035, 5), ("handle", 0.12, -0.42, 0.3)]), "both"),
    ("Rib", slab((0.92, 0.1, 1.22), (1, 0.1, -0.25), [(-0.6, 0.2), (0.5, 0.24), (0.42, -0.2), (-0.5, -0.22)], 0.12, P, SIDE, split=9, fit=[("bolts", 0.05, 0.24)]), "both"),
    ("BellySide", slab((0.68, 0.56, 0.5), (0.75, 0.66, 0), [(-0.2, 0.4), (0.22, 0.36), (0.2, -0.42), (-0.16, -0.46)], 0.14, DARK, FRONT, split=9), "both"),
    ("Waist", slab((0.8, -0.05, 0.42), (1, 0, 0), [(-0.4, 0.42), (0.3, 0.46), (0.34, -0.4), (-0.36, -0.44)], 0.12, P, SIDE, split=9, fit=[("port", 0, 0, 0.13)]), "both"),
    # the belly's keel: two stepped plates down to the pelvis's tasset
    ("KeelUp", slab((0, 0.72, 0.78), (0, 1, -0.2), [(-0.3, 0.26), (0.3, 0.26), (0.36, -0.02), (0.2, -0.3), (-0.2, -0.3), (-0.36, -0.02)], 0.18, P, FRONT, split=9, fit=[("slot", 0, 0.06, 0.26, 0.09)])),
    ("KeelLow", slab((0, 0.62, 0.2), (0, 1, -0.1), [(-0.26, 0.22), (0.26, 0.22), (0.2, -0.24), (-0.2, -0.24)], 0.16, P2, FRONT, clad=False, fit=[("bolts", 0.05, 0.2)])),
    # back: a spine plate, a blade each side with cooling slots, a lumbar plate
    ("Spine", slab((0, -1.13, 1.95), (0, -1, 0.03), [(-0.26, 1.0), (0.26, 1.0), (0.34, -0.9), (-0.34, -0.9)], 0.2, DARK, BACK, split=0.5)),
    ("Blade", slab((0.68, -1.07, 2.1), (0.25, -0.97, 0), [(-0.26, 0.72), (0.3, 0.6), (0.3, -0.6), (-0.26, -0.8)], 0.14, P, BACK, split=9, fit=[("vents", 0, 0.1, 0.34, 0.035, 6)]), "both"),
    ("Lumbar", slab((0, -0.8, 0.45), (0, -1, -0.1), [(-0.42, 0.36), (0.42, 0.36), (0.36, -0.36), (-0.36, -0.36)], 0.14, P, BACK, split=0.3)),
    # the shoulders' deck, and the slatted vent pod at each lapel's head (hero view)
    ("Deck", slab((0.72, -0.28, 3.12), (0.3, 0.1, 1), [(-0.22, 0.44), (0.3, 0.4), (0.34, -0.5), (-0.2, -0.56)], 0.14, P, FRONT, up=(0, 1, 0), split=9, fit=[("eye", 0.05, -0.1)]), "both"),
    ("Pod", pts([(0.5, 0.48, 3.02), (0.97, 0.28, 3.02), (0.5, 0.76, 3.08), (0.97, 0.56, 3.08), (0.52, 0.34, 3.52), (0.95, 0.18, 3.52), (0.52, 0.68, 3.46), (0.95, 0.5, 3.46)], P), "both"),
    ("PodFace", slab((0.735, 0.66, 3.27), (0.38, 0.9, 0.15), [(-0.19, 0.16), (0.19, 0.16), (0.19, -0.16), (-0.19, -0.16)], 0.08, P2, FRONT, clad=False, taper=0.02, fit=[("vents", 0, 0, 0.26, 0.03, 4)]), "both"),
]

# --- the head: tall and narrow, the canopy over a recessed cockpit -----------------------------------------------------
# COCKPIT & SENSOR CANOPY inset for the parts; the hero and front views for the shape: a narrow skull 0.66 m wide,
# a long amber dome from the crown down the head's front to a sill (the hero looks up at it: the glass is the
# head's face), a cheek plate each side standing above the glass's rim so the cockpit sits in a well, a jaw under
# the sill with the sensor's barrel in it, a crown plate behind.
CANOPY = {"mirror": True, "verts": [[0, -0.28, 4.36], [0, 0.42, 4.3], [0, 0.84, 3.52], [0.21, -0.32, 4.1], [0.29, 0.34, 3.98], [0.28, 0.7, 3.46]], "faces": [[0, 3, 4, 1], [1, 4, 5, 2]], "creases": [], "poles": [], "rim": 0}
HEAD = [
    ("Skull", house([(3.2, 0.56, -0.5, 0.4, 0.12), (3.6, 0.62, -0.55, 0.62, 0.14), (4.0, 0.54, -0.5, 0.45, 0.14), (4.26, 0.34, -0.42, -0.05, 0.1)])),
    ("Cheek", slab((0.34, 0.0, 3.74), (1, 0, 0.1), [(-0.5, 0.36), (0.2, 0.32), (0.6, -0.04), (0.52, -0.46), (-0.46, -0.44)], 0.1, P, SIDE, split=9, fit=[("port", -0.16, -0.08, 0.075)]), "both"),
    ("Jaw", pts([(0.26, 0.4, 3.42), (0.22, 0.72, 3.4), (0.16, 0.74, 3.16), (0.18, 0.56, 3.04), (0.26, 0.36, 3.06)], P2, mirror=True)),
    ("Sill", pts([(0.3, 0.5, 3.42), (0.29, 0.8, 3.42), (0.3, 0.5, 3.5), (0.28, 0.88, 3.48), (0.26, 0.88, 3.42)], P, mirror=True)),
    ("Crown", slab((0, -0.52, 3.85), (0, -1, 0.4), [(-0.24, 0.36), (0.24, 0.36), (0.3, -0.4), (-0.3, -0.4)], 0.1, P, BACK, split=9)),
    ("Collar", pts([(0.4, 0.14, 3.1), (0.74, 0.1, 3.1), (0.42, 0.12, 3.46), (0.66, 0.08, 3.42), (0.4, -0.52, 3.1), (0.74, -0.52, 3.1), (0.44, -0.48, 3.52), (0.64, -0.48, 3.48)], P), "both"),
]


# Pelvis coordinates (the kit's hip beam: the origin between the hips). Front view: a skirt plate each side over the
# hip's slew ring, which the second pass left showing as a bare drum across the hips.
PELVIS = [
    ("Skirt", slab((0.68, 0.62, -0.05), (0.25, 1, 0.15), [(-0.3, 0.34), (0.34, 0.3), (0.4, -0.36), (-0.24, -0.42)], 0.12, P, FRONT, split=9, fit=[("bolts", 0.05, 0.22)]), "both"),
    ("Haunch", slab((0.5, -0.56, 0.0), (0.3, -1, 0.1), [(-0.3, 0.3), (0.3, 0.34), (0.26, -0.34), (-0.3, -0.3)], 0.12, DARK, BACK, split=9), "both"),
]


# --- the legs: three links, digitigrade ---------------------------------------------------------------------------------
# Hero view, both legs, for the plates; LEG PROPULSION UNIT, ANKLE MECHANISM insets for the parts (an inset gives
# detail, not orientation). Design prompt: jump units in the calves, reinforced ankle bearings.
def thigh(L):
    h = 0.5 * L
    return [
        ("Core", house([(h - 0.05, 0.84, -0.5, 0.45, 0.16), (0.0, 0.94, -0.56, 0.6, 0.18), (-h + 0.25, 0.8, -0.46, 0.46, 0.16)])),
        ("Cuisse", slab((0, 0.69, 0.12), (0, 1, 0.06), [(-0.3, 0.82), (0.3, 0.82), (0.4, 0.5), (0.38, -0.55), (0.2, -0.8), (-0.2, -0.8), (-0.38, -0.55), (-0.4, 0.5)], 0.18, P2, FRONT, split=0.5,
                        fit=[("slot", 0, 0.34, 0.4, 0.2), ("bolts", 0.05, 0.25)])),
        ("Side", slab((0.53, 0.02, 0.1), (1, 0, 0), [(-0.5, 0.8), (0.42, 0.84), (0.56, 0.2), (0.46, -0.72), (-0.4, -0.78), (-0.56, -0.1)], 0.14, P, SIDE, split=0.6, fit=[("vents", -0.1, 0.38, 0.4, 0.035, 5), ("handle", 0.1, -0.4, 0.3)])),
        ("SideStep", slab((0.62, -0.02, -0.28), (1, 0, 0), [(-0.3, 0.3), (0.3, 0.34), (0.34, -0.3), (-0.26, -0.36)], 0.1, DARK, SIDE, clad=False, fit=[("port", 0, 0, 0.13), ("bolts", 0.05, 0.2)])),
        ("Inner", slab((-0.5, 0.0, 0.05), (-1, 0, 0), [(-0.42, 0.7), (0.4, 0.74), (0.46, -0.66), (-0.4, -0.7)], 0.12, DARK, SIDE, split=0.5)),
        ("Cop", pts([(0.36, 0.48, -h + 0.6), (0.24, 0.94, -h + 0.2), (0.32, 0.56, -h - 0.3), (0.18, 0.88, -h - 0.2), (0.38, 0.28, -h + 0.5), (0.34, 0.28, -h - 0.26)], P, mirror=True)),
        ("Ham", pts([(0.34, -0.4, h - 0.4), (0.38, -0.7, 0.3), (0.3, -0.58, -h + 0.6), (0.34, -0.34, -h + 0.6), (0.34, -0.34, h - 0.4)], CORE, mirror=True)),
    ]


def shin(L):
    h = 0.5 * L
    return [
        ("Core", house([(h - 0.1, 0.62, -0.36, 0.34, 0.12), (0.0, 0.68, -0.4, 0.42, 0.14), (-h + 0.2, 0.56, -0.3, 0.34, 0.12)])),
        ("Greave", slab((0, 0.5, 0.0), (0, 1, 0.04), [(-0.24, 0.9), (0.24, 0.9), (0.33, 0.3), (0.26, -0.82), (-0.26, -0.82), (-0.33, 0.3)], 0.14, P, FRONT, split=0.4, fit=[("bolts", 0.05, 0.25)])),
        ("GreaveStep", slab((0, 0.56, 0.42), (0, 1, 0.04), [(-0.16, 0.32), (0.16, 0.32), (0.2, -0.3), (-0.2, -0.3)], 0.08, P2, FRONT, clad=False, fit=[("slot", 0, 0.05, 0.2, 0.1)])),
        ("Side", slab((0.38, 0.0, 0.05), (1, 0, 0), [(-0.3, 0.8), (0.3, 0.84), (0.36, -0.7), (-0.28, -0.74)], 0.1, DARK, SIDE, split=0.5, fit=[("handle", 0.0, 0.3, 0.26)])),
        ("Inner", slab((-0.38, 0.0, 0.05), (-1, 0, 0), [(-0.3, 0.8), (0.3, 0.84), (0.36, -0.7), (-0.28, -0.74)], 0.1, DARK, SIDE, split=0.5)),
        # the calf's jump unit: an angular cowl behind the shin, the bell firing down out of it (wyvern_body.shin adds the bell, the intake and the fuel line)
        ("Cowl", house([(h - 0.3, 0.62, -0.8, -0.32, 0.12), (0.5, 0.92, -1.14, -0.32, 0.16), (-0.25, 0.86, -1.08, -0.32, 0.14)], P, clad=True, split=0.5)),
    ]


def cannon(L):
    h = 0.5 * L
    return [
        ("Core", house([(h - 0.05, 0.46, -0.28, 0.26, 0.1), (-h + 0.1, 0.42, -0.26, 0.24, 0.1)])),
        ("Guard", slab((0, 0.37, 0.02), (0, 1, 0), [(-0.18, 0.5), (0.18, 0.5), (0.23, -0.48), (-0.23, -0.48)], 0.12, P2, FRONT, split=0.25, fit=[("bolts", 0.04, 0.2)])),
        ("Side", slab((0.28, 0.0, 0.0), (1, 0, 0), [(-0.22, 0.46), (0.2, 0.5), (0.22, -0.44), (-0.2, -0.48)], 0.08, P, SIDE, split=9)),
        ("Inner", slab((-0.28, 0.0, 0.0), (-1, 0, 0), [(-0.22, 0.46), (0.2, 0.5), (0.22, -0.44), (-0.2, -0.48)], 0.08, P, SIDE, split=9)),
        # the reinforced ankle bearing's guard: a keel of armour standing before the bearing, the ringed races showing either side of it (ANKLE MECHANISM inset)
        ("AnkleGuard", pts([(0.3, 0.42, -h + 0.4), (0.3, 0.7, -h + 0.05), (0.3, 0.56, -h - 0.38), (0.2, 0.5, -h + 0.44), (0.2, 0.8, -h + 0.05), (0.2, 0.64, -h - 0.44)], P, mirror=True)),
    ]
