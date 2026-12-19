import { defineConfig } from "@playwright/test";

/**
 * Browser end-to-end tests. They expect the API and the web app to be running:
 *   backend:  uvicorn app.main:app --port 8000   (with a dedicated database)
 *   frontend: npm run dev                         (http://localhost:5173, proxies /api)
 * Uses an installed browser channel (msedge/chrome) so no browser download is required;
 * override with PW_CHANNEL, or unset it to use Playwright's bundled Chromium.
 */
export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  expect: { timeout: 10_000 },
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:5173",
    channel: process.env.PW_CHANNEL === undefined ? "msedge" : process.env.PW_CHANNEL || undefined,
    headless: true,
    viewport: { width: 1366, height: 860 },
    trace: "retain-on-failure",
  },
});
