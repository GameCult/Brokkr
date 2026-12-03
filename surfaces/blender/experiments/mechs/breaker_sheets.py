"""BREAKER's comparison sheets, third pass, from what breaker_views.py wrote. Plain Python (Pillow, numpy); no Blender.
usage: python breaker_sheets.py [second pass's out/breaker dir [walk4's catalog_load_strut.png]]
MECH_OUT, MECH_CONCEPTS as compare.py takes them. Writes under MECH_OUT/compare/:
  breaker_camera.png      the hero and rear views with the marks (yellow) and the build's marked points through the
                          solved camera (cyan; the hero camera is solved on the ringed ones, the torso's), and each
                          camera's report
  breaker_flowlines.png   the concept's traced lines (red) on the concept | the same lines on our hero render with the
                          build's own edges through the solved camera (cyan) | the scores (fitshell.along)
  breaker_vs_concept.png  concept hero | ours in the hero's stance | concept rear | ours in the walk's stance
  breaker_character.png   the top of the hero view (CHARACTER_BOX): concept | ours, then the traced strokes on both
  breaker_components.png  each inset of the sheet beside the same part of the build, seen from the inset's side
  breaker_shin.png        the shin over its strut: walk4's (cut in two) beside this pass's, side and front
  breaker_vs_pass2.png    concept | second pass | third pass: hero, rear and character, when the second pass's dir is given
and breaker_scores.json: the flow scores, the cameras' errors and the plate counts."""
import json, os, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import fitshell

here = Path(__file__).resolve().parent
spec = json.loads((here / "concepts.json").read_text(encoding="utf-8"))["breaker"]
src = Path(os.environ["MECH_OUT"]) / "breaker"
dst = Path(os.environ["MECH_OUT"]) / "compare"
dst.mkdir(parents=True, exist_ok=True)
sheet = Image.open(Path(os.environ["MECH_CONCEPTS"]) / spec["sheet"]).convert("RGB")
CHARACTER_BOX = [150, 0, 670, 170]
CHARACTER = ("block_r_top", "block_r_outer", "hood_top", "brow", "block_l_top", "block_l_inner", "block_l_outer", "glacis_r", "glacis_l", "jaw")
BG = (24, 24, 24)
try:
    font, small, mono = ImageFont.truetype("arial.ttf", 22), ImageFont.truetype("arial.ttf", 15), ImageFont.truetype("consola.ttf", 19)
except OSError:
    font = small = mono = ImageFont.load_default()


def flat(img):
    """A render on a transparent film (a Workbench preview) over grey."""
    if img.mode != "RGBA":
        return img.convert("RGB")
    return Image.alpha_composite(Image.new("RGBA", img.size, (146, 148, 152, 255)), img).convert("RGB")


def fit(img, h):
    return img.resize((max(1, round(img.width * h / img.height)), h), Image.LANCZOS)


def row(images, h, gap=8):
    images = [fit(flat(i), h) for i in images]
    canvas = Image.new("RGB", (sum(i.width for i in images) + gap * (len(images) - 1), h), BG)
    x = 0
    for i in images:
        canvas.paste(i, (x, 0))
        x += i.width + gap
    return canvas


def stack(rows, gap=8):
    canvas = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows) + gap * (len(rows) - 1)), BG)
    y = 0
    for r in rows:
        canvas.paste(r, (0, y))
        y += r.height + gap
    return canvas


def label(img, text):
    img = flat(img)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, img.width, 30), fill=(0, 0, 0))
    d.text((8, 3), text, fill=(235, 235, 235), font=font)
    return img


def text_panel(lines, size, f=None):
    img = Image.new("RGB", size, BG)
    ImageDraw.Draw(img).text((14, 40), "\n".join(lines), fill=(235, 235, 235), font=f or mono, spacing=6)
    return img


def concept(box, view=None):
    """A view of the sheet in a box that may run past it (the hero frame is wider than the hero view's box): only
    the view's own pixels are shown, the rest grey."""
    view = view or spec["skeleton"]["views"]["hero"]["box"]
    canvas = Image.new("RGB", (box[2] - box[0], box[3] - box[1]), (70, 70, 70))
    inside = (max(box[0], view[0]), max(box[1], view[1]), min(box[2], view[2]), min(box[3], view[3]))
    canvas.paste(sheet.crop(inside), (inside[0] - box[0], inside[1] - box[1]))
    return canvas


def on(img, box, lines=None, segments=None, points=None, width=3):
    """Sheet-pixel lines (red), segments (cyan) and named points drawn on an image that shows `box` of the sheet."""
    img = flat(img)
    z = img.width / (box[2] - box[0])
    d = ImageDraw.Draw(img)
    to = lambda x, y: ((x - box[0]) * z, (y - box[1]) * z)  # noqa: E731
    for u0, v0, u1, v1 in segments or ():
        d.line([to(u0, v0), to(u1, v1)], fill=(0, 230, 255), width=max(1, width // 3))
    for pts in (lines or {}).values():
        d.line([to(x, y) for x, y in pts], fill=(255, 40, 40), width=width)
    for pts, color, r, names in points or ():
        for name, (x, y) in pts.items():
            X, Y = to(x, y)
            d.ellipse((X - r, Y - r, X + r, Y + r), outline=color, width=3)
            if names:
                d.text((X + r + 2, Y - 8), name, fill=color, font=small)
    return img


def save(img, name):
    img.save(dst / f"breaker_{name}.png")
    img.convert("RGB").resize((1800, max(1, round(img.height * 1800 / img.width))), Image.LANCZOS).save(dst / f"breaker_{name}_small.jpg", quality=88)
    print("SHEET", dst / f"breaker_{name}.png", img.size)


cams = json.loads((src / "breaker_cameras.json").read_text(encoding="utf-8"))
sk = {tag: json.loads((src / f"breaker_skeleton_{tag}.json").read_text(encoding="utf-8")) for tag in ("hero", "rear")}
views = spec["skeleton"]["views"]
flow = {k: v["points"] for k, v in spec["flow"]["lines"].items()}
hero_box, rear_box = views["hero"]["box"], views["rear"]["box"]
hero_frame = views["hero"].get("frame", hero_box)      # what our hero render shows: the solved camera, a frame wider than the view's box
hero, rear = Image.open(src / "full_hero.png"), Image.open(src / "full_rear.png")
H = 1100
scores = {"camera": {}}

# camera
panels = []
for tag, box, ours, frame in (("hero", hero_box, hero, hero_frame), ("rear", rear_box, rear, rear_box)):
    c, rep = cams[tag], sk[tag]["view"]
    marks = dict(views[tag]["marks"], **views[tag].get("pose_marks", {}))
    built = {k: v for k, v in rep["pixels"].items() if k in marks}
    solved_on = {k: marks[k] for k in c["names"] if k in marks}
    panels.append(label(fit(on(sheet.crop(box), box, points=((marks, (255, 220, 0), 5, False), (solved_on, (255, 220, 0), 9, False), (built, (0, 230, 255), 5, True))), H),
                        f"{tag}: marks (yellow; ringed twice: the camera is solved on them), the build's points through the solved camera (cyan)"))
    panels.append(label(fit(on(ours, frame, points=((marks, (255, 220, 0), 5, False),)), H), "ours at that camera, the concept's marks on it"))
    lines = [f"{tag}: model {c['model']}, {len(c['names'])} marks", f"rms {c['rms']:.1f} px = {100 * c['rms_h']:.2f}% of the figure", f"left-out rms {c['left_out']:.1f}, worst {c['worst'][0]} {c['worst'][1]:.1f}",
             f"lens {c['lens']:.0f} mm ({c['lens_range'][0]:.0f} to {c['lens_range'][1]:.0f} within", " a tenth of the best error)", f"{c['distance']:.1f} m off, azimuth {c['azimuth']:.1f}", f"eye {c['C'][2]:.2f} m up"]
    if c.get("horizon"):
        lines.append(f"horizon marked v {c['horizon'][0]:.0f}, camera's {c['horizon'][1]:.0f}")
    lines += ["", f"all {len(rep['residuals'])} marks on the build as", f"posed: rms {rep['rms']:.1f}, median {rep['median']:.1f}", ""] + [f"{k:10s} {du:+6.1f} {dv:+6.1f}" for k, (du, dv) in rep["residuals"].items()]
    panels.append(text_panel(lines, (420, H)))
    scores["camera"][tag] = {k: c[k] for k in ("rms", "rms_h", "left_out", "median", "worst", "lens", "lens_range", "azimuth", "elevation", "distance", "model")} | {"eye": c["C"][2], "marks": len(c["names"]), "all_marks_rms": rep["rms"]}
save(row(panels, H), "camera")

# flow lines
edges = json.loads((src / "full_edges_hero.json").read_text(encoding="utf-8"))
segs = [e["seg"] for e in edges]
fig = views["hero"]["ground"] - views["hero"]["top"]
table = {name: fitshell.along(pts, segs, fig) for name, pts in flow.items()}
table["mean"] = {k: round(float(np.mean([v[k] for v in table.values()])), 3) for k in ("on", "run", "off")}
table["character mean"] = {k: round(float(np.mean([table[n][k] for n in CHARACTER])), 3) for k in ("on", "run", "off")}
scores["flow"] = table
body = ["traced lines against built edges at the", "solved hero camera (fitshell.along):", "on / run / off (% of the figure's height)", ""]
body += [f"{name:15s} {t['on']:.2f} {t['run']:.2f} {t['off']:4.2f}" + ("  *" if name in CHARACTER else "") for name, t in table.items()] + ["", "* the character line and the chest's"]
for line in body:
    print("FLOW", line)
save(row([label(fit(on(sheet.crop(hero_box), hero_box, lines=flow), H), "the concept's lines, traced (red)"),
          label(fit(on(hero, hero_frame, lines=flow, segments=segs), H), "ours at the solved hero camera: the traced lines where the sheet has them (red), our built edges (cyan)"),
          text_panel(body, (560, H))], H), "flowlines")

# hero and rear, whole
save(row([label(fit(concept(hero_frame), H), "concept, hero"), label(fit(hero, H), "ours, at the solved hero camera"), label(fit(sheet.crop(rear_box), H), "concept, rear"), label(fit(rear, H), "ours in the walk's stance, at the solved rear camera")], H), "vs_concept")

# the character: concept beside ours, then the stages
cedges = [e["seg"] for e in json.loads((src / "full_edges_character.json").read_text(encoding="utf-8"))]
ours = Image.open(src / "full_character.png")
line_set = {k: flow[k] for k in CHARACTER}
Hc = 560
rows = [row([label(fit(sheet.crop(CHARACTER_BOX), Hc), "concept: the head-block sunk between the shoulder blocks"), label(fit(ours, Hc), "ours, the same pixels of the hero camera")], Hc)]
rows.append(row([label(fit(on(sheet.crop(CHARACTER_BOX), CHARACTER_BOX, lines=line_set), Hc), "the character line's strokes, traced"),
                 label(fit(on(ours, CHARACTER_BOX, lines=line_set, segments=cedges), Hc), "the strokes (red) on our built edges (cyan)")], Hc))
w = max(r.width for r in rows)
save(stack([r if r.width == w else fit(r, round(r.height * w / r.width)) for r in rows]), "character")

# components
parts = src / "parts"
cells = []
for tag, entry in spec["components"].items():
    path = parts / f"{tag}.png"
    if path.exists():
        cells.append(row([label(fit(sheet.crop(entry["box"]), 520), entry["label"]), label(fit(Image.open(path), 520), "ours: " + entry["parts"])], 520))
if cells:
    w = max(c.width for c in cells)
    cells = [c if c.width == w else row([c, Image.new("RGB", (w - c.width - 8, 520), BG)], 520) for c in cells]
    save(stack([row(cells[i:i + 2], 520) for i in range(0, len(cells), 2)]), "components")

# the shin over its strut
shin = [(parts / f"{tag}.png", text) for tag, text in (("shin_side", "third pass, hero's stance: one greave; the strut through the cheek's framed window"), ("shin_front", "third pass: the greave unbroken in front, the fork's guard inside it"),
                                                       ("shin_walk", "third pass, walk's stance"), ("lowerleg", "third pass, rear: the channel between the calf blocks"))]
cells = [label(fit(Image.open(path), 560), text) for path, text in shin if path.exists()]
if len(sys.argv) > 2 and Path(sys.argv[2]).exists():
    w4 = Image.open(sys.argv[2])
    cells.insert(0, label(fit(w4.crop((0, 0, w4.width // 4, w4.height // 2)), 560), "walk4 (490da61): the shin box in two masses across the piston"))
if cells:
    save(stack([row(cells[i:i + 3], 560) for i in range(0, len(cells), 3)]), "shin")

# against the second pass
if len(sys.argv) > 1:
    before = Path(sys.argv[1])
    b_hero, b_rear, b_char = (Image.open(before / f"full_{k}.png") for k in ("hero", "rear", "character"))
    save(stack([row([label(fit(concept(hero_frame), 900), "concept, hero"), label(fit(b_hero, 900), "second pass (77ef0b2), its solved camera"), label(fit(hero, 900), "third pass, its solved camera")], 900),
                row([label(fit(sheet.crop(rear_box), 900), "concept, rear"), label(fit(b_rear, 900), "second pass, at rest"), label(fit(rear, 900), "third pass, the walk's stance")], 900),
                row([label(fit(sheet.crop(CHARACTER_BOX), 420), "concept, the character"), label(fit(b_char, 420), "second pass"), label(fit(ours, 420), "third pass")], 420)]), "vs_pass2")
plates = src / "breaker_plates.json"
if plates.exists():
    rep_ = json.loads(plates.read_text(encoding="utf-8"))
    scores["plates"] = {"hard solids": len(rep_.get("plates", {})), **{k: (v if not isinstance(v, list) else len(v)) for k, v in rep_.get("count", {}).items()}}
(dst / "breaker_scores.json").write_text(json.dumps(scores, indent=1), encoding="utf-8")
