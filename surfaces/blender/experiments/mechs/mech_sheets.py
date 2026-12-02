"""The build-round sheets of a mech whose hero and rear views stand at solved cameras. Plain Python (Pillow, numpy).
usage: python mech_sheets.py <mech> [quick]      (MECH_OUT, MECH_CONCEPTS as compare.py)
Reads concepts.json[<mech>] ("skeleton", "flow", "components") and MECH_OUT/<mech>/ (<mech>_cameras.json,
<mech>_edges_hero.json, <mech>_skeleton.json, the hero and rear renders, parts/<name>.png). Because a solved view's
frame is the view's box on the sheet, a pixel of the render is a pixel of the concept: every sheet here lays the two
side by side or over each other without any fitting. Writes, under MECH_OUT/compare/:
  <mech>_camera.png      per view: the concept with its marked joints (red) and the build's joints through the solved
                         camera (cyan), beside the render with the same points; the solve's numbers under each
  <mech>_flowlines.png   the concept with its traced flow lines | the render with the build's edges (built_edges) and
                         the same lines | per line, how much of it a built edge runs along (fitshell.along)
  <mech>_vs_concept.png  concept hero | ours | concept rear | ours, whole figures
  <mech>_character.png   the character line's region ("flow"."character"), concept | ours | ours with edges and lines
  <mech>_components.png  each "components" crop beside that part alone (part_bench) or, for a part with no bench
                         render, the same region of our hero render ("in place")
MECH_PREVIOUS names an earlier pass's MECH_OUT/<mech>/ (its <mech>_hero.png and <mech>_hero_rear.png, the same cameras):
<mech>_vs_concept.png then carries that pass under this one, and <mech>_character.png the earlier belt. Where the
build wrote a line stage (line_hero.png: the character line's masses alone), <mech>_character.png opens with it.
compare.py's own sheets need hand-traced outlines, masks and an operator markup; a first build has none of them."""
import json, os, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import fitshell

HERE = Path(__file__).resolve().parent
name, quick = sys.argv[1], len(sys.argv) > 2
spec = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))[name]
out = Path(os.environ["MECH_OUT"])
root, dest = out / name, out / "compare"
dest.mkdir(parents=True, exist_ok=True)
sheet = Image.open(Path(os.environ["MECH_CONCEPTS"]) / spec["sheet"]).convert("RGB")
cams = json.loads((root / f"{name}_cameras.json").read_text(encoding="utf-8"))
stem = "q" if quick else name
renders = {"hero": Image.open(root / f"{stem}_hero.png").convert("RGB")}
if (root / f"{stem}_hero_rear.png").exists():
    renders["rear"] = Image.open(root / f"{stem}_hero_rear.png").convert("RGB")
BG = (24, 24, 24)


def concept(tag, width):
    box = cams[tag]["box"]
    return sheet.crop(box).resize((width, round(width * (box[3] - box[1]) / (box[2] - box[0]))), Image.LANCZOS)


def to_frame(tag, points, width):
    box = cams[tag]["box"]
    k = width / (box[2] - box[0])
    return [((u - box[0]) * k, (v - box[1]) * k) for u, v in points]


def row(images, gap=8):
    h = max(i.height for i in images)
    canvas = Image.new("RGB", (sum(i.width for i in images) + gap * (len(images) - 1), h), BG)
    x = 0
    for i in images:
        canvas.paste(i, (x, 0))
        x += i.width + gap
    return canvas


def stack(images, gap=8):
    canvas = Image.new("RGB", (max(i.width for i in images), sum(i.height for i in images) + gap * (len(images) - 1)), BG)
    y = 0
    for i in images:
        canvas.paste(i, (0, y))
        y += i.height + gap
    return canvas


def label(img, text, size=14):
    lines = text.split("\n")
    canvas = Image.new("RGB", (img.width, img.height + 18 * len(lines) + 6), BG)
    canvas.paste(img, (0, 18 * len(lines) + 6))
    d = ImageDraw.Draw(canvas)
    for i, line in enumerate(lines):
        d.text((6, 4 + 18 * i), line, fill=(230, 230, 230))
    return canvas


def fit_h(img, h):
    return img.resize((max(1, round(img.width * h / img.height)), h), Image.LANCZOS)


def polyline(d, pts, color, width):
    d.line([tuple(p) for p in pts], fill=color, width=width, joint="curve")


# --- camera ----------------------------------------------------------------------------------------------------------
panels = []
for tag in ("hero", "rear"):
    if tag not in renders:
        continue
    cam, W = cams[tag], renders[tag].width
    marks = spec["skeleton"]["views"][tag]["joints"]
    a, b = concept(tag, W), renders[tag].copy()
    for img in (a, b):
        d = ImageDraw.Draw(img)
        for k in cam["names"]:
            (mx, my), = to_frame(tag, [marks[k]], W)
            (ox, oy), = to_frame(tag, [(marks[k][0] + cam["residuals"][k][0], marks[k][1] + cam["residuals"][k][1])], W)
            d.line([(mx, my), (ox, oy)], fill=(255, 255, 0), width=2)
            d.ellipse([mx - 7, my - 7, mx + 7, my + 7], outline=(255, 40, 40), width=3)
            d.line([(ox - 7, oy - 7), (ox + 7, oy + 7)], fill=(0, 230, 255), width=3)
            d.line([(ox - 7, oy + 7), (ox + 7, oy - 7)], fill=(0, 230, 255), width=3)
    text = (f"{tag}: {len(cam['names'])} joints, rms {cam['rms']:.1f} px of the sheet ({100 * cam['rms_h']:.1f}% of the figure), worst {cam['worst'][0]} {cam['worst'][1]:.0f} px, left-out {cam['left_out']:.1f} px\n"
            f"lens {cam['lens']:.0f} mm ({cam['lens_range'][0]:.0f} to {cam['lens_range'][1]:.0f}), azimuth {cam['azimuth']:.1f}, elevation {cam['elevation']:.1f}, {cam['distance']:.1f} m off, eye {cam['C'][2]:.2f} m, model {cam['model']}, torso turn {cam['twist']:+.1f}\n"
            "red circle: the joint marked on the concept; cyan cross: the build's joint through the solved camera")
    panels.append(label(row([fit_h(a, 900), fit_h(b, 900)]), text))
row(panels, 16).save(dest / f"{name}_camera.png")

# --- flow lines ------------------------------------------------------------------------------------------------------
flow = spec.get("flow")
hero, W = renders["hero"], renders["hero"].width
edges = json.loads((root / f"{stem}_edges_hero.json").read_text(encoding="utf-8")) if (root / f"{stem}_edges_hero.json").exists() else []
previous = Path(os.environ["MECH_PREVIOUS"]) if os.environ.get("MECH_PREVIOUS") else None
segs = [e["seg"] for e in edges]
view = spec["skeleton"]["views"]["hero"]
height = view["ground"] - view["top"]
if flow:
    character = set(flow.get("character", []))
    scores = {k: fitshell.along(np.array(line, float), segs, height) for k, line in flow["lines"].items()}

    def overlay(img, with_edges):
        img = img.copy()
        d = ImageDraw.Draw(img)
        if with_edges:
            for s in segs:
                d.line(to_frame("hero", [s[:2], s[2:]], W), fill=(0, 230, 255), width=1)
        for k, line in flow["lines"].items():
            polyline(d, to_frame("hero", line, W), (255, 40, 40) if k in character else (255, 210, 0), 4)
        return img
    lines = [f"{'line':20s} {'on %':>6s} {'off px':>7s} {'run %':>6s}"] + [f"{k + (' *' if k in character else ''):20s} {100 * v['on']:6.0f} {v['off']:7.1f} {100 * v['run']:6.0f}" for k, v in scores.items()]
    mean = sum(v["on"] for v in scores.values()) / len(scores)
    lines += ["", f"mean on {100 * mean:.0f}%", "* the character line", "on: share of the traced line a built edge", "runs along (within 1% of the figure's", "height and 20 degrees); off: mean miss"]
    table = Image.new("RGB", (430, 900), BG)
    d = ImageDraw.Draw(table)
    for i, line in enumerate(lines):
        d.text((10, 10 + 20 * i), line, fill=(230, 230, 230))
    row([label(fit_h(overlay(concept("hero", W), False), 900), "concept, hero view: flow lines traced by Fable (red: the character line)"),
         label(fit_h(overlay(hero, True), 900), "ours at the solved camera: built edges (cyan) and the same lines"), table]).save(dest / f"{name}_flowlines.png")
    (dest / f"{name}_flow_scores.json").write_text(json.dumps(scores, indent=1), encoding="utf-8")
    print("FLOW", {k: round(v["on"], 2) for k, v in scores.items()}, "mean", round(mean, 2))
    # the character line, close: the box round its lines, padded
    pts = np.array([p for k in character for p in flow["lines"][k]], float)
    pad = 0.25 * max(np.ptp(pts[:, 0]), np.ptp(pts[:, 1]))
    x0, y0, x1, y1 = pts[:, 0].min() - pad, pts[:, 1].min() - pad, pts[:, 0].max() + pad, pts[:, 1].max() + pad
    (fx0, fy0), (fx1, fy1) = to_frame("hero", [(x0, y0), (x1, y1)], W)
    crop = lambda img: fit_h(img.crop(tuple(int(v * img.width / W) for v in (max(0, fx0), max(0, fy0), min(W, fx1), min(hero.height, fy1)))), 620)  # noqa: E731
    rows = [row([label(crop(concept("hero", W)), "concept: the shoulder belt"), label(crop(hero), "ours, the same pixels")]),
            row([label(crop(overlay(concept("hero", W), False)), "concept with the traced lines"), label(crop(overlay(hero, True)), "ours: built edges (cyan), traced lines (red, yellow)")])]
    first = []
    if (root / "line_hero.png").exists():
        line = Image.open(root / "line_hero.png").convert("RGBA")
        first.append(label(crop(Image.alpha_composite(Image.new("RGBA", line.size, (150, 155, 165, 255)), line).convert("RGB")), "ours, built first: the belt's masses alone, before any well or plate"))
    if previous and (previous / f"{name}_hero.png").exists():
        first.append(label(crop(Image.open(previous / f"{name}_hero.png").convert("RGB")), "the first pass, the same pixels"))
    stack(([row(first)] if first else []) + rows).save(dest / f"{name}_character.png")

# --- vs concept ------------------------------------------------------------------------------------------------------
items = []
for tag in ("hero", "rear"):
    if tag in renders:
        items += [label(fit_h(concept(tag, renders[tag].width), 1100), f"concept, {tag}"), label(fit_h(renders[tag], 1100), f"ours, {tag}, at the solved camera")]
if previous:
    older = [label(fit_h(Image.open(previous / f"{name}_{'hero' if tag == 'hero' else 'hero_rear'}.png").convert("RGB"), 1100), f"the first pass, {tag}, the same camera") for tag in ("hero", "rear") if tag in renders]
    items = [items[0], items[1], older[0]] + ([items[2], items[3], older[1]] if len(items) > 2 else [])
row(items).save(dest / f"{name}_vs_concept.png")

# --- components ------------------------------------------------------------------------------------------------------
comp = spec.get("components")
if comp:
    cells = []
    for part, box in comp["crops"].items():
        c = fit_h(sheet.crop(box), 300)
        bench = root / "parts" / f"{part}.png"
        if bench.exists():
            ours, how = fit_h(Image.open(bench).convert("RGB"), 300), "alone"
        else:
            place = comp.get("in_place", {}).get(part) or (box if box[3] <= cams["hero"]["box"][3] and box[2] <= cams["hero"]["box"][2] else None)   # a crop taken from the hero view is its own place
            if not place:
                continue
            (ax, ay), (bx, by) = to_frame("hero", [place[:2], place[2:]], W)
            ours, how = fit_h(hero.crop((int(ax), int(ay), int(bx), int(by))), 300), "in place, hero view"
        cells.append(label(row([c, ours], 4), f"{part}: concept | ours ({how})"))
    rows = [row(cells[i:i + 3], 12) for i in range(0, len(cells), 3)]
    if rows:
        stack(rows, 12).save(dest / f"{name}_components.png")
print("SHEETS", dest)
