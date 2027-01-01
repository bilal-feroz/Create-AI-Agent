import { expect } from "@playwright/test";
import { closeStudio, doAll, expectLot, expectNoSidewaysScroll, log, openDemo, signInOnPhone, startAgent, studio, test } from "./people";

test("someone scans the code, changes their mind, and the big screen recovers", async ({ browser }) => {
  const { boss, op } = await openDemo(browser);
  await startAgent(boss);
  await doAll(boss, 9);
  await expectLot(boss, "P", /lot P to Workshop A, booked/);

  await (await studio(boss)).getByRole("button", { name: "Let someone join by phone" }).click();
  const box = boss.getByRole("dialog", { name: "Join by phone" });
  await expect(box.getByRole("img", { name: "Code that opens the page of Recipient A" })).toBeVisible();
  const link = await box.getByRole("link", { name: "Open it in a new tab instead" }).getAttribute("href");
  expect(link).toContain(`op=${op}&as=recipient-a&joined=1`);
  await box.getByRole("button", { name: "Close" }).click();
  await closeStudio(boss);

  const context = await browser.newContext({ viewport: { width: 360, height: 740 }, hasTouch: true });
  const phone = await context.newPage();
  await phone.goto(link!);
  await expect(phone.getByRole("heading", { name: "You are now Recipient A" })).toBeVisible();
  await expectNoSidewaysScroll(phone);
  const card = phone.getByRole("article", { name: "Offer O-1", exact: true });
  await card.getByLabel("Or say it in your own words").fill("Please cancel, our event was postponed");
  await card.getByRole("button", { name: "Send" }).click();
  await card.getByRole("button", { name: "Yes, cancel it" }).click();

  await expectLot(boss, "P", /lot P to Workshop B, waiting for answers/);
  await expect(log(boss)).toContainText("Workshop B");
});

test("a reply and its suggestion are still there after the page is loaded again", async ({ browser }) => {
  const { boss, op } = await openDemo(browser);
  await startAgent(boss);
  const phone = await signInOnPhone(browser, op, "driver");
  const card = phone.getByRole("article", { name: "Offer O-1", exact: true });
  await card.getByRole("button", { name: "Stuck in traffic, 5 minutes late" }).click();
  await card.getByRole("button", { name: "Send" }).click();
  await expect(card).toContainText("loading starts 19:05 instead of 19:00. That works");
  await phone.reload();
  await expect(card).toContainText("Stuck in traffic, 5 minutes late");
  await card.getByRole("button", { name: "Yes, change it" }).click();
  await expect(phone.getByRole("article", { name: "Offer O-4", exact: true })).toContainText("19:05 to 19:25");
});
