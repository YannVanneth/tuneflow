import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Graph } from "@/lib/workflow-types";
import { CHECK_OK, NODE_TYPES, WORKFLOW } from "../fixtures/workflows";

const push = vi.fn();
const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace }) }));
vi.mock("next/link", () => ({ default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a> }));
// The real canvas is Task 4's; here a tiny stand-in that edits the graph the same way (through onChange).
vi.mock("@/components/canvas/workflow-editor", () => ({
  WorkflowEditor: ({ graph, onChange }: { graph: Graph; onChange: (g: Graph) => void }) => (
    <div data-testid="editor">
      <span data-testid="step-count">{graph.nodes.length}</span>
      <button type="button" onClick={() => onChange({ ...graph, nodes: graph.nodes.slice(0, -1) })}>Remove last step</button>
    </div>
  ),
}));

import { ToastProvider } from "@/components/kit";
import { ProjectView } from "@/components/projects/project-view";

type Call = { url: string; method: string; body: unknown; keepalive?: boolean };
let calls: Call[] = [];
let onCheck: (body: { graph: Graph | null }) => Promise<Response>;
let onStart: (body: unknown) => Promise<Response>;
let datasets: { id: string; filename: string }[];

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}
function deferred<T>() {
  let resolve!: (v: T) => void;
  const promise = new Promise<T>((r) => { resolve = r; });
  return { promise, resolve };
}
const priced = (usd: number) => ({ ...CHECK_OK, estimate: { ...CHECK_OK.estimate!, usd, usd_high: usd * 1.5 } });

beforeEach(() => {
  calls = [];
  push.mockReset();
  replace.mockReset();
  datasets = [];
  onCheck = async () => json(CHECK_OK);
  onStart = async () => json({ id: "run_new1" });
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? "GET";
    const body = typeof init.body === "string" ? JSON.parse(init.body) : undefined;
    calls.push({ url, method, body, keepalive: init.keepalive });
    if (url === "/api/node-types") return json(NODE_TYPES);
    if (url === "/api/datasets") return json(datasets);
    if (url === `/api/workflows/${WORKFLOW.id}` && method === "GET") return json(WORKFLOW);
    if (url === `/api/workflows/${WORKFLOW.id}` && method === "PUT") return json({ ...WORKFLOW, ...body });
    if (url === `/api/workflows/${WORKFLOW.id}/check`) return onCheck(body);
    if (url === `/api/workflows/${WORKFLOW.id}/start`) return onStart(body);
    return json({ detail: "not mocked" }, 404);
  }));
});
afterEach(() => vi.unstubAllGlobals());

const view = () => <ProjectView id={WORKFLOW.id} saveDelayMs={30} checkDelayMs={20} />;
const puts = () => calls.filter((c) => c.method === "PUT");
const checks = () => calls.filter((c) => c.url.endsWith("/check"));

describe("project page", () => {
  it("top bar shows price and start", async () => {
    render(view());
    const bar = await screen.findByRole("banner");
    expect(within(bar).getByDisplayValue("Support helper")).toBeInTheDocument();
    expect(bar.querySelector('a[href="/projects"]')).not.toBeNull();
    await waitFor(() => expect(within(bar).getByTestId("cost-bar")).toHaveTextContent("about $0.80 · 45 min · $18.20 left"));
    expect(within(bar).getByRole("button", { name: "Start training (at most $1.10)" })).toBeEnabled();
    expect(within(bar).getByRole("button", { name: "Ask AI" })).toBeInTheDocument();
    // The details of the price open from the price itself.
    fireEvent.click(within(bar).getByRole("button", { name: /about \$0\.80/ }));
    expect(await screen.findByRole("dialog", { name: "Price details" })).toHaveTextContent("Using the Small & cheap brain");
  });

  it("a long project name shows in full on hover", async () => {
    render(view());
    expect(await screen.findByDisplayValue("Support helper")).toHaveAttribute("title", "Support helper");
  });

  it("?dataset= picks that training file, saves, and tidies the address", async () => {
    datasets = [{ id: "ds_new", filename: "handbook.jsonl" }];
    render(<ToastProvider><ProjectView id={WORKFLOW.id} saveDelayMs={30} checkDelayMs={20} datasetId="ds_new" /></ToastProvider>);
    await waitFor(() => expect(puts()).toHaveLength(1));
    const g = (puts()[0].body as { graph: Graph }).graph;
    expect(g.nodes.find((n) => n.type === "data")!.config.dataset_id).toBe("ds_new");
    expect(replace).toHaveBeenCalledWith(`/projects/${WORKFLOW.id}`);
    expect(await screen.findByText("Training file added")).toBeInTheDocument();
  });

  it("?dataset= with a file that isn't yours changes nothing", async () => {
    datasets = [{ id: "ds_mine", filename: "mine.jsonl" }];
    render(<ProjectView id={WORKFLOW.id} saveDelayMs={30} checkDelayMs={20} datasetId="ds_someone_else" />);
    await waitFor(() => expect(replace).toHaveBeenCalledWith(`/projects/${WORKFLOW.id}`));
    await new Promise((r) => setTimeout(r, 80));
    expect(puts()).toHaveLength(0);
  });

  it("loads the project, its name and the price", async () => {
    render(view());
    expect(await screen.findByDisplayValue("Support helper")).toBeInTheDocument();
    expect(screen.getByTestId("editor")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId("cost-bar")).toHaveTextContent("about $0.80 · 45 min · $18.20 left"));
    expect(screen.getByText("Saved")).toBeInTheDocument();
  });

  it("each edit saves after a pause and re-checks the unsaved graph", async () => {
    render(view());
    await screen.findByTestId("editor");
    await waitFor(() => expect(checks()).toHaveLength(1));
    fireEvent.click(screen.getByRole("button", { name: "Remove last step" }));
    fireEvent.click(screen.getByRole("button", { name: "Remove last step" }));
    expect(screen.getByText("Saving…")).toBeInTheDocument();
    await waitFor(() => expect(puts()).toHaveLength(1));
    // Two quick edits: one save and one check, both with the newest graph.
    expect((puts()[0].body as { graph: Graph }).graph.nodes).toHaveLength(WORKFLOW.graph.nodes.length - 2);
    await waitFor(() => expect(checks()).toHaveLength(2));
    expect((checks()[1].body as { graph: Graph }).graph.nodes).toHaveLength(WORKFLOW.graph.nodes.length - 2);
    expect(await screen.findByText("Saved")).toBeInTheDocument();
  });

  it("renaming saves the name", async () => {
    render(view());
    const name = await screen.findByDisplayValue("Support helper");
    fireEvent.change(name, { target: { value: "Help desk" } });
    await waitFor(() => expect(puts()).toHaveLength(1));
    expect(puts()[0].body).toMatchObject({ name: "Help desk" });
  });

  it("check failure keeps editing and shows retry", async () => {
    onCheck = async () => json({ detail: "boom" }, 500);
    render(view());
    await screen.findByTestId("editor");
    await waitFor(() => expect(screen.getByTestId("cost-bar")).toHaveTextContent("Couldn't check the price right now"));
    expect(screen.getByRole("button", { name: /Start training/ })).toBeDisabled();

    // Editing and saving still work.
    fireEvent.click(screen.getByRole("button", { name: "Remove last step" }));
    expect(screen.getByTestId("step-count")).toHaveTextContent(String(WORKFLOW.graph.nodes.length - 1));
    await waitFor(() => expect(puts()).toHaveLength(1));
    expect(await screen.findByText("Saved")).toBeInTheDocument();
    await waitFor(() => expect(checks()).toHaveLength(2));
    await waitFor(() => expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument());

    // Retry checks again; now it works.
    onCheck = async () => json(CHECK_OK);
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(screen.getByTestId("cost-bar")).toHaveTextContent("about $0.80 · 45 min · $18.20 left"));
    expect((checks()[2].body as { graph: Graph }).graph.nodes).toHaveLength(WORKFLOW.graph.nodes.length - 1);
  });

  it("stale check results are ignored", async () => {
    const answers: ReturnType<typeof deferred<Response>>[] = [];
    onCheck = () => { const d = deferred<Response>(); answers.push(d); return d.promise; };
    render(view());
    await screen.findByTestId("editor");
    await waitFor(() => expect(answers).toHaveLength(1));
    fireEvent.click(screen.getByRole("button", { name: "Remove last step" }));
    await waitFor(() => expect(answers).toHaveLength(2));
    fireEvent.click(screen.getByRole("button", { name: "Remove last step" }));
    await waitFor(() => expect(answers).toHaveLength(3));

    // The newest answer arrives first, then the older ones: only the newest counts.
    await act(async () => answers[2].resolve(json(priced(0.8))));
    await waitFor(() => expect(screen.getByTestId("cost-bar")).toHaveTextContent("about $0.80 · 45 min · $18.20 left"));
    await act(async () => answers[1].resolve(json(priced(9.99))));
    await act(async () => answers[0].resolve(json({ detail: "boom" }, 500)));
    expect(screen.getByTestId("cost-bar")).toHaveTextContent("about $0.80 · 45 min · $18.20 left");
    expect(screen.getByTestId("cost-bar")).not.toHaveTextContent("$9.99");
    expect(screen.getByTestId("cost-bar")).not.toHaveTextContent("Couldn't check the price right now");
  });

  it("start confirms the price, saves first, sends the seen price and opens the run", async () => {
    render(view());
    await screen.findByTestId("editor");
    await waitFor(() => expect(screen.getByRole("button", { name: "Start training (at most $1.10)" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Start training (at most $1.10)" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("$0.80");
    expect(dialog).toHaveTextContent("at most $1.10");
    expect(dialog).toHaveTextContent("about 45 min");
    expect(dialog).toHaveTextContent("Make it run on my computer");
    fireEvent.click(screen.getByRole("button", { name: "Yes, start (at most $1.10)" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/runs/run_new1"));
    const start = calls.find((c) => c.url.endsWith("/start"))!;
    expect(start.body).toEqual({ seen_usd_high: 1.1 });
  });

  it("a price that rose shows the server's sentence and checks again", async () => {
    onStart = async () => json({ detail: "The price went up to $1.40 since you looked. Please check the new price and press Start again." }, 409);
    render(view());
    await screen.findByTestId("editor");
    await waitFor(() => expect(screen.getByRole("button", { name: /Start training \(at most/ })).toBeEnabled());
    const before = checks().length;
    fireEvent.click(screen.getByRole("button", { name: /Start training \(at most/ }));
    onCheck = async () => json(priced(0.93));
    fireEvent.click(screen.getByRole("button", { name: /Yes, start/ }));
    expect(await screen.findByText(/The price went up to \$1.40 since you looked/)).toBeInTheDocument();
    await waitFor(() => expect(checks().length).toBe(before + 1));
    await waitFor(() => expect(screen.getByRole("button", { name: "Yes, start (at most $1.40)" })).toBeEnabled());
    expect(push).not.toHaveBeenCalled();
  });

  it("unsaved edits are sent when leaving the page", async () => {
    const { unmount } = render(<ProjectView id={WORKFLOW.id} saveDelayMs={5000} checkDelayMs={5000} />);
    await screen.findByTestId("editor");
    fireEvent.click(screen.getByRole("button", { name: "Remove last step" }));
    expect(puts()).toHaveLength(0);
    unmount();
    expect(puts()).toHaveLength(1);
    expect(puts()[0].keepalive).toBe(true);
    expect((puts()[0].body as { graph: Graph }).graph.nodes).toHaveLength(WORKFLOW.graph.nodes.length - 1);
  });

  it("unsaved edits are sent when the tab closes", async () => {
    render(<ProjectView id={WORKFLOW.id} saveDelayMs={5000} checkDelayMs={5000} />);
    await screen.findByTestId("editor");
    fireEvent.click(screen.getByRole("button", { name: "Remove last step" }));
    window.dispatchEvent(new Event("beforeunload"));
    expect(puts()).toHaveLength(1);
    expect(puts()[0].keepalive).toBe(true);
  });
});
