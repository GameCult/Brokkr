# Kitbash parts: machinery from kits

`surfaces/blender/brokkr_kitbash` is a Blender add-on that places parametric machine parts from a **kit**, mates
them **socket** to socket, cuts them with booleans and bakes them. It is the machinery vocabulary of a ship's fixed chassis: the frame, tanks,
actuators, housings and plumbing an agent assembles offline under a hand-fit armor cage, baked once. It is a host
add-on in Brokkr's sense (`install.md`, "Host add-on actions"), a sibling of `brokkr_mesh_polish` and `brokkr_rig`:
it imports the polish package's operator base, `Refused` and `mesh_object`, and nothing from `brokkr_bridge`.
Enable `brokkr_mesh_polish` first; `brokkr_kitbash` refuses to register without it. `brokkr_actions.json` beside
its `__init__.py` lists the twelve operators agents may run. Every action writes a JSON report to
`brokkr_mesh_polish_result`, returned in the receipt's `hostResult`.

Who owns what:

- `brokkr_kitbash/core.py` (numpy and the standard library, no Blender) owns the kit format: what a kit document
  may say (`check_kit`), what a part's params may be (`resolve_params`), and the geometry and socket frames a part
  and its params produce (`build`). There is no other validator of the format.
- `brokkr_kitbash/kits/<name>.v0.json` own kit content. A kit is chosen by name (`a-z`, `0-9`, `_`, at most 32);
  the name is the only thing an intent contributes to the path.
- In the scene, an object's `kit_kit`, `kit_part` and `kit_params` ID properties own what that part is. Its mesh is
  derived from them: `set_params` rebuilds it, and an edit made to the mesh by hand is lost at the next
  `set_params`. Socket frames are derived at every report and stored nowhere.
- Two things would give a part a second owner, and are refused. `set_params` refuses an object whose mesh
  datablock another object uses (a linked duplicate): rebuilding it would change the other while its params stay.
  `set_params` and `report` refuse a part whose world transform scales, mirrors or shears, its parents'
  included: a part's size is its params, and a socket's frame is a rotation and an origin. Set scale to 1 and
  resize with `set_params`.
- A connection between two parts belongs to the child: its parent pointer and its `kit_socket`,
  `kit_parent_socket` and `kit_roll` properties. Where the child stands is derived from them
  ("Assembling parts").
- A closure, the joint that closes a loop, belongs to the closing part: its `kit_close_socket`, `kit_close_to`
  and `kit_close_to_socket` properties. Only `close` writes them and only `detach` clears them. A closure places
  nothing: whether it holds is derived at each report.
- A boolean belongs to its Boolean modifier on the part that is cut. `kit_baked` says `apply` replaced the part's
  mesh with the evaluated one.

## A part, end to end

A kit document is `{schema: "brokkr.kit.v0", kit, doc, socketTypes, parts}`. One part of a kit, whole:

```json
{
 "name": "standoff",
 "doc": "A post on a square foot.",
 "params": [
  {"name": "height", "type": "number", "min": 0.05, "max": 0.5, "default": 0.2, "doc": "foot face to top face"},
  {"name": "radius", "type": "number", "min": 0.01, "max": 0.05, "default": 0.02, "doc": "post radius"},
  {"name": "bolts", "type": "integer", "min": 1, "max": 4, "default": 2, "doc": "bolts along x"}
 ],
 "bevel": "0.1*radius",
 "shapes": [
  {"shape": "box", "size": ["6*radius", "3*radius", "radius"], "at": [0, 0, "0.5*radius"]},
  {"shape": "tube", "r0": "radius", "r1": "0.8*radius", "length": "height-0.5*radius", "segments": 24, "smooth": true,
   "at": [0, 0, "0.5*radius"]},
  {"shape": "repeat", "count": "bolts", "step": ["4*radius/max(bolts-1,1)", 0, 0], "of":
   {"shape": "tube", "r0": "0.3*radius", "r1": "0.3*radius", "length": "0.4*radius", "segments": 6,
    "at": ["-2*radius", 0, "0.9*radius"]}}
 ],
 "sockets": [
  {"name": "foot", "type": "mount", "size": "3*radius", "at": [0, 0, 0], "z": "-z", "y": "+y"},
  {"name": "top", "type": "mount", "size": "1.6*radius", "at": [0, 0, "height"], "z": "+z", "y": "+y"}
 ]
}
```

Lengths are metres in the part's own frame. Unknown keys are refused at every level, and so is a repeated part,
param or socket name, a default outside `[min, max]`, and an integer param with a fractional bound or default.

**Params** are `number` or `integer` with inclusive bounds. A param name is lower case (`a-z`, then `a-z`, `0-9`,
`_`) and is not `min` or `max`.

**Shapes.** Each is one or more closed shells wound outward. `at` (metres) and `rot` (XYZ Euler degrees: about x,
then y, then z, about the shape's own origin) place it, rotation first; both default to zero.

| shape | fields | what it is |
| --- | --- | --- |
| `tube` | `r0`, `r1`, `length`, `segments`, `inner0`?, `inner1`?, `smooth`? | A frustum on +z from radius `r0` at z=0 to `r1` at z=`length`, with n-gon caps. Inner radii above 0 make it hollow (an inner wall and two flat end rings); they are both above 0 or both 0, and below the outer radius. `segments` is 3 to 128. `smooth` shades the walls smooth; caps stay flat. |
| `box` | `size` | A box centred on its origin; every size above 0. |
| `lathe` | `profile`, `segments`, `loop`?, `smooth`? | A profile of `[r, z]` points revolved about +z into one shell, a ring of `segments` (3 to 128) vertices per point. An open profile's end on the axis (`r` exactly 0) is a pole; an end off the axis gets a flat n-gon cap. With `loop` true the last point joins the first and there are no caps (a ring: 3 points or more). `smooth` shades the walls smooth; a band between two points of one `z` (an annulus) and the caps stay flat. A point written `[r, z, "sharp"]` is a crease. |
| `repeat` | `count`, `of`, and `step` or `around` with `center`? | `count` copies (1 to 256) of one tube, box or lathe: at `k * step`, k from 0, or turned `k * 360 / count` degrees, right-handed, about the axis `around` (one of `+x -x +y -y +z -z`) through `center` (default the origin). Exactly one of `step` and `around`. A repeat cannot hold a repeat. |

A lathe's profile is listed out along the bottom and up the outside, as this flanged stub is: a cap of radius 0.1
at z=0, the flange's rim, its top face, the pipe, and a cap of radius 0.05 at z=0.3.

```json
{"shape": "lathe", "segments": 24, "smooth": true,
 "profile": [[0.1, 0], [0.1, 0.02], [0.05, 0.02], [0.05, 0.3]]}
```

The rule behind "up the outside": the profile, closed down the axis from its last `z` to its first (a loop closes
itself), has positive area in (r, z). A profile listed the other way is refused, and so are a negative `r`, an
`r` of 0 anywhere but an open profile's two ends, and a point that repeats the one before it. A flat profile
(every point at one `z`) encloses nothing and is refused whatever its digits: the area must be above 5.1e-10 of
the square of the profile's largest coordinate, which float rounding does not reach and no real profile comes
near. A profile may turn back down inside itself (a bell's inner wall); one that crosses itself is not caught by
`core`, and builds a shell that is not a solid. For a shipped kit `test_no_lathe_profile_crosses_itself` catches
it, at every corner of the part's params. A turned part with many steps is one lathe, and so one shell, where a
stack of tubes is one shell each: a Boolean on it costs less ("Assembling parts").

Smooth shading rounds every bend of a smooth lathe, and the Bevel only cuts edges sharper than 30 degrees. Where
a turned part should show a hard line at a shallower bend (a cone leaving a neck), mark the point:

```json
["big_r", "flange_t+0.15*(length-2*flange_t)", "sharp"]
```

The ring of edges at that point is then shaded as a crease (`Built.sharp`, written to the mesh's `sharp_edge`
attribute by `place_part` and `set_params`). The mark is per point and authored: no angle decides it. It is
refused at an open profile's two ends, which are a cap or a pole. No modifier or auto-smooth setting takes part.

Shells may overlap (a pad that runs into a tank), and a part is then not one solid: reports give the shell count.

**`bevel`** is the width of a Bevel modifier `place_part` adds (2 segments, edges sharper than 30 degrees). Keep it
well under the part's thinnest feature at its smallest params.

**Sockets** are frames. `at` is the origin; `z` is the outward normal (a mating socket faces it), `y` is up (the
roll reference), and x is y cross z; each is one of `+x -x +y -y +z -z` in the part's frame, on different axes.
`size` is a diameter in metres. `type` names one of the kit's `socketTypes`, whose `match` says how sizes are to
be compared when sockets are mated: `equal` (within 1 percent) or `fits` (the child at most the parent). A socket
sits on a flat face of the part whose normal is its `z`; `test_kitbash` checks this for every part of a shipped
kit at its default, smallest and largest params and at seeded draws between.

A pin joint is a socket whose `z` runs along the pin, with its origin on the pin's end face and its `y` along the
part. Two such sockets mate face to face on one pin axis, and the roll of the connection is then the hinge
angle: at 0 the two parts line up, side by side. A pin carries a socket on each of its end faces (`end_a` and
`end_a_back`), so a part can be pinned from either side, and by both at once.

## Assembling parts

**A connection** seats one socket of a child part on one socket of a parent part: the two origins together, the
two normals opposed, and the child turned `roll` degrees about the parent socket's normal (right-handed; at 0 the
two sockets' up axes line up). The child owns it. It is the child's parent pointer, under an identity parent
inverse, and three ID properties on the child: `kit_socket` (its own socket), `kit_parent_socket` and `kit_roll`.
Nothing else stores it: no parent name, no world matrix, no empties. The child's `matrix_basis` is derived,

```text
matrix_basis = S_parent @ Rz(roll) @ FLIP @ inverse(S_child)        FLIP = half a turn about y
```

with `S` each socket's frame in its own part at that part's stored params (`core.mate`). `attach`, `set_params`,
`roll`, `aim` and `reach` write it; nothing else should.

**What may mate** (`core.mate_refusal`): two sockets of one kit and one type whose sizes agree as the type's
`match` says: `equal` within 1 percent of the larger, `fits` with the child at most the parent. `attach` also
refuses, changing nothing:

- a child that has a parent (`detach` it; `setObjectParent` with an empty parent clears a parent it was not
  attached to);
- a parent that is the child, or is below it (a loop);
- an occupied socket: one a child is already attached to, the one the part itself is attached by, or one a
  closure holds, at either end;
- a part that is not a kit part, or is scaled in the world.

A part may carry a child on every socket but the one it hangs by. Connections are a tree: tank, then a tee on
its port, then a nozzle on each free flange of the tee. Nothing moves a part but `attach`, `set_params` and the
three that pose a hinge, through that tree.

**A closure** states the one thing a tree cannot: that a part's second socket also meets something. A brace
hangs from its own bracket by one pin (a connection); its other pin meets the leg's rod (a closure), and the
hull, leg and brace are then a loop. The closing part owns it, one at most, as three ID properties:
`kit_close_socket` (its own socket), `kit_close_to` (the other part, held as a pointer, so it follows a rename)
and `kit_close_to_socket`. The pointer keeps a deleted part in the file as an orphan, so a part counts as gone
when the pointer is empty or the object is in no collection. A spanning tree plus loop-closing
constraints is how closed chains are usually stated (Featherstone, Rigid Body Dynamics Algorithms, ch. 8;
MuJoCo's `connect` equality on its kinematic tree).

`close` writes those three properties and nothing else. It never moves a part: it is accepted only when the two
sockets already meet, origins together and normals opposed within 1e-5, at any roll (a closure is a pin). It
refuses, changing nothing: a part that is not a kit part, is scaled or is in no collection, a part closing on itself, two sockets
that may not mate (the part it names counts as the parent), an occupied socket at either end, a part that
already states a closure, and two sockets that do not meet, saying how far apart they stand.

Making them meet is the caller's work, and nothing in the add-on solves a loop. For two members pinned in one
plane it is a triangle. With `a` and `b` the two members' pin-to-pin lengths and `d` the distance between the
two fixed pins, the angle at the first fixed pin between the line to the second and the first member is

```text
acos((a*a + d*d - b*b) / (2*a*d))
```

which gives the point where the free pins meet. Each member's roll is then the angle, about its fixed pin's
`z`, from that socket's `y` to the direction of the meeting point. `report` gives every socket's world frame to
read these from.

**Posing a hinge.** The roll is a connection's one degree of freedom, and three actions change it where the part
hangs: its parent and both sockets stay, the part is seated again at the new roll, and what is attached to it
follows through parenting. None of them detaches anything. `roll` states the roll. `aim` and `reach` solve it:
with everything but the roll held, a point or an axis of the child moves on a circle as the roll turns, so along
a world direction `d` it reads

```text
d . p(roll) = A cos(roll) + B sin(roll) + C
```

with `A`, `B` and `C` from the parent's world frame, the two sockets and the point or axis in the child's own
frame (`core.roll_terms`). `aim` turns one of the child's own axes (`+x` to `-z`) as far toward `d` as the pin
lets it: `roll = atan2(B, A)`, and the dot it reaches is `C + hypot(A, B)`, reported as `aimed: {roll, dot}`; a
dot under 1 says the pin does not let the axis reach the direction. `reach` brings the origin of one of the
child's sockets to the plane `d . x = height`: `roll = atan2(B, A) ± acos((height - C) / hypot(A, B))`, of the two
the one nearer the roll the part has (a tie takes the smaller), reported as `reached: {roll, residual}`. Both are
exact: nothing is searched. The roll they write is in (-180, 180] and is stored as `kit_roll`; the direction or
plane it was solved for is stored nowhere, so a parent that moves afterwards carries the part with it and nothing
re-aims it.

They refuse, changing nothing: a part that states no connection (`attach` it first), one whose parent was
cleared, a connection `attach` would refuse now (sockets that no longer mate), a zero direction, an `aim` whose
axis or direction lies along the pin (no roll turns one toward the other), and a `reach` to a height the socket's
circle does not cross, naming the range it does. A leg is posed with them from the hip down: `aim` the yoke's
front at where the leg should point, `reach` the last link's clevis to the ground plus the foot's drop, `aim`
the foot's sole at the ground. Each reports `closures` as `set_params` does, the part's own first: a roll moves
everything below the part, can open a closure anywhere there, and never seats one.

A part's report carries `closure`: `null`, or

```json
{"to": "Leg", "socket": "end_b", "toSocket": "rod_end", "residual": 3.9e-07, "holds": true, "reason": null}
```

`residual` is the larger of the largest difference between the two origins and the largest entry of the sum of
the two normals; `holds` is true when it is at most 1e-5 and nothing below applies. When it does not hold,
`reason` says why in a sentence: the other part is gone (`to` is then `null`); the other part cannot be read
against (not a kit part, of another kit, scaled by hand, or without that socket; `residual` is then `null`);
another part's closure names the same socket, which a duplicated closing part leaves behind and which makes
both read not held until one is detached; or the two sockets stand apart. A closure is never seated. `set_params` on either end refuses a change
after which the two sockets may no longer mate (a pin of another size), naming the closure. A change that only
moves a socket (an actuator's `extension` under a closed brace) is accepted and opens the closure: the report
of `set_params` lists every closure in the scene as `closures: [{part, to, holds}]`, those its own part is an
end of first, then those that do not hold, then the rest, so the caller sees which
ones it opened and can solve the rolls again, turn the members with `roll` or `reach`, and find the closure holding.
`detach` clears the closing part's closure together with its connection.

**`set_params` keeps an assembly together.** Sockets move with params (an actuator's `rod_end` with `extension`, a
tank's `port_b` with `length`). After the rebuild `set_params` writes the derived `matrix_basis` of the part
itself, if it is attached, and of each part attached to it; what hangs further down follows through parenting.
Before it writes anything it checks every one of those connections against the part's new sockets, and a change
that breaks one (a `pipe_r` that no longer matches the flange it is bolted to) is refused, naming the
connection.

**Drift.** `setObjectTransform` and `setObjectParent` are Brokkr's own rows and can move or re-parent an attached
child. Reports show it: a part's `connection` is `null`, or

```json
{"parent": "Tee", "socket": "mount", "parentSocket": "c", "roll": 37.0, "residual": 2.1e-07, "holds": true}
```

`residual` is the largest entry of the difference between the socket's world frame and the frame its mate asks
for; `holds` is true when the parent is a kit part of the same kit, both sockets exist, the roll is a number,
the parent inverse is the identity and the residual is at most 1e-5. The next `set_params` on the child or on
its parent (with any param, even at its current value) seats it again. A child whose parent was cleared or
replaced by something that is not a kit part reads `holds` false with a `null` residual, and `set_params`
refuses it: `detach` clears what is left.
A `kit_roll` that is not a finite number (only a hand can write one) reads `roll` `null` and `holds` false, and
`set_params` on the child or its parent refuses it and leaves it as written: `detach` the child and `attach` it
again. `detach` keeps the part where it stands in the world and leaves the parts attached to it attached.

**`boolean`** adds a Boolean modifier named `Kit Boolean <cutter>` to a kit part, above its `Kit Bevel`, so the
cut's edges are bevelled with the rest. The modifier's object is the cutter; the name is a label. The solver is
always Exact with self-intersection on: a kit part is several overlapping closed shells, and without it the
shells cancel where they overlap (the 1.8 m tank with a box cut through a cradle, the pad, a strap and the
barrel keeps 0.251 m3 with self-intersection and 0.006 m3 without). The cost grows with the shells that
overlap, so each turned body of the kit is one lathe. What carries from machine to machine is the ratio to the
same part built as a stack of tubes: 0.31 for the tank's turned body (6 shells against 20), 0.33 for the nozzle
(9 against 24) and 0.81 for a pipe fitting (14 against 19). As absolute times, a box cut from a part at its
defaults, placed through the add-on with its Bevel below the Boolean, evaluated in 0.50 to 0.55 s for the tank
(two sessions), 0.49 s for the nozzle and 0.31 s for a pipe fitting on Blender 5.3 on the workstation Starfire
(medians of four processes of five evaluations). The tank's four lugs, shells 7 to 10, add 1 percent to a cut
that misses them and 4 percent to one through them. The part pays this each time it is evaluated. Keep live booleans few and
`apply` them when the shape is settled. `boolean`
evaluates the part once and reports `evaluated: {faces, volume, nonManifoldEdges}`; `report` never evaluates a
modifier. The cutter is any other mesh object and is not changed: hide it with `setObjectVisibility`. A cutter
with no material leaves the part's material slots as they are; a cutter that has materials brings them, after
the part's own, on the faces it makes.

**`apply`** bakes a part: its mesh becomes the evaluated mesh (booleans and bevel applied), every modifier goes,
and `kit_baked` is set. The material slots are the part's own (an empty one it had included), followed by any
a cutter brought; faces a cutter made from an empty slot of its own take the part's first slot. A baked part
keeps `kit_kit`, `kit_part`, `kit_params` and its connections: its sockets are still derived from the params,
so what is attached to it stays attached and new parts can attach to it, and it can be cut and baked again.
`set_params` refuses it, since the params no longer make the mesh. `exportGltf` with `applyModifiers` already
exports the evaluated mesh; `apply` is for a baked `.blend`.

## Expressions

Every numeric field of a shape or socket, and `bevel`, is a number or a string over the part's params:

```text
+  -  *  /     unary minus     ( )     min(a, b)     max(a, b)     numbers     param names
```

An expression is parsed once and walked against that list when the kit is checked; an attribute, subscript,
power, comparison, any other call, a keyword argument, a lambda or a string is refused there, naming the part and
field. Nothing in a kit is run as Python. Division by zero, a result that is not a finite number, and a `count`
or `segments` that is not whole are refused when the part is built, naming the expression; so is a shape whose
vertices overflow.

## The actions

| action | fields | what it does |
| --- | --- | --- |
| `brokkr_kitbash.describe` | `kit` (default `mechanical`), `part` (default: all) | Parts with their params (type, min, max, default, doc) and sockets in the part frame at default params. Changes nothing. |
| `brokkr_kitbash.place_part` | `kit`, `part`, `object_name`, `params` | A new mesh object at the origin: the part's mesh, a `Kit Bevel` modifier when the part has a bevel, and the three ID properties. Refuses a name an object already has. |
| `brokkr_kitbash.set_params` | `object_name`, `params` | Overlays `params` on the stored ones and rebuilds the mesh in the same datablock: modifiers and material slots stay, and the Bevel width follows. Per-face materials are carried by shape: each shape of the part keeps the material most of its faces had, whatever the new face count. Seats the part and the parts attached to it again; refuses a change that breaks a connection or a closure's mate, and a baked part. Reports the part and `closures`, every closure in the scene as `{part, to, holds}`: its own first, then the broken, then the rest; rows that would not fit a receipt are left off the end and counted in `closuresOmitted`. Each closure in the scene adds a few milliseconds (both its parts are built again to find their sockets). |
| `brokkr_kitbash.report` | `object_name` (default: every kit part) | Each part as the scene has it: kit, part, params, faces, shells, each socket's world frame, `connection`, `closure` and `baked`. Changes nothing and evaluates no modifier. |
| `brokkr_kitbash.attach` | `object_name` (the child), `socket`, `parent_name`, `parent_socket`, `roll` (degrees, -360 to 360, default 0) | Seats the child's socket on the parent's and parents it there. Reports the child. |
| `brokkr_kitbash.detach` | `object_name` | Clears the part's connection and the closure it states; it stays where it stands. Refuses a part that has neither. |
| `brokkr_kitbash.roll` | `object_name`, `roll` (degrees, -360 to 360) | Turns an attached part to that roll where it hangs. Refuses a part that is not attached. Reports the part and `closures` as `set_params` does. |
| `brokkr_kitbash.aim` | `object_name`, `axis` (`+x`, `-x`, `+y`, `-y`, `+z` or `-z`, the part's own), `direction_x`, `direction_y`, `direction_z` (world, any length) | Solves the roll that turns the axis as far toward the direction as the pin lets it, and turns the part to it. Refuses an axis or direction along the pin. Reports the part, `aimed: {roll, dot}` and `closures`. |
| `brokkr_kitbash.reach` | `object_name`, `socket` (one of the part's), `height` (metres, -1000 to 1000), `direction_x`, `direction_y`, `direction_z` (world; default 0, 0, 1) | Solves the roll that brings the socket's origin to `height` along the direction, the nearer of the two, and turns the part to it. Refuses a height out of reach, naming the range. Reports the part, `reached: {roll, residual}` and `closures`. |
| `brokkr_kitbash.close` | `object_name` (the closing part), `socket`, `other_name`, `other_socket` | States that the closing part's socket meets the other part's, closing a loop. Accepted only when they already meet; moves nothing. Reports the closing part. |
| `brokkr_kitbash.boolean` | `object_name`, `cutter`, `operation` (`DIFFERENCE`, `UNION` or `INTERSECT`; default `DIFFERENCE`) | Adds a live Exact Boolean above the Bevel. Refuses a cutter that is the part, is not a mesh, or already cuts it. Reports the part, `booleans: [{cutter, operation}]` and `evaluated`. |
| `brokkr_kitbash.apply` | `object_name` | Bakes the evaluated mesh into the part and clears its modifiers. Refuses a part with no modifiers and a mesh another object shares. Reports the part, `faces`, `volume`, `nonManifoldEdges` and the `cutters` it no longer refers to. |

`params` is `name=value; name=value`; a param left out takes the part's default (`place_part`) or keeps its stored
value (`set_params`). A value outside its bounds is refused with the bounds in the message.

A socket in a report is `{name, type, size, matrix}`: `matrix` is the 4x4 as four rows of 6 decimals, in world
space for every action that reports a placed part. Column 2 is the outward normal, column 1 up, column 3 the
origin. A report over 16000 characters (what a receipt carries) is refused with advice to name one part or
object.

Placing a loose part, look, hiding a cutter and export are Brokkr's own rows: `setObjectTransform`,
`assignMaterial`, `setObjectVisibility`, `exportGltf`. `place_part` has no location or colour fields. Move an
assembly by its root: an attached part is placed by its connection.

## A recipe

`tools/run_intents.py` runs this in a background Blender (`install.md`, private user directories required):

```json
{"requestedBy": "nibu/hands", "outputDir": "/work/out", "hostAddons": ["brokkr_mesh_polish", "brokkr_kitbash"],
 "saveBlend": "/work/out/engine.blend",
 "intents": [
  {"action": "brokkr_kitbash.describe", "part": "tank"},
  {"action": "brokkr_kitbash.place_part", "part": "tank", "object_name": "Tank", "params": "radius=0.3; length=1.4"},
  {"action": "setObjectTransform", "targetObjectName": "Tank", "location": [0, 0.6, 0], "rotationEuler": [1.5708, 0, 0]},
  {"action": "assignMaterial", "targetObjectName": "Tank", "materialName": "Machinery", "color": [0.35, 0.35, 0.35]},
  {"action": "brokkr_kitbash.place_part", "part": "pipe_fitting", "object_name": "Tee", "params": "pipe_r=0.06"},
  {"action": "brokkr_kitbash.attach", "object_name": "Tee", "socket": "a", "parent_name": "Tank", "parent_socket": "port_b"},
  {"action": "brokkr_kitbash.place_part", "part": "nozzle", "object_name": "Nozzle", "params": "throat_r=0.06"},
  {"action": "brokkr_kitbash.attach", "object_name": "Nozzle", "socket": "mount", "parent_name": "Tee", "parent_socket": "c", "roll": 90},
  {"action": "brokkr_kitbash.set_params", "object_name": "Tank", "params": "length=1.8"},
  {"action": "createObject", "objectType": "MESH", "name": "Cutter", "location": [0.3, 0.6, 0], "size": 0.2},
  {"action": "brokkr_kitbash.boolean", "object_name": "Tank", "cutter": "Cutter"},
  {"action": "setObjectVisibility", "targetObjectName": "Cutter", "visible": false},
  {"action": "brokkr_kitbash.apply", "object_name": "Tank"},
  {"action": "brokkr_kitbash.report", "object_name": "Nozzle"},
  {"action": "exportGltf", "filepath": "engine.glb", "selection": ["Tank", "Tee", "Nozzle"]}
 ]}
```

The tank's port is 0.4 of its radius across (0.12 m here), so the tee and the nozzle are given the matching
`pipe_r` and `throat_r`. `set_params` on the tank carries the tee and the nozzle out with its port. The receipts
file holds each report in `hostResult`. `tools/turntable_recipe.py` renders the saved `.blend`.

## The mechanical kit

`kits/mechanical.v0.json`: eleven parts, each along +z, with socket types `flange` (equal), `mount` (fits) and
`pivot` (equal).

| part | params | sockets |
| --- | --- | --- |
| `nozzle` | `throat_r`, `exit_r`, `length`, `wall`, `segments` | `mount` (flange) |
| `tank` | `radius`, `length`, `segments` | `port_a`, `port_b` (flange), `saddle` (mount), `lug_a`, `lug_b`, `lug_a_back`, `lug_b_back` (mount): a lug on each side (+x, and -x for `_back`) of each strap |
| `ribbed_cylinder` | `radius`, `length`, `ribs`, `rib_depth`, `rib_width`, `segments` | `end_a`, `end_b` (flange) |
| `strut` | `length`, `width`, `thickness`, `segments` | `end_a`, `end_a_back`, `end_b`, `end_b_back` (pivot): the two end faces of the pin at each end |
| `actuator` | `body_r`, `body_len`, `rod_r`, `extension`, `segments` | `base`, `base_back`, `rod_end`, `rod_end_back` (pivot); the rod end's two move with `extension` |
| `pipe_fitting` | `pipe_r`, `run`, `branch`, `flange_r`, `flange_t`, `segments` | `a`, `b`, `c` (flange) |
| `radiator_stack` | `fins`, `fin_w`, `fin_h`, `fin_t`, `pitch`, `segments` | `base` (mount) |
| `vent` | `width`, `height`, `depth`, `slats`, `slat_t`, `tilt` | `back` (mount) |
| `plate` | `width`, `height`, `thickness` | `back`, `front` (mount) |
| `reducer` | `big_r`, `small_r`, `length`, `flange_t`, `segments` | `big`, `small` (flange) |
| `bracket` | `pin_r`, `height`, `width`, `ear_t`, `segments` | `mount` (mount), `pivot`, `pivot_back` (pivot) |

`describe` gives the bounds and docs.

Which flanges can meet follows from the sizes: a tank port is `0.4*radius` (0.048 to 0.14), a pipe fitting's
three faces `2*pipe_r` (0.06 to 0.14), a nozzle's mount `2*throat_r` (0.08 to 0.24), and a ribbed cylinder's ends
`2*radius` (0.16 to 0.6). So tanks, fittings and nozzles plumb together, and a ribbed cylinder takes a nozzle
(throat 0.08 and up) or another ribbed cylinder face to face: its smallest flange is larger than the largest
pipe. A reducer joins the two: its `big` face is `2*big_r` (0.16 to 0.6, a ribbed cylinder's whole range) and
its `small` face `2*small_r` (0.048 to 0.14): a tank port over that whole range, and a fitting's face only from
`small_r` 0.03, the smallest pipe. So a chamber hangs in a tank's
tree as tank, tee, reducer, ribbed cylinder, nozzle. Mounts (`fits`) take any part whose seat is no larger than
theirs.

Pins: a strut's are `0.6*width` across (0.024 to 0.072), an actuator's `0.9*body_r` (0.045 to 0.108) and a
bracket's `2*pin_r` (0.024 to 0.108), so a bracket can be sized to either, and a strut pins to an actuator when
`0.6*width` equals `0.9*body_r`. Pinned parts hinge: the roll is the angle between them. A bracket is how a pin
meets a flat seat: its `mount` sits on a plate, a saddle or a tank lug (a lug seats a plate up to `0.3*radius`
wide), and its pin runs across the seat's up axis, so on a tank lug at roll 0 a leg swings in a plane through
the tank's axis. The bracket's `pivot` face lies on its plate's centre plane, so a bracket on a second lug of
the same side, turned half (roll 180), pins on the same plane facing the first. An actuator on one and a strut
on the other then lie in one plane and can meet at a pin: a braced leg.

## Adding a part or a kit

Edit the kit's JSON (or add `kits/<name>.v0.json`, whose `kit` field is `<name>`), then run the tests:

```text
python -m unittest discover -s surfaces/blender/tests -p "test_kitbash.py" -v
```

`MechanicalKitTests` builds every part of `mechanical` at its default, all-minimum and all-maximum params and at
16 seeded draws, and checks that every shell is closed and wound outward, every socket frame is right-handed and
seated on a face that faces its `z`, and no build passes 20000 faces. Choose param ranges so every combination
builds: a `min` or `max` in an expression keeps a derived length positive where two params could cross. A new
part of `mechanical` also joins the part and socket list in `test_the_kit_is_the_eleven_parts_and_three_socket_types`.
`MateTests` covers the mate arithmetic and what may mate, `PoseTests` the closed-form rolls. The operators are
exercised in a real Blender by `tests/live/kitbash.py` (placing and re-parameterising),
`tests/live/kitbash_assembly.py` (attach, detach, `set_params` on assemblies, a braced leg closed by `close`,
boolean and apply) and `tests/live/kitbash_pose.py` (roll, aim and reach).
