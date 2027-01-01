import { expect } from "@playwright/test";
import { accept, clockTo, closeStudio, doAll, expectFigure, expectLot, expectNoSidewaysScroll, offer, openDemo, openTab, signInOnPhone, startAgent, test } from "./people";

test("a cancelled booking is recovered and only confirmed receipts count", async ({ browser }) => {
  test.setTimeout(120_000);
  const { boss, op } = await openDemo(browser);
  const [supplierA, supplierB, recipientA, recipientB, recipientC, recipientD, driver] = await Promise.all(
    ["supplier-a", "supplier-b", "recipient-a", "recipient-b", "recipient-c", "recipient-d", "driver"].map((who) =>
      signInOnPhone(browser, op, who),
    ),
  );
  const all = [supplierA!, supplierB!, recipientA!, recipientB!, recipientC!, recipientD!, driver!];
  const mass = boss.getByRole("region", { name: "Where the material is" });
  /** What the evidence tab counts in each state. A state without material is not listed. */
  const evidence = async (...lines: string[]) => {
    await openTab(boss, "Evidence");
    for (const line of lines) await expect(mass).toContainText(line);
    await openTab(boss, "Operations");
  };

  await test.step("the agent plans and sends offers", async () => {
    await startAgent(boss);
    await expectLot(boss, "P", /lot P to Workshop A, waiting for answers/);
    await expectLot(boss, "C", /^Lot C, looking for a match/);
    await expectFigure(boss, "Awaiting answers", "156 kg");
    await expectFigure(boss, "Unmatched", "80 kg");
    await evidence("Offered, not booked 156 kg", "Not counted: lot X");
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
    await expectFigure(boss, "Booked", "156 kg");
    await evidence("Booked, not collected 156 kg", "0 kg received for reuse");
    await openTab(boss, "Costs");
    await expect(boss.getByRole("region", { name: "Budget" })).toContainText("AED 430");
    await openTab(boss, "Operations");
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

    await expectLot(boss, "P", /O-4, lot P to Workshop B, waiting for answers.*O-1 to Workshop A did not go ahead/);
    const fresh = offer(recipientB!, "O-4");
    await expect(fresh).toContainText("Answer by 18:50");
    await expect(fresh).toContainText("Earlier answers do not carry over");
    await expectLot(boss, "S", /booked/);
    await expectLot(boss, "T", /booked/);

    await Promise.all([accept(supplierA!, "O-4"), accept(recipientB!, "O-4"), accept(driver!, "O-4")]);
    await expectLot(boss, "P", /O-4, lot P to Workshop B, booked/);
    await openTab(boss, "Costs");
    await expect(boss.getByRole("region", { name: "Budget" })).toContainText("AED 455");
    await expect(boss.getByText(/Lot P: O-1 was cancelled/).locator("..")).toContainText("AED 25 more");
    await openTab(boss, "Operations");
  });

  await test.step("the drawer answers why B", async () => {
    await closeStudio(boss);
    await boss.getByRole("button", { name: "Why Workshop B?" }).click();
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
    await expect(theirs.getByRole("button", { name: "Confirm pickup" })).toHaveCount(0);
    await expectLot(boss, "P", /lot P to Workshop B, booked/);

    await mine.getByLabel("How many did you count?").fill("8");
    await mine.getByRole("button", { name: "Confirm pickup" }).click();
    await expectLot(boss, "P", /with the carrier/);
    await evidence("With the carrier 96 kg");
    for (const page of [supplierA!, driver!]) await expectNoSidewaysScroll(page);
  });

  await test.step("delivery of P is confirmed by hand", async () => {
    await clockTo(boss, "19:40");
    await doAll(boss, 2);
    await expectLot(boss, "S", /with the carrier/);
    await clockTo(boss, "20:00");
    await doAll(boss, 2);
    await expectLot(boss, "T", /with the carrier/);
    await clockTo(boss, "20:25");

    const theirs = recipientB!.getByRole("article", { name: "Handover of lot P" });
    const code = (await theirs.getByText(/^Delivery code/).locator("strong").textContent())!;
    const mine = driver!.getByRole("article", { name: "Handover of lot P" });
    await mine.getByLabel("Delivery code from the recipient").fill(code);
    await mine.getByLabel("How many did you count?").fill("8");
    await mine.getByRole("button", { name: "Confirm delivery" }).click();
    await expectFigure(boss, "Received", "0 kg");

    await theirs.getByLabel("How many did you count?").fill("8");
    await theirs.getByLabel("What will you use them for?").fill("Walls for our next booth");
    await theirs.getByRole("button", { name: "Confirm delivery" }).click();
    await expectFigure(boss, "Received", "96 kg");
    await expectNoSidewaysScroll(recipientB!);
  });

  await test.step("the rest arrives, the venue closes and the numbers add up", async () => {
    await doAll(boss, 4);
    await expectFigure(boss, "Received", "156 kg");
    await clockTo(boss, "22:00");
    await expectFigure(boss, "Unmatched", "80 kg");
    await evidence("156 kg received for reuse", "66%", "Unplaced at close 80 kg");
    await expect(boss.getByRole("region", { name: "Key figures" })).toContainText("Venue closed");
    await closeStudio(boss);
    const result = boss.getByRole("region", { name: "In focus" });
    await expect(result).toContainText("156 kg");
    await expect(result).toContainText("AED 455");

    await boss.getByText("1 thing needs a person").click();
    await boss.getByRole("button", { name: "Settle this" }).click();
    await boss.getByLabel("What happened to lot C?").selectOption("RETURNED_TO_SUPPLIER");
    await boss.getByLabel("Note for the record").fill("Collected by Supplier B");
    await boss.getByRole("button", { name: "Record it" }).click();
    await expect(boss.getByText("1 thing needs a person")).toHaveCount(0);
  });
});
