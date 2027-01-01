"""blender -b --factory-startup --python-exit-code 1 -P build.py -- <venue> [look|bake|light]

look: one quick picture with Cycles. bake: light, colors and floor pictures for the web page.
light: only the walls and stands again, without the pictures.
"""

import importlib
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import bpy  # noqa: E402
import numpy as np  # noqa: E402

import props as p  # noqa: E402
import scenery as sc  # noqa: E402
import studio as st  # noqa: E402
from shape import Shape  # noqa: E402

VIEW = {"target": [3.3, -0.3, 0.1], "azimuth": 32, "height": 36, "distance": 60, "lens": 18}


CARGO_SCALE = 1.25  # Material is drawn a little larger than life, because the page is about the material.


def eye():
    a, e = math.radians(VIEW["azimuth"]), math.radians(VIEW["height"])
    x, y, z = VIEW["target"]
    d = VIEW["distance"]
    return (x + d * math.cos(e) * math.sin(a), y - d * math.cos(e) * math.cos(a), z + d * math.sin(e))


class Stage:
    def __init__(self, key: str):
        st.fresh()
        self.v = sc.Venue(key)
        importlib.import_module(key).build(self.v)
        v = self.v
        paint = st.paint_material()
        self.static = v.static.object(paint)
        self.sets = [s.shape.object(paint) for s in v.sets]
        self.floor = sc.plane("floor", sc.FLOOR_AREA, 0, v.floor)
        self.ground = sc.plane("ground", sc.GROUND_AREA, sc.GROUND, v.ground)
        self.floor_marks = v.floor_marks.object(paint)
        self.ground_marks = v.ground_marks.object(paint)

    def cast(self) -> None:
        """Material, a truck, a forklift and two people, only for pictures."""
        v, s = self.v, Shape("cast")
        font = st.font()
        for code, (x, y, turn) in v.page["lots"].items():
            draw = p.CARGO[v.key][code]
            with s.at(x, y, 0, turn, scale=CARGO_SCALE):
                draw(s, *([font] if draw is p.light_sign else []))
        with s.at(sc.RIGHT + 0.15, sc.DOCKS[0], sc.GROUND):
            p.truck(s)
            for x, y in p.TRUCK_WHEELS:
                with s.at(x, y, 0.46):
                    p.wheel(s)
        with s.at(sc.RIGHT + 0.15, sc.DOCKS[2], sc.GROUND):
            p.truck(s)
            for x, y in p.TRUCK_WHEELS:
                with s.at(x, y, 0.46):
                    p.wheel(s)
        with s.at(5.2, -1.3, 0, 200):
            p.forklift(s)
            with s.at(0, 0, 0.12):
                p.forks(s)
        for man in v.page["people"]:
            (x, y), (x2, y2) = man["path"][:2]
            with s.at(x, y, 0, math.degrees(math.atan2(y2 - y, x2 - x))):
                sc.person(s, p.SKINS[man["skin"]], step=16)
        self.extras = s.object(st.paint_material())

    def picture(self, size, samples, path, quality=88) -> None:
        st.camera(eye(), VIEW["target"], VIEW["lens"])
        st.save_webp(st.render(size, samples), path, self.v.exposure, quality)

    def from_above(self, show, area, pixels_per_metre, samples) -> np.ndarray:
        """Only `show` is visible to the camera, everything else still gives shadow and light."""
        x0, y0, x1, y1 = area
        hidden = [o for o in bpy.context.scene.objects if o.type == "MESH" and o not in show]
        for o in hidden:
            o.visible_camera = False
        st.camera(((x0 + x1) / 2, (y0 + y1) / 2, 60), ((x0 + x1) / 2, (y0 + y1) / 2, 0), ortho=x1 - x0)
        size = (round((x1 - x0) * pixels_per_metre), round((y1 - y0) * pixels_per_metre))
        pixels = st.render(size, samples)
        for o in hidden:
            o.visible_camera = True
        return pixels

    def light(self) -> dict:
        corners = st.Corners([self.static, *self.sets])
        corners.color = st.tone(corners.bake("COMBINED", 384), self.v.exposure).astype(np.float32)
        return st.write_glb(st.OUT / self.v.key / "venue.glb", corners, lit=False)

    def bake(self) -> None:
        v, out = self.v, st.OUT / self.v.key
        began = time.time()
        full = self.from_above([self.floor, self.floor_marks], sc.FLOOR_AREA, 120, 72)
        st.save_webp(full, out / "floor.webp", v.exposure, 90)
        for o in self.sets:
            o.hide_render = True
        bare = self.from_above([self.floor, self.floor_marks], sc.FLOOR_AREA, 120, 72)
        st.save_webp(bare, out / "floor-bare.webp", v.exposure, 90)
        for o in self.sets:
            o.hide_render = False
        ground = self.from_above([self.ground, self.ground_marks], sc.GROUND_AREA, 60, 48)
        st.save_webp(ground, out / "ground.webp", v.exposure, 86)
        pictures = time.time() - began
        report = self.light()
        page = {
            **v.page, "view": VIEW, "cargoScale": CARGO_SCALE, "docks": list(sc.DOCKS),
            "floor": list(sc.FLOOR_AREA), "ground": list(sc.GROUND_AREA), "groundZ": sc.GROUND,
            "sets": [{"name": s.name, "x": s.x, "y": s.y, "r": s.r, "gone": s.gone} for s in v.sets],
        }  # fmt: skip
        (out / "venue.json").write_text(json.dumps(page, separators=(",", ":")) + "\n", encoding="utf-8")
        self.cast()
        self.picture((1600, 960), 96, out / "poster.webp", 84)
        print("RESULT", v.key, report, f"pictures {pictures:.0f}s, all {time.time() - began:.0f}s")


if __name__ == "__main__":
    key, job = sys.argv[sys.argv.index("--") + 1 :][:2]
    stage = Stage(key)
    if job == "look":
        stage.cast()
        stage.picture((1500, 900), 64, st.WORK / f"look-{key}.webp")
    elif job == "light":
        print("RESULT", key, stage.light())
    else:
        stage.bake()
