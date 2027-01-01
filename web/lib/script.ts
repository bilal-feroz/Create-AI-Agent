import { call, signIn, type Ask, type Offer, type Persona, type Scenario, type Shipment, type Snapshot } from "./api";
import { minutesBetween } from "./format";

/**
 * Scripted actions for the demo. Each one signs in as the named person and uses the same endpoints as
 * that person's own page. The server applies the same checks, so a step can fail and says so.
 */
export type Step = {
  id: string;
  who: Persona;
  what: string;
  run: () => Promise<void>;
  /** Set when only a person may approve this cost. */
  approves?: Offer;
  /** The same answer the other way round. */
  refuse?: () => Promise<void>;
  /** Set when it answers a question of the agent. */
  ask?: Ask;
};

const tokens = new Map<string, string>();

export async function tokenFor(operationId: string, handle: string): Promise<string> {
  const key = `${operationId}/${handle}`;
  const known = tokens.get(key);
  if (known) return known;
  const { token } = await signIn(operationId, handle);
  tokens.set(key, token);
  return token;
}

export async function snapshotOf(operationId: string, handle: string): Promise<Snapshot> {
  return call(await tokenFor(operationId, handle), `/operations/${operationId}/snapshot`);
}

/** Who stands behind each side of an offer. */
export function partyOf(snap: Snapshot, people: Persona[], offer: Offer, role: string): Persona | undefined {
  if (role === "reviewer") return people.find((p) => p.role === "reviewer");
  const organization = organizationOf(snap, offer, role);
  return people.find((p) => p.role === role && p.organization === organization);
}

export function organizationOf(snap: Snapshot, offer: Offer, role: string): string | undefined {
  if (role === "supplier") return snap.lots.find((l) => l.id === offer.lot_id)?.supplier;
  if (role === "recipient") return snap.demands.find((d) => d.code === offer.need)?.recipient;
  if (role === "carrier") return snap.slots.find((s) => s.code === offer.slot)?.carrier;
  return "Cost approval";
}

/** Says yes or no to a small change that the agent asks someone for. */
export function answerStep(snap: Snapshot, people: Persona[], ask: Ask, yes = true): Step | undefined {
  const who = people.find((p) => p.role === ask.role && p.organization === ask.to);
  if (!who || ask.state !== "OPEN") return undefined;
  const op = snap.operation.id;
  return {
    id: `${ask.id}-${yes ? "yes" : "no"}`,
    who,
    what: `Say ${yes ? "yes" : "no"} to question ${ask.code} about lot ${ask.lot}`,
    ask,
    run: async () => {
      await call(await tokenFor(op, who.handle), `/asks/${ask.id}/answer`, { yes });
    },
  };
}

/** Every action some person still has to take, worked out from the current state. */
export function openSteps(snap: Snapshot, people: Persona[]): Step[] {
  const op = snap.operation.id;
  const steps: Step[] = snap.asks.flatMap((a) => answerStep(snap, people, a) ?? []);
  for (const offer of snap.offers) {
    if (offer.state !== "PENDING_ACCEPTANCES") continue;
    for (const { role, decision } of offer.approvals) {
      const who = decision === null && partyOf(snap, people, offer, role);
      if (!who) continue;
      const path = `/offers/${offer.id}/${role === "reviewer" ? "review" : "decision"}`;
      steps.push({
        id: `${offer.id}-${role}`,
        who,
        what: `Accept ${offer.code}, lot ${offer.lot} to ${offer.need}`,
        run: async () => {
          await call(await tokenFor(op, who.handle), path, { decision: "accept", terms_hash: offer.terms_hash });
        },
        ...(role === "reviewer" && {
          approves: offer,
          refuse: async () => {
            await call(await tokenFor(op, who.handle), path, { decision: "decline", terms_hash: offer.terms_hash, reason: "Too expensive" });
          },
        }),
      });
    }
  }
  for (const shipment of snap.shipments) {
    const offer = snap.offers.find((o) => o.id === shipment.offer_id);
    if (!offer) continue;
    const now = Date.parse(snap.operation.now);
    const sides: [string, string][] =
      shipment.state === "READY_FOR_PICKUP" && now >= Date.parse(shipment.pickup_end)
        ? [["pickup", "supplier"], ["pickup", "carrier"]]
        : ["IN_CUSTODY", "DELIVERED_PENDING_RECEIPT"].includes(shipment.state) && now >= Date.parse(shipment.delivery_end)
          ? [["delivery", "carrier"], ["delivery", "recipient"]]
          : [];
    for (const [step, role] of sides) {
      const who = partyOf(snap, people, offer, role);
      if (!who || shipment.evidence.some((e) => e.step === step && e.role === role)) continue;
      steps.push({
        id: `${shipment.id}-${step}-${role}`,
        who,
        what: `Confirm the ${step} of lot ${shipment.lot}`,
        run: () => attest(snap, people, offer, shipment, step, who),
      });
    }
  }
  return steps;
}

/** The driver gets the code from the person who holds it, as they would at the gate. */
async function attest(snap: Snapshot, people: Persona[], offer: Offer, shipment: Shipment, step: string, who: Persona) {
  const op = snap.operation.id;
  const holder = partyOf(snap, people, offer, step === "pickup" ? "supplier" : "recipient");
  if (!holder) throw new Error("Nobody holds the code for this handover");
  const seen = (await snapshotOf(op, holder.handle)).shipments.find((s) => s.id === shipment.id);
  const code = step === "pickup" ? seen?.pickup_code : seen?.delivery_code;
  if (!code) throw new Error("The code is no longer valid");
  await call(await tokenFor(op, who.handle), `/shipments/${shipment.id}/${step}-attestation`, {
    code,
    lot_code: shipment.lot,
    quantity: shipment.quantity,
    ...(step === "delivery" &&
      who.role === "recipient" && {
        condition: "GOOD",
        procurement_reference: seen?.procurement_reference,
        intended_use: "Planned stand at our next event",
      }),
  });
}

/** Writes a message as that person and confirms what the agent understood. A plain cancellation also works without it. */
async function sayAndConfirm(operationId: string, handle: string, offer: Offer, text: string, cancels: boolean) {
  const token = await tokenFor(operationId, handle);
  const before = await snapshotOf(operationId, handle);
  const note = before.messages.find((m) => m.offer === offer.code && m.to === before.viewer.organization);
  if (note) {
    await call(token, `/messages/${note.id}/reply`, { text });
    const { messages } = await snapshotOf(operationId, handle);
    const understood = messages.find((m) => m.offer === offer.code && m.proposal?.can_confirm)?.proposal;
    if (understood && (!cancels || understood.kind === "CANCEL")) {
      await call(token, `/proposals/${understood.id}/confirm`, {});
      return;
    }
  }
  if (!cancels) throw new Error("The agent did not understand the message");
  await call(token, `/offers/${offer.id}/cancel`, { reason: text });
}

const DROP_OUT = {
  recipient: "Our plans changed. Please cancel the delivery, we don't need it any more.",
  carrier: "The van broke down. Please cancel the trip, we can't come.",
};

/** One side of a booked trip drops out, for showing how the agent recovers. */
export function dropOut(snap: Snapshot, people: Persona[], offer: Offer, role: keyof typeof DROP_OUT): Step | undefined {
  const who = partyOf(snap, people, offer, role);
  if (!who || !canStillCancel(snap, offer)) return undefined;
  return {
    id: `${offer.id}-${role}-cancel`,
    who,
    what: role === "carrier" ? `The vehicle for ${offer.code}, lot ${offer.lot}, breaks down` : `Cancel ${offer.code}, lot ${offer.lot}`,
    run: () => sayAndConfirm(snap.operation.id, who.handle, offer, DROP_OUT[role], true),
  };
}

/** Bookings a recipient could still cancel. */
export function cancelSteps(snap: Snapshot, people: Persona[]): Step[] {
  return snap.offers.flatMap((offer) => dropOut(snap, people, offer, "recipient") ?? []);
}

function canStillCancel(snap: Snapshot, offer: Offer): boolean {
  const shipment = snap.shipments.find((s) => s.offer_id === offer.id);
  return offer.state === "COMMITTED" && shipment?.state === "READY_FOR_PICKUP" && !shipment.evidence.length;
}

/** What goes wrong in this evening. Offered once, and only while the agent still has time to find another way. */
export function troubleStep(snap: Snapshot, people: Persona[], scenario: Scenario | undefined): Step | undefined {
  if (!scenario || !snap.policy) return undefined;
  const { handle, lot, kind, message, summary } = scenario.trouble;
  const who = people.find((p) => p.handle === handle);
  const offer = snap.offers.find((o) => o.lot === lot && o.state === "COMMITTED");
  if (!who || !offer || !canStillCancel(snap, offer)) return undefined;
  if (snap.offers.some((o) => o.lot === lot && o.closed_at)) return undefined;
  const needed = snap.policy.min_notice_minutes + snap.policy.min_decision_minutes;
  if (minutesBetween(snap.operation.now, offer.pickup_start) < needed) return undefined;
  return {
    id: `${offer.id}-trouble`,
    who,
    what: summary,
    run: () => sayAndConfirm(snap.operation.id, handle, offer, message, kind === "CANCEL"),
  };
}
