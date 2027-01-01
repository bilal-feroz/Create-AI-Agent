"""Light, baking and export. Turns Shapes into files the web page can load."""

import json
import math
import struct
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

from shape import Shape

HERE = Path(__file__).parent
WORK = HERE / ".work"
OUT = HERE.parent / "web" / "public" / "venues"


def fresh():
    """An empty scene that renders with Cycles on the graphics card when there is one."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "METAL"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.refresh_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == kind
            scene.cycles.device = "GPU"
            break
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 5
    scene.cycles.sample_clamp_indirect = 4
    scene.view_settings.view_transform = "Standard"
    scene.world = bpy.data.worlds.new("world")
    return scene


def font():
    return bpy.data.fonts.load(str(WORK / "barlow-condensed-700.ttf"), check_existing=True)


def paint_material():
    """Reads color, roughness, metal and glow from the faces."""
    if found := bpy.data.materials.get("paint"):
        return found
    mat = bpy.data.materials.new("paint")
    tree = mat.node_tree
    tree.nodes.clear()
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    base = tree.nodes.new("ShaderNodeAttribute")
    base.attribute_name = "base"
    surface = tree.nodes.new("ShaderNodeAttribute")
    surface.attribute_name = "surface"
    split = tree.nodes.new("ShaderNodeSeparateXYZ")
    link = tree.links.new
    link(surface.outputs["Vector"], split.inputs[0])
    link(base.outputs["Color"], bsdf.inputs["Base Color"])
    link(split.outputs[0], bsdf.inputs["Roughness"])
    link(split.outputs[1], bsdf.inputs["Metallic"])
    link(base.outputs["Color"], bsdf.inputs["Emission Color"])
    link(split.outputs[2], bsdf.inputs["Emission Strength"])
    link(bsdf.outputs[0], out.inputs[0])
    return mat


def sky(color, strength: float) -> None:
    tree = bpy.context.scene.world.node_tree
    node = next(n for n in tree.nodes if n.type == "BACKGROUND")
    node.inputs["Color"].default_value = (*color, 1)
    node.inputs["Strength"].default_value = strength


def sun(direction, strength: float, color=(1, 1, 1), angle=6.0):
    """direction points from the light to the ground."""
    data = bpy.data.lights.new("sun", "SUN")
    data.energy, data.color, data.angle = strength, color, math.radians(angle)
    return _light(data, (0, 0, 10), Vector(direction))


def area(at, size, power: float, color=(1, 1, 1), look=(0, 0, -1)):
    data = bpy.data.lights.new("area", "AREA")
    data.shape = "RECTANGLE"
    data.size, data.size_y = size
    data.energy, data.color = power, color
    return _light(data, at, Vector(look))


def spot(at, to, power: float, color=(1, 1, 1), cone=50.0, soft=0.6, radius=0.1):
    data = bpy.data.lights.new("spot", "SPOT")
    data.energy, data.color, data.spot_size, data.spot_blend = power, color, math.radians(cone), soft
    data.shadow_soft_size = radius
    return _light(data, at, Vector(to) - Vector(at))


def bulb(at, power: float, color=(1, 0.8, 0.55), radius=0.08):
    data = bpy.data.lights.new("bulb", "POINT")
    data.energy, data.color, data.shadow_soft_size = power, color, radius
    return _light(data, at, Vector((0, 0, -1)))


def _light(data, at, look: Vector):
    ob = bpy.data.objects.new(data.name, data)
    ob.location = at
    ob.rotation_euler = look.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(ob)
    return ob


def camera(at, to, lens_deg: float | None = None, ortho: float | None = None):
    data = bpy.data.cameras.new("camera")
    data.sensor_fit = "VERTICAL" if ortho is None else "HORIZONTAL"
    if ortho is not None:
        data.type, data.ortho_scale = "ORTHO", ortho
    else:
        data.angle = math.radians(lens_deg)
    data.clip_end = 500
    ob = bpy.data.objects.new("camera", data)
    ob.location = at
    look = Vector(to) - Vector(at)
    ob.rotation_euler = (0, 0, 0) if abs(look.x) + abs(look.y) < 1e-6 else look.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.scene.camera = ob
    return ob


def render(size, samples: int, transparent=False) -> np.ndarray:
    """The picture as linear numbers, first row at the top."""
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = transparent
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    settings = scene.render.image_settings
    settings.file_format, settings.color_mode, settings.color_depth = "OPEN_EXR", "RGBA", "32"
    path = str(WORK / "render.exr")
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(path)
    image.colorspace_settings.name = "Non-Color"
    pixels = np.empty(size[0] * size[1] * 4, np.float32)
    image.pixels.foreach_get(pixels)
    bpy.data.images.remove(image)
    return pixels.reshape(size[1], size[0], 4)[::-1].copy()


def tone(x: np.ndarray, exposure=1.0) -> np.ndarray:
    """Straight for dark and middle values, a soft shoulder for the bright ones. Linear in, linear out, 0 to 1."""
    x = np.maximum(x * exposure, 0)
    knee = 0.45

    def curve(v):
        return np.where(v < knee, v, knee + (1 - knee) * np.tanh((v - knee) / (1 - knee)))

    # Bright colored light would turn white when each channel stops on its own, so most of the hue is kept.
    top = np.maximum(x.max(axis=-1, keepdims=True), 1e-6)
    return 0.3 * curve(x) + 0.7 * x * curve(top) / top


def srgb(x: np.ndarray) -> np.ndarray:
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(np.maximum(x, 1e-9), 1 / 2.4) - 0.055)


def save_webp(pixels: np.ndarray, path: Path, exposure=1.0, quality=88) -> None:
    """Straight alpha, tone curve applied."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb, alpha = pixels[..., :3], np.clip(pixels[..., 3:4], 0, 1)
    rgb = np.where(alpha > 1e-4, rgb / np.maximum(alpha, 1e-4), 0)
    done = np.concatenate([srgb(tone(rgb, exposure)), alpha], axis=2).astype(np.float32)[::-1]
    h, w = done.shape[:2]
    image = bpy.data.images.new("out", w, h, alpha=True)
    image.alpha_mode = "STRAIGHT"
    image.pixels.foreach_set(done.ravel())
    image.file_format = "WEBP"
    image.filepath_raw = str(path)
    image.save(quality=quality)
    bpy.data.images.remove(image)


class Corners:
    """The corners of every face of some objects: what gets a baked color and what is written to the file."""

    def __init__(self, objects):
        self.counts, parts = [], []
        for ob in objects:
            mesh = ob.data
            n, polys = len(mesh.loops), len(mesh.polygons)
            co = np.empty(len(mesh.vertices) * 3, np.float32)
            mesh.vertices.foreach_get("co", co)
            turn = np.array(ob.matrix_world, np.float32)
            co = co.reshape(-1, 3) @ turn[:3, :3].T + turn[:3, 3]
            vert, start, total = np.empty(n, np.int32), np.empty(polys, np.int32), np.empty(polys, np.int32)
            mesh.loops.foreach_get("vertex_index", vert)
            mesh.polygons.foreach_get("loop_start", start)
            mesh.polygons.foreach_get("loop_total", total)
            normal, flat = np.empty(n * 3, np.float32), np.empty(polys * 3, np.float32)
            mesh.corner_normals.foreach_get("vector", normal)
            mesh.polygons.foreach_get("normal", flat)
            base, surface = np.empty(polys * 4, np.float32), np.empty(polys * 3, np.float32)
            mesh.attributes["base"].data.foreach_get("color", base)
            mesh.attributes["surface"].data.foreach_get("vector", surface)
            mesh.calc_loop_triangles()
            tris, owner = np.empty(len(mesh.loop_triangles) * 3, np.int32), np.empty(len(mesh.loop_triangles), np.int32)
            mesh.loop_triangles.foreach_get("loops", tris)
            mesh.loop_triangles.foreach_get("polygon_index", owner)
            rot = turn[:3, :3].T
            parts.append(
                dict(
                    co=co[vert], normal=normal.reshape(-1, 3) @ rot, flat=flat.reshape(-1, 3) @ rot, total=total,
                    base=base.reshape(-1, 4), surface=surface.reshape(-1, 3), tris=tris.reshape(-1, 3), owner=owner,
                )
            )  # fmt: skip
            self.counts.append((n, polys, len(owner)))
        loops = np.cumsum([0] + [c[0] for c in self.counts])
        polys = np.cumsum([0] + [c[1] for c in self.counts])
        for i, p in enumerate(parts):
            p["tris"] = p["tris"] + loops[i]
            p["owner"] = p["owner"] + polys[i]
        for key in parts[0]:
            setattr(self, key, np.concatenate([p[key] for p in parts]))
        self.face = np.repeat(np.arange(len(self.total)), self.total)
        self.color = np.ones((len(self.co), 3), np.float32)
        self.names = [ob.name for ob in objects]

    def bake(self, kind: str, samples: int) -> np.ndarray:
        """Light at each corner, measured a little inside its face so that touching parts do not turn it black."""
        middle = np.zeros((len(self.total), 3), np.float32)
        np.add.at(middle, self.face, self.co)
        middle /= self.total[:, None]
        points = self.co + (middle[self.face] - self.co) * 0.12 + self.flat[self.face] * 0.0015
        mesh = bpy.data.meshes.new("bake")
        starts = np.concatenate([[0], np.cumsum(self.total)[:-1]]).astype(np.int32)
        mesh.vertices.add(len(points))
        mesh.vertices.foreach_set("co", points.astype(np.float32).ravel())
        mesh.loops.add(len(points))
        mesh.loops.foreach_set("vertex_index", np.arange(len(points), dtype=np.int32))
        mesh.polygons.add(len(starts))
        mesh.polygons.foreach_set("loop_start", starts)
        mesh.update(calc_edges=True)
        mesh.polygons.foreach_set("use_smooth", np.ones(len(starts), bool))
        mesh.normals_split_custom_set(self.normal.tolist())
        mesh.attributes.new("base", "FLOAT_COLOR", "FACE").data.foreach_set("color", self.base.ravel())
        mesh.attributes.new("surface", "FLOAT_VECTOR", "FACE").data.foreach_set("vector", self.surface.ravel())
        mesh.materials.append(paint_material())
        mesh.color_attributes.new("light", "FLOAT_COLOR", "POINT")
        mesh.color_attributes.active_color = mesh.color_attributes["light"]
        ob = bpy.data.objects.new("bake", mesh)
        scene = bpy.context.scene
        scene.collection.objects.link(ob)
        # It must not light or shade anything. Cycles drops an object that no ray can see, so the camera still may.
        for flag in ("diffuse", "glossy", "transmission", "volume_scatter", "shadow"):
            setattr(ob, f"visible_{flag}", False)
        for other in scene.objects:
            other.select_set(False)
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        scene.cycles.samples = samples
        scene.render.bake.target = "VERTEX_COLORS"
        scene.render.bake.use_clear = True
        bpy.ops.object.bake(type=kind)
        values = np.empty(len(points) * 4, np.float32)
        ob.data.color_attributes["light"].data.foreach_get("color", values)
        bpy.data.objects.remove(ob)
        bpy.data.meshes.remove(mesh)
        light = values.reshape(-1, 4)[:, :3]
        if light.mean() < 0.01:
            raise SystemExit("The bake came out black")
        return light


CLASSES = ("matte", "metal", "gloss", "glow")


def write_glb(path: Path, corners: Corners, lit: bool) -> dict:
    """One node for each object. Lit files carry normals and are split by surface, others carry only their baked color."""
    rough, metal, glow = corners.surface.T
    kind = np.where(glow > 0.3, 3, np.where(metal > 0.4, 1, np.where(rough < 0.2, 2, 0))) if lit else np.zeros(len(rough), int)
    low, high = corners.co.min(0), corners.co.max(0)
    span = float((high - low).max()) / 2
    center = (low + high) / 2
    blob, views, accessors, meshes, nodes = bytearray(), [], [], [], []

    def store(data: np.ndarray, target: int, component: int, shape: str, **extra) -> int:
        while len(blob) % 4:
            blob.append(0)
        view = {"buffer": 0, "byteOffset": len(blob), "byteLength": data.nbytes, "target": target}
        if data.ndim == 2 and target == 34962:
            view["byteStride"] = data.strides[0]
        views.append(view)
        blob.extend(data.tobytes())
        accessors.append({"bufferView": len(views) - 1, "componentType": component, "count": len(data), "type": shape, **extra})
        return len(accessors) - 1

    def y_up(v):
        return np.stack([v[:, 0], v[:, 2], -v[:, 1]], axis=1)

    at = 0
    total = 0
    for name, (_, _, count) in zip(corners.names, corners.counts, strict=True):
        tris, owner = corners.tris[at : at + count], corners.owner[at : at + count]
        at += count
        primitives = []
        for k in range(4):
            pick = tris[kind[owner] == k].ravel()
            if not len(pick):
                continue
            place = np.round((corners.co[pick] - center) / span * 32767).astype(np.int16)
            light = np.round(np.clip(corners.color[pick], 0, 1) * 65535).astype(np.uint16)
            normal = np.round(corners.normal[pick] * 127).astype(np.int8) if lit else np.zeros((len(pick), 3), np.int8)
            rows = np.concatenate([place, light.astype(np.int32), normal], axis=1)
            unique, index = np.unique(rows, axis=0, return_inverse=True)
            index = index.ravel()
            # Put vertices in the order of first use, which packs better and draws faster.
            first = np.full(len(unique), len(index))
            np.minimum.at(first, index, np.arange(len(index)))
            order = np.argsort(first)
            rank = np.empty_like(order)
            rank[order] = np.arange(len(order))
            unique, index = unique[order], rank[index]
            pos = np.zeros((len(unique), 4), np.int16)
            pos[:, :3] = y_up(unique[:, :3])
            lo, hi = pos[:, :3].min(0).tolist(), pos[:, :3].max(0).tolist()
            col = np.full((len(unique), 4), 65535, np.uint16)
            col[:, :3] = unique[:, 3:6]
            attributes = {
                "POSITION": store(pos, 34962, 5122, "VEC3", normalized=True, min=lo, max=hi),
                "COLOR_0": store(col, 34962, 5123, "VEC4", normalized=True),
            }
            if lit:
                nor = np.zeros((len(unique), 4), np.int8)
                nor[:, :3] = y_up(unique[:, 6:9])
                attributes["NORMAL"] = store(nor, 34962, 5120, "VEC3", normalized=True)
            wide = len(unique) > 65535
            indices = store(index.astype(np.uint32 if wide else np.uint16), 34963, 5125 if wide else 5123, "SCALAR")
            primitives.append({"attributes": attributes, "indices": indices, "material": k if lit else 0})
            total += len(index) // 3
        if not primitives:
            continue
        meshes.append({"name": name, "primitives": primitives})
        # The mesh is stored from -1 to 1. The node puts it back to metres.
        nodes.append(
            {"name": name, "mesh": len(meshes) - 1, "scale": [span] * 3,
             "translation": [float(center[0]), float(center[2]), float(-center[1])]}
        )  # fmt: skip
    doc = {
        "asset": {"version": "2.0", "generator": "aftershow art"},
        "extensionsUsed": ["KHR_mesh_quantization"],
        "extensionsRequired": ["KHR_mesh_quantization"],
        "scene": 0,
        "scenes": [{"nodes": list(range(len(nodes)))}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": [{"name": n} for n in (CLASSES if lit else ("baked",))],
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(blob)}],
    }
    head = json.dumps(doc, separators=(",", ":")).encode()
    head += b" " * (-len(head) % 4)
    blob += b"\0" * (-len(blob) % 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(head) + 8 + len(blob)))
        f.write(struct.pack("<II", len(head), 0x4E4F534A) + head)
        f.write(struct.pack("<II", len(blob), 0x004E4942) + blob)
    return {"triangles": total, "kb": path.stat().st_size // 1024}


def objects_of(shapes: list[Shape]):
    return [s.object(paint_material()) for s in shapes]


__all__ = ["Matrix", "Vector"]
