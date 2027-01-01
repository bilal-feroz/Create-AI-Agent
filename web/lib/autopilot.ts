import { call, type Persona, type Scenario, type Snapshot } from "./api";
import { clock } from "./format";
import { openSteps, troubleStep, type Step } from "./script";

/**
 * Plays a whole evening through the same endpoints that the people use. Between two actions it waits until the
 * server has nothing left to do and the 3D scene has stopped moving, so everything can be seen.
 */
export type Stage = {
  /** The newest snapshot, straight from the server. */
  fresh: () => Promise<Snapshot>;
  token: string;
  people: Persona[];
  scenario: Scenario | undefined;
  /** True while something in the scene still moves. */
  moving: () => boolean;
  say: (line: string) => void;
  stopped: () => boolean;
};

/** The next moment that matters, in words that fit what the scene shows then. */
function ahead({ operation: op }: Snapshot): string {
  const { at, label } = op.next_due!;
  const time = clock(at, op.timezone);
  const [, lot, loads] = /^Lot (.+) finishes (un)?loading$/.exec(label) ?? [];
  if (!lot) return `${time}. ${label}`;
  return loads ? `${time}. Lot ${lot} reaches its next user` : `${time}. The forklift loads lot ${lot}`;
}

class Stopped extends Error {}

const pause = (ms: number) => new Promise((r) => setTimeout(r, ms));

export async function playEvening(stage: Stage): Promise<void> {
  try {
    await play(stage);
  } catch (e) {
    if (!(e instanceof Stopped)) throw e;
  }
}

async function play(stage: Stage) {
  const { token, people, scenario, say } = stage;

  async function rest(ms: number) {
    for (let t = 0; t < ms; t += 100) {
      if (stage.stopped()) throw new Stopped();
      await pause(100);
    }
  }
  /** Waits for the agent, then for the scene. Never longer than half a minute, in case the tab is hidden. */
  async function settle(after = 400): Promise<Snapshot> {
    let snap = await stage.fresh();
    for (let i = 0; i < 40 && snap.system.tasks_waiting > 0; i++) {
      await rest(250);
      snap = await stage.fresh();
    }
    await rest(300);
    for (let i = 0; i < 150 && stage.moving(); i++) await rest(200);
    await rest(after);
    return snap;
  }
  async function act(steps: Step[], gap: number) {
    for (const step of steps) {
      if (stage.stopped()) throw new Stopped();
      await step.run();
      await stage.fresh();
      await rest(gap);
    }
  }

  let snap = await stage.fresh();
  const id = snap.operation.id;

  if (snap.operation.state === "DRAFT" || snap.operation.state === "PAUSED") {
    say("The agent looks for a second use for everything on the floor");
    await call(token, `/operations/${id}/activate`, {});
    await stage.fresh();
    await rest(1200);
    snap = await settle(900);
  }

  for (let round = 0; round < 60; round++) {
    const steps = openSteps(snap, people);
    const answers = steps.filter((s) => s.what.startsWith("Accept"));
    if (answers.length) {
      say(snap.offers.some((o) => o.close_reason) ? "Everyone answers the new offer" : "Suppliers, recipients and drivers answer");
      await act(answers, answers.length > 4 ? 380 : 800);
      say("Everyone accepted, so the trucks are booked");
      snap = await settle(900);
      continue;
    }
    if (steps.length) {
      const pickup = steps.some((s) => s.what.includes("pickup"));
      if (pickup) {
        say("Supplier and driver count the pieces and confirm");
        await settle(200);
      } else say("It has arrived. Driver and recipient confirm it");
      await act(steps, 500);
      if (pickup) say("Collected. The truck leaves before the last safe exit");
      snap = await settle(700);
      continue;
    }
    const trouble = troubleStep(snap, people, scenario);
    if (trouble) {
      say(trouble.what);
      await rest(900);
      await trouble.run();
      await stage.fresh();
      await rest(3200);
      say("The agent finds another way by itself");
      snap = await settle(1400);
      continue;
    }
    if (snap.operation.state !== "ACTIVE" || !snap.operation.next_due) break;
    say(ahead(snap));
    await call(token, "/demo/clock/advance", { operation_id: id, to_next_due: true });
    snap = await settle(300);
  }
  say(snap.operation.state === "ACTIVE" ? "Nothing more to do this evening" : "The venue is clear. Only confirmed deliveries count");
  await rest(5000);
}
