"use client";

// "Check your examples": a calm, spreadsheet-like table of the examples the AI wrote. People read them, fix a word,
// thumb them up or down, keep some aside as test questions, delete the bad ones (with Undo), ask for more like a
// good one, and finally turn them into a training file. Everything saves as it happens; j/k/e/Delete work too.
// For a project (?project=<id>) "Use these examples to train" goes back to it with the file filled in; otherwise
// "Use in a new project" makes a project from the same goal with the file filled in. On a phone the number column
// hides and each row's buttons sit under its conversation.

import { IconArrowLeft, IconChevronLeft, IconChevronRight, IconInfoCircle, IconKeyboard, IconListCheck, IconSparkles } from "@tabler/icons-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Button, Card, EmptyState, IconButton, Kbd, PAGE, PageHeader, Popover, Spinner, useToast } from "@/components/kit";
import { api, ApiError } from "@/lib/api";
import type { BuildOut, ExampleFilter, ExampleOut, ExamplePage, ExamplePatch, Message } from "@/lib/builds-types";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { DatasetOut } from "@/lib/runs-types";
import type { WorkflowOut } from "@/lib/workflow-types";
import { ExampleRow } from "./example-row";
import { FILTERS, MIN_EXAMPLES, MORE_N, moreCost, PAGE_SIZE, UNDO_MS } from "./labels";

type Pending = { timer: ReturnType<typeof setTimeout>; example: ExampleOut; index: number };

const flagged = (e: ExampleOut) => (e.issues.length > 0 ? 1 : 0);
const isTyping = (el: EventTarget | null) =>
  el instanceof HTMLElement && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName));

function Shortcuts() {
  const { t } = useI18n();
  const anchor = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key === "?" && !isTyping(e.target)) setOpen((o) => !o);
    };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, []);
  const rows: [React.ReactNode, string][] = [
    [<><Kbd>j</Kbd> <Kbd>k</Kbd></>, "Next / previous example"],
    [<><Kbd>e</Kbd> <span className="text-neutral-400">/</span> <Kbd>Enter</Kbd></>, "Edit the example"],
    [<Kbd>Delete</Kbd>, "Delete the example"],
    [<><Kbd>Ctrl</Kbd> <Kbd>Enter</Kbd></>, "Save your changes"],
    [<Kbd>Esc</Kbd>, "Stop editing"],
    [<Kbd>?</Kbd>, "Show these shortcuts"],
  ];
  return (
    <>
      <IconButton ref={anchor} label={t("Keyboard shortcuts")} active={open} onClick={() => setOpen((o) => !o)}><IconKeyboard /></IconButton>
      <Popover anchor={anchor} open={open} onClose={() => setOpen(false)} className="w-72 p-4">
        <p className="mb-3 text-[11px] font-bold tracking-widest text-neutral-500 uppercase">{t("Keyboard shortcuts")}</p>
        <dl className="grid grid-cols-[auto_1fr] items-center gap-x-4 gap-y-2.5 text-[13px]">
          {rows.map(([keys, what]) => (
            <div key={what} className="contents">
              <dt className="flex items-center gap-1 whitespace-nowrap">{keys}</dt>
              <dd className="text-neutral-600">{t(what)}</dd>
            </div>
          ))}
        </dl>
      </Popover>
    </>
  );
}

/** The project's graph with this training file in its "Your training data" step. */
export function withDataset(wf: WorkflowOut, datasetId: string): WorkflowOut["graph"] {
  return {
    ...wf.graph,
    nodes: wf.graph.nodes.map((n) => (n.type === "data" ? { ...n, config: { ...n.config, dataset_id: datasetId } } : n)),
  };
}

export function ReviewView({ id, project }: { id: string; project?: string | null }) {
  const { t, num } = useI18n();
  const { toast } = useToast();
  const router = useRouter();
  const base = `/api/builds/${id}`;

  const [build, setBuild] = useState<BuildOut | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [filter, setFilter] = useState<ExampleFilter>("all");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<ExamplePage | null>(null);
  const [loading, setLoading] = useState(true);
  const [active, setActive] = useState<number | null>(null);
  const [editing, setEditing] = useState<number | null>(null);
  const [fresh, setFresh] = useState<Set<number>>(() => new Set());
  const [exporting, setExporting] = useState(false);
  const pending = useRef(new Map<number, Pending>());
  /** After a page loads, which row to select: the first (moving down) or the last (moving up). */
  const landAt = useRef<"first" | "last" | null>(null);

  const refreshBuild = useCallback(async () => {
    try { setBuild(await api<BuildOut>(base)); } catch (e) {
      setLoadError(e instanceof ApiError ? t(e.message) : t("This page could not be loaded. Please try again."));
    }
  }, [base, t]);
  useEffect(() => { void refreshBuild(); }, [refreshBuild]);

  useEffect(() => {
    let live = true;
    setLoading(true);
    api<ExamplePage>(`${base}/examples?filter=${filter}&offset=${offset}&limit=${PAGE_SIZE}`)
      .then((p) => {
        if (!live) return;
        setPage({ items: p.items.filter((e) => !pending.current.has(e.id)), total: p.total });
        setEditing(null);
        setActive(landAt.current === "first" ? 0 : landAt.current === "last" ? Math.max(0, p.items.length - 1) : null);
        landAt.current = null;
      })
      .catch((e) => live && toast(e instanceof ApiError ? t(e.message) : t("The examples could not be loaded. Please try again."), "err"))
      .finally(() => live && setLoading(false));
    return () => { live = false; };
  }, [base, filter, offset, toast, t]);

  // Deleting waits a few seconds so it can be undone; anything still waiting is deleted now.
  const commitDelete = useCallback(async (eid: number) => {
    const p = pending.current.get(eid);
    if (!p) return;
    clearTimeout(p.timer);
    pending.current.delete(eid);
    try {
      await api(`${base}/examples/${eid}`, { method: "DELETE" });
    } catch (e) {
      toast(e instanceof ApiError ? t(e.message) : t("That example could not be deleted. Please try again."), "err");
    }
  }, [base, toast, t]);
  const flushDeletes = useCallback(() => Promise.all([...pending.current.keys()].map(commitDelete)), [commitDelete]);
  useEffect(() => () => { void flushDeletes(); }, [flushDeletes]);

  const items = useMemo(() => page?.items ?? [], [page]);
  const total = page?.total ?? 0;

  const replace = (ex: ExampleOut) => setPage((p) => p && { ...p, items: p.items.map((x) => (x.id === ex.id ? ex : x)) });
  const bump = (d: Partial<Record<"n_examples" | "n_test" | "n_flagged", number>>) =>
    setBuild((b) => b && {
      ...b,
      n_examples: b.n_examples + (d.n_examples ?? 0),
      n_test: b.n_test + (d.n_test ?? 0),
      n_flagged: b.n_flagged + (d.n_flagged ?? 0),
    });

  const patch = async (ex: ExampleOut, body: ExamplePatch): Promise<ExampleOut | null> => {
    try {
      return await api<ExampleOut>(`${base}/examples/${ex.id}`, { method: "PATCH", body: JSON.stringify(body) });
    } catch (e) {
      toast(e instanceof ApiError ? t(e.message) : t("Your change could not be saved. Please try again."), "err");
      return null;
    }
  };

  const save = async (ex: ExampleOut, messages: Message[]) => {
    const out = await patch(ex, { messages });
    if (!out) return false;
    replace(out);
    bump({ n_flagged: flagged(out) - flagged(ex) });
    setEditing(null);
    return true;
  };

  const rate = async (ex: ExampleOut, rating: number) => {
    replace({ ...ex, rating });
    const out = await patch(ex, { rating });
    replace(out ?? ex);
  };

  const toggleTest = async (ex: ExampleOut) => {
    const is_test = !ex.is_test;
    replace({ ...ex, is_test });
    bump({ n_test: is_test ? 1 : -1 });
    const out = await patch(ex, { is_test });
    if (out) replace(out);
    else { replace(ex); bump({ n_test: is_test ? -1 : 1 }); }
  };

  const remove = (ex: ExampleOut) => {
    const index = items.findIndex((x) => x.id === ex.id);
    if (index < 0) return;
    setPage((p) => p && { items: p.items.filter((x) => x.id !== ex.id), total: p.total - 1 });
    bump({ n_examples: -1, n_test: ex.is_test ? -1 : 0, n_flagged: -flagged(ex) });
    if (editing === ex.id) setEditing(null);
    setActive((a) => (a == null ? a : Math.max(0, Math.min(a, items.length - 2))));
    const timer = setTimeout(() => void commitDelete(ex.id), UNDO_MS);
    pending.current.set(ex.id, { timer, example: ex, index });
    toast(t("Example deleted."), "info", {
      label: t("Undo"),
      run: () => {
        const p = pending.current.get(ex.id);
        if (!p) return;
        clearTimeout(p.timer);
        pending.current.delete(ex.id);
        setPage((pg) => {
          if (!pg) return pg;
          const next = [...pg.items];
          next.splice(Math.min(p.index, next.length), 0, p.example);
          return { items: next, total: pg.total + 1 };
        });
        bump({ n_examples: 1, n_test: ex.is_test ? 1 : 0, n_flagged: flagged(ex) });
      },
    });
  };

  const more = async (ex: ExampleOut) => {
    try {
      const made = await api<ExampleOut[]>(`${base}/examples/more`, { method: "POST", body: JSON.stringify({ example_id: ex.id, n: MORE_N }) });
      setPage((p) => {
        if (!p) return p;
        const at = p.items.findIndex((x) => x.id === ex.id) + 1;
        const next = [...p.items];
        next.splice(at, 0, ...made);
        return { items: next, total: p.total + made.length };
      });
      setFresh((f) => new Set([...f, ...made.map((m) => m.id)]));
      toast(made.length === 1 ? t("Added 1 new example below this one.") : t("Added {n} new examples below this one.", { n: num(made.length) }), "ok");
      void refreshBuild();
    } catch (e) {
      toast(e instanceof ApiError ? t(e.message) : t("New examples could not be made. Please try again."), "err");
    }
  };

  const nExamples = build?.n_examples ?? 0;
  const tooFew = build != null && nExamples < MIN_EXAMPLES;

  const exportAndTrain = async () => {
    setExporting(true);
    try {
      await flushDeletes();
      const ds = await api<DatasetOut>(`${base}/export`, { method: "POST" });
      if (project) {
        router.push(`/projects/${encodeURIComponent(project)}?dataset=${encodeURIComponent(ds.id)}`);
        return;
      }
      // No project yet: make one from the same goal, with this file in its data step, and open it.
      const wf = await api<WorkflowOut>("/api/workflows", {
        method: "POST", body: JSON.stringify({ name: build!.name, template_id: build!.goal }),
      });
      await api<WorkflowOut>(`/api/workflows/${encodeURIComponent(wf.id)}`, {
        method: "PUT", body: JSON.stringify({ graph: withDataset(wf, ds.id) }),
      });
      router.push(`/projects/${encodeURIComponent(wf.id)}`);
    } catch (e) {
      toast(e instanceof ApiError ? t(e.message) : t("The training file could not be made. Please try again."), "err");
      setExporting(false);
    }
  };

  const chooseFilter = (f: ExampleFilter) => {
    if (f === filter) return;
    setFilter(f);
    setOffset(0);
  };
  const canPrev = offset > 0;
  const canNext = offset + PAGE_SIZE < total + pending.current.size;

  // Keyboard: j/k move, e or Enter edits, Delete removes. Never while typing or while a dialog is open.
  const keys = useRef<(e: KeyboardEvent) => void>(() => {});
  keys.current = (e) => {
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || isTyping(e.target)) return;
    if (document.querySelector('[role="dialog"]')) return;
    if (e.key === "Enter" && e.target instanceof HTMLElement && e.target.closest("button, a")) return;
    const last = items.length - 1;
    if (e.key === "j") {
      e.preventDefault();
      if (active == null) setActive(0);
      else if (active < last) setActive(active + 1);
      else if (canNext && !loading) { landAt.current = "first"; setOffset(offset + PAGE_SIZE); }
      setEditing(null);
    } else if (e.key === "k") {
      e.preventDefault();
      if (active == null) setActive(0);
      else if (active > 0) setActive(active - 1);
      else if (canPrev && !loading) { landAt.current = "last"; setOffset(Math.max(0, offset - PAGE_SIZE)); }
      setEditing(null);
    } else if ((e.key === "e" || e.key === "Enter") && active != null && items[active]) {
      e.preventDefault();
      setEditing(items[active].id);
    } else if ((e.key === "Delete" || e.key === "Backspace") && active != null && items[active]) {
      e.preventDefault();
      remove(items[active]);
    } else if (e.key === "Escape") {
      setActive(null);
    }
  };
  useEffect(() => {
    const on = (e: KeyboardEvent) => keys.current(e);
    document.addEventListener("keydown", on);
    return () => document.removeEventListener("keydown", on);
  }, []);

  if (loadError) {
    return (
      <div className={PAGE.list}>
        <p role="alert" className="text-sm text-red-600">{loadError}</p>
      </div>
    );
  }
  if (!build) {
    return <div className="grid min-h-[40vh] place-items-center text-brand-600"><Spinner /></div>;
  }

  const back = (
    <Link href={project ? `/data/${id}?project=${encodeURIComponent(project)}` : `/data/${id}`} title={build.name}
      className="inline-flex w-fit max-w-full items-center gap-1.5 text-[13px] font-medium text-neutral-500 hover:text-neutral-900">
      <IconArrowLeft size={15} className="shrink-0" /><span className="truncate">{build.name}</span>
    </Link>
  );

  if (build.status !== "reviewing") {
    return (
      <div className={PAGE.list}>
        {back}
        <Card>
          <EmptyState icon={<IconSparkles />} title={build.status === "failed" ? t("These examples could not be made") : t("Your examples aren't ready yet")}
            actions={<Link href={`/data/${id}`} className="inline-flex h-9 items-center rounded-lg border border-neutral-200 bg-white px-3.5 text-sm font-semibold hover:bg-neutral-50">{t("Go back")}</Link>}>
            {build.status === "failed" ? t(build.error ?? "Something went wrong while making examples.") : t("Once they're written, you can check them here.")}
          </EmptyState>
        </Card>
      </div>
    );
  }

  const counts = t("{examples} · {test} kept for testing · {flagged} need a look", {
    examples: nExamples === 1 ? t("1 example") : t("{n} examples", { n: num(nExamples) }),
    test: num(build.n_test),
    flagged: num(build.n_flagged),
  });
  const cost = moreCost(build.gen_cost_usd, build.n_examples);
  const tabCount: Partial<Record<ExampleFilter, number>> = { all: nExamples, flagged: build.n_flagged, test: build.n_test };
  const from = total === 0 ? 0 : offset + 1;
  const to = offset + items.length;

  return (
    <div className={PAGE.grid}>
      {back}
      <PageHeader
        title={t("Check your examples")}
        description={counts}
        actions={
          <>
            <Shortcuts />
            <Button variant="primary" onClick={exportAndTrain} loading={exporting} disabled={tooFew}>
              <IconListCheck />{project ? t("Use these examples to train") : t("Use in a new project")}
            </Button>
          </>
        }
      />
      {tooFew && (
        <p role="note" className="-mt-2 flex items-center gap-2 text-[13px] text-amber-700">
          <IconInfoCircle size={16} />
          {t("You need at least {min} examples to train. You have {n}.", { min: num(MIN_EXAMPLES), n: num(nExamples) })}
        </p>
      )}

      <Card glow={false} className="overflow-hidden p-0">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-neutral-200 bg-neutral-50/70 px-3 py-2">
          <div role="tablist" aria-label={t("Show")} className="flex flex-wrap gap-1">
            {FILTERS.map((f) => (
              <button key={f.id} type="button" role="tab" aria-selected={filter === f.id} onClick={() => chooseFilter(f.id)}
                className={cn("inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-[13px] font-semibold transition-colors",
                  filter === f.id ? "bg-white text-neutral-900 shadow-sm ring-1 ring-neutral-200" : "text-neutral-500 hover:bg-neutral-200/60 hover:text-neutral-800")}>
                {t(f.label)}
                {tabCount[f.id] != null && (
                  <span className={cn("rounded-full px-1.5 text-[11px] tabular-nums",
                    f.id === "flagged" && tabCount[f.id]! > 0 ? "bg-amber-500/15 text-amber-700" : "bg-neutral-500/10 text-neutral-500")}>
                    {num(tabCount[f.id]!)}
                  </span>
                )}
              </button>
            ))}
          </div>
          <p className="hidden items-center gap-1.5 text-xs text-neutral-400 sm:flex">
            {t("Click an example to change it. Everything saves as you go.")}
          </p>
        </div>

        <div className={cn("relative transition-opacity", loading && page && "opacity-60")}>
          {loading && !page ? (
            <div className="grid h-48 place-items-center text-brand-600"><Spinner /></div>
          ) : items.length === 0 ? (
            <EmptyState compact icon={<IconListCheck />} tone={filter === "flagged" ? "ok" : "brand"}
              title={t(filter === "flagged" ? "Nothing needs a look" : filter === "all" ? "No examples left" : "No examples here yet")}>
              {t(filter === "flagged" ? "The checks found nothing to fix here."
                : filter === "test" ? "Mark an example as a test question to keep it aside for comparing answers."
                  : filter === "liked" || filter === "disliked" ? "Use the thumbs on each example to sort them."
                    : "Every example was deleted.")}
            </EmptyState>
          ) : (
            <table className="w-full border-collapse text-left max-sm:block sm:table-fixed">
              <colgroup className="max-sm:hidden">
                <col className="w-12" /><col /><col className="hidden w-56 md:table-column" /><col className="w-[204px]" />
              </colgroup>
              <thead className="sr-only">
                <tr><th>{t("Number")}</th><th>{t("Conversation")}</th><th>{t("Notes")}</th><th>{t("Actions")}</th></tr>
              </thead>
              <tbody className="max-sm:block">
                {items.map((ex, i) => (
                  <ExampleRow key={ex.id} example={ex} n={offset + i + 1} active={active === i} editing={editing === ex.id}
                    moreCost={cost} fresh={fresh.has(ex.id)}
                    onActivate={() => setActive(i)}
                    onEdit={() => setEditing(ex.id)}
                    onCancel={() => setEditing(null)}
                    onSave={(m) => save(ex, m)}
                    onRate={(r) => void rate(ex, r)}
                    onToggleTest={() => void toggleTest(ex)}
                    onDelete={() => remove(ex)}
                    onMore={() => more(ex)} />
                ))}
              </tbody>
            </table>
          )}
        </div>

        {total > 0 && (
          <div className="flex items-center justify-between gap-2 border-t border-neutral-200 bg-neutral-50/70 px-4 py-2 text-xs text-neutral-500">
            <span className="tabular-nums">{t("{from}–{to} of {total}", { from: num(from), to: num(to), total: num(total) })}</span>
            <div className="flex items-center gap-1">
              <IconButton label={t("Previous page")} disabled={!canPrev || loading} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>
                <IconChevronLeft />
              </IconButton>
              <IconButton label={t("Next page")} disabled={!canNext || loading} onClick={() => setOffset(offset + PAGE_SIZE)}>
                <IconChevronRight />
              </IconButton>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}
