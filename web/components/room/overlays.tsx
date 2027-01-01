"use client";

import { Check, MessageCircleQuestion, MessageSquareText, Truck, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { Message } from "@/lib/api";
import { decisionOf, type Decision } from "@/lib/decision";
import { aed, clock, kg, minutesBetween } from "@/lib/format";
import { useRoom } from "@/lib/room";
import { useOperation } from "@/lib/use-operation";
import { Button, ICON } from "../ui";

const EASE = [0.22, 1, 0.36, 1] as const;

/** First what someone wrote, then what the agent made of it. */
export function Talk() {
  const { snap } = useOperation();
  const { plans } = useRoom();
  const decision = useMemo(() => decisionOf(snap, plans), [snap, plans]);
  const [hidden, hide] = useState<string | null>(null);
  const [reading, setReading] = useState(false);
  const key = decision && `${decision.gone.id}-${decision.next?.id ?? decision.ask?.id}`;
  return (
    <>
      <Said messages={snap.messages} short={decision !== null} onShow={setReading} />
      <AnimatePresence>
        {decision && !reading && hidden !== key && <Decided key={decision.gone.id} decision={decision} onClose={() => hide(key)} />}
      </AnimatePresence>
    </>
  );
}

/** How many ways out there were, which one the agent took, and what was wrong with the others. */
function Decided({ decision: d, onClose }: { decision: Decision; onClose: () => void }) {
  const { snap } = useOperation();
  const time = (iso: string) => clock(iso, snap.operation.timezone);
  const { next, ask, gone } = d;
  const more = next && (next.landed_cost_fils ?? 0) - (gone.landed_cost_fils ?? 0);
  const change = ask?.changes[0];
  return (
    <motion.section
      aria-label="What the agent decided"
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -8 }}
      transition={{ duration: 0.3, ease: EASE }}
      className="num pointer-events-auto w-[min(600px,96%)] rounded-card border border-line bg-card px-4 py-3 text-ink shadow-[0_8px_28px_rgb(25_27_28/0.22)]"
    >
      <div className="flex items-start gap-3">
        <p className="min-w-0 flex-1 truncate text-sm text-soft">
          {gone.code} to {gone.destination} fell through{d.said && `: ${d.said}`}
        </p>
        <button type="button" aria-label="Hide this decision" className="-m-2 p-2 text-soft hover:text-ink" onClick={onClose}>
          <X {...ICON} />
        </button>
      </div>
      <div className="mt-1 grid grid-cols-[auto_auto_minmax(0,1fr)] gap-x-4">
        <Count n={d.compared}>compared</Count>
        <Count n={d.possible} tone={d.possible ? "text-good" : "text-bad"}>
          possible
        </Count>
        <div className="border-l border-line pl-4">
          {next ? (
            <>
              <p className="font-semibold">{next.destination === gone.destination ? `${next.destination} again, with ${next.vehicle}` : `${next.destination} instead`}</p>
              <p className="text-sm text-soft">
                {more ? `${aed(Math.abs(more))} ${more > 0 ? "more" : "less"}` : "Same cost"}. Loads at {time(next.pickup_start)}, arrives by {time(next.delivery_end)}.{" "}
                {ask?.state === "AGREED" ? `${ask.to} agreed to ${change?.after}.` : "Everyone has to answer again."}
              </p>
            </>
          ) : ask?.state === "OPEN" && change ? (
            <>
              <p className="flex gap-2 font-semibold">
                <MessageCircleQuestion {...ICON} className="mt-[3px] shrink-0" />
                The agent asks {ask.to}
              </p>
              <p className="text-sm text-soft">
                {change.label} {change.after} instead of {change.before}. With a yes, {kg(ask.mass_g)} still leave. {ask.obstacle}.
              </p>
            </>
          ) : (
            <>
              <p className="font-semibold">No way out was found, so a person has to step in</p>
              {ask && <p className="text-sm text-soft">{ask.to} {ask.state === "REFUSED" ? "said no" : "did not agree"} to a small change.</p>}
            </>
          )}
        </div>
      </div>
      {d.others.length > 0 && (
        <ul aria-label="Not taken" className="mt-2 border-t border-line pt-2 text-sm text-soft">
          {d.others.slice(0, 3).map((text) => (
            <li key={text} className="flex gap-2">
              <X size={14} aria-hidden className="mt-1 shrink-0 text-bad" />
              <span className="truncate">{text}</span>
            </li>
          ))}
          {d.others.length > 3 && <li className="pl-[22px]">{d.others.length - 3} more in the agent log</li>}
        </ul>
      )}
    </motion.section>
  );
}

function Count({ n, tone = "", children }: { n: number; tone?: string; children: ReactNode }) {
  return (
    <p className="text-center">
      <span className={`block font-sign text-[40px] leading-[38px] font-bold ${tone}`}>{n}</span>
      <span className="text-sm text-soft">{children}</span>
    </p>
  );
}

/** The one thing in the film that only a person may decide. It waits until someone does. */
export function Approval() {
  const { snap } = useOperation();
  const { play } = useRoom();
  const offer = play.approval;
  return (
    <AnimatePresence>
      {offer && (
        <motion.section
          aria-label="Your decision"
          initial={{ opacity: 0, scale: 0.97 }}
          animate={{ opacity: 1, scale: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.25, ease: EASE }}
          className="num absolute top-1/2 left-1/2 z-50 w-[min(460px,92%)] -translate-x-1/2 -translate-y-1/2 rounded-card border-2 border-ink bg-card p-5 text-ink shadow-[0_12px_40px_rgb(25_27_28/0.3)]"
        >
          <h3 className="font-sign text-[28px] leading-8 font-bold">This one is yours to decide</h3>
          <p className="mt-2">
            Lot {offer.lot} to {offer.destination} costs {aed(offer.landed_cost_fils ?? 0)}. The agent may spend {aed(snap.policy?.auto_authority_fils ?? 0)} on a trip by
            itself, so it stops here until a person says yes.
          </p>
          <div className="mt-4 flex flex-wrap gap-3">
            <Button look="primary" onClick={() => play.decide(true)}>
              Approve {aed(offer.landed_cost_fils ?? 0)}
            </Button>
            <Button onClick={() => play.decide(false)}>Refuse it</Button>
          </div>
        </motion.section>
      )}
    </AnimatePresence>
  );
}

/** What someone just wrote, in their own words. `short` when something else waits to be shown. */
function Said({ messages, short, onShow }: { messages: Message[]; short: boolean; onShow: (showing: boolean) => void }) {
  const seen = useRef<Set<string> | null>(null);
  const [now, setNow] = useState<Message | null>(null);
  const written = messages.filter((m) => m.reply_to_id && m.sender);
  const last = written.at(-1);
  useEffect(() => {
    const first = seen.current === null;
    const known = (seen.current ??= new Set());
    const fresh = written.filter((m) => !known.has(m.id)).at(-1);
    for (const m of written) known.add(m.id);
    if (first || !fresh) return;
    setNow(fresh);
    // Runs when a new message arrives.
  }, [last?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    onShow(now !== null);
    if (!now) return;
    const timer = setTimeout(() => setNow(null), short ? 2600 : 6500);
    return () => clearTimeout(timer);
  }, [now, short, onShow]);
  return (
    <AnimatePresence mode="wait">
      {now && (
        <motion.figure
          key={now.id}
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -8 }}
          transition={{ duration: 0.3, ease: EASE }}
          className="pointer-events-auto flex max-w-[min(460px,92%)] gap-3 rounded-card border border-line bg-card px-4 py-3 text-ink shadow-[0_8px_28px_rgb(25_27_28/0.22)]"
        >
          <MessageSquareText {...ICON} className="mt-0.5 shrink-0 text-bad" />
          <div>
            <figcaption className="font-semibold">{now.sender} writes</figcaption>
            <blockquote>{now.body}</blockquote>
          </div>
          <button type="button" aria-label="Hide this message" className="-m-2 self-start p-2 text-soft hover:text-ink" onClick={() => setNow(null)}>
            <X {...ICON} />
          </button>
        </motion.figure>
      )}
    </AnimatePresence>
  );
}

/** Trucks that have left, and where their load is now. */
export function OnTheRoad() {
  const { snap } = useOperation();
  const { pick } = useRoom();
  const { operation: op, shipments } = snap;
  const gone = shipments.filter((s) => s.picked_up_at).sort((a, b) => a.delivery_end.localeCompare(b.delivery_end));
  return (
    <ul aria-label="On the road" className="absolute bottom-4 left-4 z-40 flex flex-col gap-1.5 text-ink empty:hidden">
      <AnimatePresence initial={false}>
        {gone.slice(-4).map((s) => {
          const from = s.picked_up_at!;
          const way = Math.min(1, Math.max(0.04, minutesBetween(from, op.now) / Math.max(1, minutesBetween(from, s.delivery_end))));
          const done = Boolean(s.received_at);
          return (
            <motion.li key={s.id} layout initial={{ opacity: 0, x: -16 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: 0.35, ease: EASE }}>
              <button
                type="button"
                onClick={() => pick(s.lot_id)}
                className="grid w-[248px] grid-cols-[20px_minmax(0,1fr)_auto] items-center gap-x-2 rounded-control border border-line bg-card px-2.5 py-1.5 text-left text-sm transition-colors hover:bg-wash"
              >
                {done ? <Check size={16} strokeWidth={2.5} aria-hidden className="text-good" /> : <Truck {...ICON} />}
                <span className="truncate font-medium">{done ? `${s.lot} at ${s.destination}` : `${s.vehicle} to ${s.destination}`}</span>
                <span className={`num ${done ? "font-semibold text-good" : "text-soft"}`}>{done ? kg(s.mass_g) : clock(s.delivery_end, op.timezone)}</span>
                {!done && (
                  <span aria-hidden className="col-span-3 mt-1 h-1 overflow-hidden rounded-full bg-wash">
                    <span className="block h-full origin-left bg-tape transition-transform duration-900" style={{ transform: `scaleX(${way})` }} />
                  </span>
                )}
              </button>
            </motion.li>
          );
        })}
      </AnimatePresence>
    </ul>
  );
}
