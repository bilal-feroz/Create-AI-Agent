"use client";

import Image from "next/image";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { EveningPreview } from "@/components/evening-preview";
import { Button, LinkButton, Problem } from "@/components/ui";
import { call, homeOf, sessions, signIn, type ApiError, type Session } from "@/lib/api";
import hall from "./hall.webp";

const PAGE = "mx-auto w-full max-w-[1440px] px-4 sm:px-6 lg:px-8";

const STEPS = [
  ["Start the agent", "It plans three trips and sends the offers"],
  ["Accept as the three sides", "The supplier, the recipient and the carrier each have their own page"],
  ["Make Recipient A cancel", "Before you move the clock. The agent finds another recipient for the same panels."],
  ["Move the clock and confirm", "Only confirmed pickups and deliveries count as reused"],
  ["Write a message yourself", "Open Supplier B's page, add a lot from an example, and see which words each fact came from"],
] as const;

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
    <main className="pb-16">
      {/* On wide screens the text sits on the empty wall in the picture. On phones the picture follows the text. */}
      <div className="relative flex flex-col lg:min-h-[min(100svh,56.25vw)]">
        <div className={`${PAGE} relative z-10 flex flex-1 flex-col pb-10 lg:pb-36`}>
          <p className="flex items-baseline gap-3 pt-5">
            <span className="font-sign text-2xl font-semibold">AFTERSHOW</span>
            <span className="text-sm">Synthetic demo scenario</span>
          </p>
          <div className="enter mt-12 max-w-[560px] lg:my-auto lg:pt-8 lg:max-w-[min(560px,43vw)]">
            <h1 className="font-sign text-[44px] leading-[46px] font-medium text-balance lg:text-[52px] lg:leading-[54px] xl:text-[64px] xl:leading-[66px]">
              Give stand material a next use before the hall is cleared
            </h1>
            <p className="mt-5 text-lg leading-7 lg:text-base xl:text-lg xl:leading-7">
              An agent matches leftover panels, stools and carpet to people who need them, holds the vehicle, asks all
              three sides to accept, and starts again by itself when someone cancels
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
          </div>
        </div>
        <Image
          src={hall}
          alt="Plywood panels and stools with freight tags on a pallet, beside an open gate and a waiting truck"
          priority
          unoptimized
          className="aspect-[4/3] w-full object-cover object-right lg:absolute lg:inset-0 lg:aspect-auto lg:h-full"
        />
      </div>
      <div className="relative z-10 mx-auto -mt-12 max-w-[1440px] px-4 sm:px-6 lg:-mt-28 lg:px-8">
        <EveningPreview />
      </div>
      <section aria-label="What to try" className={`${PAGE} mt-16 grid gap-x-8 gap-y-6 lg:mt-20 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]`}>
        <div>
          <h2 className="font-sign text-[36px] leading-10 font-medium">What to try</h2>
          <p className="mt-3 max-w-[400px] text-soft">
            The scenario is synthetic and the companies are made up. No venue access or transport is really booked. You
            get your own copy, and it is deleted about a day later. The hall picture is generated.
          </p>
        </div>
        <ol className="divide-y divide-line border-y border-line">
          {STEPS.map(([title, text], i) => (
            <li key={title} className="grid grid-cols-[32px_minmax(0,1fr)] items-baseline gap-x-4 py-4 sm:grid-cols-[32px_minmax(0,1fr)_minmax(0,1.4fr)]">
              <span className="num font-sign text-2xl font-medium">{i + 1}</span>
              <span className="font-medium">{title}</span>
              <span className="text-soft max-sm:col-start-2">{text}</span>
            </li>
          ))}
        </ol>
      </section>
    </main>
  );
}
