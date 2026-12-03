# Reference views: the camera a picture was drawn through, traced lines scored against the build, and a shell fitted to them

`surfaces/blender/brokkr_reference` is a Blender add-on that fits a scene to a reference image. A concept sheet,
a render or a photograph draws its subject through a camera nobody wrote down; given points whose place in the
world is known and the pixel where the image draws each, `solve_camera` finds that camera, so that a render through
it lays over the image pixel for pixel and a line traced on the image can be scored against the build's edges.

It is a host add-on in Brokkr's sense (`install.md`, "Host add-on actions"), a sibling of `brokkr_mesh_polish`: it
imports that package's operator base and `Refused`, and nothing from `brokkr_bridge`. Enable `brokkr_mesh_polish`
first; `brokkr_reference` refuses to register without it. `brokkr_actions.json` beside its `__init__.py` lists the
three operators agents may run (`solve_camera`, `flow_score`, `fit_shell`); the arithmetic is `core.py` (numpy only, tested without Blender), which a script may
import directly. The action writes its JSON report to `brokkr_mesh_polish_result`, returned in the receipt's
`hostResult`.

The package takes points and traced lines and gives cameras, scores and a fitted sheet. The images, the marks on them, traces and masks belong to whoever
made them; nothing here opens an image.

## Conventions

- World: x right, y forward, z up, metres.
- Pixels: the image's, in whatever unit the points were marked in, u right and v down. `box` is the view's
  rectangle on the image, `u0,v0,u1,v1`; for an image that is one view it is `0,0,width,height`.
- Camera record: `C` is where the camera stands, `R` turns world to camera (rows), the camera looks down its own
  -z with y up (Blender's), `f` is the focal length in pixels, `c` the principal point in pixels. `lens` is `f`
  in millimetres on a 36 mm sensor across the box's width.
- Misses are weighed by a pseudo-Huber loss of 10 px: a build poses some points elsewhere than the image draws
  them, and one such point pulls the camera as its distance, not its square.

The record is the truth. A Blender camera stood at it (`core.blender`) is derived, and `core.camera_of` reads one
back into a record.

## solve_camera

`brokkr_reference.solve_camera`. Host action fields are scalar, so points go in as text:

| field | |
| --- | --- |
| `world` | `name=x,y,z; name=x,y,z ...` |
| `pixels` | `name=u,v; name=u,v ...`; six or more names shared with `world`, the rest ignored |
| `box` | `u0,v0,u1,v1` |
| `model` | `auto` (default), `upright`, `rolled`, `free`, `square` |
| `lens` | mm; 0 (default) solves it, 4 to 4000 holds it |
| `turned` | names, spaces between, of points that turn as one about the vertical through `pivot` |
| `pivot` | `x,y`; absent is `0,0` |
| `camera_name` | a camera object to create or update at the solved camera; absent only computes |
| `width` | pixels across the frame the box becomes (default 1000) |

The models differ in what the camera may do beyond standing somewhere, turning and zooming. `upright` holds it
level with its centre at the middle of the box. `rolled` lets it roll about its line of sight. `free` also solves
the centre: a view cropped off-axis. `auto` solves all three and takes the one that predicts left-out points best
(each point predicted by the camera solved without it), since a freer model always fits the marked points closer.
`square` is for an elevation drawn square-on from far off: the points lie nearly in one plane across the line of
sight, where a small turn of the camera and a narrower subject draw the same picture, so the camera is held looking
straight along a world axis, whichever of the four fits best.

`turned` is for one articulated group (a torso on its waist ring): its turn about the vertical through `pivot` is
solved with the camera and reported as `twist`, in degrees from where the points were given.

With `camera_name` the action creates that camera, or updates it if it exists (an object of that name that is not
a camera is refused): its matrix, lens, shifts, a 36 mm sensor fitted horizontally, `clip_end` raised to four
times the camera's distance if it was nearer, and the scene's render resolution set to `width` by the box's
proportion. It does not make it the scene's active camera and does not touch `resolution_percentage`. A pixel of a
render through it at 100% is then the image's pixel less the box's corner, times `width` over the box's width
(`core.in_frame`; the frame's height is a whole number of pixels, so it can stand half a pixel off the box's).

The report is the camera record: `C`, `R`, `f`, `c`, `box`, `lens`, `lens_band`, `lens_at_bound`, `lens_determined`, `planarity`, `plane`, `rms`, `median`
and `worst` (`[name, pixels]`), `left_out` (the leave-one-out rms), `model`, `tried` (each model's `rms`,
`left_out` and `lens`), `azimuth`, `elevation` and `distance` (where the camera stands round the points' middle),
`roll`, `twist`, and `residuals` (`{name: [du, dv]}`, to a hundredth of a pixel in a receipt); plus `camera` (the
object's name or null) and, when a camera was stood, `blender` (what `core.blender` gave it).

Refusals name their cause: fewer than six shared names, a point that is not finite numbers, a name given twice, a
box of no width or height, a lens outside 4 to 4000 mm. Marks that cannot decide a camera are refused before any
solve: fewer than six different world points or six different pixels among the shared names (the message names two
that share one), pixels all on one line, world points all on one line, and world points all in one plane with the
model `free`. These are exact cases, to a billionth of the marks' extent (`core.EXACT`); points nearly in a line or
a plane are solved, and `lens_determined` and the band say what they leave open. A report never holds a number
that is not finite.

`planarity` is how flat the marked world points are: their least extent over their greatest, 0 for a plane, 0.3
for points spread through a box. World points all in one plane (a deck, a wall, a flat sheet of marks) are solved,
and `plane` is then the degrees between the line of sight and square-on to that plane (it is null otherwise). A
plane never decides the centre, so `auto` tries `upright` and `rolled` only.

Flat marks may not decide the lens, and `lens_determined` says whether these did. Seen obliquely a plane does, by
its foreshortening. Seen square-on it does not: every lens draws it the same from its own distance, and a small
tilt of the plane seen through a long lens draws what a short lens draws square-on, so the marks' error picks the
headline lens. Measured on a plane of thirteen marks through a 50 mm lens, each mark a pixel off, six seeds a tilt:

| degrees off square-on | headline lens, mm | band, mm | `lens_determined` |
| --- | --- | --- | --- |
| 0 | 4 to 4000 | 4 to 4000 | false, all six |
| 3 | 4 to 90 | 4 to 4000 (one 45 to 134) | false, all six |
| 6 | 42 to 62 | from 13 to 84, one 4 to 4000 | false, all six |
| 9 | 46 to 57 | from 35 to 69 | true in five |
| 15 | 48 to 53 | from 44 to 59 | true, all six |
| 30 | 49 to 51 | from 45 to 57 | true, all six |

The band held 50 mm in all 36. With marks 3 px off, one band of nine at 5 degrees did not (68 to 152, not
determined). When `lens_determined` is false, do not read `lens` as the lens: hold `lens` from another view, or mark
a point off the plane.

## How far to trust the lens

Six or more points that are not all in one plane decide a camera. What they decide well is the picture: where each
point is drawn. What a long or square-on view decides badly is how far off the camera stands, because distance
and focal length trade against each other (a dolly zoom) and the picture barely changes. So:

- The focal length is held inside 4 to 4000 mm. Without a bound the solve ran the focal length to overflow on long
  views; past 4000 mm a view is orthographic to any marking. `lens_at_bound` is `"long"` or `"short"` when the
  answer sits at an end: read that as "at least this long", not as a lens.
- `lens_band` is `[low, high]`, walked out from the best lens in steps of a tenth in log f (about 10%) to the first
  lens each way that, held and refitted, misses 1.1 times the best rms. Every lens outside the band misses; each
  end is the first step that did, so the lenses that fit end somewhere in the step before it, and a band is never
  narrower than a step each way. The rms the walk is judged against is never taken under 1 pixel (`core.FINE`):
  marks placed truer than a hand places them fit every lens of a flat view to a millionth of a pixel, and one of
  those would be called best. It is an **equal-error band, not a confidence interval**: it says which lenses the
  marks cannot tell apart, and on probes a few such bands excluded the true lens. A band that ends at 4000 or at 4
  was stopped by the bound.
- For flat marks (`planarity` under 0.12, `core.PLANAR`) a band that reaches one end of the range is reported as
  the whole range, 4 to 4000. What closes the other end of such a band is a tilt of the plane traded against the
  lens, and the marks' error sets that either way: a square-on plane's band read 309 to 4000 mm on one seed with
  the true lens at 50. This gives up the one-sided reading ("at least 300 mm") for flat marks; marks with depth
  keep it.
- `lens_determined` is true when the band lies inside 4 to 4000 mm and spans no more than 1.57 times
  (`core.DECIDED`), false otherwise, and null when `lens` was held.
- There is no prior. Where the data cannot decide, the answer is a wide band rather than a plausible-looking 50 mm.
- Hold `lens` only when views must agree: two views of one subject solved alone may each sit anywhere in their
  bands, and a fit rendered from elsewhere than the reference view depends on the lens the band does not fix.

What this buys and costs, measured on a generated hull rendered at known cameras with 10 to 16 marked points
(Blender 5.3 on Starfire): a 50 mm oblique view with 1 px of marking noise came back at 49.9 mm; a 135 mm view on a
build 2% of its length out came back anywhere from 94 mm to the bound, with the camera's place off by eleven hull
lengths, and a crease lifted through that camera onto the hull's mirror plane was still within 1.4% of the hull's
length of the truth, moving at most 0.6% between the band's ends. A wide band is a warning about the camera's
place, not about a lift made in the view's own frame.

`rms` is the plain root mean square of the misses, in pixels at the marking unit, though the solve minimises the
pseudo-Huber loss; `median` beside it shows when a few points carry the error. A solve with `auto` on 13 points
takes several seconds (three models, each from 16 starts, plus a left-out solve per point per model).

## flow_score: traced lines against built edges

`flow_score` says how much of each traced line the build already carries as an edge. It reads the evaluated meshes
(modifiers applied) and keeps the edges the camera sees: creases (two faces whose normals differ by more than
`angle` degrees, at least one of them facing the camera), contours (one face toward the camera, one away) and open
borders, each where two of three points along it are hidden behind nothing the scene shows. A face that looks away
by its winding does not count as seen, so a cage with flipped normals shows no creases.

| field | |
| --- | --- |
| `camera_name` | the camera object the view is seen through (`solve_camera` stands one) |
| `box` | `u0,v0,u1,v1`: the camera's frame on the image, in the pixels the lines were traced in; absent is the render's own frame from 0,0 |
| `height` | the figure's height in the box's pixels; an edge within 1% of it is near. 0 (default) is the box's height |
| `lines` | `tag: u,v u,v ...; tag: u,v u,v ...` |
| `objects` | `name; name; ...`, the meshes whose edges are read; absent is every mesh the render shows. Everything the scene shows hides |
| `angle` | degrees (default 18) |

The report: `lines` (`{tag: {on, off, run}}`), `edges` (the count of seen edges by kind), `objects` and `height`.
`on` is the share of the line with a seen edge within 1% of the height and within 20 degrees of the line's own
direction; `off` the mean distance to such an edge in % of the height, capped at 5; `run` the longest unbroken
share that is on. The edges themselves are not returned and not kept: they are computed on each call.

The hiding test's sight line stops short of each point by a thousandth (`HIDE`) of the diagonal of the edge's own
piece, the connected part of its mesh that it lies on, so that the edge's own faces do not hide it: a box joined
into one mesh with a ground 200 times its size keeps the box's margin. A surface nearer the edge than that hides
it when it stands further off than a thousandth of the diagonal of the object it belongs to, measured whole: the
margin is the smaller of the two, whatever else the scene holds. A greeble modelled into its hull's own connected
surface has the hull's margin, and a surface nearer it than a thousandth of the hull does not hide it. A strip 0.3% of a box's diagonal in front of an edge hides it at scales 0.01, 1 and
100, and with a ground 20 or 40 times the box among the meshes read; chips a fortieth of a box hide its edge from
0.05% of its diagonal. Past the own object's margin the first surface met decides. Edges read true from cameras to
about 20000 diagonals off, where the ray's own rounding reaches the margin. The action writes nothing to the scene (its row says `changesScene`
because the operator base pushes an undo step).

## fit_shell: a shell's sheet fitted to traces of its hard runs

A kitbash shell (`kitbash.md`, "Making a shell") is blocked in by eye; `fit_shell` moves the cage points of its
traced runs until the runs, as Blender builds them and the cameras draw them, lie on the traces. A run is a hard
crease or rim run of a loft, named as the sheet's creases name runs. The unknowns are the authored points on the
traced runs; a mirrored sheet is one set of points seen twice, so a trace of each half through one camera is two
views of the run (Francois et al. 2003), and that is where depth comes from in a single picture. Each built point
of a run is pulled onto its trace along the trace's normal, and the run's two ends onto the trace's ends; no
point of a trace is matched to a point of the run or of another trace (after Debevec's Facade and Drummond and
Cipolla's edge tracker). A prior holds every point to the sheet as it stands: a move of `share` of the sheet's
diagonal costs what one pixel of miss does.

```json
{"action": "brokkr_reference.fit_shell", "object_name": "Pauldron", "tol": 3,
 "traces": "[{\"camera\": \"Concept\", \"box\": [0, 0, 1024, 1024], \"run\": {\"column\": 3, \"from\": 0, \"to\": 5}, \"side\": 1, \"line\": [[412.5, 96.0], [431.0, 180.2], [440.8, 266.0]]}, {\"camera\": \"Concept\", \"box\": [0, 0, 1024, 1024], \"run\": {\"column\": 3, \"from\": 0, \"to\": 5}, \"side\": -1, \"line\": [[612.0, 90.5], [590.2, 176.0], [583.1, 262.4]]}]"}
```

| field | |
| --- | --- |
| `object_name` | a loft shell made by `brokkr_kitbash.shell`, unscaled; its place in the world is the sheet's frame |
| `traces` | a JSON array, up to 12000 characters, of `{camera, box, run, side, line}` |
| `share` | the prior (default 0.1) |
| `tol` | pixels (default 3): every point of every trace must lie this near its built run |

In a trace, `camera` names a camera object (`solve_camera` stands one) and `box` is its frame on the image, absent
for the render's own; `run` is `{"ring": i, "from": a, "to": b}` or `{"column": j, "from": a, "to": b}` in authored
indices; `side` is 1, or -1 for the mirrored half of a mirrored sheet; `line` is `[[u, v], ...]` in the box's
pixels, drawn from the run's `from` end to its `to` end.

**It returns a fit only where the built runs explain every trace.** After the fit, each trace is walked a pixel
at a time, and every point of it must lie within `tol` of its run as built and drawn. Otherwise the action is
refused, naming the trace, how much of it is unexplained, where along it and by how much, and nothing is returned
as a fit. The fit's own residual is no such test: on strokes doubled back over part of themselves 3% of the view
off, every fit converged and without this check all of them came back, up to 0.10 m wrong on a 2 m crease; with
it every one is refused (the least reads 9 px against the 3 asked). The check also binds the ends: a trace that
runs on past where its run ends, or two traces of a mirrored pair whose tips are not one point and its mirror
image through the camera, are refused at the tip.

**It writes nothing.** The report carries `sheet`, the shell's own request with the traced points moved, ready
for `brokkr_kitbash.shell`, which is the cage's one writer; `flow_score` on the rebuilt shell is the score. The
rest of the report: `traces` (`[{miss_px, unexplained_px}]`: the root mean square distance of the built points
from the trace, and the trace's furthest point from the built run), `points` (`[{ring, point, moved_m, m_per_px,
prior_share}]`, one per moved point) and `seconds`.

`m_per_px` says how far a point slides along its line of sight per pixel of error in the traces (the worst of
the views that trace it), from the inverse of the fit's normal matrix, prior included (Triggs et al. 2000,
sections 9 and 10). `prior_share` is that over `share` x the diagonal: at 1 the traces say nothing about the
point along the sight line and it stands where the blocking put it. Read it per point:

- A run traced on one half only, in one view, reads 1.0 on every point: its depth is the blocking's.
- A mirrored pair reads low where the mirror plane stands well off the sight line. On the Orchid's concept c09
  (plane 34 degrees off, a nearly orthographic camera) the pair's points read 0.12 at most, 0.024 m per px on a
  ship one unit long.
- The sight line is taken whole. Where a run recedes along the view, a cage point's slide along its own run is
  in the reading: the traces do not decide that slide and it does not move the built run. A column 24 to 38
  degrees off the sight line, both halves traced and its built run right to 0.2 mm, reads 0.63 to 0.88 on its
  inner points. A high reading on such a run is not a depth error.
- A run on the mirror plane itself (a spine, a keel) has no partner and reads 1.0.

What it refuses before fitting, naming the trace: a run with an edge under weight 1 (a semi-sharp edge rounds
off by an amount the fit does not model), a run whose end does not hold (a dart; a ring run from point 0 of a
mirrored sheet, which runs on across the middle), a run with a point held partway (a corner point or a crossing
crease: trace it as two), a closed loop, an unknown camera, a line of fewer than two points, a free cage (it has
no rings or columns; `core.fit_runs` takes vertex chains), a scaled shell, and a result that would pass the
16000 characters a receipt carries.

Measured (Blender 5.3 and Python 3.13 on Starfire): a mirrored column of 10 points traced in one view at a time,
from blockings 0.10 m and 0.30 m off a 2 m crease, came back within 0.7 mm in 0.1 to 0.6 s. The Orchid's c09
petal edges, traced by hand through a camera solved from hand marks (13 px rms), are refused at 3 px: the left
trace's first 10 px stand up to 9.2 px off the built run. At 18.5 px they fit in 0.2 s, and from blockings 5%,
10% and 20% of the ship's length off the built run lands in one place, 2.0% of the length from a stand-in mesh
in the mean and 3.4% at worst. A trace drawn by hand through a camera solved by hand wants a `tol` near that
camera's own `rms`, and the acceptance is then that much weaker.

What it gives up: it fits hard runs of a loft only. Silhouettes of the smooth surface, semi-sharp creases and
free cages are not fitted; a run's depth with no mirror partner and no second view is the blocking's.

## What it cannot do

It solves one pinhole camera for one view: no lens distortion, no two views solved together, one turned group and
no other pose. It does not find the points; marking them is the caller's. Points on posed joints fit worse than
points on rigid features of one body, because the build's pose is not the drawing's. It does not say whether the
subject is the right size: a build twice too large is the same picture from twice as far.

## From a script

```python
from brokkr_reference import core
cam = core.solve(world, pixels, box, model="auto")          # dicts by name; the record
u_v = core.project(cam, points)                             # where it draws world points
origin, direction = core.ray(cam, (u, v))                   # a pixel's line of sight
point = core.lift(cam, (u, v), plane_point, plane_normal)   # a traced pixel on a plane
run = core.crease_run(column)                               # the hard crease Blender builds from a cage column
fit = core.fit_sheet(sheet, cage, frame, traces, cams)      # the fitted sheet and its report; cage is brokkr_kitbash.core.sheet(sheet)
score = core.along(line, segments, height)                  # on, off, run against [u0, v0, u1, v1] segments
params = core.blender(cam, 1000)                            # matrix_world, lens, shifts, resolution
cam2 = core.camera_of(params, box)                          # and back
```

The tests are `tests/test_reference.py` (no Blender), `tests/live/reference.py` (a known scene rendered, solved
through the action and rendered again; `reference.result.json` is its last run) and `tests/live/reference_flow.py`
(`crease_run` against Blender's own subdivision, a box and a folded sheet scored by `flow_score`;
`reference_flow.result.json` is its last run) and `tests/live/reference_fit.py` (a mirrored shell blocked off its
design, fitted through the action, rebuilt by `brokkr_kitbash.shell` and scored; `reference_fit.result.json` is
its last run).
