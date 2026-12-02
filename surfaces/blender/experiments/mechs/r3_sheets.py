"""R-3's comparison sheets. Plain Python (Pillow, numpy); no Blender. Reads concepts.json "r3", the concept from
MECH_CONCEPTS and what r3.py wrote to MECH_OUT/r3 (both poses). Writes, under MECH_OUT/compare/:

  r3_camera.png       each of the four views of the sheet with its marked joints (yellow) and the build's joints
                      drawn by that view's solved camera (cyan), and the rms between them
  r3_flowlines.png    per view: the concept with its traced flow lines | our render at the solved camera with the
                      same lines and the build's edges; the scores of each line (fitshell.along)
  r3_vs_concept.png   concept hero | ours at the hero camera | concept rear | ours at the rear camera
  r3_character.png    the character line close up: the side view's head and trunk, concept | ours, `spine` and
                      `prow_front` on both, our edges within reach of them picked out
  r3_components.png   each inset or region of the sheet beside that component rendered alone
  r3_scores.json      the cameras' errors and every line's score

A line's score is fitshell.along's: `on`, the share of the traced line that has a built edge within 1% of the
figure's height running within 20 degrees of it; `run`, the longest unbroken such stretch; `off`, the mean distance
to the nearest such edge, capped, in % of the height."""
import json, os, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import camsolve
import fitshell

here = Path(__file__).resolve().parent
spec = json.loads((here / "concepts.json").read_text(encoding="utf-8"))["r3"]
root = Path(os.environ["MECH_OUT"])
assert root.is_absolute()
src, dst = root / "r3", root / "compare"
dst.mkdir(parents=True, exist_ok=True)
sheet = Image.open(Path(os.environ["MECH_CONCEPTS"]) / spec["sheet"]).convert("RGB")
K = sheet.width / spec["unit"]
views = spec["skeleton"]["views"]
cams = {**json.loads((src / "r3_cameras.json").read_text()), **json.loads((src / "r3_cameras_hero.json").read_text())}
world = {"hero": json.loads((src / "r3_joints_hero.json").read_text())["world"]}
world.update({tag: json.loads((src / "r3_joints.json").read_text())["world"] for tag in ("front", "rear", "side")})
try:
    font, small = ImageFont.truetype("arial.ttf", 22), ImageFont.truetype("arial.ttf", 16)
except OSError:
    font = small = ImageFont.load_default()
BG = (24, 24, 24)


def crop(box, zoom):
    box = [v * K for v in box]
    return sheet.crop(tuple(int(v) for v in box)).resize((round((box[2] - box[0]) * zoom / K), round((box[3] - box[1]) * zoom / K)), Image.LANCZOS)


def ours(tag, box, zoom):
    """Our render of a view, cut to `box` (sheet pixels) and scaled to `zoom` pixels a sheet pixel."""
    img = Image.open(src / f"r3_{tag}.png").convert("RGB")
    full = cams[tag]["box"]
    k = img.width / (full[2] - full[0])
    cut = img.crop((round((box[0] - full[0]) * k), round((box[1] - full[1]) * k), round((box[2] - full[0]) * k), round((box[3] - full[1]) * k)))
    return cut.resize((round((box[2] - box[0]) * zoom), round((box[3] - box[1]) * zoom)), Image.LANCZOS)


def row(images, gap=8):
    h = max(i.height for i in images)
    canvas = Image.new("RGB", (sum(i.width for i in images) + gap * (len(images) - 1), h), BG)
    x = 0
    for i in images:
        canvas.paste(i, (x, 0))
        x += i.width + gap
    return canvas


def stack(rows, gap=10):
    canvas = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows) + gap * (len(rows) - 1)), BG)
    y = 0
    for r in rows:
        canvas.paste(r, (0, y))
        y += r.height + gap
    return canvas


def text(lines, width, f=None, pad=10):
    f = f or small
    h = pad * 2 + sum(f.getbbox(line or " ")[3] + 6 for line in lines)
    img = Image.new("RGB", (width, h), BG)
    d, y = ImageDraw.Draw(img), pad
    for line in lines:
        d.text((pad, y), line, fill=(225, 225, 225), font=f)
        y += f.getbbox(line or " ")[3] + 6
    return img


def labelled(img, label):
    return stack([text([label], img.width, small, 4), img], 0)


def line(d, points, box, zoom, color, width=3):
    d.line([((u - box[0]) * zoom, (v - box[1]) * zoom) for u, v in points], fill=color, width=width, joint="curve")


def save(img, name):
    img.save(dst / name)
    print("SHEET", dst / name, img.size)


scores = {"cameras": {}, "lines": {}}

# --- cameras ---------------------------------------------------------------------------------------------------------------
tiles = []
for tag in ("front", "rear", "side", "hero"):
    cam, box = cams[tag], cams[tag]["box"]
    zoom = 4 if tag != "hero" else 4 * 430 / 720
    img = crop(box, zoom)
    d = ImageDraw.Draw(img)
    marks = views[tag]["joints"]
    drawn = dict(zip(marks, camsolve.project(cam, [world[tag][k] for k in marks])))
    for k, (u, v) in marks.items():
        a, b = ((u - box[0]) * zoom, (v - box[1]) * zoom), ((drawn[k][0] - box[0]) * zoom, (drawn[k][1] - box[1]) * zoom)
        d.line([a, b], fill=(255, 60, 60), width=2)
        d.ellipse((a[0] - 5, a[1] - 5, a[0] + 5, a[1] + 5), outline=(255, 230, 0), width=2)
        d.ellipse((b[0] - 3, b[1] - 3, b[0] + 3, b[1] + 3), fill=(0, 230, 255))
    h = views[tag]["ground"] - views[tag]["top"]
    note = [f"{tag}: {len(marks)} joints, rms {cam['rms']:.1f} px = {100 * cam['rms'] / h:.2f}% of the height",
            f"lens {cam['lens']:.0f} mm, azimuth {cam['azimuth']:.0f}, elevation {cam['elevation']:.0f}, {cam['distance']:.1f} m" + (f"; trunk alone {cam['trunk_rms']:.1f} px" if "trunk_rms" in cam else "")]
    scores["cameras"][tag] = {"rms_px": cam["rms"], "rms_pct": 100 * cam["rms"] / h, "lens": cam["lens"], "azimuth": cam["azimuth"], "elevation": cam["elevation"], "distance": cam["distance"], "joints": len(marks), **({"trunk_rms_px": cam["trunk_rms"]} if "trunk_rms" in cam else {})}
    tiles.append(stack([img, text(note, img.width)], 0))
head = text(["R-3 cameras. Yellow rings: the joints marked on the sheet. Cyan dots: the build's joints drawn by the camera solved for that view. Red: the miss.",
             "front, rear and side: the standing pose skel3d.three_view() triangulates from these three views, each camera square-on (camsolve 'square'). hero: the camera solved on the trunk's seven joints, lens by the whole figure; the arms are lifted onto their marks, the legs stand as in the elevations."], sum(t.width for t in tiles) + 24)
save(stack([head, row(tiles)]), "r3_camera.png")

# --- flow lines ------------------------------------------------------------------------------------------------------------
flow = spec["flow"]["lines"]
rows, table = [], []
for tag in ("side", "front", "hero"):
    box = cams[tag]["box"]
    zoom = 4 if tag != "hero" else 4 * 430 / 720
    edges = json.loads((src / f"r3_edges_{tag}.json").read_text())
    segs = [e["seg"] for e in edges]
    h = views[tag]["ground"] - views[tag]["top"]
    a, b = crop(box, zoom), ours(tag, box, zoom)
    c = Image.new("RGB", b.size, (12, 12, 12))
    da, db, dc = ImageDraw.Draw(a), ImageDraw.Draw(b), ImageDraw.Draw(c)
    for s in segs:
        dc.line([((s[0] - box[0]) * zoom, (s[1] - box[1]) * zoom), ((s[2] - box[0]) * zoom, (s[3] - box[1]) * zoom)], fill=(0, 150, 170), width=1)
    for name, pts in flow[tag].items():
        got = fitshell.along(pts, segs, h)
        scores["lines"][f"{tag}.{name}"] = got
        star = "*" if tag == "side" and name in spec["flow"]["character"] else " "
        table.append(f"{star} {tag:5s} {name:11s} on {got['on']:.2f}   run {got['run']:.2f}   off {got['off']:.2f}%")
        color = (255, 40, 40) if star == "*" else (255, 170, 0)
        for d in (da, db, dc):
            line(d, pts, box, zoom, color)
    rows.append(row([labelled(a, f"{tag}: concept, traced lines"), labelled(b, "ours at the solved camera, the same lines"), labelled(c, "our built edges (creases, contours) and the lines")]))
mean = float(np.mean([v["on"] for v in scores["lines"].values()]))
char = float(np.mean([scores["lines"][f"side.{n}"]["on"] for n in spec["flow"]["character"]]))
scores["lines_mean_on"], scores["character_on"] = mean, char
tbl = text(["R-3 flow lines against built edges (fitshell.along): on = share of the line with a built edge within 1% of the height running within 20 degrees of it;",
            "run = longest unbroken share; off = mean distance to such an edge, % of the height, capped at 5. * = the character line.", ""] + table +
           ["", f"mean on, all lines {mean:.2f}; the character line (side spine, prow_front) {char:.2f}"], 900, small)
flow_sheet = row([stack([row([rows[0], rows[1]]), tbl]), rows[2]])
save(flow_sheet, "r3_flowlines.png")

# --- hero and rear, whole ---------------------------------------------------------------------------------------------------
hb, rb = cams["hero"]["box"], cams["rear"]["box"]
zh = 1500 / (hb[3] - hb[1])
zr = 1500 / (rb[3] - rb[1])
save(row([labelled(crop(hb, zh), "concept, hero view"), labelled(ours("hero", hb, zh), "ours, the hero camera (trunk-solved)"), labelled(crop(rb, zr), "concept, rear view"), labelled(ours("rear", rb, zr), "ours, the rear camera")]), "r3_vs_concept.png")

# --- the character line, close --------------------------------------------------------------------------------------------
box, zoom = [870, 20, 1005, 205], 7
edges = json.loads((src / "r3_edges_side.json").read_text())
h = views["side"]["ground"] - views["side"]["top"]
a, b = crop(box, zoom), ours("side", box, zoom)
da, db = ImageDraw.Draw(a), ImageDraw.Draw(b)
notes = []
for name in spec["flow"]["character"]:
    pts = np.array(flow["side"][name], float)
    for e in edges:
        s = np.array(e["seg"], float)
        m = (s[:2] + s[2:]) / 2
        ab, am = pts[1:] - pts[:-1], m - pts[:-1]
        t = np.clip((am * ab).sum(1) / (ab * ab).sum(1), 0, 1)
        if np.min(np.linalg.norm(am - t[:, None] * ab, axis=1)) < 0.012 * h:
            db.line([((s[0] - box[0]) * zoom, (s[1] - box[1]) * zoom), ((s[2] - box[0]) * zoom, (s[3] - box[1]) * zoom)], fill=(0, 230, 255), width=2)
    for d in (da, db):
        line(d, pts, box, zoom, (255, 40, 40), 3)
    got = scores["lines"][f"side.{name}"]
    notes.append(f"{name}: on {got['on']:.2f}, run {got['run']:.2f}, off {got['off']:.2f}% of the height")
save(stack([text(["R-3, the character line: the stooped run waist - neck - head (spine) and the prow's front hung ahead of it (prow_front). Side view, concept | ours at the solved side camera.",
                  "Red: the traced lines. Cyan: our built edges within 1.2% of the height of a line."] + notes, a.width + b.width + 8), row([a, b])]), "r3_character.png")

# --- components -------------------------------------------------------------------------------------------------------------
comp = spec["components"]
cells = []
for tag, box in comp["crops"].items():
    part = src / f"r3_part_{tag}.png"
    if not part.exists():
        continue
    c = crop(box, 520 / (box[3] - box[1]))
    p = Image.open(part).convert("RGB").resize((520, 520), Image.LANCZOS)
    cells.append(stack([text([comp["labels"][tag]], c.width + p.width + 8, small, 4), row([c, p])], 0))
grid = [row(cells[i:i + 3]) for i in range(0, len(cells), 3)]
save(stack([text(["R-3 components: the sheet's inset or region | the built component alone. An inset gives detail, not orientation: each part is rendered as it stands on the mech."], max(g.width for g in grid))] + grid), "r3_components.png")
(dst / "r3_scores.json").write_text(json.dumps(scores, indent=1), encoding="utf-8")
print("CAMERAS", {k: round(v["rms_px"], 1) for k, v in scores["cameras"].items()})
print("\n".join(table))
print(f"LINES mean on {mean:.2f}; character {char:.2f}")
