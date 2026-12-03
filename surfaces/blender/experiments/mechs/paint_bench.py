"""The glass and marking bench for paint.py: one small hull with a domed canopy in hoops, a flat framed pane and an
optic in a bezel, under mechlib.stage_field, rendered once per tile of catalog_glass.png (paint_sheets.py lays
them out). No Brokkr add-on needed.

    blender --background --factory-startup --python paint_bench.py      MECH_OUT takes bench/<tile>.png
    PAINT_BENCH=tile,tile,...  renders only those tiles; PAINT_SAMPLES (default 48), PAINT_WIDTH (default 720)

Tiles
  cause_*      why glass rendered pale, on mechlib's own "glass" (roughness 0.04, a full coat): as it was; with the
               key light hidden from glossy rays; under the world alone; and paint's two cures, the MechGlass (its
               reflection painted) and a MechGlass with Reflect 1 behind shield().
  glass_*      each GLASS preset on the canopy and the pane; the optic takes lens, or lens_amber under glass_amber.
  mark_*       the numeral 03 on a plate and on its mirror image (a negative scale): surface.decal as it was (the
               mutant: mirrored() answering False) and as it is.
  legible      the 27 under breaker's paint, on plates leaning 50 degrees back, at Legibility 0, 0.4, 0.75 (the
               preset's) and 1.5.
"""
import math
import os
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import paint
import surface as S

OUT = Path(os.environ["MECH_OUT"]) / "bench"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)
ONLY = [t for t in os.environ.get("PAINT_BENCH", "").split(",") if t]
SAMPLES, WIDTH = int(os.environ.get("PAINT_SAMPLES", 48)), int(os.environ.get("PAINT_WIDTH", 720))
T = Matrix.Translation


def mesh_object(name, bm, mat, smooth=False):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    for f in bm.faces:
        f.smooth = smooth
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    mesh.materials.append(M.MATS[mat])
    return obj


def box(name, at, size, mat, turn=Matrix.Identity(4)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=T(at) @ turn @ Matrix.Diagonal((*size, 1.0)))
    return mesh_object(name, bm, mat)


def hull():
    """A 2.4 m hull: canopy on its deck, a pane in its raked brow, an optic in its nose."""
    box("Hull", (0, 0, 1.0), (2.4, 3.2, 1.6), "khaki")
    box("Hull.brow", (0, 1.25, 2.02), (1.9, 0.9, 0.5), "khaki", Matrix.Rotation(math.radians(-24), 4, "X"))
    # the canopy: half an ellipsoid, three hoops and a spine over it
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=1.0, matrix=T((0, -0.35, 1.78)) @ Matrix.Diagonal((0.62, 1.05, 0.58, 1.0)))
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, 1.8), plane_no=(0, 0, -1), clear_outer=True)
    mesh_object("Canopy.glass", bm, "glass", smooth=True)
    for k, y in enumerate((-0.95, -0.35, 0.25)):
        bm = bmesh.new()
        w = 0.62 * math.sqrt(max(1 - ((y + 0.35) / 1.05) ** 2, 0.0))
        ring = [(1.03 * w * math.cos(a), y, 1.78 + 1.03 * 0.58 * math.sqrt(max(1 - ((y + 0.35) / 1.05) ** 2, 0.0)) * math.sin(a)) for a in (math.radians(6 * i) for i in range(31))]
        for a, b in zip(ring, ring[1:]):
            quad = [bm.verts.new((a[0], a[1] - 0.035, a[2])), bm.verts.new((b[0], b[1] - 0.035, b[2])), bm.verts.new((b[0], b[1] + 0.035, b[2])), bm.verts.new((a[0], a[1] + 0.035, a[2]))]
            bm.faces.new(quad)
        obj = mesh_object(f"Canopy.hoop{k}", bm, "gunmetal")
        mod = obj.modifiers.new("Solidify", "SOLIDIFY")
        mod.thickness, mod.offset = 0.05, 1.0
    box("Canopy.sill", (0, -0.35, 1.8), (1.36, 2.2, 0.08), "gunmetal")
    # the pane in the brow, framed
    turn = Matrix.Rotation(math.radians(-24), 4, "X")
    face = T((0, 1.25, 2.02)) @ turn
    box("Brow.glass", face @ Vector((0, 0.451, 0.0)), (1.5, 0.012, 0.32), "glass", turn)
    for k, x in enumerate((-0.78, -0.26, 0.26, 0.78)):
        box(f"Brow.bar{k}", face @ Vector((x, 0.47, 0.0)), (0.06, 0.05, 0.4), "khaki", turn)
    for k, z in enumerate((-0.19, 0.19)):
        box(f"Brow.rail{k}", face @ Vector((0, 0.47, z)), (1.62, 0.05, 0.06), "khaki", turn)
    # the optic in the nose: a bezel, a domed glass
    for k, (r, d) in enumerate(((0.2, 0.1), (0.16, 0.14))):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=r, radius2=r, depth=d, matrix=T((0.7, 1.6 + 0.5 * d, 0.9)) @ Matrix.Rotation(math.radians(90), 4, "X"))
        mesh_object(f"Optic.bezel{k}", bm, "gunmetal")
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0, matrix=T((0.7, 1.7, 0.9)) @ Matrix.Diagonal((0.14, 0.07, 0.14, 1.0)))
    mesh_object("Optic.glass", bm, "glass", smooth=True)


def plate(name, world, mat="khaki", lean=0.0):
    """A 1.5 x 1.0 m plate standing in the world's xz plane, outside toward -y (the camera), walled inward; `lean`
    degrees back from upright, where dust and film settle on it."""
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=6, y_segments=4, size=0.5, matrix=Matrix.Diagonal((1.5, 1.0, 1.0, 1.0)))
    obj = mesh_object(name, bm, mat)
    mod = obj.modifiers.new("Kit Solidify", "SOLIDIFY")
    mod.thickness, mod.offset = 0.06, -1.0
    obj.matrix_world = world @ Matrix.Rotation(math.radians(90 - lean), 4, "X")
    M.update()
    return obj


def numeral(obj, text, height):
    skin = S.Skin(obj)
    mark = S.numeral(skin, S._frame(*skin.nearest((0, 0, 0)), (0, 1, 0)), text, height)
    skin.commit()
    return mark


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    M.MATS.clear()
    for name, color, metallic in (("khaki", (0.105, 0.1, 0.075), 0.0), ("gunmetal", (0.045, 0.047, 0.045), 0.75)):
        M.material(name, color, metallic, 0.6)
    M.material("glass", (0.01, 0.015, 0.02), 0.0, 0.04, coat=1.0)         # mechlib.materials()'s own glass
    M.material("marking", (0.6, 0.6, 0.55), 0.0, 0.8)
    M.mud_ground()


def stage():
    rig, cam, centre, radius = M.stage_field(SAMPLES)
    return rig, cam, radius


def render(tag, rig, cam, radius, azimuth=32.0, elevation=24.0, margin=0.6, size=None):
    M.shot(rig, cam, radius, azimuth, elevation, OUT / f"{tag}.png", size or (WIDTH, int(WIDTH * 0.75)), margin=margin, lens=70.0)


def wanted(tag):
    return not ONLY or tag in ONLY


# --- the cause, and the cures
CAUSE = {"cause_asbuilt": {}, "cause_key_hidden": {"hide": ("Sun",)}, "cause_world_only": {"hide": ("Sun", "Bounce", "Back"), "off": True},
         "cause_painted": {"glass": "smoked"}, "cause_shielded": {"glass": {"reflect": 1.0}}}
for tag, how in CAUSE.items():
    if not wanted(tag):
        continue
    fresh()
    hull()
    paint.apply("mcr3", roles=None if "glass" in how else {"glass": None}, glass=how.get("glass", "smoked"), lens=how.get("glass", "smoked"))
    rig, cam, radius = stage()
    for name in how.get("hide", ()):
        if how.get("off"):
            bpy.data.objects[name].hide_render = True
        else:
            bpy.data.objects[name].visible_glossy = False
    if "glass" in how:
        print("SHIELDED", [o.name for o in paint.shield()] if isinstance(how["glass"], dict) else "none: the reflection is painted", flush=True)
    render(tag, rig, cam, radius)

# --- the presets
for preset in paint.GLASS:
    tag = f"glass_{preset}"
    close = {"smoked": "lens", "amber": "lens_amber"}.get(preset)
    if preset.startswith("lens") or not (wanted(tag) or (close and wanted(close))):
        continue
    fresh()
    hull()
    paint.apply("mcr3", glass=preset, lens="lens_amber" if preset == "amber" else "lens")
    rig, cam, radius = stage()
    render(tag, rig, cam, radius)
    if close and wanted(close):        # the optic close: lens on smoked, lens_amber on amber
        target = Vector((0.7, 1.7, 0.9))
        rig.rotation_euler = (0, 0, math.radians(180 + 20))
        M.update()
        a, e = math.radians(20), math.radians(8)
        pos = target + 1.5 * Vector((-math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))
        cam.data.lens = 70.0
        cam.matrix_world = T(pos) @ (target - pos).to_track_quat("-Z", "Y").to_matrix().to_4x4()
        bpy.context.scene.render.filepath = str(OUT / f"{close}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDERED", bpy.context.scene.render.filepath, flush=True)

# --- markings on a plate and its mirror image
kept = S.mirrored
for tag, answer in (("mark_before", lambda *matrices: False), ("mark_after", kept)):
    if not wanted(tag):
        continue
    fresh()
    S.mirrored = answer
    for name, world in (("PlateL", T((-0.85, 0, 0.6))), ("PlateR", T((0.85, 0, 0.6)) @ Matrix.Diagonal((-1.0, 1.0, 1.0, 1.0)))):
        numeral(plate(name, world), "03", 0.5)
    S.mirrored = kept
    paint.apply("mcr3", ground=-3.0)          # the plates stand in for a wing: clear of the mud
    rig, cam, radius = stage()
    render(tag, rig, cam, radius, azimuth=180.0, elevation=4.0, margin=0.42, size=(WIDTH, int(WIDTH * 0.5)))

if wanted("legible"):
    fresh()
    marks = {}
    for k, value in enumerate((0.0, 0.4, 0.75, 1.5)):
        marks[numeral(plate(f"Plate{k}", T((1.7 * (k - 1.5), 0, 0.6)), lean=50.0), "27", 0.5)] = value
    paint.apply("breaker", ground=-3.0)
    for mark, value in marks.items():
        mark.material_slots[0].material = paint.material(f"paint_breaker_mark_{value}", "mark", "breaker", legibility=value, ground_z=-3.0)
    rig, cam, radius = stage()
    render("legible", rig, cam, radius, azimuth=180.0, elevation=14.0, margin=0.3, size=(int(WIDTH * 1.6), int(WIDTH * 0.4)))
print("BENCH done", flush=True)
