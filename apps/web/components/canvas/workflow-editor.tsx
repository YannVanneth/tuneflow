"use client";
// The project canvas, edge to edge: steps drawn as tiles joined by lines on dotted blueprint paper (@xyflow/react).
// It works like a node editor: "+" after the last step or at the top right opens "Add a step" on the right; a double
// click (or Enter) opens a step's details in a large panel; the controls at the bottom left zoom, fit and tidy up;
// the pill at the bottom says what needs fixing. Delete removes the chosen steps, Ctrl/Cmd+A chooses all of them and
// the arrow keys nudge them. On narrow screens the steps become a list that opens the same details full-screen.
// The project page owns loading, saving, checking and starting: every edit here is sent up through `onChange` as a
// whole new graph, and the editor never talks to the projects API itself.

import "@xyflow/react/dist/style.css";
import {
  IconFocusCentered, IconLayoutDistributeVertical, IconMinus, IconPlus,
} from "@tabler/icons-react";
import {
  Background, BackgroundVariant, MarkerType, Panel, ReactFlow, ReactFlowProvider, useNodesInitialized, useReactFlow,
  type Connection, type Edge, type EdgeChangeset, type NodeChangeset,
} from "@xyflow/react";
import { AnimatePresence } from "motion/react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/kit";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { CheckResult, Graph, NodeType, NodeTypeId, Problem } from "@/lib/workflow-types";
import { ProjectIdCtx } from "./field-input";
import {
  applyFix, chainOrder, connect, diffGraphs, insertAfter, movedTo, removeEdges, removeSteps, setConfig, tidyUp,
} from "./graph-ops";
import { NodeCreator } from "./node-creator";
import { ProblemsPill } from "./problems-pill";
import { StepDetails, type Neighbour } from "./step-details";
import { useNarrow } from "./use-narrow";
import { StepCard, StepCtx, StepNode, type PreviewMark, type StepContext, type StepNodeType } from "./step-node";

/** Changes the AI helper proposes, shown on the canvas until they are applied or thrown away. */
export type CanvasPreview = { graph: Graph };

export interface WorkflowEditorProps {
  graph: Graph;
  nodeTypes: NodeType[];
  /** The latest check of this graph; null while the first check is loading. */
  check: CheckResult | null;
  /** Every edit (move, connect, add, delete, change a field, "Fix it for me") calls this with the new graph. */
  onChange: (graph: Graph) => void;
  readOnly?: boolean;
  /** Open this step's details, e.g. from the top bar's "Fix N things"; nodeId null shows the list of things to
   * fix. Pass a new object each time, so asking for the same step again opens it again. */
  focus?: { nodeId: string | null } | null;
  /** Proposed changes to preview (added steps ghosted, changed ones highlighted); editing waits while it is shown. */
  preview?: CanvasPreview | null;
  /** The project, so "Make examples from my documents" can come back to it. */
  projectId?: string;
}

const NODE_TYPES = { step: StepNode };
const BRAND = "#2f93e0";
const EDGE_OPTIONS = {
  style: { stroke: BRAND, strokeWidth: 2 },
  markerEnd: { type: MarkerType.ArrowClosed, color: BRAND, width: 18, height: 18 },
};
/** Fitting never shrinks the steps below this, so their names stay readable; the canvas scrolls instead. */
const ZOOM_FLOOR = 0.8;
const FIT = { padding: 0.2, minZoom: ZOOM_FLOOR, maxZoom: 1 };
const NUDGE = 10;
type RfNode = StepNodeType;

function toRfNodes(graph: Graph, prev: RfNode[], selected: Set<string>, locked: boolean, label: (type: string) => string): RfNode[] {
  const old = new Map(prev.map((n) => [n.id, n]));
  return graph.nodes.map((n) => {
    const was = old.get(n.id);
    return {
      id: n.id,
      type: "step",
      data: { type: n.type },
      // A step being dragged keeps where the pointer has it until it is let go.
      position: was?.dragging ? was.position : n.position,
      dragging: was?.dragging,
      measured: was?.measured,
      selected: selected.has(n.id),
      deletable: !locked,
      draggable: !locked,
      ariaRole: "button",
      ariaLabel: label(n.type),
    } satisfies RfNode;
  });
}

function toRfEdges(graph: Graph, prev: Edge[], mark: (id: string) => PreviewMark | null): Edge[] {
  const selected = new Set(prev.filter((e) => e.selected).map((e) => e.id));
  return graph.edges.map((e) => {
    const m = mark(e.source) ?? mark(e.target);
    const style = m === "removed" ? { stroke: "#9db3d4", strokeWidth: 2, strokeDasharray: "6 5" }
      : m === "added" ? { stroke: BRAND, strokeWidth: 2, strokeDasharray: "6 5" } : undefined;
    return { id: e.id, source: e.source, target: e.target, selected: selected.has(e.id), animated: m === "added", ...(style ? { style } : {}) };
  });
}

export function WorkflowEditor(props: WorkflowEditorProps) {
  return (
    <ReactFlowProvider>
      <ProjectIdCtx.Provider value={props.projectId ?? null}>
        <Editor {...props} />
      </ProjectIdCtx.Provider>
    </ReactFlowProvider>
  );
}

function Editor({ graph, nodeTypes, check, onChange, readOnly = false, focus = null, preview = null }: WorkflowEditorProps) {
  const { t } = useI18n();
  const narrow = useNarrow();
  const rf = useReactFlow<RfNode, Edge>();
  const [selected, setSelected] = useState<Set<string>>(() => new Set());
  const [openId, setOpenId] = useState<string | null>(null);
  const [creator, setCreator] = useState<{ after: string | null } | null>(null);
  const [problemsOpen, setProblemsOpen] = useState(false);
  const label = useCallback((type: string) => t(nodeTypes.find((n) => n.type === type)?.label ?? type), [nodeTypes, t]);
  const locked = readOnly || !!preview;

  // The latest graph, so handlers that xyflow keeps hold of never edit an old copy.
  const graphRef = useRef(graph);
  graphRef.current = graph;
  const emit = useCallback((g: Graph) => { if (!readOnly) onChange(g); }, [onChange, readOnly]);

  // While proposed changes are previewed the canvas shows them, with the steps they take away still in view.
  const diff = useMemo(() => (preview ? diffGraphs(graph, preview.graph) : null), [graph, preview]);
  const shown = useMemo<Graph>(() => {
    if (!preview || !diff) return graph;
    const gone = new Set(diff.removed);
    return {
      nodes: [...preview.graph.nodes, ...graph.nodes.filter((n) => gone.has(n.id))],
      edges: [...preview.graph.edges, ...graph.edges.filter((e) => gone.has(e.source) || gone.has(e.target))],
    };
  }, [graph, preview, diff]);
  const mark = useCallback((id: string): PreviewMark | null => {
    if (!diff) return null;
    return diff.added.includes(id) ? "added" : diff.changed.includes(id) ? "changed" : diff.removed.includes(id) ? "removed" : null;
  }, [diff]);

  const [rfNodes, setRfNodes] = useState<RfNode[]>(() => toRfNodes(shown, [], selected, locked, label));
  const [rfEdges, setRfEdges] = useState<Edge[]>(() => toRfEdges(shown, [], mark));
  useEffect(() => { setRfNodes((prev) => toRfNodes(shown, prev, selected, locked, label)); }, [shown, selected, locked, label]);
  useEffect(() => { setRfEdges((prev) => toRfEdges(shown, prev, mark)); }, [shown, mark]);

  /** Fit the steps in view; when that would make them too small, keep them readable and start from the first one. */
  const fit = useCallback((duration = 250) => {
    void Promise.resolve(rf.fitView({ ...FIT, duration })).then(() => {
      const nodes = rf.getNodes();
      const { zoom, y } = rf.getViewport();
      if (!nodes.length || zoom > ZOOM_FLOOR + 0.001) return;
      const b = rf.getNodesBounds(nodes);
      void rf.setViewport({ x: 56 - b.x * zoom, y, zoom }, { duration });
    });
  }, [rf]);
  const measured = useNodesInitialized();
  const fitted = useRef(false);
  useEffect(() => {
    if (measured && !fitted.current) { fitted.current = true; fit(0); }
  }, [measured, fit]);
  const centre = useCallback((id: string) => {
    const n = graphRef.current.nodes.find((x) => x.id === id);
    if (n) void rf.setCenter(n.position.x + 75, n.position.y + 60, { zoom: Math.max(rf.getZoom(), 0.85), duration: 300 });
  }, [rf]);
  const choose = useCallback((id: string) => setSelected(new Set([id])), []);

  // Show a preview in full when it arrives.
  useEffect(() => {
    if (!preview) return;
    const timer = setTimeout(() => fit(), 60);
    return () => clearTimeout(timer);
  }, [preview, fit]);

  // Asked from outside to open a step (the top bar's "Fix N things").
  useEffect(() => {
    if (!focus) return;
    if (focus.nodeId && graphRef.current.nodes.some((n) => n.id === focus.nodeId)) {
      choose(focus.nodeId);
      centre(focus.nodeId);
      setOpenId(focus.nodeId);
    } else {
      setProblemsOpen(true);
    }
  }, [focus, choose, centre]);

  // A step that was removed can't stay chosen or open.
  useEffect(() => {
    const ids = new Set(graph.nodes.map((n) => n.id));
    if (openId && !ids.has(openId)) setOpenId(null);
    setSelected((cur) => ([...cur].every((id) => ids.has(id)) ? cur : new Set([...cur].filter((id) => ids.has(id)))));
  }, [graph, openId]);
  // Nothing opens while a preview is shown.
  useEffect(() => { if (preview) { setOpenId(null); setCreator(null); } }, [preview]);

  const problems = useMemo(() => check?.problems ?? [], [check]);
  const remove = useCallback((ids: string[]) => emit(removeSteps(graphRef.current, ids)), [emit]);
  const open = useCallback((id: string) => { if (!preview) setOpenId(id); }, [preview]);
  const ends = useMemo(() => new Set(shown.nodes.filter((n) => !shown.edges.some((e) => e.source === n.id)).map((n) => n.id)), [shown]);

  const ctx = useMemo<StepContext>(() => ({
    nodeTypes,
    status: (id) => check?.nodes[id] ?? null,
    problems: (id) => problems.filter((p) => p.node_id === id),
    checking: check === null,
    locked,
    preview: mark,
    isEnd: (id) => ends.has(id),
    onOpen: open,
    onDelete: (id) => remove([id]),
    onAddAfter: (id) => setCreator({ after: id }),
  }), [nodeTypes, check, problems, locked, mark, ends, open, remove]);

  const onNodesChange = useCallback((changes: NodeChangeset<RfNode>) => {
    setRfNodes((prev) => changes.applyTo(prev));
    const sel = changes.getByType("select");
    if (sel.length) {
      setSelected((cur) => {
        const next = new Set(cur);
        for (const c of sel) { if (c.selected) next.add(c.id); else next.delete(c.id); }
        return next;
      });
    }
    // A step let go after dragging, or moved with the arrow keys: keep where it is now.
    const moved: Record<string, { x: number; y: number }> = {};
    for (const c of changes.getByType("position")) if (c.position && !c.dragging) moved[c.id] = c.position;
    if (Object.keys(moved).length) emit(movedTo(graphRef.current, moved));
  }, [emit]);

  const onEdgesChange = useCallback((changes: EdgeChangeset<Edge>) => {
    setRfEdges((prev) => changes.applyTo(prev));
  }, []);

  const onDelete = useCallback(({ nodes, edges }: { nodes: RfNode[]; edges: Edge[] }) => {
    emit(removeEdges(removeSteps(graphRef.current, nodes.map((n) => n.id)), edges.map((e) => e.id)));
  }, [emit]);

  const onConnect = useCallback((c: Connection) => {
    const next = connect(graphRef.current, c.source, c.target);
    if (next !== graphRef.current) emit(next);
  }, [emit]);

  const add = (type: NodeTypeId) => {
    const { graph: next, id } = insertAfter(graphRef.current, type, nodeTypes, creator?.after ?? null);
    emit(next);
    setCreator(null);
    choose(id);
  };
  const fix = (p: Problem) => { if (p.fix) emit(applyFix(graphRef.current, p.node_id, p.fix, nodeTypes)); };
  const tidy = () => { emit(tidyUp(graphRef.current, nodeTypes)); setTimeout(() => fit(), 60); };

  const onKeyDown = (e: React.KeyboardEvent) => {
    const el = e.target as HTMLElement;
    if (el.closest("input, textarea, select, [contenteditable=true], [role=dialog]")) return;
    const ids = [...selected];
    const onNode = el.closest<HTMLElement>(".react-flow__node");
    if (e.key === "Enter" && !preview) {
      const id = onNode?.dataset.id ?? (ids.length === 1 ? ids[0] : null);
      if (id) { e.preventDefault(); setOpenId(id); }
    } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a") {
      e.preventDefault();
      setSelected(new Set(graphRef.current.nodes.map((n) => n.id)));
    } else if (e.key.startsWith("Arrow") && !locked && ids.length && !onNode) {
      // A focused step is moved by the canvas itself; otherwise nudge the chosen steps here.
      e.preventDefault();
      const step = e.shiftKey ? NUDGE * 4 : NUDGE;
      const [dx, dy] = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[e.key] ?? [0, 0];
      const moved: Record<string, { x: number; y: number }> = {};
      for (const n of graphRef.current.nodes) if (selected.has(n.id)) moved[n.id] = { x: n.position.x + dx, y: n.position.y + dy };
      emit(movedTo(graphRef.current, moved));
    }
  };

  const neighbour = (id: string): Neighbour | null => {
    const n = graph.nodes.find((x) => x.id === id);
    const nt = n && nodeTypes.find((x) => x.type === n.type);
    return n && nt ? { id, label: t(nt.label), icon: nt.icon, category: nt.category, summary: check?.nodes[id]?.summary ?? null } : null;
  };
  const openNode = graph.nodes.find((n) => n.id === openId) ?? null;
  const details = openNode && (
    <StepDetails key={openNode.id} node={openNode} nodeType={nodeTypes.find((n) => n.type === openNode.type)}
      status={check?.nodes[openNode.id] ?? null} problems={problems.filter((p) => p.node_id === openNode.id)}
      checking={check === null} readOnly={readOnly} fullScreen={narrow}
      incoming={graph.edges.filter((e) => e.target === openNode.id).map((e) => neighbour(e.source)).filter((x): x is Neighbour => !!x)}
      outgoing={graph.edges.filter((e) => e.source === openNode.id).map((e) => neighbour(e.target)).filter((x): x is Neighbour => !!x)}
      steppedDown={check?.decision?.stepped_down ?? []}
      onConfig={(patch) => emit(setConfig(graphRef.current, openNode.id, patch))}
      onRemove={() => { remove([openNode.id]); setOpenId(null); }}
      onFix={fix} onClose={() => setOpenId(null)} />
  );
  const afterNode = creator?.after ? graph.nodes.find((n) => n.id === creator.after) : null;
  const nodeCreator = creator && (
    <NodeCreator nodeTypes={nodeTypes} graph={graph} afterLabel={afterNode ? label(afterNode.type) : null}
      onPick={add} onClose={() => setCreator(null)} fullScreen={narrow} />
  );
  const pill = (
    <ProblemsPill check={check} open={problemsOpen} onOpenChange={setProblemsOpen} readOnly={locked} onFix={fix}
      onShow={(id) => { choose(id); centre(id); if (narrow) setOpenId(id); setProblemsOpen(false); }}
      stepName={(id) => { const n = graph.nodes.find((x) => x.id === id); return n ? label(n.type) : null; }} />
  );

  if (narrow) {
    const ordered = chainOrder(shown);
    return (
      <StepCtx.Provider value={ctx}>
        <div className="flex w-full flex-col gap-4 px-4 py-4">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-[11px] font-bold tracking-widest text-neutral-500 uppercase">{t("Steps")}</h2>
            {!locked && (
              <Button variant="primary" size="sm" onClick={() => setCreator({ after: null })}><IconPlus aria-hidden />{t("Add a step")}</Button>
            )}
          </div>
          <div className="flex justify-center">{pill}</div>
          <ol aria-label={t("Steps")} className="flex flex-col items-center gap-0">
            {ordered.map((n, i) => (
              <li key={n.id} className="flex flex-col items-center" data-preview={mark(n.id) ?? undefined}>
                {i > 0 && <span aria-hidden className="h-5 w-0.5 bg-brand-400" />}
                <button type="button" data-id={n.id} aria-label={label(n.type)} aria-pressed={selected.has(n.id)}
                  onClick={() => { choose(n.id); open(n.id); }} className="rounded-2xl">
                  <StepCard id={n.id} type={n.type} selected={selected.has(n.id)}
                    className={cn("w-[min(340px,88vw)]", mark(n.id) === "added" && "border-dashed border-brand-500 bg-brand-50",
                      mark(n.id) === "changed" && "border-accent-400 ring-4 ring-accent-400/25", mark(n.id) === "removed" && "opacity-45")} />
                </button>
              </li>
            ))}
          </ol>
        </div>
        <AnimatePresence>{details}</AnimatePresence>
        <AnimatePresence>{nodeCreator}</AnimatePresence>
      </StepCtx.Provider>
    );
  }

  return (
    <StepCtx.Provider value={ctx}>
      <div className="relative h-full w-full overflow-hidden outline-none" aria-label={t("Project canvas")} role="group" onKeyDown={onKeyDown}>
        <ReactFlow<RfNode, Edge>
          nodes={rfNodes} edges={rfEdges} nodeTypes={NODE_TYPES}
          onNodesChange={onNodesChange} onEdgesChange={onEdgesChange} onConnect={onConnect} onDelete={onDelete}
          onNodeClick={(e, n) => { if (!(e.shiftKey || e.metaKey || e.ctrlKey)) choose(n.id); }}
          onNodeDoubleClick={(_, n) => open(n.id)}
          onPaneClick={() => { setCreator(null); setSelected(new Set()); }}
          defaultEdgeOptions={EDGE_OPTIONS} connectionLineStyle={{ stroke: BRAND, strokeWidth: 2 }}
          deleteKeyCode={locked ? null : ["Backspace", "Delete"]}
          nodesDraggable={!locked} nodesConnectable={!locked} edgesFocusable={!locked}
          zoomOnDoubleClick={false}
          fitView fitViewOptions={FIT} minZoom={0.3} maxZoom={1.5}
          forceColorMode="light"
          className="bg-[#f3f7fc]"
        >
          <Background id="dots" variant={BackgroundVariant.Dots} gap={24} size={1.6} color="#9db3d4" bgColor="#f3f7fc" />
          <Background id="grid" variant={BackgroundVariant.Lines} gap={120} lineWidth={1} color="rgb(27 116 194 / 0.07)" />
          {!locked && (
            <Panel position="top-right">
              <button type="button" aria-label={t("Add a step")} title={t("Add a step")} onClick={() => setCreator({ after: null })}
                className="grid size-11 place-items-center rounded-xl border border-neutral-200 bg-white text-neutral-700 shadow-md shadow-brand-900/10 transition hover:border-brand-400 hover:text-brand-600">
                <IconPlus className="size-5" aria-hidden />
              </button>
            </Panel>
          )}
          <Panel position="bottom-center">{pill}</Panel>
          <Panel position="bottom-left">
            <div role="toolbar" aria-label={t("Zoom")} className="flex items-center gap-1 rounded-xl border border-neutral-200 bg-white p-1 shadow-md shadow-brand-900/10">
              <ControlButton label={t("Zoom in")} onClick={() => void rf.zoomIn({ duration: 200 })}><IconPlus /></ControlButton>
              <ControlButton label={t("Zoom out")} onClick={() => void rf.zoomOut({ duration: 200 })}><IconMinus /></ControlButton>
              <ControlButton label={t("Fit to view")} onClick={() => fit()}><IconFocusCentered /></ControlButton>
              {!locked && (
                <>
                  <span aria-hidden className="mx-0.5 h-5 w-px bg-neutral-200" />
                  <button type="button" onClick={tidy} title={t("Line the steps up in order")}
                    className="inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs font-semibold text-neutral-700 hover:bg-neutral-100 [&_svg]:size-4">
                    <IconLayoutDistributeVertical aria-hidden />{t("Tidy up")}
                  </button>
                </>
              )}
            </div>
          </Panel>
        </ReactFlow>
        <AnimatePresence>{nodeCreator}</AnimatePresence>
        <AnimatePresence>{details}</AnimatePresence>
      </div>
    </StepCtx.Provider>
  );
}

function ControlButton({ label, onClick, children }: { label: string; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" aria-label={label} title={label} onClick={onClick}
      className="grid size-8 place-items-center rounded-lg text-neutral-600 transition-colors hover:bg-neutral-100 hover:text-neutral-900 [&_svg]:size-[18px]">
      {children}
    </button>
  );
}
