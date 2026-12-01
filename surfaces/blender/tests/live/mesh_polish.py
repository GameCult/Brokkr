"""Live proof, in a background Blender, that every brokkr_mesh_polish row is admitted by Brokkr as a host action
and does what its doc says to real bpy meshes and images. Not part of the unittest run: it needs Blender.

  blender --background --factory-startup --python-exit-code 1 --python surfaces/blender/tests/live/mesh_polish.py -- <out>

Run it with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories (it refuses
without them). Every action is sent through BrokkrBlenderTarget.run_intent, as tools/run_intents.py sends it.
Writes <out>.result.json and exits 1 when a check failed.
"""
import json
import math
import os
import sys
import types
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix

for _name in ("BLENDER_USER_CONFIG", "BLENDER_USER_EXTENSIONS", "BLENDER_USER_SCRIPTS"):
    if not os.environ.get(_name):
        raise SystemExit(f"{_name} is not set: run this in private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories")

SURFACE = Path(__file__).resolve().parents[2]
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


def check(name, ok, detail=None):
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


check("host file admitted", not R["hostErrors"] and len(R["hostRows"]) == 7, R["hostErrors"] or R["hostRows"])

# --- audit and repair: a sphere torn into loose faces is welded back into one closed shell -----------------------
size = 256
rows = (np.arange(size) + 0.5) / size  # v: 0 at the south pole, 1 at the north pole of Blender's UV sphere
baked = np.repeat((0.8 * (0.2 + 0.8 * rows))[:, None, None], size, axis=1) * np.ones((1, 1, 3))
sphere = new_object("Ball", lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=1.0, calc_uvs=True),
                    new_image("ball_bake", baked.astype(np.float32)))
sphere.data.polygons.foreach_set("use_smooth", [True] * len(sphere.data.polygons))
torn = bmesh.new()
torn.from_mesh(sphere.data)
bmesh.ops.split_edges(torn, edges=torn.edges[:])
torn.to_mesh(sphere.data)
torn.free()
receipt, before = send("brokkr_mesh_polish.audit", object_name="Ball")
check("audit: accepted, no undo step", receipt["status"] == "accepted" and not receipt.get("undoLabel"), receipt["message"])
check("audit: welded topology sees one closed shell in the torn sphere",
      before["Ball"]["shells"] == 1 and before["Ball"]["boundaryEdges"] == 0 and before["Ball"]["nonManifoldEdges"] == 0, before["Ball"])
check("audit: texture and UV facts", before["Ball"]["baseColorSize"] == [size, size] and before["Ball"]["uvOverlap"] < 0.02
      and before["Ball"]["texelDensityMedian"] > 0, before["Ball"])
torn_vertices = len(sphere.data.vertices)
receipt, repaired = send("brokkr_mesh_polish.repair", object_name="Ball", sharp_angle=30)
check("repair: accepted as one undo step", receipt["status"] == "accepted" and "repair" in receipt.get("undoLabel", ""), receipt)
check("repair: welds the torn vertices", repaired["changes"]["welded"] == torn_vertices - len(sphere.data.vertices)
      and len(sphere.data.vertices) == 48 * 23 + 2, repaired)
edges = [e for e in sphere.data.edges]
check("repair: every edge has two faces again", sum(1 for _ in edges) == 48 * 23 + 48 * 24, len(edges))

# --- delight: a bake that darkens with latitude is levelled ------------------------------------------------------
receipt, lit = send("brokkr_mesh_polish.delight", object_name="Ball", clusters=1, fit_size=256, occlusion_rays=8)
after_pixels, after_image = pixels_of(sphere)
column = after_pixels[:, size // 2, 0]
# top/bottom brightness of the stored texture, rows at v = 0.9 and v = 0.1
ratio_before = float(baked[int(size * 0.9), 0, 0] / baked[int(size * 0.1), 0, 0])
ratio_after = float(column[int(size * 0.9)] / column[int(size * 0.1)])
R["delight"] = {"report": lit, "ratioBefore": ratio_before, "ratioAfter": ratio_after}
check("delight: accepted, new packed image on the material", receipt["status"] == "accepted" and after_image.name == "ball_bake.delit"
      and after_image.packed_file is not None, receipt["message"])
check("delight: finds the baked light", lit["explainedByLight"]["before"] > 0.5 and lit["before"]["upDownLuminanceRatio"] > 2.0, lit)
# bound: shipped ratioAfter 1.12, the no-op mutant leaves 3.29: sqrt(1.12 * 3.29) = 1.92
check("delight: levels top against bottom", ratio_before > 1.92 * 1.2 and ratio_after < 1.92 / 1.2, [ratio_before, ratio_after])

# --- orient: a turned slab is laid along Y, thin on Z, centred, scaled ------------------------------------------
slab = new_object("Slab", lambda bm: bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((3.0, 1.0, 0.5, 1.0))))
slab.matrix_world = Matrix.Translation((4, 5, 6)) @ Matrix.Rotation(math.radians(37), 4, (0.3, 0.5, 0.8))
sphere.hide_viewport = True
bpy.context.scene.collection.objects.unlink(sphere)  # orient turns every mesh in the scene as one body
receipt, oriented = send("brokkr_mesh_polish.orient", length=12.0)
corners = np.array([slab.matrix_world @ v.co for v in slab.data.vertices])
extent = corners.max(axis=0) - corners.min(axis=0)
check("orient: long on Y, thin on Z, scaled to the length, centred",
      receipt["status"] == "accepted" and np.allclose(extent, [4.0, 12.0, 2.0], atol=1e-3)
      and np.allclose((corners.max(axis=0) + corners.min(axis=0)) / 2, 0, atol=1e-4), [list(map(float, extent)), oriented])
check("orient: reports the mirror error of a symmetric body as small", max(oriented["mirrorError"].values()) < 0.05, oriented["mirrorError"])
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
    check("cut_parts: caps carry the cap material and a joint sits at the root", "Polish Cap" in [m.name for m in knob.data.materials]
          and np.allclose(bpy.data.objects[part["Block.knob"]["joint"]].matrix_world.translation, [0, 0, 1], atol=1e-5), part["Block.knob"].get("joint"))
receipt, _ = send("brokkr_mesh_polish.cut_parts", object_name="Block.body", seeds="only=0,0,-1")
check("cut_parts: one part is refused with nothing changed", receipt["status"] == "failed" and "Block.body" in bpy.data.objects, receipt["message"])

# --- pick and scrub_markings: lettering on one panel is found from a camera and painted out ----------------------
panel = np.full((128, 128, 3), [0.1, 0.35, 0.4], dtype=np.float32)
panel += np.random.default_rng(0).normal(0, 0.01, panel.shape).astype(np.float32)
for column_start in range(8, 120, 8):  # yellow strokes over the whole texture
    panel[:, column_start:column_start + 2] = [0.85, 0.75, 0.2]


def plate(bm):
    bmesh.ops.create_grid(bm, x_segments=2, y_segments=1, size=1.0, matrix=Matrix.Diagonal((2.0, 1.0, 1.0, 1.0)), calc_uvs=True)


sign = new_object("Sign", plate, new_image("sign_paint", panel))  # 4 x 2, flat on z = 0, u along x
sign.location = (0, 0, 5)
bpy.context.view_layer.update()
camera = bpy.data.objects.new("Eye", bpy.data.cameras.new("Eye"))
bpy.context.scene.collection.objects.link(camera)
camera.data.type = "ORTHO"
camera.data.ortho_scale = 4.0
camera.location = (0, 0, 9)
receipt, picked = send("brokkr_mesh_polish.pick", camera_name="Eye", u=0.25, v=0.5, resolution_x=400, resolution_y=200)
check("pick: names the surface point under (u, v) of a picture of that shape", receipt["status"] == "accepted" and picked["hit"]
      and picked["object"] == "Sign" and np.allclose(picked["point"], [-1.0, 0.0, 5.0], atol=1e-4), picked)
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

R["ok"] = all(c["ok"] for c in R["checks"])
Path(OUT + ".result.json").write_text(json.dumps(R, indent=1, default=str), encoding="utf-8")
for c in R["checks"]:
    print("CHECK", "ok  " if c["ok"] else "FAIL", c["name"], "" if c["ok"] else c["detail"], flush=True)
sys.exit(0 if R["ok"] else 1)
