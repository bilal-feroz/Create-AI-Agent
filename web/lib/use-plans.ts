"use client";

import { useEffect, useRef, useState } from "react";
import { call, type Candidate, type Event, type Plan } from "./api";
import { useOperation } from "./use-operation";

export type Looked = { plan: Plan; rows: Candidate[] };

/** Every plan with all options it compared. A finished plan never changes, so each is loaded once. */
export function usePlans(events: Event[]): Looked[] {
  const { session } = useOperation();
  const [plans, setPlans] = useState<Looked[]>([]);
  const known = useRef(new Map<string, Looked>());
  const made = events.filter((e) => e.type === "PLAN_COMPUTED").length;
  useEffect(() => {
    let stopped = false;
    async function load() {
      const all = made ? await call<Plan[]>(session.token, `/operations/${session.operation_id}/plans`) : [];
      await Promise.all(
        all
          .filter((p) => !known.current.has(p.id))
          .map(async (plan) => {
            const rows = await call<Candidate[]>(session.token, `/plans/${plan.id}/candidates`);
            known.current.set(plan.id, { plan, rows });
          }),
      );
      if (!stopped) setPlans(all.flatMap((p) => known.current.get(p.id) ?? []));
    }
    load().catch(() => undefined);
    return () => {
      stopped = true;
    };
  }, [session, made]);
  return plans;
}

/** One line per need and reason why an option was not taken. */
export function rejected(rows: Candidate[]): [string, string][] {
  const lines = new Map<string, string>();
  for (const r of rows) {
    if (r.selected) continue;
    if (r.feasible && r.note) lines.set(`${r.lot}-${r.need}-${r.slot}`, `Need ${r.need} by ${r.slot}: ${r.note}`);
    for (const f of r.findings) {
      const key = `${r.lot}-${r.need}-${f.code}`;
      if (!lines.has(key)) lines.set(key, `${r.need ? `Need ${r.need}` : "All needs"}${r.slot ? ` by ${r.slot}` : ""}: ${f.message}`);
    }
  }
  return [...lines.entries()];
}
