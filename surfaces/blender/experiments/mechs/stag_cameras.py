"""STAG's cameras but the hero's (images/37.webp). Plain Python and numpy; brokkr_reference.core solves and projects.

The rear and side elevations are solved square from the joints (about 1 px). The rear three-quarter is solved on
the joints and the batteries' cell faces (pass 3: re-marked on the faces, follow-up stag-rear3q-batteries). The hero
camera is stag_hero.py's, solved together with the body's pose; this script leaves it as it stands. The inset is
solved from the built housings once a build has written them.

  python stag_cameras.py           solves rear, side, rear3q and inset, writes them into stag_cameras.json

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
MODELS = {"rear": "square", "side": "square", "rear3q": "rolled"}
# The rear three-quarter's lens is held at what its joints alone solve to (pass 1: 51 mm).
LENS = {"rear3q": 51.0}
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


def marks(tag):
    m = dict(VIEWS[tag]["joints"])
    m.update(MARKS.get(tag, {}))
    return m


def solve(tag, W):
    m = marks(tag)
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
    out = {tag: solve(tag, W) for tag in MODELS}
    ins = C["housings"]["inset"]
    names = [k for k in ins if k in pts and not k.startswith("_") and k != "box"]
    if len(names) >= 6:
        cam = core.solve({k: pts[k] for k in names}, {k: ins[k] for k in names}, ins["box"], model="rolled", lens=50.0)
        cam["unit"] = C["unit"]
        out["inset"] = cam
        print(f"CAMERA inset: {len(names)} points, rms {cam['rms']:.1f} px", flush=True)
    return out


if __name__ == "__main__":
    path = HERE / "stag_cameras.json"
    cams = json.loads(path.read_text(encoding="utf-8"))
    cams.pop("hero_body", None)
    cams.pop("hero_joints", None)
    cams.update(solve_all())
    path.write_text(json.dumps(cams, indent=1), encoding="utf-8")
    print("wrote", path, "(the hero is stag_hero.py's)")
