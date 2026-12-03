"""Writes kits/mech.v0.json: mech-scale structure for the armor-shell experiment. Run: python gen_kit.py"""
import json, sys
from pathlib import Path

import os
SURFACE = Path(os.environ["BROKKR_SURFACE"]) if os.environ.get("BROKKR_SURFACE") else Path(__file__).resolve().parents[2]  # the add-on tree the kit is written into
sys.path.insert(0, str(SURFACE))


def P(name, lo, hi, default, doc="", integer=False):
    return {"name": name, "type": "integer" if integer else "number", "min": lo, "max": hi, "default": default, "doc": doc or name}


def xtube(r, length, x0, y, z, seg=24, smooth=True):
    return {"shape": "tube", "r0": r, "r1": r, "length": length, "segments": seg, "smooth": smooth, "rot": [0, 90, 0], "at": [x0, y, z]}


def ytube(r, length, x, y0, z, seg=24, smooth=True):
    return {"shape": "tube", "r0": r, "r1": r, "length": length, "segments": seg, "smooth": smooth, "rot": [-90, 0, 0], "at": [x, y0, z]}


def ztube(r, length, x, y, z, seg=24, smooth=True):
    return {"shape": "tube", "r0": r, "r1": r, "length": length, "segments": seg, "smooth": smooth, "at": [x, y, z]}


def box(size, at):
    return {"shape": "box", "size": size, "at": at}


def rep(count, step, of):
    return {"shape": "repeat", "count": count, "step": step, "of": of}


def around(count, of, axis="+z"):
    return {"shape": "repeat", "count": count, "around": axis, "of": of}


def S(name, kind, size, at, z, y):
    return {"name": name, "type": kind, "size": size, "at": at, "z": z, "y": y}


def clevis(w, d, top, p):
    """Two ears, their round ends, the pin and its heads, about a pin along x at z=top."""
    return [
        rep(2, [f"0.86*{w}", 0, 0], xtube(f"0.5*{d}", f"0.14*{w}", f"-0.5*{w}", 0, top, 32)),
        xtube(p, f"1.2*{w}", f"-0.6*{w}", 0, top),
        rep(2, [f"1.24*{w}", 0, 0], xtube(f"1.5*{p}", f"0.08*{w}", f"-0.66*{w}", 0, top, 6, False)),
    ]


parts = []

parts.append({
    "name": "link", "doc": "Limb girder along +z: a tongue on a pin axis (x) at z=0, a clevis at z=length, side plates, web, ribs and bolt rows. Pin sockets lie on the centre plane, so links of any width hinge centred.",
    "params": [P("length", 0.08, 5.0, 1.2), P("width", 0.04, 1.2, 0.3, "x extent"), P("depth", 0.03, 1.0, 0.3, "y extent"), P("pin_r", 0.008, 0.2, 0.05)],
    "bevel": "0.02*min(width,depth)",
    "shapes": [
        xtube("1.6*pin_r", "0.6*width", "-0.3*width", 0, 0, 32),
        box(["0.6*width", "min(depth,3.2*pin_r)", "0.3*length"], [0, 0, "0.15*length"]),
        box(["0.56*width", "0.72*depth", "max(0.85*length-2.2*pin_r,0.02)"], [0, 0, "0.15*length+0.5*max(0.85*length-2.2*pin_r,0.02)"]),
        rep(2, ["0.86*width", 0, 0], box(["0.14*width", "depth", "0.8*length"], ["-0.43*width", 0, "0.6*length"])),
        *clevis("width", "depth", "length", "pin_r"),
        rep(2, [0, "0.92*depth", 0], box(["0.72*width", "0.08*depth", "0.5*length"], [0, "-0.46*depth", "0.5*length"])),
        rep(4, [0, 0, "0.12*length"], box(["0.74*width", "0.9*depth", "0.02*length"], [0, 0, "0.32*length"])),
        rep(5, [0, 0, "0.13*length"], xtube("0.03*depth+0.004", "1.04*width", "-0.52*width", "0.32*depth", "0.28*length", 6, False)),
        rep(5, [0, 0, "0.13*length"], xtube("0.03*depth+0.004", "1.04*width", "-0.52*width", "-0.32*depth", "0.28*length", 6, False)),
    ],
    "sockets": [
        S("tongue", "pivot", "2*pin_r", [0, 0, 0], "+x", "+z"), S("clevis", "pivot", "2*pin_r", [0, 0, "length"], "-x", "+z"),
        S("front_a", "mount", "0.7*width", [0, "0.5*depth", "0.35*length"], "+y", "+z"), S("front_b", "mount", "0.7*width", [0, "0.5*depth", "0.65*length"], "+y", "+z"),
        S("back_a", "mount", "0.7*width", [0, "-0.5*depth", "0.35*length"], "-y", "+z"), S("back_b", "mount", "0.7*width", [0, "-0.5*depth", "0.65*length"], "-y", "+z"),
        S("side_l", "mount", "depth", ["-0.5*width", 0, "0.5*length"], "-x", "+z"), S("side_r", "mount", "depth", ["0.5*width", 0, "0.5*length"], "+x", "+z"),
        S("hub_l", "mount", "depth", ["-0.66*width", 0, "length"], "-x", "+z"), S("hub_r", "mount", "depth", ["0.66*width", 0, "length"], "+x", "+z"),
    ]})

parts.append({
    "name": "yoke", "doc": "A bolted flange at z=0 carrying a clevis at z=drop: what turns a slew ring's face into a hinge.",
    "params": [P("ring_r", 0.05, 1.5, 0.2), P("drop", 0.15, 2.0, 0.5), P("width", 0.08, 1.0, 0.3), P("depth", 0.08, 1.0, 0.3), P("pin_r", 0.015, 0.2, 0.05)],
    "bevel": "0.02*min(width,depth)",
    "shapes": [
        {"shape": "lathe", "segments": 48, "smooth": True, "profile": [["1.2*ring_r", 0], ["1.2*ring_r", "0.25*ring_r"], ["0.8*ring_r", "0.25*ring_r"], ["0.6*ring_r", "0.5*ring_r"]]},
        around(12, ztube("0.06*ring_r", "0.06*ring_r", "ring_r", 0, "0.25*ring_r", 6, False)),
        box(["width", "depth", "0.3*drop"], [0, 0, "0.15*drop+0.1*ring_r"]),
        rep(2, ["0.86*width", 0, 0], box(["0.14*width", "depth", "0.8*drop"], ["-0.43*width", 0, "0.6*drop"])),
        *clevis("width", "depth", "drop", "pin_r"),
    ],
    "sockets": [
        S("base", "flange", "2*ring_r", [0, 0, 0], "-z", "+y"), S("clevis", "pivot", "2*pin_r", [0, 0, "drop"], "-x", "+z"),
        S("front", "mount", "0.7*width", [0, "0.5*depth", "0.15*drop+0.1*ring_r"], "+y", "+z"), S("back", "mount", "0.7*width", [0, "-0.5*depth", "0.15*drop+0.1*ring_r"], "-y", "+z"),
        S("hub_l", "mount", "depth", ["-0.66*width", 0, "drop"], "-x", "+z"), S("hub_r", "mount", "depth", ["0.66*width", 0, "drop"], "+x", "+z"),
    ]})

parts.append({
    "name": "slew_ring", "doc": "Slewing bearing: a bolted base flange, a toothed race, a top race, and its drive motor beside it. The roll of what sits on `top` is the rotation.",
    "params": [P("r", 0.05, 1.5, 0.2, "bore radius of both faces"), P("height", 0.03, 0.6, 0.1), P("bolts", 6, 64, 16, integer=True), P("teeth", 12, 128, 48, integer=True)],
    "bevel": "0.03*height",
    "shapes": [
        {"shape": "lathe", "segments": 64, "smooth": True, "profile": [["1.3*r", 0], ["1.3*r", "0.4*height"], ["1.12*r", "0.4*height"], ["1.12*r", "0.6*height"], ["1.25*r", "0.6*height"], ["1.25*r", "height"], ["0.7*r", "height"]]},
        around("teeth", box(["0.1*r", "3.6*r/teeth", "0.2*height"], ["1.16*r", 0, "0.5*height"])),
        around("bolts", ztube("0.045*r", "0.06*height+0.004", "0.95*r", 0, "height", 6, False)),
        around("bolts", ztube("0.045*r", "0.06*height+0.004", "1.21*r", 0, "0.4*height", 6, False)),
        ztube("0.24*r", "1.9*height", "1.5*r", 0, 0),
        ztube("0.17*r", "0.5*height", "1.5*r", 0, "1.9*height"),
        box(["0.5*r", "0.56*r", "0.4*height"], ["1.38*r", 0, "0.2*height"]),
    ],
    "sockets": [S("base", "flange", "2*r", [0, 0, 0], "-z", "+y"), S("top", "flange", "2*r", [0, 0, "height"], "+z", "+y")]})

parts.append({
    "name": "ram", "doc": "Hydraulic cylinder: turned barrel with end caps and gland, a hard line between two port blocks, chromed rod, an eye at each end on a pin along x. `extension` moves the rod eye.",
    "params": [P("bore_r", 0.02, 0.3, 0.06, "barrel radius; the pins are bore_r across"), P("body_len", 0.1, 3.0, 0.5), P("extension", 0.0, 3.0, 0.2)],
    "bevel": "0.04*bore_r",
    "shapes": [
        xtube("0.95*bore_r", "bore_r", "-0.5*bore_r", 0, 0, 32),
        box(["bore_r", "1.3*bore_r", "0.9*bore_r"], [0, 0, "0.45*bore_r"]),
        {"shape": "lathe", "segments": 32, "smooth": True, "profile": [
            ["1.2*bore_r", "0.8*bore_r"], ["1.2*bore_r", "1.15*bore_r"], ["bore_r", "1.15*bore_r"], ["bore_r", "1.15*bore_r+body_len"],
            ["1.2*bore_r", "1.15*bore_r+body_len"], ["1.2*bore_r", "1.5*bore_r+body_len"], ["0.7*bore_r", "1.5*bore_r+body_len"], ["0.7*bore_r", "1.8*bore_r+body_len"]]},
        ztube("0.1*bore_r", "body_len", 0, "1.12*bore_r", "1.15*bore_r", 12),
        rep(2, [0, 0, "body_len+0.35*bore_r"], box(["0.5*bore_r", "0.5*bore_r", "0.3*bore_r"], [0, "1.15*bore_r", "0.975*bore_r"])),
        ztube("0.45*bore_r", "extension+bore_r", 0, 0, "1.8*bore_r+body_len", 32),
        box(["bore_r", "1.1*bore_r", "0.7*bore_r"], [0, 0, "2.9*bore_r+body_len+extension"]),
        xtube("0.95*bore_r", "bore_r", "-0.5*bore_r", 0, "3.4*bore_r+body_len+extension", 32),
    ],
    "sockets": [S("base", "pivot", "bore_r", [0, 0, 0], "+x", "+z"), S("rod_end", "pivot", "bore_r", [0, 0, "3.4*bore_r+body_len+extension"], "+x", "+z")]})

parts.append({
    "name": "lug", "doc": "Clevis bracket: a bolted foot and two ears carrying a pin along x at `height`. A ram's eye sits between the ears.",
    "params": [P("pin_r", 0.01, 0.15, 0.03), P("height", 0.04, 0.8, 0.12), P("width", 0.04, 0.8, 0.14)],
    "bevel": "0.08*pin_r",
    "shapes": [
        box(["width", "width", "0.5*pin_r"], [0, 0, "0.25*pin_r"]),
        rep(2, ["3.0*pin_r", 0, 0], box(["0.8*pin_r", "2.8*pin_r", "height"], ["-1.5*pin_r", 0, "0.5*height"])),
        rep(2, ["3.0*pin_r", 0, 0], xtube("1.6*pin_r", "0.8*pin_r", "-1.9*pin_r", 0, "height")),
        xtube("pin_r", "4.4*pin_r", "-2.2*pin_r", 0, "height"),
        rep(2, ["4.5*pin_r", 0, 0], xtube("1.4*pin_r", "0.25*pin_r", "-2.375*pin_r", 0, "height", 6, False)),
        rep(2, ["0.7*width", 0, 0], ztube("0.07*width", "0.25*pin_r", "-0.35*width", "0.35*width", "0.5*pin_r", 6, False)),
        rep(2, ["0.7*width", 0, 0], ztube("0.07*width", "0.25*pin_r", "-0.35*width", "-0.35*width", "0.5*pin_r", 6, False)),
    ],
    "sockets": [S("mount", "mount", "width", [0, 0, 0], "-z", "+y"), S("pivot", "pivot", "2*pin_r", [0, 0, "height"], "-x", "+z")]})

parts.append({
    "name": "foot", "doc": "A foot on an ankle pin (x) at z=0: column, sole with tread bars at z=drop, two toe caps forward (+y), a heel spur.",
    "params": [P("width", 0.1, 1.5, 0.5), P("length", 0.2, 2.5, 0.9), P("drop", 0.1, 1.0, 0.3), P("pin_r", 0.015, 0.2, 0.05)],
    "bevel": "0.02*width",
    "shapes": [
        xtube("1.6*pin_r", "0.6*width", "-0.3*width", 0, 0, 32),
        box(["0.6*width", "3.2*pin_r", "0.8*drop"], [0, 0, "0.4*drop"]),
        box(["width", "length", "0.25*drop"], [0, "0.15*length", "0.875*drop"]),
        rep(2, ["0.6*width", 0, 0], box(["0.34*width", "0.35*length", "0.34*drop"], ["-0.3*width", "0.6*length", "0.83*drop"])),
        box(["0.4*width", "0.25*length", "0.32*drop"], [0, "-0.4*length", "0.84*drop"]),
        rep(5, [0, "0.2*length", 0], box(["1.04*width", "0.06*length", "0.06*drop"], [0, "-0.25*length", "0.99*drop"])),
    ],
    "sockets": [S("tongue", "pivot", "2*pin_r", [0, 0, 0], "+x", "+z"),
                S("instep", "mount", "0.5*width", [0, "0.36*length", "0.75*drop"], "-z", "+y"), S("heel", "mount", "0.5*width", [0, "-0.22*length", "0.75*drop"], "-z", "+y")]})

parts.append({
    "name": "pelvis", "doc": "Hip beam along x: a downward flange under each end for a hip slew ring, a raised boss with an upward flange for the waist.",
    "params": [P("span", 0.3, 4.0, 1.2, "between hip axes"), P("ring_r", 0.05, 1.0, 0.2), P("top_r", 0.05, 1.5, 0.3), P("depth", 0.1, 2.0, 0.5), P("height", 0.1, 1.5, 0.35)],
    "bevel": "0.02*height",
    "shapes": [
        box(["span", "depth", "0.8*height"], [0, 0, "0.5*height"]),
        rep(2, ["span", 0, 0], {"shape": "lathe", "segments": 48, "smooth": True, "at": ["-0.5*span", 0, 0], "profile": [["1.35*ring_r", 0], ["1.35*ring_r", "0.2*height"], ["1.15*ring_r", "0.2*height"], ["1.15*ring_r", "0.9*height"], ["0.9*ring_r", "height"]]}),
        {"shape": "lathe", "segments": 48, "smooth": True, "profile": [["1.4*top_r", "0.5*height"], ["1.4*top_r", "0.92*height"], ["1.2*top_r", "0.92*height"], ["1.2*top_r", "height"]]},
        rep(5, ["0.16*span", 0, 0], box(["0.03*span", "1.04*depth", "0.86*height"], ["-0.32*span", 0, "0.5*height"])),
    ],
    "sockets": [S("hip_l", "flange", "2*ring_r", ["-0.5*span", 0, 0], "-z", "+y"), S("hip_r", "flange", "2*ring_r", ["0.5*span", 0, 0], "-z", "+y"),
                S("top", "flange", "2*top_r", [0, 0, "height"], "+z", "+y"),
                S("front", "mount", "height", [0, "0.5*depth", "0.5*height"], "+y", "+z"), S("back", "mount", "height", [0, "-0.5*depth", "0.5*height"], "-y", "+z")]})

parts.append({
    "name": "deck", "doc": "Four-legged hull plate: a downward hip flange under each corner, an upward flange in the middle for a turret ring, edge rails.",
    "params": [P("span_x", 0.3, 5.0, 1.6), P("span_y", 0.3, 5.0, 1.6), P("ring_r", 0.05, 1.0, 0.22), P("top_r", 0.05, 1.5, 0.5), P("thickness", 0.05, 1.0, 0.3)],
    "bevel": "0.03*thickness",
    "shapes": [
        box(["span_x", "span_y+2*ring_r", "0.7*thickness"], [0, 0, "0.5*thickness"]),
        box(["span_x+2*ring_r", "span_y", "0.7*thickness"], [0, 0, "0.5*thickness"]),
        rep(2, ["span_x", 0, 0], {"shape": "lathe", "segments": 48, "smooth": True, "at": ["-0.5*span_x", "-0.5*span_y", 0], "profile": [["1.35*ring_r", 0], ["1.35*ring_r", "0.2*thickness"], ["1.15*ring_r", "0.2*thickness"], ["1.15*ring_r", "0.9*thickness"], ["0.9*ring_r", "thickness"]]}),
        rep(2, ["span_x", 0, 0], {"shape": "lathe", "segments": 48, "smooth": True, "at": ["-0.5*span_x", "0.5*span_y", 0], "profile": [["1.35*ring_r", 0], ["1.35*ring_r", "0.2*thickness"], ["1.15*ring_r", "0.2*thickness"], ["1.15*ring_r", "0.9*thickness"], ["0.9*ring_r", "thickness"]]}),
        {"shape": "lathe", "segments": 64, "smooth": True, "profile": [["1.4*top_r", "0.5*thickness"], ["1.4*top_r", "0.94*thickness"], ["1.2*top_r", "0.94*thickness"], ["1.2*top_r", "thickness"]]},
        rep(6, ["0.14*span_x", 0, 0], box(["0.025*span_x", "span_y+2.06*ring_r", "0.8*thickness"], ["-0.35*span_x", 0, "0.5*thickness"])),
    ],
    "sockets": [S("hip_fl", "flange", "2*ring_r", ["-0.5*span_x", "0.5*span_y", 0], "-z", "+y"), S("hip_fr", "flange", "2*ring_r", ["0.5*span_x", "0.5*span_y", 0], "-z", "+y"),
                S("hip_bl", "flange", "2*ring_r", ["-0.5*span_x", "-0.5*span_y", 0], "-z", "+y"), S("hip_br", "flange", "2*ring_r", ["0.5*span_x", "-0.5*span_y", 0], "-z", "+y"),
                S("top", "flange", "2*top_r", [0, 0, "thickness"], "+z", "+y"), S("belly", "mount", "min(span_x,span_y)", [0, 0, "0.15*thickness"], "-z", "+y"),
                S("front", "mount", "thickness", [0, "0.5*span_y+ring_r", "0.5*thickness"], "+y", "+z"), S("back", "mount", "thickness", [0, "-0.5*span_y-ring_r", "0.5*thickness"], "-y", "+z")]})

parts.append({
    "name": "chassis", "doc": "Torso frame: floor and roof plates on four posts round a ribbed spine, a shelf, and a cross tube whose ends are the shoulder faces.",
    "params": [P("width", 0.3, 4.0, 1.2), P("depth", 0.3, 4.0, 0.9), P("height", 0.3, 4.0, 1.3), P("ring_r", 0.05, 1.5, 0.3), P("top_r", 0.05, 1.5, 0.2), P("side_r", 0.05, 1.0, 0.2), P("shoulder", 0.2, 0.9, 0.65, "height of the cross tube, as a fraction")],
    "bevel": "0.01*min(width,depth)",
    "shapes": [
        rep(2, [0, 0, "0.94*height"], box(["width*0.92", "depth", "0.06*height"], [0, 0, "0.03*height"])),
        rep(2, ["0.84*width", 0, 0], box(["0.07*width", "0.07*depth", "height"], ["-0.42*width", "-0.46*depth", "0.5*height"])),
        rep(2, ["0.84*width", 0, 0], box(["0.07*width", "0.07*depth", "height"], ["-0.42*width", "0.46*depth", "0.5*height"])),
        {"shape": "lathe", "segments": 32, "smooth": True, "profile": [["0.9*ring_r", "0.02*height"], ["0.9*ring_r", "0.2*height"], ["0.5*ring_r", "0.25*height"], ["0.5*ring_r", "0.8*height"], ["0.9*top_r", "0.85*height"], ["0.9*top_r", "0.98*height"]]},
        rep(6, [0, 0, "0.09*height"], {"shape": "lathe", "segments": 32, "smooth": True, "loop": True, "profile": [["0.5*ring_r", "0.28*height"], ["0.62*ring_r", "0.28*height"], ["0.62*ring_r", "0.31*height"], ["0.5*ring_r", "0.31*height"]]}),
        box(["0.84*width", "0.9*depth", "0.025*height"], [0, 0, "0.42*height"]),
        xtube("1.25*side_r", "width", "-0.5*width", 0, "shoulder*height", 48),
        rep(2, ["width-0.1*side_r", 0, 0], xtube("1.5*side_r", "0.1*side_r", "-0.5*width", 0, "shoulder*height", 48)),
    ],
    "sockets": [S("bottom", "flange", "2*ring_r", [0, 0, 0], "-z", "+y"), S("top", "flange", "2*top_r", [0, 0, "height"], "+z", "+y"),
                S("left", "flange", "2*side_r", ["-0.5*width", 0, "shoulder*height"], "-x", "+z"), S("right", "flange", "2*side_r", ["0.5*width", 0, "shoulder*height"], "+x", "+z"),
                S("front", "mount", "min(width,height)", [0, "0.5*depth", "0.5*height"], "+y", "+z"), S("back", "mount", "min(width,height)", [0, "-0.5*depth", "0.5*height"], "-y", "+z"),
                S("deck_l", "mount", "0.3*width", ["-0.3*width", 0, "height"], "+z", "+y"), S("deck_r", "mount", "0.3*width", ["0.3*width", 0, "height"], "+z", "+y"),
                S("rear_l", "mount", "0.3*width", ["-0.3*width", "-0.5*depth", "0.14*height"], "-y", "+z"), S("rear_r", "mount", "0.3*width", ["0.3*width", "-0.5*depth", "0.14*height"], "-y", "+z")]})

parts.append({
    "name": "wrist", "doc": "A tongue on a pin (x) at z=0 carrying a bolted flange at z=drop: the end of an arm, for a weapon or a tool.",
    "params": [P("ring_r", 0.04, 1.0, 0.15), P("drop", 0.1, 2.0, 0.35), P("width", 0.08, 1.0, 0.3), P("pin_r", 0.015, 0.2, 0.05)],
    "bevel": "0.02*width",
    "shapes": [
        xtube("1.6*pin_r", "0.6*width", "-0.3*width", 0, 0, 32),
        box(["0.6*width", "3.2*pin_r", "drop-0.2*ring_r"], [0, 0, "0.5*drop-0.1*ring_r"]),
        {"shape": "lathe", "segments": 48, "smooth": True, "profile": [["0.6*ring_r", "drop-0.5*ring_r"], ["1.2*ring_r", "drop-0.25*ring_r"], ["1.2*ring_r", "drop"]]},
        around(12, ztube("0.06*ring_r", "0.3*ring_r", "ring_r", 0, "drop-0.33*ring_r", 6, False)),
    ],
    "sockets": [S("tongue", "pivot", "2*pin_r", [0, 0, 0], "+x", "+z"), S("face", "flange", "2*ring_r", [0, 0, "drop"], "+z", "+y"),
                S("front", "mount", "0.5*width", [0, "1.6*pin_r", "0.5*drop-0.1*ring_r"], "+y", "+z"), S("back", "mount", "0.5*width", [0, "-1.6*pin_r", "0.5*drop-0.1*ring_r"], "-y", "+z")]})

parts.append({
    "name": "barrel", "doc": "A gun on a flange: breech collar, finned jacket, stepped tube, muzzle collar, an open bore.",
    "params": [P("r", 0.03, 0.6, 0.1), P("length", 0.4, 6.0, 1.8), P("fins", 4, 24, 10, integer=True)],
    "bevel": "0.03*r",
    "shapes": [
        {"shape": "lathe", "segments": 32, "smooth": True, "profile": [["1.3*r", 0], ["1.3*r", "0.06*length"], ["r", "0.06*length"], ["r", "0.3*length"], ["0.75*r", "0.32*length"], ["0.75*r", "0.5*length"], ["0.55*r", "0.52*length"],
                                                                      ["0.55*r", "0.86*length"], ["0.8*r", "0.86*length"], ["0.8*r", "length"], ["0.35*r", "length"], ["0.35*r", "0.8*length"]]},
        around("fins", box(["0.5*r", "0.1*r", "0.2*length"], ["1.1*r", 0, "0.18*length"])),
        around(6, box(["0.3*r", "0.12*r", "0.08*length"], ["0.85*r", 0, "0.93*length"])),
    ],
    "sockets": [S("mount", "flange", "2*r", [0, 0, 0], "-z", "+y")]})

parts.append({
    "name": "sensor", "doc": "A hooded lens on a seat.",
    "params": [P("r", 0.01, 0.5, 0.06)],
    "bevel": "0.04*r",
    "shapes": [{"shape": "lathe", "segments": 32, "smooth": True, "profile": [["1.1*r", 0], ["1.1*r", "0.9*r"], ["r", "1.4*r"], ["0.85*r", "1.4*r"], ["0.85*r", "0.9*r"], [0, "1.05*r"]]}],
    "sockets": [S("mount", "mount", "2*r", [0, 0, 0], "-z", "+y")]})

parts.append({
    "name": "talon", "doc": "A walker's foot on an ankle pin (x) at z=0: ankle block and drum, a sole pad, two splayed toes with claws forward (+y), a heel spur, tread bars. The ground is z=drop.",
    "params": [P("width", 0.1, 2.0, 0.6), P("length", 0.2, 3.0, 1.0), P("drop", 0.1, 1.2, 0.36), P("pin_r", 0.015, 0.2, 0.05)],
    "bevel": "0.02*width",
    "shapes": [
        xtube("1.6*pin_r", "0.6*width", "-0.3*width", 0, 0, 32),
        box(["0.6*width", "3.4*pin_r", "0.66*drop"], [0, 0, "0.33*drop"]),
        xtube("0.36*drop", "0.86*width", "-0.43*width", 0, "0.62*drop", 32),
        box(["0.8*width", "0.5*length", "0.3*drop"], [0, "0.04*length", "0.85*drop"]),
        {"shape": "box", "size": ["0.34*width", "0.5*length", "0.52*drop"], "rot": [0, 0, 11], "at": ["-0.3*width", "0.4*length", "0.74*drop"]},
        {"shape": "box", "size": ["0.34*width", "0.5*length", "0.52*drop"], "rot": [0, 0, -11], "at": ["0.3*width", "0.4*length", "0.74*drop"]},
        {"shape": "box", "size": ["0.26*width", "0.2*length", "0.32*drop"], "rot": [0, 0, 11], "at": ["-0.36*width", "0.72*length", "0.84*drop"]},
        {"shape": "box", "size": ["0.26*width", "0.2*length", "0.32*drop"], "rot": [0, 0, -11], "at": ["0.36*width", "0.72*length", "0.84*drop"]},
        rep(2, ["0.6*width", 0, 0], xtube("0.26*drop", "0.36*width", "-0.48*width", "0.15*length", "0.5*drop", 24)),
        box(["0.3*width", "0.46*length", "0.28*drop"], [0, "-0.36*length", "0.86*drop"]),
        box(["0.2*width", "0.16*length", "0.18*drop"], [0, "-0.62*length", "0.91*drop"]),
        rep(4, [0, "0.14*length", 0], box(["0.84*width", "0.05*length", "0.05*drop"], [0, "-0.17*length", "0.995*drop"])),
    ],
    "sockets": [S("tongue", "pivot", "2*pin_r", [0, 0, 0], "+x", "+z"),
                S("instep", "mount", "0.3*width", [0, "0.22*length", "0.7*drop"], "-z", "+y"), S("heel", "mount", "0.3*width", [0, "-0.36*length", "0.72*drop"], "-z", "+y")]})

parts.append({
    "name": "rack", "doc": "Missile rack: an open box frame of launch tubes, three rows by `cols`, firing along +z. Bolts on by a flange at the back or a seat underneath.",
    "params": [P("width", 0.2, 3.0, 0.8), P("height", 0.2, 2.0, 0.6), P("depth", 0.2, 3.0, 0.9), P("cols", 2, 10, 4, integer=True), P("ring_r", 0.04, 1.0, 0.15)],
    "bevel": "0.012*min(width,height)",
    "shapes": [
        rep(2, [0, "0.94*height", 0], box(["width", "0.06*height", "depth"], [0, "-0.47*height", "0.5*depth"])),
        rep(2, ["width-0.06*height", 0, 0], box(["0.06*height", "height", "depth"], ["-0.5*width+0.03*height", 0, "0.5*depth"])),
        box(["width", "height", "0.08*depth"], [0, 0, "0.04*depth"]),
        *[rep("cols", ["0.86*width/cols", 0, 0], {"shape": "tube", "r0": "0.4*min(0.86*width/cols,0.29*height)", "r1": "0.4*min(0.86*width/cols,0.29*height)",
                                                 "inner0": "0.33*min(0.86*width/cols,0.29*height)", "inner1": "0.33*min(0.86*width/cols,0.29*height)", "length": "0.93*depth", "segments": 20, "smooth": True,
                                                 "at": ["-0.43*width+0.43*width/cols", row, "0.05*depth"]}) for row in ("-0.29*height", 0, "0.29*height")],
        rep(2, [0, 0, "0.6*depth"], box(["1.03*width", "1.03*height", "0.05*depth"], [0, 0, "0.2*depth"])),
    ],
    "sockets": [S("back", "flange", "2*ring_r", [0, 0, 0], "-z", "+y"), S("base", "mount", "0.3*min(width,depth)", [0, "-0.5*height", "0.5*depth"], "-y", "+z"),
                S("seat", "mount", "0.3*min(width,height)", [0, 0, 0], "-z", "+y")]})

parts.append({
    "name": "jet", "doc": "Jump-jet nozzle on a wall seat: a base block, a gimbal ring, and a bell canted `cant` degrees down from the seat's normal (toward the seat's -y).",
    "params": [P("r", 0.05, 0.8, 0.2, "bell exit radius"), P("cant", 0, 70, 40)],
    "bevel": "0.02*r",
    "shapes": [
        box(["1.5*r", "1.5*r", "0.5*r"], [0, 0, "0.25*r"]),
        {"shape": "lathe", "segments": 32, "smooth": True, "rot": ["cant", 0, 0], "at": [0, 0, "0.5*r"],
         "profile": [["0.6*r", "-0.2*r"], ["0.6*r", "0.5*r"], ["0.42*r", "0.8*r"], ["r", "2.3*r"], ["0.93*r", "2.3*r"], ["0.34*r", "0.86*r"], ["0.34*r", "0.5*r"]]},
        {"shape": "lathe", "segments": 32, "smooth": True, "loop": True, "rot": ["cant", 0, 0], "at": [0, 0, "0.5*r"],
         "profile": [["0.74*r", "1.3*r"], ["0.86*r", "1.3*r"], ["0.86*r", "1.42*r"], ["0.74*r", "1.42*r"]]},
        rep(2, ["1.1*r", 0, 0], ztube("0.09*r", "1.1*r", "-0.55*r", "0.5*r", "0.3*r", 10)),
    ],
    "sockets": [S("mount", "mount", "1.5*r", [0, 0, 0], "-z", "+y")]})

parts.append({
    "name": "heatsink", "doc": "Heat sink: a base plate carrying `fins` plates across x, two header pipes through them.",
    "params": [P("width", 0.1, 3.0, 0.6), P("height", 0.1, 2.0, 0.4), P("depth", 0.04, 0.8, 0.16), P("fins", 3, 60, 16, integer=True)],
    "bevel": "0.004*width",
    "shapes": [
        box(["width", "height", "0.15*depth"], [0, 0, "0.075*depth"]),
        rep("fins", ["width/fins", 0, 0], box(["0.35*width/fins", "0.94*height", "0.9*depth"], ["-0.5*width+0.5*width/fins", 0, "0.55*depth"])),
        rep(2, [0, "0.5*height", 0], xtube("0.12*depth", "1.06*width", "-0.53*width", "-0.25*height", "0.5*depth", 12)),
    ],
    "sockets": [S("back", "mount", "0.5*min(width,height)", [0, 0, 0], "-z", "+y")]})

parts.append({
    "name": "hatch", "doc": "A round hatch on a seat: rim, dished cover, a hinge block and a pull handle.",
    "params": [P("r", 0.05, 1.0, 0.25)],
    "bevel": "0.02*r",
    "shapes": [
        {"shape": "lathe", "segments": 40, "smooth": True, "profile": [["r", 0], ["r", "0.12*r"], ["0.86*r", "0.12*r"], ["0.86*r", "0.2*r"], ["0.4*r", "0.26*r"], [0, "0.26*r"]]},
        box(["0.5*r", "0.2*r", "0.2*r"], [0, "-0.95*r", "0.1*r"]),
        rep(2, ["0.4*r", 0, 0], ztube("0.03*r", "0.16*r", "-0.2*r", "0.5*r", "0.2*r", 8)),
        xtube("0.03*r", "0.46*r", "-0.23*r", "0.5*r", "0.36*r", 8),
        around(8, ztube("0.035*r", "0.04*r", "0.93*r", 0, "0.12*r", 6, False)),
    ],
    "sockets": [S("mount", "mount", "2*r", [0, 0, 0], "-z", "+y")]})

parts.append({
    "name": "bearing", "doc": "A large-diameter bearing cover on a hinge's end: a bolted rim, a stepped cap, a hub. Seats on a hub socket; its seat is counted as 0.8 r so a cover wider than the ear it sits on is admitted.",
    "params": [P("r", 0.05, 1.5, 0.4), P("t", 0.02, 0.6, 0.12, "thickness"), P("bolts", 6, 32, 12, integer=True)],
    "bevel": "0.04*t",
    "shapes": [
        {"shape": "lathe", "segments": 48, "smooth": True, "profile": [["r", 0], ["r", "0.45*t"], ["0.84*r", "0.45*t"], ["0.84*r", "0.8*t"], ["0.8*r", "t"], ["0.42*r", "t"], ["0.42*r", "1.3*t"], ["0.3*r", "1.4*t"], ["0.14*r", "1.4*t"], ["0.14*r", "1.15*t"]]},
        around("bolts", ztube("0.045*r", "0.2*t", "0.92*r", 0, "0.45*t", 6, False)),
        around(6, box(["0.36*r", "0.06*r", "0.12*t"], ["0.62*r", 0, "1.03*t"])),
    ],
    "sockets": [S("mount", "mount", "0.8*r", [0, 0, 0], "-z", "+y")]})

parts.append({
    "name": "saddle", "doc": "Hip block for legs that swing on side bearings: a box on the hip axis (x, through the origin) whose two ends are flanges facing outward for hip slew rings, a boss with an upward flange for the waist. The pelvis mass sits between the legs, at hip height.",
    "params": [P("span", 0.3, 4.0, 1.2, "between the two hip faces"), P("ring_r", 0.05, 1.0, 0.3), P("top_r", 0.05, 1.5, 0.3), P("depth", 0.1, 2.5, 0.8), P("height", 0.1, 2.0, 0.7)],
    "bevel": "0.02*height",
    "shapes": [
        box(["0.9*span", "depth", "height"], [0, 0, 0]),
        xtube("1.3*ring_r", "span", "-0.5*span", 0, 0, 48),
        rep(2, ["0.96*span", 0, 0], xtube("1.45*ring_r", "0.04*span", "-0.5*span", 0, 0, 48)),
        {"shape": "lathe", "segments": 48, "smooth": True, "profile": [["1.4*top_r", "0.3*height"], ["1.4*top_r", "0.44*height"], ["1.2*top_r", "0.44*height"], ["1.2*top_r", "0.5*height"]]},
        rep(4, ["0.22*span", 0, 0], box(["0.03*span", "1.04*depth", "1.04*height"], ["-0.33*span", 0, 0])),
    ],
    "sockets": [S("hip_l", "flange", "2*ring_r", ["-0.5*span", 0, 0], "-x", "+z"), S("hip_r", "flange", "2*ring_r", ["0.5*span", 0, 0], "+x", "+z"),
                S("top", "flange", "2*top_r", [0, 0, "0.5*height"], "+z", "+y"),
                S("front", "mount", "height", [0, "0.5*depth", 0], "+y", "+z"), S("back", "mount", "height", [0, "-0.5*depth", 0], "-y", "+z"),
                S("under", "mount", "depth", [0, 0, "-0.5*height"], "-z", "+y")]})

link = parts[0]
thigh = json.loads(json.dumps(link))
thigh["name"], thigh["doc"] = "thigh", "A limb girder that swings on a side bearing: a drum on the hip axis (x) at z=0 with a flange on each end face, then the link's girder to a clevis at z=length. The roll on the flange is the hip's pitch."
thigh["params"].append(P("ring_r", 0.05, 1.0, 0.3, "hip flange bore radius"))
thigh["shapes"][0] = xtube("1.3*ring_r", "width", "-0.5*width", 0, 0, 48)
thigh["shapes"].insert(1, rep(2, ["0.94*width", 0, 0], xtube("1.45*ring_r", "0.06*width", "-0.5*width", 0, 0, 48)))
thigh["sockets"] = [s for s in thigh["sockets"] if s["name"] != "tongue"] + [S("hip_l", "flange", "2*ring_r", ["-0.5*width", 0, 0], "-x", "+z"), S("hip_r", "flange", "2*ring_r", ["0.5*width", 0, 0], "+x", "+z")]
parts.append(thigh)

# thigh swivel (hip yaw): the hip drum keeps a short neck and a flange, a slew ring sits on it, the thigh's girder hangs from the ring
parts.append({
    "name": "hip_stub", "doc": "The top of a leg that swivels: a drum on the hip axis (x) at z=0 with a flange on each end face, a neck, and a bolted flange at z=drop facing down the leg for the thigh's swivel ring. The roll on the hip flange is the hip's pitch.",
    "params": [P("ring_r", 0.05, 1.0, 0.3, "hip flange bore radius"), P("width", 0.08, 1.0, 0.3, "x extent"), P("drop", 0.1, 2.0, 0.6, "hip axis to the swivel face"), P("swivel_r", 0.05, 1.0, 0.25, "swivel flange bore radius")],
    "bevel": "0.02*width",
    "shapes": [
        xtube("1.3*ring_r", "width", "-0.5*width", 0, 0, 48),
        rep(2, ["0.94*width", 0, 0], xtube("1.45*ring_r", "0.06*width", "-0.5*width", 0, 0, 48)),
        box(["min(0.9*width,1.9*swivel_r)", "1.7*swivel_r", "drop-0.25*swivel_r"], [0, 0, "0.5*(drop-0.25*swivel_r)"]),
        {"shape": "lathe", "segments": 48, "smooth": True, "profile": [["0.6*swivel_r", "drop-0.5*swivel_r"], ["0.8*swivel_r", "drop-0.25*swivel_r"], ["1.2*swivel_r", "drop-0.25*swivel_r"], ["1.2*swivel_r", "drop"]]},
        around(12, ztube("0.06*swivel_r", "0.06*swivel_r", "swivel_r", 0, "drop-0.31*swivel_r", 6, False)),
    ],
    "sockets": [S("hip_l", "flange", "2*ring_r", ["-0.5*width", 0, 0], "-x", "+z"), S("hip_r", "flange", "2*ring_r", ["0.5*width", 0, 0], "+x", "+z"),
                S("face", "flange", "2*swivel_r", [0, 0, "drop"], "+z", "+y")]})

parts.append({
    "name": "shank", "doc": "A thigh girder that hangs from a swivel ring: the link's frame (z=0 on the hip axis above it, a clevis at z=length) with a bolted flange at z=top instead of a tongue, so what was seated on a thigh sits on it unchanged. The roll on the flange is the hip's yaw.",
    "params": [P("length", 0.3, 5.0, 1.2), P("width", 0.08, 1.0, 0.3, "x extent"), P("depth", 0.08, 1.0, 0.3, "y extent"), P("pin_r", 0.015, 0.2, 0.05), P("ring_r", 0.05, 1.0, 0.25, "swivel flange bore radius"), P("top", 0.05, 4.0, 0.5, "the flange's z")],
    "bevel": "0.02*min(width,depth)",
    "shapes": [
        {"shape": "lathe", "segments": 48, "smooth": True, "profile": [["1.2*ring_r", "top"], ["1.2*ring_r", "top+0.25*ring_r"], ["0.8*ring_r", "top+0.25*ring_r"], ["0.6*ring_r", "top+0.5*ring_r"]]},
        around(12, ztube("0.06*ring_r", "0.06*ring_r", "ring_r", 0, "top+0.25*ring_r", 6, False)),
        box(["0.56*width", "0.72*depth", "max(length-2.2*pin_r-top,0.02)"], [0, 0, "top+0.5*max(length-2.2*pin_r-top,0.02)"]),
        rep(2, ["0.86*width", 0, 0], box(["0.14*width", "depth", "max(length-top-0.3*ring_r,0.02)"], ["-0.43*width", 0, "length-0.5*max(length-top-0.3*ring_r,0.02)"])),
        *clevis("width", "depth", "length", "pin_r"),
        rep(2, [0, "0.92*depth", 0], box(["0.72*width", "0.08*depth", "0.55*(length-top)"], [0, "-0.46*depth", "top+0.5*(length-top)"])),
        rep(3, [0, 0, "0.2*(length-top)"], box(["0.74*width", "0.9*depth", "0.03*(length-top)"], [0, 0, "top+0.32*(length-top)"])),
    ],
    "sockets": [s for s in json.loads(json.dumps(parts[0]["sockets"])) if s["name"] != "tongue"] + [S("base", "flange", "2*ring_r", [0, 0, "top"], "-z", "+y")]})

# --- the load strut (an aircraft oleo in the shin): a shin whose lower end is a cylinder, a piston that slides in it, a fork on
# the piston that carries the ankle pin. The slide is the kit's prismatic joint; its record carries travel and compliance.
G = "(length-reach)"
parts.append({
    "name": "strut_shin", "doc": "A shin girder whose lower end is an oleo's cylinder: the link's frame and seats (a tongue on a pin along x at z=0), the girder ending `reach` short of z=length, a cylinder down its axis to a gland at z=length-reach, where `bore` (a slide, its z down the leg) takes the piston. Lugs on the front at the gland for the torque links.",
    "params": [P("length", 0.3, 5.0, 1.2), P("width", 0.08, 1.2, 0.3, "x extent"), P("depth", 0.08, 1.0, 0.3, "y extent"), P("pin_r", 0.015, 0.2, 0.05), P("reach", 0.05, 2.0, 0.4, "gland to the ankle pin at full extension"),
               P("bore_r", 0.02, 0.4, 0.08, "piston radius")],
    "bevel": "0.02*min(width,depth)",
    "shapes": [
        xtube("1.6*pin_r", "0.6*width", "-0.3*width", 0, 0, 32),
        box(["0.6*width", "min(depth,3.2*pin_r)", f"0.3*{G}"], [0, 0, f"0.15*{G}"]),
        box(["0.56*width", "0.72*depth", f"0.55*{G}"], [0, 0, f"0.4*{G}"]),
        rep(2, ["0.86*width", 0, 0], box(["0.14*width", "depth", f"0.62*{G}"], ["-0.43*width", 0, f"0.47*{G}"])),
        rep(2, [0, "0.92*depth", 0], box(["0.72*width", "0.08*depth", f"0.5*{G}"], [0, "-0.46*depth", f"0.45*{G}"])),
        rep(3, [0, 0, f"0.14*{G}"], box(["0.74*width", "0.9*depth", f"0.03*{G}"], [0, 0, f"0.3*{G}"])),
        box(["0.9*width", "0.9*depth", f"0.08*{G}"], [0, 0, f"0.74*{G}"]),
        ztube("1.9*bore_r", f"0.3*{G}", 0, 0, f"0.7*{G}", 32),
        ztube("2.3*bore_r", "0.7*bore_r", 0, 0, f"{G}-0.7*bore_r", 32),
        rep(3, [0, 0, f"0.07*{G}"], ztube("2.05*bore_r", "0.25*bore_r", 0, 0, f"0.78*{G}", 32)),
        rep(2, ["1.3*bore_r", 0, 0], box(["0.5*bore_r", "2.2*bore_r", "1.6*bore_r"], ["-0.65*bore_r", "2.6*bore_r", f"{G}-1.0*bore_r"])),
    ],
    "sockets": [S("tongue", "pivot", "2*pin_r", [0, 0, 0], "+x", "+z"), S("bore", "slide", "2*bore_r", [0, 0, G], "+z", "+y"),
                S("front_a", "mount", "0.7*width", [0, "0.5*depth", "0.35*length"], "+y", "+z"), S("front_b", "mount", "0.7*width", [0, "0.5*depth", "0.65*length"], "+y", "+z"),
                S("back_a", "mount", "0.7*width", [0, "-0.5*depth", "0.35*length"], "-y", "+z"), S("back_b", "mount", "0.7*width", [0, "-0.5*depth", "0.65*length"], "-y", "+z")]})

parts.append({
    "name": "oleo_piston", "doc": "An oleo's piston along +z: `piston` (a slide) at z=0 where it enters the gland, the polished rod running `inside` back up the cylinder and `length` on to a bolted flange `foot`. In a strut_shin's bore the slide is the extension: 0 is closed.",
    "params": [P("rod_r", 0.02, 0.4, 0.08), P("length", 0.02, 2.0, 0.2, "gland to the flange, closed"), P("inside", 0.02, 2.0, 0.4, "the rod left in the cylinder, closed")],
    "bevel": "0.0",
    "shapes": [ztube("rod_r", "inside+length", 0, 0, "-inside", 32), ztube("1.25*rod_r", "0.5*rod_r", 0, 0, "length-0.5*rod_r", 32)],
    "sockets": [S("piston", "slide", "2*rod_r", [0, 0, 0], "-z", "+y"), S("foot", "flange", "2*rod_r", [0, 0, "length"], "+z", "+y")]})

parts.append({
    "name": "oleo_fork", "doc": "The fork under an oleo's piston: a bolted flange `top` at z=0, a crosshead, and a clevis on a pin along x at z=drop for the ankle (the link's clevis: what hangs on a shin hangs here). Lugs on its front for the torque links.",
    "params": [P("width", 0.08, 1.2, 0.3), P("depth", 0.08, 1.0, 0.3), P("drop", 0.05, 1.5, 0.3), P("pin_r", 0.015, 0.2, 0.05), P("rod_r", 0.02, 0.4, 0.08)],
    "bevel": "0.02*min(width,depth)",
    "shapes": [
        ztube("1.6*rod_r", "0.3*drop", 0, 0, 0, 32),
        box(["width", "0.8*depth", "0.3*drop"], [0, 0, "0.35*drop"]),
        rep(2, ["0.86*width", 0, 0], box(["0.14*width", "0.8*depth", "0.6*drop"], ["-0.43*width", 0, "0.65*drop"])),
        *clevis("width", "depth", "drop", "pin_r"),
        rep(2, ["1.3*rod_r", 0, 0], box(["0.5*rod_r", "2.2*rod_r", "1.6*rod_r"], ["-0.65*rod_r", "0.4*depth+1.0*rod_r", "0.3*drop"])),
    ],
    "sockets": [S("top", "flange", "2*rod_r", [0, 0, 0], "-z", "+y"), S("clevis", "pivot", "2*pin_r", [0, 0, "drop"], "-x", "+z")]})

# twin seats: two rams side by side across one hinge, as the concepts' lower legs carry them
for part in parts:
    if part["name"] in ("link", "thigh", "shank", "strut_shin"):
        for name, y, z, face in (("front_a", "0.5*depth", "0.35*length", "+y"), ("front_b", "0.5*depth", "0.65*length", "+y"), ("back_a", "-0.5*depth", "0.35*length", "-y"), ("back_b", "-0.5*depth", "0.65*length", "-y")):
            part["sockets"] += [S(f"{name}_l", "mount", "0.4*width", ["-0.27*width", y, z], face, "+z"), S(f"{name}_r", "mount", "0.4*width", ["0.27*width", y, z], face, "+z")]
    if part["name"] in ("talon", "foot"):
        for name, y, z in (("instep", "0.22*length", "0.7*drop"), ("heel", "-0.3*length", "0.72*drop")):
            part["sockets"] += [S(f"{name}_l", "mount", "0.4*width", ["-0.27*width", y, z], "-z", "+y"), S(f"{name}_r", "mount", "0.4*width", ["0.27*width", y, z], "-z", "+y")]
        part["sockets"].append(S("tongue_roll", "pivot", "2*pin_r", [0, 0, 0], "+y", "+z"))

parts.append({
    "name": "cross", "doc": "The spider of a two-axis joint, one axis at a time: a tongue on a pin along x at z=0 and, `drop` further, a clevis whose pin runs along y. What hangs in the clevis swings sideways; the cross itself swings fore and aft.",
    "params": [P("drop", 0.1, 1.0, 0.3), P("width", 0.08, 1.2, 0.4), P("pin_r", 0.015, 0.2, 0.05)],
    "bevel": "0.02*width",
    "shapes": [
        xtube("1.6*pin_r", "0.6*width", "-0.3*width", 0, 0, 32),
        box(["0.6*width", "0.9*width", "drop"], [0, 0, "0.5*drop"]),
        rep(2, [0, "0.86*width", 0], ytube("1.9*pin_r", "0.14*width", 0, "-0.5*width", "drop", 32)),
        rep(2, [0, "0.86*width", 0], box(["3.8*pin_r", "0.14*width", "0.6*drop"], [0, "-0.43*width", "0.7*drop"])),
        ytube("pin_r", "1.2*width", 0, "-0.6*width", "drop"),
        rep(2, [0, "1.24*width", 0], ytube("1.5*pin_r", "0.08*width", 0, "-0.66*width", "drop", 6, False)),
    ],
    "sockets": [S("tongue", "pivot", "2*pin_r", [0, 0, 0], "+x", "+z"), S("clevis", "pivot", "2*pin_r", [0, 0, "drop"], "-y", "+z"),
                S("side_l", "mount", "drop", ["-0.3*width", 0, "0.5*drop"], "-x", "+z"), S("side_r", "mount", "drop", ["0.3*width", 0, "0.5*drop"], "+x", "+z")]})

parts.append({
    "name": "drive", "doc": "A rotary actuator housing on a seat: a gearbox drum (axis +z, off the seat), a motor can beside it along +y, a finned band, a cable gland. Set on a hinge's hub it is what turns the pin; set beside a slew ring it is the pinion drive.",
    "params": [P("r", 0.04, 1.0, 0.2, "gearbox radius"), P("t", 0.04, 1.0, 0.2, "gearbox height"), P("motor", 0.2, 3.0, 1.0, "motor length as a multiple of r")],
    "bevel": "0.03*r",
    "shapes": [
        {"shape": "lathe", "segments": 40, "smooth": True, "profile": [["r", 0], ["r", "0.7*t"], ["0.86*r", "0.7*t"], ["0.86*r", "t"], ["0.3*r", "t"], ["0.3*r", "1.15*t"], [0, "1.15*t"]]},
        around(10, ztube("0.05*r", "0.1*t", "0.92*r", 0, "0.7*t", 6, False)),
        ytube("0.42*r", "motor*r", 0, "0.75*r", "0.5*t", 24),
        rep(5, [0, "0.14*motor*r", 0], ytube("0.5*r", "0.05*motor*r", 0, "0.95*r", "0.5*t", 24)),
        ytube("0.2*r", "0.2*r", 0, "0.75*r+motor*r", "0.5*t", 12),
        box(["0.9*r", "0.5*r", "0.8*t"], [0, "0.8*r", "0.4*t"]),
    ],
    "sockets": [S("mount", "mount", "0.8*r", [0, 0, 0], "-z", "+y"), S("cap", "mount", "0.6*r", [0, 0, "t"], "+z", "+y")]})

# --- articulated feet (feet.py): a core on the ankle pin, a knuckle per toe on a vertical splay pin, toe segments on pitch pins
TOES = "abcdef"
parts.append({
    "name": "foot_core", "doc": "The carriage of an articulated foot on an ankle pin (x) at z=0, the ground at z=drop, +y the front: hub, column and a deck with six vertical toe pins under it at (tNx, tNy), each a splay hinge (toe_N, a pivot: the roll is the toe's yaw) and a fixed seat (seat_N, a mount) on one frame. A pin left at 0, 0 stands inside the column. Takes the sockets of the kit's other feet (tongue, tongue_roll, instep, heel), so it seats where they do.",
    "params": [P("width", 0.1, 3.0, 0.6), P("length", 0.2, 4.0, 1.0), P("drop", 0.1, 1.5, 0.36), P("pin_r", 0.015, 0.25, 0.05), P("toe_pin_r", 0.008, 0.2, 0.03, "every toe pin's radius"),
               P("toe_h", 0.15, 0.95, 0.6, "the toe pins' seat plane, as a fraction of drop below the ankle pin")]
              + [P(f"t{k}{c}", -3.0, 3.0, 0.0, f"toe pin {k}: {c} in the core's frame") for k in TOES for c in "xy"],
    "bevel": "0.02*width",
    "shapes": [
        xtube("1.6*pin_r", "0.6*width", "-0.3*width", 0, 0, 32),
        box(["0.6*width", "3.4*pin_r", "toe_h*drop"], [0, 0, "0.5*toe_h*drop"]),
        box(["0.7*width", "0.4*length", "0.3*toe_h*drop"], [0, "0.04*length", "0.85*toe_h*drop"]),
    ] + [ztube("1.9*toe_pin_r", "0.2*toe_h*drop", f"t{k}x", f"t{k}y", "0.8*toe_h*drop", 16) for k in TOES],
    "sockets": [S("tongue", "pivot", "2*pin_r", [0, 0, 0], "+x", "+z"),
                S("instep", "mount", "0.3*width", [0, "0.22*length", "0.7*drop"], "-z", "+y"), S("heel", "mount", "0.3*width", [0, "-0.36*length", "0.72*drop"], "-z", "+y")]
               + [S(f"{name}{sfx}", "mount", "0.4*width", [f"{sign}0.27*width", y, z], "-z", "+y") for name, y, z in (("instep", "0.22*length", "0.7*drop"), ("heel", "-0.3*length", "0.72*drop"))
                  for sfx, sign in (("_l", "-"), ("_r", ""))]
               + [S("tongue_roll", "pivot", "2*pin_r", [0, 0, 0], "+y", "+z")]
               + [S(f"toe_{k}", "pivot", "2*toe_pin_r", [f"t{k}x", f"t{k}y", "toe_h*drop"], "+z", "+y") for k in TOES]
               + [S(f"seat_{k}", "mount", "2*toe_pin_r", [f"t{k}x", f"t{k}y", "toe_h*drop"], "+z", "+y") for k in TOES]})

parts.append({
    "name": "toe_knuckle", "doc": "A toe's root, z down and +y along the toe: a bush on a vertical pin at the origin (splay, a pivot whose roll is the toe's yaw; seat, the same frame as a fixed mount) and, `reach` ahead and 1.6 pin_r below, a clevis on a pin along x for the toe's first segment (its roll is the toe's pitch, positive lifting the toe).",
    "params": [P("pin_r", 0.008, 0.2, 0.03), P("reach", 0.02, 1.5, 0.1), P("width", 0.04, 1.2, 0.2, "the toe's width")],
    "bevel": "0.1*pin_r",
    "shapes": [
        ztube("1.9*pin_r", "0.4*pin_r", 0, 0, 0, 16),
        box(["width", "3.8*pin_r", "2.4*pin_r"], [0, 0, "1.6*pin_r"]),
        rep(2, ["0.86*width", 0, 0], box(["0.14*width", "reach", "2.4*pin_r"], ["-0.43*width", "0.5*reach", "1.6*pin_r"])),
        rep(2, ["0.86*width", 0, 0], xtube("1.9*pin_r", "0.14*width", "-0.5*width", "reach", "1.6*pin_r", 24)),
        xtube("pin_r", "1.2*width", "-0.6*width", "reach", "1.6*pin_r"),
        rep(2, ["1.24*width", 0, 0], xtube("1.5*pin_r", "0.08*width", "-0.66*width", "reach", "1.6*pin_r", 6, False)),
    ],
    "sockets": [S("splay", "pivot", "2*pin_r", [0, 0, 0], "-z", "+y"), S("seat", "mount", "2*pin_r", [0, 0, 0], "-z", "+y"),
                S("clevis", "pivot", "2*pin_r", [0, "reach", "1.6*pin_r"], "-x", "+y")]})

parts.append({
    "name": "toe", "doc": "A toe's last segment along +z: a tongue on a pin axis (x) at z=0 and a beam to z=length, +y its back (the armour's side), -y its sole. No clevis: nothing hinges beyond it.",
    "params": [P("length", 0.08, 3.0, 0.4), P("width", 0.04, 1.2, 0.2), P("depth", 0.03, 1.0, 0.16), P("pin_r", 0.008, 0.2, 0.03)],
    "bevel": "0.02*min(width,depth)",
    "shapes": [
        xtube("1.6*pin_r", "0.6*width", "-0.3*width", 0, 0, 32),
        box(["0.6*width", "min(depth,3.2*pin_r)", "0.5*length"], [0, 0, "0.25*length"]),
        box(["0.5*width", "0.5*depth", "0.5*length"], [0, 0, "0.45*length"]),
    ],
    "sockets": [S("tongue", "pivot", "2*pin_r", [0, 0, 0], "+x", "+z"), S("top", "mount", "0.5*width", [0, "0.4*depth", "0.6*length"], "+y", "+z"),
                S("sole", "mount", "0.5*width", [0, "-0.4*depth", "0.6*length"], "-y", "+z")]})

talon = next(p for p in parts if p["name"] == "talon")
trident = json.loads(json.dumps(talon))
trident["name"], trident["doc"] = "trident", "A three-toed foot on an ankle pin (x) at z=0: the talon with a middle toe and a short heel."
trident["shapes"] += [box(["0.26*width", "0.62*length", "0.46*drop"], [0, "0.5*length", "0.77*drop"]), box(["0.2*width", "0.2*length", "0.3*drop"], [0, "0.88*length", "0.85*drop"])]
parts.append(trident)

kit = {"schema": "brokkr.kit.v0", "kit": "mech", "doc": "Mech-scale structure for the armor-shell experiment: girders, yokes, slew rings, rams, lugs, feet, hull frames, guns.",
       "socketTypes": {"flange": {"match": "equal", "doc": "bolted pipe or duct face; size is the bore diameter"}, "mount": {"match": "fits", "doc": "flat seat; size is the free diameter around the socket"}, "pivot": {"match": "equal", "dof": "revolute", "doc": "pin joint on the pin's centre plane; size is the pin diameter; the child turns about the socket's z"},
                       "slide": {"match": "equal", "dof": "prismatic", "doc": "telescoping bore; size is the bore diameter; the child slides along the socket's z"}},
       "parts": parts}
out = SURFACE / "brokkr_kitbash" / "kits" / "mech.v0.json"
out.write_text(json.dumps(kit, indent=1), encoding="utf-8")

import importlib.util
spec = importlib.util.spec_from_file_location("kit_core", SURFACE / "brokkr_kitbash" / "core.py")
core = importlib.util.module_from_spec(spec); sys.modules["kit_core"] = core; spec.loader.exec_module(core)
checked = core.check_kit(json.loads(out.read_text(encoding="utf-8")))
for name, part in checked["parts"].items():
    built = core.build(part, core.resolve_params(part, {}))
    edges = {}
    start = 0
    for count in built.counts:
        loop = built.faces[start:start + count]; start += count
        for a, b in zip(loop, list(loop[1:]) + [loop[0]]):
            edges[(int(a), int(b))] = edges.get((int(a), int(b)), 0) + 1
    bad = sum(1 for (a, b), n in edges.items() if n != 1 or (b, a) not in edges)
    print(name, "faces", len(built.counts), "shells", built.shell_count, "open/bad edges", bad)
