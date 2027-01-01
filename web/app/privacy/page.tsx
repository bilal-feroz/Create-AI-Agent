import type { Metadata } from "next";
import type { ReactNode } from "react";
import { LinkButton, linkStyle } from "@/components/ui";

export const metadata: Metadata = { title: "What this demo stores, AFTERSHOW" };

const CONTACT = "https://github.com/bilal-feroz/Create-AI-Agent/issues";

export default function Page() {
  return (
    <main className="mx-auto w-full max-w-[720px] px-4 py-12 sm:px-6 lg:py-16">
      <h1 className="font-sign text-[44px] leading-[46px] font-bold text-balance">What this demo stores</h1>
      <p className="mt-4 text-lg leading-7">
        AFTERSHOW is a demo with made-up companies and people. There is no account to create. Please do not type real
        names, phone numbers or anything private into it.
      </p>

      <Part title="What you type">
        <p>
          Messages, replies, names of lots and needs, and reasons you give are stored in your own copy of the demo.
          Anyone who has the link to one of its pages can open that copy and read them.
        </p>
      </Part>

      <Part title="When a language model reads your message">
        <p>
          Every page of the demo says near the top who reads messages. In the control room it is in the settings menu. If it names a Claude model, these are
          sent to Anthropic, the company that runs the model: messages you add for a lot or a need, photos with their
          note, and what you write about an offer, together with the facts of that offer. Anthropic{" "}
          <a
            href="https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data"
            className={linkStyle}
          >
            normally deletes them within 30 days
          </a>
          . Reasons you give for a button are never sent.
        </p>
        <p>If the bar says fixed rules, nothing leaves our own server.</p>
        <p>
          For every message or photo the model reads, we note the time, how long it took and how much text it was, as a number.
          We do not note who sent it or what it said.
        </p>
      </Part>

      <Part title="Photos">
        <p>
          Your browser makes a photo smaller before it is sent, which also removes hidden data such as the place where
          it was taken. We pass it to the model and do not keep it. We keep the list of items, and a fingerprint of the
          file that the photo cannot be rebuilt from. Please do not photograph people.
        </p>
      </Part>

      <Part title="How long it is kept">
        <p>
          A copy of the demo is deleted about a day after it was opened, with everything in it. To delete it sooner,
          follow &ldquo;Everyone&rsquo;s pages, and start over&rdquo; in the control room and choose &ldquo;Reset this
          scenario&rdquo;. Backups of the hosting company can hold deleted data for some days longer.
        </p>
      </Part>

      <Part title="Your browser and your address">
        <p>
          The demo sets no cookies, and it has no advertising and no visitor statistics. Your browser remembers which
          made-up person a tab is signed in as, until you close the tab.
        </p>
        <p>
          To stop misuse, the server remembers for an hour how many demos were opened and how many messages a model
          read for an internet address. It keeps this in memory only. The hosting company may keep its own technical
          logs.
        </p>
      </Part>

      <Part title="Questions, or something to delete">
        <p>
          Write to the team on the{" "}
          <a href={CONTACT} className={linkStyle}>
            project page on GitHub
          </a>
          . Everyone can read what is written there, so leave private details out.
        </p>
        <p>
          A real event would need its own agreement about data between the venue, the exhibitors and us. This page is
          only about the demo.
        </p>
      </Part>

      <div className="mt-10">
        <LinkButton href="/">Go to the start page</LinkButton>
      </div>
    </main>
  );
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-10">
      <h2 className="text-lg font-medium">{title}</h2>
      <div className="mt-2 space-y-3">{children}</div>
    </section>
  );
}
