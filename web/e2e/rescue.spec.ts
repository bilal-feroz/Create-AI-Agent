import { expect, test } from "@playwright/test";
import { accept, clockTo, expectNoSidewaysScroll, lot, offer, openDemo, signInOnPhone } from "./people";

test("a cancelled booking is recovered and only confirmed receipts count", async ({ browser }) => {
  const { boss, op } = await openDemo(browser);
  const [supplierA, supplierB, recipientA, recipientB, recipientC, recipientD, driver] = await Promise.all(
    ["supplier-a", "supplier-b", "recipient-a", "recipient-b", "recipient-c", "recipient-d", "driver"].map((who) =>
      signInOnPhone(browser, op, who),
    ),
  );
  const all = [supplierA!, supplierB!, recipientA!, recipientB!, recipientC!, recipientD!, driver!];
  const mass = boss.getByRole("region", { name: "Where the material is" });
  const bucket = (label: string) => mass.getByRole("button", { name: new RegExp(label) });

  await test.step("the agent plans and sends offers", async () => {
    await boss.getByRole("button", { name: "Start the agent" }).click();
    await expect(lot(boss, "P")).toContainText("Offered");
    await expect(lot(boss, "C")).toContainText("No safe option yet");
    await expect(lot(boss, "X")).toContainText("Excluded");
    await expect(bucket("Offered, not booked")).toContainText("156 kg");
  });

  await test.step("each side accepts on their own phone", async () => {
    await Promise.all([
      accept(supplierA!, "O-1").then(() => accept(supplierA!, "O-2")),
      accept(supplierB!, "O-3"),
      accept(recipientA!, "O-1"),
      accept(recipientC!, "O-2"),
      accept(recipientD!, "O-3"),
      accept(driver!, "O-1").then(() => accept(driver!, "O-2")).then(() => accept(driver!, "O-3")),
    ]);
    await expect(bucket("Booked, not collected")).toContainText("156 kg");
    await expect(mass).toContainText("AED 430");
    await expect(bucket("Received for reuse")).toContainText("0 kg");
    for (const page of all) await expectNoSidewaysScroll(page);
  });

  const oldCode = await supplierA!
    .getByRole("article", { name: "Handover of lot P" })
    .getByText(/^Pickup code/)
    .locator("strong")
    .textContent();

  await test.step("recipient A cancels and the agent finds recipient B", async () => {
    await clockTo(boss, "18:35");
    await offer(recipientA!, "O-1").getByRole("button", { name: "Cancel this booking" }).click();
    await recipientA!.getByLabel("Reason").fill("Our event was postponed");
    await recipientA!.getByRole("button", { name: "Cancel it" }).click();

    await expect(lot(boss, "P")).toContainText("Recipient B");
    await expect(lot(boss, "P")).toContainText("AED 215");
    const fresh = offer(recipientB!, "O-4");
    await expect(fresh).toContainText("Answer by 18:50");
    await expect(fresh).toContainText("Earlier answers do not carry over");
    await expect(lot(boss, "S")).toContainText("Booked");
    await expect(lot(boss, "T")).toContainText("Booked");

    await Promise.all([accept(supplierA!, "O-4"), accept(recipientB!, "O-4"), accept(driver!, "O-4")]);
    await expect(lot(boss, "P")).toContainText("Booked");
    await expect(mass).toContainText("AED 455");
    await expect(mass).toContainText("AED 25 more");
    const timeline = boss.getByRole("region", { name: "Timeline" });
    await expect(timeline.getByRole("button", { name: /O-1, lot P to A, Cancelled/ })).toBeVisible();
    await expect(timeline.getByRole("button", { name: /O-4, lot P to B, Booked/ })).toBeVisible();
  });

  await test.step("the drawer answers why B", async () => {
    await lot(boss, "P").click();
    const drawer = boss.getByRole("dialog", { name: "Lot P" });
    await expect(drawer.getByRole("heading", { name: "Why B?" })).toBeVisible();
    await expect(drawer).toContainText("Our event was postponed");
    await expect(drawer).toContainText("It costs AED 215 delivered. Their limit is AED 230.");
    await drawer.getByRole("button", { name: "Close" }).click();
  });

  await test.step("pickup needs both people and the current code", async () => {
    await clockTo(boss, "19:20");
    const mine = supplierA!.getByRole("article", { name: "Handover of lot P" });
    const theirs = driver!.getByRole("article", { name: "Handover of lot P" });
    const code = (await mine.getByText(/^Pickup code/).locator("strong").textContent())!;
    expect(code).not.toBe(oldCode);

    await theirs.getByLabel("Pickup code from the supplier").fill(oldCode!);
    await theirs.getByLabel("How many did you count?").fill("8");
    await theirs.getByRole("button", { name: "Confirm pickup" }).click();
    await expect(theirs.getByRole("alert")).toBeVisible();

    await theirs.getByLabel("Pickup code from the supplier").fill(code);
    await theirs.getByRole("button", { name: "Confirm pickup" }).click();
    await expect(lot(boss, "P")).toContainText("Pickup to be confirmed by supplier");
    await expect(bucket("With the carrier")).toContainText("0 kg");

    await mine.getByLabel("How many did you count?").fill("8");
    await mine.getByRole("button", { name: "Confirm pickup" }).click();
    await expect(bucket("With the carrier")).toContainText("96 kg");
    for (const page of [supplierA!, driver!]) await expectNoSidewaysScroll(page);
  });

  await test.step("delivery of P is confirmed by hand", async () => {
    await clockTo(boss, "19:40");
    await boss.getByRole("button", { name: /^Do all 2/ }).click();
    await expect(lot(boss, "S")).toContainText("With the carrier");
    await clockTo(boss, "20:00");
    await boss.getByRole("button", { name: /^Do all 2/ }).click();
    await expect(lot(boss, "T")).toContainText("With the carrier");
    await clockTo(boss, "20:25");

    const theirs = recipientB!.getByRole("article", { name: "Handover of lot P" });
    const code = (await theirs.getByText(/^Delivery code/).locator("strong").textContent())!;
    const mine = driver!.getByRole("article", { name: "Handover of lot P" });
    await mine.getByLabel("Delivery code from the recipient").fill(code);
    await mine.getByLabel("How many did you count?").fill("8");
    await mine.getByRole("button", { name: "Confirm delivery" }).click();
    await expect(bucket("Received for reuse")).toContainText("0 kg");

    await theirs.getByLabel("How many did you count?").fill("8");
    await theirs.getByLabel("What will you use them for?").fill("Walls for our next booth");
    await theirs.getByRole("button", { name: "Confirm delivery" }).click();
    await expect(bucket("Received for reuse")).toContainText("96 kg");
    await expectNoSidewaysScroll(recipientB!);
  });

  await test.step("the rest arrives, the venue closes and the numbers add up", async () => {
    await boss.getByRole("button", { name: /^Do all 4/ }).click();
    await expect(bucket("Received for reuse")).toContainText("156 kg");
    await clockTo(boss, "22:00");
    await expect(bucket("Unplaced at close")).toContainText("80 kg");
    await expect(mass).toContainText("66.1%");
    await expect(mass).toContainText("AED 455");
    await expect(mass.getByText("Proven installed").locator("..")).toContainText("0 kg");
    await expect(boss.getByRole("banner")).toContainText("Closed");

    await boss.getByRole("button", { name: "Settle this" }).click();
    await boss.getByLabel("What happened to lot C?").selectOption("RETURNED_TO_SUPPLIER");
    await boss.getByLabel("Note for the record").fill("Collected by Supplier B");
    await boss.getByRole("button", { name: "Record it" }).click();
    await expect(boss.getByText("Nothing needs you.")).toBeVisible();
  });
});
