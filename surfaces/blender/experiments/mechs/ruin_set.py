"""A small ruined set for the fight scene, from boxes and frame parts: blender ... ruin_set.py. Writes
$MECH_OUT/ruin_set.blend with everything in the collection `ruin`. Broken wall slabs and rubble are boxes; the
fallen structure is mechlib's sections (Geo.truss, Geo.beam) and mech-kit girders (kit part link). All of it
stands clear of the two lanes the mechs walk (x = -4.5 and x = +4.5, a mech's width either side)."""
import math, os, random, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bpy
import mechlib as M
from mathutils import Matrix, Vector, Euler

M.setup()
rnd = random.Random(11)
M.material("concrete", (0.36, 0.35, 0.33), 0.0, 0.85)
M.material("concrete_dark", (0.2, 0.2, 0.2), 0.0, 0.9)
M.material("rust", (0.25, 0.11, 0.06), 0.6, 0.7)
T, R = Matrix.Translation, lambda x, y, z: Euler((math.radians(x), math.radians(y), math.radians(z))).to_matrix().to_4x4()


def wall(name, at, length, height, yaw, thick=0.6, broken=3):
    """A wall as a row of slabs of falling height: a broken edge."""
    g = M.Geo()
    n = max(2, int(length / 2.2))
    for k in range(n):
        h = height * (1.0 - 0.75 * (k / (n - 1)) ** 1.3) * rnd.uniform(0.85, 1.0) if broken else height
        w = length / n
        g.box(T(at) @ R(0, 0, yaw) @ T(((k + 0.5) * w - 0.5 * length, 0, 0.5 * h)), (w * 0.98, thick, h))
    return g.to_object(name, "concrete")


def rubble(name, at, count, spread, size=(0.5, 1.6)):
    g = M.Geo()
    for _ in range(count):
        s = rnd.uniform(*size)
        p = Vector(at) + Vector((rnd.uniform(-spread, spread), rnd.uniform(-spread, spread), 0.25 * s))
        g.box(T(p) @ R(rnd.uniform(-25, 25), rnd.uniform(-25, 25), rnd.uniform(0, 180)), (s, s * rnd.uniform(0.5, 1.2), s * rnd.uniform(0.3, 0.7)))
    return g.to_object(name, "concrete_dark")


# far side (behind the mechs, x > 9): the long broken wall of a hall, its frame fallen against it
wall("Ruin.hall", (13.0, 2.0, 0), 30.0, 9.0, 90)
wall("Ruin.hall2", (17.0, -14.0, 0), 12.0, 6.0, 0)
wall("Ruin.gable", (15.0, 19.0, 0), 9.0, 11.0, 12)
g = M.Geo()
g.truss((11.5, -9.0, 0.3), (12.4, 6.0, 8.6), (1, 0, 0.2), 1.4, 9, 0.16, 0.07)       # a roof truss fallen against the wall
g.truss((11.0, 9.0, 0.5), (11.0, 22.0, 0.8), (0, 0, 1), 1.6, 8, 0.16, 0.07)        # another flat on the ground
for y in (-6.0, 1.5, 9.0):
    g.beam((12.3, y, 0.0), (12.3, y + 0.3, 9.5 if y < 5 else 6.0), "I", 0.5, 0.7, 0.06, (1, 0, 0))   # columns still standing
g.beam((12.3, -6.0, 9.5), (12.3, 1.8, 9.5), "I", 0.4, 0.7, 0.05, (0, 0, 1))
g.to_object("Ruin.frame", "rust")
# between the lanes and in the foreground: low rubble and girders, under knee height
for k, (x, y, yaw, tilt) in enumerate(((0.0, -3.0, 25, 4), (-0.5, 8.0, 100, 7), (0.8, -11.0, 60, 2), (-10.5, 4.0, 15, 10), (-11.0, -9.0, 80, 5))):
    link = M.place("link", f"Ruin.girder{k}", mat="rust", length=4.2, width=0.5, depth=0.6, pin_r=0.08)
    link.matrix_world = T((x, y, 0.35)) @ R(90 + tilt, 0, yaw)
rubble("Ruin.rubble0", (0.0, 2.0, 0), 16, 2.2, (0.4, 1.3))
rubble("Ruin.rubble1", (13.0, -3.0, 0), 22, 3.0, (0.6, 2.0))
rubble("Ruin.rubble2", (-11.0, -2.0, 0), 14, 2.5, (0.4, 1.4))
rubble("Ruin.rubble3", (0.5, -9.0, 0), 10, 1.8, (0.4, 1.1))
wall("Ruin.stub0", (-11.5, 12.0, 0), 7.0, 2.6, 80, 0.5)
wall("Ruin.stub1", (-12.0, -15.0, 0), 6.0, 3.4, 100, 0.5)
M.update()
coll = bpy.data.collections.new("ruin")
bpy.context.scene.collection.children.link(coll)
for o in list(bpy.context.scene.objects):
    for c in list(o.users_collection):
        c.objects.unlink(o)
    coll.objects.link(o)
out = Path(os.environ["MECH_OUT"]) / "ruin_set.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(out))
print("RUIN SET", out, len(coll.objects), "objects")
