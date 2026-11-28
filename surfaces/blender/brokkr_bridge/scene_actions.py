"""Path and file safety for the Blender scene command actions. Stdlib only, no bpy.

What an intent's fields may hold (names, types, enums, bounds) is action_table's. What a path or a glTF
may reach is checked here before bpy is touched, so the rules are testable without Blender. Failures raise
ActionRefused; the target turns the message into a failed receipt.
"""
from __future__ import annotations

import json
import os
import struct
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import unquote

GLTF_EXTENSIONS = (".gltf", ".glb")
STILL_FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".exr": "OPEN_EXR"}


class ActionRefused(ValueError):
    """The intent is malformed or reaches outside what the action may touch."""


WINDOWS_DEVICE_NAMES = frozenset(
    ["CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"]
    + [f"COM{i}" for i in "123456789\u00b9\u00b2\u00b3"] + [f"LPT{i}" for i in "123456789\u00b9\u00b2\u00b3"]
)
MAX_GLTF_JSON_BYTES = 16 * 1024 * 1024


def check_relative(candidate: str, label: str) -> list[str]:
    """The components of a path that is relative, plain and safe on every platform, or ActionRefused.

    Checked as text, the same on Linux and Windows, because the machine that validates is
    not the one whose rules bite: both / and \\ separate; a drive (C:), drive-relative
    (C:foo), UNC (\\\\host), extended (\\\\?\\) or rooted path is refused; so is any ':' at all
    (it also names NTFS alternate data streams, a.glb:stream), a NUL, a .. component,
    a component ending in a dot or space (Windows drops them, so a. is a), and a
    Windows device name (CON, NUL.txt, COM1)."""
    if not candidate:
        raise ActionRefused(f"{label} path is required.")
    if "\0" in candidate:
        raise ActionRefused(f"{label} path contains a NUL.")
    if ":" in candidate:
        raise ActionRefused(f"{label} path may not contain ':' (drive, scheme or stream).")
    if candidate[0] in "/\\":
        raise ActionRefused(f"{label} path must be relative (no leading separator, UNC or extended path).")
    parts = [part for part in candidate.replace("\\", "/").split("/") if part not in ("", ".")]
    if not parts:
        raise ActionRefused(f"{label} path is required.")
    for part in parts:
        if part == "..":
            raise ActionRefused(f"{label} path may not contain '..'.")
        if part[-1] in ". ":
            raise ActionRefused(f"{label} path component {part!r} ends in a dot or space.")
        # Windows reads "CON .txt" as CON: trailing spaces before the first dot do not count.
        if part.split(".")[0].rstrip(" ").upper() in WINDOWS_DEVICE_NAMES:
            raise ActionRefused(f"{label} path component {part!r} is a Windows device name.")
    return parts


def _same(a: Path, b: Path) -> bool:
    return os.path.normcase(str(a)) == os.path.normcase(str(b))


def resolve_inside(root: str, candidate: str, label: str, *, new_file: bool = False) -> Path:
    """The path of candidate under root, or ActionRefused.

    root is the directory configured in the add-on preferences; an empty root means the
    action is not enabled. The candidate is relative (check_relative). No existing
    component between root and the target may be a symlink or junction: each is compared
    with its resolved form, which also catches junctions on Pythons without
    os.path.isjunction. The resolved result must lie inside the resolved root. With
    new_file the target must not exist at all, as a file, a symlink (even a dangling one)
    or a hardlink, so an output can never write through an existing name."""
    if not root:
        raise ActionRefused(f"{label} directory is not configured in the add-on preferences.")
    parts = check_relative(candidate, label)
    base = Path(root).resolve()
    current = base
    for part in parts:
        step = current / part
        try:
            linked = os.path.lexists(step) and not _same(step.resolve(), current / part)
        except OSError:
            # Windows refuses to traverse some junctions outright (WinError 448, untrusted mount point).
            linked = True
        if linked:
            raise ActionRefused(f"{label} path goes through a link at {part!r}.")
        current = step
    try:
        current.resolve().relative_to(base)
    except ValueError:
        raise ActionRefused(f"{label} path is outside the configured {label} directory.") from None
    if new_file and os.path.lexists(current):
        raise ActionRefused(f"{label} path already exists; output actions never overwrite or write through an existing name.")
    return current


def fingerprint(paths: Iterable[Path]) -> tuple:
    """What a re-check compares: each path's resolved name, size and modification time."""
    out = []
    for path in paths:
        stat = path.stat()
        out.append((str(path.resolve()), stat.st_size, stat.st_mtime_ns))
    return tuple(out)


def gltf_references(path: Path) -> list[Path]:
    """Every external file a .gltf or .glb names, checked to exist inside path's folder; [] for self-contained.

    Parses the glTF JSON (the .gltf file, or a .glb's first chunk) and takes every
    buffers[].uri and images[].uri. A data: URI is inline and fine. Anything else is
    percent-decoded and must pass check_relative (so file:, http:, drive, UNC, rooted and
    .. forms are refused), then resolve under the .gltf's own folder (itself already checked under the import root)
    with no link on the way, and must exist."""
    raw = path.read_bytes() if path.suffix.lower() == ".gltf" else _glb_json_chunk(path)
    if len(raw) > MAX_GLTF_JSON_BYTES:
        raise ActionRefused("glTF JSON is too large to check.")
    try:
        document = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise ActionRefused("Import file is not valid glTF JSON.") from None
    if not isinstance(document, dict):
        raise ActionRefused("Import file is not a glTF object.")
    references: list[Path] = []
    here = path.parent.resolve()
    for kind in ("buffers", "images"):
        entries = document.get(kind, [])
        if not isinstance(entries, list):
            raise ActionRefused(f"glTF {kind} is not a list.")
        for entry in entries:
            uri = entry.get("uri") if isinstance(entry, dict) else None
            if uri is None:
                continue
            if not isinstance(uri, str):
                raise ActionRefused(f"glTF {kind} uri is not a string.")
            if uri.lower().startswith("data:"):
                continue
            decoded = unquote(uri)
            relative = "/".join(check_relative(decoded, f"glTF {kind} uri"))
            # path is already under root, so here is too, and resolve_inside keeps the reference under here.
            target = resolve_inside(str(here), relative, f"glTF {kind} uri")
            if not target.exists():
                raise ActionRefused(f"glTF {kind} uri names a file that does not exist: {relative}")
            references.append(target)
    return references


def _glb_json_chunk(path: Path) -> bytes:
    with path.open("rb") as handle:
        header = handle.read(20)
        if len(header) < 20 or header[:4] != b"glTF":
            raise ActionRefused("Import file is not a binary glTF.")
        length, kind = struct.unpack("<I4s", header[12:20])
        if kind != b"JSON" or length > MAX_GLTF_JSON_BYTES:
            raise ActionRefused("Binary glTF does not start with a JSON chunk of a checkable size.")
        data = handle.read(length)
    if len(data) != length:
        raise ActionRefused("Binary glTF is truncated.")
    return data


def still_format(path: Path) -> str:
    try:
        return STILL_FORMATS[path.suffix.lower()]
    except KeyError:
        raise ActionRefused(f"Output path must end in one of {', '.join(STILL_FORMATS)}.") from None


def require_gltf(path: Path) -> None:
    if path.suffix.lower() not in GLTF_EXTENSIONS:
        raise ActionRefused(f"Import path must end in {' or '.join(GLTF_EXTENSIONS)}.")
    if not path.is_file():
        raise ActionRefused("Import path is not an existing file.")
