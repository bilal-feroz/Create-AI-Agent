"use client";

import { Canvas, createPortal, useFrame, useThree, type ThreeEvent } from "@react-three/fiber";
import { Html, PerformanceMonitor, useGLTF } from "@react-three/drei";
import { useEffect, useMemo, useRef, useState, type ReactNode, type Ref } from "react";
import { DirectionalLight, NoToneMapping, PMREMGenerator, type Object3D } from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import type { TwinState, VenueKey, VenuePage } from "@/lib/twin";
import { Camera, type Look } from "./camera";
import { Director } from "./director";
import { newPaint, readKit } from "./kit";
import { Venue } from "./static";

export type SceneProps = {
  venue: VenueKey;
  page: VenuePage;
  state: TwinState;
  /** How far the evening is, from 0 at the start to 1 at clearance. */
  evening: number;
  focus: string | null;
  plan: boolean;
  calm: boolean;
  look: Ref<Look>;
  onPick: (lotId: string) => void;
  onBusy: (busy: boolean) => void;
  onReady: () => void;
  /** What floats above a lot, and above a truck. */
  lotLabel: (lotId: string) => ReactNode;
  truckLabel: (vehicle: string) => ReactNode;
};

export default function Scene(props: SceneProps) {
  const { page, calm } = props;
  const [sharp, setSharp] = useState(1.75);
  return (
    <Canvas
      flat
      shadows="percentage"
      dpr={[1, sharp]}
      gl={{ antialias: true, toneMapping: NoToneMapping, powerPreference: "high-performance" }}
      camera={{ fov: page.view.lens, near: 1, far: 220 }}
      frameloop={calm ? "demand" : "always"}
      style={{ touchAction: "pan-y" }}
    >
      <PerformanceMonitor onDecline={() => setSharp((s) => Math.max(0.75, s - 0.5))} flipflops={3} />
      <Inside {...props} />
    </Canvas>
  );
}

function Inside({ venue, page, state, evening, focus, plan, look, onPick, onBusy, onReady, lotLabel, truckLabel }: SceneProps) {
  const { scene } = useGLTF("/venues/kit.glb", false, false);
  const gl = useThree((s) => s.gl);
  const invalidate = useThree((s) => s.invalidate);
  const [, redraw] = useState(0);
  const time = useRef(evening);

  const director = useMemo(() => {
    const room = new RoomEnvironment();
    const maker = new PMREMGenerator(gl);
    const shine = maker.fromScene(room, 0.03).texture;
    maker.dispose();
    return new Director(readKit(scene, newPaint(shine, page.dark)), venue, page);
  }, [gl, scene, venue, page]);

  useEffect(() => {
    director.onChange = () => redraw((n) => n + 1);
    director.onBusy = onBusy;
    director.update(state);
    invalidate();
  }, [director, state, onBusy, invalidate]);

  useEffect(() => director.setFocus(focus), [director, focus]);
  useEffect(() => {
    onReady();
    return () => director.stop();
  }, [director, onReady]);

  useFrame((_, dt) => {
    // The evening runs on for a moment when the clock jumps, so stands come down one after the other.
    const gap = evening - time.current;
    time.current = Math.abs(gap) > 0.5 || gap < 0 ? evening : time.current + gap * Math.min(1, dt * 1.2);
    director.frame(dt);
  });

  const pick = (e: ThreeEvent<MouseEvent>) => {
    if (e.delta > 4) return;
    for (let o: Object3D | null = e.object; o; o = o.parent) {
      if (!o.userData.lotId) continue;
      e.stopPropagation();
      onPick(o.userData.lotId as string);
      return;
    }
  };

  return (
    <>
      <Light page={page} />
      <Venue venue={venue} page={page} evening={() => time.current} />
      <primitive object={director.root} onClick={pick} />
      {[...director.lots.values()].map((a) => {
        const content = lotLabel(a.lot.id);
        if (!content) return null;
        // A lot that has left keeps a small mark where it stood.
        return a.left ? (
          <Html key={a.lot.id} position={[a.lot.spot[0], 0.05, -a.lot.spot[1]]} zIndexRange={[8, 0]}>
            {content}
          </Html>
        ) : (
          <Hang key={`${a.lot.id} ${a.lot.id === focus}`} on={a.top} layer={a.lot.id === focus ? 3 : 2}>
            {content}
          </Hang>
        );
      })}
      {[...director.trucks.values()].map((t) => {
        const content = t.seen && truckLabel(t.vehicle);
        return content ? (
          <Hang key={t.vehicle} on={t.top} layer={1}>
            {content}
          </Hang>
        ) : null;
      })}
      <Camera ref={look} page={page} plan={plan} />
    </>
  );
}

/** Labels of trucks are at the back, then the lots, and the lot in focus is in front. */
function Hang({ on, layer, children }: { on: Object3D; layer: 1 | 2 | 3; children: ReactNode }) {
  return <>{createPortal(<Html zIndexRange={[layer * 9 + 8, layer * 9]}>{children}</Html>, on)}</>;
}

/** The sun of this venue, for everything that moves. What stands still has its light baked in. */
function Light({ page }: { page: VenuePage }) {
  const { light } = page;
  const sun = useRef<DirectionalLight>(null);
  useEffect(() => {
    const s = sun.current;
    if (!s) return;
    const [x, y, z] = light.sun;
    const size = Math.hypot(x, y, z);
    s.position.set(4 - (x / size) * 40, -(z / size) * 40, (y / size) * 40);
    s.target.position.set(4, 0, 0);
    s.target.updateMatrixWorld();
    const c = s.shadow.camera;
    Object.assign(c, { left: -22, right: 22, top: 20, bottom: -20, near: 5, far: 80 });
    c.updateProjectionMatrix();
  }, [light]);
  const ground = (size: [number, number], at: [number, number, number]) => (
    <mesh rotation-x={-Math.PI / 2} position={at} receiveShadow renderOrder={1}>
      <planeGeometry args={size} />
      <shadowMaterial opacity={light.shadow} transparent depthWrite={false} />
    </mesh>
  );
  return (
    <>
      <hemisphereLight args={[light.sky, light.earth, light.skyPower]} />
      <directionalLight
        ref={sun}
        color={light.sunColor}
        intensity={light.sunPower}
        castShadow
        shadow-mapSize={[2048, 2048]}
        shadow-bias={-0.0006}
        shadow-normalBias={0.04}
      />
      {ground([17, 12], [0, 0.012, 0])}
      {ground([20, 38], [18.6, page.groundZ + 0.01, 0])}
    </>
  );
}
