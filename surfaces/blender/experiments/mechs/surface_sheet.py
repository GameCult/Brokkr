"""The surface library's contact sheets. Plain Python (Pillow), no Blender.
Reads MECH_OUT/surface/parts.json and parts/<part>_<k>.png (surface_bench.py), MECH_OUT/surface/seraph/*.png
(surface_seraph.py) and the concept sheets from MECH_CONCEPTS. Writes, under MECH_OUT:
  catalog_surface.png        a row a part: its name, family and source, its three parameter variants each built alone
                             on the swatch shell, and the concept crop it was built to
  before_after_surface.png   SERAPH's pauldron shells bare, the same shells fully detailed, and the concept crop;
                             under it the same for the chest shells"""
import json, os, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

out = Path(os.environ["MECH_OUT"])
assert out.is_absolute()
concepts = Path(os.environ["MECH_CONCEPTS"])
BG, FG, DIM = (22, 22, 22), (230, 230, 225), (150, 150, 145)


def font(size, bold=False):
    try:
        return ImageFont.truetype("arialbd.ttf" if bold else "arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


FAMILY = {"cut-in (cut_many)": ["panel_line", "inset", "hatch", "vent_slots", "louvre_bank", "grille", "radiator_bank", "access_port", "sensor_window"],
          "fasteners and fittings": ["bolt_row", "rivet_row", "lifting_eye", "grab_handle", "armour_clip", "edge_trim"],
          "markings and wear": ["numeral", "emblem", "edge_dings", "scratches", "paint"]}
CROPS = {  # part: (sheet, box in the sheet's 1024 px)
    "panel_line": ("30.webp", (505, 55, 645, 175)), "inset": ("30.webp", (318, 88, 408, 148)), "hatch": ("30.webp", (735, 535, 830, 600)),
    "vent_slots": ("30.webp", (555, 90, 650, 170)), "louvre_bank": ("30.webp", (866, 622, 1016, 790)), "grille": ("24.webp", (256, 590, 508, 752)),
    "radiator_bank": ("30.webp", (6, 816, 226, 1000)), "access_port": ("24.webp", (60, 800, 250, 960)), "sensor_window": ("24.webp", (0, 588, 250, 752)),
    "bolt_row": ("24.webp", (480, 30, 650, 150)), "rivet_row": ("24.webp", (170, 330, 340, 480)), "lifting_eye": ("24.webp", (760, 792, 1020, 880)),
    "grab_handle": ("24.webp", (300, 5, 540, 90)), "armour_clip": ("30.webp", (540, 200, 670, 330)), "edge_trim": ("30.webp", (437, 816, 598, 1000)),
    "numeral": ("24.webp", (490, 40, 640, 120)), "emblem": ("30.webp", (8, 165, 78, 232)), "edge_dings": ("30.webp", (585, 225, 705, 335)),
    "scratches": ("24.webp", (300, 120, 520, 260)), "paint": ("30.webp", (300, 100, 440, 200)),
}
EXTRA = {"radiator_bank": ("24.webp", (757, 792, 1022, 990)), "numeral": ("30.webp", (285, 150, 375, 205)), "paint": ("24.webp", (300, 130, 440, 230))}
sheets = {}


def crop(spec, w, h):
    name, box = spec
    if name not in sheets:
        sheets[name] = Image.open(concepts / name).convert("RGB")
    img = sheets[name].crop(box)
    k = min(w / img.width, h / img.height)
    return img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)


def catalog():
    index = json.loads((out / "surface" / "parts.json").read_text(encoding="utf-8"))
    tw, th, text_w, crop_w, pad = 420, 350, 430, 420, 10
    width = text_w + 3 * (tw + pad) + crop_w + 2 * pad
    rows = [(family, name) for family, names in FAMILY.items() for name in names if name in index]
    head = 86
    sheet = Image.new("RGB", (width, head + len(rows) * (th + 34 + pad) + pad), BG)
    draw = ImageDraw.Draw(sheet)
    draw.text((pad, 12), "surface.py: detail on and in brokkr_kitbash.shell plates", font=font(30, True), fill=FG)
    draw.text((pad, 52), f"{len(rows) - 1} parts and a paint; each variant built alone on the swatch shell (two facets, three creases, curved between) and placed by rays or by along(); concept crops: SERAPH 30.webp, BREAKER 24.webp",
              font=font(17), fill=DIM)
    y = head
    for family, name in rows:
        entry = index[name]
        draw.text((pad, y + 4), name, font=font(28, True), fill=FG)
        draw.text((pad, y + 40), family, font=font(16), fill=(200, 170, 90))
        for k, line in enumerate(textwrap.wrap(entry["doc"], 50)[:13]):
            draw.text((pad, y + 68 + 21 * k), line, font=font(15), fill=DIM)
        for k, label in enumerate(entry["variants"]):
            path = out / "surface" / "parts" / f"{name}_{k}.png"
            x = text_w + k * (tw + pad)
            if path.exists():
                sheet.paste(Image.open(path).convert("RGB").resize((tw, th), Image.LANCZOS), (x, y))
            draw.text((x + 4, y + th + 6), label, font=font(16), fill=FG)
        x = text_w + 3 * (tw + pad)
        if name in CROPS:
            both = [CROPS[name]] + ([EXTRA[name]] if name in EXTRA else [])
            cx = x
            for spec in both:
                img = crop(spec, (crop_w - pad * (len(both) - 1)) // len(both), th)
                sheet.paste(img, (cx, y))
                cx += img.width + pad
            draw.text((x + 4, y + th + 6), "concept: " + ", ".join(s[0] for s in both), font=font(16), fill=DIM)
        y += th + 34 + pad
    sheet.save(out / "catalog_surface.png")
    print("WROTE", out / "catalog_surface.png", sheet.size)


def before_after():
    size, pad, head = 900, 12, 70
    rows = [("pauldron", ("30.webp", (440, 20, 700, 330)), "SHOULDER PAULDRON"), ("chest", ("30.webp", (230, 60, 520, 330)), "CHEST PLATES")]
    sheet = Image.new("RGB", (3 * size + 4 * pad, head + len(rows) * (size + 44 + pad)), BG)
    draw = ImageDraw.Draw(sheet)
    draw.text((pad, 14), "SERAPH shells before and after the surface library", font=font(34, True), fill=FG)
    y = head
    for name, spec, title in rows:
        labels = (f"{title}: the brokkr_kitbash.shell plates alone, uncut, flat paint",
                  "the same shells: their cuts, then surface.py's cut-ins, fittings, markings, wear and paint, placed by rays and along()",
                  "concept 30.webp (the inset gives detail, not the view)")
        for k, state in enumerate(("bare", "detailed")):
            path = out / "surface" / "seraph" / f"{name}_{state}.png"
            if path.exists():
                sheet.paste(Image.open(path).convert("RGB").resize((size, size), Image.LANCZOS), (pad + k * (size + pad), y))
        img = crop(spec, size, size)
        sheet.paste(img, (pad + 2 * (size + pad) + (size - img.width) // 2, y + (size - img.height) // 2))
        for k, label in enumerate(labels):
            draw.text((pad + k * (size + pad) + 4, y + size + 8), label, font=font(16), fill=FG if k < 2 else DIM)
        y += size + 44 + pad
    sheet.save(out / "before_after_surface.png")
    print("WROTE", out / "before_after_surface.png", sheet.size)


if __name__ == "__main__":
    catalog()
    before_after()
