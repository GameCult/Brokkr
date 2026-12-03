"""A flat face of any object standing in for a surface.Skin, so a mech built without shells lays its numerals and
emblems through surface.numeral / surface.emblem and the decal path (as massing.Face does for hard plates): the
marking is cut to the decal grid, set off the face, and reversed by surface.decal where the host's world matrix and
the frame together mirror, so it reads left to right on either side of the mech.

  Flat(host)                       the stand-in: frames are in the host's own frame, z out of the face
  numeral(host, frame, text, cap, mat)   surface.numeral on that face; `cap` is the capital's height in metres
"""
import math

from mathutils import Matrix

import surface


class Flat:
    def __init__(self, obj):
        self.obj, self.name, self.decals, self.count = obj, obj.name, [], 0

    def sub(self, frame, x, y, roll=0.0, z=0.0):
        return frame @ Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(roll), 4, "Z")


def numeral(host, frame, text, cap, mat="stencil", name=None):
    face = Flat(host)
    obj = surface.numeral(face, Matrix(frame), text, cap, mat)
    if name:
        obj.name = name
    return obj
