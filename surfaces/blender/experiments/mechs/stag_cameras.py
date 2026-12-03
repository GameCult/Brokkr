"""STAG's cameras and the arrays' two-view lift (images/37.webp). Plain Python and numpy; brokkr_reference.core
solves and projects.

Pass 2. The hero and rear three-quarter cameras are solved on more than the joints (concepts.json stag.marks): the
brow's lip corners, the soles, the batteries' cell faces and, once the arrays are built, the housings at the spar
tips. The rear and side elevations are solved square from the joints, as in pass 1 (about 1 px).

  python stag_cameras.py           solves every view, writes stag_cameras.json
  python stag_cameras.py arrays    the arrays' housings lifted by two views: each housing's hero ray against its
                                   rear-elevation ray, the point taken ON THE HERO RAY nearest the rear ray (the hero
                                   view is favoured; the miss between the rays is the views' disagreement, recorded).
                                   The rear elevation draws no ir housing (the lidar's hides it): the ir housing's
                                   depth is the lidar's, a plane of ours, said so in the record. Left and right are
                                   averaged in the array's frame. Writes stag_arrays.json, which stag_form reads.

World points: stag_form.J (the skeleton, from the rear and side elevations) and the built points stag.py writes
(MECH_OUT/stag/stag_points.json: brow.*, sole.*, battery.*, <side>.<kind>); before a build, stag_form's design
points stand in for the built ones.
"""
import importlib.util
import json
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import stag_form as SF  # noqa: E402

SURFACE = Path(os.environ.get("BROKKR_SURFACE", HERE.parents[1]))
spec = importlib.util.spec_from_file_location("reference_core", SURFACE / "brokkr_reference" / "core.py")
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)

C = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["stag"]
VIEWS = C["skeleton"]["views"]
MARKS = C["marks"]
MODELS = {"rear": "square", "side": "square", "hero": "rolled", "rear3q": "rolled"}
# The perspective views' lenses are held at what their joints alone solve to (pass 1: hero 55 mm, rear three-quarter
# 51 mm). Free, the extra marks drive the hero to 900 to 1600 mm: the hero draws the arrays about 1.5 times the
# elevations' size and the chest shorter, and a long lens is how a solve reconciles marks that disagree, not a lens
# the view's foreshortened feet allow.
LENS = {"hero": 55.0, "rear3q": 51.0}
OUT = Path(os.environ["MECH_OUT"]) / "stag" if os.environ.get("MECH_OUT") else None


def built_points():
    pts, sk = {}, {}
    if OUT and (OUT / "stag_points.json").exists():
        pts = json.loads((OUT / "stag_points.json").read_text(encoding="utf-8"))
    if OUT and (OUT / "stag_skeleton.json").exists():
        sk = json.loads((OUT / "stag_skeleton.json").read_text(encoding="utf-8"))["built"]
    return pts, sk


def world(pts=None, sk=None):
    W = {k: list(map(float, v)) for k, v in SF.J.items()}
    W.update(SF.design_points())
    if sk:
        W.update({k: list(map(float, v)) for k, v in sk.items() if k in W})
    if pts:
        W.update({k: list(map(float, v)) for k, v in pts.items()})
    return W


def marks(tag, housings=True):
    m = dict(VIEWS[tag]["joints"])
    m.update(MARKS.get(tag, {}))
    if tag == "hero" and housings:
        m.update(C["housings"]["hero"])
    return m


def solve(tag, W, housings=True):
    m = marks(tag, housings)
    names = [k for k in m if k in W]
    cam = core.solve({k: W[k] for k in names}, {k: m[k] for k in names}, VIEWS[tag]["box"], model=MODELS[tag], lens=LENS.get(tag))
    cam["unit"] = C["unit"]
    cam["marks"] = names
    worst = sorted(((k, float(np.hypot(*r))) for k, r in cam["residuals"].items()), key=lambda q: -q[1])[:4]
    print(f"CAMERA {tag}: {len(names)} marks, rms {cam['rms']:.1f} px, lens {cam.get('lens', 0):.0f} mm, left out {cam.get('left_out', 0):.1f}; worst "
          + ", ".join(f"{k} {r:.0f}" for k, r in worst), flush=True)
    return cam


def solve_all():
    pts, sk = built_points()
    W = world(pts, sk)
    have = any(k in W for k in C["housings"]["hero"])
    out = {tag: solve(tag, W, housings=have) for tag in MODELS}
    out["hero_body"] = solve("hero", W, housings=False)      # the body's marks alone, for the record
    out["hero_joints"] = core.solve({k: W[k] for k in VIEWS["hero"]["joints"]}, VIEWS["hero"]["joints"], VIEWS["hero"]["box"], model="rolled")
    print(f"CAMERA hero, joints alone, lens free: rms {out['hero_joints']['rms']:.1f} px, lens {out['hero_joints']['lens']:.0f} mm", flush=True)
    ins = C["housings"]["inset"]
    names = [k for k in ins if k in pts and not k.startswith("_") and k != "box"]
    if len(names) >= 6:
        cam = core.solve({k: pts[k] for k in names}, {k: ins[k] for k in names}, ins["box"], model="rolled", lens=50.0)
        cam["unit"] = C["unit"]
        out["inset"] = cam
        print(f"CAMERA inset: {len(names)} points, rms {cam['rms']:.1f} px", flush=True)
    return out


def _nearest_on(a0, ad, b0, bd):
    """The point on line a (a0 + t ad) nearest line b, and the distance between the lines there."""
    ad, bd = ad / np.linalg.norm(ad), bd / np.linalg.norm(bd)
    w = a0 - b0
    b, d, e = ad @ bd, ad @ w, bd @ w
    den = 1 - b * b
    t = (b * e - d) / den
    s = (e - b * d) / den
    p, q = a0 + t * ad, b0 + s * bd
    return p, float(np.linalg.norm(p - q))


def arrays():
    W = world()
    hero = solve("hero", W, housings=False)
    rear = solve("rear", W, housings=False)
    hm, rm = C["housings"]["hero"], MARKS["rear_housings"]
    rx, ry, rz = SF.ROOT
    lifted, misses = {}, {}
    for key, px in hm.items():
        side, kind = key.split(".")
        s = 1 if side == "r" else -1
        o, d = (np.asarray(v, float) for v in core.ray(hero, px))
        if key in rm:
            ro, rd = (np.asarray(v, float) for v in core.ray(rear, rm[key]))
            p, miss = _nearest_on(o, d, ro, rd)
            misses[key] = round(miss, 3)
        else:
            y = lifted[f"{side}.lidar"][1] if f"{side}.lidar" in lifted else W.get(f"{side}.lidar", [0, ry, 0])[1]
            p = np.asarray(core.lift(hero, px, (0.0, y, 0.0), (0.0, 1.0, 0.0)), float)
            misses[key] = None
        lifted[key] = p
    # the rear's own reading of the same housings, for the disagreement: x and z from the rear ray at the hero's depth
    local = {}
    for key, p in lifted.items():
        side, kind = key.split(".")
        s = 1 if side == "r" else -1
        local.setdefault(kind, []).append((s * p[0] - rx, p[1] - ry, p[2] - SF.WAIST[2] - rz))
    design = {k: [round(float(c), 3) for c in np.mean(v, axis=0)] for k, v in local.items()}
    spread = {k: round(float(np.linalg.norm(np.subtract(*v))), 3) if len(v) == 2 else None for k, v in local.items()}
    rec = {"_doc": "Housing centres in the array's frame (origin the pylon's root, x outboard, y forward, z up), lifted from the hero view's marks: each "
                   "the point on its hero ray nearest its rear-elevation ray, left and right averaged. miss: metres between the two rays (the views' "
                   "disagreement); lr: metres between the left's and the right's lifted points (the hero draws the two arrays unlike). The ir housing has no "
                   "rear mark: its depth is the lidar's, our plane, not a fit.",
           "hero": {"rms": hero["rms"], "lens": hero.get("lens"), "marks": hero["marks"]},
           "housings": design, "miss": misses, "lr": spread,
           "world": {k: [round(float(c), 3) for c in v] for k, v in lifted.items()}}
    (HERE / "stag_arrays.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    for k in design:
        print(f"ARRAY {k:8s} {design[k]}  lr {spread[k]}  miss r {misses.get('r.' + k)} l {misses.get('l.' + k)}")
    return rec


if __name__ == "__main__":
    if sys.argv[1:] == ["arrays"]:
        arrays()
    else:
        cams = solve_all()
        (HERE / "stag_cameras.json").write_text(json.dumps(cams, indent=1), encoding="utf-8")
        print("wrote", HERE / "stag_cameras.json")
