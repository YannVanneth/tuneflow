// The simple form's "Choose a brain" starts on Auto: Autopilot picks the brain, and its reasons show with the price.
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Decision, Estimate } from "@/lib/runs-types";
import { SessionCtx } from "@/lib/session";
import type { User } from "@/lib/types";
import { DATASET, ESTIMATE, MODELS } from "../fixtures/runs";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace: push }) }));
vi.mock("@/components/new-run/upload", () => ({
  uploadDataset: vi.fn(async (_file: File, onProgress: (p: number) => void) => { onProgress(1); return DATASET; }),
}));

import { NewRunForm } from "@/components/new-run/new-run-form";

const DECISION: Decision = {
  model_id: MODELS[0].id, method: "qlora", objective: "sft", engine: "unsloth", epochs: 3, max_seq_len: 1024,
  lora_r: 16, learning_rate: 0.0002, batch_size: 2, grad_accum: 4,
  explanations: ["Using the Small & cheap model because a small model learns well from fewer than 2,000 examples."],
  stepped_down: ["Going over your examples 2 times instead of 3 so the training fits your budget."],
};
const AUTO_ESTIMATE: Estimate = { ...ESTIMATE, usd: 0.25, decision: DECISION };

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

type Call = { url: string; body: Record<string, unknown> | undefined };
let calls: Call[] = [];
beforeEach(() => {
  calls = [];
  localStorage.clear();
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const body = typeof init.body === "string" ? JSON.parse(init.body) : undefined;
    calls.push({ url, body });
    if (url === "/api/models") return json(MODELS);
    if (url === "/api/runs/estimate") return json(body?.model_id === "auto" ? AUTO_ESTIMATE : ESTIMATE);
    if (url === "/api/runs/limits") return json({ run_max_spend_usd: 5, remaining_budget_usd: 20, demo_gpu: false });
    if (url === "/api/settings/status") return json({ vast: true, llm: true, huggingface: true, google: false, defaults: true, public_url: true });
    if (url === "/api/runs") return json({ id: "run_new" }, 201);
    return json({ detail: "not mocked" }, 404);
  }));
});
afterEach(() => vi.unstubAllGlobals());

const user = { id: "u1", name: "Sokha", email: "s@example.com", role: "member" } as unknown as User;
const form = () => render(<SessionCtx.Provider value={{ user, signOut: async () => {} }}><NewRunForm /></SessionCtx.Provider>);

async function addFile() {
  await screen.findByText("Small & cheap");
  const file = new File(['{"messages":[]}\n'], "support-faq.jsonl", { type: "application/jsonl" });
  fireEvent.change(screen.getByLabelText("Choose a file"), { target: { files: [file] } });
  await screen.findByText("640 conversations, ready");
}

describe("Auto brain on the simple form", () => {
  it("is the first choice and chosen by default", async () => {
    form();
    const brains = within(await screen.findByRole("radiogroup", { name: "Choose a brain" })).getAllByRole("radio");
    expect(brains[0]).toHaveTextContent("RecommendedAutoAutopilot picks the brain that fits your data and budget.");
    expect(brains[0]).toHaveAttribute("aria-checked", "true");
    expect(brains).toHaveLength(MODELS.length + 1);
  });

  it("prices Auto within the spending limit and shows Autopilot's reasons with the price", async () => {
    form();
    await addFile();
    await waitFor(() => expect(screen.getByTestId("cost-bar")).toHaveTextContent("$0.25"));
    const auto = calls.find((c) => c.url === "/api/runs/estimate" && c.body?.model_id === "auto");
    expect(auto?.body).toMatchObject({ dataset_id: DATASET.id, model_id: "auto", max_spend_usd: 5 });
    const bar = screen.getByTestId("cost-bar");
    fireEvent.click(within(bar).getByRole("button", { name: "Show technical details" }));
    expect(bar).toHaveTextContent(DECISION.explanations[0]);
    expect(bar).toHaveTextContent(DECISION.stepped_down[0]);
    expect(bar).toHaveTextContent(ESTIMATE.explanations[0]);
  });

  it("starts with model_id auto and names the brain Autopilot chose", async () => {
    form();
    await addFile();
    fireEvent.change(screen.getByLabelText(/Hugging Face repo/), { target: { value: "my-team/support-bot" } });
    const start = await screen.findByRole("button", { name: "Start training ($0.25)" });
    await waitFor(() => expect(start).toBeEnabled(), { timeout: 3000 });
    fireEvent.click(start);
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent(`Auto: ${MODELS[0].label}`);
    fireEvent.click(within(dialog).getByRole("button", { name: /Yes, start/ }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/runs/run_new"));
    expect(calls.find((c) => c.url === "/api/runs")?.body).toMatchObject({ model_id: "auto", max_spend_usd: 5 });
  });
});
