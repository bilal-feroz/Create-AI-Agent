"use client";

import { TriangleAlert } from "lucide-react";
import { useState } from "react";
import type { Case } from "@/lib/api";
import { untilText, word } from "@/lib/format";
import { useOperation, useWrite } from "@/lib/use-operation";
import { useZoneClock } from "./screen";
import { Button, Field, ICON, inputStyle, Problem } from "./ui";

const OUTCOMES = {
  RETURNED_TO_SUPPLIER: "Returned to the supplier",
  STORED: "Put into storage",
  SENT_TO_RECYCLING: "Sent to recycling",
  DISPOSED: "Disposed of as waste",
  OTHER: "Other",
};

/** Something the agent cannot or may not settle by itself. */
export function CaseCard({ item }: { item: Case }) {
  const { snap } = useOperation();
  const time = useZoneClock();
  return (
    <article aria-label={item.summary} className="rounded-control bg-amber/45 p-4">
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
      <Settle item={item} className="mt-4" />
    </article>
  );
}

/** The same in two lines, for the narrow column of the control room. */
export function CaseLine({ item }: { item: Case }) {
  const [more, setMore] = useState(false);
  return (
    <article aria-label={item.summary} className="py-2 text-sm">
      <p className={more ? "" : "line-clamp-2"}>{item.summary}</p>
      {more && <p className="mt-1 text-soft">{item.suggestion}</p>}
      <div className="mt-1.5 flex flex-wrap items-start gap-2">
        <Settle item={item} small />
        <button type="button" aria-expanded={more} onClick={() => setMore(!more)} className="min-h-8 rounded-control px-2 font-medium underline decoration-edge underline-offset-4">
          {more ? "Less" : "What can I do?"}
        </button>
      </div>
    </article>
  );
}

/** Records what a person did about it. The form takes the whole width once it is open. */
function Settle({ item, small, className = "" }: { item: Case; small?: boolean; className?: string }) {
  const { snap } = useOperation();
  const { send, busy, error } = useWrite();
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  const [outcome, setOutcome] = useState("");
  const role = snap.viewer.role;
  const review = item.type === "COST_REVIEW";
  const mine = !review && (role === "coordinator" || item.assigned_role === role);
  return (
    <div className={open ? "w-full" : className}>
      {review && role !== "reviewer" && <p className="text-soft">Only the reviewer can approve this cost.</p>}
      {mine && !open && (
        <Button className={small ? "min-h-8! px-3! py-1!" : ""} onClick={() => setOpen(true)}>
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
    </div>
  );
}
