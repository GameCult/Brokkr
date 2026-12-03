"""Experiment helpers for armor-shell mechs over brokkr_kitbash. Runs inside a background Blender with private
BLENDER_USER_* directories. Nothing here is a Brokkr action yet; this is where the action shapes are being found.

Conventions: a kit part's frame is its own (limbs run along +z, +y is front, x is the pin axis). Armor shells,
their cutters, fittings, ribs, standoffs and longerons are authored in the frame of the kit part that carries
them (the host) and parented to it with identity matrices, so they follow any pose. Hoses are routed in the
world, after posing. Every helper is deterministic: same arguments, same scene, same result.

Helpers that have held up across six mechs, and what Brokkr would need to make each an action:

  shell / recess / slab_cut / finish   cut an armor cage where a ray meets it; the recess floor comes back as a
      frame. Needs: boolean on a mesh that is not a kit part; a cut's floor stored as a named frame on the object
      (today SHELLS, a Python dict that dies with the process, owns the uncut surface and the pending cutters).
  ribs                                 ribs, lightening holes, standoff posts and longerons from sections of the
      subdivided shell. Needs: the same uncut-surface owner; a way to say where inside is without a caller's point.
  bolt_row / rail / stencil            fittings set on the surface by rays. Needs: nothing new but the surface owner.
  seat_loose / seat_on                 core.mate onto any frame. Needs: attach to a non-kit host and across kits.
  best_roll / aim_roll / plant / level_foot   pose by search over one roll. Needs: attach able to re-roll an
      attached part (each trial is a detach and an attach), or a pose solver in core.
  joint_ram / ram_between              a ram sized and rolled to span two pins, on the seat pair that clears the
      hinge. Needs: a clearance report (does a part's line pass through another part) and the re-roll above.
  Geo.sweep / beam / truss / gusset    structural sections. Needs: an extrude shape in the kit format.
  hose / hose_bundle / hose_past_pin / surface_out   Bezier hoses between frames; hoses that cross a hinge over its
      pin's end, where skinning keeps their length. Needs: hose-port sockets, clamps, avoidance, the joint a hose crosses.
  stage / shot / turntable / gpu       a cyclorama, a light rig that turns with the camera, a camera distance
      fitted to the bounding sphere. Needs: turntable_recipe.py to fit its radius the same way, and a GPU choice
      made per session (it lives in preferences, not in the .blend).

Round 4 (massing first, then attachment, then layering), none of it a Brokkr action yet:

  Plates.block / Plates.clad / pod     closed armor masses (a chamfered frustum; a capped subdivision loft) and
      applique plates split over a block's face. Needs: a mass as a kit part or action; clad on a curved pod.
  biped                                a skeleton whose pelvis (kit part saddle) sits between the legs, each leg
      (kit part thigh) on a slew ring on the pelvis's side. Needs: nothing new from attach, aim and reach.
  hip_bearing / twin_rams / geared_hinge / hinge_drive / ankle_cross / waist_drives / gaiter   joint designs,
      one axis each. Needs: twin seats declared as pairs in the kit (TWIN is a Python table), a ram search that
      reports why no seat pair fits (shoulder and elbow rams found none), loose seats (seat_loose) made attaches.
  foot_blocks                          a layered, splayed foot over a kit foot. Needs: the mass action above.
  oleo_shin / biped(cfg oleo, foot_fn)  a load strut in a shin: kit parts strut_shin, oleo_piston and oleo_fork on the
      kit's prismatic joint, its record carrying travel and compliance, and torque links the rig solves (ol link: their
      pins on the armour's face, for a strut that stands under armour; both legs unless ol names a side); cfg foot_fn
      seats a feet.py foot where the kit's feet stand. Needs: the three parts in a shipped kit, and a linkage record
      for the torque links (a scissor: two arms and an apex) beside the ram's.
  cache_kits                           each checked kit kept for the session. Needs: core.load_kit to keep a kit
      by its file's modification time.
  silhouette / closeup / field_views, compare.py   masks, joint close-ups and the comparison sheets. Needs: a
      concept outline that is not traced by hand (concepts.json).

  cache_kits                           each checked kit kept for the session. Needs: core.load_kit to keep a kit
      by its file's modification time (it checks the whole file at every call of every action).

Round 8:

  canted_hip / lay(cant=True)          the legs' splay: the hip's slew ring on a wedge, its axis tipped by the lean of
      the skeleton's knee-to-ankle line. Needs: a kit flange that can cant (the ring is seated loose).
  recessed_rams(on=)                   heel lugs on a cross ankle's spider, so the rams stay in plane on a splayed leg.
  Build["khaki:tag"]                   a second object of one material in a component, named for what it is, so a
      scored mask can leave it out.

Round 9:

  solved_view / shot(solved=) / field_views(solve=True)   a concept view's camera solved from its marked joints
      (camsolve.py) and stood in the scene: renders and masks in the sheet's own pixels. Needs: a camera-match
      action (points in, camera out), and marks that are not placed by hand.
  built_edges                          the creases and contours a camera sees on the evaluated build, in the sheet's
      pixels: what a flow-line score reads. Needs: the same from a perception action; hidden-line removal per edge
      piece (an edge is kept or dropped whole, by three samples).
  fitshell.py                          traced lines lifted to 3D through the solved camera (a mirrored pair
      triangulated against its own mirror image), a cage column whose built crease passes through the lifted run,
      a silhouette descent. Needs: the torso's turn solved, not taken from the build (see its doc).
"""
import json
import math
import os
import sys
import time
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

SURFACE = Path(os.environ["BROKKR_SURFACE"]) if os.environ.get("BROKKR_SURFACE") else Path(__file__).resolve().parents[2]  # the add-on tree: a cut's worktree when set
FLIP = Matrix.Diagonal((-1.0, 1.0, -1.0, 1.0))
SHELLS = {}
FOLDED = {}  # shell name: the inner faces of its wall that fold, as brokkr_kitbash.shell counted them at the call (count_folds)
MATS = {}
KB = None


# --- session -----------------------------------------------------------------------------------------------------

def setup():
    global KB
    sys.path.insert(0, str(SURFACE / "tools"))
    import private_dirs
    refusal = private_dirs.refusal(os.environ, str(Path.home()), bpy.utils.user_resource)
    if refusal:
        raise SystemExit(refusal)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import addon_utils
    if str(SURFACE) not in sys.path:
        sys.path.append(str(SURFACE))
    for module in ("brokkr_mesh_polish", "brokkr_kitbash"):
        if addon_utils.enable(module, default_set=True) is None:
            raise SystemExit(f"{module} could not be enabled")
    import brokkr_kitbash
    KB = brokkr_kitbash
    materials()


def cache_kits():
    """Keep each checked kit for the session. core.load_kit reads and checks the whole kit file at every call, and
    every kit action calls it several times: 183 calls and 23 of the 27 seconds of one 13-part foot. A kit file
    edited after this is not read again."""
    import functools
    if not hasattr(KB.core.load_kit, "cache_info"):
        KB.core.load_kit = functools.lru_cache(maxsize=None)(KB.core.load_kit)


def material(name, color, metallic=0.0, rough=0.5, emission=None, coat=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    node = mat.node_tree.nodes["Principled BSDF"]
    node.inputs["Base Color"].default_value = (*color, 1.0)
    node.inputs["Metallic"].default_value = metallic
    node.inputs["Roughness"].default_value = rough
    if coat:
        node.inputs["Coat Weight"].default_value = coat
    if emission:
        node.inputs["Emission Color"].default_value = (*emission[0], 1.0)
        node.inputs["Emission Strength"].default_value = emission[1]
    mat.diffuse_color = (*color, 1.0)
    MATS[name] = mat
    return mat


def materials():
    material("plate_white", (0.6, 0.59, 0.55), 0.0, 0.45, coat=0.2)
    material("plate_dark", (0.045, 0.05, 0.055), 0.3, 0.38, coat=0.2)
    material("plate_olive", (0.075, 0.09, 0.048), 0.1, 0.5)
    material("plate_grey", (0.2, 0.21, 0.225), 0.2, 0.4, coat=0.2)
    material("plate_sand", (0.42, 0.3, 0.16), 0.0, 0.5)
    material("frame", (0.07, 0.073, 0.08), 0.8, 0.5)
    material("machine", (0.15, 0.155, 0.165), 0.9, 0.36)
    material("steel", (0.62, 0.63, 0.65), 1.0, 0.18)
    material("rubber", (0.012, 0.012, 0.012), 0.0, 0.62)
    material("accent", (0.85, 0.16, 0.02), 0.0, 0.4, coat=0.4)
    material("accent_yellow", (0.9, 0.55, 0.03), 0.0, 0.4, coat=0.4)
    material("brass", (0.75, 0.55, 0.25), 1.0, 0.3)
    material("glow", (0.02, 0.02, 0.02), 0.0, 0.2, emission=((1.0, 0.18, 0.05), 18.0))
    material("glow_blue", (0.02, 0.02, 0.02), 0.0, 0.2, emission=((0.2, 0.6, 1.0), 14.0))
    material("structure", (0.34, 0.35, 0.36), 0.9, 0.42)
    material("glass", (0.01, 0.015, 0.02), 0.0, 0.04, coat=1.0)
    material("lamp", (0.02, 0.02, 0.02), 0.0, 0.2, emission=((1.0, 0.9, 0.7), 10.0))
    weathered("olive", (0.075, 0.085, 0.048))
    weathered("olive_light", (0.12, 0.125, 0.08))
    weathered("gunmetal", (0.045, 0.047, 0.045), metallic=0.75, rough=0.5, wear=0.5)
    weathered("khaki", (0.105, 0.1, 0.075))
    weathered("stencil", (0.5, 0.5, 0.46), wear=0.15)
    weathered("hazard", (0.55, 0.36, 0.04), wear=0.5)
    mud_ground()
    material("ground", (0.2, 0.2, 0.2), 0.0, 0.7)


def _mix(nodes, links, kind, a, b, fac, blend="MIX"):
    """A colour Mix node; a, b and fac are sockets or constants."""
    node = nodes.new("ShaderNodeMix")
    node.data_type, node.blend_type = "RGBA", blend
    for socket, value in ((node.inputs[0], fac), (node.inputs[6], a), (node.inputs[7], b)):
        if hasattr(value, "is_linked"):
            links.new(value, socket)
        else:
            socket.default_value = value if isinstance(value, float) else (*value, 1.0)
    return node.outputs[2]


def _math(nodes, links, op, a, b=None, clamp=False):
    node = nodes.new("ShaderNodeMath")
    node.operation, node.use_clamp = op, clamp
    for socket, value in zip(node.inputs, (a, b)):
        if value is None:
            continue
        if hasattr(value, "is_linked"):
            links.new(value, socket)
        else:
            socket.default_value = value
    return node.outputs[0]


def weathered(name, color, metallic=0.0, rough=0.62, wear=1.0, mud_top=2.2):
    """A painted, used surface for Cycles, from geometry alone (no UVs, no bake): paint mottled by object-space
    noise; dirt where ambient occlusion is dark (cavities, seams, under bolts); bare metal where the Bevel node's
    rounded normal leaves the true one on an exposed edge, broken up by fine noise; mud below `mud_top` metres of
    world height, thinning upward. `wear` scales the edge wear."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes["Principled BSDF"]
    coords = nodes.new("ShaderNodeTexCoord")
    geo = nodes.new("ShaderNodeNewGeometry")

    def noise(scale, detail=6.0, rough_=0.6):
        node = nodes.new("ShaderNodeTexNoise")
        node.inputs["Scale"].default_value, node.inputs["Detail"].default_value, node.inputs["Roughness"].default_value = scale, detail, rough_
        links.new(coords.outputs["Object"], node.inputs["Vector"])
        return node.outputs[0]

    def ramp(value, lo, hi):
        node = nodes.new("ShaderNodeMapRange")
        node.inputs[1].default_value, node.inputs[2].default_value = lo, hi
        links.new(value, node.inputs[0])
        return node.outputs[0]

    blotch, grain, streak = noise(1.3), noise(34.0, 3.0), noise(7.0, 8.0, 0.7)
    paint = _mix(nodes, links, "c", tuple(c * 0.5 for c in color), tuple(min(1.0, c * 1.4) for c in color), ramp(blotch, 0.32, 0.68))
    ao = nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples, ao.inputs["Distance"].default_value = 4, 0.3
    cavity = _math(nodes, links, "MULTIPLY", ramp(ao.outputs["AO"], 0.92, 0.45), ramp(streak, 0.1, 0.6), clamp=True)
    dirty = _mix(nodes, links, "c", paint, (0.035, 0.03, 0.022), _math(nodes, links, "MULTIPLY", cavity, 0.9))
    bevel = nodes.new("ShaderNodeBevel")
    bevel.samples, bevel.inputs["Radius"].default_value = 4, 0.04
    dot = nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    links.new(bevel.outputs["Normal"], dot.inputs[0])
    links.new(geo.outputs["Normal"], dot.inputs[1])
    edge = ramp(dot.outputs["Value"], 0.998, 0.95)
    exposed = ramp(ao.outputs["AO"], 0.6, 0.95)
    chips = ramp(grain, 0.36, 0.56)
    worn = _math(nodes, links, "MULTIPLY", _math(nodes, links, "MULTIPLY", edge, exposed), _math(nodes, links, "MULTIPLY", chips, wear), clamp=True)
    scuff = _math(nodes, links, "MULTIPLY", ramp(noise(9.0, 10.0, 0.8), 0.64, 0.76), 0.6 * wear, clamp=True)
    worn = _math(nodes, links, "MAXIMUM", worn, scuff)
    surface = _mix(nodes, links, "c", dirty, (0.3, 0.29, 0.27), worn)
    height = nodes.new("ShaderNodeSeparateXYZ")
    links.new(geo.outputs["Position"], height.inputs[0])
    mud = _math(nodes, links, "MULTIPLY", ramp(height.outputs["Z"], mud_top, 0.05), ramp(streak, 0.2, 0.8), clamp=True)
    mud = _math(nodes, links, "MULTIPLY", mud, 0.85)
    final = _mix(nodes, links, "c", surface, (0.07, 0.055, 0.04), mud)
    links.new(final, bsdf.inputs["Base Color"])
    links.new(_math(nodes, links, "MULTIPLY", _math(nodes, links, "MAXIMUM", worn, metallic), _math(nodes, links, "SUBTRACT", 1.0, mud)), bsdf.inputs["Metallic"])
    links.new(_math(nodes, links, "ADD", _math(nodes, links, "MULTIPLY", worn, -0.25), _math(nodes, links, "ADD", rough, _math(nodes, links, "MULTIPLY", cavity, 0.25))), bsdf.inputs["Roughness"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = 0.25, 0.01
    links.new(_math(nodes, links, "ADD", grain, _math(nodes, links, "MULTIPLY", worn, -1.5)), bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mat.diffuse_color = (*color, 1.0)
    MATS[name] = mat
    return mat


def mud_ground():
    """Wet churned ground: brown noise, bumps, standing water where the low-frequency noise dips."""
    mat = bpy.data.materials.new("mud")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes["Principled BSDF"]
    coords = nodes.new("ShaderNodeTexCoord")

    def noise(scale, detail):
        node = nodes.new("ShaderNodeTexNoise")
        node.inputs["Scale"].default_value, node.inputs["Detail"].default_value = scale, detail
        links.new(coords.outputs["Object"], node.inputs["Vector"])
        return node.outputs[0]

    def ramp(value, lo, hi):
        node = nodes.new("ShaderNodeMapRange")
        node.inputs[1].default_value, node.inputs[2].default_value = lo, hi
        links.new(value, node.inputs[0])
        return node.outputs[0]

    low, fine = noise(0.12, 4.0), noise(1.6, 10.0)
    water = ramp(low, 0.4, 0.36)
    links.new(_mix(nodes, links, "c", _mix(nodes, links, "c", (0.035, 0.028, 0.022), (0.075, 0.062, 0.05), fine), (0.025, 0.025, 0.027), water), bsdf.inputs["Base Color"])
    links.new(_math(nodes, links, "SUBTRACT", 0.75, _math(nodes, links, "MULTIPLY", water, 0.72)), bsdf.inputs["Roughness"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = 1.0, 0.12
    links.new(_math(nodes, links, "MULTIPLY", _math(nodes, links, "ADD", fine, _math(nodes, links, "MULTIPLY", low, 3.0)), _math(nodes, links, "SUBTRACT", 1.0, water)), bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    MATS["mud"] = mat
    return mat


def assign(obj, mat):
    obj.data.materials.clear()
    obj.data.materials.append(MATS[mat])
    return obj


def update():
    bpy.context.view_layer.update()


# --- kit wrappers ----------------------------------------------------------------------------------------------

def _params(params):
    return "; ".join(f"{k}={v:.6g}" for k, v in params.items())


def place(part, name, kit="mech", mat="frame", **params):
    bpy.ops.brokkr_kitbash.place_part(kit=kit, part=part, object_name=name, params=_params(params))
    obj = bpy.data.objects[name]
    assign(obj, mat)
    return obj


def attach(child, socket, parent, parent_socket, roll=0.0):
    roll = ((roll + 360.0) % 720.0) - 360.0
    bpy.ops.brokkr_kitbash.attach(object_name=child.name, socket=socket, parent_name=parent.name, parent_socket=parent_socket, roll=roll)
    update()
    return child


def reroll(child, roll):
    """brokkr_kitbash.roll: turn an attached part to a roll where it hangs."""
    roll = ((roll + 360.0) % 720.0) - 360.0
    bpy.ops.brokkr_kitbash.roll(object_name=child.name, roll=roll)
    update()
    return child


def set_params(obj, **params):
    bpy.ops.brokkr_kitbash.set_params(object_name=obj.name, params=_params(params))
    update()


def local_sockets(obj):
    _, built = KB.built_part(obj)
    return {s["name"]: Matrix(s["matrix"].tolist()) for s in built.sockets}


def sockets(obj):
    update()
    return {name: obj.matrix_world @ frame for name, frame in local_sockets(obj).items()}


def seat_loose(child, socket, host, frame, roll=0.0):
    """Seat a kit part of any kit on a frame given in the host object's own space (a socket of another kit, or a
    recess floor), and parent it there. The mate arithmetic is the kit's; the connection is not a kit connection."""
    own = local_sockets(child)[socket]
    child.parent = host
    child.matrix_parent_inverse = Matrix.Identity(4)
    child.matrix_basis = frame @ Matrix.Rotation(math.radians(roll), 4, "Z") @ FLIP @ own.inverted()
    update()
    return child


def seat_on(child, socket, parent, parent_socket, roll=0.0):
    return seat_loose(child, socket, parent, local_sockets(parent)[parent_socket], roll)


def frame_at(origin, normal, up=(0, 0, 1)):
    z = Vector(normal).normalized()
    y = Vector(up) - z * Vector(up).dot(z)
    if y.length < 1e-4:
        y = Vector((0, 1, 0)) - z * z.y
    y.normalize()
    x = y.cross(z)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = Vector(origin)
    return m


def _signed_angle(axis, a, b):
    a = (a - axis * a.dot(axis)).normalized()
    b = (b - axis * b.dot(axis)).normalized()
    return math.degrees(math.atan2(axis.dot(a.cross(b)), a.dot(b)))


AXES = {(1, 0, 0): "+x", (-1, 0, 0): "-x", (0, 1, 0): "+y", (0, -1, 0): "-y", (0, 0, 1): "+z", (0, 0, -1): "-z"}


def aim_roll(child, local_axis, world_target, step=None):
    """brokkr_kitbash.aim: the roll that turns one of the part's own axes as far toward a world direction as its
    pin lets it, in closed form. Returns the roll."""
    d = Vector(world_target)
    bpy.ops.brokkr_kitbash.aim(object_name=child.name, axis=AXES[tuple(int(v) for v in local_axis)], direction_x=d.x, direction_y=d.y, direction_z=d.z)
    update()
    return float(child["kit_roll"])


def level_foot(foot, down=Vector((0, 0, -1)), bias=0.0):
    """Turn an attached foot about its ankle pin until its sole (its own +z) faces `down` (brokkr_kitbash.aim),
    then `bias` degrees more. Returns the roll it left the foot at."""
    roll = aim_roll(foot, (0, 0, 1), down)
    if bias:
        reroll(foot, roll + bias)
    return float(foot["kit_roll"])


def lug_on(name, parent, parent_socket, bore_r, height=None, width=None, roll=0.0):
    height = height or 2.6 * bore_r
    host = local_sockets(parent)[parent_socket]
    lug = place("lug", name, mat="machine", pin_r=bore_r / 2, height=height, width=width or 2.6 * bore_r)
    return attach(lug, "mount", parent, parent_socket, roll)


def ram_between(name, lug_a, lug_b, bore_r, body_fraction=0.6):
    """A ram pinned in lug_a's clevis whose rod eye is driven to lug_b's pin.
    Contract: the two lugs' pins must be parallel and their clevises on one plane (the off-plane distance is
    printed). The far lug is turned half round if its clevis faces the other way. The ram's body takes
    `body_fraction` of the free span and its extension the rest; its roll is found from the signed angle about the
    pin and both signs are tried. Ends with brokkr_kitbash.close, and prints whether the loop closed. Returns the
    ram, or None, placing nothing, when the pins stand closer than the ram closed plus 0.1 m or beyond its reach."""
    a, b = sockets(lug_a)["pivot"], sockets(lug_b)["pivot"]
    if a.col[2].xyz.dot(b.col[2].xyz) < 0:      # the two clevises face opposite ways along the pin: turn the far one half round
        reroll(lug_b, float(lug_b["kit_roll"]) + 180.0)
        b = sockets(lug_b)["pivot"]
    axis = a.col[2].xyz.normalized()
    span = b.translation - a.translation
    off = span.dot(axis)
    distance = (span - axis * off).length
    free = distance - 3.4 * bore_r
    if free < 0.1 or free > 5.9:
        print(f"RAM {name}: pins {distance:.3f} apart, too close for bore {bore_r}")
        return None
    body = max(0.1, free * body_fraction)
    ram = place("ram", name, mat="machine", bore_r=bore_r, body_len=body, extension=free - body)
    attach(ram, "base", lug_a, "pivot", 0.0)
    aim_roll(ram, (0, 0, 1), b.translation - a.translation)
    best = ((sockets(ram)["rod_end"].translation - b.translation).length,)
    try:
        bpy.ops.brokkr_kitbash.close(object_name=ram.name, socket="rod_end", other_name=lug_b.name, other_socket="pivot")
        held = "closed"
    except RuntimeError as error:
        held = "OPEN: " + str(error).strip().splitlines()[-1][:160]
    print(f"RAM {name}: span {distance:.3f} off-plane {off:.4f} miss {best[0]:.5f} {held}")
    chrome_rod(ram, bore_r)
    return ram


def chrome_rod(ram, bore_r):
    mesh = ram.data
    mesh.materials.append(MATS["steel"])
    for poly in mesh.polygons:
        if all(math.hypot(mesh.vertices[v].co.x, mesh.vertices[v].co.y) < 0.5 * bore_r for v in poly.vertices) and len(poly.vertices) == 4:
            poly.material_index = 1


# --- raw geometry ------------------------------------------------------------------------------------------------

PROFILES = {
    "I": lambda w, h, t: [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, -h / 2 + t), (t / 2, -h / 2 + t), (t / 2, h / 2 - t), (w / 2, h / 2 - t),
                          (w / 2, h / 2), (-w / 2, h / 2), (-w / 2, h / 2 - t), (-t / 2, h / 2 - t), (-t / 2, -h / 2 + t), (-w / 2, -h / 2 + t)],
    "C": lambda w, h, t: [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, -h / 2 + t), (-w / 2 + t, -h / 2 + t), (-w / 2 + t, h / 2 - t), (w / 2, h / 2 - t),
                          (w / 2, h / 2), (-w / 2, h / 2)],
    "T": lambda w, h, t: [(-t / 2, -h / 2), (t / 2, -h / 2), (t / 2, h / 2 - t), (w / 2, h / 2 - t), (w / 2, h / 2), (-w / 2, h / 2), (-w / 2, h / 2 - t), (-t / 2, h / 2 - t)],
    "L": lambda w, h, t: [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, -h / 2 + t), (-w / 2 + t, -h / 2 + t), (-w / 2 + t, h / 2), (-w / 2, h / 2)],
    "box": lambda w, h, t: [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)],
}


class Geo:
    """A bmesh that collects beams, rods, plates and boxes, then becomes one object in a host's frame."""

    def __init__(self):
        self.bm = bmesh.new()

    def sweep(self, path, profile, up, closed=False):
        """A 2D profile (x across, y along `up`) swept along a polyline. `up` is one vector or one per point."""
        path = [Vector(p) for p in path]
        n = len(path)
        ups = [Vector(up)] * n if not isinstance(up, list) else [Vector(u) for u in up]
        rings = []
        for i, p in enumerate(path):
            a = path[(i - 1) % n] if (closed or i > 0) else p
            b = path[(i + 1) % n] if (closed or i < n - 1) else p
            tangent = (b - a).normalized()
            side = ups[i].cross(tangent)
            if side.length < 1e-5:
                side = Vector((1, 0, 0)).cross(tangent)
            side.normalize()
            u = tangent.cross(side).normalized()
            rings.append([self.bm.verts.new(p + side * x + u * y) for x, y in profile])
        m = len(profile)
        for i in range(n if closed else n - 1):
            r0, r1 = rings[i], rings[(i + 1) % n]
            for j in range(m):
                self.bm.faces.new((r0[j], r0[(j + 1) % m], r1[(j + 1) % m], r1[j]))
        if not closed:
            self.bm.faces.new(rings[0])
            self.bm.faces.new(list(reversed(rings[-1])))
        return self

    def beam(self, a, b, kind="I", w=0.06, h=0.1, t=0.012, up=(0, 0, 1)):
        return self.sweep([a, b], PROFILES[kind](w, h, t), up)

    def rod(self, a, b, r, segments=10):
        a, b = Vector(a), Vector(b)
        if (b - a).length < 1e-6:
            return self
        circle = [(r * math.cos(2 * math.pi * k / segments), r * math.sin(2 * math.pi * k / segments)) for k in range(segments)]
        axis = (b - a).normalized()
        up = Vector((0, 0, 1)) if abs(axis.z) < 0.9 else Vector((1, 0, 0))
        return self.sweep([a, b], circle, up)

    def box(self, matrix, size):
        result = bmesh.ops.create_cube(self.bm, size=1.0, matrix=matrix @ Matrix.Diagonal((*size, 1.0)))
        return self

    def cylinder(self, matrix, r, depth, segments=24):
        bmesh.ops.create_cone(self.bm, cap_ends=True, segments=segments, radius1=r, radius2=r, depth=depth, matrix=matrix)
        return self

    def lathe(self, matrix, profile, segments=48):
        """A profile of (radius, height) points turned about the matrix's z. A point at radius 0 is one vertex; an
        end that is not on the axis is filled flat."""
        rings = []
        for r, z in profile:
            if r < 1e-6:
                rings.append([self.bm.verts.new(matrix @ Vector((0, 0, z)))])
            else:
                rings.append([self.bm.verts.new(matrix @ Vector((r * math.cos(2 * math.pi * k / segments), r * math.sin(2 * math.pi * k / segments), z))) for k in range(segments)])
        for lower, upper in zip(rings, rings[1:]):
            for k in range(segments):
                j = (k + 1) % segments
                if len(lower) == 1 and len(upper) == 1:
                    break
                if len(lower) == 1:
                    self.bm.faces.new((lower[0], upper[j], upper[k]))
                elif len(upper) == 1:
                    self.bm.faces.new((lower[k], lower[j], upper[0]))
                else:
                    self.bm.faces.new((lower[k], lower[j], upper[j], upper[k]))
        for ring, flip in ((rings[0], True), (rings[-1], False)):
            if len(ring) > 1:
                self.bm.faces.new(list(reversed(ring)) if flip else ring)
        return self

    def bolts(self, matrix, r, count, size, height=None, start=0.0):
        """`count` hex heads on a circle of radius r in the matrix's xy plane, standing along its z."""
        for k in range(count):
            a = start + 2 * math.pi * k / count
            self.cylinder(matrix @ Matrix.Translation((r * math.cos(a), r * math.sin(a), 0.5 * (height or size))), size, height or size, 6)
        return self

    def hull(self, points, matrix=None, mirror=False):
        """A faceted convex chunk: the convex hull of points (with their x-mirrors when `mirror`)."""
        pts = [Vector(q) for q in points]
        if mirror:
            pts += [Vector((-q.x, q.y, q.z)) for q in pts if abs(q.x) > 1e-6]
        verts = [self.bm.verts.new((matrix @ q) if matrix is not None else q) for q in pts]
        got = bmesh.ops.convex_hull(self.bm, input=verts)
        junk = list({v for v in got["geom_interior"] + got["geom_unused"] if isinstance(v, bmesh.types.BMVert)})
        if junk:
            bmesh.ops.delete(self.bm, geom=junk, context="VERTS")
        return self

    def prism(self, matrix, outline, depth, chamfer=0.0, scale=1.0):
        """A plate or block of any convex outline: counter-clockwise 2D points on the matrix's xy plane, drawn
        `depth` along its z to the outline scaled by `scale`, the far rim chamfered."""
        c = min(chamfer, 0.45 * depth)
        far = [(x * scale, y * scale) for x, y in outline]
        rings = [(outline, 0.0), (far, depth - c), (_inset(far, c) if c > 1e-6 else far, depth)]
        loops = [[self.bm.verts.new(matrix @ Vector((q[0], q[1], z))) for q in ring] for ring, z in rings]
        n = len(outline)
        self.bm.faces.new(list(reversed(loops[0])))
        self.bm.faces.new(loops[2])
        for lower, upper in ((loops[0], loops[1]), (loops[1], loops[2])):
            for i in range(n):
                self.bm.faces.new((lower[i], lower[(i + 1) % n], upper[(i + 1) % n], upper[i]))
        return self

    def tube(self, matrix, r, bore, length, segments=32):
        """An open pipe along the matrix's z: wall from `bore` to r, closed at the back by a floor."""
        return self.lathe(matrix, [(0, 0.04 * length), (bore, 0.04 * length), (bore, length), (r, length), (r, 0), (0, 0)], segments)

    def truss(self, a, b, up, height, bays, chord=0.04, web=0.014):
        """Two chords `height` apart along `up`, verticals and alternating diagonals."""
        a, b, up = Vector(a), Vector(b), Vector(up).normalized()
        side = (b - a).normalized().cross(up)
        for off in (0.0, height):
            self.beam(a + up * off, b + up * off, "box", chord, chord, 0, side)
        for k in range(bays + 1):
            p = a.lerp(b, k / bays)
            self.rod(p, p + up * height, web)
            if k < bays:
                q = a.lerp(b, (k + 1) / bays)
                self.rod(p + up * (height if k % 2 else 0.0), q + up * (0.0 if k % 2 else height), web)
        return self

    def gusset(self, corner, dir_a, dir_b, size, thickness=0.012):
        """A triangular corner plate in the plane of two beam directions."""
        c, da, db = Vector(corner), Vector(dir_a).normalized(), Vector(dir_b).normalized()
        n = da.cross(db).normalized() * (thickness / 2)
        tri = [c, c + da * size, c + db * size]
        top = [self.bm.verts.new(p + n) for p in tri]
        bottom = [self.bm.verts.new(p - n) for p in tri]
        self.bm.faces.new(top)
        self.bm.faces.new(list(reversed(bottom)))
        for i in range(3):
            self.bm.faces.new((top[i], bottom[i], bottom[(i + 1) % 3], top[(i + 1) % 3]))
        return self

    def to_object(self, name, mat="frame", parent=None, smooth_angle=35.0):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces[:])
        mesh = bpy.data.meshes.new(name)
        self.bm.to_mesh(mesh)
        self.bm.free()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        assign(obj, mat)
        shade(obj, smooth_angle)
        if parent is not None:
            obj.parent = parent
            obj.matrix_parent_inverse = Matrix.Identity(4)
        return obj


def shade(obj, angle=35.0):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    limit = math.radians(angle)
    for face in bm.faces:
        face.smooth = True
    for edge in bm.edges:
        edge.smooth = not (len(edge.link_faces) != 2 or edge.calc_face_angle(0.0) > limit)
    bm.to_mesh(obj.data)
    bm.free()


def bake(obj, angle=35.0):
    """The evaluated mesh becomes the object's mesh; modifiers go."""
    update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = bpy.data.meshes.new_from_object(evaluated)
    old = obj.data
    obj.modifiers.clear()
    obj.data = mesh
    if old.users == 0:
        bpy.data.meshes.remove(old)
    shade(obj, angle)
    return obj


# --- armor shells ------------------------------------------------------------------------------------------------

def superellipse(w, d, n=8, power=3.0, z=0.0, y=0.0, x=0.0, start=0.0):
    points = []
    for k in range(n):
        a = start + 2 * math.pi * k / n
        c, s = math.cos(a), math.sin(a)
        points.append(Vector((x + 0.5 * w * math.copysign(abs(c) ** (2 / power), c), y + 0.5 * d * math.copysign(abs(s) ** (2 / power), s), z)))
    return points


def arc(rx, ry, a0, a1, n, z=0.0, y=0.0, x=0.0, power=2.0):
    """An open ring: n points on a (super)ellipse in the xy plane from angle a0 to a1 (degrees; 90 is +y)."""
    points = []
    for k in range(n):
        a = math.radians(a0 + (a1 - a0) * k / (n - 1))
        c, s = math.cos(a), math.sin(a)
        points.append(Vector((x + rx * math.copysign(abs(c) ** (2 / power), c), y + ry * math.copysign(abs(s) ** (2 / power), s), z)))
    return points


def shell(name, rings, host, closed=True, thickness=0.05, levels=2, mat="plate_white", ring_crease=None, col_crease=None,
          rim_crease=1.0, inside=None, to_host=None, capped=False):
    """A subdivision-surface armor plate from a sparse quad cage: a loft of rings of equal count, authored in the
    host part's frame (or in to_host @ those coordinates). Rim creased, patch corners kept. Not yet solid: cut it,
    derive ribs from it, then finish() it."""
    n = len(rings[0])
    if to_host is not None:
        rings = [[to_host @ Vector(p) for p in ring] for ring in rings]
    bm = bmesh.new()
    crease = bm.edges.layers.float.new("crease_edge")
    vcrease = bm.verts.layers.float.new("crease_vert")
    verts = [[bm.verts.new(Vector(p)) for p in ring] for ring in rings]
    for i in range(len(rings) - 1):
        for j in range(n if closed else n - 1):
            bm.faces.new((verts[i][j], verts[i][(j + 1) % n], verts[i + 1][(j + 1) % n], verts[i + 1][j]))
    if capped:
        bm.faces.new(verts[0])
        bm.faces.new(list(reversed(verts[-1])))
    centre = sum((v.co for v in bm.verts), Vector()) / len(bm.verts)
    inside = Vector(inside) if inside is not None else centre
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if sum((f.calc_center_median() - inside).dot(f.normal) for f in bm.faces) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    index = {v: (i, j) for i, ring in enumerate(verts) for j, v in enumerate(ring)}
    for edge in bm.edges:
        (i0, j0), (i1, j1) = index[edge.verts[0]], index[edge.verts[1]]
        if edge.is_boundary:
            edge[crease] = rim_crease
        elif i0 == i1 and ring_crease and i0 in ring_crease:
            edge[crease] = ring_crease[i0]
        elif j0 == j1 and col_crease and j0 in col_crease:
            edge[crease] = col_crease[j0]
    for v in bm.verts:
        if len(v.link_edges) == 2:
            v[vcrease] = 1.0
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    assign(obj, mat)
    obj.modifiers.new("Subsurf", "SUBSURF").levels = levels
    obj.modifiers["Subsurf"].render_levels = levels
    update()
    surface = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    sbm = bmesh.new()
    sbm.from_mesh(surface)
    bpy.data.meshes.remove(surface)
    SHELLS[name] = {"obj": obj, "host": host, "thickness": thickness, "inside": inside, "surface": sbm, "bvh": BVHTree.FromBMesh(sbm), "specs": [], "details": Geo(), "stencils": {}}
    return obj


STRETCH = {}  # shell name -> the diagonal part of its Build's to_host, which shell_action wrote into the sheet's points


def _turn_and_stretch(name, to_host):
    """to_host as (turn, stretch): a 4x4 that only turns and moves, and a diagonal 3x3 (a size along each of the
    sheet's own axes, x negative for a mirror), with to_host = turn @ stretch. A to_host whose axes are not square to
    each other is a shear, which no stretch along the sheet's axes makes: refused, naming the axes and their angle."""
    linear = to_host.to_3x3()
    axes = [linear.col[k].copy() for k in range(3)]
    if min(axis.length for axis in axes) < 1e-9:
        raise SystemExit(f"shell {name}: the build's to_host flattens the component (an axis of length 0).")
    for a, b in ((0, 1), (0, 2), (1, 2)):
        cosine = axes[a].normalized().dot(axes[b].normalized())
        if abs(cosine) > 1e-6:
            raise SystemExit(f"shell {name}: the build's to_host shears: it carries the component's {'xyz'[a]} and {'xyz'[b]} axes to {math.degrees(math.acos(cosine)):.4f} degrees "
                             "apart, not 90. A shell takes a to_host that turns, moves, mirrors and sizes it along its own axes; write the slant into the sheet's points.")
    sizes = [axis.length for axis in axes]
    if linear.determinant() < 0:
        sizes[0] = -sizes[0]  # a mirror, kept as the sheet's x reversed: what is left only turns
    turn = Matrix([axes[k] / sizes[k] for k in range(3)]).transposed().to_4x4()
    turn.translation = to_host.translation
    return turn, Matrix.Diagonal(sizes)


def shell_action(name, sheet, build, mat, thickness=0.05, offset=-1.0, levels=3, bevel=0.0):
    """A faceted, hollow plate by brokkr_kitbash.shell on a Build's host: `sheet` is its document, a loft ({rings,
    closed, mirror, creases, rim, flip}) or a free cage ({verts, faces, creases, corners, poles, mirror, rim, flip}),
    in the component's frame. The shell is parented to build.host and stands where
    Build.done puts a Geo: the turn and move of build.to_host are the object's matrix, and its sizes and mirror are
    written into the ring points, since the kitbash actions cut and rib only an unscaled object. A mirror reverses
    `flip`, so the wall stays on the plate's inside; on a sheet that is itself mirrored about x it changes nothing. A
    to_host that shears is refused. thickness, bevel, and the sizes of cutters and ribs are metres as stated, at
    any to_host. Cut it with cuts_action, frame it with ribs_action: both take rays and planes in the component's
    frame. The action owns the cage: nothing here builds geometry. The action counts the wall's folded inner faces
    (count_folds; docs/kitbash.md, Thickness at a crease): a count over 0 is printed here and fails the build at
    shells_sound()."""
    turn, stretch = _turn_and_stretch(name, Matrix.Identity(4) if build.to_host is None else Matrix(build.to_host))
    sx, sy, sz = (stretch[k][k] for k in range(3))
    sheet = dict(sheet)
    mx = abs(sx) if sheet.get("mirror") else sx                                                             # a mirrored cage is its own mirror image about x
    if "verts" in sheet:
        sheet["verts"] = [[mx * p[0], sy * p[1], sz * p[2]] for p in sheet["verts"]]
    else:
        sheet["rings"] = [[[mx * p[0], sy * p[1], sz * p[2]] for p in ring] for ring in sheet["rings"]]
    if mx < 0:
        sheet["flip"] = not sheet.get("flip", False)
    result = bpy.ops.brokkr_kitbash.shell(object_name=name, sheet=json.dumps(sheet), thickness=thickness, offset=offset, levels=levels, bevel=bevel, count_folds=True)
    if "FINISHED" not in result:
        raise SystemExit(f"shell {name}: {result}")
    report = json.loads(getattr(bpy.context.window_manager, KB.RESULT))
    FOLDED[name] = report["folded"]
    if "verts" in sheet:
        print("CAGE", name, json.dumps({key: report[key] for key in ("cageVerts", "cageFaces", "triangles", "creases", "poles", "closed", "subdividedFaces", "facing")}), flush=True)
    if FOLDED[name]:
        print(f"FOLD {name}: {FOLDED[name]} inner faces of the wall fold at thickness {thickness:g}, levels {levels}", flush=True)
    obj = bpy.data.objects[name]
    if build.host is not None:
        obj.parent = build.host
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.matrix_local = turn
    STRETCH[name] = stretch
    assign(obj, mat)
    update()
    return obj


def cage_wire(shell, width=0.012):
    """Three objects drawn over a shell, children of it, for a picture of its cage: the cage's uncreased edges as dark
    rods, its creased edges (the rim's included, where the rim carries a weight) as thicker red ones, and a yellow
    ball on each pole (a vertex whose valence is not 4 off the boundary, or not 2 or 3 on it). Read from the cage mesh
    and its crease_edge attribute as brokkr_kitbash.shell wrote them. Returns the objects, for the caller to remove."""
    cage = shell.data
    weights = cage.attributes["crease_edge"].data
    made = []
    for label, color, creased, depth in (("edges", (0.01, 0.01, 0.01), False, width), ("creases", (1.0, 0.02, 0.02), True, 1.6 * width)):
        curve = bpy.data.curves.new(f"{shell.name}.wire.{label}", "CURVE")
        curve.dimensions, curve.bevel_depth, curve.bevel_resolution = "3D", depth, 2
        for edge in cage.edges:
            if (weights[edge.index].value > 0) == creased:
                spline = curve.splines.new("POLY")
                spline.points.add(1)
                for point, v in zip(spline.points, edge.vertices):
                    point.co = (*cage.vertices[v].co, 1.0)
        made.append((bpy.data.objects.new(curve.name, curve), color))
    bm = bmesh.new()
    bm.from_mesh(cage)
    balls = bmesh.new()
    for v in bm.verts:
        if len(v.link_edges) not in ((2, 3) if v.is_boundary else (4,)):
            bmesh.ops.create_icosphere(balls, subdivisions=2, radius=3.0 * width, matrix=Matrix.Translation(v.co))
    bm.free()
    mesh = bpy.data.meshes.new(f"{shell.name}.wire.poles")
    balls.to_mesh(mesh)
    balls.free()
    made.append((bpy.data.objects.new(mesh.name, mesh), (1.0, 0.8, 0.0)))
    for obj, color in made:
        paint = bpy.data.materials.get("wire." + obj.name.rsplit(".", 1)[-1]) or material("wire." + obj.name.rsplit(".", 1)[-1], color, 0.0, 0.6, emission=(color, 1.5))
        obj.data.materials.append(paint)
        obj.parent = shell
        bpy.context.scene.collection.objects.link(obj)
    update()
    return [obj for obj, _ in made]


def shells_sound():
    """Every shell shell_action made, as built: the folded inner faces the action counted, and the edges of its whole
    evaluated stack (wall, cuts, bevel) that do not join exactly two faces. Prints a line a shell and the totals,
    and stops the build when either is over 0: a wall that passes through itself, or a cut that left the plate open."""
    update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    folded = unsound = 0
    for name in sorted(FOLDED):
        mesh = bmesh.new()
        mesh.from_mesh(bpy.data.objects[name].evaluated_get(depsgraph).data)
        where = [tuple(round(c, 2) for c in (edge.verts[0].co + edge.verts[1].co) / 2) for edge in mesh.edges if not edge.is_manifold]
        loose = len(where)
        mesh.free()
        folded, unsound = folded + FOLDED[name], unsound + loose
        print(f"SHELL {name} folded {FOLDED[name]} openEdges {loose}" + (f" at {where[:12]} (the shell's own frame)" if where else ""), flush=True)
    print(f"SHELLS {len(FOLDED)} folded {folded} openEdges {unsound}", flush=True)
    if folded or unsound:
        raise SystemExit(f"shells: {folded} folded inner faces and {unsound} open edges after cuts; thin the wall where it folds, or move the cut")


def cuts_action(name, cuts):
    """Panel lines, insets and rim notches on a shell by brokkr_kitbash.cut_many: `cuts` is its list, rays in the
    component's frame (carried into the shell's by the stretch shell_action wrote into it; cutter sizes are metres
    as stated). The cutters stay as the shell's children, hidden from the render."""
    stretch = STRETCH[name]
    cuts = [{**cut, **{key: list(stretch @ Vector(cut[key])) for key in ("origin", "direction", "up") if key in cut}} for cut in cuts]
    result = bpy.ops.brokkr_kitbash.cut_many(object_name=name, cuts=json.dumps(cuts))
    if "FINISHED" not in result:
        raise SystemExit(f"cuts on {name}: {result}")
    for cut in cuts:
        bpy.data.objects[cut["name"]].hide_render = True
    update()


def ribs_action(name, planes, mat="gunmetal", **sizes):
    """The frame under a shell by brokkr_kitbash.ribs: planes [{origin, normal}] in the component's frame (a plane's
    normal is carried by the stretch's inverse, as a plane's is)."""
    stretch = STRETCH[name]
    planes = [{**plane, "origin": list(stretch @ Vector(plane["origin"])), "normal": list((stretch.inverted() @ Vector(plane["normal"])).normalized())} for plane in planes]
    result = bpy.ops.brokkr_kitbash.ribs(object_name=name, ribs_name=name + ".ribs", planes=json.dumps(planes), **sizes)
    if "FINISHED" not in result:
        raise SystemExit(f"ribs on {name}: {result}")
    return assign(bpy.data.objects[name + ".ribs"], mat)


def _hit(name, origin, direction):
    info = SHELLS[name]
    origin, direction = Vector(origin), Vector(direction).normalized()
    location, normal, _, _ = info["bvh"].ray_cast(origin, direction)
    if location is None:
        raise RuntimeError(f"cut on {name}: the ray from {tuple(origin)} along {tuple(direction)} misses the shell")
    if normal.dot(direction) > 0:
        normal = -normal
    return location, normal


def _cell(info, shape, frame, at, size, depth, lift, direction):
    """Queue one cutter of the cutters kit: a ray through a point of the array's plane, the cutter on the array's axis."""
    origin = frame @ Vector((at[0], at[1], 4.0))
    long_y = shape == "slot" and size[1] > size[0]
    if shape == "cyl":
        params = f"r={size[0] / 2:.6g}; depth={depth:.6g}; lift={lift:.6g}"
    elif shape == "slot":
        params = f"width={max(size):.6g}; height={min(size) * 0.999:.6g}; depth={depth:.6g}; lift={lift:.6g}"
    else:
        params = f"width={size[0]:.6g}; height={size[1]:.6g}; depth={depth:.6g}; lift={lift:.6g}"
    name = f"{info['obj'].name}.cut{len(info['specs']):02d}"
    up = frame.col[0].xyz if long_y else frame.col[1].xyz
    info["specs"].append({"name": name, "part": shape, "origin": list(origin), "direction": list(-frame.col[2].xyz), "params": params, "up": list(up),
                          "axis": list(frame.col[2].xyz)})
    return name


def recess(name, origin, direction, size, depth=None, shape="box", up=(0, 0, 1), count=(1, 1), pitch=(0.0, 0.0), roll=0.0, flat=None):
    """Queue a cut into a shell where a ray meets it, for brokkr_kitbash.cut_many at finish(). `size` is (across,
    along up) of each cutter (box, cyl or slot); `count` and `pitch` make an array in the cutter's plane, every
    cell a cutter of its own on the array's axis (`flat`, else the surface normal at the ray). A depth of None
    opens a hole. Returns the frame of the recess floor in the host's frame (origin on the floor's centre, z
    outward, y up); the cutters themselves, named <shell>.cutNN, carry `floor` sockets after finish()."""
    info = SHELLS[name]
    location, normal = _hit(name, origin, direction)
    through = depth is None
    depth = info["thickness"] * 3.0 if through else depth
    frame = Matrix(KB.core.surface_frame(tuple(location), tuple(Vector(flat) if flat is not None else normal), tuple(up), roll).tolist())
    lift = min(2.0, 0.25 * max(size) + 0.05)
    for i in range(count[0]):
        for j in range(count[1]):
            _cell(info, shape, frame, ((i - (count[0] - 1) / 2) * pitch[0], (j - (count[1] - 1) / 2) * pitch[1]), size, depth, lift, direction)
    return frame @ Matrix.Translation((0, 0, -info["thickness"] if through else -depth))


def last_cut(name):
    """The name of the cutter the last recess() queued on a shell: a kit part with a `floor` socket after finish()."""
    return SHELLS[name]["specs"][-1]["name"]


def slab_cut(name, point, normal, width=0.02, extent=8.0):
    """Queue a panel break: slab cutters of the cutters kit standing on a plane through `point`, one from every
    side (+-x, +-y, +-z of the host frame, in the plane) whose ray meets the shell, each 2 m deep."""
    info = SHELLS[name]
    point, n = Vector(point), Vector(normal).normalized()
    for axis in (Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))):
        a = axis - n * axis.dot(n)
        if a.length < 0.5:
            continue
        a.normalize()
        for side in (a, -a):
            try:
                _hit(name, point + side * 10.0, -side)
            except RuntimeError:
                continue
            info["specs"].append({"name": f"{info['obj'].name}.cut{len(info['specs']):02d}", "part": "slab", "origin": list(point + side * 10.0), "direction": list(-side),
                                  "params": f"gap={width:.6g}; length={min(extent, 8.0):.6g}; depth=2; lift=2", "up": list(n.cross(side)), "axis": list(side)})


def bolt_row(name, a, b, direction, count, r=0.012):
    """Bolt heads on a shell: `count` hex heads where rays from points between a and b (host frame), cast along
    `direction`, meet the uncut surface, each set on the surface normal. A ray that misses places nothing.
    Returns how many were placed. They become <name>.fittings at finish()."""
    info, placed = SHELLS[name], 0
    for k in range(count):
        origin = Vector(a).lerp(Vector(b), k / max(count - 1, 1))
        try:
            location, normal = _hit(name, origin, direction)
        except RuntimeError:
            continue
        info["details"].cylinder(frame_at(location + normal * r * 0.35, normal), r, r * 0.9, 6)
        placed += 1
    return placed


def rail(name, a, b, direction, lift=0.05, r=0.009):
    """A grab rail on a shell: two posts where rays from a and b meet the surface, and a bar between their tops."""
    info = SHELLS[name]
    (pa, na), (pb, nb) = _hit(name, a, direction), _hit(name, b, direction)
    ta, tb = pa + na * lift, pb + nb * lift
    info["details"].rod(pa - na * 0.01, ta, r, 8).rod(pb - nb * 0.01, tb, r, 8).rod(ta - (tb - ta).normalized() * r, tb + (tb - ta).normalized() * r, r, 8)
    for p, n in ((pa, na), (pb, nb)):
        info["details"].cylinder(frame_at(p + n * 0.004, n), r * 2.2, 0.008, 10)


def stencil(name, origin, direction, size, up=(0, 0, 1), mat="accent", roll=0.0):
    """A marking as geometry: a plate 3 mm proud of the shell where the ray meets it, `size` (across, along up).
    Flat, so it wants a facet at least its own size. Becomes <name>.mark.<mat> at finish()."""
    info = SHELLS[name]
    location, normal = _hit(name, origin, direction)
    frame = frame_at(location + normal * 0.0015, normal, up) @ Matrix.Rotation(math.radians(roll), 4, "Z")
    info["stencils"].setdefault(mat, Geo()).box(frame, (size[0], size[1], 0.006))
    return frame


def finish(name, bevel=0.006, segments=2):
    """Solidify and bevel the shell, place every queued cutter with brokkr_kitbash.cut_many (64 a call), bake the
    evaluated mesh into it, and parent it to its host. `bevel` with `segments` 1 is a chamfered rim: the Bevel
    takes only edges sharper than 50 degrees, which on a creased subdivision plate are the rim's two. The cutters stay, hidden, as kit parts parented to the
    shell: their `floor` sockets are where machinery attaches."""
    info = SHELLS[name]
    obj = info["obj"]
    if info["thickness"]:
        solid = obj.modifiers.new("Solidify", "SOLIDIFY")
        solid.thickness, solid.offset, solid.use_even_offset = info["thickness"], -1.0, True
    if bevel:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width, mod.segments, mod.limit_method, mod.angle_limit = bevel, segments, "ANGLE", math.radians(50)
    specs = info["specs"]
    for k in range(0, len(specs), 64):
        bpy.ops.brokkr_kitbash.cut_many(object_name=obj.name, cuts=json.dumps(specs[k:k + 64]))
    bake(obj, 32.0)
    for spec in specs:
        cutter = bpy.data.objects[spec["name"]]
        cutter.hide_render = cutter.hide_viewport = True
    obj.parent = info["host"]
    obj.matrix_parent_inverse = Matrix.Identity(4)
    if len(info["details"].bm.verts):
        info["details"].to_object(name + ".fittings", "machine", info["host"])
    for mat, geo in info["stencils"].items():
        geo.to_object(f"{name}.mark.{mat}", mat, info["host"])
    print(f"SHELL {name}: {len(obj.data.polygons)} faces, {len(specs)} cutters")
    return obj


# --- structure derived from a shell -----------------------------------------------------------------------------

def _chains(edges):
    """Order cut edges into polylines of points. Returns [(points, closed)]."""
    links = {}
    for e in edges:
        a, b = e.verts
        links.setdefault(a, []).append(b)
        links.setdefault(b, []).append(a)
    seen, chains = set(), []
    starts = [v for v, n in links.items() if len(n) == 1] + list(links)
    for start in starts:
        if start in seen:
            continue
        chain, prev, here = [start], None, start
        seen.add(start)
        while True:
            nxt = [v for v in links[here] if v is not prev and v not in seen]
            if not nxt:
                break
            prev, here = here, nxt[0]
            chain.append(here)
            seen.add(here)
        closed = len(chain) > 2 and chain[0] in links[chain[-1]]
        chains.append(([v.co.copy() for v in chain], closed))
    return chains


def _resample(points, closed, spacing):
    """(point, tangent index) samples along a polyline every `spacing`, centred."""
    pts = points + ([points[0]] if closed else [])
    lengths = [(pts[i + 1] - pts[i]).length for i in range(len(pts) - 1)]
    total = sum(lengths)
    count = max(1, int(total / spacing))
    out = []
    for k in range(count):
        target = (k + 0.5) * total / count
        acc = 0.0
        for i, seg in enumerate(lengths):
            if acc + seg >= target:
                out.append((pts[i].lerp(pts[i + 1], (target - acc) / max(seg, 1e-9)), i % len(points)))
                break
            acc += seg
    return out


def _at_fraction(points, closed, fraction):
    pts = points + ([points[0]] if closed else [])
    lengths = [(pts[i + 1] - pts[i]).length for i in range(len(pts) - 1)]
    target, acc = fraction * sum(lengths), 0.0
    for i, seg in enumerate(lengths):
        if acc + seg >= target - 1e-9:
            return pts[i].lerp(pts[i + 1], (target - acc) / max(seg, 1e-9))
        acc += seg
    return pts[-1]


def _rib(info, geo, cutter, sections, points, closed, no, standoff, depth, thickness, holes, posts, post_r):
    """One rib from one section polyline of the shell's surface."""
    normals = []
    for p in points:
        _, n, _, _ = info["bvh"].find_nearest(p)
        if (p - info["inside"]).dot(n) < 0:
            n = -n
        n = n - no * n.dot(no)
        normals.append(n.normalized())
    if sections and (points[0] - sections[-1][0][0]).length > (points[-1] - sections[-1][0][0]).length and not closed:
        points.reverse()
        normals.reverse()
    if sections is not None:
        sections.append((points, normals, closed))
    outer = [geo.bm.verts.new(p - n * standoff + no * thickness / 2) for p, n in zip(points, normals)]
    inner = [geo.bm.verts.new(p - n * (standoff + depth) + no * thickness / 2) for p, n in zip(points, normals)]
    outer_b = [geo.bm.verts.new(v.co - no * thickness) for v in outer]
    inner_b = [geo.bm.verts.new(v.co - no * thickness) for v in inner]
    count = len(points)
    for i in range(count if closed else count - 1):
        j = (i + 1) % count
        geo.bm.faces.new((outer[i], outer[j], inner[j], inner[i]))
        geo.bm.faces.new((outer_b[j], outer_b[i], inner_b[i], inner_b[j]))
        geo.bm.faces.new((outer[j], outer[i], outer_b[i], outer_b[j]))
        geo.bm.faces.new((inner[i], inner[j], inner_b[j], inner_b[i]))
    if not closed:
        geo.bm.faces.new((outer[0], inner[0], inner_b[0], outer_b[0]))
        geo.bm.faces.new((inner[-1], outer[-1], outer_b[-1], inner_b[-1]))
    mid = [p - n * (standoff + depth / 2) for p, n in zip(points, normals)]
    if holes:
        for centre, _ in _resample(mid, closed, depth * 1.25):
            cutter.cylinder(frame_at(centre, no), depth * 0.3, thickness * 4, 16)
    if posts:
        for centre, i in _resample(points, closed, depth * 3.0):
            n = normals[i]
            geo.rod(centre - n * (info["thickness"] * 0.6), centre - n * (standoff + 0.3 * depth), post_r, 8)
            geo.rod(centre - n * (info["thickness"] * 0.9), centre - n * (info["thickness"] + 0.012), post_r * 2.4, 12)


def ribs(name, planes, standoff=0.09, depth=0.09, thickness=0.014, holes=True, posts=True, longerons=(), longeron=("T", 0.05, 0.05, 0.008),
         mat="structure", post_r=0.011):
    """Frames that fit the armor by construction: slice the subdivided shell on each plane, move the section in by
    `standoff`, thicken it `depth` inward and `thickness` across, pierce it with lightening holes, stand the plate
    off it on posts, and run longerons through the ribs at the given fractions of each section's length.
    Returns the ribs object (parented to the shell's host)."""
    info = SHELLS[name]
    geo, cutter, any_hole = Geo(), Geo(), False
    sections = []
    for co, no in planes:
        co, no = Vector(co), Vector(no).normalized()
        bm = info["surface"].copy()
        cut = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co, plane_no=no, dist=1e-6)
        edges = [g for g in cut["geom_cut"] if isinstance(g, bmesh.types.BMEdge)]
        chains = [c for c in sorted(_chains(edges), key=lambda c: -len(c[0])) if len(c[0]) >= 3]
        bm.free()
        for points, closed in chains:
            _rib(info, geo, cutter, sections if len(chains) == 1 else None, points, closed, no, standoff, depth, thickness, holes, posts, post_r)
    any_hole = len(cutter.bm.verts) > 0
    rib_obj = geo.to_object(name + ".ribs", mat, info["host"])
    if any_hole:
        cut_obj = cutter.to_object(name + ".ribholes", mat)
        boolean = rib_obj.modifiers.new("Holes", "BOOLEAN")
        boolean.object, boolean.operation, boolean.solver, boolean.use_self = cut_obj, "DIFFERENCE", "EXACT", True
        bake(rib_obj)
        mesh = cut_obj.data
        bpy.data.objects.remove(cut_obj)
        bpy.data.meshes.remove(mesh)
    if longerons and len(sections) > 1:
        lg = Geo()
        kind, w, h, t = longeron
        for fraction in longerons:
            path, ups = [], []
            for points, normals, closed in sections:
                p = _at_fraction(points, closed, fraction)
                _, n, _, _ = info["bvh"].find_nearest(p)
                if (p - info["inside"]).dot(n) < 0:
                    n = -n
                path.append(p - n * (standoff + depth * 0.5))
                ups.append(n)
            first, last = path[0] + (path[0] - path[1]) * 0.12, path[-1] + (path[-1] - path[-2]) * 0.12
            lg.sweep([first] + path + [last], PROFILES[kind](w, h, t), [ups[0]] + ups + [ups[-1]])
        lg.to_object(name + ".longerons", mat, info["host"])
    return rib_obj


# --- hoses -------------------------------------------------------------------------------------------------------

def hose(name, start, start_dir, end, end_dir, radius=0.015, sag=0.0, via=(), mat="rubber", stiffness=0.35, collars=True):
    """A hose in world space: a Bezier from a point leaving along start_dir to a point arriving against end_dir,
    through optional `via` points, sagging under gravity, with a ferrule at each end."""
    start, end = Vector(start), Vector(end)
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions, curve.bevel_depth, curve.bevel_resolution, curve.resolution_u, curve.use_fill_caps = "3D", radius, 3, 16, True
    spline = curve.splines.new("BEZIER")
    points = [start] + [Vector(v) for v in via] + [end]
    if sag and not via:
        points.insert(1, start.lerp(end, 0.5) + Vector((0, 0, -sag)))
    spline.bezier_points.add(len(points) - 1)
    reach = (end - start).length * stiffness
    for i, (bp, p) in enumerate(zip(spline.bezier_points, points)):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    first, last = spline.bezier_points[0], spline.bezier_points[-1]
    first.handle_left_type = first.handle_right_type = "FREE"
    last.handle_left_type = last.handle_right_type = "FREE"
    first.handle_right = start + Vector(start_dir).normalized() * reach
    first.handle_left = start - Vector(start_dir).normalized() * reach
    last.handle_left = end + Vector(end_dir).normalized() * reach
    last.handle_right = end - Vector(end_dir).normalized() * reach
    obj = bpy.data.objects.new(name, curve)
    bpy.context.scene.collection.objects.link(obj)
    curve.materials.append(MATS[mat])
    if collars:
        geo = Geo()
        for p, d in ((start, Vector(start_dir).normalized()), (end, Vector(end_dir).normalized())):
            geo.rod(p - d * radius, p + d * radius * 3.5, radius * 1.45, 12)
            geo.rod(p + d * radius * 3.5, p + d * radius * 5.0, radius * 1.2, 12)
        geo.to_object(name + ".ferrules", "steel")
    return obj


def surface_out(point, outward, reach=1.0, default=0.0):
    """How far along `outward` from `point` the scene's outermost surface stands: a ray cast back from `reach`
    out. Hoses and whatever else has to clear the armor ask this. `default` when nothing is there."""
    update()
    n = Vector(outward).normalized()
    hit, loc, *_ = bpy.context.scene.ray_cast(bpy.context.evaluated_depsgraph_get(), Vector(point) + n * reach, -n, distance=reach)
    return (loc - Vector(point)).dot(n) if hit else default


def hose_past_pin(name, upper, lower, side=1, count=2, radius=0.035, run=(0.9, 0.9), slack=0.07, clear=0.03, spread=None, mat="rubber"):
    """HOSES ACROSS A HINGE, routed for skinning: `count` hoses from a clamp on the upper link's side, `run[0]`
    above the pin that carries `lower` in `upper`'s clevis, to a clamp on the lower link's side `run[1]` below it,
    crossing the hinge over the pin's own end (`side`: which end, as a sign along the upper link's x). A point on
    the hinge axis does not move when the joint turns, so a hose skinned across the joint there keeps its length
    at any flexion and bends round the pin instead of being squeezed between the links; its slack is the bow it
    stands off the pin's cap by (`slack`, over `clear` of whatever a ray finds there). Returns the curves."""
    update()
    U, Lw = upper.matrix_world, lower.matrix_world
    O = Lw.translation.copy()
    n = U.col[0].xyz.normalized() * side
    up, down, fore = -U.col[2].xyz.normalized(), Lw.col[2].xyz.normalized(), U.col[1].xyz.normalized()
    spread = spread or 2.8 * radius
    half = 0.5 * float(json.loads(upper["kit_params"])["width"])
    out = []
    for k in range(count):
        off = fore * ((k - (count - 1) / 2) * spread)
        xa = surface_out(O + up * run[0] + off, n, default=half)
        xm = max(surface_out(O + off, n, default=1.32 * half), surface_out(O + up * 0.3 * run[0] + off, n, default=half), surface_out(O + down * 0.3 * run[1] + off, n, default=half))
        xb = surface_out(O + down * run[1] + off, n, default=half)
        r = radius * (1.0 if k % 2 == 0 else 0.85)
        a = O + up * run[0] + off + n * (xa + r)
        b = O + down * run[1] + off + n * (xb + r)
        lift = xm + clear + r
        via = [O + up * 0.42 * run[0] + off + n * (lift + 0.5 * slack), O + off + n * (lift + slack), O + down * 0.42 * run[1] + off + n * (lift + 0.5 * slack)]
        out.append(hose(f"{name}.{k}", a, -up + 0.25 * n, b, -down + 0.25 * n, r, via=via, mat=mat, stiffness=0.12))
    return out


def hose_bundle(name, a, b, count=3, radius=0.014, spread=None, sag=0.08, via=(), mat="rubber"):
    """`count` hoses side by side between two world frames (4x4: origin, z outward). Each sags a little differently."""
    a, b = Matrix(a), Matrix(b)
    spread = spread or radius * 2.6
    out = []
    for k in range(count):
        off = (k - (count - 1) / 2) * spread
        p0 = a.translation + a.col[0].xyz * off
        p1 = b.translation - b.col[0].xyz * off if a.col[0].xyz.dot(b.col[0].xyz) < 0 else b.translation + b.col[0].xyz * off
        out.append(hose(f"{name}.{k}", p0, a.col[2].xyz, p1, b.col[2].xyz, radius * (1.0 if k % 2 == 0 else 0.8), sag * (1.0 + 0.25 * k),
                        [Vector(v) + a.col[0].xyz * off for v in via], mat if k != count - 1 or count < 3 else "frame"))
    return out


def world_frame(obj, local):
    update()
    return obj.matrix_world @ local


# --- staging -----------------------------------------------------------------------------------------------------

def bounds(objects=None):
    update()
    lo, hi = Vector((1e9, 1e9, 1e9)), Vector((-1e9, -1e9, -1e9))
    for obj in objects or [o for o in bpy.context.scene.objects if o.type in {"MESH", "CURVE", "FONT"} and not o.get("stage") and not o.hide_render]:
        for corner in obj.bound_box:
            p = obj.matrix_world @ Vector(corner)
            lo, hi = Vector(map(min, lo, p)), Vector(map(max, hi, p))
    return lo, hi


def ground(root):
    lo, _ = bounds()
    root.location.z -= lo.z
    update()


def gpu(scene):
    """Cycles on the GPU for this session. The device choice lives in preferences, not in a .blend, so a scene
    opened in a fresh Blender renders on the CPU until this runs."""
    scene.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for kind in ("OPTIX", "CUDA"):
            prefs.compute_device_type = kind
            prefs.get_devices()
            if any(d.type == kind for d in prefs.devices):
                for d in prefs.devices:
                    d.use = d.type == kind
                scene.cycles.device = "GPU"
                print("CYCLES device", kind)
                return kind
    except Exception as error:
        print("cycles on CPU:", error)
    scene.cycles.device = "CPU"
    return "CPU"


def stage(samples=96):
    scene = bpy.context.scene
    gpu(scene)
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    lo, hi = bounds()
    centre, radius = (lo + hi) / 2, (hi - lo).length / 2
    world = bpy.data.worlds.new("Studio")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.2, 0.2, 0.2, 1.0)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.9
    scene.world = world
    rig = bpy.data.objects.new("Rig", None)
    scene.collection.objects.link(rig)
    rig.location = centre
    prof, bend, far = [], radius * 5.0, radius * 9.0
    prof.append((-radius * 60.0, 0.0))
    for k in range(13):
        ang = math.radians(-90 + 90 * k / 12)
        prof.append((far - bend + bend * math.cos(ang) , bend + bend * math.sin(ang)))
    prof.append((far, radius * 60.0))
    wide = radius * 150.0
    cyc = Geo()
    rows = [[cyc.bm.verts.new((x, y, z)) for (y, z) in prof] for x in (-wide, wide)]
    for j in range(len(prof) - 1):
        cyc.bm.faces.new((rows[0][j], rows[1][j], rows[1][j + 1], rows[0][j + 1]))
    floor = cyc.to_object("Cyclorama", "ground", None, 80.0)
    floor["stage"] = 1
    floor.parent = rig
    floor.location = (0.0, 0.0, -centre.z)
    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens, cam_data.clip_end = 70.0, 5000.0
    cam = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam)
    cam.parent = rig
    scene.camera = cam

    def light(name, kind, energy, location, size, color):
        data = bpy.data.lights.new(name, kind)
        data.energy, data.color = energy, color
        if kind == "AREA":
            data.size = size
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.parent = rig
        obj.location = Vector(location) * radius
        obj.rotation_euler = (-obj.location).to_track_quat("-Z", "Y").to_euler()
        return obj

    scale = radius * radius
    light("Key", "AREA", 360 * scale, (-1.6, -2.0, 2.4), radius * 1.6, (1.0, 0.95, 0.88))
    light("Fill", "AREA", 190 * scale, (2.4, -1.4, 0.6), radius * 3.0, (0.8, 0.88, 1.0))
    light("Rim", "AREA", 800 * scale, (1.2, 2.6, 2.0), radius * 1.2, (0.85, 0.92, 1.0))
    return rig, cam, centre, radius


def solved_view(rig, cam, solved, width, box=None):
    """Stand the camera where camsolve solved a concept view: its place, turn, lens and centre, the frame being the
    view's box on the sheet (or `box`, a crop of it in the same pixels) at `width` pixels across. The rig, which
    carries the lights, turns to the camera's azimuth. A pixel of the render is then the same pixel of the sheet,
    less the box's corner, times width over the box's width. Returns the frame's (width, height)."""
    import camsolve
    rows, lens, shift_x, shift_y, size = camsolve.blender(dict(solved, box=list(box or solved["box"])), width)
    rig.rotation_euler = (0, 0, math.radians(180 + solved["azimuth"]))
    update()
    cam.data.sensor_fit, cam.data.sensor_width, cam.data.lens, cam.data.shift_x, cam.data.shift_y = "HORIZONTAL", 36.0, lens, shift_x, shift_y
    cam.data.clip_end = max(5000.0, 4 * solved["distance"])
    cam.matrix_world = Matrix(rows)
    bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y = size
    update()
    return size


def shot(rig, cam, radius, azimuth, elevation, path, size, margin=0.95, lens=70.0, lift=0.0, eye=None, solved=None, box=None):
    """azimuth 0 looks at the mech's front (+y) from in front; positive goes round to its left side. The distance
    fits the scene's bounding sphere, times `margin`, in the narrower of the frame's two angles. `eye` puts the
    camera at that height above the ground instead of at `elevation`: a short lens and a low eye are how the
    concept sheets draw their hero views. `solved` (a camsolve camera) overrides all of that: solved_view(), the
    frame size[0] pixels across and as tall as the view's box (or `box`) makes it."""
    scene = bpy.context.scene
    if solved:
        solved_view(rig, cam, solved, size[0], box)
    else:
        cam.data.sensor_fit, cam.data.shift_x, cam.data.shift_y = "AUTO", 0.0, 0.0
        cam.data.lens = lens
        el = math.radians(elevation)
        narrow = min(size) / max(size) * cam.data.sensor_width / 2
        d = radius * margin / math.sin(math.atan(narrow / lens))
        cam.location = Vector((0.0, -d * math.cos(el), d * math.sin(el) + lift * radius))
        if eye is not None:
            z = eye - rig.location.z
            cam.location = Vector((0.0, -math.sqrt(max(d * d - z * z, 0.01)), z))
        cam.rotation_euler = (Vector((0, 0, lift * radius * 0.5)) - cam.location).to_track_quat("-Z", "Y").to_euler()
        rig.rotation_euler = (0, 0, math.radians(180 + azimuth))
        scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.filepath = str(path)
    scene.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)
    print("RENDERED", path, flush=True)


def turntable(rig, cam, radius, out_dir, prefix, views=8, size=(1100, 1100), elevation=12.0, hero=(35.0, 8.0), hero_size=(2000, 2400)):
    out_dir = Path(out_dir)
    assert out_dir.is_absolute()
    out_dir.mkdir(parents=True, exist_ok=True)
    shot(rig, cam, radius, hero[0], hero[1], out_dir / f"{prefix}_hero.png", hero_size, margin=0.88, lens=85.0)
    for k in range(views):
        shot(rig, cam, radius, k * 360.0 / views, elevation, out_dir / f"{prefix}_turn_{k:02d}.png", size)


# --- limbs -------------------------------------------------------------------------------------------------------

SIDE_SOCKETS = {"link": {"front": ("front_a", "front_b"), "back": ("back_a", "back_b")}, "thigh": {"front": ("front_a", "front_b"), "back": ("back_a", "back_b")}, "shank": {"front": ("front_a", "front_b"), "back": ("back_a", "back_b")}, "yoke": {"front": ("front",), "back": ("back",)},
                "wrist": {"front": ("front",), "back": ("back",)}, "foot": {"front": ("instep",), "back": ("heel",)}, "talon": {"front": ("instep",), "back": ("heel",)}, "trident": {"front": ("instep",), "back": ("heel",)}, "foot_core": {"front": ("instep",), "back": ("heel",)},
                "strut_shin": {"front": ("front_a", "front_b"), "back": ("back_a", "back_b")}}


def occupied(part, socket):
    return part.get("kit_socket") == socket or any(c.get("kit_parent_socket") == socket for c in part.children)


def joint_ram(tag, a, b, bore, hub=None, table=None):
    """A ram across the hinge that pins b's tongue in a's clevis, with a lug on each part.
    Contract: tries every pair of free seats on one side of the two parts (front with front, back with back), two
    lug heights and three bores (bore, 0.75, 0.55 of it), keeps those where the lug fits its seat, the pins stand
    far enough apart for the ram closed (3.4 bore plus 0.16 of travel) and the ram's line clears the hinge's hub
    by 1.2 bore, and takes the largest bore, then the widest clearance. Places two lugs and a ram, closes the ram
    on the second lug, and returns the ram; returns None, placing nothing, when no candidate passes. Deterministic.
    `hub` is the hinge's outer radius (default: half of a's depth)."""
    update()
    pa_kind, pb_kind = str(a["kit_part"]), str(b["kit_part"])
    a_frames, b_frames = sockets(a), sockets(b)
    sizes_a = {s["name"]: s["size"] for s in KB.built_part(a)[1].sockets}
    sizes_b = {s["name"]: s["size"] for s in KB.built_part(b)[1].sockets}
    pivot = b_frames["tongue"]
    axis, centre = pivot.col[2].xyz.normalized(), pivot.translation
    hub = hub if hub is not None else 0.5 * float(json.loads(a["kit_params"]).get("depth", 0.3))
    chosen = None
    for scale in (1.0, 0.75, 0.55):
        r = bore * scale
        if r < 0.021:       # the ram's and the lug's smallest
            continue
        options = []
        for side in ("front", "back"):
            for sa in (table or SIDE_SOCKETS)[pa_kind][side]:
                for sb in (table or SIDE_SOCKETS)[pb_kind][side]:
                    if occupied(a, sa) or occupied(b, sb) or 2.6 * r > min(sizes_a[sa], sizes_b[sb]):
                        continue
                    for lift in (2.6, 4.4):
                        p0 = a_frames[sa].translation + a_frames[sa].col[2].xyz * (lift * r)
                        p1 = b_frames[sb].translation + b_frames[sb].col[2].xyz * (lift * r)
                        p0, p1 = p0 - axis * (p0 - centre).dot(axis), p1 - axis * (p1 - centre).dot(axis)
                        span = (p1 - p0).length
                        if span - 3.4 * r < 0.16 or span - 3.4 * r > 5.5:
                            continue
                        t = max(0.0, min(1.0, (centre - p0).dot(p1 - p0) / max(span * span, 1e-9)))
                        clear = (p0.lerp(p1, t) - centre).length - hub - 1.2 * r
                        if clear < 0:
                            continue
                        options.append((min(clear, 0.25) - 0.05 * abs(span - 9 * r) - (0.1 if lift > 3 else 0.0), sa, sb, lift, r))
        if options:
            chosen = max(options)
            break
    if chosen is None:
        print(f"RAM {tag}: no seat pair fits a ram at any bore")
        return None
    _, sa, sb, lift, r = chosen
    la = lug_on(f"{tag}.LugA", a, sa, r, height=lift * r)
    lb = lug_on(f"{tag}.LugB", b, sb, r, height=lift * r)
    return ram_between(f"{tag}.Ram", la, lb, r)


def leg(tag, parent, parent_socket, links, rolls, yaw=0.0, pin_r=0.06, hip_r=0.2, hip_h=0.1, yoke=(0.5, 0.34, 0.34), foot=(0.5, 0.9, 0.25),
        bore=0.06, slew_roll=0.0, rams=True, foot_bias=0.0, plant_z=None, foot_part="talon"):
    """Hip slew ring (yaw), yoke, a chain of hinged links, a levelled foot, a ram across every hinge.
    One axis per joint: the slew ring's roll is the yaw, each hinge's roll its angle."""
    slew = attach(place("slew_ring", f"{tag}.HipSlew", mat="machine", r=hip_r, height=hip_h), "base", parent, parent_socket, slew_roll)
    yk = attach(place("yoke", f"{tag}.Yoke", ring_r=hip_r, drop=yoke[0], width=yoke[1], depth=yoke[2], pin_r=pin_r), "base", slew, "top", 0.0)
    if isinstance(yaw, (int, float)):
        aim_roll(yk, (0, 1, 0), (math.sin(math.radians(-yaw)), math.cos(math.radians(yaw)), 0), 1.0)   # front, toed out by yaw
    else:
        aim_roll(yk, (0, 1, 0), yaw, 1.0)
    chain = [yk]
    for i, (length, width, depth) in enumerate(links):
        chain.append(attach(place("link", f"{tag}.Link{i}", length=length, width=width, depth=depth, pin_r=pin_r), "tongue", chain[-1], "clevis", rolls[i]))
    if plant_z is not None:      # brokkr_kitbash.reach: turn the last hinge until the ankle stands where a level sole meets the ground
        last, want = chain[-1], plant_z + foot[2]
        bpy.ops.brokkr_kitbash.reach(object_name=last.name, socket="clevis", height=want, direction_x=0.0, direction_y=0.0, direction_z=1.0)
        update()
        rolls = list(rolls[:len(links) - 1]) + [float(last["kit_roll"])]
        print(f"PLANT {tag}: last hinge {float(last['kit_roll']):.1f}, miss {abs(sockets(last)['clevis'].translation.z - want):.5f}")
    ft = attach(place(foot_part, f"{tag}.Foot", width=foot[0], length=foot[1], drop=foot[2], pin_r=pin_r), "tongue", chain[-1], "clevis", 0.0)
    ankle = level_foot(ft, bias=foot_bias)
    update()
    out = {"slew": slew, "yoke": yk, "links": chain[1:], "foot": ft, "rams": [], "sole_z": (ft.matrix_world @ Vector((0, 0, foot[2]))).z}
    if rams:
        for i in range(1, len(chain)):
            out["rams"].append(joint_ram(f"{tag}.J{i}", chain[i - 1], chain[i], bore))
        out["rams"].append(joint_ram(f"{tag}.Ankle", chain[-1], ft, bore * 0.7))
    return out


def wrap_rings(z_list, rx_list, ry_list, a0=-30.0, a1=210.0, n=7, power=3.5, y_list=None, turn=0.0):
    """Open rings round a limb's axis: a wrap that leaves a gap from a1 to a0 (90 is the front; turn 180 for the back)."""
    return [arc(rx, ry, a0 + turn, a1 + turn, n, z=z, y=(y_list[i] if y_list else 0.0), power=power) for i, (z, rx, ry) in enumerate(zip(z_list, rx_list, ry_list))]


def up_angle(host, world=(0, 0, 1)):
    """The angle (degrees, in the host's xy plane) of a world direction: where to centre a wrap on a turned part."""
    update()
    v = host.matrix_world.to_3x3().inverted() @ Vector(world)
    return math.degrees(math.atan2(v.y, v.x))


def finale(name, t0, hero=(35.0, 8.0), quick_views=((35, 8), (-145, 12)), hero_size=(2000, 2400)):
    quick = os.environ.get("MECH_QUICK")
    out = Path(os.environ["MECH_OUT"]) / name
    out.mkdir(parents=True, exist_ok=True)
    print("objects", len(bpy.data.objects), "faces", sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH"))
    rig, cam, centre, radius = stage(24 if quick else 160)
    if quick:
        for k, (az, el) in enumerate(quick_views):
            shot(rig, cam, radius, az, el, out / f"q_{k}.png", (1000, 1000))
    else:
        bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{name}.blend"))
        turntable(rig, cam, radius, out, name, hero=hero, hero_size=hero_size)


# --- box armor ---------------------------------------------------------------------------------------------------

def _inset(points, c):
    """A convex polygon (counter-clockwise, 2D) moved in by c on every edge."""
    out, n = [], len(points)
    for i in range(n):
        p0, p1, p2 = Vector(points[i - 1]), Vector(points[i]), Vector(points[(i + 1) % n])
        e0, e1 = (p1 - p0).normalized(), (p2 - p1).normalized()
        n0, n1 = Vector((-e0.y, e0.x)), Vector((-e1.y, e1.x))
        miter = (n0 + n1).normalized()
        out.append(p1 + miter * (c / max(miter.dot(n0), 0.3)))
    return out


class Plates:
    """Box armor on one host: chamfered slab plates, each standing off the frame on posts, bolted at its corners,
    all of one host in one mesh. Distinct from shell(): nothing is subdivided, every face is flat, and the form
    comes from the outline (clipped corners, a taper), the chamfer and how the plates are set against each other.

    Contract: plate() takes a frame in the host's frame (origin at the centre of the plate's outer face, z outward,
    y up) and a size (across, up); corners are clipped by `corner` (one number or four, from bottom-left
    counter-clockwise), the top edge narrowed by `taper` (0 to 0.9). The outer rim is chamfered by `chamfer`.
    cut() queues a cutter of the cutters kit by ray (host frame), exactly as brokkr_kitbash.cut_many takes it.
    finish() makes the mesh, places the cutters with cut_many, bakes, and parents plates and fittings to the host.
    Action shape wanted: brokkr_kitbash.plate {host, frame or ray, size, corner, taper, thickness, chamfer,
    standoff, bolts} placing one plate object with its posts and bolts, cut afterwards by cut_many."""

    def __init__(self, name, host, mat="olive", thickness=0.07, chamfer=0.022, standoff=0.07, bolt_r=0.016):
        self.name, self.host, self.mat = name, host, mat
        self.thickness, self.chamfer, self.standoff, self.bolt_r = thickness, chamfer, standoff, bolt_r
        self.geo, self.fit, self.specs, self.count = Geo(), Geo(), [], 0

    def plate(self, frame, size, corner=0.0, taper=0.0, thickness=None, bolts=True, posts=True, standoff=None):
        frame, (w, h) = Matrix(frame), size
        t = thickness or self.thickness
        c = min(self.chamfer, 0.3 * min(size), 0.6 * t)
        cs = [corner] * 4 if isinstance(corner, (int, float)) else list(corner)
        cs = [min(k, 0.45 * min(w, h)) for k in cs]
        top = 0.5 * w * (1.0 - taper)
        base = [(-0.5 * w, -0.5 * h), (0.5 * w, -0.5 * h), (top, 0.5 * h), (-top, 0.5 * h)]
        outline = []
        for i, k in enumerate(cs):
            p, a, b = Vector(base[i]), Vector(base[i - 1]), Vector(base[(i + 1) % 4])
            if k > 1e-6:
                outline += [p + (a - p).normalized() * k, p + (b - p).normalized() * k]
            else:
                outline.append(p)
        front = _inset(outline, c)
        bm = self.geo.bm
        loops = [[bm.verts.new(frame @ Vector((p[0], p[1], z))) for p in ring] for ring, z in ((outline, -t), (outline, -c), (front, 0.0))]
        n = len(outline)
        bm.faces.new(list(reversed(loops[0])))
        bm.faces.new(loops[2])
        for lower, upper in ((loops[0], loops[1]), (loops[1], loops[2])):
            for i in range(n):
                bm.faces.new((lower[i], lower[(i + 1) % n], upper[(i + 1) % n], upper[i]))
        m = max(2.4 * c, 2.6 * self.bolt_r)
        if bolts:
            spots = [(sx * (0.5 * w * (1 - (taper if sy > 0 else 0)) - m - max(cs) * 0.5), sy * (0.5 * h - m)) for sx in (-1, 1) for sy in (-1, 1)]
            if w > 0.9:
                spots += [(0.0, sy * (0.5 * h - m)) for sy in (-1, 1)]
            if h > 0.9:
                spots += [(sx * (0.5 * w * (1 - 0.5 * taper) - m), 0.0) for sx in (-1, 1)]
            for x, y in spots:
                self.fit.cylinder(frame @ Matrix.Translation((x, y, self.bolt_r * 0.3)), self.bolt_r, self.bolt_r * 0.9, 6)
        so = self.standoff if standoff is None else standoff
        if posts and so > 0:
            for sx in (-1, 1):
                for sy in (-1, 1):
                    a = frame @ Vector((sx * 0.28 * w, sy * 0.28 * h, -t + 0.005))
                    self.fit.rod(a, frame @ Vector((sx * 0.28 * w, sy * 0.28 * h, -t - so)), max(0.006, 0.28 * t), 8)
        self.count += 1
        return frame

    def block(self, frame, size, depth, corner=0.0, top=(1.0, 1.0), shift=(0.0, 0.0), chamfer=None):
        """A closed armor mass, where plate() is a slab: the outline (a rectangle `size`, corners clipped by `corner`)
        on the frame's xy plane, drawn out `depth` along the frame's +z to the same outline scaled by `top` and moved
        by `shift`, the far rim chamfered. Returns its faces for clad(): {"top", "+x", "-x", "+y", "-y"} each a
        (frame in the host's frame, (across, up)) with z outward."""
        frame, (w, h) = Matrix(frame), size
        c = min(1.6 * self.chamfer if chamfer is None else chamfer, 0.2 * min(w * top[0], h * top[1]), 0.3 * depth)
        cs = [corner] * 4 if isinstance(corner, (int, float)) else list(corner)
        cs = [min(k, 0.45 * min(w, h)) for k in cs]
        base = [(-0.5 * w, -0.5 * h), (0.5 * w, -0.5 * h), (0.5 * w, 0.5 * h), (-0.5 * w, 0.5 * h)]
        outline = []
        for i, k in enumerate(cs):
            q, a, b = Vector(base[i]), Vector(base[i - 1]), Vector(base[(i + 1) % 4])
            outline += [q + (a - q).normalized() * k, q + (b - q).normalized() * k] if k > 1e-6 else [q]
        lift = lambda q, k: Vector((q[0] * (1 + (top[0] - 1) * k) + shift[0] * k, q[1] * (1 + (top[1] - 1) * k) + shift[1] * k))
        k1 = 1.0 - c / depth
        rings = (([lift(q, 0.0) for q in outline], 0.0), ([lift(q, k1) for q in outline], depth - c), (_inset([lift(q, 1.0) for q in outline], c), depth))
        bm = self.geo.bm
        loops = [[bm.verts.new(frame @ Vector((q[0], q[1], z))) for q in ring] for ring, z in rings]
        n = len(outline)
        bm.faces.new(list(reversed(loops[0])))
        bm.faces.new(loops[2])
        for lower, upper in ((loops[0], loops[1]), (loops[1], loops[2])):
            for i in range(n):
                bm.faces.new((lower[i], lower[(i + 1) % n], upper[(i + 1) % n], upper[i]))
        self.count += 1
        faces = {"top": (frame @ Matrix.Translation((shift[0], shift[1], depth)), (w * top[0], h * top[1]))}
        for name, (i, j) in {"-y": (0, 1), "+x": (1, 2), "+y": (2, 3), "-x": (3, 0)}.items():
            b0, b1 = Vector((*base[i], 0.0)), Vector((*base[j], 0.0))
            t0, t1 = Vector((*lift(base[i], 1.0), depth)), Vector((*lift(base[j], 1.0), depth))
            up = (t0 + t1) / 2 - (b0 + b1) / 2
            normal = (b1 - b0).cross(up)
            faces[name] = (frame @ frame_at((b0 + b1 + t0 + t1) / 4, normal, up), (min((b1 - b0).length, (t1 - t0).length), up.length))
        return faces

    def clad(self, face, seed=0, cell=0.55, margin=0.05, gap=0.03, t=(0.03, 0.06), over=0.35, corner=0.05, bolts=True):
        """Applique armor over one face of a block: the face split again and again across its longer side at an
        uneven fraction until its cells are near `cell`, a plate of its own thickness on each cell, then a second
        tier (`over` of the cell count) of plates that sit over the seams where cells meet. Deterministic for a
        name, face and seed. Returns how many plates it set."""
        import random
        frame, (w, h) = face
        rng = random.Random(f"{self.name}:{seed}:{w:.3f}:{h:.3f}")
        todo, cells = [(-0.5 * w + margin, -0.5 * h + margin, 0.5 * w - margin, 0.5 * h - margin)], []
        while todo:
            x0, y0, x1, y1 = todo.pop()
            ww, hh = x1 - x0, y1 - y0
            if max(ww, hh) > cell * rng.uniform(0.9, 2.0) and max(ww, hh) > 0.3:
                f = rng.uniform(0.34, 0.66)
                todo += [(x0, y0, x0 + ww * f, y1), (x0 + ww * f, y0, x1, y1)] if ww >= hh else [(x0, y0, x1, y0 + hh * f), (x0, y0 + hh * f, x1, y1)]
            else:
                cells.append((x0, y0, x1, y1))
        before = self.count
        for x0, y0, x1, y1 in cells:
            ww, hh, th = x1 - x0 - gap, y1 - y0 - gap, rng.uniform(*t)
            if min(ww, hh) < 0.06:
                continue
            clip = tuple(corner * rng.choice((0.0, 0.0, 0.0, 0.0, 1.0, 2.2)) for _ in range(4))
            self.plate(frame @ Matrix.Translation(((x0 + x1) / 2, (y0 + y1) / 2, th)), (ww, hh), corner=clip, thickness=th, posts=False, bolts=bolts and min(ww, hh) > 0.2)
        for x0, y0, x1, y1 in rng.sample(cells, int(round(over * len(cells)))):
            ww, hh = (x1 - x0) * rng.uniform(0.5, 0.85), (y1 - y0) * rng.uniform(0.5, 0.85)
            cx = min(max(rng.choice((x0, x1)), -0.5 * w + margin + 0.5 * ww), 0.5 * w - margin - 0.5 * ww)
            cy = min(max(rng.choice((y0, y1)), -0.5 * h + margin + 0.5 * hh), 0.5 * h - margin - 0.5 * hh)
            if min(ww, hh) < 0.12:
                continue
            th = t[1] + 0.04
            self.plate(frame @ Matrix.Translation((cx, cy, th)), (ww, hh), corner=2.0 * corner, thickness=th, posts=False, bolts=bolts and min(ww, hh) > 0.2)
        return self.count - before

    def panels(self, frame, size, nx=1, ny=1, gap=0.03, **kw):
        """A face broken into nx by ny plates with `gap` between them: panel seams by construction."""
        w, h = (size[0] - (nx - 1) * gap) / nx, (size[1] - (ny - 1) * gap) / ny
        for i in range(nx):
            for j in range(ny):
                self.plate(Matrix(frame) @ Matrix.Translation(((i - (nx - 1) / 2) * (w + gap), (j - (ny - 1) / 2) * (h + gap), 0)), (w, h), **kw)

    def housing(self, centre, size, faces=("+x", "-x", "+y", "-y"), up="+z", corner=0.0, split=None, shrink=0.0, **kw):
        """Plates on the named faces of a box (host frame): centre, size (x, y, z). Each plate is its face less
        `shrink` on every side, so the box's edges stay open onto what it covers. `split` maps a face to (nx, ny)."""
        centre, axes = Vector(centre), {"+x": Vector((1, 0, 0)), "-x": Vector((-1, 0, 0)), "+y": Vector((0, 1, 0)), "-y": Vector((0, -1, 0)), "+z": Vector((0, 0, 1)), "-z": Vector((0, 0, -1))}
        frames = {}
        for face in faces:
            n = axes[face]
            u = axes[up] if abs(n.dot(axes[up])) < 0.5 else axes["+y"]
            frame = frame_at(centre + Vector((n.x * size[0], n.y * size[1], n.z * size[2])) * 0.5, n, u)
            extent = Vector(size)
            across = abs(frame.col[0].xyz.dot(extent)) if False else abs(Vector((abs(frame.col[0].x), abs(frame.col[0].y), abs(frame.col[0].z))).dot(extent))
            along = abs(Vector((abs(frame.col[1].x), abs(frame.col[1].y), abs(frame.col[1].z))).dot(extent))
            nx, ny = (split or {}).get(face, (1, 1))
            self.panels(frame, (across - 2 * shrink, along - 2 * shrink), nx, ny, corner=corner, **kw)
            frames[face] = frame
        return frames

    def cut(self, part, origin, direction, params, up=(0, 0, 1), axis=None, roll=0.0):
        """Queue a cutters-kit cutter by ray (host frame). Returns the cutter's name: after finish() it is a kit
        part parented to the plates, and its `floor` socket takes an attach."""
        name = f"{self.name}.cut{len(self.specs):02d}"
        spec = {"name": name, "part": part, "origin": list(Vector(origin)), "direction": list(Vector(direction)), "params": params, "up": list(Vector(up)), "roll": roll}
        if axis is not None:
            spec["axis"] = list(Vector(axis))
        self.specs.append(spec)
        return name

    def finish(self):
        bmesh.ops.recalc_face_normals(self.geo.bm, faces=self.geo.bm.faces[:])
        mesh = bpy.data.meshes.new(self.name)
        self.geo.bm.to_mesh(mesh)
        self.geo.bm.free()
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        assign(obj, self.mat)
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width, mod.segments, mod.limit_method, mod.angle_limit = 0.006, 1, "ANGLE", math.radians(25)
        update()
        for k in range(0, len(self.specs), 64):
            bpy.ops.brokkr_kitbash.cut_many(object_name=obj.name, cuts=json.dumps(self.specs[k:k + 64]))
        bake(obj, 20.0)
        for spec in self.specs:
            cutter = bpy.data.objects[spec["name"]]
            cutter.hide_render = cutter.hide_viewport = True
        obj.parent = self.host
        obj.matrix_parent_inverse = Matrix.Identity(4)
        if len(self.fit.bm.verts):
            self.fit.to_object(self.name + ".fittings", "gunmetal", self.host)
        print(f"PLATES {self.name}: {self.count} plates, {len(obj.data.polygons)} faces, {len(self.specs)} cutters")
        return obj


def stencil_text(name, host, frame, text, height, mat="stencil"):
    """A stencilled marking as geometry: text `height` tall, centred on a frame in the host's frame, 2 mm proud."""
    curve = bpy.data.curves.new(name, "FONT")
    curve.body, curve.size, curve.align_x, curve.align_y, curve.extrude = text, height, "CENTER", "CENTER", 0.002
    obj = bpy.data.objects.new(name, curve)
    bpy.context.scene.collection.objects.link(obj)
    curve.materials.append(MATS[mat])
    obj.parent = host
    obj.matrix_parent_inverse = Matrix.Identity(4)
    update()
    turn = host.matrix_world.to_3x3() @ Matrix(frame).to_3x3()      # stand the text upright in the world: the quarter turn whose up is highest
    k = max(range(4), key=lambda q: (turn @ (Matrix.Rotation(q * math.pi / 2, 3, "Z") @ Vector((0, 1, 0)))).z)
    obj.matrix_basis = Matrix(frame) @ Matrix.Rotation(k * math.pi / 2, 4, "Z") @ Matrix.Translation((0, 0, 0.003))
    return obj


def stage_field(samples=128, seed=7):
    """An overcast, muddy field: a grey sky, a weak low sun, wet churned ground, and a far line of dark blocks that
    turns with the camera. Returns what stage() returns, for shot() and turntable()."""
    import random
    scene = bpy.context.scene
    gpu(scene)
    scene.cycles.samples, scene.cycles.use_denoising = samples, True
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    lo, hi = bounds()
    centre, radius = (lo + hi) / 2, (hi - lo).length / 2
    world = bpy.data.worlds.new("Overcast")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.5, 0.53, 0.58, 1.0)
    world.node_tree.nodes["Background"].inputs[1].default_value = 1.15
    scene.world = world
    rig = bpy.data.objects.new("Rig", None)
    scene.collection.objects.link(rig)
    rig.location = centre
    ground_geo = Geo()
    ground_geo.box(Matrix.Translation((centre.x, centre.y, -0.5)), (radius * 400, radius * 400, 1.0))
    floor = ground_geo.to_object("Ground", "mud", None, 80.0)
    floor["stage"] = 1
    rng, far = random.Random(seed), Geo()
    for k in range(40):
        ang = math.radians(rng.uniform(20, 160))
        dist = radius * rng.uniform(70, 130)
        w, h = radius * rng.uniform(2.0, 9.0), radius * rng.uniform(0.6, 4.0)
        far.box(Matrix.Translation((dist * math.cos(ang), dist * math.sin(ang), h / 2 - centre.z)), (w, w, h))
    material("haze", (0.42, 0.45, 0.49), 0.0, 1.0)
    ruins = far.to_object("Horizon", "haze", None, 80.0)
    ruins["stage"], ruins.parent = 1, rig
    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens, cam_data.clip_end = 70.0, 5000.0
    cam = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam)
    cam.parent = rig
    scene.camera = cam
    for name, kind, energy, location, size, color in (("Sun", "AREA", 420.0, (-1.2, -1.6, 3.2), 5.0, (1.0, 0.97, 0.92)), ("Bounce", "AREA", 60.0, (2.2, -1.6, 0.5), 4.0, (0.8, 0.85, 1.0)),
                                                       ("Back", "AREA", 220.0, (1.0, 2.8, 2.2), 3.0, (0.85, 0.9, 1.0))):
        data = bpy.data.lights.new(name, kind)
        data.energy, data.color, data.size = energy * radius * radius, color, size * radius
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.parent = rig
        obj.location = Vector(location) * radius
        obj.rotation_euler = (-obj.location).to_track_quat("-Z", "Y").to_euler()
    return rig, cam, centre, radius


def reskin(mapping):
    """Swap materials scene-wide by name, e.g. the studio greys for weathered ones."""
    for obj in bpy.data.objects:
        if obj.type in {"MESH", "CURVE", "FONT"}:
            for slot in obj.material_slots:
                if slot.material and slot.material.name in mapping:
                    slot.material = MATS[mapping[slot.material.name]]


def outer(part, a, b, world=(1, 0, 0)):
    """Whichever of two of a part's sockets faces more along a world direction."""
    frames, w = sockets(part), Vector(world)
    return a if frames[a].col[2].xyz.dot(w) >= frames[b].col[2].xyz.dot(w) else b


def field_finale(name, t0, hero=(30.0, 4.0), hero_size=(2000, 2400), rear=(-150.0, 8.0), views=8):
    """Render a mech in the overcast field: two quick views under MECH_QUICK, else a hero, a rear hero and a turntable."""
    quick = os.environ.get("MECH_QUICK")
    out = Path(os.environ["MECH_OUT"]) / name
    out.mkdir(parents=True, exist_ok=True)
    print("build s", round(time.time() - t0, 1), "objects", len(bpy.data.objects), "faces", sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH"))
    rig, cam, centre, radius = stage_field(24 if quick else 96)
    if quick:
        shot(rig, cam, radius, hero[0], hero[1], out / "q_0.png", (1000, 1000))
        shot(rig, cam, radius, rear[0], rear[1], out / "q_1.png", (1000, 1000))
    else:
        bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{name}.blend"))
        shot(rig, cam, radius, hero[0], hero[1], out / f"{name}_hero.png", hero_size, margin=0.86, lens=60.0)
        shot(rig, cam, radius, rear[0], rear[1], out / f"{name}_hero_rear.png", hero_size, margin=0.86, lens=60.0)
        for k in range(views):
            shot(rig, cam, radius, k * 360.0 / views, 10.0, out / f"{name}_turn_{k:02d}.png", (1100, 1100))
    print("total s", round(time.time() - t0, 1))


def scales(prefix, host, z0, z1, n, rx, ry, a0=-40.0, a1=220.0, cols=7, overlap=0.3, flare=0.06, power=4.0, turn=0.0, y=(0.0, 0.0), thickness=0.06, mat="olive",
           crease=0.9, rim=0.022):
    """Overlapping scale plates down a limb: `n` subdivision shells between z0 and z1 of the host's axis, each
    reaching `overlap` of its own length over the next and standing `flare` proud at its lower rim, so every plate
    laps the one below like a tile and the frame shows in the gaps. rx, ry and y are (at z0, at z1). Returns the
    shell names, uncut and unfinished: recess() into them, ribs() under them, then finish(name, bevel=rim,
    segments=1) for the chamfered rim.
    Needs from the tools: nothing new to build them; to make them an action, a cage generator (wrap rings by
    params) beside brokkr_kitbash.cut_many, which today cuts a cage only after something else has made it."""
    names, step = [], (z1 - z0) / n
    lerp = lambda pair, t: pair[0] + (pair[1] - pair[0]) * t
    for k in range(n):
        top, bottom = z0 + k * step, min(z1 + (0.0 if k == n - 1 else 0.0), z0 + (k + 1 + (overlap if k < n - 1 else 0.0)) * step)
        zs = (top, top + 0.3 * (bottom - top), top + 0.72 * (bottom - top), bottom)
        lift = (0.0, 0.25 * flare, 0.7 * flare, flare)
        rings = []
        for z, up in zip(zs, lift):
            t = (z - z0) / (z1 - z0)
            rings.append(arc(lerp(rx, t) + up, lerp(ry, t) + up, a0 + turn, a1 + turn, cols, z=z, y=lerp(y, t), power=power))
        name = f"{prefix}{k}"
        shell(name, rings, host, closed=False, thickness=thickness, levels=3, mat=mat, inside=(0, lerp(y, 0.5), 0.5 * (zs[0] + zs[-1])), ring_crease={1: crease, 2: 0.4 * crease},
              col_crease={j: (crease if j in (cols // 4, cols - 1 - cols // 4) else 0.6 * crease) for j in range(1, cols - 1)})
        names.append(name)
    return names


def humanoid(cfg):
    """A two-legged, two-armed skeleton from the mech kit, posed: pelvis, two legs (hip slew, yoke, links, foot,
    rams), waist slew, chassis, and per arm a shoulder slew, an abduction hinge, an upper arm, a twist slew, an
    elbow hinge, a forearm and optionally a barrel on its flange. One axis per joint; every roll is set with
    brokkr_kitbash.aim or reach. Returns {pelvis, legs, waist, core, arms}."""
    pel = place("pelvis", "Pelvis", **cfg["pelvis"])
    legs = {}
    for side, psock in (("L", "hip_l"), ("R", "hip_r")):
        legs[side] = leg(f"Leg{side}", pel, psock, cfg["links"], cfg["rolls"][side], yaw=cfg["toe"] * (1 if side == "L" else -1), pin_r=cfg["pin_r"], hip_r=cfg["pelvis"]["ring_r"],
                         hip_h=cfg["hip_h"], yoke=cfg["yoke"], foot=cfg["foot"], bore=cfg["bore"], slew_roll=180 if side == "L" else 0, plant_z=legs["L"]["sole_z"] if legs else None,
                         foot_part=cfg.get("foot_part", "talon"))
    ring, ch = cfg["pelvis"]["top_r"], cfg["chassis"]
    waist = attach(place("slew_ring", "Waist", mat="machine", r=ring, height=cfg["waist_h"], bolts=30, teeth=90), "base", pel, "top")
    core = attach(place("chassis", "Core", ring_r=ring, **ch), "bottom", waist, "top", cfg.get("twist", 0.0))
    return dict(pelvis=pel, legs=legs, waist=waist, core=core, arms=arms_on(core, cfg))


def arms_on(core, cfg):
    """Per arm, on the chassis's side faces: a shoulder slew, an abduction hinge, an upper arm, a twist slew, an
    elbow hinge, a forearm and optionally a barrel on its flange. cfg: arm, chassis.side_r, aims, guns."""
    a, sr, arms = cfg["arm"], cfg["chassis"]["side_r"], {}
    for side, sock, sx in (("L", "left", -1), ("R", "right", 1)):
        pin_dir, upper_dir, fore_dir = cfg["aims"][side]
        sl = attach(place("slew_ring", f"Shoulder{side}", mat="machine", r=sr, height=0.47 * sr, bolts=18, teeth=60), "base", core, sock, 90)
        yk = attach(place("yoke", f"ShoulderYoke{side}", ring_r=sr, drop=a["yoke"][0], width=a["yoke"][1], depth=a["yoke"][1], pin_r=a["pin_r"]), "base", sl, "top")
        aim_roll(yk, (1, 0, 0), pin_dir)
        up = attach(place("wrist", f"UpperArm{side}", ring_r=a["twist_r"], drop=a["upper"], width=a["yoke"][1], pin_r=a["pin_r"]), "tongue", yk, "clevis")
        aim_roll(up, (0, 0, 1), upper_dir)
        tw = attach(place("slew_ring", f"Twist{side}", mat="machine", r=a["twist_r"], height=max(0.03, 0.42 * a["twist_r"]), bolts=14, teeth=44), "base", up, "face")
        ey = attach(place("yoke", f"ElbowYoke{side}", ring_r=a["twist_r"], drop=a["elbow"][0], width=a["elbow"][1], depth=a["elbow"][1], pin_r=0.9 * a["pin_r"]), "base", tw, "top")
        aim_roll(ey, (1, 0, 0), (1, 0, 0))
        gun = cfg["guns"].get(side)
        fore = attach(place("wrist", f"Forearm{side}", ring_r=gun[0] if gun else a["twist_r"] * 0.9, drop=a["fore"], width=a["elbow"][1], pin_r=0.9 * a["pin_r"]), "tongue", ey, "clevis")
        aim_roll(fore, (0, 0, 1), fore_dir)
        ram = hinge_drive(f"Elbow{side}", ey, fore, 0.8 * a["pin_r"], cfg.get("elbow", "ram"), sx)
        if cfg.get("shoulder_ram"):
            joint_ram(f"Shoulder{side}", yk, up, 0.8 * a["pin_r"])
        cannon = attach(place("barrel", f"Cannon{side}", mat="machine", r=gun[0], length=gun[1], fins=12), "mount", fore, "face") if gun else None
        arms[side] = dict(slew=sl, yoke=yk, upper=up, twist=tw, elbow=ey, fore=fore, cannon=cannon, ram=ram, sx=sx)
    return arms


# --- massing first -----------------------------------------------------------------------------------------------

def local_dir(host, world):
    """A world direction in a host's own frame."""
    update()
    return (host.matrix_world.to_3x3().inverted() @ Vector(world)).normalized()


def biped(cfg, upper=True):
    """A two-legged, two-armed skeleton whose pelvis is a mass at hip height: a saddle between the legs, each leg
    swinging on a slew ring on the saddle's side face (its roll is the hip's pitch; with cfg hip_yaw the thigh hangs from a
    swivel ring under the hip drum, kit parts hip_stub and shank, and that ring's roll is the hip's yaw), a thigh,
    a shin and a levelled foot with rams across knee and ankle, then waist slew, chassis and arms as humanoid().
    cfg: pelvis (saddle params), hip_h, links [(length, width, depth) thigh, shin], leg_aims {side: (thigh dir,
    shin dir)} in the world, pin_r, bore, foot (width, length, drop), foot_part, waist_h, chassis, twist, arm,
    aims, guns; a leg's "hip_frame" is the slew ring's seat in the pelvis's frame, z out along the hip's axis; hip_cant: degrees the hip's axis is canted, its outboard end up, so the leg stands splayed (canted_hip).
    The right leg's knee is re-solved (brokkr_kitbash.reach) so both soles stand on one plane. Without `upper` it
    stops at the waist ring: {pelvis, legs, waist}, for a mech whose upper body is not kit parts (seraph.py).
    foot_fn (a feet.py foot builder: its foot_core seats where the kit foot would, foot_args its keywords);
    oleo ({travel, hertz, damping_ratio, and optionally side, link}: each leg's shin, or that side's, is an oleo_shin). The right leg's knee is re-solved
    (brokkr_kitbash.reach; by bisection under an oleo's fork) so both soles stand on one plane."""
    sad = place("saddle", "Pelvis", **cfg["pelvis"])
    r, pin, legs = cfg["pelvis"]["ring_r"], cfg["pin_r"], {}
    (l1, w1, d1), (l2, w2, d2) = cfg["links"]
    fw, fl, fd = cfg["foot"]
    for side in ("L", "R"):
        tag, sock = f"Leg{side}", "hip_l" if side == "L" else "hip_r"
        slew = place("slew_ring", f"{tag}.HipSlew", mat="machine", r=r, height=cfg["hip_h"], bolts=20, teeth=64)
        if cfg.get("hip_cant"):
            hip_frame = canted_hip(tag, sad, sock, slew, r, cfg["hip_cant"], -1 if side == "L" else 1)
        else:
            attach(slew, "base", sad, sock, 0 if side == "L" else 180)
            hip_frame = frame_at(local_sockets(sad)[sock].translation, (-1 if side == "L" else 1, 0, 0), (0, 0, 1))
        sw, hip, swivel = cfg.get("hip_yaw"), None, None
        if sw:            # THIGH SWIVEL: the hip drum keeps a neck and a flange, a slew ring on it carries the thigh's girder; its roll is the hip's yaw
            sr, shh = sw.get("r", 0.36 * min(w1, d1)), sw.get("h", 0.12)
            drop = sw.get("drop", 1.45 * r + 0.3 * sr)
            hip = attach(place("hip_stub", f"{tag}.Hip", width=w1, ring_r=r, drop=drop, swivel_r=sr), sock, slew, "top")
            aim_roll(hip, (0, 0, 1), cfg["leg_aims"][side][0])
            swivel = attach(place("slew_ring", f"{tag}.HipYaw", mat="machine", r=sr, height=shh, bolts=16, teeth=48), "base", hip, "face", 90 if side == "L" else -90)
            th = attach(place("shank", f"{tag}.Thigh", length=l1, width=w1, depth=d1, pin_r=pin, ring_r=sr, top=drop + shh), "base", swivel, "top")
            update()
            aim_roll(th, (1, 0, 0), hip.matrix_world.col[0].xyz)
        else:
            th = attach(place("thigh", f"{tag}.Thigh", length=l1, width=w1, depth=d1, pin_r=pin, ring_r=r), sock, slew, "top")
            aim_roll(th, (0, 0, 1), cfg["leg_aims"][side][0])
        ol = cfg.get("oleo")
        if ol and ol.get("side", "LR") not in (side, "LR"):            # side "L" or "R": that leg alone; absent or "LR": both
            ol = None
        if ol:            # LOAD STRUT: the shin's lower end is an oleo; its fork carries the ankle pin where the link's clevis stood
            sh, low = oleo_shin(tag, th, (l2, w2, d2), pin, ol)
        else:
            sh = low = attach(place("link", f"{tag}.Shin", length=l2, width=w2, depth=d2, pin_r=pin), "tongue", th, "clevis")
        aim_roll(sh, (0, 0, 1), cfg["leg_aims"][side][1])
        if legs:
            want = legs["L"]["sole_z"] + fd + (cfg.get("cross_drop", 0.3) if cfg.get("ankle", "pin") == "cross" else 0.0)
            if ol:        # brokkr_kitbash.reach reads a socket of the part it rolls: the fork's clevis is found by search
                r0, miss = float(sh["kit_roll"]), lambda: sockets(low)["clevis"].translation.z - want
                lo_r, hi_r = r0 - 25.0, r0 + 25.0
                reroll(sh, lo_r)
                sign = miss()
                for _ in range(30):
                    mid = 0.5 * (lo_r + hi_r)
                    reroll(sh, mid)
                    lo_r, hi_r = (mid, hi_r) if miss() * sign > 0 else (lo_r, mid)
            else:
                bpy.ops.brokkr_kitbash.reach(object_name=sh.name, socket="clevis", height=want, direction_x=0.0, direction_y=0.0, direction_z=1.0)
            update()
            print(f"PLANT {tag}: knee {float(sh['kit_roll']):.1f}, miss {abs(sockets(low)['clevis'].translation.z - want):.5f}")
        feet_fn = cfg.get("foot_fn")          # a feet.py foot: its foot_core seats where the kit's feet do, its toes hang from it
        made = feet_fn(f"{tag}.Foot", None, width=fw, length=fl, drop=fd, pin_r=pin, **cfg.get("foot_args", {})) if feet_fn else None
        ft = made.core if made else place(cfg.get("foot_part", "talon"), f"{tag}.Foot", width=fw, length=fl, drop=fd, pin_r=pin)
        sx, cross = (-1 if side == "L" else 1), None
        if cfg.get("ankle", "pin") == "cross":
            cross = ankle_cross(tag, low, ft, cfg.get("cross_drop", 0.3), pin, sx, cfg.get("ankle_drive", "geared") == "geared")
        else:
            attach(ft, "tongue", low, "clevis")
            level_foot(ft)
        if made:
            made.done()
        update()
        rams = hinge_drive(f"{tag}.Knee", th, sh, cfg["bore"], cfg.get("knee", "ram"), sx)
        if cross is None:
            rams += hinge_drive(f"{tag}.Ankle", sh, ft, 0.7 * cfg["bore"], cfg.get("ankle_drive", "ram"), sx)
        legs[side] = {"slew": slew, "hip_frame": tuple(tuple(row) for row in hip_frame),      # rows, not a Matrix: walk_build writes the body as JSON
                       "hip": hip or th, "swivel": swivel, "links": [th, sh], "foot": ft, "cross": cross, "sole_z": (ft.matrix_world @ Vector((0, 0, fd))).z, "rams": rams,
                      "feet": made, "oleo": low if ol else None}
    ring = cfg["pelvis"]["top_r"]
    waist = attach(place("slew_ring", "Waist", mat="machine", r=ring, height=cfg["waist_h"], bolts=30, teeth=90), "base", sad, "top")
    if not upper:
        return dict(pelvis=sad, legs=legs, waist=waist)
    core = attach(place("chassis", "Core", ring_r=ring, **cfg["chassis"]), "bottom", waist, "top", cfg.get("twist", 0.0))
    return dict(pelvis=sad, legs=legs, waist=waist, core=core, arms=arms_on(core, cfg))


def canted_hip(tag, saddle, sock, slew, r, cant, sx):
    """CANTED HIP: the leg's splay, fixed. The hip's slew ring stands on a wedge collar on the pelvis's side face, its
    axis tipped `cant` degrees, outboard end up, so the thigh, which hangs square to that axis, leans outboard by
    the same angle at every pitch. Still one axis a hip: there is no abduction joint, and a stride swings the foot in
    a plane tilted by the cant. The ring's lower edge stays on the face; the wedge fills what opens above it. The
    ring is seated loose (the kit's flange sockets face along an axis)."""
    c, rf = math.radians(cant), 1.3 * r
    face = local_sockets(saddle)[sock].translation
    normal = Vector((sx * math.cos(c), 0, math.sin(c)))
    centre = face + Vector((sx * rf * math.sin(c), 0, 0))
    frame = frame_at(centre, normal, (0, 0, 1))
    seat_loose(slew, "base", saddle, frame, 0 if sx < 0 else 180)
    ring = [frame @ Vector((rf * math.cos(a), rf * math.sin(a), 0)) for a in (math.tau * k / 32 for k in range(32))]
    wedge = Geo()
    wedge.hull(ring + [Vector((face.x, p.y, p.z)) for p in ring])
    wedge.to_object(f"{tag}.HipWedge", "machine", saddle)
    return frame


def oleo_shin(tag, thigh, dims, pin, ol):
    """LOAD STRUT, an aircraft oleo in the shin: kit parts strut_shin (the girder, its lower end a cylinder), oleo_piston
    (in the cylinder's bore on the kit's prismatic joint) and oleo_fork (bolted under the piston, carrying the ankle pin
    where a link's clevis would stand at full extension). ol: travel (metres), hertz, damping_ratio, and optionally
    bore_r, drop (the fork's), link ({a: (y, z) of the upper pin in the shin's frame, b: (y, z) of the lower pin in the
    fork's, size: the links' section in bores, arm: each arm over the pins' extended distance, lug: a bracket that deep
    back to the armour}: torque links that stand on the armour's face, where a strut under armour shows them). The slide's joint record carries the travel as limits [0, travel] (0: closed; it is
    built fully extended), the mechanism label `oleo` and the compliance block: what the walk solves the settle
    from. Returns (shin, fork)."""
    l2, w2, d2 = dims
    travel = ol["travel"]
    bore = ol.get("bore_r", 0.2 * min(w2, d2))
    drop = ol.get("drop", 0.75 * d2)
    closed = 0.9 * bore                                  # chrome left showing with the strut bottomed
    sh = attach(place("strut_shin", f"{tag}.Shin", length=l2, width=w2, depth=d2, pin_r=pin, reach=travel + closed + drop, bore_r=bore), "tongue", thigh, "clevis")
    rod = attach(place("oleo_piston", f"{tag}.Oleo", mat="steel", rod_r=bore, length=closed, inside=min(0.28 * (l2 - travel - closed - drop), 1.9)), "piston", sh, "bore")
    fork = attach(place("oleo_fork", f"{tag}.OleoFork", mat="machine", width=w2, depth=d2, drop=drop, pin_r=pin, rod_r=bore), "top", rod, "foot")
    bpy.ops.brokkr_kitbash.joint(object_name=rod.name, record=json.dumps({"limits": [0.0, travel], "mechanism": "oleo", "compliance": {"hertz": ol["hertz"], "damping_ratio": ol["damping_ratio"]}}))
    bpy.ops.brokkr_kitbash.slide(object_name=rod.name, slide=travel)
    update()
    # the torque links: two arms pinned to the gland's lugs and the fork's, meeting at an apex pin ahead of the strut. They
    # keep the fork from turning in the cylinder, and they fold as it strokes. Each is raw geometry on its own lug, and
    # the pair is a record (scene["mech_scissors"]) the rig solves: the apex stands where the two arms' lengths meet.
    G = l2 - (travel + closed + drop)
    lk = ol.get("link") or {}                                          # where the links' pins stand and how heavy they are drawn: on the armour's face when the strut is under armour
    k = lk.get("size", 1.0)
    a = Vector((0, lk["a"][0], lk["a"][1])) if "a" in lk else Vector((0, 3.2 * bore, G - bore))                     # the upper pin, in the shin's frame
    b = Vector((0, lk["b"][0], lk["b"][1])) if "b" in lk else Vector((0, 0.4 * d2 + 1.6 * bore, 0.3 * drop))        # the lower pin, in the fork's
    aw, bw = sh.matrix_world @ a, fork.matrix_world @ b
    closed_gap = (bw - aw).length - travel                             # the pins' distance with the strut closed: the arms must still meet there
    arm = lk.get("arm", 0.62) * (bw - aw).length
    out = (sh.matrix_world.to_3x3() @ Vector((0, 1, 0))).normalized()
    u = (bw - aw).normalized()
    apex = (aw + bw) / 2 + (out - u * out.dot(u)).normalized() * math.sqrt(arm ** 2 - ((bw - aw).length / 2) ** 2)
    made = []
    kb = k * bore
    for key, host, pin, gap in (("TorqueUp", sh, aw, 1.0), ("TorqueLow", fork, bw, 0.62)):
        inv = host.matrix_world.inverted()
        p, c = inv @ pin, inv @ apex
        frame = frame_at(p, c - p, (1, 0, 0))
        geo = Geo()
        for sx in (-1, 1):                                               # two side plates (the lower pair inside the upper), a web between them
            geo.box(frame @ Matrix.Translation((0, sx * 0.62 * gap * kb, 0.5 * arm)), (0.5 * kb, 0.22 * kb, arm + 0.5 * kb))
        geo.box(frame @ Matrix.Translation((0, 0, 0.5 * arm)), (0.16 * kb, 1.24 * gap * kb, 0.5 * arm))
        geo.cylinder(frame @ Matrix.Rotation(math.pi / 2, 4, "X"), 0.3 * kb, 1.9 * kb, 16)
        if key == "TorqueUp":
            geo.cylinder(frame @ Matrix.Translation((0, 0, arm)) @ Matrix.Rotation(math.pi / 2, 4, "X"), 0.26 * kb, 1.7 * kb, 16)
        made.append(geo.to_object(f"{tag}.{key}", "hazard", host))               # hazard paint: the links are what shows the stroke
        if lk.get("lug"):                                                # a bracket from the pin back to the armour it stands on: two ears and a foot
            ears = Geo()
            for sx in (-1, 1):
                ears.box(Matrix.Translation(p + Vector((sx * 1.05 * kb, -0.5 * lk["lug"], 0))), (0.3 * kb, lk["lug"] + 0.7 * kb, 0.9 * kb))
            ears.box(Matrix.Translation(p + Vector((0, -lk["lug"], 0))), (2.6 * kb, 0.3 * kb, 1.5 * kb))
            ears.to_object(f"{tag}.{key}Lug", "gunmetal", host)
    print(f"TORQUE {tag}: pins {(bw - aw).length:.3f} m apart extended, {closed_gap:.3f} closed; arms {arm:.3f} m, drawn at {k:g} bores")
    rows = json.loads(bpy.context.scene.get("mech_scissors", "[]"))
    rows.append(dict(name=f"{tag}.Torque", upper=made[0].name, lower=made[1].name, a=[sh.name, list(a)], b=[fork.name, list(b)], out=[sh.name, [0, 1, 0]], arm=arm))
    bpy.context.scene["mech_scissors"] = json.dumps(rows)
    return sh, fork


# --- joint designs: one axis each, each a helper -------------------------------------------------------------------

TWIN = {sfx: {kind: {"front": tuple(n + sfx for n in v["front"]), "back": tuple(n + sfx for n in v["back"])} for kind, v in SIDE_SOCKETS.items() if kind in ("link", "thigh", "shank", "talon", "foot", "trident", "foot_core", "strut_shin")}
        for sfx in ("_l", "_r")}


def twin_rams(tag, a, b, bore, hub=None):
    """RAM HINGE, TWIN: two rams side by side across the hinge that pins b in a's clevis, each on its own pair of
    the parts' twin seats (front_a_l with front_a_l and so on), as a walker's lower leg carries them. Each is
    joint_ram()'s search on one side's seats. Returns the rams that fitted."""
    return [r for r in (joint_ram(f"{tag}.L", a, b, bore, hub, TWIN["_l"]), joint_ram(f"{tag}.R", a, b, bore, hub, TWIN["_r"])) if r is not None]


def geared_hinge(tag, a, r, sx=1, t=None, motor=1.0, roll=0.0):
    """GEARED HINGE: no ram. A rotary actuator (kit part `drive`) on the outer hub of a's clevis turns the pin, a
    bearing cover closes the inner hub. `sx` is the world side (+1 is +x) the drive faces. Returns [drive, cover]."""
    t = t or 0.6 * r
    out_s, in_s = outer(a, "hub_l", "hub_r", (sx, 0, 0)), outer(a, "hub_l", "hub_r", (-sx, 0, 0))
    drive = seat_on(place("drive", f"{tag}.Drive", mat="machine", r=r, t=t, motor=motor), "mount", a, out_s, roll)
    cover = seat_on(place("bearing", f"{tag}.Cover", mat="machine", r=0.85 * r, t=0.4 * t, bolts=10), "mount", a, in_s)
    return [drive, cover]


def hinge_drive(tag, a, b, bore, design, sx=1):
    """What moves a pin hinge, by design name: "ram" (one ram on the side that clears), "twin" (two side by side),
    "geared" (a rotary drive on the hub), "none"."""
    if design == "ram":
        return [r for r in (joint_ram(tag, a, b, bore),) if r is not None]
    if design == "twin":
        return twin_rams(tag, a, b, bore)
    if design == "geared":
        return geared_hinge(tag, a, 4.2 * bore, sx)
    return []


def ankle_cross(tag, shin, foot, drop, pin_r, sx=1, drive=True):
    """CROSS ANKLE: two axes, one at a time. A spider (kit part `cross`) swings fore and aft on the shin's pin and
    carries the foot on a second pin along the foot's length, so the sole can roll to a side slope. Both are aimed
    level (brokkr_kitbash.aim). A drive on the cross's outer side turns the pitch. Returns the cross."""
    width = float(json.loads(shin["kit_params"])["width"])
    cross = attach(place("cross", f"{tag}.Cross", mat="machine", drop=drop, width=0.8 * width, pin_r=pin_r), "tongue", shin, "clevis")
    aim_roll(cross, (0, 0, 1), (0, 0, -1))
    attach(foot, "tongue_roll", cross, "clevis")
    aim_roll(foot, (0, 0, 1), (0, 0, -1))
    if drive:
        seat_on(place("drive", f"{tag}.AnkleDrive", mat="machine", r=0.55 * drop, t=0.5 * drop, motor=0.8), "mount", cross, outer(cross, "side_l", "side_r", (sx, 0, 0)), 180)
    return cross


def hip_bearing(tag, saddle, thigh, sx, r, drives=2, proud=0.0):
    """SIDE-BEARING HIP: the leg hangs on a slew ring on the pelvis's side (biped() builds that); this dresses it as
    the concepts do: a large stepped bearing cover on the thigh drum's outer face and `drives` actuator housings on
    the pelvis beside the ring, front and back, their motors pointing in. Returns the cover and drives."""
    face = local_sockets(thigh)["hip_r" if sx < 0 else "hip_l"]
    cover = seat_loose(place("bearing", f"{tag}.HipCover", mat="machine", r=1.25 * r, t=0.36 * r, bolts=16), "mount", thigh, face @ Matrix.Translation((0, 0, proud)))
    if proud:
        Geo().cylinder(face @ Matrix.Translation((0, 0, 0.5 * proud)), 1.1 * r, proud, 48).to_object(f"{tag}.HipSpacer", "machine", thigh)
    params = json.loads(saddle["kit_params"])
    span, depth = float(params["span"]), float(params["depth"])
    out = [cover]
    for k, sy in enumerate((1, -1)[:drives]):
        frame = frame_at((sx * (0.5 * span - 0.6 * r), sy * 0.5 * depth, 0.0), (0, sy, 0), (-sx, 0, 0))
        out.append(seat_loose(place("drive", f"{tag}.HipDrive{k}", mat="machine", r=0.5 * r, t=0.45 * r, motor=1.2), "mount", saddle, frame))
    return out


def waist_drives(waist, saddle, top_r, count=2):
    """SLEW WAIST: the torso turns on the waist slew ring; `count` pinion drives stand on the pelvis round it, behind."""
    params = json.loads(saddle["kit_params"])
    z, out = 0.5 * float(params["height"]), []
    for k in range(count):
        ang = math.radians(-90 + (k - (count - 1) / 2) * 50)
        frame = frame_at((1.72 * top_r * math.cos(ang), 1.72 * top_r * math.sin(ang), z - 0.05), (0, 0, 1), (-math.cos(ang), -math.sin(ang), 0))
        out.append(seat_loose(place("drive", f"WaistDrive{k}", mat="machine", r=0.3 * top_r, t=0.3 * top_r, motor=0.9), "mount", saddle, frame))
    return out


def gaiter(name, host, a, b, r, rings=6, swell=0.14, mat="rubber"):
    """A bellows over a joint: `rings` convolutions between two points of the host's frame, radius r swelling by
    `swell`. A ribbed protector over an elbow, a neck or a waist; rigid here, it does not follow a pose."""
    a, b = Vector(a), Vector(b)
    axis = (b - a).normalized()
    frame = frame_at(a, axis)
    geo, n = Geo(), rings * 2
    prev = None
    for k in range(n + 1):
        rr = r * (1.0 + (swell if k % 2 else 0.0))
        ring = [geo.bm.verts.new(frame @ Vector((rr * math.cos(2 * math.pi * j / 28), rr * math.sin(2 * math.pi * j / 28), (b - a).length * k / n))) for j in range(28)]
        if prev:
            for j in range(28):
                geo.bm.faces.new((prev[j], prev[(j + 1) % 28], ring[(j + 1) % 28], ring[j]))
        else:
            geo.bm.faces.new(list(reversed(ring)))
        prev = ring
    geo.bm.faces.new(prev)
    return geo.to_object(name, mat, host, 50.0)


def pod(name, rings, host, cap=0.45, levels=2, mat="khaki", **kw):
    """A closed armor mass for organic hulls, where shell() is an open plate: a loft of closed rings whose two ends
    are drawn in to `cap` of the end ring and filled, so no edge is open and nothing shows hollow. Cut and finish
    it as a shell; it has no thickness, so a recess states its depth."""
    def drawn(ring, toward):
        c = sum((Vector(q) for q in ring), Vector()) / len(ring)
        t = sum((Vector(q) for q in toward), Vector()) / len(toward)
        return [c + (Vector(q) - c) * cap + (c - t) * 0.12 for q in ring]
    rings = [drawn(rings[0], rings[1])] + [list(r) for r in rings] + [drawn(rings[-1], rings[-2])]
    kw["ring_crease"] = {k + 1: v for k, v in (kw.get("ring_crease") or {}).items()}
    return shell(name, rings, host, closed=True, thickness=0.0, levels=levels, mat=mat, capped=True, **kw)


def silhouette(rig, cam, radius, azimuth, elevation, path, size, margin=0.95, lens=70.0, eye=None, solved=None, box=None):
    """The same view as shot(), as a mask: the mech's alpha on a transparent film, the stage hidden, one sample."""
    scene = bpy.context.scene
    hidden = [o for o in scene.objects if o.get("stage") and not o.hide_render]
    keep = scene.cycles.samples, scene.cycles.use_denoising, scene.render.film_transparent, scene.render.image_settings.color_mode
    for o in hidden:
        o.hide_render = True
    scene.cycles.samples, scene.cycles.use_denoising, scene.render.film_transparent = 1, False, True
    scene.render.image_settings.color_mode = "RGBA"
    shot(rig, cam, radius, azimuth, elevation, path, size, margin, lens, eye=eye, solved=solved, box=box)
    scene.cycles.samples, scene.cycles.use_denoising, scene.render.film_transparent, scene.render.image_settings.color_mode = keep
    for o in hidden:
        o.hide_render = False


def part_mask(rig, cam, radius, azimuth, elevation, path, size, keep, occluded=False, **view):
    """silhouette() of some objects only: `keep` is a test on an object's name. With `occluded` the others stay in
    the view as holdouts, so the mask is what of the part the view shows past its neighbours; without, they are
    hidden and the mask is the part's whole outline. compare.py scores it against the crop's traced mask."""
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.get("stage") and not o.hide_render]
    others = [o for o in meshes if not keep(o.name)]
    if len(others) == len(meshes):
        raise SystemExit(f"part_mask {path}: no object is kept")
    for o in others:
        if occluded:
            o.is_holdout = True
        else:
            o.hide_render = True
    silhouette(rig, cam, radius, azimuth, elevation, path, size, **view)
    for o in others:
        o.is_holdout, o.hide_render = False, False


def closeup(rig, cam, target, span, azimuth, elevation, path, size=(1000, 1000), lens=70.0):
    """shot() at one place: the rig moved to a world point, the frame fitted to a sphere of radius `span` round it."""
    keep = rig.location.copy()
    rig.location = Vector(target)
    shot(rig, cam, span, azimuth, elevation, path, size, margin=1.0, lens=lens)
    rig.location = keep


def project(cam, points, size):
    """World points in the pixels of the view the camera was last set for."""
    from bpy_extras.object_utils import world_to_camera_view
    update()
    out = {}
    for k, p in points.items():
        c = world_to_camera_view(bpy.context.scene, cam, Vector(p))
        out[k] = [round(c.x * size[0], 1), round((1.0 - c.y) * size[1], 1)]
    return out


def built_edges(solved, keep=None, angle=18.0):
    """The edges a solved camera (camsolve) sees on the build as it stands, evaluated modifiers and all: creases
    (two faces meeting at more than `angle` degrees, one of them toward the camera), contours (one face toward the
    camera, the other away) and open borders, each kept where two of three points along it are not hidden behind
    anything. Returns [{"object", "kind", "seg": [u0, v0, u1, v1]}] in the sheet's pixels, the camera's unit: the
    same pixels a line traced on the concept is in. `keep` is a test on an object's name. This is what a flow-line
    score reads: the built geometry, not a line carried over from the concept."""
    import camsolve
    import numpy as np
    scene, dg = bpy.context.scene, bpy.context.evaluated_depsgraph_get()
    eye, out, cos_a = np.array(solved["C"]), [], math.cos(math.radians(angle))
    for obj in scene.objects:
        if obj.type != "MESH" or obj.get("stage") or obj.hide_render or (keep and not keep(obj.name)):
            continue
        ev = obj.evaluated_get(dg)
        me = ev.to_mesh()
        nv, ne, nl, nf = len(me.vertices), len(me.edges), len(me.loops), len(me.polygons)
        if not nf:
            ev.to_mesh_clear()
            continue
        co, ends, loop_edge, totals, normal, centre = np.empty(nv * 3), np.empty(ne * 2, np.int32), np.empty(nl, np.int32), np.empty(nf, np.int32), np.empty(nf * 3), np.empty(nf * 3)
        me.vertices.foreach_get("co", co)
        me.edges.foreach_get("vertices", ends)
        me.loops.foreach_get("edge_index", loop_edge)
        me.polygons.foreach_get("loop_total", totals)
        me.polygons.foreach_get("normal", normal)
        me.polygons.foreach_get("center", centre)
        ev.to_mesh_clear()
        world = np.array(obj.matrix_world)
        turn = np.linalg.inv(world[:3, :3]).T
        co, centre = co.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3], centre.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3]
        normal = normal.reshape(-1, 3) @ turn.T
        normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]
        loop_face = np.repeat(np.arange(nf), totals)
        order = np.argsort(loop_edge, kind="stable")
        faces, count = loop_face[order], np.bincount(loop_edge, minlength=ne)
        first = np.searchsorted(loop_edge[order], np.arange(ne))
        two = count == 2
        f0, f1 = faces[np.minimum(first, nl - 1)], faces[np.minimum(first + 1, nl - 1)]
        toward = ((eye - centre) * normal).sum(1) > 0
        crease = two & ((normal[f0] * normal[f1]).sum(1) < cos_a) & (toward[f0] | toward[f1])
        contour = two & (toward[f0] != toward[f1])
        ends = ends.reshape(-1, 2)
        for k in np.nonzero(crease | contour | (count == 1))[0]:
            a, b = co[ends[k, 0]], co[ends[k, 1]]
            seen = 0
            for t in (0.2, 0.5, 0.8):
                p = a + t * (b - a)
                d = float(np.linalg.norm(p - eye))
                seen += not scene.ray_cast(dg, Vector(eye), Vector((p - eye) / d), distance=d - 0.03)[0]
            if seen >= 2:
                (u0, v0), (u1, v1) = camsolve.project(solved, [a, b])
                out.append({"object": obj.name, "kind": "contour" if contour[k] else "crease" if crease[k] else "border", "seg": [round(float(v), 2) for v in (u0, v0, u1, v1)]})
    return out


def preview(rig, cam, solved, path, width=1050, box=None):
    """A solved view (camsolve) by Workbench on a transparent film, the stage hidden: seconds, not minutes. The
    picture's alpha is the build's silhouette in that view; its pixels are the sheet's (solved_view). For fitting
    rounds between full renders (field_views under MECH_PREVIEW)."""
    scene = bpy.context.scene
    hidden = [o for o in scene.objects if o.get("stage") and not o.hide_render]
    keep = scene.render.engine, scene.render.film_transparent, scene.render.image_settings.color_mode
    for o in hidden:
        o.hide_render = True
    scene.render.engine, scene.render.film_transparent, scene.render.image_settings.color_mode = "BLENDER_WORKBENCH", True, "RGBA"
    shading = scene.display.shading
    shading.light, shading.color_type, shading.show_cavity, shading.show_shadows = "STUDIO", "MATERIAL", True, False
    shading.cavity_type, shading.show_object_outline = "BOTH", False
    look = scene.view_settings.view_transform, scene.view_settings.look, scene.view_settings.exposure
    scene.view_settings.look, scene.view_settings.view_transform, scene.view_settings.exposure = "None", "Standard", 1.2
    solved_view(rig, cam, solved, width, box)
    scene.render.filepath = str(path)
    scene.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)
    scene.view_settings.view_transform, scene.view_settings.look, scene.view_settings.exposure = look
    scene.render.engine, scene.render.film_transparent, scene.render.image_settings.color_mode = keep
    for o in hidden:
        o.hide_render = False
    print("PREVIEW", path, flush=True)


def tops(n=8):
    """The n highest objects of the build and the n widest, by their evaluated bounds: what sets its height and width."""
    update()
    rows = []
    for o in bpy.context.scene.objects:
        if o.type == "MESH" and not o.get("stage") and not o.hide_render:
            lo, hi = bounds([o])
            rows.append((o.name, hi.z, max(abs(lo.x), abs(hi.x))))
    print("TOPS " + ", ".join(f"{k} {z:.2f}" for k, z, _ in sorted(rows, key=lambda r: -r[1])[:n]), flush=True)
    print("WIDEST " + ", ".join(f"{k} {x:.2f}" for k, _, x in sorted(rows, key=lambda r: -r[2])[:n]), flush=True)


def field_views(name, t0, hero=(30.0, 3.0), rear=(180.0, 6.0), hero_size=(2000, 2400), samples=96, turns=(), closeups=(), joints=None, hero_cam=None, rear_cam=None, masks=None, solve=False, frames=None):
    """The finale. Under MECH_QUICK: hero and rear at 24 samples and 1000 px. Else the .blend, hero and rear
    at `samples`, and any `turns` azimuths. `closeups` are (tag, object, point in its frame, span, azimuth,
    elevation): joint close-ups, <name>_joint_<tag>.png. Always: silhouette masks of the hero, rear and straight-front views
    (<name>_sil_hero.png, _sil_rear.png, _sil_front.png), for compare.py. `hero_cam` and `rear_cam` are shot()'s
    lens, eye and margin for those views. `joints` (joint_points()) are written, projected into the hero and rear masks' pixels, to
    <name>_skeleton.json for the proportions sheet. `masks` is {tag: a test on an object's name}: part_mask() of those
    objects in the hero view, at the hero render's size, occluded by the rest.
    With `solve` (and `joints`) the hero and rear cameras are solved from the concept's marked joints against the
    build's (camsolve.views) and written to <name>_cameras.json: masks and renders of those two views then stand at
    the solved cameras, their frames the views' boxes on the sheet, hero_size[0] wide; and <name>_edges_hero.json,
    <name>_edges_rear.json hold built_edges() at each. `frames` is {component: its frame in the world}, written to
    <name>_frames.json for part_bench (a part alone, where it stands, at the solved camera) and fitshell.
    MECH_SKELETON_ONLY stops after the masks; MECH_HERO_ONLY after the hero render."""
    quick = os.environ.get("MECH_QUICK")
    out = Path(os.environ["MECH_OUT"]) / name
    assert out.is_absolute()
    out.mkdir(parents=True, exist_ok=True)
    print("build s", round(time.time() - t0, 1), "objects", len(bpy.data.objects), "faces", sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH"))
    shells_sound()
    rig, cam, centre, radius = stage_field(24 if quick else samples)
    size = (1000, 1200) if quick else hero_size
    cams = {"hero": {"lens": 60.0, "margin": 0.86, **(hero_cam or {})}, "rear": {"lens": 60.0, "margin": 0.86, **(rear_cam or {})}, "front": dict(lens=60.0, margin=0.86)}
    views = {}
    if frames:
        (out / f"{name}_frames.json").write_text(json.dumps({k: [list(row) for row in Matrix(v)] for k, v in frames.items()}), encoding="utf-8")
    if solve and joints:
        import camsolve
        solved = camsolve.views(name, {k: list(v) for k, v in joints.items()})
        (out / f"{name}_cameras.json").write_text(json.dumps(solved, indent=1), encoding="utf-8")
        for tag, c in solved.items():
            print("\n".join(camsolve.report(tag, c)), flush=True)
            cams[tag]["solved"] = c
    if os.environ.get("MECH_PREVIEW") and solve and joints:   # a fitting round: the two solved views by Workbench, the hero's built edges, the skeleton; no Cycles
        tops()
        for tag, c in solved.items():
            preview(rig, cam, c, out / f"pv_{tag}.png")
            views[tag] = {"size": [bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y]}
            views[tag]["joints"] = project(cam, joints, views[tag]["size"])
            if tag in os.environ["MECH_PREVIEW"]:               # MECH_PREVIEW=hero: that view's built edges too (a minute or more)
                (out / f"{name}_edges_{tag}.json").write_text(json.dumps(built_edges(c)), encoding="utf-8")
        (out / f"{name}_skeleton.json").write_text(json.dumps({"views": views, "world": {k: [round(c, 3) for c in v] for k, v in joints.items()}}, indent=1), encoding="utf-8")
        print("preview s", round(time.time() - t0, 1), flush=True)
        return
    for tag, (az, el) in (("hero", hero), ("rear", rear), ("front", (0.0, 3.0))):
        silhouette(rig, cam, radius, az, el, out / f"{name}_sil_{tag}.png", (1000, 1200), **cams[tag])
        mask_size = [bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y]
        if joints:
            views[tag] = {"size": mask_size, "joints": project(cam, joints, mask_size)}
        if "solved" in cams[tag]:
            (out / f"{name}_edges_{tag}.json").write_text(json.dumps(built_edges(cams[tag]["solved"])), encoding="utf-8")
    if joints:
        (out / f"{name}_skeleton.json").write_text(json.dumps({"views": views, "world": {k: [round(c, 3) for c in v] for k, v in joints.items()}}, indent=1), encoding="utf-8")
    for tag, keep in (masks or {}).items():  # what the hero view shows of a part, past its neighbours: <name>_vis_<tag>.png
        part_mask(rig, cam, radius, hero[0], hero[1], out / f"{name}_vis_{tag}.png", size, keep, occluded=True, **cams["hero"])
    if os.environ.get("MECH_SKELETON_ONLY"):
        return
    if not quick:
        bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{name}.blend"))
    stem = "q" if quick else name
    shot(rig, cam, radius, hero[0], hero[1], out / f"{stem}_hero.png", size, **cams["hero"])
    if os.environ.get("MECH_HERO_ONLY"):
        return
    shot(rig, cam, radius, rear[0], rear[1], out / f"{stem}_hero_rear.png", size, **cams["rear"])
    update()
    for tag, obj, local, span, az, el in closeups:
        closeup(rig, cam, obj.matrix_world @ Vector(local), span, az, el, out / f"{stem}_joint_{tag}.png", size=(700, 700) if quick else (1000, 1000))
    for az in (() if quick else turns):
        shot(rig, cam, radius, az, 10.0, out / f"{name}_turn_{int(az) % 360:03d}.png", (1100, 1100))
    print("total s", round(time.time() - t0, 1))


def foot_blocks(name, foot, dims, toes=((-0.5, -15, 0.0), (0.0, 0, 0.14), (0.5, 15, 0.0)), heels=(-160, 160), scale=1.0, **plates):
    """A wide, layered, splayed foot over a kit foot: a tapered ankle mass on the sole, per toe (x, yaw degrees,
    extra reach) a wedge and a lower tip set along its own splay, two heel wedges splayed back, a roller on each
    side. dims is the kit foot's (width, length, drop); `scale` sizes the masses against 1.3 m of foot width.
    Returns (plates, faces to clad: the ankle mass's front and each toe's top); the caller clads and finishes."""
    fw, fl, fd = dims
    k = scale * fw / 1.3
    ft = Plates(name, foot, **plates)
    down, faces = (0, 0, -1), []
    base = ft.block(frame_at((0, 0.0, fd), down, (0, 1, 0)), (1.5 * k, 1.15 * k), min(0.56 * k, 0.8 * fd), corner=0.16 * k, top=(0.78, 0.72))
    faces.append(base["+y"])
    for x, yaw, reach in toes:
        a = math.radians(yaw)
        along, root = Vector((math.sin(a), math.cos(a), 0)), Vector((x * k, 0.3 * k, fd))
        toe = ft.block(frame_at(root + along * (0.58 + reach) * k, down, along), (0.54 * k, 0.96 * k), 0.5 * k, corner=0.08 * k, top=(0.84, 0.72), shift=(0, -0.1 * k))
        ft.block(frame_at(root + along * (1.2 + reach) * k, down, along), (0.46 * k, 0.4 * k), 0.3 * k, corner=0.06 * k, top=(0.82, 0.6), shift=(0, -0.04 * k))
        faces.append(toe["top"])
    for j, yaw in enumerate(heels):
        a, s = math.radians(yaw), (-1 if yaw < 0 else 1)
        along = Vector((math.sin(a), math.cos(a), 0))
        ft.block(frame_at(Vector((0.4 * s * k, -0.25 * k, fd)) + along * 0.45 * k, down, along), (0.52 * k, 0.7 * k), 0.42 * k, corner=0.08 * k, top=(0.82, 0.62), shift=(0, -0.06 * k))
        seat_loose(place("bearing", f"{name}.Roller{j}", mat="machine", r=0.28 * k, t=0.12 * k, bolts=8), "mount", foot, frame_at((0.78 * s * k, 0.02, fd - 0.35 * k), (s, 0, 0), (0, 1, 0)))
    return ft, faces


# --- round 5: the proportion skeleton, and a mechanism per joint class ---------------------------------------------

def joint_points(body):
    """World positions of a biped()'s joints, named as skeleton.py names them (hip_l is the mech's left hip)."""
    update()
    out = {"waist": body["waist"].matrix_world.translation.copy()}
    for side, leg in body["legs"].items():
        s, (th, sh) = side.lower(), leg["links"]
        out[f"hip_{s}"] = th.matrix_world.translation.copy()
        out[f"knee_{s}"] = sockets(th)["clevis"].translation
        out[f"ankle_{s}"] = sockets(body["legs"][side].get("oleo") or sh)["clevis"].translation
    for side, arm in body["arms"].items():
        s = side.lower()
        out[f"shoulder_{s}"] = sockets(arm["yoke"])["clevis"].translation
        out[f"elbow_{s}"] = sockets(arm["elbow"])["clevis"].translation
        out[f"wrist_{s}"] = sockets(arm["fore"])["face"].translation
    return out


def lay(sk, cfg, hull_top, depth, elbow_y, splay=1.0, cant=False):
    """A biped() cfg laid on a solved skeleton (skeleton.solve): link lengths, the feet's drop, the pelvis's span
    and height, the chassis's width, height and shoulder line, the upper arm's length and the leg and upper-arm
    aims are derived; widths, radii and the pose in depth stay the caller's. `hull_top` is the chassis's top in
    metres (the skeleton's height is the figure's, radiators and all). `depth` is {side: (knee, ankle)}: how far
    each stands in front of the hip axis; the links take the left leg's lengths and the right is re-solved by
    biped(). `elbow_y` is {side: the elbow's depth}. The legs have no splay joint, so they stand between the hip's
    half-span (`splay` 0) and the mean of the hip's, knee's and ankle's (`splay` 1). With `cant` they stand splayed on
    canted hips instead (canted_hip): the cant is the lean of the line through the skeleton's knee and ankle, and the
    hip stands where that line meets the hip's height. Returns cfg, changed."""
    J = sk["joints"]
    hip, knee, ankle, sh, el, waist = (Vector(J[k]) for k in ("hip", "knee", "ankle", "shoulder", "elbow", "waist"))
    (_, w1, d1), (_, w2, d2) = cfg["links"]
    ky, ay = depth["L"]
    cfg["links"] = [(math.hypot(hip.y - knee.y, ky), w1, d1), (math.hypot(knee.y - ankle.y, ky - ay), w2, d2)]
    cfg["foot"] = (cfg["foot"][0], cfg["foot"][1], ankle.y)
    cfg["leg_aims"] = {side: ((0, k, knee.y - hip.y), (0, a - k, ankle.y - knee.y)) for side, (k, a) in depth.items()}
    leg_x = hip.x + splay * ((hip.x + knee.x + ankle.x) / 3 - hip.x)
    if cant:
        lean = (ankle.x - knee.x) / (knee.y - ankle.y)
        cfg["hip_cant"] = math.degrees(math.atan(lean))
        leg_x = knee.x - lean * (hip.y - knee.y)
        k = 1 / math.cos(math.atan(lean))                 # a leaning link is longer for the same drop
        cfg["links"] = [(length * k, w, d) for length, w, d in cfg["links"]]
    cfg["pelvis"].update(span=2 * (leg_x - cfg["hip_h"] - 0.5 * w1), height=2 * (waist.y - hip.y))
    ch, arm = cfg["chassis"], cfg["arm"]
    ch["height"] = hull_top - waist.y - cfg["waist_h"]
    ch["shoulder"] = (sh.y - waist.y - cfg["waist_h"]) / ch["height"]
    ch["width"] = 2 * (sh.x - 0.47 * ch["side_r"] - arm["yoke"][0])
    aims = {}
    for side, sx in (("L", -1), ("R", 1)):
        upper = Vector((sx * (el.x - sh.x), elbow_y[side], el.y - sh.y))
        aims[side] = (cfg["aims"][side][0], tuple(upper), cfg["aims"][side][2])
        arm["upper"] = upper.length - 0.42 * arm["twist_r"] - arm["elbow"][0]
    cfg["aims"] = aims
    return cfg


def report_skeleton(name, body):
    """Print the build's joints against the concept's rear view, both in figure heights (skeleton.table)."""
    import skeleton
    lo, hi = bounds()
    H = hi.z - lo.z
    ours = {k: (p.x / H, (p.z - lo.z) / H) for k, p in joint_points(body).items()}
    lines, worst = skeleton.table(skeleton.solve(name)["ratios"]["rear"], ours)
    print(f"SKELETON {name}: build height {H:.2f} m; rear view, in figure heights")
    for line in lines:
        print("  " + line)
    print(f"SKELETON {name}: worst difference {worst:.3f} H")
    return worst


def slew_bearing(name, host, frame, r, t, mat="gunmetal"):
    """SLEW RING, the large-diameter bearing of a hip: one outer race bolted round its rim, a seal groove, one
    inner cap that turns in it, stepped once and dished to a hub, bolted on its own circle. Concentric, one piece
    of machinery; armor goes over its upper part, it is not stacked from offset discs. `frame` is in the host's
    frame, z out of the face it sits on."""
    g, up = Geo(), Matrix.Translation
    g.lathe(frame, [(r, 0), (r, 0.42 * t), (0.95 * r, 0.5 * t), (0.8 * r, 0.5 * t), (0.8 * r, 0.28 * t), (0.75 * r, 0.28 * t), (0.75 * r, 0.82 * t), (0.7 * r, 0.9 * t),
                    (0.42 * r, 0.9 * t), (0.42 * r, 0.72 * t), (0.27 * r, 0.72 * t), (0.27 * r, t), (0.2 * r, 1.08 * t), (0, 1.08 * t)], 64)
    g.bolts(frame @ up((0, 0, 0.5 * t)), 0.875 * r, 24, 0.035 * r, 0.06 * t + 0.01)
    g.bolts(frame @ up((0, 0, 0.9 * t)), 0.56 * r, 8, 0.05 * r, 0.06 * t + 0.012, math.pi / 8)
    g.box(frame @ up((0, -0.56 * r, 0.9 * t + 0.01)), (0.3 * r, 0.12 * r, 0.02))
    return g.to_object(name, mat, host, 40.0)


def clevis_knee(name, thigh, r, cheek=0.09, strap=0.9, mat="gunmetal"):
    """YOKE AND CLEVIS, a knee: over each ear of the thigh's clevis a thick tombstone cheek (a strap down the thigh
    ending in a round eye on the pin), two ribs along it, a trunnion cap on the eye with a castle nut on the pin's
    end. The shin's tongue shows between the cheeks. In the thigh's frame."""
    params = json.loads(thigh["kit_params"])
    L, w = float(params["length"]), float(params["width"])
    g = Geo()
    for s in (-1, 1):
        x = s * (0.5 * w + 0.5 * cheek + 0.05)
        side = frame_at((x - s * 0.5 * cheek, 0, L), (s, 0, 0), (0, 0, -1))          # on the cheek's inner face, z outward
        g.lathe(side, [(r, 0), (r, cheek - 0.015), (r - 0.015, cheek)], 40)
        g.box(Matrix.Translation((x, 0, L - 0.5 * strap)), (cheek, 1.5 * r, strap))
        for y in (-0.5, 0.5):
            g.box(Matrix.Translation((x + s * 0.5 * cheek, y * r, L - 0.55 * strap)), (0.05, 0.05, 0.8 * strap))
        cap = side @ Matrix.Translation((0, 0, cheek))
        g.lathe(cap, [(0.66 * r, 0), (0.66 * r, 0.05), (0.56 * r, 0.09), (0.34 * r, 0.09)], 40)
        g.bolts(cap, 0.82 * r, 10, 0.045 * r, 0.03)
        g.cylinder(cap @ Matrix.Translation((0, 0, 0.14)), 0.3 * r, 0.1, 6)
        g.cylinder(cap @ Matrix.Translation((0, 0, 0.21)), 0.14 * r, 0.06, 16)
        g.rod(cap @ Vector((-0.2 * r, 0, 0.2)), cap @ Vector((0.2 * r, 0, 0.2)), 0.012, 6)
    return g.to_object(name, mat, thigh, 40.0)


def sleeve_hinge(name, yoke, r, sleeve=(0.6, 0.6), ribs=5, mat="gunmetal"):
    """SLEEVE HINGE, an elbow: the joint's frame inside a ribbed rectangular boot from the yoke's flange down to
    the pin, and at the pin a barrel hinge across the arm, three knuckles on one pin with a nut on each end. A cowl
    plate from the upper arm goes over it (the caller's). In the yoke's frame; rigid, it does not follow a pose."""
    params = json.loads(yoke["kit_params"])
    drop, w = float(params["drop"]), float(params["width"])
    boot, g = Geo(), Geo()
    z0, z1 = 0.04, drop - 1.05 * r
    step = (z1 - z0) / (2 * ribs - 1)
    for k in range(2 * ribs - 1):
        grow = 0.1 if k % 2 == 0 else 0.0
        boot.box(Matrix.Translation((0, 0, z0 + (k + 0.5) * step)), (sleeve[0] + grow, sleeve[1] + grow, step * (1.02 if k % 2 else 0.8)))
    boot.to_object(name + ".boot", "rubber", yoke, 20.0)
    for x0, x1, rr in ((-0.74 * w, -0.24 * w, r), (-0.22 * w, 0.22 * w, 1.12 * r), (0.24 * w, 0.74 * w, r)):
        g.lathe(frame_at((x0, 0, drop), (1, 0, 0), (0, 0, 1)), [(rr - 0.015, 0), (rr, 0.015), (rr, x1 - x0 - 0.015), (rr - 0.015, x1 - x0)], 32)
    for s in (-1, 1):
        cap = frame_at((s * 0.74 * w, 0, drop), (s, 0, 0), (0, 0, 1))
        g.cylinder(cap @ Matrix.Translation((0, 0, 0.035)), 0.5 * r, 0.07, 6)
        g.cylinder(cap @ Matrix.Translation((0, 0, 0.09)), 0.24 * r, 0.05, 12)
        g.box(Matrix.Translation((s * 0.5 * w, 0, drop - 1.1 * r)), (0.4 * w, 1.6 * r, 0.06))       # the leaf that carries the outer knuckle
    return g.to_object(name, mat, yoke, 40.0)


def recessed_rams(tag, shin, foot, bore, x, z_top, heel, lift=None, on=None):
    """RECESSED RAMS, a lower leg: two rams side by side down the back of the shin, each from a lug high on the
    shin's back (z_top along it, `x` either side of the centre plane) to a lug on the foot's heel (`heel`: (back
    of the ankle pin, below it) in the foot's frame), driving the ankle. The armor's cheeks stand further back
    than the rams, which is the recess (the caller's blocks). Lugs are seated loose; the rams are kit rams, closed
    on the heel lugs. `on` is what carries the heel lugs in place of the foot: a cross ankle's spider, whose pitch
    pin is parallel to the shin's when the leg stands splayed and the foot rolls level under it (`heel` is then in
    the spider's frame, from its pitch pin). Returns the rams that fitted."""
    d = float(json.loads(shin["kit_params"])["depth"])
    foot = on or foot
    fy, fz = (1 if local_dir(foot, (0, 1, 0)).y > 0 else -1), (1 if local_dir(foot, (0, 0, -1)).z > 0 else -1)
    lift = lift or 2.6 * bore
    rams = []
    for k, s in enumerate((-1, 1)):
        la = seat_loose(place("lug", f"{tag}.RamLugA{k}", mat="machine", pin_r=bore / 2, height=lift, width=2.6 * bore), "mount", shin, frame_at((s * x, -0.5 * d, z_top), (0, -1, 0), (0, 0, 1)))
        lb = place("lug", f"{tag}.RamLugB{k}", mat="machine", pin_r=bore / 2, height=lift, width=2.6 * bore)
        for roll in (0.0, 180.0):
            seat_loose(lb, "mount", foot, frame_at((s * x, -heel[0] * fy, heel[1] * fz), (0, -0.35 * fy, -fz), (0, fy, 0)), roll)
            if sockets(la)["pivot"].col[2].xyz.dot(sockets(lb)["pivot"].col[2].xyz) > 0:
                break
        ram = ram_between(f"{tag}.RecessRam{k}", la, lb, bore, body_fraction=0.62)
        if ram is not None:
            rams.append(ram)
    return rams


class Shields:
    """Faceted shield plates on one host, all in one mesh: organic armor as the concepts draw it, flat faces
    with crisp edges and a bevelled rim, standing off a visible frame. Nothing is subdivided.

    plate(frame, length, rows, ...): `frame` is in the host's frame, origin at the middle of the plate's outer
    face, z outward, y along the plate. `rows` are (v, half-width) from v=0 (the -y end) to v=1: the outline, so
    a kite, a lozenge or a tombstone is a list of four or five rows. Across, the plate has four facets: a rim
    band each side and two faces meeting on a centre ridge (`ridge` raises it). The first and last rows are rim
    too. `bend` is the radius the plate wraps about its own y axis; the facets stay flat. `crown` is how far the
    faces stand above the rim's edge, `t` the thickness, `standoff` the length of the four struts behind it.
    Action shape wanted: brokkr_kitbash.shield {host, frame, length, rows, bend, crown, ridge, thickness, standoff}."""

    def __init__(self, name, host, mat="khaki", t=0.07, crown=0.05, standoff=0.12):
        self.name, self.host, self.mat, self.t, self.crown, self.standoff = name, host, mat, t, crown, standoff
        self.geo, self.fit, self.count = Geo(), Geo(), 0

    def plate(self, frame, length, rows, bend=None, crown=None, ridge=0.0, t=None, standoff=None, rim=0.16):
        frame, t, crown = Matrix(frame), t or self.t, self.crown if crown is None else crown
        so = self.standoff if standoff is None else standoff
        us = (-1.0, -1.0 + rim, 0.0, 1.0 - rim, 1.0)

        def at(u, v, w, z):
            x, y = u * w, (v - 0.5) * length
            if bend:
                a = x / bend
                return frame @ Vector(((bend + z) * math.sin(a), y, (bend + z) * math.cos(a) - bend))
            return frame @ Vector((x, y, z))
        bm = self.geo.bm
        outer, inner = [], []
        for i, (v, w) in enumerate(rows):
            edge = i in (0, len(rows) - 1)
            lift = [0.0 if (edge or j in (0, 4)) else crown + (ridge if j == 2 else 0.0) for j in range(5)]
            outer.append([bm.verts.new(at(u, v, w, z)) for u, z in zip(us, lift)])
            inner.append([bm.verts.new(at(u, v, w, -t)) for u in us])
        for i in range(len(rows) - 1):
            for j in range(4):
                for a, b, c in ((outer[i][j], outer[i][j + 1], outer[i + 1][j + 1]), (outer[i][j], outer[i + 1][j + 1], outer[i + 1][j])) if (j < 2) == (i % 2 == 0) else                                ((outer[i][j], outer[i][j + 1], outer[i + 1][j]), (outer[i][j + 1], outer[i + 1][j + 1], outer[i + 1][j])):
                    bm.faces.new((a, b, c))
                bm.faces.new((inner[i][j], inner[i + 1][j], inner[i + 1][j + 1], inner[i][j + 1]))
            for j in (0, 4):
                bm.faces.new((outer[i][j], outer[i + 1][j], inner[i + 1][j], inner[i][j]))
        for i in (0, len(rows) - 1):
            for j in range(4):
                bm.faces.new((outer[i][j], outer[i][j + 1], inner[i][j + 1], inner[i][j]))
        if so > 0:
            mid = rows[len(rows) // 2][1]
            for u in (-0.45, 0.45):
                for v in (0.3, 0.7):
                    self.fit.rod(at(u, v, mid, -t + 0.01), at(u, v, mid, -t - so), 0.035, 8)
        self.count += 1
        return frame

    def finish(self):
        bmesh.ops.recalc_face_normals(self.geo.bm, faces=self.geo.bm.faces[:])
        mesh = bpy.data.meshes.new(self.name)
        self.geo.bm.to_mesh(mesh)
        self.geo.bm.free()
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        assign(obj, self.mat)
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width, mod.segments, mod.limit_method, mod.angle_limit = 0.012, 1, "ANGLE", math.radians(12)
        obj.parent = self.host
        obj.matrix_parent_inverse = Matrix.Identity(4)
        if len(self.fit.bm.verts):
            self.fit.to_object(self.name + ".struts", "gunmetal", self.host)
        print(f"SHIELDS {self.name}: {self.count} plates, {len(mesh.polygons)} faces")
        return obj


def rect(w, h, corner=0.0):
    """A rectangle's outline for Geo.prism, counter-clockwise, its corners clipped by `corner` (one or four, from
    the bottom left)."""
    cs = [corner] * 4 if isinstance(corner, (int, float)) else list(corner)
    base = [(-0.5 * w, -0.5 * h), (0.5 * w, -0.5 * h), (0.5 * w, 0.5 * h), (-0.5 * w, 0.5 * h)]
    out = []
    for i, k in enumerate(cs):
        q, a, b = Vector(base[i]), Vector(base[i - 1]), Vector(base[(i + 1) % 4])
        out += [tuple(q + (a - q).normalized() * k), tuple(q + (b - q).normalized() * k)] if k > 1e-6 else [tuple(q)]
    return out


class Build:
    """One component built from raw geometry on a host: a Geo per material (b["khaki"].hull(...)), made into one
    object per material by done(). Armor materials are shaded flat with a thin bevel, so every facet's edge
    catches light as a chamfer; machinery is shaded by angle."""
    ARMOR = ("khaki", "olive", "olive_light")

    def __init__(self, name, host=None, to_host=None):
        self.name, self.host, self.to_host, self.geos = name, host, to_host, {}

    def __getitem__(self, mat):
        if mat not in self.geos:
            self.geos[mat] = Geo()
        return self.geos[mat]

    def done(self, bevel=0.014):
        out = []
        for mat, geo in self.geos.items():
            if self.to_host is not None:
                bmesh.ops.transform(geo.bm, matrix=Matrix(self.to_host), verts=geo.bm.verts[:])
            tag, mat = mat.split(":")[-1], mat.split(":")[0]           # b["khaki:collar"]: khaki, an object of its own named <part>.collar
            obj = geo.to_object(f"{self.name}.{tag}", mat, self.host, 22.0 if mat in self.ARMOR else 38.0)
            if mat in self.ARMOR and bevel:
                mod = obj.modifiers.new("Bevel", "BEVEL")
                mod.width, mod.segments, mod.limit_method, mod.angle_limit = bevel, 1, "ANGLE", math.radians(18)
            out.append(obj)
        self.geos = {}
        return out


def seat(host, origin=(0, 0, 0), outboard=None, side=1, scale=1.0):
    """Where a component drawn upright (x right, y forward, z up) goes on a host: Build's to_host. The part's z is
    laid along whichever of the host's +z or -z points up, its y along the host's +y or -y that points forward,
    at `origin` in the host's frame. `outboard` is the sign of the part's own x that is its outer side (-1 for a
    part drawn as a left one), `side` the mech's side it goes on (-1 left): the part is mirrored when they differ."""
    update()
    R = host.matrix_world.to_3x3()
    z = Vector((0, 0, 1 if (R @ Vector((0, 0, 1))).z > 0 else -1))
    y = Vector((0, 1 if (R @ Vector((0, 1, 0))).y > 0 else -1, 0))
    x = y.cross(z)
    if outboard is not None and ((R @ x).x > 0) != (outboard * side > 0):
        x = -x
    m = Matrix((x * scale, y * scale, z * scale)).transposed().to_4x4()
    m.translation = Vector(origin)
    return m
