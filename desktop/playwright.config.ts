import { defineConfig, devices } from "@playwright/test";

/**
 * Playwright e2e config (§5.6).
 *
 * Boots the Vite UI dev server and runs the specs under ./e2e against it.
 * Requires `npm i -D @playwright/test` and `npx playwright install` in CI.
 */
export default defineConfig({
  testDir: "./e2e",
  timeout: 30_000,
  expect: { timeout: 5_000 },
  use: {
    baseURL: process.env.GLEANCHWAH_UI_URL ?? "http://localhost:5173",
    trace: "on-first-retry",
    screenshot: "only-on-failure",
  },
  webServer: {
    command: "npm --prefix ui run dev",
    url: "http://localhost:5173",
    reuseExistingServer: true,
    timeout: 60_000,
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
