"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { homeOf, type Persona, type Snapshot } from "@/lib/api";
import { aed, clock, day, minutesBetween, span } from "@/lib/format";
import { OperationContext, useOperation, usePolledOperation, useSession } from "@/lib/use-operation";
import { Button, LinkButton } from "./ui";

/** Loads the operation for the signed-in person and handles every state that is not "ready". */
export function Screen({ role, operationId, children }: { role: string; operationId?: string; children: ReactNode }) {
  const session = useSession();
  const { snap, error, refresh } = usePolledOperation(session ?? null);

  if (session === undefined) return <Message title="Loading" />;
  if (session === null) {
    return (
      <Message title="You are not signed in" action={<LinkButton href="/" look="primary">Go to the start page</LinkButton>}>
        Each browser tab signs in separately.
      </Message>
    );
  }
  if (operationId && operationId !== session.operation_id) {
    return (
      <Message title="This tab is signed in to another operation" action={<Home persona={session.persona} operationId={session.operation_id} />}>
        Open your own operation, or start again from the start page.
      </Message>
    );
  }
  if (session.persona.role !== role) {
    return (
      <Message title="This page is for another role" action={<Home persona={session.persona} operationId={session.operation_id} />}>
        You are signed in as {session.persona.name}, who is a {session.persona.role}. This page is for the {role}.
      </Message>
    );
  }
  if (error && (error.status === 401 || error.status === 403 || error.status === 404)) {
    return (
      <Message title={error.status === 404 ? "This operation is gone" : "You cannot open this"} action={<LinkButton href="/" look="primary">Start again</LinkButton>}>
        {error.message}
      </Message>
    );
  }
  if (!snap) {
    return error ? (
      <Message title="The server is not answering" action={<Button onClick={() => void refresh()}>Try again</Button>}>
        {error.message}
      </Message>
    ) : (
      <Message title="Loading the current state" />
    );
  }
  return (
    <OperationContext value={{ session, snap, stale: error, refresh }}>
      <Header snap={snap} />
      {error && (
        <p role="status" className="border-b border-warn bg-[#fdf3e0] px-4 py-2 text-warn">
          Showing the state from {clock(snap.operation.now)}. {error.message}
        </p>
      )}
      <main className="mx-auto max-w-[1400px] px-4 py-6">{children}</main>
    </OperationContext>
  );
}

function Home({ persona, operationId }: { persona: Persona; operationId: string }) {
  return (
    <LinkButton href={homeOf(persona.role, operationId)} look="primary">
      Go to my page
    </LinkButton>
  );
}

export function Message({ title, action, children }: { title: string; action?: ReactNode; children?: ReactNode }) {
  return (
    <main className="mx-auto max-w-lg px-4 py-20" aria-live="polite">
      <h1 className="text-2xl font-semibold">{title}</h1>
      {children && <p className="mt-2 text-soft">{children}</p>}
      {action && <div className="mt-6">{action}</div>}
    </main>
  );
}

const AGENT: Record<string, string> = {
  DRAFT: "Agent ready, not started",
  ACTIVE: "Agent running",
  PAUSED: "Agent paused",
  CLEARANCE_CLOSED: "Clearance closed, agent finished",
  RECONCILED: "Finished and settled",
};

function Header({ snap }: { snap: Snapshot }) {
  const { operation: op, system, viewer } = snap;
  const left = minutesBetween(op.now, op.clearance_deadline);
  const closed = op.state === "CLEARANCE_CLOSED" || left <= 0;
  return (
    <header className="bg-ink text-white">
      <div className="mx-auto max-w-[1400px] px-4 py-3">
        <div className="flex flex-wrap items-start justify-between gap-x-8 gap-y-3">
          <div className="min-w-0">
            <h1 className="text-lg font-semibold">
              <Link href="/">{op.label}</Link>
            </h1>
            <p className="text-[#d5d9df]">
              {viewer.name}, {viewer.role} at {viewer.organization}
            </p>
          </div>
          <dl className="num grid w-full grid-cols-3 gap-x-4 sm:flex sm:w-auto sm:gap-x-8">
            <Figure label={op.clock_mode === "simulated" ? "Scenario time" : "Time now"} value={clock(op.now)} note={day(op.now)} />
            <Figure
              label="Clearance"
              value={clock(op.clearance_deadline)}
              note={closed ? "Closed" : `${span(left)} left`}
            />
            <Figure label="Last safe exit" value={clock(op.latest_egress)} note="Loads must be out" />
          </dl>
        </div>
      </div>
      <div className="bg-[#2c323b]">
        <div className="mx-auto flex max-w-[1400px] flex-wrap gap-x-6 gap-y-1 px-4 py-1.5 text-[13.5px]">
          <span>
            {op.synthetic
              ? "Synthetic scenario: no actual venue access or logistics booked"
              : "Live operation"}
          </span>
          <span>
            {system.llm_mode === "live" ? `Text read by ${system.llm_model}` : "Text read by fixed rules, no model"}
          </span>
                    <span role="status">
            {system.worker_alive ? AGENT[op.state] : "Agent process down: nothing will be planned or booked"}
            {system.tasks_failed > 0 && `, ${system.tasks_failed} failed tasks`}
          </span>
        </div>
      </div>
    </header>
  );
}

function Figure({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div>
      <dt className="text-[13.5px] text-[#d5d9df]">{label}</dt>
      <dd className="text-2xl leading-tight font-semibold">{value}</dd>
      <dd className="text-[13.5px] text-[#d5d9df]">{note}</dd>
    </div>
  );
}

/** Money that this viewer may not see comes back as null. */
export function Money({ fils }: { fils: number | null }) {
  return <>{fils === null ? "Not shown to you" : aed(fils)}</>;
}

export function useZoneClock(): (iso: string) => string {
  const zone = useOperation().snap.operation.timezone;
  return (iso) => clock(iso, zone);
}
