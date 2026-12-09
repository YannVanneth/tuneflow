"use client";

// The left of a project's top bar: back to the list, the goal's icon, the editable name and whether it is saved.

import { IconAlertCircle, IconArrowLeft, IconCheck } from "@tabler/icons-react";
import Link from "next/link";
import { Button, Spinner } from "@/components/kit";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { TemplateId } from "@/lib/workflow-types";
import { GoalIcon } from "./goal-icon";

export type SaveState = "saved" | "saving" | "error";

export function ProjectHeader({ name, onName, template, save, onRetrySave, readOnly }: {
  name: string; onName: (name: string) => void; template: TemplateId; save: SaveState; onRetrySave: () => void; readOnly?: boolean;
}) {
  const { t } = useI18n();
  return (
    <div className="flex min-w-0 flex-1 items-center gap-2">
      <Link href="/projects" aria-label={t("All projects")} title={t("All projects")}
        className="inline-grid size-9 shrink-0 place-items-center rounded-lg text-neutral-500 transition-colors hover:bg-neutral-100 hover:text-neutral-900">
        <IconArrowLeft size={18} />
      </Link>
      <span className="hidden size-8 shrink-0 place-items-center rounded-lg bg-brand-500/10 text-brand-600 sm:grid">
        <GoalIcon template={template} size={17} />
      </span>
      <input value={name} onChange={(e) => onName(e.target.value)} aria-label={t("Project name")} maxLength={120}
        title={name} readOnly={readOnly}
        className="h-9 w-full max-w-[420px] min-w-0 truncate rounded-lg border border-transparent bg-transparent px-2 text-[15px] font-semibold tracking-tight text-neutral-900 outline-none transition hover:border-neutral-200 hover:bg-white focus:border-brand-500 focus:bg-white focus:ring-4 focus:ring-brand-500/15" />
      <span className={cn("inline-flex shrink-0 items-center gap-1.5 text-xs font-medium whitespace-nowrap",
        save === "saved" && "text-emerald-700", save === "saving" && "text-neutral-500", save === "error" && "text-red-600")}
        role={save === "error" ? "alert" : "status"}>
        {save === "saved" && <><IconCheck size={14} /><span>{t("Saved")}</span></>}
        {save === "saving" && <><Spinner className="size-3" /><span>{t("Saving…")}</span></>}
        {save === "error" && (
          <>
            <IconAlertCircle size={14} /><span className="hidden sm:inline">{t("Couldn't save your changes.")}</span>
            <Button size="sm" variant="ghost" onClick={onRetrySave}>{t("Try again")}</Button>
          </>
        )}
      </span>
    </div>
  );
}
