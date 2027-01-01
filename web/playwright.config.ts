import { defineConfig } from "@playwright/test";

/**
 * Needs a running API, worker and web app. By default Playwright uses its own browser
 * (npx playwright install chromium). Set E2E_CHANNEL=chrome to use the Chrome you already have.
 */
export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  workers: 4,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  forbidOnly: !!process.env.CI,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    channel: process.env.E2E_CHANNEL,
    actionTimeout: 15_000,
    navigationTimeout: 15_000,
    trace: "retain-on-failure",
    timezoneId: "Asia/Dubai",
  },
  // Without a graphics card the processor draws the 3D venue, so that test has the machine to itself, at the end.
  projects: [
    { name: "pages", grepInvert: /3D venue/ },
    { name: "3D", grep: /3D venue/, dependencies: ["pages"] },
  ],
});
