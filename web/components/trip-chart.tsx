import type { ReactNode } from "react";
import { minutesBetween } from "@/lib/format";
import { LotTag } from "./ui";

export type Trip = {
  id: string;
  lot: string;
  need: string;
  offer: string;
  state: string;
  ended: boolean;
  load: [string, string];
  unload: [string, string];
  /** When both people confirmed the pickup, then the delivery. */
  confirmed: string[];
  summary: string;
};

export type Evening = { start: string; now: string; exit: string; clearance: string };

const COLUMNS = "grid grid-cols-[112px_minmax(0,1fr)] sm:grid-cols-[168px_minmax(0,1fr)]";

/** Every trip of the evening against the clearance line. The last minutes are marked like the edge of a loading bay. */
export function TripChart({
  trips,
  evening,
  time,
  onOpen,
}: {
  trips: Trip[];
  evening: Evening;
  time: (iso: string) => string;
  onOpen?: (id: string) => void;
}) {
  const { start, now, exit, clearance } = evening;
  const last = [clearance, ...trips.map((t) => t.unload[1])].sort().at(-1) as string;
  const length = minutesBetween(start, last) + 20;
  const x = (iso: string) => Math.min(100, Math.max(0, (minutesBetween(start, iso) / length) * 100));
  const box = (from: string, to: string) => ({ left: `${x(from)}%`, width: `${Math.max(0.6, x(to) - x(from))}%` });

  const hour = 3_600_000;
  const first = Math.ceil(Date.parse(start) / hour) * hour;
  const hours = Array.from({ length: 48 }, (_, i) => new Date(first + i * hour).toISOString()).filter(
    (h) => minutesBetween(start, h) < length && Math.abs(x(h) - x(clearance)) > 7,
  );

  return (
    <div className="relative">
      <div aria-hidden className={`${COLUMNS} pointer-events-none absolute inset-0`}>
        <div className="relative col-start-2 overflow-hidden">
          <div className="absolute inset-y-0 left-0 bg-ink/4" style={{ width: `${x(now)}%` }} />
          <div className="absolute inset-y-0 right-0 bg-ink/4" style={{ left: `${x(clearance)}%` }} />
          {hours.map((h) => (
            <div key={h} className="absolute top-8 bottom-0 w-px bg-line" style={{ left: `${x(h)}%` }} />
          ))}
          <div className="hazard absolute top-14 bottom-0" style={box(exit, clearance)} />
          <div className="absolute top-9 bottom-0 w-0.5 bg-ink" style={{ left: `${x(now)}%` }} />
        </div>
      </div>
      <div className={`${COLUMNS} relative border-b border-line`}>
        <div className="num relative col-start-2 h-14 text-sm text-soft">
          <span
            className={`absolute bottom-0 rounded-t-tag bg-ink px-2 text-xs leading-5 whitespace-nowrap text-white ${x(now) > 70 ? "-translate-x-full" : ""}`}
            style={{ left: `${x(now)}%` }}
          >
            Now {time(now)}
          </span>
          {hours.map((h) => (
            <span key={h} className="absolute top-2 -translate-x-1/2" style={{ left: `${x(h)}%` }}>
              {time(h)}
            </span>
          ))}
          <span className="absolute top-2 -translate-x-1/2 font-medium text-ink" style={{ left: `${x(clearance)}%` }}>
            {time(clearance)}
          </span>
        </div>
      </div>
      {trips.map((trip) => (
        <Row key={trip.id} trip={trip} onOpen={onOpen}>
          <span
            className={`absolute top-1/2 h-2 -translate-y-1/2 border-y ${trip.ended ? "border-step-1 bg-step-1" : "border-ink/30 bg-tape"}`}
            style={box(trip.load[1], trip.unload[0])}
          />
          {[trip.load, trip.unload].map(([from, to]) => (
            <span
              key={from}
              className={`absolute top-1/2 h-5 -translate-y-1/2 rounded-tag ${trip.ended ? "hatch" : "bg-ink"}`}
              style={box(from, to)}
            />
          ))}
          {trip.confirmed.map((at) => (
            <span
              key={at}
              className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rotate-45 bg-good ring-2 ring-white"
              style={{ left: `${x(at)}%` }}
            />
          ))}
        </Row>
      ))}
    </div>
  );
}

function Row({ trip, onOpen, children }: { trip: Trip; onOpen?: (id: string) => void; children: ReactNode }) {
  const shape = `${COLUMNS} relative w-full border-b border-line text-left last:border-b-0`;
  const content = (
    <>
      <span className="min-w-0 py-2 pr-2 pl-4">
        <span className="flex items-center gap-2 font-medium">
          <LotTag code={trip.lot} small off={trip.ended} />
          <span className={trip.ended ? "text-soft" : ""}>to {trip.need}</span>
        </span>
        <span className="block text-sm text-soft">
          {trip.offer}, {trip.state.toLowerCase()}
        </span>
      </span>
      <span className="relative block min-h-14">{children}</span>
    </>
  );
  if (!onOpen) return <div className={shape}>{content}</div>;
  return (
    <button
      type="button"
      title={trip.summary}
      aria-label={`${trip.summary} Open the lot.`}
      onClick={() => onOpen(trip.id)}
      className={`${shape} transition-colors hover:bg-ink/4`}
    >
      {content}
    </button>
  );
}

/** What the marks in the chart mean. */
export function TripKey({ evening, time }: { evening: Evening; time: (iso: string) => string }) {
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-soft">
      <Key mark={<span className="h-3 w-5 rounded-[2px] bg-ink" />}>Loading and unloading</Key>
      <Key mark={<span className="h-2 w-5 border-y border-ink/30 bg-tape" />}>On the road</Key>
      <Key mark={<span className="size-2.5 rotate-45 bg-good" />}>Confirmed by both people</Key>
      <Key mark={<span className="hatch h-3 w-5 rounded-[2px]" />}>Not going ahead</Key>
      <Key mark={<span className="hazard h-3 w-5 rounded-[2px]" />}>
        Last safe exit {time(evening.exit)} to clearance {time(evening.clearance)}
      </Key>
    </ul>
  );
}

function Key({ mark, children }: { mark: ReactNode; children: ReactNode }) {
  return (
    <li className="flex items-center gap-2">
      {mark}
      <span>{children}</span>
    </li>
  );
}
