"""RAPTOR's cameras, solved (brokkr_reference.core.solve). Plain Python and numpy; no Blender. Writes
raptor_cameras.json: {"side_solved", "hero", "v43", "poses": {"hero", "v43"}}.

  side    sheet 38's SIDE view, model `square`: the skeleton as the sheet arranges it (the hips on the sheet's
          column, both legs at the fitted side pose, the nose and the tail), in the hull's coordinates, against its
          marks. The world points are laid out with the sheet's own scale, so this checks that the view is square-on
          at that scale and says how far links of fixed length stand off the marks; it adds no depth. Stored in the
          world (the hull SHIFT back).
  hero    sheet 38's hero view and image 43 (concepts.json raptor.second.joints: the follow-up
  v43     mech-second-concept-camera-unsolved), by alternation: the camera from every mark (rigid: nose, brow, hip,
          shoulder, the lasers' lenses, the tail or the cooling stack; and the legs' joints at the pose so far),
          then the legs' marks lifted through that camera onto the legs' planes (x = -+HIP_X), the ankles held at
          their height, and digitigrade.fit laying the links on them: the view's own pose. rigid_rms and legs_rms
          split the miss.

usage: BROKKR_SURFACE=<main worktree>\\surfaces\\blender python raptor_solve.py"""
import json
import os
import sys
from pathlib import Path

import numpy as np

import importlib.util
_spec = importlib.util.spec_from_file_location("brokkr_reference_core", Path(os.environ["BROKKR_SURFACE"]) / "brokkr_reference" / "core.py")      # core.py is numpy only; the package's __init__ imports bpy
REF = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(REF)

import digitigrade as DG
import raptor_form as RF

HERE = Path(__file__).resolve().parent
RIGID = ("nose", "tail", "stack", "hip_r")
KEEP = ("C", "R", "f", "c", "box", "lens", "lens_band", "lens_determined", "rms", "median", "worst", "left_out", "model", "azimuth", "elevation", "distance", "roll", "twist", "residuals")


def clean(cam):
    out = {k: cam[k] for k in KEEP if k in cam}
    out["unit"] = 1024
    return json.loads(json.dumps(out, default=lambda v: v.tolist() if hasattr(v, "tolist") else float(v)))


def side():
    back = RF.SHIFT - RF.BACK                                      # the sheet's hips' hull station
    world = {"nose": (0.0, RF.NOSE[0], RF.NOSE[1]), "tail": (0.0, RF.TAIL[0], RF.TAIL[1])}
    px = {"nose": RF.BOOK["side"]["curve"][0], "tail": RF.BOOK["side"]["curve"][-1]}
    for s, sx in (("L", -1.0), ("R", 1.0)):
        for name, (y, z) in zip(DG.CHAIN, DG.chain(RF.HIP, RF.LINKS, RF.POSES["side"][s])):
            world[f"{name}_{s}"] = (sx * RF.HIP_X, float(y) + back, float(z))
            px[f"{name}_{s}"] = RF.SK["side"]["hip"] if name == "hip" else RF.SK["side"][s][name]
    cam = REF.solve(world, px, RF.BOOK["side"]["box"], model="square")
    cam = clean(cam)
    cam["C"] = [cam["C"][0], cam["C"][1] - RF.SHIFT, cam["C"][2]]  # hull coordinates to the world
    return cam


def hero(view, start, lens=None, rounds=8):
    """Alternate: the camera from every mark (rigid marks and the legs' joints at the pose so far), then the pose
    from the legs' marks lifted through that camera onto the legs' planes (the ankles held at their height over
    the ground, which is what ties the camera to the ground). `start` is the pose to begin from."""
    marks, box = view["joints"], view["box"]
    rigid = RF.joints("hero")
    rigid["stack"] = (0.0, -0.42 - RF.SHIFT, RF.top(-0.42) + 0.44)
    names = [k for k in RIGID if k in marks]
    legs = [f"{j}_{s}" for s in "lr" for j in DG.CHAIN[1:]]
    pose = {k: list(v) for k, v in start.items()}
    for _ in range(rounds):
        world = {k: rigid[k] for k in names}
        world.update({k: v for k, v in DG.world(RF.HIP_X, RF.HIP, RF.LINKS, pose).items() if k in legs})
        cam = REF.solve(world, {k: marks[k] for k in world}, box, model="upright", lens=lens)
        for s, sx in (("l", -1.0), ("r", 1.0)):
            lifted = {}
            for j in DG.CHAIN[1:]:
                p = REF.lift(cam, marks[f"{j}_{s}"], (sx * RF.HIP_X, 0.0, 0.0), (1.0, 0.0, 0.0))
                lifted[j] = (float(p[1]), float(p[2]))
            lifted["ankle"] = (lifted["ankle"][0], RF.ANKLE_Z)
            pose[s.upper()] = [float(a) for a in DG.fit(RF.HIP, lifted, RF.LINKS, weights=(1.0, 1.0, 6.0))[0]]
    out = clean(cam)
    out["names"] = list(world)
    res = cam["residuals"]
    out["rigid_rms"] = float(np.sqrt(np.mean([np.dot(res[k], res[k]) for k in names])))
    out["legs_rms"] = float(np.sqrt(np.mean([np.dot(res[k], res[k]) for k in legs])))
    return out, pose


if __name__ == "__main__":
    book = {"poses": {}}
    book["side_solved"] = s = side()
    print(f"SIDE square: rms {s['rms']:.2f} px, worst {s['worst']}, f {s['f']:.0f}, azimuth {s['azimuth']:.1f}, distance {s['distance']:.0f}; px a metre {s['f'] / s['distance']:.2f} (set: {RF.K:.2f})")
    for key, view in (("hero", RF.SK["views"]["hero"]), ("v43", RF.BOOK["second"])):
        cam, pose = hero(view, RF.POSES["hero"], lens=float(os.environ["RAPTOR_LENS"]) if os.environ.get("RAPTOR_LENS") else None)
        book[key], book["poses"][key] = cam, pose
        print(f"{key}: {cam['model']} on {len(cam['names'])} marks, rms {cam['rms']:.1f} px (rigid {cam['rigid_rms']:.1f}), worst {cam['worst']}, lens {cam['lens']:.0f} mm band {cam.get('lens_band')} determined {cam.get('lens_determined')}, azimuth {cam['azimuth']:.1f}, "
              f"elevation {cam['elevation']:.1f}, distance {cam['distance']:.1f}, C {[round(v, 1) for v in cam['C']]}; legs rms {cam['legs_rms']:.1f} px; pose {({k: [round(a) for a in v] for k, v in pose.items()})}")
    (HERE / "raptor_cameras.json").write_text(json.dumps(book, indent=1), encoding="utf-8")
