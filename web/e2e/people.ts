import { test as base, expect, type Browser, type Page } from "@playwright/test";

/** Closes every page at the end of a test. An open 3D venue would go on drawing and slow the next tests down. */
export const test = base.extend<{ closePages: void }>({
  closePages: [
    async ({ browser }, use) => {
      await use();
      await Promise.all(browser.contexts().map((c) => c.close()));
    },
    { auto: true },
  ],
});

const PHONE = { width: 360, height: 740 };

type Evening = {
  venue?: "Exhibition hall" | "Waterfront stage" | "Hotel ballroom" | "Desert majlis";
  /** The 3D venue needs a graphics card to be quick, so most tests look at the picture instead. */
  live?: boolean;
};

/** The coordinator on a large screen, in a new private copy of the scenario. */
export async function openDemo(browser: Browser, { venue = "Exhibition hall", live = false }: Evening = {}): Promise<{ boss: Page; op: string }> {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: live ? undefined : "reduce" });
  if (!live) await context.addInitScript(() => localStorage.setItem("aftershow.picture", "on"));
  const boss = await context.newPage();
  await boss.goto("/");
  await boss.getByText(venue).click();
  await expect(boss.getByRole("radio", { name: venue })).toBeChecked();
  await boss.getByRole("button", { name: "Run it myself" }).click();
  await boss.waitForURL(/\/operations\//);
  await expect(startButton(boss)).toBeVisible();
  return { boss, op: new URL(boss.url()).pathname.split("/").at(-1)! };
}

const startButton = (boss: Page) => boss.getByRole("button", { name: "Start the agent and do it myself" });
const studioButton = (boss: Page) => boss.getByRole("button", { name: "Play a person", exact: true });

/** Starts the agent and waits for the drawer, which then opens by itself. A click at that moment would close it again. */
export async function startAgent(boss: Page) {
  await startButton(boss).click();
  await expect(studioButton(boss)).toHaveAttribute("aria-expanded", "true");
}

/** Another person with their own session, on a phone. */
export async function signInOnPhone(browser: Browser, op: string, handle: string): Promise<Page> {
  const context = await browser.newContext({ viewport: PHONE, hasTouch: true, reducedMotion: "reduce" });
  const page = await context.newPage();
  await page.goto(`/enter?op=${op}&as=${handle}`);
  await expect(page.getByRole("heading", { name: "Messages" })).toBeVisible();
  return page;
}

export async function expectNoSidewaysScroll(page: Page) {
  const extra = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(extra, `${page.url()} is wider than the phone`).toBeLessThanOrEqual(0);
}

export const offer = (page: Page, code: string) => page.getByRole("article", { name: `Offer ${code}`, exact: true });

export async function accept(page: Page, code: string) {
  await offer(page, code).getByRole("button", { name: "Accept these terms" }).click();
  await expect(offer(page, code).getByRole("button", { name: "Accept these terms" })).toHaveCount(0);
}

/** The row of a lot in the timeline. Its name says the offer, where it goes and how far it is. */
export const lot = (boss: Page, code: string) =>
  boss.getByRole("region", { name: "Dispatch timeline" }).getByRole("button", { name: new RegExp(`\\blot ${code}[ ,]`, "i") });

export const expectLot = (boss: Page, code: string, says: RegExp) => expect(lot(boss, code)).toHaveAccessibleName(says);

export const log = (boss: Page) => boss.getByRole("region", { name: "Agent log", exact: true });

/** One figure of the strip that is on every tab. */
export const expectFigure = (boss: Page, label: string, value: string) =>
  expect(boss.getByRole("region", { name: "Key figures" })).toContainText(label + value);

export const openTab = (boss: Page, name: string) => boss.getByRole("navigation", { name: "Views" }).getByRole("button", { name }).click();

/** Opens the drawer with everything that exists only because this is a demo. */
export async function studio(boss: Page) {
  const button = studioButton(boss);
  if ((await button.getAttribute("aria-expanded")) !== "true") await button.click();
  return boss.getByRole("complementary", { name: "Play a person" });
}

export async function closeStudio(boss: Page) {
  await (await studio(boss)).getByRole("button", { name: "Close this panel" }).click();
}

/** Lets the demo act for everybody who has to do something now. */
export async function doAll(boss: Page, steps: number) {
  await (await studio(boss)).getByRole("button", { name: `Do all ${steps} as those people` }).click();
}

/** Moves the scenario clock with the buttons in the studio until it shows this time. */
export async function clockTo(boss: Page, time: string) {
  const clock = (await studio(boss)).getByRole("region", { name: "Scenario clock" });
  const now = clock.locator("strong");
  for (let i = 0; i < 40; i++) {
    const shown = (await now.textContent())!;
    if (shown === time) return;
    expect(shown < time, `the clock is at ${shown}, past ${time}`).toBe(true);
    const jump = clock.getByRole("button", { name: /^Go to \d/ });
    const target = (await jump.count()) ? (await jump.textContent())!.replace("Go to ", "") : "99:99";
    await (target <= time ? jump : clock.getByRole("button", { name: "5 min later" })).click();
    await expect(now).not.toHaveText(shown);
  }
  throw new Error(`never reached ${time}`);
}
