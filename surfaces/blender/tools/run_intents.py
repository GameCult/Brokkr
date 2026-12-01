"""Run a list of Brokkr intents in a background Blender, through the add-on's own agent turn.

  blender --background --factory-startup --python surfaces/blender/tools/run_intents.py -- <recipe.json> [<receipts.json>]

For batch work on files (polishing a generated mesh, rendering a turntable) where no person has a Blender open.
Every intent goes through BrokkrBlenderTarget.run_intent: the action table admits or denies it, host add-on
rows are checked as in a live session, and each gets a receipt. No CultMesh node is opened: the receipts are
written to <receipts.json> (default: the recipe's name with .receipts.json) and nowhere else, so nothing here
shows in a person's Agents panel. This script is the human of its own Blender: it enables the host add-ons the
recipe names, reloads host actions once, and opens and saves the .blend. It refuses to start unless
BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS are set to folders outside a person's own
Blender folders and Blender is really using them (tools/private_dirs.py), so it never reads or writes hers.

The recipe:

  {"requestedBy": "<mind>/<agent>",
   "importDir": "<dir importGltf reads>", "outputDir": "<dir renderStill and exportGltf write>",
   "hostAddons": ["brokkr_mesh_polish"],        optional; modules found beside brokkr_bridge or in hostAddonDirs
   "hostAddonDirs": ["<dir>"],                  optional; extra directories holding host add-on packages
   "openBlend": "<path>", "saveBlend": "<path>",  optional; without openBlend the scene starts empty; saveBlend
                                                is written after the last intent
   "keepGoing": false,                          optional; true runs the rest after a refusal
   "intents": [{"action": "importGltf", "filepath": "ship.glb"}, ...]}

commandId defaults to <recipe stem>-<index>; requestedBy to the recipe's. Exit status: 0 when every intent was
accepted, 3 when one was not (the receipts file says which), 2 when the recipe could not be run at all.
"""
import importlib
import json
import os
import sys
import types
from pathlib import Path

import bpy


def fail(message: str) -> None:
    print(f"run_intents: {message}", file=sys.stderr, flush=True)
    sys.exit(2)


def main() -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import private_dirs
    refused = private_dirs.refusal(os.environ, os.path.expanduser("~"), lambda kind: bpy.utils.user_resource(kind))
    if refused:
        fail(refused)
    arguments = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not arguments:
        fail("usage: blender --background --factory-startup --python run_intents.py -- <recipe.json> [<receipts.json>]")
    recipe_path = Path(arguments[0]).resolve()
    receipts_path = Path(arguments[1]).resolve() if len(arguments) > 1 else recipe_path.with_suffix(".receipts.json")
    try:
        recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        fail(f"cannot read {recipe_path}: {error}")
    unknown = set(recipe) - {"requestedBy", "importDir", "outputDir", "hostAddons", "hostAddonDirs", "openBlend",
                             "saveBlend", "keepGoing", "intents"}
    if unknown or not isinstance(recipe.get("intents"), list):
        fail(f"recipe has unknown keys {sorted(unknown)} or no intents array")

    surface = Path(__file__).resolve().parents[1]
    package = types.ModuleType("brokkr_bridge")  # the add-on's modules without registering its panel or timers
    package.__path__ = [str(surface / "brokkr_bridge")]
    sys.modules["brokkr_bridge"] = package
    target_module = importlib.import_module("brokkr_bridge.blender_target")

    if recipe.get("openBlend"):
        bpy.ops.wm.open_mainfile(filepath=str(Path(recipe["openBlend"]).resolve()))
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)  # no default cube, camera or light
    import addon_utils
    for directory in [str(surface)] + [str(Path(d).resolve()) for d in recipe.get("hostAddonDirs", [])]:
        if directory not in sys.path:
            sys.path.append(directory)
    for module in recipe.get("hostAddons", []):
        if addon_utils.enable(module, default_set=True) is None:
            fail(f"host add-on {module!r} could not be enabled")

    target = target_module.BrokkrBlenderTarget(bpy)
    target.configure_action_dirs(recipe.get("importDir", ""), recipe.get("outputDir", ""))
    target.reload_host_actions()
    _, errors = target.host_actions()
    if errors:
        fail(f"host actions refused: {errors}")

    receipts, status = [], 0
    for index, intent in enumerate(recipe["intents"]):
        command = dict(intent)
        command.setdefault("commandId", f"{recipe_path.stem}-{index}")
        command.setdefault("requestedBy", recipe.get("requestedBy", ""))
        receipt = target.run_intent(bpy.context, command)
        receipts.append(receipt)
        print("RECEIPT", command["commandId"], command.get("action"), receipt["status"],
              str(receipt.get("message", "")).replace("\n", " | ")[:300], flush=True)
        if receipt["status"] != "accepted":
            status = 3
            if not recipe.get("keepGoing"):
                break
    receipts_path.write_text(json.dumps(receipts, indent=1, default=str), encoding="utf-8")
    if recipe.get("saveBlend") and (status == 0 or recipe.get("keepGoing")):
        bpy.ops.wm.save_as_mainfile(filepath=str(Path(recipe["saveBlend"]).resolve()))
    return status


if __name__ == "__main__":
    sys.exit(main())
