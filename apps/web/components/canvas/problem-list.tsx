"use client";
// What needs fixing before the training can start, in plain sentences. Each one with a known fix gets a
// "Fix it for me" button; clicking the sentence opens the step it is about.

import { IconAlertTriangle, IconChevronRight, IconWand } from "@tabler/icons-react";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { Problem } from "@/lib/workflow-types";

export function ProblemList({ problems, onFix, onOpen, stepName, readOnly, className }: {
  problems: Problem[];
  onFix: (problem: Problem) => void;
  /** Opens the step a problem is about; left out where the step is already open. */
  onOpen?: (nodeId: string) => void;
  stepName?: (nodeId: string) => string | null;
  readOnly?: boolean;
  className?: string;
}) {
  const { t } = useI18n();
  if (problems.length === 0) return null;
  return (
    <ul className={cn("flex flex-col gap-2", className)}>
      {problems.map((p, i) => {
        const step = p.node_id ? stepName?.(p.node_id) ?? null : null;
        const sentence = (
          <span className="flex min-w-0 flex-col gap-0.5 text-left">
            {step && <span className="text-[11px] font-bold tracking-wide text-red-700/80 uppercase">{t(step)}</span>}
            <span className="text-[13px] leading-snug text-neutral-800">{t(p.message)}</span>
          </span>
        );
        return (
          <li key={`${p.node_id}-${p.field}-${p.code}-${i}`}
            className="flex flex-col gap-2 rounded-xl border border-red-200 bg-red-50/60 px-3 py-2.5">
            <div className="flex items-start gap-2">
              <IconAlertTriangle className="mt-0.5 size-4 shrink-0 text-red-500" aria-hidden />
              {p.node_id && onOpen ? (
                <button type="button" onClick={() => onOpen(p.node_id!)}
                  className="group flex min-w-0 flex-1 items-start justify-between gap-2 rounded-md text-left">
                  {sentence}
                  <IconChevronRight className="mt-0.5 size-4 shrink-0 text-neutral-400 group-hover:text-neutral-700" aria-hidden />
                </button>
              ) : sentence}
            </div>
            {p.fix && !readOnly && (
              <button type="button" onClick={() => onFix(p)}
                aria-label={t("Fix it for me: {label}", { label: t(p.fix.label) })}
                className="inline-flex h-8 items-center gap-1.5 self-start rounded-lg bg-white px-3 text-xs font-semibold text-brand-700 shadow-sm ring-1 ring-brand-200 transition hover:bg-brand-50">
                <IconWand className="size-4" aria-hidden />
                {t(p.fix.label)}
              </button>
            )}
          </li>
        );
      })}
    </ul>
  );
}
