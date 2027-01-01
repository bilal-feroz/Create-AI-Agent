"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import { Board } from "@/components/board";
import { DemoDock } from "@/components/demo-dock";
import { Feed, useEvents } from "@/components/feed";
import { LotDrawer } from "@/components/lot-drawer";
import { MassBar } from "@/components/mass-bar";
import { Controls, Queue } from "@/components/queue";
import { Screen } from "@/components/screen";
import { Timeline } from "@/components/timeline";
import { Columns } from "@/components/ui";
import { useOperation } from "@/lib/use-operation";

export default function Page() {
  const { id } = useParams<{ id: string }>();
  return (
    <Screen role="coordinator" operationId={id}>
      <ControlRoom />
    </Screen>
  );
}

function ControlRoom() {
  const { snap } = useOperation();
  const events = useEvents();
  const [bucket, setBucket] = useState<string | null>(null);
  const [lotId, setLotId] = useState<string | null>(null);
  const chosen = snap.metrics?.buckets.find((b) => b.key === bucket && b.lots.length > 0);
  const lots = chosen ? snap.lots.filter((x) => chosen.lots.includes(x.code)) : snap.lots;
  const lot = snap.lots.find((x) => x.id === lotId);
  return (
    <>
      <Controls latest={events.findLast((e) => e.actor_kind === "agent")} />
      <Columns
        side={
          <>
            {snap.system.app_mode === "demo" && <DemoDock />}
            <Queue />
            <Feed events={events} onOpen={setLotId} />
          </>
        }
      >
        <Board lots={lots} filtered={chosen?.label ?? null} onOpen={setLotId} />
        <Timeline onOpen={setLotId} />
        {snap.metrics && <MassBar metrics={snap.metrics} chosen={chosen?.key ?? null} onChoose={setBucket} />}
      </Columns>
      {lot && <LotDrawer key={lot.id} lot={lot} events={events} onClose={() => setLotId(null)} />}
    </>
  );
}
