"use client";

// After Make examples: the progress while examples are written, then "588 examples are ready to check", or the
// plain reason it stopped with Try again (which shows the price again before anything more is spent).

import { IconAlertTriangle, IconArrowRight, IconChevronDown, IconRefresh } from "@tabler/icons-react";
import { motion, useReducedMotion } from "motion/react";
import { useState } from "react";
import { Button, Progress } from "@/components/kit";
import { Romduol } from "@/components/romduol";
import { LinkButton } from "@/components/runs/bits";
import { money } from "@/components/runs/format";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { BuildOut } from "@/lib/builds-types";
import { aimFor, count } from "./format";

/** `href` with ?project=<id> kept, so making examples for a project comes back to it. */
export function withProject(href: string, project?: string | null): string {
  return project ? `${href}?project=${encodeURIComponent(project)}` : href;
}

export function ProgressPanel({ build: b, onRetry, project }: { build: BuildOut; onRetry: () => void; project?: string | null }) {
  const { t, num } = useI18n();
  const still = useReducedMotion();
  const [details, setDetails] = useState(false);

  if (b.status === "reviewing") {
    return (
      <motion.div data-testid="build-progress" initial={still ? false : { opacity: 0, scale: 0.98 }} animate={{ opacity: 1, scale: 1 }}
        className="relative flex flex-col items-center gap-4 overflow-hidden rounded-xl border border-emerald-500/30 bg-emerald-50/70 px-6 py-8 text-center">
        <div className="relative">
          <div aria-hidden className="absolute -inset-4 rounded-full bg-amber-300/30 blur-2xl" />
          <Romduol size={52} className="relative" />
        </div>
        <div className="flex flex-col gap-1">
          <h3 className="text-lg font-semibold tracking-tight text-neutral-900">
            {t("{n} examples are ready to check", { n: count(b.n_examples, num) })}
          </h3>
          <p className="text-[13px] text-neutral-600">
            {t("Read them, fix anything that's off, then use them to train. They cost {usd} to make.", { usd: money(b.gen_cost_usd, num) })}
          </p>
        </div>
        <LinkButton href={withProject(`/data/${b.id}/review`, project)} className="h-11 px-5 text-[15px]">{t("Check your examples")}<IconArrowRight /></LinkButton>
      </motion.div>
    );
  }

  if (b.status === "failed") {
    return (
      <div data-testid="build-progress" className="flex flex-col gap-3 rounded-xl border border-red-500/25 bg-red-50/60 px-4 py-4">
        <p role="alert" className="flex items-start gap-2 text-sm font-medium text-red-700">
          <IconAlertTriangle size={18} className="mt-0.5 shrink-0" />{t(b.error ?? "Something went wrong while making examples. Try again; nothing more will be charged.")}
        </p>
        {(b.n_examples > 0 || b.gen_cost_usd > 0) && (
          <p className="pl-6 text-xs text-neutral-600">
            {t("{n} examples were made before it stopped · {usd} spent", { n: count(b.n_examples, num), usd: money(b.gen_cost_usd, num) })}
          </p>
        )}
        <div className="flex flex-wrap items-center gap-2 pl-6">
          <Button variant="primary" onClick={onRetry}><IconRefresh />{t("Try again")}</Button>
          {b.error_detail && (
            <button type="button" onClick={() => setDetails((d) => !d)} aria-expanded={details}
              className="inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-[11px] font-semibold text-neutral-500 hover:bg-neutral-100 hover:text-neutral-800">
              {details ? t("Hide technical details") : t("Show technical details")}
              <IconChevronDown size={13} className={cn("transition-transform", details && "rotate-180")} />
            </button>
          )}
        </div>
        {b.error_detail && details && (
          <pre className="ml-6 overflow-x-auto rounded-lg bg-neutral-50 px-3 py-2 font-mono text-[11px] whitespace-pre-wrap text-neutral-600">{b.error_detail}</pre>
        )}
      </div>
    );
  }

  // generating
  const aim = aimFor(b);
  return (
    <div data-testid="build-progress" className="flex flex-col gap-3 rounded-xl border border-brand-200 bg-brand-50/60 px-4 py-4">
      <p className="flex flex-wrap items-center gap-x-1.5 text-sm text-neutral-700">
        <span className="size-2 animate-shimmer rounded-full bg-sky-500" aria-hidden />
        <span className="font-semibold text-neutral-900">{t("Writing examples…")}</span>{" "}
        <span className="tabular-nums">
          {aim ? t("{done} of {total}", { done: count(b.n_examples, num), total: count(aim, num) }) : count(b.n_examples, num)}
        </span>{" "}
        <span aria-hidden>·</span>{" "}
        <span className="tabular-nums">{t("{usd} so far", { usd: money(b.gen_cost_usd, num) })}</span>
      </p>
      <Progress value={b.progress} />
      <p className="text-xs text-neutral-500">{t("You can leave this page. The examples keep being written and will be here when you come back.")}</p>
    </div>
  );
}
