"""Comparison sheets for CHIMERA against concept sheet 34. Plain Python (Pillow, numpy); no Blender.
usage: python chimera_sheets.py [volume] [plates] [full]      (MECH_OUT, MECH_CONCEPTS as compare.py)
Reads MECH_OUT/chimera/ (chimera.py's renders per stage); writes under MECH_OUT/compare/:
  chimera_camera.png        the five solved cameras: the marked joints (yellow) against the build's (cyan)
  chimera_volume_first.png  (volume) the solid masses before any plate: each view of the concept with our silhouette
                            laid over (blue) | our masses at the same camera
  chimera_pauldron.png      the character piece: the concept's left pauldron in the four views that draw it and its
                            inset | ours in the same pixels | ours alone; one row a stage given
  chimera_vs_concept.png    (full) concept | ours | laid over, for the hero and the rear; the front and both sides under
  chimera_joints.png        (full) the kit skeleton's joints (brokkr_kitbash.joints) on the right side and hero views:
                            every revolute axis, the cannon's one axis and its sweep between its limits, the rows
  chimera_components.png    (full) the sheet's insets against ours
  chimera_flowlines.png     (full) the concept's flow lines (concepts.json "flow") over the hero, and over ours with
                            the built edges
Scores go to MECH_OUT/chimera/chimera_scores.json."""
import json, os, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import camsolve
import chimera_form as CF
import sheetkit as K

HERE = Path(__file__).resolve().parent
out_root = Path(os.environ["MECH_OUT"])
src, dst = out_root / "chimera", out_root / "compare"
dst.mkdir(parents=True, exist_ok=True)
spec = json.loads((HERE / "concepts.json").read_text(encoding="utf-8"))["chimera"]
sheet = Image.open(Path(os.environ["MECH_CONCEPTS"]) / spec["sheet"]).convert("RGB")
cams, marks = CF.cameras(), CF.marks()
VIEWS = ("hero", "front", "rear", "right", "left")
PCROP = {"hero": [355, 0, 575, 220], "front": [700, 15, 800, 115], "rear": [808, 15, 890, 115], "left": [845, 322, 950, 415]}
BONES = [("shoulder_l", "elbow_l"), ("elbow_l", "wrist_l"), ("shoulder_r", "muzzle"), ("shoulder_l", "shoulder_r"), ("waist", "hip_l"), ("waist", "hip_r"), ("hip_l", "knee_l"), ("knee_l", "ankle_l"),
         ("hip_r", "knee_r"), ("knee_r", "ankle_r"), ("waist", "head")]
SCORES = {}


def view(box, h):
    return K.fit(sheet.crop(tuple(box)), h)


def ours(stem, h):
    return K.fit(K.on_sky(src / stem), h)


def camera_sheet():
    sk = json.loads((src / "chimera_skeleton.json").read_text(encoding="utf-8"))["views"]
    ims = []
    for tag in VIEWS:
        cam, box, pr = cams[tag], cams[tag]["box"], sk[tag]["projected"]
        lines = [([pr[a], pr[b]], K.CYAN) for a, b in BONES if a in pr and b in pr]
        img = K.in_box(view(box, 900), box, lines=lines, marks=[(p, K.YELLOW, k) for k, p in marks[tag]["joints"].items()], crosses=[(p, K.CYAN, k) for k, p in pr.items()], width=2, names=True)
        ims.append(K.label(img, f"{tag}: solve rms {cam['rms']:.1f} px, lens {cam['lens']:.0f} mm; build {sk[tag]['rms']:.1f} px"))
        SCORES[f"camera_{tag}"] = {"solve_rms_px": round(cam["rms"], 1), "left_out_px": round(cam["left_out"], 1), "lens_mm": round(cam["lens"]), "lens_range": [round(v) for v in cam["lens_range"]], "build_rms_px": round(sk[tag]["rms"], 1)}
    hero = cams["hero"]
    text = K.text_panel(["CHIMERA: cameras solved from the five views of sheet 34. Yellow: the marked joints. Cyan: the build's joints through the solved camera.",
                         f"The four elevations: joints triangulated from them, cameras square-on at a held 600 mm lens. Hero: {hero['lens']:.0f} mm ({hero['lens_range'][0]:.0f} to {hero['lens_range'][1]:.0f}),"
                         f" azimuth {hero['azimuth']:.0f}, {hero['distance']:.0f} m off, eye {hero['C'][2]:.1f} m; horizon marked {hero['horizon'][0]:.0f}, solved {hero['horizon'][1]:.0f}.",
                         "The cannon's elevation is its one axis's value, solved per view: " + ", ".join(f"{k} {v:.0f}" for k, v in CF.CANNON["elevation"].items() if k != "left") + " degrees."], 2400, 130)
    K.stack([K.row(ims), text]).save(dst / "chimera_camera.png")


def laid(tag, stage, h):
    """A concept view with our silhouette laid over it in blue, and the two masks' overlap."""
    box = cams[tag]["box"]
    size = (box[2] - box[0], box[3] - box[1])
    mask = K.alpha(src / f"{stage}_sil_{tag}.png", size)
    return K.fit(K.tinted(sheet.crop(tuple(box)), mask), h), mask


def volume_sheet(stage="volume"):
    rows = []
    for group in (("hero", "front", "rear"), ("right", "left")):
        ims = []
        for tag in group:
            ims += [K.label(laid(tag, stage, 760)[0], f"{tag}: concept, our silhouette in blue"), K.label(ours(f"{stage}_{tag}.png", 760), f"{tag}: ours, {stage}")]
        rows.append(K.row(ims))
    K.stack(rows).save(dst / f"chimera_{stage}_first.png" if stage == "volume" else dst / f"chimera_{stage}_overlay.png")


def pauldron_sheet(stages):
    rows = []
    for tag in ("hero", "front", "rear", "left"):
        ims = [K.label(view(PCROP[tag], 520), f"concept, {tag}")]
        for stage in stages:
            full = src / f"{stage}_pauldronfull_{tag}.png"
            if full.exists():
                ims.append(K.label(ours(full.name, 520), f"ours, {stage}, same pixels"))
            ims.append(K.label(ours(f"{stage}_pauldron_{tag}.png", 520), f"ours alone, {stage}"))
        rows.append(K.row(ims))
    crop = spec["components"]["crops"]["pauldron"]
    extra = [K.label(view(crop, 520), "concept inset: LEFT SHOULDER ARMOR (COOLING / AMMO)")]
    for stage in stages:
        if (src / f"{stage}_close_pauldron.png").exists():
            extra.append(K.label(ours(f"{stage}_close_pauldron.png", 520), f"ours, {stage}"))
    rows.append(K.row(extra))
    K.stack(rows).save(dst / "chimera_pauldron.png")


def vs_sheet(stage="full"):
    rows = []
    for tag in ("hero", "rear"):
        over, mask = laid(tag, stage, 1000)
        rows.append(K.row([K.label(view(cams[tag]["box"], 1000), f"concept, {tag}"), K.label(ours(f"{stage}_{tag}.png", 1000), "ours, the solved camera"), K.label(over, "our silhouette over the concept")]))
    ims = []
    for tag in ("front", "right", "left"):
        ims += [K.label(view(cams[tag]["box"], 700), f"concept, {tag}"), K.label(ours(f"{stage}_{tag}.png", 700), "ours")]
    rows.append(K.row(ims))
    K.stack(rows).save(dst / "chimera_vs_concept.png")


def joints_sheet(stage="full"):
    rep = json.loads((src / "chimera_joints.json").read_text(encoding="utf-8"))
    root = np.array(rep["root_world"])
    rows = rep["standing"]["joints"]
    ims = []
    for tag in ("right", "hero", "front"):
        cam, box = cams[tag], cams[tag]["box"]
        img = ours(f"{stage}_{tag}.png", 1000)
        k = img.width / (box[2] - box[0])
        d = ImageDraw.Draw(img)
        px = lambda p: tuple((camsolve.project(cam, [p])[0] - np.array(box[:2])) * k)  # noqa: E731
        for r in rows:
            o = root[:3, :3] @ np.array(r["origin"]) + root[:3, 3]
            a = root[:3, :3] @ np.array(r["axis"])
            col = (255, 60, 40) if r["id"] == "Cannon" else K.CYAN
            p, q0, q1 = px(o), px(o - 0.9 * a), px(o + 0.9 * a)
            d.line([q0, q1], fill=col, width=5 if r["id"] == "Cannon" else 3)
            d.ellipse([p[0] - 7, p[1] - 7, p[0] + 7, p[1] + 7], outline=col, width=3)
            d.text((p[0] + 10, p[1] - 8), r["mechanism"] or r["id"], fill=col, font=K.small)
        # the cannon's sweep: the muzzle's arc between its limits, the bore's line at low, this view's and high
        sw = rep["cannon"]["sweep"]
        pivot = root[:3, :3] @ np.array(rep["cannon"]["row"]["origin"]) + root[:3, 3]
        pivot[0] = CF.CANNON["x"]
        reach = np.linalg.norm(np.array(sw["right"]["muzzle"]) - pivot)
        lo_e, hi_e = CF.CANNON["limits"]
        arc = [px(pivot + reach * np.array([0, np.cos(np.radians(e)), np.sin(np.radians(e))])) for e in np.linspace(lo_e, hi_e, 40)]
        d.line(arc, fill=(255, 60, 40), width=2)
        for key, col in (("low", (255, 160, 60)), ("high", (255, 160, 60)), (tag, (255, 60, 40))):
            d.line([px(pivot), px(np.array(sw[key]["muzzle"]))], fill=col, width=2)
            m = px(np.array(sw[key]["muzzle"]))
            d.text((m[0] + 6, m[1] - 6), f"{sw[key]['elevation']:+.0f}", fill=col, font=K.small)
        ims.append(K.label(img, f"ours, {tag}: every joint's axis; the cannon's one axis and sweep in red"))
    c = rep["cannon"]["row"]
    lines = [f"CHIMERA joints: brokkr_kitbash.joints from {rep['standing']['root']}: {rep['count']} revolute rows, {rep['standing']['rigid']} rigid connections folded in.",
             f"RIGHT ARM: {rep['cannon']['arm_r_dof']} degree of freedom. id {c['id']} on {c['socket']}, {c['kind']}, axis {c['axis']}, mechanism {c['mechanism']},",
             f"   value {c['value']:.1f}, limits {c['limits'][0]:.1f}..{c['limits'][1]:.1f} (travel {c['min']:+.1f}..{c['max']:+.1f} about the standing pose); joints below it: {rep['cannon']['joints_below'] or 'none'}.",
             "   The sheet's views are that axis at " + ", ".join(f"{k} {v['elevation']:+.0f}" for k, v in rep["cannon"]["sweep"].items() if k in VIEWS[:4]) + " degrees.", "",
             f"{'id':16s} {'parent':14s} {'part':8s} {'socket':22s} {'mechanism':18s} {'value':>8s} {'min':>7s} {'max':>7s}  axis"]
    for r in rows:
        lines.append(f"{r['id']:16s} {str(r['parent']):14s} {r['part']:8s} {r['socket']:22s} {str(r['mechanism']):18s} {r['value']:8.1f} {(r['min'] if r['min'] is not None else float('nan')):7.1f} {(r['max'] if r['max'] is not None else float('nan')):7.1f}  {r['axis']}")
    SCORES["joints"] = {"rows": rep["count"], "arm_r_dof": rep["cannon"]["arm_r_dof"], "cannon": c}
    K.stack([K.row(ims), K.text_panel(lines, 2600, 40 + 27 * len(lines))]).save(dst / "chimera_joints.png")


def components_sheet(stage="full"):
    crops, labels = spec["components"]["crops"], spec["components"]["labels"]
    ims = []
    for name in ("cockpit", "cannon", "pauldron", "cooling", "leg_right", "leg_left"):
        pair = [K.label(view(crops[name], 560), labels[name])]
        if (src / f"{stage}_close_{name}.png").exists():
            pair.append(K.label(ours(f"{stage}_close_{name}.png", 560), "ours"))
        ims.append(K.row(pair))
    K.stack([K.row(ims[:3]), K.row(ims[3:])]).save(dst / "chimera_components.png")


def flow_sheet(stage="full"):
    flow = spec.get("flow")
    if not flow:
        return
    box = cams["hero"]["box"]
    lines = [(v["points"], K.RED) for v in flow["lines"].values()]
    segs = []
    if (src / f"{stage}_edges_hero.json").exists():
        segs = [tuple(e["seg"]) for e in json.loads((src / f"{stage}_edges_hero.json").read_text(encoding="utf-8"))]
    notes = []
    if segs:        # each traced line's mean distance to the nearest built edge, in the sheet's pixels
        ends = np.array(segs).reshape(-1, 2, 2)
        mid = np.vstack([ends[:, 0], ends[:, 1], ends.mean(1)])
        for name, v in flow["lines"].items():
            pts = np.array(v["points"], float)
            t = np.linspace(0, len(pts) - 1, 40)
            q = np.stack([np.interp(t, np.arange(len(pts)), pts[:, k]) for k in range(2)], 1)
            dist = np.sqrt(((q[:, None] - mid[None]) ** 2).sum(2)).min(1)
            SCORES.setdefault("flow", {})[name] = {"mean_px": round(float(dist.mean()), 1), "within_6px": round(float((dist <= 6).mean()), 2)}
            notes.append(f"{name} {dist.mean():.0f} px")
    a = K.label(K.in_box(view(box, 1100), box, lines=lines), "concept, hero: its flow lines (red, traced by hand)")
    b = K.label(K.in_box(ours(f"{stage}_hero.png", 1100), box, lines=lines, segs=segs), "ours: the same lines over our built edges (cyan); mean distance to a built edge: " + ", ".join(notes))
    K.row([a, b]).save(dst / "chimera_flowlines.png")


if __name__ == "__main__":
    want = sys.argv[1:] or ["full"]
    camera_sheet()
    if "volume" in want:
        volume_sheet("volume")
    stages = [s for s in ("volume", "plates", "full") if s in want or (src / f"{s}_pauldron_hero.png").exists()]
    pauldron_sheet(stages)
    if "full" in want:
        vs_sheet()
        volume_sheet("full")
        joints_sheet()
        components_sheet()
        flow_sheet()
    (src / "chimera_scores.json").write_text(json.dumps(SCORES, indent=1), encoding="utf-8")
    print("sheets written to", dst)
