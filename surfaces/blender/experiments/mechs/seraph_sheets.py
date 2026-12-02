"""Comparison sheets for the rebuilt SERAPH against concept sheet 30. Plain Python (Pillow, numpy); no Blender.
usage: python seraph_sheets.py [volume] [full]      (MECH_OUT, MECH_CONCEPTS as compare.py)
Reads MECH_OUT/seraph/ (seraph.py's renders per stage); writes under MECH_OUT/compare/:
  seraph_volume_first.png  (volume) the solid upper-body masses before any plate: the concept's hero and rear views
                           with our silhouette laid over (blue) and the concept's traced outline (red) | our masses at
                           the kept cameras with the same outline | side and three-quarter turns
  seraph_vs_concept.png    (full) concept hero | ours | the two laid over each other; concept rear | ours | laid over
  seraph_chest_head.png    (full) the concept's chest and head | ours in the same pixels, the operator's two lines (red)
                           and our built edges of the torso and helmet (cyan) on both; under them ours alone
  seraph_pauldron.png      (full) the concept's left pauldron | ours in the same pixels with her pauldron line (red) and the
                           pauldron's built edges (cyan) | ours; under them the rear view's pauldron, concept and ours
  seraph_flowlines.png     (full) her markup | our hero render with her strokes (red) over our built edges (cyan) |
                           fitshell.along per line
  seraph_camera.png        (full) the kept cameras: the marked joints (yellow) against the build's (cyan)
Scores go to MECH_OUT/seraph/seraph_scores.json."""
import json, os, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import fitshell
import seraph_form as SF

HERE = Path(__file__).resolve().parent
out_root = Path(os.environ["MECH_OUT"])
src, dst = out_root / "seraph", out_root / "compare"
dst.mkdir(parents=True, exist_ok=True)
spec = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["seraph"]
concepts = Path(os.environ["MECH_CONCEPTS"])
sheet = Image.open(concepts / spec["sheet"]).convert("RGB")           # 1024 wide: the unit the marks are in
cams = SF.cameras()
HERO, REAR = cams["hero"]["box"], cams["rear"]["box"]
FIG = spec["skeleton"]["views"]["hero"]["ground"] - spec["skeleton"]["views"]["hero"]["top"]
try:
    font, mono = ImageFont.truetype("arial.ttf", 22), ImageFont.truetype("consola.ttf", 20)
except OSError:
    font = mono = ImageFont.load_default()
RED, CYAN, YELLOW = (255, 50, 40), (0, 230, 255), (255, 230, 0)


def fit(img, h):
    return img.resize((max(1, round(img.width * h / img.height)), h), Image.LANCZOS)


def label(img, text):
    out = Image.new("RGB", (img.width, img.height + 34), (24, 24, 24))
    out.paste(img, (0, 34))
    ImageDraw.Draw(out).text((8, 5), text, fill=(235, 235, 235), font=font)
    return out


def row(images, gap=8):
    h = max(i.height for i in images)
    out = Image.new("RGB", (sum(i.width for i in images) + gap * (len(images) - 1), h), (24, 24, 24))
    x = 0
    for i in images:
        out.paste(i, (x, 0))
        x += i.width + gap
    return out


def stack(rows, gap=8):
    out = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows) + gap * (len(rows) - 1)), (24, 24, 24))
    y = 0
    for r in rows:
        out.paste(r, (0, y))
        y += r.height + gap
    return out


def in_box(img, box, lines=(), segs=(), marks=(), width=3, closed=False):
    """Sheet-pixel polylines (red), edge segments (cyan) and marks drawn on an image that shows `box` of the sheet."""
    img = img.copy()
    k = img.width / (box[2] - box[0])
    d = ImageDraw.Draw(img)
    for u0, v0, u1, v1 in segs:
        d.line([((u0 - box[0]) * k, (v0 - box[1]) * k), ((u1 - box[0]) * k, (v1 - box[1]) * k)], fill=CYAN, width=max(1, width // 2))
    for pts in lines:
        pts = list(pts) + ([pts[0]] if closed else [])
        d.line([((x - box[0]) * k, (y - box[1]) * k) for x, y in pts], fill=RED, width=width)
    for (x, y), colour in marks:
        x, y = (x - box[0]) * k, (y - box[1]) * k
        d.ellipse([x - 6, y - 6, x + 6, y + 6], outline=colour, width=3)
    return img


def text_panel(lines, w, h):
    img = Image.new("RGB", (w, h), (24, 24, 24))
    ImageDraw.Draw(img).text((14, 14), "\n".join(lines), fill=(235, 235, 235), font=mono, spacing=7)
    return img


def view(box):
    return sheet.crop(tuple(box))


def render(stem, box, h):
    """A render at a kept camera, on the concept's sky where it is transparent, at height h."""
    img = Image.open(src / stem).convert("RGBA")
    back = Image.new("RGBA", img.size, (150, 156, 164, 255))
    return fit(Image.alpha_composite(back, img).convert("RGB"), h)


def alpha(stem, size):
    return np.asarray(Image.open(src / stem).convert("RGBA").resize(size, Image.LANCZOS))[:, :, 3] > 127


def tinted(img, mask, colour=(40, 110, 255), a=0.45):
    rgb = np.asarray(img).astype(float)
    rgb[mask] = rgb[mask] * (1 - a) + np.array(colour) * a
    return Image.fromarray(rgb.astype(np.uint8))


def outline_px(tag):
    """The concept's traced outline of a view, in the sheet's 1024ths."""
    if tag == "hero":
        k = 1024 / spec["unit"]
        return [(x * k, y * k) for x, y in spec["outline"]]
    return [tuple(p) for p in spec["rear_outline"]["points"]]


def overlap(tag, stage, above=None):
    """Intersection over union of our silhouette and the traced outline in a view, optionally only above a row."""
    box = cams[tag]["box"]
    size = (box[2] - box[0], box[3] - box[1])
    ours = alpha(f"{stage}_sil_{tag}.png", size)
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).polygon([(x - box[0], y - box[1]) for x, y in outline_px(tag)], fill=255)
    m = np.asarray(mask) > 127
    if above is not None:
        ours, m = ours[:above - box[1]], m[:above - box[1]]
    return {"iou": round(float((ours & m).sum() / max(1, (ours | m).sum())), 3), "ours_outside": round(float((ours & ~m).sum() / max(1, ours.sum())), 3), "concept_unfilled": round(float((m & ~ours).sum() / max(1, m.sum())), 3)}


def volume_sheet():
    H = 900
    rows = []
    notes = {}
    for tag, box in (("hero", HERO), ("rear", REAR)):
        size = (box[2] - box[0], box[3] - box[1])
        c = view(box)
        ours = alpha(f"volume_sil_{tag}.png", size)
        waist = spec["skeleton"]["views"][tag]["joints"]["waist"][1]
        notes[tag] = overlap(tag, "volume", above=waist)
        a = in_box(fit(tinted(c, ours), H), box, lines=[outline_px(tag)], closed=True)
        b = in_box(render(f"volume_{tag}.png", box, H), box, lines=[outline_px(tag)], closed=True)
        rows.append(row([label(a, f"sheet 30, {tag} view: our silhouette (blue) and the concept's traced outline (red)"), label(b, f"ours at the kept {tag} camera: the upper body as solid mass, before any plate"),
                         label(fit(c, H), f"sheet 30, {tag} view")]))
    turns = [label(fit(Image.open(src / f"volume_turn_{az:03d}.png").convert("RGB"), 700), t) for az, t in ((90, "the masses from the left side: the sternum low and foremost, the face receding to the cowl"), (35, "three-quarter"), (180, "rear")) if (src / f"volume_turn_{az:03d}.png").exists()]
    body = ["above the waist's mark, our silhouette against", "the traced outline (arms and weapons are not", "built at this stage, so the outline is not filled):", ""] + [f"{t}: iou {v['iou']:.2f}, ours outside {v['ours_outside']:.2f}" for t, v in notes.items()]
    rows.append(row(turns + [text_panel(body, 620, 734)]) if turns else text_panel(body, 620, 300))
    stack(rows).save(dst / "seraph_volume_first.png")
    return notes


def full_sheets():
    H = 1000
    scores = {}
    edges = json.loads((src / "full_edges_hero.json").read_text(encoding="utf-8"))
    segs = [e["seg"] for e in edges]
    flow = {k: v["points"] for k, v in spec["flow"]["lines"].items()}
    # vs concept
    rows = []
    for tag, box in (("hero", HERO), ("rear", REAR)):
        c, o = fit(view(box), H), render(f"full_{tag}.png", box, H)
        o = o.resize(c.size)
        rows.append(row([label(c, f"sheet 30, {tag} view"), label(o, f"ours, at the kept {tag} camera"), label(Image.blend(c, o, 0.5), "the two laid over each other")]))
        scores[f"silhouette_{tag}"] = overlap(tag, "full")
    bal = json.loads((src / "seraph_balance.json").read_text(encoding="utf-8"))
    scores["balance"] = bal
    side = [label(fit(Image.open(src / f"full_turn_{az:03d}.png").convert("RGB"), H), t) for az, t in ((90, "ours from the left side (the sheet draws no side view)"), (35, "three-quarter"))]
    body = ["the balance, side view (y forward, metres):", "", f"centre of volume    y {bal['com'][1]:+.2f}  z {bal['com'][2]:.2f}", "  (every mesh solid, one density)", f"feet                y {bal['feet_y'][0]:+.2f} .. {bal['feet_y'][1]:+.2f}",
            f"chest's lip         y {bal['chest_lip_y']:+.2f}", f"foremost (muzzle)   y {bal['foremost_y']:+.2f}", f"rearmost            y {bal['rearmost_y']:+.2f}", "", f"the lip stands {bal['chest_lip_y'] - bal['feet_y'][1]:+.2f} m past the toes"]
    rows.append(row(side + [text_panel(body, 560, H + 34)]))
    stack(rows).save(dst / "seraph_vs_concept.png")
    # chest and head
    box = [200, 0, 520, 300]
    chest, alone = Image.open(src / "full_chest.png").convert("RGB"), Image.open(src / "full_chest_alone.png").convert("RGB")
    crop = sheet.crop(tuple(box)).resize(chest.size, Image.LANCZOS)
    lines = [flow["chest_r"], flow["chest_l"]]
    torso = [e["seg"] for e in edges if e["object"].startswith(("Torso.", "Helmet."))]
    plate = [e["seg"] for e in edges if e["object"].startswith(("Torso.Centre", "Helmet.CrownC"))]
    ch = {k: fitshell.along(flow[k], plate, FIG) for k in ("chest_r", "chest_l")}
    scores["chest_lines"] = ch
    note = "; ".join(f"{k}: on {v['on']:.2f}, run {v['run']:.2f}, off {v['off']:.2f}% H" for k, v in ch.items())
    stack([row([label(in_box(crop, box, lines=lines, segs=torso, width=5), "sheet 30: her two lines (red); our torso's and helmet's built edges (cyan), same camera"), label(in_box(chest, box, lines=lines, segs=torso, width=5), "ours at the kept hero camera. " + note)]),
           row([label(crop, "sheet 30"), label(chest, "ours, in the build")]),
           row([label(in_box(crop, box, lines=lines, width=5), "her lines alone"), label(alone, "ours: torso and head alone")])]).save(dst / "seraph_chest_head.png")
    # pauldron: her line against the left pauldron's built edges, hero and rear
    pbox, rbox = [440, 20, 700, 330], [700, 15, 810, 150]
    ours = Image.open(src / "full_pauldron.png").convert("RGB")
    pc = sheet.crop(tuple(pbox)).resize(ours.size, Image.LANCZOS)
    pseg = [e["seg"] for e in edges if e["object"].startswith("PauldronL.")]
    part = [tuple(p) for p in SF.traced("pauldron_l")]
    whole = {"pauldron_part_on_pauldron_edges": fitshell.along(part, pseg, FIG), "pauldron_part_on_all_edges": fitshell.along(part, segs, FIG), "whole_line_on_all_edges": fitshell.along(flow["pauldron_l"], segs, FIG)}
    scores["pauldron_line"] = whole
    v = whole["pauldron_part_on_pauldron_edges"]
    rear_o = Image.open(src / "full_pauldron_rear.png").convert("RGB")
    rear_c = sheet.crop(tuple(rbox)).resize(rear_o.size, Image.LANCZOS)
    stack([row([label(in_box(pc, pbox, lines=[flow["pauldron_l"]], width=5), "sheet 30, left pauldron: her line (red)"), label(in_box(ours, pbox, lines=[flow["pauldron_l"]], segs=pseg, width=5), f"ours, same camera: her line (red), the pauldron's built edges (cyan). Its part of the line: on {v['on']:.2f}, run {v['run']:.2f}, off {v['off']:.2f}% H"), label(ours, "ours, in the build")]),
           row([label(rear_c, "sheet 30, rear view, left pauldron"), label(rear_o, "ours, at the kept rear camera")])]).save(dst / "seraph_pauldron.png")
    # flow lines
    fl = {k: fitshell.along(pts, segs, FIG) for k, pts in flow.items()}
    fl["mean"] = {k: round(float(np.mean([v[k] for v in fl.values()])), 3) for k in ("on", "run", "off")}
    scores["flow"] = fl
    markup = Image.open(concepts / spec["flow"]["markup"]).convert("RGB")
    markup = markup.crop((0, 0, markup.width // 2, markup.height))
    hero = render("full_hero.png", HERO, H)
    body = ["her strokes against our built edges at the", "kept hero camera (fitshell.along):", "on:  share of the stroke with a built edge", "     within 1% of the figure's height,", "     running its way", "run: longest unbroken share", "off: mean distance, % of the height", "",
            f"{'line':11s} {'on':>5s} {'run':>5s} {'off':>5s}"] + [f"{k:11s} {v['on']:5.2f} {v['run']:5.2f} {v['off']:5.2f}" for k, v in fl.items()]
    row([label(fit(markup, H), "the operator's markup (images/33.webp)"), label(in_box(hero, HERO, lines=flow.values(), segs=segs, width=4), "ours at the kept hero camera: her strokes (red), our built edges (cyan)"), text_panel(body, 520, H + 34)]).save(dst / "seraph_flowlines.png")
    for k, v in fl.items():
        print(f"FLOW seraph {k:11s} on {v['on']:.2f} run {v['run']:.2f} off {v['off']:.2f}")
    # camera
    sk = json.loads((src / "seraph_skeleton.json").read_text(encoding="utf-8"))
    cells = []
    for tag, box in (("hero", HERO), ("rear", REAR)):
        marks = spec["skeleton"]["views"][tag]["joints"]
        proj = sk["views"][tag]["projected"]
        pts = [(tuple(marks[k]), YELLOW) for k in proj] + [(tuple(p), CYAN) for p in proj.values()]
        cells.append(label(in_box(fit(view(box), H), box, marks=pts), f"sheet 30, {tag}: marked joints (yellow), the build's through the kept camera (cyan); rms {sk['views'][tag]['rms']:.1f} px"))
        cells.append(label(in_box(render(f"full_{tag}.png", box, H), box, marks=pts), "ours"))
        scores[f"camera_{tag}_rms"] = round(sk["views"][tag]["rms"], 2)
    row(cells).save(dst / "seraph_camera.png")
    scores["pose"] = sk["pose"]
    return scores


out = {}
if "volume" in sys.argv:
    out["volume"] = volume_sheet()
if "full" in sys.argv:
    out.update(full_sheets())
path = src / "seraph_scores.json"
old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
old.update(out)
path.write_text(json.dumps(old, indent=1), encoding="utf-8")
print(json.dumps(out, indent=1))
