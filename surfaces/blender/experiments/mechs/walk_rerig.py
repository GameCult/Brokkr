"""Rebuild and re-rig: blender ... walk_rerig.py <breaker|seraph>. Opens the rigged file, checks that the assembly in
it is still a kit assembly (modifiers, kit properties and kit parents as built), changes it through the kit (the
waist ring made taller, the right forearm rolled), rigs it again and prints what moved in the Model. Writes
$MECH_OUT/<name>_rerig.txt; saves nothing over the rigged file."""
import json, os, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bpy
from mathutils import Vector
import mechlib as M
import mechrig as R
import retarget as T
import walk_rig

name = sys.argv[sys.argv.index("--") + 1]
OUT = walk_rig.OUT
M.setup()
bpy.ops.wm.open_mainfile(filepath=str(OUT / f"{name}_rigged.blend"))
O = bpy.data.objects
body = json.loads(bpy.context.scene["mech_body"])
old = R.Model.load(OUT / f"{name}_model.json")
built = bpy.data.collections[name + ".build"]
src = old.data["source"]
now = dict(objects=len(built.objects), modifiers=sum(len(o.modifiers) for o in built.objects), kit_parts=sum(1 for o in built.objects if "kit_part" in o), connections=sum(1 for o in built.objects if "kit_socket" in o))
lines = [f"{name}: the assembly in the rigged file: {now}", f"  as it was when rigged: {src}", f"  unchanged: {now == src}; bone-parented source objects: {sum(1 for o in built.objects if o.parent_type == 'BONE')}"]
waist, fore = O[body["waist"]], O[body["arms"]["R"]["fore"]]
h0 = json.loads(waist["kit_params"])["height"]
M.set_params(waist, height=h0 + 0.25)                          # a kit parameter: everything above the waist rides up
M.reroll(fore, float(fore["kit_roll"]) - 25.0)                 # a kit connection: the right elbow bent further
arm, new = walk_rig.rig(name)
f0, f1 = T.fit(old, T.clip("walk")), T.fit(new, T.clip("walk"))
lines += [f"  changed through the kit: Waist height {h0:.2f} -> {h0 + 0.25:.2f}; {fore.name} rolled -25 deg; rigged again",
          f"  bones {old.n} -> {new.n}; driven bones {len(old.data['driven'])} -> {len(new.data['driven'])}; hoses {len(old.data['hoses'])} -> {len(new.data['hoses'])}; mesh vertices {old.data['mesh']['vertices']} -> {new.data['mesh']['vertices']}",
          f"  torso point z {old.points['torso'][1].z:.3f} -> {new.points['torso'][1].z:.3f}; right muzzle {tuple(round(v, 2) for v in old.points['muzzleR'][1])} -> {tuple(round(v, 2) for v in new.points['muzzleR'][1])}",
          f"  right elbow limits {[round(v, 3) for v in (old.lo[old.index[fore.name]], old.hi[old.index[fore.name]])]} -> {[round(v, 3) for v in (new.lo[new.index[fore.name]], new.hi[new.index[fore.name]])]} rad (the straight stop is found from the pose)",
          f"  the walk still fits: hip {f0['hip']:.3f} -> {f1['hip']:.3f}, step {f0['step']:.3f} -> {f1['step']:.3f}"]
print("\n".join(lines))
(OUT / f"{name}_rerig.txt").write_text("\n".join(lines), encoding="utf-8")
