"use client";

// One set of examples in the list: its name, goal, status, files, examples and what it cost.

import Link from "next/link";
import { Badge, Card } from "@/components/kit";
import { money } from "@/components/runs/format";
import { useI18n } from "@/lib/i18n";
import type { BuildOut } from "@/lib/builds-types";
import { buildBadge, count } from "./format";
import { GOAL_ICONS, goalLabel } from "./goal-cards";

export function BuildCard({ build: b }: { build: BuildOut }) {
  const { t, num, lang } = useI18n();
  const made = new Date(b.created_at).toLocaleDateString(lang === "km" ? "km-KH" : "en-US", { day: "numeric", month: "short", year: "numeric" });
  const badge = buildBadge(b.status);
  const busy = b.status === "generating" || b.status === "extracting";
  const files = b.sources.length;
  return (
    <Link href={`/data/${b.id}`} className="block rounded-2xl outline-none focus-visible:ring-4 focus-visible:ring-brand-500/20">
      <Card className="flex flex-col gap-3 transition-colors hover:bg-brand-50/30">
        <div className="flex items-start gap-3">
          <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-brand-500/10 text-brand-600 [&_svg]:size-5">{GOAL_ICONS[b.goal]}</span>
          <div className="flex min-w-0 flex-1 flex-col">
            <h2 className="truncate text-sm font-semibold text-neutral-900" title={b.name}>{b.name}</h2>
            <p className="truncate text-xs text-neutral-500">{t(goalLabel(b.goal))}</p>
          </div>
          <Badge tone={badge.tone}>
            {busy && <span className="size-1.5 animate-shimmer rounded-full bg-current" />}
            {t(badge.label)}
          </Badge>
        </div>
        <p className="flex flex-wrap gap-x-2 text-xs text-neutral-600 tabular-nums">
          <span>{files === 1 ? t("1 file") : t("{n} files", { n: count(files, num) })}</span>
          {b.n_examples > 0 && <><span aria-hidden>·</span><span>{t("{n} examples", { n: count(b.n_examples, num) })}</span></>}
          {b.gen_cost_usd > 0 && <><span aria-hidden>·</span><span>{t("{usd} spent", { usd: money(b.gen_cost_usd, num) })}</span></>}
          <span aria-hidden>·</span><span>{t("Made {date}", { date: made })}</span>
        </p>
      </Card>
    </Link>
  );
}
