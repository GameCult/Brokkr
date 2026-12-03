"""MANTICORE's comparison sheets, from manticore.py's renders (plain Python and Pillow, no Blender).

    python manticore_sheets.py [stage]

Writes under MECH_OUT/compare/: manticore_camera.png (each sheet's marks, red, and the build's joints through the
solved camera, cyan), manticore_vs_concept.png (39's hero, 40's side and front, each beside its render at the
solved camera, the build's silhouette outlined on the concept; the side view framed to hold the whole build),
manticore_character.png (the character line: 39's forward hull and deck rising into the tail's pivot beside the
built one, close; the tail), manticore_tail.png (the tail's range: stowed, raised, aimed, and which side each
joint's drive stands), manticore_components.png (four turns), manticore_vs_pass1.png (pass 1 and pass 2 at the
same kept cameras, beside the concept; MECH_PASS1 holds pass 1's renders)."""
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
    base = crop(concept, box)
    a = sil.split()[-1].resize(base.size, Image.LANCZOS).point(lambda v: 255 if v > 100 else 0)
    edge = a.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.MaxFilter(3))
    over = base.copy()
    over.paste(Image.new("RGB", base.size, color), (0, 0), edge)
    return over


cams = json.loads((M / "manticore_cameras.json").read_text())
views = cams["views"]
BOXES = json.loads((M / "manticore_boxes.json").read_text()) if (M / "manticore_boxes.json").exists() else {}
FITS = json.loads((M / "manticore_fits.json").read_text()) if (M / "manticore_fits.json").exists() else {}


def crop(con, box):
    """A crop of a sheet that may reach past its edges (a framed box): the outside is dark."""
    box = [round(v) for v in box]
    out = Image.new("RGB", (box[2] - box[0], box[3] - box[1]), (24, 24, 24))
    inner = con.crop((max(box[0], 0), max(box[1], 0), min(box[2], con.width), min(box[3], con.height)))
    out.paste(inner, (max(-box[0], 0), max(-box[1], 0)))
    return out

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
    box = BOXES.get(view, mk["box"])
    a = label(crop(con, box), f"sheet {mk['sheet'][:2]} {view[:-2]}")
    ri = Image.open(r).convert("RGBA")
    bg = Image.new("RGBA", ri.size, (70, 72, 76, 255))
    bg.alpha_composite(ri)
    b = label(bg.convert("RGB"), "build, solved camera")
    c = label(outline(con, Image.open(s), box), "build's outline on the sheet") if s.exists() else None
    pairs.append(row([a, b] + ([c] if c else []), 700 if view == "hero39" else 420))
if pairs:
    column(pairs).save(C / "manticore_vs_concept.png")

# the character: the forward hull's three pods and the deck rising into the tail's pivot (39), close; then the tail
con39 = sheet("39.webp")
fronts = [label(con39.crop((220, 360, 640, 640)), "39: three pods, the deck rising to the pivot")]
fronts += [label(Image.open(p).convert("RGB"), p.stem.replace(f"{STAGE}_close_", "built: ")) for p in (M / f"{STAGE}_close_front_hero.png", M / f"{STAGE}_close_front_high.png") if p.exists()]
tails = [label(con39.crop((440, 0, 870, 470)), "39 tail"), label(sheet("40.webp").crop((370, 600, 515, 700)), "40 side tail"),
         label(sheet("40.webp").crop((615, 806, 812, 968)), "40 TAIL SEGMENT DETAIL")]
tails += [label(Image.open(p).convert("RGB"), "built: " + p.stem.split("_")[-1]) for p in (M / f"{STAGE}_close_tail_side.png",) if p.exists()]
column([row(fronts, 520), row(tails, 420)]).save(C / "manticore_character.png")

# the tail's range
poses = [M / f"tail_{k}.png" for k in ("stowed", "raised", "aimed")]
if all(p.exists() for p in poses):
    lim = MF.TAIL_LIMITS
    ims = [label(Image.open(p).convert("RGB"), f"{p.stem[5:]}: " + ", ".join(f"{k} {v:+.0f}" for k, v in MF.TAIL_POSES[p.stem[5:]].items())) for p in poses]
    head = Image.new("RGB", (10, 40), (24, 24, 24))
    sheet_ = row(ims, 800)
    d = ImageDraw.Draw(sheet_)
    d.text((10, 740), "limits (deg about standing): " + ", ".join(f"{k} {a:+.0f}..{b:+.0f}" for k, (a, b) in lim.items()), fill=(255, 255, 255), font=FONT)
    d.text((10, 770), "drives: " + "; ".join(f"{k} {v}" for k, v in FITS.get("rams", {}).items()), fill=(255, 255, 255), font=FONT)
    sheet_.save(C / "manticore_tail.png")

# components: the turns
turns = sorted(M.glob(f"{STAGE}_turn_*.png"))
if turns:
    row([label(Image.open(p).convert("RGB"), p.stem) for p in turns], 700).save(C / "manticore_components.png")
# pass 1 against pass 2, at the same kept cameras, beside the concept
P1 = Path(os.environ.get("MECH_PASS1", OUT / "pass1"))
rows_ = []
for view, mk in MF.MARKS.items():
    a, b = P1 / f"full_{view}.png", M / f"{STAGE}_{view}.png"
    if not (a.exists() and b.exists()):
        continue
    con = sheet(mk["sheet"])
    ims = [label(crop(con, BOXES.get(view, mk["box"])), f"sheet {mk['sheet'][:2]}")]
    for path, tag in ((a, "pass 1"), (b, "pass 2")):
        ri = Image.open(path).convert("RGBA")
        bg = Image.new("RGBA", ri.size, (70, 72, 76, 255))
        bg.alpha_composite(ri)
        ims.append(label(bg.convert("RGB"), tag))
    rows_.append(row(ims, 620 if view == "hero39" else 380))
if (P1 / "tail_stowed.png").exists() and (M / "tail_stowed.png").exists():
    rows_.append(row([label(Image.open(P1 / "tail_stowed.png").convert("RGB"), "pass 1 stowed"), label(Image.open(M / "tail_stowed.png").convert("RGB"), "pass 2 stowed")], 420))
if rows_:
    column(rows_).save(C / "manticore_vs_pass1.png")
print("sheets written to", C)
