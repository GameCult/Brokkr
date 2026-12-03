"""MANTICORE's comparison sheets, from manticore.py's renders (plain Python and Pillow, no Blender).

    python manticore_sheets.py [stage]

Writes under MECH_OUT/compare/: manticore_camera.png (each sheet's marks, red, and the build's joints through the
solved camera, cyan), manticore_vs_concept.png (39's hero, 40's side and front, each beside its render at the
solved camera, the build's silhouette outlined on the concept), manticore_character.png (the tail: 39's and 40's
tails beside the built one), manticore_tail.png (the tail's range: stowed, raised, aimed), manticore_components.png
(four turns)."""
import json
import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(os.environ["MECH_OUT"])
IMG = Path(os.environ["MECH_CONCEPTS"])
STAGE = sys.argv[1] if len(sys.argv) > 1 else "full"
M = OUT / "manticore"
C = OUT / "compare"
C.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import manticore_form as MF  # noqa: E402

try:
    FONT = ImageFont.truetype("arial.ttf", 22)
    SMALL = ImageFont.truetype("arial.ttf", 16)
except OSError:
    FONT = SMALL = ImageFont.load_default()


def sheet(name):
    return Image.open(IMG / name).convert("RGB")


def label(im, text, at=(8, 6)):
    d = ImageDraw.Draw(im)
    d.rectangle([at[0] - 4, at[1] - 2, at[0] + 10 + 11 * len(text), at[1] + 26], fill=(0, 0, 0))
    d.text(at, text, fill=(255, 255, 255), font=FONT)
    return im


def fit(im, h):
    return im.resize((max(1, round(im.width * h / im.height)), h), Image.LANCZOS)


def row(ims, h, gap=8, bg=(24, 24, 24)):
    ims = [fit(i, h) for i in ims]
    out = Image.new("RGB", (sum(i.width for i in ims) + gap * (len(ims) - 1), h), bg)
    x = 0
    for i in ims:
        out.paste(i, (x, 0))
        x += i.width + gap
    return out


def column(ims, gap=8, bg=(24, 24, 24)):
    w = max(i.width for i in ims)
    out = Image.new("RGB", (w, sum(i.height for i in ims) + gap * (len(ims) - 1)), bg)
    y = 0
    for i in ims:
        out.paste(i, (0, y))
        y += i.height + gap
    return out


def outline(concept, sil, box, color=(0, 255, 255)):
    """The build's silhouette (a render of the view's box) drawn as a line on the concept crop."""
    crop = concept.crop(box)
    a = sil.split()[-1].resize(crop.size, Image.LANCZOS).point(lambda v: 255 if v > 100 else 0)
    edge = a.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.MaxFilter(3))
    over = crop.copy()
    over.paste(Image.new("RGB", crop.size, color), (0, 0), edge)
    return over


cams = json.loads((M / "manticore_cameras.json").read_text())
views = cams["views"]

# camera sheet
panels = []
for view, mk in MF.MARKS.items():
    if view not in views:
        continue
    cam = views[view]
    box = mk["box"]
    im = sheet(mk["sheet"]).crop(box)
    k = 900 / im.height
    im = im.resize((round(im.width * k), 900), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    for name, (u, v) in mk["joints"].items():
        p = ((u - box[0]) * k, (v - box[1]) * k)
        d.ellipse([p[0] - 6, p[1] - 6, p[0] + 6, p[1] + 6], outline=(255, 40, 40), width=3)
        r = cam.get("all_residuals", {}).get(name)
        if r:
            q = (p[0] + r[0] * k, p[1] + r[1] * k)
            d.line([p, q], fill=(255, 255, 0), width=2)
            d.rectangle([q[0] - 5, q[1] - 5, q[0] + 5, q[1] + 5], outline=(0, 255, 255), width=3)
            d.text((q[0] + 8, q[1] - 8), name, fill=(0, 255, 255), font=SMALL)
    label(im, f"{view}: rms {cam['rms']:.1f} px ({cam['model']}, {cam['lens']:.0f} mm)")
    panels.append(im)
column([row(panels[:1], 900), row(panels[1:], 600)]).save(C / "manticore_camera.png")

# versus concept
pairs = []
for view, mk in MF.MARKS.items():
    r, s = M / f"{STAGE}_{view}.png", M / f"{STAGE}_sil_{view}.png"
    if not r.exists():
        continue
    con = sheet(mk["sheet"])
    a = label(con.crop(mk["box"]), f"sheet {mk['sheet'][:2]} {view[:-2]}")
    ri = Image.open(r).convert("RGBA")
    bg = Image.new("RGBA", ri.size, (70, 72, 76, 255))
    bg.alpha_composite(ri)
    b = label(bg.convert("RGB"), "build, solved camera")
    c = label(outline(con, Image.open(s), mk["box"]), "build's outline on the sheet") if s.exists() else None
    pairs.append(row([a, b] + ([c] if c else []), 700 if view == "hero39" else 420))
if pairs:
    column(pairs).save(C / "manticore_vs_concept.png")

# the character: the tail
tails = [label(sheet("39.webp").crop((440, 0, 870, 470)), "39 tail"), label(sheet("40.webp").crop((370, 600, 515, 700)), "40 side tail"),
         label(sheet("40.webp").crop((615, 806, 812, 968)), "40 TAIL SEGMENT DETAIL"), label(sheet("40.webp").crop((818, 806, 1016, 968)), "40 LAUNCHER")]
built = [p for p in (M / f"{STAGE}_tailclose_hero39.png", M / "tail_raised.png") if p.exists()]
column([row(tails, 420), row([label(Image.open(p).convert("RGB"), p.stem) for p in built], 700)] if built else [row(tails, 420)]).save(C / "manticore_character.png")

# the tail's range
poses = [M / f"tail_{k}.png" for k in ("stowed", "raised", "aimed")]
if all(p.exists() for p in poses):
    lim = MF.TAIL_LIMITS
    ims = [label(Image.open(p).convert("RGB"), f"{p.stem[5:]}: " + ", ".join(f"{k} {v:+.0f}" for k, v in MF.TAIL_POSES[p.stem[5:]].items())) for p in poses]
    head = Image.new("RGB", (10, 40), (24, 24, 24))
    sheet_ = row(ims, 800)
    d = ImageDraw.Draw(sheet_)
    d.text((10, 770), "limits (deg about standing): " + ", ".join(f"{k} {a:+.0f}..{b:+.0f}" for k, (a, b) in lim.items()), fill=(255, 255, 255), font=FONT)
    sheet_.save(C / "manticore_tail.png")

# components: the turns
turns = sorted(M.glob(f"{STAGE}_turn_*.png"))
if turns:
    row([label(Image.open(p).convert("RGB"), p.stem) for p in turns], 700).save(C / "manticore_components.png")
print("sheets written to", C)
