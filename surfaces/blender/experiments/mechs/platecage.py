"""Armour plates as minimal free cages whose hard runs are fitted to lines traced on a concept view.

Rulings aetheria-release:ruling:minimal-cages-learned-from-operator (the fewest vertices that hold the form, creases
judicious, every pole declared) and mech-concept-fidelity. The arithmetic of the fit is brokkr_reference's
(core.fit_sheet, what the fit_shell action runs); the cage's one writer is brokkr_kitbash.shell (mechlib.shell_action).
numpy and the two add-ons; shell() runs inside Blender.

A plate is its CROWN: the polygon of its raised face, the line a concept draws as the plate's edge. The cage is the
crown ring, a skirt ring flared out and dropped back from it (the chamfered wall), and one centre vertex (the dome):
2N + 1 vertices for an N-sided plate. The crown's sides are creased 1 except those named soft (a side that rolls
over instead of breaking); crown and skirt corners are pinned except those named round. Every crown vertex then has
valence 4; the one pole is the centre, where the dome turns anyway.

  lift(cam, frame, line, point, normal, shift)   a traced polygon (the view's pixels) as points of `frame` on a plane
                                                 of that frame: the blocking. Depth is the plane's, by eye.
  sheet(crown, flare, drop, dome, soft, round)   the cage document of a crown (frame coordinates), wound to face
                                                 `facing`; returns (document, N)
  fit(document, n, frame, cam, line, share, tol) core.fit_sheet on the crown's hard runs against the traced polygon,
                                                 one trace a run between pinned corners. Returns (crown as fitted,
                                                 report) or (None, report with the refusal).
  shell(name, crown, frame, ...)                 fit if a trace is given, rebuild skirt and dome from the fitted
                                                 crown, brokkr_kitbash.shell; the numbers go to PLATES
  grown(crown, by, back) / patch(crown, at, size, lift, turn) / mirrored(crown)
                                                 layering: a plate under a crown, larger and further back; a small
                                                 plate on a crown's face; the crown reflected about x = 0
  stats(document)                                verts, faces, edges, creased, crease_share, poles

PLATES: {shell name: {verts, faces, triangles, edges, creased, crease_share, poles, fit: None | {...}}}.

What it gives up: a crown is one planar-ish polygon with a dome, so a plate that wraps a corner is two plates. The
fit moves crown points across the line of sight; along it they stay on the blocking plane (one view, no mirror
partner: prior_share reads near 1 and is reported, not hidden).
"""
import json
import math

import numpy as np

PLATES = {}
HARD = 1.0


def _unit(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-12)


def newell(P):
    P = np.asarray(P, float)
    Q = np.roll(P, -1, axis=0)
    return _unit(np.cross(P, Q).sum(0))


def lift(cam, frame, line, point, normal, shift=(0.0, 0.0)):
    """Pixels of a view lifted through its camera onto the plane through `point` with `normal`, both of `frame` (a
    4x4 that only turns and moves); `shift` is added to the pixels first (the build's joints stand that far from
    the marks the camera was solved on). Returns the points in the frame's coordinates."""
    F = np.asarray(frame, float)
    R, t = F[:3, :3], F[:3, 3]
    p0, n = R @ np.asarray(point, float) + t, R @ _unit(normal)
    C, Rc = np.asarray(cam["C"], float), np.asarray(cam["R"], float)
    out = []
    for u, v in line:
        d = np.array([(u + shift[0] - cam["c"][0]) / cam["f"], -(v + shift[1] - cam["c"][1]) / cam["f"], -1.0]) @ Rc
        w = C + d * (((p0 - C) @ n) / (d @ n))
        out.append(R.T @ (w - t))
    return np.array(out)


def sheet(crown, flare=0.06, drop=0.06, dome=0.02, soft=(), round_=(), facing=None):
    """The cage of a crown. Vertices: crown 0..N-1, skirt N..2N-1, centre 2N. `facing` is a direction of the frame
    the plate's outer face looks along: the crown is reversed if it winds the other way, and soft / round indices
    (which name the crown as given: side i runs from point i to i + 1) follow it."""
    P = np.asarray(crown, float)
    N = len(P)
    soft, round_ = set(soft), set(round_)
    if facing is not None and newell(P) @ np.asarray(facing, float) < 0:
        P = P[::-1].copy()
        soft = {(N - 2 - i) % N for i in soft}
        round_ = {N - 1 - i for i in round_}
    n, c = newell(P), P.mean(0)
    out = np.array([_unit((p - c) - n * ((p - c) @ n)) for p in P])
    S = P + out * flare - n * drop
    centre = c + n * dome
    verts = [[round(float(x), 5) for x in p] for p in list(P) + list(S) + [centre]]
    faces = [[i, (i + 1) % N, 2 * N] for i in range(N)] + [[N + i, N + (i + 1) % N, (i + 1) % N, i] for i in range(N)]
    creases = [[i, (i + 1) % N, HARD] for i in range(N) if i not in soft]
    corners = [[i, 1.0] for i in range(N) if i not in round_] + [[N + i, 1.0] for i in range(N) if i not in round_]
    poles = [] if N == 4 else [2 * N]
    return {"verts": verts, "faces": faces, "creases": creases, "corners": corners, "poles": poles, "rim": 0.0}, N, (soft, round_)


def runs(N, soft, round_):
    """The crown's hard runs: maximal chains of creased sides between pinned corners (a round corner is a run's
    inner point; a soft side breaks the chain). [[v, ...]] in crown indices."""
    out = []
    starts = [i for i in range(N) if i not in round_]
    for a in starts:
        if a in soft:
            continue
        chain, i = [a], a
        while True:
            j = (i + 1) % N
            chain.append(j)
            if j not in round_ or j in soft or j == a:
                break
            i = j
        if len(set(chain)) == len(chain) and chain[-1] not in round_:
            out.append(chain)
    return out


def fit(document, N, marks, frame, cam, line, share=0.1, tol=5.2, shift=(0.0, 0.0)):
    """core.fit_sheet on the crown's hard runs. `line` is the traced polygon, one pixel a crown vertex, in the order
    the document's crown ended up in. Returns (fitted crown (N, 3) or None, report)."""
    from brokkr_kitbash import core as kit
    from brokkr_reference import core as ref
    soft, round_ = marks
    line = [[u + shift[0], v + shift[1]] for u, v in line]
    traces = [{"run": {"verts": chain}, "side": 1, "line": [line[v] for v in chain]} for chain in runs(N, soft, round_)]
    if not traces:
        return None, {"refused": "no hard run between pinned corners"}
    try:
        out = ref.fit_sheet(document, kit.sheet(document), [list(map(float, row)) for row in np.asarray(frame)], traces, [cam] * len(traces), share=share, tol=tol)
    except ref.ReferenceFitError as refusal:
        return None, {"refused": str(refusal)[:300], "runs": len(traces)}
    moved = [p["moved_m"] for p in out["points"]]
    report = {"runs": len(traces), "unexplained_px": round(max(t["unexplained_px"] for t in out["traces"]), 2), "worst_px": round(max(t["worst_px"] for t in out["traces"]), 2),
              "moved_m": round(max(moved), 4), "prior_share": [round(min(p["prior_share"] for p in out["points"]), 3), round(max(p["prior_share"] for p in out["points"]), 3)]}
    return np.array(out["sheet"]["verts"][:N], float), report


def stats(document):
    edges = {}
    for f in document["faces"]:
        for a, b in zip(f, f[1:] + f[:1]):
            edges[(min(a, b), max(a, b))] = edges.get((min(a, b), max(a, b)), 0) + 1
    creased = {(min(a, b), max(a, b)) for a, b, w in document.get("creases", []) if w > 0}
    return {"verts": len(document["verts"]), "faces": len(document["faces"]), "triangles": sum(1 for f in document["faces"] if len(f) == 3), "edges": len(edges),
            "creased": len(creased), "crease_share": round(len(creased) / len(edges), 3), "poles": len(document.get("poles", []))}


def shell(name, crown, frame, mat="khaki", facing=None, flare=0.06, drop=0.07, dome=0.02, soft=(), round_=(), thickness=0.05, levels=2, bevel=0.0,
          trace=None, cam=None, view=None, shift=(0.0, 0.0), share=0.1, tol=5.2):
    """One plate, built in the world at `frame` (parent it afterwards). With `trace` (the polygon in the view's
    pixels, a point a crown vertex as given) its crown's hard runs are fitted first; a refused fit keeps the blocking
    and says so. Returns the object; PLATES[name] holds the numbers, PLATES[name]["crown"] the crown as built."""
    import mechlib as M
    from mathutils import Matrix
    crown = np.asarray(crown, float)
    doc, N, marks = sheet(crown, flare, drop, dome, soft, round_, facing)
    report = None
    if trace is not None:
        line = list(trace)
        if not np.allclose(np.asarray(doc["verts"][0]), crown[0], atol=1e-4):        # the crown was reversed: the trace follows
            line = line[::-1]
        fitted, report = fit(doc, N, marks, frame, cam, line, share, tol, shift)
        report["view"] = view
        if fitted is not None:
            doc, N, marks = sheet(fitted, flare, drop, dome, marks[0], marks[1], None)
    build = M.Build(name, None, Matrix(np.asarray(frame).tolist()))
    obj = M.shell_action(name, doc, build, mat, thickness=thickness, levels=levels, bevel=bevel)
    PLATES[name] = dict(stats(doc), fit=report, crown=[list(map(float, p)) for p in doc["verts"][:N]])
    span = np.ptp(np.asarray(doc["verts"]), axis=0)
    print("PLATE", name, "N", N, "span", [round(float(v), 2) for v in span], "centre", [round(float(v), 2) for v in np.mean(doc["verts"], axis=0)], "FIT " + json.dumps(report) if report else "", flush=True)
    return obj


# --- layering -------------------------------------------------------------------------------------------------------

def basis(crown):
    """(centre, e1, e2, n) of a crown: n its normal, e2 the frame's z laid in its plane (or y where the plate lies
    flat), e1 = e2 x n."""
    P = np.asarray(crown, float)
    n, c = newell(P), P.mean(0)
    up = np.array([0.0, 0.0, 1.0]) if abs(n[2]) < 0.9 else np.array([0.0, 1.0, 0.0])
    e2 = _unit(up - n * (up @ n))
    return c, np.cross(e2, n), e2, n


def grown(crown, by=1.12, back=0.08, shift=(0.0, 0.0)):
    """The crown scaled about its centre in its own plane, moved `shift` in the plane and `back` behind it: the
    plate under a plate."""
    c, e1, e2, n = basis(crown)
    return np.array([c + (np.asarray(p) - c) * by + e1 * shift[0] + e2 * shift[1] - n * back for p in crown])


def patch(crown, at=(0.0, 0.0), size=(0.3, 0.2), lift_=0.04, turn=0.0, cut=0.0):
    """A small crown on a crown's face: a rectangle `size` centred `at` (plane coordinates: e1 across, e2 up), turned
    `turn` degrees, standing `lift_` proud; `cut` clips its two upper corners (a six-sided lame)."""
    c, e1, e2, n = basis(crown)
    w, h = size[0] / 2, size[1] / 2
    pts = [(-w, -h), (w, -h), (w, h), (-w, h)] if not cut else [(-w, -h), (w, -h), (w, h - cut), (w - cut, h), (-w + cut, h), (-w, h - cut)]
    a = math.radians(turn)
    return np.array([c + e1 * (at[0] + x * math.cos(a) - y * math.sin(a)) + e2 * (at[1] + x * math.sin(a) + y * math.cos(a)) + n * lift_ for x, y in pts])


def mirrored(crown):
    return np.array([[-p[0], p[1], p[2]] for p in crown])[::-1]


def summary():
    rows = list(PLATES.values())
    if not rows:
        return {}
    edges, creased = sum(r["edges"] for r in rows), sum(r["creased"] for r in rows)
    fits = [r["fit"] for r in rows if r["fit"]]
    return {"plates": len(rows), "cage_verts": sum(r["verts"] for r in rows), "verts_per_plate": round(sum(r["verts"] for r in rows) / len(rows), 1), "edges": edges, "creased": creased,
            "crease_share": round(creased / edges, 3), "poles": sum(r["poles"] for r in rows), "fitted": sum(1 for f in fits if "refused" not in f),
            "refused": sum(1 for f in fits if "refused" in f), "worst_unexplained_px": max((f["unexplained_px"] for f in fits if "refused" not in f), default=None)}
