"use client";

// The price of a project, always in view at the bottom of the project page: what it should cost, how long it
// takes, the budget left, and Start with the most it can cost. While a check runs it says so calmly; when the
// check fails editing goes on and a Retry waits here; problems turn Start off and point at the first one.

import { IconAlertTriangle, IconChevronDown, IconCoin, IconPlayerPlayFilled, IconRefresh } from "@tabler/icons-react";
import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";
import { Button, Spinner } from "@/components/kit";
import { formatDuration, formatUsd } from "@/components/new-run/cost";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { CheckResult, Problem } from "@/lib/workflow-types";

export interface CostBarProps {
  /** The newest check of the graph on screen; null before the first one answers. */
  check: CheckResult | null;
  checking: boolean;
  /** Why the newest check failed, or null. */
  error: string | null;
  onRetry: () => void;
  onStart: () => void;
  onShowProblem: (p: Problem) => void;
}

/** True when Start may be pressed: a fresh, successful check with a price and nothing to fix. */
export function canStart({ check, checking, error }: Pick<CostBarProps, "check" | "checking" | "error">): boolean {
  return !checking && !error && !!check?.can_start && !!check.estimate && check.problems.length === 0;
}

/** Every plain reason behind the price, once each. */
export function reasonsOf(check: CheckResult): string[] {
  const all = [...(check.decision?.explanations ?? []), ...(check.estimate?.explanations ?? [])];
  return [...new Set(all)];
}

export function CostBar({ check, checking, error, onRetry, onStart, onShowProblem }: CostBarProps) {
  const { t, num } = useI18n();
  const [details, setDetails] = useState(false);
  const usd = (n: number) => formatUsd(n, num);
  const e = check?.estimate ?? null;
  const problems = check?.problems ?? [];
  const failed = !!error && !checking;
  const stepped = check?.decision?.stepped_down ?? [];

  return (
    <div data-testid="cost-bar" className="sticky bottom-3 z-30 rounded-2xl border border-brand-200 bg-white/95 p-px shadow-xl shadow-brand-900/10 backdrop-blur">
      <div className="flex flex-col gap-3 rounded-[15px] p-4">
        <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
          <div className="flex min-w-0 flex-1 items-center gap-3">
            <div className="grid size-11 shrink-0 place-items-center rounded-xl bg-brand-500/10 text-brand-600">
              {checking ? <Spinner /> : <IconCoin size={22} />}
            </div>
            <div className={cn("flex min-w-0 flex-col gap-0.5 transition-opacity", checking && "opacity-60")}>
              {e ? (
                <p className="flex flex-wrap items-baseline gap-x-1.5 text-sm text-neutral-500">
                  <span className="font-semibold text-neutral-700">{t("Estimated cost:")}</span>{" "}
                  <strong className="text-2xl font-bold tracking-tight text-neutral-900 tabular-nums">{usd(e.usd)}</strong>{" "}
                  <span aria-hidden>·</span>{" "}
                  <strong className="font-semibold text-neutral-800">{formatDuration(e.hours, t, num)}</strong>{" "}
                  <span aria-hidden>·</span>{" "}
                  <span>{t("Your remaining budget:")} <strong className="text-neutral-800 tabular-nums">{usd(e.remaining_budget_usd)}</strong></span>
                </p>
              ) : (
                <p className="flex items-baseline gap-2 text-sm text-neutral-500">
                  <span className="font-semibold text-neutral-700">{t("Estimated cost:")}</span>
                  <span className="text-2xl font-bold tracking-tight text-neutral-300">$—</span>
                </p>
              )}
              {checking && <p role="status" className="text-xs text-neutral-500">{t("Working out the price…")}</p>}
            </div>
          </div>
          <Button variant="primary" size="lg" disabled={!canStart({ check, checking, error })} onClick={onStart} className="w-full sm:w-auto">
            <IconPlayerPlayFilled />
            {e ? t("Start training (at most {usd})", { usd: usd(e.usd_high) }) : t("Start training")}
          </Button>
        </div>

        {failed && (
          <div role="alert" className="flex flex-wrap items-center gap-2 rounded-lg border border-amber-500/30 bg-amber-50 px-3 py-2 text-[13px] text-amber-800">
            <IconAlertTriangle size={16} className="shrink-0" />
            <span className="flex-1">{t("Couldn't check the price right now")}. {t("You can keep editing.")}</span>
            <Button size="sm" onClick={onRetry}><IconRefresh />{t("Retry")}</Button>
          </div>
        )}

        {!failed && problems.length > 0 && (
          <button type="button" onClick={() => onShowProblem(problems[0])}
            className="flex w-fit items-center gap-2 rounded-lg border border-amber-500/30 bg-amber-50 px-3 py-2 text-left text-[13px] font-semibold text-amber-800 hover:bg-amber-100">
            <IconAlertTriangle size={16} className="shrink-0" />
            {problems.length === 1 ? t("Fix 1 thing before starting") : t("Fix {n} things before starting", { n: num(problems.length) })}
          </button>
        )}

        {check && e && (
          <div className="flex flex-col gap-2">
            <button type="button" onClick={() => setDetails((d) => !d)} aria-expanded={details}
              className="inline-flex w-fit items-center gap-1 rounded-md px-1.5 py-1 text-[11px] font-semibold text-neutral-500 hover:bg-neutral-100 hover:text-neutral-800">
              {details ? t("Hide details") : t("Show details")}
              <IconChevronDown size={13} className={cn("transition-transform", details && "rotate-180")} />
            </button>
            <AnimatePresence initial={false}>
              {details && (
                <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }}
                  className="flex flex-col gap-2 overflow-hidden">
                  <ul className="flex flex-col gap-1 text-[13px] text-neutral-700">
                    {reasonsOf(check).map((x) => <li key={x} className="flex gap-2"><span aria-hidden className="text-brand-500">•</span>{t(x)}</li>)}
                  </ul>
                  {stepped.length > 0 && (
                    <div className="flex flex-col gap-1">
                      <p className="text-[11px] font-bold tracking-widest text-neutral-500 uppercase">{t("Changed to fit your budget")}</p>
                      <ul className="flex flex-col gap-1 text-[13px] text-neutral-700">
                        {stepped.map((x) => <li key={x} className="flex gap-2"><span aria-hidden className="text-accent-500">•</span>{t(x)}</li>)}
                      </ul>
                    </div>
                  )}
                  <dl className="grid grid-cols-2 gap-x-6 gap-y-1 rounded-lg bg-neutral-50 px-3 py-2 text-[11px] text-neutral-600 sm:grid-cols-4">
                    <Detail k={t("Computer")} v={e.gpu_name} />
                    <Detail k={t("Price per hour")} v={usd(e.dph_usd)} />
                    <Detail k={t("Most likely")} v={usd(e.usd)} />
                    <Detail k={t("At most")} v={usd(e.usd_high)} />
                  </dl>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        )}
      </div>
    </div>
  );
}

function Detail({ k, v }: { k: string; v: string }) {
  return <div className="flex flex-col py-1"><dt className="text-neutral-400">{k}</dt><dd className="font-semibold text-neutral-800">{v}</dd></div>;
}
