"""Four-bar drives designed by random search over ram core's gates (brokkr_kitbash/ram.py, numpy only, no Blender).

    python fourbar_design.py SEED STANDING LO HI BORE SIDE RMAX SECONDS BOXES [KEEP] > designs.json

The joint's plane is (y, z) from its pin at the standing pose; STANDING is the child's direction there in degrees
from +y, LO..HI its range about standing (right-handed about +x, so positive raises the direction's angle), SIDE -1
puts the child's coupler pin clockwise of the child's direction (the concave side of MANTICORE's tail), RMAX the
coupler pin's greatest radius. BOXES is JSON {"a": [[y0, y1], [z0, z1]], "R": ..., "p": ...}: where the ram's base,
the rocker's pivot and the rocker's coupler pin may stand. Prints the KEEP best by least effective arm, each
{"a", "rocker", "p", "c"} as (y, z). A grid search (ram.search) over seats rarely finds a four-bar for a range of
150 degrees, because the loop's assembly and the ram's dead centre both depend on all four pins at once; random
designs filtered by the same gates do (MANTICORE pass 2: 696 of 156k for J0 over 147 degrees). Clearance is left to
the caller, which has the build: bodyplan.linkage_ram checks each design in turn."""
import sys, math, time, json
import numpy as np
sys.path.insert(0, str(__import__('pathlib').Path(__import__('os').environ.get('BROKKR_SURFACE', __import__('pathlib').Path(__file__).resolve().parents[2])) / 'brokkr_kitbash'))
import ram
rng = np.random.default_rng(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
th_s, lo, hi = float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])   # standing angle of the child in (y,z), and range about it
bore = float(sys.argv[5]); side = float(sys.argv[6])      # side: -1 concave = clockwise from the child's direction (forward face)
rmax = float(sys.argv[7]) if len(sys.argv) > 7 else 0.5
BOX = json.loads(sys.argv[9])
body = ram.Ram(bore, min_arm=0.9 * bore)
def P(y, z): return np.array([0.0, y, z])
keep = []; t0 = time.time(); n = 0
while time.time() - t0 < float(sys.argv[8]) if len(sys.argv) > 8 else 60:
    n += 1
    rc = rng.uniform(0.25, rmax); beta = math.radians(th_s + side * rng.uniform(40, 140))
    c = P(rc * math.cos(beta), rc * math.sin(beta))
    R = P(rng.uniform(*BOX["R"][0]), rng.uniform(*BOX["R"][1]))
    lr = rng.uniform(0.2, 0.7); pa = rng.uniform(0, 2 * math.pi)
    p = R + P(lr * math.cos(pa), lr * math.sin(pa))
    if "p" in BOX and not (BOX["p"][0][0] <= p[1] <= BOX["p"][0][1] and BOX["p"][1][0] <= p[2] <= BOX["p"][1][1]):
        continue
    a = P(rng.uniform(*BOX["a"][0]), rng.uniform(*BOX["a"][1]))
    try:
        m = ram.Mechanism("four_bar", [0, 0, 0], [1, 0, 0], lo, hi, a=a, rocker=R, p=p, c=c, d=p)
        f = ram._fit(m, body, 25, clear=False)
    except ram.RamError:
        continue
    if f.ok:
        keep.append((f.arm_min, {k: [round(float(v[1]), 4), round(float(v[2]), 4)] for k, v in (("a", a), ("rocker", R), ("p", p), ("c", c))}))
keep.sort(key=lambda e: -e[0])
print(n, "tried", len(keep), "pass", file=sys.stderr)
print(json.dumps([d for _, d in keep[:int(sys.argv[10]) if len(sys.argv) > 10 else 40]]))
