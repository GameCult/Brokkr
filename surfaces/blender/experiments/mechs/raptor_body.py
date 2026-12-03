"""RAPTOR's parts (concept sheet images/38.webp, second hero images/43.webp), built mass first from the numbers in
raptor_form.py. One function a part; each returns its objects. Metres at the sheet's 6.8 m. Third pass.

Order of the build, which raptor.py follows and can stop after any step of (RAPTOR_STAGE):
  volume   hull_mass: ONE sculpted mass from the nose to the spine's tip, a mirrored free cage creased down the
           dorsal line and along a chine a side; both runs fitted to their traces on the sheet's side view through
           the side camera (brokkr_reference.core.fit_sheet: the trace fit); the legs' cores on the skeleton
  plates   hull_plates: the armour and glazing as free cages lapped over the mass, each cage vertex found on the
           mass's own built surface (surf)
  full     the skeleton as kit joints (digitigrade.py), each link's sculpted armour (limb_shell: free cages), the
           upper legs' actuators, the bearings, the feet (feet.raptor_claws), the arms, the lasers and the dorsal
           battery from the weapons library, the rear equipment spine (cooling stacks, jump-jet nacelles)

The hull is authored in its own coordinates (raptor_form.SHEET) and stood in the world by OFF; W(yh) is a hull
station's world y.
"""
import json
import math

import bpy
import numpy as np
from mathutils import Matrix, Vector

import digitigrade as DG
import massing as MS
import mechlib as M
import raptor_form as RF
import sidehull as SH

T = Matrix.Translation
I4 = Matrix.Identity(4)
OFF = Matrix(RF.OFF)
CORE = "gunmetal"
P = "khaki"
FIT = {}             # the trace fit's report (hull_mass)
PLATES = {}          # each hull plate's outline as built, hull coordinates: what the plate map draws
CAGES = {}           # free-cage plates as built: {name: {"verts", "authored", "faces", "edges", "creased", "share", "poles"}}
JOINTS = {}          # the kit's joints reports, by root


def W(yh):
    return yh - RF.SHIFT




def freeze(objects):
    """brokkr_kitbash.freeze on each finished object that has modifiers: its evaluated mesh becomes its mesh."""
    n = 0
    for o in objects:
        if o is not None and o.type == "MESH" and any(m.show_viewport for m in o.modifiers):
            try:
                bpy.ops.brokkr_kitbash.freeze(object_name=o.name)
                n += 1
                if o.name in CAGES:
                    M.shade(o, 30.0)          # a cage's facets and walls read flat; only its own soft turns are smoothed
            except RuntimeError as error:
                print(f"FREEZE {o.name}: {str(error).strip()[:160]}", flush=True)
    return n


def faceted(obj, angle=14.0):
    M.shade(obj, angle)
    return obj


def _shell(name, sheet, thickness, levels):
    result = bpy.ops.brokkr_kitbash.shell(object_name=name, sheet=json.dumps(sheet), thickness=thickness, offset=-1.0, levels=levels, bevel=0.0, count_folds=True)
    if "FINISHED" not in result:
        raise SystemExit(f"shell {name}: {result}")
    return json.loads(getattr(bpy.context.window_manager, M.KB.RESULT))


def hull_mass(mat=P, cam=None):
    """SIDE view, the whole body: ONE sculpted mass (raptor_form.hull_cage: 74 authored vertices, two hard runs).
    The cage is blocked under the trace, built, and its dorsal run and its chine are then fitted to their traces on
    the sheet's side view through `cam` (brokkr_reference.core.fit_sheet, the arithmetic of the fit_shell action:
    each built run pulled onto its trace, accepted only where the built runs explain every trace) and the shell is
    rebuilt from the fitted sheet. The dorsal run lies on the mirror plane, which decides its depth; the chine is
    one trace of one half square-on, so its half-width stays the blocking's (the FRONT view's) and only its height
    is the trace's: FIT says so per point. Returns the object; SURF is its built surface, for the plates."""
    import sys
    if str(M.SURFACE) not in sys.path:
        sys.path.append(str(M.SURFACE))
    from brokkr_reference import core as REF
    c = RF.hull_cage()
    name = "Torso.mass"
    poles = poles_of(c["verts"], c["faces"], True)
    sheet = {"verts": [list(map(float, v)) for v in c["verts"]], "faces": [list(f) for f in c["faces"]], "creases": [list(cr) for cr in c["creases"]], "poles": poles, "mirror": True, "rim": 0, "corners": []}
    _shell(name, sheet, 0.08, 3)
    obj = bpy.data.objects[name]
    obj.matrix_world = OFF
    M.update()
    if cam is not None:
        book = RF.BOOK["side"]
        traces = [{"run": {"verts": c["dorsal"]}, "side": 1, "line": book["curve"]}, {"run": {"verts": c["chine"]}, "side": 1, "line": book["chine"]}]
        parsed = M.KB.core.sheet(sheet)
        try:
            fit = REF.fit_sheet(sheet, parsed, np.array(OFF), traces, [cam, cam], share=0.1)
        except REF.ReferenceFitError as error:
            raise SystemExit(f"TRACE FIT refused: {error}")
        moved = [p["moved_m"] for p in fit["points"]]
        FIT.update(traces=[dict(t, run=n) for t, n in zip(fit["traces"], ("dorsal", "chine"))], points=fit["points"], moved_max_m=max(moved), moved_mean_m=float(np.mean(moved)), camera=cam.get("model"))
        print("TRACE FIT", json.dumps(FIT["traces"]), "moved max", round(max(moved), 3), "mean", round(float(np.mean(moved)), 3), "worst prior_share dorsal",
              max(p["prior_share"] for p in fit["points"] if p["vertex"] in c["dorsal"]), "chine", max(p["prior_share"] for p in fit["points"] if p["vertex"] in c["chine"]), flush=True)
        sheet = fit["sheet"]
        rep = _shell(name, sheet, 0.08, 3)
    else:
        rep = _shell(name, sheet, 0.08, 3)
    M.assign(obj, mat)
    M.shade(obj, 40.0)
    edges = len(_edges(_built(sheet["verts"], sheet["faces"], True)))
    creased = rep.get("creases")
    CAGES[name] = {"authored": len(sheet["verts"]), "verts": rep.get("cageVerts"), "faces": rep.get("cageFaces"), "triangles": rep.get("triangles"), "edges": edges, "creased": creased, "share": round(creased / edges, 3),
                   "poles": rep.get("poles"), "folded": rep.get("folded")}
    print(f"CAGE {name}: {CAGES[name]}", flush=True)
    _survey(obj, sheet["verts"])
    return obj


SURF = {}


def _survey(obj, verts):
    """Read the mass's built outer surface (the Subdivision alone, the wall hidden for the reading) into a BVH, in
    the hull's coordinates, and keep the fitted cage's sections: what surf() answers from."""
    import bmesh
    from mathutils.bvhtree import BVHTree
    wall = obj.modifiers["Kit Solidify"]
    wall.show_viewport = False
    bm = bmesh.new()
    bm.from_object(obj, bpy.context.evaluated_depsgraph_get())
    wall.show_viewport = True
    SURF["bvh"] = BVHTree.FromBMesh(bm)
    SURF["bm"] = bm
    v = np.array(verts, float)
    SURF["rings"] = np.vstack([np.repeat(v[:1], RF.PER, 0)[None], v[1:-1].reshape(-1, RF.PER, 3), np.repeat(v[-1:], RF.PER, 0)[None]])      # nose to tail; the tips as collapsed sections
    SURF["ys"] = SURF["rings"][:, 0, 1]
    M.update()


def surf(yh, t, lift=0.0):
    """(x, yh, z) on the mass's built surface at station yh, column t (0 dorsal, 1 deck edge, 2 shoulder, 3 chine,
    4 bilge, 5 keel), lifted `lift` along the surface's normal there. The cage's own point at (yh, t) is found by
    interpolation and the surface's nearest point to it is taken."""
    rings, ys = SURF["rings"], SURF["ys"]
    yh = min(max(yh, ys[-1] + 0.02), ys[0] - 0.02)
    i = int(np.searchsorted(-ys, -yh)) - 1
    i = min(max(i, 0), len(ys) - 2)
    f = (ys[i] - yh) / max(ys[i] - ys[i + 1], 1e-9)
    ring = rings[i] + f * (rings[i + 1] - rings[i])
    j = min(int(math.floor(t)), RF.PER - 2)
    q = ring[j] + (t - j) * (ring[j + 1] - ring[j])
    loc, normal, _, _ = SURF["bvh"].find_nearest(Vector(q))
    if (normal.x < 0) and loc.x > 0.02:
        normal = -normal
    if t <= 0 or t >= RF.PER - 1:
        loc.x, normal.x = 0.0, 0.0
        normal.normalize()
    p = loc + normal * lift
    return (max(float(p.x), 0.0), float(p.y), float(p.z))


def under(x, yh):
    """z of the mass's underside at (x, station yh), hull coordinates."""
    hit = SURF["bvh"].ray_cast(Vector((x, yh, 0.0)), Vector((0, 0, 1)))
    return float(hit[0].z) if hit[0] is not None else RF.bot(yh)


def over(x, yh):
    hit = SURF["bvh"].ray_cast(Vector((x, yh, 12.0)), Vector((0, 0, -1)))
    return float(hit[0].z) if hit[0] is not None else RF.top(yh)


def belly(yh):
    return under(0.0, yh)


def hull_core():
    """The dark body under the plates and inside the mass's wall: the cage drawn in 0.12 m, closed. It is the hull's
    volume for balance.py (the mass's own wall is a shell)."""
    rings = SURF["rings"]
    pts, faces, n = [], [], 2 * RF.PER - 2
    for r in rings[1:-1]:
        mid = np.array([0.0, r[0][1], 0.5 * (r[0][2] + r[-1][2])])
        half = [p + (mid - p) * min(0.12 / max(np.linalg.norm(p - mid), 1e-6), 0.5) for p in r]
        pts += [tuple(p) for p in half] + [(-p[0], p[1], p[2]) for p in half[-2:0:-1]]
    R = len(rings) - 2
    for k in range(R - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, (k + 1) * n + i, (k + 1) * n + j, k * n + j))
    for k, tip in ((0, rings[0][0]), (R - 1, rings[-1][0])):
        near = rings[1 if k == 0 else -2]
        pts.append(tuple(0.7 * tip + 0.3 * np.array([0.0, near[0][1], 0.5 * (near[0][2] + near[-1][2])])))
        c = len(pts) - 1
        for i in range(n):
            j = (i + 1) % n
            faces.append((c, k * n + i, k * n + j) if k == 0 else (c, k * n + j, k * n + i))
    return faceted(MS.solid("Torso.core", pts, faces, OFF, CORE, levels=2, flat=False), 40.0)


def plate_cage(spec, side=1):
    """A plate's cage on the mass's surface, hull coordinates: (verts, faces, creases, corners, inside). Its four
    grid corners are pinned (not one on the mirror seam); its outline is otherwise uncreased."""
    rows, cols = spec["rows"], spec["cols"]
    nr, nc = len(rows), len(cols)
    verts = []
    for yh, lift, rake in rows:
        for t in cols:
            x, y, z = surf(yh + rake * (t - cols[0]), t, lift)
            verts.append((side * x, y, z))
    at = lambda r, k: r * nc + k                                                   # noqa: E731
    faces = [(at(r, k), at(r, k + 1), at(r + 1, k + 1), at(r + 1, k)) for r in range(nr - 1) for k in range(nc - 1)]
    creases = [(at(r, k), at(r + 1, k), 1.0) for k in spec["crease"] for r in range(nr - 1)]
    pins = [(at(r, k), 1.0) for r in (0, nr - 1) for k in (0, nc - 1) if not (spec["mirror"] and abs(verts[at(r, k)][0]) < 1e-6)]
    ym = 0.5 * (rows[0][0] + rows[-1][0])
    ring = [at(0, k) for k in range(nc)] + [at(r, nc - 1) for r in range(1, nr)] + [at(nr - 1, k) for k in range(nc - 2, -1, -1)] + [at(r, 0) for r in range(nr - 2, -1, -1)]
    PLATES[spec["name"]] = {"outline": [[verts[i][1], verts[i][2]] for i in ring], "creases": [[[verts[a][1], verts[a][2]], [verts[b][1], verts[b][2]]] for a, b, _ in creases]}
    return verts, faces, creases, pins, (0.0, ym, 0.5 * (RF.top(ym) + RF.bot(ym)))


def hull_plates():
    """SIDE, FRONT and hero views, image 43, RECESSED COCKPIT inset: the hull's armour and glazing, every plate a
    free cage whose vertices stand on the fitted mass's built surface (raptor_form.hull_plates, plate_cage), lapped
    like scales. Returns the objects."""
    out = []
    for spec in RF.hull_plates():
        for tag, side in ((("R", 1), ("L", -1)) if spec["sided"] else (("", 1),)):
            verts, faces, creases, pins, inside = plate_cage(spec, side)
            out.append(cage(f"Torso.{spec['name']}{tag}", verts, faces, OFF, inside, creases=creases, mirror=spec["mirror"], mat=spec["mat"], thickness=spec["thick"], rim=0, corners=pins))
    return out


def beak():
    """Hero views: the nose's tip, a small solid cap ahead of the NoseCap plate, on the mass's own point."""
    b = M.Build("Torso.Beak", None, OFF)
    pts = [surf(5.64, t, 0.07) for t in (0, 1, 2, 3, 3.7)]
    tip = (0.0, RF.NOSE[0] + 0.05, RF.NOSE[1])
    b[P].hull(pts + [(-x, y, z) for x, y, z in pts[1:]] + [tip, (0.0, RF.NOSE[0] - 0.1, RF.NOSE[1] - 0.12)])
    return b.done(bevel=0.01)


def near(cam, distance=400.0):
    """A square-on camera drawn in to `distance` and levelled about the point its axis meets the subject, its focal
    length scaled with it: the same picture to a square-on view. mechlib.built_edges casts its sight lines from the
    camera's place; the solved side camera stands 989 m off and 24 m under the ground (its 1.6 degree pitch is a
    shift of the frame), so every sight line crossed the stage's ground and every edge read as hidden."""
    R, C = np.array(cam["R"], float), np.array(cam["C"], float)
    mid = C - R[2] * cam["distance"]
    level = np.array([[R[0][0], R[0][1], 0.0], [0.0, 0.0, 1.0], [R[2][0], R[2][1], 0.0]])
    level[0] /= np.linalg.norm(level[0])
    level[2] /= np.linalg.norm(level[2])
    return dict(cam, C=[float(v) for v in mid + level[2] * distance], R=level.tolist(), f=cam["f"] * distance / cam["distance"], distance=distance)


def hull(name):
    return name.startswith(("Torso.",))


# --- free cages (ruling minimal-cages-learned-from-operator) ---------------------------------------------------------

def _edges(faces):
    out = {}
    for f in faces:
        for a, b in zip(f, f[1:] + f[:1]):
            out[frozenset((a, b))] = out.get(frozenset((a, b)), 0) + 1
    return out


def _built(verts, faces, mirror):
    """The cage as built: (faces, seam flags) after the mirror about x = 0, vertices on the seam shared."""
    if not mirror:
        return [list(f) for f in faces]
    reach = max(max(abs(c) for c in v) for v in verts)
    twin, k = {}, len(verts)
    for i, v in enumerate(verts):
        if abs(v[0]) <= 0.005 * reach:
            twin[i] = i
        else:
            twin[i] = k
            k += 1
    return [list(f) for f in faces] + [[twin[i] for i in reversed(f)] for f in faces]


def poles_of(verts, faces, mirror):
    """The authored vertices of irregular valence on the cage as built: not 4 off the boundary, not 2 or 3 on it."""
    edges = _edges(_built(verts, faces, mirror))
    val, rim = {}, set()
    for e, n in edges.items():
        for v in e:
            val[v] = val.get(v, 0) + 1
            if n == 1:
                rim.add(v)
    return sorted(v for v in range(len(verts)) if (val[v] not in (2, 3) if v in rim else val[v] != 4))


def cage(name, verts, faces, frame, inside, creases=(), mirror=False, mat=P, thickness=0.07, levels=2, corners=(), rim=0):
    """A sculpted plate as a FREE cage (brokkr_kitbash.shell, docs/kitbash.md "A free cage"): the fewest vertices
    that hold the form, creases only where it breaks. `verts` and `faces` in the plate's own frame; each face is
    wound to look away from `inside` (a point under the plate); the poles are counted here and declared, as the
    action's gate demands. `frame` stands it in the world. Records what the ruling asks for in CAGES."""
    c = Vector(inside)
    wound = []
    for f in faces:
        p = [Vector(verts[i]) for i in f]
        n = sum(((p[i] - p[0]).cross(p[i + 1] - p[0]) for i in range(1, len(p) - 1)), Vector())
        mid = sum(p, Vector()) / len(p)
        wound.append(list(f) if n.dot(mid - c) > 0 else list(reversed(f)))
    poles = poles_of(verts, wound, mirror)
    sheet = {"verts": [list(map(float, v)) for v in verts], "faces": wound, "creases": [list(cr) for cr in creases], "poles": poles, "mirror": mirror, "rim": rim, "corners": [list(k) for k in corners]}
    result = bpy.ops.brokkr_kitbash.shell(object_name=name, sheet=json.dumps(sheet), thickness=thickness, offset=-1.0, levels=levels, bevel=0.0, count_folds=True)
    if "FINISHED" not in result:
        raise SystemExit(f"cage {name}: {result}")
    rep = json.loads(getattr(bpy.context.window_manager, M.KB.RESULT))
    obj = bpy.data.objects[name]
    obj.matrix_world = Matrix(frame)
    M.assign(obj, mat)
    edges = len(_edges(_built(verts, wound, mirror)))
    creased = rep.get("creases", len(creases) * (2 if mirror else 1))
    CAGES[name] = {"authored": len(verts), "verts": rep.get("cageVerts"), "faces": rep.get("cageFaces"), "triangles": rep.get("triangles"), "edges": edges, "creased": creased,
                   "share": round(creased / edges, 3), "poles": rep.get("poles"), "folded": rep.get("folded")}
    print(f"CAGE {name}: {CAGES[name]}", flush=True)
    return obj


def link_frame(a, b):
    """A frame on a limb's link from joint a to joint b: z along it, y its front, x across (the sign does not
    matter to a mirrored cage)."""
    a, b = Vector(a), Vector(b)
    z = (b - a).normalized()
    x = Vector((-1.0, 0.0, 0.0))
    y = z.cross(x).normalized()
    m = Matrix((y.cross(z), y, z)).transposed().to_4x4()
    m.translation = a
    return m


def limb_shell(name, a, b, rings, crease=(1,), face=1, thickness=0.07, mat=P):
    """A link's sculpted armour: ONE free cage mirrored about the leg's own plane, in the link's frame (z along it
    from joint a, y its front). `rings`: [(metres along the link, [(x, y), ...])], each from the middle (x = 0)
    round one side; `face` -1 lays it on the link's rear. Creased down the columns named, nowhere else; the open
    edge's two corners are pinned. The fewest points that hold the form: three or four a section."""
    nc = len(rings[0][1])
    verts = [(x, face * y, s) for s, pts in rings for x, y in pts]
    at = lambda r, k: r * nc + k                                                   # noqa: E731
    faces = [(at(r, k), at(r, k + 1), at(r + 1, k + 1), at(r + 1, k)) for r in range(len(rings) - 1) for k in range(nc - 1)]
    creases = [(at(r, k), at(r + 1, k), 1.0) for k in crease for r in range(len(rings) - 1)]
    mid = 0.5 * (rings[0][0] + rings[-1][0])
    return cage(name, verts, faces, link_frame(a, b), (0, -face * 0.3, mid), creases=creases, mirror=True, mat=mat, thickness=thickness, rim=0, corners=[(at(0, nc - 1), 1.0), (at(len(rings) - 1, nc - 1), 1.0)])


def thigh_shell(tag, hip, knee):
    """SIDE view (the far leg's long rounded housing from under the chine to the knee) and LEG DETAIL: the upper
    leg's armour, a faired housing over the thigh's front and both flanks, deepest a third of the way down, drawn
    in above the knee so the knee's bearing stands bare; open behind, where the actuators run. 20 vertices."""
    L = (Vector(knee) - Vector(hip)).length
    return limb_shell(f"ThighShell{tag}", hip, knee, [(-0.46, [(0, 0.28), (0.34, 0.26), (0.50, -0.04), (0.48, -0.44)]), (0.12, [(0, 0.60), (0.38, 0.52), (0.53, 0.0), (0.51, -0.36)]),
                                                     (0.42 * L, [(0, 0.64), (0.40, 0.54), (0.52, 0.02), (0.49, -0.28)]), (0.72 * L, [(0, 0.50), (0.33, 0.42), (0.43, 0.0), (0.40, -0.22)]),
                                                     (0.9 * L, [(0, 0.36), (0.26, 0.31), (0.34, 0.0), (0.31, -0.16)])], thickness=0.08)


def shin_shell(tag, knee, hock):
    """LEG DETAIL (composite armor): the sculpted calf, on the shin's upper rear face, swelling below the knee. 12 vertices."""
    L = (Vector(hock) - Vector(knee)).length
    return limb_shell(f"ShinShell{tag}", knee, hock, [(0.3, [(0.0, 0.39), (0.29, 0.34), (0.39, 0.0)]), (0.42 * L, [(0.0, 0.57), (0.35, 0.47), (0.43, 0.03)]), (0.72 * L, [(0.0, 0.47), (0.29, 0.38), (0.36, 0.0)]),
                                                     (0.9 * L, [(0.0, 0.33), (0.22, 0.27), (0.3, 0.0)])], face=-1)


def cannon_shell(tag, hock, ankle):
    """Hero views (the long shield down each lower leg, image 43's the one with the stencils): the cannon's front
    armour. 9 vertices."""
    L = (Vector(ankle) - Vector(hock)).length
    return limb_shell(f"CannonShell{tag}", hock, ankle, [(0.26, [(0.0, 0.38), (0.26, 0.33), (0.34, 0.0)]), (0.5 * L, [(0.0, 0.44), (0.29, 0.36), (0.35, 0.03)]), (0.84 * L, [(0.0, 0.33), (0.22, 0.27), (0.29, 0.0)])])


def pauldron(tag, side):
    """Hero view (the plate over the arm) and image 43 (the boxed plate round the shoulder's bearing): two real
    plates lapped over the shoulder pin, hard against the hull's flank. The upper is a free cage of nine vertices,
    creased once along its waist: its top leans in under the hull's Shoulder plate, its skirt hangs square over
    the arm, the front lower corner cut back. The lower lame is six vertices, uncreased, tucked under the skirt."""
    sx, sy, sz = RF.SHOULDER
    frame = T((side * (sx + 0.2), sy, sz)) @ Matrix.Scale(0.72, 4)
    up = [(-0.18, -0.6, 0.46), (-0.18, 0.0, 0.5), (-0.18, 0.62, 0.42),
          (0.1, -0.7, 0.16), (0.12, 0.0, 0.18), (0.1, 0.76, 0.12),
          (0.1, -0.6, -0.44), (0.12, 0.0, -0.5), (0.1, 0.5, -0.36)]
    lo = [(0.02, -0.5, -0.3), (0.04, 0.0, -0.36), (0.02, 0.42, -0.24), (0.0, -0.4, -0.86), (0.02, 0.0, -0.92), (0.0, 0.3, -0.74)]
    quads = lambda nr, nc: [(r * nc + k, r * nc + k + 1, (r + 1) * nc + k + 1, (r + 1) * nc + k) for r in range(nr - 1) for k in range(nc - 1)]      # noqa: E731
    a = cage(f"Pauldron{tag}", [(side * x, y, z) for x, y, z in up], quads(3, 3), frame, (-side * 1.0, 0, 0), creases=[(3, 4, 1.0), (4, 5, 1.0)], thickness=0.09, rim=0, corners=[(k, 1.0) for k in (0, 2, 6, 8)])
    b = cage(f"PauldronLame{tag}", [(side * x, y, z) for x, y, z in lo], quads(2, 3), frame, (-side * 1.0, 0, -0.5), thickness=0.07, rim=0, corners=[(k, 1.0) for k in (0, 2, 3, 5)])
    return [a, b]


# --- limbs -----------------------------------------------------------------------------------------------------------

CORES = {"thigh": [(0.0, 0.30, 0.30, 0.32, 4.0), (1.0, 0.24, 0.24, 0.24, 4.0)], "shin": [(0.0, 0.25, 0.27, 0.27, 4.0), (1.0, 0.21, 0.22, 0.22, 4.0)], "cannon": [(0.0, 0.2, 0.22, 0.2, 4.0), (1.0, 0.17, 0.18, 0.17, 4.0)]}
NAMES = {"thigh": "Thigh", "shin": "Shin", "cannon": "Cannon"}


def leg_cores(mat=CORE, pose="side"):
    """The legs' structural members, one closed mass a link on the digitigrade skeleton at the SIDE pose: what the
    volume stage shows of the legs (their proportions before any armour), and the dark structure under it after."""
    out = {}
    for side, sx in (("L", -1.0), ("R", 1.0)):
        p = [np.array([sx * RF.HIP_X, y, z]) for y, z in DG.chain(RF.HIP, RF.LINKS, RF.POSES[pose][side])]
        for name, a, b in zip(("thigh", "shin", "cannon"), p, p[1:]):
            out[f"{name}{side}"] = faceted(MS.solid(f"{NAMES[name]}{side}.core", *SH.tube(np.linspace(a, b, 5), CORES[name]), I4, mat, levels=0, flat=False), 20.0)
    return out


def disc(g, at, side, r, x0, x1, segments=40):
    g.lathe(M.frame_at(Vector(at) + Vector((side * x0, 0, 0)), (side, 0, 0)), [(0, 0), (r, 0), (r, x1 - x0), (0, x1 - x0)], segments)


def bearing(name, at, side, r, half, cap=True):
    """LEG DETAIL inset (knee bearings): an exposed bearing on a joint's pin: a dark drum across the limb, on its
    outboard face a stepped steel race, a bolt circle and a khaki hub cap; a plain boss inboard."""
    b = M.Build(name, None, I4)
    d, m, k = b[CORE], b["machine"], b[P]
    at = Vector(at)
    cx = abs(at.x)
    c = (0, at.y, at.z)
    disc(d, c, side, r, cx - half, cx + half)
    disc(m, c, side, 0.86 * r, cx + half, cx + half + 0.06)
    disc(d, c, side, 0.66 * r, cx + half + 0.06, cx + half + 0.1)
    if cap:
        disc(k, c, side, 0.42 * r, cx + half + 0.1, cx + half + 0.17, segments=8)
    m.bolts(M.frame_at((side * (cx + half + 0.06), at.y, at.z), (side, 0, 0)), 0.76 * r, 12, 0.028)
    disc(m, c, side, 0.6 * r, cx - half - 0.06, cx - half)
    return b.done(bevel=0.02)


def actuators(tag, side, hip, knee):
    """The design prompt's massive upper-leg actuators (hero views: the cans behind the thigh's housing): two fat
    cylinders down the thigh's open rear, each a barrel, a gland and a bright rod to a clevis by the knee, under a
    manifold block across their heads."""
    hip, knee = Vector(hip), Vector(knee)
    z = (knee - hip).normalized()
    rear = Vector((1, 0, 0)).cross(z) * -1
    b = M.Build(f"Actuators{tag}", None, I4)
    d, m, s = b[CORE], b["machine"], b["steel"]
    L = (knee - hip).length
    for dx in (-0.25, 0.25):
        a = hip + Vector((dx, 0, 0)) + rear * 0.52 + z * 0.04
        f = M.frame_at(a, z, (1, 0, 0))
        d.lathe(f, [(0, 0), (0.23, 0), (0.23, 0.5 * L), (0.26, 0.5 * L), (0.26, 0.56 * L), (0.15, 0.58 * L), (0, 0.58 * L)], 28)
        s.lathe(f @ T((0, 0, 0.58 * L)), [(0, 0), (0.1, 0), (0.1, 0.3 * L), (0, 0.3 * L)], 20)
        m.lathe(f @ T((0, 0, 0.86 * L)), [(0, 0), (0.1, 0), (0.1, 0.1), (0, 0.1)], 16)
        m.bolts(f @ T((0, 0, 0.56 * L)), 0.14, 8, 0.02)
    d.box(M.frame_at(hip + rear * 0.52 + z * 0.02, z, (1, 0, 0)), (0.56, 1.0, 0.3))
    d.box(M.frame_at(knee + rear * 0.3 - z * 0.1, z, (1, 0, 0)), (0.32, 0.66, 0.2))
    return b.done(bevel=0.0)


def hydraulics(tag, hock, ankle, face=-1, r=0.085, off=0.3):
    """LEG DETAIL inset (hydraulics): a link's bare struts, two bright rods in dark sleeves down its rear (`face` 1:
    its front) from joint to joint."""
    hock, ankle = Vector(hock), Vector(ankle)
    z = (ankle - hock).normalized()
    rear = Vector((1, 0, 0)).cross(z) * -1
    b = M.Build(f"Hydraulics{tag}", None, I4)
    L = (ankle - hock).length
    for dx in (-0.13, 0.13):
        f = M.frame_at(hock + Vector((dx, 0, 0)) - rear * face * off + z * 0.18, z, (1, 0, 0))
        b[CORE].lathe(f, [(0, 0), (r, 0), (r, 0.42 * L), (1.2 * r, 0.42 * L), (1.2 * r, 0.47 * L), (0, 0.47 * L)], 20)
        b["steel"].lathe(f @ T((0, 0, 0.47 * L)), [(0, 0), (0.6 * r, 0), (0.6 * r, 0.34 * L), (0, 0.34 * L)], 16)
    return b.done(bevel=0.0)


def pelvis_block():
    """SIDE, FRONT and REAR views, under the hull between the legs: the dark hip block the axle runs through, hung
    from the keel, and the khaki belly pod under it (the REAR view's rounded pod between the thighs)."""
    hy, hz = RF.HIP
    b = M.Build("PelvisBlock", None, I4)
    top = belly(RF.SHIFT) + 0.3
    b[CORE].hull([(0.5, 0.75, top), (0.5, -0.7, top), (0.52, 0.6, hz - 0.5), (0.52, -0.5, hz - 0.5), (0.34, 0.4, hz - 0.95), (0.34, -0.34, hz - 0.95)], mirror=True)
    b[P].hull([(0.4, 0.82, hz + 0.1), (0.42, 0.72, hz - 0.5), (0.26, 0.5, hz - 1.0), (0.3, 0.92, hz + 0.1), (0.34, 0.8, hz - 0.5), (0.2, 0.56, hz - 1.02)], mirror=True)
    b[P].hull([(0.4, -0.76, hz + 0.1), (0.42, -0.6, hz - 0.5), (0.26, -0.42, hz - 1.0), (0.3, -0.86, hz + 0.1), (0.34, -0.68, hz - 0.5), (0.2, -0.48, hz - 1.02)], mirror=True)
    for side in (-1, 1):
        for j in range(4):
            disc(b["machine"], (0, hy, hz), side, 0.36, 0.56 + 0.08 * j, 0.6 + 0.08 * j)
    return b.done(bevel=0.025)


def legs(cores):
    """The digitigrade skeleton (digitigrade.build: axle, three links a leg, every joint a kit pivot with its
    record), dressed: each link's core, its sculpted armour (limb_shell), the actuators, the struts and the bare
    bearings are authored in the world at the SIDE pose and carried by their links, so they follow every pose; the
    feet are feet.raptor_claws, whose core is the ankle. The joints' limits span the poses the sheets draw, with 15
    degrees to spare. Returns (body, objects)."""
    import feet
    hy, hz = RF.HIP
    widths = [(0.5, 0.5), (0.36, 0.36), (0.3, 0.3)]
    body = DG.build({"hip": (RF.HIP_X, hy, hz), "links": [(length, w, d) for length, (w, d) in zip(RF.LINKS, widths)], "pin_r": 0.09, "axle": {"r": 0.3, "block": 0.9, "hub": 0.4},
                     "pose": RF.POSES["side"]})
    made = [body["pelvis"]]
    body["feet"] = {}
    for side in ("L", "R"):
        sx = 1 if side == "R" else -1
        links = body["legs"][side]["links"]
        hip, knee, hock, ank = (Vector((sx * RF.HIP_X, y, z)) for y, z in DG.chain(RF.HIP, RF.LINKS, RF.POSES["side"][side]))
        dressed = {"thigh": [cores[f"thigh{side}"], thigh_shell(side, hip, knee)] + bearing(f"HipBearing{side}", hip, sx, 0.52, 0.56) + actuators(side, sx, hip, knee) + bearing(f"KneeBearing{side}", knee, sx, 0.4, 0.4),
                   "shin": [cores[f"shin{side}"], shin_shell(side, knee, hock)] + hydraulics(f"Shin{side}", knee, hock, face=1, r=0.08, off=0.33) + bearing(f"HockBearing{side}", hock, sx, 0.3, 0.3, cap=False),
                   "cannon": [cores[f"cannon{side}"], cannon_shell(side, hock, ank)] + hydraulics(side, hock, ank, off=0.31)}
        for name, link in zip(("thigh", "shin", "cannon"), links):
            freeze(dressed[name])
            DG.carry(dressed[name], link)
            made += dressed[name] + [link]
        foot = feet.raptor_claws(f"Foot{side}", links[-1], "clevis", width=1.55, length=2.4, drop=RF.ANKLE_Z, pin_r=0.09)
        foot.level()
        foot.done()
        body["legs"][side]["foot"] = foot.core
        body["feet"][side] = foot
        made += foot.objects
    DG.limits(body, RF.POSES, "side")
    JOINTS["legs"] = DG.report(body["pelvis"])
    return body, made


def arms():
    """Hero view and image 43: compact arms hanging forward under the chest, part of the silhouette, no weapons
    (43's smaller arms are the guide): a second axle through the hull at the shoulders, an upper arm and a forearm
    on kit pins (shoulder, elbow, each with its record); two lapped pauldron plates (free cages) over each
    shoulder, a slab of armour on each forearm, and the joints library's three-fingered gripper, half closed."""
    import hands
    import jointlib as J
    sx, sy, sz = RF.SHOULDER
    axle = M.place("axle", "Shoulders", mat=CORE, span=2 * sx, r=0.18, block=0.4, hub=0.28, pin_r=0.05)
    axle.matrix_world = T((0, sy, sz))
    M.update()
    made = [axle]
    lu, lf = RF.ARM["links"]
    for side, s in (("L", -1), ("R", 1)):
        upper = M.place("link", f"Arm{side}.Upper", mat=CORE, length=lu, width=0.28, depth=0.28, pin_r=0.05)
        M.attach(upper, "tongue", axle, "hinge_l" if s < 0 else "hinge_r", 0.0)
        DG._aim(upper, RF.ARM["angles"][0])
        fore = M.place("link", f"Arm{side}.Fore", mat=CORE, length=lf, width=0.24, depth=0.24, pin_r=0.05)
        M.attach(fore, "tongue", upper, "clevis", 0.0)
        DG._aim(fore, RF.ARM["angles"][1])
        DG._record(upper, "shoulder", (-70.0, 60.0))
        DG._record(fore, "elbow", (-60.0, 60.0))
        b = M.Build(f"Forearm{side}", fore, None)                                    # in the forearm's frame: z along it, y its front (up, as it lies)
        b[P].hull([(0.18, 0.18, 0.1), (0.18, -0.14, 0.1), (0.2, 0.22, 0.5 * lf), (0.2, -0.18, 0.5 * lf), (0.15, 0.16, 0.94 * lf), (0.15, -0.12, 0.94 * lf), (0.11, 0.25, 0.18), (0.11, 0.28, 0.5 * lf), (0.09, 0.2, 0.9 * lf)], mirror=True)
        b[CORE].box(T((0, 0, 0.5 * lf)), (0.27, 0.27, 0.9 * lf))
        bu = M.Build(f"UpperArm{side}", upper, None)
        bu[P].hull([(0.19, 0.2, 0.2), (0.19, -0.16, 0.2), (0.17, 0.18, 0.86 * lu), (0.17, -0.14, 0.86 * lu), (0.1, 0.25, 0.3), (0.1, 0.23, 0.8 * lu)], mirror=True)
        dress = bu.done(bevel=0.02)
        dress += b.done(bevel=0.02)
        p = [Vector((s * sx, y, z)) for y, z in DG.chain((sy, sz), RF.ARM["links"], RF.ARM["angles"])]
        pd = pauldron(side, s)
        cap = bearing(f"ShoulderBearing{side}", p[0], s, 0.3, 0.16, cap=False)
        elb = bearing(f"ElbowBearing{side}", p[1], s, 0.2, 0.16, cap=False)
        along = (p[2] - p[1]).normalized()
        y = Vector((-s, 0.0, 0.0))
        m = Matrix((y.cross(-along), y, -along)).transposed().to_4x4()
        m.translation = p[2] + along * 0.08
        rig = J.Rig(f"Hand{side}", m @ Matrix.Scale(0.5, 4), 0.0, 100.0)
        hands.gripper(rig, 55.0)
        hand = rig.done()
        freeze(pd + dress)
        DG.carry(cap + elb, upper)
        DG.carry(hand, fore)
        made += [upper, fore] + pd + dress + cap + elb + hand          # the pauldrons are the hull's: they stay as the arm swings
    JOINTS["arms"] = DG.report(axle)
    return made


def mounted_at(name, fn, world, mount, size, **kw):
    """A library weapon stood so that its mount frame (`mount`, in the weapon's own metres at size M) lies on `world`."""
    import hardpoint as H
    k = Matrix.Scale(H.SIZES[size]["k"], 4)
    build = M.Build(name, None, Matrix(world) @ k @ Matrix(mount).inverted() @ k.inverted())
    fn(build, size=size, **kw)
    return build.done()


def lasers():
    """DUAL LASER EMITTERS inset, where the design prompt and image 43 put them: under the chest, each hanging in
    the open from its own socket. The socket is an eight-sided armoured collar let into the belly (the core is
    carved under it); in it the kit `trunnion`, the visible circular bearing, at the belly's surface; the emitter
    hangs from the bearing by a kit pivot whose roll is its traverse (record laser_traverse, 35 degrees either
    way): two joints, so they traverse independently, and are posed toed differently to show it. The emitter is
    weapons_energy.raptor_laser_emitter, class S."""
    import weapons_energy as WE
    made = []
    yh, x = RF.LASER["yh"], RF.LASER["x"]
    y, z = W(yh), under(x, yh) - 0.04
    for (side, s), toe in zip((("R", 1), ("L", -1)), RF.LASER["toe"]):
        b = M.Build(f"Laser{side}.Socket", None, I4)
        f = M.frame_at((s * x, y, z + 0.16), (0, 0, -1), (0, 1, 0))
        b[P].lathe(f, [(0.31, 0.0), (0.41, 0.0), (0.44, 0.14), (0.38, 0.2), (0.31, 0.2)], 8)
        b["machine"].bolts(f @ T((0, 0, 0.2)), 0.345, 8, 0.022)
        made += b.done(bevel=0.02)
        ring = M.place("trunnion", f"Laser{side}.Bearing", mat="machine", r=0.28, height=0.14, pin_r=0.04)
        ring.matrix_world = T((s * x, y, z - 0.08))
        M.update()
        yoke = M.place("lug", f"Laser{side}.Yoke", mat=CORE, pin_r=0.04, height=0.14, width=0.18)
        M.attach(yoke, "pivot", ring, "pivot", 0.0)
        DG._record(yoke, "laser_traverse", (-35.0, 35.0))
        gun = mounted_at(f"Laser{side}", WE.raptor_laser_emitter, T((s * x, y, z - 0.2)) @ Matrix.Rotation(math.radians(-toe), 4, "Z"), WE.ABOVE(-0.05, 0.7), "S")
        DG.carry(gun, yoke)
        made += [ring, yoke] + gun
        JOINTS[f"laser{side}"] = DG.report(ring)
    return made


def battery():
    """DORSAL MISSILE BATTERY inset and both hero views: two low banks abreast on the deck over the hips
    (weapons_missile.raptor_missile_bank, class S: individually armoured cells), each on a dark plinth let onto the
    deck plate."""
    import weapons_missile as WM
    made = []
    for i, bank in enumerate(RF.BANKS):
        z = over(abs(bank["x"]), bank["yh"]) + 0.3
        h = bank["rows"] * 0.36
        frame = M.frame_at((bank["x"], W(bank["yh"]), z - 0.4), (0, 0, -1), (0, 1, 0))
        made += mounted_at(f"Bank{i}", WM.raptor_missile_bank, frame, WM.BELOW(-0.1, -0.5 * h - 0.4), "S", cols=bank["cols"], rows=bank["rows"], depth=1.9, elevation=7.0)
        b = M.Build(f"Bank{i}.plinth", None, I4)
        b[CORE].box(T((bank["x"] * 0.8, W(bank["yh"]) - 0.2, z - 0.32)), (0.5, 1.3, 0.5))
        made += b.done(bevel=0.02)
    return made


def spine():
    """REAR EQUIPMENT SPINE inset (cooling systems, jump-jets), the REAR view and image 43's rear: the raised
    equipment spine. On the boom's back, behind the battery, two cooling stacks in tandem, each a dark radiator
    box under a louvred lid with a fin pack on its rear face. On each flank of the boom an armoured equipment
    nacelle (the REAR view's blocks either side of the spine), louvred outboard, a jump-jet bell under its tail
    canted down and back; between them under the boom a manifold, and feed pipes over the nacelles. In the boom's
    tail the main jump jet, a ringed drum with its bell (image 43's rear drum)."""
    import hardpoint as H
    b = M.Build("Spine", None, OFF)                 # authored in the hull's coordinates
    d, m, k = b[CORE], b["machine"], b[P]
    for i, (y, w, ln, h) in enumerate(((-0.42, 0.62, 0.72, 0.5), (-1.3, 0.54, 0.66, 0.42))):
        z = RF.top(y) - 0.06
        d.box(T((0, y, z + 0.5 * h)), (w, ln, h))
        k.hull([(0.5 * w + 0.03, y + 0.5 * ln + 0.03, z + h), (0.5 * w + 0.03, y - 0.5 * ln - 0.03, z + h), (0.5 * w - 0.05, y + 0.5 * ln - 0.05, z + h + 0.07), (0.5 * w - 0.05, y - 0.5 * ln - 0.05, z + h + 0.07),
                (0.5 * w + 0.03, y + 0.5 * ln + 0.03, z + h - 0.1), (0.5 * w + 0.03, y - 0.5 * ln - 0.03, z + h - 0.1)], mirror=True)
        H.louvres(d, M.frame_at((0, y, z + h + 0.07), (0, 0, 1), (0, 1, 0)), w - 0.2, ln - 0.2, 5, depth=0.05)
        for side in (-1, 1):
            H.louvres(d, M.frame_at((side * 0.5 * w, y, z + 0.5 * h - 0.04), (side, 0, 0), (0, 0, 1)), ln - 0.16, h - 0.2, 4, depth=0.05)
        H.heat_fins(m, M.frame_at((0, y - 0.5 * ln - 0.1, z + 0.5 * h), (1, 0, 0), (0, 0, 1)), 0.16, h - 0.08, 7, 0.07)
    bell = [(0.0, 0.0), (0.2, 0.0), (0.2, 0.16), (0.15, 0.24), (0.25, 0.5), (0.33, 0.62), (0.29, 0.62), (0.21, 0.5), (0.1, 0.24), (0.0, 0.24)]
    for side in (-1, 1):
        x0, x1 = 0.5, 1.0
        y0, y1 = -1.75, 0.0
        zt = lambda y: RF.chine(y) + 0.1                                            # noqa: E731
        pts = []
        for y, w0, drop in ((y1, 0.0, 0.62), (-0.5, 0.06, 0.8), (-1.3, 0.04, 0.72), (y0, -0.06, 0.5)):
            pts += [(side * (x0 - 0.12), y, zt(y)), (side * (x1 + w0 - 0.1), y, zt(y)), (side * (x1 + w0), y, zt(y) - 0.14), (side * (x1 + w0), y, zt(y) - drop + 0.1), (side * (x1 + w0 - 0.14), y, zt(y) - drop), (side * (x0 - 0.12), y, zt(y) - drop)]
        k.hull(pts)
        H.louvres(d, M.frame_at((side * (x1 + 0.06), -0.52, zt(-0.5) - 0.4), (side, 0, 0), (0, 0, 1)), 0.62, 0.4, 5, depth=0.05)
        H.louvres(d, M.frame_at((side * (x1 + 0.04), -1.3, zt(-1.3) - 0.36), (side, 0, 0), (0, 0, 1)), 0.5, 0.34, 4, depth=0.05)
        m.bolts(M.frame_at((side * 0.78, -0.9, zt(-0.9) + 0.005), (0, 0, 1), (0, 1, 0)), 0.16, 8, 0.03)
        d.box(T((side * 0.78, -1.0, zt(-1.0) - 0.84)), (0.5, 0.56, 0.3))                      # the jet's trunnion block under the nacelle
        m.lathe(M.frame_at((side * 0.78, -1.05, zt(-1.0) - 0.92), (0, -0.5, -1.0), (1, 0, 0)), bell, 28)
        d.lathe(M.frame_at((side * 0.78, -1.05, zt(-1.0) - 0.9), (0, -0.5, -1.0), (1, 0, 0)), [(0.0, 0.1), (0.24, 0.1), (0.24, 0.2), (0.0, 0.2)], 28)
    d.box(T((0, -0.9, RF.bot(-0.9) - 0.16)), (1.0, 0.9, 0.3))
    ty, tz = RF.TAIL
    f = M.frame_at((0, ty + 0.3, tz - 0.22), (0, -1, -0.12), (1, 0, 0))
    d.lathe(f, [(0.0, 0.0), (0.36, 0.0), (0.36, 0.34), (0.3, 0.4), (0.0, 0.4)], 32)
    for j in range(3):
        m.lathe(f @ T((0, 0, 0.05 + 0.1 * j)), [(0.36, 0.0), (0.39, 0.0), (0.39, 0.04), (0.36, 0.04)], 32)
    m.lathe(f @ T((0, 0, 0.36)), [(r * 1.15, z * 0.9) for r, z in bell], 32)
    out = b.done(bevel=0.0)
    for side in (-1, 1):
        pts = [Vector((side * 0.72, W(y), RF.chine(y) + 0.19)) for y in (0.05, -0.8, -1.7)]
        out.append(M.hose(f"Spine.pipe{side}", pts[0], pts[1] - pts[0], pts[2], pts[1] - pts[2], 0.05, sag=0.0, via=(pts[1],), mat=CORE))
        a, c = Vector((side * 0.3, W(-0.42), RF.top(-0.42) + 0.1)), Vector((side * 0.74, W(-0.6), RF.chine(-0.6) + 0.12))
        out.append(M.hose(f"Spine.feed{side}", a, Vector((side, 0, 0)), c, Vector((0, 0, 1)), 0.04, sag=0.0, mat=CORE))
    return out


def detail():
    """Hero view: the number 27 on each Cheek plate and a bolt row inside the rims of the big plates, by surface.py
    on the cages as built, before they are frozen. Each feature is tried on its own: one that fails is reported,
    not drawn. Returns (made, failed)."""
    import surface as S
    S.materials()
    made, failed = 0, []
    for plate, what in [(f"Torso.{n}{t}", w) for t in ("L", "R") for n, w in (("CheekL", "27"), ("ShoulderU", "bolts"), ("Jaw", "bolts"))] + [("Torso.DeckA", "bolts"), ("Torso.Hood1", "bolts"), ("Torso.Hood2", "bolts")]:
        try:
            skin = S.Skin(plate)
            if what == "27":
                at = sum((v.co for v in skin.bm.verts), Vector()) / len(skin.bm.verts)
                S.numeral(skin, S._frame(*skin.nearest(at), (0, 0, 1)), "27", 0.36, "marking_fresh")
            else:
                S.bolt_row(skin, S.along(skin, ("rim", 0), spacing=0.3, offset=0.07, margin=0.1), r=0.018)
            skin.prune()
            skin.commit()
            made += 1
        except BaseException as error:
            failed.append(f"{plate} {what}: {type(error).__name__} {str(error)[:120]}")
    print(f"DETAIL: {made} features made, {len(failed)} failed" + "".join("\n  DETAIL FAILED " + f for f in failed), flush=True)
    return made, failed


# What raptor.py photographs for the components sheet: {crop of concepts.json "components": (target, span, azimuth, elevation)}
COMPONENTS = {"cockpit": ((0.6, W(4.4), 5.2), 3.4, -60.0, 14.0), "lasers": ((0.0, W(3.4), 3.7), 2.6, -20.0, -12.0), "battery": ((0.0, W(1.75), 6.7), 3.6, -40.0, 12.0),
              "spine": ((0.0, W(-1.0), 5.8), 4.2, -150.0, 8.0), "leg": ((-1.5, 0.3, 3.2), 4.2, 62.0, 2.0), "foot": ((-1.4, 0.4, 0.5), 3.4, 40.0, 10.0), "arm": ((1.4, W(3.2), 4.4), 2.4, -70.0, 4.0)}


def full(cores):
    """Everything past the hull's plates. Each finished part is frozen before the next is built. Returns the legs' body."""
    def done(objects):
        freeze(objects)
        return objects
    done(pelvis_block())
    body, _ = legs(cores)
    arms()
    done(lasers())
    done(battery())
    done(spine())
    return body
