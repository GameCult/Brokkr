"""BASTION's body, second pass (sheet 36): the carapace as hard plates over a dark core, then its detail plating.
Runs inside Blender beside mechlib, massing and bastion_form.

  hull(host)             the mass: the core and every main plate of bastion_form.PLATES, each a faceted solid on the
                         corners of its faces (massing.corners, massing.hard), and the deck's collar. This is what
                         the volume stage shows against the silhouettes, before any detail.
  plating(plates, host)  the detail plating after the main split (massing.clad): a raised panel on each large
                         facet that faces out, split and stepped
  report(plates)         each plate's kind, corners and facets (the hard-plate counterpart of a cage report)"""
import math

import bpy
from mathutils import Matrix, Vector

import bastion_form as BF
import massing as MS
import mechlib as M

I4 = Matrix.Identity(4)
T = Matrix.Translation


def _face(f, sx=1):
    if f[0] == "at":
        return MS.plane(f[1], f[2])
    return MS.through(f[1], f[2], f[3], f[4])


def _points(plate):
    return MS.corners([_face(f) for f in plate["faces"]]) if "faces" in plate else [Vector(p) for p in plate["points"]]


def hull(host):
    """The carapace's mass. Returns ({name: object} of the armour plates, {name: object} of the dark core)."""
    plates, dark = {}, {}
    for group, out in ((BF.DARK, dark), (BF.PLATES, plates)):
        for name, plate, sided in group:
            pts = _points(plate)
            for sx in ((1, -1) if sided else (1,)):
                key = f"{name}.{'R' if sx > 0 else 'L'}" if sided else name
                out[key] = MS.hard(key, pts, host, plate["mat"], mirror=plate.get("mirror", False), bevel=plate["bevel"], sx=sx)
                out[key]["clad"] = bool(plate["clad"])
    g = M.Geo()
    g.lathe(T((0, 0, 0)) @ Matrix.Rotation(math.radians(22.5), 4, "Z"), BF.COLLAR, 8)
    collar = g.to_object("Hull.Collar", BF.P, host, 1.0)
    mod = collar.modifiers.new("Bevel", "BEVEL")
    mod.width, mod.segments, mod.limit_method, mod.angle_limit = 0.04, 1, "ANGLE", math.radians(12)
    collar["plate_kind"], collar["clad"] = "hard", True
    plates["Hull.Collar"] = collar
    g = M.Geo()
    g.lathe(I4, [(0, 7.2), (2.6, 7.2), (2.6, 7.56), (0, 7.56)], 48)
    dark["Core.deck"] = g.to_object("Core.deck", BF.CORE, host)
    return plates, dark


def outward(n, c):
    """A facet the detail plating takes: one that faces out of the hull, not down, not into a neighbour."""
    if n.z < -0.35:
        return False
    radial = Vector((c.x, c.y, 0.0))
    return n.z > 0.6 or (radial.length > 1.0 and n.dot(radial.normalized()) > 0.25)


def plating(plates, host):
    """Detail plating: one object of raised panels a plate (Hull.<plate>.panels), olive_light on olive and the other
    way round, so a panel reads against its plate; a bolt inside each panel corner (Hull.bolts). Returns
    {name: panels made}."""
    made, bolts = {}, M.Geo()
    for k, (name, obj) in enumerate(sorted(plates.items())):
        if not obj.get("clad"):
            continue
        g = M.Geo()
        n = MS.clad(obj, g, keep=outward, seed=k, bolts=bolts)
        if n:
            mat = BF.P2 if obj.data.materials[0] == M.MATS[BF.P] else BF.P
            o = g.to_object(f"{name}.panels", mat, host, 1.0)
            mod = o.modifiers.new("Bevel", "BEVEL")
            mod.width, mod.segments, mod.limit_method, mod.angle_limit = 0.012, 1, "ANGLE", math.radians(20)
            for p in o.data.polygons:
                p.use_smooth = False
            made[name] = n
    bolts.to_object("Hull.bolts", "gunmetal", host)
    return made


def report(plates):
    rows = {}
    for name, obj in sorted(plates.items()):
        rows[name] = {"kind": obj.get("plate_kind", "hard"), "corners": len(obj.data.vertices), "facets": len(obj.data.polygons)}
    return rows
