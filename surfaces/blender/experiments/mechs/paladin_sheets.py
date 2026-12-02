"""Comparison sheets for PALADIN against concept sheet 27. Plain Python (Pillow, numpy); no Blender.
usage: python paladin_sheets.py [stage]     (MECH_OUT, MECH_CONCEPTS as compare.py; stage defaults to full)
Reads MECH_OUT/paladin/ (paladin.py's renders); writes under MECH_OUT/compare/:
  paladin_camera.png       the three solved cameras: the marks (yellow) against the build's points (cyan)
  paladin_flowlines.png    the lines traced on the hero view (red) | our built edges at the same camera (cyan) | scores
  paladin_vs_concept.png   hero, rear and side: concept | ours | the two laid over each other; the silhouettes' overlap
  paladin_character.png    the belt, close: concept | ours with the traced belt and our edges | ours
  paladin_components.png   each inset of the sheet beside our part
Scores go to MECH_OUT/paladin/paladin_scores.json."""
import json, os, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import fitshell
import paladin_form as PF

stage = sys.argv[1] if len(sys.argv) > 1 else "full"
out_root = Path(os.environ["MECH_OUT"])
src, dst = out_root / "paladin", out_root / "compare"
dst.mkdir(parents=True, exist_ok=True)
sheet = Image.open(Path(os.environ["MECH_CONCEPTS"]) / "27.webp").convert("RGB")
cams = PF.cameras()
report = json.loads((src / f"paladin_report_{stage}.json").read_text(encoding="utf-8"))
try:
    font, mono = ImageFont.truetype("arial.ttf", 22), ImageFont.truetype("consola.ttf", 20)
except OSError:
    font = mono = ImageFont.load_default()
RED, CYAN, YELLOW, BG = (255, 50, 40), (0, 230, 255), (255, 230, 0), (24, 24, 24)
FIG = 460.0          # the figure's height in the hero view, in the sheet's pixels


def fit(img, h):
    return img.resize((max(1, round(img.width * h / img.height)), h), Image.LANCZOS)


def label(img, text):
    out = Image.new("RGB", (img.width, img.height + 34), BG)
    out.paste(img, (0, 34))
    ImageDraw.Draw(out).text((8, 5), text, fill=(235, 235, 235), font=font)
    return out


def row(images, gap=8):
    out = Image.new("RGB", (sum(i.width for i in images) + gap * (len(images) - 1), max(i.height for i in images)), BG)
    x = 0
    for i in images:
        out.paste(i, (x, 0))
        x += i.width + gap
    return out


def stack(rows, gap=8):
    out = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows) + gap * (len(rows) - 1)), BG)
    y = 0
    for r in rows:
        out.paste(r, (0, y))
        y += r.height + gap
    return out


def in_box(img, box, lines=(), segs=(), marks=(), width=3):
    img = img.copy()
    k = img.width / (box[2] - box[0])
    d = ImageDraw.Draw(img)
    for u0, v0, u1, v1 in segs:
        d.line([((u0 - box[0]) * k, (v0 - box[1]) * k), ((u1 - box[0]) * k, (v1 - box[1]) * k)], fill=CYAN, width=max(1, width // 2))
    for pts in lines:
        d.line([((x - box[0]) * k, (y - box[1]) * k) for x, y in pts], fill=RED, width=width)
    for (x, y), colour in marks:
        x, y = (x - box[0]) * k, (y - box[1]) * k
        d.ellipse([x - 6, y - 6, x + 6, y + 6], outline=colour, width=3)
    return img


def text_panel(lines, w, h):
    img = Image.new("RGB", (w, h), BG)
    ImageDraw.Draw(img).text((14, 14), "\n".join(lines), fill=(235, 235, 235), font=mono, spacing=7)
    return img


def render(stem, h=None, size=None):
    img = Image.open(src / stem).convert("RGBA")
    back = Image.new("RGBA", img.size, (150, 156, 164, 255))
    img = Image.alpha_composite(back, img).convert("RGB")
    return img.resize(size, Image.LANCZOS) if size else fit(img, h)


def alpha(stem, size):
    return np.asarray(Image.open(src / stem).convert("RGBA").resize(size, Image.LANCZOS))[:, :, 3] > 127


scores = {"stage": stage, "height": report["height"], "width": report["width"], "frozen": report["frozen"]}
H = 1000

# camera
cells = []
for tag, cam in cams.items():
    box, marks, proj = cam["box"], PF.VIEWS[tag]["marks"], report["cameras"][tag]["projected"]
    pts = [(tuple(marks[k]), YELLOW) for k in marks] + [(tuple(proj[k]), CYAN) for k in proj]
    c = fit(sheet.crop(tuple(box)), H)
    cells.append(label(in_box(c, box, marks=pts), f"{PF.VIEWS[tag]['label']}: marks (yellow), build (cyan); rms {cam['rms']:.1f} px, lens {cam['lens']:.0f} mm, eye {cam['C'][2]:.1f} m"))
    cells.append(label(in_box(render(f"{stage}_{tag}.png", size=c.size), box, marks=pts), "ours"))
    scores[f"camera_{tag}"] = {"rms": round(cam["rms"], 2), "left_out": round(cam["left_out"], 2), "lens": round(cam["lens"], 1), "lens_range": [round(v, 1) for v in cam["lens_range"]], "eye": round(cam["C"][2], 2), "model": cam["model"]}
row(cells).save(dst / "paladin_camera.png")

# vs concept
rows = []
for tag, cam in cams.items():
    box = cam["box"]
    c = fit(sheet.crop(tuple(box)), H)
    o = render(f"{stage}_{tag}.png", size=c.size)
    size = (int(box[2] - box[0]), int(box[3] - box[1]))
    rows.append(row([label(c, f"sheet 27, {PF.VIEWS[tag]['label']}"), label(o, f"ours, at the solved {tag} camera"), label(Image.blend(c, o, 0.5), "the two laid over each other")]))
stack([row(rows[:2]), rows[2]]).save(dst / "paladin_vs_concept.png")

# flow lines and the character line
edges_path = src / f"{stage}_edges_hero.json"
if edges_path.exists():
    edges = json.loads(edges_path.read_text(encoding="utf-8"))
    segs = [e["seg"] for e in edges]
    traces = {"belt": PF.BELT_TRACE, "visor": PF.VISOR_TRACE, "pauldron_r": PF.PAULDRON_TRACE["r"], "pauldron_l": PF.PAULDRON_TRACE["l"], "thigh_r": PF.THIGH_TRACE["r"] + PF.THIGH_TRACE["r"][:1]}
    own = {"belt": ("Torso.",), "visor": ("Turret.", "Visor"), "pauldron_r": ("PauldronR.",), "pauldron_l": ("PauldronL.",), "thigh_r": ("ThighR.",)}
    fl = {}
    for k, pts in traces.items():
        mine = [e["seg"] for e in edges if e["object"].startswith(own[k])]
        fl[k] = {"own": fitshell.along(pts, mine, FIG) if mine else None, "all": fitshell.along(pts, segs, FIG)}
    scores["flow"] = fl
    box = cams["hero"]["box"]
    c = fit(sheet.crop(tuple(box)), H)
    o = render(f"{stage}_hero.png", size=c.size)
    body = ["traced lines against our built edges at the", "solved hero camera (fitshell.along):", "on:  share of the line with a built edge", "     within 1% of the figure's height,", "     running its way", "run: longest unbroken share",
            "off: mean distance, % of the height", "own: the part's own edges; all: any edge", "", f"{'line':11s} {'':4s} {'on':>5s} {'run':>5s} {'off':>5s}"]
    for k, v in fl.items():
        for which in ("own", "all"):
            if v[which]:
                body.append(f"{k:11s} {which:4s} {v[which]['on']:5.2f} {v[which]['run']:5.2f} {v[which]['off']:5.2f}")
    row([label(in_box(c, box, lines=traces.values(), width=4), "sheet 27, hero: the traced lines (red); the belt is the character line"),
         label(in_box(o, box, lines=traces.values(), segs=segs, width=4), "ours at the solved hero camera: the traces (red), our built edges (cyan)"), text_panel(body, 560, H + 34)]).save(dst / "paladin_flowlines.png")
    cb = [20, 0, 352, 200]
    ours = render(f"{stage}_character.png", h=800)
    crop = sheet.crop(tuple(cb)).resize(ours.size, Image.LANCZOS)
    lines = [PF.BELT_TRACE, PF.VISOR_TRACE]
    torso = [e["seg"] for e in edges if e["object"].startswith(("Torso.", "Turret.", "Pauldron"))]
    v = fl["belt"]["own"]
    note = f"belt on the hull's edges: on {v['on']:.2f}, run {v['run']:.2f}, off {v['off']:.2f}% H" if v else ""
    stack([row([label(in_box(crop, cb, lines=lines, width=5), "sheet 27: the belt and the visor's lip (red)"), label(in_box(ours, cb, lines=lines, segs=torso, width=5), "ours, same camera: the traces (red), the hull's, turret's and pauldrons' edges (cyan). " + note)]),
           row([label(crop, "sheet 27"), label(ours, "ours")])]).save(dst / "paladin_character.png")

# components
INSETS = [("cockpit", (0, 512, 262, 712), "COCKPIT & SENSOR ARRAY"), ("battery", (262, 512, 512, 712), "RIGHT SHOULDER - MISSILE BATTERY"), ("ew", (512, 512, 762, 712), "LEFT SHOULDER - SENSOR / EW MODULE"),
          ("exchangers", (762, 512, 1024, 712), "DORSAL SPINE & HEAT EXCHANGERS"), ("gatling", (0, 742, 205, 930), "RIGHT FOREARM - BALLISTIC WEAPON"), ("hand", (207, 742, 390, 930), "LEFT FOREARM - MANIPULATOR & ENERGY"),
          ("pelvis", (392, 742, 633, 930), "PELVIS & HIP ASSEMBLY"), ("knee", (635, 742, 815, 930), "KNEE & LEG DETAIL"), ("foot", (817, 742, 1024, 930), "FOOT & ANKLE")]
cells = []
for name, box, title in INSETS:
    if (src / f"part_{name}.png").exists():
        o = fit(Image.open(src / f"part_{name}.png").convert("RGB"), 520)
        cells.append(row([label(fit(sheet.crop(box), 520), f"sheet 27: {title}"), label(o, "ours")], gap=2))
if cells:
    w = max(c.width for c in cells)
    cells = [c.crop((0, 0, w, c.height)) if c.width == w else row([c, Image.new("RGB", (w - c.width - 8, c.height), BG)]) for c in cells]
    stack([row(cells[i:i + 3]) for i in range(0, len(cells), 3)]).save(dst / "paladin_components.png")

for tag, cam in cams.items():
    box = cam["box"]
    size = (int(box[2] - box[0]) * 3, int(box[3] - box[1]) * 3)
    scores[f"filled_{tag}"] = round(float(alpha(f"{stage}_sil_{tag}.png", size).mean()), 3)
(src / "paladin_scores.json").write_text(json.dumps(scores, indent=1), encoding="utf-8")
print(json.dumps(scores, indent=1))
