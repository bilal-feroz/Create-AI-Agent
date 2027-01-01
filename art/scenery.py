"""What the venues share: the platform with its docks, plants, lamps, stands, and painted ground."""

import math
import random

import bpy

import props as p
import studio as st
from shape import Paint, Shape

# Every venue is a platform with four docks on its right side. Trucks wait on the ground below.
LEFT, RIGHT, FRONT, BACK = -8.5, 8.5, -6.0, 6.0
DOCKS = (-4.5, -1.5, 1.5, 4.5)
GROUND = -p.BED
FLOOR_AREA = (LEFT, FRONT, RIGHT, BACK)
GROUND_AREA = (-20.0, -20.0, 30.0, 20.0)


class Set:
    """Something that is taken down during the evening. gone: 0 at the start, 1 at the clearance deadline."""

    def __init__(self, name, x, y, r, gone):
        self.shape = Shape(name)
        self.name, self.x, self.y, self.r, self.gone = name, x, y, r, gone


class Look:
    """A painted surface made of a few nodes. Colors are hex words or other node outputs."""

    def __init__(self, name):
        self.mat = bpy.data.materials.new(name)
        self.tree = self.mat.node_tree
        self.tree.nodes.clear()
        geo = self.node("NewGeometry")
        self.pos = geo.outputs["Position"]

    def node(self, kind, **props):
        n = self.tree.nodes.new("ShaderNode" + kind)
        for k, v in props.items():
            setattr(n, k, v)
        return n

    def set(self, socket, value):
        if isinstance(value, str):
            socket.default_value = (*Paint(value).rgb, 1)
        elif isinstance(value, (int, float)):
            socket.default_value = value
        else:
            self.tree.links.new(value, socket)

    def moved(self, scale=(1, 1, 1), turn=0.0, shift=(0, 0, 0)):
        n = self.node("Mapping")
        self.set(n.inputs["Vector"], self.pos)
        n.inputs["Scale"].default_value = scale
        n.inputs["Rotation"].default_value = (0, 0, math.radians(turn))
        n.inputs["Location"].default_value = shift
        return n.outputs[0]

    def noise(self, scale, detail=5.0, at=None, rough=0.55):
        n = self.node("TexNoise")
        self.set(n.inputs["Vector"], at or self.pos)
        n.inputs["Scale"].default_value, n.inputs["Detail"].default_value = scale, detail
        n.inputs["Roughness"].default_value = rough
        return n.outputs[0]

    def wave(self, scale, distortion=4.0, at=None, detail=2.0):
        n = self.node("TexWave")
        self.set(n.inputs["Vector"], at or self.pos)
        n.inputs["Scale"].default_value, n.inputs["Distortion"].default_value = scale, distortion
        n.inputs["Detail"].default_value = detail
        return n.outputs[1]

    def bricks(self, w, h, gap, a, b, joint, offset=0.5, at=None):
        n = self.node("TexBrick", offset=offset, squash=1.0)
        self.set(n.inputs["Vector"], at or self.pos)
        for key, value in (("Color1", a), ("Color2", b), ("Mortar", joint)):
            self.set(n.inputs[key], value)
        for key, value in (("Scale", 1.0), ("Mortar Size", gap), ("Mortar Smooth", 0.1), ("Brick Width", w), ("Row Height", h)):
            n.inputs[key].default_value = value
        return n.outputs[0], n.outputs[1]

    def ramp(self, fac, *stops):
        n = self.node("ValToRGB")
        self.set(n.inputs[0], fac)
        while len(n.color_ramp.elements) < len(stops):
            n.color_ramp.elements.new(0.5)
        for e, (at, color) in zip(n.color_ramp.elements, stops, strict=True):
            e.position = at
            e.color = (*Paint(color).rgb, 1)
        return n.outputs[0]

    def mix(self, fac, a, b, how="MIX"):
        n = self.node("Mix", data_type="RGBA", blend_type=how)
        self.set(n.inputs[0], fac)
        self.set(n.inputs[6], a)
        self.set(n.inputs[7], b)
        return n.outputs[2]

    def finish(self, color, rough=0.7, bump=None, strength=0.3, distance=0.02):
        bsdf, out = self.node("BsdfPrincipled"), self.node("OutputMaterial")
        self.set(bsdf.inputs["Base Color"], color)
        self.set(bsdf.inputs["Roughness"], rough)
        if bump is not None:
            n = self.node("Bump")
            n.inputs["Strength"].default_value, n.inputs["Distance"].default_value = strength, distance
            self.set(n.inputs["Height"], bump)
            self.tree.links.new(n.outputs[0], bsdf.inputs["Normal"])
        self.tree.links.new(bsdf.outputs[0], out.inputs[0])
        return self.mat


def plane(name, area, z, material):
    x0, y0, x1, y1 = area
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], [], [(0, 1, 2, 3)])
    mesh.materials.append(material)
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(ob)
    return ob


class Venue:
    """What a venue module fills in."""

    def __init__(self, key):
        self.key = key
        self.static = Shape("static")
        self.floor_marks = Shape("floor_marks")
        self.ground_marks = Shape("ground_marks")
        self.sets: list[Set] = []
        self.floor: bpy.types.Material | None = None
        self.ground: bpy.types.Material | None = None
        self.exposure = 1.0
        self.page = {}

    def set(self, *args) -> Shape:
        self.sets.append(Set(f"set_{len(self.sets)}", *args))
        return self.sets[-1].shape


def platform(s: Shape, side: Paint, edge: Paint) -> None:
    """The sides of the raised floor. Its top is the floor picture."""
    w, d = RIGHT - LEFT, BACK - FRONT
    s.box((w, d, -GROUND), side, (0, 0, GROUND), cut=0.4, skip="+z-z")
    s.box((w + 0.1, 0.06, 0.16), edge, (0, FRONT - 0.03, -0.16), cut=0.4)
    s.box((0.06, d, 0.16), edge, (RIGHT + 0.03, 0, -0.16), cut=0.4)
    s.box((0.06, d, 0.16), edge, (LEFT - 0.03, 0, -0.16), cut=0.4)


def dock(s: Shape, y: float, post: Paint | None = None) -> None:
    """Rubber bumpers, a steel plate and two posts."""
    for side in (-1, 1):
        s.box((0.14, 0.22, 0.5), p.RUBBER, (RIGHT + 0.1, y + side * 0.85, -0.62), bevel=0.02)
        if post:
            s.cylinder(0.06, 1.0, post, (RIGHT - 0.22, y + side * 1.36, 0), 10)
        else:
            with s.at(RIGHT - 0.22, y + side * 1.36, 0):
                p.bollard(s, 1.0)
    s.box((0.5, 2.0, 0.02), p.STEEL, (RIGHT - 0.3, y, 0), cut=0.3, skip="-z")


def dock_marks(s: Shape, font, line: Paint, letters: Paint, hazard=True) -> None:
    """Painted on the floor in front of the docks."""
    for i, y in enumerate(DOCKS):
        with s.at(RIGHT - 1.25, y, 0.002, 90):
            s.text(str(i + 1), 1.0, letters, font, 0.001)
        for side in (-1, 1):
            s.box((1.9, 0.07, 0.001), line, (RIGHT - 1.0, y + side * 1.12, 0.002))
    if hazard:
        n = 34
        for k in range(n):
            y = FRONT + 0.1 + k * (BACK - FRONT - 0.2) / n
            paint = p.YELLOW if k % 2 == 0 else p.BLACK
            h = (BACK - FRONT - 0.2) / n
            s.put(
                [
                    (RIGHT - 0.2, y, 0.002),
                    (RIGHT - 0.03, y + 0.17, 0.002),
                    (RIGHT - 0.03, y + h + 0.17, 0.002),
                    (RIGHT - 0.2, y + h, 0.002),
                ],
                [(0, 1, 2, 3)],
                paint,
            )


def bay(s: Shape, font, x, y, code, line: Paint, w=2.5, d=2.0, size=0.55) -> None:
    """Painted corners around a place where material waits, with its letter."""
    for sx in (-1, 1):
        for sy in (-1, 1):
            s.box((0.5, 0.06, 0.001), line, (x + sx * (w / 2 - 0.25), y + sy * d / 2, 0.002))
            s.box((0.06, 0.4, 0.001), line, (x + sx * w / 2, y + sy * (d / 2 - 0.2), 0.002))
    with s.at(x - w / 2 + 0.28, y - d / 2 - 0.34, 0.002):
        s.text(code, size, line, font, 0.001)


def dashes(s: Shape, a, b, w, paint: Paint, long=0.8, gap=0.6, z=0.002) -> None:
    (x0, y0), (x1, y1) = a, b
    length, turn = math.hypot(x1 - x0, y1 - y0), math.degrees(math.atan2(y1 - y0, x1 - x0))
    with s.at(x0, y0, z, turn):
        k = 0.0
        while k < length:
            one = min(long, length - k)
            s.box((one, w, 0.001), paint, (k + one / 2, 0, 0))
            k += long + gap


def road(s: Shape, font, line: Paint) -> None:
    """Truck bays and a road along the right side."""
    z = GROUND + 0.002
    for y in (-6.0, -3.0, 0.0, 3.0, 6.0):
        s.box((7.4, 0.09, 0.001), line, (RIGHT + 4.0, y, z))
    dashes(s, (20.6, -20), (20.6, 20), 0.12, line, 1.6, 1.3, z)
    for x in (17.4, 23.8):
        s.box((0.1, 40, 0.001), line, (x, 0, z))


def arch_outline(w, h, n=14):
    r = w / 2
    return [(-r, 0), (r, 0)] + [(r * math.cos(math.pi * i / n), h - r + r * math.sin(math.pi * i / n)) for i in range(n + 1)]


def palm(s: Shape, h=4.0, seed=1, green: Paint = Paint("#5f7d3a", 0.8), fronds=15) -> None:
    rng = random.Random(seed)
    bark = Paint("#8a6b4a", 0.9)
    lean = rng.uniform(-0.25, 0.25)
    points = [(lean * (k / 10) ** 2, 0.1 * math.sin(k / 3), h * k / 10) for k in range(11)]
    s.tube(points, 0.13, bark, 9)
    for k in range(1, 20):
        f = k / 20
        x, y, z = lean * f**2, 0.1 * math.sin(f * 10 / 3), h * f
        s.cylinder(0.165 - 0.03 * f, 0.07, bark.vary(rng, 0.16), (x, y, z), 9, top=0.13 - 0.02 * f, caps=False)
    top = points[-1]
    for i in range(fronds):
        turn = i * 360 / fronds * 2.0 + rng.uniform(-10, 10)
        rise = rng.uniform(0.1, 1.0) if i % 2 else rng.uniform(-0.5, 0.2)
        long = rng.uniform(1.7, 2.1)
        with s.at(*top, turn=turn):
            spine = []
            for k in range(9):
                f = k / 8
                spine.append((long * f * (1 - 0.15 * f), 0, rise * math.sin(f * 1.9) * 0.9 - 1.15 * f * f))
            s.tube(spine, 0.016, green, 4)
            for k in range(1, 26):
                f = 0.12 + 0.88 * k / 25
                j = min(7, int(f * 8))
                g = f * 8 - j
                x = spine[j][0] * (1 - g) + spine[j + 1][0] * g
                z = spine[j][2] * (1 - g) + spine[j + 1][2] * g
                leaf = 0.5 * math.sin(math.pi * (0.15 + 0.8 * f)) + 0.08
                color = green.vary(rng, 0.2)
                for side in (-1, 1):
                    tip = (x + leaf * 0.55, side * leaf * 0.8, z - leaf * 0.34)
                    s.put([(x - 0.02, 0, z), (x + 0.045, 0, z), tip], [(0, 1, 2) if side > 0 else (2, 1, 0)], color)


def planter(s: Shape, paint: Paint, size=0.9, h=0.6) -> None:
    s.box((size, size, h), paint, cut=0.3, bevel=0.02)
    s.box((size - 0.14, size - 0.14, 0.02), Paint("#4b3a2c", 1), (0, 0, h))


def bush(s: Shape, w, d, h, seed=1, green: Paint = Paint("#56733a", 0.9)) -> None:
    """A clipped hedge made of many small leaves."""
    rng = random.Random(seed)
    s.box((w * 0.92, d * 0.88, h * 0.94), Paint("#36491f", 1), cut=0.25)
    for _ in range(int(260 * (w * d + (w + d) * h))):
        face = rng.random()
        x, y, z = rng.uniform(-w / 2, w / 2), rng.uniform(-d / 2, d / 2), rng.uniform(0.02, h)
        if face < 0.45:
            z = h
        elif face < 0.75:
            y = -d / 2
        else:
            x = w / 2
        with s.at(x, y, z, rng.uniform(0, 360), rng.uniform(-50, 50), rng.uniform(-50, 50)):
            s.put([(-0.05, 0, 0), (0, -0.03, 0), (0.06, 0, 0.0), (0, 0.03, 0)], [(0, 1, 2, 3)], green.vary(rng, 0.28))


def lamp_post(s: Shape, h=4.2, glow=0.0, arm=0.9) -> None:
    dark = Paint("#34383b", 0.5)
    s.cylinder(0.14, 0.12, dark, n=12)
    s.cylinder(0.055, h, dark, n=10, top=0.04)
    s.rod((0, 0, h), (arm, 0, h + 0.08), 0.035, dark, 8)
    s.box((0.5, 0.18, 0.07), dark, (arm, 0, h + 0.05), bevel=0.02)
    if glow:
        s.sheet((arm - 0.2, 0.07, h + 0.045), (0.4, 0, 0), (0, -0.14, 0), Paint("#ffe9c4", 0.4, 0, glow))


def person(s: Shape, skin=p.SKIN, helmet=p.Paint("#ffc400", 0.35), step=0.0, arms=(18, -18), lean=0.0) -> None:
    """Standing still. arms: how far each arm swings forward, in degrees."""
    with s.at(z=p.HIP, roll=lean):
        p.torso(s, skin, False, helmet)
    for side in (-1, 1):
        with s.at(0, side * 0.1, p.HIP, roll=side * step):
            p.leg(s)
        with s.at(0, side * 0.25, p.SHOULDER, roll=-arms[side > 0]):
            p.arm(s, skin)


def string_lights(s: Shape, a, b, sag=0.5, n=14, glow=12.0) -> list:
    """Returns where the bulbs hang."""
    points = []
    for i in range(n * 2 + 1):
        f = i / (n * 2)
        points.append(tuple(a[k] + (b[k] - a[k]) * f - (sag * 4 * f * (1 - f) if k == 2 else 0) for k in range(3)))
    s.tube(points, 0.009, p.BLACK, 4)
    bulbs = points[1::2]
    for x, y, z in bulbs:
        s.cylinder(0.02, 0.04, p.BLACK, (x, y, z - 0.05), 6)
        s.ball(0.045, Paint("#ffd9a0", 0.4, 0, glow), (x, y, z - 0.09), 8, 6)
    return bulbs


__all__ = ["st"]
