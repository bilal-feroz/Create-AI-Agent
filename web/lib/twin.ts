import type { Lot, Offer, Shipment, Snapshot } from "./api";

/** What `art/build.py` writes next to the 3D files of a venue. Metres; x to the right, y away from the viewer. */
export type VenuePage = {
  background: string;
  dark: boolean;
  light: {
    sun: [number, number, number];
    sunColor: string;
    sunPower: number;
    sky: string;
    earth: string;
    skyPower: number;
    shadow: number;
  };
  water?: [number, number, number, number];
  lots: Record<string, Spot>;
  extra: Spot[];
  people: { path: [number, number][]; skin: number; carries: "hand_box" | "flight_case" | "trolley" | null; pace: number }[];
  view: { target: [number, number, number]; azimuth: number; height: number; distance: number; lens: number };
  cargoScale: number;
  docks: number[];
  floor: [number, number, number, number];
  ground: [number, number, number, number];
  groundZ: number;
  sets: { name: string; x: number; y: number; r: number; gone: number }[];
};

/** Place and turn, in degrees. */
export type Spot = [number, number, number];

export const VENUES = ["hall", "stage", "ballroom", "majlis"] as const;
export type VenueKey = (typeof VENUES)[number];

export function venueOf(scenario: string | null): VenueKey {
  return VENUES.find((v) => v === scenario) ?? "hall";
}

/**
 * free      on the floor, no recipient yet
 * offered   on the floor, an offer waits for answers
 * booked    on the floor, everyone accepted
 * loading   the loading time has come
 * road      both people confirmed the pickup
 * received  both people confirmed the delivery
 * unplaced  the venue closed without a next use
 * out       not offered at all: excluded, withdrawn or not confirmed
 */
export type Phase = "free" | "offered" | "booked" | "loading" | "road" | "received" | "unplaced" | "out";

const ON_FLOOR: Phase[] = ["free", "offered", "booked", "unplaced", "out"];
export const onFloor = (phase: Phase) => ON_FLOOR.includes(phase);

export type TwinLot = {
  id: string;
  code: string;
  title: string;
  grams: number | null;
  /** The name of its 3D model. Lots added during the demo are crates. */
  model: string;
  spot: Spot;
  phase: Phase;
  offer?: Offer;
  shipment?: Shipment;
};

export type TwinTruck = {
  vehicle: string;
  dock: number;
  /** A truck waits outside while its offer is open, and takes the dock when everyone has accepted. */
  place: "away" | "waiting" | "docked";
  offer?: Offer;
};

export type TwinState = { lots: TwinLot[]; trucks: TwinTruck[] };

export const LIVE = ["PENDING_ACCEPTANCES", "ACCEPTED_ALL", "COMMITTED", "COMPLETED"];
export const PENDING = ["PENDING_ACCEPTANCES", "ACCEPTED_ALL"];
export const ENDED = ["CANCELLED_PRE_PICKUP", "EXPIRED", "DECLINED", "SUPERSEDED"];
const DOCKS = 4;
const LATER = "9999";

/** Everything the scene shows, worked out from the records alone. */
export function twinOf(snap: Snapshot, venue: VenueKey, page: Pick<VenuePage, "lots" | "extra">): TwinState {
  const now = Date.parse(snap.operation.now);
  let extras = 0;
  const lots = snap.lots.map((lot): TwinLot => {
    const offer = snap.offers.find((o) => o.id === lot.offer_id && LIVE.includes(o.state));
    const shipment = offer && snap.shipments.find((s) => s.offer_id === offer.id);
    const known = page.lots[lot.code];
    return {
      id: lot.id,
      code: lot.code,
      title: lot.title,
      grams: lot.mass_g,
      model: known ? `${venue}_${lot.code}` : "crate",
      spot: known ?? page.extra[extras++ % page.extra.length]!,
      phase: phaseOf(lot, offer, shipment, now),
      offer,
      shipment,
    };
  });
  return { lots, trucks: trucksOf(snap) };
}

function phaseOf(lot: Lot, offer: Offer | undefined, shipment: Shipment | undefined, now: number): Phase {
  if (shipment?.received_at) return "received";
  if (shipment?.picked_up_at) return "road";
  if (offer && PENDING.includes(offer.state)) return "offered";
  if (offer) {
    const start = Date.parse(offer.pickup_start);
    // The forklift comes near the end of the loading time, just before both people are asked to confirm.
    return now >= start + (Date.parse(offer.pickup_end) - start) * 0.9 ? "loading" : "booked";
  }
  if (lot.state === "UNPLACED_AT_CLOSE") return "unplaced";
  return lot.state === "ELIGIBLE_AVAILABLE" ? "free" : "out";
}

function trucksOf({ offers, shipments }: Snapshot): TwinTruck[] {
  const gone = (o: Offer) => shipments.some((s) => s.offer_id === o.id && s.picked_up_at);
  const trucks: (TwinTruck & { until: string; codes: string[] })[] = [];
  for (const vehicle of new Set(offers.map((o) => o.vehicle))) {
    const mine = offers.filter((o) => o.vehicle === vehicle);
    const { created_at: since, supersedes } = mine[0]!;
    // A dock is free again once the truck there has lost all its trips. Both can happen in the same minute, so
    // the truck of a replacement may always take the place of the one it replaces.
    const taken = trucks.filter((t) => t.until >= since && !(supersedes && t.codes.includes(supersedes) && t.until !== LATER)).map((t) => t.dock);
    const dock = Array.from({ length: DOCKS }, (_, i) => i).find((i) => !taken.includes(i)) ?? trucks.length % DOCKS;
    const live = mine.filter((o) => LIVE.includes(o.state));
    const next = live.filter((o) => !gone(o)).sort((a, b) => a.pickup_start.localeCompare(b.pickup_start))[0];
    trucks.push({
      vehicle,
      dock,
      place: !next ? "away" : PENDING.includes(next.state) ? "waiting" : "docked",
      offer: next,
      until: live.length ? LATER : mine.map((o) => o.closed_at ?? LATER).sort().at(-1)!,
      codes: mine.map((o) => o.code),
    });
  }
  return trucks.map(({ vehicle, dock, place, offer }) => ({ vehicle, dock, place, offer }));
}
