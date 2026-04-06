import { defineConfig, devices } from "@playwright/test";

const NODE_BIN = process.execPath;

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
    command: `npm run build && ${NODE_BIN} node_modules/next/dist/bin/next start --port 3000 --hostname 127.0.0.1`,
    port: 3000,
    reuseExistingServer: false,
    timeout: 120_000,
  },
});
