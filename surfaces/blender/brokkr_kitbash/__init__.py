"""Kitbash parts: place parametric machine parts from a kit, mate them socket to socket, cut them and any other
mesh, and freeze them.

A host add-on for Brokkr beside brokkr_mesh_polish and brokkr_rig (it imports the polish package's operator base,
Refused and mesh_object, and nothing from Brokkr): brokkr_actions.json beside this file lists the operators agents
may run (docs/kitbash.md). The kit format, its checks and the geometry are core.py (numpy, tested without
Blender); this file is the bpy around it. Every operator writes a JSON report to
WindowManager.brokkr_mesh_polish_result, as the polish operators do.

What a placed part is lives on its object as three ID properties: kit_kit, kit_part and kit_params. The mesh is
derived from them (set_params rebuilds it), and socket frames are derived again at every report: nothing else in
the scene stores them. Two things would give a part a second owner and are refused: a mesh datablock shared with
another object (set_params), and a world transform that scales, mirrors or shears (a part's size is its
params).

A connection belongs to the child: its parent pointer (under an identity parent inverse) and three more ID
properties, kit_socket, kit_parent_socket and kit_roll. Its matrix_basis is derived from them and both parts'
params by core.mate; attach and set_params write it, and a report says how far the child stands from it.
write_connection is the one writer of a connection. roll, aim and reach rewrite an attached part's roll through it,
in place: roll states the roll, aim and reach solve it in closed form (core.aim_roll, core.reach_roll). kit_frozen
is the frozen state: freeze holds the live mesh there while the object carries its evaluated one with every modifier
off, and thaw is its one undo. Placing a
loose part, hiding a cutter, materials and export are Brokkr's own rows (setObjectTransform, setObjectVisibility,
assignMaterial, exportGltf).

A Boolean belongs to the target: any mesh, kit part or not, carries at most one Exact Boolean modifier per
operation (Kit Difference, Kit Union, Kit Intersect, evaluated in that order above the Bevel), and that modifier's
collection holds the cutters. One Boolean over a collection of eight cutters costs what one cutter costs; eight
modifiers cost seven times that (docs/kitbash.md). Which cutters cut a target is stored nowhere else: the
collection's name is a label, and it is linked to no scene.

cut cuts a mesh where a ray meets it. The cut is a placed part of the cutters kit, parented to the target under an
identity parent inverse: its matrix_basis is the recess frame and its params the recess size, so moving or resizing
the cutter object moves the cut and its floor socket together, and nothing else stores either. Machinery attaches
to a floor socket with the ordinary attach. Blender evaluates a changed target after every action, so each cut costs
one Boolean evaluation; cut_many places many cutters for one. Every action that evaluates an object (boolean, cut,
cut_many, freeze) first refuses one Blender does not evaluate (evaluable). A report's list that would not fit a
receipt is trimmed by fitted, the rows left off counted beside it: the scene keeps what they would have said.

ribs derives the frame under an armor cage from the cage: ribs behind the plate along plane sections, stopped where
the plate is open (core.band), with lightening holes, posts and longerons (core.sweep). What it reads is the cage evaluated
whole (where the plate is) and with its Solidify, Bevel and Booleans off (the surface as designed); it never reads
a cutter. The ribs object is a bake of the cage at that call, and kit_ribs on it is the request, kept as a record:
nothing reads it to decide geometry, and ribs is its one writer. The one Manifold Boolean in the package is the hole
cut inside ribs, on webs it built as closed shells that do not cross; a target's live Booleans stay Exact.

shell makes the cage that cut and ribs work on: a loft of rings or a free cage, with creases (core.sheet), under a Kit Subsurf
and a Kit Solidify. kit_shell on the object is the request, and it owns the cage mesh as kit_params owns a part's:
shell is the one writer of the mesh, its crease attributes and those two modifiers, and calling it again on the
object rewrites the mesh in place, leaving the object, its cutters, ribs, Booleans and material slots. shell
evaluates nothing: Blender's own update after the action evaluates the plate once.

hose routes a bundle of hoses between two sockets. route.py owns the path (legs searched on a voxel grid of the
scene's clearance and pulled taut, which is a seed; refined in continuous space where its corners lack straight, sagged a
little, filleted, verified, and turned through the rolls of the one pin it may cross; other grid origins and half the
step are searched before a route is refused) and core.sweep owns every tube, ferrule and clamp. A hose is a bake of the scene at the call: posing or moving a
part leaves it stale until hose runs again on its name. It is one object: where it crosses a pin it is meant to be
skinned between the bones on either side, and this package writes no weights. kit_hose on it is the request, kept as
a record: hose is its one writer, and the one thing read back from it is which two parts a hose joins, by a later hose
that crosses the same pin (it bends with the pin, so it is measured as an obstacle where it stands and not across the rolls:
follow-up aetheria-release:follow_up:hose-motion-clearance-from-skinning owes that check).

plates writes hard armour plates. plate.py owns the table (brokkr.plates.v0) and every point of a plate, its panels,
bolts, fittings and anchor frames, in the table's frame; this file converts its arrays and nothing else. A plate is a mesh
object on its host under an identity parent inverse, with a child per material for its panels, bolts and fittings
(<plate>.fit.<material>) and an empty per anchor (<plate>.mark.<id>, <plate>.port.<name>, kit_anchor on each). plates
is the one writer of those objects, their Kit Bevels, plate_kind and kit_plate. kit_plate is the checked row, kept as
a record: its presence admits a rebuild in place and nothing reads it to decide geometry. A plate is no kit part:
joints and report never list it, and a roll of its host carries it by Blender's parenting.

Connections are a tree. A loop (a brace from one branch to another) is closed by a closure: three ID properties
on the closing part, kit_close_socket, kit_close_to (a pointer to the other part) and kit_close_to_socket. close
writes them, only when the two sockets already meet, and writes nothing else; detach clears them. A closure never
places a part, and a report says how far its two sockets stand apart.

A connection may follow another: kit_follows on the follower (a ratio k and offset, or a loop) and kit_follows_driver,
a pointer to the driver. A follower's kit_roll or kit_slide is then derived: by k x the driver's value + offset, or,
for the closing part of a loop and its parent, by solving the two so the closure holds (core.close_loop, over the
kit's socket frames at stored params: no pin is stored). pose() derives every follower of a driver in the driver's
own action (driven) and write_connections writes them with it, all or none; roll, aim, reach and slide on a follower
are refused. A follower has one driver and a driver is never a follower; follow refuses a loop whose two ends
depend on any joint that is not its driver, a follower of its driver or held by limits of one value, so one driver's
pose is all a loop's value is a function of. No Blender driver or constraint is made.
"""
bl_info = {"name": "Brokkr Kitbash", "author": "GameCult", "version": (0, 1, 0), "blender": (5, 3, 0),
           "category": "Object", "description": "Parametric machine parts from kits, with socket frames; agent-callable through Brokkr."}

import contextlib
import json
import math
import re

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

try:
    from brokkr_mesh_polish import RESULT, PolishOperator, Refused, mesh_object
    MISSING = None
except ImportError as error:  # register() says so; the classes below only need something to subclass
    RESULT, PolishOperator, Refused, mesh_object, MISSING = "brokkr_mesh_polish_result", bpy.types.Operator, RuntimeError, None, error

from . import core, plate, route

KIT, PART, PARAMS = "kit_kit", "kit_part", "kit_params"
SOCKET, PARENT_SOCKET, ROLL = "kit_socket", "kit_parent_socket", "kit_roll"
SLIDE, LIMIT_MIN, LIMIT_MAX, MECHANISM, COMPLIANCE = "kit_slide", "kit_min", "kit_max", "kit_mechanism", "kit_compliance"  # a connection's joint record; write_connection is its one writer
FOLLOWS, FOLLOWS_DRIVER = "kit_follows", "kit_follows_driver"  # on a follower's connection: what its value is derived from, as JSON, and an ID pointer to the driver; write_connections is their one writer
RECORD = (SLIDE, LIMIT_MIN, LIMIT_MAX, MECHANISM, COMPLIANCE, FOLLOWS, FOLLOWS_DRIVER)
LABEL = r"[a-z0-9_]{1,32}"  # a mechanism label
TURN, TRAVEL, HERTZ, DAMPING = 360.0, 10.0, 30.0, 2.0  # what a joint record may state: degrees a revolute joint's limits span and stand from 0, metres a prismatic one's stand from 0, a compliance's hertz and damping ratio
FROZEN = "kit_frozen"  # on a frozen object: an ID pointer to its live mesh; its presence is the frozen state. hold writes it and nothing else does
KEPT = "kit_kept"  # on a live mesh a frozen object holds: an ID pointer to that object's frozen mesh, beside the fake user that keeps the live mesh through a purge. hold writes both
CLOSE, CLOSE_TO, CLOSE_TO_SOCKET = "kit_close_socket", "kit_close_to", "kit_close_to_socket"
HELD = core.HELD  # a connection or a closure holds when its residual is at most this (as RIGID)
BEVEL = "Kit Bevel"
CUTTERS = "cutters"  # the kit whose parts cut places
OPERATIONS = ("DIFFERENCE", "UNION", "INTERSECT")  # a target's Boolean modifiers, "Kit " + operation.title(), in the order they are evaluated
BEVEL_SEGMENTS, BEVEL_ANGLE = 2, math.radians(30.0)
REPORT_LIMIT = 16000  # characters of a result Brokkr copies into a receipt before it truncates
RIBS_LIMIT = 64  # planes in one ribs
LONGERONS_LIMIT = 16  # longerons in one ribs
SHELL = "kit_shell"  # on a shell: the request its cage is derived from, as JSON; its presence admits a rebuild, and nothing reads it to decide geometry
SUBSURF, SOLIDIFY = "Kit Subsurf", "Kit Solidify"  # a shell's own modifiers, in that order, before any of its Booleans and the Kit Bevel
SHELL_FACES_LIMIT = 262144  # faces of a shell's subdivided surface: core.subdivided_faces
HOSE = "kit_hose"  # on a hose: the request it was routed from, as JSON; its presence admits a rebuild, and another hose reads its two ends to know that it crosses the same pin
HOSE_CLAMPS = 8  # clamps in one hose: each is one more leg to search
HOSE_VOXELS = 2 ** 19  # voxels of one leg's search box: 1.8 s of capped nearest-face queries at 3.4 us each
HOSE_MARGIN = 0.25  # metres a leg's search box reaches beyond its two ends: the room a way around an obstacle between them has
HOSE_OFFSETS = ((0.0, 0.0, 0.0), (0.5, 0.5, 0.5), (0.31, 0.67, 0.13))  # of a step: the grid origins a leg's seed is searched on before a route is refused
HOSE_FINEST = 0.005  # metres: the least step, and the least a refused step is halved to for one more round of seeds
HOSE_SEGMENTS = 12  # sides of a hose, a ferrule and a clamp's pad
ROLL_STEP = 5.0  # degrees between the rolls of a joint's range that hose measures first: the step an assembly's clearance is read at
FOLLOW_SLIDE_STEP = 0.02  # metres a prismatic driver moves between the solves of the loops that follow it, as ROLL_STEP degrees for a revolute one: a rule, 0.044 m is what a 0.5 m crank's pin moves in 5 degrees
PLATE = "kit_plate"  # on a hard plate: its checked row with side and prefix, as JSON; its presence admits a rebuild, and nothing reads it to decide geometry
PLATE_KIND = "plate_kind"  # "hard" on a hard plate: report and paint data; plates is its one writer there
ANCHOR = "kit_anchor"  # on a plate's anchor empty: {kind, id, height} of a mark or {kind, name} of a hose port, as JSON
PLATE_ANGLE, PANEL_ANGLE = math.radians(12.0), math.radians(20.0)  # the Kit Bevel's angle limit on a plate, and on a child that holds its panels
ANCHORS = {"mark": "mark", "hose_port": "port"}  # an anchor's kind to the part of its empty's name
ROLL_FINEST = 0.3  # degrees: the half width under which a bin of rolls that falls short is refused instead of halved (5 degrees halved 4 times)


def kit_work(work):
    """A KitError from core is this request's refusal."""
    def wrapped(self, context):
        try:
            return work(self, context)
        except core.KitError as error:
            raise Refused(str(error)) from None
    return wrapped


def write_mesh(mesh, built) -> None:
    """The built part into an empty mesh datablock: vertices, n-gon faces, flat shading on every face not marked
    smooth, and sharp_edge on exactly the edges built.sharp lists."""
    mesh.vertices.add(len(built.V))
    mesh.vertices.foreach_set("co", built.V.astype(np.float32).ravel())
    mesh.loops.add(len(built.faces))
    mesh.loops.foreach_set("vertex_index", built.faces)
    mesh.polygons.add(len(built.counts))
    mesh.polygons.foreach_set("loop_start", (np.cumsum(built.counts) - built.counts).astype(np.int32))
    sharp = mesh.attributes.get("sharp_face") or mesh.attributes.new("sharp_face", "BOOLEAN", "FACE")
    sharp.data.foreach_set("value", ~built.smooth)
    mesh.update(calc_edges=True)
    ends = np.zeros(2 * len(mesh.edges), dtype=np.int32)
    mesh.edges.foreach_get("vertices", ends)
    key = lambda pairs: pairs.min(axis=1).astype(np.int64) * len(built.V) + pairs.max(axis=1)  # noqa: E731
    crease = mesh.attributes.get("sharp_edge") or mesh.attributes.new("sharp_edge", "BOOLEAN", "EDGE")
    crease.data.foreach_set("value", np.isin(key(ends.reshape(-1, 2)), key(built.sharp)))


def sync_bevel(obj, width: float, angle: float = BEVEL_ANGLE) -> None:
    modifier = obj.modifiers.get(BEVEL)
    if modifier is None and width > 0:
        modifier = obj.modifiers.new(BEVEL, "BEVEL")
        modifier.segments, modifier.limit_method, modifier.angle_limit = BEVEL_SEGMENTS, "ANGLE", angle
    if modifier is not None:
        modifier.width = width


RIGID = 1e-5  # how far a world matrix's 3x3 may stand from a rotation


def rigid(obj) -> None:
    """Refuses an object whose world transform scales, mirrors or shears: a frame under it (a socket, a cutter) would
    not be a frame, and a kit part's size would have a second owner."""
    turn = np.array(obj.matrix_world)[:3, :3]
    if np.abs(turn.T @ turn - np.eye(3)).max() > RIGID or np.linalg.det(turn) < 0:
        scale = ", ".join(f"{s:.4g}" for s in obj.matrix_world.to_scale())
        raise Refused(f"{obj.name!r} is scaled, mirrored or sheared in the world (scale {scale}): a kit part's size is its params. "
                      "Set its scale, and its parents', to 1 (setObjectTransform) and resize it with set_params.")


def kit_part_of(obj, kits=None):
    """(part, stored params) of a placed part, read from its ID properties. Refuses a part whose world transform is
    not rigid (rigid). `kits` is a dict one call may pass to read each kit file once while it reads many parts;
    nothing keeps it between calls."""
    if PART not in obj:
        raise Refused(f"{obj.name!r} is not a kit part (it has no {PART} property); place_part makes one.")
    rigid(obj)
    try:
        stored = json.loads(obj.get(PARAMS, "{}"))
    except ValueError:
        stored = None
    if not isinstance(stored, dict):
        raise Refused(f"{obj.name!r} has a {PARAMS} property that is not a JSON object.")
    name, kits = str(obj.get(KIT, "")), {} if kits is None else kits
    if name not in kits:
        kits[name] = core.load_kit(name)
    return core.part(kits[name], str(obj[PART])), stored


def built_part(obj, kits=None):
    """(part, the part built at the object's stored params): where its sockets are."""
    part, stored = kit_part_of(obj, kits)
    return part, core.build(part, stored)


def link(obj):
    """The connection a child states, (its socket, the parent's socket, roll in degrees, slide in metres), or None.
    The parent is obj.parent and is stored nowhere else. attach, set_params, detach and every report read it here.
    A kit_roll or kit_slide that is not a finite number (written by hand) is None: the connection is stated and
    cannot hold. An absent kit_slide is 0."""
    if SOCKET not in obj:
        return None
    roll, slide = obj.get(ROLL, 0.0), obj.get(SLIDE, 0.0)
    return str(obj[SOCKET]), str(obj.get(PARENT_SOCKET, "")), float(roll) if core.finite(roll) else None, float(slide) if core.finite(slide) else None


def dof(parent, parent_socket: dict):
    """The DOF kind of a connection on a socket of a part, 'revolute', 'prismatic' or None (rigid): what the
    socket's type states in the parent's kit. Nothing else decides it: no part, socket or object name is read."""
    return core.load_kit(str(parent.get(KIT, "")))["socketTypes"][parent_socket["type"]].get("dof")


STANDS = object()  # connection_kind's and joint_record's `parent` when it is the one the child has


def connection_kind(obj, kits=None, parent=STANDS) -> tuple:
    """(DOF kind, parent socket type) of the connection a child states, from the parent's kit by the socket's name
    alone (a socket's type is the same at every params), or (None, None) when it cannot be read: no parent, a
    parent that is no kit part, a socket the part does not have. `kits` is kit_part_of's: one call's read of each
    kit file. `parent` is the parent the child is about to be given (parent_refusal), read in place of its own."""
    try:
        parent = obj.parent if parent is STANDS else parent
        name, kits = str(parent.get(KIT, "")), {} if kits is None else kits
        if name not in kits:
            kits[name] = core.load_kit(name)
        kit = kits[name]
        socket_type = next(s["type"] for s in core.part(kit, str(parent[PART]))["sockets"] if s["name"] == obj.get(PARENT_SOCKET))
        return kit["socketTypes"][socket_type].get("dof"), socket_type
    except (AttributeError, KeyError, StopIteration, core.KitError):
        return None, None


def joint_record(obj, kits=None, parent=STANDS) -> dict:
    """The joint record a child's connection states, {limits: (lo, hi) or None, mechanism, compliance, follows}:
    degrees of its roll on a revolute joint, metres of its slide on a prismatic one; follows is None or {driver (the
    object, None once it is gone, as closure's other part), kind 'ratio' | 'loop', k, offset}. Every report, the joints report, the
    poses and hose read it here. A value written by hand that write_connections would not have written reads None:
    one that is not of its shape, and one record_refusal refuses for this connection's DOF kind (a compliance on a
    revolute joint), so no report emits it and the next write clears it. `parent` is connection_kind's."""
    lo, hi, label, spring, follows = obj.get(LIMIT_MIN), obj.get(LIMIT_MAX), obj.get(MECHANISM), None, None
    with contextlib.suppress(ValueError, TypeError):
        spring = json.loads(obj.get(COMPLIANCE, "null"))
    with contextlib.suppress(ValueError, TypeError):
        follows = json.loads(obj.get(FOLLOWS, "null"))
    ratio = (isinstance(follows, dict) and set(follows) == {"kind", "k", "offset"} and follows["kind"] == "ratio"
             and core.finite(follows["k"]) and follows["k"] != 0 and core.finite(follows["offset"]))
    driver = obj.get(FOLLOWS_DRIVER)
    record = {"limits": (float(lo), float(hi)) if core.finite(lo) and core.finite(hi) and lo <= hi else None,
              "mechanism": label if isinstance(label, str) and re.fullmatch(LABEL, label) else None,
              "compliance": spring if isinstance(spring, dict) and set(spring) == {"hertz", "damping_ratio"} and all(core.finite(v) for v in spring.values()) else None,
              "follows": {"driver": driver if isinstance(driver, bpy.types.Object) and driver.users_collection else None, "kind": follows["kind"],
                          "k": float(follows["k"]) if ratio else None, "offset": float(follows["offset"]) if ratio else None}
              if ratio or follows == {"kind": "loop"} else None}
    kind, socket_type = connection_kind(obj, kits, parent)
    for field in ("limits", "mechanism", "compliance", "follows"):  # limits first: a compliance is read beside the limits that stand
        alone = {**dict.fromkeys(record), "limits": record["limits"] if field == "compliance" else None, field: record[field]}
        if record[field] is not None and record_refusal(kind, socket_type, alone) is not None:
            record[field] = None
    return record


def record_refusal(kind, socket_type: str, record: dict) -> str | None:
    """None when a connection of this DOF kind may carry the record, else why not."""
    limits, spring = record["limits"], record["compliance"]
    if kind is None:
        return (f"socket type {socket_type!r} states no dof: the connection is rigid and carries no limits, mechanism, compliance or follows"
                if any(value is not None for value in record.values()) else None)
    if limits is not None and kind == "revolute" and (limits[1] - limits[0] > TURN or max(abs(limits[0]), abs(limits[1])) > TURN):
        return f"limits {limits[0]:.6g} to {limits[1]:.6g}: a revolute joint's span at most {TURN:g} degrees, each end within {TURN:g} of 0"
    if limits is not None and kind == "prismatic" and max(abs(limits[0]), abs(limits[1])) > TRAVEL:
        return f"limits {limits[0]:.6g} to {limits[1]:.6g}: a prismatic joint's stand within {TRAVEL:g} m of 0"
    if spring is not None and kind != "prismatic":
        return f"compliance is a prismatic joint's (a slide that settles under load): socket type {socket_type!r} is {kind}"
    if spring is not None and limits is None:
        return "compliance needs limits: the travel the slide settles within"
    if spring is not None and not (0.0 < spring["hertz"] <= HERTZ and 0.0 <= spring["damping_ratio"] <= DAMPING):
        return f"compliance {spring}: hertz is over 0 and at most {HERTZ:g}, damping_ratio 0 to {DAMPING:g}"
    return None


def attached(obj) -> list:
    """The children that state a connection to obj."""
    return [child for child in obj.children if SOCKET in child]


def closure(obj):
    """The closure a part states, (its socket, the other part or None, the other part's socket), or None. The
    other part is a pointer: it follows a rename. It reads None once the part is gone, which is when the pointer is
    empty or the object is in no collection: the pointer itself keeps a deleted object in the file as an orphan.
    close, set_params, detach and every report read it here."""
    if CLOSE not in obj:
        return None
    other = obj.get(CLOSE_TO)
    return str(obj[CLOSE]), other if isinstance(other, bpy.types.Object) and other.users_collection else None, str(obj.get(CLOSE_TO_SOCKET, ""))


def closers() -> dict:
    """{(part, socket): [the parts in the scene whose closure names that socket]}, from one pass over the objects."""
    found = {}
    for obj in bpy.data.objects:
        if CLOSE in obj and obj.users_collection and closure(obj)[1] is not None:
            found.setdefault((closure(obj)[1], closure(obj)[2]), []).append(obj)
    return found


def closing_on(part) -> list:
    """The parts whose closure names this one."""
    return [obj for (other, _), found in closers().items() if other == part for obj in found]


def occupant(part, socket: str):
    """The name of what holds a socket of a part, or None: a child attached there, the parent the part itself is
    attached by, the part its own closure closes on, or a part whose closure names it there. The one occupancy
    rule, for attach and close."""
    for child in attached(part):
        if child.get(PARENT_SOCKET) == socket:
            return child.name
    if part.get(SOCKET) == socket:
        return part.parent.name if part.parent else part.name
    if part.get(CLOSE) == socket:
        return closure(part)[1].name if closure(part)[1] else part.name
    for other in closers().get((part, socket), []):
        return other.name
    return None


def free(part, socket: str) -> None:
    holder = occupant(part, socket)
    if holder is not None:
        raise Refused(f"Socket {socket!r} of {part.name!r} is occupied (by {holder!r}); nothing changed.")


def mated(parent, parent_part, parent_built, child, child_part, child_built, stated, how="on"):
    """(parent socket, child socket) of the connection `stated` between two built parts, or a refusal that names
    it: a roll that is not a number, a socket name a part does not have, or sockets core.mate_refusal will not
    mate. The parts may be of two kits: they mate when both kits declare the socket's type alike. A closure is
    checked here too (how "closing on"), the part it names as the parent."""
    if stated[2] is None or stated[3] is None:
        raise Refused(f"{child.name!r} on {parent.name!r}: its {ROLL if stated[2] is None else SLIDE} is not a number: detach it and attach it again; nothing changed.")
    try:
        sockets = core.joint(parent_part, parent_built, stated[1], child_part, child_built, stated[0])
        kits = (parent_part["kit"], child_part["kit"])
        refusal = core.mate_refusal(core.load_kit(kits[0])["socketTypes"], *sockets,
                                    None if kits[0] == kits[1] else core.load_kit(kits[1])["socketTypes"], kits)
    except core.KitError as error:
        refusal = str(error)
    if refusal:
        raise Refused(f"{child.name!r} {how} {parent.name!r}: {refusal}; nothing changed.")
    return sockets


def seat(child, basis) -> None:
    """Write an attached child's derived matrix_basis, under an identity parent inverse."""
    child.matrix_parent_inverse = Matrix.Identity(4)
    child.matrix_basis = Matrix(np.asarray(basis).tolist())


def connection_checks(entries) -> list:
    """What write_connections writes for `entries`, each checked: (child, parent, sockets, socket, parent socket,
    roll, slide, DOF kind, record). An entry is (child, parent, mated()'s sockets for `stated`, stated, the joint
    record to state or None to keep the one the child states). Refuses, naming the connection, a record its DOF
    kind may not carry (record_refusal), a slide on a connection that is not prismatic, and a value with no
    representative inside the limits (core.within), naming value and limits; the value answered is that
    representative. Writes nothing."""
    checked = []
    for child, parent, sockets, stated, record in entries:
        kind, (socket, parent_socket, roll, slide) = dof(parent, sockets[0]), stated
        record, here = joint_record(child) if record is None else record, f"{child.name!r} on {parent.name!r}"
        refusal = record_refusal(kind, sockets[0]["type"], record)
        if refusal is None and kind != "prismatic" and slide != 0.0:
            refusal = f"socket type {sockets[0]['type']!r} is {kind or 'rigid'}: only a prismatic connection slides"
        if refusal is None and record["limits"] is not None:
            value = roll if kind == "revolute" else slide
            inside = core.within(value, *record["limits"], kind == "revolute")
            if inside is None:
                refusal = (f"its {'roll' if kind == 'revolute' else 'slide'} {value:.6g} is outside the joint's limits "
                           f"{record['limits'][0]:.6g} to {record['limits'][1]:.6g}")
            roll, slide = (inside, slide) if kind == "revolute" else (roll, inside)
        if refusal:
            raise Refused(f"{here}: {refusal}; nothing changed.")
        checked.append((child, parent, sockets, socket, parent_socket, roll, slide, kind, record))
    return checked


def write_checks(entries) -> list:
    """Every check a write of `entries` must pass, and what it writes (connection_checks): each entry's own, then
    the one-driver rule over the scene as the entries would leave it (one_driver). write_connections asks before
    it writes; set_params asks before it rebuilds a mesh, so each refusal leaves the scene as it stood."""
    checked = connection_checks(entries)
    one_driver({child: (parent, kind, record) for child, parent, _, _, _, _, _, kind, record in checked})
    return checked


def write_connections(entries) -> None:
    """State connections and seat them, all or none: each child's parent, its derived matrix_basis, its three
    properties and its joint record, kit_follows and its driver pointer with it. Every entry is checked
    (write_checks) before any is written, so one refusal leaves every part as it stood. attach, set_params,
    roll, aim, reach, slide, joint and follow write a connection here and nowhere else, so what a joint record may
    be, and that a follower's value is written with its driver's, is decided here. So is the one-driver rule:
    write_checks reads the scene as these entries would leave it (one_driver) before any is written, whatever the
    action."""
    for child, parent, sockets, socket, parent_socket, roll, slide, kind, record in write_checks(entries):
        child.parent = parent
        seat(child, core.mate(*sockets, roll, slide))
        child[SOCKET], child[PARENT_SOCKET], child[ROLL] = socket, parent_socket, roll
        (lo, hi), follows = record["limits"] or (None, None), record["follows"]
        for key, value in ((SLIDE, slide if kind == "prismatic" else None), (LIMIT_MIN, lo), (LIMIT_MAX, hi), (MECHANISM, record["mechanism"]),
                           (COMPLIANCE, record["compliance"] and json.dumps(record["compliance"], sort_keys=True))):
            if value is not None:
                child[key] = value
            elif key in child:
                del child[key]
        for key in (FOLLOWS, FOLLOWS_DRIVER):
            if key in child and (follows is None or follows["driver"] is None and key == FOLLOWS_DRIVER):
                del child[key]
        if follows is not None:
            child[FOLLOWS] = json.dumps({key: follows[key] for key in ("kind", "k", "offset") if follows[key] is not None}, sort_keys=True)
        if follows is not None and follows["driver"] is not None:
            child[FOLLOWS_DRIVER] = follows["driver"]


def write_connection(child, parent, sockets, stated, record=None) -> None:
    """write_connections for one connection."""
    write_connections([(child, parent, sockets, stated, record)])


def followers(driver) -> list:
    """The parts whose connection states that it follows `driver`, by name."""
    return sorted((o for o in bpy.data.objects if o.get(FOLLOWS_DRIVER) == driver and o.users_collection and joint_record(o)["follows"] is not None),
                  key=lambda o: o.name)


def loop_drivers(closing, parent=None, joint=None):
    """What the two ends of the loop `closing` closes depend on beside its driver: (driver, (the base, the part
    closed on), {another driver: why}), or None for a loop that is derived by nothing (its driver is gone or states
    no DOF connection, it closes on nothing, or its parent does not follow with it). Each revolute or prismatic
    joint between an end and the nearest part both ends hang from (or the root, when they share none) is the
    driver, follows it, or is held by limits of one value; one that follows another driver, or follows nothing and
    has travel, is another driver. A joint both ends hang from moves them together and is not counted. The one
    reading of the rule: one_driver refuses a write by it, reading the scene as the write would leave it (`parent`
    and `joint` are then its own), and a report reads the scene as it stands (follows_report, the joints
    report's manyDrivers), so a loop with a second driver that no write made is told by every read of it."""
    if parent is None:
        def parent(o):
            return o.parent
    if joint is None:
        def joint(o):
            kind = connection_kind(o)[0]
            record = joint_record(o) if kind is not None else None
            return (kind, record["limits"], record["follows"]) if kind is not None else (None, None, None)
    follows, upper, to = joint(closing)[2], parent(closing), closure(closing)[1]
    driver = follows["driver"] if follows is not None and follows["kind"] == "loop" else None
    if driver is None or to is None or upper is None or parent(upper) is None or joint(driver)[0] is None or joint(upper)[2] != follows:
        return None
    ends, chains = (parent(upper), to), [[], []]  # each end and what it hangs from, up to the root
    for found, o in zip(chains, ends):
        while o is not None:
            found.append(o)
            o = parent(o)
    others = {}  # {a part whose pose moves one end against the other, and is not the driver: why}
    for o in (o for found in chains for o in found if not (o in chains[0] and o in chains[1])):
        kind, limits, its = joint(o)
        if kind is None or o == driver or its is not None and its["driver"] in (None, driver):
            continue
        if its is not None:
            others.setdefault(its["driver"], f"{o.name!r} follows it")
        elif limits is None or limits[0] < limits[1]:  # limits of one value hold a joint still
            others.setdefault(o, "it follows nothing and its joint has travel, so it is posed by hand")
    return driver, ends, dict(sorted(others.items(), key=lambda item: item[0].name))


def one_driver(stating: dict) -> None:
    """The one-driver rule, over each loop a write touches, as it would stand after the write: the driver of a loop
    is the only input its two ends (the parent follower's parent, and the part closed on) depend on. `stating` is
    {part: (its parent, its connection's DOF kind, its joint record)} for each connection about to be written, and
    (None, None, None) for one about to be cleared; every other part is read from the scene. A write touches a loop
    when a part in `stating` is the closing follower, the part closed on or the driver, or one of those hangs from
    it: nothing else can change what the loop's ends depend on, so no other loop is read, and a loop that already
    has a second driver refuses the writes that touch it and no others. Each revolute or
    prismatic joint between an end and the nearest part both ends hang from (or the root, when they share none) is
    the driver, follows it, or is held by limits of one value: a pin with no travel, which is what a real torque
    link's lug is, there to stop the rod rolling in its barrel. A joint there that follows another driver, or that
    follows nothing and has travel, is a second driver: a pose of it would open the loop, so the write is refused
    naming the loop's driver and each other one. A joint both ends hang from moves them together and is not
    counted. A loop whose driver is gone or states no DOF connection is derived by nothing and is not read; it is
    read again by the attach that gives the driver a connection. write_checks (every write of a connection,
    and set_params before it rebuilds a mesh), detach and parent_refusal (Brokkr's setObjectParent) ask here
    before they write, so no action (attach, detach, clearing a follower, limits widened or cleared, any pose, a
    new follow, set_params, a new parent) gives a loop a second driver, and a loop edited by hand into one is
    refused the next write that touches it. Which joints are drivers is loop_drivers' reading, the one the reports
    take of the scene as it stands."""
    known, kits, hangs = {}, {}, {}  # each part's joint and each kit file are read once; hangs: {part: whether it, or a part it hangs from, is in stating}

    def parent(o):
        return stating[o][0] if o in stating else o.parent

    def joint(o) -> tuple:
        """(DOF kind, limits, follows) of the connection a part would state."""
        if o not in known:
            kind, record = stating[o][1:] if o in stating else (connection_kind(o, kits)[0], None)
            if kind is not None and o not in stating:
                record = joint_record(o, kits)
            known[o] = (kind, record["limits"], record["follows"]) if kind is not None else (None, None, None)
        return known[o]

    def touched(o) -> bool:
        """Whether a part, or one it hangs from, is in `stating`: each part is walked once a call."""
        walked = []
        while isinstance(o, bpy.types.Object) and o not in hangs and o not in stating:
            walked.append(o)
            o = parent(o)
        answer = isinstance(o, bpy.types.Object) and (o in stating or hangs[o])
        hangs.update(dict.fromkeys(walked, answer))
        return answer

    for closing in sorted((o for o in bpy.data.objects if CLOSE in o and (FOLLOWS in o or o in stating)), key=lambda o: o.name):
        if not (touched(closing) or touched(closing.get(CLOSE_TO)) or touched(closing.get(FOLLOWS_DRIVER))) or not closing.users_collection:
            continue  # this write changes nothing the loop's ends depend on (the pointers are read as stored: users_collection searches the scene, so it is asked of a touched loop alone)
        driver, ends, others = loop_drivers(closing, parent, joint) or (None, None, None)
        if others:
            raise Refused(f"the two ends of the loop {closing.name!r} closes, {ends[0].name!r} (the base) and {ends[1].name!r} (closed on), depend on more than one driver: {driver.name!r} and "
                          f"{', '.join(f'{o.name!r} ({why})' for o, why in others.items())}. A follower takes its value from "
                          "one driver, and a pose of another would open the loop: every joint between the two ends is the driver, follows it, or is held by "
                          f"limits of one value. Give it that first, or clear the loop (brokkr_kitbash.follow on {closing.name!r} with record null); nothing changed.")


def brokkr_parent_refusal(obj, parent) -> str | None:
    """Why an object may not be given `parent` (None clears it), or None when it may: the one-driver rule over the
    loops the object is part of or stands above (one_driver), as they would stand, the object's stated connection
    read on its new parent. An object no loop hangs from is given any parent, whatever else the scene holds. Brokkr's setObjectParent asks
    every enabled add-on that defines this name before it writes a parent, so a new parent that would give a
    stated loop a second driver is refused there and then. Nothing else is asked: a parent that only leaves a
    connection not holding is drift, and reports show it."""
    kind = connection_kind(obj, None, parent)[0] if SOCKET in obj else None
    try:
        one_driver({obj: (parent, kind, joint_record(obj, None, parent) if kind is not None else None)})
    except (Refused, core.KitError) as error:
        return str(error)
    return None


def loop_pair(obj, stating=None):
    """(the parent follower, the closing follower) of the loop a loop follower is one of, or None when it has no
    partner. The closing follower states the closure and its parent is the other: both follow one driver as a
    loop, and the parent follower states no closure (follow and close keep it so)."""
    def loop_of(o):
        follows = (stating or {}).get(o) or joint_record(o)["follows"]
        return follows["driver"] if follows is not None and follows["kind"] == "loop" else None
    driver = loop_of(obj)
    if driver is None:
        return None
    if CLOSE in obj:
        return (obj.parent, obj) if obj.parent is not None and CLOSE not in obj.parent and loop_of(obj.parent) == driver else None
    closing = [child for child in sorted(attached(obj), key=lambda o: o.name) if CLOSE in child and loop_of(child) == driver]
    return (obj, closing[0]) if closing else None


def driven(driver, sockets, stated, roll: float, slide: float, record, stating=None) -> tuple[list, list]:
    """(the entries write_connections takes, [{part, value}]) for a connection given a new value and everything
    that follows it: the one place a follower's value is derived. `stating` is {part: follows} for followers a
    follow is about to state. With no follower the entry is the connection's own. With some, the driver steps from
    its stated value to the new one in ceil(|change| / step) steps (ROLL_STEP degrees, FOLLOW_SLIDE_STEP metres; at
    least one, so posing a driver where it stands derives its followers again), and each step places ratio followers
    (k x the driver's value + offset) and then solves each loop (core.close_loop, seeded by the step before) in an
    order where a loop's base and the part it closes on are placed before it. Worlds are composed from stated mates
    and the scene's matrices; nothing is written. Only the last step is answered. Refuses a ratio whose driver
    states no limits, a loop without its partner or its closure, loops that wait on each other, and what close_loop
    refuses, naming the driver's value and the closing part."""
    stating, kits = stating or {}, {}
    own = (driver, driver.parent, sockets, (stated[0], stated[1], roll, slide), record)
    found = sorted({*followers(driver), *stating}, key=lambda o: o.name)
    kind = dof(driver.parent, sockets[0])
    if not found or kind is None:
        return [own], []
    *_, roll, slide, _, record = connection_checks([own])[0]  # the driver's value as it will be written, or its refusal
    revolute = kind == "revolute"
    old, new = (stated[2], roll) if revolute else (stated[3], slide)
    change = core._wrapped(new - old) if revolute and record["limits"] is None else new - old
    count = max(1, math.ceil(abs(change) / (ROLL_STEP if revolute else FOLLOW_SLIDE_STEP)))

    def read(obj):
        part, built = built_part(obj, kits)
        said = link(obj)
        if said is None or obj.parent is None:
            raise Refused(f"{obj.name!r} follows {driver.name!r} and states no connection: brokkr_kitbash.follow with record null clears it; nothing changed.")
        mates = mated(obj.parent, *built_part(obj.parent, kits), obj, part, built, said)
        return mates, dof(obj.parent, mates[0]), said, {**joint_record(obj), **({"follows": stating[obj]} if obj in stating else {})}

    links = {obj: read(obj) for obj in found}
    links[driver] = (sockets, kind, stated, record)
    ratios, loops = [obj for obj in found if links[obj][3]["follows"]["kind"] == "ratio"], []
    if ratios and record["limits"] is None:
        raise Refused(f"{driver.name!r} on {driver.parent.name!r}: {ratios[0].name!r} follows it by ratio, and a ratio's driver states limits (its value is then "
                      "one number, not one of many a turn apart): give it limits with brokkr_kitbash.joint; nothing changed.")
    for obj in found:
        if obj in ratios or CLOSE not in obj and loop_pair(obj, stating) is not None:
            continue
        pair, closing = loop_pair(obj, stating), closure(obj)
        if pair is None or closing is None or closing[1] is None:
            raise Refused(f"{obj.name!r} follows {driver.name!r} as a loop and has no {'partner (a closing part and its parent, both following the driver)' if pair is None else 'part to close on'}: "
                          "brokkr_kitbash.follow with record null clears it; nothing changed.")
        other_part, other_built = built_part(closing[1], kits)
        there, here = mated(closing[1], other_part, other_built, obj, *built_part(obj, kits), (closing[0], closing[2], 0.0, 0.0), "closing on")
        joints = [({**links[o][0][0], "matrix": links[o][0][0]["matrix"] @ core._roll(links[o][2][2])} if links[o][1] == "prismatic" else links[o][0][0],
                   links[o][0][1], links[o][1]) for o in pair]
        loops.append({"pair": pair, "base": pair[0].parent, "to": closing[1], "there": there, "here": here, "joints": joints,
                      "seed": tuple(links[o][2][2] if links[o][1] == "revolute" else links[o][2][3] for o in pair)})

    def above(obj) -> set:
        found = set()
        while obj is not None:
            found.add(obj)
            obj = obj.parent
        return found

    ordered, waiting = [], list(loops)  # a loop waits on every loop one of whose pair is its base, the part it closes on, or above either
    while waiting:
        ready = [loop for loop in waiting if not any(set(other["pair"]) & (above(loop["base"]) | above(loop["to"])) for other in waiting if other is not loop)]
        if not ready:
            raise Refused(f"{driver.name!r}: the loops closing at {', '.join(repr(loop['pair'][1].name) for loop in waiting)} each wait on another: "
                          "a loop's base and the part it closes on are placed before it is solved; nothing changed.")
        ordered.append(ready[0])
        waiting.remove(ready[0])
    values = {}

    def world(obj, memo):
        if obj not in memo:
            if obj.parent is None:
                memo[obj] = np.array(obj.matrix_world, dtype=np.float64)
            elif obj in values:
                memo[obj] = world(obj.parent, memo) @ core.mate(*links[obj][0], *values[obj])
            else:  # it moves with its parent as it stands on it
                memo[obj] = world(obj.parent, memo) @ np.linalg.inv(np.array(obj.parent.matrix_world, dtype=np.float64)) @ np.array(obj.matrix_world, dtype=np.float64)
        return memo[obj]

    def valued(obj, value):
        return (value, links[obj][2][3]) if links[obj][1] == "revolute" else (links[obj][2][2], value)

    for step in range(1, count + 1):
        at = new if step == count else old + change * step / count
        values = {driver: valued(driver, at)}
        for obj in ratios:
            values[obj] = valued(obj, links[obj][3]["follows"]["k"] * at + links[obj][3]["follows"]["offset"])
        for loop in ordered:
            memo = {}
            try:
                loop["seed"], _ = core.close_loop(world(loop["base"], memo), loop["joints"], loop["here"], world(loop["to"], memo) @ loop["there"]["matrix"], loop["seed"])
            except core.KitError as error:
                raise Refused(f"{driver.name!r} at {at:.6g}: the loop {loop['pair'][1].name!r} closes on {loop['to'].name!r} ({loop['pair'][0].name!r} and "
                              f"{loop['pair'][1].name!r} follow): {error}; nothing changed.") from None
            for obj, value in zip(loop["pair"], loop["seed"]):
                values[obj] = valued(obj, value)
    entries, moved = [own], []
    for obj in (*ratios, *(obj for loop in ordered for obj in loop["pair"])):
        mates, its_kind, said, its_record = links[obj]
        value = values[obj][0] if its_kind == "revolute" else values[obj][1]
        if its_kind == "revolute" and its_record["limits"] is None:
            value = core._wrapped(value)  # a derived roll has no turn to keep
        entries.append((obj, obj.parent, mates, (said[0], said[1], *valued(obj, value)), its_record))
        moved.append({"part": obj.name, "value": round(value, 6)})
    return entries, moved


def follows_report(obj, record: dict, kind, stated) -> dict | None:
    """None for a connection that follows nothing, else {driver, kind, k, offset, holds, reason}. A ratio holds when
    the value stands within HELD of k x the driver's + offset (a roll: of a turn of it); a loop when its two ends
    depend on its one driver (loop_drivers) and the closure its closing part states holds: a loop with a second
    driver (limits widened by hand, a saved file) reads false and names each, whether or not the closure stands
    closed, since a pose of the other would open it. holds is false with a reason when the driver is gone or states no DOF connection.
    Derived at each report; stored nowhere."""
    follows = record["follows"]
    if follows is None:
        return None
    driver = follows["driver"]
    row = {"driver": driver and driver.name, "kind": follows["kind"], "k": follows["k"], "offset": follows["offset"], "holds": False, "reason": None}
    said, driver_kind = (link(driver), connection_kind(driver)[0]) if driver is not None else (None, None)
    if driver is None:
        row["reason"] = "the driver is gone: deleted, or in no collection"
    elif said is None or driver_kind is None or said[2] is None or said[3] is None:
        row["reason"] = "the driver states no DOF connection"
    elif follows["kind"] == "ratio":
        want = follows["k"] * (said[2] if driver_kind == "revolute" else said[3]) + follows["offset"]
        off = abs(core._wrapped(stated[2] - want)) if kind == "revolute" else abs(stated[3] - want)
        if off > HELD:
            row["reason"] = f"its value stands {off:.6g} from k x the driver's + offset: pose the driver"
    else:
        pair = loop_pair(obj)
        found = closure_report(pair[1], *built_part(pair[1])) if pair is not None else None
        others = (loop_drivers(pair[1]) or (None, None, {}))[2] if pair is not None else {}
        if found is None:
            row["reason"] = "its loop has no partner: a closing part and its parent, both following the driver"
        elif others:
            row["reason"] = (f"the loop {pair[1].name!r} closes has more than one driver: {driver.name!r} and {', '.join(f'{o.name!r} ({why})' for o, why in others.items())}. "
                             "Hold that joint by limits of one value, have it follow the driver, or clear the loop (brokkr_kitbash.follow with record null)")
        elif not found["holds"]:
            row["reason"] = f"the closure {pair[1].name!r} states does not hold ({found['reason']}): pose the driver"
    row["holds"] = row["reason"] is None
    return row


def connection_report(obj, part, built):
    """None for a part that states no connection, else what it states and whether it holds: the parent is a kit
    part, both sockets exist, the roll is a number, the parent inverse is the identity and the child
    stands within HELD of core.mate. A child moved or re-parented by another action reads holds false until
    set_params seats it again. With it the joint record: dof (the parent socket's type's: revolute, prismatic or
    null for rigid), slide, limits, mechanism, compliance, and within, false only for a value written by hand
    outside its limits; and follows (follows_report), null for a connection that follows nothing."""
    stated = link(obj)
    if stated is None:
        return None
    record = joint_record(obj)
    row = {"parent": obj.parent.name if obj.parent else None, "socket": stated[0], "parentSocket": stated[1],
           "roll": None if stated[2] is None else round(stated[2], 6), "residual": None, "holds": False,
           "dof": None, "slide": None if stated[3] is None else round(stated[3], 6), "limits": record["limits"] and [round(v, 6) for v in record["limits"]],
           "mechanism": record["mechanism"], "compliance": record["compliance"], "within": True, "follows": None}
    try:
        if obj.parent is None or stated[2] is None or stated[3] is None:
            return row
        parent_part, parent_built = built_part(obj.parent)
        parent_socket, socket = core.joint(parent_part, parent_built, stated[1], part, built, stated[0])
        row["dof"] = dof(obj.parent, parent_socket)
    except (Refused, core.KitError):
        return row
    if record["limits"] is not None and row["dof"] is not None:
        row["within"] = core.within(stated[2] if row["dof"] == "revolute" else stated[3], *record["limits"], row["dof"] == "revolute") is not None
    row["follows"] = follows_report(obj, record, row["dof"], stated)
    row["residual"] = round(core.residual(obj.parent.matrix_world, parent_socket, obj.matrix_world, socket, stated[2], stated[3]), 9)
    row["holds"] = bool(np.abs(np.array(obj.matrix_parent_inverse) - np.eye(4)).max() <= HELD and row["residual"] <= HELD)
    return row


def closure_report(obj, part, built, held=None, kits=None):
    """None for a part that states no closure, else what it states, whether it holds and, when it does not, why
    not: the other part is gone (`to` null); it is not a part this one can be read against (not a kit part,
    scaled, or without that socket); another part's closure names the same socket (a duplicated
    closing part); or the two sockets stand more than HELD from meeting (core.closure_residual). Derived at each
    report; stored nowhere. `held` is closers() and `kits` kit_part_of's, for a caller that reports many."""
    stated = closure(obj)
    if stated is None:
        return None
    row = {"to": None, "socket": stated[0], "toSocket": stated[2], "residual": None, "holds": False, "reason": None}
    if stated[1] is None:
        row["reason"] = "the part it closed on is gone: deleted, or in no collection"
        return row
    row["to"] = stated[1].name
    try:
        other_part, other_built = built_part(stated[1], kits)
        there, here = core.joint(other_part, other_built, stated[2], part, built, stated[0])
    except (Refused, core.KitError) as error:
        row["reason"] = str(error)
        return row
    row["residual"] = round(core.closure_residual(stated[1].matrix_world, there, obj.matrix_world, here), 9)
    rivals = [o.name for o in (closers() if held is None else held).get((stated[1], stated[2]), []) if o != obj]
    if rivals:
        row["reason"] = f"socket {stated[2]!r} of {stated[1].name!r} is also closed on by {rivals[0]!r}: one of them was copied; detach one"
    elif row["residual"] > HELD:
        row["reason"] = f"the two sockets stand {row['residual']:.6g} m apart"
    row["holds"] = row["reason"] is None
    return row


def scene_closures(context, report: dict, ends=()) -> list:
    """Every closure stated in the scene as {part, to, holds}, for a set_params report: a change of params can open
    a closure anywhere below the part. The closures `ends` are parts of come first, then those that do not hold,
    then the rest, each by name, trimmed to a receipt by fitted."""
    held, kits, rows = closers(), {}, []
    for obj in (o for o in context.scene.objects if o.type == "MESH" and CLOSE in o):
        try:
            found = closure_report(obj, *built_part(obj, kits), held, kits)
        except (Refused, core.KitError):  # the closing part itself cannot be read (scaled)
            found = {"to": closure(obj)[1].name if closure(obj)[1] else None, "holds": False}
        rows.append((obj not in ends and closure(obj)[1] not in ends, found["holds"], obj.name, {"part": obj.name, "to": found["to"], "holds": found["holds"]}))
    return fitted(report, "closures", [row for *_, row in sorted(rows, key=lambda r: r[:3])])


def part_report(obj, part, built) -> dict:
    """A part as the scene has it. Reads stored properties and matrices only: no modifier is evaluated. `faces` is the
    live mesh's count, frozen or not; a frozen part adds `evaluated`, the count of the frozen mesh it carries. A frozen
    part with a modifier shown again (by hand: no action does it) is `dirty`, the modifiers named, and not `frozen`:
    Blender applies them on top of the frozen mesh, so what it shows and exports is not what was frozen."""
    held = obj.get(FROZEN)
    report = {"object": obj.name, "kit": part["kit"], "part": part["name"], "params": built.params,
              "faces": len((held if isinstance(held, bpy.types.Mesh) else obj.data).polygons), "shells": built.shell_count, "bevel": round(built.bevel, 6),
              "sockets": core.socket_rows(built.sockets, np.array(obj.matrix_world)),
              "connection": connection_report(obj, part, built), "closure": closure_report(obj, part, built),
              "frozen": FROZEN in obj and not shown(obj)}
    if FROZEN in obj:
        report["evaluated"] = {"faces": len(obj.data.polygons)}
        if shown(obj):
            report["dirty"] = shown(obj)
    return report


def shown(obj) -> list:
    """The modifiers Blender evaluates for the object, in a viewport or a render, by name."""
    return [modifier.name for modifier in obj.modifiers if modifier.show_viewport or modifier.show_render]


def live(obj, doing: str) -> None:
    """Refuses a frozen object: its mesh is its frozen evaluation and its modifiers are off, so a write would land on
    a mesh thaw discards, or under a stack nothing evaluates. A dirty one is named dirty, as its report names it."""
    if FROZEN in obj:
        dirty = shown(obj)
        raise Refused(f"{obj.name!r} is frozen" + (f" and dirty ({', '.join(dirty)} shown again)" if dirty else "")
                      + f", and {doing} it needs its live mesh and modifiers: thaw it first; nothing changed.")


def hold(obj=None, frozen=None) -> None:
    """The one writer of the frozen state: kit_frozen on an object, and kit_kept and the fake user on a live mesh.
    Given an object and its frozen mesh, the object takes that mesh and its kit_frozen takes the live one; given an
    object alone, its live mesh comes back from kit_frozen, which goes. Then, given one or not, every live mesh is
    settled against the objects there are. One that a frozen object holds has a fake user and kit_kept, a pointer to
    that object's frozen mesh. One that no kit_frozen points at loses both and is Blender's to purge, unless an object
    still carries the frozen mesh its kit_kept names: that object's kit_frozen was lost by hand, and thaw names the
    mesh. So a deleted frozen object releases its live mesh, by an action or by hand, and a hand edit of either
    property is put right or reported. The fake user is this function's alone: one she gave a live mesh herself goes
    when the mesh is released. Writes only what differs, so settled() may call it after every depsgraph update."""
    if obj is not None:
        hold()  # what a hand edit left is settled against the holders as they were, before this write changes them
        if frozen is None:
            obj.data = obj[FROZEN]
            del obj[FROZEN]
        else:
            obj[FROZEN], obj.data = obj.data, frozen
    carried, holders = set(), {}
    for other in bpy.data.objects:
        if other.type == "MESH":
            carried.add(other.data.as_pointer())
            held = other.get(FROZEN)
            if isinstance(held, bpy.types.Mesh):
                holders.setdefault(held.as_pointer(), []).append(other.data)
    for held in bpy.data.meshes:
        carrying, kept = holders.get(held.as_pointer()), held.get(KEPT)
        if carrying:
            if not (isinstance(kept, bpy.types.Mesh) and kept in carrying):
                held[KEPT] = carrying[0]
            if not held.use_fake_user:
                held.use_fake_user = True
        elif KEPT in held and not (isinstance(kept, bpy.types.Mesh) and kept.as_pointer() in carried):
            del held[KEPT]
            held.use_fake_user = False


@bpy.app.handlers.persistent
def settled(*_) -> None:
    """After a depsgraph update and before a save: hold() with no object. A frozen object deleted by any means, the
    bridge's deleteObject or a key press, is seen here."""
    hold()


def kept_for(obj) -> list:
    """The live meshes whose kit_kept names the mesh this object carries, by name."""
    return sorted(mesh.name for mesh in bpy.data.meshes if isinstance(mesh.get(KEPT), bpy.types.Mesh) and mesh[KEPT] == obj.data)


def own_mesh(obj, doing: str) -> None:
    if obj.data.users > 1:
        raise Refused(f"{obj.name!r} shares its mesh {obj.data.name!r} with {obj.data.users - 1} other user(s): {doing} it would change "
                      "them while their params stay. Give it its own mesh (place_part a new part) and set that; nothing changed.")


def operation_collection(target, operation: str, make: bool = False):
    """The collection whose mesh objects the target's Kit <Operation> Boolean modifier cuts with, or None when the
    target has no such modifier. With `make`, the modifier (Exact, self-intersection on, materials transferred) and
    its collection are made: the modifier goes above the Kit Bevel and above the Kit modifier of any later
    operation, so the stack reads difference, union, intersect, bevel. The one way a cutter comes to cut a target:
    boolean and cut add to this collection, and booleans() reads it."""
    name = "Kit " + operation.title()
    modifier = target.modifiers.get(name)
    if modifier is None:
        if not make:
            return None
        modifier = target.modifiers.new(name, "BOOLEAN")
        modifier.operation, modifier.operand_type, modifier.solver, modifier.use_self = operation, "COLLECTION", "EXACT", True
        modifier.material_mode = "TRANSFER"  # with the default (INDEX) the result gains an empty material slot for a cutter that has no materials
        names = [m.name for m in target.modifiers]
        below = [names.index(n) for n in [BEVEL] + ["Kit " + o.title() for o in OPERATIONS[OPERATIONS.index(operation) + 1:]] if n in names]
        if below:  # cut first, then bevel the cut's edges with the rest
            target.modifiers.move(len(names) - 1, min(below))
    if modifier.collection is None and make:
        modifier.collection = bpy.data.collections.new(f"{target.name} {operation.lower()}")
    return modifier.collection


def booleans(obj) -> list:
    """What cuts a target, as {cutter, operation} rows: difference, then union, then intersect, each in the order
    its cutters were added."""
    return [{"cutter": cutter.name, "operation": operation} for operation in OPERATIONS
            for cutter in getattr(operation_collection(obj, operation), "objects", ())]


def uncut(target, cutter) -> None:
    """Refuses a cutter that already cuts the target, under any operation."""
    for operation in OPERATIONS:
        if cutter in getattr(operation_collection(target, operation), "objects", ())[:]:
            raise Refused(f"{cutter.name!r} already cuts {target.name!r} (its Kit {operation.title()} modifier's collection); nothing changed.")


def evaluated_of(context, obj):
    """(depsgraph, obj with its modifier stack evaluated). An Exact Boolean costs from a few tenths of a second (a
    kit part) to a few seconds (a subdivided shell), so only boolean, freeze (through evaluable) and ribs call this; no report does."""
    depsgraph = context.evaluated_depsgraph_get()
    return depsgraph, obj.evaluated_get(depsgraph)


def evaluable(context, obj):
    """evaluated_of, for an object Blender evaluates: refuses one the evaluated depsgraph does not hold, which has no
    evaluated mesh to cast at, cut or freeze. Membership of the depsgraph is the test, whatever keeps the object out
    of it. Every action that evaluates calls this before its first write."""
    depsgraph, evaluated = evaluated_of(context, obj)
    if not evaluated.is_evaluated:
        raise Refused(f"Blender does not evaluate {obj.name!r} in this view layer: it is disabled in viewports, or in no collection the "
                      "view layer shows. Enable it, or link it to the scene; nothing changed.")
    return depsgraph, evaluated


def measured(mesh) -> dict:
    """Faces, signed volume (overlapping shells count twice) and edges that do not join exactly two faces."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    row = {"faces": len(bm.faces), "volume": round(bm.calc_volume(signed=True), 9), "nonManifoldEdges": sum(1 for e in bm.edges if not e.is_manifold)}
    bm.free()
    return row


def carried_materials(mesh, old, new):
    """Per-face material indices for a rebuilt mesh, or None when there is nothing to carry: each shape of the part
    keeps the index most of its faces had (the lowest on a tie), since faces do not survive a change of segments
    or counts but shapes do. A mesh that is no longer the old build (edited by hand) carries nothing."""
    if old is None or len(mesh.polygons) != len(old.counts):
        return None
    index = np.zeros(len(old.counts), dtype=np.int32)
    mesh.polygons.foreach_get("material_index", index)
    if not index.any():
        return None
    carried = np.zeros(len(new.counts), dtype=np.int32)
    for shape in np.unique(old.shape):
        carried[new.shape == shape] = np.bincount(index[old.shape == shape]).argmax()
    return carried


def bounded(report: dict, advice: str) -> dict:
    size = len(json.dumps(report, separators=(",", ":")))
    if size > REPORT_LIMIT:
        raise Refused(f"The report is {size} characters, over the {REPORT_LIMIT} a receipt carries: {advice}.")
    return report


def fitted(report: dict, key: str, rows: list, beside=None) -> list:
    """The rows of one list of a report that fit what a receipt carries beside the rest of the report, in order; those
    left off the end are counted in report[key + 'Omitted']. The one rule that trims a report's rows to a receipt:
    the scene keeps what the rows would have said. `beside(row)` is what a caller adds to the report for a row it
    keeps (joints: its id in `unlimited`), counted with the row."""
    kept, size = [], len(json.dumps(report, separators=(",", ":"))) + 2 * len(key) + 24
    for row in rows:
        extra = None if beside is None else beside(row)
        size += sum(len(json.dumps(value, separators=(",", ":"))) + 1 for value in (row, extra) if value is not None)
        if size > REPORT_LIMIT:
            report[key + "Omitted"] = len(rows) - len(kept)
            break
        kept.append(row)
    return kept


def place_cutters(context, target, specs) -> list:
    """Place a cutters part for each spec ({name, part, origin, direction} and optionally params, up, roll, axis; the
    vectors in the target's own frame) and add them to the target's difference Boolean; [(cutter, part, built)].
    Every refusal comes before any write. The rays are cast in one evaluation of the target with its Kit Booleans
    off, the surface as designed and not as already cut: a second cut on the ray of a through bay lands where the
    first did, and no Boolean is evaluated here. Blender evaluates the changed target once after the action, however
    many cutters it placed."""
    rigid(target)
    live(target, "cutting")
    kit, made, names = core.load_kit(CUTTERS), [], set()
    for spec in specs:
        name = spec["name"]
        if name in bpy.data.objects or name in names:
            raise Refused(f"An object named {name!r} exists{' in this call' if name in names else ''}; nothing changed.")
        names.add(name)
        part = core.part(kit, spec["part"])
        built = core.build(part, core.parse_params(spec.get("params", "")))
        if Vector(spec["direction"]).length == 0.0:
            raise Refused(f"{name!r}: the ray's direction is zero; nothing changed.")
        made.append((part, built))
    cuts = [m for m in (target.modifiers.get("Kit " + operation.title()) for operation in OPERATIONS) if m is not None and m.show_viewport]
    try:
        for modifier in cuts:
            modifier.show_viewport = False
        depsgraph, _ = evaluable(context, target)
        tree = BVHTree.FromObject(target, depsgraph)
    finally:
        for modifier in cuts:
            modifier.show_viewport = True
    frames = []
    for spec in specs:
        origin, direction, axis = Vector(spec["origin"]), Vector(spec["direction"]), Vector(spec.get("axis", (0.0, 0.0, 0.0)))
        hit, normal, _, _ = tree.ray_cast(origin, direction.normalized())
        if hit is None:
            raise Refused(f"The ray from {tuple(round(v, 6) for v in origin)} along {tuple(round(v, 6) for v in direction)} misses {target.name!r}; nothing changed.")
        if normal.dot(direction) > 0:
            normal = -normal
        if axis.length > 0.0 and axis.dot(normal) <= 0.0:
            raise Refused(f"{spec['name']!r}: the axis {tuple(round(v, 6) for v in axis)} points into the surface (its normal there is "
                          f"{tuple(round(v, 6) for v in normal)}); nothing changed.")
        frames.append(core.surface_frame(hit, axis if axis.length > 0.0 else normal, spec.get("up", (0.0, 0.0, 1.0)), spec.get("roll", 0.0)))
    placed = []
    for spec, (part, built), frame in zip(specs, made, frames):
        mesh = bpy.data.meshes.new(spec["name"])
        write_mesh(mesh, built)
        cutter = bpy.data.objects.new(spec["name"], mesh)
        context.scene.collection.objects.link(cutter)
        sync_bevel(cutter, built.bevel)
        cutter[KIT], cutter[PART], cutter[PARAMS] = part["kit"], part["name"], json.dumps(built.params)
        cutter.parent = target
        cutter.matrix_world = target.matrix_world @ Matrix(frame.tolist())  # read by the report; no depsgraph update, which would evaluate the Boolean
        seat(cutter, frame)
        operation_collection(target, "DIFFERENCE", True).objects.link(cutter)
        placed.append((cutter, part, built))
    return placed


class BROKKR_KITBASH_OT_place_part(PolishOperator):
    """Place a kit part at the origin as a new mesh object: its geometry from the kit and params, a Bevel modifier
    when the part has a bevel, and the kit, part and params stored on the object"""
    bl_idname = "brokkr_kitbash.place_part"
    bl_label = "Place Kit Part"
    kit: bpy.props.StringProperty(name="Kit", default="mechanical")
    part: bpy.props.StringProperty(name="Part")
    object_name: bpy.props.StringProperty(name="Object")
    params: bpy.props.StringProperty(name="Params", description="name=value; name=value ... the rest take the part's defaults")

    @kit_work
    def work(self, context):
        part = core.part(core.load_kit(self.kit), self.part)
        if self.object_name in bpy.data.objects:
            raise Refused(f"An object named {self.object_name!r} exists; nothing changed.")
        built = core.build(part, core.parse_params(self.params))
        mesh = bpy.data.meshes.new(self.object_name)
        write_mesh(mesh, built)
        obj = bpy.data.objects.new(self.object_name, mesh)
        context.scene.collection.objects.link(obj)
        sync_bevel(obj, built.bevel)
        obj[KIT], obj[PART], obj[PARAMS] = part["kit"], part["name"], json.dumps(built.params)
        return part_report(obj, part, built)


class BROKKR_KITBASH_OT_set_params(PolishOperator):
    """Change params of a placed kit part and rebuild its mesh in place: its modifiers and material slots stay,
    each shape keeps its faces' material, the Bevel width follows, and its connection and those of the parts
    attached to it are seated again on the moved sockets, through write_connections (a value outside its joint's
    limits or a stray slide, written by hand, and a write that touches a loop with a second driver, are refused
    before anything changes); a closure is never seated and a
    follower never derived again, only reported"""
    bl_idname = "brokkr_kitbash.set_params"
    bl_label = "Set Kit Part Params"
    object_name: bpy.props.StringProperty(name="Object")
    params: bpy.props.StringProperty(name="Params", description="name=value; name=value ... the rest keep their stored values")

    @kit_work
    def work(self, context):
        obj = mesh_object(self.object_name)
        part, stored = kit_part_of(obj)
        live(obj, "setting params of")
        own_mesh(obj, "rebuilding")
        built = core.build(part, core.resolve_params(part, core.parse_params(self.params), stored))
        closing = closure(obj)  # a closure this part is an end of must still be one its new sockets may make; where they stand is only reported
        if closing is not None and closing[1] is not None:
            mated(closing[1], *built_part(closing[1]), obj, part, built, (closing[0], closing[2], 0.0, 0.0), "closing on")
        for other in closing_on(obj):
            mated(obj, part, built, other, *built_part(other), (closure(other)[0], closure(other)[2], 0.0, 0.0), "closing on")
        entries, stated = [], link(obj)  # every connection this part is an end of, checked against its new sockets and its joint record before anything is written
        if stated is not None:
            if obj.parent is None:
                raise Refused(f"{obj.name!r} states a connection and has no parent: detach it to clear the connection; nothing changed.")
            parent_part, parent_built = built_part(obj.parent)
            entries.append((obj, obj.parent, mated(obj.parent, parent_part, parent_built, obj, part, built, stated), stated, None))
        for child in attached(obj):
            child_part, child_built = built_part(child)
            entries.append((child, obj, mated(obj, part, built, child, child_part, child_built, link(child)), link(child), None))
        write_checks(entries)  # every refusal write_connections has, the one-driver rule with them, before the mesh is rebuilt
        try:
            old = core.build(part, stored)
        except core.KitError:  # stored params an edited kit no longer admits: nothing to map faces by
            old = None
        materials = carried_materials(obj.data, old, built)
        obj.data.clear_geometry()
        write_mesh(obj.data, built)
        if materials is not None:
            obj.data.polygons.foreach_set("material_index", materials)
            obj.data.update()
        sync_bevel(obj, built.bevel)
        obj[PARAMS] = json.dumps(built.params)
        write_connections(entries)  # deeper descendants follow through parenting: their sockets did not move
        if entries:
            context.view_layer.update()
        report = part_report(obj, part, built)
        report["closures"] = scene_closures(context, report, (obj,))
        return report


class BROKKR_KITBASH_OT_attach(PolishOperator):
    """Seat a socket of a kit part on a socket of another part, of its kit or of any kit whose socket types agree,
    and parent it there: origins together, normals opposed, turned by roll about the parent socket's normal"""
    bl_idname = "brokkr_kitbash.attach"
    bl_label = "Attach Kit Part"
    object_name: bpy.props.StringProperty(name="Object", description="The child: the part that moves")
    socket: bpy.props.StringProperty(name="Socket", description="The child's socket")
    parent_name: bpy.props.StringProperty(name="Parent")
    parent_socket: bpy.props.StringProperty(name="Parent Socket")
    roll: bpy.props.FloatProperty(name="Roll", default=0.0, min=-360.0, max=360.0,
                                  description="Degrees about the parent socket's normal, right-handed; at 0 the two sockets' ys line up")

    @kit_work
    def work(self, context):
        child, parent = mesh_object(self.object_name), mesh_object(self.parent_name)
        part, built = built_part(child)
        parent_part, parent_built = built_part(parent)
        if child == parent:
            raise Refused(f"{child.name!r} cannot be attached to itself; nothing changed.")
        if child.parent is not None:
            raise Refused(f"{child.name!r} has a parent, {child.parent.name!r}: detach it first (setObjectParent with an empty parent "
                          "for a parent it was not attached to); nothing changed.")
        ancestor = parent.parent
        while ancestor is not None:
            if ancestor == child:
                raise Refused(f"{parent.name!r} is below {child.name!r}: attaching {child.name!r} to it would close a loop; nothing changed.")
            ancestor = ancestor.parent
        stated = (self.socket, self.parent_socket, float(self.roll), 0.0)
        sockets = mated(parent, parent_part, parent_built, child, part, built, stated)
        free(parent, self.parent_socket)
        free(child, self.socket)
        write_connection(child, parent, sockets, stated, dict.fromkeys(("limits", "mechanism", "compliance", "follows")))  # a new connection states no joint record: brokkr_kitbash.joint and follow give it one
        context.view_layer.update()
        return part_report(child, part, built)


class BROKKR_KITBASH_OT_detach(PolishOperator):
    """Clear a kit part's connection and the closure it states: it stays where it stands in the world, loses its
    parent, and the parts attached to it stay attached to it. A loop follower's partner stops following with it; a
    driver's followers keep their statements and report that the driver states no DOF connection. Refused when it
    would leave a loop with a second driver (one_driver): a part between a loop's end and the part both ends hang from"""
    bl_idname = "brokkr_kitbash.detach"
    bl_label = "Detach Kit Part"
    object_name: bpy.props.StringProperty(name="Object")

    @kit_work
    def work(self, context):
        obj = mesh_object(self.object_name)
        if SOCKET not in obj and CLOSE not in obj:
            raise Refused(f"{obj.name!r} is not attached (it has no {SOCKET} property) and states no closure; nothing changed.")
        part, built = built_part(obj)
        pair = loop_pair(obj)  # a loop follower's partner follows nothing once the loop is gone
        one_driver({obj: (None, None, None), **{o: (o.parent, connection_kind(o)[0], {**joint_record(o), "follows": None}) for o in pair or () if o != obj}})
        if SOCKET in obj:
            world = obj.matrix_world.copy()
            obj.parent = None
            obj.matrix_world = world
        for key in (SOCKET, PARENT_SOCKET, ROLL, *RECORD, CLOSE, CLOSE_TO, CLOSE_TO_SOCKET):
            if key in obj:
                del obj[key]
        for other in pair or ():
            for key in (FOLLOWS, FOLLOWS_DRIVER):
                if key in other:
                    del other[key]
        return part_report(obj, part, built)


def pose(context, name: str, solve, keeps: bool = False) -> dict:
    """Give an attached part a new roll, slide or joint record where it hangs: its parent and both sockets stay, and
    what is attached to it follows. `solve(child, built, sockets, stated, joint)` answers (the roll, the slide, what
    to add to the report, the joint record to state or None to keep it), or refuses; `joint` is the record the
    connection states with its `dof` and the parent socket's `type`. Refuses a part that states no connection or
    has no parent, what mated() refuses and what write_connections does: a value outside the joint's limits. A
    follower's value is derived: it is refused here, naming its driver, unless the solve `keeps` the value (joint's).
    A driver's followers are derived with it (driven) and written with it in one write_connections: one of them
    outside its own limits, or a loop that cannot close, refuses the pose with nothing changed. The report is the
    part's with followers, [{part, value}] in the order written, and, as set_params', every closure in the scene
    with the part's own first: a pose can open one, and seats none but those of the loops that follow it."""
    child = mesh_object(name)
    part, built = built_part(child)
    stated = link(child)
    if stated is None:
        raise Refused(f"{child.name!r} is not attached (it has no {SOCKET} property): attach gives it a connection to pose; nothing changed.")
    if child.parent is None:
        raise Refused(f"{child.name!r} states a connection and has no parent: detach it to clear the connection; nothing changed.")
    sockets = mated(child.parent, *built_part(child.parent), child, part, built, stated)
    follows = joint_record(child)["follows"]
    if follows is not None and not keeps:
        raise Refused(f"{child.name!r} follows {repr(follows['driver'].name) if follows['driver'] else 'a driver that is gone'} ({follows['kind']}): its value is derived. "
                      "Pose the driver, or clear the statement with brokkr_kitbash.follow and record null; nothing changed.")
    try:
        roll, slide, solved, record = solve(child, built, sockets, stated, {**joint_record(child), "dof": dof(child.parent, sockets[0]), "type": sockets[0]["type"]})
    except core.KitError as error:
        raise Refused(f"{child.name!r} on {child.parent.name!r}: {error}; nothing changed.") from None
    entries, moved = driven(child, sockets, stated, float(roll), float(slide), record)
    write_connections(entries)
    context.view_layer.update()
    report = {**part_report(child, part, built), **solved, "followers": moved}
    report["closures"] = scene_closures(context, report, (child,))
    return report


def unit(operator) -> np.ndarray:
    """An operator's direction_x, direction_y and direction_z as a unit vector; zero is refused."""
    direction = np.array([operator.direction_x, operator.direction_y, operator.direction_z], dtype=np.float64)
    if not np.linalg.norm(direction) > 0:
        raise Refused("The direction is zero: give direction_x, direction_y and direction_z a world direction; nothing changed.")
    return direction / np.linalg.norm(direction)


class BROKKR_KITBASH_OT_roll(PolishOperator):
    """Turn an attached kit part to a roll about its parent socket's normal, in place: its parent and sockets stay
    and what hangs from it follows"""
    bl_idname = "brokkr_kitbash.roll"
    bl_label = "Roll Kit Part"
    object_name: bpy.props.StringProperty(name="Object", description="An attached part")
    roll: bpy.props.FloatProperty(name="Roll", default=0.0, min=-360.0, max=360.0,
                                  description="Degrees about the parent socket's normal, right-handed; at 0 the two sockets' ys line up")

    @kit_work
    def work(self, context):
        return pose(context, self.object_name, lambda child, built, sockets, stated, joint: (self.roll, stated[3], {}, None))


class BROKKR_KITBASH_OT_aim(PolishOperator):
    """Turn an attached kit part about its pin until one of its own axes points as near a world direction as the
    pin lets it: the roll is solved, not searched"""
    bl_idname = "brokkr_kitbash.aim"
    bl_label = "Aim Kit Part"
    object_name: bpy.props.StringProperty(name="Object", description="An attached part")
    axis: bpy.props.EnumProperty(name="Axis", description="An axis of the part's own frame", default="+z",
                                 items=[(name, name, "") for name in core.AXES])
    direction_x: bpy.props.FloatProperty(name="Direction X", default=0.0, description="World direction, any length")
    direction_y: bpy.props.FloatProperty(name="Direction Y", default=0.0)
    direction_z: bpy.props.FloatProperty(name="Direction Z", default=0.0)

    @kit_work
    def work(self, context):
        def solve(child, built, sockets, stated, joint):
            roll, dot = core.aim_roll(child.parent.matrix_world, *sockets, core.AXES[self.axis], unit(self), joint["limits"] if joint["dof"] == "revolute" else None)
            return roll, stated[3], {"aimed": {"roll": round(roll, 6), "dot": round(dot, 9)}}, None
        return pose(context, self.object_name, solve)


class BROKKR_KITBASH_OT_reach(PolishOperator):
    """Turn an attached kit part about its pin until one of its sockets stands at a height along a world direction:
    of the two rolls that do it, the one nearer the roll it has"""
    bl_idname = "brokkr_kitbash.reach"
    bl_label = "Reach With Kit Part"
    object_name: bpy.props.StringProperty(name="Object", description="An attached part")
    socket: bpy.props.StringProperty(name="Socket", description="The socket of the part whose origin is brought to the plane")
    direction_x: bpy.props.FloatProperty(name="Direction X", default=0.0, description="World direction, any length")
    direction_y: bpy.props.FloatProperty(name="Direction Y", default=0.0)
    direction_z: bpy.props.FloatProperty(name="Direction Z", default=1.0)
    height: bpy.props.FloatProperty(name="Height", default=0.0, min=-1000.0, max=1000.0,
                                    description="Metres along the unit direction, in the world: the plane is direction . x = height")

    @kit_work
    def work(self, context):
        def solve(child, built, sockets, stated, joint):
            found = [s for s in built.sockets if s["name"] == self.socket]
            if not found:
                raise Refused(f"{child.name!r} has no socket {self.socket!r}; its sockets: {', '.join(s['name'] for s in built.sockets)}; nothing changed.")
            roll, residual = core.reach_roll(child.parent.matrix_world, *sockets, found[0]["matrix"][:3, 3], unit(self), self.height, stated[2],
                                             joint["limits"] if joint["dof"] == "revolute" else None)
            return roll, stated[3], {"reached": {"roll": round(roll, 6), "residual": round(residual, 9)}}, None
        return pose(context, self.object_name, solve)


class BROKKR_KITBASH_OT_joint(PolishOperator):
    """State the joint record of an attached kit part's connection: its limits, a mechanism label and, on a slide,
    its compliance. A follower keeps its derived value; a driver's followers are derived again"""
    bl_idname = "brokkr_kitbash.joint"
    bl_label = "State Kit Joint"
    object_name: bpy.props.StringProperty(name="Object", description="An attached part on a revolute or prismatic socket")
    record: bpy.props.StringProperty(name="Record", default="{}", description="A JSON object of any of limits ([lo, hi] or null), mechanism (a label or null), "
                                     "compliance ({hertz, damping_ratio} or null); a key left out keeps what is stated, null clears it")

    @kit_work
    def work(self, context):
        try:
            given = json.loads(self.record)
        except ValueError as error:
            raise Refused(f"record must be JSON ({error}); nothing changed.") from None
        limits, label, spring = (given.get(key) for key in ("limits", "mechanism", "compliance")) if isinstance(given, dict) else (None, None, None)
        if (not isinstance(given, dict) or not set(given) <= {"limits", "mechanism", "compliance"}
                or not (limits is None or isinstance(limits, list) and len(limits) == 2 and all(core.finite(v) for v in limits) and limits[0] <= limits[1])
                or not (label is None or isinstance(label, str) and re.fullmatch(LABEL, label))
                or not (spring is None or isinstance(spring, dict) and set(spring) == {"hertz", "damping_ratio"} and all(core.finite(v) for v in spring.values()))):
            raise Refused("record must be a JSON object of any of limits ([lo, hi], lo at most hi, or null), mechanism (1 to 32 of a-z, 0-9 and _, or null) and "
                          "compliance ({hertz, damping_ratio} or null); nothing changed.")

        def solve(child, built, sockets, stated, joint):
            if joint["dof"] is None:
                raise Refused(f"{child.name!r} on {child.parent.name!r}: socket type {joint['type']!r} states no dof: the connection is rigid and carries no joint record; nothing changed.")
            record = {key: joint[key] for key in ("limits", "mechanism", "compliance", "follows")}
            if "limits" in given:
                record["limits"] = limits and (float(limits[0]), float(limits[1]))
            if "mechanism" in given:
                record["mechanism"] = label
            if "compliance" in given:
                record["compliance"] = spring and {key: float(spring[key]) for key in ("hertz", "damping_ratio")}
            return stated[2], stated[3], {}, record
        return pose(context, self.object_name, solve, keeps=True)


class BROKKR_KITBASH_OT_slide(PolishOperator):
    """Slide an attached kit part along its parent socket's normal, in place, on a prismatic connection: its parent
    and sockets stay and what hangs from it follows"""
    bl_idname = "brokkr_kitbash.slide"
    bl_label = "Slide Kit Part"
    object_name: bpy.props.StringProperty(name="Object", description="A part attached on a prismatic socket")
    slide: bpy.props.FloatProperty(name="Slide", default=0.0, min=-10.0, max=10.0, precision=4,
                                   description="Metres along the parent socket's normal from where the two sockets' origins meet")

    @kit_work
    def work(self, context):
        def solve(child, built, sockets, stated, joint):
            if joint["dof"] != "prismatic":
                raise Refused(f"{child.name!r} on {child.parent.name!r}: socket type {joint['type']!r} is {joint['dof'] or 'rigid'}: slide poses a prismatic connection"
                              f"{' (roll, aim and reach turn this one)' if joint['dof'] else ''}; nothing changed.")
            return stated[2], self.slide, {}, None
        return pose(context, self.object_name, solve)


class BROKKR_KITBASH_OT_joints(PolishOperator):
    """Report the joints of the tree of kit parts under a root: each revolute or prismatic connection with its
    parent joint, axis, value, limits, mechanism, compliance and what drives it, in the root's frame"""
    bl_idname = "brokkr_kitbash.joints"
    bl_label = "Report Kit Joints"
    bl_options = {"REGISTER"}
    object_name: bpy.props.StringProperty(name="Object", description="The root: a kit part; the report is of its own joint, when it states one, and of what is attached below it")
    after: bpy.props.StringProperty(name="After", description="Empty, or the id of a row: the report carries the rows after it (the `next` of the report before)")

    @kit_work
    def work(self, context):
        root, kits, entries, tree = mesh_object(self.object_name), {}, [], set()
        built_part(root, kits)
        todo = [root]
        while todo:  # depth first, children by name: the order core.joint_rows reads a joint's parent joint in
            child = todo.pop()
            tree.add(child)
            if child != root or link(child) is not None and child.parent is not None and PART in child.parent:  # the root's own joint comes first, parent null
                part, built = built_part(child, kits)
                stated = link(child)
                parent_socket, _ = mated(child.parent, *built_part(child.parent, kits), child, part, built, stated)
                kind = dof(child.parent, parent_socket)
                if kind is not None or child != root:
                    record = joint_record(child)
                    follows = record["follows"]
                    entries.append((child.name, child.parent.name, part["name"], parent_socket, np.array(child.parent.matrix_world, dtype=np.float64), kind,
                                    stated[2] if kind == "revolute" else stated[3], record,
                                    follows and {"by": follows["driver"] and follows["driver"].name, "kind": follows["kind"], "k": follows["k"], "offset": follows["offset"]}))
            todo += sorted(attached(child), key=lambda o: o.name, reverse=True)
        rows, rigid_count = core.joint_rows(np.array(root.matrix_world, dtype=np.float64), entries)
        ids = [row["id"] for row in rows]
        report = {"schema": "brokkr.joints", "version": 2, "root": root.name, "frame": "the root object's: Blender axes (+Z up), metres", "rigid": rigid_count,
                  "unlimited": [], "manyDrivers": [], "next": max(ids, key=lambda name: len(json.dumps(name)), default=None)}
        for closing in sorted((o for o in bpy.data.objects if CLOSE in o and FOLLOWS in o and o.users_collection), key=lambda o: o.name):
            driver, ends, others = loop_drivers(closing) or (None, None, None)  # of the whole tree, as rigid is: every page carries it
            if others and tree & {closing, closing.parent, driver, *ends, *others}:
                report["manyDrivers"].append({"loop": closing.name, "drivers": [driver.name, *(o.name for o in others)]})
        if self.after:
            if self.after not in ids:
                raise Refused(f"after {self.after!r} is not the id of a joint under {root.name!r}: it is the `next` of the report before, or empty.")
            rows = rows[ids.index(self.after) + 1:]

        def unlimited(row):
            return row["id"] if row["limits"] is None and row["driven"] is None else None
        report["joints"] = fitted(report, "joints", rows, unlimited)  # a row and its id in `unlimited` are kept or left together: the list pages with the rows
        report["unlimited"] = [row["id"] for row in report["joints"] if unlimited(row) is not None]
        report["next"] = report["joints"][-1]["id"] if "jointsOmitted" in report and report["joints"] else None
        return report


class BROKKR_KITBASH_OT_follow(PolishOperator):
    """State that an attached kit part's joint follows another's: its value is derived from the driver's, by a ratio
    or by closing the loop its closure states, whenever the driver is posed"""
    bl_idname = "brokkr_kitbash.follow"
    bl_label = "Follow Kit Joint"
    object_name: bpy.props.StringProperty(name="Object", description="The follower: a part attached on a revolute or prismatic socket; for a loop, the part that states the closure")
    record: bpy.props.StringProperty(name="Record", default="null", description='{"driver": name, "kind": "ratio", "k": number, "offset": number}, '
                                     '{"driver": name, "kind": "loop"}, or null to clear')

    @kit_work
    def work(self, context):
        try:
            given = json.loads(self.record)
        except ValueError as error:
            raise Refused(f"record must be JSON ({error}); nothing changed.") from None
        ratio = isinstance(given, dict) and set(given) == {"driver", "kind", "k", "offset"} and given["kind"] == "ratio"
        if not (given is None or isinstance(given, dict) and isinstance(given.get("driver"), str) and (
                ratio and core.finite(given["k"]) and given["k"] != 0 and core.finite(given["offset"]) or set(given) == {"driver", "kind"} and given["kind"] == "loop")):
            raise Refused('record must be {"driver": name, "kind": "ratio", "k": a number that is not 0, "offset": a number}, {"driver": name, "kind": "loop"}, '
                          "or null to clear; nothing changed.")
        obj = mesh_object(self.object_name)
        part, built = built_part(obj)

        def connection(o, what):
            """(sockets, stated, DOF kind) of the DOF connection a part states, or the refusal that names what it is here."""
            said = link(o)
            if said is None or o.parent is None:
                raise Refused(f"{o.name!r} ({what}) is not attached: attach gives it a connection; nothing changed.")
            mates = mated(o.parent, *built_part(o.parent), o, *built_part(o), said)
            if dof(o.parent, mates[0]) is None:
                raise Refused(f"{o.name!r} ({what}) on {o.parent.name!r}: socket type {mates[0]['type']!r} states no dof: the connection is rigid, "
                              "and only a revolute or prismatic connection follows or drives; nothing changed.")
            return mates, said, dof(o.parent, mates[0])

        sockets, stated, _ = connection(obj, "the follower")
        current = joint_record(obj)["follows"]
        if given is None:
            if current is None:
                raise Refused(f"{obj.name!r} follows nothing; nothing changed.")
            cleared = loop_pair(obj) or (obj,)
            write_connections([(o, o.parent, connection(o, "a follower")[0], link(o), {**joint_record(o), "follows": None}) for o in cleared])
            context.view_layer.update()
            return {**part_report(obj, part, built), "cleared": [o.name for o in cleared]}
        driver = mesh_object(given["driver"])
        pair, closing = (obj,) if ratio else (obj.parent, obj), closure(obj)
        if not ratio and (closing is None or closing[1] is None or not closure_report(obj, part, built)["holds"]):
            raise Refused(f"{obj.name!r} states no closure that holds: a loop follower is the part that states the closure (brokkr_kitbash.close, where the "
                          "two sockets meet), and its joint and its parent's are solved to keep it; nothing changed.")
        if not ratio:
            connection(obj.parent, "the follower's parent: a loop's two unknowns are the closing part's joint and its parent's")
        if not ratio and CLOSE in obj.parent:
            raise Refused(f"{obj.parent.name!r}, the parent of {obj.name!r}, states a closure itself: a loop's parent follower states none; nothing changed.")
        driver_sockets, driver_stated, _ = connection(driver, "the driver")
        if joint_record(driver)["follows"] is not None:
            raise Refused(f"{driver.name!r} is itself a follower: a driver is never a follower (one joint, one driver); nothing changed.")
        for o in pair:
            below = driver
            while below is not None and below != o:
                below = below.parent
            if below == o:
                raise Refused(f"{driver.name!r} is {'the follower itself' if driver == o else 'below ' + repr(o.name)}: a follower's driver is neither it nor below it; nothing changed.")
            if joint_record(o)["follows"] is not None:
                raise Refused(f"{o.name!r} already follows: clear it first (brokkr_kitbash.follow with record null); nothing changed.")
            if followers(o):
                raise Refused(f"{o.name!r} drives {followers(o)[0].name!r}: a driver is never a follower (one joint, one driver); nothing changed.")
        if not ratio:
            moving = {driver, *followers(driver)}  # what moves when the driver is posed: it, what follows it, and what hangs from either

            def moves(o) -> bool:
                while o is not None and o not in moving:
                    o = o.parent
                return o is not None
            ends = (obj.parent.parent, closing[1])
            if moves(ends[0]) == moves(ends[1]):
                raise Refused(f"the loop's two ends, {ends[0].name!r} (the base) and {ends[1].name!r} (closed on), {'both move' if moves(ends[0]) else 'neither moves'} with "
                              f"{driver.name!r}: exactly one of them is the driver, follows it, or hangs from one that does; nothing changed.")
        follows = {"driver": driver, "kind": given["kind"], "k": float(given["k"]) if ratio else None, "offset": float(given["offset"]) if ratio else None}
        entries, moved = driven(driver, driver_sockets, driver_stated, driver_stated[2], driver_stated[3], None, {o: follows for o in pair})
        write_connections(entries)
        context.view_layer.update()
        report = {**part_report(obj, part, built), "followers": moved}
        report["closures"] = scene_closures(context, report, (obj,))
        return report


class BROKKR_KITBASH_OT_close(PolishOperator):
    """State that a socket of a kit part meets a socket of another part, of its kit or of any kit whose socket types
    agree, closing a loop the tree of connections cannot: accepted only when the two already meet, origins together and normals opposed, and it
    moves nothing"""
    bl_idname = "brokkr_kitbash.close"
    bl_label = "Close Kit Loop"
    object_name: bpy.props.StringProperty(name="Object", description="The closing part: it states the closure")
    socket: bpy.props.StringProperty(name="Socket", description="The closing part's socket")
    other_name: bpy.props.StringProperty(name="Other", description="The part it closes on")
    other_socket: bpy.props.StringProperty(name="Other Socket")

    @kit_work
    def work(self, context):
        obj, other = mesh_object(self.object_name), mesh_object(self.other_name)
        part, built = built_part(obj)
        other_part, other_built = built_part(other)
        if obj == other:
            raise Refused(f"{obj.name!r} cannot close on itself; nothing changed.")
        if closure(obj) is not None:
            raise Refused(f"{obj.name!r} already states a closure (its socket {closure(obj)[0]!r}): a part states one, and detach clears it; nothing changed.")
        if (joint_record(obj)["follows"] or {}).get("kind") == "loop":
            raise Refused(f"{obj.name!r} follows as the parent of a loop: the closing part of a loop states its closure, and its parent states none; nothing changed.")
        there, here = mated(other, other_part, other_built, obj, part, built, (self.socket, self.other_socket, 0.0, 0.0), "closing on")
        free(other, self.other_socket)
        free(obj, self.socket)
        apart = core.closure_residual(other.matrix_world, there, obj.matrix_world, here)
        if apart > HELD:
            raise Refused(f"Socket {self.socket!r} of {obj.name!r} and socket {self.other_socket!r} of {other.name!r} stand {apart:.6g} m apart: "
                          "place them so they meet (attach with the roll that closes the loop); nothing changed.")
        obj[CLOSE], obj[CLOSE_TO], obj[CLOSE_TO_SOCKET] = self.socket, other, self.other_socket
        return part_report(obj, part, built)


class BROKKR_KITBASH_OT_boolean(PolishOperator):
    """Cut a mesh object, a kit part or any other, with another mesh object: the cutter joins the collection of the
    target's one live Boolean modifier for the operation (Exact, with self-intersection: kit parts are overlapping
    shells), above the Bevel; evaluates the target once and reports the result"""
    bl_idname = "brokkr_kitbash.boolean"
    bl_label = "Boolean Kit Part"
    object_name: bpy.props.StringProperty(name="Object", description="The mesh that is cut: a kit part or any mesh")
    cutter: bpy.props.StringProperty(name="Cutter", description="Any other mesh object; it is not changed")
    operation: bpy.props.EnumProperty(name="Operation", default="DIFFERENCE", items=[
        ("DIFFERENCE", "Difference", ""), ("UNION", "Union", ""), ("INTERSECT", "Intersect", "")])

    @kit_work
    def work(self, context):
        obj, cutter = mesh_object(self.object_name), mesh_object(self.cutter)
        if cutter == obj:
            raise Refused(f"{obj.name!r} cannot cut itself; nothing changed.")
        report = part_report(obj, *built_part(obj)) if PART in obj else {"object": obj.name}
        rigid(obj)
        live(obj, "cutting")
        uncut(obj, cutter)
        evaluable(context, obj)
        operation_collection(obj, self.operation, True).objects.link(cutter)
        _, evaluated = evaluated_of(context, obj)
        report["evaluated"] = measured(evaluated.to_mesh())
        evaluated.to_mesh_clear()
        report["booleans"] = fitted(report, "booleans", booleans(obj))
        return report


class BROKKR_KITBASH_OT_cut(PolishOperator):
    """Cut a mesh object, a kit part or any other, where a ray meets it: places a part of the cutters kit on the
    surface there (z the surface normal or a stated axis, y the projection of up, turned by roll), parented to the
    target, and adds it to the target's difference Boolean; the cutter's floor socket is where machinery attaches"""
    bl_idname = "brokkr_kitbash.cut"
    bl_label = "Cut At Ray"
    object_name: bpy.props.StringProperty(name="Object", description="The mesh that is cut: a kit part or any mesh")
    cutter_name: bpy.props.StringProperty(name="Cutter", description="The new cutter object's name")
    part: bpy.props.EnumProperty(name="Part", default="box", items=[("box", "Box", ""), ("cyl", "Cylinder", ""), ("slot", "Slot", ""), ("slab", "Slab", "")])
    params: bpy.props.StringProperty(name="Params", description="name=value; name=value ... the rest take the cutter part's defaults")
    origin_x: bpy.props.FloatProperty(name="Origin X", description="The ray's origin, in the target's own frame")
    origin_y: bpy.props.FloatProperty(name="Origin Y")
    origin_z: bpy.props.FloatProperty(name="Origin Z")
    direction_x: bpy.props.FloatProperty(name="Direction X", description="The ray's direction, in the target's own frame")
    direction_y: bpy.props.FloatProperty(name="Direction Y")
    direction_z: bpy.props.FloatProperty(name="Direction Z")
    up_x: bpy.props.FloatProperty(name="Up X", default=0.0, description="Which way the cutter's y points, in the target's own frame")
    up_y: bpy.props.FloatProperty(name="Up Y", default=0.0)
    up_z: bpy.props.FloatProperty(name="Up Z", default=1.0)
    roll: bpy.props.FloatProperty(name="Roll", default=0.0, min=-360.0, max=360.0, description="Degrees about the surface normal, right-handed")

    axis_x: bpy.props.FloatProperty(name="Axis X", default=0.0, description="The cutter's z, in the target's own frame; all zero: the surface normal")
    axis_y: bpy.props.FloatProperty(name="Axis Y", default=0.0)
    axis_z: bpy.props.FloatProperty(name="Axis Z", default=0.0)

    @kit_work
    def work(self, context):
        target = mesh_object(self.object_name)
        spec = {"name": self.cutter_name, "part": self.part, "params": self.params, "roll": self.roll,
                "origin": (self.origin_x, self.origin_y, self.origin_z), "direction": (self.direction_x, self.direction_y, self.direction_z),
                "up": (self.up_x, self.up_y, self.up_z), "axis": (self.axis_x, self.axis_y, self.axis_z)}
        (cutter, part, built), = place_cutters(context, target, [spec])
        report = {"object": target.name, "cutter": part_report(cutter, part, built)}
        report["booleans"] = fitted(report, "booleans", booleans(target))
        return report


CUT_KEYS = {"name": str, "part": str, "params": str, "origin": list, "direction": list, "up": list, "axis": list, "roll": (int, float)}
CUTS_LIMIT = 64  # cutters in one cut_many


class BROKKR_KITBASH_OT_cut_many(PolishOperator):
    """Cut a mesh object at several rays in one action: every cutter is checked and every ray cast before anything is
    written, so the call places all of them or none, and Blender evaluates the target's Boolean once for the lot"""
    bl_idname = "brokkr_kitbash.cut_many"
    bl_label = "Cut At Rays"
    object_name: bpy.props.StringProperty(name="Object", description="The mesh that is cut: a kit part or any mesh")
    cuts: bpy.props.StringProperty(name="Cuts", description="A JSON array of cutters: name, part, origin and direction, and optionally params, up, roll and axis, as cut's fields")

    @kit_work
    def work(self, context):
        target = mesh_object(self.object_name)
        try:
            specs = json.loads(self.cuts)
        except ValueError as error:
            raise Refused(f"cuts is not JSON ({error}); nothing changed.") from None
        if not isinstance(specs, list) or not 1 <= len(specs) <= CUTS_LIMIT:
            raise Refused(f"cuts must be a JSON array of 1 to {CUTS_LIMIT} cutters; nothing changed.")
        for index, spec in enumerate(specs):
            where = f"cuts[{index}]"
            if not isinstance(spec, dict) or not {"name", "part", "origin", "direction"} <= set(spec) <= set(CUT_KEYS):
                raise Refused(f"{where} must be an object with name, part, origin and direction, and optionally params, up, roll and axis; nothing changed.")
            for key, value in spec.items():
                vector = CUT_KEYS[key] is list
                if not isinstance(value, CUT_KEYS[key]) or isinstance(value, bool) or (vector and (len(value) != 3 or not all(core.finite(v) for v in value))) \
                        or (key == "roll" and not (core.finite(value) and -360.0 <= value <= 360.0)) or (key == "name" and not 1 <= len(value) <= 63):
                    raise Refused(f"{where}.{key} must be {'three numbers' if vector else 'a number from -360 to 360' if key == 'roll' else 'a string' + (' of 1 to 63 characters' if key == 'name' else '')}; nothing changed.")
        report = {"object": target.name, "cutters": [cutter.name for cutter, _, _ in place_cutters(context, target, specs)]}
        report["booleans"] = fitted(report, "booleans", booleans(target))
        return report


class BROKKR_KITBASH_OT_freeze(PolishOperator):
    """Freeze a mesh object that has modifiers, a kit part or any other: its mesh becomes its evaluated mesh, its live
    mesh is held by its kit_frozen property, and every modifier stays in the stack, off in viewports and renders, with
    its collections; Blender then evaluates no Boolean for it until thaw"""
    bl_idname = "brokkr_kitbash.freeze"
    bl_label = "Freeze Cut Object"
    object_name: bpy.props.StringProperty(name="Object", description="A mesh with modifiers: a kit part, a shell or any mesh")

    @kit_work
    def work(self, context):
        obj = mesh_object(self.object_name)
        live(obj, "freezing")
        if not obj.modifiers:
            raise Refused(f"{obj.name!r} has no modifiers to freeze; nothing changed.")
        off = [modifier.name for modifier in obj.modifiers if not (modifier.show_viewport and modifier.show_render)]
        if off:
            raise Refused(f"{obj.name!r} has {', '.join(off)} off in viewports or renders, and thaw turns every modifier on: "
                          "it would not give this stack back. Show them, or remove them; nothing changed.")
        report = part_report(obj, *built_part(obj)) if PART in obj else {"object": obj.name}
        depsgraph, evaluated = evaluable(context, obj)
        slots = len(obj.data.materials)
        frozen = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=depsgraph)
        while len(frozen.materials) > slots and frozen.materials[len(frozen.materials) - 1] is None:
            frozen.materials.pop()  # a Boolean gives a part that had no material slot one empty slot
        index = np.zeros(len(frozen.polygons), dtype=np.int32)
        frozen.polygons.foreach_get("material_index", index)
        if (index < 0).any():  # faces from a cutter's empty slot: slot 0, as faces from a cutter with no material
            frozen.polygons.foreach_set("material_index", np.maximum(index, 0))
        frozen.name = f"{obj.name} frozen"
        hold(obj, frozen)
        for modifier in obj.modifiers:
            modifier.show_viewport = modifier.show_render = False
        report.update(frozen=True, faces=len(obj[FROZEN].polygons), evaluated=measured(frozen), modifiers=[modifier.name for modifier in obj.modifiers])
        report["booleans"] = fitted(report, "booleans", booleans(obj))
        return report


class BROKKR_KITBASH_OT_thaw(PolishOperator):
    """Thaw a frozen object: its live mesh comes back from kit_frozen, every modifier is turned on, and the frozen mesh
    goes; evaluates nothing itself (Blender evaluates the object once afterwards)"""
    bl_idname = "brokkr_kitbash.thaw"
    bl_label = "Thaw Frozen Object"
    object_name: bpy.props.StringProperty(name="Object", description="A frozen mesh object")

    @kit_work
    def work(self, context):
        obj = mesh_object(self.object_name)
        held, frozen = obj.get(FROZEN), obj.data
        if not isinstance(held, bpy.types.Mesh):
            kept = kept_for(obj)
            if FROZEN not in obj and not kept:
                raise Refused(f"{obj.name!r} is not frozen; nothing changed.")
            raise Refused(f"{obj.name!r} carries a frozen mesh and its {FROZEN} " + ("is gone" if FROZEN not in obj else "no longer points at a mesh")
                          + (f": freeze kept its live mesh {', '.join(repr(name) for name in kept)}. Point {FROZEN} back at it by hand "
                             f"(object[{FROZEN!r}] = bpy.data.meshes[{kept[0]!r}]) and thaw" if kept else
                             ", and no kept live mesh names the mesh it carries: there is nothing to thaw to") + "; nothing changed.")
        hold(obj)
        for modifier in obj.modifiers:
            modifier.show_viewport = modifier.show_render = True
        if not bpy.data.user_map(subset=[frozen])[frozen]:  # users is no test: a glTF export that applied modifiers leaves the count one high
            bpy.data.meshes.remove(frozen)
        return {"object": obj.name, "frozen": False, "modifiers": [modifier.name for modifier in obj.modifiers], "faces": len(held.polygons)}


RIBS = "kit_ribs"  # on a ribs object: the request that derived it, as JSON; nothing reads it to decide geometry
SAMPLES_LIMIT = 20000  # section points in one ribs: every chain's length over step, summed
SHELL_MODIFIERS = ("SOLIDIFY", "BEVEL", "BOOLEAN")  # what makes a designed surface a cut plate: off, the cage shows the surface
LIFT = 0.01  # metres outside the plate's outer face that the ray asking "is the plate here" starts
NUDGE = 1e-4  # metres along the section that ray is moved off its point: a section's corners lie on the cage's edges, and a ray along an edge can slip between two faces
HOLE_SEGMENTS, POST_SEGMENTS, PAD_SEGMENTS = 16, 8, 12
STANDOFF_CLIP = 1e-6  # of the standoff: a point of the offset surface that stands this much nearer the plate than the standoff is where the surface folded, and is left out
STANDOFF_HELD = 1e-7  # metres inside the standoff that a rib's edge may measure and hold it: what a float32 tree's distances are good to
STANDOFF_ROUNDS = 8  # times a rib's edge is measured against the plate and moved in by what it is short
POST_SUNK = 0.5  # of the plate's thickness: how far under the outer face a post starts
# What a plane's lightening holes removed from its webs, over the holes' faceted area times the rib's thickness, less 1.
# Bound by lodur:ruling:deterministic-bound-margin: shipped worst 2.9e-06 (tests/live/kitbash_ribs.py: thirteen planes
# on a pod, a deck and an egg-crate, float32 meshes); least claimed bad cut 0.0066 (holes of radius 0.018 pitched 0.02,
# which overlap, on the egg-crate); the geometric mean, separation 47 each side.
HOLED = 1.4e-4


def vectors(text: str, what: str, keys, least: int, limit: int) -> list:
    """A JSON array of objects whose every key is three finite numbers, as arrays; anything else is refused."""
    try:
        rows = json.loads(text)
    except ValueError as error:
        raise Refused(f"{what} is not JSON ({error}); nothing changed.") from None
    if not isinstance(rows, list) or not least <= len(rows) <= limit:
        raise Refused(f"{what} must be a JSON array of {least} to {limit} objects; nothing changed.")
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or set(row) != set(keys) or not all(isinstance(row[k], list) and len(row[k]) == 3 and all(core.finite(v) for v in row[k]) for k in keys):
            raise Refused(f"{what}[{index}] must be an object of {' and '.join(keys)}, each three numbers; nothing changed.")
    return [{k: np.array(row[k], dtype=np.float64) for k in keys} for row in rows]


def chains_of(edges) -> list:
    """The edges a plane cut, ordered into polylines: [(points (N, 3), closed)], open ones first, each from its
    lowest vertex. None when a vertex joins three or more cut edges: no polyline passes it."""
    links = {}
    for edge in edges:
        a, b = edge.verts
        links.setdefault(a, []).append(b)
        links.setdefault(b, []).append(a)
    if any(len(found) > 2 for found in links.values()):
        return None
    seen, chains = set(), []
    for start in sorted((v for v in links if len(links[v]) == 1), key=lambda v: v.index) + sorted(links, key=lambda v: v.index):
        if start in seen:
            continue
        chain, here = [start], start
        seen.add(start)
        while True:
            ahead = [v for v in links[here] if v not in seen]
            if not ahead:
                break
            here = ahead[0]
            chain.append(here)
            seen.add(here)
        chains.append((np.array([v.co for v in chain], dtype=np.float64), len(chain) > 2 and chain[0] in links[chain[-1]]))
    return chains


def along(points, closed: bool, pitch: float):
    """Stations on a polyline every `pitch` of its length, half a pitch from an open one's ends (none on one shorter
    than a pitch), evenly round a closed one: [(point, segment index, fraction along the segment)]."""
    loop = np.vstack([points, points[:1]]) if closed else points
    reach = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(loop, axis=0), axis=1))])
    count = int(reach[-1] / pitch + 1e-6)  # a length that is a whole number of pitches but for a float32's rounding holds them all
    found = []
    for at in (reach[-1] * np.arange(count) / max(count, 1) if closed else pitch / 2 + pitch * np.arange(count)):
        segment = min(int(np.searchsorted(reach, at, side="right")) - 1, len(loop) - 2)
        fraction = (at - reach[segment]) / (reach[segment + 1] - reach[segment])
        found.append((loop[segment] + (loop[segment + 1] - loop[segment]) * fraction, segment, fraction))
    return found


def shells_of(mesh) -> core.Swept:
    """A mesh datablock's vertices and faces as core.Swept, every face flat."""
    V, faces, counts = np.zeros(3 * len(mesh.vertices)), np.zeros(len(mesh.loops), dtype=np.int32), np.zeros(len(mesh.polygons), dtype=np.int32)
    mesh.vertices.foreach_get("co", V)
    mesh.loops.foreach_get("vertex_index", faces)
    mesh.polygons.foreach_get("loop_total", counts)
    return core.Swept(V=V.reshape(-1, 3), faces=faces, counts=counts, smooth=np.zeros(len(counts), dtype=bool), sharp=core.NO_SHARP.astype(np.int32))


class BROKKR_KITBASH_OT_ribs(PolishOperator):
    """Derive the frame under an armor cage from the cage itself: a rib behind the plate along each plane's section,
    stopped where the plate is open, lightening holes through the ribs, posts that stand the plate off them, and
    longerons through the ribs; one mesh object, a child of the cage, baked at this call"""
    bl_idname = "brokkr_kitbash.ribs"
    bl_label = "Ribs From A Shell"
    object_name: bpy.props.StringProperty(name="Object", description="The cage: a mesh whose surface is the plate's designed face, usually subdivided and with one Solidify")
    ribs_name: bpy.props.StringProperty(name="Ribs", description="The new ribs object's name")
    planes: bpy.props.StringProperty(name="Planes", description="A JSON array of 1 to 64 planes, each {origin, normal} in the cage's own frame: a rib runs where each cuts the surface")
    standoff: bpy.props.FloatProperty(name="Standoff", default=0.09, min=0.0, max=2.0, description="Metres between the plate's inner face and the ribs, along the plate's normal")
    depth: bpy.props.FloatProperty(name="Depth", default=0.09, min=0.005, max=2.0, description="How far a rib reaches inward from there")
    thickness: bpy.props.FloatProperty(name="Thickness", default=0.014, min=0.0005, max=1.0, description="A rib's thickness across its plane")
    step: bpy.props.FloatProperty(name="Step", default=0.01, min=0.001, max=1.0, description="Spacing of the points a section is followed by")
    holes: bpy.props.FloatProperty(name="Holes", default=0.0, min=0.0, max=10.0, description="Pitch of lightening holes along each rib, radius 0.3 of depth; 0: none")
    posts: bpy.props.FloatProperty(name="Posts", default=0.0, min=0.0, max=10.0, description="Pitch of the posts that stand the plate off each rib; 0: none")
    post_r: bpy.props.FloatProperty(name="Post Radius", default=0.011, min=0.0005, max=0.5)
    bridge: bpy.props.FloatProperty(name="Bridge", default=0.05, min=0.0, max=2.0, description="An opening shorter than this along a section is a panel break: the rib runs behind it")
    clearance: bpy.props.FloatProperty(name="Clearance", default=0.02, min=0.0, max=2.0, description="How far a rib stops short of any other opening")
    longerons: bpy.props.StringProperty(name="Longerons", default="[]", description="A JSON array of 0 to 16 longerons, each {origin, axis, toward} in the cage's own frame: "
                                        "the half-plane from the line through origin along axis, on toward's side; the longeron runs through each plane's rib where it crosses")
    longeron: bpy.props.EnumProperty(name="Longeron", default="T", items=[(name, name, "") for name in core.PROFILES])
    longeron_w: bpy.props.FloatProperty(name="Longeron Width", default=0.05, min=0.005, max=2.0)
    longeron_h: bpy.props.FloatProperty(name="Longeron Height", default=0.05, min=0.005, max=2.0)
    longeron_t: bpy.props.FloatProperty(name="Longeron Wall", default=0.008, min=0.0005, max=1.0)

    # the action table states each bound (thickness, step and the walls from 0.001 or 0.002): a float property rounds 0.001 up, so these stand just under
    @kit_work
    def work(self, context):
        cage = mesh_object(self.object_name)
        rigid(cage)
        live(cage, "deriving ribs from")
        depsgraph, _ = evaluable(context, cage)
        if not 1 <= len(self.ribs_name) <= 63 or self.ribs_name in bpy.data.objects:
            raise Refused(f"ribs_name {self.ribs_name!r} must be 1 to 63 characters and no object's name; nothing changed.")
        planes = vectors(self.planes, "planes", ("origin", "normal"), 1, RIBS_LIMIT)
        longerons = vectors(self.longerons, "longerons", ("origin", "axis", "toward"), 0, LONGERONS_LIMIT)
        for index, plane in enumerate(planes):
            if not np.linalg.norm(plane["normal"]) > 0:
                raise Refused(f"planes[{index}].normal has no direction; nothing changed.")
            plane["normal"] = plane["normal"] / np.linalg.norm(plane["normal"])
        if longerons and len(planes) < 2:
            raise Refused("A longeron runs through the ribs of two or more planes; this call has one; nothing changed.")
        beam = core.profile(self.longeron, self.longeron_w, self.longeron_h, self.longeron_t) if longerons else None
        walls = [m for m in cage.modifiers if m.type == "SOLIDIFY" and m.show_viewport]
        if len(walls) > 1:
            raise Refused(f"{cage.name!r} has {len(walls)} Solidify modifiers ({', '.join(m.name for m in walls)}): its plate has one thickness, read from one; nothing changed.")
        # a Solidify of negative thickness grows the other way: the same plate as its size with the offset turned over
        plate, offset = (abs(walls[0].thickness), math.copysign(1.0, walls[0].thickness) * walls[0].offset) if walls else (0.0, 0.0)
        outer, inner = plate * (1.0 + offset) / 2.0, plate * (1.0 - offset) / 2.0  # the plate's two faces, out of and into the designed surface
        whole = BVHTree.FromObject(cage, depsgraph)  # the plate as it is cut: where a ray into it finds nothing, it is open
        shown = [m for m in cage.modifiers if m.type in SHELL_MODIFIERS and m.show_viewport]
        surface, made, drilled, sections, webs, rods, beams, samples, holes = None, [], [], [], [], [], [], 0, 0
        try:
            for modifier in shown:  # this tags the cage, and Blender evaluates it whole again after the call: one evaluation a call, and no cheaper way to the designed surface (docs/kitbash.md, Ribs from a shell)
                modifier.show_viewport = False
            _, designed = evaluated_of(context, cage)
            surface = bmesh.new()
            surface.from_mesh(designed.to_mesh())
            designed.to_mesh_clear()
            nearest = BVHTree.FromBMesh(surface)
            at = np.array([v.co for v in surface.verts], dtype=np.float64).reshape(-1, 3)
            polygons = [tuple(v.index for v in face.verts) for face in surface.faces]
            inner_at = outer_at = at
            if walls:  # the plate's two faces as its Solidify makes them, whatever its thickness mode: a simple Solidify writes the surface's vertices twice, in the surface's order
                walls[0].show_viewport = True
                _, walled = evaluated_of(context, cage)
                wall = walled.to_mesh()
                both = np.zeros(3 * len(wall.vertices))
                wall.vertices.foreach_get("co", both)
                walled.to_mesh_clear()
                walls[0].show_viewport = False
                if len(both) == 6 * len(at):
                    both = both.reshape(2, -1, 3).astype(np.float64)
                    out_of = [float(np.einsum("ij,ij->", face - at, np.array([v.normal for v in surface.verts]))) for face in both]  # the inner face is the one further against the normals
                    inner_at, outer_at = (both[0], both[1]) if out_of[0] < out_of[1] else (both[1], both[0])
                else:  # a modifier after the Solidify remade its vertices (a Subsurf), or it is not a simple one: the plate is taken as its thickness behind every face of the surface
                    behind = core.inset(at, polygons)
                    inner_at, outer_at = at + inner * behind, at - outer * behind
            skin = BVHTree.FromPolygons(inner_at.tolist(), polygons)  # the plate's inner face: what the standoff is measured from
            hide = BVHTree.FromPolygons(outer_at.tolist(), polygons) if self.posts > 0 else None  # its outer face: what no post may stand through
            # The inner face offset inward by the standoff, along its own faces' normals: a rib's outer edge is cut from this, so it
            # stands the standoff off the plate at any tilt of its plane and any curvature of the wall.
            offset = BVHTree.FromPolygons((inner_at + self.standoff * core.inset(inner_at, polygons)).tolist(), polygons)
            clip = STANDOFF_CLIP * self.standoff + 1e-7  # and what a float32 tree's distances are good to

            def short(points) -> float:
                """How far the nearest of some points comes inside the standoff: over 0, too near the plate."""
                return self.standoff - min(skin.find_nearest(Vector(point))[3] for point in points)

            for index, plane in enumerate(planes):
                where, normal = f"planes[{index}]", plane["normal"]
                cut = surface.copy()
                edges = [g for g in bmesh.ops.bisect_plane(cut, geom=cut.verts[:] + cut.edges[:] + cut.faces[:], plane_co=Vector(plane["origin"]), plane_no=Vector(normal),
                                                           dist=1e-6)["geom_cut"] if isinstance(g, bmesh.types.BMEdge)]
                cut.verts.index_update()
                chains = chains_of(edges)
                cut.free()
                if chains is None:
                    raise Refused(f"{where} cuts {cage.name!r} where three or more of its faces share an edge: no section passes there; nothing changed.")
                if not chains:
                    raise Refused(f"{where} misses {cage.name!r}; nothing changed.")
                row = {"plane": index, "chains": len(chains), "pieces": 0, "length": 0.0, "open": 0.0, "ribs": [], "lines": []}
                for points, closed in chains:
                    samples += int(np.linalg.norm(np.diff(points, axis=0), axis=1).sum() / self.step) + 1
                    if samples > SAMPLES_LIMIT:
                        raise Refused(f"The sections are over {SAMPLES_LIMIT} points at step {self.step:.6g}: raise step, or give fewer planes; nothing changed.")
                    P = core.resample(points, closed, self.step)
                    between = ((P + np.roll(P, -1, axis=0)) / 2.0)[:len(P) if closed else len(P) - 1]  # the middle of each segment: a point of one facet, where a corner is a point of two
                    out, facing = (np.array([nearest.find_nearest(Vector(p))[1] for p in at_points], dtype=np.float64) for at_points in (P, between))
                    flat = out - normal * (out @ normal)[:, None]
                    upright = np.sqrt(1.0 - np.minimum((facing @ normal) ** 2, 1.0))  # the cosine of how far the plate's normal leans out of the plane, a segment
                    if not (np.linalg.norm(flat, axis=1) > 1e-3).all() or not (upright > 1e-3).all():
                        raise Refused(f"{where} lies along {cage.name!r}'s surface where it meets it: a rib needs a plane that crosses the plate; nothing changed.")
                    inward = -flat / np.linalg.norm(flat, axis=1)[:, None]  # square in from the plate, along the plane
                    beside = (lambda of: np.maximum(of, np.roll(of, 1))) if closed else (lambda of: np.maximum(np.concatenate([of, of[-1:]]), np.concatenate([of[:1], of])))  # a point's greater of its two segments'
                    slope = beside(1.0 / upright)
                    ahead = np.roll(P, -1, axis=0) - np.roll(P, 1, axis=0) if closed else np.gradient(P, axis=0)
                    turn = np.cross(ahead, inward) @ normal  # which side of the section its normals stand on: one sign all the way along
                    if (turn > 0).any() and (turn < 0).any():
                        raise Refused(f"{where}: the normals of {cage.name!r} change sides along the section (some of its faces are flipped): "
                                      "recalculate its normals so they all face out of the plate; nothing changed.")
                    aside = np.roll(P, -1, axis=0) - P if closed else np.vstack([np.diff(P, axis=0), P[-2:-1] - P[-1:]])  # toward the next point; an open chain's last, toward the one before
                    aside = aside / np.linalg.norm(aside, axis=1)[:, None] * NUDGE
                    # Where the offset surface stands behind each point of the section, square in along the plane: a point of the rib's
                    # edge. One that stands nearer the plate than the standoff landed where the offset surface has passed through itself,
                    # behind a corner of the section or inside a curve tighter than the standoff: it is left out. The rib's edge on
                    # the side the plate leans over is half a thickness nearer the plate than its middle, which the offset surface was
                    # cut at: along the plane that is `leaned`, from the lean of the offset face the point landed on.
                    edge, near, leaned, landed, steep = np.zeros_like(P), np.full(len(P), np.inf), np.zeros(len(P)), np.zeros_like(P), np.ones(len(P))
                    for k, (p, n) in enumerate(zip(P, inward)):
                        for start in (p, p + aside[k]):  # a ray along the offset surface's own rim can slip past it: an end of the section looks again from just inside
                            hit = offset.ray_cast(Vector(start - n * 1e-5), Vector(n), (plate + self.standoff) * (2.0 * slope[k] + 2.0) + 1e-3)
                            if hit[0] is not None:
                                break
                        if hit[0] is not None:
                            tilt = min(abs(float(np.array(hit[1]) @ normal)), 1.0 - 1e-6)
                            steep[k] = 1.0 / math.sqrt(1.0 - tilt * tilt)  # along the plane, over along the normal, where the point landed: the offset surface leans more than the plate where the wall is round
                            edge[k], near[k], landed[k], leaned[k] = p + n * (hit[3] - 1e-5), short([hit[0]]), hit[1], self.thickness / 2.0 * tilt * steep[k]  # the point itself moved along its way: the tree's own point is a float32

                    def met(a, b):
                        """The edge's corner between two of its points that landed on different faces of the offset surface: where
                        those faces' lines in the plane meet. None where they do not meet between the two points, or meet nearer
                        the plate than the standoff (faces either side of a fold)."""
                        ways = np.stack([np.cross(normal, landed[a]), -np.cross(normal, landed[b])], axis=1)
                        (s, t), _, rank, _ = np.linalg.lstsq(ways, edge[b] - edge[a], rcond=None)
                        corner, apart = edge[a] + s * ways[:, 0], edge[b] - edge[a]
                        if (rank == 2 and np.linalg.norm(corner - (edge[b] - t * ways[:, 1])) < 1e-6 and 0.0 < (corner - edge[a]) @ apart < apart @ apart
                                and np.linalg.norm(corner - edge[a]) < 4.0 * np.linalg.norm(apart) + self.step and short([corner]) <= clip):
                            return corner
                        return None

                    reach = LIFT + 1.25 * plate + 1e-4
                    opened = [whole.ray_cast(Vector(p + n * (outer + LIFT)), Vector(-n), reach)[0] is None for p, n in zip(P + aside, out)]
                    lengths = np.linalg.norm(np.diff(np.vstack([P, P[:1]]) if closed else P, axis=0), axis=1)
                    row["lines"].append((P + inward * ((inner + self.standoff) * slope + self.depth / 2.0)[:, None], closed))  # about where a rib would run: only asked whether a longeron crosses it
                    for piece in core.spans(opened, lengths, closed, self.bridge, self.clearance):
                        ring = closed and len(piece) == len(P)
                        kept = piece[near[piece] <= clip]
                        if len(kept) < (3 if ring else 2):
                            raise Refused(f"{where}: the section leaves a rib no room: it turns or closes in tighter than the rib reaches: lower standoff or depth; nothing changed.")
                        node = lambda k: [edge[k], inward[k], steep[k], leaned[k], False, ahead[k]]  # noqa: E731  a point of the edge: where, which way in, its slope, its lean, whether it is a corner, and the section's way there
                        nodes = []
                        for k in range(len(kept) if ring else len(kept) - 1):
                            a, b = kept[k], kept[(k + 1) % len(kept)]
                            nodes.append(node(a))
                            corner = met(a, b) if np.abs(landed[a] - landed[b]).max() > 1e-6 else None  # the rays only sample the edge: its corners are the offset surface's own
                            if corner is not None:
                                nodes.append([corner, (inward[a] + inward[b]) / np.linalg.norm(inward[a] + inward[b]), max(steep[a], steep[b]), max(leaned[a], leaned[b]), True, ahead[a] + ahead[b]])
                        if not ring:
                            nodes.append(node(kept[-1]))
                        run = nodes[:1]
                        onward = lambda u, v: (v[0] - u[0]) @ v[5] > 1e-5 * np.linalg.norm(v[5])  # noqa: E731  v stands on from u the way the section runs, by more than a hundredth of a millimetre
                        for here in nodes[1:]:  # an edge that steps back against its section has folded there: the point that did it is left out
                            if onward(run[-1], here):
                                run.append(here)
                        while ring and len(run) > 3 and not onward(run[-1], run[0]):
                            run.pop()
                        if len(run) < (3 if ring else 2):
                            raise Refused(f"{where}: the section leaves a rib no room: it turns or closes in tighter than the rib reaches: lower standoff or depth; nothing changed.")
                        Q, into = (np.array([here[field] for here in run]) for field in (0, 1))
                        # a segment's half thickness is laid off by its own wall's lean: beside a corner, the lean of its end that is no corner
                        back = np.array([v[3] if u[4] and not v[4] else u[3] if v[4] and not u[4] else max(u[3], v[3]) for u, v in zip(run, run[1:] + run[:1] if ring else run[1:])])
                        grade, more, gain, lack = np.array([max(u[2], v[2]) for u, v in zip(run, run[1:] + run[:1] if ring else run[1:])]), 0.0, 1.0, 0.0
                        for _ in range(STANDOFF_ROUNDS):
                            # What is left is of the second order (half a thickness laid off along the plane beside a curved or tilted
                            # wall, a chord across a facet): measured on the rib's own edge, and the edge moved in by what it is short.
                            try:
                                rib = core.band(Q, ring, normal, into, back + more * grade, self.depth, self.thickness)
                            except core.KitError as error:
                                raise Refused(f"{where}: {error}: lower standoff or depth; nothing changed.") from None
                            before, lack = lack, short(rib.shell.V[:2 * len(rib.outer)])
                            if lack <= STANDOFF_HELD:
                                break
                            if lack < before:  # the last move closed this much of what was short: the next is sized by it (a steep wall gives back less than it is given)
                                gain = min(gain * before / (before - lack), 8.0)
                            more += 1.05 * gain * lack + STANDOFF_HELD
                        else:
                            raise Refused(f"{where}: a rib there cannot be stood {self.standoff:.6g} off the plate (it comes {lack:.3g} too near where the wall turns): lower standoff or thickness; nothing changed.")
                        row["ribs"].append({"band": rib, "ring": ring, "inward": into, "edge": Q, "back": back + more * grade, "section": P[piece], "into": inward[piece],
                                            "slope": slope[piece]})
                        row["pieces"] += 1
                        row["length"] += float(np.linalg.norm(np.diff(np.vstack([P[piece], P[piece][:1]]) if ring else P[piece], axis=0), axis=1).sum())
                        webs.append((index, rib.shell))
                    row["open"] += float(lengths.sum())
                row["open"] = round(max(row["open"] - row["length"], 0.0), 6)
                sections.append(row)
            if not webs:
                raise Refused(f"No rib: the plate of {cage.name!r} is open along every section; nothing changed.")
            for row in sections:  # posts stand on the kept runs only
                for rib in row["ribs"] if self.posts > 0 else ():
                    P, up = rib["section"], planes[row["plane"]]["normal"]
                    for point, segment, fraction in along(P, rib["ring"], self.posts):
                        n = rib["into"][segment] + (rib["into"][(segment + 1) % len(P)] - rib["into"][segment]) * fraction
                        n = n / np.linalg.norm(n)
                        grade = max(rib["slope"][segment], rib["slope"][(segment + 1) % len(P)])
                        hit = offset.ray_cast(Vector(point - n * 1e-5), Vector(n), (plate + self.standoff) * (2.0 * grade + 2.0) + 1e-3)[3]
                        if hit is None:
                            continue
                        foot = point + n * (hit - 1e-5 + float(rib["back"].max()) + 0.3 * self.depth)
                        if short([foot]) > clip or core.away(foot, rib["edge"], rib["ring"], rib["back"])[0] < -1e-9:  # inside a turn the rib was clipped at: a post there would end outside it
                            continue
                        # A post starts inside the plate, midway between its faces where it stands, and deeper where it leans: its end,
                        # a disc across its own line, must stay under the outer face.
                        (face, normal, _, _), under = nearest.find_nearest(Vector(point)), skin.find_nearest(Vector(point))[0]
                        top = np.array(hide.find_nearest(Vector(point))[0])
                        normal, thick = np.array(normal), float(np.linalg.norm(top - np.array(under)))
                        line = foot - (top + np.array(under)) / 2.0
                        line = line / np.linalg.norm(line)
                        proud = self.post_r * math.sqrt(max(0.0, 1.0 - float(line @ normal) ** 2))  # how far the end's rim stands out of its middle, toward the outer face
                        sunk = min(thick, max(thick * POST_SUNK, 1.5 * proud))
                        if thick > 0.0 and proud >= sunk:
                            continue  # a plate thinner than the post's end leans: no post there
                        start = top - normal * sunk
                        across = np.cross(normal, up)
                        pad = skin.ray_cast(Vector(start), Vector(foot - start), float(np.linalg.norm(foot - start)))[0]
                        pad = np.array(pad if pad is not None else under)
                        rods.append(core.sweep([start, foot], core.circle(self.post_r, POST_SEGMENTS), across))
                        rods.append(core.sweep([pad, pad - normal * self.post_r], core.circle(2.4 * self.post_r, PAD_SEGMENTS), across))
            for index, longeron in enumerate(longerons):
                where, stations, ups = f"longerons[{index}]", [], []
                for row in sections:
                    try:
                        hits = [(hit, rib) for rib in row["ribs"] for hit in core.crossings(rib["band"].centre, rib["ring"], longeron["origin"], longeron["axis"], longeron["toward"])]
                        through = any(core.crossings(line, closed, longeron["origin"], longeron["axis"], longeron["toward"]) for line, closed in row["lines"])
                    except core.KitError as error:
                        raise Refused(f"{where}: {error}; nothing changed.") from None
                    if len(hits) != 1:
                        raise Refused(f"{where} " + (f"meets the ribs of planes[{row['plane']}] {len(hits)} times: its half-plane must cross them once" if hits else
                                                     f"crosses planes[{row['plane']}] where the plate is open and there is no rib" if through else
                                                     f"does not meet the ribs of planes[{row['plane']}]") + "; nothing changed.")
                    ((segment, point), rib), = hits
                    centre, inward = rib["band"].centre, rib["inward"][rib["band"].at]
                    n = inward[segment] + (inward[(segment + 1) % len(centre)] - inward[segment]) * float(np.linalg.norm(point - centre[segment]) / np.linalg.norm(centre[(segment + 1) % len(centre)] - centre[segment]))
                    stations.append(point)
                    ups.append(-n / np.linalg.norm(n))  # up toward the plate
                path = [stations[0] + (stations[0] - stations[1]) * 0.12] + stations + [stations[-1] + (stations[-1] - stations[-2]) * 0.12]
                try:
                    beams.append((index, stations, core.sweep(path, beam, ups[:1] + ups + ups[-1:])))
                except core.KitError as error:
                    raise Refused(f"{where}: {error}; nothing changed.") from None
            for index in sorted({index for index, _ in webs}) if self.holes > 0 else ():  # one Boolean a plane: a plane's webs never cross each other, two planes' do
                normal = planes[index]["normal"]
                drills = [core.sweep([point - normal * 2.0 * self.thickness, point + normal * 2.0 * self.thickness], core.circle(0.3 * self.depth, HOLE_SEGMENTS), rib["inward"][0])
                          for rib in sections[index]["ribs"] for point, _, _ in along(rib["band"].centre, rib["ring"], self.holes)]  # the centre line stands 0.5 of depth off both edges wherever it runs
                if not drills:
                    continue
                pair = []
                for name, shells in ((f"{self.ribs_name}.webs.{index}", [rib for at, rib in webs if at == index]), (f"{self.ribs_name}.holes.{index}", drills)):
                    pair.append(bpy.data.objects.new(name, bpy.data.meshes.new(name)))
                    made.append(pair[-1])
                    write_mesh(pair[-1].data, core.joined(shells))
                context.scene.collection.objects.link(pair[0])
                modifier = pair[0].modifiers.new("Holes", "BOOLEAN")  # closed shells that do not cross: what Manifold takes, 26 times sooner than Exact (0.017 s against 0.44 s for the pod's 93 holes)
                modifier.object, modifier.operation = pair[1], "DIFFERENCE"
                modifier.solver = "MANIFOLD"
                drilled.append((index, len(drills), measured(pair[0].data)["volume"], pair[0]))
            for index, count, before, target in drilled:
                _, holed = evaluated_of(context, target)
                cut_mesh = holed.to_mesh()
                after, cut_webs = measured(cut_mesh), shells_of(cut_mesh)
                holed.to_mesh_clear()
                wanted = count * 0.5 * HOLE_SEGMENTS * (0.3 * self.depth) ** 2 * math.sin(2.0 * math.pi / HOLE_SEGMENTS) * self.thickness
                if after["nonManifoldEdges"] or not abs((before - after["volume"]) / wanted - 1.0) < HOLED:
                    raise Refused(f"planes[{index}]: the lightening holes did not cut cleanly (they removed {before - after['volume']:.6g} m3 where {count} holes are {wanted:.6g}, and left "
                                  f"{after['nonManifoldEdges']} open edges): they overlap or leave the rib; raise holes, or lower depth; nothing changed.")
                webs = [(at, rib) for at, rib in webs if at != index] + [(index, cut_webs)]
                holes += count
        finally:
            for modifier in shown:
                modifier.show_viewport = True
            for obj in made:  # the webs and drills of the hole cut: gone whether it held or not
                mesh = obj.data
                bpy.data.objects.remove(obj)
                bpy.data.meshes.remove(mesh)
            if surface is not None:
                surface.free()
        mesh = bpy.data.meshes.new(self.ribs_name)
        write_mesh(mesh, core.joined([rib for _, rib in sorted(webs, key=lambda found: found[0])] + rods + [beam for _, _, beam in beams]))
        ribs = bpy.data.objects.new(self.ribs_name, mesh)
        context.scene.collection.objects.link(ribs)
        ribs.parent = cage
        ribs.matrix_world = cage.matrix_world.copy()  # read by a report; no depsgraph update here
        seat(ribs, np.eye(4))
        ribs[RIBS] = json.dumps({"object_name": cage.name, "planes": json.loads(self.planes), "standoff": self.standoff, "depth": self.depth, "thickness": self.thickness,
                                 "step": self.step, "holes": self.holes, "posts": self.posts, "post_r": self.post_r, "bridge": self.bridge, "clearance": self.clearance,
                                 "longerons": json.loads(self.longerons), "longeron": self.longeron, "longeron_w": self.longeron_w, "longeron_h": self.longeron_h,
                                 "longeron_t": self.longeron_t})
        report = {"object": ribs.name, "ribs": sum(row["pieces"] for row in sections), "thickness": round(plate, 6),
                  "sections": [{"plane": row["plane"], "chains": row["chains"], "pieces": row["pieces"], "length": round(row["length"], 6), "open": row["open"]} for row in sections],
                  "posts": len(rods) // 2, "holes": holes, **measured(mesh)}
        report["longerons"] = fitted(report, "longerons", [{"index": index, "stations": [[round(float(v), 6) for v in station] for station in stations]} for index, stations, _ in beams])
        return report


class BROKKR_KITBASH_OT_shell(PolishOperator):
    """Make a faceted, hollow armor shell from a cage, a loft of rings or a free cage of vertices and faces of 3 or 4
    sides, with creases and a creased rim, under a Subdivision and a Solidify; on an object that is already a shell, rebuild its cage in place under its cutters,
    ribs and Booleans"""
    bl_idname = "brokkr_kitbash.shell"
    bl_label = "Make A Shell"
    object_name: bpy.props.StringProperty(name="Object", description="The shell's name: a new object, or a shell to rebuild")
    sheet: bpy.props.StringProperty(name="Sheet", description="A JSON object, a loft {rings, closed, mirror, creases, rim, flip} or a free cage {verts, faces, creases, corners, poles, mirror, rim, flip}, in the shell's own frame")
    thickness: bpy.props.FloatProperty(name="Thickness", default=0.05, min=0.0009, max=1.0, description="The wall's thickness")
    offset: bpy.props.FloatProperty(name="Offset", default=-1.0, min=-1.0, max=1.0, description="-1: the wall grows inward from the designed surface; 1: outward")
    levels: bpy.props.IntProperty(name="Levels", default=3, min=1, max=4, description="Subdivision levels")
    bevel: bpy.props.FloatProperty(name="Bevel", default=0.0, min=0.0, max=0.1, description="Width of the Kit Bevel on the plate's edges; 0: none")
    count_folds: bpy.props.BoolProperty(name="Count Folds", default=False, description="Evaluate the wall and report how many of its inner faces fold")

    # the action table states thickness from 0.001: a float property rounds 0.001 up, so its bound stands just under
    @kit_work
    def work(self, context):
        if not 1 <= len(self.object_name) <= 63:
            raise Refused(f"object_name {self.object_name!r} must be 1 to 63 characters; nothing changed.")
        obj = bpy.data.objects.get(self.object_name)
        if obj is not None:
            if obj.type != "MESH" or SHELL not in obj:
                raise Refused(f"An object named {obj.name!r} exists and is no shell (it carries no {SHELL}): shell rebuilds only what shell made; nothing changed.")
            rigid(obj)
            live(obj, "rebuilding")
            own_mesh(obj, "rebuilding")
            if self.count_folds:
                unseen = [modifier.name for modifier in obj.modifiers if modifier.name in (SUBSURF, SOLIDIFY) and not modifier.show_viewport]
                if unseen:
                    raise Refused(f"{obj.name!r} has its {' and '.join(unseen)} hidden in viewports, and count_folds reads the wall those two make. "
                                  "Show them, or leave count_folds off; nothing changed.")
                with self.wall_alone(obj):
                    evaluable(context, obj)
        try:
            document = json.loads(self.sheet)
        except ValueError as error:
            raise Refused(f"sheet is not JSON ({error}); nothing changed.") from None
        built = core.sheet(document)
        subdivided = core.subdivided_faces(built, self.levels)
        if subdivided > SHELL_FACES_LIMIT:
            raise Refused(f"sheet: {len(built.counts)} cage {'faces' if built.triangles else 'quads'} at {self.levels} levels subdivide to {subdivided} faces, over {SHELL_FACES_LIMIT}. "
                          "Use fewer levels or a sparser sheet; nothing changed.")
        rebuilt = obj is not None
        if rebuilt:
            mesh = obj.data
            mesh.clear_geometry()
        else:
            mesh = bpy.data.meshes.new(self.object_name)
        write_mesh(mesh, built)
        ends = np.zeros(2 * len(mesh.edges), dtype=np.int32)
        mesh.edges.foreach_get("vertices", ends)
        ends = np.sort(ends.reshape(-1, 2), axis=1).astype(np.int64)
        order = np.argsort(ends[:, 0] * len(built.V) + ends[:, 1])  # the mesh lists its edges in calc_edges' order, not by vertex pair: each of core.sheet's creases is found by its pair
        at = np.searchsorted((ends[:, 0] * len(built.V) + ends[:, 1])[order], built.creases[:, 0] * len(built.V) + built.creases[:, 1])
        edge_weights, point_weights = np.zeros(len(mesh.edges), dtype=np.float32), np.zeros(len(built.V), dtype=np.float32)
        edge_weights[order[at]] = built.weights
        point_weights[built.corners] = built.corner_weights
        for name, domain, weights in (("crease_edge", "EDGE", edge_weights), ("crease_vert", "POINT", point_weights)):
            (mesh.attributes.get(name) or mesh.attributes.new(name, "FLOAT", domain)).data.foreach_set("value", weights)
        if not rebuilt:
            obj = bpy.data.objects.new(self.object_name, mesh)
            context.scene.collection.objects.link(obj)
        smooth = obj.modifiers.get(SUBSURF) or obj.modifiers.new(SUBSURF, "SUBSURF")
        smooth.levels = smooth.render_levels = self.levels
        smooth.subdivision_type, smooth.boundary_smooth, smooth.use_creases = "CATMULL_CLARK", built.boundary, True
        wall = obj.modifiers.get(SOLIDIFY) or obj.modifiers.new(SOLIDIFY, "SOLIDIFY")
        # plain offset: each inner vertex stands the thickness off its outer one along the vertex normal. Even offset divides by the cosine
        # of the crease's half-angle, and at a pinned corner of a narrow plate that factor throws a needle (docs/kitbash.md, Thickness at a crease)
        wall.thickness, wall.offset, wall.use_even_offset, wall.use_rim = self.thickness, self.offset, False, True
        sync_bevel(obj, self.bevel)
        obj[SHELL] = json.dumps({"sheet": document, "thickness": self.thickness, "offset": self.offset, "levels": self.levels, "bevel": self.bevel})
        starts = np.cumsum(built.counts) - built.counts
        first, second, third, last = (built.V[built.faces[starts + k]] for k in (0, 1, 2, built.counts - 1))
        areas = np.where((built.counts == 3)[:, None], np.cross(second - first, third - first), np.cross(third - first, last - second))  # twice each face's vector area
        facing = areas.sum(axis=0)
        cancels = np.linalg.norm(facing) <= 1e-9 * np.linalg.norm(areas, axis=1).sum()
        return {"object": obj.name, "rebuilt": rebuilt, "rings": built.rings, "points": built.points, **core.cage_report(built),
                "folded": self.folded_faces(context, obj, subdivided) if self.count_folds else None,
                "subdividedFaces": subdivided,
                "facing": None if cancels else [round(float(v), 6) for v in facing / np.linalg.norm(facing)],
                "thickness": round(self.thickness, 6), "offset": round(self.offset, 6), "levels": self.levels, "children": sorted(child.name for child in obj.children)}

    @staticmethod
    @contextlib.contextmanager
    def wall_alone(shell):
        """The shell with every modifier but its Kit Subsurf and Kit Solidify hidden, and shown again on the way out: what
        an evaluation inside reads is the wall, and no Boolean runs for it."""
        hidden = [modifier for modifier in shell.modifiers if modifier.name not in (SUBSURF, SOLIDIFY) and modifier.show_viewport]
        for modifier in hidden:
            modifier.show_viewport = False
        try:
            yield
        finally:
            for modifier in hidden:
                modifier.show_viewport = True

    @staticmethod
    def folded_faces(context, shell, faces: int) -> int:
        """How many inner faces of a shell's wall fold, counted on the wall as Blender evaluates it (wall_alone): Kit
        Solidify lists the `faces` subdivided faces of the designed surface, then their inner twins in the same order,
        each wound the other way. An inner face folds when the turn at any of its corners runs with its outer twin's
        normal instead of against it: the corner has passed over its neighbour. 0 is a wall that nowhere folds."""
        with BROKKR_KITBASH_OT_shell.wall_alone(shell):
            _, evaluated = evaluable(context, shell)
            mesh = evaluated.to_mesh()
            try:
                points, corners = np.zeros(3 * len(mesh.vertices)), np.zeros(len(mesh.loops), dtype=np.int32)
                mesh.vertices.foreach_get("co", points)
                mesh.loops.foreach_get("vertex_index", corners)
                quads = points.reshape(-1, 3)[corners[:8 * faces].reshape(2, faces, 4)]
                outward = np.cross(quads[0, :, 2] - quads[0, :, 0], quads[0, :, 3] - quads[0, :, 1])
                turns = np.cross(quads[1] - np.roll(quads[1], 1, axis=1), np.roll(quads[1], -1, axis=1) - quads[1])
                return int((np.einsum("fkc,fc->fk", turns, outward) > 0).any(axis=1).sum())
            finally:
                evaluated.to_mesh_clear()


class BROKKR_KITBASH_OT_hose(PolishOperator):
    """Route a bundle of hoses between two sockets around every mesh in the scene, through clamps on mount sockets and
    through a point on a pin's axis across the pin's roll range; on an object that is already a hose, rebuild it in
    place"""
    bl_idname = "brokkr_kitbash.hose"
    bl_label = "Route A Hose"
    object_name: bpy.props.StringProperty(name="Object", description="The hose's name: a new object, or a hose to rebuild")
    start: bpy.props.StringProperty(name="Start", description="'Object:socket', a hose or flange socket of a kit part; or 'Object', an empty whose z the hose leaves along")
    end: bpy.props.StringProperty(name="End", description="As start")
    count: bpy.props.IntProperty(name="Count", default=1, min=1, max=8, description="Hoses in the bundle, side by side")
    radius: bpy.props.FloatProperty(name="Radius", default=0.01, min=0.0029, max=0.1, description="A hose's outside radius")
    spread: bpy.props.FloatProperty(name="Spread", default=0.0, min=0.0, max=0.5, description="Centre to centre between hoses; 0: 2.6 radii")
    clearance: bpy.props.FloatProperty(name="Clearance", default=0.01, min=0.0, max=0.5, description="Free space kept between the bundle and every other mesh")
    bend: bpy.props.FloatProperty(name="Bend", default=4.0, min=1.0, max=20.0, description="Least bend radius of the innermost hose, in outside diameters")
    step: bpy.props.FloatProperty(name="Step", default=0.02, min=0.0049, max=0.2, description="Voxel size of the search")
    sag: bpy.props.FloatProperty(name="Sag", default=1.0, min=0.0, max=8.0, description="How far the middle of each free span hangs, in outside diameters; 0: taut")
    clamps: bpy.props.StringProperty(name="Clamps", default="[]", description="A JSON array of up to 8 {socket: 'Object:socket'}, mount sockets, in order along the hose")
    joint: bpy.props.StringProperty(name="Joint", default="", description="Empty, or a JSON object {socket, standoff}: the pin the hose crosses; its roll range is that connection's limits")

    # the action table states radius from 0.003 and step from 0.005: a float property rounds those up, so its bounds stand just under
    @kit_work
    def work(self, context):
        if not 1 <= len(self.object_name) <= 63:
            raise Refused(f"object_name {self.object_name!r} must be 1 to 63 characters; nothing changed.")
        hose = bpy.data.objects.get(self.object_name)
        if hose is not None:
            if hose.type != "MESH" or HOSE not in hose:
                raise Refused(f"An object named {hose.name!r} exists and is no hose (it carries no {HOSE}): hose rebuilds only what hose made; nothing changed.")
            live(hose, "rebuilding")
            own_mesh(hose, "rebuilding")
        sizes = route.bundle(self.count, self.radius, self.spread, self.clearance, self.bend)
        r, need, floor, lead, half_width = self.radius, sizes["need"], sizes["floor"], sizes["lead"], sizes["envelope"] - self.radius
        kits = {}
        start, end = (self.frame(context, text, what, ("hose", "flange"), kits, True) for text, what in ((self.start, "start"), (self.end, "end")))
        for what, port in (("start", start), ("end", end)):
            if port["size"] is not None and sizes["width"] > port["size"] * (1.0 + core.SLACK):
                raise Refused(f"{what}: a bundle of {self.count} hoses is {sizes['width']:.6g} m wide, over socket {port['name']!r} ({port['type']}, size {port['size']:.6g}): "
                              "use fewer or thinner hoses, a smaller spread, or a larger port; nothing changed.")
        clamp_rows, joint = self.rows()
        clamps = [self.frame(context, row, f"clamps[{index}]", ("mount",), kits) for index, row in enumerate(clamp_rows)]
        (pins, slides), pin = self.crossed(start["object"], end["object"], kits), None
        if slides:
            raise Refused(f"The hose crosses the slide of {slides[0][0].name!r} on {slides[0][0].parent.name!r} (socket {slides[0][1]['name']!r}): a hose across a prismatic "
                          "connection is not routed; end it on a part on this side of the slide; nothing changed.")
        if joint is None and pins:
            raise Refused(f"The hose crosses the pin of {pins[0][0].name!r} on {pins[0][0].parent.name!r} (socket {pins[0][1]['name']!r}): give joint, a socket on that pin's axis "
                          "and a standoff; nothing changed.")
        if joint is not None and len(pins) != 1:
            raise Refused(("joint is given and the hose crosses no pin: its ends are on parts no pivot connection stands between" if not pins else
                           f"The hose crosses {len(pins)} pins ({', '.join(repr(child.name) + ' on ' + repr(child.parent.name) for child, _, _ in pins)}): a hose crosses one; "
                           "end it on a part between them and route the next from there") + "; nothing changed.")
        if pins:
            child, socket, current = pins[0]
            if current is None:
                raise Refused(f"{child.name!r} on {child.parent.name!r}: its {ROLL} is not a number: detach it and attach it again; nothing changed.")
            on = self.frame(context, joint["socket"], "joint.socket", None, kits)
            axis = np.array(child.parent.matrix_world) @ socket["matrix"]
            off = float(np.linalg.norm(np.cross(on["matrix"][:3, 3] - axis[:3, 3], axis[:3, 2])))
            lean = float(np.linalg.norm(np.cross(on["matrix"][:3, 2], axis[:3, 2])))
            if off > 1e-6 or lean > 1e-6:
                raise Refused(f"joint.socket {on['name']!r} is not on the axis of the pin the hose crosses ({child.name!r} on {child.parent.name!r}, socket {socket['name']!r}): "
                              f"its origin stands {off:.6g} m off the axis and its z leans {math.degrees(math.asin(min(1.0, lean))):.6g} degrees from it; nothing changed.")
            limits = joint_record(child)["limits"]  # the roll range the hose is proven over is the pin's own: its connection's limits
            if limits is None:
                raise Refused(f"{child.name!r} on {child.parent.name!r}: the pin the hose crosses states no limits: brokkr_kitbash.joint gives it the roll range "
                              "the hose is proven over; nothing changed.")
            if core.within(current, *limits, True) is None:
                raise Refused(f"{child.name!r} stands at roll {current:.6g}, outside its joint's limits {limits[0]:.6g} to {limits[1]:.6g}: roll it inside them, or state "
                              "limits that hold it (brokkr_kitbash.joint); nothing changed.")
            current = core.within(current, *limits, True)
            sides = [child in self.chain(stop["object"]) for stop in (start, *clamps, end)]
            changes = [index for index in range(len(sides) - 1) if sides[index] != sides[index + 1]]
            if len(changes) != 1:
                raise Refused(f"clamps cross the pin of {child.name!r} {len(changes)} times: list them in order along the hose, those on the start's side of the pin first; nothing changed.")
            pin = {"origin": axis[:3, 3], "axis": axis[:3, 2], "current": current, "limits": limits, "before": changes[0], "child": child, "child_first": sides[0],
                   "point": on["matrix"][:3, 3] + on["matrix"][:3, 2] * joint["standoff"]}
        rest, moved, through = self.trees(start["depsgraph"], hose, pin and pin["child"], kits)
        reach = need + 2.0 * floor + self.step
        roomy = route.BEND * floor  # room beyond need a leg is searched with: what the arc of a quarter turn at the floor takes
        far, far_rest, far_moved = self.reader((rest, moved, through), reach), self.reader((rest,), reach), self.reader((moved,), reach)
        exempt = max(lead, need)  # a bundle wider than its lead stands on its own port's face that far
        stand = sizes["envelope"] + self.clearance + r  # a clamped bundle's centre line above the socket's face: its pad is one radius thick
        ends = [port["matrix"][:3, 3] + port["matrix"][:3, 2] * (lead + floor) for port in (start, end)]  # a leg starts where the first bend has its floor's length of straight behind it
        stops = [("clamp", f"clamps[{index}]", clamp["matrix"][:3, 3] + clamp["matrix"][:3, 2] * stand, clamp["matrix"][:3, 1]) for index, clamp in enumerate(clamps)]
        if pin is not None:
            stops.insert(pin["before"], ("pin", "the pin", pin["point"], None))
        sized = {"need": need, "floor": floor, "lead": lead, "exempt": exempt, "roomy": roomy, "held": 2.0 * 2.0 * r + floor, "kept": 4.0 * 2.0 * r,  # a clamp keeps 2 outside diameters of straight each side of its point
                 "far": far, "far_rest": far_rest, "far_moved": far_moved, "room": lambda a, b: route.room(a, b, far, need), "pin": pin, "joint": joint}
        steps = [self.step] + [self.step / 2.0] * (self.step / 2.0 >= HOSE_FINEST)
        shaped, tried, blocked = None, [], None
        try:
            for step in steps:  # a seed's vertices follow its lattice: a route is refused only after other lattices gave their seeds
                occupied = self.reader((rest, moved, through), need + roomy + route.REACH * step)
                for offset in HOSE_OFFSETS:
                    try:
                        points, kinds, voxels = self.seed(start, end, ends, stops, occupied, step, offset, sized)
                        shaped = (*self.routed(points, kinds, sized), voxels, {"step": round(step, 6), "offset": list(offset)})
                        break
                    except route.Blocked as error:  # where a waypoint stands: no other seed lifts it
                        blocked = str(error)
                        break
                    except route.RouteError as error:
                        tried.append(str(error))
                if shaped is not None or blocked is not None:
                    break
            if shaped is None:
                for what, port, towards in (("start", start, stops[0][2] if stops else ends[1]), ("end", end, stops[-1][2] if stops else ends[0])):
                    tip, out = port["matrix"][:3, 3] + port["matrix"][:3, 2] * lead, port["matrix"][:3, 2]
                    if (lead >= need and np.linalg.norm(towards - tip) > 2.0 * floor and float(far(tip[None])[0]) >= need - route.HELD
                            and not route.leaves(tip, out, floor, far, need)):
                        raise route.RouteError(f"the bundle is too stiff to leave its {what}: from the end of its lead at {route.spot(tip)} no curve that bends at the floor radius {floor:.4g} m or wider "
                                               f"keeps {need:.4g} m from what stands within {2.0 * floor:.4g} m of it (a lower bend, thinner hoses, or more room before the port)")
                if blocked is not None:
                    raise route.RouteError(blocked)
                origins = ", ".join("(" + ", ".join(f"{v:g}" for v in offset) + ")" for offset in HOSE_OFFSETS)
                raise route.RouteError(f"the search found no route: it tried step{'s' if len(steps) > 1 else ''} {' and '.join(f'{step:g}' for step in steps)}, each on grid origins {origins} of a step, "
                                       f"and refined each seed in continuous space; this does not show that no route exists. The first refusal: {tried[0]}")
            curve, made, sagged, least, swing, refined, voxels, seeded = shaped
            built = self.built(curve, start, clamps, stand, r, sizes["spread"], half_width)
        except route.RouteError as error:
            raise Refused(f"{error}; nothing changed.") from None
        world = np.array(start["object"].matrix_world)
        built = built._replace(V=(built.V - world[:3, 3]) @ world[:3, :3])  # into the start's object's frame: the hose is its child
        rebuilt = hose is not None
        if rebuilt:
            mesh = hose.data
            mesh.clear_geometry()
        else:
            mesh = bpy.data.meshes.new(self.object_name)
        write_mesh(mesh, built)
        if not rebuilt:
            hose = bpy.data.objects.new(self.object_name, mesh)
            context.scene.collection.objects.link(hose)
        hose.parent = start["object"]
        hose.matrix_world = start["object"].matrix_world.copy()  # read by a report; no depsgraph update here
        seat(hose, np.eye(4))
        hose[HOSE] = json.dumps({"object_name": self.object_name, "start": self.start, "end": self.end, "count": self.count, "radius": self.radius, "spread": self.spread,
                                 "clearance": self.clearance, "bend": self.bend, "step": self.step, "sag": self.sag, "clamps": json.loads(self.clamps),
                                 "joint": json.loads(self.joint) if self.joint else None})
        radii = made.radii[np.isfinite(made.radii)]
        report = {"object": hose.name, "rebuilt": rebuilt, "hoses": self.count, "length": round(float(np.linalg.norm(np.diff(curve, axis=0), axis=1).sum()), 6),
                  "lengthChange": None if swing is None else round(swing["lengthChange"], 6), "floor": round(floor, 6),
                  "clearance": None if not math.isfinite(least) else round(least - sizes["envelope"], 6), "capped": round(reach - sizes["envelope"], 6),
                  "voxels": voxels, "seed": {**seeded, "refined": refined}, "sag": [round(drop, 6) for drop in sagged],
                  "rolls": None if swing is None else swing["rolls"], "worstRoll": None if swing is None else swing["worstRoll"],
                  "worstClearance": None if swing is None or not math.isfinite(swing["least"]) else round(swing["least"] - sizes["envelope"], 6), **measured(mesh)}
        report["radii"] = {"least": round(float(radii.min()), 6) if len(radii) else None}
        report["radii"]["corners"] = fitted(report, "corners", [round(float(v), 6) for v in radii])
        return report

    @staticmethod
    def chain(obj) -> list:
        """An object and its parents, nearest first."""
        found = []
        while obj is not None:
            found.append(obj)
            obj = obj.parent
        return found

    @staticmethod
    def frame(context, text: str, what: str, kinds, kits, loose: bool = False) -> dict:
        """What a hose reads at 'Object:socket': {object, matrix (the socket's world frame), size, type, name, depsgraph}.
        The socket is a kit part's, of one of `kinds` (any when None); with `loose`, 'Object' alone names an empty and
        its own frame. Refuses a name with no object, a part that is scaled (rigid), a socket the part does not have or
        of another type, and an object Blender does not evaluate."""
        name, socket = (text, "") if text in bpy.data.objects or ":" not in text else text.rsplit(":", 1)
        obj = bpy.data.objects.get(name)
        if obj is None:
            raise Refused(f"{what}: no object named {name!r}; nothing changed.")
        if not socket:
            if not loose or obj.type != "EMPTY":
                raise Refused(f"{what} {text!r} names no socket: give 'Object:socket'" + (", or an empty whose z the hose leaves along" if loose else "") + "; nothing changed.")
            rigid(obj)
            return {"object": obj, "matrix": np.array(obj.matrix_world), "size": None, "type": "empty", "name": text, "depsgraph": evaluable(context, obj)[0]}
        part, built = built_part(obj, kits)
        found = [s for s in built.sockets if s["name"] == socket]
        if not found:
            raise Refused(f"{what}: {obj.name!r} (a {part['name']}) has no socket {socket!r}; its sockets: {', '.join(s['name'] for s in built.sockets) or 'none'}; nothing changed.")
        if kinds is not None and found[0]["type"] not in kinds:
            raise Refused(f"{what}: socket {socket!r} of {obj.name!r} is a {found[0]['type']} socket; this takes a {' or '.join(kinds)} socket; nothing changed.")
        return {"object": obj, "matrix": np.array(obj.matrix_world) @ found[0]["matrix"], "size": found[0]["size"], "type": found[0]["type"], "name": text,
                "depsgraph": evaluable(context, obj)[0]}

    def rows(self):
        """(the clamps' 'Object:socket' texts, the joint as {socket, standoff} or None), each refused by shape."""
        try:
            clamps, joint = json.loads(self.clamps or "[]"), json.loads(self.joint) if self.joint else None
        except ValueError as error:
            raise Refused(f"clamps and joint must be JSON ({error}); nothing changed.") from None
        if not isinstance(clamps, list) or len(clamps) > HOSE_CLAMPS:
            raise Refused(f"clamps must be a JSON array of 0 to {HOSE_CLAMPS} objects; nothing changed.")
        for index, row in enumerate(clamps):
            if not isinstance(row, dict) or set(row) != {"socket"} or not isinstance(row["socket"], str):
                raise Refused(f"clamps[{index}] must be an object of socket, an 'Object:socket' text; nothing changed.")
        if joint is not None:
            if (not isinstance(joint, dict) or set(joint) != {"socket", "standoff"} or not isinstance(joint["socket"], str)
                    or not (core.finite(joint["standoff"]) and 0.0 <= joint["standoff"] <= 10.0)):
                raise Refused("joint must be an object of socket (an 'Object:socket' text) and standoff (0 to 10): the pin's roll range is its connection's limits "
                              "(brokkr_kitbash.joint); nothing changed.")
        return [row["socket"] for row in clamps], joint

    def crossed(self, start, end, kits) -> tuple:
        """(the pins, the slides) between two objects, each [(child, the parent's socket, roll)]: a connection is a
        child's parent pointer and its kit_parent_socket (link); it is a pin when that socket's type states dof
        revolute in the parent's kit and a slide when it states prismatic. Read along both parent chains up to the
        first object they share; with none shared, along both whole chains."""
        up, down = self.chain(start), self.chain(end)
        shared = [obj for obj in up if obj in down]
        between = up[:up.index(shared[0])] + down[:down.index(shared[0])] if shared else up + down
        found = {"revolute": [], "prismatic": [], None: []}
        for child in between:
            stated = link(child)
            if stated is None or child.parent is None or PART not in child.parent:
                continue
            for socket in (s for s in built_part(child.parent, kits)[1].sockets if s["name"] == stated[1]):
                found[dof(child.parent, socket)].append((child, socket, stated[2]))
        return found["revolute"], found["prismatic"]

    def trees(self, depsgraph, hose, child, kits):
        """(a tree of every mesh the depsgraph evaluates but this hose, the pin's child side and the hoses through
        the pin; a tree of the child side: the objects whose parent chain passes `child`; a tree of the other hoses
        that cross the pin of `child`), in world space; None for a side with no face. Membership of the depsgraph is
        what makes a mesh an obstacle: no flag or name is read for that. A hose through the same pin bends with it and
        belongs to neither side: it is an obstacle where it stands (the first two trees and it are what a route keeps
        clear of), and across the rolls each hose is measured against the parts of the two sides, not against where
        the other hose stood. Only evaluated meshes are read: no datablock is made or freed."""
        sides = ([], [], [])
        for evaluated in depsgraph.objects:
            source = evaluated.original
            if evaluated.type != "MESH" or source == hose or not len(evaluated.data.polygons):
                continue
            mesh, world = evaluated.data, np.array(evaluated.matrix_world)
            points = np.zeros(3 * len(mesh.vertices))
            mesh.vertices.foreach_get("co", points)
            mesh.calc_loop_triangles()
            corners = np.zeros(3 * len(mesh.loop_triangles), dtype=np.int32)
            mesh.loop_triangles.foreach_get("vertices", corners)
            sides[2 if child is not None and self.through(source, child, kits) else int(child is not None and child in self.chain(source))].append((points.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3], corners.reshape(-1, 3)))
        made = []
        for side in sides:
            offsets = np.cumsum([0] + [len(points) for points, _ in side[:-1]])
            made.append(BVHTree.FromPolygons(np.vstack([points for points, _ in side]).tolist(), np.vstack([corners + offset for (_, corners), offset in zip(side, offsets)]).tolist())
                        if side else None)
        return made

    def through(self, source, child, kits) -> bool:
        """Whether an object is a hose whose two stated ends stand on the two sides of the pin of `child`."""
        try:
            stated = json.loads(source.get(HOSE, "null"))
            ends = [bpy.data.objects.get(text if text in bpy.data.objects else text.rsplit(":", 1)[0]) for text in (stated["start"], stated["end"])]
        except (ValueError, TypeError, KeyError, AttributeError):
            return False
        return None not in ends and any(found[0] == child for found in self.crossed(ends[0], ends[1], kits)[0])

    @staticmethod
    def reader(trees, cap: float):
        """A route distance over trees: how far each point stands from the nearest face, no further than cap (a capped
        find_nearest costs 3.4 us on 82,000 faces where an uncapped one costs 100)."""
        def distance(points):
            out = np.full(len(points), cap)
            for tree in trees:
                if tree is not None:
                    for index, point in enumerate(np.asarray(points, dtype=np.float64).tolist()):
                        found = tree.find_nearest(point, cap)[3]
                        if found is not None and found < out[index]:
                            out[index] = found
            return out
        return distance

    @staticmethod
    def seed(start, end, ends, stops, occupied, step, offset, sized):
        """(points, kinds, the voxels each leg searched) of one seed: every leg searched on the grid of `step` at
        `offset` and pulled (route.leg), joined port to port. A point's kind says what holds it: "P" a port, "E" the
        end of a fitting's straight, "I" and "O" where the hose comes onto and leaves a clamp's straight, "J" the
        pin point; None is a vertex the search put there, which a refinement may move."""
        points, kinds, voxels, at, came = [start["matrix"][:3, 3]], ["P"], [], ends[0], "start"
        for kind, label, point, y in stops + [("end", "end", ends[1], None)]:
            into, out = point, point
            if kind == "clamp":
                into, out = sorted((point - y * sized["held"], point + y * sized["held"]), key=lambda p: float(np.linalg.norm(p - at)))
            name = f"leg {len(voxels) + 1} ({came} to {label})"
            for pad in (sized["roomy"], 0.0):  # with room for its bends where a way with that room exists; a clamp stands nearer its seat than that
                try:
                    pulled, searched = route.leg(at, into, occupied, sized["far"], sized["need"], step, HOSE_MARGIN, HOSE_VOXELS, name, pad, offset)
                    break
                except route.Blocked:
                    raise
                except route.RouteError:
                    if pad <= 0.0:
                        raise
            if kinds[-1] != "J":  # a leg from the pin point starts on the point the last one ended on
                points.append(pulled[0])
                kinds.append("E" if came == "start" else "O")
            points += list(pulled[1:])
            kinds += [None] * (len(pulled) - 2) + [{"pin": "J", "clamp": "I", "end": "E"}[kind]]
            voxels.append(searched)
            at, came = out, label
        return np.array(points + [end["matrix"][:3, 3]]), kinds + ["P"], voxels

    @staticmethod
    def straights(points, kinds, sized):
        """(keep, centred, least) for route's fillet and strain: a clamp's straight keeps its length in its middle,
        and the corner at the pin holds the tangent its sharpest turn of the joint's range takes at the floor."""
        clamped = np.array([a == "I" and b == "O" for a, b in zip(kinds, kinds[1:])])
        least, pin = np.zeros(len(points) - 2), sized["pin"]
        if pin is not None:
            j = kinds.index("J")
            before, after = points[j] - points[j - 1], points[j + 1] - points[j]
            if min(np.linalg.norm(before), np.linalg.norm(after)) > 1e-9:
                before, after = before / np.linalg.norm(before), after / np.linalg.norm(after)
                if pin["child_first"]:  # read from the parent's side, as route.passes turns it
                    before, after = -after, -before
                low, high = (v - pin["current"] for v in pin["limits"])
                least[j - 1] = sized["floor"] * math.tan(min(route.sharpest_turn(before, after, pin["axis"], low, high), route.STIFF) / 2.0)
        return np.where(clamped, sized["kept"], 0.0), clamped, least

    def routed(self, points, kinds, sized):
        """(curve, its fillet, sags, least distance, passes, whether the seed was refined) of one seed: shaped as it
        is, sagged and then taut (slack yields to clearance); and where that is refused, refined in continuous space
        (route.relax: until every segment has the straight its corners' tangents take at the floor, each moved
        segment proven clear with the room a leg is pulled with) and shaped again. Refuses with what each shaping
        was refused for, by name."""
        fixed = np.array([point for point, kind in zip(points, kinds) if kind is not None])
        padded = lambda p: np.asarray(sized["far"](p)) - np.minimum(sized["roomy"], 0.5 * np.linalg.norm(np.asarray(p)[:, None] - fixed[None], axis=2).min(axis=1))  # noqa: E731
        refusals = []
        for refined in (False, True):
            if refined:
                moved, tags = route.relax(points, kinds, lambda p, g: route.strain(p, sized["floor"], sized["lead"], *self.straights(p, g, sized)),
                                          lambda a, b: route.clear(a, b, padded, sized["need"], 1.5), sized["floor"])
                if len(moved) == len(points) and np.allclose(moved, points, atol=1e-12):
                    break
                points, kinds = moved, tags
            for depth in dict.fromkeys((self.sag * 2.0 * self.radius, 0.0)):
                try:
                    return (*self.shaped(points, kinds, depth, sized), refined)
                except route.RouteError as error:
                    refusals.append((("sagged" if depth > 0.0 else "taut") + (", refined" if refined else ""), str(error)))
        raise route.RouteError(refusals[0][1] if len({text for _, text in refusals}) == 1 else "; ".join(f"{how}: {text}" for how, text in refusals))

    def shaped(self, points, kinds, depth, sized):
        """(curve, its fillet, the metres each leg sagged, the least distance outside the leads, the joint's passes or
        None) of a polyline at one sag depth: each leg sagged (the runs between held points, but a fitting's straight
        and a clamp's), one fillet, one verification, and with a pin its whole range: the rolls from the range's low
        to its high every ROLL_STEP degrees, each answering for the rolls about it, and more between them where one
        falls short (route.passes)."""
        hung, tags, sagged = [points[0]], [kinds[0]], []
        held = [index for index, kind in enumerate(kinds) if kind is not None]
        for a, b in zip(held, held[1:]):
            run = points[a:b + 1]
            if (kinds[a], kinds[b]) not in (("P", "E"), ("E", "P"), ("I", "O")):
                run, drop = route.sag(run, depth, sized["room"])
                sagged.append(drop)
            hung += list(run[1:])
            tags += [None] * (len(run) - 2) + [kinds[b]]
        points, pin = np.array(hung), sized["pin"]
        keep, centred, least = self.straights(points, tags, sized)
        made = route.fillet(points, sized["room"], sized["floor"], sized["lead"], keep, centred, least)
        clearance = route.verify(made.curve, sized["far"], sized["need"], sized["exempt"])
        swing = None
        if pin is not None:
            j, order = tags.index("J"), slice(None, None, -1) if pin["child_first"] else slice(None)  # passes reads a polyline from the parent's side
            swing = route.passes(points[order], made.t[order], (len(points) - 1 - j) if pin["child_first"] else j, pin["origin"], pin["axis"],
                                 route.rolls_of(pin["limits"][0], pin["limits"][1], ROLL_STEP), ROLL_FINEST, pin["current"], sized["far_rest"], sized["far_moved"],
                                 sized["need"], sized["floor"], sized["exempt"], keep=keep[order])
        return made.curve, made, sagged, clearance, swing

    def built(self, curve, start, clamps, stand, r, spread, half_width):
        """The mesh, in world space: each hose swept along the curve offset across the bundle, two ferrule collars at
        each of its ends, and at each clamp a pad on the socket's face and a strap around the bundle. The ups are
        route.frames', turned so the bundle lies flat on the first clamp."""
        curve = route.thinned(curve, 0.05 * r)  # an arc's chord is at least a twelfth of a radius at the least bend
        steps = np.diff(curve, axis=0)
        steps /= np.linalg.norm(steps, axis=1)[:, None]
        tangent = np.vstack([steps[:1], steps[:-1] + steps[1:], steps[-1:]])
        tangent /= np.linalg.norm(tangent, axis=1)[:, None]
        ups = route.frames(curve, start["matrix"][:3, 1])
        seats = [int(np.argmin(np.linalg.norm(curve - (clamp["matrix"][:3, 3] + clamp["matrix"][:3, 2] * stand), axis=1))) for clamp in clamps]
        if clamps:  # rotation-minimising ups keep their angle to each other: turning the first turns every one as much
            k, z = seats[0], clamps[0]["matrix"][:3, 2]
            turn = math.atan2(float(tangent[k] @ np.cross(ups[k], z)), float(ups[k] @ z))
            ups = route.frames(curve, ups[0] * math.cos(turn) + np.cross(tangent[0], ups[0]) * math.sin(turn))
        side = np.cross(ups, tangent)
        shells, section = [], core.circle(r, HOSE_SEGMENTS)
        for index in range(self.count):
            path = curve + side * ((index - (self.count - 1) / 2.0) * spread)
            shells.append(core.sweep(path, section, ups))
            for at, along_, up in ((path[0], tangent[0], ups[0]), (path[-1], -tangent[-1], ups[-1])):
                shells.append(core.sweep([at, at + along_ * 4.5 * r], core.circle(1.45 * r, HOSE_SEGMENTS), up))
                shells.append(core.sweep([at + along_ * 4.5 * r, at + along_ * 6.0 * r], core.circle(1.2 * r, HOSE_SEGMENTS), up))
        band, reach = 0.5 * r, 1.25 * r + 1e-4  # a strap's thickness, and its mid-line's distance from a hose's centre
        for clamp, k in zip(clamps, seats):
            centre, across, up = curve[k], side[k], ups[k]
            turns = np.radians(np.arange(-90.0, 90.0 + 1e-9, 30.0))
            loop = ([centre + across * (half_width + reach * math.cos(a)) + up * (reach * math.sin(a)) for a in turns]
                    + [centre - across * (half_width + reach * math.cos(a)) - up * (reach * math.sin(a)) for a in turns])
            loop = np.array(loop if half_width > 1e-9 else loop[:6] + loop[7:13])
            shells.append(core.sweep(loop, core.profile("box", band, 2.0 * r, band), tangent[k], closed=True))
            face, out = clamp["matrix"][:3, 3], clamp["matrix"][:3, 2]
            shells.append(core.sweep([face, face + out * (float(((loop - face) @ out).min()) + 0.25 * band)], core.circle(1.5 * r + 0.5 * half_width, HOSE_SEGMENTS), clamp["matrix"][:3, 1]))
        return core.joined(shells)


class BROKKR_KITBASH_OT_plates(PolishOperator):
    """Write a table of hard armour plates (brokkr.plates.v0) into the scene: each plate a mesh on its host, with its
    panels and bolts as children per material and an empty per anchor; a plate this made is rebuilt in place"""
    bl_idname = "brokkr_kitbash.plates"
    bl_label = "Write Hard Plates"
    host: bpy.props.StringProperty(name="Host", description="The object every plate is parented to; empty: none")
    frame: bpy.props.StringProperty(name="Frame", description="The table's frame in the world, a JSON 4x4 of rows; empty: the host's world matrix, or the world with no host")
    side: bpy.props.IntProperty(name="Side", default=1, min=-1, max=1, description="1, or -1: the table mirrored across its x = 0")
    prefix: bpy.props.StringProperty(name="Prefix", description="Written before every plate's name")
    table: bpy.props.StringProperty(name="Table", description="A brokkr.plates.v0 document, as JSON")

    @kit_work
    def work(self, context):
        host, world, table, built = self.read()
        plans, taken = [], set()
        for entry in built:
            plans.append(self.plan(entry, table["plates"][entry["row"]], taken))
        inside = [plan["name"] for plan in plans if host is not None and (plan["name"] == host.name or plan["object"] in BROKKR_KITBASH_OT_hose.chain(host))]
        if inside:
            raise Refused(f"host {host.name!r} is, or stands under, the plate {inside[0]!r} this call writes: a plate is no host of itself; nothing changed.")
        report = bounded({"plates": [{"name": plan["name"], "rebuilt": plan["object"] is not None, **plan["entry"]["report"], "anchors": [name for name, _, _ in plan["anchors"]]} for plan in plans],
                          "host": host.name if host else None, "side": self.side}, "write fewer plates in one call; nothing changed")
        basis = (np.linalg.inv(np.array(host.matrix_world)) if host else np.eye(4)) @ world
        for plan in plans:
            entry, row, obj = plan["entry"], plan["row"], plan["object"]
            if obj is None:
                obj = bpy.data.objects.new(plan["name"], bpy.data.meshes.new(plan["name"]))
                context.scene.collection.objects.link(obj)
            self.write(obj.data, [entry["solid"]], row["mat"])
            self.stand(obj, host, world, basis)
            sync_bevel(obj, row["bevel"], PLATE_ANGLE)
            obj[PLATE_KIND], obj[PLATE] = "hard", json.dumps({**row, "side": entry["side"], "prefix": self.prefix})
            for child in plan["stale"]:
                data = child.data
                bpy.data.objects.remove(child)
                if data is not None and not data.users:
                    bpy.data.meshes.remove(data)
            for name, material, panels, parts in plan["fits"]:
                child = bpy.data.objects.get(name)
                if child is None:
                    child = bpy.data.objects.new(name, bpy.data.meshes.new(name))
                    context.scene.collection.objects.link(child)
                self.write(child.data, parts, material)
                self.stand(child, obj, world, np.eye(4))
                if panels:
                    sync_bevel(child, row["clad"]["bevel"], PANEL_ANGLE)
                    if BEVEL in child.modifiers:
                        child.modifiers[BEVEL].segments = 1
                elif BEVEL in child.modifiers:
                    child.modifiers.remove(child.modifiers[BEVEL])
            for name, record, matrix in plan["anchors"]:
                empty = bpy.data.objects.get(name)
                if empty is None:
                    empty = bpy.data.objects.new(name, None)
                    empty.empty_display_size = 0.05
                    context.scene.collection.objects.link(empty)
                self.stand(empty, obj, world @ matrix, matrix)
                empty[ANCHOR] = json.dumps(record)
        return report

    def read(self):
        """(host or None, the table's frame in the world, the checked table, plate.build's entries), each field refused by
        shape, a PlateError with its path."""
        for name, text, least, most in (("host", self.host, 0, 63), ("frame", self.frame, 0, 1000), ("table", self.table, 1, 32000)):
            if not least <= len(text) <= most:
                raise Refused(f"{name} must be {least} to {most} characters, not {len(text)}; nothing changed.")
        if not re.fullmatch(r"[A-Za-z0-9_.]{0,32}", self.prefix):
            raise Refused(f"prefix {self.prefix!r} must be 0 to 32 characters from a-z A-Z 0-9 _ .; nothing changed.")
        if self.side not in (1, -1):
            raise Refused(f"side must be 1 or -1, not {self.side}; nothing changed.")
        host = None
        if self.host:
            host = bpy.data.objects.get(self.host)
            if host is None:
                raise Refused(f"host: no object named {self.host!r}; nothing changed.")
            rigid(host)
        world = np.array(host.matrix_world) if host else np.eye(4)
        if self.frame:
            try:
                rows = json.loads(self.frame)
            except ValueError as error:
                raise Refused(f"frame is not JSON ({error}); nothing changed.") from None
            if not (isinstance(rows, list) and len(rows) == 4 and all(isinstance(r, list) and len(r) == 4 and all(core.finite(v) for v in r) for r in rows)):
                raise Refused("frame must be a JSON array of 4 rows of 4 finite numbers; nothing changed.")
            world = np.array(rows, dtype=np.float64)
            turn = world[:3, :3]
            if np.abs(turn.T @ turn - np.eye(3)).max() > RIGID or np.linalg.det(turn) < 0 or np.abs(world[3] - (0.0, 0.0, 0.0, 1.0)).max() > 0:
                raise Refused("frame is not rigid: its 3x3 must be a rotation (no scale, mirror or shear) and its last row 0, 0, 0, 1; nothing changed.")
        try:
            document = json.loads(self.table)
        except ValueError as error:
            raise Refused(f"table is not JSON ({error}); nothing changed.") from None
        try:
            table = plate.check(document)
            return host, world, table, plate.build(table, self.side)
        except plate.PlateError as error:
            raise Refused(f"table: {error}; nothing changed.") from None

    def plan(self, entry: dict, row: dict, taken: set) -> dict:
        """What one built entry writes, refused before anything is written: {name, entry, row, object (the plate to
        rebuild, or None), fits [(name, material, holds panels, meshes)], anchors [(name, record, matrix)], stale (the
        plate's fit children and anchors this call no longer makes)}. `taken` is every name the call has planned."""
        name, path, clad = self.prefix + entry["name"], f"table.plates[{entry['row']}]", row["clad"]
        named = [("mat", row["mat"])] + ([("clad.mat", clad["mat"]), ("clad.bolt_mat", clad["bolt_mat"])] if clad else [])
        named += [(f"fits[{j}].{key}", fit[key]) for j, fit in enumerate(row["fits"]) for key in ("mat", "bolt_mat") if key in fit]
        for key, material in named:
            if material not in bpy.data.materials:
                raise Refused(f"{path}.{key}: no material named {material!r}; make it first (createMaterial); nothing changed.")
        obj = bpy.data.objects.get(name)
        if obj is not None:
            if obj.type != "MESH" or PLATE not in obj:
                raise Refused(f"{path}: an object named {name!r} exists and is no plate (it carries no {PLATE}): plates rebuilds only what plates made; nothing changed.")
            live(obj, "rebuilding")
            own_mesh(obj, "rebuilding")
        fits = {}
        if clad:
            for material, panels, mesh in ((clad["mat"], True, entry["panels"]), (clad["bolt_mat"], False, entry["bolts"])):
                if len(mesh[1]):
                    held = fits.setdefault(f"{name}.fit.{material}", [material, False, []])
                    held[1], held[2] = held[1] or panels, held[2] + [mesh]
        for material, mesh in entry["fits"].items():
            fits.setdefault(f"{name}.fit.{material}", [material, False, []])[2].append(mesh)
        anchors = []
        for anchor in entry["anchors"]:
            record = {"kind": anchor["kind"], "id": anchor["name"], "height": anchor["height"]} if anchor["kind"] == "mark" else {"kind": anchor["kind"], "name": anchor["name"]}
            anchors.append((f"{name}.{ANCHORS[anchor['kind']]}.{anchor['name']}", record, np.array(anchor["matrix"])))
        for made, kind in [(name, None)] + [(child, "MESH") for child in fits] + [(empty, "EMPTY") for empty, _, _ in anchors]:
            if len(made.encode("utf-8")) > 63:
                raise Refused(f"{path}: the name {made!r} is {len(made.encode('utf-8'))} bytes, over the 63 an object's name holds: use a shorter prefix, row, material or anchor name; nothing changed.")
            if made in taken:
                raise Refused(f"{path}: the name {made!r} is made twice in this call; nothing changed.")
            taken.add(made)
            other = bpy.data.objects.get(made)
            if kind is not None and other is not None:
                if obj is None or other.parent != obj or other.type != kind:
                    raise Refused(f"{path}: an object named {made!r} exists and is not this plate's (a {'mesh' if kind == 'MESH' else 'empty'} child of {name!r}); nothing changed.")
                if kind == "MESH":
                    live(other, "rebuilding")
                    own_mesh(other, "rebuilding")
        stale = [] if obj is None else [child for child in obj.children if child.name not in taken
                                        and ((child.type == "MESH" and child.name.startswith(name + ".fit.")) or (child.type == "EMPTY" and ANCHOR in child))]
        return {"name": name, "entry": entry, "row": row, "object": obj, "fits": [(child, *held) for child, held in fits.items()], "anchors": anchors, "stale": stale}

    @staticmethod
    def write(mesh, parts, material: str) -> None:
        """Meshes (V, faces) joined into one datablock, cleared first: every face flat, its first material slot the
        material; later slots stay."""
        mesh.clear_geometry()
        offsets = np.cumsum([0] + [len(V) for V, _ in parts[:-1]])
        mesh.from_pydata(np.vstack([V for V, _ in parts]).tolist(), [], [[int(k + offset) for k in face] for (_, faces), offset in zip(parts, offsets) for face in faces])
        (mesh.attributes.get("sharp_face") or mesh.attributes.new("sharp_face", "BOOLEAN", "FACE")).data.foreach_set("value", np.ones(len(mesh.polygons), dtype=bool))
        mesh.update()
        if len(mesh.materials):
            mesh.materials[0] = bpy.data.materials[material]
        else:
            mesh.materials.append(bpy.data.materials[material])

    @staticmethod
    def stand(obj, parent, world, basis) -> None:
        obj.parent = parent
        obj.matrix_world = Matrix(np.asarray(world).tolist())  # read by a report; no depsgraph update here
        seat(obj, basis)


class BROKKR_KITBASH_OT_describe(PolishOperator):
    """List a kit's parts, or one part: params with type, bounds, default and doc, and sockets in the part's frame
    at default params"""
    bl_idname = "brokkr_kitbash.describe"
    bl_label = "Describe Kit"
    bl_options = {"REGISTER"}
    kit: bpy.props.StringProperty(name="Kit", default="mechanical")
    part: bpy.props.StringProperty(name="Part", description="Empty: every part of the kit")

    @kit_work
    def work(self, context):
        return bounded(core.describe(core.load_kit(self.kit), self.part), "name a part to describe it alone")


class BROKKR_KITBASH_OT_report(PolishOperator):
    """Report placed kit parts as the scene has them: kit, part, params, faces, shells, each socket's world frame,
    the connection and the closure and whether each holds, and whether the part is frozen"""
    bl_idname = "brokkr_kitbash.report"
    bl_label = "Report Kit Parts"
    bl_options = {"REGISTER"}
    object_name: bpy.props.StringProperty(name="Object", description="Empty: every object that is a kit part")

    @kit_work
    def work(self, context):
        chosen = [mesh_object(self.object_name)] if self.object_name else sorted(
            (o for o in context.scene.objects if o.type == "MESH" and PART in o), key=lambda o: o.name)
        return bounded({"parts": [part_report(obj, *built_part(obj)) for obj in chosen]}, "name an object to report it alone")


classes = (BROKKR_KITBASH_OT_place_part, BROKKR_KITBASH_OT_set_params, BROKKR_KITBASH_OT_describe, BROKKR_KITBASH_OT_report,
           BROKKR_KITBASH_OT_attach, BROKKR_KITBASH_OT_detach, BROKKR_KITBASH_OT_roll, BROKKR_KITBASH_OT_aim, BROKKR_KITBASH_OT_reach,
           BROKKR_KITBASH_OT_joint, BROKKR_KITBASH_OT_slide, BROKKR_KITBASH_OT_joints, BROKKR_KITBASH_OT_follow,
           BROKKR_KITBASH_OT_close, BROKKR_KITBASH_OT_boolean, BROKKR_KITBASH_OT_cut, BROKKR_KITBASH_OT_cut_many, BROKKR_KITBASH_OT_freeze, BROKKR_KITBASH_OT_thaw,
           BROKKR_KITBASH_OT_ribs,
           BROKKR_KITBASH_OT_shell, BROKKR_KITBASH_OT_hose, BROKKR_KITBASH_OT_plates)


SETTLED_ON = (bpy.app.handlers.depsgraph_update_post, bpy.app.handlers.save_pre)


def register():
    if MISSING is not None or not hasattr(bpy.types.WindowManager, RESULT):
        raise RuntimeError(f"brokkr_kitbash needs brokkr_mesh_polish enabled first ({MISSING or 'its result property is not registered'}).")
    for cls in classes:
        bpy.utils.register_class(cls)
    for handlers in SETTLED_ON:
        handlers.append(settled)


def unregister():
    for handlers in SETTLED_ON:
        handlers.remove(settled)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
