"""BREAKER's comparison sheets, second pass, from what breaker.py wrote. Plain Python (Pillow, numpy); no Blender.
usage: python breaker_sheets.py [first pass's compare dir]      MECH_OUT, MECH_CONCEPTS as compare.py takes them
Writes under MECH_OUT/compare/:
  breaker_camera.png      the hero and rear views with the marks (yellow) and the build's marked points through the
                          solved camera (cyan; the hero camera is solved on the ringed ones, the torso's), and each
                          camera's report
  breaker_flowlines.png   the concept's traced lines (red) on the concept | the same lines on our hero render with the
                          build's own edges through the solved camera (cyan) | the scores (fitshell.along)
  breaker_vs_concept.png  concept hero | ours | concept rear | ours (the rear of the build standing at rest)
  breaker_character.png   the top of the hero view (breaker_parts.CHARACTER_BOX): concept | ours; then the mass-first
                          stages in the same pixels (volume, wells, plates) and the character's parts alone
  breaker_components.png  each inset of the sheet beside the same part of the build, seen from the inset's side
  breaker_vs_first.png    concept | first pass | second pass, hero and character, when the first pass's sheets are given
and breaker_scores.json: the flow scores and the cameras' errors."""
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
sk = {"hero": json.loads((src / "breaker_skeleton.json").read_text(encoding="utf-8")), "rear": json.loads((src / "breaker_skeleton_rest.json").read_text(encoding="utf-8"))}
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
    c, rep = cams[tag], sk[tag]["views"][tag]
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
save(row([label(fit(concept(hero_frame), H), "concept, hero"), label(fit(hero, H), "ours, at the solved hero camera"), label(fit(sheet.crop(rear_box), H), "concept, rear"), label(fit(rear, H), "ours standing at rest, at the rear camera")], H), "vs_concept")

# the character: concept beside ours, then the stages
cedges = [e["seg"] for e in json.loads((src / "full_edges_character.json").read_text(encoding="utf-8"))]
ours = Image.open(src / "full_character.png")
line_set = {k: flow[k] for k in CHARACTER}
Hc = 560
rows = [row([label(fit(sheet.crop(CHARACTER_BOX), Hc), "concept: the head-block sunk between the shoulder blocks"), label(fit(ours, Hc), "ours, the same pixels of the hero camera")], Hc)]
stages = [(tag, src / f"{tag}_character.png", text) for tag, text in (("volume", "1. mass: one closed volume"), ("wells", "2. wells cut into it: eye ports, visor"), ("plates", "3. its surface split into plates"))]
got = [label(fit(Image.open(path), Hc // 2 + 60), text) for tag, path, text in stages if path.exists()]
if (src / "full_character_alone.png").exists():
    got.append(label(fit(Image.open(src / "full_character_alone.png"), Hc // 2 + 60), "4. the character's parts alone, finished"))
if got:
    rows.append(row(got, Hc // 2 + 60))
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

# against the first pass
if len(sys.argv) > 1:
    first = Path(sys.argv[1])
    fp = Image.open(first / "breaker_vs_concept.png")          # concept hero | ours | concept rear | ours, 1100 high
    fc = Image.open(first / "breaker_character.png")           # top row: concept | ours, 620 high
    cw = round(1100 * (hero_box[2] - hero_box[0]) / (hero_box[3] - hero_box[1]))
    first_frame = [-70, -100, 738, 620]
    fw = round(1100 * (first_frame[2] - first_frame[0]) / (first_frame[3] - first_frame[1]))
    first_hero = fp.crop((cw + 8, 0, cw + 8 + fw, 1100))
    rw = round(1100 * (rear_box[2] - rear_box[0]) / (rear_box[3] - rear_box[1]))
    first_rear = fp.crop((cw + 8 + fw + 8 + rw + 8, 0, fp.width, 1100))
    ccw = round(620 * (CHARACTER_BOX[2] - 20 - CHARACTER_BOX[0]) / CHARACTER_BOX[3])          # the first pass's character box was [150, 0, 650, 170]
    first_char = fc.crop((ccw + 8, 0, 2 * ccw + 8, 620))
    save(stack([row([label(fit(concept(hero_frame), 900), "concept, hero"), label(fit(first_hero, 900), "first pass (051a5e6), a hand-set camera"), label(fit(hero, 900), "second pass, the solved camera")], 900),
                row([label(fit(sheet.crop(rear_box), 900), "concept, rear"), label(fit(first_rear, 900), "first pass"), label(fit(rear, 900), "second pass, at rest")], 900),
                row([label(fit(sheet.crop(CHARACTER_BOX), 420), "concept, the character"), label(fit(first_char, 420), "first pass"), label(fit(ours, 420), "second pass")], 420)]), "vs_first")
(dst / "breaker_scores.json").write_text(json.dumps(scores, indent=1), encoding="utf-8")
