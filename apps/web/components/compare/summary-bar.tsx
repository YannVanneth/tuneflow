"use client";

import { IconCheck } from "@tabler/icons-react";
import { Badge, Card } from "@/components/kit";
import { useI18n } from "@/lib/i18n";
import type { CompareSummary } from "./types";

export function CompareSummaryBar({ summary }: { summary: CompareSummary }) {
  const { t, num } = useI18n();
  const hasVotes = summary.voted > 0;

  return (
    <Card className="p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="mt-0.5 flex size-9 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600 ring-1 ring-brand-200">
            <IconCheck className="size-5" />
          </div>
          <div>
            <p className="text-base font-semibold text-neutral-900">
              {hasVotes
                ? t("After training was better on {after} of {total} questions", {
                    after: num(summary.after),
                    total: num(summary.total),
                  })
                : t("Vote on each question below to see how much your AI improved.")}
            </p>
            <p className="mt-0.5 text-xs text-neutral-500">
              {t("{voted} of {total} questions rated", {
                voted: num(summary.voted),
                total: num(summary.total),
              })}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="done">{t("After: {n}", { n: num(summary.after) })}</Badge>
          <Badge tone="neutral">{t("Same: {n}", { n: num(summary.same) })}</Badge>
          <Badge tone="review">{t("Before: {n}", { n: num(summary.before) })}</Badge>
        </div>
      </div>
    </Card>
  );
}
