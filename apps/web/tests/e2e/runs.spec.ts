import { expect, type Page, test } from "@playwright/test";
import { EVENTS, RUN_FAILED, RUN_LIST, RUN_READY, RUN_TRAINING } from "../fixtures/runs";
import { ADMIN, signIn } from "./helpers";

// Runs after setup.spec (Playwright project dependency). Every /api/runs call is mocked with the shared fixtures,
// so nothing here depends on the run lifecycle being built, and no GPU is ever rented.
test.describe.configure({ mode: "serial" });

async function mockRun(page: Page, run: typeof RUN_TRAINING) {
  await page.route(`**/api/runs/${run.id}`, (route) => route.fulfill({ json: run }));
  await page.route(`**/api/runs/${run.id}/events*`, (route) => {
    const after = Number(new URL(route.request().url()).searchParams.get("after") ?? -1);
    return route.fulfill({ json: run.id === RUN_TRAINING.id ? EVENTS.filter((e) => e.seq > after) : [] });
  });
}

// The list asks for 20 at a time with a status (/api/runs?limit=21&status=all).
const LIST = /\/api\/runs(\?.*)?$/;

test("trainings list shows three trainings with dollars", async ({ page }) => {
  await page.route(LIST, (route) => route.fulfill({ json: RUN_LIST }));
  await signIn(page, ADMIN);
  await page.getByRole("link", { name: "Trainings" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Trainings" })).toBeVisible();

  const cards = page.getByRole("article");
  await expect(cards).toHaveCount(3);
  const training = cards.filter({ hasText: "Support bot v1" });
  await expect(training).toContainText("$0.14 of $2.00");
  await expect(training).toContainText("Teaching your AI");
  await expect(training).toContainText("Sokha");
  await expect(training).toContainText("Small & cheap");
  await expect(training.getByRole("progressbar")).toBeVisible();
  await expect(cards.filter({ hasText: "Support bot v0" })).toContainText("$0.33 of $2.00");
  await expect(cards.filter({ hasText: "Brand voice test" })).toContainText("Didn't finish");
  // New trainings start from a project, never the simple form.
  await expect(page.getByRole("link", { name: "Start a new project" })).toHaveAttribute("href", "/projects/new");
  await expect(page.locator('a[href="/runs/new"]')).toHaveCount(0);

  await training.getByRole("link", { name: "Support bot v1" }).click();
  await expect(page).toHaveURL(new RegExp(`/runs/${RUN_TRAINING.id}$`));
});

test("run page shows progress and stop asks first", async ({ page }) => {
  await mockRun(page, RUN_TRAINING);
  let cancelled = 0;
  await page.route(`**/api/runs/${RUN_TRAINING.id}/cancel`, (route) => {
    cancelled++;
    return route.fulfill({ json: { ...RUN_TRAINING, status: "cancelled", can_cancel: false, eta_seconds: null } });
  });
  await signIn(page, ADMIN);
  await page.goto(`/runs/${RUN_TRAINING.id}`);

  await expect(page.getByRole("heading", { level: 1, name: "Support bot v1" })).toBeVisible();
  await expect(page.getByText("about 25 minutes left")).toBeVisible();
  await expect(page.getByText("38%")).toBeVisible();
  await expect(page.getByText("$0.14 of $2.00 limit")).toBeVisible();
  await expect(page.getByText("RTX 4090")).toBeVisible();
  await expect(page.getByText("$0.42 an hour")).toBeVisible();
  await expect(page.locator('li[aria-current="step"]')).toContainText("Teaching your AI");

  await page.getByRole("button", { name: "Stop training" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("nothing more will be charged");
  expect(cancelled).toBe(0);
  await dialog.getByRole("button", { name: "Keep training" }).click();
  await expect(dialog).toBeHidden();
  expect(cancelled).toBe(0);

  await page.getByRole("button", { name: "Stop training" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Stop training" }).click();
  await expect(page.getByText("Training stopped")).toBeVisible();
  expect(cancelled).toBe(1);
  await expect(page.getByRole("button", { name: "Stop training" })).toHaveCount(0);
});

test("failed run shows plain message not CUDA", async ({ page }) => {
  await mockRun(page, RUN_FAILED);
  await signIn(page, ADMIN);
  await page.goto(`/runs/${RUN_FAILED.id}`);

  await expect(page.getByText(RUN_FAILED.failure!.title)).toBeVisible();
  await expect(page.getByText(RUN_FAILED.failure!.message)).toBeVisible();
  await expect(page.getByText(/CUDA/)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Stop training" })).toHaveCount(0);

  // The technical detail is only for admins, and only once they ask for it.
  await page.getByRole("button", { name: "Show technical details" }).click();
  await expect(page.getByText(/CUDA out of memory/)).toBeVisible();
});

test("technical details reveal loss chart and logs", async ({ page }) => {
  await mockRun(page, RUN_TRAINING);
  await signIn(page, ADMIN);
  await page.goto(`/runs/${RUN_TRAINING.id}`);

  await expect(page.getByRole("img", { name: /loss/i })).toHaveCount(0);
  await expect(page.getByText("Padding side set to right")).toHaveCount(0);
  await page.getByRole("button", { name: "Show technical details" }).click();
  await expect(page.getByRole("img", { name: /loss/i })).toBeVisible();
  await expect(page.getByText("Padding side set to right")).toBeVisible();
  await expect(page.getByText("Downloading unsloth/Llama-3.2-3B-Instruct")).toBeVisible();
});

test("ready run shows where it was saved", async ({ page }) => {
  await mockRun(page, RUN_READY);
  await signIn(page, ADMIN);
  await page.goto(`/runs/${RUN_READY.id}`);

  await expect(page.getByText("Your AI is ready")).toBeVisible();
  await expect(page.getByRole("link", { name: /Saved to Hugging Face/ })).toHaveAttribute("href", "https://huggingface.co/my-team/support-bot");
  await expect(page.getByText("1.9 GB")).toBeVisible();
  await expect(page.getByRole("link", { name: /File for your own computer/ })).toBeVisible();
});

test("ready run names the parts that could not be made", async ({ page }) => {
  await mockRun(page, { ...RUN_READY, skipped: ["export_gguf"],
    artifacts: [{ kind: "gguf", uri: "/workspace/out/model.gguf", size_bytes: 2_019_876_543, meta: {} }] });
  await signIn(page, ADMIN);
  await page.goto(`/runs/${RUN_READY.id}`);

  await expect(page.getByText("Your AI is ready")).toBeVisible();
  await expect(page.getByRole("note").filter({ hasText: "Your AI was saved" })).toHaveText("Your AI was saved, but the file for running it on your own computer could not be made.");
  await expect(page.getByText("File for your own computer")).toHaveCount(0);
  await expect(page.getByText(/workspace/)).toHaveCount(0);
});

test("runs list keeps refreshing after a failed fetch and says it is reconnecting", async ({ page }) => {
  test.setTimeout(60_000);
  let down = false;
  await page.route(LIST, (route) => (down ? route.fulfill({ status: 502, json: { detail: "down" } }) : route.fulfill({ json: RUN_LIST })));
  await signIn(page, ADMIN);
  await page.goto("/runs");
  await expect(page.getByRole("article")).toHaveCount(3);

  down = true;
  await expect(page.getByText("Reconnecting…")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("article")).toHaveCount(3);
  down = false;
  await expect(page.getByText("Reconnecting…")).toBeHidden({ timeout: 25_000 });
});

test("a run opened after it ended loads its last log lines", async ({ page }) => {
  const many = Array.from({ length: 450 }, (_, i) => ({ seq: i, ts: "2026-12-08T14:10:00Z", kind: "log", data: { level: "info", line: `step line ${i}` } }));
  await page.route(`**/api/runs/${RUN_FAILED.id}`, (route) => route.fulfill({ json: RUN_FAILED }));
  await page.route(`**/api/runs/${RUN_FAILED.id}/events*`, (route) => {
    const q = new URL(route.request().url()).searchParams;
    const after = Number(q.get("after") ?? -1), limit = Number(q.get("limit") ?? 200);
    return route.fulfill({ json: many.filter((e) => e.seq > after).slice(0, limit) });
  });
  await signIn(page, ADMIN);
  await page.goto(`/runs/${RUN_FAILED.id}`);
  await page.getByRole("button", { name: "Show technical details" }).click();
  await expect(page.getByText("step line 449", { exact: true })).toBeVisible();
});

test("ready run links to Compare answers and shows Run it on my computer card", async ({ page }) => {
  await mockRun(page, RUN_READY);
  await page.route(`**/api/runs/${RUN_READY.id}/compare`, (route) =>
    route.fulfill({ json: { run_id: RUN_READY.id, run_name: RUN_READY.name, can_vote: true, rows: [], summary: { total: 0, voted: 0, after: 0, before: 0, same: 0 } } }),
  );
  await signIn(page, ADMIN);
  await page.goto(`/runs/${RUN_READY.id}`);

  const card = page.getByRole("region", { name: "Run it on my computer" });
  await expect(card).toBeVisible();
  await expect(card).toContainText("ollama create");
  await expect(card).toContainText("LM Studio");
  await expect(card).not.toContainText(/\bGGUF\b/i);

  const next = page.getByRole("region", { name: "What next" });
  await next.getByRole("link", { name: "Compare answers" }).click();
  await expect(page).toHaveURL(new RegExp(`/runs/${RUN_READY.id}/compare$`));
  await expect(page.getByRole("heading", { level: 1, name: "Compare answers" })).toBeVisible();
});
