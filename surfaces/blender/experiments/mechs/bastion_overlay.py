"""python bastion_overlay.py <stage>: our build's silhouette at each kept camera drawn over the concept's view
(MECH_OUT/bastion/<stage>_<view>.png over images/36.webp), one strip: <stage>_overlay.png. Plain Python and Pillow."""
import json, os, sys
from pathlib import Path
from PIL import Image, ImageChops, ImageFilter

HERE = Path(__file__).resolve().parent
OUT = Path(os.environ["MECH_OUT"]) / "bastion"
SHEET = Image.open(Path(os.environ["MECH_CONCEPTS"]) / "36.webp").convert("RGB")
VIEWS = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["bastion"]["skeleton"]["views"]


def over(stage, tag, tint=(255, 60, 40)):
    ours = Image.open(OUT / f"{stage}_{tag}.png").convert("RGBA")
    box = VIEWS[tag]["box"]
    concept = SHEET.crop(box).resize(ours.size, Image.LANCZOS)
    alpha = ours.split()[3].point(lambda a: 255 if a > 96 else 0)
    edge = ImageChops.difference(alpha.filter(ImageFilter.MaxFilter(5)), alpha.filter(ImageFilter.MinFilter(3)))
    wash = Image.blend(concept, Image.new("RGB", ours.size, tint), 0.28)
    out = Image.composite(wash, concept, alpha)
    out.paste(Image.new("RGB", ours.size, (255, 255, 0)), mask=edge)
    return out


def strip(stage, tags=("hero", "front", "side", "rear", "top"), h=620):
    ims = [over(stage, t) for t in tags]
    ims = [im.resize((round(im.width * h / im.height), h), Image.LANCZOS) for im in ims]
    out = Image.new("RGB", (sum(im.width for im in ims) + 8 * (len(ims) - 1), h), (24, 24, 24))
    x = 0
    for im in ims:
        out.paste(im, (x, 0))
        x += im.width + 8
    return out


if __name__ == "__main__":
    stage = sys.argv[1]
    hero = over(stage, "hero")
    hero.save(OUT / f"{stage}_overlay_hero.png")
    strip(stage, ("front", "side", "rear", "top"), 600).save(OUT / f"{stage}_overlay.png")
    print(OUT / f"{stage}_overlay.png")
