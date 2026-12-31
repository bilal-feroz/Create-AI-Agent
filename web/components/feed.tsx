"use client";

import { Timer, User, UserCheck, Waypoints, type LucideIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { call, type Event } from "@/lib/api";
import { word } from "@/lib/format";
import { useOperation } from "@/lib/use-operation";
import { useZoneClock } from "./screen";
import { Empty, ICON, LotTag, Section } from "./ui";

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

const ACTOR: Record<string, LucideIcon> = {
  agent: Waypoints,
  system_timer: Timer,
  participant: User,
  human_review: UserCheck,
};

/** Fills the rest of its column on wide screens, so both columns end on one line. */
export function Feed({ events, onOpen }: { events: Event[]; onOpen: (lotId: string) => void }) {
  return (
    <Section
      title="What happened"
      note={`${events.length} recorded events, newest first`}
      className="xl:flex xl:min-h-[400px] xl:flex-1 xl:flex-col"
    >
      {events.length === 0 ? (
        <Empty>Nothing yet</Empty>
      ) : (
        <div className="xl:relative xl:flex-1">
          <EventList events={events} onOpen={onOpen} className="max-h-[640px] xl:absolute xl:inset-0 xl:max-h-none" />
        </div>
      )}
    </Section>
  );
}

export function EventList({
  events,
  onOpen,
  className = "max-h-[480px]",
}: {
  events: Event[];
  onOpen?: (lotId: string) => void;
  className?: string;
}) {
  const { snap } = useOperation();
  const time = useZoneClock();
  return (
    <ol
      reversed
      className={`divide-y divide-line overflow-y-auto rounded-card border border-line bg-card ${className}`}
      tabIndex={0}
      aria-label="Events"
    >
      {[...events].reverse().map((e) => {
        const Icon = ACTOR[e.actor_kind] ?? User;
        const lot = snap.lots.find((x) => x.id === e.lot_id);
        return (
          <li key={e.id} className="grid grid-cols-[40px_minmax(0,1fr)_auto] gap-x-3 px-5 py-3">
            <span className="num text-sm text-soft">{time(e.occurred_at)}</span>
            <div className="min-w-0">
              <p>{e.summary}</p>
              <p className="mt-1 flex gap-2 text-sm text-soft">
                <Icon {...ICON} className="mt-0.5 shrink-0" />
                <span>
                  {word(e.actor_kind)}
                  {e.actor && `, ${e.actor}`}
                  {e.reason && (
                    <>
                      , <span title={e.reason}>{word(e.reason).toLowerCase()}</span>
                    </>
                  )}{" "}
                  <span className="num text-muted" title={`Request ${e.correlation_id}`}>
                    #{e.seq}
                  </span>
                </span>
              </p>
            </div>
            {onOpen && lot && (
              <button
                type="button"
                aria-label={`Show lot ${lot.code}`}
                className="-m-2 self-start p-2 transition-opacity hover:opacity-70"
                onClick={() => onOpen(lot.id)}
              >
                <LotTag code={lot.code} small />
              </button>
            )}
          </li>
        );
      })}
    </ol>
  );
}
