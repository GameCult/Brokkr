"""Write a run_intents recipe that renders a turntable of a .blend with Brokkr's own scene actions.

  python surfaces/blender/tools/turntable_recipe.py --blend ship.blend --output-dir renders --prefix ship_before \
      --radius 0.75 --requested-by nibu/hands > turntable.json

The subject is assumed centred on the origin (brokkr_mesh_polish.orient leaves it there); --radius is half the
length the frame must hold. Each view is an orthographic still from a camera on a circle at --elevation degrees,
so two recipes with the same numbers frame two files identically: a before and an after can be compared view
by view. --look lit adds a sun over a dim grey world; --look flat lights with a uniform white world alone, which
shows a base colour texture as it is stored, baked shadows included. renderStill never overwrites, so a
recipe runs once per prefix.
"""
from __future__ import annotations

import argparse
import json
import math
import sys


def camera_pose(azimuth_deg: float, elevation_deg: float, distance: float) -> tuple[list[float], list[float]]:
    """(location, XYZ Euler radians) of a camera on the circle that looks at the origin with +Z up. Azimuth 0
    looks along +Y from behind the subject's -Y end; it grows counter-clockwise seen from above."""
    azimuth, elevation = math.radians(azimuth_deg), math.radians(elevation_deg)
    x = distance * math.cos(elevation) * math.sin(azimuth)
    y = -distance * math.cos(elevation) * math.cos(azimuth)
    z = distance * math.sin(elevation)
    return [x, y, z], [math.pi / 2 - elevation, 0.0, azimuth]


def recipe(blend: str, output_dir: str, prefix: str, radius: float, views: int, elevation: float, size: int,
           engine: str, look: str, requested_by: str) -> dict:
    distance = radius * 6
    intents: list[dict] = [
        {"action": "setWorld", "color": [1, 1, 1] if look == "flat" else [0.5, 0.5, 0.5], "strength": 1.0 if look == "flat" else 0.4},
        {"action": "createObject", "objectType": "CAMERA", "name": "TurntableCamera"},
        {"action": "setCamera", "targetObjectName": "TurntableCamera", "cameraType": "ORTHO", "orthoScale": radius * 2.1,
         "clipStart": radius * 0.01, "clipEnd": radius * 20, "active": True},
    ]
    if look == "lit":
        intents += [
            {"action": "createObject", "objectType": "LIGHT", "lightType": "SUN", "name": "TurntableSun"},
            {"action": "setLight", "targetObjectName": "TurntableSun", "energy": 3.0, "color": [1, 1, 1]},
            {"action": "setObjectTransform", "targetObjectName": "TurntableSun", "rotationEuler": [math.radians(40), 0.0, math.radians(35)]},
        ]
    poses = [(360.0 * i / views, elevation) for i in range(views)] + [(0.0, 90.0), (0.0, -90.0)]
    names = [f"{round(a):03d}" for a, _ in poses[:views]] + ["top", "bottom"]
    for name, (azimuth, tilt) in zip(names, poses):
        location, rotation = camera_pose(azimuth, tilt, distance)
        intents.append({"action": "setObjectTransform", "targetObjectName": "TurntableCamera", "location": location, "rotationEuler": rotation})
        intents.append({"action": "renderStill", "outputPath": f"{prefix}_{look}_{name}.png", "engine": engine,
                        "resolutionX": size, "resolutionY": size, "cameraName": "TurntableCamera"})
    return {"requestedBy": requested_by, "outputDir": output_dir, "openBlend": blend, "intents": intents}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--blend", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--radius", type=float, required=True)
    parser.add_argument("--views", type=int, default=8)
    parser.add_argument("--elevation", type=float, default=25.0)
    parser.add_argument("--size", type=int, default=1024)
    parser.add_argument("--engine", default="BLENDER_EEVEE")
    parser.add_argument("--look", choices=("lit", "flat"), default="lit")
    parser.add_argument("--requested-by", required=True)
    a = parser.parse_args(argv)
    json.dump(recipe(a.blend, a.output_dir, a.prefix, a.radius, a.views, a.elevation, a.size, a.engine, a.look,
                     a.requested_by), sys.stdout, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
