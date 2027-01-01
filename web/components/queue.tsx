"use client";

import { TriangleAlert, Waypoints } from "lucide-react";
import { useState } from "react";
import type { Case, Event, Snapshot } from "@/lib/api";
import { untilText, word } from "@/lib/format";
import { useOperation, useWrite } from "@/lib/use-operation";
import { useZoneClock } from "./screen";
import { Button, Card, Disclosure, Empty, Field, ICON, inputStyle, Problem, Section, State } from "./ui";

const OUTCOMES = {
  RETURNED_TO_SUPPLIER: "Returned to the supplier",
  STORED: "Put into storage",
  SENT_TO_RECYCLING: "Sent to recycling",
  DISPOSED: "Disposed of as waste",
  OTHER: "Other",
};

/** Things the agent cannot or may not settle by itself. */
export function Queue() {
  const { snap } = useOperation();
  const open = snap.cases.filter((c) => c.state === "OPEN");
  const done = snap.cases.filter((c) => c.state !== "OPEN");
  return (
    <Section title="Needs a person" note={open.length ? "The agent stopped here on purpose" : undefined}>
      {open.length === 0 ? (
        <Empty>{quiet(snap)}</Empty>
      ) : (
        <div className="space-y-4">
          {open.map((c) => (
            <CaseCard key={c.id} item={c} />
          ))}
        </div>
      )}
      {done.length > 0 && (
        <Disclosure title={`Settled (${done.length})`} className="mt-2">
          <ul className="space-y-3">
            {done.map((c) => (
              <li key={c.id}>
                <State code="RESOLVED" label={c.summary} />
                <span className="block pl-6 text-soft">{c.resolution}</span>
              </li>
            ))}
          </ul>
        </Disclosure>
      )}
    </Section>
  );
}

function quiet({ operation: op, system }: Snapshot): string {
  if (op.state === "DRAFT") return "Nothing yet. The agent has not started.";
  if (!system.worker_alive) return "Nothing is waiting for you, but the agent process is down.";
  if (op.state === "ACTIVE") return "Nothing needs you. The agent is handling the rest.";
  return "Nothing needs you.";
}

function CaseCard({ item }: { item: Case }) {
  const { snap } = useOperation();
  const { send, busy, error } = useWrite();
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  const [outcome, setOutcome] = useState("");
  const time = useZoneClock();
  const role = snap.viewer.role;
  const review = item.type === "COST_REVIEW";
  const mine = !review && (role === "coordinator" || item.assigned_role === role);
  return (
    <Card>
      <h3 className="flex gap-2 font-medium">
        <TriangleAlert {...ICON} className="mt-[3px] shrink-0 text-bad" />
        {item.summary}
      </h3>
      <p className="mt-1">{item.suggestion}</p>
      <p className="num mt-2 text-sm text-soft">
        For the {item.assigned_role}. Opened {time(item.opened_at)}
        {item.due_at && `, due ${time(item.due_at)}, ${untilText(snap.operation.now, item.due_at, "overdue")}`}.{" "}
        <span title={item.reasons.join(", ") || item.type}>{(item.reasons.length ? item.reasons : [item.type]).map(word).join(", ")}</span>
      </p>
      {review && role !== "reviewer" && <p className="mt-3 text-soft">Only the reviewer can approve this cost.</p>}
      {mine && !open && (
        <Button className="mt-4" onClick={() => setOpen(true)}>
          Settle this
        </Button>
      )}
      {open && (
        <form
          className="mt-4 space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            void send(`/exceptions/${item.id}/resolve`, { note, disposition: outcome || null });
          }}
        >
          {item.needs_disposition && (
            <Field label={`What happened to lot ${item.lot ?? ""}?`}>
              <select className={inputStyle} required value={outcome} onChange={(e) => setOutcome(e.target.value)}>
                <option value="">Choose</option>
                {Object.entries(OUTCOMES).map(([code, label]) => (
                  <option key={code} value={code}>
                    {label}
                  </option>
                ))}
              </select>
            </Field>
          )}
          <Field label="Note for the record">
            <input className={inputStyle} required maxLength={200} value={note} onChange={(e) => setNote(e.target.value)} />
          </Field>
          <div className="flex gap-3">
            <Button type="submit" look="primary" busy={busy}>
              Record it
            </Button>
            <Button onClick={() => setOpen(false)}>Close</Button>
          </div>
        </form>
      )}
      <Problem error={error} />
    </Card>
  );
}

/** Pause, resume and ask for a new plan. */
export function Controls({ latest }: { latest?: Event }) {
  const { session, snap } = useOperation();
  const { send, busy, error } = useWrite();
  const [pausing, setPausing] = useState(false);
  const [reason, setReason] = useState("");
  const { state } = snap.operation;
  const base = `/operations/${session.operation_id}`;
  return (
    <div className="mb-8">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        {(state === "DRAFT" || state === "PAUSED") && (
          <Button look="primary" busy={busy} onClick={() => void send(`${base}/activate`)}>
            {state === "DRAFT" ? "Start the agent" : "Resume the agent"}
          </Button>
        )}
        {state === "ACTIVE" && !pausing && (
          <>
            <Button busy={busy} onClick={() => void send(`${base}/plan`)}>
              Plan again now
            </Button>
            <Button onClick={() => setPausing(true)}>Pause the agent</Button>
          </>
        )}
        <p className="text-soft">
          {state === "DRAFT" && "It looks for matches, sends offers and books them once everyone accepts"}
          {state === "ACTIVE" && !latest && "The agent replans by itself whenever something changes"}
          {state === "PAUSED" && "No new offers or bookings. Handovers already booked can still be confirmed."}
          {state === "CLEARANCE_CLOSED" && `${word(state)}. No new offers or bookings.`}
        </p>
      </div>
      {state === "ACTIVE" && latest && (
        <p key={latest.id} role="status" aria-label="Latest from the agent" className="enter mt-4 flex gap-3 rounded-control bg-sign px-4 py-3 text-white">
          <Waypoints {...ICON} className="mt-[3px] shrink-0 text-tape" />
          <span className="min-w-0">{latest.summary}</span>
        </p>
      )}
      {pausing && (
        <form
          className="mt-4 flex max-w-lg flex-wrap items-end gap-3"
          onSubmit={async (e) => {
            e.preventDefault();
            if (await send(`${base}/pause`, { reason })) setPausing(false);
          }}
        >
          <div className="min-w-56 flex-1">
            <Field label="Why pause?">
              <input className={inputStyle} required autoFocus maxLength={200} value={reason} onChange={(e) => setReason(e.target.value)} />
            </Field>
          </div>
          <Button type="submit" busy={busy}>
            Pause
          </Button>
          <Button onClick={() => setPausing(false)}>Go back</Button>
        </form>
      )}
      <Problem error={error} />
    </div>
  );
}
