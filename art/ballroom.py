"""A hotel ballroom after lunch. Warm walls, tall windows, and a wedding at night."""

import math
import random

import props as p
import studio as st
from scenery import (
    BACK,
    DOCKS,
    FRONT,
    GROUND,
    LEFT,
    RIGHT,
    Look,
    Venue,
    arch_outline,
    bay,
    bush,
    dock,
    dock_marks,
    palm,
    person,
    planter,
    platform,
    road,
)
from shape import Paint, Shape

WALL = Paint("#e9dcc6", 0.75)
TRIM = Paint("#f6efe1", 0.55)
CLOTH = Paint("#fbf7ef", 0.95)
DRAPE = Paint("#8c2f45", 0.9)


def drape(s: Shape, w, h, paint: Paint, folds=7, depth=0.07) -> None:
    """A hanging cloth with folds, seen from the front (-y)."""
    n = folds * 6
    row = [(-w / 2 + w * i / n, -depth * (0.5 + 0.5 * math.sin(2 * math.pi * folds * i / n))) for i in range(n + 1)]
    levels = 8
    points = [(x, y, h * j / levels) for j in range(levels + 1) for x, y in row]
    k = n + 1
    s.put(points, [(j * k + i, j * k + i + 1, (j + 1) * k + i + 1, (j + 1) * k + i) for j in range(levels) for i in range(n)], paint, True)


def dining_table(s: Shape, chairs=8, flowers=True) -> None:
    r, n = 0.92, 48

    def ring(radius, z, wave):
        angles = [2 * math.pi * i / n for i in range(n)]
        return [((radius + wave * math.sin(12 * a)) * math.cos(a), (radius + wave * math.sin(12 * a)) * math.sin(a), z) for a in angles]

    rows = [
        ring(r + 0.07, 0.01, 0.045),
        ring(r + 0.035, 0.4, 0.025),
        ring(r, 0.74, 0.0),
        ring(r - 0.02, 0.76, 0.0),
        ring(r * 0.5, 0.762, 0.0),
    ]
    points = [q for row in rows for q in row]
    faces = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(4) for i in range(n)]
    s.put(points, faces, CLOTH, True)
    s.put(rows[-1], [tuple(range(n))], CLOTH)
    for i in range(chairs):
        with s.at(turn=i * 360 / chairs):
            with s.at(0, 1.28, 0):
                p.gold_chair(s, folded=False)
    if flowers:
        rng = random.Random(chairs)
        s.cylinder(0.07, 0.3, p.GOLD, (0, 0, 0.76), 12, top=0.11)
        for _ in range(26):
            a, u = rng.uniform(0, 6.28), rng.uniform(0, 0.2)
            s.ball(
                rng.uniform(0.045, 0.075),
                Paint(rng.choice(["#e9a9b4", "#f6e4dc", "#c9556d", "#6f8a4f"]), 0.9),
                (u * math.cos(a), u * math.sin(a), 1.1 + 0.16 * (1 - u * 5) + rng.uniform(-0.03, 0.03)),
                7,
                5,
            )
        for i in range(chairs):
            a = math.pi / 2 + i * 2 * math.pi / chairs
            s.cylinder(0.11, 0.012, Paint("#ffffff", 0.2), (0.68 * math.cos(a), 0.68 * math.sin(a), 0.764), 14)


def chandelier(s: Shape, z_top: float, drop: float, r=0.75) -> tuple:
    z = z_top - drop
    s.rod((0, 0, z + 0.3), (0, 0, z_top), 0.014, p.GOLD, 6)
    for rr, zz, n in ((r, z, 14), (r * 0.6, z + 0.3, 9)):
        s.tube([(rr * math.cos(a * math.pi / 16), rr * math.sin(a * math.pi / 16), zz) for a in range(33)], 0.022, p.GOLD, 6)
        for k in range(n):
            a = 2 * math.pi * k / n
            x, y = rr * math.cos(a), rr * math.sin(a)
            s.cylinder(0.018, 0.09, Paint("#fff8e8", 0.5), (x, y, zz + 0.02), 6)
            s.ball((0.026, 0.026, 0.045), Paint("#ffdca0", 0.4, 0, 22), (x, y, zz + 0.15), 7, 5)
            s.ball(0.02, Paint("#ffffff", 0.1), (x, y, zz - 0.07), 6, 4)
            s.rod((0, 0, z + 0.34), (x, y, zz), 0.008, p.GOLD, 4)
    return z


def build(v: Venue) -> None:
    font = st.font()
    s = v.static
    h = 4.6
    top = Paint("#b9ab93", 0.9)
    s.box((RIGHT - LEFT + 0.3, 0.3, h), WALL, (-0.15, BACK + 0.15, 0), cut=0.3, faces={"+z": top}, skip="-z")
    s.box((0.3, BACK - FRONT, h), WALL, (LEFT - 0.15, 0, 0), cut=0.3, faces={"+z": top}, skip="-z")
    stone = Paint("#d9cdb8", 0.85)
    s.box((RIGHT - LEFT + 0.3, 0.3, -GROUND), stone, (-0.15, BACK + 0.15, GROUND), cut=0.5, skip="+z-z")
    s.box((0.3, BACK - FRONT, -GROUND), stone, (LEFT - 0.15, 0, GROUND), cut=0.5, skip="+z-z")
    platform(s, stone, Paint("#c2b397", 0.8))
    # Skirting, a rail and a cornice along both walls
    for z, t, hh in ((0, 0.05, 0.26), (1.05, 0.035, 0.07), (h - 0.3, 0.12, 0.3)):
        s.box((RIGHT - LEFT, t, hh), TRIM, (0, BACK - t / 2, z), cut=0.4)
        s.box((t, BACK - FRONT, hh), TRIM, (LEFT + t / 2, 0, z), cut=0.4)

    def window(at, turn) -> None:
        with s.at(*at, turn=turn):
            with s.at(0, -0.01, 0.4, tilt=90):
                s.plate(arch_outline(1.55, 3.3), 0.05, TRIM)
            with s.at(0, -0.065, 0.5, tilt=90):
                s.plate(arch_outline(1.3, 3.06), 0.01, Paint("#fff3da", 0.3, 0, 2.3))
            for x in (-0.22, 0.22):
                s.box((0.03, 0.03, 2.9), TRIM, (x, -0.09, 0.5))
            for z in (1.2, 1.95, 2.7):
                s.box((1.3, 0.03, 0.03), TRIM, (0, -0.09, z))
            for side in (-1, 1):
                with s.at(side * 0.98, -0.1, 0.03):
                    drape(s, 0.5, 3.85, DRAPE, 4, 0.1)
            s.rod((-1.35, -0.16, 3.92), (1.35, -0.16, 3.92), 0.03, p.GOLD, 8)

    for y in (-3.9, -0.3, 3.3):
        window((LEFT, y, 0), 90)
    window((3.1, BACK, 0), 0)
    # A double door to the service corridor
    s.box((2.1, 0.08, 2.75), TRIM, (6.5, BACK - 0.03, 0))
    for x in (6.03, 6.97):
        s.box((0.88, 0.05, 2.55), Paint("#7b4b2e", 0.45), (x, BACK - 0.09, 0), cut=0.4)
        for z in (0.25, 1.35):
            s.box((0.56, 0.02, 0.9), Paint("#8d5a39", 0.45), (x, BACK - 0.12, z))
        s.ball(0.04, p.GOLD, (x + (0.32 if x < 6.5 else -0.32), BACK - 0.16, 1.15), 8, 6)
    # Wall lamps
    lamps = [(1.45, BACK - 0.14, 2.3), (4.75, BACK - 0.14, 2.3), (LEFT + 0.14, 1.5, 2.3), (LEFT + 0.14, -2.1, 2.3)]
    for x, y, z in lamps:
        s.box((0.1, 0.1, 0.3), p.GOLD, (x, y, z - 0.25))
        s.cylinder(0.09, 0.2, Paint("#ffe7c0", 0.5, 0, 5), (x, y, z), 12, top=0.06)

    # The small stage at the back
    s.box((5.6, 2.3, 0.45), Paint("#6b3d2a", 0.5), (-4.4, BACK - 1.2, 0), cut=0.35, skip="-z")
    s.box((5.64, 0.04, 0.05), p.GOLD, (-4.4, BACK - 2.36, 0.4), cut=0.5)
    with s.at(-4.4, BACK - 0.05, 0.45):
        drape(s, 5.2, 3.6, Paint("#f1e6d4", 0.9), 22, 0.12)
    a = v.set(-4.4, 4.6, 2.8, 0.75)
    with a.at(-4.4, BACK - 0.8, 0.45):
        arch = [(1.15 * math.cos(math.pi * k / 16), 0, 1.35 + 1.15 * math.sin(math.pi * k / 16)) for k in range(17)]
        path = [(1.15, 0, 0), *arch, (-1.15, 0, 0)]
        a.tube(path, 0.05, p.GOLD, 8)
        rng = random.Random(3)
        for x, y, z in path[1:-1]:
            for _ in range(15):
                a.ball(
                    rng.uniform(0.06, 0.13),
                    Paint(rng.choice(["#e9a9b4", "#f7ebe4", "#f2c9c9", "#7d9460", "#c9556d"]), 0.95),
                    (x + rng.gauss(0, 0.1), y + rng.gauss(0, 0.1), z + rng.gauss(0, 0.1)),
                    7,
                    5,
                )
        for x in (-0.45, 0.45):
            with a.at(x, 0.15, 0, 180):
                a.box((0.72, 0.62, 0.42), Paint("#efe2cc", 0.9), bevel=0.06, cut=0.3)
                a.box((0.72, 0.16, 0.75), Paint("#efe2cc", 0.9), (0, -0.25, 0.3), bevel=0.06, cut=0.3)

    # Tables go one after the other
    b = v.set(-4.9, 0.7, 2.0, 0.5)
    with b.at(-5.2, 0.6, 0, 10):
        dining_table(b, 8)
    c = v.set(-1.3, 1.9, 2.0, 0.28)
    with c.at(-1.3, 1.7, 0, 0):
        dining_table(c, 5, False)
    with c.at(0.3, 1.2, 0, 160):
        person(c, p.SKINS[2], p.Paint("#2f6fb0", 0.35), 12, (60, 66))
    d = v.set(1.9, 3.9, 2.0, 0.64)
    with d.at(1.9, 3.7, 0, 20):
        dining_table(d, 7)

    # Serving trolley and plants
    with s.at(4.9, 5.0, 0, 5):
        s.box((1.9, 0.65, 0.9), CLOTH, cut=0.3, skip="-z")
        for x in (-0.6, 0, 0.6):
            with s.at(x, 0, 0):
                s.turned([(0.22, 0.9), (0.22, 0.94), (0.17, 1.06), (0.03, 1.12), (0, 1.15)], p.STEEL, 16)
    for x, y, k in ((LEFT + 0.6, BACK - 0.6, 2), (LEFT + 0.6, FRONT + 0.7, 5)):
        with s.at(x, y, 0):
            planter(s, p.GOLD, 0.5, 0.5)
            with s.at(z=0.5, scale=0.55):
                palm(s, 1.6, k, Paint("#4f7a3f", 0.8))
    lights = []
    for x, y in ((-4.9, 2.2), (0.6, 3.1)):
        with s.at(x, y, 0):
            lights.append((x, y, chandelier(s, 5.3, 1.5, 0.85)))
    for y in DOCKS:
        dock(s, y, p.GOLD)

    for k, (x, y) in enumerate(((-7.2, -9.2), (-2.6, -9.2), (2.0, -9.2), (6.6, -9.2), (-12.0, -4.0), (-12.0, 2.5))):
        with s.at(x, y, GROUND):
            planter(s, Paint("#efe5d3", 0.8), 1.2, 0.55)
            with s.at(z=0.55):
                palm(s, 2.5 + 0.3 * (k % 2), k + 20, Paint("#5f8342", 0.8))
    for k in range(3):
        with s.at(-4.9 + k * 4.6, -9.2, GROUND):
            bush(s, 2.7, 0.8, 0.6, k + 9)

    marks = v.floor_marks
    gold = Paint("#e6c98e", 0.6)
    dock_marks(marks, font, gold, gold, False)
    for code, x, y in (("R", -6.2, -3.6), ("H", -2.9, -3.6), ("K", 0.5, -3.6), ("W", 3.5, -3.6)):
        bay(marks, font, x, y, code, gold, 2.7 if code != "H" else 3.2, 2.3)
    road(v.ground_marks, font, Paint("#fbf6ea", 0.8))

    # Carpet with a diamond pattern and a parquet border near the docks
    f = Look("floor")
    diamonds, gap = f.bricks(0.8, 0.8, 0.02, "#24505a", "#1f4650", "#c9a768", 0.0, f.moved(turn=45))
    inner = f.ramp(f.wave(1.25, 0.0, f.moved(turn=45), 0), (0.0, "#2a5a64"), (1.0, "#1d434d"))
    carpet = f.mix(0.4, diamonds, inner)
    carpet = f.mix(0.25, carpet, f.ramp(f.noise(40, 2), (0.3, "#153239"), (0.7, "#37707b")))
    parquet, _ = f.bricks(0.9, 0.13, 0.004, "#b07b4a", "#94633a", "#4a2f1b", 0.33)
    split = f.node("SeparateXYZ")
    f.set(split.inputs[0], f.pos)
    step = f.node("Math", operation="GREATER_THAN")
    f.set(step.inputs[0], split.outputs[0])
    step.inputs[1].default_value = 5.6
    v.floor = f.finish(f.mix(step.outputs[0], carpet, parquet), f.ramp(step.outputs[0], (0.0, "#f0f0f0"), (1.0, "#7a7a7a")))

    g = Look("ground")
    stones, _ = g.bricks(0.9, 0.45, 0.01, "#e6d9c2", "#dccdb3", "#b9aa8f", 0.5)
    stones = g.mix(0.25, stones, g.ramp(g.noise(0.4, 6), (0.35, "#cdbd9f"), (0.65, "#f2e8d5")))
    drive, _ = g.bricks(0.5, 0.25, 0.01, "#bcae98", "#ab9d87", "#8b7e6a", 0.5, g.moved(turn=45))
    split = g.node("SeparateXYZ")
    g.set(split.inputs[0], g.pos)
    step = g.node("Math", operation="GREATER_THAN")
    g.set(step.inputs[0], split.outputs[0])
    step.inputs[1].default_value = RIGHT
    v.ground = g.finish(g.mix(step.outputs[0], stones, drive), 0.85)

    st.sky((1.0, 0.95, 0.87), 0.6)
    st.sun((0.7, 0.3, -1.0), 2.3, (1, 0.9, 0.74), 5)
    for x, y, z in lights:
        st.bulb((x, y, z + 0.1), 90, (1, 0.8, 0.52), 0.4)
    for x, y, z in lamps:
        st.bulb((x + (0.1 if x < -8 else 0), y - (0.1 if x > -8 else 0), z + 0.3), 14, (1, 0.78, 0.5), 0.06)
    v.exposure = 1.0
    v.page = {
        "background": "#efe6d6",
        "dark": False,
        "light": {
            "sun": [0.7, 0.3, -1.0],
            "sunColor": "#ffe6c2",
            "sunPower": 2.3,
            "sky": "#fff2df",
            "earth": "#a88d6b",
            "skyPower": 1.6,
            "shadow": 0.3,
        },
        "lots": {"R": [-6.2, -3.6, 0], "H": [-2.9, -3.6, 0], "K": [0.5, -3.6, 0], "W": [3.5, -3.6, 0], "X": [3.6, 1.0, 10]},
        "extra": [[3.9, 2.9, 0], [-7.0, -1.4, 0], [-3.0, -1.2, 0]],
        "people": [
            {"path": [[-2.9, 0.2], [2.4, -0.9], [4.4, 2.4], [2.4, -0.9]], "skin": 0, "carries": "hand_box", "pace": 0.8},
            {"path": [[6.2, 3.2], [6.2, -0.4], [-3.0, -1.3], [6.2, -0.4]], "skin": 1, "carries": "trolley", "pace": 0.75},
            {"path": [[-6.6, -1.7], [-3.6, -1.7]], "skin": 2, "carries": None, "pace": 0.55},
        ],
    }
