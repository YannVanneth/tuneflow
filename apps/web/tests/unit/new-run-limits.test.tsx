import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { RunLimits } from "@/lib/runs-types";
import { MODELS } from "../fixtures/runs";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));

import { NewRunForm } from "@/components/new-run/new-run-form";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function serve(limits: RunLimits) {
  const fetch = vi.fn(async (url: string) => {
    if (url === "/api/models") return json(MODELS);
    if (url === "/api/runs/limits") return json(limits);
    return json({ detail: "not mocked" }, 404);
  });
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

afterEach(() => vi.unstubAllGlobals());

describe("new-run limits", () => {
  // Rendered with no session at all, as a member would be: the default must not need GET /api/settings (admin-only).
  it("max-spend default comes from /api/runs/limits", async () => {
    const fetch = serve({ run_max_spend_usd: 3, remaining_budget_usd: 18.2, demo_gpu: false });
    render(<NewRunForm />);
    const input = screen.getByLabelText(/Most this training may spend/);
    await waitFor(() => expect(input).toHaveValue("3"));
    expect(screen.getByText(/Your team allows up to \$3\.00/)).toBeInTheDocument();
    expect(fetch.mock.calls.map((c) => c[0])).not.toContain("/api/settings");
  });

  it("never defaults above the budget that is left", async () => {
    serve({ run_max_spend_usd: 5, remaining_budget_usd: 1.25, demo_gpu: false });
    render(<NewRunForm />);
    await waitFor(() => expect(screen.getByLabelText(/Most this training may spend/)).toHaveValue("1.25"));
  });
});
