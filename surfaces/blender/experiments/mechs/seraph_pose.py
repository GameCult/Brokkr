"""SERAPH's torso pose at the kept hero camera: turn and pitch as pose parameters, the camera fixed. Plain Python.
usage: python seraph_pose.py     prints the fit; its turn and pitch are seraph_form.POSE, its lip and plate top the
                                 front reach of seraph_form.TORSO's rings, its widths seraph_form.CENTRE.

Unknowns: turn, pitch; where the periscope masts stand (x, y, z); the centre plate as a strip straight in profile from
the lip (y, z) to its top edge (y, z), half-width w0 at the lip and w1 at the top. Residuals, in the sheet's pixels:
the two masts and the two shoulders (seraph_form.SHOULDER) against their marks, halved (marks are to about 8 px, and
the right shoulder is hidden behind the battery); the strip's two edges against the operator's two chest lines between
V0 and V1 (the plate's top edge and the lip on the sheet), point to line and end to end; weak pulls on the pitch (to
upright), the lip's reach (to 1.9 m) and w0 (to 0.3 m), which the view alone leaves loose.
A symmetric pair's joining line runs to the vanishing point of the torso's cross axis, so pairs fix the turn; the
chest lines, seen from 30 degrees below, fix the plate's rake and with it the pitch."""
import json, math
from pathlib import Path
import numpy as np, camsolve, seraph_form as SF
cam = SF.cameras()['hero']
spec = json.loads((Path(__file__).resolve().parent / 'concepts.json').read_text(encoding='utf-8'))['seraph']
L = {k: np.array(spec['flow']['lines'][k]['points']) for k in ('chest_r', 'chest_l')}
V0, V1 = 107, 212
def cut(line):
    d = np.linspace(0, 1, 200); idx = np.linspace(0, len(line) - 1, 200)
    p = np.stack([np.interp(idx, range(len(line)), line[:, 0]), np.interp(idx, range(len(line)), line[:, 1])], 1)
    return p[(p[:, 1] >= V0) & (p[:, 1] <= V1)]
L = {k: cut(v) for k, v in L.items()}
print({k: (v[0].round(), v[-1].round()) for k, v in L.items()})
PAIRS = {"tower": ((277, 53), (465, 27)), "shoulder": ((215, 135), (500, 120))}
def frame(turn, pitch):
    return SF.frame({"turn": turn, "pitch": pitch})
def res(p, out=False):
    m = frame(p[0], p[1]); r = []
    for name, (a, b), (x, y, z) in (("tower", PAIRS["tower"], p[2:5]), ("shoulder", PAIRS["shoulder"], SF.SHOULDER)):
        P = camsolve.project(cam, SF.to_world([(x, y, z), (-x, y, z)], m))
        r += list(0.5 * (P - np.array([a, b])).ravel())
        if out: print(' ', name, np.round([x, y, z], 2), np.round(P - np.array([a, b]), 1).tolist())
    ly, lz, ty, tz, w0, w1 = p[5:11]
    for s, key in ((1, 'chest_r'), (-1, 'chest_l')):
        line = L[key]
        t = np.linspace(0, 1, 12)
        pts = np.stack([s * (w0 + (w1 - w0) * t), ly + (ty - ly) * t, lz + (tz - lz) * t], 1)
        P = camsolve.project(cam, SF.to_world(pts, m))
        d = np.linalg.norm(P[:, None] - line[None], axis=2)
        j = d.argmin(1)
        r += list((P - line[j]).ravel())
        r += list(P[0] - line[-1]) + list(P[-1] - line[0])       # ends on ends
        if out: print(' ', key, 'mean off px', d.min(1).mean().round(2))
    r += [0.3 * p[1], 20 * (ly - 1.9), 20 * (w0 - 0.3)]
    return np.array(r)
for t0 in (-12, 2, 10):
    p = camsolve.lm(res, np.array([t0, 0, 1.3, -0.3, 3.2, 1.9, 0.0, 1.4, 1.45, 0.3, 0.35]))
    p = p[0] if isinstance(p, tuple) else p
    print(t0, np.round(p, 2), 'rms', round(float(np.sqrt((res(p)**2).mean())), 2))
res(p, True)
