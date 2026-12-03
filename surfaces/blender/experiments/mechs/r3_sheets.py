"""R-3's comparison sheets, second pass. Plain Python (Pillow, numpy); no Blender. Reads concepts.json "r3", the kept
cameras (r3_cameras.json), the concept from MECH_CONCEPTS and what r3.py wrote to MECH_OUT/r3 (every stage, both
poses). Writes, under MECH_OUT/compare/:

  r3_camera.png       each of the four views with its marked joints (yellow) and the skeleton's joints drawn by that
                      view's kept camera (cyan); the hero's legs are the stride rolled on the kit joints
  r3_character.png    the character form alone (R3_STAGE=line: the prow and the lower hull) beside the concept at
                      the hero, side and front cameras, the traced character lines (red) and the mass's own face
                      edges projected (cyan), and each line's score against those edges
  r3_mass.png         the three masses alone against the hero, front, side and rear views: the weight check
  r3_flowlines.png    per view: the concept with its traced flow lines | our render with the same lines | the
                      build's edges (mechlib.built_edges) and the lines; each line's score (fitshell.along)
  r3_vs_concept.png   concept hero | ours at the hero camera | concept rear | ours at the rear camera
  r3_vs_first.png     hero: concept | the first pass (R3_FIRST, its out/r3) | this pass
  r3_components.png   each inset or region of the sheet beside that component rendered alone
  r3_scores.json      the cameras' errors and every line's score

A line's score is fitshell.along's: `on`, the share of the traced line with an edge within 1% of the figure's height
running within 20 degrees of it; `run`, the longest unbroken such stretch; `off`, the mean distance, % of height."""
import json, os, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import camsolve
import fitshell
import r3_form as RF
import r3_pose

here = Path(__file__).resolve().parent
spec = json.loads((here / "concepts.json").read_text(encoding="utf-8"))["r3"]
root = Path(os.environ["MECH_OUT"])
assert root.is_absolute()
src, dst = root / "r3", root / "compare"
dst.mkdir(parents=True, exist_ok=True)
sheet = Image.open(Path(os.environ["MECH_CONCEPTS"]) / spec["sheet"]).convert("RGB")
views = spec["skeleton"]["views"]
cams = r3_pose.cameras()
poses = {"hero": json.loads((src / "joints_hero.json").read_text()), "stand": json.loads((src / "joints_stand.json").read_text())}
world = {"hero": poses["hero"]["world"], **{t: poses["stand"]["world"] for t in ("front", "rear", "side")}}
try:
    font, small = ImageFont.truetype("arial.ttf", 22), ImageFont.truetype("arial.ttf", 16)
except OSError:
    font = small = ImageFont.load_default()
BG = (24, 24, 24)
ZOOM = {"hero": 4 * 430 / 720, "front": 4, "side": 4, "rear": 4}


def crop(box, zoom):
    return sheet.crop(tuple(int(v) for v in box)).resize((round((box[2] - box[0]) * zoom), round((box[3] - box[1]) * zoom)), Image.LANCZOS)


def ours(name, tag, box, zoom, back=(150, 152, 156)):
    """Our picture `name` of a view (the whole of the view's box), cut to `box` (sheet pixels) at `zoom`."""
    img = Image.open(src / name)
    if img.mode == "RGBA":
        flat = Image.new("RGB", img.size, back)
        flat.paste(img, (0, 0), img)
        img = flat
    img = img.convert("RGB")
    full = cams[tag]["box"]
    k = img.width / (full[2] - full[0])
    cut = img.crop((round((box[0] - full[0]) * k), round((box[1] - full[1]) * k), round((box[2] - full[0]) * k), round((box[3] - full[1]) * k)))
    return cut.resize((round((box[2] - box[0]) * zoom), round((box[3] - box[1]) * zoom)), Image.LANCZOS)


def outline(name, tag, box, zoom):
    img = Image.open(src / name).convert("RGBA")
    full = cams[tag]["box"]
    k = img.width / (full[2] - full[0])
    a = img.split()[3].crop((round((box[0] - full[0]) * k), round((box[1] - full[1]) * k), round((box[2] - full[0]) * k), round((box[3] - full[1]) * k)))
    a = a.resize((round((box[2] - box[0]) * zoom), round((box[3] - box[1]) * zoom)), Image.LANCZOS).point(lambda v: 255 if v > 60 else 0)
    return a.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.MaxFilter(3))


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
    img.convert("RGB").resize((img.width // 2, img.height // 2), Image.LANCZOS).save(dst / name.replace(".png", "_small.jpg"), quality=88)
    print("SHEET", dst / name, img.size)


scores = {"cameras": {}, "lines": {}, "character": {}, "stride": poses["hero"]["stride"]}

# --- cameras ---------------------------------------------------------------------------------------------------------------
tiles = []
for tag in ("front", "rear", "side", "hero"):
    cam, box, zoom = cams[tag], cams[tag]["box"], ZOOM[tag]
    img = crop(box, zoom)
    d = ImageDraw.Draw(img)
    marks = views[tag]["joints"]
    drawn = dict(zip(marks, camsolve.project(cam, [world[tag][k] for k in marks])))
    miss = []
    for k, (u, v) in marks.items():
        a, b = ((u - box[0]) * zoom, (v - box[1]) * zoom), ((drawn[k][0] - box[0]) * zoom, (drawn[k][1] - box[1]) * zoom)
        miss.append(np.hypot(drawn[k][0] - u, drawn[k][1] - v))
        d.line([a, b], fill=(255, 60, 60), width=2)
        d.ellipse((a[0] - 5, a[1] - 5, a[0] + 5, a[1] + 5), outline=(255, 230, 0), width=2)
        d.ellipse((b[0] - 3, b[1] - 3, b[0] + 3, b[1] + 3), fill=(0, 230, 255))
    h = views[tag]["ground"] - views[tag]["top"]
    rms = float(np.sqrt(np.mean(np.square(miss))))
    note = [f"{tag}: {len(marks)} joints, rms {rms:.1f} px = {100 * rms / h:.2f}% of the height", f"lens {cam['lens']:.0f} mm, azimuth {cam['azimuth']:.0f}, elevation {cam['elevation']:.0f}, {cam['distance']:.1f} m"]
    scores["cameras"][tag] = {"rms_px": rms, "rms_pct": 100 * rms / h, "lens": cam["lens"], "joints": len(marks)}
    tiles.append(stack([img, text(note, img.width)], 0))
st = poses["hero"]["stride"]
head = text(["R-3 cameras, kept from the first pass. Yellow rings: the joints marked on the sheet. Cyan dots: the skeleton's joints drawn by the camera kept for that view. Red: the miss.",
             "front, rear, side: the standing skeleton of kit joints. hero: the same tree rolled onto the stride (brokkr_kitbash.roll, every value inside its joint record's limits): "
             f"all 17 joints {st['rms_all']:.1f} px rms, {st['rms_standing']:.1f} with the legs standing as the first pass left them."], sum(t.width for t in tiles) + 24)
save(stack([head, row(tiles)]), "r3_camera.png")

# --- the character form ------------------------------------------------------------------------------------------------------
flow = spec["flow"]["lines"]
CHAR = {"hero": ("face_r", "face_l", "hull_side"), "side": ("prow_front",), "front": ("prow_r", "prow_l", "face_r", "face_l")}
trunk_at, pelvis_at = np.array(world["front"]["waist"]), (np.array(world["front"]["hip_l"]) + np.array(world["front"]["hip_r"])) / 2
edges3 = []
for table, order, origin, cols in ((RF.PROW, RF.ORDER, trunk_at, (0, 1, 2)), (RF.HULL, RF.HULL_ORDER, pelvis_at, (0, 1))):
    for col in cols:
        for side in (-1, 1):
            pts = np.array(RF.edge_lines(table, order, col, side)) + origin
            edges3 += [(a, b, col) for a, b in zip(pts[:-1], pts[1:])]
tiles, table_ = [], []
for tag in ("hero", "side", "front"):
    box = {"hero": [200, 60, 440, 400], "side": [880, 40, 1010, 230], "front": [520, 40, 660, 240]}[tag]
    zoom = {"hero": 3.0, "side": 5.0, "front": 5.0}[tag]
    stage = "hero" if tag == "hero" else "stand"
    a, b = crop(box, zoom), ours(f"line_{tag}.png", tag, box, zoom)
    da, db = ImageDraw.Draw(a), ImageDraw.Draw(b)
    segs = []
    for p, q, col in edges3:
        (u0, v0), (u1, v1) = camsolve.project(cams[tag], [p, q])
        segs.append([u0, v0, u1, v1])
        for d in (da, db):
            d.line([((u0 - box[0]) * zoom, (v0 - box[1]) * zoom), ((u1 - box[0]) * zoom, (v1 - box[1]) * zoom)], fill=(0, 230, 255), width=2)
    h = views[tag]["ground"] - views[tag]["top"]
    for name in CHAR[tag]:
        pts = flow[tag][name]
        got = fitshell.along(pts, segs, h)
        scores["character"][f"{tag}.{name}"] = got
        table_.append(f"{tag:5s} {name:11s} on {got['on']:.2f}   run {got['run']:.2f}   off {got['off']:.2f}%")
        for d in (da, db):
            line(d, pts, box, zoom, (255, 40, 40), 3)
    tiles.append(row([labelled(a, f"{tag}: concept"), labelled(b, "ours: the prow and the lower hull alone")]))
char = float(np.mean([v["on"] for v in scores["character"].values()]))
scores["character_on"] = char
note = text(["R-3, the character form: THE PROW. A deep keel hung before the stooped spine, its narrow face between two edges that converge from the horns down through the gap",
             "into the lower hull, breaking where the face changes its lean. Built first, as one closed faceted mass (r3_form.PROW) and the lower hull its lines run on into (HULL).",
             "Red: the lines traced on the sheet in the first pass. Cyan: the two masses' own edges (face, chamfer, side) projected by the kept cameras.",
             "Score: the traced line against those projected edges (fitshell.along).", ""] + table_ + ["", f"mean on: {char:.2f}"], 1500, small)
save(stack([note, row(tiles)]), "r3_character.png")

# --- the masses: the weight check --------------------------------------------------------------------------------------------
tiles = []
for tag in ("hero", "front", "side", "rear"):
    box, zoom = cams[tag]["box"], ZOOM[tag] * 0.8
    a, b = crop(box, zoom), ours(f"mass_{tag}.png", tag, box, zoom)
    over = a.copy()
    over.paste((0, 235, 255), (0, 0), outline(f"mass_{tag}.png", tag, box, zoom))
    tiles.append(row([labelled(a, f"{tag}: concept"), labelled(b, "the three masses"), labelled(over, "their outline on the concept")]))
save(stack([text(["R-3, mass first: the prow, the lower hull and the turret as closed solids, before any plate, at the four kept cameras (hero: the trunk does not move in the stride)."], 2400), row(tiles[:1] + tiles[2:3]), row(tiles[1:2] + tiles[3:])]), "r3_mass.png")

# --- flow lines ------------------------------------------------------------------------------------------------------------
rows, table = [], []
for tag in ("side", "front", "hero"):
    box, zoom = cams[tag]["box"], ZOOM[tag]
    edges = json.loads((src / f"edges_{tag}.json").read_text())
    segs = [e["seg"] for e in edges]
    h = views[tag]["ground"] - views[tag]["top"]
    a, b = crop(box, zoom), ours(f"full_{tag}.png", tag, box, zoom)
    c = Image.new("RGB", b.size, (12, 12, 12))
    da, db, dc = ImageDraw.Draw(a), ImageDraw.Draw(b), ImageDraw.Draw(c)
    for s in segs:
        dc.line([((s[0] - box[0]) * zoom, (s[1] - box[1]) * zoom), ((s[2] - box[0]) * zoom, (s[3] - box[1]) * zoom)], fill=(0, 150, 170), width=1)
    for name, pts in flow[tag].items():
        got = fitshell.along(pts, segs, h)
        scores["lines"][f"{tag}.{name}"] = got
        star = "*" if name in CHAR.get(tag, ()) else " "
        table.append(f"{star} {tag:5s} {name:11s} on {got['on']:.2f}   run {got['run']:.2f}   off {got['off']:.2f}%")
        for d in (da, db, dc):
            line(d, pts, box, zoom, (255, 40, 40) if star == "*" else (255, 170, 0))
    rows.append(row([labelled(a, f"{tag}: concept, traced lines"), labelled(b, "ours at the kept camera, the same lines"), labelled(c, "our built edges (creases, contours) and the lines")]))
mean = float(np.mean([v["on"] for v in scores["lines"].values()]))
scores["lines_mean_on"] = mean
tbl = text(["R-3 flow lines against built edges (fitshell.along): on = share of the line with a built edge within 1% of the height running within 20 degrees of it;",
            "run = longest unbroken share; off = mean distance to such an edge, % of the height, capped at 5. * = the prow's lines. The hero's limb lines are scored on the stride.", ""] + table +
           ["", f"mean on, all lines {mean:.2f}"], 900, small)
save(row([stack([row([rows[0], rows[1]]), tbl]), rows[2]]), "r3_flowlines.png")

# --- hero and rear, whole; and against the first pass ---------------------------------------------------------------------------
hb, rb = cams["hero"]["box"], cams["rear"]["box"]
zh, zr = 1500 / (hb[3] - hb[1]), 1500 / (rb[3] - rb[1])
save(row([labelled(crop(hb, zh), "concept, hero view"), labelled(ours("full_hero.png", "hero", hb, zh), "ours, the kept hero camera, the stride rolled on the kit joints"), labelled(crop(rb, zr), "concept, rear view"), labelled(ours("full_rear.png", "rear", rb, zr), "ours, the rear camera")]), "r3_vs_concept.png")
first = Path(os.environ.get("R3_FIRST", ""))
if first.is_absolute() and (first / "r3_hero.png").exists():
    old = Image.open(first / "r3_hero.png").convert("RGB")
    old = old.resize((round((hb[2] - hb[0]) * zh), round((hb[3] - hb[1]) * zh)), Image.LANCZOS)
    oldr = Image.open(first / "r3_rear.png").convert("RGB").resize((round((rb[2] - rb[0]) * zr), round((rb[3] - rb[1]) * zr)), Image.LANCZOS)
    save(stack([row([labelled(crop(hb, zh), "concept, hero view"), labelled(old, "first pass (nibu/fable-r3 f378c6b)"), labelled(ours("full_hero.png", "hero", hb, zh), "second pass")]),
                row([labelled(crop(rb, zr), "concept, rear view"), labelled(oldr, "first pass"), labelled(ours("full_rear.png", "rear", rb, zr), "second pass")])]), "r3_vs_first.png")

# --- components -------------------------------------------------------------------------------------------------------------
cells = []
for tag, (_, _, _, box, label) in RF.COMPONENTS.items():
    part = src / f"part_{tag}.png"
    if not part.exists():
        continue
    c = crop(box, 520 / (box[3] - box[1]))
    p = Image.open(part).convert("RGB").resize((520, 520), Image.LANCZOS)
    cells.append(stack([text([label], c.width + p.width + 8, small, 4), row([c, p])], 0))
grid = [row(cells[i:i + 3]) for i in range(0, len(cells), 3)]
save(stack([text(["R-3 components: the sheet's inset or region | the built component alone. An inset gives detail, not orientation: each part is rendered as it stands on the mech."], max(g.width for g in grid))] + grid), "r3_components.png")
(dst / "r3_scores.json").write_text(json.dumps(scores, indent=1), encoding="utf-8")
print("CAMERAS", {k: round(v["rms_px"], 1) for k, v in scores["cameras"].items()})
print("\n".join(table_))
print("\n".join(table))
print(f"LINES mean on {mean:.2f}; character form {char:.2f}")
