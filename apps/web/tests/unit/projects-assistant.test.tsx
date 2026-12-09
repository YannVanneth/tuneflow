// The AI helper on the project page: ask in your own words, see the proposed changes on the canvas, then Apply (with
// Undo) or Discard. The API is mocked; nothing calls a real AI.
import "./canvas-xyflow-mock";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AssistantReply, Graph, GraphOp } from "@/lib/workflow-types";
import { CHECK_OK, MODELS, NODE_TYPES, WORKFLOW } from "../fixtures/workflows";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));
vi.mock("next/link", () => ({ default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a> }));

import { ToastProvider } from "@/components/kit";
import { describeOp } from "@/components/projects/assistant-panel";
import { ProjectView } from "@/components/projects/project-view";
import { I18nProvider } from "@/lib/i18n";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const withHf: Graph = {
  nodes: [...WORKFLOW.graph.nodes, { id: "n7", type: "save_hf", position: { x: 1620, y: 120 }, config: {} }],
  edges: [...WORKFLOW.graph.edges, { id: "en6-n7", source: "n6", target: "n7" }],
};
const ADD_HF: AssistantReply = {
  reply: "I added a step that saves your AI to Hugging Face.",
  ops: [{ op: "add_step", type: "save_hf", after: "n6", config: {} }],
  graph_after: withHf, problems: [], cost_usd: 0.001,
};

type Call = { url: string; method: string; body: unknown };
let calls: Call[];
let answer: () => Promise<Response>;

beforeEach(() => {
  calls = [];
  answer = async () => json(ADD_HF);
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? "GET";
    const body = typeof init.body === "string" ? JSON.parse(init.body) : undefined;
    calls.push({ url, method, body });
    if (url === "/api/node-types") return json(NODE_TYPES);
    if (url === "/api/models") return json(MODELS);
    if (url === "/api/datasets") return json([]);
    if (url === `/api/workflows/${WORKFLOW.id}` && method === "GET") return json(WORKFLOW);
    if (url === `/api/workflows/${WORKFLOW.id}` && method === "PUT") return json({ ...WORKFLOW, ...body });
    if (url === `/api/workflows/${WORKFLOW.id}/check`) return json(CHECK_OK);
    if (url === `/api/workflows/${WORKFLOW.id}/assistant`) return answer();
    return json({ detail: "not mocked" }, 404);
  }));
});
afterEach(() => vi.unstubAllGlobals());

const settle = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });
const puts = () => calls.filter((c) => c.method === "PUT");
const canvas = () => screen.getByRole("group", { name: "Project canvas" });
const hasStep = (label: string) => within(canvas()).queryByRole("button", { name: label }) !== null;

async function openHelper() {
  render(<ToastProvider><ProjectView id={WORKFLOW.id} saveDelayMs={30} checkDelayMs={20} /></ToastProvider>);
  await screen.findByRole("group", { name: "Project canvas" });
  await settle();
  fireEvent.click(screen.getByRole("button", { name: "Ask AI" }));
  return screen.getByRole("complementary", { name: "AI helper" });
}

async function ask(panel: HTMLElement, text: string) {
  const box = within(panel).getByRole("textbox", { name: "Ask the AI helper" });
  fireEvent.change(box, { target: { value: text } });
  fireEvent.keyDown(box, { key: "Enter" });
  await settle();
  await settle();
}

describe("AI helper", () => {
  it("shows three suggestions when empty, and sends the conversation with the canvas", async () => {
    const panel = await openHelper();
    for (const s of ["Make it cheaper", "Give better answers", "Save it to Hugging Face"]) {
      expect(within(panel).getByRole("button", { name: s })).toBeInTheDocument();
    }
    fireEvent.click(within(panel).getByRole("button", { name: "Save it to Hugging Face" }));
    await settle();
    const sent = calls.find((c) => c.url.endsWith("/assistant"))!;
    expect(sent.method).toBe("POST");
    expect(sent.body).toEqual({ messages: [{ role: "user", content: "Save it to Hugging Face" }], graph: WORKFLOW.graph });
    expect(within(panel).getByText("Save it to Hugging Face", { selector: "p" })).toBeInTheDocument();
    expect(within(panel).getByText(ADD_HF.reply)).toBeInTheDocument();
    expect(within(panel).getByText("$0.001")).toBeInTheDocument();
  });

  it("Shift+Enter adds a new line instead of sending", async () => {
    const panel = await openHelper();
    const box = within(panel).getByRole("textbox", { name: "Ask the AI helper" });
    fireEvent.change(box, { target: { value: "one" } });
    fireEvent.keyDown(box, { key: "Enter", shiftKey: true });
    await settle();
    expect(calls.some((c) => c.url.endsWith("/assistant"))).toBe(false);
  });

  it("apply proposed changes updates the canvas and offers undo", async () => {
    const panel = await openHelper();
    await ask(panel, "Save it to Hugging Face");
    const card = within(panel).getByRole("region", { name: "Proposed changes" });
    expect(card).toHaveTextContent("Add: Save to Hugging Face");
    // Previewed on the canvas before anything is saved.
    expect(within(canvas()).getByRole("button", { name: "Save to Hugging Face" }).querySelector("[data-preview]"))
      .toHaveAttribute("data-preview", "added");
    expect(puts()).toHaveLength(0);

    fireEvent.click(within(card).getByRole("button", { name: "Apply" }));
    await settle();
    expect(within(canvas()).getByRole("button", { name: "Save to Hugging Face" }).querySelector("[data-preview]")).toBeNull();
    await waitFor(() => expect(puts().length).toBeGreaterThan(0));
    expect((puts().at(-1)!.body as { graph: Graph }).graph).toEqual(withHf);

    fireEvent.click(await screen.findByRole("button", { name: "Undo" }));
    await settle();
    expect(hasStep("Save to Hugging Face")).toBe(false);
    await waitFor(() => expect((puts().at(-1)!.body as { graph: Graph }).graph).toEqual(WORKFLOW.graph));
  });

  it("discard keeps the canvas", async () => {
    const panel = await openHelper();
    await ask(panel, "Save it to Hugging Face");
    expect(hasStep("Save to Hugging Face")).toBe(true);
    fireEvent.click(within(panel).getByRole("button", { name: "Discard" }));
    await settle();
    expect(hasStep("Save to Hugging Face")).toBe(false);
    await new Promise((r) => setTimeout(r, 60));
    expect(puts()).toHaveLength(0);
    expect(within(panel).queryByRole("button", { name: "Apply" })).toBeNull();
  });

  it("closing Ask AI via the top-bar toggle discards the active proposal and clears the preview", async () => {
    const panel = await openHelper();
    await ask(panel, "Save it to Hugging Face");
    expect(hasStep("Save to Hugging Face")).toBe(true);

    // Close via top-bar Ask AI toggle button instead of the panel's X button.
    fireEvent.click(screen.getByRole("button", { name: "Ask AI" }));
    await settle();
    expect(hasStep("Save to Hugging Face")).toBe(false);

    // Reopening confirms the proposal was marked discarded.
    fireEvent.click(screen.getByRole("button", { name: "Ask AI" }));
    await settle();
    expect(screen.queryByRole("button", { name: "Apply" })).toBeNull();
  });

  it("a plain error shows in place of the reply", async () => {
    answer = async () => json({ detail: "The AI helper needs an AI provider. Ask your admin to connect one in Settings." }, 400);
    const panel = await openHelper();
    await ask(panel, "Make it cheaper");
    expect(within(panel).getByRole("alert")).toHaveTextContent("The AI helper needs an AI provider.");
  });

  it("each proposed change reads in plain words", () => {
    const t = (en: string, v?: Record<string, string | number>) => en.replace(/\{(\w+)\}/g, (_, k) => String(v?.[k] ?? ""));
    const ops: GraphOp[] = [
      { op: "add_step", type: "save_hf", after: null, config: {} },
      { op: "remove_step", node_id: "n5" },
      { op: "set_config", node_id: "n3", config: { effort: "thorough", style: null } },
      { op: "rename_project", name: "Help desk" },
    ];
    expect(ops.flatMap((op) => describeOp(op, WORKFLOW.graph, NODE_TYPES, t))).toEqual([
      "Add: Save to Hugging Face",
      "Remove: Check quality",
      "Change Teach → How carefully: Thorough",
      "Change Teach → What to learn: Auto",
      "Rename the project: Help desk",
    ]);
  });

  it("is in Khmer in Khmer mode", async () => {
    render(<I18nProvider lang="km"><ToastProvider><ProjectView id={WORKFLOW.id} /></ToastProvider></I18nProvider>);
    await screen.findByRole("group");
    await settle();
    expect(screen.queryByRole("button", { name: "Ask AI" })).toBeNull();
  });
});
