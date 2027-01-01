import { expect } from "@playwright/test";
import { expectNoSidewaysScroll, openDemo, test } from "./people";

test("every page leads to what the demo stores", async ({ browser }) => {
  const { boss } = await openDemo(browser);
  await boss.getByRole("button", { name: "Settings" }).click();
  await boss.getByRole("link", { name: "What this demo stores" }).click();
  await expect(boss.getByRole("heading", { name: "What this demo stores", level: 1 })).toBeVisible();
  await boss.setViewportSize({ width: 360, height: 740 });
  await expectNoSidewaysScroll(boss);
  expect(await boss.context().cookies()).toEqual([]);
});
