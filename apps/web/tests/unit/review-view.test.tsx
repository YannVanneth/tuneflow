import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/kit";
import type { ExampleOut } from "@/lib/builds-types";
import { BUILD_REVIEWING, EXAMPLES } from "../fixtures/builds";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace: push }) }));
vi.mock("next/link", () => ({ default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a> }));
import { ReviewView } from "@/components/review/review-view";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
type Call = { url: string; method: string; body: unknown };

describe("review screen", () => {
  let calls: Call[] = [];
  let stored: ExampleOut[] = [];
  beforeEach(() => {
    vi.useFakeTimers();
    calls = [];
    stored = EXAMPLES.map((e) => ({ ...e }));
    push.mockReset();
    vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
      const method = init.method ?? "GET";
      calls.push({ url, method, body: init.body ? JSON.parse(String(init.body)) : undefined });
      const path = url.split("?")[0];
      if (path.endsWith("/examples") && method === "GET") return json({ items: EXAMPLES, total: 588 });
      if (/\/examples\/\d+$/.test(path) && method === "PATCH") {
        const id = Number(path.split("/").pop());
        const i = stored.findIndex((e) => e.id === id);
        const patch = JSON.parse(String(init.body));
        const ex = stored[i];
        stored[i] = { ...ex, ...patch, origin: patch.messages ? "edited" : ex.origin, issues: patch.messages ? [] : ex.issues };
        return json(stored[i]);
      }
      if (/\/examples\/\d+$/.test(path) && method === "DELETE") return new Response(null, { status: 204 });
      return json(BUILD_REVIEWING);
    }));
  });
  afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });
  const wait = (ms = 0) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
  const start = async () => {
    render(<ToastProvider><ReviewView id={BUILD_REVIEWING.id} /></ToastProvider>);
    await wait();
  };
  const exampleCalls = () => calls.filter((c) => c.method === "GET" && c.url.includes("/examples"));
  const rowOf = (text: string) => screen.getByText(text).closest("tr")!;

  it("shows the counts in plain words", async () => {
    await start();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Check your examples");
    expect(screen.getByText("588 examples · 20 kept for testing · 14 need a look")).toBeInTheDocument();
  });

  it("filters change the query", async () => {
    await start();
    expect(exampleCalls().at(-1)!.url).toBe(`/api/builds/${BUILD_REVIEWING.id}/examples?filter=all&offset=0&limit=50`);
    fireEvent.click(screen.getByRole("tab", { name: /Need a look/ }));
    await wait();
    expect(exampleCalls().at(-1)!.url).toContain("filter=flagged&offset=0&limit=50");
    fireEvent.click(screen.getByRole("tab", { name: /Test questions/ }));
    await wait();
    expect(exampleCalls().at(-1)!.url).toContain("filter=test");
    fireEvent.click(screen.getByRole("tab", { name: /Disliked/ }));
    await wait();
    expect(exampleCalls().at(-1)!.url).toContain("filter=disliked");
    expect(screen.getByRole("tab", { name: /Disliked/ })).toHaveAttribute("aria-selected", "true");

    // Paging: the next 50.
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    await wait();
    expect(exampleCalls().at(-1)!.url).toContain("filter=disliked&offset=50&limit=50");
  });

  it("editing a turn saves via PATCH", async () => {
    await start();
    fireEvent.click(rowOf("Do you ship to Mars?"));
    const answer = screen.getByLabelText("Your AI (turn 2)");
    fireEvent.change(answer, { target: { value: "No, we only ship within Cambodia." } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await wait();
    const patch = calls.find((c) => c.method === "PATCH")!;
    expect(patch.url).toBe(`/api/builds/${BUILD_REVIEWING.id}/examples/3`);
    expect(patch.body).toEqual({ messages: [
      { role: "user", content: "Do you ship to Mars?" },
      { role: "assistant", content: "No, we only ship within Cambodia." },
    ] });
    // The saved row shows the new text and the rechecked notes.
    const saved = rowOf("No, we only ship within Cambodia.");
    expect(within(saved).queryByText("Not found in your files")).toBeNull();
    expect(within(saved).getByText("Edited")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
  });

  it("cancel puts the text back without saving", async () => {
    await start();
    fireEvent.click(rowOf("How long do refunds take?"));
    fireEvent.change(screen.getByLabelText("Customer (turn 1)"), { target: { value: "changed" } });
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await wait();
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);
    expect(screen.getByText("How long do refunds take?")).toBeInTheDocument();
  });

  it("delete offers undo", async () => {
    await start();
    const row = rowOf("Who do I call?");
    fireEvent.click(within(row).getByRole("button", { name: "Delete" }));
    await wait();
    expect(screen.queryByText("Who do I call?")).toBeNull();
    expect(screen.getByText("587 examples · 20 kept for testing · 13 need a look")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    await wait(10_000);
    expect(screen.getByText("Who do I call?")).toBeInTheDocument();
    expect(calls.some((c) => c.method === "DELETE")).toBe(false);

    // Without undo, it is deleted for real a few seconds later.
    fireEvent.click(within(rowOf("Who do I call?")).getByRole("button", { name: "Delete" }));
    await wait(1000);
    expect(calls.some((c) => c.method === "DELETE")).toBe(false);
    await wait(6000);
    expect(calls.filter((c) => c.method === "DELETE").map((c) => c.url)).toEqual([`/api/builds/${BUILD_REVIEWING.id}/examples/4`]);
  });

  it("keyboard: j and k move, e edits, Delete deletes", async () => {
    await start();
    const rows = () => screen.getAllByRole("row").filter((r) => r.hasAttribute("aria-selected"));
    fireEvent.keyDown(document.body, { key: "j" });
    expect(rows()[0]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(document.body, { key: "j" });
    fireEvent.keyDown(document.body, { key: "j" });
    fireEvent.keyDown(document.body, { key: "k" });
    expect(rows()[1]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(document.body, { key: "e" });
    expect(screen.getByLabelText("Customer (turn 1)")).toHaveValue("How long do refunds take?");
    // Typing in the editor is never a shortcut.
    fireEvent.keyDown(screen.getByLabelText("Customer (turn 1)"), { key: "j" });
    fireEvent.keyDown(screen.getByLabelText("Customer (turn 1)"), { key: "Escape" });
    expect(screen.queryByLabelText("Customer (turn 1)")).toBeNull();
    fireEvent.keyDown(document.body, { key: "Delete" });
    await wait();
    expect(screen.queryByText("How long do refunds take?")).toBeNull();
  });

  it("thumbs and test question save right away", async () => {
    await start();
    const row = rowOf("Hi, I ordered the wrong size. Can I swap it?");
    fireEvent.click(within(row).getByRole("button", { name: "Good example" }));
    await wait();
    fireEvent.click(within(row).getByRole("button", { name: "Test question" }));
    await wait();
    const patches = calls.filter((c) => c.method === "PATCH").map((c) => c.body);
    expect(patches).toEqual([{ rating: 1 }, { is_test: true }]);
    expect(within(row).getByRole("button", { name: "Good example" })).toHaveAttribute("aria-pressed", "true");
  });

  it("under 10 examples says so plainly and does not export", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => (url.includes("/examples")
      ? json({ items: EXAMPLES, total: 4 })
      : json({ ...BUILD_REVIEWING, n_examples: 4, n_test: 1, n_flagged: 2 }))));
    await start();
    expect(screen.getByRole("button", { name: "Use in a new project" })).toBeDisabled();
    expect(screen.getByText("You need at least 10 examples to train. You have 4.")).toBeInTheDocument();
  });

  it("export goes to a new project with the dataset chosen (never the simple form)", async () => {
    const f = fetch as unknown as ReturnType<typeof vi.fn<(url: string, init?: RequestInit) => Promise<Response>>>;
    const inner = f.getMockImplementation()!;
    const wf = { id: "wf_new", name: "Support handbook", template_id: "support_bot", n_runs: 0, last_run_id: null, owner_name: "",
      created_at: "", updated_at: "", graph: { nodes: [{ id: "n1", type: "data", position: { x: 0, y: 0 }, config: {} }], edges: [] } };
    f.mockImplementation(async (url: string, init: RequestInit = {}) => (url.endsWith("/export")
      ? json({ id: "ds_77", filename: "support.jsonl", format: "chat", n_examples: 588, n_tokens: 1 })
      : url.startsWith("/api/workflows") ? json(wf)
      : inner(url, init)));
    await start();
    fireEvent.click(screen.getByRole("button", { name: "Use in a new project" }));
    await wait();
    expect(push).toHaveBeenCalledWith("/projects/wf_new");
    expect(push).not.toHaveBeenCalledWith(expect.stringContaining("/runs/new"));
  });
});
