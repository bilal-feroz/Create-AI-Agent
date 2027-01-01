"use client";

import { Board } from "@/components/board";
import { CaseCard } from "@/components/case-card";
import { EventList, useEvents } from "@/components/events";
import { Inbox } from "@/components/inbox";
import { LotDrawer } from "@/components/lot-drawer";
import { OfferCard } from "@/components/offer-card";
import { Screen } from "@/components/screen";
import { Columns, Empty, Section } from "@/components/ui";
import { useOperation } from "@/lib/use-operation";
import { usePlans } from "@/lib/use-plans";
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
  const plans = usePlans(events);
  const [lotId, setLotId] = useState<string | null>(null);
  const cases = snap.cases.filter((c) => c.state === "OPEN");
  const costs = snap.offers.filter((o) => o.can_answer);
  const lot = snap.lots.find((x) => x.id === lotId);
  const blocked = snap.lots.filter((x) => x.blocked_by.length > 0 || x.state === "REVIEW_REQUIRED" || x.state === "EXCEPTION");
  return (
    <>
      <Columns
        side={
          <>
            <Inbox />
            <Section title="What happened" note={`${events.length} recorded events, newest first`}>
              <EventList events={events} onOpen={setLotId} className="max-h-[640px]" />
            </Section>
          </>
        }
      >
        <Section title="Costs above the automatic limit" note="You can approve a cost, but not a banned category or one over the operation's budget">
          {costs.length ? (
            <div className="grid items-start gap-4 lg:grid-cols-2">
              {costs.map((o) => (
                <OfferCard key={o.id} offer={o} />
              ))}
            </div>
          ) : (
            <Empty>No cost needs your approval</Empty>
          )}
        </Section>
        <Board lots={blocked} filtered="blocked, incomplete or disputed lots" onOpen={setLotId} />
        <Section title="Needs a person">
          {cases.length ? (
            <div className="grid items-start gap-4 lg:grid-cols-2">
              {cases.map((c) => (
                <CaseCard key={c.id} item={c} />
              ))}
            </div>
          ) : (
            <Empty>Nothing needs you</Empty>
          )}
        </Section>
      </Columns>
      {lot && <LotDrawer key={lot.id} lot={lot} events={events} plans={plans} onClose={() => setLotId(null)} />}
    </>
  );
}
