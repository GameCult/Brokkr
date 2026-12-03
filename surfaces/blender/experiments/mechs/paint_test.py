"""Tests for paint.py and surface.decal, run in Blender; no Brokkr add-on needed.

    blender --background --factory-startup --python-exit-code 1 --python paint_test.py

MIRRORED PLATE. A marking laid by surface.numeral must read left to right from outside the plate whatever mirrors
the plate. The same flat plate is set up five ways: plain; instanced at a negative scale; given a frame carried
through a mirror (left-handed, as a mirroring to_host hands one down); both at once; and with the mirror baked into
its points (mechlib.shell_action's way: the object's matrix stays a turn). The laid "L7" is drawn as a viewer
outside the plate sees it (x to the viewer's right, y up, 4 mm a pixel) and compared with the numerals as the font
writes them: the reading is the overlap of the two masks over their union.

The bound follows lodur:ruling:deterministic-bound-margin. Shipped readings, all five plates: 1.000. The mutant,
surface.decal without its reversal (surface.mirrored made to answer False): the negative-scale plate and the
mirrored-frame plate read 0.209, which is "L7" against its own mirror image; the other three stay at 1.000. BOUND
is the geometric mean of 1.000 and 0.209, 0.46: 2.2 under the shipped reading, 2.2 over the mutant's. `--mutant`
runs the mutant and exits 0 only if it is caught on exactly those two plates.

GLASS. Every GLASS preset builds, keeps Cycles' specular off (Reflect 0: see paint.py's header for why), and
apply() gives an optic the lens and a pane the pane glass by size.
LEGIBILITY. A mark material carries its preset's Legibility; an armour material carries 0.
"""
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import paint
import surface as S

BOUND = 0.46
TEXT = "L7"          # of the pairs tried, the least like its own mirror image: 0.21 (27: 0.37; 03: 0.62)
PIXEL = 0.004
MUTANT = "--mutant" in sys.argv
MIRROR = Matrix.Diagonal((-1.0, 1.0, 1.0, 1.0))


def plate(name, world=Matrix.Identity(4), baked=False):
    """A 1.2 x 0.8 m plate in its own xy plane, outside toward +z, walled inward like a massing.plate. baked: the
    mirror about x written into its points, its faces turned back so the outside stays +z."""
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=6, y_segments=4, size=0.5, matrix=Matrix.Diagonal((1.2, 0.8, 1.0, 1.0)))
    if baked:
        bmesh.ops.transform(bm, matrix=MIRROR, verts=bm.verts[:])
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.normal_update()
    assert all(f.normal.z > 0.99 for f in bm.faces), name
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    mod = obj.modifiers.new("Kit Solidify", "SOLIDIFY")
    mod.thickness, mod.offset = 0.04, -1.0
    obj.matrix_world = world
    M.update()
    return obj


def raster(tris, span=0.6):
    """Triangles in (right, up) metres, centred on their bounding box, as a boolean image `span` metres square."""
    tris = np.asarray(tris, dtype=np.float64)
    tris -= (tris.reshape(-1, 2).min(0) + tris.reshape(-1, 2).max(0)) / 2
    n = int(span / PIXEL)
    centres = (np.arange(n) + 0.5) * PIXEL - span / 2
    px, py = np.meshgrid(centres, centres[::-1])
    mask = np.zeros((n, n), bool)
    for a, b, c in tris:
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-12:
            continue
        u = ((b[1] - c[1]) * (px - c[0]) + (c[0] - b[0]) * (py - c[1])) / d
        v = ((c[1] - a[1]) * (px - c[0]) + (a[0] - c[0]) * (py - c[1])) / d
        mask |= (u >= 0) & (v >= 0) & (u + v <= 1)
    return mask


def seen(obj, outward, up):
    """A mesh object's triangles as a viewer outside sees them: `outward` and `up` in the world."""
    right = Vector(up).cross(Vector(outward)).normalized()
    mesh = obj.data
    mesh.calc_loop_triangles()
    world = obj.matrix_world
    pts = [world @ v.co for v in mesh.vertices]
    return [[(pts[i].dot(right), pts[i].dot(Vector(up))) for i in tri.vertices] for tri in mesh.loop_triangles]


def written(text, height):
    """The numerals as the font writes them, x right and y up: what a reader expects."""
    curve = bpy.data.curves.new("written", "FONT")
    try:
        curve.font = bpy.data.fonts.load(S.FONT, check_existing=True)
    except RuntimeError:
        pass
    curve.body, curve.align_x, curve.align_y, curve.size = text, "CENTER", "CENTER", height / 0.72
    holder = bpy.data.objects.new("written", curve)
    bpy.context.scene.collection.objects.link(holder)
    M.update()
    mesh = bpy.data.meshes.new_from_object(holder.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    mesh.calc_loop_triangles()
    tris = [[tuple(mesh.vertices[i].co.xy) for i in tri.vertices] for tri in mesh.loop_triangles]
    bpy.data.objects.remove(holder, do_unlink=True)
    return raster(tris)


def reading(mask, truth):
    return float((mask & truth).sum() / (mask | truth).sum())


def mirrored_plate():
    M.MATS["marking"] = paint.material("marking", "mark", "mcr3")
    truth = written(TEXT, 0.3)
    own = reading(truth[:, ::-1], truth)
    print(f"READING the numerals against their own mirror image: {own:.3f}", flush=True)
    if MUTANT:
        S.mirrored = lambda *matrices: False
    cases = {  # name: (world, frame's mirror, baked)
        "plain": (Matrix.Identity(4), False, False),
        "negative scale": (Matrix.Translation((3, 0, 0)) @ MIRROR, False, False),
        "mirrored frame": (Matrix.Translation((6, 0, 0)), True, False),
        "scale and frame": (Matrix.Translation((9, 0, 0)) @ MIRROR, True, False),
        "baked mirror": (Matrix.Translation((12, 0, 0)), False, True),
    }
    readings = {}
    for name, (world, flip, baked) in cases.items():
        obj = plate("Plate." + name.replace(" ", "_"), world, baked)
        skin = S.Skin(obj)
        frame = S._frame(*skin.nearest((0, 0, 0)), (0, 1, 0))
        if flip:
            frame = MIRROR @ frame
        mark = S.numeral(skin, frame, TEXT, 0.3)
        M.update()
        readings[name] = reading(raster(seen(mark, (0, 0, 1), (0, 1, 0))), truth)       # every mirror here is about x: outside stays +z, up stays +y
        print(f"READING {name}: {readings[name]:.3f}", flush=True)
    failed = [name for name, r in readings.items() if r < BOUND]
    if MUTANT:
        assert sorted(failed) == ["mirrored frame", "negative scale"], f"the mutant must fail on the two mirrored plates, failed on {failed}"
        worst = max(readings[name] for name in failed)
        assert BOUND / worst >= 1.2, f"bound {BOUND} is within 1.2 of the mutant's {worst:.3f}"
    else:
        assert not failed, f"read backwards: {failed}"
        assert min(readings.values()) / BOUND >= 1.2, f"bound {BOUND} is within 1.2 of the shipped {min(readings.values()):.3f}"
    assert paint.mirrored(MIRROR) and not paint.mirrored(MIRROR, MIRROR) and paint.mirrored(MIRROR.to_3x3(), Matrix.Rotation(1.0, 4, "Z")) or MUTANT


def glass_and_legibility():
    for name in paint.GLASS:
        mat = paint.glass("test_" + name, name)
        group = mat.node_tree.nodes["Group"]
        assert group.inputs["Reflect"].default_value == 0.0, name
        assert group.outputs["Emission"].links and group.outputs["Normal"].links, name
    small, big = plate("Lens"), plate("Pane")
    small.scale = (0.1, 0.1, 0.1)
    M.update()
    for obj in (small, big):
        obj.data.materials.append(bpy.data.materials.get("glass") or bpy.data.materials.new("glass"))
    swapped = paint.apply("mcr3", objects=[small, big], glass="amber")
    assert small.material_slots[0].material["paint_glass"] == "lens" and big.material_slots[0].material["paint_glass"] == "amber", swapped
    assert paint.apply("breaker", objects=[small, big], glass="smoked") and big.material_slots[0].material["paint_glass"] == "smoked", "a painted glass must repaint"
    mark, armour = paint.material("t_mark", "mark", "breaker"), paint.material("t_armour", "armour", "breaker")
    assert mark.node_tree.nodes["Group"].inputs["Legibility"].default_value == paint.PRESETS["breaker"]["mark"]["legibility"] > 0
    assert armour.node_tree.nodes["Group"].inputs["Legibility"].default_value == 0.0
    assert paint.material("t_plain", "mark", "breaker", legibility=0.0).node_tree.nodes["Group"].inputs["Legibility"].default_value == 0.0


bpy.ops.wm.read_factory_settings(use_empty=True)
mirrored_plate()
if not MUTANT:
    glass_and_legibility()
print("PAINT TEST", "mutant caught" if MUTANT else "passed", flush=True)
