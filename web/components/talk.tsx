"use client";

import { useState } from "react";
import type { Message, Offer } from "@/lib/api";
import { useOperation, useWrite } from "@/lib/use-operation";
import { Button, Field, inputStyle, linkStyle, Problem } from "./ui";

/** Things people really write. In the demo only, so nobody has to think of one. */
const TRY: Record<string, string[]> = {
  supplier: ["We need 100 dirhams for the lot, not 80", "نحتاج 100 درهم للكمية كلها", "We have to cancel, the crew already threw them away"],
  recipient: ["The hall is locked, we can only receive after 20:00", "ألغينا الفعالية، لا نحتاجها", "What does it cost with transport?"],
  carrier: ["Stuck in traffic, 5 minutes late", "السائق سيتأخر 5 دقائق", "Which gate do we load at?"],
};

const YES: Record<string, string> = {
  ACCEPT: "Yes, accept it",
  DECLINE: "Yes, decline it",
  CANCEL: "Yes, cancel it",
  CHANGE: "Yes, change it",
};

export const readerName = (parser: string) => parser.match(/^live:([^:]+)/)?.[1] ?? "fixed rules";

/** Newest first, as the server sends them. */
function exchange(messages: Message[], offer: Offer, organization: string) {
  const about = messages.filter((m) => m.offer === offer.code && m.to === organization);
  const answer = about.find((m) => m.template === "reply_info");
  return { newest: about[0], answer, mine: messages.find((m) => m.id === answer?.reply_to_id) };
}

/** Say something about an offer in your own words. The agent shows what it understood, and a tap confirms it. */
export function Talk({ offer }: { offer: Offer }) {
  const { snap } = useOperation();
  const { send, busy, error } = useWrite();
  const [text, setText] = useState("");
  const { newest, answer, mine } = exchange(snap.messages, offer, snap.viewer.organization);
  if (!newest || !(offer.can_answer || offer.can_cancel)) return null;
  const live = snap.system.llm_mode === "live";
  return (
    <div className="mt-5 border-t border-line pt-4">
      <div aria-live="polite" className="not-empty:mb-4">
        {busy ? (
          <p>
            <span className="text-soft">You wrote</span> <span dir="auto">“{text}”</span>
            <span className="mt-1 block text-soft">{live ? `${snap.system.llm_model} is reading it` : "The agent is reading it"}…</span>
          </p>
        ) : (
          answer && mine && <Answer key={answer.id} mine={mine} answer={answer} />
        )}
      </div>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (await send(`/messages/${newest.id}/reply`, { text })) setText("");
        }}
      >
        <Field label="Or say it in your own words" hint="English or Arabic. Nothing changes until you confirm what the agent understood.">
          <span className="flex gap-2">
            <input
              id={`talk-${offer.code}`}
              dir="auto"
              className={`${inputStyle} min-w-0 flex-1`}
              required
              maxLength={1000}
              disabled={busy}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
            <Button type="submit" disabled={busy}>
              Send
            </Button>
          </span>
        </Field>
        {snap.system.app_mode === "demo" && (
          <p className="mt-2 flex flex-wrap items-baseline gap-x-4 text-sm">
            <span className="text-soft">Try</span>
            {TRY[snap.viewer.role]?.map((t) => (
              <button key={t} type="button" dir="auto" className={`${linkStyle} min-h-11 text-start md:min-h-7`} onClick={() => setText(t)}>
                {t}
              </button>
            ))}
          </p>
        )}
      </form>
      <Problem error={error} />
    </div>
  );
}

function Answer({ mine, answer }: { mine: Message; answer: Message }) {
  const { send, busy, error } = useWrite();
  const suggestion = answer.proposal;
  return (
    <div>
      <p>
        <span className="text-soft">You wrote</span> <span dir="auto">“{mine.body}”</span>
      </p>
      <p className="mt-1">{answer.body}</p>
      {suggestion?.can_confirm && (
        <div className="mt-3 flex flex-wrap gap-3">
          <Button look="primary" busy={busy} onClick={() => void send(`/proposals/${suggestion.id}/confirm`)}>
            {YES[suggestion.kind]}
          </Button>
          <Button disabled={busy} onClick={() => void send(`/proposals/${suggestion.id}/dismiss`)}>
            Not what I meant
          </Button>
        </div>
      )}
      {suggestion?.state === "DISMISSED" && <p className="mt-1 text-soft">Put aside. Nothing was changed.</p>}
      {suggestion && <p className="mt-2 text-sm text-soft">Read by {readerName(suggestion.reader)}</p>}
      <Problem error={error} />
    </div>
  );
}
