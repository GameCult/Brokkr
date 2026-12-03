"""Comparison sheets for PALADIN against concept sheet 27. Plain Python (Pillow, numpy); no Blender.
usage: python paladin_sheets.py [stage]     (MECH_OUT, MECH_CONCEPTS as compare.py; stage defaults to full)
Reads MECH_OUT/paladin/ (paladin.py's renders); writes under MECH_OUT/compare/:
  paladin_camera.png       the three solved cameras: the marks (yellow) against the build's points (cyan); the horizon
  paladin_flowlines.png    the lines traced on the hero view (red) | our built edges at the same camera (cyan) | scores
  paladin_vs_concept.png   hero, rear and side: concept | ours | the two laid over each other
  paladin_character.png    the belt, close: concept | ours with the traced belt and our edges | ours
  paladin_components.png   each inset of the sheet beside our part, and the rebuilt plates beside their crops
  paladin_plates.png       the plate edges traced on the hero (red) | the hard plates' built edges | the plates' numbers
  paladin_before_after.png the first pass (MECH_BEFORE) and the second (MECH_BEFORE2) beside this one, view by view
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
    hz = cam.get("horizon")
    share = lambda v: 100.0 * (v - box[1]) / (box[3] - box[1])      # noqa: E731
    note = f"; horizon: sheet {share(hz[0]):.0f}%, ours {share(hz[1]):.0f}% of the frame" if hz else ""
    hline = [[(box[0], hz[0]), (box[2], hz[0])]] if hz else []
    cells.append(label(in_box(c, box, lines=hline, marks=pts, width=2), f"{PF.VIEWS[tag]['label']}: marks (yellow), build (cyan); rms {cam['rms']:.1f} px, lens {cam['lens']:.0f} mm, eye {cam['C'][2]:.1f} m{note}"))
    cells.append(label(in_box(render(f"{stage}_{tag}.png", size=c.size), box, lines=[[(box[0], hz[1]), (box[2], hz[1])]] if hz else [], marks=pts, width=2), "ours; the red line is the camera's horizon"))
    scores[f"camera_{tag}"] = {"rms": round(cam["rms"], 2), "left_out": round(cam["left_out"], 2), "lens": round(cam["lens"], 1), "lens_range": [round(v, 1) for v in cam["lens_range"]], "eye": round(cam["C"][2], 2), "model": cam["model"],
                                "horizon_share": [round(share(v) / 100.0, 3) for v in hz] if hz else None}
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
    traces = {"belt": PF.BELT_TRACE, "visor": PF.VISOR_TRACE}
    own = {"belt": ("Torso.",), "visor": ("Turret.", "Visor")}
    for name, (view, pts) in PF.TRACES.items():
        if view == "hero":
            traces[name], own[name] = list(pts) + [pts[0]], (PF.TRACE_OWNER[name],)
    fl = {}
    for k, pts in traces.items():
        mine = [e["seg"] for e in edges if e["object"].startswith(own[k]) and (k in ("belt", "visor") or e["object"] == own[k][0])]
        fl[k] = {"own": fitshell.along(pts, mine, FIG) if mine else None, "all": fitshell.along(pts, segs, FIG)}
    scores["flow"] = fl
    box = cams["hero"]["box"]
    c = fit(sheet.crop(tuple(box)), H)
    o = render(f"{stage}_hero.png", size=c.size)
    body = ["traced lines against our built edges at the", "solved hero camera (fitshell.along):", "on:  share of the line with a built edge", "     within 1% of the figure's height,", "     running its way", "run: longest unbroken share",
            "off: mean distance, % of the height", "own: the part's own edges; all: any edge", "", f"{'line':16s} {'':4s} {'on':>5s} {'run':>5s} {'off':>5s}"]
    for k, v in fl.items():
        for which in ("own", "all"):
            if v[which]:
                body.append(f"{k:16s} {which:4s} {v[which]['on']:5.2f} {v[which]['run']:5.2f} {v[which]['off']:5.2f}")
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

# the plates: the second pass's traces over the hard plates' built edges, and the plates' numbers
if edges_path.exists() and report.get("plates"):
    box = cams["hero"]["box"]
    c = fit(sheet.crop(tuple(box)), H)
    o = render(f"{stage}_hero.png", size=c.size)
    hero_lines = [list(pts) + [pts[0]] for name, (view, pts) in PF.TRACES.items() if view == "hero"]
    plate_segs = [e["seg"] for e in edges if e["object"] in report["plates"]]
    hd, dt = report["hard"], report["detail"]
    body = [f"{hd['solids']} hard solids, each authored by its faces", f"({hd['corners']} corners, {hd['facets']} facets); kinds: {hd['kinds']}", f"slab thickness {hd['thinnest']} to {hd['thickest']} m; folded faces {hd['folded']}",
            f"on them: {dt['panels']} stepped panels, {dt['fits']} fits, {dt['marks']} marks", f"{dt['hoses']} hoses, {dt['rams']} kit rams; {len(dt['failed'])} failed", "",
            "The numbers are read off the sheet by hand", "(paladin_form). Nothing is fitted. The red", "traces are the second pass's and score the", "plates here; they did not place them.", "",
            f"{'traced plate':16s} {'built as':16s} {'on':>5s} {'run':>5s} {'off':>5s}"]
    for name in PF.TRACES:
        v = fl.get(name, {}).get("own")
        body.append(f"{name:16s} {PF.TRACE_OWNER[name]:16s} " + (f"{v['on']:5.2f} {v['run']:5.2f} {v['off']:5.2f}" if v else "  (rear view)"))
    body += ["", "on: share of the trace with one of the plate's", "own built edges within 1% of the figure's", "height, running its way; off: mean distance,", "% of the height"]
    row([label(in_box(c, box, lines=hero_lines, width=3), "sheet 27, hero: plate edges traced in the second pass (red)"), label(in_box(o, box, lines=hero_lines, segs=plate_segs, width=3), "ours: the traces (red), the hard plates' built edges (cyan)"),
         text_panel(body, 760, H + 34)]).save(dst / "paladin_plates.png")
    scores["hard"] = hd

# components
INSETS = [("cockpit", (0, 512, 262, 712), "COCKPIT & SENSOR ARRAY"), ("battery", (262, 512, 512, 712), "RIGHT SHOULDER - MISSILE BATTERY"), ("ew", (512, 512, 762, 712), "LEFT SHOULDER - SENSOR / EW MODULE"),
          ("exchangers", (762, 512, 1024, 712), "DORSAL SPINE & HEAT EXCHANGERS"), ("gatling", (0, 742, 205, 930), "RIGHT FOREARM - BALLISTIC WEAPON"), ("hand", (207, 742, 390, 930), "LEFT FOREARM - MANIPULATOR & ENERGY"),
          ("pelvis", (392, 742, 633, 930), "PELVIS & HIP ASSEMBLY"), ("knee", (635, 742, 815, 930), "KNEE & LEG DETAIL"), ("foot", (817, 742, 1024, 930), "FOOT & ANKLE"),
          ("pauldron_r", (25, 35, 155, 150), "hero: the right pauldron"), ("pauldron_rear", (385, 20, 515, 150), "rear: the left pauldron"), ("pauldron_side", (690, 60, 885, 190), "side: the pauldron"),
          ("thigh_r", (75, 180, 200, 300), "hero: the right thigh"), ("shin_r", (60, 280, 190, 410), "hero: the right shin"), ("leg_side", (690, 230, 885, 470), "side: the leg"),
          ("forearm_l", (265, 150, 352, 280), "hero: the left forearm"), ("abdomen", (140, 125, 270, 215), "hero: the abdomen"), ("leg_rear", (400, 280, 580, 450), "rear: the left shin")]
cells = []
for name, box, title in INSETS:
    if (src / f"part_{name}.png").exists():
        o = fit(Image.open(src / f"part_{name}.png").convert("RGB"), 520)
        cells.append(row([label(fit(sheet.crop(box), 520), f"sheet 27: {title}"), label(o, "ours")], gap=2))
if cells:
    w = max(c.width for c in cells)
    cells = [c.crop((0, 0, w, c.height)) if c.width == w else row([c, Image.new("RGB", (w - c.width - 8, c.height), BG)]) for c in cells]
    stack([row(cells[i:i + 3]) for i in range(0, len(cells), 3)]).save(dst / "paladin_components.png")

# before and after: the first and second passes' own renders beside this pass's
passes = [(Path(os.environ[k]), name) for k, name in (("MECH_BEFORE", "first pass (87fd442)"), ("MECH_BEFORE2", "second pass (e688951)")) if os.environ.get(k) and (Path(os.environ[k]) / "paladin" / "full_hero.png").exists()]
if passes:
    def old(root, stem, size):
        img = Image.open(root / "paladin" / stem).convert("RGBA")
        return Image.alpha_composite(Image.new("RGBA", img.size, (150, 156, 164, 255)), img).convert("RGB").resize(size, Image.LANCZOS)
    rows = []
    for tag, cam in cams.items():
        box = cam["box"]
        c = fit(sheet.crop(tuple(box)), 900)
        rows.append(row([label(c, f"sheet 27, {PF.VIEWS[tag]['label']}")] + [label(old(root, f"full_{tag}.png", c.size), f"{name}, its own camera") for root, name in passes] + [label(render(f"{stage}_{tag}.png", size=c.size), "third pass, horizon held")]))
    for az in ("035", "090", "180"):
        if (src / f"{stage}_turn_{az}.png").exists():
            rows.append(row([label(old(root, f"full_turn_{az}.png", (760, 760)), f"{name}, turned {int(az)}") for root, name in passes if (root / "paladin" / f"full_turn_{az}.png").exists()]
                            + [label(render(f"{stage}_turn_{az}.png", size=(760, 760)), f"third pass, turned {int(az)}")], gap=2))
    stack(rows).save(dst / "paladin_before_after.png")

for tag, cam in cams.items():
    box = cam["box"]
    size = (int(box[2] - box[0]) * 3, int(box[3] - box[1]) * 3)
    scores[f"filled_{tag}"] = round(float(alpha(f"{stage}_sil_{tag}.png", size).mean()), 3)
(src / "paladin_scores.json").write_text(json.dumps(scores, indent=1), encoding="utf-8")
print(json.dumps(scores, indent=1))
