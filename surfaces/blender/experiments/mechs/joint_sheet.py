"""The joint library's two sheets, from joint_bench.py's renders and report. Plain Python (Pillow), no Blender.
usage: python joint_sheet.py
Reads MECH_OUT/joints/ and the concepts from MECH_CONCEPTS; crops are joint_crops.json beside this file. Writes
  MECH_OUT/catalog_joints.png   per mechanism: the concept crop | the mechanism at its concept-matched pose and
                                view | its name, family, source, parameters and what the ram solver said
  MECH_OUT/rom_joints.png       per mechanism: the three poses (both ends of the range and the middle), and for
                                each ram a plot over the range of its pin-to-pin length against the closed and
                                open lengths its barrel allows, and of its lever arm against the least asked"""
import json, os, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

here = Path(__file__).resolve().parent
out = Path(os.environ["MECH_OUT"])
assert out.is_absolute()
src = out / "joints"
report = json.loads((src / "report.json").read_text())
crops = json.loads((here / "joint_crops.json").read_text())
concepts = Path(os.environ["MECH_CONCEPTS"])
BG, FG, DIM, OK, BAD = (22, 23, 25), (232, 232, 228), (150, 152, 156), (120, 200, 130), (235, 110, 90)


def font(size, bold=False):
    for name in (("arialbd.ttf",) if bold else ()) + ("arial.ttf",):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


F_NAME, F_TEXT, F_SMALL, F_HEAD = font(26, True), font(17), font(14), font(34, True)
order = ["yoke and clevis", "sleeve hinge", "trunnion", "slew ring with pinion drives", "twin and single rams in recesses", "cable and tendon", "bellows and dust boots",
         "armoured hinge covers", "hands"]
names = sorted(report, key=lambda n: (order.index(report[n]["family"]), list(report).index(n)))


def crop_of(key, h):
    c = crops[key]
    sheet = Image.open(concepts / c["sheet"]).convert("RGB")
    k = sheet.width / 1024
    im = sheet.crop(tuple(int(v * k) for v in c["box"]))
    return im.resize((max(1, round(im.width * h / im.height)), h), Image.LANCZOS)


def fit_w(im, w, h):
    k = min(w / im.width, h / im.height)
    return im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)


def ram_lines(rec):
    lines = []
    for key, f in rec["fits"].items():
        n = "twin rams" if f["twin"] else "ram"
        lines.append((f"{n} '{key}' bore {f['bore'] * 2000:.0f} mm{', trunnion-mounted' if f['tail'] else ''}: {'FITS' if f['ok'] else 'DOES NOT FIT'} over {f['lo']:g}..{f['hi']:g} deg", OK if f["ok"] else BAD))
        lines.append((f"   pins {f['l_min']:.2f}..{f['l_max']:.2f} m, stroke {f['stroke']:.2f} for travel {f['travel']:.2f} (spare {f['spare']:+.2f}), arm >= {f['arm_min']:.2f}"
                      + (f", clearance {f['clear_min']:+.3f}" if f["clear_min"] is not None else ""), FG))
        lines.append(("   " + f["text"].split(";")[0], DIM))
    hits = sum(len(v) for v in rec["clashes"].values())
    if rec["fits"]:
        lines.append((f"mesh check, ram against bodies at {len(rec['clashes'])} built poses: {'clear' if not hits else str(hits) + ' overlaps'}", OK if not hits else BAD))
    for note in rec["notes"][-1] if rec["notes"] else []:
        lines.append((note, DIM))
    return lines


def text_block(draw, x, y, w, rec, name, doc_chars):
    draw.text((x, y), name, font=F_NAME, fill=FG)
    draw.text((x, y + 32), f"{rec['family']}  |  {rec['sheet']}  |  range {rec['lo']:g}..{rec['hi']:g}{' (curl %)' if rec['family'] == 'hands' else ' deg'}", font=F_SMALL, fill=DIM)
    y += 56
    for line in textwrap.wrap(rec["doc"].replace("\n", " "), doc_chars):
        draw.text((x, y), line, font=F_SMALL, fill=FG)
        y += 18
    y += 6
    params = ", ".join(f"{k}={v}" for k, v in rec["params"].items())
    for line in textwrap.wrap("params: " + params, doc_chars):
        draw.text((x, y), line, font=F_SMALL, fill=DIM)
        y += 18
    y += 6
    for line, colour in ram_lines(rec):
        for part in textwrap.wrap(line, doc_chars, subsequent_indent="   "):
            draw.text((x, y), part, font=F_SMALL, fill=colour)
            y += 18
    return y


def plot(draw, box, f):
    """Length and lever arm of one ram over its range."""
    x0, y0, x1, y1 = box
    draw.rectangle(box, outline=(70, 72, 76))
    rows = f["table"]
    lo, hi = rows[0][0], rows[-1][0]
    closed = f["l_min"] - 0.2 * f["bore"]
    opened = closed + f["stroke"]
    top, bottom = max(opened, f["l_max"]) * 1.03, min(closed, f["l_min"]) * 0.9
    X = lambda a: x0 + 6 + (x1 - x0 - 12) * (a - lo) / max(hi - lo, 1e-6)
    Yl = lambda v: y1 - 6 - (y1 - y0 - 12) * (v - bottom) / (top - bottom)
    for value, label in ((closed, "closed"), (opened, "open")):
        draw.line((x0 + 2, Yl(value), x1 - 2, Yl(value)), fill=(110, 110, 60))
        draw.text((x0 + 6, Yl(value) - 15 if label == "closed" else Yl(value) + 1), label, font=F_SMALL, fill=(150, 150, 90))
    draw.line([(X(r[0]), Yl(r[1])) for r in rows], fill=(240, 200, 80), width=3)
    arm_top = max(abs(r[2]) for r in rows) * 1.15
    Ya = lambda v: y1 - 6 - (y1 - y0 - 12) * abs(v) / arm_top
    draw.line((x0 + 2, Ya(f["min_arm"]), x1 - 2, Ya(f["min_arm"])), fill=(60, 90, 120))
    draw.line([(X(r[0]), Ya(r[2])) for r in rows], fill=(110, 180, 240), width=3)
    draw.text((x0 + 6, y0 + 4), "pin-to-pin length", font=F_SMALL, fill=(240, 200, 80))
    draw.text((x0 + 150, y0 + 4), "lever arm (line: least asked)", font=F_SMALL, fill=(110, 180, 240))
    draw.text((x0 + 6, y1 - 20), f"{lo:g}", font=F_SMALL, fill=DIM)
    draw.text((x1 - 40, y1 - 20), f"{hi:g}", font=F_SMALL, fill=DIM)


def header(draw, y, text, w):
    draw.rectangle((0, y, w, y + 44), fill=(48, 50, 54))
    draw.text((16, y + 4), text.upper(), font=F_HEAD, fill=FG)
    return y + 54


def catalog():
    cell_h, cols, col_w = 380, 2, 1500
    rows, last = [], None
    for name in names:
        fam = report[name]["family"]
        if fam != last:
            rows.append(("head", fam))
            last = fam
            line = []
            rows.append(("line", line))
        if len(line) == cols:
            line = []
            rows.append(("line", line))
        line.append(name)
    h = 70 + sum(54 if kind == "head" else cell_h + 10 for kind, _ in rows)
    sheet = Image.new("RGB", (cols * col_w, h), BG)
    draw = ImageDraw.Draw(sheet)
    draw.text((16, 12), f"Joint and articulation library: {len(names)} mechanisms, concept crop | concept-matched build | what it is", font=F_HEAD, fill=FG)
    y = 70
    for kind, value in rows:
        if kind == "head":
            y = header(draw, y, value, cols * col_w)
            continue
        for k, name in enumerate(value):
            rec, x = report[name], k * col_w + 10
            crop = fit_w(crop_of(rec["crop"], cell_h), 360, cell_h)
            sheet.paste(crop, (x, y))
            draw.text((x + 4, y + crop.height - 20), crops[rec["crop"]]["sheet"].split(".")[0] + ": " + rec["crop"], font=F_SMALL, fill=(255, 235, 120))
            ours = Image.open(src / f"{name}_concept.png").convert("RGB").resize((cell_h, cell_h), Image.LANCZOS)
            sheet.paste(ours, (x + 368, y))
            text_block(draw, x + 368 + cell_h + 14, y + 2, col_w - 368 - cell_h - 30, rec, name, 96)
        y += cell_h + 10
    sheet.save(out / "catalog_joints.png")
    print("WROTE", out / "catalog_joints.png", sheet.size)


def rom():
    cell_h, cols, col_w = 430, 2, 1500
    img_w = round(cell_h * 1500 / 800)
    rows = [names[i:i + cols] for i in range(0, len(names), cols)]
    sheet = Image.new("RGB", (cols * col_w, 70 + len(rows) * (cell_h + 12)), BG)
    draw = ImageDraw.Draw(sheet)
    draw.text((16, 12), "Range of motion: each mechanism at the low end, the middle and the high end of its range; each ram's length and lever arm over the range", font=font(28, True), fill=FG)
    y = 70
    for line in rows:
        for k, name in enumerate(line):
            rec, x = report[name], k * col_w + 10
            im = Image.open(src / f"{name}_rom.png").convert("RGB").resize((img_w, cell_h), Image.LANCZOS)
            sheet.paste(im, (x, y))
            unit = "%" if rec["family"] == "hands" else " deg"
            for j, pose in enumerate(rec["poses"]):
                draw.text((x + img_w * (0.2 + 0.3 * j) - 20, y + cell_h - 26), f"{pose:g}{unit}", font=F_TEXT, fill=(255, 235, 120))
            tx = x + img_w + 12
            draw.text((tx, y + 2), name, font=F_NAME, fill=FG)
            draw.text((tx, y + 32), rec["family"], font=F_SMALL, fill=DIM)
            ty = y + 56
            for text, colour in ram_lines(rec):
                for part in textwrap.wrap(text, 88, subsequent_indent="   "):
                    draw.text((tx, ty), part, font=F_SMALL, fill=colour)
                    ty += 18
            fits = list(rec["fits"].values())
            if fits:
                plot(draw, (tx, max(ty + 8, y + cell_h - 190), x + col_w - 30, y + cell_h - 4), fits[0])
        y += cell_h + 12
    sheet.save(out / "rom_joints.png")
    print("WROTE", out / "rom_joints.png", sheet.size)


catalog()
rom()
