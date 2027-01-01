import { expect } from "@playwright/test";
import { accept, closeStudio, doAll, expectLot, expectNoSidewaysScroll, log, offer, openDemo, signInOnPhone, startAgent, test } from "./people";

test("a message in Arabic becomes a draft that a person completes and confirms", async ({ browser }) => {
  const { boss, op } = await openDemo(browser);
  await startAgent(boss);
  const page = await signInOnPhone(browser, op, "recipient-e");
  await page.getByRole("button", { name: "Add a need" }).click();
  await page.getByLabel("Name", { exact: true }).fill("Carpet for a small stand");
  await page.getByLabel("Message in English or Arabic").fill("نحتاج 20 قطعة سجاد. الميزانية 200 درهم");
  await page.getByRole("button", { name: "Read the message" }).click();

  const card = page.locator("h3", { hasText: "Carpet for a small stand" }).locator("xpath=ancestor::div[contains(@class,'bg-card')][1]");
  await card.getByRole("button", { name: "Check and confirm" }).click();
  await expect(card.getByText("Nothing here counts until a person confirms it.")).toBeVisible();
  await expect(card.getByLabel("How many")).toHaveValue("20");
  await expect(card.getByLabel("Length, mm")).toHaveValue("");
  await expectNoSidewaysScroll(page);
  await card.getByRole("button", { name: "Confirm these facts" }).click();
  await expect(card.getByRole("alert")).toContainText("VALIDATION_FAILED");
});

test("writing that you cancel does not cancel", async ({ browser }) => {
  const { boss, op } = await openDemo(browser);
  await startAgent(boss);
  await expectLot(boss, "P", /waiting for answers/);
  await doAll(boss, 9);
  await expectLot(boss, "P", /booked/);
  await closeStudio(boss);

  const page = await signInOnPhone(browser, op, "recipient-a");
  const card = offer(page, "O-1");
  await card.getByLabel("Or say it in your own words").fill("We want to cancel this booking");
  await card.getByRole("button", { name: "Send" }).click();
  await expect(card.getByText("Nothing has changed yet")).toBeVisible();
  await expectNoSidewaysScroll(page);
  await expectLot(boss, "P", /booked/);
  await expect(log(boss)).toContainText("may want to cancel O-1");

  await card.getByRole("button", { name: "Not what I meant" }).click();
  await expect(card.getByText("Put aside. Nothing was changed.")).toBeVisible();
  await expectLot(boss, "P", /booked/);
});

test("a price written in a message becomes a new offer for everyone", async ({ browser }) => {
  const { boss, op } = await openDemo(browser);
  await startAgent(boss);
  const supplier = await signInOnPhone(browser, op, "supplier-a");
  const first = offer(supplier, "O-1");
  await first.getByRole("button", { name: "We need 100 dirhams for the lot, not 80" }).click();
  await first.getByRole("button", { name: "Send" }).click();
  await expect(first).toContainText("price for the lot AED 100 instead of AED 80. That works");
  await first.getByRole("button", { name: "Yes, change it" }).click();
  const second = supplier.getByRole("article", { name: /^Offer O-/ }).filter({ hasText: "AED 100" }).first();
  await expect(second.getByRole("button", { name: "Accept these terms" })).toBeVisible();
  await expect(log(boss)).toContainText("found a trip for AED 210");
});

test("pages refuse the wrong person and the wrong session", async ({ browser, page }) => {
  await page.goto("/supplier");
  await expect(page.getByRole("heading", { name: "You are not signed in" })).toBeVisible();
  const { op } = await openDemo(browser);
  const supplier = await signInOnPhone(browser, op, "supplier-a");
  await supplier.goto("/recipient");
  await expect(supplier.getByRole("heading", { name: "This page is for another role" })).toBeVisible();
  await supplier.goto("/operations/00000000-0000-0000-0000-000000000000");
  await expect(supplier.getByRole("heading", { name: "This tab is signed in to another operation" })).toBeVisible();
  await supplier.goto(`/enter?op=${op}&as=nobody`);
  await expect(supplier.getByRole("heading", { name: "This link does not work" })).toBeVisible();
});

test("declining asks why, and a paused agent books nothing until it resumes", async ({ browser }) => {
  const { boss, op } = await openDemo(browser);
  await startAgent(boss);
  const [recipientC, supplier, recipientA, driver] = await Promise.all(
    ["recipient-c", "supplier-a", "recipient-a", "driver"].map((who) => signInOnPhone(browser, op, who)),
  );
  await offer(recipientC!, "O-2").getByRole("button", { name: "Decline" }).click();
  await recipientC!.getByLabel("Reason").fill("Wrong colour");
  await recipientC!.getByRole("button", { name: "Send refusal" }).click();
  await expect(log(boss)).toContainText("Wrong colour");
  await expectLot(boss, "S", /^(?!.*lot S to Workshop C)/);

  await boss.getByRole("button", { name: "Settings" }).click();
  await boss.getByRole("button", { name: "Pause the agent" }).click();
  await expect(boss.getByRole("button", { name: "Resume the agent" })).toBeVisible();

  await Promise.all([accept(supplier!, "O-1"), accept(recipientA!, "O-1"), accept(driver!, "O-1")]);
  // Long enough for the worker to have booked it if pausing did not work.
  await boss.waitForTimeout(3000);
  await expectLot(boss, "P", /booking/);
  await boss.getByRole("button", { name: "Resume the agent" }).click();
  await expectLot(boss, "P", /booked/);
});

test("an example message fills the form and shows which words each fact came from", async ({ browser }) => {
  const { op } = await openDemo(browser);
  const page = await signInOnPhone(browser, op, "supplier-b");
  await page.getByRole("button", { name: "Add a lot" }).click();
  await page.getByRole("button", { name: "Use an example in Arabic" }).click();
  await expect(page.getByLabel("Message in English or Arabic")).toHaveValue(/6:45 مساءً/);
  await page.getByRole("button", { name: "Use an example in English" }).click();
  await expect(page.getByLabel("Name", { exact: true })).toHaveValue("MDF panels");
  await page.getByRole("button", { name: "Read the message" }).click();

  const card = page.locator("h3", { hasText: "MDF panels" }).locator("xpath=ancestor::div[contains(@class,'bg-card')][1]");
  await card.getByRole("button", { name: "Check and confirm" }).click();
  await expect(card.getByText("read by fixed rules")).toBeVisible();
  await expect(card.getByLabel("How many")).toHaveValue("6");
  await expect(card.getByText("From the text: “Ready 6:45pm”")).toBeVisible();
  await expect(card.getByText("What is the packed volume in litres?")).toBeVisible();
  await expectNoSidewaysScroll(page);
});

test("a page that nobody uses rests, and is up to date as soon as someone is back", async ({ browser }) => {
  const { boss, op } = await openDemo(browser);
  const page = await (await browser.newContext()).newPage();
  const answers: number[] = [];
  page.on("response", (r) => r.url().includes("/snapshot") && answers.push(r.status()));
  await page.clock.install();
  await page.goto(`/enter?op=${op}&as=supplier-a`);
  await expect(page.getByRole("heading", { name: "Messages" })).toBeVisible();
  // While nothing happens, the server only says so.
  await expect.poll(() => answers.at(-1)).toBe(204);

  await page.clock.fastForward("31:00");
  await expect(page.getByText("Nobody was here for half an hour.")).toBeVisible();
  const asked = answers.length;
  await startAgent(boss);
  await expectLot(boss, "P", /waiting/i);
  await page.clock.runFor(20_000);
  expect(answers.length).toBe(asked);

  await page.mouse.move(200, 200);
  await expect(offer(page, "O-1")).toBeVisible();
  await expect(page.getByText("Nobody was here for half an hour.")).toHaveCount(0);
});
