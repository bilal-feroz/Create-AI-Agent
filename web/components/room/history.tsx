"use client";

import { useState } from "react";
import { useRoom } from "@/lib/room";
import { useOperation } from "@/lib/use-operation";
import { EventList } from "../events";

/** The full record. Nothing in it can be changed or removed. */
export function History() {
  const { snap } = useOperation();
  const { events, openLot } = useRoom();
  const [lotId, setLotId] = useState<string | null>(null);
  const shown = lotId ? events.filter((e) => e.lot_id === lotId) : events;
  return (
    <section aria-label="History" className="flex min-h-0 min-w-0 flex-col gap-3">
      <div className="flex shrink-0 flex-wrap items-center gap-2">
        {[{ id: null, label: "Everything" }, ...snap.lots.map((l) => ({ id: l.id, label: `Lot ${l.code}` }))].map(({ id, label }) => (
          <button
            key={label}
            type="button"
            aria-pressed={lotId === id}
            onClick={() => setLotId(id)}
            className={`h-9 rounded-control border px-3 font-medium transition-colors ${lotId === id ? "border-ink bg-ink text-white" : "border-line bg-card hover:bg-wash"}`}
          >
            {label}
          </button>
        ))}
        <span className="num ml-auto text-soft">{shown.length} recorded events, newest first</span>
      </div>
      <EventList events={shown} onOpen={openLot} className="min-h-0 flex-1" />
    </section>
  );
}
