"use client";

import { Clock, FastForward } from "lucide-react";
import type { ReactNode } from "react";
import { clock, kg, minutesBetween, span } from "@/lib/format";
import { LIVE } from "@/lib/twin";
import { useRoom } from "@/lib/room";
import { useOperation, useWrite } from "@/lib/use-operation";
import { ICON } from "../ui";
import { ClosingTime } from "./closing-time";
import { Rolling } from "./rolling";

/** The figures of the evening in one line, and how much time is left. */
export function Strip() {
  const { snap } = useOperation();
  const { operation: op, metrics } = snap;
  const sum = (...keys: string[]) => metrics?.buckets.filter((b) => keys.includes(b.key)).reduce((n, b) => n + b.mass_g, 0) ?? 0;
  const zone = op.timezone;
  return (
    <section
      aria-label="Key figures"
      className="grid shrink-0 grid-cols-3 gap-y-3 rounded-card border border-line bg-card py-3 sm:grid-cols-6 lg:h-[72px] lg:grid-cols-[repeat(6,minmax(0,1fr))_minmax(280px,2.2fr)] lg:items-center lg:py-0"
    >
      <Figure label="Scenario time">
        <span className="flex items-center gap-2">
          <Rolling value={Date.parse(op.now)} show={(n) => clock(new Date(n).toISOString(), zone)} />
          <Ahead />
        </span>
      </Figure>
      <Figure label="Awaiting answers">
        <Rolling value={sum("held")} show={kg0} />
      </Figure>
      <Figure label="Booked" title="Booked and not yet received, including what is on the road">
        <Rolling value={sum("committed", "in_custody", "receipt_pending")} show={kg0} />
      </Figure>
      <Figure label="Received" good={sum("verified") > 0} title="Both sides confirmed the delivery">
        <Rolling value={sum("verified")} show={kg0} />
      </Figure>
      <Figure label="Unmatched">
        <Rolling value={sum("available", "unplaced", "exception")} show={kg0} />
      </Figure>
      <Figure label="Last safe exit" icon={<Clock {...ICON} />}>
        <ClosingTime />
      </Figure>
      <Countdown />
    </section>
  );
}

/** The scenario clock only moves when someone moves it. */
function Ahead() {
  const { snap } = useOperation();
  const { play } = useRoom();
  const { send, busy } = useWrite();
  const { operation: op, system } = snap;
  if (!op.next_due || op.state !== "ACTIVE" || op.clock_mode !== "simulated" || system.app_mode !== "demo" || play.on) return null;
  const label = `Go to ${clock(op.next_due.at, op.timezone)}: ${op.next_due.label}`;
  return (
    <button
      type="button"
      aria-label={`Move the clock. ${label}`}
      title={label}
      disabled={busy}
      onClick={() => void send("/demo/clock/advance", { operation_id: op.id, to_next_due: true })}
      className="rounded-control p-1 text-muted transition-colors enabled:hover:bg-wash enabled:hover:text-ink"
    >
      <FastForward size={16} aria-hidden />
    </button>
  );
}

/** The times alone, for people who only see their own part. */
export function Times() {
  const { operation: op } = useOperation().snap;
  return (
    <section aria-label="Times" className="grid grid-cols-3 gap-y-3 rounded-card border border-line bg-card py-3 lg:h-[72px] lg:grid-cols-[repeat(3,200px)_minmax(0,1fr)] lg:items-center lg:py-0">
      <Figure label={op.clock_mode === "simulated" ? "Scenario time" : "Time now"}>
        <Rolling value={Date.parse(op.now)} show={(n) => clock(new Date(n).toISOString(), op.timezone)} />
      </Figure>
      <Figure label="Last safe exit">{clock(op.latest_egress, op.timezone)}</Figure>
      <Figure label="Clearance">{clock(op.clearance_deadline, op.timezone)}</Figure>
      <Countdown />
    </section>
  );
}

const kg0 = (grams: number) => kg(Math.round(grams / 1000) * 1000);

function Figure({ label, title, icon, good, children }: { label: string; title?: string; icon?: ReactNode; good?: boolean; children: ReactNode }) {
  return (
    <div title={title} className="border-l border-line px-3 first:border-l-0 sm:px-4 max-sm:[&:nth-child(4)]:border-l-0 lg:px-5">
      <div className="flex items-center gap-1.5 text-sm whitespace-nowrap text-soft max-sm:text-xs">
        {icon && <span className="max-sm:hidden">{icon}</span>}
        {label}
      </div>
      <div className={`num font-sign text-[30px] leading-8 font-bold whitespace-nowrap ${good ? "text-good" : ""}`}>{children}</div>
    </div>
  );
}

/** Time that is gone is grey, time that is left is yellow, and nothing may leave in the striped part. */
function Countdown() {
  const { snap } = useOperation();
  const { operation: op, offers, shipments } = snap;
  const whole = minutesBetween(op.starts_at, op.clearance_deadline);
  const at = (iso: string) => Math.min(100, Math.max(0, (minutesBetween(op.starts_at, iso) / whole) * 100));
  const left = minutesBetween(op.now, op.latest_egress);
  const open = offers.filter((o) => LIVE.includes(o.state) && !shipments.some((s) => s.offer_id === o.id && s.picked_up_at));
  const last = open.map((o) => o.pickup_end).sort().at(-1);
  const closed = op.state !== "ACTIVE" && op.state !== "DRAFT" && op.state !== "PAUSED";
  return (
    <div className="col-span-full border-line px-4 lg:col-span-1 lg:border-l lg:px-5">
      <div className="flex items-baseline justify-between gap-3">
        <span className="num font-sign text-[24px] leading-7 font-bold whitespace-nowrap">
          {closed ? "Venue closed" : left > 0 ? `${span(left)} left` : "No more departures"}
        </span>
        <span className="num truncate text-sm text-soft">
          {closed ? `Cleared by ${clock(op.clearance_deadline, op.timezone)}` : last ? `Last truck loaded ${clock(last, op.timezone)}` : `Clearance ${clock(op.clearance_deadline, op.timezone)}`}
        </span>
      </div>
      <div aria-hidden className="relative mt-1.5 h-3 overflow-hidden rounded-[3px] bg-tape">
        <div className="hazard absolute inset-y-0 right-0" style={{ left: `${at(op.latest_egress)}%` }} />
        <div className="absolute inset-0 origin-left bg-step-1 transition-transform duration-900" style={{ transform: `scaleX(${at(op.now) / 100})` }} />
        {last && !closed && <div className="absolute inset-y-0 w-[3px] bg-ink transition-[left] duration-900" style={{ left: `${at(last)}%` }} />}
      </div>
    </div>
  );
}
