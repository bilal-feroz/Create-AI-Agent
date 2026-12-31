"use client";

import type { Offer, Shipment } from "@/lib/api";
import { minutesBetween, word } from "@/lib/format";
import { useOperation } from "@/lib/use-operation";
import { useZoneClock } from "./screen";
import { Empty, Section } from "./ui";

const ENDED = ["CANCELLED_PRE_PICKUP", "EXPIRED", "DECLINED", "SUPERSEDED"];

/** Every offer ever made, cancelled ones included, against the clearance line. */
export function Timeline({ onOpen }: { onOpen: (lotId: string) => void }) {
  const { snap } = useOperation();
  const time = useZoneClock();
  const { operation: op, offers } = snap;
  if (!offers.length) {
    return (
      <Section title="Timeline">
        <Empty>No trips planned yet.</Empty>
      </Section>
    );
  }
  const from = op.starts_at;
  const last = [op.clearance_deadline, ...offers.map((o) => o.delivery_end)].sort().at(-1) as string;
  const length = minutesBetween(from, last) + 20;
  const x = (iso: string) => Math.min(100, Math.max(0, (minutesBetween(from, iso) / length) * 100));
  // Close to the end there is no room for two labels.
  const late = x(op.now) > x(op.clearance_deadline) - 35;
  const hour = 3_600_000;
  const first = Math.ceil(Date.parse(from) / hour) * hour;
  const hours = Array.from({ length: 48 }, (_, i) => new Date(first + i * hour).toISOString()).filter((h) => minutesBetween(from, h) < length);

  return (
    <Section title="Timeline" note="Bars are the plan. Diamonds are what people confirmed.">
      <div className="overflow-x-auto rounded-box border border-line bg-card">
        <div className="grid min-w-[640px] grid-cols-[170px_1fr] overflow-hidden">
          <div />
          <div className="num relative h-12 border-b border-line text-[13.5px] text-soft">
            {hours.map((h) => (
              <span key={h} className="absolute bottom-1 -translate-x-1/2" style={{ left: `${x(h)}%` }}>
                {time(h)}
              </span>
            ))}
            {!late && <LineLabel at={x(op.now)} text={`Now ${time(op.now)}`} strong />}
            <LineLabel
              at={x(op.clearance_deadline)}
              text={`${late ? `Now ${time(op.now)}, clearance` : "Clearance"} ${time(op.clearance_deadline)}`}
              strong
              end
            />
          </div>
          {offers.map((offer) => (
            <Trip
              key={offer.id}
              offer={offer}
              shipment={snap.shipments.find((s) => s.offer_id === offer.id)}
              x={x}
              lines={
                <>
                  {hours.map((h) => (
                    <span key={h} className="absolute inset-y-0 w-px bg-wash" style={{ left: `${x(h)}%` }} />
                  ))}
                  <span className="absolute inset-y-0 border-l-[1.5px] border-dashed border-soft" style={{ left: `${x(op.latest_egress)}%` }} />
                  <span className="absolute inset-y-0 w-0.5 bg-bad" style={{ left: `${x(op.clearance_deadline)}%` }} />
                  <span className="absolute inset-y-0 w-0.5 bg-ink" style={{ left: `${x(op.now)}%` }} />
                </>
              }
              onOpen={() => onOpen(offer.lot_id)}
            />
          ))}
        </div>
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-[13.5px] text-soft">
        <Key mark={<span className="h-3 w-5 rounded-[2px] bg-stage-4" />}>Loading and unloading</Key>
        <Key mark={<span className="h-1 w-5 bg-stage-2" />}>On the road</Key>
        <Key mark={<span className="hatch h-3 w-5 rounded-[2px]" />}>Not going ahead</Key>
        <Key mark={<span className="size-2.5 rotate-45 bg-good" />}>Confirmed by both people</Key>
        <Key mark={<span className="h-3 border-l-[1.5px] border-dashed border-soft" />}>Last safe exit {time(op.latest_egress)}</Key>
      </ul>
    </Section>
  );
}

function Key({ mark, children }: { mark: React.ReactNode; children: React.ReactNode }) {
  return (
    <li className="flex items-center gap-2">
      {mark}
      <span>{children}</span>
    </li>
  );
}

function LineLabel({ at, text, strong, end }: { at: number; text: string; strong?: boolean; end?: boolean }) {
  return (
    <span
      className={`absolute top-1 whitespace-nowrap ${strong ? "font-medium text-ink" : ""} ${end ? "-translate-x-full pr-1" : "pl-1"}`}
      style={{ left: `${at}%` }}
    >
      {text}
    </span>
  );
}

function Trip({
  offer,
  shipment,
  x,
  lines,
  onOpen,
}: {
  offer: Offer;
  shipment?: Shipment;
  x: (iso: string) => number;
  lines: React.ReactNode;
  onOpen: () => void;
}) {
  const time = useZoneClock();
  const ended = ENDED.includes(offer.state);
  const summary =
    `${offer.code}, lot ${offer.lot} to ${offer.need}, ${word(offer.state)}. ` +
    `Load ${time(offer.pickup_start)} to ${time(offer.pickup_end)}, unload ${time(offer.delivery_start)} to ${time(offer.delivery_end)}.`;
  const box = (start: string, end: string) => ({ left: `${x(start)}%`, width: `${Math.max(0.6, x(end) - x(start))}%` });
  const block = ended ? "hatch" : "bg-stage-4";
  return (
    <>
      <div className={`border-b border-wash px-4 py-2 leading-tight ${ended ? "text-soft" : ""}`}>
        <span className="font-medium">
          {offer.lot} to {offer.need}
        </span>{" "}
        <span className="font-mono text-[13.5px]">{offer.code}</span>
        <span className="block text-[13.5px] text-soft">{word(shipment && !ended ? shipment.state : offer.state)}</span>
      </div>
      <button type="button" title={summary} aria-label={`${summary} Open the lot.`} onClick={onOpen} className="relative min-h-12 border-b border-wash hover:bg-paper">
        {lines}
        <span className={`absolute top-1/2 h-1 -translate-y-1/2 ${ended ? "bg-[#c3c8d0]" : "bg-stage-2"}`} style={box(offer.pickup_end, offer.delivery_start)} />
        <span className={`absolute top-1/2 h-4 -translate-y-1/2 rounded-[3px] ${block}`} style={box(offer.pickup_start, offer.pickup_end)} />
        <span className={`absolute top-1/2 h-4 -translate-y-1/2 rounded-[3px] ${block}`} style={box(offer.delivery_start, offer.delivery_end)} />
        {[shipment?.picked_up_at, shipment?.received_at].map(
          (at) =>
            at && (
              <span
                key={at}
                className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rotate-45 bg-good ring-2 ring-white"
                style={{ left: `${x(at)}%` }}
              />
            ),
        )}
      </button>
    </>
  );
}
