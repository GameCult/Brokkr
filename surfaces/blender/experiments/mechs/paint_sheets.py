"""The paint track's two sheets, from paint_render.py's renders (plain Python, PIL):

  paint_compare.png    per mech: the concept's hero view, the build in its old paint, the build after paint.apply()
  paint_variants.png   the presets, each on the MCR-3 from chest to knee (paint_render.py under PAINT_VARIANTS)
  paint_closeups.png   per mech, chest, knee and foot: the concept's inset, the concept's hero view cropped to the
                       part, the old paint cropped the same, the new paint rendered at that crop

python paint_sheets.py     MECH_OUT holds the renders and takes the sheets; MECH_CONCEPTS holds the concept sheets.
"""
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT, CONCEPTS = Path(os.environ["MECH_OUT"]), Path(os.environ["MECH_CONCEPTS"])
# stem, title, concept sheet, the hero view's box on it, the old hero render, {part: (inset box, hero crop box)}
MECHS = (
    ("seraph", "SERAPH (30.webp), preset seraph", "30.webp", (0, 0, 700, 810), os.environ["PAINT_OLD_SERAPH"],
     {"chest": ((703, 453, 857, 598), (200, 90, 520, 300)), "knee": ((436, 815, 598, 998), (400, 330, 600, 530)), "foot": ((606, 815, 818, 998), (400, 620, 660, 810))}),
    ("mcr3", "MCR-3 (25.webp), preset mcr3", "25.webp", (40, 0, 500, 600), os.environ["PAINT_OLD_MCR3"],
     {"chest": ((5, 607, 203, 798), (200, 60, 400, 220)), "knee": ((208, 805, 363, 1010), (290, 310, 430, 450)), "foot": ((369, 805, 543, 1010), (280, 490, 480, 590))}),
)
BG, INK = (24, 25, 27), (225, 225, 220)


def font(size):
    try:
        return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


def fit(im, w, h):
    """im scaled to fit w x h, centred on the background."""
    k = min(w / im.width, h / im.height)
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    cell = Image.new("RGB", (w, h), BG)
    cell.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
    return cell


def grid(rows, cell, heads, path, pad=10, head=34):
    """rows: [(row label, [images])]; heads: the column titles."""
    w, h = cell
    cols = len(heads)
    sheet = Image.new("RGB", (pad + cols * (w + pad), head + len(rows) * (h + pad + 26) + pad), BG)
    d = ImageDraw.Draw(sheet)
    for c, t in enumerate(heads):
        d.text((pad + c * (w + pad), 8), t, INK, font(20))
    for r, (label, ims) in enumerate(rows):
        y = head + r * (h + pad + 26)
        d.text((pad, y + 2), label, INK, font(17))
        for c, im in enumerate(ims):
            sheet.paste(fit(im, w, h), (pad + c * (w + pad), y + 24))
    sheet.save(path)
    print("WROTE", path, sheet.size)


compare, close = [], []
for stem, title, sheet_name, box, old_path, parts in MECHS:
    concept = Image.open(CONCEPTS / sheet_name).convert("RGB")
    old, new = Image.open(old_path).convert("RGB"), Image.open(OUT / f"{stem}_new.png").convert("RGB")
    compare.append((title, [concept.crop(box), old, new]))
    k = old.width / (box[2] - box[0])
    for part, (inset, crop) in parts.items():
        local = [round((crop[i] - box[i % 2]) * k) for i in range(4)]
        close.append((f"{title}: {part}", [concept.crop(inset), concept.crop(crop), old.crop(local), Image.open(OUT / f"{stem}_new_{part}.png").convert("RGB")]))
grid(compare, (760, 900), ("concept, hero view", "old paint (the build as its track rendered it)", "new paint: paint.apply()"), OUT / "paint_compare.png")
grid(close, (560, 440), ("concept inset", "concept hero, cropped", "old paint, same crop", "new paint, rendered at the crop"), OUT / "paint_closeups.png")
variants = sorted(OUT.glob("mcr3_variant_*.png"))
if variants:
    order = ["seraph", "kestrel", "paladin", "mcr3", "breaker"]
    variants.sort(key=lambda f: order.index(f.stem.split("_variant_")[1]))
    grid([("paint.apply(preset) on the MCR-3 build, cleanest to most worn", [Image.open(f).convert("RGB") for f in variants])], (460, 740), [f.stem.split("_variant_")[1] for f in variants], OUT / "paint_variants.png")
