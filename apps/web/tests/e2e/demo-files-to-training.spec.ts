import { join } from "node:path";
import { expect, test } from "@playwright/test";
import { ADMIN, signIn } from "./helpers";

// Runs after setup.spec, against the REAL API in demo mode (playwright.config.ts sets TUNEFLOW_DEMO_GPU=1, which
// also turns on the demo AI): no route is mocked. The demo AI writes the examples from the file's own sentences and
// the API simulates the GPU, so the whole path from a document to a finished training needs no key and costs nothing.
const HANDBOOK = join(__dirname, "../fixtures/staff-handbook.md");

test("demo: from a document to examples, checked, exported and trained", async ({ page }) => {
  test.setTimeout(300_000);
  await signIn(page, ADMIN);
  // Saving is required, so Hugging Face must be connected. Demo mode only pretends to upload: this token never leaves.
  const saved = await page.request.put("/api/settings/huggingface", { data: { fallback_token: "hf_demo_e2e_not_real" } });
  expect(saved.ok()).toBe(true);

  // Create the set of examples: a goal and a name.
  await page.goto("/data/new");
  await page.getByRole("radio", { name: /Answer questions about my documents/ }).click();
  await page.getByRole("textbox", { name: "Name" }).fill("Staff handbook");
  await page.getByRole("button", { name: "Next: add your files" }).click();
  await expect(page).toHaveURL(/\/data\/bld_[0-9a-f]+$/);
  const buildUrl = page.url();

  // Upload a small Markdown file and wait until its text has been read.
  await page.getByLabel("Choose files").setInputFiles(HANDBOOK);
  const file = page.getByRole("list", { name: "Your files" }).getByRole("listitem", { name: "staff-handbook.md" });
  await expect(file).toContainText("Ready", { timeout: 30_000 });

  // The price shows in dollars before anything is spent (the demo AI is free).
  const price = page.getByTestId("build-price");
  await expect(price).toContainText(/We'll create about \d+ examples/);
  await expect(price).toContainText("Demo mode: a built-in demo AI writes the examples, so nothing is charged.");

  // Make the examples; it asks first.
  await page.getByRole("button", { name: /^Make examples/ }).click();
  await page.getByRole("dialog").getByRole("button", { name: /^Make examples/ }).click();
  await expect(page.getByText(/\d+ examples are ready to check/)).toBeVisible({ timeout: 60_000 });
  await page.getByRole("link", { name: /Check your examples/ }).click();
  await expect(page).toHaveURL(`${buildUrl}/review`);

  // Review: like one example, keep another for testing.
  await expect(page.getByRole("heading", { level: 1, name: "Check your examples" })).toBeVisible();
  const rows = page.getByRole("row").filter({ has: page.getByRole("button", { name: "Good example" }) });
  await expect(rows.first()).toBeVisible();
  const liked = rows.nth(0);
  await liked.getByRole("button", { name: "Good example" }).click();
  await expect(liked.getByRole("button", { name: "Good example" })).toHaveAttribute("aria-pressed", "true");
  const testRow = rows.nth(1);
  await testRow.getByRole("button", { name: "Test question" }).click();
  await expect(testRow.getByRole("button", { name: "Test question" })).toHaveAttribute("aria-pressed", "true");

  // Export: the new-training form opens with the made file already chosen.
  await page.getByRole("button", { name: "Use these examples to train" }).click();
  await expect(page).toHaveURL(/\/runs\/new\?dataset=ds_[0-9a-f]+$/);
  await expect(page.getByText(/\d+ conversations, ready/)).toBeVisible();

  // Start the training on the simulated GPU.
  await page.getByRole("radio", { name: /Small & cheap/ }).click();
  await page.getByRole("radio", { name: /Quick/ }).click();
  await page.getByLabel("Hugging Face repo").fill("demo-team/staff-handbook-bot");
  const start = page.getByRole("button", { name: /^Start training \(\$\d+\.\d\d\)$/ });
  await expect(start).toBeEnabled({ timeout: 15_000 });
  await start.click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Give it a name").fill("Staff handbook bot");
  await dialog.getByRole("button", { name: /Yes, start/ }).click();

  // The run goes all the way to done.
  await expect(page).toHaveURL(/\/runs\/run_[0-9a-f]+$/);
  await expect(page.getByRole("heading", { level: 1, name: "Staff handbook bot" })).toBeVisible();
  await expect(page.getByText("Your AI is ready")).toBeVisible({ timeout: 180_000 });
});
