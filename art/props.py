"""Things that move in every venue: vehicles, people and the material itself. Sizes are in metres.

Each function draws into a Shape around the origin, standing on z = 0.
"""

import math
import random

from shape import Paint, Shape

WHITE = Paint("#eceded", 0.45)
PANEL = Paint("#f1f1ef", 0.55)
BLACK = Paint("#1b1d1f", 0.5)
RUBBER = Paint("#202224", 0.85)
STEEL = Paint("#a9adb1", 0.35, 0.9)
ALU = Paint("#c9ccd0", 0.3, 0.95)
GREY = Paint("#7d8287", 0.6)
YELLOW = Paint("#ffc400", 0.45)
ORANGE = Paint("#f07a1a", 0.6)
GLASS = Paint("#26323a", 0.08, 0.2)
PALLET = Paint("#c69c64", 0.85)
PLY = Paint("#dcb67f", 0.7)
PLY_EDGE = Paint("#a87841", 0.8)
OAK = Paint("#b98a55", 0.6)
DARK_WOOD = Paint("#5e3d27", 0.55)
GOLD = Paint("#d2a24a", 0.28, 0.85)
RED = Paint("#c0392b", 0.7)
SKIN = Paint("#a9745a", 0.7)
SKINS = (Paint("#a9745a", 0.7), Paint("#8a5a42", 0.7), Paint("#c08a6a", 0.7))


def pallet(s: Shape, w=1.2, d=1.0, seed=1) -> float:
    """Returns the height where goods stand."""
    rng = random.Random(seed)
    for y in (-d / 2 + 0.05, 0, d / 2 - 0.05):
        s.box((w, 0.1, 0.02), PALLET.vary(rng), (0, y, 0))
        for x in (-w / 2 + 0.07, 0, w / 2 - 0.07):
            s.box((0.14, 0.1, 0.08), PALLET.vary(rng, 0.12), (x, y, 0.02))
        s.box((w, 0.1, 0.02), PALLET.vary(rng), (0, y, 0.1))
    n = max(5, round(w / 0.18))
    for i in range(n):
        x = -w / 2 + 0.06 + i * (w - 0.12) / (n - 1)
        s.box((0.1, d, 0.025), PALLET.vary(rng, 0.14), (x, 0, 0.12), cut=0.34)
    return 0.145


def sheets(s: Shape, n: int, size, paint: Paint, edge: Paint, z=0.0, slip=0.02, seed=1, cut=0.3, at=(0, 0)) -> float:
    """A pile of flat pieces that were not put down perfectly."""
    rng = random.Random(seed)
    w, d, t = size
    for _ in range(n):
        with s.at(at[0] + rng.uniform(-slip, slip), at[1] + rng.uniform(-slip, slip), z, rng.uniform(-1.4, 1.4)):
            top, side = paint.vary(rng, 0.05), edge.vary(rng, 0.12)
            s.box((w, d, t * 0.9), side, cut=cut, faces={"+z": top})
        z += t
    return z


def plywood(s: Shape) -> None:
    z = pallet(s, 1.3, 1.25, 3)
    sheets(s, 8, (1.24, 1.16, 0.062), PLY, PLY_EDGE, z, 0.022, 5)


def stool(s: Shape, seat: Paint = OAK, legs: Paint = WHITE) -> None:
    for a in range(4):
        c, n = math.cos(math.pi / 4 + a * math.pi / 2), math.sin(math.pi / 4 + a * math.pi / 2)
        s.rod((0.2 * c, 0.2 * n, 0), (0.12 * c, 0.12 * n, 0.72), 0.014, legs, 6)
    ring = [(0.17 * math.cos(i * math.pi / 8), 0.17 * math.sin(i * math.pi / 8), 0.26) for i in range(17)]
    s.tube(ring, 0.01, legs, 6)
    s.turned([(0, 0.71), (0.17, 0.71), (0.19, 0.735), (0.185, 0.765), (0, 0.77)], seat, 20)


def stools(s: Shape) -> None:
    z = pallet(s, 1.5, 1.2, 9)
    for i, (x, y) in enumerate([(-0.48, -0.3), (0.02, -0.34), (0.5, -0.28), (-0.5, 0.3), (0.0, 0.28), (0.48, 0.32)]):
        with s.at(x, y, z, i * 23):
            stool(s, PLY if i % 2 else WHITE)


def tiles(s: Shape, piles, size, t, paint: Paint, edge: Paint, board=(1.2, 1.2), seed=1) -> None:
    """piles: (x, y, how many)."""
    z = pallet(s, *board, seed)
    for i, (x, y, n) in enumerate(piles):
        sheets(s, n, (size, size, t), paint, edge, z, 0.012, seed + i, 0.28, (x, y))


def carpet(s: Shape) -> None:
    grey, back = Paint("#767c84", 0.95), Paint("#4b5057", 0.95)
    tiles(s, [(-0.3, -0.28, 5), (0.3, -0.29, 5), (-0.29, 0.3, 5), (0.31, 0.29, 5)], 0.54, 0.05, grey, back, seed=12)


def counter(s: Shape, w=1.5, d=0.6, h=0.95, body: Paint = WHITE, top: Paint = OAK) -> None:
    s.box((w - 0.1, d - 0.1, 0.06), BLACK, skip="-z")
    s.box((w - 0.04, d - 0.04, h - 0.1), body, (0, 0, 0.06), cut=0.3, bevel=0.012, skip="-z")
    s.box((w, d, 0.045), top, (0, 0, h - 0.045), cut=0.4, bevel=0.01)
    for x in (-w / 6, w / 6):
        s.box((0.008, 0.01, h - 0.16), GREY, (x, -d / 2 + 0.018, 0.08))


def counters(s: Shape) -> None:
    for i, (x, y) in enumerate([(-0.82, -0.42), (0.8, -0.4), (-0.78, 0.44), (0.82, 0.45)]):
        with s.at(x, y, 0, (-2, 2, 1, -3)[i]):
            counter(s)


def light_sign(s: Shape, font) -> None:
    s.box((1.5, 0.5, 0.08), BLACK, bevel=0.02)
    for x in (-0.55, 0.55):
        s.box((0.06, 0.06, 0.5), STEEL, (x, 0, 0.08))
    s.box((1.6, 0.2, 0.8), BLACK, (0, 0, 0.55), bevel=0.02)
    s.sheet((-0.74, -0.103, 0.61), (1.48, 0, 0), (0, 0, 0.68), Paint("#e8443a", 0.3, 0, 0.8), 0.3)
    with s.at(0, -0.105, 0.95, tilt=90):
        s.text("OPEN", 0.5, Paint("#ffffff", 0.3, 0, 2.0), font, 0.015)
    s.tube([(0.7, 0.2, 0.1), (0.95, 0.3, 0.02), (1.1, 0.0, 0.015), (0.95, -0.25, 0.015)], 0.014, BLACK, 6)


def screens(s: Shape) -> None:
    """Ten square plywood panels, standing in a rack."""
    s.box((1.5, 1.3, 0.1), BLACK, (0, 0, 0.08), bevel=0.02)
    for x in (-0.6, 0.6):
        for y in (-0.5, 0.5):
            s.cylinder(0.05, 0.08, RUBBER, (x, y, 0), 10)
        s.rod((x, 0.55, 0.15), (x, 0.55, 1.35), 0.025, STEEL, 8)
    s.rod((-0.6, 0.55, 1.35), (0.6, 0.55, 1.35), 0.025, STEEL, 8)
    rng = random.Random(4)
    for i in range(10):
        with s.at(rng.uniform(-0.03, 0.03), 0.42 - i * 0.085, 0.18, tilt=-7):
            s.box((1.24, 0.045, 1.24), PLY_EDGE.vary(rng), cut=0.3, faces={"-y": PLY.vary(rng), "+y": PLY.vary(rng)})


def bars(s: Shape) -> None:
    """Four bar counters with slats and a white top, on rolling boards."""
    rng = random.Random(8)
    for i in range(4):
        with s.at(0, -0.99 + i * 0.66, 0):
            s.box((1.5, 0.5, 0.05), BLACK, (0, 0, 0.1))
            for x in (-0.65, 0.65):
                s.cylinder(0.05, 0.1, RUBBER, (x, 0, 0), 10)
            s.box((1.76, 0.5, 0.95), DARK_WOOD, (0, 0, 0.15), cut=0.35, skip="-z")
            for k in range(13):
                s.box((0.095, 0.03, 0.93), Paint("#8a5a34", 0.55).vary(rng, 0.14), (-0.84 + k * 0.14, -0.26, 0.16), cut=0.4)
            s.box((1.84, 0.62, 0.06), Paint("#f3f1ec", 0.25), (0, 0, 1.1), cut=0.4, bevel=0.012)


def deck_chairs(s: Shape) -> None:
    z = pallet(s, 1.35, 1.3, 21)
    rng = random.Random(6)
    cloth = [Paint("#e9b21c", 0.9), Paint("#1d6f86", 0.9), Paint("#f2efe6", 0.9), Paint("#d4573a", 0.9)]
    for pile, y in enumerate((-0.33, 0.33)):
        for i in range(8):
            with s.at(rng.uniform(-0.03, 0.03), y + rng.uniform(-0.02, 0.02), z + i * 0.095, rng.uniform(-2, 2)):
                for side in (-0.27, 0.27):
                    s.box((1.15, 0.045, 0.05), OAK.vary(rng, 0.1), (0, side, 0))
                for x in (-0.55, 0.0, 0.55):
                    s.box((0.045, 0.5, 0.035), OAK.vary(rng, 0.1), (x, 0, 0.005))
                s.box((0.98, 0.47, 0.03), cloth[(i + pile) % 4].vary(rng), (0, 0, 0.045), cut=0.25)


def grass(s: Shape) -> None:
    green, back = Paint("#4f8f3a", 1.0), Paint("#2f5a26", 1.0)
    tiles(
        s, [(-0.56, -0.28, 7), (0, -0.28, 7), (0.56, -0.28, 6), (-0.56, 0.28, 7), (0, 0.28, 7), (0.56, 0.28, 6)],
        0.53, 0.06, green, back, (1.75, 1.2), 31,
    )  # fmt: skip


def led_part(s: Shape) -> None:
    s.box((1.3, 0.55, 0.08), BLACK, bevel=0.02)
    s.box((1.1, 0.16, 1.1), BLACK, (0, 0, 0.1), bevel=0.02)
    colors = ["#ff4fa0", "#ff9a3c", "#7a5cff", "#2fd0ff", "#ffd23c", "#ff5a5a"]
    for i in range(6):
        for j in range(6):
            with s.at(-0.42 + i * 0.168, -0.083, 0.24 + j * 0.168):
                s.sheet((-0.078, 0, -0.078), (0.156, 0, 0), (0, 0, 0.156), Paint(colors[(i * 2 + j * 3 + i * j) % 6], 0.4, 0, 1.6))
    s.tube([(0.5, 0.15, 0.1), (0.8, 0.3, 0.02), (1.0, 0.1, 0.015), (0.9, -0.3, 0.015)], 0.016, BLACK, 6)


def table_rack(s: Shape) -> None:
    """Eight round folding tables standing on a rolling rack."""
    s.box((1.6, 1.5, 0.08), BLACK, (0, 0, 0.12), bevel=0.02)
    for x in (-0.65, 0.65):
        for y in (-0.6, 0.6):
            s.cylinder(0.06, 0.12, RUBBER, (x, y, 0), 10)
        for y in (-0.74, 0.74):
            s.rod((x, y, 0.15), (x, y, 1.1), 0.022, STEEL, 8)
    for y in (-0.74, 0.74):
        s.rod((-0.65, y, 1.1), (0.65, y, 1.1), 0.022, STEEL, 8)
    rng = random.Random(3)
    for i in range(8):
        with s.at(rng.uniform(-0.03, 0.03), -0.58 + i * 0.165, 0.2 + 0.74, tilt=90 + rng.uniform(-2, 2)):
            wood = Paint("#c89a63", 0.5).vary(rng)
            s.turned([(0, -0.03), (0.35, -0.03), (0.7, -0.03), (0.745, -0.022)], wood, 36, False)
            s.turned([(0.745, -0.022), (0.745, 0.022)], BLACK, 36)
            s.turned([(0.745, 0.022), (0.7, 0.03), (0.35, 0.03), (0, 0.03)], wood, 36, False)


def gold_chair(s: Shape, folded=True) -> None:
    for x in (-0.18, 0.18):
        s.rod((x, 0.2, 0), (x, 0.17, 0.9), 0.016, GOLD, 6)
        s.rod((x, -0.2, 0), (x, -0.19, 0.44), 0.016, GOLD, 6)
    s.box((0.4, 0.4, 0.05), Paint("#f3ead8", 0.9), (0, 0, 0.43), bevel=0.015)
    for z in (0.62, 0.88):
        s.rod((-0.18, 0.18, z), (0.18, 0.18, z), 0.013, GOLD, 6)
    for x in (-0.09, 0.0, 0.09):
        s.rod((x, 0.18, 0.62), (x, 0.18, 0.88), 0.009, GOLD, 5)
    if not folded:
        for z in (0.16, 0.26):
            s.rod((-0.18, -0.2, z), (0.18, -0.2, z), 0.009, GOLD, 5)


def chair_stacks(s: Shape) -> None:
    """Forty chairs in five stacks of eight."""
    s.box((2.3, 0.66, 0.06), BLACK, (0, 0, 0.1), bevel=0.015)
    for x in (-1.0, 1.0):
        for y in (-0.25, 0.25):
            s.cylinder(0.05, 0.1, RUBBER, (x, y, 0), 10)
    for i in range(5):
        for k in range(8):
            with s.at(-0.9 + i * 0.45, -0.02 * k + 0.06, 0.16 + k * 0.13):
                gold_chair(s)


def plum_carpet(s: Shape) -> None:
    plum, back = Paint("#7c2f45", 1.0), Paint("#3b1a25", 1.0)
    tiles(
        s, [(-0.56, -0.28, 10), (0, -0.28, 10), (0.56, -0.28, 10), (-0.56, 0.28, 10), (0, 0.28, 10), (0.56, 0.28, 10)],
        0.53, 0.045, plum, back, (1.75, 1.2), 41,
    )  # fmt: skip


def backdrops(s: Shape) -> None:
    """Six tall panels leaning on a frame."""
    s.box((1.5, 1.2, 0.09), BLACK, (0, 0, 0.1), bevel=0.02)
    for x in (-0.6, 0.6):
        for y in (-0.45, 0.45):
            s.cylinder(0.05, 0.1, RUBBER, (x, y, 0), 10)
        s.rod((x, 0.45, 0.15), (x, 0.2, 1.7), 0.022, STEEL, 8)
    s.rod((-0.6, 0.2, 1.7), (0.6, 0.2, 1.7), 0.022, STEEL, 8)
    colors = ["#e9d9c8", "#d9b8a8", "#f0e6da", "#c9a79c", "#eadfce", "#dcc0ae"]
    for i, color in enumerate(colors):
        with s.at(0.02 * (-1) ** i, 0.36 - i * 0.1, 0.19, tilt=-8):
            s.box((1.05, 0.05, 2.0), Paint("#b9a08c", 0.8), cut=0.35, faces={"-y": Paint(color, 0.6), "+y": Paint(color, 0.6)})
    with s.at(0, -0.17, 0.19, tilt=-8):
        for r in (0.18, 0.28, 0.38):
            ring = [(r * math.cos(i * math.pi / 16), -0.03, 1.25 + r * math.sin(i * math.pi / 16)) for i in range(33)]
            s.tube(ring, 0.012, GOLD, 5)


def neon_heart(s: Shape) -> None:
    s.box((1.3, 0.5, 0.06), BLACK, bevel=0.02)
    s.box((1.25, 0.05, 1.1), Paint("#3a3f46", 0.15), (0, 0, 0.06), bevel=0.01)
    pink = Paint("#ff6fa8", 0.3, 0, 5.0)
    heart = []
    for i in range(41):
        a = 2 * math.pi * i / 40
        x = 16 * math.sin(a) ** 3
        z = 13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)
        heart.append((x * 0.026, -0.06, 0.66 + z * 0.026))
    s.tube(heart, 0.02, pink, 8)
    s.tube([(0.5, 0.1, 0.1), (0.8, 0.25, 0.02), (1.0, 0.0, 0.015)], 0.014, BLACK, 6)


def carved_panel(s: Shape, w=0.95, h=2.0, wood: Paint = DARK_WOOD, step=0.19) -> None:
    """A wooden screen with an open star pattern."""
    for x in (-w / 2 + 0.035, w / 2 - 0.035):
        s.box((0.07, 0.05, h), wood, (x, 0, 0), cut=0.5)
    for z in (0, h - 0.07):
        s.box((w - 0.14, 0.05, 0.07), wood, (0, 0, z), cut=0.5)
    inner, low, high = w / 2 - 0.07, 0.07, h - 0.07
    thin = 0.011

    def clipped(px, pz, dx, dz):
        """The part of a diagonal line inside the frame."""
        ts = []
        for edge, p, d in ((-inner, px, dx), (inner, px, dx), (low, pz, dz), (high, pz, dz)):
            t = (edge - p) / d
            x, z = px + dx * t, pz + dz * t
            if -inner - 1e-6 <= x <= inner + 1e-6 and low - 1e-6 <= z <= high + 1e-6:
                ts.append(t)
        return (min(ts), max(ts)) if len(ts) >= 2 and max(ts) - min(ts) > 0.05 else None

    for sign in (1, -1):
        for i in range(-16, 24):
            pz = low + i * step
            if span := clipped(0.0, pz, 1.0, sign * 1.0):
                a, b = span
                s.rod((a, 0, pz + sign * a), (b, 0, pz + sign * b), thin, wood, 4)
    for i in range(1, int((high - low) / step)):
        s.rod((-inner, 0, low + i * step), (inner, 0, low + i * step), thin * 0.8, wood, 4)
    for i in range(1, int(2 * inner / step) + 1):
        x = -inner + i * step
        if x < inner:
            s.rod((x, 0, low), (x, 0, high), thin * 0.8, wood, 4)


def carved_screens(s: Shape) -> None:
    s.box((1.3, 1.2, 0.09), PALLET, (0, 0, 0.05), cut=0.4)
    for x in (-0.5, 0.5):
        s.box((0.1, 1.2, 0.05), PALLET, (x, 0, 0))
        s.rod((x, 0.5, 0.14), (x, 0.24, 1.75), 0.03, PALLET, 6)
    s.rod((-0.5, 0.24, 1.75), (0.5, 0.24, 1.75), 0.03, PALLET, 6)
    rng = random.Random(7)
    for i in range(6):
        with s.at(0.02 * (-1) ** i, 0.38 - i * 0.12, 0.14, tilt=-8):
            carved_panel(s, 0.98, 2.0, Paint("#7a4c2b", 0.6).vary(rng, 0.14), 0.19)


def low_bench(s: Shape, rng: random.Random) -> None:
    wood = Paint("#8a5b35", 0.6).vary(rng, 0.1)
    s.box((1.8, 0.5, 0.05), wood, (0, 0, 0.15), cut=0.45)
    for x in (-0.8, 0.8):
        s.box((0.07, 0.46, 0.15), wood, (x, 0, 0))
    red = Paint("#a5281f", 0.95)
    s.box((1.76, 0.48, 0.13), red.vary(rng), (0, 0, 0.2), cut=0.22, bevel=0.03)
    for x in (-0.66, -0.22, 0.22, 0.66):
        s.box((0.06, 0.486, 0.136), Paint("#16130f", 0.95), (x, 0, 0.198), skip="-z")
        s.box((0.02, 0.49, 0.138), Paint("#efe6d2", 0.95), (x + 0.05, 0, 0.198), skip="-z")


def benches(s: Shape) -> None:
    """Ten low benches, two stacks of five."""
    rng = random.Random(2)
    z = pallet(s, 1.85, 1.2, 14)
    for y in (-0.29, 0.29):
        for k in range(5):
            with s.at(rng.uniform(-0.02, 0.02), y, z + k * 0.345):
                low_bench(s, rng)


def striped_tile(s: Shape, size: float, t: float, rng: random.Random) -> None:
    """A woven square with the red, black and white bands of the region."""
    bands = [
        ("#a32018", 0.16), ("#14110e", 0.05), ("#f0e8d6", 0.03), ("#a32018", 0.06), ("#f0e8d6", 0.03),
        ("#14110e", 0.05), ("#a32018", 0.24), ("#14110e", 0.05), ("#f0e8d6", 0.03), ("#a32018", 0.06),
        ("#f0e8d6", 0.03), ("#14110e", 0.05), ("#a32018", 0.16),
    ]  # fmt: skip
    total = sum(w for _, w in bands)
    x = -size / 2
    for color, w in bands:
        w = w / total * size
        s.box((w, size, t), Paint(color, 1.0).vary(rng, 0.05), (x + w / 2, 0, 0), cut=0.34)
        x += w


def woven(s: Shape) -> None:
    rng = random.Random(5)
    z = pallet(s, 2.1, 1.1, 17)
    for x in (-0.53, 0.53):
        for k in range(15):
            with s.at(x + rng.uniform(-0.015, 0.015), rng.uniform(-0.015, 0.015), z + k * 0.036, 90 * (k % 2)):
                if k > 12:
                    striped_tile(s, 1.0, 0.033, rng)
                else:
                    s.box((1.0, 1.0, 0.033), Paint(("#a32018", "#14110e", "#b9a886")[k % 3], 1.0).vary(rng), cut=0.5)


def coffee_pot(s: Shape) -> None:
    s.turned([(0, 0), (0.07, 0), (0.085, 0.05), (0.05, 0.13), (0.06, 0.17), (0.045, 0.2), (0.012, 0.25), (0, 0.27)], GOLD, 14)
    s.tube([(0.05, 0, 0.1), (0.13, 0, 0.15), (0.16, 0, 0.18), (0.13, 0, 0.19)], 0.012, GOLD, 6)
    s.tube([(-0.05, 0, 0.17), (-0.13, 0, 0.16), (-0.13, 0, 0.08), (-0.08, 0, 0.05)], 0.009, GOLD, 6)


def coffee_counters(s: Shape) -> None:
    z = pallet(s, 1.7, 1.6, 19)
    for y in (-0.39, 0.39):
        with s.at(0, y, z):
            s.box((1.5, 0.64, 0.92), Paint("#6a4329", 0.6), cut=0.35, skip="-z")
            for x in (-0.5, 0, 0.5):
                with s.at(x, -0.335, 0.08, scale=(0.5, 1, 0.38)):
                    carved_panel(s, 0.95, 2.0, Paint("#a8743f", 0.5), 0.24)
            s.box((1.62, 0.72, 0.06), Paint("#8f6238", 0.45), (0, 0, 0.92), cut=0.4, bevel=0.01)
    with s.at(-0.35, -0.42, z + 0.98):
        coffee_pot(s)


def fire_bowls(s: Shape) -> None:
    iron = Paint("#3a3634", 0.5, 0.6)
    for x, y in ((-0.5, -0.1), (0.45, -0.2), (0.05, 0.55)):
        with s.at(x, y, 0):
            for a in range(3):
                c, n = math.cos(a * 2.09 + 0.4), math.sin(a * 2.09 + 0.4)
                s.rod((0.3 * c, 0.3 * n, 0), (0.18 * c, 0.18 * n, 0.24), 0.02, iron, 6)
            s.turned([(0.05, 0.16), (0.25, 0.22), (0.36, 0.36), (0.38, 0.42), (0.34, 0.42), (0.22, 0.28), (0, 0.25)], iron, 20)
            for k in range(7):
                s.ball(0.06, Paint("#57504a", 0.9), (0.16 * math.cos(k), 0.16 * math.sin(k * 1.7), 0.3), 7, 5)
    with s.at(-0.35, 0.6, 0):
        s.turned([(0, 0), (0.15, 0.0), (0.16, 0.05), (0.16, 0.42), (0.1, 0.52), (0.05, 0.53), (0, 0.53)], Paint("#2f6fb0", 0.4), 16)
        s.cylinder(0.03, 0.08, STEEL, (0, 0, 0.53), 8)


def crate(s: Shape) -> None:
    """Something a supplier added during the demo."""
    z = pallet(s, 1.2, 1.0, 23)
    rng = random.Random(9)
    for x, y, h, w, d in (
        (-0.28, -0.2, 0.5, 0.56, 0.5),
        (0.3, -0.18, 0.42, 0.5, 0.52),
        (-0.24, 0.27, 0.42, 0.6, 0.4),
        (0.3, 0.26, 0.55, 0.5, 0.42),
    ):
        card = Paint("#c39a68", 0.9).vary(rng)
        s.box((w, d, h), card, (x, y, z), cut=0.3, bevel=0.008)
        s.box((0.06, d + 0.004, h + 0.004), Paint("#e2c79a", 0.5), (x, y, z), skip="-z")


CARGO = {
    "hall": {"P": plywood, "S": stools, "T": carpet, "C": counters, "X": light_sign},
    "stage": {"W": screens, "B": bars, "L": deck_chairs, "G": grass, "X": led_part},
    "ballroom": {"R": table_rack, "H": chair_stacks, "K": plum_carpet, "W": backdrops, "X": neon_heart},
    "majlis": {"W": carved_screens, "M": benches, "R": woven, "K": coffee_counters, "X": fire_bowls},
}


# Vehicles. They look along +x. The truck starts at its open back, so x = 0 touches the dock.

BED = 1.1


def truck(s: Shape) -> None:
    length, w, h = 5.0, 2.3, 2.35
    dark = Paint("#2b2e31", 0.7)
    # Cargo box: walls with an open back, so loads can be seen going in.
    inside = Paint("#d9dad9", 0.7)
    with s.at(length / 2, 0, BED):
        s.box((length, w, 0.08), dark, (0, 0, -0.1), cut=0.6)
        s.sheet((-length / 2, -w / 2 + 0.05, 0.0), (length, 0, 0), (0, w - 0.1, 0), Paint("#8b6a46", 0.8), 0.4)
        for side in (-1, 1):
            s.box((length, 0.05, h), inside, (0, side * (w / 2 - 0.025), 0), cut=0.35, faces={"+y" if side > 0 else "-y": WHITE})
            for k in range(1, 7):
                s.box(
                    (0.025, 0.012, h - 0.24), Paint("#dfe0e0", 0.5), (-length / 2 + k * length / 7, side * (w / 2 + 0.004), 0.12), cut=0.5
                )
            s.box((length, 0.03, 0.1), ALU, (0, side * (w / 2 + 0.005), 0), cut=0.6)
            s.box((length, 0.03, 0.08), ALU, (0, side * (w / 2 + 0.005), h - 0.08), cut=0.6)
        s.box((length, w, 0.05), inside, (0, 0, h), cut=0.4, faces={"+z": WHITE})
        s.box((0.05, w, h), inside, (length / 2 - 0.025, 0, 0), cut=0.4, faces={"+x": WHITE})
        for side in (-1, 1):
            s.box((0.07, 0.09, h), ALU, (-length / 2 + 0.035, side * (w / 2 - 0.04), 0), cut=0.5)
        s.box((0.07, w, 0.14), ALU, (-length / 2 + 0.035, 0, h - 0.1), cut=0.5)
    # Frame, tank, guards
    for y in (-0.42, 0.42):
        s.box((6.4, 0.1, 0.2), dark, (3.35, y, 0.66), cut=0.8)
    s.box((1.0, 0.4, 0.42), ALU, (3.2, -0.85, 0.48), bevel=0.06)
    s.box((0.8, 0.4, 0.36), BLACK, (3.2, 0.85, 0.5), bevel=0.03)
    s.box((0.08, 2.2, 0.1), dark, (0.1, 0, 0.42))
    for y in (-0.95, 0.95):
        s.box((0.04, 0.22, 0.12), Paint("#d8281e", 0.4, 0, 0.5), (0.05, y, 0.62))
        s.box((1.5, 0.06, 0.08), GREY, (2.0, y * 1.16, 0.55))
    # Cab: a side outline made wide.
    outline = [(5.15, 0.62), (7.0, 0.62), (7.06, 0.95), (7.02, 1.5), (6.72, 2.42), (6.5, 2.52), (5.15, 2.52)]
    with s.at(y=1.08, tilt=90):
        s.plate(outline, 2.16, WHITE)
    s.sheet((7.035, -0.98, 1.53), (0, 1.96, 0), (-0.28, 0, 0.82), GLASS, 0.4)
    for side in (-1, 1):
        pts = [(5.75, 1.52), (6.84, 1.52), (6.6, 2.28), (5.75, 2.28)]
        y = side * 1.086
        s.put([(x, y, z) for x, z in pts], [(0, 1, 2, 3) if side < 0 else (3, 2, 1, 0)], GLASS)
        s.box((0.02, 0.012, 1.7), GREY, (5.68, side * 1.085, 0.72))
        s.box((0.16, 0.03, 0.035), BLACK, (5.85, side * 1.09, 1.36))
        s.box((0.1, 0.18, 0.42), BLACK, (6.86, side * 1.24, 1.72), bevel=0.02)
        s.rod((6.8, side * 1.07, 2.1), (6.86, side * 1.24, 2.1), 0.015, BLACK, 5)
        s.box((0.06, 0.34, 0.16), Paint("#fff6dd", 0.15, 0, 1.4), (7.06, side * 0.8, 0.84), bevel=0.02)
        s.box((0.05, 0.1, 0.1), Paint("#ff9d1f", 0.3, 0, 0.6), (7.05, side * 1.0, 1.04))
        s.box((0.4, 0.2, 0.06), dark, (5.6, side * 1.0, 0.52))
    s.box((0.05, 1.3, 0.36), BLACK, (7.055, 0, 0.98), bevel=0.015)
    for z in (1.05, 1.15, 1.25):
        s.box((0.06, 1.24, 0.03), GREY, (7.06, 0, z))
    s.box((0.2, 2.2, 0.28), dark, (7.02, 0, 0.44), bevel=0.05)
    s.box((0.9, 1.9, 0.22), WHITE, (5.9, 0, 2.52), bevel=0.1, cut=0.5)
    for x in (1.35, 6.05):
        for side in (-1, 1):
            arch = [(x + 0.56 * math.cos(a * math.pi / 8), side * 1.0, 0.48 + 0.56 * math.sin(a * math.pi / 8)) for a in range(9)]
            s.tube(arch, 0.045, BLACK, 5)


TRUCK_WHEELS = [(1.35, 0.94), (1.35, -0.94), (6.05, 0.94), (6.05, -0.94)]


def wheel(s: Shape, r=0.46, w=0.3) -> None:
    """Turns around the y axis through its middle."""
    with s.at(tilt=90):
        s.turned(
            [(r * 0.6, -w / 2), (r * 0.94, -w / 2), (r, -w / 2 + 0.03), (r, w / 2 - 0.03), (r * 0.94, w / 2), (r * 0.6, w / 2)], RUBBER, 24
        )
        for side in (-1, 1):
            profile = [
                (r * 0.6, side * w / 2),
                (r * 0.55, side * w * 0.36),
                (r * 0.25, side * w * 0.32),
                (r * 0.22, side * w * 0.5),
                (0, side * w * 0.5),
            ]
            s.turned(profile if side < 0 else list(reversed(profile)), ALU, 20)
            for k in range(8):
                a = k * math.pi / 4
                s.ball(0.022, GREY, (r * 0.4 * math.cos(a), r * 0.4 * math.sin(a), side * w * 0.35), 6, 4)


def shutter(s: Shape) -> None:
    """The closed back door of the truck. Shrinks upwards to open, so its origin is the top edge."""
    h = 2.25
    for k in range(9):
        s.box((0.04, 2.1, h / 9 - 0.012), Paint("#dcdddc", 0.45), (0, 0, -h + k * h / 9), cut=0.5)
    s.box((0.06, 0.3, 0.05), BLACK, (-0.02, 0, -h + 0.1))


def forklift(s: Shape, skin: Paint = SKIN) -> None:
    """The front axle is at x = 0. The forks are drawn on their own."""
    dark = Paint("#26282a", 0.6)
    s.box((1.25, 1.0, 0.42), YELLOW, (-0.85, 0, 0.3), cut=0.4, bevel=0.06)
    s.box((0.55, 1.08, 0.78), YELLOW, (-1.55, 0, 0.3), cut=0.35, bevel=0.1)
    s.box((0.5, 1.0, 0.1), dark, (-1.55, 0, 0.24))
    s.box((0.75, 0.62, 0.22), dark, (-1.1, 0, 0.72), bevel=0.04)
    s.box((0.48, 0.5, 0.12), BLACK, (-0.95, 0, 0.94), bevel=0.04)
    s.box((0.1, 0.48, 0.5), BLACK, (-1.22, 0, 0.98), bevel=0.04)
    s.box((0.3, 0.9, 0.5), YELLOW, (-0.28, 0, 0.5), bevel=0.04, cut=0.4)
    s.rod((-0.28, 0, 1.0), (-0.45, 0, 1.22), 0.02, BLACK, 6)
    wheel_ring = [(-0.47 + 0.07 * math.cos(a), 0.16 * math.sin(a), 1.24 + 0.13 * math.cos(a)) for a in [i * math.pi / 8 for i in range(17)]]
    s.tube(wheel_ring, 0.016, BLACK, 6)
    for y in (-0.46, 0.46):
        s.rod((-0.2, y, 0.9), (-0.42, y, 2.1), 0.032, dark, 8)
        s.rod((-1.62, y, 1.0), (-1.45, y, 2.1), 0.032, dark, 8)
        s.rod((-0.42, y, 2.1), (-1.45, y, 2.1), 0.032, dark, 8)
        s.box((0.05, 0.12, 0.1), Paint("#fff3cf", 0.2, 0, 1.6), (-0.28, y * 0.92, 1.9), bevel=0.01)
    for k in range(7):
        x = -0.5 - k * 0.15
        s.rod((x, -0.46, 2.1), (x, 0.46, 2.1), 0.014, dark, 5)
    s.cylinder(0.05, 0.1, Paint("#ff8a00", 0.3, 0, 1.2), (-1.3, 0.3, 2.13), 10)
    for y in (-0.34, 0.34):
        s.box((0.09, 0.08, 2.05), dark, (0.16, y, 0.12), cut=0.5)
    s.box((0.07, 0.68, 0.07), dark, (0.16, 0, 2.1))
    s.box((0.07, 0.68, 0.07), dark, (0.16, 0, 0.3))
    s.rod((0.16, 0, 0.3), (0.16, 0, 1.7), 0.035, STEEL, 8)
    for x, r in ((0.0, 0.3), (-1.45, 0.24)):
        for y in (-0.5, 0.5):
            with s.at(x, y, r):
                wheel(s, r, 0.2)
    with s.at(-1.0, 0, 1.0):
        torso(s, skin, seated=True)


def forks(s: Shape) -> None:
    dark = Paint("#33373b", 0.4, 0.5)
    for y in (-0.28, 0.28):
        s.box((1.15, 0.12, 0.045), dark, (0.85, y, 0.0), cut=0.4)
        s.box((0.05, 0.12, 0.5), dark, (0.28, y, 0.0))
    for z in (0.1, 0.42):
        s.box((0.05, 0.9, 0.08), dark, (0.24, 0, z))
    for k in range(5):
        s.rod((0.24, -0.42 + k * 0.21, 0.45), (0.24, -0.42 + k * 0.21, 1.1), 0.014, dark, 5)
    s.rod((0.24, -0.45, 1.1), (0.24, 0.45, 1.1), 0.018, dark, 6)


# People. Arms and legs are drawn from the joint down, so the page can swing them.

SHOULDER, HIP = 1.42, 0.9
VEST, STRIPE = Paint("#e8f02a", 0.7), Paint("#eef0f0", 0.3, 0.3)
SHIRT, TROUSERS, BOOT = Paint("#2c3a4c", 0.9), Paint("#232b38", 0.9), Paint("#2a211b", 0.8)


def torso(s: Shape, skin: Paint = SKIN, seated=False, helmet: Paint = Paint("#ffc400", 0.35)) -> None:
    """From the hip up. The origin is the hip."""
    with s.at(scale=(0.62, 1, 1)):
        s.turned([(0.0, -0.04), (0.16, -0.03), (0.175, 0.06)], TROUSERS, 16)
        s.turned([(0.178, 0.02), (0.185, 0.12), (0.19, 0.2)], VEST, 16)
        s.turned([(0.195, 0.2), (0.198, 0.25)], STRIPE, 16)
        s.turned([(0.196, 0.25), (0.215, 0.42), (0.205, 0.5), (0.13, 0.56), (0.06, 0.585)], VEST, 16)
    for y in (-0.1, 0.1):
        s.box((0.262, 0.04, 0.27), STRIPE, (0, y, 0.25), bevel=0.005)
    s.cylinder(0.05, 0.1, skin, (0, 0, 0.56), 10)
    s.ball((0.095, 0.08, 0.115), skin, (0.012, 0, 0.72), 14, 10)
    with s.at(0, 0, 0.75, roll=-4):
        s.turned([(0.125, 0), (0.122, 0.03), (0.1, 0.09), (0.05, 0.13), (0, 0.14)], helmet, 16)
        with s.at(0.02, 0, 0, scale=(1.2, 1, 1)):
            s.turned([(0.0, -0.004), (0.135, -0.004), (0.138, 0.01), (0.1, 0.016)], helmet, 16)
    if seated:
        for y in (-0.1, 0.1):
            s.rod((0, y, 0.0), (0.42, y * 1.3, 0.04), 0.08, TROUSERS, 8, 0.06)
            s.rod((0.42, y * 1.3, 0.04), (0.5, y * 1.3, -0.38), 0.06, TROUSERS, 8, 0.05)
            s.rod((0.0, y * 2.1, 0.48), (0.2, y * 2.4, 0.26), 0.05, SHIRT, 8, 0.045)
            s.rod((0.2, y * 2.4, 0.26), (0.46, y * 1.2, 0.3), 0.045, SHIRT, 8, 0.035)
            s.ball(0.045, skin, (0.48, y * 1.1, 0.31), 8, 6)


def arm(s: Shape, skin: Paint = SKIN) -> None:
    s.ball((0.062, 0.062, 0.07), VEST, (0, 0, -0.01), 10, 7)
    s.rod((0, 0, -0.02), (0.015, 0, -0.29), 0.05, SHIRT, 9, 0.042, 0.15)
    s.rod((0.015, 0, -0.28), (0.07, 0, -0.53), 0.042, SHIRT, 9, 0.034, 0.15)
    s.ball((0.042, 0.03, 0.055), skin, (0.08, 0, -0.58), 9, 6)


def leg(s: Shape) -> None:
    s.rod((0, 0, 0.0), (0.01, 0, -0.44), 0.085, TROUSERS, 10, 0.062, 0.15)
    s.rod((0.01, 0, -0.43), (0, 0, -0.84), 0.062, TROUSERS, 10, 0.05, 0.15)
    s.box((0.25, 0.1, 0.08), BOOT, (0.045, 0, -0.9), bevel=0.025)


def flight_case(s: Shape, w=1.2, d=0.6, h=0.75) -> None:
    with s.at(z=0.12):
        s.box((w, d, h), Paint("#1f2124", 0.55), cut=0.3, bevel=0.01)
        for x in (-w / 2, w / 2):
            for y in (-d / 2, d / 2):
                s.box((0.045, 0.045, h + 0.01), ALU, (x * 0.985, y * 0.97, -0.005), cut=0.4)
        for z in (0, h - 0.035, h * 0.66):
            for y in (-d / 2, d / 2):
                s.box((w, 0.03, 0.035), ALU, (0, y * 0.985, z), cut=0.4)
            for x in (-w / 2, w / 2):
                s.box((0.03, d, 0.035), ALU, (x * 0.985, 0, z), cut=0.4)
        for x in (-w / 2, w / 2):
            for y in (-d / 2, d / 2):
                for z in (0.02, h - 0.02):
                    s.ball(0.045, ALU, (x * 0.97, y * 0.95, z), 8, 6)
        for x in (-w / 4, w / 4):
            s.box((0.14, 0.02, 0.1), STEEL, (x, -d / 2 - 0.005, h * 0.3))
            s.box((0.09, 0.02, 0.09), STEEL, (x, -d / 2 - 0.005, h * 0.62))
    for x in (-w / 2 + 0.12, w / 2 - 0.12):
        for y in (-d / 2 + 0.1, d / 2 - 0.1):
            s.cylinder(0.05, 0.11, RUBBER, (x, y, 0), 8)


def ladder(s: Shape, h=2.4) -> None:
    for side in (-1, 1):
        for x in (-0.26, 0.26):
            s.rod((x * 1.1, side * 0.55, 0), (x * 0.75, side * 0.06, h), 0.022, ALU, 6, cut=0.6)
        for k in range(1, 9):
            f = k / 9
            y, half = side * (0.55 - 0.49 * f), 0.26 * (1.1 - 0.35 * f)
            s.box((2 * half, 0.07 if side < 0 else 0.025, 0.022), ALU, (0, y, h * f))
    s.box((0.44, 0.22, 0.04), Paint("#d8281e", 0.5), (0, 0, h - 0.01))


def trolley(s: Shape) -> None:
    s.box((1.2, 0.7, 0.05), Paint("#2f6fb0", 0.5), (0, 0, 0.16), bevel=0.01)
    for x in (-0.48, 0.48):
        for y in (-0.26, 0.26):
            s.cylinder(0.06, 0.14, RUBBER, (x, y, 0), 8)
    for y in (-0.3, 0.3):
        s.rod((-0.56, y, 0.2), (-0.62, y, 1.0), 0.018, STEEL, 6)
    s.rod((-0.62, -0.3, 1.0), (-0.62, 0.3, 1.0), 0.018, STEEL, 6)
    for x, y, h in ((0.1, 0.0, 0.34), (0.36, 0.1, 0.28), (-0.25, -0.08, 0.3)):
        s.box((0.4, 0.44, h), Paint("#c39a68", 0.9), (x, y, 0.21), bevel=0.01, cut=0.3)


def box_in_hands(s: Shape) -> None:
    s.box((0.34, 0.46, 0.3), Paint("#c39a68", 0.9), cut=0.2, bevel=0.01)
    s.box((0.344, 0.06, 0.304), Paint("#e2c79a", 0.5), skip="-z")


def truss(s: Shape, p, q, size=0.4, paint: Paint = ALU, bay=0.5) -> None:
    """A square lattice beam between two points."""
    from mathutils import Vector

    p, q = Vector(p), Vector(q)
    along = (q - p).normalized()
    side = along.cross(Vector((0, 0, 1)) if abs(along.z) < 0.9 else Vector((0, 1, 0))).normalized()
    up = side.cross(along).normalized()
    half, r = size / 2, size * 0.065
    corner = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    edge = [side * a * half + up * b * half for a, b in corner]
    for e in edge:
        s.rod(p + e, q + e, r, paint, 6, cut=0.8)
    length = (q - p).length
    n = max(1, round(length / bay))
    for i in range(n):
        a, b = p + along * length * i / n, p + along * length * (i + 1) / n
        for k in range(4):
            e, f = edge[k], edge[(k + 1) % 4]
            s.rod(a + e if i % 2 else a + f, b + f if i % 2 else b + e, r * 0.5, paint, 4)
    for end in (p, q):
        for k in range(4):
            s.rod(end + edge[k], end + edge[(k + 1) % 4], r * 0.9, paint, 5)


def spotlight(s: Shape, turn=0.0, tilt=35.0, glow=6.0, color="#fff1d6") -> None:
    """Hangs from the origin."""
    s.box((0.05, 0.05, 0.16), BLACK, (0, 0, -0.16))
    with s.at(0, 0, -0.3, turn, tilt):
        s.box((0.22, 0.24, 0.3), BLACK, (0, 0, -0.14), bevel=0.02)
        s.sheet((-0.09, -0.1, -0.145), (0, 0.2, 0), (0.18, 0, 0), Paint(color, 0.3, 0, glow))


def bollard(s: Shape, h=1.0, stripes=5) -> None:
    for k in range(stripes):
        s.cylinder(0.07, h / stripes, YELLOW if k % 2 == 0 else BLACK, (0, 0, k * h / stripes), 12, caps=k == stripes - 1)
