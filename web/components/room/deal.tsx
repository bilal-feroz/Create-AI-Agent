"use client";

import { ArrowUpRight, ChevronLeft, ChevronRight, Factory, PackageOpen, Play, Truck, UserCheck, type LucideIcon } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState, type ReactNode } from "react";
import type { Backup, Lot, Offer, Shipment } from "@/lib/api";
import { aed, clock, kg, pieces } from "@/lib/format";
import { DRAWN, lotPicture, useRoom } from "@/lib/room";
import { dropOut, organizationOf } from "@/lib/script";
import { ENDED, LIVE, PENDING } from "@/lib/twin";
import { useOperation, useWrite } from "@/lib/use-operation";
import { Button, ICON, LinkButton, Problem } from "../ui";
import { Chip, LotChip, OfferChip } from "./chip";
import { useEvening } from "./evening";

/** What the operator should look at now: the offer in focus, or how to begin, or how it ended. */
export function Deal() {
  const { snap } = useOperation();
  const { focus, pick } = useRoom();
  const { state } = snap.operation;
  const over = state === "CLEARANCE_CLOSED" || state === "RECONCILED";
  const lots = snap.lots;
  const at = lots.findIndex((l) => l.id === focus?.id);
  const turn = (by: number) => pick(lots[(at + by + lots.length) % lots.length]!.id);
  return (
    <section aria-label="In focus" className="shrink-0 rounded-card border border-line bg-card p-4">
      {state === "DRAFT" ? (
        <Begin />
      ) : over && !focus ? (
        <Result />
      ) : focus ? (
        <AnimatePresence mode="popLayout" initial={false}>
          <motion.div key={keyOf(snap.offers, focus)} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.22 }}>
            <Focus
              lot={focus}
              nav={
                <span className="flex">
                  <Turn label="Previous lot" onClick={() => turn(-1)}>
                    <ChevronLeft size={18} aria-hidden />
                  </Turn>
                  <Turn label="Next lot" onClick={() => turn(1)}>
                    <ChevronRight size={18} aria-hidden />
                  </Turn>
                </span>
              }
            />
          </motion.div>
        </AnimatePresence>
      ) : null}
    </section>
  );
}

const offerOf = (offers: Offer[], lot: Lot) => offers.findLast((o) => o.lot_id === lot.id && LIVE.includes(o.state));
const keyOf = (offers: Offer[], lot: Lot) => offerOf(offers, lot)?.id ?? lot.id;

function Turn({ label, onClick, children }: { label: string; onClick: () => void; children: ReactNode }) {
  return (
    <button type="button" aria-label={label} title={label} onClick={onClick} className="flex size-7 items-center justify-center rounded-control text-soft hover:bg-wash hover:text-ink">
      {children}
    </button>
  );
}

function Focus({ lot, nav }: { lot: Lot; nav: ReactNode }) {
  const { snap } = useOperation();
  const { venue, scenario, openLot, planned, play, studio } = useRoom();
  const offer = offerOf(snap.offers, lot);
  const ways = snap.backups.filter((b) => b.offer_id === offer?.id);
  const before = snap.offers.find((o) => o.lot_id === lot.id && o.code === offer?.supersedes);
  const ready = planned.get(before?.id ?? "")?.some((b) => b.found && b.need === offer?.need && b.vehicle === offer?.vehicle && b.pickup_start === offer?.pickup_start);
  const shipment = snap.shipments.find((s) => s.offer_id === offer?.id);
  const zone = snap.operation.timezone;
  return (
    <>
      <div className="flex items-center gap-2">
        <h2 className="font-sign text-[26px] leading-8 font-bold">{offer ? `Offer ${offer.code}` : `Lot ${lot.code}`}</h2>
        {shipment?.picked_up_at ? <LotChip state={lot.state} /> : offer ? <OfferChip state={offer.state} /> : <LotChip state={lot.state} />}
        <span className="ml-auto">{nav}</span>
      </div>
      <div className="mt-2 flex items-center gap-3">
        <img src={lotPicture(venue, lot.code, DRAWN[venue])} alt="" className="h-12 w-16 shrink-0 rounded-control bg-wash object-contain" />
        <div className="min-w-0">
          <p className="truncate text-[17px] leading-6 font-semibold">{lot.title}</p>
          <p className="num text-soft">{[lot.quantity !== null && pieces(lot.quantity), lot.mass_g !== null && kg(lot.mass_g)].filter(Boolean).join(", ")}</p>
        </div>
      </div>
      {offer ? (
        <>
          <div className="mt-2 flex items-center gap-2 font-medium">
            <span className="truncate">{scenario?.place}</span>
            <span aria-label="to" className="flex min-w-8 flex-1 items-center text-ink">
              <span aria-hidden className="size-2 rounded-full border-2 border-ink" />
              <span aria-hidden className="h-0.5 flex-1 bg-ink" />
              <span aria-hidden className="size-2 rounded-full bg-ink" />
            </span>
            <span className="truncate">{offer.destination}</span>
          </div>
          <dl className="num mt-2 grid grid-cols-2 border-y border-line py-1.5">
            <Pair label="Cost">{offer.landed_cost_fils === null ? "Not shown" : aed(offer.landed_cost_fils)}</Pair>
            <Pair label={PENDING.includes(offer.state) ? "Reply by" : shipment?.picked_up_at ? "Arrives by" : "Loads at"} line>
              {clock(PENDING.includes(offer.state) ? offer.expires_at : shipment?.picked_up_at ? offer.delivery_end : offer.pickup_start, zone)}
            </Pair>
          </dl>
          {ways.length > 0 ? <IfItBreaks offer={offer} ways={ways} /> : <Confirmations offer={offer} shipment={shipment} />}
          {offer.supersedes && PENDING.includes(offer.state) && (
            <p className="mt-2 text-sm text-soft">
              Replaces {offer.supersedes}{ready ? ", as the agent had planned before it broke" : ""}. Everyone has to answer again.
            </p>
          )}
        </>
      ) : (
        <NoOffer lot={lot} />
      )}
      <div className="mt-3 flex gap-2">
        {offer && PENDING.includes(offer.state) && !play.on && snap.system.app_mode === "demo" && (
          <Button look="primary" className="flex-1" onClick={() => studio.set(true)}>
            Answer for them
          </Button>
        )}
        <Button className="min-w-0 flex-1" onClick={() => openLot(lot.id)}>
          <span className="truncate">{offer ? `Why ${offer.destination}?` : "See everything the agent checked"}</span>
          {!(offer && PENDING.includes(offer.state)) && <ArrowUpRight {...ICON} className="shrink-0" />}
        </Button>
      </div>
    </>
  );
}

function Pair({ label, line, children }: { label: string; line?: boolean; children: ReactNode }) {
  return (
    <div className={line ? "border-l border-line pl-4" : ""}>
      <dt className="text-sm text-soft">{label}</dt>
      <dd className="font-sign text-[22px] leading-6 font-bold">{children}</dd>
    </div>
  );
}

const ICON_OF: Record<string, LucideIcon> = { supplier: Factory, recipient: PackageOpen, carrier: Truck, reviewer: UserCheck };

/** Who has to say yes, and after the booking who has to confirm the next handover. */
function Confirmations({ offer, shipment }: { offer: Offer; shipment?: Shipment }) {
  const { snap } = useOperation();
  const zone = snap.operation.timezone;
  const step = !shipment ? null : shipment.received_at || shipment.picked_up_at ? "delivery" : "pickup";
  const due = shipment && Date.parse(snap.operation.now) >= Date.parse(step === "pickup" ? shipment.pickup_end : shipment.delivery_end);
  const rows = step
    ? (step === "pickup" ? ["supplier", "carrier"] : ["carrier", "recipient"]).map((role) => ({
        role,
        at: shipment!.evidence.find((e) => e.step === step && e.role === role)?.at ?? null,
        no: false,
      }))
    : offer.approvals.map((a) => ({ role: a.role, at: a.decision === "accept" ? a.at : null, no: a.decision !== null && a.decision !== "accept" }));
  const done = rows.filter((r) => r.at).length;
  return (
    <div className="mt-2.5">
      <h3 className="flex items-baseline justify-between font-medium">
        {step ? `${step === "pickup" ? "Pickup" : "Delivery"} confirmed` : "Confirmations"}
        <span className="num font-sign text-xl font-bold">
          {done}/{rows.length}
        </span>
      </h3>
      <ul className="mt-1">
        {rows.map(({ role, at, no }) => {
          const Icon = ICON_OF[role] ?? UserCheck;
          return (
            <li key={role} className="flex h-8 items-center gap-2.5">
              <Icon {...ICON} className="shrink-0 text-soft" />
              <span className="min-w-0 flex-1 truncate">{organizationOf(snap, offer, role)}</span>
              {at ? <Chip tone="good">{clock(at, zone)}</Chip> : no ? <Chip tone="bad">Declined</Chip> : step && !due ? <Chip tone="quiet">Not yet</Chip> : <Chip tone="wait">Pending</Chip>}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** What the agent would do if a side dropped out now. It has already worked it out, so this is not a guess. */
function IfItBreaks({ offer, ways }: { offer: Offer; ways: Backup[] }) {
  const { snap, refresh } = useOperation();
  const { people, play } = useRoom();
  const [busy, setBusy] = useState(false);
  const zone = snap.operation.timezone;
  return (
    <div className="mt-2.5">
      <h3 className="font-medium">If it breaks</h3>
      <ul className="num mt-1 divide-y divide-line">
        {ways.map((w) => {
          const role = w.failure === "vehicle" ? "carrier" : "recipient";
          const Icon = ICON_OF[role]!;
          const step = dropOut(snap, people, offer, role);
          return (
            <li key={w.failure} className="flex items-start gap-2.5 py-1.5">
              <Icon {...ICON} className="mt-[3px] shrink-0 text-soft" />
              <div className="min-w-0 flex-1">
                <p>{role === "carrier" ? `${offer.vehicle} breaks down` : `${offer.destination} cancels`}</p>
                {w.found ? (
                  <p className="text-sm text-good">
                    {w.destination} at {clock(w.pickup_start!, zone)} with {w.vehicle}, {change(w.cost_change_fils!)}
                    {w.needs_review && ", a person approves"}. Ready until {clock(w.usable_until!, zone)}.
                  </p>
                ) : (
                  <p className={`text-sm ${w.would_ask ? "text-warn" : "text-bad"}`}>
                    {w.would_ask ? `No trip fits as it is. The agent would ask ${w.would_ask}.` : `No way out. ${w.obstacle}.`}
                  </p>
                )}
              </div>
              {step && (
                <button
                  type="button"
                  disabled={busy || play.on}
                  aria-label={`Break it: ${role === "carrier" ? `${offer.vehicle} breaks down` : `${offer.destination} cancels`}`}
                  onClick={async () => {
                    setBusy(true);
                    await step.run().catch(() => undefined);
                    await refresh();
                    setBusy(false);
                  }}
                  className="h-7 shrink-0 rounded-control border border-bad/40 px-2 text-sm font-medium text-bad transition-colors enabled:hover:bg-bad/5 disabled:border-line disabled:text-soft"
                >
                  Break it
                </button>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

const change = (fils: number) => (fils ? `${aed(Math.abs(fils))} ${fils > 0 ? "more" : "less"}` : "same cost");

function NoOffer({ lot }: { lot: Lot }) {
  const { snap } = useOperation();
  const lost = snap.offers.findLast((o) => o.lot_id === lot.id && ENDED.includes(o.state));
  const open = snap.cases.find((c) => c.state === "OPEN" && c.lot === lot.code);
  const ask = snap.asks.findLast((a) => a.lot_id === lot.id && a.state === "OPEN");
  const why = lot.blocked_by[0]?.message ?? open?.summary;
  return (
    <div className="mt-3 space-y-1 border-t border-line pt-3">
      {ask && (
        <div className="num mb-3 rounded-control bg-wash p-3">
          <p className="flex items-center justify-between gap-3 font-medium">
            {ask.to}
            <Chip tone="wait">Asked</Chip>
          </p>
          {ask.changes.map((c) => (
            <p key={c.label}>
              {c.label} <strong className="font-semibold">{c.after}</strong> instead of {c.before}
            </p>
          ))}
          <p className="text-sm text-soft">
            {ask.obstacle}. Answer by {clock(ask.expires_at, snap.operation.timezone)}.
          </p>
        </div>
      )}
      {lost && (
        <p className="font-medium text-bad">
          {lost.code} to {lost.destination}: {lost.close_reason ?? "closed"}
        </p>
      )}
      {why && <p>{why}</p>}
      <p className="text-soft">{lot.next_step}</p>
    </div>
  );
}

function Begin() {
  const { snap, session } = useOperation();
  const { scenario, play, studio } = useRoom();
  const { send, busy, error } = useWrite();
  const lots = snap.lots.filter((l) => l.state === "ELIGIBLE_AVAILABLE");
  const total = lots.reduce((n, l) => n + (l.mass_g ?? 0), 0);
  return (
    <>
      <h2 className="font-sign text-[26px] leading-8 font-bold text-balance">{scenario?.title ?? "This venue"}</h2>
      <p className="mt-1 text-soft">{scenario?.story}</p>
      <p className="mt-3">
        {kg(total)} in {lots.length} lots still {lots.length === 1 ? "stands" : "stand"} here. The agent finds people who need them, asks every side and books the trucks.
      </p>
      <Button look="primary" className="mt-4 w-full" onClick={play.start} disabled={play.on || busy}>
        <Play size={14} fill="currentColor" aria-hidden />
        Watch the agent work
      </Button>
      <Button className="mt-2 w-full" busy={busy} disabled={play.on} onClick={() => void send(`/operations/${session.operation_id}/activate`).then((ok) => ok && studio.set(true))}>
        Start the agent and do it myself
      </Button>
      <Problem error={error} />
    </>
  );
}

/** The evening in figures, all of them from the records. */
function Result() {
  const { snap } = useOperation();
  const { venue, setTab } = useRoom();
  const { open, busy, error } = useEvening();
  const m = snap.metrics;
  if (!m) return null;
  const received = m.buckets.find((b) => b.key === "verified")?.mass_g ?? 0;
  const saved = m.recoveries.filter((r) => r.to_offer);
  return (
    <>
      <h2 className="font-medium">Received for reuse</h2>
      <p className="num font-sign text-[56px] leading-[56px] font-bold text-good">{kg(received)}</p>
      <p className="num text-soft">of {kg(m.eligible_mass_g)} that could be reused.{received > 0 && " Both sides confirmed every kilogram."}</p>
      <ul className="num mt-3 divide-y divide-line border-y border-line">
        {saved.map((r) => (
          <li key={r.from_offer} className="py-2">
            Lot {r.lot}: {r.from_offer} fell through, {r.to_offer} replaced it
            {r.processing_ms !== null && <span className="text-soft"> {(r.processing_ms / 1000).toFixed(1)} s later</span>}
          </li>
        ))}
        <li className="flex justify-between py-2">
          <span>Cost of all booked trips</span>
          <span className="font-semibold">{aed(m.committed_cost_fils)}</span>
        </li>
      </ul>
      <LinkButton href={`/operations/${snap.operation.id}/report`} look="primary" className="mt-3 w-full">
        Closing report
      </LinkButton>
      <Button className="mt-2 w-full" onClick={() => setTab("Evidence")}>
        See the evidence
      </Button>
      <Button className="mt-2 w-full" busy={busy} onClick={() => void open(venue, true)}>
        Play it again
      </Button>
      <Problem error={error} />
    </>
  );
}
