"""Exhibition hall 01, early evening. Stands come down under a truss."""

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
    bush,
    dashes,
    dock,
    dock_marks,
    lamp_post,
    palm,
    person,
    planter,
    platform,
    road,
)
from shape import Paint, Shape

WALL = Paint("#dcdad4", 0.8)
CONCRETE = Paint("#c6c4bd", 0.85)
CARPETS = {"teal": "#2f7f86", "clay": "#c65f3c", "navy": "#30466b", "sand": "#d8b36a"}


def stand(s: Shape, font, name: str, color: str, w=3.0, d=2.3, walls="bl", items=True) -> None:
    """An exhibition stand. walls: which of back, left and right still stand."""
    paint = Paint(color, 0.7)
    s.box((w, d, 0.05), Paint(color, 0.95), cut=0.35, skip="-z")
    h = 2.3
    if "b" in walls:
        s.box((w, 0.07, h), p.PANEL, (0, d / 2 - 0.035, 0), cut=0.35)
        s.box((w, 0.16, 0.42), paint, (0, d / 2 - 0.08, h), cut=0.35)
        with s.at(0, d / 2 - 0.165, h + 0.21, tilt=90):
            s.text(name, 0.34, Paint("#ffffff", 0.5), font, 0.012)
        for k in range(1, 3):
            s.box((0.02, 0.01, h), p.GREY, (-w / 2 + k * w / 3, d / 2 - 0.075, 0), cut=0.5)
    if "l" in walls:
        s.box((0.07, d - 0.07, h), p.PANEL, (-w / 2 + 0.035, -0.035, 0), cut=0.35)
    if "r" in walls:
        s.box((0.07, d - 0.07, h), p.PANEL, (w / 2 - 0.035, -0.035, 0), cut=0.35)
    if items:
        with s.at(w / 2 - 0.8, -d / 2 + 0.45, 0.05):
            p.counter(s, 1.2, 0.5, 0.95, paint, Paint("#f4f3ef", 0.4))
        s.box((1.1, 0.05, 0.64), p.BLACK, (0.2, d / 2 - 0.1, 1.15), bevel=0.01)
        s.sheet((-0.31, d / 2 - 0.128, 1.19), (1.02, 0, 0), (0, 0, 0.56), Paint("#9fc7d6", 0.2, 0, 0.7))
        with s.at(-w / 2 + 0.7, -0.1, 0.05):
            p.stool(s, Paint("#f4f3ef", 0.4), p.STEEL)


def build(v: Venue) -> None:
    font = st.font()
    s = v.static
    rng = random.Random(11)

    # Walls, cut open towards the viewer
    h = 4.3
    s.box((RIGHT - LEFT + 0.3, 0.3, h), WALL, (-0.15, BACK + 0.15, 0), cut=0.3, faces={"+z": Paint("#a9a7a0", 0.9)}, skip="-z")
    s.box((0.3, BACK - FRONT, h), WALL, (LEFT - 0.15, 0, 0), cut=0.3, faces={"+z": Paint("#a9a7a0", 0.9)}, skip="-z")
    s.box((RIGHT - LEFT + 0.3, 0.3, -GROUND), CONCRETE, (-0.15, BACK + 0.15, GROUND), cut=0.5, skip="+z-z")
    s.box((0.3, BACK - FRONT, -GROUND), CONCRETE, (LEFT - 0.15, 0, GROUND), cut=0.5, skip="+z-z")
    platform(s, CONCRETE, Paint("#a7a59f", 0.8))
    for x in (-2.85, 0.1, 2.95, 5.65):
        s.box((0.34, 0.16, h), Paint("#cfcdc6", 0.8), (x, BACK - 0.08, 0), cut=0.4, skip="-z")
    for k in range(1, 4):
        s.box((0.16, 0.34, h), Paint("#cfcdc6", 0.8), (LEFT + 0.08, FRONT + k * 3, 0), cut=0.4, skip="-z")
    s.box((RIGHT - LEFT, 0.02, 0.28), p.YELLOW, (0, BACK - 0.01, 0.0), cut=0.5)
    s.box((0.02, BACK - FRONT, 0.28), p.YELLOW, (LEFT + 0.01, 0, 0.0), cut=0.5)
    with s.at(-7.9, BACK - 0.02, 3.3, tilt=90):
        s.text("HALL 01", 1.55, Paint("#1b1d1f", 0.6), font, 0.03, "LEFT")
    # Roller doors in the back wall
    for x in (4.25, 7.05):
        s.box((2.1, 0.06, 2.9), Paint("#4b5054", 0.6), (x, BACK - 0.03, 0))
        for k in range(14):
            s.box((1.9, 0.05, 0.185), Paint("#b4b8ba", 0.45, 0.2).vary(rng, 0.03), (x, BACK - 0.08, 0.05 + k * 0.2), cut=0.5)
        with s.at(x, BACK - 0.115, 3.35, tilt=90):
            s.text("EXIT" if x > 6 else "STORE", 0.4, Paint("#1b1d1f", 0.6), font, 0.01)
    # Pipes and lamps on the walls
    for z, r in ((3.75, 0.07), (3.95, 0.045)):
        s.rod((LEFT + 0.16, FRONT + 0.1, z), (LEFT + 0.16, BACK - 0.2, z), r, Paint("#b0442f", 0.5) if r < 0.05 else p.STEEL, 8, cut=0.6)
    for x in (-1.4, 1.5):
        s.box((1.3, 0.14, 0.09), Paint("#fff7e6", 0.4, 0, 6), (x, BACK - 0.14, 4.1))

    # The truss rectangle over the stands
    x0, x1, y0, y1, z = -6.6, 2.2, 0.55, 5.1, 3.15
    for x in (x0, x1):
        for y in (y0, y1):
            s.box((0.7, 0.7, 0.03), p.STEEL, (x, y, 0), cut=0.4, skip="-z")
            p.truss(s, (x, y, 0.03), (x, y, z - 0.2), 0.3)
    p.truss(s, (x0 - 0.15, y0, z), (x1 + 0.15, y0, z), 0.3)
    p.truss(s, (x0 - 0.15, y1, z), (x1 + 0.15, y1, z), 0.3)
    p.truss(s, (x0, y0 + 0.15, z), (x0, y1 - 0.15, z), 0.3)
    p.truss(s, (x1, y0 + 0.15, z), (x1, y1 - 0.15, z), 0.3)
    for k in range(6):
        with s.at(x0 + 0.9 + k * 1.4, y0, z - 0.15):
            p.spotlight(s, 90, 30, 5)

    # Stands, in the order they come down
    a = v.set(0.35, 2.9, 2.5, 0.22)
    with a.at(0.35, 3.0, 0, 0):
        stand(a, font, "TRAVEL", CARPETS["clay"], 2.9, 2.5, "b")
    with a.at(-0.75, 1.55, 0, 20):
        p.ladder(a, 2.0)
    with a.at(1.0, 1.4, 0, 120):
        person(a, p.SKINS[1], p.Paint("#f4f4f2", 0.35), 14, (70, 62))
    b = v.set(-4.7, 2.9, 2.8, 0.48)
    with b.at(-4.9, 3.0, 0, 0):
        stand(b, font, "DESIGN", CARPETS["teal"], 3.0, 2.6, "bl")
    c = v.set(-2.2, 2.6, 1.7, 0.72)
    with c.at(-2.25, 3.1, 0, 0):
        for k in range(6):
            with c.at(0.05 * k, 0.75 - k * 0.1, 0, tilt=-7):
                c.box((1.5, 0.06, 2.2), p.PANEL.vary(rng, 0.03), cut=0.4)
        with c.at(0.1, -0.9, 0, 15):
            p.flight_case(c)
        with c.at(0.15, -0.9, 0.87, 15):
            p.flight_case(c, 1.0, 0.55, 0.5)
    d = v.set(-7.3, 1.0, 1.4, 0.6)
    for k, (x, y) in enumerate(((-7.55, 1.5), (-7.5, 0.55), (-7.7, 2.4))):
        for j in range(3 if k < 2 else 2):
            with d.at(x + 0.02 * j, y, 0.13 + j * 0.26):
                d.rod((-0.55, 0, 0), (0.75, 0, 0), 0.13, Paint(("#7c8288", "#8a9096", "#4d6f86")[k], 0.95).vary(rng), 14, cut=0.35)

    # Near the docks
    for y in DOCKS:
        dock(s, y)
    for x, y, t in ((5.0, 5.0, 4), (6.5, 5.1, -3), (3.6, 5.15, 2)):
        with s.at(x, y, 0, t):
            p.flight_case(s, 1.25, 0.65, 0.8)
    with s.at(5.0, 5.0, 0.92, 4):
        p.flight_case(s, 1.25, 0.65, 0.55)

    # Outside
    for y in (10.5,):
        with s.at(14.4, y, GROUND, 180):
            lamp_post(s, 5.0)
    for k, (x, y) in enumerate(((-6.5, -9.4), (-0.5, -9.9), (5.2, -9.5), (-11.9, -2.0), (-12.2, 4.0))):
        with s.at(x, y, GROUND):
            planter(s, Paint("#e9e7e1", 0.8), 1.15, 0.5)
            with s.at(z=0.5):
                palm(s, 2.3 + 0.35 * (k % 3), k + 3)
    for k in range(3):
        with s.at(-3.5 + k * 5.85, -9.6, GROUND):
            bush(s, 2.6, 0.7, 0.55, k)

    # Painted lines
    f = v.floor_marks
    dock_marks(f, font, p.YELLOW, p.YELLOW)
    for a_, b_ in (((5.4, FRONT + 0.3), (5.4, BACK - 1.4)), ((LEFT + 0.5, -1.55), (5.4, -1.55))):
        dashes(f, a_, b_, 0.08, p.YELLOW, 0.5, 0.35)
    with f.at(4.5, -3.6, 0.002, 90):
        f.text("LOADING DOCK", 0.62, Paint("#2b2d2f", 0.8), font, 0.001)
    for code, x, y in (("P", -6.4, -3.7), ("S", -3.3, -3.7), ("T", -0.4, -3.7), ("C", 2.55, -3.7)):
        bay(f, font, x, y, code, p.YELLOW, 2.5 if code != "C" else 2.9, 2.1)
    road(v.ground_marks, font, Paint("#f6f6f3", 0.8))

    floor = Look("floor")
    tone = floor.ramp(floor.noise(0.5, 8), (0.3, "#b9b7b0"), (0.7, "#cfcdc6"))
    tone = floor.mix(0.35, tone, floor.ramp(floor.noise(9, 6), (0.35, "#aaa8a1"), (0.7, "#dad8d2")))
    joints, _ = floor.bricks(2.833, 3.0, 0.012, "#ffffff", "#f3f2ee", "#8d8b85", 0.0, floor.moved(shift=(8.5, 6, 0)))
    v.floor = floor.finish(floor.mix(1.0, tone, joints, "MULTIPLY"), floor.ramp(floor.noise(2.2), (0.3, "#6a6a6a"), (0.7, "#9a9a9a")))

    ground = Look("ground")
    tiles, _ = ground.bricks(1.2, 1.2, 0.012, "#dddbd5", "#d3d1ca", "#b4b2ab", 0.0)
    tiles = ground.mix(0.25, tiles, ground.ramp(ground.noise(0.35, 6), (0.35, "#c2c0b8"), (0.65, "#e6e4df")))
    tar = ground.ramp(ground.noise(14, 8), (0.3, "#8c8d8c"), (0.7, "#a3a4a2"))
    split = ground.node("SeparateXYZ")
    ground.set(split.inputs[0], ground.pos)
    step = ground.node("Math", operation="GREATER_THAN")
    ground.set(step.inputs[0], split.outputs[0])
    step.inputs[1].default_value = RIGHT
    v.ground = ground.finish(ground.mix(step.outputs[0], tiles, tar), 0.85)

    st.sky((0.93, 0.96, 1.0), 0.62)
    st.sun((0.62, 0.42, -1.0), 2.7, (1, 0.94, 0.86), 5)
    v.exposure = 1.0
    v.page = {
        "background": "#eceae5",
        "dark": False,
        "light": {
            "sun": [0.62, 0.42, -1.0],
            "sunColor": "#fff0dc",
            "sunPower": 2.5,
            "sky": "#f2f6ff",
            "earth": "#b9b2a6",
            "skyPower": 1.55,
            "shadow": 0.3,
        },
        "lots": {"P": [-6.4, -3.7, 0], "S": [-3.3, -3.7, 0], "T": [-0.4, -3.7, 0], "C": [2.55, -3.7, 0], "X": [3.9, 2.7, 15]},
        "extra": [[3.5, 0.6, 0], [-6.9, -1.0, 0], [-2.0, -0.6, 0]],
        "people": [
            {"path": [[-1.6, -0.3], [2.9, -0.5], [3.9, 2.4], [2.9, -0.5]], "skin": 0, "carries": "hand_box", "pace": 0.85},
            {
                "path": [[6.3, 3.4], [6.3, -0.2], [4.6, -0.9], [-5.4, -0.9], [4.6, -0.9], [6.3, -0.2]],
                "skin": 1,
                "carries": "flight_case",
                "pace": 0.75,
            },
            {"path": [[-6.4, -1.9], [-3.4, -2.0], [-0.5, -1.9], [-3.4, -2.0]], "skin": 2, "carries": None, "pace": 0.6},
        ],
    }
