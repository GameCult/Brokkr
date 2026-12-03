"""The minimal-cage comparison sheet. Plain Python (Pillow), no Blender.
usage: python mincage_compare.py <base MECH_OUT> <new MECH_OUT> <out.png> <captions.json>
A row per part (thigh front plate, knee cap): the concept's crop of the sheet (concepts.json "components", the sheet
from MECH_CONCEPTS) | the part as built at f6c58f3 (part_bench.py under <base>) | the part as built now (<new>) | the
new shell alone under its cage (part_bench.py MECH_CAGE_WIRE: cage edges dark, creased edges red, poles yellow).
captions.json: {part: text}, drawn under the row: the cage's counts and the earlier part's evaluated face count."""
import json, os, sys, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

base, new, out, captions = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), json.loads(Path(sys.argv[4]).read_text(encoding="utf-8"))
assert out.is_absolute()
spec = json.loads((Path(__file__).resolve().parent / "concepts.json").read_text(encoding="utf-8"))["seraph"]
sheet = Image.open(Path(os.environ["MECH_CONCEPTS"]) / spec["sheet"]).convert("RGB")
k = sheet.width / spec["components"]["unit"]
CELL, PAD, TEXT = 520, 12, 96
ROWS = (("thigh", "plate"), ("knee", "cap"))
HEADS = ("concept", "f6c58f3", "free cage", "cage over its limit: creases red, poles yellow")
try:
    font = ImageFont.truetype("arial.ttf", 17)
except OSError:
    font = ImageFont.load_default()
page = Image.new("RGB", (4 * CELL + 5 * PAD, 34 + len(ROWS) * (CELL + TEXT + PAD)), "white")
draw = ImageDraw.Draw(page)
for c, head in enumerate(HEADS):
    draw.text((PAD + c * (CELL + PAD), 8), head, fill="black", font=font)
for r, (part, shell) in enumerate(ROWS):
    y = 34 + r * (CELL + TEXT + PAD)
    crop = sheet.crop(tuple(int(v * k) for v in spec["components"]["crops"][part]))
    cells = [crop] + [Image.open(p).convert("RGB") for p in (base / "seraph" / "parts" / f"{part}.png", new / "seraph" / "parts" / f"{part}.png", new / "seraph" / "parts" / f"{part}_wire_{shell}.png")]
    for c, cell in enumerate(cells):
        cell.thumbnail((CELL, CELL))
        page.paste(cell, (PAD + c * (CELL + PAD) + (CELL - cell.width) // 2, y + (CELL - cell.height) // 2))
    draw.multiline_text((PAD, y + CELL + 6), "\n".join(textwrap.wrap(captions[part], 230)), fill="black", font=font, spacing=4)
page.save(out)
print("WROTE", out)
