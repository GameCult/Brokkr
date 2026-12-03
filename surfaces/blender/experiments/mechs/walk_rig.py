"""Rigs a built mech (walk_build.py): blender ... walk_rig.py <breaker|seraph>. Writes $MECH_OUT/<name>_rigged.blend
(the assembly, unchanged, in <name>.build and the derived rig in <name>.rig), <name>_model.json (mechrig.Model: the
rig as a runtime would read it) and <name>_rig.txt (the bone table).
What is said per chassis here is only what its build does not state: which hosts each hose runs between and how
wide its blend is, and a recoil slide for a weapon that is not a kit barrel.

  spec(body)     the rig's arguments for a biped() body: hoses, declared DOFs, the Model's points and directions.
  rig(name)      mechrig.build with that spec on the open scene; returns (armature, Model).
"""
import json, os, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bpy
from mathutils import Vector
import mechlib as M
import mechrig as R
import paint

OUT = Path(os.environ["MECH_OUT"])


def spec(body):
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
        for o in ft.children_recursive:                                # an articulated foot: each toe's last segment carries its pad's direction, its pin and its tip
            if o.get("kit_mechanism") == "toe_pitch" and not any(k.get("kit_mechanism") == "toe_pitch" for k in o.children):
                dirs[f"pad.{o.name}"] = (o, o.matrix_world.to_3x3().inverted() @ Vector((0, 0, -1)))
                points[f"pin.{o.name}"], points[f"tip.{o.name}"] = (o, (0, 0, 0)), (o, (0, 0, json.loads(o["kit_params"])["length"]))
        hoses.append((f"KneeHose{side}", th, sh, 0.3))             # over the knee pin's end: a short blend round the axis
    hoses.append(("WaistHose", pel, core, None))                    # up the back across the waist slew: blended over its whole length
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
    battery = [o for o in O if o.name.startswith("Battery")]          # a missile battery on the torso: where its salvo leaves, and which way
    if battery:
        pts = [core.matrix_world.inverted() @ (o.matrix_world @ Vector(c)) for o in battery for c in o.bound_box]
        lo, hi = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))), Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        points["battery"], dirs["battery.front"] = (core, (0.5 * (lo.x + hi.x), hi.y, 0.5 * (lo.z + hi.z))), (core, (0, 1, 0))
        points["battery.size"] = (core, (hi.x - lo.x, 0.0, hi.z - lo.z))
    scissors = [dict(name=r["name"], upper=O[r["upper"]], lower=O[r["lower"]], a=(O[r["a"][0]], r["a"][1]), b=(O[r["b"][0]], r["b"][1]), out=(O[r["out"][0]], r["out"][1]), arm=r["arm"])
                for r in json.loads(bpy.context.scene.get("mech_scissors", "[]"))]       # a load strut's torque links (mechlib.oleo_shin)
    return dict(hoses=hoses, declared=declared, points=points, dirs=dirs, scissors=scissors)


def rig(name):
    body = json.loads(bpy.context.scene["mech_body"])
    arm, model = R.build(M.KB, bpy.data.objects[body["pelvis"]], name, **spec(body))
    bpy.context.scene["mech_rig"] = arm.name
    mesh = next(o for o in arm.children if o.type == "MESH")
    ground = min((mesh.matrix_world @ v.co).z for v in mesh.data.vertices)
    swapped = paint.apply(name, ground=ground, objects=[mesh], pin=True)         # field paint, pinned to the rest pose: it rides the plates as they move
    print("PAINT", name, "ground", round(ground, 3), {k: v.name for k, v in swapped.items()}, "islands", int(max(d.value for d in mesh.data.attributes["paint_island"].data) > 0))
    return arm, model


def table(name, model):
    count, lines = R.census(model)
    src, mesh = model.data["source"], model.data["mesh"]
    return [f"{name}: {model.n} bones, one per degree of freedom, Root, and {len(model.data['driven'])} driven bones", "  ".join(f"{k} {v}" for k, v in sorted(count.items())), ""] + lines + \
           ["", f"rams driven: {len(model.data['rams'])} (two bones each)   hoses skinned: {len(model.data['hoses'])}",
            f"mesh: {mesh['parts']} parts joined, {mesh['vertices']} vertices, {mesh['materials']} materials",
            f"source left as built: {src['objects']} objects, {src['modifiers']} modifiers, {src['kit_parts']} kit parts, {src['connections']} kit connections"]


if __name__ == "__main__":
    name = sys.argv[sys.argv.index("--") + 1]
    t0 = time.time()
    M.setup()
    bpy.ops.wm.open_mainfile(filepath=str(OUT / f"{name}_built.blend"))
    arm, model = rig(name)
    text = table(name, model)
    (OUT / f"{name}_rig.txt").write_text("\n".join(text), encoding="utf-8")
    print("\n".join(text))
    model.save(OUT / f"{name}_model.json")
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / f"{name}_rigged.blend"))
    print("RIGGED", name, round(time.time() - t0, 1), "s")
    for r in model.data["rams"]:
        print("RAM", r["name"], "spans", r["spans"], "stroke", [round(v, 3) for v in r["stroke"]], "barrel", [round(v, 3) for v in r["barrel"]], "ball ends" if r["ball_ends"] else "pin ends", "limits drawn to", round(r["limits_drawn_to"], 2))
    for st in model.data["struts"]:
        print("STRUT", st["name"], "side", st["side"], "travel", round(st["travel"], 3), "m,", st["hertz"], "Hz, damping ratio", st["damping_ratio"], "(the kit joint record's)")
    for h in model.data["hoses"]:
        print("HOSE", h["name"], "crosses", h["joints"], "bones", h["bones"], "length", round(h["rest_len"], 3), "blend", h["blend"])
