import { Group, Mesh, MeshBasicMaterial, MeshStandardMaterial, type Material, type Object3D, type Texture } from "three";

/** The moving things: trucks, the forklift, people and every lot. All from one file. */
export type Kit = {
  /** A copy that shares shapes and materials with the others. `paint` swaps in its own materials. */
  make: (name: string, paint?: Paint) => Object3D;
  paint: Paint;
  /** Width, height and depth in metres. */
  size: (name: string) => { x: number; y: number; z: number };
};

export type Paint = Record<string, Material>;

export function newPaint(shine: Texture | null, dark: boolean): Paint {
  const strength = dark ? 0.35 : 0.9;
  return {
    matte: new MeshStandardMaterial({ vertexColors: true, roughness: 0.9, metalness: 0 }),
    metal: new MeshStandardMaterial({ vertexColors: true, roughness: 0.42, metalness: 0.55, envMap: shine, envMapIntensity: strength }),
    gloss: new MeshStandardMaterial({ vertexColors: true, roughness: 0.14, metalness: 0.1, envMap: shine, envMapIntensity: strength }),
    glow: new MeshBasicMaterial({ vertexColors: true }),
  };
}

export function readKit(scene: Object3D, paint: Paint): Kit {
  const find = (name: string) => {
    const node = scene.getObjectByName(name);
    if (!node) throw new Error(`The 3D kit has no "${name}"`);
    return node;
  };
  return {
    paint,
    make(name, own = paint) {
      const copy = find(name).clone(true);
      copy.traverse((o) => {
        if (!(o instanceof Mesh)) return;
        o.material = own[(o.material as Material).name] ?? own.matte;
        o.castShadow = true;
      });
      // The node carries the scale of its compressed shape, so it goes into a clean group.
      const group = new Group();
      group.name = name;
      group.add(copy);
      return group;
    },
    size(name) {
      const node = find(name);
      const [low, high] = [[9, 9, 9], [-9, -9, -9]];
      node.traverse((o) => {
        if (!(o instanceof Mesh)) return;
        o.geometry.computeBoundingBox();
        const box = o.geometry.boundingBox!;
        (["x", "y", "z"] as const).forEach((axis, i) => {
          low[i] = Math.min(low[i]!, box.min[axis]);
          high[i] = Math.max(high[i]!, box.max[axis]);
        });
      });
      const scale = node.scale;
      return { x: (high[0]! - low[0]!) * scale.x, y: (high[1]! - low[1]!) * scale.y, z: (high[2]! - low[2]!) * scale.z };
    },
  };
}
