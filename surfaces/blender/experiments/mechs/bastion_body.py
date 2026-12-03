"""BASTION's body, mass first (sheet 36): the hull as one closed free cage made a mass, its wells, its plates.
Runs inside Blender beside mechlib, massing and bastion_form."""
import math

import bpy
from mathutils import Matrix, Vector

import bastion_form as BF
import massing as MS
import mechlib as M

CORE = "gunmetal"
I4 = Matrix.Identity(4)


_CAGE = {}


def hull_cage():
    """The hull's cage, moved so its surface passes through bastion_form's points (massing.cage_through)."""
    if "hull" not in _CAGE:
        _CAGE["hull"] = MS.cage_through(BF.hull_sheet())
    return _CAGE["hull"]


def hull_mass(mat="khaki", levels=3):
    """The hull: carapace and belly, one closed volume from the minimal cage (bastion_form.hull_sheet)."""
    return MS.cage("Hull.mass", hull_cage(), I4, mat, levels=levels)
