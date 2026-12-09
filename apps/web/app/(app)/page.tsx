"use client";

// Home: a small dashboard. "Continue where you left off" (the latest project and the latest training with its
// status), up to 4 recent projects with "See all", and one "New project" button. Someone brand new sees one clear
// button to start their first project. New trainings always start from a project.

import { IconArrowRight, IconChevronRight, IconPlayerPlayFilled, IconPlus } from "@tabler/icons-react";
import { motion, useReducedMotion } from "motion/react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Card, EmptyState, PAGE, PageHeader, Spinner } from "@/components/kit";
import { GoalIcon } from "@/components/projects/goal-icon";
import { Romduol, RomduolSprig } from "@/components/romduol";
import { LinkButton, StatusBadge } from "@/components/runs/bits";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { RunSummary } from "@/lib/runs-types";
import type { WorkflowSummary } from "@/lib/workflow-types";

const RECENT = 4;

const byNewest = (a: WorkflowSummary, b: WorkflowSummary) => b.updated_at.localeCompare(a.updated_at);

function SectionLabel({ id, children }: { id: string; children: React.ReactNode }) {
  return <h2 id={id} className="text-[11px] font-bold tracking-widest text-neutral-500 uppercase">{children}</h2>;
}

function ProjectLink({ p }: { p: WorkflowSummary }) {
  const { t, num } = useI18n();
  return (
    <Link href={`/projects/${p.id}`} title={p.name}
      className="group flex min-w-0 items-center gap-3 rounded-xl border border-neutral-200 bg-white p-3 transition-colors hover:border-brand-300 hover:bg-brand-50/40">
      <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-brand-500/10 text-brand-600"><GoalIcon template={p.template_id} /></span>
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="truncate text-sm font-semibold text-neutral-900">{p.name}</span>
        <span className="truncate text-xs text-neutral-500">{p.n_runs === 1 ? t("1 training") : t("{n} trainings", { n: num(p.n_runs) })}</span>
      </span>
      <IconChevronRight size={16} className="shrink-0 text-neutral-400 transition-transform group-hover:translate-x-0.5" />
    </Link>
  );
}

export default function Home() {
  const { t } = useI18n();
  const still = useReducedMotion();
  const [projects, setProjects] = useState<WorkflowSummary[] | null>(null);
  const [latest, setLatest] = useState<RunSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    Promise.all([api<WorkflowSummary[]>("/api/workflows"), api<RunSummary[]>("/api/runs?limit=1").catch(() => [])])
      .then(([ps, runs]) => {
        if (!alive) return;
        setProjects([...ps].sort(byNewest));
        setLatest(runs[0] ?? null);
      })
      .catch((e) => alive && setError(e instanceof ApiError ? e.message : "This page could not be loaded. Please try again."));
    return () => { alive = false; };
  }, []);

  const fx = (i: number) => (still ? {} : {
    initial: { opacity: 0, y: 14, scale: 0.98 }, animate: { opacity: 1, y: 0, scale: 1 }, transition: { duration: 0.35, delay: i * 0.06 },
  });
  const newProject = <LinkButton href="/projects/new"><IconPlus />{t("New project")}</LinkButton>;

  if (error) return <div className={PAGE.list}><p role="alert" className="text-sm text-red-600">{t(error)}</p></div>;
  if (!projects) return <div className="grid min-h-[40vh] place-items-center text-brand-600"><Spinner /></div>;

  if (projects.length === 0 && !latest) {
    return (
      <div className={PAGE.list}>
        <motion.div {...fx(0)}>
          <div className="relative overflow-hidden rounded-2xl border border-brand-700 bg-gradient-to-br from-brand-600 to-brand-950 p-6 text-white shadow-lg shadow-brand-900/30 sm:p-8">
            <div aria-hidden className="pointer-events-none absolute inset-0 opacity-20"
              style={{ backgroundImage: "linear-gradient(rgba(255,255,255,.35) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.35) 1px,transparent 1px)", backgroundSize: "24px 24px" }} />
            <RomduolSprig className="pointer-events-none absolute -top-4 -right-4 size-40 opacity-90 sm:size-48" />
            <div className="relative flex max-w-xl flex-col gap-4">
              <h1 className="text-2xl font-semibold tracking-tight">{t("Teach your AI something new")}</h1>
              <p className="text-sm text-brand-100">
                {t("A project teaches an AI model one job, using your own examples. Pick a goal and every step is set up for you. You see the price in dollars before anything is spent.")}
              </p>
              <Link href="/projects/new"
                className="group inline-flex h-11 w-fit items-center gap-2 rounded-lg bg-white px-5 text-[15px] font-semibold text-brand-800 shadow-sm transition-colors hover:bg-brand-50">
                <IconPlayerPlayFilled size={18} />{t("Start your first project")}
                <IconArrowRight size={18} className="transition-transform group-hover:translate-x-0.5" />
              </Link>
            </div>
          </div>
        </motion.div>
      </div>
    );
  }

  const last = projects[0];
  return (
    <div className={PAGE.list}>
      <PageHeader title={t("Home")} description={t("Pick up where you left off, or start something new.")} actions={newProject} />

      <motion.section {...fx(0)} aria-labelledby="home-continue" className="flex flex-col gap-2.5">
        <SectionLabel id="home-continue">{t("Continue where you left off")}</SectionLabel>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {last && (
            <Card className="flex flex-col gap-2">
              <p className="text-xs font-semibold text-neutral-500">{t("Latest project")}</p>
              <ProjectLink p={last} />
            </Card>
          )}
          {latest && (
            <Card className="flex flex-col gap-2">
              <p className="text-xs font-semibold text-neutral-500">{t("Latest training")}</p>
              <Link href={`/runs/${latest.id}`} title={latest.name}
                className="group flex min-w-0 items-center gap-3 rounded-xl border border-neutral-200 bg-white p-3 transition-colors hover:border-brand-300 hover:bg-brand-50/40">
                <span className="flex min-w-0 flex-1 flex-col gap-1">
                  <span className="truncate text-sm font-semibold text-neutral-900">{latest.name}</span>
                  <span className="self-start"><StatusBadge status={latest.status} /></span>
                </span>
                <IconChevronRight size={16} className="shrink-0 text-neutral-400 transition-transform group-hover:translate-x-0.5" />
              </Link>
            </Card>
          )}
        </div>
      </motion.section>

      {projects.length > 0 ? (
        <motion.section {...fx(1)} aria-labelledby="home-recent" className="flex flex-col gap-2.5">
          <div className="flex items-center justify-between gap-3">
            <SectionLabel id="home-recent">{t("Recent projects")}</SectionLabel>
            <Link href="/projects" className="inline-flex items-center gap-1 text-xs font-semibold text-brand-700 hover:underline">
              {t("See all")}<IconArrowRight size={13} />
            </Link>
          </div>
          <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {projects.slice(0, RECENT).map((p) => <li key={p.id} className="min-w-0"><ProjectLink p={p} /></li>)}
          </ul>
        </motion.section>
      ) : (
        <motion.div {...fx(1)}>
          <Card>
            <EmptyState icon={<Romduol size={30} />} title={t("No projects yet")}>
              {t("Tell us what you want your AI to do, and we set up every step for you. You see the price before anything is spent.")}
            </EmptyState>
          </Card>
        </motion.div>
      )}
    </div>
  );
}
