"""What things are made of: a few materials that look touchable, in any colour."""

from __future__ import annotations

from typing import Any

import bpy


def rgb(colour: str) -> tuple[float, float, float, float]:
    """A #rrggbb colour as the light values Blender works in."""
    c = colour.lstrip("#")
    if len(c) == 3:
        c = "".join(x * 2 for x in c)
    parts = [int(c[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
    return (r, g, b, 1.0)


def mix(a: str, b: str, amount: float) -> str:
    """The colour part of the way from a to b."""
    one, two = a.lstrip("#"), b.lstrip("#")
    return "#" + "".join(
        f"{round(int(one[i : i + 2], 16) * (1 - amount) + int(two[i : i + 2], 16) * amount):02x}"
        for i in (0, 2, 4)
    )


# kind: roughness, sheen, coat, skin glow, bump size, bump height, metal
KINDS: dict[str, tuple[float, float, float, float, float, float, float]] = {
    "plain": (0.65, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
    "skin": (0.5, 0.08, 0.0, 0.22, 0.0, 0.0, 0.0),
    "cloth": (0.92, 0.35, 0.0, 0.0, 160.0, 0.12, 0.0),
    "knit": (0.95, 0.5, 0.0, 0.0, 0.0, 0.5, 0.0),
    "hair": (0.55, 0.15, 0.0, 0.0, 34.0, 0.25, 0.0),
    "plastic": (0.32, 0.0, 0.25, 0.0, 0.0, 0.0, 0.0),
    "gloss": (0.12, 0.0, 0.6, 0.0, 0.0, 0.0, 0.0),
    "wall": (0.92, 0.0, 0.0, 0.0, 60.0, 0.05, 0.0),
    "metal": (0.28, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0),
    "leaf": (0.45, 0.1, 0.1, 0.1, 18.0, 0.15, 0.0),
    "wood": (0.5, 0.0, 0.08, 0.0, 0.0, 0.1, 0.0),
    "planks": (0.42, 0.0, 0.1, 0.0, 0.0, 0.1, 0.0),
    "brick": (0.9, 0.0, 0.0, 0.0, 0.0, 0.3, 0.0),
    "ground": (0.95, 0.0, 0.0, 0.0, 40.0, 0.25, 0.0),
    "grass": (0.9, 0.3, 0.0, 0.0, 90.0, 0.8, 0.0),
    "water": (0.16, 0.0, 0.3, 0.0, 2.6, 0.9, 0.0),
    "rug": (0.98, 0.6, 0.0, 0.0, 220.0, 0.6, 0.0),
}

_made: dict[tuple[Any, ...], bpy.types.Material] = {}


def forget() -> None:
    _made.clear()


def flat() -> bool:
    """Whether this film is drawn the rough way: one colour a thing, no lamps, no patterns."""
    return bpy.context.scene.render.engine == "BLENDER_WORKBENCH"


def _start(name: str) -> tuple[bpy.types.Material, Any, Any, Any]:
    m = bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes = True
    tree = m.node_tree
    return m, tree.nodes, tree.links, tree.nodes["Principled BSDF"]


def paint(colour: str, kind: str = "plain", *, blush: float = 0.0) -> bpy.types.Material:
    key = (colour, kind, blush)
    if key in _made:
        return _made[key]
    rough, sheen, coat, glow, grain, height, metal = KINDS.get(kind, KINDS["plain"])
    m, nodes, links, b = _start(f"{kind} {colour}")
    base = rgb(colour)
    m.diffuse_color = base
    b.inputs["Base Color"].default_value = base
    b.inputs["Roughness"].default_value = rough
    b.inputs["Sheen Weight"].default_value = sheen
    b.inputs["Sheen Roughness"].default_value = 0.5
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = 0.15
    b.inputs["Metallic"].default_value = metal
    if glow:
        b.inputs["Subsurface Weight"].default_value = glow
        b.inputs["Subsurface Radius"].default_value = (0.07, 0.025, 0.015)
        b.inputs["Subsurface Scale"].default_value = 0.6
    place = nodes.new("ShaderNodeTexCoord")
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 0.01
    bump.inputs["Strength"].default_value = height
    if grain:
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = grain
        noise.inputs["Detail"].default_value = 2.0
        if kind == "hair":
            stretch = nodes.new("ShaderNodeMapping")
            stretch.inputs["Scale"].default_value = (1.0, 1.0, 0.12)
            links.new(place.outputs["Object"], stretch.inputs["Vector"])
            links.new(stretch.outputs["Vector"], noise.inputs["Vector"])
        else:
            links.new(place.outputs["Object"], noise.inputs["Vector"])
        links.new(noise.outputs[0], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], b.inputs["Normal"])
    if kind == "knit":
        wave = nodes.new("ShaderNodeTexWave")
        wave.wave_type = "BANDS"
        wave.bands_direction = "Y"
        wave.inputs["Scale"].default_value = 26.0
        wave.inputs["Distortion"].default_value = 0.6
        wave.inputs["Detail Scale"].default_value = 8.0
        links.new(place.outputs["UV"], wave.inputs["Vector"])
        links.new(wave.outputs[1], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], b.inputs["Normal"])
    if kind in ("wood", "planks", "brick"):
        _boards(kind, base, nodes, links, b, place, bump)
    if blush:
        _blush(base, blush, nodes, links, b, place)
    _made[key] = m
    return m


def _boards(
    kind: str, base: tuple[float, ...], nodes: Any, links: Any, b: Any, place: Any, bump: Any
) -> None:
    dark = tuple(c * 0.62 for c in base[:3]) + (1.0,)
    light = tuple(min(1.0, c * 1.22) for c in base[:3]) + (1.0,)
    grain = nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = 5.0
    grain.inputs["Detail"].default_value = 5.0
    stretch = nodes.new("ShaderNodeMapping")
    stretch.inputs["Scale"].default_value = (0.5, 6.0, 6.0) if kind != "planks" else (7.0, 0.5, 6.0)
    links.new(place.outputs["Object"], stretch.inputs["Vector"])
    links.new(stretch.outputs["Vector"], grain.inputs["Vector"])
    ramp = nodes.new("ShaderNodeMix")
    ramp.data_type = "RGBA"
    colours = [s for s in ramp.inputs if s.type == "RGBA"]
    result = next(s for s in ramp.outputs if s.type == "RGBA")
    links.new(grain.outputs[0], ramp.inputs[0])
    if kind == "wood":
        colours[0].default_value, colours[1].default_value = dark, light
        links.new(result, b.inputs["Base Color"])
        return
    wall = nodes.new("ShaderNodeTexBrick")
    lie = nodes.new("ShaderNodeMapping")
    lie.inputs["Rotation"].default_value = (0, 0, 1.5708) if kind == "planks" else (1.5708, 0, 0)
    links.new(place.outputs["Object"], lie.inputs["Vector"])
    links.new(lie.outputs["Vector"], wall.inputs["Vector"])
    wall.inputs["Scale"].default_value = 1.0
    wall.inputs["Brick Width"].default_value = 1.6 if kind == "planks" else 0.34
    wall.inputs["Row Height"].default_value = 0.2 if kind == "planks" else 0.12
    wall.inputs["Mortar Size"].default_value = 0.004 if kind == "planks" else 0.008
    wall.inputs["Color1"].default_value = base
    wall.inputs["Color2"].default_value = tuple(c * 0.8 for c in base[:3]) + (1.0,)
    wall.inputs["Mortar"].default_value = tuple(
        c * (0.35 if kind == "planks" else 1.25) for c in base[:3]
    ) + (1.0,)
    colours[0].default_value = (0.78, 0.78, 0.78, 1)
    colours[1].default_value = (1.2, 1.2, 1.2, 1)
    times = nodes.new("ShaderNodeMix")
    times.data_type, times.blend_type = "RGBA", "MULTIPLY"
    times.inputs[0].default_value = 1.0
    both = [s for s in times.inputs if s.type == "RGBA"]
    links.new(wall.outputs["Color"], both[0])
    links.new(result, both[1])
    links.new(next(s for s in times.outputs if s.type == "RGBA"), b.inputs["Base Color"])
    bump.invert = True
    links.new(wall.outputs[1], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], b.inputs["Normal"])


def _blush(base: tuple[float, ...], amount: float, nodes: Any, links: Any, b: Any, place: Any) -> None:
    """Warm cheeks and nose, fading out over the face."""
    warm = (min(1.0, base[0] * 1.12 + 0.04), base[1] * 0.42, base[2] * 0.42, 1.0)
    total = None
    for at, size in (((0.165, -0.21, -0.075), 0.095), ((-0.165, -0.21, -0.075), 0.095)):
        away = nodes.new("ShaderNodeVectorMath")
        away.operation = "DISTANCE"
        away.inputs[1].default_value = at
        links.new(place.outputs["Object"], away.inputs[0])
        near = nodes.new("ShaderNodeMapRange")
        near.interpolation_type = "SMOOTHSTEP"
        near.inputs["From Min"].default_value, near.inputs["From Max"].default_value = 0.0, size
        near.inputs["To Min"].default_value, near.inputs["To Max"].default_value = amount, 0.0
        links.new(away.outputs["Value"], near.inputs["Value"])
        if total is None:
            total = near.outputs[0]
        else:
            both = nodes.new("ShaderNodeMath")
            both.operation = "MAXIMUM"
            links.new(total, both.inputs[0])
            links.new(near.outputs[0], both.inputs[1])
            total = both.outputs[0]
    m = nodes.new("ShaderNodeMix")
    m.data_type = "RGBA"
    colours = [s for s in m.inputs if s.type == "RGBA"]
    colours[0].default_value, colours[1].default_value = base, warm
    links.new(total, m.inputs[0])
    links.new(next(s for s in m.outputs if s.type == "RGBA"), b.inputs["Base Color"])


def eye(colour: str) -> bpy.types.Material:
    """An eyeball that looks along its own -Y: pupil, iris, white."""
    key = ("eye", colour)
    if key in _made:
        return _made[key]
    m, nodes, links, b = _start(f"eye {colour}")
    m.diffuse_color = (0.9, 0.9, 0.88, 1)
    place = nodes.new("ShaderNodeTexCoord")
    unit = nodes.new("ShaderNodeVectorMath")
    unit.operation = "NORMALIZE"
    links.new(place.outputs["Object"], unit.inputs[0])
    ahead = nodes.new("ShaderNodeVectorMath")
    ahead.operation = "DOT_PRODUCT"
    ahead.inputs[1].default_value = (0, -1, 0)
    links.new(unit.outputs[0], ahead.inputs[0])
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "LINEAR"
    e = ramp.color_ramp.elements
    c = rgb(colour)
    stops = [
        (0.0, (0.9, 0.9, 0.88, 1)),
        (0.765, (0.9, 0.9, 0.88, 1)),
        (0.775, tuple(x * 0.35 for x in c[:3]) + (1.0,)),
        (0.80, c),
        (0.885, tuple(min(1, x * 1.5) for x in c[:3]) + (1.0,)),
        (0.895, (0.004, 0.004, 0.005, 1)),
    ]
    e[0].position, e[0].color = stops[0]
    e[1].position, e[1].color = stops[-1]
    for at, col in stops[1:-1]:
        s = e.new(at)
        s.color = col
    links.new(ahead.outputs["Value"], ramp.inputs[0])
    links.new(ramp.outputs[0], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.08
    b.inputs["Coat Weight"].default_value = 0.8
    _made[key] = m
    return m


def light(colour: str, strength: float = 3.0) -> bpy.types.Material:
    """Something that shines."""
    key = ("light", colour, strength)
    if key not in _made:
        m, _, _, b = _start(f"light {colour}")
        b.inputs["Base Color"].default_value = (0, 0, 0, 1)
        m.diffuse_color = rgb(colour)
        b.inputs["Emission Color"].default_value = rgb(colour)
        b.inputs["Emission Strength"].default_value = strength
        _made[key] = m
    return _made[key]


def glass() -> bpy.types.Material:
    key = ("glass",)
    if key not in _made:
        m, _, _, b = _start("glass")
        m.diffuse_color = (0.8, 0.9, 0.95, 0.16)
        b.inputs["Base Color"].default_value = (0.8, 0.9, 0.95, 1)
        b.inputs["Roughness"].default_value = 0.05
        b.inputs["Alpha"].default_value = 0.16
        _made[key] = m
    return _made[key]


def picture(path: str, *, shine: float = 0.0, see_through: bool = False) -> bpy.types.Material:
    """A picture on a surface that has its own flat coordinates; `shine` makes it a lit screen."""
    key = ("picture", path, shine, see_through)
    if key in _made:
        return _made[key]
    m, nodes, links, b = _start("picture")
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(path)
    tex.extension = "EXTEND"
    if shine:
        b.inputs["Base Color"].default_value = (0.005, 0.005, 0.006, 1)
        links.new(tex.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = shine
        b.inputs["Roughness"].default_value = 0.15
    else:
        links.new(tex.outputs["Color"], b.inputs["Base Color"])
        b.inputs["Roughness"].default_value = 0.6
    if see_through:
        links.new(tex.outputs["Alpha"], b.inputs["Alpha"])
    _made[key] = m
    return m
