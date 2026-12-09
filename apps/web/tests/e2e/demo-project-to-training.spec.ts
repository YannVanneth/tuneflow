import { join } from "node:path";
import { expect, test } from "@playwright/test";
import { ADMIN, signIn } from "./helpers";

// Runs after setup.spec, against the REAL API in demo mode (playwright.config.ts sets TUNEFLOW_DEMO_GPU=1): no route
// is mocked. The project is checked and priced with the pretend Vast.ai, and the API simulates the GPU, so the whole
// path from "What do you want your AI to do?" to a finished training needs no key, no technical setting and no money.
const TRAINING_FILE = join(__dirname, "../fixtures/support-chat.jsonl");

test("demo: from a goal to a finished training, all on Auto", async ({ page }) => {
  test.setTimeout(300_000);
  await signIn(page, ADMIN);

  // Pick a goal and name the project.
  await page.getByRole("link", { name: /^(New project|Start your first project)$/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: "What do you want your AI to do?" })).toBeVisible();
  await page.getByRole("radio", { name: /Customer support/ }).click();
  await page.getByLabel("Project name").fill("Demo shop helper");
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page).toHaveURL(/\/projects\/wf_[0-9a-f]+$/);
  const projectPath = new URL(page.url()).pathname;

  // The canvas: nothing to start yet, the training file is missing.
  const canvas = page.getByRole("group", { name: "Project canvas" });
  await expect(canvas).toContainText("Your training data");
  const bar = page.getByTestId("cost-bar");
  await expect(bar.getByRole("button", { name: /Fix \d+ things? before starting/ })).toBeVisible();

  // Open the data step and upload the training file there; it is chosen at once.
  await bar.getByRole("button", { name: /Fix \d+ things? before starting/ }).click();
  const settings = page.getByRole("region", { name: "Step settings" });
  await expect(settings.getByRole("heading", { level: 2 })).toHaveText("Your training data");
  await settings.getByLabel("Upload ready-made examples (.jsonl)").setInputFiles(TRAINING_FILE);
  await expect(settings.getByRole("radio", { name: /support-chat\.jsonl/ })).toBeChecked({ timeout: 15_000 });

  // The price shows in dollars before anything starts; Autopilot chose the rest.
  await expect(bar).toContainText(/about \$\d+\.\d\d · /, { timeout: 15_000 });
  await expect(page.getByText("Saved")).toBeVisible();
  const start = bar.getByRole("button", { name: /^Start training \(at most \$\d+\.\d\d\)$/ });
  await expect(start).toBeEnabled();
  await start.click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: /^Yes, start \(at most \$\d+\.\d\d\)$/ }).click();

  // The run page says where it came from, and the simulated training goes all the way to done.
  await expect(page).toHaveURL(/\/runs\/run_[0-9a-f]+$/);
  await expect(page.getByRole("heading", { level: 1, name: "Demo shop helper" })).toBeVisible();
  await expect(page.getByText("Started from project")).toContainText("Demo shop helper");
  await expect(page.getByRole("link", { name: "Demo shop helper" })).toHaveAttribute("href", projectPath);
  await expect(page.getByText("Your AI is ready")).toBeVisible({ timeout: 180_000 });
});
