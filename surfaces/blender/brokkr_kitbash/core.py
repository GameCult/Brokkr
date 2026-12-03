"""The kit format: what a kit document may say, and the geometry and socket frames a part and its params produce.

numpy and the standard library only, no Blender: tests/test_kitbash.py runs this file as it is. A kit is data
(kits/<name>.v0.json beside this file: mechanical, the machine parts, and cutters, the parts brokkr_kitbash.cut
places to cut a mesh, each with its recess floor as a socket; and frame, the beams, truss, portal, gusset and wedge
of a chassis). A part is a list of shapes (tube, box, lathe, extrude: a PROFILES section along a polyline through
sweep; and a repeat of one of them, a step apart or turned about an axis) whose numbers may be expressions over the
part's params, and a list of sockets, each a frame on one of the part's flat faces. A lathe profile point may be marked sharp: its ring of edges
is then a crease (Built.sharp). An expression is parsed with ast.parse and walked against a
whitelist; nothing in a kit is ever run as Python.

    kit = load_kit("mechanical")
    built = build(part(kit, "tank"), {"length": 1.2})     # Built: V, faces, counts, smooth, sharp, shell_count, sockets

Two sockets mate through mate (the child's matrix under its parent), mate_refusal (what may mate) and residual
(how far a placed child stands from its mate). Socket types are a vocabulary kits share: parts of two kits mate when
both kits declare the socket's type with the same match rule. surface_frame is the frame a cutter takes where a ray
met a surface. closure_residual is how far two sockets stand from meeting as a pin,
whatever the roll: what closes a loop the tree of connections cannot state.

PROFILES are the seven sections (I, C, T, L, box, wedge, gusset) and sweep takes an outline along a polyline with
mitred joints: an extrude shape is the two together, and so is a longeron or a post of the structure under an armor
cage, which is built, not kit parts: band is the rib beside a section in its plane,
offset and clipped so that it follows a crease instead of folding in it (away, the distance to a polyline, is what
clips it), inset is the step that offsets a mesh inward by its own faces (the surface a rib's edge is cut from), crossings
finds where a section line meets a half-plane, resample fills a section's points in, and spans
says which runs of a section keep their frame where the plate over them is open. brokkr_kitbash.ribs is the bpy
around them.

An armor shell is a loft, not a kit part: sheet turns a shell description (rings of points, crease runs along ring
and column edges, a rim weight, a mirror in x) into a quad cage wound by a stated rule and the creases a subdivision
surface keeps on it. brokkr_kitbash.shell is the bpy around it.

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
          "extrude": (("section", "w", "h", "t", "path", "up"), ("loop",) + PLACED),
          "repeat": (("count", "of"), ("step", "around", "center"))}
SEGMENTS = (3, 128)
PATH = 64  # the most points an extrude's path may list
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
    if kind == "extrude":
        section, path = shape["section"], shape["path"]
        if not isinstance(section, str) or section not in PROFILES:
            raise KitError(f"{where} section: {section!r} is not one of {', '.join(PROFILES)}")
        if not isinstance(shape.get("loop", False), bool):
            raise KitError(f"{where} loop must be true or false")
        made["section"], made["loop"] = section, shape.get("loop", False)
        for key in ("w", "h", "t"):
            made[key] = parse(shape[key], names, f"{where} {key}")
        least = 3 if made["loop"] else 2
        if not isinstance(path, list) or not least <= len(path) <= PATH:
            raise KitError(f"{where} path must be an array of {least} to {PATH} [x, y, z] points{' (it is a loop)' if made['loop'] else ''}")
        made["path"] = [_vector(point, names, f"{where} path[{i}]") for i, point in enumerate(path)]
        ups = shape["up"]
        if isinstance(ups, list) and ups and all(isinstance(up, list) for up in ups):  # one up for each path point
            if len(ups) != len(path):
                raise KitError(f"{where} up lists {len(ups)} vectors for a path of {len(path)} points: give one [x, y, z] or one for each point")
            made["up"] = [_vector(up, names, f"{where} up[{i}]") for i, up in enumerate(ups)]
        else:
            made["up"] = [_vector(ups, names, f"{where} up")]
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
        _keys(entry, where, ("match", "doc"), ("dof",))
        if entry["match"] not in ("equal", "fits"):
            raise KitError(f"{where}: match must be 'equal' or 'fits'")
        if "dof" in entry and entry["dof"] not in DOFS:
            raise KitError(f"{where}: dof must be 'revolute' or 'prismatic' (a type that states none is rigid)")
        types[name] = {"match": entry["match"], "doc": _text(entry["doc"], f"{where} doc"), **({"dof": entry["dof"]} if "dof" in entry else {})}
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


def _extrude(shape: dict, env):
    """A PROFILES section swept along the path: profile and sweep own the geometry (the outline's x is up cross the
    path's tangent, its y is up taken off the tangent, the joints are mitred), and what either refuses is refused
    here under the shape's name. `up` is one vector for the whole path or one for each point, as sweep takes them.
    Every face is flat."""
    size = [shape[key].value(env) for key in ("w", "h", "t")]
    path = [[e.value(env) for e in point] for point in shape["path"]]
    ups = [[e.value(env) for e in up] for up in shape["up"]]
    try:
        swept = sweep(path, profile(shape["section"], *size), ups[0] if len(ups) == 1 else ups, shape["loop"])
    except KitError as error:
        raise KitError(f"{shape['where']}: {error}") from None
    return swept.V, swept.faces, swept.counts, swept.smooth, NO_SHARP


def _placed(shape: dict, env):
    V, faces, counts, smooth, sharp = {"tube": _tube, "box": _box, "lathe": _lathe, "extrude": _extrude}[shape["shape"]](shape, env)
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


# --- structure: sections swept along paths --------------------------------------------------------------------

PROFILES = {  # (w, h, t) -> the outline, counter-clockwise in (x across, y along up): flange width, height, wall
    # (a wedge's t is its front height and a gusset's the flat that cuts each acute tip square)
    "I": lambda w, h, t: [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, -h / 2 + t), (t / 2, -h / 2 + t), (t / 2, h / 2 - t), (w / 2, h / 2 - t),
                          (w / 2, h / 2), (-w / 2, h / 2), (-w / 2, h / 2 - t), (-t / 2, h / 2 - t), (-t / 2, -h / 2 + t), (-w / 2, -h / 2 + t)],
    "C": lambda w, h, t: [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, -h / 2 + t), (-w / 2 + t, -h / 2 + t), (-w / 2 + t, h / 2 - t), (w / 2, h / 2 - t),
                          (w / 2, h / 2), (-w / 2, h / 2)],
    "T": lambda w, h, t: [(-t / 2, -h / 2), (t / 2, -h / 2), (t / 2, h / 2 - t), (w / 2, h / 2 - t), (w / 2, h / 2), (-w / 2, h / 2), (-w / 2, h / 2 - t), (-t / 2, h / 2 - t)],
    "L": lambda w, h, t: [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, -h / 2 + t), (-w / 2 + t, -h / 2 + t), (-w / 2 + t, h / 2), (-w / 2, h / 2)],
    "box": lambda w, h, t: [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)],
    "wedge": lambda w, h, t: [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, -h / 2 + t), (-w / 2, h / 2)],
    "gusset": lambda w, h, t: [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, -h / 2 + t), (-w / 2 + t, h / 2), (-w / 2, h / 2)],
}
TURN_LIMIT = 150.0  # degrees a swept path may turn at one point: past it a mitre runs 3.9 times the section's width


def profile(kind: str, w: float, h: float, t: float) -> np.ndarray:
    """PROFILES[kind] at a width, height and wall, as an (M, 2) array. Refuses a kind PROFILES does not have, a size
    that is not above 0, and a wall that leaves no section: as wide as the flange, or as thick as the height its
    flanges share (two on an I and a C, one on a T and an L). A box has no wall. A wedge is a right trapezoid, base w,
    back height h and front height t, under h; a gusset a right triangle on legs w and h whose two acute tips are cut
    square by a flat t long, under half the shorter leg."""
    if kind not in PROFILES:
        raise KitError(f"profile {kind!r} is not one of {', '.join(PROFILES)}")
    limit = h if kind == "wedge" else min(w, h) / 2 if kind == "gusset" else min(w, h / 2 if kind in ("I", "C") else h)
    if not all(finite(v) and v > 0 for v in (w, h, t)) or (kind != "box" and not t < limit):
        raise KitError(f"profile {kind!r} of width {w}, height {h}, wall {t}: every size must be above 0 and the wall under {limit:.6g}")
    return np.array(PROFILES[kind](w, h, t), dtype=np.float64)


def circle(r: float, segments: int) -> np.ndarray:
    """A regular polygon of `segments` corners on radius r, counter-clockwise from +x: a rod's or a hole's outline."""
    if not (finite(r) and r > 0) or not SEGMENTS[0] <= segments <= SEGMENTS[1]:
        raise KitError(f"circle of radius {r} and {segments} segments: the radius must be above 0 and the segments {SEGMENTS[0]} to {SEGMENTS[1]}")
    angle = 2.0 * math.pi * np.arange(segments) / segments
    return np.stack([r * np.cos(angle), r * np.sin(angle)], axis=1)


class Swept(NamedTuple):
    """Closed shells that are no kit part: the five fields of a Built that a mesh is written from. Every face flat."""
    V: np.ndarray
    faces: np.ndarray
    counts: np.ndarray
    smooth: np.ndarray
    sharp: np.ndarray


def joined(shells: list) -> Swept:
    """Several Swept as one, in order: shells beside each other, sharing no vertex."""
    offsets = np.cumsum([0] + [len(s.V) for s in shells[:-1]])
    return Swept(V=np.vstack([s.V for s in shells] or [np.zeros((0, 3))]).astype(np.float64),
                 faces=np.concatenate([s.faces + o for s, o in zip(shells, offsets)] or [np.zeros(0)]).astype(np.int32),
                 counts=np.concatenate([s.counts for s in shells] or [np.zeros(0)]).astype(np.int32),
                 smooth=np.concatenate([s.smooth for s in shells] or [np.zeros(0)]).astype(bool),
                 sharp=np.concatenate([s.sharp + o for s, o in zip(shells, offsets)] or [NO_SHARP]).astype(np.int32))


def sweep(path, outline, ups, closed: bool = False) -> Swept:
    """A closed 2D outline (counter-clockwise in x across, y up) swept along a polyline: one closed shell, wound
    outward. At each path point the outline stands in the plane that bisects the turn: t is the unit bisector
    tangent, y the unit projection of that point's up off t, x = y cross t (surface_frame's handedness, with t as its
    z). The joint is mitred: the outline's component in the plane of the turn is stretched by 1 / cos(half the
    turn), so the section keeps its size on both sides of a corner. Quads join ring to ring; an open path is capped
    by the outline as an n-gon at each end. `ups` is one vector or one per point.

    Refuses, naming the point's index: fewer than 2 points (3 when closed), a segment shorter than 1e-9, a turn over
    TURN_LIMIT, an up along the tangent, and a fold: an outline point whose step from one ring to the next runs
    against the path's own segment there (the path turns tighter than the outline is wide on the inside)."""
    path, outline, ups = np.asarray(path, dtype=np.float64), np.asarray(outline, dtype=np.float64), np.asarray(ups, dtype=np.float64)
    count, m = len(path), len(outline)
    if path.ndim != 2 or path.shape[1] != 3 or count < (3 if closed else 2) or not np.isfinite(path).all():
        raise KitError(f"a swept path needs {'3 points when closed' if closed else '2 points'} of three finite numbers; it has {count}")
    if outline.ndim != 2 or outline.shape[1] != 2 or m < 3 or not np.isfinite(outline).all():
        raise KitError("a swept outline is 3 or more points of two finite numbers")
    ups = np.broadcast_to(ups, (count, 3)) if ups.shape == (3,) else ups
    if ups.shape != (count, 3) or not np.isfinite(ups).all():
        raise KitError(f"a sweep takes one up or one for each of its {count} points")
    steps = (np.roll(path, -1, axis=0) - path)[:count if closed else count - 1]
    lengths = np.linalg.norm(steps, axis=1)
    if (lengths < 1e-9).any():
        raise KitError(f"path point {int(np.argmax(lengths < 1e-9))}: the segment from it is shorter than 1e-9")
    along = steps / lengths[:, None]
    before = np.roll(along, 1, axis=0) if closed else np.vstack([along[:1], along])    # the segment into each point
    after = along if closed else np.vstack([along, along[-1:]])                         # and the one out of it
    cosine = np.clip(np.einsum("ij,ij->i", before, after), -1.0, 1.0)
    turned = np.degrees(np.arccos(cosine))
    if (turned > TURN_LIMIT).any():
        index = int(np.argmax(turned > TURN_LIMIT))
        raise KitError(f"path point {index}: the path turns {turned[index]:.1f} degrees there, over {TURN_LIMIT:g}")
    tangent = before + after
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    y = ups - tangent * np.einsum("ij,ij->i", ups, tangent)[:, None]
    flat = np.linalg.norm(y, axis=1)
    if not (flat > 1e-6 * np.linalg.norm(ups, axis=1)).all():
        index = int(np.argmin(flat > 1e-6 * np.linalg.norm(ups, axis=1)))
        raise KitError(f"path point {index}: up {ups[index].tolist()} runs along the path there (or is zero): give an up that crosses it")
    y /= flat[:, None]
    x = np.cross(y, tangent)
    offsets = outline[None, :, 0, None] * x[:, None, :] + outline[None, :, 1, None] * y[:, None, :]          # (count, m, 3)
    bend = after - before                                                                                     # in the turn's plane, across the bisector tangent
    size = np.linalg.norm(bend, axis=1)
    bend = np.divide(bend, size[:, None], out=np.zeros_like(bend), where=size[:, None] > 1e-12)
    stretch = 1.0 / np.sqrt((1.0 + cosine) / 2.0) - 1.0                                                       # 1 / cos(half the turn) - 1
    offsets = offsets + (stretch[:, None] * np.einsum("imk,ik->im", offsets, bend))[:, :, None] * bend[:, None, :]
    V = path[:, None, :] + offsets
    forward = np.einsum("imk,ik->im", (np.roll(V, -1, axis=0) - V)[:len(steps)], steps)
    if (forward <= 0).any():
        index = int(np.argmax((forward <= 0).any(axis=1)))
        raise KitError(f"path point {index}: the section folds there: the path turns tighter than the outline reaches on the inside of the turn")
    ring = np.arange(m)
    quads = [np.stack([i * m + ring, i * m + (ring + 1) % m, j * m + (ring + 1) % m, j * m + ring], axis=1) for i, j in
             ((i, (i + 1) % count) for i in range(len(steps)))]
    faces, counts = [np.concatenate(quads).ravel()], [np.full(len(steps) * m, 4)]
    if not closed:  # the first cap looks back along the path, the last along it
        faces += [ring[::-1], (count - 1) * m + ring]
        counts += [np.array([m, m])]
    counts = np.concatenate(counts).astype(np.int32)
    return Swept(V=V.reshape(-1, 3), faces=np.concatenate(faces).astype(np.int32), counts=counts, smooth=np.zeros(len(counts), dtype=bool), sharp=NO_SHARP.astype(np.int32))


def crossings(points, closed: bool, origin, axis, toward) -> list:
    """Where a polyline crosses a half-plane: the half of the plane through `origin` that holds `axis` and `toward`,
    on toward's side of the line (origin, axis). [(segment index, point)], ordered along the axis: the points are the
    same wherever the chain starts and whichever way it runs. A vertex on the plane counts for one of its two
    segments. Refuses an axis of no length and a toward along it."""
    points, origin, axis, toward = (np.asarray(v, dtype=np.float64) for v in (points, origin, axis, toward))
    if not np.linalg.norm(axis) > 0:
        raise KitError(f"axis {axis.tolist()} has no direction")
    axis = axis / np.linalg.norm(axis)
    side = toward - axis * (toward @ axis)
    if not np.linalg.norm(side) > 1e-6 * np.linalg.norm(toward) or not np.linalg.norm(side) > 0:
        raise KitError(f"toward {toward.tolist()} runs along the axis {np.round(axis, 6).tolist()} (or is zero): give a toward that crosses it")
    side = side / np.linalg.norm(side)
    normal = np.cross(axis, side)
    height = (points - origin) @ normal
    found = []
    for i in range(len(points) if closed else len(points) - 1):
        j = (i + 1) % len(points)
        if (height[i] < 0) != (height[j] < 0):
            point = points[i] + (points[j] - points[i]) * (height[i] / (height[i] - height[j]))
            if (point - origin) @ side > 0:
                found.append((i, point))
    return sorted(found, key=lambda hit: (float((hit[1] - origin) @ axis), float((hit[1] - origin) @ side)))


def resample(points, closed: bool, step: float) -> np.ndarray:
    """A polyline's own points with more between them, evenly along each segment, so that none stands over `step`
    from the next. A corner stays a corner: points spaced along the arc instead would cut each corner into two, a
    step apart, and a band beside the section would be clipped at both. A segment shorter than 1e-7 is dropped with its
    first point. An open polyline keeps both ends; a closed one starts at its first point."""
    points = np.asarray(points, dtype=np.float64)
    if not (finite(step) and step > 0) or len(points) < 2:
        raise KitError(f"resample needs 2 or more points and a step above 0; got {len(points)} and {step}")
    loop = np.vstack([points, points[:1]]) if closed else points
    lengths = np.linalg.norm(np.diff(loop, axis=0), axis=1)
    if not lengths.sum() > 0:
        raise KitError("resample: the polyline has no length")
    made = [loop[i] + (loop[i + 1] - loop[i]) * (k / pieces) for i, length in enumerate(lengths) if length >= 1e-7
            for pieces in (max(1, int(math.ceil(length / step - 1e-9))),) for k in range(pieces)]
    return np.array(made if closed else made + [loop[-1]])


INSET_RANK = 2.5e-3  # of a vertex's face normals, as eigenvalues of their sum of squares: a direction they span by under 0.05 of the widest is not solved for


def inset(V, faces) -> np.ndarray:
    """For each vertex of a mesh, the step that takes it one unit behind the plane of every face it is a corner of,
    against the faces' normals (a face's normal is its winding's, counter-clockwise seen from outside): the mitre of
    those planes moved in by 1. `V + d * inset(V, faces)`, with the same faces, is the surface offset inward by d. A
    flat or smooth vertex steps along its normal; a crease's or a corner's steps to where its faces' offsets meet,
    exactly where they meet in a point or a line. Where no step holds every face's distance (four faces that do not
    share a point), the least-squares step is lengthened until the nearest face's plane stands 1 off: further than
    asked from the others, never nearer. `faces` is a list of index tuples. A vertex of no face, or of faces that
    fold back on each other, steps nowhere."""
    V = np.asarray(V, dtype=np.float64).reshape(-1, 3)
    corners = np.fromiter((v for face in faces for v in face), dtype=np.int64)
    counts = np.fromiter((len(face) for face in faces), dtype=np.int64, count=len(faces))
    owner, first = np.repeat(np.arange(len(faces)), counts), np.concatenate([[0], np.cumsum(counts)[:-1]])
    ahead = np.arange(len(corners)) + 1
    ahead[first + counts - 1] = first                                                   # the next corner round each face
    normals = np.zeros((len(faces), 3))
    np.add.at(normals, owner, np.cross(V[corners], V[corners[ahead]]))                  # Newell: twice the face's area along its normal
    size = np.linalg.norm(normals, axis=1)
    normals = normals / np.maximum(size, 1e-300)[:, None]
    n = normals[owner] * (size[owner] > 0)[:, None]                                     # a corner's face normal; a face of no area asks nothing
    squares, wanted = np.zeros((len(V), 3, 3)), np.zeros((len(V), 3))
    np.add.at(squares, corners, n[:, :, None] * n[:, None, :])
    np.add.at(wanted, corners, -n)
    step = np.einsum("vij,vj->vi", np.linalg.pinv(squares, rcond=INSET_RANK, hermitian=True), wanted)
    behind = np.full(len(V), np.inf)
    np.minimum.at(behind, corners, np.where(size[owner] > 0, -np.einsum("ij,ij->i", n, step[corners]), np.inf))  # how far behind its nearest face's plane the step ends
    held = np.isfinite(behind) & (behind > 1e-6)
    return np.where(held[:, None], step / np.where(held, behind, 1.0)[:, None], 0.0)


AWAY_SPAN = 64  # points, and segments, that away takes at a time: a block of points skips the blocks of segments too far off to matter


def away(points, chain, closed: bool, less=0.0, limit: float = math.inf) -> np.ndarray:
    """How far each point stands from a polyline: its least distance to any segment. With `less`, one length for
    each segment, the least over the segments of the distance less that segment's length: 0 or more where the point
    stands at least each segment's own length off it. A value over `limit` is not looked for and comes back as
    `limit`: with one, a long polyline costs each point the segments near it and not all of them (the three edges
    of a band on 20000 points: about 60 s without; the whole band 0.7 s with a limit of 0)."""
    points, chain = np.asarray(points, dtype=np.float64).reshape(-1, 3), np.asarray(chain, dtype=np.float64)
    a, b = (chain, np.roll(chain, -1, axis=0)) if closed else (chain[:-1], chain[1:])
    ab = b - a
    square, less = np.maximum(np.einsum("ij,ij->i", ab, ab), 1e-300), np.broadcast_to(np.asarray(less, dtype=np.float64), (len(a),))
    starts = np.arange(0, len(a), AWAY_SPAN)
    low, high = (np.array([side(np.vstack([a[j:j + AWAY_SPAN], b[j:j + AWAY_SPAN]]), axis=0) for j in starts]) for side in (np.min, np.max))  # each block of segments' box
    most = np.maximum.reduceat(less, starts)
    least = np.full(len(points), float(limit))
    for first in range(0, len(points), AWAY_SPAN):
        block = points[first:first + AWAY_SPAN]
        apart = np.linalg.norm(np.maximum(0.0, np.maximum(low - block.max(axis=0), block.min(axis=0) - high)), axis=1) - most  # no segment of a block reads under this
        near = np.concatenate([np.arange(j, min(j + AWAY_SPAN, len(a))) for j in starts[apart <= limit]] or [np.zeros(0, dtype=np.int64)])
        if len(near):
            offset = block[:, None, :] - a[near][None]
            offset = offset - np.clip(np.einsum("ksj,sj->ks", offset, ab[near]) / square[near], 0.0, 1.0)[:, :, None] * ab[near][None]
            least[first:first + AWAY_SPAN] = np.minimum(least[first:first + AWAY_SPAN], (np.sqrt(np.einsum("ksj,ksj->ks", offset, offset)) - less[near][None]).min(axis=1))
    return least


class Band(NamedTuple):
    """A band beside a polyline, as one closed shell, and the lines a frame is hung on it by."""
    shell: Swept
    outer: np.ndarray   # the band's edge next to the polyline
    inner: np.ndarray   # its far edge
    centre: np.ndarray  # the line midway between them: the polyline offset by back + depth / 2, clipped as the edges are
    at: np.ndarray      # for each point of centre, the index of the polyline's point it is offset from


def band(points, closed: bool, normal, inward, back, depth: float, thickness: float) -> Band:
    """The band beside a polyline that lies in a plane: everything in that plane, on the side `inward` points to,
    that stands from back to back + depth off the polyline, `thickness` across the plane; one closed shell, wound
    outward. `normal` is the plane's unit normal; `inward` (one in-plane vector for each point) only says which
    side; `back` is one distance, or one for each segment.

    Each edge is the polyline offset and then clipped, as a polygon offset is. A point's offset stands where its two
    segments' offset lines meet, a mitre; where their distances differ and the lines meet beside one segment but
    past the end of the other (two segments that are nearly one line), it stands the greater distance off both. An
    offset point that stands nearer any segment than that segment's own distance is left out, and its neighbours
    close the edge there. So inside a turn tighter than the band reaches the far edge cuts the corner, and the band
    narrows instead of folding; between two kept points the cut is a chord, which leaves the true corner out by
    less than the points' spacing. Points along a straight run with nothing clipped beside them are left out too:
    they add no shape.

    Refuses, naming the point: fewer than 2 points (3 when closed), a segment shorter than 1e-9, a turn over
    TURN_LIMIT; and a polyline that leaves an edge fewer than 2 points (3 when closed): it closes in on itself
    nearer than the band reaches, everywhere."""
    P, normal, inward, back = (np.asarray(v, dtype=np.float64) for v in (points, normal, inward, back))
    count, least = len(P), 3 if closed else 2
    if P.ndim != 2 or P.shape[1] != 3 or count < least or inward.shape != P.shape or back.shape not in ((), (count if closed else count - 1,)) or not (
            np.isfinite(P).all() and np.isfinite(back).all() and (back >= 0).all() and depth > 0 and thickness > 0):
        raise KitError(f"a band needs {least} points of three finite numbers, an inward for each, one distance of 0 or more or one for each segment, and a depth and thickness above 0; it has {count} points")
    back = np.broadcast_to(back, (count if closed else count - 1,))
    steps = (np.roll(P, -1, axis=0) - P)[:count if closed else count - 1]
    lengths = np.linalg.norm(steps, axis=1)
    if (lengths < 1e-9).any():
        raise KitError(f"path point {int(np.argmax(lengths < 1e-9))}: the segment from it is shorter than 1e-9")
    along = steps / lengths[:, None]
    aside = np.cross(normal, along)                                                   # each segment's in-plane normal
    into = lambda of: (np.roll(of, 1, axis=0), of) if closed else (np.concatenate([of[:1], of]), np.concatenate([of, of[-1:]]))  # noqa: E731  a point's segment before and after
    (before, after), (arriving, leaving) = into(aside), into(along)
    cosine = np.clip(np.einsum("ij,ij->i", before, after), -1.0, 1.0)
    if (cosine < math.cos(math.radians(TURN_LIMIT))).any():
        index = int(np.argmax(cosine < math.cos(math.radians(TURN_LIMIT))))
        raise KitError(f"path point {index}: the path turns {math.degrees(math.acos(cosine[index])):.1f} degrees there, over {TURN_LIMIT:g}")
    side = 1.0 if np.einsum("ij,ij->", before + after, inward) > 0 else -1.0
    square = np.maximum(1.0 - cosine ** 2, 1e-18)
    edges, valid, uneven = [], [], np.zeros(count, dtype=bool)
    for further in (0.0, depth, depth / 2.0):
        first, second = into(back + further)
        even = (np.maximum(first, second) / (1.0 + cosine))[:, None] * (before + after)   # the greater distance off both segments
        met = ((first - cosine * second) / square)[:, None] * before + ((second - cosine * first) / square)[:, None] * after  # first off one, second off the other
        mitred = (first != second) & (np.einsum("ij,ij->i", met, arriving) * np.einsum("ij,ij->i", met, leaving) <= 0.0)  # beside both segments, or past the ends of both
        edges.append(P + side * np.where(mitred[:, None], met, even))
        valid.append(away(edges[-1], P, closed, back + further, limit=0.0) >= -1e-6 * np.maximum(first, second) - 1e-9)
        uneven |= first != second
    turns = (cosine < 1.0 - 1e-12) | uneven
    if not closed:
        turns[[0, -1]] = True
    state = valid[0] * 4 + valid[1] * 2 + valid[2]
    changes = (state != np.roll(state, 1)) | (state != np.roll(state, -1))
    if not closed:
        changes[0], changes[-1] = state[0] != state[1], state[-1] != state[-2]
    kept = np.flatnonzero((turns | changes) & (valid[0] | valid[1]))
    reached = np.concatenate([[0.0], np.cumsum(lengths)])
    lines, maps = [], []
    for edge, ok in zip(edges, valid):                                                 # a clipped point takes the nearest kept one along the polyline
        own = kept[ok[kept]]
        if len(own) < least:
            raise KitError(f"path point {int(np.argmin(valid[1]))}: the section leaves a rib no room: it turns or closes in tighter than the rib reaches")
        apart = np.linalg.norm(np.diff(edge[own], axis=0), axis=1) > 1e-9                # a point clipped exactly onto its neighbour is that neighbour
        own = own[np.concatenate([[True], apart])]
        if closed and np.linalg.norm(edge[own[0]] - edge[own[-1]]) <= 1e-9:
            own = own[:-1]
        after = np.searchsorted(reached[own], reached[kept])                            # the kept point of this edge at or after each kept point, and the one before
        pair = np.stack([after - 1, after]) % len(own) if closed else np.clip(np.stack([after - 1, after]), 0, len(own) - 1)
        gap = np.abs(reached[own][pair] - reached[kept][None, :])
        lines.append((edge[own], own))
        maps.append(pair[np.argmin(np.minimum(gap, reached[-1] - gap) if closed else gap, axis=0), np.arange(len(kept))])
    ((outer, _), (inner, _), (centre, at)), (to_outer, to_inner, _) = lines, maps
    half = normal * thickness / 2.0
    A, B = len(outer), len(inner)                                                      # vertices: outer low, outer high, inner low, inner high
    faces = []
    for i, j in [(k, k + 1) for k in range(len(kept) - 1)] + ([(len(kept) - 1, 0)] if closed else []):
        a0, a1, b0, b1 = to_outer[i], to_outer[j], 2 * A + to_inner[i], 2 * A + to_inner[j]
        if a0 != a1:
            faces.append((a0, a1, A + a1, A + a0))
        if b0 != b1:
            faces.append((b0, B + b0, B + b1, b1))
        cap = ([a0] if a0 == a1 else [a0, a1]) + ([b1] if b0 == b1 else [b1, b0])
        if len(cap) > 2:
            faces.append(tuple(A + v if v < 2 * A else B + v for v in cap))
            faces.append(tuple(cap[::-1]))
    if not closed:
        faces.append((to_outer[0], A + to_outer[0], 2 * A + B + to_inner[0], 2 * A + to_inner[0]))
        faces.append((to_outer[-1], 2 * A + to_inner[-1], 2 * A + B + to_inner[-1], A + to_outer[-1]))
    if side < 0:
        faces = [face[::-1] for face in faces]
    counts = np.array([len(face) for face in faces], dtype=np.int32)
    shell = Swept(V=np.vstack([outer - half, outer + half, inner - half, inner + half]), faces=np.concatenate(faces).astype(np.int32), counts=counts,
                  smooth=np.zeros(len(counts), dtype=bool), sharp=NO_SHARP.astype(np.int32))
    return Band(shell=shell, outer=outer, inner=inner, centre=centre, at=at)


def spans(flags, lengths, closed: bool, bridge: float, clearance: float) -> list:
    """The runs of a chain that keep their frame, as arrays of point indices in chain order. flags[i] says point i is
    open (no plate over it); lengths[i] is the segment from point i to the next (N of them when closed, N - 1 when
    not). An open run is as long as the chain between the kept points either side of it: one shorter than `bridge`
    is closed (a panel break: the frame runs behind it); beside any other, the kept points nearer than `clearance`
    are dropped. A run of fewer than 2 points is none. A closed chain's run may cross its start; with nothing open
    its one run is every point, and only then is the run itself closed."""
    flags, lengths = np.array(flags, dtype=bool), np.asarray(lengths, dtype=np.float64)
    count = len(flags)
    if len(lengths) != (count if closed else count - 1):
        raise KitError(f"spans: {count} points {'closed' if closed else 'open'} have {count if closed else count - 1} segments, not {len(lengths)}")

    def runs(wanted):
        """Maximal runs of flags == wanted as (first, length in points), a closed chain's run across its start as one."""
        found, i = [], 0
        while i < count:
            if flags[i] == wanted:
                j = i
                while j + 1 < count and flags[j + 1] == wanted:
                    j += 1
                found.append([i, j - i + 1])
                i = j + 1
            else:
                i += 1
        if closed and len(found) > 1 and found[0][0] == 0 and found[-1][0] + found[-1][1] == count:
            found[0] = [found[-1][0], found[-1][1] + found[0][1]]
            found.pop()
        return found

    def arc(first, segments):
        return float(sum(lengths[(first + k) % len(lengths)] for k in range(segments)))

    if flags.all():
        return []
    for first, size in runs(True):
        inside = closed or (first > 0 and first + size < count)  # an open chain's own end is not a break to bridge
        if inside and arc((first - 1) % count, size + 1) < bridge:
            flags[[(first + k) % count for k in range(size)]] = False
    if not flags.any():
        return [np.arange(count)]
    kept = []
    for first, size in runs(False):
        indices = [(first + k) % count for k in range(size)]
        cut_before, cut_after = closed or first > 0, closed or first + size < count
        along = np.concatenate([[0.0], np.cumsum([lengths[i % len(lengths)] for i in indices[:-1]])]) if size > 1 else np.zeros(1)
        keep = [k for k in range(size) if (not cut_before or along[k] >= clearance) and (not cut_after or along[-1] - along[k] >= clearance)]
        if len(keep) >= 2:
            kept.append(np.array([indices[k] for k in keep]))
    return kept


# --- shells: a cage (a loft of rings, or free) and its creases --------------------------------------------------

SHEET_LIMIT = 64  # rings in a sheet, and authored points in a ring
SHEET_AREA = 1e-8  # square metres: a cage quad under this is a collapsed corner
MIRROR_EPS = 1e-6  # metres a mirrored ring's point 0 may stand off x = 0, and any of its points behind it
SEAM_REL = 5e-3  # of a mirrored free cage's largest authored extent: a vertex that near x = 0 is on the seam, snapped to 0 and shared
CAGE_VERTS = 256  # authored vertices in a free cage
SHEET_KEYS = ("closed", "mirror", "creases", "rim", "flip")
CAGE_KEYS = ("creases", "corners", "poles", "mirror", "rim", "flip")


class Sheet(NamedTuple):
    """A shell's cage, in the shell's frame, metres: the five fields a mesh is written from (faces of 3 or 4 sides,
    shaded smooth, no sharp edge) and what a subdivision surface creases. creases is an (E, 2) array of vertex index
    pairs with weights (E,) in (0, 1]; corners (K,) are vertex indices with corner_weights (K,) in (0, 1]. On a loft
    vertex i * points + j is ring i's point j, of rings rings of points points (2C - 1 when mirrored); on a free
    cage rings and points are None, the authored vertices keep their indices and a mirror's reflections follow them.
    poles (P,) are the cage's vertices of irregular valence, as built; triangles is how many faces have 3 sides.
    boundary is the Subdivision's Boundary Smooth, by Blender's name: PRESERVE_CORNERS on a loft (a boundary vertex
    of two edges stays a corner), ALL on a free cage (the boundary is smoothed through it unless a corner pins it),
    which is how a cage modelled by hand is set. mirror_of (V,) is, per vertex, the authored vertex it reflects
    across x = 0, or itself: an authored vertex, one on the mirror plane, every vertex of a sheet not mirrored."""
    V: np.ndarray
    faces: np.ndarray
    counts: np.ndarray
    smooth: np.ndarray
    sharp: np.ndarray
    creases: np.ndarray
    weights: np.ndarray
    corners: np.ndarray
    corner_weights: np.ndarray
    rings: int | None
    points: int | None
    poles: np.ndarray
    triangles: int
    boundary: str
    mirror_of: np.ndarray


def _index(value: Any, where: str, least: int, most: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not least <= value <= most:
        raise KitError(f"{where} must be a whole number from {least} to {most}, not {value!r}")
    return value


def _weight(value: Any, where: str) -> float:
    if not finite(value) or not 0.0 <= value <= 1.0:
        raise KitError(f"{where} must be a number from 0 to 1, not {value!r}")
    return float(value)


def sheet(document: Any) -> Sheet:
    """The cage of a shell description, in one of two forms: a loft {rings, closed, mirror, creases, rim, flip}, or
    a free cage {verts, faces, creases, corners, poles, mirror, rim, flip} (see _cage). Exactly one of rings, verts.

    rings: 2 to 64 rings of 2 to 64 [x, y, z] points, equal counts. Quad (i, j) is P[i][j], P[i][j+1], P[i+1][j+1],
    P[i+1][j], so its normal (P[i][j+1] - P[i][j]) x (P[i+1][j] - P[i][j]) faces out: seen from outside, a ring's
    points run left to right and the rings run upward. flip reverses every face. closed joins each ring's last
    point to its first. mirror: each ring is authored from its point 0 on x = 0 toward +x and becomes its mirrored
    points in reverse, then itself (2C - 1 points); a crease names authored indices and lands on both halves.

    creases: {ring, from, to, weight} creases ring's edges from point `from` to point `to` (on a closed ring `to`
    may be the count: the edge back to point 0); {column, from, to, weight} a column's edges from ring `from` to
    ring `to`; {point: [ring, point], weight} one vertex. rim is the weight of every boundary edge no run names.
    An edge has one weight: two runs that give it different ones are refused."""
    if isinstance(document, dict) and ("rings" in document) == ("verts" in document):
        raise KitError("sheet states both rings and verts: a sheet is a loft of rings or a free cage of verts and faces, one of them" if "rings" in document else
                       "sheet lacks 'rings' and 'verts': a sheet is a loft of rings or a free cage of verts and faces")
    if isinstance(document, dict) and "verts" in document:
        return _cage(document)
    _keys(document, "sheet", ("rings",), SHEET_KEYS)
    flags = {}
    for key in ("closed", "mirror", "flip"):
        flags[key] = document.get(key, False)
        if not isinstance(flags[key], bool):
            raise KitError(f"sheet.{key} must be true or false, not {flags[key]!r}")
    closed, mirror, flip = flags["closed"], flags["mirror"], flags["flip"]
    if mirror and closed:
        raise KitError("sheet.mirror with sheet.closed: a mirrored ring runs from -x to +x and has two ends; state one of them")
    rim = _weight(document.get("rim", 1.0), "sheet.rim")
    rings = document["rings"]
    if not isinstance(rings, list) or not 2 <= len(rings) <= SHEET_LIMIT:
        raise KitError(f"sheet.rings must be 2 to {SHEET_LIMIT} rings, not {len(rings) if isinstance(rings, list) else rings!r}")
    for i, ring in enumerate(rings):
        if not isinstance(ring, list) or not 2 <= len(ring) <= SHEET_LIMIT:
            raise KitError(f"sheet.rings[{i}] must be 2 to {SHEET_LIMIT} points, not {len(ring) if isinstance(ring, list) else ring!r}")
        if len(ring) != len(rings[0]):
            raise KitError(f"sheet.rings[{i}] has {len(ring)} points and sheet.rings[0] has {len(rings[0])}: a loft's rings have equal counts")
        for j, point in enumerate(ring):
            if not isinstance(point, list) or len(point) != 3 or not all(finite(v) for v in point):
                raise KitError(f"sheet.rings[{i}][{j}] must be three finite numbers [x, y, z]")
    P = np.array(rings, dtype=np.float64)
    R, C = P.shape[:2]
    if mirror:
        for i in range(R):
            if abs(P[i, 0, 0]) > MIRROR_EPS:
                raise KitError(f"sheet.rings[{i}][0] has x = {P[i, 0, 0]:.6g}: a mirrored ring starts on x = 0")
            for j in range(C):
                if P[i, j, 0] < -MIRROR_EPS:
                    raise KitError(f"sheet.rings[{i}][{j}] has x = {P[i, j, 0]:.6g}: a mirrored ring is authored on the +x side")
        P[:, 0, 0] = 0.0
        P = np.concatenate([P[:, :0:-1] * (-1.0, 1.0, 1.0), P], axis=1)
    N = P.shape[1]  # points in a ring as built
    wrap = N if closed else N - 1  # quads, and ring edges, around a ring
    columns = (lambda j: (C - 1 - j, C - 1 + j) if j else (C - 1,)) if mirror else (lambda j: (j,))
    vertex = lambda i, j: i * N + j % N  # noqa: E731
    quads = np.array([[vertex(i, j), vertex(i, j + 1), vertex(i + 1, j + 1), vertex(i + 1, j)] for i in range(R - 1) for j in range(wrap)], dtype=np.int32)
    V = P.reshape(-1, 3)
    mirror_of = np.arange(R * N).reshape(R, N)
    if mirror:
        mirror_of[:, :C - 1] = mirror_of[:, :C - 1:-1]
    corners = V[quads]
    areas = 0.5 * (np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 3] - corners[:, 0]), axis=1)
                   + np.linalg.norm(np.cross(corners[:, 3] - corners[:, 2], corners[:, 1] - corners[:, 2]), axis=1))
    if areas.min() < SHEET_AREA:
        worst = int(areas.argmin())
        raise KitError(f"sheet: the quad between rings {worst // wrap} and {worst // wrap + 1} at point {worst % wrap} (as built) has area {areas[worst]:.3g} m2, "
                       f"under {SHEET_AREA:g}: a collapsed corner. Move its points apart")
    if flip:
        quads = quads[:, ::-1]

    edges, verts = {}, {}  # (low, high) or vertex -> (weight, the run that stated it)

    def state(table, key, weight, where):
        if key in table and table[key][0] != weight:
            raise KitError(f"{where} gives an edge weight {weight:g} that {table[key][1]} gives {table[key][0]:g}: an edge has one weight" if table is edges else
                           f"{where} gives a point weight {weight:g} that {table[key][1]} gives {table[key][0]:g}: a point has one weight")
        table.setdefault(key, (weight, where))

    def edge(a, b):
        return (min(a, b), max(a, b))

    creases = document.get("creases", [])
    if not isinstance(creases, list):
        raise KitError("sheet.creases must be an array")
    for k, run in enumerate(creases):
        where = f"sheet.creases[{k}]"
        if isinstance(run, dict) and "point" in run:
            _keys(run, where, ("point", "weight"))
            at = run["point"]
            if not isinstance(at, list) or len(at) != 2:
                raise KitError(f"{where}.point must be [ring, point]")
            i, j = _index(at[0], f"{where}.point[0]", 0, R - 1), _index(at[1], f"{where}.point[1]", 0, C - 1)
            weight = _weight(run["weight"], f"{where}.weight")
            for column in columns(j):
                state(verts, vertex(i, column), weight, where)
            continue
        if not isinstance(run, dict) or ("ring" in run) == ("column" in run):
            raise KitError(f"{where} must be {{ring, from, to, weight}}, {{column, from, to, weight}} or {{point, weight}}")
        along_ring = "ring" in run
        _keys(run, where, ("ring" if along_ring else "column", "from", "to", "weight"))
        weight = _weight(run["weight"], f"{where}.weight")
        if along_ring:
            i = _index(run["ring"], f"{where}.ring", 0, R - 1)
            first, last = _index(run["from"], f"{where}.from", 0, C - 1), _index(run["to"], f"{where}.to", 0, C if closed else C - 1)
        else:
            j = _index(run["column"], f"{where}.column", 0, C - 1)
            first, last = _index(run["from"], f"{where}.from", 0, R - 1), _index(run["to"], f"{where}.to", 0, R - 1)
        if first >= last:
            raise KitError(f"{where}: from {first} must be under to {last}")
        for step in range(first, last):
            if along_ring:
                for a, b in zip(columns(step), columns(step + 1)) if step or not mirror else ((C - 1, C - 2), (C - 1, C)):
                    state(edges, edge(vertex(i, a), vertex(i, b)), weight, where)
            else:
                for column in columns(j):
                    state(edges, edge(vertex(step, column), vertex(step + 1, column)), weight, where)
    boundary = [edge(vertex(i, j), vertex(i, j + 1)) for i in (0, R - 1) for j in range(wrap)]
    if not closed:
        boundary += [edge(vertex(i, j), vertex(i + 1, j)) for j in (0, N - 1) for i in range(R - 1)]
    for key in boundary:
        edges.setdefault(key, (rim, "sheet.rim"))
    kept = sorted((key, weight) for key, (weight, _) in edges.items() if weight > 0)
    pinned = sorted((key, weight) for key, (weight, _) in verts.items() if weight > 0)
    return Sheet(V=V.copy(), faces=quads.ravel().astype(np.int32), counts=np.full(len(quads), 4, dtype=np.int32), smooth=np.ones(len(quads), dtype=bool),
                 sharp=NO_SHARP, creases=np.array([key for key, _ in kept], dtype=np.int64).reshape(-1, 2), weights=np.array([w for _, w in kept], dtype=np.float64),
                 corners=np.array([key for key, _ in pinned], dtype=np.int64), corner_weights=np.array([w for _, w in pinned], dtype=np.float64), rings=R, points=N,
                 poles=np.zeros(0, dtype=np.int64), triangles=0, boundary="PRESERVE_CORNERS", mirror_of=mirror_of.ravel())


def _cage_facts(vertices: int, faces, counts):
    """What a cage's connectivity says: (edges, boundary, valences, poles). edges maps each (low, high) vertex pair
    to how many faces use it; boundary lists the pairs one face uses; valences (vertices,) counts each vertex's
    edges; poles are the vertices of irregular valence, ascending: not 4 off the boundary, not 2 or 3 on it."""
    edges: dict[tuple[int, int], int] = {}
    at = 0
    for count in counts:
        face = [int(v) for v in faces[at:at + count]]
        at += count
        for a, b in zip(face, face[1:] + face[:1]):
            key = (min(a, b), max(a, b))
            edges[key] = edges.get(key, 0) + 1
    boundary = sorted(key for key, used in edges.items() if used == 1)
    valences = np.zeros(vertices, dtype=np.int64)
    for a, b in edges:
        valences[a] += 1
        valences[b] += 1
    rim = np.zeros(vertices, dtype=bool)
    rim[[v for key in boundary for v in key]] = True
    poles = np.flatnonzero(np.where(rim, (valences != 2) & (valences != 3), valences != 4))
    return edges, boundary, valences, poles


def cage_report(built: Sheet) -> dict:
    """A cage's counts for a report, either form: cageVerts, cageFaces, triangles, creases, corners, poles (valence
    -> how many vertices, the irregular ones only) and closed (no boundary edge)."""
    _, boundary, valences, poles = _cage_facts(len(built.V), built.faces, built.counts)
    tally: dict[str, int] = {}
    for valence in sorted(int(valences[v]) for v in poles):
        tally[str(valence)] = tally.get(str(valence), 0) + 1
    return {"cageVerts": len(built.V), "cageFaces": len(built.counts), "triangles": built.triangles, "creases": len(built.creases),
            "corners": len(built.corners), "poles": tally, "closed": not boundary}


def subdivided_faces(built: Sheet, levels: int) -> int:
    """Faces of the cage after `levels` Catmull-Clark levels (1 or more): a quad gives 4^levels, a triangle three
    quads at the first level and so 3 * 4^(levels - 1)."""
    return (len(built.counts) - built.triangles) * 4 ** levels + built.triangles * 3 * 4 ** (levels - 1)


def poles(document: Any) -> list[int]:
    """The poles a free cage's faces make, by authored index, ascending: what its sheet.poles must state. For a
    reader of a cage someone else modelled (tools/cage_export.py); every other refusal of the free form stands."""
    return [int(v) for v in _cage(document, gate=False).poles if v < len(document["verts"])]


def _cage(document: Any, gate: bool = True) -> Sheet:
    """The cage of a free description {verts, faces, creases, corners, poles, mirror, rim, flip}.

    verts: 4 to 256 [x, y, z]. faces: 3 or 4 vertex indices each, wound so the normal (counter-clockwise seen from
    outside) faces out; flip reverses every face. creases: [a, b, weight], an edge by its two vertices; corners:
    [vertex, weight]. rim is the weight of every boundary edge no crease names. The boundary is smoothed through
    every vertex (Sheet.boundary ALL): a boundary vertex of two edges is a corner only where corners pins it or its
    edges are creased apart. mirror: every vertex is authored on one side of x = 0; one within SEAM_REL of the
    authored vertices' largest extent of it is on the seam, snapped to x = 0 and shared; the others are
    reflected (vertex len(verts) + k is the k-th of them), each face gets a reversed twin, and creases, corners and
    poles land on both halves. poles: the vertices of irregular valence on the cage as built (not 4 off the
    boundary, not 2 or 3 on it), by authored index. The list is a gate, not a setting: it must equal what the
    faces make, so a pole is never an accident. A vertex's faces are one fan, each joined to the next by an edge at
    the vertex: one whose faces meet only at it (a pinched vertex) is refused."""
    _keys(document, "sheet", ("verts", "faces"), CAGE_KEYS)
    flags = {}
    for key in ("mirror", "flip"):
        flags[key] = document.get(key, False)
        if not isinstance(flags[key], bool):
            raise KitError(f"sheet.{key} must be true or false, not {flags[key]!r}")
    mirror, flip = flags["mirror"], flags["flip"]
    rim = _weight(document.get("rim", 1.0), "sheet.rim")
    verts, faces = document["verts"], document["faces"]
    if not isinstance(verts, list) or not 4 <= len(verts) <= CAGE_VERTS:
        raise KitError(f"sheet.verts must be 4 to {CAGE_VERTS} vertices, not {len(verts) if isinstance(verts, list) else verts!r}")
    for i, point in enumerate(verts):
        if not isinstance(point, list) or len(point) != 3 or not all(finite(v) for v in point):
            raise KitError(f"sheet.verts[{i}] must be three finite numbers [x, y, z]")
    A = len(verts)
    if not isinstance(faces, list) or not faces:
        raise KitError("sheet.faces must be an array of faces, each 3 or 4 vertex indices")
    for f, face in enumerate(faces):
        if not isinstance(face, list) or len(face) not in (3, 4):
            raise KitError(f"sheet.faces[{f}] must be 3 or 4 vertex indices, not {len(face) if isinstance(face, list) else face!r}: a cage's faces are triangles and quads")
        for k, v in enumerate(face):
            _index(v, f"sheet.faces[{f}][{k}]", 0, A - 1)
        if len(set(face)) != len(face):
            raise KitError(f"sheet.faces[{f}] names vertex {next(v for v in face if face.count(v) > 1)} twice")
    used = {v for face in faces for v in face}
    if len(used) != A:
        raise KitError(f"sheet.verts[{min(set(range(A)) - used)}] is in no face: every vertex of a cage is used")
    V = np.array(verts, dtype=np.float64)
    seam = np.zeros(A, dtype=bool)
    if mirror:
        near = SEAM_REL * float(np.ptp(V, axis=0).max())
        seam = np.abs(V[:, 0]) <= near
        V[seam, 0] = 0.0  # the seam first: a seam vertex may stand a hair on either side
        if (V[:, 0] < 0).any() and (V[:, 0] > 0).any():
            side = 1.0 if (V[:, 0] > 0).sum() >= (V[:, 0] < 0).sum() else -1.0
            worst = int((V[:, 0] * side).argmin())
            raise KitError(f"sheet.verts[{worst}] has x = {V[worst, 0]:.6g}: a mirrored cage is authored on one side of x = 0, and the others stand on the {'+' if side > 0 else '-'}x side")
    seen, directed = {}, {}
    for f, face in enumerate(faces):
        key = tuple(sorted(face))
        if key in seen:
            raise KitError(f"sheet.faces[{f}] has the vertices of sheet.faces[{seen[key]}]: a duplicate face")
        seen[key] = f
        if mirror and all(seam[v] for v in face):
            raise KitError(f"sheet.faces[{f}] lies on the mirror plane (every vertex within {near:.3g} m of x = 0, {SEAM_REL:g} of the cage's extent): its reflection is itself")
        corners = V[face]
        area = 0.5 * np.linalg.norm(np.cross(corners[1] - corners[0], corners[-1] - corners[0]))
        if len(face) == 4:
            area += 0.5 * np.linalg.norm(np.cross(corners[3] - corners[2], corners[1] - corners[2]))
        if area < SHEET_AREA:
            raise KitError(f"sheet.faces[{f}] has area {area:.3g} m2, under {SHEET_AREA:g}: a collapsed face. Move its vertices apart")
        for a, b in zip(face, face[1:] + face[:1]):
            directed.setdefault((a, b), []).append(f)
    for (a, b), users in sorted(directed.items()):
        both = users + directed.get((b, a), [])
        if len(both) > 2 and a < b or len(users) > 2:
            raise KitError(f"sheet.faces: the edge between vertices {min(a, b)} and {max(a, b)} is in {len(both)} faces ({', '.join(str(f) for f in sorted(both))}): a cage's edge is in at most two")
        if len(users) == 2:
            raise KitError(f"sheet.faces[{users[1]}] crosses the edge between vertices {a} and {b} the same way as sheet.faces[{users[0]}]: the two are wound against each other. Reverse one")
        if mirror and seam[a] and seam[b] and len(both) == 2:
            raise KitError(f"sheet.faces[{both[0]}] and sheet.faces[{both[1]}] share the edge between vertices {min(a, b)} and {max(a, b)}, which lies on the mirror plane: "
                           "with their reflections that edge is in four faces (a fin on the plane)")
    mirror_of = np.concatenate([np.arange(A), np.flatnonzero(~seam)]) if mirror else np.arange(A)
    twin = np.arange(A)
    if mirror:
        twin[~seam] = A + np.arange(int((~seam).sum()))
        V = np.concatenate([V, V[~seam] * (-1.0, 1.0, 1.0)])
        built = [list(face) for face in faces] + [[int(twin[v]) for v in reversed(face)] for face in faces]
    else:
        built = [list(face) for face in faces]
    if flip:
        built = [face[::-1] for face in built]
    counts = np.array([len(face) for face in built], dtype=np.int32)
    flat = np.array([v for face in built for v in face], dtype=np.int32)
    cage_edges, boundary, valences, poles = _cage_facts(len(V), flat, counts)
    fans: dict[int, list[tuple[set[int], list[int]]]] = {}  # each vertex's faces, grouped while they share an edge at it
    for f, face in enumerate(built):
        for k, v in enumerate(face):
            spokes, members, apart = {face[k - 1], face[(k + 1) % len(face)]}, [f], []
            for others, theirs in fans.get(v, []):
                if others & spokes:
                    spokes, members = spokes | others, members + theirs
                else:
                    apart.append((others, theirs))
            fans[v] = apart + [(spokes, members)]
    pinched = min((v for v, parts in fans.items() if len(parts) > 1), default=None)
    if pinched is not None:
        named = lambda f: str(f) if f < len(faces) else f"{f - len(faces)} mirrored"  # noqa: E731
        raise KitError(f"sheet.verts[{pinched}] is pinched: its faces meet only at it, in {len(fans[pinched])} fans (faces "
                       f"{' | '.join(', '.join(named(f) for f in sorted(theirs)) for _, theirs in sorted(fans[pinched], key=lambda part: min(part[1])))}). "
                       "A vertex's faces are one fan: join them by a face, or give each fan its own vertex")

    declared = document.get("poles", []) if gate else [int(v) for v in poles if v < A]
    if not isinstance(declared, list):
        raise KitError("sheet.poles must be an array of vertex indices")
    for k, v in enumerate(declared):
        _index(v, f"sheet.poles[{k}]", 0, A - 1)
        if v in declared[:k]:
            raise KitError(f"sheet.poles[{k}] names vertex {v} twice")
    computed = [int(v) for v in poles if v < A]
    where = lambda v: f"vertex {v} (valence {int(valences[v])}{', on the boundary' if any(v in key for key in boundary) else ''})"  # noqa: E731
    undeclared, regular = [v for v in computed if v not in declared], [v for v in declared if v not in computed]
    if undeclared:
        raise KitError(f"sheet.poles lacks {', '.join(where(v) for v in undeclared)}: a pole is declared or the faces are changed. "
                       "A vertex is a pole when its valence is not 4 off the boundary, or not 2 or 3 on it")
    if regular:
        raise KitError(f"sheet.poles[{declared.index(regular[0])}] names {where(regular[0])}, which is no pole; the regular ones named: {', '.join(str(v) for v in regular)}")

    def state(table, key, weight, where, what):
        if key in table and table[key][0] != weight:
            raise KitError(f"{where} gives {what} weight {weight:g} that {table[key][1]} gives {table[key][0]:g}: {what} has one weight")
        table.setdefault(key, (weight, where))

    edges, pinned = {}, {}
    for name, table, size in (("creases", edges, 3), ("corners", pinned, 2)):
        runs = document.get(name, [])
        if not isinstance(runs, list):
            raise KitError(f"sheet.{name} must be an array")
        for k, run in enumerate(runs):
            where_run = f"sheet.{name}[{k}]"
            if not isinstance(run, list) or len(run) != size:
                raise KitError(f"{where_run} must be {'[a, b, weight]: an edge by its two vertices' if size == 3 else '[vertex, weight]'}")
            ends = [_index(v, f"{where_run}[{i}]", 0, A - 1) for i, v in enumerate(run[:-1])]
            weight = _weight(run[-1], f"{where_run}[{size - 1}]")
            if size == 2:
                for v in {ends[0], int(twin[ends[0]])}:
                    state(pinned, v, weight, where_run, "a point")
                continue
            key = (min(ends), max(ends))
            if key not in cage_edges:
                raise KitError(f"{where_run}: vertices {ends[0]} and {ends[1]} share no face's edge: a crease lies on an edge of the cage")
            for a, b in {key, tuple(sorted((int(twin[ends[0]]), int(twin[ends[1]]))))}:
                state(edges, (a, b), weight, where_run, "an edge")
    for key in boundary:
        edges.setdefault(key, (rim, "sheet.rim"))
    kept = sorted((key, weight) for key, (weight, _) in edges.items() if weight > 0)
    held = sorted((key, weight) for key, (weight, _) in pinned.items() if weight > 0)
    return Sheet(V=V, faces=flat, counts=counts, smooth=np.ones(len(counts), dtype=bool), sharp=NO_SHARP,
                 creases=np.array([key for key, _ in kept], dtype=np.int64).reshape(-1, 2), weights=np.array([w for _, w in kept], dtype=np.float64),
                 corners=np.array([key for key, _ in held], dtype=np.int64), corner_weights=np.array([w for _, w in held], dtype=np.float64),
                 rings=None, points=None, poles=poles, triangles=int((counts == 3).sum()), boundary="ALL", mirror_of=mirror_of)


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


def _slid(metres: float) -> np.ndarray:
    move = np.eye(4)
    move[2, 3] = metres
    return move


def mate(parent_socket: dict, child_socket: dict, roll_degrees: float = 0.0, slide: float = 0.0) -> np.ndarray:
    """The child's 4x4 in its parent's frame that seats child_socket on parent_socket: normals opposed, the child
    turned roll_degrees about the parent socket's z (right-handed; at 0 the two ys line up) and its socket's origin
    `slide` metres along that z from the parent socket's (0: origins together). A turn about z and a move along it
    commute, so one connection carries both."""
    return parent_socket["matrix"] @ _slid(slide) @ _roll(roll_degrees) @ FLIP @ np.linalg.inv(child_socket["matrix"])


def residual(parent_world, parent_socket: dict, child_world, child_socket: dict, roll_degrees: float, slide: float = 0.0) -> float:
    """How far a child stands from where mate puts it: the largest absolute entry of the difference between the
    frame its socket should have in the world and the frame it has."""
    wanted = np.asarray(parent_world, dtype=np.float64) @ parent_socket["matrix"] @ _slid(slide) @ _roll(roll_degrees) @ FLIP
    return float(np.abs(wanted - np.asarray(child_world, dtype=np.float64) @ child_socket["matrix"]).max())


DOFS = ("revolute", "prismatic")  # what a socket type's dof may state: the child turns about the parent socket's z, or slides along it
# How far past an end of its limits a joint's value may stand and still be inside them, as a fraction of the larger
# of 1 and the ends' sizes. An action's roll and slide are float32 fields and limits are JSON doubles, so a value
# typed as an end of its own limits stands off that end: shipped worst 1.9e-08 of it (float32(-20.1), which must be
# inside); the least a test refuses stood 3e-06 off. The geometric mean, separation 12.6 each side. JointRecordTests
# reads both sides of it at 1.2: a slack of 2e-06 or 2.9e-06 takes the value 2.9e-07 off, one of 1.9e-08 loses the
# one 2e-07 off.
LIMIT_SLACK = 2.4e-7


def within(value: float, lo: float, hi: float, revolute: bool) -> float | None:
    """The representative of a joint's value inside its limits [lo, hi], or None when it has none: the value itself
    on a prismatic joint; on a revolute one the value itself when it is inside, else value + 360 k, the least at or
    above lo. A value within LIMIT_SLACK of an end is that end."""
    slack = LIMIT_SLACK * max(1.0, abs(lo), abs(hi))
    if revolute and not lo - slack <= value <= hi + slack:
        value += 360.0 * math.ceil((lo - slack - value) / 360.0)
    return min(max(value, lo), hi) if lo - slack <= value <= hi + slack else None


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


def aim_roll(parent_world, parent_socket: dict, child_socket: dict, axis, direction, limits=None) -> tuple[float, float]:
    """(roll in degrees in (-180, 180], the dot it achieves) that turns the child's own `axis` as far toward the
    world `direction` as its pin lets it: roll = atan2(B, A), dot = C + hypot(A, B), for unit vectors. Refuses an
    axis or a direction along the pin (hypot(A, B) at most AIM_FLOOR), which no roll turns. With `limits` (lo, hi)
    the roll is its representative inside them (within); when the free roll has none, the end of the limits whose
    dot is the larger (the dot is a sinusoid of the roll: over an interval of at most a turn it peaks at its
    optimum or at an end; a tie takes lo), and the dot is that end's."""
    direction = np.asarray(direction, dtype=np.float64)
    direction = direction / np.linalg.norm(direction)
    A, B, C = roll_terms(parent_world, parent_socket, child_socket, axis, 0.0, direction)
    if math.hypot(A, B) <= AIM_FLOOR:
        raise KitError(f"socket {child_socket['name']!r} on parent socket {parent_socket['name']!r}: the axis {tuple(float(v) for v in axis)} of the part "
                       f"or the direction {tuple(round(float(v), 6) for v in direction)} lies along the pin, so no roll turns one toward the other")
    roll = _wrapped(math.degrees(math.atan2(B, A)))
    if limits is None:
        return roll, C + math.hypot(A, B)
    inside = within(roll, *limits, True)
    if inside is not None:
        return inside, C + math.hypot(A, B)
    return max(((end, A * math.cos(math.radians(end)) + B * math.sin(math.radians(end)) + C) for end in limits), key=lambda found: found[1])


def reach_roll(parent_world, parent_socket: dict, child_socket: dict, point, direction, height: float, current_roll: float, limits=None) -> tuple[float, float]:
    """(roll in degrees in (-180, 180], residual |direction . p - height| in metres) that brings the child's own
    `point` to the plane direction . x = height, for a unit direction: atan2(B, A) +- acos((height - C) / hypot(A, B)),
    of the two the one nearer current_roll round the circle (a tie takes the smaller roll). A height up to REACH_EDGE
    past the top or bottom of the circle is taken as the top or bottom. Refuses a height farther out, naming the
    range the point reaches, and a point no roll moves along the direction (it lies on the pin, or the direction
    does). With `limits` (lo, hi) only a root with a representative inside them (within) is taken, as that
    representative; with none inside it refuses, naming both roots and the limits."""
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
    if limits is not None:
        inside = [found for found in (within(root, *limits, True) for root in roots) if found is not None]
        if not inside:
            raise KitError(f"{here}: the rolls that bring the point to {height:.6f} m, {' and '.join(f'{root:.6g}' for root in roots)}, are outside "
                           f"the joint's limits {limits[0]:.6g} to {limits[1]:.6g}")
        roots = inside
    roll = min(roots, key=lambda root: (round(abs(_wrapped(root - current_roll)), 9), root))
    return roll, abs(A * math.cos(math.radians(roll)) + B * math.sin(math.radians(roll)) + C - height)


def closure_residual(world_a, socket_a: dict, world_b, socket_b: dict) -> float:
    """How far two sockets of two placed parts stand from meeting as a pin: the larger of the largest difference
    between their origins (metres) and the largest entry of the sum of their normals (0 when opposed). Roll is not
    read: a closure is a pin, free about its axis."""
    a = np.asarray(world_a, dtype=np.float64) @ socket_a["matrix"]
    b = np.asarray(world_b, dtype=np.float64) @ socket_b["matrix"]
    return float(max(np.abs(a[:3, 3] - b[:3, 3]).max(), np.abs(a[:3, 2] + b[:3, 2]).max()))


HELD = 1e-5  # a connection or a closure holds when its residual is at most this: the add-on's HELD is this one
# close_loop's three bounds, each read in FollowTests (lodur:ruling:deterministic-bound-margin).
# Metres of in-plane closure error Newton stops at. Shipped worst error of an accepted solve 4.1e-11; the least
# error it was still iterating on 2.5e-10, which a tolerance of 3e-10 accepts; the geometric mean, separation 2.4
# each side. FollowTests reads both from the solved frames: its sweep's worst error is under 1.0e-10.
FOLLOW_TOLERANCE = 1e-10
# Newton steps one solve may take. Shipped worst 4 (a driver step of 5 degrees toward a dead centre, and one solve
# across a 40 degree jump); a rule, four times the worst, which FollowTests asserts of its sweep.
FOLLOW_ITERATIONS = 16
# The smaller singular value of the Jacobian with each column scaled by its lever: about sin(angle between the columns)
# / sqrt(2) for two revolute joints, 0 at a dead centre, where the two unknowns move the closing pin along one line. A
# revolute column is scaled to unit length (so a linkage's size and the metres-per-degree of a column do not move
# it), but for a ram, a revolute joint and then a prismatic one, by its lever with the slide at 0: that column is across
# the slide wherever the rod's end is on the bore's axis, and its dead centre is the rod's end on the barrel's pin,
# where the column vanishes; so a ram reads its lever over its closed lever, 1 at most. The reading is negative once
# the pair stands on the other assembly from its seed (the Jacobian's determinant about the pin has changed sign: an
# elbow bent the other way, a rod's end past its barrel's pin). Shipped least over the solves that are accepted 0.184
# (the four-bar 30 degrees back from rest; a ram at 0.184 of its closed lever is accepted too); the greatest a refused
# solve reads 0.047 (the four-bar 6.7 degrees from straight; a ram at 0.047 of its closed lever); the geometric mean,
# separation 2.0 each side.
FOLLOW_SINGULAR = 0.093


def close_loop(base_world, joints, closing: dict, target_world, seed) -> tuple[tuple[float, float], int]:
    """((value 1, value 2), Newton iterations) that close a planar loop of two unknowns. `joints` is two
    (parent socket, child socket, kind) in series: the first child mated on a socket of the part at base_world, the
    second on a socket of the first; a value is a revolute joint's roll in degrees or a prismatic one's slide in
    metres (its other coordinate is 0: a caller with a prismatic joint's stated roll turns the parent socket by it).
    `closing` is the second child's socket that closes, target_world the 4x4 world frame of the socket it closes on.
    Newton on the closing origin's error across the target's z, with the analytic Jacobian (a revolute column
    z x (q - o) pi / 180 for the joint's pin z through o, a prismatic one z), from `seed`: the root found is the one
    on the seed's assembly branch when the seed is near, so a caller steps its input. Refuses, naming which: pins
    that are not parallel (each revolute z along the target's z, each prismatic z across it, the closing z opposed
    to it: the loop is planar); a dead centre (FOLLOW_SINGULAR), and an iterate past one, on the other assembly from
    the seed, so no solve answers the other branch; no convergence in FOLLOW_ITERATIONS; and a loop that closes in
    the plane and misses along the pin (closure_residual over HELD)."""
    base, target = np.asarray(base_world, dtype=np.float64), np.asarray(target_world, dtype=np.float64)
    (parent_1, child_1, kind_1), (parent_2, child_2, kind_2) = joints
    n, values = target[:3, 2], np.array([float(seed[0]), float(seed[1])], dtype=np.float64)

    def placed(values):
        at_1 = base @ parent_1["matrix"]
        world_1 = base @ (mate(parent_1, child_1, values[0]) if kind_1 == "revolute" else mate(parent_1, child_1, 0.0, values[0]))
        at_2 = world_1 @ parent_2["matrix"]
        world_2 = world_1 @ (mate(parent_2, child_2, values[1]) if kind_2 == "revolute" else mate(parent_2, child_2, 0.0, values[1]))
        return at_1, at_2, world_2 @ closing["matrix"]

    at_1, at_2, end = placed(values)
    for name, kind, at in ((parent_1["name"], kind_1, at_1), (parent_2["name"], kind_2, at_2)):
        off = float(np.abs(np.cross(at[:3, 2], n)).max() if kind == "revolute" else abs(at[:3, 2] @ n))
        if off > HELD:
            raise KitError(f"the loop is not planar: the {kind} joint on socket {name!r} "
                           f"{'turns about a pin that is not parallel to' if kind == 'revolute' else 'slides along a line that is not across'} "
                           f"the pin it closes on (off by {off:.6g})")
    if float(np.abs(end[:3, 2] + n).max()) > HELD:
        raise KitError(f"the loop is not planar: closing socket {closing['name']!r} does not face the pin it closes on "
                       f"(normals off by {float(np.abs(end[:3, 2] + n).max()):.6g})")
    ram, side = (kind_1, kind_2) == ("revolute", "prismatic"), None
    for iteration in range(FOLLOW_ITERATIONS + 1):
        at_1, at_2, end = placed(values)
        error = target[:3, 3] - end[:3, 3]
        error = error - n * (error @ n)
        J = np.stack([np.cross(at[:3, 2], end[:3, 3] - at[:3, 3]) * (math.pi / 180.0) if kind == "revolute" else at[:3, 2]
                      for kind, at in ((kind_1, at_1), (kind_2, at_2))], axis=1)
        levers = np.linalg.norm(J, axis=0)
        if ram:  # the barrel's lever with the rod's slide at 0
            levers[0] = np.linalg.norm(np.cross(at_1[:3, 2], placed((values[0], 0.0))[2][:3, 3] - at_1[:3, 3])) * (math.pi / 180.0)
        singular = 0.0 if levers.min() < 1e-12 else float(np.linalg.svd(J / levers, compute_uv=False)[-1])
        here = float(n @ np.cross(J[:, 0], J[:, 1])) > 0.0
        side = here if side is None else side
        if here != side:
            raise KitError(f"the loop is past a dead centre (the step takes the two joints that move closing socket {closing['name']!r} to their "
                           f"other assembly: conditioning {singular:.3g} on that side)")
        if singular < FOLLOW_SINGULAR:
            raise KitError(f"the loop is at a dead centre (its two joints move closing socket {closing['name']!r} along one line: "
                           f"conditioning {singular:.3g}, under {FOLLOW_SINGULAR:g})")
        if float(np.linalg.norm(error)) <= FOLLOW_TOLERANCE:
            break
        if iteration == FOLLOW_ITERATIONS:
            raise KitError(f"the loop did not close in {FOLLOW_ITERATIONS} steps (closing socket {closing['name']!r} stands "
                           f"{float(np.linalg.norm(error)):.6g} m off in the plane)")
        values = values + np.linalg.lstsq(J, error, rcond=None)[0]
    apart = closure_residual(np.eye(4), {"matrix": end}, np.eye(4), {"matrix": target})
    if apart > HELD:
        raise KitError(f"the loop closes in its plane and closing socket {closing['name']!r} misses along the pin by {apart:.6g} m")
    return (float(values[0]), float(values[1])), iteration


def joint_rows(root_world, entries) -> tuple[list, int]:
    """(the rows of a joints report, how many rigid connections folded into them). `entries` is every connection of
    a tree in an order where a part comes after its parent: (id, the parent part's id, part name, parent socket, the
    parent's 4x4 world, DOF kind or None for rigid, value, joint record, driven: what the report says drives it, or
    None). A row is a revolute or prismatic connection; its parent is the nearest one above it (a rigid connection
    belongs to the joint above it), its axis and origin the parent socket's z and origin in the frame of root_world,
    min and max what the limits leave of the value either way, and held whether the limits are of one value: a
    joint with no travel, which is no degree of freedom (the one-driver rule's held pin)."""
    frame, nearest, rows, rigid = np.linalg.inv(np.asarray(root_world, dtype=np.float64)), {}, [], 0
    for name, parent, part_name, socket, parent_world, kind, value, record, driven in entries:
        if kind is None:
            nearest[name], rigid = nearest.get(parent), rigid + 1
            continue
        at = frame @ np.asarray(parent_world, dtype=np.float64) @ socket["matrix"]
        limits = record["limits"] and [round(v, 6) for v in record["limits"]]
        rows.append({"id": name, "parent": nearest.get(parent), "part": part_name, "socket": f"{parent}:{socket['name']}", "kind": kind,
                     "axis": [round(float(v), 6) for v in at[:3, 2]], "origin": [round(float(v), 6) for v in at[:3, 3]], "value": round(value, 6),
                     "limits": limits, "min": limits and round(record["limits"][0] - value, 6), "max": limits and round(record["limits"][1] - value, 6),
                     "held": limits is not None and record["limits"][0] == record["limits"][1],
                     "mechanism": record["mechanism"], "compliance": record["compliance"], "driven": driven})
        nearest[name] = name
    return rows, rigid


EQUAL, SLACK = 0.01, 1e-9  # 'equal' sizes may differ by 1 percent of the larger; SLACK keeps a size at the limit inside it


def mate_refusal(kit_types: dict, parent_socket: dict, child_socket: dict, child_types: dict | None = None, kits=("the parent's", "the child's")) -> str | None:
    """None when the two sockets may mate, else a sentence naming both: they are of one type, and their sizes
    agree as that type's match says ('equal': within 1 percent of the larger; 'fits': the child at most the parent).
    kit_types is the socketTypes of the parent's kit. For parts of two kits, child_types is the socketTypes of the
    child's and `kits` the two kits' names: socket types are a vocabulary kits share, and the two sockets mate only
    when the child's kit declares the type with the same match and the same dof."""
    p, c = parent_socket, child_socket
    both = f"socket {c['name']!r} ({c['type']}, size {c['size']:.6g}) and parent socket {p['name']!r} ({p['type']}, size {p['size']:.6g})"
    if p["type"] != c["type"]:
        return f"{both} are of different types"
    if child_types is not None and child_types.get(c["type"], {}).get("match") != kit_types[p["type"]]["match"]:
        theirs = child_types.get(c["type"], {}).get("match")
        return (f"{both}: kit {kits[0]!r} declares socket type {p['type']!r} with match {kit_types[p['type']]['match']!r} and kit {kits[1]!r} "
                f"{'with match ' + repr(theirs) if theirs else 'does not declare it'}; parts of two kits mate by socket types both declare alike")
    if child_types is not None and child_types[c["type"]].get("dof") != kit_types[p["type"]].get("dof"):
        ours, theirs = (types[p["type"]].get("dof", "none (rigid)") for types in (kit_types, child_types))
        return (f"{both}: kit {kits[0]!r} declares socket type {p['type']!r} with dof {ours} and kit {kits[1]!r} with dof {theirs}; "
                "parts of two kits mate by socket types both declare alike")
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
