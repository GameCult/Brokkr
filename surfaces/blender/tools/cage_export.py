"""Write one object of a .blend as a free cage document, the form brokkr_kitbash.shell's sheet takes.

  blender --background --factory-startup --python-exit-code 1 --python surfaces/blender/tools/cage_export.py -- <copy.blend> <object> <out.json>

For reading a cage a person modelled by hand: its vertex budget, faces, creases and poles, and as the reference
of tools/cage_score.py. <copy.blend> is a COPY of the file, made by whoever runs this: the script opens it, reads
one mesh, writes <out.json> (an absolute path) and nothing else, and never saves a .blend. It refuses to start
unless BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS are private (tools/private_dirs.py).

The document: {"object", "modifiers" (type and name, as stacked), "matrixWorld", "sheet"}. sheet is the cage in
the object's own frame, before any modifier: verts as authored (core.sheet snaps the seam when it builds), faces,
creases from the crease_edge attribute, corners from crease_vert, mirror true when the object carries a Mirror
across x (any other Mirror is refused), rim 0 (a boundary edge carries the crease it was given and no more), and
poles as the faces make them (core.poles). The sheet is what core.sheet accepts: a cage it would refuse (a face of
five sides, a fin on the mirror plane) is refused here with its reason.

A free cage's boundary is smoothed as Blender's Boundary Smooth: All smooths it (core.Sheet.boundary), the setting
of the hand-modelled cages this was made to read. A Subdivision set to Keep Corners draws another surface from the
same cage, so an object carrying one is refused, saying how to state its corners.
"""
import importlib.util
import json
import os
import sys
from pathlib import Path

import bpy

SURFACE = Path(__file__).resolve().parents[1]


def load_core():
    spec = importlib.util.spec_from_file_location("brokkr_kitbash_core_tool", SURFACE / "brokkr_kitbash" / "core.py")
    core = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = core
    spec.loader.exec_module(core)
    return core


def export(obj, core) -> dict:
    """The document of a mesh object's cage. Raises core.KitError when the cage is none core.sheet takes."""
    if obj.type != "MESH":
        raise core.KitError(f"{obj.name!r} is a {obj.type}, not a mesh")
    mirrors = [m for m in obj.modifiers if m.type == "MIRROR"]
    if len(mirrors) > 1 or mirrors and (tuple(mirrors[0].use_axis) != (True, False, False) or mirrors[0].mirror_object is not None):
        raise core.KitError(f"{obj.name!r} is mirrored otherwise than once across its own x: a free cage mirrors across x = 0 only")
    kept = [m.name for m in obj.modifiers if m.type == "SUBSURF" and m.boundary_smooth != "ALL"]
    if kept:
        raise core.KitError(f"{obj.name!r} has its Subdivision {kept[0]!r} at Boundary Smooth Keep Corners, and a free cage smooths its boundary through every vertex: "
                            "set it to All and give each corner a vertex crease of 1, which draws the same surface")
    mesh = obj.data
    verts = [[round(float(c), 6) for c in v.co] for v in mesh.vertices]
    creases, corners = mesh.attributes.get("crease_edge"), mesh.attributes.get("crease_vert")
    sheet = {"verts": verts, "faces": [list(p.vertices) for p in mesh.polygons],
             "creases": sorted([*sorted(e.vertices), round(float(creases.data[e.index].value), 4)] for e in mesh.edges if creases.data[e.index].value > 0) if creases else [],
             "corners": [[v.index, round(float(corners.data[v.index].value), 4)] for v in mesh.vertices if corners.data[v.index].value > 0] if corners else [],
             "mirror": bool(mirrors), "rim": 0.0}
    sheet["poles"] = core.poles(sheet)
    core.sheet(sheet)
    return {"object": obj.name, "modifiers": [[m.type, m.name] for m in obj.modifiers], "matrixWorld": core.rows(obj.matrix_world), "sheet": sheet}


def main() -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import private_dirs
    refused = private_dirs.refusal(os.environ, os.path.expanduser("~"), lambda kind: bpy.utils.user_resource(kind))
    if refused:
        raise SystemExit(f"cage_export: {refused}")
    arguments = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(arguments) != 3 or not Path(arguments[2]).is_absolute():
        raise SystemExit("usage: blender --background --factory-startup --python cage_export.py -- <copy.blend> <object> <absolute out.json>")
    blend, name, out = arguments
    core = load_core()
    bpy.ops.wm.open_mainfile(filepath=str(Path(blend).resolve()), load_ui=False, use_scripts=False)
    obj = bpy.data.objects.get(name)
    if obj is None:
        raise SystemExit(f"cage_export: {blend} has no object {name!r}; its meshes: {', '.join(sorted(o.name for o in bpy.data.objects if o.type == 'MESH'))}")
    try:
        document = export(obj, core)
    except core.KitError as error:
        raise SystemExit(f"cage_export: {name!r} is no free cage: {error}") from None
    Path(out).write_text(json.dumps(document, indent=1), encoding="utf-8")
    print("cage_export:", json.dumps({key: core.cage_report(core.sheet(document["sheet"]))[key] for key in ("cageVerts", "cageFaces", "triangles", "creases", "poles", "closed")}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
