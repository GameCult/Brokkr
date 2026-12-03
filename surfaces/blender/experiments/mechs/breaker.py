"""BREAKER, third pass: the operator's concept sheet (images/24.webp) as hard plates on the walking skeleton.

The skeleton is the walk tracks' (nibu/fable-walk4, 490da61): mechlib.biped laid on skeleton.solve("breaker"), each
hip a slew drum and a thigh swivel, each shin an oleo strut (mechlib.oleo_shin: its slide a kit joint record with
travel and compliance), the feet feet.breaker_sections. Names, kit parts, connections and records are walk4's, so
walk_build.py and walk_rig.py read this build as they read walk4's: `body` is biped()'s dict.

The armour is new: breaker_form's tables of hard plates authored by their faces (hardplate.py, the method of
Bastion pass 2, Paladin pass 3 and Stag pass 4), stepped bolted panels and fits on them, hoses and machinery
between them. BREAKER_STAGE: skeleton (the kit alone), plates (default: everything).
BREAKER_POSE: walk (default: walk4's stance, which the rig binds) or hero (the hero view's stance: leg aims, hip yaw
and the waist's turn set before the armour is built, so plates, rams and hoses are made on the posed kit).

MECH_QUICK: 8-sample previews at 1000 px. MECH_NO_RENDER: build and save only. MECH_ONLY: comma-separated table
prefixes to build (Torso, Pelvis, Block, UpperArm, Forearm, Thigh, Shin, Spat)."""
import json, math, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mechlib as M
import skeleton
from mathutils import Matrix, Vector
import bpy

t0 = time.time()
HERE = Path(__file__).resolve().parent
M.setup()
T = Matrix.Translation
STAGE = os.environ.get("BREAKER_STAGE", "plates")
QUICK = bool(os.environ.get("MECH_QUICK"))
OUT = Path(os.environ["MECH_OUT"]) / "breaker"
assert OUT.is_absolute()
OUT.mkdir(parents=True, exist_ok=True)

# --- the skeleton: walk4's, to the number ------------------------------------------------------------------------------------
SK = skeleton.solve("breaker")
CFG = dict(pelvis=dict(span=1.2, ring_r=0.42, top_r=0.5, depth=1.0, height=0.7), hip_h=0.16, links=[(1.3, 0.6, 0.62), (1.5, 0.6, 0.6)], pin_r=0.09, bore=0.09, foot=(1.45, 1.6, 0.6),
           knee="none", hip_yaw=dict(h=0.1), ankle_drive="none", waist_h=0.1, twist=-5, chassis=dict(width=1.6, depth=1.4, height=2.0, top_r=0.2, side_r=0.36, shoulder=0.57),
           arm=dict(pin_r=0.09, yoke=(0.5, 0.5), twist_r=0.24, upper=0.8, elbow=(0.42, 0.44), fore=0.7), elbow="none",
           aims={"L": ((0, 1, 0.1), None, (0.05, 1, -0.5)), "R": ((0, 1, 0.2), None, (0.1, 1, -0.4))},
           guns={"L": (0.19, 2.0), "R": (0.2, 2.3)})
M.lay(SK, CFG, hull_top=5.7, depth={"L": (0.34, -0.02), "R": (0.1, -0.12)}, elbow_y={"L": 0.05, "R": 0.3})
LINKS = CFG["links"]
POSE = os.environ.get("BREAKER_POSE", "walk")
if POSE == "hero":      # the hero view's stance, as the second pass's solved camera read it: the right leg forward, the left back, the right foot turned out, the torso turned to its right
    lean = lambda a: (0.0, math.sin(math.radians(a)), -math.cos(math.radians(a)))      # noqa: E731
    CFG["leg_aims"] = {"R": (lean(18), lean(8)), "L": (lean(-6), lean(-20))}      # the left is laid first and the right's knee re-solved to plant: the left must be the shorter
    CFG["twist"] = -22
M.cache_kits()
import feet
import breaker_form as BF
CFG.update(foot_fn=feet.breaker_sections, oleo=BF.oleo(CFG))
body = M.biped(CFG)
pel, legs, core, arms = body["pelvis"], body["legs"], body["core"], body["arms"]
if POSE == "hero":      # the thigh swivels: the hip's yaw
    for side, yaw in (("R", -12.0), ("L", 4.0)):       # the sheet turns the right foot out further; the swivel is below the pitched hip, so more yaw rolls the sole off the ground
        th, hip = legs[side]["links"][0], legs[side]["hip"]
        M.update()
        M.aim_roll(th, (1, 0, 0), Matrix.Rotation(math.radians(yaw), 3, "Z") @ hip.matrix_world.col[0].xyz)
        M.level_foot(legs[side]["foot"])
    M.update()
    low, sh = legs["R"]["oleo"], legs["R"]["links"][1]          # the swivels moved the ankles: the right knee is re-solved to plant again (biped's bisection)
    want = M.sockets(legs["L"]["oleo"])["clevis"].translation.z
    r0, miss = float(sh["kit_roll"]), lambda: M.sockets(low)["clevis"].translation.z - want
    lo_r, hi_r = r0 - 20.0, r0 + 20.0
    M.reroll(sh, lo_r)
    sign = miss()
    for _ in range(30):
        mid = 0.5 * (lo_r + hi_r)
        M.reroll(sh, mid)
        lo_r, hi_r = (mid, hi_r) if miss() * sign > 0 else (lo_r, mid)
    M.level_foot(legs["R"]["foot"])
    print(f"PLANT hero: right knee {float(sh['kit_roll']):.1f} (from {r0:.1f}), miss {abs(miss()):.5f}", flush=True)
    # The lineup's sole check (every sole within 1 cm of the ground), settled in the pose: the swivels roll each sole on its one
    # ankle pin (about 3 degrees), so equal ankle heights leave the left foot 4 cm up and each foot standing on one corner.
    # The right knee is re-solved until both feet's lowest pads are level, then every toe's first pitch pin is turned until
    # its own pad meets that ground. Nothing is moved but joints.
    import lineup
    grp = lambda o: [q for q in (o, *o.children_recursive) if q.type == "MESH" and not q.hide_render]      # noqa: E731
    low = lambda objs: lineup.soles({"k": objs})["k"]                                                       # noqa: E731

    def knee(v):
        M.reroll(sh, v)
        M.level_foot(legs["R"]["foot"])

    v, dz = lineup.settle(knee, lambda: low(grp(legs["R"]["foot"])) - low(grp(legs["L"]["foot"])), float(sh["kit_roll"]), step=0.5, tolerance=0.001)
    ground = min(low(grp(legs[q]["foot"])) for q in "LR")
    print(f"SETTLED hero: right knee {v:.2f}, feet level within {dz * 100:+.2f} cm", flush=True)
    for attempt in range(3):          # a toe that reaches its limit short of the ground raises the ground to where it stands: the others fold up to it
        worst = 0.0
        for q in "LR":
            ft = legs[q]["feet"]
            for t in ft.toes:
                name, objs = f"toe{t['i']}.pitch0", grp(t["segs"][0])
                v, dz = lineup.settle(lambda x, name=name, ft=ft: ft.set(name, x), lambda objs=objs: low(objs) - ground, 0.0, step=1.0, tolerance=0.002)
                worst = max(worst, dz)
                print(f"SETTLED hero {attempt}: {q} {name} {ft.set(name, v):+.2f} deg, pad {dz * 100:+.2f} cm", flush=True)
        if worst < 0.004:
            break
        ground += worst
    W3 = core.matrix_world.to_3x3()
    for side, yaw, down in (("R", 40.0, 20.0), ("L", 20.0, 28.0)):      # the arms' twist rings turn the elbows: the right cannon swung out, the left across (both toward the mech's right)
        a, d = math.radians(yaw), math.radians(down)
        M.aim_roll(arms[side]["elbow"], (1, 0, 0), W3 @ Vector((math.cos(a), -math.sin(a), 0)))
        M.aim_roll(arms[side]["fore"], (0, 0, 1), W3 @ Vector((math.sin(a) * math.cos(d), math.cos(a) * math.cos(d), -math.sin(d))))
    M.update()
print("LAID links", [round(l[0], 3) for l in LINKS], "pelvis", {k: round(v, 3) for k, v in CFG["pelvis"].items()}, "chassis", {k: round(v, 3) for k, v in CFG["chassis"].items()},
      "upper arm", round(CFG["arm"]["upper"], 3), "foot", [round(v, 3) for v in CFG["foot"]], flush=True)

if os.environ.get("BREAKER_DUMP"):
    M.update()
    def dump(tag, o):
        m = o.matrix_world
        s = M.sockets(o)
        print("HOST", tag, o.name, o.get("kit_part"), "at", [round(v, 3) for v in m.translation], "x", [round(v, 2) for v in m.col[0].xyz], "y", [round(v, 2) for v in m.col[1].xyz], "z", [round(v, 2) for v in m.col[2].xyz],
              "params", o.get("kit_params"), "sockets", {k: [round(c, 3) for c in v.translation] for k, v in s.items()}, flush=True)
    dump("pelvis", pel); dump("waist", body["waist"]); dump("core", core)
    for side in "LR":
        for k in ("slew", "hip", "swivel", "foot", "oleo"):
            dump(f"leg{side}.{k}", legs[side][k])
        for k, o in zip(("thigh", "shin"), legs[side]["links"]):
            dump(f"leg{side}.{k}", o)
        for k in ("slew", "yoke", "upper", "twist", "elbow", "fore", "cannon"):
            dump(f"arm{side}.{k}", arms[side][k])

REPORT = BF.dress(body, CFG) if STAGE != "skeleton" else None
if REPORT:
    c = REPORT["count"]
    print("PLATES", len(REPORT["plates"]), "hard solids;", c["panels"], "stepped panels,", c["fits"], "fits,", c["marks"], "marks,", c["hoses"], "hoses; failed:", c["failed"] or "none", flush=True)

lo, _ = M.bounds()
pel.location.z -= lo.z
M.update()
M.reskin({"frame": "gunmetal", "machine": "gunmetal", "structure": "gunmetal"})
for side, leg in legs.items():                                # two hoses over the outer end of each knee pin (walk4's: the rig skins them)
    M.hose_past_pin(f"KneeHose{side}o", leg["links"][0], leg["links"][1], -1 if side == "L" else 1, 2, 0.03, run=(0.6, 0.7))
lo, hi = M.bounds()
print("HEIGHT", round(hi.z - lo.z, 2), "WIDTH", round(hi.x - lo.x, 2), "DEPTH", round(hi.y - lo.y, 2), "RAMS", {k: len(v["rams"]) for k, v in legs.items()}, "build s", round(time.time() - t0, 1),
      "objects", len(bpy.data.objects), flush=True)
M.report_skeleton("breaker", body)
if os.environ.get("BREAKER_SAVE"):
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "breaker.blend"))
