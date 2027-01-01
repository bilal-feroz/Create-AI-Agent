"use client";

import type { ReactNode } from "react";
import { aed, clock, span } from "@/lib/format";
import { useRoom } from "@/lib/room";
import { ENDED } from "@/lib/twin";
import { useOperation } from "@/lib/use-operation";
import { Empty, LinkButton, LotTag } from "../ui";
import { OfferChip } from "./chip";

/** What every trip costs, and how much the agent may spend without asking. */
export function Costs() {
  const { snap } = useOperation();
  const { openLot } = useRoom();
  const { metrics, policy, offers } = snap;
  if (!metrics) return null;
  const budget = policy?.operation_budget_fils ?? 0;
  const share = (fils: number) => `${Math.min(100, budget ? (fils / budget) * 100 : 0)}%`;
  return (
    <div className="grid min-h-0 min-w-0 content-start gap-3 overflow-y-auto">
      <section aria-label="Budget" className="num rounded-card border border-line bg-card p-4">
        <div className="grid gap-4 sm:grid-cols-4">
          <Sum label="Booked so far">{aed(metrics.committed_cost_fils)}</Sum>
          <Sum label="Offered, not booked yet">{aed(metrics.held_cost_fils)}</Sum>
          <Sum label="Budget in total">{aed(budget)}</Sum>
          <Sum label="Above this a person approves">{policy ? aed(policy.auto_authority_fils) : "Not given"}</Sum>
        </div>
        <div aria-hidden className="mt-3 flex h-3 overflow-hidden rounded-[3px] bg-wash">
          <span className="bg-ink transition-[width] duration-500" style={{ width: share(metrics.committed_cost_fils) }} />
          <span className="bg-tape transition-[width] duration-500" style={{ width: share(metrics.held_cost_fils) }} />
        </div>
        <LinkButton href={`/operations/${snap.operation.id}/report`} className="mt-4">
          Report for the organiser
        </LinkButton>
      </section>
      {metrics.recoveries.map((r) => (
        <p key={r.from_offer} className="num rounded-card border border-line bg-card px-4 py-3">
          <strong className="font-semibold">
            Lot {r.lot}: {r.from_offer} was cancelled at {clock(r.cancelled_at, snap.operation.timezone)}.
          </strong>{" "}
          {r.to_offer
            ? `The agent offered ${r.to_offer}${r.processing_ms === null ? "" : ` ${(r.processing_ms / 1000).toFixed(1)} s later in real time`}, ${change(r.cost_change_fils)}. ${
                r.minutes_to_booking === null ? "Not booked yet." : `Booked again after ${span(r.minutes_to_booking)} of scenario time.`
              }`
            : "No replacement so far."}
        </p>
      ))}
      {offers.length === 0 ? (
        <Empty>No offers yet, so nothing costs anything</Empty>
      ) : (
        <div className="overflow-x-auto rounded-card border border-line bg-card" tabIndex={0} role="region" aria-label="Cost of every offer">
          <table className="num w-full text-left">
            <thead className="text-sm text-soft">
              <tr className="border-b border-line">
                <th className="py-2.5 pl-4 font-medium">Offer</th>
                <th className="px-3 font-medium">Goes to</th>
                <th className="px-3 text-right font-medium">Material</th>
                <th className="px-3 text-right font-medium">Transport</th>
                <th className="px-3 text-right font-medium">Delivered</th>
                <th className="px-3 text-right font-medium">Recipient pays up to</th>
                <th className="px-3 font-medium">Approved by</th>
                <th className="px-4 font-medium">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {offers.map((o) => {
                const need = snap.demands.find((d) => d.code === o.need);
                const ended = ENDED.includes(o.state);
                return (
                  <tr key={o.id} className={ended ? "text-soft" : ""}>
                    <th scope="row" className="py-2.5 pl-4 font-medium">
                      <button type="button" onClick={() => openLot(o.lot_id)} className="flex items-center gap-2.5 hover:underline">
                        <LotTag code={o.lot} small off={ended} />
                        {o.code}
                      </button>
                    </th>
                    <td className="px-3">{o.destination}</td>
                    <Fils value={o.lot_price_fils} />
                    <Fils value={o.carrier_quote_fils} />
                    <Fils value={o.landed_cost_fils} strong={!ended} />
                    <Fils value={need?.max_landed_cost_fils ?? null} />
                    <td className="px-3">{o.needs_review ? "A reviewer" : "The agent, within its limit"}</td>
                    <td className="px-4">
                      <OfferChip state={o.state} />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function Sum({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <div className="text-sm text-soft">{label}</div>
      <div className="font-sign text-[28px] leading-8 font-bold">{children}</div>
    </div>
  );
}

function Fils({ value, strong }: { value: number | null; strong?: boolean }) {
  return <td className={`px-3 text-right whitespace-nowrap ${strong ? "font-semibold" : ""}`}>{value === null ? "Not given" : aed(value)}</td>;
}

function change(fils: number | null): string {
  if (!fils) return "at the same cost";
  return `${aed(Math.abs(fils))} ${fils > 0 ? "more" : "less"}`;
}
