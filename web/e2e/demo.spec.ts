import { expect } from "@playwright/test";
import { clockTo, closeStudio, doAll, expectFigure, expectLot, log, lot, openDemo, openTab, signInOnPhone, startAgent, studio, test } from "./people";

test("the studio leads from the start to the recovery", async ({ browser }) => {
  const { boss } = await openDemo(browser);
  await expect(log(boss)).toContainText("Nothing yet");
  const drawer = await studio(boss);
  await expect(drawer).toContainText("Start the agent");
  await drawer.getByRole("button", { name: "Close this panel" }).click();

  await startAgent(boss);
  await doAll(boss, 9);
  await expect(drawer).toContainText("let something go wrong");
  await drawer.getByRole("button", { name: "The buyer of the plywood cancels", exact: true }).click();
  await expectLot(boss, "P", /lot P to Workshop B, waiting for answers/);
  await expectLot(boss, "P", /O-1 to Workshop A did not go ahead/);
  await doAll(boss, 3);

  await expectLot(boss, "P", /lot P to Workshop B, booked/);
  await expect(drawer).toContainText("Move the clock to the next event");
  await expect(drawer.getByRole("button", { name: "The buyer of the plywood cancels", exact: true })).toHaveCount(0);
  await openTab(boss, "Costs");
  await expect(boss.getByText(/Lot P: O-1 was cancelled/).locator("..")).toContainText("AED 25 more");

  await drawer.getByRole("button", { name: "Reset this scenario" }).click();
  await openTab(boss, "Operations");
  await expect(boss.getByRole("button", { name: "Start the agent and do it myself" })).toBeVisible();
});

test("the cancellation is not offered when it is too late to recover", async ({ browser }) => {
  const { boss } = await openDemo(browser);
  await startAgent(boss);
  await doAll(boss, 9);
  const drawer = await studio(boss);
  const cancel = drawer.getByRole("button", { name: "The buyer of the plywood cancels", exact: true });
  await expect(cancel).toBeVisible();
  await clockTo(boss, "18:50");
  await expect(cancel).toHaveCount(0);
  await expect(drawer).toContainText("Move the clock to the next event");
});

const OTHERS = [
  { venue: "Waterfront stage", lot: "B", answers: 12, trouble: "The truck for the bar counters breaks down", again: 3 },
  { venue: "Desert majlis", lot: "W", answers: 12, trouble: "The buyer of the screens cancels, the next one is far away", again: 4 },
] as const;

for (const { venue, lot: code, answers, trouble, again } of OTHERS) {
  test(`${venue}: something goes wrong and the agent finds another way`, async ({ browser }) => {
    const { boss } = await openDemo(browser, { venue });
    await startAgent(boss);
    await doAll(boss, answers);
    await expectLot(boss, code, /booked/);
    await (await studio(boss)).getByRole("button", { name: trouble, exact: true }).click();
    await expectLot(boss, code, /waiting for answers.*did not go ahead/);
    await doAll(boss, again);
    await expectLot(boss, code, /booked.*did not go ahead/);
  });
}

test("Hotel ballroom: nothing fits, so the agent asks one person for a small change", async ({ browser }) => {
  const { boss, op } = await openDemo(browser, { venue: "Hotel ballroom" });
  await startAgent(boss);
  await doAll(boss, 12);
  const supplier = await signInOnPhone(browser, op, "banquet-rental");
  await (await studio(boss)).getByRole("button", { name: "The buyer of the tables can only receive later", exact: true }).click();
  await closeStudio(boss);

  const decided = boss.getByRole("region", { name: "What the agent decided" });
  await expect(decided).toContainText("0possible");
  await expect(decided).toContainText("The agent asks Banquet Rental Team");
  await expect(boss.getByRole("region", { name: "In focus" })).toContainText("AED 110 instead of AED 120");

  const question = supplier.getByRole("article", { name: "Question Q-1" });
  await expect(question).toContainText("AED 110");
  await question.getByRole("button", { name: /^Yes/ }).click();
  await expect(question).toHaveCount(0);
  await expectLot(boss, "R", /waiting for answers.*did not go ahead/);
  await expect(decided).toContainText("Banquet Rental Team agreed to AED 110");
  await doAll(boss, 3);
  await expectLot(boss, "R", /booked.*did not go ahead/);
});

test("the film stops where only a person may decide", async ({ browser }) => {
  test.setTimeout(120_000);
  const { boss } = await openDemo(browser, { venue: "Desert majlis" });
  await boss.getByRole("button", { name: "Watch the agent work" }).click();
  const yours = boss.getByRole("region", { name: "Your decision" });
  await expect(yours).toContainText("This one is yours to decide", { timeout: 60_000 });
  await expect(boss.getByRole("button", { name: "Stop playing" })).toBeVisible();
  await yours.getByRole("button", { name: /^Approve AED/ }).click();
  await expect(yours).toHaveCount(0);
  await expect(boss.getByText("Approved by a person")).toBeVisible();
});

test("the whole scenario plays by itself until the venue is closed", async ({ browser }) => {
  test.setTimeout(180_000);
  const { boss } = await openDemo(browser);
  await boss.getByRole("button", { name: "Watch the agent work" }).click();
  await expect(boss.getByRole("button", { name: "Stop playing" })).toBeVisible();
  await expect(lot(boss, "P")).toHaveAccessibleName(/lot P to Workshop B, booked/, { timeout: 60_000 });
  await expect(boss.getByRole("region", { name: "In focus" })).toContainText("Received for reuse", { timeout: 150_000 });
  await expectFigure(boss, "Received", "156 kg");
  await expect(boss.getByRole("button", { name: "Play a person" })).toBeVisible();
});

test("playing waits for the people when the line is slow and loses a request", async ({ browser }) => {
  const { boss } = await openDemo(browser);
  let asked = 0;
  await boss.route("**/personas", async (route) => {
    if (++asked === 1) return route.abort();
    await new Promise((r) => setTimeout(r, 1000));
    await route.continue();
  });
  await boss.reload();
  await boss.getByRole("button", { name: "Watch the agent work" }).click();
  await expectLot(boss, "P", /O-1, lot P to Workshop A, booked/);
  expect(asked).toBe(2);
});

test("the 3D venue opens and a lot can be chosen in it", async ({ browser }) => {
  test.setTimeout(120_000);
  const { boss } = await openDemo(browser, { live: true });
  const errors: string[] = [];
  boss.on("pageerror", (e) => errors.push(e.message));
  await expect(boss.locator("canvas")).toBeVisible({ timeout: 60_000 });
  const pin = boss.getByRole("button", { name: /^Lot S, Freestanding stools/ });
  await expect(pin).toBeVisible({ timeout: 60_000 });
  // By keyboard: the camera may still be moving, and then a label has no fixed place to click.
  await pin.focus();
  await pin.press("Enter");
  await openTab(boss, "Materials");
  await expect(boss.getByRole("button", { name: /^Freestanding stools/ })).toHaveAttribute("aria-pressed", "true");
  expect(errors).toEqual([]);
});
