import { BufferGeometry, Color, DoubleSide, Float32BufferAttribute, Mesh, ShaderMaterial } from "three";
import type { Path } from "./path";

const HALF = 0.34;

const VERTEX = /* glsl */ `
  varying vec2 vWay;
  void main() {
    vWay = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

/** Floor tape: dashes while an offer is open, a full line once it is booked, arrows that run towards the dock. */
const FRAGMENT = /* glsl */ `
  varying vec2 vWay;
  uniform vec3 uColor;
  uniform float uFrom, uTo, uTime, uDash, uAlpha, uWidth, uArrows, uCase;

  float stroke(float d, float w) {
    float soft = fwidth(d) * 0.75;
    return 1.0 - smoothstep(w - soft, w + soft, abs(d));
  }

  float shape(float s, float v, float grow) {
    float run = s - uTime * 0.55;
    float dash = stroke(mod(run, 0.62) - 0.2, 0.17 + grow);
    float core = stroke(v, uWidth + grow) * mix(1.0, dash, uDash);
    float c = mod(run, 4.34);
    float zone = step(c, 1.08) * uArrows;
    float edge = 1.0 - smoothstep(0.25, 0.27, abs(v) - grow);
    float arrows = max(stroke(c + abs(v) - 0.56, 0.085 + grow), stroke(c + abs(v) - 0.9, 0.085 + grow)) * edge;
    return mix(core, arrows, zone);
  }

  void main() {
    float s = vWay.x;
    if (s < uFrom || s > uTo) discard;
    float v = vWay.y * ${HALF.toFixed(2)};
    float line = shape(s, v, 0.0);
    float casing = shape(s, v, 0.035) * uCase;
    float alpha = max(line, casing) * uAlpha;
    if (alpha < 0.01) discard;
    gl_FragColor = vec4(mix(vec3(0.011), uColor, line), alpha);
    #include <colorspace_fragment>
  }
`;

export class Ribbon {
  readonly mesh: Mesh<BufferGeometry, ShaderMaterial>;

  constructor(
    readonly path: Path,
    { color = "#ffd000", width = 0.07, arrows = true, dashed = false, casing = 0.5 } = {},
  ) {
    const geometry = new BufferGeometry();
    const [place, way, index]: [number[], number[], number[]] = [[], [], []];
    path.points.forEach(([x, y], i) => {
      const [a, b] = [path.points[Math.max(0, i - 1)]!, path.points[Math.min(path.points.length - 1, i + 1)]!];
      const size = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
      const side = [(-(b[1] - a[1]) / size) * HALF, ((b[0] - a[0]) / size) * HALF] as const;
      place.push(x + side[0], 0, -(y + side[1]), x - side[0], 0, -(y - side[1]));
      way.push(path.at[i]!, 1, path.at[i]!, -1);
      if (i) index.push(2 * i - 2, 2 * i - 1, 2 * i, 2 * i, 2 * i - 1, 2 * i + 1);
    });
    geometry.setAttribute("position", new Float32BufferAttribute(place, 3));
    geometry.setAttribute("uv", new Float32BufferAttribute(way, 2));
    geometry.setIndex(index);
    const material = new ShaderMaterial({
      vertexShader: VERTEX,
      fragmentShader: FRAGMENT,
      transparent: true,
      depthWrite: false,
      side: DoubleSide,
      uniforms: {
        uColor: { value: new Color(color) },
        uFrom: { value: 0 },
        uTo: { value: path.length },
        uTime: { value: 0 },
        uDash: { value: dashed ? 1 : 0 },
        uAlpha: { value: 1 },
        uWidth: { value: width },
        uArrows: { value: arrows ? 1 : 0 },
        uCase: { value: casing },
      },
    });
    this.mesh = new Mesh(geometry, material);
    this.mesh.renderOrder = 2;
  }

  set(name: "uFrom" | "uTo" | "uDash" | "uAlpha" | "uTime" | "uWidth", value: number) {
    this.mesh.material.uniforms[name]!.value = value;
  }

  get(name: "uFrom" | "uTo" | "uDash" | "uAlpha" | "uTime" | "uWidth"): number {
    return this.mesh.material.uniforms[name]!.value as number;
  }

  get color(): Color {
    return this.mesh.material.uniforms.uColor!.value as Color;
  }

  dispose() {
    this.mesh.removeFromParent();
    this.mesh.geometry.dispose();
    this.mesh.material.dispose();
  }
}
