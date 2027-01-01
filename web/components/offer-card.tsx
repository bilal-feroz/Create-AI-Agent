"use client";

import { useState } from "react";
import type { Offer } from "@/lib/api";
import { aed, kg, untilText, word } from "@/lib/format";
import { useOperation, useWrite } from "@/lib/use-operation";
import { useZoneClock } from "./screen";
import { Talk } from "./talk";
import { Button, Card, Facts, Field, inputStyle, LotTag, Problem, State } from "./ui";

/** One offer as its supplier, recipient, carrier or reviewer sees it. */
export function OfferCard({ offer }: { offer: Offer }) {
  const { snap } = useOperation();
  const { send, busy, error } = useWrite();
  const [mode, setMode] = useState<"decline" | "cancel" | null>(null);
  const [reason, setReason] = useState("");
  const time = useZoneClock();
  const role = snap.viewer.role;
  const decidePath = `/offers/${offer.id}/${role === "reviewer" ? "review" : "decision"}`;
  const mine = offer.approvals.find((a) => a.role === role);
  const waitingFor = offer.approvals.filter((a) => a.decision === null).map((a) => a.role);

  const money: [string, string][] = [];
  if (offer.landed_cost_fils !== null) money.push(["Total delivered cost", aed(offer.landed_cost_fils)]);
  if (offer.lot_price_fils !== null) money.push(["Price of the items", aed(offer.lot_price_fils)]);
  if (offer.carrier_quote_fils !== null) money.push(["Transport", aed(offer.carrier_quote_fils)]);

  async function finish() {
    const done =
      mode === "cancel"
        ? await send(`/offers/${offer.id}/cancel`, { reason })
        : await send(decidePath, { decision: "decline", terms_hash: offer.terms_hash, reason });
    if (done) {
      setMode(null);
      setReason("");
    }
  }

  return (
    <Card>
      <article aria-label={`Offer ${offer.code}`}>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <h3 className="flex items-center gap-3 font-medium">
            <LotTag code={offer.lot} off={["CANCELLED_PRE_PICKUP", "EXPIRED", "DECLINED", "SUPERSEDED"].includes(offer.state)} />
            {offer.quantity} × {offer.item}
          </h3>
          <State code={offer.state} />
        </div>
        <Facts
          items={[
            ["Offer", `${offer.code}, lot ${offer.lot} to need ${offer.need}`],
            ["Load at", `Gate ${offer.gate}, ${time(offer.pickup_start)} to ${time(offer.pickup_end)}`],
            ["Deliver to", `${offer.destination}, ${time(offer.delivery_start)} to ${time(offer.delivery_end)}`],
            ["Vehicle", `${offer.vehicle}, ${kg(offer.mass_g)}`],
            ...money,
            ...(offer.procurement_reference
              ? ([["Purchase reference", offer.procurement_reference]] as [string, string][])
              : []),
          ]}
        />
        {offer.supersedes && (
          <p className="mt-4">Replaces {offer.supersedes}. Earlier answers do not carry over.</p>
        )}
        {offer.close_reason && <p className="mt-4 text-soft">Closed: {offer.close_reason}</p>}

        {offer.can_answer && (
          <div className="mt-4">
            <p className="mb-3">
              Answer by <strong className="num font-medium">{time(offer.expires_at)}</strong>,{" "}
              {untilText(snap.operation.now, offer.expires_at, "expired")}. It is booked only when everyone accepts.
            </p>
            {mode === null && (
              <div className="flex flex-wrap gap-3">
                <Button
                  look="primary"
                  busy={busy}
                  onClick={() => void send(decidePath, { decision: "accept", terms_hash: offer.terms_hash })}
                >
                  {role === "reviewer" ? "Approve this cost" : "Accept these terms"}
                </Button>
                <Button onClick={() => setMode("decline")}>{role === "reviewer" ? "Refuse" : "Decline"}</Button>
              </div>
            )}
          </div>
        )}
        {!offer.can_answer && mine?.decision && offer.state === "PENDING_ACCEPTANCES" && (
          <p className="mt-4">
            You {mine.decision === "accept" ? "accepted" : "declined"}. Still waiting for {waitingFor.join(" and ")}.
          </p>
        )}
        {offer.can_cancel && !offer.can_answer && mode === null && (
          <Button look="danger" className="mt-4" onClick={() => setMode("cancel")}>
            Cancel this {offer.state === "COMMITTED" ? "booking" : "offer"}
          </Button>
        )}

        {mode && (
          <form
            className="mt-4 max-w-md"
            onSubmit={(e) => {
              e.preventDefault();
              void finish();
            }}
          >
            {mode === "cancel" && (
              <p className="mb-3">
                This releases the items and the vehicle for everyone. The agent then looks for another match at once.
                You cannot undo it.
              </p>
            )}
            <Field label="Reason">
              <input className={inputStyle} value={reason} maxLength={200} required autoFocus onChange={(e) => setReason(e.target.value)} />
            </Field>
            <div className="mt-4 flex flex-wrap gap-3">
              <Button type="submit" look="danger" busy={busy}>
                {mode === "cancel" ? "Cancel it" : "Send refusal"}
              </Button>
              <Button onClick={() => setMode(null)}>Go back</Button>
            </div>
          </form>
        )}
        <Problem error={error} />
        {mode === null && role !== "reviewer" && <Talk offer={offer} />}
        <p className="mt-4 text-sm text-soft">
          Terms <span className="font-mono">{offer.terms_hash.slice(0, 12)}</span>, policy version {offer.policy_version}
          {offer.needs_review && ". Above the automatic cost limit, so a reviewer has to approve"}
          {offer.state === "PENDING_ACCEPTANCES" && waitingFor.length > 0 && !offer.can_answer && !mine?.decision
            ? `. Waiting for ${waitingFor.map(word).join(", ").toLowerCase()}`
            : ""}
        </p>
      </article>
    </Card>
  );
}
