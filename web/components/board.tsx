"use client";

import type { Lot, Offer, Shipment } from "@/lib/api";
import { aed, count, kg, minutesBetween, span } from "@/lib/format";
import { useOperation } from "@/lib/use-operation";
import { useZoneClock } from "./screen";
import { Empty, Section, State } from "./ui";

export function Board({ lots, filtered, onOpen }: { lots: Lot[]; filtered: string | null; onOpen: (id: string) => void }) {
  const { snap } = useOperation();
  return (
    <Section title="Material" note={filtered ? `Showing only: ${filtered}` : "Open a lot to see its evidence and why it was matched."}>
      {lots.length === 0 ? (
        <Empty>No lots here.</Empty>
      ) : (
        <ul className="divide-y divide-line overflow-hidden rounded-box border border-line bg-card">
          {lots.map((lot) => {
            const offer = snap.offers.find((o) => o.id === lot.offer_id);
            const shipment = snap.shipments.find((s) => s.offer_id === offer?.id);
            return <Row key={lot.id} lot={lot} offer={offer} shipment={shipment} onOpen={() => onOpen(lot.id)} />;
          })}
        </ul>
      )}
    </Section>
  );
}

function Row({ lot, offer, shipment, onOpen }: { lot: Lot; offer?: Offer; shipment?: Shipment; onOpen: () => void }) {
  const { snap } = useOperation();
  const time = useZoneClock();
  const need = offer && snap.demands.find((d) => d.code === offer.need);
  const slack = offer && minutesBetween(offer.pickup_end, snap.operation.latest_egress);
  return (
    <li>
      <button
        type="button"
        onClick={onOpen}
        aria-label={`Open lot ${lot.code}, ${lot.title}`}
        className="grid w-full gap-x-6 gap-y-1 px-4 py-3 text-left hover:bg-wash md:grid-cols-[minmax(0,5fr)_minmax(0,5fr)_minmax(0,5fr)]"
      >
        <span className="flex gap-3">
          <span className="font-mono text-lg font-medium">{lot.code}</span>
          <span className="min-w-0">
            <span className="block font-medium">{lot.title}</span>
            <span className="num block text-soft">
              {lot.quantity === null ? "Count unknown" : count(lot.quantity, "piece")}, {lot.mass_g ? kg(lot.mass_g) : "weight unknown"}, {lot.supplier}
            </span>
          </span>
        </span>
        <span>
          {offer ? (
            <>
              <span className="block">
                To {need?.recipient ?? offer.need}, {offer.destination}
              </span>
              <span className="num block text-soft">
                {offer.code}, {offer.landed_cost_fils !== null && aed(offer.landed_cost_fils)}.{" "}
                {shipment?.received_at ? `Received ${time(shipment.received_at)}` : `Arrives by ${time(offer.delivery_end)}`},{" "}
                {span(slack ?? 0)} spare at the gate
              </span>
            </>
          ) : (
            <span className="text-soft">
              {lot.blocked_by[0]?.message ?? lot.disposition ?? "No recipient"}
            </span>
          )}
        </span>
        <span>
          <State code={lot.state} />
          <span className="block text-soft">{lot.next_step}</span>
        </span>
      </button>
    </li>
  );
}
