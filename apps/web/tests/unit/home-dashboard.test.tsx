// Home is a small dashboard: continue where you left off, recent projects, one "New project" button.
import { act, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { RunSummary } from "@/lib/runs-types";
import type { WorkflowSummary } from "@/lib/workflow-types";
import { RUN_LIST } from "../fixtures/runs";
import { WORKFLOWS } from "../fixtures/workflows";

vi.mock("next/link", () => ({ default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a> }));
import Home from "@/app/(app)/page";

const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });

function serve(projects: WorkflowSummary[], runs: RunSummary[]) {
  const urls: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    urls.push(url);
    if (url.startsWith("/api/workflows")) return json(projects);
    if (url.startsWith("/api/runs")) return json(runs);
    return json({ detail: "not mocked" });
  }));
  return urls;
}
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });
const hrefs = () => screen.queryAllByRole("link").map((a) => a.getAttribute("href"));

const MANY: WorkflowSummary[] = Array.from({ length: 6 }, (_, i) => ({
  ...WORKFLOWS[1], id: `wf_${i}`, name: `Project ${i}`, owner_name: "Sokha",
  updated_at: `2026-12-0${9 - i}T09:00:00Z`,
}));

describe("home dashboard", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("a brand-new person sees one clear button", async () => {
    serve([], []);
    render(<Home />);
    await flush();
    expect(screen.getByRole("link", { name: /Start your first project/ })).toHaveAttribute("href", "/projects/new");
    expect(screen.queryByText("Continue where you left off")).toBeNull();
    expect(hrefs()).not.toContain("/runs/new");
  });

  it("shows the latest project and training, recent projects and one New project button", async () => {
    const urls = serve(MANY, [RUN_LIST[0]]);
    render(<Home />);
    await flush();
    const cont = screen.getByRole("region", { name: "Continue where you left off" });
    expect(within(cont).getByRole("link", { name: /Project 0/ })).toHaveAttribute("href", "/projects/wf_0");
    expect(within(cont).getByRole("link", { name: /Support bot v1/ })).toHaveAttribute("href", `/runs/${RUN_LIST[0].id}`);
    expect(within(cont).getByText("Teaching your AI")).toBeInTheDocument(); // the training's status

    const recent = screen.getByRole("region", { name: "Recent projects" });
    expect(within(recent).getAllByRole("listitem")).toHaveLength(4);
    expect(within(recent).getByRole("link", { name: /See all/ })).toHaveAttribute("href", "/projects");
    expect(screen.getAllByRole("link", { name: /New project/ })).toHaveLength(1);
    expect(hrefs()).not.toContain("/runs/new");
    expect(urls.some((u) => u.startsWith("/api/runs?") && u.includes("limit=1"))).toBe(true);
  });

  it("with projects but no training yet, continue shows just the project", async () => {
    serve(MANY.slice(0, 1), []);
    render(<Home />);
    await flush();
    const cont = screen.getByRole("region", { name: "Continue where you left off" });
    expect(within(cont).getByRole("link", { name: /Project 0/ })).toBeInTheDocument();
    expect(within(cont).queryByText("Latest training")).toBeNull();
  });
});
