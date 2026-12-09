// The Trainings list scales: 20 at a time with "Show more", a status filter, and the budget explained once.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { RunPhase, RunSummary } from "@/lib/runs-types";
import { SessionCtx } from "@/lib/session";
import { RUN_LIST } from "../fixtures/runs";

vi.mock("next/link", () => ({ default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a> }));
import Runs from "@/app/(app)/runs/page";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const GROUPS: Record<string, RunPhase[]> = {
  running: ["queued", "provisioning", "booting", "training", "checking", "exporting", "saving"],
  done: ["ready"], failed: ["failed"], stopped: ["cancelled"],
};
const statusOf = (i: number): RunPhase => (i < 25 ? "ready" : i < 30 ? "failed" : "cancelled");
const ALL: RunSummary[] = Array.from({ length: 35 }, (_, i) => ({
  ...RUN_LIST[1], id: `run_${i}`, name: `Training number ${i}`, status: statusOf(i),
}));

const session = {
  user: { id: 1, email: "a@example.com", name: "Sokha", role: "member" as const, monthly_budget_usd: 20, language: "en" as const },
  signOut: async () => {},
};

describe("trainings list", () => {
  let listUrls: URL[] = [];
  beforeEach(() => {
    listUrls = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/runs/limits") return json({ run_max_spend_usd: 5, remaining_budget_usd: 12.5, demo_gpu: false });
      const u = new URL(url, "http://x");
      listUrls.push(u);
      const status = u.searchParams.get("status") ?? "all";
      const rows = status === "all" ? ALL : ALL.filter((r) => GROUPS[status].includes(r.status));
      const offset = Number(u.searchParams.get("offset") ?? 0);
      const limit = u.searchParams.has("limit") ? Number(u.searchParams.get("limit")) : rows.length;
      return json(rows.slice(offset, offset + limit));
    }));
  });
  afterEach(() => vi.unstubAllGlobals());
  const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });
  const shown = () => screen.queryAllByRole("article").length;
  const start = async () => {
    render(<SessionCtx.Provider value={session}><Runs /></SessionCtx.Provider>);
    await flush();
  };

  it("is called Trainings and asks for 20 at a time", async () => {
    await start();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Trainings");
    expect(Number(listUrls[0].searchParams.get("limit"))).toBeGreaterThanOrEqual(20);
    expect(shown()).toBe(20);
  });

  it("shows 20 more when asked, and hides the button at the end", async () => {
    await start();
    fireEvent.click(screen.getByRole("button", { name: "Show more" }));
    await flush();
    expect(shown()).toBe(35);
    expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
  });

  it("filters by status", async () => {
    await start();
    fireEvent.click(screen.getByRole("radio", { name: "Failed" }));
    await flush();
    expect(listUrls.at(-1)!.searchParams.get("status")).toBe("failed");
    expect(shown()).toBe(5);
    expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
    fireEvent.click(screen.getByRole("radio", { name: "Stopped" }));
    await flush();
    expect(listUrls.at(-1)!.searchParams.get("status")).toBe("stopped");
    fireEvent.click(screen.getByRole("radio", { name: "All" }));
    await flush();
    expect(shown()).toBe(20);
  });

  it("explains the budget once, in dollars", async () => {
    await start();
    expect(screen.getByText("Your monthly budget: $20.00, $12.50 left · One training can spend up to $5.00 (set by your admin)"))
      .toBeInTheDocument();
  });

  it("an empty list points to a new project, never the simple form", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) =>
      url === "/api/runs/limits" ? json({ run_max_spend_usd: 5, remaining_budget_usd: 20, demo_gpu: false }) : json([])));
    await start();
    expect(screen.getByText("No trainings yet")).toBeInTheDocument();
    expect(screen.getAllByRole("link").map((a) => a.getAttribute("href"))).not.toContain("/runs/new");
    expect(screen.getByRole("link", { name: /Start a new project/ })).toHaveAttribute("href", "/projects/new");
  });

  it("a filter with nothing in it says so plainly", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/runs/limits") return json({ run_max_spend_usd: 5, remaining_budget_usd: 20, demo_gpu: false });
      return json(new URL(url, "http://x").searchParams.get("status") === "running" ? [] : ALL.slice(0, 3));
    }));
    await start();
    fireEvent.click(screen.getByRole("radio", { name: "Running" }));
    await flush();
    expect(screen.getByText("No trainings with this status.")).toBeInTheDocument();
  });

  it("pages past 200 trainings using offset and never sends limit > 200", async () => {
    const many: RunSummary[] = Array.from({ length: 220 }, (_, i) => ({
      ...RUN_LIST[1], id: `run_many_${i}`, name: `Training ${i}`, status: "ready",
    }));
    const urls: URL[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/runs/limits") return json({ run_max_spend_usd: 5, remaining_budget_usd: 20, demo_gpu: false });
      const u = new URL(url, "http://x");
      urls.push(u);
      const limit = Number(u.searchParams.get("limit") ?? 20);
      const offset = Number(u.searchParams.get("offset") ?? 0);
      if (limit > 200) return json({ detail: "limit must be <= 200" }, 422);
      return json(many.slice(offset, offset + limit));
    }));

    await start();
    expect(shown()).toBe(20);
    for (let click = 1; click <= 10; click++) {
      fireEvent.click(screen.getByRole("button", { name: "Show more" }));
      await flush();
    }
    expect(shown()).toBe(220);
    expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
    expect(urls.every((u) => Number(u.searchParams.get("limit")) <= 200)).toBe(true);
    expect(urls.some((u) => Number(u.searchParams.get("offset") ?? 0) >= 200)).toBe(true);
  });
});
