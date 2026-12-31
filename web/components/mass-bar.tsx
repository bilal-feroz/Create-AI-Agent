"use client";

import type { Metrics } from "@/lib/api";
import { aed, clock, kg, span } from "@/lib/format";
import { Facts, Section } from "./ui";

/** Four steps of one hue for progress, green for done, hatching for no result. */
const FILL: Record<string, string> = {
  available: "bg-[#b4bac4]",
  held: "bg-stage-1",
  committed: "bg-stage-2",
  in_custody: "bg-stage-3",
  receipt_pending: "bg-stage-4",
  verified: "bg-good",
  exception: "bg-bad",
  unplaced: "hatch",
};

export function MassBar({ metrics, chosen, onChoose }: { metrics: Metrics; chosen: string | null; onChoose: (key: string | null) => void }) {
  const total = metrics.eligible_mass_g;
  const share = metrics.verified_share;
  return (
    <Section
      title="Where the material is"
      note={`${kg(total)} may be reused. Each lot is counted once, in the state the records show now.`}
    >
      <div aria-hidden className="mb-4 flex h-6 gap-0.5">
        {metrics.buckets
          .filter((b) => b.mass_g > 0)
          .map((b) => (
            <button
              type="button"
              tabIndex={-1}
              key={b.key}
              title={`${b.label}: ${kg(b.mass_g)}, lots ${b.lots.join(", ")}`}
              onClick={() => onChoose(chosen === b.key ? null : b.key)}
              style={{ width: `${(b.mass_g / total) * 100}%` }}
              className={`${FILL[b.key]} first:rounded-l last:rounded-r ${chosen && chosen !== b.key ? "opacity-35" : ""}`}
            />
          ))}
      </div>
      <ul className="grid grid-cols-2 gap-x-6 sm:grid-cols-4">
        {metrics.buckets.map((b) => (
          <li key={b.key}>
            <button
              type="button"
              aria-pressed={chosen === b.key}
              disabled={b.mass_g === 0}
              onClick={() => onChoose(chosen === b.key ? null : b.key)}
              className={`flex w-full items-start gap-2 rounded-box px-2 py-2 text-left enabled:hover:bg-wash disabled:text-soft ${chosen === b.key ? "bg-wash" : ""}`}
            >
              <span aria-hidden className={`mt-1.5 size-3 shrink-0 rounded-[2px] ${FILL[b.key]}`} />
              <span>
                <span className="num block text-lg leading-tight font-semibold">{kg(b.mass_g)}</span>
                <span className="block">{b.label}</span>
                {b.lots.length > 0 && <span className="block text-[13.5px] text-soft">Lot {b.lots.join(", ")}</span>}
              </span>
            </button>
          </li>
        ))}
      </ul>
      <div className="mt-4">
        <Facts
          items={[
            ["Received for reuse, share of eligible", share === null ? "Nothing eligible yet" : `${(share * 100).toFixed(1)}%`],
            ["Proven installed", kg(metrics.installed_mass_g)],
            ["Booked cost so far", aed(metrics.committed_cost_fils)],
            ["Offered, not booked", aed(metrics.held_cost_fils)],
            ["Needs fulfilled", `${metrics.needs.fulfilled}, ${metrics.needs.reserved} reserved, ${metrics.needs.open} open`],
            [
              "Excluded from the total",
              metrics.excluded_lots.length ? `${kg(metrics.excluded_mass_g)}, lot ${metrics.excluded_lots.join(", ")}` : "None",
            ],
          ]}
        />
      </div>
      {metrics.recoveries.map((r) => (
        <p key={r.from_offer} className="mt-3">
          <strong>
            Lot {r.lot}: {r.from_offer} was cancelled at {clock(r.cancelled_at)}.
          </strong>{" "}
          {r.to_offer
            ? `The agent offered ${r.to_offer} ${r.processing_ms === null ? "" : `${(r.processing_ms / 1000).toFixed(1)} s later in real time`}, ${costChange(r.cost_change_fils)}. ${
                r.minutes_to_booking === null ? "Not booked yet." : `Booked again after ${span(r.minutes_to_booking)} of scenario time.`
              }`
            : "No replacement so far."}
        </p>
      ))}
    </Section>
  );
}

function costChange(fils: number | null): string {
  if (!fils) return "at the same cost";
  return `${aed(Math.abs(fils))} ${fils > 0 ? "more" : "less"}`;
}
