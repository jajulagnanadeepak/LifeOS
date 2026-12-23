import { defineConfig, devices } from "@playwright/test";

/**
 * Browser end-to-end tests. They expect the API and the web app to be running:
 *   backend:  uvicorn app.main:app --port 8000   (with a dedicated database)
 *   frontend: npm run dev                         (http://localhost:5173, proxies /api)
 *
 * Projects
 *   desktop-chromium  installed Edge (PW_CHANNEL=msedge, default locally) or bundled Chromium (PW_CHANNEL="")
 *   desktop-firefox   Playwright Firefox          (npx playwright install firefox)
 *   desktop-webkit    Playwright WebKit = Safari's engine on Windows/Linux (not Apple Safari itself)
 *   android           Pixel 7 emulation (touch, mobile UA, 412x915) on Chromium
 *   tablet            iPad (gen 7) emulation on WebKit
 * Run a subset with: npx playwright test --project=desktop-firefox
 */
const channel = process.env.PW_CHANNEL === undefined ? "msedge" : process.env.PW_CHANNEL || undefined;

export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  expect: { timeout: 10_000 },
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:5173",
    headless: true,
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop-chromium", testIgnore: /devices\.spec/, use: { channel, viewport: { width: 1366, height: 860 } } },
    { name: "desktop-firefox", testIgnore: /devices\.spec/, use: { ...devices["Desktop Firefox"], viewport: { width: 1366, height: 860 } } },
    { name: "desktop-webkit", testIgnore: /devices\.spec/, use: { ...devices["Desktop Safari"], viewport: { width: 1366, height: 860 } } },
    { name: "android", testMatch: /devices\.spec/, use: { ...devices["Pixel 7"], channel } },
    { name: "tablet", testMatch: /devices\.spec/, use: { ...devices["iPad (gen 7)"] } },
  ],
});
