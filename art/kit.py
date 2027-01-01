"""blender -b --factory-startup --python-exit-code 1 -P kit.py -- [sheet|pictures|export ...]

The moving things: a picture sheet to look at, small pictures of the material, and the file for the web page.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import bpy  # noqa: E402
import numpy as np  # noqa: E402

import props as p  # noqa: E402
import studio as st  # noqa: E402
from shape import Shape  # noqa: E402


def drawn(name: str, draw, *args) -> Shape:
    s = Shape(name)
    draw(s, *args)
    return s


def parts() -> list[Shape]:
    font = st.font()
    shapes = [
        drawn("truck", p.truck), drawn("wheel", p.wheel), drawn("shutter", p.shutter),
        drawn("forklift", p.forklift), drawn("forks", p.forks),
        drawn("flight_case", p.flight_case), drawn("trolley", p.trolley), drawn("hand_box", p.box_in_hands),
        drawn("crate", p.crate),
    ]  # fmt: skip
    for i, skin in enumerate(p.SKINS):
        helmet = (p.Paint("#ffc400", 0.35), p.Paint("#f4f4f2", 0.35), p.Paint("#2f6fb0", 0.35))[i]
        shapes.append(drawn(f"torso_{i}", p.torso, skin, False, helmet))
        shapes.append(drawn(f"arm_{i}", p.arm, skin))
    shapes.append(drawn("leg", p.leg))
    for venue, lots in p.CARGO.items():
        for code, draw in lots.items():
            shapes.append(drawn(f"{venue}_{code}", draw, *([font] if draw is p.light_sign else [])))
    return shapes


def soft_light() -> None:
    st.sky((0.9, 0.95, 1.0), 0.55)
    st.sun((-0.5, 0.62, -0.95), 2.6, (1, 0.95, 0.88), 8)


def whole_person(s: Shape, skin=p.SKIN) -> None:
    with s.at(z=p.HIP):
        p.torso(s, skin)
    for y in (-0.1, 0.1):
        with s.at(0, y, p.HIP, roll=12 if y > 0 else -12):
            p.leg(s)
    for y in (-0.25, 0.25):
        with s.at(0, y, p.SHOULDER, roll=-18 if y > 0 else 18):
            p.arm(s, skin)


def sheet() -> None:
    st.fresh()
    soft_light()
    font = st.font()
    ground = Shape("ground")
    ground.sheet((-40, -40, 0), (80, 0, 0), (0, 80, 0), p.Paint("#d9d8d3", 0.9))
    s = Shape("all")
    for row, lots in enumerate(p.CARGO.values()):
        for col, draw in enumerate(lots.values()):
            with s.at(-6 + col * 3.2, 6 - row * 3.1, 0, -20):
                draw(s, *([font] if draw is p.light_sign else []))
    with s.at(8.2, 3.2, 0, -50):
        p.truck(s)
        for x, y in p.TRUCK_WHEELS:
            with s.at(x, y, 0.46):
                p.wheel(s)
    with s.at(9.5, -3.2, 0, -40):
        p.forklift(s)
        with s.at(0, 0, 0.12):
            p.forks(s)
    with s.at(12, -1.2, 0, -60):
        whole_person(s)
    with s.at(13, -2.2, 0, -100):
        whole_person(s, p.SKINS[1])
    with s.at(11.5, -4.4, 0, -20):
        p.flight_case(s)
    with s.at(13.5, -4.6, 0, -20):
        p.trolley(s)
    with s.at(14.5, 0, 0, -20):
        p.ladder(s)
    st.objects_of([ground, s])
    st.camera((9, -34, 27), (3.6, 0.6, 0.6), 24)
    st.save_webp(st.render((1920, 1200), 96), st.WORK / "kit.webp")


def pictures() -> None:
    """One small picture of every lot, seen from the same side as the venue."""
    font = st.font()
    for venue, lots in p.CARGO.items():
        for code, draw in [*lots.items(), *([("new", p.crate)] if venue == "hall" else [])]:
            scene = st.fresh()
            soft_light()
            font = st.font()
            s = drawn("lot", draw, *([font] if draw is p.light_sign else []))
            ob = s.object(st.paint_material())
            points = np.array([v.co for v in ob.data.vertices])
            low, high = points.min(0), points.max(0)
            middle = (low + high) / 2
            floor = Shape("floor")
            floor.sheet((-20, -20, 0), (40, 0, 0), (0, 40, 0), p.Paint("#ffffff", 1))
            floor.object(st.paint_material()).is_shadow_catcher = True
            view = np.array([math.sin(math.radians(32)), -math.cos(math.radians(32)), 0.62])
            view /= np.linalg.norm(view)
            right = np.array([math.cos(math.radians(32)), math.sin(math.radians(32)), 0])
            up = np.cross(right, -view)
            corners = np.array([[x, y, z] for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])])
            wide = np.ptp(corners @ right)
            tall = np.ptp(corners @ up)
            cam = st.camera(middle + view * 30, middle, 10)
            cam.data.type = "ORTHO"
            cam.data.sensor_fit = "HORIZONTAL"
            cam.data.ortho_scale = max(wide, tall * 4 / 3) * 1.16
            scene.cycles.film_exposure = 1.0
            name = "new" if code == "new" else f"{venue}-{code}"
            st.save_webp(st.render((480, 360), 128, transparent=True), st.OUT / "lots" / f"{name}.webp", 1.15, 86)


def export() -> None:
    """Colors are darkened where parts meet, because the page only adds simple light."""
    st.fresh()
    shapes = parts()
    bpy.context.scene.world.light_settings.distance = 0.6
    done = []
    for s in shapes:
        ob = s.object(st.paint_material())
        ob.hide_render = True
        done.append(ob)
    corners = st.Corners(done)
    shade = np.ones((len(corners.co), 3), np.float32)
    start = 0
    for ob, (n, _, _) in zip(done, corners.counts, strict=True):
        ob.hide_render = False
        one = st.Corners([ob])
        shade[start : start + n] = one.bake("AO", 64)
        ob.hide_render = True
        start += n
    base = corners.base[corners.face, :3]
    corners.color = base * (0.35 + 0.65 * np.clip(shade, 0, 1))
    glow = corners.surface[corners.face, 2] > 0.3
    corners.color[glow] = base[glow]
    print("RESULT", st.write_glb(st.OUT / "kit.glb", corners, lit=True))


if __name__ == "__main__":
    for job in sys.argv[sys.argv.index("--") + 1 :]:
        {"sheet": sheet, "pictures": pictures, "export": export}[job]()
