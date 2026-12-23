import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: process.env.PLAYWRIGHT_BASE_URL ?? "http://127.0.0.1:5173",
    trace: "on-first-retry",
    video:
      process.env.RECORD_WALKTHROUGH === "1"
        ? { mode: "on", size: { width: 1280, height: 800 } }
        : "retain-on-failure",
    viewport: { width: 1280, height: 800 },
    launchOptions: process.env.RECORD_WALKTHROUGH === "1" ? { slowMo: 300 } : undefined,
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
});
