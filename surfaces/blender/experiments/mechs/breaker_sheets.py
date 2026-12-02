"""BREAKER's comparison sheets, from what breaker.py wrote. Plain Python (Pillow, numpy); no Blender.
usage: python breaker_sheets.py [quick]      MECH_OUT, MECH_CONCEPTS as compare.py takes them
Writes under MECH_OUT/compare/:
  breaker_camera.png      the hero and rear views with the marked joints (yellow) and the build's joints through the
                          solved camera (cyan), and each camera's report
  breaker_flowlines.png   the concept's traced lines (red) on the concept | the same lines on our hero render with the
                          build's own edges through the solved camera (cyan) | the scores (fitshell.along)
  breaker_vs_concept.png  concept hero | ours | concept rear | ours, each whole
  breaker_character.png   the top of the hero view (breaker_parts.CHARACTER_BOX): concept | ours, the character line's
                          strokes and the built edges of the parts that carry it
  breaker_components.png  each inset of the sheet beside the same part of the build, seen from the inset's side
and breaker_scores.json: the flow scores and the cameras' errors. This sheet set is BREAKER's own because compare.py's
is wired to SERAPH's markup and masks; what both share (the scoring, the camera) is fitshell and camsolve."""
import json, os, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import fitshell

quick = len(sys.argv) > 1
here = Path(__file__).resolve().parent
spec = json.loads((here / "concepts.json").read_text(encoding="utf-8"))["breaker"]
src = Path(os.environ["MECH_OUT"]) / "breaker"
dst = Path(os.environ["MECH_OUT"]) / "compare"
dst.mkdir(parents=True, exist_ok=True)
sheet = Image.open(Path(os.environ["MECH_CONCEPTS"]) / spec["sheet"]).convert("RGB")
stem = "q" if quick else "breaker"
CHARACTER_BOX = [150, 0, 650, 170]
CHARACTER = ("block_r_top", "block_r_outer", "hood_top", "brow", "block_l_top", "block_l_inner", "block_l_outer", "glacis_r", "glacis_l", "jaw")
try:
    font, small, mono = ImageFont.truetype("arial.ttf", 22), ImageFont.truetype("arial.ttf", 15), ImageFont.truetype("consola.ttf", 20)
except OSError:
    font = small = mono = ImageFont.load_default()


def fit(img, h):
    return img.resize((max(1, round(img.width * h / img.height)), h), Image.LANCZOS)


def row(images, h, gap=8):
    images = [fit(i.convert("RGB"), h) for i in images]
    canvas = Image.new("RGB", (sum(i.width for i in images) + gap * (len(images) - 1), h), (24, 24, 24))
    x = 0
    for i in images:
        canvas.paste(i, (x, 0))
        x += i.width + gap
    return canvas


def stack(rows, gap=8):
    canvas = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows) + gap * (len(rows) - 1)), (24, 24, 24))
    y = 0
    for r in rows:
        canvas.paste(r, (0, y))
        y += r.height + gap
    return canvas


def label(img, text):
    img = img.convert("RGB")
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, img.width, 30), fill=(0, 0, 0))
    d.text((8, 3), text, fill=(235, 235, 235), font=font)
    return img


def text_panel(lines, size, f=None):
    img = Image.new("RGB", size, (24, 24, 24))
    ImageDraw.Draw(img).text((14, 40), "\n".join(lines), fill=(235, 235, 235), font=f or mono, spacing=7)
    return img


def on(img, box, lines=None, segments=None, points=None, width=3):
    """Sheet-pixel lines (red), segments (cyan) and named points drawn on an image that shows `box` of the sheet."""
    img = img.convert("RGB")
    z = img.width / (box[2] - box[0])
    d = ImageDraw.Draw(img)
    to = lambda x, y: ((x - box[0]) * z, (y - box[1]) * z)  # noqa: E731
    for u0, v0, u1, v1 in segments or ():
        d.line([to(u0, v0), to(u1, v1)], fill=(0, 230, 255), width=max(1, width // 3))
    for pts in (lines or {}).values():
        d.line([to(x, y) for x, y in pts], fill=(255, 40, 40), width=width)
    for pts, color in points or ():
        for name, (x, y) in pts.items():
            X, Y = to(x, y)
            d.ellipse((X - 6, Y - 6, X + 6, Y + 6), outline=color, width=3)
            d.text((X + 8, Y - 8), name, fill=color, font=small)
    return img


def save(img, name):
    img.save(dst / f"breaker_{name}.png")
    img.convert("RGB").resize((1800, max(1, round(img.height * 1800 / img.width))), Image.LANCZOS).save(dst / f"breaker_{name}_small.jpg", quality=88)


cams = json.loads((src / "breaker_cameras.json").read_text(encoding="utf-8"))
sk = json.loads((src / "breaker_skeleton.json").read_text(encoding="utf-8"))
views = spec["skeleton"]["views"]
flow = {k: v["points"] for k, v in spec["flow"]["lines"].items()}
hero_box, rear_box = views["hero"]["box"], views["rear"]["box"]
hero_frame = views["hero"].get("frame", hero_box)      # what our hero render shows: the solved camera, a frame wider than the view's box
hero, rear = Image.open(src / f"{stem}_hero.png"), Image.open(src / f"{stem}_rear.png")
H = 1100
scores = {"camera": {tag: {k: cams[tag][k] for k in ("rms", "rms_h", "median", "worst", "lens", "azimuth", "elevation", "distance", "model")} | {"eye": cams[tag]["C"][2]} for tag in cams}}

# camera
panels = []
for tag, box, ours, frame in (("hero", hero_box, hero, hero_frame), ("rear", rear_box, rear, rear_box)):
    c = cams[tag]
    marks = {k: v for k, v in views[tag]["joints"].items()}
    built = {k: v for k, v in sk["pixels"][tag].items() if k in marks}
    panels.append(label(fit(on(sheet.crop(box), box, points=((marks, (255, 220, 0)), (built, (0, 230, 255)))), H), f"{tag}: marked joints (yellow), the build's through the solved camera (cyan)"))
    panels.append(label(fit(on(ours, frame, points=((marks, (255, 220, 0)),)), H), f"ours at that camera, the concept's marks on it"))
    lines = [f"{tag}: model {c['model']}", f"rms {c['rms']:.1f} px = {100 * c['rms_h']:.2f}% of the figure", f"median {c['median']:.1f}, worst {c['worst'][0]} {c['worst'][1]:.1f}",
             f"lens {c['lens']:.0f} mm, {c['distance']:.1f} m off", f"azimuth {c['azimuth']:.1f}, eye {c['C'][2]:.2f} m up", ""] + [f"{k:11s} {du:+6.1f} {dv:+6.1f}" for k, (du, dv) in c["residuals"].items()]
    if tag == "hero" and "station" in views["hero"]:
        st = views["hero"]["station"]
        lines += ["", "station given, not solved:", f" azimuth {st['azimuth']}, eye {st['eye']}, {st['distance']} m", " (pan, tilt, lens solved)"]
    panels.append(text_panel(lines, (430, H)))
save(row(panels, H), "camera")

# flow lines
edges = json.loads((src / "breaker_edges_hero.json").read_text(encoding="utf-8"))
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
save(row([label(fit(sheet.crop(hero_box), H), "concept, hero"), label(fit(hero, H), "ours, at the hero camera"), label(fit(sheet.crop(rear_box), H), "concept, rear"), label(fit(rear, H), "ours, at the rear camera")], H), "vs_concept")

# the character line, close
cedges = [e["seg"] for e in json.loads((src / "breaker_edges_character.json").read_text(encoding="utf-8"))]
ours = Image.open(src / f"{stem}_character.png")
line_set = {k: flow[k] for k in CHARACTER}
Hc = 620
save(stack([row([label(fit(sheet.crop(CHARACTER_BOX), Hc), "concept: the top line, shoulder block to hood to shoulder block"), label(fit(ours, Hc), "ours, the same pixels of the hero camera")], Hc),
            row([label(fit(on(sheet.crop(CHARACTER_BOX), CHARACTER_BOX, lines=line_set), Hc), "the character line's strokes, traced"),
                 label(fit(on(ours, CHARACTER_BOX, lines=line_set, segments=cedges), Hc), "the strokes (red) on our built edges (cyan)")], Hc)]), "character")

# components
parts = src / "parts"
if parts.is_dir():
    cells = []
    for tag, entry in spec["components"].items():
        path = parts / f"{'q_' if quick else ''}{tag}.png"
        if path.exists():
            cells.append(row([label(fit(sheet.crop(entry["box"]), 520), entry["label"]), label(fit(Image.open(path), 520), "ours: " + entry["parts"])], 520))
    if cells:
        w = max(c.width for c in cells)
        cells = [c if c.width == w else row([c, Image.new("RGB", (w - c.width - 8, 520), (24, 24, 24))], 520) for c in cells]
        save(stack([row(cells[i:i + 2], 520) for i in range(0, len(cells), 2)]), "components")
(dst / "breaker_scores.json").write_text(json.dumps(scores, indent=1), encoding="utf-8")
