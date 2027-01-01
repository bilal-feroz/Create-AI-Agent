"""A concert stage on a pier, late at night. Work lights are on, the sea is black."""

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
    bay,
    dock,
    dock_marks,
    palm,
    person,
    planter,
    platform,
    road,
    string_lights,
)
from shape import Paint

WOOD = Paint("#8d6f52", 0.8)
DARK = Paint("#16181b", 0.6)
COLORS = ["#ff3d8b", "#ff7a3d", "#ffb13d", "#8b4dff", "#3d7bff", "#25c9e8"]


def led_wall(s, x, y, z, w, h, n, m, rng) -> None:
    """Sunset bars on a wall of light panels."""
    s.box((w + 0.16, 0.2, h + 0.16), DARK, (x, y, z - 0.08), cut=0.6, bevel=0.02)
    cw, ch = w / n, h / m
    for i in range(n):
        for j in range(m):
            u, v = (i + 0.5) / n - 0.5, (j + 0.5) / m
            inside = math.hypot(u * w, (v - 0.42) * h) < h * 0.36
            if inside:
                color, glow = ("#ffd05a" if v > 0.5 else "#ff8a4a"), 2.6
                if v < 0.42 and j % 2:
                    color, glow = "#7a2f9e", 1.5
            else:
                color, glow = ("#5a2bd0" if v > 0.66 else "#a02fb8" if v > 0.36 else "#1f5bd6"), 1.5
            s.sheet(
                (x - w / 2 + i * cw + 0.008, y - 0.104, z + j * ch + 0.008),
                (cw - 0.016, 0, 0),
                (0, 0, ch - 0.016),
                Paint(color, 0.4, 0, glow * rng.uniform(0.85, 1.1)),
            )


def speaker(s, n=5) -> None:
    for k in range(n):
        with s.at(0, 0.05 * k * 0.4, -0.3 * k, tilt=-3 * k):
            s.box((0.95, 0.5, 0.28), DARK, (0, 0, -0.28), bevel=0.02)
            s.box((0.86, 0.02, 0.22), Paint("#2c3035", 0.7), (0, -0.25, -0.25))


def build(v: Venue) -> None:
    font = st.font()
    s = v.static
    rng = random.Random(5)
    platform(s, Paint("#5f4a38", 0.85), Paint("#3c2f26", 0.8))
    for k in range(10):
        for y, x in ((FRONT - 0.05, LEFT + 0.4 + k * 1.8), (BACK + 0.05, LEFT + 0.4 + k * 1.8)):
            s.cylinder(0.14, 1.5, Paint("#3f342b", 0.9), (x, y, GROUND - 0.35), 10)

    # The stage
    top, x0, x1, y0, y1 = 0.9, -6.4, 2.0, 1.6, 5.6
    cx, w, d = (x0 + x1) / 2, x1 - x0, y1 - y0
    s.box((w, d, top), DARK, (cx, (y0 + y1) / 2, 0), cut=0.4, skip="-z+z")
    s.sheet((x0, y0, top), (w, 0, 0), (0, d, 0), Paint("#26292d", 0.35), 0.28)
    s.box((w, 0.03, 0.06), Paint("#ffd000", 0.4, 0, 1.2), (cx, y0 - 0.015, top - 0.08), cut=0.5)
    for k in range(4):
        s.box((1.3, 0.28, 0.06), Paint("#3a3e43", 0.6), (x1 - 1.1, y0 - 0.16 - k * 0.28, top - 0.28 - k * 0.2))
    z = 4.6
    for x in (x0 + 0.1, x1 - 0.1):
        for y in (y0 + 0.2, y1 - 0.1):
            p.truss(s, (x, y, top), (x, y, z), 0.32)
    for y in (y0 + 0.2, y1 - 0.1):
        p.truss(s, (x0 - 0.5, y, z + 0.16), (x1 + 0.5, y, z + 0.16), 0.32)
    for x in (x0 + 0.1, cx, x1 - 0.1):
        p.truss(s, (x, y0 + 0.3, z + 0.16), (x, y1 - 0.2, z + 0.16), 0.3)
    for k in range(8):
        with s.at(x0 + 0.6 + k * (w - 1.2) / 7, y0 + 0.2, z):
            p.spotlight(s, 90 + rng.uniform(-30, 30), rng.uniform(5, 25), 10, ["#ffe2b0", "#8fd3ff", "#ff9ad0"][k % 3])
    for k in range(5):
        with s.at(x0 + 0.9 + k * 1.65, y1 - 1.0, top):
            s.box((0.34, 0.34, 0.16), DARK, bevel=0.03)
            with s.at(0, 0, 0.34, tilt=-30):
                s.box((0.24, 0.24, 0.3), DARK, (0, 0, -0.1), bevel=0.04)
                s.sheet((-0.09, -0.09, 0.205), (0.18, 0, 0), (0, 0.18, 0), Paint(COLORS[k], 0.3, 0, 9))

    # Things on the stage that go one after the other
    a = v.set(-1.1, 4.6, 2.6, 0.45)
    led_wall(a, -0.55, y1 - 0.35, top + 0.35, 2.6, 2.9, 12, 13, rng)
    b = v.set(-3.9, 4.6, 2.9, 0.68)
    led_wall(b, -3.5, y1 - 0.35, top + 0.35, 3.0, 2.9, 14, 13, rng)
    c = v.set(-2.2, 2.9, 1.5, 0.2)
    with c.at(-2.1, 3.5, top):
        c.cylinder(1.25, 0.16, Paint("#33373c", 0.5), n=28)
        for x, y, r, hh, color in (
            (-0.45, 0.2, 0.2, 0.34, "#c5283d"),
            (0.42, 0.24, 0.24, 0.42, "#c5283d"),
            (0.0, -0.22, 0.34, 0.56, "#c5283d"),
            (-0.62, -0.32, 0.17, 0.5, "#c5283d"),
        ):
            c.cylinder(r, hh, Paint(color, 0.3), (x, y, 0.16), 18)
            c.cylinder(r * 0.96, 0.01, Paint("#f2efe8", 0.5), (x, y, 0.16 + hh), 18)
        for x, y, zz in ((-0.85, 0.1, 1.0), (0.85, 0.05, 1.05), (0.72, -0.45, 0.85)):
            c.rod((x, y, 0.16), (x, y, zz), 0.014, p.STEEL, 6)
            with c.at(x, y, zz, tilt=10):
                c.cylinder(0.24, 0.012, p.GOLD, n=18)
    with c.at(0.5, 2.7, top, 200):
        person(c, p.SKINS[0], p.Paint("#f4f4f2", 0.35), 10, (55, 60))
    e = v.set(-5.9, 1.2, 1.3, 0.3)
    f = v.set(1.6, 1.2, 1.3, 0.85)
    for shape, x in ((e, x0 - 0.05), (f, x1 + 0.05)):
        with shape.at(x, y0 - 0.15, z - 0.1):
            speaker(shape, 6)
        shape.box((0.9, 0.7, 0.55), DARK, (x + (0.1 if x < 0 else -0.1), y0 - 0.5, 0), bevel=0.02, cut=0.4)
        shape.box((0.9, 0.7, 0.55), DARK, (x + (0.1 if x < 0 else -0.1), y0 - 0.5, 0.56), bevel=0.02, cut=0.4)

    # Bar with an awning, behind the docks
    g = v.set(5.0, 4.6, 1.8, 0.55)
    with g.at(5.1, 4.75):
        g.box((2.6, 1.5, 1.0), Paint("#1d5a6b", 0.6), cut=0.35)
        g.box((2.8, 1.7, 0.06), Paint("#f0e6d2", 0.4), (0, 0, 1.0), cut=0.4, bevel=0.01)
        for x in (-1.25, 1.25):
            for y in (-0.75, 0.75):
                g.rod((x, y, 1.0), (x, y, 2.5), 0.03, p.WHITE, 8)
        for k in range(8):
            paint = Paint("#f2c230", 0.8) if k % 2 == 0 else Paint("#f6f1e6", 0.8)
            x = -1.4 + k * 0.35
            g.sheet((x, -1.25, 2.36), (0.35, 0, 0), (0, 1.25, 0.4), paint, 0.4)
            g.sheet((x, 0, 2.76), (0.35, 0, 0), (0, 0.95, -0.3), paint, 0.4)
            g.sheet((x, -1.25, 2.18), (0.35, 0, 0), (0, 0, 0.18), paint)
        for k in range(6):
            g.cylinder(0.05, 0.28, Paint(["#2f7f4f", "#b56a2a", "#e8e2d2"][k % 3], 0.2), (-0.9 + k * 0.34, 0.3, 1.06), 8)
        for x in (-0.8, 0.0, 0.8):
            g.ball(0.07, Paint("#ffd9a0", 0.4, 0, 16), (x, -0.7, 2.25), 8, 6)

    # Poles with warm bulbs around the deck
    poles = [(LEFT + 0.25, FRONT + 0.3), (LEFT + 0.25, 0.2), (-2.6, FRONT + 0.3), (3.3, FRONT + 0.3), (LEFT + 0.25, BACK - 0.3)]
    for x, y in poles:
        s.cylinder(0.05, 3.2, DARK, (x, y, 0), 8)
        s.cylinder(0.16, 0.1, DARK, (x, y, 0), 10)
    hung = []
    tops = {k: (x, y, 3.15) for k, (x, y) in enumerate(poles)}
    for i, j in ((0, 1), (1, 4), (0, 2), (2, 3)):
        hung += string_lights(s, tops[i], tops[j], 0.45, 11, 14)
    rail = Paint("#c9ccd0", 0.4, 0.5)
    for x0_, y0_, x1_, y1_ in ((LEFT + 0.1, FRONT + 0.1, LEFT + 0.1, BACK - 0.1), (LEFT + 0.1, BACK - 0.1, RIGHT - 3.4, BACK - 0.1)):
        for zz in (0.45, 0.95):
            s.rod((x0_, y0_, zz), (x1_, y1_, zz), 0.022, rail, 6, cut=0.6)
        n = 9
        for k in range(n + 1):
            s.rod(
                (x0_ + (x1_ - x0_) * k / n, y0_ + (y1_ - y0_) * k / n, 0),
                (x0_ + (x1_ - x0_) * k / n, y0_ + (y1_ - y0_) * k / n, 0.97),
                0.022,
                rail,
                6,
            )
    for y in DOCKS:
        dock(s, y)
    for x, y, t in ((-7.5, 2.6, 92), (-7.5, 4.2, 88), (3.2, 5.2, 2)):
        with s.at(x, y, 0, t):
            p.flight_case(s, 1.25, 0.65, 0.8)

    # The quay with two palms, and a boat on the water
    for x, y, hh, seed in ((11.0, -9.5, 3.4, 4), (11.2, 10.2, 3.8, 6)):
        with s.at(x, y, GROUND):
            planter(s, Paint("#d8d2c6", 0.8), 1.3, 0.55)
            with s.at(z=0.55):
                palm(s, hh, seed, Paint("#4f7a45", 0.8))
    with s.at(-2.5, -9.6, GROUND + 0.02, 8):
        hull = [(-2.6, -0.5), (-2.2, -0.75), (1.4, -0.75), (2.9, 0), (1.4, 0.75), (-2.2, 0.75), (-2.6, 0.5)]
        s.plate(hull, 0.5, Paint("#7a5236", 0.5), Paint("#6a452c", 0.6))
        s.plate([(x * 0.86, y * 0.72) for x, y in hull], 0.54, Paint("#b98a55", 0.6), Paint("#8a5f3a", 0.6))
        for x in (-1.7, 0.5):
            for y in (-0.45, 0.45):
                s.rod((x, y, 0.5), (x, y, 1.7), 0.03, Paint("#d8c39a", 0.6), 6)
        s.box((2.6, 1.2, 0.05), Paint("#efe7d4", 0.9), (-0.6, 0, 1.7), cut=0.5)
        s.ball(0.07, Paint("#ffd9a0", 0.4, 0, 20), (-0.6, 0, 1.58), 8, 6)

    marks = v.floor_marks
    dock_marks(marks, font, Paint("#ffd000", 0.6), Paint("#ffd000", 0.6))
    for code, x, y in (("W", -6.2, -3.5), ("B", -3.0, -3.3), ("L", 0.3, -3.5), ("G", 3.1, -3.5)):
        bay(marks, font, x, y, code, Paint("#ffd000", 0.6), 2.6, 2.3 if code != "B" else 3.4)
    road(v.ground_marks, font, Paint("#dcdcd6", 0.8))

    deck = Look("floor")
    boards, _ = deck.bricks(3.2, 0.19, 0.008, "#a5835f", "#8a6a4b", "#2c2119", 0.37)
    grain = deck.ramp(deck.noise(3.0, 8, deck.moved((0.5, 9, 1))), (0.3, "#8f8f8f"), (0.75, "#ffffff"))
    v.floor = deck.finish(deck.mix(1.0, boards, grain, "MULTIPLY"), 0.55)

    ground = Look("ground")
    quay, _ = ground.bricks(1.6, 0.8, 0.014, "#8f8b84", "#7f7b75", "#55524d", 0.5)
    split = ground.node("SeparateXYZ")
    ground.set(split.inputs[0], ground.pos)
    step = ground.node("Math", operation="GREATER_THAN")
    ground.set(step.inputs[0], split.outputs[0])
    step.inputs[1].default_value = RIGHT - 0.1
    waves = ground.noise(1.1, 7, ground.moved((1, 1.7, 1), 20))
    water = ground.ramp(waves, (0.35, "#04121c"), (0.7, "#0b2a3a"))
    rough = ground.ramp(step.outputs[0], (0.0, "#1c1c1c"), (1.0, "#d8d8d8"))
    v.ground = ground.finish(ground.mix(step.outputs[0], water, quay), rough, waves, 0.55, 0.16)

    st.sky((0.20, 0.30, 0.62), 0.26)
    st.sun((0.55, 0.5, -1.0), 0.55, (0.62, 0.74, 1.0), 4)
    st.area((-1.0, -9.5, 9.5), (4, 2), 900, (1, 0.9, 0.76), (0.1, 0.8, -0.95))
    st.area((7.5, -7.5, 8.5), (3, 2), 420, (1, 0.9, 0.76), (-0.3, 0.7, -1.0))
    st.area((14.5, 0.0, 9.5), (7, 3), 620, (1, 0.86, 0.66), (0.0, 0.0, -1.0))
    st.area((-2.2, y1 - 0.8, 2.6), (5.5, 2.4), 170, (0.85, 0.35, 0.95), (0, -1, -0.25))
    for x, y, zz in hung[::3]:
        st.bulb((x, y, zz - 0.2), 9)
    st.bulb((5.1, 4.1, 2.1), 24)
    st.bulb((-3.1, -9.6, GROUND + 1.3), 22)
    v.exposure = 1.25
    v.page = {
        "background": "#07141d",
        "dark": True,
        "light": {
            "sun": [0.25, 0.75, -1.0],
            "sunColor": "#ffe3bd",
            "sunPower": 1.75,
            "sky": "#6f88c8",
            "earth": "#5a4636",
            "skyPower": 1.25,
            "shadow": 0.45,
        },
        "water": [-20, -20, RIGHT - 0.1, 20],
        "lots": {"W": [-6.2, -3.5, 0], "B": [-3.0, -3.3, 0], "L": [0.3, -3.5, 0], "G": [3.1, -3.5, 0], "X": [3.7, 1.4, 15]},
        "extra": [[3.4, -0.4, 0], [-6.9, -0.6, 0], [-1.4, 0.2, 0]],
        "people": [
            {"path": [[2.6, 0.4], [-5.6, 0.3], [-5.6, -0.9], [2.6, -0.8]], "skin": 2, "carries": "flight_case", "pace": 0.75},
            {"path": [[6.2, 3.0], [6.2, -1.0], [5.0, 2.4]], "skin": 1, "carries": "hand_box", "pace": 0.85},
            {"path": [[-4.6, -1.3], [1.6, -1.4]], "skin": 0, "carries": None, "pace": 0.6},
        ],
    }
