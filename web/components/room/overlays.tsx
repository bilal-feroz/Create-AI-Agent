"use client";

import { Check, MessageSquareText, Truck, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import type { Message } from "@/lib/api";
import { clock, kg, minutesBetween } from "@/lib/format";
import { useRoom } from "@/lib/room";
import { useOperation } from "@/lib/use-operation";
import { ICON } from "../ui";

const EASE = [0.22, 1, 0.36, 1] as const;

/** What someone just wrote, in their own words. */
export function Said({ messages }: { messages: Message[] }) {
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
    const timer = setTimeout(() => setNow(null), 6500);
    return () => clearTimeout(timer);
    // Runs when a new message arrives.
  }, [last?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <AnimatePresence>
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
