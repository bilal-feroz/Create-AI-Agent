import type { Ask, Offer, Snapshot } from "./api";
import { ENDED, LIVE } from "./twin";
import { rejected, type Looked } from "./use-plans";

/** What the agent did about a trip that fell through, built only from the stored plans, offers and questions. */
export type Decision = {
  gone: Offer;
  /** What the person wrote, or the reason on record. */
  said: string | null;
  by: string | null;
  compared: number;
  possible: number;
  next: Offer | undefined;
  /** The newest question about this lot. */
  ask: Ask | undefined;
  others: string[];
};

/** The newest one that is not settled yet. Nothing when every lot is booked, or has never lost a trip. */
export function decisionOf(snap: Snapshot, plans: Looked[]): Decision | null {
  const ended = snap.offers.filter((o) => ENDED.includes(o.state) && o.closed_at).sort((a, b) => a.closed_at!.localeCompare(b.closed_at!));
  for (const gone of ended.reverse()) {
    const next = snap.offers.findLast((o) => o.lot_id === gone.lot_id && LIVE.includes(o.state));
    if (next ? next.state === "COMMITTED" || next.supersedes !== gone.code : snap.lots.find((l) => l.id === gone.lot_id)?.state !== "ELIGIBLE_AVAILABLE") continue;
    const looked = plans.filter((p) => p.plan.planned_at >= gone.closed_at! && p.rows.some((r) => r.lot_id === gone.lot_id));
    const plan = (next && looked.findLast((p) => p.rows.some((r) => r.selected && r.need === next.need && r.slot === next.slot))) ?? looked.at(-1);
    if (!plan) continue;
    const rows = plan.rows.filter((r) => r.lot_id === gone.lot_id);
    const message = snap.messages.findLast((m) => m.offer === gone.code && m.reply_to_id && m.sender);
    return {
      gone,
      said: message?.body ?? gone.close_reason,
      by: message?.sender ?? null,
      compared: rows.length,
      possible: rows.filter((r) => r.feasible).length,
      next,
      ask: snap.asks.filter((a) => a.lot_id === gone.lot_id && a.created_at >= gone.closed_at!).at(-1),
      // The needs that are gone anyway say the least, so they come last.
      others: rejected(rows)
        .sort(([a], [b]) => Number(a.endsWith("NO_VERIFIED_DEMAND")) - Number(b.endsWith("NO_VERIFIED_DEMAND")))
        .map(([, text]) => text),
    };
  }
  return null;
}
