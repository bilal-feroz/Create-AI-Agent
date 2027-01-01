import { expect, test } from "@playwright/test";
import { expectNoSidewaysScroll, lot, openDemo, signInOnPhone } from "./people";

test("someone scans the code, changes their mind, and the big screen recovers", async ({ browser }) => {
  const { boss, op } = await openDemo(browser);
  const dock = boss.getByRole("region", { name: "Demo controls" });
  await boss.getByRole("button", { name: "Start the agent" }).click();
  await dock.getByRole("button", { name: /^Do all 9/ }).click();
  await expect(lot(boss, "P")).toContainText("Booked");

  await dock.getByRole("button", { name: "Let someone join by phone" }).click();
  const box = boss.getByRole("dialog", { name: "Join by phone" });
  await expect(box.getByRole("img", { name: "Code that opens the page of Recipient A" })).toBeVisible();
  const link = await box.getByRole("link", { name: "Open it in a new tab instead" }).getAttribute("href");
  expect(link).toContain(`op=${op}&as=recipient-a&joined=1`);
  await box.getByRole("button", { name: "Close" }).click();

  const context = await browser.newContext({ viewport: { width: 360, height: 740 }, hasTouch: true });
  const phone = await context.newPage();
  await phone.goto(link!);
  await expect(phone.getByRole("heading", { name: "You are now Recipient A" })).toBeVisible();
  await expectNoSidewaysScroll(phone);
  const card = phone.getByRole("article", { name: "Offer O-1", exact: true });
  await card.getByLabel("Or say it in your own words").fill("Please cancel, our event was postponed");
  await card.getByRole("button", { name: "Send" }).click();
  await card.getByRole("button", { name: "Yes, cancel it" }).click();

  await expect(lot(boss, "P")).toContainText("Recipient B");
  await expect(boss.getByRole("status", { name: "Latest from the agent" })).toContainText("Workshop B");
});

test("a reply and its suggestion are still there after the page is loaded again", async ({ browser }) => {
  const { boss, op } = await openDemo(browser);
  await boss.getByRole("button", { name: "Start the agent" }).click();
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
