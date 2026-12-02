"""The weapons catalog's contact sheets. Plain Python (Pillow), no Blender.
usage: python weapons_sheet.py <WPN_OUT> <concept sheets dir>
Reads WPN_OUT/parts/index.json and the renders weapons_bench.py wrote beside it. Writes, under WPN_OUT:
  catalog_weapons.png          every weapon, a row each, by family: the concept crop | the part alone at size M on its
                               socket | each parameter sweep, labelled with its parameters
  catalog_weapons_sizes.png    every weapon's S, M and L variants side by side at one scale, with each class's extent
                               and socket bore
  catalog_<family>.png         the same rows, one family a sheet"""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

out, concepts = Path(sys.argv[1]), Path(sys.argv[2])
parts = out / "parts"
index = json.loads((parts / "index.json").read_text())
CELL, PAD, BG, INK, DIM = 360, 10, (22, 23, 25), (236, 236, 232), (150, 152, 150)
FAMILY = {"weapons_ballistic": "Ballistic cannons and autocannons", "weapons_rotary": "Rotary and multi-barrel", "weapons_missile": "Missile racks and battery boxes",
          "weapons_energy": "Energy emitters", "weapons_sensor": "Sensor pods and turrets", "weapons_forearm": "Forearm-integrated housings"}


def font(size, bold=False):
    try:
        return ImageFont.truetype("arialbd.ttf" if bold else "arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


F_H, F_N, F_S = font(34, True), font(22, True), font(16)
sheets = {}


def crop(record):
    if not record.get("sheet"):
        return None
    if record["sheet"] not in sheets:
        sheets[record["sheet"]] = Image.open(concepts / record["sheet"]).convert("RGB")
    sheet = sheets[record["sheet"]]
    k = sheet.width / 1024
    return sheet.crop(tuple(int(v * k) for v in record["crop"]))


def cell(img, caption, w=CELL, h=CELL, tag=None):
    canvas = Image.new("RGB", (w, h + 26), BG)
    if img is not None:
        img = img.convert("RGB")
        scale = min(w / img.width, h / img.height)
        img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)
        canvas.paste(img, ((w - img.width) // 2, (h - img.height) // 2))
    d = ImageDraw.Draw(canvas)
    d.text((6, h + 4), caption, fill=DIM, font=F_S)
    if tag:
        d.rectangle((0, 0, d.textlength(tag, font=F_S) + 12, 22), fill=(0, 0, 0))
        d.text((6, 2), tag, fill=INK, font=F_S)
    return canvas


def row(name, record):
    cells = [cell(crop(record), record["concept"][:44], tag="concept")]
    main = parts / f"{name}.png"
    cells.append(cell(Image.open(main) if main.exists() else None, "default, size M", tag="built"))
    for i, label in enumerate(record["sweeps"]):
        path = parts / f"{name}__{i}.png"
        cells.append(cell(Image.open(path) if path.exists() else None, label))
    w = sum(c.width for c in cells) + PAD * (len(cells) - 1)
    canvas = Image.new("RGB", (w, 34 + cells[0].height), BG)
    d = ImageDraw.Draw(canvas)
    d.text((0, 2), name, fill=INK, font=F_N)
    d.text((d.textlength(name, font=F_N) + 16, 8), f"{record['hardpoint']} hardpoint   |   {record.get('faces', '?')} faces   |   {record['concept']}", fill=DIM, font=F_S)
    x = 0
    for c in cells:
        canvas.paste(c, (x, 34))
        x += c.width + PAD
    return canvas


def stack(title, rows, width=None):
    width = width or max(r.width for r in rows)
    canvas = Image.new("RGB", (width + 2 * PAD, sum(r.height + PAD for r in rows) + 60), BG)
    ImageDraw.Draw(canvas).text((PAD, 10), title, fill=INK, font=F_H)
    y = 60
    for r in rows:
        canvas.paste(r, (PAD, y))
        y += r.height + PAD
    return canvas


by_family = {}
for name, record in index.items():
    by_family.setdefault(record["family"], []).append(row(name, record))
blocks = []
width = max(r.width for rows in by_family.values() for r in rows)
for family, title in FAMILY.items():
    if family in by_family:
        sheet = stack(f"{title}  ({len(by_family[family])})", by_family[family], width)
        sheet.save(out / f"catalog_{family}.png")
        blocks.append(sheet)
total = Image.new("RGB", (max(b.width for b in blocks), sum(b.height for b in blocks) + 70), BG)
ImageDraw.Draw(total).text((PAD, 14), f"Weapons and hardpoint housings: {len(index)} parts from the nine concept sheets, each on its hardpoint socket", fill=INK, font=F_H)
y = 70
for block in blocks:
    total.paste(block, (0, y))
    y += block.height
total.save(out / "catalog_weapons.png")

# the size-class sheet
cells, W, Hh = [], 760, 420
for name, record in index.items():
    path = parts / f"{name}__sizes.png"
    extent = record.get("extent", {})
    caption = "   ".join(f"{s}: {'x'.join(f'{v:.1f}' for v in extent[s])} m, bore {2 * record['socket_r'][s]:.2f}" for s in ("S", "M", "L") if s in extent)
    c = cell(Image.open(path) if path.exists() else None, caption, W, Hh, tag=f"{name}  ({record['hardpoint']})")
    cells.append(c)
cols = 3
rows = [cells[i:i + cols] for i in range(0, len(cells), cols)]
sheet = Image.new("RGB", (cols * (W + PAD) + PAD, len(rows) * (Hh + 26 + PAD) + 70), BG)
ImageDraw.Draw(sheet).text((PAD, 14), "Size classes: each weapon as S, M and L (left to right) at one scale, on its class's socket. Extent is width x length x height.", fill=INK, font=F_H)
for j, r in enumerate(rows):
    for i, c in enumerate(r):
        sheet.paste(c, (PAD + i * (W + PAD), 70 + j * (Hh + 26 + PAD)))
sheet.save(out / "catalog_weapons_sizes.png")
print("sheets", len(index), "weapons", total.size, sheet.size)
