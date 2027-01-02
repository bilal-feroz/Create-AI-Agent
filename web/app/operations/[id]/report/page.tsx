"use client";

import { Printer } from "lucide-react";
import { useParams } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { Brand } from "@/components/brand";
import { useEvents } from "@/components/events";
import { Screen } from "@/components/screen";
import { Button, ICON, LinkButton } from "@/components/ui";
import { call, type Scenario, type Snapshot } from "@/lib/api";
import { aed, clock, day, kg } from "@/lib/format";
import { decisionsOf, fatesOf, isOver, sumsOf, type Fate } from "@/lib/report";
import { useOperation } from "@/lib/use-operation";

export default function Page() {
  const { id } = useParams<{ id: string }>();
  return (
    <Screen role="coordinator" operationId={id} bare>
      <Report />
    </Screen>
  );
}

/** One page for the organiser: what left, who signed, who decided, what it cost. */
function Report() {
  const { snap } = useOperation();
  const events = useEvents();
  const { operation: op, metrics } = snap;
  const [place, setPlace] = useState(op.label);
  useEffect(() => {
    call<Scenario[]>(null, "/demo/scenarios").then(
      (all) => setPlace(all.find((s) => s.key === op.scenario)?.place ?? op.label),
      () => undefined,
    );
  }, [op.scenario, op.label]);
  const fates = fatesOf(snap, events);
  const over = isOver(snap);
  const received = fates.filter((f) => f.outcome === "received");
  const mass = (list: Fate[]) => list.reduce((n, f) => n + (f.offer?.mass_g ?? 0), 0);
  const again = mass(received.filter((f) => f.second));
  return (
    <main className="mx-auto max-w-[860px] px-4 py-8 sm:px-8 print:max-w-none print:p-0">
      <div className="flex flex-wrap items-center gap-3 print:hidden">
        <LinkButton href={`/operations/${op.id}`}>Back to the control room</LinkButton>
        <Button look="primary" onClick={() => window.print()}>
          <Printer {...ICON} /> Print or save as PDF
        </Button>
      </div>
      <article className="mt-6 rounded-card border border-line bg-card p-5 sm:p-10 print:mt-0 print:border-0 print:p-0 print:[zoom:0.74]">
        <header className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3 border-b-2 border-ink pb-4">
          <div>
            <p className="text-soft">Closing report</p>
            <h1 className="font-sign text-[40px] leading-10 font-bold">
              {place}, {day(op.starts_at, op.timezone)}
            </h1>
          </div>
          <span className="rounded-tag bg-sign px-3 py-2 text-white max-sm:hidden print:bg-transparent print:px-0 print:text-ink">
            <Brand />
          </span>
        </header>
        <p className="num mt-4 text-soft">
          {over ? `Venue cleared at ${clock(op.clearance_deadline, op.timezone)}.` : `The venue is not cleared yet. This is what is known at ${clock(op.now, op.timezone)}.`}
          {op.synthetic && " A simulation with made-up companies."}
        </p>

        <section aria-label="Result" className="num mt-6">
          <p className="font-sign mb-2 text-[56px] leading-[56px] font-bold text-good">{kg(mass(received))}</p>
          <p className="text-lg">
            received for reuse, of {kg(metrics?.eligible_mass_g ?? 0)} that could be reused
            {again > 0 && (
              <>
                . <strong className="font-semibold">{kg(again)}</strong> of it only because the agent tried again
              </>
            )}
          </p>
        </section>

        <Part title="Each lot">
          <table className="num w-full text-left text-sm max-sm:block">
            <thead className="text-soft max-sm:hidden">
              <tr className="border-b border-line">
                <th className="py-2 pr-3 font-medium">Lot</th>
                <th className="px-3 text-right font-medium">Weight</th>
                <th className="px-3 font-medium">What happened</th>
                <th className="pl-3 font-medium whitespace-nowrap">Both sides signed</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line max-sm:block">
              {fates.map((f) => (
                <Row key={f.lot.id} fate={f} zone={op.timezone} />
              ))}
            </tbody>
          </table>
        </Part>

        <Part title="Who decided what">
          <dl className="num divide-y divide-line border-y border-line">
            {decisionsOf(snap, events).map(([who, what]) => (
              <div key={who} className="grid gap-x-4 py-2 sm:grid-cols-[180px_minmax(0,1fr)]">
                <dt className="font-medium">{who}</dt>
                <dd>{what}</dd>
              </div>
            ))}
          </dl>
        </Part>

        <Money snap={snap} fates={fates} />

        <Part title="What this report does not say">
          <p className="text-soft">
            It claims no CO₂ saving. That depends on whether each recipient would have bought new, and on how far the van drove, and nobody has measured either. Material without a taker is never
            counted as reused.
          </p>
        </Part>
      </article>
    </main>
  );
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="mt-8 break-inside-avoid">
      <h2 className="mb-2 font-sign text-[26px] leading-8 font-bold">{title}</h2>
      {children}
    </section>
  );
}

function Row({ fate: { lot, outcome, text, offer, shipment, second }, zone }: { fate: Fate; zone: string }) {
  const weight = offer?.mass_g ?? lot.mass_g;
  const times = [
    shipment?.picked_up_at && `Pickup ${clock(shipment.picked_up_at, zone)}`,
    shipment?.received_at && `Delivery ${clock(shipment.received_at, zone)}`,
  ].filter(Boolean);
  return (
    <tr className="align-top max-sm:grid max-sm:grid-cols-[minmax(0,1fr)_auto] max-sm:py-2">
      <th scope="row" className="py-2.5 pr-3 font-medium max-sm:py-1">
        {lot.code}, {lot.title}
        <span className="block font-normal text-soft">{lot.supplier}</span>
      </th>
      <td className="px-3 py-2.5 text-right whitespace-nowrap max-sm:py-1 max-sm:pr-0">{weight ? kg(weight) : "Unknown"}</td>
      <td className="px-3 py-2.5 max-sm:col-span-2 max-sm:px-0 max-sm:py-1">
        <strong className={`font-semibold ${outcome === "received" ? "text-good" : outcome === "left" ? "text-bad" : ""}`}>{OUTCOME[outcome]}</strong> {text}
        {second && <span className="block text-soft">{second}</span>}
      </td>
      <td className="py-2.5 pl-3 whitespace-nowrap max-sm:col-span-2 max-sm:py-1 max-sm:pl-0">
        {times.length ? (
          times.map((t) => (
            <span key={String(t)} className="block">
              {t}
            </span>
          ))
        ) : (
          <span className="text-soft">No handover</span>
        )}
      </td>
    </tr>
  );
}

const OUTCOME: Record<Fate["outcome"], string> = {
  received: "Received:",
  moving: "On its way:",
  booked: "Booked:",
  asked: "Offered:",
  open: "Not placed yet:",
  left: "No next use:",
  excluded: "Left out:",
};

function Money({ snap, fates }: { snap: Snapshot; fates: Fate[] }) {
  const sums = sumsOf(snap, fates);
  if (!sums.paid) return null;
  const below = sums.limit - sums.paid;
  return (
    <Part title="What the recipients paid">
      <dl className="num divide-y divide-line border-y border-line">
        {(
          [
            ["To the suppliers, for the material", aed(sums.material)],
            ["To the carriers, for the trips", aed(sums.transport)],
            ["Together", aed(sums.paid)],
          ] as const
        ).map(([label, value]) => (
          <div key={label} className="flex justify-between gap-4 py-2">
            <dt>{label}</dt>
            <dd className="font-semibold whitespace-nowrap">{value}</dd>
          </div>
        ))}
      </dl>
      {sums.transport > sums.material && <p className="mt-2 text-soft">The trips cost more than the material, as they do for loads this small.</p>}
      {below > 0 && (
        <p className="num mt-2 text-soft print:hidden">
          Together they were ready to pay {aed(below)} more. This line is not printed, because the suppliers must not learn it.
        </p>
      )}
    </Part>
  );
}
