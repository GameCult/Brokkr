"""Probe: one free-cage plate under variants of wall thickness, chamfer and pinned corners: folded inner faces and bounds."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
from mathutils import Matrix
import bpy, numpy as np
M.setup()
import platecage as PC
crown = np.array([(-0.5, 0, 0.6), (-0.62, 0, 0.1), (-0.4, 0, -0.7), (0.4, 0, -0.7), (0.62, 0, 0.1), (0.5, 0, 0.6)])
k = 0
for thickness in (0.07, 0.03, 0.012):
    for flare, drop in ((0.08, 0.09), (0.03, 0.09), (0.12, 0.06)):
        for pin_skirt in (True, False):
            for offset in (-1.0, 0.0):
                doc, N, marks = PC.sheet(crown, flare, drop, 0.03, (), (), (0, -1, 0))
                if not pin_skirt:
                    doc["corners"] = [c for c in doc["corners"] if c[0] < N]
                name = f"P{k}"; k += 1
                bpy.ops.brokkr_kitbash.shell(object_name=name, sheet=json.dumps(doc), thickness=thickness, offset=offset, levels=2, bevel=0.01, count_folds=True)
                rep = json.loads(getattr(bpy.context.window_manager, M.KB.RESULT))
                lo, hi = M.bounds([bpy.data.objects[name]])
                print("PROBE", name, "t", thickness, "flare", flare, "drop", drop, "skirt pinned", pin_skirt, "offset", offset, "folded", rep["folded"], "bounds", [round(v, 2) for v in (*lo, *hi)], flush=True)
