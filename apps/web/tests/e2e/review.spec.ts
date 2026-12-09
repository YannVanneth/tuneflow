import { expect, type Page, test } from "@playwright/test";
import type { ExampleOut } from "@/lib/builds-types";
import { BUILD_REVIEWING, EXAMPLES } from "../fixtures/builds";
import { WORKFLOW } from "../fixtures/workflows";
import { ADMIN, signIn } from "./helpers";

// Runs after setup.spec (Playwright project dependency). Every /api/builds call is mocked with the shared fixtures,
// so nothing here depends on the example-writing API, and no AI provider is ever called.
test.describe.configure({ mode: "serial" });

const B = BUILD_REVIEWING;

/** A small stateful fake of the review API. Returns the calls it saw. */
async function mockReview(page: Page) {
  const examples: ExampleOut[] = EXAMPLES.map((e) => ({ ...e }));
  const seen: { method: string; path: string; query: string; body: unknown }[] = [];
  await page.route(`**/api/builds/${B.id}`, (route) => route.fulfill({ json: B }));
  await page.route(`**/api/builds/${B.id}/**`, async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const body = req.postData() ? JSON.parse(req.postData()!) : undefined;
    seen.push({ method: req.method(), path: url.pathname, query: url.search, body });
    const tail = url.pathname.slice(`/api/builds/${B.id}`.length);
    if (tail === "/examples" && req.method() === "GET") {
      const f = url.searchParams.get("filter");
      const items = examples.filter((e) => f === "test" ? e.is_test : f === "flagged" ? e.issues.length > 0
        : f === "liked" ? e.rating === 1 : f === "disliked" ? e.rating === -1 : true);
      return route.fulfill({ json: { items, total: f === "all" ? B.n_examples : items.length } });
    }
    const one = tail.match(/^\/examples\/(\d+)$/);
    if (one && req.method() === "PATCH") {
      const i = examples.findIndex((e) => e.id === Number(one[1]));
      examples[i] = { ...examples[i], ...body, ...(body.messages ? { origin: "edited", issues: [] } : {}) };
      return route.fulfill({ json: examples[i] });
    }
    if (tail === "/export" && req.method() === "POST") {
      return route.fulfill({ json: { id: "ds_review", filename: "support-handbook.jsonl", format: "chat", n_examples: 588, n_tokens: 41_000 } });
    }
    return route.fulfill({ status: 404, json: { detail: "Not found." } });
  });
  return seen;
}

test("review, edit, like, mark test, export goes to new training", async ({ page }) => {
  const seen = await mockReview(page);
  await signIn(page, ADMIN);
  await page.goto(`/data/${B.id}/review`);

  await expect(page.getByRole("heading", { level: 1, name: "Check your examples" })).toBeVisible();
  await expect(page.getByText("588 examples · 20 kept for testing · 14 need a look")).toBeVisible();
  const mars = page.getByRole("row").filter({ hasText: "Do you ship to Mars?" });
  await expect(mars.getByText("Customer")).toBeVisible();
  await expect(mars.getByText("Your AI")).toBeVisible();
  await expect(mars.getByText("Not found in your files")).toBeVisible();
  await expect(page.locator("table")).not.toContainText(/\b(user|assistant)\b/);

  // Edit a turn in place.
  await mars.click();
  await page.getByLabel("Your AI (turn 2)").fill("No, we only deliver within Cambodia.");
  await page.getByRole("button", { name: "Save" }).click();
  const fixed = page.getByRole("row").filter({ hasText: "No, we only deliver within Cambodia." });
  await expect(fixed.getByText("Edited")).toBeVisible();
  await expect(fixed.getByText("Not found in your files")).toHaveCount(0);
  expect(seen.find((c) => c.method === "PATCH")!.body).toEqual({ messages: [
    { role: "user", content: "Do you ship to Mars?" },
    { role: "assistant", content: "No, we only deliver within Cambodia." },
  ] });

  // Like one, and keep it aside as a test question.
  const swap = page.getByRole("row").filter({ hasText: "I ordered the wrong size" });
  await swap.getByRole("button", { name: "Good example" }).click();
  await expect(swap.getByRole("button", { name: "Good example" })).toHaveAttribute("aria-pressed", "true");
  await swap.getByRole("button", { name: "Test question" }).click();
  await expect(swap.getByRole("button", { name: "Test question" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("588 examples · 21 kept for testing · 13 need a look")).toBeVisible();

  // More like this shows its price before anything is spent.
  await swap.getByRole("button", { name: "More like this" }).click();
  await expect(page.getByRole("dialog")).toContainText(/Costs about \$0\.\d\d/);
  await page.getByRole("dialog").getByRole("button", { name: "Cancel" }).click();
  expect(seen.some((c) => c.path.endsWith("/examples/more"))).toBe(false);

  // Filters ask the API for the right list.
  await page.getByRole("tab", { name: /Test questions/ }).click();
  await expect(page.getByRole("row").filter({ hasText: "I ordered the wrong size" })).toBeVisible();
  await expect(page.getByRole("row").filter({ hasText: "Who do I call?" })).toHaveCount(0);
  expect(seen.filter((c) => c.method === "GET").at(-1)!.query).toBe("?filter=test&offset=0&limit=50");

  // Keyboard: j moves, e edits, Escape stops.
  await page.getByRole("tab", { name: /All/ }).click();
  await expect(page.getByRole("row").filter({ hasText: "Who do I call?" })).toBeVisible();
  await page.keyboard.press("j");
  await page.keyboard.press("j");
  await expect(page.locator('tr[aria-selected="true"]')).toContainText("How long do refunds take?");
  await page.keyboard.press("e");
  await expect(page.getByLabel("Customer (turn 1)")).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(page.getByLabel("Customer (turn 1)")).toHaveCount(0);

  // No project yet: the examples go into a new project made from the same goal, with the file filled in.
  let saved: { graph: { nodes: { type: string; config: Record<string, unknown> }[] } } | null = null;
  await page.route("**/api/workflows", (r) => r.fulfill({ status: 201, json: { ...WORKFLOW, id: "wf_review" } }));
  await page.route("**/api/workflows/wf_review", (r) => {
    if (r.request().method() === "PUT") saved = r.request().postDataJSON();
    return r.fulfill({ json: { ...WORKFLOW, id: "wf_review" } });
  });
  await page.getByRole("button", { name: "Use in a new project" }).click();
  await expect(page).toHaveURL(/\/projects\/wf_review$/);
  expect(seen.some((c) => c.method === "POST" && c.path.endsWith("/export"))).toBe(true);
  expect(saved!.graph.nodes.find((n) => n.type === "data")!.config.dataset_id).toBe("ds_review");
});

test("deleting an example can be undone", async ({ page }) => {
  const seen = await mockReview(page);
  await signIn(page, ADMIN);
  await page.goto(`/data/${B.id}/review`);

  const row = page.getByRole("row").filter({ hasText: "Who do I call?" });
  await row.getByRole("button", { name: "Delete" }).click();
  await expect(row).toHaveCount(0);
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByRole("row").filter({ hasText: "Who do I call?" })).toBeVisible();
  await page.waitForTimeout(6000);
  expect(seen.some((c) => c.method === "DELETE")).toBe(false);
});
