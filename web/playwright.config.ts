import { defineConfig, devices } from "@playwright/test";

const NODE_BIN = "/Users/terrywong/.fnm/node-versions/v22.22.0/installation/bin/node";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  workers: process.env.CI ? 1 : undefined,
  reporter: "html",
  use: {
    baseURL: "http://127.0.0.1:3000",
    trace: "on-first-retry",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
  webServer: {
    command: `${NODE_BIN} node_modules/next/dist/bin/next dev --port 3000 --hostname 127.0.0.1`,
    port: 3000,
    reuseExistingServer: !process.env.CI,
    timeout: 30_000,
  },
});
