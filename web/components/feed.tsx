"use client";

import { useEffect, useRef, useState } from "react";
import { call, type Event } from "@/lib/api";
import { word } from "@/lib/format";
import { useOperation } from "@/lib/use-operation";
import { useZoneClock } from "./screen";
import { Empty, Section } from "./ui";

/** Loads only what is new: the snapshot says how far the history goes. */
export function useEvents(): Event[] {
  const { session, snap } = useOperation();
  const [events, setEvents] = useState<Event[]>([]);
  const seen = useRef(0);
  const target = snap.operation.event_seq;

  useEffect(() => {
    let stopped = false;
    async function load() {
      // A reset starts the numbering again.
      if (target < seen.current) {
        seen.current = 0;
        setEvents([]);
      }
      while (!stopped && seen.current < target) {
        const fresh = await call<Event[]>(session.token, `/operations/${session.operation_id}/events?after=${seen.current}`);
        if (stopped || !fresh.length) return;
        seen.current = fresh[fresh.length - 1]!.seq;
        setEvents((old) => [...old, ...fresh]);
      }
    }
    // A failed load is retried when the next event arrives; the header already says the connection is down.
    load().catch(() => undefined);
    return () => {
      stopped = true;
    };
  }, [session, target]);
  return events;
}

const TAG: Record<string, string> = {
  agent: "bg-accent text-white",
  system_timer: "bg-[#565e6b] text-white",
  participant: "bg-wash text-ink",
  human_review: "bg-ink text-white",
};

export function Feed({ events, onOpen }: { events: Event[]; onOpen: (lotId: string) => void }) {
  return (
    <Section title="What happened" note={`${events.length} recorded events, newest first`}>
      {events.length === 0 ? <Empty>Nothing yet.</Empty> : <EventList events={events} onOpen={onOpen} />}
    </Section>
  );
}

export function EventList({ events, onOpen }: { events: Event[]; onOpen?: (lotId: string) => void }) {
  const time = useZoneClock();
  return (
    <ol reversed className="max-h-[44rem] divide-y divide-line overflow-y-auto rounded-box border border-line bg-card" tabIndex={0} aria-label="Events">
      {[...events].reverse().map((e) => (
        <li key={e.id} className="px-4 py-2.5">
          <div className="flex flex-wrap items-baseline gap-x-3 text-[13.5px]">
            <span className="num font-mono">{time(e.occurred_at)}</span>
            <span className={`rounded-[3px] px-1.5 ${TAG[e.actor_kind]}`}>{word(e.actor_kind)}</span>
            {e.actor && <span>{e.actor}</span>}
            <span className="num ml-auto font-mono text-soft" title={`Request ${e.correlation_id}`}>
              #{e.seq}
            </span>
          </div>
          <p>{e.summary}</p>
          <p className="flex flex-wrap gap-x-3 text-[13.5px] text-soft">
            {e.reason && <span className="font-mono">{e.reason}</span>}
            {onOpen && e.lot_id && (
              <button type="button" className="text-accent underline" onClick={() => onOpen(e.lot_id!)}>
                Open the lot
              </button>
            )}
          </p>
        </li>
      ))}
    </ol>
  );
}
