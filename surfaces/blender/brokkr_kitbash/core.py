"""The kit format: what a kit document may say, and the geometry and socket frames a part and its params produce.

numpy and the standard library only, no Blender: tests/test_kitbash.py runs this file as it is. A kit is data
(kits/<name>.v0.json beside this file: mechanical, the machine parts, and cutters, the parts brokkr_kitbash.cut
places to cut a mesh, each with its recess floor as a socket). A part is a list of shapes (tube, box, lathe, and a repeat of one of
them, a step apart or turned about an axis) whose numbers may be expressions over the part's params, and a list of
sockets, each a frame on one of the part's flat faces. A lathe profile point may be marked sharp: its ring of edges
is then a crease (Built.sharp). An expression is parsed with ast.parse and walked against a
whitelist; nothing in a kit is ever run as Python.

    kit = load_kit("mechanical")
    built = build(part(kit, "tank"), {"length": 1.2})     # Built: V, faces, counts, smooth, sharp, shell_count, sockets

Two sockets mate through mate (the child's matrix under its parent), mate_refusal (what may mate) and residual
(how far a placed child stands from its mate). Socket types are a vocabulary kits share: parts of two kits mate when
both kits declare the socket's type with the same match rule. surface_frame is the frame a cutter takes where a ray
met a surface. closure_residual is how far two sockets stand from meeting as a pin,
whatever the roll: what closes a loop the tree of connections cannot state.

A pin's roll is its one degree of freedom, and it is solved in closed form: roll_terms gives how a point or an axis
of the child moves along a world direction as the roll turns (a cosine, a sine and a constant), aim_roll the roll
that points an axis of the child at a direction, reach_roll the roll that brings a point of the child to a plane.

Every refusal is a KitError whose message names the kit, part and field.
"""
from __future__ import annotations

import ast
import json
import math
import re
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np

SCHEMA = "brokkr.kit.v0"
KITS = Path(__file__).with_name("kits")
KIT_NAME = r"[a-z0-9_]{1,32}"
NAME = r"[a-z][a-z0-9_]{0,31}"
CALLS = {"min": min, "max": max}
AXES = {"+x": (1.0, 0.0, 0.0), "-x": (-1.0, 0.0, 0.0), "+y": (0.0, 1.0, 0.0), "-y": (0.0, -1.0, 0.0),
        "+z": (0.0, 0.0, 1.0), "-z": (0.0, 0.0, -1.0)}
PLACED = ("at", "rot")
SHAPES = {"tube": (("r0", "r1", "length", "segments"), ("inner0", "inner1", "smooth") + PLACED),
          "box": (("size",), PLACED),
          "lathe": (("profile", "segments"), ("loop", "smooth") + PLACED),
          "repeat": (("count", "of"), ("step", "around", "center"))}
SEGMENTS = (3, 128)
COPIES = (1, 256)


class KitError(ValueError):
    """The kit document, a param or a build breaks a rule of the format; the message names where."""


def finite(value: Any) -> bool:
    """A number (not a bool) a float can hold: an integer too large for one is not finite."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


# --- expressions ---------------------------------------------------------------------------------------------

class Expr:
    """A number, or an expression over a part's params that passed the whitelist. value(env) walks the tree."""
    __slots__ = ("source", "tree", "where")

    def __init__(self, source, tree, where):
        self.source, self.tree, self.where = source, tree, where

    def value(self, env: dict[str, float]) -> float:
        try:
            result = self.source if self.tree is None else _walk(self.tree, env, self)
        except OverflowError:  # an integer literal no float holds
            result = math.inf
        if not finite(result):
            raise KitError(f"{self.where}: {self.source!r} is not a finite number")
        return float(result)


def parse(value: Any, names, where: str) -> Expr:
    """The Expr for a numeric field: a finite number, or a string of + - * /, unary minus, parentheses, min(a,b),
    max(a,b), numbers and the names given. Anything else is refused here, before any build."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if not finite(value):
            raise KitError(f"{where}: {str(value)[:40]} is not a finite number")
        return Expr(value, None, where)
    if not isinstance(value, str):
        raise KitError(f"{where} must be a number or an expression string, not {type(value).__name__}")
    try:
        tree = ast.parse(value, mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        raise KitError(f"{where}: {value!r} does not parse as an expression") from None
    try:
        _admit(tree, frozenset(names), where, value)
    except RecursionError:
        raise KitError(f"{where}: {value!r} nests too deeply") from None
    return Expr(value, tree, where)


def _admit(node, names, where, source) -> None:
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
        _admit(node.left, names, where, source)
        _admit(node.right, names, where, source)
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        _admit(node.operand, names, where, source)
    elif isinstance(node, ast.Constant) and type(node.value) in (int, float):
        pass
    elif isinstance(node, ast.Name):
        if node.id not in names:
            raise KitError(f"{where}: {source!r} names {node.id!r}, which is not a param of this part ({', '.join(sorted(names)) or 'it has none'})")
    elif isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in CALLS:
            raise KitError(f"{where}: {source!r} calls something other than min or max")
        if len(node.args) != 2 or node.keywords:
            raise KitError(f"{where}: {source!r}: {node.func.id} takes exactly two positional arguments")
        for argument in node.args:
            _admit(argument, names, where, source)
    else:
        raise KitError(f"{where}: {source!r} uses {type(node).__name__}; an expression is + - * /, unary minus, "
                       "parentheses, min(a,b), max(a,b), numbers and param names")


def _walk(node, env, expr: Expr) -> float:
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return env[node.id]
    if isinstance(node, ast.UnaryOp):
        operand = _walk(node.operand, env, expr)
        return -operand if isinstance(node.op, ast.USub) else operand
    if isinstance(node, ast.Call):
        return CALLS[node.func.id](_walk(node.args[0], env, expr), _walk(node.args[1], env, expr))
    left, right = _walk(node.left, env, expr), _walk(node.right, env, expr)
    if isinstance(node.op, ast.Add):
        return left + right
    if isinstance(node.op, ast.Sub):
        return left - right
    if isinstance(node.op, ast.Mult):
        return left * right
    if right == 0:
        raise KitError(f"{expr.where}: division by zero in {expr.source!r}")
    return left / right


# --- the kit document ----------------------------------------------------------------------------------------

def _keys(value: Any, where: str, required, optional=()) -> None:
    if not isinstance(value, dict):
        raise KitError(f"{where} must be an object")
    for key in value:
        if key not in required and key not in optional:
            raise KitError(f"{where} has no key {key!r}; its keys: {', '.join((*required, *optional))}")
    for key in required:
        if key not in value:
            raise KitError(f"{where} lacks {key!r}")


def _text(value: Any, where: str) -> str:
    if not isinstance(value, str):
        raise KitError(f"{where} must be a string")
    return value


def _name(value: Any, where: str, seen: set) -> str:
    if not isinstance(value, str) or not re.fullmatch(NAME, value) or value in CALLS:
        raise KitError(f"{where}: {value!r} is not a name (a-z first, then a-z, 0-9 or _, at most 32, not min or max)")
    if value in seen:
        raise KitError(f"{where}: {value!r} is listed twice")
    seen.add(value)
    return value


def _number(value: Any, where: str) -> float:
    if not finite(value):
        raise KitError(f"{where} must be a finite number")
    return value


def _vector(value: Any, names, where: str) -> list[Expr]:
    if not isinstance(value, list) or len(value) != 3:
        raise KitError(f"{where} must be an array of three numbers or expressions")
    return [parse(item, names, f"{where}[{i}]") for i, item in enumerate(value)]


ZERO = [Expr(0.0, None, "zero")] * 3


def _shape(shape: Any, names, where: str, inside_repeat: bool = False) -> dict:
    kind = shape.get("shape") if isinstance(shape, dict) else None
    if not isinstance(kind, str) or kind not in SHAPES:
        raise KitError(f"{where}: unknown shape {kind!r}; shapes are {', '.join(SHAPES)}")
    where = f"{where} ({kind})"
    required, optional = SHAPES[kind]
    _keys(shape, where, ("shape", *required), optional)
    if kind == "repeat":
        if inside_repeat:
            raise KitError(f"{where}: a repeat cannot hold a repeat")
        if ("step" in shape) == ("around" in shape):
            raise KitError(f"{where} takes exactly one of step (copies a step apart) and around (copies turned about an axis)")
        made = {"shape": kind, "count": parse(shape["count"], names, f"{where} count"),
                "of": _shape(shape["of"], names, f"{where} of", inside_repeat=True)}
        if "step" in shape:
            if "center" in shape:
                raise KitError(f"{where}: center goes with around, not with step")
            made["step"] = _vector(shape["step"], names, f"{where} step")
        else:
            if not isinstance(shape["around"], str) or shape["around"] not in AXES:
                raise KitError(f"{where}: around must be one of {', '.join(AXES)}")
            made["around"] = shape["around"]
            made["center"] = _vector(shape["center"], names, f"{where} center") if "center" in shape else ZERO
        return made
    made = {"shape": kind, "where": where,
            "at": _vector(shape["at"], names, f"{where} at") if "at" in shape else ZERO,
            "rot": _vector(shape["rot"], names, f"{where} rot") if "rot" in shape else ZERO}
    if kind == "box":
        made["size"] = _vector(shape["size"], names, f"{where} size")
        return made
    for key in ("loop", "smooth"):
        if not isinstance(shape.get(key, False), bool):
            raise KitError(f"{where} {key} must be true or false")
    made["smooth"] = shape.get("smooth", False)
    made["segments"] = parse(shape["segments"], names, f"{where} segments")
    if kind == "lathe":
        made["loop"] = shape.get("loop", False)
        least = 3 if made["loop"] else 2
        profile = shape["profile"]
        if not isinstance(profile, list) or len(profile) < least:
            raise KitError(f"{where} profile must be an array of at least {least} [r, z] points{' (it is a loop)' if made['loop'] else ''}")
        made["profile"], made["sharp"] = [], []
        for i, point in enumerate(profile):
            if not isinstance(point, list) or len(point) not in (2, 3) or (len(point) == 3 and point[2] != "sharp"):
                raise KitError(f"{where} profile[{i}] must be [r, z] or [r, z, \"sharp\"]: two numbers or expressions, and the mark")
            if len(point) == 3 and not made["loop"] and i in (0, len(profile) - 1):
                raise KitError(f"{where} profile[{i}] is marked sharp at an end of an open profile: an end is a flat cap or a pole, "
                               "and has no ring to crease")
            made["profile"].append([parse(value, names, f"{where} profile[{i}][{c}]") for c, value in enumerate(point[:2])])
            made["sharp"].append(len(point) == 3)
        return made
    for key in ("r0", "r1", "length"):
        made[key] = parse(shape[key], names, f"{where} {key}")
    for key in ("inner0", "inner1"):
        made[key] = parse(shape.get(key, 0), names, f"{where} {key}")
    return made


def check_kit(document: Any) -> dict:
    """The checked kit: {'kit', 'doc', 'socketTypes', 'parts': {name: part}} with every numeric field an Expr.
    Refuses, naming kit, part and field, anything the format does not say (the module docstring and docs/kitbash.md)."""
    if not isinstance(document, dict) or document.get("schema") != SCHEMA:
        raise KitError(f"kit schema must be {SCHEMA}")
    _keys(document, "kit", ("schema", "kit", "doc", "socketTypes", "parts"))
    kit = document["kit"]
    if not isinstance(kit, str) or not re.fullmatch(KIT_NAME, kit):
        raise KitError(f"kit name {kit!r} must be 1 to 32 of a-z, 0-9 and _")
    here = f"kit {kit!r}"
    _text(document["doc"], f"{here} doc")
    if not isinstance(document["socketTypes"], dict) or not isinstance(document["parts"], list):
        raise KitError(f"{here}: socketTypes must be an object and parts an array")
    types = {}
    for name, entry in document["socketTypes"].items():
        where = f"{here} socket type {name!r}"
        _name(name, where, set())
        _keys(entry, where, ("match", "doc"))
        if entry["match"] not in ("equal", "fits"):
            raise KitError(f"{where}: match must be 'equal' or 'fits'")
        types[name] = {"match": entry["match"], "doc": _text(entry["doc"], f"{where} doc")}
    parts, part_names = {}, set()
    for index, part in enumerate(document["parts"]):
        name = _name(part.get("name") if isinstance(part, dict) else None, f"{here} part {index}", part_names)
        where = f"{here} part {name!r}"
        _keys(part, where, ("name", "doc", "params", "shapes", "sockets"), ("bevel",))
        if not all(isinstance(part[key], list) for key in ("params", "shapes", "sockets")):
            raise KitError(f"{where}: params, shapes and sockets must be arrays")
        params, names = [], set()
        for p_index, param in enumerate(part["params"]):
            p_name = _name(param.get("name") if isinstance(param, dict) else None, f"{where} param {p_index}", names)
            p_where = f"{where} param {p_name!r}"
            _keys(param, p_where, ("name", "type", "min", "max", "default", "doc"))
            if param["type"] not in ("number", "integer"):
                raise KitError(f"{p_where}: type must be 'number' or 'integer'")
            low, high, default = (_number(param[key], f"{p_where} {key}") for key in ("min", "max", "default"))
            if low > high:
                raise KitError(f"{p_where}: min {low} is above max {high}")
            if not low <= default <= high:
                raise KitError(f"{p_where}: default {default} is outside [{low}, {high}]")
            if param["type"] == "integer":
                for key, value in (("min", low), ("max", high), ("default", default)):
                    if value != int(value):
                        raise KitError(f"{p_where}: an integer param's {key} must be whole, not {value}")
                low, high, default = int(low), int(high), int(default)
            params.append({"name": p_name, "type": param["type"], "min": low, "max": high, "default": default,
                           "doc": _text(param["doc"], f"{p_where} doc")})
        shapes = [_shape(shape, names, f"{where} shape {i}") for i, shape in enumerate(part["shapes"])]
        if not shapes:
            raise KitError(f"{where} has no shapes")
        sockets, socket_names = [], set()
        for s_index, socket in enumerate(part["sockets"]):
            s_name = _name(socket.get("name") if isinstance(socket, dict) else None, f"{where} socket {s_index}", socket_names)
            s_where = f"{where} socket {s_name!r}"
            _keys(socket, s_where, ("name", "type", "size", "at", "z", "y"))
            if not isinstance(socket["type"], str) or socket["type"] not in types:
                raise KitError(f"{s_where}: type {socket['type']!r} is not one of the kit's socketTypes ({', '.join(types) or 'none'})")
            for key in ("z", "y"):
                if not isinstance(socket[key], str) or socket[key] not in AXES:
                    raise KitError(f"{s_where}: {key} must be one of {', '.join(AXES)}")
            if socket["z"][1] == socket["y"][1]:
                raise KitError(f"{s_where}: z ({socket['z']}) and y ({socket['y']}) lie on the same axis")
            sockets.append({"name": s_name, "type": socket["type"], "size": parse(socket["size"], names, f"{s_where} size"),
                            "at": _vector(socket["at"], names, f"{s_where} at"), "z": socket["z"], "y": socket["y"]})
        parts[name] = {"kit": kit, "name": name, "doc": _text(part["doc"], f"{where} doc"), "params": params,
                       "bevel": parse(part["bevel"], names, f"{where} bevel") if "bevel" in part else None,
                       "shapes": shapes, "sockets": sockets}
    return {"kit": kit, "doc": document["doc"], "socketTypes": types, "parts": parts}


def load_kit(name: str) -> dict:
    """The checked kit kits/<name>.v0.json. The name is the only thing a caller chooses: it cannot spell a path."""
    if not isinstance(name, str) or not re.fullmatch(KIT_NAME, name):
        raise KitError(f"kit name {name!r} must be 1 to 32 of a-z, 0-9 and _")
    path = KITS / f"{name}.v0.json"
    if not path.is_file():
        raise KitError(f"no kit named {name!r}; kits: {', '.join(kit_names()) or 'none'}")
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise KitError(f"kit {name!r} is not JSON: {error}") from None
    kit = check_kit(document)
    if kit["kit"] != name:
        raise KitError(f"kit file {path.name} says it is kit {kit['kit']!r}")
    return kit


def kit_names() -> list[str]:
    return sorted(p.name[:-len(".v0.json")] for p in KITS.glob("*.v0.json"))


def part(kit: dict, name: str) -> dict:
    found = kit["parts"].get(name)
    if found is None:
        raise KitError(f"kit {kit['kit']!r} has no part {name!r}; its parts: {', '.join(kit['parts'])}")
    return found


# --- params --------------------------------------------------------------------------------------------------

def parse_params(text: str) -> dict[str, float]:
    """'k=v; k=v' as a dict of numbers. Refuses a repeated key and a value that is not a finite number."""
    given: dict[str, float] = {}
    for item in text.split(";"):
        if not item.strip():
            continue
        key, equals, value = item.partition("=")
        key = key.strip()
        if not equals or not key:
            raise KitError(f"params: {item.strip()!r} is not name=value")
        if key in given:
            raise KitError(f"params: {key!r} is given twice")
        try:
            number = float(value)
        except ValueError:
            number = math.nan
        if not math.isfinite(number):
            raise KitError(f"params: {key} = {value.strip()!r} is not a number")
        given[key] = number
    return given


def resolve_params(part: dict, given: dict, base: dict | None = None) -> dict:
    """Every param of the part, in the part's order: base overlaid by given, defaults for the rest. Refuses an
    unknown param, a value outside the inclusive [min, max], and a fraction for an integer param."""
    merged = {**(base or {}), **given}
    here = f"kit {part['kit']!r} part {part['name']!r}"
    known = [p["name"] for p in part["params"]]
    for key in merged:
        if key not in known:
            raise KitError(f"{here} has no param {key!r}; its params: {', '.join(known) or 'none'}")
    resolved = {}
    for param in part["params"]:
        name = param["name"]
        value = merged.get(name, param["default"])
        if not finite(value):
            raise KitError(f"{here} param {name!r} must be a finite number")
        if not param["min"] <= value <= param["max"]:
            raise KitError(f"{here} param {name!r} = {value} is outside [{param['min']}, {param['max']}] (bounds included)")
        if param["type"] == "integer":
            if value != int(value):
                raise KitError(f"{here} param {name!r} is an integer; {value} is not whole")
            value = int(value)
        resolved[name] = value if param["type"] == "integer" else float(value)
    return resolved


# --- geometry ------------------------------------------------------------------------------------------------

class Built(NamedTuple):
    """A part at given params, in the part's frame, metres. Face i has counts[i] corners, listed in order in
    faces (quads, a lathe's triangles at a pole, and n-gon caps, wound outward); smooth[i] marks the walls to shade smooth; shape[i] is the index,
    in the part's shapes list, of the shape the face belongs to (every copy of a repeat shares one). sharp is an
    (E, 2) array of vertex index pairs: the edges shaded as a crease, which are the rings of the lathe profile points
    marked "sharp", in every copy. Each socket is
    {'name', 'type', 'size', 'matrix'} with matrix the 4x4 frame: column 2 the outward normal, column 1 up,
    column 0 = y cross z, column 3 the origin."""
    V: np.ndarray
    faces: np.ndarray
    counts: np.ndarray
    smooth: np.ndarray
    shape: np.ndarray
    sharp: np.ndarray
    shell_count: int
    sockets: list
    bevel: float
    params: dict


def _whole(expr: Expr, env, bounds) -> int:
    value = expr.value(env)
    if abs(value - round(value)) > 1e-9 or not bounds[0] <= round(value) <= bounds[1]:
        raise KitError(f"{expr.where} is {value}: it must be a whole number from {bounds[0]} to {bounds[1]}")
    return int(round(value))


def _rotation(degrees) -> np.ndarray:
    """XYZ Euler: about x, then y, then z, each about the fixed axes of the shape's own origin."""
    (cx, sx), (cy, sy), (cz, sz) = ((math.cos(math.radians(a)), math.sin(math.radians(a))) for a in degrees)
    rx = np.array([[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]])
    ry = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]])
    rz = np.array([[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]])
    return rz @ ry @ rx


def _tube(shape: dict, env):
    r0, r1, length = (shape[key].value(env) for key in ("r0", "r1", "length"))
    i0, i1 = shape["inner0"].value(env), shape["inner1"].value(env)
    n = _whole(shape["segments"], env, SEGMENTS)
    where = shape["where"]
    if length <= 0:
        raise KitError(f"{where}: length {length} must be above 0")
    if not (0 <= i0 < r0 and 0 <= i1 < r1):
        raise KitError(f"{where}: needs 0 <= inner < outer at both ends, got inner {i0}, {i1} and outer {r0}, {r1}")
    if (i0 > 0) != (i1 > 0):
        raise KitError(f"{where}: inner0 and inner1 must both be above 0 (hollow) or both be 0 (solid), got {i0}, {i1}")
    angle = 2.0 * math.pi * np.arange(n) / n
    cos, sin = np.cos(angle), np.sin(angle)
    ring = lambda r, z: np.column_stack([r * cos, r * sin, np.full(n, z)])  # noqa: E731
    k = np.arange(n)
    j = (k + 1) % n
    side = np.column_stack([k, j, n + j, n + k])
    if i0 > 0:
        V = np.vstack([ring(r0, 0.0), ring(r1, length), ring(i0, 0.0), ring(i1, length)])
        inner = np.column_stack([2 * n + j, 2 * n + k, 3 * n + k, 3 * n + j])
        bottom = np.column_stack([k, 2 * n + k, 2 * n + j, j])
        top = np.column_stack([n + k, n + j, 3 * n + j, 3 * n + k])
        faces = np.concatenate([side, inner, bottom, top]).ravel()
        counts = np.full(4 * n, 4)
        smooth = np.repeat([shape["smooth"], shape["smooth"], False, False], n)
    else:
        V = np.vstack([ring(r0, 0.0), ring(r1, length)])
        faces = np.concatenate([side.ravel(), k[::-1], n + k])
        counts = np.concatenate([np.full(n, 4), [n, n]])
        smooth = np.concatenate([np.full(n, shape["smooth"]), [False, False]])
    return V, faces, counts, smooth, NO_SHARP


NO_SHARP = np.zeros((0, 2), dtype=np.int64)
# A lathe profile encloses nothing when its closing polygon's area is at most FLAT times the square of its largest
# coordinate. Shipped least 6.1e-3 (the tank's strap, over every lathe of the kit at each corner of its part's params
# and 16 draws); the largest a flat profile reads through float rounding 4.3e-17 (the 266 constant-z profiles among
# 3000 random ones of three decimals); FLAT is their geometric mean, separation 1.2e7 each side
# (lodur:ruling:deterministic-bound-margin).
FLAT = 5.1e-10


def _lathe(shape: dict, env):
    """A profile of [r, z] points revolved about +z, one ring per point. Open: an end on the axis (r exactly 0) is a
    pole and the band to it triangles; an end off the axis gets a flat n-gon cap. Loop: the last point joins the
    first. The profile is listed out along the bottom and up the outside (its closing polygon, down the axis for an
    open one, has positive area in (r, z)), which makes every band and cap wind as a tube's. The fifth array returned
    is the ring edges of the points marked sharp."""
    where = shape["where"]
    P = np.array([[r.value(env), z.value(env)] for r, z in shape["profile"]])
    n = _whole(shape["segments"], env, SEGMENTS)
    loop, last = shape["loop"], len(P) - 1
    for i, (r, z) in enumerate(P):
        if r < 0:
            raise KitError(f"{where} profile[{i}]: r is {r}, below 0")
        if r == 0 and (loop or 0 < i < last):
            raise KitError(f"{where} profile[{i}]: r is 0; only the first and last point of an open profile may lie on the axis")
        if (i > 0 or loop) and (P[i] == P[i - 1]).all():
            raise KitError(f"{where} profile[{i}]: [{r}, {z}] repeats the point before it{' (a loop closes itself)' if i == 0 else ''}")
    ring = P if loop else np.vstack([P, [[0.0, P[last, 1]], [0.0, P[0, 1]]]])
    after = np.roll(ring, -1, axis=0)
    area = 0.5 * float((ring[:, 0] * after[:, 1] - after[:, 0] * ring[:, 1]).sum())
    if not area > FLAT * float(np.abs(P).max()) ** 2:
        raise KitError(f"{where} profile: list it out along the bottom and up the outside; these points run the other way or enclose nothing "
                       f"(signed area {area:.6g} in r, z)")
    angle = 2.0 * math.pi * np.arange(n) / n
    cos, sin = np.cos(angle), np.sin(angle)
    pole = P[:, 0] == 0
    start = np.concatenate([[0], np.cumsum(np.where(pole, 1, n))[:-1]])
    V = np.vstack([[[0.0, 0.0, z]] if on_axis else np.column_stack([r * cos, r * sin, np.full(n, z)]) for (r, z), on_axis in zip(P, pole)])
    k = np.arange(n)
    j = (k + 1) % n
    faces, counts, smooth = [], [], []
    for a, b in [(i, i + 1) for i in range(last)] + ([(last, 0)] if loop else []):
        if pole[a]:
            band = np.column_stack([np.full(n, start[a]), start[b] + j, start[b] + k])
        elif pole[b]:
            band = np.column_stack([start[a] + k, start[a] + j, np.full(n, start[b])])
        else:
            band = np.column_stack([start[a] + k, start[a] + j, start[b] + j, start[b] + k])
        faces.append(band.ravel())
        counts.append(np.full(n, band.shape[1]))
        smooth.append(np.full(n, shape["smooth"] and P[a, 1] != P[b, 1]))  # an annulus is flat
    if not loop:
        for end, corners in ((0, k[::-1]), (last, k)):
            if not pole[end]:
                faces.append(start[end] + corners)
                counts.append([n])
                smooth.append([False])
    sharp = [np.column_stack([start[i] + k, start[i] + j]) for i in range(len(P)) if shape["sharp"][i]]  # never an end (check_kit), so never a pole
    return V, np.concatenate(faces), np.concatenate(counts), np.concatenate(smooth).astype(bool), np.concatenate(sharp) if sharp else NO_SHARP


BOX_FACES = np.array([[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]])
BOX_SIGNS = np.array([[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1], [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]]) * 0.5


def _box(shape: dict, env):
    size = np.array([e.value(env) for e in shape["size"]])
    if not (size > 0).all():
        raise KitError(f"{shape['where']}: every size must be above 0, got {size.tolist()}")
    return BOX_SIGNS * size, BOX_FACES.ravel(), np.full(6, 4), np.zeros(6, dtype=bool), NO_SHARP


def _placed(shape: dict, env):
    V, faces, counts, smooth, sharp = {"tube": _tube, "box": _box, "lathe": _lathe}[shape["shape"]](shape, env)
    rotation = _rotation([e.value(env) for e in shape["rot"]])
    return V @ rotation.T + np.array([e.value(env) for e in shape["at"]]), faces, counts, smooth, sharp


def build(part: dict, params: dict | None = None) -> Built:
    """The part at these params (resolve_params fills and checks them). The same part and params give
    byte-identical arrays."""
    env = resolve_params(part, params or {})
    here = f"kit {part['kit']!r} part {part['name']!r}"
    shells, owner = [], []
    with np.errstate(over="ignore", invalid="ignore"):  # a huge value is refused below, not warned about
        for index, shape in enumerate(part["shapes"]):
            if shape["shape"] == "repeat":
                count = _whole(shape["count"], env, COPIES)
                V, faces, counts, smooth, sharp = _placed(shape["of"], env)
                if "step" in shape:
                    step = np.array([e.value(env) for e in shape["step"]])
                    made = [(V + k * step, faces, counts, smooth, sharp) for k in range(count)]
                else:  # copy k turned k/count of a turn, right-handed, about the axis through center
                    axis, center = np.array(AXES[shape["around"]]), np.array([e.value(env) for e in shape["center"]])
                    made = [((V - center) @ _rotation(axis * (360.0 * k / count)).T + center, faces, counts, smooth, sharp) for k in range(count)]
            else:
                made = [_placed(shape, env)]
            for shell in made:
                if not np.isfinite(shell[0]).all():
                    raise KitError(f"{here} shape {index} ({shape['shape']}): its vertices are not finite at these params")
            shells += made
            owner += [index] * len(made)
    offsets = np.cumsum([0] + [len(s[0]) for s in shells[:-1]])
    sockets = []
    for socket in part["sockets"]:
        z, y = np.array(AXES[socket["z"]]), np.array(AXES[socket["y"]])
        matrix = np.eye(4)
        matrix[:3, 0], matrix[:3, 1], matrix[:3, 2] = np.cross(y, z), y, z
        matrix[:3, 3] = [e.value(env) for e in socket["at"]]
        size = socket["size"].value(env)
        if size <= 0:
            raise KitError(f"{socket['size'].where} is {size}: a socket's size must be above 0")
        sockets.append({"name": socket["name"], "type": socket["type"], "size": size, "matrix": matrix})
    bevel = part["bevel"].value(env) if part["bevel"] is not None else 0.0
    if bevel < 0:
        raise KitError(f"{part['bevel'].where} is {bevel}: a bevel is 0 or more")
    return Built(V=np.vstack([s[0] for s in shells]).astype(np.float64),
                 faces=np.concatenate([s[1] + o for s, o in zip(shells, offsets)]).astype(np.int32),
                 counts=np.concatenate([s[2] for s in shells]).astype(np.int32),
                 smooth=np.concatenate([s[3] for s in shells]).astype(bool),
                 shape=np.concatenate([np.full(len(s[2]), o) for s, o in zip(shells, owner)]).astype(np.int32),
                 sharp=np.concatenate([s[4] + o for s, o in zip(shells, offsets)]).astype(np.int32),
                 shell_count=len(shells), sockets=sockets, bevel=bevel, params=env)


# --- reports -------------------------------------------------------------------------------------------------

def rows(matrix) -> list[list[float]]:
    """A 4x4 as rows of 6 decimals, for a report."""
    return [[round(float(value), 6) + 0.0 for value in row] for row in np.asarray(matrix)]


def socket_rows(sockets: list, frame=None) -> list[dict]:
    """Sockets for a report, their frames carried into `frame` (a 4x4; the part's own frame when None)."""
    frame = np.eye(4) if frame is None else np.asarray(frame, dtype=np.float64)
    return [{"name": s["name"], "type": s["type"], "size": round(s["size"], 6), "matrix": rows(frame @ s["matrix"])} for s in sockets]


# --- mating --------------------------------------------------------------------------------------------------

FLIP = np.diag([-1.0, 1.0, -1.0, 1.0])  # half a turn about y: a mating socket's z faces the other's, y stays up


def _roll(degrees: float) -> np.ndarray:
    turn = np.eye(4)
    turn[:3, :3] = _rotation((0.0, 0.0, degrees))
    return turn


def surface_frame(point, normal, up, roll_degrees: float = 0.0) -> np.ndarray:
    """The 4x4 frame at a point of a surface: z the unit normal, y the unit projection of `up` off z, x = y cross z,
    then turned roll_degrees about z (right-handed, as mate's roll). Refuses a zero normal and an up along it."""
    point, z, up = (np.asarray(v, dtype=np.float64) for v in (point, normal, up))
    if not np.isfinite(z).all() or not np.linalg.norm(z) > 0:
        raise KitError(f"normal {normal} has no direction")
    z = z / np.linalg.norm(z)
    y = up - z * (up @ z)
    if not np.isfinite(y).all() or not np.linalg.norm(y) > 1e-6 * np.linalg.norm(up):
        raise KitError(f"up {up.tolist()} runs along the surface normal {np.round(z, 6).tolist()} (or is zero): give an up that crosses it")
    y = y / np.linalg.norm(y)
    frame = np.eye(4)
    frame[:3, 0], frame[:3, 1], frame[:3, 2], frame[:3, 3] = np.cross(y, z), y, z, point
    return frame @ _roll(roll_degrees)


def mate(parent_socket: dict, child_socket: dict, roll_degrees: float = 0.0) -> np.ndarray:
    """The child's 4x4 in its parent's frame that seats child_socket on parent_socket: origins together, normals
    opposed, the child turned roll_degrees about the parent socket's z (right-handed; at 0 the two ys line up)."""
    return parent_socket["matrix"] @ _roll(roll_degrees) @ FLIP @ np.linalg.inv(child_socket["matrix"])


def residual(parent_world, parent_socket: dict, child_world, child_socket: dict, roll_degrees: float) -> float:
    """How far a child stands from where mate puts it: the largest absolute entry of the difference between the
    frame its socket should have in the world and the frame it has."""
    wanted = np.asarray(parent_world, dtype=np.float64) @ parent_socket["matrix"] @ _roll(roll_degrees) @ FLIP
    return float(np.abs(wanted - np.asarray(child_world, dtype=np.float64) @ child_socket["matrix"]).max())


def roll_terms(parent_world, parent_socket: dict, child_socket: dict, local, w: float, direction) -> tuple[float, float, float]:
    """(A, B, C) with direction . (the child's `local`, in the world) = A cos(roll) + B sin(roll) + C when the child
    is mated on parent_socket at that roll. `local` is in the child's own frame: a point with w 1, an axis with w 0.
    Everything but the roll is held: the parent's world matrix and both sockets."""
    M = np.asarray(parent_world, dtype=np.float64) @ parent_socket["matrix"]
    q = FLIP @ np.linalg.inv(child_socket["matrix"]) @ np.array([*local, w], dtype=np.float64)
    direction = np.asarray(direction, dtype=np.float64)
    e = M[:3, :3].T @ direction
    return (float(e[0] * q[0] + e[1] * q[1]), float(e[1] * q[0] - e[0] * q[1]), float(e[2] * q[2] + w * (direction @ M[:3, 3])))


# The least hypot(A, B) aim_roll solves for: at or below it the axis or the direction lies along the pin, as nearly as
# the scene can say, and no roll turns one toward the other. A scene's matrices and an action's fields are float32
# and a direction read from a report has 6 decimals or fewer, so "along the pin" is never exact: the worst reading
# of the tests for a pin direction through a float32 world, as float32, at 6 and at 4 decimals is 6.2e-05 (the 4
# decimal case); the least aimable case is 0.0175 (a direction 1 degree off the pin). The geometric mean,
# separation 17 each side: a direction within about 0.06 degrees of the pin is refused.
AIM_FLOOR = 1e-3
# How far past the top or bottom of its circle a reach may ask, in metres: such a height is taken as the top or
# bottom, and the residual says how far off the socket stands. A rule, the add-on's HELD: a height typed back from
# the range a refusal names (6 decimals, through a float32 field) is within 6.5e-07 of it in the tests, and float32
# steps 1e-06 for parts within 16 m of the origin. A socket whose circle is this small lies on the pin: no roll
# moves it.
REACH_EDGE = 1e-5


def _wrapped(degrees: float) -> float:
    """An angle in (-180, 180]."""
    return 180.0 - (180.0 - degrees) % 360.0


def aim_roll(parent_world, parent_socket: dict, child_socket: dict, axis, direction) -> tuple[float, float]:
    """(roll in degrees in (-180, 180], the dot it achieves) that turns the child's own `axis` as far toward the
    world `direction` as its pin lets it: roll = atan2(B, A), dot = C + hypot(A, B), for unit vectors. Refuses an
    axis or a direction along the pin (hypot(A, B) at most AIM_FLOOR), which no roll turns."""
    direction = np.asarray(direction, dtype=np.float64)
    direction = direction / np.linalg.norm(direction)
    A, B, C = roll_terms(parent_world, parent_socket, child_socket, axis, 0.0, direction)
    if math.hypot(A, B) <= AIM_FLOOR:
        raise KitError(f"socket {child_socket['name']!r} on parent socket {parent_socket['name']!r}: the axis {tuple(float(v) for v in axis)} of the part "
                       f"or the direction {tuple(round(float(v), 6) for v in direction)} lies along the pin, so no roll turns one toward the other")
    return _wrapped(math.degrees(math.atan2(B, A))), C + math.hypot(A, B)


def reach_roll(parent_world, parent_socket: dict, child_socket: dict, point, direction, height: float, current_roll: float) -> tuple[float, float]:
    """(roll in degrees in (-180, 180], residual |direction . p - height| in metres) that brings the child's own
    `point` to the plane direction . x = height, for a unit direction: atan2(B, A) +- acos((height - C) / hypot(A, B)),
    of the two the one nearer current_roll round the circle (a tie takes the smaller roll). A height up to REACH_EDGE
    past the top or bottom of the circle is taken as the top or bottom. Refuses a height farther out, naming the
    range the point reaches, and a point no roll moves along the direction (it lies on the pin, or the direction
    does)."""
    direction = np.asarray(direction, dtype=np.float64)
    direction = direction / np.linalg.norm(direction)
    A, B, C = roll_terms(parent_world, parent_socket, child_socket, point, 1.0, direction)
    swing, here = math.hypot(A, B), f"socket {child_socket['name']!r} on parent socket {parent_socket['name']!r}"
    if swing <= REACH_EDGE:
        raise KitError(f"{here}: no roll moves the point along {tuple(round(float(v), 6) for v in direction)}: it lies on the pin, or the direction "
                       f"runs along it; it stays at {C:.6f} m")
    if abs(height - C) > swing + REACH_EDGE:
        raise KitError(f"{here}: no roll brings the point to {height:.6f} m along {tuple(round(float(v), 6) for v in direction)}; "
                       f"it reaches {C - swing:.6f} m to {C + swing:.6f} m")
    middle, spread = math.degrees(math.atan2(B, A)), math.degrees(math.acos(max(-1.0, min(1.0, (height - C) / swing))))
    roots = sorted({_wrapped(middle - spread), _wrapped(middle + spread)})
    roll = min(roots, key=lambda root: (round(abs(_wrapped(root - current_roll)), 9), root))
    return roll, abs(A * math.cos(math.radians(roll)) + B * math.sin(math.radians(roll)) + C - height)


def closure_residual(world_a, socket_a: dict, world_b, socket_b: dict) -> float:
    """How far two sockets of two placed parts stand from meeting as a pin: the larger of the largest difference
    between their origins (metres) and the largest entry of the sum of their normals (0 when opposed). Roll is not
    read: a closure is a pin, free about its axis."""
    a = np.asarray(world_a, dtype=np.float64) @ socket_a["matrix"]
    b = np.asarray(world_b, dtype=np.float64) @ socket_b["matrix"]
    return float(max(np.abs(a[:3, 3] - b[:3, 3]).max(), np.abs(a[:3, 2] + b[:3, 2]).max()))


EQUAL, SLACK = 0.01, 1e-9  # 'equal' sizes may differ by 1 percent of the larger; SLACK keeps a size at the limit inside it


def mate_refusal(kit_types: dict, parent_socket: dict, child_socket: dict, child_types: dict | None = None, kits=("the parent's", "the child's")) -> str | None:
    """None when the two sockets may mate, else a sentence naming both: they are of one type, and their sizes
    agree as that type's match says ('equal': within 1 percent of the larger; 'fits': the child at most the parent).
    kit_types is the socketTypes of the parent's kit. For parts of two kits, child_types is the socketTypes of the
    child's and `kits` the two kits' names: socket types are a vocabulary kits share, and the two sockets mate only
    when the child's kit declares the type with the same match."""
    p, c = parent_socket, child_socket
    both = f"socket {c['name']!r} ({c['type']}, size {c['size']:.6g}) and parent socket {p['name']!r} ({p['type']}, size {p['size']:.6g})"
    if p["type"] != c["type"]:
        return f"{both} are of different types"
    if child_types is not None and child_types.get(c["type"], {}).get("match") != kit_types[p["type"]]["match"]:
        theirs = child_types.get(c["type"], {}).get("match")
        return (f"{both}: kit {kits[0]!r} declares socket type {p['type']!r} with match {kit_types[p['type']]['match']!r} and kit {kits[1]!r} "
                f"{'with match ' + repr(theirs) if theirs else 'does not declare it'}; parts of two kits mate by socket types both declare alike")
    if kit_types[p["type"]]["match"] == "equal":
        if abs(p["size"] - c["size"]) > EQUAL * max(p["size"], c["size"]) * (1 + SLACK):
            return f"{both} are {p['type']} sockets, which mate at equal sizes (within 1 percent)"
    elif c["size"] > p["size"] * (1 + SLACK):
        return f"{both} are {p['type']} sockets, where the child fits the parent: it is larger"
    return None


def joint(parent_part: dict, parent_built: Built, parent_socket: str, child_part: dict, child_built: Built, child_socket: str):
    """(parent socket, child socket) of a connection between two built parts, of one kit or of two, by socket name.
    Refuses a name the part has no socket for. Whether the two may mate is mate_refusal's: their socket types decide."""
    found = []
    for part, built, name in ((parent_part, parent_built, parent_socket), (child_part, child_built, child_socket)):
        match = [s for s in built.sockets if s["name"] == name]
        if not match:
            raise KitError(f"kit {part['kit']!r} part {part['name']!r} has no socket {name!r}; its sockets: "
                           f"{', '.join(s['name'] for s in built.sockets) or 'none'}")
        found.append(match[0])
    return found[0], found[1]


def describe(kit: dict, name: str = "") -> dict:
    """The kit's parts (or the one named): params with their bounds, and sockets in the part frame at default params."""
    chosen = [part(kit, name)] if name else list(kit["parts"].values())
    return {"kit": kit["kit"], "doc": kit["doc"], "socketTypes": kit["socketTypes"],
            "parts": [{"name": p["name"], "doc": p["doc"], "params": p["params"],
                       "sockets": socket_rows(build(p).sockets)} for p in chosen]}
