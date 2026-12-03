"""Helpers for comparison sheets: rows and stacks of labelled images, a sheet's box with marks drawn in the sheet's
own pixels, renders on a flat ground, silhouette masks. Plain Python (Pillow, numpy); no Blender.
Used by chimera_sheets.py. (seraph_sheets.py carries its own copies of the first five: it predates this module.)

  fit(img, h) / label(img, text) / row(images) / stack(rows) / text_panel(lines, w, h)
  in_box(img, box, lines, segs, marks, crosses)   polylines (red), segments (cyan), circles and crosses on an image of `box`
  on_sky(path) / alpha(path, size)                a render with alpha on a flat sky; its mask at a size
  tinted(img, mask, colour, a) / outline(mask)    a mask laid over an image; a mask's edge
  iou(a, b)                                       overlap of two masks
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

try:
    font, mono, small = ImageFont.truetype("arial.ttf", 22), ImageFont.truetype("consola.ttf", 20), ImageFont.truetype("arial.ttf", 14)
except OSError:
    font = mono = small = ImageFont.load_default()
RED, CYAN, YELLOW, BG = (255, 50, 40), (0, 230, 255), (255, 230, 0), (24, 24, 24)


def fit(img, h):
    return img.resize((max(1, round(img.width * h / img.height)), h), Image.LANCZOS)


def label(img, text):
    out = Image.new("RGB", (img.width, img.height + 34), BG)
    out.paste(img, (0, 34))
    ImageDraw.Draw(out).text((8, 5), text, fill=(235, 235, 235), font=font)
    return out


def row(images, gap=8):
    out = Image.new("RGB", (sum(i.width for i in images) + gap * (len(images) - 1), max(i.height for i in images)), BG)
    x = 0
    for i in images:
        out.paste(i, (x, 0))
        x += i.width + gap
    return out


def stack(rows, gap=8):
    out = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows) + gap * (len(rows) - 1)), BG)
    y = 0
    for r in rows:
        out.paste(r, (0, y))
        y += r.height + gap
    return out


def text_panel(lines, w, h):
    img = Image.new("RGB", (w, h), BG)
    ImageDraw.Draw(img).text((14, 14), "\n".join(lines), fill=(235, 235, 235), font=mono, spacing=7)
    return img


def in_box(img, box, lines=(), segs=(), marks=(), crosses=(), width=3, names=False):
    """Drawn on an image that shows `box` of the sheet, all in the sheet's pixels: polylines `lines` [(points, colour)],
    segments `segs` [(u0, v0, u1, v1)] (cyan), circles `marks` [((u, v), colour, name)], crosses `crosses` likewise."""
    img = img.copy()
    k = img.width / (box[2] - box[0])
    d = ImageDraw.Draw(img)
    at = lambda p: ((p[0] - box[0]) * k, (p[1] - box[1]) * k)  # noqa: E731
    for u0, v0, u1, v1 in segs:
        d.line([at((u0, v0)), at((u1, v1))], fill=CYAN, width=max(1, width // 2))
    for pts, colour in lines:
        d.line([at(p) for p in pts], fill=colour, width=width)
    for p, colour, name in marks:
        x, y = at(p)
        d.ellipse([x - 6, y - 6, x + 6, y + 6], outline=colour, width=2)
        if names and name:
            d.text((x + 8, y - 8), name, fill=colour, font=small)
    for p, colour, name in crosses:
        x, y = at(p)
        d.line([(x - 7, y - 7), (x + 7, y + 7)], fill=colour, width=2)
        d.line([(x - 7, y + 7), (x + 7, y - 7)], fill=colour, width=2)
    return img


def on_sky(path, sky=(150, 156, 164)):
    img = Image.open(path).convert("RGBA")
    return Image.alpha_composite(Image.new("RGBA", img.size, (*sky, 255)), img).convert("RGB")


def alpha(path, size=None):
    img = Image.open(path).convert("RGBA")
    if size:
        img = img.resize(size, Image.LANCZOS)
    return np.asarray(img)[:, :, 3] > 127


def tinted(img, mask, colour=(40, 110, 255), a=0.45):
    rgb = np.asarray(img.convert("RGB")).astype(float)
    rgb[mask] = rgb[mask] * (1 - a) + np.array(colour) * a
    return Image.fromarray(rgb.astype(np.uint8))


def outline(mask, width=3):
    """A mask's edge, as a mask."""
    m = Image.fromarray((mask * 255).astype(np.uint8))
    return (np.asarray(m.filter(ImageFilter.MaxFilter(width))) > 127) & ~(np.asarray(m.filter(ImageFilter.MinFilter(width))) > 127)


def iou(a, b):
    return float((a & b).sum() / max(1, (a | b).sum()))
