"use client";

// Start a new set of examples: pick what the AI should learn, give it a name, then go add files.
// For a project (/data/new?project=<id>) the project's goal is used (no question) and its name filled in, and the
// person comes back to the project once the examples are checked.

import { IconArrowRight } from "@tabler/icons-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Button, Field, Input } from "@/components/kit";
import { Step } from "@/components/new-run/parts";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { type BuildOut, GOALS, type GoalId } from "@/lib/builds-types";
import type { WorkflowOut } from "@/lib/workflow-types";
import { GoalCards, goalLabel } from "./goal-cards";
import { withProject } from "./progress-panel";

const isGoal = (id: string): id is GoalId => GOALS.some((g) => g.id === id);

export function NewBuildForm({ project }: { project?: string | null }) {
  const { t } = useI18n();
  const router = useRouter();
  const [goal, setGoal] = useState<GoalId | null>(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  /** The project's own goal, when it is one of the four: then the goal question is skipped. */
  const [fixedGoal, setFixedGoal] = useState<GoalId | null>(null);
  const clean = name.trim();

  useEffect(() => {
    if (!project) return;
    let alive = true;
    api<WorkflowOut>(`/api/workflows/${encodeURIComponent(project)}`)
      .then((wf) => {
        if (!alive) return;
        if (isGoal(wf.template_id)) { setFixedGoal(wf.template_id); setGoal(wf.template_id); }
        setName((n) => n || wf.name);
      })
      .catch(() => {}); // the project could not be read: ask as usual
    return () => { alive = false; };
  }, [project]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!goal || !clean) return;
    setBusy(true);
    setError(null);
    try {
      const b = await api<BuildOut>("/api/builds", { method: "POST", body: JSON.stringify({ name: clean.slice(0, 100), goal }) });
      router.push(withProject(`/data/${b.id}`, project));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      {fixedGoal ? (
        <p className="text-sm text-neutral-600">
          {t("Examples for your project's goal:")} <span className="font-semibold text-neutral-900">{t(goalLabel(fixedGoal))}</span>
        </p>
      ) : (
        <Step n={1} title="What should your AI learn to do?" km="តើ AI របស់អ្នកគួររៀនធ្វើអ្វី?" done={!!goal}
          hint={t("This decides what kind of examples are written from your files.")}>
          <GoalCards value={goal} onChange={setGoal} />
        </Step>
      )}
      <Step n={fixedGoal ? 1 : 2} title="Give it a name" km="ដាក់ឈ្មោះ" done={!!clean} delay={0.06}
        hint={t("Something you'll recognise later, like the name of your shop or handbook.")}>
        <Field label={t("Name")}>
          <Input value={name} maxLength={100} placeholder={t("e.g. Support handbook")} onChange={(e) => setName(e.target.value)} />
        </Field>
      </Step>
      {error && <p role="alert" className="text-sm font-medium text-red-600">{t(error)}</p>}
      <div className="flex flex-wrap items-center justify-end gap-3">
        {!goal ? <p className="text-xs text-neutral-500">{t("Pick one of the {n} goals above to continue.", { n: GOALS.length })}</p>
          : !clean && <p className="text-xs text-neutral-500">{t("Give it a name to continue.")}</p>}
        <Button type="submit" variant="primary" size="lg" loading={busy} disabled={!goal || !clean}>
          {t("Next: add your files")}<IconArrowRight />
        </Button>
      </div>
    </form>
  );
}
