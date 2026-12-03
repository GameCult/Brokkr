"""python bastion_sheets.py: BASTION's comparison sheets under <track>/out/compare, from MECH_OUT/bastion's renders,
the kept cameras (bastion_cameras.json) and the marks and traced lines of concepts.json. Plain Python and Pillow.

  bastion_camera.png      the five views, each with its marks and the standing skeleton drawn through its solved camera
  bastion_flowlines.png   the traced lines on the concept beside the built edges through the same camera, scored
  bastion_vs_concept.png  hero and rear, concept beside ours, the whole mech in frame; side below
  bastion_character.png   the character line: the carapace's rim under the dome, the mass alone and the plated build
  bastion_plan.png        our top view against the concept's, and ours drawn over it
  bastion_components.png  each inset beside its built part
  bastion_vs_pass1.png    concept | first pass | this pass, hero, side, rear and front (BASTION_PASS1 names the first
                          pass's render directory; each pass stands at its own solved cameras)
  bastion_scores.json     the cameras' errors, the flow scores, the silhouettes' overlap"""
import json, math, os, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import camsolve

OUT = Path(os.environ["MECH_OUT"]) / "bastion"
CMP = Path(os.environ["MECH_OUT"]) / "compare"
CMP.mkdir(exist_ok=True)
SHEET = Image.open(Path(os.environ["MECH_CONCEPTS"]) / "36.webp").convert("RGB")
SPEC = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["bastion"]
VIEWS = SPEC["skeleton"]["views"]
KEPT = json.loads((HERE / "bastion_cameras.json").read_text(encoding="utf-8"))
CAMS, STAND = KEPT["cameras"], KEPT["stand"]
BG = (24, 24, 24)
try:
    FONT, SMALL = ImageFont.truetype("arial.ttf", 22), ImageFont.truetype("arial.ttf", 16)
except OSError:
    FONT = SMALL = ImageFont.load_default()
BONES = [(f"{a}_{t}", f"{b}_{t}") for t in ("fl", "fr", "rl", "rr") for a, b in (("hip", "knee"), ("knee", "ankle"))] + [("hip_fl", "hip_fr"), ("hip_rl", "hip_rr"), ("hip_fl", "hip_rl"), ("hip_fr", "hip_rr"),
                                                                                                                  ("ring", "trunnion"), ("trunnion", "muzzle"), ("nose", "ring"), ("ring", "tail")]


def fit(im, h):
    return im.resize((max(1, round(im.width * h / im.height)), h), Image.LANCZOS)


def label(im, text, sub=None):
    out = Image.new("RGB", (im.width, im.height + 34 + (22 if sub else 0)), BG)
    out.paste(im, (0, out.height - im.height))
    d = ImageDraw.Draw(out)
    d.text((6, 4), text, fill=(235, 235, 235), font=FONT)
    if sub:
        d.text((6, 32), sub, fill=(170, 170, 170), font=SMALL)
    return out


def row(ims, gap=8):
    h = max(i.height for i in ims)
    out = Image.new("RGB", (sum(i.width for i in ims) + gap * (len(ims) - 1), h), BG)
    x = 0
    for i in ims:
        out.paste(i, (x, 0))
        x += i.width + gap
    return out


def stack(ims, gap=10):
    out = Image.new("RGB", (max(i.width for i in ims), sum(i.height for i in ims) + gap * (len(ims) - 1)), BG)
    y = 0
    for i in ims:
        out.paste(i, (0, y))
        y += i.height + gap
    return out


def concept(tag, zoom=3):
    box = VIEWS[tag]["box"]
    return SHEET.crop(box).resize(((box[2] - box[0]) * zoom, (box[3] - box[1]) * zoom), Image.LANCZOS)


def ours(tag, stage="full", sil=False):
    return Image.open(OUT / f"{stage}_{'sil_' if sil else ''}{tag}.png")


def mask_of(tag, stage="full"):
    p = OUT / f"{stage}_sil_{tag}.png"
    im = Image.open(p if p.exists() else OUT / f"{stage}_{tag}.png").convert("RGBA")
    return im.split()[3].point(lambda a: 255 if a > 96 else 0)


def camera_sheet(scores):
    panels = []
    for tag in ("hero", "front", "side", "rear", "top"):
        z = 2 if tag == "hero" else 4
        im = concept(tag, z)
        d = ImageDraw.Draw(im)
        box, cam = VIEWS[tag]["box"], CAMS[tag]
        px = lambda q: ((q[0] - box[0]) * z, (q[1] - box[1]) * z)     # noqa: E731
        proj = {k: camsolve.project(cam, [p])[0] for k, p in STAND.items()}
        for a, b in BONES:
            if a in proj and b in proj:
                d.line([px(proj[a]), px(proj[b])], fill=(0, 230, 255), width=2)
        for k, m in VIEWS[tag]["joints"].items():
            x, y = px(m)
            d.ellipse([x - 5, y - 5, x + 5, y + 5], outline=(255, 235, 0), width=2)
            if k in proj:
                d.line([(x, y), px(proj[k])], fill=(255, 60, 60), width=2)
        scores["cameras"][tag] = {"rms_px": round(cam["rms"], 2), "marks": len(cam["names"]), "worst": cam["worst"], "model": cam["model"], "lens_mm": round(cam["lens"], 1)}
        note = f"rms {cam['rms']:.1f} px over {len(cam['names'])} marks; worst {cam['worst'][0]} {cam['worst'][1]:.0f} px" + (f"; lens {cam['lens']:.0f} mm, {cam['distance']:.1f} m off, eye {cam['C'][2]:.1f} m" if tag == "hero" else f"; {cam['scale_m_per_px']:.4f} m a pixel")
        panels.append(label(fit(im, 560 if tag != "hero" else 760), tag, note))
    sheet = stack([panels[0], row(panels[1:])])
    sheet = label(sheet, "BASTION cameras: marks (yellow), the standing skeleton through each solved camera (cyan), misses (red)")
    sheet.save(CMP / "bastion_camera.png")


def seg_dist(points, segs):
    """Per point: the distance to the nearest segment and that segment's direction."""
    P = np.asarray(points, float)
    A, B = segs[:, :2], segs[:, 2:]
    D = B - A
    L = np.maximum((D * D).sum(1), 1e-9)
    t = np.clip(((P[:, None] - A) * D).sum(2) / L, 0, 1)
    off = P[:, None] - (A + t[:, :, None] * D)
    dist = np.linalg.norm(off, axis=2)
    k = dist.argmin(1)
    return dist[np.arange(len(P)), k], D[k] / np.sqrt(L[k])[:, None]


def resampled(line, n=60):
    p = np.asarray(line, float)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    t = np.linspace(0, d[-1], n)
    return np.stack([np.interp(t, d, p[:, k]) for k in range(2)], 1)


def flow_sheet(scores):
    lines = SPEC["flow"]["lines"]
    rows = []
    for tag in ("hero", "side", "top"):
        path = OUT / f"full_edges_{tag}.json"
        if not path.exists():
            continue
        edges = json.loads(path.read_text(encoding="utf-8"))
        segs = np.array([e["seg"] for e in edges], float)
        box = VIEWS[tag]["box"]
        height = VIEWS[tag]["ground"] - VIEWS[tag]["top"]
        z = 2 if tag == "hero" else 4
        left, right = concept(tag, z), Image.alpha_composite(Image.new("RGBA", ours(tag).size, (40, 44, 50, 255)), ours(tag).convert("RGBA")).convert("RGB").resize(concept(tag, z).size, Image.LANCZOS)
        right = Image.blend(right, Image.new("RGB", right.size, (0, 0, 0)), 0.45)
        dl, dr = ImageDraw.Draw(left), ImageDraw.Draw(right)
        px = lambda q: ((q[0] - box[0]) * z, (q[1] - box[1]) * z)     # noqa: E731
        for e in edges:
            u0, v0, u1, v1 = e["seg"]
            dr.line([px((u0, v0)), px((u1, v1))], fill=(0, 230, 255) if e["kind"] == "crease" else (120, 255, 140), width=1)
        notes = []
        for name, line in lines.get(tag, {}).items():
            pts = resampled(line)
            dist, way = seg_dist(pts, segs)
            tan = np.gradient(pts, axis=0)
            tan /= np.maximum(np.linalg.norm(tan, axis=1), 1e-9)[:, None]
            along = np.abs((tan * way).sum(1)) > math.cos(math.radians(25))
            on = float(((dist < 0.015 * height) & along).mean())
            off = float(dist.mean() / height * 100)
            scores["flow"][f"{tag}.{name}"] = {"on": round(on, 2), "off_pct_height": round(off, 2)}
            notes.append(f"{name}: on {on:.2f}, off {off:.1f}% H")
            col = (255, 80, 60) if name == SPEC["flow"]["character"] else (255, 220, 0)
            for im_d in (dl, dr):
                im_d.line([px(q) for q in line], fill=col, width=3)
        rows.append(label(row([fit(left, 620), fit(right, 620)]), f"{tag}: traced lines (the character line red) | built edges through the solved camera (creases cyan, contours green)", "; ".join(notes)))
    label(stack(rows), "BASTION flow lines: on = share of a traced line with a built edge running along it within 1.5% of the figure's height").save(CMP / "bastion_flowlines.png")


def iou(tag):
    """Our silhouette against nothing traced: the concept has no mask, so this is the hull's and legs' frame only."""
    return None


def framed(im, colour=(40, 44, 50)):
    return Image.alpha_composite(Image.new("RGBA", im.size, (*colour, 255)), im.convert("RGBA")).convert("RGB")


def vs_sheet():
    rows = []
    for tag, h in (("hero", 840), ("rear", 600), ("side", 600), ("front", 600)):
        c = concept(tag, 2)
        rows.append(label(row([fit(c, h), fit(framed(ours(tag)), h)]), f"{tag}: concept | ours at the solved camera"))
    top = rows[0]
    rest = row([fit(r, 560) for r in rows[1:]])
    label(stack([top, rest]), "BASTION against its concept (sheet 36)").save(CMP / "bastion_vs_concept.png")


def character_sheet():
    box = [140, 70, 900, 330]          # the hull in the hero view, the sheet's pixels
    k = 1536 / 1024
    crop = lambda im: im.crop([round(v * k) for v in box])     # noqa: E731
    c = SHEET.crop(box).resize((round((box[2] - box[0]) * k), round((box[3] - box[1]) * k)), Image.LANCZOS)
    panels = [label(c, "concept: the rim and the dome")]
    for stage, text in (("volume", "the mass alone: hard plates, each authored by its faces, before any detail"), ("full", "detail plating and the rest, at the solved hero camera")):
        p = OUT / f"{stage}_hero.png"
        if p.exists():
            panels.append(label(crop(framed(Image.open(p).resize((1536, 840), Image.LANCZOS))), text))
    side = [label(fit(concept("side", 3), 420), "concept, side"), label(fit(framed(ours("side")), 420), "ours, side")]
    label(stack([row(panels), row(side)]), "BASTION character: an angular, layered carapace - faceted pods overhanging round the turret's collar").save(CMP / "bastion_character.png")


def plan_sheet(scores):
    c = concept("top", 3)
    o = framed(ours("top")).resize(c.size, Image.LANCZOS)
    alpha = mask_of("top").resize(c.size)
    edge = ImageChops.difference(alpha.filter(ImageFilter.MaxFilter(5)), alpha.filter(ImageFilter.MinFilter(3)))
    over = Image.composite(Image.blend(c, Image.new("RGB", c.size, (255, 60, 40)), 0.25), c, alpha)
    over.paste(Image.new("RGB", c.size, (255, 255, 0)), mask=edge)
    # the concept's own plan outline: what is lighter than the sheet's dark ground
    g = np.asarray(c.convert("L"), float)
    cm = Image.fromarray(((g > 62) * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(9))
    a, b = np.asarray(cm) > 0, np.asarray(alpha) > 0
    a[int(0.86 * a.shape[0]):] = False                    # the view's caption
    scores["plan"] = {"iou": round(float((a & b).sum() / max((a | b).sum(), 1)), 3), "concept_px": int(a.sum()), "ours_px": int(b.sum()), "note": "the concept's plan hides its legs under the hull and draws no cooling behind the tail; ours shows feet and the cooling housings"}
    label(row([label(fit(c, 700), "concept, top view"), label(fit(o, 700), "ours, the plan's camera"), label(fit(over, 700), "ours over the concept's", f"overlap {scores['plan']['iou']:.2f} (intersection over union)")]),
          "BASTION plan: our top view against the concept's").save(CMP / "bastion_plan.png")


def components_sheet():
    cells = []
    names = {"cockpit": "recessed cockpit & sensor suite", "magazine": "lateral missile magazine (door open upward: the prompt)", "turret": "main ballistic turret", "interceptor": "perimeter interceptor launcher",
             "rear_leg": "rear leg propulsion assembly", "cooling": "rear cooling arrays (under housings: the prompt)"}
    for key, box in SPEC["insets"].items():
        p = OUT / f"close_{key}.png"
        if not p.exists():
            continue
        c = SHEET.crop(box)
        cells.append(label(row([fit(c, 400), fit(Image.open(p).convert("RGB"), 400)]), names[key]))
    extra = [label(fit(Image.open(OUT / f"close_{k}.png").convert("RGB"), 400), t) for k, t in (("front_leg", "front leg (no inset): armoured housings on the hip's and knee's bearings"), ("foot", "foot (no inset): feet.bastion_pads"),
                                                                                              ("hull", "the carapace: hard plates, stepped panels"), ("cooling_flank", "a cooling housing's flank (the hero)")) if (OUT / f"close_{k}.png").exists()]
    rows = [row(cells[i:i + 2]) for i in range(0, len(cells), 2)] + [row(extra[i:i + 2]) for i in range(0, len(extra), 2)]
    label(stack(rows), "BASTION components: the sheet's inset | the built part").save(CMP / "bastion_components.png")


def pass1_sheet():
    """Concept | first pass | this pass. The first pass's renders are read where BASTION_PASS1 says they are."""
    old = Path(os.environ.get("BASTION_PASS1", ""))
    if not old.is_dir():
        return
    rows = []
    for tag, h in (("hero", 620), ("side", 460), ("rear", 460), ("front", 460)):
        p = old / f"full_{tag}.png"
        if not p.exists():
            continue
        cells = [label(fit(concept(tag, 2), h), f"{tag}: concept"), label(fit(framed(Image.open(p)), h), "first pass (one soft cage)"), label(fit(framed(ours(tag)), h), "this pass (hard plates)")]
        rows.append(row(cells))
    label(stack(rows), "BASTION: concept | first pass | second pass, each pass at its own solved camera").save(CMP / "bastion_vs_pass1.png")


if __name__ == "__main__":
    scores = {"cameras": {}, "flow": {}}
    camera_sheet(scores)
    flow_sheet(scores)
    vs_sheet()
    character_sheet()
    plan_sheet(scores)
    components_sheet()
    pass1_sheet()
    (CMP / "bastion_scores.json").write_text(json.dumps(scores, indent=1), encoding="utf-8")
    for p in sorted(CMP.glob("bastion_*.png")):
        im = Image.open(p)
        im.convert("RGB").resize((round(im.width * 1400 / max(im.size)), round(im.height * 1400 / max(im.size))), Image.LANCZOS).save(p.with_name(p.stem + "_small.jpg"), quality=86)
    print(json.dumps(scores, indent=1))
