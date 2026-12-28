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


def _pieces(faces: Any, count: int) -> np.ndarray:
    """Which separate piece each corner is of. Pieces were joined one after another (shapes.join), so
    a new one starts wherever no face reaches back over the gap."""
    reach = np.arange(count)
    for face in faces:
        first = min(face)
        reach[first] = max(reach[first], max(face))
    furthest = np.maximum.accumulate(reach)
    starts = np.zeros(count, int)
    starts[1:] = furthest[:-1] < np.arange(1, count)
    return np.cumsum(starts)


class Crude:
    """A shape with most of its corners thrown away: in each separate piece of it, every corner in the
    same box becomes one. By piece, or a dog's legs and head go into the same few boxes as its back."""

    def __init__(self, shape: Shape, boxes: int) -> None:
        verts = np.asarray(shape[0], float).reshape(-1, 3)
        piece = _pieces(shape[1], len(verts))
        many = int(piece[-1]) + 1
        low, high = np.full((many, 3), np.inf), np.full((many, 3), -np.inf)
        np.minimum.at(low, piece, verts)
        np.maximum.at(high, piece, verts)
        size = np.maximum(high - low, 1e-6)
        box = np.minimum((verts - low[piece]) / size[piece] * boxes, boxes - 1e-6).astype(int)
        _, self.into = np.unique(box @ (1, boxes, boxes * boxes) + piece * boxes**3, return_inverse=True)
        self.count = np.bincount(self.into)
        faces = []
        for face in shape[1]:
            kept = [int(self.into[i]) for i in face]
            kept = [c for n, c in enumerate(kept) if c != kept[n - 1]]
            if len(set(kept)) > 2 and len(set(kept)) == len(kept):
                faces.append(kept)
        self.faces = faces

    def corners(self, verts: np.ndarray) -> np.ndarray:
        v = np.asarray(verts, float).reshape(-1, 3)
        return np.stack([np.bincount(self.into, v[:, i]) / self.count for i in range(3)], axis=-1)


class Stage:
    def __init__(self, *, boxes: int = 0, shake: float = 0.0) -> None:
        # `boxes`: how many each shape is cut into along each side, 0 for as it was made.
        # `shake`: how far each piece is off its place, in metres, somewhere else on every picture.
        self.boxes, self.shake = boxes, shake
        self.crude: dict[str, Crude] = {}
        self.chance = np.random.default_rng(1)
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
            if self.boxes and len(shape[0]) > 8:
                small = Crude(shape, self.boxes)
                if len(small.faces) > 1:
                    self.crude[key] = small
                    shape = (small.corners(shape[0]), small.faces)
                    flat, weave, crisp = None, 0, False
            smooth = smooth and not self.boxes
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
            small = self.crude.get(key)
            verts = small.corners(shape[0]) if small else shape[0]
            thing.data.vertices.foreach_set("co", np.asarray(verts, np.float32).ravel())
            thing.data.update()
        if material is not None and thing.data.materials[0] is not material:
            thing.data.materials[0] = material
        if self.shake and (len(thing.data.vertices) > 8 or shape is not None):
            at = Matrix.Translation(self.chance.normal(0, self.shake, 3)) @ at
        thing.matrix_world = at
        return thing
