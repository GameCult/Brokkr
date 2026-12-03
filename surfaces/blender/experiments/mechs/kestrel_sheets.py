"""Comparison sheets for the rebuilt KESTREL against concept sheet 29. Plain Python (Pillow, numpy); no Blender.
usage: python kestrel_sheets.py [volume] [full]      (MECH_OUT, MECH_CONCEPTS as compare.py)
Reads MECH_OUT/kestrel/ (kestrel.py's renders per stage); writes under MECH_OUT/compare/:
  kestrel_character.png     THE CHARACTER LINE: the sheet's side view with the traced curve | our mass before any
                            plate with the same curve | our plated hull with the curve and its built edges; under
                            them the seam map (every seam follows the curve or crosses it square) and, per stage,
                            how far our silhouette's top edge stands from the traced curve
  kestrel_volume_first.png  (volume) the solid masses before any plate at the side, front, rear and hero cameras
  kestrel_vs_concept.png    (full) hero and rear: concept | ours | laid over; then side and front the same
  kestrel_flowlines.png     (full) the traced lines of the hero view against our built edges at the solved camera;
                            the side view's curve against the built edges at the side camera
  kestrel_camera.png        (full) the cameras: the marked joints (yellow) against the build's (cyan)
  kestrel_components.png    (full) each inset of the sheet beside our component, photographed from where it is drawn
Scores go to MECH_OUT/kestrel/kestrel_scores.json."""
import json, os, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import fitshell
import kestrel_form as KF

HERE = Path(__file__).resolve().parent
out_root = Path(os.environ["MECH_OUT"])
src, dst = out_root / "kestrel", out_root / "compare"
dst.mkdir(parents=True, exist_ok=True)
spec = KF.BOOK
sheet = Image.open(Path(os.environ["MECH_CONCEPTS"]) / spec["sheet"]).convert("RGB")
cams = KF.cameras()
SIDE = KF.SIDE
TORSO = [862, 8, 1024, 135]
FIG = SIDE["ground"] - SIDE["top"]
try:
    font, mono = ImageFont.truetype("arial.ttf", 22), ImageFont.truetype("consola.ttf", 20)
except OSError:
    font = mono = ImageFont.load_default()
PART = 0.56                  # the share of a component's photograph the components sheet shows
RED, CYAN, YELLOW, GREEN = (255, 50, 40), (0, 230, 255), (255, 230, 0), (90, 255, 120)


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


def in_box(img, box, lines=(), segs=(), marks=(), width=3, colour=RED, seg_colour=CYAN):
    """Sheet-pixel polylines, edge segments and marks drawn on an image that shows `box` of the sheet."""
    img = img.copy()
    k = img.width / (box[2] - box[0])
    d = ImageDraw.Draw(img)
    for u0, v0, u1, v1 in segs:
        d.line([((u0 - box[0]) * k, (v0 - box[1]) * k), ((u1 - box[0]) * k, (v1 - box[1]) * k)], fill=seg_colour, width=max(1, width // 2))
    for pts in lines:
        c = colour
        if pts and isinstance(pts[0], str):
            c, pts = {"red": RED, "cyan": CYAN, "yellow": YELLOW, "green": GREEN}[pts[0]], pts[1]
        d.line([((x - box[0]) * k, (y - box[1]) * k) for x, y in pts], fill=c, width=width)
    for (x, y), c in marks:
        x, y = (x - box[0]) * k, (y - box[1]) * k
        d.ellipse([x - 6, y - 6, x + 6, y + 6], outline=c, width=3)
    return img


def text_panel(lines, w, h):
    img = Image.new("RGB", (w, h), (24, 24, 24))
    ImageDraw.Draw(img).text((14, 14), "\n".join(lines), fill=(235, 235, 235), font=mono, spacing=7)
    return img


def view(box):
    return sheet.crop(tuple(box))


def render(stem, h, back=(150, 156, 164, 255)):
    img = Image.open(src / stem).convert("RGBA")
    return fit(Image.alpha_composite(Image.new("RGBA", img.size, back), img).convert("RGB"), h)


def alpha(stem, size):
    return np.asarray(Image.open(src / stem).convert("RGBA").resize(size, Image.LANCZOS))[:, :, 3] > 127


def tinted(img, mask, colour=(40, 110, 255), a=0.45):
    rgb = np.asarray(img).astype(float)
    rgb[mask] = rgb[mask] * (1 - a) + np.array(colour) * a
    return Image.fromarray(rgb.astype(np.uint8))


def curve_miss(stage):
    """How far our silhouette's edge stands from the traced character curve in the side view, along the curve:
    for each point of the curve, the distance to the nearest edge pixel of our mask (the side camera, the sheet's
    pixels, the mask resampled to 8x). {"mean_px", "p90_px", "max_px", and the same in metres}."""
    S = 8
    box = cams["side"]["box"]                # the mask is the whole side view's (kestrel.py's <stage>_sil_side.png); the torso is its top
    m = alpha(f"{stage}_sil_side.png", ((box[2] - box[0]) * S, (box[3] - box[1]) * S))[:(TORSO[3] - TORSO[1]) * S]
    edge = m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))
    ey, ex = np.nonzero(edge)
    e = np.stack([ex, ey], 1).astype(float)
    pts = (np.array(KF.side_px(KF.CURVE.at(np.arange(0.85, KF.CURVE.length - 0.05, 0.05)))) - TORSO[:2]) * S
    d = np.array([np.linalg.norm(e - p, axis=1).min() for p in pts]) / S
    return {"mean_px": round(float(d.mean()), 2), "p90_px": round(float(np.percentile(d, 90)), 2), "max_px": round(float(d.max()), 2),
            "mean_m": round(float(d.mean()) / KF.K, 3), "max_m": round(float(d.max()) / KF.K, 3)}


def seam_lines():
    out = []
    for name, keep, proud, wall, chamfer, lines in KF.torso_plates():
        if not name.endswith("L"):
            for line, ref in lines:
                p = np.array(line)
                inside = (p[:, 0] > TORSO[0] - 5) & (p[:, 0] < TORSO[2] + 5) & (p[:, 1] > TORSO[1] - 5) & (p[:, 1] < TORSO[3] + 5)
                out.append(("yellow" if len(line) == 2 else "green", [tuple(q) for q in p[inside]] if len(line) > 2 else [tuple(q) for q in p]))
    return out


def character_sheet(stages):
    H = 760
    curve = [("red", [tuple(p) for p in SIDE["curve"]])]
    crop = fit(view(TORSO), H)
    cells = [label(in_box(crop, TORSO, lines=curve, width=4), "sheet 29, SIDE view: the character curve, traced off the view by mask (red)")]
    notes, scores = [], {}
    names = {"volume": "ours BEFORE plating: one closed mass, the same curve (red)", "plates": "ours AFTER plating: the same curve (red)", "full": "ours AFTER plating, in the build: the same curve (red)"}
    for stage in stages:
        if not (src / f"{stage}_profile.png").exists():
            continue
        scores[stage] = curve_miss(stage)
        cells.append(label(in_box(render(f"{stage}_profile.png", H, (70, 74, 82, 255)), TORSO, lines=curve, width=4), names[stage]))
        v = scores[stage]
        notes.append(f"{stage:7s} mean {v['mean_px']:.2f} px ({100 * v['mean_m']:.1f} cm)  p90 {v['p90_px']:.2f} px  max {v['max_px']:.2f} px ({100 * v['max_m']:.1f} cm)")
    rows = [row(cells)]
    low = [label(in_box(crop, TORSO, lines=curve + seam_lines(), width=3), "the seam map: seams that FOLLOW the curve (the two chines, green) and seams that CROSS it square (yellow)")]
    edges = src / "full_edges_side.json"
    if not edges.exists():
        edges = src / "plates_edges_side.json"
    if edges.exists():
        segs = [e["seg"] for e in json.loads(edges.read_text(encoding="utf-8"))]
        base = Image.new("RGB", crop.size, (30, 32, 36))
        low.append(label(in_box(base, TORSO, lines=curve, segs=segs, width=4), "our built plate edges at the side camera (cyan) under the curve (red)"))
        on = fitshell.along([tuple(p) for p in SIDE["curve"]], segs, FIG)
        scores["curve_on_built_edges"] = on
        notes.append("")
        notes.append(f"curve on built edges (fitshell.along): on {on['on']:.2f}, run {on['run']:.2f}, off {on['off']:.2f}% H")
    body = ["the traced curve against our silhouette's edge,", "side camera, sheet pixels (1 px = 3.3 cm):", ""] + notes + ["", "from the beak's end (s 0.85 m) to the tail.", "The side camera is set, not solved: square-on,",
            f"{KF.K:.1f} px a metre, the hips on column {KF.U0:.0f}."]
    low.append(text_panel(body, 760, H + 34))
    rows.append(row(low))
    stack(rows).save(dst / "kestrel_character.png")
    return scores


def volume_sheet():
    H = 820
    cells = []
    for tag in ("side", "front", "rear", "hero"):
        box = cams[tag]["box"]
        size = (box[2] - box[0], box[3] - box[1])
        ours = alpha(f"volume_sil_{tag}.png", size)
        cells.append(label(fit(tinted(view(box), ours), H), f"sheet 29, {tag}: our masses' silhouette (blue)"))
        cells.append(label(render(f"volume_{tag}.png", H), f"ours, {tag} camera: solid masses, no plate"))
    stack([row(cells[:4]), row(cells[4:])]).save(dst / "kestrel_volume_first.png")


def full_sheets():
    H = 1000
    scores = {}
    rows = []
    for pair in (("hero", "rear"), ("side", "front")):
        cells = []
        for tag in pair:
            box = cams[tag]["box"]
            c, o = fit(view(box), H), render(f"full_{tag}.png", H)
            o = o.resize(c.size)
            cells += [label(c, f"sheet 29, {tag} view"), label(o, f"ours, {tag} camera"), label(Image.blend(c, o, 0.5), "laid over")]
        rows.append(row(cells))
    stack(rows).save(dst / "kestrel_vs_concept.png")
    # flow lines: the hero view's traced lines against built edges; the side view's curve against built edges
    hero_box = cams["hero"]["box"]
    flow = {k: [tuple(p) for p in v] for k, v in spec["flow"].items()}
    cells = [label(in_box(fit(view(hero_box), H), hero_box, lines=list(flow.values()), width=4), "sheet 29, hero: the traced flow lines (red)")]
    path = src / "full_edges_hero.json"
    if path.exists():
        segs = [e["seg"] for e in json.loads(path.read_text(encoding="utf-8"))]
        fl = {k: fitshell.along(v, segs, spec["skeleton"]["views"]["hero"]["ground"] - spec["skeleton"]["views"]["hero"]["top"]) for k, v in flow.items() if k in ("ridge", "chine")}
        scores["flow_hero"] = fl
        cells.append(label(in_box(render("full_hero.png", H), hero_box, lines=list(flow.values()), segs=segs, width=4), "ours at the solved hero camera: the traced lines (red), the hull's built edges (cyan)"))
        body = ["hull lines of the hero view against the hull's", "built edges (fitshell.along):", "", f"{'line':8s} {'on':>5s} {'run':>5s} {'off':>5s}"] + [f"{k:8s} {v['on']:5.2f} {v['run']:5.2f} {v['off']:5.2f}" for k, v in fl.items()]
        body += ["", "the hull nods in this view: pitch " + f"{KF.POSE['hero']['pitch']:.0f}, turn {KF.POSE['hero']['twist']:.0f}", "(kestrel_form.POSE: the sheet's hero and side", "views are not one pose of one hull)"]
        cells.append(text_panel(body, 560, H + 34))
    row(cells).save(dst / "kestrel_flowlines.png")
    # camera
    sk = json.loads((src / "kestrel_skeleton.json").read_text(encoding="utf-8"))
    cells = []
    for tag in ("hero", "rear"):
        box = cams[tag]["box"]
        marks = spec["skeleton"]["views"][tag]["joints"]
        proj = sk["views"][tag]["projected"]
        pts = [(tuple(marks[k]), YELLOW) for k in proj] + [(tuple(p), CYAN) for p in proj.values()]
        kind = "solved (camsolve)" if tag == "hero" else "set square-on"
        cells.append(label(in_box(fit(view(box), H), box, marks=pts), f"sheet 29, {tag}: marked joints (yellow), the build's (cyan); camera {kind}; rms {sk['views'][tag]['rms']:.1f} px"))
        cells.append(label(in_box(render(f"full_{tag}.png", H), box, marks=pts), "ours"))
        scores[f"camera_{tag}_rms"] = round(sk["views"][tag]["rms"], 2)
    row(cells).save(dst / "kestrel_camera.png")
    # components
    crops, labels = spec["components"]["crops"], spec["components"]["labels"]
    cells = []
    for name, box in crops.items():
        path = src / f"part_{name}.png"
        if not path.exists():
            continue
        c = fit(view(box), 420)
        o = Image.open(path).convert("RGB")
        m = round(o.width * (1 - PART) / 2)
        o = fit(o.crop((m, m, o.width - m, o.height - m)), 420)       # kestrel.py photographs each component wide; the sheet shows the middle
        cells.append(label(row([c, o], 4), f"{labels[name]}: sheet 29 | ours"))
    grid = [row(cells[i:i + 3]) for i in range(0, len(cells), 3)]
    if grid:
        stack(grid).save(dst / "kestrel_components.png")
    return scores


out = {}
if "volume" in sys.argv:
    volume_sheet()
if "full" in sys.argv:
    out.update(full_sheets())
out["character"] = character_sheet([s for s in ("volume", "plates", "full")])
path = src / "kestrel_scores.json"
old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
old.update(out)
path.write_text(json.dumps(old, indent=1), encoding="utf-8")
print(json.dumps(out, indent=1))
