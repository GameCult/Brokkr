"""STAG's comparison sheets, from stag.py's renders and the concept sheet (images/37.webp). Plain Python, Pillow and
numpy; brokkr_reference.core for the flow score.

  python stag_sheets.py <images dir> [stage]     writes MECH_OUT/compare/stag_*.png:
    stag_camera.png        each solved view: the marked joints (red) and the build's joints through the camera (cyan)
    stag_flowlines.png     the hero view's traced lines (yellow) over the built edges the hero camera sees (cyan),
                           and each line's flow score (core.along: on, off, run)
    stag_vs_concept.png    hero and rear three-quarter: the concept, ours at the solved camera, the silhouettes
    stag_character.png     the character: the concept's arrays beside ours at the hero camera, whole and alone
    stag_sensor_arrays.png the SENSOR ARRAY DETAIL inset beside our left array at the inset's solved camera
    stag_components.png    the turns, the free cages over their shells, the feet and arms cropped from the turns
    stag_torso.png         the hero's torso: the concept's crop beside ours at the posed hero camera
    stag_vs_passes.png     passes 1 to 3 (PASS1, PASS2, PASS3: their out/stag) beside pass 4 and the concept: hero,
                           rear three-quarter, the arrays alone, the rear elevation
The hero and rear three-quarter renders are the posed builds' (STAG_POSE=hero, rear3q: stag_points_<view>.json,
stag_skeleton_<view>.json); the rest are the stance build's.
"""
import importlib.util
import json
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import stag_form as SF  # noqa: E402

SURFACE = Path(os.environ.get("BROKKR_SURFACE", HERE.parents[1]))
spec = importlib.util.spec_from_file_location("reference_core", SURFACE / "brokkr_reference" / "core.py")
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)

IMAGES = Path(sys.argv[1])
STAGE = sys.argv[2] if len(sys.argv) > 2 else "full"
OUT = Path(os.environ["MECH_OUT"])
R = OUT / "stag"
CMP = OUT / "compare"
CMP.mkdir(parents=True, exist_ok=True)
SHEET = Image.open(IMAGES / "37.webp").convert("RGB")
C = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["stag"]
CAMS = SF.cameras()
BG = (24, 24, 24)
try:
    FONT = ImageFont.truetype("arial.ttf", 22)
    SMALL = ImageFont.truetype("arial.ttf", 16)
except OSError:
    FONT = SMALL = ImageFont.load_default()


def fit(img, h):
    return img.resize((max(1, round(img.width * h / img.height)), h), Image.LANCZOS)


def label(img, text, font=FONT):
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, img.width, 30], fill=(0, 0, 0))
    d.text((8, 4), text, fill=(255, 255, 255), font=font)
    return img


def row(images, h, gap=8):
    ims = [fit(i, h) for i in images]
    out = Image.new("RGB", (sum(i.width for i in ims) + gap * (len(ims) - 1), h), BG)
    x = 0
    for i in ims:
        out.paste(i, (x, 0))
        x += i.width + gap
    return out


def stack(rows, gap=8):
    w = max(r.width for r in rows)
    out = Image.new("RGB", (w, sum(r.height for r in rows) + gap * (len(rows) - 1)), BG)
    y = 0
    for r in rows:
        out.paste(r, (0, y))
        y += r.height + gap
    return out


def concept(box, scale=1.0):
    return SHEET.crop(tuple(box))


def render(stem):
    p = R / f"{stem}.png"
    if not p.exists():
        return None
    im = Image.open(p)
    if im.mode == "RGBA":
        bg = Image.new("RGBA", im.size, (200, 200, 205, 255))
        bg.alpha_composite(im)
        im = bg
    return im.convert("RGB")


def text_panel(lines, w, h):
    im = Image.new("RGB", (w, h), (12, 12, 12))
    d = ImageDraw.Draw(im)
    for i, line in enumerate(lines):
        d.text((10, 8 + 20 * i), line, fill=(230, 230, 230), font=SMALL)
    return im


def built_points(tag):
    suffix = f"_{tag}" if tag in ("hero", "rear3q") else ""
    built = json.loads((R / f"stag_skeleton{suffix}.json").read_text(encoding="utf-8"))["built"]
    built.update(json.loads((R / f"stag_points{suffix}.json").read_text(encoding="utf-8")))
    if suffix:              # the posed points the build does not write (n37, soles' middles) from the solve's own
        built.update({k: v for k, v in CAMS[tag]["solved"]["joints"].items() if k not in built})
    return built


def camera_sheet():
    rows, lines = [], []
    for tag in ("hero", "rear3q", "rear", "side"):
        built = built_points(tag)
        cam = CAMS[tag]
        box = cam["box"]
        z = 700 / (box[3] - box[1])
        im = fit(concept(box), 700).copy()
        d = ImageDraw.Draw(im)
        marks = dict(C["skeleton"]["views"][tag]["joints"])
        marks.update({k: v for k, v in C["marks"].get(tag, {}).items() if not k.startswith("_")})
        names = [k for k in marks if k in built]
        proj = core.project(cam, [built[k] for k in names])
        res = []
        for k, p in zip(names, proj):
            m = marks[k]
            mx, my = (m[0] - box[0]) * z, (m[1] - box[1]) * z
            px, py = (p[0] - box[0]) * z, (p[1] - box[1]) * z
            d.line([mx, my, px, py], fill=(255, 255, 0), width=2)
            d.ellipse([mx - 6, my - 6, mx + 6, my + 6], outline=(255, 40, 40), width=3)
            d.ellipse([px - 5, py - 5, px + 5, py + 5], fill=(0, 230, 255))
            res.append(np.hypot(p[0] - m[0], p[1] - m[1]))
        rms = float(np.sqrt(np.mean(np.square(res)))) if res else 0.0
        lines.append(f"{tag}: model {cam['model']}, lens {cam['lens']:.0f} mm, solve rms {cam['rms']:.1f} px, built joints rms {rms:.1f} px ({len(res)})")
        rows.append(label(im, f"{tag}: rms {rms:.1f} px"))
    for tag in ("hero", "rear3q"):
        h = CAMS[tag]
        lines.append(f"{tag} solved with the pose (stag_hero.py): " + ", ".join(f"{k} {v:.1f}" for k, v in h["solved"]["pose"].items()))
        lines.append(f"{tag} eye {h['C'][2]:.2f} m, {h['distance']:.1f} m off, azimuth {h['azimuth']:.0f} (held; the marks leave it open), horizon v {h['horizon']:.0f} "
                     f"(marked {C['marks'][tag + '_horizon']}); both soles on the ground (the hock solved for contact)")
    sheet = stack([row(rows, 700), text_panel(lines, 1800, 150)])
    sheet.save(CMP / "stag_camera.png")
    return lines


def flow_sheet():
    path = R / f"{STAGE}_edges_hero.json"
    if not path.exists():
        return []
    edges = json.loads(path.read_text(encoding="utf-8"))
    segs = edges["segments"] if isinstance(edges, dict) else edges
    segs = np.asarray([s["seg"] if isinstance(s, dict) else s[:4] for s in segs], float)
    box = CAMS["hero"]["box"]
    height = C["skeleton"]["views"]["hero"]["ground"] - C["skeleton"]["views"]["hero"]["top"]
    traced = C["lines"]["hero"]
    scores = {tag: core.along(np.asarray(line, float), segs, height) for tag, line in traced.items()}
    z = 1000 / (box[3] - box[1])
    base = fit(concept(box), 1000).convert("L").convert("RGB")
    base = Image.blend(base, Image.new("RGB", base.size, (0, 0, 0)), 0.45)
    ours = render(f"{STAGE}_hero")
    d = ImageDraw.Draw(base)
    for s in segs:
        d.line([(s[0] - box[0]) * z, (s[1] - box[1]) * z, (s[2] - box[0]) * z, (s[3] - box[1]) * z], fill=(0, 220, 255), width=1)
    for tag, line in traced.items():
        pts = [((u - box[0]) * z, (v - box[1]) * z) for u, v in line]
        d.line(pts, fill=(255, 220, 0), width=4)
        d.text(pts[-1], tag, fill=(255, 255, 255), font=SMALL)
    lines = [f"{tag:10s} on {s['on']:.2f}  off {s['off']:.2f}%  run {s['run']:.2f}" for tag, s in scores.items()]
    sheet = stack([row([label(base, "hero: traced lines (yellow), built edges (cyan)"), label(ours, "ours, hero camera")] if ours else [base], 1000),
                   text_panel(lines, 1400, 24 + 20 * len(lines))])
    sheet.save(CMP / "stag_flowlines.png")
    return lines


def overlap(tag):
    sil = R / f"{STAGE}_sil_{tag}.png"
    if not sil.exists():
        return None
    return Image.open(sil).convert("L")


def vs_sheet():
    rows = []
    for tag, title in (("hero", "hero"), ("rear3q", "rear three-quarter")):
        box = CAMS[tag]["box"]
        ours = render(f"{STAGE}_{tag}")
        if ours is None:
            continue
        rows.append(row([label(concept(box).resize(ours.size, Image.LANCZOS), f"concept, {title}"), label(ours, f"ours at the solved camera ({CAMS[tag]['model']}, {CAMS[tag]['lens']:.0f} mm)")], 1000))
        if tag == "hero":
            wide = render(f"{STAGE}_hero_wide")
            if wide is not None:
                rows[-1] = row([rows[-1], label(wide, "ours, the hero camera framed wider")], 1000)
    small = [render(f"{STAGE}_{t}") for t in ("rear", "side")]
    small = [label(i, t) for i, t in zip(small, ("rear elevation", "left elevation")) if i is not None]
    orth = [label(concept(CAMS[t]["box"]).resize((300, round(300 * (CAMS[t]["box"][3] - CAMS[t]["box"][1]) / (CAMS[t]["box"][2] - CAMS[t]["box"][0]))), Image.LANCZOS), t) for t in ("rear", "side")]
    rows.append(row(orth[:1] + small[:1] + orth[1:] + small[1:], 700))
    stack(rows).save(CMP / "stag_vs_concept.png")


def character_sheet():
    ims = [label(concept([0, 0, 470, 180]).resize((1100, round(1100 * 180 / 470)), Image.LANCZOS), "concept, hero view: the arrays")]
    for stem, title in ((f"{STAGE}_hero_arrays", "ours at the hero camera"), (f"{STAGE}_arrays_hero", "ours, the arrays alone")):
        im = render(stem)
        if im is not None:
            ims.append(label(im, title))
    stack([fit(i, 430) for i in ims]).save(CMP / "stag_character.png")


def sensor_sheet():
    ins = C["housings"]["inset"]
    ims = [label(concept(ins["box"]), "SENSOR ARRAY DETAIL (inset)")]
    for stem, title in ((f"{STAGE}_inset_full", "ours, the inset's solved camera"), (f"{STAGE}_arrays_inset", "ours, the arrays alone")):
        im = render(stem)
        if im is not None:
            ims.append(label(im, title))
    lines = []
    if "inset" in CAMS:
        cam = CAMS["inset"]
        lines.append(f"inset camera: solved from {len(cam['residuals'])} built points (housing faces, node, root), rms {cam['rms']:.1f} px, lens {cam['lens']:.0f} mm")
    sheet = row(ims, 700)
    if lines:
        sheet = stack([sheet, text_panel(lines, sheet.width, 40)])
    sheet.save(CMP / "stag_sensor_arrays.png")


def components_sheet():
    turns = [render(f"{STAGE}_turn_{a:03d}") for a in (35, 90, 180, 300)]
    turns = [label(t, f"turn {a}") for t, a in zip(turns, (35, 90, 180, 300)) if t is not None]
    rows = []
    if turns:
        rows.append(row(turns, 600))
    cages = render("cages")
    rep = json.loads((R / "stag_report.json").read_text(encoding="utf-8"))
    lines = [f"{n:22s} verts {c['verts']:3d}  faces {c['faces']:2d}  tris {c['triangles']}  creased {c['creased']:2d}/{c['edges']:2d} = {100 * c['crease_share']:.0f}%  poles {c['poles']}" for n, c in rep["cages"].items()]
    if cages is not None:
        rows.append(row([label(cages, "free cages: edges black, creases red, poles yellow"), text_panel(lines, 760, 1000)], 900))
    stack(rows).save(CMP / "stag_components.png")
    return lines


def torso_sheet():
    box = [120, 90, 400, 330]
    ours = render(f"{STAGE}_hero_torso")
    if ours is None:
        return
    row([label(concept(box), "concept, hero: the torso"), label(ours, "ours at the posed hero camera")], 700).save(CMP / "stag_torso.png")


def passes_sheet():
    olds = [("pass 1", Path(os.environ.get("PASS1", "F:/aeth-wt/fable-stag/out/stag"))), ("pass 2", Path(os.environ.get("PASS2", "F:/aeth-wt/fable-stag-2/out/stag"))),
            ("pass 3", Path(os.environ.get("PASS3", "F:/aeth-wt/fable-stag-3/out/stag")))]

    def old(root, stem):
        q = root / f"{stem}.png"
        if not q.exists():
            return None
        im = Image.open(q)
        if im.mode == "RGBA":
            bg = Image.new("RGBA", im.size, (200, 200, 205, 255))
            bg.alpha_composite(im)
            im = bg
        return im.convert("RGB")
    rows = []
    for stem, box, title, h in (("hero", CAMS["hero"]["box"], "hero", 900), ("rear3q", CAMS["rear3q"]["box"], "rear three-quarter", 900),
                                ("arrays_hero", [0, 0, 470, 180], "the arrays alone, hero camera", 300), ("rear", CAMS["rear"]["box"], "rear elevation", 700)):
        ims = [label(concept(box), f"concept, {title}")]
        for name, root in olds:
            a = old(root, f"full_{stem}")
            ims += [label(a, name)] if a is not None else []
        b = render(f"{STAGE}_{stem}")
        ims += [label(b, "pass 4")] if b is not None else []
        rows.append(row(ims, h))
    stack(rows).save(CMP / "stag_vs_passes.png")


if __name__ == "__main__":
    for fn in (camera_sheet, flow_sheet, vs_sheet, character_sheet, sensor_sheet, components_sheet, torso_sheet, passes_sheet):
        try:
            got = fn()
            for line in got or []:
                print(fn.__name__, line)
        except Exception as error:
            import traceback
            traceback.print_exc()
            print("SHEET FAILED", fn.__name__, type(error).__name__, error)
    print("wrote", sorted(p.name for p in CMP.glob("stag_*.png")))
