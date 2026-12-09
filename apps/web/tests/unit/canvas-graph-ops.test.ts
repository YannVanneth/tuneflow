import { describe, expect, it } from "vitest";
import {
  applyFix, chainOrder, connect, diffGraphs, insertAfter, insertStep, nextNodeId, removeSteps, setConfig, STEP_GAP_X, tidyUp,
} from "@/components/canvas/graph-ops";
import type { Graph } from "@/lib/workflow-types";
import { NODE_TYPES, TEMPLATES } from "../fixtures/workflows";

const support = TEMPLATES.find((t) => t.id === "support_bot")!.graph;
const custom = TEMPLATES.find((t) => t.id === "custom")!.graph;

describe("graph edits", () => {
  it("new ids never clash", () => {
    expect(nextNodeId(custom)).toBe("n5");
    expect(nextNodeId({ nodes: [{ id: "x", type: "data", position: { x: 0, y: 0 }, config: {} }], edges: [] })).toBe("n1");
  });

  it("a step from earlier in the usual order goes in between and pushes later steps right", () => {
    const noBrain = removeSteps(custom, ["n2"]);
    const linked = connect(noBrain, "n1", "n3");
    const { graph, id } = insertStep(linked, "brain", NODE_TYPES);
    expect(chainOrder(graph).map((n) => n.type)).toEqual(["data", "brain", "teach", "compute"]);
    const x = (nid: string) => graph.nodes.find((n) => n.id === nid)!.position.x;
    expect(x(id)).toBeLessThan(x("n3"));
    expect(x("n3")).toBe(custom.nodes.find((n) => n.id === "n3")!.position.x + STEP_GAP_X);
  });

  it("a second saving step chains after the first", () => {
    const { graph, id } = insertStep(support, "save_hf", NODE_TYPES);
    const last = chainOrder(support).at(-1)!;
    expect(graph.edges).toContainEqual(expect.objectContaining({ source: last.id, target: id }));
  });

  it("removing a step removes its lines; connecting twice or to itself changes nothing", () => {
    const g = removeSteps(custom, ["n2"]);
    expect(g.edges.every((e) => e.source !== "n2" && e.target !== "n2")).toBe(true);
    expect(connect(custom, "n1", "n2")).toBe(custom);
    expect(connect(custom, "n1", "n1")).toBe(custom);
  });

  it("a fix for a step that is gone changes nothing", () => {
    const g: Graph = applyFix(custom, "n99", { label: "x", set_config: { a: 1 }, add_node: null }, NODE_TYPES);
    expect(g).toEqual(custom);
  });

  it("a step added after a given step goes right after it, and what followed now follows the new step", () => {
    const { graph, id } = insertAfter(support, "save_hf", NODE_TYPES, "n4");
    expect(graph.edges).toContainEqual(expect.objectContaining({ source: "n4", target: id }));
    expect(graph.edges).toContainEqual(expect.objectContaining({ source: id, target: "n5" }));
    expect(graph.edges.some((e) => e.source === "n4" && e.target === "n5")).toBe(false);
    // With no step given it goes where it belongs.
    expect(insertAfter(support, "save_hf", NODE_TYPES, null).graph).toEqual(insertStep(support, "save_hf", NODE_TYPES).graph);
  });

  it("tidy up lines the steps up by their usual order, same kinds in one column", () => {
    const messy: Graph = {
      nodes: [
        { id: "a", type: "compute", position: { x: 0, y: 500 }, config: {} },
        { id: "b", type: "save_gguf", position: { x: -300, y: 10 }, config: {} },
        { id: "c", type: "data", position: { x: 900, y: 0 }, config: {} },
        { id: "d", type: "save_hf", position: { x: -300, y: 300 }, config: {} },
      ],
      edges: [],
    };
    const g = tidyUp(messy, NODE_TYPES);
    const at = (id: string) => g.nodes.find((n) => n.id === id)!.position;
    expect(at("c").x).toBeLessThan(at("a").x);
    expect(at("a").x).toBeLessThan(at("b").x);
    expect(at("b").x).toBe(at("d").x);
    expect(at("b").y).toBeLessThan(at("d").y);
  });

  it("the difference between two graphs names added, changed and removed steps", () => {
    const after = setConfig(removeSteps(insertAfter(support, "save_hf", NODE_TYPES, "n6").graph, ["n5"]), "n3", { effort: "thorough" });
    expect(diffGraphs(support, after)).toEqual({ added: ["n7"], changed: ["n3"], removed: ["n5"] });
  });
});
