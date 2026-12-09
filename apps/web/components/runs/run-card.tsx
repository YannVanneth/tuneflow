"use client";

// One run in the list: name, status, who started it, which brain, what it has cost, and progress while it runs.

import { IconChevronRight } from "@tabler/icons-react";
import Link from "next/link";
import { Card, Progress } from "@/components/kit";
import { useI18n } from "@/lib/i18n";
import type { RunSummary } from "@/lib/runs-types";
import { SpendMeter, StatusBadge } from "./bits";
import { isFinal } from "./format";

export function RunCard({ run }: { run: RunSummary }) {
  const { t, num, lang } = useI18n();
  const active = !isFinal(run.status);
  const when = new Date(run.created_at).toLocaleDateString(lang === "km" ? "km-KH" : "en-US", { day: "numeric", month: "short" });
  return (
    <article aria-label={run.name} className="group">
      <Card className="flex flex-col gap-3 transition-shadow group-hover:shadow-md">
        <div className="flex items-start justify-between gap-3">
          <div className="flex min-w-0 flex-col gap-0.5">
            <Link href={`/runs/${run.id}`} title={run.name}
              className="truncate text-[15px] font-semibold text-neutral-900 outline-none after:absolute after:inset-0 after:rounded-[15px] focus-visible:underline">
              {run.name}
            </Link>
            <p className="truncate text-xs text-neutral-500" title={`${run.owner_name} · ${t(run.model_label)} · ${when}`}>
              {t("{owner} · {model} · {when}", { owner: run.owner_name, model: t(run.model_label), when })}
            </p>
          </div>
          <div className="flex shrink-0 items-center gap-1 text-neutral-400">
            <StatusBadge status={run.status} />
            <IconChevronRight className="size-4 transition-transform group-hover:translate-x-0.5" />
          </div>
        </div>
        <SpendMeter spent={run.spent_usd} cap={run.cost_cap_usd} />
        {active && (
          <div className="flex items-center gap-2">
            <div role="progressbar" aria-label={t("Progress")} aria-valuemin={0} aria-valuemax={100}
              aria-valuenow={run.progress == null ? undefined : Math.round(run.progress * 100)} className="flex-1">
              <Progress value={run.progress} />
            </div>
            {run.progress != null && (
              <span className="w-9 text-right text-xs font-semibold tabular-nums text-neutral-600">{num(Math.round(run.progress * 100))}%</span>
            )}
          </div>
        )}
      </Card>
    </article>
  );
}
