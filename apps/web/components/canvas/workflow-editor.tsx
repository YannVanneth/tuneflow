"use client";
// The project canvas: friendly steps joined by lines on blueprint paper (@xyflow/react), "Add a step", the settings
// of the chosen step on the right, and what needs fixing. On narrow screens the steps become a list.
// The project page (Task 5) renders this and owns loading, saving, checking and starting: every edit here is sent
// up through `onChange` as a whole new graph, and the editor never talks to the projects API itself.

import "@xyflow/react/dist/style.css";
import { IconCircleCheck, IconPointer } from "@tabler/icons-react";
import {
  Background, BackgroundVariant, Controls, MarkerType, Panel, ReactFlow,
  type Connection, type Edge, type EdgeChangeset, type NodeChangeset,
} from "@xyflow/react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { CheckResult, Graph, NodeType, NodeTypeId, Problem } from "@/lib/workflow-types";
import { applyFix, chainOrder, connect, insertStep, movedTo, removeEdges, removeSteps, setConfig } from "./graph-ops";
import { Inspector } from "./inspector";
import { Palette } from "./palette";
import { ProblemList } from "./problem-list";
import { StepCard, StepCtx, StepNode, type StepContext, type StepNodeType } from "./step-node";

export interface WorkflowEditorProps {
  graph: Graph;
  nodeTypes: NodeType[];
  /** The latest check of this graph; null while the first check is loading. */
  check: CheckResult | null;
  /** Every edit (move, connect, add, delete, change a field, "Fix it for me") calls this with the new graph. */
  onChange: (graph: Graph) => void;
  readOnly?: boolean;
  /** Open this step's settings, e.g. from the cost bar's "Fix N things"; nodeId null shows the list of things to
   * fix. Pass a new object each time, so asking for the same step again opens it again. */
  focus?: { nodeId: string | null } | null;
}

const NODE_TYPES = { step: StepNode };
const BRAND = "#2f93e0";
const EDGE_OPTIONS = {
  style: { stroke: BRAND, strokeWidth: 2 },
  markerEnd: { type: MarkerType.ArrowClosed, color: BRAND, width: 18, height: 18 },
};
const NARROW = "(max-width: 767px)";

/** True on screens under 768 px wide (never during server rendering, or where matchMedia is missing). */
function useNarrow(): boolean {
  return useSyncExternalStore(
    (cb) => {
      if (typeof window === "undefined" || !window.matchMedia) return () => {};
      const m = window.matchMedia(NARROW);
      m.addEventListener?.("change", cb);
      return () => m.removeEventListener?.("change", cb);
    },
    () => (typeof window !== "undefined" && !!window.matchMedia && window.matchMedia(NARROW).matches),
    () => false,
  );
}

type RfNode = StepNodeType;

function toRfNodes(graph: Graph, prev: RfNode[], selectedId: string | null, readOnly: boolean, label: (type: string) => string): RfNode[] {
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
      selected: n.id === selectedId,
      deletable: !readOnly,
      ariaRole: "button",
      ariaLabel: label(n.type),
    } satisfies RfNode;
  });
}

function toRfEdges(graph: Graph, prev: Edge[]): Edge[] {
  const selected = new Set(prev.filter((e) => e.selected).map((e) => e.id));
  return graph.edges.map((e) => ({ id: e.id, source: e.source, target: e.target, selected: selected.has(e.id) }));
}

export function WorkflowEditor({ graph, nodeTypes, check, onChange, readOnly = false, focus = null }: WorkflowEditorProps) {
  const { t } = useI18n();
  const still = useReducedMotion();
  const narrow = useNarrow();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const label = useCallback((type: string) => t(nodeTypes.find((n) => n.type === type)?.label ?? type), [nodeTypes, t]);

  // The latest graph, so handlers that xyflow keeps hold of never edit an old copy.
  const graphRef = useRef(graph);
  graphRef.current = graph;
  const emit = useCallback((g: Graph) => { if (!readOnly) onChange(g); }, [onChange, readOnly]);

  const [rfNodes, setRfNodes] = useState<RfNode[]>(() => toRfNodes(graph, [], null, readOnly, label));
  const [rfEdges, setRfEdges] = useState<Edge[]>(() => toRfEdges(graph, []));
  useEffect(() => {
    setRfNodes((prev) => toRfNodes(graph, prev, selectedId, readOnly, label));
  }, [graph, selectedId, readOnly, label]);
  useEffect(() => { setRfEdges((prev) => toRfEdges(graph, prev)); }, [graph]);

  // Asked from outside to open a step (the cost bar's "Fix N things").
  useEffect(() => {
    if (!focus) return;
    setSelectedId(graphRef.current.nodes.some((n) => n.id === focus.nodeId) ? focus.nodeId : null);
  }, [focus]);

  // A step that was removed can't stay selected.
  useEffect(() => {
    if (selectedId && !graph.nodes.some((n) => n.id === selectedId)) setSelectedId(null);
  }, [graph, selectedId]);

  const problems = useMemo(() => check?.problems ?? [], [check]);
  const ctx = useMemo<StepContext>(() => ({
    nodeTypes,
    status: (id) => check?.nodes[id] ?? null,
    problems: (id) => problems.filter((p) => p.node_id === id),
    checking: check === null,
  }), [nodeTypes, check, problems]);

  const onNodesChange = useCallback((changes: NodeChangeset<RfNode>) => {
    setRfNodes((prev) => changes.applyTo(prev));
    for (const c of changes.getByType("select")) {
      if (c.selected) setSelectedId(c.id);
      else setSelectedId((cur) => (cur === c.id && !changes.getByType("select").some((s) => s.selected) ? null : cur));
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
    const { graph: next, id } = insertStep(graphRef.current, type, nodeTypes);
    emit(next);
    setSelectedId(id);
  };
  const fix = (p: Problem) => { if (p.fix) emit(applyFix(graphRef.current, p.node_id, p.fix, nodeTypes)); };

  const selected = graph.nodes.find((n) => n.id === selectedId) ?? null;
  // On a narrow screen the settings sit under the list: bring them into view when a step is tapped.
  const settingsBox = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (narrow && selectedId) settingsBox.current?.scrollIntoView?.({ behavior: still ? "auto" : "smooth", block: "start" });
  }, [narrow, selectedId, still]);
  const ordered = useMemo(() => chainOrder(graph), [graph]);

  const inspector = selected ? (
    <Inspector key={selected.id} node={selected} nodeType={nodeTypes.find((n) => n.type === selected.type)}
      status={check?.nodes[selected.id] ?? null} problems={problems.filter((p) => p.node_id === selected.id)}
      checking={check === null} readOnly={readOnly}
      onConfig={(patch) => emit(setConfig(graphRef.current, selected.id, patch))}
      onRemove={() => { emit(removeSteps(graphRef.current, [selected.id])); setSelectedId(null); }}
      onFix={fix} onClose={() => setSelectedId(null)} />
  ) : (
    <Overview problems={problems} check={check} readOnly={readOnly} onFix={fix} onOpen={setSelectedId}
      stepName={(id) => { const n = graph.nodes.find((x) => x.id === id); return n ? label(n.type) : null; }} />
  );

  if (narrow) {
    return (
      <StepCtx.Provider value={ctx}>
        <div className="flex w-full flex-col gap-4">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-[11px] font-bold tracking-widest text-neutral-500 uppercase">{t("Steps")}</h2>
            {!readOnly && <Palette nodeTypes={nodeTypes} graph={graph} onAdd={add} align="end" />}
          </div>
          {check === null && <Checking />}
          <ol aria-label={t("Steps")} className="flex flex-col items-center gap-0">
            {ordered.map((n, i) => (
              <li key={n.id} className="flex flex-col items-center">
                {i > 0 && <span aria-hidden className="h-5 w-0.5 bg-brand-400" />}
                <button type="button" data-id={n.id} aria-label={label(n.type)} aria-pressed={n.id === selectedId}
                  onClick={() => setSelectedId((cur) => (cur === n.id ? null : n.id))} className="rounded-2xl">
                  <StepCard id={n.id} type={n.type} selected={n.id === selectedId} className="w-[min(320px,85vw)]" />
                </button>
              </li>
            ))}
          </ol>
          <div ref={settingsBox} className="scroll-mt-4 rounded-2xl border border-neutral-200 bg-white shadow-sm">{inspector}</div>
        </div>
      </StepCtx.Provider>
    );
  }

  return (
    <StepCtx.Provider value={ctx}>
      <div className="flex h-full min-h-[560px] w-full overflow-hidden rounded-2xl border border-neutral-200 bg-white shadow-sm">
        <div className="relative min-w-0 flex-1" aria-label={t("Project canvas")} role="group">
          <ReactFlow<RfNode, Edge>
            nodes={rfNodes} edges={rfEdges} nodeTypes={NODE_TYPES}
            onNodesChange={onNodesChange} onEdgesChange={onEdgesChange} onConnect={onConnect} onDelete={onDelete}
            onNodeClick={(_, n) => setSelectedId(n.id)}
            defaultEdgeOptions={EDGE_OPTIONS} connectionLineStyle={{ stroke: BRAND, strokeWidth: 2 }}
            deleteKeyCode={readOnly ? null : ["Backspace", "Delete"]}
            nodesDraggable={!readOnly} nodesConnectable={!readOnly} edgesFocusable={!readOnly}
            fitView fitViewOptions={{ padding: 0.15, maxZoom: 1 }} minZoom={0.3} maxZoom={1.5}
            forceColorMode="light"
            className="bg-[#f3f7fc]"
          >
            <Background id="dots" variant={BackgroundVariant.Dots} gap={24} size={1.6} color="#9db3d4" bgColor="#f3f7fc" />
            <Background id="grid" variant={BackgroundVariant.Lines} gap={120} lineWidth={1} color="rgb(27 116 194 / 0.07)" />
            {!readOnly && (
              <Panel position="top-left">
                <Palette nodeTypes={nodeTypes} graph={graph} onAdd={add} />
              </Panel>
            )}
            <Panel position="top-center">
              <AnimatePresence>
                {check === null && (
                  <motion.div initial={still ? false : { opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
                    <Checking />
                  </motion.div>
                )}
              </AnimatePresence>
            </Panel>
            <Controls position="bottom-left" showInteractive={false} aria-label={t("Zoom")} />
          </ReactFlow>
        </div>
        <aside className="flex w-[340px] shrink-0 flex-col border-l border-neutral-200 bg-white">{inspector}</aside>
      </div>
    </StepCtx.Provider>
  );
}

function Checking() {
  const { t } = useI18n();
  return (
    <span role="status" className="inline-flex items-center gap-2 rounded-full border border-neutral-200 bg-white/90 px-3 py-1 text-xs font-semibold text-neutral-600 shadow-sm backdrop-blur">
      <span className="size-2 animate-shimmer rounded-full bg-sky-500" aria-hidden />
      {t("Working out the details…")}
    </span>
  );
}

/** The side panel while no step is chosen: what needs fixing, or that all is well, and how to change a step. */
function Overview({ problems, check, readOnly, onFix, onOpen, stepName }: {
  problems: Problem[]; check: CheckResult | null; readOnly: boolean; onFix: (p: Problem) => void;
  onOpen: (id: string) => void; stepName: (id: string) => string | null;
}) {
  const { t, num } = useI18n();
  return (
    <section aria-label={t("Things to fix")} className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-4 py-4">
      {problems.length > 0 ? (
        <>
          <div className="flex flex-col gap-0.5">
            <h2 className="text-base font-semibold text-neutral-900">
              {problems.length === 1 ? t("1 thing to fix") : t("{n} things to fix", { n: num(problems.length) })}
            </h2>
            <p className="text-xs text-neutral-500">{t("Fix these before you start. Most can be fixed for you.")}</p>
          </div>
          <ProblemList problems={problems} onFix={onFix} onOpen={onOpen} stepName={stepName} readOnly={readOnly} />
        </>
      ) : check ? (
        <div className="flex items-start gap-3 rounded-xl border border-emerald-200 bg-emerald-50/70 px-3 py-3">
          <IconCircleCheck className="size-5 shrink-0 text-emerald-600" aria-hidden />
          <div className="flex flex-col gap-0.5">
            <span className="text-sm font-semibold text-emerald-800">{t("Everything is ready")}</span>
            <span className="text-xs text-emerald-800/80">{t("Every step is set up. Auto took care of the rest.")}</span>
          </div>
        </div>
      ) : null}
      <div className={cn("flex items-start gap-3 rounded-xl border border-dashed border-neutral-300 px-3 py-3")}>
        <IconPointer className="size-5 shrink-0 text-brand-600" aria-hidden />
        <p className="text-[13px] leading-relaxed text-neutral-600">
          {readOnly ? t("Click a step to see how it is set up.") : t("Click a step to change it. Drag from the dot on its right to connect it to the next step.")}
        </p>
      </div>
    </section>
  );
}
