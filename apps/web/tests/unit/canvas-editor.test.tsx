import "./canvas-xyflow-mock";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { WorkflowEditor } from "@/components/canvas/workflow-editor";
import type { CheckResult, Graph, NodeTypeId } from "@/lib/workflow-types";
import { CHECK_OK, CHECK_PROBLEMS, MODELS, NODE_TYPES, TEMPLATES, WORKFLOW } from "../fixtures/workflows";

const DATASETS = [
  { id: "ds_1", filename: "support-handbook.jsonl", format: "chat", n_examples: 588, n_tokens: 120_000, created_at: "2026-12-01T09:00:00Z" },
  { id: "ds_2", filename: "shop-faq.jsonl", format: "chat", n_examples: 120, n_tokens: 30_000, created_at: "2026-12-08T09:00:00Z" },
];

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/api/models") return json(MODELS);
    if (url === "/api/datasets") return json(DATASETS);
    if (url.startsWith("/api/datasets/")) return json(DATASETS.find((d) => url.endsWith(d.id)) ?? { detail: "gone" }, 200);
    return json({ detail: "not mocked" }, 404);
  }));
});
afterEach(() => vi.unstubAllGlobals());

/** The editor with its graph kept in state, the way the project page uses it; every onChange is recorded. */
function Harness({ initial, check, onChange }: { initial: Graph; check: CheckResult | null; onChange: (g: Graph) => void }) {
  const [graph, setGraph] = useState(initial);
  return (
    <div style={{ width: 1200, height: 700 }}>
      <WorkflowEditor graph={graph} nodeTypes={NODE_TYPES} check={check} projectId="wf_9c1e"
        onChange={(g) => { onChange(g); setGraph(g); }} />
    </div>
  );
}

/** Lets xyflow measure the steps (it shows them once it knows their size). */
const settle = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });

async function setup(check: CheckResult | null = CHECK_OK, graph: Graph = WORKFLOW.graph) {
  const onChange = vi.fn<(g: Graph) => void>();
  const view = render(<Harness initial={graph} check={check} onChange={onChange} />);
  await settle();
  return { onChange, view, last: () => onChange.mock.calls.at(-1)![0] };
}

const step = (label: string) => screen.getByRole("button", { name: label });
const inspector = () => screen.getByRole("region", { name: /Step settings/ });
/** Opens a step's details, the way a double-click does on the canvas. */
const openStep = (label: string) => fireEvent.doubleClick(step(label));
const closeStep = () => fireEvent.click(within(inspector()).getAllByRole("button", { name: "Close" })[0]);
const nodeOf = (g: Graph, type: NodeTypeId) => g.nodes.find((n) => n.type === type)!;

describe("canvas editor", () => {
  it("steps show summary chip and problem badge", async () => {
    await setup({ ...CHECK_PROBLEMS, nodes: CHECK_OK.nodes });
    const brain = step("Choose a brain");
    expect(within(brain).getByText("Auto: Small & cheap")).toBeInTheDocument();
    expect(within(brain).getByLabelText("1 thing to fix")).toBeInTheDocument();
    const data = step("Your training data");
    expect(within(data).getByLabelText("1 thing to fix")).toBeInTheDocument();
    expect(within(step("Teach")).queryByLabelText(/to fix/)).toBeNull();
  });

  it("inspector shows simple fields and hides advanced until opened", async () => {
    await setup();
    openStep("Teach");
    const panel = inspector();
    expect(within(panel).getByText("What to learn")).toBeInTheDocument();
    expect(within(panel).getByRole("slider", { name: "How carefully" })).toBeInTheDocument();
    expect(within(panel).queryByText("Epochs")).toBeNull();
    fireEvent.click(within(panel).getByRole("button", { name: /Advanced settings/ }));
    expect(within(panel).getByText("Epochs")).toBeInTheDocument();
    expect(within(panel).getByText("Learning rate")).toBeInTheDocument();
  });

  it("auto choice stores null and shows explanation", async () => {
    const graph: Graph = {
      ...WORKFLOW.graph,
      nodes: WORKFLOW.graph.nodes.map((n) => (n.type === "compute" ? { ...n, config: { speed: "cheapest", max_spend_usd: 5 } } : n)),
    };
    const { last } = await setup(CHECK_OK, graph);
    openStep("Budget & computer");
    const panel = inspector();
    expect(within(panel).getByLabelText("Most this training may spend")).toHaveValue("5");
    fireEvent.click(within(panel).getByRole("button", { name: "Auto: Most this training may spend" }));
    expect(nodeOf(last(), "compute").config.max_spend_usd).toBeNull();
    expect(within(panel).getByRole("region", { name: "What Auto chose" })).toBeInTheDocument();
    expect(within(panel).getByText(/Using an RTX 4090 at \$0\.35 an hour/)).toBeInTheDocument();
  });

  it("the brain's Auto card stores Auto and a model card stores its id", async () => {
    const { last } = await setup();
    openStep("Choose a brain");
    const panel = inspector();
    fireEvent.click(await within(panel).findByRole("radio", { name: /Smart/ }));
    expect(nodeOf(last(), "brain").config.model_id).toBe("qwen-2.5-14b");
    fireEvent.click(within(panel).getByRole("radio", { name: /^Auto/ }));
    expect(nodeOf(last(), "brain").config.model_id).toBe("auto");
  });

  it("fix it for me merges config", async () => {
    const graph: Graph = {
      ...WORKFLOW.graph,
      nodes: WORKFLOW.graph.nodes.map((n) => (n.type === "brain" ? { ...n, config: { model_id: "qwen-2.5-14b", extra: 1 } } : n)),
    };
    const { last } = await setup(CHECK_PROBLEMS, graph);
    fireEvent.click(screen.getByRole("button", { name: "3 things to fix" }));
    fireEvent.click(screen.getByRole("button", { name: "Fix it for me: Use a smaller brain" }));
    expect(nodeOf(last(), "brain").config).toEqual({ model_id: "llama-3.2-3b", extra: 1 });
  });

  it("fix it for me adds a missing step in its place", async () => {
    const custom = TEMPLATES.find((t) => t.id === "custom")!.graph;
    const noTeach: Graph = {
      nodes: custom.nodes.filter((n) => n.type !== "teach"),
      edges: [{ id: "en1-n2", source: "n1", target: "n2" }, { id: "en2-n4", source: "n2", target: "n4" }],
    };
    const { last } = await setup(CHECK_PROBLEMS, noTeach);
    fireEvent.click(screen.getByRole("button", { name: "3 things to fix" }));
    fireEvent.click(screen.getByRole("button", { name: "Fix it for me: Add it for me" }));
    const g = last();
    const teach = nodeOf(g, "teach");
    expect(g.edges.map((e) => [e.source, e.target])).toEqual(expect.arrayContaining([["n2", teach.id], [teach.id, "n4"]]));
    expect(g.edges.some((e) => e.source === "n2" && e.target === "n4")).toBe(false);
    expect(teach.config).toEqual({ style: "facts", effort: "standard" });
  });

  it("add step from palette connects after last", async () => {
    const custom = TEMPLATES.find((t) => t.id === "custom")!.graph;
    const { last } = await setup(null, custom);
    fireEvent.click(screen.getByRole("button", { name: "Add a step" }));
    const palette = screen.getByRole("dialog", { name: "Add a step" });
    // Steps you can only have one of, and already have, can't be added again.
    expect(within(palette).getByRole("button", { name: /Teach/ })).toBeDisabled();
    expect(within(palette).getByText("Quality")).toBeInTheDocument();
    fireEvent.click(within(palette).getByRole("button", { name: /Check quality/ }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Add a step" })).toBeNull());
    const g = last();
    const added = nodeOf(g, "check");
    expect(g.nodes).toHaveLength(5);
    expect(g.edges).toContainEqual(expect.objectContaining({ source: "n4", target: added.id }));
    expect(added.position.x).toBeGreaterThan(nodeOf(g, "compute").position.x);
    expect(added.config).toEqual({ compare: true });
  });

  it("editing works without a check result", async () => {
    const { last } = await setup(null);
    expect(screen.getByText("Working out the details…")).toBeInTheDocument();
    openStep("Teach");
    fireEvent.click(within(inspector()).getByRole("radio", { name: /Prefer better answers/ }));
    expect(nodeOf(last(), "teach").config.style).toBe("preference");
    closeStep();
    await waitFor(() => expect(screen.queryByRole("region", { name: /Step settings/ })).toBeNull());
    openStep("Budget & computer");
    fireEvent.click(within(inspector()).getByRole("radio", { name: /Fastest/ }));
    expect(nodeOf(last(), "compute").config.speed).toBe("fastest");
  });

  it("a step can be removed from its details, with its lines", async () => {
    const { last } = await setup();
    openStep("Check quality");
    fireEvent.click(within(inspector()).getByRole("button", { name: "Remove this step" }));
    const g = last();
    expect(g.nodes.some((n) => n.type === "check")).toBe(false);
    const checkId = nodeOf(WORKFLOW.graph, "check").id;
    expect(g.edges.some((e) => e.source === checkId || e.target === checkId)).toBe(false);
  });

  it("the training file picker lists files and links to making one", async () => {
    const { last } = await setup();
    openStep("Your training data");
    const panel = inspector();
    expect(await within(panel).findByRole("radio", { name: /support-handbook\.jsonl/ })).toBeChecked();
    // Newest first, each with the day it was made.
    const files = within(panel).getAllByRole("radio").map((r) => r.closest("label")?.textContent ?? "");
    expect(files[0]).toMatch(/shop-faq\.jsonl.*120 examples · Made Dec 8, 2026/);
    expect(files[1]).toMatch(/support-handbook\.jsonl/);
    fireEvent.click(within(panel).getByRole("radio", { name: /shop-faq\.jsonl/ }));
    expect(nodeOf(last(), "data").config.dataset_id).toBe("ds_2");
    // Making examples from documents is the main way, and it comes back to this project.
    expect(within(panel).getByRole("link", { name: /Make examples from my documents \(PDF, Word, Excel…\)/ }))
      .toHaveAttribute("href", "/data/new?project=wf_9c1e");
    expect(within(panel).getByText("Upload ready-made examples (.jsonl)")).toBeInTheDocument();
  });

  it("read-only shows the steps but no editing", async () => {
    render(<WorkflowEditor graph={WORKFLOW.graph} nodeTypes={NODE_TYPES} check={CHECK_OK} onChange={vi.fn()} readOnly />);
    await settle();
    expect(screen.queryByRole("button", { name: "Add a step" })).toBeNull();
    openStep("Teach");
    expect(within(inspector()).getByRole("radio", { name: /Learn facts/ })).toBeDisabled();
  });

  it("narrow screens show the steps as a list that still opens the settings", async () => {
    vi.stubGlobal("matchMedia", (q: string) => ({
      matches: q.includes("max-width"), media: q, addEventListener() {}, removeEventListener() {},
    }));
    const { last } = await setup();
    const list = screen.getByRole("list", { name: "Steps" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(WORKFLOW.graph.nodes.length);
    await act(async () => fireEvent.click(within(list).getByRole("button", { name: "Teach" })));
    fireEvent.click(within(inspector()).getByRole("radio", { name: /Prefer better answers/ }));
    await waitFor(() => expect(nodeOf(last(), "teach").config.style).toBe("preference"));
  });
});

describe("plain words", () => {
  const JARGON = /lora|epoch|learning rate|token|quant|sft|dpo/i;

  it("no jargon outside advanced", async () => {
    const all: Graph = {
      nodes: NODE_TYPES.map((nt, i) => ({ id: `n${i + 1}`, type: nt.type, position: { x: i * 280, y: 120 }, config: {} })),
      edges: [],
    };
    await setup(CHECK_OK, all);
    for (const nt of NODE_TYPES) {
      openStep(nt.label);
      const panel = inspector();
      await waitFor(() => expect(panel.textContent).not.toMatch(/Loading/));
      expect(panel.textContent, nt.type).not.toMatch(JARGON);
      closeStep();
      await waitFor(() => expect(screen.queryByRole("region", { name: /Step settings/ })).toBeNull());
    }
    expect(document.body.textContent).not.toMatch(JARGON);
  });
});
