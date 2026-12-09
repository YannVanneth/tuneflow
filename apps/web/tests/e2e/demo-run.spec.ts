import { join } from "node:path";
import { expect, test } from "@playwright/test";
import { ADMIN, signIn } from "./helpers";

// Runs after setup.spec, against the REAL API in GPU demo mode (playwright.config.ts sets TUNEFLOW_DEMO_GPU=1):
// no route is mocked. The API runs the demo jobs itself, so no worker is needed, and nothing is rented or charged.
const FIXTURE = join(__dirname, "../fixtures/support-chat.jsonl");
const DEMO_NOTE = "Demo mode: no real GPU is rented and nothing is charged.";

test("demo run: upload, see the price, start, watch it move, stop it", async ({ page }) => {
  test.setTimeout(120_000);
  await signIn(page, ADMIN);
  // Saving is required, so Hugging Face must be connected. Demo mode only pretends to upload: this token never leaves.
  const saved = await page.request.put("/api/settings/huggingface", { data: { fallback_token: "hf_demo_e2e_not_real" } });
  expect(saved.ok()).toBe(true);
  await page.goto("/runs/new");
  await expect(page.getByRole("heading", { level: 1, name: "Start a new training" })).toBeVisible();
  await expect(page.getByText(DEMO_NOTE)).toBeVisible();

  await page.getByLabel("Choose a file").setInputFiles(FIXTURE);
  await expect(page.getByText("12 conversations, ready")).toBeVisible();
  await page.getByRole("radio", { name: /Small & cheap/ }).click();
  await page.getByRole("radio", { name: /Quick/ }).click();
  await page.getByLabel("Hugging Face repo").fill("demo-team/demo-support-bot");

  // A real price in dollars from the estimator, priced on the demo GPUs.
  const bar = page.getByTestId("cost-bar");
  await expect(bar).toContainText(/Estimated \$\d+\.\d\d/);
  const start = page.getByRole("button", { name: /^Start training \(\$\d+\.\d\d\)$/ });
  await expect(start).toBeEnabled();
  await start.click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Give it a name").fill("Demo support bot");
  await dialog.getByRole("button", { name: /Yes, start/ }).click();

  await expect(page).toHaveURL(/\/runs\/run_[0-9a-f]+$/);
  await expect(page.getByRole("heading", { level: 1, name: "Demo support bot" })).toBeVisible();
  await expect(page.getByText(DEMO_NOTE)).toBeVisible();

  // The simulated machine is "rented" and reports in: the timeline moves past renting.
  const renting = page.getByRole("listitem").filter({ hasText: "Renting a GPU" });
  await expect(renting).toHaveAttribute("data-state", "done", { timeout: 30_000 });
  await expect(page.getByText("RTX 3090")).toBeVisible();

  await page.getByRole("button", { name: "Stop training" }).click();
  const confirm = page.getByRole("dialog");
  await expect(confirm).toContainText("nothing more will be charged");
  await confirm.getByRole("button", { name: "Stop training" }).click();

  await expect(page.getByRole("heading", { name: "Training stopped" })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText(/The rented computer has been switched off/)).toBeVisible();
});
