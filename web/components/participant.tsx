"use client";

import { useState } from "react";
import type { Demand, Lot, Offer } from "@/lib/api";
import { aed, count, kg } from "@/lib/format";
import { useOperation } from "@/lib/use-operation";
import { AskCard } from "./ask-card";
import { HandoverCard } from "./handover";
import { FactsForm, NewRecord } from "./intake";
import { OfferCard } from "./offer-card";
import { NewPhoto } from "./photo";
import { Button, Card, Disclosure, Empty, LotTag, Section, State } from "./ui";

const OPEN = ["PENDING_ACCEPTANCES", "ACCEPTED_ALL"];
const MOVING = ["READY_FOR_PICKUP", "IN_CUSTODY", "DELIVERED_PENDING_RECEIPT", "RECEIPT_VERIFIED", "EXCEPTION"];

/** The offers and handovers of a supplier, recipient or carrier, most urgent first. */
export function Work() {
  const { snap } = useOperation();
  const open = snap.offers.filter((o) => OPEN.includes(o.state));
  const answer = open.filter((o) => o.can_answer);
  const waiting = open.filter((o) => !o.can_answer);
  const booked = snap.offers.filter((o) => o.state === "COMMITTED");
  const closed = snap.offers.filter((o) => ![...OPEN, "COMMITTED"].includes(o.state));
  const shipments = snap.shipments.filter((s) => MOVING.includes(s.state));
  const asks = snap.asks.filter((a) => a.can_answer);
  return (
    <div className="@container">
      <Section title="Needs your answer">
        {asks.length > 0 && (
          <div className="mb-4 grid items-start gap-4 @4xl:grid-cols-2">
            {asks.map((a) => (
              <AskCard key={a.id} ask={a} />
            ))}
          </div>
        )}
        {answer.length > 0 && <Offers list={answer} />}
        {asks.length + answer.length === 0 && <Empty>Nothing to answer right now. New offers appear here by themselves.</Empty>}
      </Section>
      {waiting.length > 0 && (
        <Section title="Waiting for others">
          <Offers list={waiting} />
        </Section>
      )}
      {shipments.length > 0 && (
        <Section title="Handovers">
          <div className="grid items-start gap-4 @4xl:grid-cols-2">
            {shipments.map((s) => (
              <HandoverCard key={s.id} shipment={s} />
            ))}
          </div>
        </Section>
      )}
      {booked.length > 0 && (
        <Section title="Booked">
          <Offers list={booked} />
        </Section>
      )}
      {closed.length > 0 && (
        <Disclosure title={`Closed offers (${closed.length})`} className="mb-10">
          <div className="mt-3">
            <Offers list={closed} />
          </div>
        </Disclosure>
      )}
    </div>
  );
}

function Offers({ list }: { list: Offer[] }) {
  return (
    <div className="grid items-start gap-4 @4xl:grid-cols-2">
      {list.map((o) => (
        <OfferCard key={o.id} offer={o} />
      ))}
    </div>
  );
}

const LOT_EDITABLE = ["DRAFT", "REVIEW_REQUIRED", "ELIGIBLE_AVAILABLE"];

/** What still needs its owner comes first. The sort keeps the order of the rest. */
const draftsFirst = (a: Lot, b: Lot) => Number(b.state === "DRAFT") - Number(a.state === "DRAFT");

export function MyLots() {
  const { snap } = useOperation();
  return (
    <Section
      title="Your lots"
      action={
        <>
          <NewPhoto />
          <NewRecord kind="lot" />
        </>
      }
    >
      {snap.lots.length === 0 ? (
        <Empty>No lots yet, add one to offer it for reuse</Empty>
      ) : (
        <div className="grid items-start gap-4">
          {[...snap.lots].sort(draftsFirst).map((lot) => (
            <RecordCard
              key={lot.id}
              kind="lot"
              record={lot}
              tag={<LotTag code={lot.code} off={["EXCLUDED", "WITHDRAWN", "UNPLACED_AT_CLOSE"].includes(lot.state)} />}
              name={lot.title}
              state={<State code={lot.state} />}
              line={[lot.quantity && count(lot.quantity, "piece"), lot.mass_g && kg(lot.mass_g), lot.asking_price_fils !== null && aed(lot.asking_price_fils)]}
              next={lot.blocked_by.length ? lot.blocked_by.map((b) => b.message).join(". ") : lot.next_step}
              editable={LOT_EDITABLE.includes(lot.state)}
              locked="The facts are fixed while a lot is offered or booked. Cancel the offer to change them."
            />
          ))}
        </div>
      )}
    </Section>
  );
}

export function MyNeeds() {
  const { snap } = useOperation();
  return (
    <Section title="Your needs" action={<NewRecord kind="demand" />}>
      {snap.demands.length === 0 ? (
        <Empty>No needs yet, add what you want to buy</Empty>
      ) : (
        <div className="grid items-start gap-4">
          {snap.demands.map((d) => (
            <RecordCard
              key={d.id}
              kind="demand"
              record={d}
              name={`Need ${d.code}: ${d.title}`}
              state={<State code={d.status} />}
              line={[d.quantity && count(d.quantity, "piece"), d.location, d.max_landed_cost_fils !== null && `up to ${aed(d.max_landed_cost_fils)} delivered`]}
              next={d.cancel_reason ?? (d.status === "DRAFT" ? "Check and confirm the facts" : null)}
              editable={d.status === "DRAFT" || d.status === "OPEN"}
              locked="The facts are fixed while items are reserved. Cancel the offer to change them."
            />
          ))}
        </div>
      )}
    </Section>
  );
}

function RecordCard({
  kind,
  record,
  tag,
  name,
  state,
  line,
  next,
  editable,
  locked,
}: {
  kind: "lot" | "demand";
  record: Lot | Demand;
  tag?: React.ReactNode;
  name: string;
  state: React.ReactNode;
  line: (string | number | null | false | undefined)[];
  next: string | null;
  editable: boolean;
  locked: string;
}) {
  const [open, setOpen] = useState(false);
  const draft = "confirmed_at" in record && !record.confirmed_at;
  return (
    <Card>
      <div className="flex flex-wrap items-start gap-x-4 gap-y-3">
        {tag}
        <div className="min-w-0 flex-1 basis-56">
          <h3 className="font-medium">{name}</h3>
          <p className="num text-soft">{line.filter(Boolean).join(", ") || "No facts confirmed yet"}</p>
          {next && <p className="mt-1">{next}</p>}
          {!editable && <p className="mt-2 text-sm text-soft">{locked}</p>}
        </div>
        <div className={`flex flex-wrap items-center gap-x-4 gap-y-3 ${tag ? "max-sm:pl-15" : ""}`}>
          {state}
          {!open && editable && (
            <Button look={draft ? "primary" : "plain"} onClick={() => setOpen(true)}>
              {draft ? "Check and confirm" : "Edit the facts"}
            </Button>
          )}
        </div>
      </div>
      {open && <FactsForm kind={kind} record={record} onDone={() => setOpen(false)} />}
    </Card>
  );
}
