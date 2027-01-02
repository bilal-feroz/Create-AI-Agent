import type { Event, Lot, Offer, Shipment, Snapshot } from "./api";
import { aed, clock, count } from "./format";
import { LIVE, PENDING } from "./twin";

/** What became of one lot, and what it took. Everything comes from the stored records. */
export type Fate = {
  lot: Lot;
  outcome: "received" | "moving" | "booked" | "asked" | "open" | "left" | "excluded";
  text: string;
  offer?: Offer;
  shipment?: Shipment;
  /** Why it would have stayed on the floor if nobody had planned or asked again. */
  second?: string;
};

export function fatesOf(snap: Snapshot, events: Event[]): Fate[] {
  const at = (iso: string) => clock(iso, snap.operation.timezone);
  const over = isOver(snap);
  const fates = snap.lots.map((lot): Fate => {
    if (lot.state === "EXCLUDED") {
      const why = events.find((e) => e.type === "LOT_EXCLUDED" && e.lot_id === lot.id)?.summary.split(": ").slice(1).join(": ");
      return { lot, outcome: "excluded", text: why ? `Not allowed. ${why}` : "Not allowed" };
    }
    if (unconfirmed(lot)) return { lot, outcome: "excluded", text: `Not offered. ${lot.blocked_by[0]?.message ?? "Facts are missing"}` };
    const offer = snap.offers.findLast((o) => o.lot_id === lot.id && LIVE.includes(o.state));
    const shipment = snap.shipments.find((s) => s.offer_id === offer?.id);
    if (!offer) {
      const why = lot.disposition ?? closest(snap, lot);
      return over ? { lot, outcome: "left", text: why ?? "No taker" } : { lot, outcome: "open", text: why ?? "No offer is out" };
    }
    const second = secondChance(snap, lot, offer, at);
    if (shipment?.received_at) return { lot, outcome: "received", text: `${offer.destination}, for ${offer.procurement_reference ?? offer.need}`, offer, shipment, second };
    if (shipment?.picked_up_at) return { lot, outcome: "moving", text: `${offer.destination}, not confirmed there yet`, offer, shipment, second };
    if (PENDING.includes(offer.state)) return { lot, outcome: "asked", text: `${offer.destination}, not everyone has said yes yet`, offer, shipment, second };
    return { lot, outcome: "booked", text: `${offer.destination}, not picked up yet`, offer, shipment, second };
  });
  const order: Fate["outcome"][] = ["received", "moving", "booked", "asked", "open", "left", "excluded"];
  return fates.sort((a, b) => order.indexOf(a.outcome) - order.indexOf(b.outcome));
}

export const isOver = (snap: Snapshot) => snap.operation.state === "CLEARANCE_CLOSED" || snap.operation.state === "RECONCILED";

/** The supplier never confirmed every fact, so the agent was not allowed to offer it to anybody. */
const unconfirmed = (lot: Lot) => lot.state === "DRAFT" || lot.state === "REVIEW_REQUIRED";

const closest = (snap: Snapshot, lot: Lot) => snap.cases.findLast((c) => c.lot === lot.code && c.type === "NO_FEASIBLE_ALTERNATIVE")?.summary;

function secondChance(snap: Snapshot, lot: Lot, offer: Offer, at: (iso: string) => string): string | undefined {
  const ask = snap.asks.find((a) => a.lot_id === lot.id && a.state === "AGREED");
  if (ask) return `Nothing fitted until ${ask.to} agreed to a small change at ${at(ask.decided_at!)}`;
  const before = snap.offers.find((o) => o.code === offer.supersedes);
  if (before?.closed_at) return `${before.code} fell through at ${at(before.closed_at)}, then the agent found this one`;
  return undefined;
}

const times = (n: number) => (n === 1 ? "once" : `${n} times`);

/** Who decided what, counted from the history. */
export function decisionsOf(snap: Snapshot, events: Event[]): [who: string, what: string][] {
  const n = (...types: string[]) => events.filter((e) => types.includes(e.type)).length;
  const signed = snap.offers.flatMap((o) => o.approvals);
  const yes = signed.filter((a) => a.decision === "accept" && a.role !== "reviewer").length;
  const costs = signed.filter((a) => a.decision && a.role === "reviewer").length;
  const own = snap.offers.filter((o) => o.committed_at && !o.needs_review).length;
  const waiting = snap.lots.filter(unconfirmed).length;
  const rows: [string, string[]][] = [
    [
      "The agent alone",
      [
        count(n("PLAN_COMPUTED"), "plan"),
        count(snap.offers.length, "offer"),
        ...(snap.asks.length ? [`${count(snap.asks.length, "question")} to one person`] : []),
        `${count(own, "booking")} after every side had said yes${snap.policy ? `, each up to ${aed(snap.policy.auto_authority_fils)}` : ""}`,
      ],
    ],
    [
      "People",
      [
        `Said yes ${times(yes)}, refused or cancelled ${times(n("OFFER_DECLINED", "OFFER_CANCELLED", "ASK_REFUSED"))}`,
        ...(costs ? [`decided ${times(costs)} on a higher cost`] : []),
        `signed ${count(n("PICKUP_ATTESTED", "DELIVERY_ATTESTED", "RECEIPT_ATTESTED"), "handover")}`,
      ],
    ],
    [
      "Fixed rules",
      [
        `${count(snap.lots.filter((l) => l.state === "EXCLUDED").length, "lot")} not allowed`,
        ...(waiting ? [`${count(waiting, "lot")} not offered because facts were missing`] : []),
        `${count(n("CODE_REJECTED"), "wrong code")} turned away`,
        `${count(n("OFFER_EXPIRED"), "offer")} closed because nobody answered`,
      ],
    ],
    [
      snap.system.llm_mode === "live" ? "The language model" : "The message reader",
      [n("REPLY_RECEIVED") ? `${count(n("REPLY_RECEIVED"), "message")} read. It suggests, the writer confirms` : "No message to read"],
    ],
  ];
  return rows.map(([who, what]) => [who, what.join(", ")]);
}

export type Sums = { paid: number; material: number; transport: number; limit: number };

/** Only what was received. A booked trip that never arrived is worth nothing. */
export function sumsOf(snap: Snapshot, fates: Fate[]): Sums {
  const done = fates.filter((f) => f.outcome === "received").map((f) => f.offer!);
  const sum = (of: (o: Offer) => number | null | undefined) => done.reduce((n, o) => n + (of(o) ?? 0), 0);
  return {
    paid: sum((o) => o.landed_cost_fils),
    material: sum((o) => o.lot_price_fils),
    transport: sum((o) => o.carrier_quote_fils),
    limit: sum((o) => snap.demands.find((d) => d.code === o.need)?.max_landed_cost_fils),
  };
}
