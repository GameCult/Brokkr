"""WYVERN's comparison sheets, from what wyvern.py and wyvern_wingbench.py wrote under MECH_OUT/wyvern. Plain Python
with Pillow and numpy; no Blender. Writes MECH_OUT/compare/:

  wyvern_camera.png       the sheet's hero, front and rear views with the marked joints (red) and the build's joints
                          through each view's camera (cyan), the error of each
  wyvern_flowlines.png    the traced lines on the concept | the same lines (red) over the build's hero render with the
                          built edges the camera sees (cyan) | brokkr_reference's along() of each line
  wyvern_vs_concept.png   hero, front and rear: the concept beside the build at the same camera, the whole mech in frame
  wyvern_character.png    the character, the wing: concept crops beside the build's, and the wings alone
  wyvern_components.png   each inset beside the build's part
  wyvern_deployment.png   stowed, mid-deploy and spread beside the concept's DEPLOYMENT SEQUENCE diagram, and the fold's
                          clearance sweep (wyvern_clearance.json)
  wyvern_vs_pass1.png     the concept beside the first, second and third passes: the hero, the torso and legs at the
                          hero camera, the rear, the stow (MECH_PASS1, MECH_PASS2: those passes' output folders)
"""
import importlib.util
import json
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
OUT = Path(os.environ["MECH_OUT"])
SRC, DST = OUT / "wyvern", OUT / "compare"
DST.mkdir(parents=True, exist_ok=True)
SPEC = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["wyvern"]
SHEET = Image.open(Path(os.environ["MECH_CONCEPTS"]) / SPEC["sheet"]).convert("RGB")
VIEWS = SPEC["skeleton"]["views"]
BG = (24, 24, 24)
SKY = (128, 132, 138)
spec = importlib.util.spec_from_file_location("reference_core", Path(os.environ["BROKKR_SURFACE"]) / "brokkr_reference" / "core.py")
RC = importlib.util.module_from_spec(spec)
sys.modules["reference_core"] = RC
spec.loader.exec_module(RC)


def font(size=20):
    try:
        return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


def crop(box):
    return SHEET.crop(tuple(box))


def load(name):
    path = SRC / name
    if not path.exists():
        img = Image.new("RGB", (400, 300), (60, 20, 20))
        ImageDraw.Draw(img).text((10, 10), f"missing {name}", fill=(255, 255, 255))
        return img
    img = Image.open(path)
    if img.mode == "RGBA":
        bg = Image.new("RGBA", img.size, SKY + (255,))
        bg.alpha_composite(img)
        img = bg
    return img.convert("RGB")


def fit(img, h):
    return img.resize((max(1, round(img.width * h / img.height)), h), Image.LANCZOS)


def label(img, text, size=20):
    out = Image.new("RGB", (img.width, img.height + size + 12), BG)
    out.paste(img, (0, size + 12))
    ImageDraw.Draw(out).text((6, 4), text, fill=(235, 235, 235), font=font(size))
    return out


def row(images, gap=8):
    h = max(i.height for i in images)
    out = Image.new("RGB", (sum(i.width for i in images) + gap * (len(images) - 1), h), BG)
    x = 0
    for i in images:
        out.paste(i, (x, 0))
        x += i.width + gap
    return out


def stack(rows, gap=10):
    out = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows) + gap * (len(rows) - 1)), BG)
    y = 0
    for r in rows:
        out.paste(r, (0, y))
        y += r.height + gap
    return out


def text_panel(lines, w, h, size=18):
    img = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        d.text((10, 8 + i * (size + 6)), line, fill=(230, 230, 230), font=font(size))
    return img


skel = json.loads((SRC / "wyvern_skeleton_full.json").read_text(encoding="utf-8"))
cams = json.loads((HERE / "wyvern_cameras.json").read_text(encoding="utf-8"))

# --- camera -----------------------------------------------------------------------------------------------------------------
panels = []
for tag in ("hero", "front", "rear"):
    view, box = VIEWS[tag], VIEWS[tag]["box"]
    k = 620 / (box[3] - box[1])
    img = fit(crop(box), 620)
    d = ImageDraw.Draw(img)
    proj = skel["views"][tag]["projected"]
    for name, (u, v) in skel["views"][tag]["marks"].items():
        if name not in proj:
            continue
        wingy = name.startswith(("wing_", "lead_", "trail_", "muzzle_"))
        x, y = (u - box[0]) * k, (v - box[1]) * k
        d.ellipse((x - 5, y - 5, x + 5, y + 5), outline=(255, 40, 40) if not wingy else (255, 120, 255), width=3)
        px, py = (proj[name][0] - box[0]) * k, (proj[name][1] - box[1]) * k
        d.line((x, y, px, py), fill=(255, 220, 0), width=2)
        d.rectangle((px - 4, py - 4, px + 4, py + 4), outline=(0, 230, 255), width=3)
    c = cams[tag]
    sv = skel["views"][tag]
    how = {"hero": f"solved with the wings' pose from 17 marks (wyvern_hero.py: {c.get('rms', 0):.1f} px in the solve)", "front": "solved (brokkr_reference, square-on), first pass's", "rear": "framed from the figure's top and ground lines, first pass's"}[tag]
    panels.append(label(img, f"{tag}: {how}; the build's body marks rms {sv['rms']:.1f} px, wing marks (magenta) {sv['wing_rms']:.1f} px, of {view['ground'] - view['top']}; lens {c['lens']:.0f} mm, {c['distance']:.0f} m, azimuth {c['azimuth']:.0f}", 15))
row(panels).save(DST / "wyvern_camera.png")

# --- vs concept -------------------------------------------------------------------------------------------------------------
H = 760
rows = [row([label(fit(crop(VIEWS["hero"]["box"]), H), "concept, hero view"), label(fit(load("full_hero.png"), H), "this build at the solved hero camera (wings spread: bearing 39, swept 4)")])]
rows.append(row([label(fit(crop(VIEWS[tag]["box"]), 520), f"concept, {tag} view") for tag in ("front", "rear")][:1] + [label(fit(load("full_front.png"), 520), "this build, front camera (the same pose)")]
                + [label(fit(crop(VIEWS["rear"]["box"]), 520), "concept, rear view (labelled SIDE VIEW)"), label(fit(load("full_rear.png"), 520), "this build, rear camera")]))
stack(rows).save(DST / "wyvern_vs_concept.png")

# --- flow lines -------------------------------------------------------------------------------------------------------------
flow, box = SPEC["flow"], VIEWS["hero"]["box"]
edges_path = SRC / "full_edges_hero.json"
if edges_path.exists():
    segs = [e["seg"] for e in json.loads(edges_path.read_text(encoding="utf-8"))]
    height = VIEWS["hero"]["ground"] - VIEWS["hero"]["top"]
    k = H / (box[3] - box[1])
    a, b = fit(crop(box), H), fit(load("full_hero.png"), H)
    da, db = ImageDraw.Draw(a), ImageDraw.Draw(b)
    for u0, v0, u1, v1 in segs:
        db.line(((u0 - box[0]) * k, (v0 - box[1]) * k, (u1 - box[0]) * k, (v1 - box[1]) * k), fill=(0, 230, 255), width=1)
    scores, lines = {}, []
    for tag, pts in flow["lines"].items():
        col = (255, 40, 40) if tag in flow["character"] else (255, 150, 0)
        for d in (da, db):
            d.line([((u - box[0]) * k, (v - box[1]) * k) for u, v in pts], fill=col, width=4)
        sc = RC.along(pts, segs, height)
        scores[tag] = sc
        on, off, run = (sc[key] for key in ("on", "off", "run")) if isinstance(sc, dict) else sc
        lines.append(f"{tag:14s} on {100 * on:3.0f}%  off {off:4.2f}%  run {100 * run:3.0f}%" + ("   CHARACTER" if tag in flow["character"] else ""))
    (DST / "wyvern_scores.json").write_text(json.dumps({"flow": scores}, indent=1, default=float), encoding="utf-8")
    note = ["brokkr_reference along(): on = share of the traced line with a built", "edge within 1% of the figure's height and 20 degrees; off = mean", "distance in % of height (capped at 5); run = longest unbroken share.", "",
            *lines, "", "The wing's leading edge is the character line (red): level along", "the inner panel, raked down along the outer one. The wings are sized", "and posed to the hero (wyvern_hero.py); the leading rims are trace-fitted", "in view (brokkr_reference.fit_shell; depth is the pose's).",
            "", "Third pass: the tip and the trailing edge are set by hand from", "these same traced lines lifted onto the posed wing's plane", "(wyvern_trail.py). That is not a fit: depth is the pose's plane.", "Second pass: wing_tip 0% / 25%, wing_trail 0% / 0%."]
    row([label(a, "concept: traced flow lines (red: the character line)"), label(b, "this build at the hero camera: the traced lines and the built edges (cyan)"), text_panel(note, 640, H + 32)]).save(DST / "wyvern_flowlines.png")
    print("FLOW", json.dumps(scores, default=float))

# --- the character ----------------------------------------------------------------------------------------------------------
top = row([label(fit(crop((540, 20, 830, 360)), 560), "concept, hero: the left wing"), label(fit(load("full_wing_l.png"), 560), "this build, the same crop of the hero camera"),
           label(fit(crop((0, 60, 360, 420)), 560), "concept, hero: the right wing"), label(fit(load("full_wing_r.png"), 560), "this build")])
bench = row([label(fit(load(f"wings_spread_{t}.png"), 420), f"the wings alone, spread: {n}") for t, n in (("front", "front"), ("q", "three-quarter"), ("rear", "rear: the aft faces plated, the structure in its bay"), ("top", "from above"))]
            + [label(fit(crop((520, 620, 680, 790)), 420), "concept, rear view: the wing's back"), label(fit(load("close_wing_back.png"), 420), "this build, the wing's back")])
stack([top, bench]).save(DST / "wyvern_character.png")

# --- components -------------------------------------------------------------------------------------------------------------
NAMES = {"cockpit": "COCKPIT & SENSOR CANOPY", "projector": "PARTICLE PROJECTOR (prompt: deep socket)", "forearm_laser": "FOREARM LASER EMITTER", "wing_bearing": "WING ROTARY BEARING",
         "wing_battery": "WING ROOT MISSILE BATTERY (prompt: beneath the root)", "wing_nozzle": "WING PROPULSION NOZZLE (prompt: integrated)", "leg_propulsion": "LEG PROPULSION UNIT (prompt: in the calf)",
         "ankle": "ANKLE MECHANISM", "foot": "FOOT DESIGN", "wing_structure": "WING INTERNAL STRUCTURE"}
cells = [label(row([fit(crop(SPEC["insets"][key]), 300), fit(load(f"close_{key}.png"), 300)], 4), name, 16) for key, name in NAMES.items()]
w = max(c.width for c in cells)
cells = [c if c.width == w else row([c, Image.new("RGB", (w - c.width - 8, c.height), BG)]) if w - c.width > 8 else c for c in cells]
stack([row(cells[i:i + 3]) for i in range(0, len(cells), 3)]).save(DST / "wyvern_components.png")

# --- deployment -------------------------------------------------------------------------------------------------------------
diagram = label(fit(crop(SPEC["insets"]["deployment"]), 420), "concept: DEPLOYMENT SEQUENCE")
joints = json.loads((SRC / "wyvern_joints_full.json").read_text(encoding="utf-8"))
pj = joints["WingR"]["poses"]
poses = (("full_stowed", "stowed: hung down behind the back, outer panels folded up"), ("full_mid", "mid-deploy: turned up on the bearing, still folded"), ("full", "spread"))
fronts = row([label(fit(load(f"{p}_front.png"), 420), n, 16) for p, n in poses])
quarter = row([label(fit(load(f"{p}_turn_215.png"), 470), "from behind, three-quarter", 16) for p, _ in poses] + [label(fit(load(f"{p}_turn_090.png"), 470), f"side, {p.split('_')[-1] if '_' in p else 'spread'}", 16) for p, _ in poses[:2]])
lines = ["kit joints of one wing (brokkr_kitbash.joints), degrees:"]
for key, j in pj.items():
    lines.append(f"  {j['mechanism']:13s} stowed {j['stowed']:7.1f}   out {j['out']:7.1f}   up {j['up']:7.1f}   mid {j['mid']:7.1f}   spread {j['spread']:7.1f}   limits {j['limits'][0]:.0f} .. {j['limits'][1]:.0f}")
lines += ["", "sequence (wings.SEQUENCE): spread hinge swings the folded wing aft, clear of the hip; the bearing", "turns it up; the spread hinge brings it forward; the fold opens."]
clear = SRC / "wyvern_clearance.json"
if clear.exists():
    rows_ = json.loads(clear.read_text(encoding="utf-8"))["rows"]
    touch = [r for r in rows_ if r["pairs"]]
    lines += ["", f"clearance, by sweeping the sequence in {len(rows_)} steps (triangle overlap of each wing's moving parts", f"against the body, the other wing and its own inner panel): {len(touch)} steps touch.",
              f"stowed, the build reaches {-rows_[0]['aft']:.2f} m aft of the hips (first pass: 7.9 m, second: 3.3 m); furthest in transit {-min(r['aft'] for r in rows_):.2f} m."]
    lines += [f"  t {r['t']}: " + ", ".join(f"{k} {v}" for k, v in list(r["pairs"].items())[:3]) for r in touch[:6]]
stack([row([diagram, text_panel(lines, 1300, 452, 17)]), fronts, quarter]).save(DST / "wyvern_deployment.png")

# --- against the first and second passes ---------------------------------------------------------------------------------------
P1, P2 = Path(os.environ.get("MECH_PASS1", "")), Path(os.environ.get("MECH_PASS2", ""))


def other(path):
    if not path.exists():
        return text_panel([f"missing {path.name}"], 400, 300)
    img = Image.open(path)
    if img.mode == "RGBA":
        bg = Image.new("RGBA", img.size, SKY + (255,))
        bg.alpha_composite(img)
        img = bg
    return img.convert("RGB")


if P1.name and P2.name:
    Hh = 640
    top = row([label(fit(crop(VIEWS["hero"]["box"]), Hh), "concept, hero view"), label(fit(other(P1 / "full_hero_hero.png"), Hh), "first pass (75aa5b5), its framed hero camera"),
               label(fit(other(P2 / "full_hero.png"), Hh), "second pass (2c08410), the solved hero camera"), label(fit(load("full_hero.png"), Hh), "third pass, the same camera")])
    mid = row([label(fit(crop((340, 20, 540, 300)), 700), "concept: torso and head"), label(fit(other(P2 / "full_chest.png"), 700), "second pass"), label(fit(load("full_chest.png"), 700), "third pass: hard plates, stepped panels"),
               label(fit(crop((280, 250, 620, 600)), 700), "concept: legs"), label(fit(other(P2 / "full_legs.png"), 700), "second pass: slabs"), label(fit(load("full_legs.png"), 700), "third pass")])
    low = row([label(fit(crop(VIEWS["rear"]["box"]), 480), "concept, rear view"), label(fit(other(P1 / "full_rear.png"), 480), "first pass, rear"), label(fit(other(P2 / "full_rear.png"), 480), "second pass, rear"), label(fit(load("full_rear.png"), 480), "third pass, rear"),
               label(fit(other(P2 / "full_stowed_turn_090.png"), 480), "second pass, stowed, side"), label(fit(load("full_stowed_turn_090.png"), 480), "third pass, stowed, side")])
    stack([top, mid, low]).save(DST / "wyvern_vs_pass1.png")
print("sheets written to", DST)
