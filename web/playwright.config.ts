import { defineConfig, devices } from "@playwright/test";

const NODE_BIN = process.execPath;
const standaloneServerCommand = [
  "npm run build",
  "cp -R public .next/standalone/",
  "mkdir -p .next/standalone/.next",
  "cp -R .next/static .next/standalone/.next/static",
  `${NODE_BIN} .next/standalone/server.js`,
].join(" && ");
const reuseExistingServer = process.env.PLAYWRIGHT_REUSE_EXISTING_SERVER === "1";
const webServer = reuseExistingServer
  ? undefined
  : {
      command: `HOSTNAME=127.0.0.1 PORT=3000 ${standaloneServerCommand}`,
      port: 3000,
      reuseExistingServer: false,
      timeout: 120_000,
    };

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
  webServer,
});
