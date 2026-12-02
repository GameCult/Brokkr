"""Live proof, in a background Blender, that the brokkr_rig rows are admitted by Brokkr as host actions and that a
synthetic whale (a capsule body, six tendrils of which one forks and one is a vein lying on the body, a detached
bead and a jaw seed) goes through run_intent: repair, orient, body, tendrils, colliders, exportGltf, and comes out
as a GLB the exporter hook has given VRMC_springBone. Not part of the unittest run: it needs Blender.

  blender --background --factory-startup --python-exit-code 1 --python surfaces/blender/tests/live/rig.py -- <out>

Run it with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories (it refuses
without them). Writes <out>.result.json and <out>.glb (the synthetic whale's rig, for the runtime's own parse,
Aetheria SpringRigVerify.VerifyGlb) and exits 1 when a check failed. The checks run inside one try: an uncaught error is a failed check that names
the check before it, the checks are printed and the result file written whatever happened, and the exit is 1 with or
without --python-exit-code. The acceptance is the runtime's parse, not
anything here: the structure checks below are what this builder promised, not the runtime's rules.
"""
import json
import math
import os
import struct
import sys
import traceback
import tempfile
import time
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
T0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
for module in ("brokkr_mesh_polish", "brokkr_rig"):
    addon_utils.enable(module, default_set=True)
target = bt.BrokkrBlenderTarget(bpy)
WORK = Path(tempfile.mkdtemp(prefix="brokkr-rig-live-"))
target.configure_action_dirs("", str(WORK))
target.reload_host_actions()
R = {"blender": bpy.app.version_string, "checks": [], "hostErrors": target.host_actions()[1],
     "hostRows": [row["name"] for row in target.host_actions()[0]]}
COUNT = [0]
T0 = time.time()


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
    print("SEND", f"{time.time() - T0:.1f}s", action, receipt["status"], str(receipt["message"])[:300], flush=True)
    return receipt, result


def tube(start, end, radius=0.006, segments=6):
    start, end = Vector(start), Vector(end)
    along = end - start
    matrix = Matrix.Translation((start + end) / 2) @ along.to_track_quat("Z", "Y").to_matrix().to_4x4()
    return matrix, along.length, radius, segments


def make_whale():
    """Body: an ellipsoid 0.24 x 1.0 x 0.24. Tendrils are tubes whose first 0.03 lies inside the body, joined by an
    exact union so the skin is fused as a generated mesh is; the bead is a separate shell."""
    body = bmesh.new()
    bmesh.ops.create_uvsphere(body, u_segments=32, v_segments=24, radius=1.0, calc_uvs=True)
    bmesh.ops.scale(body, vec=(0.12, 0.5, 0.12), verts=body.verts)
    bm = bmesh.new()
    inside = 0.03
    specs = []
    for y, tilt, length in ((-0.3, -0.4, 0.34), (-0.1, 0.4, 0.3), (0.1, -0.2, 0.36), (0.3, 0.3, 0.28)):
        d = Vector((tilt, 0.0, -1.0)).normalized()
        surface = Vector((0.0, y, -0.12 * math.sqrt(max(1.0 - (y / 0.5) ** 2, 0.0))))
        specs.append((surface - d * inside, surface + d * length))
    d = Vector((0.5, 0.2, -1.0)).normalized()  # the forked one: a trunk with a side branch near its middle
    surface = Vector((0.0, 0.0, -0.12))
    trunk = (surface - d * inside, surface + d * 0.4)
    specs.append(trunk)
    mid = surface + d * 0.2
    specs.append((mid - Vector((0.0, 0.01, 0.0)), mid + Vector((0.0, 0.18, -0.05))))
    specs.append((Vector((-0.02, -0.12, 0.125)), Vector((-0.02, 0.12, 0.125))))  # the vein lies along the top
    for start, end in specs:
        matrix, depth, radius, segments = tube(start, end, 0.015 if end.z > 0.1 else 0.006)
        bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius, radius2=radius, depth=depth, matrix=matrix)
    bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if e.calc_length() > 0.05], cuts=15, use_grid_fill=True)
    mesh = bpy.data.meshes.new("Whale")
    body.to_mesh(mesh)
    body.free()
    mesh.uv_layers.new(name="UVMap")
    tubes = bpy.data.meshes.new("WhaleTubes")
    bm.to_mesh(tubes)
    bm.free()
    obj = bpy.data.objects.new("Whale", mesh)
    other = bpy.data.objects.new("WhaleTubes", tubes)
    for o in (obj, other):
        bpy.context.scene.collection.objects.link(o)
    mod = obj.modifiers.new("Union", "BOOLEAN")
    mod.operation, mod.operand_type, mod.solver, mod.object, mod.use_self = "UNION", "OBJECT", "EXACT", other, True
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier="Union")
    bpy.data.objects.remove(other)
    bead = bmesh.new()
    bmesh.ops.create_uvsphere(bead, u_segments=8, v_segments=6, radius=0.02, matrix=Matrix.Translation((0.3, 0.1, -0.3)))
    mesh2 = bpy.data.meshes.new("Bead")
    bead.to_mesh(mesh2)
    bead.free()
    both = bmesh.new()
    both.from_mesh(obj.data)
    both.from_mesh(mesh2)
    both.to_mesh(obj.data)
    both.free()
    obj.data.uv_layers.new(name="UVMap") if not obj.data.uv_layers else None
    bpy.data.meshes.remove(mesh2)
    return obj


def glb_json(path):
    blob = Path(path).read_bytes()
    length = struct.unpack_from("<I", blob, 12)[0]
    return json.loads(blob[20:20 + length]), blob, 20 + length + 8


def world_of(nodes, parent, i):
    chain = []
    while i is not None:
        chain.append(i)
        i = parent.get(i)
    out = np.eye(4)
    for j in reversed(chain):
        n = nodes[j]
        x, y, z, s = n.get("rotation", (0, 0, 0, 1))
        m = np.eye(4)
        m[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * s), 2 * (x * z + y * s)],
                     [2 * (x * y + z * s), 1 - 2 * (x * x + z * z), 2 * (y * z - x * s)],
                     [2 * (x * z - y * s), 2 * (y * z + x * s), 1 - 2 * (x * x + y * y)]]
        m[:3, 3] = n.get("translation", (0, 0, 0))
        out = out @ m
    return out


try:
    whale = make_whale()
    check("host file admitted", not R["hostErrors"] and {"brokkr_rig.body", "brokkr_rig.tendrils", "brokkr_rig.colliders"} <= set(R["hostRows"]),
          R["hostErrors"] or R["hostRows"])
    whale.rotation_euler = (0.0, 0.0, math.radians(90))  # lying along x with a non-identity transform and an offset
    whale.location = (0.4, -0.2, 0.1)
    bpy.context.view_layer.update()
    receipt, audit = send("brokkr_mesh_polish.audit", object_name="Whale")
    R["audit"] = audit
    check("fixture: one fused shell and a detached bead", audit and audit["Whale"]["shells"] == 2, audit)
    receipt, _ = send("brokkr_mesh_polish.repair", object_name="Whale")
    check("repair accepted", receipt["status"] == "accepted", receipt["message"])
    receipt, oriented = send("brokkr_mesh_polish.orient", object_name="Whale", length=1.0)
    check("orient accepted", receipt["status"] == "accepted", receipt["message"])
    receipt, body = send("brokkr_rig.body", object_name="Whale", spine_bones=6, head="+y", seeds="jaw=0,0.45,0.05", smooth_rounds=2)
    check("body accepted", receipt["status"] == "accepted", receipt["message"])
    R["body"] = body
    if body:
        arm = bpy.data.objects[body["armature"]]
        check("body: a spine of six, a jaw bone parented to a spine bone", body["spine"] == [f"spine_{i:02d}" for i in range(6)]
              and [p["name"] for p in body["parts"]] == ["jaw"] and body["parts"][0]["triangles"] > 0
              and arm.data.bones["jaw"].parent.name in body["spine"], body["parts"])
        head, tail = np.array(body["head"]), np.array(body["tail"])
        check("body: the root bone is at the +y end and the object's transform is baked", head[1] > tail[1]
              and np.allclose(np.array(whale.matrix_world), np.eye(4), atol=1e-9) and arm.data.bones["spine_00"].parent is None, [head, tail])
    receipt, tendrils = send("brokkr_rig.tendrils", object_name="Whale", tau=0.05, band=0.04, dilate=0.01)
    check("tendrils accepted", receipt["status"] == "accepted", receipt["message"])
    R["tendrils"] = tendrils
    if tendrils:
        check("tendrils: five chains (the vein folded), the fork made one chain with a rigid branch, the bead attached",
              tendrils["chains"] == 5 and tendrils["veinsFolded"] >= 1 and tendrils["branchesRigid"] >= 1 and tendrils["shellsAttached"] >= 1, tendrils)
    receipt, colliders = send("brokkr_rig.colliders", object_name="Whale")
    check("colliders accepted", receipt["status"] == "accepted", receipt["message"])
    R["colliders"] = colliders


    def skin_state():
        """Every vertex's (group name, weight) pairs and every chain bone's properties, exactly as stored."""
        groups = [g.name for g in whale.vertex_groups]
        weights = [sorted((groups[e.group], e.weight) for e in v.groups) for v in whale.data.vertices]
        props = {b.name: [b[k] for k in ("rig_chain", "rig_index", "rig_stiffness", "rig_drag", "rig_gravity", "rig_hit_radius")]
                 for b in arm.data.bones if "rig_chain" in b}
        return weights, props


    first = skin_state()
    send("brokkr_rig.tendrils", object_name="Whale", tau=0.05, band=0.06, dilate=0.02)
    other = skin_state()
    receipt, again = send("brokkr_rig.tendrils", object_name="Whale", tau=0.05, band=0.04, dilate=0.01)
    check("tendrils with other knobs changes the skin", other != first, None)
    check("tendrils, other knobs, then the first knobs again restores the weights and bone properties exactly", skin_state() == first, None)
    check("the tendrils report says what it sees", tendrils and {"warnings", "largestChainShare", "chainVertexShare", "fusedContacts"} <= set(tendrils)
          and len(tendrils["warnings"]) == 1 and "one chain holds" in tendrils["warnings"][0], tendrils)  # five chains hold 13% each at most: hull-like by the gauge
    receipt, colliders = send("brokkr_rig.colliders", object_name="Whale")
    check("the colliders report lists each shrink and the largest share taken", colliders and colliders["shrunk"] > 0
          and len(colliders["shrinks"]) == colliders["shrunk"] and all(x["after"] < x["before"] for x in colliders["shrinks"])
          and abs(colliders["shrunkMax"] - max(1 - x["after"] / x["before"] for x in colliders["shrinks"])) < 1e-3, colliders)
    R["colliders"] = colliders

    # --- export: the five attributes, weights, extension, structure ----------------------------------------------------
    receipt, _ = send("exportGltf", filepath="whale.glb", extras=False, yUp=True, applyModifiers=True)
    check("exportGltf accepted", receipt["status"] == "accepted", receipt["message"])
    gltf, blob, bin_at = glb_json(WORK / "whale.glb")
    ext = gltf.get("extensions", {}).get("VRMC_springBone")
    check("VRMC_springBone is in extensions and extensionsUsed", ext is not None and "VRMC_springBone" in gltf.get("extensionsUsed", []), list(gltf.get("extensions", {})))
    if ext and tendrils and colliders:
        check("the springs, joints and colliders are the built ones", len(ext["springs"]) == tendrils["chains"]
              and sum(len(s["joints"]) for s in ext["springs"]) == tendrils["springBones"]
              and len(ext["colliders"]) == colliders["capsules"] + colliders["spheres"]
              and all(s["colliderGroups"] == [0] for s in ext["springs"]) and [g["name"] for g in ext["colliderGroups"]] == ["body"],
              [len(ext["springs"]), len(ext["colliders"])])
    check("the extension is not required", "VRMC_springBone" not in gltf.get("extensionsRequired", []), gltf.get("extensionsRequired"))
    if ext:
        check("stiffness tapers from the root's 3 to the tip's 1.5 and hit radii are half a tube's diameter or less",
              all(abs(s["joints"][0]["stiffness"] - 3.0) < 1e-6 and abs(s["joints"][-1]["stiffness"] - 1.5) < 1e-6
                  and all(0 <= j["hitRadius"] <= 0.016 for j in s["joints"]) for s in ext["springs"]),
              [[j["stiffness"] for j in ext["springs"][0]["joints"]], [j["hitRadius"] for j in ext["springs"][0]["joints"]]])
    prims = [p for m in gltf["meshes"] for p in m["primitives"]]
    check("mesh primitives carry exactly the five attributes", all(set(p["attributes"]) == {"POSITION", "NORMAL", "TEXCOORD_0", "JOINTS_0", "WEIGHTS_0"} for p in prims),
          [sorted(p["attributes"]) for p in prims])
    worst_sum, worst_count = 0.0, 0
    for p in prims:
        if "WEIGHTS_0" not in p["attributes"]:
            check("every primitive is skinned", False, sorted(p["attributes"]))
            continue
        acc = gltf["accessors"][p["attributes"]["WEIGHTS_0"]]
        view = gltf["bufferViews"][acc["bufferView"]]
        W = np.frombuffer(blob, np.float32, acc["count"] * 4, bin_at + view.get("byteOffset", 0) + acc.get("byteOffset", 0)).reshape(-1, 4)
        worst_sum = max(worst_sum, float(np.abs(W.sum(axis=1) - 1).max()))
        worst_count = max(worst_count, int((W > 0).sum(axis=1).max()))
    check("weights sum to 1 with at most four influences", worst_sum < 1e-5 and worst_count <= 4, [worst_sum, worst_count])
    nodes = gltf["nodes"]
    parent = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
    check("no node carries a matrix and every scale is 1", all("matrix" not in n and all(abs(s - 1) < 1e-4 for s in n.get("scale", (1, 1, 1))) for n in nodes), None)
    joints = gltf["skins"][0]["joints"]
    check("one skin over every bone", len(gltf["skins"]) == 1 and len(joints) == len(arm.data.bones), [len(joints), len(arm.data.bones)])
    if ext:
        in_spring = {j["node"] for s in ext["springs"] for j in s["joints"]}
        linear = all(parent.get(s["joints"][0]["node"]) in set(joints) - in_spring and all(parent[s["joints"][k]["node"]] == s["joints"][k - 1]["node"] for k in range(1, len(s["joints"])))
                     for s in ext["springs"])
        check("each spring is a linear chain, its first joint hung from a body bone, no bone in two springs", linear
              and len(in_spring) == sum(len(s["joints"]) for s in ext["springs"]), None)
        check("every segment has length", all(np.linalg.norm(nodes[j["node"]].get("translation", (0, 0, 0))) > 1e-6 for s in ext["springs"] for j in s["joints"][1:]), None)
        check("colliders sit on body bones", all(c["node"] in set(joints) - in_spring for c in ext["colliders"]), None)
        swing = np.array([[1.0, 0, 0], [0, 0, 1.0], [0, -1.0, 0]])
        where = [world_of(nodes, parent, j["node"])[:3, 3] for s in ext["springs"] for j in s["joints"]]
        expect = [swing @ np.array(arm.matrix_world @ arm.data.bones[nodes[j["node"]]["name"]].head_local) for s in ext["springs"] for j in s["joints"]]
        check("every joint's node stands where its bone's head is in the scene", np.allclose(where, expect, atol=1e-4), float(np.abs(np.array(where) - np.array(expect)).max()))
    R["glb"] = {"nodes": len(nodes), "joints": len(joints), "springs": len(ext["springs"]) if ext else 0, "colliders": len(ext["colliders"]) if ext else 0}
    Path(OUT + ".glb").write_bytes((WORK / "whale.glb").read_bytes())

    # --- determinism, yUp, and a scene with no rig ------------------------------------------------------------------------
    send("exportGltf", filepath="again.glb", extras=False, yUp=True, applyModifiers=True)
    a, b = glb_json(WORK / "whale.glb")[0], glb_json(WORK / "again.glb")[0]
    check("two exports have identical JSON chunks", json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True), None)
    send("exportGltf", filepath="flat.glb", extras=False, yUp=False, applyModifiers=True)
    flat, _, _ = glb_json(WORK / "flat.glb")
    fext = flat.get("extensions", {}).get("VRMC_springBone")
    if ext and fext:
        nodes_f = flat["nodes"]
        parent_f = {c: i for i, n in enumerate(nodes_f) for c in n.get("children", [])}
        names = {n["name"]: i for i, n in enumerate(nodes)}

        def collider_world(gl, nd, par, c, key):
            return (world_of(nd, par, c["node"]) @ np.append(c["shape"][list(c["shape"])[0]][key], 1.0))[:3]

        pairs = [(collider_world(gltf, nodes, parent, c, "offset"), collider_world(flat, nodes_f, parent_f, f, "offset"))
                 for c, f in zip(ext["colliders"], fext["colliders"])]
        check("yUp false: a collider's node-local offset composes to the same scene point (up to the axis swing)",
              bool(pairs) and all(np.allclose(up, swing @ flat_point, atol=1e-4) for up, flat_point in pairs), pairs[:1])
    bpy.ops.mesh.primitive_cube_add()
    cube = bpy.context.active_object
    cube.name = "Cube"
    send("exportGltf", filepath="cube.glb", extras=False, yUp=True, applyModifiers=True, selection=["Cube"])
    cube_json, _, _ = glb_json(WORK / "cube.glb")
    check("a scene with no rig springs exports no VRMC_springBone", "VRMC_springBone" not in cube_json.get("extensions", {})
          and "VRMC_springBone" not in cube_json.get("extensionsUsed", []), list(cube_json.get("extensions", {})))

    # --- body again on its own armature: the chains go, nothing is left weighing nothing; colliders alone export no springs
    chain_bones = sum(1 for b in arm.data.bones if "rig_chain" in b)
    receipt, rebody = send("brokkr_rig.body", object_name="Whale", armature_name=arm.name, seeds="jaw=0,0.45,0.05")
    check("body again clears the chain bones it would orphan",
          rebody and rebody["chainBonesCleared"] == chain_bones > 0 and not any("rig_chain" in b for b in arm.data.bones), rebody)
    check("body again leaves no collider from the old body", not any("rig_colliders" in b for b in arm.data.bones), None)
    send("exportGltf", filepath="cleared.glb", extras=False, yUp=True, applyModifiers=True)
    cleared_json, _, _ = glb_json(WORK / "cleared.glb")
    check("an armature with no chains exports no springs", "VRMC_springBone" not in cleared_json.get("extensions", {}), None)
    receipt, lone = send("brokkr_rig.colliders", object_name="Whale")
    send("exportGltf", filepath="colliders_only.glb", extras=False, yUp=True, applyModifiers=True)
    only_json, _, _ = glb_json(WORK / "colliders_only.glb")
    check("colliders without chains export no VRMC_springBone", lone and lone["capsules"] > 0 and "VRMC_springBone" not in only_json.get("extensions", {})
          and "VRMC_springBone" not in only_json.get("extensionsUsed", []), lone)
    receipt, rerun = send("brokkr_rig.tendrils", object_name="Whale", tau=0.05, band=0.04, dilate=0.01)
    check("tendrils after the second body rebuilds the same chains", rerun and tendrils and rerun["chains"] == tendrils["chains"]
          and rerun["springBones"] == tendrils["springBones"], [rerun, tendrils])

    # --- a mesh with no thin part: no chains is an outcome, not a crash, and the skin stays the body's --------------------------
    ball = bmesh.new()
    bmesh.ops.create_uvsphere(ball, u_segments=24, v_segments=12, radius=0.3, calc_uvs=True)
    ball_mesh = bpy.data.meshes.new("Ball")
    ball.to_mesh(ball_mesh)
    ball.free()
    ball_obj = bpy.data.objects.new("Ball", ball_mesh)
    bpy.context.scene.collection.objects.link(ball_obj)
    send("brokkr_rig.body", object_name="Ball", spine_bones=4)


    def ball_weights():
        names = [g.name for g in ball_obj.vertex_groups]
        return [sorted((names[e.group], e.weight) for e in v.groups) for v in ball_obj.data.vertices]


    before = ball_weights()
    receipt, bald = send("brokkr_rig.tendrils", object_name="Ball", tau=0.05, band=0.04, dilate=0.01)
    check("tendrils on a mesh with no thin part is accepted and reports no chains", receipt["status"] == "accepted" and bald and bald["chains"] == 0
          and bald["springBones"] == 0 and bald["rings"] == 0 and bald["fusedContacts"] == 0, [receipt["message"], bald])
    check("and leaves the skin as body made it, with no chain bones", ball_weights() == before
          and not any("rig_chain" in b for b in bpy.data.objects["Ball.rig"].data.bones), None)
except Exception:  # noqa: BLE001  whatever it was, it is a failed check with a name, printed and written, not a missing result file
    check(f"no uncaught error after: {R['checks'][-1]['name'] if R['checks'] else 'the start'}", False, traceback.format_exc().splitlines()[-6:])

R["ok"] = all(c["ok"] for c in R["checks"])
for c in R["checks"]:
    print("CHECK", "ok  " if c["ok"] else "FAIL", c["name"], "" if c["ok"] else c["detail"], flush=True)
Path(OUT + ".result.json").write_text(json.dumps(R, indent=1, default=str), encoding="utf-8")
sys.exit(0 if R["ok"] else 1)
