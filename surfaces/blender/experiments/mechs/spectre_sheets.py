"""Comparison sheets for SPECTRE (third pass) against concept sheet 31 and against its first and second passes. Plain Python
(Pillow, numpy); no Blender.
usage: python spectre_sheets.py      (MECH_OUT, MECH_CONCEPTS as compare.py; SPECTRE_FIRST, SPECTRE_SECOND: the earlier passes' renders)
Reads MECH_OUT/spectre/ (spectre.py's renders); writes under MECH_OUT/compare/:
  spectre_camera.png      each view of the sheet with its marks (yellow) and the layout's points, in that view's pose,
                          through the solved camera (cyan)
  spectre_flowlines.png   the hero view with its traced lines (red) | our render with the same lines (red), the built
                          runs projected through the camera (yellow) and every built edge the camera sees (cyan)
  spectre_vs_concept.png  hero, rear and side: concept | ours at the solved camera, in that view's pose | our outline on the concept
  spectre_character.png   the brow: concept crop | ours in the same pixels, traced (red) and built (yellow) lines on both
  spectre_components.png  per component: the sheet's inset | the hero's crop | ours alone at the hero camera
  spectre_fit.png         the hull's lifted points (green rings: the pixels they were lifted from) and the hard cages'
                          wires through the cameras; the fitted soft cages with brokkr_reference.fit_shell's readings
  spectre_before_after.png  concept | first pass | second pass | third pass, the three views and five crops of the hero
The rear view is compared MIRRORED as well as drawn: the sheet's rear view puts the rack on the other shoulder than
its hero and side views do (spectre_skel's header), and the build follows the hero.
Scores go to MECH_OUT/spectre/spectre_scores.json: per traced line, the mean distance in pixels from the line to the
built run that answers it."""
import json, os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

import spectre_skel as SS

out_root = Path(os.environ["MECH_OUT"])
src, dst = out_root / "spectre", out_root / "compare"
dst.mkdir(parents=True, exist_ok=True)
sheet = Image.open(Path(os.environ["MECH_CONCEPTS"]) / "31.webp").convert("RGB")
cams = json.loads((src / "spectre_cameras.json").read_text(encoding="utf-8"))
build = json.loads((src / "spectre_build.json").read_text(encoding="utf-8"))
edges = json.loads((src / "spectre_edges.json").read_text(encoding="utf-8"))
core = SS._core()
try:
    font = ImageFont.truetype("arial.ttf", 22)
except OSError:
    font = ImageFont.load_default()
RED, CYAN, YELLOW = (255, 50, 40), (0, 230, 255), (255, 230, 0)
BG = (150, 155, 160)


def fit(img, h):
    return img.resize((max(1, round(img.width * h / img.height)), h), Image.LANCZOS)


def label(img, text):
    o = Image.new("RGB", (img.width, img.height + 34), (24, 24, 24))
    o.paste(img, (0, 34))
    ImageDraw.Draw(o).text((8, 5), text, fill=(235, 235, 235), font=font)
    return o


def row(images, gap=8):
    o = Image.new("RGB", (sum(i.width for i in images) + gap * (len(images) - 1), max(i.height for i in images)), (24, 24, 24))
    x = 0
    for i in images:
        o.paste(i, (x, 0))
        x += i.width + gap
    return o


def stack(rows, gap=8):
    o = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows) + gap * (len(rows) - 1)), (24, 24, 24))
    y = 0
    for r in rows:
        o.paste(r, (0, y))
        y += r.height + gap
    return o


def ours(name):
    img = Image.open(src / name).convert("RGBA")
    bg = Image.new("RGBA", img.size, BG + (255,))
    bg.alpha_composite(img)
    return bg.convert("RGB")


def draw(img, box, lines=(), color=RED, width=3, segs=(), marks=(), mark_color=YELLOW):
    img = img.copy()
    k = img.width / (box[2] - box[0])
    d = ImageDraw.Draw(img)
    P = lambda q: ((q[0] - box[0]) * k, (q[1] - box[1]) * k)  # noqa: E731
    for u0, v0, u1, v1 in segs:
        d.line([P((u0, v0)), P((u1, v1))], fill=CYAN, width=1)
    for pts in lines:
        d.line([P(q) for q in pts], fill=color, width=width)
    for q in marks:
        x, y = P(q)
        d.ellipse([x - 5, y - 5, x + 5, y + 5], outline=mark_color, width=2)
    return img


def crop(box, h):
    return fit(sheet.crop(tuple(box)), h)


# --- camera ---------------------------------------------------------------------------------------------------------------
panels = []
for tag, cam in cams.items():
    world = SS.points(tag)
    box = cam["box"]
    img = crop(box, 760)
    marks = SS.MARKS[tag]
    held = [k for k in marks if k in cam["residuals"]]
    img = draw(img, box, marks=[marks[k] for k in held])
    img = draw(img, box, marks=[list(p) for p in core.project(cam, [world[k] for k in marks])], mark_color=CYAN)
    text = f"{tag}: {len(held)} marks, rms {cam['rms']:.1f} px ({100 * cam['rms'] / cam['height_px']:.1f}% of the figure), lens {cam['lens']:.0f} mm" + (" (held)" if tag != "hero" or cam.get("free_lens") else "")
    panels.append(label(img, text))
note = f"yellow: marked on the sheet; cyan: the layout, in the view's own pose, through the solved camera. The hero's left leg is in the solve. Hero lens held at {cams['hero']['lens']:.0f} mm (free: {cams['hero']['free_lens']['lens']:.0f}, band {cams['hero']['free_lens']['band'][0]:.0f} to {cams['hero']['free_lens']['band'][1]:.0f})"
label(row(panels), note).save(dst / "spectre_camera.png")

# --- flow lines -----------------------------------------------------------------------------------------------------------
HERO = cams["hero"]["box"]
built = build["built_lines"]


def gap(line, target, n=40):
    """Mean distance in pixels from points along a traced line to a built polyline."""
    a = np.asarray(line, float)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(a, axis=0), axis=1))])
    pts = np.stack([np.interp(np.linspace(0, d[-1], n), d, a[:, k]) for k in range(2)], 1)
    t = np.asarray(target, float)
    best = np.full(n, 1e9)
    for p, q in zip(t[:-1], t[1:]):
        v = q - p
        s = np.clip(((pts - p) @ v) / max(v @ v, 1e-9), 0, 1)
        best = np.minimum(best, np.linalg.norm(pts - (p + s[:, None] * v), axis=1))
    return float(best.mean())


ANSWERS = {k: k for k in SS.FLOW}
scores = {k: round(gap(SS.FLOW[k], built[v]), 1) for k, v in ANSWERS.items()}
(src / "spectre_scores.json").write_text(json.dumps({"flow_px": scores, "figure_px": cams["hero"]["height_px"], "cameras": {t: c["rms"] for t, c in cams.items()}}, indent=1), encoding="utf-8")
print("FLOW", scores)
hero_ours = ours("full_hero.png")
segs = [e["seg"] for e in edges]
a = draw(crop(HERO, 900), HERO, lines=SS.FLOW.values())
b = draw(fit(hero_ours, 900), HERO, segs=segs)
b = draw(b, HERO, lines=built.values(), color=YELLOW, width=2)
b = draw(b, HERO, lines=SS.FLOW.values(), width=2)
label(row([label(a, "concept: the long lines, traced (red); brow is the character line"), label(b, "ours: traced (red), built creases through the camera (yellow), built edges (cyan)")]),
      "flow, mean px from traced line to the built crease: " + ", ".join(f"{k} {v}" for k, v in scores.items())).save(dst / "spectre_flowlines.png")

# --- vs concept -------------------------------------------------------------------------------------------------------------
rows = []
for tag, h in (("hero", 900), ("rear", 700), ("side", 700)):
    box = cams[tag]["box"]
    c = crop(box, h)
    o = fit(ours(f"full_{tag}.png"), h)
    sil = fit(Image.open(src / f"full_sil_{tag}.png").convert("L"), h).point(lambda v: 255 if v > 127 else 0)
    rim = Image.eval(sil.filter(ImageFilter.FIND_EDGES), lambda v: 255 if v > 40 else 0).filter(ImageFilter.MaxFilter(3))
    over = c.copy()
    over.paste(Image.new("RGB", c.size, CYAN), (0, 0), rim.resize(c.size))
    cells = [label(c, f"concept, {tag}")]
    if tag == "rear":           # the sheet's rear view disagrees with its hero about the shoulders' sides: compared mirrored, side for side
        c = c.transpose(Image.FLIP_LEFT_RIGHT)
        over = c.copy()
        over.paste(Image.new("RGB", c.size, CYAN), (0, 0), rim.resize(c.size))
        cells.append(label(c, "concept, rear, MIRRORED (rack on the hero's shoulder)"))
    rows.append(row(cells + [label(o.resize(c.size), f"ours, the solved camera, the {tag} view's pose"), label(over, "our silhouette's outline on the concept" + (" (mirrored)" if tag == "rear" else ""))]))
stack(rows).save(dst / "spectre_vs_concept.png")

# --- character --------------------------------------------------------------------------------------------------------------
C = SS.CHARACTER
lines = [SS.FLOW[k] for k in ("brow", "ridge", "shoulder", "chine")]
mine = [built[k] for k in ("brow", "ridge", "shoulder", "chine")]
a = draw(crop(C, 700), C, lines=lines, width=2)
o = fit(ours("spectre_character.png"), 700)
b = draw(draw(o, C, lines=mine, color=YELLOW, width=2), C, lines=lines, width=2)
label(row([label(crop(C, 700), "concept: the brow"), label(a, "traced"), label(b, "ours: traced (red), built creases (yellow)"), label(o, "ours")]),
      "the character line: the roof's edge, from behind the pods down to the visor's rear end and along the slit's top to the brow's tip; with it the ridge, the shoulder line and the chine").save(dst / "spectre_character.png")

# --- components -------------------------------------------------------------------------------------------------------------
cells = []
for tag, spec in SS.COMPONENTS.items():
    parts = ([label(crop(spec["inset"], 380), "inset")] if spec["inset"] else []) + [label(crop(spec["box"], 380), "hero"), label(fit(ours(f"spectre_part_{tag}.png"), 380), "ours, alone")]
    cells.append(label(row(parts), spec["label"]))
stack([row(cells[:2]), row(cells[2:4]), row(cells[4:])]).save(dst / "spectre_components.png")

# --- the fits ----------------------------------------------------------------------------------------------------------------
import spectre_cages as CG
sys_path_work = Path(__file__).resolve().parent
fits = json.loads(CG.FITS.read_text(encoding="utf-8")) if CG.FITS.exists() else {}


def wires(view, box, k, names, traces):
    """A crop of a view, k times, with cages' wires (cyan, creases red) and traced lines (green)."""
    import math
    import splayleg as SL
    c = sheet.crop(tuple(box)).resize(((box[2] - box[0]) * k, (box[3] - box[1]) * k), Image.LANCZOS)
    d = ImageDraw.Draw(c)
    px = lambda q: ((q[0] - box[0]) * k, (q[1] - box[1]) * k)  # noqa: E731

    def leg(link):
        ch = SS.legs(view)["R"]
        down, fwd, thigh, pin = SL._basis(SS.POSES[view]["R"], 1.0)
        o, z = {"thigh": (ch["abduct"], thigh)}[link]
        x = -pin
        y = np.cross(z, x)
        return lambda p: o - p[0] * x + p[1] * y + p[2] * z
    for name in names:
        spec = CG.CAGES[name]()
        doc = CG.sheet(spec)
        hard = {tuple(sorted((a, b))) for a, b, w in spec["creases"]}
        places = [leg("thigh")] if name == "thigh" else [(lambda p, m=m: np.array(SS.hull_point([m * p[0], p[1], p[2]], view))) for m in ((1, -1) if spec.get("mirror") or name == "cheek" else (1,))]
        for place in places:
            uv = core.project(cams[view], [list(place(v)) for v in spec["verts"]])
            for f in doc["faces"]:
                for i in range(len(f)):
                    a, b = f[i], f[(i + 1) % len(f)]
                    d.line([px(uv[a]), px(uv[b])], fill=RED if tuple(sorted((a, b))) in hard else CYAN, width=2 if tuple(sorted((a, b))) in hard else 1)
    for line in traces:
        d.line([px(q) for q in line], fill=(60, 255, 60), width=2)
    if view == "hero" and "roof" in names:
        for _, pixel in SS.HULLPTS.values():
            if pixel:
                x, y = px(pixel)
                d.ellipse([x - 6, y - 6, x + 6, y + 6], outline=(60, 255, 60), width=2)
    return c


def reading(name):
    f = fits.get(name, {})
    if f.get("refused"):
        return f"{name}: REFUSED, {f['refused'][:110]}"
    held = sum(1 for p in f.get("points", []) if p["prior_share"] >= 0.2)
    return f"{name}: " + "; ".join(f"{t['run']} ({t['view']}) {t.get('unexplained_px', 0):.1f} px" for t in f.get("traces", [])) + f"; {len(f.get('points', []))} vertices moved up to {max((p['moved_m'] for p in f.get('points', [])), default=0):.2f} m, {held} held in depth by the blocking"


tr = lambda names, view: [t["line"] for n in names for t in SS.TRACES.get(n, []) if t["view"] == view]  # noqa: E731
HULLC = ["roof", "cheek", "jaw", "flank"]
panels = [label(fit(wires("hero", (290, 20, 560, 200), 4, HULLC, []), 560), "the hull's hard cages, hero; rings: the pixels its points were lifted from"),
          label(fit(wires("side", (870, 385, 970, 470), 8, HULLC, []), 560), "the same cages in the side view (not fitted to it)"),
          label(fit(wires("side", (790, 375, 900, 450), 8, ["pod_prow"], tr(["pod_prow"], "side")), 560), "pod, side"),
          label(fit(wires("rear", (930, 20, 1024, 140), 8, ["pod_prow"], tr(["pod_prow"], "rear")), 560), "pod, rear"),
          label(fit(wires("hero", (240, 240, 420, 420), 4, ["thigh"], tr(["thigh"], "hero")), 560), "thigh's leaf, hero"),
          label(fit(wires("side", (805, 470, 930, 580), 6, ["thigh"], tr(["thigh"], "side")), 560), "thigh's leaf, side")]
out = row(panels)
for name in ("thigh", "pod_prow"):
    out = label(out, reading(name))
out = label(out, "hull points lifted off the hero, px off their pixels: " + "  ".join(f"{k} {du:+.0f},{dv:+.0f}" for k, (du, dv) in SS.hull_check(cams).items()))
label(out, "the hull's plates are HARD cages whose corners are lifted off the hero through its camera (green rings); the pod and the thigh's leaf are fitted by brokkr_reference.fit_shell to traced edges (green lines). Cyan: cage wires; red: creases").save(dst / "spectre_fit.png")

# --- before and after ---------------------------------------------------------------------------------------------------------
first, second = Path(os.environ.get("SPECTRE_FIRST", "")), Path(os.environ.get("SPECTRE_SECOND", ""))
if first.is_dir() and second.is_dir():
    def then(root, name):
        img = Image.open(root / name).convert("RGBA")
        bg = Image.new("RGBA", img.size, BG + (255,))
        bg.alpha_composite(img)
        return bg.convert("RGB")
    rows = []
    for tag, h in (("hero", 760), ("rear", 620), ("side", 620)):
        c = crop(cams[tag]["box"], h)
        rows.append(row([label(c, f"concept, {tag}")] + ([label(c.transpose(Image.FLIP_LEFT_RIGHT), "concept, rear, mirrored")] if tag == "rear" else [])
                        + [label(then(first, f"full_{tag}.png").resize(c.size, Image.LANCZOS), "first pass"), label(then(second, f"full_{tag}.png").resize(c.size, Image.LANCZOS), "second pass"),
                           label(ours(f"full_{tag}.png").resize(c.size, Image.LANCZOS), "third pass")]))
    HB = cams["hero"]["box"]
    passes = [("first", then(first, "full_hero.png")), ("second", then(second, "full_hero.png")), ("third", ours("full_hero.png"))]

    def cut(img, box, h=330):
        k = img.width / (HB[2] - HB[0])
        return fit(img.crop((round(box[0] * k), round(box[1] * k), round(box[2] * k), round(box[3] * k))), h)
    cells = []
    for title, box in (("cockpit: brow, slit, cheek facet", [290, 80, 480, 200]), ("the long gun", [20, 190, 330, 430]), ("the drum gun and its muzzle", [440, 190, 690, 370]),
                       ("lower leg: shank and hock", [250, 400, 440, 620]), ("foot: hinged toe pads", [180, 560, 420, 700])):
        cells.append(label(row([label(crop(box, 330), "concept")] + [label(cut(img, box), name) for name, img in passes]), title))
    stack(rows + [row(cells[:2]), row(cells[2:4]), row(cells[4:])]).save(dst / "spectre_before_after.png")
print("sheets written to", dst)
