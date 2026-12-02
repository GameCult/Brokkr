"""Live proof, in a background Blender, that every brokkr_mesh_polish row is admitted by Brokkr as a host action
and does what its doc says to real bpy meshes and images. Not part of the unittest run: it needs Blender.

  blender --background --factory-startup --python-exit-code 1 --python surfaces/blender/tests/live/mesh_polish.py -- <out>

Run it with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories (it refuses
without them). Every action is sent through BrokkrBlenderTarget.run_intent, as tools/run_intents.py sends it.
With BROKKR_POLISH_HULLS=<a directory of generated .glb hulls> it also repairs each and checks that no face was
turned. Writes <out>.result.json and exits 1 when a check failed. The checks run inside one try: an uncaught error is a failed check that names
the check before it, the checks are printed and the result file written whatever happened, and the exit is 1 with or
without --python-exit-code.
"""
import json
import math
import os
import sys
import traceback
import types
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

SURFACE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SURFACE / "tools"))
import private_dirs  # noqa: E402

_refused = private_dirs.refusal(os.environ, os.path.expanduser("~"), lambda kind: bpy.utils.user_resource(kind))
if _refused:
    raise SystemExit(_refused)
OUT = sys.argv[sys.argv.index("--") + 1]
package = types.ModuleType("brokkr_bridge")
package.__path__ = [str(SURFACE / "brokkr_bridge")]
sys.modules["brokkr_bridge"] = package
from brokkr_bridge import blender_target as bt  # noqa: E402

import addon_utils  # noqa: E402

sys.path.append(str(SURFACE))
bpy.ops.wm.read_factory_settings(use_empty=True)
addon_utils.enable("brokkr_mesh_polish", default_set=True)
target = bt.BrokkrBlenderTarget(bpy)
target.reload_host_actions()
R = {"blender": bpy.app.version_string, "checks": [], "hostErrors": target.host_actions()[1],
     "hostRows": [row["name"] for row in target.host_actions()[0]]}
COUNT = [0]
RATIO_BOUND, DEFICIT_BOUND, SHADE_BOUND = 1.906, 0.136, 0.684  # each derived where it is used


def check(name, ok, detail=None):
    try:
        json.dumps(detail, default=str)
    except TypeError:  # a detail keyed by tuples: the result file takes it as text, so a failed check is written and not a crash
        detail = repr(detail)
    R["checks"].append({"name": name, "ok": bool(ok), "detail": detail})


def send(action, **fields):
    COUNT[0] += 1
    receipt = target.run_intent(bpy.context, {"commandId": f"live-{COUNT[0]}", "requestedBy": "test/driver", "action": action, **fields})
    result = json.loads(receipt["hostResult"]) if receipt.get("hostResult") else None
    return receipt, result


def new_object(name, build, image=None):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bm.loops.layers.uv.new("UVMap")  # calc_uvs fills a layer that exists
    build(bm)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    if image is not None:
        material = bpy.data.materials.new(name)
        material.use_nodes = True
        node = material.node_tree.nodes.new("ShaderNodeTexImage")
        node.image = image
        shader = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        material.node_tree.links.new(node.outputs["Color"], shader.inputs["Base Color"])
        mesh.materials.append(material)
    return obj


def new_image(name, pixels):
    height, width = pixels.shape[:2]
    image = bpy.data.images.new(name, width, height, alpha=False)
    image.colorspace_settings.name = "Non-Color"  # stored values are the paint: the checks read them back as written
    rgba = np.ones((height, width, 4), dtype=np.float32)
    rgba[..., :3] = pixels
    image.pixels.foreach_set(rgba.reshape(-1))
    return image


def pixels_of(obj):
    image = obj.material_slots[0].material.node_tree.nodes["Image Texture"].image
    flat = np.empty(image.size[0] * image.size[1] * 4, dtype=np.float32)
    image.pixels.foreach_get(flat)
    return flat.reshape(image.size[1], image.size[0], 4)[..., :3], image


try:
    check("host file admitted", not R["hostErrors"] and len(R["hostRows"]) == 7, R["hostErrors"] or R["hostRows"])

    # --- audit and repair: a generator's sphere, torn at every edge, half its faces wound inside out under outward
    # --- custom normals, is welded back into one closed shell with no face turned and its shading normals intact ------
    size = 256
    rows = np.clip(((np.arange(size) + 0.5) / size - 0.1) / 0.8, 0.0, 1.0)  # latitude: 0 at the south pole, 1 at the north
    baked = np.repeat((0.8 * (0.2 + 0.8 * rows))[:, None, None], size, axis=1) * np.ones((1, 1, 3))


    def ball(bm):
        bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=1.0, calc_uvs=True)
        layer = bm.loops.layers.uv.active
        for face in bm.faces:  # the island sits inside the texture with a margin, as a generator's atlas does
            for loop in face.loops:
                loop[layer].uv = loop[layer].uv * 0.8 + Vector((0.1, 0.1))


    sphere = new_object("Ball", ball, new_image("ball_bake", baked.astype(np.float32)))
    sphere.data.polygons.foreach_set("use_smooth", [True] * len(sphere.data.polygons))
    torn = bmesh.new()
    torn.from_mesh(sphere.data)
    bmesh.ops.split_edges(torn, edges=torn.edges[:])
    inside_out = [f for f in torn.faces if f.calc_center_median().x > 0]
    reversed_faces, reversed_triangles = len(inside_out), sum(len(f.verts) - 2 for f in inside_out)
    bmesh.ops.reverse_faces(torn, faces=inside_out)
    torn.to_mesh(sphere.data)
    torn.free()
    sphere.data.normals_split_custom_set([tuple(sphere.data.vertices[loop.vertex_index].co.normalized()) for loop in sphere.data.loops])


    def polygon_normals(mesh):
        flat = np.empty(len(mesh.polygons) * 3, dtype=np.float32)
        mesh.polygons.foreach_get("normal", flat)
        return flat.reshape(-1, 3)


    def shading_error(mesh):
        """The worst angle, in degrees, between a corner's shading normal and the sphere's own outward direction."""
        flat = np.empty(len(mesh.loops) * 3, dtype=np.float32)
        mesh.corner_normals.foreach_get("vector", flat)
        outward = np.array([mesh.vertices[loop.vertex_index].co.normalized() for loop in mesh.loops])
        return float(np.degrees(np.arccos(np.clip((flat.reshape(-1, 3) * outward).sum(axis=1), -1, 1))).max())


    receipt, before = send("brokkr_mesh_polish.audit", object_name="Ball")
    check("audit: accepted, no undo step", receipt["status"] == "accepted" and not receipt.get("undoLabel"), receipt["message"])
    check("audit: welded topology sees one closed shell in the torn sphere",
          before["Ball"]["shells"] == 1 and before["Ball"]["boundaryEdges"] == 0 and before["Ball"]["nonManifoldEdges"] == 0, before["Ball"])
    check("audit: texture and UV facts", before["Ball"]["baseColorSize"] == [size, size] and before["Ball"]["uvOverlap"] < 0.02
          and before["Ball"]["texelDensityMedian"] > 0 and 0.55 < before["Ball"]["uvCoverage"] < 0.64, before["Ball"])  # an 0.8 x 0.8 island less the pole gaps
    check("audit: counts the triangles wound against their shading normals, and none of them as a mirrored texture",
          reversed_triangles > 1000 and before["Ball"]["windingAgainstNormals"] == reversed_triangles
          and before["Ball"]["uvMirroredTriangles"] == 0, [reversed_triangles, before["Ball"].get("windingAgainstNormals"), before["Ball"].get("uvMirroredTriangles")])
    torn_vertices, normals_before = len(sphere.data.vertices), polygon_normals(sphere.data)
    receipt, repaired = send("brokkr_mesh_polish.repair", object_name="Ball")
    check("repair: accepted as one undo step", receipt["status"] == "accepted" and "repair" in receipt.get("undoLabel", ""), receipt)
    check("repair: welds the torn vertices", repaired["changes"]["welded"] == torn_vertices - len(sphere.data.vertices)
          and len(sphere.data.vertices) == 48 * 23 + 2, repaired)
    check("repair: every edge has two faces again", len(sphere.data.edges) == 48 * 23 + 48 * 24, len(sphere.data.edges))
    normals_after = polygon_normals(sphere.data)
    turned = int(((normals_before * normals_after).sum(axis=1) < 0).sum()) if len(normals_before) == len(normals_after) else -1
    R["winding"] = {"reversedTriangles": reversed_triangles, "turnedByDefaultRepair": turned, "shadingErrorDegrees": shading_error(sphere.data)}
    check("repair: by default turns no face (a single-sided material would cull a turned one)",
          turned == 0 and repaired["changes"]["windingFlipped"] == 0
          and repaired["after"]["windingAgainstNormals"] == repaired["before"]["windingAgainstNormals"] == reversed_triangles, [turned, repaired])
    check("repair: the shading normals survive the weld", "custom_normal" in sphere.data.attributes and R["winding"]["shadingErrorDegrees"] < 0.5
          and not repaired["changes"]["customNormalsDropped"], R["winding"])

    # --- delight: a bake that darkens with latitude is levelled, reading the shading normals, not the windings --------
    receipt, lit = send("brokkr_mesh_polish.delight", object_name="Ball", clusters=1, fit_size=128, occlusion_rays=8, max_gain=8)
    after_pixels, after_image = pixels_of(sphere)
    column = after_pixels[:, size // 2, 0]
    north, south = int(size * (0.1 + 0.8 * 0.9)), int(size * (0.1 + 0.8 * 0.1))  # rows at latitude 0.9 and 0.1
    ratio_before = float(baked[north, 0, 0] / baked[south, 0, 0])
    ratio_after = float(column[north] / column[south])
    # On the island's left border the gain field meets texels no triangle covers. With the field filled outward the
    # border reads as the middle of the row does; left unfilled, the neutral gain of the uncovered texels bleeds in.
    border = int(math.ceil(size * 0.1))
    deficit = float(np.median(1.0 - after_pixels[south - 8:south + 8, border, 0] / after_pixels[south - 8:south + 8, size // 2, 0]))
    R["delight"] = {"report": lit, "ratioBefore": ratio_before, "ratioAfter": ratio_after, "borderDeficit": deficit}
    check("delight: accepted, new packed image on the material, in the old image's colour space", receipt["status"] == "accepted"
          and after_image.name == "ball_bake.delit" and after_image.packed_file is not None
          and after_image.colorspace_settings.name == "Non-Color", [receipt["message"], after_image.colorspace_settings.name])
    check("delight: finds the baked light", lit["explainedByLight"]["before"] > 0.5 and lit["before"]["upDownLuminanceRatio"] > 2.0, lit)
    # bound: shipped ratioAfter 1.114; a no-op leaves 3.261 and so do normals taken from the windings (the inside-out half
    # cancels the light the fit could find): sqrt(1.114 * 3.261) = 1.906
    check("delight: levels top against bottom", ratio_before > RATIO_BOUND * 1.2 and ratio_after < RATIO_BOUND / 1.2, [ratio_before, ratio_after])
    # bound: shipped deficit 0.000, an unfilled gain field leaves 0.164; the shipped reading being zero, the bound sits 1.2 under the mutant: 0.136
    check("delight: the gain reaches the island's border unweakened", abs(deficit) < DEFICIT_BOUND, deficit)

    receipt, rewound = send("brokkr_mesh_polish.repair", object_name="Ball", recalc_normals=True, sharp_angle=30)
    check("repair: recalc_normals rewinds the inside-out half and says how many faces it turned",
          receipt["status"] == "accepted" and rewound["changes"]["windingFlipped"] == reversed_faces
          and rewound["changes"]["customNormalsDropped"] and "custom_normal" not in sphere.data.attributes
          and rewound["after"]["windingAgainstNormals"] == 0, rewound)

    # --- repair: only holes up to the size asked are filled, and only shells below the share asked are dropped -----
    def holey(bm):
        bmesh.ops.create_grid(bm, x_segments=6, y_segments=6, size=3.0, calc_uvs=True)  # 36 quads, each 1 x 1
        at = lambda face: (round(face.calc_center_median().x, 1), round(face.calc_center_median().y, 1))
        small = [f for f in bm.faces if at(f) == (1.5, 1.5)]  # one quad inside: a 4-edge hole
        large = [f for f in bm.faces if at(f)[0] in (-1.5, -0.5) and at(f)[1] in (-1.5, -0.5)]  # a 2 x 2 block: an 8-edge hole
        bmesh.ops.delete(bm, geom=small + large, context="FACES")
        bm.faces.new([bm.verts.new(co) for co in ((9.0, 9.0, 0.0), (9.2, 9.0, 0.0), (9.0, 9.2, 0.0))])  # a far chip: 0.02 of area against 31


    sheet = new_object("Sheet", holey)
    flipped_sheet = bmesh.new()  # the generator's sheet faces down: a fill must follow it, whichever way Blender would guess
    flipped_sheet.from_mesh(sheet.data)
    bmesh.ops.reverse_faces(flipped_sheet, faces=flipped_sheet.faces[:])
    flipped_sheet.to_mesh(sheet.data)
    flipped_sheet.free()
    TILT = (0.6, 0.0, -0.8)  # the generator's shading normals lean: the old faces must keep them, a fill must not borrow them
    sheet.data.normals_split_custom_set([TILT] * len(sheet.data.loops))
    receipt, mended = send("brokkr_mesh_polish.repair", object_name="Sheet", fill_holes_sides=4, min_shell_area=0.01)
    R["mend"] = mended
    check("repair: fills the 4-edge hole, leaves the 8-edge hole and the rim, drops the chip",
          receipt["status"] == "accepted" and mended["changes"]["holesFilled"] == 1 and mended["changes"]["shellsRemoved"] == 1
          and mended["after"]["shells"] == 1 and mended["after"]["boundaryEdges"] == 24 + 8, mended)
    facing = polygon_normals(sheet.data)[:, 2]
    check("repair: a filled hole is wound as the faces around it", len(facing) == 31 * 1 + 2 and bool((facing < -0.9).all()), [len(facing), float(facing.max())])
    shading = np.empty(len(sheet.data.loops) * 3, dtype=np.float32)
    sheet.data.corner_normals.foreach_get("vector", shading)
    shading = shading.reshape(-1, 3)
    fill_loops = [i for polygon in sheet.data.polygons if abs(polygon.center.x - 1.5) < 0.4 and abs(polygon.center.y - 1.5) < 0.4 for i in polygon.loop_indices]
    old_loops = [i for i in range(len(shading)) if i not in set(fill_loops)]
    check("repair: old faces keep their shading normals through the weld and the fill; the fill is shaded by its own direction",
          len(fill_loops) == 6 and np.allclose(shading[old_loops], TILT, atol=1e-3) and np.allclose(shading[fill_loops], (0.0, 0.0, -1.0), atol=1e-3),
          [len(fill_loops), shading[fill_loops].tolist()[:2], shading[old_loops[0]].tolist()])
    bpy.data.objects.remove(sheet)

    # --- delight: darkness that follows occlusion is levelled ---------------------------------------------------------
    def pair(bm):
        layer = bm.loops.layers.uv.active
        for side in (-1.0, 1.0):  # two unit spheres 0.1 apart: their facing sides occlude each other
            made = bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0, calc_uvs=True, matrix=Matrix.Translation((side * 1.05, 0, 0)))
            for face in {f for v in made["verts"] for f in v.link_faces}:
                for loop in face.loops:
                    loop[layer].uv = Vector((loop[layer].uv.x * 0.5 + (0.0 if side < 0 else 0.5), loop[layer].uv.y))


    import brokkr_mesh_polish as polish  # noqa: E402  the fixture's bake uses the add-on's own occlusion, so the light is exactly what it can explain

    twins = new_object("Twins", pair, new_image("twins_bake", np.ones((size, size, 3), dtype=np.float32)))
    twins.data.polygons.foreach_set("use_smooth", [True] * len(twins.data.polygons))
    twin = polish.arrays(twins)
    twin_sky = polish.ambient_occlusion(twin["V"], twin["T"], twin["N"], 64, 0.35 * float(np.linalg.norm(twin["V"].max(axis=0) - twin["V"].min(axis=0))))
    owner, bary, _ = polish.core.rasterize(twin["UV"], size)
    sky_map = polish.core.interpolate(owner, bary, twin_sky[twin["T"]][..., None])[..., 0]
    occluded, open_sky = (owner >= 0) & (sky_map < 0.6), (owner >= 0) & (sky_map > 0.95)
    twin_bake = np.where((owner >= 0)[..., None], 0.8 * np.clip(sky_map, 0.05, 1.0)[..., None], 0.5) * np.ones((1, 1, 3))
    flat = np.ones((size, size, 4), dtype=np.float32)
    flat[..., :3] = twin_bake
    bpy.data.images["twins_bake"].pixels.foreach_set(flat.reshape(-1))
    receipt, unshadowed = send("brokkr_mesh_polish.delight", object_name="Twins", clusters=1, fit_size=256, occlusion_rays=64, max_gain=8)
    twin_after, _ = pixels_of(twins)
    shade_before = float(np.median(twin_bake[..., 0][occluded]) / np.median(twin_bake[..., 0][open_sky]))
    shade_after = float(np.median(twin_after[..., 0][occluded]) / np.median(twin_after[..., 0][open_sky]))
    R["occlusion"] = {"report": unshadowed, "occludedTexels": int(occluded.sum()), "shadeBefore": shade_before, "shadeAfter": shade_after}
    # bound: shipped shadeAfter 1.000; with occlusion ignored (a sky of 1 everywhere) it stays 0.468: sqrt(1.000 * 0.468) = 0.684
    check("delight: lifts occluded surface to the level of open surface", receipt["status"] == "accepted" and occluded.sum() > 500
          and shade_before < SHADE_BOUND / 1.2 and shade_after > SHADE_BOUND * 1.2, R["occlusion"])
    bpy.data.objects.remove(twins)

    # --- orient: a turned slab is laid along Y, thin on Z, centred, scaled; nothing outside it moves -----------------
    slab = new_object("Slab", lambda bm: bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((3.0, 1.0, 0.5, 1.0))))
    slab.matrix_world = Matrix.Translation((4, 5, 6)) @ Matrix.Rotation(math.radians(37), 4, (0.3, 0.5, 0.8))
    sphere.location = (20, 0, 0)
    bpy.context.view_layer.update()
    receipt, oriented = send("brokkr_mesh_polish.orient", object_name="Slab", length=12.0)
    corners = np.array([slab.matrix_world @ v.co for v in slab.data.vertices])
    extent = corners.max(axis=0) - corners.min(axis=0)
    check("orient: long on Y, thin on Z, scaled to the length, centred",
          receipt["status"] == "accepted" and np.allclose(extent, [4.0, 12.0, 2.0], atol=1e-3)
          and np.allclose((corners.max(axis=0) + corners.min(axis=0)) / 2, 0, atol=1e-4), [list(map(float, extent)), oriented])
    check("orient: reports the mirror error of a symmetric body as small", max(oriented["mirrorError"].values()) < 0.05, oriented["mirrorError"])
    check("orient: an object outside the named root is not touched", oriented["objects"] == ["Slab"]
          and np.allclose(sphere.matrix_world.translation, [20, 0, 0]) and abs(max(v.co.length for v in sphere.data.vertices) - 1.0) < 1e-5, oriented["objects"])
    receipt, _ = send("brokkr_mesh_polish.orient", object_name="Nobody")
    check("orient: an unknown root is refused", receipt["status"] == "failed", receipt["message"])
    bpy.data.objects.remove(slab)

    # --- cut_parts: a knob fused to a block is cut off at the crease, capped, and rooted at its cut -----------------
    def knobbed(bm):
        bmesh.ops.create_cube(bm, size=2.0)
        top = next(f for f in bm.faces if f.normal.z > 0.9)
        bmesh.ops.inset_region(bm, faces=[top], thickness=0.6)
        extruded = bmesh.ops.extrude_face_region(bm, geom=[top])
        bmesh.ops.translate(bm, verts=[g for g in extruded["geom"] if isinstance(g, bmesh.types.BMVert)], vec=(0, 0, 1.0))
        bmesh.ops.delete(bm, geom=[top], context="FACES")
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])


    block = new_object("Block", knobbed)
    receipt, single = send("brokkr_mesh_polish.audit", object_name="Block")
    check("cut fixture is one closed skin", single["Block"]["shells"] == 1 and single["Block"]["boundaryEdges"] == 0, single["Block"])
    receipt, cut = send("brokkr_mesh_polish.cut_parts", object_name="Block", seeds="body=0,0,-1; knob=0,0,2", joint_scale=0.5)
    R["cut"] = cut
    check("cut_parts: accepted, one undo step, the fused object is replaced", receipt["status"] == "accepted" and bool(receipt.get("undoLabel"))
          and "Block" not in bpy.data.objects and {"Block.body", "Block.knob"} <= set(bpy.data.objects.keys()), receipt["message"])
    if receipt["status"] == "accepted":
        knob, body = bpy.data.objects["Block.knob"], bpy.data.objects["Block.body"]
        part = {entry["name"]: entry for entry in cut["parts"]}
        check("cut_parts: the knob is cut at the crease and rooted at the centre of the cut",
              np.allclose(part["Block.knob"]["root"], [0, 0, 1], atol=1e-5) and np.allclose(knob.matrix_world.translation, [0, 0, 1], atol=1e-5)
              and abs(abs(part["Block.knob"]["cutNormal"][2]) - 1) < 1e-5, part["Block.knob"])
        check("cut_parts: the knob hangs from the body and has not moved", knob.parent == body
              and abs(max((knob.matrix_world @ v.co).z for v in knob.data.vertices) - 2.0) < 1e-5, None)
        _, closed = send("brokkr_mesh_polish.audit")
        check("cut_parts: both sides of the cut are capped (closed shells)",
              all(closed[name]["boundaryEdges"] == 0 and closed[name]["shells"] == 1 for name in ("Block.body", "Block.knob")),
              {name: [closed[name]["boundaryEdges"], closed[name]["shells"]] for name in ("Block.body", "Block.knob")})
        capped = {o.name: sum(1 for polygon in o.data.polygons if getattr(o.data.materials[polygon.material_index], "name", "") == "Polish Cap") for o in (body, knob)}
        check("cut_parts: exactly the cap faces carry the cap material", capped["Block.knob"] == part["Block.knob"]["capTriangles"] > 0
              and capped["Block.body"] == part["Block.body"]["capTriangles"] > 0, capped)
        cap_normals = {o.name: [polygon.normal.z for polygon in o.data.polygons
                                if getattr(o.data.materials[polygon.material_index], "name", "") == "Polish Cap"] for o in (body, knob)}
        check("cut_parts: each cap faces out of its own part, and no old face was turned",
              all(z < -0.9 for z in cap_normals["Block.knob"]) and all(z > 0.9 for z in cap_normals["Block.body"])
              and closed["Block.body"]["windingAgainstNormals"] == 0 and closed["Block.knob"]["windingAgainstNormals"] == 0, cap_normals)
        check("cut_parts: a joint sits at the root", "Polish Cap" in [getattr(m, "name", "") for m in knob.data.materials]
              and np.allclose(bpy.data.objects[part["Block.knob"]["joint"]].matrix_world.translation, [0, 0, 1], atol=1e-5), part["Block.knob"].get("joint"))
        # orient after the cut: the body and what hangs from it turn as one; the knob keeps its parent and its pivot
        receipt, turned_parts = send("brokkr_mesh_polish.orient", object_name="Block.body", length=6.0)
        pivot = knob.matrix_world.translation
        reach = max(abs((knob.matrix_world @ v.co).y) for v in knob.data.vertices)
        R["orientParts"] = {"report": turned_parts, "knobPivot": list(pivot), "knobReach": reach, "parent": knob.parent.name if knob.parent else None}
        # the 2 x 2 x 3 body-and-knob is laid along Y and doubled: the cut centre (0, 0, 1), half a unit above the middle, lands 1 along Y
        check("orient: after a cut the parts keep their parent and their pivot at the cut", receipt["status"] == "accepted" and knob.parent == body
              and abs(abs(pivot.y) - 1.0) < 1e-4 and abs(pivot.x) < 1e-4 and abs(pivot.z) < 1e-4 and abs(reach - 3.0) < 1e-4
              and np.allclose(np.array(knob.matrix_world.to_3x3()), np.eye(3), atol=1e-6), R["orientParts"])
    receipt, _ = send("brokkr_mesh_polish.cut_parts", object_name="Block.body", seeds="only=0,0,-1")
    check("cut_parts: one part is refused with nothing changed", receipt["status"] == "failed" and "Block.body" in bpy.data.objects, receipt["message"])


    # --- cut_parts through: a seed on one face of a thin plate also holds the face behind it -----------------------
    def plate_body(bm):
        bmesh.ops.create_cube(bm, size=2.0, matrix=Matrix.Diagonal((1.0, 1.0, 0.05, 1.0)))  # 2 x 2 x 0.1
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=7, use_grid_fill=True)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])


    def underside(name):
        """Triangles of the part that face down and are surface, not cap."""
        part_object = bpy.data.objects[name]
        return sum(1 for polygon in part_object.data.polygons
                   if polygon.normal.z < -0.9 and getattr(part_object.data.materials[polygon.material_index], "name", "") != "Polish Cap")


    R["through"] = {}
    for label, through in (("without", 0.0), ("with", 0.1)):
        new_object("Plate", plate_body)
        # by distance alone (no crease cost) the underside's middle is nearer the body's seed, at an underside corner,
        # than the lid's seed on top, which must go round the rim; a ray inward from the lid's seed finds it at once
        receipt, _ = send("brokkr_mesh_polish.cut_parts", object_name="Plate", seeds="body=-0.9,-0.9,-0.05; lid=0,0,0.05", crease_cost=0, through=through)
        R["through"][label] = underside("Plate.lid") if receipt["status"] == "accepted" else None
        for leftover in [o for o in bpy.data.objects if o.name.startswith("Plate")]:
            bpy.data.objects.remove(leftover)
    check("cut_parts: through seeds the far face of a thin part", R["through"]["without"] == 0 and (R["through"]["with"] or 0) >= 8, R["through"])

    # --- pick and scrub_markings: lettering on one panel is found from a camera and painted out ----------------------
    panel = np.full((128, 128, 3), [0.1, 0.35, 0.4], dtype=np.float32)
    panel += np.random.default_rng(0).normal(0, 0.01, panel.shape).astype(np.float32)
    for column_start in range(8, 120, 8):  # yellow strokes over the whole texture
        panel[:, column_start:column_start + 2] = [0.85, 0.75, 0.2]


    def plate(bm):
        bmesh.ops.create_grid(bm, x_segments=2, y_segments=1, size=1.0, matrix=Matrix.Diagonal((2.0, 1.0, 1.0, 1.0)), calc_uvs=True)


    sign = new_object("Sign", plate, new_image("sign_paint", panel))  # 4 x 2, flat on z = 0, u along x
    sign.location = (40, 0, 5)  # clear of the block
    bpy.context.view_layer.update()
    camera = bpy.data.objects.new("Eye", bpy.data.cameras.new("Eye"))
    bpy.context.scene.collection.objects.link(camera)
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 4.0
    camera.location = (40, 0, 9)
    receipt, picked = send("brokkr_mesh_polish.pick", camera_name="Eye", u=0.25, v=0.5, resolution_x=400, resolution_y=200)
    check("pick: names the surface point under (u, v) of a picture of that shape", receipt["status"] == "accepted" and picked["hit"]
          and picked["object"] == "Sign" and np.allclose(picked["point"], [39.0, 0.0, 5.0], atol=1e-4), picked)
    receipt, missed = send("brokkr_mesh_polish.pick", camera_name="Eye", u=0.5, v=0.99, resolution_x=200, resolution_y=400)
    check("pick: off the surface is a miss, not an error", receipt["status"] == "accepted" and missed == {"hit": False}, missed)


    def ink(pixels):
        return np.linalg.norm(pixels - [0.1, 0.35, 0.4], axis=-1) > 0.25


    receipt, scrubbed = send("brokkr_mesh_polish.scrub_markings", object_name="Sign", x=picked["point"][0], y=0.0, z=5.0, radius=0.5, tolerance=0.25)
    after, image = pixels_of(sign)
    inside = np.zeros((128, 128), dtype=bool)
    inside[48:80, 20:44] = True  # well within the sphere: u 0.25 +- 0.09, v 0.5 +- 0.12
    far = np.zeros((128, 128), dtype=bool)
    far[:, 72:] = True  # the other half of the sign
    R["scrub"] = {"report": scrubbed, "inkInsideBefore": int(ink(panel)[inside].sum()), "inkInsideAfter": int(ink(after)[inside].sum())}
    check("scrub_markings: accepted, the lettering inside the sphere is gone", receipt["status"] == "accepted"
          and ink(panel)[inside].sum() > 100 and ink(after)[inside].sum() == 0, R["scrub"])
    check("scrub_markings: nothing outside the sphere is touched (to the 8 bits the image stores)", np.allclose(after[far], panel[far], atol=0.6 / 255) and image.name == "sign_paint.scrubbed", image.name)
    receipt, _ = send("brokkr_mesh_polish.scrub_markings", object_name="Sign", x=50.0, y=0.0, z=0.0, radius=0.5)
    check("scrub_markings: a sphere off the surface is refused", receipt["status"] == "failed", receipt["message"])
    receipt, _ = send("brokkr_mesh_polish.delight", object_name="Sign", max_gain=9)
    check("a bound miss is denied by Brokkr's table before the operator runs", receipt["status"] == "denied", receipt["message"])

    # --- real generated hulls, when a directory of .glb files is given: repair must turn none of their faces ---------
    HULLS = os.environ.get("BROKKR_POLISH_HULLS", "")
    R["hulls"] = {}
    for path in sorted(Path(HULLS).glob("*.glb")) if HULLS else []:
        known = set(bpy.data.objects.keys())
        bpy.ops.import_scene.gltf(filepath=str(path))
        for hull in [o for o in bpy.data.objects if o.name not in known and o.type == "MESH"]:
            was = polygon_normals(hull.data)
            _, raw = send("brokkr_mesh_polish.audit", object_name=hull.name)
            against = raw[hull.name]["windingAgainstNormals"]
            receipt, mended = send("brokkr_mesh_polish.repair", object_name=hull.name)
            now = polygon_normals(hull.data)
            turned = int(((was * now).sum(axis=1) < 0).sum()) if len(was) == len(now) else None
            R["hulls"][path.name] = {"polygons": len(was), "polygonsAfter": len(now), "turned": turned, "againstBefore": against,
                                     "againstAfter": mended["after"]["windingAgainstNormals"], "changes": mended["changes"]}
            check(f"hull {path.name}: repair turns no face and keeps the shading normals' sides", receipt["status"] == "accepted"
                  and mended["changes"]["windingFlipped"] == 0 and turned in (0, None)  # None: faces were removed, so indices no longer pair
                  and 0 <= against - mended["after"]["windingAgainstNormals"] <= len(was) - len(now), R["hulls"][path.name])
            bpy.data.objects.remove(hull)
except Exception:  # noqa: BLE001  whatever it was, it is a failed check with a name, printed and written, not a missing result file
    check(f"no uncaught error after: {R['checks'][-1]['name'] if R['checks'] else 'the start'}", False, traceback.format_exc().splitlines()[-6:])

R["ok"] = all(c["ok"] for c in R["checks"])
for c in R["checks"]:
    print("CHECK", "ok  " if c["ok"] else "FAIL", c["name"], "" if c["ok"] else c["detail"], flush=True)
Path(OUT + ".result.json").write_text(json.dumps(R, indent=1, default=str), encoding="utf-8")
sys.exit(0 if R["ok"] else 1)
