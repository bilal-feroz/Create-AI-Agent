"use client";

import { useFrame, useLoader } from "@react-three/fiber";
import { useGLTF } from "@react-three/drei";
import { useEffect, useMemo } from "react";
import {
  DoubleSide, MathUtils, Mesh, MeshBasicMaterial, PlaneGeometry, ShaderMaterial, SRGBColorSpace, TextureLoader, Vector4, type Texture,
} from "three";
import type { VenueKey, VenuePage } from "@/lib/twin";

const PLACE = /* glsl */ `
  varying vec2 vUv;
  varying vec2 vSpot;
  void main() {
    vUv = uv;
    vec4 world = modelMatrix * vec4(position, 1.0);
    vSpot = vec2(world.x, -world.z);
    gl_Position = projectionMatrix * viewMatrix * world;
  }
`;

const MAX_SETS = 8;

/** Two pictures of the floor, with and without the stands. Each spot changes over when its stand is gone. */
const FLOOR = /* glsl */ `
  varying vec2 vUv;
  varying vec2 vSpot;
  uniform sampler2D uFull, uBare;
  uniform vec4 uSets[${MAX_SETS}];
  void main() {
    float bare = 0.0;
    for (int i = 0; i < ${MAX_SETS}; i++) {
      float near = 1.0 - smoothstep(uSets[i].z * 0.9, uSets[i].z * 1.35 + 0.01, distance(vSpot, uSets[i].xy));
      bare = max(bare, near * uSets[i].w);
    }
    gl_FragColor = vec4(mix(texture2D(uFull, vUv).rgb, texture2D(uBare, vUv).rgb, bare), 1.0);
    #include <colorspace_fragment>
  }
`;

/** The surroundings fade out towards their edge, and water moves a little. */
const GROUND = /* glsl */ `
  varying vec2 vUv;
  varying vec2 vSpot;
  uniform sampler2D uMap;
  uniform vec4 uArea, uWater;
  uniform float uTime;
  void main() {
    vec2 at = vUv;
    bool wet = vSpot.x > uWater.x && vSpot.y > uWater.y && vSpot.x < uWater.z && vSpot.y < uWater.w;
    if (wet) {
      vec2 size = uArea.zw - uArea.xy;
      float calm = smoothstep(0.0, 1.2, uWater.z - vSpot.x);
      at += calm * vec2(sin(vSpot.y * 2.1 + uTime * 0.9) + sin(vSpot.x * 1.3 - uTime * 0.7), cos(vSpot.x * 1.9 + uTime * 0.8)) * 0.045 / size;
    }
    vec2 inner = min(vSpot - uArea.xy, uArea.zw - vSpot);
    float edge = smoothstep(0.5, 9.0, min(inner.x, inner.y));
    gl_FragColor = vec4(texture2D(uMap, at).rgb, edge);
    #include <colorspace_fragment>
  }
`;

/** Walls, stands and plants. Their light is already in the colours, so they cost almost nothing to draw. */
export function Venue({ venue, page, evening }: { venue: VenueKey; page: VenuePage; evening: () => number }) {
  const base = `/venues/${venue}/`;
  const { scene } = useGLTF(`${base}venue.glb`, false, false);
  const [full, bare, ground] = useLoader(TextureLoader, [`${base}floor.webp`, `${base}floor-bare.webp`, `${base}ground.webp`]) as [
    Texture, Texture, Texture,
  ];

  const model = useMemo(() => {
    const copy = scene.clone(true);
    const material = new MeshBasicMaterial({ vertexColors: true, side: DoubleSide, toneMapped: false });
    copy.traverse((o) => {
      if (o instanceof Mesh) o.material = material;
    });
    return { copy, material };
  }, [scene]);

  const sets = useMemo(
    () =>
      page.sets.map((s) => {
        const node = model.copy.getObjectByName(s.name);
        return { ...s, node, home: node?.position.y ?? 0, amount: -1 };
      }),
    [page, model],
  );

  const planes = useMemo(() => {
    for (const t of [full, bare, ground]) {
      t.colorSpace = SRGBColorSpace;
      t.anisotropy = 8;
      t.needsUpdate = true;
    }
    const floor = new ShaderMaterial({
      vertexShader: PLACE,
      fragmentShader: FLOOR,
      uniforms: {
        uFull: { value: full },
        uBare: { value: bare },
        uSets: { value: Array.from({ length: MAX_SETS }, () => new Vector4(0, 0, 0, 0)) },
      },
    });
    const around = new ShaderMaterial({
      vertexShader: PLACE,
      fragmentShader: GROUND,
      transparent: true,
      depthWrite: false,
      uniforms: {
        uMap: { value: ground },
        uArea: { value: new Vector4(...page.ground) },
        uWater: { value: new Vector4(...(page.water ?? [0, 0, -1, -1])) },
        uTime: { value: 0 },
      },
    });
    const plane = (area: VenuePage["floor"], height: number, material: ShaderMaterial, order: number) => {
      const [x0, y0, x1, y1] = area;
      const mesh = new Mesh(new PlaneGeometry(x1 - x0, y1 - y0), material);
      mesh.rotation.x = -Math.PI / 2;
      mesh.position.set((x0 + x1) / 2, height, -(y0 + y1) / 2);
      mesh.renderOrder = order;
      return mesh;
    };
    return { floor: plane(page.floor, 0.004, floor, 0), ground: plane(page.ground, page.groundZ, around, -1) };
  }, [full, bare, ground, page]);

  useEffect(
    () => () => {
      model.material.dispose();
      for (const p of [planes.floor, planes.ground]) {
        p.geometry.dispose();
        p.material.dispose();
      }
    },
    [model, planes],
  );

  useFrame((_, dt) => {
    planes.ground.material.uniforms.uTime!.value += Math.min(dt, 0.1);
    const now = evening();
    const spots = planes.floor.material.uniforms.uSets!.value as Vector4[];
    sets.forEach((s, i) => {
      const goal = MathUtils.smoothstep(now, s.gone - 0.02, s.gone + 0.03);
      s.amount = s.amount < 0 ? goal : MathUtils.damp(s.amount, goal, 1.6, Math.min(dt, 0.1));
      // A stand sinks into the floor. The platform hides it from below.
      if (s.node) {
        s.node.position.y = s.home - s.amount * 4.2;
        s.node.visible = s.amount < 0.99;
      }
      spots[i]?.set(s.x, s.y, s.r, s.amount);
    });
  });

  return (
    <>
      <primitive object={planes.ground} />
      <primitive object={planes.floor} />
      <primitive object={model.copy} />
    </>
  );
}
