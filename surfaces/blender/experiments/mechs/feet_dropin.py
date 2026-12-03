"""Checks that a feet library foot seats where the kit's talon does: on a shin's clevis by `tongue`, as mechlib.leg
and humanoid seat a foot, and under a cross ankle's clevis by `tongue_roll`, as mechlib.ankle_cross does; that the
instep and heel sockets recessed_rams and the foot dress read are there; and that the kit reports its joints and
refuses a roll outside a toe's limits. Prints DROPIN lines and exits 1 on a miss."""
import json, math, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
from mathutils import Matrix, Vector
import bpy

M.setup()
M.cache_kits()
import feet

bad = 0
w, l, d, pin = 1.5, 2.2, 0.62, 0.12
shin = M.place("link", "Shin", length=2.4, width=0.8, depth=0.8, pin_r=pin)
shin.matrix_world = Matrix.Translation((0, 0, 4)) @ Matrix.Rotation(math.pi, 4, "Y") @ Matrix.Translation((0, 0, -2.4))
M.update()
talon = M.attach(M.place("talon", "Talon", width=w, length=l, drop=d, pin_r=pin), "tongue", shin, "clevis", 0.0)
M.level_foot(talon)
pin_at = talon.matrix_world.translation.copy()
talon_sockets = set(M.local_sockets(talon))
bpy.ops.brokkr_kitbash.detach(object_name=talon.name)
bpy.data.objects.remove(talon, do_unlink=True)
foot = feet.seraph_caps("Foot", shin, "clevis", width=w, length=l, drop=d, pin_r=pin)
foot.level(0.0)
foot.done()
M.update()
miss = (foot.core.matrix_world.translation - pin_at).length
down = foot.core.matrix_world.to_3x3() @ Vector((0, 0, 1))
print("DROPIN tongue on the shin's clevis: ankle pin", round(miss, 6), "m from the talon's; sole normal", tuple(round(v, 3) for v in down))
bad += miss > 1e-5 or down.z > -0.999
lacking = talon_sockets - set(M.local_sockets(foot.core))
print("DROPIN the talon's sockets the foot_core lacks:", sorted(lacking) or "none")
bad += bool(lacking)
report = foot.report()
rows = report["joints"]["joints"]
print("DROPIN kit joints report:", report["joints"]["schema"], len(rows), "rows;", sorted({r["mechanism"] for r in rows}))
bad += len(rows) != len(foot.joints)
seg = foot.joints["toe0.pitch1"]
before = float(seg["obj"]["kit_roll"])
try:
    bpy.ops.brokkr_kitbash.roll(object_name=seg["obj"].name, roll=seg["hi"] + 20.0)
    refused = False
except RuntimeError as error:
    refused = True
    print("DROPIN a roll 20 past the limit is refused:", str(error).strip().splitlines()[-1][:160])
print("DROPIN roll after the refused write:", float(seg["obj"]["kit_roll"]), "was", before)
bad += (not refused) or abs(float(seg["obj"]["kit_roll"]) - before) > 1e-6
wrote = foot.set("toe0.pitch1", 30.0)
print("DROPIN brokkr_kitbash.roll inside the limits wrote", round(wrote, 3), "from rest; ram record on the centre toe:", "feet_ram" in foot.toes[2]["segs"][0])
bad += abs(wrote - 30.0) > 1e-6
# under a cross ankle, as Seraph stands
cross = M.attach(M.place("cross", "Cross", drop=0.3, width=0.6, pin_r=pin), "tongue", M.place("link", "Shin2", length=2.4, width=0.8, depth=0.8, pin_r=pin), "clevis", 0.0)
second = feet.kestrel_talons("Foot2", None, width=1.0, length=1.9, drop=0.46, pin_r=pin)
M.attach(second.core, "tongue_roll", cross, "clevis")
second.done()
M.update()
gap = (second.core.matrix_world.translation - M.sockets(cross)["clevis"].translation).length
print("DROPIN tongue_roll under a cross's clevis: pin", round(gap, 6), "m off; toes followed:", all(t["segs"][0].parent is not None for t in second.toes))
bad += gap > 1e-5
print("DROPIN", "FAILED" if bad else "OK")
sys.exit(1 if bad else 0)
