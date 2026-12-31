"use client";

import { useState } from "react";
import type { Shipment } from "@/lib/api";
import { kg, minutesBetween, word } from "@/lib/format";
import { useOperation, useWrite } from "@/lib/use-operation";
import { useZoneClock } from "./screen";
import { Button, Card, Facts, Field, inputStyle, Problem, State } from "./ui";

/** Pickup and delivery. Two people confirm each step separately, with a code that is handed over in person. */
export function HandoverCard({ shipment }: { shipment: Shipment }) {
  const time = useZoneClock();
  return (
    <Card>
      <article aria-label={`Handover of lot ${shipment.lot}`}>
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="font-semibold">
            Lot {shipment.lot}: {shipment.quantity} × {shipment.item}
          </h3>
          <State code={shipment.state} />
        </div>
        <Facts
          items={[
            ["Load by", `Gate ${shipment.gate}, ${time(shipment.pickup_end)}`],
            ["Last safe pickup", time(shipment.latest_pickup)],
            ["Deliver by", `${shipment.destination}, ${time(shipment.delivery_end)}`],
            ["Vehicle", `${shipment.vehicle}, ${kg(shipment.mass_g)}`],
          ]}
        />
        <HandoverCode label="Pickup code" code={shipment.pickup_code} who="the driver at the gate" />
        <HandoverCode label="Delivery code" code={shipment.delivery_code} who="the driver at the door" />
        <NextStep shipment={shipment} />
        <EvidenceList shipment={shipment} />
      </article>
    </Card>
  );
}

function HandoverCode({ label, code, who }: { label: string; code: string | null; who: string }) {
  if (!code) return null;
  return (
    <p className="mt-4 rounded-box bg-wash px-4 py-3">
      {label}: <strong className="font-mono text-xl tracking-wider">{code}</strong>
      <span className="block text-soft">Tell it to {who} only when the items change hands.</span>
    </p>
  );
}

const STEPS = {
  pickup: { title: "Confirm the pickup", button: "Confirm pickup" },
  delivery: { title: "Confirm the delivery", button: "Confirm delivery" },
  installed: { title: "Confirm the installation", button: "Confirm installed" },
};

function NextStep({ shipment }: { shipment: Shipment }) {
  const { snap } = useOperation();
  const { send, busy, error } = useWrite();
  const time = useZoneClock();
  const role = snap.viewer.role;
  const step = shipment.next_step as keyof typeof STEPS | null;
  const ownCode = step === "pickup" ? shipment.pickup_code : shipment.delivery_code;
  const [form, setForm] = useState({ code: "", quantity: "", condition: "GOOD", use: "", note: "" });
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  if (!step) return null;
  const early =
    shipment.next_step_from !== null && minutesBetween(snap.operation.now, shipment.next_step_from) > 0
      ? shipment.next_step_from
      : null;
  const receiving = step === "delivery" && role === "recipient";
  const counted = Number(form.quantity);
  const differs = form.quantity !== "" && counted !== shipment.quantity;

  async function submit() {
    if (step === "installed") {
      await send(`/shipments/${shipment.id}/installed-attestation`, { note: form.note });
      return;
    }
    const body = {
      code: ownCode ?? form.code,
      lot_code: shipment.lot,
      quantity: counted,
      note: form.note || null,
      ...(receiving && {
        condition: form.condition,
        procurement_reference: shipment.procurement_reference,
        intended_use: form.use || null,
      }),
    };
    if (await send(`/shipments/${shipment.id}/${step}-attestation`, body)) {
      setForm({ code: "", quantity: "", condition: "GOOD", use: "", note: "" });
    }
  }

  return (
    <form
      className="mt-5 max-w-md space-y-3 border-t border-line pt-4"
      onSubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
    >
      <h4 className="font-semibold">{STEPS[step].title}</h4>
      {step === "installed" ? (
        <Field label="Where is it installed?" hint="Optional step. Without it the lot counts as received, not installed.">
          <input className={inputStyle} required maxLength={200} value={form.note} onChange={set("note")} />
        </Field>
      ) : (
        <>
          {ownCode === null && (
            <Field
              label={step === "pickup" ? "Pickup code from the supplier" : "Delivery code from the recipient"}
              hint="Ask for it in person. It is different for every booking."
            >
              <input
                className={`${inputStyle} font-mono uppercase`}
                required
                autoComplete="off"
                autoCapitalize="characters"
                value={form.code}
                onChange={set("code")}
              />
            </Field>
          )}
          <Field label="How many did you count?" hint={`Booked: ${shipment.quantity}`}>
            <input className={inputStyle} required inputMode="numeric" pattern="[0-9]+" value={form.quantity} onChange={set("quantity")} />
          </Field>
          {receiving && (
            <>
              <Field label="Condition on arrival">
                <select className={inputStyle} value={form.condition} onChange={set("condition")}>
                  <option value="GOOD">Good</option>
                  <option value="FAIR">Fair</option>
                  <option value="DAMAGED">Damaged</option>
                </select>
              </Field>
              <Field label="What will you use them for?" hint={`Purchase reference ${shipment.procurement_reference}`}>
                <input className={inputStyle} required maxLength={200} value={form.use} onChange={set("use")} />
              </Field>
            </>
          )}
          {(differs || (receiving && form.condition === "DAMAGED")) && (
            <>
              <p className="text-warn">
                This does not match the booking. It will be recorded as a dispute for a person to settle.
              </p>
              <Field label="What is different?">
                <input className={inputStyle} maxLength={500} value={form.note} onChange={set("note")} />
              </Field>
            </>
          )}
        </>
      )}
      <Button type="submit" look="primary" busy={busy} disabled={early !== null}>
        {STEPS[step].button}
      </Button>
      {early && <p className="text-soft">Possible from {time(early)}, when the work is planned to be done.</p>}
      <Problem error={error} />
    </form>
  );
}

export function EvidenceList({ shipment }: { shipment: Shipment }) {
  const time = useZoneClock();
  if (!shipment.evidence.length) return null;
  return (
    <ul className="mt-4 space-y-1 border-t border-line pt-3">
      {shipment.evidence.map((e) => (
        <li key={`${e.step}-${e.role}`}>
          <span className="num font-mono text-[13.5px]">{time(e.at)}</span> {e.by} confirmed {e.step}
          {e.step !== "installed" && `: ${e.quantity} counted`}
          {e.condition && `, ${word(e.condition).toLowerCase()} condition`}
          {e.intended_use && `, for ${e.intended_use}`}
          {e.note && `. ${e.note}`}
        </li>
      ))}
    </ul>
  );
}
