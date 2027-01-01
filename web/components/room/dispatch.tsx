"use client";

import type { ReactNode } from "react";
import type { Lot, Offer, Shipment } from "@/lib/api";
import { clock, word } from "@/lib/format";
import { inOrder, useRoom } from "@/lib/room";
import { ENDED, LIVE, PENDING } from "@/lib/twin";
import { useOperation } from "@/lib/use-operation";
import { LotTag } from "../ui";

const COLUMNS = "grid grid-cols-[minmax(0,1fr)] sm:grid-cols-[236px_minmax(0,1fr)]";
const MOVE = "transition-[left,width,background-color] duration-900";

/** Every trip of the evening against the clock. One row for each lot; a replaced trip stays below its successor. */
export function Dispatch() {
  const { snap } = useOperation();
  const { focus, venue } = useRoom();
  const { operation: op, offers } = snap;
  const lots = inOrder(snap.lots, venue).filter((l) => !["EXCLUDED", "WITHDRAWN", "DRAFT", "REVIEW_REQUIRED"].includes(l.state) || offers.some((o) => o.lot_id === l.id));
  const start = Date.parse(op.starts_at) - 6 * 60_000;
  const last = [op.clearance_deadline, ...offers.map((o) => o.delivery_end)].sort().at(-1)!;
  const end = Date.parse(last) + 14 * 60_000;
  const x = (iso: string) => Math.min(100, Math.max(0, ((Date.parse(iso) - start) / (end - start)) * 100));
  const time = (iso: string) => clock(iso, op.timezone);
  const hour = 3_600_000;
  const hours = Array.from({ length: 24 }, (_, i) => new Date((Math.ceil(start / hour) + i) * hour).toISOString()).filter((h) => Date.parse(h) < end);
  const near = (iso: string) => Math.abs(x(iso) - x(op.now)) < 5 || Math.abs(x(iso) - x(op.latest_egress)) < 4;
  return (
    <section aria-label="Dispatch timeline" className="shrink-0 rounded-card border border-line bg-card px-4 pt-2.5 pb-2">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1">
        <h2 className="font-semibold">Dispatch timeline</h2>
        <Key />
      </div>
      <div className="relative mt-1">
        <div aria-hidden className={`${COLUMNS} pointer-events-none absolute inset-0`}>
          <div className="relative sm:col-start-2">
            {hours.map((h) => (
              <span key={h} className="absolute top-6 bottom-0 w-px bg-line" style={{ left: `${x(h)}%` }} />
            ))}
            <span className="hazard absolute top-6 bottom-0 opacity-90" style={{ left: `${x(op.latest_egress)}%`, width: `${x(op.clearance_deadline) - x(op.latest_egress)}%` }} />
            <span className={`absolute top-5 bottom-0 z-10 w-0.5 bg-ink ${MOVE}`} style={{ left: `calc(${x(op.now)}% - 1px)` }} />
          </div>
        </div>
        <div className={`${COLUMNS} h-6`}>
          <div className="num relative font-mono text-xs leading-5 sm:col-start-2">
            {hours.map(
              (h) =>
                !near(h) && (
                  <span key={h} className="absolute -translate-x-1/2 text-soft" style={{ left: `${x(h)}%` }}>
                    {time(h)}
                  </span>
                ),
            )}
            <Mark at={x(op.latest_egress)}>{time(op.latest_egress)}</Mark>
            <Mark at={x(op.now)} now>
              {time(op.now)}
            </Mark>
          </div>
        </div>
        {lots.map((lot) => (
          <Row
            key={lot.id}
            lot={lot}
            offers={offers.filter((o) => o.lot_id === lot.id)}
            shipments={snap.shipments}
            focus={focus?.id === lot.id}
            now={op.now}
            x={x}
            time={time}
          />
        ))}
      </div>
    </section>
  );
}

function Mark({ at, now, children }: { at: number; now?: boolean; children: ReactNode }) {
  return (
    <span className={`absolute z-10 -translate-x-1/2 rounded-[3px] bg-ink px-1.5 font-medium text-white ${MOVE}`} style={{ left: `${at}%` }}>
      {now && <span className="sr-only">Now </span>}
      {children}
    </span>
  );
}

type RowProps = { lot: Lot; offers: Offer[]; shipments: Shipment[]; focus: boolean; now: string; x: (iso: string) => number; time: (iso: string) => string };

function Row({ lot, offers, shipments, focus, now, x, time }: RowProps) {
  const { pick, openLot } = useRoom();
  const live = offers.findLast((o) => LIVE.includes(o.state));
  const gone = offers.findLast((o) => ENDED.includes(o.state));
  const shipment = shipments.find((s) => s.offer_id === live?.id);
  const box = (from: string, to: string) => ({ left: `${x(from)}%`, width: `${Math.max(0.5, x(to) - x(from))}%` });
  const open = live && PENDING.includes(live.state);
  const say = live
    ? `${live.code}, lot ${lot.code} to ${live.destination}, ${word(shipment?.picked_up_at ? lot.state : live.state).toLowerCase()}. Loads ${time(live.pickup_start)} to ${time(live.pickup_end)}, arrives ${time(live.delivery_start)} to ${time(live.delivery_end)}.`
    : `Lot ${lot.code}, ${word(lot.state).toLowerCase()}.`;
  return (
    <button
      type="button"
      title={say}
      aria-label={`${say}${gone ? ` ${gone.code} to ${gone.destination} did not go ahead.` : ""}`}
      aria-pressed={focus}
      onClick={() => (focus ? openLot(lot.id) : pick(lot.id))}
      className={`${COLUMNS} relative w-full rounded-control text-left transition-colors hover:bg-ink/4 ${focus ? "bg-tape/18" : ""}`}
    >
      <span className="flex h-7 min-w-0 items-center gap-2.5 pr-3 max-sm:h-6">
        <LotTag code={lot.code} small off={!live && Boolean(gone)} />
        <span className="truncate">{lot.title}</span>
      </span>
      <span className="relative block h-7 border-t border-line">
        {gone && <span className={`hatch absolute h-1.5 rounded-[2px] ${live ? "bottom-0.5" : "top-1/2 h-3 -translate-y-1/2"}`} style={box(gone.pickup_start, gone.delivery_end)} />}
        {live && (
          <>
            <span className={`absolute top-1/2 h-1.5 -translate-y-1/2 ${open ? "bg-amber" : "bg-tape"} ${MOVE}`} style={box(live.pickup_end, live.delivery_start)} />
            {(["pickup", "delivery"] as const).map((step) => (
              <span
                key={step}
                className={`absolute top-1/2 h-4 -translate-y-1/2 rounded-[3px] border-2 border-ink ${open ? "bg-card" : "bg-ink"} ${MOVE}`}
                style={box(live[`${step}_start`], live[`${step}_end`])}
              />
            ))}
            {[shipment?.picked_up_at, shipment?.received_at].map(
              (at) => at && <span key={at} className="enter absolute top-1/2 -mt-[6px] -ml-[6px] size-3 rotate-45 bg-good ring-2 ring-white" style={{ left: `${x(at)}%` }} />,
            )}
            <span
              className={`absolute top-1/2 -translate-y-1/2 text-sm whitespace-nowrap ${open ? "text-soft" : "font-medium"} ${MOVE} ${x(live.delivery_end) > 78 ? "-translate-x-full -ml-2 rounded-[3px] bg-card px-1 leading-4" : "pl-3"}`}
              style={{ left: `${x(live.delivery_end) > 78 ? x(live.pickup_start) : x(live.delivery_end)}%` }}
            >
              {live.destination}
            </span>
          </>
        )}
        {!live && !gone && <span className="absolute pl-3 text-sm leading-7 whitespace-nowrap text-muted max-sm:hidden" style={{ left: `${Math.min(70, x(now))}%` }}>{word(lot.state)}</span>}
      </span>
    </button>
  );
}

function Key() {
  return (
    <ul className="flex flex-wrap gap-x-4 text-sm text-soft max-md:hidden">
      {(
        [
          ["h-3 w-4 rounded-[2px] bg-ink", "Loading, unloading"],
          ["h-1.5 w-5 bg-tape", "On the road"],
          ["size-2.5 rotate-45 bg-good", "Confirmed"],
          ["hatch h-2 w-5 rounded-[2px]", "Did not go ahead"],
          ["hazard h-3 w-5 rounded-[2px]", "Nothing may leave"],
        ] as const
      ).map(([look, label]) => (
        <li key={label} className="flex items-center gap-2">
          <span aria-hidden className={look} />
          {label}
        </li>
      ))}
    </ul>
  );
}

