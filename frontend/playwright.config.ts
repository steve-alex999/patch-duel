import { defineConfig } from "@playwright/test";
import { existsSync } from "node:fs";
import { resolve } from "node:path";
const executablePath =
  process.env.PATCH_DUEL_BROWSER ||
  (existsSync("/usr/bin/chromium") ? "/usr/bin/chromium" : undefined);
export default defineConfig({
  testDir: "./tests",
  timeout: 90000,
  expect: { timeout: 20000 },
  workers: 1,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: "http://127.0.0.1:5175",
    viewport: { width: 1440, height: 1000 },
    trace: "retain-on-failure",
    launchOptions: { executablePath },
  },
  webServer: {
    command: "cd .. && .venv/bin/python scripts/dev.py",
    url: "http://127.0.0.1:5175",
    timeout: 30000,
    reuseExistingServer: false,
    gracefulShutdown: { signal: "SIGTERM", timeout: 10000 },
    env: {
      PATCH_DUEL_API_PORT: "8015",
      PATCH_DUEL_UI_PORT: "5175",
      PATCH_DUEL_DATA_DIR: resolve("../.data/e2e-" + process.pid),
      PATCH_DUEL_MODEL: "",
    },
  },
});
