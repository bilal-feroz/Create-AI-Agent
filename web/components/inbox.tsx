"use client";

import { Reply } from "lucide-react";
import { useState } from "react";
import type { Message } from "@/lib/api";
import { useOperation, useWrite } from "@/lib/use-operation";
import { useZoneClock } from "./screen";
import { Button, Empty, ICON, inputStyle, linkStyle, Problem, Section } from "./ui";

export function Inbox() {
  const { snap } = useOperation();
  return (
    <Section title="Messages" note="Nothing you write changes anything until you confirm it">
      {snap.messages.length === 0 ? (
        <Empty>No messages yet</Empty>
      ) : (
        <ul className="max-h-[640px] divide-y divide-line overflow-y-auto rounded-card border border-line bg-card">
          {snap.messages.map((m) => (
            <Row key={m.id} message={m} />
          ))}
        </ul>
      )}
    </Section>
  );
}

function outcome(p: NonNullable<Message["proposal"]>): string {
  if (p.state === "CONFIRMED") return "You confirmed this";
  if (p.state === "DISMISSED") return "Put aside, nothing was changed";
  return p.can_confirm ? "Waiting for you to confirm it on the offer" : "No longer open";
}

function Row({ message }: { message: Message }) {
  const { snap } = useOperation();
  const { send, busy, error } = useWrite();
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const time = useZoneClock();
  const received = message.to === snap.viewer.organization;
  const offer = snap.offers.find((o) => o.code === message.offer);
  const onCard = offer && (offer.can_answer || offer.can_cancel);
  return (
    <li className="px-5 py-3">
      <p className="text-sm text-soft">
        <span className="num">{time(message.created_at)}</span>, {message.sender ?? "AFTERSHOW agent"}
        {message.to && ` to ${message.to}`}
      </p>
      <p dir="auto" className="break-words whitespace-pre-line">
        {message.body}
      </p>
      {message.proposal && <p className="text-sm text-soft">{outcome(message.proposal)}</p>}
      {received && onCard && (
        <button
          type="button"
          className={`${linkStyle} mt-1 inline-flex min-h-11 items-center gap-2 md:min-h-8`}
          onClick={() => document.getElementById(`talk-${offer.code}`)?.focus()}
        >
          <Reply {...ICON} />
          Reply on {offer.code}
        </button>
      )}
      {received && !onCard && message.template !== "reply_info" && !open && (
        <button type="button" className={`${linkStyle} mt-1 inline-flex min-h-11 items-center gap-2 md:min-h-8`} onClick={() => setOpen(true)}>
          <Reply {...ICON} />
          Reply
        </button>
      )}
      {open && (
        <form
          className="mt-2 flex flex-wrap gap-2"
          onSubmit={async (e) => {
            e.preventDefault();
            if (await send(`/messages/${message.id}/reply`, { text })) {
              setText("");
              setOpen(false);
            }
          }}
        >
          <input
            aria-label="Your reply"
            dir="auto"
            className={`${inputStyle} min-w-0 flex-1`}
            required
            autoFocus
            maxLength={1000}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <Button type="submit" busy={busy}>
            Send
          </Button>
        </form>
      )}
      <Problem error={error} />
    </li>
  );
}
