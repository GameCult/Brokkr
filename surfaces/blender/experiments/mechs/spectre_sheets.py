"""Comparison sheets for SPECTRE against concept sheet 31. Plain Python (Pillow, numpy); no Blender.
usage: python spectre_sheets.py      (MECH_OUT, MECH_CONCEPTS as compare.py)
Reads MECH_OUT/spectre/ (spectre.py's renders); writes under MECH_OUT/compare/:
  spectre_camera.png      each view of the sheet with its marks (yellow) and the layout's points through the solved
                          camera (cyan); the marks the hero camera was not solved from in red
  spectre_flowlines.png   the hero view with its traced lines (red) | our render with the same lines (red), the built
                          creases projected through the camera (yellow) and every built edge the camera sees (cyan)
  spectre_vs_concept.png  hero, rear and side: concept | ours at the solved camera | our silhouette's outline on the concept
  spectre_character.png   the brow: concept crop | ours in the same pixels, traced (red) and built (yellow) lines on both
  spectre_components.png  per component: the sheet's inset | the hero's crop | ours alone at the hero camera
Scores go to MECH_OUT/spectre/spectre_scores.json: per traced line, the mean distance in pixels from the line to the
built crease that answers it."""
import json, os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

import spectre_skel as SS

out_root = Path(os.environ["MECH_OUT"])
src, dst = out_root / "spectre", out_root / "compare"
dst.mkdir(parents=True, exist_ok=True)
sheet = Image.open(Path(os.environ["MECH_CONCEPTS"]) / "31.webp").convert("RGB")
cams = json.loads((src / "spectre_cameras.json").read_text(encoding="utf-8"))
build = json.loads((src / "spectre_build.json").read_text(encoding="utf-8"))
edges = json.loads((src / "spectre_edges.json").read_text(encoding="utf-8"))
core = SS._core()
try:
    font = ImageFont.truetype("arial.ttf", 22)
except OSError:
    font = ImageFont.load_default()
RED, CYAN, YELLOW = (255, 50, 40), (0, 230, 255), (255, 230, 0)
BG = (150, 155, 160)


def fit(img, h):
    return img.resize((max(1, round(img.width * h / img.height)), h), Image.LANCZOS)


def label(img, text):
    o = Image.new("RGB", (img.width, img.height + 34), (24, 24, 24))
    o.paste(img, (0, 34))
    ImageDraw.Draw(o).text((8, 5), text, fill=(235, 235, 235), font=font)
    return o


def row(images, gap=8):
    o = Image.new("RGB", (sum(i.width for i in images) + gap * (len(images) - 1), max(i.height for i in images)), (24, 24, 24))
    x = 0
    for i in images:
        o.paste(i, (x, 0))
        x += i.width + gap
    return o


def stack(rows, gap=8):
    o = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows) + gap * (len(rows) - 1)), (24, 24, 24))
    y = 0
    for r in rows:
        o.paste(r, (0, y))
        y += r.height + gap
    return o


def ours(name):
    img = Image.open(src / name).convert("RGBA")
    bg = Image.new("RGBA", img.size, BG + (255,))
    bg.alpha_composite(img)
    return bg.convert("RGB")


def draw(img, box, lines=(), color=RED, width=3, segs=(), marks=(), mark_color=YELLOW):
    img = img.copy()
    k = img.width / (box[2] - box[0])
    d = ImageDraw.Draw(img)
    P = lambda q: ((q[0] - box[0]) * k, (q[1] - box[1]) * k)  # noqa: E731
    for u0, v0, u1, v1 in segs:
        d.line([P((u0, v0)), P((u1, v1))], fill=CYAN, width=1)
    for pts in lines:
        d.line([P(q) for q in pts], fill=color, width=width)
    for q in marks:
        x, y = P(q)
        d.ellipse([x - 5, y - 5, x + 5, y + 5], outline=mark_color, width=2)
    return img


def crop(box, h):
    return fit(sheet.crop(tuple(box)), h)


# --- camera ---------------------------------------------------------------------------------------------------------------
world = SS.points()
panels = []
for tag, cam in cams.items():
    box = cam["box"]
    img = crop(box, 760)
    marks = SS.MARKS[tag]
    held = [k for k in marks if k in cam["residuals"]]
    img = draw(img, box, marks=[marks[k] for k in held])
    img = draw(img, box, marks=[marks[k] for k in marks if k not in held], mark_color=RED)
    img = draw(img, box, marks=[list(p) for p in core.project(cam, [world[k] for k in marks])], mark_color=CYAN)
    text = f"{tag}: {len(held)} marks, rms {cam['rms']:.1f} px ({100 * cam['rms'] / cam['height_px']:.1f}% of the figure), lens {cam['lens']:.0f} mm" + (" (held)" if tag != "hero" or cam.get("free_lens") else "")
    panels.append(label(img, text))
note = f"yellow: marked on the sheet; cyan: the layout through the solved camera; red: marks the camera was not solved from. Hero lens held at {cams['hero']['lens']:.0f} mm (free: {cams['hero']['free_lens']['lens']:.0f}, band {cams['hero']['free_lens']['band'][0]:.0f} to {cams['hero']['free_lens']['band'][1]:.0f})"
label(row(panels), note).save(dst / "spectre_camera.png")

# --- flow lines -----------------------------------------------------------------------------------------------------------
HERO = cams["hero"]["box"]
built = build["built_lines"]


def gap(line, target, n=40):
    """Mean distance in pixels from points along a traced line to a built polyline."""
    a = np.asarray(line, float)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(a, axis=0), axis=1))])
    pts = np.stack([np.interp(np.linspace(0, d[-1], n), d, a[:, k]) for k in range(2)], 1)
    t = np.asarray(target, float)
    best = np.full(n, 1e9)
    for p, q in zip(t[:-1], t[1:]):
        v = q - p
        s = np.clip(((pts - p) @ v) / max(v @ v, 1e-9), 0, 1)
        best = np.minimum(best, np.linalg.norm(pts - (p + s[:, None] * v), axis=1))
    return float(best.mean())


ANSWERS = {"brow": "brow", "ridge": "ridge", "cheek": "cheek", "jaw": "cheek", "gun_r": "gun_r", "gun_l": "gun_l"}
scores = {k: round(gap(SS.FLOW[k], built[v]), 1) for k, v in ANSWERS.items()}
(src / "spectre_scores.json").write_text(json.dumps({"flow_px": scores, "figure_px": cams["hero"]["height_px"], "cameras": {t: c["rms"] for t, c in cams.items()}}, indent=1), encoding="utf-8")
print("FLOW", scores)
hero_ours = ours("full_hero.png")
segs = [e["seg"] for e in edges]
a = draw(crop(HERO, 900), HERO, lines=SS.FLOW.values())
b = draw(fit(hero_ours, 900), HERO, segs=segs)
b = draw(b, HERO, lines=built.values(), color=YELLOW, width=2)
b = draw(b, HERO, lines=SS.FLOW.values(), width=2)
label(row([label(a, "concept: the long lines, traced (red); brow is the character line"), label(b, "ours: traced (red), built creases through the camera (yellow), built edges (cyan)")]),
      "flow, mean px from traced line to the built crease: " + ", ".join(f"{k} {v}" for k, v in scores.items())).save(dst / "spectre_flowlines.png")

# --- vs concept -------------------------------------------------------------------------------------------------------------
rows = []
for tag, h in (("hero", 900), ("rear", 700), ("side", 700)):
    box = cams[tag]["box"]
    c = crop(box, h)
    o = fit(ours(f"full_{tag}.png"), h)
    sil = fit(Image.open(src / f"full_sil_{tag}.png").convert("L"), h).point(lambda v: 255 if v > 127 else 0)
    rim = Image.eval(sil.filter(ImageFilter.FIND_EDGES), lambda v: 255 if v > 40 else 0).filter(ImageFilter.MaxFilter(3))
    over = c.copy()
    over.paste(Image.new("RGB", c.size, CYAN), (0, 0), rim.resize(c.size))
    rows.append(row([label(c, f"concept, {tag}"), label(o.resize(c.size), "ours, the solved camera (the hero's pose in every view)"), label(over, "our silhouette's outline on the concept")]))
stack(rows).save(dst / "spectre_vs_concept.png")

# --- character --------------------------------------------------------------------------------------------------------------
C = SS.CHARACTER
lines = [SS.FLOW[k] for k in ("brow", "ridge", "cheek", "jaw")]
mine = [built[k] for k in ("brow", "ridge", "cheek")]
a = draw(crop(C, 700), C, lines=lines, width=2)
o = fit(ours("spectre_character.png"), 700)
b = draw(draw(o, C, lines=mine, color=YELLOW, width=2), C, lines=lines, width=2)
label(row([label(crop(C, 700), "concept: the brow"), label(a, "traced"), label(b, "ours: traced (red), built creases (yellow)"), label(o, "ours")]),
      "the character line: the spine wall's lower edge, from the tail down the beak to its tip over the visor slot").save(dst / "spectre_character.png")

# --- components -------------------------------------------------------------------------------------------------------------
cells = []
for tag, spec in SS.COMPONENTS.items():
    parts = ([label(crop(spec["inset"], 380), "inset")] if spec["inset"] else []) + [label(crop(spec["box"], 380), "hero"), label(fit(ours(f"spectre_part_{tag}.png"), 380), "ours, alone")]
    cells.append(label(row(parts), spec["label"]))
stack([row(cells[:2]), row(cells[2:4]), row(cells[4:])]).save(dst / "spectre_components.png")
print("sheets written to", dst)
