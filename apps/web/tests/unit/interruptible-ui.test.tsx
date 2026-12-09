import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CostBar } from "@/components/new-run/cost-bar";
import { phaseSteps, statusBadge } from "@/components/runs/format";
import { RunView } from "@/components/runs/run-view";
import { I18nProvider } from "@/lib/i18n";
import type { Estimate, RunDetail } from "@/lib/runs-types";
import { SessionCtx } from "@/lib/session";

const mockRun: RunDetail = {
  id: "run_int_1",
  name: "Support bot",
  status: "preempted",
  stage: "load_and_train",
  effort: "standard",
  model_id: "llama-3.2-3b",
  model_label: "Small & cheap",
  owner_name: "Ana",
  created_at: "2026-12-10T00:00:00Z",
  finished_at: null,
  spent_usd: 0.12,
  cost_cap_usd: 5.0,
  progress: 0.4,
  dataset_name: "faq.jsonl",
  gpu_name: null,
  dph_usd: null,
  eta_seconds: null,
  started_at: null,
  estimate: null,
  failure: null,
  artifacts: [],
  metrics: [],
  hf_repo: "team/support-bot",
  can_cancel: true,
  skipped: [],
  preemption_count: 2,
  max_preemptions: 3,
};

vi.mock("@/components/runs/use-run", () => ({
  useRun: () => ({ run: mockRun, events: [], error: null, replace: vi.fn() }),
}));
vi.mock("@/components/runs/use-run-limits", () => ({
  useRunLimits: () => ({ run_max_spend_usd: 5, remaining_budget_usd: 20, demo_gpu: false }),
}));

afterEach(() => {
  cleanup();
  localStorage.clear();
});

const sessionValue = {
  user: { id: 1, email: "ana@x.io", name: "Ana", role: "member" as const, language: "en" as const, monthly_budget_usd: 20 },
  signOut: vi.fn(async () => {}),
};

describe("interruptible GPU UI", () => {
  it("maps preempted status to a plain badge and highlights provisioning on the timeline", () => {
    const badge = statusBadge("preempted");
    expect(badge.label).toBe("Switching computers");
    expect(badge.tone).toBe("running");

    const steps = phaseSteps("preempted", "load_and_train");
    expect(steps[0].phase).toBe("provisioning");
    expect(steps[0].state).toBe("current");
  });

  it("shows the friendly preemption timeline line on RunView in English and Khmer", () => {
    render(
      <I18nProvider lang="en">
        <SessionCtx.Provider value={sessionValue}>
          <RunView id="run_int_1" />
        </SessionCtx.Provider>
      </I18nProvider>,
    );
    expect(
      screen.getByText("The computer was taken back; continuing on another one (attempt 2 of 3)"),
    ).toBeInTheDocument();

    cleanup();
    localStorage.clear();
    render(
      <I18nProvider lang="km">
        <SessionCtx.Provider value={sessionValue}>
          <RunView id="run_int_1" />
        </SessionCtx.Provider>
      </I18nProvider>,
    );
    // Translated to Khmer with Khmer numerals ២ and ៣
    expect(screen.getByRole("status").textContent).toMatch(/២.*៣/);
  });

  it("shows the dollar saving on CostBar when an interruptible offer is selected", () => {
    const est: Estimate = {
      gpu_name: "RTX 4090",
      dph_usd: 0.2,
      hours: 0.5,
      usd: 0.15,
      usd_high: 0.28,
      explanations: [],
      fits_run_cap: true,
      remaining_budget_usd: 20,
      fits_monthly_budget: true,
      interruptible: true,
      savings_usd: 0.35,
    };
    render(
      <I18nProvider lang="en">
        <CostBar
          fileReady
          estimate={est}
          estimating={false}
          error={null}
          maxSpend={5}
          onStart={vi.fn()}
        />
      </I18nProvider>,
    );
    expect(screen.getByText("Saves about $0.35")).toBeInTheDocument();
  });
});
