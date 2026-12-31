"use client";

import { CircleAlert, CircleCheck, ExternalLink } from "lucide-react";
import { useEffect, useState } from "react";
import { call, enterLink, type ApiError, type Persona } from "@/lib/api";
import { clock, word } from "@/lib/format";
import { cancelSteps, openSteps, type Step } from "@/lib/script";
import { useOperation, useWrite } from "@/lib/use-operation";
import { Button, Card, Disclosure, ICON, linkStyle, Problem, Section } from "./ui";

export function usePeople(): Persona[] {
  const { session } = useOperation();
  const [people, setPeople] = useState<Persona[]>([]);
  useEffect(() => {
    call<Persona[]>(null, `/demo/operations/${session.operation_id}/personas`).then(setPeople, () => undefined);
  }, [session]);
  return people;
}

/** Demo only: move the scenario clock, and act for the other people or open their pages. */
export function DemoDock() {
  const { snap } = useOperation();
  const people = usePeople();
  const steps = openSteps(snap, people);
  const cancels = cancelSteps(snap, people);
  const { run, busy, log } = useSteps();
  return (
    <Section title="Demo controls" note="Only in the synthetic scenario">
      <Card>
        <DemoClock next={steps.length === 0} />
        <h3 className="mt-6 font-medium">Waiting for people</h3>
        {steps.length === 0 ? (
          <p className="text-soft">Nobody has to act at this moment</p>
        ) : (
          <>
            <p className="mb-3 text-soft">Open someone&apos;s page and do it yourself, or let the script do it with their account</p>
            {steps.length > 1 && (
              <Button look="primary" className="mb-2 w-full" busy={busy} onClick={() => void run(steps)}>
                Do all {steps.length} as those people
              </Button>
            )}
            <ul className="max-h-80 divide-y divide-line overflow-y-auto">
              {steps.map((s) => (
                <StepRow key={s.id} step={s} operationId={snap.operation.id} busy={busy} onRun={() => void run([s])} label="Do it" />
              ))}
            </ul>
          </>
        )}
        {cancels.length > 0 && (
          <Disclosure title="Make a recipient cancel" className="mt-3">
            <ul className="divide-y divide-line">
              {cancels.map((s) => (
                <StepRow key={s.id} step={s} operationId={snap.operation.id} busy={busy} onRun={() => void run([s])} label="Cancel" />
              ))}
            </ul>
          </Disclosure>
        )}
        <ul aria-live="polite" className="space-y-1 text-sm not-empty:mt-4">
          {log.map((line) => (
            <li key={line.id} className={`flex gap-2 ${line.ok ? "text-good" : "text-bad"}`}>
              {line.ok ? <CircleCheck {...ICON} className="mt-0.5 shrink-0" /> : <CircleAlert {...ICON} className="mt-0.5 shrink-0" />}
              {line.text}
            </li>
          ))}
        </ul>
      </Card>
    </Section>
  );
}

function StepRow({ step, operationId, busy, onRun, label }: { step: Step; operationId: string; busy: boolean; onRun: () => void; label: string }) {
  return (
    <li className="flex items-center justify-between gap-3 py-2">
      <span className="min-w-0">
        <a href={enterLink(operationId, step.who.handle)} target="_blank" rel="noopener" className={`${linkStyle} inline-flex items-center gap-2`}>
          {step.who.name}
          <ExternalLink {...ICON} className="text-muted" />
        </a>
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
export function DemoClock({ next }: { next?: boolean }) {
  const { snap } = useOperation();
  const { send, busy, error } = useWrite();
  const { operation: op } = snap;
  const move = (how: object) => void send("/demo/clock/advance", { operation_id: op.id, ...how });
  if (op.state === "DRAFT") return <p>Start the agent first, then you can move the clock</p>;
  return (
    <div>
      <p>
        The scenario clock stands at <strong className="num font-medium">{clock(op.now)}</strong> and only moves when you move it
      </p>
      {op.next_due && (
        <p className="text-soft">
          Next: {op.next_due.label.charAt(0).toLowerCase() + op.next_due.label.slice(1)} at {clock(op.next_due.at)}
        </p>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        <Button look={next && op.next_due ? "primary" : "plain"} disabled={busy || !op.next_due} onClick={() => move({ to_next_due: true })}>
          {op.next_due ? `Go to ${clock(op.next_due.at)}` : "Nothing scheduled"}
        </Button>
        <Button disabled={busy} onClick={() => move({ minutes: 5 })}>
          5 min later
        </Button>
      </div>
      <Problem error={error as ApiError | null} />
    </div>
  );
}

export function roleText(p: Persona): string {
  return `${word(p.role)}, ${p.organization}`;
}
