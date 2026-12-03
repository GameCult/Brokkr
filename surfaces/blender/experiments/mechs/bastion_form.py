"""BASTION's numbers (sheet 36): the hull's cage, the wells, the plates' cuts, the kept cameras. Plain Python.

The hull is one closed free cage, authored on the mech's right (x >= 0) and mirrored: five rings of seven points
from the nose (on the seam) round the flank to the tail (on the seam), closed over the deck and under the belly by a
centre line each. The points are where the SURFACE passes: massing.cage_through moves the cage until its subdivided
surface goes through them. World metres: x right, y forward, z up, the origin on the ground under the turret ring.

  A  the rim: the carapace's overhanging edge, the plan view's outline
  B  the shoulder: where the flank band breaks into the dome
  C  the deck's rim round the turret ring
  D  under the overhang, where the belly's box meets the carapace
  E  the belly's lower edge
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
N = 7
RINGS = {
    "A": [(0.0, 6.25, 5.55), (2.3, 5.95, 5.35), (4.4, 4.9, 5.1), (5.05, 2.6, 5.05), (5.05, -2.6, 5.5), (3.9, -4.9, 5.9), (0.0, -5.85, 5.95)],
    "B": [(0.0, 5.35, 6.3), (1.9, 5.05, 6.35), (3.6, 4.0, 6.5), (4.1, 2.2, 6.8), (4.1, -2.4, 6.95), (3.1, -4.2, 7.0), (0.0, -5.0, 7.0)],
    "C": [(0.0, 2.9, 7.55), (1.3, 2.7, 7.6), (2.35, 1.8, 7.7), (2.6, 0.6, 7.75), (2.6, -1.6, 7.75), (1.9, -2.9, 7.7), (0.0, -3.3, 7.65)],
    "D": [(0.0, 5.70, 4.95), (1.7, 5.50, 4.9), (2.45, 4.6, 4.75), (2.45, 2.4, 4.7), (2.45, -2.6, 5.0), (2.0, -4.8, 5.3), (0.0, -5.6, 5.4)],
    "E": [(0.0, 5.45, 3.9), (1.5, 5.25, 3.8), (2.15, 4.3, 3.3), (2.2, 2.2, 3.05), (2.2, -2.6, 3.2), (1.8, -4.6, 3.9), (0.0, -5.3, 4.2)],
}
DECK = [(0.0, 2.0, 7.82), (0.0, 1.2, 7.85), (0.0, 0.0, 7.86), (0.0, -1.3, 7.85), (0.0, -2.4, 7.8)]         # the deck's centre line, under the turret ring
BELLY = [(0.0, 4.4, 3.5), (0.0, 3.0, 3.05), (0.0, 0.0, 3.0), (0.0, -2.6, 3.1), (0.0, -4.3, 3.8)]
# creases: (ring, from point, to point, weight) along a ring; (ring, ring, point, weight) a column between two rings
RING_CREASES = [("A", 0, 6, 1.0), ("B", 1, 6, 0.85), ("E", 1, 5, 0.6)]
COLUMN_CREASES = [("A", "B", 2, 0.6), ("A", "B", 5, 0.6), ("A", "D", 2, 0.5), ("B", "C", 2, 0.6), ("B", "C", 5, 0.6), ("B", "C", 3, 0.4), ("B", "C", 4, 0.4)]
RING = (0.0, 0.0, 7.86)       # the turret ring's centre on the deck
RING_R = 1.95


def hull_sheet(rings=None):
    """The hull's cage as a free-cage sheet (brokkr_kitbash.shell's form): verts, faces, creases, mirror. Faces are
    wound by massing.cage_sheet, which also declares the poles."""
    R = rings or RINGS
    order = ["C", "B", "A", "D", "E"]
    index = {(r, j): k * N + j for k, r in enumerate(order) for j in range(N)}
    verts = [list(p) for r in order for p in R[r]]
    deck0 = len(verts)
    verts += [list(p) for p in DECK]
    belly0 = len(verts)
    verts += [list(p) for p in BELLY]
    faces = []
    for a, b in zip(order, order[1:]):
        for j in range(N - 1):
            faces.append([index[a, j], index[a, j + 1], index[b, j + 1], index[b, j]])
    for ring, c0 in (("C", deck0), ("E", belly0)):
        faces.append([index[ring, 0], index[ring, 1], c0])
        for j in range(1, N - 2):
            faces.append([index[ring, j], index[ring, j + 1], c0 + j, c0 + j - 1])
        faces.append([index[ring, N - 2], index[ring, N - 1], c0 + N - 3])
    creases = []
    for ring, a, b, w in RING_CREASES:
        creases += [[index[ring, j], index[ring, j + 1], w] for j in range(a, b)]
    for ra, rb, j, w in COLUMN_CREASES:
        creases.append([index[ra, j], index[rb, j], w])
    return {"verts": verts, "faces": faces, "creases": creases, "mirror": True}


def cameras():
    return json.loads((HERE / "bastion_cameras.json").read_text(encoding="utf-8"))
