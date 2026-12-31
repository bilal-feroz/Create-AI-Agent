import { expect, type Browser, type Page } from "@playwright/test";

const PHONE = { width: 360, height: 740 };

/** The coordinator on a large screen, in a new private copy of the scenario. */
export async function openDemo(browser: Browser): Promise<{ boss: Page; op: string }> {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const boss = await context.newPage();
  await boss.goto("/");
  await boss.getByRole("button", { name: "Open a demo" }).click();
  await boss.waitForURL(/\/operations\//);
  await expect(boss.getByRole("button", { name: "Start the agent" })).toBeVisible();
  return { boss, op: boss.url().split("/").at(-1)! };
}

/** Another person with their own session, on a phone. */
export async function signInOnPhone(browser: Browser, op: string, handle: string): Promise<Page> {
  const context = await browser.newContext({ viewport: PHONE, hasTouch: true });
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

export const lot = (boss: Page, code: string) => boss.getByRole("button", { name: new RegExp(`^Open lot ${code},`) });

/** Moves the scenario clock with the buttons on the page until it shows this time. */
export async function clockTo(boss: Page, time: string) {
  const now = boss.getByRole("banner").getByRole("definition").first();
  for (let i = 0; i < 40; i++) {
    const shown = (await now.textContent())!;
    if (shown === time) return;
    expect(shown < time, `the clock is at ${shown}, past ${time}`).toBe(true);
    const jump = boss.getByRole("button", { name: /^Go to \d/ });
    const target = (await jump.count()) ? (await jump.textContent())!.replace("Go to ", "") : "99:99";
    await (target <= time ? jump : boss.getByRole("button", { name: "5 min later" })).click();
    await expect(now).not.toHaveText(shown);
  }
  throw new Error(`never reached ${time}`);
}
