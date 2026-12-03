"""KESTREL's side profile, traced from the sheet's SIDE view (images/29.webp), not by hand. Plain Python, numpy and
Pillow; no Blender. Writes concepts.json["kestrel"]["side"].

The side view stands on a flat dark ground, so the figure is every pixel that differs from its row's ground colour.
That mask is closed, its holes filled, the figure's component kept and its boundary walked (Moore tracing): the
figure's outline to the pixel. From the outline:

  curve   the character line: from the beak's low tip up the forehead, over the back along the cooling pods, to the
          tail. One continuous curve. The fin's leading tip, which stands 3 px proud of it, is bridged and kept as
          the landmark "fin_tip".
  rear    from the tail down the rear block's face to its low rear corner (the notch under the pods' tails bridged)
  belly   the underside back to the beak's tip. The arm and the abdomen hide it in the view: marked by hand, to
          about 3 px, where the hull's lower edge shows between them.

Each chain is smoothed along its length (a Gaussian of SIGMA px: the mask's stair steps are 1 px) and thinned.
`ground`, `top` and `k` (pixels a metre, the sheet's 9.8 m) are the outline's own; `hip_u` is the hip disc's column.

  python kestrel_trace.py [overlay.png]     writes the trace; with a path, draws it on the view at 6x"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
BOX = (862, 8, 1024, 335)
SIGMA = 2.5
HEIGHT = 9.8
HIP_U = 947.0
BELLY = [(992, 102), (985, 101), (975, 97), (968, 92), (955, 88), (935, 88), (920, 94), (907, 104), (900, 110), (893, 117), (886, 122)]


def outline(image):
    c = np.asarray(image.convert("RGB")).astype(float)[BOX[1]:BOX[3], BOX[0]:BOX[2]]
    ground = np.median(np.concatenate([c[:, :8], c[:, -5:]], 1), axis=1)[:, None, :]
    m = np.abs(c - ground).sum(2) > 24
    m[:, :5] = False
    H, W = m.shape

    def grown(x):
        y = x.copy()
        y[1:] |= x[:-1]
        y[:-1] |= x[1:]
        y[:, 1:] |= x[:, :-1]
        y[:, :-1] |= x[:, 1:]
        return y

    def flood(seed, free):
        out, stack = np.zeros_like(free), [seed]
        while stack:
            y, x = stack.pop()
            if 0 <= y < H and 0 <= x < W and free[y, x] and not out[y, x]:
                out[y, x] = True
                stack += [(y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)]
        return out
    closed = ~grown(~grown(m))
    solid = ~flood((0, 0), ~closed)
    fig = flood((70 - BOX[1], 932 - BOX[0]), solid)          # the component the shoulder disc is in
    ys, xs = np.nonzero(fig)
    i = np.lexsort((xs, ys))[0]
    start = cur = (int(ys[i]), int(xs[i]))
    ring = [(0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1)]
    out, d = [start], 6
    for _ in range(40000):
        for k in range(8):
            q = (cur[0] + ring[(d + k) % 8][0], cur[1] + ring[(d + k) % 8][1])
            if 0 <= q[0] < H and 0 <= q[1] < W and fig[q]:
                cur, d = q, (d + k + 5) % 8
                break
        if cur == start:
            break
        out.append(cur)
    return np.array(out, float)[:, ::-1] + [BOX[0] + 0.5, BOX[1] + 0.5]       # (u, v), pixel centres, clockwise from the top


def smooth(points, sigma=SIGMA, step=0.5, keep=3.0):
    p = np.asarray(points, float)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    t = np.arange(0, d[-1], step)
    q = np.stack([np.interp(t, d, p[:, k]) for k in range(2)], 1)
    n = int(4 * sigma / step)
    w = np.exp(-0.5 * (np.arange(-n, n + 1) * step / sigma) ** 2)
    pad = np.vstack([2 * q[0] - q[n:0:-1], q, 2 * q[-1] - q[-2:-n - 2:-1]])     # reflected through the ends, which stay
    s = np.stack([np.convolve(pad[:, k], w / w.sum(), "valid") for k in range(2)], 1)
    return s[::int(keep / step)].tolist() + [s[-1].tolist()]


def nearest(c, pixel):
    return int(np.linalg.norm(c - np.asarray(pixel, float), axis=1).argmin())


def trace(image):
    c = outline(image)
    tip, tail, corner = nearest(c, (886, 122)), nearest(c, (990, 27)), nearest(c, (992, 102))
    curve = np.vstack([c[tip:], c[:tail + 1]])
    fin = (curve[:, 0] < 892.5) & (curve[:, 1] > 59) & (curve[:, 1] < 70)
    fin_tip = curve[fin][curve[fin][:, 0].argmin()]
    rear = c[tail:corner + 1]
    rear = rear[~((rear[:, 0] < 993) & (rear[:, 1] > 30) & (rear[:, 1] < 47.4))]
    figure = c[:, 1]
    return {"box": list(BOX), "unit": 1024, "ground": float(figure.max()) - 3.0, "top": float(figure.min()), "hip_u": HIP_U, "height_m": HEIGHT,
            "curve": smooth(curve[~fin]), "rear": smooth(rear, 1.5), "belly": [list(map(float, p)) for p in BELLY], "fin_tip": fin_tip.tolist(),
            "note": "kestrel_trace.py: the SIDE view's outline by mask; ground is the soles (the outline's low edge is their shadow, 3 px lower)"}


if __name__ == "__main__":
    import os
    sheet = Image.open(Path(os.environ["MECH_CONCEPTS"]) / "29.webp")
    side = trace(sheet)
    side["k"] = (side["ground"] - side["top"]) / HEIGHT
    path = HERE / "concepts.json"
    book = json.loads(path.read_text(encoding="utf-8"))
    book["kestrel"]["side"] = side
    path.write_text(json.dumps(book, indent=1), encoding="utf-8")
    print("SIDE", {k: (v if not isinstance(v, list) or len(v) < 5 else len(v)) for k, v in side.items() if k != "note"})
    if len(sys.argv) > 1:
        S = 6
        big = sheet.convert("RGB").crop(BOX).resize(((BOX[2] - BOX[0]) * S, (BOX[3] - BOX[1]) * S), Image.LANCZOS)
        dr = ImageDraw.Draw(big)
        for tag, colour in (("curve", (255, 60, 60)), ("rear", (60, 255, 255)), ("belly", (255, 220, 0))):
            dr.line([((u - BOX[0]) * S, (v - BOX[1]) * S) for u, v in side[tag]], fill=colour, width=3)
        big.crop((0, 0, big.width, 125 * S)).save(sys.argv[1])
