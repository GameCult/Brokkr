"""Builds every part of surface.py alone on a swatch shell, one render a parameter variant, for surface_sheet.py.
The swatch is a brokkr_kitbash.shell plate about 1.5 m by 1 m: two facets meeting at a hard crease, a softer crease
beside it, a brow that leans back over a third crease, and curved between; every part is shown crossing or
following one of those, not on a flat.
MECH_PARTS: comma-separated part names (default all). MECH_QUICK=1: Workbench, for checking geometry.
Writes MECH_OUT/surface/parts/<part>_<k>.png and MECH_OUT/surface/parts.json (part, doc, variant labels)."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import surface as S
from mathutils import Matrix
import bpy

FRONT = (0, -1, 0)


def swatch(name, host, mat="drab", thickness=0.03):
    """The catalog's test plate, facing +y: a shell on `host`."""
    xs, ys = (0.8, 0.5, 0.1, -0.35, -0.75), (-0.36, -0.12, 0.0, -0.07, -0.3)
    rings = [[[x, y + lean, z] for x, y in zip(xs, ys)] for z, lean in ((-0.5, -0.05), (-0.12, 0.0), (0.28, 0.0), (0.55, -0.2))]
    sheet = {"rings": rings, "creases": [{"column": 2, "from": 0, "to": 3, "weight": 1.0}, {"ring": 2, "from": 0, "to": 4, "weight": 0.8}, {"column": 1, "from": 0, "to": 3, "weight": 0.5}]}
    build = M.Build(name, host)
    M.shell_action(name, sheet, build, mat, thickness=thickness, levels=3, bevel=0.008)
    facing = json.loads(getattr(bpy.context.window_manager, M.KB.RESULT))["facing"]
    if facing[1] < 0:
        sheet["flip"] = True
        M.shell_action(name, sheet, build, mat, thickness=thickness, levels=3, bevel=0.008)
    return S.Skin(name)


def at(skin, x, z, roll=0.0):
    return skin.at((x, 3, z), FRONT, roll=roll)


def row(skin, x0, z0, x1, z1):
    return ("line", (x0, 3, z0), (x1, 3, z1), FRONT)


BOTTOM, TOP, FOLD = (0, 0, -0.5), (0, -0.2, 0.55), (0.1, 0, 0)


def every_rim(skin, fn):
    for side in skin.rim():
        fn(side)


PARTS = {
    "panel_line": (S.panel_line, [
        ("one line over the fold", lambda s: S.panel_line(s, row(s, -0.62, 0.05, 0.68, 0.05))),
        ("gap 0.035; a tee", lambda s: (S.panel_line(s, row(s, -0.62, -0.2, 0.68, -0.2), gap=0.035), S.panel_line(s, row(s, -0.2, -0.2, -0.2, 0.5), gap=0.035))),
        ("following the rim and the fold", lambda s: ([S.panel_line(s, side.offset(0.09).part(0.12, 0.88), gap=0.016) for side in s.rim()], S.panel_line(s, s.path("crease", FOLD).offset(-0.07).part(0.15, 0.6), gap=0.016))),
    ]),
    "inset": (S.inset, [
        ("default 0.3 x 0.2", lambda s: S.inset(s, at(s, -0.3, 0.0))),
        ("0.5 x 0.3 over the fold, no bolts", lambda s: S.inset(s, at(s, 0.12, 0.0), size=(0.5, 0.3), bolts=False)),
        ("three along a line", lambda s: [S.inset(s, f, size=(0.2, 0.14)) for f in S.along(s, row(s, -0.5, -0.25, 0.6, -0.1), count=3, turn=90)]),
    ]),
    "hatch": (S.hatch, [
        ("default: 2 hinges, 1 latch", lambda s: S.hatch(s, at(s, -0.3, -0.05))),
        ("coaming 0.03, 2 latches", lambda s: S.hatch(s, at(s, -0.3, -0.05), coaming=0.03, latches=2)),
        ("0.55 x 0.36 over the fold, 3 hinges", lambda s: S.hatch(s, at(s, 0.14, -0.05), size=(0.55, 0.36), hinges=3, latches=2)),
    ]),
    "vent_slots": (S.vent_slots, [
        ("five gills up a line", lambda s: S.vent_slots(s, S.along(s, row(s, -0.35, -0.3, -0.35, 0.15), count=5))),
        ("across the fold's side, spacing 0.07", lambda s: S.vent_slots(s, S.along(s, "crease", near=FOLD, spacing=0.07, offset=-0.09, margin=0.06), width=0.1, height=0.024)),
        ("lying along the lower rim", lambda s: S.vent_slots(s, S.along(s, "rim", near=BOTTOM, spacing=0.24, offset=0.1, margin=0.16, turn=90), width=0.17, height=0.035)),
    ]),
    "louvre_bank": (S.louvre_bank, [
        ("default: 5 slats", lambda s: S.louvre_bank(s, at(s, -0.3, -0.05))),
        ("0.5 x 0.2, 3 slats, tilt 25", lambda s: S.louvre_bank(s, at(s, -0.25, -0.05), size=(0.5, 0.2), slats=3, tilt=25)),
        ("over the fold, 8 dark slats", lambda s: S.louvre_bank(s, at(s, 0.12, -0.08), size=(0.4, 0.44), slats=8, mat="gunmetal")),
    ]),
    "grille": (S.grille, [
        ("default: 9 upright bars", lambda s: S.grille(s, at(s, -0.3, -0.05))),
        ("6 level bars", lambda s: S.grille(s, at(s, -0.3, -0.05), bars=(0, 6))),
        ("mesh 7 x 5 over the fold, no surround", lambda s: S.grille(s, at(s, 0.12, -0.05), size=(0.4, 0.3), bars=(7, 5), surround=0.0)),
    ]),
    "radiator_bank": (S.radiator_bank, [
        ("seraph: 5 finned tubes", lambda s: S.radiator_bank(s, at(s, -0.3, -0.08), size=(0.32, 0.72))),
        ("breaker: 16 blades", lambda s: S.radiator_bank(s, at(s, -0.28, -0.08), size=(0.56, 0.66), style="breaker")),
        ("seraph pair, 3 tubes, one a facet", lambda s: [S.radiator_bank(s, at(s, x, -0.08), size=(0.2, 0.7), count=3, surround=0.04) for x in (-0.35, 0.42)]),
    ]),
    "access_port": (S.access_port, [
        ("default r 0.07, 6 bolts", lambda s: S.access_port(s, at(s, -0.3, 0.0))),
        ("r 0.12, 8 bolts, on the fold", lambda s: S.access_port(s, at(s, 0.1, 0.0), r=0.12, bolts=8)),
        ("plugs r 0.035 along a line", lambda s: [S.access_port(s, f, r=0.035, bolts=0) for f in S.along(s, row(s, -0.55, -0.3, 0.6, -0.3), count=6)]),
    ]),
    "sensor_window": (S.sensor_window, [
        ("slot, one eye", lambda s: S.sensor_window(s, at(s, -0.3, 0.0))),
        ("0.55 slot over the fold, two eyes", lambda s: S.sensor_window(s, at(s, 0.1, 0.0), size=(0.55, 0.09), eyes=2)),
        ("box 0.16 x 0.12, lamp", lambda s: S.sensor_window(s, at(s, -0.3, 0.0), size=(0.16, 0.12), shape="box", glow="lamp")),
    ]),
    "bolt_row": (S.bolt_row, [
        ("following the fold, spacing 0.1", lambda s: [S.bolt_row(s, S.along(s, "crease", near=FOLD, spacing=0.1, offset=d, margin=0.05)) for d in (-0.045, 0.045)]),
        ("inside every rim side, spacing 0.14", lambda s: every_rim(s, lambda side: S.bolt_row(s, S.along(s, side, spacing=0.14, offset=0.05, margin=0.06)))),
        ("six heavy heads on a line, no washer", lambda s: S.bolt_row(s, S.along(s, row(s, -0.6, 0.0, 0.65, 0.0), count=6), r=0.024, washer=False)),
    ]),
    "rivet_row": (S.rivet_row, [
        ("every rim side, spacing 0.05", lambda s: every_rim(s, lambda side: S.rivet_row(s, S.along(s, side, spacing=0.05, offset=0.035, margin=0.04)))),
        ("both sides of every crease", lambda s: [S.rivet_row(s, S.along(s, c, spacing=0.045, offset=d, margin=0.04)) for c in s.creases() for d in (-0.03, 0.03)]),
        ("a double seam on a line, r 0.012", lambda s: [S.rivet_row(s, S.along(s, row(s, -0.6, z, 0.65, z), spacing=0.06), r=0.012) for z in (-0.05, 0.0)]),
    ]),
    "lifting_eye": (S.lifting_eye, [
        ("default 0.07", lambda s: S.lifting_eye(s, at(s, -0.3, 0.1))),
        ("a pair inside the top rim", lambda s: [S.lifting_eye(s, f) for f in S.along(s, "rim", near=TOP, count=2, offset=0.09, margin=0.25)]),
        ("0.12, turned", lambda s: S.lifting_eye(s, at(s, -0.3, 0.1, roll=90), size=0.12)),
    ]),
    "grab_handle": (S.grab_handle, [
        ("default 0.3", lambda s: S.grab_handle(s, at(s, -0.3, 0.0))),
        ("0.5 across the fold", lambda s: S.grab_handle(s, at(s, 0.1, 0.0, roll=90), length=0.5, lift=0.07)),
        ("rungs: three 0.2 up a line", lambda s: [S.grab_handle(s, f, length=0.2, lift=0.045) for f in S.along(s, row(s, -0.35, -0.3, -0.35, 0.15), count=3, turn=90)]),
    ]),
    "armour_clip": (S.armour_clip, [
        ("three on the lower rim", lambda s: S.armour_clip(s, S.along(s, "rim", near=BOTTOM, count=3, margin=0.2))),
        ("every rim side, spacing 0.4", lambda s: every_rim(s, lambda side: S.armour_clip(s, S.along(s, side, spacing=0.4, margin=0.12)))),
        ("wide 0.18, reach 0.1", lambda s: S.armour_clip(s, S.along(s, "rim", near=BOTTOM, count=2, margin=0.3), width=0.18, reach=0.1)),
    ]),
    "edge_trim": (S.edge_trim, [
        ("every rim side", lambda s: every_rim(s, lambda side: S.edge_trim(s, side))),
        ("astride the fold, bolted", lambda s: S.bolt_row(s, S.edge_trim(s, "crease", near=FOLD, inset=0.0, width=0.08).frames(spacing=0.12, margin=0.06), r=0.009, washer=False)),
        ("lower rim, 0.08 wide, riveted", lambda s: S.rivet_row(s, [f @ S.T((0, 0, 0.02)) for f in S.edge_trim(s, "rim", near=BOTTOM, width=0.08, proud=0.02).frames(spacing=0.07, margin=0.05)])),
    ]),
    "numeral": (S.numeral, [
        ("03, 0.22, worn", lambda s: S.numeral(s, at(s, -0.32, 0.0))),
        ("3, 0.45, over the fold", lambda s: S.numeral(s, at(s, 0.1, -0.05), "3", 0.45)),
        ("03, 0.12, fresh", lambda s: S.numeral(s, at(s, -0.32, 0.0), "03", 0.12, mat="marking_fresh")),
    ]),
    "emblem": (S.emblem, [
        ("wings", lambda s: S.emblem(s, at(s, -0.3, -0.02), "wings", 0.4)),
        ("roundel over the fold", lambda s: S.emblem(s, at(s, 0.1, -0.02), "roundel", 0.36)),
        ("shield", lambda s: S.emblem(s, at(s, -0.3, -0.02), "shield", 0.36)),
    ]),
    "edge_dings": (S.edge_dings, [
        ("ten on the fold", lambda s: S.edge_dings(s, "crease", near=FOLD, count=10)),
        ("eight bites from the lower rim", lambda s: S.edge_dings(s, "rim", near=BOTTOM, count=8)),
        ("every rim side and crease, seed 3", lambda s: ([S.edge_dings(s, side, count=6, seed=3 + k) for k, side in enumerate(s.rim())], [S.edge_dings(s, c, count=6, seed=9 + k, size=(0.02, 0.07)) for k, c in enumerate(s.creases())])),
    ]),
    "scratches": (S.scratches, [
        ("default: ten", lambda s: S.scratches(s, at(s, -0.3, 0.0))),
        ("sixteen long, lean 70, over the fold", lambda s: S.scratches(s, at(s, 0.1, 0.0), area=(0.9, 0.5), count=16, length=(0.2, 0.5), lean=70, spread=10)),
        ("dense: forty short", lambda s: S.scratches(s, at(s, 0.1, 0.0), area=(1.1, 0.7), count=40, length=(0.04, 0.12), spread=60, seed=4)),
    ]),
    "paint": (S.paint, [
        ("drab (SERAPH)", lambda s: None),
        ("drab_dark (BREAKER)", "drab_dark"),
        ("before: mechlib khaki", "khaki"),
    ]),
}


def main():
    M.setup()
    S.materials()
    quick = os.environ.get("MECH_QUICK") == "1"
    out = Path(os.environ["MECH_OUT"]) / "surface" / "parts"
    assert out.is_absolute()
    out.mkdir(parents=True, exist_ok=True)
    names = [n for n in os.environ.get("MECH_PARTS", "").split(",") if n] or list(PARTS)
    index = {}
    for name in names:
        fn, variants = PARTS[name]
        index[name] = {"doc": " ".join(fn.__doc__.split()), "variants": [label for label, _ in variants]}
        for k, (label, make) in enumerate(variants):
            t0 = time.time()
            for obj in list(bpy.data.objects):
                bpy.data.objects.remove(obj, do_unlink=True)
            host = bpy.data.objects.new("Bench", None)
            bpy.context.scene.collection.objects.link(host)
            host.matrix_world = Matrix.Translation((0, 0, 1.6))
            skin = swatch("swatch", host, make if isinstance(make, str) else "drab")
            if callable(make):
                make(skin)
            cuts = len(skin.cuts)
            skin.commit()
            rig, cam, centre, radius = M.stage_field(int(os.environ.get("MECH_SAMPLES", "48")))
            if quick:
                bpy.context.scene.render.engine = "BLENDER_WORKBENCH"
                bpy.context.scene.display.shading.light, bpy.context.scene.display.shading.show_cavity = "STUDIO", True
            M.shot(rig, cam, radius, 22, 10, out / f"{name}_{k}.png", (480, 400) if quick else (720, 600), margin=0.8, lens=85.0)
            print("PART", name, k, "cuts", cuts, "s", round(time.time() - t0, 1), flush=True)
    path = out.parent / "parts.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    old.update(index)
    path.write_text(json.dumps(old, indent=1), encoding="utf-8")
    print("BENCH DONE", flush=True)


if __name__ == "__main__":
    main()
