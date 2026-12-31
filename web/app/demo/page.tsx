"use client";

import { ExternalLink } from "lucide-react";
import { useRouter } from "next/navigation";
import { DemoDock, roleText, usePeople } from "@/components/demo-dock";
import { Screen } from "@/components/screen";
import { Button, Card, Columns, ICON, LinkButton, Problem, Section } from "@/components/ui";
import { enterLink, homeOf } from "@/lib/api";
import { useOperation, useWrite } from "@/lib/use-operation";

export default function Page() {
  return (
    <Screen role="coordinator">
      <Demo />
    </Screen>
  );
}

function Demo() {
  const { snap } = useOperation();
  const { send, busy, error } = useWrite();
  const router = useRouter();
  const people = usePeople();
  const id = snap.operation.id;
  return (
    <Columns side={<DemoDock />}>
      <Section
        title="People in this scenario"
        note="Each link opens a new tab signed in as that person, and works on a phone too"
        action={
          <LinkButton href={homeOf("coordinator", id)} look="primary">
            Back to the control room
          </LinkButton>
        }
      >
        <ul className="divide-y divide-line rounded-card border border-line bg-card">
          {people
            .filter((p) => p.role !== "coordinator")
            .map((p) => (
              <li key={p.handle} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
                <span>
                  <strong className="font-medium">{p.name}</strong>
                  <span className="block text-sm text-soft">{roleText(p)}</span>
                </span>
                <LinkButton href={enterLink(id, p.handle)} newTab>
                  Open their page
                  <ExternalLink {...ICON} />
                </LinkButton>
              </li>
            ))}
        </ul>
      </Section>
      <Section title="Start over" note="Deletes everything done in this synthetic scenario and puts the original records back">
        <Card>
          <Button
            look="danger"
            busy={busy}
            onClick={async () => {
              if (await send("/demo/reset", { operation_id: id })) router.push(homeOf("coordinator", id));
            }}
          >
            Reset this scenario
          </Button>
          <Problem error={error} />
        </Card>
      </Section>
    </Columns>
  );
}
