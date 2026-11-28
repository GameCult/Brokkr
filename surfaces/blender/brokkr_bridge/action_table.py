"""The action table: which Blender intents exist, what fields each may carry, and each action's undo class.

actions.json (schema brokkr.blender.actions.v0) owns the built-in rows; a host add-on adds rows of its own
operators in brokkr_actions.json (schema brokkr.blender.host_actions.v0: scalar fields only, no free JSON,
an optional result naming a WindowManager string property), checked by check_host and passed to validate()
and entry() as `host`. run_intent admits every intent through validate(); brokkr-ctl embeds the same file for `send --help` and early refusal, with the same rules and
message text (surfaces/blender/tests/action_cases.json pins the two). Stdlib only, no bpy.

Vocabulary: null means absent; a required field absent is refused; a field neither declared nor in the
envelope is refused; enums match exactly; number and integer are never bool and always within the declared
minimum and maximum, integer is whole; string may declare minLength, maxLength, chars (a named charset),
prefixes (starts with one and has at least one more character) and forbid (substrings); array declares
items, minItems, maxItems; object with properties is closed and recursive, without is a free map; any is
any non-null value; only {field, in} refuses a field present unless the sibling's value is in the list;
defaults fill absent top-level fields after validation. Scene-dependent rules stay in the handlers.
"""
from __future__ import annotations

import functools
import json
import math
import re
from pathlib import Path
from typing import Any

TABLE_PATH = Path(__file__).with_name("actions.json")
SCHEMA = "brokkr.blender.actions.v0"
HOST_SCHEMA = "brokkr.blender.host_actions.v0"
HOST_TYPES = ("string", "number", "integer", "boolean")
HOST_NAME = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")
TYPES = ("string", "number", "integer", "boolean", "array", "object", "any")
TYPE_WORDS = {"string": "a string", "number": "a finite number", "integer": "a whole number",
              "boolean": "true or false", "array": "an array", "object": "an object"}


class IntentInvalid(ValueError):
    """The intent breaks a rule of the table; the message names the field path and the rule."""


class TableInvalid(ValueError):
    """actions.json itself is malformed."""


def number_text(value: float) -> str:
    """A bound as it is printed in messages: whole values without a fraction, others as the shortest digits."""
    return str(int(value)) if value == int(value) else repr(float(value))


def _list(items: list) -> str:
    return ", ".join(items)


@functools.lru_cache(maxsize=1)
def _raw() -> dict[str, Any]:
    return json.loads(TABLE_PATH.read_text(encoding="utf-8"))


@functools.lru_cache(maxsize=1)
def table() -> dict[str, Any]:
    """actions.json, loaded and checked once."""
    document = _raw()
    check_table(document)
    return document


def entry(action: Any, host: Any = ()) -> dict[str, Any] | None:
    """The row for an action name: the built-in row, else the first host row of that name, else None."""
    if not isinstance(action, str):
        return None
    row = _by_name().get(action)
    if row is not None:
        return row
    return next((h for h in host if h.get("name") == action), None)


@functools.lru_cache(maxsize=1)
def _by_name() -> dict[str, dict[str, Any]]:
    return {a["name"]: a for a in table()["actions"]}


def check_table(document: dict[str, Any]) -> None:
    """Refuse a table with an unbounded number field, an 'only' naming a missing field, an unknown charset,
    a default that breaks its own field's rules, or a bound that prints differently in Python and Rust."""
    if document.get("schema") != SCHEMA:
        raise TableInvalid(f"table schema must be {SCHEMA}")
    charsets = document.get("charsets", {})
    names = set()
    for action in document["actions"]:
        if action["name"] in names:
            raise TableInvalid(f"action {action['name']} is listed twice")
        names.add(action["name"])
        fields = {f["name"]: f for f in action["fields"]}
        if len(fields) != len(action["fields"]):
            raise TableInvalid(f"{action['name']} repeats a field")
        for field in action["fields"]:
            _check_spec(field, f"{action['name']}.{field['name']}", charsets, fields, top=True)
            if "default" in field:
                try:
                    _value(field, field["default"], field["name"])
                except IntentInvalid as error:
                    raise TableInvalid(f"{action['name']}.{field['name']} default: {error}") from None


def check_host(document: Any, charsets: dict[str, Any]) -> None:
    """Refuse a host add-on's brokkr_actions.json unless its schema is the host schema, every name is a dotted
    operator id and unique, every field is scalar and passes the built-in spec checks (and its default its own
    rules), and result, if present, is an identifier. Raises TableInvalid naming the row and field."""
    if not isinstance(document, dict) or document.get("schema") != HOST_SCHEMA:
        raise TableInvalid(f"host schema must be {HOST_SCHEMA}")
    for key in document:
        if key not in ("schema", "actions"):
            raise TableInvalid(f"host file has no key '{key}'")
    rows = document.get("actions")
    if not isinstance(rows, list):
        raise TableInvalid("host file actions must be an array")
    names = set()
    for row in rows:
        name = row.get("name") if isinstance(row, dict) else None
        if not isinstance(name, str) or not HOST_NAME.match(name):
            raise TableInvalid(f"host action name {name!r} must look like addon.operator (a-z, 0-9, _)")
        if name in names:
            raise TableInvalid(f"host action {name} is listed twice")
        names.add(name)
        for key in ("doc", "changesScene", "editModeSafe", "fields"):
            if key not in row:
                raise TableInvalid(f"{name} lacks {key}")
        if not isinstance(row["fields"], list):
            raise TableInvalid(f"{name} fields must be an array")
        for key in row:
            if key not in ("name", "doc", "changesScene", "editModeSafe", "fields", "result"):
                raise TableInvalid(f"{name} has no key '{key}'")
        if "result" in row and not (isinstance(row["result"], str) and row["result"].isidentifier()):
            raise TableInvalid(f"{name}.result must be an identifier")
        fields = {}
        envelope = table()["envelope"]
        for field in row["fields"]:
            if not isinstance(field, dict) or not isinstance(field.get("name"), str) or field["name"] in fields:
                raise TableInvalid(f"{name} has a missing or repeated field name")
            if field["name"] in envelope:
                raise TableInvalid(f"{name}.{field['name']} is an envelope key; Brokkr writes it, so the operator would never receive the agent's value")
            fields[field["name"]] = field
        for field in fields.values():
            where = f"{name}.{field['name']}"
            if field.get("type") not in HOST_TYPES:
                raise TableInvalid(f"{where}: a host field is one of {_list(list(HOST_TYPES))}")
            if "only" in field:
                raise TableInvalid(f"{where}: a host field has no 'only'")
            _check_spec(field, where, charsets, fields, top=True)
            if "default" in field:
                try:
                    _value(field, field["default"], field["name"])
                except IntentInvalid as error:
                    raise TableInvalid(f"{where} default: {error}") from None


def _check_spec(spec: dict[str, Any], where: str, charsets: dict, siblings: dict, top: bool) -> None:
    kind = spec.get("type")
    if kind not in TYPES:
        raise TableInvalid(f"{where}: unknown type {kind!r}")
    if kind in ("number", "integer"):
        for bound in ("minimum", "maximum"):
            value = spec.get(bound)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TableInvalid(f"{where}: a {kind} field declares {bound}")
            if "e" in number_text(value):
                raise TableInvalid(f"{where}: {bound} {value} does not print as plain digits")
    if "chars" in spec and spec["chars"] not in charsets:
        raise TableInvalid(f"{where}: charset {spec['chars']!r} is not defined")
    if "only" in spec:
        if not top or spec["only"]["field"] not in siblings:
            raise TableInvalid(f"{where}: 'only' must name a field of the same action")
    if "default" in spec and not top:
        raise TableInvalid(f"{where}: only top-level fields have defaults")
    if kind == "array":
        _check_spec(spec["items"], where + "[]", charsets, siblings, top=False)
    if kind == "object" and "properties" in spec:
        inner = {p["name"]: p for p in spec["properties"]}
        for prop in spec["properties"]:
            _check_spec(prop, f"{where}.{prop['name']}", charsets, inner, top=False)


def validate(command: dict[str, Any], host: Any = ()) -> dict[str, Any]:
    """The normalized copy of an intent (nulls dropped, whole numbers of integer fields as int, defaults filled), or
    IntentInvalid naming the rule. It raises nothing else, whatever the document holds."""
    action = command.get("action", "")
    row = entry(action, host)
    if row is None:
        raise IntentInvalid(f"Unsupported Blender command action: {action}")
    present = {k: v for k, v in command.items() if v is not None}
    _fields(row["fields"], present, None, action, set(table()["envelope"]))
    result = dict(present)
    for field in row["fields"]:
        if field["type"] == "integer" and field["name"] in result:
            result[field["name"]] = int(result[field["name"]])  # a whole float (1920.0) is the same intent; Blender refuses a float for an int property
        if field["name"] not in result and "default" in field:
            result[field["name"]] = field["default"]
    return result


def _fields(specs: list[dict[str, Any]], values: dict[str, Any], parent: str | None, where: str, skip: set) -> None:
    """The fields of an action (parent None) or of a closed object: unknown names first, sorted, then each
    declared field in table order."""
    declared = [s["name"] for s in specs]
    for key in sorted((k for k in values if k not in skip and k not in declared), key=str):  # str: a store writer may mix key types
        raise IntentInvalid(f"{where} has no field '{key}'; its fields: {_list(declared) or 'none'}.")
    for spec in specs:
        path = spec["name"] if parent is None else f"{parent}.{spec['name']}"
        value = values.get(spec["name"])
        if value is None:
            if spec.get("required"):
                raise IntentInvalid(f"{path} is required.")
            continue
        only = spec.get("only")
        if only is not None and values.get(only["field"]) not in only["in"]:
            raise IntentInvalid(f"{path} applies only when {only['field']} is one of {_list(only['in'])}.")
        _value(spec, value, path)


def _value(spec: dict[str, Any], value: Any, path: str) -> None:
    kind = spec["type"]
    if kind == "any":
        return
    if kind in ("number", "integer"):
        _number(spec, value, path)
    elif kind == "string":
        if not isinstance(value, str):
            raise IntentInvalid(f"{path} must be {TYPE_WORDS[kind]}.")
        if "enum" in spec:
            if value not in spec["enum"]:
                raise IntentInvalid(f"{path} must be one of {_list(spec['enum'])}.")
        else:
            _string(spec, value, path)
    elif kind == "boolean":
        if not isinstance(value, bool):
            raise IntentInvalid(f"{path} must be {TYPE_WORDS[kind]}.")
    elif kind == "array":
        if not isinstance(value, list):
            raise IntentInvalid(f"{path} must be {TYPE_WORDS[kind]}.")
        if "minItems" in spec and len(value) < spec["minItems"]:
            raise IntentInvalid(f"{path} must have at least {spec['minItems']} items.")
        if "maxItems" in spec and len(value) > spec["maxItems"]:
            raise IntentInvalid(f"{path} must have at most {spec['maxItems']} items.")
        for index, item in enumerate(value):
            if item is None:
                raise IntentInvalid(f"{path}[{index}] must be {TYPE_WORDS.get(spec['items']['type'], 'a value')}.")
            _value(spec["items"], item, f"{path}[{index}]")
    elif kind == "object":
        if not isinstance(value, dict):
            raise IntentInvalid(f"{path} must be {TYPE_WORDS[kind]}.")
        if "properties" in spec:
            _fields(spec["properties"], {k: v for k, v in value.items() if v is not None}, path, path, frozenset())


def _string(spec: dict[str, Any], value: str, path: str) -> None:
    if "minLength" in spec and len(value) < spec["minLength"]:
        raise IntentInvalid(f"{path} must have at least {spec['minLength']} characters.")
    if "maxLength" in spec and len(value) > spec["maxLength"]:
        raise IntentInvalid(f"{path} must have at most {spec['maxLength']} characters.")
    if "chars" in spec:
        charset = _raw()["charsets"][spec["chars"]]
        if any(c not in charset["allowed"] for c in value):
            raise IntentInvalid(f"{path} may contain only {charset['text']}.")
    if "prefixes" in spec and not any(value.startswith(p) and len(value) > len(p) for p in spec["prefixes"]):
        raise IntentInvalid(f"{path} must start with one of {_list(spec['prefixes'])} and have at least one more character.")
    for part in spec.get("forbid", ()):
        if part in value:
            raise IntentInvalid(f"{path} may not contain '{part}'.")


def _number(spec: dict[str, Any], value: Any, path: str) -> None:
    kind = spec["type"]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise IntentInvalid(f"{path} must be {TYPE_WORDS[kind]}.")
    if isinstance(value, float) and not math.isfinite(value):
        raise IntentInvalid(f"{path} must be {TYPE_WORDS[kind]}.")
    if kind == "integer" and isinstance(value, float) and value != int(value):
        raise IntentInvalid(f"{path} must be {TYPE_WORDS[kind]}.")
    if not spec["minimum"] <= value <= spec["maximum"]:
        raise IntentInvalid(f"{path} must be between {number_text(spec['minimum'])} and {number_text(spec['maximum'])}.")
