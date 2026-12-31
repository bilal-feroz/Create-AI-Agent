"use client";

import { X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { call, type Candidate, type Event, type Lot, type Offer, type Plan } from "@/lib/api";
import { aed, kg, minutesBetween, span, word } from "@/lib/format";
import { useOperation } from "@/lib/use-operation";
import { EventList } from "./feed";
import { EvidenceList } from "./handover";
import { SourceText } from "./intake";
import { useZoneClock } from "./screen";
import { Button, Facts, ICON, LotTag, State } from "./ui";

/** Everything recorded about one lot: facts, the reason for its match, offers, handovers and plans. */
export function LotDrawer({ lot, events, onClose }: { lot: Lot; events: Event[]; onClose: () => void }) {
  const box = useRef<HTMLDialogElement>(null);
  const { snap } = useOperation();
  const plans = usePlans(lot.id);
  const time = useZoneClock();
  useEffect(() => box.current?.showModal(), []);
  const offers = snap.offers.filter((o) => o.lot_id === lot.id);
  const shipments = snap.shipments.filter((s) => s.lot_id === lot.id);
  const latest = offers.at(-1);
  const size = [lot.length_mm, lot.width_mm, lot.height_mm];

  return (
    <dialog
      ref={box}
      aria-label={`Lot ${lot.code}`}
      onClose={onClose}
      onClick={(e) => e.target === box.current && box.current?.close()}
      className="drawer fixed inset-y-0 right-0 left-auto m-0 h-dvh max-h-none w-full max-w-2xl overflow-y-auto bg-card text-ink backdrop:bg-black/50"
    >
      <div className="sticky top-0 flex items-start justify-between gap-4 border-b border-line bg-card px-5 py-4 sm:px-8">
        <div className="flex min-w-0 gap-4">
          <LotTag code={lot.code} off={["EXCLUDED", "WITHDRAWN", "UNPLACED_AT_CLOSE"].includes(lot.state)} />
          <div className="min-w-0">
            <h2 className="text-lg font-medium">{lot.title}</h2>
            <p className="flex flex-wrap gap-x-2">
              <State code={lot.state} /> <span className="text-soft">{lot.next_step}</span>
            </p>
          </div>
        </div>
        <Button onClick={() => box.current?.close()}>
          <X {...ICON} />
          Close
        </Button>
      </div>
      <div className="@container space-y-10 px-5 py-6 sm:px-8">
        {latest && <Why lot={lot} offer={latest} offers={offers} plans={plans} />}
        <Part title="Confirmed facts">
          <Facts
            items={[
              ["Type", word(lot.category)],
              ["Material", word(lot.material)],
              ["Quantity", lot.quantity ?? "Not given"],
              ["Mass", lot.mass_g ? kg(lot.mass_g) : "Not given"],
              ["Size", size.every(Boolean) ? `${size.join(" × ")} mm` : "Not given"],
              ["Packed", lot.packed_volume_l ? `${lot.packed_volume_l} litres` : "Not given"],
              ["Condition", word(lot.condition)],
              ["Price", lot.asking_price_fils === null ? "Not given" : aed(lot.asking_price_fils)],
              ["Ready", lot.ready_from && lot.available_until ? `${time(lot.ready_from)} to ${time(lot.available_until)}, gate ${lot.gate_code}` : "Not given"],
              ["Released by owner", lot.release_confirmed ? "Yes" : "No"],
              ["Confirmed by", lot.confirmed_by && lot.confirmed_at ? `${lot.confirmed_by}, ${time(lot.confirmed_at)}` : "Nobody yet"],
              ["Offers made", `${lot.offer_attempts}`],
            ]}
          />
          {lot.blocked_by.map((b) => (
            <p key={b.code} className="mt-3 text-bad">
              {b.message} <span className="font-mono text-xs">{b.code}</span>
            </p>
          ))}
          {lot.disposition && <p className="mt-3">Outcome: {lot.disposition}</p>}
          {lot.submission && (
            <div className="mt-4">
              <SourceText draft={lot.submission} />
            </div>
          )}
        </Part>
        <Rejected plans={plans} />
        <Part title="Offers">
          {offers.length === 0 && <p className="text-soft">None so far</p>}
          <ul className="divide-y divide-line">
            {[...offers].reverse().map((o) => (
              <li key={o.id} className="py-4 first:pt-0">
                <p className="flex flex-wrap justify-between gap-2">
                  <strong className="font-medium">
                    {o.code} to {o.need}, {o.destination}
                  </strong>
                  <State code={o.state} />
                </p>
                <p className="num">
                  {o.landed_cost_fils !== null && aed(o.landed_cost_fils)}, slot {o.slot}, made {time(o.created_at)}, answers due {time(o.expires_at)}
                </p>
                <p className="text-soft">
                  {o.approvals.map((a) => `${word(a.role)}: ${a.decision ? `${a.decision === "accept" ? "accepted" : "declined"} ${a.at ? time(a.at) : ""}` : "no answer"}`).join(". ")}
                </p>
                {o.close_reason && <p>Closed {o.closed_at && time(o.closed_at)}: {o.close_reason}</p>}
                <p className="font-mono text-xs break-all text-soft">{o.terms_hash}</p>
              </li>
            ))}
          </ul>
        </Part>
        {shipments.length > 0 && (
          <Part title="Handovers">
            {shipments.map((s) => (
              <div key={s.id} className="mb-3">
                <p className="flex flex-wrap justify-between gap-2">
                  <strong className="font-medium">{s.offer}</strong> <State code={s.state} />
                </p>
                {s.evidence.length ? <EvidenceList shipment={s} /> : <p className="text-soft">Nothing confirmed yet</p>}
              </div>
            ))}
          </Part>
        )}
        <Part title="History of this lot">
          <EventList events={events.filter((e) => e.lot_id === lot.id)} />
        </Part>
        <Part title="Plans that looked at this lot">
          {plans === null ? (
            <p className="text-soft">Loading</p>
          ) : (
            <ul className="space-y-2">
              {[...plans].reverse().map(({ plan, rows }) => {
                const pick = rows.find((r) => r.selected);
                return (
                  <li key={plan.id}>
                    <span className="num text-sm text-soft">{time(plan.planned_at)}</span> Plan {plan.number}: {pick ? `${lot.code} to ${pick.need} by ${pick.slot}` : "no trip for this lot"}.{" "}
                    <span className="text-soft">
                      {plan.trigger}. {plan.solver}, {plan.runtime_ms.toFixed(1)} ms
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </Part>
      </div>
    </dialog>
  );
}

function Part({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h3 className="mb-3 text-lg font-medium">{title}</h3>
      {children}
    </section>
  );
}

type Looked = { plan: Plan; rows: Candidate[] };

function usePlans(lotId: string): Looked[] | null {
  const { session, snap } = useOperation();
  const [plans, setPlans] = useState<Looked[] | null>(null);
  const version = snap.operation.event_seq;
  useEffect(() => {
    let stopped = false;
    async function load() {
      const all = await call<Plan[]>(session.token, `/operations/${session.operation_id}/plans`);
      const rows = await Promise.all(all.map((p) => call<Candidate[]>(session.token, `/plans/${p.id}/candidates`)));
      if (!stopped) setPlans(all.map((plan, i) => ({ plan, rows: rows[i]!.filter((r) => r.lot_id === lotId) })));
    }
    load().catch(() => undefined);
    return () => {
      stopped = true;
    };
  }, [session, lotId, version]);
  return plans;
}

/** The answer to "why this one", built only from stored records. */
function Why({ lot, offer, offers, plans }: { lot: Lot; offer: Offer; offers: Offer[]; plans: Looked[] | null }) {
  const { snap } = useOperation();
  const time = useZoneClock();
  const need = snap.demands.find((d) => d.code === offer.need);
  const before = offers.find((o) => o.code === offer.supersedes);
  const chosen = plans?.findLast((p) => p.rows.some((r) => r.selected && r.need === offer.need && r.slot === offer.slot));
  const row = chosen?.rows.find((r) => r.selected);
  const spare = minutesBetween(offer.pickup_end, snap.operation.latest_egress);
  const points: string[] = [];
  if (before) points.push(`${before.code} to ${before.need} ended at ${before.closed_at ? time(before.closed_at) : "an earlier time"}: ${before.close_reason ?? word(before.state)}.`);
  if (need) {
    points.push(
      `${need.recipient} needs ${need.quantity} of the same type. The size is ${lot.length_mm} × ${lot.width_mm} × ${lot.height_mm} mm against ${need.length_mm} × ${need.width_mm} × ${need.height_mm} mm wanted.`,
    );
  }
  points.push(`Loading ends at ${time(offer.pickup_end)} at gate ${offer.gate}, ${span(spare)} before the last safe exit.`);
  if (need?.max_landed_cost_fils && offer.landed_cost_fils !== null) {
    points.push(`It costs ${aed(offer.landed_cost_fils)} delivered. Their limit is ${aed(need.max_landed_cost_fils)}.`);
  }
  if (row?.note) points.push(row.note);
  if (before) points.push(`Everyone had to answer again. No answer to ${before.code} was reused.`);
  return (
    <Part title={`Why ${offer.need}?`}>
      <ul className="list-disc space-y-2 marker:text-muted pl-5">
        {points.map((p) => (
          <li key={p}>{p}</li>
        ))}
      </ul>
    </Part>
  );
}

/** One line per need and reason, from the newest plan that looked at this lot. */
function Rejected({ plans }: { plans: Looked[] | null }) {
  const newest = plans?.findLast((p) => p.rows.length > 0);
  if (!newest) return null;
  const lines = new Map<string, string>();
  for (const r of newest.rows) {
    if (r.selected) continue;
    if (r.feasible && r.note) lines.set(`${r.need}-${r.slot}-note`, `Need ${r.need} by ${r.slot}: ${r.note}`);
    for (const f of r.findings) {
      const key = `${r.need}-${f.code}`;
      if (!lines.has(key)) lines.set(key, `${r.need ? `Need ${r.need}` : "All needs"}${r.slot ? ` by ${r.slot}` : ""}: ${f.message}`);
    }
  }
  if (!lines.size) return null;
  return (
    <Part title={`Other options in plan ${newest.plan.number}`}>
      <ul className="list-disc space-y-2 marker:text-muted pl-5">
        {[...lines.entries()].map(([key, text]) => (
          <li key={key}>{text}</li>
        ))}
      </ul>
    </Part>
  );
}
