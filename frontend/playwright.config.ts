import { defineConfig, devices } from "@playwright/test";

const uiPort = 3400;
const e2eBaseUrl = process.env.E2E_BASE_URL ?? "http://localhost:3300";

export default defineConfig({
  testDir: "./tests",
  timeout: 45_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"]],
  use: {
    baseURL: `http://localhost:${uiPort}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    locale: "ru-RU",
    timezoneId: "Europe/Moscow",
  },
  projects: [
    {
      name: "ui",
      grepInvert: /@e2e/,
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
    },
    {
      name: "e2e",
      grep: /@e2e/,
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, baseURL: e2eBaseUrl },
    },
  ],
  webServer: {
    command: `pnpm exec next start -p ${uiPort}`,
    url: `http://localhost:${uiPort}`,
    reuseExistingServer: false,
    timeout: 120_000,
    env: {
      BACKEND_URL: "http://127.0.0.1:1",
    },
  },
});
