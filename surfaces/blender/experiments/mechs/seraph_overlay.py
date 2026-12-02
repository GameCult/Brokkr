"""The masses of seraph_form through the kept cameras, drawn over the concept: the fitting loop before any Blender
(a second a look). Plain Python (Pillow, numpy). usage: python seraph_overlay.py <out.png>     (MECH_CONCEPTS)
Cyan and magenta: the masses' cages. Green: the centre plate's edges. White: the pauldrons' arch. Orange, yellow: the
well and the helmet. Red: the operator's strokes. Yellow rings: marked joints; cyan rings: the pose's."""
import json, os, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import camsolve, seraph_form as SF
spec = json.loads((Path(__file__).resolve().parent / 'concepts.json').read_text(encoding='utf-8'))['seraph']
cams = SF.cameras()
sheet = Image.open(Path(os.environ['MECH_CONCEPTS']) / spec['sheet']).convert('RGB')
def view(tag, box, k, extra=None):
    cam = cams[tag]
    im = sheet.crop(box).resize(((box[2]-box[0])*k, (box[3]-box[1])*k), Image.LANCZOS).convert('RGBA')
    at = lambda p: ((p[0]-box[0])*k, (p[1]-box[1])*k)
    fill = Image.new('RGBA', im.size, (0,0,0,0)); df = ImageDraw.Draw(fill)
    wire = ImageDraw.Draw(im)
    for name, (pts, faces, m, col) in SF.masses().items():
        P = camsolve.project(cam, SF.to_world(pts, m))
        for f in faces:
            df.polygon([at(P[i]) for i in f], fill=col + (70,))
    im = Image.alpha_composite(im, fill); wire = ImageDraw.Draw(im)
    for name, (pts, faces, m, col) in SF.masses().items():
        P = camsolve.project(cam, SF.to_world(pts, m))
        W = SF.to_world(pts, m); C = np.array(cam['C'])
        for f in faces:
            a, b, c = W[f[0]], W[f[1]], W[f[2]]
            if np.dot(np.cross(b-a, c-a), C-a) > 0:
                wire.line([at(P[i]) for i in f] + [at(P[f[0]])], fill=col + (255,), width=1)
    for name, (pts3, col) in SF.curves().items():
        if pts3 is None: continue
        P = camsolve.project(cam, pts3)
        wire.line([at(p) for p in P], fill=col, width=3)
    if tag == 'hero':
        for t, l in spec['flow']['lines'].items():
            wire.line([at(p) for p in l['points']], fill=(255,0,0,255), width=2)
    for t, p in spec['skeleton']['views'][tag]['joints'].items():
        x, y = at(p); wire.ellipse([x-5,y-5,x+5,y+5], outline=(255,255,0,255), width=2)
    for t, p in SF.joints().items():
        x, y = at(camsolve.project(cam, [p])[0]); wire.ellipse([x-4,y-4,x+4,y+4], outline=(0,255,255,255), width=2)
    return im.convert('RGB')
a = view('hero', [0, 0, 700, 520], 2)
b = view('rear', [700, 0, 1024, 240], 5)
h = max(a.height, b.height)
out = Image.new('RGB', (a.width + b.width + 8, h), (20,20,20)); out.paste(a, (0,0)); out.paste(b, (a.width+8, 0))
assert Path(sys.argv[1]).is_absolute()
out.save(sys.argv[1])
