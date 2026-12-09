"use client";

// "What do you want your AI to do?": describe it in your own words (the AI drafts the steps), or pick a goal and name
// the project. Either way it opens on the canvas.

import { IconArrowLeft, IconArrowRight, IconSparkles } from "@tabler/icons-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Button, Card, Field, Input, KmSub, PAGE, PageHeader, Spinner } from "@/components/kit";
import { GoalPicker } from "@/components/projects/goal-picker";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { formatCost } from "@/components/projects/assistant-panel";
import { GoalIcon } from "@/components/projects/goal-icon";
import { cn } from "@/lib/cn";
import type { DraftReply, DraftRequest, NewWorkflow, Template, WorkflowOut, WorkflowUpdate } from "@/lib/workflow-types";

export default function NewProject() {
  const { t } = useI18n();
  const router = useRouter();
  const [templates, setTemplates] = useState<Template[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [chosen, setChosen] = useState<Template | null>(null);
  const [name, setName] = useState("");
  const typed = useRef(false);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Template[]>("/api/templates")
      .then(setTemplates)
      .catch((e) => setLoadError(e instanceof ApiError ? e.message : "The goals could not be loaded."));
  }, []);

  const pick = (tpl: Template) => {
    setChosen(tpl);
    // The name follows the card until the person writes their own.
    if (!typed.current) setName(t(tpl.label));
  };

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!chosen || !name.trim()) return;
    setCreating(true);
    setError(null);
    try {
      const body: NewWorkflow = { name: name.trim(), template_id: chosen.id };
      const wf = await api<WorkflowOut>("/api/workflows", { method: "POST", body: JSON.stringify(body) });
      router.push(`/projects/${wf.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("Something went wrong. Please try again."));
      setCreating(false);
    }
  };

  return (
    <div className={PAGE.list}>
      <PageHeader
        title={<span className="flex flex-col">{t("What do you want your AI to do?")}<KmSub className="text-sm font-normal text-neutral-500">{t("New project")}</KmSub></span>}
        description={t("Pick the closest goal. Every step is set up for you, and you see the price before anything is spent.")}
        actions={
          <Link href="/projects" className="inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-xs font-semibold text-neutral-600 hover:bg-neutral-100 hover:text-neutral-900">
            <IconArrowLeft size={15} />{t("All projects")}
          </Link>
        } />
      {loadError ? <p role="alert" className="text-sm font-medium text-red-600">{t(loadError)}</p>
        : !templates ? <div className="flex justify-center py-12 text-brand-600"><Spinner /></div>
        : (
          <>
          <DescribeIt templates={templates} />
          <div className="flex items-center gap-3" aria-hidden>
            <span className="h-px flex-1 bg-neutral-200" />
            <span className="text-[11px] font-bold tracking-widest text-neutral-500 uppercase">{t("Or pick the closest goal")}</span>
            <span className="h-px flex-1 bg-neutral-200" />
          </div>
          <form onSubmit={create} className="flex flex-col gap-5">
            <GoalPicker templates={templates} value={chosen?.id ?? null} onChange={pick} />
            <Card glow={false}>
              <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
                <Field label={t("Project name")} className="flex-1"
                  hint={chosen ? undefined : t("Pick a goal first.")} error={error}>
                  <Input value={name} disabled={!chosen} maxLength={120}
                    onChange={(e) => { typed.current = true; setName(e.target.value); }} />
                </Field>
                <Button type="submit" variant="primary" size="lg" loading={creating} disabled={!chosen || !name.trim()}>
                  {t("Create project")}<IconArrowRight />
                </Button>
              </div>
            </Card>
          </form>
          </>
        )}
    </div>
  );
}

/** "Describe it in your own words": the AI picks the goal and fills in the steps; "Create this project" makes it. */
function DescribeIt({ templates }: { templates: Template[] }) {
  const { t, num } = useI18n();
  const router = useRouter();
  const [text, setText] = useState("");
  const [drafting, setDrafting] = useState(false);
  const [draft, setDraft] = useState<DraftReply | null>(null);
  const [name, setName] = useState("");
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const goal = draft ? templates.find((x) => x.id === draft.template_id) : null;
  const ok = text.trim().length >= 3;

  const ask = async () => {
    if (!ok || drafting) return;
    setDrafting(true);
    setError(null);
    try {
      const body: DraftRequest = { description: text.trim().slice(0, 2000) };
      const reply = await api<DraftReply>("/api/workflows/draft", { method: "POST", body: JSON.stringify(body) });
      setDraft(reply);
      setName(reply.name);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong with the AI helper. Try again.");
    } finally {
      setDrafting(false);
    }
  };

  const create = async () => {
    if (!draft || !name.trim()) return;
    setCreating(true);
    setError(null);
    try {
      const body: NewWorkflow = { name: name.trim(), template_id: draft.template_id };
      const wf = await api<WorkflowOut>("/api/workflows", { method: "POST", body: JSON.stringify(body) });
      const update: WorkflowUpdate = { graph: draft.graph };
      await api<WorkflowOut>(`/api/workflows/${wf.id}`, { method: "PUT", body: JSON.stringify(update) });
      router.push(`/projects/${wf.id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("Something went wrong. Please try again."));
      setCreating(false);
    }
  };

  return (
    <Card glow={false} className="flex flex-col gap-3 p-5">
      <div className="flex items-start gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-brand-600 to-brand-950 text-white shadow-sm shadow-brand-900/30">
          <IconSparkles size={20} aria-hidden />
        </span>
        <div className="flex min-w-0 flex-col gap-0.5">
          <h2 className="text-[15px] font-semibold text-neutral-900">{t("Describe it in your own words")}</h2>
          <p className="text-[13px] text-neutral-500">{t("The AI picks the closest goal and sets up the steps. You see everything before it is made.")}</p>
        </div>
      </div>
      <textarea value={text} onChange={(e) => setText(e.target.value)} rows={3} maxLength={2000}
        aria-label={t("Describe it in your own words")}
        placeholder={t("For example: answer questions about our shop from our FAQ, in a friendly voice.")}
        onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); void ask(); } }}
        className="min-h-20 w-full resize-y rounded-lg border border-neutral-200 bg-white px-3 py-2.5 text-sm outline-none transition placeholder:text-neutral-400 focus:border-brand-500 focus:ring-4 focus:ring-brand-500/15" />
      <div className="flex flex-wrap items-center gap-3">
        <Button variant={draft ? "secondary" : "primary"} loading={drafting} disabled={!ok} onClick={() => void ask()}>
          <IconSparkles />{draft ? t("Draft it again") : t("Draft my project")}
        </Button>
        {!draft && <span className="text-xs text-neutral-500">{t("This uses the AI and costs a fraction of a cent.")}</span>}
      </div>
      {error && <p role="alert" className="text-[13px] font-medium text-red-600">{t(error)}</p>}
      {draft && (
        <div className="flex flex-col gap-3 rounded-xl border border-brand-200 bg-brand-50/50 p-4">
          <p className="text-sm leading-relaxed whitespace-pre-wrap text-neutral-800">{t(draft.reply)}</p>
          {goal && (
            <span className="inline-flex items-center gap-2 self-start rounded-full bg-white px-3 py-1 text-xs font-semibold text-brand-700 ring-1 ring-brand-200">
              <GoalIcon name={goal.icon} size={14} />{t(goal.label)}
            </span>
          )}
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <Field label={t("Project name")} className="flex-1">
              <Input value={name} maxLength={100} onChange={(e) => setName(e.target.value)} />
            </Field>
            <Button variant="primary" size="lg" loading={creating} disabled={!name.trim()} onClick={() => void create()}>
              {t("Create this project")}<IconArrowRight />
            </Button>
          </div>
          <span className={cn("text-[11px] text-neutral-400")} title={t("What this answer cost")}>{formatCost(draft.cost_usd, num)}</span>
        </div>
      )}
    </Card>
  );
}
