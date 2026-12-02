"""Lays out the walk's side sheet and the rig's contact sheet from walk_anim.py's renders and reports. Plain Python
with Pillow, no Blender: python walk_sheet.py <out dir> <breaker|seraph> [side|rig]
  side  <name>_walk_side.png: the walk strobed from the side with the paths of both soles, toes, heels and the pelvis
        drawn over it and the footfalls marked; under it eight phases of one gait cycle; the fit and what was attained.
  rig   <name>_rig_sheet.png: the armature over the dimmed mech from three sides, a pin along every DOF's axis in its
        mechanism's colour, the count of bones per mechanism, and the bone table (axis, limits, order)."""
import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT, name = Path(sys.argv[1]), sys.argv[2]
what = sys.argv[3] if len(sys.argv) > 3 else "both"


def font(size, mono=False):
    try:
        return ImageFont.truetype("C:/Windows/Fonts/consola.ttf" if mono else "C:/Windows/Fonts/arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


BG = (232, 234, 238)
INK = (20, 22, 26)
COL = {"L": (200, 40, 30), "R": (25, 80, 200)}


def side():
    rep = json.loads((OUT / f"{name}_walk_report.json").read_text(encoding="utf-8"))
    s, fit, att = rep["side"], rep["fit"], rep["attained"]
    sw, sh = s["size"]
    ppm = sw / (s["y_hi"] - s["y_lo"])

    def px(p):
        return ((p[1] - s["y_lo"]) * ppm, sh / 2 - (p[2] - s["z_mid"]) * ppm)
    top = Image.new("RGBA", (sw, sh), (*BG, 255))
    frames = sorted(set(s["strobe"]))
    for k, fr in enumerate(frames):
        im = Image.open(OUT / f"{name}_walk" / f"side{fr:04d}.png").convert("RGBA")
        if k < len(frames) - 1:                     # earlier poses are ghosts; the last stands solid
            a = im.getchannel("A").point(lambda v: int(v * 0.55))
            im.putalpha(a)
        top.alpha_composite(im)
    d = ImageDraw.Draw(top)
    gy = px((0, 0, fit["ground"]))[1]
    d.line([(0, gy), (sw, gy)], fill=(90, 90, 90), width=2)
    for m in range(int(math.ceil(s["y_lo"])), int(s["y_hi"]) + 1):
        x = px((0, m, 0))[0]
        d.line([(x, gy), (x, gy + (14 if m % 5 == 0 else 7))], fill=(90, 90, 90), width=2)
        if m % 5 == 0:
            d.text((x + 3, gy + 12), f"{m} m", fill=(70, 70, 70), font=font(18))
    P = rep["paths"]
    for sd in "LR":
        for key, w in ((f"toe{sd}", 1), (f"heel{sd}", 1), (f"sole{sd}", 4)):
            d.line([px(p) for p in P[key]], fill=COL[sd] + (255,), width=w)
        planted = rep["planted"][sd]
        for i in range(1, len(planted)):
            if planted[i] and not planted[i - 1]:   # a footfall
                x, y = px(P[f"sole{sd}"][i])
                d.polygon([(x, y), (x - 9, y + 20), (x + 9, y + 20)], fill=COL[sd] + (255,))
    d.line([px(p) for p in P["pelvis"]], fill=(20, 140, 60, 255), width=3)
    d.text((14, 10), "sole paths: left red, right blue (thin: toe and heel); pelvis green; triangles are footfalls", fill=INK, font=font(22))
    cyc = [Image.open(OUT / f"{name}_walk" / f"cyc{fr:04d}.png").convert("RGBA") for fr in s["cycle"]]
    cw = sw // len(cyc)
    strip = Image.new("RGBA", (sw, cw), (*BG, 255))
    for k, im in enumerate(cyc):
        im = im.resize((cw, cw), Image.LANCZOS)
        strip.alpha_composite(im, (k * cw, 0))
        ImageDraw.Draw(strip).text((k * cw + 8, 6), f"cycle phase {k}/8  frame {s['cycle'][k]}", fill=INK, font=font(18))
    text = [f"{name.upper()} walk, retargeted from clips/walk.json (the same goals drive every chassis)",
            f"fit: hip {fit['hip']:.2f} m, leg {fit['leg']:.2f} m, flat-foot reach fore {fit['reach']['fore']:.2f} aft {fit['reach']['aft']:.2f} m -> step {fit['step']:.2f} m, stride {2 * fit['step']:.2f} m; "
            f"gait period {fit['period']:.2f} s; {rep['frames']} frames at {rep['fps']} fps",
            f"attained: planted-foot slip {att['slip'] * 1000:.1f} mm, sole tilt {att.get('tilt', 0):.2f} deg; pelvis height miss {att['pelvis_z'] * 1000:.0f} mm, path miss {att['pelvis_y'] * 1000:.0f} mm; "
            f"sway {100 * (att['sway'] or 0):.0f} % of the goal, pelvis yaw {100 * (att['yaw'] or 0):.0f} % (a goal with no axis on this chassis is given up, not paid for with a sliding foot)",
            "driven rams: " + "; ".join(f"{k.replace('Leg', '').replace('RecessRam', '')} {m['travel'][0]:+.2f}..{m['travel'][1]:+.2f} m (seat {min(m['bottom'], m['gland']):.2f})" for k, m in rep["rams"].items())
            + (f"; hoses' ends {min(h[0] for h in rep['hoses'].values()):.2f}..{max(h[1] for h in rep['hoses'].values()):.2f} of their built span" if rep["hoses"] else "")]
    th = 34 * len(text) + 20
    sheet = Image.new("RGB", (sw, sh + cw + th), BG)
    sheet.paste(top.convert("RGB"), (0, 0))
    sheet.paste(strip.convert("RGB"), (0, sh))
    d = ImageDraw.Draw(sheet)
    for k, line in enumerate(text):
        d.text((14, sh + cw + 10 + 34 * k), line, fill=INK, font=font(22 if k else 26))
    sheet.save(OUT / f"{name}_walk_side.png")
    print("wrote", OUT / f"{name}_walk_side.png", sheet.size)


def rig():
    v = json.loads((OUT / f"{name}_rig_views.json").read_text(encoding="utf-8"))
    S = 1100
    colors = {k: tuple(int(255 * c) for c in col) for k, col in v["colors"].items()}
    panels = []
    for vn in ("front", "side", "quarter"):
        base = Image.new("RGBA", (S, S), (*BG, 255))
        solid = Image.open(OUT / f"{name}_rig_{vn}_solid.png").convert("RGBA")
        solid.putalpha(solid.getchannel("A").point(lambda a: int(a * 0.3)))
        base.alpha_composite(solid)
        base.alpha_composite(Image.open(OUT / f"{name}_rig_{vn}_pins.png").convert("RGBA"))
        d = ImageDraw.Draw(base)
        d.text((12, 10), vn, fill=INK, font=font(26))
        if vn != "side":
            used = []
            for nm, mech, kind, (x, y) in v["views"][vn]:
                px, py = x * S + 10, (1 - y) * S - 8
                while any(abs(px - ux) < 150 and abs(py - uy) < 16 for ux, uy in used):
                    py += 16
                used.append((px, py))
                d.text((px, py), nm, fill=(0, 0, 0), font=font(15))
        panels.append(base.convert("RGB"))
    lines = v["lines"]
    tw = 1150
    table = Image.new("RGB", (tw, S), (250, 250, 250))
    d = ImageDraw.Draw(table)
    total = sum(v["count"].values())
    d.text((16, 12), f"{name.upper()}: {total} bones, one per mechanical degree of freedom (and Root, the free pelvis)", fill=INK, font=font(24))
    y = 56
    d.text((16, y), "bones per mechanism", fill=INK, font=font(20))
    y += 30
    for mech, n in sorted(v["count"].items(), key=lambda kv: -kv[1]):
        d.rectangle([16, y + 2, 16 + 26 * n, y + 20], fill=colors.get(mech, (120, 120, 120)))
        d.text((16 + 26 * max(n, 2) + 14, y), f"{n}  {mech}", fill=INK, font=font(19))
        y += 26
    y += 12
    d.text((16, y), "depth  bone                   kind   mechanism       axis (rig space)         limits about the built pose", fill=(90, 90, 90), font=font(15, True))
    y += 22
    for line in lines:
        mech = next((m for m in colors if f" {m} " in line + " " and line[32:48].strip() == m), None)
        d.rectangle([6, y + 3, 14, y + 15], fill=colors.get(line[32:48].strip(), (120, 120, 120)))
        d.text((20, y), ("  " * int(line[0])) + line[2:] if False else line, fill=INK, font=font(15, True))
        y += 20
    y += 12
    for t in (f"driven, never keyed: {v['rams']} rams (barrel and rod track each other's pins), {v['hoses']} hoses (ends hooked to their hosts)",
              "each bone lies along its axis (a pin where the pin is); axis, limits, order and mechanism are custom",
              "properties on the bone, and the limits are also the bone's IK lock and limit fields (the ShipJoint shape)",
              "limits marked by a ram are drawn in to the stroke a ram between those pins has"):
        d.text((16, y), t, fill=INK, font=font(17))
        y += 24
    sheet = Image.new("RGB", (S * 3 + tw, S), BG)
    for k, p in enumerate(panels):
        sheet.paste(p, (k * S, 0))
    sheet.paste(table, (3 * S, 0))
    sheet.save(OUT / f"{name}_rig_sheet.png")
    print("wrote", OUT / f"{name}_rig_sheet.png", sheet.size)


def mech():
    rows = json.loads((OUT / f"{name}_mech_views.json").read_text(encoding="utf-8"))
    S = 700
    sheet = Image.new("RGB", (4 * S, 2 * S + 44), BG)
    d = ImageDraw.Draw(sheet)
    for k, row in enumerate(rows):
        im = Image.open(OUT / f"{name}_walk" / f"mech{row['frame']:04d}.png").convert("RGB")
        x, y = (k % 4) * S, (k // 4) * S
        sheet.paste(im, (x, y))
        lines = [f"frame {row['frame']}  (cycle phase {k}/8)"] + [f"{n.split('.')[-1]}: travel {r['travel']:+.3f} m, rod end {r['bottom']:.2f} m off the bottom, {r['gland']:.2f} m inside the gland" for n, r in row["rams"].items()]
        if row["hoses"]:
            lines.append(f"knee hoses' ends at {min(row['hoses'].values()):.2f}..{max(row['hoses'].values()):.2f} of their built span")
        for j, line in enumerate(lines):
            d.text((x + 9, y + 7 + 22 * j), line, fill=(255, 255, 255), font=font(18), stroke_width=2, stroke_fill=(0, 0, 0))
    d.text((12, 2 * S + 8), f"{name.upper()}: the right lower leg's driven mechanisms through one gait cycle. Nothing here is keyed: barrel and rod each track the other's pin from the ankle's solved angles; the same arithmetic is Model.rams().", fill=INK, font=font(22))
    sheet.save(OUT / f"{name}_mech_sheet.png")
    print("wrote", OUT / f"{name}_mech_sheet.png", sheet.size)


if what == "mech":
    mech()
if what in ("side", "both"):
    side()
if what in ("rig", "both"):
    rig()
