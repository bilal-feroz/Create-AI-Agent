import gsap from "gsap";
import { Color, Group, MathUtils, Object3D, type Material } from "three";
import { onFloor, type TwinLot, type TwinState, type TwinTruck, type VenueKey, type VenuePage } from "@/lib/twin";
import { Crew } from "./crew";
import { newPaint, type Kit, type Paint } from "./kit";
import { Path, type Point, type Pose } from "./path";
import { Ribbon } from "./ribbon";

const YELLOW = "#ffd000";
const RED = "#e0301e";

/** The edge of the platform, where the trucks dock. */
const EDGE = 8.65;
/** A truck with an open offer stands this far from its dock. */
const WAITING = 10.7;
const ROAD = 19.6;
const ROAD_END = 18.5;
const TURN = 6;
/** The lane the forklift uses. Lots stand below it. */
const AISLE = -1.6;
const IDLE: Pose = { x: 4.4, y: AISLE, angle: 0 };
const WHEEL = 0.46;
const WHEELS: Point[] = [[1.35, 0.94], [1.35, -0.94], [6.05, 0.94], [6.05, -0.94]];
const BED = 1.1;
const INSIDE = { width: 2.05, height: 2.1, centre: 2.3 };

export type LotActor = {
  lot: TwinLot;
  /** Moves with the lot. Labels hang on `top`. */
  group: Object3D;
  top: Object3D;
  height: number;
  loading: boolean;
  loaded: boolean;
  left: boolean;
};

/**
 * Moves everything in the scene. It gets the state worked out from the records and plays what changed:
 * trucks come, wait, dock and leave, the forklift loads, routes appear and turn red. The first state is
 * shown at once, without playing anything.
 */
export class Director {
  readonly root = new Group();
  readonly lots = new Map<string, LotActor>();
  readonly trucks = new Map<string, Truck>();
  /** Called when labels have something new to hang on, and when the last movement has ended. */
  onChange: () => void = () => undefined;
  onBusy: (busy: boolean) => void = () => undefined;

  #kit: Kit;
  #venue: VenueKey;
  #page: VenuePage;
  #forklift: Forklift;
  #crew: Crew;
  #routes = new Map<string, Route>();
  #ring: Ribbon | null = null;
  #ringLot: string | null = null;
  #focus: string | null = null;
  #road = new Lock();
  #jobs = 0;
  #tweens = new Set<gsap.core.Tween>();
  #ready = false;
  #stopped = false;

  constructor(kit: Kit, venue: VenueKey, page: VenuePage) {
    this.#kit = kit;
    this.#venue = venue;
    this.#page = page;
    this.#forklift = new Forklift(kit, this);
    this.#crew = new Crew(kit, page.people);
    this.root.add(this.#forklift.group, this.#crew.group);
  }

  get busy() {
    return this.#jobs > 0;
  }

  /** A waiting line makes everyone a little faster, so the picture never falls far behind the records. */
  get rate() {
    return Math.min(3, 1 + Math.max(0, this.#jobs - 4) * 0.25);
  }

  update(state: TwinState) {
    const back = state.lots.some((l) => this.lots.get(l.id)?.loading && onFloor(l.phase));
    const other = [...this.lots.keys()].some((id) => !state.lots.some((l) => l.id === id));
    if (!this.#ready || back || other) this.#jump(state);
    else this.#play(state);
    this.onChange();
  }

  /** Puts everything in its place without any movement. */
  #jump(state: TwinState) {
    for (const t of this.#tweens) t.kill();
    this.#tweens.clear();
    for (const a of this.lots.values()) a.group.removeFromParent();
    for (const t of this.trucks.values()) t.group.removeFromParent();
    for (const r of this.#routes.values()) r.ribbon.dispose();
    this.lots.clear();
    this.trucks.clear();
    this.#routes.clear();
    this.#road = new Lock();
    this.#forklift.reset();
    this.#jobs = 0;
    for (const t of state.trucks) this.#truck(t).jump(t);
    for (const l of state.lots) {
      const actor = this.#lot(l);
      if (onFloor(l.phase)) continue;
      Object.assign(actor, { loading: true, loaded: true, left: l.phase !== "loading" });
      const truck = this.trucks.get(l.offer?.vehicle ?? "");
      if (l.phase === "loading" && truck) this.#stow(actor, truck);
      else actor.group.visible = false;
    }
    for (const l of state.lots) this.#route(l, false);
    this.#ready = true;
    this.#drawFocus();
    this.onBusy(false);
  }

  #play(state: TwinState) {
    for (const t of state.trucks) this.#truck(t);
    for (const l of state.lots) {
      const actor = this.#lot(l);
      actor.lot = l;
      const plan = state.trucks.find((t) => t.vehicle === l.offer?.vehicle);
      const truck = plan && this.trucks.get(plan.vehicle);
      this.#route(l, true);
      if (onFloor(l.phase) || !truck || !plan) continue;
      if (!actor.loading) {
        actor.loading = true;
        truck.target = "docked";
        this.#job(truck, async () => {
          await truck.go("docked", plan.dock, this.#road);
          await this.#forklift.load(actor, truck, () => this.#stow(actor, truck));
          this.#endRoute(l.offer!.id, false);
        });
      }
      if (l.phase !== "loading" && !actor.left) {
        actor.left = true;
        truck.target = "away";
        this.#job(truck, async () => {
          await truck.go("away", plan.dock, this.#road);
          actor.group.visible = false;
          this.onChange();
        });
      }
    }
    for (const t of state.trucks) {
      const truck = this.trucks.get(t.vehicle)!;
      truck.offer = t.offer;
      if (truck.target === t.place) continue;
      truck.target = t.place;
      this.#job(truck, () => truck.go(t.place, t.dock, this.#road));
    }
    this.#drawFocus();
  }

  #job(truck: Truck, work: () => Promise<void>) {
    this.#jobs++;
    if (this.#jobs === 1) this.onBusy(true);
    const queue = truck.queue.then(work);
    truck.queue = queue;
    void queue.finally(() => {
      // After a jump the old work no longer counts.
      if (this.trucks.get(truck.vehicle) !== truck) return;
      this.#jobs = Math.max(0, this.#jobs - 1);
      if (!this.#jobs) this.onBusy(false);
    });
  }

  #truck(t: TwinTruck): Truck {
    let truck = this.trucks.get(t.vehicle);
    if (!truck) {
      truck = new Truck(t.vehicle, this.#kit, this, this.#page);
      truck.offer = t.offer;
      this.trucks.set(t.vehicle, truck);
      this.root.add(truck.group);
    }
    return truck;
  }

  #lot(l: TwinLot): LotActor {
    const known = this.lots.get(l.id);
    if (known) return known;
    const group = this.#kit.make(l.model);
    const scale = this.#page.cargoScale;
    const size = this.#kit.size(l.model);
    place(group, { x: l.spot[0], y: l.spot[1], angle: MathUtils.degToRad(l.spot[2]) }, 0);
    group.scale.setScalar(scale);
    group.userData.lotId = l.id;
    const top = new Object3D();
    top.position.y = size.y;
    group.add(top);
    const actor: LotActor = { lot: l, group, top, height: size.y * scale, loading: false, loaded: false, left: false };
    this.lots.set(l.id, actor);
    this.root.add(group);
    if (this.#ready) void this.tween(0.5, "back.out(1.6)", (p) => group.scale.setScalar(Math.max(0.01, p) * scale));
    return actor;
  }

  /** Cargo stands in the truck and leaves with it. */
  #stow(actor: LotActor, truck: Truck) {
    actor.loaded = true;
    truck.group.add(actor.group);
    actor.group.position.set(INSIDE.centre, BED + 0.02, 0);
    actor.group.rotation.set(0, Math.PI / 2, 0);
    actor.group.scale.setScalar(this.fit(actor.lot.model));
    this.onChange();
  }

  /** Tall and wide pieces shrink a little on the way into the truck, because lots are drawn larger than life. */
  fit(model: string): number {
    const size = this.#kit.size(model);
    return Math.min(this.#page.cargoScale, INSIDE.width / size.x, INSIDE.height / size.y);
  }

  depth(model: string): number {
    return this.#kit.size(model).z * this.#page.cargoScale;
  }

  get cargoScale() {
    return this.#page.cargoScale;
  }

  // Routes

  #route(l: TwinLot, play: boolean) {
    const offer = l.offer;
    for (const [id, r] of this.#routes) if (r.lotId === l.id && id !== offer?.id && !r.ending) this.#endRoute(id, true);
    if (!offer || !(onFloor(l.phase) || l.phase === "loading")) return;
    const dashed = l.phase === "offered";
    const known = this.#routes.get(offer.id);
    if (known) {
      if (known.dashed && !dashed) {
        known.dashed = false;
        void this.tween(0.6, "power2.out", (p) => known.ribbon.set("uDash", 1 - p));
      }
      return;
    }
    if (this.lots.get(l.id)?.loaded) return;
    const dock = this.trucks.get(offer.vehicle)?.dock ?? 0;
    const order = Object.keys(this.#page.lots).indexOf(l.code);
    const ribbon = new Ribbon(wayOf(l.spot, this.#page.docks[dock]!, AISLE + 0.3 - Math.max(0, order) * 0.22), { dashed });
    ribbon.mesh.position.y = 0.025;
    const route: Route = { ribbon, lotId: l.id, dashed, ending: false };
    this.#routes.set(offer.id, route);
    this.root.add(ribbon.mesh);
    if (!play) return;
    ribbon.set("uTo", 0);
    const before = [...this.#routes.values()].filter((r) => r !== route && r.lotId === l.id && r.ending);
    void Promise.all(before.map((r) => r.ended)).then(() =>
      this.tween(1.3, "power2.inOut", (p) => ribbon.set("uTo", p * ribbon.path.length)),
    );
  }

  /** A cancelled route turns red, stays for a moment and runs back. A finished one only runs out. */
  #endRoute(offerId: string, failed: boolean) {
    const route = this.#routes.get(offerId);
    if (!route || route.ending) return;
    route.ending = true;
    const { ribbon } = route;
    const length = ribbon.path.length;
    route.ended = (async () => {
      if (failed) {
        const [from, to] = [ribbon.color.clone(), new Color(RED)];
        ribbon.set("uWidth", 0.1);
        await this.tween(0.25, "none", (p) => ribbon.color.lerpColors(from, to, p));
        await this.tween(1.5, "none", (p) => ribbon.set("uAlpha", 0.65 + 0.35 * Math.cos(p * Math.PI * 6)));
        ribbon.set("uAlpha", 1);
        const head = Math.min(length, ribbon.get("uTo"));
        await this.tween(0.9, "power2.in", (p) => ribbon.set("uTo", head * (1 - p)));
      } else {
        await this.tween(0.7, "power1.in", (p) => ribbon.set("uFrom", p * length));
      }
      if (this.#routes.get(offerId) === route) this.#routes.delete(offerId);
      ribbon.dispose();
    })();
  }

  setFocus(lotId: string | null) {
    this.#focus = lotId;
    this.#drawFocus();
  }

  /** A frame of tape around the lot everyone is looking at. */
  #drawFocus() {
    const actor = this.#focus ? this.lots.get(this.#focus) : undefined;
    const show = actor && onFloor(actor.lot.phase) ? actor.lot.id : null;
    if (show === this.#ringLot) return;
    this.#ring?.dispose();
    this.#ring = null;
    this.#ringLot = show;
    if (!show || !actor) return;
    const size = this.#kit.size(actor.lot.model);
    const [w, d] = [(size.x * this.#page.cargoScale) / 2 + 0.22, (size.z * this.#page.cargoScale) / 2 + 0.22];
    const turn = MathUtils.degToRad(actor.lot.spot[2]);
    const [cx, cy] = actor.lot.spot;
    const at = (x: number, y: number): Point => [
      cx + x * Math.cos(turn) - y * Math.sin(turn),
      cy + x * Math.sin(turn) + y * Math.cos(turn),
    ];
    const path = new Path([at(0, -d), at(w, -d), at(w, d), at(-w, d), at(-w, -d), at(0, -d)], 0.25);
    this.#ring = new Ribbon(path, { arrows: false, width: 0.05 });
    this.#ring.mesh.position.y = 0.02;
    this.root.add(this.#ring.mesh);
  }

  /** Runs every frame. */
  frame(dt: number) {
    const step = Math.min(dt, 0.1);
    this.#crew.frame(step, [this.#forklift.x, this.#forklift.y]);
    for (const r of this.#routes.values()) {
      r.ribbon.set("uTime", r.ribbon.get("uTime") + step * (r.ending ? 0 : 1));
      const strong = !this.#focus || r.lotId === this.#focus || r.ending;
      if (!r.ending) r.ribbon.set("uAlpha", MathUtils.damp(r.ribbon.get("uAlpha"), strong ? 1 : 0.5, 6, step));
    }
    if (this.#ring) {
      this.#ring.set("uTime", this.#ring.get("uTime") + step);
      const waiting = this.lots.get(this.#ringLot!)?.lot.phase === "offered";
      this.#ring.set("uAlpha", waiting ? 0.7 + 0.3 * Math.sin(this.#ring.get("uTime") * 3) : 1);
    }
  }

  tween(seconds: number, ease: string, step: (p: number) => void): Promise<void> {
    if (this.#stopped) return new Promise(() => undefined);
    return new Promise((resolve) => {
      const at = { p: 0 };
      const tween = gsap.to(at, {
        p: 1,
        duration: seconds / this.rate,
        ease,
        onUpdate: () => step(at.p),
        onComplete: () => {
          this.#tweens.delete(tween);
          step(1);
          resolve();
        },
      });
      this.#tweens.add(tween);
    });
  }

  stop() {
    this.#stopped = true;
    for (const t of this.#tweens) t.kill();
    this.#tweens.clear();
    for (const r of this.#routes.values()) r.ribbon.dispose();
    this.#ring?.dispose();
    for (const t of this.trucks.values()) t.dispose();
    this.root.removeFromParent();
  }
}

type Route = { ribbon: Ribbon; lotId: string; dashed: boolean; ending: boolean; ended?: Promise<void> };

/** From a lot along the lane to the dock. */
function wayOf([x, y]: TwinLot["spot"], dock: number, lane: number): Path {
  return new Path([[x, y], [x, lane], [5.3, lane], [6.9, dock], [EDGE - 0.15, dock]], 0.9);
}

/** Lets one in at a time, in the order they asked. */
class Lock {
  #last: Promise<void> = Promise.resolve();
  async take(): Promise<() => void> {
    let free: () => void = () => undefined;
    const before = this.#last;
    this.#last = new Promise((r) => (free = r));
    await before;
    return free;
  }
}

function place(o: Object3D, { x, y, angle }: Pose, z: number) {
  o.position.set(x, z, -y);
  o.rotation.y = angle;
}

export class Truck {
  readonly group = new Group();
  /** Labels hang here. */
  readonly top = new Object3D();
  target: TwinTruck["place"] = "away";
  now: TwinTruck["place"] = "away";
  dock = 0;
  offer: TwinTruck["offer"];
  /** Inside the picture, so its label can show. */
  seen = false;
  queue: Promise<void> = Promise.resolve();
  #wheels: Object3D[] = [];
  #shutter: Object3D;
  #paint: Paint;
  #pose: Pose = { x: ROAD, y: ROAD_END, angle: -Math.PI / 2 };

  constructor(
    readonly vehicle: string,
    kit: Kit,
    private director: Director,
    private page: VenuePage,
  ) {
    this.#paint = Object.fromEntries(Object.entries(newPaint(null, page.dark)).map(([name]) => [name, kit.paint[name]!.clone()]));
    for (const m of Object.values(this.#paint)) m.alphaHash = false;
    this.group.add(kit.make("truck", this.#paint), this.top);
    this.top.position.set(4.6, 3.5, 0);
    for (const [x, y] of WHEELS) {
      const wheel = kit.make("wheel", this.#paint);
      wheel.position.set(x, WHEEL, -y);
      this.#wheels.push(wheel);
      this.group.add(wheel);
    }
    this.#shutter = kit.make("shutter", this.#paint);
    this.#shutter.position.set(0.06, BED + 2.25, 0);
    this.group.add(this.#shutter);
    this.#set(this.#pose);
    this.#show(0);
  }

  jump(t: TwinTruck) {
    this.dock = t.dock;
    this.target = this.now = t.place;
    this.seen = t.place !== "away";
    const y = this.page.docks[t.dock]!;
    if (t.place === "away") this.#set({ x: ROAD, y: ROAD_END, angle: -Math.PI / 2 });
    else this.#set({ x: t.place === "docked" ? EDGE : WAITING, y, angle: 0 });
    this.#show(t.place === "away" ? 0 : 1);
    this.#door(t.place === "docked" ? 1 : 0);
  }

  async go(to: TwinTruck["place"], dock: number, road: Lock) {
    if (this.now !== "away" && (to === "away" || dock !== this.dock)) await this.#leave(road);
    if (to === "away") return;
    this.dock = dock;
    if (this.now === "away") await this.#arrive(road);
    if (to === "docked" && this.now === "waiting") {
      await this.#drive([[WAITING, this.#y], [EDGE, this.#y]], 1.1, "power2.inOut", true);
      await this.director.tween(0.5, "power2.out", (p) => this.#door(p));
      this.now = "docked";
    } else if (to === "waiting" && this.now === "docked") {
      await this.director.tween(0.4, "power2.in", (p) => this.#door(1 - p));
      await this.#drive([[EDGE, this.#y], [WAITING, this.#y]], 1, "power2.inOut");
      this.now = "waiting";
    }
  }

  get #y() {
    return this.page.docks[this.dock]!;
  }

  /** Along the road, past the dock, then back up to it. */
  async #arrive(road: Lock) {
    const free = await road.take();
    const stop = this.#y - TURN - 0.4;
    void this.director.tween(0.7, "none", (p) => this.#show(p));
    await this.#drive([[ROAD, ROAD_END], [ROAD, stop]], 1.7, "power2.out");
    this.#see(true);
    const back = this.#drive([[ROAD, stop], [ROAD, this.#y], [WAITING, this.#y]], 2, "power2.inOut", true);
    void this.director.tween(1.35, "none", () => undefined).then(free);
    await back;
    this.now = "waiting";
  }

  async #leave(road: Lock) {
    if (this.now === "docked") await this.director.tween(0.4, "power2.in", (p) => this.#door(1 - p));
    const free = await road.take();
    const start = this.#pose.x;
    void this.director.tween(1.7, "none", () => undefined).then(() => this.director.tween(0.7, "none", (p) => this.#show(1 - p)));
    void this.director.tween(1.6, "none", () => undefined).then(free);
    void this.director.tween(1.5, "none", () => undefined).then(() => this.#see(false));
    await this.#drive([[start, this.#y], [ROAD, this.#y], [ROAD, -ROAD_END]], 2.4, "power2.in");
    this.#show(0);
    this.now = "away";
  }

  async #drive(corners: Point[], seconds: number, ease: string, backwards = false) {
    const path = new Path(corners, TURN);
    await this.director.tween(seconds, ease, (p) => {
      const pose = path.pose(p * path.length);
      this.#set({ ...pose, angle: pose.angle + (backwards ? Math.PI : 0) }, backwards ? -1 : 1);
    });
  }

  #set(pose: Pose, way = 1) {
    const moved = Math.hypot(pose.x - this.#pose.x, pose.y - this.#pose.y) * way;
    for (const w of this.#wheels) w.rotation.z -= moved / WHEEL;
    this.#pose = pose;
    place(this.group, pose, this.page.groundZ);
  }

  #see(seen: boolean) {
    this.seen = seen;
    this.director.onChange();
  }

  #door(open: number) {
    this.#shutter.scale.y = Math.max(0.04, 1 - open);
  }

  #show(amount: number) {
    this.group.visible = amount > 0.01;
    for (const m of Object.values(this.#paint)) {
      m.opacity = amount;
      m.alphaHash = amount < 0.99;
      m.needsUpdate = true;
    }
  }

  dispose() {
    for (const m of Object.values(this.#paint) as Material[]) m.dispose();
  }
}

class Forklift {
  readonly group = new Group();
  #lift: Object3D;
  #pose: Pose = { ...IDLE };
  #lock = new Lock();

  constructor(
    kit: Kit,
    private director: Director,
  ) {
    this.#lift = new Group();
    this.#lift.add(kit.make("forks"));
    this.group.add(kit.make("forklift"), this.#lift);
    this.reset();
  }

  get x() {
    return this.#pose.x;
  }
  get y() {
    return this.#pose.y;
  }

  reset() {
    this.#lock = new Lock();
    this.#set(IDLE);
    this.#raise(0.12);
  }

  /** Fetches a lot, drives it into the truck and comes back. */
  async load(actor: LotActor, truck: Truck, stow: () => void) {
    const lock = this.#lock;
    const free = await lock.take();
    if (lock !== this.#lock) return;
    const { lot, group } = actor;
    const [lx, ly] = lot.spot;
    // From above or from below, whichever side the lane is on.
    const look = ly < AISLE ? -Math.PI / 2 : Math.PI / 2;
    const reach = 0.34 + this.director.depth(lot.model) / 2;
    const side = ly + (ly < AISLE ? reach : -reach);
    const dock = -truck.group.position.z;
    const root = this.director.root;

    await this.#move({ x: lx, y: AISLE }, 0.28, "power1.inOut");
    await this.#spin(look);
    await this.#move({ x: lx, y: side }, 0.5, "power2.inOut");
    const world = this.group;
    world.attach(group);
    const low = group.position.y;
    await this.director.tween(0.45, "power2.out", (p) => {
      this.#raise(0.12 + p * 0.26);
      group.position.y = low + p * 0.26;
    });
    actor.loaded = true;
    this.director.onChange();
    await this.#move({ x: lx, y: AISLE }, 0.5, "power2.inOut");
    await this.#spin(0);
    const inside = EDGE + INSIDE.centre - reach;
    const path = new Path([[lx, AISLE], [5.3, AISLE], [6.9, dock], [inside, dock]], 1);
    const small = this.director.fit(lot.model);
    const large = this.director.cargoScale;
    await this.director.tween(Math.max(1.6, path.length * 0.19), "power1.inOut", (p) => {
      const pose = path.pose(p * path.length);
      this.#set(pose);
      group.scale.setScalar(MathUtils.lerp(large, small, MathUtils.smoothstep(pose.x, 5.6, 7.4)));
    });
    await this.director.tween(0.3, "power2.in", (p) => {
      this.#raise(0.38 - p * 0.26);
      group.position.y = low + 0.26 * (1 - p);
    });
    root.attach(group);
    stow();
    const back = new Path([[inside, dock], [6.9, dock], [5.3, AISLE], [IDLE.x, AISLE]], 1);
    await this.director.tween(1.3, "power1.inOut", (p) => {
      const pose = back.pose(p * back.length);
      this.#set({ ...pose, angle: pose.angle + Math.PI });
    });
    this.#set(IDLE);
    free();
  }

  /** Straight ahead or straight back, without turning. */
  async #move({ x, y }: { x: number; y: number }, pace: number, ease: string) {
    const from = { ...this.#pose };
    const far = Math.hypot(x - from.x, y - from.y);
    if (far < 0.02) return;
    await this.director.tween(Math.max(0.35, far * pace), ease, (p) =>
      this.#set({ x: from.x + (x - from.x) * p, y: from.y + (y - from.y) * p, angle: from.angle }),
    );
  }

  async #spin(to: number) {
    const from = this.#pose.angle;
    const gap = Math.atan2(Math.sin(to - from), Math.cos(to - from));
    if (Math.abs(gap) < 0.01) return;
    await this.director.tween(0.5, "power2.inOut", (p) => this.#set({ ...this.#pose, angle: from + gap * p }));
  }

  #set(pose: Pose) {
    this.#pose = pose;
    place(this.group, pose, 0);
  }

  #raise(height: number) {
    this.#lift.position.y = height;
  }
}
