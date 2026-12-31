"use client";

import type { Metrics } from "@/lib/api";
import { aed, clock, kg, span } from "@/lib/format";
import { Card, Facts, LotTag, Section } from "./ui";

/** Grey steps for progress, green for done, hatching for no result. */
const FILL: Record<string, string> = {
  available: "bg-step-1",
  held: "bg-step-2",
  committed: "bg-step-3",
  in_custody: "bg-step-4",
  receipt_pending: "bg-step-5",
  verified: "bg-good",
  exception: "bg-bad",
  unplaced: "hatch",
};

export function MassBar({ metrics, chosen, onChoose }: { metrics: Metrics; chosen: string | null; onChoose: (key: string | null) => void }) {
  const total = metrics.eligible_mass_g;
  const share = metrics.verified_share;
  const verified = metrics.buckets.find((b) => b.key === "verified")?.mass_g ?? 0;
  const toggle = (key: string) => onChoose(chosen === key ? null : key);
  return (
    <Section title="Where the material is" note="Each lot is counted once, in the state the records show now">
      <Card>
        <p className="num flex flex-wrap items-baseline justify-between gap-x-6">
          <span>
            <span className="font-sign text-[40px] leading-11 font-medium">{kg(verified)}</span>{" "}
            <span className="text-soft">of {kg(total)} received for reuse</span>
          </span>
          <span className="font-sign text-2xl font-medium">{share === null ? "Nothing eligible yet" : `${(share * 100).toFixed(1)}%`}</span>
        </p>
        <div aria-hidden className="my-4 flex h-6 gap-0.5 overflow-hidden rounded-tag">
          {metrics.buckets
            .filter((b) => b.mass_g > 0)
            .map((b) => (
              <button
                type="button"
                tabIndex={-1}
                key={b.key}
                title={`${b.label}: ${kg(b.mass_g)}, lots ${b.lots.join(", ")}`}
                onClick={() => toggle(b.key)}
                style={{ width: `${(b.mass_g / total) * 100}%` }}
                className={`${FILL[b.key]} transition-opacity ${chosen && chosen !== b.key ? "opacity-30" : ""}`}
              />
            ))}
        </div>
        <ul className="-mx-2 grid gap-x-4 @lg:grid-flow-col @lg:grid-cols-2 @lg:grid-rows-4">
          {metrics.buckets.map((b) => (
            <li key={b.key}>
              <button
                type="button"
                aria-pressed={chosen === b.key}
                disabled={b.mass_g === 0}
                onClick={() => toggle(b.key)}
                className={`flex min-h-11 w-full items-center gap-3 rounded-control px-2 text-left transition-colors enabled:hover:bg-wash disabled:text-soft md:min-h-9 ${chosen === b.key ? "bg-wash" : ""}`}
              >
                <span aria-hidden className={`size-3 shrink-0 rounded-[2px] ${FILL[b.key]}`} />
                <span>{b.label}</span>
                <span className="flex flex-wrap gap-1">
                  {b.lots.map((code) => (
                    <LotTag key={code} code={code} small off={b.key === "unplaced"} />
                  ))}
                </span>
                <span className="num ml-auto shrink-0 font-medium">{kg(b.mass_g)}</span>
              </button>
            </li>
          ))}
        </ul>
        <div className="mt-4 border-t border-line">
          <Facts
            items={[
              ["Booked cost so far", aed(metrics.committed_cost_fils)],
              ["Offered, not booked", aed(metrics.held_cost_fils)],
              ["Needs fulfilled", `${metrics.needs.fulfilled}, ${metrics.needs.reserved} reserved, ${metrics.needs.open} open`],
              ["Proven installed", kg(metrics.installed_mass_g)],
              [
                "Excluded from the total",
                metrics.excluded_lots.length ? `${kg(metrics.excluded_mass_g)}, lot ${metrics.excluded_lots.join(", ")}` : "None",
              ],
            ]}
          />
        </div>
        {metrics.recoveries.map((r) => (
          <p key={r.from_offer} className="mt-4">
            <span className="font-medium">
              Lot {r.lot}: {r.from_offer} was cancelled at {clock(r.cancelled_at)}.
            </span>{" "}
            {r.to_offer
              ? `The agent offered ${r.to_offer} ${r.processing_ms === null ? "" : `${(r.processing_ms / 1000).toFixed(1)} s later in real time`}, ${costChange(r.cost_change_fils)}. ${
                  r.minutes_to_booking === null ? "Not booked yet." : `Booked again after ${span(r.minutes_to_booking)} of scenario time.`
                }`
              : "No replacement so far."}
          </p>
        ))}
      </Card>
    </Section>
  );
}

function costChange(fils: number | null): string {
  if (!fils) return "at the same cost";
  return `${aed(Math.abs(fils))} ${fils > 0 ? "more" : "less"}`;
}
