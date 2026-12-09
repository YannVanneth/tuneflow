// The canvas behaves like a node editor: "+" after a step, the node creator, a big step-details panel on
// double-click, Tidy up, keyboard shortcuts, the problems pill, and a preview of changes the AI helper proposes.
import "./canvas-xyflow-mock";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { WorkflowEditor, type CanvasPreview } from "@/components/canvas/workflow-editor";
import type { CheckResult, Graph, NodeTypeId } from "@/lib/workflow-types";
import { CHECK_OK, CHECK_PROBLEMS, MODELS, NODE_TYPES, WORKFLOW } from "../fixtures/workflows";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/api/models") return json(MODELS);
    if (url === "/api/datasets") return json([]);
    return json({ detail: "not mocked" }, 404);
  }));
});
afterEach(() => vi.unstubAllGlobals());

function Harness({ initial, check, onChange, preview }: {
  initial: Graph; check: CheckResult | null; onChange: (g: Graph) => void; preview?: CanvasPreview | null;
}) {
  const [graph, setGraph] = useState(initial);
  return (
    <div style={{ width: 1200, height: 700 }}>
      <WorkflowEditor graph={graph} nodeTypes={NODE_TYPES} check={check} preview={preview} projectId="wf_9c1e"
        onChange={(g) => { onChange(g); setGraph(g); }} />
    </div>
  );
}

const settle = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });

async function setup(check: CheckResult | null = CHECK_OK, graph: Graph = WORKFLOW.graph, preview: CanvasPreview | null = null) {
  const onChange = vi.fn<(g: Graph) => void>();
  const view = render(<Harness initial={graph} check={check} onChange={onChange} preview={preview} />);
  await settle();
  return { onChange, view, last: () => onChange.mock.calls.at(-1)![0] };
}

const step = (label: string) => screen.getByRole("button", { name: label });
const nodeOf = (g: Graph, type: NodeTypeId) => g.nodes.find((n) => n.type === type)!;

describe("canvas like a node editor", () => {
  it("+ on last step adds after it", async () => {
    const { last } = await setup();
    const lastStep = nodeOf(WORKFLOW.graph, "save_gguf");
    fireEvent.click(screen.getByRole("button", { name: "Add a step after Make it run on my computer" }));
    const creator = screen.getByRole("dialog", { name: "Add a step" });
    // Steps the project already has its one of are greyed out, with the reason.
    expect(within(creator).getByRole("button", { name: /Teach/ })).toBeDisabled();
    // The search box narrows the list.
    fireEvent.change(within(creator).getByRole("searchbox", { name: "Search steps" }), { target: { value: "hugging" } });
    expect(within(creator).queryByRole("button", { name: /Check quality/ })).toBeNull();
    fireEvent.click(within(creator).getByRole("button", { name: /Save to Hugging Face/ }));
    const g = last();
    const added = nodeOf(g, "save_hf");
    expect(g.edges).toContainEqual(expect.objectContaining({ source: lastStep.id, target: added.id }));
    expect(added.position.x).toBeGreaterThan(lastStep.position.x);
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Add a step" })).toBeNull());
  });

  it("the + at the top right adds after the last step", async () => {
    const { last } = await setup();
    fireEvent.click(screen.getByRole("button", { name: "Add a step" }));
    fireEvent.click(within(screen.getByRole("dialog", { name: "Add a step" })).getByRole("button", { name: /Save to Hugging Face/ }));
    expect(last().edges).toContainEqual(expect.objectContaining({ source: nodeOf(WORKFLOW.graph, "save_gguf").id }));
  });

  it("double-click opens step details", async () => {
    await setup();
    expect(screen.queryByRole("region", { name: "Step settings" })).toBeNull();
    fireEvent.doubleClick(step("Teach"));
    const panel = screen.getByRole("region", { name: "Step settings" });
    expect(within(panel).getByRole("heading", { level: 2 })).toHaveTextContent("Teach");
    // What comes in from the step before, and what Auto chose here.
    expect(within(panel).getByRole("region", { name: "What goes in" })).toHaveTextContent("Choose a brain");
    expect(within(panel).getByRole("region", { name: "What Auto chose" })).toHaveTextContent("Going through your examples 3 times");
    fireEvent.keyDown(document, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("region", { name: "Step settings" })).toBeNull());
  });

  it("Enter opens the selected step and Delete removes it", async () => {
    const { last } = await setup();
    fireEvent.click(step("Check quality"));
    fireEvent.keyDown(screen.getByRole("group", { name: "Project canvas" }), { key: "Enter" });
    expect(within(screen.getByRole("region", { name: "Step settings" })).getByRole("heading", { level: 2 })).toHaveTextContent("Check quality");
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Step settings" })).toBeNull());
    fireEvent.click(screen.getByRole("button", { name: "Delete Check quality" }));
    expect(last().nodes.some((n) => n.type === "check")).toBe(false);
  });

  it("tidy up orders steps by type", async () => {
    const shuffled: Graph = {
      ...WORKFLOW.graph,
      nodes: WORKFLOW.graph.nodes.map((n, i) => ({ ...n, position: { x: (5 - i) * 300, y: (i % 2) * 400 } })),
    };
    const { last } = await setup(CHECK_OK, shuffled);
    fireEvent.click(screen.getByRole("button", { name: "Tidy up" }));
    const x = (type: NodeTypeId) => nodeOf(last(), type).position.x;
    const order: NodeTypeId[] = ["data", "brain", "teach", "compute", "check", "save_gguf"];
    for (let i = 1; i < order.length; i++) expect(x(order[i])).toBeGreaterThan(x(order[i - 1]));
    expect(new Set(last().nodes.map((n) => n.position.y)).size).toBe(1);
  });

  it("the problems pill lists what to fix and opens the step", async () => {
    await setup({ ...CHECK_PROBLEMS, nodes: CHECK_OK.nodes });
    fireEvent.click(screen.getByRole("button", { name: "3 things to fix" }));
    const list = screen.getByRole("dialog", { name: "Things to fix" });
    fireEvent.click(within(list).getByRole("button", { name: /Pick a training file/ }));
    expect(screen.getByRole("button", { name: "Your training data" })).toHaveClass("selected");
  });

  it("a proposed change is previewed: added steps ghosted, changed steps highlighted, editing paused", async () => {
    const after: Graph = {
      nodes: [...WORKFLOW.graph.nodes.map((n) => (n.type === "teach" ? { ...n, config: { ...n.config, effort: "thorough" } } : n)),
        { id: "n7", type: "save_hf", position: { x: 1600, y: 120 }, config: {} }],
      edges: [...WORKFLOW.graph.edges, { id: "en6-n7", source: "n6", target: "n7" }],
    };
    await setup(CHECK_OK, WORKFLOW.graph, { graph: after });
    expect(step("Save to Hugging Face").querySelector("[data-preview]")).toHaveAttribute("data-preview", "added");
    expect(step("Teach").querySelector("[data-preview]")).toHaveAttribute("data-preview", "changed");
    expect(screen.queryByRole("button", { name: "Add a step" })).toBeNull();
  });
});
