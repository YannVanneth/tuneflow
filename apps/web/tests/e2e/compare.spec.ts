import { expect, test } from "@playwright/test";
import { ADMIN, signIn } from "./helpers";

test.describe.configure({ mode: "serial" });

const LONG_BEFORE =
  "Before training, the model gives a long generic explanation that rambles on without answering the customer's question directly. ".repeat(
    5,
  );

test("compare page shows side-by-side answers, expands long answers, and saves votes", async ({
  page,
}) => {
  const rows = [
    {
      idx: 0,
      question: "How do I reset my password?",
      before: "Try clicking the reset button on the login screen.",
      after: "Open Settings, pick Reset password, and use the link we email you within 2 minutes.",
      vote: "after" as "before" | "after" | "same" | null,
    },
    {
      idx: 1,
      question: "What is your return policy?",
      before: LONG_BEFORE.trim(),
      after: "Items can be returned within 30 days with your receipt for a full refund.",
      vote: null as "before" | "after" | "same" | null,
    },
  ];

  const summarize = () => {
    const after = rows.filter((r) => r.vote === "after").length;
    const before = rows.filter((r) => r.vote === "before").length;
    const same = rows.filter((r) => r.vote === "same").length;
    return { total: rows.length, voted: after + before + same, after, before, same };
  };

  await page.route("**/api/runs/run_cmp/compare", (route) =>
    route.fulfill({
      json: {
        run_id: "run_cmp",
        run_name: "Support bot v1",
        can_vote: true,
        rows,
        summary: summarize(),
      },
    }),
  );

  await page.route("**/api/runs/run_cmp/compare/*/vote", async (route) => {
    const match = /\/compare\/(\d+)\/vote$/.exec(route.request().url());
    const idx = Number(match?.[1] ?? 0);
    const body = route.request().postDataJSON() as { vote: "before" | "after" | "same" | null };
    rows[idx].vote = body.vote;
    await route.fulfill({ json: { idx, vote: body.vote, summary: summarize() } });
  });

  await signIn(page, ADMIN);
  await page.goto("/runs/run_cmp/compare");

  await expect(page.getByRole("heading", { level: 1, name: "Compare answers" })).toBeVisible();
  await expect(page.getByText("After training was better on 1 of 2 questions")).toBeVisible();

  const cards = page.getByRole("article");
  await expect(cards).toHaveCount(2);

  // Expand the long answer on the second card.
  const second = cards.nth(1);
  await second.getByRole("button", { name: "Show all" }).click();
  await expect(second.getByRole("button", { name: "Show less" })).toBeVisible();

  // Vote "After" on the second question and confirm the summary updates.
  await second.getByRole("button", { name: "After" }).click();
  await expect(page.getByText("After training was better on 2 of 2 questions")).toBeVisible();
  await expect(second.getByRole("button", { name: "After" })).toHaveAttribute("aria-pressed", "true");
});

test("compare page shows an empty state when a run has no answers", async ({ page }) => {
  await page.route("**/api/runs/run_empty/compare", (route) =>
    route.fulfill({
      json: {
        run_id: "run_empty",
        run_name: "Quick test",
        can_vote: true,
        rows: [],
        summary: { total: 0, voted: 0, after: 0, before: 0, same: 0 },
      },
    }),
  );

  await signIn(page, ADMIN);
  await page.goto("/runs/run_empty/compare");

  await expect(page.getByText("No comparison answers yet")).toBeVisible();
  await expect(page.getByRole("link", { name: "Back to training" }).first()).toHaveAttribute(
    "href",
    "/runs/run_empty",
  );
});
