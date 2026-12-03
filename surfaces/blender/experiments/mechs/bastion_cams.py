"""python bastion_cams.py [--write]: BASTION's cameras from concepts.json's marks (quadruped.cameras): the elevations
and the plan by quadruped.elevation_camera, the hero by camsolve on every mark the hero and the elevations share
(hull marks: nose, emblem, lamp slots, the 03, the magazine, the cooling housing's corner, the muzzle; leg marks: hips,
a knee, ankles). --write keeps them, with the standing skeleton and the views' spread, as bastion_cameras.json.
HULL names the marks that are rigid with the hull: the hero is also solved on those alone and each leg mark's miss
at that camera printed, which is how far the hero poses its legs from the elevations' stance. Plain Python."""
import json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import camsolve, quadruped as Q

# The solver's own choice here is "free" (16.0 px against upright's 20.9): it puts the lens's centre 1700 px under the frame,
# which no camera at a standing man's eye has, and from there the deck's top shows. The hero is kept upright: level, the
# centre in the frame, the horizon on the soldiers' heads.
MODEL = "upright"
HULL = ("nose", "emblem", "lamp_l", "lamp_r", "num_l", "mag_l", "cool_l", "muzzle", "disc_fl", "hip_fr", "disc_rl")

if __name__ == "__main__":
    world, spread = Q.stand("bastion"), Q.spread("bastion")
    cams = Q.cameras("bastion", world, models={"hero": MODEL})
    auto = Q.cameras("bastion", world)["hero"]
    print(f"hero by camsolve's auto: model {auto['model']}, rms {auto['rms']:.1f} px, centre ({auto['c'][0]:.0f}, {auto['c'][1]:.0f}), lens {auto['lens']:.0f} mm, {auto['distance']:.0f} m off: not kept (MODEL)")
    s = Q.spec("bastion")
    view = s["views"]["hero"]
    hero = cams["hero"]
    print("\n".join(camsolve.report("hero, all marks", hero)))
    for k, (du, dv) in hero["residuals"].items():
        print(f"    {k:10s} {du:+6.1f} {dv:+6.1f}  {np.hypot(du, dv):5.1f}")
    marks = {m: p for m, p in view["joints"].items() if m in world and m in HULL}
    hull = camsolve.solve(world, marks, view["box"], model="upright", unit=s["unit"], height_px=view["ground"] - view["top"], horizon=view.get("horizon"))
    print("\n".join(camsolve.report("hero, hull marks alone", hull)))
    legs = {m: p for m, p in view["joints"].items() if m in world and m not in HULL}
    miss = {m: [float(v) for v in camsolve.project(hull, [world[m]])[0] - np.array(p)] for m, p in legs.items()}
    for k, (du, dv) in {**hull["residuals"], **miss}.items():
        print(f"    {k:10s} {du:+6.1f} {dv:+6.1f}  {np.hypot(du, dv):5.1f}" + ("   (a leg mark, not solved on)" if k in miss else ""))
    hero["hull_only"] = {"rms": hull["rms"], "names": hull["names"], "lens": hull["lens"], "C": hull["C"], "leg_miss_px": miss}
    if "--write" in sys.argv:
        (HERE / "bastion_cameras.json").write_text(json.dumps({"cameras": cams, "stand": world, "spread": spread}, indent=1), encoding="utf-8")
        print("written")
