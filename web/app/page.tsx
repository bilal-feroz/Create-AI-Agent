"use client";

import { Play } from "lucide-react";
import { useEffect, useState } from "react";
import { Brand } from "@/components/brand";
import { useEvening } from "@/components/room/evening";
import { Button, linkStyle, Problem } from "@/components/ui";
import { call, homeOf, sessions, type Scenario, type Session } from "@/lib/api";
import { clock } from "@/lib/format";

const PAGE = "mx-auto w-full max-w-[1440px] px-4 sm:px-6 lg:px-8";
const ZONE = "Asia/Dubai";

const STEPS = [
  ["Watch the agent work", "It makes the offers, someone drops out, and it finds another way before the venue closes. It takes about two minutes."],
  ["Ask it why", "Every choice opens its reasons, and the options it turned down with what was wrong with each"],
  ["Be one of the people", "Under “Play a person”, open the page of a supplier, a recipient or a driver, also on your phone"],
  ["Cancel in your own words", "Write to the agent as a recipient. It reads the message, says what it understood, and asks before it acts."],
  ["Add material from a message", "On a supplier's page, add a lot and see which words each fact came from"],
  ["Try to break it", "Open “Stress test”. Ten attacks run against a real copy, and sixty evenings go wrong on purpose."],
] as const;

/** What each venue is good for, so nobody has to play all four to see one thing. */
const SHOWS: Record<string, string> = {
  hall: "The agent finds another buyer",
  stage: "The agent finds another truck",
  ballroom: "The agent asks for a small change",
  majlis: "You approve the cost",
};

/** Published prices next to our own guess, so nobody takes one for the other. Read on 1 and 2 January 2027. */
const MONEY = [
  {
    what: "Our price",
    text: "AED 5,000 per event for an organiser, or AED 750 a month for a stand contractor. The recipient pays the transport.",
    source: "Our estimate. No customer has confirmed it yet",
  },
  {
    what: "One hour too late",
    text: "AED 7,000 for each hall that is not handed back in time",
    source: "ADNEC Centre Abu Dhabi, handbook for organisers, 2026",
    href: "https://adnec0venues0db.blob.core.windows.net/adnec-centre-ad/assets/adnec-centre-abu-dhabi-a-z-organiser-handbook---27.01.2026.pdf",
  },
  {
    what: "The same work by hand",
    text: "EUR 240 for each of the first ten pallets, and from EUR 500 for a one-page report. The binding offer comes two weeks or more before the event.",
    source: "Trash Galore, Germany, price list 2026",
    href: "https://media.koelnmesse.io/orgatec2021/redaktionell/orgatec/downloads/pdf/trash-galore_pricing-guide-2026_en.pdf",
  },
  {
    what: "What does not pay for it",
    text: "Landfill fees. At AED 100 per tonne, 156 kg saves about AED 16.",
    source: "Dubai Executive Council Resolution 58 of 2017",
    href: "https://dlp.dubai.gov.ae/Legislation%20Reference/2017/Executive%20Council%20Resolution%20No.%20(58)%20of%202017.html",
  },
];

export default function Page() {
  const [session, setSession] = useState<Session | null>(null);
  const [evenings, setEvenings] = useState<Scenario[]>([]);
  const [key, setKey] = useState("hall");
  const { open, busy, error } = useEvening();
  const [asked, setAsked] = useState<"play" | "open" | null>(null);
  useEffect(() => {
    setSession(sessions.read());
    call<Scenario[]>(null, "/demo/scenarios").then(setEvenings, () => undefined);
  }, []);
  const chosen = evenings.find((e) => e.key === key);

  function go(play: boolean) {
    setAsked(play ? "play" : "open");
    void open(key, play);
  }

  return (
    <>
      <header className="on-sign bg-sign text-white">
        <div className={`${PAGE} flex h-12 items-center justify-between gap-4`}>
          <Brand />
          {session ? (
            <a href={homeOf(session.persona.role, session.operation_id)} className="truncate underline decoration-white/40 underline-offset-4 hover:decoration-white">
              Continue as {session.persona.name}
            </a>
          ) : (
            <span className="text-sm text-sign-soft">Synthetic demo</span>
          )}
        </div>
      </header>
      <main className="pb-12">
        <div className={`${PAGE} grid gap-x-10 gap-y-6 pt-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,8fr)] lg:pt-8`}>
          <div className="flex flex-col justify-center">
            <h1 className="font-sign text-[44px] leading-[44px] font-bold text-balance xl:text-[60px] xl:leading-[58px]">
              Give stand material a next use before the venue is cleared
            </h1>
            <p className="mt-4 max-w-[520px] text-lg leading-7 text-soft">
              An agent matches what is left on the floor to people who need it, books the trucks once every side has
              accepted, and starts again by itself when someone cancels
            </p>
            <div className="mt-7 flex flex-wrap gap-3">
              <Button look="primary" busy={busy && asked === "play"} disabled={busy} onClick={() => go(true)}>
                <Play size={14} fill="currentColor" aria-hidden />
                Watch the agent work
              </Button>
              <Button busy={busy && asked === "open"} disabled={busy} onClick={() => go(false)}>
                Run it myself
              </Button>
            </div>
            <Problem error={error} />
          </div>
          <figure className="relative isolate overflow-hidden rounded-card border border-line bg-wash max-lg:order-first">
            <img key={key} src={`/venues/${key}/poster.webp`} alt="" width={1600} height={960} className="enter aspect-[5/3] w-full object-cover" />
            {chosen && (
              <figcaption className="absolute bottom-3 left-3 max-w-[min(440px,calc(100%-24px))] rounded-control bg-sign px-4 py-2.5 text-white max-sm:hidden">
                <span className="font-semibold">{chosen.place}</span>
                <span className="block text-sign-soft">{chosen.story}</span>
              </figcaption>
            )}
          </figure>
        </div>
        <fieldset className={`${PAGE} mt-4`}>
          <legend className="sr-only">Choose a venue</legend>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {evenings.map((e) => (
              <label
                key={e.key}
                className="group relative flex min-h-[76px] cursor-pointer items-center gap-3 rounded-card border border-line bg-card p-2.5 pr-4 transition-colors hover:border-edge has-checked:border-ink has-checked:bg-tape/20 has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
              >
                <input type="radio" name="evening" value={e.key} checked={key === e.key} onChange={() => setKey(e.key)} className="sr-only" />
                <img src={`/venues/${e.key}/poster.webp`} alt="" className="h-14 w-[92px] shrink-0 rounded-control object-cover" />
                <span className="min-w-0">
                  <span className="flex flex-wrap items-baseline gap-x-2">
                    <span className="font-semibold">{e.title}</span>
                    <span className="num text-sm text-soft">
                      {clock(e.starts_at, ZONE)} to {clock(e.clearance_deadline, ZONE)}
                    </span>
                  </span>
                  {e.trouble && <span className="block text-sm text-soft">{e.trouble.summary}</span>}
                  <span className="block text-sm font-medium">{SHOWS[e.key]}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>
        <section aria-label="What to try" className={`${PAGE} mt-14 grid gap-x-8 gap-y-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]`}>
          <div>
            <h2 className="font-sign text-[36px] leading-10 font-bold">What to try</h2>
            <p className="mt-3 max-w-[400px] text-soft">
              The scenarios are synthetic and the companies are made up. No venue access or transport is really booked.
              You get your own copy, and it is deleted about a day later.
            </p>
          </div>
          <ol className="divide-y divide-line border-y border-line">
            {STEPS.map(([title, text], i) => (
              <li key={title} className="grid grid-cols-[32px_minmax(0,1fr)] items-baseline gap-x-4 py-4 sm:grid-cols-[32px_minmax(0,1fr)_minmax(0,1.6fr)]">
                <span className="num font-sign text-2xl font-bold">{i + 1}</span>
                <span className="font-semibold">{title}</span>
                <span className="text-soft max-sm:col-start-2">{text}</span>
              </li>
            ))}
          </ol>
        </section>
        <section aria-label="Who would pay" className={`${PAGE} mt-14 grid gap-x-8 gap-y-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]`}>
          <div>
            <h2 className="font-sign text-[36px] leading-10 font-bold">Who would pay</h2>
            <p className="mt-3 max-w-[400px] text-soft">
              The organiser or the stand contractor. A hall that is cleared late costs them money, and the plan they made
              before the event no longer fits once somebody cancels.
            </p>
          </div>
          <dl className="num divide-y divide-line border-y border-line">
            {MONEY.map(({ what, text, source, href }) => (
              <div key={what} className="grid items-baseline gap-x-4 gap-y-1 py-4 sm:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
                <dt className="font-semibold">{what}</dt>
                <dd>
                  {text}
                  <span className="mt-1 block text-sm text-soft">
                    {href ? (
                      <a href={href} target="_blank" rel="noreferrer" className={linkStyle}>
                        {source}
                      </a>
                    ) : (
                      source
                    )}
                  </span>
                </dd>
              </div>
            ))}
          </dl>
        </section>
      </main>
    </>
  );
}
