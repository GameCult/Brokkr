"""STAG's cameras, solved from the joints marked on the sheet (concepts.json stag.skeleton) against the joints the
build stands on (stag_form.J), by brokkr_reference.core.solve. Plain Python and numpy.

  python stag_cameras.py              solves rear, side (square elevations), hero and rear3q (perspective), and
                                      the inset's camera from the left array's housings once stag.py has written
                                      their built centres (MECH_OUT/stag/stag_points.json); writes stag_cameras.json
  python stag_cameras.py lift         the housings' hero pixels lifted to the world through the hero camera, each
                                      on the plane at its designed depth: what stag_form.HOUSINGS is fitted to

The hero camera may turn the torso's group (shoulders, elbows, wrists) about the waist's vertical: `turned`.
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
MODELS = {"rear": "square", "side": "square", "hero": "rolled", "rear3q": "rolled"}   # auto takes a 130 mm lens from 25 m for the hero view, which its foreshortened feet deny
TORSO = ("shoulder_l", "shoulder_r", "elbow_l", "elbow_r", "wrist_l", "wrist_r")


def world():
    w = {k: list(map(float, v)) for k, v in SF.J.items()}
    return w


def solve_all(built=None, skeleton=None):
    """built: the housings' built centres (stag_points.json); skeleton: the built joints (stag_skeleton.json). The
    hero view is solved from its joints alone: with the ten housings it draws as well, the solve takes a 254 mm lens and
    26 px rms (tried), since the hero view draws the arrays far larger than the rear elevation does, and that lens
    denies the view's foreshortened feet. The inset's camera is solved from the left array's built points with the
    lens held at 50 mm: free, it takes 1000 mm at 23 px, the points being nearly in one plane (tried 30 to 250 mm:
    23 to 25 px, rolled)."""
    W = world()
    if skeleton:
        W.update({k: list(map(float, v)) for k, v in skeleton.items() if k in W})
    out = {}
    for tag, model in MODELS.items():
        v = VIEWS[tag]
        names = [k for k in v["joints"] if k in W]
        if tag == "hero" and built and os.environ.get("STAG_HERO_HOUSINGS"):
            W.update({k: built[k] for k in C["housings"]["hero"] if k in built})
            v = dict(v, joints={**v["joints"], **{k: p for k, p in C["housings"]["hero"].items() if k in built}})
            names += [k for k in C["housings"]["hero"] if k in built]
        turned = ()
        cam = core.solve({k: W[k] for k in names}, {k: v["joints"][k] for k in names}, v["box"], model=model, turned=turned, pivot=(0.0, 0.0))
        cam["unit"] = C["unit"]
        out[tag] = cam
        print(f"CAMERA {tag}: {len(names)} joints, model {cam.get('model')}, rms {cam['rms']:.1f} px, lens {cam.get('lens', 0):.0f} mm, twist {cam.get('twist', 0) or 0:.1f}; worst "
              + ", ".join(f"{k} {np.hypot(*r):.0f}" for k, r in sorted(cam["residuals"].items(), key=lambda q: -np.hypot(*q[1]))[:3]), flush=True)
    ins = C["housings"]["inset"]
    if built:
        names = [k for k in ins if k in built and not k.startswith("_") and k != "box"]
        if len(names) >= 6:
            cam = core.solve({k: built[k] for k in names}, {k: ins[k] for k in names}, ins["box"], model="rolled", lens=50.0)
            cam["unit"] = C["unit"]
            out["inset"] = cam
            print(f"CAMERA inset: {len(names)} points, rms {cam['rms']:.1f} px, lens {cam.get('lens', 0):.0f} mm; "
                  + ", ".join(f"{k} {np.hypot(*r):.0f}" for k, r in cam["residuals"].items()), flush=True)
    return out


def lift(cams):
    """Each marked housing's hero pixel on the plane y = its designed depth."""
    hero = cams["hero"]
    marks = C["housings"]["hero"]
    pts = SF.housing_points()
    out = {}
    for k, px in marks.items():
        y = pts[k][1]
        p = core.lift(hero, px, (0.0, y, 0.0), (0.0, 1.0, 0.0))
        out[k] = [round(float(c), 3) for c in p]
        rx, ry, rz = SF.ROOT
        s = 1 if k.startswith("r.") else -1
        local = (s * p[0] - rx, p[1] - ry, p[2] - SF.WAIST[2] - rz)
        print(f"LIFT {k}: world {out[k]}, in the array's frame {[round(float(c), 2) for c in local]}, designed {SF.HOUSINGS[k[2:]][0]}")
    return out


if __name__ == "__main__":
    out_dir = Path(os.environ.get("MECH_OUT", "")) / "stag"
    built = skeleton = None
    pts, sk = out_dir / "stag_points.json", out_dir / "stag_skeleton.json"
    if os.environ.get("MECH_OUT") and pts.exists():
        built = json.loads(pts.read_text(encoding="utf-8"))
    if os.environ.get("MECH_OUT") and sk.exists():
        skeleton = json.loads(sk.read_text(encoding="utf-8"))["built"]
    cams = solve_all(built, skeleton)
    if sys.argv[1:] == ["lift"]:
        lift(cams)
    else:
        (HERE / "stag_cameras.json").write_text(json.dumps(cams, indent=1), encoding="utf-8")
        print("wrote", HERE / "stag_cameras.json")
