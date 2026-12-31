"use client";

import { useState } from "react";
import type { Demand, Lot, Offer } from "@/lib/api";
import { aed, count, kg } from "@/lib/format";
import { useOperation } from "@/lib/use-operation";
import { HandoverCard } from "./handover";
import { FactsForm, NewRecord } from "./intake";
import { OfferCard } from "./offer-card";
import { Button, Card, Empty, Section, State } from "./ui";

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
  return (
    <>
      <Section title="Needs your answer">
        {answer.length ? <Offers list={answer} /> : <Empty>Nothing to answer right now. New offers appear here by themselves.</Empty>}
      </Section>
      {waiting.length > 0 && (
        <Section title="Waiting for others">
          <Offers list={waiting} />
        </Section>
      )}
      {shipments.length > 0 && (
        <Section title="Handovers">
          <div className="grid items-start gap-4 lg:grid-cols-2">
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
        <details className="mb-8">
          <summary className="min-h-11 cursor-pointer py-2 text-lg font-semibold">Closed offers ({closed.length})</summary>
          <Offers list={closed} />
        </details>
      )}
    </>
  );
}

function Offers({ list }: { list: Offer[] }) {
  return (
    <div className="grid items-start gap-4 lg:grid-cols-2">
      {list.map((o) => (
        <OfferCard key={o.id} offer={o} />
      ))}
    </div>
  );
}

const LOT_EDITABLE = ["DRAFT", "REVIEW_REQUIRED", "ELIGIBLE_AVAILABLE"];

export function MyLots() {
  const { snap } = useOperation();
  return (
    <Section title="Your lots" action={<NewRecord kind="lot" />}>
      {snap.lots.length === 0 ? (
        <Empty>No lots yet. Add one to offer it for reuse.</Empty>
      ) : (
        <div className="grid items-start gap-4">
          {snap.lots.map((lot) => (
            <RecordCard
              key={lot.id}
              kind="lot"
              record={lot}
              name={`Lot ${lot.code}: ${lot.title}`}
              state={<State code={lot.state} />}
              line={[lot.quantity && count(lot.quantity, "piece"), lot.mass_g && kg(lot.mass_g), lot.asking_price_fils !== null && aed(lot.asking_price_fils)]}
              next={lot.blocked_by.length ? lot.blocked_by.map((b) => b.message).join(". ") : lot.next_step}
              editable={LOT_EDITABLE.includes(lot.state)}
              locked="Booked or offered lots cannot be edited. Cancel the offer first."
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
        <Empty>No needs yet. Add what you want to buy.</Empty>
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
              locked="A need with reserved items cannot be edited. Cancel the offer first."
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
  name,
  state,
  line,
  next,
  editable,
  locked,
}: {
  kind: "lot" | "demand";
  record: Lot | Demand;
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
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-semibold">{name}</h3>
          <p className="num text-soft">{line.filter(Boolean).join(", ") || "No facts confirmed yet"}</p>
          {next && <p>{next}</p>}
        </div>
        {state}
      </div>
      {!open && (
        <div className="mt-3">
          <Button look={draft ? "primary" : "plain"} disabled={!editable} onClick={() => setOpen(true)}>
            {draft ? "Check and confirm" : "Edit the facts"}
          </Button>
          {!editable && <p className="mt-1 text-[13.5px] text-soft">{locked}</p>}
        </div>
      )}
      {open && <FactsForm kind={kind} record={record} onDone={() => setOpen(false)} />}
    </Card>
  );
}
