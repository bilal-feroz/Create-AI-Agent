"use client";

import { Check, Truck } from "lucide-react";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import type { Offer } from "@/lib/api";
import { clock, kg, minutesBetween } from "@/lib/format";
import { ENDED, PENDING, type Phase, type TwinLot } from "@/lib/twin";

const TONE: Partial<Record<Phase, string>> = {
  offered: "bg-tape",
  booked: "bg-good-on-sign",
  loading: "bg-good-on-sign",
  unplaced: "bg-bad-on-sign",
};

const SAYS: Record<Phase, string> = {
  free: "looking for a match",
  offered: "offered",
  booked: "booked",
  loading: "being loaded",
  road: "on the road",
  received: "received",
  unplaced: "no next use",
  out: "not offered",
};

const stem = (color: string) => ({ "--stem": color }) as CSSProperties;

/** The letter of a lot. The one in focus says its name and weight. */
export function LotPin({ lot, focus, onClick }: { lot: TwinLot; focus: boolean; onClick: () => void }) {
  const label = `Lot ${lot.code}, ${lot.title}, ${SAYS[lot.phase]}`;
  if (lot.phase === "road" || lot.phase === "received") {
    const done = lot.phase === "received";
    return (
      <div className="pin" style={stem("transparent")}>
        <button
          type="button"
          aria-label={label}
          onClick={onClick}
          className={`flex h-7 items-center gap-1.5 rounded-control px-2 text-sm font-semibold ${done ? "bg-good text-white" : "border border-dashed border-ink/50 bg-card/90 text-ink"}`}
        >
          {done ? <Check size={14} strokeWidth={2.5} aria-hidden /> : <Truck size={14} aria-hidden />}
          {lot.code}
        </button>
      </div>
    );
  }
  const off = lot.phase === "out";
  return (
    <div className={`pin ${focus ? "pin-tall" : ""}`} style={stem(focus ? "var(--color-tape)" : off ? "#77797b" : "var(--color-ink)")}>
      {focus ? (
        <button
          type="button"
          aria-label={`${label}. Open everything about it`}
          onClick={onClick}
          className="flex h-10 items-center rounded-control bg-tape px-3 text-[15px] font-semibold max-sm:h-8 max-sm:px-2 max-sm:text-sm text-ink shadow-[0_2px_8px_rgb(25_27_28/0.25)]"
        >
          <span className="pr-3 text-lg font-bold max-sm:pr-2 max-sm:text-base">{lot.code}</span>
          <span className="max-w-[200px] truncate max-sm:max-w-[120px]">{lot.title}</span>
          {lot.grams !== null && <span className="num ml-3 border-l border-ink/40 pl-3">{kg(lot.grams)}</span>}
        </button>
      ) : (
        <button
          type="button"
          aria-label={label}
          onClick={onClick}
          className={`relative flex size-8 items-center justify-center rounded-control text-[17px] font-bold max-sm:size-6 max-sm:text-sm ${off ? "bg-[#77797b]" : "bg-ink"}`}
        >
          {lot.code}
          {TONE[lot.phase] && <span aria-hidden className={`absolute -top-1 -right-1 size-3 rounded-full border-2 border-ink ${TONE[lot.phase]}`} />}
        </button>
      )}
    </div>
  );
}

/** How long a cancelled destination stays on its truck before the new one shows. */
const REGRET = 2600;

/**
 * Where a truck goes. A destination that fell through stays for a moment, struck out in red.
 * Labels hang in the 3D scene, which has its own React root, so they get everything as props.
 */
export function TruckTag({ offer, offers, now, zone }: { offer?: Offer; offers: Offer[]; now: string; zone: string }) {
  const lost = useLost(offer, offers);
  const shown = lost ?? offer;
  if (!shown) return null;
  const next = PENDING.includes(shown.state)
    ? "Waiting for answers"
    : minutesBetween(now, shown.pickup_start) > 0
      ? `Loads at ${clock(shown.pickup_start, zone)}`
      : "Loading";
  return (
    <div className="pin" style={stem("transparent")}>
      <span className={`rounded-tag px-2 py-1 text-center text-xs leading-4 ${lost ? "bg-alert text-white" : "border border-ink/15 bg-card text-ink"}`}>
        <span className={`block font-semibold ${lost ? "line-through" : ""}`}>
          {shown.vehicle} to {shown.destination}
        </span>
        <span className={`num block ${lost ? "" : "text-soft @max-2xl:hidden"}`}>{lost ? "Cancelled" : next}</span>
      </span>
    </div>
  );
}

function useLost(offer: Offer | undefined, offers: Offer[]): Offer | undefined {
  const before = useRef(offer?.id);
  const [lost, setLost] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  useEffect(() => {
    const old = offers.find((o) => o.id === before.current);
    before.current = offer?.id;
    if (!old || old.id === offer?.id || !ENDED.includes(old.state)) return;
    setLost(old.id);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setLost(null), REGRET);
    // The offer on the truck is what changes.
  }, [offer?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  return offers.find((o) => o.id === lost);
}
