"use client";

import { Board } from "@/components/board";
import { Feed, useEvents } from "@/components/feed";
import { Inbox } from "@/components/inbox";
import { LotDrawer } from "@/components/lot-drawer";
import { OfferCard } from "@/components/offer-card";
import { Queue } from "@/components/queue";
import { Screen } from "@/components/screen";
import { Empty, Section } from "@/components/ui";
import { useOperation } from "@/lib/use-operation";
import { useState } from "react";

export default function Page() {
  return (
    <Screen role="reviewer">
      <Review />
    </Screen>
  );
}

function Review() {
  const { snap } = useOperation();
  const events = useEvents();
  const [lotId, setLotId] = useState<string | null>(null);
  const costs = snap.offers.filter((o) => o.can_answer);
  const lot = snap.lots.find((x) => x.id === lotId);
  const blocked = snap.lots.filter((x) => x.blocked_by.length > 0 || x.state === "REVIEW_REQUIRED" || x.state === "EXCEPTION");
  return (
    <div className="grid gap-x-8 xl:grid-cols-[minmax(0,1fr)_400px]">
      <div className="min-w-0">
        <Section title="Costs above the automatic limit" note="You can approve a cost. You cannot approve a banned category or go over the operation's budget.">
          {costs.length ? (
            <div className="grid items-start gap-4 lg:grid-cols-2">
              {costs.map((o) => (
                <OfferCard key={o.id} offer={o} />
              ))}
            </div>
          ) : (
            <Empty>No cost needs your approval.</Empty>
          )}
        </Section>
        <Board lots={blocked} filtered="blocked, incomplete or disputed lots" onOpen={setLotId} />
      </div>
      <div className="min-w-0">
        <Queue />
        <Inbox />
        <Feed events={events} onOpen={setLotId} />
      </div>
      {lot && <LotDrawer key={lot.id} lot={lot} events={events} onClose={() => setLotId(null)} />}
    </div>
  );
}
