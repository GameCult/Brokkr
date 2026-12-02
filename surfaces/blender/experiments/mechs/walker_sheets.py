"""Comparison sheets for the walker against concept sheet 23. Plain Python (Pillow, numpy); no Blender.
usage: python walker_sheets.py      (MECH_OUT, MECH_CONCEPTS as compare.py)
Reads MECH_OUT/walker/ (walker.py's renders, walker_edges.json, walker_camera.json); writes under MECH_OUT/compare/:
  walker_camera.png      the sheet with its marked points (yellow) and the layout's reprojected through the solved
                         camera (cyan), the residual table
  walker_flowlines.png   the sheet with its traced long lines (red) | our hero render at the solved camera with the
                         same lines where they were traced (red) over our built edges (cyan) | fitshell.along per line
  walker_vs_concept.png  the sheet | our hero at the solved camera | the two laid over each other | our rear and side
  walker_character.png   the prow: the sheet's crop | ours in the same pixels, traced line and built edges on both
  walker_components.png  each component's crop of the sheet beside that component built alone at the solved camera
Scores go to walker_scores.json: the camera's rms, the flow lines, and the silhouette's overlap with the traced
outline (WS.OUTLINE) where one is given."""
import json, os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import camsolve
import fitshell
import walker_skel as WS

out_root = Path(os.environ["MECH_OUT"])
src, dst = out_root / "walker", out_root / "compare"
dst.mkdir(parents=True, exist_ok=True)
sheet = Image.open(Path(os.environ["MECH_CONCEPTS"]) / "23.webp").convert("RGB")
cam = json.loads((src / "walker_camera.json").read_text(encoding="utf-8"))
edges = json.loads((src / "walker_edges.json").read_text(encoding="utf-8"))
FIG = WS.GROUND - WS.TOP
try:
    font, mono = ImageFont.truetype("arial.ttf", 22), ImageFont.truetype("consola.ttf", 20)
except OSError:
    font = mono = ImageFont.load_default()
RED, CYAN, YELLOW = (255, 50, 40), (0, 230, 255), (255, 230, 0)


def fit(img, h):
    return img.resize((max(1, round(img.width * h / img.height)), h), Image.LANCZOS)


def label(img, text):
    out = Image.new("RGB", (img.width, img.height + 34), (24, 24, 24))
    out.paste(img, (0, 34))
    ImageDraw.Draw(out).text((8, 5), text, fill=(235, 235, 235), font=font)
    return out


def row(images, gap=8):
    h = max(i.height for i in images)
    out = Image.new("RGB", (sum(i.width for i in images) + gap * (len(images) - 1), h), (24, 24, 24))
    x = 0
    for i in images:
        out.paste(i, (x, 0))
        x += i.width + gap
    return out


def stack(rows, gap=8):
    out = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows) + gap * (len(rows) - 1)), (24, 24, 24))
    y = 0
    for r in rows:
        out.paste(r, (0, y))
        y += r.height + gap
    return out


def in_box(img, box, lines=(), segs=(), marks=(), width=3):
    """Draw sheet-pixel polylines (red), edge segments (cyan) and marks on an image that shows `box` of the sheet."""
    img = img.copy()
    k = img.width / (box[2] - box[0])
    d = ImageDraw.Draw(img)
    for u0, v0, u1, v1 in segs:
        d.line([((u0 - box[0]) * k, (v0 - box[1]) * k), ((u1 - box[0]) * k, (v1 - box[1]) * k)], fill=CYAN, width=max(1, width // 2))
    for pts in lines:
        d.line([((x - box[0]) * k, (y - box[1]) * k) for x, y in pts], fill=RED, width=width)
    for (x, y), colour in marks:
        x, y = (x - box[0]) * k, (y - box[1]) * k
        d.ellipse([x - 6, y - 6, x + 6, y + 6], outline=colour, width=3)
    return img


def text_panel(lines, w, h):
    img = Image.new("RGB", (w, h), (24, 24, 24))
    ImageDraw.Draw(img).text((14, 14), "\n".join(lines), fill=(235, 235, 235), font=mono, spacing=7)
    return img


H = 1000
segs = [e["seg"] for e in edges]
hero = Image.open(src / "walker_hero.png").convert("RGB")
scores = {"camera": {k: cam[k] for k in ("rms", "median", "worst", "left_out", "lens", "lens_range", "azimuth", "elevation", "distance", "model")}}

# camera
world = WS.points()
proj = camsolve.project(cam, [world[k] for k in WS.MARKS])
img = in_box(sheet, WS.BOX, marks=[(p, YELLOW) for p in WS.MARKS.values()] + [(tuple(p), CYAN) for p in proj])
d = ImageDraw.Draw(img)
for (k, m), p in zip(WS.MARKS.items(), proj):
    d.line([tuple(m), tuple(p)], fill=CYAN, width=2)
    d.text((m[0] + 8, m[1] - 10), k, fill=YELLOW, font=font)
body = [f"walker, sheet 23: one view, {len(cam['names'])} marked points", f"rms {cam['rms']:.1f} px = {100 * cam['rms'] / FIG:.2f}% of the figure's height", f"median {cam['median']:.1f} px, worst {cam['worst'][0]} {cam['worst'][1]:.1f} px",
        f"left-out rms {cam['left_out']:.1f} px", f"lens {cam['lens']:.0f} mm (within a tenth: {cam['lens_range'][0]:.0f} to {cam['lens_range'][1]:.0f})", f"azimuth {cam['azimuth']:.1f}, elevation {cam['elevation']:.1f}",
        f"{cam['distance']:.0f} m off, eye {cam['C'][2]:.1f} m up, model {cam['model']}", "", "the sheet has no second view: the rms is how well", "one rigid layout explains the painting.", "", f"{'point':12s} {'du':>6s} {'dv':>6s}"]
body += [f"{k:12s} {du:+6.1f} {dv:+6.1f}" for k, (du, dv) in cam["residuals"].items()]
row([label(fit(img, H), "sheet 23: marked points (yellow), the layout through the solved camera (cyan)"), label(fit(in_box(hero, WS.BOX, marks=[(tuple(p), CYAN) for p in proj]), H), "our build at that camera"), text_panel(body, 560, H + 34)]).save(dst / "walker_camera.png")

# flow lines
flow = {k: fitshell.along(pts, segs, FIG) for k, pts in WS.FLOW.items()}
flow["mean"] = {k: round(float(np.mean([v[k] for v in flow.values()])), 3) for k in ("on", "run", "off")}
scores["flow"] = flow
for k, v in flow.items():
    print(f"FLOW walker {k:9s} on {v['on']:.2f} run {v['run']:.2f} off {v['off']:.2f}")
body = ["traced lines against built edges at the", "solved camera (fitshell.along):", "on: share of the line with a built edge", "    within 1% of the figure's height,", "    running its way", "run: longest unbroken share", "off: mean distance, % of the height", "", f"{'line':10s} {'on':>5s} {'run':>5s} {'off':>5s}"]
body += [f"{k:10s} {v['on']:5.2f} {v['run']:5.2f} {v['off']:5.2f}" for k, v in flow.items()] + ["", "prow is the character line."]
row([label(fit(in_box(sheet, WS.BOX, lines=WS.FLOW.values(), width=4), H), "sheet 23: its long lines, traced"), label(fit(in_box(hero, WS.BOX, lines=WS.FLOW.values(), segs=segs, width=4), H), "ours at the solved camera: the traced lines where they were traced (red), our built edges (cyan)"),
     text_panel(body, 480, H + 34)]).save(dst / "walker_flowlines.png")

# vs concept
over = Image.blend(fit(sheet, H), fit(hero, H), 0.5)
top = row([label(fit(sheet, H), "sheet 23"), label(fit(hero, H), "ours, at the solved camera"), label(over, "the two laid over each other")])
rear, side = Image.open(src / "walker_rear.png").convert("RGB"), Image.open(src / "walker_side.png").convert("RGB")
stack([top, row([label(fit(rear, H), "ours, rear three-quarter (the sheet has no rear view)"), label(fit(side, H), "ours, left side")])]).save(dst / "walker_vs_concept.png")

# character
box = WS.CHARACTER
ch = Image.open(src / "walker_character.png").convert("RGB")
crop = sheet.crop(box).resize(ch.size, Image.LANCZOS)
lines = [WS.FLOW[k] for k in ("prow", "roof_far", "cheek", "sill")]
stack([row([label(crop, "sheet 23, the prow"), label(ch, "ours, the same pixels")]), row([label(in_box(crop, box, lines=lines, width=5), "its lines, traced (prow, roof's far edge, cheek, sill)"), label(in_box(ch, box, lines=lines, segs=segs, width=5), "the same lines on ours (red), our built edges (cyan)")])]).save(dst / "walker_character.png")

# components
cells = []
for tag, spec in WS.COMPONENTS.items():
    ours = Image.open(src / f"walker_part_{tag}.png").convert("RGB")
    cells.append(row([label(fit(sheet.crop(spec["box"]), 560), "sheet 23: " + spec["label"]), label(fit(ours, 560), "ours, alone, same camera and crop")]))
stack([row(cells[:2]), row(cells[2:4]), row(cells[4:])]).save(dst / "walker_components.png")

# silhouette overlap, where an outline is traced
if getattr(WS, "OUTLINE", None):
    sil = np.asarray(Image.open(src / "walker_sil.png").convert("RGBA").resize((1024, 1024)))[:, :, 3] > 127
    mask = Image.new("L", (1024, 1024), 0)
    ImageDraw.Draw(mask).polygon([tuple(p) for p in WS.OUTLINE], fill=255)
    m = np.asarray(mask) > 127
    scores["silhouette"] = {"iou": round(float((sil & m).sum() / (sil | m).sum()), 3), "ours_outside": round(float((sil & ~m).sum() / sil.sum()), 3), "concept_unfilled": round(float((m & ~sil).sum() / m.sum()), 3)}
    print("SILHOUETTE", scores["silhouette"])
    rgb = np.zeros((1024, 1024, 3), np.uint8) + 24
    rgb[m] = (200, 40, 40)
    rgb[sil] = (40, 80, 220)
    rgb[m & sil] = (190, 190, 190)
    Image.fromarray(rgb).save(dst / "walker_silhouette.png")
(src / "walker_scores.json").write_text(json.dumps(scores, indent=1), encoding="utf-8")
