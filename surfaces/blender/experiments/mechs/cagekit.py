"""Free cages for brokkr_kitbash.shell (mechlib.shell_action), authored as small grids with the creases where the
form breaks. Ruling aetheria-release:ruling:minimal-cages-learned-from-operator: the fewest vertices that hold the
form, creases judicious, every pole declared. Plain Python but for shell(), which runs inside Blender.

  grid(rows, crease_rows, crease_cols, closed=False)   a cage from rows of points (each row the same length): quads
                     between neighbouring rows; crease_rows [(i, w)] creases the edges along row i, crease_cols
                     [(j, w)] the edges down column j; closed joins each row's last point to its first
  tip(sheet, row, point)   the row's points fanned to one apex point by triangles (a cage that ends in a point)
  mirrored(sheet)    the cage reflected about x = 0, seam vertices (|x| under 0.5% of the extent) shared: what the
                     shell builds when "mirror" is set, written out so the pole count is the built cage's
  poles(verts, faces)   the vertices of irregular valence: off the boundary not 4, on it not 2 or 3
  oriented(sheet, inside)  faces wound counter-clockwise seen from outside, `inside` a point the cage wraps
  shell(name, sheet, build, mat, thickness, levels)   mechlib.shell_action, then the cage's numbers kept in CAGES

CAGES: {shell name: {verts, faces, triangles, edges, creased, crease_share, poles}}, for the report.
"""
import math

CAGES = {}


def _edges(faces):
    out = {}
    for f in faces:
        for a, b in zip(f, f[1:] + f[:1]):
            key = (min(a, b), max(a, b))
            out[key] = out.get(key, 0) + 1
    return out


def poles(verts, faces):
    edges = _edges(faces)
    valence, boundary = [0] * len(verts), [False] * len(verts)
    for (a, b), n in edges.items():
        valence[a] += 1
        valence[b] += 1
        if n == 1:
            boundary[a] = boundary[b] = True
    return [i for i in range(len(verts)) if (valence[i] not in (2, 3) if boundary[i] else valence[i] != 4)]


def grid(rows, crease_rows=(), crease_cols=(), closed=False):
    n = len(rows[0])
    assert all(len(r) == n for r in rows), "rows of one length"
    verts = [list(map(float, p)) for r in rows for p in r]
    idx = lambda i, j: i * n + (j % n)   # noqa: E731
    faces = []
    for i in range(len(rows) - 1):
        for j in range(n if closed else n - 1):
            faces.append([idx(i, j), idx(i, j + 1), idx(i + 1, j + 1), idx(i + 1, j)])
    creases = []
    for i, w in crease_rows:
        for j in range(n if closed else n - 1):
            creases.append([idx(i, j), idx(i, j + 1), w])
    for j, w in crease_cols:
        for i in range(len(rows) - 1):
            creases.append([idx(i, j), idx(i + 1, j), w])
    return {"verts": verts, "faces": faces, "creases": creases}


def tip(sheet, row_index, n, apex):
    """Close row `row_index` (n points, the last row authored) onto `apex` by a fan of triangles."""
    verts = sheet["verts"]
    a = len(verts)
    verts.append(list(map(float, apex)))
    base = row_index * n
    for j in range(n - 1):
        sheet["faces"].append([base + j, base + j + 1, a])
    return sheet


def mirrored(sheet):
    verts = [list(v) for v in sheet["verts"]]
    extent = max(max(abs(v[k]) for v in verts) - min(v[k] for v in verts) for k in range(3)) or 1.0
    seam = {i for i, v in enumerate(verts) if abs(v[0]) <= 0.005 * extent}
    for i in seam:
        verts[i][0] = 0.0
    twin = {}
    for i, v in enumerate(list(verts)):
        if i in seam:
            twin[i] = i
        else:
            twin[i] = len(verts)
            verts.append([-v[0], v[1], v[2]])
    faces = [list(f) for f in sheet["faces"]] + [[twin[i] for i in reversed(f)] for f in sheet["faces"]]
    creases = [list(c) for c in sheet.get("creases", [])]
    seen = {(min(a, b), max(a, b)) for a, b, _ in creases}
    for a, b, w in sheet.get("creases", []):
        key = (min(twin[a], twin[b]), max(twin[a], twin[b]))
        if key not in seen:
            seen.add(key)
            creases.append([twin[a], twin[b], w])
    out = dict(sheet, verts=verts, faces=faces, creases=creases)
    out.pop("mirror", None)
    return out


def oriented(sheet, inside):
    """Wind every face counter-clockwise seen from outside: the faces are flipped together if the first face's
    normal points toward `inside` (the grid's faces are wound alike)."""
    v = sheet["verts"]
    f = sheet["faces"][0]
    a, b, c = (v[i] for i in f[:3])
    u = [b[k] - a[k] for k in range(3)]
    w = [c[k] - a[k] for k in range(3)]
    nrm = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]]
    centre = [sum(v[i][k] for i in f) / len(f) for k in range(3)]
    out = [centre[k] - inside[k] for k in range(3)]
    if sum(nrm[k] * out[k] for k in range(3)) < 0:
        sheet["faces"] = [list(reversed(fc)) for fc in sheet["faces"]]
    return sheet


def finish(sheet, inside=None):
    if inside is not None:
        oriented(sheet, inside)
    sheet["poles"] = poles(sheet["verts"], sheet["faces"])
    sheet.setdefault("rim", 0.0)
    return sheet


def stats(sheet):
    edges = _edges(sheet["faces"])
    creased = {(min(a, b), max(a, b)) for a, b, w in sheet.get("creases", []) if w > 0}
    return {"verts": len(sheet["verts"]), "faces": len(sheet["faces"]), "triangles": sum(1 for f in sheet["faces"] if len(f) == 3), "edges": len(edges),
            "creased": len(creased), "crease_share": round(len(creased) / max(len(edges), 1), 3), "poles": len(sheet.get("poles", []))}


def shell(name, sheet, build, mat="khaki", thickness=0.06, levels=2, bevel=0.012, inside=None):
    import mechlib as M
    finish(sheet, inside)
    obj = M.shell_action(name, sheet, build, mat, thickness=thickness, levels=levels, bevel=bevel)
    CAGES[name] = stats(sheet)
    return obj


def rect_rows(z_rows, cols):
    """Rows for grid(): z_rows [(z, x_scale, y_shift)] over a column profile cols [(x, y)]: each row the profile at
    height z, x scaled and y shifted. A plate swept through its stations."""
    return [[(x * xs, y + ys, z) for x, y in cols] for z, xs, ys in z_rows]


def arc_cols(r_x, r_y, a0, a1, n, power=2.0, y0=0.0):
    """n points on a superellipse arc (degrees, 0 at +x, 90 at +y): a plate's section."""
    out = []
    for k in range(n):
        a = math.radians(a0 + (a1 - a0) * k / (n - 1))
        c, s = math.cos(a), math.sin(a)
        out.append((r_x * math.copysign(abs(c) ** (2 / power), c), y0 + r_y * math.copysign(abs(s) ** (2 / power), s)))
    return out
