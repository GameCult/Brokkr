"""SPECTRE's sculpted plates as free cages (docs/kitbash.md, "A free cage"): the fewest vertices that hold each form,
creases only where the form breaks. Plain Python: the documents brokkr_kitbash.shell takes, the blocking (by eye,
from spectre_skel's numbers) and, over it, the vertices brokkr_reference.fit_shell moved (spectre_fits.json, written
by spectre_fit.py and read here: the fit is persisted, never run again by the build).

Ruling aetheria-release:ruling:minimal-cages-learned-from-operator.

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


def _at(y):
    """The hull's station at y, between its stations: brow, chine, belly as (half width, z), and the ridge."""
    H = SS.HULL
    for a, b in zip(H, H[1:]):
        if a["y"] <= y <= b["y"]:
            t = (y - a["y"]) / (b["y"] - a["y"])
            mix = lambda k: tuple(a[k][i] + (b[k][i] - a[k][i]) * t for i in range(2))  # noqa: E731
            return {"y": y, "ridge": a["ridge"] + (b["ridge"] - a["ridge"]) * t, "brow": mix("brow"), "chine": mix("chine"), "belly": mix("belly")}
    raise ValueError(y)


# --- the hull ---------------------------------------------------------------------------------------------------------------

@cage
def roof():
    """Sheet 31, hero and side views: the roof, one plate from the tail to the beak. Flat-topped over the tail (the
    rear view's metre-wide spine), its two shoulders closing onto one ridge at station 2 (a triangle ends the crease
    pair there; the one pole stands on it), then a pitched roof whose ridge falls to the tip over the visor. Its
    lower edge forward of the pods is the brow, the character line. 15 vertices authored."""
    H, B = SS.HULL, SS.BEAK
    R = [[0.0, s["y"], s["ridge"]] for s in H]                            # 0..5
    S = [[0.42, H[i]["y"], H[i]["ridge"] - 0.03] for i in (0, 1)]          # 6, 7
    W = [[s["brow"][0], s["y"], s["brow"][1]] for s in H]                  # 8..13
    T = [[0.0, B["tip"][0], B["tip"][1]]]                                  # 14
    verts = _fitted("roof", R + S + W + T)
    faces = [[0, 6, 7, 1], [6, 8, 9, 7], [1, 7, 2], [7, 9, 10, 2], [2, 10, 11, 3], [3, 11, 12, 4], [4, 12, 13, 5], [5, 13, 14]]
    RUNS["roof"] = {"ridge": [2, 3, 4, 5, 14], "brow": [10, 11, 12, 13, 14]}
    return {"verts": verts, "faces": faces, "creases": [(2, 3, 1.0), (3, 4, 1.0), (4, 5, 1.0), (5, 14, 1.0), (6, 7, 1.0), (7, 2, 1.0)], "mirror": True, "rim": 1, "corners": [(10, 1.0), (14, 1.0)],
            "inside": lambda c: (0.0, c[1], c[2] - 2.0)}


def _edge(line, y, dx=0.0, dz=0.0):
    """The point of a polyline of [x, y, z] (y rising) at y, moved by dx and dz; past its ends, the end."""
    for a, b in zip(line, line[1:]):
        if a[1] <= y <= b[1] + 1e-6:
            t = (y - a[1]) / max(b[1] - a[1], 1e-9)
            return [a[0] + (b[0] - a[0]) * t + dx, y, a[2] + (b[2] - a[2]) * t + dz]
    end = line[0] if y < line[0][1] else line[-1]
    return [end[0] + dx, y, end[2] + dz]


@cage
def cheek():
    """Sheet 31, hero, side view and COCKPIT / OPTICS: the beak's cheeks, one mirrored plate joined on the jaw. The
    chine is its one crease, runs to the jaw's point and is what the fit moves; the upper lip is then laid under the
    roof's edge as that was fitted, VISOR drop below it at the aperture's rear end and 0.16 m at the beak (the
    aperture is the gap between them), and the tuck under the chine follows the chine. 11 vertices authored."""
    V, B = SS.VISOR, SS.BEAK
    st = [_at(V["y0"]), _at(SS.HULL[4]["y"]), _at(SS.HULL[5]["y"])]
    C = [[s["chine"][0], s["y"], s["chine"][1]] for s in st]                      # 3..5
    J = [[0.0, B["jaw"][0], B["jaw"][1]], [0.0, B["chin"][0], B["chin"][1]]]      # 9 jaw, 10 chin
    verts = _fitted("cheek", [[0, 0, 0]] * 3 + C + [[0, 0, 0]] * 3 + J)
    C, jaw = [list(v) for v in verts[3:6]], list(verts[9])
    edge = [roof()["verts"][i] for i in (10, 11, 12, 13, 14)]
    U = [_edge(edge, p[1], 0.04, -drop) for p, drop in zip(C, (V["drop"], 0.24, 0.16))]   # 0..2
    U[2][0] = max(U[2][0], 0.16)
    L = [[0.72 * p[0], p[1], p[2] - 0.22] for p in C]                             # 6..8
    verts = U + C + L + [jaw, [0.0, jaw[1] - 0.14, jaw[2] - 0.2]]
    faces = [[0, 3, 4, 1], [1, 4, 5, 2], [2, 5, 9], [3, 6, 7, 4], [4, 7, 8, 5], [5, 8, 10, 9]]
    RUNS["cheek"] = {"chine": [3, 4, 5, 9], "lip": [0, 1, 2, 9]}
    return {"verts": verts, "faces": faces, "creases": [(3, 4, 1.0), (4, 5, 1.0), (5, 9, 1.0)], "mirror": True, "rim": 1, "inside": lambda c: (0.0, c[1] - 0.6, 6.4)}


@cage
def flank():
    """Sheet 31, hero, side and rear views: the hull's sides behind the visor: the wall band under the roof's edge
    (the hero's row of vents), the shoulder line, the steep cheek under it and the tuck to the belly. Creased on the
    shoulder line, and on the chine only forward of the pods, where it shows. 16 vertices authored, two islands."""
    st = [_at(y) for y, _ in SS.WALL]
    W = [[s["brow"][0] - 0.05, s["y"], s["brow"][1] - 0.04] for s in st]                         # 0..3
    U = [[s["brow"][0] + 0.12, s["y"], s["brow"][1] - drop] for s, (_, drop) in zip(st, SS.WALL)]  # 4..7
    C = [[s["chine"][0], s["y"], s["chine"][1]] for s in st]                                      # 8..11
    L = [[s["belly"][0], s["y"], s["belly"][1]] for s in st]                                      # 12..15
    verts = _fitted("flank", W + U + C + L)
    faces = [[4 * k + i, 4 * (k + 1) + i, 4 * (k + 1) + i + 1, 4 * k + i + 1] for k in range(3) for i in range(3)]
    RUNS["flank"] = {"shoulder": [4, 5, 6, 7]}
    return {"verts": verts, "faces": faces, "creases": [(4, 5, 1.0), (5, 6, 1.0), (6, 7, 1.0), (10, 11, 1.0)], "mirror": True, "rim": 1, "inside": lambda c: (0.0, c[1], 6.6)}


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
    spec = _pod(True)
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
    return spec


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
    """Sheet 31, hero and side views: the shank's shin plate from under the hock to the ankle, wrapped round the
    front. The outboard corner is creased its length; the inboard one only on the upper bay, and dies out toward
    the ankle. 12 vertices."""
    rows = [(0.22, 1.0), (0.9, 0.96), (1.62, 0.76)]
    col = [(0.36, -0.06), (0.33, 0.42), (-0.3, 0.44), (-0.35, -0.04)]
    verts = _fitted("shank", [[x * k, y * k if y > 0 else y, z] for z, k in rows for x, y in col], flip_x=True)
    faces = [[4 * i + j, 4 * i + j + 1, 4 * (i + 1) + j + 1, 4 * (i + 1) + j] for i in range(2) for j in range(3)]
    RUNS["shank"] = {"corner": [1, 5, 9], "side": [0, 4, 8]}
    return {"verts": verts, "faces": faces, "creases": [(1, 5, 1.0), (5, 9, 1.0), (2, 6, 1.0)], "rim": 1, "inside": lambda c: (0.0, 0.0, c[2])}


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
    """The hull's long lines as the cages stand (fitted), right side, tail to beak, each a polyline of [x, y, z]:
    ridge, edge (the roof's), chine, belly. The core is drawn inside them."""
    r, f, k = roof()["verts"], flank()["verts"], cheek()["verts"]
    return {"ridge": [r[i] for i in (0, 1, 2, 3, 4, 5, 14)], "edge": [r[i] for i in (8, 9, 10, 11, 12, 13, 14)],
            "chine": [f[i] for i in (8, 9, 10, 11)] + [k[i] for i in (4, 5, 9)], "belly": [f[i] for i in (12, 13, 14, 15)] + [k[i] for i in (7, 8, 10)]}


def runs(name):
    CAGES[name.split(".")[0]]()
    return RUNS.get(name, {})


if __name__ == "__main__":
    for name, fn in CAGES.items():
        spec = fn()
        sheet(spec)
        print(name, counts(spec))
