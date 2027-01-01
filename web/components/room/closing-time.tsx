"use client";

import { CircleCheck, CircleX, Minus, Pencil, Plus, Route } from "lucide-react";
import { useEffect, useState } from "react";
import { call, type DeadlineTrip } from "@/lib/api";
import { clock } from "@/lib/format";
import { useRoom } from "@/lib/room";
import { useOpen } from "@/lib/use-open";
import { useOperation, useWrite } from "@/lib/use-operation";
import { Button, ICON, Problem } from "../ui";

const STEP = 15 * 60_000;

/** A venue may want its floor back at another time during the evening. Shows first what that would do to every trip. */
export function ClosingTime() {
  const { snap } = useOperation();
  const { play } = useRoom();
  const { open, setOpen, box } = useOpen();
  const { operation: op } = snap;
  const can = op.state === "ACTIVE" || op.state === "PAUSED";
  return (
    <div ref={box} className="relative">
      <button
        type="button"
        disabled={!can || play.on}
        aria-expanded={open}
        aria-label={`Last safe exit ${clock(op.latest_egress, op.timezone)}. The venue changes the closing time`}
        onClick={() => setOpen(!open)}
        className="group flex items-center gap-2 rounded-control enabled:hover:underline enabled:hover:decoration-edge enabled:hover:underline-offset-4"
      >
        {clock(op.latest_egress, op.timezone)}
        {can && !play.on && <Pencil size={14} aria-hidden className="text-muted group-hover:text-ink" />}
      </button>
      {open && can && (
        <div className="enter absolute top-11 right-0 z-30 w-[336px] max-w-[88vw] rounded-card border border-line bg-card p-4 font-sans text-[15px] leading-[22px] font-normal whitespace-normal text-ink shadow-[0_8px_32px_rgb(25_27_28/0.18)] sm:max-lg:right-auto sm:max-lg:left-0">
          <Panel close={() => setOpen(false)} />
        </div>
      )}
    </div>
  );
}

function Panel({ close }: { close: () => void }) {
  const { snap, session } = useOperation();
  const { operation: op, policy } = snap;
  const { send, busy, error } = useWrite();
  const old = Date.parse(op.clearance_deadline);
  const soonest = Date.parse(op.now) + (policy?.clearance_buffer_minutes ?? 0) * 60_000;
  const [to, setTo] = useState(Math.max(old - 2 * STEP, Math.ceil((soonest + 1) / STEP) * STEP));
  const [trips, setTrips] = useState<DeadlineTrip[] | null>(null);
  const target = new Date(to).toISOString();
  const path = `/operations/${op.id}/deadline`;
  useEffect(() => {
    let gone = false;
    const timer = setTimeout(() => {
      call<DeadlineTrip[]>(session.token, `${path}?to=${encodeURIComponent(target)}`)
        .then((found) => !gone && setTrips(found))
        .catch(() => undefined);
    }, 120);
    return () => {
      gone = true;
      clearTimeout(timer);
    };
  }, [session.token, path, target, snap.tag]);
  const time = (iso: string) => clock(iso, op.timezone);
  return (
    <div className="num">
      <h2 className="font-semibold">The venue wants the floor back at</h2>
      <div className="mt-2 flex items-center justify-between">
        <Step label="15 minutes earlier" disabled={to - STEP <= soonest} onClick={() => setTo(to - STEP)}>
          <Minus {...ICON} />
        </Step>
        <output className="font-sign text-[44px] leading-[44px] font-bold">{time(target)}</output>
        <Step label="15 minutes later" disabled={to + STEP > old + 8 * STEP} onClick={() => setTo(to + STEP)}>
          <Plus {...ICON} />
        </Step>
      </div>
      <p className="mt-2 text-sm text-soft">
        Until now {time(op.clearance_deadline)}. The last load has to be out {policy?.clearance_buffer_minutes} minutes before.
      </p>
      <ul aria-live="polite" className="mt-3 divide-y divide-line border-y border-line">
        {trips?.length === 0 && <li className="py-2 text-soft">Nothing is booked yet, so nothing has to move</li>}
        {trips?.map((t) => {
          const Icon = t.fits ? CircleCheck : t.instead ? Route : CircleX;
          return (
            <li key={t.lot} className="flex gap-2.5 py-2">
              <Icon {...ICON} className={`mt-[3px] shrink-0 ${t.fits ? "text-good" : t.instead ? "text-warn" : "text-bad"}`} />
              <span>
                Lot {t.lot} to {t.destination}
                <span className="block text-sm text-soft">
                  {t.fits
                    ? `Stays, loaded by ${time(t.pickup_end)}`
                    : t.instead
                      ? `Too late. The agent would offer ${t.instead}.`
                      : `Too late, loaded at ${time(t.pickup_end)}. No other way is known, so a person is told at once.`}
                </span>
              </span>
            </li>
          );
        })}
      </ul>
      <Button look="primary" className="mt-3 w-full" busy={busy} disabled={to === old} onClick={async () => (await send(path, { to: target })) && close()}>
        Close at {time(target)}
      </Button>
      <Problem error={error} />
    </div>
  );
}

function Step({ label, disabled, onClick, children }: { label: string; disabled: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-label={label}
      disabled={disabled}
      onClick={onClick}
      className="flex size-10 items-center justify-center rounded-control border border-ink/20 transition-colors enabled:hover:bg-wash disabled:text-muted"
    >
      {children}
    </button>
  );
}
