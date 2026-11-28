"""Live proof of the renderStill GL refusal and the createObject meshType refusal on real bpy.
Launch Blender with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories
(Blender 5.3 ignores BLENDER_USER_RESOURCE_PATH); see docs/install.md.

  BROKKR_ADDON=<path to surfaces/blender/brokkr_bridge> \
    blender -b --factory-startup --python refusals.py -- result.json

The pass outcome runs a real child Blender (a one-pixel Workbench and EEVEE render) and then a real
renderStill. The abort outcome needs a host whose headless GL fails (a container with libEGL and no
GPU), which this script cannot make: it runs the real probe against a stand-in binary that aborts, and
on such a host the first two checks fail instead of passing. Exit status is non-zero if any check fails.
"""
import bpy, sys, os, json, types, tempfile, stat, shutil
from pathlib import Path

ADDON = Path(os.environ["BROKKR_ADDON"]).resolve()
pkg = types.ModuleType("brokkr_bridge"); pkg.__path__ = [str(ADDON)]
sys.modules["brokkr_bridge"] = pkg
from brokkr_bridge import blender_target as bt

out = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "refusals_result.json"
R = {"blender": bpy.app.version_string, "background": bpy.app.background, "platform": sys.platform, "checks": []}


def check(name, ok, detail=None):
    R["checks"].append({"name": name, "ok": bool(ok), "detail": detail})
    print("CHECK", "ok  " if ok else "FAIL", name, detail if not ok else "", flush=True)


work = Path(tempfile.mkdtemp(prefix="brokkr-refusals-live-"))
bpy.ops.wm.read_factory_settings(use_empty=True)
t = bt.BrokkrBlenderTarget(bpy)
t.configure_action_dirs("", str(work))
N = [0]


def act(action, **cmd):
    N[0] += 1; cmd.setdefault("commandId", "c%d" % N[0]); cmd["action"] = action
    return t.run_intent(bpy.context, dict(cmd, requestedBy="test/driver"))


for engine in ("BLENDER_WORKBENCH", "BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
    try:  # the engine enum is dynamic: ask by assignment
        bpy.context.scene.render.engine = engine
    except TypeError:
        continue
    if True:
        failure = bt.gl_render_failure(bpy.app.binary_path, engine)
        check("real one-pixel %s render survives in a child Blender" % engine, failure is None, failure)

bpy.ops.object.camera_add(); bpy.context.scene.camera = bpy.context.active_object
r = act("renderStill", outputPath="shot.png", engine="BLENDER_WORKBENCH", resolutionX=8, resolutionY=8)
check("renderStill Workbench headless renders after the probe", r["status"] == "accepted" and (work / "shot.png").is_file(), r["message"])

stand_in = work / ("abort.cmd" if os.name == "nt" else "abort.sh")
stand_in.write_text("@echo off\r\nexit /b 3\r\n" if os.name == "nt" else "#!/bin/sh\nkill -ABRT $$\n")
stand_in.chmod(stand_in.stat().st_mode | stat.S_IEXEC)
failure = bt.gl_render_failure(str(stand_in), "BLENDER_WORKBENCH")
check("a child that aborts is a refusal reason", failure is not None and "exited with status" in failure, failure)
t.bpy = types.SimpleNamespace(data=bpy.data, path=bpy.path, context=bpy.context, ops=bpy.ops,
                              app=types.SimpleNamespace(background=True, binary_path=str(stand_in)))
bpy.context.scene.render.engine = "BLENDER_WORKBENCH"
r = act("renderStill", outputPath="no.png", engine="BLENDER_WORKBENCH")
check("renderStill refuses and renders nothing", r["status"] == "failed" and "cannot render" in r["message"] and not (work / "no.png").exists(), r["message"])
t.bpy = bpy

for kind in ("LIGHT", "EMPTY", "CAMERA"):
    r = act("createObject", objectType=kind, meshType="CYLINDER")
    check("meshType on %s is refused" % kind, r["status"] == "denied" and "MESH" in r["message"], r["message"])
check("and nothing was created for them", len([o for o in bpy.data.objects if o.type in ("LIGHT", "EMPTY")]) == 0)
r = act("createObject", objectType="MESH", meshType="CUBE")
check("meshType CUBE on a MESH still works", r["status"] == "accepted", r["message"])

shutil.rmtree(work, ignore_errors=True)
json.dump(R, open(out, "w"), indent=1)
sys.exit(0 if all(c["ok"] for c in R["checks"]) else 1)
