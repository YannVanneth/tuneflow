"use client";

// Projects: each one teaches an AI one job. Cards show the goal, how many trainings it has had and the last one
// (and, for admins, who made it); a search box narrows a long list; deleting asks first (its trainings are kept).

import { IconArrowRight, IconPlus, IconTrash } from "@tabler/icons-react";
import { motion, useReducedMotion } from "motion/react";
import Link from "next/link";
import { useContext, useEffect, useState } from "react";
import { Button, Card, EmptyState, IconButton, Modal, PAGE, PageHeader, SearchBox, Spinner } from "@/components/kit";
import { Romduol } from "@/components/romduol";
import { LinkButton } from "@/components/runs/bits";
import { GoalIcon } from "@/components/projects/goal-icon";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { SessionCtx } from "@/lib/session";
import type { WorkflowSummary } from "@/lib/workflow-types";

export default function Projects() {
  const { t, num } = useI18n();
  const still = useReducedMotion();
  const [projects, setProjects] = useState<WorkflowSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [doomed, setDoomed] = useState<WorkflowSummary | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const isAdmin = useContext(SessionCtx)?.user.role === "admin";

  useEffect(() => {
    api<WorkflowSummary[]>("/api/workflows")
      .then(setProjects)
      .catch((e) => setError(e instanceof ApiError ? e.message : "The projects could not be loaded."));
  }, []);

  const remove = async () => {
    if (!doomed) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await api(`/api/workflows/${doomed.id}`, { method: "DELETE" });
      setProjects((ps) => ps?.filter((p) => p.id !== doomed.id) ?? null);
      setDoomed(null);
    } catch (e) {
      setDeleteError(e instanceof ApiError ? e.message : t("Something went wrong. Please try again."));
    } finally {
      setDeleting(false);
    }
  };

  const newProject = <LinkButton href="/projects/new"><IconPlus />{t("New project")}</LinkButton>;
  const trainings = (n: number) => (n === 1 ? t("1 training") : t("{n} trainings", { n: num(n) }));
  const q = query.trim().toLowerCase();
  const shown = projects?.filter((p) => !q || p.name.toLowerCase().includes(q) || (isAdmin && (p.owner_name ?? "").toLowerCase().includes(q))) ?? [];

  return (
    <div className={PAGE.list}>
      <PageHeader title={t("Projects")} description={t("Each project teaches an AI model one job, using your own examples.")}
        actions={projects && projects.length > 0 ? newProject : undefined} />
      {error ? <p role="alert" className="text-sm font-medium text-red-600">{t(error)}</p>
        : !projects ? <div className="flex justify-center py-12 text-brand-600"><Spinner /></div>
        : projects.length === 0 ? (
          <Card>
            <EmptyState icon={<Romduol size={30} />} title={t("No projects yet")} actions={newProject}>
              {t("Tell us what you want your AI to do, and we set up every step for you. You see the price before anything is spent.")}
            </EmptyState>
          </Card>
        ) : (
          <>
          <SearchBox label={t("Search projects")} value={query} onChange={setQuery} />
          {shown.length === 0 && <p className="py-8 text-center text-sm text-neutral-500">{t("No projects match your search.")}</p>}
          <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {shown.map((p, i) => (
              <motion.li key={p.id} className="min-w-0" initial={still ? false : { opacity: 0, y: 14, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }}
                transition={{ duration: 0.3, delay: Math.min(i, 8) * 0.06 }}>
                <Card className="flex items-start gap-3">
                  <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-brand-500/10 text-brand-600">
                    <GoalIcon template={p.template_id} />
                  </span>
                  <div className="flex min-w-0 flex-1 flex-col gap-1">
                    <Link href={`/projects/${p.id}`} title={p.name} className="truncate text-[15px] font-semibold text-neutral-900 hover:text-brand-700 hover:underline">
                      {p.name}
                    </Link>
                    <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-neutral-500">
                      {isAdmin && p.owner_name && <span className="max-w-full truncate" title={p.owner_name}>{t("by {name}", { name: p.owner_name })}</span>}
                      <span>{trainings(p.n_runs)}</span>
                      {p.last_run_id && (
                        <Link href={`/runs/${p.last_run_id}`} className="inline-flex items-center gap-1 font-semibold text-brand-700 hover:underline">
                          {t("Last training")}<IconArrowRight size={12} />
                        </Link>
                      )}
                    </p>
                  </div>
                  <IconButton label={t("Delete {name}", { name: p.name })} onClick={() => { setDeleteError(null); setDoomed(p); }}
                    className="hover:bg-red-50 hover:text-red-600"><IconTrash /></IconButton>
                </Card>
              </motion.li>
            ))}
          </ul>
          </>
        )}

      <Modal open={!!doomed} onClose={() => !deleting && setDoomed(null)} title={t("Delete this project?")}>
        <div className="flex flex-col gap-4">
          <p className="text-sm text-neutral-600 [overflow-wrap:anywhere]">
            {t("“{name}” and its steps will be removed. Its trainings and saved AIs are kept.", { name: doomed?.name ?? "" })}
          </p>
          {deleteError && <p role="alert" className="text-[13px] font-medium text-red-600">{deleteError}</p>}
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setDoomed(null)} disabled={deleting}>{t("Cancel")}</Button>
            <Button variant="danger" loading={deleting} onClick={remove}><IconTrash />{t("Delete project")}</Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
