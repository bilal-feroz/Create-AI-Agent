"use client";

import { word } from "@/lib/format";
import { useOperation } from "@/lib/use-operation";
import { useZoneClock } from "./screen";
import { TripChart, TripKey, type Trip } from "./trip-chart";
import { Empty, Section } from "./ui";

const ENDED = ["CANCELLED_PRE_PICKUP", "EXPIRED", "DECLINED", "SUPERSEDED"];

/** Every offer ever made, cancelled ones included. */
export function Timeline({ onOpen }: { onOpen: (lotId: string) => void }) {
  const { snap } = useOperation();
  const time = useZoneClock();
  const { operation: op, offers } = snap;
  if (!offers.length) {
    return (
      <Section title="Timeline">
        <Empty>No trips planned yet</Empty>
      </Section>
    );
  }
  const evening = { start: op.starts_at, now: op.now, exit: op.latest_egress, clearance: op.clearance_deadline };
  const trips = offers.map((offer): Trip => {
    const shipment = snap.shipments.find((s) => s.offer_id === offer.id);
    const ended = ENDED.includes(offer.state);
    return {
      id: offer.id,
      lot: offer.lot,
      need: offer.need,
      offer: offer.code,
      state: word(shipment && !ended ? shipment.state : offer.state),
      ended,
      load: [offer.pickup_start, offer.pickup_end],
      unload: [offer.delivery_start, offer.delivery_end],
      confirmed: [shipment?.picked_up_at, shipment?.received_at].filter((at) => at != null),
      summary:
        `${offer.code}, lot ${offer.lot} to ${offer.need}, ${word(offer.state)}. ` +
        `Load ${time(offer.pickup_start)} to ${time(offer.pickup_end)}, unload ${time(offer.delivery_start)} to ${time(offer.delivery_end)}.`,
    };
  });
  return (
    <Section title="Timeline" note="Bars are the plan, diamonds are what people confirmed">
      <div className="overflow-hidden rounded-card border border-line bg-card">
        <TripChart trips={trips} evening={evening} time={time} onOpen={(id) => onOpen(offers.find((o) => o.id === id)!.lot_id)} />
      </div>
      <div className="mt-3">
        <TripKey evening={evening} time={time} />
      </div>
    </Section>
  );
}
