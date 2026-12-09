// The project is the single path to training: making examples for a project skips the goal question and comes
// back to it; without one, the examples go into a new project. Never fewer than 10 examples are asked for.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/kit";
import type { Graph } from "@/lib/workflow-types";
import { BUILD_DRAFT, BUILD_REVIEWING, EXAMPLES, ESTIMATE } from "../fixtures/builds";
import { WORKFLOW } from "../fixtures/workflows";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace: push }) }));
vi.mock("next/link", () => ({ default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a> }));
import { BuildView } from "@/components/builds/build-view";
import { NewBuildForm } from "@/components/builds/new-build-form";
import { ReviewView } from "@/components/review/review-view";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
type Call = { url: string; method: string; body: unknown };
const flush = (ms = 0) => act(async () => { await new Promise((r) => setTimeout(r, ms)); });

let calls: Call[] = [];
function serve(route: (path: string, method: string, body: unknown) => Response | undefined) {
  calls = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? "GET";
    const body = init.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ url, method, body });
    return route(url.split("?")[0], method, body) ?? json({ detail: "not mocked" }, 404);
  }));
}

beforeEach(() => push.mockReset());
afterEach(() => vi.unstubAllGlobals());

describe("making examples for a project", () => {
  it("uses the project's goal and name, and comes back to it", async () => {
    serve((path, method) => {
      if (path === `/api/workflows/${WORKFLOW.id}`) return json(WORKFLOW);
      if (path === "/api/builds" && method === "POST") return json({ ...BUILD_DRAFT, id: "bld_new" }, 201);
    });
    render(<NewBuildForm project={WORKFLOW.id} />);
    await flush();
    expect(screen.queryByRole("radiogroup")).toBeNull(); // no goal question
    expect(screen.getByRole("textbox", { name: "Name" })).toHaveValue("Support helper");
    fireEvent.click(screen.getByRole("button", { name: /Next: add your files/ }));
    await flush();
    expect(calls.find((c) => c.method === "POST")!.body).toEqual({ name: "Support helper", goal: "support_bot" });
    expect(push).toHaveBeenCalledWith(`/data/bld_new?project=${WORKFLOW.id}`);
  });

  it("asks for the goal when the project's goal is \"something else\"", async () => {
    serve((path) => (path === `/api/workflows/${WORKFLOW.id}` ? json({ ...WORKFLOW, template_id: "custom" }) : undefined));
    render(<NewBuildForm project={WORKFLOW.id} />);
    await flush();
    expect(screen.getByRole("radiogroup")).toBeInTheDocument();
  });

  it("says why Next is not ready yet", async () => {
    serve(() => undefined);
    render(<NewBuildForm />);
    expect(screen.getByRole("button", { name: /Next: add your files/ })).toBeDisabled();
    expect(screen.getByText("Pick one of the 4 goals above to continue.")).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("radio")[0]);
    expect(screen.getByText("Give it a name to continue.")).toBeInTheDocument();
  });
});

describe("using reviewed examples", () => {
  const routes = (path: string, method: string): Response | undefined => {
    if (path.endsWith("/examples") && method === "GET") return json({ items: EXAMPLES, total: 588 });
    if (path.endsWith("/export")) return json({ id: "ds_77", filename: "x.jsonl", format: "chat", n_examples: 568, n_tokens: 9000 });
    if (path === "/api/workflows" && method === "POST") return json({ ...WORKFLOW, id: "wf_new", template_id: "support_bot" }, 201);
    if (path === "/api/workflows/wf_new" && method === "PUT") return json({ ...WORKFLOW, id: "wf_new" });
    if (path === `/api/builds/${BUILD_REVIEWING.id}`) return json(BUILD_REVIEWING);
  };

  it("for a project: exports and goes back to the project with the file filled in", async () => {
    serve(routes);
    render(<ToastProvider><ReviewView id={BUILD_REVIEWING.id} project="wf_9c1e" /></ToastProvider>);
    await flush();
    fireEvent.click(screen.getByRole("button", { name: /Use these examples to train/ }));
    await flush();
    expect(push).toHaveBeenCalledWith("/projects/wf_9c1e?dataset=ds_77");
    expect(calls.some((c) => c.url === "/api/workflows" && c.method === "POST")).toBe(false);
  });

  it("without a project: makes a new project from the goal with the file filled in", async () => {
    serve(routes);
    render(<ToastProvider><ReviewView id={BUILD_REVIEWING.id} /></ToastProvider>);
    await flush();
    fireEvent.click(screen.getByRole("button", { name: /Use in a new project/ }));
    await flush();
    const created = calls.find((c) => c.url === "/api/workflows" && c.method === "POST")!;
    expect(created.body).toEqual({ name: BUILD_REVIEWING.name, template_id: BUILD_REVIEWING.goal });
    const saved = calls.find((c) => c.url === "/api/workflows/wf_new" && c.method === "PUT")!;
    const graph = (saved.body as { graph: Graph }).graph;
    expect(graph.nodes.find((n) => n.type === "data")!.config).toMatchObject({ dataset_id: "ds_77" });
    expect(push).toHaveBeenCalledWith("/projects/wf_new");
    expect(calls.some((c) => c.url.startsWith("/runs/new"))).toBe(false);
  });
});

describe("never fewer than 10 examples", () => {
  it("asks for at least 10 even when the estimate suggests fewer", async () => {
    const ready = { ...BUILD_DRAFT, sources: BUILD_DRAFT.sources.filter((s) => s.status === "ready") };
    serve((path, method) => {
      if (path.endsWith("/estimate")) return json({ ...ESTIMATE, n_examples: 8 });
      if (path.endsWith("/generate") && method === "POST") return json({ ...ready, status: "generating" });
      if (path === `/api/builds/${ready.id}`) return json(ready);
    });
    render(<BuildView id={ready.id} />);
    await flush();
    await flush(500); // the price is asked for after a short pause
    fireEvent.click(screen.getByRole("button", { name: /Make examples/ }));
    const buttons = screen.getAllByRole("button", { name: /Make examples/ });
    fireEvent.click(buttons.at(-1)!);
    await flush();
    const gen = calls.find((c) => c.url.endsWith("/generate"))!;
    expect((gen.body as { target_examples: number }).target_examples).toBe(10);
  });
});
