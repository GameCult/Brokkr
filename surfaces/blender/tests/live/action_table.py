"""Live proof, in GUI Blender with the add-on installed as an extension, that the action table is the one admission.

  BROKKR_SCRATCH=<scratch dir: the blend file is saved here, so the default '//.brokkr/blender-editor.ccmp' lands here>
  BROKKR_ADDON_MODULE=<default bl_ext.user_default.brokkr_bridge, the extension install>
  BROKKR_CULTLIB=<CultLib packages dir>
    blender --python action_table.py -- <out>

Run it in Blender with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories
(Blender 5.3 ignores BLENDER_USER_RESOURCE_PATH; without them the operator's own extensions folder is used). The script
refuses to run when they are unset. Every intent is put into the node
database as brokkr-ctl does and answered by the add-on's own 1 s drain (the sink is on). For every action in actions.json:

  * malformed intents generated from its table entry (an unknown field, a wrong type, an enum miss, a bound miss,
    a missing required field, a string or array rule broken, an 'only' broken) are each 'denied', add no undo step
    and leave the scene unchanged: one undo after them reverts the canary step that preceded them;
  * one valid intent is accepted and, when the entry's changesScene is true, is exactly one undo step (undo restores the
    scene, redo brings it back); when false it pushes none.

A final check holds a receipt write back once and proves the intent still ran exactly once (the drain claims first).
Undo and redo are read only here, by this driver. Writes <out>.result.json, then quits Blender.
"""
import importlib
import json
import os
import sys
import traceback
from pathlib import Path

import bpy

import os as _os

for _name in ("BLENDER_USER_CONFIG", "BLENDER_USER_EXTENSIONS", "BLENDER_USER_SCRIPTS"):
    if not _os.environ.get(_name):  # this Blender ignores BLENDER_USER_RESOURCE_PATH: without these, her own extensions folder is used
        raise SystemExit(f"{_name} is not set: run this in private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories")
if _os.path.normcase(_os.path.abspath(bpy.utils.user_resource("EXTENSIONS"))) != _os.path.normcase(_os.path.abspath(_os.environ["BLENDER_USER_EXTENSIONS"])):
    raise SystemExit("Blender's extensions folder is not BLENDER_USER_EXTENSIONS; refusing to touch it")

SCRATCH = Path(os.environ["BROKKR_SCRATCH"]).resolve()
SCRATCH.mkdir(parents=True, exist_ok=True)
OUT = sys.argv[sys.argv.index("--") + 1]
MODULE = os.environ.get("BROKKR_ADDON_MODULE", "bl_ext.user_default.brokkr_bridge")
R = {"blender": bpy.app.version_string, "module": MODULE, "checks": [], "actions": {}}

bpy.ops.preferences.addon_enable(module=MODULE)
addon = importlib.import_module(MODULE)
bt = importlib.import_module(MODULE + ".blender_target")
at = importlib.import_module(MODULE + ".action_table")
prefs = bpy.context.preferences.addons[MODULE].preferences
bpy.ops.wm.save_as_mainfile(filepath=str(SCRATCH / "live.blend"))
CACHE = str(SCRATCH / "queue.ccmp")
prefs.cultmesh_cache_path = CACHE
prefs.debug_mirror_root = ""
prefs.output_dir = str(SCRATCH / "out")
prefs.import_dir = str(SCRATCH / "out")  # importGltf reads what exportGltf wrote
prefs.auto_drain_commands = True  # the sink
prefs.cultlib_py_src = os.environ.get("BROKKR_CULTLIB", prefs.cultlib_py_src)
(SCRATCH / "out").mkdir(exist_ok=True)
adapter = addon.target()
R["table_actions"] = [a["name"] for a in at.table()["actions"]]


def check(name, ok, detail=None):
    R["checks"].append({"name": name, "ok": bool(ok), "detail": detail})


def win():
    return bpy.context.temp_override(window=bpy.context.window_manager.windows[0])


def undo():
    with win():
        bpy.ops.ed.undo()


def redo():
    with win():
        bpy.ops.ed.redo()


def node():
    return adapter._open_node(CACHE, prefs.cultlib_py_src)


N = [0]


def queue(**cmd):
    N[0] += 1
    cid = "live-%04d" % N[0]
    n, docs = node()
    cmd.update(commandId=cid, schema=bt.COMMAND_INTENT_SCHEMA, requestedBy="nibu/hands")
    n.database.put(docs["command_intent"], f"blender/commands/{cid}", cmd)
    return cid


def receipt(cid):
    n, _ = node()
    return n.database.snapshot().get(bt.COMMAND_RECEIPT_SCHEMA, {}).get(f"blender/receipts/{cid}")


def pending():
    n, _ = node()
    return n.database.snapshot().get(bt.COMMAND_INTENT_SCHEMA, {})


def names():
    return sorted(o.name for o in bpy.data.objects)


def r3(values):
    return [round(float(v), 4) for v in values]


def sig():
    """What an agent intent can change, as one comparable value."""
    scene = bpy.context.scene
    world = scene.world
    background = world.node_tree.nodes.get("Background") if world and world.node_tree else None
    return json.dumps({
        "objects": [[o.name, o.type, r3(o.location), r3(o.rotation_euler), r3(o.scale), o.hide_viewport, o.hide_render,
                     o.parent.name if o.parent else "", sorted(k for k in o.keys() if not k.startswith("_")),
                     [[m.name, m.type] for m in o.modifiers], o.select_get()] for o in bpy.data.objects],
        "active": bpy.context.view_layer.objects.active.name if bpy.context.view_layer.objects.active else "",
        "materials": [[m.name, r3(m.diffuse_color)] for m in bpy.data.materials],
        "groups": [[g.name, len(g.nodes), len(g.links)] for g in bpy.data.node_groups],
        "cameras": [[c.name, c.lens, c.type, c.panorama_type] for c in bpy.data.cameras],
        "lights": [[l.name, l.energy, r3(l.color), l.type] for l in bpy.data.lights],
        "world": [world.name, r3(background.inputs["Color"].default_value), round(background.inputs["Strength"].default_value, 4)] if background else None,
        "camera": scene.camera.name if scene.camera else "",
        "render": [scene.render.engine, scene.render.resolution_x, scene.render.resolution_y],
        "counts": [len(bpy.data.objects), len(bpy.data.meshes), len(bpy.data.images)],
    }, sort_keys=True)


# ---- table-generated intents -------------------------------------------------------------------------------------

SAMPLES = [  # (action, prep intents queued and run unmeasured first, the valid sample)
    ("createObject", [], {"objectType": "MESH", "name": "LiveCube", "location": [2, 0, 0], "size": 2}),
    ("deleteObject", [{"action": "createObject", "objectType": "EMPTY", "name": "LiveDoomed"}], {"targetObjectName": "LiveDoomed"}),
    ("setObjectTransform", [], {"targetObjectName": "LiveCube", "location": [2, 3, 0], "rotationEuler": [0, 0, 0.5], "scale": [1, 2, 1]}),
    ("setObjectVisibility", [], {"targetObjectName": "LiveCube", "visible": False}),
    ("setObjectParent", [], {"targetObjectName": "LiveCube", "parentObjectName": "Cube"}),
    ("setObjectCustomProperty", [], {"targetObjectName": "LiveCube", "propertyName": "liveProp", "value": 3}),
    ("selectObject", [], {"targetObjectName": "Camera"}),
    ("assignMaterial", [], {"targetObjectName": "LiveCube", "materialName": "LiveMat", "color": [0.1, 0.2, 0.3]}),
    ("exportGltf", [], {"filepath": "live.glb"}),
    ("importGltf", [], {"filepath": "live.glb"}),
    ("setCamera", [], {"targetObjectName": "Camera", "lens": 35, "cameraType": "PANO", "panoramaType": "FISHEYE_EQUIDISTANT", "active": True}),
    ("setLight", [], {"targetObjectName": "Light", "energy": 500, "color": [1, 0.5, 0], "lightType": "SUN"}),
    ("setWorld", [], {"color": [0.1, 0.1, 0.2], "strength": 1.5}),
    ("renderStill", [], {"outputPath": "live.png", "engine": "CYCLES", "resolutionX": 8.0, "resolutionY": 8}),  # a whole float: the table hands Blender an int
    ("look", [], {}),
    ("createNodeGroup", [], {"treeKey": "LiveG", "interface": [{"inOut": "INPUT", "name": "Geometry", "type": "Geometry"},
                                                               {"inOut": "OUTPUT", "name": "Geometry", "type": "Geometry"},
                                                               {"inOut": "INPUT", "name": "Count", "type": "Int", "default": 8}]}),
    ("addNode", [], {"treeKey": "LiveG", "id": "m1", "blIdname": "ShaderNodeMath", "location": [100, 0], "label": "live"}),
    ("linkSockets", [], {"treeKey": "LiveG", "fromNode": "gin", "fromSocket": "Geometry", "toNode": "gout", "toSocket": "Geometry"}),
    ("unlinkSockets", [], {"treeKey": "LiveG", "toNode": "gout", "toSocket": "Geometry"}),
    ("removeNode", [], {"treeKey": "LiveG", "id": "m1"}),
    ("addModifier", [], {"objectName": "LiveCube", "treeKey": "LiveG", "modifierName": "LiveMod"}),
    ("setModifierInput", [], {"objectName": "LiveCube", "modifierName": "LiveMod", "socket": "Count", "value": 4}),
    ("removeModifier", [], {"objectName": "LiveCube", "modifierName": "LiveMod"}),
]
WRONG = {"string": 5, "number": "x", "integer": "x", "boolean": "x", "array": "x", "object": []}


def malformed(action, sample):
    """Intents the table refuses, each derived from one rule of the action's entry. [(label, fields)]"""
    row = at.entry(action)
    out = [("unknown field", {**sample, "zzUnknown": 1})]
    specs = {f["name"]: f for f in row["fields"]}
    for name, spec in specs.items():
        def vary(label, value):
            out.append((f"{name}: {label}", {**sample, name: value}))
        kind = spec["type"]
        if kind in WRONG:
            vary("wrong type", WRONG[kind])
        if spec.get("required") and name in sample:
            out.append((f"{name}: required missing", {k: v for k, v in sample.items() if k != name}))
        if "enum" in spec:
            vary("enum miss", "nope_")
        if kind in ("number", "integer"):
            vary("above maximum", spec["maximum"] + 1)
            vary("below minimum", spec["minimum"] - 1)
        if kind == "string" and "enum" not in spec:
            if spec.get("minLength", 0) >= 1:
                vary("below minLength", "")
            if "maxLength" in spec:
                vary("above maxLength", "x" * (spec["maxLength"] + 1))
            if "chars" in spec:
                vary("outside charset", "a\n")
            if "prefixes" in spec:
                vary("no prefix", "Q")
            if "forbid" in spec and isinstance(sample.get(name), str):
                vary("forbidden part", sample[name] + spec["forbid"][0])
        if kind == "array":
            item = spec["items"]
            if spec.get("minItems", 0) >= 1:
                vary("below minItems", [None][:0] if spec["minItems"] == 1 else [0] * (spec["minItems"] - 1))
            if "maxItems" in spec and item["type"] == "number":
                vary("above maxItems", [0] * (spec["maxItems"] + 1))
            if item["type"] == "number":
                low = [item["minimum"]] * spec.get("minItems", 1)
                vary("item above maximum", [item["maximum"] + 1] + low[1:])
                vary("item below minimum", [item["minimum"] - 1] + low[1:])
            vary("item wrong type", [WRONG.get(item["type"], 5)] + [0] * (spec.get("minItems", 1) - 1))
            if item["type"] == "object":
                vary("item missing a property", [{"inOut": "INPUT", "type": "Int"}])
                vary("item unknown property", [{"inOut": "INPUT", "name": "a", "type": "Int", "zzUnknown": 1}])
        if "only" in spec:
            sibling = specs[spec["only"]["field"]]
            other = next(v for v in sibling["enum"] if v not in spec["only"]["in"])
            out.append((f"{name}: only applies to {spec['only']['field']} in {spec['only']['in']}",
                        {**{k: v for k, v in sample.items() if k != name}, spec["only"]["field"]: other, name: spec["enum"][0]}))
    return out


# ---- steps -------------------------------------------------------------------------------------------------------

S = {}
WAIT = {"ticks": 0}


def until(pred, limit=40):
    def step():
        WAIT["ticks"] += 1
        if pred():
            WAIT["ticks"] = 0
            return True
        if WAIT["ticks"] > limit:
            raise TimeoutError("the drain did not receipt in time")
        return False
    return step


def once(fn):
    def step():
        fn()
        return True
    return step


def drained(key):
    return lambda: all(receipt(c) for c in S[key])


def run_all(key, intents):
    S[key] = [queue(**fields) for fields in intents]


def per_action(action, prep, sample):
    row = at.entry(action)
    key = action
    info = R["actions"][action] = {"changesScene": row["changesScene"]}
    scene_changing = row["changesScene"]

    def baseline():
        S[key + ":sig0"] = sig()
        S[key + ":names0"] = names()

    def malformed_queue():
        bad = malformed(action, sample)
        S[key + ":labels"] = [label for label, _ in bad]
        run_all(key + ":bad", [{"action": action, **fields} for _, fields in bad])

    def malformed_check():
        got = [receipt(c) for c in S[key + ":bad"]]
        labels = S[key + ":labels"]
        not_denied = [(l, r["status"], r["message"]) for l, r in zip(labels, got) if r["status"] != "denied"]
        info["malformed"] = len(got)
        info["messages"] = {l: r["message"] for l, r in zip(labels, got)}
        steps_added = [l for l, r in zip(labels, got) if r["undoLabel"]]
        check(f"{action}: {len(got)} table-generated malformed intents are each denied", got and not not_denied, not_denied[:5])
        check(f"{action}: a denied intent carries no undoLabel", not steps_added, steps_added[:5])
        check(f"{action}: the scene is unchanged by the malformed intents", sig() == S[key + ":sig1"], None)
        undo()  # one undo: if a malformed intent had pushed a step, the canary would survive
        check(f"{action}: no malformed intent added an undo step (one undo reverts the canary before them)",
              sig() == S[key + ":sig0"], {"names": names(), "was": S[key + ":names0"]})

    def canary_queue(tag):
        run_all(key + ":canary" + tag, [{"action": "createObject", "objectType": "MESH", "name": "Canary" + tag, "location": [0, 0, 9]}])

    def canary_check():
        r = receipt(S[key + ":canary1"][0])
        S[key + ":sig1"] = sig()
        check(f"{action}: the canary is accepted with one undoLabel", r["status"] == "accepted" and r["undoLabel"], r)

    def valid_queue():
        S[key + ":sigv0"] = sig()
        run_all(key + ":valid", [{"action": action, **sample}])

    def valid_check():
        r = receipt(S[key + ":valid"][0])
        info["valid"] = {"status": r["status"], "message": r["message"], "undoLabel": r["undoLabel"]}
        after = sig()
        S[key + ":sigv1"] = after
        check(f"{action}: the valid intent is accepted", r["status"] == "accepted", r)
        if scene_changing:
            check(f"{action}: changesScene is true, so the receipt carries an undoLabel", r["undoLabel"].startswith(f"Brokkr nibu/hands: {action} "), r["undoLabel"])
            if after != S[key + ":sigv0"]:
                undo()
                check(f"{action}: one undo restores the scene to before the intent", sig() == S[key + ":sigv0"], None)
                redo()
                check(f"{action}: redo brings the intent's result back", sig() == after, None)
            else:
                info["note"] = "the intent changed nothing the signature reads (checked by label only)"
        else:
            check(f"{action}: changesScene is false, so no undoLabel", r["undoLabel"] == "", r["undoLabel"])

    def noscene_check():
        # a canary, then the valid intent, then one undo: the canary goes, so the intent pushed no step
        undo()
        check(f"{action}: it pushed no undo step (one undo reverts the canary before it)", sig() == S[key + ":sigc0"], None)

    out = []
    for p in prep:
        out += [once(lambda p=p: run_all(key + ":prep", [p])), until(drained(key + ":prep"))]
    out += [once(baseline), once(lambda: canary_queue("1")), until(drained(key + ":canary1")), once(canary_check),
            once(malformed_queue), until(drained(key + ":bad")), once(malformed_check)]
    if scene_changing:
        out += [once(valid_queue), until(drained(key + ":valid")), once(valid_check)]
    else:
        out += [once(lambda: S.__setitem__(key + ":sigc0", sig())), once(lambda: canary_queue("2")), until(drained(key + ":canary2")),
                once(valid_queue), until(drained(key + ":valid")), once(valid_check), once(noscene_check)]
    return out


def covered():
    missing = [a for a in R["table_actions"] if a not in {s[0] for s in SAMPLES}]
    extra = [s[0] for s in SAMPLES if s[0] not in R["table_actions"]]
    check("every action of actions.json has a live sample and no sample names an action the table lacks", not missing and not extra, [missing, extra])


def flaky_setup():
    """Hold one receipt write back: the intent must still have run exactly once, and its receipt arrive next drain."""
    S["flaky:objects"] = len([o for o in bpy.data.objects if o.name.startswith("FlakyCube")])
    original = adapter.publish_receipt
    state = {"raised": 0}
    S["flaky:id"] = None

    def flaky(*args, **kwargs):
        receipt_doc = args[2] if len(args) > 2 else kwargs.get("receipt")
        if receipt_doc and receipt_doc.get("commandId") == S["flaky:id"] and not state["raised"]:
            state["raised"] += 1
            raise OSError("injected receipt write failure")
        return original(*args, **kwargs)

    adapter.publish_receipt = flaky
    S["flaky:restore"] = lambda: setattr(adapter, "publish_receipt", original)
    S["flaky:state"] = state
    cid = queue(action="createObject", objectType="MESH", name="FlakyCube", location=[0, 0, 12])
    S["flaky:id"] = cid
    S["flaky:ids"] = [cid]


def flaky_check():
    S["flaky:restore"]()
    r = receipt(S["flaky:id"])
    flakies = [o.name for o in bpy.data.objects if o.name.startswith("FlakyCube")]
    check("claim-first: with one receipt write failing, the intent ran exactly once and its receipt was written by the next drain",
          S["flaky:state"]["raised"] == 1 and len(flakies) == 1 and r and r["status"] == "accepted"
          and f"blender/receipts/{S['flaky:id']}.denied" not in node()[0].database.snapshot().get(bt.COMMAND_RECEIPT_SCHEMA, {})
          and S["flaky:id"] not in str(pending()), {"raised": S["flaky:state"]["raised"], "objects": flakies, "receipt": r and r["status"]})
    check("the queue is empty and the add-on's drain reports no error", not pending() and adapter.last_auto_drain_error == "",
          [list(pending()), adapter.last_auto_drain_error])


steps = [once(covered)]
for action, prep, sample in SAMPLES:
    steps += per_action(action, prep, sample)
steps += [once(flaky_setup), until(lambda: receipt(S["flaky:id"]) is not None), once(flaky_check)]
i = 0


def write():
    R["ok"] = bool(R["checks"]) and all(c["ok"] for c in R["checks"]) and not R.get("errors")
    with open(OUT + ".result.json", "w") as f:
        json.dump(R, f, indent=1, default=str)


def tick():
    global i
    if i < len(steps):
        try:
            if steps[i]():
                i += 1
        except Exception:
            R.setdefault("errors", []).append({"step": i, "error": traceback.format_exc()})
            i = len(steps)
        write()
        return 0.5
    write()
    bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(tick, first_interval=3.0)
