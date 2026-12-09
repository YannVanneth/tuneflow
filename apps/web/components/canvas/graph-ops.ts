// Pure edits on a project graph. Each returns a new graph and never changes the one passed in.
import type { Fix, Graph, GraphEdge, GraphNode, NodeField, NodeType, NodeTypeId, Position } from "@/lib/workflow-types";

/** How far apart steps sit on the canvas: a tile plus its label and the line to the next one. */
export const STEP_GAP_X = 220;
/** How far apart steps of the same kind sit when "Tidy up" stacks them (two ways of saving, for example). */
export const STEP_GAP_Y = 170;
const DEFAULT_Y = 120;

const edgeId = (source: string, target: string) => `e${source}-${target}`;

/** A fresh step id ("n7") that no step in the graph has. */
export function nextNodeId(graph: Graph): string {
  const ids = new Set(graph.nodes.map((n) => n.id));
  let i = graph.nodes.reduce((max, n) => Math.max(max, Number(/^n(\d+)$/.exec(n.id)?.[1] ?? 0)), 0) + 1;
  while (ids.has(`n${i}`)) i += 1;
  return `n${i}`;
}

/** The value a field shows: its saved value, or the field's default when it was never set. */
export function valueOf(config: Record<string, unknown>, field: NodeField): unknown {
  return field.key in config ? config[field.key] : field.default;
}

/** True when the field is left to Autopilot. A brain stores "auto"; every other field stores null. */
export function isAuto(field: NodeField, value: unknown): boolean {
  if (!field.auto_allowed) return false;
  return value == null || (field.kind === "model" && value === "auto");
}

/** What choosing "Auto" stores for a field. */
export function autoValue(field: NodeField): null | "auto" {
  return field.kind === "model" ? "auto" : null;
}

/** A new step's starting settings: the defaults that have a value (the same shape the templates use). */
export function defaultConfig(nodeType: NodeType): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const f of nodeType.fields) if (f.default != null) out[f.key] = f.default;
  return out;
}

/** The steps in the order the lines run, starting from steps nothing points to; unconnected steps go last, left to right. */
export function chainOrder(graph: Graph): GraphNode[] {
  const byId = new Map(graph.nodes.map((n) => [n.id, n]));
  const out = new Map<string, GraphNode[]>();
  const hasIn = new Set<string>();
  for (const e of graph.edges) {
    if (!byId.has(e.source) || !byId.has(e.target)) continue;
    out.set(e.source, [...(out.get(e.source) ?? []), byId.get(e.target)!]);
    hasIn.add(e.target);
  }
  const byX = (a: GraphNode, b: GraphNode) => a.position.x - b.position.x || a.position.y - b.position.y;
  const seen = new Set<string>();
  const order: GraphNode[] = [];
  const visit = (n: GraphNode) => {
    if (seen.has(n.id)) return;
    seen.add(n.id);
    order.push(n);
    for (const next of [...(out.get(n.id) ?? [])].sort(byX)) visit(next);
  };
  const roots = graph.nodes.filter((n) => !hasIn.has(n.id) && out.has(n.id)).sort(byX);
  roots.forEach(visit);
  [...graph.nodes].sort(byX).forEach(visit);
  return order;
}

/**
 * Adds a step of `type` where it belongs: after the last step that comes before it in the usual order (normally the
 * last step), connected to it. If that step already led somewhere, the new step goes in between and the steps after
 * it move right to make room.
 */
export function insertStep(graph: Graph, type: NodeTypeId, nodeTypes: NodeType[]): { graph: Graph; id: string } {
  const nt = nodeTypes.find((n) => n.type === type);
  const orderOf = (t: NodeTypeId) => nodeTypes.find((n) => n.type === t)?.order ?? Number.MAX_SAFE_INTEGER;
  const id = nextNodeId(graph);
  const config = nt ? defaultConfig(nt) : {};
  const chain = chainOrder(graph).filter((n) => graph.edges.some((e) => e.source === n.id || e.target === n.id) || graph.nodes.length === 1);
  const newOrder = orderOf(type);
  const before = [...chain].reverse().find((n) => orderOf(n.type) <= newOrder) ?? null;

  if (!before) {
    // Nothing comes before it: put it first, in front of the first step.
    const first = chain[0] ?? null;
    const position = first ? { x: first.position.x - STEP_GAP_X, y: first.position.y } : { x: 0, y: DEFAULT_Y };
    const node: GraphNode = { id, type, position, config };
    const edges = first ? [...graph.edges, { id: edgeId(id, first.id), source: id, target: first.id }] : graph.edges;
    return { graph: { nodes: [...graph.nodes, node], edges }, id };
  }

  return placeAfter(graph, before, type, nodeTypes);
}

/**
 * Adds a step of `type` right after step `afterId` (the "+" on that step), connected to it. Whatever `afterId` led to
 * now follows the new step, and moves right to make room. With no `afterId` it goes where it belongs (`insertStep`).
 */
export function insertAfter(graph: Graph, type: NodeTypeId, nodeTypes: NodeType[], afterId: string | null): { graph: Graph; id: string } {
  const before = afterId ? graph.nodes.find((n) => n.id === afterId) : undefined;
  return before ? placeAfter(graph, before, type, nodeTypes) : insertStep(graph, type, nodeTypes);
}

function placeAfter(graph: Graph, before: GraphNode, type: NodeTypeId, nodeTypes: NodeType[]): { graph: Graph; id: string } {
  const nt = nodeTypes.find((n) => n.type === type);
  const id = nextNodeId(graph);
  const config = nt ? defaultConfig(nt) : {};
  const outgoing = graph.edges.filter((e) => e.source === before.id);
  const downstream = new Set<string>();
  const walk = (nid: string) => {
    for (const e of graph.edges) if (e.source === nid && !downstream.has(e.target)) { downstream.add(e.target); walk(e.target); }
  };
  walk(before.id);
  downstream.delete(before.id);

  const node: GraphNode = { id, type, position: { x: before.position.x + STEP_GAP_X, y: before.position.y }, config };
  const nodes = graph.nodes.map((n) =>
    downstream.has(n.id) ? { ...n, position: { ...n.position, x: n.position.x + STEP_GAP_X } } : n);
  const edges: GraphEdge[] = graph.edges.filter((e) => e.source !== before.id);
  edges.push({ id: edgeId(before.id, id), source: before.id, target: id });
  for (const e of outgoing) edges.push({ id: edgeId(id, e.target), source: id, target: e.target });
  return { graph: { nodes: [...nodes, node], edges }, id };
}

/** Removes steps and every line that touches them. */
export function removeSteps(graph: Graph, ids: string[]): Graph {
  const gone = new Set(ids);
  return {
    nodes: graph.nodes.filter((n) => !gone.has(n.id)),
    edges: graph.edges.filter((e) => !gone.has(e.source) && !gone.has(e.target)),
  };
}

export function removeEdges(graph: Graph, ids: string[]): Graph {
  const gone = new Set(ids);
  return { ...graph, edges: graph.edges.filter((e) => !gone.has(e.id)) };
}

/** Connects two steps; a line from a step to itself, or one that is already there, changes nothing. */
export function connect(graph: Graph, source: string, target: string): Graph {
  if (source === target || graph.edges.some((e) => e.source === source && e.target === target)) return graph;
  return { ...graph, edges: [...graph.edges, { id: edgeId(source, target), source, target }] };
}

/** Merges settings into one step's config. */
export function setConfig(graph: Graph, nodeId: string, patch: Record<string, unknown>): Graph {
  return { ...graph, nodes: graph.nodes.map((n) => (n.id === nodeId ? { ...n, config: { ...n.config, ...patch } } : n)) };
}

export function movedTo(graph: Graph, positions: Record<string, { x: number; y: number }>): Graph {
  return { ...graph, nodes: graph.nodes.map((n) => (positions[n.id] ? { ...n, position: positions[n.id] } : n)) };
}

/** "Fix it for me": merges `set_config` into the problem's step and/or adds the missing step. */
export function applyFix(graph: Graph, nodeId: string | null, fix: Fix, nodeTypes: NodeType[]): Graph {
  let g = graph;
  if (fix.set_config && nodeId && g.nodes.some((n) => n.id === nodeId)) g = setConfig(g, nodeId, fix.set_config);
  if (fix.add_node) g = insertStep(g, fix.add_node, nodeTypes).graph;
  return g;
}

/**
 * "Tidy up": the steps in one row, left to right in their usual order (training data first, saving last). Steps of
 * the same kind (two ways of saving) share a column, one under the other.
 */
export function tidyUp(graph: Graph, nodeTypes: NodeType[]): Graph {
  const orderOf = (t: NodeTypeId) => nodeTypes.find((n) => n.type === t)?.order ?? Number.MAX_SAFE_INTEGER;
  const columns = [...new Set(graph.nodes.map((n) => orderOf(n.type)))].sort((a, b) => a - b);
  const byPlace = (a: GraphNode, b: GraphNode) => a.position.y - b.position.y || a.position.x - b.position.x;
  const placed: Record<string, Position> = {};
  columns.forEach((order, col) => {
    graph.nodes.filter((n) => orderOf(n.type) === order).sort(byPlace)
      .forEach((n, row) => { placed[n.id] = { x: col * STEP_GAP_X, y: DEFAULT_Y + row * STEP_GAP_Y }; });
  });
  return movedTo(graph, placed);
}

/** What a proposed graph changes: steps it adds, steps whose settings it changes, and steps it takes away. */
export type GraphDiff = { added: string[]; changed: string[]; removed: string[] };

export function diffGraphs(before: Graph, after: Graph): GraphDiff {
  const old = new Map(before.nodes.map((n) => [n.id, n]));
  const now = new Set(after.nodes.map((n) => n.id));
  const added: string[] = [];
  const changed: string[] = [];
  for (const n of after.nodes) {
    const was = old.get(n.id);
    if (!was || was.type !== n.type) added.push(n.id);
    else if (JSON.stringify(was.config) !== JSON.stringify(n.config)) changed.push(n.id);
  }
  return { added, changed, removed: before.nodes.filter((n) => !now.has(n.id)).map((n) => n.id) };
}
