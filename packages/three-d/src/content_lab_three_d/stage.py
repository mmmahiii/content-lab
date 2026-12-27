"""Keeps the Blender scene: make a thing once, then move or reshape it on later frames."""

from __future__ import annotations

from typing import Any

import bpy
import numpy as np
from mathutils import Matrix

from .shapes import Shape

ONE = Matrix.Identity(4)


def _woven(verts: np.ndarray, around: int) -> np.ndarray:
    """Flat coordinates for a sleeve or a jumper, in metres: round it, and along it."""
    rings = verts.reshape(-1, around, 3)
    middle = rings.mean(axis=1)
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(middle, axis=0), axis=1))])
    round_it = np.linspace(0, 1, around) * 2 * np.pi * 0.08
    return np.stack([np.tile(round_it, len(rings)), np.repeat(along, around)], axis=-1)


class Stage:
    def __init__(self) -> None:
        self.things: dict[str, Any] = {}
        self.seen: set[str] = set()

    def start_frame(self) -> None:
        self.seen = set()

    def end_frame(self) -> None:
        """Whatever was not put out this frame is hidden."""
        for key, thing in self.things.items():
            hide = key not in self.seen
            if thing.hide_render != hide:
                thing.hide_render = hide

    def has(self, key: str) -> bool:
        return key in self.things

    def shows(self, key: str) -> bool:
        """Whether it has been put out this frame."""
        return key in self.seen

    def put(
        self,
        key: str,
        shape: Shape | None,
        material: Any,
        at: Matrix = ONE,
        *,
        smooth: bool = True,
        flat: np.ndarray | None = None,
        crisp: bool = False,
        weave: int = 0,
    ) -> Any:
        """Show a shape. With `shape` None, the one already there is only moved."""
        self.seen.add(key)
        thing = self.things.get(key)
        if thing is None:
            if shape is None:
                raise KeyError(key)
            mesh = bpy.data.meshes.new(key)
            mesh.from_pydata(shape[0].tolist(), [], shape[1])
            if smooth:
                mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
            if crisp:
                mesh.set_sharp_from_angle(angle=0.7)
            if weave:
                flat = _woven(shape[0], weave)
            if flat is not None:
                layer = mesh.uv_layers.new(name="flat")
                index = np.empty(len(mesh.loops), int)
                mesh.loops.foreach_get("vertex_index", index)
                layer.data.foreach_set("uv", flat[index].ravel())
            mesh.materials.append(material)
            mesh.update()
            thing = bpy.data.objects.new(key, mesh)
            bpy.context.scene.collection.objects.link(thing)
            self.things[key] = thing
        elif shape is not None:
            thing.data.vertices.foreach_set("co", np.asarray(shape[0], np.float32).ravel())
            thing.data.update()
        if material is not None and thing.data.materials[0] is not material:
            thing.data.materials[0] = material
        thing.matrix_world = at
        return thing
