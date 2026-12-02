"""The surface library proved on SERAPH's pauldron and chest shells (seraph_parts.pauldron, seraph_parts.chest;
30.webp). Each is built twice: bare (the shells alone, uncut, in a flat paint) and detailed (the shells' own cuts,
then every family of surface.py laid on them by rays and by `along`, in surface.paint's drab), and rendered from the
bench's view of that component. A ray or path that misses is printed as MISS and skipped; the shells are counted for
folds and open edges after the cuts (mechlib.shells_sound) and the count printed, not enforced.
MECH_PARTS: pauldron,chest (default both). MECH_QUICK=1: Workbench.
Writes MECH_OUT/surface/seraph/<part>_<bare|detailed>.png."""
import os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import surface as S
import seraph_parts as P
from mathutils import Matrix
import bpy


def each(*jobs):
    for job in jobs:
        try:
            job()
        except (RuntimeError, IndexError, ValueError) as error:
            print("MISS", error, flush=True)


def detail_pauldron(name):
    """The pauldron's cap and its emblem shield. Outboard is -x, forward +y."""
    cap = S.Skin(name + ".cap")
    side, down = (1, 0, 0), (0, 0, -1)
    outer = lambda y, z, **kw: cap.at((-3, y, z), side, **kw)             # noqa: E731  the steep outer face
    crown = lambda x, y, **kw: cap.at((x, y, 3), down, up=(0, 1, 0), **kw)   # noqa: E731
    shoulder, lower = (-1.2, -0.1, 1.15), (-1.68, -0.3, -0.4)
    each(
        lambda: [S.bolt_row(cap, S.along(cap, "crease", near=shoulder, spacing=0.17, offset=d, margin=0.1), r=0.02) for d in (-0.17, 0.17)],
        lambda: S.vent_slots(cap, S.along(cap, ("line", (-3, -0.95, 0.72), (-3, -0.2, 0.72), side), count=3), width=0.22, height=0.05, depth=0.08),
        lambda: S.access_port(cap, outer(-0.3, 0.12), r=0.085),
        lambda: S.inset(cap, outer(-0.98, 0.1), size=(0.22, 0.3)),
        lambda: S.hatch(cap, crown(-0.72, -0.78), size=(0.5, 0.44), coaming=0.035, latches=2),
        lambda: S.grab_handle(cap, crown(0.2, 0.3), length=0.5, lift=0.07, r=0.016),
        lambda: [S.lifting_eye(cap, crown(-0.8, y, roll=90), size=0.1) for y in (0.62,)],
        lambda: S.sensor_window(cap, cap.at((-3, 0.86, 0.1), side), size=(0.26, 0.07)),
        lambda: S.armour_clip(cap, S.along(cap, "rim", near=lower, count=2, part=(0.36, 0.62)), width=0.14, reach=0.1),
        lambda: [S.rivet_row(cap, S.along(cap, rim, spacing=0.09, offset=0.06, margin=0.08), r=0.014) for rim in cap.rim()[1:4]],
        lambda: S.panel_line(cap, cap.path("rim", near=(0.5, -0.2, 1.1)).offset(0.16).part(0.08, 0.92), gap=0.02),
        lambda: S.edge_dings(cap, "rim", near=lower, count=9, seed=5, size=(0.03, 0.09)),
        lambda: S.edge_dings(cap, "crease", near=shoulder, count=7, seed=2, size=(0.03, 0.08)),
        lambda: S.scratches(cap, outer(-0.2, 0.45), area=(1.2, 0.4), count=7, length=(0.08, 0.22), lean=75, spread=14, seed=3, depth=0.003),
        lambda: S.numeral(cap, outer(0.62, 0.2), "3", 0.26),
    )
    cap.commit()
    shield = S.Skin(name + ".shield")
    front = lambda x, z, **kw: shield.at((x, 3, z), (0, -1, 0), **kw)       # noqa: E731
    each(
        lambda: S.emblem(shield, front(-0.86, 0.62), "roundel", 0.36),
        lambda: [S.bolt_row(shield, S.along(shield, rim, count=2, offset=0.09, margin=0.12), r=0.022) for rim in shield.rim()[:2]],
        lambda: S.edge_trim(shield, "rim", near=(-0.5, 1.4, 0.0), width=0.06, proud=0.016),
        lambda: S.edge_dings(shield, shield.rim()[0], count=5, seed=7, size=(0.03, 0.07)),
        lambda: S.scratches(shield, front(-0.9, 0.2), area=(0.6, 0.3), count=6, length=(0.08, 0.2), seed=8, depth=0.004),
    )
    shield.commit()


def detail_chest(name):
    """The breast shell and the left pectoral block. Forward is +y; the pectoral block covers the breast's -x side."""
    breast = S.Skin(name + ".breast")
    front = lambda x, z, **kw: breast.at((x, 3, z), (0, -1, 0), **kw)        # noqa: E731
    upper = lambda x, **kw: breast.at((x, 2.9, 2.55), (0, -1, -1), **kw)     # noqa: E731  the facets that lean back to the collar
    each(
        lambda: S.numeral(breast, front(0.0, 0.0), "03", 0.2),
        lambda: S.emblem(breast, front(0.0, -0.36), "wings", 0.2),
        lambda: [S.bolt_row(breast, S.along(breast, c, spacing=0.2, offset=0.07, margin=0.1), r=0.018) for c in breast.creases()[:3]],
        lambda: S.louvre_bank(breast, front(0.84, -0.08), size=(0.34, 0.3), slats=5),
        lambda: S.access_port(breast, front(1.4, -0.14), r=0.075),
        lambda: S.hatch(breast, upper(0.95), size=(0.4, 0.32), latches=2),
        lambda: S.grab_handle(breast, upper(-0.9, roll=90), length=0.4, lift=0.06, r=0.014),
        lambda: S.vent_slots(breast, S.along(breast, ("line", (0.15, 2.8, 2.45), (0.5, 2.8, 2.45), (0, -1, -1)), count=3), width=0.2, height=0.045, depth=0.07),
        lambda: [S.rivet_row(breast, S.along(breast, rim, spacing=0.09, offset=0.05, margin=0.08), r=0.013) for rim in breast.rim()[:2]],
        lambda: S.edge_dings(breast, breast.rim()[0], count=8, seed=11, size=(0.03, 0.08)),
        lambda: [S.edge_dings(breast, c, count=4, seed=20 + k, size=(0.03, 0.08)) for k, c in enumerate(breast.creases()[:3])],
        lambda: S.scratches(breast, front(0.75, 0.0), area=(0.5, 0.4), count=8, length=(0.08, 0.25), seed=12, depth=0.004),
        lambda: S.panel_line(breast, ("line", (0.56, 3, -0.38), (1.55, 3, -0.38), (0, -1, 0)), gap=0.02),
    )
    breast.commit()
    block = S.Skin(name + ".pectoral")
    face = lambda x, z, **kw: block.at((x, 3, z), (0, -1, 0), **kw)        # noqa: E731
    each(
        lambda: S.emblem(block, face(-1.0, 0.24), "shield", 0.26),
        lambda: [S.bolt_row(block, S.along(block, c, spacing=0.22, offset=0.06, margin=0.08), r=0.018) for c in block.creases()[:2]],
        lambda: S.lifting_eye(block, block.at((-1.1, 1.3, 3), (0, 0, -1), up=(0, 1, 0)), size=0.09),
        lambda: S.edge_dings(block, block.creases()[0], count=5, seed=31, size=(0.03, 0.07)),
    )
    block.commit()


BUILD = {"pauldron": (P.pauldron, detail_pauldron), "chest": (P.chest, detail_chest)}


def main():
    M.setup()
    S.materials()
    M.material("drab_flat", (0.072, 0.061, 0.046), 0.0, 0.6)
    quick = os.environ.get("MECH_QUICK") == "1"
    out = Path(os.environ["MECH_OUT"]) / "surface" / "seraph"
    assert out.is_absolute()
    out.mkdir(parents=True, exist_ok=True)
    for name in [n for n in os.environ.get("MECH_PARTS", "").split(",") if n] or list(BUILD):
        make, detail = BUILD[name]
        for state in ("bare", "detailed"):
            t0 = time.time()
            for obj in list(bpy.data.objects):
                bpy.data.objects.remove(obj, do_unlink=True)
            M.FOLDED.clear()
            host = bpy.data.objects.new("Bench", None)
            bpy.context.scene.collection.objects.link(host)
            host.matrix_world = Matrix.Translation((0, 0, 5.0))
            build = M.Build(name, host)
            make(build, cuts=state == "detailed")
            build.done()
            M.reskin({"khaki": "drab" if state == "detailed" else "drab_flat"})
            if state == "detailed":
                detail(name)
                try:
                    M.shells_sound()
                except SystemExit as error:
                    print("UNSOUND", error, flush=True)
            M.update()
            rig, cam, centre, radius = M.stage_field(int(os.environ.get("MECH_SAMPLES", "64")))
            if quick:
                bpy.context.scene.render.engine = "BLENDER_WORKBENCH"
            az, el, margin, _ = P.VIEWS[name]
            M.shot(rig, cam, radius, az, el, out / f"{name}_{state}.png", (500, 500) if quick else (int(os.environ.get("MECH_SIZE", "1100")),) * 2, margin=margin, lens=85.0)
            print("PROOF", name, state, "s", round(time.time() - t0, 1), flush=True)
    print("PROOF DONE", flush=True)


if __name__ == "__main__":
    main()
