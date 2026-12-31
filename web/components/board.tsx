"use client";

import { useState } from "react";
import type { Lot, Offer, Shipment } from "@/lib/api";
import { aed, count, kg, minutesBetween, span } from "@/lib/format";
import { useOperation } from "@/lib/use-operation";
import { useZoneClock } from "./screen";
import { Empty, LotTag, Section, State } from "./ui";

/** Lots in these states go nowhere, so their tag is grey. */
const OFF = ["EXCLUDED", "WITHDRAWN", "UNPLACED_AT_CLOSE"];

const COLUMNS =
  "grid grid-cols-[44px_minmax(0,1fr)_auto] gap-x-4 px-5 " +
  "lg:grid-cols-[44px_minmax(0,1.2fr)_56px_minmax(0,1.2fr)_72px_minmax(0,1.3fr)]";

export function Board({ lots, filtered, onOpen }: { lots: Lot[]; filtered: string | null; onOpen: (id: string) => void }) {
  const { snap } = useOperation();
  return (
    <Section title="Material" note={filtered ? `Showing only: ${filtered}` : "Open a lot to see its evidence and why it was matched"}>
      {lots.length === 0 ? (
        <Empty>No lots here</Empty>
      ) : (
        <div className="overflow-hidden rounded-card border border-line bg-card">
          <div aria-hidden className={`${COLUMNS} border-b border-line py-2 text-sm text-soft max-lg:hidden`}>
            <span className="col-span-2">Lot</span>
            <span className="text-right">Weight</span>
            <span>Next use</span>
            <span className="text-right">Cost</span>
            <span>State</span>
          </div>
          <ul className="divide-y divide-line">
            {lots.map((lot) => {
              const offer = snap.offers.find((o) => o.id === lot.offer_id);
              const shipment = snap.shipments.find((s) => s.offer_id === offer?.id);
              return <Row key={lot.id} lot={lot} offer={offer} shipment={shipment} onOpen={() => onOpen(lot.id)} />;
            })}
          </ul>
        </div>
      )}
    </Section>
  );
}

function Row({ lot, offer, shipment, onOpen }: { lot: Lot; offer?: Offer; shipment?: Shipment; onOpen: () => void }) {
  const { snap } = useOperation();
  const time = useZoneClock();
  const now = `${lot.state} ${offer?.code ?? ""}`;
  const [atFirst] = useState(now);
  const need = offer && snap.demands.find((d) => d.code === offer.need);
  const slack = offer && minutesBetween(offer.pickup_end, snap.operation.latest_egress);
  return (
    <li className="relative">
      {now !== atFirst && <span key={now} aria-hidden className="changed pointer-events-none absolute inset-0 bg-tape" />}
      <button
        type="button"
        onClick={onOpen}
        aria-label={`Open lot ${lot.code}, ${lot.title}`}
        className={`${COLUMNS} relative w-full gap-y-2 py-3 text-left transition-colors hover:bg-ink/4`}
      >
        <LotTag code={lot.code} off={OFF.includes(lot.state)} />
        <span className="min-w-0">
          <span className="block font-medium">{lot.title}</span>
          <span className="num block text-sm text-soft">
            {lot.quantity === null ? "Count unknown" : count(lot.quantity, "piece")}, {lot.supplier}
          </span>
        </span>
        <span className="num text-right">{lot.mass_g ? kg(lot.mass_g) : "Unknown"}</span>
        <span className="min-w-0 max-lg:col-start-2">
          {offer ? (
            <>
              <span className="block">{need?.recipient ?? offer.need}</span>
              <span className="num block text-sm text-soft">
                {offer.code}, {offer.destination} {shipment?.received_at ? `at ${time(shipment.received_at)}` : `by ${time(offer.delivery_end)}`}
              </span>
              <span className="num block text-sm text-soft">{span(slack ?? 0)} spare at the gate</span>
            </>
          ) : (
            <span className="block text-soft">{lot.blocked_by[0]?.message ?? lot.disposition ?? "No recipient"}</span>
          )}
        </span>
        <span className="num text-right">{offer && offer.landed_cost_fils !== null && aed(offer.landed_cost_fils)}</span>
        <span className="min-w-0 max-lg:col-span-2 max-lg:col-start-2">
          <State code={lot.state} />
          <span className="block text-sm text-soft lg:pl-6">{lot.next_step}</span>
        </span>
      </button>
    </li>
  );
}
