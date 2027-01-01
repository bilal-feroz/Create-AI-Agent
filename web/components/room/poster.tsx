"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import type { TwinLot, VenueKey, VenuePage } from "@/lib/twin";

const [W, H] = [1600, 960];

/** The rendered picture of a venue, with pins where the lots stand. For slow computers, and while 3D loads. */
export function Poster({ venue, page, pins }: { venue: VenueKey; page: VenuePage; pins: { lot: TwinLot; label: ReactNode }[] }) {
  const box = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const watch = new ResizeObserver(() => setSize({ w: el.clientWidth, h: el.clientHeight }));
    watch.observe(el);
    return () => watch.disconnect();
  }, []);
  const scale = Math.max(size.w / W, size.h / H);
  return (
    <div ref={box} className="absolute inset-0 overflow-hidden">
      <img src={`/venues/${venue}/poster.webp`} alt="" className="h-full w-full object-cover" />
      {pins.map(({ lot, label }) => {
        const [x, y] = project(page, [lot.spot[0], lot.spot[1], 1]);
        return (
          <div key={lot.id} className="absolute" style={{ left: size.w / 2 + x * W * scale, top: size.h / 2 + y * H * scale }}>
            {label}
          </div>
        );
      })}
    </div>
  );
}

/** Where a point is in the picture: from its middle, as a share of its size. Same camera as `art/build.py`. */
export function project({ view }: Pick<VenuePage, "view">, point: [number, number, number]): [number, number] {
  const [a, e] = [(view.azimuth * Math.PI) / 180, (view.height * Math.PI) / 180];
  const from = point.map((c, i) => c - view.target[i]!);
  const along = (way: number[]) => from.reduce((n, c, i) => n + c * way[i]!, 0);
  const right = along([Math.cos(a), Math.sin(a), 0]);
  const up = along([-Math.sin(e) * Math.sin(a), Math.sin(e) * Math.cos(a), Math.cos(e)]);
  const nearer = along([Math.cos(e) * Math.sin(a), -Math.cos(e) * Math.cos(a), Math.sin(e)]);
  const height = 2 * Math.tan((view.lens * Math.PI) / 360) * (view.distance - nearer);
  return [(right / height) * (H / W), -up / height];
}
