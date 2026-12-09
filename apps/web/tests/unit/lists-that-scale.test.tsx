// Lists that scale and one word for trainings: search on Projects and Team, owners for admins, the sidebar's
// "Trainings", dates on training files, the short cost bar, and long sources collapsed.
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/kit";
import type { SourceOut } from "@/lib/builds-types";
import { SessionCtx } from "@/lib/session";
import type { User } from "@/lib/types";
import { ESTIMATE as BUILD_ESTIMATE } from "../fixtures/builds";
import { ESTIMATE } from "../fixtures/runs";
import { WORKFLOWS } from "../fixtures/workflows";

vi.mock("next/navigation", () => ({ usePathname: () => "/runs", useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));
vi.mock("next/link", () => ({ default: ({ children, href, ...rest }: { children: React.ReactNode; href: string }) => <a href={href} {...rest}>{children}</a> }));
import { AppSidebar } from "@/components/app-sidebar";
import { PricePanel } from "@/components/builds/price-panel";
import { SourceList } from "@/components/builds/source-list";
import { CostBar } from "@/components/new-run/cost-bar";
import Projects from "@/app/(app)/projects/page";
import TeamPage from "@/app/(app)/admin/team/page";

const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });
const admin: User = { id: 1, email: "boss@example.com", name: "Dara", role: "admin", monthly_budget_usd: 50, language: "en" };
const as = (user: User, ui: React.ReactNode) =>
  <ToastProvider><SessionCtx.Provider value={{ user, signOut: async () => {} }}>{ui}</SessionCtx.Provider></ToastProvider>;

afterEach(() => vi.unstubAllGlobals());

describe("projects list", () => {
  const projects = [
    ...WORKFLOWS.map((w) => ({ ...w, owner_name: "Sokha" })),
    { ...WORKFLOWS[1], id: "wf_3", name: "Payroll questions", owner_name: "Vanna" },
  ];

  it("searches by name and shows each owner to admins", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(projects)));
    render(as(admin, <Projects />));
    await flush();
    expect(screen.getAllByText(/Sokha/).length).toBeGreaterThan(0);
    fireEvent.change(screen.getByRole("searchbox", { name: "Search projects" }), { target: { value: "payroll" } });
    expect(screen.getByRole("link", { name: "Payroll questions" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Shop FAQ" })).toBeNull();
    fireEvent.change(screen.getByRole("searchbox", { name: "Search projects" }), { target: { value: "zzz" } });
    expect(screen.getByText("No projects match your search.")).toBeInTheDocument();
  });

  it("a member does not see owner names", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(projects)));
    render(as({ ...admin, role: "member" }, <Projects />));
    await flush();
    expect(screen.queryByText(/Sokha/)).toBeNull();
  });

  it("long names keep their full text as a tooltip", async () => {
    const long = "A".repeat(140);
    vi.stubGlobal("fetch", vi.fn(async () => json([{ ...projects[0], name: long }])));
    render(as(admin, <Projects />));
    await flush();
    expect(screen.getByRole("link", { name: long })).toHaveAttribute("title", long);
  });
});

describe("team", () => {
  it("searches by name or email and explains the budget", async () => {
    const users: User[] = [admin, { ...admin, id: 2, name: "Sokha", email: "sokha@example.com", role: "member", monthly_budget_usd: 20 },
      { ...admin, id: 3, name: "Vanna", email: "vanna@shop.example", role: "member", monthly_budget_usd: 10 }];
    vi.stubGlobal("fetch", vi.fn(async (url: string) =>
      url === "/api/runs/limits" ? json({ run_max_spend_usd: 5, remaining_budget_usd: 41, demo_gpu: false }) : json(users)));
    render(as(admin, <TeamPage />));
    await flush();
    expect(screen.getByText("Your monthly budget: $50.00, $41.00 left · One training can spend up to $5.00 (set by your admin)"))
      .toBeInTheDocument();
    fireEvent.change(screen.getByRole("searchbox", { name: "Search the team" }), { target: { value: "shop.example" } });
    const rows = within(screen.getByRole("table")).getAllByRole("row");
    expect(rows).toHaveLength(2); // the header and Vanna
    expect(screen.getByText("vanna@shop.example")).toHaveAttribute("title", "vanna@shop.example");
  });
});

describe("one word for trainings", () => {
  it("the sidebar says Trainings", () => {
    render(as(admin, <AppSidebar />));
    const links = screen.getAllByRole("link", { name: "Trainings" });
    expect(links[0]).toHaveAttribute("href", "/runs");
    expect(screen.queryByRole("link", { name: "Runs" })).toBeNull();
  });
});

describe("new training cost bar", () => {
  it("shows the price and Start; the reasons wait behind technical details", () => {
    render(<CostBar estimate={ESTIMATE} estimating={false} error={null} fileReady maxSpend={2} onStart={() => {}} />);
    expect(screen.getByRole("button", { name: /Start training/ })).toBeInTheDocument();
    expect(screen.queryByText(ESTIMATE.explanations[0])).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Show technical details" }));
    expect(screen.getByText(ESTIMATE.explanations[0])).toBeInTheDocument();
  });
});

describe("long source lists", () => {
  const sources: SourceOut[] = Array.from({ length: 40 }, (_, i) => ({
    id: `s${i}`, kind: "file", name: `file-${i}.pdf`, status: "ready", n_pages: 1, n_chars: 3000, error: null,
  }));

  it("shows 8, then all of them when asked", () => {
    render(<SourceList sources={sources} uploads={[]} onRemove={() => {}} />);
    expect(screen.getAllByRole("listitem")).toHaveLength(8);
    fireEvent.click(screen.getByRole("button", { name: "Show all 40" }));
    expect(screen.getAllByRole("listitem")).toHaveLength(40);
  });

  it("one page reads as a page, not pages", () => {
    render(<PricePanel estimate={{ ...BUILD_ESTIMATE, n_pages: 1 }} estimating={false} error={null} target={null}
      onTarget={() => {}} onMake={() => {}} />);
    expect(screen.getByTestId("build-price")).toHaveTextContent("from 1 page");
    expect(screen.getByTestId("build-price")).not.toHaveTextContent("1 pages");
  });

  it("long errors are clamped and the full text stays as a tooltip", () => {
    const error = "This file could not be read. ".repeat(12).trim();
    render(<SourceList sources={[{ ...sources[0], status: "failed", error }]} uploads={[]} onRemove={() => {}} />);
    const p = screen.getByText(error);
    expect(p.className).toContain("line-clamp-2");
    expect(p).toHaveAttribute("title", error);
  });
});
