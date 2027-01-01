import { Group, MathUtils, type Object3D } from "three";
import type { VenuePage } from "@/lib/twin";
import type { Kit } from "./kit";
import { Path, turnTo, type Point } from "./path";

const HIP = 0.9;
const SHOULDER = 1.42;
const CLEAR = 1.9;

/** People who take the event down. They walk their round and step aside for the forklift. */
export class Crew {
  readonly group = new Group();
  #people: Person[];

  constructor(kit: Kit, people: VenuePage["people"]) {
    this.#people = people.map((p) => new Person(kit, p));
    this.group.add(...this.#people.map((p) => p.group));
  }

  frame(dt: number, forklift: Point | null) {
    for (const p of this.#people) p.frame(dt, forklift);
  }
}

class Person {
  readonly group = new Group();
  #path: Path;
  #pace: number;
  #done: number;
  #step = 0;
  #aside: [number, number] = [0, 0];
  #angle = 0;
  #legs: Object3D[];
  #arms: Object3D[];
  #reach: number;

  constructor(kit: Kit, { path, skin, carries, pace }: VenuePage["people"][number]) {
    this.#path = new Path([...path, path[0]!], 0.5);
    this.#pace = pace;
    this.#done = this.#path.length * ((skin * 0.37) % 1);
    this.#reach = carries === "hand_box" ? 1.15 : carries ? 0.85 : 0;
    const part = (name: string, y: number, z: number) => {
      const o = kit.make(name);
      o.position.set(0, y, z);
      this.group.add(o);
      return o;
    };
    part(`torso_${skin}`, HIP, 0);
    this.#legs = [part("leg", HIP, 0.1), part("leg", HIP, -0.1)];
    this.#arms = [part(`arm_${skin}`, SHOULDER, 0.25), part(`arm_${skin}`, SHOULDER, -0.25)];
    if (carries) {
      const load = part(carries, carries === "hand_box" ? 0.98 : 0, 0);
      load.position.x = carries === "hand_box" ? 0.42 : 1.02;
    }
  }

  frame(dt: number, forklift: Point | null) {
    const pose = this.#path.pose(this.#done);
    const [gx, gy] = forklift ? [pose.x - forklift[0], pose.y - forklift[1]] : [9, 9];
    const near = Math.hypot(gx, gy);
    // Nobody walks into the forklift: they wait, and take a step to the side.
    const wait = near < CLEAR;
    const push = wait ? CLEAR - near : 0;
    this.#aside[0] = MathUtils.damp(this.#aside[0], (gx / (near || 1)) * push, 4, dt);
    this.#aside[1] = MathUtils.damp(this.#aside[1], (gy / (near || 1)) * push, 4, dt);
    const move = wait ? 0 : this.#pace * dt;
    this.#done = (this.#done + move) % this.#path.length;
    this.#step += move * 4.1;
    this.#angle = turnTo(this.#angle, pose.angle, Math.min(1, dt * 7));
    this.group.position.set(pose.x + this.#aside[0], Math.abs(Math.sin(this.#step)) * 0.025, -(pose.y + this.#aside[1]));
    this.group.rotation.y = this.#angle;
    const swing = wait ? 0 : Math.sin(this.#step) * 0.5;
    this.#legs[0]!.rotation.z = swing;
    this.#legs[1]!.rotation.z = -swing;
    this.#arms[0]!.rotation.z = this.#reach || -swing * 0.8;
    this.#arms[1]!.rotation.z = this.#reach || swing * 0.8;
  }
}
