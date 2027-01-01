import type { Event, Snapshot } from "./api";

/** One line of the agent log. Several answers to the same offer share a line. */
export type Entry = {
  id: string;
  at: string;
  kind: "agent" | "good" | "bad" | "person" | "time";
  title: string;
  note?: string;
  lotId: string | null;
  events: Event[];
};

/** Recorded, but said better by the entry next to them. All of it is still in the history. */
const QUIET = ["PICKUP_PREPARED", "CASE_RESOLVED", "CLOCK_ADVANCED", "REPLY_RECEIVED"];

/** The decisions since the agent started, newest first. */
export function logOf(events: Event[], snap: Snapshot): Entry[] {
  const start = events.findIndex((e) => e.type === "OPERATION_ACTIVATED");
  if (start < 0) return [];
  const entries: Entry[] = [];
  for (const e of events.slice(start)) {
    if (QUIET.includes(e.type) || e.data.case_type === "MESSAGE_NEEDS_ACTION") continue;
    const before = e.type === "OFFER_ACCEPTED" ? answersTo(entries, e) : undefined;
    if (before) {
      before.events.push(e);
      before.title = accepted(before.events, snap);
      continue;
    }
    entries.push({ id: e.id, at: e.occurred_at, lotId: e.lot_id, events: [e], ...lineOf(e, snap) });
  }
  return entries.reverse();
}

function answersTo(entries: Entry[], e: Event): Entry | undefined {
  return entries.findLast((x) => x.events[0]!.type === "OFFER_ACCEPTED" && x.events[0]!.entity_id === e.entity_id);
}

function accepted(events: Event[], snap: Snapshot): string {
  const offer = snap.offers.find((o) => o.id === events[0]!.entity_id);
  if (!offer) return events.at(-1)!.summary;
  const all = events.length >= offer.approvals.length;
  return all ? `Everyone accepted ${offer.code}` : `${events.length} of ${offer.approvals.length} accepted ${offer.code}`;
}

function lineOf(e: Event, snap: Snapshot): Pick<Entry, "kind" | "title" | "note"> {
  const lot = snap.lots.find((l) => l.id === e.lot_id);
  const weight = lot?.mass_g ? `${lot.mass_g / 1000} kg` : undefined;
  switch (e.type) {
    case "OPERATION_ACTIVATED":
      return { kind: "person", title: "The agent started" };
    case "OFFER_ACCEPTED":
      return { kind: "person", title: accepted([e], snap) };
    case "OFFER_COMMITTED":
      return { kind: "good", title: e.summary };
    case "OFFER_CANCELLED": {
      const [title, quote] = e.summary.split(/: (.*)/s);
      return { kind: "bad", title: title!, note: [quote && `“${quote}”`, weight && `${weight} unmatched again`].filter(Boolean).join(" ") };
    }
    case "OFFER_DECLINED":
      return { kind: "bad", title: e.summary, note: e.data.note ? `“${String(e.data.note)}”` : undefined };
    case "CASE_OPENED":
      return { kind: "bad", title: e.summary };
    default:
      return {
        kind: /PICKED_UP|PICKUP_VERIFIED|RECEIPT_VERIFIED|DELIVERY_VERIFIED|VERIFIED/.test(e.type)
          ? "good"
          : /EXPIRED|DECLINED|UNPLACED/.test(e.type)
            ? "bad"
            : e.actor_kind === "agent"
              ? "agent"
              : e.actor_kind === "system_timer"
                ? "time"
                : "person",
        title: e.summary,
      };
  }
}
