/** A way over the floor with rounded corners. Metres; angles in radians, counterclockwise from the x axis. */
export type Point = readonly [number, number];
export type Pose = { x: number; y: number; angle: number };

const STEP = 0.12;

export class Path {
  readonly points: Point[];
  readonly at: number[];
  readonly length: number;

  constructor(corners: readonly Point[], radius = 1) {
    this.points = rounded(corners, radius);
    this.at = [0];
    for (let i = 1; i < this.points.length; i++) {
      const [a, b] = [this.points[i - 1]!, this.points[i]!];
      this.at.push(this.at[i - 1]! + Math.hypot(b[0] - a[0], b[1] - a[1]));
    }
    this.length = this.at.at(-1)!;
  }

  /** Where you are, and which way you look, after this many metres. */
  pose(metres: number): Pose {
    const s = Math.min(this.length, Math.max(0, metres));
    let i = this.at.findIndex((d) => d >= s);
    if (i < 1) i = 1;
    const [a, b] = [this.points[i - 1]!, this.points[i]!];
    const gap = this.at[i]! - this.at[i - 1]!;
    const t = gap ? (s - this.at[i - 1]!) / gap : 0;
    return { x: a[0] + (b[0] - a[0]) * t, y: a[1] + (b[1] - a[1]) * t, angle: this.#angle(i, t) };
  }

  /** Blends the direction of this piece with the next one, so nothing turns in jerks. */
  #angle(i: number, t: number): number {
    const way = (k: number) => {
      const [a, b] = [this.points[Math.max(0, k - 1)]!, this.points[Math.max(1, k)]!];
      return Math.atan2(b[1] - a[1], b[0] - a[0]);
    };
    const last = this.points.length - 1;
    const here = way(i);
    return t < 0.5
      ? turnTo(way(Math.max(1, i - 1)), here, 0.5 + t)
      : turnTo(here, way(Math.min(last, i + 1)), t - 0.5);
  }
}

/** Between two angles the short way round. */
export function turnTo(from: number, to: number, t: number): number {
  const gap = Math.atan2(Math.sin(to - from), Math.cos(to - from));
  return from + gap * t;
}

function rounded(corners: readonly Point[], radius: number): Point[] {
  const out: Point[] = [corners[0]!];
  const line = (to: Point) => {
    const from = out.at(-1)!;
    const far = Math.hypot(to[0] - from[0], to[1] - from[1]);
    const n = Math.ceil(far / STEP);
    for (let i = 1; i <= n; i++) out.push([from[0] + ((to[0] - from[0]) * i) / n, from[1] + ((to[1] - from[1]) * i) / n]);
  };
  for (let i = 1; i < corners.length - 1; i++) {
    const [a, b, c] = [corners[i - 1]!, corners[i]!, corners[i + 1]!];
    const before = Math.hypot(b[0] - a[0], b[1] - a[1]);
    const after = Math.hypot(c[0] - b[0], c[1] - b[1]);
    const [u, v]: [Point, Point] = [
      [(a[0] - b[0]) / before, (a[1] - b[1]) / before],
      [(c[0] - b[0]) / after, (c[1] - b[1]) / after],
    ];
    const half = Math.acos(Math.max(-1, Math.min(1, u[0] * v[0] + u[1] * v[1]))) / 2;
    if (half > 1.54 || half < 0.02) {
      line(b);
      continue;
    }
    const reach = Math.min(radius / Math.tan(half), before * 0.5, after * 0.5);
    const r = reach * Math.tan(half);
    const start: Point = [b[0] + u[0] * reach, b[1] + u[1] * reach];
    const end: Point = [b[0] + v[0] * reach, b[1] + v[1] * reach];
    line(start);
    const middle = [u[0] + v[0], u[1] + v[1]] as const;
    const size = Math.hypot(...middle);
    const far = r / Math.sin(half);
    const centre: Point = [b[0] + (middle[0] / size) * far, b[1] + (middle[1] / size) * far];
    const from = Math.atan2(start[1] - centre[1], start[0] - centre[0]);
    const to = Math.atan2(end[1] - centre[1], end[0] - centre[0]);
    const n = Math.max(3, Math.ceil((Math.abs(Math.PI - 2 * half) * r) / STEP));
    for (let k = 1; k <= n; k++) {
      const angle = turnTo(from, to, k / n);
      out.push([centre[0] + Math.cos(angle) * r, centre[1] + Math.sin(angle) * r]);
    }
  }
  line(corners.at(-1)!);
  return out;
}
