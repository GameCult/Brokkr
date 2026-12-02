"""The duel: Breaker and Seraph on the ruined set (ruin_set.py), one clip (clips/duel.json): blender ... fight_scene.py [solve|still].
Both are solved from the same goal clip by retarget.duel_goals (advance, torso tracking, aim, recoil, hits and the
stagger) with the load-path struts (retarget.comply); the effects are plain keyed objects placed from the solved
poses: muzzle flashes, shells, a missile salvo with smoke trails from Seraph's battery, the emitter's beam, sparks.
The camera is fixed and its lens is fitted so both mechs stay in the frame for the whole clip.
Writes fight_scene.mp4 and fight_scene_report.json to $MECH_OUT."""
import json, math, os, random, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bpy
import numpy as np
from mathutils import Matrix, Vector
from bpy_extras.object_utils import world_to_camera_view
import mechstage as S
import retarget as T

args = sys.argv[sys.argv.index("--") + 1:]
mode = args[0] if args else "render"
OUT, FPS = S.OUT, T.FPS
t0 = time.time()
rnd = random.Random(5)
scene = S.new_scene()
c = T.clip("duel")
actors = {who: S.Actor(who) for who in c["actors"]}
gaits = {who: T._merge(T.clip(a["gait"]), a.get("change", {})) for who, a in c["actors"].items()}
fits = {who: T.fit(actors[who].model, gaits[who]) for who in actors}
goals = T.duel_goals(c, fits, {who: a.model for who, a in actors.items()})
report = dict(clip="duel", fps=FPS, actors={})
for who, a in actors.items():
    g = T.comply(a.model, fits[who], goals[who], gaits[who], FPS, hits=goals[who]["hits"])
    a.poses, rep = T.solve(a.model, fits[who], g)
    rams, hoses = T.mechanisms(a.model, a.poses)
    lines = T.report_lines(rep, rams, hoses)
    print(f"SOLVED {who}: {g['n']} frames, {time.time() - t0:.1f} s")
    print("\n".join(lines))
    report["actors"][who] = dict(attained=rep, lines=lines, rams=rams, hoses=hoses, steps=g["steps"], strut={sd: [float(x) for x in g["strut"][sd]] for sd in "LR"}, sink=[float(x) for x in g["sink"]])
N = goals["seraph"]["n"]
report["frames"] = N
if mode == "solve":
    (OUT / "fight_scene_report.json").write_text(json.dumps(report, default=float), encoding="utf-8")
    sys.exit(0)
for a in actors.values():
    a.key()
scene.frame_start, scene.frame_end = 1, N
cam = S.stage(scene, 0.0, extent=90.0, ground=(0.3, 0.29, 0.27))
with bpy.data.libraries.load(str(OUT / "ruin_set.blend"), link=False) as (src, dst):
    dst.collections = ["ruin"]
scene.collection.children.link(dst.collections[0])
H = {who: fits[who]["hip"] for who in actors}
fr = lambda t: int(round(t * FPS)) + 1


# --- where things are, from the solved poses ----------------------------------------------------------------------
def point(who, key, frame):
    return actors[who].model.point(actors[who].world(frame), key)


def chest(who, frame, toward=None):
    p = point(who, "torso", frame) + Vector((0, 0, 0.3 * H[who]))
    return p + ((Vector(toward) - p).normalized() * 0.28 * H[who] if toward is not None else Vector())


def aligned(a, b):
    """A matrix at a whose +z runs to b, its z scaled to the distance."""
    d = Vector(b) - Vector(a)
    m = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    m.translation = a
    return m, d.length


def show(o, frame, world, scale):
    o.matrix_world = world @ Matrix.Diagonal((*scale, 1.0))
    o.keyframe_insert("location", frame=frame)
    o.keyframe_insert("rotation_quaternion", frame=frame)
    o.keyframe_insert("scale", frame=frame)


def hide(o, frame):
    o.scale = (0, 0, 0)
    o.keyframe_insert("scale", frame=frame)


def prop(name, size, material):
    o = S.box(name, size, material)
    o.rotation_mode = "QUATERNION"
    hide(o, 1)
    return o


M_SHELL, M_SPARK = S.mat("fx_shell", (1.0, 0.6, 0.2), emission=40.0), S.mat("fx_spark", (1.0, 0.85, 0.4), emission=60.0)
M_BEAM, M_SMOKE = S.mat("fx_beam", (0.45, 0.8, 1.0), emission=45.0), S.mat("fx_smoke", (0.5, 0.49, 0.47), emission=0.08, rough=1.0)
M_MISSILE, M_BURN = S.mat("fx_missile", (0.15, 0.15, 0.16)), S.mat("fx_burn", (1.0, 0.7, 0.3), emission=50.0)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0)
PUFF = bpy.context.active_object.data
bpy.data.objects.remove(bpy.context.active_object, do_unlink=True)
PUFF.materials.append(M_SMOKE)
for poly in PUFF.polygons:
    poly.use_smooth = True


def lamp(name, at, frames, energy, color=(1.0, 0.75, 0.4)):
    o = bpy.data.objects.new(name, bpy.data.lights.new(name, "POINT"))
    o.data.color, o.data.shadow_soft_size, o.location = color, 0.5, at
    scene.collection.objects.link(o)
    for f_, e in [(frames[0] - 1, 0.0)] + list(frames[1]) + [(frames[2], 0.0)]:
        o.data.energy = e * energy
        o.data.keyframe_insert("energy", frame=f_)
    return o


def sparks(name, at, normal, frame, strength, size):
    """Shards thrown off a hit: each flies a ballistic arc for half a second and burns out; a lamp flashes."""
    n = Vector(normal).normalized()
    count = int(8 + 10 * strength)
    for k in range(count):
        o = prop(f"{name}.{k}", (0.05 * size, 0.05 * size, 0.42 * size), M_SPARK)
        side = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-0.3, 1.2)))
        v = (n * rnd.uniform(0.6, 1.6) + side * 0.9).normalized() * rnd.uniform(5, 13) * (0.6 + 0.6 * strength)
        life = rnd.randint(8, 14)
        hide(o, frame - 1)
        for j in range(life):
            tt = j / FPS
            p = Vector(at) + v * tt + Vector((0, 0, -4.9 * tt * tt))
            vel = v + Vector((0, 0, -9.8 * tt))
            show(o, frame + j, aligned(p, p + vel)[0], (1.0, 1.0, max(0.25, 1.0 - j / life)))
        hide(o, frame + life)
    lamp(name + ".flash", Vector(at) + n * 0.5, (frame, [(frame, 1.0), (frame + 1, 0.6), (frame + 3, 0.15)], frame + 5), 6e4 * strength)
    blast = prop(name + ".burst", (1, 1, 1), M_SPARK)                                # the hit itself: a bright knot for three frames
    hide(blast, frame - 1)
    for j, sc in enumerate((0.3, 0.5, 0.25)):
        show(blast, frame + j, Matrix.Translation(at) @ Matrix.Rotation(1.1 * j + 0.6, 4, "Z") @ Matrix.Rotation(0.8, 4, "X") @ Matrix.Rotation(0.6, 4, "Y"), (sc * size * (0.5 + 0.5 * strength),) * 3)
    hide(blast, frame + 3)


# --- the clip's fire ------------------------------------------------------------------------------------------------
events = []
for who, a in actors.items():
    S.flashes(a, goals[who]["flashes"], H[who])
for si, shot in enumerate(c["shots"]):
    by, target = shot["by"], c["actors"][shot["by"]]["target"]
    f0 = fr(shot["at"])
    hits = [h for h in c["hits"] if h.get("shot") == si]
    if shot["weapon"] == "battery":
        # a salvo: one missile per hit, two frames apart, each on its own arc with a trail of smoke behind it
        W = actors[by].world(f0)
        m = actors[by].model
        front = m.dir(W, "battery.front")
        ctr = m.point(W, "battery")
        lamp(f"Salvo{si}.flash", ctr + front * 0.6, (f0, [(f0, 1.0), (f0 + 2 * len(hits), 0.8), (f0 + 2 * len(hits) + 3, 0.2)], f0 + 2 * len(hits) + 6), 4e4)
        for k, h in enumerate(hits):
            fa, fb = f0 + 2 * k, fr(h["at"])
            cell = Vector(((k % 3 - 1) * 0.45, 0, (k // 3 - 0.5) * 0.5))
            start = ctr + Matrix.Rotation(math.atan2(-front.x, front.y), 3, "Z") @ cell
            end = chest(target, fb, start) + Vector((rnd.uniform(-0.6, 0.6), 0, rnd.uniform(-1.0, 0.8)))
            D = (end - start).length
            p1 = start + front * 0.3 * D + Vector((rnd.uniform(-0.1, 0.1) * D, 0, (0.1 + 0.05 * k) * D))
            p2 = end + (start - end).normalized() * 0.25 * D + Vector((rnd.uniform(-0.08, 0.08) * D, 0, (0.22 + 0.03 * k) * D))
            bez = lambda r: start * (1 - r) ** 3 + p1 * 3 * r * (1 - r) ** 2 + p2 * 3 * r * r * (1 - r) + end * r ** 3
            body, burn = prop(f"Missile{si}.{k}", (0.24, 0.24, 1.3), M_MISSILE), prop(f"Missile{si}.{k}.burn", (0.3, 0.3, 0.7), M_BURN)
            hide(body, fa - 1), hide(burn, fa - 1)
            for j in range(fa, fb + 1):
                r = (j - fa) / max(1, fb - fa)
                p, q = bez(r), bez(min(1.0, r + 0.03))
                mw = aligned(p, q if (q - p).length > 1e-6 else p + front)[0]
                show(body, j, mw, (1, 1, 1))
                show(burn, j, mw @ Matrix.Translation((0, 0, -1.0)), (1, 1, 1))
                puff = bpy.data.objects.new(f"Smoke{si}.{k}.{j}", PUFF)
                scene.collection.objects.link(puff)
                puff.location = p - (q - p).normalized() * 0.8 + Vector((rnd.uniform(-0.12, 0.12), rnd.uniform(-0.12, 0.12), rnd.uniform(-0.12, 0.12)))
                for fj, sc in ((j, 0.0), (j + 1, 0.34), (j + 18, 0.85), (j + 30 + rnd.randint(0, 14), 0.0)):
                    puff.scale = (sc,) * 3
                    puff.keyframe_insert("scale", frame=fj)
            hide(body, fb + 1), hide(burn, fb + 1)
            sparks(f"Hit{si}.{k}", end, start - end, fb, h["strength"], 1.0)
            events.append((fb, "missile hit", target))
    elif shot.get("beam"):
        # the emitter: a beam from its muzzle to the other's chest for as long as it burns, the far end throwing sparks
        f1 = f0 + int(round(shot["beam"] * FPS))
        beam, core = prop(f"Beam{si}", (0.34, 0.34, 1.0), M_BEAM), prop(f"Beam{si}.core", (0.12, 0.12, 1.0), M_SPARK)
        hide(beam, f0 - 1), hide(core, f0 - 1)
        for j in range(f0, f1 + 1):
            a_ = point(by, f"muzzle{shot['weapon']}", j)
            b_ = chest(target, j, a_)
            mw, length = aligned(a_, b_)
            flick = 1.0 + 0.35 * math.sin(2.4 * j)
            for o, w in ((beam, flick), (core, 1.0)):
                show(o, j, mw @ Matrix.Translation((0, 0, 0.5 * length)), (w, w, length))
            if (j - f0) % 3 == 0:
                sparks(f"Burn{si}.{j}", b_, a_ - b_, j, 0.25, 0.7)
        hide(beam, f1 + 1), hide(core, f1 + 1)
        lamp(f"Beam{si}.glow", chest(target, f0, point(by, f"muzzle{shot['weapon']}", f0)), (f0, [(f0, 1.0), (f1, 1.0)], f1 + 2), 3e4, (0.5, 0.8, 1.0))
        events.append((f0, "beam", target))
    else:
        # a shell: a streak from the muzzle at the shot to the other's chest at the hit, then sparks
        for h in hits:
            fb = max(f0 + 1, fr(h["at"]))
            a_ = point(by, f"muzzle{shot['weapon']}", f0)
            b_ = chest(target, fb, a_)
            shell = prop(f"Shell{si}", (0.16, 0.16, 3.2), M_SHELL)
            hide(shell, f0 - 1)
            for j in range(f0, fb + 1):
                r = (j - f0) / (fb - f0)
                show(shell, j, aligned(a_.lerp(b_, r), b_ + (b_ - a_))[0], (1, 1, 1))
            hide(shell, fb + 1)
            sparks(f"Hit{si}", b_, a_ - b_, fb, h["strength"], 1.2)
            events.append((fb, "shell hit", target))

# --- the camera: fixed; its lens fitted so every frame holds both mechs, head to sole ---------------------------------
eye, target = Vector((-47.0, -3.0, 8.5)), Vector((0.0, 0.0, 4.8))
S.look(cam, eye, target)
cam.data.lens = 30.0
bpy.context.view_layer.update()
worst = 0.0
for i in range(1, N + 1, 4):
    for who in actors:
        pel = point(who, "pelvis", i)
        for p in (pel + Vector((0, 0, 0.95 * H[who])), Vector((pel.x, pel.y, 0.0)), pel + Vector((0, 0.45 * H[who], 0)), pel - Vector((0, 0.45 * H[who], 0))):
            v = world_to_camera_view(scene, cam, p)
            worst = max(worst, abs(v.x - 0.5), abs(v.y - 0.5) * 1.0)
cam.data.lens = 30.0 * 0.43 / worst
bpy.context.view_layer.update()
margin = 1.0
for i in range(1, N + 1, 2):
    for who in actors:
        pel = point(who, "pelvis", i)
        for p in (pel + Vector((0, 0, 0.95 * H[who])), Vector((pel.x, pel.y, 0.0))):
            v = world_to_camera_view(scene, cam, p)
            margin = min(margin, v.x, 1 - v.x, v.y, 1 - v.y)
print(f"CAMERA fixed at {tuple(round(v, 1) for v in eye)}, lens {cam.data.lens:.1f} mm: both mechs keep {margin:.3f} of the frame clear at their nearest to an edge")
report["camera"] = dict(eye=list(eye), target=list(target), lens=cam.data.lens, least_margin=margin)
report["events"] = sorted(events)
(OUT / "fight_scene_report.json").write_text(json.dumps(report, default=float), encoding="utf-8")
frames_dir = OUT / "fight_scene"
frames = range(1, N + 1) if mode != "still" else [1, fr(4.0), fr(7.35), fr(7.5), fr(8.75), fr(9.1), fr(9.9), fr(10.45), fr(11.3)]
t1 = time.time()
S.render(scene, list(actors.values()), frames, frames_dir, prefix="f" if mode != "still" else "still")
print(f"RENDERED {len(frames)} frames in {time.time() - t1:.0f} s")
if mode != "still":
    S.encode(frames_dir, OUT / "fight_scene.mp4", FPS)
    print("MP4", OUT / "fight_scene.mp4", round(time.time() - t0), "s")
