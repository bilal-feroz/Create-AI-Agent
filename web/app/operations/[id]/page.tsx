"use client";

import { useParams } from "next/navigation";
import { LotDrawer } from "@/components/lot-drawer";
import { AgentLog } from "@/components/room/agent-log";
import { Costs } from "@/components/room/costs";
import { Deal } from "@/components/room/deal";
import { Dispatch } from "@/components/room/dispatch";
import { History } from "@/components/room/history";
import { Inventory } from "@/components/room/inventory";
import { Proof } from "@/components/room/proof";
import { Stress } from "@/components/room/stress";
import { Strip } from "@/components/room/strip";
import { Studio } from "@/components/room/studio";
import { TopBar } from "@/components/room/top-bar";
import { TwinCard } from "@/components/room/twin-card";
import { Screen } from "@/components/screen";
import { RoomContext } from "@/lib/room";
import { useOperation } from "@/lib/use-operation";
import { useRoomState } from "@/lib/use-room";

export default function Page() {
  const { id } = useParams<{ id: string }>();
  return (
    <Screen role="coordinator" operationId={id} bare>
      <ControlRoom />
    </Screen>
  );
}

/** On a desktop everything fits the window and nothing but the lists scrolls. On a phone the parts stack. */
const GRID = {
  Operations: "lg:grid-cols-[minmax(0,1fr)_380px] lg:grid-rows-[minmax(0,1fr)_auto]",
  Materials: "lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]",
  Evidence: "",
  Costs: "",
  "Stress test": "",
  History: "max-lg:h-[80svh]",
};

function ControlRoom() {
  const { stale } = useOperation();
  const { room, lot, closeLot, moving } = useRoomState();
  const { tab } = room;
  return (
    <RoomContext value={room}>
      <div className="flex flex-col lg:h-svh lg:min-h-[680px]">
        <TopBar />
        {stale && (
          <p role="status" className="shrink-0 bg-amber px-5 py-1.5 text-sm">
            This is the last known state. {stale.message}
          </p>
        )}
        <main className="flex min-h-0 flex-1 flex-col gap-3 p-3">
          <h1 className="sr-only">Control room, {room.scenario?.place}</h1>
          <Strip />
          <div className={`grid min-h-0 flex-1 gap-3 ${GRID[tab]}`}>
            {tab === "Materials" && <Inventory />}
            <TwinCard hidden={tab !== "Operations" && tab !== "Materials"} moving={moving} />
            {tab === "Operations" && (
              <>
                <div className="flex min-h-0 min-w-0 flex-col gap-3 lg:col-start-2 lg:row-span-2 lg:row-start-1">
                  <Deal />
                  <AgentLog />
                </div>
                <div className="min-w-0 lg:col-start-1 lg:row-start-2">
                  <Dispatch />
                </div>
              </>
            )}
            {tab === "Evidence" && <Proof />}
            {tab === "Costs" && <Costs />}
            <Stress hidden={tab !== "Stress test"} />
            {tab === "History" && <History />}
          </div>
        </main>
        <Studio />
        {lot && <LotDrawer key={lot.id} lot={lot} events={room.events} plans={room.plans} onClose={closeLot} />}
      </div>
    </RoomContext>
  );
}
