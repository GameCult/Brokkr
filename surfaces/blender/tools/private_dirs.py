"""Whether a Blender about to be driven by a script has user directories of its own. Stdlib only.

A script that enables add-ons or saves preferences in a person's own Blender folders changes her Blender. The
three variables below point Blender at other folders; BLENDER_USER_RESOURCE_PATH does not (Blender 5.3 ignores it).
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Mapping

VARIABLES = {"BLENDER_USER_CONFIG": "CONFIG", "BLENDER_USER_EXTENSIONS": "EXTENSIONS", "BLENDER_USER_SCRIPTS": "SCRIPTS"}


def own_blender_roots(environ: Mapping[str, str], home: str) -> list[Path]:
    """Where a person's own Blender keeps its folders on Windows, Linux and macOS, for this environment."""
    roots = [Path(home) / ".config" / "blender", Path(home) / "Library" / "Application Support" / "Blender"]
    for variable in ("APPDATA", "XDG_CONFIG_HOME"):
        if environ.get(variable):
            roots.append(Path(environ[variable]) / ("Blender Foundation" if variable == "APPDATA" else "blender"))
    return roots


def _inside(path: Path, root: Path) -> bool:
    a, b = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(root))
    return a == b or a.startswith(b + os.sep)


def refusal(environ: Mapping[str, str], home: str, resource: Callable[[str], str] | None = None) -> str | None:
    """None when the three variables are set to folders outside every own-Blender root, and, given Blender's
    own answer (resource('CONFIG') and so on, bpy.utils.user_resource), Blender is really using them; otherwise
    the sentence to refuse with."""
    for variable, kind in VARIABLES.items():
        value = environ.get(variable)
        if not value:
            return f"{variable} is not set: run in private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories"
        for root in own_blender_roots(environ, home):
            if _inside(Path(value), root):
                return f"{variable} is {value}, inside a person's own Blender folder ({root}): point it at a scratch directory"
        if resource is not None:
            used = resource(kind)
            if not used or not _inside(Path(used), Path(value)):
                return f"Blender uses {used or 'no folder'} for {kind}, not {variable} ({value}): refusing to touch it"
    return None
