"""SPECTRE's sculpted plates as free cages (docs/kitbash.md, "A free cage"): the fewest vertices that hold each form,
creases only where the form breaks; and, third pass, the plates the concept draws hard-faceted as faceted() cages
(KINDS says which plate is which kind and why). Plain Python: the documents brokkr_kitbash.shell takes, the blocking (by eye,
from spectre_skel's numbers) and, over it, the vertices brokkr_reference.fit_shell moved (spectre_fits.json, written
by spectre_fit.py and read here: the fit is persisted, never run again by the build).

Ruling aetheria-release:ruling:minimal-cages-learned-from-operator.

  faceted(spec)          a cage made hard: every edge creased, every vertex a corner
  KINDS                  plate -> (hard | soft, why): decided before building
  sheet(spec)            a cage spec {verts, faces, creases, corners, mirror, rim} as a shell document: faces wound
                         outward from spec["inside"], poles counted on the cage as built and declared
  counts(spec)           {"authored", "verts", "faces", "edges", "creased", "share", "rim", "poles"}: the report's
                         numbers (share: creased inner edges over all edges; rim edges are counted apart)
  CAGES                  name -> function() -> spec, blocking with the fit laid over it
  runs(name)             the named vertex runs of a cage that spectre_skel.TRACES traces

Hull plates are in the hull's frame (x right, y forward, z up; mirrored about x = 0). Leg plates are in their kit
link's frame for the LEFT leg (x outboard, y the link's front, z down the link from its upper pin); the right leg
builds them through a mirrored to_host. Pods are in the hull's frame for the RIGHT side.
"""
import json
from pathlib import Path

import spectre_skel as SS

FITS = Path(__file__).resolve().parent / "spectre_fits.json"
RUNS = {}


def _fits():
    return json.loads(FITS.read_text(encoding="utf-8")) if FITS.exists() else {}


def _sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _outward(verts, faces, inside):
    """Each face wound so its normal looks away from `inside` (a point, or a function of the face's centre)."""
    out = []
    for f in faces:
        p = [verts[i] for i in f]
        c = [sum(q[k] for q in p) / len(p) for k in range(3)]
        n = [0.0, 0.0, 0.0]
        for i in range(len(p)):                    # Newell's normal: a face of a cage is not flat
            a, b = p[i], p[(i + 1) % len(p)]
            n = [n[0] + (a[1] - b[1]) * (a[2] + b[2]), n[1] + (a[2] - b[2]) * (a[0] + b[0]), n[2] + (a[0] - b[0]) * (a[1] + b[1])]
        o = inside(c) if callable(inside) else inside
        out.append(list(f) if sum(n[k] * (c[k] - o[k]) for k in range(3)) > 0 else list(reversed(f)))
    return out


def built(spec):
    """(vertex count, faces) of the cage as brokkr_kitbash builds it: a mirrored cage shares its seam vertices."""
    verts, faces = spec["verts"], spec["faces"]
    if not spec.get("mirror"):
        return len(verts), [list(f) for f in faces]
    idx, n = {}, len(verts)
    for i, v in enumerate(verts):
        if abs(v[0]) < 1e-9:
            idx[i] = i
        else:
            idx[i] = n
            n += 1
    return n, [list(f) for f in faces] + [[idx[i] for i in reversed(f)] for f in faces]


def _edges(n, faces):
    edges = {}
    for f in faces:
        for i in range(len(f)):
            e = tuple(sorted((f[i], f[(i + 1) % len(f)])))
            edges[e] = edges.get(e, 0) + 1
    val, bnd = [0] * n, [False] * n
    for (a, b), c in edges.items():
        val[a] += 1
        val[b] += 1
        if c == 1:
            bnd[a] = bnd[b] = True
    return edges, val, bnd


def poles(spec):
    """The authored vertices whose valence on the built cage is irregular: not 4 inside, not 2 or 3 on the boundary."""
    n, faces = built(spec)
    _, val, bnd = _edges(n, faces)
    return [i for i in range(len(spec["verts"])) if (val[i] not in (2, 3) if bnd[i] else val[i] != 4)]


def counts(spec):
    n, faces = built(spec)
    edges, val, bnd = _edges(n, faces)
    pl = [i for i in range(n) if (val[i] not in (2, 3) if bnd[i] else val[i] != 4)]
    twice = 2 if spec.get("mirror") else 1
    on_seam = sum(1 for a, b, _ in spec["creases"] if abs(spec["verts"][a][0]) < 1e-9 and abs(spec["verts"][b][0]) < 1e-9) if spec.get("mirror") else 0
    creased = twice * len(spec["creases"]) - on_seam
    rim = sum(1 for c in edges.values() if c == 1)
    return {"authored": len(spec["verts"]), "verts": n, "faces": len(faces), "triangles": sum(1 for f in faces if len(f) == 3), "edges": len(edges), "creased": creased,
            "share": round(creased / len(edges), 3), "rim": rim, "rim_weight": spec.get("rim", 1), "poles": len(pl), "pole_valences": sorted(val[i] for i in pl)}


def sheet(spec):
    """The shell document of a spec."""
    spec = dict(spec, faces=_outward(spec["verts"], spec["faces"], spec["inside"]))
    doc = {"verts": [[float(c) for c in v] for v in spec["verts"]], "faces": spec["faces"], "creases": [[a, b, w] for a, b, w in spec["creases"]],
           "corners": [[v, w] for v, w in spec.get("corners", ())], "poles": poles(spec), "rim": spec.get("rim", 1)}
    if spec.get("mirror"):
        doc["mirror"] = True
    return doc


def _fitted(name, verts, flip_x=False):
    """The blocking's vertices with the fit's laid over them. A fit made on a mirrored build (the right leg) holds x
    reversed: flip_x turns it back to the cage's own frame."""
    fit = _fits().get(name)
    if fit and fit.get("verts") and len(fit["verts"]) == len(verts) and name not in BLOCKED:
        return [[-v[0] if flip_x else v[0], v[1], v[2]] for v in fit["verts"]]
    return verts


BLOCKED = set()   # spectre_fit.py names the plate it is fitting here: that cage as blocked, so a fit starts from the blocking and not from the last fit


def cage(fn):
    CAGES[fn.__name__] = fn
    return fn


CAGES = {}


def faceted(spec):
    """A cage made HARD: every edge creased 1, every vertex a corner, so the subdivided surface is the cage's own
    flat facets and each edge the concept draws is an edge of the build. For plates the concept draws faceted."""
    n, faces = built(dict(spec, mirror=False))
    edges, _, _ = _edges(n, faces)
    return dict(spec, creases=[(a, b, 1.0) for a, b in sorted(edges)], corners=[(i, 1.0) for i in range(len(spec["verts"]))], rim=1, hard=True)


# Which kind each plate is, decided before building (third pass). HARD: built faceted(), levels 1, every facet edge an
# edge. SOFT: a minimal subdivision cage, creased only where the form breaks.
KINDS = {
    "roof": ("hard", "the hero's roof is flat lit facets meeting on a ridge; its edge over the visor is a straight sharp lip"),
    "cheek": ("hard", "one flat slab, proud of the jaw, its thick front edge chamfered and bolted (hero, COCKPIT inset)"),
    "jaw": ("hard", "a wedge under the slit: a flat upper face to a sharp chine, a flat underside"),
    "flank": ("hard", "the vent deck beside the roof and the flat side under it; mostly behind the pods"),
    "pod_prow": ("hard", "a boxed six-sided housing drawn in to a faceted prow (side view, hero)"),
    "pod_rack": ("hard", "the same housing behind the rack"),
    "shank": ("hard", "a three-sided box of flat plates round the shank (hero, side view)"),
    "shin": ("hard", "flat cover plates over the short link (LEG ASSEMBLY)"),
    "thigh": ("soft", "the leaf: the side view draws a rounded teardrop, the hero a face curving round the thigh's front"),
    "knee_cap": ("soft", "a rounded stepped cap (LEG ASSEMBLY)"),
    "hock_shield": ("soft", "a shallow cone about the pin's boss (LEG ASSEMBLY)"),
}


# --- the hull (hard) ----------------------------------------------------------------------------------------------------------

def _h(*names):
    return [list(SS.H[n]) for n in names]


@cage
def roof():
    """Sheet 31, hero and side views: the roof, one HARD plate from the tail to the beak, two flat halves on a ridge.
    The ridge has a knee (R1) over the visor's rear end, forward of which the brow facet (T, R1, A) falls steeply to
    the tip. Its edge T to A is the lip over the slit: the brow, the character line. 11 vertices authored, all
    lifted off the hero (spectre_skel.HULLPTS)."""
    verts = _h("T", "R1", "R2", "R3", "R4", "R5", "A", "B", "C", "D", "E")
    faces = [[0, 6, 1], [1, 6, 7, 2], [2, 7, 8, 3], [3, 8, 9, 4], [4, 9, 10, 5]]
    RUNS["roof"] = {"ridge": [2, 1, 0], "brow": [8, 7, 6, 0]}
    return faceted({"verts": verts, "faces": faces, "creases": [], "mirror": True, "inside": lambda c: (0.0, c[1], c[2] - 2.0)})


@cage
def cheek():
    """Sheet 31, hero, side view and COCKPIT / OPTICS: the cheek, one flat HARD slab a side, standing proud of the
    jaw and the flank: its upper edge the shoulder line (A, U, V, W), its lower the chine (N, P, Q), its front edge
    raked forward from the visor's rear end down to the chine. 7 vertices, in one plane; the right side's."""
    verts = _h("A", "U", "V", "N", "P", "Q", "Q2")
    k = 0.05 / (1 + 0.45 ** 2 + 0.4 ** 2) ** 0.5       # proud of the plane along its normal (1, 0.45, 0.4)
    verts = [[v[0] + k, v[1] + 0.45 * k, v[2] + 0.4 * k] for v in verts]
    faces = [[0, 3, 4, 1], [1, 4, 5, 2], [2, 5, 6]]
    RUNS["cheek"] = {"shoulder": [2, 1, 0], "chine": [5, 4, 3], "front": [0, 3]}
    return faceted({"verts": verts, "faces": faces, "creases": [], "inside": lambda c: (0.0, c[1], c[2])})


@cage
def jaw():
    """Sheet 31, hero and COCKPIT / OPTICS: the jaw, one HARD mirrored plate under the slit: a flat upper face from
    the sill (F, S) down to the chine, pointed at J ahead of the brow's tip; a flat underside to the chin K; and
    aft of N the tuck under the cheek's chine to the belly. 10 vertices."""
    F, S, J, K = _h("F", "S", "J", "K")
    N, P, Q, Q2 = _h("N", "P", "Q", "Q2")
    inb = lambda p, d, dz: [p[0] - d, p[1], p[2] + dz]  # noqa: E731
    verts = [F, S, J, inb(N, 0.03, 0.0), K, inb(N, 0.16, -0.24), inb(P, 0.04, 0.0), inb(P, 0.2, -0.22), inb(Q, 0.04, 0.0), inb(Q, 0.22, -0.24), inb(Q2, 0.1, 0.0), inb(Q2, 0.4, -0.2),
             [0.74, 2.3, 6.4]]
    faces = [[0, 2, 3], [0, 3, 1], [2, 4, 5, 3], [3, 5, 7, 6], [6, 7, 9, 8], [8, 9, 11, 10], [1, 3, 6, 12]]
    RUNS["jaw"] = {"sill": [0, 1], "chine": [3, 2]}
    return faceted({"verts": verts, "faces": faces, "creases": [], "mirror": True, "inside": lambda c: (0.0, c[1] - 0.5, 6.25)})


@cage
def flank():
    """Sheet 31, hero, side and rear views: the hull's sides aft of the visor, one HARD mirrored plate: the vent deck
    (the hero's row of vents: a shelf a step under the roof's edge, widening aft from nothing at A), the flat side
    under the shoulder line and the tuck to the belly. Under the cheek's slab it stands 0.05 m inside it. 19
    vertices; aft of the beak the pods and guns stand over it (spectre_skel.AFT)."""
    A, B, C, D, E, U = _h("A", "B", "C", "D", "E", "U")
    step = lambda p: [p[0] + 0.02, p[1], p[2] - 0.06]  # noqa: E731
    rows = [[step(B), U, [1.2, 1.8, 6.05], [0.85, 1.8, 5.78]]]
    for y, deck, chine, belly in SS.AFT:
        edge = {1.0: C, -0.8: D, -1.9: E}[y]
        rows.append([step(edge), [deck[0], y, deck[1]], [chine[0], y, chine[1]], [belly[0], y, belly[1]]])
    verts = [p for r in rows for p in r] + [[A[0] - 0.02, A[1], A[2] - 0.03], [0.9, 2.6, 6.0], [0.6, 2.6, 5.74]]
    faces = [[4 * k + i, 4 * (k + 1) + i, 4 * (k + 1) + i + 1, 4 * k + i + 1] for k in range(3) for i in range(3)]
    faces += [[16, 0, 1], [16, 1, 2, 17], [17, 2, 3, 18]]
    RUNS["flank"] = {"shoulder": [5, 1, 16]}
    return faceted({"verts": verts, "faces": faces, "creases": [], "mirror": True, "inside": lambda c: (0.0, c[1], 6.5)})


def _edge(line, y, dx=0.0, dz=0.0):
    """The point of a polyline of [x, y, z] (y rising) at y, moved by dx and dz; past its ends, the end."""
    for a, b in zip(line, line[1:]):
        if a[1] <= y <= b[1] + 1e-6:
            t = (y - a[1]) / max(b[1] - a[1], 1e-9)
            return [a[0] + (b[0] - a[0]) * t + dx, y, a[2] + (b[2] - a[2]) * t + dz]
    end = line[0] if y < line[0][1] else line[-1]
    return [end[0] + dx, y, end[2] + dz]


# --- the pods ----------------------------------------------------------------------------------------------------------------

HEX = [(-0.68, 0.0), (0.37, 0.0), (0.8, -0.5), (0.8, -1.05), (0.45, -1.3), (-0.62, -1.15)]   # top-in, top-out, out-up, out-low, hood's corner, bottom-in: (x from the centre, z from the top)


HEX_REAR = [(-0.68, 0.0), (0.37, 0.0), (0.8, -0.75), (0.8, -1.45), (0.5, -1.95), (-0.62, -1.3)]   # the rear face: the hood hangs deeper behind (the rear view), and rises forward to the side view's plate


def _pod(prow):
    pod = SS.LAYOUT["pod"]

    def ring(y, top, k=1.0, about=(0.0, 0.0), hexagon=HEX):
        return [[pod["x"] + about[0] + (x - about[0]) * k, y, top + about[1] + (z - about[1]) * k] for x, z in hexagon]
    top = pod["top"]
    rings = [ring(pod["y0"], top, hexagon=HEX_REAR), ring(0.5 * (pod["y0"] + pod["y1"]) + 0.1, top - 0.4 * pod["fall"])]
    if prow:
        rings += [ring(pod["y1"], top - pod["fall"], 0.9), ring(pod["tip"], top - pod["fall"], 0.42, (0.12, -0.6))]
    else:
        rings += [ring(0.3, top - 0.55 * pod["fall"], 0.96)]
    verts = [p for r in rings for p in r]
    n = len(rings)
    faces = [[6 * i + j, 6 * i + (j + 1) % 6, 6 * (i + 1) + (j + 1) % 6, 6 * (i + 1) + j] for i in range(n - 1) for j in range(6)]
    faces += [[0, 1, 2, 3], [0, 3, 4, 5]]
    if prow:
        e = 6 * (n - 1)
        faces += [[e, e + 1, e + 2, e + 3], [e, e + 3, e + 4, e + 5]]
    creases = [(6 * i + j, 6 * (i + 1) + j, 1.0) for i in range(n - 1) for j in range(6)]
    creases += [(j, (j + 1) % 6, 1.0) for j in range(6)]                      # the rear face's rim: the rear view's outline
    if prow:
        creases += [(6 * (n - 1) + j, 6 * (n - 1) + (j + 1) % 6, 1.0) for j in range(6)] + [(12 + j, 12 + (j + 1) % 6, 1.0) for j in range(6)]
    axis = lambda c: (pod["x"], c[1] + (0.6 if c[1] < pod["y0"] + 0.05 else (-0.6 if prow and c[1] > pod["tip"] - 0.05 else 0.0)), top - 0.6)  # noqa: E731
    return {"verts": verts, "faces": faces, "creases": creases, "rim": 1, "inside": axis}


@cage
def pod_prow():
    """Sheet 31, rear and side views: the shoulder pod without a rack (the mech's right). A six-sided hooded shell
    sized to the REAR view, 1.6 m wide and 1.7 m deep at its hooded outer wall, 3 m long in the side view, drawn in
    to a faceted prow. Its four outer edges are creased (it is a boxed, faceted housing; the two edges against the
    hull are left soft), and the rear face's outer rim. 24 vertices."""
    spec = faceted(_pod(True))         # HARD, third pass: every edge creased (the second left the two edges against the hull soft)
    spec["verts"] = _fitted("pod_prow", spec["verts"])
    RUNS["pod_prow"] = {"rear_top": [1, 2], "rear_wall": [2, 3], "rear_hood": [3, 4], "top": [1, 7, 13], "prow": [13, 19]}
    return spec


@cage
def pod_rack():
    """Sheet 31, hero and RIGHT SHOULDER inset: the pod that carries the rack (the mech's left, as the hero draws
    it): the same hooded shell from the rear to the rack housing's back, open to it. 18 vertices."""
    spec = _pod(False)
    rear = pod_prow()["verts"][:12]                 # the two pods are one shell behind the rack: the fit of one is the other's
    spec["verts"] = [list(v) for v in rear] + spec["verts"][12:]
    return faceted(spec)


# --- the legs (left leg's frame: x outboard) ----------------------------------------------------------------------------------

@cage
def thigh():
    """Sheet 31, hero, side view and LEG ASSEMBLY: the thigh's leaf, ONE shell: a broad plate wrapped over the
    thigh's outer face (the side view's leaf, 1.2 m across) and round its front (the hero's far leg shows that
    face, 1 m across, from the front and inside), rounded over the hip, widest a third of the way down, squared
    off above the knee. One crease, the corner between its outer and front faces, runs its length. 16 vertices."""
    rows = [(-0.85, [(0.42, -0.22), (0.56, 0.02), (0.44, 0.3), (-0.15, 0.4)]),
            (0.05, [(0.5, -0.62), (0.7, -0.02), (0.56, 0.58), (-0.5, 0.72)]),
            (1.15, [(0.48, -0.5), (0.66, 0.0), (0.52, 0.56), (-0.46, 0.68)]),
            (2.0, [(0.42, -0.26), (0.56, 0.06), (0.46, 0.5), (-0.3, 0.6)])]
    verts = _fitted("thigh", [[x, y, z] for z, row in rows for x, y in row], flip_x=True)
    faces = [[4 * i + j, 4 * i + j + 1, 4 * (i + 1) + j + 1, 4 * (i + 1) + j] for i in range(3) for j in range(3)]
    RUNS["thigh"] = {"corner": [2, 6, 10, 14], "front": [15, 11, 7, 3, 2], "rear": [2, 1, 0, 4, 8, 12]}
    return {"verts": verts, "faces": faces, "creases": [(2, 6, 1.0), (6, 10, 1.0), (10, 14, 1.0)], "corners": [(12, 1.0), (15, 1.0)], "rim": 1, "inside": lambda c: (0.0, 0.0, c[2])}


@cage
def shank():
    """Sheet 31, hero and side views: the shank's armour from under the hock to the ankle, HARD: a three-sided box
    of flat plates, 0.86 m across and 0.8 m deep at the hock, drawn in to the ankle, open at the back where the
    beam and the rams run. The second pass's was a 0.7 m shin plate over a bare link, slender and dark from every
    side but the front. 12 vertices."""
    rows = [(0.16, 1.0), (0.95, 0.96), (1.68, 0.78)]
    col = [(0.45, -0.36), (0.42, 0.46), (-0.42, 0.46), (-0.45, -0.36)]
    verts = [[x * k, y * k if y > 0 else y, z] for z, k in rows for x, y in col]
    faces = [[4 * i + j, 4 * i + j + 1, 4 * (i + 1) + j + 1, 4 * (i + 1) + j] for i in range(2) for j in range(3)]
    RUNS["shank"] = {"corner": [1, 5, 9], "side": [0, 4, 8]}
    return faceted({"verts": verts, "faces": faces, "creases": [], "inside": lambda c: (0.0, 0.0, c[2])})


@cage
def shin():
    """Sheet 31, side view and LEG ASSEMBLY: the short link from the knee back to the hock, HARD: a three-sided box
    of flat cover plates over its upper side and both flanks, between the two pins' discs. 8 vertices. Shin link's
    frame."""
    L = SS.DIMS["shin"]
    col = [(0.41, 0.3), (0.38, -0.36), (-0.38, -0.36), (-0.41, 0.3)]
    verts = [[x, y, z] for z in (0.42, L - 0.4) for x, y in col]
    faces = [[j, j + 1, 4 + j + 1, 4 + j] for j in range(3)]
    return faceted({"verts": verts, "faces": faces, "creases": [], "inside": lambda c: (0.0, 0.0, c[2])})


@cage
def knee_cap():
    """Sheet 31, hero and LEG ASSEMBLY: the knee guard under the leaf's end, a stepped cap over the knee's front:
    a brow, a face and a chin, creased across at the brow's foot. 9 vertices. Thigh link's frame, z from its
    upper pin."""
    L = SS.DIMS["thigh"]
    rows = [(L - 0.3, 0.62, 1.0), (L + 0.1, 0.86, 1.0), (L + 0.55, 0.6, 0.8)]
    verts = [[x * k, y - 0.14 * abs(x) / 0.4, z] for z, y, k in rows for x in (0.5, 0.1, -0.24)]
    faces = [[3 * i + j, 3 * i + j + 1, 3 * (i + 1) + j + 1, 3 * (i + 1) + j] for i in range(2) for j in range(2)]
    return {"verts": verts, "faces": faces, "creases": [(3, 4, 1.0), (4, 5, 1.0)], "rim": 1, "inside": lambda c: (0.1, 0.0, c[2])}


@cage
def hock_shield():
    """Sheet 31, LEG ASSEMBLY: the five-sided plate over the hock's outboard end, a shallow cone about the pin's
    boss. One pole, its centre, where the five triangles meet. 6 vertices. Shin link's frame at the hock."""
    import math
    L = SS.DIMS["shin"]
    r = 0.58
    verts = [[0.56, 0.0, L]] + [[0.46, r * 0.95 * math.cos(math.radians(a)), L + r * (1.3 if a == 90 else 0.95) * math.sin(math.radians(a))] for a in (90, 162, 234, 306, 18)]
    faces = [[0, 1 + i, 1 + (i + 1) % 5] for i in range(5)]
    return {"verts": verts, "faces": faces, "creases": [], "corners": [(i, 1.0) for i in range(1, 6)], "rim": 1, "inside": lambda c: (0.0, 0.0, c[2])}


def hull_lines():
    """The hull's long lines, right side, tail to beak, each a polyline of [x, y, z]: ridge, edge (the roof's), deck
    (the shoulder line), chine, belly. The core is drawn inside them."""
    aft = list(reversed(SS.AFT))
    return {"ridge": _h("R5", "R4", "R3", "R2", "R1", "T"), "edge": _h("E", "D", "C", "B", "A") + [[0.25, 3.05, 6.38]],
            "deck": [[d[0], y, d[1]] for y, d, _, _ in aft] + _h("V", "U", "A") + [[0.22, 3.05, 6.2]],
            "chine": [[c[0], y, c[1]] for y, _, c, _ in aft] + [[1.25, 1.8, 6.05]] + _h("Q", "P") + [[0.6, 3.2, 6.0], [0.05, 3.55, 5.96]],    # forward of P inside the jaw's face, not out on the cheek's point N
            "belly": [[b[0], y, b[1]] for y, _, _, b in aft] + [[0.85, 1.8, 5.78], [0.88, 2.23, 5.78], [0.74, 2.68, 5.7], [0.5, 3.2, 5.78], [0.08, 3.4, 5.78]]}


def runs(name):
    CAGES[name.split(".")[0]]()
    return RUNS.get(name, {})


if __name__ == "__main__":
    for name, fn in CAGES.items():
        spec = fn()
        sheet(spec)
        print(name, counts(spec))
