"use client";

// One project: its name, the canvas, the price and Start. Every edit is saved by itself a moment later (PUT) and
// the unsaved graph is checked again (POST check) so the price follows what is on screen. Only the newest check
// counts: answers to older ones are dropped. Unsaved edits are sent when the tab closes or the page is left.

import { IconAlertCircle } from "@tabler/icons-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { WorkflowEditor } from "@/components/canvas/workflow-editor";
import { Card, Spinner } from "@/components/kit";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { RunSummary } from "@/lib/runs-types";
import type { CheckResult, Graph, NodeType, Problem, WorkflowOut } from "@/lib/workflow-types";
import { canStart, CostBar } from "./cost-bar";
import { ProjectHeader, type SaveState } from "./project-header";
import { StartDialog } from "./start-dialog";

const errorText = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message : fallback);

export function ProjectView({ id, saveDelayMs = 800, checkDelayMs = 600 }: {
  id: string; saveDelayMs?: number; checkDelayMs?: number;
}) {
  const { t } = useI18n();
  const router = useRouter();
  const [project, setProject] = useState<WorkflowOut | null>(null);
  const [nodeTypes, setNodeTypes] = useState<NodeType[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [graph, setGraph] = useState<Graph | null>(null);
  const [name, setName] = useState("");
  const [save, setSave] = useState<SaveState>("saved");
  const [check, setCheck] = useState<CheckResult | null>(null);
  const [checking, setChecking] = useState(false);
  const [checkError, setCheckError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const [focus, setFocus] = useState<{ nodeId: string | null } | null>(null);

  // The newest edit, whether it still needs saving, the timers, and counters that tell a stale answer apart.
  const latest = useRef<{ graph: Graph | null; name: string }>({ graph: null, name: "" });
  const savedName = useRef("");
  const dirty = useRef(false);
  const saveTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const checkTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const checkSeq = useRef(0);
  const saveChain = useRef<Promise<void>>(Promise.resolve());
  const alive = useRef(true);
  const editorBox = useRef<HTMLDivElement>(null);

  const body = useCallback(() => {
    const trimmed = latest.current.name.trim();
    return JSON.stringify({ name: trimmed || savedName.current, graph: latest.current.graph });
  }, []);

  /** Check this graph; an answer counts only if no newer check or edit came after it. */
  const runCheck = useCallback(async (g: Graph | null) => {
    clearTimeout(checkTimer.current);
    const seq = ++checkSeq.current;
    setChecking(true);
    setCheckError(null);
    try {
      const result = await api<CheckResult>(`/api/workflows/${id}/check`, { method: "POST", body: JSON.stringify({ graph: g }) });
      if (!alive.current || seq !== checkSeq.current) return;
      setCheck(result);
      setChecking(false);
    } catch (e) {
      if (!alive.current || seq !== checkSeq.current) return;
      setCheckError(errorText(e, "Couldn't check the price right now"));
      setChecking(false);
    }
  }, [id]);

  /** Save the newest edit if it isn't saved yet. Saves run one after another, so the server gets them in order. */
  const saveNow = useCallback((): Promise<void> => {
    clearTimeout(saveTimer.current);
    saveChain.current = saveChain.current.then(async () => {
      if (!dirty.current) return;
      dirty.current = false;
      try {
        const out = await api<WorkflowOut>(`/api/workflows/${id}`, { method: "PUT", body: body() });
        savedName.current = out?.name ?? savedName.current;
        if (alive.current && !dirty.current) setSave("saved");
      } catch {
        dirty.current = true;
        if (alive.current) setSave("error");
      }
    });
    return saveChain.current;
  }, [id, body]);

  /** Leaving: send what is unsaved in a request that outlives the page. */
  const flushOnLeave = useCallback(() => {
    clearTimeout(saveTimer.current);
    if (!dirty.current || !latest.current.graph) return;
    dirty.current = false;
    void api(`/api/workflows/${id}`, { method: "PUT", body: body(), keepalive: true }).catch(() => {});
  }, [id, body]);

  useEffect(() => {
    alive.current = true;
    (async () => {
      try {
        const [wf, types] = await Promise.all([
          api<WorkflowOut>(`/api/workflows/${id}`),
          api<NodeType[]>("/api/node-types"),
        ]);
        if (!alive.current) return;
        latest.current = { graph: wf.graph, name: wf.name };
        savedName.current = wf.name;
        setProject(wf);
        setNodeTypes(types);
        setGraph(wf.graph);
        setName(wf.name);
        void runCheck(wf.graph);
      } catch (e) {
        if (alive.current) setLoadError(errorText(e, "This project could not be opened."));
      }
    })();
    addEventListener("beforeunload", flushOnLeave);
    return () => {
      removeEventListener("beforeunload", flushOnLeave);
      flushOnLeave();
      clearTimeout(checkTimer.current);
      alive.current = false;
    };
  }, [id, runCheck, flushOnLeave]);

  const scheduleSave = () => {
    dirty.current = true;
    setSave("saving");
    clearTimeout(saveTimer.current);
    saveTimer.current = setTimeout(() => void saveNow(), saveDelayMs);
  };

  const onGraph = (g: Graph) => {
    latest.current = { ...latest.current, graph: g };
    setGraph(g);
    scheduleSave();
    // The price on screen is now for an older graph: drop any answer still on its way and check again shortly.
    checkSeq.current++;
    setChecking(true);
    setCheckError(null);
    clearTimeout(checkTimer.current);
    checkTimer.current = setTimeout(() => void runCheck(g), checkDelayMs);
  };

  const onName = (n: string) => {
    latest.current = { ...latest.current, name: n };
    setName(n);
    scheduleSave();
  };

  /** "Fix N things": open the step with the first problem (or the list, for a missing step) and bring it into view. */
  const showProblem = (p: Problem) => {
    setFocus({ nodeId: p.node_id });
    requestAnimationFrame(() => {
      const box = editorBox.current;
      const el = (p.node_id && box?.querySelector<HTMLElement>(`[data-id="${CSS.escape(p.node_id)}"]`)) || box;
      el?.scrollIntoView?.({ behavior: "smooth", block: "center" });
      el?.focus?.({ preventScroll: true });
    });
  };

  const start = async () => {
    const seen = check?.estimate?.usd_high;
    if (seen == null) return;
    setStarting(true);
    setStartError(null);
    await saveNow();
    if (dirty.current) {
      setStartError(t("Couldn't save your changes. Please try again."));
      setStarting(false);
      return;
    }
    try {
      const run = await api<RunSummary>(`/api/workflows/${id}/start`, { method: "POST", body: JSON.stringify({ seen_usd_high: seen }) });
      router.push(`/runs/${run.id}`);
    } catch (e) {
      setStartError(errorText(e, "Something went wrong. Please try again."));
      setStarting(false);
      // The price changed since it was shown (or something else moved): show the newest one before trying again.
      if (e instanceof ApiError && e.status === 409) void runCheck(latest.current.graph);
    }
  };

  if (loadError) {
    return (
      <Card glow={false}>
        <p role="alert" className="flex items-center gap-2 text-sm text-red-600"><IconAlertCircle size={16} />{t(loadError)}</p>
      </Card>
    );
  }
  if (!project || !graph || !nodeTypes) {
    return <div className="flex justify-center py-16 text-brand-600"><Spinner /></div>;
  }

  const ready = canStart({ check, checking, error: checkError });
  return (
    <div className="flex flex-col gap-4">
      <ProjectHeader name={name} onName={onName} template={project.template_id} save={save} onRetrySave={() => void saveNow()} />
      <div ref={editorBox} tabIndex={-1} className="min-h-[60vh] overflow-hidden rounded-2xl border border-neutral-200 bg-white shadow-sm outline-none">
        <WorkflowEditor graph={graph} nodeTypes={nodeTypes} check={check} onChange={onGraph} focus={focus} />
      </div>
      <CostBar check={check} checking={checking} error={checkError} onRetry={() => void runCheck(latest.current.graph)}
        onStart={() => { setStartError(null); setConfirm(true); }} onShowProblem={showProblem} />
      <StartDialog open={confirm} onClose={() => setConfirm(false)} estimate={check?.estimate ?? null}
        ready={ready} graph={graph} nodeTypes={nodeTypes}
        starting={starting} error={startError} onConfirm={() => void start()} />
    </div>
  );
}
