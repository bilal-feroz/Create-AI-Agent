"""Builds meshes from simple parts. One Shape becomes one object whose faces each carry their own paint."""

import math
import random
from contextlib import contextmanager
from dataclasses import dataclass, replace

import bpy
import numpy as np
from mathutils import Matrix, Vector


@dataclass(frozen=True)
class Paint:
    hex: str
    rough: float = 0.6
    metal: float = 0.0
    glow: float = 0.0

    @property
    def rgb(self) -> tuple[float, float, float]:
        values = [int(self.hex[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in values)

    def vary(self, rng: random.Random, amount: float = 0.06) -> "Paint":
        """Slightly lighter or darker, so equal parts do not look copied."""
        k = 1 + rng.uniform(-amount, amount)
        rgb = [min(255, max(0, round(int(self.hex[i : i + 2], 16) * k))) for i in (1, 3, 5)]
        return replace(self, hex="#{:02x}{:02x}{:02x}".format(*rgb))


AXES = {"+x": (0, 1), "-x": (0, -1), "+y": (1, 1), "-y": (1, -1), "+z": (2, 1), "-z": (2, -1)}


class Shape:
    def __init__(self, name: str):
        self.name = name
        self.verts: list[Vector] = []
        self.faces: list[tuple[int, ...]] = []
        self.paints: list[Paint] = []
        self.smooth: list[bool] = []
        self.matrix = Matrix()

    @contextmanager
    def at(self, x=0.0, y=0.0, z=0.0, turn=0.0, tilt=0.0, roll=0.0, scale=1.0):
        """Everything added inside is moved by this. turn: around z, tilt: around x, roll: around y, in degrees."""
        before = self.matrix
        move = Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(turn), 4, "Z")
        move = move @ Matrix.Rotation(math.radians(tilt), 4, "X") @ Matrix.Rotation(math.radians(roll), 4, "Y")
        if scale != 1.0:
            move = move @ Matrix.Diagonal((*((scale,) * 3 if isinstance(scale, (int, float)) else scale), 1))
        self.matrix = before @ move
        yield self
        self.matrix = before

    def put(self, points, faces, paint: Paint, smooth=False) -> None:
        start = len(self.verts)
        self.verts += [self.matrix @ Vector(p) for p in points]
        for face in faces:
            self.faces.append(tuple(start + i for i in face))
            self.paints.append(paint)
            self.smooth.append(smooth)

    def sheet(self, origin, u, v, paint: Paint, cut: float | None = None) -> None:
        """A flat rectangle, split into cells no longer than cut so that light can change across it."""
        o, u, v = Vector(origin), Vector(u), Vector(v)
        nu = max(1, math.ceil(u.length / cut - 1e-6)) if cut else 1
        nv = max(1, math.ceil(v.length / cut - 1e-6)) if cut else 1
        points = [o + u * (i / nu) + v * (j / nv) for j in range(nv + 1) for i in range(nu + 1)]
        row = nu + 1
        faces = [(j * row + i, j * row + i + 1, (j + 1) * row + i + 1, (j + 1) * row + i) for j in range(nv) for i in range(nu)]
        self.put(points, faces, paint)

    def box(self, size, paint: Paint, at=(0, 0, 0), cut=None, bevel=0.0, skip="", faces=None) -> None:
        """at is the middle of the bottom. skip leaves out sides, for example "-z". faces gives sides other paints."""
        half = [s / 2 for s in size]
        center = Vector((at[0], at[1], at[2] + half[2]))
        b = min(bevel, *(h * 0.98 for h in half))
        for name, (axis, sign) in AXES.items():
            if name in skip:
                continue
            a1, a2 = [(1, 2), (2, 0), (0, 1)][axis]
            n, u, v = Vector(), Vector(), Vector()
            n[axis], u[a1], v[a2] = sign * half[axis], 2 * (half[a1] - b), 2 * (half[a2] - b)
            if sign < 0:
                u, v = v, u
            self.sheet(center + n - u / 2 - v / 2, u, v, (faces or {}).get(name, paint), cut)
        if b:
            self._bevel(center, half, b, paint)

    def _bevel(self, center, half, b, paint) -> None:
        inner = [h - b for h in half]
        for axis in range(3):
            a1, a2 = [(1, 2), (2, 0), (0, 1)][axis]
            for s1 in (-1, 1):
                for s2 in (-1, 1):
                    points = []
                    for end, side in ((-1, 0), (1, 0), (1, 1), (-1, 1)):
                        p = Vector(center)
                        p[axis] += end * inner[axis]
                        p[a1] += s1 * (half[a1] if side == 0 else inner[a1])
                        p[a2] += s2 * (inner[a2] if side == 0 else half[a2])
                        points.append(p)
                    self.put(points, [(0, 1, 2, 3) if s1 * s2 > 0 else (3, 2, 1, 0)], paint)
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    signs = (sx, sy, sz)
                    points = []
                    for axis in range(3):
                        p = Vector(center)
                        for a in range(3):
                            p[a] += signs[a] * (half[a] if a == axis else inner[a])
                        points.append(p)
                    self.put(points, [(0, 1, 2) if sx * sy * sz > 0 else (2, 1, 0)], paint)

    def turned(self, profile, paint: Paint, n=16, smooth=True) -> None:
        """A profile of (radius, height) pairs turned around the z axis."""
        points, faces = [], []
        for r, z in profile:
            points += [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z) for i in range(n)]
        for j in range(len(profile) - 1):
            for i in range(n):
                k = (i + 1) % n
                faces.append((j * n + i, j * n + k, (j + 1) * n + k, (j + 1) * n + i))
        self.put(points, faces, paint, smooth)

    def cylinder(self, r, h, paint: Paint, at=(0, 0, 0), n=16, top=None, caps=True, smooth=True) -> None:
        """Stands on at. top is the upper radius when it differs."""
        r2 = r if top is None else top
        with self.at(*at):
            self.turned([(r, 0), (r2, h)], paint, n, smooth)
            if caps:
                ring = [(math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)) for i in range(n)]
                self.put([(r2 * x, r2 * y, h) for x, y in ring], [tuple(range(n))], paint)
                self.put([(r * x, r * y, 0) for x, y in ring], [tuple(reversed(range(n)))], paint)

    def ball(self, size, paint: Paint, at=(0, 0, 0), n=12, rows=8) -> None:
        """size: radius, or three radii."""
        radii = (size,) * 3 if isinstance(size, (int, float)) else size
        points, faces = [(0, 0, -1)], []
        for j in range(1, rows):
            a = -math.pi / 2 + math.pi * j / rows
            points += [
                (math.cos(a) * math.cos(2 * math.pi * i / n), math.cos(a) * math.sin(2 * math.pi * i / n), math.sin(a)) for i in range(n)
            ]
        points.append((0, 0, 1))
        last = len(points) - 1
        for i in range(n):
            k = (i + 1) % n
            faces.append((0, 1 + k, 1 + i))
            for j in range(rows - 2):
                faces.append((1 + j * n + i, 1 + j * n + k, 1 + (j + 1) * n + k, 1 + (j + 1) * n + i))
            faces.append((1 + (rows - 2) * n + i, 1 + (rows - 2) * n + k, last))
        self.put([(at[0] + x * radii[0], at[1] + y * radii[1], at[2] + z * radii[2]) for x, y, z in points], faces, paint, True)

    def rod(self, p, q, r, paint: Paint, n=6, r2=None, cut=None) -> None:
        """A round or square bar from p to q."""
        p, q = Vector(p), Vector(q)
        axis = q - p
        side = axis.orthogonal().normalized()
        other = axis.normalized().cross(side)
        steps = max(1, math.ceil(axis.length / cut)) if cut else 1
        points, faces = [], []
        for j in range(steps + 1):
            k = j / steps
            radius = r + ((r2 if r2 is not None else r) - r) * k
            for i in range(n):
                a = 2 * math.pi * (i + 0.5) / n
                points.append(p + axis * k + (side * math.cos(a) + other * math.sin(a)) * radius)
        for j in range(steps):
            for i in range(n):
                k = (i + 1) % n
                faces.append((j * n + i, j * n + k, (j + 1) * n + k, (j + 1) * n + i))
        faces.append(tuple(reversed(range(n))))
        faces.append(tuple(steps * n + i for i in range(n)))
        self.put(points, faces, paint, n > 5)

    def tube(self, path, r, paint: Paint, n=8) -> None:
        """A bent round bar along a path."""
        path = [Vector(p) for p in path]
        points, faces = [], []
        side = (path[1] - path[0]).orthogonal().normalized()
        for j, p in enumerate(path):
            along = (path[min(j + 1, len(path) - 1)] - path[max(j - 1, 0)]).normalized()
            side = (side - along * side.dot(along)).normalized()
            other = along.cross(side)
            points += [p + (side * math.cos(2 * math.pi * i / n) + other * math.sin(2 * math.pi * i / n)) * r for i in range(n)]
        for j in range(len(path) - 1):
            for i in range(n):
                k = (i + 1) % n
                faces.append((j * n + i, j * n + k, (j + 1) * n + k, (j + 1) * n + i))
        self.put(points, faces, paint, True)

    def plate(self, outline, h, paint: Paint, side: Paint | None = None) -> None:
        """A flat shape with a thickness. outline runs counter-clockwise in x and y."""
        n = len(outline)
        self.put([(x, y, h) for x, y in outline], [tuple(range(n))], paint)
        self.put([(x, y, 0) for x, y in outline], [tuple(reversed(range(n)))], side or paint)
        self.put(
            [(x, y, z) for z in (0, h) for x, y in outline],
            [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)],
            side or paint,
        )

    def text(self, words: str, size: float, paint: Paint, font, depth=0.02, align="CENTER", spacing=1.0) -> None:
        """Letters that lie in x and y and rise along z. Tilt them by 90 degrees to stand on a wall."""
        curve = bpy.data.curves.new("text", "FONT")
        curve.body, curve.size, curve.font, curve.extrude = words, size, font, depth / 2
        curve.align_x, curve.align_y, curve.resolution_u, curve.space_character = align, "CENTER", 3, spacing
        ob = bpy.data.objects.new("text", curve)
        bpy.context.scene.collection.objects.link(ob)
        bpy.context.view_layer.update()
        mesh = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
        points = [(v.co.x, v.co.y, v.co.z + depth / 2) for v in mesh.vertices]
        self.put(points, [tuple(p.vertices) for p in mesh.polygons], paint)
        ob.to_mesh_clear()
        bpy.data.objects.remove(ob)
        bpy.data.curves.remove(curve)

    def add(self, other: "Shape") -> None:
        """Everything of another shape, placed by the current move."""
        start = len(self.verts)
        self.verts += [self.matrix @ v for v in other.verts]
        self.faces += [tuple(start + i for i in f) for f in other.faces]
        self.paints += other.paints
        self.smooth += other.smooth

    def object(self, material) -> bpy.types.Object:
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata([tuple(v) for v in self.verts], [], self.faces)
        mesh.polygons.foreach_set("use_smooth", self.smooth)
        base = mesh.attributes.new("base", "FLOAT_COLOR", "FACE")
        base.data.foreach_set("color", np.array([(*p.rgb, 1.0) for p in self.paints], np.float32).ravel())
        surface = mesh.attributes.new("surface", "FLOAT_VECTOR", "FACE")
        surface.data.foreach_set("vector", np.array([(p.rough, p.metal, p.glow) for p in self.paints], np.float32).ravel())
        mesh.materials.append(material)
        mesh.update()
        ob = bpy.data.objects.new(self.name, mesh)
        bpy.context.scene.collection.objects.link(ob)
        return ob
