"""The feet library's two sheets, from feet_bench.py's renders. Plain Python (Pillow), no Blender.
usage: python feet_sheets.py      MECH_OUT: where feet/ is and where the sheets go; MECH_CONCEPTS: the concept sheets.
catalog_feet.png: per foot, its concept crop, the foot planted, its parameter variant, and its name, parameters,
joints and rams (feet_report_catalog.json). feet_motion.png: per foot, heel strike, flat plant and toe-off."""
import ast, json, os, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
OUT, CONCEPTS = Path(os.environ["MECH_OUT"]), Path(os.environ["MECH_CONCEPTS"])
assert OUT.is_absolute()
SRC = OUT / "feet"
try:
    FONT, BOLD, MONO = ImageFont.truetype("arial.ttf", 19), ImageFont.truetype("arialbd.ttf", 26), ImageFont.truetype("consola.ttf", 17)
except OSError:
    FONT = BOLD = MONO = ImageFont.load_default()
BG = (22, 22, 22)


def registry():
    """feet.FEET as the source declares it, read without Blender: each @concept call and its function's signature."""
    out = {}
    for node in ast.parse((HERE / "feet.py").read_text(encoding="utf-8")).body:
        if isinstance(node, ast.FunctionDef) and node.decorator_list and getattr(node.decorator_list[0].func, "id", "") == "concept":
            call = node.decorator_list[0]
            args = [ast.literal_eval(a) for a in call.args]
            names = [a.arg for a in node.args.args]
            defaults = [ast.literal_eval(d) for d in node.args.defaults]
            params = dict(zip(names[len(names) - len(defaults):], defaults))
            out[node.name] = {"sheet": args[0], "number": args[1], "crop": args[2], "params": {k: v for k, v in params.items() if k not in ("shin", "socket")},
                              "doc": " ".join(ast.get_docstring(node).split())}
    return out


def fit(img, w, h):
    s = min(w / img.width, h / img.height)
    img = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)
    cell = Image.new("RGB", (w, h), BG)
    cell.paste(img, ((w - img.width) // 2, (h - img.height) // 2))
    return cell


def caption(cell, text):
    d = ImageDraw.Draw(cell)
    d.rectangle((0, 0, d.textlength(text, font=FONT) + 16, 28), fill=(0, 0, 0))
    d.text((8, 3), text, font=FONT, fill=(235, 235, 235))
    return cell


def catalog():
    reg = registry()
    report = json.loads((SRC / "feet_report_catalog.json").read_text(encoding="utf-8")) if (SRC / "feet_report_catalog.json").exists() else {}
    cw, ch, tw = 470, 400, 640
    names = [n for n in reg if (SRC / f"{n}.png").exists()]
    sheet = Image.new("RGB", (3 * cw + tw + 5 * 8, len(names) * (ch + 8) + 8), BG)
    for row, name in enumerate(names):
        e, y = reg[name], 8 + row * (ch + 8)
        crop = Image.open(CONCEPTS / f"{e['number']}.webp").convert("RGB").crop(tuple(e["crop"]))
        sheet.paste(caption(fit(crop, cw, ch), f"concept {e['number']}: {e['sheet']}"), (8, y))
        sheet.paste(caption(fit(Image.open(SRC / f"{name}.png").convert("RGB"), cw, ch), "built, planted"), (16 + cw, y))
        rep = report.get(name, {})
        var = SRC / f"{name}_var.png"
        if var.exists():
            vt = ", ".join(f"{k}={v}" for k, v in rep.get("variant", {}).items()) or "variant"
            sheet.paste(caption(fit(Image.open(var).convert("RGB"), cw, ch), vt), (24 + 2 * cw, y))
        d = ImageDraw.Draw(sheet)
        x = 32 + 3 * cw
        d.text((x, y + 4), f"feet.{name}", font=BOLD, fill=(240, 240, 240))
        lines = textwrap.wrap(", ".join(f"{k}={v}" for k, v in e["params"].items()), 60)
        joints = rep.get("joints", {}).get("joints", [])
        if rep:
            pitch = sum(1 for j in joints if j.get("mechanism") == "toe_pitch")
            splay = sum(1 for j in joints if j.get("mechanism") == "toe_splay")
            rams = rep.get("rams", [])
            lines += ["", f"{rep['toes']} toes, {rep['segments']} segments; kit joints: {pitch} pitch, {splay} splay",
                      f"rams seated by ram core: {sum(1 for r in rams if r['ok'])} of {len(rams)}" + (f"; ram/armour overlaps: {len(rep.get('clashes', []))}" if rams else "")]
        for k, line in enumerate(lines):
            d.text((x, y + 42 + 21 * k), line, font=MONO, fill=(170, 210, 170) if k < len(lines) - (3 if rep else 0) else (210, 200, 150))
        for k, line in enumerate(textwrap.wrap(e["doc"], 66)[:11]):
            d.text((x, y + 42 + 21 * len(lines) + 12 + 22 * k), line, font=FONT, fill=(200, 200, 200))
    sheet.save(OUT / "catalog_feet.png")
    print("WROTE", OUT / "catalog_feet.png", sheet.size, len(names), "feet")


def motion():
    reg = registry()
    names = [n for n in reg if (SRC / f"{n}_motion.png").exists()]
    w, h = 1800, 620
    sheet = Image.new("RGB", (w + 16, len(names) * (h + 8) + 8), BG)
    for row, name in enumerate(names):
        y = 8 + row * (h + 8)
        strip = Image.open(SRC / f"{name}_motion.png").convert("RGB")
        d = ImageDraw.Draw(strip)
        d.rectangle((0, 0, w, 34), fill=(0, 0, 0))
        d.text((10, 3), f"feet.{name}  ({reg[name]['sheet']})", font=BOLD, fill=(240, 240, 240))
        for k, text in enumerate(("heel strike: nose up 14, rear toes flat, toes closed", "flat plant: toes fanned", "toe-off: heel up 38, toes rolled and left on the ground")):
            d.text((w * (2 * k + 1) // 6 - d.textlength(text, font=FONT) // 2, h - 30), text, font=FONT, fill=(20, 20, 20))
        sheet.paste(strip, (8, y))
    sheet.save(OUT / "feet_motion.png")
    print("WROTE", OUT / "feet_motion.png", sheet.size, len(names), "feet")


catalog()
motion()
