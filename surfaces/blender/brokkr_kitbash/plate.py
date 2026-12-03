"""brokkr.plates.v0: {"schema": "brokkr.plates.v0", "plates": [row, ...]}, a table of hard armour plates.

numpy and the standard library only, tested without Blender (tests/test_plate.py); docs/kitbash.md, Hard plates,
states the format in full. A hard plate is a convex faceted solid: every facet flat, every edge a chamfer the
caller's Bevel makes. This module turns one table into each plate's solid, its detail panels, their corner bolts,
the frames of its anchors and the fittings that stand on its face. The table and kits/fittings.v0.json decide the result: coordinates are metres in the table's own frame
(no host and no world reach this module), every clad carries its seed as data, and facets are ordered by a rule on
the solid as built in the table frame.

A row: name, mat, bevel, sides ("one" or "both"), mirror, exactly one solid form, clad, face, fits.

Fits, each standing on the row's face: the anchors mark and hose_port (a frame), and the fittings part (a part of
the fittings kit at a place, built by core.build), bolts (bolt parts along a slab's outline) and step (a raised
panel on an outline).

Solid forms, each a set of points whose convex hull is the plate:
  faces     [{at, normal} | {through: [a, b, c], out}, ...]: the corners of what the half-spaces bound
  slab      {at, normal, up, right, outline, thick, taper, back, gap}: an outline drawn on the outer face, the
            face's rim chamfered taper, the back face thick behind and scaled back about the outline's middle;
            or {corners, names, inside, lift, ...}: the outer face is the least-squares plane of the corners,
            outward away from `inside`, standing lift off them
  sections  [[z, w, y0, y1, c], ...]: chamfered rectangles down a limb
  points    [[x, y, z], ...]

check(document) returns the table with every default written in, or raises PlateError naming the path.
build(table, side=1) returns one entry per plate built: name, solid (V, faces), facets, panels (V, faces),
bolts (V, faces), fits {mat: (V, faces)}, anchors, report. Both are pure: nothing is cached and nothing is written.
"""
from __future__ import annotations

import math
import random
import re
from typing import Any

import numpy as np

from . import core

SCHEMA = "brokkr.plates.v0"
ROWS = (1, 256)
OUTLINE = (3, 64)
FACES = (4, 32)
SECTIONS = (2, 16)
POINTS = (4, 64)
SELECTORS = (1, 8)
FITS = 64
FAR = 1e3            # a corner of a faces row farther than this from the origin: the faces bound nothing useful
FLAT = 0.05          # a corners slab's points may stand off their plane by this share of their extent
MERGE = 0.5          # degrees: facets closer than this are one facet; a two-edged vertex turning less is dropped
TIE = 1e-9           # areas (m2) and lengths (m) closer than this are equal: the tie rules decide
OUTER = 0.97         # clad facets "outer": the facet's normal on the face's normal is over this
SHARE = (0.36, 0.64)  # where a split panel's cut falls along the facet's longest edge
MITER = 0.3          # an inset corner moves at most c / MITER
REFLEX = 1e-6        # a corner turning right by more than this (radians) can reach an edge that is not its own
PARALLEL = 1e-9      # two edges whose normals cross by less than this (the sine) are parallel
PANEL_MIN = (0.25, 0.02)  # a panel under this share of its facet, or under this many m2, is not made
SINK, CHAMFER = 0.02, 0.02  # a panel starts this far under its facet; its far rim is chamfered this much
BOLT = 0.028
RANGES = {"thick": (0.001, 2.0), "taper": (0.0, 0.5), "back": (0.1, 1.5), "gap": (0.0, 0.5), "lift": (0.0, 1.0)}
KINDS = ("mark", "hose_port", "part", "bolts", "step")
ANCHORS = KINDS[:2]  # a fit that is a frame; the others are geometry
KIT = "fittings"     # the kit a part row's part is of, and the bolt of a bolts row
PARAMS = 256         # the most characters a fit's params may run


class PlateError(ValueError):
    """The plate table breaks a rule of the format, or a row bounds no solid; the message names the path."""


class NotSimple(PlateError):
    """inset2d cannot keep the ring simple: moved in, a corner that turns right reaches an edge that is not its own."""


# --- reading the table ----------------------------------------------------------------------------------------------
def _number(value: Any, path: str, low: float | None = None, high: float | None = None) -> float:
    if not core.finite(value):
        raise PlateError(f"{path}: {value!r} is not a finite number")
    if (low is not None and value < low) or (high is not None and value > high):
        raise PlateError(f"{path}: {value} is outside {low} to {high}")
    return float(value)


def _vector(value: Any, path: str, size: int = 3) -> list[float]:
    if not isinstance(value, (list, tuple)) or len(value) != size:
        raise PlateError(f"{path}: wants {size} numbers")
    return [_number(v, f"{path}[{i}]") for i, v in enumerate(value)]


def _object(value: Any, path: str, required: tuple[str, ...], optional: tuple[str, ...] = ()) -> dict:
    if not isinstance(value, dict):
        raise PlateError(f"{path}: wants an object")
    for key in value:
        if key not in required and key not in optional:
            raise PlateError(f"{path}.{key}: unknown key (known: {', '.join(required + optional)})")
    for key in required:
        if key not in value:
            raise PlateError(f"{path}.{key}: missing")
    return value


def _list(value: Any, path: str, bounds: tuple[int, int]) -> list:
    if not isinstance(value, (list, tuple)) or not bounds[0] <= len(value) <= bounds[1]:
        raise PlateError(f"{path}: wants {bounds[0]} to {bounds[1]} entries")
    return list(value)


def _area2(ring: np.ndarray) -> float:
    x, y = ring[:, 0], ring[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def _crosses(ring: np.ndarray) -> bool:
    def turn(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    n = len(ring)
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        for j in range(i + 2, n):
            if (j + 1) % n == i:
                continue
            c, d = ring[j], ring[(j + 1) % n]
            if turn(a, b, c) * turn(a, b, d) < 0 and turn(c, d, a) * turn(c, d, b) < 0:
                return True
    return False


def _width(ring: np.ndarray) -> float:
    """The least width of an outline: over its edges, how far the farthest point stands from the edge's line."""
    least = math.inf
    for i in range(len(ring)):
        e = ring[(i + 1) % len(ring)] - ring[i]
        off = (ring - ring[i]) @ (np.array([-e[1], e[0]]) / np.linalg.norm(e))
        least = min(least, float(off.max() - off.min()))
    return least


def outline_points(outline: Any) -> list[list[float]]:
    """An outline's points: the list as given, or {w, h, clip} as a w by h rectangle with its corners cut clip."""
    if isinstance(outline, dict):
        w, h, c = outline["w"], outline["h"], outline["clip"]
        if not c:
            return [[-w / 2, h / 2], [w / 2, h / 2], [w / 2, -h / 2], [-w / 2, -h / 2]]
        return [[-w / 2 + c, h / 2], [w / 2 - c, h / 2], [w / 2, h / 2 - c], [w / 2, -h / 2 + c], [w / 2 - c, -h / 2], [-w / 2 + c, -h / 2], [-w / 2, -h / 2 + c], [-w / 2, h / 2 - c]]
    return [list(p) for p in outline]


def _check_ring(ring: np.ndarray, path: str) -> None:
    if any(np.linalg.norm(ring[i] - ring[i - 1]) < TIE for i in range(len(ring))):
        raise PlateError(f"{path}: two neighbouring points are the same point")
    if abs(_area2(ring)) < 1e-12:
        raise PlateError(f"{path}: the outline has zero area")
    if _crosses(ring):
        raise PlateError(f"{path}: the outline crosses itself")


def _check_slab(slab: Any, path: str) -> dict:
    if isinstance(slab, dict) and "corners" in slab:
        _object(slab, path, ("corners", "inside", "thick"), ("names", "lift", "taper", "back", "gap", "up"))
        out = {"corners": [_vector(p, f"{path}.corners[{i}]") for i, p in enumerate(_list(slab["corners"], f"{path}.corners", OUTLINE))], "inside": _vector(slab["inside"], f"{path}.inside")}
        if slab.get("names") is not None:
            names = slab["names"]
            if not isinstance(names, (list, tuple)) or len(names) != len(out["corners"]) or not all(isinstance(n, str) and n for n in names) or len(set(names)) != len(names):
                raise PlateError(f"{path}.names: wants one distinct name per corner")
            out["names"] = list(names)
        out["lift"] = _number(slab.get("lift", 0.06), f"{path}.lift", *RANGES["lift"])
    else:
        _object(slab, path, ("at", "normal", "outline", "thick"), ("up", "right", "taper", "back", "gap"))
        out = {"at": _vector(slab["at"], f"{path}.at"), "normal": _vector(slab["normal"], f"{path}.normal")}
        if slab.get("right") is not None:
            out["right"] = _vector(slab["right"], f"{path}.right")
        outline = slab["outline"]
        if isinstance(outline, dict):
            _object(outline, f"{path}.outline", ("w", "h", "clip"))
            w, h = (_number(outline[k], f"{path}.outline.{k}", 1e-6, 1e3) for k in "wh")
            out["outline"] = {"w": w, "h": h, "clip": _number(outline["clip"], f"{path}.outline.clip", 0.0, 0.5 * min(w, h) - 1e-9)}
        else:
            out["outline"] = [_vector(p, f"{path}.outline[{i}]", 2) for i, p in enumerate(_list(outline, f"{path}.outline", OUTLINE))]
    out["up"] = _vector(slab.get("up", [0, 0, 1]), f"{path}.up")
    for key, default in (("thick", None), ("taper", 0.04), ("back", 1.0), ("gap", 0.0)):
        out[key] = _number(slab.get(key, default), f"{path}.{key}", *RANGES[key])
    return out


def _check_clad(clad: Any, row: dict, path: str) -> dict:
    _object(clad, path, ("mat", "min_area", "lifts", "inset", "gap", "split", "seed"), ("facets", "floor", "bolt_r", "bolt_mat", "bevel"))
    out = {"mat": _name(clad["mat"], f"{path}.mat", 63, None)}
    facets = clad.get("facets", "outer" if "slab" in row else None)
    if facets is None:
        raise PlateError(f"{path}.facets: missing (only a slab has a default, its outer face)")
    if facets == "outer":
        if "slab" not in row and "face" not in row:
            raise PlateError(f"{path}.facets: \"outer\" wants a slab or a row with a face")
    elif facets != "all":
        picked = []
        if isinstance(facets, str):
            raise PlateError(f"{path}.facets: wants \"outer\", \"all\" or selectors")
        for i, sel in enumerate(_list(facets, f"{path}.facets", SELECTORS)):
            at = f"{path}.facets[{i}]"
            if isinstance(sel, dict) and "radial" in sel:
                _object(sel, at, ("radial", "min_r", "cos"))
                picked.append({"radial": _vector(sel["radial"], f"{at}.radial"), "min_r": _number(sel["min_r"], f"{at}.min_r", 0.0, FAR), "cos": _number(sel["cos"], f"{at}.cos", -1.0, 1.0)})
            else:
                _object(sel, at, ("n", "cos"))
                picked.append({"n": _vector(sel["n"], f"{at}.n"), "cos": _number(sel["cos"], f"{at}.cos", -1.0, 1.0)})
            axis = picked[-1].get("radial", picked[-1].get("n"))
            if not np.linalg.norm(axis) > 0:
                raise PlateError(f"{at}: the direction has no length")
        facets = picked
    out["facets"] = facets
    if clad.get("floor") is not None:
        out["floor"] = _number(clad["floor"], f"{path}.floor", -1.0, 1.0)
    out["min_area"] = _number(clad["min_area"], f"{path}.min_area", 0.0, 1e6)
    lifts = clad["lifts"]
    if not isinstance(lifts, (list, tuple)) or len(lifts) != 2:
        raise PlateError(f"{path}.lifts: wants two lifts")
    out["lifts"] = [_number(v, f"{path}.lifts[{i}]", 0.0, 1.0) for i, v in enumerate(lifts)]
    out["inset"] = _number(clad["inset"], f"{path}.inset", 0.0, 10.0)
    out["gap"] = _number(clad["gap"], f"{path}.gap", 0.0, 10.0)
    out["split"] = _number(clad["split"], f"{path}.split", 0.0, 1e6)
    seed = clad["seed"]
    whole = lambda v: isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 2 ** 63    # noqa: E731
    if isinstance(seed, (list, tuple)):
        if row["sides"] != "both":
            raise PlateError(f"{path}.seed: a pair of seeds is for a row with sides \"both\"")
        if len(seed) != 2 or not all(whole(v) for v in seed):
            raise PlateError(f"{path}.seed: wants an integer or [right, left]")
        if seed[0] == seed[1]:
            raise PlateError(f"{path}.seed: an equal pair draws two different layouts; write one seed for a mirrored pair")
        seed = list(seed)
    elif not whole(seed):
        raise PlateError(f"{path}.seed: wants an integer or [right, left]")
    out["seed"] = seed
    out["bolt_r"] = _number(clad.get("bolt_r", BOLT), f"{path}.bolt_r", 0.001, 1.0)
    out["bolt_mat"] = _name(clad.get("bolt_mat", "gunmetal"), f"{path}.bolt_mat", 63, None)   # carried, as row bevel is: build draws nothing from these two
    out["bevel"] = _number(clad.get("bevel", 0.012), f"{path}.bevel", 0.0, 0.05)
    return out


def _name(value: Any, path: str, most: int, pattern: str | None) -> str:
    if not isinstance(value, str) or not 1 <= len(value) <= most or (pattern and not re.fullmatch(pattern, value)):
        raise PlateError(f"{path}: wants a name of 1 to {most} characters" + (" from a-z A-Z 0-9 _ ." if pattern else ""))
    return value


def _fittings(kit: dict) -> dict:
    """The fittings kit's parts, read into `kit` the first time a call wants them."""
    if not kit:
        kit.update(core.load_kit(KIT))
    return kit["parts"]


def _part_params(kit: dict, part: Any, text: Any, path: str) -> str:
    """A fit's params text, checked against the part's bounds by core."""
    parts = _fittings(kit)
    if not isinstance(part, str) or part not in parts:
        raise PlateError(f"{path}.part: {part!r} is no part of the {KIT} kit (its parts: {', '.join(parts)})")
    if not isinstance(text, str) or len(text) > PARAMS:
        raise PlateError(f"{path}.params: wants 'name=value; ...' of at most {PARAMS} characters")
    try:
        core.resolve_params(parts[part], core.parse_params(text))
    except core.KitError as error:
        raise PlateError(f"{path}.params: {error}") from None
    return text


def _check_row(row: Any, path: str, kit: dict) -> dict:
    forms = ("faces", "slab", "sections", "points")
    _object(row, path, ("name", "mat"), ("bevel", "sides", "mirror", "clad", "face", "fits") + forms)
    out = {"name": _name(row["name"], f"{path}.name", 48, r"[A-Za-z0-9_.]+"), "mat": _name(row["mat"], f"{path}.mat", 63, None),
           "bevel": _number(row.get("bevel", 0.0), f"{path}.bevel", 0.0, 0.1), "sides": row.get("sides", "one"), "mirror": row.get("mirror", False)}
    if out["sides"] not in ("one", "both"):
        raise PlateError(f"{path}.sides: wants \"one\" or \"both\"")
    if not isinstance(out["mirror"], bool):
        raise PlateError(f"{path}.mirror: wants true or false")
    given = [f for f in forms if f in row]
    if len(given) != 1:
        raise PlateError(f"{path}: wants exactly one solid form of {', '.join(forms)} (has {', '.join(given) or 'none'})")
    form = given[0]
    if form == "faces":
        faces = []
        for i, face in enumerate(_list(row["faces"], f"{path}.faces", FACES)):
            at = f"{path}.faces[{i}]"
            if isinstance(face, dict) and "through" in face:
                _object(face, at, ("through", "out"))
                if not isinstance(face["through"], (list, tuple)) or len(face["through"]) != 3:
                    raise PlateError(f"{at}.through: wants three points")
                faces.append({"through": [_vector(p, f"{at}.through[{k}]") for k, p in enumerate(face["through"])], "out": _vector(face["out"], f"{at}.out")})
            else:
                _object(face, at, ("at", "normal"))
                faces.append({"at": _vector(face["at"], f"{at}.at"), "normal": _vector(face["normal"], f"{at}.normal")})
        out["faces"] = faces
    elif form == "slab":
        out["slab"] = _check_slab(row["slab"], f"{path}.slab")
    elif form == "sections":
        out["sections"] = [_vector(s, f"{path}.sections[{i}]", 5) for i, s in enumerate(_list(row["sections"], f"{path}.sections", SECTIONS))]
    else:
        out["points"] = [_vector(p, f"{path}.points[{i}]") for i, p in enumerate(_list(row["points"], f"{path}.points", POINTS))]
    if row.get("face") is not None:
        if form == "slab":
            raise PlateError(f"{path}.face: a slab's face is its outer face")
        face = _object(row["face"], f"{path}.face", ("at", "normal"), ("up", "right"))
        out["face"] = {"at": _vector(face["at"], f"{path}.face.at"), "normal": _vector(face["normal"], f"{path}.face.normal"), "up": _vector(face.get("up", [0, 0, 1]), f"{path}.face.up")}
        if face.get("right") is not None:
            out["face"]["right"] = _vector(face["right"], f"{path}.face.right")
    out["clad"] = None if row.get("clad") is None else _check_clad(row["clad"], out, f"{path}.clad")
    fits, names = [], set()
    for i, fit in enumerate(_list(row.get("fits", []), f"{path}.fits", (0, FITS))):
        at = f"{path}.fits[{i}]"
        kind = fit.get("kind") if isinstance(fit, dict) else None
        if kind not in KINDS:
            raise PlateError(f"{at}.kind: {kind!r} is not a fit of this table (known: {', '.join(KINDS)})")
        if form != "slab" and "face" not in out:
            raise PlateError(f"{at}: a fit stands on a face; this row is no slab and names no face")
        if kind == "mark":
            _object(fit, at, ("kind", "id", "at", "height"))
            entry = {"kind": kind, "id": _name(fit["id"], f"{at}.id", 63, None), "at": _vector(fit["at"], f"{at}.at", 2), "height": _number(fit["height"], f"{at}.height", 1e-4, 100.0)}
        elif kind == "hose_port":
            _object(fit, at, ("kind", "name", "at"), ("lift",))
            entry = {"kind": kind, "name": _name(fit["name"], f"{at}.name", 63, None), "at": _vector(fit["at"], f"{at}.at", 2), "lift": _number(fit.get("lift", 0.0), f"{at}.lift", -1.0, 1.0)}
        elif kind == "part":
            _object(fit, at, ("kind", "part", "at", "mat"), ("roll", "lift", "params"))
            entry = {"kind": kind, "part": fit["part"], "at": _vector(fit["at"], f"{at}.at", 2), "roll": _number(fit.get("roll", 0.0), f"{at}.roll", -360.0, 360.0),
                     "lift": _number(fit.get("lift", 0.0), f"{at}.lift", -1.0, 1.0), "params": _part_params(kit, fit["part"], fit.get("params", ""), at)}
        elif kind == "bolts":
            if form != "slab":
                raise PlateError(f"{at}: a bolts row stands along a slab's outline; this row is no slab")
            _object(fit, at, ("kind", "inset", "spacing", "mat"), ("lift", "params"))
            entry = {"kind": kind, "inset": _number(fit["inset"], f"{at}.inset", 0.0, 10.0), "spacing": _number(fit["spacing"], f"{at}.spacing", 1e-3, 100.0),
                     "lift": _number(fit.get("lift", 0.0), f"{at}.lift", -1.0, 1.0), "params": _part_params(kit, "bolt", fit.get("params", ""), at)}
        else:
            _object(fit, at, ("kind", "outline", "at", "lift", "mat"), ("bolt_mat",))
            entry = {"kind": kind, "outline": [_vector(p, f"{at}.outline[{k}]", 2) for k, p in enumerate(_list(fit["outline"], f"{at}.outline", OUTLINE))],
                     "at": _vector(fit["at"], f"{at}.at", 2), "lift": _number(fit["lift"], f"{at}.lift", 0.0, 1.0)}
            _check_ring(np.array(entry["outline"]), f"{at}.outline")
            entry["bolt_mat"] = _name(fit.get("bolt_mat", "gunmetal"), f"{at}.bolt_mat", 63, None)
        if kind in ANCHORS:
            name = entry.get("id", entry.get("name"))
            if name in names:
                raise PlateError(f"{at}: a second anchor named {name!r} in this row")
            names.add(name)
        else:
            entry["mat"] = _name(fit["mat"], f"{at}.mat", 63, None)
        fits.append(entry)
    out["fits"] = fits
    return out


def check(document: Any) -> dict:
    """The table with every default written in. Raises PlateError naming the path of what breaks the format, and
    of a row that bounds no solid: every row's solid and anchors are made here once, at side +1, and build makes
    them the same way, so build meets no refusal check has not."""
    kit: dict = {}
    table = _read(document, kit)
    for i, row in enumerate(table["plates"]):
        points, face = _row_points(row, f"plates[{i}]")
        hull(_mirrored(points, row["mirror"]), f"plates[{i}]")
        for j, fit in enumerate(row["fits"]):
            if fit["kind"] in ANCHORS:
                _frame(face[0], face[3], (0.0, 0.0, 1.0) if fit["kind"] == "mark" else face[2], f"plates[{i}].fits[{j}]")
        fit_meshes(row, face, 0.0, 1, kit, f"plates[{i}]")
    return table


def _read(document: Any, kit: dict) -> dict:
    _object(document, "document", ("schema", "plates"))
    if document["schema"] != SCHEMA:
        raise PlateError(f"document.schema: {document['schema']!r} is not {SCHEMA}")
    rows = [_check_row(row, f"plates[{i}]", kit) for i, row in enumerate(_list(document["plates"], "plates", ROWS))]
    built: dict[str, int] = {}
    for i, row in enumerate(rows):
        for name in ((row["name"] + ".R", row["name"] + ".L") if row["sides"] == "both" else (row["name"],)):
            if name in built:
                raise PlateError(f"plates[{i}].name: {name!r} is built by plates[{built[name]}] too")
            built[name] = i
    return {"schema": SCHEMA, "plates": rows}


# --- points of a solid form -----------------------------------------------------------------------------------------
def _frame(point, normal, up, path: str, roll: float = 0.0) -> np.ndarray:
    try:
        return core.surface_frame(point, normal, up, roll)
    except core.KitError as error:
        raise PlateError(f"{path}: {error}") from None


def plane_basis(normal, up=(0.0, 0.0, 1.0), right=None, path: str = "plane"):
    """(a, b, n): unit axes of the plane facing `normal`: b the in-plane part of `up`, a across it (b cross n),
    turned to the side `right` points to where one is given, so an outline's +a is a named direction."""
    frame = _frame((0.0, 0.0, 0.0), normal, up, path)
    a, b, n = frame[:3, 0].copy(), frame[:3, 1].copy(), frame[:3, 2].copy()
    if right is not None and a @ np.asarray(right, dtype=np.float64) < 0:
        a = -a
    return a, b, n


def inset2d(ring, c: float) -> np.ndarray:
    """A counter-clockwise outline moved in by c on every edge, and it stands inside the outline. Each corner moves
    along its miter, where its two edges' lines, moved in, cross. Where no edge runs out of length on the way (TIE)
    those corners are the answer, a sharp one held to c / MITER from where it was unless that turns the ring the
    other way at some corner. Otherwise the ring is followed in: the edge that runs out first is dropped where it
    does and its neighbours meet there, then the next, the sharp corners standing where the lines cross; two edges
    left facing each other on one line take the shorter away, two left on one line are one. Empty, shape (0, 2),
    when nothing is left. A corner that turns right can reach an edge that is not its own before c: the ring would
    meet itself there, and NotSimple names them; a slab's row adds its path. An outline with no right turn over
    REFLEX never does."""
    ring = np.asarray(ring, dtype=np.float64)
    count = len(ring)
    ways = [(ring[(k + 1) % count] - ring[k]) / np.linalg.norm(ring[(k + 1) % count] - ring[k]) for k in range(count)]
    lefts = [np.array([-e[1], e[0]]) for e in ways]
    turn = lambda into, away: float(into[0] * away[1] - into[1] * away[0])   # noqa: E731
    move = lambda n0, n1: (n0 + n1) * (2.0 / max(float((n0 + n1) @ (n0 + n1)), 1e-24))   # noqa: E731  the miter over its cosine, with no 1 + cos lost to rounding at a sharp corner
    met, out = np.empty_like(ring), np.empty_like(ring)
    corners = []                                              # where a corner stood, at what inset, its move per metre, its turn
    for i in range(count):
        n0 = lefts[i - 1]
        miter = n0 + lefts[i]
        length = np.linalg.norm(miter)
        miter = miter / length if length > 0 else n0
        met[i] = ring[i] + miter * (c / max(float(miter @ n0), 1e-12))
        out[i] = ring[i] + miter * (c / max(float(miter @ n0), MITER))
        corners.append((ring[i], 0.0, move(n0, lefts[i]), math.atan2(turn(ways[i - 1], ways[i]), float(ways[i - 1] @ ways[i]))))
    live = list(range(count))                                 # the edges left, in ring order: corner j stands where live[j - 1] meets live[j]

    def at(j: int, t: float) -> np.ndarray:
        q, since, move, _ = corners[j % len(corners)]
        return q + move * (t - since)
    now = 0.0
    while len(live) > 2:
        n = len(live)
        first, when = None, math.inf
        for j in range(n):                                    # the edge that runs out first, of those with no length left at c
            if float((at(j + 1, c) - at(j, c)) @ ways[live[j]]) > TIE:
                continue
            length, rate = float((at(j + 1, now) - at(j, now)) @ ways[live[j]]), float((corners[(j + 1) % n][2] - corners[j][2]) @ ways[live[j]])
            t = min(now + max(length, 0.0) / -rate, c) if rate < 0 else now
            if t < when:
                first, when = j, t
        for j in range(n):                                    # a corner turning right that reaches another edge before that
            if corners[j][3] >= -REFLEX:
                continue
            for m in range(n):
                if m in (j, (j - 1) % n):
                    continue
                edge = live[m]
                closing = 1.0 - float(lefts[edge] @ corners[j][2])
                ahead = float(lefts[edge] @ (at(j, now) - ring[edge])) - now
                if closing <= 1e-12 or ahead < -TIE:
                    continue
                t = now + max(ahead, 0.0) / closing
                if t <= min(when - TIE, c + TIE) and float((at(j, t) - at(m, t)) @ ways[edge]) >= -TIE and float((at(m + 1, t) - at(j, t)) @ ways[edge]) >= -TIE:
                    raise NotSimple(f"moved in {c}, the outline meets itself: the corner of the edges from points {live[j - 1]} and {live[j]} reaches the edge from point {edge}")
        if first is None:
            break
        now = when
        q, angle = at(first, now), corners[first][3] + corners[(first + 1) % n][3]
        del live[first], corners[first]
        i = first % len(live)                                 # the corner the dropped edge's two ends are now
        while len(live) > 2:
            n = len(live)
            a, b = live[i - 1], live[i]
            level = abs(turn(lefts[a], lefts[b])) <= PARALLEL
            if not level and angle < math.pi:                 # a corner: it turns left by less than half a turn
                corners[i] = (q, now, move(lefts[a], lefts[b]), angle)
                break
            if level and float(lefts[a] @ lefts[b]) > 0:      # one line: the two edges are one edge, and no corner is between them
                del live[i], corners[i]
                break
            span = float((q - at(i - 1, now)) @ ways[a]), float((at(i + 1, now) - q) @ ways[b])   # facing each other: the shorter is gone
            if span[1] < span[0] - TIE:
                q, angle = at(i + 1, now), angle + corners[(i + 1) % n][3]
            else:
                q, angle = at(i - 1, now), angle + corners[i - 1][3] + (corners[(i + 1) % n][3] if span[1] <= span[0] + TIE else 0.0)
                i = (i - 1) % n
                del live[i], corners[i]
                i %= len(live)
            if span[1] <= span[0] + TIE:
                del live[i], corners[i]
                i %= max(len(live), 1)
    if len(live) == count:
        held = np.array_equal(met, out) or all(turn(out[k] - out[k - 1], out[(k + 1) % count] - out[k]) * turn(ways[k - 1], ways[k]) >= 0 for k in range(count))
        return out if held else met
    left = [at(j, c) for j in range(len(live))] if len(live) > 2 else []
    left = [p for k, p in enumerate(left) if np.linalg.norm(p - left[k - 1]) > TIE]
    return np.array(left) if len(left) > 2 else np.zeros((0, 2))


def slab_points(origin, a, b, n, outline, thick: float, taper: float, back: float, gap: float) -> np.ndarray:
    """A slab's corners: the outline (either winding) drawn in gap, on the plane through origin; the face is that
    ring moved in taper, the ring itself stands taper behind it, and the back ring thick behind, scaled back about
    the ring's middle."""
    ring = np.asarray(outline, dtype=np.float64)
    if _area2(ring) < 0:
        ring = ring[::-1]
    if gap:
        ring = inset2d(ring, gap)
    inner = inset2d(ring, taper) if taper else ring
    middle = ring.mean(axis=0)
    rear = middle + (ring - middle) * back
    lift = lambda flat, z: origin + np.outer(flat[:, 0], a) + np.outer(flat[:, 1], b) + n * z   # noqa: E731
    parts = [lift(inner, 0.0)] + ([lift(ring, -taper)] if taper else []) + [lift(rear, -thick)]
    return np.vstack(parts)


def corners_of(planes, path: str = "faces") -> np.ndarray:
    """The corners of the convex solid a set of faces [(n, d): kept where n.p <= d] bounds: every three faces'
    meeting point inside all the others within 1e-6."""
    normals = np.array([p[0] for p in planes], dtype=np.float64)
    offsets = np.array([p[1] for p in planes], dtype=np.float64)
    out: list[np.ndarray] = []
    for i in range(len(planes)):
        for j in range(i + 1, len(planes)):
            for k in range(j + 1, len(planes)):
                m = normals[[i, j, k]]
                if abs(np.linalg.det(m)) < 1e-7:
                    continue
                p = np.linalg.solve(m, offsets[[i, j, k]])
                if not np.all(normals @ p <= offsets + 1e-6):
                    continue
                if np.linalg.norm(p) >= FAR:
                    raise PlateError(f"{path}: faces {i}, {j} and {k} meet {np.linalg.norm(p):.0f} m away: the faces do not close the solid")
                if not any(np.linalg.norm(p - q) < 1e-5 for q in out):
                    out.append(p)
    if len(out) < 4:
        raise PlateError(f"{path}: {len(planes)} faces bound no solid ({len(out)} corners)")
    return np.array(out)


def section_points(sections) -> np.ndarray:
    """A housing's corners from its sections down a limb: [z, width, y0, y1, chamfer] each a chamfered rectangle."""
    out = []
    for z, w, y0, y1, c in sections:
        out += [(x, y, z) for x, y in ((-w / 2 + c, y0), (w / 2 - c, y0), (w / 2, y0 + c), (w / 2, y1 - c), (w / 2 - c, y1), (-w / 2 + c, y1), (-w / 2, y1 - c), (-w / 2, y0 + c))]
    return np.array(out, dtype=np.float64)


def _unit(v, path: str) -> np.ndarray:
    v = np.asarray(v, dtype=np.float64)
    length = np.linalg.norm(v)
    if not length > 0:
        raise PlateError(f"{path}: the direction has no length")
    return v / length


def _row_points(row: dict, path: str):
    """(points, face): the row's points at side +1 and its face (origin, a, b, n), None where it has none."""
    face = None
    if "faces" in row:
        planes = []
        for i, f in enumerate(row["faces"]):
            if "through" in f:
                a, b, c = (np.array(p) for p in f["through"])
                n = _unit(np.cross(b - a, c - a), f"{path}.faces[{i}].through")
                if n @ np.array(f["out"]) < 0:
                    n = -n
                planes.append((n, float(n @ a)))
            else:
                n = _unit(f["normal"], f"{path}.faces[{i}].normal")
                planes.append((n, float(n @ np.array(f["at"]))))
        points = corners_of(planes, f"{path}.faces")
    elif "slab" in row:
        slab, at = row["slab"], f"{path}.slab"
        if "corners" in slab:
            corners = np.array(slab["corners"])
            centre = corners.mean(axis=0)
            n = np.linalg.svd(corners - centre)[2][2]
            extent = max(float(np.linalg.norm(p - q)) for p in corners for q in corners)
            if not extent > 0 or float(np.abs((corners - centre) @ n).max()) > FLAT * extent:
                raise PlateError(f"{at}.corners: the corners stand more than {FLAT} of their extent off one plane: that is not a plate")
            if n @ (centre - np.array(slab["inside"])) < 0:
                n = -n
            origin = centre + n * slab["lift"]
            a, b, n = plane_basis(n, slab["up"], None, f"{at}.up")
            ring = np.column_stack(((corners - origin) @ a, (corners - origin) @ b))
        else:
            origin = np.array(slab["at"])
            a, b, n = plane_basis(slab["normal"], slab["up"], slab.get("right"), f"{at}.normal")
            ring = np.array(outline_points(slab["outline"]), dtype=np.float64)
        key = f"{at}.{'corners' if 'corners' in slab else 'outline'}"
        _check_ring(ring, key)
        try:
            drawn = inset2d(ring if _area2(ring) > 0 else ring[::-1], slab["gap"]) if slab["gap"] else ring
            if slab["gap"] and _area2(drawn) <= 0:
                raise PlateError(f"{at}.gap: {slab['gap']} leaves nothing of the outline")
            if slab["taper"] and 2 * slab["taper"] >= _width(drawn):
                raise PlateError(f"{at}.taper: {slab['taper']} is half the outline's least width ({_width(drawn):.4f}) or more")
            points = slab_points(origin, a, b, n, ring, slab["thick"], slab["taper"], slab["back"], slab["gap"])
        except NotSimple as error:
            raise PlateError(f"{key}: {error}") from None
        face = (origin, a, b, n)
    elif "sections" in row:
        points = section_points(row["sections"])
    else:
        points = np.array(row["points"], dtype=np.float64)
    if "face" in row:
        f = row["face"]
        a, b, n = plane_basis(f["normal"], f["up"], f.get("right"), f"{path}.face.normal")
        face = (np.array(f["at"]), a, b, n)
    return points, face


def _mirrored(points: np.ndarray, mirror: bool) -> np.ndarray:
    if not mirror:
        return points
    return np.vstack([points, points[np.abs(points[:, 0]) > 1e-6] * (-1.0, 1.0, 1.0)])


# --- the hull and its facets ------------------------------------------------------------------------------------------
def _newell(loop: np.ndarray) -> np.ndarray:
    return 0.5 * np.cross(loop, np.roll(loop, -1, axis=0)).sum(axis=0)


def _angle(a: np.ndarray, b: np.ndarray) -> float:
    return math.degrees(math.atan2(float(np.linalg.norm(np.cross(a, b))), float(a @ b)))


def _lexical(point) -> tuple:
    return tuple(round(float(c) / TIE) for c in point)


def hull(points, path: str = "points", merge: float = MERGE):
    """(V, faces, facets): the convex hull of `points`. A facet is every supporting plane's point set, ordered by
    angle; adjacent facets whose normals are within `merge` degrees are one facet, and a vertex left with two
    edges turning less than `merge` is dropped. faces are wound outward; facets[i] is face i's
    {"normal", "area", "centre"} (centre the mean of its vertices). Order: area descending, ties (TIE) by centre
    x, y, z; each face starts at its least vertex by x, y, z."""
    P = np.asarray(points, dtype=np.float64)
    keep: list[int] = []
    for i in range(len(P)):
        if not any(np.linalg.norm(P[i] - P[k]) < TIE for k in keep):
            keep.append(i)
    P = P[keep]
    n = len(P)
    scale = float(np.linalg.norm(P.max(axis=0) - P.min(axis=0))) if n else 0.0
    eps = TIE * max(1.0, scale)
    found: dict[frozenset, np.ndarray] = {}
    probe = P[np.linspace(0, n - 1, min(n, 12)).astype(int)] if n else P
    for i in range(n - 2):                                    # every plane through point i and two later points, at once
        J, K = np.triu_indices(n - i - 1, 1)
        first, second = P[J + i + 1] - P[i], P[K + i + 1] - P[i]
        normals = np.cross(first, second)
        lengths = np.linalg.norm(normals, axis=1)
        good = lengths > 1e-6 * np.linalg.norm(first, axis=1) * np.linalg.norm(second, axis=1)
        for key in found:                                     # a plane already found is not found again from its other points
            if i in key:
                inside = np.zeros(n, dtype=bool)
                inside[list(key)] = True
                good &= ~(inside[J + i + 1] & inside[K + i + 1])
        if not good.any():
            continue
        normals = normals[good] / lengths[good, None]
        part = (probe - P[i]) @ normals.T                     # a plane a few points stand on both sides of supports nothing
        normals = normals[(part.max(axis=0) <= eps) | (part.min(axis=0) >= -eps)]
        off = (P - P[i]) @ normals.T
        above, below = off.max(axis=0) <= eps, off.min(axis=0) >= -eps
        support = np.nonzero(above | below)[0]
        if not len(support):
            continue
        on = np.abs(off[:, support]) <= eps
        if on.all(axis=0).any():
            raise PlateError(f"{path}: the points lie in one plane: they bound no solid")
        for c in np.unique(np.packbits(on, axis=0).T, axis=0, return_index=True)[1]:
            key = frozenset(np.nonzero(on[:, c])[0].tolist())
            if key not in found:
                found[key] = normals[support[c]] if above[support[c]] else -normals[support[c]]
    if n < 4 or len(found) < 4:
        raise PlateError(f"{path}: {n} distinct points bound no solid")
    sets = [s for s in found if not any(s < t for t in found)]
    loops, normals = [], []
    for on in sets:
        normal = found[on]
        idx = sorted(on)
        centre = P[idx].mean(axis=0)
        u = _unit(P[idx[0]] - centre if np.linalg.norm(P[idx[0]] - centre) > eps else P[idx[1]] - centre, path)
        u = _unit(u - normal * (u @ normal), path)
        v = np.cross(normal, u)
        flat = np.column_stack(((P[idx] - centre) @ u, (P[idx] - centre) @ v))
        loops.append([idx[k] for k in _hull2d(flat, eps)])
        normals.append(normal)
    # facets within `merge` degrees across an edge are one facet
    group = list(range(len(loops)))

    def root(k: int) -> int:
        while group[k] != k:
            group[k] = group[group[k]]
            k = group[k]
        return k
    owner: dict[tuple[int, int], int] = {}
    for k, loop in enumerate(loops):
        for a, b in zip(loop, loop[1:] + loop[:1]):
            owner[(a, b)] = k
    for (a, b), k in owner.items():
        other = owner.get((b, a))
        if other is not None and other > k and _angle(normals[k], normals[other]) < merge:
            group[root(other)] = root(k)
    merged: dict[int, list[int]] = {}
    for k in range(len(loops)):
        merged.setdefault(root(k), []).append(k)
    faces: list[list[int]] = []
    for members in merged.values():
        inside = set(members)
        step = {a: b for k in members for a, b in zip(loops[k], loops[k][1:] + loops[k][:1]) if owner.get((b, a)) not in inside}
        start = min(step)
        loop, at = [start], step[start]
        while at != start and len(loop) <= len(step):
            loop.append(at)
            at = step.get(at, start)
        if len(loop) != len(step) or len(loop) < 3:
            raise PlateError(f"{path}: facets within {merge} degrees of each other do not make one outline")
        faces.append(loop)
    # a vertex left on two edges that run on straight is no corner
    while True:
        edges: dict[int, set[int]] = {}
        for loop in faces:
            for a, b in zip(loop, loop[1:] + loop[:1]):
                edges.setdefault(a, set()).add(b)
                edges.setdefault(b, set()).add(a)
        gone = set()
        for v, ends in edges.items():
            if len(ends) == 2 and not ends & gone:
                a, b = sorted(ends)
                if _angle(P[v] - P[a], P[b] - P[v]) < merge:
                    gone.add(v)
        if not gone:
            break
        faces = [[v for v in loop if v not in gone] for loop in faces]
        faces = [loop for loop in faces if len(loop) >= 3]
    used = sorted({v for loop in faces for v in loop})
    slot = {v: k for k, v in enumerate(used)}
    V = P[used]
    rows = []
    for loop in faces:
        loop = [slot[v] for v in loop]
        first = min(range(len(loop)), key=lambda k: _lexical(V[loop[k]]))
        loop = loop[first:] + loop[:first]
        normal = _newell(V[loop])
        area = float(np.linalg.norm(normal))
        rows.append((loop, {"normal": normal / area, "area": area, "centre": V[loop].mean(axis=0)}))
    rows.sort(key=lambda r: -r[1]["area"])
    ordered, k = [], 0
    while k < len(rows):
        m = k + 1
        while m < len(rows) and rows[m - 1][1]["area"] - rows[m][1]["area"] <= TIE:
            m += 1
        ordered += sorted(rows[k:m], key=lambda r: _lexical(r[1]["centre"]), reverse=True)
        k = m
    return V, [r[0] for r in ordered], [r[1] for r in ordered]


def _hull2d(flat: np.ndarray, eps: float) -> list[int]:
    """The indices of a planar point set's convex outline, counter-clockwise: the points ordered by angle about
    their middle, then every point that does not turn left by more than eps (one inside, or on a straight run)
    left out until none is."""
    centre = flat.mean(axis=0)
    loop = sorted(range(len(flat)), key=lambda k: math.atan2(flat[k][1] - centre[1], flat[k][0] - centre[0]))
    changed = True
    while changed and len(loop) > 3:
        changed = False
        for at in range(len(loop)):
            a, b, c = flat[loop[at - 1]], flat[loop[at]], flat[loop[(at + 1) % len(loop)]]
            if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) <= eps * max(float(np.linalg.norm(c - a)), eps):
                del loop[at]
                changed = True
                break
    return loop


# --- detail panels and their bolts ------------------------------------------------------------------------------------
class _Mesh:
    def __init__(self):
        self.verts: list[np.ndarray] = []
        self.faces: list[list[int]] = []

    def add(self, verts, faces) -> None:
        base = len(self.verts)
        self.verts += [np.asarray(v, dtype=np.float64) for v in verts]
        self.faces += [[base + k for k in face] for face in faces]

    def done(self):
        return (np.array(self.verts, dtype=np.float64).reshape(-1, 3), self.faces)


def _stand(normal: np.ndarray):
    """(x, y) across a facet whose normal is given: y the table's +z off the normal (its +y where the facet is
    level), x = y cross normal. A panel's bolts are turned by it."""
    y = np.array([0.0, 0.0, 1.0]) - normal * normal[2]
    if np.linalg.norm(y) < 1e-4:
        y = np.array([0.0, 1.0, 0.0]) - normal * normal[1]
    y = y / np.linalg.norm(y)
    return np.cross(y, normal), y


def clip(poly: list[np.ndarray], point: np.ndarray, normal: np.ndarray) -> list[np.ndarray]:
    """A convex polygon (3D points in one plane) kept on the side of a line the normal points away from."""
    out = []
    for i, a in enumerate(poly):
        b = poly[(i + 1) % len(poly)]
        da, db = float((a - point) @ normal), float((b - point) @ normal)
        if da <= 0:
            out.append(a)
        if (da < 0) != (db < 0) and abs(da - db) > 1e-9:
            out.append(a + (b - a) * (da / (da - db)))
    return out


def _moved(outline: np.ndarray, c: float) -> np.ndarray:
    """inset2d for a ring build makes of a facet: empty where the outline, moved in, would meet itself. No table row
    draws such a ring, so there is none to refuse; a slab's outline is refused in _row_points, which check and build
    both run."""
    try:
        return inset2d(outline, c)
    except NotSimple:
        return np.zeros((0, 2))


def prism(mesh: _Mesh, origin, x, y, z, outline: np.ndarray, depth: float, chamfer: float) -> None:
    """A block on a counter-clockwise outline, drawn depth along z, its far rim chamfered; the rim is the outline
    itself where the chamfer leaves it fewer corners."""
    c = min(chamfer, 0.45 * depth)
    n = len(outline)
    rim = _moved(outline, c) if c > 1e-6 else outline
    rings = [(outline, 0.0), (outline, depth - c), (rim if len(rim) == n else outline, depth)]
    verts = [origin + x * q[0] + y * q[1] + z * h for ring, h in rings for q in ring]
    faces = [list(reversed(range(n))), [2 * n + k for k in range(n)]]
    for low in (0, n):
        faces += [[low + k, low + (k + 1) % n, low + n + (k + 1) % n, low + n + k] for k in range(n)]
    mesh.add(verts, faces)


def hex_bolt(mesh: _Mesh, origin, x, y, z, r: float, depth: float) -> None:
    """A hexagonal head centred on origin: r to its corners, depth along z, half each way."""
    ring = [(r * math.sin(k * math.pi / 3), r * math.cos(k * math.pi / 3)) for k in range(6)]
    verts = [origin + x * q[0] + y * q[1] + z * h for h in (-depth / 2, depth / 2) for q in ring]
    faces = [[0, 5, 4, 3, 2, 1], [6, 7, 8, 9, 10, 11]] + [[k, (k + 1) % 6, 6 + (k + 1) % 6, 6 + k] for k in range(6)]
    faces = [list(reversed(f)) for f in faces]      # the ring runs clockwise about z
    mesh.add(verts, faces)


def panel(panels: _Mesh, bolts: _Mesh, polygon: list[np.ndarray], out: np.ndarray, lift: float, inset: float, bolt_r: float) -> bool:
    """A raised panel on a flat polygon, a facet or a part of one: the polygon moved in inset on every edge,
    standing lift over it from SINK below, its far rim chamfered; a bolt inside each of its corners, 3.2 bolt_r in,
    none where that leaves no ring, and any two bolts whose centres stand under 2 bolt_r apart made one at their
    middle. False for a polygon too small for a panel, or one the inset leaves nothing of or cannot keep simple."""
    pts = np.array(polygon)
    centre = pts.mean(axis=0)
    normal = np.cross(pts - centre, np.roll(pts, -1, axis=0) - centre).sum(axis=0)
    if np.linalg.norm(normal) < 1e-9:
        return False
    normal = normal / np.linalg.norm(normal)
    if normal @ out < 0:
        pts, normal = pts[::-1], -normal
    x, y = _stand(normal)
    flat = np.column_stack(((pts - centre) @ x, (pts - centre) @ y))
    inner = _moved(flat, inset)
    if _area2(inner) < PANEL_MIN[0] * _area2(flat) or _area2(inner) < PANEL_MIN[1]:
        return False
    prism(panels, centre - normal * SINK, x, y, normal, inner, lift + SINK, CHAMFER)
    heads = list(_moved(inner, 3.2 * bolt_r))
    reach, k = 1, 0
    while reach <= len(heads) // 2:                           # the pair fewest corners apart round the ring first, of those the first
        other = (k + reach) % len(heads)
        if np.linalg.norm(heads[other] - heads[k]) < 2 * bolt_r:
            heads[k] = (heads[k] + heads[other]) / 2
            del heads[other]
            reach, k = 1, 0
        elif k + 1 < len(heads):
            k += 1
        else:
            reach, k = reach + 1, 0
    for q in heads:
        hex_bolt(bolts, centre + x * q[0] + y * q[1] + normal * (lift + 0.3 * bolt_r), x, y, normal, bolt_r, 0.6 * bolt_r)
    return True


def _longest(pts: list[np.ndarray]) -> int:
    """The index of a polygon's longest edge; edges within TIE of it tie, and the tie goes to the edge whose middle
    is greatest by x, y, z."""
    lengths = [float(np.linalg.norm(pts[(k + 1) % len(pts)] - pts[k])) for k in range(len(pts))]
    top = max(lengths)
    return max((k for k in range(len(pts)) if top - lengths[k] <= TIE), key=lambda k: _lexical((pts[k] + pts[(k + 1) % len(pts)]) / 2))


def _selected(clad: dict, normal: np.ndarray, centre: np.ndarray, face_n, side: int) -> bool:
    if "floor" in clad and normal[2] < clad["floor"]:
        return False
    if clad["facets"] == "all":
        return True
    if clad["facets"] == "outer":
        return float(normal @ face_n) > OUTER
    flip = np.array([float(side), 1.0, 1.0])
    for sel in clad["facets"]:
        if "radial" in sel:
            axis = _unit(sel["radial"], "radial") * flip
            radial = centre - axis * (centre @ axis)
            length = float(np.linalg.norm(radial))
            if length > sel["min_r"] and float(normal @ radial) / length > sel["cos"]:
                return True
        elif float(normal @ (_unit(sel["n"], "n") * flip)) > sel["cos"]:
            return True
    return False


def clad_layout(V: np.ndarray, faces, facets, clad: dict, seed: int, face_n, side: int):
    """(panels, bolts, count, lift on the face): the detail plating of one solid. One seeded source draws, in facet
    order: for a kept facet over `split`, where its cut falls (SHARE); for every kept facet, which lift comes
    first."""
    rnd = random.Random(seed)
    panels, bolts, made, on_face = _Mesh(), _Mesh(), 0, 0.0
    for loop, facet in zip(faces, facets):
        if facet["area"] < clad["min_area"]:
            continue
        pts = [V[k] for k in loop]
        if not _selected(clad, facet["normal"], facet["centre"], face_n, side):
            continue
        if facet["area"] > clad["split"]:
            k = _longest(pts)
            a, b = pts[k], pts[(k + 1) % len(pts)]
            way = (b - a) / np.linalg.norm(b - a)
            at = a + (b - a) * rnd.uniform(*SHARE)
            parts = [clip(pts, at - way * clad["gap"] / 2, way), clip(pts, at + way * clad["gap"] / 2, -way)]
        else:
            parts = [pts]
        order = list(clad["lifts"]) if rnd.random() < 0.5 else list(reversed(clad["lifts"]))
        for i, part in enumerate(parts):
            if len(part) >= 3 and panel(panels, bolts, part, facet["normal"], order[i % 2], clad["inset"], clad["bolt_r"]):
                made += 1
                if face_n is not None and float(facet["normal"] @ face_n) > OUTER:
                    on_face = clad["lifts"][0]
    return panels.done(), bolts.done(), made, on_face


# --- fittings ---------------------------------------------------------------------------------------------------------
def _slab_ring(slab: dict, face) -> np.ndarray:
    """A slab's outline as drawn on its face, counter-clockwise in the face's (a, b): the outline, in by its gap."""
    origin, a, b, _ = face
    if "corners" in slab:
        corners = np.array(slab["corners"])
        ring = np.column_stack(((corners - origin) @ a, (corners - origin) @ b))
    else:
        ring = np.array(outline_points(slab["outline"]), dtype=np.float64)
    if _area2(ring) < 0:
        ring = ring[::-1]
    return inset2d(ring, slab["gap"]) if slab["gap"] else ring


def _stands(ring: np.ndarray, drawn: np.ndarray) -> bool:
    """Whether an outline moved in still stands: every edge runs the way its own edge of the drawn outline does. Moved
    in past half the outline's width an edge runs backwards; past it both ways a rectangle turns half round, crossed,
    and its area is positive still."""
    n = len(drawn)
    return all(float((ring[(k + 1) % n] - ring[k]) @ (drawn[(k + 1) % n] - drawn[k])) > 0 for k in range(n))


def fit_meshes(row: dict, face, top: float, side: int, kit: dict, path: str):
    """({mat: (V, faces)}, count): the fittings of one checked row at `side`, merged by material in row order, and
    how many stand. A part's frame is the face's at the fit's place: z the normal, y the face's b, turned by roll; at
    side -1 the place, normal and b are mirrored, the frame made right-handed and the roll negated. A part row and
    a step stand on the face's top (the face plus `top`, the clad's lift there); a bolts row fastens the plate
    itself and stands on the bare face; where the outline moved in by its inset and the taper leaves no ring it
    stands no bolts. Raises PlateError for what the kit refuses at these params and for a step too small for a
    panel."""
    held: dict[str, _Mesh] = {}
    count = 0
    if face is None:
        return {}, 0
    origin, a, b, n = face
    flip = np.array([float(side), 1.0, 1.0])

    def part(name: str, params: str, at: str):
        try:
            built = core.build(_fittings(kit)[name], core.parse_params(params))
        except core.KitError as error:
            raise PlateError(f"{at}: {error}") from None
        ends = np.cumsum(built.counts)
        return built.V, [built.faces[end - size:end].tolist() for end, size in zip(ends, built.counts)]

    def stand(mesh, x: float, y: float, z: float, roll: float, mat: str, at: str) -> None:
        frame = _frame((origin + a * x + b * y + n * z) * flip, n * flip, b * flip, at, -roll if side < 0 else roll)
        held.setdefault(mat, _Mesh()).add(mesh[0] @ frame[:3, :3].T + frame[:3, 3], mesh[1])

    for j, fit in enumerate(row["fits"]):
        at = f"{path}.fits[{j}]"
        if fit["kind"] == "part":
            stand(part(fit["part"], fit["params"], at), *fit["at"], top + fit["lift"], fit["roll"], fit["mat"], at)
            count += 1
        elif fit["kind"] == "bolts":
            slab = row["slab"]
            drawn = _slab_ring(slab, face)
            ring = inset2d(drawn, fit["inset"] + slab["taper"])
            if not _stands(ring, drawn):                              # a vanished ring stands no bolts (plate-bolts-follow-edge-event)
                continue
            bolt = part("bolt", fit["params"], at)
            for k in range(len(ring)):
                p, q = ring[k], ring[(k + 1) % len(ring)]
                along = max(1, int(float(np.linalg.norm(q - p)) / fit["spacing"]))
                for m in range(along):
                    stand(bolt, *(p + (q - p) * ((m + 0.5) / along)), fit["lift"], 0.0, fit["mat"], at)
                count += along
        elif fit["kind"] == "step":
            polygon = [(origin + a * (fit["at"][0] + x) + b * (fit["at"][1] + y) + n * top) * flip for x, y in fit["outline"]]
            if not panel(held.setdefault(fit["mat"], _Mesh()), held.setdefault(fit["bolt_mat"], _Mesh()), polygon, n * flip, fit["lift"], 0.0, BOLT):
                raise PlateError(f"{at}.outline: under {PANEL_MIN[1]} m2: too small for a panel")
            count += 1
    return {mat: mesh.done() for mat, mesh in held.items() if mesh.faces}, count


# --- build ------------------------------------------------------------------------------------------------------------
def _across(mesh):
    """A mesh (V, faces) mirrored across x = 0, its faces wound outward still and starting where they did."""
    V, faces = mesh
    return V * (-1.0, 1.0, 1.0), [face[:1] + face[:0:-1] for face in faces]


def build(table: Any, side: int = 1) -> list[dict]:
    """One entry per plate built, in the table's order: a row with sides "both" is built at `side`, then at -side.
    Names end .R at side +1 and .L at -1 on a two-sided row. A two-sided row with one seed (or no clad) is drawn
    once, at side +1, and its .L is the mirror of its .R: the same facets in the same order, the same cuts and
    lifts. Anywhere else (a one-sided row at side -1, a two-sided row with a pair of seeds) side -1 negates x of
    every point before the hull, and facets, ties and draws are those of the mirrored solid as built, which is not
    the mirror of side +1's panels; a clad selector's direction is mirrored with it. Each entry: {name, row (its
    index in the table), mat, bevel, side, solid: (V, faces), facets, panels: (V, faces), bolts: (V, faces),
    fits: {mat: (V, faces)}, anchors: [{kind, name, matrix, mirrored, height?}], report: {corners, facets, panels,
    bolts, fits}}. fits are drawn where the panels are, so a mirrored .L's are the mirror of its .R's."""
    if side not in (1, -1):
        raise PlateError(f"side: {side!r} is not 1 or -1")
    kit: dict = {}
    table = _read(table, kit)
    built = []
    for i, row in enumerate(table["plates"]):
        path = f"plates[{i}]"
        points, face = _row_points(row, path)
        clad = row["clad"]
        pair = clad is not None and not isinstance(clad["seed"], int)
        drawn: dict[int, tuple] = {}
        for s in ((side, -side) if row["sides"] == "both" else (side,)):
            flip = np.array([float(s), 1.0, 1.0])
            face_n = None if face is None else face[3] * flip
            where = 1 if row["sides"] == "both" and not pair else s         # the side this plate is drawn at
            if where not in drawn:
                turn = np.array([float(where), 1.0, 1.0])
                V, faces, facets = hull(_mirrored(points * turn, row["mirror"]), path)
                panels = bolts = (np.zeros((0, 3)), [])
                made, top = 0, 0.0
                if clad is not None:
                    seed = clad["seed"][0 if where > 0 else 1] if pair else clad["seed"]
                    panels, bolts, made, top = clad_layout(V, faces, facets, clad, seed, None if face is None else face[3] * turn, where)
                drawn[where] = ((V, faces), facets, panels, bolts, made, top, *fit_meshes(row, face, top, where, kit, path))
            solid, facets, panels, bolts, made, top, fits, stood = drawn[where]
            if where != s:
                solid, panels, bolts, fits = _across(solid), _across(panels), _across(bolts), {mat: _across(mesh) for mat, mesh in fits.items()}
                facets = [{"normal": f["normal"] * flip, "area": f["area"], "centre": f["centre"] * flip} for f in facets]
            anchors = []
            for j, fit in enumerate(row["fits"]):
                if fit["kind"] not in ANCHORS:
                    continue
                origin, a, b, n = face
                at = (origin + a * fit["at"][0] + b * fit["at"][1] + n * (top + fit.get("lift", 0.0))) * flip
                up = (0.0, 0.0, 1.0) if fit["kind"] == "mark" else b * flip
                anchor = {"kind": fit["kind"], "name": fit.get("id", fit.get("name")), "matrix": _frame(at, face_n, up, f"{path}.fits[{j}]").tolist(), "mirrored": s < 0}
                if fit["kind"] == "mark":
                    anchor["height"] = fit["height"]
                anchors.append(anchor)
            built.append({"name": row["name"] + ((".R" if s > 0 else ".L") if row["sides"] == "both" else ""), "row": i, "mat": row["mat"], "bevel": row["bevel"], "side": s,
                          "solid": solid, "facets": facets, "panels": panels, "bolts": bolts, "fits": fits, "anchors": anchors,
                          "report": {"corners": len(solid[0]), "facets": len(solid[1]), "panels": made, "bolts": len(bolts[0]) // 12, "fits": stood}})
    return built
