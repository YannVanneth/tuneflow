import { expect, test } from "@playwright/test";
import { ADMIN, signIn } from "./helpers";

test.describe.configure({ mode: "serial" });

test("free CPU chat streams a reply, clears chat, and stops the session", async ({ page }) => {
  let active = false;

  const makeStatus = () => ({
    run_id: "run_chat",
    run_name: "Support bot v1",
    model_id: "llama-3.2-3b",
    model_label: "Small & cheap",
    run_ready: true,
    cpu: {
      available: true,
      busy: false,
      reason: null,
      max_model_size_b: 4.0,
      idle_minutes: 10,
    },
    gpu: {
      available: true,
      can_start: true,
      reason: null,
      price_usd: 0.1,
      dph_usd: 0.4,
      gpu_name: "RTX 4090",
      max_minutes: 15,
      available_budget_usd: 15.0,
      over_budget: false,
    },
    session: active
      ? {
          id: "pg_cpu_e2e",
          run_id: "run_chat",
          mode: "cpu",
          status: "ready",
          gpu_name: null,
          dph_usd: 0,
          max_cost_usd: 0,
          spent_usd: 0,
          seconds_left: null,
          error: null,
        }
      : null,
  });

  await page.route("**/api/runs/run_chat/playground", (route) =>
    route.fulfill({ json: makeStatus() }),
  );
  await page.route("**/api/runs/run_chat/playground/start", (route) => {
    active = true;
    return route.fulfill({ json: makeStatus() });
  });
  await page.route("**/api/runs/run_chat/playground/chat", (route) =>
    route.fulfill({
      status: 200,
      contentType: "text/event-stream",
      body:
        'data: {"delta":"Hello! "}\n\n' +
        'data: {"delta":"How can I help?"}\n\n' +
        'data: {"done":true}\n\n',
    }),
  );
  await page.route("**/api/runs/run_chat/playground/stop", (route) => {
    active = false;
    return route.fulfill({ json: makeStatus() });
  });

  await signIn(page, ADMIN);
  await page.goto("/runs/run_chat/chat");

  await expect(page.getByRole("heading", { level: 1, name: "Chat with your AI" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Start fast chat ($0.10)" })).toBeVisible();

  await page.getByRole("button", { name: "Start free chat" }).click();
  const input = page.getByPlaceholder("Ask your AI something…");
  await expect(input).toBeVisible();

  await input.fill("Hello AI");
  await page.getByRole("button", { name: "Send" }).click();

  await expect(page.getByText("Hello AI")).toBeVisible();
  await expect(page.getByText("Hello! How can I help?")).toBeVisible();

  await page.getByRole("button", { name: "Clear chat" }).click();
  await expect(page.getByText("Hello! How can I help?")).not.toBeVisible();

  await page.getByRole("button", { name: "Stop chat" }).click();
  await expect(page.getByRole("button", { name: "Start free chat" })).toBeVisible();
});

test("large model offers only Fast chat (GPU) with price, starting banner, countdown and live cost", async ({
  page,
}) => {
  let gpuStarted = false;

  const makeStatus = () => ({
    run_id: "run_big",
    run_name: "Smart assistant",
    model_id: "qwen-2.5-7b",
    model_label: "Balanced",
    run_ready: true,
    cpu: {
      available: false,
      busy: false,
      reason: "This AI is too large for free CPU chat. Use Fast chat (GPU) instead.",
      max_model_size_b: 4.0,
      idle_minutes: 10,
    },
    gpu: {
      available: true,
      can_start: true,
      reason: null,
      price_usd: 0.12,
      dph_usd: 0.48,
      gpu_name: "RTX 4090",
      max_minutes: 15,
      available_budget_usd: 10.0,
      over_budget: false,
    },
    session: gpuStarted
      ? {
          id: "pg_gpu_e2e",
          run_id: "run_big",
          mode: "gpu",
          status: "starting",
          gpu_name: "RTX 4090",
          dph_usd: 0.48,
          max_cost_usd: 0.12,
          spent_usd: 0.01,
          seconds_left: 880,
          error: null,
        }
      : null,
  });

  await page.route("**/api/runs/run_big/playground", (route) =>
    route.fulfill({ json: makeStatus() }),
  );
  await page.route("**/api/runs/run_big/playground/start", (route) => {
    gpuStarted = true;
    return route.fulfill({ json: makeStatus() });
  });

  await signIn(page, ADMIN);
  await page.goto("/runs/run_big/chat");

  await expect(
    page.getByText("This AI is too large for free CPU chat. Use Fast chat (GPU) instead."),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Start free chat" })).toHaveCount(0);

  await page.getByRole("button", { name: "Start fast chat ($0.12)" }).click();
  await expect(page.getByText("Getting your AI ready… about 1 minute")).toBeVisible();
  await expect(page.getByText(/\$0\.01/)).toBeVisible();
});
