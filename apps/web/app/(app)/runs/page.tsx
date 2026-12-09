"use client";

// Runs: every training the person can see (all of them for admins), newest first, with what each has cost.
// Refreshes quietly while any run is still going.

import { IconPlus } from "@tabler/icons-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useState } from "react";
import { Card, EmptyState, PAGE, PageHeader, Spinner } from "@/components/kit";
import { Romduol } from "@/components/romduol";
import { LinkButton } from "@/components/runs/bits";
import { isFinal } from "@/components/runs/format";
import { RunCard } from "@/components/runs/run-card";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { RunSummary } from "@/lib/runs-types";

const REFRESH_MS = 5000;

export default function Runs() {
  const { t } = useI18n();
  const still = useReducedMotion();
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const load = async () => {
      try {
        const list = await api<RunSummary[]>("/api/runs");
        if (!alive) return;
        setRuns(list);
        setError(null);
        if (list.some((r) => !isFinal(r.status))) timer = setTimeout(load, REFRESH_MS);
      } catch (e) {
        if (alive) setError(e instanceof ApiError ? e.message : "The list of trainings could not be loaded.");
      }
    };
    load();
    return () => { alive = false; clearTimeout(timer); };
  }, []);

  const newTraining = <LinkButton href="/runs/new"><IconPlus />{t("New training")}</LinkButton>;

  return (
    <div className={PAGE.list}>
      <PageHeader title={t("Runs")} description={t("Every training your team starts shows up here, with its cost.")}
        actions={runs && runs.length > 0 ? newTraining : undefined} />
      {error && !runs ? (
        <p role="alert" className="text-sm text-red-600">{t(error)}</p>
      ) : !runs ? (
        <div className="grid place-items-center py-16 text-brand-600"><Spinner /></div>
      ) : runs.length === 0 ? (
        <Card>
          <EmptyState icon={<Romduol size={34} />} title={t("No trainings yet")} actions={newTraining}>
            {t("When someone starts training a project, you can follow it here.")}
          </EmptyState>
        </Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          {runs.map((run, i) => (
            <motion.div key={run.id} initial={still ? false : { opacity: 0, y: 14, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }}
              transition={{ delay: Math.min(i, 8) * 0.06, duration: 0.3 }}>
              <RunCard run={run} />
            </motion.div>
          ))}
        </div>
      )}
    </div>
  );
}
