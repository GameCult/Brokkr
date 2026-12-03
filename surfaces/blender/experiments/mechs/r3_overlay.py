"""R-3: a stage's previews beside the concept, for fitting rounds. Plain Python (Pillow, numpy); no Blender.
python r3_overlay.py <stage> [views...] writes MECH_OUT/compare/r3_<stage>_overlay.png: per view, the concept's
box | ours at the kept camera | ours' outline (cyan) over the concept, with the traced lines (red)."""
import json, os, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

here = Path(__file__).resolve().parent
spec = json.loads((here / "concepts.json").read_text(encoding="utf-8"))["r3"]
cams = {k: v for k, v in json.loads((here / "r3_cameras.json").read_text(encoding="utf-8")).items() if not k.startswith("_")}
root = Path(os.environ["MECH_OUT"])
sheet = Image.open(Path(os.environ["MECH_CONCEPTS"]) / spec["sheet"]).convert("RGB")
stage = sys.argv[1]
views = sys.argv[2:] or ["hero", "front", "side", "rear"]
tiles = []
for tag in views:
    p = root / "r3" / f"{stage}_{tag}.png"
    if not p.exists():
        continue
    ours = Image.open(p).convert("RGBA")
    box = cams[tag]["box"]
    concept = sheet.crop(tuple(box)).resize(ours.size, Image.LANCZOS)
    k = ours.width / (box[2] - box[0])
    flat = Image.new("RGB", ours.size, (150, 152, 156))
    flat.paste(ours, (0, 0), ours)
    alpha = ours.split()[3].point(lambda v: 255 if v > 40 else 0)
    edge = alpha.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.MaxFilter(3))
    over = concept.copy()
    over.paste((0, 235, 255), (0, 0), edge)
    d = ImageDraw.Draw(over)
    for name, pts in spec["flow"]["lines"].get(tag, {}).items():
        d.line([((u - box[0]) * k, (v - box[1]) * k) for u, v in pts], fill=(255, 50, 50), width=2)
    tile = Image.new("RGB", (ours.width * 3 + 16, ours.height), (24, 24, 24))
    for i, im in enumerate((concept, flat, over)):
        tile.paste(im, (i * (ours.width + 8), 0))
    tiles.append(tile)
h = max(t.height for t in tiles)
tiles = [t.resize((round(t.width * h / t.height), h), Image.LANCZOS) for t in tiles]
out = Image.new("RGB", (sum(t.width for t in tiles) + 12 * (len(tiles) - 1), h), (24, 24, 24))
x = 0
for t in tiles:
    out.paste(t, (x, 0))
    x += t.width + 12
dst = root / "compare"
dst.mkdir(parents=True, exist_ok=True)
out.save(dst / f"r3_{stage}_overlay.png")
print("OVERLAY", dst / f"r3_{stage}_overlay.png", out.size)
