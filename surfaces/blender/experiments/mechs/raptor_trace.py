"""RAPTOR's side profile, traced from the sheet's SIDE view (images/38.webp). Plain Python, numpy and Pillow; no
Blender. Writes concepts.json["raptor"]["side"].

The side view stands on a flat dark ground, so the figure is every pixel that differs from its row's ground colour
(kestrel_trace.py's mask). The sheet is a 1024 px WebP: its 8 px blocks leave square islands in the mask's shadows,
so the outline is not walked; the body's own upper edge is read off the mask as two envelopes:

  curve   the character line: from the nose's low tip up the canopy, over the back and along the equipment spine
          to the tail's tip. One continuous line. Behind the missile banks it is the mask's top edge per column.
          Up the canopy the mask fails (dark glass on a dark ground: it reads the WebP's blocks, up to 10 px
          proud of the hull), and the dorsal missile banks stand on the line between BANKS: both stretches are
          marked by hand (CANOPY, DECK) on the view at 6x, to about 1 px.
  belly   the underside from the tail's tip forward to the nose's tip. The legs and arms hide it from the hips
          forward: marked by hand, to about 2 px, where the hull's lower edge shows between them.

Each chain is smoothed along its length (a Gaussian of SIGMA px) and thinned. `ground`, `top` and `k` (pixels a
metre at the sheet's 6.8 m) are the mask's own; `hip_u` is the hip disc's column.

  python raptor_trace.py [overlay.png]     writes the trace; with a path, draws it on the view at 6x"""
import json
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
BOX = (176, 650, 432, 856)
SIGMA = 2.0
HEIGHT = 6.8
HIP_U = 348.5
NOSE = (184.0, 733.5)                 # the nose's low tip
TAIL = (419.5, 676.0)                 # the spine's tip (the whisker beyond it is an antenna)
BANKS = (243, 323)                    # the columns the missile banks stand over
DECK = [(252, 674.6), (264, 672.6), (278, 671.4), (294, 670.8), (310, 670.6), (323, 670.8)]
CANOPY = [(183.5, 733.3), (186.0, 725.8), (190.2, 720.0), (196.0, 712.0), (202.7, 705.0), (209.3, 698.7), (217.7, 692.0), (226.0, 687.0), (232.7, 683.3), (239.3, 679.7), (246.0, 676.3)]
TOP, GROUND = 655.0, 849.5            # the banks' top and the soles (the mask's low edge is their shadow)
BELLY = [(419.5, 678.5), (410, 683), (396, 686), (378, 688.5), (362, 690), (352, 694), (346, 702), (338, 711), (322, 717), (300, 721), (276, 726), (256, 733), (240, 741),
         (226, 748), (212, 750.5), (198, 749), (189, 743), (184.0, 735.5)]


def mask(image):
    c = np.asarray(image.convert("RGB")).astype(float)[BOX[1]:BOX[3], BOX[0]:BOX[2]]
    ground = np.median(np.concatenate([c[:, :4], c[:, -4:]], 1), axis=1)[:, None, :]
    return np.abs(c - ground).sum(2) > 24


def smooth(points, sigma=SIGMA, step=0.5, keep=2.0):
    p = np.asarray(points, float)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    t = np.arange(0, d[-1], step)
    q = np.stack([np.interp(t, d, p[:, k]) for k in range(2)], 1)
    n = int(4 * sigma / step)
    w = np.exp(-0.5 * (np.arange(-n, n + 1) * step / sigma) ** 2)
    pad = np.vstack([2 * q[0] - q[n:0:-1], q, 2 * q[-1] - q[-2:-n - 2:-1]])
    s = np.stack([np.convolve(pad[:, k], w / w.sum(), "valid") for k in range(2)], 1)
    return s[::int(keep / step)].tolist() + [s[-1].tolist()]


def trace(image):
    m = mask(image)
    pts = list(CANOPY) + list(DECK)
    for u in range(BANKS[1] + 1, int(TAIL[0])):                      # behind the banks: the mask's top edge per column
        col = np.nonzero(m[:, u - BOX[0]])[0]
        if len(col):
            pts.append((u + 0.5, float(BOX[1] + col[0])))
    pts.append(TAIL)
    return {"box": list(BOX), "unit": 1024, "ground": GROUND, "top": TOP, "hip_u": HIP_U, "height_m": HEIGHT,
            "curve": smooth(pts), "belly": [list(map(float, p)) for p in BELLY], "banks": list(BANKS),
            "note": "raptor_trace.py: the SIDE view's upper edge by mask behind the banks; the canopy, the deck under the banks and the belly by hand"}


if __name__ == "__main__":
    sheet = Image.open(Path(os.environ["MECH_CONCEPTS"]) / "38.webp")
    side = trace(sheet)
    side["k"] = (side["ground"] - side["top"]) / HEIGHT
    path = HERE / "concepts.json"
    book = json.loads(path.read_text(encoding="utf-8"))
    book.setdefault("raptor", {"sheet": "38.webp", "unit": 1024})["side"] = side
    path.write_text(json.dumps(book, indent=1), encoding="utf-8")
    print("SIDE", {k: (v if not isinstance(v, list) or len(v) < 5 else len(v)) for k, v in side.items() if k != "note"})
    if len(sys.argv) > 1:
        S = 6
        big = sheet.convert("RGB").crop(BOX).resize(((BOX[2] - BOX[0]) * S, (BOX[3] - BOX[1]) * S), Image.LANCZOS)
        dr = ImageDraw.Draw(big)
        for tag, colour in (("curve", (255, 60, 60)), ("belly", (255, 220, 0))):
            dr.line([((u - BOX[0]) * S, (v - BOX[1]) * S) for u, v in side[tag]], fill=colour, width=2)
        big.crop((0, 0, big.width, 115 * S)).save(sys.argv[1])
