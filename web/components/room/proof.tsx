"use client";

import type { ReactNode } from "react";
import type { Lot } from "@/lib/api";
import { clock, kg } from "@/lib/format";
import { DRAWN, lotPicture, useRoom } from "@/lib/room";
import { organizationOf } from "@/lib/script";
import { LIVE } from "@/lib/twin";
import { useOperation } from "@/lib/use-operation";
import { Empty } from "../ui";
import { Chip, LotChip } from "./chip";

/** Grey steps for progress, green for done, hatching for no result. */
const FILL: Record<string, string> = {
  available: "bg-step-1",
  held: "bg-step-2",
  committed: "bg-step-3",
  in_custody: "bg-step-4",
  receipt_pending: "bg-step-5",
  verified: "bg-good",
  exception: "bg-bad",
  unplaced: "hatch",
};

/** What really happened to the material, and who confirmed it. */
export function Proof() {
  const { snap } = useOperation();
  const lots = snap.lots.filter((l) => snap.offers.some((o) => o.lot_id === l.id && LIVE.includes(o.state)));
  return (
    <div className="grid min-h-0 min-w-0 content-start gap-3 overflow-y-auto">
      <Balance />
      {lots.length === 0 ? (
        <Empty>No lot has an offer yet, so there is nothing to confirm</Empty>
      ) : (
        <div className="grid gap-3 md:grid-cols-2 2xl:grid-cols-3">
          {lots.map((lot) => (
            <Chain key={lot.id} lot={lot} />
          ))}
        </div>
      )}
    </div>
  );
}

/** Each kilogram is counted once, in the state the records show now. */
function Balance() {
  const { metrics } = useOperation().snap;
  if (!metrics) return null;
  const total = metrics.eligible_mass_g;
  const received = metrics.buckets.find((b) => b.key === "verified")?.mass_g ?? 0;
  const full = metrics.buckets.filter((b) => b.mass_g > 0);
  return (
    <section aria-label="Where the material is" className="rounded-card border border-line bg-card p-4">
      <div className="num flex flex-wrap items-baseline gap-x-3">
        <h2 className="font-sign text-[32px] leading-9 font-bold">{kg(received)} received for reuse</h2>
        <span className="text-soft">
          of {kg(total)} that could be reused
          {metrics.verified_share !== null && `, ${(metrics.verified_share * 100).toFixed(0)}%`}
        </span>
      </div>
      <div aria-hidden className="mt-3 flex h-5 gap-0.5">
        {full.map((b) => (
          <span key={b.key} className={`rounded-[2px] ${FILL[b.key]}`} style={{ width: `${(b.mass_g / total) * 100}%` }} />
        ))}
      </div>
      <ul className="num mt-2 flex flex-wrap gap-x-6 gap-y-1">
        {full.map((b) => (
          <li key={b.key} className="flex items-center gap-2">
            <span aria-hidden className={`size-3 rounded-[2px] ${FILL[b.key]}`} />
            {b.label} <strong className="font-semibold">{kg(b.mass_g)}</strong>
            <span className="text-soft">{b.lots.join(", ")}</span>
          </li>
        ))}
        {metrics.excluded_lots.length > 0 && (
          <li className="text-soft">
            Not counted: lot {metrics.excluded_lots.join(", ")}, {kg(metrics.excluded_mass_g)}, not allowed
          </li>
        )}
      </ul>
    </section>
  );
}

/** Agreed, picked up, delivered: the three moments, each with its witnesses. */
function Chain({ lot }: { lot: Lot }) {
  const { snap } = useOperation();
  const { venue, openLot } = useRoom();
  const offer = snap.offers.findLast((o) => o.lot_id === lot.id && LIVE.includes(o.state))!;
  const shipment = snap.shipments.find((s) => s.offer_id === offer.id);
  const time = (iso: string) => clock(iso, snap.operation.timezone);
  const proof = (step: string, roles: string[]) =>
    roles.map((role) => {
      const e = shipment?.evidence.find((x) => x.step === step && x.role === role);
      const what = e && [`${e.quantity} counted`, e.condition && `${e.condition.toLowerCase()} condition`].filter(Boolean).join(", ");
      return <Witness key={role} who={organizationOf(snap, offer, role)} at={e && time(e.at)} what={what} />;
    });
  return (
    <section aria-label={`Evidence for lot ${lot.code}`} className="rounded-card border border-line bg-card p-4">
      <div className="flex items-center gap-3">
        <img src={lotPicture(venue, lot.code, DRAWN[venue])} alt="" className="h-12 w-16 object-contain" />
        <div className="min-w-0 flex-1">
          <h3 className="truncate font-semibold">
            {lot.code}, {lot.title}
          </h3>
          <p className="num text-sm text-soft">
            {offer.code} to {offer.destination}, {kg(offer.mass_g)}
          </p>
        </div>
        <LotChip state={lot.state} />
      </div>
      <ol className="mt-3 space-y-3 border-l-2 border-line pl-4">
        <Moment title="Agreed">
          {offer.approvals.map((a) => (
            <Witness key={a.role} who={organizationOf(snap, offer, a.role)} at={a.decision === "accept" && a.at ? time(a.at) : undefined} />
          ))}
        </Moment>
        <Moment title="Picked up">{proof("pickup", ["supplier", "carrier"])}</Moment>
        <Moment title="Delivered">{proof("delivery", ["carrier", "recipient"])}</Moment>
      </ol>
      <p className="mt-3 truncate font-mono text-xs text-soft" title={`Everyone accepted exactly these terms: ${offer.terms_hash}`}>
        Terms {offer.terms_hash}
      </p>
      <button type="button" onClick={() => openLot(lot.id)} className="mt-2 font-medium underline decoration-edge underline-offset-4 hover:decoration-ink">
        All records of lot {lot.code}
      </button>
    </section>
  );
}

function Moment({ title, children }: { title: string; children: ReactNode }) {
  return (
    <li>
      <h4 className="text-sm text-soft">{title}</h4>
      <ul>{children}</ul>
    </li>
  );
}

function Witness({ who, at, what }: { who?: string; at?: string; what?: string }) {
  return (
    <li className="flex min-h-8 items-center justify-between gap-3">
      <span className="min-w-0">
        {who}
        {what && <span className="num text-sm text-soft">, {what}</span>}
      </span>
      {at ? <Chip tone="good">{at}</Chip> : <Chip tone="quiet">Not yet</Chip>}
    </li>
  );
}
