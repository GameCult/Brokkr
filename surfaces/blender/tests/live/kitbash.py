"""Live proof, in a background Blender, that the brokkr_kitbash rows are admitted by Brokkr as host actions and that
the mechanical kit goes through run_intent: describe, place_part for all thirteen parts, setObjectTransform,
assignMaterial, set_params, report, the refusals, the frame kit's nine parts (placed, a truss re-parameterised, a beam
seated on a mechanical bracket), and exportGltf. Not part of the unittest run: it needs Blender.

  blender --background --factory-startup --python-exit-code 1 --python surfaces/blender/tests/live/kitbash.py -- <out>

Run it with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories (it refuses
without them). Writes <out>.result.json and exits 1 when a check failed. The checks run inside one try: an uncaught error is a failed check that names
the check before it, the checks are printed and the result file written whatever happened, and the exit is 1 with or
without --python-exit-code.
"""
import importlib.util
import json
import math
import os
import sys
import traceback
import tempfile
import types
from pathlib import Path

import bpy
import numpy as np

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

spec = importlib.util.spec_from_file_location("brokkr_kitbash_core_reference", SURFACE / "brokkr_kitbash" / "core.py")
core = importlib.util.module_from_spec(spec)  # core as the tests load it: what each placed mesh is compared against
spec.loader.exec_module(core)

sys.path.append(str(SURFACE))
bpy.ops.wm.read_factory_settings(use_empty=True)
for module in ("brokkr_mesh_polish", "brokkr_kitbash"):
    addon_utils.enable(module, default_set=True)
target = bt.BrokkrBlenderTarget(bpy)
WORK = Path(tempfile.mkdtemp(prefix="brokkr-kitbash-live-"))
target.configure_action_dirs("", str(WORK))
target.reload_host_actions()
R = {"blender": bpy.app.version_string, "checks": [], "hostErrors": target.host_actions()[1],
     "hostRows": [row["name"] for row in target.host_actions()[0]]}
COUNT = [0]
# the rows the add-on's action table names, in its order: what the host must load, whatever rows the table grows
TABLE = [row["name"] for row in json.loads((SURFACE / "brokkr_kitbash" / "brokkr_actions.json").read_text(encoding="utf-8"))["actions"]]
# the operators the add-on registered: each is an action the table must have a row for, so a row lost from the table is seen
OPERATORS = sorted(f"brokkr_kitbash.{name}" for name in dir(bpy.ops.brokkr_kitbash))


def check(name, ok, detail=None):
    try:
        json.dumps(detail, default=str)
    except TypeError:  # a detail keyed by tuples: the result file takes it as text, so a failed check is written and not a crash
        detail = repr(detail)
    R["checks"].append({"name": name, "ok": bool(ok), "detail": None if ok else detail})  # what was seen, when it was not what was promised


def send(action, **fields):
    COUNT[0] += 1
    receipt = target.run_intent(bpy.context, {"commandId": f"live-{COUNT[0]}", "requestedBy": "test/driver", "action": action, **fields})
    result = None
    if receipt.get("hostResult"):
        try:
            result = json.loads(receipt["hostResult"])
        except ValueError:
            result = None
    print("SEND", action, receipt["status"], str(receipt["message"])[:300], flush=True)
    return receipt, result


def extent(obj, axis=2):
    co = np.array([v.co[:] for v in obj.data.vertices])
    return float(co[:, axis].max() - co[:, axis].min())


try:
    check("the kitbash rows load as host actions with no errors", not R["hostErrors"]
          and [r for r in R["hostRows"] if r.startswith("brokkr_kitbash.")] == TABLE != [] and sorted(TABLE) == OPERATORS, [R["hostErrors"], R["hostRows"], OPERATORS])

    # --- describe ---------------------------------------------------------------------------------------------------------
    kit = core.load_kit("mechanical")
    receipt, described = send("brokkr_kitbash.describe")
    names = [p["name"] for p in described["parts"]] if described else []
    check("describe lists thirteen parts, whole, inside a receipt", receipt["status"] == "accepted" and names == list(kit["parts"]) and len(names) == 13
          and "[truncated]" not in receipt["hostResult"], [names, len(receipt.get("hostResult") or "")])
    receipt, one = send("brokkr_kitbash.describe", part="actuator")
    check("describe of one part gives its params and its sockets at default params", one and [p["name"] for p in one["parts"]] == ["actuator"]
          and [p["name"] for p in one["parts"][0]["params"]] == ["body_r", "body_len", "rod_r", "extension", "segments"]
          and one["parts"][0]["sockets"] == core.socket_rows(core.build(kit["parts"]["actuator"]).sockets), one)
    check("describe changes nothing", len(bpy.data.objects) == 0 and len(bpy.data.meshes) == 0, [len(bpy.data.objects), len(bpy.data.meshes)])

    # --- place every part at default -----------------------------------------------------------------------------------------
    placed = {}
    for index, name in enumerate(names):
        receipt, report = send("brokkr_kitbash.place_part", part=name, object_name=f"P_{name}")
        obj = bpy.data.objects.get(f"P_{name}")
        reference = core.build(kit["parts"][name])
        faces = len(obj.data.polygons) if obj else -1
        clean = obj is not None and not obj.data.validate(verbose=False)
        flat = np.zeros(max(faces, 0), dtype=bool)
        if obj:
            obj.data.attributes["sharp_face"].data.foreach_get("value", flat)
        crease = obj.data.attributes.get("sharp_edge") if obj else None
        creased = np.zeros(len(obj.data.edges) if crease else 0, dtype=bool)
        if crease:
            crease.data.foreach_get("value", creased)
        marked = sorted(tuple(sorted(edge.vertices)) for edge, on in zip(obj.data.edges, creased) if on) if crease else None
        check(f"place_part {name}: sharp_edge is true on exactly core's sharp edges ({len(reference.sharp)})",
              marked == sorted(tuple(sorted(pair)) for pair in reference.sharp.tolist()), [marked and len(marked), len(reference.sharp)])
        bevel = obj.modifiers.get("Kit Bevel") if obj else None
        evaluated = len(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.polygons) if obj else -1
        placed[name] = report
        check(f"place_part {name}: core's faces, a valid mesh, core's flat faces, at the origin", receipt["status"] == "accepted" and report
              and faces == len(reference.counts) == report["faces"] and clean and report["shells"] == reference.shell_count
              and flat.tolist() == (~reference.smooth).tolist() and list(obj.location) == [0.0, 0.0, 0.0]
              and np.allclose(np.array([v.co[:] for v in obj.data.vertices]), reference.V, atol=1e-6),
              [receipt["message"], faces, len(reference.counts), clean])
        check(f"place_part {name}: a Bevel of the part's width, 2 segments, angle 30, that evaluates", bevel is not None
              and abs(bevel.width - reference.bevel) < 1e-7 and bevel.segments == 2 and bevel.limit_method == "ANGLE"
              and abs(bevel.angle_limit - math.radians(30)) < 1e-6 and evaluated > faces, [bevel and bevel.width, reference.bevel, evaluated, faces])
        check(f"place_part {name}: kit, part and every resolved param stored on the object, sockets reported in the part frame", obj is not None
              and obj["kit_kit"] == "mechanical" and obj["kit_part"] == name and json.loads(obj["kit_params"]) == reference.params == report["params"]
              and report["sockets"] == core.socket_rows(reference.sockets), report)
    check("thirteen parts are thirteen mesh objects", len(bpy.data.objects) == 13 and all(o.type == "MESH" for o in bpy.data.objects), len(bpy.data.objects))

    # --- set_params keeps what is not derived --------------------------------------------------------------------------------
    reducer = bpy.data.objects["P_reducer"]
    send("brokkr_kitbash.set_params", object_name="P_reducer", params="segments=12")
    creased = np.zeros(len(reducer.data.edges), dtype=bool)
    reducer.data.attributes["sharp_edge"].data.foreach_get("value", creased)
    rings = [np.array([reducer.data.vertices[v].co[:] for edge, on in zip(reducer.data.edges, creased) if on for v in edge.vertices])]
    check("the reducer's creases are its two cone rings, 24 edges each at 24 segments, and set_params writes them again: 12 each at 12",
          len(core.build(kit["parts"]["reducer"]).sharp) == 48 and int(creased.sum()) == 24
          and sorted(set(np.round(np.linalg.norm(rings[0][:, :2], axis=1), 5).tolist())) == [0.05, 0.12], int(creased.sum()))
    tank = bpy.data.objects["P_tank"]
    send("setObjectTransform", targetObjectName="P_tank", location=[1.0, 2.0, 3.0], rotationEuler=[0.3, -0.2, 0.5], scale=[1.0, 1.0, 1.0])
    send("assignMaterial", targetObjectName="P_tank", materialName="Tank Paint", color=[0.35, 0.35, 0.35])
    send("setObjectParent", targetObjectName="P_tank", parentObjectName="P_plate")
    before = {"z": extent(tank), "mesh": tank.data.name, "basis": [list(r) for r in tank.matrix_basis], "parent": tank.parent and tank.parent.name,
              "materials": [s.material and s.material.name for s in tank.material_slots], "modifiers": [m.name for m in tank.modifiers],
              "faces": len(tank.data.polygons)}
    receipt, grown = send("brokkr_kitbash.set_params", object_name="P_tank", params="length=1.8")
    after = {"z": extent(tank), "mesh": tank.data.name, "basis": [list(r) for r in tank.matrix_basis], "parent": tank.parent and tank.parent.name,
             "materials": [s.material and s.material.name for s in tank.material_slots], "modifiers": [m.name for m in tank.modifiers],
             "faces": len(tank.data.polygons)}
    check("set_params doubling the tank's length doubles its z extent", receipt["status"] == "accepted" and abs(before["z"] - 0.9) < 1e-6
          and abs(after["z"] - 1.8) < 1e-6, [before["z"], after["z"]])
    check("set_params keeps the mesh datablock, transform, parent, Bevel and the assigned material", before["parent"] == "P_plate"
          and before["materials"] == ["Tank Paint"] and before["modifiers"] == ["Kit Bevel"]
          and {k: v for k, v in after.items() if k != "z"} == {k: v for k, v in before.items() if k != "z"} and not tank.data.validate(verbose=False), [before, after])
    check("set_params stores the merged params and reports them", grown and json.loads(tank["kit_params"]) == grown["params"]
          == {"radius": 0.22, "length": 1.8, "segments": 24}, grown)
    receipt, wide = send("brokkr_kitbash.set_params", object_name="P_tank", params="radius=0.3; segments=12")
    check("set_params overlays the stored params, and the Bevel width follows the part's bevel", wide and wide["params"] == {"radius": 0.3, "length": 1.8, "segments": 12}
          and abs(tank.modifiers["Kit Bevel"].width - 0.008 * 0.3) < 1e-7 and len(tank.data.polygons) == len(core.build(kit["parts"]["tank"], wide["params"]).counts),
          [wide and wide["params"], tank.modifiers["Kit Bevel"].width])

    # --- report: sockets in the world -------------------------------------------------------------------------------------------
    send("setObjectTransform", targetObjectName="P_pipe_fitting", location=[-2.0, 0.5, 1.0], rotationEuler=[1.1, 0.4, -0.7])
    receipt, reported = send("brokkr_kitbash.report")  # straight after the move, before anything here updates the view layer: the frames are already the moved ones
    bpy.context.view_layer.update()
    worst, listed = 0.0, []
    for entry in (reported or {}).get("parts", []):
        obj = bpy.data.objects[entry["object"]]
        listed.append(entry["object"])
        local = core.build(core.part(kit, entry["part"]), entry["params"]).sockets
        world = np.array(obj.matrix_world)
        for socket, mine in zip(entry["sockets"], local):
            worst = max(worst, float(np.abs(np.array(socket["matrix"]) - world @ mine["matrix"]).max()))
    check("report lists every kit part with socket frames equal to matrix_world times the local frame", receipt["status"] == "accepted"
          and listed == sorted(f"P_{n}" for n in names) and worst < 1e-6, [listed, worst])
    receipt, single = send("brokkr_kitbash.report", object_name="P_tank")
    tank_world = np.array(tank.matrix_world)
    check("report of the parented, rotated tank carries its parent's and its own transform", single and len(single["parts"]) == 1
          and single["parts"][0]["params"] == wide["params"] and single["parts"][0]["faces"] == len(tank.data.polygons)
          and np.abs(np.array(single["parts"][0]["sockets"][2]["matrix"]) - tank_world @ core.build(kit["parts"]["tank"], wide["params"]).sockets[2]["matrix"]).max() < 1e-6
          and np.abs(tank_world[:3, 3] - [1.0, 2.0, 3.0]).max() < 1e-6, single)

    # --- per-face materials ride on the part's shapes ----------------------------------------------------------------------------
    strut = bpy.data.objects["P_strut"]
    send("assignMaterial", targetObjectName="P_strut", materialName="Strut Paint", color=[0.35, 0.35, 0.35])
    strut.data.materials.append(bpy.data.materials.new("Pin Steel"))
    PINS = 2  # the strut's third shape: the repeat of two pins
    was = core.build(kit["parts"]["strut"])
    strut.data.polygons.foreach_set("material_index", np.where(was.shape == PINS, 1, 0).astype(np.int32))
    receipt, _ = send("brokkr_kitbash.set_params", object_name="P_strut", params="segments=12; length=1.2")
    now = core.build(kit["parts"]["strut"], {"segments": 12, "length": 1.2})
    index = np.zeros(len(strut.data.polygons), dtype=np.int32)
    strut.data.polygons.foreach_get("material_index", index)
    check("set_params with other segments keeps each shape's material: the pins stay Pin Steel, the rest Strut Paint", receipt["status"] == "accepted"
          and len(now.counts) != len(was.counts) and index.tolist() == np.where(now.shape == PINS, 1, 0).tolist() and int(index.sum()) == 2 * (12 + 2)
          and [s.material.name for s in strut.material_slots] == ["Strut Paint", "Pin Steel"], [receipt["message"], int(index.sum()), len(index)])

    # --- refusals leave the scene as it was --------------------------------------------------------------------------------------
    bpy.ops.mesh.primitive_cube_add()
    bpy.context.active_object.name = "Plain"
    twin = bpy.data.objects["P_vent"].copy()  # a linked duplicate: one mesh, two objects, each with its own kit_params
    twin.name = "P_vent_twin"
    bpy.context.scene.collection.objects.link(twin)
    send("setObjectTransform", targetObjectName="P_radiator_stack", scale=[2.0, 2.0, 2.0])
    send("setObjectTransform", targetObjectName="P_actuator", scale=[-1.0, 1.0, 1.0])


    def scene_state():
        return (sorted(o.name for o in bpy.data.objects), sorted(m.name for m in bpy.data.meshes),
                {o.name: (len(o.data.polygons), o.get("kit_params")) for o in bpy.data.objects})


    state = scene_state()
    refusals = [
        ("an unknown kit", "brokkr_kitbash.place_part", {"kit": "hydraulic", "part": "tank", "object_name": "X"}, "no kit named 'hydraulic'"),
        ("a kit name that spells a path", "brokkr_kitbash.place_part", {"kit": "../x", "part": "tank", "object_name": "X"}, "kit"),
        ("a kit name with a dot", "brokkr_kitbash.place_part", {"kit": "mechanical.v0", "part": "tank", "object_name": "X"}, "must be 1 to 32 of"),
        ("an unknown part", "brokkr_kitbash.place_part", {"part": "wing", "object_name": "X"}, "has no part 'wing'"),
        ("an out-of-range param", "brokkr_kitbash.place_part", {"part": "tank", "object_name": "X", "params": "radius=5"}, "param 'radius' = 5.0 is outside [0.12, 0.35]"),
        ("a fraction for an integer param", "brokkr_kitbash.place_part", {"part": "tank", "object_name": "X", "params": "segments=12.5"}, "is an integer"),
        ("an existing name", "brokkr_kitbash.place_part", {"part": "tank", "object_name": "P_plate"}, "An object named 'P_plate' exists"),
        ("set_params on a plain mesh", "brokkr_kitbash.set_params", {"object_name": "Plain", "params": "length=1"}, "is not a kit part"),
        ("set_params with an unknown param", "brokkr_kitbash.set_params", {"object_name": "P_tank", "params": "girth=1"}, "has no param 'girth'"),
        ("set_params out of range", "brokkr_kitbash.set_params", {"object_name": "P_tank", "params": "length=0.1"}, "is outside [0.6, 2.0]"),
        ("set_params with a repeated key", "brokkr_kitbash.set_params", {"object_name": "P_tank", "params": "length=1; length=1.2"}, "'length' is given twice"),
        ("report of a plain mesh", "brokkr_kitbash.report", {"object_name": "Plain"}, "is not a kit part"),
        ("set_params on a mesh a linked duplicate shares", "brokkr_kitbash.set_params", {"object_name": "P_vent", "params": "slats=9"}, "shares its mesh 'P_vent' with 1 other user"),
        ("set_params on the linked duplicate", "brokkr_kitbash.set_params", {"object_name": "P_vent_twin", "params": "slats=9"}, "shares its mesh 'P_vent' with 1 other user"),
        ("report of a scaled part", "brokkr_kitbash.report", {"object_name": "P_radiator_stack"}, "'P_radiator_stack' is scaled, mirrored or sheared in the world (scale 2, 2, 2)"),
        ("set_params on a scaled part", "brokkr_kitbash.set_params", {"object_name": "P_radiator_stack", "params": "fins=5"}, "is scaled, mirrored or sheared"),
        ("report of a mirrored part", "brokkr_kitbash.report", {"object_name": "P_actuator"}, "'P_actuator' is scaled, mirrored or sheared"),
        ("report of every part while one is scaled", "brokkr_kitbash.report", {}, "is scaled, mirrored or sheared"),
        ("describe of an unknown part", "brokkr_kitbash.describe", {"part": "wing"}, "has no part 'wing'"),
    ]
    for label, action, fields, expected in refusals:
        receipt, _ = send(action, **fields)
        check(f"refused, scene unchanged: {label}", receipt["status"] != "accepted" and expected in str(receipt["message"]) and scene_state() == state,
              [receipt["status"], receipt["message"]])

    bpy.data.objects.remove(twin)
    send("setObjectTransform", targetObjectName="P_radiator_stack", scale=[1.0, 1.0, 1.0])
    send("setObjectTransform", targetObjectName="P_actuator", scale=[1.0, 1.0, 1.0])
    receipt, alone = send("brokkr_kitbash.set_params", object_name="P_vent", params="slats=9")
    check("with the duplicate gone the vent's mesh is its own again and set_params rebuilds it", receipt["status"] == "accepted" and alone
          and alone["params"]["slats"] == 9 and len(bpy.data.objects["P_vent"].data.polygons) == len(core.build(kit["parts"]["vent"], {"slats": 9}).counts), receipt["message"])
    receipt, whole = send("brokkr_kitbash.report")
    check("with scale back at 1 every part reports again", receipt["status"] == "accepted" and whole and len(whole["parts"]) == 13, receipt["message"])

    # --- the frame kit: every shell an extrude, a section swept along a path --------------------------------------------------
    frame = core.load_kit("frame")
    receipt, described = send("brokkr_kitbash.describe", kit="frame")
    check("describe of the frame kit lists its nine parts, whole", receipt["status"] == "accepted" and described
          and [p["name"] for p in described["parts"]] == list(frame["parts"]) and len(described["parts"]) == 9 and "[truncated]" not in receipt["hostResult"],
          [receipt["message"], len(receipt.get("hostResult") or "")])
    R["frame"] = {}
    for name, part in frame["parts"].items():
        receipt, report = send("brokkr_kitbash.place_part", kit="frame", part=name, object_name=f"F_{name}")
        obj = bpy.data.objects.get(f"F_{name}")
        reference = core.build(part)
        faces = len(obj.data.polygons) if obj else -1
        flat = np.zeros(max(faces, 0), dtype=bool)
        if obj:
            obj.data.attributes["sharp_face"].data.foreach_get("value", flat)
        check(f"place_part frame {name}: core's faces, shells and vertices, a valid mesh, every face flat, no Bevel, sockets in the part frame",
              receipt["status"] == "accepted" and report and obj is not None and faces == len(reference.counts) == report["faces"]
              and report["shells"] == reference.shell_count and not obj.data.validate(verbose=False) and bool(flat.all())
              and np.allclose(np.array([v.co[:] for v in obj.data.vertices]), reference.V, atol=1e-6) and obj.modifiers.get("Kit Bevel") is None
              and (obj["kit_kit"], obj["kit_part"]) == ("frame", name) and report["sockets"] == core.socket_rows(reference.sockets),
              [receipt["message"], faces, len(reference.counts)])
        R["frame"][name] = {"faces": faces, "shells": reference.shell_count, "sockets": [s["name"] for s in reference.sockets]}
    truss = bpy.data.objects["F_truss"]
    truss_mesh = truss.data.name
    receipt, report = send("brokkr_kitbash.set_params", object_name="F_truss", params="pairs=6")
    reference = core.build(frame["parts"]["truss"], {"pairs": 6})
    check("set_params pairs=6 rebuilds the truss in place: 27 shells of core's faces on the same object and mesh", receipt["status"] == "accepted" and report
          and report["shells"] == reference.shell_count == 27 and len(truss.data.polygons) == len(reference.counts) == report["faces"]
          and bpy.data.objects.get("F_truss") == truss and truss.data.name == truss_mesh and report["params"]["pairs"] == 6
          and np.allclose(np.array([v.co[:] for v in truss.data.vertices]), reference.V, atol=1e-6), [receipt["message"], report])
    receipt, report = send("brokkr_kitbash.attach", object_name="F_box_beam", socket="end_a", parent_name="P_bracket", parent_socket="mount")
    beam, bracket = bpy.data.objects["F_box_beam"], bpy.data.objects["P_bracket"]
    seat = np.array(bracket.matrix_world) @ np.array(core.build(kit["parts"]["bracket"], json.loads(bracket["kit_params"])).sockets[0]["matrix"])
    end = np.array(beam.matrix_world) @ np.array(core.build(frame["parts"]["box_beam"]).sockets[0]["matrix"])
    # the connection holds within HELD, 1e-5 m, the rule attach and close share (tests/live/kitbash_assembly.py)
    check("a frame box_beam's end_a seats on a mechanical bracket's mount across the two kits, and holds", receipt["status"] == "accepted" and report
          and beam.parent == bracket and report["connection"]["holds"] is True and report["connection"]["residual"] <= 1e-5
          and float(np.abs(seat[:3, 3] - end[:3, 3]).max()) < 1e-5 and float(np.abs(seat[:3, 2] + end[:3, 2]).max()) < 1e-5,
          [receipt["message"], report and report.get("connection")])

    # --- export ---------------------------------------------------------------------------------------------------------------
    receipt, _ = send("exportGltf", filepath="kit.glb", extras=False, yUp=True, applyModifiers=True, selection=[f"P_{n}" for n in names])
    glb = WORK / "kit.glb"
    meshes = -1
    if glb.is_file():
        blob = glb.read_bytes()
        meshes = len(json.loads(blob[20:20 + int.from_bytes(blob[12:16], "little")]).get("meshes", []))
    check("exportGltf of all thirteen parts succeeds", receipt["status"] == "accepted" and meshes == 13, [receipt["message"], meshes])

    R["placed"] = {name: {"faces": report["faces"], "shells": report["shells"], "bevel": report["bevel"], "sockets": [s["name"] for s in report["sockets"]]}
                   for name, report in placed.items() if report}
except Exception:  # noqa: BLE001  whatever it was, it is a failed check with a name, printed and written, not a missing result file
    check(f"no uncaught error after: {R['checks'][-1]['name'] if R['checks'] else 'the start'}", False, traceback.format_exc().splitlines()[-6:])

R["ok"] = all(c["ok"] for c in R["checks"])
for c in R["checks"]:
    print("CHECK", "ok  " if c["ok"] else "FAIL", c["name"], "" if c["ok"] else c["detail"], flush=True)
Path(OUT + ".result.json").write_text(json.dumps(R, indent=1, default=str), encoding="utf-8")
sys.exit(0 if R["ok"] else 1)
