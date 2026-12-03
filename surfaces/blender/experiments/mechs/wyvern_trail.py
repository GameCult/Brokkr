"""WYVERN's wing outline read off the hero view: the traced tip and trailing-edge lines (concepts.json, flow.lines)
lifted through the solved hero camera onto each wing's own front plane as the spread pose stands it
(wyvern_wingframes_spread.json, written by wyvern.py), and printed in wing coordinates (g metres out from the root
pin, z up the chord). Plain Python and numpy.

This is NOT a fit: the depth of every lifted point is the plane of the wing as wyvern_hero.py's pose solve stands
it, so an error in that pose is an error here. What it gives is the outline wings.trail() and wings.TIP_RAKE are
set from, by hand, the two sides averaged; whether that worked is brokkr_reference's along() on the built edges
(wyvern_sheets.py), not anything this file prints.

usage: python wyvern_trail.py <MECH_OUT>/wyvern"""
import json
import sys
from pathlib import Path

import numpy as np

import camsolve

HERE = Path(__file__).resolve().parent
PLANE_Y = 0.3          # the front sections' rims stand 0.27 to 0.3 m before the spars' plane


def main(out):
    spec = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["wyvern"]
    cam = json.loads((HERE / "wyvern_cameras.json").read_text(encoding="utf-8"))["hero"]
    frames = json.loads((Path(out) / "wyvern_wingframes_spread.json").read_text(encoding="utf-8"))
    lines = spec["flow"]["lines"]
    inner = None
    for side in ("L", "R"):
        f0, f1 = (np.array(m) for m in frames[side])
        n, p0 = f0[:3, 1], f0[:3, 3] + PLANE_Y * f0[:3, 1]
        for tag in ("wing_lead", "wing_tip", "wing_trail", "fold"):
            key = f"{tag}_{side.lower()}"
            if key not in lines:
                continue
            row = []
            for px in lines[key]:
                w = np.append(camsolve.lift(cam, px, p0, n), 1.0)
                a, b = np.linalg.inv(f0) @ w, np.linalg.inv(f1) @ w
                row.append(f"({a[0]:.2f}, {a[2]:.2f})" if a[0] <= 3.6 else f"(3.6+{b[0]:.2f}, {b[2]:.2f} outer)")
            print(key, " ".join(row))


if __name__ == "__main__":
    main(sys.argv[1])
