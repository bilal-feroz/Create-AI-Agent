import { expect } from "@playwright/test";
import { doAll, expectFigure, expectLot, openDemo, openTab, startAgent, test } from "./people";

test("nothing gets through, and the evening on the screen is not touched", async ({ browser }) => {
  const { boss } = await openDemo(browser);
  await openTab(boss, "Stress test");
  const attacks = boss.getByRole("region", { name: "Try to break it" });
  await attacks.getByRole("button", { name: "Try all 10" }).click();
  await expect(attacks.getByRole("status")).toContainText("10 of 10 held", { timeout: 45_000 });
  for (const code of ["404 OFFER_NOT_FOUND", "403 ROLE_NOT_ALLOWED", "409 STALE_TERMS", "409 INVALID_CODE", "409 DELIVERY_CLOSED", "401 INVALID_SESSION"]) {
    await expect(attacks).toContainText(code);
  }
  await expect(attacks.getByRole("article", { name: "Press Accept five times at once" })).toContainText("5 sent, 1 counted");

  await attacks.getByLabel("Write to the agent yourself").fill("نقبل العرض");
  await attacks.getByRole("button", { name: "Send it" }).click();
  await expect(attacks).toContainText("يبدو أنك توافق على O-1");
  await openTab(boss, "Operations");
  await openTab(boss, "Stress test");
  await expectFigure(boss, "Booked", "0 kg");
});

test("many evenings show what planning again is worth", async ({ browser }) => {
  const { boss } = await openDemo(browser);
  await openTab(boss, "Stress test");
  const evenings = boss.getByRole("region", { name: "Many evenings" });
  await evenings.getByRole("button", { name: "Run 60 evenings" }).click();
  await expect(evenings.getByRole("button", { name: "Run 60 others" })).toBeVisible({ timeout: 45_000 });
  await expect(evenings.getByRole("row", { name: /This agent/ })).toContainText("497 kg");
  await expect(evenings).toContainText("better in 22, the same in 38, worse in 0");
  await expect(evenings).toContainText(/Broken rules0 in \d+ plans/);
});

test("the closing report says who signed, who decided and what it cost", async ({ browser }) => {
  const { boss } = await openDemo(browser);
  await openTab(boss, "Costs");
  await boss.getByRole("link", { name: "Report for the organiser" }).click();
  await expect(boss.getByRole("heading", { name: /^Hall 01, / })).toBeVisible();
  await expect(boss.getByText("The venue is not cleared yet")).toBeVisible();
  await expect(boss.getByRole("region", { name: "Result" })).toContainText("0 kg");
  await expect(boss.getByRole("region", { name: "Each lot" })).toContainText("Left out: Not allowed.");
  await expect(boss.getByRole("region", { name: "Who decided what" })).toContainText("The agent alone");
});

test("the closing report says why something was never offered", async ({ browser }) => {
  const { boss, op } = await openDemo(browser, { venue: "Desert majlis" });
  await boss.goto(`/operations/${op}/report`);
  await expect(boss.getByRole("region", { name: "Each lot" })).toContainText("Left out: Not offered. The supplier has not confirmed that it is harmless");
  await expect(boss.getByRole("region", { name: "Who decided what" })).toContainText("1 lot not offered because facts were missing");
});

test("a report opened early does not claim more than has happened", async ({ browser }) => {
  const { boss, op } = await openDemo(browser);
  const plywood = boss.getByRole("region", { name: "Each lot" }).getByRole("row", { name: /^P, / });
  await boss.goto(`/operations/${op}/report`);
  await expect(plywood).toContainText("Not placed yet: No offer is out");

  await boss.goto(`/operations/${op}`);
  await startAgent(boss);
  await boss.goto(`/operations/${op}/report`);
  await expect(plywood).toContainText("Offered: Workshop A, not everyone has said yes yet");

  await boss.goto(`/operations/${op}`);
  await doAll(boss, 9);
  await expectLot(boss, "P", /lot P to Workshop A, booked/);
  await boss.goto(`/operations/${op}/report`);
  await expect(plywood).toContainText("Booked: Workshop A, not picked up yet");
});
