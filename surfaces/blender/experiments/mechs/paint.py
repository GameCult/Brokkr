"""Field paint for the mech experiments: one Cycles node group, MechPaint, and the materials that set its inputs.

Render only, from geometry alone: no UVs, no bakes, no image textures, so it costs no texture memory. It needs
bpy and nothing else of this folder, so any track can drop it beside its build.

The hook, after a mech is built and before it is rendered:

    import paint; paint.apply("seraph")

apply(preset, ground=0.0, objects=None, scale=1.0, roles=None, glass="smoked", lens="lens", **overrides) swaps, by material name, every armour paint for
the preset's paint, every bare-metal material for its metal, every marking for its worn stencil, every glass for
a MechGlass (glass="smoked" on panes, lens="lens" on optics under `lens_below` metres across); it leaves rubber,
glows and pits alone; called again with another preset it repaints. Returns {old material name: new material}. `ground` is the world height of the
soles (mud and wet are measured from it); `scale` multiplies every noise frequency (a mech half as tall wants 2).
An override is any MechPaint input by its lower-case name with underscores, e.g. apply("mcr3", wear=1.4); it
reaches the armour and the markings, not the bare metal (material() tunes one role alone).

PRESETS            seraph (cleaner, warm drab: 30.webp), mcr3 (grey drab, middling wear: 25.webp),
                   breaker (dark, heavy wear, mud to the knee: 24.webp), paladin (27.webp), kestrel (29.webp).
material(name, role="armour", preset="seraph", **overrides)
                   one material of a preset: role is armour, metal, mark or hazard.
glass(name, preset="smoked", **overrides)
                   one MechGlass material. GLASS: smoked (a near-black canopy pane: RAPTOR, 38.webp), amber (a
                   dark amber dome: WYVERN, 35.webp), faceted (smoked, broken into panes by a dark lattice),
                   lens (a coated blue optic), lens_amber (a laser's or lamp's warm optic), visor_amber (an amber
                   visor lit from inside: STAG, 37.webp; Glow adds Glow Color to the emission).
shield(objects=None, lights=None)
                   light-links the glass out of the stage's area lights; only a glass with Reflect over 0 needs it.
mirrored(*matrices)
                   True where a chain of frames (4x4 or 3x3) reverses handedness: what a marking placed in it
                   must be flipped by to read left to right. surface.decal asks it of the plate and the frame.

Why glass is its own group, and why it does not mirror the scene. mechlib.stage_field lights a mech with three
square area lights, the key 5 scene radii across at 4 radii: half the sky over a canopy. A smooth dielectric
mirrors that key at Fresnel strength, and the key's radiance is many times the sky's, so any glossy pane turned
up or forward renders pale whatever its colour. Measured on WYVERN pass 2's canopy (wyvern.blend, 16 samples, mean
scene-linear radiance of the pane): 0.236 as built (roughness 0.3, coat 0.15); 0.061 with the key hidden from
glossy rays; 0.037 under the world alone; 0.406 with mechlib's own "glass" (roughness 0.04, coat 1). Transmission,
the light path and the missing interior play no part: the pane is opaque, and with its specular off it renders
(0.012, 0.005, 0.002) brown. So MechGlass keeps Cycles' specular off (Reflect 0) and paints its reflection as
emission, from the reflected ray alone: a horizon-bright overcast sky in banks, a dark ground, a small sun's glint, all at
Fresnel strength. It reads the same on any stage. Reflect over 0 brings Cycles' own reflections back
(the mech's frames in the pane); then call shield() once the stage's lights exist, or the pane goes pale again.
group()            the MechPaint node group (built once per file). Its layers, bottom up:
  base paint       Base Color, toned per plate by Object Info's Random and Geometry's Random Per Island (value,
                   and a little hue and saturation: Tone Variation), mottled by two world-space noises (Mottle).
  cover            a marking's own colour over the paint (Cover Color, Cover); Cover Wear opens it, by Alpha, to
                   the plate under the decal, in specks and in patches. Legibility (0 to 2) lifts the marking back
                   out of the film, streaks and dust laid over it, brightens it past 1 and closes part of the
                   wear; chips and mud still take it. 0 is the paint of the first pass, where a number under
                   breaker's grime could not be read at figure scale.
  cavity grime     Ambient Occlusion (4 samples, 0.45 m) darkens recesses, seams and the undersides of overhangs,
                   and a thin film lies in patches on open faces (Grime, Grime Color).
  streaks          noise stretched along world Z, on faces that stand upright, stronger where AO says something
                   hangs over them: dark runs and paler washed ones (Streaks).
  dust             pale dust on faces that look up (Dust).
  edge wear        the Bevel node's rounded normal leaves the true one near an edge; where the edge is exposed
                   (AO) and a noise passes a threshold, the paint is chipped to Chip Color with a ring of
                   Primer Color round it; scuffs on open faces (Wear).
  mud and wet      by height over Ground Z: wet darkening and gloss below Wet Top, mud thick below Mud Top and
                   in splashes to twice that (Mud, Wet).
Every noise reads the world position, so a pattern runs unbroken across neighbouring plates and under a decal;
that also means it swims if the mech moves: this is paint for stills.
"""
import bpy

GROUP = "MechPaint"

# name: (socket type, default). The order is the group's input order.
INPUTS = {
    "Base Color": ("NodeSocketColor", (0.05, 0.044, 0.032, 1.0)),
    "Roughness": ("NodeSocketFloat", 0.62),
    "Metallic": ("NodeSocketFloat", 0.0),
    "Tone Variation": ("NodeSocketFloat", 0.3),
    "Mottle": ("NodeSocketFloat", 1.0),
    "Cover Color": ("NodeSocketColor", (0.2, 0.19, 0.165, 1.0)),
    "Cover": ("NodeSocketFloat", 0.0),
    "Cover Wear": ("NodeSocketFloat", 0.5),
    "Legibility": ("NodeSocketFloat", 0.0),
    "Grime": ("NodeSocketFloat", 1.0),
    "Grime Color": ("NodeSocketColor", (0.02, 0.017, 0.013, 1.0)),
    "Streaks": ("NodeSocketFloat", 1.0),
    "Dust": ("NodeSocketFloat", 0.5),
    "Dust Color": ("NodeSocketColor", (0.17, 0.155, 0.125, 1.0)),
    "Wear": ("NodeSocketFloat", 1.0),
    "Chip Color": ("NodeSocketColor", (0.016, 0.015, 0.014, 1.0)),
    "Chip Metallic": ("NodeSocketFloat", 0.85),
    "Primer Color": ("NodeSocketColor", (0.1, 0.092, 0.074, 1.0)),
    "Mud": ("NodeSocketFloat", 1.0),
    "Mud Top": ("NodeSocketFloat", 1.4),
    "Mud Color": ("NodeSocketColor", (0.026, 0.019, 0.013, 1.0)),
    "Wet": ("NodeSocketFloat", 0.6),
    "Wet Top": ("NodeSocketFloat", 3.0),
    "Ground Z": ("NodeSocketFloat", 0.0),
    "Scale": ("NodeSocketFloat", 1.0),
}
OUTPUTS = {"Color": "NodeSocketColor", "Metallic": "NodeSocketFloat", "Roughness": "NodeSocketFloat", "Normal": "NodeSocketVector", "Alpha": "NodeSocketFloat"}

_METAL = {"base_color": (0.03, 0.03, 0.03), "metallic": 0.75, "roughness": 0.5, "tone_variation": 0.3, "chip_color": (0.11, 0.11, 0.11), "chip_metallic": 1.0, "primer_color": (0.03, 0.03, 0.03),
          "dust": 0.8, "grime": 1.2}
PRESETS = {
    # SERAPH, 30.webp: a warm grey drab, the cleanest of the sheets; small chips, light streaks, mud on the feet only.
    "seraph": {"armour": {"base_color": (0.066, 0.056, 0.038), "wear": 0.85, "grime": 0.8, "streaks": 0.8, "dust": 0.6, "mud": 0.8, "mud_top": 1.2, "wet_top": 2.0},
               "metal": {**_METAL, "wear": 0.6, "mud": 0.8, "mud_top": 1.2},
               "mark": {"cover_color": (0.3, 0.29, 0.25), "cover_wear": 0.5, "legibility": 0.8}},
    # MCR-3, 25.webp: greyer and darker, every plate chipped along its edges, streaked, dirty to the shin.
    "mcr3": {"armour": {"base_color": (0.048, 0.044, 0.034), "wear": 1.0, "grime": 1.0, "streaks": 1.0, "dust": 0.45, "mud": 1.0, "mud_top": 1.4, "wet_top": 2.4, "tone_variation": 0.32},
             "metal": {**_METAL, "wear": 0.9},
             "mark": {"cover_color": (0.3, 0.29, 0.26), "cover_wear": 0.45, "legibility": 0.9}},
    # BREAKER, 24.webp: the same drab two stops down, the heaviest wear on any sheet, mud to the knee.
    "breaker": {"armour": {"base_color": (0.03, 0.028, 0.021), "wear": 1.5, "grime": 1.3, "streaks": 1.3, "dust": 0.35, "mud": 1.3, "mud_top": 2.2, "wet_top": 4.0, "tone_variation": 0.35,
                           "primer_color": (0.12, 0.11, 0.09)},
                "metal": {**_METAL, "wear": 1.3, "grime": 1.5, "mud": 1.3, "mud_top": 2.2},
                "mark": {"cover_color": (0.3, 0.285, 0.24), "cover_wear": 0.6, "legibility": 0.75}},
    # PALADIN, 27.webp: an olive greener than SERAPH's, middling wear.
    "paladin": {"armour": {"base_color": (0.05, 0.052, 0.033), "wear": 0.9, "grime": 0.9, "streaks": 0.9},
                "metal": {**_METAL, "wear": 0.8},
                "mark": {"cover_color": (0.3, 0.29, 0.25), "cover_wear": 0.5, "legibility": 0.8}},
    # KESTREL, 29.webp: a light grey-green scout paint, thin wear, long streaks.
    "kestrel": {"armour": {"base_color": (0.06, 0.062, 0.048), "wear": 0.8, "grime": 0.9, "streaks": 1.2, "mud_top": 1.0},
                "metal": {**_METAL, "wear": 0.7},
                "mark": {"cover_color": (0.3, 0.29, 0.25), "cover_wear": 0.5, "legibility": 0.8}},
}
ROLES = {
    "armour": {"khaki", "olive", "olive_light", "plate_olive", "plate_white", "plate_grey", "plate_sand", "drab", "drab_fit", "drab_dark", "drab_dark_fit"},
    "metal": {"gunmetal", "frame", "machine", "structure", "plate_dark"},
    "mark": {"stencil", "marking", "marking_fresh"},
    "hazard": {"hazard", "accent_yellow"},
    "glass": {"glass", "canopy", "wyvern_canopy", "optic"},
}
HAZARD = {"cover_color": (0.32, 0.2, 0.025), "cover_wear": 0.7, "legibility": 0.5}


class _Net:
    """Node wiring shorthand: a value is a socket or a constant."""

    def __init__(self, tree):
        self.tree, self.nodes, self.links = tree, tree.nodes, tree.links

    def put(self, socket, value):
        if value is None:
            return
        if hasattr(value, "is_linked"):
            self.links.new(value, socket)
        elif isinstance(value, (int, float)):
            socket.default_value = float(value)
        else:
            socket.default_value = tuple(value) if len(value) == len(socket.default_value) else (*value, 1.0)

    def math(self, op, a, b=None, c=None, clamp=False):
        node = self.nodes.new("ShaderNodeMath")
        node.operation, node.use_clamp = op, clamp
        for socket, value in zip(node.inputs, (a, b, c)):
            self.put(socket, value)
        return node.outputs[0]

    def mul(self, *values, clamp=False):
        out = values[0]
        for v in values[1:]:
            out = self.math("MULTIPLY", out, v, clamp=clamp)
        return out

    def ramp(self, value, lo, hi, to=(0.0, 1.0)):
        """lo maps to to[0], hi to to[1], clamped; lo may exceed hi. lo and hi may be sockets."""
        node = self.nodes.new("ShaderNodeMapRange")
        for socket, v in zip(node.inputs, (value, lo, hi, to[0], to[1])):
            self.put(socket, v)
        return node.outputs[0]

    def mix(self, a, b, fac, blend="MIX"):
        node = self.nodes.new("ShaderNodeMix")
        node.data_type, node.blend_type = "RGBA", blend
        self.put(node.inputs[0], fac)
        self.put(node.inputs[6], a)
        self.put(node.inputs[7], b)
        return node.outputs[2]

    def vec(self, op, a, b=None, scale=None):
        node = self.nodes.new("ShaderNodeVectorMath")
        node.operation = op
        self.put(node.inputs[0], a)
        self.put(node.inputs[1], b)
        self.put(node.inputs[3], scale)
        return node.outputs["Value" if op == "DOT_PRODUCT" else "Vector"]

    def noise(self, vector, scale, detail=4.0, rough=0.55, distortion=0.0):
        node = self.nodes.new("ShaderNodeTexNoise")
        node.inputs["Scale"].default_value, node.inputs["Detail"].default_value = scale, detail
        node.inputs["Roughness"].default_value, node.inputs["Distortion"].default_value = rough, distortion
        self.links.new(vector, node.inputs["Vector"])
        return node.outputs[0]


def _current(name, inputs):
    """The file's node group of this name if its inputs are this module's, else a new, empty one: a .blend painted
    by an older paint.py keeps its group under <name>.old, for whatever still uses it."""
    old = bpy.data.node_groups.get(name)
    if old and [i.name for i in old.interface.items_tree if i.item_type == "SOCKET" and i.in_out == "INPUT"] == list(inputs):
        return old
    if old:
        old.name = name + ".old"
    return bpy.data.node_groups.new(name, "ShaderNodeTree")


def group():
    """The MechPaint node group; built on first call, then the one in the file."""
    tree = _current(GROUP, INPUTS)
    if tree.nodes:
        return tree
    for name, (kind, default) in INPUTS.items():
        s = tree.interface.new_socket(name, in_out="INPUT", socket_type=kind)
        s.default_value = default
    for name, kind in OUTPUTS.items():
        tree.interface.new_socket(name, in_out="OUTPUT", socket_type=kind)
    n = _Net(tree)
    gin, gout = tree.nodes.new("NodeGroupInput"), tree.nodes.new("NodeGroupOutput")
    G = gin.outputs
    geo, info = tree.nodes.new("ShaderNodeNewGeometry"), tree.nodes.new("ShaderNodeObjectInfo")
    pos = n.vec("SCALE", geo.outputs["Position"], scale=G["Scale"])
    xyz = tree.nodes.new("ShaderNodeSeparateXYZ")
    tree.links.new(geo.outputs["Position"], xyz.inputs[0])
    nrm = tree.nodes.new("ShaderNodeSeparateXYZ")
    tree.links.new(geo.outputs["Normal"], nrm.inputs[0])
    up = nrm.outputs["Z"]
    height = n.math("SUBTRACT", xyz.outputs["Z"], G["Ground Z"])

    # base paint: one tone per plate, mottled
    rand = n.math("FRACT", n.math("ADD", info.outputs["Random"], n.math("MULTIPLY", geo.outputs["Random Per Island"], 0.7)))
    rand2 = n.math("FRACT", n.math("MULTIPLY_ADD", rand, 7.31, 0.37))
    hsv = tree.nodes.new("ShaderNodeHueSaturation")
    tree.links.new(G["Base Color"], hsv.inputs["Color"])
    n.put(hsv.inputs["Hue"], n.math("MULTIPLY_ADD", n.math("SUBTRACT", rand2, 0.5), n.math("MULTIPLY", G["Tone Variation"], 0.2), 0.5))
    n.put(hsv.inputs["Saturation"], n.math("MULTIPLY_ADD", n.math("SUBTRACT", rand2, 0.5), G["Tone Variation"], 1.0))
    n.put(hsv.inputs["Value"], n.math("MULTIPLY_ADD", n.math("MULTIPLY_ADD", rand, 2.0, -1.0), G["Tone Variation"], 1.0))
    blotch, speck = n.noise(pos, 0.9, 5.0, 0.6), n.noise(pos, 28.0, 3.0, 0.6)
    shade = n.math("ADD", n.math("ADD", n.ramp(blotch, 0.3, 0.7, (-0.3, 0.3)), n.ramp(speck, 0.3, 0.7, (-0.2, 0.2))), n.ramp(n.noise(pos, 6.0, 5.0, 0.7), 0.3, 0.7, (-0.22, 0.22)))
    col = n.vec("SCALE", hsv.outputs["Color"], scale=n.math("MULTIPLY_ADD", shade, G["Mottle"], 1.0))
    # a marking's own colour over it, worn through by Alpha
    cover = n.vec("SCALE", G["Cover Color"], scale=n.ramp(n.noise(pos, 7.0, 4.0), 0.3, 0.7, (0.6, 1.05)))
    col = n.mix(col, cover, G["Cover"])
    fine_lo, patch_lo = n.ramp(G["Cover Wear"], 0.0, 1.0, (0.7, 0.46)), n.ramp(G["Cover Wear"], 0.0, 1.0, (0.82, 0.46))
    gone = n.math("MAXIMUM", n.ramp(n.noise(pos, 38.0, 3.0, 0.6, 1.2), fine_lo, n.math("ADD", fine_lo, 0.03)), n.ramp(n.noise(pos, 4.5, 5.0), patch_lo, n.math("ADD", patch_lo, 0.05)))
    alpha = n.math("SUBTRACT", 1.0, n.mul(gone, n.math("MINIMUM", G["Cover"], 1.0), n.ramp(G["Legibility"], 0.0, 2.0, (1.0, 0.3))), clamp=True)

    # cavity grime
    ao = tree.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples, ao.inputs["Distance"].default_value = 4, 0.45
    occ = ao.outputs["AO"]
    cavity = n.mul(n.ramp(occ, 0.93, 0.5), n.ramp(n.noise(pos, 5.0, 6.0, 0.7), 0.3, 0.6, (0.5, 1.0)), G["Grime"], clamp=True)
    film = n.mul(n.ramp(n.noise(pos, 2.3, 7.0, 0.7), 0.5, 0.68), 0.5, G["Grime"])
    grime = n.math("MAXIMUM", cavity, film)
    col = n.mix(col, G["Grime Color"], n.math("MINIMUM", grime, 0.85))

    # streaks down the upright faces
    stretch = n.vec("MULTIPLY", pos, (13.0, 13.0, 0.5))
    upright = n.ramp(n.math("ABSOLUTE", up), 0.8, 0.35)
    under = n.ramp(occ, 0.98, 0.7, (0.45, 1.0))
    broken = n.ramp(n.noise(pos, 1.4, 3.0), 0.35, 0.55, (0.15, 1.0))
    dark_run = n.mul(n.ramp(n.noise(stretch, 1.0, 3.0, 0.5), 0.5, 0.66), upright, under, broken, G["Streaks"], clamp=True)
    pale_run = n.mul(n.ramp(n.noise(n.vec("ADD", stretch, (31.0, 17.0, 5.0)), 1.0, 2.0, 0.5), 0.6, 0.74), upright, 0.32, G["Streaks"], clamp=True)
    col = n.mix(col, G["Dust Color"], pale_run)
    col = n.mix(col, G["Grime Color"], n.math("MULTIPLY", dark_run, 0.85))

    # dust on what looks up
    dust = n.mul(n.ramp(up, 0.45, 0.95), n.ramp(n.noise(pos, 3.0, 6.0, 0.7), 0.25, 0.7, (0.25, 1.0)), G["Dust"], 0.6, clamp=True)
    col = n.mix(col, G["Dust Color"], dust)
    # legibility: the marking's paint lifted back out of the film, streaks and dust; chips and mud below still take it
    col = n.mix(col, n.vec("SCALE", cover, scale=n.ramp(G["Legibility"], 1.0, 2.0, (1.0, 1.7))), n.mul(G["Cover"], G["Legibility"], clamp=True))

    # edge wear: chips to metal with a primer ring, scuffs on open faces
    bevel = tree.nodes.new("ShaderNodeBevel")
    bevel.samples, bevel.inputs["Radius"].default_value = 4, 0.14
    edge = n.ramp(n.vec("DOT_PRODUCT", bevel.outputs["Normal"], geo.outputs["Normal"]), 0.9995, 0.98)
    exposed = n.ramp(occ, 0.45, 0.85)
    chip_noise = n.math("ADD", n.ramp(n.noise(pos, 5.0, 7.0, 0.72), 0.3, 0.7, (0.0, 0.6)), n.ramp(n.noise(pos, 45.0, 2.0), 0.3, 0.7, (-0.05, 0.05)))  # 0 to 0.6, about evenly
    level = n.math("ADD", chip_noise, n.mul(edge, exposed, G["Wear"], 0.5))
    scuff = n.mul(n.ramp(n.noise(pos, 4.0, 9.0, 0.82), 0.66, 0.69), n.ramp(G["Wear"], 0.0, 1.5, (0.0, 1.0)))
    metal = n.math("MAXIMUM", n.ramp(level, 0.74, 0.77), n.math("MULTIPLY", scuff, 0.85))
    primer = n.math("MAXIMUM", n.ramp(level, 0.7, 0.73), scuff)
    col = n.mix(col, G["Primer Color"], n.math("MULTIPLY", primer, 0.75))
    col = n.mix(col, G["Chip Color"], metal)

    # wet, then mud, from the ground up
    wet = n.mul(n.ramp(height, G["Wet Top"], 0.0), G["Wet"], clamp=True)
    col = n.vec("SCALE", col, scale=n.math("MULTIPLY_ADD", wet, -0.5, 1.0))
    mud_noise = n.noise(pos, 3.2, 7.0, 0.7)
    thick = n.mul(n.ramp(height, G["Mud Top"], 0.0), n.ramp(mud_noise, 0.35, 0.62, (0.1, 1.5)), n.ramp(occ, 0.95, 0.5, (0.7, 1.6)), G["Mud"])
    splash = n.mul(n.ramp(n.noise(pos, 11.0, 4.0, 0.6), 0.62, 0.66), n.ramp(height, n.math("MULTIPLY", G["Mud Top"], 2.2), n.math("MULTIPLY", G["Mud Top"], 0.4)), G["Mud"], 0.85)
    mud = n.math("MAXIMUM", n.ramp(thick, 0.2, 0.5), splash, clamp=True)
    col = n.mix(col, n.vec("SCALE", G["Mud Color"], scale=n.ramp(mud_noise, 0.3, 0.7, (0.7, 1.3))), mud)

    tree.links.new(col, gout.inputs["Color"])
    tree.links.new(n.mul(n.math("MAXIMUM", G["Metallic"], n.math("MULTIPLY", metal, G["Chip Metallic"])), n.math("SUBTRACT", 1.0, mud), n.math("SUBTRACT", 1.0, n.math("MULTIPLY", grime, 0.7))), gout.inputs["Metallic"])
    rough = n.math("ADD", G["Roughness"], n.math("ADD", n.math("MULTIPLY", grime, 0.25), n.math("MULTIPLY", metal, -0.22)))
    rough = n.math("ADD", rough, n.math("MULTIPLY", wet, -0.12))
    rough = n.math("ADD", rough, n.math("MULTIPLY", mud, 0.12), clamp=True)
    tree.links.new(rough, gout.inputs["Roughness"])
    bump = tree.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = 0.35, 0.006
    relief = n.math("ADD", n.math("MULTIPLY", speck, 0.25), n.math("ADD", n.math("MULTIPLY", metal, -1.0), n.mul(mud, mud_noise, 3.0)))
    tree.links.new(relief, bump.inputs["Height"])
    tree.links.new(bump.outputs["Normal"], gout.inputs["Normal"])
    tree.links.new(alpha, gout.inputs["Alpha"])
    return tree


GLASS_GROUP = "MechGlass"
GLASS_INPUTS = {
    "Tint": ("NodeSocketColor", (0.006, 0.007, 0.008, 1.0)),            # the pane's own colour, seen where nothing shows through
    "Interior": ("NodeSocketFloat", 0.5),                                # how much of Interior Color shows where the eye looks straight in
    "Interior Color": ("NodeSocketColor", (0.01, 0.011, 0.012, 1.0)),
    "Roughness": ("NodeSocketFloat", 0.04),
    "Reflect": ("NodeSocketFloat", 0.0),                                 # Cycles' own specular, 1 a plain dielectric: see shield()
    "Sky": ("NodeSocketFloat", 2.2),                                     # 1 is the physical reflection of the sky; the sheets paint it stronger
    "Sky Color": ("NodeSocketColor", (0.58, 0.61, 0.67, 1.0)),          # stage_field's world: (0.5, 0.53, 0.58) at 1.15
    "Clouds": ("NodeSocketFloat", 1.0),                                  # the reflected sky broken into banks, so a reflection has a shape
    "Ground Color": ("NodeSocketColor", (0.06, 0.055, 0.05, 1.0)),
    "Glint": ("NodeSocketFloat", 1.0),
    "Glint Direction": ("NodeSocketVector", (0.35, 0.5, 0.8)),           # toward the sun, in the world: high over the mech's front left, where the hero views stand
    "Glint Size": ("NodeSocketFloat", 0.006),                            # 1 - cos of the sun's half angle: 0.006 is 6 degrees
    "Facets": ("NodeSocketFloat", 0.0),                                  # panes a metre; 0 is one pane
    "Facet Tilt": ("NodeSocketFloat", 0.1),
    "Mullion": ("NodeSocketFloat", 0.02),                                # the lattice bar's width, metres
    "Mullion Color": ("NodeSocketColor", (0.003, 0.003, 0.003, 1.0)),
    "Dirt": ("NodeSocketFloat", 1.0),
    "Dirt Color": ("NodeSocketColor", (0.03, 0.028, 0.023, 1.0)),
    "Scale": ("NodeSocketFloat", 1.0),
    "Glow": ("NodeSocketFloat", 0.0),                                    # a lit display or cockpit behind the pane: Glow Color added to the emission, strongest square on
    "Glow Color": ("NodeSocketColor", (1.0, 0.42, 0.06, 1.0)),
}
GLASS_OUTPUTS = {"Color": "NodeSocketColor", "Roughness": "NodeSocketFloat", "Specular": "NodeSocketFloat", "Normal": "NodeSocketVector", "Emission": "NodeSocketColor"}
_LENS = {"roughness": 0.02, "interior": 1.0, "dirt": 0.5}
GLASS = {
    # RAPTOR, 38.webp, RECESSED COCKPIT: near-black panes in an armour lattice, a pale sky low on each, no interior.
    "smoked": {},
    # WYVERN, 35.webp, COCKPIT & SENSOR CANOPY: a dark amber dome, the amber showing where the eye looks in.
    "amber": {"tint": (0.006, 0.0025, 0.001), "interior": 1.0, "interior_color": (0.02, 0.0062, 0.0012)},
    # one blown pane read as a lattice of flat ones: for a canopy built as a single dome with no frames of its own.
    "faceted": {"facets": 3.5, "facet_tilt": 0.12, "mullion": 0.022},
    # a coated optic: a blue-violet depth, a cold reflection (WYVERN's projector and helmet sensor; RAPTOR's emitters).
    "lens": {**_LENS, "tint": (0.004, 0.005, 0.012), "interior_color": (0.0015, 0.005, 0.022), "sky_color": (0.3, 0.45, 0.95), "sky": 1.2},
    "lens_amber": {**_LENS, "tint": (0.012, 0.005, 0.002), "interior_color": (0.02, 0.0055, 0.0008), "sky_color": (0.95, 0.6, 0.3), "sky": 1.2},
    # STAG, 37.webp, RECESSED COCKPIT: the amber visor under the brow, lit from inside, its glow reading in the brow's shadow.
    # Glow 2.2 rendered the visor a flat pale-orange slab at figure scale (pass 4's first hero); 0.7 keeps it amber glass.
    "visor_amber": {"tint": (0.012, 0.004, 0.0005), "interior": 1.0, "interior_color": (0.06, 0.018, 0.002), "glow": 0.7, "glow_color": (1.0, 0.36, 0.03), "sky": 1.0},
}


def glass_group():
    """The MechGlass node group; built on first call, then the one in the file. See the module header for why its
    reflection is painted. Its layers: the pane (Tint, Interior Color where the view is square to it, broken by a
    slow noise); facets (a Voronoi lattice in the object's frame: each cell's normal tilted its own way, a bar of
    Mullion Color on the cell borders); dirt (Ambient Occlusion puts it in the corners a frame makes, a noise on
    what looks up); the painted reflection (sky above the reflected horizon, brightest at it and broken into banks by Clouds; ground below; a
    sun's disc and halo about Glint Direction), at Fresnel strength for IOR 1.5, dimmed by the dirt."""
    tree = _current(GLASS_GROUP, GLASS_INPUTS)
    if tree.nodes:
        return tree
    for name, (kind, default) in GLASS_INPUTS.items():
        tree.interface.new_socket(name, in_out="INPUT", socket_type=kind).default_value = default
    for name, kind in GLASS_OUTPUTS.items():
        tree.interface.new_socket(name, in_out="OUTPUT", socket_type=kind)
    n = _Net(tree)
    gin, gout = tree.nodes.new("NodeGroupInput"), tree.nodes.new("NodeGroupOutput")
    G = gin.outputs
    geo, coords = tree.nodes.new("ShaderNodeNewGeometry"), tree.nodes.new("ShaderNodeTexCoord")
    own = n.vec("SCALE", coords.outputs["Object"], scale=G["Scale"])

    def z_of(vector):
        node = tree.nodes.new("ShaderNodeSeparateXYZ")
        tree.links.new(vector, node.inputs[0])
        return node.outputs["Z"]

    # facets: a tilt a cell, a bar on the borders
    on = n.ramp(G["Facets"], 0.0, 0.01)
    cells = n.vec("SCALE", own, scale=G["Facets"])
    lattice = {}
    for feature in ("F1", "DISTANCE_TO_EDGE"):
        node = tree.nodes.new("ShaderNodeTexVoronoi")
        node.voronoi_dimensions, node.feature = "3D", feature
        node.inputs["Scale"].default_value, node.inputs["Randomness"].default_value = 1.0, 0.75
        tree.links.new(cells, node.inputs["Vector"])
        lattice[feature] = node
    tilt = n.vec("SCALE", n.vec("SUBTRACT", lattice["F1"].outputs["Color"], (0.5, 0.5, 0.5)), scale=n.mul(G["Facet Tilt"], on, 2.0))
    normal = n.vec("NORMALIZE", n.vec("ADD", geo.outputs["Normal"], tilt))
    half = n.mul(G["Mullion"], G["Facets"], 0.5)
    bar = n.mul(n.ramp(lattice["DISTANCE_TO_EDGE"].outputs["Distance"], n.math("MULTIPLY_ADD", half, 1.25, 0.002), half), on)

    # dirt: in the corners a frame makes, and on what looks up
    ao = tree.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples, ao.inputs["Distance"].default_value = 4, 0.22
    patchy = n.ramp(n.noise(own, 6.0, 5.0, 0.7), 0.3, 0.65, (0.35, 1.0))
    corner = n.mul(n.ramp(ao.outputs["AO"], 0.9, 0.45), patchy)
    settled = n.mul(n.ramp(z_of(geo.outputs["Normal"]), 0.35, 0.95), n.ramp(n.noise(own, 2.2, 6.0, 0.7), 0.35, 0.7, (0.05, 0.45)))
    dirt = n.mul(n.math("MAXIMUM", corner, settled), G["Dirt"], clamp=True)

    # the pane: its tint, the interior's colour where the eye looks straight in
    facing = tree.nodes.new("ShaderNodeLayerWeight")
    facing.inputs["Blend"].default_value = 0.5
    tree.links.new(normal, facing.inputs["Normal"])
    square = n.math("POWER", n.math("SUBTRACT", 1.0, facing.outputs["Facing"], clamp=True), 3.0)
    inside = n.mul(square, G["Interior"], n.ramp(n.noise(own, 2.6, 3.0, 0.5), 0.3, 0.7, (0.35, 1.0)), clamp=True)
    col = n.mix(G["Tint"], G["Interior Color"], inside)
    col = n.mix(col, G["Mullion Color"], bar)
    col = n.mix(col, G["Dirt Color"], n.math("MULTIPLY", dirt, 0.8))

    # the painted reflection, from the reflected ray
    ray = n.vec("REFLECT", n.vec("SCALE", geo.outputs["Incoming"], scale=-1.0), normal)
    rz = z_of(ray)
    banks = n.noise(n.vec("MULTIPLY", ray, (1.6, 1.6, 4.0)), 1.0, 3.0, 0.55, 0.6)
    banks = n.math("MULTIPLY_ADD", n.math("SUBTRACT", n.ramp(banks, 0.4, 0.62, (0.3, 1.45)), 1.0), G["Clouds"], 1.0)
    sky = n.vec("SCALE", G["Sky Color"], scale=n.mul(n.ramp(rz, -0.06, 0.04), n.ramp(rz, 0.0, 0.75, (1.25, 0.4)), banks, G["Sky"]))
    env = n.mix(n.vec("SCALE", G["Ground Color"], scale=G["Sky"]), sky, n.ramp(rz, -0.06, 0.04))
    toward = n.vec("DOT_PRODUCT", ray, n.vec("NORMALIZE", G["Glint Direction"]))
    edge = n.math("SUBTRACT", 1.0, G["Glint Size"])
    disc = n.math("POWER", n.ramp(toward, n.math("MULTIPLY_ADD", G["Glint Size"], -3.0, edge), 1.0), 3.0)
    halo = n.math("POWER", n.ramp(toward, 0.6, 1.0), 10.0)
    sun = n.mul(n.math("ADD", n.math("MULTIPLY", disc, 7.0), n.math("MULTIPLY", halo, 0.4)), G["Glint"])
    env = n.vec("ADD", env, n.vec("SCALE", (1.0, 0.96, 0.9), scale=sun))
    fresnel = tree.nodes.new("ShaderNodeFresnel")
    fresnel.inputs["IOR"].default_value = 1.5
    tree.links.new(normal, fresnel.inputs["Normal"])
    clear = n.mul(n.math("SUBTRACT", 1.0, n.math("MULTIPLY", dirt, 0.6)), n.math("SUBTRACT", 1.0, bar))
    painted = n.vec("SCALE", env, scale=n.mul(fresnel.outputs[0], clear, n.math("SUBTRACT", 1.0, G["Reflect"], clamp=True)))

    tree.links.new(col, gout.inputs["Color"])
    tree.links.new(n.math("ADD", G["Roughness"], n.math("MAXIMUM", n.math("MULTIPLY", dirt, 0.55), n.math("MULTIPLY", bar, 0.5)), clamp=True), gout.inputs["Roughness"])
    tree.links.new(n.mul(G["Reflect"], 0.5, n.math("SUBTRACT", 1.0, n.math("MULTIPLY", dirt, 0.6))), gout.inputs["Specular"])
    tree.links.new(normal, gout.inputs["Normal"])
    glow = n.vec("SCALE", G["Glow Color"], scale=n.mul(G["Glow"], n.math("ADD", 0.45, n.math("MULTIPLY", square, 0.55)), n.math("SUBTRACT", 1.0, n.math("MULTIPLY", dirt, 0.5))))
    tree.links.new(n.vec("ADD", painted, glow), gout.inputs["Emission"])
    return tree


def glass(name, preset="smoked", **overrides):
    """One MechGlass material: GLASS[preset], then `overrides` (MechGlass inputs, lower case with underscores)."""
    values = {**GLASS[preset], **overrides}
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out, bsdf, grp = nodes.new("ShaderNodeOutputMaterial"), nodes.new("ShaderNodeBsdfPrincipled"), nodes.new("ShaderNodeGroup")
    grp.node_tree = glass_group()
    for key, value in values.items():
        socket = grp.inputs[_input_name(key, GLASS_INPUTS)]
        socket.default_value = value if isinstance(value, (int, float)) or len(value) == len(socket.default_value) else (*value, 1.0)
    for a, b in (("Color", "Base Color"), ("Roughness", "Roughness"), ("Specular", "Specular IOR Level"), ("Normal", "Normal"), ("Emission", "Emission Color")):
        links.new(grp.outputs[a], bsdf.inputs[b])
    bsdf.inputs["Emission Strength"].default_value = 1.0
    links.new(bsdf.outputs[0], out.inputs[0])
    tint = values.get("tint", GLASS_INPUTS["Tint"][1])
    mat.diffuse_color = (*tint[:3], 1.0)
    mat["paint_role"], mat["paint_glass"] = "glass", preset
    return mat


_make_glass = glass     # apply() has a parameter of that name


def shield(objects=None, lights=None):
    """Light-link glass out of the stage's softboxes, so a pane with Reflect over 0 mirrors the world and the mech
    and not a key light half the sky across (the module header has the measurement). objects: default every
    object whose only material is a MechGlass; lights: default every area light in the scene. Call it after the
    stage's lights exist; call it again after adding glass. Returns the objects shielded. An object that also
    carries another material is left alone and named: linking is per object, and its paint needs the lights."""
    scene = bpy.context.scene
    lights = lights or [o for o in scene.objects if o.type == "LIGHT" and o.data.type == "AREA"]
    if objects is None:
        objects = [o for o in scene.objects if o.type == "MESH" and any(s.material and s.material.get("paint_role") == "glass" for s in o.material_slots)]
    mixed = [o.name for o in objects if any(not s.material or s.material.get("paint_role") != "glass" for s in o.material_slots)]
    if mixed:
        print("SHIELD left alone, glass beside another material:", ", ".join(mixed), flush=True)
    objects = [o for o in objects if o.name not in mixed]
    group_ = bpy.data.collections.get("paint.shielded") or bpy.data.collections.new("paint.shielded")
    for obj in list(group_.objects):
        group_.objects.unlink(obj)
    for obj in objects:
        group_.objects.link(obj)
    for entry in group_.collection_objects:
        entry.light_linking.link_state = "EXCLUDE"
    for light in lights:
        light.light_linking.receiver_collection = group_ if objects else None
    return objects


def mirrored(*matrices):
    """True where the product of these frames (4x4 or 3x3, outermost first) reverses handedness: a reflection in
    the object's world matrix, in a Build's to_host, or in a frame written for the other side. A marking laid in
    such a chain reads right to left until its own x is reversed; surface.decal does that."""
    sign = 1.0
    for m in matrices:
        sign *= (m.to_3x3() if len(m) == 4 else m).determinant()
    return sign < 0.0


def _input_name(key, table=None):
    table = INPUTS if table is None else table
    for name in table:
        if name.lower().replace(" ", "_") == key:
            return name
    raise KeyError(f"no input {key!r}; there are " + ", ".join(k.lower().replace(" ", "_") for k in table))


def material(name, role="armour", preset="seraph", **overrides):
    """One MechPaint material: the preset's values for `role` (armour, metal, mark, hazard), then `overrides`."""
    p = PRESETS[preset]
    values = dict(p["armour"])
    if role == "metal":
        values = {**{k: v for k, v in values.items() if k in ("mud", "mud_top", "wet_top", "streaks")}, **p["metal"]}
    elif role in ("mark", "hazard"):
        values.update({"cover": 1.0, **(HAZARD if role == "hazard" else p["mark"])})
    values.update(overrides)
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out, bsdf, grp = nodes.new("ShaderNodeOutputMaterial"), nodes.new("ShaderNodeBsdfPrincipled"), nodes.new("ShaderNodeGroup")
    grp.node_tree = group()
    for key, value in values.items():
        socket = grp.inputs[_input_name(key)]
        socket.default_value = value if isinstance(value, (int, float)) else (*value, 1.0)
    for a, b in (("Color", "Base Color"), ("Metallic", "Metallic"), ("Roughness", "Roughness"), ("Normal", "Normal")) + ((("Alpha", "Alpha"),) if role in ("mark", "hazard") else ()):
        links.new(grp.outputs[a], bsdf.inputs[b])
    bsdf.inputs["Specular IOR Level"].default_value = 0.35   # a matt paint under a bright sky: the default sheen greys every dark plate
    links.new(bsdf.outputs[0], out.inputs[0])
    key = "cover_color" if role in ("mark", "hazard") else "base_color"
    base = values.get(key, INPUTS[_input_name(key)][1])
    mat.diffuse_color = (*base[:3], 1.0)
    mat["paint_role"] = role
    return mat


def apply(preset="seraph", ground=0.0, objects=None, scale=1.0, roles=None, glass="smoked", lens="lens", lens_below=0.3, **overrides):
    """Repaint a built mech: see the module header. `roles` adds or moves material names, {name: role}; a role of
    None leaves that material alone. glass, lens: the GLASS preset (or a dict of MechGlass inputs, over "smoked"
    unless it names a "preset") for panes and for optics, an optic being a glass object under `lens_below` metres
    across at scale 1."""
    role_of = {name: role for role, names in ROLES.items() for name in names}
    role_of.update(roles or {})
    made, swapped = {}, {}
    for obj in objects or bpy.context.scene.objects:
        if obj.type not in {"MESH", "CURVE", "FONT"} or obj.get("stage"):
            continue
        for slot in obj.material_slots:
            role = slot.material and role_of.get(slot.material.name, slot.material.get("paint_role"))   # a painted mech can be repainted
            if not role:
                continue
            key = role
            if role == "glass":
                key = "lens" if max(obj.dimensions) * scale < lens_below else "pane"
            if key not in made:
                if role == "glass":
                    which = lens if key == "lens" else glass
                    made[key] = _make_glass(f"paint_glass_{key}", **({"preset": which} if isinstance(which, str) else which), scale=scale)
                else:
                    made[key] = material(f"paint_{preset}_{role}", role, preset, ground_z=ground, scale=scale, **({} if role == "metal" else overrides))
            swapped[slot.material.name] = made[key]
            slot.material = made[key]
    if any(m.get("paint_role") == "glass" and m.node_tree.nodes["Group"].inputs["Reflect"].default_value > 0 for m in made.values()):
        shield()
    return swapped
