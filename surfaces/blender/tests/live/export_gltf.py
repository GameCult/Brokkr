"""Live proof of exportGltf on real bpy: the option names exist on the real exporter, extras reach the
Launch Blender with private BLENDER_USER_CONFIG, BLENDER_USER_EXTENSIONS and BLENDER_USER_SCRIPTS directories
(Blender 5.3 ignores BLENDER_USER_RESOURCE_PATH); see docs/install.md.
file, selection filters, .gltf writes its .bin and textures without overwriting, a refused or failed
export leaves nothing behind.

  BROKKR_ADDON=<path to surfaces/blender/brokkr_bridge> \
    blender -b --factory-startup --python export_gltf.py -- result.json

Exit status is non-zero if any check fails.
"""
import bpy, sys, os, json, types, tempfile
from pathlib import Path

ADDON = Path(os.environ["BROKKR_ADDON"]).resolve()
pkg = types.ModuleType("brokkr_bridge"); pkg.__path__ = [str(ADDON)]
sys.modules["brokkr_bridge"] = pkg
from brokkr_bridge import blender_target as bt

out = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "export_gltf_result.json"
R = {"blender": bpy.app.version_string, "checks": []}


def check(name, ok, detail=None):
    R["checks"].append({"name": name, "ok": bool(ok), "detail": detail})
    print("CHECK", "ok  " if ok else "FAIL", name, detail if not ok else "", flush=True)


# Every exporter keyword the add-on passes must be a property of the real operator.
props = {p.identifier for p in bpy.ops.export_scene.gltf.get_rna_type().properties}
passed = {"filepath", "export_format", "use_selection", "export_extras", "export_yup", "export_apply"}
check("exporter has every option the add-on passes", passed <= props, sorted(passed - props))
work = Path(tempfile.mkdtemp(prefix="brokkr-export-live-"))
bpy.ops.wm.read_factory_settings(use_empty=True)
t = bt.BrokkrBlenderTarget(bpy)
t.configure_action_dirs("", str(work))
bpy.ops.mesh.primitive_cube_add(); cube = bpy.context.active_object; cube.name = "Cube"; cube["brokkr_tag"] = "hello"
bpy.ops.mesh.primitive_uv_sphere_add(location=(3, 0, 0)); sphere = bpy.context.active_object; sphere.name = "Sphere"
image = bpy.data.images.new("brokkr_tex", 4, 4)
scratch = Path(tempfile.mkdtemp(prefix="brokkr-export-src-"))
image.filepath_raw = str(scratch / "brokkr_tex_src.png"); image.file_format = "PNG"; image.save()
mat = bpy.data.materials.new("Textured"); mat.use_nodes = True
node = mat.node_tree.nodes.new("ShaderNodeTexImage"); node.image = image
mat.node_tree.links.new(node.outputs["Color"], mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
cube.data.materials.append(mat)
N = [0]


def act(**cmd):
    N[0] += 1; cmd.setdefault("commandId", "c%d" % N[0]); cmd["action"] = "exportGltf"
    return t.run_intent(bpy.context, dict(cmd, requestedBy="test/driver"))


def listing():
    return sorted(str(p.relative_to(work)).replace("\\", "/") for p in work.rglob("*"))


r = act(filepath="all.glb")
check("glb accepted", r["status"] == "accepted", r["message"])
check("glb written, no staging folder", listing() == ["all.glb"], listing())
glb = (work / "all.glb").read_bytes()
check("glb carries extras", b"brokkr_tag" in glb and b"hello" in glb)
r = act(filepath="noextras.glb", extras=False)
check("extras=false leaves them out", b"brokkr_tag" not in (work / "noextras.glb").read_bytes(), r["message"])
cube.select_set(True); sphere.select_set(False)
r = act(filepath="only.glb", selection=["Sphere"])
data = (work / "only.glb").read_bytes()
check("selection exports only the sphere", b"Sphere" in data and b"Cube" not in data, r["message"])
check("selection restored", cube.select_get() and not sphere.select_get(), (cube.select_get(), sphere.select_get()))

r = act(filepath="sep/s.gltf")
check("gltf accepted", r["status"] == "accepted", r["message"])
files = listing()
check("gltf writes its bin and the texture beside it", "sep/s.gltf" in files and "sep/s.bin" in files and any(f.startswith("sep/brokkr_tex") for f in files), files)
before = {f: (work / f).read_bytes() for f in listing() if (work / f).is_file()}
texture = next(f for f in files if f.startswith("sep/brokkr_tex"))
(work / texture).write_bytes(b"precious")
r = act(filepath="sep/s2.gltf")
check("a taken texture name refuses", r["status"] == "failed" and Path(texture).name in r["message"], r["message"])
check("the taken texture is untouched", (work / texture).read_bytes() == b"precious")
check("the refused export leaves nothing", not any(f.startswith("sep/s2") for f in listing()) and not any(".brokkr-export" in f for f in listing()), listing())

r = act(filepath="fresh/deep/x.glb", selection=["Nope"])
check("refused selection makes no folder", r["status"] == "failed" and not (work / "fresh").exists(), r["message"])
orig = bpy.ops.export_scene.gltf
bt_target = t
class Boom:
    def __call__(self, *a, **k):
        Path(k["filepath"]).write_bytes(b"partial"); raise RuntimeError("died midway")
    def get_rna_type(self): return orig.get_rna_type()
import types as _t
t.bpy = _t.SimpleNamespace(**{k: getattr(bpy, k) for k in ("data", "app", "path", "context")})
t.bpy.ops = _t.SimpleNamespace(export_scene=_t.SimpleNamespace(gltf=Boom()), import_scene=bpy.ops.import_scene, render=bpy.ops.render)
r = act(filepath="fresh/deep/x.glb")
check("a failing exporter is a failed receipt", r["status"] == "failed", r["message"])
check("and leaves no partial file or new folder", not (work / "fresh").exists(), listing())
t.bpy = bpy
r = act(filepath="fresh/deep/x.glb")
check("the same name then exports", r["status"] == "accepted" and (work / "fresh" / "deep" / "x.glb").is_file(), r["message"])

import shutil
shutil.rmtree(work, ignore_errors=True); shutil.rmtree(scratch, ignore_errors=True)
json.dump(R, open(out, "w"), indent=1)
sys.exit(0 if all(c["ok"] for c in R["checks"]) else 1)
