"""The lineup: one mech, as built and posed by its own script, shown on the shared stage and exported for a game.

A mech's script builds it, stands it in its display pose, and, where MECH_LINEUP is set, calls run() in place of its
own paint and views. Every mech goes through the same camera, figure, light and export, so the cards compare at
true scale. Needs mechlib, paint and (for a kit rig) mechrig beside it.

  RIG                the camera every card uses: a 35 mm lens on a 36 mm tall frame, the eye 1.7 m over the ground and
                     level (the frame is shifted up, not tilted, so verticals stand), 3/4 front from the mech's LEFT
                     (compass azimuth -35 degrees: 0 is in front of the nose, negative toward the mech's left, -x), at
                     the distance where a 10 m mech fills 85% of the frame's height (DISTANCE, 11.44 m from the middle
                     of the mech's bounds). The ground under that middle sits at GROUND_AT of the frame's height.
  soles(groups)      {name: lowest world z of the group's evaluated meshes}: the sole check (1 cm).
  settle(write, read, start)   the joint value at which a sole meets the ground, by a secant search over the pose.
  figure(at)         the 1.8 m grey capsule-and-head mannequin.
  run(name, mass_class, soles, left_foot, paint_args, roots)
                     paints (MechGlass smoked on panes, lens on optics), stages (mechlib.stage_field), renders
                     <LINEUP_OUT>/<mech>/card_raw.png (Cycles 128, 1600x2000) and the turntable's frames, encodes
                     turn.mp4 (6 s, 24 fps), exports <mech>.glb and writes stats.json. lineup_card.py (plain Python)
                     lays the caption on card_raw.png as card.png. The turntable keeps the lens and the eye and
                     stands off at fit_distance(), where the mech is whole from every side; fit_card renders a
                     second card from there for a mech the shared rig cuts off (card_fit.png, not to scale).
  export             rigged where the mech has kit joints under `roots` (mechrig.build: an armature, a bone per kit
                     DOF, one skinned mesh), else static: one node per part, named after it. Materials are flattened
                     to base colour, metallic and roughness FACTORS read from each material's MechPaint, MechGlass or
                     Principled inputs: the procedural paint has no UVs, so nothing is baked to textures here.

Env: LINEUP_OUT (the lineup's root), LINEUP_WORK (scratch for frames), LINEUP_QUICK (small, few samples, 8 frames),
LINEUP_SKIP (comma list of card,turn,glb), LINEUP_TURN_SAMPLES (32), LINEUP_TURN_SIZE (800x1000).
"""
import json
import math
import os
import subprocess
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

import mechlib as M

RIG = {"lens": 35.0, "sensor": 36.0, "eye": 1.7, "azimuth": -35.0, "fill": 0.85, "reference": 10.0, "size": (1600, 2000), "samples": 128, "ground_at": 0.10}
DISTANCE = RIG["reference"] * RIG["lens"] / (RIG["fill"] * RIG["sensor"])
FIGURE = 1.8
QUICK = bool(os.environ.get("LINEUP_QUICK"))
SKIP = [s for s in os.environ.get("LINEUP_SKIP", "").split(",") if s] + ["glb"]          # no glb exports (operator, 2026-12-03): secondary animation is designed first


def parts():
    """The mech: every visible mesh, curve and text that is no part of the stage."""
    return [o for o in bpy.context.scene.objects if o.type in {"MESH", "CURVE", "FONT"} and not o.get("stage") and not o.hide_render and not o.hide_get()]


def _eval(objects):
    deps = bpy.context.evaluated_depsgraph_get()
    for o in objects:
        e = o.evaluated_get(deps)
        try:
            me = e.to_mesh()
        except RuntimeError:
            continue
        if me is not None and len(me.vertices):
            yield o, e, me
        e.to_mesh_clear()


def named(prefix):
    """The mech's parts whose names start with `prefix` (a foot's)."""
    return [o for o in parts() if o.name.startswith(prefix)]


def soles(groups):
    """{name: lowest world z}. groups: {name: [objects]}."""
    M.update()
    out = {}
    for name, objs in groups.items():
        low = 1e9
        for o, e, me in _eval(objs):
            co = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get("co", co)
            mw = np.array(o.matrix_world)
            low = min(low, float((co.reshape(-1, 3) @ mw[2, :3] + mw[2, 3]).min()))
        out[name] = low
    return out


def settle(write, read, start, step=1.0, tolerance=0.002, tries=14):
    """Find the joint value at which a sole meets the ground: write(value) poses, read() is the sole's height. A secant
    search from `start`; returns (value, height). The standing pose is fixed in the pose, never by moving the mech."""
    x0, x1 = start, start + step
    write(x0)
    f0 = read()
    if abs(f0) <= tolerance:
        return x0, f0
    write(x1)
    f1 = read()
    for _ in range(tries):
        if abs(f1) <= tolerance or abs(f1 - f0) < 1e-9:
            break
        x0, x1, f0 = x1, x1 - f1 * (x1 - x0) / (f1 - f0), f1
        write(x1)
        f1 = read()
    return x1, f1


def measure(objects):
    """(lo, hi, triangles) of the evaluated meshes, in the world."""
    lo, hi, tris = np.full(3, 1e9), np.full(3, -1e9), 0
    for o, e, me in _eval(objects):
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        mw = np.array(o.matrix_world)
        w = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
        lo, hi = np.minimum(lo, w.min(0)), np.maximum(hi, w.max(0))
        n = np.empty(len(me.polygons), dtype=np.int32)
        me.polygons.foreach_get("loop_total", n)
        tris += int((n - 2).sum())
    return lo, hi, tris


def figure(at):
    """A 1.8 m mannequin standing at (x, y): a capsule body and a head, plain grey. Part of the stage."""
    prof = []
    r, top = 0.2, 1.52
    for k in range(9):
        a = math.radians(-90 + 90 * k / 8)
        prof.append((r * math.cos(a), r + r * math.sin(a)))
    for k in range(9):
        a = math.radians(90 * k / 8)
        prof.append((r * math.cos(a), top - r + r * math.sin(a)))
    hr, hz = 0.125, FIGURE - 0.125
    head = [(hr * math.cos(math.radians(-90 + 180 * k / 12)), hz + hr * math.sin(math.radians(-90 + 180 * k / 12))) for k in range(13)]
    verts, faces, seg = [], [], 24
    for ring in (prof, head):
        base = len(verts)
        for (rad, z) in ring:
            for s in range(seg):
                a = 2 * math.pi * s / seg
                verts.append((rad * math.cos(a), rad * math.sin(a), z))
        for j in range(len(ring) - 1):
            for s in range(seg):
                a, b = base + j * seg + s, base + j * seg + (s + 1) % seg
                faces.append((a, b, b + seg, a + seg))
    me = bpy.data.meshes.new("Figure")
    me.from_pydata(verts, [], faces)
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    mat = bpy.data.materials.new("figure_grey")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.2, 0.2, 0.2, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.8
    me.materials.append(mat)
    obj = bpy.data.objects.new("Figure", me)
    bpy.context.scene.collection.objects.link(obj)
    obj["stage"] = 1
    obj.location = (at[0], at[1], 0.0)
    return obj


K = RIG["sensor"] / RIG["lens"]          # the frame's height per metre of distance


def reach(objects, centre):
    """The furthest any of the mech stands from the rig's axis, metres in plan."""
    r = 0.0
    for o, e, me in _eval(objects):
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        mw = np.array(o.matrix_world)
        w = co.reshape(-1, 3) @ mw[:2, :3].T + mw[:2, 3]
        r = max(r, float(np.hypot(w[:, 0] - centre[0], w[:, 1] - centre[1]).max()))
    return r


def fit_distance(r, height):
    """The distance at which a mech of plan radius r and this height stands whole in the frame from every side: the
    frame 2.16 r wide at the mech's middle, and its top under 93% of the frame where it stands nearest."""
    return max(DISTANCE, 1.08 * r / (0.5 * K * RIG["size"][0] / RIG["size"][1]), r + height / (0.89 * K))


def aim(rig, cam, turn=0.0, distance=None, near=None):
    """Stand the shared camera, level at the eye's height: `turn` degrees further round the mech (the turntable).
    distance None is the card's (DISTANCE), the ground under the rig at ground_at of the frame; otherwise the ground
    `near` metres from the camera (the mech's nearest reach) sits at 4%."""
    from bpy_extras.object_utils import world_to_camera_view
    scene = bpy.context.scene
    az = RIG["azimuth"] + turn
    d = distance or DISTANCE
    cam.data.sensor_fit, cam.data.sensor_height, cam.data.lens = "VERTICAL", RIG["sensor"], RIG["lens"]
    cam.data.shift_x, cam.data.clip_start, cam.data.clip_end = 0.0, 0.1, 5000.0
    rig.rotation_euler = (0.0, 0.0, math.radians(180.0 - az))          # mechlib.shot's turn; its azimuth is positive toward the mech's left
    cam.location = (0.0, -d, RIG["eye"] - rig.location.z)
    cam.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    if "horizon" not in RIG:                                           # where the horizon falls in the frame per unit of shift: measured, the frame is linear in it
        rows = []
        for sh in (0.0, 0.2):
            cam.data.shift_y = sh
            M.update()
            rows.append(world_to_camera_view(scene, cam, Vector((rig.location.x, rig.location.y, RIG["eye"]))).y)
        RIG["horizon"] = (rows[0], (rows[1] - rows[0]) / 0.2)
    horizon = (RIG["ground_at"] + RIG["eye"] / (DISTANCE * K)) if distance is None else (0.04 + RIG["eye"] / ((near or d) * K))
    cam.data.shift_y = (horizon - RIG["horizon"][0]) / RIG["horizon"][1]
    M.update()


def _render(path, size, samples):
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.cycles.samples = samples
    scene.render.filepath = str(path)
    scene.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)


def _socket(node, name):
    s = node.inputs.get(name)
    return None if s is None else s.default_value


def flat(mat):
    """(base colour rgba, metallic, roughness, emission rgb or None) of a material, read from its MechPaint, MechGlass
    or Principled node's inputs: the factors a game's material starts from."""
    if mat is None or not mat.use_nodes:
        return (tuple(mat.diffuse_color) if mat else (0.5, 0.5, 0.5, 1.0)), 0.0, 0.6, None
    groups = {n.node_tree.name: n for n in mat.node_tree.nodes if n.type == "GROUP" and n.node_tree}
    if "MechPaint" in groups:
        n = groups["MechPaint"]
        color = _socket(n, "Cover Color") if (_socket(n, "Cover") or 0.0) > 0.5 else _socket(n, "Base Color")
        return tuple(color), float(_socket(n, "Metallic")), float(_socket(n, "Roughness")), None
    if "MechGlass" in groups:
        n = groups["MechGlass"]
        tint, inner = _socket(n, "Tint"), _socket(n, "Interior Color")
        color = tuple(max(a, b) for a, b in zip(tint, inner or tint)) if tint is not None else (0.01, 0.01, 0.012, 1.0)
        return (color[0], color[1], color[2], 1.0), 0.0, max(0.05, float(_socket(n, "Roughness") or 0.05)), None
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return tuple(mat.diffuse_color), 0.0, 0.6, None
    em = _socket(bsdf, "Emission Color")
    strength = _socket(bsdf, "Emission Strength") or 0.0
    glow = tuple(c * min(strength, 1.0) for c in em[:3]) if em is not None and strength > 0.0 and max(em[:3]) > 0.0 else None
    return tuple(_socket(bsdf, "Base Color")), float(_socket(bsdf, "Metallic")), float(_socket(bsdf, "Roughness")), glow


def flatten(objects):
    """Swap every material on `objects` for a plain Principled one carrying flat()'s factors. Returns their count."""
    made = {}
    for o in objects:
        for slot in o.material_slots:
            src = slot.material
            if src is None:
                continue
            if src.name not in made:
                color, metallic, rough, glow = flat(src)
                name = src.name[6:] if src.name.startswith("paint_") else src.name
                m = bpy.data.materials.new("game_" + name)
                m.use_nodes = True
                b = m.node_tree.nodes["Principled BSDF"]
                b.inputs["Base Color"].default_value = (color[0], color[1], color[2], 1.0)
                b.inputs["Metallic"].default_value, b.inputs["Roughness"].default_value = metallic, rough
                if glow:
                    b.inputs["Emission Color"].default_value = (*glow, 1.0)
                    b.inputs["Emission Strength"].default_value = 1.0
                made[src.name] = m
            slot.material = made[src.name]
    return len(made)


def export_static(name, path):
    """One node per part, named after it, under one root; modifiers applied; a mirrored or scaled part's matrix is
    written into its mesh, so every node carries a plain place and turn."""
    coll = bpy.data.collections.new(name + ".game")
    bpy.context.scene.collection.children.link(coll)
    root = bpy.data.objects.new(name, None)
    coll.objects.link(root)
    out = []
    deps = bpy.context.evaluated_depsgraph_get()
    for o in parts():
        try:
            me = bpy.data.meshes.new_from_object(o.evaluated_get(deps), depsgraph=deps)
        except RuntimeError:
            continue
        if me is None or not len(me.polygons):
            continue
        loc, rot, scale = o.matrix_world.decompose()
        me.transform(Matrix.Diagonal((*scale, 1.0)))
        if o.matrix_world.to_3x3().determinant() < 0:
            me.flip_normals()
        c = bpy.data.objects.new(o.name + ".g", me)
        c["part"] = o.name
        c.matrix_world = Matrix.Translation(loc) @ rot.to_matrix().to_4x4()
        c.parent = root
        coll.objects.link(c)
        out.append((c, o.name))
    for o in list(bpy.context.scene.objects):
        if o is not root and all(o is not c for c, _ in out):
            bpy.data.objects.remove(o, do_unlink=True)
    for c, n in out:
        c.name = n
    materials = flatten([c for c, _ in out])
    M.update()
    for o in bpy.context.scene.objects:
        o.select_set(True)
    bpy.context.view_layer.objects.active = root
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_animations=False, export_extras=True, export_yup=True, export_apply=False)
    return {"rigged": False, "joints": 0, "nodes": len(out), "materials": materials}


def export_rigged(name, roots, path):
    """mechrig.build over the kit assembly: an armature with a bone per kit DOF (and two per ram), one skinned mesh."""
    import mechrig
    for o in [o for o in bpy.context.scene.objects if o.get("stage") or o.type in {"LIGHT", "CAMERA"}]:
        bpy.data.objects.remove(o, do_unlink=True)
    for o in [o for o in bpy.context.scene.objects if o.type == "FONT" and not o.hide_render]:      # mechrig joins meshes and curves
        with bpy.context.temp_override(active_object=o, object=o, selected_objects=[o], selected_editable_objects=[o]):
            bpy.ops.object.convert(target="MESH")
    arm, model = mechrig.build(M.KB, roots, name)
    mesh = bpy.data.objects[name + ".mesh"]
    materials = flatten([mesh])
    model.save(Path(path).with_name(name + "_model.json"))
    for o in bpy.context.scene.objects:
        o.select_set(o is arm or o is mesh)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_animations=False, export_skins=True, export_extras=True, export_yup=True)
    return {"rigged": True, "joints": len(model.dofs), "bones": len(arm.data.bones), "driven_bones": len(model.data["driven"]), "rams": len(model.data["rams"]), "materials": materials,
            "mechanisms": sorted({d["mechanism"] for d in model.dofs})}


def run(name, mass_class, sole_groups, left_foot, paint_args=None, roots=None, preset="mcr3", after_paint=None, fit_card=False):
    """name: the mech's name as captioned. sole_groups: {name: [objects]} per foot. left_foot: the objects of the
    mech's left (-x) foot, or the foremost left one. paint_args: paint.apply's overrides. roots: the kit assembly's
    root objects where the mech has a kit rig. after_paint: called once the paint is on (a mech's own toned plates).
    fit_card: also render card_fit_raw.png from fit_distance(), for a mech the shared rig cuts off."""
    t0 = time.time()
    key = name.lower()
    out = Path(os.environ["LINEUP_OUT"]) / key
    work = Path(os.environ["LINEUP_WORK"]) / key
    assert out.is_absolute() and work.is_absolute()
    out.mkdir(parents=True, exist_ok=True)
    (work / "turn").mkdir(parents=True, exist_ok=True)
    M.update()
    mech = parts()
    sole = soles(sole_groups)
    for k, z in sole.items():
        print(f"SOLE {k}: {z * 100:+.2f} cm", flush=True)
    lo, hi, tris = measure(mech)
    print(f"MECH {name}: height {hi[2] - lo[2]:.2f} m, low {lo[2]:.3f}, width {hi[0] - lo[0]:.2f}, length {hi[1] - lo[1]:.2f}, triangles {tris}, objects {len(mech)}", flush=True)
    stats = {"name": name, "mass_class": mass_class, "height_m": round(float(hi[2]), 3), "footprint_m": {"width_x": round(float(hi[0] - lo[0]), 3), "length_y": round(float(hi[1] - lo[1]), 3)},
             "triangles": tris, "parts": len(mech), "soles_cm": {k: round(z * 100, 2) for k, z in sole.items()}, "pose": os.environ.get("LINEUP_POSE_NOTE", "")}
    flo, fhi, _ = measure(left_foot)
    import paint
    args = dict(glass="smoked", lens="lens")
    args.update(paint_args or {})
    paint.apply(preset, ground=0.0, **args)
    if after_paint:
        after_paint()
    rig, cam, centre, radius = M.stage_field(8 if QUICK else RIG["samples"])
    scene = bpy.context.scene
    # the figure: outboard of the left foot, level with its middle
    fig = figure((float(flo[0]) - 0.55, float(flo[1] + fhi[1]) / 2))
    aim(rig, cam)
    r = reach(mech, (centre.x, centre.y))
    far = fit_distance(r, float(hi[2]))
    stats["plan_radius_m"] = round(r, 3)
    stats["turn_camera"] = {"lens_mm": RIG["lens"], "eye_m": RIG["eye"], "distance_m": round(far, 3)}
    stats["camera"] = {"lens_mm": RIG["lens"], "eye_m": RIG["eye"], "azimuth_deg": RIG["azimuth"], "distance_m": round(DISTANCE, 3), "about": [round(float(centre.x), 3), round(float(centre.y), 3)]}
    size = (400, 500) if QUICK else RIG["size"]
    if "card" not in SKIP:
        _render(out / "card_raw.png", size, 8 if QUICK else RIG["samples"])
        print("CARD", out / "card_raw.png", "s", round(time.time() - t0, 1), flush=True)
        if fit_card:          # the shared rig stands inside or cuts off a mech this broad: a second card from where it stands whole (not to the lineup's scale)
            aim(rig, cam, 0.0, far, far - r)
            _render(out / "card_fit_raw.png", size, 8 if QUICK else RIG["samples"])
            stats["fit_card"] = {"distance_m": round(far, 3), "scale_of_card": round(DISTANCE / far, 3)}
            aim(rig, cam)
    if "turn" not in SKIP:
        frames = 8 if QUICK else int(os.environ.get("LINEUP_TURN_FRAMES", 144))
        tsize = (240, 300) if QUICK else tuple(int(v) for v in os.environ.get("LINEUP_TURN_SIZE", "800x1000").split("x"))
        scene.render.use_persistent_data = True
        for k in range(frames):
            aim(rig, cam, 360.0 * k / frames, far, far - r)
            _render(work / "turn" / f"f{k:04d}.png", tsize, 4 if QUICK else int(os.environ.get("LINEUP_TURN_SAMPLES", 32)))
        scene.render.use_persistent_data = False
        aim(rig, cam)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(frames / 6.0), "-i", str(work / "turn" / "f%04d.png"), "-vf", "minterpolate=fps=24:mi_mode=blend" if frames < 144 else "null", "-r", "24", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
                        str(out / "turn.mp4")], check=True)
        print("TURN", out / "turn.mp4", "s", round(time.time() - t0, 1), flush=True)
    if "glb" not in SKIP:
        glb = out / f"{key}.glb"
        info = None
        roots = list(roots or [])
        roots += [o for o in scene.objects if o.parent is None and o not in roots and not o.get("stage") and o.type not in {"LIGHT", "CAMERA"} and o is not rig]      # every tree of the build
        if roots and not os.environ.get("LINEUP_STATIC"):
            try:
                import mechrig
                n = len(mechrig.dofs(M.KB, roots))
                print(f"KIT RIG: {n} degrees of freedom under {[r.name for r in roots]}", flush=True)
                if n:
                    info = export_rigged(key, roots, glb)
            except Exception as error:          # the rig is derived; where it cannot be, the mech is exported static and the reason is kept
                import traceback
                traceback.print_exc()
                stats["rig_error"] = f"{type(error).__name__}: {error}"[:400]
                info = None
        if info is None:
            if any(c.name.endswith(".rig") for c in bpy.data.collections):
                raise SystemExit("the rig failed after moving the build; run again with LINEUP_STATIC=1")
            info = export_static(key, glb)
        stats.update(rigged=info["rigged"], joints=info["joints"], materials=info["materials"], export=info, glb_bytes=glb.stat().st_size)
        print("GLB", glb, glb.stat().st_size, json.dumps(info), flush=True)
    stats["materials"] = len({s.material.name for o in mech for s in o.material_slots if s.material})
    (out / "stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    print("LINEUP DONE", name, "s", round(time.time() - t0, 1), flush=True)
