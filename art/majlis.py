"""A camp in the dunes at sunrise. Everything has to be off the sand before the heat."""

import math
import random

import numpy as np

import props as p
import studio as st
from scenery import BACK, DOCKS, FRONT, GROUND, LEFT, Look, Venue, bay, dock, dock_marks, palm, person, platform
from shape import Paint, Shape

WOOD = Paint("#9a6b43", 0.75)
DARK = Paint("#5b3b25", 0.7)
RED, BLACK, CREAM = Paint("#a5281f", 1.0), Paint("#17120e", 1.0), Paint("#efe4cd", 1.0)


def rug(s: Shape, w, d, seed=1) -> None:
    """Woven stripes with a cream fringe."""
    rng = random.Random(seed)
    s.box((w, d, 0.02), RED, cut=0.3, skip="-z")
    bands = [
        (0.0, 0.05, BLACK),
        (0.07, 0.025, CREAM),
        (0.2, 0.06, BLACK),
        (0.3, 0.025, CREAM),
        (0.44, 0.12, BLACK),
        (0.675, 0.025, CREAM),
        (0.74, 0.06, BLACK),
        (0.905, 0.025, CREAM),
        (0.95, 0.05, BLACK),
    ]
    for at, size, paint in bands:
        s.box((size * w, d, 0.004), paint.vary(rng), ((at + size / 2 - 0.5) * w, 0, 0.02), cut=0.3, skip="-z")
    n = int(d / 0.22)
    for k in range(n):
        y = -d / 2 + (k + 0.5) * d / n
        s.put(
            [(-0.04 * w, y - 0.07, 0.026), (0.02 * w, y, 0.026), (-0.04 * w, y + 0.07, 0.026), (-0.1 * w, y, 0.026)], [(0, 1, 2, 3)], CREAM
        )
    for side in (-1, 1):
        for k in range(int(w / 0.07)):
            x = -w / 2 + 0.03 + k * 0.07
            s.box((0.025, 0.12, 0.006), CREAM, (x, side * (d / 2 + 0.06), 0.004), skip="-z")


def tent(s: Shape, w, d, front=2.3, back=1.5, ridge=3.0, paint: Paint = Paint("#e9dcc2", 0.95), stripe: Paint = BLACK, n=30, m=14) -> None:
    """A wide tent, open at the front (-y), with a roof that sags between its poles."""
    bays = max(2, round(w / 2.3))

    def height(u, v):
        # v: 0 front edge, 1 back edge. u: 0 to 1 along the width.
        middle = 0.42
        z = front + (ridge - front) * (v / middle) if v < middle else ridge + (back - ridge) * ((v - middle) / (1 - middle))
        sag = 0.5 - 0.5 * math.cos(2 * math.pi * u * bays)
        return z - 0.24 * sag * (0.5 + 0.5 * math.sin(math.pi * min(v, 1)))

    for side in (1, -1):
        points = [
            (-w / 2 + w * i / n, -d / 2 + d * j / m, height(i / n, j / m) - (0.02 if side < 0 else 0))
            for j in range(m + 1)
            for i in range(n + 1)
        ]
        for j in range(m):
            for i in range(n):
                k = j * (n + 1) + i
                face = (k, k + 1, k + n + 2, k + n + 1)
                band = i % 5 == 2
                color = stripe if band else paint
                quad = [points[q] for q in face]
                s.put(quad, [(0, 1, 2, 3) if side > 0 else (3, 2, 1, 0)], color, True)
    # Back and side cloths
    for i in range(n):
        u0, u1 = i / n, (i + 1) / n
        x0, x1 = -w / 2 + w * u0, -w / 2 + w * u1
        wave = lambda u: 0.05 * math.sin(u * 60)  # noqa: E731
        for z0, z1 in ((0, 0.5), (0.5, 1)):
            h0, h1 = height(u0, 1), height(u1, 1)
            quad = [
                (x0, d / 2 + wave(u0), h0 * z0),
                (x1, d / 2 + wave(u1), h1 * z0),
                (x1, d / 2 + wave(u1) * (1 - z1), h1 * z1),
                (x0, d / 2 + wave(u0) * (1 - z1), h0 * z1),
            ]
            s.put(quad, [(0, 1, 2, 3)], RED if z0 == 0 else paint, True)
            s.put([(x, y + 0.02, z) for x, y, z in quad], [(3, 2, 1, 0)], paint, True)
    for side in (-1, 1):
        x = side * w / 2
        for j in range(m // 2 - 1, m):
            v0, v1 = j / m, (j + 1) / m
            quad = [
                (x, -d / 2 + d * v0, 0),
                (x, -d / 2 + d * v1, 0),
                (x, -d / 2 + d * v1, height(0, v1)),
                (x, -d / 2 + d * v0, height(0, v0)),
            ]
            s.put(quad, [(0, 1, 2, 3) if side > 0 else (3, 2, 1, 0)], paint, True)
            s.put([(a - side * 0.02, b, c) for a, b, c in quad], [(3, 2, 1, 0) if side > 0 else (0, 1, 2, 3)], paint, True)
    for k in range(bays + 1):
        u = k / bays
        x = -w / 2 + w * u
        s.rod((x, -d / 2, 0), (x, -d / 2, height(u, 0) + 0.12), 0.045, DARK, 8, cut=0.5)
        s.rod((x, -d / 2 + 0.42 * d, 0), (x, -d / 2 + 0.42 * d, ridge), 0.045, DARK, 8, cut=0.5)
        s.rod((x, -d / 2, height(u, 0)), (x, -d / 2 - 1.1, 0.0), 0.012, CREAM, 4)


def lantern(s: Shape, size=0.36, glow=7.0) -> None:
    iron = Paint("#4a3a2c", 0.4, 0.6)
    s.box((size, size, size * 0.14), iron, bevel=0.01)
    s.box((size * 0.74, size * 0.74, size * 1.2), Paint("#ffb65c", 0.4, 0, glow), (0, 0, size * 0.14))
    for x in (-1, 1):
        for y in (-1, 1):
            s.box((size * 0.1, size * 0.1, size * 1.25), iron, (x * size * 0.4, y * size * 0.4, size * 0.12))
    for z in (0.5, 0.95):
        s.box((size * 0.86, size * 0.86, size * 0.05), iron, (0, 0, size * z))
    with s.at(z=size * 1.35):
        s.turned([(size * 0.62, 0), (size * 0.4, size * 0.22), (size * 0.1, size * 0.5), (0, size * 0.58)], iron, 4, False)
    s.tube([(0.1 * math.cos(a * math.pi / 8), 0, size * 1.95 + 0.1 * math.sin(a * math.pi / 8)) for a in range(17)], 0.01, iron, 5)


def seat(s: Shape, w: float, rng) -> None:
    """A low seat on the floor with back cushions."""
    s.box((w, 0.75, 0.24), RED, cut=0.3, bevel=0.05)
    for k in range(int(w / 0.5)):
        x = -w / 2 + 0.25 + k * 0.5
        s.box((0.07, 0.756, 0.246), BLACK if k % 2 else CREAM, (x, 0, 0), skip="-z")
    n = max(1, round(w / 0.8))
    for k in range(n):
        with s.at(-w / 2 + (k + 0.5) * w / n, 0.3, 0.22, tilt=-14):
            s.box((w / n - 0.06, 0.2, 0.46), CREAM if k % 2 else RED.vary(rng), bevel=0.07, cut=0.3)


def dune_height(x, y) -> np.ndarray:
    """Flat under the camp and the track, rising behind and to the left."""
    far = np.clip((np.hypot((x + 1) * 0.72, y * 1.02) - 9.5) / 9.0, 0, 1) * np.clip((9.5 - x) / 6, 0, 1)
    back = np.clip((y - 8.5) / 9, 0, 1) * np.clip((40 - x) / 20, 0, 1)
    lift = np.maximum(far, back)
    lift = lift * lift * (3 - 2 * lift)
    ridge = 1.5 + 1.1 * np.sin(x * 0.28 + y * 0.16 + 1.2) + 0.7 * np.sin(x * 0.13 - y * 0.34)
    sharp = 0.35 * (1 - np.abs(np.sin(x * 0.33 + y * 0.21 + 0.8 * np.sin(y * 0.22))))
    return lift * (ridge + sharp * 2.2)


def build(v: Venue) -> None:
    font = st.font()
    s = v.static
    rng = random.Random(9)
    platform(s, WOOD, DARK)
    for k in range(9):
        s.cylinder(0.12, 1.2, DARK, (LEFT + 0.5 + k * 2, FRONT - 0.04, GROUND), 8)

    # The long tent at the back with seats, rugs and lanterns
    with s.at(-2.4, 4.0, 0):
        tent(s, 10.4, 3.6)
    a = v.set(-4.9, 3.9, 2.6, 0.72)
    with a.at(-4.9, 3.6, 0):
        rug(a, 4.2, 2.6, 3)
        with a.at(0, 1.25, 0.02):
            seat(a, 3.9, rng)
        with a.at(-1.9, -0.1, 0.02, 90):
            seat(a, 2.0, rng)
        with a.at(0.2, -0.2, 0.02):
            a.cylinder(0.42, 0.3, DARK, n=20)
            a.cylinder(0.55, 0.05, p.GOLD, (0, 0, 0.3), 24)
            with a.at(0.1, 0.1, 0.35):
                p.coffee_pot(a)
            for k in range(4):
                a.cylinder(0.035, 0.05, CREAM, (-0.2 + 0.1 * k, -0.22, 0.35), 8)
    b = v.set(0.2, 3.9, 2.4, 0.45)
    with b.at(0.3, 3.6, 0):
        rug(b, 3.6, 2.5, 4)
        with b.at(0, 1.25, 0.02):
            seat(b, 3.2, rng)
        with b.at(0.9, -0.3, 0.02, 20):
            b.cylinder(0.3, 0.32, WOOD, n=16)
            with b.at(0, 0, 0.32):
                lantern(b, 0.26)
    with b.at(-0.9, 2.5, 0, -120):
        person(b, p.SKINS[2], p.Paint("#2f6fb0", 0.35), 10, (66, 60))

    # Small tent for coffee on the right
    c = v.set(5.2, 4.5, 2.0, 0.6)
    with c.at(5.3, 4.5, 0):
        tent(c, 2.9, 2.3, 2.0, 1.6, 2.6, Paint("#8f2b22", 0.95), CREAM, 15, 8)
        with c.at(0, 0.2, 0):
            p.counter(c, 1.9, 0.6, 0.9, DARK, WOOD)
            for x in (-0.5, 0.0, 0.45):
                with c.at(x, 0, 0.9):
                    p.coffee_pot(c)

    # Open seats around the fire place
    d = v.set(-2.6, 0.2, 2.0, 0.26)
    with d.at(-2.5, 0.2, 0):
        rug(d, 3.4, 2.1, 6)
        with d.at(-1.15, 0.2, 0.02, 90):
            seat(d, 1.6, rng)
        for x, y in ((0.95, 0.5), (1.0, -0.45)):
            with d.at(x, y, 0.02):
                d.turned([(0.0, 0.0), (0.28, 0.0), (0.36, 0.15), (0.3, 0.3), (0, 0.34)], CREAM if y > 0 else RED, 16)

    # Lanterns on posts along the deck
    lights = []
    for x, y in ((LEFT + 0.35, FRONT + 0.35), (-3.0, FRONT + 0.35), (2.0, FRONT + 0.35), (LEFT + 0.35, -1.0)):
        s.rod((x, y, 0), (x, y, 1.9), 0.045, DARK, 8, cut=0.5)
        s.rod((x, y, 1.85), (x + 0.42, y, 1.85), 0.03, DARK, 6)
        with s.at(x + 0.38, y, 1.17):
            lantern(s, 0.28, 9)
        lights.append((x + 0.38, y, 1.3))
    for x, y, size in ((-7.4, 1.5, 0.4), (-7.0, 1.0, 0.3), (2.9, 2.0, 0.38)):
        with s.at(x, y, 0, 20):
            lantern(s, size, 8)
        lights.append((x, y, 0.5))
    rope = Paint("#d9c7a0", 0.9)
    for x0, y0, _, y1 in ((LEFT + 0.1, FRONT + 0.1, LEFT + 0.1, BACK - 0.1),):
        n = 6
        for k in range(n + 1):
            s.rod((x0, y0 + (y1 - y0) * k / n, 0), (x0, y0 + (y1 - y0) * k / n, 0.8), 0.04, DARK, 7)
            if k < n:
                ya, yb = y0 + (y1 - y0) * k / n, y0 + (y1 - y0) * (k + 1) / n
                s.tube([(x0, ya + (yb - ya) * q / 8, 0.72 - 0.9 * (q / 8) * (1 - q / 8)) for q in range(9)], 0.018, rope, 5)
    for y in DOCKS:
        dock(s, y, DARK)

    # Dunes: a mesh that carries its own light
    cut = 0.42
    nx, ny = int(50 / cut), int(40 / cut)
    xs, ys = np.linspace(-20, 30, nx + 1), np.linspace(-20, 20, ny + 1)
    gx, gy = np.meshgrid(xs, ys)
    gz = dune_height(gx, gy)
    sand = Paint("#dfae78", 0.95)
    points = [(float(x), float(y), float(GROUND + z - 0.03)) for x, y, z in zip(gx.ravel(), gy.ravel(), gz.ravel(), strict=True)]
    faces = []
    for j in range(ny):
        for i in range(nx):
            k = j * (nx + 1) + i
            if max(gz[j, i], gz[j, i + 1], gz[j + 1, i], gz[j + 1, i + 1]) > 0.02:
                faces.append((k, k + 1, k + nx + 2, k + nx + 1))
    used = sorted({i for f in faces for i in f})
    place = {old: new for new, old in enumerate(used)}
    s.put([points[i] for i in used], [tuple(place[i] for i in f) for f in faces], sand, True)
    for x, y, hh, seed in (
        (-11.5, -6.5, 3.6, 31),
        (-12.6, -5.2, 2.7, 32),
        (-5.0, -10.4, 2.9, 33),
        (4.9, 10.4, 4.0, 34),
        (6.2, 11.2, 3.2, 35),
    ):
        with s.at(x, y, GROUND + float(dune_height(np.array(x), np.array(y))) - 0.1):
            palm(s, hh, seed, Paint("#6c7f3f", 0.85))
            for k in range(5):
                with s.at(0.5 * math.cos(k * 1.3), 0.5 * math.sin(k * 1.3), 0.0):
                    for q in range(7):
                        a_ = q * 0.9
                        s.put(
                            [(-0.02, 0, 0), (0.02, 0, 0), (0.22 * math.cos(a_), 0.22 * math.sin(a_), 0.38)],
                            [(0, 1, 2)],
                            Paint("#8b9350", 0.9).vary(rng, 0.2),
                        )

    marks = v.floor_marks
    paint = Paint("#f3e6c8", 0.7)
    dock_marks(marks, font, paint, paint, False)
    for code, x, y in (("W", -6.3, -3.6), ("M", -3.2, -3.6), ("R", 0.2, -3.6), ("K", 3.5, -3.6)):
        bay(marks, font, x, y, code, paint, 2.8, 2.3)

    f = Look("floor")
    boards, _ = f.bricks(2.6, 0.22, 0.01, "#b98a5c", "#a0744a", "#3c2818", 0.41)
    grain = f.ramp(f.noise(3.0, 8, f.moved((0.5, 9, 1))), (0.3, "#9a9a9a"), (0.75, "#ffffff"))
    dust = f.ramp(f.noise(0.8, 6), (0.45, "#000000"), (0.75, "#8c8c8c"))
    v.floor = f.finish(f.mix(dust, f.mix(1.0, boards, grain, "MULTIPLY"), "#dcae7c"), 0.75)

    g = Look("ground")
    ripples = g.wave(1.9, 5.5, g.moved((1, 0.55, 1), 24), 3)
    sand_color = g.ramp(g.noise(0.5, 7), (0.3, "#d3a06b"), (0.7, "#e6b985"))
    far = g.node("VectorMath", operation="LENGTH")
    g.set(far.inputs[0], g.moved((0.72 / 9.5, 1.02 / 9.5, 0), shift=(0.08, 0, 0)))
    near = g.ramp(far.outputs["Value"], (0.72, "#ffffff"), (1.02, "#000000"))
    ripples = g.mix(near, "#808080", ripples)
    v.ground = g.finish(g.mix(0.14, sand_color, g.ramp(ripples, (0.2, "#a9743f"), (0.8, "#f6d3a2"))), 0.95, ripples, 0.5, 0.05)
    # Tyre tracks where the trucks turn
    t = v.ground_marks
    track = Paint("#b98552", 1.0)
    for x in (19.2, 20.9, 22.3, 24.0):
        for k in range(130):
            y = -20 + k * 0.31
            t.box((0.24, 0.17, 0.001), track.vary(rng, 0.1), (x + 0.12 * math.sin(y * 0.3), y, GROUND + 0.003), skip="-z")

    st.sky((0.72, 0.78, 1.0), 0.42)
    st.sun((0.95, 0.35, -0.62), 3.6, (1, 0.72, 0.46), 2.5)
    for x, y, z in lights:
        st.bulb((x, y, z), 10, (1, 0.62, 0.28), 0.1)
    v.exposure = 1.0
    v.page = {
        "background": "#e7bd8c",
        "dark": False,
        "light": {
            "sun": [0.95, 0.35, -0.62],
            "sunColor": "#ffc58c",
            "sunPower": 3.0,
            "sky": "#cfd8ff",
            "earth": "#c08a58",
            "skyPower": 1.15,
            "shadow": 0.42,
        },
        "lots": {"W": [-6.3, -3.6, 0], "M": [-3.2, -3.6, 0], "R": [0.2, -3.6, 0], "K": [3.5, -3.6, 0], "X": [3.9, 0.9, 0]},
        "extra": [[1.2, 0.3, 0], [-6.9, -1.0, 0], [5.0, 2.4, 0]],
        "people": [
            {"path": [[0.2, 1.2], [3.0, -1.2], [5.6, 2.2], [3.0, -1.2]], "skin": 0, "carries": "hand_box", "pace": 0.8},
            {"path": [[6.2, 2.9], [6.2, -0.6], [-5.6, -1.5], [6.2, -0.6]], "skin": 1, "carries": "trolley", "pace": 0.75},
            {"path": [[-6.4, 0.2], [-5.0, 1.4]], "skin": 2, "carries": None, "pace": 0.5},
        ],
    }
