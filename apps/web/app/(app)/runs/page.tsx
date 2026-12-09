"use client";

// Trainings: every training the person can see (all of them for admins), newest first, with what each has cost.
// 20 at a time ("Show more" asks for 20 more), filtered by status. Refreshes quietly while any shown training is
// still going. A failed refresh is retried with a growing wait (never given up on), with a small "Reconnecting…"
// note while the server can't be reached. New trainings start from a project, so the buttons lead there.

import { IconPlus, IconWifiOff } from "@tabler/icons-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { Button, Card, EmptyState, PAGE, PageHeader, Segmented, Spinner } from "@/components/kit";
import { Romduol } from "@/components/romduol";
import { LinkButton } from "@/components/runs/bits";
import { BudgetLine } from "@/components/runs/budget-line";
import { isFinal } from "@/components/runs/format";
import { RunCard } from "@/components/runs/run-card";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { RunSummary } from "@/lib/runs-types";

const REFRESH_MS = 5000;
const MAX_RETRY_MS = 60_000;
const PAGE_SIZE = 20;
const MAX_API_LIMIT = 100;

type StatusFilter = "all" | "running" | "done" | "failed" | "stopped";
const FILTERS: { value: StatusFilter; label: string }[] = [
  { value: "all", label: "All" }, { value: "running", label: "Running" }, { value: "done", label: "Done" },
  { value: "failed", label: "Failed" }, { value: "stopped", label: "Stopped" },
];

/** GET /api/runs for one page starting at `offset`, plus one extra row to know whether more exist. */
function pageUrl(status: StatusFilter, offset: number, size: number = PAGE_SIZE): string {
  return `/api/runs?limit=${size + 1}&offset=${offset}&status=${status}`;
}

/** Fetch `total` items in chunks that never exceed the API's limit cap. */
async function fetchUpTo(status: StatusFilter, total: number): Promise<{ page: RunSummary[]; more: boolean }> {
  const out: RunSummary[] = [];
  const seen = new Set<string>();
  let offset = 0;
  let more = false;
  while (offset < total) {
    const chunk = Math.min(total - offset, MAX_API_LIMIT);
    const list = await api<RunSummary[]>(pageUrl(status, offset, chunk));
    for (const r of list.slice(0, chunk)) {
      if (!seen.has(r.id)) {
        seen.add(r.id);
        out.push(r);
      }
    }
    more = list.length > chunk;
    if (!more) break;
    offset += chunk;
  }
  return { page: out, more };
}

export default function Runs() {
  const { t } = useI18n();
  const still = useReducedMotion();
  const [status, setStatus] = useState<StatusFilter>("all");
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [more, setMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const countRef = useRef(PAGE_SIZE);
  const genRef = useRef(0);

  useEffect(() => {
    const gen = ++genRef.current;
    countRef.current = PAGE_SIZE;
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let failures = 0;
    setLoading(true);
    const load = async () => {
      try {
        const { page, more: hasMore } = await fetchUpTo(status, countRef.current);
        if (!alive || gen !== genRef.current) return;
        failures = 0;
        setRuns(page);
        setMore(hasMore);
        setError(null);
        setLoading(false);
        if (page.some((r) => !isFinal(r.status))) timer = setTimeout(load, REFRESH_MS);
      } catch (e) {
        if (!alive || gen !== genRef.current) return;
        failures++;
        setLoading(false);
        setError(e instanceof ApiError ? e.message : "The list of trainings could not be loaded.");
        timer = setTimeout(load, Math.min(REFRESH_MS * 2 ** failures, MAX_RETRY_MS));
      }
    };
    void load();
    return () => { alive = false; clearTimeout(timer); };
  }, [status]);

  const loadMore = async () => {
    if (!runs || loading) return;
    const gen = genRef.current;
    setLoading(true);
    try {
      const list = await api<RunSummary[]>(pageUrl(status, runs.length, PAGE_SIZE));
      if (gen !== genRef.current) return;
      const seen = new Set(runs.map((r) => r.id));
      const next = [...runs, ...list.slice(0, PAGE_SIZE).filter((r) => !seen.has(r.id))];
      countRef.current = next.length;
      setRuns(next);
      setMore(list.length > PAGE_SIZE);
      setError(null);
    } catch (e) {
      if (gen !== genRef.current) return;
      setError(e instanceof ApiError ? e.message : "The list of trainings could not be loaded.");
    } finally {
      if (gen === genRef.current) setLoading(false);
    }
  };

  const choose = (s: StatusFilter) => {
    if (s === status) return;
    setStatus(s);
  };
  const newProject = <LinkButton href="/projects/new"><IconPlus />{t("Start a new project")}</LinkButton>;
  const nothingAtAll = runs && runs.length === 0 && status === "all";

  return (
    <div className={PAGE.list}>
      <PageHeader title={t("Trainings")} description={t("Every training your team starts shows up here, with its cost.")}
        actions={runs && !nothingAtAll ? newProject : undefined} />
      <BudgetLine className="-mt-2" />
      {error && runs && (
        <p role="status" className="-mt-2 flex items-center gap-2 text-xs text-amber-700">
          <IconWifiOff className="size-3.5" />{t("Reconnecting…")}
        </p>
      )}
      {runs && !nothingAtAll && (
        <Segmented label={t("Show trainings")} value={status} onChange={choose} className="self-start"
          options={FILTERS.map((f) => ({ value: f.value, label: t(f.label) }))} />
      )}
      {error && !runs ? (
        <p role="alert" className="text-sm text-red-600">{t(error)}</p>
      ) : !runs ? (
        <div className="grid place-items-center py-16 text-brand-600"><Spinner /></div>
      ) : nothingAtAll ? (
        <Card>
          <EmptyState icon={<Romduol size={34} />} title={t("No trainings yet")} actions={newProject}>
            {t("Trainings start from a project. When one starts, you can follow it here.")}
          </EmptyState>
        </Card>
      ) : runs.length === 0 ? (
        <p className="py-10 text-center text-sm text-neutral-500">{t("No trainings with this status.")}</p>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {runs.map((run, i) => (
              <motion.div key={run.id} className="min-w-0" initial={still ? false : { opacity: 0, y: 14, scale: 0.98 }}
                animate={{ opacity: 1, y: 0, scale: 1 }} transition={{ delay: Math.min(i % PAGE_SIZE, 8) * 0.06, duration: 0.3 }}>
                <RunCard run={run} />
              </motion.div>
            ))}
          </div>
          {more && (
            <Button variant="secondary" className="self-center" loading={loading} onClick={() => void loadMore()}>
              {t("Show more")}
            </Button>
          )}
        </>
      )}
    </div>
  );
}
