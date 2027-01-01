"use client";

import { CameraControls, CameraControlsImpl } from "@react-three/drei";
import { useThree } from "@react-three/fiber";
import { useEffect, useImperativeHandle, useRef, type Ref } from "react";
import { MathUtils, Vector3 } from "three";
import type { VenuePage } from "@/lib/twin";

const { ACTION } = CameraControlsImpl;

export type Look = { zoom: (closer: boolean) => void; home: () => void; visit: (spot: [number, number]) => void };

/** What should be in the picture: the platform with its walls, and the trucks in front of it. */
const FRAME: [number, number, number][] = [
  [-8.5, -6, -1.1], [8.5, -6, -1.1], [-8.5, 6, 3.6], [8.5, 6, 3.2], [-8.5, -6, 2.6], [-8.5, 6, -1], [17.8, -5.6, -1.1], [17.2, 5, -1.1], [16, 3, 2.4],
];

/** Turns with the mouse or two fingers, within limits, so nobody ends up under the floor. */
export function Camera({ page, plan, ref }: { page: VenuePage; plan: boolean; ref: Ref<Look> }) {
  const controls = useRef<CameraControls>(null);
  const size = useThree((s) => s.size);
  const camera = useThree((s) => s.camera);
  const { azimuth, height, lens } = page.view;
  const back = useRef<ReturnType<typeof setTimeout>>(undefined);
  const first = useRef(true);

  /** The distance at which the frame just fits, for this angle and this shape of window. */
  const pose = (spot?: [number, number]) => {
    const [theta, rise] = plan ? [0.0001, 89.9] : [azimuth, height];
    const [a, e] = [MathUtils.degToRad(theta), MathUtils.degToRad(rise)];
    // From the target to the eye, and the two directions of the picture. Plan coordinates.
    const eye = [Math.cos(e) * Math.sin(a), -Math.cos(e) * Math.cos(a), Math.sin(e)] as const;
    const right = [Math.cos(a), Math.sin(a), 0] as const;
    const up = [-Math.sin(e) * Math.sin(a), Math.sin(e) * Math.cos(a), Math.cos(e)] as const;
    const dot = (p: readonly number[], q: readonly number[]) => p[0]! * q[0]! + p[1]! * q[1]! + p[2]! * q[2]!;
    const across = FRAME.map((p) => dot(p, right));
    const along = FRAME.map((p) => dot(p, up));
    const [l, r, b, t] = [Math.min(...across), Math.max(...across), Math.min(...along), Math.max(...along)];
    const half = Math.tan(MathUtils.degToRad(lens / 2));
    const shape = size.width / Math.max(1, size.height);
    const far = Math.max((r - l) / 2 / (half * shape), (t - b) / 2 / half) * (plan ? 1.12 : shape < 1.7 ? 1.08 : 1.02) + 2;
    // The plan and small windows leave room for the name of the venue at the top.
    const [u, v] = [(l + r) / 2, (b + t) / 2 + (plan ? 0.7 : shape > 1 && shape < 1.7 ? 1.2 : 0)];
    const centre = [0, 1, 2].map((i) => right[i]! * u + up[i]! * v);
    // From a lot to the dock, a little closer than the whole venue.
    const goal = spot ? [(spot[0] + 11) / 2, spot[1] / 2 - 0.2, 1.8] : centre;
    const reach = spot ? far * 0.82 : far;
    const at = goal.map((c, i) => c! + eye[i]! * reach);
    return [at[0]!, at[2]!, -at[1]!, goal[0]!, goal[2]!, -goal[1]!] as const;
  };

  const go = (spot?: [number, number], smooth = true) => void controls.current?.setLookAt(...pose(spot), smooth);

  useEffect(() => {
    const c = controls.current;
    if (!c) return;
    c.smoothTime = 0.55;
    c.draggingSmoothTime = 0.12;
    c.mouseButtons = { left: ACTION.ROTATE, middle: ACTION.DOLLY, right: ACTION.TRUCK, wheel: ACTION.DOLLY };
    // One finger scrolls the page.
    c.touches = { one: ACTION.NONE, two: ACTION.TOUCH_DOLLY_ROTATE, three: ACTION.NONE };
    c.dollySpeed = 0.5;
    // Turning by hand stops the camera from going back by itself.
    const stay = () => clearTimeout(back.current);
    c.addEventListener("controlstart", stay);
    return () => {
      c.removeEventListener("controlstart", stay);
      clearTimeout(back.current);
    };
  }, []);

  useEffect(() => {
    const c = controls.current;
    if (!c) return;
    const a = MathUtils.degToRad(azimuth);
    c.minPolarAngle = plan ? 0 : MathUtils.degToRad(28);
    c.maxPolarAngle = plan ? MathUtils.degToRad(4) : MathUtils.degToRad(74);
    c.minAzimuthAngle = plan ? -0.001 : a - 0.75;
    c.maxAzimuthAngle = plan ? 0.001 : a + 0.6;
    c.minDistance = 16;
    c.maxDistance = 110;
    c.setBoundary();
    go(undefined, !first.current);
    first.current = false;
    // The pose follows from these.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [plan, size.width, size.height, page]);

  useImperativeHandle(ref, () => ({
    zoom: (closer) => {
      clearTimeout(back.current);
      const c = controls.current;
      if (c) void c.dollyTo(c.distance * (closer ? 0.78 : 1.28), true);
    },
    home: () => go(),
    /** A short look at one lot and its way out, then back to the whole venue. */
    visit: (spot) => {
      clearTimeout(back.current);
      go(spot);
      back.current = setTimeout(() => go(), 5200);
    },
  }));

  // The first frame already has the right view.
  useEffect(() => {
    const [x, y, z, tx, ty, tz] = pose();
    camera.position.set(x, y, z);
    camera.lookAt(new Vector3(tx, ty, tz));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return <CameraControls ref={controls} makeDefault />;
}
