// The run page for a training started from a project: where it came from, and what Autopilot chose (technical).
import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Decision, RunDetail } from "@/lib/runs-types";
import { SessionCtx } from "@/lib/session";
import { EVENTS, RUN_READY } from "../fixtures/runs";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));
vi.mock("next/link", () => ({
  default: ({ children, href, ...rest }: { children: React.ReactNode; href: string }) => <a href={href} {...rest}>{children}</a>,
}));

import { RunView } from "@/components/runs/run-view";

const DECISION: Decision = {
  model_id: "llama-3.2-3b", method: "qlora", objective: "sft", engine: "unsloth", epochs: 2, max_seq_len: 1024,
  lora_r: 16, learning_rate: 0.0002, batch_size: 2, grad_accum: 4,
  explanations: ["Using the memory-saving way of learning, which keeps the cost low."],
  stepped_down: ["Going over your examples 2 times instead of 3 so the training fits your budget."],
};

function json(body: unknown) {
  return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
}

function serve(run: RunDetail) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/api/runs/limits") return json({ run_max_spend_usd: 5, remaining_budget_usd: 20, demo_gpu: false });
    if (url.includes("/events")) return json(EVENTS);
    if (url.startsWith(`/api/runs/${run.id}`)) return json(run);
    return json({ detail: "not mocked" });
  }));
}

const session = {
  user: { id: 1, email: "a@example.com", name: "Sokha", role: "member" as const, monthly_budget_usd: 20, language: "en" as const },
  signOut: async () => {},
};
const page = (run: RunDetail) => <SessionCtx.Provider value={session}><RunView id={run.id} /></SessionCtx.Provider>;

afterEach(() => vi.unstubAllGlobals());

describe("run page for a project's training", () => {
  it("says which project it started from, with a link back", async () => {
    serve({ ...RUN_READY, project_id: "wf_1", project_name: "Support bot", decision: DECISION });
    render(page(RUN_READY));
    const link = await screen.findByRole("link", { name: "Support bot" });
    expect(link).toHaveAttribute("href", "/projects/wf_1");
    expect(link.closest("p")).toHaveTextContent("Started from project Support bot");
  });

  it("shows nothing about a project for a training from the simple form", async () => {
    serve({ ...RUN_READY, project_id: null, project_name: null, decision: null });
    render(page(RUN_READY));
    await screen.findByText(RUN_READY.name);
    expect(screen.queryByText(/Started from project/)).toBeNull();
  });

  it("shows Autopilot's choices only under technical details", async () => {
    serve({ ...RUN_READY, project_id: "wf_1", project_name: "Support bot", decision: DECISION });
    render(page(RUN_READY));
    await screen.findByText(RUN_READY.name);
    expect(screen.queryByText("Learning rate")).toBeNull(); // no jargon on the simple surface
    fireEvent.click(screen.getByRole("button", { name: "Show technical details" }));
    const box = screen.getByRole("region", { name: "What Autopilot chose" });
    for (const [k, v] of [["Model", "llama-3.2-3b"], ["Method", "qlora"], ["Passes", "2"], ["Learning rate", "0.0002"],
      ["Rank", "16"], ["Sequence length", "1024"]]) {
      expect(within(box).getByText(k).nextElementSibling).toHaveTextContent(v);
    }
    expect(within(box).getByText(DECISION.explanations[0])).toBeInTheDocument();
    expect(within(box).getByText(DECISION.stepped_down[0])).toBeInTheDocument();
  });
});
