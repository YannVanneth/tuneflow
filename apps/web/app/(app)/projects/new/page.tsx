"use client";

// "What do you want your AI to do?": pick a goal, name the project, and open it on the canvas.

import { IconArrowLeft, IconArrowRight } from "@tabler/icons-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Button, Card, Field, Input, KmSub, PAGE, PageHeader, Spinner } from "@/components/kit";
import { GoalPicker } from "@/components/projects/goal-picker";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { NewWorkflow, Template, WorkflowOut } from "@/lib/workflow-types";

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
        )}
    </div>
  );
}
