import { join } from "node:path";
import { expect, test } from "@playwright/test";
import { ADMIN, signIn } from "./helpers";

// Runs after setup.spec, against the REAL API in demo mode (playwright.config.ts sets TUNEFLOW_DEMO_GPU=1, which
// also turns on the demo AI): no route is mocked. The demo AI writes the examples from the file's own sentences and
// the API simulates the GPU, so the whole path from a document to a project ready to train needs no key and costs nothing.
const HANDBOOK = join(__dirname, "../fixtures/staff-handbook.md");

test("demo: from a document to examples, checked, and put into a new project", async ({ page }) => {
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
  await page.getByRole("link", { name: /Check your examples/ }).first().click();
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

  // Export: with no project yet, the examples go into a new project made from the same goal, file filled in.
  // (Starting a project is covered end to end by demo-project-to-training.spec.)
  await page.getByRole("button", { name: "Use in a new project" }).click();
  await expect(page).toHaveURL(/\/projects\/wf_[0-9a-f]+$/);
  const projectId = new URL(page.url()).pathname.split("/").pop()!;
  const project = await (await page.request.get(`/api/workflows/${projectId}`)).json();
  expect(project.template_id).toBe("answer_questions");
  const data = project.graph.nodes.find((n: { type: string }) => n.type === "data");
  expect(data.config.dataset_id).toMatch(/^ds_[0-9a-f]+$/);

  // Exporting again reuses the same training file instead of making a copy (GitHub issue #27).
  const buildId = new URL(buildUrl).pathname.split("/").pop()!;
  const again = await (await page.request.post(`/api/builds/${buildId}/export`)).json();
  expect(again.id).toBe(data.config.dataset_id);
});
