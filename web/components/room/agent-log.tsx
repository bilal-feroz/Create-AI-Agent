"use client";

import { ChevronRight, CircleCheck, Timer, TriangleAlert, User, Waypoints, type LucideIcon } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useMemo } from "react";
import { clock, word } from "@/lib/format";
import { logOf, type Entry } from "@/lib/log";
import { useRoom } from "@/lib/room";
import { useOperation } from "@/lib/use-operation";
import { rejected } from "@/lib/use-plans";
import { CaseCard } from "../case-card";
import { ICON } from "../ui";

const LOOK: Record<Entry["kind"], [LucideIcon, string]> = {
  agent: [Waypoints, "text-ink"],
  good: [CircleCheck, "text-good"],
  bad: [TriangleAlert, "text-bad"],
  person: [User, "text-soft"],
  time: [Timer, "text-soft"],
};

/** What the agent did and why, newest first. Every line opens to the records behind it. */
export function AgentLog() {
  const { snap } = useOperation();
  const { events, setTab } = useRoom();
  const entries = useMemo(() => logOf(events, snap), [events, snap]);
  const cases = snap.cases.filter((c) => c.state === "OPEN");
  return (
    <section aria-label="Agent log" className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-card border border-line bg-card max-lg:max-h-[560px]">
      <div className="flex shrink-0 items-center justify-between border-b border-line py-1.5 pr-2 pl-4">
        <h2 className="font-semibold">Agent log</h2>
        <button type="button" onClick={() => setTab("History")} className="rounded-control px-2 py-1 text-sm text-soft hover:bg-wash hover:text-ink">
          Full history
        </button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto" tabIndex={0} aria-label="Agent log entries" role="region">
        {cases.length > 0 && (
          <details className="group border-b border-line bg-amber/45">
            <summary className="flex cursor-pointer list-none items-center gap-2.5 px-4 py-2.5 font-medium">
              <TriangleAlert {...ICON} className="shrink-0 text-warn" />
              {cases.length === 1 ? "1 thing needs a person" : `${cases.length} things need a person`}
              <ChevronRight {...ICON} className="ml-auto text-soft transition-transform group-open:rotate-90" />
            </summary>
            <div className="space-y-2 bg-card p-3">
              {cases.map((c) => (
                <CaseCard key={c.id} item={c} />
              ))}
            </div>
          </details>
        )}
        {entries.length === 0 && <p className="px-4 py-3 text-soft">Nothing yet. Every decision will be listed here with its reasons.</p>}
        <ul>
          <AnimatePresence initial={false}>
            {entries.map((e) => (
              <motion.li
                key={e.id}
                layout="position"
                initial={{ opacity: 0, y: -10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
                className="border-b border-line last:border-b-0"
              >
                <Line entry={e} />
              </motion.li>
            ))}
          </AnimatePresence>
        </ul>
      </div>
    </section>
  );
}

function Line({ entry: e }: { entry: Entry }) {
  const { snap } = useOperation();
  const { plans, pick, openLot } = useRoom();
  const [Icon, tone] = LOOK[e.kind];
  const first = e.events[0]!;
  const plan = first.type === "PLAN_COMPUTED" ? plans.find((p) => p.plan.id === first.entity_id) : undefined;
  const found = plan?.rows.filter((r) => r.feasible).length ?? 0;
  const note = plan ? `Compared ${plan.rows.length} options, ${found} ${found === 1 ? "was" : "were"} possible` : e.note;
  const others = plan ? rejected(plan.rows) : [];
  const zone = snap.operation.timezone;
  return (
    <details className="group">
      <summary
        className="grid cursor-pointer list-none grid-cols-[44px_20px_minmax(0,1fr)_16px] items-start gap-x-1.5 py-2 pr-3 pl-4 transition-colors hover:bg-wash"
        onClick={() => e.lotId && pick(e.lotId)}
      >
        <span className="font-mono text-xs leading-[22px] text-soft">{clock(e.at, zone)}</span>
        <Icon {...ICON} className={`mt-[3px] ${tone}`} />
        <span className="min-w-0">
          <span className={`block ${e.kind === "bad" || e.kind === "good" ? "font-medium" : ""}`}>{e.title}</span>
          {note && <span className="num block text-sm text-soft">{note}</span>}
        </span>
        <ChevronRight size={14} aria-hidden className="mt-1 text-muted transition-transform group-open:rotate-90" />
      </summary>
      <div className="space-y-2 pr-4 pb-3 pl-[86px] text-sm">
        {others.length > 0 && (
          <div>
            <p className="font-medium">Not taken</p>
            <ul className="list-disc pl-4 marker:text-muted">
              {others.slice(0, 6).map(([key, text]) => (
                <li key={key}>{text}</li>
              ))}
              {others.length > 6 && <li className="text-soft">{others.length - 6} more in the details of each lot</li>}
            </ul>
          </div>
        )}
        <ul className="text-soft">
          {e.events.map((x) => (
            <li key={x.id}>
              {x.summary}
              {x.actor && <span> ({word(x.actor_kind).toLowerCase()}, {x.actor})</span>} <span className="font-mono text-xs">#{x.seq}</span>
            </li>
          ))}
        </ul>
        {e.lotId && (
          <button type="button" onClick={() => openLot(e.lotId!)} className="font-medium underline decoration-edge underline-offset-4 hover:decoration-ink">
            Everything about this lot
          </button>
        )}
      </div>
    </details>
  );
}
