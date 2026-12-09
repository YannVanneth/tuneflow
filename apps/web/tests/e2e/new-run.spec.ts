import { expect, test } from "@playwright/test";
import type { EstimateRequest, NewRun } from "@/lib/runs-types";
import { DATASET, ESTIMATE, MODELS, RUN_TRAINING } from "../fixtures/runs";
import { ADMIN, signIn } from "./helpers";

// Runs after setup.spec. Every M3 API route is mocked with the shared fixtures; nothing rents a GPU.
test("upload, choose, see price, start goes to run page", async ({ page }) => {
  const prices: Record<string, number> = { auto: 0.32, "llama-3.2-3b": 0.32, "qwen-2.5-7b": 0.61, "qwen-2.5-14b": 1.24 };
  let started: NewRun | null = null;
  await page.route("**/api/models", (r) => r.fulfill({ json: MODELS }));
  await page.route("**/api/datasets", (r) => r.fulfill({ json: DATASET }));
  await page.route("**/api/runs/estimate", (r) => {
    const body = r.request().postDataJSON() as EstimateRequest;
    const usd = prices[body.model_id] * (body.effort === "thorough" ? 2 : 1);
    return r.fulfill({ json: { ...ESTIMATE, usd, usd_high: usd * 1.7 } });
  });
  await page.route("**/api/runs", (r) => {
    if (r.request().method() !== "POST") return r.fulfill({ json: [] });
    started = r.request().postDataJSON() as NewRun;
    return r.fulfill({ json: RUN_TRAINING });
  });
  await page.route("**/api/runs/run_a1b2c3**", (r) => r.fulfill({ json: r.request().url().includes("/events") ? [] : RUN_TRAINING }));

  await signIn(page, ADMIN);
  // The simple form is no longer linked from Home; its address still works.
  await page.goto("/runs/new");
  await expect(page).toHaveURL(/\/runs\/new$/);
  await expect(page.getByRole("heading", { level: 1, name: "Start a new training" })).toBeVisible();

  const start = page.getByRole("button", { name: /Start training/ });
  await expect(start).toBeDisabled();
  await expect(page.getByTestId("cost-bar")).toContainText("Add your training file to see the price.");

  await page.getByLabel("Choose a file").setInputFiles({ name: "support-faq.jsonl", mimeType: "application/jsonl", buffer: Buffer.from('{"messages":[]}\n') });
  await expect(page.getByText("640 conversations, ready")).toBeVisible();

  // Every brain shows its own price; Auto is chosen at first, and the bar follows the chosen one.
  await expect(page.getByRole("radio", { name: /Auto/ })).toHaveAttribute("aria-checked", "true");
  await expect(page.getByRole("radio", { name: /Balanced/ })).toContainText("about $0.61");
  await expect(page.getByTestId("cost-bar")).toContainText("Estimated $0.32");
  await expect(page.getByTestId("cost-bar")).toContainText("Your remaining budget $18.20");
  await page.getByRole("radio", { name: /Balanced/ }).click();
  await expect(page.getByTestId("cost-bar")).toContainText("Estimated $0.61");
  await page.getByRole("radio", { name: /Thorough/ }).click();

  // Saving is required: Start waits for where to save the result.
  await expect(page.getByTestId("cost-bar")).toContainText("Write where to save your trained AI");
  await expect(start).toBeDisabled();
  await page.getByLabel("Hugging Face repo").fill("my-team/support-bot");
  await expect(page.getByRole("button", { name: "Start training ($1.22)" })).toBeEnabled();

  // A limit lower than the worst case blocks the start with a plain warning.
  const limit = page.getByLabel("Most this training may spend");
  await limit.fill("1");
  await expect(page.getByTestId("cost-bar").getByRole("alert")).toContainText("more than your $1.00 limit");
  await expect(page.getByTestId("cost-bar").getByRole("alert")).toContainText("Set the limit to $3.00 or more");
  await expect(start).toBeDisabled();
  await limit.fill("4");

  await page.getByRole("button", { name: "Start training ($1.22)" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("nothing keeps charging");
  await expect(dialog).toContainText("my-team/support-bot");
  await dialog.getByLabel("Give it a name").fill("Support bot v1");
  await dialog.getByRole("button", { name: "Yes, start ($1.22)" }).click();

  await expect(page).toHaveURL(/\/runs\/run_a1b2c3$/);
  expect(started).toEqual({
    name: "Support bot v1", dataset_id: DATASET.id, model_id: "qwen-2.5-7b", effort: "thorough", max_spend_usd: 4, hf_repo: "my-team/support-bot",
  });
});

test("when Hugging Face isn't connected, saving says so and Start stays off", async ({ page }) => {
  await page.route("**/api/models", (r) => r.fulfill({ json: MODELS }));
  await page.route("**/api/datasets", (r) => r.fulfill({ json: DATASET }));
  await page.route("**/api/runs/estimate", (r) => r.fulfill({ json: ESTIMATE }));
  await page.route("**/api/settings/status", (r) =>
    r.fulfill({ json: { vast: true, llm: true, huggingface: false, google: true, defaults: true, public_url: true } }));
  await signIn(page, ADMIN);
  await page.goto("/runs/new");

  const card = page.getByRole("region", { name: "Where to save your trained AI" });
  await expect(card).toContainText("Saving is not set up yet. Ask your admin to connect Hugging Face in Settings.");
  await expect(card.getByRole("link", { name: /Open settings/ })).toHaveAttribute("href", "/admin/settings");
  await page.getByLabel("Choose a file").setInputFiles({ name: "support-faq.jsonl", mimeType: "application/jsonl", buffer: Buffer.from('{"messages":[]}\n') });
  await expect(page.getByTestId("cost-bar")).toContainText("Estimated $0.32");
  await expect(page.getByRole("button", { name: /Start training/ })).toBeDisabled();
});
