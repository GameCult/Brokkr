"""The lineup card's caption. Plain Python (Pillow); no Blender.
usage: python lineup_card.py <mech dir>      reads card_raw.png and stats.json there, writes card.png; and, where
card_fit_raw.png is there, card_fit.png, its caption saying it is not to the lineup's scale.
The strip lies over the top 5% of the frame, above where a 10 m mech's head stands (lineup.RIG: ground at 10%, 10 m
at 95%): name, height in metres, mass class."""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

d = Path(sys.argv[1])
stats = json.loads((d / "stats.json").read_text(encoding="utf-8"))


def card(src, dst, note=""):
    img = Image.open(d / src).convert("RGB")
    w, h = img.size
    strip = round(h * 0.05)
    over = Image.new("RGB", (w, strip), (18, 18, 18))
    img.paste(Image.blend(img.crop((0, 0, w, strip)), over, 0.82), (0, 0))
    draw = ImageDraw.Draw(img)
    try:
        big, small = ImageFont.truetype("arialbd.ttf", round(strip * 0.58)), ImageFont.truetype("arial.ttf", round(strip * 0.46))
    except OSError:
        big = small = ImageFont.load_default()
    pad = round(strip * 0.3)
    draw.text((pad, strip / 2), stats["name"].upper(), fill=(238, 236, 226), font=big, anchor="lm")
    right = f"{stats['height_m']:.1f} m   |   {stats['mass_class'].upper()}" + note
    draw.text((w - pad, strip / 2), right, fill=(238, 236, 226), font=small, anchor="rm")
    img.save(d / dst)
    print("CARD", d / dst, img.size)


card("card_raw.png", "card.png")
if (d / "card_fit_raw.png").exists() and "fit_card" in stats:
    card("card_fit_raw.png", "card_fit.png", f"   |   FIT VIEW {stats['fit_card']['distance_m']:.0f} m")
