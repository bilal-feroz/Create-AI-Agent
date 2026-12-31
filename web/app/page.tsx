"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Button, LinkButton, Problem } from "@/components/ui";
import { call, homeOf, sessions, signIn, type ApiError, type Session } from "@/lib/api";

export default function Page() {
  const router = useRouter();
  const [session, setSession] = useState<Session | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => setSession(sessions.read()), []);

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const { operation_id } = await call<{ operation_id: string }>(null, "/demo/operations", {});
      sessions.save(await signIn(operation_id, "coordinator"));
      router.push(homeOf("coordinator", operation_id));
    } catch (e) {
      setError(e as ApiError);
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto max-w-3xl px-4 py-14">
      <p className="font-semibold">AFTERSHOW</p>
      <h1 className="mt-6 text-3xl leading-tight font-semibold text-balance sm:text-4xl">
        The show closes tonight. This finds the material a next use before the trucks have to be out.
      </h1>
      <p className="mt-5 text-lg">
        An agent matches leftover stand material to people who need it, holds the vehicle, asks all three sides to
        accept, books it, and starts again by itself when someone cancels.
      </p>
      <div className="mt-8 flex flex-wrap gap-3">
        <Button look="primary" busy={busy} onClick={() => void start()}>
          Open a demo
        </Button>
        {session && (
          <LinkButton href={homeOf(session.persona.role, session.operation_id)}>
            Continue as {session.persona.name}
          </LinkButton>
        )}
      </div>
      <Problem error={error} />
      <h2 className="mt-12 text-lg font-semibold">What to try</h2>
      <ol className="mt-3 list-decimal space-y-2 pl-5">
        <li>Start the agent. It plans three trips and sends the offers.</li>
        <li>Accept them as the supplier, the recipient and the carrier. Each person has their own page.</li>
        <li>Make Recipient A cancel, and watch the agent find another recipient for the same panels.</li>
        <li>Move the clock and confirm the pickups and deliveries. Only then does anything count as reused.</li>
      </ol>
      <p className="mt-8 text-soft">
        The demo is a synthetic scenario with made-up companies. No venue access or transport is really booked. You get
        your own copy, and it is deleted after a day.
      </p>
    </main>
  );
}
