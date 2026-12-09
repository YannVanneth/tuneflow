import { describe, expect, it } from "vitest";
import { applyFix, chainOrder, connect, insertStep, nextNodeId, removeSteps } from "@/components/canvas/graph-ops";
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
    expect(x("n3")).toBe(custom.nodes.find((n) => n.id === "n3")!.position.x + 280);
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
});
