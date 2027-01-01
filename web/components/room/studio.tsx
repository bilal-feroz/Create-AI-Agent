"use client";

import { CircleAlert, CircleCheck, ExternalLink, Play, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState, type ReactNode } from "react";
import { enterLink, type Persona, type Snapshot } from "@/lib/api";
import { clock, word } from "@/lib/format";
import { useRoom } from "@/lib/room";
import { cancelSteps, openSteps, troubleStep, type Step } from "@/lib/script";
import { useOperation, useWrite } from "@/lib/use-operation";
import { JoinByPhone } from "../join";
import { Button, Disclosure, ICON, linkStyle, Problem } from "../ui";

/** Everything that exists only because this is a demo: acting for the other people, and the scenario clock. */
export function Studio() {
  const { studio } = useRoom();
  return (
    <AnimatePresence>
      {studio.open && (
        <motion.aside
          aria-label="Play a person"
          initial={{ x: 40, opacity: 0 }}
          animate={{ x: 0, opacity: 1 }}
          exit={{ x: 40, opacity: 0 }}
          transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
          className="fixed top-12 right-0 bottom-0 z-40 flex w-full max-w-[420px] flex-col border-l border-line bg-card shadow-[-8px_0_32px_rgb(25_27_28/0.14)]"
        >
          <div className="flex items-start justify-between gap-4 border-b border-line py-3 pr-3 pl-5">
            <div>
              <h2 className="font-sign text-[26px] leading-8 font-bold">Play a person</h2>
              <p className="text-sm text-soft">Synthetic demo: made-up companies, no actual venue access or transport booked. The agent and its records are real.</p>
            </div>
            <button type="button" aria-label="Close this panel" onClick={() => studio.set(false)} className="rounded-control p-2 hover:bg-wash">
              <X size={18} aria-hidden />
            </button>
          </div>
          <div className="flex-1 space-y-6 overflow-y-auto p-5">
            <Controls />
          </div>
        </motion.aside>
      )}
    </AnimatePresence>
  );
}

function Controls() {
  const { snap } = useOperation();
  const { people, scenario, play } = useRoom();
  const { run, busy, log } = useSteps();
  const steps = openSteps(snap, people);
  const trouble = steps.length ? undefined : troubleStep(snap, people, scenario);
  const cancels = cancelSteps(snap, people).filter((s) => s.id.replace("-recipient-cancel", "-trouble") !== trouble?.id);
  const over = !["DRAFT", "ACTIVE", "PAUSED"].includes(snap.operation.state);
  const id = snap.operation.id;
  return (
    <>
      <Part title="Next step">
        <p className="text-soft">{nextStep(snap, steps.length, trouble)}</p>
        {trouble && (
          <Button look="primary" className="mt-3 w-full" busy={busy} onClick={() => void run([trouble])}>
            {trouble.what}
          </Button>
        )}
        {steps.length > 1 && (
          <Button look="primary" className="mt-3 w-full" busy={busy} onClick={() => void run(steps)}>
            Do all {steps.length} as those people
          </Button>
        )}
        {steps.length > 0 && (
          <ul className="mt-2 max-h-72 divide-y divide-line overflow-y-auto">
            {steps.map((s) => (
              <StepRow key={s.id} step={s} operationId={id} busy={busy} onRun={() => void run([s])} label="Do it" />
            ))}
          </ul>
        )}
        <ul aria-live="polite" className="space-y-1 text-sm not-empty:mt-3">
          {log.map((line) => (
            <li key={line.id} className={`flex gap-2 ${line.ok ? "text-good" : "text-bad"}`}>
              {line.ok ? <CircleCheck {...ICON} className="mt-0.5 shrink-0" /> : <CircleAlert {...ICON} className="mt-0.5 shrink-0" />}
              {line.text}
            </li>
          ))}
        </ul>
        {!over && (
          <Button className="mt-3 w-full" onClick={play.start} disabled={busy || play.on}>
            <Play size={14} fill="currentColor" aria-hidden />
            Play the rest by itself
          </Button>
        )}
      </Part>
      <Part title="Scenario clock">
        <Clock next={steps.length === 0 && !trouble} />
      </Part>
      {cancels.length > 0 && (
        <Part title="Make someone else cancel">
          <ul className="divide-y divide-line">
            {cancels.map((s) => (
              <StepRow key={s.id} step={s} operationId={id} busy={busy} onRun={() => void run([s])} label="Cancel" />
            ))}
          </ul>
        </Part>
      )}
      <Part title="Play a person yourself">
        <JoinByPhone people={people} />
        <Disclosure title="Everyone's pages" className="mt-2">
          <ul className="divide-y divide-line">
            {people
              .filter((p) => p.role !== "coordinator")
              .map((p) => (
                <li key={p.handle} className="py-2">
                  <PageLink who={p} operationId={id} />
                  <span className="block text-sm text-soft">{roleText(p)}</span>
                </li>
              ))}
          </ul>
        </Disclosure>
      </Part>
      <Part title="Start over">
        <Reset />
      </Part>
    </>
  );
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title}>
      <h3 className="mb-1 font-semibold">{title}</h3>
      {children}
    </section>
  );
}

/** One line that always says what to do now. */
function nextStep({ operation: op, system }: Snapshot, waiting: number, trouble: Step | undefined): string {
  if (op.state === "DRAFT") return "Start the agent. It looks for matches and sends the offers.";
  if (op.state === "PAUSED") return "The agent is paused. Resume it in the bar at the top.";
  if (waiting > 0) return "These people have to act. Open someone's page and do it yourself, or let the script do it with their account.";
  if (system.tasks_waiting > 0) return "The agent is working on it";
  if (trouble) return "Everything is booked. Now let something go wrong and watch the agent find another way before the trucks load.";
  if (op.next_due) return "Nobody has to act at this moment. Move the clock to the next event.";
  return "The venue is closed. Evidence and costs show what was really received.";
}

function PageLink({ who, operationId }: { who: Persona; operationId: string }) {
  return (
    <a href={enterLink(operationId, who.handle)} target="_blank" rel="noopener" className={`${linkStyle} inline-flex items-center gap-2`}>
      {who.name}
      <ExternalLink {...ICON} className="text-muted" />
    </a>
  );
}

function StepRow({ step, operationId, busy, onRun, label }: { step: Step; operationId: string; busy: boolean; onRun: () => void; label: string }) {
  return (
    <li className="flex items-center justify-between gap-3 py-2">
      <span className="min-w-0">
        <PageLink who={step.who} operationId={operationId} />
        <span className="block text-sm text-soft">{step.what}</span>
      </span>
      <Button disabled={busy} onClick={onRun} aria-label={`${step.what} as ${step.who.name}`}>
        {label}
      </Button>
    </li>
  );
}

type Line = { id: number; ok: boolean; text: string };

function useSteps() {
  const { refresh } = useOperation();
  const [busy, setBusy] = useState(false);
  const [log, setLog] = useState<Line[]>([]);
  async function run(steps: Step[]) {
    setBusy(true);
    setLog([]);
    for (const [id, step] of steps.entries()) {
      const name = `${step.who.name}: ${step.what}`;
      try {
        await step.run();
        setLog((l) => [...l, { id, ok: true, text: name }]);
      } catch (e) {
        setLog((l) => [...l, { id, ok: false, text: `${name}. Refused: ${(e as Error).message}` }]);
      }
    }
    await refresh();
    setBusy(false);
  }
  return { run, busy, log };
}

/** `next` marks moving the clock as the thing to do now, when nobody has to act. */
function Clock({ next }: { next: boolean }) {
  const { snap } = useOperation();
  const { send, busy, error } = useWrite();
  const { operation: op } = snap;
  const move = (how: object) => void send("/demo/clock/advance", { operation_id: op.id, ...how });
  if (op.state === "DRAFT") return <p className="text-soft">You can move the clock once the agent has started</p>;
  return (
    <>
      <p className="text-soft">
        It stands at <strong className="num font-semibold text-ink">{clock(op.now, op.timezone)}</strong> and only moves when you move it.
        {op.next_due && ` Next: ${op.next_due.label.charAt(0).toLowerCase() + op.next_due.label.slice(1)} at ${clock(op.next_due.at, op.timezone)}`}
      </p>
      <div className="mt-3 flex flex-wrap gap-2">
        <Button look={next && op.next_due ? "primary" : "plain"} disabled={busy || !op.next_due} onClick={() => move({ to_next_due: true })}>
          {op.next_due ? `Go to ${clock(op.next_due.at, op.timezone)}` : "Nothing scheduled"}
        </Button>
        <Button disabled={busy} onClick={() => move({ minutes: 5 })}>
          5 min later
        </Button>
      </div>
      <Problem error={error} />
    </>
  );
}

function Reset() {
  const { snap } = useOperation();
  const { send, busy, error } = useWrite();
  const { studio, play, pick } = useRoom();
  return (
    <>
      <p className="text-soft">Deletes what was done in this demo and puts the first records back</p>
      <Button
        look="danger"
        className="mt-3"
        busy={busy}
        disabled={play.on}
        onClick={async () => {
          if (!(await send("/demo/reset", { operation_id: snap.operation.id }))) return;
          pick(null);
          studio.set(false);
        }}
      >
        Reset this scenario
      </Button>
      <Problem error={error} />
    </>
  );
}

const roleText = (p: Persona) => `${word(p.role)}, ${p.organization}`;
