"use client";

import type { Ask } from "@/lib/api";
import { kg, untilText } from "@/lib/format";
import { useOperation, useWrite } from "@/lib/use-operation";
import { useZoneClock } from "./screen";
import { Button, Card, LotTag, Problem } from "./ui";

/** Nothing fits, and the agent asks this person for one small change. A yes is not a booking yet. */
export function AskCard({ ask }: { ask: Ask }) {
  const { snap } = useOperation();
  const { send, busy, error } = useWrite();
  const time = useZoneClock();
  const answer = (yes: boolean) => void send(`/asks/${ask.id}/answer`, { yes });
  return (
    <Card>
      <article aria-label={`Question ${ask.code}`}>
        <h3 className="flex items-center gap-3 font-medium">
          <LotTag code={ask.lot} />
          The agent asks you for a small change
        </h3>
        {ask.changes.map((c) => (
          <p key={c.label} className="num mt-4">
            <span className="block text-sm text-soft">{c.label}</span>
            <span className="font-sign text-[30px] leading-9 font-bold">{c.after}</span>
            <span className="ml-2 text-soft">instead of {c.before}</span>
          </p>
        ))}
        <p className="mt-3">{ask.question}</p>
        <p className="mt-3 text-soft">
          A yes changes only this one fact. Then you get the whole offer and can still refuse it. A no is final and costs you nothing.
        </p>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Button look="primary" busy={busy} onClick={() => answer(true)}>
            Yes, that is fine
          </Button>
          <Button disabled={busy} onClick={() => answer(false)}>
            No
          </Button>
          <span className="num text-sm text-soft">
            Answer by {time(ask.expires_at)}, {untilText(snap.operation.now, ask.expires_at, "expired")}. {kg(ask.mass_g)} depend on it.
          </span>
        </div>
        <Problem error={error} />
      </article>
    </Card>
  );
}
