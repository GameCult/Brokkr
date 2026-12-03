"""Comparison sheets for RAPTOR against concept sheet 38 and its second hero, image 43. Plain Python (Pillow, numpy); no Blender.
usage: python raptor_sheets.py      (MECH_OUT, MECH_CONCEPTS as compare.py)
Reads MECH_OUT/raptor/ (raptor.py's renders per stage); writes under MECH_OUT/compare/:
  raptor_profile.png      THE CHARACTER LINE: the sheet's side view with the traced curve | our mass BEFORE any plate
                          with the same curve | our hull AFTER plating with it; under them the seam map, the built
                          plate edges and how far our silhouette's top edge stands from the curve, per stage
  raptor_character.png    the same line close up on the nose and canopy, sheet | ours
  raptor_vs_concept.png   hero and side, then front and rear: concept | ours | laid over; then image 43 | ours at its view
                          | the first pass at sheet 38's hero camera
  raptor_balance.png      the standing pose from the side with the centre of mass (uniform density, balance.py) and the
                          feet's contact under it; the same in plan; the masses
  raptor_flowlines.png    the curve and the chines against the hull's built edges at the side camera
  raptor_camera.png       the skeleton: the marked joints (yellow) against the build's (cyan), side and hero
  raptor_components.png   each inset of the sheet beside our component
Scores go to MECH_OUT/raptor/raptor_scores.json."""
import json, os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import fitshell
import raptor_form as RF

out_root = Path(os.environ["MECH_OUT"])
src, dst = out_root / "raptor", out_root / "compare"
dst.mkdir(parents=True, exist_ok=True)
spec = RF.BOOK
sheet = Image.open(Path(os.environ["MECH_CONCEPTS"]) / spec["sheet"]).convert("RGB")
cams = RF.cameras()
SIDE = spec["side"]
HULL = [176, 650, 432, 765]
FIG = SIDE["ground"] - SIDE["top"]
try:
    font, mono = ImageFont.truetype("arial.ttf", 22), ImageFont.truetype("consola.ttf", 20)
except OSError:
    font = mono = ImageFont.load_default()
RED, CYAN, YELLOW, GREEN = (255, 50, 40), (0, 230, 255), (255, 230, 0), (90, 255, 120)
COL = {"red": RED, "cyan": CYAN, "yellow": YELLOW, "green": GREEN}


def fit(img, h):
    return img.resize((max(1, round(img.width * h / img.height)), h), Image.LANCZOS)


def fitw(img, w):
    return img.resize((w, max(1, round(img.height * w / img.width))), Image.LANCZOS)


def label(img, text):
    out = Image.new("RGB", (img.width, img.height + 34), (24, 24, 24))
    out.paste(img, (0, 34))
    ImageDraw.Draw(out).text((8, 5), text, fill=(235, 235, 235), font=font)
    return out


def row(images, gap=8):
    out = Image.new("RGB", (sum(i.width for i in images) + gap * (len(images) - 1), max(i.height for i in images)), (24, 24, 24))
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


def in_box(img, box, lines=(), segs=(), marks=(), width=3):
    img = img.copy()
    k = img.width / (box[2] - box[0])
    d = ImageDraw.Draw(img)
    for u0, v0, u1, v1 in segs:
        d.line([((u0 - box[0]) * k, (v0 - box[1]) * k), ((u1 - box[0]) * k, (v1 - box[1]) * k)], fill=CYAN, width=max(1, width // 2))
    for colour, pts in lines:
        d.line([((x - box[0]) * k, (y - box[1]) * k) for x, y in pts], fill=COL[colour], width=width)
    for (x, y), c in marks:
        x, y = (x - box[0]) * k, (y - box[1]) * k
        d.ellipse([x - 7, y - 7, x + 7, y + 7], outline=c, width=3)
    return img


def text_panel(lines, w, h):
    img = Image.new("RGB", (w, h), (24, 24, 24))
    ImageDraw.Draw(img).text((14, 14), "\n".join(lines), fill=(235, 235, 235), font=mono, spacing=7)
    return img


def view(box):
    return sheet.crop(tuple(box))


def render(stem, back=(96, 100, 108, 255)):
    img = Image.open(src / stem).convert("RGBA")
    return Image.alpha_composite(Image.new("RGBA", img.size, back), img).convert("RGB")


def alpha(stem, size):
    return np.asarray(Image.open(src / stem).convert("RGBA").resize(size, Image.LANCZOS))[:, :, 3] > 127


def curve_miss(stage):
    """How far our silhouette's upper edge stands from the traced curve in the side view: for each point of the curve
    the distance to the nearest edge pixel of our mask (side camera, the sheet's pixels, the mask at 8x). The dorsal
    battery's stretch of the curve is left out of the full build's score: the banks stand on the line there, as the
    sheet's do."""
    S = 8
    box = cams["side"]["box"]
    m = alpha(f"{stage}_sil_side.png", ((box[2] - box[0]) * S, (box[3] - box[1]) * S))[:(HULL[3] - box[1]) * S]
    edge = m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))
    ey, ex = np.nonzero(edge)
    e = np.stack([ex, ey], 1).astype(float)
    s = np.arange(0.1, RF.CURVE.length - 0.1, 0.05)
    yz = RF.CURVE.at(s)
    keep = np.ones(len(s), bool)
    if stage == "full":
        for bank in RF.BANKS:
            keep &= ~((yz[:, 0] > bank["yh"] - 0.75) & (yz[:, 0] < bank["yh"] + 0.75))
        keep &= yz[:, 0] > -2.2            # the tail's jet bell
    pts = (RF.SHEET.px(yz[keep]) - np.array(box[:2])) * S
    d = np.array([np.linalg.norm(e - p, axis=1).min() for p in pts]) / S
    return {"mean_px": round(float(d.mean()), 2), "p90_px": round(float(np.percentile(d, 90)), 2), "max_px": round(float(d.max()), 2), "mean_m": round(float(d.mean()) / RF.K, 3), "max_m": round(float(d.max()) / RF.K, 3),
            "share_scored": round(float(keep.mean()), 2)}


def seam_lines():
    """The hull's plates as authored: each free cage's outline (green) and its creases (yellow) on the sheet's side view."""
    out = []
    for spec in RF.hull_plates():
        verts, faces, creases, pins, _ = RF.plate_cage(spec)
        nr, nc = len(spec["rows"]), len(spec["cols"])
        ring = [r * nc + k for r, k in [(0, k) for k in range(nc)] + [(r, nc - 1) for r in range(1, nr)] + [(nr - 1, k) for k in range(nc - 2, -1, -1)] + [(r, 0) for r in range(nr - 2, -1, -1)]]
        px = lambda i: tuple(float(v) for v in RF.SHEET.px(verts[i][1:]))                # noqa: E731
        out.append(("green", [px(i) for i in ring]))
        out += [("yellow", [px(a), px(b)]) for a, b, _ in creases]
    return out


scores = {}
curve = [("red", [tuple(p) for p in SIDE["curve"]])]
W = 1200
# --- the profile sheet -------------------------------------------------------------------------------------------------
crop = fitw(view(HULL), W)
cells = [label(in_box(crop, HULL, lines=curve, width=3), "sheet 38, SIDE view: the character curve (red): canopy and the deck under the banks by hand, the rest by mask")]
names = {"volume": "ours BEFORE plating: one closed mass, the same curve (red)", "plates": "ours AFTER plating: free cages lapped over the core, the same curve (red)", "full": "ours AFTER plating, in the build: the same curve (red)"}
notes = []
for stage in ("volume", "plates", "full"):
    if (src / f"{stage}_profile.png").exists():
        scores[stage] = v = curve_miss(stage)
        cells.append(label(in_box(fitw(render(f"{stage}_profile.png"), W), HULL, lines=curve, width=3), names[stage]))
        notes.append(f"{stage:7s} mean {v['mean_px']:.2f} px ({100 * v['mean_m']:.1f} cm)  p90 {v['p90_px']:.2f}  max {v['max_px']:.2f} px ({100 * v['max_m']:.1f} cm)  over {v['share_scored']:.2f} of the curve")
low = [label(in_box(crop, HULL, lines=curve + seam_lines(), width=2), "the plate map: each free cage's outline as authored (green) and its creases (yellow)")]
segs = []
if (src / "full_edges_side.json").exists():
    segs = [e["seg"] for e in json.loads((src / "full_edges_side.json").read_text(encoding="utf-8"))]
    low.append(label(in_box(Image.new("RGB", crop.size, (30, 32, 36)), HULL, lines=curve, segs=segs, width=3), "our built plate edges at the side camera (cyan) under the curve (red)"))
    scores["curve_on_built_edges"] = on = fitshell.along([tuple(p) for p in SIDE["curve"]], segs, FIG)
    notes += ["", f"curve on built edges (fitshell.along): on {on['on']:.2f}, run {on['run']:.2f}, off {on['off']:.2f}% H"]
body = ["the traced curve against our silhouette's upper edge,", f"side camera, sheet pixels (1 px = {100 / RF.K:.1f} cm):", ""] + notes + ["", "The side camera is set, not solved: square-on,", f"{RF.K:.1f} px a metre. The hull is on the sheet's pixels;", f"the hips stand {RF.SHIFT} m ahead of the sheet's, on column {RF.SIDE.u0:.0f}",  "(image 43: the body back over the hips).",
        "In the full build the dorsal banks stand on the", "curve (prompt: on the rear spine) and are not scored."]
low.append(text_panel(body, W, crop.height + 34))
stack([row(cells[:2]), row(cells[2:]), row(low[:2]), row(low[2:])]).save(dst / "raptor_profile.png")

# --- the character close-up ---------------------------------------------------------------------------------------------
NOSE = [176, 664, 300, 756]
cells = [label(in_box(fitw(view(NOSE), 1100), NOSE, lines=curve, width=3), "sheet 38, SIDE: the nose and recessed cockpit, the curve (red)")]
if (src / "full_profile.png").exists():
    full = render("full_profile.png")
    k = full.width / (HULL[2] - HULL[0])
    cells.append(label(in_box(fitw(full.crop((0, round((NOSE[1] - HULL[1]) * k), round((NOSE[2] - HULL[0]) * k), round((NOSE[3] - HULL[1]) * k))), 1100), NOSE, lines=curve, width=3), "ours, side camera: the same curve (red)"))
row(cells).save(dst / "raptor_character.png")

# --- vs concept ----------------------------------------------------------------------------------------------------------
H = 900
rows = []
for pair in (("hero", "side"), ("front", "rear")):
    cells = []
    for tag in pair:
        box = cams[tag]["box"]
        c = fit(view(box), H)
        o = render(f"full_{tag}.png", (150, 156, 164, 255)).resize(c.size, Image.LANCZOS)
        cells += [label(c, f"sheet 38, {tag} view"), label(o, f"ours, {tag} camera, pose '{RF.VIEW_POSE[tag]}'"), label(Image.blend(c, o, 0.5), "laid over")]
    rows.append(row(cells))
second = Image.open(Path(os.environ["MECH_CONCEPTS"]) / spec["second"]["sheet"]).convert("RGB")
cells = [label(fit(second, H), "image 43: the second output of the same prompt (hero only)")]
if (src / "full_v43.png").exists():
    ours = Image.open(src / "full_v43.png").convert("RGB")
    ours = ours.crop((round(0.2 * ours.width), round(0.2 * ours.height), round(0.88 * ours.width), round(0.88 * ours.height)))
    cells.append(label(fit(ours, H), "ours at 43's view (set by eye: azimuth -62, eye 1.5 m, 35 mm), pose 'hero'"))
first = Path(os.environ.get("RAPTOR_FIRST", r"F:\aeth-wt\fable-raptor\out\raptor")) / "full_hero.png"
if first.exists():
    img = Image.open(first).convert("RGBA")
    cells.append(label(fit(Image.alpha_composite(Image.new("RGBA", img.size, (150, 156, 164, 255)), img).convert("RGB"), H), "the first pass (8c41d77) at sheet 38's hero camera"))
rows.append(row(cells))
stack(rows).save(dst / "raptor_vs_concept.png")

# --- balance -------------------------------------------------------------------------------------------------------------
if (src / "raptor_balance.json").exists() and (src / "full_balance.png").exists():
    bal = json.loads((src / "raptor_balance.json").read_text(encoding="utf-8"))
    scores["balance"] = {k: v for k, v in bal.items() if k not in ("groups", "support", "sole")}
    box = cams["side"]["box"]
    img = fitw(render("full_balance.png", (150, 156, 164, 255)), 1400)
    k = img.width / (box[2] - box[0])
    d = ImageDraw.Draw(img)
    at = lambda y, z: tuple((np.array(RF.SIDE.px((y, z))) - box[:2]) * k)                      # noqa: E731
    cy, cz = bal["com"][1], bal["com"][2]
    for poly, colour, w, z in ((bal["sole"], YELLOW, 5, -0.07), (bal["support"], GREEN, 11, 0.0)):
        ys = [q[1] for q in poly]
        d.line([at(min(ys), z), at(max(ys), z)], fill=colour, width=w)
    d.line([at(cy, cz), at(cy, -0.12)], fill=RED, width=3)
    u, v = at(cy, cz)
    d.ellipse([u - 16, v - 16, u + 16, v + 16], outline=RED, width=5)
    d.line([(u - 24, v), (u + 24, v)], fill=RED, width=3)
    d.line([at(0.0, RF.HIP[1] + 0.9), at(0.0, -0.12)], fill=CYAN, width=2)
    side = label(img, "standing pose, side camera: centre of mass (red, its plumb line), the hips' column (cyan), hard contact under the feet (green), the whole sole (yellow)")
    plan = Image.new("RGB", (700, img.height), (30, 32, 36))
    d = ImageDraw.Draw(plan)
    sc = 100.0
    pt = lambda x, y: (350 + sc * x, 0.62 * plan.height - sc * y)                             # noqa: E731
    d.line([pt(-3, 0), pt(3, 0)], fill=CYAN, width=1)
    d.line([pt(0, -2.6), pt(0, 5)], fill=(90, 90, 90), width=1)
    for poly, colour in ((bal["sole"], YELLOW), (bal["support"], GREEN)):
        d.line([pt(*q) for q in poly + poly[:1]], fill=colour, width=3)
    u, v = pt(bal["com"][0], cy)
    d.ellipse([u - 10, v - 10, u + 10, v + 10], outline=RED, width=4)
    d.text((12, 10), "plan, nose up; 1 m = 100 px\nthe hips' axis (cyan)", fill=(235, 235, 235), font=mono)
    body = [f"centre of mass (uniform density): y {cy:+.2f} m ahead of the hips, z {cz:.2f} m, x {bal['com'][0]:+.2f}", f"volume {bal['volume_m3']} m3; measured as convex hulls (open meshes): {100 * bal['hulled_share']:.0f}%",
            f"hard contact (within 3 cm of the lowest point), both feet: room fore {bal['fore_m']:+.2f} m, aft {bal['aft_m']:+.2f} m; nearest edge {bal['margin_m']:+.2f} m",
            f"whole sole (within 6 cm): room fore {bal['sole_fore_m']:+.2f} m, aft {bal['sole_aft_m']:+.2f} m", f"ankles {RF.STAND_Y:+.2f} m from the hips; the hull {RF.SHIFT} m back from sheet 38's side view (image 43)", "",
            f"{'group':14s} {'m3':>6s} {'share':>6s} {'y':>6s} {'z':>6s}"] + [f"{g['group']:14s} {g['volume']:6.2f} {g['share']:6.2f} {g['y']:+6.2f} {g['z']:6.2f}" for g in bal["groups"][:12]] + [
            "", "A first cut: every solid weighs the same per m3, and solids that overlap count twice."]
    stack([row([side, label(plan, "support polygon and the centre of mass")]), text_panel(body, 2100, 34 * len(body) + 30)]).save(dst / "raptor_balance.png")

# --- flow lines ------------------------------------------------------------------------------------------------------------
flow = curve + [("green", [tuple(p) for p in RF.HULL.chine_line("upper")]), ("green", [tuple(p) for p in RF.HULL.chine_line("lower")])]
cells = [label(in_box(crop, HULL, lines=flow, width=2), "sheet 38, SIDE: the curve (red) and our two chines (green) over the concept's own plate lines")]
if segs:
    cells.append(label(in_box(fitw(render("full_profile.png"), W), HULL, lines=flow[:1], segs=segs, width=3), "ours: the hull's built edges at the side camera (cyan), the curve (red)"))
    fl = {"curve": scores["curve_on_built_edges"], "upper chine": fitshell.along(flow[1][1], segs, FIG), "lower chine": fitshell.along(flow[2][1], segs, FIG)}
    scores["flow_side"] = fl
    cells.append(text_panel(["lines against the hull's built edges", "(fitshell.along, % of figure height):", "", f"{'line':12s} {'on':>5s} {'run':>5s} {'off':>5s}"] + [f"{k:12s} {v['on']:5.2f} {v['run']:5.2f} {v['off']:5.2f}" for k, v in fl.items()]
                            + ["", "No flow line is traced off the hero view:", "its camera is solved to 17 px rms, too loose", "to score a line by."], 560, crop.height + 34))
stack([row(cells[:1]), row(cells[1:])]).save(dst / "raptor_flowlines.png")

# --- camera and skeleton --------------------------------------------------------------------------------------------------
sk = json.loads((src / "raptor_skeleton.json").read_text(encoding="utf-8"))
cells = []
box = cams["side"]["box"]
marks = {"hip_l": spec["skeleton"]["side"]["hip"], **{f"{k}_l": v for k, v in spec["skeleton"]["side"]["L"].items()}, **{f"{k}_r": v for k, v in spec["skeleton"]["side"]["R"].items()}}
marks = {k: [v[0] - RF.K * RF.SHIFT, v[1]] for k, v in marks.items()}            # the legs' marks carried forward with the hips
proj = sk["views"]["side"]["projected"]
pts = [(tuple(v), YELLOW) for v in marks.values()] + [(tuple(p), CYAN) for p in proj.values()]
miss = [float(np.hypot(*(np.array(proj[k]) - marks[k]))) for k in marks]
scores["side_joints_rms_px"] = round(float(np.sqrt(np.mean(np.square(miss)))), 1)
cells.append(label(in_box(fit(view(box), H), box, marks=pts), f"sheet 38, SIDE: marked joints carried {RF.SHIFT} m forward with the hips (yellow), the kit chain's (cyan); camera set; rms {scores['side_joints_rms_px']:.1f} px"))
cells.append(label(in_box(fit(render("full_side.png"), H), box, marks=pts), "ours"))
box = cams["hero"]["box"]
hm = spec["skeleton"]["views"]["hero"]["joints"]
proj = sk["views"]["hero"]["projected"]
pts = [(tuple(hm[k]), YELLOW) for k in proj] + [(tuple(p), CYAN) for p in proj.values()]
scores["camera_hero_rms"] = round(sk["views"]["hero"]["rms"], 1)
cells.append(label(in_box(fit(view(box), H), box, marks=pts), f"sheet 38, hero: marks (yellow), the hero pose's joints (cyan); the first pass's solved camera carried with the hull; rms {sk['views']['hero']['rms']:.1f} px, the legs' part of it the hips' move"))
cells.append(label(in_box(fit(render("full_hero.png"), H), box, marks=pts), "ours"))
stack([row(cells[:2]), row(cells[2:])]).save(dst / "raptor_camera.png")

# --- components -------------------------------------------------------------------------------------------------------------
crops, labels = spec["components"]["crops"], spec["components"]["labels"]
cells = []
for name, box in crops.items():
    if (src / f"part_{name}.png").exists():
        o = Image.open(src / f"part_{name}.png").convert("RGB")
        m = round(o.width * 0.2)
        cells.append(label(row([fit(view(box), 460), fit(o.crop((m, m, o.width - m, o.height - m)), 460)], 4), f"{labels[name]}: sheet 38 | ours"))
cages = json.loads((src / "raptor_cages.json").read_text(encoding="utf-8")) if (src / "raptor_cages.json").exists() else {}
if cages:
    hullc = [v for k, v in cages.items() if k.startswith("Torso.")]
    share = lambda rows: sum(v["creased"] for v in rows) / sum(v["edges"] for v in rows)      # noqa: E731
    scores["cages"] = {"count": len(cages), "hull": len(hullc), "hull_verts": sum(v["verts"] for v in hullc), "hull_crease_share": round(share(hullc), 3), "all_crease_share": round(share(list(cages.values())), 3),
                       "poles": {k: v["poles"] for k, v in cages.items() if v["poles"]}, "limbs": {k: {"verts": v["verts"], "share": v["share"]} for k, v in cages.items() if not k.startswith("Torso.")}}
if cells:
    stack([row(cells[i:i + 2]) for i in range(0, len(cells), 2)]).save(dst / "raptor_components.png")
(src / "raptor_scores.json").write_text(json.dumps(scores, indent=1), encoding="utf-8")
print(json.dumps(scores, indent=1))
