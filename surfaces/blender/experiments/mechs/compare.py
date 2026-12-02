"""Comparison sheets for a mech against the operator's concept sheet. Plain Python (Pillow), no Blender.
usage: python compare.py <name> [quick]
Reads concepts.json beside this file, the concept from MECH_CONCEPTS, renders from MECH_OUT/<name>/ (the `q_` set
with `quick`). Writes, under MECH_OUT/compare/:
  <name>_vs_concept.png   concept hero | ours | concept rear | ours
  <name>_silhouette.png   black fills: the concept's hero outline (hand-traced, in concepts.json) | ours at the same
                          view | both laid over each other at one height, feet together (concept red, ours blue);
                          and, where the sheet carries a front silhouette icon, that icon against our front view
  <name>_joints.png       each joint inset of the sheet beside the same view of the build
  <name>_trace.png        the traced outline drawn on the concept, to check the trace itself
  <name>_components.png   each component crop of the sheet (concepts.json "components") beside that part built alone
                          (part_bench.py)
  <name>_proportions.png  the concept's rear and hero views with their marked skeleton (concepts.json) drawn on,
                          each beside the build's same view with its own joints projected on (<name>_skeleton.json,
                          from mechlib.field_views), and skeleton.table() of each pair: joint heights, spans and
                          segment lengths in figure heights
  <name>_match.png        per scored part (concepts.json "masks"): the crop with its hand-traced mask drawn on | that
                          part built alone at the matched camera | the two masks over each other (concept red, ours
                          blue), with the match score; the scores go to <name>_scores.json, and a
                          <name>_scores_before.json beside it is printed next to them
  <name>_camera.png       the solved hero and rear cameras (camsolve): marked joints against the build's reprojected
  <name>_chest_head.png   the concept's chest crop | the chest and head alone at the solved hero camera in the same
                          frame, the operator's two lines and the built edges of the breast, plate and helmet on both
  <name>_pauldron.png     the left pauldron and the right shoulder's battery, each alone at the solved hero camera
                          beside its crop, the operator's line and the part's built edges on both; under them the
                          shoulders from behind, the concept's rear view beside ours at the solved rear camera
  <name>_flowlines.png    the operator's markup | our hero render with her strokes and our built edges | the scores
                          (fitshell.along), this round beside any earlier rounds named in MECH_PRIOR
  <name>_hip.png          the concept's hero-view hips beside the same region of our hero render

The match score of a part is the overlap (intersection over union) of two masks: the part's outline traced by hand on
the concept crop, and the same part of the build rendered as a mask at the camera matched to that crop (part_bench.py's
<part>_mask.png: the hero camera's direction onto the part for a crop of the hero view, the inset's own side for an
inset; or, for a "hero" source, mechlib.field_views' <name>_vis_<part>.png, what the hero view shows of the part past
its neighbours). The two are laid over each other at the best of one size and one shift (best_overlap): the score
judges shape, turn and proportion at that camera, not where the part stands in the frame or how far the camera was.
A part whose crop it fills, or that runs off its crop, has no outline to trace and no score ("unscored").
MECH_MATCH_ONLY: only the match sheet and scores, from what part_bench.py has rendered."""
import json, os, sys
import numpy as np
import skeleton
import fitshell
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

name, quick = sys.argv[1], len(sys.argv) > 2
here = Path(__file__).resolve().parent
spec = json.loads((here / "concepts.json").read_text(encoding="utf-8"))[name]
out_root = Path(os.environ["MECH_OUT"])
assert out_root.is_absolute()
src, dst = out_root / name, out_root / "compare"
dst.mkdir(parents=True, exist_ok=True)
sheet = Image.open(Path(os.environ["MECH_CONCEPTS"]) / spec["sheet"]).convert("RGB")
k = sheet.width / spec["unit"]
stem = "q" if quick else name
try:
    font = ImageFont.truetype("arial.ttf", 22)
except OSError:
    font = ImageFont.load_default()


def crop(box):
    return sheet.crop(tuple(int(v * k) for v in box))


def fit(img, h):
    return img.resize((max(1, round(img.width * h / img.height)), h), Image.LANCZOS)


def row(images, h, gap=8, bg=(24, 24, 24)):
    images = [fit(i.convert("RGB"), h) for i in images]
    canvas = Image.new("RGB", (sum(i.width for i in images) + gap * (len(images) - 1), h), bg)
    x = 0
    for i in images:
        canvas.paste(i, (x, 0))
        x += i.width + gap
    return canvas


def stack(rows, gap=8, bg=(24, 24, 24)):
    w = max(r.width for r in rows)
    canvas = Image.new("RGB", (w, sum(r.height for r in rows) + gap * (len(rows) - 1)), bg)
    y = 0
    for r in rows:
        canvas.paste(r, (0, y))
        y += r.height + gap
    return canvas


def label(img, text):
    img = img.convert("RGB")
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, img.width, 30), fill=(0, 0, 0))
    d.text((8, 3), text, fill=(235, 235, 235), font=font)
    return img


def trimmed(mask):
    """A mask (L, 255 inside) cut to its own bounds."""
    return mask.crop(mask.getbbox())


def outline_mask():
    x0, y0, x1, y1 = spec["hero"]
    m = Image.new("L", (int((x1 - x0) * k), int((y1 - y0) * k)), 0)
    ImageDraw.Draw(m).polygon([((x - x0) * k, (y - y0) * k) for x, y in spec["outline"]], fill=255)
    return trimmed(m)


def render_mask(tag):
    return trimmed(Image.open(src / f"{name}_sil_{tag}.png").split()[-1].point(lambda v: 255 if v > 96 else 0))


def black(mask, h, pad=30):
    m = fit(mask, h)
    canvas = Image.new("RGB", (m.width + 2 * pad, h + 2 * pad), (255, 255, 255))
    canvas.paste((0, 0, 0), (pad, pad), m)
    return canvas


def overlay(a, b, h, pad=30):
    """Two masks at one height, bottoms and centres together: a red, b blue, both purple."""
    a, b = fit(a, h), fit(b, h)
    w = max(a.width, b.width) + 2 * pad
    ca, cb = Image.new("L", (w, h + 2 * pad), 0), Image.new("L", (w, h + 2 * pad), 0)
    ca.paste(a, ((w - a.width) // 2, pad))
    cb.paste(b, ((w - b.width) // 2, pad))
    inv = lambda m: m.point(lambda v: 255 - v)
    both = Image.merge("RGB", (inv(cb), inv(Image.composite(ca, cb, ca)), inv(ca)))      # a only: red; b only: blue; both: dark
    inter = sum(1 for p, q in zip(ca.getdata(), cb.getdata()) if p and q)
    union = sum(1 for p, q in zip(ca.getdata(), cb.getdata()) if p or q)
    return both, inter / max(union, 1), a.width / a.height, b.width / b.height


def best_overlap(a, b, n=220):
    """Two masks (L images) at their best common size and place: a is set to n px on its longer side, b resized over
    0.7 to 1.4 of the size that gives it a's area and shifted about a's centre of area. Returns (overlap, a's canvas,
    b's canvas at the best fit) as arrays of bool. A coarse grid, then a fine one about its best."""
    a, b = trimmed(a), trimmed(b)
    k = n / max(a.size)
    a = np.asarray(a.resize((max(1, round(a.width * k)), max(1, round(a.height * k))), Image.LANCZOS)) > 127
    pad = n
    A = np.zeros((a.shape[0] + 2 * pad, a.shape[1] + 2 * pad), bool)
    A[pad:pad + a.shape[0], pad:pad + a.shape[1]] = a
    ys, xs = np.nonzero(A)
    cy, cx, area = ys.mean(), xs.mean(), len(ys)
    b_area = (np.asarray(b) > 127).sum()
    base = (area / max(b_area, 1)) ** 0.5

    def placed(scale, dx, dy):
        w, h = max(1, round(b.width * base * scale)), max(1, round(b.height * base * scale))
        m = np.asarray(b.resize((w, h), Image.LANCZOS)) > 127
        my, mx = np.nonzero(m)
        y0, x0 = round(cy - my.mean() + dy), round(cx - mx.mean() + dx)
        B = np.zeros_like(A)
        ya, xa = max(y0, 0), max(x0, 0)
        yb, xb = min(y0 + h, B.shape[0]), min(x0 + w, B.shape[1])
        if ya < yb and xa < xb:
            B[ya:yb, xa:xb] = m[ya - y0:yb - y0, xa - x0:xb - x0]
        return B

    def score(B):
        return (A & B).sum() / max((A | B).sum(), 1)
    best = (-1.0, 1.0, 0, 0)
    for scale in np.arange(0.7, 1.41, 0.05):
        for dx in range(-40, 41, 8):
            for dy in range(-40, 41, 8):
                best = max(best, (score(placed(scale, dx, dy)), scale, dx, dy))
    _, s0, x0, y0 = best
    for scale in np.arange(s0 - 0.04, s0 + 0.041, 0.02):
        for dx in range(x0 - 6, x0 + 7, 2):
            for dy in range(y0 - 6, y0 + 7, 2):
                best = max(best, (score(placed(scale, dx, dy)), scale, dx, dy))
    B = placed(*best[1:])
    return float(best[0]), A, B


def traced(polygons, box, kk, zoom=4):
    """Polygons in sheet units as a mask of the crop `box`, `zoom` times the sheet's pixels."""
    x0, y0, x1, y1 = box
    m = Image.new("L", (int((x1 - x0) * kk * zoom), int((y1 - y0) * kk * zoom)), 0)
    for poly in polygons:
        ImageDraw.Draw(m).polygon([((x - x0) * kk * zoom, (y - y0) * kk * zoom) for x, y in poly], fill=255)
    return m


def two_masks(A, B, h):
    """best_overlap's canvases as a picture: concept only red, ours only blue, both dark, cut to what is drawn."""
    rgb = np.full(A.shape + (3,), 255, np.uint8)
    rgb[A & ~B], rgb[B & ~A], rgb[A & B] = (230, 60, 60), (60, 90, 230), (50, 50, 50)
    ys, xs = np.nonzero(A | B)
    img = Image.fromarray(rgb).crop((xs.min() - 8, ys.min() - 8, xs.max() + 8, ys.max() + 8))
    return fit(img, h)


def match_sheet(hero):
    """The match score of every traced part whose mask the build has rendered, the <name>_match sheet, and (given
    the hero render) the hip sheet."""
    if "masks" not in spec:
        return
    mk = spec["masks"]
    km = sheet.width / mk["unit"]
    before_path = dst / f"{name}_scores_before.json"
    before = json.loads(before_path.read_text(encoding="utf-8")) if before_path.exists() else {}
    scores, cells = {}, []
    sil_path = src / f"{name}_sil_hero.png"
    sil = Image.open(sil_path).split()[-1] if sil_path.exists() else None
    figure_px = sil.getbbox()[3] - sil.getbbox()[1] if sil else 0          # our figure's height in the hero mask's pixels
    concept_px = (spec["skeleton"]["views"]["hero"]["ground"] - spec["skeleton"]["views"]["hero"]["top"]) * sheet.width / spec["skeleton"]["unit"]
    for tag, part in mk["parts"].items():
        path = src / "parts" / f"{tag}_mask.png" if part["source"] == "bench" else src / f"{name}_vis_{tag}.png"
        if not path.exists():
            continue
        ours_mask = Image.open(path).split()[-1].point(lambda v: 255 if v > 96 else 0)
        if not ours_mask.getbbox():
            print(f"MATCH {name} {tag}: our mask is empty")
            continue
        concept_mask = traced(part["polygons"], part["crop"], km)
        iou, A, B = best_overlap(concept_mask, ours_mask)
        scores[tag] = {"overlap": round(iou, 3)}
        text = f"overlap {iou:.2f}"
        if part["source"] == "hero":                                         # how much of the figure the part shows: area over figure height squared
            shown_c = (np.asarray(concept_mask) > 127).sum() / (4 * 4) / concept_px ** 2
            shown_o = (np.asarray(ours_mask) > 127).sum() / (figure_px * ours_mask.height / sil.height) ** 2
            scores[tag].update(shown_concept=round(float(shown_c), 4), shown_ours=round(float(shown_o), 4))
            text += f"; shown {shown_c:.4f} vs ours {shown_o:.4f} H2"
        if tag in before:
            text += f" (before {before[tag]['overlap']:.2f}" + (f", shown {before[tag]['shown_ours']:.4f}" if "shown_ours" in before[tag] else "") + ")"
        print(f"MATCH {name} {tag}: {text}")
        shown = sheet.crop(tuple(int(v * km) for v in part["crop"])).resize(concept_mask.size, Image.LANCZOS)
        for poly in part["polygons"]:
            ImageDraw.Draw(shown).line([((x - part["crop"][0]) * km * 4, (y - part["crop"][1]) * km * 4) for x, y in poly + poly[:1]], fill=(255, 40, 40), width=3)
        render = src / "parts" / f"{tag}.png"
        ours_img = Image.open(render) if part["source"] == "bench" and render.exists() else Image.merge("RGB", (ours_mask.point(lambda v: 255 - v),) * 3).crop(ours_mask.getbbox())
        cells.append(row([label(fit(shown, 520), f"concept: {part.get('label', tag)}, traced"), label(fit(ours_img, 520), "ours: " + tag), label(two_masks(A, B, 520), text)], 520))
    if cells:
        (dst / f"{name}_scores.json").write_text(json.dumps(scores, indent=1), encoding="utf-8")
        half = (len(cells) + 1) // 2
        cols = [stack(cells[:half]), stack(cells[half:])] if len(cells) > 3 else [stack(cells)]
        canvas = Image.new("RGB", (sum(c.width for c in cols) + 8 * (len(cols) - 1), max(c.height for c in cols)), (24, 24, 24))
        x = 0
        for c in cols:
            canvas.paste(c, (x, 0))
            x += c.width + 8
        canvas.save(dst / f"{name}_match.png")
        canvas.resize((2400, max(1, round(canvas.height * 2400 / canvas.width))), Image.LANCZOS).save(dst / f"{name}_match_small.jpg", quality=88)
    sk_file = src / f"{name}_skeleton.json"
    if hero is not None and "hip_exposed" in mk["parts"] and sk_file.exists():                    # the hips: the concept's hero view beside the same region of ours
        box = mk["parts"]["hip_exposed"]["crop"]
        cj = spec["skeleton"]["views"]["hero"]["joints"]
        ku = sheet.width / spec["skeleton"]["unit"]
        cc = ((cj["hip_l"][0] + cj["hip_r"][0]) / 2 * ku, (cj["hip_l"][1] + cj["hip_r"][1]) / 2 * ku)
        ov = json.loads(sk_file.read_text(encoding="utf-8"))["views"]["hero"]
        up = hero.width / ov["size"][0]
        oc = ((ov["joints"]["hip_l"][0] + ov["joints"]["hip_r"][0]) / 2 * up, (ov["joints"]["hip_l"][1] + ov["joints"]["hip_r"][1]) / 2 * up)
        zoom = figure_px * up / concept_px
        ours_box = tuple(round(oc[i % 2] + (box[i] * km - cc[i % 2]) * zoom) for i in range(4))
        sheet_hip = row([label(fit(sheet.crop(tuple(int(v * km) for v in box)), 900), "concept, hero view: the hips"), label(fit(hero.crop(ours_box), 900), "ours, hero view, the same region about the hip axis")], 900)
        sheet_hip.save(dst / f"{name}_hip.png")


# --- flow lines: the operator's strokes on the hero view, and the same lines on the build ---------------------------

def resampled(points, n=60):
    """A polyline at n points evenly spaced along its length."""
    p = np.asarray(points, float)
    d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    t = np.linspace(0, d[-1], n)
    return np.stack([np.interp(t, d, p[:, 0]), np.interp(t, d, p[:, 1])], 1)


def drawn(img, lines, width=5):
    img = img.convert("RGB")
    d = ImageDraw.Draw(img)
    for pts in lines:
        d.line([tuple(q) for q in resampled(pts, 80)], fill=(255, 30, 20), width=width, joint="curve")
    return img


def edges_on(img, segments, box, color=(0, 230, 255), width=2):
    """Built edges (sheet pixels, mechlib.built_edges) drawn on a picture whose frame is `box` of the sheet."""
    img = img.convert("RGB")
    d, z = ImageDraw.Draw(img), img.width / (box[2] - box[0])
    for u0, v0, u1, v1 in segments:
        d.line(((u0 - box[0]) * z, (v0 - box[1]) * z, (u1 - box[0]) * z, (v1 - box[1]) * z), fill=color, width=width)
    return img


def chest_head_sheet():
    """<name>_chest_head.png: the concept's chest and head beside the chest and head built alone where they stand in
    the build, seen by the solved hero camera in the same frame (part_bench SOLVED, part chest): a pixel of one
    is the same pixel of the other. On both: the operator's two chest lines (red) and the built edges of the centre
    plate and the helmet the camera sees (cyan; chest_edges.json, mechlib.built_edges). Under them the same
    pair bare. Returns the two lines' scores from those built edges (fitshell.along)."""
    path = src / "parts" / "chest_edges.json"
    if "flow" not in spec or not path.exists():
        return {}
    kf = spec["skeleton"]["unit"] / spec["flow"]["unit"]
    ku = sheet.width / spec["skeleton"]["unit"]
    box = [v * spec["skeleton"]["unit"] / spec["components"]["unit"] for v in spec["components"]["crops"]["chest"]]
    concept = sheet.crop(tuple(int(v * ku) for v in box)).resize((1060, round(1060 * (box[3] - box[1]) / (box[2] - box[0]))), Image.LANCZOS)
    ours = Image.open(src / "parts" / "chest.png").convert("RGB").resize(concept.size, Image.LANCZOS)
    built = json.loads(path.read_text(encoding="utf-8"))
    carried = [e["seg"] for e in built if e["object"].endswith((".plate", ".dome"))]            # the two shells whose edges are her lines
    shown = [e["seg"] for e in built if e["object"].endswith((".plate", ".dome", ".breast")) and e["kind"] != "border"]
    fig = spec["skeleton"]["views"]["hero"]["ground"] - spec["skeleton"]["views"]["hero"]["top"]
    z = concept.width / (box[2] - box[0])
    out, lines = {}, []
    for tag in ("chest_r", "chest_l"):
        line = [(x * kf, y * kf) for x, y in spec["flow"]["lines"][tag]["points"]]
        out[tag] = fitshell.along(line, carried, fig)
        print(f"FLOW {name} {tag} (chest and head alone, the plate's and the helmet's built edges at the solved camera): on {out[tag]['on']:.2f}, longest run {out[tag]['run']:.2f}, off {out[tag]['off']:.2f}% H")
        lines.append([((x - box[0]) * z, (y - box[1]) * z) for x, y in line])
    text = "; ".join(f"{t}: on {v['on']:.2f}, run {v['run']:.2f}, off {v['off']:.2f}% H" for t, v in out.items())
    top = row([label(drawn(edges_on(concept, shown, box), lines, 4), "concept: the operator's two lines (red); the built edges of our breast, centre plate and helmet (cyan), same camera"),
               label(drawn(edges_on(ours, shown, box), lines, 4), "ours at the solved hero camera. " + text)], concept.height + 30)
    bottom = row([label(concept, "concept"), label(ours, "ours, the chest and head alone where they stand in the build")], concept.height + 30)
    stack([top, bottom]).save(dst / f"{name}_chest_head.png")
    return out


def pauldron_sheet(rear):
    """<name>_pauldron.png: the left pauldron and the right shoulder's battery, each built alone where it stands and
    seen by the solved hero camera in its crop of the sheet (part_bench SOLVED), beside the concept's crop: on both the
    operator's line (red), the traced outline where one is (yellow) and the part's built edges (cyan). Under them the
    shoulders from behind: the concept's rear view and the build's render at the solved rear camera, the traced rear
    outline of the left pauldron on both. Returns the two lines' scores from the built edges, each as far as it runs
    on its part (fit.pauldron line_to)."""
    parts = src / "parts"
    if "flow" not in spec or not (parts / "pauldron_edges.json").exists():
        return {}
    unit = spec["skeleton"]["unit"]
    kf, ku, km = unit / spec["flow"]["unit"], sheet.width / unit, unit / spec["masks"]["unit"]
    fig = spec["skeleton"]["views"]["hero"]["ground"] - spec["skeleton"]["views"]["hero"]["top"]
    rows, out = [], {}
    for part, crop_tag, tag, keep, mask, to in (("pauldron", "pauldron", "pauldron_l", (".cap", ".lap", ".shield"), "pauldron", spec["fit"]["pauldron"]["line_to"]), ("battery", "battery_hero", "battery", (".hood",), None, 1e9)):
        if not (parts / f"{part}_edges.json").exists():
            continue
        box = [v * unit / spec["components"]["unit"] for v in spec["components"]["crops"][crop_tag]]
        concept = sheet.crop(tuple(int(v * ku) for v in box)).resize((900, round(900 * (box[3] - box[1]) / (box[2] - box[0]))), Image.LANCZOS)
        ours = Image.open(parts / f"{part}.png").convert("RGB").resize(concept.size, Image.LANCZOS)
        segs = [e["seg"] for e in json.loads((parts / f"{part}_edges.json").read_text(encoding="utf-8")) if e["object"].endswith(keep)]
        line = [(x * kf, y * kf) for x, y in spec["flow"]["lines"][tag]["points"]]
        own = [p for p in resampled(line, 200) if p[1] <= to]
        out[tag] = fitshell.along(own, segs, fig)
        print(f"FLOW {name} {tag} ({part} alone, built edges at the solved camera, the line as far as it runs on the part): on {out[tag]['on']:.2f}, longest run {out[tag]['run']:.2f}, off {out[tag]['off']:.2f}% H")
        z = concept.width / (box[2] - box[0])
        shown = [[((x - box[0]) * z, (y - box[1]) * z) for x, y in line]]
        pair = []
        for img, text in ((concept, f"concept: her {tag} line (red), our {part}'s built edges (cyan)" + (", the traced outline (yellow)" if mask else "")), (ours, f"ours at the solved hero camera. {tag}: on {out[tag]['on']:.2f}, run {out[tag]['run']:.2f}, off {out[tag]['off']:.2f}% H")):
            img = drawn(edges_on(img, segs, box), shown, 4)
            if mask:
                for poly in spec["masks"]["parts"][mask]["polygons"]:
                    ImageDraw.Draw(img).line([((x * km - box[0]) * z, (y * km - box[1]) * z) for x, y in poly + poly[:1]], fill=(255, 220, 0), width=2)
            pair.append(label(img, text))
        rows.append(row(pair, max(p.height for p in pair)))
    view = spec["skeleton"]["views"]["rear"]["box"]
    box = [view[0], view[1], view[2], view[1] + 0.45 * (view[3] - view[1])]
    z = 900 / (box[2] - box[0])
    size = (900, round(z * (box[3] - box[1])))
    concept = sheet.crop(tuple(int(v * ku) for v in box)).resize(size, Image.LANCZOS)
    kr = rear.width / (view[2] - view[0])
    ours = rear.convert("RGB").crop((0, 0, rear.width, round(kr * (box[3] - box[1])))).resize(size, Image.LANCZOS)
    path = src / f"{name}_edges_rear.json"
    segs = [e["seg"] for e in json.loads(path.read_text(encoding="utf-8")) if e["object"].startswith("Pauldron") and e["object"].endswith(".cap")] if path.exists() else []
    pair = []
    for img, text in ((concept, "concept, rear view: the left pauldron's traced outline (yellow), our two caps' built edges at the solved rear camera (cyan)"), (ours, "ours at the solved rear camera")):
        img = edges_on(img, segs, box)
        for poly in spec["masks"]["parts"]["pauldron_rear"]["polygons"]:
            ImageDraw.Draw(img).line([((x * km - box[0]) * z, (y * km - box[1]) * z) for x, y in poly + poly[:1]], fill=(255, 220, 0), width=2)
        pair.append(label(img, text))
    rows.append(row(pair, max(p.height for p in pair)))
    stack(rows).save(dst / f"{name}_pauldron.png")
    return out


def flow_sheet(hero):
    """<name>_flowlines.png: the operator's markup beside this build's hero render, which stands at the solved hero
    camera, so her concept strokes are drawn on it where she drew them (red), over the build's own edges as that
    camera sees them (cyan: creases and contours, <name>_edges_hero.json, mechlib.built_edges). Per line, into
    <name>_scores.json "flow": fitshell.along of her stroke against those built edges: on (the share of the stroke
    with a built edge within 1% of the figure's height running its way), run (the longest unbroken share), off (mean
    distance, % of the height). MECH_PRIOR names earlier rounds' edges, "r7=<dir>,r8=<dir>" (edges.py): they are
    scored the same way and set beside this round's."""
    path = src / f"{name}_edges_hero.json"
    if "flow" not in spec or not path.exists():
        return {}
    flow, view = spec["flow"], spec["skeleton"]["views"]["hero"]
    kf = spec["skeleton"]["unit"] / flow["unit"]
    fig, box = view["ground"] - view["top"], view["box"]
    lines = {tag: [(x * kf, y * kf) for x, y in line["points"]] for tag, line in flow["lines"].items()}
    rounds = {tag: Path(p) / f"{name}_edges_hero.json" for tag, p in (item.split("=", 1) for item in os.environ.get("MECH_PRIOR", "").split(",") if item)}
    rounds["this"] = path
    table = {}
    for tag, p in rounds.items():
        segs = [e["seg"] for e in json.loads(p.read_text(encoding="utf-8"))]
        table[tag] = {line: fitshell.along(pts, segs, fig) for line, pts in lines.items()}
        table[tag]["mean"] = {k: round(float(np.mean([v[k] for v in table[tag].values()])), 3) for k in ("on", "run", "off")}
    for line in list(lines) + ["mean"]:
        print(f"FLOW {name} {line:11s} " + "   ".join(f"{tag}: on {t[line]['on']:.2f} run {t[line]['run']:.2f} off {t[line]['off']:.2f}" for tag, t in table.items()))
    segs = [e["seg"] for e in json.loads(path.read_text(encoding="utf-8"))]
    z = hero.width / (box[2] - box[0])
    ours = drawn(edges_on(hero, segs, box, width=max(1, hero.width // 800)), [[((x - box[0]) * z, (y - box[1]) * z) for x, y in pts] for pts in lines.values()], max(4, hero.width // 260))
    try:
        mono = ImageFont.truetype("consola.ttf", 22)
    except OSError:
        mono = font
    text = Image.new("RGB", (760, H), (24, 24, 24))
    body = ["her strokes against built edges, at the", "solved hero camera: on / run / off (% H)", "", f"{'':12s}" + "".join(f"{tag:>16s}" for tag in table)]
    body += [f"{line:12s}" + "".join(f"  {t[line]['on']:.2f} {t[line]['run']:.2f} {t[line]['off']:4.2f}" for t in table.values()) for line in list(lines) + ["mean"]]
    ImageDraw.Draw(text).text((14, 44), chr(10).join(body), fill=(235, 235, 235), font=mono, spacing=8)
    markup = Image.open(Path(os.environ["MECH_CONCEPTS"]) / flow["markup"]).convert("RGB")
    row([label(fit(markup, H), "the operator's markup: the concept's lines, and the same lines as round 7 built them"),
         label(fit(ours, H), "this build at the solved hero camera: her concept strokes where she drew them (red), our built edges (cyan)"), text], H).save(dst / f"{name}_flowlines.png")
    return table


def camera_sheet():
    """<name>_camera.png: per solved view (<name>_cameras.json, camsolve), the concept with its marked joints (yellow
    rings) and the build's joints as the solved camera draws them (cyan dots), a red line from each to its mark;
    beside it the solve: lens, place, error."""
    path = src / f"{name}_cameras.json"
    if not path.exists():
        return
    import camsolve
    cams = json.loads(path.read_text(encoding="utf-8"))
    ku = sheet.width / spec["skeleton"]["unit"]
    try:
        mono = ImageFont.truetype("consola.ttf", 20)
    except OSError:
        mono = font
    panels = []
    for tag, cam in cams.items():
        box, zoom = cam["box"], 2
        img = sheet.crop(tuple(int(v * ku) for v in box))
        img = img.resize((img.width * zoom, img.height * zoom), Image.LANCZOS)
        d, z = ImageDraw.Draw(img), ku * zoom
        marks = spec["skeleton"]["views"][tag]["joints"]
        for joint, (du, dv) in cam["residuals"].items():
            mx, my = ((marks[joint][0] - box[0]) * z, (marks[joint][1] - box[1]) * z)
            px, py = mx + du * z, my + dv * z
            d.line((mx, my, px, py), fill=(255, 40, 30), width=4)
            d.ellipse((mx - 11, my - 11, mx + 11, my + 11), outline=(255, 230, 0), width=4)
            d.ellipse((px - 6, py - 6, px + 6, py + 6), fill=(0, 230, 255), outline=(0, 0, 0))
            d.text((mx + 14, my - 12), joint, fill=(255, 255, 255), font=font)
        text = Image.new("RGB", (900, H), (24, 24, 24))
        body = []
        for line in camsolve.report(tag, cam):
            words, cur = line.replace("; ", ";|").replace(", ", ",|").split("|"), ""
            for w in words:
                if len(cur) + len(w) > 70:
                    body.append(cur)
                    cur = "    "
                cur += w + " "
            body.append(cur)
        body += ["", "miss per joint, pixels at the sheet's 1024 (u, v):"] + [f"  {joint:11s} {du:+6.1f} {dv:+6.1f}" for joint, (du, dv) in cam["residuals"].items()]
        ImageDraw.Draw(text).text((14, 44), chr(10).join(body), fill=(235, 235, 235), font=mono, spacing=7)
        panels += [label(fit(img, H), f"concept, {tag}: marked joints (yellow), the build's joints through the solved camera (cyan)"), text]
    row(panels, H).save(dst / f"{name}_camera.png")


def figure(img, mask, n=480):
    """A figure cut to its mask's bounds and set n px tall: (luminance, mask as bool)."""
    box = mask.getbbox()
    size = (max(1, round((box[2] - box[0]) * n / (box[3] - box[1]))), n)
    return np.asarray(img.convert("L").crop(box).resize(size, Image.LANCZOS), float), np.asarray(mask.crop(box).resize(size, Image.LANCZOS)) > 127


def interior(c_img, c_mask, o_img, o_mask, cells=40):
    """The match inside the outline. Both figures at one height, feet and middles together; each picture's pixels inside
    its own outline split into dark (frame, joints, deep shadow) and light (armor) at 0.45 of its own lit armor's
    brightness (the 90th percentile inside the outline); the dark
    share of each cell of a `cells`-row grid compared where both outlines cover the cell. Returns (agreement: 1 less
    the mean difference of the cells' dark shares; the concept's dark share; ours; the same three below the middle
    of the figure, where the legs are; the two dark maps and the common mask, for the sheet)."""
    (lc, mc), (lo, mo) = figure(c_img, c_mask), figure(o_img, o_mask)
    w = max(lc.shape[1], lo.shape[1])

    def centred(a, fill):
        out = np.full((a.shape[0], w), fill, a.dtype)
        x = (w - a.shape[1]) // 2
        out[:, x:x + a.shape[1]] = a
        return out
    lc, mc, lo, mo = centred(lc, 0.0), centred(mc, False), centred(lo, 0.0), centred(mo, False)
    dc, do = (lc < 0.45 * np.percentile(lc[mc], 90)) & mc, (lo < 0.45 * np.percentile(lo[mo], 90)) & mo
    both = mc & mo
    step = lc.shape[0] // cells

    def score(rows):
        diffs, sc, so, weight = 0.0, 0.0, 0.0, 0.0
        for y in range(rows.start, rows.stop - step + 1, step):
            for x in range(0, w - step + 1, step):
                cover = both[y:y + step, x:x + step]
                if cover.mean() > 0.5:
                    a, b = dc[y:y + step, x:x + step][cover].mean(), do[y:y + step, x:x + step][cover].mean()
                    diffs, sc, so, weight = diffs + abs(a - b), sc + a, so + b, weight + 1
        return 1 - diffs / max(weight, 1), sc / max(weight, 1), so / max(weight, 1)
    return score(range(0, lc.shape[0])) + score(range(lc.shape[0] // 2, lc.shape[0])) + (dc, do, both, mc, mo)


def dark_map(dark, mask):
    rgb = np.full(dark.shape + (3,), 255, np.uint8)
    rgb[mask], rgb[dark] = (176, 170, 140), (30, 30, 30)
    return Image.fromarray(rgb)


def polygon_mask(points, unit):
    kk = sheet.width / unit
    m = Image.new("L", sheet.size, 0)
    ImageDraw.Draw(m).polygon([(x * kk, y * kk) for x, y in points], fill=255)
    return m


def interior_sheet(hero, rear):
    """<name>_interior.png and <name>_legs.png; the interior scores of the hero and rear views into the scores file."""
    views = {"hero": (polygon_mask(spec["outline"], spec["unit"]), hero)}
    if "rear_outline" in spec:
        views["rear"] = (polygon_mask(spec["rear_outline"]["points"], spec["rear_outline"]["unit"]), rear)
    out, panels, legs = {}, [], []
    for view, (c_mask, render) in views.items():
        o_mask = Image.open(src / f"{name}_sil_{view}.png").split()[-1].point(lambda v: 255 if v > 96 else 0).resize(render.size, Image.LANCZOS)
        a, sc, so, la, lsc, lso, dc, do, both, mc, mo = interior(sheet, c_mask, render, o_mask)
        iou = (mc & mo).sum() / max((mc | mo).sum(), 1)
        out[view] = {"interior": round(a, 3), "dark_concept": round(sc, 3), "dark_ours": round(so, 3), "legs_interior": round(la, 3), "legs_dark_concept": round(lsc, 3), "legs_dark_ours": round(lso, 3), "outline": round(float(iou), 3)}
        print(f"INTERIOR {name} {view}: agreement {a:.2f}, dark share concept {sc:.2f} ours {so:.2f}; legs {la:.2f}, dark {lsc:.2f} vs {lso:.2f}; outline overlap {iou:.2f}")
        panels += [label(fit(dark_map(dc, mc), H), f"concept, {view}: dark inside the outline"), label(fit(dark_map(do, mo), H), f"ours: agreement {a:.2f}; dark {sc:.2f} vs {so:.2f}; legs {la:.2f}")]
        cbox, obox = c_mask.getbbox(), o_mask.getbbox()
        cut = lambda img, box: img.crop((box[0], box[1] + round(0.44 * (box[3] - box[1])), box[2], box[3]))  # noqa: E731  from the hips down
        legs += [label(fit(cut(sheet, cbox), 1000), f"concept, {view}: the legs"), label(fit(cut(render, obox), 1000), f"ours, {view}: interior {la:.2f}, dark share {lsc:.2f} vs {lso:.2f}")]
    row(panels, H).save(dst / f"{name}_interior.png")
    row(legs, 1000).save(dst / f"{name}_legs.png")
    return out


H = 1100
if os.environ.get("MECH_CHEST_ONLY"):
    chest_head_sheet()
    camera_sheet()
    sys.exit(0)
if os.environ.get("MECH_MATCH_ONLY"):    # the scores of what part_bench has rendered, without a build of the whole mech
    match_sheet(None)
    sys.exit(0)
hero, rear = Image.open(src / f"{stem}_hero.png"), Image.open(src / f"{stem}_hero_rear.png")
row([crop(spec["hero"]), hero, crop(spec["rear"]), rear], H).save(dst / f"{name}_vs_concept.png")

trace = crop(spec["hero"])
x0, y0 = spec["hero"][:2]
ImageDraw.Draw(trace).line([((x - x0) * k, (y - y0) * k) for x, y in spec["outline"] + spec["outline"][:1]], fill=(255, 40, 40), width=3)
trace.save(dst / f"{name}_trace.png")

concept, ours = outline_mask(), render_mask("hero")
both, iou, ar_c, ar_o = overlay(concept, ours, H - 60)
panels = [label(black(concept, H - 60), "concept, hero outline (traced)"), label(black(ours, H - 60), "ours, same view"),
          label(both, f"red concept, blue ours; overlap {iou:.2f}; width/height {ar_c:.2f} vs {ar_o:.2f}")]
print(f"SILHOUETTE {name} hero: overlap {iou:.3f}, width/height concept {ar_c:.3f} ours {ar_o:.3f}")
if "icon" in spec:
    icon = crop(spec["icon"]).convert("L").resize((int((spec["icon"][2] - spec["icon"][0]) * k) * 8, int((spec["icon"][3] - spec["icon"][1]) * k) * 8), Image.LANCZOS)
    icon = trimmed(icon.point(lambda v: 255 if v < 150 else 0))
    front = render_mask("front")
    both, iou, ar_c, ar_o = overlay(icon, front, H - 60)
    panels += [label(black(icon, H - 60), "concept, front icon from the sheet"), label(both, f"icon red, our front blue; overlap {iou:.2f}; w/h {ar_c:.2f} vs {ar_o:.2f}")]
    print(f"SILHOUETTE {name} front icon: overlap {iou:.3f}, width/height concept {ar_c:.3f} ours {ar_o:.3f}")
row(panels, H).save(dst / f"{name}_silhouette.png")

match_sheet(hero)
camera_sheet()
extra = {"chest_lines": chest_head_sheet(), "shoulder_lines": pauldron_sheet(rear), "flow": flow_sheet(hero), "interior": interior_sheet(hero, rear)}
scores_path = dst / f"{name}_scores.json"
scores_path.write_text(json.dumps({**json.loads(scores_path.read_text(encoding="utf-8")), **extra}, indent=1), encoding="utf-8")

rows = []
for tag, box in spec["joints"].items():
    path = src / f"{stem}_joint_{tag}.png"
    if path.exists():
        rows.append(row([label(fit(crop(box), 520), "concept: " + spec["labels"][tag]), label(fit(Image.open(path), 520), "ours: " + tag)], 520))
if rows:
    half = (len(rows) + 1) // 2
    cols = [stack(rows[:half]), stack(rows[half:])] if len(rows) > 2 else [stack(rows)]
    w = sum(c.width for c in cols) + 8 * (len(cols) - 1)
    canvas = Image.new("RGB", (w, max(c.height for c in cols)), (24, 24, 24))
    x = 0
    for c in cols:
        canvas.paste(c, (x, 0))
        x += c.width + 8
    canvas.save(dst / f"{name}_joints.png")
if "components" in spec and (src / "parts").is_dir():
    comp = spec["components"]
    kc = sheet.width / comp["unit"]
    cells = []
    for tag, box in comp["crops"].items():
        path = src / "parts" / f"{tag}.png"
        if path.exists():
            cells.append(row([label(fit(sheet.crop(tuple(int(v * kc) for v in box)), 520), "concept: " + comp["labels"][tag]), label(fit(Image.open(path), 520), "ours: " + tag)], 520))
    per = (len(cells) + 2) // 3
    cols = [stack(cells[i:i + per]) for i in range(0, len(cells), per)]
    canvas = Image.new("RGB", (sum(c.width for c in cols) + 8 * (len(cols) - 1), max(c.height for c in cols)), (24, 24, 24))
    x = 0
    for c in cols:
        canvas.paste(c, (x, 0))
        x += c.width + 8
    canvas.save(dst / f"{name}_components.png")
    canvas.resize((2400, max(1, round(canvas.height * 2400 / canvas.width))), Image.LANCZOS).save(dst / f"{name}_components_small.jpg", quality=88)

BONES = (("shoulder_l", "shoulder_r"), ("hip_l", "hip_r"), ("waist", "shoulder_l"), ("waist", "shoulder_r"), ("waist", "hip_l"), ("waist", "hip_r")) + tuple(
    (a + s, b + s) for s in ("_l", "_r") for a, b in (("shoulder", "elbow"), ("elbow", "wrist"), ("hip", "knee"), ("knee", "ankle")))


def bones(img, joints, ground, top, scale=1.0, offset=(0, 0)):
    """A view with its skeleton drawn on: bones, joints (the mech's left red, its right blue), the ground and top lines."""
    img = img.convert("RGB")
    d = ImageDraw.Draw(img)
    at = lambda q: ((q[0] - offset[0]) * scale, (q[1] - offset[1]) * scale)
    for y in (ground, top):
        d.line((0, (y - offset[1]) * scale, img.width, (y - offset[1]) * scale), fill=(255, 220, 0), width=2)
    for a, b in BONES:
        if a in joints and b in joints:
            d.line((at(joints[a]), at(joints[b])), fill=(255, 255, 255), width=4)
    for k, q in joints.items():
        x, y = at(q)
        d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=(255, 60, 60) if k.endswith("_l") else (70, 140, 255) if k.endswith("_r") else (255, 220, 0), outline=(0, 0, 0))
    return img


sk_path = src / f"{name}_skeleton.json"
if "skeleton" in spec and sk_path.exists():
    sk, ours = spec["skeleton"], json.loads(sk_path.read_text(encoding="utf-8"))
    ks = sheet.width / sk["unit"]
    try:
        mono = ImageFont.truetype("consola.ttf", 24)
    except OSError:
        mono = font
    panels = []
    for view, render in (("rear", rear), ("hero", hero)):
        cv, ov = sk["views"][view], ours["views"][view]
        box = cv["box"]
        concept_img = bones(sheet.crop(tuple(int(v * ks) for v in box)), cv["joints"], cv["ground"], cv["top"], ks, box[:2])
        mask = Image.open(src / f"{name}_sil_{view}.png").split()[-1].point(lambda v: 255 if v > 96 else 0)
        _, top, _, ground = mask.getbbox()
        ov = {"joints": ov["joints"], "ground": ground, "top": top}
        ours_img = bones(render, ov["joints"], ground, top, render.width / ours["views"][view]["size"][0])
        lines, worst = skeleton.table(skeleton.ratios(cv), skeleton.ratios(ov))
        print(f"PROPORTIONS {name} {view}: worst difference {worst:.3f} H")
        for line in lines:
            print("   " + line)
        text = Image.new("RGB", (560, H), (24, 24, 24))
        td = ImageDraw.Draw(text)
        body = [f"{view} view, in figure heights", "(up: from the ground; span: left to right)", ""] + lines + ["", f"worst {worst:.3f}"]
        td.text((14, 44), chr(10).join(body), fill=(235, 235, 235), font=mono, spacing=8)
        panels += [label(fit(concept_img, H), f"concept, {view}: marked skeleton"), label(fit(ours_img, H), f"ours, {view}: the build's joints"), text]
    row(panels, H).save(dst / f"{name}_proportions.png")

for f in ("vs_concept", "silhouette", "joints", "proportions", "flowlines", "legs", "interior", "chest_head", "pauldron", "camera"):
    p = dst / f"{name}_{f}.png"
    if p.exists():
        im = Image.open(p)
        im.resize((2400 if f == "proportions" else 1800, max(1, round(im.height * (2400 if f == "proportions" else 1800) / im.width))), Image.LANCZOS).convert("RGB").save(dst / f"{name}_{f}_small.jpg", quality=88)
print("WROTE", dst)
