import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "@/lib/i18n";
import type { RunLimits } from "@/lib/runs-types";
import { SessionCtx } from "@/lib/session";
import { EVENTS, MODELS, RUN_TRAINING } from "../fixtures/runs";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));

import { NewRunForm } from "@/components/new-run/new-run-form";
import { RunView } from "@/components/runs/run-view";

const BANNER = "Demo mode: no real GPU is rented and nothing is charged.";
const KM_BANNER = /របៀបសាកល្បង/;

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function serve(demo: boolean) {
  const limits: RunLimits = { run_max_spend_usd: 5, remaining_budget_usd: 20, demo_gpu: demo };
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/api/models") return json(MODELS);
    if (url === "/api/runs/limits") return json(limits);
    if (url.includes("/events")) return json(EVENTS);
    if (url.startsWith(`/api/runs/${RUN_TRAINING.id}`)) return json(RUN_TRAINING);
    return json({ detail: "not mocked" }, 404);
  }));
}

const session = {
  user: { id: 1, email: "a@example.com", name: "Sokha", role: "admin" as const, monthly_budget_usd: 20, language: "en" as const },
  signOut: async () => {},
};
const runPage = () => <SessionCtx.Provider value={session}><RunView id={RUN_TRAINING.id} /></SessionCtx.Provider>;

afterEach(() => vi.unstubAllGlobals());

describe("demo mode banner", () => {
  it("shows on the new-run page in demo mode", async () => {
    serve(true);
    render(<NewRunForm />);
    expect(await screen.findByText(BANNER)).toBeInTheDocument();
    expect(screen.queryByText(KM_BANNER)).not.toBeInTheDocument(); // English mode shows no Khmer
  });

  it("shows on the run page in demo mode", async () => {
    serve(true);
    render(runPage());
    expect(await screen.findByText(BANNER)).toBeInTheDocument();
  });

  it("is absent when demo mode is off", async () => {
    serve(false);
    render(runPage());
    await screen.findByText(RUN_TRAINING.name);
    render(<NewRunForm />);
    await screen.findByText("Small & cheap");
    expect(screen.queryByText(BANNER)).not.toBeInTheDocument();
  });

  it("is translated in Khmer mode", async () => {
    serve(true);
    render(<I18nProvider lang="km">{runPage()}</I18nProvider>);
    expect(await screen.findByText(KM_BANNER)).toBeInTheDocument();
    expect(screen.queryByText(BANNER)).not.toBeInTheDocument();
  });
});
