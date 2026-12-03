"""Live proof, in a background Blender, of brokkr_reference.fit_shell through run_intent.

A mirrored loft shell made by brokkr_kitbash.shell stands turned and moved in the world: a hard crease column and
the rim's outer column on each half. A camera looks at it from the side, and the four runs are traced where
Blender's own projection draws them on the shell as designed. Then:

  blocked      the shell is rebuilt from a sheet whose two traced columns stand up to 0.12 m off: flow_score reads
               the four traced lines against the build, and little of them is on a built edge
  fit_shell    from that shell and the traces: every trace explained, the request and the mesh untouched
  applied      brokkr_kitbash.shell rebuilds the shell from the returned sheet; flow_score reads every traced line
               on a built edge (the bound sits between the mean of this reading and of the blocked build's, as CHECK prints)
  crease_run   the fitted shell at one level: the rim run and the crease stand where core.crease_run says
  refusals     a trace doubled back over itself, an unknown camera, a scaled shell and a mesh that is no shell,
               each a failed receipt naming its cause, the shell unchanged

The Jacobian by differences (mutant F6: core.lm on the same residual) costs time only: the mirrored column of
tests/test_reference.py, views one at a time, medians of 3 interleaved runs on Starfire, read
SECONDS_ANALYTIC against SECONDS_DIFFERENCES below.

  blender --background --factory-startup --python-exit-code 1 --python surfaces/blender/tests/live/reference_fit.py -- <out>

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

SECONDS_ANALYTIC, SECONDS_DIFFERENCES = (0.07, 0.21), (2.3, 3.9)  # least and most of the three views, 2026-12-03; the fitted cages agree within 0.11 mm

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
target.configure_action_dirs("", tempfile.mkdtemp(prefix="brokkr-reference-fit-live-"))
target.reload_host_actions()
R = {"blender": bpy.app.version_string, "checks": [], "hostErrors": target.host_actions()[1],
     "hostRows": [row["name"] for row in target.host_actions()[0]]}
COUNT = [0]
T0 = time.time()
WIDTH, HEIGHT = 800, 600
RINGS, CREASE, RIM = 6, 1, 3  # the sheet's rings, and its two traced columns


def check(name, ok, detail=None):
    R["checks"].append({"name": name, "ok": bool(ok), "detail": detail})


def send(action, **fields):
    COUNT[0] += 1
    receipt = target.run_intent(bpy.context, {"commandId": f"live-{COUNT[0]}", "requestedBy": "test/driver", "action": action, **fields})
    result = json.loads(receipt["hostResult"]) if receipt.get("hostResult") else None
    print("SEND", f"{time.time() - T0:.1f}s", action, receipt["status"], str(receipt["message"])[:400], flush=True)
    return receipt, result


def designed():
    """The sheet as designed: six rings from y -1 to 1, each from the middle out and down, a fold at column 1."""
    rings = []
    for i in range(RINGS):
        t = i / (RINGS - 1)
        y, lift = -1.0 + 2.0 * t, 0.12 * math.sin(math.pi * t)
        rings.append([[0.0, y, 0.55 + lift], [0.42 + 0.08 * math.sin(2.5 * t), y, 0.5 + lift], [0.8 + 0.05 * t, y, 0.12 + lift], [1.05 + 0.12 * math.sin(3.0 * t), y, -0.3 + 0.1 * t]])
    return {"mirror": True, "rim": 1.0, "creases": [{"column": CREASE, "from": 0, "to": RINGS - 1, "weight": 1.0}], "rings": rings}


def blocking(sheet):
    """The designed sheet with its two traced columns pushed off by smooth bumps, up to 0.12 m."""
    out, r, t = json.loads(json.dumps(sheet)), np.random.default_rng(5), np.linspace(0, 1, RINGS)
    for column in (CREASE, RIM):
        bump = sum(r.normal(0, 1, 3)[None] * np.sin(np.pi * (j + 1) * t + 0.4)[:, None] for j in range(2))
        bump *= 0.12 / np.abs(bump).max()
        for i in range(RINGS):
            out["rings"][i][column] = [round(float(v + d), 6) for v, d in zip(sheet["rings"][i][column], bump[i])]
    return out


def run_of(sheet, column, side):
    """A column's built run in the shell's frame, as core.crease_run builds it twice over."""
    return core.crease_run(core.crease_run(np.array(sheet["rings"])[:, column] * [side, 1, 1]))


def pixels(camera, shell, points):
    out = []
    for p in points:
        x, y, _ = world_to_camera_view(bpy.context.scene, camera, shell.matrix_world @ Vector(p))
        out.append([round(x * WIDTH, 3), round((1.0 - y) * HEIGHT, 3)])
    return out


def flow(lines, shell):
    _, result = send("brokkr_reference.flow_score", camera_name="View", objects=shell.name,
                     lines="; ".join(f"{tag}: " + " ".join(f"{u},{v}" for u, v in line) for tag, line in lines.items()))
    return {tag: row["on"] for tag, row in result["lines"].items()} if result else None


def state(shell):
    return shell["kit_shell"], [tuple(round(c, 7) for c in v.co) for v in shell.data.vertices]


try:
    check("host files admitted with the fit_shell row", not R["hostErrors"] and "brokkr_reference.fit_shell" in R["hostRows"], R["hostErrors"] or R["hostRows"])
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = WIDTH, HEIGHT, 100
    truth = designed()
    send("brokkr_kitbash.shell", object_name="Plate", sheet=json.dumps(truth), thickness=0.03, levels=2)
    shell = bpy.data.objects["Plate"]
    shell.matrix_world = Matrix.Translation((0.3, -0.2, 0.1)) @ Euler((0.0, 0.0, math.radians(15.0))).to_matrix().to_4x4()
    camera = bpy.data.objects.new("View", bpy.data.cameras.new("View"))
    scene.collection.objects.link(camera)
    camera.data.lens, camera.data.sensor_fit = 50.0, "HORIZONTAL"
    camera.location = (3.2, -3.0, 5.2)
    camera.rotation_euler = (Vector((0.3, -0.1, 0.25)) - camera.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()
    runs = {"crease": (CREASE, 1), "crease_m": (CREASE, -1), "rim": (RIM, 1), "rim_m": (RIM, -1)}
    lines = {tag: pixels(camera, shell, core.resampled(run_of(truth, column, side), 40)) for tag, (column, side) in runs.items()}
    inside = all(0 <= u <= WIDTH and 0 <= v <= HEIGHT for line in lines.values() for u, v in line)
    designed_on = flow(lines, shell)
    check("the designed shell: the camera frames all four runs, and flow_score reads each traced line on a built edge", inside and designed_on and min(designed_on.values()) >= 0.9, designed_on)

    # --- blocked: the shell rebuilt from a sheet whose traced columns stand off ---------------------------------------
    blocked = blocking(truth)
    send("brokkr_kitbash.shell", object_name="Plate", sheet=json.dumps(blocked), thickness=0.03, levels=2)
    bpy.context.view_layer.update()
    blocked_on = flow(lines, shell)
    before = state(shell)

    # --- fit_shell -----------------------------------------------------------------------------------------------------
    traces = [{"camera": "View", "run": {"column": column, "from": 0, "to": RINGS - 1}, "side": side, "line": lines[tag]} for tag, (column, side) in runs.items()]
    receipt, fit = send("brokkr_reference.fit_shell", object_name="Plate", traces=json.dumps(traces, separators=(",", ":")))
    ok = receipt["status"] == "accepted" and fit is not None
    check("fit_shell returns a sheet with every trace explained within 3 px, and a row for each of the 12 moved points",
          ok and max(row["unexplained_px"] for row in fit["traces"]) <= 3.0 and len(fit["points"]) == 2 * RINGS and len(receipt["hostResult"]) < 16000,
          fit and {"traces": fit["traces"], "seconds": fit["seconds"], "chars": len(receipt["hostResult"])})
    check("fit_shell wrote nothing: the shell's request and its cage are as they were", state(shell) == before)
    if ok:
        gap, off = (max(float(core._off(core.resampled(run_of(sheet, column, 1), 200), run_of(truth, column, 1)).max()) for column in (CREASE, RIM)) for sheet in (fit["sheet"], blocked))
        check("the fitted runs stand within 5 mm of the designed ones, from a blocking over 0.05 m off them", gap < 0.005 and off > 0.05, [gap, off])
        shares = {(row["ring"], row["point"]): row["prior_share"] for row in fit["points"]}
        check("every moved point reports metres per pixel and a prior share from 0 to 1", all(0.0 <= row["prior_share"] <= 1.0 and row["m_per_px"] >= 0.0 for row in fit["points"]), shares and max(shares.values()))

        # --- applied: brokkr_kitbash.shell is the writer ---------------------------------------------------------------
        applied, _ = send("brokkr_kitbash.shell", object_name="Plate", sheet=json.dumps(fit["sheet"]), thickness=0.03, levels=2)
        bpy.context.view_layer.update()
        fitted_on = flow(lines, shell)
        low, high = sum(blocked_on.values()) / 4, sum(fitted_on.values()) / 4
        bound = math.sqrt(low * high)
        check(f"applied with brokkr_kitbash.shell, flow_score reads the four traced lines on a built edge over {bound:.3f} in the mean: the geometric mean of the fitted build's "
              f"reading ({high:.3f}) and the blocked build's ({low:.3f}), separation {high / bound:.2f} each side; no fitted line reads under 0.9",
              applied["status"] == "accepted" and high / bound >= 1.2 and min(fitted_on.values()) >= 0.9, {"blocked": blocked_on, "fitted": fitted_on})

        # --- crease_run is what Blender builds of both runs ----------------------------------------------------------------
        send("brokkr_kitbash.shell", object_name="Plate", sheet=json.dumps(fit["sheet"]), thickness=0.03, levels=1)
        wall = shell.modifiers["Kit Solidify"]
        wall.show_viewport = False
        mesh = shell.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
        built = np.array([v.co for v in mesh.vertices])
        wall.show_viewport = True
        worst = {tag: max(float(np.linalg.norm(built - p, axis=1).min()) for p in core.crease_run(np.array(fit["sheet"]["rings"])[:, column] * [side, 1, 1])) for tag, (column, side) in runs.items()}
        check("at one level Blender builds the rim run and the crease, on both halves, where core.crease_run says, within 1e-4 m", max(worst.values()) < 1e-4, worst)
        send("brokkr_kitbash.shell", object_name="Plate", sheet=json.dumps(blocked), thickness=0.03, levels=2)

    # --- refusals ----------------------------------------------------------------------------------------------------------
    before = state(shell)
    line = np.array(lines["crease_m"])
    doubled = np.vstack([line[:25], line[24:9:-1] + [0.0, 14.0], line[10:25] + [0.0, 28.0], line[25:]]).round(3).tolist()
    receipt, _ = send("brokkr_reference.fit_shell", object_name="Plate", traces=json.dumps([traces[0], dict(traces[1], line=doubled)], separators=(",", ":")))
    check("a trace doubled back over itself is refused, naming the trace and the span no built run draws", receipt["status"] == "failed" and "traces[1] is not explained" in receipt["message"] and "px along it" in receipt["message"], receipt["message"])
    receipt, _ = send("brokkr_reference.fit_shell", object_name="Plate", traces=json.dumps([dict(traces[0], camera="Nobody")]))
    check("an unknown camera is refused naming the trace", receipt["status"] == "failed" and "traces[0]" in receipt["message"] and "Nobody" in receipt["message"], receipt["message"])
    receipt, _ = send("brokkr_reference.fit_shell", object_name="View", traces=json.dumps(traces[:1]))
    check("an object that is no shell is refused", receipt["status"] == "failed" and "is not a shell" in receipt["message"], receipt["message"])
    shell.scale = (2.0, 2.0, 2.0)
    bpy.context.view_layer.update()
    receipt, _ = send("brokkr_reference.fit_shell", object_name="Plate", traces=json.dumps(traces[:1]))
    shell.scale = (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()
    check("a scaled shell is refused", receipt["status"] == "failed" and "is scaled" in receipt["message"], receipt["message"])
    check("no refusal changed the shell", state(shell) == before)
except Exception:  # noqa: BLE001  whatever it was, it is a failed check with a name, printed and written, not a missing result file
    check(f"no uncaught error after: {R['checks'][-1]['name'] if R['checks'] else 'the start'}", False, traceback.format_exc().splitlines()[-6:])

R["ok"] = all(c["ok"] for c in R["checks"])
for c in R["checks"]:
    print("CHECK", "ok  " if c["ok"] else "FAIL", c["name"], "" if c["ok"] else c["detail"], flush=True)
Path(OUT + ".result.json").write_text(json.dumps(R, indent=1, default=str), encoding="utf-8")
sys.exit(0 if R["ok"] else 1)
