"use client";

import { useState } from "react";
import type { Case } from "@/lib/api";
import { untilText, word } from "@/lib/format";
import { useOperation, useWrite } from "@/lib/use-operation";
import { useZoneClock } from "./screen";
import { Button, Card, Empty, Field, inputStyle, Problem, Section, State } from "./ui";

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
    <Section title="Needs a person" note={open.length ? "The agent stopped here on purpose." : undefined}>
      {open.length === 0 ? (
        <Empty>Nothing needs you. The agent is handling the rest.</Empty>
      ) : (
        <div className="space-y-3">
          {open.map((c) => (
            <CaseCard key={c.id} item={c} />
          ))}
        </div>
      )}
      {done.length > 0 && (
        <details className="mt-3">
          <summary className="min-h-11 cursor-pointer py-2 font-medium">Settled ({done.length})</summary>
          <ul className="space-y-2">
            {done.map((c) => (
              <li key={c.id}>
                <State code="RESOLVED" label={c.summary} />
                <span className="block pl-5 text-soft">{c.resolution}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </Section>
  );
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
    <Card className="border-l-4 border-l-bad">
      <h3 className="font-semibold">{item.summary}</h3>
      <p>{item.suggestion}</p>
      <p className="num mt-1 text-[13.5px] text-soft">
        For the {item.assigned_role}. Opened {time(item.opened_at)}
        {item.due_at && `, due ${time(item.due_at)}, ${untilText(snap.operation.now, item.due_at, "overdue")}`}.{" "}
        <span className="font-mono">{item.reasons.join(", ") || item.type}</span>
      </p>
      {review && role !== "reviewer" && <p className="mt-2 text-soft">Only the reviewer can approve this cost.</p>}
      {mine && !open && (
        <Button className="mt-3" onClick={() => setOpen(true)}>
          Settle this
        </Button>
      )}
      {open && (
        <form
          className="mt-3 space-y-3"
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
export function Controls() {
  const { session, snap } = useOperation();
  const { send, busy, error } = useWrite();
  const [pausing, setPausing] = useState(false);
  const [reason, setReason] = useState("");
  const { state } = snap.operation;
  const base = `/operations/${session.operation_id}`;
  return (
    <div className="mb-8">
      <div className="flex flex-wrap items-center gap-3">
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
          {state === "DRAFT" && "The agent will look for matches, send offers and book them once everyone accepts."}
          {state === "ACTIVE" && "The agent replans by itself whenever something changes."}
          {state === "PAUSED" && "No new offers or bookings. Handovers already booked can still be confirmed."}
          {state === "CLEARANCE_CLOSED" && `${word(state)}. No new offers or bookings.`}
        </p>
      </div>
      {pausing && (
        <form
          className="mt-3 flex max-w-lg flex-wrap items-end gap-3"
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
