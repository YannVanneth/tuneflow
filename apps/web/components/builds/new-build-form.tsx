"use client";

// Start a new set of examples: pick what the AI should learn, give it a name, then go add files.

import { IconArrowRight } from "@tabler/icons-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button, Field, Input } from "@/components/kit";
import { Step } from "@/components/new-run/parts";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { type BuildOut, GOALS, type GoalId } from "@/lib/builds-types";
import { GoalCards } from "./goal-cards";

export function NewBuildForm() {
  const { t } = useI18n();
  const router = useRouter();
  const [goal, setGoal] = useState<GoalId | null>(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const clean = name.trim();

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!goal || !clean) return;
    setBusy(true);
    setError(null);
    try {
      const b = await api<BuildOut>("/api/builds", { method: "POST", body: JSON.stringify({ name: clean.slice(0, 100), goal }) });
      router.push(`/data/${b.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <Step n={1} title="What should your AI learn to do?" km="តើ AI របស់អ្នកគួររៀនធ្វើអ្វី?" done={!!goal}
        hint={t("This decides what kind of examples are written from your files.")}>
        <GoalCards value={goal} onChange={setGoal} />
      </Step>
      <Step n={2} title="Give it a name" km="ដាក់ឈ្មោះ" done={!!clean} delay={0.06}
        hint={t("Something you'll recognise later, like the name of your shop or handbook.")}>
        <Field label={t("Name")}>
          <Input value={name} maxLength={100} placeholder={t("e.g. Support handbook")} onChange={(e) => setName(e.target.value)} />
        </Field>
      </Step>
      {error && <p role="alert" className="text-sm font-medium text-red-600">{t(error)}</p>}
      <div className="flex flex-wrap items-center justify-end gap-3">
        {!goal && <p className="text-xs text-neutral-500">{t("Pick one of the {n} goals above to continue.", { n: GOALS.length })}</p>}
        <Button type="submit" variant="primary" size="lg" loading={busy} disabled={!goal || !clean}>
          {t("Next: add your files")}<IconArrowRight />
        </Button>
      </div>
    </form>
  );
}
