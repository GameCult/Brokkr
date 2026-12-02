"""Rigs a built mech (walk_build.py): blender ... walk_rig.py <breaker|seraph>. Writes $MECH_OUT/<name>_rigged.blend,
<name>_model.json (mechrig.Model: the rig as a runtime would read it) and <name>_rig.txt (the bone table).
What is said per chassis here is only what its build does not state: which hosts each hose runs between, and a
recoil slide for a weapon that is not a kit barrel."""
import json, os, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bpy
from mathutils import Vector
import mechlib as M
import mechrig as R

name = sys.argv[sys.argv.index("--") + 1]
OUT = Path(os.environ["MECH_OUT"])
t0 = time.time()
M.setup()
bpy.ops.wm.open_mainfile(filepath=str(OUT / f"{name}_built.blend"))
body = json.loads(bpy.context.scene["mech_body"])
O = bpy.data.objects
pel, core = O[body["pelvis"]], O[body["core"]]
hoses, declared, points, dirs = [], [], {}, {}
points["pelvis"], dirs["pelvis.front"], dirs["pelvis.up"], dirs["pelvis.side"] = (pel, (0, 0, 0)), (pel, (0, 1, 0)), (pel, (0, 0, 1)), (pel, (1, 0, 0))
points["torso"], dirs["torso.front"] = (core, (0, 0, 0)), (core, (0, 1, 0))
for side, leg in body["legs"].items():
    th, sh, ft = O[leg["links"][0]], O[leg["links"][1]], O[leg["foot"]]
    drop = json.loads(ft["kit_params"])["drop"]
    points[f"sole{side}"], dirs[f"sole{side}.down"], dirs[f"sole{side}.front"] = (ft, (0, 0, drop)), (ft, (0, 0, 1)), (ft, (0, 1, 0))
    inv, ys = ft.matrix_world.inverted(), []
    for o in [ft] + list(ft.children_recursive):
        if o.type == "MESH":
            ys += [(inv @ (o.matrix_world @ Vector(c))).y for c in o.bound_box]
    points[f"toe{side}"], points[f"heel{side}"] = (ft, (0, max(ys), drop)), (ft, (0, min(ys), drop))
    points[f"hip{side}"] = (th, (0, 0, 0))
    points[f"knee{side}"] = (sh, (0, 0, 0))
    points[f"ankle{side}"] = (ft, (0, 0, 0)) if not leg.get("cross") else (O[leg["cross"]], (0, 0, 0))
    hoses.append((f"KneeHose{side}", th, sh))
hoses.append(("WaistHose", pel, core))
for side, arm in body["arms"].items():
    fore = O[arm["fore"]]
    weapon = O.get(arm["cannon"] or "") or O.get(f"Weapon{side}.gunmetal")
    inv = fore.matrix_world.inverted()
    corners = [inv @ (weapon.matrix_world @ Vector(c)) for c in weapon.bound_box]
    zmax = max(c.z for c in corners)
    cx, cy = sum(c.x for c in corners) / 8, sum(c.y for c in corners) / 8
    if "kit_part" not in weapon:
        cx, cy = 0.0, 0.0            # a raw-geometry weapon's box is not centred on its bore; the forearm's axis is
        if side == "R":              # Seraph's cannon: the turned barrel recoils in its vambrace
            declared.append(dict(name=f"Cannon{side}", object=weapon, kind="slide", mechanism="recoil slide", side=side,
                                 origin=fore.matrix_world @ Vector((0, 0, 0)), axis=(fore.matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized(), lo=-0.45, hi=0.0))
    points[f"muzzle{side}"], dirs[f"aim{side}"] = (weapon, weapon.matrix_world.inverted() @ (fore.matrix_world @ Vector((cx, cy, zmax)))), (fore, (0, 0, 1))
    points[f"shoulder{side}"] = (O[arm["upper"]], (0, 0, 0))
    points[f"elbow{side}"] = (fore, (0, 0, 0))
arm, model = R.build(M.KB, pel, name, hoses=hoses, declared=declared, points=points, dirs=dirs)
count, lines = R.census(model)
text = [f"{name}: {model.n} bones, one per degree of freedom, and Root", "  ".join(f"{k} {v}" for k, v in sorted(count.items())), ""] + lines + \
       ["", f"rams driven: {len(model.data['rams'])}   hoses driven: {len(model.data['hoses'])}   meshes frozen: {model.data['frozen']}"]
(OUT / f"{name}_rig.txt").write_text("\n".join(text), encoding="utf-8")
print("\n".join(text))
for k in ("soleL", "soleR", "muzzleL", "muzzleR", "hipL", "kneeL", "ankleL"):
    print(k, [round(v, 2) for v in model.points[k][1]], model.points[k][0])
for k in ("soleL.down", "soleL.front", "aimL", "aimR", "torso.front"):
    print(k, [round(v, 2) for v in model.dirs[k][1]])
model.save(OUT / f"{name}_model.json")
bpy.context.scene["mech_rig"] = arm.name
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / f"{name}_rigged.blend"))
print("RIGGED", name, round(time.time() - t0, 1), "s")
for r in model.data["rams"]:
    print("RAM", r["name"], "spans", r["spans"], "stroke", [round(v, 3) for v in r["stroke"]], "barrel", [round(v, 3) for v in r["barrel"]], "ball ends" if r["ball_ends"] else "pin ends", "limits drawn to", round(r["limits_drawn_to"], 2))
