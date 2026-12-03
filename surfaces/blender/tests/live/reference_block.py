"""Live proof, in a background Blender, of brokkr_reference.block_plate through run_intent.

A plate stands in a frame turned and moved in the world: an empty, "Frame". Its truth is a five-sided crown with
bowed sides, built by brokkr_kitbash.shell from core.plate_sheet, and two cameras 60 degrees apart look at it. Each
side is traced in both views where Blender's own projection draws the side as core.crease_run builds it. Then:

  block_plate  from the frame, the corner names and the ten traces, no blocking: a sheet with every trace
               explained, each corner decided by the views, nothing written to the scene
  built        brokkr_kitbash.shell takes the sheet without refusal, and at one level Blender builds each crown
               side where core.crease_run says
  fit_shell    with the returned fit_traces on the built plate: accepted, every trace explained, and no point
               moved over MOVED (fairness holds a bowed side in and fit_shell's own prior lets it out:
               tests/test_reference.py test_the_blocking_goes_to_the_parser_and_to_fit_shell reads 74 mm of
               it where a pixel is 27 mm; here a pixel is 5 mm). MOVED, GAP and GAP_MIRRORED each stand between
               this scene's reading and a mutant's
  mirrored     a mirrored plate with two seam corners, traced the same way: the seam stays on x = 0,
               brokkr_kitbash.shell builds both halves, and Blender builds the seam's side and a free side where
               core.crease_run says
  refusals     a scaled frame, an unknown camera and a side nobody traced, each a failed receipt naming its cause

  blender --background --factory-startup --python-exit-code 1 --python surfaces/blender/tests/live/reference_block.py -- <out>

Run it with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories (it refuses
without them). <out> is an absolute path: it writes <out>.result.json and exits 1 when a check failed. Not part
of the unittest run: it needs Blender.
"""
import json
import math
import os
import sys
import tempfile
import time
import traceback
import types
from pathlib import Path

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Euler, Matrix, Vector

SURFACE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SURFACE / "tools"))
import private_dirs  # noqa: E402

_refused = private_dirs.refusal(os.environ, os.path.expanduser("~"), lambda kind: bpy.utils.user_resource(kind))
if _refused:
    raise SystemExit(_refused)
OUT = sys.argv[sys.argv.index("--") + 1]
if not os.path.isabs(OUT):
    raise SystemExit(f"<out> must be an absolute path, not {OUT!r}: a relative one lands in Blender's start directory")
package = types.ModuleType("brokkr_bridge")
package.__path__ = [str(SURFACE / "brokkr_bridge")]
sys.modules["brokkr_bridge"] = package
from brokkr_bridge import blender_target as bt  # noqa: E402

import addon_utils  # noqa: E402

sys.path.append(str(SURFACE))
bpy.ops.wm.read_factory_settings(use_empty=True)
for module in ("brokkr_mesh_polish", "brokkr_kitbash", "brokkr_reference"):
    addon_utils.enable(module, default_set=True)
from brokkr_reference import core  # noqa: E402

target = bt.BrokkrBlenderTarget(bpy)
target.configure_action_dirs("", tempfile.mkdtemp(prefix="brokkr-reference-block-live-"))
target.reload_host_actions()
R = {"blender": bpy.app.version_string, "checks": [], "hostErrors": target.host_actions()[1],
     "hostRows": [row["name"] for row in target.host_actions()[0]]}
COUNT = [0]
T0 = time.time()
WIDTH, HEIGHT = 1000, 800
MOVED, GAP, GAP_MIRRORED = 0.0165, 0.0088, 0.0273  # metres, each the geometric mean of this scene's reading and its least mutant's (lodur:ruling:deterministic-bound-margin), the mutants run through this script on a copy of the surface: fit_shell moves a point of the blocked plate 0.0048 (FAIR 0.05: 0.0565), the blocked crown stands 0.0027 from its truth (FAIR 0.05: 0.0288), the mirrored crown 0.0140 (FAIR 0.05: 0.0534; no end terms: 0.0646). Separations 3.4, 3.3 and 1.95 each side. A pixel is 5 mm here and the traces are exact, where weaker fairness reads nearer (FAIR 0.5: 0.0011, 0.0018, 0.0054): tests/test_reference.py test_fairness_is_set_by_the_rendered_roof says why 0.2 stands


def check(name, ok, detail=None):
    R["checks"].append({"name": name, "ok": bool(ok), "detail": detail})


def send(action, **fields):
    COUNT[0] += 1
    receipt = target.run_intent(bpy.context, {"commandId": f"live-{COUNT[0]}", "requestedBy": "test/driver", "action": action, **fields})
    result = json.loads(receipt["hostResult"]) if receipt.get("hostResult") else None
    print("SEND", f"{time.time() - T0:.1f}s", action, receipt["status"], str(receipt["message"])[:400], flush=True)
    return receipt, result


def built(chain):
    return core.crease_run(core.crease_run(np.asarray(chain, float)))


def pentagon():
    """Five sides as five-point cage chains: a plate 1.2 m across facing -y, its corners up to 0.15 m off the plane
    y = 0, each side bowed 8% of its length toward -y and 35% outward in the plate."""
    angles = [2 * math.pi * i / 5 + 0.3 for i in range(5)]
    P = np.array([[0.6 * math.cos(t), 0.15 * math.cos(2 * t), 0.6 * math.sin(t)] for t in angles])
    s, sides = np.linspace(0, 1, 5)[:, None], []
    for a, b in zip(P, np.roll(P, -1, axis=0)):
        sides.append(a + s * (b - a) + np.sin(math.pi * s) * np.linalg.norm(b - a) * (0.08 * np.array([0, -1.0, 0]) + 0.35 * (a + b) / np.linalg.norm(a + b)))
    return sides


def half():
    """A mirrored plate's authored half as chains: the seam's side on x = 0, bowed in the plane, and three free sides."""
    P = np.array([[0.0, 0.0, 0.5], [0.0, 0.0, -0.5], [0.5, 0.1, -0.4], [0.3, 0.1, 0.4]])
    s, sides = np.linspace(0, 1, 5)[:, None], []
    for i, (a, b) in enumerate(zip(P, np.roll(P, -1, axis=0))):
        bow = np.array([0.0, -0.3, 0.0]) if i == 0 else np.array([0.25, -0.1, 0.0]) if i == 1 else np.zeros(3)
        sides.append(a + s * (b - a) + np.sin(math.pi * s) * np.linalg.norm(b - a) * bow)
    return sides


def pixels(camera, frame, points, side=1):
    out = []
    for p in np.asarray(points, float) * [side, 1, 1]:
        x, y, _ = world_to_camera_view(bpy.context.scene, camera, frame.matrix_world @ Vector(p))
        out.append([round(x * WIDTH, 3), round((1.0 - y) * HEIGHT, 3)])
    return out


def chains_of(out):
    n, first, chains = sum(side["points"] - 1 for side in out["sides"]), 0, []
    for side in out["sides"]:
        chains.append([(first + m) % n for m in range(side["points"])])
        first += side["points"] - 1
    return chains


def at_one_level(name, sheet, chains, mirror=False):
    """The furthest a crown side as core.crease_run builds it at one level stands from a vertex Blender built."""
    send("brokkr_kitbash.shell", object_name=name, sheet=json.dumps(sheet), thickness=0.03, levels=1)
    shell = bpy.data.objects[name]
    wall = shell.modifiers["Kit Solidify"]
    wall.show_viewport = False
    mesh = np.array([v.co for v in shell.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh().vertices])
    wall.show_viewport = True
    verts = np.array(sheet["verts"])
    return max(float(np.linalg.norm(mesh - p * [side, 1, 1], axis=1).min()) for chain in chains for side in ((1, -1) if mirror else (1,)) for p in core.crease_run(verts[chain]))


def snapshot():
    return sorted((o.name, o.type, tuple(round(c, 6) for row in o.matrix_world for c in row), o.get("kit_shell")) for o in bpy.data.objects)


try:
    check("host files admitted with the block_plate row", not R["hostErrors"] and "brokkr_reference.block_plate" in R["hostRows"], R["hostErrors"] or R["hostRows"][-4:])
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = WIDTH, HEIGHT, 100
    frame = bpy.data.objects.new("Frame", None)
    scene.collection.objects.link(frame)
    frame.matrix_world = Matrix.Translation((0.3, -0.2, 1.0)) @ Euler((0.0, 0.0, math.radians(15.0))).to_matrix().to_4x4()
    cameras = []
    for name, azimuth in (("A", 15.0), ("B", 75.0)):
        camera = bpy.data.objects.new(name, bpy.data.cameras.new(name))
        scene.collection.objects.link(camera)
        camera.data.lens, camera.data.sensor_fit = 50.0, "HORIZONTAL"
        a = math.radians(azimuth)
        camera.location = Vector((0.3, -0.2, 1.0)) + 7.0 * Vector((math.sin(a), -math.cos(a), 0.15))
        camera.rotation_euler = (Vector((0.3, -0.2, 1.0)) - camera.location).to_track_quat("-Z", "Y").to_euler()
        cameras.append(camera)
    bpy.context.view_layer.update()

    # --- the truth, built by brokkr_kitbash.shell, and its sides traced in both views -------------------------------
    names = [f"c{i}" for i in range(5)]
    sides = pentagon()
    crown = np.concatenate([side[:-1] for side in sides])
    truth = core.plate_sheet(crown, [0, 4, 8, 12, 16], facing=[0.0, -1.0, 0.0])
    made, _ = send("brokkr_kitbash.shell", object_name="Truth", sheet=json.dumps(truth), thickness=0.03, levels=2)
    bpy.data.objects["Truth"].matrix_world = frame.matrix_world
    bpy.context.view_layer.update()
    traces = [{"camera": camera.name, "from": names[i], "to": names[(i + 1) % 5], "side": 1, "line": pixels(camera, frame, core.resampled(built(side), 24))} for i, side in enumerate(sides) for camera in cameras]
    inside = all(0 <= u <= WIDTH and 0 <= v <= HEIGHT for trace in traces for u, v in trace["line"])
    check("brokkr_kitbash.shell builds the truth from core.plate_sheet, and both cameras frame every side", made["status"] == "accepted" and inside, made["message"])

    # --- block_plate ------------------------------------------------------------------------------------------------------
    before = snapshot()
    receipt, out = send("brokkr_reference.block_plate", frame_object="Frame", plate=json.dumps({"corners": names}), traces=json.dumps(traces, separators=(",", ":")))
    ok = receipt["status"] == "accepted" and out is not None
    check(f"block_plate returns a sheet with every trace explained within {core.TOL:g} px and each corner decided by the views",
          ok and max(row["unexplained_px"] for side in out["sides"] for row in side["traces"]) <= core.TOL and {corner["decided_by"] for corner in out["corners"]} == {"views"}
          and len(receipt["hostResult"]) < 16000,
          out and {"sides": [side["points"] for side in out["sides"]], "corners": [[corner["parallax_deg"], corner["m_per_px"], corner["prior_share"]] for corner in out["corners"]],
                   "rounds": out["rounds"], "seconds": out["seconds"], "chars": len(receipt["hostResult"])} or receipt["message"])
    check("block_plate wrote nothing: every object is as it was", snapshot() == before)
    if ok:
        chains = chains_of(out)
        verts = np.array(out["sheet"]["verts"])
        gap = max(float(core._off(built(verts[chain]), core.resampled(built(side), 400)).max()) for chain, side in zip(chains, sides))
        check(f"the blocked crown as built stands within {GAP:g} m of the truth's", gap < GAP, gap)
        worst = at_one_level("Blocked", out["sheet"], chains)
        check("brokkr_kitbash.shell takes the blocked sheet, and at one level Blender builds every crown side where core.crease_run says, within 1e-4 m",
              "Blocked" in bpy.data.objects and worst < 1e-4, worst)
        applied, _ = send("brokkr_kitbash.shell", object_name="Blocked", sheet=json.dumps(out["sheet"]), thickness=0.03, levels=2)
        bpy.data.objects["Blocked"].matrix_world = frame.matrix_world
        bpy.context.view_layer.update()
        receipt, fit = send("brokkr_reference.fit_shell", object_name="Blocked", traces=json.dumps(out["fit_traces"], separators=(",", ":")))
        moved = fit and max(point["moved_m"] for point in fit["points"])
        check(f"fit_shell takes the returned fit_traces on the built plate: accepted, every trace explained, no point moved over {MOVED:g} m",
              applied["status"] == "accepted" and receipt["status"] == "accepted" and len(out["fit_traces"]) == 10 and out["left_out"] == [] and moved < MOVED
              and max(row["unexplained_px"] for row in fit["traces"]) <= core.TOL, {"moved_m": moved} if fit else receipt["message"])

    # --- a mirrored plate ---------------------------------------------------------------------------------------------------
    names = ["top", "bottom", "low", "high"]
    sides = half()
    traces = [{"camera": camera.name, "from": names[i], "to": names[(i + 1) % 4], "side": side_, "line": pixels(camera, frame, core.resampled(built(side), 24), side_)}
              for i, side in enumerate(sides) for camera, side_ in ((cameras[0], 1), (cameras[1], 1), (cameras[0], -1))]
    traces = [trace for trace in traces if not (trace["from"] == "top" and trace["side"] == -1)]  # the seam's side is its own reflection
    receipt, out = send("brokkr_reference.block_plate", frame_object="Frame", plate=json.dumps({"corners": names, "mirror": True, "seam": ["top", "bottom"]}),
                        traces=json.dumps(traces, separators=(",", ":")))
    ok = receipt["status"] == "accepted" and out is not None
    if ok:
        chains = chains_of(out)
        verts = np.array(out["sheet"]["verts"])
        gap = max(float(core._off(built(verts[chain]), core.resampled(built(side), 400)).max()) for chain, side in zip(chains, sides))
        check(f"a mirrored plate: the seam's corners are decided by the mirror plane, its side stays on x = 0, and the crown as built stands within {GAP_MIRRORED:g} m of the truth's",
              [corner["decided_by"] for corner in out["corners"]][:2] == ["mirror", "mirror"] and float(np.abs(verts[chains[0], 0]).max()) == 0.0 and gap < GAP_MIRRORED,
              {"gap": gap, "sides": [side["points"] for side in out["sides"]], "corners": [corner["decided_by"] for corner in out["corners"]], "poles": out["sheet"]["poles"]})
        worst = at_one_level("Mirrored", out["sheet"], chains, mirror=True)
        check("brokkr_kitbash.shell builds both halves of the mirrored sheet, and at one level Blender builds the seam's side and the free sides, on both halves, where core.crease_run says, within 1e-4 m",
              "Mirrored" in bpy.data.objects and worst < 1e-4, worst)
    else:
        check("block_plate blocks a mirrored plate", False, receipt["message"])

    # --- refusals ---------------------------------------------------------------------------------------------------------
    before = snapshot()
    plate, text = json.dumps({"corners": names, "mirror": True, "seam": ["top", "bottom"]}), json.dumps(traces, separators=(",", ":"))
    receipt, _ = send("brokkr_reference.block_plate", frame_object="Frame", plate=plate, traces=json.dumps([dict(traces[0], camera="Nobody")] + traces[1:], separators=(",", ":")))
    check("an unknown camera is refused naming the trace", receipt["status"] == "failed" and "traces[0]" in receipt["message"] and "Nobody" in receipt["message"], receipt["message"])
    receipt, _ = send("brokkr_reference.block_plate", frame_object="Frame", plate=plate, traces=json.dumps([trace for trace in traces if trace["from"] != "low"], separators=(",", ":")))
    check("a side nobody traced is refused by its corners' names", receipt["status"] == "failed" and "the side from 'low' to 'high' is traced in no view" in receipt["message"], receipt["message"])
    receipt, _ = send("brokkr_reference.block_plate", frame_object="Frame", plate=plate, traces=text, plane="0,0,0; 0,0")
    check("a plane that is not a point and a normal is refused", receipt["status"] == "failed" and "plane" in receipt["message"], receipt["message"])
    check("no refusal changed the scene", snapshot() == before)
    frame.scale = (2.0, 2.0, 2.0)
    bpy.context.view_layer.update()
    receipt, _ = send("brokkr_reference.block_plate", frame_object="Frame", plate=plate, traces=text)
    check("a scaled frame is refused", receipt["status"] == "failed" and "scaled" in receipt["message"], receipt["message"])
except Exception:  # noqa: BLE001  whatever it was, it is a failed check with a name, printed and written, not a missing result file
    check(f"no uncaught error after: {R['checks'][-1]['name'] if R['checks'] else 'the start'}", False, traceback.format_exc().splitlines()[-6:])

R["ok"] = all(c["ok"] for c in R["checks"])
for c in R["checks"]:
    print("CHECK", "ok  " if c["ok"] else "FAIL", c["name"], "" if c["ok"] else c["detail"], flush=True)
Path(OUT + ".result.json").write_text(json.dumps(R, indent=1, default=str), encoding="utf-8")
sys.exit(0 if R["ok"] else 1)
