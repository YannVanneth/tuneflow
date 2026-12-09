import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig, devices } from "@playwright/test";

// End-to-end tests run against the real API (fresh SQLite database and data folder in a new temp dir per run) and
// the Next.js dev server. Calls that would reach outside services (/api/settings/*/test) are intercepted in the specs.
// The temp dir is chosen once in the main process; workers inherit it through the environment.
process.env.TF_E2E_DIR ??= mkdtempSync(join(tmpdir(), "tuneflow-e2e-"));
const dir = process.env.TF_E2E_DIR;

export default defineConfig({
  testDir: "tests/e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [["list"]],
  use: { ...devices["Desktop Chrome"], channel: "chromium", baseURL: "http://localhost:3000", trace: "retain-on-failure" },
  // Both specs share one install: setup.spec creates the admin and finishes the wizard, admin.spec builds on it.
  projects: [
    { name: "setup", testMatch: /setup\.spec\.ts/ },
    { name: "admin", testMatch: /admin\.spec\.ts/, dependencies: ["setup"] },
  ],
  webServer: [
    {
      command: "uv run uvicorn tuneflow_api.main:app --port 8000",
      cwd: "../api",
      url: "http://localhost:8000/api/health",
      reuseExistingServer: false,
      timeout: 120_000,
      env: { TUNEFLOW_DATA_DIR: join(dir, "data"), TUNEFLOW_DATABASE_URL: `sqlite:///${join(dir, "e2e.db")}` },
    },
    {
      command: "bun run dev",
      url: "http://localhost:3000/",
      reuseExistingServer: false,
      timeout: 180_000,
    },
  ],
});
