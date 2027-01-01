"use client";

import { Plus } from "lucide-react";
import { useEffect, useState } from "react";
import { call, type Demand, type Example, type Lot, type Submission } from "@/lib/api";
import { fromInput, modelName, toInput, word } from "@/lib/format";
import { useOperation, useWrite } from "@/lib/use-operation";
import { Button, Card, Check, Field, ICON, inputStyle, linkStyle, Problem } from "./ui";

type Kind = "text" | "time" | "yes" | "one" | "many" | "number";
type Input = { name: string; label: string; kind: Kind; options?: string[]; scale?: number; optional?: boolean };
type Values = Record<string, string | boolean | string[]>;

const CATEGORIES = [
  "DISPLAY_PANEL_NONSTRUCTURAL", "FREESTANDING_FURNITURE", "CARPET_TILE", "DISPLAY_COUNTER", "POWERED_SIGN",
  "STRUCTURAL_COMPONENT",
];

const MATERIALS = ["PLYWOOD", "MDF", "WOOD", "METAL", "PLASTIC", "TEXTILE", "MIXED"];

const SIZE: Input[] = [
  { name: "length_mm", label: "Length, mm", kind: "number" },
  { name: "width_mm", label: "Width, mm", kind: "number" },
  { name: "height_mm", label: "Height or thickness, mm", kind: "number" },
];

const LOT: Input[] = [
  { name: "title", label: "Name", kind: "text" },
  { name: "category", label: "Type", kind: "one", options: CATEGORIES },
  { name: "material", label: "Material", kind: "one", options: MATERIALS },
  { name: "quantity", label: "How many", kind: "number" },
  { name: "unit_mass_g", label: "Weight of one, kg", kind: "number", scale: 1000 },
  ...SIZE,
  { name: "packed_volume_l", label: "Packed volume, litres", kind: "number" },
  { name: "max_packed_length_mm", label: "Longest packed side, mm", kind: "number" },
  { name: "condition", label: "Condition", kind: "one", options: ["GOOD", "FAIR", "DAMAGED"] },
  { name: "asking_price_fils", label: "Price for the whole lot, AED", kind: "number", scale: 100 },
  { name: "ready_from", label: "Ready from", kind: "time" },
  { name: "available_until", label: "Available until", kind: "time" },
  { name: "branding", label: "Branding", kind: "one", options: ["UNBRANDED", "BRANDED"] },
  { name: "release_confirmed", label: "We own these items and release them", kind: "yes" },
  { name: "nonstructural_attested", label: "They carry no load and hold nothing up", kind: "yes" },
  { name: "nonhazardous_attested", label: "They contain nothing hazardous", kind: "yes" },
  { name: "powered", label: "They have wiring or electronics", kind: "yes" },
  { name: "brand_release_confirmed", label: "The brand owner agreed (only for branded items)", kind: "yes" },
];

const DEMAND: Input[] = [
  { name: "title", label: "Name", kind: "text" },
  { name: "category", label: "Type", kind: "one", options: CATEGORIES.slice(0, 4) },
  { name: "materials", label: "Materials you accept", kind: "many", options: MATERIALS },
  { name: "quantity", label: "How many", kind: "number" },
  ...SIZE,
  { name: "tol_length_mm", label: "Length may differ by, mm", kind: "number" },
  { name: "tol_width_mm", label: "Width may differ by, mm", kind: "number" },
  { name: "tol_height_mm", label: "Height may differ by, mm", kind: "number" },
  { name: "conditions", label: "Conditions you accept", kind: "many", options: ["GOOD", "FAIR"] },
  { name: "location", label: "Deliver to", kind: "text" },
  { name: "receive_from", label: "Receive from", kind: "time" },
  { name: "receive_until", label: "Receive until", kind: "time" },
  { name: "max_landed_cost_fils", label: "Most you can pay with delivery, AED", kind: "number", scale: 100 },
  { name: "procurement_reference", label: "Purchase reference", kind: "text" },
  { name: "handling_confirmed", label: "Someone will be there to receive and handle them", kind: "yes" },
];

/** A message gives one tolerance for all three sides. */
function readingOf(input: Input, draft: Submission | null) {
  return draft?.fields[input.name.startsWith("tol_") ? "tolerance_mm" : input.name];
}

/** The value a person starts from: what was confirmed before, else what was read from the text. */
function start(input: Input, record: Lot | Demand, draft: Submission | null): Values[string] {
  const read = readingOf(input, draft);
  const saved = (record as unknown as Record<string, unknown>)[input.name];
  const empty = saved === null || saved === undefined || (Array.isArray(saved) && saved.length === 0);
  const value = empty ? read?.value : saved;
  if (input.kind === "yes") return value === true;
  if (input.kind === "many") return Array.isArray(value) ? (value as string[]) : value ? [String(value)] : [];
  if (value === null || value === undefined) return "";
  if (input.kind === "time") return toInput(String(value));
  if (input.kind === "number") return String(Number(value) / (input.scale ?? 1));
  return String(value);
}

function parse(input: Input, value: Values[string]): unknown {
  if (input.kind === "yes" || input.kind === "many") return value;
  if (value === "") return null;
  if (input.kind === "time") return fromInput(String(value));
  if (input.kind === "number") return Math.round(Number(value) * (input.scale ?? 1));
  return value;
}

/** Check and confirm the facts of one lot or need. The exact words behind each value are shown beside it. */
export function FactsForm({ kind, record, onDone }: { kind: "lot" | "demand"; record: Lot | Demand; onDone: () => void }) {
  const inputs = kind === "lot" ? LOT : DEMAND;
  const draft = record.submission;
  const { send, busy, error } = useWrite();
  const [version] = useState(record.version);
  const [values, setValues] = useState<Values>(() =>
    Object.fromEntries(inputs.map((i) => [i.name, start(i, record, draft)])),
  );
  const set = (name: string, value: Values[string]) => setValues((v) => ({ ...v, [name]: value }));
  const outdated = record.version !== version;

  return (
    <form
      className="mt-5 border-t border-line pt-5"
      onSubmit={async (e) => {
        e.preventDefault();
        const facts = Object.fromEntries(inputs.map((i) => [i.name, parse(i, values[i.name] ?? "")]));
        const path = kind === "lot" ? `/lots/${record.id}/confirm` : `/demands/${record.id}/confirm`;
        if (await send(path, { version, facts })) onDone();
      }}
    >
      {draft && <SourceText draft={draft} />}
      <div className="grid gap-4 sm:grid-cols-2">
        {inputs
          .filter((i) => i.kind !== "yes")
          .map((i) => (
            <FactInput key={i.name} input={i} value={values[i.name] ?? ""} draft={draft} onChange={(v) => set(i.name, v)} />
          ))}
      </div>
      <fieldset className="mt-4">
        <legend className="font-medium">You confirm</legend>
        {inputs
          .filter((i) => i.kind === "yes")
          .map((i) => (
            <Check key={i.name} label={i.label} checked={values[i.name] === true} onChange={(v) => set(i.name, v)} />
          ))}
      </fieldset>
      {outdated && <p className="mt-3 text-warn">This record changed while you were editing. Close the form and open it again.</p>}
      <div className="mt-4 flex flex-wrap gap-3">
        <Button type="submit" look="primary" busy={busy} disabled={outdated}>
          Confirm these facts
        </Button>
        <Button onClick={onDone}>Close</Button>
      </div>
      <Problem error={error} />
    </form>
  );
}

function origin(read: Submission["fields"][string], photo = false): string {
  if (read.status === "read") return `From ${photo ? "your note" : "the text"}: “${read.span}”`;
  if (read.status === "seen") return "Seen in the photo, please check";
  if (read.status === "conflict") return photo ? "The note and the photo do not agree" : "The text gives two different values";
  return photo ? "Not in the photo or the note" : "Not in the text";
}

function FactInput({
  input,
  value,
  draft,
  onChange,
}: {
  input: Input;
  value: Values[string];
  draft: Submission | null;
  onChange: (value: Values[string]) => void;
}) {
  const read = readingOf(input, draft);
  const hint = read && (
    <span dir="auto">
      {origin(read, draft?.from_photo)}
    </span>
  );
  if (input.kind === "many") {
    const chosen = value as string[];
    return (
      <fieldset>
        <legend className="mb-1 font-medium">{input.label}</legend>
        <div className="flex flex-wrap gap-x-5">
          {input.options?.map((o) => (
            <Check key={o} label={word(o)} checked={chosen.includes(o)} onChange={(on) => onChange(on ? [...chosen, o] : chosen.filter((x) => x !== o))} />
          ))}
        </div>
        {hint && <span className="text-sm text-soft">{hint}</span>}
      </fieldset>
    );
  }
  const common = {
    className: inputStyle,
    value: String(value),
    onChange: (e: { target: { value: string } }) => onChange(e.target.value),
  };
  return (
    <Field label={input.label} hint={hint}>
      {input.kind === "one" ? (
        <select {...common}>
          <option value="">Choose</option>
          {input.options?.map((o) => (
            <option key={o} value={o}>
              {word(o)}
            </option>
          ))}
        </select>
      ) : input.kind === "time" ? (
        <input type="datetime-local" {...common} />
      ) : input.kind === "number" ? (
        <input type="number" min={0} step={input.scale ? 1 / input.scale : 1} inputMode="decimal" {...common} />
      ) : (
        <input maxLength={200} {...common} />
      )}
    </Field>
  );
}

function readBy(parser: string): string {
  const model = parser.match(/^live:([^:]+)(:failed)?$/);
  if (!model) return "read by fixed rules";
  return model[2] ? `not read, ${modelName(model[1])} gave no usable answer` : `read by ${modelName(model[1])}`;
}

/** The original message with the words that were used marked in place. */
export function SourceText({ draft }: { draft: Submission }) {
  const marks = Object.values(draft.fields)
    .filter((f) => f.start !== null && f.end !== null)
    .map((f) => [f.start as number, f.end as number] as const)
    .sort((a, b) => a[0] - b[0]);
  const parts = [];
  let at = 0;
  for (const [from, to] of marks) {
    if (from < at) continue;
    parts.push(draft.text.slice(at, from), <mark key={from} className="rounded-[2px] bg-tape/35 text-ink">{draft.text.slice(from, to)}</mark>);
    at = to;
  }
  parts.push(draft.text.slice(at));
  return (
    <div className="mb-5 rounded-control bg-wash p-4">
      <p className="mb-1 text-sm text-soft">
        {draft.from_photo ? "From a photo, which was not kept" : "Original message"}, {readBy(draft.parser)}. Nothing here counts
        until a person confirms it.
      </p>
      {draft.text && (
        <p dir="auto" lang={draft.language} className="break-words whitespace-pre-line">
          {parts}
        </p>
      )}
      {draft.questions.length > 0 && (
        <ul className="mt-3 list-disc pl-5">
          {draft.questions.map((q) => (
            <li key={q}>{q}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Made-up messages to try, in the demo only. */
function useExamples(kind: "lot" | "demand", open: boolean): Example[] {
  const { snap } = useOperation();
  const [list, setList] = useState<Example[]>([]);
  const wanted = open && snap.system.app_mode === "demo";
  useEffect(() => {
    if (wanted) call<Example[]>(null, "/demo/examples").then(setList, () => undefined);
  }, [wanted]);
  return list.filter((x) => x.kind === kind);
}

/** Start a new lot or need, from a message or from an empty form. */
export function NewRecord({ kind }: { kind: "lot" | "demand" }) {
  const { session, snap } = useOperation();
  const { send, busy, error } = useWrite();
  const [open, setOpen] = useState(false);
  const examples = useExamples(kind, open);
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const noun = kind === "lot" ? "lot" : "need";
  if (!open) {
    return (
      <Button onClick={() => setOpen(true)}>
        <Plus {...ICON} />
        Add a {noun}
      </Button>
    );
  }
  return (
    <Card className="mb-4 w-full">
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          if (await send(`/operations/${session.operation_id}/${kind}s`, { title, text: text || null })) {
            setOpen(false);
            setTitle("");
            setText("");
          }
        }}
      >
        <Field label="Name">
          <input className={inputStyle} required autoFocus maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <Field
          label="Message in English or Arabic"
          hint={
            snap.system.llm_mode === "live"
              ? `Optional. ${modelName(snap.system.llm_model)} at Anthropic reads it and you check the facts. Leave out names and phone numbers.`
              : "Optional. Fixed rules pick out the facts and you check them. Leave out names and phone numbers."
          }
        >
          <textarea dir="auto" rows={5} maxLength={4000} className={inputStyle} value={text} onChange={(e) => setText(e.target.value)} />
        </Field>
        {examples.length > 0 && (
          <p className="flex flex-wrap gap-x-5">
            {examples.map((x) => (
              <button
                key={x.language}
                type="button"
                className={`${linkStyle} min-h-11 md:min-h-8`}
                onClick={() => {
                  setTitle(x.title);
                  setText(x.text);
                }}
              >
                Use an example in {x.language === "ar" ? "Arabic" : "English"}
              </button>
            ))}
          </p>
        )}
        <div className="flex flex-wrap gap-3">
          <Button type="submit" look="primary" busy={busy}>
            {text ? "Read the message" : `Create the ${noun}`}
          </Button>
          <Button onClick={() => setOpen(false)}>Close</Button>
        </div>
        <Problem error={error} />
      </form>
    </Card>
  );
}
