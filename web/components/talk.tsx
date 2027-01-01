"use client";

import { useState } from "react";
import type { Message, Offer } from "@/lib/api";
import { clock, modelName } from "@/lib/format";
import { useOperation, useWrite } from "@/lib/use-operation";
import { Button, Field, inputStyle, linkStyle, Problem } from "./ui";

/** Things people really write, with the numbers of this offer. In the demo only, so nobody has to think of one. */
function samples(role: string, offer: Offer): string[] {
  if (role === "supplier") {
    const now = (offer.lot_price_fils ?? 0) / 100;
    const wanted = Math.max(10, Math.ceil((now * 1.25) / 10) * 10);
    return [`We need ${wanted} dirhams for the lot, not ${now}`, `نحتاج ${wanted} درهم للكمية كلها`, "We have to cancel, the crew already threw them away"];
  }
  if (role === "recipient") {
    const quarter = 15 * 60_000;
    const later = new Date((Math.floor(Date.parse(offer.delivery_start) / quarter) + 1) * quarter).toISOString();
    return [`The hall is locked, we can only receive after ${clock(later)}`, "ألغينا الفعالية، لا نحتاجها", "What does it cost with transport?"];
  }
  return ["Stuck in traffic, 5 minutes late", "السائق سيتأخر 5 دقائق", "Which gate do we load at?"];
}

const YES: Record<string, string> = {
  ACCEPT: "Yes, accept it",
  DECLINE: "Yes, decline it",
  CANCEL: "Yes, cancel it",
  CHANGE: "Yes, change it",
};

function readerName(parser: string): string {
  const model = parser.match(/^live:([^:]+)/)?.[1];
  return model ? modelName(model) : "fixed rules";
}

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
          <>
            <Written text={text} />
            <p className="text-soft">{live ? `${modelName(snap.system.llm_model)} is reading it` : "The agent is reading it"}…</p>
          </>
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
        {snap.system.app_mode === "demo" && !busy && !answer?.proposal?.can_confirm && (
          <p className="mt-2 flex flex-wrap items-baseline gap-x-4 text-sm">
            <span className="text-soft">Try</span>
            {samples(snap.viewer.role, offer).map((t) => (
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

function Written({ text }: { text: string }) {
  return (
    <p className="mb-2 border-s-2 border-tape ps-3">
      <span className="block text-sm text-soft">You wrote</span>
      <span dir="auto" className="block break-words">
        {text}
      </span>
    </p>
  );
}

function Answer({ mine, answer }: { mine: Message; answer: Message }) {
  const { send, busy, error } = useWrite();
  const suggestion = answer.proposal;
  return (
    <div>
      <Written text={mine.body} />
      <p>{answer.body}</p>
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
