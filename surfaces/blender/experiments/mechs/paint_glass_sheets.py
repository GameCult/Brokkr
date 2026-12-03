"""The glass and marking sheets, from paint_bench.py's tiles and the mechs' close-ups (plain Python, PIL):

  catalog_glass.png      the cause of pale glass and its two cures; the GLASS presets on the bench hull with the
                         concept crops they answer; a numeral on a plate and on its mirror image, before and after
                         surface.decal's reversal; the Legibility knob.
  canopy_<mech>.png      per mech: the concept's canopy, the build as its track saved it, the build under this paint;
                         then the same pair at figure scale, and its number where it carries one.

python paint_glass_sheets.py    MECH_OUT holds bench/ and close/ and takes the sheets; MECH_CONCEPTS the concepts.
"""
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT, CONCEPTS = Path(os.environ["MECH_OUT"]), Path(os.environ["MECH_CONCEPTS"])
BENCH, CLOSE = OUT / "bench", OUT / "close"
BG, INK, DIM = (24, 25, 27), (228, 228, 222), (150, 152, 150)
W, H, PAD, CAP = 560, 420, 10, 62


def font(size):
    try:
        return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


def fit(im, w, h):
    k = min(w / im.width, h / im.height)
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    cell = Image.new("RGB", (w, h), BG)
    cell.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
    return cell


def concept(sheet, box):
    im = Image.open(CONCEPTS / sheet).convert("RGB")
    k = im.width / 1024
    return im.crop(tuple(round(v * k) for v in box))


def tile(source, title, note="", w=W, h=H):
    """An image (a path or an Image) over its name and a note of two lines at most."""
    im = source if isinstance(source, Image.Image) else (Image.open(source).convert("RGB") if Path(source).exists() else None)
    cell = Image.new("RGB", (w, h + CAP), BG)
    if im is None:
        ImageDraw.Draw(cell).text((10, 10), f"missing {Path(source).name}", fill=(255, 120, 120), font=font(16))
    else:
        cell.paste(fit(im, w, h), (0, 0))
    d = ImageDraw.Draw(cell)
    d.text((6, h + 4), title, fill=INK, font=font(17))
    for k, line in enumerate(note.split("\n")[:2]):
        d.text((6, h + 25 + 17 * k), line, fill=DIM, font=font(14))
    return cell


def sheet(path, title, rows):
    """rows: [(heading, [tiles])]; the tiles of a row sit side by side at their own widths."""
    width = max(sum(t.width + PAD for t in tiles) for _, tiles in rows) + PAD
    height = 56 + sum(34 + max(t.height for t in tiles) + PAD for _, tiles in rows)
    out = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(out)
    d.text((PAD, 12), title, fill=INK, font=font(28))
    y = 56
    for heading, tiles in rows:
        d.text((PAD, y + 4), heading, fill=INK, font=font(20))
        y += 34
        x = PAD
        for t in tiles:
            out.paste(t, (x, y))
            x += t.width + PAD
        y += max(t.height for t in tiles) + PAD
    out.save(path)
    print("SHEET", path, out.size)


CANOPY = {"wyvern": ("35.webp", (830, 0, 1024, 130)), "raptor": ("38.webp", (745, 0, 1024, 164)), "manticore": ("39.webp", (330, 395, 500, 520))}

sheet(OUT / "catalog_glass.png", "paint.py: glass, and markings on mirrored plates", [
    ("Why glass rendered pale: mechlib's \"glass\" (roughness 0.04, full coat) under stage_field. The pane mirrors the key light, an area light half the sky across.", [
        tile(BENCH / "cause_asbuilt.png", "as built", "the canopy and the brow pane mirror the key"),
        tile(BENCH / "cause_key_hidden.png", "key hidden from glossy rays", "the same glass; WYVERN's pane fell 0.236 to 0.061"),
        tile(BENCH / "cause_world_only.png", "world alone", "no lamps: 0.037 on WYVERN's pane"),
        tile(BENCH / "cause_painted.png", "paint.glass(\"smoked\")", "Reflect 0: the reflection painted, any stage"),
        tile(BENCH / "cause_shielded.png", "glass(reflect=1) + paint.shield()", "Cycles' reflections, the glass light-linked\nout of the area lights"),
    ]),
    ("paint.GLASS presets: apply(preset, glass=..., lens=...); a glass object under lens_below (0.3 m) across takes the lens", [
        tile(BENCH / "glass_smoked.png", "smoked", "near-black panes: RAPTOR's recessed cockpit"),
        tile(BENCH / "glass_amber.png", "amber  (optic: lens_amber)", "tint, interior_color: WYVERN's canopy"),
        tile(BENCH / "glass_faceted.png", "faceted", "facets=3.5 a metre, facet_tilt=0.12, mullion=0.022\nfor a dome built with no frames of its own"),
        tile(BENCH / "lens.png", "lens", "a coated optic: sky_color, interior_color", w=420),
        tile(BENCH / "lens_amber.png", "lens_amber", "a laser's or lamp's optic", w=420),
    ]),
    ("The concepts' glass", [
        tile(concept(*CANOPY["wyvern"]), "WYVERN, 35.webp", "COCKPIT & SENSOR CANOPY: dark amber dome"),
        tile(concept(*CANOPY["raptor"]), "RAPTOR, 38.webp", "RECESSED COCKPIT: black panes in a lattice"),
        tile(concept(*CANOPY["manticore"]), "MANTICORE, 39.webp", "hero view: dark panes, a pale sky on them"),
    ]),
    ("Markings: surface.numeral on a plate (left) and on the same plate instanced at a negative scale (right); the Legibility input", [
        tile(BENCH / "mark_before.png", "before", "the mirrored plate reads backwards", w=720, h=360),
        tile(BENCH / "mark_after.png", "after: paint.mirrored() in surface.decal", "the decal's own x reversed where the chain\nof frames reverses handedness; paint_test.py", w=720, h=360),
        tile(BENCH / "legible.png", "legibility = 0, 0.4, 0.75, 1.5  (breaker)", "0 is the first pass's paint; presets carry 0.75 to 0.9", w=1152, h=360),
    ]),
])

EXTRA = {"wyvern": [("number", "the wing's 03", "wings.stencil_digits in a mirrored Build (before);\nsurface.numeral on the section's skin (after)")],
         "raptor": [("number", "the cheek's 27", "breaker's mark: cover 0.19, no Legibility (before);\ncover 0.3, Legibility 0.75 (after)")], "manticore": []}
GLASS_USED = {"wyvern": "glass=\"amber\"", "raptor": "glass=\"smoked\" (default)", "manticore": "glass=\"smoked\" (default)"}
for mech, (page, box) in CANOPY.items():
    rows = [("The canopy, close", [tile(concept(page, box), f"concept, {page}", ""), tile(CLOSE / f"{mech}_canopy_before.png", "before", "as the track saved it"),
                                   tile(CLOSE / f"{mech}_canopy_after.png", "after", f"paint.apply(..., {GLASS_USED[mech]})")]),
            ("At figure scale", [tile(CLOSE / f"{mech}_figure_before.png", "before", "", w=840, h=630), tile(CLOSE / f"{mech}_figure_after.png", "after", "", w=840, h=630)])]
    for stem, name, note in EXTRA[mech]:
        rows.append((name, [tile(CLOSE / f"{mech}_{stem}_before.png", "before", note.split("\n")[0]), tile(CLOSE / f"{mech}_{stem}_after.png", "after", note.split("\n")[1])]))
    sheet(OUT / f"canopy_{mech}.png", f"{mech.upper()}: glass before and after paint.py's MechGlass", rows)
