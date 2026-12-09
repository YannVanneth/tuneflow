import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig, devices } from "@playwright/test";

// End-to-end tests run against the real API (fresh SQLite database and data folder in a new temp dir per run) and
// the Next.js dev server. Calls that would reach outside services (/api/settings/*/test) are intercepted in the specs.
// The API runs in GPU demo mode, so demo-run.spec can start a training end to end with nothing rented: the API
// simulates the GPU itself (no arq worker needed), over TUNEFLOW_DEMO_GPU_SECONDS.
// The temp dir is chosen once in the main process; workers inherit it through the environment.
process.env.TF_E2E_DIR ??= mkdtempSync(join(tmpdir(), "tuneflow-e2e-"));
const dir = process.env.TF_E2E_DIR;
// The web port can move (TF_E2E_WEB_PORT) so the tests run while the app itself is up on 3000.
const webPort = process.env.TF_E2E_WEB_PORT ?? "3000";

export default defineConfig({
  testDir: "tests/e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [["list"]],
  use: { ...devices["Desktop Chrome"], channel: "chromium", baseURL: `http://localhost:${webPort}`, trace: "retain-on-failure" },
  // Both specs share one install: setup.spec creates the admin and finishes the wizard, admin.spec builds on it.
  projects: [
    { name: "setup", testMatch: /setup\.spec\.ts/ },
    { name: "admin", testMatch: /(admin|runs|new-run|demo-run|demo-files-to-training|demo-project-to-training|builds|review|canvas|projects|overflow|notifications|compare|playground)\.spec\.ts/, dependencies: ["setup"] },
  ],
  webServer: [
    {
      command: "uv run uvicorn tuneflow_api.main:app --port 8000",
      cwd: "../api",
      url: "http://localhost:8000/api/health",
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        TUNEFLOW_DATA_DIR: join(dir, "data"),
        TUNEFLOW_DATABASE_URL: `sqlite:///${join(dir, "e2e.db")}`,
        TUNEFLOW_DEMO_GPU: "1",
        TUNEFLOW_DEMO_GPU_SECONDS: "90",
      },
    },
    {
      command: `bun run dev --port ${webPort}`,
      url: `http://localhost:${webPort}/`,
      reuseExistingServer: false,
      timeout: 180_000,
    },
  ],
});
