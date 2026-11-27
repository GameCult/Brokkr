"""Probe: can a timer callback capture the 3D viewport the human sees, and read Edit Mode selection?

blender --factory-startup --python probe_look.py -- <out.json> <png_dir>
"""
import json
import os
import statistics
import sys
import time
import traceback

import bmesh
import bpy

args = sys.argv[sys.argv.index("--") + 1:]
OUT, PNG_DIR = args[0], args[1]
log = {"blender": bpy.app.version_string}


def ctx():
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
    region = next(r for r in area.regions if r.type == "WINDOW")
    return win, area, region


def run():
    win, area, region = ctx()
    log["view3d_px"] = [region.width, region.height]
    times = []
    for n in range(7):
        path = os.path.join(PNG_DIR, f"look-{n}.png")
        t = time.perf_counter()
        with bpy.context.temp_override(window=win, area=area, region=region):
            r = bpy.ops.screen.screenshot_area(filepath=path)
        times.append((time.perf_counter() - t) * 1000)
        log.setdefault("results", []).append(list(r))
    log["screenshot_ms"] = [round(x, 1) for x in times]
    log["screenshot_ms_median"] = round(statistics.median(times[1:]), 1)
    log["png_bytes"] = os.path.getsize(os.path.join(PNG_DIR, "look-6.png"))
    # Edit Mode selection read, live, without leaving Edit Mode.
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="DESELECT")
    bm = bmesh.from_edit_mesh(bpy.data.objects["Cube"].data)
    bm.verts.ensure_lookup_table()
    bm.verts[0].select = True
    bm.verts[3].select = True
    bm.select_flush_mode()
    t = time.perf_counter()
    sel = [v.index for v in bmesh.from_edit_mesh(bpy.data.objects["Cube"].data).verts if v.select]
    log["edit_selection_read_ms"] = round((time.perf_counter() - t) * 1000, 3)
    log["edit_selected_verts"] = sel
    log["mode_after_read"] = bpy.context.mode


def tick():
    try:
        run()
    except Exception:
        log["error"] = traceback.format_exc()
    with open(OUT, "w") as f:
        json.dump(log, f, indent=1)
    bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(tick, first_interval=3.0)
