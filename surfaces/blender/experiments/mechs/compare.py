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
  <name>_component_<part>.png, <name>_catalog.png   a sheet a component (the crop, the part alone, the frame under its
                          plates, its parameter variant, the same place on the mech) and all of them stacked: the catalog
  the silhouette sheet's second row, where concepts.json gives "flat" (the sheet's front, rear and side views on their
                          flat backdrop): each view's mask read off the backdrop, against the build's same view
  <name>_flow.png         the concept's main flow lines (concepts.json "flow", marked by hand on the hero view) beside
                          the same lines on the build (mechlib.flow: points on the parts that carry each line), with
                          each line's largest and summed turn: ruling mech-flow-lines-across-parts
  <name>_proportions.png  the concept's rear and hero views with their marked skeleton (concepts.json) drawn on,
                          each beside the build's same view with its own joints projected on (<name>_skeleton.json,
                          from mechlib.field_views), and skeleton.table() of each pair: joint heights, spans and
                          segment lengths in figure heights"""
import json, os, sys
import skeleton
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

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


H = 1100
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
sil_rows = [row(panels, H)]
if "flat" in spec:                                  # the sheet's front, rear and side views stand on a flat backdrop: their masks are read, not traced
    from PIL import ImageFilter, ImageChops

    def flat_mask(box):
        """A view on a flat backdrop as a mask: what differs from the backdrop's own grey (the median of the crop's top
        corners) by more than 9 of 255 in any channel, closed over 7 px and filled where the backdrop is enclosed."""
        img = crop(box)
        corners = [img.getpixel(q) for q in ((2, 2), (img.width - 3, 2), (2, 12), (img.width - 3, 12), (img.width // 2, 2))]
        back = tuple(sorted(c[i] for c in corners)[len(corners) // 2] for i in range(3))
        diff = ImageChops.difference(img, Image.new("RGB", img.size, back))
        m = diff.convert("L").point(lambda v: 255 if v > 9 else 0)
        r, g, b = diff.split()
        m = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > 9 else 0)
        m = m.resize((m.width * 4, m.height * 4), Image.LANCZOS).point(lambda v: 255 if v > 127 else 0)
        m = m.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.MinFilter(7))
        from PIL import ImageDraw as _D
        hole = m.copy()
        frame = Image.new("L", (m.width + 2, m.height + 2), 0)
        frame.paste(hole, (1, 1))
        _D.floodfill(frame, (0, 0), 128)
        filled = frame.point(lambda v: 0 if v == 128 else 255).crop((1, 1, m.width + 1, m.height + 1))
        return trimmed(filled)

    flats = []
    for tag, box in spec["flat"].items():
        path = src / f"{name}_sil_{tag}.png"
        if not path.exists():
            continue
        concept_m, ours_m = flat_mask(box), render_mask(tag)
        both, iou, ar_c, ar_o = overlay(concept_m, ours_m, H - 60)
        print(f"SILHOUETTE {name} {tag} (read from the sheet): overlap {iou:.3f}, width/height concept {ar_c:.3f} ours {ar_o:.3f}")
        flats += [label(black(concept_m, H - 60), f"concept, {tag} view (read off the backdrop)"), label(both, f"{tag}: red concept, blue ours; overlap {iou:.2f}; w/h {ar_c:.2f} vs {ar_o:.2f}")]
    if flats:
        sil_rows.append(row(flats, H))
stack(sil_rows).save(dst / f"{name}_silhouette.png")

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
    # a sheet a component, and the catalog: the crop, the part alone, its frame view, its parameter variant, its name and sizes
    notes = json.loads((src / "parts" / "catalog.json").read_text(encoding="utf-8")) if (src / "parts" / "catalog.json").exists() else {}
    lines = []
    for tag, box in comp["crops"].items():
        path = src / "parts" / f"{tag}.png"
        if not path.exists():
            continue
        note = notes.get(tag, {})
        cells = [label(fit(sheet.crop(tuple(int(v * kc) for v in box)), 520), "concept: " + comp["labels"][tag]), label(fit(Image.open(path), 520), f"{note.get('module', name + '_parts')}.{note.get('function', tag)}()")]
        for suffix, text in (("_frame", "the frame under its plates"), ("_var", "variant: " + ", ".join(f"{k}={v}" for k, v in note.get("variant", {}).items()))):
            extra = src / "parts" / f"{tag}{suffix}.png"
            if extra.exists():
                cells.append(label(fit(Image.open(extra), 520), text))
        if (src / f"{stem}_insitu_{tag}.png").exists():
            cells.append(label(fit(Image.open(src / f"{stem}_insitu_{tag}.png"), 520), "on the mech, the same side"))
        line = row(cells, 520)
        line.save(dst / f"{name}_component_{tag}.png")
        lines.append(line)
    if lines:
        sheet_all = stack(lines)
        sheet_all.save(dst / f"{name}_catalog.png")
        sheet_all.resize((2000, max(1, round(sheet_all.height * 2000 / sheet_all.width))), Image.LANCZOS).save(dst / f"{name}_catalog_small.jpg", quality=86)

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

def turns(points):
    """The largest and the summed turn, in degrees, along a polyline: a line that flows turns a little at a time."""
    import math
    out = []
    for a, b, c_ in zip(points, points[1:], points[2:]):
        u, v = (b[0] - a[0], b[1] - a[1]), (c_[0] - b[0], c_[1] - b[1])
        out.append(abs(math.degrees(math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1]))))
    return (max(out), sum(out)) if out else (0.0, 0.0)


if "flow" in spec and sk_path.exists() and "flow" in json.loads(sk_path.read_text(encoding="utf-8"))["views"].get("hero", {}):
    ours_flow = json.loads(sk_path.read_text(encoding="utf-8"))["views"]["hero"]
    colours = [(255, 60, 40), (255, 200, 0), (60, 220, 90), (60, 180, 255), (230, 90, 255), (255, 140, 0), (0, 230, 220)]
    box = spec["hero"]
    a_img, b_img = crop(box).convert("RGB"), hero.convert("RGB")
    da, db = ImageDraw.Draw(a_img), ImageDraw.Draw(b_img)
    kb = hero.width / ours_flow["size"][0]
    rows_txt = [f"{'line':13s} {'concept':>15s} {'ours':>15s}", f"{'':13s} {'max / sum turn':>15s} {'max / sum turn':>15s}"]
    worst = 0.0
    for i, (line, pts) in enumerate(spec["flow"].items()):
        col = colours[i % len(colours)]
        cp = [((x - box[0]) * k, (y - box[1]) * k) for x, y in pts]
        da.line(cp, fill=col, width=5)
        op = [(x * kb, y * kb) for x, y in ours_flow["flow"].get(line, [])]
        if len(op) > 1:
            db.line(op, fill=col, width=5)
            for x, y in op:
                db.ellipse((x - 5, y - 5, x + 5, y + 5), fill=col, outline=(0, 0, 0))
        (cm, cs), (om, os_) = turns(cp), turns(op)
        worst = max(worst, om - cm)
        rows_txt.append(f"{line:13s} {cm:6.0f} /{cs:5.0f}   {om:6.0f} /{os_:5.0f}")
    print(f"FLOW {name}: worst excess turn at one point {worst:.0f} degrees")
    for line in rows_txt:
        print("   " + line)
    try:
        mono = ImageFont.truetype("consola.ttf", 24)
    except OSError:
        mono = font
    text = Image.new("RGB", (640, H), (24, 24, 24))
    ImageDraw.Draw(text).text((14, 44), chr(10).join(["flow lines, hero view: turn in degrees", "(a line that flows turns a little at a", " time; a step or a zigzag turns a lot)", ""] + rows_txt + ["", f"worst excess turn {worst:.0f}"]),
                              fill=(235, 235, 235), font=mono, spacing=8)
    row([label(fit(a_img, H), "concept: its main flow lines (marked by hand)"), label(fit(b_img, H), "ours: the same lines, on the parts that carry them"), text], H).save(dst / f"{name}_flow.png")

for f in ("vs_concept", "silhouette", "joints", "proportions", "flow"):
    p = dst / f"{name}_{f}.png"
    if p.exists():
        im = Image.open(p)
        im.resize((2400 if f == "proportions" else 1800, max(1, round(im.height * (2400 if f == "proportions" else 1800) / im.width))), Image.LANCZOS).convert("RGB").save(dst / f"{name}_{f}_small.jpg", quality=88)
print("WROTE", dst)
