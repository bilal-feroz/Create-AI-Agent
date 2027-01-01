"use client";

import type { ReactNode } from "react";
import { enterLink, homeOf, type Persona, type Snapshot } from "@/lib/api";
import { aed, clock, modelName } from "@/lib/format";
import { OperationContext, useOperation, usePolledOperation, useSession } from "@/lib/use-operation";
import { Brand } from "./brand";
import { Times } from "./room/strip";
import { Button, LinkButton } from "./ui";
import { Welcome } from "./welcome";

/** Loads the operation for the signed-in person and handles every state that is not "ready". `bare` leaves out the header. */
export function Screen({ role, operationId, bare, children }: { role: string; operationId?: string; bare?: boolean; children: ReactNode }) {
  const session = useSession();
  const { snap, error, refresh } = usePolledOperation(session ?? null);

  if (session === undefined) return <Message title="Loading" />;
  if (session === null) {
    return (
      <Message
        title="You are not signed in"
        action={
          <span className="flex flex-wrap gap-3">
            {operationId && (
              <LinkButton href={enterLink(operationId, role)} look="primary">
                Open this control room
              </LinkButton>
            )}
            <LinkButton href="/" look={operationId ? "plain" : "primary"}>
              Go to the start page
            </LinkButton>
          </span>
        }
      >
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
  if (bare) return <OperationContext value={{ session, snap, stale: error, refresh }}>{children}</OperationContext>;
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
      <main className={`${WIDTH} py-6`}>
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
      <h1 className="font-sign text-[36px] leading-10 font-bold text-balance">{title}</h1>
      {children && <p className="mt-2 text-soft">{children}</p>}
      {action && <div className="mt-6">{action}</div>}
    </main>
  );
}

/** One page width for the bar and the content below it. */
const WIDTH = "mx-auto max-w-[1440px] px-4 sm:px-6 lg:px-8";

export const AGENT: Record<string, string> = {
  DRAFT: "Agent ready",
  ACTIVE: "Agent running",
  PAUSED: "Agent paused",
  CLEARANCE_CLOSED: "Agent finished",
  RECONCILED: "Agent finished",
};

/** The same black bar as in the control room, with the person this page belongs to. */
function Header({ snap }: { snap: Snapshot }) {
  const { operation: op, system, viewer } = snap;
  return (
    <>
      <header className="on-sign bg-sign text-white">
        <div className={`${WIDTH} flex min-h-12 flex-wrap items-center gap-x-4 gap-y-1 py-2`}>
          <Brand />
          <span aria-hidden className="h-5 w-px bg-white/25 max-sm:hidden" />
          <p className="min-w-0 max-sm:order-last max-sm:w-full">
            {viewer.name}
            <span className="text-sign-soft">
              , {viewer.role} at {viewer.organization}
            </span>
          </p>
          <AgentLight snap={snap} className="ml-auto" />
        </div>
      </header>
      <div className={`${WIDTH} pt-3`}>
        <h1 className="sr-only">
          {viewer.name}, {op.label}
        </h1>
        <Times />
        <p className="mt-2 text-sm text-soft">
          {op.synthetic ? "Synthetic scenario: no actual venue access or logistics booked" : "Live operation"}.{" "}
          {system.llm_mode === "live" ? `Messages read by ${modelName(system.llm_model)}` : "Messages read by fixed rules, no model"}.
        </p>
      </div>
    </>
  );
}

export function AgentLight({ snap, className = "", children }: { snap: Snapshot; className?: string; children?: ReactNode }) {
  const { operation: op, system } = snap;
  return (
    <span role="status" className={`flex items-center gap-2 text-sm whitespace-nowrap ${className}`}>
      <span aria-hidden className={`size-2 rounded-full ${!system.worker_alive ? "bg-bad-on-sign" : op.state === "ACTIVE" ? "bg-good-on-sign" : "bg-sign-soft"}`} />
      {system.worker_alive ? AGENT[op.state] : "Agent is down, nothing is planned or booked"}
      {system.tasks_failed > 0 && `, ${system.tasks_failed} failed tasks`}
      {children}
    </span>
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
