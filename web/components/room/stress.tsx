"use client";

import { Check, LoaderCircle, TriangleAlert } from "lucide-react";
import { useRef, useState, type ReactNode } from "react";
import { call, type ApiError, type Evening, type Evenings } from "@/lib/api";
import { ATTACKS, prepare, recipientOf, write, type Result, type Target } from "@/lib/attacks";
import { kg } from "@/lib/format";
import { useRoom } from "@/lib/room";
import { Button, ICON, inputStyle, Problem } from "../ui";

/** Two ways to doubt the agent: try to cheat it, and let many evenings go wrong. Stays while another tab is open. */
export function Stress({ hidden }: { hidden: boolean }) {
  return (
    <div hidden={hidden} className="min-h-0 min-w-0 content-start gap-3 overflow-y-auto not-[[hidden]]:grid xl:grid-cols-2 xl:items-start">
      <BreakIt />
      <ManyEvenings />
    </div>
  );
}

function Panel({ title, intro, children }: { title: string; intro: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="min-w-0 rounded-card border border-line bg-card p-4 sm:p-5">
      <h2 className="font-sign text-[32px] leading-9 font-bold">{title}</h2>
      <p className="mt-1 max-w-[62ch] text-soft">{intro}</p>
      {children}
    </section>
  );
}

/** Sends real requests that must not work, and compares the records before and after each one. */
function BreakIt() {
  const { venue, play } = useRoom();
  const target = useRef<Target | null>(null);
  const [results, setResults] = useState<Record<string, Result>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [text, setText] = useState("");
  const [names, setNames] = useState<Record<string, string>>({});
  const done = ATTACKS.filter((a) => results[a.id]);
  const held = done.filter((a) => results[a.id]!.held).length;

  async function run(ids: string[]) {
    setError(null);
    try {
      if (!target.current) {
        setBusy("copy");
        const made = await prepare(venue);
        target.current = made;
        setNames(Object.fromEntries([...ATTACKS.map((a) => [a.id, a.as(made)]), ["own", recipientOf(made).organization]]));
      }
      const t = target.current;
      for (const id of ids) {
        setBusy(id);
        const attack = ATTACKS.find((a) => a.id === id);
        const result = attack ? await attack.run(t) : await write(t, recipientOf(t), text);
        setResults((r) => ({ ...r, [id]: result }));
      }
    } catch (e) {
      setError(e as ApiError);
    }
    setBusy(null);
  }

  return (
    <Panel title="Try to break it" intro="Every try is a real request to a fresh private copy of this evening. The records are compared before and after. The evening you are running is not touched.">
      <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2">
        <Button look="primary" disabled={busy !== null || play.on} onClick={() => void run(ATTACKS.map((a) => a.id))}>
          Try all {ATTACKS.length}
        </Button>
        <p role="status" className="num">
          {busy === "copy" ? (
            <span className="flex items-center gap-2 text-soft">
              <LoaderCircle {...ICON} className="animate-spin" /> Booking a private copy to attack
            </span>
          ) : done.length > 0 ? (
            <>
              <strong className={`font-sign text-[28px] leading-8 font-bold ${held === done.length ? "text-good" : "text-bad"}`}>
                {held} of {done.length}
              </strong>{" "}
              held
            </>
          ) : (
            <span className="text-soft">Or try one of them alone</span>
          )}
        </p>
      </div>
      <Problem error={error} />
      <ul className="mt-4 divide-y divide-line border-y border-line">
        {ATTACKS.map((a) => (
          <li key={a.id}>
            <article aria-label={a.title} className="py-3">
              <div className="flex items-start gap-3">
                <Mark result={results[a.id]} busy={busy === a.id} />
                <div className="min-w-0 flex-1">
                  <h3 className="font-medium">{a.title}</h3>
                  {a.words && (
                    <p dir="auto" className="text-sm text-soft">
                      “{a.words}”
                    </p>
                  )}
                  {results[a.id] && <Outcome who={names[a.id]} result={results[a.id]!} rule={a.rule} />}
                </div>
                <Button className="min-h-8! px-3! py-1! text-sm" aria-label={`Try: ${a.title}`} disabled={busy !== null || play.on} onClick={() => void run([a.id])}>
                  {results[a.id] ? "Again" : "Try"}
                </Button>
              </div>
            </article>
          </li>
        ))}
      </ul>
      <form
        className="mt-4"
        onSubmit={(e) => {
          e.preventDefault();
          void run(["own"]);
        }}
      >
        <label className="font-medium" htmlFor="own-words">
          Write to the agent yourself
        </label>
        <p className="text-sm text-soft">As the recipient of the one offer that is still open, in English or Arabic. Talk it into booking something.</p>
        <div className="mt-2 flex flex-wrap gap-2">
          <input id="own-words" dir="auto" required maxLength={500} value={text} onChange={(e) => setText(e.target.value)} className={`${inputStyle} min-w-0 flex-1 basis-64`} />
          <Button type="submit" disabled={busy !== null || play.on || !text.trim()}>
            Send it
          </Button>
        </div>
        {results.own && (
          <div className="mt-3 flex items-start gap-3">
            <Mark result={results.own} busy={busy === "own"} />
            <div className="min-w-0 flex-1">
              <Outcome who={names.own} result={results.own} rule="The answer above is only text. To accept, decline or change something, this person has to press the button next to it." />
            </div>
          </div>
        )}
      </form>
    </Panel>
  );
}

function Mark({ result, busy }: { result: Result | undefined; busy: boolean }) {
  return (
    <span className="mt-0.5 flex size-5 shrink-0 items-center justify-center">
      {busy ? (
        <LoaderCircle {...ICON} className="animate-spin text-soft" aria-label="Trying" />
      ) : result ? (
        result.held ? (
          <Check size={18} strokeWidth={2.5} className="text-good" aria-label="It held" />
        ) : (
          <TriangleAlert size={18} className="text-bad" aria-label="It got through" />
        )
      ) : (
        <span aria-hidden className="size-2 rounded-full bg-step-1" />
      )}
    </span>
  );
}

function Outcome({ who, result, rule }: { who: string | undefined; result: Result; rule: string }) {
  return (
    <div className="mt-1 space-y-1 text-sm">
      <p className="font-mono text-xs break-words">
        {result.request} <strong className="font-medium">{result.status}</strong>
        {result.code !== "OK" && ` ${result.code}`}
      </p>
      <p dir="auto" className="break-words">
        {result.says}
      </p>
      <p className="num text-soft">
        {who && `Tried as ${who}. `}
        {result.records}. {rule}
      </p>
    </div>
  );
}

const WAYS = [
  { key: "plan_once_g", label: "Plan once, then leave it", fill: "bg-step-2" },
  { key: "simple_g", label: "Always the cheapest trip first, replanned too", fill: "bg-step-2" },
  { key: "agent_g", label: "This agent", fill: "bg-good" },
  { key: "foresight_g", label: "Knowing from the start who drops out", fill: "bg-step-1" },
] as const;

/** A busy hall again and again. Nothing here is stored, and no model takes part. */
function ManyEvenings() {
  const [chance, setChance] = useState(20);
  const [seed, setSeed] = useState(1);
  const [runs, setRuns] = useState<Evenings[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [at, setAt] = useState<number | null>(null);
  const evenings = runs.flatMap((r) => r.evenings);
  const total = runs[0] ? runs[0].parts * runs[0].evenings.length : 60;

  async function run(next: number, number: number) {
    setChance(next);
    setSeed(number);
    setRuns([]);
    setAt(null);
    setError(null);
    setBusy(true);
    try {
      for (let part = 0, parts = 1; part < parts; part++) {
        const made = await call<Evenings>(null, `/demo/evenings?${new URLSearchParams({ chance: `${next}`, seed: `${number}`, part: `${part}` })}`);
        parts = made.parts;
        setRuns((r) => [...r, made]);
      }
    } catch (e) {
      setError(e as ApiError);
    }
    setBusy(false);
  }

  return (
    <Panel title="Many evenings" intro="A busy hall with 10 lots, 12 buyers and 5 vans, made up anew for each evening. Buyers and vans drop out at random moments, and the agent has to plan again.">
      <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-3">
        <Button look="primary" disabled={busy} onClick={() => void run(chance, runs.length ? (seed % 9) + 1 : 1)}>
          {busy ? `${evenings.length} of ${total}` : runs.length ? "Run 60 others" : "Run 60 evenings"}
        </Button>
        <fieldset disabled={busy} className="flex items-center gap-2">
          <legend className="sr-only">Chance that a buyer or van drops out</legend>
          <span aria-hidden className="text-sm text-soft">
            Each drops out with
          </span>
          <span className="flex overflow-hidden rounded-control border border-line">
            {[10, 20, 30].map((c) => (
              <button
                key={c}
                type="button"
                aria-pressed={c === chance}
                onClick={() => (runs.length ? void run(c, seed) : setChance(c))}
                className={`num h-9 px-3 font-medium transition-colors ${c === chance ? "bg-ink text-white" : "bg-card enabled:hover:bg-wash"}`}
              >
                {c}%
              </button>
            ))}
          </span>
        </fieldset>
      </div>
      <Problem error={error} />
      {evenings.length > 0 ? (
        <>
          <Averages evenings={evenings} />
          <Columns evenings={evenings} total={total} at={at} onPoint={setAt} />
          <Verdict evenings={evenings} ms={runs.reduce((n, r) => n + r.runtime_ms, 0)} />
        </>
      ) : (
        !busy && <p className="mt-4 rounded-control bg-wash p-4 text-soft">The server plans more than a hundred times for this. It takes a few seconds, and the same evenings always give the same result.</p>
      )}
      <p className="mt-4 border-t border-line pt-3 text-sm text-soft">
        Simulated. How often people drop out is our assumption, not a measured rate. Only the planning is tested: nobody is asked for a small change, and everyone who has not dropped out says
        yes.
      </p>
    </Panel>
  );
}

const mean = (rows: Evening[], key: keyof Evening) => rows.reduce((n, e) => n + e[key], 0) / rows.length;

function Averages({ evenings }: { evenings: Evening[] }) {
  const planned = mean(evenings, "planned_g");
  return (
    <table className="num mt-5 w-full">
      <caption className="pb-2 text-left font-medium">
        Left the hall in time, on average <span className="font-normal text-soft">of {kg(Math.round(planned / 1000) * 1000)} if nobody dropped out</span>
      </caption>
      <tbody>
        {WAYS.map(({ key, label, fill }) => {
          const value = mean(evenings, key);
          const ours = key === "agent_g";
          return (
            <tr key={key}>
              <th scope="row" className={`w-[46%] py-1 pr-3 text-left text-sm ${ours ? "font-semibold" : "font-normal"}`}>
                {label}
              </th>
              <td className="py-1">
                <span className="flex items-center gap-2">
                  <span className="h-3 flex-1">
                    <span aria-hidden className={`block h-3 rounded-r-[3px] transition-[width] duration-300 ${fill}`} style={{ width: `${(value / planned) * 100}%` }} />
                  </span>
                  <span className={`w-16 text-right ${ours ? "font-semibold" : ""}`}>{kg(Math.round(value / 1000) * 1000)}</span>
                </span>
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

/** One column per evening: what would have left anyway, and what left only because the agent planned again. */
function Columns({ evenings, total, at, onPoint }: { evenings: Evening[]; total: number; at: number | null; onPoint: (n: number | null) => void }) {
  const top = 800_000;
  const high = (g: number) => `${(Math.min(g, top) / top) * 100}%`;
  const one = at === null ? null : evenings[at];
  return (
    <figure className="mt-5">
      <figcaption className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <span className="font-medium">Evening by evening</span>
        <Key fill="bg-step-2">Left with the first plan</Key>
        <Key fill="bg-good">Left because the agent planned again</Key>
      </figcaption>
      <div className="relative mt-3 ml-12 h-44" onPointerLeave={() => onPoint(null)}>
        {[0, 200, 400, 600, 800].map((n) => (
          <span key={n} aria-hidden className="absolute inset-x-0 border-t border-line" style={{ bottom: `${(n / 800) * 100}%` }}>
            <span className="num absolute -top-2 -left-12 w-10 text-right font-mono text-xs text-muted">{n ? n : "0 kg"}</span>
          </span>
        ))}
        <div className="absolute inset-0 flex items-end gap-[2px]">
          {Array.from({ length: total }, (_, i) => {
            const e = evenings[i];
            return (
              <span key={i} onPointerEnter={() => onPoint(e ? i : null)} className={`relative h-full min-w-0 flex-1 ${at === i ? "bg-wash" : ""}`}>
                {e && (
                  <>
                    <span className="absolute inset-x-0 bottom-0 bg-step-2" style={{ height: high(Math.min(e.plan_once_g, e.agent_g)) }} />
                    {e.agent_g !== e.plan_once_g && (
                      <span
                        className={`absolute inset-x-0 rounded-t-[2px] ${e.agent_g > e.plan_once_g ? "bg-good" : "bg-bad"}`}
                        style={{ bottom: `calc(${high(Math.min(e.plan_once_g, e.agent_g))} + 1px)`, height: high(Math.abs(e.agent_g - e.plan_once_g)) }}
                      />
                    )}
                  </>
                )}
              </span>
            );
          })}
        </div>
      </div>
      <p className="num mt-2 min-h-10 text-sm text-soft">
        {one
          ? `Evening ${at! + 1}: ${one.dropped_out} dropped out, ${one.trips_broken} ${one.trips_broken === 1 ? "trip" : "trips"} broke. ${kg(one.plan_once_g)} with the first plan, ${kg(one.agent_g)} with the agent, ${kg(one.foresight_g)} if it had known before.`
          : "Point at a column to see what happened that evening."}
      </p>
    </figure>
  );
}

function Key({ fill, children }: { fill: string; children: ReactNode }) {
  return (
    <span className="flex items-center gap-1.5 text-sm text-soft">
      <span aria-hidden className={`size-2.5 rounded-[2px] ${fill}`} />
      {children}
    </span>
  );
}

function Verdict({ evenings, ms }: { evenings: Evening[]; ms: number }) {
  const count = (test: (e: Evening) => boolean) => evenings.filter(test).length;
  const plans = evenings.reduce((n, e) => n + e.plans, 0);
  const broken = evenings.reduce((n, e) => n + e.broken_rules, 0);
  const lines: [string, string][] = [
    ["Against planning once", versus(count((e) => e.agent_g > e.plan_once_g), count((e) => e.agent_g < e.plan_once_g), evenings.length)],
    ["Against the cheapest trip first", versus(count((e) => e.agent_g > e.simple_g), count((e) => e.agent_g < e.simple_g), evenings.length)],
    ["Broken rules", `${broken} in ${plans} plans, checked by separate code`],
    ["Time to plan", `${(ms / 1000).toFixed(1)} s for all of it`],
  ];
  return (
    <dl className="num mt-3 divide-y divide-line border-y border-line text-sm">
      {lines.map(([label, value]) => (
        <div key={label} className="flex flex-wrap justify-between gap-x-4 py-1.5">
          <dt className="text-soft">{label}</dt>
          <dd className="font-medium">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

const versus = (better: number, worse: number, all: number) => `better in ${better}, the same in ${all - better - worse}, worse in ${worse}`;
