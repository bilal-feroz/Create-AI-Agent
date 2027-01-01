import { expect, test } from "@playwright/test";
import { lot, openDemo } from "./people";

test("the demo controls lead from the start to the recovery", async ({ browser }) => {
  const { boss } = await openDemo(browser);
  const dock = boss.getByRole("region", { name: "Demo controls" });
  await expect(dock).toContainText("Start the agent in the control room");
  await expect(boss.getByText("Nothing yet. The agent has not started.")).toBeVisible();

  await boss.getByRole("button", { name: "Start the agent" }).click();
  await dock.getByRole("button", { name: /^Do all 9/ }).click();

  await expect(dock).toContainText("let a buyer drop out");
  await dock.getByRole("button", { name: "Make Recipient A cancel" }).click();
  await expect(lot(boss, "P")).toContainText("Recipient B");
  await dock.getByRole("button", { name: /^Do all 3/ }).click();

  await expect(lot(boss, "P")).toContainText("Booked");
  await expect(boss.getByRole("region", { name: "Where the material is" })).toContainText("AED 25 more");
  await expect(dock).toContainText("Move the clock to the next event");
  await expect(dock.getByRole("button", { name: /^Make Recipient/ })).toHaveCount(0);

  await dock.getByRole("link", { name: "Everyone's pages, and start over" }).click();
  await expect(boss.getByRole("button", { name: "Reset this scenario" })).toBeVisible();
});

test("the cancellation is not offered when it is too late to recover", async ({ browser }) => {
  const { boss } = await openDemo(browser);
  const dock = boss.getByRole("region", { name: "Demo controls" });
  await boss.getByRole("button", { name: "Start the agent" }).click();
  await dock.getByRole("button", { name: /^Do all 9/ }).click();
  await expect(dock.getByRole("button", { name: "Make Recipient A cancel" })).toBeVisible();
  for (const time of ["18:20", "18:25", "18:30", "18:35", "18:40", "18:45", "18:50"]) {
    await dock.getByRole("button", { name: "5 min later" }).click();
    await expect(boss.getByRole("banner")).toContainText(time);
  }
  await expect(dock.getByRole("button", { name: "Make Recipient A cancel" })).toHaveCount(0);
  await expect(dock).toContainText("Move the clock to the next event");
});
