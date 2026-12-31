"use client";

import { Plus } from "lucide-react";
import { useState } from "react";
import type { Slot } from "@/lib/api";
import { aed, fromInput, kg, toInput, untilText } from "@/lib/format";
import { useOperation, useWrite } from "@/lib/use-operation";
import { useZoneClock } from "./screen";
import { Button, Card, Empty, Facts, Field, ICON, inputStyle, Problem, Section, State } from "./ui";

export function Slots() {
  const { snap } = useOperation();
  return (
    <Section title="Your vehicle times" note="A confirmed time becomes a booking only when everyone accepts an offer">
      <NewSlot />
      {snap.slots.length === 0 ? (
        <Empty>No vehicle times yet</Empty>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {snap.slots.map((s) => (
            <SlotCard key={s.id} slot={s} />
          ))}
        </div>
      )}
    </Section>
  );
}

function SlotCard({ slot }: { slot: Slot }) {
  const { snap } = useOperation();
  const { send, busy, error } = useWrite();
  const time = useZoneClock();
  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <h3 className="font-medium">
          {slot.vehicle}, time {slot.code}
        </h3>
        <State code={slot.held_by ? "HELD" : slot.state} label={slot.held_by ? `Held for ${slot.held_by}` : undefined} />
      </div>
      <Facts
        columns={1}
        items={[
          ["Vehicle busy", `${time(slot.block_start)} to ${time(slot.block_end)}`],
          ["Loading", `Gate ${slot.gate_code}, ${time(slot.loading_start)}, ${slot.loading_minutes} min`],
          ["Can go to", slot.destinations.join(", ")],
          ["Carries up to", `${kg(slot.max_weight_g)}, ${slot.max_volume_l} litres, ${slot.max_length_mm} mm long`],
          ["Price", `${aed(slot.quote_fils)}, ${untilText(snap.operation.now, slot.quote_expires_at, "expired")}`],
        ]}
      />
      {slot.state === "DRAFT" && (
        <Button look="primary" className="mt-4" busy={busy} onClick={() => void send(`/carrier-slots/${slot.id}/confirm`, { version: slot.version })}>
          Confirm this time
        </Button>
      )}
      <Problem error={error} />
    </Card>
  );
}

function NewSlot() {
  const { session, snap } = useOperation();
  const { send, busy, error } = useWrite();
  const [open, setOpen] = useState(false);
  const now = toInput(snap.operation.now, snap.operation.timezone);
  const [f, setF] = useState({
    vehicle: "", destinations: "", block_start: now, block_end: "", loading_start: "", loading_minutes: "20",
    unloading_minutes: "20", max_weight: "", max_volume: "", max_length: "", quote: "", quote_expires_at: "",
  });
  if (!open) {
    return (
      <div className="mb-4">
        <Button onClick={() => setOpen(true)}>
          <Plus {...ICON} />
          Add a vehicle time
        </Button>
      </div>
    );
  }
  const text = (key: keyof typeof f, label: string, type = "text", hint?: string) => (
    <Field label={label} hint={hint}>
      <input
        className={inputStyle}
        required
        type={type}
        min={type === "number" ? 0 : undefined}
        step={type === "number" ? "any" : undefined}
        value={f[key]}
        onChange={(e) => setF((v) => ({ ...v, [key]: e.target.value }))}
      />
    </Field>
  );
  return (
    <Card className="mb-4">
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          const done = await send(`/operations/${session.operation_id}/carrier-slots`, {
            vehicle: f.vehicle,
            destinations: f.destinations.split(",").map((x) => x.trim()).filter(Boolean),
            block_start: fromInput(f.block_start),
            block_end: fromInput(f.block_end),
            loading_start: fromInput(f.loading_start),
            loading_minutes: Number(f.loading_minutes),
            unloading_minutes: Number(f.unloading_minutes),
            max_weight_g: Math.round(Number(f.max_weight) * 1000),
            max_volume_l: Number(f.max_volume),
            max_length_mm: Number(f.max_length),
            quote_fils: Math.round(Number(f.quote) * 100),
            quote_expires_at: fromInput(f.quote_expires_at),
          });
          if (done) setOpen(false);
        }}
      >
        <div className="grid gap-4 sm:grid-cols-2">
          {text("vehicle", "Vehicle", "text", "Use the same name for the same vehicle")}
          {text("destinations", "Can go to", "text", "Separate places with commas")}
          {text("block_start", "Vehicle busy from", "datetime-local")}
          {text("block_end", "Vehicle busy until", "datetime-local")}
          {text("loading_start", "Loading starts", "datetime-local")}
          {text("loading_minutes", "Loading takes, minutes", "number")}
          {text("unloading_minutes", "Unloading takes, minutes", "number")}
          {text("max_weight", "Carries up to, kg", "number")}
          {text("max_volume", "Room for, litres", "number")}
          {text("max_length", "Longest item, mm", "number")}
          {text("quote", "Price, AED", "number")}
          {text("quote_expires_at", "Price valid until", "datetime-local")}
        </div>
        <div className="mt-4 flex flex-wrap gap-3">
          <Button type="submit" look="primary" busy={busy}>
            Save as a draft
          </Button>
          <Button onClick={() => setOpen(false)}>Close</Button>
        </div>
        <Problem error={error} />
      </form>
    </Card>
  );
}
