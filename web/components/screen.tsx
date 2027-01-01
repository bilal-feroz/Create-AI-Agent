"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { homeOf, type Persona, type Snapshot } from "@/lib/api";
import { aed, clock, day, minutesBetween, modelName, span } from "@/lib/format";
import { OperationContext, useOperation, usePolledOperation, useSession } from "@/lib/use-operation";
import { Button, LinkButton } from "./ui";
import { Welcome } from "./welcome";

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
        <p role="status" className="border-b border-line bg-card py-3 text-warn">
          <span className={`${WIDTH} block`}>
            Showing the state from {clock(snap.operation.now)}. {error.message}
          </span>
        </p>
      )}
      <main className={`${WIDTH} py-8`}>
        <Welcome />
        {children}
      </main>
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
    <main className="mx-auto max-w-lg px-4 py-24" aria-live="polite">
      <h1 className="font-sign text-[36px] leading-10 font-medium text-balance">{title}</h1>
      {children && <p className="mt-2 text-soft">{children}</p>}
      {action && <div className="mt-6">{action}</div>}
    </main>
  );
}

/** One page width for the sign and the content below it. */
const WIDTH = "mx-auto max-w-[1440px] px-4 sm:px-6 lg:px-8";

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
  const [brand, ...rest] = op.label.split(" / ");
  return (
    <header className="on-sign bg-sign text-white">
      <div className={`${WIDTH} flex flex-wrap items-center justify-between gap-x-8 gap-y-4 py-4`}>
        <div className="min-w-0">
          <h1>
            <Link href="/" className="flex flex-wrap items-baseline gap-x-2">
              <span className="font-sign text-2xl font-semibold">{brand}</span>
              {rest.length > 0 && <span>{rest.join(" / ")}</span>}
            </Link>
          </h1>
          <p className="text-sm text-sign-soft">
            {viewer.name}, {viewer.role} at {viewer.organization}
          </p>
        </div>
        <dl className="num grid w-full grid-cols-3 gap-x-4 sm:flex sm:w-auto sm:gap-x-10">
          <Figure label={op.clock_mode === "simulated" ? "Scenario time" : "Time now"} value={clock(op.now)} note={day(op.now)} />
          <Figure label="Clearance" value={clock(op.clearance_deadline)} note={closed ? "Closed" : `${span(left)} left`} strong />
          <Figure label="Last safe exit" value={clock(op.latest_egress)} note="Loads must be out" />
        </dl>
      </div>
      <Tape left={closed ? 0 : left / minutesBetween(op.starts_at, op.clearance_deadline)} />
      <div className="bg-sign-raised text-sm text-sign-soft">
        <div className={`${WIDTH} flex flex-wrap gap-x-6 gap-y-1 py-2`}>
          <span>
            {op.synthetic
              ? "Synthetic scenario: no actual venue access or logistics booked"
              : "Live operation"}
          </span>
          <span>
            {system.llm_mode === "live" ? `Messages read by ${modelName(system.llm_model)}` : "Messages read by fixed rules, no model"}
          </span>
          <span role="status" className="flex items-center gap-2 text-white lg:ml-auto">
            <span aria-hidden className={`size-2 rounded-full ${!system.worker_alive ? "bg-bad-on-sign" : op.state === "ACTIVE" ? "bg-good-on-sign" : "bg-sign-soft"}`} />
            <span>
              {system.worker_alive ? AGENT[op.state] : "Agent process down: nothing will be planned or booked"}
              {system.tasks_failed > 0 && `, ${system.tasks_failed} failed tasks`}
            </span>
          </span>
        </div>
      </div>
    </header>
  );
}

/** Floor tape under the sign. It gets shorter as clearance comes closer; the figure above says the same in words. */
function Tape({ left }: { left: number }) {
  return (
    <div aria-hidden className="h-1 bg-step-4">
      <div
        className="h-full origin-left bg-tape transition-transform duration-500"
        style={{ transform: `scaleX(${Math.min(1, Math.max(0, left))})` }}
      />
    </div>
  );
}

function Figure({ label, value, note, strong }: { label: string; value: string; note: string; strong?: boolean }) {
  return (
    <div>
      <dt className="text-sm text-sign-soft">{label}</dt>
      <dd className="font-sign text-[36px] leading-9 font-medium">{value}</dd>
      <dd className={`text-sm ${strong ? "text-tape" : "text-sign-soft"}`}>{note}</dd>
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
