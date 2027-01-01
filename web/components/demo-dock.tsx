"use client";

import { CircleAlert, CircleCheck, ExternalLink } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { call, enterLink, type ApiError, type Persona, type Snapshot } from "@/lib/api";
import { clock, word } from "@/lib/format";
import { cancelSteps, cancelToShow, openSteps, type Step } from "@/lib/script";
import { useOperation, useWrite } from "@/lib/use-operation";
import { JoinByPhone } from "./join";
import { Button, Card, Disclosure, ICON, linkStyle, Problem, Section } from "./ui";

export function usePeople(): Persona[] {
  const { session } = useOperation();
  const [people, setPeople] = useState<Persona[]>([]);
  useEffect(() => {
    call<Persona[]>(null, `/demo/operations/${session.operation_id}/personas`).then(setPeople, () => undefined);
  }, [session]);
  return people;
}

/** Demo only: says what to do next, acts for the other people or opens their pages, and moves the scenario clock. */
export function DemoDock() {
  const { snap } = useOperation();
  const people = usePeople();
  const steps = openSteps(snap, people);
  const show = steps.length === 0 ? cancelToShow(snap, people) : undefined;
  const cancels = cancelSteps(snap, people).filter((s) => s.id !== show?.id);
  const { run, busy, log } = useSteps();
  const path = usePathname();
  const moveClock = steps.length === 0 && !show;
  return (
    <Section title="Demo controls" note="Only in the synthetic scenario">
      <Card>
        <h3 className="font-medium">Next step</h3>
        <p className="text-soft">{nextStep(snap, steps.length, show)}</p>
        {show && (
          <Button look="primary" className="mt-3 w-full" busy={busy} onClick={() => void run([show])}>
            Make {show.who.name} cancel
          </Button>
        )}
        {steps.length > 1 && (
          <Button look="primary" className="mt-3 w-full" busy={busy} onClick={() => void run(steps)}>
            Do all {steps.length} as those people
          </Button>
        )}
        {steps.length > 0 && (
          <ul className="mt-2 max-h-80 divide-y divide-line overflow-y-auto">
            {steps.map((s) => (
              <StepRow key={s.id} step={s} operationId={snap.operation.id} busy={busy} onRun={() => void run([s])} label="Do it" />
            ))}
          </ul>
        )}
        <ul aria-live="polite" className="space-y-1 text-sm not-empty:mt-4">
          {log.map((line) => (
            <li key={line.id} className={`flex gap-2 ${line.ok ? "text-good" : "text-bad"}`}>
              {line.ok ? <CircleCheck {...ICON} className="mt-0.5 shrink-0" /> : <CircleAlert {...ICON} className="mt-0.5 shrink-0" />}
              {line.text}
            </li>
          ))}
        </ul>
        <div className="mt-5 border-t border-line pt-5">
          <DemoClock next={moveClock} />
        </div>
        {cancels.length > 0 && (
          <Disclosure title={show ? "Make another recipient cancel" : "Make a recipient cancel"} className="mt-3">
            <ul className="divide-y divide-line">
              {cancels.map((s) => (
                <StepRow key={s.id} step={s} operationId={snap.operation.id} busy={busy} onRun={() => void run([s])} label="Cancel" />
              ))}
            </ul>
          </Disclosure>
        )}
        <div className="mt-4">
          <JoinByPhone people={people} />
        </div>
        {path !== "/demo" && (
          <p className="mt-3">
            <Link href="/demo" className={`${linkStyle} inline-flex min-h-11 items-center md:min-h-8`}>
              Everyone&apos;s pages, and start over
            </Link>
          </p>
        )}
      </Card>
    </Section>
  );
}

/** One line that always says what to do now. */
function nextStep({ operation: op, system }: Snapshot, waiting: number, cancel: Step | undefined): string {
  if (op.state === "DRAFT") return "Start the agent in the control room. It looks for matches and sends the offers.";
  if (op.state === "PAUSED") return "The agent is paused. Resume it in the control room.";
  if (waiting > 0) return "These people have to act. Open someone's page and do it yourself, or let the script do it with their account.";
  if (system.tasks_waiting > 0) return "The agent is working on it";
  if (cancel) return "Everything is booked. Now let a buyer drop out and watch the agent find another one before the trucks load.";
  if (op.next_due) return "Nobody has to act at this moment. Move the clock to the next event.";
  return "The evening is over. The control room shows what was really received.";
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
  if (op.state === "DRAFT") return <p className="text-soft">You can move the scenario clock once the agent has started</p>;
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
